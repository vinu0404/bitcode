"""The Run transcript must carry visible-test information only, and the
simulator process must not inherit the server's secrets. Needs the real
iverilog/vvp sandbox."""

import json
import re
import subprocess
from pathlib import Path

import pytest

from app.engine import sim
from app.engine.grader import run_visible_tests
from app.engine.loader import problem_spec_from_dict
from app.engine.stub import build_starter_code

SEED_DIR = Path(__file__).resolve().parents[1] / "seed" / "problems"
SLUGS = ["bitwise_xor8", "adder4", "mux4to1", "counter4", "shift_reg4"]


def _spec(slug):
    return problem_spec_from_dict(json.loads((SEED_DIR / f"{slug}.json").read_text()))


def _assert_no_hidden_information(spec, transcript):
    assert "##" not in transcript
    for t in spec.tests:
        if t.visible:
            continue
        assert not re.search(rf"\b{re.escape(t.test_id)}\b", transcript), f"hidden id {t.test_id} leaked"
        assert t.purpose not in transcript, f"hidden purpose {t.purpose!r} leaked"


@pytest.mark.parametrize("slug", SLUGS)
def test_transcript_of_a_passing_run_shows_visible_tests_only(slug):
    spec = _spec(slug)
    result = run_visible_tests(spec, spec.reference_sv)
    text = result.transcript
    assert text.startswith("Bitcode run transcript") and f"Module: {spec.module}" in text
    assert "# iverilog -g2012" in text and "# vvp sim.vvp" in text and "Result: PASSED" in text
    visible = [t for t in spec.tests if t.visible]
    assert f"Visible tests passed: {len(visible)} of {len(visible)}" in text
    for t in visible:
        assert t.purpose in text
    _assert_no_hidden_information(spec, text)


@pytest.mark.parametrize("slug", SLUGS)
def test_transcript_of_a_failing_run_never_exposes_hidden_tests(slug):
    spec = _spec(slug)
    result = run_visible_tests(spec, build_starter_code(spec))  # the empty stub fails
    assert result.verdict_word in ("WRONG ANSWER", "RUNTIME ERROR", "TIME LIMIT")
    assert "FAIL" in result.transcript or "stopped" in result.transcript or "time limit" in result.transcript
    _assert_no_hidden_information(spec, result.transcript)


def test_anything_the_testbench_prints_beyond_the_visible_checks_stays_out():
    spec = _spec("counter4")
    marker = "SECRET_HIDDEN_MARKER_9f3a"
    leaky = spec.testbench_sv.replace('$display("##DONE");', f'$display("{marker} exp=deadbeef"); $display("##TEST T9 PASS exp=1 got=1"); $display("##DONE");', 1)
    assert marker in leaky
    from dataclasses import replace

    result = run_visible_tests(replace(spec, testbench_sv=leaky), spec.reference_sv)
    assert marker not in result.transcript and "deadbeef" not in result.transcript and "T9" not in result.transcript
    assert marker not in json.dumps([c.text for c in result.console])


def test_transcript_for_a_compile_error_points_at_the_students_line():
    spec = _spec("counter4")
    broken = spec.reference_sv.replace("endmodule", "endmodul")
    result = run_visible_tests(spec, broken)
    assert result.verdict_word == "COMPILE ERROR"
    assert "ERROR" in result.transcript and "student.sv:" in result.transcript
    assert "# vvp" not in result.transcript and "Result: COMPILE ERROR" in result.transcript
    _assert_no_hidden_information(spec, result.transcript)


def test_transcript_for_a_rejected_submission_says_it_never_compiled():
    spec = _spec("counter4")
    code = spec.reference_sv.replace("endmodule", '  initial $display("hi");\nendmodule', 1)
    result = run_visible_tests(spec, code)
    assert "# Rejected before compiling" in result.transcript and "$display" in result.transcript
    assert "# iverilog" not in result.transcript


