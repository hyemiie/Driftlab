"""Project owner endpoints for baseline setup, health decisions and alert history."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from driftwatch.api.deps import get_current_user, get_owned_project
from driftwatch.api.schemas import PerformanceBaselineRequest
from driftwatch.db.models import AlertEvent, DriftResult, MonitoringDecision, PerformanceBaseline, User
from driftwatch.db.session import get_db
from driftwatch.services.decisions import evaluate_project, set_performance_baseline

router = APIRouter(prefix="/projects/{project_id}", tags=["monitoring"])


def _baseline_out(row: PerformanceBaseline) -> dict:
    return {
        "project_id": row.project_id,
        "task_type": row.task_type,
        "metrics": row.metrics,
        "window_ids": row.window_ids,
        "n_labeled": row.n_labeled,
        "positive_label": row.positive_label,
        "model_version": row.model_version,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


@router.post("/performance/baseline")
def create_performance_baseline(
    project_id: UUID,
    body: PerformanceBaselineRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = get_owned_project(project_id, user, db)
    try:
        baseline = set_performance_baseline(
            db, project, body.window_ids, positive_label=body.positive_label,
            model_version=body.model_version,
        )
        db.commit()
        db.refresh(baseline)
        return _baseline_out(baseline)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/performance/baseline")
def get_performance_baseline(
    project_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    get_owned_project(project_id, user, db)
    baseline = db.scalar(select(PerformanceBaseline).where(PerformanceBaseline.project_id == project_id))
    if baseline is None:
        raise HTTPException(status_code=404, detail="No performance baseline has been set")
    return _baseline_out(baseline)


@router.post("/monitoring/evaluate")
def evaluate_health(
    project_id: UUID,
    persistence_windows: int = Query(default=3, ge=1, le=12),
    min_labels: int = Query(default=30, ge=1),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = get_owned_project(project_id, user, db)
    try:
        decision = evaluate_project(
            db, project, persistence_windows=persistence_windows, min_labels=min_labels
        )
        db.commit()
        return {
            "project_id": project.id,
            "window_id": decision.window_id,
            "status": decision.status,
            "consecutive_drift_windows": decision.consecutive_drift_windows,
            "persistence_windows": persistence_windows,
            "retraining_recommended": decision.retraining_recommended,
            "reason": decision.reason,
            "metrics": decision.metrics,
            "created_at": decision.created_at,
        }
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/monitoring/health")
def get_latest_health(
    project_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    get_owned_project(project_id, user, db)
    decision = db.scalar(
        select(MonitoringDecision).where(MonitoringDecision.project_id == project_id)
        .order_by(MonitoringDecision.created_at.desc()).limit(1)
    )
    if decision is None:
        raise HTTPException(status_code=404, detail="No health decision yet; call monitoring/evaluate")
    return {
        "project_id": decision.project_id,
        "window_id": decision.window_id,
        "status": decision.status,
        "consecutive_drift_windows": decision.consecutive_drift_windows,
        "retraining_recommended": decision.retraining_recommended,
        "reason": decision.reason,
        "metrics": decision.metrics,
        "created_at": decision.created_at,
    }


@router.get("/monitoring/alerts")
def get_alert_history(
    project_id: UUID,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    get_owned_project(project_id, user, db)
    rows = db.scalars(
        select(AlertEvent).where(AlertEvent.project_id == project_id)
        .order_by(AlertEvent.created_at.desc()).limit(limit)
    ).all()
    return {"alerts": [
        {"id": row.id, "decision_id": row.decision_id, "status": row.status,
         "delivery_status": row.delivery_status, "detail": row.detail,
         "payload": row.payload, "created_at": row.created_at}
        for row in rows
    ]}


@router.get("/drift-results")
def get_drift_results(
    project_id: UUID,
    window_id: UUID | None = None,
    scope: str | None = Query(default=None, pattern="^(feature|prediction|schema)$"),
    severity: str | None = Query(
        default=None,
        pattern="^(no_drift|insufficient_data|warning|critical)$",
    ),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    get_owned_project(project_id, user, db)

    query = select(DriftResult).where(
        DriftResult.project_id == project_id
    )

    if window_id is not None:
        query = query.where(DriftResult.window_id == window_id)
    if scope is not None:
        query = query.where(DriftResult.scope == scope)
    if severity is not None:
        query = query.where(DriftResult.severity == severity)

    rows = db.scalars(
        query.order_by(DriftResult.created_at.desc()).limit(limit)
    ).all()

    return {
        "drift_results": [
            {
                "id": row.id,
                "column_name": row.column_name,
                "metric": row.metric,
                "scope": row.scope,
                "score": row.value,
                "p_value": row.p_value,
                "adjusted_p_value": row.adjusted_p_value,
                "severity": row.severity,
                "reference": {
                    "kind": row.reference_kind,
                    "profile_id": row.reference_profile_id,
                    "window_id": row.reference_window_id,
                },
                "window_id": row.window_id,
                "details": row.details,
                "created_at": row.created_at,
            }
            for row in rows
        ]
    }