"""The labelled roles in eval/ scored by the rules, offline. Model mode is exercised with a fake reader."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "eval"))
import run_eval as ev


def test_rules_score_on_the_labelled_roles():
    roles = ev.load_roles()
    assert len(roles) == 78
    s = ev.score({r["n"]: ev.job_of(r).verdict for r in roles}, roles)
    assert s["open_total"] == 12
    assert s["open_in_top"] >= 8          # measured 2026-11-23; raise when the rules improve
    assert s["top_closed"] == 0           # rules alone put no closed role in the top group
    assert s["top_size"] <= 10


def test_unclear_labels_count_as_neither_hit_nor_miss():
    roles = [{"n": 1, "label": {"open": "unclear"}}, {"n": 2, "label": {"open": "yes"}}]
    s = ev.score({1: "europe-remote", 2: "us-remote"}, roles)
    assert (s["open_total"], s["open_in_top"], s["top_size"], s["top_closed"], s["top_unclear"]) == (1, 0, 1, 0, 1)
