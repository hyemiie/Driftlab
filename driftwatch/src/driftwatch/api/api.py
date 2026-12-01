"""API-key ingestion plus user-authenticated performance reporting."""
from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from driftwatch.db.models import PredictionRow
from driftwatch.services.drift.engine import score_and_persist_window
from driftwatch.services.decisions import evaluate_if_configured
from .deps import ProjectContext, get_project_access, get_project_context, get_session
from .ingest import ReferenceProfileChanged, ingest_predictions
from .labels import ingest_labels
from .performance import compute_window_metrics
from .schemas import (
    LabelsRequest, LabelsResponse, PerformanceResponse,
    PredictLogRequest, PredictLogResponse,
)

router = APIRouter(prefix="/api/v1", tags=["ingest"])


@router.post("/predict-log", response_model=PredictLogResponse)
def predict_log(
    req: PredictLogRequest,
    reference_window_id: uuid.UUID | None = Query(None),
    ctx: ProjectContext = Depends(get_project_context),
    session: Session = Depends(get_session),
) -> PredictLogResponse:
    try:
        result = ingest_predictions(
            session, ctx.project_id, ctx.task, ctx.reference, req.items,
            window_size=ctx.window_size, reference_profile_id=ctx.reference_profile_id,
        )
        accepted = [item.row_id for item in result.results if item.status == "accepted"]
        if accepted:
            window_ids = session.scalars(
                select(PredictionRow.window_id).where(
                    PredictionRow.project_id == ctx.project_id,
                    PredictionRow.row_id.in_(accepted),
                ).distinct()
            ).all()
            schema_findings = [
                finding.model_dump()
                for finding in result.findings
                if finding.code in {"new_column", "missing_column", "type_mismatch"}
            ]
            for window_id in window_ids:
                score_and_persist_window(
                    session, window_id, reference_window_id=reference_window_id,
                    schema_findings=schema_findings,
                )
            evaluate_if_configured(session, ctx.project_id)
        session.commit()
        return result
    except ReferenceProfileChanged:
        session.rollback()
        raise HTTPException(status_code=409, detail="The window uses a different reference profile") from None
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/labels", response_model=LabelsResponse)
def post_labels(
    req: LabelsRequest,
    ctx: ProjectContext = Depends(get_project_context),
    session: Session = Depends(get_session),
) -> LabelsResponse:
    result = ingest_labels(session, ctx.project_id, ctx.task, req.items)
    if result.updated:
        evaluate_if_configured(session, ctx.project_id)
    session.commit()
    return result


@router.get("/projects/{project_id}/performance", response_model=PerformanceResponse)
def performance(
    project_id: uuid.UUID,
    window_size: str | None = Query(None, pattern="^(day|week|batch)$"),
    since: datetime | None = None,
    until: datetime | None = None,
    min_labels: int = Query(30, ge=1),
    positive_label: str | None = Query(None, max_length=200),
    model_version: str | None = Query(None, max_length=100),
    ctx: ProjectContext = Depends(get_project_access),
    session: Session = Depends(get_session),
) -> PerformanceResponse:
    size = window_size or ctx.window_size
    windows = compute_window_metrics(
        session, ctx.project_id, ctx.task, window_size=size, since=since, until=until,
        model_version=model_version, min_labels=min_labels, positive_label=positive_label,
    )
    return PerformanceResponse(task=ctx.task, window_size=size, min_labels=min_labels, windows=windows)
