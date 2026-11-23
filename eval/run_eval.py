"""Score jobwatch against 78 labelled live roles.

    python eval/run_eval.py rules            # the rules alone, offline
    python eval/run_eval.py model [--runs N] # rules plus the model reading (needs ANTHROPIC_API_KEY)

Each role in roles.json carries a label saying whether someone living in Czechia can take it ("yes", "no" or
"unclear"). The score asks one question: how many of the open roles reach the top group ("europe-remote"), and how
many closed ones get there too. A role labelled "unclear" counts as neither a hit nor a miss.
"""
import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import jobwatch as jw  # noqa: E402

ROLES = Path(__file__).parent / "roles.json"
RESULTS = Path(__file__).parent / "results"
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


def read_all(roles: list[dict], client, workers: int = 4) -> dict[int, dict | None]:
    """One model reading per role the rules would send to the model (role number -> reading, or None when the
    call gave no usable answer). Roles the rules don't send are left out."""
    todo = [(r["n"], job_of(r)) for r in roles]
    todo = [(n, job) for n, job in todo if job.verdict in jw.READ_VERDICTS]

    def read(item):
        n, job = item
        try:
            return n, jw.ask_model(job, client)
        except Exception:
            return n, None

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return dict(pool.map(read, todo))


def final_groups(roles: list[dict], readings: dict[int, dict | None]) -> dict[int, str]:
    """Each role's group after the rules and, where there is one, the model reading."""
    return {r["n"]: jw.apply_reading(job_of(r), readings.get(r["n"])).verdict for r in roles}


def run_model(roles: list[dict], runs: int, client, out_dir: Path = RESULTS) -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    all_groups = []
    for i in range(1, runs + 1):
        readings = read_all(roles, client)
        groups = final_groups(roles, readings)
        all_groups.append(groups)
        s = score(groups, roles)
        not_read = sum(v is None for v in readings.values())
        print(f"reading {i} of {runs}")
        print(table(s))
        print(f"top group: {s['top_size']} roles, {s['top_closed']} closed, {s['top_unclear']} unclear")
        print(f"not read: {not_read}\n")
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"{stamp}-{i}.json").write_text(json.dumps(
            {"model": jw.MODEL, "readings": {str(n): v for n, v in readings.items()},
             "groups": {str(n): g for n, g in groups.items()}, "score": s, "not_read": not_read},
            ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    moved = [r for r in roles if len({g[r["n"]] for g in all_groups}) > 1]
    print(f"same group in every reading: {len(roles) - len(moved)} of {len(roles)}")
    for r in moved:
        print(f"  #{r['n']} {r['title']} ({r['company']}, labelled {r['label']['open']}): "
              + " / ".join(g[r["n"]] for g in all_groups))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="run_eval.py", description="Score jobwatch against labelled roles.")
    parser.add_argument("mode", choices=["rules", "model"])
    parser.add_argument("--runs", type=int, default=2, help="model readings of the whole set (model mode)")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    roles = load_roles()
    if args.mode == "rules":
        print(table(score({r["n"]: job_of(r).verdict for r in roles}, roles)))
        return 0
    client = jw.make_client()
    if client is None:
        print("model mode needs ANTHROPIC_API_KEY set and the anthropic package installed "
              "(pip install anthropic); nothing was read or written", file=sys.stderr)
        return 2
    run_model(roles, max(1, args.runs), client)
    return 0


if __name__ == "__main__":
    sys.exit(main())
