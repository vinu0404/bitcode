import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.deps import get_db, require_admin
from app.errors import ConflictError, NotFoundError, ValidationFailedError
from app.models.filter import Filter, FilterOption
from app.models.problem import Topic, problem_topics
from app.schemas.filters import (
    AdminFilterOut,
    AdminOptionOut,
    FilterCreate,
    FilterUpdate,
    OptionIn,
    OptionUpdate,
    OrderIn,
)
from app.services.filters import (
    FIXED_OPTION_BINDINGS,
    RESERVED_SLUGS,
    ensure_topic_options,
    filter_usage,
    get_filter_or_404,
    load_filters,
    multi_valued_problems,
    option_counts,
    require_confirmation,
    slugify,
    sync_topic_option,
)

router = APIRouter(prefix="/api/admin/filters", tags=["admin"], dependencies=[Depends(require_admin)])


def _out(db: Session, f: Filter) -> AdminFilterOut:
    counts = option_counts(db, [f], published_only=False)
    published = option_counts(db, [f], published_only=True)
    return AdminFilterOut(
        id=f.id, slug=f.slug, name=f.name, icon=f.icon, selection=f.selection, required=f.required, position=f.position,
        builtin=f.builtin, binds_to=f.binds_to, active=f.active, usage_problems=filter_usage(db, f),
        options=[
            AdminOptionOut(id=o.id, slug=o.slug, label=o.label, icon=o.icon, count=published.get(o.id, 0), usage=counts.get(o.id, 0))
            for o in f.options
        ],
    )


def _option_or_404(db: Session, option_id: uuid.UUID) -> FilterOption:
    option = db.query(FilterOption).options(joinedload(FilterOption.filter)).filter(FilterOption.id == option_id).first()
    if not option:
        raise NotFoundError("Option not found.")
    return option


def _unique_option_slug(taken: set[str], label: str) -> str:
    base = slugify(label)
    if not base:
        raise ValidationFailedError("An option label needs at least one letter or number.")
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}_{n}", n + 1
    taken.add(slug)
    return slug


@router.get("", response_model=list[AdminFilterOut])
def list_all(db: Session = Depends(get_db)) -> list[AdminFilterOut]:
    ensure_topic_options(db)
    return [_out(db, f) for f in load_filters(db)]


@router.put("/order", response_model=list[AdminFilterOut])
def reorder_filters(body: OrderIn, db: Session = Depends(get_db)) -> list[AdminFilterOut]:
    filters = {f.id: f for f in load_filters(db)}
    if set(body.ids) != set(filters):
        raise ValidationFailedError("Send every filter id exactly once to reorder them.")
    for position, fid in enumerate(body.ids):
        filters[fid].position = position
    db.commit()
    return [_out(db, f) for f in load_filters(db)]


@router.post("", response_model=AdminFilterOut, status_code=201)
def create_filter(body: FilterCreate, db: Session = Depends(get_db)) -> AdminFilterOut:
    slug = body.slug or slugify(body.name)
    if not slug or not slug[0].isalpha():
        raise ValidationFailedError("A filter name must start with a letter.")
    if slug in RESERVED_SLUGS:
        raise ConflictError(f"'{slug}' is reserved. Choose a different name.")
    if db.query(Filter.id).filter(Filter.slug == slug).first():
        raise ConflictError(f"A filter called '{body.name}' already exists.")

    last = db.query(func.max(Filter.position)).scalar()
    f = Filter(slug=slug, name=body.name, icon=body.icon, selection=body.selection, required=body.required,
               active=body.active, position=(last if last is not None else -1) + 1, builtin=False, binds_to=None)
    db.add(f)
    db.flush()
    taken: set[str] = set()
    for position, option in enumerate(body.options):
        db.add(FilterOption(filter_id=f.id, slug=_unique_option_slug(taken, option.label), label=option.label, icon=option.icon, position=position))
    db.commit()
    return _out(db, get_filter_or_404(db, f.id))


@router.patch("/{filter_id}", response_model=AdminFilterOut)
def update_filter(filter_id: uuid.UUID, body: FilterUpdate, db: Session = Depends(get_db)) -> AdminFilterOut:
    f = get_filter_or_404(db, filter_id)
    fields = body.model_dump(exclude_unset=True)
    if f.builtin:
        for locked in ("selection", "required"):
            if locked in fields and fields[locked] != getattr(f, locked):
                raise ConflictError(f"The built-in {f.name} filter always keeps its {locked} setting.")
    elif "selection" in fields and fields["selection"] == "single" and f.selection == "multiple":
        n = multi_valued_problems(db, f)
        if n:
            noun = "problem has" if n == 1 else "problems have"
            raise ConflictError(f"{n} {noun} more than one value. Remove the extras before switching {f.name} to single choice.")
    if "name" in fields and fields["name"] is not None:
        fields["name"] = fields["name"].strip()
    for key, value in fields.items():
        if value is not None:
            setattr(f, key, value)
    db.commit()
    return _out(db, get_filter_or_404(db, f.id))


