"""Schema v1: all tables of SPEC section 2 (ARCH-03).

Revision ID: 0001
Revises:
Create Date: 2026-12-06 00:19:48.514498
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Frozen copies of the enum values (a migration must not import app code).
ENUMS: dict[str, tuple[str, ...]] = {
    "action_type": (
        "immediate",
        "preventive",
        "parameter",
        "planning",
        "monitoring",
    ),
    "model_task": (
        "binary",
        "modes",
    ),
    "criticality": (
        "A",
        "B",
        "C",
    ),
    "quality_variant": (
        "L",
        "M",
        "H",
    ),
    "machine_status": (
        "ok",
        "attention",
        "warning",
        "critical",
        "maintenance",
        "offline",
    ),
    "sim_scenario": (
        "normal",
        "overheat",
        "overload",
        "power",
        "wear",
    ),
    "machine_event_type": ("failure",),
    "failure_mode": (
        "TWF",
        "HDF",
        "PWF",
        "OSF",
    ),
    "reading_source": (
        "simulator",
        "manual",
        "import",
    ),
    "priority": (
        "P1",
        "P2",
        "P3",
        "P4",
    ),
    "recommendation_status": (
        "proposed",
        "accepted",
        "rejected",
        "expired",
        "done",
    ),
    "work_order_kind": (
        "preventive",
        "corrective",
        "inspection",
        "parameter_change",
    ),
    "work_order_status": (
        "new",
        "planned",
        "in_progress",
        "done",
        "cancelled",
    ),
}


def _enum(name: str) -> postgresql.ENUM:
    return postgresql.ENUM(*ENUMS[name], name=name, create_type=False)


def upgrade() -> None:
    bind = op.get_bind()
    for name, values in ENUMS.items():
        postgresql.ENUM(*values, name=name).create(bind)
    op.create_table(
        "action_catalog",
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("action_type", _enum("action_type"), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "parts_cost_eur",
            sa.Numeric(precision=12, scale=2, asdecimal=False),
            nullable=False,
        ),
        sa.Column(
            "labor_hours",
            sa.Numeric(precision=6, scale=2, asdecimal=False),
            nullable=False,
        ),
        sa.Column(
            "downtime_hours",
            sa.Numeric(precision=6, scale=2, asdecimal=False),
            nullable=False,
        ),
        sa.Column(
            "productivity_loss_hours",
            sa.Numeric(precision=6, scale=2, asdecimal=False),
            nullable=False,
        ),
        sa.Column(
            "effectiveness", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column(
            "applicability", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column(
            "active", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "parts_cost_eur >= 0 AND labor_hours >= 0 AND downtime_hours >= 0 "
            "AND productivity_loss_hours >= 0",
            name=op.f("ck_action_catalog_costs_nonneg"),
        ),
        sa.PrimaryKeyConstraint("code", name=op.f("pk_action_catalog")),
    )
    op.create_table(
        "customers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("ico", sa.String(length=20), nullable=True),
        sa.Column("contact_email", sa.String(length=254), nullable=False),
        sa.Column("contact_phone", sa.String(length=40), nullable=True),
        sa.Column("address", sa.String(length=300), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customers")),
    )
    op.create_table(
        "ml_models",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("task", _enum("model_task"), nullable=False),
        sa.Column("algorithm", sa.String(length=100), nullable=False),
        sa.Column("features", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("threshold", sa.Double(), nullable=True),
        sa.Column("metrics", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("artifact_path", sa.String(length=300), nullable=False),
        sa.Column("trained_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "is_active", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "threshold IS NULL OR (threshold > 0 AND threshold < 1)",
            name=op.f("ck_ml_models_threshold_range"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ml_models")),
        sa.UniqueConstraint("version", "task", name="uq_ml_models_version_task"),
    )
    op.create_index(
        "uq_ml_models_task_active",
        "ml_models",
        ["task"],
        unique=True,
        postgresql_where=sa.text("is_active"),
    )
    op.create_table(
        "technicians",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("specialization", sa.String(length=100), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column(
            "active", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_technicians")),
    )
    op.create_table(
        "machines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("customer_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("criticality", _enum("criticality"), nullable=False),
        sa.Column(
            "hourly_downtime_cost_eur",
            sa.Numeric(precision=12, scale=2, asdecimal=False),
            nullable=False,
        ),
        sa.Column("quality_variant", _enum("quality_variant"), nullable=False),
        sa.Column(
            "status", _enum("machine_status"), server_default="ok", nullable=False
        ),
        sa.Column(
            "sim_scenario",
            _enum("sim_scenario"),
            server_default="normal",
            nullable=False,
        ),
        sa.Column(
            "tool_change_seq", sa.Integer(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("installed_at", sa.Date(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "hourly_downtime_cost_eur >= 0",
            name=op.f("ck_machines_downtime_cost_nonneg"),
        ),
        sa.CheckConstraint(
            "tool_change_seq >= 0", name=op.f("ck_machines_tool_change_seq_nonneg")
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_machines_customer_id_customers"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_machines")),
        sa.UniqueConstraint("code", name=op.f("uq_machines_code")),
    )
    op.create_index(
        op.f("ix_machines_customer_id"), "machines", ["customer_id"], unique=False
    )
    op.create_table(
        "machine_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("machine_id", sa.Integer(), nullable=False),
        sa.Column("type", _enum("machine_event_type"), nullable=False),
        sa.Column("mode", _enum("failure_mode"), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["machine_id"],
            ["machines.id"],
            name=op.f("fk_machine_events_machine_id_machines"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_machine_events")),
    )
    op.create_index(
        "ix_machine_events_machine_id_ts",
        "machine_events",
        ["machine_id", "ts"],
        unique=False,
    )
    op.create_table(
        "sensor_readings",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("machine_id", sa.Integer(), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("quality_variant", _enum("quality_variant"), nullable=False),
        sa.Column("air_temp_k", sa.Double(), nullable=False),
        sa.Column("process_temp_k", sa.Double(), nullable=False),
        sa.Column("rotational_speed_rpm", sa.Integer(), nullable=False),
        sa.Column("torque_nm", sa.Double(), nullable=False),
        sa.Column("tool_wear_min", sa.Integer(), nullable=False),
        sa.Column("source", _enum("reading_source"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["machine_id"],
            ["machines.id"],
            name=op.f("fk_sensor_readings_machine_id_machines"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sensor_readings")),
    )
    op.create_index(
        "ix_sensor_readings_machine_id_ts",
        "sensor_readings",
        ["machine_id", "ts"],
        unique=False,
    )
    op.create_table(
        "predictions",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("reading_id", sa.BigInteger(), nullable=False),
        sa.Column("machine_id", sa.Integer(), nullable=False),
        sa.Column("model_id", sa.Integer(), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("failure_probability", sa.Double(), nullable=False),
        sa.Column("is_failure_predicted", sa.Boolean(), nullable=False),
        sa.Column(
            "mode_probabilities",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("derived", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "top_factors", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "failure_probability >= 0 AND failure_probability <= 1",
            name=op.f("ck_predictions_failure_probability_range"),
        ),
        sa.ForeignKeyConstraint(
            ["machine_id"],
            ["machines.id"],
            name=op.f("fk_predictions_machine_id_machines"),
        ),
        sa.ForeignKeyConstraint(
            ["model_id"],
            ["ml_models.id"],
            name=op.f("fk_predictions_model_id_ml_models"),
        ),
        sa.ForeignKeyConstraint(
            ["reading_id"],
            ["sensor_readings.id"],
            name=op.f("fk_predictions_reading_id_sensor_readings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_predictions")),
        sa.UniqueConstraint("reading_id", name=op.f("uq_predictions_reading_id")),
    )
    op.create_index(
        "ix_predictions_machine_id_ts",
        "predictions",
        ["machine_id", "ts"],
        unique=False,
    )
    op.create_index(
        op.f("ix_predictions_model_id"), "predictions", ["model_id"], unique=False
    )
    op.create_table(
        "recommendations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("prediction_id", sa.BigInteger(), nullable=False),
        sa.Column("machine_id", sa.Integer(), nullable=False),
        sa.Column("action_code", sa.String(length=40), nullable=False),
        sa.Column("priority", _enum("priority"), nullable=False),
        sa.Column(
            "risk_eur",
            sa.Numeric(precision=12, scale=2, asdecimal=False),
            nullable=False,
        ),
        sa.Column(
            "action_cost_eur",
            sa.Numeric(precision=12, scale=2, asdecimal=False),
            nullable=False,
        ),
        sa.Column(
            "net_benefit_eur",
            sa.Numeric(precision=12, scale=2, asdecimal=False),
            nullable=False,
        ),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("factors", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False),
        sa.Column(
            "status",
            _enum("recommendation_status"),
            server_default="proposed",
            nullable=False,
        ),
        sa.Column(
            "miss_count", sa.Integer(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "miss_count >= 0", name=op.f("ck_recommendations_miss_count_nonneg")
        ),
        sa.ForeignKeyConstraint(
            ["action_code"],
            ["action_catalog.code"],
            name=op.f("fk_recommendations_action_code_action_catalog"),
        ),
        sa.ForeignKeyConstraint(
            ["machine_id"],
            ["machines.id"],
            name=op.f("fk_recommendations_machine_id_machines"),
        ),
        sa.ForeignKeyConstraint(
            ["prediction_id"],
            ["predictions.id"],
            name=op.f("fk_recommendations_prediction_id_predictions"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recommendations")),
    )
    op.create_index(
        op.f("ix_recommendations_machine_id"),
        "recommendations",
        ["machine_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_recommendations_prediction_id"),
        "recommendations",
        ["prediction_id"],
        unique=False,
    )
    op.create_index(
        "ix_recommendations_status_priority",
        "recommendations",
        ["status", "priority"],
        unique=False,
    )
    op.create_index(
        "uq_recommendations_machine_id_action_code_open",
        "recommendations",
        ["machine_id", "action_code"],
        unique=True,
        postgresql_where=sa.text("status IN ('proposed', 'accepted')"),
    )
    op.create_table(
        "work_orders",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("machine_id", sa.Integer(), nullable=False),
        sa.Column("recommendation_id", sa.Integer(), nullable=True),
        sa.Column("technician_id", sa.Integer(), nullable=True),
        sa.Column("action_code", sa.String(length=40), nullable=False),
        sa.Column("kind", _enum("work_order_kind"), nullable=False),
        sa.Column("priority", _enum("priority"), nullable=False),
        sa.Column(
            "status", _enum("work_order_status"), server_default="new", nullable=False
        ),
        sa.Column("planned_for", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "actual_cost_eur",
            sa.Numeric(precision=12, scale=2, asdecimal=False),
            nullable=True,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "actual_cost_eur IS NULL OR actual_cost_eur >= 0",
            name=op.f("ck_work_orders_actual_cost_nonneg"),
        ),
        sa.ForeignKeyConstraint(
            ["action_code"],
            ["action_catalog.code"],
            name=op.f("fk_work_orders_action_code_action_catalog"),
        ),
        sa.ForeignKeyConstraint(
            ["machine_id"],
            ["machines.id"],
            name=op.f("fk_work_orders_machine_id_machines"),
        ),
        sa.ForeignKeyConstraint(
            ["recommendation_id"],
            ["recommendations.id"],
            name=op.f("fk_work_orders_recommendation_id_recommendations"),
        ),
        sa.ForeignKeyConstraint(
            ["technician_id"],
            ["technicians.id"],
            name=op.f("fk_work_orders_technician_id_technicians"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_work_orders")),
        sa.UniqueConstraint(
            "recommendation_id", name=op.f("uq_work_orders_recommendation_id")
        ),
    )
    op.create_index(
        op.f("ix_work_orders_machine_id"), "work_orders", ["machine_id"], unique=False
    )
    op.create_index(
        op.f("ix_work_orders_status"), "work_orders", ["status"], unique=False
    )
    op.create_index(
        op.f("ix_work_orders_technician_id"),
        "work_orders",
        ["technician_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_work_orders_technician_id"), table_name="work_orders")
    op.drop_index(op.f("ix_work_orders_status"), table_name="work_orders")
    op.drop_index(op.f("ix_work_orders_machine_id"), table_name="work_orders")
    op.drop_table("work_orders")
    op.drop_index(
        "uq_recommendations_machine_id_action_code_open",
        table_name="recommendations",
        postgresql_where=sa.text("status IN ('proposed', 'accepted')"),
    )
    op.drop_index("ix_recommendations_status_priority", table_name="recommendations")
    op.drop_index(
        op.f("ix_recommendations_prediction_id"), table_name="recommendations"
    )
    op.drop_index(op.f("ix_recommendations_machine_id"), table_name="recommendations")
    op.drop_table("recommendations")
    op.drop_index(op.f("ix_predictions_model_id"), table_name="predictions")
    op.drop_index("ix_predictions_machine_id_ts", table_name="predictions")
    op.drop_table("predictions")
    op.drop_index("ix_sensor_readings_machine_id_ts", table_name="sensor_readings")
    op.drop_table("sensor_readings")
    op.drop_index("ix_machine_events_machine_id_ts", table_name="machine_events")
    op.drop_table("machine_events")
    op.drop_index(op.f("ix_machines_customer_id"), table_name="machines")
    op.drop_table("machines")
    op.drop_table("technicians")
    op.drop_index(
        "uq_ml_models_task_active",
        table_name="ml_models",
        postgresql_where=sa.text("is_active"),
    )
    op.drop_table("ml_models")
    op.drop_table("customers")
    op.drop_table("action_catalog")
    bind = op.get_bind()
    for name in reversed(ENUMS):
        postgresql.ENUM(name=name).drop(bind)
