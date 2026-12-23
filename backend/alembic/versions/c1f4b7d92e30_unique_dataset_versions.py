"""enforce unique version numbers per dataset

Revision ID: c1f4b7d92e30
Revises: a91f0c5d7e32
Create Date: 2026-12-23

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c1f4b7d92e30"
down_revision: Union[str, Sequence[str], None] = "a91f0c5d7e32"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if not op.get_context().as_sql:
        duplicate = op.get_bind().execute(
            sa.text(
                """
                SELECT dataset_id, version_number
                FROM dataset_versions
                GROUP BY dataset_id, version_number
                HAVING COUNT(*) > 1
                LIMIT 1
                """
            )
        ).first()
        if duplicate:
            raise RuntimeError(
                "Duplicate dataset versions exist. Resolve them before applying "
                "the unique version constraint."
            )

    op.create_unique_constraint(
        "uq_dataset_versions_dataset_version",
        "dataset_versions",
        ["dataset_id", "version_number"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_dataset_versions_dataset_version",
        "dataset_versions",
        type_="unique",
    )
