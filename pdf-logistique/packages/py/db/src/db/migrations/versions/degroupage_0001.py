"""The baseline for the degroupage feature's tables."""

from alembic import op
import sqlalchemy as sa
import sqlmodel

revision = "degroupage_0001"
down_revision = None
branch_labels = ("degroupage",)
depends_on = None


def upgrade() -> None:
    op.create_table(
        "import_batch",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("filename", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("status", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "import_row",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("dossier", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("expediteur", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("marques", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("colis", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("quantite", sa.Integer(), nullable=True),
        sa.Column("conditionnement", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("marchandise", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("poids", sa.Float(), nullable=True),
        sa.Column("volume", sa.Float(), nullable=True),
        sa.Column("reference", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("status", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("message", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("screenshot_b64", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["batch_id"], ["import_batch.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_import_row_batch_id", "import_row", ["batch_id"])


def downgrade() -> None:
    op.drop_index("ix_import_row_batch_id", table_name="import_row")
    op.drop_table("import_row")
    op.drop_table("import_batch")
