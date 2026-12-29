"""Store field-level document extraction provenance and validation state."""
from alembic import op
import sqlalchemy as sa

revision = "20261228_07"
down_revision = "20261228_06"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "extraction_results" not in {c["name"] for c in inspector.get_columns("shipment_documents")}:
        op.add_column("shipment_documents", sa.Column("extraction_results", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "extraction_results" in {c["name"] for c in inspector.get_columns("shipment_documents")}:
        op.drop_column("shipment_documents", "extraction_results")