@router.delete("/{filter_id}", status_code=204)
def delete_filter(filter_id: uuid.UUID, confirm: bool = Query(False), db: Session = Depends(get_db)) -> None:
    f = get_filter_or_404(db, filter_id)
    if f.builtin:
        raise ConflictError(f"The built-in {f.name} filter cannot be deleted. Turn it off instead.")
    require_confirmation(filter_usage(db, f), confirm, "filter")
    db.delete(f)
    db.commit()


@router.post("/{filter_id}/options", response_model=AdminFilterOut, status_code=201)
def add_option(filter_id: uuid.UUID, body: OptionIn, db: Session = Depends(get_db)) -> AdminFilterOut:
    f = get_filter_or_404(db, filter_id)
    if f.binds_to in FIXED_OPTION_BINDINGS:
        raise ConflictError(f"The options of the built-in {f.name} filter are fixed.")
    taken = {o.slug for o in f.options}
    last = max((o.position for o in f.options), default=-1)
    if f.binds_to == "topic":
        slug = slugify(body.label)
        if not slug:
            raise ValidationFailedError("A topic needs at least one letter or number.")
        if slug in taken:
            raise ConflictError(f"The topic '{body.label}' already exists.")
        topic = db.query(Topic).filter(Topic.slug == slug).first() or Topic(slug=slug, name=body.label)
        db.add(topic)
        db.flush()
        sync_topic_option(db, topic)
        option = db.query(FilterOption).filter(FilterOption.filter_id == f.id, FilterOption.slug == slug).one()
        option.icon = body.icon
    else:
        db.add(FilterOption(filter_id=f.id, slug=_unique_option_slug(taken, body.label), label=body.label, icon=body.icon, position=last + 1))
    db.commit()
    return _out(db, get_filter_or_404(db, f.id))


@router.put("/{filter_id}/options/order", response_model=AdminFilterOut)
def reorder_options(filter_id: uuid.UUID, body: OrderIn, db: Session = Depends(get_db)) -> AdminFilterOut:
    f = get_filter_or_404(db, filter_id)
    options = {o.id: o for o in f.options}
    if set(body.ids) != set(options):
        raise ValidationFailedError("Send every option id exactly once to reorder them.")
    for position, oid in enumerate(body.ids):
        options[oid].position = position
    db.commit()
    return _out(db, get_filter_or_404(db, f.id))


@router.patch("/options/{option_id}", response_model=AdminFilterOut)
def update_option(option_id: uuid.UUID, body: OptionUpdate, db: Session = Depends(get_db)) -> AdminFilterOut:
    option = _option_or_404(db, option_id)
    fields = body.model_dump(exclude_unset=True)
    if fields.get("label"):
        option.label = fields["label"].strip()
        if option.filter.binds_to == "topic":
            topic = db.query(Topic).filter(Topic.slug == option.slug).first()
            if topic:
                topic.name = option.label
    if "icon" in fields:
        option.icon = fields["icon"]
    db.commit()
    return _out(db, get_filter_or_404(db, option.filter_id))


@router.delete("/options/{option_id}", response_model=AdminFilterOut)
def delete_option(option_id: uuid.UUID, confirm: bool = Query(False), db: Session = Depends(get_db)) -> AdminFilterOut:
    option = _option_or_404(db, option_id)
    f = get_filter_or_404(db, option.filter_id)
    if f.binds_to in FIXED_OPTION_BINDINGS:
        raise ConflictError(f"The options of the built-in {f.name} filter are fixed.")
    if f.binds_to is None and len(f.options) <= 1:
        raise ConflictError("A filter needs at least one option. Delete the filter instead.")
    usage = option_counts(db, [f], published_only=False).get(option.id, 0)
    require_confirmation(usage, confirm, "option")
    if f.binds_to == "topic":
        topic = db.query(Topic).filter(Topic.slug == option.slug).first()
        if topic:
            db.query(problem_topics).filter(problem_topics.c.topic_id == topic.id).delete(synchronize_session=False)
            db.delete(topic)
    db.delete(option)
    db.commit()
    return _out(db, get_filter_or_404(db, f.id))
