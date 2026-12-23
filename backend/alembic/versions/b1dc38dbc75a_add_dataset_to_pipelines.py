"""add dataset to pipelines

Revision ID: b1dc38dbc75a
Revises: d69e98c49fe8
Create Date: 2026-09-29 18:58:30.273132

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b1dc38dbc75a'
down_revision: Union[str, Sequence[str], None] = 'd69e98c49fe8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "pipelines",
        sa.Column("dataset_id", sa.UUID(), nullable=True),
    )
    op.create_foreign_key(
        "fk_pipelines_dataset_id_datasets",
        "pipelines",
        "datasets",
        ["dataset_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(
        "ix_pipelines_dataset_id",
        "pipelines",
        ["dataset_id"],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_pipelines_dataset_id", table_name="pipelines")
    op.drop_constraint(
        "fk_pipelines_dataset_id_datasets",
        "pipelines",
        type_="foreignkey",
    )
    op.drop_column("pipelines", "dataset_id")
