"""Editing a published problem only sends it back to draft when the edit can
change how it is graded; labels, titles, hints, topics and categories do not."""

import pytest

from app.models.problem import Problem, ProblemStatus
from app.tests.test_dynamic_filters import world  # noqa: F401  (shared fixture)


def _patch(world, body):
    problem = world["db"].query(Problem).filter_by(slug="xor8").one()
    r = world["c"].patch(f"/api/admin/problems/{problem.id}", json=body, headers=world["admin"])
    assert r.status_code == 200, r.text
    world["db"].refresh(problem)
    return problem.status


@pytest.mark.parametrize(
    "body",
    [
        {"title": "A new title"},
        {"hints": ["Think about the carry."]},
        {"difficulty": "hard"},
        {"statement_md": "Updated statement."},
        {"topics": ["arithmetic", "state_machines"]},
        {"language": "v"},
        {"filter_values": {}},
    ],
)
def test_label_edits_keep_a_published_problem_published(world, body):  # noqa: F811
    assert _patch(world, body) == ProblemStatus.published


@pytest.mark.parametrize(
    "body",
    [
        {"ports": [{"name": "a", "dir": "input", "width": 8}]},
        {"rubric": {"interface": 20, "functional": 80}},
        {"banned_tasks": ["$system"]},
        {"kind": "sequential"},
        {"reset_sync": True, "reset_active_high": True},
        {"tests": [{"test_id": "T1", "purpose": "p", "category": "logic", "hint": "h", "bucket": "functional", "visible": True}]},
    ],
)
def test_grading_edits_send_it_back_to_draft(world, body):  # noqa: F811
    assert _patch(world, body) == ProblemStatus.draft
