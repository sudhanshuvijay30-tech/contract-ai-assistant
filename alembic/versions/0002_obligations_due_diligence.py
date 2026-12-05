"""persist obligations and due diligence findings

Revision ID: 0002_obligations_due_diligence
Revises: 0001_enterprise_metadata
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002_obligations_due_diligence"
down_revision: str | None = "0001_enterprise_metadata"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "obligations",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "contract_id",
            sa.String(64),
            sa.ForeignKey("contracts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("clause_id", sa.String(128)),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("responsible_party", sa.String(255)),
        sa.Column("counterparty", sa.String(255)),
        sa.Column("trigger", sa.Text()),
        sa.Column("due_date", sa.DateTime(timezone=True)),
        sa.Column("recurrence", sa.String(128)),
        sa.Column("owner", sa.String(255)),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("source_page", sa.Integer()),
        sa.Column("source_text", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("review_note", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in ("contract_id", "clause_id", "category", "due_date", "status"):
        op.create_index(f"ix_obligations_{column}", "obligations", [column])
    op.create_table(
        "due_diligence_findings",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "contract_id",
            sa.String(64),
            sa.ForeignKey("contracts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("checklist_item", sa.String(255), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("severity", sa.String(32), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("recommendation", sa.Text(), nullable=False),
        sa.Column("clause_id", sa.String(128)),
        sa.Column("source_page", sa.Integer()),
        sa.Column("evidence", sa.Text()),
        sa.Column("reviewer_status", sa.String(32), nullable=False),
        sa.Column("reviewer_note", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_due_diligence_findings_contract_id", "due_diligence_findings", ["contract_id"]
    )
    op.create_index("ix_due_diligence_findings_status", "due_diligence_findings", ["status"])


def downgrade() -> None:
    op.drop_index("ix_due_diligence_findings_status", table_name="due_diligence_findings")
    op.drop_index("ix_due_diligence_findings_contract_id", table_name="due_diligence_findings")
    op.drop_table("due_diligence_findings")
    for column in ("status", "due_date", "category", "clause_id", "contract_id"):
        op.drop_index(f"ix_obligations_{column}", table_name="obligations")
    op.drop_table("obligations")
