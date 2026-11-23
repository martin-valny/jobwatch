"""Score jobwatch against 78 labelled live roles.

    python eval/run_eval.py rules            # the rules alone, offline
    python eval/run_eval.py model [--runs N] # rules plus the model reading (needs ANTHROPIC_API_KEY)

Each role in roles.json carries a label saying whether someone living in Czechia can take it ("yes", "no" or
"unclear"). The score asks one question: how many of the open roles reach the top group ("europe-remote"), and how
many closed ones get there too. A role labelled "unclear" counts as neither a hit nor a miss.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import jobwatch as jw  # noqa: E402

ROLES = Path(__file__).parent / "roles.json"
TOP = "europe-remote"


def load_roles(path: Path = ROLES) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def job_of(role: dict) -> jw.Job:
    """The role as jobwatch would have fetched it, classified by the rules."""
    job = jw.Job(company=role["company"], ats=role["ats"], id=role["id"], title=role["title"],
                 locations=list(role["locations"]), remote_flag=role["remote_flag"], url=role["url"],
                 text=role["text"], slug=role["slug"], form=list(role.get("form") or []),
                 remote_weak=role.get("remote_weak", False))
    return jw.classify(job)


def score(groups: dict[int, str], roles: list[dict]) -> dict:
    """How the labelled roles fall into groups. groups maps role number to verdict."""
    by_group: dict[str, dict[str, int]] = {}
    for r in roles:
        g = groups[r["n"]]
        by_group.setdefault(g, {"yes": 0, "no": 0, "unclear": 0})[r["label"]["open"]] += 1
    top = by_group.get(TOP, {"yes": 0, "no": 0, "unclear": 0})
    return {
        "open_total": sum(r["label"]["open"] == "yes" for r in roles),
        "open_in_top": top["yes"],
        "top_size": sum(top.values()),
        "top_closed": top["no"],
        "top_unclear": top["unclear"],
        "by_group": by_group,
    }


def table(s: dict) -> str:
    lines = [f"{'group':<18}{'open':>6}{'closed':>8}{'unclear':>9}"]
    for g in list(jw.VERDICTS) + sorted(set(s["by_group"]) - set(jw.VERDICTS)):
        if g in s["by_group"]:
            c = s["by_group"][g]
            lines.append(f"{g:<18}{c['yes']:>6}{c['no']:>8}{c['unclear']:>9}")
    lines.append(f"open roles in the top group: {s['open_in_top']} of {s['open_total']}")
    lines.append(f"closed roles in the top group: {s['top_closed']}")
    return "\n".join(lines)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    mode = argv[0] if argv else ""
    roles = load_roles()
    if mode == "rules":
        print(table(score({r["n"]: job_of(r).verdict for r in roles}, roles)))
        return 0
    print(__doc__.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
