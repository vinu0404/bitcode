"""Dynamic filters: admins define how problems are browsed.

Adds `filters`, `filter_options` and `problem_filter_values`, and seeds the
four filters Bitcode already had as built-in defaults. The built-ins keep
reading the existing problem columns and the topics tables, so nothing about
grading or older queries changes:

  difficulty  single    -> problems.difficulty
  kind        single    -> problems.kind          (shown as "Type")
  language    single    -> problems.language
  topic       multiple  -> topics / problem_topics

Only filters an admin creates (binds_to is null) store their values in
`problem_filter_values`. Topic options are generated from the topics that
exist when this runs and kept in sync by the application afterwards.

Revision ID: a1c9e7d3b5f2
Revises: f7b2d4a9c6e1
Create Date: 2026-11-30
"""

import uuid

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a1c9e7d3b5f2"
down_revision = "f7b2d4a9c6e1"
branch_labels = None
depends_on = None

BUILTINS = [
    # slug, name, icon, selection, required, binds_to, options (slug, label, icon)
    ("difficulty", "Difficulty", "gauge", "single", True, "difficulty",
     [("easy", "Easy", "signal-low"), ("medium", "Medium", "signal-medium"), ("hard", "Hard", "signal-high")]),
    ("kind", "Type", "cpu", "single", True, "kind",
     [("combinational", "Combinational", "workflow"), ("sequential", "Sequential", "repeat")]),
    ("language", "Language", "code-xml", "single", True, "language",
     [("sv", "SystemVerilog", "braces"), ("v", "Verilog", "file-code")]),
    ("topic", "Topics", "tags", "multiple", False, "topic", []),
]


def upgrade() -> None:
    op.create_table(
        "filters",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("icon", sa.String(), nullable=False, server_default="tag"),
        sa.Column("selection", sa.String(), nullable=False, server_default="single"),
        sa.Column("required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("builtin", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("binds_to", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.CheckConstraint("selection IN ('single', 'multiple')", name="ck_filters_selection"),
        sa.CheckConstraint("binds_to IS NULL OR binds_to IN ('difficulty', 'kind', 'language', 'topic')", name="ck_filters_binds_to"),
    )
    op.create_index("ix_filters_slug", "filters", ["slug"], unique=True)

    op.create_table(
        "filter_options",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("filter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("filters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("slug", sa.String(), nullable=False),
        sa.Column("label", sa.String(), nullable=False),
        sa.Column("icon", sa.String(), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("filter_id", "slug", name="uq_filter_options_filter_slug"),
    )
    op.create_index("ix_filter_options_filter_id", "filter_options", ["filter_id"])

    op.create_table(
        "problem_filter_values",
        sa.Column("problem_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("problems.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("option_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("filter_options.id", ondelete="CASCADE"), primary_key=True),
    )
    op.create_index("ix_problem_filter_values_option", "problem_filter_values", ["option_id"])

    bind = op.get_bind()
    filters_t = sa.table("filters", sa.column("id"), sa.column("slug"), sa.column("name"), sa.column("icon"), sa.column("selection"),
                         sa.column("required"), sa.column("position"), sa.column("active"), sa.column("builtin"), sa.column("binds_to"))
    options_t = sa.table("filter_options", sa.column("id"), sa.column("filter_id"), sa.column("slug"), sa.column("label"),
                         sa.column("icon"), sa.column("position"))
    for pos, (slug, name, icon, selection, required, binds, options) in enumerate(BUILTINS):
        fid = uuid.uuid4()
        bind.execute(sa.insert(filters_t).values(id=fid, slug=slug, name=name, icon=icon, selection=selection, required=required,
                                                  position=pos, active=True, builtin=True, binds_to=binds))
        if binds == "topic":
            rows = bind.execute(sa.text("select slug, name from topics order by name")).all()
            options = [(r[0], r[1], None) for r in rows]
        for opos, (oslug, label, oicon) in enumerate(options):
            bind.execute(sa.insert(options_t).values(id=uuid.uuid4(), filter_id=fid, slug=oslug, label=label, icon=oicon, position=opos))


def downgrade() -> None:
    op.drop_index("ix_problem_filter_values_option", table_name="problem_filter_values")
    op.drop_table("problem_filter_values")
    op.drop_index("ix_filter_options_filter_id", table_name="filter_options")
    op.drop_table("filter_options")
    op.drop_index("ix_filters_slug", table_name="filters")
    op.drop_table("filters")
