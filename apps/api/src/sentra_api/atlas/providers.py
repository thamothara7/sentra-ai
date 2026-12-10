"""Restricted outbound source adapter with bounded timeouts, retries, and policy checks."""

import ipaddress
import socket
from urllib.parse import urlparse

import httpx

from sentra_api.config import SentraSettings
from sentra_api.contracts.atlas import MediaType, ProviderHealth
from sentra_api.storage.sqlite import SentraRepository


class ProviderUnavailableError(Exception):
    """Raised when an upstream source provider is unconfigured, blocked, or unreachable."""

    def __init__(self, *, provider_id: str, error_code: str, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.provider_id = provider_id
        self.error_code = error_code
        self.message = message
        self.status_code = status_code


def _is_blocked_ip(host: str) -> bool:
    normalized = host.rstrip(".").lower()
    if normalized in {"localhost", "localhost.localdomain"}:
        return True
    try:
        ip = ipaddress.ip_address(normalized)
    except ValueError:
        return False
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def _resolves_to_blocked_ip(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    for info in infos:
        raw_addr = info[4][0]
        addr = raw_addr.split("%", 1)[0] if isinstance(raw_addr, str) else str(raw_addr)
        if _is_blocked_ip(addr):
            return True
    return False


def _is_sec_host(host: str) -> bool:
    return host == "sec.gov" or host.endswith(".sec.gov")


def _infer_media_type(content_type: str | None, url: str) -> MediaType:
    ct = (content_type or "").split(";")[0].strip().lower()
    if ct == "application/pdf" or url.lower().endswith(".pdf"):
        return "application/pdf"
    if ct in {"text/html", "application/xhtml+xml"} or url.lower().endswith((".html", ".htm")):
        return "text/html"
    if ct == "application/json" or url.lower().endswith(".json"):
        return "application/json"
    return "text/plain"


class RemoteSourceFetcher:
    """Fetches authorized documents from sanctioned remote providers only."""

    def __init__(
        self,
        *,
        settings: SentraSettings,
        repo: SentraRepository,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._settings = settings
        self._repo = repo
        self._transport = transport

    def fetch(
        self,
        *,
        provider_id: str,
        provider_name: str,
        url: str,
        terms_summary: str,
    ) -> tuple[bytes, MediaType]:
        parsed = urlparse(url)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
        ):
            self._record_failure(
                provider_id=provider_id,
                provider_name=provider_name,
                terms_summary=terms_summary,
                error_code="invalid_source_url",
                message="Remote source URL must use https:// with a valid hostname and no embedded credentials",
                status="unavailable",
            )
            raise ProviderUnavailableError(
                provider_id=provider_id,
                error_code="invalid_source_url",
                message="Remote source URL must use https:// with a valid hostname and no embedded credentials",
                status_code=400,
            )

        host = parsed.hostname.rstrip(".").lower()
        if _is_blocked_ip(host) or (self._transport is None and _resolves_to_blocked_ip(host)):
            self._record_failure(
                provider_id=provider_id,
                provider_name=provider_name,
                terms_summary=terms_summary,
                error_code="blocked_private_host",
                message="Private, loopback, or link-local addresses are blocked",
                status="unavailable",
            )
            raise ProviderUnavailableError(
                provider_id=provider_id,
                error_code="blocked_private_host",
                message="Private, loopback, or link-local addresses are blocked",
                status_code=403,
            )

        if not self._settings.allow_unlisted_remote_hosts and host not in self._settings.allowed_remote_hosts:
            self._record_failure(
                provider_id=provider_id,
                provider_name=provider_name,
                terms_summary=terms_summary,
                error_code="host_not_allowlisted",
                message=f"Host {host} is not in Sentra's approved provider allowlist",
                status="unavailable",
            )
            raise ProviderUnavailableError(
                provider_id=provider_id,
                error_code="host_not_allowlisted",
                message=f"Host {host} is not in Sentra's approved provider allowlist",
                status_code=403,
            )

        headers: dict[str, str] = {"Accept": "application/pdf, text/html, application/json"}
        if _is_sec_host(host):
            if not self._settings.sec_user_agent:
                self._record_failure(
                    provider_id=provider_id,
                    provider_name=provider_name,
                    terms_summary=terms_summary,
                    error_code="user_agent_required",
                    message="SEC EDGAR requests require SENTRA_SEC_USER_AGENT with declared organization and contact email",
                    status="unconfigured",
                )
                raise ProviderUnavailableError(
                    provider_id=provider_id,
                    error_code="user_agent_required",
                    message="SEC EDGAR requests require SENTRA_SEC_USER_AGENT with declared organization and contact email",
                    status_code=503,
                )
            headers["User-Agent"] = self._settings.sec_user_agent

        attempts = max(1, 1 + self._settings.provider_max_retries)
        last_err: ProviderUnavailableError | None = None
        for _ in range(attempts):
            try:
                with (
                    httpx.Client(
                        timeout=self._settings.provider_timeout_seconds,
                        follow_redirects=False,
                        transport=self._transport,
                    ) as client,
                    client.stream("GET", url, headers=headers) as response,
                ):
                    if response.status_code in {403, 406, 429}:
                        last_err = ProviderUnavailableError(
                            provider_id=provider_id,
                            error_code=f"http_{response.status_code}",
                            message=f"Provider {provider_id} denied or rate-limited request (HTTP {response.status_code})",
                            status_code=502,
                        )
                        break

                    if response.status_code >= 500:
                        last_err = ProviderUnavailableError(
                            provider_id=provider_id,
                            error_code=f"http_{response.status_code}",
                            message=f"Provider {provider_id} returned upstream error HTTP {response.status_code}",
                            status_code=503,
                        )
                        continue

                    if response.status_code != 200:
                        last_err = ProviderUnavailableError(
                            provider_id=provider_id,
                            error_code=f"http_{response.status_code}",
                            message=f"Provider {provider_id} returned unexpected HTTP {response.status_code}",
                            status_code=502,
                        )
                        break

                    declared_len = response.headers.get("content-length")
                    if declared_len and declared_len.isdigit() and int(declared_len) > self._settings.max_import_bytes:
                        last_err = ProviderUnavailableError(
                            provider_id=provider_id,
                            error_code="payload_too_large",
                            message="Remote document exceeded maximum allowed import size",
                            status_code=413,
                        )
                        break

                    buf = bytearray()
                    too_large = False
                    for chunk in response.iter_bytes():
                        buf.extend(chunk)
                        if len(buf) > self._settings.max_import_bytes:
                            too_large = True
                            break
                    if too_large:
                        last_err = ProviderUnavailableError(
                            provider_id=provider_id,
                            error_code="payload_too_large",
                            message="Remote document exceeded maximum allowed import size",
                            status_code=413,
                        )
                        break

                    raw_bytes = bytes(buf)
                    response_content_type = response.headers.get("content-type")
            except httpx.TimeoutException:
                last_err = ProviderUnavailableError(
                    provider_id=provider_id,
                    error_code="provider_timeout",
                    message=f"Provider {provider_id} timed out after {self._settings.provider_timeout_seconds}s",
                    status_code=504,
                )
                continue
            except httpx.HTTPError as exc:
                last_err = ProviderUnavailableError(
                    provider_id=provider_id,
                    error_code="provider_connection_error",
                    message=f"Provider {provider_id} connection failed: {type(exc).__name__}",
                    status_code=502,
                )
                continue

            if _is_sec_host(host) and b"Undeclared Automated Tool" in raw_bytes:
                last_err = ProviderUnavailableError(
                    provider_id=provider_id,
                    error_code="sec_undeclared_tool",
                    message="SEC EDGAR rejected the declared User-Agent header",
                    status_code=502,
                )
                break

            media_type = _infer_media_type(response_content_type, url)
            self._repo.upsert_provider_status(
                provider_id=provider_id,
                provider_name=provider_name,
                provider_kind="document_source",
                status="healthy",
                terms_summary=terms_summary,
                success=True,
            )
            return raw_bytes, media_type

        assert last_err is not None
        self._record_failure(
            provider_id=provider_id,
            provider_name=provider_name,
            terms_summary=terms_summary,
            error_code=last_err.error_code,
            message=last_err.message,
            status="unavailable" if last_err.status_code in {502, 503, 504} else "degraded",
        )
        raise last_err

    def _record_failure(
        self,
        *,
        provider_id: str,
        provider_name: str,
        terms_summary: str,
        error_code: str,
        message: str,
        status: ProviderHealth,
    ) -> None:
        self._repo.upsert_provider_status(
            provider_id=provider_id,
            provider_name=provider_name,
            provider_kind="document_source",
            status=status,
            terms_summary=terms_summary,
            error_code=error_code,
            error_message=message,
            success=False,
        )
