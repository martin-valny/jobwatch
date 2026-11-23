# Fit Ranking Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Inside each group, list the roles that fit Martin's profile first, and show seniority, salary and a one-line summary for each role the model read.

**Architecture:** The model reading returns four more fields (seniority, salary, summary, skills). A plain scoring function, with no model involved, turns a role plus a `[profile]` block in `companies.toml` into a number and the reasons for it; groups are sorted by that number. The score is deterministic so it can be explained on the report line and tested offline.

**Tech Stack:** Python standard library; `anthropic` for the reading; pytest.

**Spec:** `docs/superpowers/plans/2026-11-24-roadmap.md` (plan 4).

## Global Constraints

- The place reading must not get worse: after the prompt and schema change, `python eval/run_eval.py model --runs 2` must show open roles in the top group at 11 of 12 or better in both runs, and the result goes in the commit message. If it falls short, revert the prompt change and report; do not tune the prompt against the 78 roles more than once.
- A role with no model reading still gets a score, from its title and text.
- `[profile]` lives in a public repo: it holds keywords and levels, nothing personal.
- With no `[profile]` block the order inside a group is today's (company, then title) and no fit line is printed.
- Saved readings from before this change lack the new fields: they still apply, with the new fields empty.
- Branch: `fit-ranking`.

## Review Focus

1. A saved reading in the old shape (six keys): applied as before, no crash, no re-read.
2. A salary the model returns with odd spacing or currency words ("EUR 90.000 – 110.000 gross p.a."): shown as given, never parsed into numbers.
3. A profile keyword that is a regular-expression special ("c++", "r&d"): `want` entries are matched as regular expressions, as the title lists are, and a broken pattern fails at start with the entry named.
4. Two roles with the same score: order falls back to company, then title, so reports are stable between runs.
5. A summary longer than asked: cut at 200 characters on a word boundary in the report.

---

### Task 1: The reading returns seniority, salary, summary and skills

**Files:**
- Modify: `jobwatch.py` (`READ_SCHEMA`, `READ_PROMPT`, `ask_model`'s answer check, `Reader.__call__`'s cached-reading check, `apply_reading`, `Job`)
- Test: `tests/test_jobwatch.py`

