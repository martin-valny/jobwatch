# jobwatch website: design

Date: 2026-12-02. Status: draft for approval. Product context: `PRODUCT.md`. Visual direction chosen through the
impeccable plugin's direction rounds; the chosen first-viewport sketch is `docs/superpowers/specs/2026-12-02-website-sketch.html`.

## Intent

jobwatch already finds every remote role in computational biology and nearby fields across about 9,900 job boards each
day, and judges where each can be done from. Today almost all of that is hidden: a GitHub issue opens only for the few
roles the owner (living in Czechia) can take, and the full report is a 30-day workflow attachment. The website shows
**everything the pipeline found**, US-only roles included, to three readers:

- **Other job seekers** (served first when needs conflict): arrive cold, must understand within seconds what the list
  is and find the roles they can apply to from where they live.
- **The owner**, daily: new roles first, filter by remoteness, open a role for a short summary and the Apply link.
- **Recruiters**: the site is evidence of engineering and judgement; it shows its workings instead of claiming them.

Success: a visitor finds, within a minute, the roles they can apply to from where they live, and can check why each was
placed where it is.

## Goals

1. One page listing every current matching role, refreshed by the daily GitHub Actions run, served by GitHub Pages.
2. Filter by where the role can be done from; new roles first; search by title and company.
3. Opening a role shows a short summary, the evidence for its placement, the posting date and an Apply link to the
   company's own posting.
4. A short "How it works" page: sources, how placement works, and the measured accuracy from `eval/README.md`.

## Non-goals (v1)

