# Europe Eligibility Sorting Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Sort remote roles by whether someone living in Czechia can take them, using stricter location rules plus a model reading of the few new roles that survive.

**Architecture:** `classify` in `jobwatch.py` gains a per-entry location reader that produces a scope, and verdicts are derived from the scope. A new `Reader` asks Claude Haiku 5.5 about new, title-matched roles, checks the quoted evidence against the posting, caches the answer in the state file, and adjusts the verdict. `run` calls the reader between sorting and filtering.

**Tech Stack:** Python 3.11+, standard library; `anthropic` package only for the model reading; pytest.

**Spec:** `docs/superpowers/specs/2026-11-23-europe-eligibility-design.md`

## Global Constraints

- Everything stays in `jobwatch.py` and `tests/test_jobwatch.py`, following the existing single-file layout.
- A run with no `ANTHROPIC_API_KEY`, or without the `anthropic` package installed, must work on rules alone and must not import `anthropic`.
- Tests are offline: no network, no real API calls. Model reading is tested with a fake client.
- A role must never be dropped because of a model failure, an unsure answer, or an unverifiable quote.
- The model reads only roles that are new this run and title-matched, once each; at most `max_reads` per run (default 200).
- Model: `claude-haiku-5-5`, exact string.
- Work on a branch named `europe-eligibility`. Do not push; Martin pushes.
- Setup for running tests: `python3 -m venv .venv && .venv/bin/pip install pytest anthropic`; add `.venv/` to `.gitignore`. Run tests with `.venv/bin/python -m pytest -q`.

## Review Focus

1. Location strings that mix separators: `"Remote, Germany"`, `"Remote - Czechia"`, `"Zurich ; Boston; New York; Remote"`, `"San Francisco, CA"`. Entries split on `;` and `|` only; a comma stays inside one entry.
2. Place names hiding inside other names: `"Indianapolis, Indiana"` is the US, not India; `"Athens, GA"` and `"Georgia, US"` are the US; `"CA"` after a US city is California, not Canada.
3. A quote the model returns with different spacing, case or curly quotes still counts as found; a quote that is not in the posting discards the whole reading.
4. The key is set but the call fails (bad key, rate limit, network down), or `max_reads = 0`: the run finishes with rule verdicts and the report says how many roles were not read.
5. A state file written by the current version (no `readings` key) loads; a role read once is not read again on `run --all`.

---

### Task 1: Scope-based rules

