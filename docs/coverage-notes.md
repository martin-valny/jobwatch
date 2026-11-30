# Coverage notes

## Throttling, measured 2026-11-23

A throwaway script read the discovered boards of each system from `.jobwatch/discovered.json` (a copy), with
jobwatch's usual User-Agent:

1. a burst at 16 parallel requests until the first HTTP 429;
2. one request 1, 5, 15, 30 and 60 minutes after that 429, stopping at the first that succeeded;
3. once recovered, one request, then a one-second pause, for 10 minutes.

| System | Boards | Requests before the first 429 | Recovered after | One request a second for 10 minutes |
|---|---|---|---|---|
| Workable | 4,170 | 836 (in 16 s) | between 5 and 15 minutes | held: 474 requests, no 429 |
| Recruitee | 953 | 64 (in 3 s) | under 1 minute | held: 496 requests, no 429 |

The burst size varies from day to day: an earlier count on the same day was about 400 for Workable and 95 for
Recruitee. What held both times is the steady rate: neither system objected to one request about every 1.25
seconds (the pause came after each request, so 474 and 496 requests in 600 seconds).

So both systems are read on their own paced thread, and a run reads as many boards as fit in about 50 minutes:

| System | `interval` (seconds between requests) | `per_run` (discovered boards per run) | Full rotation |
|---|---|---|---|
| Workable | 2.5 (was 1.25; see below) | 1,200 (was 2,400) | about 5 runs |
| Recruitee | 1.25 | 1,100 | every run |
| Personio, Personio .com | 1.0 (added; see below) | no limit | every run |
| Greenhouse | none | 600 | about 3 runs |
| Greenhouse EU | none | 250 | about 2 runs |

These are the defaults in `jobwatch.py` (`DISCOVERY_INTERVAL`, `DISCOVERY_BUDGET`) and can be changed under
`[discovery.budget]` and `[discovery.interval]` in `companies.toml`. Ashby and Personio answered 200 of 200 at 16
parallel and stay unlimited. If a 429 comes anyway, the run stops asking that system and its remaining boards wait
for the next run.

Greenhouse also answered 200 of 200 at first, but in three full live runs on 2026-11-23 and 24 it answered 429
after about 1,270 to 1,760 boards (named, learned and discovered together). EU-hosted boards use the same API and
were read last, so none of the 483 was reached. Greenhouse and Greenhouse EU therefore have budgets too (600 and
250, no pacing); with about 270 named and learned Greenhouse boards that keeps a run near 1,120 requests.

A run with nothing throttled takes 50 to 55 minutes, almost all of it the Workable lane (now 1,200 boards at 2.5 s).

## Throttling from GitHub's runners, 2026-11-30

The first run on GitHub Actions with these settings took 26 minutes and was throttled much sooner than the runs on
a home connection: Workable answered 429 after 64 of its 2,400 boards (about 80 seconds at 1.25 s), Personio after
873 of 1,440, and Personio .com at its first request. Greenhouse, Recruitee and the rest read their whole budget.
At 64 boards a run, a full Workable rotation would take about 84 runs.

Runner addresses are shared and seem to be treated more strictly, so a slower pace may not be enough. As a trial,
Workable is now read at 2.5 s (1,200 boards, about 50 minutes) and Personio on its own paced lanes at 1.0 s. If
Workable still stops within the first few hundred boards, pacing is not the cause, and its discovered boards are
better read from a home connection now and then.

## Workday sites checked for companies_pharma.toml, 2026-11-23

Each was checked with one real search (`searchText: "bioinformatics"`). Answered, and added: Roche, AstraZeneca,
GSK, Novartis, Sanofi, Pfizer, Johnson & Johnson, Bristol Myers Squibb, Amgen, Gilead, Regeneron, Illumina, Thermo
Fisher, Genmab (Genmab answered with no matches for that word).

Did not answer at the addresses tried (HTTP 422, or 401 for one AbbVie address); the right site name may differ:

| Company | Tried |
|---|---|
| Bayer | `bayer.wd3…/bayer/Global_External` |
| Merck KGaA | `merckgroup.wd3…/merckgroup/MerckGroup`, `emdgroup.wd3…/emdgroup/EMDGroup` |
| Boehringer Ingelheim | `boehringer.wd3…/boehringer/BI_Careers`, `…/External` |
| Eli Lilly | `lilly.wd5…/lilly/LLY` |
| AbbVie | `abbvie.wd1…/abbvie/abbvie`, `abbvie.wd5…/abbvie/AbbVie` (401) |
| BioNTech | `biontech.wd3…/biontech/BioNTech`, `…/Careers` |
| UCB | `ucb.wd3…/ucb/UCB_Careers`, `…/ucb` |

Adding `website = "…"` for one of these lets the run find its careers site if the website links to it.

Checked again on 2026-11-24 through each company's own careers page: none of the seven runs a public Workday site,
so no other site name will help. Merck KGaA, Eli Lilly and UCB use Phenom (`careers.<company>.com/global/en`);
Bayer and BioNTech use SAP SuccessFactors; AbbVie has its own jobs pages; Boehringer Ingelheim's careers page
returns a 1 KB placeholder to a script. Covering them needs a Phenom or SuccessFactors reader. A Phenom reader was added the same day: the search page
and each role's page carry their data as JSON (`phApp.ddo`), and one search per keyword found 29 roles at Lilly,
31 at Merck KGaA and 29 at UCB, with full descriptions on the role pages. Some Phenom sites drop the keyword on
the second page of results (Merck KGaA: 13 hits, then 915), so later pages are read only while the total holds.
Bayer and BioNTech (SuccessFactors), AbbVie and Boehringer Ingelheim remain uncovered.

## Careers pages with no known job system, 2026-11-24

`unresolved` put 67 named companies under "careers page has no known job system". Their pages (homepage, up to
three careers links, `/careers`, `/jobs`) were searched for 40 job-system fingerprints: 48 mention none (most
load their listings with JavaScript or list roles as plain text), 11 only give an email address, 3 only link to
LinkedIn, and one each mention Oracle, Dover, Gem, Notion or a Greenhouse embed. No system is common enough to
be worth a new reader.
