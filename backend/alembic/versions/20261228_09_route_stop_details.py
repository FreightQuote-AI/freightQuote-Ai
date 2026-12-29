"""Store optional sourced port-call and cargo-transfer details."""
from alembic import op
import sqlalchemy as sa

revision = "20261228_09"
down_revision = "20261228_08"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("dataset_route_stops", sa.Column("details", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("dataset_route_stops", "details")
