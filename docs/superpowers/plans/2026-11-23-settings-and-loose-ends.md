# Settings and Loose Ends Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the home country a setting, give Martin a ten-second check that the model key works, and stop the state file growing without limit.

**Architecture:** A small `Home` value read from `companies.toml` replaces the hard-coded Czech pattern in the rules, the labels and the prompt. A `check-model` command sends one built-in posting through the real client and prints the reading or the exact error. Saved readings and form lookups carry the date they were last used and are dropped after 60 days unused.

**Tech Stack:** Python standard library; `anthropic` only for `check-model`; pytest.

**Spec:** `docs/superpowers/plans/2026-11-23-roadmap.md` (plan 2).

## Global Constraints

- With no `[home]` block, behaviour is identical to today (Czechia; Prague, Brno, Ostrava).
- The prompt's wording changes only where the home country is named. After the change, run `python eval/run_eval.py model --runs 2` (plan 1) and record the result in the commit message; open roles in the top group must be at least 11 of 12 in both runs. Without a key, say so in the hand-back and leave the eval to Martin.
- Branch: `settings`.

## Review Focus

1. `[home]` with a country whose name is a substring of another place ("Niger" in "Nigeria", "Oman" in "Romania"): home patterns are matched with word boundaries.
2. A home country that is also in the European country table (e.g. Germany): "Remote, Germany" must land in the top group and must not also count as a foreign country.
3. `check-model` with a wrong key, with no key, and without the package: three different, readable messages; exit status 1, 2, 2.
4. A state file whose readings have no `last` date (written by the current version): their `date` is used instead, so nothing recent is pruned and nothing crashes.
5. A role that disappears from its board for a week and returns: its reading is still there (60-day window).

---

### Task 1: Home country as a setting

**Files:**
- Modify: `jobwatch.py` (the `CZECH` pattern and every use of it, `VERDICTS` labels, `READ_PROMPT`, `READ_SCHEMA`, `reading_scope`, `run`), `companies.toml`, `README.md`
- Test: `tests/test_jobwatch.py`

**Interfaces:**
- Produces:
  - `@dataclass class Home: country: str = "Czechia"; places: tuple[str, ...] = ("czech", "prague", "praha", "brno", "ostrava")` with a property `pattern -> re.Pattern` (each place wrapped in `\b...` at its start, case-insensitive on lower-cased input).
  - Module-level `HOME = Home()` and `set_home(cfg: dict) -> Home`, which reads `[home] country` and `places`, assigns `HOME`, and returns it. `run` calls it first.
  - `read_prompt() -> str`: the prompt with the home country and places filled in; `ask_model` uses it.
  - The schema value `"czechia_named"` becomes `"home_named"`.
  - Region tag `"cz"` in `entry_regions` becomes `"home"`.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.fixture(autouse=True)
def _default_home():
    jw.set_home({})
    yield
    jw.set_home({})


def test_home_defaults_to_czechia_and_can_be_changed():
    assert jw.HOME.country == "Czechia"
    assert scope_of(["Remote - Prague"]) == ("europe-wide", "europe-remote")
    jw.set_home({"home": {"country": "Portugal", "places": ["portugal", "lisbon", "porto"]}})
    assert scope_of(["Remote - Lisbon"]) == ("europe-wide", "europe-remote")
    assert scope_of(["Remote - Prague"]) == ("none", "remote-unclear")           # Prague is no longer special
    assert scope_of(["Remote, Portugal", "Remote, Spain"]) == ("europe-wide", "europe-remote")
    assert "Portugal" in jw.VERDICTS_FOR(jw.HOME)["europe-partial"]
    assert "Portugal" in jw.read_prompt() and "Lisbon" in jw.read_prompt() and "Czech" not in jw.read_prompt()


def test_home_places_match_whole_words():
    jw.set_home({"home": {"country": "Niger", "places": ["niger"]}})
    assert scope_of(["Remote - Nigeria"]) == ("elsewhere", "elsewhere-remote")


def test_home_named_reading_needs_a_home_place():
    assert jw.apply_reading(read_job(), reading("home_named", ["Vietnam"])).verdict == "elsewhere-remote"
    assert jw.apply_reading(read_job(), reading("home_named", ["Czech Republic"])).verdict == "europe-remote"
