"""The labelled roles in eval/ scored by the rules, offline. Model mode is exercised with a fake reader."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "eval"))
import run_eval as ev


def test_rules_score_on_the_labelled_roles():
    roles = ev.load_roles()
    assert len(roles) == 78
    s = ev.score({r["n"]: ev.job_of(r).verdict for r in roles}, roles)
    assert s["open_total"] == 12
    assert s["open_in_top"] >= 9          # 8 on 2026-11-23; 9 once "outside the US: contractor" counted
    assert s["top_closed"] == 0           # rules alone put no closed role in the top group
    assert s["top_size"] <= 11            # 10 → 11: #62 (labelled unclear) has the same "Outside the US: contractor" text as #64


def test_unclear_labels_count_as_neither_hit_nor_miss():
    roles = [{"n": 1, "label": {"open": "unclear"}}, {"n": 2, "label": {"open": "yes"}}]
    s = ev.score({1: "europe-remote", 2: "us-remote"}, roles)
    assert (s["open_total"], s["open_in_top"], s["top_size"], s["top_closed"], s["top_unclear"]) == (1, 0, 1, 0, 1)


class _Fake:
    def __init__(self, answer): self.answer, self.calls = answer, 0
    def __call__(self, job, client):
        self.calls += 1
        return self.answer(job)


def test_final_groups_apply_readings_only_where_the_rules_ask(monkeypatch):
    roles = ev.load_roles()[:10]
    europe = {"where_kind": "europe_wide", "countries": [], "basis": "stated", "where": "Europe",
              "employment": "unstated", "quote": None}
    def answer(job):
        return {**europe, "quote": job.title}          # the title is always in what the model was shown
    fake = _Fake(answer); monkeypatch.setattr(ev.jw, "ask_model", fake)
    readings = ev.read_all(roles, client=object(), workers=1)
    groups = ev.final_groups(roles, readings)
    readable = [r for r in roles if ev.job_of(r).verdict in ev.jw.READ_VERDICTS]
    assert fake.calls == len(readable)
    assert all(groups[r["n"]] == "europe-remote" for r in readable)


def test_a_failed_reading_leaves_the_rule_group(monkeypatch):
    roles = ev.load_roles()[:5]
    monkeypatch.setattr(ev.jw, "ask_model", lambda job, client: None)
    groups = ev.final_groups(roles, ev.read_all(roles, client=object(), workers=1))
    assert groups == {r["n"]: ev.job_of(r).verdict for r in roles}


def test_model_mode_without_a_client_exits_2(monkeypatch, capsys):
    monkeypatch.setattr(ev.jw, "make_client", lambda: None)
    assert ev.main(["model"]) == 2 and "ANTHROPIC_API_KEY" in capsys.readouterr().err


def test_roles_the_rules_do_not_send_are_never_read(monkeypatch):
    roles = ev.load_roles()[:6]
    skip = ev.job_of(roles[0]).verdict
    monkeypatch.setattr(ev.jw, "READ_VERDICTS", ev.jw.READ_VERDICTS - {skip})
    seen = []
    monkeypatch.setattr(ev.jw, "ask_model", lambda job, client: seen.append(job.id))
    readings = ev.read_all(roles, client=object(), workers=1)
    skipped = {r["n"] for r in roles if ev.job_of(r).verdict == skip}
    assert skipped and not skipped & set(readings)
    assert len(seen) == len(roles) - len(skipped)


def test_model_run_counts_failures_and_compares_groups_across_readings(monkeypatch, tmp_path, capsys):
    roles = ev.load_roles()[:5]
    calls = {"n": 0}
    def answer(job, client):
        calls["n"] += 1
        if job.id == roles[0]["id"]:
            raise RuntimeError("connection reset")          # a call that fails mid-run
        reading = calls["n"] <= len(roles)                     # first reading: Europe-wide; second: US
        kind = "europe_wide" if reading else "us_canada"
        return {"where_kind": kind, "countries": [], "basis": "stated", "where": "", "employment": "unstated",
                "quote": job.title}
    monkeypatch.setattr(ev.jw, "ask_model", answer)
    ev.run_model(roles, 2, client=object(), out_dir=tmp_path)
    out = capsys.readouterr().out
    assert out.count("not read: 1") == 2
    files = sorted(tmp_path.glob("*.json"))
    assert len(files) == 2
    saved = [json.loads(f.read_text(encoding="utf-8"))["groups"] for f in files]
    moved = sum(saved[0][str(r["n"])] != saved[1][str(r["n"])] for r in roles)
    assert moved >= 1 and f"same group in every reading: {5 - moved} of 5" in out
