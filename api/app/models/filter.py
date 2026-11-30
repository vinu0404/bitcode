import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, ForeignKey, Integer, String, Table, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

# Which options a problem carries for the custom filters. The built-in
# filters (difficulty, kind, language, topic) never use this table: their
# values live in the existing problem columns and the topics tables, so the
# engine and every older query keep working unchanged.
problem_filter_values = Table(
    "problem_filter_values",
    Base.metadata,
    Column("problem_id", UUID(as_uuid=True), ForeignKey("problems.id", ondelete="CASCADE"), primary_key=True),
    Column("option_id", UUID(as_uuid=True), ForeignKey("filter_options.id", ondelete="CASCADE"), primary_key=True),
)

BUILTIN_BINDINGS = ("difficulty", "kind", "language", "topic")


class Filter(Base):
    """A way to browse problems, defined by an admin: a name, an icon, one or
    several options, and whether a problem may pick one option or many."""

    __tablename__ = "filters"
    __table_args__ = (
        CheckConstraint("selection IN ('single', 'multiple')", name="ck_filters_selection"),
        CheckConstraint("binds_to IS NULL OR binds_to IN ('difficulty', 'kind', 'language', 'topic')", name="ck_filters_binds_to"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String, unique=True, nullable=False, index=True)  # also the query-string key
    name: Mapped[str] = mapped_column(String, nullable=False)
    icon: Mapped[str] = mapped_column(String, nullable=False, default="tag")
    selection: Mapped[str] = mapped_column(String, nullable=False, default="single")  # single | multiple
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    builtin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    binds_to: Mapped[str | None] = mapped_column(String, nullable=True)  # difficulty | kind | language | topic
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    options: Mapped[list["FilterOption"]] = relationship(
        back_populates="filter", cascade="all, delete-orphan", order_by="FilterOption.position"
    )


class FilterOption(Base):
    __tablename__ = "filter_options"
    __table_args__ = (UniqueConstraint("filter_id", "slug", name="uq_filter_options_filter_slug"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    filter_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("filters.id", ondelete="CASCADE"), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String, nullable=False)
    label: Mapped[str] = mapped_column(String, nullable=False)
    icon: Mapped[str | None] = mapped_column(String, nullable=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    filter: Mapped["Filter"] = relationship(back_populates="options")