```

Update the existing tests that use `"czechia_named"` to `"home_named"`.

- [ ] **Step 2: Run to see them fail**

Run: `.venv/bin/python -m pytest -q -k home`
Expected: FAIL with `AttributeError: module 'jobwatch' has no attribute 'set_home'`.

- [ ] **Step 3: Implement**

Replace `CZECH` with `HOME.pattern` at each use. A place that is the home country is removed from the foreign-country set in `entry_regions` (so a home of Germany does not also count "germany"). `VERDICTS_FOR(home: Home) -> dict[str, str]` returns the labels with the home country in the `europe-partial` label ("…(verify: {country} not named)"); `_verdict_groups` uses it; `VERDICTS` stays as the Czechia default for existing callers. `read_prompt()` formats the `home_named` line of `READ_PROMPT` with the country and the places, title-cased, and nothing else in the prompt changes.

`companies.toml`:

```toml
# Where you live. Roles that name this country, or are open Europe-wide or worldwide, go to the top group.
# `places` are lower-case words that mean "here": the country and its main cities.
[home]
country = "Czechia"
places = ["czech", "prague", "praha", "brno", "ostrava"]
```

README: one paragraph under "How roles are sorted".

- [ ] **Step 4: Run the tests, then the eval**

Run: `.venv/bin/python -m pytest -q` (expected: all pass), then `python eval/run_eval.py rules` (expected: same numbers as before the change), then the model-mode run from Global Constraints.

- [ ] **Step 5: Commit**

```bash
git add jobwatch.py tests/test_jobwatch.py companies.toml README.md
git commit -m "Home country is a setting; the prompt and labels follow it"
```

---

### Task 2: `check-model`

**Files:**
- Modify: `jobwatch.py` (`ask_model`, `main`), `README.md`
- Test: `tests/test_jobwatch.py`

**Interfaces:**
- Produces: `ask_model(job, client, strict: bool = False)`: with `strict=True` it raises instead of returning `None` (`RuntimeError("the model stopped early: <stop_reason>")` for a non-`end_turn` stop). `check_model(client=None, out=print) -> int`. CLI: `python jobwatch.py check-model`.

- [ ] **Step 1: Write the failing tests**

```python
def test_check_model_reports_success_and_each_failure(monkeypatch):
    lines = []
    assert jw.check_model(FakeClient(answer=YES), out=lines.append) == 0
    assert any("Europe" in l for l in lines) and any("claude-haiku-5-5" in l for l in lines)
    lines.clear()
    assert jw.check_model(FakeClient(error=RuntimeError("401 invalid x-api-key")), out=lines.append) == 1
    assert "401 invalid x-api-key" in " ".join(lines)
    lines.clear()
    monkeypatch.setattr(jw, "make_client", lambda: None)
    assert jw.check_model(out=lines.append) == 2 and "ANTHROPIC_API_KEY" in " ".join(lines)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test"); lines.clear()
    assert jw.check_model(out=lines.append) == 2 and "pip install anthropic" in " ".join(lines)


def test_ask_model_strict_raises_what_went_wrong():
    with pytest.raises(RuntimeError, match="max_tokens"):
        jw.ask_model(read_job(), FakeClient(answer=YES, stop="max_tokens"), strict=True)
```

- [ ] **Step 2: Run to see them fail**

Run: `.venv/bin/python -m pytest -q -k "check_model or strict"`
Expected: FAIL with `AttributeError: module 'jobwatch' has no attribute 'check_model'`.

- [ ] **Step 3: Implement**

`check_model` reads one built-in posting (title "Bioinformatics Scientist", company "Example Bio", locations `["Remote"]`, text "We are remote-first. You can work from any EU country through our employer of record.") with `strict=True`, then prints the model name, the reading's kind, places and quote, the group it would land in, and "The key works." On an exception it prints the exception text and returns 1. README: one line under "Model reading" telling the reader to run it after adding a key.

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/python -m pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add jobwatch.py tests/test_jobwatch.py README.md
git commit -m "check-model: one command to confirm the key and the model reading work"
```

---

### Task 3: Prune saved readings and form lookups

**Files:**
- Modify: `jobwatch.py` (`Reader.__call__`, `look_at_form` in `run`, a new `prune_state`), `.github/workflows/jobwatch.yml`
- Test: `tests/test_jobwatch.py`

**Interfaces:**
- Produces: every entry in `state["readings"]` and `state["forms"]` gets `"last": <ISO date>` each run it is used; `prune_state(state: dict, today: date, days: int = 60) -> int` removes entries whose `last` (or, failing that, `date`) is older than `days` and returns how many; `run` calls it before saving.

- [ ] **Step 1: Write the failing test**

```python
def test_unused_readings_and_forms_are_dropped_after_60_days():
    state = {"readings": {"a": {"date": "2026-01-01", "last": "2026-09-01"}, "b": {"date": "2026-01-01", "last": "2026-11-20"},
                          "c": {"date": "2026-11-01"}, "d": {"failed": 3, "date": "2026-08-01"}},
             "forms": {"a": {"choices": [], "date": "2026-08-01"}, "b": {"choices": ["EU Remote"], "date": "2026-08-01", "last": "2026-11-22"}}}
    assert jw.prune_state(state, date(2026, 11, 23)) == 3
    assert sorted(state["readings"]) == ["b", "c"] and sorted(state["forms"]) == ["b"]
    reader = jw.Reader({"readings": {"ashby:Acme:1": {**YES, "date": "2026-01-01"}}}, None, cap=5, today=date(2026, 11, 23))
    reader(read_job(), new=False)
    assert reader.readings["ashby:Acme:1"]["last"] == "2026-11-23"
```

- [ ] **Step 2: Run to see it fail**

Run: `.venv/bin/python -m pytest -q -k unused_readings`
Expected: FAIL with `AttributeError: module 'jobwatch' has no attribute 'prune_state'`.

- [ ] **Step 3: Implement**, then pin the client in the workflow: `pip install "anthropic>=2,<3"`.

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/python -m pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add jobwatch.py tests/test_jobwatch.py .github/workflows/jobwatch.yml
git commit -m "Drop saved readings and form lookups unused for 60 days; pin the model client"
```
