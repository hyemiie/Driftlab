"""Performance baseline comparisons, health state, persistence and webhook alerts."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from driftwatch.config import settings
from driftwatch.db.models import (
    AlertEvent, DriftResult, MonitoringDecision, PerformanceBaseline,
    Project, Window,
)
from driftwatch.api.performance import compute_window_metrics


def _aggregate_baseline(metrics: list, task: str) -> tuple[dict[str, float], int]:
    total = sum(item.n_labeled for item in metrics)
    if not total:
        raise ValueError("Selected windows contain no labeled predictions")
    if task == "regression":
        names = ("mae", "rmse", "mape_percent", "bias")
    else:
        names = ("accuracy", "macro_f1", "macro_precision", "macro_recall", "auc")
    result: dict[str, float] = {}
    for name in names:
        values = [(getattr(item, name), item.n_labeled) for item in metrics]
        values = [(float(value), weight) for value, weight in values if value is not None and weight]
        if not values:
            continue
        if name == "rmse":
            result[name] = (sum(value * value * weight for value, weight in values) /
                            sum(weight for _, weight in values)) ** 0.5
        else:
            result[name] = sum(value * weight for value, weight in values) / sum(weight for _, weight in values)
    return result, total


def set_performance_baseline(
    session: Session,
    project: Project,
    window_ids: list[UUID],
    *,
    positive_label: str | None = None,
    model_version: str | None = None,
) -> PerformanceBaseline:
    size = project.window_size if project.window_size in {"day", "week", "batch"} else "day"
    metrics = compute_window_metrics(
        session, project.id, project.task_type.value, window_size=size, min_labels=1,
        window_ids=window_ids, positive_label=positive_label, model_version=model_version,
    )
    if {item.window_id for item in metrics} != set(window_ids):
        raise ValueError("Every selected baseline window must contain logged predictions")
    if model_version is None and any(item.n_model_versions > 1 for item in metrics):
        raise ValueError("Select a model_version when baseline windows contain multiple model versions")
    values, n_labeled = _aggregate_baseline(metrics, project.task_type.value)
    if project.task_type.value == "classification" and positive_label:
        if not any(item.auc is not None for item in metrics):
            raise ValueError("AUC needs both positive and negative labels and prediction_score values")
    baseline = session.scalar(select(PerformanceBaseline).where(PerformanceBaseline.project_id == project.id))
    if baseline is None:
        baseline = PerformanceBaseline(
            project_id=project.id, task_type=project.task_type.value,
            metrics=values, window_ids=[str(value) for value in window_ids],
            n_labeled=n_labeled, positive_label=positive_label, model_version=model_version,
        )
        session.add(baseline)
    else:
        baseline.task_type = project.task_type.value
        baseline.metrics = values
        baseline.window_ids = [str(value) for value in window_ids]
        baseline.n_labeled = n_labeled
        baseline.positive_label = positive_label
        baseline.model_version = model_version
        baseline.updated_at = datetime.now(timezone.utc)
    return baseline


def _performance_changes(current, baseline: dict[str, float], task: str) -> tuple[list[str], list[str], dict[str, Any]]:
    high_is_bad = {"mae", "rmse", "mape_percent"} if task == "regression" else set()
    low_is_bad = {"accuracy", "macro_f1", "macro_precision", "macro_recall", "auc"} if task != "regression" else set()
    warnings: list[str] = []
    degradations: list[str] = []
    comparisons: dict[str, Any] = {}
    for metric, base in baseline.items():
        value = getattr(current, metric, None)
        if value is None:
            continue
        current_value = float(value)
        if metric in high_is_bad:
            delta = current_value - base
        elif metric in low_is_bad:
            delta = base - current_value
        else:
            continue
        relative = delta / max(abs(base), 1e-6)
        comparisons[metric] = {
            "baseline": float(base), "current": current_value,
            "change": float(delta), "relative_degradation": float(relative),
        }
        if relative >= 0.10:
            degradations.append(metric)
        elif relative >= 0.05:
            warnings.append(metric)
    return warnings, degradations, comparisons


def _emit_webhook(session: Session, project_id: UUID, decision: MonitoringDecision, payload: dict) -> None:
    url = settings.alert_webhook_url
    if not url:
        session.add(AlertEvent(
            project_id=project_id, decision_id=decision.id, status=decision.status,
            delivery_status="not_configured", detail="No alert webhook is configured", payload=payload,
        ))
        return
    headers = {"Content-Type": "application/json"}
    if settings.alert_webhook_secret:
        headers["X-Driftwatch-Webhook-Secret"] = settings.alert_webhook_secret
    try:
        response = httpx.post(url, json=payload, headers=headers, timeout=5.0)
        delivery = "delivered" if 200 <= response.status_code < 300 else "failed"
        detail = f"HTTP {response.status_code}"
    except Exception as exc:  # failed alerts must not roll back the stored monitoring decision
        delivery, detail = "failed", type(exc).__name__
    session.add(AlertEvent(
        project_id=project_id, decision_id=decision.id, status=decision.status,
        delivery_status=delivery, detail=detail, payload=payload,
    ))


def evaluate_project(
    session: Session,
    project: Project,
    *,
    persistence_windows: int = 3,
    min_labels: int = 30,
) -> MonitoringDecision:
    baseline = session.scalar(select(PerformanceBaseline).where(PerformanceBaseline.project_id == project.id))
    if baseline is None:
        raise ValueError("Set a performance baseline before evaluating project health")

    size = project.window_size if project.window_size in {"day", "week", "batch"} else "day"
    metrics = compute_window_metrics(
        session, project.id, project.task_type.value, window_size=size,
        min_labels=min_labels, positive_label=baseline.positive_label,
        model_version=baseline.model_version,
    )
    if not metrics:
        raise ValueError("No logged prediction windows are available")
    selected = metrics[-persistence_windows:]
    ids = [item.window_id for item in selected]
    drift_rows = session.scalars(select(DriftResult).where(
        DriftResult.project_id == project.id, DriftResult.window_id.in_(ids),
        DriftResult.severity.in_(["warning", "critical"]),
    )).all()
    drift_by_window: dict[UUID, list[DriftResult]] = {}
    for row in drift_rows:
        drift_by_window.setdefault(row.window_id, []).append(row)
    consecutive = 0
    for item in reversed(selected):
        if drift_by_window.get(item.window_id):
            consecutive += 1
        else:
            break
    latest = metrics[-1]
    measured = next((item for item in reversed(metrics) if item.quality == "ok"), None)
    metric_warnings: list[str] = []
    metric_degradations: list[str] = []
    comparisons: dict[str, Any] = {}
    if measured is not None:
        metric_warnings, metric_degradations, comparisons = _performance_changes(
            measured, baseline.metrics, project.task_type.value,
        )

    persistent = consecutive >= persistence_windows
    if metric_degradations or (metric_warnings and persistent):
        state = "degraded"
    elif metric_warnings or persistent:
        state = "warning"
    else:
        state = "healthy"

    if metric_degradations:
        reason = "Performance is materially worse than baseline for: " + ", ".join(metric_degradations) + "."
    elif metric_warnings and persistent:
        reason = ("Performance is worse than baseline and drift persisted across "
                  f"{consecutive} consecutive windows ({', '.join(metric_warnings)}).")
    elif metric_warnings:
        reason = "Performance is worsening versus baseline for: " + ", ".join(metric_warnings) + "."
    elif persistent:
        reason = (f"Distribution drift persisted across {consecutive} consecutive windows. "
                  "Labels do not yet show a measurable performance drop; keep monitoring before retraining.")
    elif consecutive:
        reason = f"Drift appeared in {consecutive} of {persistence_windows} required consecutive windows; persistence rule not met."
    elif measured is None:
        reason = "No recent window has enough labels to compare performance with the baseline."
    else:
        reason = "Performance is within baseline tolerance and no persistent drift is present."

    retrain = state == "degraded"
    decision_metrics = {
        "baseline": baseline.metrics,
        "current": measured.model_dump(mode="json") if measured is not None else None,
        "performance_comparison": comparisons,
        "drift_windows": {str(wid): [row.metric for row in rows] for wid, rows in drift_by_window.items()},
    }
    prior = session.scalar(select(MonitoringDecision).where(
        MonitoringDecision.project_id == project.id
    ).order_by(MonitoringDecision.created_at.desc()).limit(1))
    decision = session.scalar(select(MonitoringDecision).where(
        MonitoringDecision.project_id == project.id, MonitoringDecision.window_id == latest.window_id
    ))
    old_status = prior.status if prior else None
    if decision is None:
        decision = MonitoringDecision(
            project_id=project.id, window_id=latest.window_id, status=state,
            consecutive_drift_windows=consecutive, reason=reason,
            retraining_recommended=retrain, metrics=decision_metrics,
        )
        session.add(decision)
    else:
        decision.status = state
        decision.consecutive_drift_windows = consecutive
        decision.reason = reason
        decision.retraining_recommended = retrain
        decision.metrics = decision_metrics
        decision.created_at = datetime.now(timezone.utc)
    session.flush()
    if state in {"warning", "degraded"} and state != old_status:
        payload = {
            "event": "driftwatch.health_changed", "project_id": str(project.id),
            "window_id": str(latest.window_id), "status": state,
            "reason": reason, "retraining_recommended": retrain,
            "consecutive_drift_windows": consecutive,
        }
        _emit_webhook(session, project.id, decision, payload)
    return decision


def evaluate_if_configured(session: Session, project_id: UUID) -> MonitoringDecision | None:
    """Refresh the decision after new labels/logs when the owner has set a baseline."""
    baseline = session.scalar(
        select(PerformanceBaseline).where(PerformanceBaseline.project_id == project_id)
    )
    project = session.get(Project, project_id)
    if baseline is None or project is None:
        return None
    try:
        return evaluate_project(session, project)
    except ValueError:
        # A new project may not have enough prediction windows yet. The regular
        # monitoring endpoint reports this condition to callers explicitly.
        return None
