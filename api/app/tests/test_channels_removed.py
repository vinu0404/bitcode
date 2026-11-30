"""Bitcode problems are Verilog, not split into Bitronics channels: the
`domain` column, field and filter are gone, replaced by type (kind), language
and topic filters and by_kind stats."""

import os
import subprocess
import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlalchemy.engine import make_url

from app.config import settings
from app.deps import get_db
from app.main import app
from app.models.problem import Problem, ProblemKind, ProblemStatus, Topic
from app.models.submission import Result, Submission, SubmitMode, Verdict
from app.models.user import User, UserRole
from app.security import create_access_token, hash_password


def _problem(number, slug, kind, difficulty="easy", language="sv", topics=()):
    return Problem(
        slug=slug, number=number, title=f"Problem {slug}", language=language, difficulty=difficulty, kind=kind,
        statement_md="x", starter_code="module m; endmodule", interface={"module": slug, "ports": []},
        constraints={}, rubric={"interface": 20, "functional": 80}, status=ProblemStatus.published, order_index=number,
        topics=list(topics),
    )


@pytest.fixture()
def world(db):
    """Three published problems and a student, removed again afterwards."""
    adders = Topic(slug="arithmetic", name="Arithmetic")
    fsm = Topic(slug="state-machines", name="State machines")
    db.add_all([adders, fsm])
    db.flush()
    db.add_all([
        _problem(1, "xor8", ProblemKind.combinational, "easy", "sv", [adders]),
        _problem(2, "adder4", ProblemKind.combinational, "medium", "v", [adders]),
        _problem(3, "counter4", ProblemKind.sequential, "medium", "sv", [fsm]),
    ])
    student = User(email="s@example.com", password_hash=hash_password("correct horse battery"), role=UserRole.student)
    admin = User(email="a@example.com", password_hash=hash_password("correct horse battery"), role=UserRole.admin)
    db.add_all([student, admin])
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    yield {
        "client": TestClient(app),
        "student": {"authorization": f"Bearer {create_access_token(student.id, 'student')}"},
        "admin": {"authorization": f"Bearer {create_access_token(admin.id, 'admin')}"},
        "student_id": student.id,
    }
    app.dependency_overrides.clear()
    db.execute(text("TRUNCATE problems, topics RESTART IDENTITY CASCADE"))
    db.commit()


def test_problem_model_and_table_have_no_domain(db):
    assert not hasattr(Problem, "domain")
    assert "domain" not in {c["name"] for c in inspect(db.get_bind()).get_columns("problems")}


def test_list_items_carry_type_language_and_topics_but_no_domain(world):
    r = world["client"].get("/api/problems", headers=world["student"])
    assert r.status_code == 200
    items = r.json()["items"]
    assert [i["slug"] for i in items] == ["xor8", "adder4", "counter4"]
    for item in items:
        assert "domain" not in item
        assert item["kind"] in ("combinational", "sequential") and item["language"] in ("sv", "v")
    assert [t["slug"] for t in items[2]["topics"]] == ["state-machines"]


def test_filter_by_kind(world):
    c, h = world["client"], world["student"]
    seq = c.get("/api/problems?kind=sequential", headers=h).json()
    assert [i["slug"] for i in seq["items"]] == ["counter4"] and seq["total"] == 1
    comb = c.get("/api/problems?kind=combinational", headers=h).json()
    assert [i["slug"] for i in comb["items"]] == ["xor8", "adder4"]
    assert c.get("/api/problems?kind=quantum", headers=h).status_code == 422


def test_filter_by_topic_slug_or_name_and_combined_with_others(world):
    c, h = world["client"], world["student"]
    by_slug = c.get("/api/problems?topic=arithmetic", headers=h).json()
    by_name = c.get("/api/problems?topic=ARITHMETIC", headers=h).json()
    assert [i["slug"] for i in by_slug["items"]] == [i["slug"] for i in by_name["items"]] == ["xor8", "adder4"]
    both = c.get("/api/problems?topic=arithmetic&difficulty=medium&language=v&kind=combinational", headers=h).json()
    assert [i["slug"] for i in both["items"]] == ["adder4"]
    assert c.get("/api/problems?topic=nothing", headers=h).json()["total"] == 0


def test_the_old_domain_parameter_is_ignored_not_an_error(world):
    r = world["client"].get("/api/problems?domain=embedded", headers=world["student"])
    assert r.status_code == 200 and r.json()["total"] == 3


def test_problem_detail_has_no_domain(world):
    r = world["client"].get("/api/problems/counter4", headers=world["student"])
    assert r.status_code == 200 and "domain" not in r.json() and r.json()["kind"] == "sequential"


