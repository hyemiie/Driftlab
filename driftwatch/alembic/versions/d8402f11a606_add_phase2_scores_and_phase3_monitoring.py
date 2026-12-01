"""Add drift scores, performance baselines, decisions and webhook history."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "d8402f11a606"
down_revision = "bc681f8a56f0"
branch_labels = None
depends_on = None


def upgrade():
    # Neither uploaded CSV windows nor API-log windows retain raw sample files.
    op.alter_column("windows", "sample_path", existing_type=sa.String(length=500), nullable=True)
    op.create_table(
        "drift_results",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("window_id", sa.Uuid(), sa.ForeignKey("windows.id", ondelete="CASCADE"), nullable=False),
        sa.Column("column_name", sa.String(255), nullable=False),
        sa.Column("metric", sa.String(50), nullable=False),
        sa.Column("scope", sa.String(20), nullable=False),
        sa.Column("reference_key", sa.String(64), nullable=False),
        sa.Column("reference_kind", sa.String(20), nullable=False),
        sa.Column("reference_profile_id", sa.Uuid(), sa.ForeignKey("reference_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reference_window_id", sa.Uuid(), sa.ForeignKey("windows.id", ondelete="SET NULL")),
        sa.Column("value", sa.Float(), nullable=False),
        sa.Column("p_value", sa.Float()),
        sa.Column("adjusted_p_value", sa.Float()),
        sa.Column("severity", sa.String(24), nullable=False),
        sa.Column("n_reference", sa.Integer(), nullable=False),
        sa.Column("n_current", sa.Integer(), nullable=False),
        sa.Column("details", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("window_id", "column_name", "metric", "scope", "reference_key",
                            name="uq_drift_result_window_metric_reference"),
    )
    op.create_index("ix_drift_results_project_id", "drift_results", ["project_id"])
    op.create_index("ix_drift_results_window_id", "drift_results", ["window_id"])

    op.create_table(
        "performance_baselines",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("task_type", sa.String(24), nullable=False),
        sa.Column("metrics", JSONB(), nullable=False),
        sa.Column("window_ids", JSONB(), nullable=False),
        sa.Column("n_labeled", sa.Integer(), nullable=False),
        sa.Column("positive_label", sa.String(200)),
        sa.Column("model_version", sa.String(100)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "monitoring_decisions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("window_id", sa.Uuid(), sa.ForeignKey("windows.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("consecutive_drift_windows", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(1000), nullable=False),
        sa.Column("retraining_recommended", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("metrics", JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("project_id", "window_id", name="uq_monitor_decision_project_window"),
    )
    op.create_index("ix_monitoring_decisions_project_id", "monitoring_decisions", ["project_id"])

    op.create_table(
        "alert_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("decision_id", sa.Uuid(), sa.ForeignKey("monitoring_decisions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("delivery_status", sa.String(20), nullable=False),
        sa.Column("detail", sa.String(1000)),
        sa.Column("payload", JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_alert_events_project_id", "alert_events", ["project_id"])


def downgrade():
    op.drop_index("ix_alert_events_project_id", table_name="alert_events")
    op.drop_table("alert_events")
    op.drop_index("ix_monitoring_decisions_project_id", table_name="monitoring_decisions")
    op.drop_table("monitoring_decisions")
    op.drop_table("performance_baselines")
    op.drop_index("ix_drift_results_window_id", table_name="drift_results")
    op.drop_index("ix_drift_results_project_id", table_name="drift_results")
    op.drop_table("drift_results")
    op.execute("UPDATE windows SET sample_path = '' WHERE sample_path IS NULL")
    op.alter_column("windows", "sample_path", existing_type=sa.String(length=500), nullable=False)
