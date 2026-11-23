# jobwatch

Polls the public job-board APIs of Ashby, Greenhouse (US and EU), Lever, SmartRecruiters, Workable, Recruitee and Personio (free, no keys), keeps roles whose titles match your keywords, and sorts them by how likely they are to be open to remote work from Europe. New roles since the last run land in a Markdown report, and on GitHub as an issue (which emails you).

## Where the companies come from

There's no "search all companies" endpoint on any of these systems; each company has its own board. jobwatch builds its list from five sources, and the last two keep it growing on their own:

1. **Named companies** in `companies.toml`: about 90 hand-picked AI-bio, single-cell, genomics and bioinformatics companies, each with its website. Always checked; any problem with them is listed in the report.
2. **Y Combinator companies** in `companies_yc.toml`: about 220 active YC biotech, drug discovery, genomics and diagnostics companies with websites, from the open [yc-oss](https://github.com/yc-oss/api) copy of YC's directory. `python jobwatch.py import-yc` regenerates it (the workflow does this monthly); companies already in `companies.toml` are skipped. Add more lists the same way under `[sources] company_files`.
3. **Investor portfolio boards** (`[[vc_board]]` in `companies.toml`): job boards that venture firms run for all their portfolio companies. jobwatch searches each one for your keywords (`[vc_boards] keywords`), so the board does the filtering. Only boards built on Getro work (the footer says "Powered by Getro"); Consider-based ones (a16z, Sequoia, Greylock and others) currently reject automated requests.
4. **Learned companies**: whenever a relevant role turns up on an investor board or a discovered board, jobwatch notes which job board it came from and checks that company directly on every later run. `python jobwatch.py learned` prints them as `companies.toml` entries if you want to keep them permanently.
5. **Discovered boards**: `python jobwatch.py discover` searches the two newest Common Crawl web archives for every captured job-board address and saves them to `.jobwatch/discovered.json` (thousands, mostly general tech; the title filter keeps only relevant roles). Vanished boards are pruned, but never during an apparent network outage. SmartRecruiters isn't discovered this way because it answers for any name.

To find a named or YC company's job board, jobwatch reads its website (homepage, then up to three careers pages, then `/careers` and `/jobs`) and picks out links to a job board; only if there are none does it guess from the name. Results are cached, and a cached board that later disappears is detected again. The same role found through several sources is reported once.

Coverage is broad but not complete: companies on Workday or their own careers pages aren't reachable, and Common Crawl doesn't capture every board.

## Run locally

```bash
python jobwatch.py discover             # once: find boards (can take 15-60 min)
python jobwatch.py run --all            # first run: everything matching now
python jobwatch.py run                  # later runs: only new roles
python jobwatch.py probe "Owkin" "Cradle"   # find a company's ATS + slug
python jobwatch.py import-yc            # refresh companies_yc.toml
python jobwatch.py learned              # learned companies, as companies.toml entries
python -m pytest                        # offline tests
```

The first `run` is slower: it finds boards for ~310 companies (cached afterwards, eight at a time) and checks every discovered board. To skip discovered boards, set `enabled = false` under `[discovery]`.

Python 3.11+, no dependencies (pytest only for tests).

## Run daily for free on GitHub

1. Push this folder to a **private** GitHub repo.
2. Actions tab → enable workflows → run "jobwatch" once by hand.
3. It then runs once a day at 04:17 UTC: refreshes discovered boards and the YC list if they're over 30 days old, searches the investor boards, checks every board, opens an issue when new roles appear, and commits `.jobwatch/` so it remembers what you've seen. The first run includes discovery, so expect it to take up to an hour or two.

GitHub may pause scheduled workflows in repos without activity for a long stretch; the daily state commit normally keeps it alive, and the Actions tab lets you re-enable it.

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

Easiest is to add `website = "https://..."` and let the first run find the board; with only a name it has to guess. Either way it's reported under "Board detection" with sample titles: check they're really that company, then pin `ats` and `slug`. Careers pages that load jobs purely with JavaScript may not contain the link, in which case it falls back to guessing. Workday, iCIMS, Taleo, Teamtailor and custom careers pages aren't covered.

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

Remote roles are sorted by where the work may be done, read from each location entry and the description:

- **Remote, with a Europe signal**: Europe-wide, EU, EMEA, worldwide or anywhere, or Czechia named.
- **Remote, several European countries listed**: three or more countries, Czechia not among them. Worth checking.
- **Remote, region unclear**: remote with nothing about region. Worth one email asking whether they can hire in Czechia.

Hidden by default (add the name to `verdicts` to see them):

- `country-remote`: limited to one or two other European countries, such as "Remote, Germany".
- `us-remote`: US or Canada, or wording like "authorized to work in the United States", which outranks any European place.
- `elsewhere-remote`: another named region, such as "Remote - India".
- `europe-onsite`: a European office, not flagged remote.
- `flag-only`: only Ashby's remote flag says remote and the location is an office.

A "Remote" entry is tied to the place named in the same entry: "Finland; Remote (US)" is remote in the US. A bare
"Remote" next to a European office leaves the region unclear. Each role lists the matched phrases and the scope
under "why", so you can see what drove the call. It's keyword matching, so expect the occasional misread.


## Application-form location choices

Some companies say where a role may be done only on the application form, in a question such as "Preferred
Location" with choices like "US Remote" and "EU Remote". For matching roles the rules could not place in Europe,
jobwatch looks at the form once (saved in `.jobwatch/state.json`) and counts the choices that mention remote work
or a wide region as extra location entries; the "why" line then says `application form offers "EU Remote"`.

Covered: Ashby (through the endpoint its careers pages use, which is not a documented API and may change) and
Greenhouse (official). Yes/no questions, address fields and questions about relocation or work permits are
ignored. A failed lookup changes nothing. `enabled = false` under `[forms]` turns it off.

## Model reading

Keyword rules can't read "we hire through an employer of record in most EU countries". So each new role that
passes the title filter and is remote in Europe, in one or two European countries, or with no region stated is
read once by a small Claude model (`claude-haiku-5-5`), which answers whether someone living in Czechia could
take it and quotes the sentence it relied on.

- The answer and its quote appear on the role's "why" line (`model: yes, ...`).
- A quote that is not in the posting discards the answer; the rules decide.
- "yes" moves a role into **Remote, with a Europe signal**; "no" moves an unclear or several-countries role to
  the hidden `not-open` group. A role the rules put in the top group is never hidden: if the model disagrees or
  can't tell, the role gets a `verify:` line instead.
- Answers are saved in `.jobwatch/state.json`, so a role is read once. At most `max_reads` calls are made per run,
  failed ones included; after three failures in a row the run stops asking, and after three failed attempts a
  role is left to the rules. The report says how many roles were not read and how many the model hid.
- Postings without a description (SmartRecruiters) are not read.

To turn it on, create an Anthropic API key and add it as the repository secret `ANTHROPIC_API_KEY` (Settings →
Secrets and variables → Actions). Locally: `pip install anthropic` and set `ANTHROPIC_API_KEY`. Without a key, or
with `enabled = false` under `[model]`, jobwatch sorts by rules alone and needs nothing installed.
