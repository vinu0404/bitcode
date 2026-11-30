"""Dynamic filters: built-ins, admin CRUD and its guard rails, generic list
filtering, required filters at publish time, and the migration."""

import os
import subprocess
import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.config import settings
from app.deps import get_db
from app.main import app
from app.models.problem import Problem, ProblemKind, ProblemStatus, Topic
from app.models.user import User, UserRole
from app.security import create_access_token, hash_password


def _problem(number, slug, kind, difficulty="easy", language="sv", topics=(), status=ProblemStatus.published):
    return Problem(
        slug=slug, number=number, title=f"Problem {slug}", language=language, difficulty=difficulty, kind=kind,
        statement_md="x", starter_code="module m; endmodule", interface={"module": slug, "ports": []},
        constraints={}, rubric={"interface": 20, "functional": 80}, status=status, order_index=number, topics=list(topics),
    )


@pytest.fixture()
def world(db):
    arithmetic = Topic(slug="arithmetic", name="Arithmetic")
    machines = Topic(slug="state_machines", name="State machines")
    db.add_all([arithmetic, machines])
    db.flush()
    db.add_all([
        _problem(1, "xor8", ProblemKind.combinational, "easy", "sv", [arithmetic]),
        _problem(2, "adder4", ProblemKind.combinational, "medium", "v", [arithmetic]),
        _problem(3, "counter4", ProblemKind.sequential, "medium", "sv", [machines]),
        _problem(4, "draft_one", ProblemKind.sequential, "hard", "sv", status=ProblemStatus.draft),
    ])
    student = User(email="s@example.com", password_hash=hash_password("correct horse battery"), role=UserRole.student)
    admin = User(email="a@example.com", password_hash=hash_password("correct horse battery"), role=UserRole.admin)
    db.add_all([student, admin])
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    yield {
        "c": TestClient(app),
        "student": {"authorization": f"Bearer {create_access_token(student.id, 'student')}"},
        "admin": {"authorization": f"Bearer {create_access_token(admin.id, 'admin')}"},
        "db": db,
    }
    app.dependency_overrides.clear()
    db.execute(text("TRUNCATE problems, topics RESTART IDENTITY CASCADE"))
    db.commit()


def _by_slug(filters):
    return {f["slug"]: f for f in filters}


def _make(world, name="Skill", selection="multiple", options=("FSM", "Counters", "Arithmetic"), **extra):
    r = world["c"].post(
        "/api/admin/filters",
        json={"name": name, "selection": selection, "icon": "puzzle", "options": [{"label": o, "icon": "timer"} for o in options], **extra},
        headers=world["admin"],
    )
    assert r.status_code == 201, r.text
    return r.json()


def _opt(filter_json, label):
    return next(o for o in filter_json["options"] if o["label"] == label)


# ── public list ────────────────────────────────────────────────────────

def test_public_filters_are_the_four_builtins_in_order_with_published_counts(world):
    r = world["c"].get("/api/filters")  # public, no token
    assert r.status_code == 200
    filters = r.json()
    assert [f["slug"] for f in filters] == ["difficulty", "kind", "language", "topic"]
    f = _by_slug(filters)
    assert f["difficulty"]["selection"] == "single" and f["difficulty"]["required"] and f["difficulty"]["builtin"]
    assert f["topic"]["selection"] == "multiple" and not f["topic"]["required"]
    counts = lambda flt: {o["slug"]: o["count"] for o in flt["options"]}
    # the draft hard problem is not counted
    assert counts(f["difficulty"]) == {"easy": 1, "medium": 2, "hard": 0}
    assert counts(f["kind"]) == {"combinational": 2, "sequential": 1}
    assert counts(f["language"]) == {"sv": 2, "v": 1}
    assert counts(f["topic"]) == {"arithmetic": 2, "state_machines": 1}
    assert f["difficulty"]["options"][0]["icon"] == "signal-low"


def test_inactive_filters_are_hidden_from_students_but_not_admins(world):
    custom = _make(world, active=False)
    assert "skill" not in _by_slug(world["c"].get("/api/filters").json())
    assert custom["slug"] in _by_slug(world["c"].get("/api/admin/filters", headers=world["admin"]).json())


# ── list filtering ─────────────────────────────────────────────────────

