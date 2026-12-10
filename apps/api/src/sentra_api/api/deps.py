"""Dependency container for Sentra API services."""

from dataclasses import dataclass
from typing import Annotated

import httpx
from fastapi import Depends, Request

from sentra_api.atlas.providers import RemoteSourceFetcher
from sentra_api.atlas.service import AtlasImportService
from sentra_api.config import SentraSettings
from sentra_api.council.provider import OpenAICompatibleProvider
from sentra_api.council.service import CouncilService
from sentra_api.forecast.service import ForecastService
from sentra_api.lens.service import LensService
from sentra_api.risk.service import RiskService
from sentra_api.shield.service import ShieldService
from sentra_api.storage.blob_store import BlobStore
from sentra_api.storage.phase4_repo import Phase4Repository
from sentra_api.storage.phase5_repo import Phase5Repository
from sentra_api.storage.phase6_repo import Phase6Repository
from sentra_api.storage.sqlite import SentraRepository
from sentra_api.vault.service import VaultService
from sentra_api.verifier.service import VerifierService


@dataclass(slots=True)
class SentraServices:
    settings: SentraSettings
    repo: SentraRepository
    phase4_repo: Phase4Repository
    phase5_repo: Phase5Repository
    phase6_repo: Phase6Repository
    blobs: BlobStore
    shield: ShieldService
    lens: LensService
    verifier: VerifierService
    council: CouncilService
    forecast: ForecastService
    vault: VaultService
    risk: RiskService
    atlas: AtlasImportService
    fetcher: RemoteSourceFetcher


def build_services(
    settings: SentraSettings | None = None,
    transport: httpx.BaseTransport | None = None,
) -> SentraServices:
    cfg = settings or SentraSettings()
    repo = SentraRepository(cfg.sqlite_path)
    phase4_repo = Phase4Repository(repo)
    phase5_repo = Phase5Repository(repo)
    phase6_repo = Phase6Repository(repo)
    blobs = BlobStore(cfg.raw_store_dir)
    shield = ShieldService(repo=repo, phase4_repo=phase4_repo, blobs=blobs)
    lens = LensService(repo=repo, phase4_repo=phase4_repo)
    verifier = VerifierService(repo=repo, phase4_repo=phase4_repo)
    live_model = OpenAICompatibleProvider(
        provider_id=cfg.model_provider,
        base_url=cfg.model_base_url,
        api_key=cfg.resolved_model_api_key(),
        model_id=cfg.model_name,
        timeout_seconds=cfg.model_timeout_seconds,
        max_tokens=cfg.model_max_tokens,
        transport=transport,
        repo=repo,
    )
    council = CouncilService(
        settings=cfg,
        phase5_repo=phase5_repo,
        lens=lens,
        verifier=verifier,
        live_provider=live_model,
    )
    forecast = ForecastService(phase6_repo=phase6_repo)
    risk = RiskService(phase6_repo=phase6_repo)
    atlas = AtlasImportService(settings=cfg, repo=repo, blobs=blobs, shield=shield)
    fetcher = RemoteSourceFetcher(settings=cfg, repo=repo, transport=transport)
    return SentraServices(
        settings=cfg,
        repo=repo,
        phase4_repo=phase4_repo,
        phase5_repo=phase5_repo,
        phase6_repo=phase6_repo,
        blobs=blobs,
        shield=shield,
        lens=lens,
        verifier=verifier,
        council=council,
        forecast=forecast,
        risk=risk,
        vault=VaultService(repo, phase4_repo, phase5_repo, verifier, risk, atlas, shield),
        atlas=atlas,
        fetcher=fetcher,
    )


def get_services(request: Request) -> SentraServices:
    services: SentraServices = request.app.state.services
    return services


ServicesDep = Annotated[SentraServices, Depends(get_services)]
