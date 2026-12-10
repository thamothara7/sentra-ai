"""Serve the last committed, measured synthetic benchmark artifact."""

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])
REPORT = Path(__file__).resolve().parents[2] / "evaluation" / "reports" / "synthetic-v1.json"


@router.get("/sentrabench")
def get_sentrabench() -> dict[str, Any]:
    try:
        report: dict[str, Any] = json.loads(REPORT.read_text())
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="Measured benchmark artifact unavailable") from exc
    return report
