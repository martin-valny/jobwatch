# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

A framework, at the owner's request (2026-12-02). Which one is open until the design is settled; the site is static,
built by the daily GitHub Actions run from the roles that run finds, and served from the public repo by GitHub Pages.

## Users

- **Primary: other job seekers** in computational biology, bioinformatics and AI-for-bio who want remote work. When
  needs conflict, the site serves them first: someone arriving cold must understand what the list is and how to read
  it.
- **The owner**, checking daily for new roles, sorting by how remote a role is, opening one for a short summary and the
  link to apply.
- **Recruiters and hiring managers**, who see the site as evidence of the owner's engineering and judgement.

## Product Purpose

jobwatch reads thousands of public job boards every day (Ashby, Greenhouse, Lever, Workable, Recruitee, Personio,
SmartRecruiters, Teamtailor, Workday, Phenom), keeps roles whose titles match computational biology and related fields,
and sorts each by where it can be done from: worldwide, Europe-wide, one or two countries, US or Canada only, or
unclear. The website shows every role found, new ones first, so a visitor can filter by remoteness and go straight to
the company's own posting. Success: a visitor finds, within a minute, the roles they can actually apply to from where
they live.

## Positioning

Job aggregators collect roles; jobwatch judges them. Each role carries the sentence from the posting (or its
application form) that decided where it can be done from, and that judgement is measured against 78 hand-labelled
roles (`eval/`). A role marked "Remote" that is really US-only is placed as US-only, with the evidence.

## Operating Context

- Data is refreshed once a day by GitHub Actions; the site is a snapshot, not live.
- A role links out to the company's own posting; the site never hosts applications.
- Roles disappear from the site when they disappear from their board.

## Capabilities and Constraints

- Each role: title, company (board name, sometimes only a slug), places, remoteness group, the deciding sentence, posting
  date when the board gives one, job system, link.
- A two-line summary exists only when the model reading runs (needs `ANTHROPIC_API_KEY`, not set as of 2026-12-02);
  without it the site shows the start of the posting.
- The owner's personal fit score is not shown publicly.
- Typical volume: 70 to 150 matching roles, plus about 100 looser "broader matches", which are off by default.
- Repo is public; nothing personal or secret is published.

## Evidence on Hand

- `eval/roles.json` and `eval/README.md`: 78 labelled roles and measured accuracy (rules alone: 8 of 12 open roles in
  the top group, none closed; rules plus model: 12 of 12).
- Daily run reports (counts of boards read, throttling). No testimonials, users or press exist; do not invent any.

## Product Principles

1. Show the evidence: every placement can be checked against the posting's own words.
2. Where you can work from comes first; everything else is secondary.
3. Honest about limits: unclear stays unclear, and the site says when data is a day old.
4. Fast for a daily visit: new roles first, filters remembered, one click to the posting.