def test_stats_are_split_by_kind_not_domain(world, db):
    problem = db.query(Problem).filter(Problem.slug == "xor8").one()
    sub = Submission(user_id=world["student_id"], problem_id=problem.id, mode=SubmitMode.submit, code="module m; endmodule")
    db.add(sub)
    db.flush()
    db.add(Result(submission_id=sub.id, verdict=Verdict.CORRECT, verdict_word="ACCEPTED", score=100, compile_ok=True, passed=2, total=2, sim_ms=5))
    db.commit()
    body = world["client"].get("/api/me/stats", headers=world["student"]).json()
    assert "by_domain" not in body
    assert body["by_kind"] == [
        {"kind": "combinational", "solved": 1, "total": 2},
        {"kind": "sequential", "solved": 0, "total": 1},
    ]
    recent = world["client"].get("/api/me/recent", headers=world["student"]).json()
    assert "domain" not in recent["recent"][0] and recent["recent"][0]["kind"] == "combinational"
    assert "domain" not in recent["next_up"] and recent["next_up"]["kind"] in ("combinational", "sequential")


def test_public_catalogue_shape(world):
    body = TestClient(app).get("/api/public/catalogue?limit=2").json()
    assert body["total"] == 3 and body["by_kind"] == {"combinational": 2, "sequential": 1} and "by_domain" not in body
    assert [set(i) for i in body["items"]] == [{"slug", "number", "title", "difficulty", "kind", "language"}] * 2


def test_admin_creates_a_problem_without_a_domain(world):
    payload = {
        "slug": "mux2", "title": "Build a 2-to-1 mux", "difficulty": "easy", "kind": "combinational", "statement_md": "Select one of two inputs.",
        "ports": [{"name": "a", "dir": "input", "width": 1}, {"name": "b", "dir": "input", "width": 1}, {"name": "y", "dir": "output", "width": 1}],
        "rubric": {"interface": 20, "functional": 80}, "topics": ["Selection"],
    }
    r = world["client"].post("/api/admin/problems", json={**payload, "domain": "embedded"}, headers=world["admin"])
    assert r.status_code == 201, r.text
    assert "domain" not in r.json() and r.json()["language"] == "sv" and r.json()["number"] == 4
    detail = world["client"].get(f"/api/admin/problems/{r.json()['id']}", headers=world["admin"]).json()
    assert "domain" not in detail
    patched = world["client"].patch(f"/api/admin/problems/{r.json()['id']}", json={"title": "Two-way mux", "domain": "vlsi"}, headers=world["admin"])
    assert patched.status_code == 200 and "domain" not in patched.json()
    listing = world["client"].get("/api/admin/problems", headers=world["admin"]).json()
    assert all("domain" not in i for i in listing["items"])


def test_migration_drops_the_column_and_downgrade_restores_it():
    """Runs the real Alembic chain on its own throwaway database."""
    url = make_url(settings.database_url)
    name = f"bcmig_{uuid.uuid4().hex[:8]}"
    admin = psycopg.connect(url.set(drivername="postgresql", database="postgres").render_as_string(hide_password=False), autocommit=True)
    admin.execute(f'CREATE DATABASE "{name}"')
    target = url.set(database=name)
    env = {**os.environ, "DATABASE_URL": target.render_as_string(hide_password=False), "DATABASE_SCHEMA": ""}

    def alembic(*args):
        return subprocess.run(["alembic", *args], cwd="/app", env=env, capture_output=True, text=True, check=True)

    def has_domain():
        with psycopg.connect(target.set(drivername="postgresql").render_as_string(hide_password=False)) as c:
            cols = c.execute("select column_name from information_schema.columns where table_name='problems'").fetchall()
            checks = c.execute("select conname from pg_constraint where conname='ck_problems_domain'").fetchall()
        return ("domain" in {r[0] for r in cols}), bool(checks)

    try:
        alembic("upgrade", "e5a8c3d1f9b2")
        assert has_domain() == (True, True)
        with psycopg.connect(target.set(drivername="postgresql").render_as_string(hide_password=False), autocommit=True) as c:
            c.execute(
                "insert into problems (id, slug, number, title, difficulty, kind, statement_md, starter_code, interface, constraints, rubric, sample_tests, status, order_index) "
                "values (gen_random_uuid(), 'p', 1, 't', 'easy', 'combinational', 'x', 'x', '{}', '{}', '{}', '[]', 'draft', 1)"
            )
        alembic("upgrade", "f7b2d4a9c6e1")
        assert has_domain() == (False, False)
        alembic("downgrade", "e5a8c3d1f9b2")
        assert has_domain() == (True, True)
        with psycopg.connect(target.set(drivername="postgresql").render_as_string(hide_password=False)) as c:
            assert c.execute("select domain from problems").fetchall() == [("vlsi",)]
        alembic("upgrade", "head")
        assert has_domain() == (False, False)
    finally:
        admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        admin.close()
