"""SQLite persistence for Council runs, checkpoints, ordered events, and reports."""

import json
import sqlite3
import uuid
from datetime import UTC, datetime
from typing import Any, Literal, cast

from sentra_api.contracts.phase5 import (
    AnalystArgument,
    CreateResearchRunRequest,
    ExecutionMode,
    GrowthCalculationResult,
    JudgeSynthesis,
    ModelExecutionMetadata,
    ResearchReportRecord,
    ResearchRunDetailResponse,
    ResearchRunSummary,
    RunEvent,
    RunStatus,
    SourceSnapshot,
)
from sentra_api.storage.sqlite import IdempotencyConflictError, SentraRepository


class Phase5Repository:
    """Typed repository for durable Council execution and immutable reports."""

    def __init__(self, base_repo: SentraRepository) -> None:
        self._repo = base_repo

    def create_or_get_idempotent_run(
        self,
        *,
        run_id: str,
        req: CreateResearchRunRequest,
        request_fingerprint: str,
        checkpoint: dict[str, Any],
    ) -> tuple[ResearchRunSummary, bool]:
        now = datetime.now(UTC).isoformat()
        with self._repo.connect() as conn:
            if req.idempotency_key:
                existing = conn.execute(
                    "SELECT * FROM council_runs WHERE idempotency_key = ?",
                    (req.idempotency_key,),
                ).fetchone()
                if existing is not None:
                    if existing["request_fingerprint"] != request_fingerprint:
                        raise IdempotencyConflictError(
                            "Idempotency key already used for a different research request"
                        )
                    return self._row_to_summary(existing), False

            conn.execute(
                """
                INSERT INTO council_runs (
                    run_id, idempotency_key, request_fingerprint, company_id,
                    question, as_of, cutoff_mode, reporting_scope, status,
                    checkpoint_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    req.idempotency_key,
                    request_fingerprint,
                    req.company_id,
                    req.question,
                    req.as_of,
                    req.cutoff_mode,
                    req.reporting_scope,
                    "running",
                    json.dumps(checkpoint),
                    now,
                    now,
                ),
            )
            created = conn.execute(
                "SELECT * FROM council_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            assert created is not None
            return self._row_to_summary(created), True

    def append_event(
        self,
        *,
        run_id: str,
        stage: str,
        status: Literal["info", "completed", "paused", "warning", "failed"],
        detail: str,
    ) -> RunEvent:
        now_dt = datetime.now(UTC)
        event_id = f"revt-{uuid.uuid4().hex[:12]}"
        with self._repo.write_transaction() as conn:
            seq_row = conn.execute(
                "SELECT COALESCE(MAX(sequence), 0) + 1 FROM run_events WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            seq = int(seq_row[0])
            conn.execute(
                """
                INSERT INTO run_events (
                    event_id, run_id, sequence, stage, status, detail, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (event_id, run_id, seq, stage, status, detail, now_dt.isoformat()),
            )
        return RunEvent(
            event_id=event_id,
            run_id=run_id,
            sequence=seq,
            stage=stage,
            status=status,
            detail=detail,
            created_at=now_dt,
        )

    def update_run_state(
        self,
        *,
        run_id: str,
        status: RunStatus | None = None,
        execution_mode: ExecutionMode | None = None,
        source_snapshot: SourceSnapshot | None = None,
        growth: GrowthCalculationResult | None = None,
        model_metadata: ModelExecutionMetadata | None = None,
        checkpoint: dict[str, Any] | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> None:
        now = datetime.now(UTC).isoformat()
        with self._repo.connect() as conn:
            row = conn.execute(
                "SELECT * FROM council_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            if row is None:
                return
            conn.execute(
                """
                UPDATE council_runs
                SET status = ?,
                    execution_mode = ?,
                    source_snapshot_json = ?,
                    growth_json = ?,
                    model_metadata_json = ?,
                    checkpoint_json = ?,
                    error_code = ?,
                    error_message = ?,
                    updated_at = ?
                WHERE run_id = ?
                """,
                (
                    status if status is not None else row["status"],
                    execution_mode if execution_mode is not None else row["execution_mode"],
                    (
                        source_snapshot.model_dump_json()
                        if source_snapshot is not None
                        else row["source_snapshot_json"]
                    ),
                    growth.model_dump_json() if growth is not None else row["growth_json"],
                    (
                        model_metadata.model_dump_json()
                        if model_metadata is not None
                        else row["model_metadata_json"]
                    ),
                    json.dumps(checkpoint) if checkpoint is not None else row["checkpoint_json"],
                    error_code if error_code is not None else row["error_code"],
                    error_message if error_message is not None else row["error_message"],
                    now,
                    run_id,
                ),
            )

    def claim_paused_run_for_resume(
        self, *, run_id: str, checkpoint: dict[str, Any]
    ) -> bool:
        """Atomically transition a paused run to running so concurrent resumes cannot race."""
        now = datetime.now(UTC).isoformat()
        with self._repo.write_transaction() as conn:
            cur = conn.execute(
                """
                UPDATE council_runs
                SET status = 'running', checkpoint_json = ?, updated_at = ?
                WHERE run_id = ? AND status = 'paused'
                """,
                (json.dumps(checkpoint), now, run_id),
            )
            return cur.rowcount == 1

    def save_role_output(
        self,
        *,
        run_id: str,
        role: str,
        revision: int,
        provider_id: str,
        model_id: str,
        output_json: str,
    ) -> None:
        now = datetime.now(UTC).isoformat()
        with self._repo.connect() as conn:
            conn.execute(
                """
                INSERT INTO council_outputs (
                    output_id, run_id, role, revision, provider_id, model_id, output_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id, role, revision) DO UPDATE SET
                    provider_id = excluded.provider_id,
                    model_id = excluded.model_id,
                    output_json = excluded.output_json
                """,
                (
                    f"out-{uuid.uuid4().hex[:12]}",
                    run_id,
                    role,
                    revision,
                    provider_id,
                    model_id,
                    output_json,
                    now,
                ),
            )

    def publish_report_atomically(
        self,
        *,
        report: ResearchReportRecord,
        checkpoint: dict[str, Any],
    ) -> ResearchReportRecord:
        """Atomically persist report v1, terminal event, and run published status."""
        now = datetime.now(UTC)
        with self._repo.connect() as conn:
            existing = conn.execute(
                "SELECT report_json FROM research_reports WHERE run_id = ?",
                (report.run_id,),
            ).fetchone()
            if existing is not None:
                return ResearchReportRecord.model_validate_json(existing["report_json"])

            conn.execute(
                """
                INSERT INTO research_reports (
                    report_id, run_id, company_id, version, report_json, published_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    report.report_id,
                    report.run_id,
                    report.company_id,
                    report.version,
                    report.model_dump_json(),
                    report.published_at.astimezone(UTC).isoformat(),
                ),
            )
            seq_row = conn.execute(
                "SELECT COALESCE(MAX(sequence), 0) + 1 FROM run_events WHERE run_id = ?",
                (report.run_id,),
            ).fetchone()
            seq = int(seq_row[0])
            conn.execute(
                """
                INSERT INTO run_events (
                    event_id, run_id, sequence, stage, status, detail, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"revt-{uuid.uuid4().hex[:12]}",
                    report.run_id,
                    seq,
                    "report_published",
                    "completed",
                    f"Published report {report.report_id} ({report.version})",
                    now.isoformat(),
                ),
            )
            conn.execute(
                """
                UPDATE council_runs
                SET status = 'published',
                    report_id = ?,
                    model_metadata_json = ?,
                    checkpoint_json = ?,
                    updated_at = ?
                WHERE run_id = ?
                """,
                (
                    report.report_id,
                    report.model_metadata.model_dump_json(),
                    json.dumps(checkpoint),
                    now.isoformat(),
                    report.run_id,
                ),
            )
        return report

    def get_run_detail(
        self,
        run_id: str,
        *,
        after_sequence: int = 0,
    ) -> ResearchRunDetailResponse | None:
        with self._repo.connect() as conn:
            row = conn.execute(
                "SELECT * FROM council_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            if row is None:
                return None

            e_rows = conn.execute(
                """
                SELECT * FROM run_events
                WHERE run_id = ? AND sequence > ?
                ORDER BY sequence ASC
                """,
                (run_id, after_sequence),
            ).fetchall()

            o_rows = conn.execute(
                """
                SELECT * FROM council_outputs
                WHERE run_id = ?
                ORDER BY revision ASC, created_at ASC
                """,
                (run_id,),
            ).fetchall()

            r_row = conn.execute(
                "SELECT report_json FROM research_reports WHERE run_id = ?",
                (run_id,),
            ).fetchone()

        arguments: list[AnalystArgument] = []
        judge_synthesis: JudgeSynthesis | None = None
        for o_row in o_rows:
            role = str(o_row["role"])
            if role in {"bull", "bear", "skeptic"}:
                arguments.append(AnalystArgument.model_validate_json(o_row["output_json"]))
            elif role == "judge":
                judge_synthesis = JudgeSynthesis.model_validate_json(o_row["output_json"])

        return ResearchRunDetailResponse(
            run=self._row_to_summary(row),
            source_snapshot=(
                SourceSnapshot.model_validate_json(row["source_snapshot_json"])
                if row["source_snapshot_json"]
                else None
            ),
            growth_calculation=(
                GrowthCalculationResult.model_validate_json(row["growth_json"])
                if row["growth_json"]
                else None
            ),
            model_metadata=(
                ModelExecutionMetadata.model_validate_json(row["model_metadata_json"])
                if row["model_metadata_json"]
                else None
            ),
            arguments=arguments,
            judge_synthesis=judge_synthesis,
            events=[
                RunEvent(
                    event_id=er["event_id"],
                    run_id=er["run_id"],
                    sequence=er["sequence"],
                    stage=er["stage"],
                    status=er["status"],
                    detail=er["detail"],
                    created_at=datetime.fromisoformat(er["created_at"]),
                )
                for er in e_rows
            ],
            report=(
                ResearchReportRecord.model_validate_json(r_row["report_json"])
                if r_row is not None
                else None
            ),
            checkpoint_state=cast(dict[str, Any], json.loads(row["checkpoint_json"])),
        )

    def list_runs(self, company_id: str | None = None) -> list[ResearchRunSummary]:
        with self._repo.connect() as conn:
            if company_id:
                rows = conn.execute(
                    "SELECT * FROM council_runs WHERE company_id = ? ORDER BY created_at DESC",
                    (company_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM council_runs ORDER BY created_at DESC"
                ).fetchall()
            return [self._row_to_summary(r) for r in rows]

    def get_report(self, report_id: str) -> ResearchReportRecord | None:
        with self._repo.connect() as conn:
            row = conn.execute(
                "SELECT report_json FROM research_reports WHERE report_id = ?",
                (report_id,),
            ).fetchone()
            if row is None:
                return None
            return ResearchReportRecord.model_validate_json(row["report_json"])

    def get_raw_run_row(self, run_id: str) -> sqlite3.Row | None:
        with self._repo.connect() as conn:
            row = conn.execute(
                "SELECT * FROM council_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            return cast(sqlite3.Row | None, row)

    @staticmethod
    def _row_to_summary(row: sqlite3.Row) -> ResearchRunSummary:
        return ResearchRunSummary(
            run_id=row["run_id"],
            company_id=row["company_id"],
            question=row["question"],
            as_of=row["as_of"],
            cutoff_mode=row["cutoff_mode"],
            reporting_scope=row["reporting_scope"],
            status=row["status"],
            execution_mode=row["execution_mode"],
            report_id=row["report_id"],
            error_code=row["error_code"],
            error_message=row["error_message"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )
