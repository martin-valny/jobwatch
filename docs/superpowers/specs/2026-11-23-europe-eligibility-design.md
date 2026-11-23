# Sorting roles by "can someone in Czechia take this?"

Date: 2026-11-23. Status: awaiting approval.

## Why

jobwatch sorts roles into "Remote, with a Europe signal" and "Remote, region unclear". Both groups mislead.
The current rules answer "is a European place mentioned?"; the question that matters is "can someone living in
Czechia take this role?". The sorting is also the one thing a published digest would offer that other boards
do not, so it has to be trustworthy.

Measured on 3,911 live roles from 140 boards (all roles, before the title filter; a few large boards dominate):

- 376 of 464 "Europe remote" roles name only specific countries or cities; 254 name exactly one
  ("Remote, Germany").
- 291 of 458 "region unclear" roles state a region, just not a European one ("Remote - India").
- 82 of 464 "Europe remote" roles also carry a US place or US-only wording, which loses to any European mention.
- 17 have "remote" attached to a non-European entry ("Finland" plus "Remote (US)").

## Goals

- The top group contains only roles that are remote and open to Czechia: Europe-wide, EMEA, worldwide, or
  Czechia named.
- "Region unclear" contains only roles that give no region at all.
- Every verdict shows the evidence it rests on.
- Runs without an API key exactly as it does without one today, using the rules alone.

## Not goals

- No change to which companies are checked, to title matching, or to the language check.
- No digest or publishing work; that is a separate project.
- No required new dependencies. Rules-only runs stay standard-library only. The model reading uses the official
  `anthropic` package, imported only when a key is set, and installed by the GitHub workflow. (Changed after
  approval, Claude's call: the official client handles retries and errors that hand-written HTTPS would have to
  reimplement.)

## Must not happen

- A role open to Czechia silently disappearing. When the rules and the model disagree, or the model is unsure,
  the role is shown with a "verify" note, not dropped.
- An API failure or a missing key breaking the daily run.
- Cost growing with the number of boards. The model reads only new, title-matched roles, once each.

## Approaches considered

1. **Better rules only.** Free, fixes most of the measured errors. Cannot read sentences such as "we hire
   through an employer of record in most EU countries" or "within two hours of CET".
2. **An AI model reads every role.** Most accurate, but thousands of roles per run; slow and costly.
3. **Rules first, then a model on the survivors.** Rules remove the clear cases for free; a small model reads
   the few new roles that pass the title filter and the rules. Chosen by Martin on 2026-11-23, because the
   accuracy of the top group is the point and the cost stays at a few crowns a day.

A third idea, remembering per company whether it has ever hired Europe-wide, is left for later.

## Design

### Part 1: rules (`classify` in `jobwatch.py`)

- Read each location entry on its own, so "Remote (US)" binds remote to the US and "Finland" stays an office.
- Work out a **scope** for where the remote work may be done:
  - `europe-wide`: Europe, EU, EMEA, CET wording, worldwide, anywhere, or Czechia or a Czech city named
  - `europe-multi`: three or more European countries listed, none of them Czechia
  - `europe-single`: one or two European countries, none of them Czechia
  - `us`: US, Canada, North America, or US-only wording in the description
  - `elsewhere`: any other named country or city
  - `none`: no region stated
- US-only wording in the description outranks a European mention.
- A list of offices with a remote flag but no "remote" entry is not treated as remote unless the description
  says so.
- Verdicts become:

  | Verdict | Meaning | Shown by default |
  |---|---|---|
  | `europe-remote` | remote, scope `europe-wide` | yes |
  | `europe-partial` | remote, scope `europe-multi` | yes, marked "verify: listed countries only" |
  | `remote-unclear` | remote, scope `none` | yes |
  | `country-remote` | remote, scope `europe-single` | no |
  | `us-remote` | remote, scope `us` | no |
  | `elsewhere-remote` | remote, scope `elsewhere` | no |
  | `europe-onsite`, `flag-only`, `other` | unchanged | no |

- The `[students]` section keeps its own `region_ok` setting, which already does a simpler version of this; it
  is moved onto the new scope so both sections agree. (Claude's call.)

### Part 2: model reading

- Applies to roles that are new this run, match a title list, and have a verdict of `europe-remote`,
  `europe-partial`, `remote-unclear` or `country-remote`. `country-remote` is included so the model can rescue
  roles the rules were too strict about. (Claude's call.)
- Skipped for roles with no description (SmartRecruiters), which keep their rule verdict.
- The model receives title, company, locations and the description (cut to a fixed length) and returns a fixed
  set of fields: is it remote; where may the person live; is Czechia eligible (yes, no, unclear); how they
  employ abroad if stated (local entity, employer of record, contractor); and the one sentence it relied on.
- The final verdict is the model's answer when it says yes or no with a quoted sentence. If it says unclear, or
  disagrees with a confident rule verdict, the role is shown with both readings and a "verify" note.
- The quoted sentence is checked to appear in the posting; if it does not, the model's answer is discarded and
  the rule verdict stands.
- Results are saved per role in `.jobwatch/state.json`, so each role is read once.
- Model: Claude Haiku 5.5 (`claude-haiku-5-5`), called through the official `anthropic` package. Key read from
  `ANTHROPIC_API_KEY`; in GitHub Actions it comes from a repository secret. (Claude's call.)
- A cap on model calls per run (default 200) guards against a surprise bill on a first `run --all`. Roles over
  the cap keep their rule verdict and are read on the next run.
- No key, a failed call, or an unreadable answer: the rule verdict stands and the report's notes say how many
  roles were not read.

### Report

Each role's "why" line shows the scope, the rule evidence and, when present, the model's quoted sentence. The
two default groups keep their headings; `europe-partial` gets its own heading between them.

## Left to the builder

- Exact wording lists for each scope, and the country and city tables.
- The prompt and the description length limit.
- How the saved model answers are laid out in the state file.
- Tests: the existing verdict tests are updated; each measured failure type above gets a test using a real
  example; model reading is tested with a fake caller, offline, like the existing fetch tests.
- README and `companies.toml` comments updated to the new verdicts.

## To confirm with Martin

- The repo is public, so saved model answers (verdicts and quoted sentences from public postings) are public
  too. No private data is involved.
- An Anthropic API key has to be created and added as the `ANTHROPIC_API_KEY` secret; this is the only cost.
