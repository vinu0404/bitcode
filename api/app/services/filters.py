"""Dynamic filters: how problems are browsed.

Built-in filters are views over data Bitcode already stores (the problem's
difficulty, kind and language columns, and its topics). Only filters an admin
creates keep their own values in `problem_filter_values`. Everything that
needs to count, filter or validate by filter goes through this module so the
student list, the admin screens and the problem editor agree.
"""

from __future__ import annotations

import re
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Query, Session, selectinload

from app.errors import ConflictError, NotFoundError, ValidationFailedError
from app.models.filter import Filter, FilterOption, problem_filter_values
from app.models.problem import Problem, ProblemKind, ProblemStatus, Topic, problem_topics

# Query-string keys the problem list already uses; a custom filter may not take them.
RESERVED_SLUGS = {"difficulty", "kind", "language", "topic", "status", "q", "page", "limit", "offset"}
FIXED_OPTION_BINDINGS = {"difficulty", "kind", "language"}

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def slugify(text: str) -> str:
    return _SLUG_RE.sub("_", text.strip().lower()).strip("_")


def load_filters(db: Session, active_only: bool = False) -> list[Filter]:
    query = db.query(Filter).options(selectinload(Filter.options))
    if active_only:
        query = query.filter(Filter.active.is_(True))
    return query.order_by(Filter.position, Filter.name).all()


def get_filter_or_404(db: Session, filter_id: uuid.UUID | str) -> Filter:
    found = db.query(Filter).options(selectinload(Filter.options)).filter(Filter.id == filter_id).first()
    if not found:
        raise NotFoundError("Filter not found.")
    return found


def sync_topic_option(db: Session, topic: Topic) -> None:
    """Every topic is an option of the built-in Topic filter. Called wherever a
    topic can be created, so the filter never lags behind the topics table."""
    topic_filter = db.query(Filter).filter(Filter.binds_to == "topic").first()
    if topic_filter is None:
        return
    exists = db.query(FilterOption.id).filter(FilterOption.filter_id == topic_filter.id, FilterOption.slug == topic.slug).first()
    if exists:
        return
    last = db.query(func.max(FilterOption.position)).filter(FilterOption.filter_id == topic_filter.id).scalar()
    db.add(FilterOption(filter_id=topic_filter.id, slug=topic.slug, label=topic.name, position=(last if last is not None else -1) + 1))
    db.flush()


def ensure_topic_options(db: Session) -> None:
    """Safety net for topics created before the filter existed or by raw SQL.
    One query for what exists, writes only when something is missing."""
    topic_filter = db.query(Filter).filter(Filter.binds_to == "topic").first()
    if topic_filter is None:
        return
    have = {slug for (slug,) in db.query(FilterOption.slug).filter(FilterOption.filter_id == topic_filter.id)}
    missing = [t for t in db.query(Topic).order_by(Topic.name).all() if t.slug not in have]
    for topic in missing:
        sync_topic_option(db, topic)
    if missing:
        db.commit()


def option_counts(db: Session, filters: list[Filter], published_only: bool) -> dict[uuid.UUID, int]:
    """Problems per option. The student list counts published problems only;
    the admin screens count every problem."""
    counts: dict[uuid.UUID, int] = {}
    published = Problem.status == ProblemStatus.published
    columns = {"difficulty": Problem.difficulty, "kind": Problem.kind, "language": Problem.language}
    for f in filters:
        by_slug = {o.slug: o for o in f.options}
        if f.binds_to in columns:
            col = columns[f.binds_to]
            query = db.query(col, func.count(Problem.id))
            if published_only:
                query = query.filter(published)
            for value, n in query.group_by(col).all():
                key = value.value if hasattr(value, "value") else value
                if key in by_slug:
                    counts[by_slug[key].id] = n
        elif f.binds_to == "topic":
            query = db.query(Topic.slug, func.count(func.distinct(problem_topics.c.problem_id))).join(
                problem_topics, problem_topics.c.topic_id == Topic.id
            )
            if published_only:
                query = query.join(Problem, Problem.id == problem_topics.c.problem_id).filter(published)
            for slug, n in query.group_by(Topic.slug).all():
                if slug in by_slug:
                    counts[by_slug[slug].id] = n
        else:
            query = (
                db.query(FilterOption.id, func.count(func.distinct(problem_filter_values.c.problem_id)))
                .join(problem_filter_values, problem_filter_values.c.option_id == FilterOption.id)
                .filter(FilterOption.filter_id == f.id)
            )
            if published_only:
                query = query.join(Problem, Problem.id == problem_filter_values.c.problem_id).filter(published)
            for option_id, n in query.group_by(FilterOption.id).all():
                counts[option_id] = n
    return counts


def filter_usage(db: Session, f: Filter) -> int:
    """Problems of any status that carry at least one value of this filter."""
    if f.binds_to in FIXED_OPTION_BINDINGS:
        return db.query(func.count(Problem.id)).scalar() or 0
    if f.binds_to == "topic":
        return db.query(func.count(func.distinct(problem_topics.c.problem_id))).scalar() or 0
    return (
        db.query(func.count(func.distinct(problem_filter_values.c.problem_id)))
        .join(FilterOption, FilterOption.id == problem_filter_values.c.option_id)
        .filter(FilterOption.filter_id == f.id)
        .scalar()
        or 0
    )


