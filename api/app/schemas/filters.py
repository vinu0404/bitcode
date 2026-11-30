import re
import uuid

from pydantic import BaseModel, Field, field_validator

_ICON_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def _clean_icon(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    value = value.strip().lower()
    if len(value) > 40 or not _ICON_RE.match(value):
        raise ValueError("Icon must be a lucide icon name such as 'timer' or 'git-branch'.")
    return value


class OptionOut(BaseModel):
    id: uuid.UUID
    slug: str
    label: str
    icon: str | None
    count: int = 0  # published problems carrying this option


class FilterOut(BaseModel):
    id: uuid.UUID
    slug: str
    name: str
    icon: str
    selection: str  # single | multiple
    required: bool
    position: int
    builtin: bool
    binds_to: str | None
    options: list[OptionOut]


class AdminOptionOut(OptionOut):
    usage: int = 0  # problems of any status carrying this option


class AdminFilterOut(FilterOut):
    active: bool
    usage_problems: int = 0  # problems of any status with at least one value
    options: list[AdminOptionOut]


class OptionIn(BaseModel):
    label: str = Field(min_length=1, max_length=40)
    icon: str | None = None

    @field_validator("label")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Label cannot be blank.")
        return v

    @field_validator("icon")
    @classmethod
    def _check_icon(cls, v: str | None) -> str | None:
        return _clean_icon(v)


class OptionUpdate(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=40)
    icon: str | None = None

    @field_validator("icon")
    @classmethod
    def _check_icon(cls, v: str | None) -> str | None:
        return _clean_icon(v)


class FilterCreate(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    slug: str | None = Field(default=None, pattern="^[a-z][a-z0-9_]{0,29}$")
    icon: str = "tag"
    selection: str = Field(default="single", pattern="^(single|multiple)$")
    required: bool = False
    active: bool = True
    options: list[OptionIn] = Field(min_length=1, max_length=40)

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name cannot be blank.")
        return v

    @field_validator("icon")
    @classmethod
    def _check_icon(cls, v: str) -> str:
        return _clean_icon(v) or "tag"


class FilterUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=40)
    icon: str | None = None
    selection: str | None = Field(default=None, pattern="^(single|multiple)$")
    required: bool | None = None
    active: bool | None = None

    @field_validator("icon")
    @classmethod
    def _check_icon(cls, v: str | None) -> str | None:
        return _clean_icon(v)


class OrderIn(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1)