def test_csv_and_repeated_values_or_within_a_filter_and_across_filters(world):
    c, h = world["c"], world["student"]
    slugs = lambda q: [i["slug"] for i in c.get(f"/api/problems{q}", headers=h).json()["items"]]
    assert slugs("?difficulty=easy,medium") == ["xor8", "adder4", "counter4"]
    assert slugs("?difficulty=easy&difficulty=medium") == ["xor8", "adder4", "counter4"]
    assert slugs("?difficulty=easy,medium&kind=sequential") == ["counter4"]
    assert slugs("?kind=sequential,combinational&language=v") == ["adder4"]
    assert slugs("?topic=arithmetic,state_machines") == ["xor8", "adder4", "counter4"]
    assert slugs("?topic=nothing") == []
    assert c.get("/api/problems?difficulty=impossible", headers=h).status_code == 422


def test_custom_filter_values_drive_the_list(world):
    c, h, a = world["c"], world["student"], world["admin"]
    custom = _make(world)
    ids = {p["slug"]: p["id"] for p in c.get("/api/admin/problems", headers=a).json()["items"]}
    fsm, counters = _opt(custom, "FSM")["slug"], _opt(custom, "Counters")["slug"]
    assert c.patch(f"/api/admin/problems/{ids['counter4']}", json={"filter_values": {"skill": [fsm, counters]}}, headers=a).status_code == 200
    assert c.patch(f"/api/admin/problems/{ids['xor8']}", json={"filter_values": {"skill": [counters]}}, headers=a).status_code == 200
    # PATCH drops a problem back to draft, so put them back for the student list
    world["db"].query(Problem).filter(Problem.slug.in_(["counter4", "xor8"])).update({"status": ProblemStatus.published})
    world["db"].commit()
    slugs = lambda q: [i["slug"] for i in c.get(f"/api/problems{q}", headers=h).json()["items"]]
    assert slugs(f"?skill={fsm}") == ["counter4"]
    assert slugs(f"?skill={fsm},{counters}") == ["xor8", "counter4"]
    assert slugs(f"?skill={counters}&kind=combinational") == ["xor8"]
    published = _by_slug(c.get("/api/filters").json())["skill"]
    assert {o["slug"]: o["count"] for o in published["options"]} == {"fsm": 1, "counters": 2, "arithmetic": 0}


# ── admin CRUD ─────────────────────────────────────────────────────────

def test_create_a_filter_with_options_and_unique_slugs(world):
    f = _make(world, options=("FSM", "Counters", "FSM"))  # duplicate label gets its own slug
    assert f["slug"] == "skill" and f["selection"] == "multiple" and f["icon"] == "puzzle" and not f["builtin"]
    assert [o["slug"] for o in f["options"]] == ["fsm", "counters", "fsm_2"]
    assert f["position"] == 4 and f["usage_problems"] == 0 and f["options"][0]["icon"] == "timer"


def test_create_validation(world):
    c, a = world["c"], world["admin"]
    ok = {"name": "Level", "options": [{"label": "A"}]}
    assert c.post("/api/admin/filters", json={**ok, "options": []}, headers=a).status_code == 422
    assert c.post("/api/admin/filters", json={**ok, "options": [{"label": "   "}]}, headers=a).status_code == 422
    assert c.post("/api/admin/filters", json={**ok, "options": [{"label": "A", "icon": "Not An Icon!"}]}, headers=a).status_code == 422
    assert c.post("/api/admin/filters", json={**ok, "name": ""}, headers=a).status_code == 422
    assert c.post("/api/admin/filters", json={**ok, "selection": "several"}, headers=a).status_code == 422
    assert c.post("/api/admin/filters", json={**ok, "name": "Status"}, headers=a).status_code == 409  # reserved query key
    assert c.post("/api/admin/filters", json={**ok, "name": "Difficulty"}, headers=a).status_code == 409
    assert c.post("/api/admin/filters", json={**ok, "name": "1 Level"}, headers=a).status_code == 422
    assert c.post("/api/admin/filters", json=ok, headers=a).status_code == 201
    assert c.post("/api/admin/filters", json=ok, headers=a).status_code == 409  # duplicate


def test_admin_only(world):
    c = world["c"]
    assert c.get("/api/admin/filters", headers=world["student"]).status_code == 403
    assert c.post("/api/admin/filters", json={"name": "X", "options": [{"label": "a"}]}, headers=world["student"]).status_code == 403
    assert c.get("/api/admin/filters").status_code == 401