- Accounts, saved roles, applied/hidden tracking, email alerts (the GitHub issue stays the owner's alert).
- The owner's personal fit score or profile; nothing personal is published.
- Hosting applications; every role links out.
- Historical archive of closed roles, charts of trends.

## Anti-goals (would make it a failure even if it works)

- Looking like every other job board, or like an AI-generated "editorial" page (cream paper, serif display, mono
  labels): rejected in the direction rounds.
- A placement the visitor cannot check: every group a role is in must come with visible evidence.
- Groups that only make sense for someone in Czechia. The site is home-neutral (see Data).
- A blank page until JavaScript loads on a slow phone with no feedback, or a page that breaks when one field is missing.

## Constraints

- Repo is public and a portfolio piece: clean code, clear README section, no secrets.
- No model API key today: model summaries and model quotes may be absent; the site must read well without them.
- GitHub Pages, static. The daily workflow (`.github/workflows/jobwatch.yml`) already runs about 30 to 50 minutes and
  commits state; the site build must add little time and must not fail the run if it fails.
- Owner cannot push from their Mac; work ships as a git bundle merged in a codespace.
- Tests stay offline. Python tests for the export; the site's logic gets its own unit tests.

## Approaches considered

| | Approach | Trade-off |
|---|---|---|
| A | Astro: list pre-rendered to HTML at build time, filters as a small JS island | Fastest, works without JS, crawlable; adds Node and a lesser-known framework |
| **B (chosen)** | **React + Vite single-page app reading `jobs.json`** | **Most familiar stack to a reader of the repo; renders in the browser, so needs a loading state and is less crawlable** |
| C | SvelteKit static | As fast as A; smaller community |

The owner chose B. Consequence: the page shell (header, title, legend frame) must render immediately from the bundle,
with a skeleton list while `jobs.json` loads.

## Decided: page and behaviour

Visual direction "Atlas legend" (school atlases and map legends): clean, light ground, dark navy ink, one sea-blue
highlight, small locator maps. Layout: one list with filters on top (owner's pick, "layout A").

First viewport, top to bottom (as in the chosen sketch):

1. **Header bar** (dark navy): `jobwatch`, nav **Roles** · **How it works** · **GitHub** (repo link), and on the right
   "Updated <date, time UTC> · <n> job boards read".
2. **Title** "Remote roles in computational biology" and one line saying what the list is.
3. **Legend = filter.** One entry per group, each a small world map with that group's area shaded, the group name and
   its count. Clicking toggles the group. Default on: Worldwide and Europe-wide. Choices remembered in the browser.
4. **Search** (titles and companies) and a **New / All** switch.
5. **The list**: role, company, where (swatch plus words, e.g. "Europe-wide", "Germany, Netherlands", "US or Canada"),
   posted date. New roles first, then newest posted. New roles carry a "NEW" mark.
6. **Opening a role** expands it in place: its own small map (shading the named countries where known), the summary,
   the evidence line, the job system, and **Apply on <company> ↗**.

Below the list: a "Show broader matches (looser title filter)" switch, off by default, and a footer with the data date
and a link to the source code.

"New" means new since the visitor's last visit (remembered in the browser); on a first visit, first seen by jobwatch
in the last 7 days.

The "How it works" page: where roles come from (job systems, discovery, rotation), how placement works (location text,
description, application form, model reading when available), and the accuracy table from `eval/README.md`.

### States

- Loading: shell plus skeleton rows. Load failure: a plain message and a link to the repo.
- Empty selection: say which filters hide everything and offer to turn on all groups.
- Stale data (snapshot older than 48 hours): a notice under the header with the snapshot date.
- No summary: show the first ~280 characters of the posting text; no text at all: show nothing, never "undefined".
- Phone: legend becomes a horizontally scrollable row of compact entries (map above name); the table becomes stacked
  rows (title, company, where · date).

## Decided: data

Each daily run writes `jobs.json` next to `report.md` (new `--json` option on `run`), one object per role:

- `key`, `title`, `company` (shown name), `url`, `system` (Ashby, Greenhouse, ...), `posted` (when known),
  `first_seen` (date jobwatch first saw it, from the state file), `locations` (as the posting lists them),
- `groups`: one or more of `worldwide`, `europe`, `countries`, `us`, `elsewhere`, `unclear` (see below),
- `student`: true for student, intern and trainee roles,
- `countries`: names when the group is `countries` or the posting names them (drives map shading),
- `evidence`: the model's quote when a model reading exists, otherwise the location line(s) the rules relied on, as
  plain text ("Listed as: Remote, Europe"),
- `summary`: the model summary when present, else empty (the site falls back to the posting text excerpt),
- `excerpt`: first ~400 characters of the posting text, whitespace collapsed,
- `broad`: true for the broader matches,
- top level: `generated` (UTC timestamp), `boards_read`, and the counts per group.

**Home-neutral groups.** The current verdicts depend on the owner's `[home]` (a role naming only Czechia counts as
Europe-wide for them). The export must compute `groups` without the home setting, so a role naming only Czechia is
`countries: ["Czechia"]`. Worldwide is split from Europe-wide: location or text saying worldwide, anywhere or global
(or a model reading of `worldwide`) is `worldwide`; Europe/EMEA/EU wording is `europe`. Roles the rules or model place
as not remote (office required, office only) are left out.

Not exported: fit score, profile matches, internal notes, state keys of other kinds.

Settled after the builder check (designer's calls, listed for the owner to confirm):

- **Which roles.** Every role that passes the title filter, the broader matches (`broad: true`), and the student,
  intern and trainee roles (`student: true`, shown with a "Student / intern" tag). The export takes roles before the
  owner's `[students]` and `[filter]` selection, which stay as they are for the issue and the report.
- **Groups are a list.** `groups` (not `group`) holds every group a role belongs to: "Remote, US or Europe" is
  `["us", "europe"]`. A role shows when any of its groups is switched on, and counts in each of its groups. A worldwide
  role is only `["worldwide"]`; Worldwide is on by default.
- **Named countries are European only in v1.** The rules know European countries and cities by name; other places stay
  `us` or `elsewhere` with the posting's location text as the "where" words, and their maps shade the whole region.
  The legend entry is "Specific countries" (European ones), not "One country".
- **Export-side rules only.** The worldwide/Europe split and the home-neutral grouping live in new export code and
  read the classifier's regions; the shared place tables and the model prompt are not changed, so the eval's
  model-run rule is not triggered. Tests use roles from `eval/roles.json` and hand-written cases.
- **First seen.** A new `state["first_seen"]` map (role key → date) records when the export first saw each role, for
  every exported role, and is pruned when a role has been gone 60 days. On the first run every current role gets that
  day's date. The state file is already public and committed daily.
- **Accuracy on "How it works".** The `eval/README.md` table is shown as measured, with its own question stated
  plainly: whether a role open to someone living in Czechia reaches the top group. No claim is made about the six site
  groups until they are measured.
- **Site-only redeploys.** A second small workflow runs on pushes that change `site/` (and on demand): it downloads
  the live `jobs.json` from the Pages site, rebuilds and redeploys, without running jobwatch.

## Decided: build and hosting

- `site/`: React + Vite + TypeScript app. `jobs.json` is fetched at runtime from the same Pages site.
- The workflow, after the run step: `npm ci && npm run build` in `site/`, copies `jobs.json` into the build output and
  deploys with GitHub's Pages actions. `jobs.json` is not committed to the repo. A failed site build or deploy is
  reported but does not fail the jobwatch run or block the state commit.
- One-time manual step for the owner: repo Settings → Pages → Source: GitHub Actions.
- World map from Natural Earth (public domain), 110m scale.

## Left to the builder

- Component structure, state management, routing (two pages; hash or path routing that works on Pages).
- How the map is drawn (pre-generated SVG paths or a small geo library at runtime), within a modest bundle.
- Exact type, spacing and colour tokens within the chosen sketch; font self-hosted or Google Fonts.
- Test tooling for the site (e.g. Vitest) and what it covers beyond filtering, grouping and "new".
- Exact rule for the Worldwide/Europe split, with tests on the labelled roles in `eval/roles.json`.
