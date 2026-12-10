"""Validate one genuine RBI disclosure through Atlas, Shield and Lens.

Run from the repository checkout. Source bytes stay in a temporary local database.
"""

import json
import tempfile
from pathlib import Path
from time import perf_counter
from typing import Any

from fastapi.testclient import TestClient

from sentra_api.api.app import create_app
from sentra_api.config import SentraSettings

SOURCE_URL = "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=63287"


def main() -> int:
    manifest = {
        "document_id": "rbi-mpc-august-2026",
        "title": "RBI Monetary Policy Committee resolution, 5 August 2026",
        "filing_type": "monetary_policy_statement",
        "issuer": {
            "company_id": "reserve-bank-of-india",
            "legal_name": "Reserve Bank of India",
            "display_name": "RBI",
        },
        "reporting_scope": "Other",
        "period_label": "MPC 3–5 August 2026",
        "period_end": "2026-08-05",
        # The RBI page gives a day, but not a precise time. End-of-day is conservative.
        "published_at": "2026-08-05T23:59:59+05:30",
        "publication_time_status": "known",
        "source_url": SOURCE_URL,
        "provider": "Reserve Bank of India",
        "usage_basis": "RBI copyright policy permits accurate reproduction with attribution, excluding third-party material",
        "attribution": "Reserve Bank of India, Monetary Policy Committee resolution, 5 August 2026",
        "source_trust_tier": "official_macro",
        "permissions": {
            "retrieval": "allowed",
            "retention": "allowed",
            "excerpt_display": "allowed",
            "model_processing": "unknown",
            "public_export": "denied",
        },
    }
    with tempfile.TemporaryDirectory(prefix="sentra-rbi-probe-") as temp_dir:
        settings = SentraSettings(data_dir=Path(temp_dir))
        started = perf_counter()
        with TestClient(create_app(settings)) as client:
            imported = client.post(
                "/api/imports/fetch",
                json={
                    "manifest": manifest,
                    "provider_id": "rbi-publications",
                    "url": SOURCE_URL,
                    "idempotency_key": "rbi-mpc-august-2026",
                },
            )
            if imported.status_code != 201:
                print(json.dumps({"status": "import_failed", "http_status": imported.status_code, "detail": imported.json()}))
                return 1
            item: dict[str, Any] = imported.json()
            document_id = item["document_version"]["document_version_id"]
            observed_at = item["document_version"]["observed_at"]
            shield = next(
                decision
                for decision in client.get("/api/shield/decisions").json()
                if decision["document_version_id"] == document_id
            )
            query = {
                "company_id": "reserve-bank-of-india",
                "question": "What policy repo rate did the MPC keep unchanged in August 2026?",
                "as_of": observed_at,
                "cutoff_mode": "replay",
                "limit": 10,
            }
            bundle = client.post("/api/lens/retrieve", json=query).json()
            before_observation = client.post(
                "/api/lens/retrieve",
                json={**query, "as_of": "2026-08-05", "cutoff_mode": "replay"},
            ).json()
            # Retain only IDs and a hand-checked expected phrase, not the RBI text.
            matches = [
                hit for hit in bundle["ranked_passages"]
                if "5.25" in hit["passage"]["text_content"]
                and "repo" in hit["passage"]["text_content"].lower()
            ]
            report = {
                "status": "passed" if (
                    shield["decision"] == "eligible"
                    and item["facts_count"] == 0
                    and document_id in {doc["document_version_id"] for doc in bundle["eligible_documents"]}
                    and matches
                    and not before_observation["eligible_documents"]
                ) else "failed",
                "source_url": SOURCE_URL,
                "source_title": manifest["title"],
                "provider": manifest["provider"],
                "observed_at": observed_at,
                "publication_time_assumption": manifest["published_at"],
                "content_sha256": item["document_version"]["content_sha256"],
                "document_version_id": document_id,
                "shield_decision": shield["decision"],
                "facts_count": item["facts_count"],
                "passage_count": item["passages_count"],
                "matching_passage_ids": [hit["passage"]["passage_id"] for hit in matches],
                "pre_observation_replay_sources": len(before_observation["eligible_documents"]),
                "elapsed_ms": round((perf_counter() - started) * 1000, 3),
            }
            print(json.dumps(report, indent=2))
            return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
