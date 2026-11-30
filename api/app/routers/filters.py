from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.deps import get_db
from app.schemas.filters import FilterOut, OptionOut
from app.services.filters import ensure_topic_options, load_filters, option_counts

router = APIRouter(prefix="/api/filters", tags=["filters"])


@router.get("", response_model=list[FilterOut])
def list_filters(db: Session = Depends(get_db)) -> list[FilterOut]:
    """The filters students can browse by, in the admin's order, each option
    with the number of published problems it matches. Public: it holds no
    problem content, only names and counts."""
    ensure_topic_options(db)
    filters = load_filters(db, active_only=True)
    counts = option_counts(db, filters, published_only=True)
    return [
        FilterOut(
            id=f.id, slug=f.slug, name=f.name, icon=f.icon, selection=f.selection, required=f.required,
            position=f.position, builtin=f.builtin, binds_to=f.binds_to,
            options=[OptionOut(id=o.id, slug=o.slug, label=o.label, icon=o.icon, count=counts.get(o.id, 0)) for o in f.options],
        )
        for f in filters
    ]
