"""Store customer quotation decision details.

Revision ID: 20261228_05
Revises: 20261228_04
"""
from alembic import op
import sqlalchemy as sa

revision = "20261228_05"
down_revision = "20261228_04"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "quotations" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("quotations")}
    for name, kind in (("accepted_at", sa.DateTime(timezone=True)),
                       ("decision_at", sa.DateTime(timezone=True)),
                       ("rejection_reason", sa.Text())):
        if name not in columns:
            op.add_column("quotations", sa.Column(name, kind, nullable=True))


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "quotations" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("quotations")}
    for name in ("rejection_reason", "decision_at", "accepted_at"):
        if name in columns:
            op.drop_column("quotations", name)