**Files:**
- Modify: `jobwatch.py` (the `Job` dataclass near line 43, the classification block at lines 398-478, `student_roles` at lines 555-592, the two `verdicts` defaults at lines 564 and 1153)
- Modify: `companies.toml` (verdict comments and lists, remove `region_ok`)
- Modify: `README.md` ("How roles are sorted" and the student section's region bullet)
- Test: `tests/test_jobwatch.py`

**Interfaces:**
- Produces:
  - `Job.scope: str = ""`, one of `"europe-wide" | "europe-multi" | "europe-single" | "us" | "elsewhere" | "none"`, set by `classify` for every job.
  - `split_locations(locations: list[str]) -> list[str]`
  - `entry_regions(entry: str) -> set[str]`: members are `"wide"`, `"cz"`, `"us"`, `"elsewhere"`, or a European country name in lower case (`"germany"`).
  - `classify(job: Job) -> Job` keeps its signature; sets `verdict`, `scope`, `reasons`.
  - `VERDICTS` gains `"europe-partial"`, `"country-remote"`, `"elsewhere-remote"`, in this display order: `europe-remote`, `europe-partial`, `remote-unclear`, `country-remote`, `europe-onsite`, `flag-only`, `us-remote`, `elsewhere-remote`, `other`.

- [ ] **Step 1: Create the branch and test setup**

```bash
git checkout -b europe-eligibility
python3 -m venv .venv && .venv/bin/pip install -q pytest anthropic
echo ".venv/" >> .gitignore
.venv/bin/python -m pytest -q
```
Expected: all existing tests pass.

- [ ] **Step 2: Write the failing tests**

Add to `tests/test_jobwatch.py`:

```python
def scope_of(locations, flag=None, text="", weak=False):
    j = jw.classify(jw.Job("c", "ashby", "1", "Data Scientist", locations, flag, "u", text, remote_weak=weak))
    return j.scope, j.verdict


def test_scope_single_country_is_not_europe_remote():
    assert scope_of(["Remote, Germany"]) == ("europe-single", "country-remote")
    assert scope_of(["Germany"], flag=True) == ("europe-single", "country-remote")
    assert scope_of(["Berlin, Germany"], flag=True) == ("europe-single", "country-remote")
    assert scope_of(["Remote, Germany", "Remote, France"]) == ("europe-single", "country-remote")


def test_scope_europe_wide_and_czechia():
    assert scope_of(["Remote, Europe"]) == ("europe-wide", "europe-remote")
    assert scope_of(["Remote - EMEA"]) == ("europe-wide", "europe-remote")
    assert scope_of(["Remote - Czechia"]) == ("europe-wide", "europe-remote")
    assert scope_of(["Remote, Anywhere"]) == ("europe-wide", "europe-remote")
    assert scope_of(["Brno"], flag=True) == ("europe-wide", "europe-remote")
    assert scope_of(["Remote"], text="Work remotely from anywhere in Europe.") == ("europe-wide", "europe-remote")


def test_scope_three_or_more_countries_is_partial():
    assert scope_of(["Remote", "Denmark", "Poland", "United Kingdom", "Netherlands", "France"], flag=True) == \
        ("europe-multi", "europe-partial")
    assert scope_of(["Remote, Hungary; Remote, Poland; Remote, Serbia"]) == ("europe-multi", "europe-partial")


def test_scope_region_stated_elsewhere_is_not_unclear():
    assert scope_of(["Remote - India"]) == ("elsewhere", "elsewhere-remote")
    assert scope_of(["Argentina - Fully Remote"], flag=True) == ("elsewhere", "elsewhere-remote")
    assert scope_of(["Remote", "Charlotte, North Carolina", "Austin, Texas"], flag=True) == ("us", "us-remote")
    assert scope_of(["San Francisco, CA", "New York, NY", "Remote"]) == ("us", "us-remote")
    assert scope_of(["Remote"]) == ("none", "remote-unclear")


def test_scope_us_wording_outranks_a_european_place():
    text = "You must be legally authorized to work in the United States."
    assert scope_of(["US", "CA", "UK"], flag=True, text=text) == ("us", "us-remote")


def test_scope_remote_word_binds_to_its_own_entry():
    assert scope_of(["Finland", "Remote (US)"]) == ("us", "us-remote")
    # with an explicit remote flag every entry counts
    assert scope_of(["Europe", "Israel (remote)"], flag=True) == ("europe-wide", "europe-remote")


def test_scope_bare_remote_next_to_a_european_office_stays_unclear():
    # the Proxima case: remote is offered, the region is not stated
    assert scope_of(["Zurich ; Boston; New York; Remote"]) == ("none", "remote-unclear")


def test_scope_lookalike_place_names():
    assert scope_of(["Remote - Indianapolis, Indiana"]) == ("us", "us-remote")
    assert scope_of(["Remote - Athens, GA"]) == ("us", "us-remote")
    assert scope_of(["Remote - Georgia, US"]) == ("us", "us-remote")
    assert scope_of(["Remote - Toronto, Canada"]) == ("us", "us-remote")
    assert jw.split_locations(["Zurich ; Boston| Remote, Germany"]) == ["Zurich", "Boston", "Remote, Germany"]
```

Update existing tests to the new behaviour:
- `test_verdicts`: `v["a1"].verdict == "remote-unclear"`; drop the `zurich` reasons assertion.
- `test_ashby_remote_flag_alone_is_not_trusted`: with the helper's single European office as base location, the two `workplaceType="Remote"` cases expect `"country-remote"`, and `location="London; Remote"` expects `"remote-unclear"` (a bare "Remote" next to a European office).
- Add to `test_scope_lookalike_place_names`: `assert scope_of(["Remote - London, UK"]) == ("europe-single", "country-remote")`.
- `test_hybrid_location_overrides_remote_wording_in_the_description`: `both` expects `"country-remote"`.
- `EARLY_CAREER` fixture: remove `region_ok`. `test_remote_must_be_open_across_europe_not_limited_to_one_country` must pass unchanged.
- Any `run`-level test that relied on a single-country remote role being reported: change its location to `"Remote, Europe"`.

- [ ] **Step 3: Run the tests to see them fail**

Run: `.venv/bin/python -m pytest -q`
Expected: the new `test_scope_*` tests fail with `AttributeError: 'Job' object has no attribute 'scope'`.

- [ ] **Step 4: Implement**

Add `scope: str = ""` to `Job`. Replace `EUROPE_LOC` and `US_LOC` usage in `classify` with the entry reader below; keep `REMOTE_LOC`, `REMOTE_TXT`, `HYBRID`, `EUROPE_TXT`, `US_ONLY_TXT` and the existing remote/office/weak-flag logic as they are.

Place tables (module level):
- `EUROPE_PLACES: dict[str, str]`: regex fragment to lower-case country name. Cover every country and city in today's `EUROPE_LOC`, with each city mapped to its country (`"london|oxford|england|scotland|united kingdom|\\buk\\b" -> "united kingdom"`), except Czech terms.
- `WIDE = re.compile(r"europe|european|\bemea\b|\beu\b|worldwide|anywhere|global")`
- `CZECH = re.compile(r"czech|prague|praha|brno|ostrava")`
- `US_PLACES`: `\bus\b|\busa\b|u\.s\.|united states|north america|americas|canada`, the Canadian cities Toronto, Vancouver and Montreal, the 50 state names, the major US cities seen in the measurement (San Francisco, New York, Boston, Seattle, Austin, Denver, Charlotte, Chicago, Los Angeles, San Diego, Washington), and a trailing US state code at the end of an entry, written as `, XX` where `XX` is one of the 50 USPS codes (never any two letters: `"London, UK"` must stay the United Kingdom).
- `ELSEWHERE_PLACES`: India, Argentina, Colombia, Brazil, Mexico, Australia, New Zealand, Singapore, Japan, Israel, Philippines, Nigeria, Kenya, Pakistan, China, Korea, Vietnam, Turkey, Egypt, South Africa, United Arab Emirates, plus Sydney, Melbourne, Tel Aviv, Bangalore, Dubai, each with `\b` word boundaries.

`split_locations` splits each string on `;` and `|`, strips, drops empties, keeps order, de-duplicates.

`entry_regions(entry)`, on the lower-cased entry: if `US_PLACES` matches, return `{"us"}` (this is what makes "Athens, GA", "Georgia, US" and "Indiana" the US); otherwise the union of `"wide"` if `WIDE` matches, `"cz"` if `CZECH` matches, each matching `EUROPE_PLACES` country, and `"elsewhere"` if `ELSEWHERE_PLACES` matches.

Scope, computed in `classify` only when the role is remote (existing logic decides that; `flag-only` roles keep verdict `flag-only`):

```python
entries = split_locations(job.locations)
tagged = [(e, bool(REMOTE_LOC.search(e.lower())), entry_regions(e)) for e in entries]
with_region = [r for _, is_remote, r in tagged if is_remote and r]
bare_remote = any(is_remote and not r for _, is_remote, r in tagged)
everything = set().union(*[r for _, _, r in tagged]) if tagged else set()
if job.remote_flag:                      # explicit flag: every entry says where
    regions = everything
elif with_region:                        # "Remote (US)" speaks for itself; "Finland" is an office
    regions = set().union(*with_region)
elif bare_remote:                        # "Remote" next to offices
    europe_office = everything - {"us", "elsewhere"}
    regions = set() if europe_office else everything
else:                                    # remote known from the description only
    regions = everything
if eu_txt:
    regions.add("wide")
countries = regions - {"wide", "cz", "us", "elsewhere"}
if us_txt:                                scope = "us"
elif regions & {"wide", "cz"}:            scope = "europe-wide"
elif len(countries) >= 3:                 scope = "europe-multi"
elif countries:                           scope = "europe-single"
elif "us" in regions:                     scope = "us"
elif "elsewhere" in regions:              scope = "elsewhere"
else:                                     scope = "none"
```

Verdict for remote roles by scope: `europe-wide -> europe-remote`, `europe-multi -> europe-partial`, `europe-single -> country-remote`, `us -> us-remote`, `elsewhere -> elsewhere-remote`, `none -> remote-unclear`. Non-remote roles: `europe-onsite` when any entry has `wide`, `cz` or a European country, else `other`; their `scope` is `"none"`.

Reasons: keep the existing remote reasons; add one line `scope: <scope> (<sorted regions, comma separated>)`, and `description has US-only wording '<hit>'` or `description mentions '<hit>'` as today.

`VERDICTS` labels: `europe-partial`: "Remote, several European countries listed (verify: Czechia not named)"; `country-remote`: "Remote, limited to one or two other countries"; `elsewhere-remote`: "Remote, outside Europe and the US"; `us-remote`: "Remote, US or Canada".

`student_roles`: remove `region_ok` handling; a role that is not `near` must have `j.scope == "europe-wide"`.

Defaults: both `verdicts` fallbacks become `["europe-remote", "europe-partial", "remote-unclear"]` for the main section; the student default stays `["europe-remote", "remote-unclear"]`.

- [ ] **Step 5: Run the tests**

Run: `.venv/bin/python -m pytest -q`
Expected: all pass.

- [ ] **Step 6: Update `companies.toml` and `README.md`**

`companies.toml`: main `verdicts = ["europe-remote", "europe-partial", "remote-unclear"]`; rewrite the verdict comment block to list all nine verdicts with the labels above; delete the `region_ok` line and its comment in `[students]`, replacing it with one comment line: remote student roles must be open Europe-wide or name Czechia.
`README.md`: rewrite "How roles are sorted" to the three shown groups and the hidden ones; fix the student bullet that mentions `region_ok`.

Run: `.venv/bin/python -m pytest -q`
Expected: all pass (some tests load `companies.toml`).

- [ ] **Step 7: Commit**

```bash
git add jobwatch.py tests/test_jobwatch.py companies.toml README.md .gitignore
git commit -m "Sort remote roles by where the work may be done, not by any European mention"
```

---

### Task 2: Model reading of one role

**Files:**
- Modify: `jobwatch.py` (new section after the classification block; `Job` dataclass)
- Modify: `pyproject.toml`
- Test: `tests/test_jobwatch.py`

**Interfaces:**
- Consumes: `Job.scope`, `Job.verdict`, `Job.reasons` from Task 1.
- Produces:
  - `Job.verify: str = ""`: a note shown in the report when a human should check.
  - `Job.reading: dict | None = None`: the model's answer once applied.
  - `READ_VERDICTS = {"europe-remote", "europe-partial", "remote-unclear", "country-remote"}`
  - `MODEL = "claude-haiku-5-5"`, `MAX_POSTING_CHARS = 12000`
  - `make_client() -> object | None`
  - `ask_model(job: Job, client) -> dict | None`: dict keys `remote: bool`, `where: str`, `czechia: "yes" | "no" | "unclear"`, `employment: "local_entity" | "employer_of_record" | "contractor" | "unstated"`, `quote: str`.
  - `quote_found(quote: str, job: Job) -> bool`
  - `apply_reading(job: Job, reading: dict | None) -> Job`
  - New verdict `"not-open"` in `VERDICTS`, label "Read as not open to Czechia", placed before `other`.

- [ ] **Step 1: Write the failing tests**

```python
class FakeMessages:
    def __init__(self, answer=None, stop="end_turn", error=None):
        self.answer, self.stop, self.error, self.calls = answer, stop, error, []

    def create(self, **kw):
        self.calls.append(kw)
        if self.error:
            raise self.error
        block = type("B", (), {"type": "text", "text": json.dumps(self.answer)})()
        return type("R", (), {"stop_reason": self.stop, "content": [block]})()


class FakeClient:
    def __init__(self, **kw):
        self.messages = FakeMessages(**kw)


POSTING = "We are remote-first. You can work from any EU country through our employer of record."
YES = {"remote": True, "where": "any EU country", "czechia": "yes", "employment": "employer_of_record",
       "quote": "You can work from any EU country through our employer of record."}


def read_job(locations=("Remote",), text=POSTING, flag=None):
    return jw.classify(jw.Job("Acme", "ashby", "1", "Bioinformatician", list(locations), flag, "u", text))


def test_ask_model_sends_the_posting_and_returns_the_answer():
    client = FakeClient(answer=YES)
    assert jw.ask_model(read_job(), client) == YES
    call = client.messages.calls[0]
    assert call["model"] == "claude-haiku-5-5"
    assert call["output_config"]["format"]["type"] == "json_schema"
    assert "temperature" not in call and "thinking" not in call
    assert POSTING in call["messages"][0]["content"] and "Bioinformatician" in call["messages"][0]["content"]


def test_ask_model_marks_a_cut_posting_and_survives_failures():
    client = FakeClient(answer=YES)
    jw.ask_model(read_job(text="x" * 20000), client)
    sent = client.messages.calls[0]["messages"][0]["content"]
    assert "x" * 12000 in sent and "x" * 12001 not in sent and "cut at 12,000 characters" in sent
    assert jw.ask_model(read_job(), FakeClient(answer=YES, stop="refusal")) is None
    assert jw.ask_model(read_job(), FakeClient(answer=YES, stop="max_tokens")) is None
    assert jw.ask_model(read_job(), FakeClient(error=RuntimeError("network down"))) is None
    assert jw.ask_model(read_job(text=""), FakeClient(answer=YES)) is None      # nothing to read


def test_quote_must_appear_in_the_posting():
    j = read_job()
    assert jw.quote_found("you can work  from any EU country", j)               # case and spacing
    assert jw.quote_found("We are remote‑first.", j)                         # typographic hyphen
    assert not jw.quote_found("Open to candidates in Czechia.", j)
    assert not jw.quote_found("", j)


def test_apply_reading_table():
    def after(locations, answer, flag=None):
        j = jw.apply_reading(read_job(locations, flag=flag), answer)
        return j.verdict, bool(j.verify)
    no = {**YES, "czechia": "no", "quote": "We are remote-first."}
    unsure = {**YES, "czechia": "unclear", "quote": "We are remote-first."}
    assert after(["Remote"], YES) == ("europe-remote", False)
    assert after(["Remote"], no) == ("not-open", False)
    assert after(["Remote"], unsure) == ("remote-unclear", True)
    assert after(["Remote, Germany"], YES) == ("europe-remote", True)           # rules disagreed: verify
    assert after(["Remote, Germany"], no) == ("country-remote", False)
    assert after(["Remote, Europe"], no) == ("europe-remote", True)             # never dropped on disagreement
    assert after(["Remote", "Spain", "Italy", "Poland"], no, flag=True) == ("not-open", False)
    assert after(["Remote"], {**YES, "remote": False}) == ("not-open", False)
    assert after(["Remote"], {**YES, "quote": "Invented sentence."}) == ("remote-unclear", False)   # discarded
    assert after(["Remote"], None) == ("remote-unclear", False)
    j = jw.apply_reading(read_job(), YES)
    assert j.reading == YES and any("employer of record" in r for r in j.reasons)
```

- [ ] **Step 2: Run to see them fail**

Run: `.venv/bin/python -m pytest -q -k "ask_model or quote_must or apply_reading"`
Expected: FAIL with `AttributeError: module 'jobwatch' has no attribute 'ask_model'`.

- [ ] **Step 3: Implement**

`make_client()`: return `None` when `os.environ.get("ANTHROPIC_API_KEY")` is empty; otherwise `import anthropic` inside the function and return `anthropic.Anthropic()`, or `None` on `ImportError`.

`ask_model`: return `None` when `job.text.strip()` is empty. One call:

```python
client.messages.create(
    model=MODEL,
    max_tokens=1024,
    system=READ_PROMPT,
    output_config={"effort": "low", "format": {"type": "json_schema", "schema": READ_SCHEMA}},
    messages=[{"role": "user", "content": posting}],
)
```

`posting` is `Title`, `Company`, `Locations` (joined with `; `) and `Posting` on labelled lines; the posting text is cut to `MAX_POSTING_CHARS` and, when cut, followed by the line `(posting cut at 12,000 characters)`. Return `None` unless `stop_reason == "end_turn"`; parse the first `text` block with `json.loads`; return `None` on any exception (catch `Exception`: the client is optional and its error classes cannot be imported at module level).

`READ_SCHEMA`: object with the five keys from Interfaces, `czechia` and `employment` as enums, all required, `additionalProperties: False`.

`READ_PROMPT` (exact text):

```text
You read one job posting and decide whether a person who lives in the Czech Republic, is an EU citizen, and
will not relocate could take the job.

Answer "yes" only if the posting states the job can be done remotely from the Czech Republic: it names Czechia,
or says Europe, the EU, EMEA or worldwide without excluding it. Answer "no" if the job needs presence in an
office, or limits where the person may live to places that do not include the Czech Republic (for example a
list of countries, "US only", or a required work permit for another country). Answer "unclear" if the posting
does not say where the person may live. A time-zone requirement alone is not a location limit.

"quote" must be one sentence or phrase copied exactly from the posting that your answer rests on. If nothing in
the posting supports an answer, answer "unclear" and quote the closest sentence about location.
"where" is a few words naming where the person may live, in the posting's own terms.
```

`quote_found`: normalise both sides (lower case; collapse whitespace; map curly quotes to straight ones and the hyphen variants U+2010 to U+2015 to `-`), then test that the normalised quote, at least 8 characters long, is a substring of the normalised `title + locations + text`.

`apply_reading`: if `reading` is `None` or the quote is not found, return the job unchanged. Otherwise set `job.reading`, append a reason `model: <czechia>, <where>, <employment with underscores as spaces>: "<quote>"`, and treat `remote == False` as `"no"`. Then:

| Rule verdict | yes | no | unclear |
|---|---|---|---|
| `europe-remote` | unchanged | unchanged, `verify` set | unchanged, `verify` set |
| `europe-partial` | `europe-remote` | `not-open` | unchanged, `verify` set |
| `remote-unclear` | `europe-remote` | `not-open` | unchanged, `verify` set |
| `country-remote` | `europe-remote`, `verify` set | unchanged | unchanged |

`verify` text: `"rules and model disagree; check the posting"` on disagreement, `"model could not tell; check the posting"` on unclear. Any other rule verdict: unchanged.

`pyproject.toml`: add

```toml
[project.optional-dependencies]
model = ["anthropic>=1"]
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/python -m pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add jobwatch.py tests/test_jobwatch.py pyproject.toml
git commit -m "Add a model reading of one posting, with quoted evidence checked against the text"
```

---

### Task 3: Reading in the run, cache, cap, report and workflow

**Files:**
- Modify: `jobwatch.py` (`load_state` line 602, `_verdict_groups` line 1086, `student_roles`, `run` lines 1253-1320)
- Modify: `companies.toml` (new `[model]` block)
- Modify: `.github/workflows/jobwatch.yml`
- Modify: `README.md` (new section "Model reading")
- Test: `tests/test_jobwatch.py`

**Interfaces:**
- Consumes: `make_client`, `ask_model`, `apply_reading`, `READ_VERDICTS` from Task 2.
- Produces:
  - `state["readings"]: dict[str, dict]`, keyed by `Job.key`; value is the reading plus `"date"` (ISO date).
  - `class Reader` with `__init__(self, state: dict, client, cap: int, today: date)`, `__call__(self, job: Job, new: bool) -> Job`, and counters `read: int`, `unread: int`.
  - `run(..., client=None)`: a new keyword argument; when `None`, `run` calls `make_client()` if `[model] enabled` is true.
  - `student_roles(jobs, cfg, bio_hints, judge=None)`: `judge(job) -> Job` is called right after `classify(j)` when given.
  - Config: `[model] enabled = true`, `max_reads = 200`.

- [ ] **Step 1: Write the failing tests**

Use the existing `run`-level test pattern in this file (a `tmp_path` config, a fake `fetch`). Add:

```python
def test_reader_reads_new_roles_once_and_caches(tmp_path: Path):
    state, client = {"readings": {}}, FakeClient(answer=YES)
    reader = jw.Reader(state, client, cap=5, today=date(2026, 11, 23))
    assert reader(read_job(), new=True).verdict == "europe-remote"
    assert reader(read_job(), new=True).verdict == "europe-remote"              # from the cache
    assert reader(read_job(), new=False).verdict == "europe-remote"             # cached answer applies to old roles
    assert len(client.messages.calls) == 1 and reader.read == 1
    assert state["readings"]["ashby:Acme:1"]["czechia"] == "yes"
    assert state["readings"]["ashby:Acme:1"]["date"] == "2026-11-23"


def test_reader_respects_the_cap_and_skips_what_it_should():
    client = FakeClient(answer=YES)
    reader = jw.Reader({"readings": {}}, client, cap=0, today=date(2026, 11, 23))
    assert reader(read_job(), new=True).verdict == "remote-unclear" and reader.unread == 1
    reader = jw.Reader({"readings": {}}, client, cap=5, today=date(2026, 11, 23))
    reader(read_job(), new=False)                                               # old and never read: left alone
    reader(read_job(["Remote - India"]), new=True)                              # verdict not in READ_VERDICTS
    reader(read_job(text=""), new=True)                                         # no description
    assert client.messages.calls == [] and reader.unread == 0


def test_reader_without_a_client_or_with_a_failing_one_keeps_rule_verdicts():
    reader = jw.Reader({"readings": {}}, None, cap=5, today=date(2026, 11, 23))
    assert reader(read_job(), new=True).verdict == "remote-unclear" and reader.unread == 1
    state = {"readings": {}}
    reader = jw.Reader(state, FakeClient(error=RuntimeError("401")), cap=5, today=date(2026, 11, 23))
    assert reader(read_job(), new=True).verdict == "remote-unclear"
    assert reader.unread == 1 and state["readings"] == {}                       # a failure is not cached


def test_old_state_file_without_readings_loads(tmp_path: Path):
    p = tmp_path / "state.json"
    p.write_text(json.dumps({"seen": {}, "resolved": {}}))
    assert jw.load_state(p)["readings"] == {}
```

Add two `run`-level tests, built like the existing ones:
- `test_run_reads_new_matches_and_reports_the_evidence`: one board with a strict-title role at `"Remote"` whose text is `POSTING`, and one at `"Remote, Germany"` with the same text; `client=FakeClient(answer=YES)`. Assert the report lists both under "Remote, with a Europe signal", contains `model: yes`, contains `verify:` for the Germany role, and contains `Model read 2 roles`. Run again with the same state: assert `client.messages.calls` still has length 2.
- `test_run_without_a_client_reports_rules_only`: same board, `[model] enabled = false`. Assert the `"Remote"` role is under "region unclear", the Germany role is absent, and the report contains no `Model read`.

- [ ] **Step 2: Run to see them fail**

Run: `.venv/bin/python -m pytest -q -k "reader or readings or run_reads or run_without"`
Expected: FAIL with `AttributeError: module 'jobwatch' has no attribute 'Reader'`.

- [ ] **Step 3: Implement**

`load_state`: `s.setdefault("readings", {})`.

`Reader.__call__(job, new)`: if `job.verdict` not in `READ_VERDICTS`, return the job. If `job.key` is cached, apply the cached reading (without `date`) and return. If not `new` or the text is empty, return. If there is no client or `self.read >= self.cap`, count `unread` and return. Otherwise call `ask_model`; on `None` count `unread`; on an answer count `read`, store it with `date`, and apply it. A reading whose quote is not found is still cached, so it is not asked again.

`run`:
- Read `[model]` from the config: `enabled` (default true), `max_reads` (default 200). Build the client from the `client` argument, else `make_client()` when enabled, else `None`. Build one `Reader`.
- Order of work for strict matches and broader matches: classify, drop roles that fail the language check, call the reader with `new=is_new(j)`, then filter by `wanted`. Roles failing the language check must never reach the reader. Strict matches go through the reader first, then student roles, then broader matches, so the cap favours the strict list.
- Pass `judge=lambda j: reader(j, new=is_new(j))` to `student_roles`; it is called after the language and `exclude_text` checks, right after `classify(j)`.
- `is_new` and `url_key` move above the student and strict blocks, since the reader needs them.
- Append to `discovery_line` when the reader was used: `Model read {read} roles.` and, when `unread`, ` {unread} were not read (no key, a failed call, or the per-run limit); they keep their rule-based sorting.`
- Save state after reading, as today.

`_verdict_groups`: after the `why` line, when `j.verify`, add `  - verify: {j.verify}`.

`companies.toml`:

```toml
# Model reading: a small Claude model reads each new, title-matched role once and says whether someone living
# in Czechia could take it, quoting the sentence it relied on. Needs ANTHROPIC_API_KEY; without it the rules
# above decide alone. max_reads limits the calls per run; roles over the limit keep their rule-based sorting.
[model]
enabled = true
max_reads = 200
```

`.github/workflows/jobwatch.yml`: add a step before "Run jobwatch", `run: pip install anthropic`, with `continue-on-error: true`; add to the "Run jobwatch" step:

```yaml
        env:
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
```

`README.md`: a "Model reading" section: what it does, that it needs the `ANTHROPIC_API_KEY` repository secret (Settings, Secrets and variables, Actions) or the environment variable locally plus `pip install anthropic`, that readings are saved in `.jobwatch/state.json`, the `not-open` verdict, the `verify` line, and how to turn it off.

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/python -m pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add jobwatch.py tests/test_jobwatch.py companies.toml README.md .github/workflows/jobwatch.yml
git commit -m "Read new matching roles with the model during a run, cache the answers, show the evidence"
```

---

### Task 4: Live check

**Files:** none changed unless the check finds a fault.

- [ ] **Step 1: Rules only, on live boards**

```bash
cp -r .jobwatch /tmp/jobwatch-state-check
env -u ANTHROPIC_API_KEY .venv/bin/python jobwatch.py run --all --state /tmp/jobwatch-state-check/state.json --out /tmp/jobwatch-rules.md
```
(Use the CLI's actual state option name; `python jobwatch.py run -h` lists it.)
Expected: the run completes. In `/tmp/jobwatch-rules.md`, every role under "Remote, with a Europe signal" has a `scope: europe-wide` reason; no role under "region unclear" names a country or city in its locations. Read 20 roles from each shown group and list any that are wrong.

- [ ] **Step 2: With the model, if a key is available**

```bash
.venv/bin/python jobwatch.py run --all --state /tmp/jobwatch-state-check/state.json --out /tmp/jobwatch-model.md
```
Expected: the report says `Model read N roles` with N at most 200; every `model:` reason carries a quote; open five postings and confirm the quote is on the page and the answer is right. If no key is available, say so in the hand-back and leave this step for Martin.

- [ ] **Step 3: Report**

Hand back: test count, the two reports' group sizes before and after, any wrong roles found in Step 1 or 2 with their locations, and whether Step 2 ran. Fix rule faults found here in Task 1's tables with a test for each, then commit.
