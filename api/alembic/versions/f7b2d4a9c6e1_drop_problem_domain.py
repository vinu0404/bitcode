"""Drop problems.domain: Bitcode problems are all Verilog, not split by channel.

The column only ever held a Bitronics-style channel (vlsi, embedded,
communication, others). Bitcode lists problems by difficulty, type
(combinational or sequential), language and topic instead, so the column and
its check constraint go.

The downgrade restores the column with the old default, so every row comes
back as 'vlsi'. That is the only value any problem ever had.

Revision ID: f7b2d4a9c6e1
Revises: e5a8c3d1f9b2
Create Date: 2026-11-30
"""

import sqlalchemy as sa
from alembic import op

revision = "f7b2d4a9c6e1"
down_revision = "e5a8c3d1f9b2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_problems_domain", "problems", type_="check")
    op.drop_column("problems", "domain")


def downgrade() -> None:
    op.add_column("problems", sa.Column("domain", sa.String(), nullable=False, server_default="vlsi"))
    op.create_check_constraint(
        "ck_problems_domain", "problems", "domain IN ('vlsi', 'embedded', 'communication', 'others')"
    )