def multi_valued_problems(db: Session, f: Filter) -> int:
    """Custom filter only: problems carrying more than one option. Switching the
    filter to single choice would silently drop values, so it is refused."""
    sub = (
        db.query(problem_filter_values.c.problem_id)
        .join(FilterOption, FilterOption.id == problem_filter_values.c.option_id)
        .filter(FilterOption.filter_id == f.id)
        .group_by(problem_filter_values.c.problem_id)
        .having(func.count() > 1)
        .subquery()
    )
    return db.query(func.count()).select_from(sub).scalar() or 0


def parse_params(raw: dict[str, list[str]], filters: list[Filter]) -> dict[str, list[str]]:
    """Repeated and comma-separated values both work: ?kind=sequential,combinational."""
    wanted: dict[str, list[str]] = {}
    for f in filters:
        values: list[str] = []
        for chunk in raw.get(f.slug, []):
            values += [v.strip() for v in chunk.split(",") if v.strip()]
        if values:
            wanted[f.slug] = list(dict.fromkeys(values))
    return wanted


def apply_filters(query: Query, filters: list[Filter], wanted: dict[str, list[str]]) -> Query:
    """Options of one filter OR together; different filters AND together."""
    for f in filters:
        values = wanted.get(f.slug)
        if not values:
            continue
        known = {o.slug for o in f.options}
        if f.binds_to != "topic":
            unknown = next((v for v in values if v not in known), None)
            if unknown is not None:
                raise ValidationFailedError(f"'{unknown}' is not an option of the {f.name} filter.")
        if f.binds_to == "difficulty":
            query = query.filter(Problem.difficulty.in_(values))
        elif f.binds_to == "kind":
            query = query.filter(Problem.kind.in_([ProblemKind(v) for v in values]))
        elif f.binds_to == "language":
            query = query.filter(Problem.language.in_(values))
        elif f.binds_to == "topic":
            lowered = [v.lower() for v in values]
            query = query.filter(Problem.topics.any(or_(Topic.slug.in_(values), func.lower(Topic.name).in_(lowered))))
        else:
            matching = (
                select(problem_filter_values.c.problem_id)
                .join(FilterOption, FilterOption.id == problem_filter_values.c.option_id)
                .where(FilterOption.filter_id == f.id, FilterOption.slug.in_(values))
            )
            query = query.filter(Problem.id.in_(matching))
    return query


def resolve_problem_values(db: Session, values: dict[str, list[str]]) -> dict[uuid.UUID, list[FilterOption]]:
    """Check a problem's custom filter values before anything is written:
    unknown filters or options, built-in filters (they use their own fields)
    and extra choices on a single-choice filter are all rejected. Returns
    {filter id: chosen options}."""
    custom = {f.slug: f for f in db.query(Filter).options(selectinload(Filter.options)).filter(Filter.binds_to.is_(None)).all()}
    resolved: dict[uuid.UUID, list[FilterOption]] = {}
    for slug, picked in values.items():
        f = custom.get(slug)
        if f is None:
            raise ValidationFailedError(f"'{slug}' is not a custom filter.")
        picked = list(dict.fromkeys(picked))
        if f.selection == "single" and len(picked) > 1:
            raise ValidationFailedError(f"{f.name} takes a single choice.")
        by_slug = {o.slug: o for o in f.options}
        chosen = []
        for option_slug in picked:
            option = by_slug.get(option_slug)
            if option is None:
                raise ValidationFailedError(f"'{option_slug}' is not an option of {f.name}.")
            chosen.append(option)
        resolved[f.id] = chosen
    return resolved


def set_problem_values(problem: Problem, resolved: dict[uuid.UUID, list[FilterOption]]) -> None:
    """Apply checked values. Filters not in `resolved` are left alone; one with
    an empty list is cleared."""
    keep = [o for o in problem.filter_options if o.filter_id not in resolved]
    problem.filter_options = keep + [o for chosen in resolved.values() for o in chosen]


def custom_values_of(problem: Problem) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for option in problem.filter_options:
        out.setdefault(option.filter.slug, []).append(option.slug)
    return out


def missing_required(db: Session, problem: Problem) -> list[str]:
    """Names of active, required custom filters this problem has no value for."""
    filled = {o.filter_id for o in problem.filter_options}
    required = db.query(Filter).filter(Filter.binds_to.is_(None), Filter.active.is_(True), Filter.required.is_(True)).all()
    return [f.name for f in required if f.id not in filled]


def require_confirmation(usage: int, confirm: bool, what: str) -> None:
    if usage > 0 and not confirm:
        noun = "problem uses" if usage == 1 else "problems use"
        raise ConflictError(f"{usage} {noun} this {what}. Repeat the request with confirm=true to continue.", code="confirmation_required")