def test_update_name_icon_active_and_selection_guard(world):
    c, a = world["c"], world["admin"]
    f = _make(world)
    r = c.patch(f"/api/admin/filters/{f['id']}", json={"name": "Skills", "icon": "brain", "required": True, "active": False}, headers=a)
    assert r.status_code == 200 and (r.json()["name"], r.json()["icon"], r.json()["required"], r.json()["active"]) == ("Skills", "brain", True, False)
    assert r.json()["slug"] == "skill"  # the query-string key never changes under existing links
    problem = world["db"].query(Problem).filter(Problem.slug == "counter4").one()
    c.patch(f"/api/admin/problems/{problem.id}", json={"filter_values": {"skill": ["fsm", "counters"]}}, headers=a)
    blocked = c.patch(f"/api/admin/filters/{f['id']}", json={"selection": "single"}, headers=a)
    assert blocked.status_code == 409 and "more than one value" in blocked.json()["message"]
    c.patch(f"/api/admin/problems/{problem.id}", json={"filter_values": {"skill": ["fsm"]}}, headers=a)
    assert c.patch(f"/api/admin/filters/{f['id']}", json={"selection": "single"}, headers=a).json()["selection"] == "single"


def test_builtin_guard_rails(world):
    c, a = world["c"], world["admin"]
    built = _by_slug(c.get("/api/admin/filters", headers=a).json())
    diff, topic = built["difficulty"], built["topic"]
    assert c.delete(f"/api/admin/filters/{diff['id']}", headers=a).status_code == 409
    assert c.patch(f"/api/admin/filters/{diff['id']}", json={"selection": "multiple"}, headers=a).status_code == 409
    assert c.patch(f"/api/admin/filters/{diff['id']}", json={"required": False}, headers=a).status_code == 409
    assert c.post(f"/api/admin/filters/{diff['id']}/options", json={"label": "Insane"}, headers=a).status_code == 409
    assert c.delete(f"/api/admin/options/{diff['options'][0]['id']}".replace("/options/", "/filters/options/"), headers=a).status_code == 409
    # label, icon and visibility are editable
    r = c.patch(f"/api/admin/filters/{diff['id']}", json={"name": "Level", "icon": "flame", "active": False}, headers=a)
    assert r.status_code == 200 and r.json()["name"] == "Level" and r.json()["builtin"]
    r = c.patch(f"/api/admin/filters/options/{diff['options'][0]['id']}", json={"label": "Beginner", "icon": "leaf"}, headers=a)
    assert _opt(r.json(), "Beginner")["slug"] == "easy"  # the stored value stays 'easy'
    assert world["c"].get("/api/problems?difficulty=easy", headers=world["student"]).status_code == 200
    assert "difficulty" not in _by_slug(c.get("/api/filters").json())  # inactive: hidden
    assert topic["builtin"]


def test_topic_options_can_be_added_renamed_and_removed(world):
    c, a, db = world["c"], world["admin"], world["db"]
    topic = _by_slug(c.get("/api/admin/filters", headers=a).json())["topic"]
    added = c.post(f"/api/admin/filters/{topic['id']}/options", json={"label": "Memory", "icon": "database"}, headers=a)
    assert added.status_code == 201 and _opt(added.json(), "Memory")["icon"] == "database"
    assert db.query(Topic).filter(Topic.slug == "memory").one().name == "Memory"
    assert c.post(f"/api/admin/filters/{topic['id']}/options", json={"label": "Memory"}, headers=a).status_code == 409
    renamed = c.patch(f"/api/admin/filters/options/{_opt(added.json(), 'Memory')['id']}", json={"label": "Memories"}, headers=a)
    assert renamed.status_code == 200
    db.expire_all()
    assert db.query(Topic).filter(Topic.slug == "memory").one().name == "Memories"
    arithmetic = _opt(renamed.json(), "Arithmetic")
    assert arithmetic["usage"] == 2
    blocked = c.delete(f"/api/admin/filters/options/{arithmetic['id']}", headers=a)
    assert blocked.status_code == 409 and blocked.json()["code"] == "confirmation_required" and "2 problems use" in blocked.json()["message"]
    gone = c.delete(f"/api/admin/filters/options/{arithmetic['id']}?confirm=true", headers=a)
    assert gone.status_code == 200 and "Arithmetic" not in [o["label"] for o in gone.json()["options"]]
    db.expire_all()
    assert db.query(Topic).filter(Topic.slug == "arithmetic").first() is None
    assert [t.slug for t in db.query(Problem).filter(Problem.slug == "xor8").one().topics] == []


def test_new_topics_from_the_problem_editor_appear_as_filter_options(world):
    c, a = world["c"], world["admin"]
    payload = {
        "slug": "mux2", "title": "Two-way mux", "difficulty": "easy", "kind": "combinational", "statement_md": "x",
        "ports": [{"name": "a", "dir": "input", "width": 1}, {"name": "y", "dir": "output", "width": 1}],
        "rubric": {"interface": 20, "functional": 80}, "topics": ["Selection logic"],
    }
    assert c.post("/api/admin/problems", json=payload, headers=a).status_code == 201
    topic = _by_slug(c.get("/api/admin/filters", headers=a).json())["topic"]
    assert "Selection logic" in [o["label"] for o in topic["options"]]


