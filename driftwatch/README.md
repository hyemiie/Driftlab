# Driftwatch

FastAPI and PostgreSQL service for reference profiling, production-window summaries, drift scoring, and labeled model monitoring.

## Local setup

1. Copy `.env.example` to `.env` and set `DATABASE_URL` and a private `JWT_SECRET`.
2. From this directory, install the project with `pip install -e '.[dev]'`.
3. Start PostgreSQL with `docker compose up -d`.
4. Apply migrations with `alembic upgrade head`.
5. Start the API with `uvicorn driftwatch.main:app --app-dir src --reload`.

Interactive API docs are available at `/docs`.

## Drift scoring

Upload a reference CSV, confirm its schema, and create its reference profile using the project routes. Then upload production CSV batches at:

```text
POST /api/v1/projects/{project_id}/batches
```

The upload is checked against the confirmed schema, summarized using the reference bins/categories, and scored against the latest reference profile by default. Numeric features receive PSI, histogram KS, Wasserstein, and chi-square scores; categorical features receive Jensen–Shannon and chi-square scores. Missingness and schema changes are stored as separate drift results. P-values are adjusted with Benjamini–Hochberg where available. Scores are persisted in `drift_results`. For a last-known-good comparison, pass an earlier window as `reference_window_id` to the batch or prediction-log request; it must belong to the same project and window size.

## Prediction performance and health

Create an ingestion key while authenticated as the project owner:

```text
POST /api/v1/projects/{project_id}/api-keys
```

Save the returned key; it is shown only once. Send it as `X-API-Key` to `POST /api/v1/predict-log` and `POST /api/v1/labels`. Predictions are matched to delayed labels by `row_id`. Include `model_version` when tracking model releases. For classification AUC, send `prediction_score` as the score for the positive class.

Read window metrics at `GET /api/v1/projects/{project_id}/performance`. Choose baseline windows from the returned `window_id` values, then set a baseline as the project owner:

```json
POST /api/v1/projects/{project_id}/performance/baseline
{
  "window_ids": ["<labeled-window-id>"],
  "model_version": "<optional-version>",
  "positive_label": "<optional-class-for-AUC>"
}
```

After a baseline exists, accepted prediction logs and newly received labels refresh the monitoring decision automatically. Owners can also trigger an evaluation directly:

```text
POST /api/v1/projects/{project_id}/monitoring/evaluate?persistence_windows=3&min_labels=30
GET  /api/v1/projects/{project_id}/monitoring/health
GET  /api/v1/projects/{project_id}/monitoring/alerts
```

The health response is `healthy`, `warning`, or `degraded`, with a plain-language reason and retraining recommendation. Drift alone can produce a warning after the configured persistence rule; a material performance drop produces a degraded recommendation. Optional outbound webhooks are configured with `ALERT_WEBHOOK_URL` and `ALERT_WEBHOOK_SECRET`.

## Data notes

- `POST /api/v1/predict-log` and `/labels` use project API keys; project setup, baseline, and monitoring routes use the owner’s JWT.
- Prediction and label rows are retained because delayed labels must match predictions. Production CSV uploads store aggregates and window metadata.
- `window_size` can be `day`, `week`, or `batch`; projects keep the window size chosen for their production data.
- Configure webhook secrets and database credentials through `.env`; do not commit `.env`.