**Interfaces:**
- Produces:
  - `READ_SCHEMA` gains required keys `seniority` (enum `intern`, `junior`, `mid`, `senior`, `staff_principal`, `manager`, `unstated`), `salary` (string, empty when the posting gives none), `summary` (string), `skills` (array of strings).
  - `PLACE_KEYS = ("where_kind", "countries", "basis", "where", "employment", "quote")`: a saved or returned reading is usable when it has these; the four new keys default to `"unstated"`, `""`, `""`, `[]`.
  - `Job.seniority: str = ""`, `Job.salary: str = ""`, `Job.summary: str = ""`, `Job.skills: list[str]`, set by `apply_reading` from a usable reading (even when the rules' top-group verdict is kept).

- [ ] **Step 1: Write the failing tests**

```python
FULL = {**YES, "seniority": "senior", "salary": "EUR 90.000 – 110.000 gross p.a.",
        "summary": "Builds single-cell analysis pipelines for a drug discovery team.", "skills": ["Python", "scRNA-seq"]}


def test_reading_fills_the_role_details():
    j = jw.apply_reading(read_job(), FULL)
    assert (j.seniority, j.salary) == ("senior", "EUR 90.000 – 110.000 gross p.a.")
    assert j.summary.startswith("Builds single-cell") and j.skills == ["Python", "scRNA-seq"]
    kept = jw.apply_reading(read_job(["Remote, Europe"]), {**FULL, "where_kind": "us_canada"})
    assert kept.verdict == "europe-remote" and kept.seniority == "senior"           # details apply even when the group is kept


def test_an_old_saved_reading_still_applies():
    state = {"readings": {"ashby:Acme:1": {**YES, "date": "2026-11-23"}}}             # six keys, no details
    j = jw.Reader(state, None, cap=5, today=date(2026, 11, 24))(read_job(), new=False)
    assert j.verdict == "europe-remote" and (j.seniority, j.salary, j.summary, j.skills) == ("", "", "", [])


def test_ask_model_accepts_the_full_answer_and_asks_for_the_new_fields():
    client = FakeClient(answer=FULL)
    assert jw.ask_model(read_job(), client) == FULL
    props = client.messages.calls[0]["output_config"]["format"]["schema"]["properties"]
    assert {"seniority", "salary", "summary", "skills"} <= set(props)
```

Update `FakeClient`-based tests that return `YES` through `ask_model` to return `FULL`.

- [ ] **Step 2: Run to see them fail**

Run: `.venv/bin/python -m pytest -q -k "role_details or old_saved or full_answer"`
Expected: FAIL with `AttributeError: 'Job' object has no attribute 'seniority'`.

- [ ] **Step 3: Implement**

Append to `READ_PROMPT`, after the existing text and without changing it:

```text

Also report, from the posting only:
"seniority": the level of the role: "intern", "junior", "mid", "senior", "staff_principal" (staff, principal,
lead individual contributor), "manager" (manages people: manager, director, head, VP), or "unstated".
"salary": the pay range exactly as the posting writes it, with currency and period; an empty string if none is given.
"summary": one sentence, at most 25 words, on what the person will do. No company praise.
"skills": up to six tools, methods or fields the posting asks for, in its own words.
```

`"unstated"` seniority is stored on the job as `""`.

- [ ] **Step 4: Run the tests, then the eval**

Run: `.venv/bin/python -m pytest -q` (expected: all pass), then the model-mode eval from Global Constraints.

- [ ] **Step 5: Commit**

```bash
git add jobwatch.py tests/test_jobwatch.py
git commit -m "Model reading also returns seniority, salary, a one-line summary and skills"
```

---

### Task 2: Score and sort by fit

**Files:**
- Modify: `jobwatch.py` (new `fit`, `_verdict_groups`, `render`, `run`), `companies.toml`, `README.md`
- Test: `tests/test_jobwatch.py`

**Interfaces:**
- Consumes: `Job.seniority`, `Job.skills`, `Job.summary` from Task 1.
- Produces:
  - `@dataclass class Profile: want: list[re.Pattern]; avoid: list[re.Pattern]; levels: set[str]`; `load_profile(cfg: dict) -> Profile | None` (`None` when there is no `[profile]` block; raises `ValueError` naming the entry for a pattern that does not compile).
  - `fit(job: Job, profile: Profile, strict: bool) -> tuple[int, list[str]]`: the score and the reasons, in this order.
  - `Job.fit: int | None = None`, `Job.fit_why: list[str]`.

Scoring, exactly:

| Signal | Points | Reason text |
|---|---|---|
| Title matched the strict title list (`strict=True`) | +3 | `title match` |
| Each `want` pattern found in the title | +2 each, at most +4 | the matched text |
| Each `want` pattern found in the text or skills but not the title | +1 each, at most +3 | the matched text |
| Seniority is in `levels` | +1 | the level |
| Seniority is stated and not in `levels` | −2 | `level: <level>` |
| Any `avoid` pattern in the title | −3 | `avoid: <matched text>` |

- [ ] **Step 1: Write the failing tests**

```python
PROFILE = {"profile": {"want": ["single[- ]cell", "scrna", "machine learning", r"c\+\+"], "avoid": ["sales", "wet[- ]lab"],
                       "levels": ["mid", "senior", "staff_principal"]}}


def fit_of(title, text="", seniority="", skills=(), strict=False):
    j = jw.Job("c", "ashby", "1", title, ["Remote"], None, "u", text); j.seniority, j.skills = seniority, list(skills)
    return jw.fit(j, jw.load_profile(PROFILE), strict)


def test_fit_score_and_reasons():
    assert fit_of("Senior Single-Cell Machine Learning Scientist", seniority="senior", strict=True) == \
        (8, ["title match", "single-cell", "machine learning", "senior"])
    assert fit_of("Data Scientist", text="You will use scRNA data and C++.", skills=["machine learning"]) == \
        (3, ["scrna", "machine learning", "c++"])                                 # in the order of `want`, lower-cased
    assert fit_of("Data Scientist", seniority="intern") == (-2, ["level: intern"])
    assert fit_of("Sales Engineer, Single Cell") == (-1, ["single cell", "avoid: sales"])
    assert fit_of("Data Scientist") == (0, [])
    assert jw.load_profile({}) is None
    with pytest.raises(ValueError, match=r"\[profile\] want.*c\+\+\("):
        jw.load_profile({"profile": {"want": ["c++("]}})
```

Add a `run`-level test: three strict-title roles at `"Remote, Europe"` whose titles score differently; with the profile in the config the report lists them highest first and each has a line `  - fit: <n> (<reasons>)`; without the `[profile]` block the order is by company and no `fit:` line appears.

- [ ] **Step 2: Run to see them fail**

Run: `.venv/bin/python -m pytest -q -k fit`
Expected: FAIL with `AttributeError: module 'jobwatch' has no attribute 'fit'`.

- [ ] **Step 3: Implement**

Patterns are compiled case-insensitively; reasons are the matched text in lower case, in the order of the `want` list. `run` scores every reported role after the model reading (strict list: `strict=True`; broader matches and student roles: `strict=False`). `_verdict_groups` sorts each group by score descending, then the existing key; the `country-remote` group keeps "where" as its first key. The fit line comes right after the title line. The cap on broader matches (`broad_max`) is applied after sorting by score, so the cap keeps the best ones.

`companies.toml`:

```toml
# What you are looking for. Used only to order roles inside each group (best fit first) and to explain why.
# `want` and `avoid` are regular expressions matched case-insensitively; `levels` are the seniority levels you
# would take: intern, junior, mid, senior, staff_principal, manager.
[profile]
want = ["single[- ]cell", "scrna", "computational biolog", "bioinformatic", "machine learning", "foundation model"]
avoid = ["sales", "account executive", "wet[- ]lab"]
levels = ["mid", "senior", "staff_principal"]
```

Martin edits these values; say so in the hand-back.

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/python -m pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add jobwatch.py tests/test_jobwatch.py companies.toml README.md
git commit -m "Order roles inside each group by fit to a profile, with the reasons shown"
```
