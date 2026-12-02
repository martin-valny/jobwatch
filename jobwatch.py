#!/usr/bin/env python3
"""
jobwatch: poll public ATS job boards (Ashby, Greenhouse, Lever, SmartRecruiters,
Workable, Recruitee, Personio) for roles whose titles match your keywords and
that look open to remote work from Europe.

Stdlib only, Python 3.11+.

  python jobwatch.py run                       # report matches new since last run
  python jobwatch.py run --all                 # report every current match
  python jobwatch.py probe "Owkin" "Cradle"    # detect which ATS + slug a company uses
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import threading
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

UA = "Mozilla/5.0 (compatible; jobwatch/0.2; personal job-search script)"
TIMEOUT = 20
REPROBE_AFTER_DAYS = 7
DETECT_PER_RUN = 25  # companies whose board is looked for in one run; [settings] max_detect overrides it

MAX_PAGES = 10  # SmartRecruiters pages of 100


# --------------------------------------------------------------------------- model

@dataclass
class Job:
    company: str
    ats: str
    id: str
    title: str
    locations: list[str]
    remote_flag: bool | None  # what the ATS itself says (None = not stated)
    url: str
    text: str = ""
    posted: str = ""
    verdict: str = ""
    reasons: list[str] = field(default_factory=list)
    bio: list[str] = field(default_factory=list)  # soft bio connection found (broader matches only)
    profile: list[str] = field(default_factory=list)  # profile topics found in the title (student roles only)
    scope: str = ""  # where the remote work may be done (see classify)
    slug: str = ""  # the board the role came from
    form: list[str] = field(default_factory=list)  # location choices on the application form (see fetch_form)
    verify: str = ""  # a note for the report when a person should check the posting
    where: str = ""  # where the remote work may be done, in words, for the report
    reading: dict | None = None  # the model's answer, once applied (see apply_reading)
    remote_weak: bool = False  # only a flag that is known to over-report (Ashby's isRemote) says remote
    seniority: str = ""  # from the model reading: intern, junior, mid, senior, staff_principal, manager
    salary: str = ""  # the pay range as the posting writes it (model reading)
    summary: str = ""  # one sentence on what the person will do (model reading)
    skills: list[str] = field(default_factory=list)  # tools and methods the posting asks for (model reading)
    fit: int | None = None  # how well the role fits [profile] (see fit); None when there is no profile
    fit_why: list[str] = field(default_factory=list)
    display: str = ""  # the company name the board gives, for a board known only by its slug (see board_name)
    regions: list[str] = field(default_factory=list)  # the regions the scope rests on (see classify)

    @property
    def shown(self) -> str:
        """The company name for people to read; `company` stays as saved state knows it."""
        return self.display or self.company

    @property
    def key(self) -> str:
        return f"{self.ats}:{self.company}:{self.id}"


# --------------------------------------------------------------------------- fetching

ENDPOINTS = {
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{slug}",
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true",
    # EU-hosted Greenhouse boards (job-boards.eu.greenhouse.io) are served by the same API; there is no EU API host.
    "greenhouse_eu": "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{slug}?mode=json",
    "lever_eu": "https://api.eu.lever.co/v0/postings/{slug}?mode=json",
    "smartrecruiters": "https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=100&offset={offset}",
    "workable": "https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true",
    "recruitee": "https://{slug}.recruitee.com/api/offers/",
    "personio": "https://{slug}.jobs.personio.de/xml?language=en",
    "personio_com": "https://{slug}.jobs.personio.com/xml?language=en",
    "teamtailor": "https://{slug}.teamtailor.com/jobs.json",  # a slug with a dot is a host of its own: see board_url
}
XML_ATS = {"personio", "personio_com"}
# Never guessed from a company's name: any Teamtailor name answers, and a Greenhouse EU board is already found by
# guessing Greenhouse (same API). Both are still found through a company's website.
NOT_GUESSED = {"teamtailor", "greenhouse_eu"}
# These answer 200 with an empty list even for slugs that don't exist, so an
# empty board there proves nothing during probing.
EMPTY_IS_MEANINGLESS = {"smartrecruiters"}

COUNTRY = {
    "at": "Austria", "be": "Belgium", "bg": "Bulgaria", "ch": "Switzerland", "cy": "Cyprus",
    "cz": "Czechia", "de": "Germany", "dk": "Denmark", "ee": "Estonia", "es": "Spain",
    "fi": "Finland", "fr": "France", "gb": "United Kingdom", "uk": "United Kingdom",
    "gr": "Greece", "hr": "Croatia", "hu": "Hungary", "ie": "Ireland", "is": "Iceland",
    "it": "Italy", "lt": "Lithuania", "lu": "Luxembourg", "lv": "Latvia", "mt": "Malta",
    "nl": "Netherlands", "no": "Norway", "pl": "Poland", "pt": "Portugal", "ro": "Romania",
    "rs": "Serbia", "se": "Sweden", "si": "Slovenia", "sk": "Slovakia", "ua": "Ukraine",
    "us": "United States", "ca": "Canada",
}


def country_name(code_or_name: str | None) -> str:
    s = (code_or_name or "").strip()
    return COUNTRY.get(s.lower(), s)


class Throttled(Exception):
    """HTTP 429: the job system wants fewer requests. collect() stops asking that system for the rest of the run."""


def fetch_text(url: str, timeout: int = TIMEOUT) -> str | None:
    """GET a URL; returns None on 404 (board doesn't exist), raises Throttled on 429 and the error otherwise."""
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "application/json, application/xml, text/html;q=0.9, */*;q=0.8"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(5_000_000).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        if e.code == 429:
            raise Throttled(f"HTTP 429 from {urllib.parse.urlsplit(url).hostname}") from e
        raise


def decode(ats: str, body: str | None):
    """Turn a response body into JSON / an XML root; None if it isn't a board."""
    if body is None:
        return None
    try:
        if ats in XML_ATS:
            root = ET.fromstring(body)
            return root if root.tag == "workzag-jobs" else None
        return json.loads(body)
    except (json.JSONDecodeError, ET.ParseError):
        return None  # e.g. an HTML page served for an unknown subdomain


def board_url(ats: str, slug: str) -> str:
    """The address of a board. Teamtailor career sites can live on the company's own domain, so a Teamtailor slug
    with a dot in it ("careers.example.com") is the host itself."""
    if ats == "teamtailor" and "." in slug:
        return f"https://{slug}/jobs.json"
    return ENDPOINTS[ats].format(slug=slug)


def load_board(ats: str, slug: str, fetch=fetch_text):
    """Fetch and decode one company's board (following SmartRecruiters paging)."""
    if ats != "smartrecruiters":
        return decode(ats, fetch(board_url(ats, slug)))
    content, offset = [], 0
    for _ in range(MAX_PAGES):
        page = decode(ats, fetch(ENDPOINTS[ats].format(slug=slug, offset=offset)))
        if not isinstance(page, dict):
            return None if offset == 0 else {"content": content}
        batch = page.get("content") or []
        content += batch
        offset += len(batch)
        if not batch or offset >= (page.get("totalFound") or 0):
            break
    return {"content": content}


_TAG = re.compile(r"<[^>]+>")


def strip_html(s: str | None) -> str:
    # Greenhouse double-escapes: unescape -> strip tags -> unescape entities.
    s = html.unescape(s or "")
    s = html.unescape(_TAG.sub(" ", s))
    return re.sub(r"\s+", " ", s).strip()


def _dedupe(items):
    seen, out = set(), []
    for x in items:
        x = (x or "").strip()
        if x and x.lower() not in seen:
            seen.add(x.lower())
            out.append(x)
    return out


def _place(*parts) -> str:
    return ", ".join(p for p in (str(x).strip() for x in parts if x) if p)


def parse_ashby(company: str, data, ats: str, slug: str) -> list[Job]:
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
        return []
    jobs = []
    for j in data["jobs"]:
        if j.get("isListed") is False:
            continue
        locs = [j.get("location")] + [s.get("location") for s in (j.get("secondaryLocations") or [])]
        wt = (j.get("workplaceType") or "").lower().replace("-", "").replace(" ", "")
        # workplaceType is explicit; isRemote alone also comes with office and hybrid roles, so it only counts
        # as weak evidence (see classify).
        remote = True if wt == "remote" else None
        weak = bool(j.get("isRemote")) and wt not in ("remote", "hybrid", "onsite")
        jobs.append(Job(
            company, ats, str(j.get("id", "")), j.get("title", ""), _dedupe(locs), remote,
            j.get("jobUrl") or j.get("applyUrl") or "",
            j.get("descriptionPlain") or strip_html(j.get("descriptionHtml")),
            (j.get("publishedAt") or "")[:10], remote_weak=weak,
        ))
    return jobs


def board_name(company: str, slug: str, given) -> str:
    """The name a board gives for its company, used only when the company is known by nothing but the slug (a
    discovered board); a name you chose stays."""
    return given.strip() if company == slug and isinstance(given, str) and given.strip() else ""


def parse_greenhouse(company: str, data, ats: str, slug: str) -> list[Job]:
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
        return []
    jobs = []
    for j in data["jobs"]:
        locs = [(j.get("location") or {}).get("name")] + [o.get("name") for o in (j.get("offices") or [])]
        jobs.append(Job(
            company, ats, str(j.get("id", "")), j.get("title", ""), _dedupe(locs), None,
            j.get("absolute_url", ""), strip_html(j.get("content")), (j.get("updated_at") or "")[:10],
            display=board_name(company, slug, j.get("company_name")),
        ))
    return jobs


def parse_lever(company: str, data, ats: str, slug: str) -> list[Job]:
    if not isinstance(data, list):
        return []
    jobs = []
    for j in data:
        cats = j.get("categories") or {}
        locs = [cats.get("location")] + list(cats.get("allLocations") or [])
        remote = True if (j.get("workplaceType") or "").lower() == "remote" else None
        text = " ".join(
            [j.get("descriptionPlain") or "", j.get("additionalPlain") or ""]
            + [strip_html(l.get("content")) for l in (j.get("lists") or [])]
        )
        created = j.get("createdAt")
        posted = datetime.fromtimestamp(created / 1000, tz=timezone.utc).date().isoformat() if created else ""
        jobs.append(Job(company, ats, str(j.get("id", "")), j.get("text", ""), _dedupe(locs), remote,
                        j.get("hostedUrl", ""), text.strip(), posted))
    return jobs


def parse_smartrecruiters(company: str, data, ats: str, slug: str) -> list[Job]:
    # The list endpoint has no descriptions; location + remote flag carry the signal.
    if not isinstance(data, dict) or not isinstance(data.get("content"), list):
        return []
    jobs = []
    for j in data["content"]:
        loc = j.get("location") or {}
        place = loc.get("fullLocation") or _place(loc.get("city"), loc.get("region"), country_name(loc.get("country")))
        remote = True if loc.get("remote") else None
        jid = str(j.get("id", ""))
        jobs.append(Job(company, ats, jid, j.get("name", ""), _dedupe([place, "Remote" if remote else ""]),
                        remote, f"https://jobs.smartrecruiters.com/{slug}/{jid}", "",
                        (j.get("releasedDate") or "")[:10]))
    return jobs


def parse_workable(company: str, data, ats: str, slug: str) -> list[Job]:
    # The widget lists multi-location jobs once per location: merge by shortcode.
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
        return []
    merged: dict[str, Job] = {}
    for j in data["jobs"]:
        code = str(j.get("shortcode") or j.get("code") or j.get("url") or "")
        locs = [_place(j.get("city"), j.get("state"), country_name(j.get("country")))]
        locs += [_place(l.get("city"), l.get("region"), country_name(l.get("countryCode") or l.get("country")))
                 for l in (j.get("locations") or []) if not l.get("hidden")]
        remote = True if j.get("telecommuting") else None
        if code in merged:
            merged[code].locations = _dedupe(merged[code].locations + locs)
            continue
        merged[code] = Job(company, ats, code, j.get("title", ""), _dedupe(locs), remote,
                           j.get("url") or j.get("shortlink") or j.get("application_url") or "",
                           strip_html(j.get("description")),
                           (j.get("published_on") or j.get("created_at") or "")[:10],
                           display=board_name(company, slug, data.get("name")))
    return list(merged.values())


def parse_recruitee(company: str, data, ats: str, slug: str) -> list[Job]:
    if not isinstance(data, dict) or not isinstance(data.get("offers"), list):
        return []
    jobs = []
    for j in data["offers"]:
        locs = [j.get("location"), _place(j.get("city"), country_name(j.get("country_code") or j.get("country")))]
        locs += [_place(l.get("city"), country_name(l.get("country_code") or l.get("country")))
                 for l in (j.get("locations") or [])]
        remote = True if j.get("remote") else None
        jobs.append(Job(company, ats, str(j.get("id", "")), j.get("title", ""), _dedupe(locs), remote,
                        j.get("careers_url") or j.get("careersUrl") or j.get("url") or "",
                        strip_html((j.get("description") or "") + " " + (j.get("requirements") or "")),
                        (j.get("published_at") or j.get("created_at") or "")[:10],
                        display=board_name(company, slug, j.get("company_name"))))
    return jobs


def parse_personio(company: str, root, ats: str, slug: str) -> list[Job]:
    if root is None or not hasattr(root, "findall"):
        return []
    domain = "jobs.personio.com" if ats == "personio_com" else "jobs.personio.de"
    jobs = []
    for p in root.findall("position"):
        jid = (p.findtext("id") or "").strip()
        locs = [p.findtext("office")] + [o.text for o in p.findall("additionalOffices/office")]
        text = " ".join(strip_html(d.findtext("value")) for d in p.findall("jobDescriptions/jobDescription"))
        jobs.append(Job(company, ats, jid, (p.findtext("name") or "").strip(), _dedupe(locs), None,
                        f"https://{slug}.{domain}/job/{jid}", text, (p.findtext("createdAt") or "")[:10]))
    return jobs


def parse_teamtailor(company: str, data, ats: str, slug: str) -> list[Job]:
    """A Teamtailor jobs.json feed (JSON Feed); each item carries a schema.org JobPosting."""
    out = []
    for it in (data.get("items") or []) if isinstance(data, dict) else []:
        jp = it.get("_jobposting") if isinstance(it.get("_jobposting"), dict) else {}
        places = []
        for loc in jp.get("jobLocation") or []:
            a = (loc.get("address") or {}) if isinstance(loc, dict) else {}
            if isinstance(a, dict) and (place := _place(a.get("addressLocality"), country_name(a.get("addressCountry")))):
                places.append(place)
        places += [str(r.get("name")) for r in jp.get("applicantLocationRequirements") or []
                   if isinstance(r, dict) and r.get("name")]
        ident = (jp.get("identifier") or {}).get("value") if isinstance(jp.get("identifier"), dict) else None
        out.append(Job(company, ats, str(ident or it.get("id", "")), it.get("title") or jp.get("title", ""),
                       _dedupe(places), True if jp.get("jobLocationType") == "TELECOMMUTE" else None,
                       it.get("url", ""), strip_html(it.get("content_html") or jp.get("description")),
                       (it.get("date_published") or jp.get("datePosted") or "")[:10]))
    return out


PARSERS = {
    "ashby": parse_ashby, "greenhouse": parse_greenhouse, "greenhouse_eu": parse_greenhouse, "lever": parse_lever, "lever_eu": parse_lever,
    "smartrecruiters": parse_smartrecruiters, "workable": parse_workable, "recruitee": parse_recruitee,
    "personio": parse_personio, "personio_com": parse_personio, "teamtailor": parse_teamtailor,
}


# --------------------------------------------------------------------------- Workday

# Workday career sites have no list of all roles, only a search: one search per keyword, then the detail page of
# each role that passes the title filter (see fill_workday). The slug is "{host}/{tenant}/{site}".
WORKDAY_PAGE = 20


def _workday_parts(slug: str) -> tuple[str, str, str]:
    host, tenant, site = slug.split("/")
    return host, tenant, site


def fetch_workday(company: str, slug: str, keywords: list[str], post=None, max_pages: int = 5) -> list[Job]:
    """Roles on a Workday site that its own search finds for any of `keywords`, without descriptions."""
    post = post or post_json
    host, tenant, site = _workday_parts(slug)
    url = f"https://{host}/wday/cxs/{tenant}/{site}/jobs"
    jobs: dict[str, Job] = {}
    for word in keywords:
        total = None
        for page in range(max_pages):
            body = {"appliedFacets": {}, "limit": WORKDAY_PAGE, "offset": page * WORKDAY_PAGE, "searchText": word}
            try:
                data = decode("workday", post(url, body))
            except urllib.error.HTTPError as e:
                if e.code in (400, 404, 422):       # no such site
                    raise LookupError(f"workday site '{slug}' not found") from e
                raise
            if not isinstance(data, dict):
                raise LookupError(f"workday site '{slug}' not found")
            postings = data.get("jobPostings") or []
            total = total or data.get("total") or 0        # Workday gives the total on the first page only
            for p in postings:
                path = p.get("externalPath") or ""
                if not path or path in jobs:
                    continue
                jobs[path] = Job(company, "workday", path.rstrip("/").rsplit("/", 1)[-1], p.get("title", ""),
                                 [p["locationsText"]] if p.get("locationsText") else [], None,
                                 f"https://{host}/{site}{path}", slug=slug)
            if len(postings) < WORKDAY_PAGE or (page + 1) * WORKDAY_PAGE >= total:
                break
    return list(jobs.values())


def fill_workday(job: Job, get=fetch_text) -> Job:
    """Complete a Workday role from its detail page: description, every location (the list says only "5
    Locations"), whether it is remote or hybrid, and the start date. Raises when the page can't be read."""
    host, tenant, site = _workday_parts(job.slug)
    path = job.url.split(f"https://{host}/{site}", 1)[1]
    data = decode("workday", get(f"https://{host}/wday/cxs/{tenant}/{site}{path}"))
    info = data.get("jobPostingInfo") if isinstance(data, dict) else None
    if not isinstance(info, dict):
        raise LookupError(f"no detail for workday role {job.url}")
    job.text = strip_html(info.get("jobDescription"))
    places = [str(x) for x in [info.get("location"), *(info.get("additionalLocations") or [])] if x]
    country = (info.get("country") or {}).get("descriptor") if isinstance(info.get("country"), dict) else None
    if places and country and country.lower() not in places[0].lower():
        places[0] = f"{places[0]}, {country}"     # "Mississauga" alone names no country the rules know
    kind = str(info.get("remoteType") or "")
    if "Hybrid" in kind and places:
        places[0] = f"Hybrid - {places[0]}"
    elif "Remote" in kind:
        job.remote_flag = True
    job.locations = places or job.locations
    job.posted = str(info.get("startDate") or job.posted)
    return job


# --------------------------------------------------------------------------- Phenom

# Phenom career sites (careers.lilly.com, careers.merckgroup.com, careers.ucb.com) have no public list either. Their
# search page carries its results as JSON in the page (`phApp.ddo = {...}`), and each role's page carries its full
# description the same way. The slug is "{host}/{locale path}", e.g. "careers.lilly.com/us/en".
PHENOM_MAX_PAGES = 3


def phenom_ddo(html: str | None) -> dict | None:
    """The data object a Phenom page is built from, or None when the page has none."""
    i = html.find("phApp.ddo") if html else -1
    start = html.find("{", i) if i >= 0 else -1
    if start < 0:
        return None
    try:
        data = json.JSONDecoder().raw_decode(html, start)[0]
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _phenom_places(items) -> list[str]:
    """Locations as Phenom writes them ("N/A, N/A, Spain"), without the empty parts."""
    out = []
    for x in items or []:
        loc = x.get("location") if isinstance(x, dict) else x
        if isinstance(loc, str):
            parts = [p.strip() for p in loc.split(",") if p.strip() and p.strip().upper() != "N/A"]
            if parts:
                out.append(", ".join(parts))
    return _dedupe(out)


def fetch_phenom(company: str, slug: str, keywords: list[str], fetch=fetch_text,
                 max_pages: int = PHENOM_MAX_PAGES) -> list[Job]:
    """Roles on a Phenom site that its own search finds for any of `keywords`, without descriptions. Later pages
    are read only while they report the same total: some sites drop the keyword after the first page."""
    jobs: dict[str, Job] = {}
    for word in keywords:
        base = f"https://{slug}/search-results?keywords={urllib.parse.quote(word)}"
        total, offset = None, 0
        for page in range(max_pages):
            rs = (phenom_ddo(fetch(base if page == 0 else f"{base}&from={offset}&s=1")) or {}).get("eagerLoadRefineSearch")
            if not isinstance(rs, dict):
                if page == 0:
                    raise LookupError(f"phenom site '{slug}' not found")
                break
            if total is None:
                total = rs.get("totalHits") or 0
            elif rs.get("totalHits") != total:
                break
            found = (rs.get("data") or {}).get("jobs") or []
            for p in found:
                jid = str(p.get("jobId") or "")
                if not jid or jid in jobs:
                    continue
                places = _phenom_places(p.get("multi_location_array") or [p.get("location")])
                jobs[jid] = Job(company, "phenom", jid, p.get("title", ""), places, None, f"https://{slug}/job/{jid}",
                                "", str(p.get("postedDate") or "")[:10], slug=slug)
            offset += len(found)
            if not found or offset >= total:
                break
    return list(jobs.values())


def fill_phenom(job: Job, get=fetch_text) -> Job:
    """Complete a Phenom role from its page: the full description and every location. Raises when the page can't
    be read."""
    detail = ((phenom_ddo(get(job.url)) or {}).get("jobDetail") or {}).get("data") or {}
    info = detail.get("job") if isinstance(detail, dict) else None
    if not isinstance(info, dict):
        raise LookupError(f"no detail for phenom role {job.url}")
    job.text = strip_html(info.get("description"))
    job.locations = _phenom_places(info.get("multi_location")) or job.locations
    return job


# Systems read by search, whose roles need their own page for a description (see the detail loop in run).
DETAIL_READERS = {"workday": fill_workday, "phenom": fill_phenom}


def fetch_board(company: str, ats: str, slug: str, fetch=fetch_text, post=None,
                keywords: list[str] | None = None) -> list[Job]:
    if ats == "workday":
        return fetch_workday(company, slug, keywords or [], post)
    if ats == "phenom":
        return fetch_phenom(company, slug, keywords or [], fetch)
    data = load_board(ats, slug, fetch)
    if data is None:
        raise LookupError(f"{ats} board '{slug}' not found")
    jobs = PARSERS[ats](company, data, ats, slug)
    for j in jobs:
        j.slug = slug
    return jobs


# --------------------------------------------------------------------------- probing

GENERIC_SUFFIXES = {"bio", "biosciences", "bioscience", "biotechnology", "therapeutics", "labs", "lab",
                    "health", "technologies", "technology", "inc", "ai", "institute", "medicine", "discovery",
                    "genomics", "biomedicines", "research", "sciences", "bioworks", "biotools"}


def slug_candidates(name: str) -> list[tuple[str, bool]]:
    """Slug guesses for a company name, as (slug, exact).

    exact=False marks guesses built from a shortened name ("Character Biosciences"
    -> "character"), which can collide with a different company's board.
    """
    words = re.findall(r"[a-z0-9]+", name.lower())
    if not words:
        return []
    joined = "".join(words)
    cands = [(joined, True), ("-".join(words), True)]
    cands += [(joined + suf, True) for suf in ("bio", "ai", "hq", "inc")]
    stem = list(words)
    while len(stem) > 1 and stem[-1] in GENERIC_SUFFIXES:
        stem.pop()
    if stem != words:
        short = "".join(stem)
        # "characterbio" is still distinctive; a bare "character" is what collides.
        cands += [(short + "bio", True), (short + "-bio", True), ("-".join(stem), False), (short, False)]
    seen, out = set(), []
    for slug, exact in cands:
        if slug not in seen:
            seen.add(slug)
            out.append((slug, exact))
    return out


BOARD_KEY = {"ashby": "jobs", "greenhouse": "jobs", "greenhouse_eu": "jobs", "workable": "jobs",
             "recruitee": "offers", "smartrecruiters": "content", "teamtailor": "items"}


def is_board(ats: str, data) -> bool:
    """Does a decoded response have the shape of that ATS's job board?"""
    if ats in ("lever", "lever_eu"):
        return isinstance(data, list)
    if ats in XML_ATS:
        return data is not None
    return isinstance(data, dict) and isinstance(data.get(BOARD_KEY[ats]), list)


def probe(name: str, fetch=fetch_text, known=frozenset()) -> dict | None:
    """Try every ATS x slug candidate. Prefer boards that actually list jobs.

    Candidates already in `known` (boards found by `discover`) are tried first;
    if one of them lists jobs, the other ~60 guesses are skipped.
    """
    cands = slug_candidates(name)
    exact = {slug for slug, ex in cands if ex}
    all_attempts = [(ats, slug) for slug, _ in cands for ats in ENDPOINTS if ats not in NOT_GUESSED]
    first = [(a, s) for a, s in all_attempts if (a, s.lower()) in known]
    found = None
    if first:
        found = _probe(name, first, fetch)
    if not (found and found["confident"]):
        found = _probe(name, all_attempts, fetch)
    if found:
        found["exact"] = found["slug"] in exact
    return found


def _probe(name: str, attempts: list, fetch) -> dict | None:
    def try_one(pair):
        ats, slug = pair
        try:
            data = load_board(ats, slug, fetch)
        except Exception as e:
            return e
        if not is_board(ats, data):
            return None
        jobs = PARSERS[ats](name, data, ats, slug)
        if not jobs and ats in EMPTY_IS_MEANINGLESS:
            return None
        return {"ats": ats, "slug": slug, "n_jobs": len(jobs), "sample": [j.title for j in jobs[:3]]}

    with ThreadPoolExecutor(max_workers=8) as ex:
        outcomes = list(ex.map(try_one, attempts))
    results = [r for r in outcomes if isinstance(r, dict)]
    errors = [r for r in outcomes if isinstance(r, Exception)]
    if not results and errors and len(errors) == len(attempts):
        # Every request failed (network down?): don't mistake that for "no board".
        raise ConnectionError(f"probe for {name} failed: {errors[0]}")
    if not results:
        return None
    with_jobs = [r for r in results if r["n_jobs"] > 0]
    best = (with_jobs or results)[0]  # map() preserves candidate priority order
    best["confident"] = bool(with_jobs)
    return best


# --------------------------------------------------------------------------- classification

REMOTE_LOC = re.compile(r"remote|anywhere|distributed|work from home|\bwfh\b")
REMOTE_TXT = re.compile(r"fully remote|100% remote|remote[- ]first|work remotely|remote (position|role|opportunity)")
HYBRID = re.compile(r"hybrid|on-?site|in[- ]office|office[- ]based")
# Wording that opens a role beyond its listed office: hiring outside the US as a contractor, or anywhere in the
# world. It widens a role, so only plain statements count (see world_hit): "Outside the US: contractor".
WORLD_TXT = re.compile(
    r"outside (of )?the (US|U\.S\.|United States)(\s*[:,–-]\s*|\s+as\s+)"
    r"(you('ll| will) (join|work|be engaged) as\s+)?(an?\s+)?(independent\s+)?contractors?\b|"
    r"\b(work|working|hire|hiring|recruit|recruiting)\b[^.]{0,25}\banywhere in the world\b|"
    r"\bremote(ly)?,?\s+(from\s+)?anywhere in the world\b|"
    r"\bwe hire (globally|worldwide|internationally)\b|"
    r"\b(open to|hiring) candidates (globally|worldwide|from any country)\b", re.I)
# A sentence with one of these is not opening the role ("contractors are not eligible", "we would love to hire
# anywhere in the world, but ... only").
_WORLD_NOT = re.compile(r"\b(not|unable|cannot|can't|ineligible|would love|unfortunately|only)\b", re.I)


def world_hit(text: str) -> str | None:
    """The first WORLD_TXT statement in `text` whose sentence does not take it back; None when there is none."""
    for m in WORLD_TXT.finditer(text):
        start = max(text.rfind(c, 0, m.start()) for c in ".!?\n") + 1
        ends = [j for c in ".!?\n" if (j := text.find(c, m.end())) >= 0]
        if not _WORLD_NOT.search(text[start:min(ends) if ends else len(text)]):
            return m.group(0)
    return None


# Wording that says the work may be done across Europe.
EUROPE_TXT = re.compile(
    r"remote(ly)? (from|in|within|across) (anywhere in )?(europe|the eu|emea)|"
    r"work(ing)? (from|within|across) (anywhere in )?(europe|the eu|emea)|"
    r"anywhere in (europe|the eu|emea)|"
    # "based in Europe" counts when it is about the candidate or the role, not "engineering based in Europe"
    r"\b(you|candidates?|applicants?|role|position|must|should|be)\W+(\w+\W+){0,3}?((europe|eu)[- ]based|based in europe)"
)
# Hints only: they turn up in right-to-work lines ("work in the EU") and in roles located elsewhere ("our EMEA
# team"), so they are shown under "why" but do not decide the scope.
EUROPE_HINT = re.compile(r"work in (europe|the eu)|european time ?zones?|\bcet\b|\bcest\b|\bemea\b|"
                         r"\b(europe|eu)[- ]based|based in europe")
# Matched against the original text: "US" must be written as the country, so "join us" and "work with us" don't count.
_US = r"((?i:united states)|\bU\.?S\.?A?\b)"
US_ONLY_TXT = re.compile(
    r"(?i:must|need to|required to) (?i:be|reside|live)[^.]{0,40}" + _US + r"|"
    r"\bUS[- ](?i:based (candidates|applicants) only)|"
    r"(?i:authori[sz]ed to work in the) " + _US + r"|"
    r"(?i:within the (continental )?united states)"
)

# Where a location entry points. Cities count as their country, so "Berlin, Germany" is one country.
WIDE = re.compile(r"europe|european|\bemea\b|\beu\b|worldwide|anywhere|global")


@dataclass
class Home:
    """Where the user lives. A role that names one of these places as somewhere it can be done remotely goes to the
    top group, like a Europe-wide one. `places` are lower-case words matched as whole words ("niger" does not match
    "Nigeria"), so list the forms you need ("czechia" and "czech republic"). The bare adjective ("czech") is left
    out on purpose: it is also a language ("fluent Czech required")."""
    country: str = "Czechia"
    places: tuple[str, ...] = ("czechia", "czech republic", "prague", "praha", "brno", "ostrava")

    @property
    def pattern(self) -> re.Pattern:
        if not self.places:
            return re.compile(r"(?!)")       # no home: matches nothing (see neutral_home)
        return re.compile(r"\b(" + "|".join(re.escape(p.lower()) for p in self.places) + r")\b")


HOME = Home()


def set_home(cfg: dict) -> Home:
    """Read `[home] country` and `places` from the config (defaults: Czechia) and make it the home for this run."""
    global HOME
    h = cfg.get("home", {})
    default = Home()
    places = tuple(str(p).lower() for p in h.get("places", ())) or (
        default.places if "country" not in h else (str(h["country"]).lower(),))
    HOME = Home(country=str(h.get("country", default.country)), places=places)
    return HOME

EUROPE_COUNTRIES = {
    r"united kingdom|\buk\b|u\.k\.|england|scotland|wales|great britain": "united kingdom",
    r"ireland": "ireland", r"germany|deutschland": "germany", r"france": "france", r"switzerland": "switzerland",
    r"netherlands": "netherlands", r"belgium": "belgium", r"denmark": "denmark", r"sweden": "sweden",
    r"norway": "norway", r"finland": "finland", r"spain": "spain", r"portugal": "portugal", r"italy": "italy",
    r"austria": "austria", r"poland": "poland", r"slovakia": "slovakia", r"slovenia": "slovenia",
    r"croatia": "croatia", r"hungary": "hungary", r"romania": "romania", r"bulgaria": "bulgaria",
    r"serbia": "serbia", r"ukraine": "ukraine", r"greece": "greece", r"cyprus": "cyprus", r"\bmalta\b": "malta",
    r"iceland": "iceland", r"estonia": "estonia", r"latvia": "latvia", r"lithuania": "lithuania",
    r"luxembourg": "luxembourg", r"czechia|czech republic": "czechia",
}
# Cities count only when the entry names no US place: "Athens, GA" and "Cambridge, MA" are in the US.
EUROPE_CITIES = {
    r"london|oxford|cambridge|manchester|edinburgh": "united kingdom", r"dublin": "ireland",
    r"berlin|munich|m[uü]nchen|hamburg|frankfurt|cologne|heidelberg": "germany", r"paris|lyon": "france",
    r"z[uü]rich|basel|geneva|lausanne": "switzerland", r"amsterdam|rotterdam|utrecht|leiden": "netherlands",
    r"brussels|leuven|ghent": "belgium", r"copenhagen": "denmark", r"stockholm|gothenburg": "sweden",
    r"oslo": "norway", r"helsinki": "finland", r"madrid|barcelona|valencia": "spain", r"lisbon|porto": "portugal",
    r"milan|rome": "italy", r"vienna": "austria", r"warsaw|krak[oó]w|wroc[lł]aw|gda[nń]sk": "poland",
    r"bratislava": "slovakia", r"ljubljana": "slovenia", r"zagreb": "croatia", r"budapest": "hungary",
    r"bucharest|cluj": "romania", r"sofia": "bulgaria", r"belgrade": "serbia", r"kyiv|kiev|lviv": "ukraine",
    r"athens": "greece", r"nicosia|limassol": "cyprus", r"reykjav[ií]k": "iceland", r"tallinn": "estonia",
    r"riga": "latvia", r"vilnius": "lithuania", r"prague|praha|brno|ostrava": "czechia",
}
_COUNTRY_RX = [(re.compile(p), c) for p, c in EUROPE_COUNTRIES.items()]
_CITY_RX = [(re.compile(r"\b(" + p + r")\b"), c) for p, c in EUROPE_CITIES.items()]
_US_STATES = (
    "alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|georgia|hawaii|idaho|"
    "illinois|indiana|iowa|kansas|kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|mississippi|"
    "missouri|montana|nebraska|nevada|new hampshire|new jersey|new mexico|new york|north carolina|north dakota|"
    "ohio|oklahoma|oregon|pennsylvania|rhode island|south carolina|south dakota|tennessee|texas|utah|vermont|"
    "virginia|washington|west virginia|wisconsin|wyoming"
)
US_PLACES = re.compile(
    r"\bus\b|\busa\b|u\.s\.|united states|north america|americas|canada|"
    r"\b(" + _US_STATES + r"|toronto|vancouver|montreal|san francisco|bay area|boston|seattle|austin|denver|"
    r"charlotte|chicago|los angeles|san diego|philadelphia|atlanta|nyc)\b|\bd\.c\.|washington,? dc\b"
)
# A trailing state code: "Athens, GA". Only real USPS codes, so "London, UK" stays the United Kingdom.
US_STATE_CODE = re.compile(
    r",\s*(al|ak|az|ar|ca|co|ct|de|fl|ga|hi|id|il|in|ia|ks|ky|la|me|md|ma|mi|mn|ms|mo|mt|ne|nv|nh|nj|nm|ny|nc|nd|"
    r"oh|ok|or|pa|ri|sc|sd|tn|tx|ut|vt|va|wa|wv|wi|wy|dc)\)?\s*$"
)
# State codes that are also European country codes say nothing on their own ("Remote, DE", "Valletta, MT").
_AMBIGUOUS_CODES = {"de", "mt", "al", "md", "me"}
ELSEWHERE_PLACES = re.compile(
    r"\b(india|argentina|colombia|brazil|mexico|chile|peru|australia|new zealand|singapore|japan|israel|"
    r"philippines|nigeria|kenya|pakistan|china|hong kong|taiwan|korea|vietnam|thailand|indonesia|malaysia|"
    r"turkey|t[uü]rkiye|egypt|south africa|united arab emirates|uae|saudi arabia|qatar|"
    r"uruguay|ecuador|paraguay|bolivia|venezuela|costa rica|panama|guatemala|dominican republic|santo domingo|"
    r"bangladesh|sri lanka|nepal|morocco|tunisia|ghana|uganda|ethiopia|"
    r"latam|latin america|south america|apac|asia|africa|middle east|"
    r"sydney|melbourne|tel aviv|bangalore|bengaluru|hyderabad|mumbai|dubai|tokyo|s[aã]o paulo|buenos aires)\b"
)

SCOPE_VERDICT = {
    "europe-wide": "europe-remote", "europe-multi": "europe-partial", "europe-single": "country-remote",
    "us": "us-remote", "elsewhere": "elsewhere-remote", "none": "remote-unclear",
}
VERDICTS = {
    "europe-remote": "Remote, with a Europe signal",
    "remote-unclear": "Remote, region unclear (ask the recruiter)",
    "europe-partial": "Remote, several European countries listed (verify: Czechia not named)",
    "country-remote": "Remote, limited to one or two other countries",
    "us-remote": "Remote, US or Canada",
    "elsewhere-remote": "Remote, outside Europe and the US",
    "office-required": "Listed as remote, but the posting requires an office",
    "europe-onsite": "European office, not flagged remote",
    "flag-only": "Remote flag only, office location (verify)",
    "other": "Other",
}


def VERDICTS_FOR(home: Home) -> dict[str, str]:
    """The group labels with the home country named where a label mentions it."""
    return {**VERDICTS, "europe-partial": f"Remote, several European countries listed (verify: {home.country} not named)"}


# Every group a remote role can land in is reported; only new roles in NOTIFY_VERDICTS open an issue.
REMOTE_VERDICTS = ["europe-remote", "remote-unclear", "europe-partial", "country-remote", "us-remote",
                   "elsewhere-remote", "office-required"]
NOTIFY_VERDICTS = ["europe-remote", "remote-unclear", "europe-partial"]


def _scope_of(regions: set[str]) -> str:
    countries = regions - {"wide", "home", "us", "elsewhere"}
    if regions & {"wide", "home"}:
        return "europe-wide"
    if len(countries) >= 3:
        return "europe-multi"
    if countries:
        return "europe-single"
    if "us" in regions:
        return "us"
    if "elsewhere" in regions:
        return "elsewhere"
    return "none"


def _where_words(scope: str, regions: set[str]) -> str:
    """The scope in words for the report; empty when the heading already says it all."""
    countries = sorted(regions - {"wide", "home", "us", "elsewhere"})
    if scope in ("europe-multi", "europe-single"):
        return ", ".join(c.title() for c in countries)
    return "US or Canada" if scope == "us" else ""


def _hit(rx: re.Pattern, s: str) -> str | None:
    m = rx.search(s)
    return m.group(0) if m else None


def split_locations(locations: list[str]) -> list[str]:
    """Location strings as separate entries: split on ';' and '|' (a comma stays inside one entry)."""
    return _dedupe(p.strip() for s in locations for p in re.split(r"[;|]", s or ""))


def entry_regions(entry: str) -> set[str]:
    """Where one location entry points: 'wide', 'home' (see Home), 'us', 'elsewhere', or European country names.
    An entry can name several ("Remote - US or Europe"). The home country never counts as a foreign one."""
    e = entry.lower()
    code = US_STATE_CODE.search(e)
    us = bool(US_PLACES.search(e)) or bool(code and code.group(1) not in _AMBIGUOUS_CODES)
    out = {c for rx, c in _COUNTRY_RX if rx.search(e)}
    if us:
        out.add("us")
    else:
        out |= {c for rx, c in _CITY_RX if rx.search(e)}
    if WIDE.search(e):
        out.add("wide")
    home = HOME.pattern
    if home.search(e) or any(home.search(c) for c in out - {"us"}):
        out = {c for c in out if not home.search(c)} | {"home"}
    if ELSEWHERE_PLACES.search(e):
        out.add("elsewhere")
    return out


def _scope(job: Job, eu_txt: str | None, us_txt: str | None,
           world_txt: str | None = None) -> tuple[str, set[str], str]:
    """Where the remote work may be done, from the location entries and the description's wording. Returns the
    scope, the regions it rests on, and a note when the description and the location pull apart."""
    # Form choices count when they speak about remote work or a wide region; office choices say nothing here.
    form = [c for c in job.form if REMOTE_LOC.search(c.lower()) or entry_regions(c) & {"wide", "home"}]
    tagged = [(bool(REMOTE_LOC.search(e.lower())), entry_regions(e)) for e in split_locations(job.locations) + form]
    everything = set().union(*(r for _, r in tagged))
    with_region = [r for is_remote, r in tagged if is_remote and r]
    bare_remote = any(is_remote and not r for is_remote, r in tagged)
    if job.remote_flag:                      # explicit flag: every entry says where
        regions = set(everything)
    elif with_region:                        # "Remote (US)" speaks for itself; "Finland" next to it is an office
        regions = set().union(*with_region)
    elif bare_remote and everything & {"wide", "home"}:   # "Remote" next to "Europe": the region is stated
        regions = set(everything)
    elif bare_remote:                        # "Remote" next to offices: a European office leaves the region open
        regions = set() if everything - {"us", "elsewhere"} else set(everything)
    else:                                    # remote known from the description only
        regions = set(everything)
    verify = ""
    if eu_txt:
        if regions & {"wide", "home"}:
            pass                             # the location already says so
        elif regions & {"us", "elsewhere"}:  # the location says otherwise: keep it, flag it
            verify = "the description mentions Europe but the location is elsewhere; check the posting"
        else:
            regions.add("wide")
    if world_txt and not us_txt:
        regions.add("wide")                  # hires outside the US too: the listed office does not limit it
    countries = regions - {"wide", "home", "us", "elsewhere"}
    if us_txt and regions & {"wide", "home"}:  # often boilerplate for US applicants: never hide such a role
        scope, verify = "europe-wide", "US-only wording in the description; check the posting"
    elif us_txt:
        scope = "us"
    elif regions & {"wide", "home"}:
        scope = "europe-wide"
    elif len(countries) >= 3:
        scope = "europe-multi"
    elif countries:
        scope = "europe-single"
    elif "us" in regions:
        scope = "us"
    elif "elsewhere" in regions:
        scope = "elsewhere"
    else:
        scope = "none"
    return scope, regions, verify


def classify(job: Job) -> Job:
    loc = " | ".join(job.locations).lower()
    text = job.text.lower()
    r = []
    remote = bool(job.remote_flag)
    if remote:
        r.append("ATS flags it remote")
    loc_remote = _hit(REMOTE_LOC, loc)
    if loc_remote:
        remote = True; r.append(f"location says '{loc_remote}'")
    # "Hybrid - Helsinki" with a remote-friendly description is still an office job.
    office = bool(HYBRID.search(f"{loc} | {job.title.lower()}")) and not loc_remote
    if not remote and not office and (h := _hit(REMOTE_TXT, text)):
        remote = True; r.append(f"description says '{h}'")
    form_remote = [c for c in job.form if REMOTE_LOC.search(c.lower())]
    if form_remote:
        r.append("application form offers " + ", ".join(f'"{c}"' for c in form_remote))
        if not office:
            remote = True
    remote_weak_only = not remote and job.remote_weak and not office

    eu_txt, us_txt = _hit(EUROPE_TXT, text), _hit(US_ONLY_TXT, job.text)
    world_txt = world_hit(job.text) if remote and not us_txt else None
    if world_txt: r.append(f"description opens it beyond its office: '{world_txt}'")
    if eu_txt: r.append(f"description mentions '{eu_txt}'")
    elif (hint := _hit(EUROPE_HINT, text)): r.append(f"description hints at Europe ('{hint}', not counted)")
    if us_txt: r.append(f"description has US-only wording '{us_txt}'")

    job.scope, job.verify, job.reading, job.where, job.regions = "none", "", None, "", []
    if remote_weak_only:
        r.append("only Ashby's remote flag says remote, and the location is an office")
        job.verdict = "flag-only"
    elif remote:
        job.scope, regions, job.verify = _scope(job, eu_txt, us_txt, world_txt)
        job.regions = sorted(regions)
        r.append(f"scope: {job.scope}" + (f" ({', '.join(sorted(regions))})" if regions else ""))
        job.verdict = SCOPE_VERDICT[job.scope]
        job.where = _where_words(job.scope, regions)
    elif any(entry_regions(e) - {"us", "elsewhere"} for e in split_locations(job.locations)):
        job.verdict = "europe-onsite"
    else:
        job.verdict = "other"
    job.reasons = r
    return job


# --------------------------------------------------------------------------- application-form location choices

# Some companies say where a role may be done only on the application form ("Preferred Location: ... EU Remote").
FORM_ATS = {"ashby", "greenhouse", "greenhouse_eu"}
# Rule verdicts where the form could change the answer; roles already sorted as Europe-wide are not looked up.
FORM_VERDICTS = {"remote-unclear", "europe-partial", "country-remote", "us-remote"}
# The endpoint Ashby's own careers pages use. It is not a documented API, so every failure falls back quietly.
ASHBY_FORM_URL = "https://jobs.ashbyhq.com/api/non-user-graphql?op=ApiJobPosting"
ASHBY_FORM_QUERY = """query ApiJobPosting($organizationHostedJobsPageName: String!, $jobPostingId: String!) {
  jobPosting(organizationHostedJobsPageName: $organizationHostedJobsPageName, jobPostingId: $jobPostingId) {
    applicationForm { sections { fieldEntries { ... on FormFieldEntry { field } } } }
  }
}"""
# Only questions about where the applicant WANTS to work. "Where do you live" lists and work-permit questions
# say nothing about where the role may be done.
LOCATION_QUESTION = re.compile(
    r"prefer\w* (work )?(location|office|site)|(location|office|site)s? (preference|of interest)|"
    r"which (location|office|site)|desired (work )?(location|office)|"
    r"where (would|do) you (like|prefer|want|wish)", re.I)
NOT_LOCATION_QUESTION = re.compile(
    r"relocat|authori[sz]|current|reside|citizen|hear|visa|sponsor|right to work|time ?zone|home base|"
    r"\blive\b|days? (a|per) week", re.I)
_YES_NO = {"yes", "no", "n/a", "maybe", "other"}


ASHBY_ORG_URL = "https://jobs.ashbyhq.com/api/non-user-graphql?op=ApiOrganizationFromHostedJobsPageName"
ASHBY_ORG_QUERY = """query ApiOrganizationFromHostedJobsPageName($organizationHostedJobsPageName: String!,
    $searchContext: OrganizationSearchContext) {
  organization: organizationFromHostedJobsPageName(organizationHostedJobsPageName: $organizationHostedJobsPageName,
                                                   searchContext: $searchContext) { name }
}"""
NAME_LOOKUPS = 100  # Ashby company names looked up per run (each is remembered in the state)


def name_boards(jobs: list[Job], names: dict, post=None, limit: int = NAME_LOOKUPS, workers: int = 4) -> int:
    """Ashby's board API gives no company name, so a board known only by its slug (a discovered or learned board)
    would be shown as "sandboxaq". Ask Ashby's job-board page for the name once per board, remember it in `names`
    ("ashby:<slug>" -> name), and set it on the jobs. Returns how many requests were made; stops at a 429."""
    def unnamed(j):
        return j.ats == "ashby" and not j.display and j.slug and j.company == j.slug
    todo = sorted({j.slug for j in jobs if unnamed(j)} - {k.split(":", 1)[1] for k in names})[:max(0, limit)]
    stop = threading.Event()
    asked = [0]
    lock = threading.Lock()

    def look(slug):
        if stop.is_set():
            return
        with lock:
            asked[0] += 1
        body = {"operationName": "ApiOrganizationFromHostedJobsPageName", "query": ASHBY_ORG_QUERY,
                "variables": {"organizationHostedJobsPageName": slug, "searchContext": "JobBoard"}}
        try:
            raw = (post or post_json)(ASHBY_ORG_URL, body)
            name = ((((json.loads(raw) if raw else None) or {}).get("data") or {}).get("organization") or {}).get("name")
        except Throttled:
            stop.set()
            return
        except Exception:          # a failed request: asked again on a later run
            return
        with lock:                 # an answer without a name is remembered too, so it is not asked every run
            names[f"ashby:{slug}"] = name.strip() if isinstance(name, str) else ""

    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        list(ex.map(look, todo))
    for j in jobs:
        if unnamed(j):
            j.display = names.get(f"ashby:{j.slug}", "")
    return asked[0]


def post_json(url: str, body: dict, timeout: int = TIMEOUT) -> str | None:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={
        "User-Agent": UA, "Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(2_000_000).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise Throttled(f"HTTP 429 from {urllib.parse.urlsplit(url).hostname}") from e
        raise


def parse_ashby_form(data) -> list[tuple[str, list[str]]]:
    """(question, answer choices) for every choice question on an Ashby application form."""
    try:
        sections = data["data"]["jobPosting"]["applicationForm"]["sections"]
        out = []
        for s in sections:
            for e in s.get("fieldEntries") or []:
                f = e.get("field") or {}
                out.append((str(f.get("title") or ""), [str(v.get("label") or "").strip()
                                                         for v in f.get("selectableValues") or []]))
        return out
    except (TypeError, KeyError, AttributeError):
        return []


def parse_greenhouse_form(data) -> list[tuple[str, list[str]]]:
    try:
        return [(str(q.get("label") or ""), [str(v.get("label") or "").strip() for v in f.get("values") or []])
                for q in data["questions"] for f in q.get("fields") or []]
    except (TypeError, KeyError, AttributeError):
        return []


def location_choices(questions: list[tuple[str, list[str]]]) -> list[str]:
    """Answer choices of questions that ask where the applicant wants to work. Leaves out yes/no questions,
    address fields ("Country" with every country), and questions about relocation or work permits."""
    out = []
    for title, choices in questions:
        choices = [c for c in choices if c]
        if not LOCATION_QUESTION.search(title) or NOT_LOCATION_QUESTION.search(title):
            continue
        if not 2 <= len(choices) <= 15 or {c.lower() for c in choices} <= _YES_NO:
            continue
        out += choices
    return _dedupe(out)


def fetch_form(job: Job, get=fetch_text, post=None, strict: bool = False) -> list[str] | None:
    """Location choices on the role's application form. None when the job system isn't covered; [] when the form
    has no such question or the request failed (with strict=True a failed request raises instead)."""
    if job.ats not in FORM_ATS or not job.slug or not job.id:
        return None
    try:
        if job.ats == "ashby":
            body = {"operationName": "ApiJobPosting", "query": ASHBY_FORM_QUERY,
                    "variables": {"organizationHostedJobsPageName": job.slug, "jobPostingId": job.id}}
            raw = (post or post_json)(ASHBY_FORM_URL, body)
            return location_choices(parse_ashby_form(json.loads(raw) if raw else None))
        base = ENDPOINTS[job.ats].format(slug=job.slug).split("?")[0]
        raw = get(f"{base}/{job.id}?questions=true")
        return location_choices(parse_greenhouse_form(json.loads(raw) if raw else None))
    except Exception:
        if strict:
            raise
        return []


# --------------------------------------------------------------------------- model reading

MODEL = "claude-haiku-5-5"
MAX_POSTING_CHARS = 12000
# Rule verdicts worth a second opinion. country-remote is included so the model can rescue roles the rules
# judged too strictly; US and elsewhere roles are not read.
READ_VERDICTS = {"europe-remote", "europe-partial", "remote-unclear", "country-remote", "us-remote",
                 "elsewhere-remote"}
# The model says what kind of place limit the posting has and names the places; apply_reading sorts those places
# with the same tables as the rules. Tested on 78 labelled live roles (see docs/superpowers/specs).
READ_SCHEMA = {
    "type": "object",
    "properties": {
        "where_kind": {"type": "string", "enum": ["home_named", "europe_wide", "worldwide", "listed_countries",
                                                   "us_canada", "other_region", "office_only", "unstated"]},
        "countries": {"type": "array", "items": {"type": "string"}},
        "basis": {"type": "string", "enum": ["stated", "implied"]},
        "where": {"type": "string"},
        "employment": {"type": "string", "enum": ["local_entity", "employer_of_record", "contractor", "unstated"]},
        "quote": {"type": "string"},
        "seniority": {"type": "string", "enum": ["intern", "junior", "mid", "senior", "staff_principal", "manager",
                                                 "unstated"]},
        "salary": {"type": "string"},
        "summary": {"type": "string"},
        "skills": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["where_kind", "countries", "basis", "where", "employment", "quote",
                 "seniority", "salary", "summary", "skills"],
    "additionalProperties": False,
}
# A reading is usable when it has the place keys. The role details were added later: readings saved before them
# still apply, with these defaults.
PLACE_KEYS = ("where_kind", "countries", "basis", "where", "employment", "quote")
DETAIL_DEFAULTS = {"seniority": "unstated", "salary": "", "summary": "", "skills": []}


def usable_reading(answer) -> dict | None:
    """The reading with every schema key (details defaulted), or None when a place key is missing."""
    if not isinstance(answer, dict) or not set(PLACE_KEYS) <= set(answer):
        return None
    return {k: answer[k] for k in PLACE_KEYS} | {k: answer.get(k, d) for k, d in DETAIL_DEFAULTS.items()}
READ_PROMPT = """\
You read one job posting and report where a person may live while doing the job. Report only what the posting
says; do not guess from what you know about the company.

Work in two steps.

Step 1. Is this particular role remote? It is remote if the Locations line or the application-form choices say
"remote", or a sentence in the posting says this role can be done remotely. A general statement about the company
("we are remote-first", "flexible working") does not make the role remote when its Locations line names only
offices or cities. Hybrid with required office days is not remote.

Step 2. If it is remote, from where? Use the most specific statement, in this order:
  a. a sentence about where the person may or must live or be based, or which country's work authorisation this
     role needs;
  b. the places on the Locations line and in the application-form choices;
  c. nothing: the posting does not say.
A sentence that only says the role is remote ("this position can be remote") does not replace the places on the
Locations line: "USA - Remote" plus "this position can be remote" is remote in the United States.

Then pick exactly one "where_kind":
- "listed_countries": remote, but only from the countries, states or cities the posting names. Put each named
  place in "countries", using the posting's own names. Never add a place the posting does not name.
- "europe_wide": remote from anywhere in Europe, the EU or EMEA.
- "worldwide": remote from anywhere, with no region limit.
- "us_canada": remote within the United States and/or Canada only, or US work authorisation is required for this role.
- "other_region": remote within another region only (for example LATAM, APAC, India, Vietnam).
- "office_only": step 1 says the role is not remote. Put the office places in "countries".
- "unstated": the role is remote, but neither a sentence nor the Locations line says from where (for example the
  only location is "Remote", or only a time zone is given).
- "home_named": use this only when the words {home_words} appear in the posting as a place this role can be
  done remotely from.

Particular cases:
- If remote work is tied to a list of countries and "Europe" also appears as a separate location entry, choose
  "listed_countries" and set "basis" to "implied".
- "Europe" or "EMEA" with a condition ("where we have an entity", "as long as we have a work location") is still
  "europe_wide", with "basis" "implied".
- A work-authorisation sentence about the country of the role ("must be authorised to work in the UK") limits the
  role to that country. A generic line ("authorised to work in the location you apply for") does not.
- A time-zone requirement alone is not a location limit and names no country.
- If the posting says remote is possible for people "elsewhere", or that people outside the main country can be
  engaged (for example as contractors), with no region limit, choose "worldwide" with "basis" "implied".

"basis" is "stated" when the posting says it outright, and "implied" when you had to infer it or the posting conflicts.
"where" is a few words naming where the person may live, in the posting's own terms.
"employment" is how people outside the company's home country are engaged, if the posting says.
"quote" is the one sentence or phrase, copied exactly from the posting or its Locations line, that your answer rests on.

Also report, from the posting only:
"seniority": the level of the role: "intern", "junior", "mid", "senior", "staff_principal" (staff, principal,
lead individual contributor), "manager" (manages people: manager, director, head, VP), or "unstated".
"salary": the pay range exactly as the posting writes it, with currency and period; an empty string if none is given.
"summary": one sentence, at most 25 words, on what the person will do. No company praise.
"skills": up to six tools, methods or fields the posting asks for, in its own words.
"""
_KIND_REGIONS = {"europe_wide": {"wide"}, "worldwide": {"wide"}, "us_canada": {"us"}, "other_region": {"elsewhere"}}


def read_prompt() -> str:
    """READ_PROMPT with the home country and its places filled in."""
    words = _dedupe([HOME.country] + [p.title() for p in HOME.places])
    quoted = [f'"{w}"' for w in words]
    listed = quoted[0] if len(quoted) == 1 else ", ".join(quoted[:-1]) + " or " + quoted[-1]
    return READ_PROMPT.replace("{home_words}", listed)


def make_client():
    """An Anthropic client when a key is set and the package is installed; None otherwise (rules decide alone).
    Short timeout and one retry: a stalled API must not hold up the daily run."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    try:
        import anthropic
        return anthropic.Anthropic(timeout=30.0, max_retries=1)
    except Exception:
        return None


def _posting(job: Job, cut: bool = True) -> str:
    """The role as the model is shown it: labelled title, company, locations and form choices, then the text."""
    text = job.text
    if cut and len(text) > MAX_POSTING_CHARS:
        text = text[:MAX_POSTING_CHARS] + "\n(posting cut at 12,000 characters)"
    form = f"Application form location choices: {'; '.join(job.form)}\n" if job.form else ""
    return (f"Title: {job.title}\nCompany: {job.shown}\nLocations: {'; '.join(job.locations)}\n{form}"
            f"Posting:\n{text}")


def ask_model(job: Job, client, strict: bool = False) -> dict | None:
    """One reading of one posting. None when there is nothing to read or the call did not give a usable answer;
    with strict=True it raises instead, saying what went wrong (used by check-model)."""
    try:
        if not job.text.strip():
            raise ValueError("the posting has no text to read")
        response = client.messages.create(
            model=MODEL,
            max_tokens=1024,
            system=read_prompt(),
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": READ_SCHEMA}},
            messages=[{"role": "user", "content": _posting(job)}],
        )
        if response.stop_reason != "end_turn":
            raise RuntimeError(f"the model stopped early: {response.stop_reason}")
        answer = json.loads(next(b.text for b in response.content if b.type == "text"))
        reading = usable_reading(answer)
        if reading is None:
            raise RuntimeError(f"the answer does not match the schema: {answer!r}")
        return reading
    except Exception:  # the client is optional, so its error classes can't be named here
        if strict:
            raise
        return None


CHECK_JOB = dict(company="Example Bio", ats="check", id="1", title="Bioinformatics Scientist", locations=["Remote"],
                 remote_flag=None, url="", text="We are remote-first. You can work from any EU country through our "
                                                "employer of record.")


def check_model(client=None, out=print) -> int:
    """Send one built-in posting to the model and print the reading: 0 when the key and the reading work, 1 when
    the call fails (the error is printed), 2 when there is no key or no client package."""
    client = client or make_client()
    if client is None:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            out("ANTHROPIC_API_KEY is not set: set it to an Anthropic API key and run this again.")
        else:
            out("ANTHROPIC_API_KEY is set, but the Anthropic client could not be created. "
                "Install it with: pip install anthropic")
        return 2
    job = classify(Job(**CHECK_JOB))
    out(f"Asking {MODEL} to read a sample posting: {job.text!r}")
    try:
        reading = ask_model(job, client, strict=True)
    except Exception as e:
        out(f"The call failed: {type(e).__name__}: {e}")
        return 1
    placed = apply_reading(job, reading)
    out(f"kind: {reading['where_kind']}; places: {', '.join(reading['countries']) or 'none named'}")
    out(f"quote: \"{reading['quote']}\"")
    out(f"group: {VERDICTS_FOR(HOME)[placed.verdict]}")
    out("The key works.")
    return 0


_QUOTE_FIX = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"',
                            **{chr(c): "-" for c in range(0x2010, 0x2016)}})


def _norm(s: str) -> str:
    """Letters and digits only, lower case: quotes are compared without spacing, punctuation or typography."""
    return re.sub(r"[\W_]+", "", s.translate(_QUOTE_FIX).lower())


def quote_found(quote: str, job: Job) -> bool:
    """Whether the text the model relied on is really in what it was shown (the labelled lines included), ignoring
    case, spacing and punctuation. Very short quotes don't count."""
    q = _norm(quote or "")
    return len(q) >= 5 and q in _norm(_posting(job, cut=False))


def reading_scope(reading: dict) -> str:
    """Where the model says the work may be done: "office" for a role that is not remote, otherwise a scope as in
    classify, worked out from the places the model named with the same tables as the rules."""
    kind, places = reading["where_kind"], [str(p) for p in reading.get("countries") or []]
    if kind == "office_only":
        return "office"
    regions = set(_KIND_REGIONS.get(kind, set()))
    for p in places:
        regions |= entry_regions(p)
    # "czechia_named" is the same answer saved by an earlier version, before the home country was a setting.
    if kind in ("home_named", "czechia_named") and HOME.pattern.search(" ".join(places + [reading["quote"]]).lower()):
        regions.add("home")                  # believed only when a home place is actually in the answer
    if places and not regions:
        regions.add("elsewhere")             # a named place we don't know: not Europe-wide, not unstated
    return _scope_of(regions)


def _reading_where(reading: dict) -> str:
    """A short "where" for the report, built from the places the model named (its own wording runs long)."""
    kind, places = reading["where_kind"], [str(p) for p in reading.get("countries") or []][:10]
    named = ", ".join(places)
    if kind == "office_only":
        return f"office in {named}" if named else "office"
    if named:
        return named
    return {"europe_wide": "Europe", "worldwide": "anywhere", "us_canada": "US or Canada"}.get(kind, "")


def apply_reading(job: Job, reading: dict | None) -> Job:
    """Place a role by the model's reading. A reading whose quote is not in the posting is ignored. A role the
    rules put in the top group is never moved down by the model, only flagged."""
    if not reading or not quote_found(reading.get("quote", ""), job):
        return job
    job.reading = reading
    seniority = str(reading.get("seniority") or "")
    job.seniority = "" if seniority == "unstated" else seniority
    job.salary = str(reading.get("salary") or "").strip()
    job.summary = str(reading.get("summary") or "").strip()
    job.skills = [str(x) for x in reading.get("skills") or []]
    scope = reading_scope(reading)
    verdict = "office-required" if scope == "office" else SCOPE_VERDICT[scope]
    how = "" if reading["employment"] == "unstated" else ", " + reading["employment"].replace("_", " ")
    job.reasons = job.reasons + [f"model ({reading['basis']}{how}): \"{reading['quote']}\""]
    was = job.verdict
    if was == "europe-remote" and verdict != "europe-remote":
        job.verify = f"the model reads it as \"{VERDICTS_FOR(HOME)[verdict].lower()}\"; check the posting"
        return job
    job.verdict, job.where = verdict, _reading_where(reading)
    if verdict == "europe-remote" and was == "country-remote":
        job.verify = "rules and model disagree; check the posting"
    elif verdict == "europe-remote" and reading["basis"] == "implied":
        job.verify = "inferred by the model, not stated outright; check the posting"
    return job


# --------------------------------------------------------------------------- public placement (website)

# The website's groups, in display order. Unlike the verdicts, they never depend on [home]: a role naming only
# Czechia is "specific countries" for everyone.
PUBLIC_GROUPS = {"worldwide": "Worldwide", "europe": "Europe-wide", "countries": "Specific countries",
                 "us": "US & Canada", "elsewhere": "Outside Europe & the US", "unclear": "Unclear"}
WORLDWIDE = re.compile(r"\bworldwide\b|\banywhere\b(?!\s+in\b)|anywhere in the world|\bglobal(ly)?\b")
EUROPE_WORD = re.compile(r"europe|european|\bemea\b|\beu\b")
_TAGS = {"wide", "home", "us", "elsewhere"}
_KIND_GROUP = {"worldwide": "worldwide", "europe_wide": "europe", "us_canada": "us", "other_region": "elsewhere",
               "unstated": "unclear"}


@contextmanager
def neutral_home():
    """Classify as if no place were home, then restore the configured home."""
    global HOME
    saved, HOME = HOME, Home(country="", places=())
    try:
        yield
    finally:
        HOME = saved


def _groups_of(scope: str, regions: set[str], worldwide: bool) -> list[str]:
    groups = {"europe-wide": ["worldwide" if worldwide else "europe"], "europe-multi": ["countries"],
              "europe-single": ["countries"], "us": ["us"], "elsewhere": ["elsewhere"]}.get(scope, ["unclear"])
    if "us" in regions and scope.startswith("europe"):
        groups.append("us")
    return groups


def _wide_kind(entry: str) -> str | None:
    """What a location entry's wide wording means: "europe" (Europe, EMEA, EU), "world" (anywhere, worldwide,
    global on its own), "local" (the same words next to a place: "Anywhere in the US", "Global HQ - London"),
    or None when the entry has no wide wording."""
    regions = entry_regions(entry)
    if "wide" not in regions:
        return None
    e = entry.lower()
    if EUROPE_WORD.search(e):
        return "europe"
    if regions - {"wide"} or not WORLDWIDE.search(e):
        return "local"
    return "world"


def _rule_groups(copy: Job, places: list[str]) -> list[str]:
    """The website's groups from the rules' scope, telling worldwide from Europe-wide and dropping a wide
    reading that rests only on "anywhere"/"global" next to a place."""
    regions = set(copy.regions)
    if copy.scope != "europe-wide":
        return _groups_of(copy.scope, regions, False)
    kinds = {k for p in places if (k := _wide_kind(p))}
    text_eu = any(r.startswith("description mentions") for r in copy.reasons)
    if any(r.startswith("description opens it beyond") for r in copy.reasons):
        return _groups_of("europe-wide", regions, True)   # open anywhere; a listed US office keeps it under US too
    if "world" in kinds:
        return _groups_of("europe-wide", regions, True)
    if "europe" in kinds or text_eu or not kinds:
        return _groups_of("europe-wide", regions, False)
    narrower = regions - {"wide"}                # only "Anywhere in the US"-style entries said wide
    return _groups_of(_scope_of(narrower), narrower, False)


def public_place(job: Job) -> tuple[list[str], list[str]]:
    """Where a role can be done from, for the website: (groups, European countries named), groups in PUBLIC_GROUPS
    order; ([], []) when the role is not remote. A usable model reading decides; otherwise the rules do."""
    with neutral_home():
        copy = classify(deepcopy(job))
        reading = job.reading if job.reading and quote_found(job.reading.get("quote", ""), job) else None
        if reading:
            kind = reading["where_kind"]
            if kind == "office_only":
                return [], []
            regions: set[str] = set()
            for p in [str(p) for p in reading.get("countries") or []]:
                regions |= entry_regions(p)
            if kind in _KIND_GROUP and not (regions - _TAGS):
                groups = [_KIND_GROUP[kind]] + (["us"] if "us" in regions and kind == "europe_wide" else [])
            elif regions:
                groups = _groups_of(_scope_of(regions), regions, False)
            else:
                groups = ["elsewhere"] if reading.get("countries") else ["unclear"]
        elif copy.verdict in ("office-required", "europe-onsite", "flag-only", "other"):
            return [], []
        else:
            regions = set(copy.regions)
            groups = _rule_groups(copy, split_locations(job.locations) + list(job.form))
    countries = sorted(c.title() for c in regions - _TAGS) if "countries" in groups else []
    return [g for g in PUBLIC_GROUPS if g in groups], countries


EXCERPT_CHARS = 400


def _excerpt(text: str, limit: int = EXCERPT_CHARS) -> str:
    flat = " ".join(text.split())
    if len(flat) <= limit:
        return flat
    cut = flat[:limit - 1].rsplit(" ", 1)[0]
    return cut + "…"


def _sentence_with(text: str, phrase: str, limit: int = 220) -> str:
    """The sentence of `text` that contains `phrase` (case-insensitive), whitespace collapsed, at most `limit`
    characters around the phrase; "" when the phrase is not there."""
    flat = " ".join(text.split())
    i = flat.lower().find(phrase.lower())
    if i < 0:
        return ""
    start = max(flat.rfind(c, 0, i) for c in ".!?") + 1
    ends = [j for c in ".!?" if (j := flat.find(c, i + len(phrase))) >= 0]
    end = min(ends) + 1 if ends else len(flat)
    start, end = max(start, i - limit // 2), min(end, i + len(phrase) + limit // 2)
    return flat[start:end].strip()


def _evidence(job: Job) -> str:
    """The words a visitor can check the placement against: the model's quote, else what the posting lists plus
    the sentence of the description the rules relied on (Europe wording, US-only wording)."""
    if job.reading and job.reading.get("quote"):
        return f"“{job.reading['quote']}”"
    parts = []
    if job.locations:
        parts.append("Listed as: " + "; ".join(job.locations))
    if job.form:
        parts.append("application form: " + "; ".join(job.form))
    said = [q for h in (world_hit(job.text) if any("opens it beyond" in r for r in job.reasons) else None,
                        _hit(US_ONLY_TXT, job.text), _hit(EUROPE_TXT, job.text.lower()))
            if h
            and (q := _sentence_with(job.text, h))]
    if said:
        parts.append("the posting says: " + " … ".join(f"“{q}”" for q in _dedupe(said)))
    out = "; ".join(parts)
    return out[:1].upper() + out[1:]


def board_id(ats: str, slug: str) -> str:
    """The board a role was read from, as the export records it ("ashby:proxima")."""
    return f"{ats}:{slug.lower()}"


def export_role(job: Job, first_seen: str, broad: bool, student: bool, seen: str = "") -> dict | None:
    """One role as the website shows it; None when the role is not remote. Nothing personal (fit, profile, notes).
    `seen` is the last day the role was on its board (default: first_seen)."""
    if not re.match(r"https?://", job.url, re.I):
        return None                          # the site links every role; only web addresses are safe to link
    groups, countries = public_place(job)
    if not groups:
        return None
    return {"key": job.key, "title": job.title.strip(), "company": job.shown, "url": job.url,
            "system": system_name(job.ats), "posted": job.posted, "first_seen": first_seen,
            "locations": list(job.locations), "groups": groups, "countries": countries,
            "evidence": _evidence(job), "summary": job.summary, "excerpt": _excerpt(job.text),
            "broad": broad, "student": student, "board": board_id(job.ats, job.slug or job.company),
            "seen": seen or first_seen}


def record_first_seen(state: dict, keys: list[str], today: date, keep_days: int = 60) -> None:
    """Remember the day each exported role was first and last seen; forget roles gone for more than keep_days."""
    seen = state.setdefault("first_seen", {})
    day = today.isoformat()
    for k in keys:
        seen.setdefault(k, {"first": day})["last"] = day
    cutoff = (today - timedelta(days=keep_days)).isoformat()
    for k in [k for k, v in seen.items() if not isinstance(v, dict) or v.get("last", "") < cutoff]:
        del seen[k]


CARRY_DAYS = 14


def export_jobs(roles: list[tuple[Job, bool, bool]], state: dict, today: date, generated: str,
                boards_read: int, previous: dict | None = None, read_today: set[str] | None = None) -> dict:
    """The website's jobs.json: every remote role, newest first, with counts per group. roles: (job, broad,
    student). Roles in `previous` (yesterday's jobs.json) whose board was not read today (rotation, throttling,
    a network error) are kept for up to CARRY_DAYS after they were last seen; a board read today speaks for
    itself, so its roles that are gone stay gone."""
    placed = [(j, b, s) for j, b, s in roles if public_place(j)[0]]
    record_first_seen(state, [j.key for j, _, _ in placed], today)
    seen = state["first_seen"]
    out = [r for j, b, s in placed if (r := export_role(j, seen[j.key]["first"], b, s, today.isoformat()))]
    keys, read_today = {r["key"] for r in out}, read_today or set()
    cutoff = (today - timedelta(days=CARRY_DAYS)).isoformat()
    for r in (previous or {}).get("roles", []):
        if (isinstance(r, dict) and r.get("key") not in keys and r.get("board") and r["board"] not in read_today
                and str(r.get("seen", "")) >= cutoff and str(r.get("url", "")).startswith(("http://", "https://"))):
            out.append(r)
            keys.add(r["key"])
    out.sort(key=lambda r: (r["first_seen"], r["posted"] or ""), reverse=True)
    counts = {g: sum(1 for r in out if g in r["groups"]) for g in PUBLIC_GROUPS}
    return {"generated": generated, "boards_read": boards_read, "counts": counts, "roles": out}


class Reader:
    """Reads roles with the model during a run: new roles only, once each (answers are kept in the state file).
    At most `cap` calls per run, counting failed ones; after MAX_STREAK failures in a row it stops asking for the
    rest of the run, and after MAX_FAILED failed attempts it gives up on a role. Without a client, or when a call
    fails, the rule verdict stands."""
    MAX_STREAK = 3
    MAX_FAILED = 3

    def __init__(self, state: dict, client, cap: int, today: date):
        self.readings = state.setdefault("readings", {})
        self.client, self.cap, self.today = client, cap, today
        self.read = self.calls = self.streak = 0
        self._unread: set[str] = set()

    @property
    def unread(self) -> int:
        return len(self._unread)

    def __call__(self, job: Job, new: bool) -> Job:
        if job.verdict not in READ_VERDICTS:
            return job
        cached = self.readings.get(job.key)
        cached = cached if isinstance(cached, dict) else {}
        if cached:
            cached["last"] = self.today.isoformat()       # still on its board: keep the entry (see prune_state)
        if (saved := usable_reading(cached)) is not None:
            return apply_reading(job, saved)
        failed = cached.get("failed", 0) if isinstance(cached.get("failed", 0), int) else 0
        if not new or not job.text.strip() or job.key in self._unread or failed >= self.MAX_FAILED:
            return job
        if self.client is None or self.calls >= self.cap or self.streak >= self.MAX_STREAK:
            self._unread.add(job.key)
            return job
        self.calls += 1
        answer = ask_model(job, self.client)
        if answer is None:
            self.streak += 1
            self.readings[job.key] = {"failed": failed + 1, "date": self.today.isoformat()}
            self._unread.add(job.key)
            return job
        self.streak = 0
        self.read += 1
        self.readings[job.key] = {**answer, "date": self.today.isoformat()}
        return apply_reading(job, answer)


def bio_connection(job: Job, patterns: list[re.Pattern]) -> list[str]:
    """Terms that tie a role to biology: any hit in the title or company name, or two different ones in the description."""
    def hits(s: str) -> list[str]:
        return list(dict.fromkeys(h for rx in patterns if (h := _hit(rx, s))))
    strong = hits(f"{job.title} {job.company}".lower())
    if strong:
        return strong
    weak = hits(job.text.lower())
    return weak[:3] if len(weak) >= 2 else []


# Language check. Stop words that are not also common English words, per language; the posting is taken
# to be in the language with the most hits (at least 4, and more than English has). Text in a non-Latin
# script (Cyrillic, Greek, Arabic, Hebrew, Indic, Thai, CJK) counts as another language straight away.
STOPWORDS = {
    "en": "the and of to with you we our will is are for as be your this that have".split(),
    "es": "los las del para con que una por nuestro nuestros somos su al como más experiencia trabajo".split(),
    "de": "der die das und mit für ist wir sie ein eine nicht auf den von werden bei auch oder uns".split(),
    "fr": "les des et une pour avec vous nous est dans du que sur nos vos sont être".split(),
    "cs": "pro že nebo jsme jsou naše který která kteří pozici pozice hledáme budete jako také ale nabízí týmu práci práce firma studenty".split(),
    "sk": "pre sme alebo ktorý ktorá hľadáme pozícia tím aj práca".split(),
    "nl": "het een van voor met wij ons zijn wordt bij ook naar jij".split(),
    "it": "il che per della nel siamo sono delle degli come alla anche".split(),
    "pt": "os uma não são também você seu nós".split(),
    "pl": "jest dla nasz oraz się lub będzie przez naszym".split(),
    "sv": "och att som för med på är vi ett inte av till vår dig".split(),
    "da": "og ikke vores også kan skal til af jeg er vi med som".split(),
    "fi": "ja että kanssa meidän olet sinun tai myös työ tehtävä sekä".split(),
    "hu": "és egy hogy vagy csapat munka keresünk számára nem van".split(),
    "ro": "și pentru este care din sau echipa căutăm noi într".split(),
    "hr": "tražimo koji koja ili smo našem posao radno iskustvo zaposlenje".split(),
    "ca": "amb també equip treballar nostre som els".split(),
    "tr": "ve bir için ile olarak olan takım arıyoruz".split(),
}
NON_LATIN = re.compile(r"[\u0370-\u03ff\u0400-\u052f\u0590-\u05ff\u0600-\u06ff\u0900-\u0dff\u0e00-\u0e7f"
                       r"\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
LANGUAGE_NAMES = {
    "en": ["english"], "es": ["spanish", "español", "castellano"],
    "de": ["german", "deutsch", "deutsche sprache", "swiss german"], "fr": ["french", "français", "francais"],
    "cs": ["czech", "čeština", "česky"], "sk": ["slovak", "slovenčina", "slovensky"], "nl": ["dutch", "nederlands", "flemish"],
    "it": ["italian", "italiano"], "pt": ["portuguese", "português"], "pl": ["polish", "polski"],
    "sv": ["swedish", "svenska"], "da": ["danish", "dansk"], "no": ["norwegian", "norsk"], "fi": ["finnish", "suomi"],
    "is": ["icelandic"], "hu": ["hungarian", "magyar"], "ro": ["romanian", "română"], "bg": ["bulgarian"],
    "el": ["greek"], "hr": ["croatian", "hrvatski"], "sr": ["serbian"], "sl": ["slovene", "slovenian"],
    "lt": ["lithuanian"], "lv": ["latvian"], "et": ["estonian"], "ca": ["catalan", "català"], "eu": ["basque"],
    "ru": ["russian"], "uk": ["ukrainian"], "tr": ["turkish", "türkçe"], "ar": ["arabic"], "he": ["hebrew"],
    "fa": ["persian", "farsi"], "hi": ["hindi"], "ur": ["urdu"], "bn": ["bengali"], "zh": ["chinese", "mandarin", "cantonese"],
    "ja": ["japanese"], "ko": ["korean"], "vi": ["vietnamese"], "th": ["thai"], "id": ["indonesian"], "ms": ["malay"],
}
LANG_REQUIRED = re.compile(r"required|must|mandatory|fluent|fluency|native|proficien|speaker|speaking|"
                           r"business[- ]level|\bc1\b|\bc2\b|fließend|kenntnisse|erforderlich|vorausgesetzt|exigé|obligatoire|"
                           r"obligatorio|imprescindible|excellent command")
LANG_OPTIONAL = re.compile(r"\bplus\b|nice to have|advantage|bonus|preferred|\basset\b|desirable|beneficial")
WORD = re.compile(r"[^\W\d_]+")


def language_ok(job: Job, allowed: set[str]) -> bool:
    """False if the posting is written in a language outside `allowed`, or asks for one as a requirement."""
    text = f"{job.title}. {job.text}".lower()
    words = WORD.findall(text)
    if len(NON_LATIN.findall(text)) >= 0.2 * max(1, sum(len(w) for w in words)):
        return False
    scores = {lang: sum(1 for w in words if w in set(stop)) for lang, stop in STOPWORDS.items()}
    best = max(scores, key=scores.get)
    if best not in allowed and scores[best] >= 4 and scores[best] > scores["en"]:
        return False
    banned = [name for lang, names in LANGUAGE_NAMES.items() if lang not in allowed for name in names]
    named = re.compile(r"\b(" + "|".join(re.escape(n) for n in banned) + r")\b")
    for clause in re.split(r"[.;\n•]+", text):
        if named.search(clause) and LANG_REQUIRED.search(clause) and not LANG_OPTIONAL.search(clause):
            return False
    return True


def student_roles(jobs, cfg: dict, bio_hints: list[re.Pattern], judge=None) -> list[Job]:
    """Student, internship and junior roles that fit the profile in [students] and are open across Europe.

    A role needs a student- or junior-type title (and none of the excluded words), a topic from the profile in the
    title or a bio connection, and an accepted verdict; on-site roles also count when the location matches
    `local`."""
    def rx(key: str) -> list[re.Pattern]:
        return [re.compile(p, re.I) for p in cfg.get(key, [])]
    titles, excluded, topics = rx("titles"), rx("exclude"), rx("topics")
    verdicts = set(cfg.get("verdicts", ["europe-remote", "remote-unclear"]))
    local = re.compile(cfg["local"], re.I) if cfg.get("local") else None
    languages = set(cfg.get("languages", []))
    blocked = [re.compile(p, re.I) for p in cfg.get("exclude_text", [])]
    out = []
    for j in jobs:
        if not any(r.search(j.title) for r in titles) or any(r.search(j.title) for r in excluded):
            continue
        hits = list(dict.fromkeys(h for r in topics if (h := _hit(r, j.title.lower()))))
        bio = bio_connection(j, bio_hints) if bio_hints else []
        if not hits and not bio:
            continue
        if languages and not language_ok(j, languages):
            continue
        if any(r.search(f"{j.title} {j.text}") for r in blocked):
            continue
        classify(j)
        if judge:
            judge(j)
        loc = " | ".join(j.locations)
        near = j.verdict == "europe-onsite" and local and local.search(loc)
        if not (j.verdict in verdicts or near):
            continue
        # Remote across Europe: the posting must name Europe/EU/EMEA (or Czechia, or anywhere), not just
        # some other single country such as "Remote, Germany".
        if not near and j.scope != "europe-wide" and not (j.reading and j.verdict == "europe-remote"):
            continue
        j.profile, j.bio = hits, bio
        out.append(j)
    return out


# --------------------------------------------------------------------------- fit to a profile

@dataclass
class Profile:
    """What the user is looking for ([profile] in companies.toml). Orders roles inside each group; never filters."""
    want: list[re.Pattern]
    avoid: list[re.Pattern]
    levels: set[str]


def load_profile(cfg: dict) -> Profile | None:
    """The [profile] block, or None without one. A pattern that does not compile is named in the error."""
    p = cfg.get("profile")
    if p is None:
        return None

    def compile_all(key: str) -> list[re.Pattern]:
        out = []
        for entry in p.get(key, []):
            try:
                rx = re.compile(entry, re.I)
            except re.error as e:
                raise ValueError(f"[profile] {key} entry {entry!r} is not a valid pattern: {e}") from None
            # "c++" compiles (a possessive quantifier since Python 3.11) but matches any "c"; "x*" matches nothing
            # at all. Either would quietly score almost every role, so both stop the run.
            if rx.search("") or re.search(r"(?<!\\)[+*?}]\+", entry):
                hint = re.sub(r"([+*?])", r"\\\1", entry)
                raise ValueError(f"[profile] {key} entry {entry!r} matches almost anything; "
                                 f"escape special characters, e.g. {hint!r}")
            out.append(rx)
        return out

    return Profile(compile_all("want"), compile_all("avoid"), {str(x) for x in p.get("levels", [])})


def fit(job: Job, profile: Profile, strict: bool, levels: bool = True) -> tuple[int, list[str]]:
    """A plain, explainable score: +3 for a strict title match; +2 per wanted pattern in the title (at most +4) and
    +1 per wanted pattern found only in the text or skills (at most +3); +1 for a wanted level, -2 for a stated
    level that isn't (levels=False leaves the level out, as for student roles); -3 for an unwanted pattern in the
    title. Returns the score and the reasons, in that order."""
    score, why = 0, []
    if strict:
        score += 3; why.append("title match")
    in_title = in_text = 0
    body = job.text + "\n" + "\n".join(job.skills)
    for rx in profile.want:
        if m := rx.search(job.title):
            in_title += 1; why.append(m.group(0).lower())
        elif m := rx.search(body):
            in_text += 1; why.append(m.group(0).lower())
    score += min(2 * in_title, 4) + min(in_text, 3)
    if job.seniority and levels:
        if job.seniority in profile.levels:
            score += 1; why.append(job.seniority)
        else:
            score -= 2; why.append(f"level: {job.seniority}")
    for rx in profile.avoid:
        if m := rx.search(job.title):
            score -= 3; why.append(f"avoid: {m.group(0).lower()}")
            break
    return score, why


def title_matches(title: str, include: list[str], exclude: list[str]) -> bool:
    t = title.lower()
    return any(re.search(p, t) for p in include) and not any(re.search(p, t) for p in exclude)


# --------------------------------------------------------------------------- state + report

def load_state(path: Path) -> dict:
    if path.exists():
        s = json.loads(path.read_text())
    else:
        s = {}
    s.setdefault("seen", {})
    s.setdefault("resolved", {})
    s.setdefault("readings", {})
    s.setdefault("forms", {})
    return s


def prune_state(state: dict, today: date, days: int = 60) -> int:
    """Drop saved model readings and form lookups not used for `days` days (the role has left its board), and
    return how many. An entry's age is its `last` use, or its `date` when it has never been used since."""
    dropped = 0
    for section in ("readings", "forms"):
        entries = state.get(section)
        if not isinstance(entries, dict):
            continue
        for key, entry in list(entries.items()):
            try:
                used = date.fromisoformat(entry.get("last") or entry["date"])
            except (AttributeError, KeyError, TypeError, ValueError):
                used = None                                # unreadable: drop it; the role is read again if needed
            if used is None or (today - used).days > days:
                del entries[key]
                dropped += 1
    return dropped


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=1, sort_keys=True))


# --------------------------------------------------------------------------- website scanning

_SLUG = r"([A-Za-z0-9][A-Za-z0-9._-]*)"
# Order matters: EU hosts before their US counterparts.
HTML_BOARD_PATTERNS = [
    ("ashby", r"jobs\.ashbyhq\.com/" + _SLUG),
    ("ashby", r"api\.ashbyhq\.com/posting-api/job-board/" + _SLUG),
    ("greenhouse_eu", r"(?:boards|job-boards)\.eu\.greenhouse\.io/(?:embed/job_board(?:/js)?\?for=)?" + _SLUG),
    ("greenhouse_eu", r"boards-api\.eu\.greenhouse\.io/v1/boards/" + _SLUG),
    ("greenhouse", r"(?:boards|job-boards)\.greenhouse\.io/(?:embed/job_board(?:/js)?\?for=)?" + _SLUG),
    ("greenhouse", r"boards-api\.greenhouse\.io/v1/boards/" + _SLUG),
    ("lever_eu", r"jobs\.eu\.lever\.co/" + _SLUG),
    ("lever", r"jobs\.lever\.co/" + _SLUG),
    ("lever", r"api\.lever\.co/v0/postings/" + _SLUG),
    ("workable", r"apply\.workable\.com/" + _SLUG),
    ("workable", r"//([a-z0-9-]+)\.workable\.com"),
    ("smartrecruiters", r"(?:jobs|careers)\.smartrecruiters\.com/" + _SLUG),
    ("recruitee", r"//([a-z0-9-]+)\.recruitee\.com"),
    ("personio_com", r"//([a-z0-9-]+)\.jobs\.personio\.com"),
    ("personio", r"//([a-z0-9-]+)\.jobs\.personio\.de"),
    ("teamtailor", r"//([a-z0-9-]+)\.teamtailor\.com"),
    # host label, data centre and site; an optional locale ("en-US") comes before the site
    ("workday", r"//([a-z0-9-]+)\.(wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[a-z]{2}/)?([A-Za-z0-9_-]+)"),
]
CAREERS_WORDS = re.compile(r"career|jobs?\b|join|work-with-us|work-at|vacanc|open-?positions|opportunit|hiring|stellen",
                           re.I)


def scan_html(html: str) -> list[tuple[str, str]]:
    """Job-board links in a page, most frequent first, as (ats, slug)."""
    html = html.replace("\\/", "/")  # links inside escaped JSON
    counts: dict[tuple[str, str], int] = {}
    for ats, rx in HTML_BOARD_PATTERNS:
        for m in re.finditer(rx, html, re.I):
            if ats == "workday":
                tenant, dc, site = m.groups()
                if site.lower() not in ("wday", "job", "jobs"):
                    key = (ats, f"{tenant.lower()}.{dc.lower()}.myworkdayjobs.com/{tenant.lower()}/{site}")
                    counts[key] = counts.get(key, 0) + 1
                continue
            slug = m.group(1).rstrip(".")
            if slug.lower() in NOT_SLUGS or slug.lower() in ("eu", "boards") or not SLUG_OK.match(slug):
                continue
            key = (ats, slug)
            counts[key] = counts.get(key, 0) + 1
    return sorted(counts, key=lambda k: -counts[k])


def careers_links(html: str, page_url: str) -> list[str]:
    """Links on a page that look like a careers page on the same site."""
    host = urllib.parse.urlparse(page_url).netloc.lower().removeprefix("www.")
    out = []
    for href in re.findall(r"""href=["']([^"'#]+)["']""", html, re.I):
        url = urllib.parse.urljoin(page_url, html_unescape(href))
        u = urllib.parse.urlparse(url)
        if u.scheme in ("http", "https") and u.netloc.lower().removeprefix("www.").endswith(host) \
                and CAREERS_WORDS.search(u.path):
            out.append(url.split("?")[0])
    return list(dict.fromkeys(out))


def html_unescape(s: str) -> str:
    return html.unescape(s)


def find_boards_on_website(website: str, fetch=fetch_text, max_pages: int = 5) -> list[tuple[str, str]]:
    """Look for job-board links on a company's homepage, then its careers pages."""
    base = website if re.match(r"https?://", website) else "https://" + website
    queue, seen = [base], set()
    while queue and len(seen) < max_pages:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        try:
            page = fetch(url)
        except Exception:
            page = None
        if not page:
            continue
        boards = scan_html(page)
        if boards:
            return boards
        if url == base:  # from the homepage, follow careers links, then common paths
            queue += careers_links(page, url)[:3]
            queue += [urllib.parse.urljoin(base, p) for p in ("/careers", "/jobs")]
    return []


# Job systems jobwatch can't read, recognised by host name on a careers page (see explain_unresolved).
OTHER_SYSTEMS = [("icims", r"\bicims\.com"), ("bamboohr", r"\bbamboohr\.com"), ("jobvite", r"\bjobvite\.com"),
                 ("breezy", r"\bbreezy\.hr"), ("rippling", r"\brippling\.com"), ("pinpoint", r"\bpinpointhq\.com"),
                 ("smartrecruiters", r"\bsmartrecruiters\.com"), ("workday", r"\bmyworkdayjobs\.com"),
                 ("teamtailor", r"\bteamtailor\.com")]


def explain_unresolved(companies: list[dict], state: dict, fetch=fetch_text) -> list[tuple[str, str]]:
    """Why each named company has no job board on record: (company, reason), in config order. Walks the website
    the way find_boards_on_website does (homepage, up to three careers links, then /careers and /jobs)."""
    resolved = state.get("resolved", {})
    todo = [c for c in companies if not (c.get("ats") and c.get("slug"))
            and not (resolved.get(c["name"]) or {}).get("ats")]

    def reason(c: dict) -> str:
        website = c.get("website")
        if not website:
            return "no website in the config"
        base = website if re.match(r"https?://", website) else "https://" + website
        queue, seen, careers_found = [base], set(), False
        while queue and len(seen) < 5:
            url = queue.pop(0)
            if url in seen:
                continue
            seen.add(url)
            try:
                page = fetch(url)
            except Exception:
                page = None
            if not page:
                if url == base:
                    return "website did not answer"
                continue
            careers_found = careers_found or url != base
            for name, rx in OTHER_SYSTEMS:
                if re.search(rx, page, re.I):
                    return f"careers page uses {name}"
            if boards := scan_html(page):
                return f"careers page uses {boards[0][0]}"      # a supported system whose board did not answer
            if url == base:
                queue += careers_links(page, url)[:3]
                queue += [urllib.parse.urljoin(base, p) for p in ("/careers", "/jobs")]
        return "careers page has no known job system" if careers_found else "no careers page found"

    with ThreadPoolExecutor(max_workers=8) as ex:
        return list(zip((c["name"] for c in todo), ex.map(reason, todo)))


def resolve_from_website(name: str, website: str, fetch=fetch_text, post=None) -> dict | None:
    """First job-board link on the website that is a real board."""
    for ats, slug in find_boards_on_website(website, fetch):
        if ats == "workday":                # no list to load: a search with no words checks the site answers
            try:
                jobs = fetch_workday(name, slug, [""], post, max_pages=1)
            except Exception:
                continue
            return {"ats": ats, "slug": slug, "n_jobs": len(jobs), "sample": [j.title for j in jobs[:3]],
                    "confident": True, "exact": True, "via": "website"}
        try:
            data = load_board(ats, slug, fetch)
        except Exception:
            continue
        if is_board(ats, data):
            jobs = PARSERS[ats](name, data, ats, slug)
            return {"ats": ats, "slug": slug, "n_jobs": len(jobs), "sample": [j.title for j in jobs[:3]],
                    "confident": True, "exact": True, "via": "website"}
    return None


def _detect(c: dict, fetch, known) -> tuple[dict | None, Exception | None]:
    """Find one company's board: website first, then name guessing."""
    found = resolve_from_website(c["name"], c["website"], fetch) if c.get("website") else None
    try:
        return found or probe(c["name"], fetch, known), None
    except ConnectionError as e:
        return None, e


def _n(count: int, word: str) -> str:
    plural = {"company": "companies", "board": "boards"}.get(word, word + "s")
    return f"{count} {word if count == 1 else plural}"


def _names(names: list[str], limit: int = 25) -> str:
    shown = ", ".join(names[:limit])
    return shown + (f" and {len(names) - limit} more" if len(names) > limit else "")


def resolve_boards(companies: list[dict], state: dict, today: date, fetch=fetch_text, known=frozenset(),
                   workers: int = 8, limit: int = DETECT_PER_RUN):
    """Return [(name, ats, slug)] plus a few summary notes about board detection. At most `limit` companies are
    detected per run (never-checked ones first, then the longest unchecked); the rest wait for later runs."""
    boards, to_detect = [], []
    for c in companies:
        name = c["name"]
        if c.get("ats") and c.get("slug"):
            boards.append((name, c["ats"], c["slug"]))
            continue
        cached = state["resolved"].get(name)
        stale = cached and cached.get("ats") is None and (
            today - date.fromisoformat(cached["checked"]) >= timedelta(days=REPROBE_AFTER_DAYS))
        if not cached or stale:
            to_detect.append(c)
        elif cached.get("ats"):
            boards.append((name, cached["ats"], cached["slug"]))

    # Name guessing sends dozens of requests per company to every job system; checking every company at once made
    # Workable and Personio answer 429 before the boards themselves were read.
    to_detect.sort(key=lambda c: (c["name"] in state["resolved"], state["resolved"].get(c["name"], {}).get("checked", "")))
    to_detect, waiting = to_detect[:max(0, limit)], len(to_detect) - max(0, limit)
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        results = list(ex.map(lambda c: _detect(c, fetch, known), to_detect))

    via_site, guessed, unreachable, missing = [], [], [], []
    for c, (found, err) in zip(to_detect, results):
        name = c["name"]
        if err is not None:
            unreachable.append(name)
            continue
        state["resolved"][name] = ({**found, "checked": today.isoformat()} if found
                                   else {"ats": None, "checked": today.isoformat()})
        if not found:
            missing.append(name)
            continue
        boards.append((name, found["ats"], found["slug"]))
        if found.get("via") == "website":
            via_site.append(f"{name} → {found['ats']}/{found['slug']}")
        else:  # guesses can hit a different company with the same name: show evidence
            flag = "" if found["confident"] else " (empty board)"
            if not found.get("exact", True):
                flag += f" ⚠ shortened name '{found['slug']}', may be a different company"
            site = " (its website had no job-board link)" if c.get("website") else ""
            guessed.append(f"**{name}** → {found['ats']}/{found['slug']}{site}, "
                           f"{found['n_jobs']} jobs, e.g. {found['sample']}{flag}")

    notes = []
    if via_site:
        notes.append(f"Found {_n(len(via_site), 'job board')} via company websites: {_names(via_site)}.")
    if guessed:
        notes.append(f"Found {_n(len(guessed), 'job board')} by guessing from the name; check the sample titles "
                     f"belong to the right company, then pin ats + slug:")
        notes += guessed
    if missing:
        notes.append(f"No public job board found for {_n(len(missing), 'company')} (retried weekly; often Workday "
                     f"or a custom careers page): {_names(missing)}.")
    if unreachable:
        notes.append(f"Could not reach job boards for {_n(len(unreachable), 'company')}; will retry next run: "
                     f"{_names(unreachable)}.")
    if waiting > 0:
        notes.append(f"{_n(waiting, 'company')} {'waits' if waiting == 1 else 'wait'} for board detection on a later "
                     f"run (at most {limit} per run, so the job systems are not flooded with guesses).")
    return boards, notes


# --------------------------------------------------------------------------- discovery (Common Crawl)

CC_COLLINFO = "https://index.commoncrawl.org/collinfo.json"
CC_TIMEOUT = 90

# (ats, Common Crawl URL pattern, regex capturing the board slug)
DISCOVERY_SOURCES = [
    ("ashby", "jobs.ashbyhq.com/*", r"^https?://jobs\.ashbyhq\.com/([^/?#]+)"),
    ("greenhouse", "boards.greenhouse.io/*",
     r"^https?://boards\.greenhouse\.io/(?:embed/job_board\?for=)?([^/?#&]+)"),
    ("greenhouse", "job-boards.greenhouse.io/*",
     r"^https?://job-boards\.greenhouse\.io/(?:embed/job_board\?for=)?([^/?#&]+)"),
    ("greenhouse_eu", "job-boards.eu.greenhouse.io/*",
     r"^https?://job-boards\.eu\.greenhouse\.io/(?:embed/job_board\?for=)?([^/?#&]+)"),
    ("lever", "jobs.lever.co/*", r"^https?://jobs\.lever\.co/([^/?#]+)"),
    ("lever_eu", "jobs.eu.lever.co/*", r"^https?://jobs\.eu\.lever\.co/([^/?#]+)"),
    ("workable", "apply.workable.com/*", r"^https?://apply\.workable\.com/([^/?#]+)"),
    ("recruitee", "*.recruitee.com", r"^https?://([a-z0-9-]+)\.recruitee\.com"),
    ("personio", "*.jobs.personio.de", r"^https?://([a-z0-9-]+)\.jobs\.personio\.de"),
    ("personio_com", "*.jobs.personio.com", r"^https?://([a-z0-9-]+)\.jobs\.personio\.com"),
]
# SmartRecruiters is left out: it answers for any slug, so junk slugs could never be pruned.
NOT_SLUGS = {"embed", "api", "j", "www", "app", "apply", "careers", "jobs", "static", "assets", "cdn",
             "favicon.ico", "robots.txt", "sitemap.xml", "posting-api", "login", "signup", "help", "support"}
SLUG_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")


def extract_slug(regex: str, url: str) -> str | None:
    m = re.match(regex, url, re.I)
    if not m:
        return None
    slug = urllib.parse.unquote(m.group(1)).strip()
    if slug.lower() in NOT_SLUGS or not SLUG_OK.match(slug):
        return None
    return slug


def fetch_patient(url: str, tries: int = 4, sleep=time.sleep) -> str | None:
    """Common Crawl's index is slow and sometimes answers 503: retry with backoff."""
    for i in range(tries):
        try:
            return fetch_text(url, timeout=CC_TIMEOUT)
        except (urllib.error.URLError, Throttled, TimeoutError, ConnectionError):
            if i == tries - 1:
                raise
            sleep(5 * 2 ** i)


def cc_urls(cdx_api: str, pattern: str, fetch, max_pages: int):
    q = f"{cdx_api}?url={urllib.parse.quote(pattern, safe='*/.')}&output=json&fl=url"
    meta = fetch(q + "&showNumPages=true")
    if not meta:
        return
    try:
        pages = int(json.loads(meta).get("pages", 0))
    except (json.JSONDecodeError, AttributeError, ValueError):
        return
    for p in range(min(pages, max_pages)):
        body = fetch(f"{q}&page={p}")
        for line in (body or "").splitlines():
            try:
                yield json.loads(line)["url"]
            except (json.JSONDecodeError, KeyError, TypeError):
                continue


def load_discovered(path: Path) -> dict:
    d = json.loads(path.read_text()) if path.exists() else {}
    d.setdefault("updated", None)
    d.setdefault("boards", {})
    return d


def discover(path: Path, crawls: int = 2, max_pages: int = 100, fetch=fetch_patient,
             today: date | None = None, log=print) -> dict:
    """Find job boards in the newest Common Crawl indexes and merge them into `path`."""
    today = today or date.today()
    store = load_discovered(path)
    collinfo = json.loads(fetch(CC_COLLINFO) or "[]")
    apis = [c["cdx-api"] for c in collinfo[:crawls]]
    log(f"Using crawls: {', '.join(c['id'] for c in collinfo[:crawls])}")
    for ats, pattern, rx in DISCOVERY_SOURCES:
        slugs: dict[str, str] = {}
        for api in apis:
            try:
                for url in cc_urls(api, pattern, fetch, max_pages):
                    if (s := extract_slug(rx, url)):
                        slugs.setdefault(s.lower(), s)
            except Exception as e:  # one failing pattern shouldn't lose the rest
                log(f"  {pattern} in {api}: {e}")
        new = 0
        for low, s in slugs.items():
            key = f"{ats}:{low}"
            if key not in store["boards"]:
                store["boards"][key] = {"ats": ats, "slug": s, "first_seen": today.isoformat()}
                new += 1
        log(f"{ats:<15} {pattern:<28} {len(slugs):>6} slugs, {new:>6} new")
    store["updated"] = today.isoformat()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(store, indent=1, sort_keys=True))
    live = sum(1 for b in store["boards"].values() if not b.get("dead"))
    log(f"{live} live boards in {path}")
    return store


# --------------------------------------------------------------------------- VC portfolio boards (Getro)

NEXT_DATA = re.compile(r'<script[^>]+id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
GETRO_PAGE_SIZE = 20


def canon_url(url: str) -> str:
    """Comparable form of a job URL: no query string, fragment or trailing slash."""
    u = urllib.parse.urlparse(url.strip())
    return f"{u.scheme.lower()}://{u.netloc.lower()}{u.path.rstrip('/')}"


def _find_job_list(obj, depth: int = 0):
    """Fallback when the page layout changes: first list of dicts that look like jobs."""
    if depth > 10:
        return None
    if isinstance(obj, list) and obj and isinstance(obj[0], dict) and "title" in obj[0] \
            and ("organization" in obj[0] or "url" in obj[0]):
        return obj
    children = obj.values() if isinstance(obj, dict) else obj if isinstance(obj, list) else []
    for v in children:
        if (found := _find_job_list(v, depth + 1)) is not None:
            return found
    return None


def _getro_date(v) -> str:
    if isinstance(v, (int, float)) and v > 0:
        return datetime.fromtimestamp(v / 1000 if v > 1e12 else v, tz=timezone.utc).date().isoformat()
    return str(v or "")[:10]


def parse_getro_page(page: str | None, board_id: str, base: str) -> list[Job] | None:
    """Jobs on one Getro board page; None if the page isn't a Getro (Next.js) board."""
    m = NEXT_DATA.search(page or "")
    if not m:
        return None
    try:
        data = json.loads(m.group(1))
    except json.JSONDecodeError:
        return None
    try:
        found = data["props"]["pageProps"]["initialState"]["jobs"]["found"]
    except (KeyError, TypeError):
        found = _find_job_list(data) or []
    jobs = []
    for it in found:
        if not isinstance(it, dict):
            continue
        org = it.get("organization") or {}
        title, url = (it.get("title") or "").strip(), (it.get("url") or "").strip()
        if not title or not url:
            continue
        url = urllib.parse.urljoin(base + "/", url)
        locs = [l if isinstance(l, str) else (l.get("name") or l.get("label") or "")
                for l in (it.get("locations") or []) if l]
        remote = True if (it.get("workMode") or it.get("work_mode") or "").lower() == "remote" else None
        jobs.append(Job(org.get("name") or "unknown company", f"getro:{board_id}", canon_url(url), title,
                        _dedupe(locs), remote, url, "", _getro_date(it.get("createdAt") or it.get("created_at"))))
    return jobs


def fetch_getro_board(board: dict, keywords: list[str], fetch=fetch_text, max_pages: int = 3) -> list[Job]:
    """Keyword searches on a Getro portfolio board (the board does the searching)."""
    base = board["url"].rstrip("/")
    jobs: dict[str, Job] = {}
    for i, kw in enumerate(keywords):
        for page in range(1, max_pages + 1):
            url = f"{base}/jobs?q={urllib.parse.quote_plus(kw)}" + (f"&page={page}" if page > 1 else "")
            page_html = fetch(url)
            got = parse_getro_page(page_html, board["id"], base)
            if got is None:
                if i == 0 and page == 1:
                    raise LookupError("page not found" if page_html is None
                                      else "doesn't look like a Getro board (no embedded job data)")
                break
            new = [j for j in got if j.id not in jobs]
            jobs.update((j.id, j) for j in got)
            if len(got) < GETRO_PAGE_SIZE or not new:
                break
    return list(jobs.values())


def board_from_job_url(url: str) -> tuple[str, str] | None:
    """The job board a job link points to, e.g. jobs.ashbyhq.com/acme/123 -> ("ashby", "acme")."""
    found = scan_html(url)
    return found[0] if found else None


# --------------------------------------------------------------------------- YC company import

YC_ALL = "https://yc-oss.github.io/api/companies/all.json"
YC_TAGS = {"biotech", "biotechnology", "therapeutics", "ai-powered drug discovery", "drug discovery",
           "synthetic biology", "diagnostics", "genomics", "gene therapy", "cell therapy", "crispr",
           "genetic engineering", "drug delivery", "computational biology", "bioinformatics", "proteomics",
           "precision medicine", "single-cell", "protein design"}
YC_SUBINDUSTRIES = {"healthcare -> therapeutics", "healthcare -> drug discovery and delivery",
                    "healthcare -> diagnostics", "healthcare -> industrial bio"}


def _domain(url: str | None) -> str:
    host = urllib.parse.urlparse(url if url and "//" in url else f"https://{url or ''}").netloc.lower()
    return host.removeprefix("www.")


def yc_relevant(c: dict) -> bool:
    if (c.get("status") or "").lower() != "active" or not c.get("website"):
        return False
    tags = {t.lower() for t in (c.get("tags") or [])}
    return bool(tags & YC_TAGS) or (c.get("subindustry") or "").lower() in YC_SUBINDUSTRIES


def write_yc_companies(companies: list[dict], out: Path, exclude_names=(), exclude_domains=(),
                       today: date | None = None) -> int:
    """Write relevant YC companies as [[company]] entries; returns how many."""
    today = today or date.today()
    names, domains = {n.lower() for n in exclude_names}, set(exclude_domains)
    picked = []
    for c in sorted(companies, key=lambda c: c.get("name", "").lower()):
        if yc_relevant(c) and c["name"].lower() not in names and _domain(c["website"]) not in domains:
            names.add(c["name"].lower())
            domains.add(_domain(c["website"]))
            picked.append(c)
    lines = [f"# generated: {today.isoformat()} by `python jobwatch.py import-yc` from the open yc-oss",
             "# dataset of Y Combinator's directory. Regenerated monthly; edit companies.toml instead.", ""]
    for c in picked:
        note = (c.get("one_liner") or "").replace("\n", " ")[:90]
        lines += [f"# YC {c.get('batch', '')}: {note}", "[[company]]",
                  f"name = {json.dumps(c['name'], ensure_ascii=False)}",
                  f"website = {json.dumps(c['website'], ensure_ascii=False)}", ""]
    out.write_text("\n".join(lines))
    return len(picked)


def generated_date(path: Path) -> date | None:
    if not path.exists():
        return None
    m = re.match(r"# generated: (\d{4}-\d{2}-\d{2})", path.read_text()[:200])
    return date.fromisoformat(m.group(1)) if m else None


def load_companies(cfg: dict, config_dir: Path) -> list[dict]:
    """companies.toml entries plus any extra company files, deduplicated (companies.toml wins)."""
    companies = list(cfg.get("company", []))
    names = {c["name"].lower() for c in companies}
    domains = {_domain(c["website"]) for c in companies if c.get("website")}
    for f in cfg.get("sources", {}).get("company_files", []):
        p = Path(f) if Path(f).is_absolute() else config_dir / f
        if not p.exists():
            continue
        for c in tomllib.loads(p.read_text()).get("company", []):
            d = _domain(c.get("website"))
            if c["name"].lower() in names or (d and d in domains):
                continue
            names.add(c["name"].lower())
            if d:
                domains.add(d)
            companies.append(c)
    return companies


# --------------------------------------------------------------------------- run

def board_is_gone(ats: str, e: Exception) -> bool:
    """404 / not-a-board. A name that does not resolve is not proof: the subdomain-based systems (Recruitee,
    Personio) answer DNS for any company name, so a lookup failure means the network is down."""
    return isinstance(e, LookupError)


# Boards per run and seconds between requests for discovered boards of systems that throttle; measured in
# docs/coverage-notes.md and overridable under [discovery.budget] and [discovery.interval]. Others are unlimited.
DISCOVERY_BUDGET: dict[str, int] = {"workable": 1200, "recruitee": 1100, "greenhouse": 600, "greenhouse_eu": 250}
DISCOVERY_INTERVAL: dict[str, float] = {"workable": 2.5, "recruitee": 1.25, "personio": 1.0, "personio_com": 1.0}
SYSTEM_NAMES = {"ashby": "Ashby", "greenhouse": "Greenhouse", "greenhouse_eu": "Greenhouse EU", "lever": "Lever",
                "lever_eu": "Lever EU", "smartrecruiters": "SmartRecruiters", "workable": "Workable",
                "recruitee": "Recruitee", "personio": "Personio", "personio_com": "Personio (.com)",
                "workday": "Workday", "phenom": "Phenom", "teamtailor": "Teamtailor"}


def system_name(ats: str) -> str:
    return SYSTEM_NAMES.get(ats, ats.replace("_", " ").title())


def plan_discovered(boards: dict[str, dict], budgets: dict[str, int],
                    today: date) -> tuple[list[tuple[str, str, str]], dict[str, int]]:
    """Which discovered boards to read this run, in order, and how many wait per system. Systems with a budget
    get at most that many boards: first those that have had a matching role (most recent first), then those never
    read, then the longest unread. So every board comes round in turn instead of the same ones each day."""
    by_ats: dict[str, list[dict]] = {}
    for b in boards.values():
        if not b.get("dead"):
            by_ats.setdefault(b["ats"], []).append(b)
    todo, skipped = [], {}
    for ats, bs in by_ats.items():
        hits = sorted((b for b in bs if b.get("hit")), key=lambda b: b["hit"], reverse=True)
        fresh = [b for b in bs if not b.get("hit") and not b.get("checked")]
        rest = sorted((b for b in bs if not b.get("hit") and b.get("checked")), key=lambda b: b["checked"])
        ordered = hits + fresh + rest
        budget = budgets.get(ats)
        if budget is not None and len(ordered) > budget:
            skipped[ats] = len(ordered) - budget
            ordered = ordered[:budget]
        todo += [(b["slug"], ats, b["slug"]) for b in ordered]
    return todo, skipped


def throttle_key(ats: str, slug: str) -> str:
    """What a 429 stops: the whole system, except where each company has its own host (Workday tenants, Teamtailor
    sites on their own domain), where only that host is stopped."""
    if ats in ("workday", "phenom"):
        return slug.split("/", 1)[0].lower()
    if ats == "teamtailor" and "." in slug:
        return slug.lower()
    if ats == "greenhouse_eu":
        return "greenhouse"      # same API host
    return ats


def collect(boards, fetch=fetch_text, workers: int = 16, intervals: dict[str, float] | None = None,
            read: list | None = None, post=None, keywords: list[str] | None = None,
            throttled: set[str] | None = None, cut_boards: list | None = None):
    """Fetch boards in parallel. Returns jobs, [(board, exception)] failures, and per system the number of boards
    not read because the system throttled (HTTP 429) during the run, the board that got the 429 included. A
    throttled system is not asked again in the same run. Systems in `intervals` are read one board at a time,
    `interval` seconds apart, on their own thread, so they don't hold up the others; at most `workers` requests
    run at once. Boards read successfully are appended to `read`, and boards not read because of a 429 to
    `cut_boards`, when given. `throttled` collects the throttle keys (see throttle_key) that answered 429, so the
    caller can avoid them for the rest of the run."""
    intervals = {a: float(v) for a, v in (intervals or {}).items() if float(v) > 0}
    throttled = set() if throttled is None else throttled
    lock = threading.Lock()
    results: dict[int, tuple[list[Job], Exception | None, bool]] = {}

    def one(i, b):
        name, ats, slug = b
        key = throttle_key(ats, slug)
        with lock:
            if key in throttled:
                results[i] = ([], None, True)
                return
        try:
            results[i] = (fetch_board(name, ats, slug, fetch, post, keywords), None, False)
        except Throttled:
            with lock:
                throttled.add(key)
            results[i] = ([], None, True)
        except Exception as e:  # keep going if one board is down
            results[i] = ([], e, False)

    def paced(items, interval):
        last = None
        for i, b in items:
            if throttle_key(b[1], b[2]) in throttled:
                one(i, b)
                continue
            if last is not None:
                time.sleep(max(0.0, min(interval, last + interval - time.monotonic())))
            last = time.monotonic()
            one(i, b)

    indexed = list(enumerate(boards))
    lanes = {a: [(i, b) for i, b in indexed if b[1] == a] for a in intervals}
    free = [(i, b) for i, b in indexed if b[1] not in intervals]
    lanes = {a: items for a, items in lanes.items() if items}
    with ThreadPoolExecutor(max_workers=max(1, workers - len(lanes))) as ex:
        pacers = [threading.Thread(target=paced, args=(items, intervals[a])) for a, items in lanes.items()]
        for t in pacers:
            t.start()
        list(ex.map(lambda ib: one(*ib), free))
        for t in pacers:
            t.join()

    jobs, failures, cut = [], [], {}
    for i, b in indexed:
        js, err, was_cut = results[i]
        jobs += js
        if was_cut:
            cut[b[1]] = cut.get(b[1], 0) + 1
            if cut_boards is not None:
                cut_boards.append(b)
        elif err is not None:
            failures.append((b, err))
        elif read is not None:
            read.append(b)
    return jobs, failures, cut


def cut_words(s: str, limit: int = 200) -> str:
    """s, cut on a word boundary to at most `limit` characters, with "…" when something was cut."""
    s = " ".join(s.split())
    if len(s) <= limit:
        return s
    room = s[:limit]                                   # leaves one character for "…"
    head = room.rsplit(" ", 1)[0] if " " in room else room[:limit - 1]
    return head.rstrip(" ,;:.-–")[:limit - 1] + "…"


def _group_order(verdict: str):
    """Sort key inside a group: best fit first (when a profile is set), then company and title so the order is
    stable between runs; the one-country group stays sorted by country first."""
    return lambda j: (j.where.lower() if verdict == "country-remote" else "", -(getattr(j, "fit", None) or 0),
                      j.shown.lower(), j.title)


def _verdict_groups(jobs: list[Job], level: str) -> list[str]:
    out = []
    for v, label in VERDICTS_FOR(HOME).items():
        group = sorted((j for j in jobs if j.verdict == v), key=_group_order(v))
        if not group:
            continue
        out += [f"{level} {label}", ""]
        for j in group:
            posted = f", posted {j.posted}" if j.posted else ""
            out.append(f"- **[{j.title}]({j.url})**, {j.shown} · {'; '.join(j.locations) or 'no location'}{posted}")
            if j.fit is not None:
                out.append(f"  - fit: {j.fit}" + (f" ({', '.join(j.fit_why)})" if j.fit_why else ""))
            if role := " · ".join(x for x in (j.seniority.replace("_", " "), j.salary) if x):
                out.append(f"  - role: {role}")
            if j.summary:
                out.append(f"  - summary: {cut_words(j.summary)}")
            if j.reasons:
                out.append(f"  - why: {'; '.join(j.reasons)}")
            if j.where:
                out.append(f"  - where: {j.where}")
            if j.verify:
                out.append(f"  - verify: {j.verify}")
            if j.bio:
                out.append(f"  - bio connection: {', '.join(j.bio)}")
            if j.profile:
                out.append(f"  - profile match: {', '.join(j.profile)}")
        out.append("")
    return out


# --------------------------------------------------------------------------- digest

DIGEST_CUT = "…and {n} more role{s}; the full report is attached to the workflow run."
_MD_SPECIAL = re.compile(r"([\\\[\]*_|])")


def _md(text: str) -> str:
    """Text safe inside a Markdown line and link: the characters that would start a link, emphasis or table
    cell are escaped, and whitespace is collapsed."""
    return _MD_SPECIAL.sub(r"\\\1", " ".join(str(text).split()))


def _digest_line(job: Job, public: bool = False) -> list[str]:
    """One line for a role (title, company, where, level, pay, fit), and a second with its summary if there is one.
    Evidence ("why") stays in the full report. Public lines leave out the fit score."""
    url = job.url.replace(" ", "%20").replace("(", "%28").replace(")", "%29")
    where = job.where or cut_words("; ".join(job.locations), 60)
    fit_ = getattr(job, "fit", None)
    parts = [f"**[{_md(job.title)}]({url})**", _md(job.shown), _md(where),
             _md(getattr(job, "seniority", "").replace("_", " ")), _md(getattr(job, "salary", "")),
             "" if public or fit_ is None else f"fit {fit_}"]
    line = "- " + " · ".join(p for p in parts if p) + (" ⚠ check" if job.verify else "")
    summary = "" if public else getattr(job, "summary", "")   # the model's paraphrase, not the posting's text
    return [line] + ([f"  {_md(cut_words(summary, 200))}"] if summary else [])


# Group headings for the public digest: the same groups without notes meant for the user.
PUBLIC_LABELS = {"europe-partial": "Remote, several European countries listed",
                 "flag-only": "Remote flag only, office location"}


def render_digest(jobs: list[Job], today: date, *, title: str = "jobwatch", groups: list[str] | None = None,
                  students: list[Job] | None = None, broad: list[Job] | None = None, public: bool = False,
                  limit: int = 60000, notify: set[str] | None = None) -> str:
    """A short digest of the roles, grouped like the report, at most `limit` characters (cut between roles, with a
    last line saying how many were left out). `public` keeps only `groups` and leaves out the fit score and the
    student and broader sections, so only what is on the public job boards remains."""
    notify = set(NOTIFY_VERDICTS if notify is None else notify)
    shown = [v for v in VERDICTS if groups is None or v in groups]
    labels = {**VERDICTS, **PUBLIC_LABELS} if public else VERDICTS_FOR(HOME)
    sections = [(labels[v], sorted((j for j in jobs if j.verdict == v), key=_group_order(v))) for v in shown]
    extra_new = 0
    if not public:
        flat = _group_order("")
        sections += [("Student, internship and junior roles", sorted(students or [], key=flat)),
                     ("Broader matches", sorted(broad or [], key=flat))]
        # counted like the issue title: every student role, and broader matches in the notify groups
        extra_new = len(students or []) + sum(1 for j in broad or [] if j.verdict in notify)
    sections = [(head, js) for head, js in sections if js]
    total = sum(len(js) for _, js in sections)
    if not total:
        return f"No new roles in \"{title}\" on {today.isoformat()}.\n"
    new = sum(1 for j in jobs if j.verdict in notify and j.verdict in shown) + extra_new
    # "new" counts what opens the issue: new roles in the notify groups, student roles, notify-group broader ones
    out = [f"# {title}, {today.isoformat()}", f"{new} new role{'' if new == 1 else 's'}, {total} in all.", ""]
    size = sum(len(l) + 1 for l in out)
    reserve = len(DIGEST_CUT.format(n=total, s="s")) + 2
    written, full = 0, False
    for head, js in sections:
        block = [f"## {head}"]
        for j in js:
            lines = _digest_line(j, public)
            extra = sum(len(l) + 1 for l in lines) + (len(block[0]) + 1 if len(block) == 1 else 0)
            if size + extra + reserve > limit:
                full = True
                break
            block += lines
            size += extra
            written += 1
        if len(block) > 1:
            out += block + [""]
            size += 1
        if full:
            break
    if written < total:
        out.append(DIGEST_CUT.format(n=total - written, s="" if total - written == 1 else "s"))
    return "\n".join(out).rstrip() + "\n"


def render(jobs: list[Job], total: int, n_boards: int, notes, errors, show_all: bool, today: date,
           discovery_line: str = "", broad: list[Job] | None = None, broad_left: int = 0,
           students: list[Job] | None = None, students_left: int = 0) -> str:
    head = "all current matches" if show_all else "new since last run"
    extra = ""
    if broad:
        n_bio = sum(1 for j in broad if j.bio)
        extra = f" + {len(broad)} broader matches" + (f" ({n_bio} with a possible bio connection)" if n_bio else "")
    if students:
        extra += f" + {len(students)} student/junior roles"
    out = [f"# jobwatch, {today.isoformat()}",
           f"{len(jobs)} roles ({head}){extra}; {total} matching right now across {n_boards} boards.", ""]
    if discovery_line:
        out += [discovery_line, ""]
    out += _verdict_groups(jobs, "##")
    if students:
        out += ["## Student, internship and junior roles (Europe-friendly)", ""] + _verdict_groups(students, "###")
        if students_left:
            out += [f"{students_left} more student/junior roles are waiting; they appear in the next runs.", ""]
    if broad:
        out += ["## Broader matches (looser title filter, lower relevance)", ""]
        flagged, rest = [j for j in broad if j.bio], [j for j in broad if not j.bio]
        if flagged:
            out += ["### Possible bio connection", ""] + _verdict_groups(flagged, "####")
            if rest:
                out += ["### Other broader matches", ""] + _verdict_groups(rest, "####")
        else:
            out += _verdict_groups(broad, "###")
        if broad_left:
            out += [f"{broad_left} more broader matches are waiting; they appear in the next runs.", ""]
    if notes:
        out += ["## Board detection", ""] + [f"- {n}" for n in notes] + [""]
    if errors:
        out += ["## Errors", ""] + [f"- {e}" for e in errors] + [""]
    return "\n".join(out)


SAME_POSTING_MIN_TEXT = 300  # characters of description needed before two postings count as the same one


def same_posting_once(by_url: dict[str, Job], twins: dict[int, list[Job]] | None = None) -> dict[str, Job]:
    """Related companies sometimes post one role on two boards: same title, same places, same full text. Keep the
    first (named boards come before discovered ones). A short or empty description is not proof. The copies left
    out are added to `twins` under id() of the one kept, so they can be marked seen with it."""
    first, out = {}, {}
    for url, j in by_url.items():
        text = " ".join(j.text.split())
        if len(text) >= SAME_POSTING_MIN_TEXT:
            sig = (j.title.strip().lower(), tuple(sorted(l.lower() for l in j.locations)), text)
            if sig in first:
                if twins is not None:
                    twins.setdefault(id(first[sig]), []).append(j)
                continue
            first[sig] = j
        out[url] = j
    return out


def run(config: Path, state_path: Path, out: Path | None, show_all: bool, fetch=fetch_text,
        today: date | None = None, client=None, post=None, digest_out: Path | None = None,
        public_out: Path | None = None, json_out: Path | None = None,
        json_previous: Path | None = None) -> tuple[str, int]:
    today = today or date.today()
    cfg = tomllib.loads(config.read_text())
    set_home(cfg)
    profile = load_profile(cfg)          # checked first: a broken pattern stops the run before any request

    def score(js, strict: bool | None, levels: bool = True):
        """strict=None: strict when the title is on the strict list."""
        if profile:
            for j in js:
                s = title_matches(j.title, include, exclude) if strict is None else strict
                j.fit, j.fit_why = fit(j, profile, s, levels)
    f = cfg.get("filters", {})
    include, exclude = f.get("include_titles", []), f.get("exclude_titles", [])
    broad_include, broad_max = f.get("broad_titles", []), int(f.get("broad_max", 100))
    bio_hints = [re.compile(p, re.I) for p in f.get("bio_hints", [])]
    stu = cfg.get("students", {})
    languages = set(f.get("languages", []))
    wanted = set(f.get("verdicts", REMOTE_VERDICTS))
    # New roles in these groups open the issue; the rest are listed and wait for the next one.
    notify = set(f.get("notify") or (f["verdicts"] if "verdicts" in f else NOTIFY_VERDICTS))
    disc_cfg = cfg.get("discovery", {})
    vc_cfg = cfg.get("vc_boards", {})
    workers = int(cfg.get("settings", {}).get("max_workers", 16))
    companies = load_companies(cfg, config.parent)

    # Boards found by `discover` (Common Crawl), if enabled.
    disc_path = Path(disc_cfg.get("file", ".jobwatch/discovered.json"))
    dstore = load_discovered(disc_path) if disc_cfg.get("enabled") else {"boards": {}}
    known = frozenset((b["ats"], b["slug"].lower()) for b in dstore["boards"].values() if not b.get("dead"))

    state = load_state(state_path)
    state.setdefault("learned", {})
    boards, notes = resolve_boards(companies, state, today, fetch, known, workers=min(workers, 8),
                                   limit=int(cfg.get("settings", {}).get("max_detect", DETECT_PER_RUN)))
    named = {(ats, slug.lower()) for _, ats, slug in boards}
    learned = [(b["company"], b["ats"], b["slug"]) for b in state["learned"].values()
               if (b["ats"], b["slug"].lower()) not in named]
    named |= {(ats, slug.lower()) for _, ats, slug in learned}
    # Discovered boards: each system's budget per run, read on a rotation (see plan_discovered).
    candidates = {k: b for k, b in dstore["boards"].items()
                  if not b.get("dead") and (b["ats"], b["slug"].lower()) not in named}
    budgets = {**DISCOVERY_BUDGET, **{a: int(n) for a, n in disc_cfg.get("budget", {}).items()}}
    intervals = {**DISCOVERY_INTERVAL, **{a: float(n) for a, n in disc_cfg.get("interval", {}).items()}}
    discovered, waiting = plan_discovered(candidates, budgets, today)

    # Workday sites are searched by keyword (default: the investor-board keywords).
    wd_cfg = cfg.get("workday", {})
    wd_keywords = wd_cfg.get("keywords") or vc_cfg.get("keywords", ["computational biology", "bioinformatics"])

    read_ok: list = []
    throttled: set[str] = set()
    cut_boards: list = []
    jobs, failures, cut = collect(boards + learned + discovered, fetch, workers, intervals, read_ok,
                                  post=post, keywords=wd_keywords, throttled=throttled, cut_boards=cut_boards)

    # Investor portfolio boards: keyword searches, run alongside the job boards.
    vc_boards = cfg.get("vc_board", []) if vc_cfg.get("enabled", True) else []
    keywords = vc_cfg.get("keywords", ["computational biology", "bioinformatics"])
    with ThreadPoolExecutor(max_workers=max(1, min(workers, 8))) as ex:
        vc_results = list(ex.map(lambda b: _safe(fetch_getro_board, b, keywords, fetch), vc_boards))
    vc_errors = []
    for b, (got, err) in zip(vc_boards, vc_results):
        jobs += got
        if err is not None:
            vc_errors.append(f"Investor board {b.get('name', b['id'])} ({b['url']}): {err}")

    # Failures: list named ones, forget vanished learned/cached boards, prune vanished discovered ones.
    disc_set = {(a, s) for _, a, s in discovered}
    learned_set = {(a, s) for _, a, s in learned}
    disc_failures = [(b, e) for b, e in failures if (b[1], b[2]) in disc_set]
    disc_read: dict[str, int] = {}
    for _, a, s_ in read_ok:
        if (a, s_) in disc_set:
            dstore["boards"][f"{a}:{s_.lower()}"]["checked"] = today.isoformat()
            disc_read[a] = disc_read.get(a, 0) + 1
    disc_total: dict[str, int] = {}
    for b in candidates.values():
        disc_total[b["ats"]] = disc_total.get(b["ats"], 0) + 1
    pinned = {c["name"] for c in companies if c.get("ats") and c.get("slug")}
    errors = []
    for (n, a, s_), e in failures:
        if (a, s_) in disc_set:
            continue
        if (a, s_) in learned_set and isinstance(e, LookupError):
            state["learned"].pop(f"{a}:{s_.lower()}", None)
            notes.append(f"Learned board for **{n}** ({a}/{s_}) no longer exists; dropped it.")
            continue
        msg = f"{n} ({a}/{s_}): {e}"
        if isinstance(e, LookupError) and n not in pinned and n in state["resolved"]:
            del state["resolved"][n]
            msg += " — will re-detect next run"
        errors.append(msg)
    errors += vc_errors
    attempted = sum(disc_read.values()) + len(disc_failures)     # throttled boards were never really asked
    outage = attempted >= 20 and len(disc_failures) > attempted / 2
    gone = 0
    if not outage:
        for (_, ats, slug), e in disc_failures:
            if board_is_gone(ats, e):
                dstore["boards"][f"{ats}:{slug.lower()}"]["dead"] = today.isoformat()
                gone += 1
    discovery_line = ""
    if discovered:
        discovery_line = (f"Also checked {attempted} discovered boards: {gone} no longer exist (pruned), "
                          f"{len(disc_failures) - gone} failed temporarily.")
        if outage:
            discovery_line += " Most failed, so this looks like a network problem; nothing was pruned."
    disc_cut: dict[str, int] = {}
    for _, a, s_ in cut_boards:
        if (a, s_) in disc_set:
            disc_cut[a] = disc_cut.get(a, 0) + 1
    for a in sorted(set(waiting) | set(disc_cut)):
        line = (f"{system_name(a)}: {disc_read.get(a, 0)} of {disc_total.get(a, 0)} discovered boards read this run "
                f"(the rest are due on later runs)")
        if a in disc_cut:
            line += (f"; it answered HTTP 429 (too many requests), so {disc_cut[a]} were not asked again "
                     f"this run")
        discovery_line += ("\n\n" if discovery_line else "") + line + "."
    # Companies picked by hand (or learned) are named when a 429 kept them from being checked.
    skipped_named = sorted({n for n, a, s_ in cut_boards if (a, s_) not in disc_set})
    if skipped_named:
        notes.append(f"Not checked this run because their job system answered HTTP 429 (too many requests); they "
                     f"are checked again next run: {', '.join(skipped_named)}.")

    # The same job can arrive from a company's board and an investor board: keep one, preferring the former.
    by_url: dict[str, Job] = {}
    for j in jobs:
        c = canon_url(j.url) if j.url.startswith("http") else j.key
        if c not in by_url or (by_url[c].ats.startswith("getro:") and not j.ats.startswith("getro:")):
            by_url[c] = j
    twins: dict[int, list[Job]] = {}     # copies of a posting left out, by id() of the one shown
    by_url = same_posting_once(by_url, twins)
    title_hits = [j for j in by_url.values() if title_matches(j.title, include, exclude)]

    # Discovered boards that had a matching role are read first on later runs (see plan_discovered).
    for j in jobs:
        if (j.ats, j.company) in disc_set and title_matches(j.title, include, exclude):
            dstore["boards"][f"{j.ats}:{j.company.lower()}"]["hit"] = today.isoformat()
    if discovered:
        disc_path.write_text(json.dumps(dstore, indent=1, sort_keys=True))

    # Learn companies: relevant roles found on investor boards or discovered boards.
    learned_now = []
    for j in title_hits:
        if j.ats.startswith("getro:"):
            board, via = board_from_job_url(j.url), f"investor board {j.ats.split(':', 1)[1]}"
        elif (j.ats, j.company) in disc_set:
            board, via = (j.ats, j.company), "discovered boards"
        else:
            continue
        if not board or (board[0], board[1].lower()) in named:
            continue
        key = f"{board[0]}:{board[1].lower()}"
        if key not in state["learned"]:
            name = j.company if j.ats.startswith("getro:") else board[1]
            state["learned"][key] = {"ats": board[0], "slug": board[1], "company": name,
                                     "via": via, "first_seen": today.isoformat(), "example": j.title}
            named.add((board[0], board[1].lower()))
            learned_now.append(f"**{name}** → {board[0]}/{board[1]} (from {via}; e.g. “{j.title}”)")
    if learned_now:
        notes = [f"Learned {len(learned_now)} new relevant compan{'y' if len(learned_now) == 1 else 'ies'}; "
                 f"they're checked every run from now on (`python jobwatch.py learned` lists them as "
                 f"companies.toml entries):"] + learned_now + notes

    # Student, internship and junior roles that fit the configured profile. Handled first, so a role shows up in
    # one section only.
    def url_key(j):
        return f"url:{canon_url(j.url)}" if j.url.startswith("http") else None

    def is_new(j):
        # a posting shown before under another board's copy is not new
        return all(c.key not in state["seen"] and url_key(c) not in state["seen"] for c in [j] + twins.get(id(j), []))

    def mark_seen(js):
        for j in js:
            for c in [j] + twins.get(id(j), []):
                state["seen"].setdefault(c.key, today.isoformat())
                if url_key(c):
                    state["seen"].setdefault(url_key(c), today.isoformat())

    # Workday and Phenom searches return no descriptions: read the page of new roles that match a title list, at
    # most max_details per run for both. A role whose detail can't be read is sorted from its list entry.
    stu_titles = [re.compile(p, re.I) for p in stu.get("titles", [])] if stu.get("enabled") else []
    detail_budget = int(wd_cfg.get("max_details", 60))
    for j in by_url.values():
        if detail_budget <= 0:
            break
        if j.ats not in DETAIL_READERS or j.text or not is_new(j):
            continue
        if not (title_matches(j.title, include + broad_include, exclude) or any(r.search(j.title) for r in stu_titles)):
            continue
        key = throttle_key(j.ats, j.slug)
        if key in throttled:
            continue                        # this site answered 429 already: not asked again this run
        detail_budget -= 1
        try:
            DETAIL_READERS[j.ats](j, fetch)
        except Throttled:
            throttled.add(key)
        except Exception:
            pass

    # Model reading: new roles whose rule verdict is worth a second opinion are read once (see Reader). Roles in
    # a language that is filtered out are never sent.
    model_cfg = cfg.get("model", {})
    no_package = False
    if client is None and model_cfg.get("enabled", True):
        client = make_client()
        no_package = client is None and bool(os.environ.get("ANTHROPIC_API_KEY"))
    reader = Reader(state, client, int(model_cfg.get("max_reads", 200)), today)

    # Application forms: for roles the rules could not place in Europe, look once for a location question on the
    # form (kept in the state file). Three failed requests in a row stop the lookups for this run.
    forms_cfg = cfg.get("forms", {})
    forms, form_stats = state.setdefault("forms", {}), {"calls": 0, "streak": 0}

    def look_at_form(j: Job) -> None:
        if not forms_cfg.get("enabled", True) or j.verdict not in FORM_VERDICTS:
            return
        cached = forms.get(j.key)
        if isinstance(cached, dict) and isinstance(cached.get("choices"), list):
            choices = cached["choices"]
            cached["last"] = today.isoformat()
        else:
            if form_stats["calls"] >= int(forms_cfg.get("max_fetches", 300)) or form_stats["streak"] >= 3:
                return
            try:
                choices = fetch_form(j, fetch, post, strict=True)
            except Exception:
                form_stats["streak"] += 1
                return
            if choices is None:
                return
            form_stats["calls"] += 1
            form_stats["streak"] = 0
            forms[j.key] = {"choices": choices, "date": today.isoformat()}
        if choices:
            j.form = [str(c) for c in choices]
            classify(j)

    def judge(j: Job) -> Job:
        classify(j)
        look_at_form(j)
        if not languages or language_ok(j, languages):
            reader(j, new=is_new(j))
        return j

    def judge_student(j: Job) -> Job:
        look_at_form(j)
        return reader(j, new=is_new(j))

    for j in title_hits:  # the strict list first, so the per-run limit favours it
        judge(j)
    students_all = student_roles(by_url.values(), stu, bio_hints, judge=judge_student) if stu.get("enabled") else []
    student_ids = {id(j) for j in students_all}

    matches = [judge(j) for j in title_hits if id(j) not in student_ids]
    flag_only = sum(1 for j in matches if j.verdict == "flag-only") if "flag-only" not in wanted else 0
    matches = [j for j in matches if j.verdict in wanted and (not languages or language_ok(j, languages))]
    score(matches, strict=True)
    new = [j for j in matches if is_new(j)]

    # Broader matches: titles that only the looser `broad_titles` list accepts. Reported in their own
    # section; they don't teach new companies. Newest first, at most broad_max new ones per run (the
    # rest stay unseen and show up in later runs).
    strict = {id(j) for j in title_hits} | student_ids
    broad_matches = [judge(j) for j in by_url.values()
                     if broad_include and id(j) not in strict and title_matches(j.title, broad_include, exclude)]
    broad_all = list(broad_matches)                  # the website shows them all, whatever the owner's filters
    broad_matches = [j for j in broad_matches if j.verdict in wanted and (not languages or language_ok(j, languages))]
    for j in broad_matches:
        j.bio = bio_connection(j, bio_hints) if bio_hints else []
    # Bio-connected roles first (so the cap never delays them), then newest first.
    score(broad_matches, strict=False)
    # Under the cap: bio-connected roles first, then best fit, then newest.
    broad_new = sorted((j for j in broad_matches if is_new(j)), key=lambda j: j.posted or "", reverse=True)
    broad_new.sort(key=lambda j: (not j.bio, -(j.fit or 0)))
    if show_all:
        broad_shown, broad_left = broad_matches, 0
        broad_count = len(broad_new)
    else:
        broad_shown, broad_left = broad_new[:broad_max], max(0, len(broad_new) - broad_max)
        broad_count = len(broad_shown)

    score(students_all, strict=None, levels=False)   # junior levels are the point of this section
    students_new = sorted((j for j in students_all if is_new(j)), key=lambda j: j.posted or "", reverse=True)
    stu_max = int(stu.get("max", 50))
    if show_all:
        students_shown, students_left = students_all, 0
        students_count = len(students_new)
    else:
        students_shown, students_left = students_new[:stu_max], max(0, len(students_new) - stu_max)
        students_count = len(students_shown)
    # Roles are marked as seen only on a run that notifies (or lists everything), so a new role in a group that
    # doesn't notify is not lost: it stays "new" and is listed again with the next notification.
    # Student roles have their own filter (including on-site ones near home), so each new one notifies.
    fresh = new + [j for j in broad_shown if is_new(j)]
    notify_count = sum(1 for j in fresh if j.verdict in notify) + sum(1 for j in students_shown if is_new(j))
    if show_all or notify_count:
        mark_seen(matches)
        mark_seen(broad_shown)
        mark_seen(students_shown)
    # The website's pool: every role whose title matches (student ones included), every broader-title role and
    # every student role, before the owner's own filters; each posting once.
    pool, pooled = [], set()
    for j, broad in [(j, False) for j in title_hits] + [(j, True) for j in broad_all] + [(j, False) for j in students_all]:
        if id(j) not in pooled:
            pooled.add(id(j))
            pool.append((j, broad, id(j) in student_ids or any(r.search(j.title) for r in stu_titles)))
    shown_ids = {id(j) for j in matches + broad_shown + students_shown}
    name_boards(matches + broad_shown + students_shown + ([j for j, _, _ in pool if id(j) not in shown_ids]
                                                          if json_out else []),
                state.setdefault("board_names", {}), post)
    n_boards = len(boards) + len(learned) + len(discovered)
    if json_out:
        generated = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        previous = None
        if json_previous and json_previous.exists():
            try:
                previous = json.loads(json_previous.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                previous = None              # no usable previous list: today's roles only
        read_today = {board_id(a, s_) for _, a, s_ in read_ok}
        try:                                      # the website never costs the owner the run or the state
            data = export_jobs(pool, state, today, generated, n_boards, previous, read_today)
            json_out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        except Exception as e:
            notes.append(f"{json_out.name} was not written ({e}); the website keeps yesterday's roles.")
    prune_state(state, today)
    save_state(state_path, state)

    shown = matches if show_all else new
    if vc_boards:
        discovery_line = (discovery_line + " " if discovery_line else "") + \
            f"Searched {len(vc_boards)} investor portfolio boards for: {', '.join(keywords)}."
    if client is not None:
        discovery_line = (discovery_line + " " if discovery_line else "") + f"Model read {_n(reader.read, 'role')}." + (
            f" {reader.unread} were not read (a failed call or the per-run limit); they keep their rule-based "
            f"sorting." if reader.unread else "")
    if no_package:
        discovery_line = (discovery_line + " " if discovery_line else "") + (
            "ANTHROPIC_API_KEY is set but the anthropic package could not be loaded, so roles were sorted by "
            "rules alone (`pip install anthropic`).")
    if flag_only:
        discovery_line = (discovery_line + " " if discovery_line else "") + (
            f"{flag_only} matching roles are hidden: only Ashby's remote flag backs them and they have an office "
            f"location. Add \"flag-only\" to verdicts to see them.")
    report = render(shown, len(matches), n_boards, notes, errors, show_all, today, discovery_line,
                    broad_shown, broad_left, students_shown, students_left)
    if out:
        out.write_text(report)
    if digest_out:
        digest_out.write_text(render_digest(shown, today, students=students_shown, broad=broad_shown, notify=notify),
                              encoding="utf-8")
    if public_out:
        pub = cfg.get("public_digest")
        if pub is None:
            print(f"No [public_digest] block in {config.name}; {public_out} was not written.")
        else:
            public_out.write_text(render_digest(shown, today, title=pub.get("title", "jobwatch"),
                                                groups=list(pub.get("groups", ["europe-remote"])), public=True,
                                                notify=notify), encoding="utf-8")
    return report, notify_count


def _safe(fn, *args):
    try:
        return fn(*args), None
    except Exception as e:
        return [], e


def learned_as_toml(state: dict) -> str:
    out = []
    for b in sorted(state.get("learned", {}).values(), key=lambda b: b["company"].lower()):
        out += [f"# learned {b['first_seen']} from {b['via']}; e.g. {b.get('example', '')}",
                "[[company]]", f"name = {json.dumps(b['company'], ensure_ascii=False)}",
                f"ats = \"{b['ats']}\"", f"slug = \"{b['slug']}\"", ""]
    return "\n".join(out) or "# nothing learned yet"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="fetch boards and report matches")
    r.add_argument("--config", type=Path, default=Path("companies.toml"))
    r.add_argument("--state", type=Path, default=Path(".jobwatch/state.json"))
    r.add_argument("--out", type=Path, help="also write the Markdown report here")
    r.add_argument("--all", action="store_true", help="show all current matches, not only new ones")
    r.add_argument("--digest", type=Path, help="also write the short digest (the issue body) here")
    r.add_argument("--public-digest", type=Path, help="also write the public digest ([public_digest]) here")
    r.add_argument("--json", type=Path, help="also write every role found, for the website, here (jobs.json)")
    r.add_argument("--json-previous", type=Path, help="the previous jobs.json: roles on boards not read today are "
                                                       "kept from it for up to 14 days")
    p = sub.add_parser("probe", help="detect which ATS/slug companies use")
    p.add_argument("names", nargs="+")
    d = sub.add_parser("discover", help="find job boards in Common Crawl and save them for `run`")
    d.add_argument("--file", type=Path, default=Path(".jobwatch/discovered.json"))
    d.add_argument("--crawls", type=int, default=2, help="how many of the newest crawls to search")
    d.add_argument("--max-pages", type=int, default=100, help="index pages per URL pattern per crawl")
    d.add_argument("--if-older-than", type=int, metavar="DAYS",
                   help="skip unless the last discovery is at least this many days old")
    y = sub.add_parser("import-yc", help="write relevant Y Combinator biotech companies to companies_yc.toml")
    y.add_argument("--config", type=Path, default=Path("companies.toml"))
    y.add_argument("--out", type=Path, default=Path("companies_yc.toml"))
    y.add_argument("--if-older-than", type=int, metavar="DAYS")
    sub.add_parser("check-model", help="send one sample posting to the model to confirm the API key works")
    u = sub.add_parser("unresolved", help="say why each named company has no job board on record")
    u.add_argument("--config", type=Path, default=Path("companies.toml"))
    u.add_argument("--state", type=Path, default=Path(".jobwatch/state.json"))
    l = sub.add_parser("learned", help="print learned companies as companies.toml entries")
    l.add_argument("--state", type=Path, default=Path(".jobwatch/state.json"))
    a = ap.parse_args(argv)

    if a.cmd == "learned":
        print(learned_as_toml(load_state(a.state)))
        return 0

    if a.cmd == "check-model":
        return check_model()

    if a.cmd == "unresolved":
        cfg = tomllib.loads(a.config.read_text())
        found = explain_unresolved(load_companies(cfg, a.config.parent), load_state(a.state), fetch_text)
        groups: dict[str, list[str]] = {}
        for name, why in found:
            groups.setdefault(why, []).append(name)
        print(f"{len(found)} named compan{'y' if len(found) == 1 else 'ies'} without a job board on record:\n")
        for why, names in sorted(groups.items(), key=lambda g: (-len(g[1]), g[0])):
            print(f"{why}: {len(names)}")
            print("  " + ", ".join(names) + "\n")
        return 0

    if a.cmd == "import-yc":
        last = generated_date(a.out)
        if a.if_older_than is not None and last and (date.today() - last).days < a.if_older_than:
            print(f"{a.out} is from {last}; skipping (--if-older-than {a.if_older_than}).")
            return 0
        try:
            data = json.loads(fetch_patient(YC_ALL) or "[]")
        except Exception as e:
            print(f"Could not download the YC dataset ({e}); keeping {a.out} as it is.")
            return 1
        cfg = tomllib.loads(a.config.read_text())
        own = cfg.get("company", [])
        n = write_yc_companies(data, a.out, [c["name"] for c in own],
                               [_domain(c["website"]) for c in own if c.get("website")])
        print(f"Wrote {n} relevant YC companies to {a.out}.")
        return 0

    if a.cmd == "probe":
        for name in a.names:
            print(f"{name}: {probe(name) or 'no public board found'}")
        return 0

    if a.cmd == "discover":
        last = load_discovered(a.file)["updated"]
        if a.if_older_than is not None and last and \
                (date.today() - date.fromisoformat(last)).days < a.if_older_than:
            print(f"Discovery is from {last}; skipping (--if-older-than {a.if_older_than}).")
            return 0
        try:
            discover(a.file, a.crawls, a.max_pages)
        except Exception as e:
            print(f"Could not reach Common Crawl ({e}); existing discovered boards are kept.")
            return 1
        return 0

    report, n_new = run(a.config, a.state, a.out, a.all, digest_out=a.digest, public_out=a.public_digest,
                        json_out=a.json, json_previous=a.json_previous)
    print(report)
    if gh_out := os.environ.get("GITHUB_OUTPUT"):
        with open(gh_out, "a") as fh:
            fh.write(f"new_count={n_new}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