def test_option_add_rename_delete_and_last_option_guard(world):
    c, a = world["c"], world["admin"]
    f = _make(world, options=("One", "Two"))
    f = c.post(f"/api/admin/filters/{f['id']}/options", json={"label": "Three", "icon": "star"}, headers=a).json()
    assert [o["label"] for o in f["options"]] == ["One", "Two", "Three"]
    f = c.patch(f"/api/admin/filters/options/{_opt(f, 'Two')['id']}", json={"label": "Second"}, headers=a).json()
    assert _opt(f, "Second")["slug"] == "two"
    f = c.delete(f"/api/admin/filters/options/{_opt(f, 'Three')['id']}", headers=a).json()
    f = c.delete(f"/api/admin/filters/options/{_opt(f, 'Second')['id']}", headers=a).json()
    last = c.delete(f"/api/admin/filters/options/{f['options'][0]['id']}", headers=a)
    assert last.status_code == 409 and "at least one option" in last.json()["message"]


def test_delete_a_filter_needs_confirmation_when_problems_use_it(world):
    c, a, db = world["c"], world["admin"], world["db"]
    f = _make(world)
    problem = db.query(Problem).filter(Problem.slug == "xor8").one()
    c.patch(f"/api/admin/problems/{problem.id}", json={"filter_values": {"skill": ["fsm"]}}, headers=a)
    assert _by_slug(c.get("/api/admin/filters", headers=a).json())["skill"]["usage_problems"] == 1
    r = c.delete(f"/api/admin/filters/{f['id']}", headers=a)
    assert r.status_code == 409 and r.json()["code"] == "confirmation_required" and "1 problem uses" in r.json()["message"]
    assert c.delete(f"/api/admin/filters/{f['id']}?confirm=true", headers=a).status_code == 204
    assert "skill" not in _by_slug(c.get("/api/admin/filters", headers=a).json())
    unused = _make(world, name="Empty")
    assert c.delete(f"/api/admin/filters/{unused['id']}", headers=a).status_code == 204  # no usage, no confirmation


def test_reorder_filters_and_options(world):
    c, a = world["c"], world["admin"]
    f = _make(world)
    ids = [x["id"] for x in c.get("/api/admin/filters", headers=a).json()]
    assert c.put("/api/admin/filters/order", json={"ids": ids[:-1]}, headers=a).status_code == 422  # must send all
    flipped = list(reversed(ids))
    r = c.put("/api/admin/filters/order", json={"ids": flipped}, headers=a)
    assert [x["id"] for x in r.json()] == flipped
    assert [x["slug"] for x in c.get("/api/filters").json()][0] == "skill"  # students see the new order
    option_ids = [o["id"] for o in f["options"]]
    r = c.put(f"/api/admin/filters/{f['id']}/options/order", json={"ids": list(reversed(option_ids))}, headers=a)
    assert [o["id"] for o in r.json()["options"]] == list(reversed(option_ids))
    assert c.put(f"/api/admin/filters/{f['id']}/options/order", json={"ids": option_ids[:1]}, headers=a).status_code == 422


# ── problems and required filters ──────────────────────────────────────

def _create_payload(**extra):
    return {
        "slug": "mux2", "title": "Two-way mux", "difficulty": "easy", "kind": "combinational", "statement_md": "x",
        "ports": [{"name": "a", "dir": "input", "width": 1}, {"name": "y", "dir": "output", "width": 1}],
        "rubric": {"interface": 20, "functional": 80}, **extra,
    }


def test_problem_create_validates_and_returns_filter_values(world):
    c, a = world["c"], world["admin"]
    _make(world, name="Level", selection="single", options=("Intro", "Core"))
    r = c.post("/api/admin/problems", json=_create_payload(filter_values={"level": ["intro", "core"]}), headers=a)
    assert r.status_code == 422 and "single choice" in r.json()["message"]
    assert c.post("/api/admin/problems", json=_create_payload(filter_values={"level": ["nope"]}), headers=a).status_code == 422
    assert c.post("/api/admin/problems", json=_create_payload(filter_values={"ghost": ["x"]}), headers=a).status_code == 422
    assert c.post("/api/admin/problems", json=_create_payload(filter_values={"difficulty": ["easy"]}), headers=a).status_code == 422  # built-ins use their own fields
    ok = c.post("/api/admin/problems", json=_create_payload(filter_values={"level": ["core"]}), headers=a)
    assert ok.status_code == 201
    detail = c.get(f"/api/admin/problems/{ok.json()['id']}", headers=a).json()
    assert detail["filter_values"] == {"level": ["core"]} and detail["missing_required_filters"] == []
    cleared = c.patch(f"/api/admin/problems/{ok.json()['id']}", json={"filter_values": {"level": []}}, headers=a)
    assert cleared.status_code == 200
    assert c.get(f"/api/admin/problems/{ok.json()['id']}", headers=a).json()["filter_values"] == {}


