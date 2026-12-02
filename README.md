# jobwatch

Polls the public job-board APIs of Ashby, Greenhouse (US and EU), Lever, SmartRecruiters, Workable, Recruitee, Personio and Teamtailor, and the career-site search of Workday and Phenom (free, no keys), keeps roles whose titles match your keywords, and sorts them by how likely they are to be open to remote work from Europe. New roles since the last run land in a Markdown report, and on GitHub as an issue (which emails you).

## Where the companies come from

There's no "search all companies" endpoint on any of these systems; each company has its own board. jobwatch builds its list from six sources, and the last two keep it growing on their own:

1. **Named companies** in `companies.toml`: about 90 hand-picked AI-bio, single-cell, genomics and bioinformatics companies, each with its website. Always checked; any problem with them is listed in the report.
2. **Large pharma and life-science companies** in `companies_pharma.toml`: Roche, Novartis, AstraZeneca, GSK, Pfizer and nine more whose careers sites run on Workday, and Eli Lilly, Merck KGaA and UCB, whose sites run on Phenom. Neither system has a list of all roles, only a search, so each site is searched for `[workday] keywords` (default: the investor-board keywords), and the page of each new role whose title matches is read for its description and full location list (at most `max_details` per run, for both systems together). Phenom sites are only read when pinned; they are not detected from a company's website.
3. **Y Combinator companies** in `companies_yc.toml`: about 220 active YC biotech, drug discovery, genomics and diagnostics companies with websites, from the open [yc-oss](https://github.com/yc-oss/api) copy of YC's directory. `python jobwatch.py import-yc` regenerates it (the workflow does this monthly); companies already in `companies.toml` are skipped. Add more lists the same way under `[sources] company_files`.
4. **Investor portfolio boards** (`[[vc_board]]` in `companies.toml`): job boards that venture firms run for all their portfolio companies. jobwatch searches each one for your keywords (`[vc_boards] keywords`), so the board does the filtering. Only boards built on Getro work (the footer says "Powered by Getro"); Consider-based ones (a16z, Sequoia, Greylock and others) currently reject automated requests.
5. **Learned companies**: whenever a relevant role turns up on an investor board or a discovered board, jobwatch notes which job board it came from and checks that company directly on every later run. `python jobwatch.py learned` prints them as `companies.toml` entries if you want to keep them permanently.
6. **Discovered boards**: `python jobwatch.py discover` searches the two newest Common Crawl web archives for every captured job-board address and saves them to `.jobwatch/discovered.json` (thousands, mostly general tech; the title filter keeps only relevant roles). Vanished boards are pruned, but never during an apparent network outage. SmartRecruiters isn't discovered this way because it answers for any name.

   Workable and Recruitee stop answering (HTTP 429) after a few hundred quick requests, and Greenhouse after about a thousand (sooner from GitHub's runners, where Personio throttles too), so discovered boards on a system that throttles get a budget per run (`[discovery.budget]`, boards per run, and `[discovery.interval]`, seconds between requests) and are read on a rotation: boards that have had a matching role first, then boards never read, then the ones read longest ago. The first 429 from a system ends its requests for that run; its remaining boards are simply due next time and are not counted as failures. Named and learned companies are always asked first. The report says how many discovered boards of each such system were read.

To find a named or YC company's job board, jobwatch reads its website (homepage, then up to three careers pages, then `/careers` and `/jobs`) and picks out links to a job board; only if there are none does it guess from the name. Results are cached, and a cached board that later disappears is detected again. Guessing sends dozens of requests per company, so a run looks for at most 25 boards (`[settings] max_detect`), new companies first; companies with no board found are looked for again after a week. The same role found through several sources is reported once.

`python jobwatch.py unresolved` explains, for each named company with no board on record, why: no website in the config, a website that did not answer, no careers page found, a careers page on a system jobwatch can't read (iCIMS, BambooHR, Jobvite and others, named), or a careers page with no job system it recognises.

Coverage is broad but not complete: companies on their own careers pages (or iCIMS, Taleo and similar) aren't reachable, and Common Crawl doesn't capture every board.

## Run locally

```bash
python jobwatch.py discover             # once: find boards (can take 15-60 min)
python jobwatch.py run --all            # first run: everything matching now
python jobwatch.py run                  # later runs: only new roles
python jobwatch.py probe "Owkin" "Cradle"   # find a company's ATS + slug
python jobwatch.py import-yc            # refresh companies_yc.toml
python jobwatch.py learned              # learned companies, as companies.toml entries
python jobwatch.py check-model          # confirm the model key works (one call)
python jobwatch.py unresolved           # why each named company has no job board on record
python -m pytest                        # offline tests
```

The first `run` is slower: it finds boards for ~310 companies (cached afterwards, eight at a time) and checks every discovered board. To skip discovered boards, set `enabled = false` under `[discovery]`.

Python 3.11+, no dependencies (pytest only for tests).

## Run daily for free on GitHub

1. Push this folder to a **private** GitHub repo.
2. Actions tab → enable workflows → run "jobwatch" once by hand.
3. It then runs once a day at 04:17 UTC: refreshes discovered boards and the YC list if they're over 30 days old, searches the investor boards, checks every board, opens an issue when new roles appear, and commits `.jobwatch/` so it remembers what you've seen. The first run includes discovery, so expect it to take up to an hour or two.

GitHub may pause scheduled workflows in repos without activity for a long stretch; the daily state commit normally keeps it alive, and the Actions tab lets you re-enable it.

## Digest

Each run can write two short versions of the report next to the full one:

```bash
python jobwatch.py run --out report.md --digest digest.md --public-digest public.md
```

- `digest.md` is the GitHub issue body: one or two lines per role, grouped like the report, with no "why" lines
  (the evidence stays in `report.md`, attached to the workflow run). It stays under GitHub's limit for an issue:
  past 60,000 characters it stops between roles and says how many were left out. "New" counts the roles that open
  the issue. A board found by discovery is shown under the company name the board gives (Greenhouse, Workable and
  Recruitee give one; for Ashby it is looked up once per board and kept in the state file; boards found on
  the other systems keep their slug), and a role posted with the same title, places and full description on two boards is listed
  once.
- `public.md` is the same format with nothing personal in it: only the groups in `[public_digest] groups`, no fit
  scores, no summaries (they are the model's words, not the posting's), no student or broader sections, and a
  plain `⚠ check` instead of any internal note. It is only written,
  never posted; publishing it is a separate decision. Without a `[public_digest]` block it is not written.
- `--json jobs.json` writes every role found, for the website: the strict and broader title matches and the
  student roles, before your own filters, so US-only roles are there too. Each role is placed without your
  `[home]` (a role naming only Czechia is "specific countries"), carries the words its placement rests on, and
  has the date jobwatch first saw it (kept in the state file for 60 days after the role disappears). With
  `--json-previous` (the list published the day before), roles on boards not read this run (rotation,
  throttling, a network error) stay listed for up to 14 days after they were last seen. Fit scores,
  profile matches and internal notes are left out.

```markdown
# jobwatch, 2026-11-24
3 new roles, 9 in all.

## Remote, with a Europe signal
- **[Computational Biologist](https://…)** · Proxima · anywhere · senior · EUR 90–110k · fit 8 ⚠ check
  Builds single-cell analysis pipelines for a drug discovery team.
- **[ML Scientist](https://…)** · Cradle · Europe

## Remote, limited to one or two other countries
- **[Data Scientist](https://…)** · Bluefish · Germany
```

## Website

`site/` is a small React + TypeScript app (Vite) that shows every role in `jobs.json`, US-only ones included,
for anyone looking for remote work in the field. A map legend filters roles by where they can be done from
(worldwide, Europe-wide, specific countries, US & Canada, elsewhere, unclear); a role opens in place with a
summary, the words in the posting its placement rests on, and the link to apply. Placement there never depends
on your `[home]`. Visitors' filters and their last visit stay in their own browser.

The daily workflow builds the site after the run and deploys it to GitHub Pages with that day's `jobs.json`; a
failed build or deploy does not affect the run. `.github/workflows/site.yml` redeploys when only `site/`
changes, reusing the roles already published. One-time setup: repo **Settings → Pages → Source: GitHub
Actions**.

```bash
cd site
npm install
npm run dev          # http://localhost:5173, with synthetic sample roles (public/jobs.sample.json)
npx vitest --run     # the site's tests
```

To see real roles locally, copy a `jobs.json` written by `python jobwatch.py run --json jobs.json` into
`site/public/`.

## Adding companies

Edit `companies.toml`. The slug is in the careers URL:

| `ats` | Careers URL looks like |
|---|---|
| `ashby` | `jobs.ashbyhq.com/<slug>` |
| `greenhouse` | `job-boards.greenhouse.io/<slug>` |
| `greenhouse_eu` | `job-boards.eu.greenhouse.io/<slug>` |
| `lever` / `lever_eu` | `jobs.lever.co/<slug>` / `jobs.eu.lever.co/<slug>` |
| `smartrecruiters` | `jobs.smartrecruiters.com/<slug>` or `careers.smartrecruiters.com/<slug>` |
| `workable` | `apply.workable.com/<slug>` |
| `recruitee` | `<slug>.recruitee.com` |
| `personio` / `personio_com` | `<slug>.jobs.personio.de` / `<slug>.jobs.personio.com` |
| `teamtailor` | `<slug>.teamtailor.com`, or a company's own careers domain (`careers.example.com`) as the slug when it serves `/jobs.json` |
| `workday` | `<host>/<site>`, e.g. `roche.wd3.myworkdayjobs.com/roche-ext`: the slug is `<host>/<tenant>/<site>`, where the tenant is the host's first label (`roche.wd3.myworkdayjobs.com/roche/roche-ext`) |
| `phenom` | `<host>/<locale>/search-results`, e.g. `careers.lilly.com/us/en/search-results`: the slug is `<host>/<locale>` (`careers.lilly.com/us/en`) |

Easiest is to add `website = "https://..."` and let the first run find the board; with only a name it has to guess. Either way it's reported under "Board detection" with sample titles: check they're really that company, then pin `ats` and `slug`. Careers pages that load jobs purely with JavaScript may not contain the link, in which case it falls back to guessing. iCIMS, Taleo and custom careers pages aren't covered. Teamtailor sites are found only through the company website, never guessed from the name, since every Teamtailor name answers.

Quirks handled: SmartRecruiters' list API has no descriptions (location and remote flag only) and answers even for unknown companies, so the auto-detect never trusts an empty SmartRecruiters board; Workable's widget repeats multi-location jobs, which are merged; Personio serves XML.

## Strict and broader matches

`include_titles` is the strict list (bio-qualified titles). `broad_titles` is a looser list: a role whose title matches it but not the strict list goes into a separate **Broader matches** section of the report, below the strict results. It uses the same remote/Europe sorting and `exclude_titles`, never teaches jobwatch new companies, and shows at most `broad_max` new roles per run (newest first; the rest appear in later runs). Empty `broad_titles` turns the section off. Broader matches count towards the "new roles" total that opens the GitHub issue.

`languages = ["en", "es"]` under `[filters]` applies the same language check to both lists: postings written in any language other than the allowed ones (English, Spanish and Czech in `[filters]`; English and Spanish only in `[students]`) (about 20 languages recognised by their common words, plus anything in a non-Latin script), or requiring one ("fluent German required"; some 45 language names are checked), are dropped; "a plus" and "nice to have" are fine. It is a keyword check, so it can misjudge a few postings.

## Student, internship and junior roles

The `[students]` block in `companies.toml` adds a section for internships, working-student, trainee, thesis, junior, entry-level and graduate roles that fit a profile you describe (here: biology background, lab experience, MSc in economic data analysis). A role needs:

- a student- or junior-type title (`titles`, minus `exclude` such as senior/lead);
- a profile topic in the title (`topics`) or a bio connection (`bio_hints`);
- remote work that is open across Europe: the location or the description must name Europe, the EU, EMEA, Czechia or anywhere, so "Remote, Germany" or a list of other countries is dropped. On-site roles count only when the location matches `local` (Prague). `exclude_text` drops postings tied to Germany whatever the location says;
- a posting in an accepted language (`languages = ["en", "es"]`): roles written in another language, or that require one ("fluent German required"), are dropped; "German is a plus" is fine. It is a keyword check, so it can misjudge a few postings.

These roles appear only in this section, are capped at `max` new ones per run (newest first), and count towards the "new roles" total. `enabled = false` turns the section off.

## How roles are sorted

Remote roles are sorted by where the work may be done, read from each location entry, the description, the
application form and (with a key) the model reading. Every group is reported, in this order:

1. **Remote, with a Europe signal**: Europe-wide, EU, EMEA, worldwide or anywhere, or Czechia named.
2. **Remote, region unclear**: remote with nothing about region. Worth one email asking whether they can hire in Czechia.
3. **Remote, several European countries listed**: three or more countries, Czechia not among them.
4. **Remote, limited to one or two other countries**: such as "Remote, Germany"; sorted by country.
5. **Remote, US or Canada**: including wording like "authorized to work in the United States".
6. **Remote, outside Europe and the US**: such as "Remote - India".
7. **Listed as remote, but the posting requires an office**: placed here by the model reading.

Each role has a "why" line with the matched phrases and, where it helps, a "where" line naming the places and a
"verify" line when something should be checked by hand.

Only new roles in the groups listed under `notify` in `companies.toml` (the first three by default) open an issue.
New roles in the other groups are in the report as well, and stay "new" until the next issue goes out, so they
are not lost on a day without one. `verdicts` chooses which groups are reported at all; `europe-onsite` (a
European office, not flagged remote) and `flag-only` (only Ashby's remote flag says remote and the location is an
office) are left out unless you add them.

The home country is a setting: `[home]` in `companies.toml` names it (`country`) and the words that mean "here"
(`places`: the country and its main cities, matched as whole words). It defaults to Czechia, with Prague, Brno
and Ostrava. A role open in the home country goes to the first group, the third group's label names it, and the
model reading is told which places count as home. A home country that is also in the European country table
(Germany, say) counts as home, not as one more foreign country. Country adjectives that are also languages
("Czech", "German") are best left out of `places`, so "fluent Czech required" is not read as a place.

A "Remote" entry is tied to the place named in the same entry: "Finland; Remote (US)" is remote in the US. A bare
"Remote" next to a European office leaves the region unclear. The rules are keyword matching, so expect the
occasional misread; the model reading is there to catch those.

## Best fit first

Inside each group, roles are ordered by how well they fit `[profile]` in `companies.toml`, best first, and each
role gets a `fit:` line with its score and the reasons. The score is plain arithmetic, so it can be checked by hand:

| Signal | Points |
|---|---|
| Title matched the strict title list (`include_titles`) | +3 |
| Each `want` pattern in the title | +2 each, at most +4 |
| Each `want` pattern only in the description or the skills the model listed | +1 each, at most +3 |
| Seniority (from the model reading) is one of `levels` | +1 |
| Seniority is stated and not one of `levels` | −2 |
| An `avoid` pattern in the title | −3 |

Equal scores fall back to company, then title, so the order is the same from run to run. `want` and `avoid` are
regular expressions, like the title lists; a pattern that doesn't compile, or that would match almost anything
(`c++` matches any "c" in Python; write `c\\+\\+`), stops the run at the start, naming it. Student roles are
scored without the level term, since junior levels are what that section is for.
Without a `[profile]` block, roles are listed by company and no `fit:` line is shown. The profile only orders
roles; it never hides one. For broader matches, the per-run cap keeps bio-connected roles first, then the best fit.

When the model has read a role, the report also shows its level and pay range as the posting gives them (`role:`)
and a one-sentence summary of the work (`summary:`, cut at 200 characters).

## Application-form location choices

Some companies say where a role may be done only on the application form, in a question such as "Preferred
Location" with choices like "US Remote" and "EU Remote". For matching roles the rules could not place in Europe,
jobwatch looks at the form once (saved in `.jobwatch/state.json`) and counts the choices that mention remote work
or a wide region as extra location entries; the "why" line then says `application form offers "EU Remote"`.

Covered: Ashby (through the endpoint its careers pages use, which is not a documented API and may change) and
Greenhouse (official). Yes/no questions, address fields and questions about relocation or work permits are
ignored. A failed lookup changes nothing. `enabled = false` under `[forms]` turns it off.

## Model reading

Keyword rules can't read "we hire through an employer of record in most EU countries". So each new remote role
that passes the title filter is read once by a small Claude model (`claude-haiku-5-5`). It says what kind of place
limit the posting has (Europe-wide, worldwide, a list of countries, US/Canada, another region, office only, or
not stated), names the places, says whether that is stated or only implied, and quotes the sentence it relied on.
jobwatch then places the role by those places, using the same place tables as the rules.

- The reading and its quote appear on the role's "why" line (`model: ...`), and the place on its "where" line.
- A quote that is not in the posting discards the reading; the rules decide.
- A role the rules put in the top group is never moved down by the model. If the model disagrees, the role gets a
  `verify:` line. A role the model moves into the top group on an inference also gets one.
- Answers are saved in `.jobwatch/state.json`, so a role is read once. An answer (and a form lookup) is dropped
  60 days after its role was last seen, so the file does not grow without limit.
- At most `max_reads` calls are made per run, failed ones included; after three failures in a row the run stops
  asking, and after three failed attempts a role is left to the rules. The report says how many roles were not read.
- Postings without a description (SmartRecruiters) are not read.

On a test of 78 real roles with hand-checked answers, rules plus model found all 12 roles open to Czechia. The
model's answer changes between readings on a few ambiguous postings, so treat a `verify:` line as a prompt to
open the posting. The labelled roles and the script that scores against them are in [`eval/`](eval/README.md).

To turn it on, create an Anthropic API key and add it as the repository secret `ANTHROPIC_API_KEY` (Settings →
Secrets and variables → Actions). Locally: `pip install anthropic` and set `ANTHROPIC_API_KEY`. Without a key, or
with `enabled = false` under `[model]`, jobwatch sorts by rules alone and needs nothing installed.

After adding a key, `python jobwatch.py check-model` sends one sample posting and prints the reading, or the exact
error if the key or the client does not work.
