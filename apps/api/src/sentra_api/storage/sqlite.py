"""SQLite repository for Atlas documents, facts, passages, and source status."""

import json
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import cast

from sentra_api.contracts.api import (
    CompanyDetailResponse,
    CompanySummary,
    FactReviewRecord,
    FactReviewRequest,
    FeedEventKind,
    FeedItem,
    ImportEventSummary,
    ShieldDecisionRef,
    SourceStatusItem,
)
from sentra_api.contracts.atlas import (
    CellLocator,
    CutoffMode,
    DocumentVersion,
    FinancialFact,
    IssuerInput,
    PassageRecord,
    PermissionMatrix,
    ProviderHealth,
    SourceManifest,
)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS shock_events (
    event_id TEXT PRIMARY KEY,
    report_id TEXT NOT NULL REFERENCES research_reports(report_id),
    idempotency_key TEXT NOT NULL,
    request_json TEXT NOT NULL,
    event_json TEXT NOT NULL,
    UNIQUE(report_id, idempotency_key)
);
CREATE TABLE IF NOT EXISTS vault_revisions (
    report_id TEXT NOT NULL REFERENCES research_reports(report_id),
    version INTEGER NOT NULL CHECK(version > 1),
    event_id TEXT NOT NULL UNIQUE REFERENCES shock_events(event_id),
    snapshot_json TEXT NOT NULL,
    PRIMARY KEY(report_id, version)
);
CREATE TABLE IF NOT EXISTS issuers (
    company_id TEXT PRIMARY KEY,
    legal_name TEXT NOT NULL,
    display_name TEXT NOT NULL,
    ticker TEXT,
    exchange TEXT,
    cik TEXT,
    cin TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS document_versions (
    document_version_id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL,
    version_number INTEGER NOT NULL,
    version_label TEXT NOT NULL,
    company_id TEXT NOT NULL REFERENCES issuers(company_id),
    title TEXT NOT NULL,
    filing_type TEXT NOT NULL,
    reporting_scope TEXT NOT NULL,
    accounting_standard TEXT,
    period_label TEXT NOT NULL,
    period_start TEXT,
    period_end TEXT,
    published_at TEXT,
    published_at_utc TEXT,
    publication_time_status TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    observed_at_utc TEXT NOT NULL,
    content_sha256 TEXT NOT NULL,
    byte_size INTEGER NOT NULL,
    media_type TEXT NOT NULL,
    blob_relpath TEXT NOT NULL,
    source_url TEXT,
    provider TEXT NOT NULL,
    usage_basis TEXT NOT NULL,
    attribution TEXT NOT NULL,
    is_synthetic INTEGER NOT NULL,
    source_trust_tier TEXT NOT NULL DEFAULT 'primary_filing',
    source_origin_id TEXT,
    corroborated_by_json TEXT NOT NULL DEFAULT '[]',
    permissions_json TEXT NOT NULL,
    manifest_json TEXT NOT NULL,
    extraction_status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(company_id, content_sha256),
    UNIQUE(company_id, document_id, version_number)
);

CREATE TABLE IF NOT EXISTS passages (
    passage_id TEXT PRIMARY KEY,
    document_version_id TEXT NOT NULL REFERENCES document_versions(document_version_id) ON DELETE CASCADE,
    company_id TEXT NOT NULL REFERENCES issuers(company_id),
    section TEXT NOT NULL,
    page_number INTEGER NOT NULL,
    paragraph_index INTEGER NOT NULL,
    locator_json TEXT NOT NULL,
    text_content TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS financial_facts (
    fact_id TEXT PRIMARY KEY,
    document_version_id TEXT NOT NULL REFERENCES document_versions(document_version_id) ON DELETE CASCADE,
    company_id TEXT NOT NULL REFERENCES issuers(company_id),
    metric_key TEXT NOT NULL,
    metric_label TEXT NOT NULL,
    reporting_scope TEXT NOT NULL,
    period_label TEXT NOT NULL,
    period_start TEXT,
    period_end TEXT NOT NULL,
    value_decimal TEXT NOT NULL,
    currency TEXT NOT NULL,
    unit_scale TEXT NOT NULL,
    display_unit TEXT NOT NULL,
    page_number INTEGER NOT NULL,
    table_index INTEGER NOT NULL,
    table_title TEXT,
    row_label TEXT NOT NULL,
    column_label TEXT NOT NULL,
    locator_json TEXT NOT NULL,
    is_hand_checked INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS import_events (
    event_id TEXT PRIMARY KEY,
    idempotency_key TEXT UNIQUE,
    request_fingerprint TEXT NOT NULL,
    document_version_id TEXT REFERENCES document_versions(document_version_id),
    company_id TEXT,
    provider TEXT,
    source_url TEXT,
    content_sha256 TEXT,
    outcome TEXT NOT NULL,
    detail TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS source_statuses (
    provider_id TEXT PRIMARY KEY,
    provider_name TEXT NOT NULL,
    provider_kind TEXT NOT NULL,
    status TEXT NOT NULL,
    last_checked_at TEXT NOT NULL,
    last_success_at TEXT,
    last_error_code TEXT,
    last_error_message TEXT,
    terms_summary TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS shield_decisions (
    decision_id TEXT PRIMARY KEY,
    document_version_id TEXT NOT NULL UNIQUE REFERENCES document_versions(document_version_id) ON DELETE CASCADE,
    company_id TEXT NOT NULL REFERENCES issuers(company_id),
    decision TEXT NOT NULL,
    reason_code TEXT NOT NULL,
    reason_detail TEXT NOT NULL,
    origin_group_id TEXT NOT NULL,
    injection_flags_json TEXT NOT NULL,
    sentiment_polarity TEXT NOT NULL,
    needed_corroboration TEXT,
    review_outcome TEXT NOT NULL,
    reviewed_by TEXT,
    review_notes TEXT,
    decided_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS candidate_claims (
    claim_id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    claim_type TEXT NOT NULL,
    statement TEXT NOT NULL,
    candidate_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS verification_decisions (
    decision_id TEXT PRIMARY KEY,
    claim_id TEXT NOT NULL REFERENCES candidate_claims(claim_id) ON DELETE CASCADE,
    company_id TEXT NOT NULL,
    status TEXT NOT NULL,
    checks_json TEXT NOT NULL,
    failure_reasons_json TEXT NOT NULL,
    calculation_receipt_json TEXT,
    review_outcome TEXT NOT NULL,
    reviewed_by TEXT,
    review_notes TEXT,
    decided_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS graph_nodes (
    node_id TEXT PRIMARY KEY,
    node_type TEXT NOT NULL,
    company_id TEXT NOT NULL,
    label TEXT NOT NULL,
    metadata_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS graph_edges (
    edge_id TEXT PRIMARY KEY,
    from_node_id TEXT NOT NULL REFERENCES graph_nodes(node_id) ON DELETE CASCADE,
    edge_type TEXT NOT NULL,
    to_node_id TEXT NOT NULL REFERENCES graph_nodes(node_id) ON DELETE CASCADE,
    metadata_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(from_node_id, edge_type, to_node_id)
);

CREATE TABLE IF NOT EXISTS council_runs (
    run_id TEXT PRIMARY KEY,
    idempotency_key TEXT UNIQUE,
    request_fingerprint TEXT NOT NULL,
    company_id TEXT NOT NULL,
    question TEXT NOT NULL,
    as_of TEXT,
    cutoff_mode TEXT NOT NULL,
    reporting_scope TEXT NOT NULL,
    status TEXT NOT NULL,
    execution_mode TEXT,
    source_snapshot_json TEXT,
    growth_json TEXT,
    model_metadata_json TEXT,
    checkpoint_json TEXT NOT NULL DEFAULT '{}',
    report_id TEXT,
    error_code TEXT,
    error_message TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS council_outputs (
    output_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES council_runs(run_id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 0,
    provider_id TEXT NOT NULL,
    model_id TEXT NOT NULL,
    output_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(run_id, role, revision)
);

CREATE TABLE IF NOT EXISTS run_events (
    event_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES council_runs(run_id) ON DELETE CASCADE,
    sequence INTEGER NOT NULL,
    stage TEXT NOT NULL,
    status TEXT NOT NULL,
    detail TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(run_id, sequence)
);

CREATE TABLE IF NOT EXISTS research_reports (
    report_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL UNIQUE REFERENCES council_runs(run_id) ON DELETE CASCADE,
    company_id TEXT NOT NULL,
    version TEXT NOT NULL,
    report_json TEXT NOT NULL,
    published_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS price_observations (
    observation_id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    trade_date TEXT NOT NULL,
    close_price_decimal TEXT NOT NULL,
    adjusted_close_decimal TEXT NOT NULL,
    currency TEXT NOT NULL,
    provider TEXT NOT NULL,
    usage_basis TEXT NOT NULL,
    attribution TEXT NOT NULL,
    is_synthetic INTEGER NOT NULL,
    published_at TEXT NOT NULL,
    published_at_utc TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    observed_at_utc TEXT NOT NULL,
    permissions_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(company_id, trade_date, provider)
);

CREATE TABLE IF NOT EXISTS fact_reviews (
    review_id TEXT PRIMARY KEY,
    fact_id TEXT NOT NULL REFERENCES financial_facts(fact_id) ON DELETE CASCADE,
    document_version_id TEXT NOT NULL REFERENCES document_versions(document_version_id) ON DELETE CASCADE,
    company_id TEXT NOT NULL REFERENCES issuers(company_id),
    review_outcome TEXT NOT NULL,
    expected_currency TEXT NOT NULL,
    expected_unit_scale TEXT NOT NULL,
    reviewed_by TEXT NOT NULL,
    review_notes TEXT NOT NULL,
    reviewed_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_docs_company ON document_versions(company_id);
CREATE INDEX IF NOT EXISTS idx_facts_doc ON financial_facts(document_version_id);
CREATE INDEX IF NOT EXISTS idx_facts_company_metric ON financial_facts(company_id, metric_key);
CREATE INDEX IF NOT EXISTS idx_passages_doc ON passages(document_version_id);
CREATE INDEX IF NOT EXISTS idx_shield_company ON shield_decisions(company_id, decision);
CREATE INDEX IF NOT EXISTS idx_graph_edges_from ON graph_edges(from_node_id);
CREATE INDEX IF NOT EXISTS idx_graph_edges_to ON graph_edges(to_node_id);
CREATE INDEX IF NOT EXISTS idx_run_events_seq ON run_events(run_id, sequence);
CREATE INDEX IF NOT EXISTS idx_prices_company_date ON price_observations(company_id, trade_date);
"""


def _to_utc_iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


def _redact_fact(fact: FinancialFact, permissions: PermissionMatrix) -> FinancialFact:
    if permissions.excerpt_display in ("denied", "restricted"):
        locator = fact.locator.model_copy(
            update={"excerpt": f"[Excerpt {permissions.excerpt_display} by source rights]"}
        )
        return fact.model_copy(update={"locator": locator, "excerpt_restricted": True})
    return fact


def _redact_passage(passage: PassageRecord, permissions: PermissionMatrix) -> PassageRecord:
    if permissions.excerpt_display in ("denied", "restricted"):
        return passage.model_copy(
            update={
                "text_content": f"[Excerpt {permissions.excerpt_display} by source rights]",
                "excerpt_restricted": True,
            }
        )
    return passage


class IdempotencyConflictError(Exception):
    """Raised when an idempotency key is reused with different payload."""


class FactReviewUnitMismatchError(Exception):
    """Raised when a fact review unit expectation differs from the parsed cell."""


QUARANTINED_FEED_DISPOSITIONS = frozenset(
    {
        "quarantined",
        "rejected",
        "rejected_malformed",
        "rejected_unauthorized",
        "rejected_candidate",
        "failed",
        "insufficient_evidence",
    }
)


class SentraRepository:
    """Typed SQLite data access layer owning transactional Atlas persistence."""

    def __init__(self, db_path: Path) -> None:
        self._transaction: ContextVar[sqlite3.Connection | None] = ContextVar("transaction", default=None)
        self._db_path = db_path
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        active = self._transaction.get()
        if active is not None:
            yield active
            return
        conn = sqlite3.connect(self._db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 10000")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @contextmanager
    def write_transaction(self) -> Iterator[sqlite3.Connection]:
        """Share a transaction with nested repository calls in this execution context."""
        active = self._transaction.get()
        if active is not None:
            yield active
            return
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            token = self._transaction.set(conn)
            try:
                yield conn
            finally:
                self._transaction.reset(token)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        with self.connect() as conn:
            yield conn

    def initialize(self) -> None:
        now = _to_utc_iso(datetime.now(UTC))
        defaults = [
            (
                "local-manifest",
                "Authorized Local Manifest Import",
                "document_source",
                "healthy",
                now,
                None,
                None,
                None,
                "Requires explicit manifest with provenance and per-action permissions.",
            ),
            (
                "synthetic-fixture",
                "Project-Authored Synthetic Twin",
                "document_source",
                "healthy",
                now,
                None,
                None,
                None,
                "Project-authored synthetic data labelled DEMO DATA for offline testing.",
            ),
            (
                "sec-edgar",
                "SEC EDGAR Submissions & Archives",
                "document_source",
                "unconfigured",
                now,
                None,
                "user_agent_required",
                "Set SENTRA_SEC_USER_AGENT with declared organization and contact email.",
                "SEC Fair Access Policy: declared User-Agent, max 10 req/s, local caching.",
            ),
            (
                "rbi-publications",
                "Reserve Bank of India Publications",
                "document_source",
                "healthy",
                now,
                None,
                None,
                None,
                "Accurate reproduction with attribution; prior permission for internal deep-linking/caching.",
            ),
            (
                "model-provider",
                "External Reasoning Model Provider",
                "model_provider",
                "unconfigured",
                now,
                None,
                "not_connected",
                "Model inference belongs to Phase 5 (Council); no model provider connected.",
                "External model calls require source model_processing permission.",
            ),
        ]
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)
            cols = {
                str(r["name"])
                for r in conn.execute("PRAGMA table_info(document_versions)").fetchall()
            }
            if "source_trust_tier" not in cols:
                conn.execute(
                    "ALTER TABLE document_versions ADD COLUMN source_trust_tier TEXT NOT NULL DEFAULT 'primary_filing'"
                )
            if "source_origin_id" not in cols:
                conn.execute(
                    "ALTER TABLE document_versions ADD COLUMN source_origin_id TEXT"
                )
            if "corroborated_by_json" not in cols:
                conn.execute(
                    "ALTER TABLE document_versions ADD COLUMN corroborated_by_json TEXT NOT NULL DEFAULT '[]'"
                )
            for row in defaults:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO source_statuses (
                        provider_id, provider_name, provider_kind, status,
                        last_checked_at, last_success_at, last_error_code,
                        last_error_message, terms_summary
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    row,
                )

    def health_check(self) -> tuple[str, int, int]:
        with self._connect() as conn:
            sqlite_ver = str(conn.execute("SELECT sqlite_version()").fetchone()[0])
            docs = int(conn.execute("SELECT COUNT(*) FROM document_versions").fetchone()[0])
            facts = int(conn.execute("SELECT COUNT(*) FROM financial_facts").fetchone()[0])
            return sqlite_ver, docs, facts

    def upsert_provider_status(
        self,
        *,
        provider_id: str,
        provider_name: str,
        provider_kind: str,
        status: ProviderHealth,
        terms_summary: str,
        error_code: str | None = None,
        error_message: str | None = None,
        success: bool = False,
    ) -> None:
        now = _to_utc_iso(datetime.now(UTC))
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT last_success_at FROM source_statuses WHERE provider_id = ?",
                (provider_id,),
            ).fetchone()
            last_success = now if success else (existing["last_success_at"] if existing else None)
            conn.execute(
                """
                INSERT INTO source_statuses (
                    provider_id, provider_name, provider_kind, status,
                    last_checked_at, last_success_at, last_error_code,
                    last_error_message, terms_summary
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(provider_id) DO UPDATE SET
                    provider_name = excluded.provider_name,
                    provider_kind = excluded.provider_kind,
                    status = excluded.status,
                    last_checked_at = excluded.last_checked_at,
                    last_success_at = COALESCE(excluded.last_success_at, source_statuses.last_success_at),
                    last_error_code = excluded.last_error_code,
                    last_error_message = excluded.last_error_message,
                    terms_summary = excluded.terms_summary
                """,
                (
                    provider_id,
                    provider_name,
                    provider_kind,
                    status,
                    now,
                    last_success,
                    error_code,
                    error_message,
                    terms_summary,
                ),
            )

    def record_import_event(
        self,
        *,
        outcome: str,
        detail: str,
        request_fingerprint: str,
        idempotency_key: str | None = None,
        document_version_id: str | None = None,
        company_id: str | None = None,
        provider: str | None = None,
        source_url: str | None = None,
        content_sha256: str | None = None,
    ) -> str:
        event_id = f"evt-{uuid.uuid4().hex[:12]}"
        now = _to_utc_iso(datetime.now(UTC))
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO import_events (
                    event_id, idempotency_key, request_fingerprint,
                    document_version_id, company_id, provider, source_url,
                    content_sha256, outcome, detail, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event_id,
                    idempotency_key,
                    request_fingerprint,
                    document_version_id,
                    company_id,
                    provider,
                    source_url,
                    content_sha256,
                    outcome,
                    detail,
                    now,
                ),
            )
        return event_id

    def get_idempotent_event(self, idempotency_key: str) -> sqlite3.Row | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM import_events WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            return cast(sqlite3.Row | None, row)

    def find_document_by_hash(self, company_id: str, content_sha256: str) -> DocumentVersion | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM document_versions
                WHERE company_id = ? AND content_sha256 = ?
                """,
                (company_id, content_sha256),
            ).fetchone()
            return self._row_to_document(row) if row else None

    def get_document(self, document_version_id: str) -> DocumentVersion | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM document_versions WHERE document_version_id = ?",
                (document_version_id,),
            ).fetchone()
            return self._row_to_document(row) if row else None

    def save_document_bundle(
        self,
        *,
        manifest: SourceManifest,
        content_sha256: str,
        byte_size: int,
        media_type: str,
        blob_relpath: str,
        observed_at: datetime,
        facts: list[FinancialFact],
        passages: list[PassageRecord],
        idempotency_key: str | None,
        request_fingerprint: str,
    ) -> tuple[DocumentVersion, bool]:
        """Atomically save or deduplicate a document version with facts and passages."""
        now_dt = datetime.now(UTC)
        now_iso = _to_utc_iso(now_dt)

        with self.write_transaction() as conn:
            if idempotency_key:
                existing_evt = conn.execute(
                    "SELECT * FROM import_events WHERE idempotency_key = ?",
                    (idempotency_key,),
                ).fetchone()
                if existing_evt is not None:
                    if existing_evt["request_fingerprint"] != request_fingerprint:
                        raise IdempotencyConflictError(
                            "Idempotency key already used with a different manifest or payload"
                        )
                    if existing_evt["document_version_id"]:
                        doc_row = conn.execute(
                            "SELECT * FROM document_versions WHERE document_version_id = ?",
                            (existing_evt["document_version_id"],),
                        ).fetchone()
                        if doc_row is not None:
                            return self._row_to_document(doc_row), False

            existing_doc = conn.execute(
                """
                SELECT * FROM document_versions
                WHERE company_id = ? AND content_sha256 = ?
                """,
                (manifest.issuer.company_id, content_sha256),
            ).fetchone()
            if existing_doc is not None:
                doc = self._row_to_document(existing_doc)
                if idempotency_key:
                    conn.execute(
                        """
                        INSERT INTO import_events (
                            event_id, idempotency_key, request_fingerprint,
                            document_version_id, company_id, provider, source_url,
                            content_sha256, outcome, detail, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            f"evt-{uuid.uuid4().hex[:12]}",
                            idempotency_key,
                            request_fingerprint,
                            doc.document_version_id,
                            manifest.issuer.company_id,
                            manifest.provider,
                            manifest.source_url,
                            content_sha256,
                            "duplicate",
                            f"Duplicate import matched existing {doc.document_version_id}",
                            now_iso,
                        ),
                    )
                else:
                    conn.execute(
                        """
                        INSERT INTO import_events (
                            event_id, idempotency_key, request_fingerprint,
                            document_version_id, company_id, provider, source_url,
                            content_sha256, outcome, detail, created_at
                        ) VALUES (?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            f"evt-{uuid.uuid4().hex[:12]}",
                            request_fingerprint,
                            doc.document_version_id,
                            manifest.issuer.company_id,
                            manifest.provider,
                            manifest.source_url,
                            content_sha256,
                            "duplicate",
                            f"Duplicate content hash matched existing {doc.document_version_id}",
                            now_iso,
                        ),
                    )
                return doc, False

            issuer: IssuerInput = manifest.issuer
            conn.execute(
                """
                INSERT INTO issuers (
                    company_id, legal_name, display_name, ticker, exchange,
                    cik, cin, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(company_id) DO UPDATE SET
                    legal_name = excluded.legal_name,
                    display_name = excluded.display_name,
                    ticker = COALESCE(excluded.ticker, issuers.ticker),
                    exchange = COALESCE(excluded.exchange, issuers.exchange),
                    cik = COALESCE(excluded.cik, issuers.cik),
                    cin = COALESCE(excluded.cin, issuers.cin),
                    updated_at = excluded.updated_at
                """,
                (
                    issuer.company_id,
                    issuer.legal_name,
                    issuer.display_name,
                    issuer.ticker,
                    issuer.exchange,
                    issuer.cik,
                    issuer.cin,
                    now_iso,
                    now_iso,
                ),
            )

            next_ver_row = conn.execute(
                """
                SELECT COALESCE(MAX(version_number), 0) + 1
                FROM document_versions
                WHERE company_id = ? AND document_id = ?
                """,
                (manifest.issuer.company_id, manifest.document_id),
            ).fetchone()
            version_number = int(next_ver_row[0])
            version_label = f"v{version_number}"
            document_version_id = f"{manifest.document_id}-{version_label}-{content_sha256[:12]}"
            collision = conn.execute(
                "SELECT 1 FROM document_versions WHERE document_version_id = ?",
                (document_version_id,),
            ).fetchone()
            if collision is not None:
                company_slug = "".join(c for c in manifest.issuer.company_id.lower() if c.isalnum())[:8] or "co"
                document_version_id = f"{document_version_id}-{company_slug}"

            published_iso = manifest.published_at.isoformat() if manifest.published_at else None
            published_utc = _to_utc_iso(manifest.published_at) if manifest.published_at else None
            observed_iso = observed_at.isoformat()
            observed_utc = _to_utc_iso(observed_at)
            extraction_status = "completed" if facts else "partial"

            trust_tier = (
                manifest.source_trust_tier
                or ("synthetic_twin" if manifest.is_synthetic else "primary_filing")
            )
            conn.execute(
                """
                INSERT INTO document_versions (
                    document_version_id, document_id, version_number, version_label,
                    company_id, title, filing_type, reporting_scope, accounting_standard,
                    period_label, period_start, period_end,
                    published_at, published_at_utc, publication_time_status,
                    observed_at, observed_at_utc, content_sha256, byte_size,
                    media_type, blob_relpath, source_url, provider, usage_basis,
                    attribution, is_synthetic, source_trust_tier, source_origin_id,
                    corroborated_by_json, permissions_json, manifest_json,
                    extraction_status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    document_version_id,
                    manifest.document_id,
                    version_number,
                    version_label,
                    issuer.company_id,
                    manifest.title,
                    manifest.filing_type,
                    manifest.reporting_scope,
                    manifest.accounting_standard,
                    manifest.period_label,
                    manifest.period_start.isoformat() if manifest.period_start else None,
                    manifest.period_end.isoformat() if manifest.period_end else None,
                    published_iso,
                    published_utc,
                    manifest.publication_time_status,
                    observed_iso,
                    observed_utc,
                    content_sha256,
                    byte_size,
                    media_type,
                    blob_relpath,
                    manifest.source_url,
                    manifest.provider,
                    manifest.usage_basis,
                    manifest.attribution,
                    1 if manifest.is_synthetic else 0,
                    trust_tier,
                    manifest.source_origin_id,
                    json.dumps(manifest.corroborated_by_document_ids),
                    manifest.permissions.model_dump_json(),
                    manifest.model_dump_json(),
                    extraction_status,
                    now_iso,
                ),
            )

            for idx, fact in enumerate(facts):
                bound_fact_id = f"{document_version_id}:fact:{idx + 1}"
                conn.execute(
                    """
                    INSERT INTO financial_facts (
                        fact_id, document_version_id, company_id, metric_key,
                        metric_label, reporting_scope, period_label, period_start,
                        period_end, value_decimal, currency, unit_scale, display_unit,
                        page_number, table_index, table_title, row_label,
                        column_label, locator_json, is_hand_checked, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        bound_fact_id,
                        document_version_id,
                        issuer.company_id,
                        fact.metric_key,
                        fact.metric_label,
                        fact.reporting_scope,
                        fact.period_label,
                        fact.period_start.isoformat() if fact.period_start else None,
                        fact.period_end.isoformat(),
                        str(fact.value_decimal),
                        fact.currency,
                        fact.unit_scale,
                        fact.display_unit,
                        fact.locator.page,
                        fact.locator.table,
                        fact.locator.table_title,
                        fact.locator.row,
                        fact.locator.column,
                        fact.locator.model_dump_json(),
                        1 if fact.is_hand_checked else 0,
                        now_iso,
                    ),
                )

            for idx, passage in enumerate(passages):
                bound_passage_id = f"{document_version_id}:passage:{idx + 1}"
                conn.execute(
                    """
                    INSERT INTO passages (
                        passage_id, document_version_id, company_id, section,
                        page_number, paragraph_index, locator_json, text_content, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        bound_passage_id,
                        document_version_id,
                        issuer.company_id,
                        passage.section,
                        passage.page_number,
                        passage.paragraph_index,
                        json.dumps(
                            {
                                "section": passage.section,
                                "page": passage.page_number,
                                "paragraph": passage.paragraph_index,
                            }
                        ),
                        passage.text_content,
                        now_iso,
                    ),
                )

            conn.execute(
                """
                INSERT INTO import_events (
                    event_id, idempotency_key, request_fingerprint,
                    document_version_id, company_id, provider, source_url,
                    content_sha256, outcome, detail, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"evt-{uuid.uuid4().hex[:12]}",
                    idempotency_key,
                    request_fingerprint,
                    document_version_id,
                    issuer.company_id,
                    manifest.provider,
                    manifest.source_url,
                    content_sha256,
                    "imported",
                    f"Imported {document_version_id} with {len(facts)} facts",
                    now_iso,
                ),
            )

            created_row = conn.execute(
                "SELECT * FROM document_versions WHERE document_version_id = ?",
                (document_version_id,),
            ).fetchone()
            assert created_row is not None
            return self._row_to_document(created_row), True

    def list_facts_for_document(self, document_version_id: str) -> list[FinancialFact]:
        with self._connect() as conn:
            doc_row = conn.execute(
                "SELECT permissions_json FROM document_versions WHERE document_version_id = ?",
                (document_version_id,),
            ).fetchone()
            if doc_row is None:
                return []
            perms = PermissionMatrix.model_validate_json(doc_row["permissions_json"])
            rows = conn.execute(
                """
                SELECT * FROM financial_facts
                WHERE document_version_id = ?
                ORDER BY page_number ASC, table_index ASC, fact_id ASC
                """,
                (document_version_id,),
            ).fetchall()
            return [_redact_fact(self._row_to_fact(r), perms) for r in rows]

    def list_passages_for_document(self, document_version_id: str) -> list[PassageRecord]:
        with self._connect() as conn:
            doc_row = conn.execute(
                "SELECT permissions_json FROM document_versions WHERE document_version_id = ?",
                (document_version_id,),
            ).fetchone()
            if doc_row is None:
                return []
            perms = PermissionMatrix.model_validate_json(doc_row["permissions_json"])
            rows = conn.execute(
                """
                SELECT * FROM passages
                WHERE document_version_id = ?
                ORDER BY page_number ASC, paragraph_index ASC
                """,
                (document_version_id,),
            ).fetchall()
            return [_redact_passage(self._row_to_passage(r), perms) for r in rows]

    def get_fact_with_document(self, fact_id: str) -> tuple[FinancialFact, DocumentVersion] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM financial_facts WHERE fact_id = ?",
                (fact_id,),
            ).fetchone()
            if row is None:
                return None
            doc_row = conn.execute(
                "SELECT * FROM document_versions WHERE document_version_id = ?",
                (row["document_version_id"],),
            ).fetchone()
            if doc_row is None:
                return None
            doc = self._row_to_document(doc_row)
            fact = _redact_fact(self._row_to_fact(row), doc.permissions)
            return fact, doc

    def review_fact(
        self,
        fact_id: str,
        payload: FactReviewRequest,
    ) -> tuple[FinancialFact, FactReviewRecord] | None:
        with self.write_transaction() as conn:
            found = self.get_fact_with_document(fact_id)
            if found is None:
                return None
            fact, doc = found
            if fact.currency.upper() == "UNKNOWN" or fact.unit_scale.lower() == "unknown":
                raise FactReviewUnitMismatchError(
                    f"Fact {fact_id} has unknown currency/unit scale ({fact.currency} {fact.unit_scale}) "
                    "and cannot pass candidate unit review"
                )
            if (
                payload.expected_currency != fact.currency
                or payload.expected_unit_scale != fact.unit_scale
            ):
                raise FactReviewUnitMismatchError(
                    f"Unit mismatch for {fact_id}: parsed {fact.currency} {fact.unit_scale}, "
                    f"review expected {payload.expected_currency} {payload.expected_unit_scale}"
                )

            checked_flag = 1 if payload.review_outcome == "confirmed_checked" else 0
            now_dt = datetime.now(UTC)
            review_id = f"frev-{uuid.uuid4().hex[:12]}"
            conn.execute(
                "UPDATE financial_facts SET is_hand_checked = ? WHERE fact_id = ?",
                (checked_flag, fact_id),
            )
            conn.execute(
                """
                INSERT INTO fact_reviews (
                    review_id, fact_id, document_version_id, company_id,
                    review_outcome, expected_currency, expected_unit_scale,
                    reviewed_by, review_notes, reviewed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    review_id,
                    fact_id,
                    doc.document_version_id,
                    doc.company_id,
                    payload.review_outcome,
                    payload.expected_currency,
                    payload.expected_unit_scale,
                    payload.reviewed_by,
                    payload.review_notes,
                    now_dt.isoformat(),
                ),
            )
            updated_pair = self.get_fact_with_document(fact_id)
        assert updated_pair is not None
        updated_fact, _ = updated_pair
        record = FactReviewRecord(
            review_id=review_id,
            fact_id=fact_id,
            document_version_id=doc.document_version_id,
            company_id=doc.company_id,
            review_outcome=payload.review_outcome,
            expected_currency=payload.expected_currency,
            expected_unit_scale=payload.expected_unit_scale,
            reviewed_by=payload.reviewed_by,
            review_notes=payload.review_notes,
            reviewed_at=now_dt,
        )
        return updated_fact, record

    def list_fact_reviews(self, company_id: str | None = None) -> list[FactReviewRecord]:
        with self._connect() as conn:
            if company_id:
                rows = conn.execute(
                    "SELECT * FROM fact_reviews WHERE company_id = ? ORDER BY reviewed_at DESC",
                    (company_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM fact_reviews ORDER BY reviewed_at DESC"
                ).fetchall()
            return [
                FactReviewRecord(
                    review_id=r["review_id"],
                    fact_id=r["fact_id"],
                    document_version_id=r["document_version_id"],
                    company_id=r["company_id"],
                    review_outcome=r["review_outcome"],
                    expected_currency=r["expected_currency"],
                    expected_unit_scale=r["expected_unit_scale"],
                    reviewed_by=r["reviewed_by"],
                    review_notes=r["review_notes"],
                    reviewed_at=datetime.fromisoformat(r["reviewed_at"]),
                )
                for r in rows
            ]

    def list_intelligence_feed(
        self,
        *,
        company_id: str | None = None,
        kind: FeedEventKind | None = None,
        quarantined_only: bool = False,
        from_cutoff: datetime | None = None,
        to_cutoff: datetime | None = None,
        limit: int | None = 100,
    ) -> list[FeedItem]:
        items: list[FeedItem] = []
        with self._connect() as conn:
            docs_meta = {
                str(r["document_version_id"]): (
                    str(r["provider"]),
                    "DEMO DATA" if int(r["is_synthetic"]) else "GENUINE FILING",
                )
                for r in conn.execute(
                    "SELECT document_version_id, provider, is_synthetic FROM document_versions"
                ).fetchall()
            }
            if kind in (None, "shield"):
                rows = conn.execute(
                    "SELECT * FROM shield_decisions"
                    + (" WHERE company_id = ?" if company_id else ""),
                    (company_id,) if company_id else (),
                ).fetchall()
                for r in rows:
                    doc_id = r["document_version_id"]
                    provider, mode = docs_meta.get(doc_id, (None, None))
                    p_row = conn.execute(
                        "SELECT text_content FROM passages WHERE document_version_id = ? LIMIT 1",
                        (doc_id,),
                    ).fetchone()
                    excerpt_preview = (
                        str(p_row["text_content"])[:220] if p_row is not None else None
                    )
                    items.append(
                        FeedItem(
                            item_id=f"shield:{r['decision_id']}",
                            kind="shield",
                            company_id=r["company_id"],
                            title=f"Shield {r['decision']} · {r['reason_code']}",
                            disposition=r["decision"],
                            reason=r["reason_detail"],
                            sentiment_polarity=r["sentiment_polarity"],
                            document_version_id=doc_id,
                            decision_id=r["decision_id"],
                            review_outcome=r["review_outcome"],
                            needed_corroboration=r["needed_corroboration"],
                            provider=provider,
                            data_mode=mode,
                            excerpt_preview=excerpt_preview,
                            occurred_at=datetime.fromisoformat(r["decided_at"]),
                        )
                    )

            if kind in (None, "shock"):
                s_rows = conn.execute(
                    """
                    SELECT se.event_id, se.report_id, se.event_json, rr.company_id
                    FROM shock_events se
                    JOIN research_reports rr ON rr.report_id = se.report_id
                    """
                    + (" WHERE rr.company_id = ?" if company_id else ""),
                    (company_id,) if company_id else (),
                ).fetchall()
                for r in s_rows:
                    ev = json.loads(r["event_json"])
                    shield_dec = ev.get("shield_decision") or {}
                    doc_id = shield_dec.get("document_version_id")
                    provider, mode = docs_meta.get(doc_id, (None, None)) if doc_id else (None, None)
                    items.append(
                        FeedItem(
                            item_id=f"shock:{r['event_id']}",
                            kind="shock",
                            company_id=r["company_id"],
                            title=f"ShockLab {ev['outcome']} · v{ev['parent_version']}"
                            + (f" → v{ev['new_version']}" if ev.get("new_version") else ""),
                            disposition=ev["outcome"],
                            reason=ev["reason"],
                            sentiment_polarity=shield_dec.get("sentiment_polarity"),
                            document_version_id=doc_id,
                            report_id=r["report_id"],
                            decision_id=shield_dec.get("decision_id"),
                            review_outcome=shield_dec.get("review_outcome"),
                            needed_corroboration=shield_dec.get("needed_corroboration"),
                            provider=provider,
                            data_mode="PAPER SIMULATION" if ev["outcome"] == "scenario" else mode,
                            occurred_at=datetime.fromisoformat(ev["created_at"]),
                        )
                    )

            if kind in (None, "import"):
                i_rows = conn.execute(
                    "SELECT * FROM import_events"
                    + (" WHERE company_id = ?" if company_id else ""),
                    (company_id,) if company_id else (),
                ).fetchall()
                for r in i_rows:
                    doc_id = r["document_version_id"]
                    _, mode = docs_meta.get(doc_id, (None, None)) if doc_id else (None, None)
                    items.append(
                        FeedItem(
                            item_id=f"import:{r['event_id']}",
                            kind="import",
                            company_id=r["company_id"],
                            title=f"Atlas import · {r['outcome']}",
                            disposition=r["outcome"],
                            reason=r["detail"],
                            document_version_id=doc_id,
                            provider=r["provider"],
                            data_mode=mode,
                            occurred_at=datetime.fromisoformat(r["created_at"]),
                        )
                    )

            if kind in (None, "run"):
                r_rows = conn.execute(
                    "SELECT * FROM council_runs"
                    + (" WHERE company_id = ?" if company_id else ""),
                    (company_id,) if company_id else (),
                ).fetchall()
                for r in r_rows:
                    items.append(
                        FeedItem(
                            item_id=f"run:{r['run_id']}",
                            kind="run",
                            company_id=r["company_id"],
                            title=f"Council run · {r['status']}",
                            disposition=r["status"],
                            reason=r["error_message"] or r["question"],
                            run_id=r["run_id"],
                            report_id=r["report_id"],
                            occurred_at=datetime.fromisoformat(r["updated_at"]),
                        )
                    )

            if kind in (None, "fact_review"):
                f_rows = conn.execute(
                    "SELECT * FROM fact_reviews"
                    + (" WHERE company_id = ?" if company_id else ""),
                    (company_id,) if company_id else (),
                ).fetchall()
                for r in f_rows:
                    doc_id = r["document_version_id"]
                    provider, mode = docs_meta.get(doc_id, (None, None))
                    items.append(
                        FeedItem(
                            item_id=f"fact_review:{r['review_id']}",
                            kind="fact_review",
                            company_id=r["company_id"],
                            title=f"Fact audit · {r['review_outcome']}",
                            disposition=r["review_outcome"],
                            reason=f"{r['fact_id']} ({r['expected_currency']} {r['expected_unit_scale']}): {r['review_notes']}",
                            document_version_id=doc_id,
                            provider=provider,
                            data_mode=mode,
                            occurred_at=datetime.fromisoformat(r["reviewed_at"]),
                        )
                    )

        if quarantined_only:
            items = [item for item in items if item.disposition in QUARANTINED_FEED_DISPOSITIONS]
        if from_cutoff is not None:
            from_utc = from_cutoff.astimezone(UTC)
            items = [item for item in items if item.occurred_at.astimezone(UTC) >= from_utc]
        if to_cutoff is not None:
            to_utc = to_cutoff.astimezone(UTC)
            items = [item for item in items if item.occurred_at.astimezone(UTC) <= to_utc]
        items.sort(key=lambda item: item.occurred_at, reverse=True)
        return items[:limit] if limit is not None else items

    def list_companies(self) -> list[CompanySummary]:
        with self._connect() as conn:
            issuers = conn.execute(
                "SELECT * FROM issuers ORDER BY display_name ASC"
            ).fetchall()
            summaries: list[CompanySummary] = []
            for issuer in issuers:
                cid = issuer["company_id"]
                docs = conn.execute(
                    "SELECT reporting_scope, is_synthetic FROM document_versions WHERE company_id = ?",
                    (cid,),
                ).fetchall()
                facts_cnt = int(
                    conn.execute(
                        "SELECT COUNT(*) FROM financial_facts WHERE company_id = ?",
                        (cid,),
                    ).fetchone()[0]
                )
                scopes = sorted({str(d["reporting_scope"]) for d in docs})
                summaries.append(
                    CompanySummary(
                        company_id=cid,
                        legal_name=issuer["legal_name"],
                        display_name=issuer["display_name"],
                        ticker=issuer["ticker"],
                        exchange=issuer["exchange"],
                        document_versions_count=len(docs),
                        facts_count=facts_cnt,
                        scopes=scopes,
                        has_synthetic_data=any(d["is_synthetic"] == 1 for d in docs),
                        has_genuine_data=any(d["is_synthetic"] == 0 for d in docs),
                    )
                )
            return summaries

    def get_company_detail(self, company_id: str) -> CompanyDetailResponse | None:
        with self._connect() as conn:
            issuer = conn.execute(
                "SELECT * FROM issuers WHERE company_id = ?",
                (company_id,),
            ).fetchone()
            if issuer is None:
                return None
            doc_rows = conn.execute(
                """
                SELECT * FROM document_versions
                WHERE company_id = ?
                ORDER BY created_at DESC, version_number DESC
                """,
                (company_id,),
            ).fetchall()
            facts_cnt = int(
                conn.execute(
                    "SELECT COUNT(*) FROM financial_facts WHERE company_id = ?",
                    (company_id,),
                ).fetchone()[0]
            )
            shield_rows = conn.execute(
                """
                SELECT decision_id, document_version_id, decision, reason_code, reason_detail,
                       review_outcome, needed_corroboration, decided_at
                FROM shield_decisions
                WHERE company_id = ?
                """,
                (company_id,),
            ).fetchall()
            docs = [self._row_to_document(r) for r in doc_rows]
            last_snapshot = max((d.observed_at for d in docs), default=None)
            return CompanyDetailResponse(
                company_id=issuer["company_id"],
                legal_name=issuer["legal_name"],
                display_name=issuer["display_name"],
                ticker=issuer["ticker"],
                exchange=issuer["exchange"],
                cik=issuer["cik"],
                cin=issuer["cin"],
                documents=docs,
                facts_count=facts_cnt,
                shield_decisions=[
                    ShieldDecisionRef(
                        decision_id=r["decision_id"],
                        document_version_id=r["document_version_id"],
                        decision=r["decision"],
                        reason_code=r["reason_code"],
                        reason_detail=r["reason_detail"],
                        review_outcome=r["review_outcome"],
                        needed_corroboration=r["needed_corroboration"],
                        decided_at=datetime.fromisoformat(r["decided_at"]),
                    )
                    for r in shield_rows
                ],
                last_snapshot_at=last_snapshot,
            )

    def query_evidence(
        self,
        *,
        company_id: str | None = None,
        document_version_id: str | None = None,
        metric_key: str | None = None,
        reporting_scope: str | None = None,
        cutoff: datetime | None = None,
        cutoff_mode: CutoffMode = "replay",
        include_unknown_publication_time: bool = False,
        query: str | None = None,
    ) -> tuple[list[tuple[FinancialFact, DocumentVersion]], list[PassageRecord], int, int]:
        with self._connect() as conn:
            clauses: list[str] = []
            params: list[str] = []
            if company_id:
                clauses.append("company_id = ?")
                params.append(company_id)
            if document_version_id:
                clauses.append("document_version_id = ?")
                params.append(document_version_id)
            if reporting_scope:
                clauses.append("reporting_scope = ?")
                params.append(reporting_scope)
            where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            doc_rows = conn.execute(
                f"SELECT * FROM document_versions {where_sql} ORDER BY created_at DESC",
                params,
            ).fetchall()

            eligible_docs: dict[str, DocumentVersion] = {}
            excluded_unknown = 0
            excluded_cutoff = 0
            cutoff_utc = cutoff.astimezone(UTC) if cutoff else None

            for d_row in doc_rows:
                doc = self._row_to_document(d_row)
                if cutoff_utc is not None:
                    if doc.publication_time_status == "unknown" or doc.published_at is None:
                        if not include_unknown_publication_time:
                            excluded_unknown += 1
                            continue
                    else:
                        if doc.published_at.astimezone(UTC) > cutoff_utc:
                            excluded_cutoff += 1
                            continue
                    if cutoff_mode == "replay" and doc.observed_at.astimezone(UTC) > cutoff_utc:
                        excluded_cutoff += 1
                        continue
                elif doc.publication_time_status == "unknown" and not include_unknown_publication_time:
                    excluded_unknown += 1
                    continue
                eligible_docs[doc.document_version_id] = doc

            if not eligible_docs:
                return [], [], excluded_unknown, excluded_cutoff

            placeholders = ",".join("?" for _ in eligible_docs)
            fact_params: list[str] = list(eligible_docs.keys())
            metric_sql = ""
            if metric_key:
                metric_sql = " AND metric_key = ?"
                fact_params.append(metric_key)

            fact_rows = conn.execute(
                f"""
                SELECT * FROM financial_facts
                WHERE document_version_id IN ({placeholders}){metric_sql}
                ORDER BY period_end ASC, page_number ASC, table_index ASC, fact_id ASC
                """,
                fact_params,
            ).fetchall()

            items: list[tuple[FinancialFact, DocumentVersion]] = []
            q_lower = (query or "").strip().lower()
            for f_row in fact_rows:
                doc = eligible_docs[f_row["document_version_id"]]
                fact = _redact_fact(self._row_to_fact(f_row), doc.permissions)
                if q_lower:
                    haystack = " ".join(
                        [
                            fact.metric_key,
                            fact.metric_label,
                            fact.period_label,
                            fact.display_unit,
                            fact.locator.row,
                            fact.locator.column,
                            fact.locator.excerpt,
                            doc.title,
                        ]
                    ).lower()
                    if q_lower not in haystack:
                        continue
                items.append((fact, doc))

            passage_rows = conn.execute(
                f"""
                SELECT * FROM passages
                WHERE document_version_id IN ({placeholders})
                ORDER BY page_number ASC, paragraph_index ASC
                """,
                list(eligible_docs.keys()),
            ).fetchall()
            passages = []
            for p_row in passage_rows:
                p_obj = _redact_passage(
                    self._row_to_passage(p_row),
                    eligible_docs[p_row["document_version_id"]].permissions,
                )
                if q_lower and q_lower not in f"{p_obj.section} {p_obj.text_content}".lower():
                    continue
                passages.append(p_obj)
            return items, passages, excluded_unknown, excluded_cutoff

    def list_source_statuses(self) -> tuple[list[SourceStatusItem], list[ImportEventSummary], dict[str, int]]:
        with self._connect() as conn:
            p_rows = conn.execute(
                "SELECT * FROM source_statuses ORDER BY provider_kind ASC, provider_id ASC"
            ).fetchall()
            e_rows = conn.execute(
                "SELECT * FROM import_events ORDER BY created_at DESC LIMIT 20"
            ).fetchall()
            counts_row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN is_synthetic = 1 THEN 1 ELSE 0 END) AS synthetic_cnt,
                    SUM(CASE WHEN is_synthetic = 0 THEN 1 ELSE 0 END) AS genuine_cnt,
                    SUM(CASE WHEN publication_time_status = 'unknown' THEN 1 ELSE 0 END) AS unknown_pub_cnt
                FROM document_versions
                """
            ).fetchone()

            providers = [
                SourceStatusItem(
                    provider_id=r["provider_id"],
                    provider_name=r["provider_name"],
                    provider_kind=r["provider_kind"],
                    status=r["status"],
                    last_checked_at=datetime.fromisoformat(r["last_checked_at"]),
                    last_success_at=(
                        datetime.fromisoformat(r["last_success_at"])
                        if r["last_success_at"]
                        else None
                    ),
                    last_error_code=r["last_error_code"],
                    last_error_message=r["last_error_message"],
                    terms_summary=r["terms_summary"],
                )
                for r in p_rows
            ]
            events = [
                ImportEventSummary(
                    event_id=r["event_id"],
                    idempotency_key=r["idempotency_key"],
                    document_version_id=r["document_version_id"],
                    company_id=r["company_id"],
                    provider=r["provider"],
                    outcome=r["outcome"],
                    detail=r["detail"],
                    created_at=datetime.fromisoformat(r["created_at"]),
                )
                for r in e_rows
            ]
            counts = {
                "total": int(counts_row["total"] or 0),
                "synthetic": int(counts_row["synthetic_cnt"] or 0),
                "genuine": int(counts_row["genuine_cnt"] or 0),
                "unknown_pub": int(counts_row["unknown_pub_cnt"] or 0),
            }
            return providers, events, counts

    @staticmethod
    def _row_to_document(row: sqlite3.Row) -> DocumentVersion:
        return DocumentVersion(
            document_version_id=row["document_version_id"],
            document_id=row["document_id"],
            version_number=row["version_number"],
            version_label=row["version_label"],
            company_id=row["company_id"],
            title=row["title"],
            filing_type=row["filing_type"],
            reporting_scope=row["reporting_scope"],
            accounting_standard=row["accounting_standard"],
            period_label=row["period_label"],
            period_start=date.fromisoformat(row["period_start"]) if row["period_start"] else None,
            period_end=date.fromisoformat(row["period_end"]) if row["period_end"] else None,
            published_at=datetime.fromisoformat(row["published_at"]) if row["published_at"] else None,
            publication_time_status=row["publication_time_status"],
            observed_at=datetime.fromisoformat(row["observed_at"]),
            content_sha256=row["content_sha256"],
            byte_size=row["byte_size"],
            media_type=row["media_type"],
            source_url=row["source_url"],
            provider=row["provider"],
            usage_basis=row["usage_basis"],
            attribution=row["attribution"],
            is_synthetic=bool(row["is_synthetic"]),
            source_trust_tier=row["source_trust_tier"],
            source_origin_id=row["source_origin_id"],
            corroborated_by_document_ids=json.loads(row["corroborated_by_json"]),
            permissions=PermissionMatrix.model_validate_json(row["permissions_json"]),
            extraction_status=row["extraction_status"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    @staticmethod
    def _row_to_fact(row: sqlite3.Row) -> FinancialFact:
        return FinancialFact(
            fact_id=row["fact_id"],
            document_version_id=row["document_version_id"],
            company_id=row["company_id"],
            metric_key=row["metric_key"],
            metric_label=row["metric_label"],
            reporting_scope=row["reporting_scope"],
            period_label=row["period_label"],
            period_start=date.fromisoformat(row["period_start"]) if row["period_start"] else None,
            period_end=date.fromisoformat(row["period_end"]),
            value_decimal=Decimal(row["value_decimal"]),
            currency=row["currency"],
            unit_scale=row["unit_scale"],
            display_unit=row["display_unit"],
            locator=CellLocator.model_validate_json(row["locator_json"]),
            is_hand_checked=bool(row["is_hand_checked"]),
        )

    @staticmethod
    def _row_to_passage(row: sqlite3.Row) -> PassageRecord:
        return PassageRecord(
            passage_id=row["passage_id"],
            document_version_id=row["document_version_id"],
            company_id=row["company_id"],
            section=row["section"],
            page_number=row["page_number"],
            paragraph_index=row["paragraph_index"],
            text_content=row["text_content"],
        )