def test_required_filter_blocks_publishing_until_it_has_a_value(world):
    c, a, db = world["c"], world["admin"], world["db"]
    _make(world, name="Level", selection="single", options=("Intro", "Core"), required=True)
    created = c.post("/api/admin/problems", json=_create_payload(), headers=a).json()
    detail = c.get(f"/api/admin/problems/{created['id']}", headers=a).json()
    assert detail["missing_required_filters"] == ["Level"]
    db.query(Problem).filter(Problem.id == created["id"]).update({"status": ProblemStatus.validated})
    db.commit()
    blocked = c.post(f"/api/admin/problems/{created['id']}/publish", headers=a)
    assert blocked.status_code == 409 and blocked.json()["code"] == "required_filter_missing" and "Level" in blocked.json()["message"]
    c.patch(f"/api/admin/problems/{created['id']}", json={"filter_values": {"level": ["intro"]}}, headers=a)
    db.query(Problem).filter(Problem.id == created["id"]).update({"status": ProblemStatus.validated})
    db.commit()
    assert c.post(f"/api/admin/problems/{created['id']}/publish", headers=a).status_code == 200
    # an inactive required filter does not block
    other = c.post("/api/admin/problems", json=_create_payload(slug="mux3"), headers=a).json()
    flt = _by_slug(c.get("/api/admin/filters", headers=a).json())["level"]
    c.patch(f"/api/admin/filters/{flt['id']}", json={"active": False}, headers=a)
    db.query(Problem).filter(Problem.id == other["id"]).update({"status": ProblemStatus.validated})
    db.commit()
    assert c.post(f"/api/admin/problems/{other['id']}/publish", headers=a).status_code == 200


# ── migration ──────────────────────────────────────────────────────────

def test_migration_creates_seeds_and_reverses():
    """Runs the real Alembic chain on its own throwaway database."""
    url = make_url(settings.database_url)
    name = f"bcmig_{uuid.uuid4().hex[:8]}"
    admin = psycopg.connect(url.set(drivername="postgresql", database="postgres").render_as_string(hide_password=False), autocommit=True)
    admin.execute(f'CREATE DATABASE "{name}"')
    target = url.set(database=name)
    dsn = target.set(drivername="postgresql").render_as_string(hide_password=False)
    env = {**os.environ, "DATABASE_URL": target.render_as_string(hide_password=False), "DATABASE_SCHEMA": ""}

    def alembic(*args):
        return subprocess.run(["alembic", *args], cwd="/app", env=env, capture_output=True, text=True, check=True)

    def tables():
        with psycopg.connect(dsn) as c:
            return {r[0] for r in c.execute("select table_name from information_schema.tables where table_schema='public'").fetchall()}

    try:
        alembic("upgrade", "f7b2d4a9c6e1")
        assert not ({"filters", "filter_options", "problem_filter_values"} & tables())
        with psycopg.connect(dsn, autocommit=True) as c:
            c.execute("insert into topics (id, slug, name) values (gen_random_uuid(), 'counters', 'Counters'), (gen_random_uuid(), 'adders', 'Adders')")
        alembic("upgrade", "head")
        assert {"filters", "filter_options", "problem_filter_values"} <= tables()
        with psycopg.connect(dsn) as c:
            rows = c.execute("select slug, selection, required, builtin, binds_to, position from filters order by position").fetchall()
            assert rows == [("difficulty", "single", True, True, "difficulty", 0), ("kind", "single", True, True, "kind", 1),
                            ("language", "single", True, True, "language", 2), ("topic", "multiple", False, True, "topic", 3)]
            opts = lambda f: [r[0] for r in c.execute("select o.slug from filter_options o join filters f on f.id=o.filter_id where f.slug=%s order by o.position", (f,)).fetchall()]
            assert opts("difficulty") == ["easy", "medium", "hard"] and opts("kind") == ["combinational", "sequential"]
            assert opts("language") == ["sv", "v"] and sorted(opts("topic")) == ["adders", "counters"]  # generated from existing topics
        alembic("downgrade", "-1")
        assert not ({"filters", "filter_options", "problem_filter_values"} & tables())
        alembic("upgrade", "head")
        assert {"filters", "filter_options", "problem_filter_values"} <= tables()
    finally:
        admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        admin.close()