def test_run_endpoint_returns_the_transcript(monkeypatch):
    from app.engine.types import CompileResult, TestsRunResult
    from app.schemas.grade import RunResponse

    result = TestsRunResult(compile=CompileResult(ok=True), ran=True, timed_out=False, verdict_word="PASSED", transcript="Bitcode run transcript\n")
    body = RunResponse(verdict_word=result.verdict_word, compile=result.compile, ran=True, timed_out=False, duration_ms=1, tests=[], console=[], transcript=result.transcript)
    assert body.model_dump()["transcript"].startswith("Bitcode run transcript")


# ── environment scrub ──────────────────────────────────────────────────

SECRETS = {
    "DATABASE_URL": "postgresql://u:pw-sentinel@h/db",
    "OPENAI_API_KEY": "sk-sentinel-123",
    "JWT_SECRET": "jwt-sentinel-456",
    "SUPABASE_PUBLISHABLE_KEY": "sb-sentinel-789",
    "BOOTSTRAP_ADMIN_PASSWORD": "admin-sentinel-000",
}


def test_sandbox_env_has_only_the_few_variables_a_simulator_needs(monkeypatch, tmp_path):
    for k, v in SECRETS.items():
        monkeypatch.setenv(k, v)
    env = sim.sandbox_env(tmp_path)
    assert set(env) == {"PATH", "HOME", "TMPDIR", "LANG", "LC_ALL"}
    assert env["HOME"] == str(tmp_path)
    assert not (set(SECRETS) & set(env))
    out = subprocess.run(["env"], env=env, capture_output=True, text=True).stdout
    for v in SECRETS.values():
        assert v not in out


def test_both_simulator_steps_pass_the_scrubbed_environment(monkeypatch):
    for k, v in SECRETS.items():
        monkeypatch.setenv(k, v)
    seen = []
    real = subprocess.run

    def spy(*args, **kwargs):
        seen.append(kwargs.get("env"))
        return real(*args, **kwargs)

    monkeypatch.setattr(sim.subprocess, "run", spy)
    spec = _spec("counter4")
    sim.compile_and_run(spec.reference_sv, spec.testbench_sv)
    assert len(seen) == 2 and all(e is not None for e in seen)  # compile and run
    for env in seen:
        assert not (set(SECRETS) & set(env))


def test_the_compile_and_run_children_really_hold_no_server_secrets(monkeypatch, tmp_path):
    """A real probe of both steps: stand-in iverilog and vvp programs that
    print their own environment. (`$system` is not defined in this Icarus, so
    the test measures what the sandbox hands the child process directly.)"""
    for k, v in SECRETS.items():
        monkeypatch.setenv(k, v)
    fake_iverilog = tmp_path / "fake-iverilog"
    fake_iverilog.write_text("#!/bin/sh\nenv >&2\ntouch sim.vvp\n")
    fake_vvp = tmp_path / "fake-vvp"
    fake_vvp.write_text("#!/bin/sh\nenv\n")
    for f in (fake_iverilog, fake_vvp):
        f.chmod(0o755)
    monkeypatch.setattr(sim.settings, "iverilog_bin", str(fake_iverilog))
    monkeypatch.setattr(sim.settings, "vvp_bin", str(fake_vvp))

    compile_result, _timed_out, _undef, stdout, _ms, _vcd = sim.compile_and_run_files({"x.sv": "module x; endmodule\n"})
    assert compile_result.ok
    for label, output in (("compile", compile_result.errors), ("run", stdout)):
        assert "PATH=" in output and "HOME=/tmp/bitcode-" in output, f"the {label} probe did not run"
        for v in SECRETS.values():
            assert v not in output, f"a secret reached the {label} step"
        assert not re.search(r"^(DATABASE_URL|OPENAI_API_KEY|JWT_SECRET|SUPABASE_\w+|BOOTSTRAP_\w+)=", output, re.MULTILINE)
