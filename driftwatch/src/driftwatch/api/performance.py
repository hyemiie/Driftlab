"""Live, label-aware per-window performance metrics."""
from __future__ import annotations

import math
import uuid
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from driftwatch.db.models import PredictionRow as P, Window
from driftwatch.api.schemas import ClassMetrics, WindowMetrics

MAX_CLASSES = 20


def _utc(value: datetime | None) -> datetime | None:
    return value if value is None or value.tzinfo else value.replace(tzinfo=timezone.utc)


def _classification(conf: dict[str, dict[str, int]]) -> dict:
    classes = sorted({actual for actual in conf} | {pred for row in conf.values() for pred in row})
    total = sum(sum(row.values()) for row in conf.values())
    correct = sum(conf[label].get(label, 0) for label in conf)
    per_class = []
    for label in classes:
        tp = conf.get(label, {}).get(label, 0)
        fn = sum(conf.get(label, {}).values()) - tp
        fp = sum(row.get(label, 0) for row in conf.values()) - tp
        per_class.append(ClassMetrics(
            label=label,
            precision=tp / (tp + fp) if tp + fp else None,
            recall=tp / (tp + fn) if tp + fn else None,
            f1=2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
            support=tp + fn,
        ))
    actual_classes = [item for item in per_class if item.support]

    def macro(metric: str) -> float | None:
        return (sum(getattr(item, metric) or 0.0 for item in actual_classes) / len(actual_classes)
                if actual_classes else None)

    ranked = sorted(per_class, key=lambda item: (-item.support, item.label))
    small = len(classes) <= MAX_CLASSES
    return {
        "accuracy": correct / total if total else None,
        "macro_precision": macro("precision"), "macro_recall": macro("recall"),
        "macro_f1": macro("f1"),
        "per_class": ranked if small else None,
        "confusion": {actual: dict(row) for actual, row in conf.items()} if small else None,
    }


def _binary_auc(points: list[tuple[str, float]], positive_label: str) -> float | None:
    """Mann–Whitney ROC AUC; prediction_score must score the chosen positive class."""
    positive = sum(label == positive_label for label, _ in points)
    negative = len(points) - positive
    if not positive or not negative:
        return None
    ordered = sorted((float(score), label == positive_label) for label, score in points)
    positive_rank_sum = 0.0
    i = 0
    while i < len(ordered):
        j = i + 1
        while j < len(ordered) and ordered[j][0] == ordered[i][0]:
            j += 1
        average_rank = ((i + 1) + j) / 2.0
        positive_rank_sum += average_rank * sum(1 for _, is_positive in ordered[i:j] if is_positive)
        i = j
    return (positive_rank_sum - positive * (positive + 1) / 2) / (positive * negative)


def compute_window_metrics(
    session: Session,
    project_id: uuid.UUID,
    task: str,
    *,
    window_size: str = "day",
    since: datetime | None = None,
    until: datetime | None = None,
    model_version: str | None = None,
    min_labels: int = 30,
    window_ids: list[uuid.UUID] | None = None,
    positive_label: str | None = None,
) -> list[WindowMetrics]:
    regression = task == "regression"
    label_col = P.label_num if regression else P.label_cat
    delay = func.extract("epoch", P.label_received_at - P.received_at)
    where = [P.project_id == project_id, Window.window_size == window_size]
    if since:
        where.append(Window.window_start >= _utc(since))
    if until:
        where.append(Window.window_start < _utc(until))
    if model_version is not None:
        where.append(P.model_version == model_version)
    if window_ids is not None:
        where.append(Window.id.in_(window_ids))

    columns = [
        Window.id, Window.window_start, Window.window_end,
        func.count().label("n_predictions"), func.count(label_col).label("n_labeled"),
        func.count(func.distinct(P.model_version)).label("n_versions"),
        func.percentile_cont(0.5).within_group(delay).label("delay_p50"),
        func.percentile_cont(0.9).within_group(delay).label("delay_p90"),
    ]
    if regression:
        error = P.prediction_num - P.label_num
        columns.extend([
            func.sum(func.abs(error)).label("sum_abs_error"),
            func.sum(error * error).label("sum_squared_error"),
            func.sum(error).label("sum_error"),
            func.var_pop(P.label_num).label("label_variance"),
            func.avg(func.abs(error / func.nullif(P.label_num, 0))).label("mape_fraction"),
        ])
    rows = session.execute(
        select(*columns).select_from(P).join(Window, Window.id == P.window_id)
        .where(*where).group_by(Window.id).order_by(Window.window_start)
    ).all()

    confusion: dict[uuid.UUID, dict[str, dict[str, int]]] = defaultdict(lambda: defaultdict(dict))
    auc_points: dict[uuid.UUID, list[tuple[str, float]]] = defaultdict(list)
    if not regression and rows:
        selected_ids = [row.id for row in rows]
        filters = [P.project_id == project_id, P.label_cat.is_not(None), P.window_id.in_(selected_ids)]
        if model_version is not None:
            filters.append(P.model_version == model_version)
        grouped = select(P.window_id, P.label_cat, P.prediction_cat, func.count()).where(*filters).group_by(
            P.window_id, P.label_cat, P.prediction_cat
        )
        for wid, actual, predicted, count in session.execute(grouped):
            confusion[wid][actual][predicted] = count
        if positive_label is not None:
            scored = select(P.window_id, P.label_cat, P.prediction_score).where(
                *filters, P.prediction_score.is_not(None)
            )
            for wid, label, score in session.execute(scored):
                auc_points[wid].append((str(label), float(score)))

    output: list[WindowMetrics] = []
    for row in rows:
        quality = "no_labels" if row.n_labeled == 0 else "low_labels" if row.n_labeled < min_labels else "ok"
        metric = WindowMetrics(
            window_id=row.id, window_start=row.window_start, window_end=row.window_end,
            n_predictions=row.n_predictions, n_labeled=row.n_labeled,
            label_coverage=row.n_labeled / row.n_predictions if row.n_predictions else 0.0,
            label_delay_p50_s=float(row.delay_p50) if row.delay_p50 is not None else None,
            label_delay_p90_s=float(row.delay_p90) if row.delay_p90 is not None else None,
            n_model_versions=row.n_versions, quality=quality,
        )
        if row.n_labeled:
            if regression:
                metric.mae = float(row.sum_abs_error) / row.n_labeled
                metric.rmse = math.sqrt(float(row.sum_squared_error) / row.n_labeled)
                metric.bias = float(row.sum_error) / row.n_labeled
                sst = float(row.label_variance or 0.0) * row.n_labeled
                metric.r2 = 1 - float(row.sum_squared_error) / sst if row.n_labeled >= 2 and sst > 1e-12 else None
                metric.mape_percent = float(row.mape_fraction) * 100 if row.mape_fraction is not None else None
            else:
                for key, value in _classification(confusion[row.id]).items():
                    setattr(metric, key, value)
                if positive_label is not None:
                    metric.auc = _binary_auc(auc_points[row.id], positive_label)
        output.append(metric)
    return output
