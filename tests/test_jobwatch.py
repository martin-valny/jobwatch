"""Offline tests: no network. Payloads mirror the public ATS response shapes."""
import json
import tomllib
from datetime import date
from pathlib import Path

import jobwatch as jw

ASHBY = {"jobs": [
    {"id": "a1", "title": "Computational Biologist", "location": "Zurich ; Boston; New York; Remote",
     "secondaryLocations": [], "isRemote": False, "isListed": True,
     "jobUrl": "https://jobs.ashbyhq.com/proxima/a1", "descriptionPlain": "Build pipelines.",
     "publishedAt": "2026-10-01T00:00:00Z"},
    {"id": "a2", "title": "Office Manager", "location": "Zurich", "isListed": True, "jobUrl": "u"},
    {"id": "a3", "title": "Hidden Bioinformatician", "location": "Remote", "isListed": False, "jobUrl": "u"},
]}
GREENHOUSE = {"jobs": [
    {"id": 11, "title": "Senior Scientist, Computational Biology", "location": {"name": "Remote"},
     "absolute_url": "https://job-boards.greenhouse.io/x/jobs/11",
     "content": "&lt;p&gt;You must be authorized to work in the United States.&lt;/p&gt;",
     "updated_at": "2026-10-10T00:00:00-04:00"},
    {"id": 12, "title": "Bioinformatics Scientist", "location": {"name": "Remote"},
     "absolute_url": "u", "content": "&lt;p&gt;Remote from anywhere in Europe (CET hours).&lt;/p&gt;"},
]}
LEVER = [
    {"id": "l1", "text": "ML Scientist, Single-Cell", "workplaceType": "remote",
     "categories": {"location": "Remote", "allLocations": ["Remote"]},
     "hostedUrl": "https://jobs.lever.co/y/l1", "descriptionPlain": "Join our team.",
     "createdAt": 1760000000000},
    {"id": "l2", "text": "Computational Biologist", "workplaceType": "on-site",
     "categories": {"location": "Paris, France"}, "hostedUrl": "u", "descriptionPlain": ""},
]


def by_id(jobs):
    return {j.id: jw.classify(j) for j in jobs}


def test_parse_ashby_skips_unlisted_and_reads_locations():
    jobs = jw.parse_ashby("Proxima", ASHBY, "ashby", "proxima")
    assert [j.id for j in jobs] == ["a1", "a2"]
    assert jobs[0].locations == ["Zurich ; Boston; New York; Remote"]
    assert jobs[0].posted == "2026-10-01"


def test_greenhouse_html_is_unescaped_and_stripped():
    j = jw.parse_greenhouse("X", GREENHOUSE, "greenhouse", "x")[0]
    assert "<" not in j.text and "authorized to work in the United States" in j.text


def test_lever_epoch_and_remote_flag():
    j = jw.parse_lever("Y", LEVER, "lever", "y")[0]
    assert j.remote_flag is True and j.posted == "2025-10-09"


def test_verdicts():
    v = {**by_id(jw.parse_ashby("P", ASHBY, "ashby", "p")), **by_id(jw.parse_greenhouse("X", GREENHOUSE, "greenhouse", "x")),
         **by_id(jw.parse_lever("Y", LEVER, "lever", "y"))}
    assert v["a1"].verdict == "remote-unclear"     # Zurich + Boston + bare "Remote" (the Proxima case): region not stated
    assert v["11"].verdict == "us-remote"          # US work-authorization wording
    assert v["12"].verdict == "europe-remote"      # Europe in description
    assert v["l1"].verdict == "remote-unclear"     # remote, no region
    assert v["l2"].verdict == "europe-onsite"


def test_us_token_in_description_is_not_misread():
    # "us" as a pronoun in prose must not mark a role US-only
    j = jw.Job("C", "ashby", "1", "t", ["Remote"], None, "u", text="Join us and help us build.")
    assert jw.classify(j).verdict == "remote-unclear"


def test_title_filter():
    inc, exc = ["computational biolog", "bioinformatic"], [r"\bintern\b"]
    assert jw.title_matches("Senior Computational Biologist", inc, exc)
    assert not jw.title_matches("Computational Biology Intern", inc, exc)
    assert not jw.title_matches("Office Manager", inc, exc)


def fake_fetch(boards: dict):
    """boards: {(ats, slug): payload}; payloads are dicts/lists (served as JSON) or XML strings."""
    def fetch(url):
        for (ats, slug), payload in boards.items():
            if url.split("&offset=")[0] == jw.ENDPOINTS[ats].format(slug=slug, offset=0).split("&offset=")[0]:
                if ats == "smartrecruiters":  # serve one page of 2 at the requested offset
                    off = int(url.split("offset=")[1])
                    items = payload["content"]
                    payload = {"totalFound": len(items), "content": items[off:off + 2]}
                return payload if isinstance(payload, str) else json.dumps(payload)
        return None
    return fetch


def test_probe_prefers_board_with_jobs():
    fetch = fake_fetch({("lever", "acmebio"): [], ("greenhouse", "acme-bio"): GREENHOUSE})
    found = jw.probe("Acme Bio", fetch)
    assert (found["ats"], found["slug"], found["confident"]) == ("greenhouse", "acme-bio", True)


def test_probe_none_when_nothing_found():
    assert jw.probe("Nobody", fake_fetch({})) is None


CONFIG = """
[filters]
include_titles = ["computational biolog", "bioinformatic", "scientist"]
verdicts = ["europe-remote", "remote-unclear"]
[[company]]
name = "Proxima"
ats = "ashby"
slug = "proxima"
[[company]]
name = "Acme"
[[company]]
name = "Ghost"
"""


def test_run_reports_only_new_on_second_pass(tmp_path: Path):
    cfg = tmp_path / "companies.toml"; cfg.write_text(CONFIG)
    state = tmp_path / "state.json"
    fetch = fake_fetch({("ashby", "proxima"): ASHBY, ("greenhouse", "acme"): GREENHOUSE})

    report, n_new = jw.run(cfg, state, None, False, fetch, today=date(2026, 10, 19))
    assert n_new == 2                                  # a1 (Proxima) + 12 (Acme Europe); 11 is US-only
    assert "**Acme** → greenhouse/acme" in report and "No public job board found for 1 company" in report and "Ghost" in report

    report2, n_new2 = jw.run(cfg, state, None, False, fetch, today=date(2026, 10, 20))
    assert n_new2 == 0
    _, n_all = jw.run(cfg, state, None, True, fetch, today=date(2026, 10, 20))
    assert n_all == 0 and "2 matching right now" in jw.run(cfg, state, None, True, fetch)[0]


def test_one_broken_board_does_not_stop_the_run(tmp_path: Path):
    cfg = tmp_path / "c.toml"
    cfg.write_text('[filters]\ninclude_titles=["computational"]\n'
                   '[[company]]\nname="P"\nats="ashby"\nslug="proxima"\n'
                   '[[company]]\nname="Gone"\nats="lever"\nslug="gone"\n')
    report, n = jw.run(cfg, tmp_path / "s.json", None, False,
                       fake_fetch({("ashby", "proxima"): ASHBY}), today=date(2026, 10, 19))
    assert n == 1 and "## Errors" in report and "Gone" in report


def test_network_failure_is_not_cached_as_no_board(tmp_path: Path):
    def down(url):
        raise OSError("Name or service not known")
    cfg = tmp_path / "c.toml"
    cfg.write_text('[filters]\ninclude_titles=["x"]\n[[company]]\nname="Acme"\n')
    state = tmp_path / "s.json"
    report, _ = jw.run(cfg, state, None, False, down, today=date(2026, 10, 19))
    assert "will retry next run" in report
    assert "Acme" not in jw.load_state(state)["resolved"]


# ----------------------------------------------------------------- newer ATSes

SMARTRECRUITERS = {"content": [
    {"id": "s1", "name": "Senior Computational Biologist", "releasedDate": "2026-10-02T10:00:00.000Z",
     "location": {"city": "Basel", "country": "ch", "remote": True}},
    {"id": "s2", "name": "Bioinformatician", "location": {"city": "Boston", "region": "MA", "country": "us"}},
    {"id": "s3", "name": "Data Scientist", "location": {"fullLocation": "Remote, Poland", "remote": True}},
]}
WORKABLE = {"name": "Acme", "jobs": [
    {"title": "Computational Biologist", "shortcode": "W1", "telecommuting": True,
     "city": "Amsterdam", "country": "Netherlands", "url": "https://apply.workable.com/j/W1",
     "description": "<p>Work with us.</p>", "published_on": "2026-10-05"},
    {"title": "Computational Biologist", "shortcode": "W1", "telecommuting": True,
     "city": "Berlin", "country": "Germany", "url": "https://apply.workable.com/j/W1"},
]}
RECRUITEE = {"offers": [
    {"id": 7, "title": "Single-cell Scientist", "location": "Prague, Czechia", "city": "Prague",
     "country_code": "CZ", "remote": True, "careers_url": "https://acme.recruitee.com/o/sc",
     "description": "<p>Hybrid or remote.</p>", "requirements": "", "published_at": "2026-10-07 09:00:00 UTC"},
]}
PERSONIO = """<?xml version="1.0" encoding="UTF-8"?>
<workzag-jobs>
  <position>
    <id>42</id><office>Munich</office>
    <additionalOffices><office>Remote</office></additionalOffices>
    <name>Computational Biologist (m/f/d)</name>
    <jobDescriptions><jobDescription><name>About</name>
      <value><![CDATA[<p>Remote within Germany or the EU is possible.</p>]]></value>
    </jobDescription></jobDescriptions>
    <createdAt>2026-10-08T08:00:00+00:00</createdAt>
  </position>
</workzag-jobs>"""


def test_smartrecruiters_pages_and_country_codes():
    data = jw.load_board("smartrecruiters", "acme", fake_fetch({("smartrecruiters", "acme"): SMARTRECRUITERS}))
    jobs = jw.parse_smartrecruiters("Acme", data, "smartrecruiters", "acme")
    assert [j.id for j in jobs] == ["s1", "s2", "s3"]          # 2 pages fetched
    v = by_id(jobs)
    assert jobs[0].url == "https://jobs.smartrecruiters.com/acme/s1"
    assert v["s1"].verdict == "country-remote"                # 'ch' -> Switzerland: one country only
    assert v["s3"].verdict == "country-remote"
    assert v["s2"].verdict == "other"


def test_workable_merges_duplicate_locations():
    jobs = jw.parse_workable("Acme", WORKABLE, "workable", "acme")
    assert len(jobs) == 1 and jobs[0].locations == ["Amsterdam, Netherlands", "Berlin, Germany"]
    assert jw.classify(jobs[0]).verdict == "country-remote"   # remote in the Netherlands or Germany only


def test_recruitee():
    j = jw.parse_recruitee("Acme", RECRUITEE, "recruitee", "acme")[0]
    assert j.remote_flag and j.url.endswith("/o/sc") and "Prague, Czechia" in j.locations
    assert jw.classify(j).verdict == "europe-remote"


def test_personio_xml():
    root = jw.decode("personio", PERSONIO)
    j = jw.parse_personio("Acme", root, "personio", "acme")[0]
    assert (j.id, j.title, j.url) == ("42", "Computational Biologist (m/f/d)", "https://acme.jobs.personio.de/job/42")
    assert j.locations == ["Munich", "Remote"] and "Remote within Germany" in j.text
    assert jw.classify(j).verdict == "remote-unclear"         # bare "Remote" next to a European office


def test_html_page_for_unknown_subdomain_is_not_a_board():
    assert jw.decode("personio", "<!doctype html><html><body>Not found</body></html>") is None
    assert jw.decode("recruitee", "<html>oops</html>") is None


def test_probe_ignores_empty_smartrecruiters_and_finds_personio():
    fetch = fake_fetch({("smartrecruiters", "acme"): {"content": []}, ("personio", "acme"): PERSONIO})
    found = jw.probe("Acme", fetch)
    assert (found["ats"], found["slug"], found["n_jobs"]) == ("personio", "acme", 1)


def test_probe_empty_smartrecruiters_alone_is_not_a_match():
    assert jw.probe("Nobody", fake_fetch({("smartrecruiters", "nobody"): {"content": []}})) is None


# ----------------------------------------------------------------- discovery

def test_extract_slug():
    rx = dict((a + p, r) for a, p, r in jw.DISCOVERY_SOURCES)
    gh = rx["greenhouseboards.greenhouse.io/*"]
    assert jw.extract_slug(rx["ashbyjobs.ashbyhq.com/*"], "https://jobs.ashbyhq.com/proxima/2443af21") == "proxima"
    assert jw.extract_slug(gh, "https://boards.greenhouse.io/embed/job_board?for=acmebio&b=x") == "acmebio"
    assert jw.extract_slug(gh, "https://boards.greenhouse.io/acme/jobs/123") == "acme"
    assert jw.extract_slug(gh, "https://boards.greenhouse.io/embed/job_app?token=1") is None
    assert jw.extract_slug(rx["recruitee*.recruitee.com"], "https://acme.recruitee.com/o/sc") == "acme"
    assert jw.extract_slug(rx["recruitee*.recruitee.com"], "https://www.recruitee.com/pricing") is None
    assert jw.extract_slug(rx["workableapply.workable.com/*"], "https://apply.workable.com/j/ABC123") is None


def cc_fetch(captures: dict):
    """Fake Common Crawl: captures = {pattern: [urls]} served as one page in one crawl."""
    import urllib.parse as up
    api = "https://index.commoncrawl.org/CC-MAIN-2026-40-index"

    def fetch(url):
        if url == jw.CC_COLLINFO:
            return json.dumps([{"id": "CC-MAIN-2026-40", "cdx-api": api}])
        q = up.parse_qs(up.urlparse(url).query)
        urls = captures.get(q["url"][0])
        if not urls:
            return None                                # CDX answers 404 when nothing matches
        if "showNumPages" in q:
            return json.dumps({"pages": 1, "pageSize": 5, "blocks": 1})
        return "\n".join(json.dumps({"url": u}) for u in urls)
    return fetch


def test_discover_merges_and_dedupes(tmp_path: Path):
    path = tmp_path / "discovered.json"
    fetch = cc_fetch({
        "jobs.ashbyhq.com/*": ["https://jobs.ashbyhq.com/proxima/1", "https://jobs.ashbyhq.com/Proxima/2",
                               "https://jobs.ashbyhq.com/other"],
        "*.jobs.personio.de": ["https://acme.jobs.personio.de/job/42"],
    })
    store = jw.discover(path, fetch=fetch, today=date(2026, 10, 1), log=lambda *_: None)
    assert set(store["boards"]) == {"ashby:proxima", "ashby:other", "personio:acme"}
    # A second discovery keeps first_seen and existing entries
    store = jw.discover(path, fetch=fetch, today=date(2026, 11, 1), log=lambda *_: None)
    assert store["boards"]["ashby:other"]["first_seen"] == "2026-10-01" and store["updated"] == "2026-11-01"


DISC_CONFIG = """
[filters]
include_titles = ["computational biolog", "bioinformatic", "scientist"]
[discovery]
enabled = true
file = "{file}"
[[company]]
name = "Proxima"
ats = "ashby"
slug = "proxima"
"""


def test_run_uses_discovered_boards_and_prunes_dead_ones(tmp_path: Path):
    dfile = tmp_path / "discovered.json"
    dfile.write_text(json.dumps({"updated": "2026-10-01", "boards": {
        "ashby:proxima": {"ats": "ashby", "slug": "proxima"},          # duplicate of named company
        "greenhouse:acme": {"ats": "greenhouse", "slug": "acme"},
        "lever:gone": {"ats": "lever", "slug": "gone"},
    }}))
    cfg = tmp_path / "c.toml"
    cfg.write_text(DISC_CONFIG.format(file=dfile.as_posix()))
    fetch = fake_fetch({("ashby", "proxima"): ASHBY, ("greenhouse", "acme"): GREENHOUSE})

    report, n_new = jw.run(cfg, tmp_path / "s.json", None, False, fetch, today=date(2026, 10, 19))
    assert n_new == 2                                   # Proxima a1 once (not twice) + acme's Europe role
    assert "2 discovered boards" in report and "1 no longer exist" in report
    assert "## Errors" not in report                    # discovered failures are summarised, not listed
    boards = json.loads(dfile.read_text())["boards"]
    assert boards["lever:gone"]["dead"] == "2026-10-19" and "dead" not in boards["greenhouse:acme"]


def test_no_pruning_during_an_outage(tmp_path: Path):
    dfile = tmp_path / "discovered.json"
    dfile.write_text(json.dumps({"boards": {f"lever:b{i}": {"ats": "lever", "slug": f"b{i}"} for i in range(25)}}))
    cfg = tmp_path / "c.toml"
    cfg.write_text(DISC_CONFIG.format(file=dfile.as_posix()).split("[[company]]")[0])
    report, _ = jw.run(cfg, tmp_path / "s.json", None, False, fake_fetch({}), today=date(2026, 10, 19))
    assert "nothing was pruned" in report
    assert not any("dead" in b for b in json.loads(dfile.read_text())["boards"].values())


def test_probe_tries_discovered_boards_first():
    calls = []
    inner = fake_fetch({("workable", "acme-bio"): WORKABLE})

    def fetch(url):
        calls.append(url)
        return inner(url)
    found = jw.probe("Acme Bio", fetch, known=frozenset({("workable", "acme-bio")}))
    assert (found["ats"], found["slug"]) == ("workable", "acme-bio") and len(calls) == 1


def test_slug_candidates_flag_shortened_names():
    c = dict(jw.slug_candidates("Character Biosciences"))
    assert c["characterbiosciences"] is True and c["character"] is False
    assert "new" not in dict(jw.slug_candidates("New Limit"))      # no bare first-word guesses
    assert dict(jw.slug_candidates("Monte Rosa Therapeutics"))["monterosa"] is False


def test_shortened_name_match_is_flagged_in_report(tmp_path: Path):
    """The Character.AI trap: 'Character Biosciences' must not silently match ashby/character."""
    cfg = tmp_path / "c.toml"
    cfg.write_text('[filters]\ninclude_titles=["x"]\n[[company]]\nname="Character Biosciences"\n')
    report, _ = jw.run(cfg, tmp_path / "s.json", None, False,
                       fake_fetch({("ashby", "character"): ASHBY}), today=date(2026, 10, 19))
    assert "shortened name 'character'" in report


def test_full_name_beats_shortened_name():
    fetch = fake_fetch({("ashby", "character"): ASHBY, ("greenhouse", "characterbio"): GREENHOUSE})
    found = jw.probe("Character Biosciences", fetch)
    assert (found["ats"], found["slug"], found["exact"]) == ("greenhouse", "characterbio", True)


# ----------------------------------------------------------------- website scanning

def test_scan_html_finds_board_links():
    page = """
      <a href="https://jobs.ashbyhq.com/acmebio">Jobs</a>
      <script src="https://boards.greenhouse.io/embed/job_board/js?for=acme-gh"></script>
      <div data-x='{"url":"https:\\/\\/job-boards.eu.greenhouse.io\\/acmeeu\\/jobs\\/1"}'></div>
      <a href="https://acme.recruitee.com/o/sc">x</a> <a href="https://apply.workable.com/acme-w/">y</a>
      <a href="https://jobs.ashbyhq.com/acmebio/123">again</a>
    """
    found = jw.scan_html(page)
    assert found[0] == ("ashby", "acmebio")                       # most frequent first
    assert {("greenhouse", "acme-gh"), ("greenhouse_eu", "acmeeu"), ("recruitee", "acme"),
            ("workable", "acme-w")} <= set(found)
    assert not any(slug in ("embed", "eu", "www") for _, slug in found)


def site_fetch(pages: dict, boards: dict):
    """Serve website HTML from `pages` and board JSON/XML via fake_fetch(boards)."""
    inner = fake_fetch(boards)

    def fetch(url):
        return pages[url] if url in pages else inner(url)
    return fetch


def test_website_scan_follows_careers_link():
    pages = {
        "https://acme.bio": '<a href="/about">About</a> <a href="/company/careers">Careers</a>',
        "https://acme.bio/company/careers": '<iframe src="https://jobs.lever.co/acme-therapeutics"></iframe>',
    }
    assert jw.find_boards_on_website("acme.bio", site_fetch(pages, {})) == [("lever", "acme-therapeutics")]


def test_website_beats_guessing_for_character_biosciences(tmp_path: Path):
    """With a website, the right board is found directly; Character.AI's board is never considered."""
    pages = {"https://characterbio.com": '<a href="https://job-boards.greenhouse.io/characterbio">Careers</a>'}
    fetch = site_fetch(pages, {("greenhouse", "characterbio"): GREENHOUSE, ("ashby", "character"): ASHBY})
    cfg = tmp_path / "c.toml"
    cfg.write_text('[filters]\ninclude_titles=["x"]\n'
                   '[[company]]\nname="Character Biosciences"\nwebsite="https://characterbio.com"\n')
    report, _ = jw.run(cfg, tmp_path / "s.json", None, False, fetch, today=date(2026, 10, 19))
    assert "via company websites: Character Biosciences → greenhouse/characterbio" in report
    assert jw.load_state(tmp_path / "s.json")["resolved"]["Character Biosciences"]["slug"] == "characterbio"


def test_website_without_board_link_falls_back_to_guessing(tmp_path: Path):
    pages = {"https://acme.example": "<p>We are hiring! Email us.</p>"}
    fetch = site_fetch(pages, {("ashby", "acme"): ASHBY})
    cfg = tmp_path / "c.toml"
    cfg.write_text('[filters]\ninclude_titles=["x"]\n[[company]]\nname="Acme"\nwebsite="acme.example"\n')
    report, _ = jw.run(cfg, tmp_path / "s.json", None, False, fetch, today=date(2026, 10, 19))
    assert "**Acme** → ashby/acme (its website had no job-board link)" in report


def test_vanished_board_is_redetected(tmp_path: Path):
    cfg = tmp_path / "c.toml"
    cfg.write_text('[filters]\ninclude_titles=["x"]\n[[company]]\nname="Acme"\n')
    state = tmp_path / "s.json"
    jw.run(cfg, state, None, False, fake_fetch({("ashby", "acme"): ASHBY}), today=date(2026, 10, 19))
    report, _ = jw.run(cfg, state, None, False, fake_fetch({}), today=date(2026, 10, 20))
    assert "will re-detect next run" in report and "Acme" not in jw.load_state(state)["resolved"]


def test_eu_greenhouse_board_parses():
    jobs = jw.fetch_board("Acme", "greenhouse_eu", "acmeeu", fake_fetch({("greenhouse_eu", "acmeeu"): GREENHOUSE}))
    assert len(jobs) == 2 and jobs[0].ats == "greenhouse_eu"


# ----------------------------------------------------------------- investor (Getro) boards

def getro_html(items, layout="standard"):
    if layout == "standard":
        data = {"props": {"pageProps": {"network": {"id": 1}, "initialState": {"jobs": {"found": items, "total": len(items)}}}}}
    else:  # a changed layout: jobs nested somewhere else
        data = {"props": {"pageProps": {"somethingNew": {"results": {"list": items}}}}}
    return f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script></html>'


GETRO_ITEMS = [
    {"title": "Senior Computational Biologist", "url": "https://jobs.ashbyhq.com/novacell/abc-123?utm_source=getro.com",
     "organization": {"name": "NovaCell", "slug": "novacell"}, "locations": ["Remote - Europe"],
     "workMode": "remote", "createdAt": 1760000000},
    {"title": "Office Manager", "url": "/companies/novacell/jobs/1", "organization": {"name": "NovaCell"},
     "locations": ["Boston"]},
]


def test_parse_getro_page_standard_and_changed_layout():
    for layout in ("standard", "changed"):
        jobs = jw.parse_getro_page(getro_html(GETRO_ITEMS, layout), "lux", "https://jobs.luxcapital.com")
        assert [j.title for j in jobs] == ["Senior Computational Biologist", "Office Manager"]
        assert jobs[0].company == "NovaCell" and jobs[0].remote_flag is True and jobs[0].posted == "2025-10-09"
        assert jobs[1].url == "https://jobs.luxcapital.com/companies/novacell/jobs/1"   # made absolute
    assert jw.parse_getro_page("<html>not getro</html>", "x", "https://x") is None


def test_fetch_getro_board_searches_keywords_and_pages():
    page1 = [dict(GETRO_ITEMS[0], url=f"https://jobs.ashbyhq.com/novacell/{i}") for i in range(20)]
    page2 = [dict(GETRO_ITEMS[0], url="https://jobs.ashbyhq.com/novacell/last")]
    pages = {
        "https://jobs.luxcapital.com/jobs?q=computational+biology": getro_html(page1),
        "https://jobs.luxcapital.com/jobs?q=computational+biology&page=2": getro_html(page2),
        "https://jobs.luxcapital.com/jobs?q=bioinformatics": getro_html(page2),
    }
    jobs = jw.fetch_getro_board({"id": "lux", "url": "https://jobs.luxcapital.com"},
                                ["computational biology", "bioinformatics"], pages.get)
    assert len(jobs) == 21                                     # 20 + 1, duplicates merged


def test_non_getro_investor_board_is_an_error():
    import pytest
    with pytest.raises(LookupError):
        jw.fetch_getro_board({"id": "x", "url": "https://jobs.example.vc"}, ["x"], lambda u: "<html></html>")


def test_board_from_job_url():
    assert jw.board_from_job_url("https://jobs.ashbyhq.com/novacell/abc?utm=x") == ("ashby", "novacell")
    assert jw.board_from_job_url("https://job-boards.greenhouse.io/acme/jobs/9") == ("greenhouse", "acme")
    assert jw.board_from_job_url("https://jobs.luxcapital.com/companies/x/jobs/1") is None


VC_CONFIG = """
[filters]
include_titles = ["computational biolog"]
[vc_boards]
keywords = ["computational biology"]
[[vc_board]]
id = "lux"
name = "Lux Capital"
url = "https://jobs.luxcapital.com"
"""

NOVACELL_ASHBY = {"jobs": [{"id": "abc-123", "title": "Senior Computational Biologist", "location": "Remote - Europe",
                            "isRemote": True, "jobUrl": "https://jobs.ashbyhq.com/novacell/abc-123"}]}


def test_investor_board_job_is_reported_and_its_company_learned(tmp_path: Path):
    cfg = tmp_path / "c.toml"
    cfg.write_text(VC_CONFIG)
    state = tmp_path / "s.json"
    pages = {"https://jobs.luxcapital.com/jobs?q=computational+biology": getro_html(GETRO_ITEMS)}
    fetch = site_fetch(pages, {("ashby", "novacell"): NOVACELL_ASHBY})

    report, n_new = jw.run(cfg, state, None, False, fetch, today=date(2026, 10, 19))
    assert n_new == 1 and "Senior Computational Biologist" in report and "Remote, with a Europe signal" in report
    assert "Learned 1 new relevant company" in report and "**NovaCell** → ashby/novacell" in report
    assert jw.load_state(state)["learned"]["ashby:novacell"]["company"] == "NovaCell"

    # Next run: the learned board is checked directly and the same role is not reported twice.
    report2, n_new2 = jw.run(cfg, state, None, False, fetch, today=date(2026, 10, 20))
    assert n_new2 == 0 and "Learned" not in report2
    assert "2 matching" not in report2                       # one role, even though two sources show it


def test_learned_board_that_vanishes_is_dropped(tmp_path: Path):
    cfg = tmp_path / "c.toml"
    cfg.write_text('[filters]\ninclude_titles=["x"]\n[vc_boards]\nenabled = false\n')
    state = tmp_path / "s.json"
    jw.save_state(state, {"seen": {}, "resolved": {}, "learned": {
        "ashby:gone": {"ats": "ashby", "slug": "gone", "company": "Gone Bio", "via": "x", "first_seen": "2026-10-01"}}})
    report, _ = jw.run(cfg, state, None, False, fake_fetch({}), today=date(2026, 10, 19))
    assert "no longer exists; dropped it" in report and jw.load_state(state)["learned"] == {}


def test_discovered_board_with_relevant_role_is_learned(tmp_path: Path):
    dfile = tmp_path / "d.json"
    dfile.write_text(json.dumps({"boards": {"greenhouse:acme": {"ats": "greenhouse", "slug": "acme"}}}))
    cfg = tmp_path / "c.toml"
    cfg.write_text(f'[filters]\ninclude_titles=["bioinformatic"]\n[discovery]\nenabled=true\nfile="{dfile.as_posix()}"\n')
    state = tmp_path / "s.json"
    report, _ = jw.run(cfg, state, None, False, fake_fetch({("greenhouse", "acme"): GREENHOUSE}), today=date(2026, 10, 19))
    assert "greenhouse:acme" in jw.load_state(state)["learned"]
    learned = tomllib.loads(jw.learned_as_toml(jw.load_state(state)))["company"]
    assert learned == [{"name": "acme", "ats": "greenhouse", "slug": "acme"}]


# ----------------------------------------------------------------- YC import and extra company files

YC_SAMPLE = [
    {"name": "Helix Fold", "website": "https://helixfold.bio", "status": "Active", "tags": ["AI-powered Drug Discovery"],
     "batch": "W25", "one_liner": "Protein design"},
    {"name": "Payroll Co", "website": "https://payroll.co", "status": "Active", "tags": ["Fintech"]},
    {"name": "Old Bio", "website": "https://oldbio.com", "status": "Inactive", "tags": ["Biotech"]},
    {"name": "Dx Labs", "website": "https://www.dxlabs.com", "status": "Active", "tags": [],
     "subindustry": "Healthcare -> Diagnostics", "batch": "S24", "one_liner": 'Blood "tests"'},
    {"name": "Benchling", "website": "https://benchling.com", "status": "Active", "tags": ["Biotech"]},
]


def test_yc_import_filters_and_skips_companies_already_listed(tmp_path: Path):
    out = tmp_path / "companies_yc.toml"
    n = jw.write_yc_companies(YC_SAMPLE, out, exclude_domains={"benchling.com"}, today=date(2026, 10, 20))
    parsed = tomllib.loads(out.read_text())["company"]
    assert n == 2 and [c["name"] for c in parsed] == ["Dx Labs", "Helix Fold"]
    assert jw.generated_date(out) == date(2026, 10, 20)


def test_load_companies_merges_extra_files_without_duplicates(tmp_path: Path):
    (tmp_path / "extra.toml").write_text('[[company]]\nname = "Seqera"\nwebsite = "https://seqera.io"\n'
                                         '[[company]]\nname = "Seqera Labs"\nwebsite = "https://www.seqera.io"\n'
                                         '[[company]]\nname = "Helix Fold"\nwebsite = "https://helixfold.bio"\n')
    cfg = {"company": [{"name": "Seqera", "website": "https://seqera.io"}],
           "sources": {"company_files": ["extra.toml", "missing.toml"]}}
    assert [c["name"] for c in jw.load_companies(cfg, tmp_path)] == ["Seqera", "Helix Fold"]


BROAD_JOBS = {"jobs": [
    {"id": 20 + i, "title": f"Data Scientist {n}", "location": {"name": "Remote"},
     "absolute_url": f"https://job-boards.greenhouse.io/acme/jobs/{20 + i}",
     "content": "&lt;p&gt;Remote from anywhere in Europe (CET hours).&lt;/p&gt;",
     "updated_at": f"2026-10-1{i}T00:00:00-04:00"}
    for i, n in enumerate("ABC", start=1)
] + [GREENHOUSE["jobs"][1]]}


def broad_config(extra: str = "") -> str:
    return f"""
[filters]
include_titles = ["computational biolog"]
broad_titles = ["scientist"]
{extra}
verdicts = ["europe-remote", "remote-unclear"]
[[company]]
name = "Acme"
ats = "greenhouse"
slug = "acme"
"""


def test_broad_titles_get_their_own_section_and_are_reported_once(tmp_path: Path):
    cfg = tmp_path / "companies.toml"; cfg.write_text(broad_config())
    state = tmp_path / "state.json"
    fetch = fake_fetch({("greenhouse", "acme"): GREENHOUSE})

    report, n_new = jw.run(cfg, state, None, False, fetch, today=date(2026, 10, 19))
    head, _, broad = report.partition("## Broader matches")
    assert n_new == 1 and "Bioinformatics Scientist" in broad and "Bioinformatics Scientist" not in head
    assert "### Remote, with a Europe signal" in broad
    assert "+ 1 broader matches" in report
    assert "acme" not in json.loads(state.read_text())["learned"]    # broad matches teach nothing
    assert jw.run(cfg, state, None, False, fetch, today=date(2026, 10, 20))[1] == 0


def test_without_broad_titles_nothing_changes(tmp_path: Path):
    cfg = tmp_path / "companies.toml"; cfg.write_text(broad_config().replace('broad_titles = ["scientist"]', ""))
    report, n_new = jw.run(cfg, tmp_path / "s.json", None, False, fake_fetch({("greenhouse", "acme"): GREENHOUSE}),
                           today=date(2026, 10, 19))
    assert n_new == 0 and "Broader matches" not in report


def test_broad_matches_are_capped_newest_first_and_the_rest_wait(tmp_path: Path):
    cfg = tmp_path / "companies.toml"; cfg.write_text(broad_config("broad_max = 2"))
    state = tmp_path / "state.json"
    fetch = fake_fetch({("greenhouse", "acme"): BROAD_JOBS})

    report, n1 = jw.run(cfg, state, None, False, fetch, today=date(2026, 10, 19))
    assert n1 == 2 and "Data Scientist C" in report and "Data Scientist B" in report
    assert "Data Scientist A" not in report and "2 more broader matches" in report
    report2, n2 = jw.run(cfg, state, None, False, fetch, today=date(2026, 10, 20))
    assert n2 == 2 and "Data Scientist A" in report2 and "Bioinformatics Scientist" in report2 and "more broader" not in report2
    assert jw.run(cfg, state, None, False, fetch, today=date(2026, 10, 21))[1] == 0


def test_broad_matches_with_a_bio_connection_are_listed_first(tmp_path: Path):
    jobs = {"jobs": [
        {"id": 31, "title": "Data Scientist", "location": {"name": "Remote"},
         "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/31",
         "content": "&lt;p&gt;Remote in Europe. We analyse genomics data for drug discovery.&lt;/p&gt;",
         "updated_at": "2026-10-10T00:00:00-04:00"},
        {"id": 32, "title": "Data Scientist, Pricing", "location": {"name": "Remote"},
         "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/32",
         "content": "&lt;p&gt;Remote in Europe. Pricing for a payments app; one genomics mention.&lt;/p&gt;",
         "updated_at": "2026-10-12T00:00:00-04:00"},
        {"id": 33, "title": "Biostatistics Scientist", "location": {"name": "Remote"},
         "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/33",
         "content": "&lt;p&gt;Remote in Europe.&lt;/p&gt;", "updated_at": "2026-10-11T00:00:00-04:00"},
    ]}
    fetch = fake_fetch({("greenhouse", "acme"): jobs})
    hints = 'bio_hints = ["biostat", "genom", "drug discovery"]\n'
    state = tmp_path / "state.json"

    # Cap of 1: the slot goes to a bio-connected role, although the pricing job is the newest.
    cfg = tmp_path / "companies.toml"; cfg.write_text(broad_config(hints + "broad_max = 1"))
    report, n = jw.run(cfg, state, None, False, fetch, today=date(2026, 10, 19))
    assert n == 1 and "Pricing" not in report and "(1 with a possible bio connection)" in report
    assert "### Possible bio connection" in report and "Other broader matches" not in report

    # No cap: the rest follow. A single description hit ("genomics" once) is not a bio connection.
    cfg.write_text(broad_config(hints + "broad_max = 10"))
    report2, n2 = jw.run(cfg, state, None, False, fetch, today=date(2026, 10, 20))
    assert n2 == 2
    bio_part, _, other_part = report2.partition("### Other broader matches")
    assert "### Possible bio connection" in bio_part and "Pricing" not in bio_part and "Pricing" in other_part
    assert "bio connection:" not in other_part


STUDENT_JOBS = {"jobs": [
    {"id": 41, "title": "Data Analyst Intern", "location": {"name": "Remote, Europe"},
     "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/41", "content": "", "updated_at": "2026-10-10T00:00:00-04:00"},
    {"id": 42, "title": "Marketing Intern", "location": {"name": "Remote, Europe"},
     "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/42", "content": "", "updated_at": "2026-10-11T00:00:00-04:00"},
    {"id": 43, "title": "Bioinformatics Working Student", "location": {"name": "Prague, Czechia"},
     "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/43", "content": "", "updated_at": "2026-10-12T00:00:00-04:00"},
    {"id": 44, "title": "Data Science Intern", "location": {"name": "Remote"},
     "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/44",
     "content": "&lt;p&gt;You must be authorized to work in the United States.&lt;/p&gt;", "updated_at": "2026-10-13T00:00:00-04:00"},
    {"id": 45, "title": "Research Intern", "location": {"name": "Berlin, Germany"},
     "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/45", "content": "", "updated_at": "2026-10-14T00:00:00-04:00"},
    {"id": 46, "title": "Senior Data Analyst Intern", "location": {"name": "Remote, Europe"},
     "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/46", "content": "", "updated_at": "2026-10-15T00:00:00-04:00"},
]}

STUDENTS = """
[students]
enabled = true
titles = ["\\\\bintern(ship)?s?\\\\b", "working student"]
exclude = ["senior"]
topics = ["data", "bioinformat", "research"]
local = "prague|praha|czech"
"""


def student_config(extra: str = "") -> str:
    return f"""
[filters]
include_titles = ["bioinformatic"]
exclude_titles = ["\\\\bintern\\\\b"]
verdicts = ["europe-remote", "remote-unclear"]
{STUDENTS}{extra}
[[company]]
name = "Acme"
ats = "greenhouse"
slug = "acme"
"""


def test_student_section_picks_profile_roles_in_europe_or_prague(tmp_path: Path):
    cfg = tmp_path / "companies.toml"; cfg.write_text(student_config())
    report, n = jw.run(cfg, tmp_path / "s.json", None, False, fake_fetch({("greenhouse", "acme"): STUDENT_JOBS}),
                       today=date(2026, 10, 19))
    head, _, section = report.partition("## Student, internship and junior roles (Europe-friendly)")
    assert n == 2 and "+ 2 student/junior roles" in report
    assert "Data Analyst Intern" in section and "profile match: data" in section
    assert "Bioinformatics Working Student" in section and "### European office, not flagged remote" in section
    for left_out in ("Marketing Intern", "Data Science Intern", "Research Intern", "Senior Data Analyst Intern"):
        assert left_out not in report                  # no profile topic / US-only / Berlin on-site / excluded word
    assert head.count("Bioinformatics Working Student") == 0   # a student role is not repeated in the main section


def test_student_section_is_off_unless_enabled_and_reports_each_role_once(tmp_path: Path):
    cfg = tmp_path / "companies.toml"; cfg.write_text(student_config().replace("enabled = true", "enabled = false"))
    report, _ = jw.run(cfg, tmp_path / "s.json", None, False, fake_fetch({("greenhouse", "acme"): STUDENT_JOBS}),
                       today=date(2026, 10, 19))
    assert "Student, internship and junior" not in report
    cfg.write_text(student_config())
    state = tmp_path / "state.json"
    fetch = fake_fetch({("greenhouse", "acme"): STUDENT_JOBS})
    assert jw.run(cfg, state, None, False, fetch, today=date(2026, 10, 19))[1] == 2
    assert jw.run(cfg, state, None, False, fetch, today=date(2026, 10, 20))[1] == 0


def test_student_roles_are_capped_newest_first(tmp_path: Path):
    cfg = tmp_path / "companies.toml"; cfg.write_text(student_config().replace("local =", "max = 1\nlocal ="))
    state = tmp_path / "state.json"
    fetch = fake_fetch({("greenhouse", "acme"): STUDENT_JOBS})
    report, n = jw.run(cfg, state, None, False, fetch, today=date(2026, 10, 19))
    assert n == 1 and "Bioinformatics Working Student" in report and "1 more student/junior" in report
    report2, n2 = jw.run(cfg, state, None, False, fetch, today=date(2026, 10, 20))
    assert n2 == 1 and "Data Analyst Intern" in report2


def lang_job(title: str, text: str) -> "jw.Job":
    return jw.Job("c", "greenhouse", "1", title, [], None, "u", text)


def test_language_check_keeps_english_and_spanish_and_drops_the_rest():
    ok = {"en", "es"}
    german = lang_job("Werkstudent Datenanalyse (m/w/d)", "Wir suchen ab sofort eine Werkstudentin für unser Team. "
                      "Du unterstützt uns bei der Auswertung von Daten und der Erstellung von Berichten. Wir bieten dir ein junges Team.")
    czech = lang_job("Stážista data analytik", "Hledáme stážistu do našeho týmu. Pozice je pro studenty, kteří jsou "
                     "připraveni pracovat s daty. Naše firma nabízí flexibilní práci a také vzdělávání.")
    spanish = lang_job("Prácticas análisis de datos", "Buscamos una persona para prácticas en nuestro equipo. "
                       "Trabajarás con los analistas para crear informes y participarás en los proyectos de la empresa.")
    english = lang_job("Data Intern", "We are looking for an intern to join our data team and you will work with our analysts.")
    assert not jw.language_ok(german, ok) and not jw.language_ok(czech, ok)
    assert jw.language_ok(spanish, ok) and jw.language_ok(english, ok)
    assert jw.language_ok(lang_job("Data Intern", ""), ok)                      # nothing to judge: keep


def test_language_requirements_drop_the_role_but_nice_to_have_does_not():
    ok = {"en", "es"}
    assert not jw.language_ok(lang_job("Data Intern", "You will support our team. Fluent German is required for customers."), ok)
    assert not jw.language_ok(lang_job("Research Intern", "Candidates should be fluent in English and Czech. Lab tasks."), ok)
    assert jw.language_ok(lang_job("Data Intern", "You will help our data team. German is a plus but not required."), ok)
    assert jw.language_ok(lang_job("Data Intern", "Fluent English is required. You will join our analysts."), ok)


def test_student_section_applies_the_language_filter_only_when_configured(tmp_path: Path):
    german = dict(STUDENT_JOBS["jobs"][0], id=51, title="Data Analyst Intern",
                  absolute_url="https://job-boards.greenhouse.io/acme/jobs/51",
                  content="&lt;p&gt;Wir suchen ab sofort eine Werkstudentin für unser Team. Du unterstützt uns bei der "
                          "Auswertung von Daten und der Erstellung von Berichten. Wir bieten dir ein junges Team.&lt;/p&gt;")
    fetch = fake_fetch({("greenhouse", "acme"): {"jobs": [german]}})
    cfg = tmp_path / "companies.toml"
    cfg.write_text(student_config())                                            # no `languages`: not filtered
    assert jw.run(cfg, tmp_path / "a.json", None, False, fetch, today=date(2026, 10, 19))[1] == 1
    cfg.write_text(student_config().replace("exclude =", 'languages = ["en", "es"]\nexclude ='))
    assert jw.run(cfg, tmp_path / "b.json", None, False, fetch, today=date(2026, 10, 19))[1] == 0


EARLY_CAREER = {
    "titles": ["\\bintern(ship)?s?\\b", "\\bjunior\\b", "entry[- ]level", "\\bgraduate\\b"],
    "exclude": ["senior"], "topics": ["data", "analy", "biolog", "research"],
    "verdicts": ["europe-remote", "remote-unclear"],
    "exclude_text": ["germany[- ]based", "based in germany"], "local": "prague|praha", "languages": ["en", "es"],
}
ENGLISH = "We are a small team and you will work with our analysts on data projects for our customers. "


def early(title: str, locations: list[str], remote: bool | None, text: str = ENGLISH) -> bool:
    return bool(jw.student_roles([jw.Job("c", "greenhouse", "1", title, locations, remote, "u", text)], EARLY_CAREER, []))


def test_junior_and_entry_level_titles_count_when_they_fit_the_profile():
    assert early("Junior Data Analyst", ["Remote, Europe"], True)
    assert early("Graduate Research Scientist, Biology", ["Remote, Europe"], True)
    assert early("Entry-level Health Research Analyst", ["Remote, EMEA"], True)
    assert not early("Junior Backend Developer", ["Remote, Europe"], True)       # no profile topic
    assert not early("Senior Data Analyst", ["Remote, Europe"], True)            # excluded word


def test_remote_must_be_open_across_europe_not_limited_to_one_country():
    assert early("Junior Data Analyst", ["Remote, Europe"], True)
    assert early("Junior Data Analyst", ["Remote - Czechia"], True)
    assert early("Junior Data Analyst", ["Remote, Anywhere"], True)
    assert not early("Junior Data Analyst", ["Remote, Germany"], True)
    assert not early("Junior Data Analyst", ["Berlin, Germany"], None)
    assert not early("Junior Data Analyst", ["Remote, Hungary; Remote, Poland; Remote, Serbia"], True)
    assert not early("Junior Data Analyst", ["Remote"], True)                    # region not stated
    assert early("Junior Data Analyst", ["Prague, Czechia"], None)               # on-site in Prague still counts
    assert early("Junior Data Analyst", ["Remote"], True, ENGLISH + "Work remotely from anywhere in Europe.")


def test_germany_tied_and_other_language_postings_are_dropped_for_junior_roles():
    assert not early("Junior Data Analyst", ["Remote, EU"], True, ENGLISH + "The role is Germany-based.")
    assert not early("Junior Data Analyst", ["Remote, EMEA"], True, ENGLISH + "Fluent German is required.")
    assert not early("Junior Data Analyst", ["Remote, EMEA"], True, ENGLISH + "French required.")
    assert early("Junior Data Analyst", ["Remote, EMEA"], True, ENGLISH + "German is a plus.")


GERMAN_TEXT = ("&lt;p&gt;Wir suchen ab sofort eine Bioinformatikerin für unser Team. Du unterstützt uns bei der "
               "Auswertung von Daten und der Erstellung von Berichten. Wir bieten dir ein junges Team.&lt;/p&gt;")


def test_language_filter_applies_to_main_and_broader_sections_when_configured(tmp_path: Path):
    jobs = {"jobs": [
        {"id": 61, "title": "Bioinformatics Scientist", "location": {"name": "Remote, Europe"},
         "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/61", "content": GERMAN_TEXT},
        {"id": 62, "title": "Data Scientist", "location": {"name": "Remote, Europe"},
         "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/62", "content": GERMAN_TEXT},
        {"id": 63, "title": "Bioinformatics Analyst", "location": {"name": "Remote, Europe"},
         "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/63",
         "content": "&lt;p&gt;Fluent German is required. You will join our team and work with our scientists.&lt;/p&gt;"},
        {"id": 64, "title": "Bioinformatics Engineer", "location": {"name": "Remote, Europe"},
         "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/64",
         "content": "&lt;p&gt;We are a team of scientists and you will build pipelines for our lab.&lt;/p&gt;"},
    ]}
    cfg = tmp_path / "companies.toml"
    base = ('[filters]\ninclude_titles = ["bioinformatic"]\nbroad_titles = ["data scientist"]\n'
            'verdicts = ["europe-remote"]\n{}\n[[company]]\nname = "Acme"\nats = "greenhouse"\nslug = "acme"\n')
    fetch = fake_fetch({("greenhouse", "acme"): jobs})
    cfg.write_text(base.format(""))
    assert jw.run(cfg, tmp_path / "a.json", None, False, fetch, today=date(2026, 10, 19))[1] == 4     # nothing filtered
    cfg.write_text(base.format('languages = ["en", "es"]'))
    report, n = jw.run(cfg, tmp_path / "b.json", None, False, fetch, today=date(2026, 10, 19))
    assert n == 1 and "Bioinformatics Engineer" in report
    assert "Auswertung" not in report and "Bioinformatics Analyst" not in report and "Data Scientist" not in report


def test_language_check_covers_languages_beyond_german_french_and_czech():
    ok = {"en", "es"}
    swedish = lang_job("Praktikant dataanalys", "Vi söker en praktikant till vårt team. Du kommer att arbeta med data och "
                       "analys och är en del av vårt team. Vi erbjuder en rolig arbetsplats för dig som vill lära dig mer.")
    hungarian = lang_job("Adatelemző gyakornok", "Egy gyakornokot keresünk a csapatunkba, aki hogy segít a munka során. "
                         "Nem szükséges tapasztalat, és a csapat nagyon barátságos.")
    russian = lang_job("Стажёр аналитик данных", "Мы ищем стажёра в нашу команду аналитиков данных. Вы будете работать с данными.")
    greek = lang_job("Ασκούμενος αναλυτής", "Αναζητούμε ασκούμενο για την ομάδα δεδομένων μας και θα εργαστείτε με αναλυτές.")
    for posting in (swedish, hungarian, russian, greek):
        assert not jw.language_ok(posting, ok)
    base = "You will join our data team and work with analysts. "
    assert not jw.language_ok(lang_job("Data Intern", base + "Fluent Swedish is required."), ok)
    assert not jw.language_ok(lang_job("Data Intern", base + "A Hungarian speaker is a must."), ok)
    assert not jw.language_ok(lang_job("Data Intern", base + "Good Slovak is mandatory."), ok)
    assert jw.language_ok(lang_job("Data Intern", base + "Hindi is a plus."), ok)
    assert jw.language_ok(lang_job("Data Intern", base + "Hungarian is nice to have."), ok)


def test_czech_is_accepted_when_allowed_but_not_for_english_spanish_only():
    czech = lang_job("Datový analytik", "Hledáme analytika do našeho týmu. Pozice je pro lidi, kteří jsou připraveni "
                     "pracovat s daty. Naše firma nabízí flexibilní práci a také vzdělávání.")
    needs_czech = lang_job("Data Analyst", "You will join our data team and work with analysts. Fluent Czech is required.")
    assert jw.language_ok(czech, {"en", "es", "cs"}) and jw.language_ok(needs_czech, {"en", "es", "cs"})
    assert not jw.language_ok(czech, {"en", "es"}) and not jw.language_ok(needs_czech, {"en", "es"})
    german = lang_job("Datenanalyst", "Wir suchen ab sofort einen Analysten für unser Team. Du unterstützt uns bei der "
                      "Auswertung von Daten und der Erstellung von Berichten. Wir bieten dir ein junges Team.")
    assert not jw.language_ok(german, {"en", "es", "cs"})


def test_czech_posting_is_kept_in_main_section_but_not_in_students(tmp_path: Path):
    czech_text = ("&lt;p&gt;Hledáme bioinformatika do našeho týmu. Pozice je pro lidi, kteří jsou připraveni pracovat "
                  "s daty. Naše firma nabízí flexibilní práci a také vzdělávání.&lt;/p&gt;")
    jobs = {"jobs": [{"id": 71, "title": "Bioinformatics Intern", "location": {"name": "Remote, Europe"},
                      "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/71", "content": czech_text},
                     {"id": 72, "title": "Bioinformatics Scientist", "location": {"name": "Remote, Europe"},
                      "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/72", "content": czech_text}]}
    cfg = tmp_path / "companies.toml"
    cfg.write_text('[filters]\ninclude_titles = ["bioinformatic"]\nexclude_titles = ["\\\\bintern\\\\b"]\n'
                   'verdicts = ["europe-remote"]\nlanguages = ["en", "es", "cs"]\n'
                   '[students]\nenabled = true\ntitles = ["\\\\bintern\\\\b"]\ntopics = ["bioinformat"]\n'
                   'verdicts = ["europe-remote"]\nlanguages = ["en", "es"]\n'
                   '[[company]]\nname = "Acme"\nats = "greenhouse"\nslug = "acme"\n')
    report, n = jw.run(cfg, tmp_path / "s.json", None, False, fake_fetch({("greenhouse", "acme"): jobs}),
                       today=date(2026, 10, 19))
    assert n == 1 and "Bioinformatics Scientist" in report and "Bioinformatics Intern" not in report


def ashby_job(**kw) -> "jw.Job":
    base = {"id": "x1", "title": "Computational Biologist", "location": "London", "isListed": True,
            "jobUrl": "https://jobs.ashbyhq.com/acme/x1", "descriptionPlain": "Join the team.", "publishedAt": "2026-10-01T00:00:00Z"}
    return jw.classify(jw.parse_ashby("Acme", {"jobs": [{**base, **kw}]}, "ashby", "acme")[0])


def test_ashby_remote_flag_alone_is_not_trusted():
    j = ashby_job(isRemote=True)                                   # office city, no workplaceType
    assert j.verdict == "flag-only" and not j.remote_flag and "office" in " ".join(j.reasons)
    assert ashby_job(isRemote=True, workplaceType="Hybrid").verdict == "europe-onsite"
    assert ashby_job(isRemote=True, workplaceType="OnSite").verdict == "europe-onsite"
    assert ashby_job(isRemote=True, workplaceType="Remote").verdict == "country-remote"     # remote, UK only
    assert ashby_job(workplaceType="Remote").verdict == "country-remote"
    assert ashby_job(isRemote=True, location="London; Remote").verdict == "remote-unclear"  # the location says it too
    assert ashby_job(isRemote=False).verdict == "europe-onsite"


def test_hybrid_location_overrides_remote_wording_in_the_description():
    hybrid = jw.Job("c", "greenhouse", "1", "Data Scientist", ["Hybrid - Helsinki, Finland"], None, "u",
                    "This is a remote role for the right person.")
    assert jw.classify(hybrid).verdict == "europe-onsite"
    both = jw.Job("c", "greenhouse", "2", "Data Scientist", ["Hybrid - Helsinki; Remote, Finland"], None, "u", "")
    assert jw.classify(both).verdict == "country-remote"
    titled = jw.Job("c", "greenhouse", "3", "Data Scientist (Hybrid)", ["Paris, France"], None, "u", "Work remotely sometimes.")
    assert jw.classify(titled).verdict == "europe-onsite"


def test_flag_only_roles_are_hidden_but_counted_and_can_be_enabled(tmp_path: Path):
    ashby = {"jobs": [
        {"id": "f1", "title": "Computational Biologist", "location": "London", "isListed": True, "isRemote": True,
         "jobUrl": "https://jobs.ashbyhq.com/acme/f1", "descriptionPlain": ""},
        {"id": "f2", "title": "Bioinformatics Scientist", "location": "Remote, Europe", "isListed": True,
         "workplaceType": "Remote", "jobUrl": "https://jobs.ashbyhq.com/acme/f2", "descriptionPlain": ""},
    ]}
    cfg = tmp_path / "companies.toml"
    base = ('[filters]\ninclude_titles = ["computational biolog", "bioinformatic"]\nverdicts = [{}]\n'
            '[[company]]\nname = "Acme"\nats = "ashby"\nslug = "acme"\n')
    fetch = fake_fetch({("ashby", "acme"): ashby})
    cfg.write_text(base.format('"europe-remote", "remote-unclear"'))
    report, n = jw.run(cfg, tmp_path / "a.json", None, False, fetch, today=date(2026, 10, 19))
    assert n == 1 and "Bioinformatics Scientist" in report and "Computational Biologist" not in report
    assert "1 matching roles are hidden" in report
    cfg.write_text(base.format('"europe-remote", "remote-unclear", "flag-only"'))
    report2, n2 = jw.run(cfg, tmp_path / "b.json", None, False, fetch, today=date(2026, 10, 19))
    assert n2 == 2 and "Remote flag only, office location (verify)" in report2 and "hidden" not in report2


# --------------------------------------------------------------------------- scope: where the remote work may be done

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
    assert scope_of(["Remote - London, UK"]) == ("europe-single", "country-remote")
    assert jw.split_locations(["Zurich ; Boston| Remote, Germany"]) == ["Zurich", "Boston", "Remote, Germany"]


# --------------------------------------------------------------------------- model reading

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
YES = {"where_kind": "europe_wide", "countries": [], "basis": "stated", "where": "any EU country",
       "employment": "employer_of_record", "quote": "You can work from any EU country through our employer of record."}


FULL = {**YES, "seniority": "senior", "salary": "EUR 90.000 – 110.000 gross p.a.",
        "summary": "Builds single-cell analysis pipelines for a drug discovery team.", "skills": ["Python", "scRNA-seq"]}


def reading(kind, countries=(), basis="stated", quote="We are remote-first.", where="somewhere"):
    return {"where_kind": kind, "countries": list(countries), "basis": basis, "where": where,
            "employment": "unstated", "quote": quote}


def read_job(locations=("Remote",), text=POSTING, flag=None):
    return jw.classify(jw.Job("Acme", "ashby", "1", "Bioinformatician", list(locations), flag, "u", text))


def test_ask_model_sends_the_posting_and_returns_the_answer():
    client = FakeClient(answer=FULL)
    assert jw.ask_model(read_job(), client) == FULL
    call = client.messages.calls[0]
    assert call["model"] == "claude-haiku-5-5"
    assert call["output_config"]["format"]["type"] == "json_schema"
    assert "temperature" not in call and "thinking" not in call
    assert POSTING in call["messages"][0]["content"] and "Bioinformatician" in call["messages"][0]["content"]


def test_ask_model_marks_a_cut_posting_and_survives_failures():
    client = FakeClient(answer=FULL)
    jw.ask_model(read_job(text="x" * 20000), client)
    sent = client.messages.calls[0]["messages"][0]["content"]
    assert "x" * 12000 in sent and "x" * 12001 not in sent and "cut at 12,000 characters" in sent
    assert jw.ask_model(read_job(), FakeClient(answer=FULL, stop="refusal")) is None
    assert jw.ask_model(read_job(), FakeClient(answer=FULL, stop="max_tokens")) is None
    assert jw.ask_model(read_job(), FakeClient(error=RuntimeError("network down"))) is None
    assert jw.ask_model(read_job(text=""), FakeClient(answer=FULL)) is None      # nothing to read


def test_quote_must_appear_in_the_posting():
    j = read_job()
    assert jw.quote_found("you can work  from any EU country", j)               # case and spacing
    assert jw.quote_found("We are remote‑first.", j)                         # typographic hyphen
    assert not jw.quote_found("Open to candidates in Czechia.", j)
    assert not jw.quote_found("", j)


def test_reading_places_a_role_by_where_it_may_be_done():
    def after(locations, answer, flag=None):
        j = jw.apply_reading(read_job(locations, flag=flag), answer)
        return j.verdict, bool(j.verify)
    # the model names the places; the same place tables as the rules sort them
    assert after(["Remote"], YES) == ("europe-remote", False)
    assert after(["Remote"], reading("worldwide")) == ("europe-remote", False)
    assert after(["Remote"], reading("listed_countries", ["Americas", "EMEA"])) == ("europe-remote", False)
    assert after(["Remote"], reading("listed_countries", ["Cyprus", "Czech Republic"])) == ("europe-remote", False)
    assert after(["Remote"], reading("listed_countries", ["UK", "Spain", "Germany"])) == ("europe-partial", False)
    assert after(["Remote"], reading("listed_countries", ["Germany"])) == ("country-remote", False)
    assert after(["Remote"], reading("us_canada")) == ("us-remote", False)
    assert after(["Remote"], reading("listed_countries", ["NYC", "San Francisco, CA"])) == ("us-remote", False)
    assert after(["Remote"], reading("other_region", ["Vietnam"])) == ("elsewhere-remote", False)
    assert after(["Remote"], reading("listed_countries", ["Kazakhstan"])) == ("elsewhere-remote", False)   # named, unknown
    assert after(["Remote"], reading("office_only", ["London"])) == ("office-required", False)
    assert after(["Remote"], reading("unstated")) == ("remote-unclear", False)
    # inferred, not stated: shown where the model puts it, with a note
    assert after(["Remote"], reading("worldwide", basis="implied")) == ("europe-remote", True)
    # the model may promote a role the rules tied to one country, with a note
    assert after(["Remote, Germany"], YES) == ("europe-remote", True)
    assert after(["Remote, Germany"], reading("listed_countries", ["Germany"])) == ("country-remote", False)
    # a role the rules put in the top group is never moved down by the model, only flagged
    assert after(["Remote, Europe"], reading("us_canada")) == ("europe-remote", True)
    assert after(["Remote, Europe"], reading("office_only", ["London"])) == ("europe-remote", True)
    # a claim of "home named" needs a home place in what the model returned
    assert after(["Remote"], reading("home_named", ["Vietnam"], quote="We are remote-first.")) == ("elsewhere-remote", False)
    # nothing usable: the rules stand
    assert after(["Remote"], {**YES, "quote": "Invented sentence."}) == ("remote-unclear", False)
    assert after(["Remote"], None) == ("remote-unclear", False)
    j = jw.apply_reading(read_job(), YES)
    assert j.reading == YES and j.where == "Europe"
    assert j.reasons[-1] == 'model (stated, employer of record): "You can work from any EU country through our employer of record."'
    # the "where" line is built from the places the model named, so it stays short
    w = lambda r: jw.apply_reading(read_job(), r).where
    assert w(reading("listed_countries", ["UK", "Spain", "Germany"], where="a very long sentence " * 9)) == "UK, Spain, Germany"
    assert w(reading("worldwide")) == "anywhere" and w(reading("unstated")) == "" and w(reading("us_canada")) == "US or Canada"
    assert w(reading("office_only", ["London", "Toronto"])) == "office in London, Toronto"
    assert w(reading("europe_wide", ["EMEA"])) == "EMEA"
    assert jw.apply_reading(read_job(), reading("unstated")).reasons[-1] == 'model (stated): "We are remote-first."'


def test_rules_alone_also_say_where():
    assert jw.classify(jw.Job("c", "ashby", "1", "t", ["Remote, Germany", "Remote - Poland"], None, "u", "x")).where == "Germany, Poland"
    assert jw.classify(jw.Job("c", "ashby", "1", "t", ["Remote - US"], None, "u", "x")).where == "US or Canada"
    assert jw.classify(jw.Job("c", "ashby", "1", "t", ["Remote"], None, "u", "x")).where == ""


import pytest


@pytest.fixture(autouse=True)
def _no_api_key(monkeypatch):
    """Tests are offline: a key in the environment must never reach a run that was not given a fake client."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


def test_reader_reads_new_roles_once_and_caches(tmp_path: Path):
    state, client = {"readings": {}}, FakeClient(answer=FULL)
    reader = jw.Reader(state, client, cap=5, today=date(2026, 11, 23))
    assert reader(read_job(), new=True).verdict == "europe-remote"
    assert reader(read_job(), new=True).verdict == "europe-remote"              # from the cache
    assert reader(read_job(), new=False).verdict == "europe-remote"             # cached answer applies to old roles
    assert len(client.messages.calls) == 1 and reader.read == 1
    assert state["readings"]["ashby:Acme:1"]["where_kind"] == "europe_wide"
    assert state["readings"]["ashby:Acme:1"]["date"] == "2026-11-23"


def test_reader_respects_the_cap_and_skips_what_it_should():
    client = FakeClient(answer=FULL)
    reader = jw.Reader({"readings": {}}, client, cap=0, today=date(2026, 11, 23))
    assert reader(read_job(), new=True).verdict == "remote-unclear" and reader.unread == 1
    reader = jw.Reader({"readings": {}}, client, cap=5, today=date(2026, 11, 23))
    reader(read_job(), new=False)                                               # old and never read: left alone
    reader(jw.classify(jw.Job("Acme", "ashby", "9", "t", ["Berlin"], None, "u", POSTING.replace("remote", "office"))), new=True)   # not a remote role
    reader(read_job(text=""), new=True)                                         # no description
    assert client.messages.calls == [] and reader.unread == 0


def test_reader_without_a_client_or_with_a_failing_one_keeps_rule_verdicts():
    reader = jw.Reader({"readings": {}}, None, cap=5, today=date(2026, 11, 23))
    assert reader(read_job(), new=True).verdict == "remote-unclear" and reader.unread == 1
    state = {"readings": {}}
    reader = jw.Reader(state, FakeClient(error=RuntimeError("401")), cap=5, today=date(2026, 11, 23))
    assert reader(read_job(), new=True).verdict == "remote-unclear"
    assert reader.unread == 1 and state["readings"] == {"ashby:Acme:1": {"failed": 1, "date": "2026-11-23"}}


def test_old_state_file_without_readings_loads(tmp_path: Path):
    p = tmp_path / "state.json"
    p.write_text(json.dumps({"seen": {}, "resolved": {}}))
    assert jw.load_state(p)["readings"] == {}


def _reading_board(tmp_path: Path, model_line: str = ""):
    ashby = {"jobs": [
        {"id": "r1", "title": "Bioinformatics Scientist", "location": "Remote", "isListed": True,
         "jobUrl": "https://jobs.ashbyhq.com/acme/r1", "descriptionPlain": POSTING},
        {"id": "r2", "title": "Computational Biologist", "location": "Remote, Germany", "isListed": True,
         "jobUrl": "https://jobs.ashbyhq.com/acme/r2", "descriptionPlain": POSTING},
    ]}
    cfg = tmp_path / "companies.toml"
    cfg.write_text('[filters]\ninclude_titles = ["computational biolog", "bioinformatic"]\n' + model_line +
                   '[[company]]\nname = "Acme"\nats = "ashby"\nslug = "acme"\n')
    return cfg, fake_fetch({("ashby", "acme"): ashby})


def test_run_reads_new_matches_and_reports_the_evidence(tmp_path: Path):
    cfg, fetch = _reading_board(tmp_path)
    client = FakeClient(answer=FULL)
    report, n = jw.run(cfg, tmp_path / "s.json", None, False, fetch, today=date(2026, 11, 23), client=client)
    top = report.split("## Remote, with a Europe signal")[1].split("\n## ")[0]
    assert n == 2 and "Bioinformatics Scientist" in top and "Computational Biologist" in top
    assert "model (stated, employer of record)" in report and report.count("verify:") == 1 and "Model read 2 roles" in report
    assert json.loads((tmp_path / "s.json").read_text())["readings"]["ashby:Acme:r1"]["where_kind"] == "europe_wide"
    report2, _ = jw.run(cfg, tmp_path / "s.json", None, True, fetch, today=date(2026, 11, 24), client=client)
    assert len(client.messages.calls) == 2                                      # nothing is read twice
    assert "Computational Biologist" in report2 and "model (stated, employer of record)" in report2   # cached readings still apply


def test_run_without_a_client_reports_rules_only(tmp_path: Path):
    cfg, fetch = _reading_board(tmp_path, "[model]\nenabled = false\n")
    report, n = jw.run(cfg, tmp_path / "s.json", None, False, fetch, today=date(2026, 11, 23))
    assert n == 1 and "region unclear" in report and "Bioinformatics Scientist" in report and "Model read" not in report
    # nothing is dropped: the Germany-only role is listed under its own heading, with the country
    country = report.split("## Remote, limited to one or two other countries")[1].split("\n## ")[0]
    assert "Computational Biologist" in country and "where: Germany" in country


def test_run_with_a_failing_client_finishes_and_says_what_was_not_read(tmp_path: Path):
    cfg, fetch = _reading_board(tmp_path)
    report, n = jw.run(cfg, tmp_path / "s.json", None, False, fetch, today=date(2026, 11, 23),
                       client=FakeClient(error=RuntimeError("401")))
    assert n == 1 and "region unclear" in report and "2 were not read" in report


def test_scope_weak_europe_hints_in_the_description_do_not_make_a_role_europe_wide():
    # found on live boards: "EMEA" or "CET" somewhere in the text of a role located elsewhere
    assert scope_of(["Singapore", "Korea"], flag=True, text="You will partner with our EMEA team.") == \
        ("elsewhere", "elsewhere-remote")
    assert scope_of(["Germany"], flag=True, text="Covers the EMEA region.") == ("europe-single", "country-remote")
    assert scope_of(["Italy"], flag=True, text="You must be authorised to work in the EU.") == \
        ("europe-single", "country-remote")
    assert scope_of(["Remote"], text="Our team spans EMEA.") == ("none", "remote-unclear")
    j = jw.classify(jw.Job("c", "ashby", "1", "t", ["Remote"], None, "u", "Our team spans EMEA."))
    assert any("emea" in r for r in j.reasons)                                   # still shown as a hint
    assert scope_of(["Germany"], flag=True, text="This role is Europe-based.") == ("europe-wide", "europe-remote")
    assert scope_of(["Remote"], text="You can work remotely from anywhere in Europe.") == ("europe-wide", "europe-remote")


def test_scope_bare_remote_next_to_a_region_entry_takes_that_region():
    assert scope_of(["Remote", "Europe", "United States", "New York"]) == ("europe-wide", "europe-remote")
    assert scope_of(["Remote", "Prague"]) == ("europe-wide", "europe-remote")


def test_scope_more_places_outside_europe():
    for place in ("Uruguay", "Ecuador - Fully Remote", "Paraguay", "Remote - LATAM", "Remote, APAC", "Santo Domingo"):
        assert scope_of([place], flag=True) == ("elsewhere", "elsewhere-remote"), place
    assert scope_of(["Washington, D.C."], flag=True) == ("us", "us-remote")
    assert scope_of(["D.C."], flag=True) == ("us", "us-remote")


# --------------------------------------------------------------------------- findings from the branch review

def test_us_wording_needs_the_country_not_the_pronoun():
    assert scope_of(["Remote - Europe"], text="You must be able to join us for quarterly offsites.") == \
        ("europe-wide", "europe-remote")
    assert scope_of(["Remote"], text="Candidates must be excited to work with us.") == ("none", "remote-unclear")
    assert scope_of(["Remote"], text="You must reside in the US.") == ("us", "us-remote")
    assert scope_of(["Remote"], text="Must be authorized to work in the U.S. without sponsorship.") == ("us", "us-remote")


def test_an_entry_naming_both_the_us_and_europe_is_not_us_only():
    for loc in ("Remote - US or Europe", "Remote - Europe/US", "Remote, US, UK, EU", "Remote - EMEA / Americas",
                "Remote - North America or Europe", "Remote - Europe, Canada", "New York or Remote (EU)",
                "Remote - Worldwide (US hours)", "Remote (Prague, Czechia or Austin, TX)",
                "Remote (United States) / Remote (Europe)"):
        assert scope_of([loc]) == ("europe-wide", "europe-remote"), loc
    assert scope_of(["Remote - US or UK"]) == ("europe-single", "country-remote")
    assert scope_of(["Remote - Cambridge, MA"]) == ("us", "us-remote")           # a US town named like a European one


def test_place_tables_do_not_match_inside_other_words_or_guess_ambiguous_codes():
    assert scope_of(["Berlin-Charlottenburg; Remote"]) == ("none", "remote-unclear")
    assert scope_of(["Remote, DE"]) == ("none", "remote-unclear")
    assert scope_of(["Valletta, MT; Remote"]) == ("none", "remote-unclear")
    assert scope_of(["Remote - Jerome, ID"]) == ("us", "us-remote")


def test_us_boilerplate_does_not_hide_a_role_whose_location_names_europe_or_czechia():
    text = "US applicants must be authorized to work in the United States."
    for locs in (["Remote; Prague"], ["Remote - EMEA"]):
        j = jw.classify(jw.Job("c", "ashby", "1", "t", locs, None, "u", text))
        assert (j.scope, j.verdict) == ("europe-wide", "europe-remote") and "US-only wording" in j.verify, locs


def test_europe_wording_in_the_description_does_not_override_a_location_outside_europe():
    j = jw.classify(jw.Job("c", "ashby", "1", "t", ["Remote - US"], None, "u", "You will support our EU-based customers."))
    assert (j.scope, j.verdict) == ("us", "us-remote") and "Europe" in j.verify
    assert scope_of(["Remote (US)"], text="You will be working across Europe and the US.") == ("us", "us-remote")
    assert scope_of(["Remote"], text="We are a museu-based collective.") == ("none", "remote-unclear")


def test_every_remote_group_is_reported_and_only_the_chosen_ones_notify(tmp_path: Path):
    ashby = {"jobs": [
        {"id": str(i), "title": "Bioinformatics Scientist", "location": loc, "isListed": True,
         "jobUrl": f"https://jobs.ashbyhq.com/acme/{i}", "descriptionPlain": "Build pipelines."}
        for i, loc in enumerate(["Remote, Europe", "Remote", "Remote, Germany", "Remote - US", "Remote - India"])]}
    cfg = tmp_path / "companies.toml"
    cfg.write_text('[filters]\ninclude_titles = ["bioinformatic"]\n[model]\nenabled = false\n'
                   '[[company]]\nname = "Acme"\nats = "ashby"\nslug = "acme"\n')
    fetch = fake_fetch({("ashby", "acme"): ashby})
    report, n = jw.run(cfg, tmp_path / "s.json", None, False, fetch, today=date(2026, 11, 23))
    heads = [l[3:] for l in report.splitlines() if l.startswith("## ")]
    assert heads == ["Remote, with a Europe signal", "Remote, region unclear (ask the recruiter)",
                     "Remote, limited to one or two other countries", "Remote, US or Canada",
                     "Remote, outside Europe and the US"]
    assert n == 2                                                                # Europe + unclear notify; the rest are listed only
    # explicit notify list
    cfg.write_text(cfg.read_text().replace('include_titles = ["bioinformatic"]',
                                           'include_titles = ["bioinformatic"]\nnotify = ["europe-remote"]'))
    assert jw.run(cfg, tmp_path / "t.json", None, False, fetch, today=date(2026, 11, 23))[1] == 1


def test_roles_wait_for_the_next_notification_instead_of_passing_unseen(tmp_path: Path):
    def board(*locs):
        return fake_fetch({("ashby", "acme"): {"jobs": [
            {"id": str(i), "title": "Bioinformatics Scientist", "location": loc, "isListed": True,
             "jobUrl": f"https://jobs.ashbyhq.com/acme/{i}", "descriptionPlain": "Build pipelines."} for i, loc in enumerate(locs)]}})
    cfg = tmp_path / "companies.toml"
    cfg.write_text('[filters]\ninclude_titles = ["bioinformatic"]\n[model]\nenabled = false\n'
                   '[[company]]\nname = "Acme"\nats = "ashby"\nslug = "acme"\n')
    r1, n1 = jw.run(cfg, tmp_path / "s.json", None, False, board("Remote - US"), today=date(2026, 11, 23))
    assert n1 == 0 and "Remote - US" in r1                                       # no notification today
    r2, n2 = jw.run(cfg, tmp_path / "s.json", None, False, board("Remote - US", "Remote, Europe"), today=date(2026, 11, 24))
    assert n2 == 1 and "Remote - US" in r2 and "Remote, Europe" in r2            # the US role rides along with the next one
    r3, n3 = jw.run(cfg, tmp_path / "s.json", None, False, board("Remote - US", "Remote, Europe"), today=date(2026, 11, 25))
    assert n3 == 0 and "Remote - US" not in r3


def test_reader_counts_attempts_against_the_cap_and_stops_after_repeated_failures():
    def jobs(n):
        return [jw.classify(jw.Job("Acme", "ashby", str(i), "Bioinformatician", ["Remote"], None, "u", POSTING)) for i in range(n)]
    client = FakeClient(answer=FULL, stop="max_tokens")
    reader = jw.Reader({"readings": {}}, client, cap=2, today=date(2026, 11, 23))
    for j in jobs(6):
        reader(j, new=True)
    assert len(client.messages.calls) == 2 and reader.unread == 6               # unusable answers still spend the cap
    client = FakeClient(error=RuntimeError("down"))
    reader = jw.Reader({"readings": {}}, client, cap=50, today=date(2026, 11, 23))
    for j in jobs(10):
        reader(j, new=True)
    assert len(client.messages.calls) == 3 and reader.unread == 10              # three failures in a row: stop asking


def test_reader_gives_up_on_a_role_that_never_yields_an_answer():
    state, client = {"readings": {}}, FakeClient(answer=FULL, stop="max_tokens")
    for day in range(23, 29):                                                    # six runs; the role stays new (hidden)
        jw.Reader(state, client, cap=5, today=date(2026, 11, day))(read_job(["Remote, Germany"]), new=True)
    assert len(client.messages.calls) == 3 and state["readings"]["ashby:Acme:1"]["failed"] == 3
    ok = FakeClient(answer=FULL)
    state = {"readings": {"ashby:Acme:1": {"failed": 1, "date": "2026-11-22"}}}
    assert jw.Reader(state, ok, cap=5, today=date(2026, 11, 23))(read_job(), new=True).verdict == "europe-remote"
    state = {"readings": {"ashby:Acme:1": {"czechia": "yes"}}}                   # a damaged entry is ignored, not a crash
    assert jw.Reader(state, None, cap=5, today=date(2026, 11, 23))(read_job(), new=False).verdict == "remote-unclear"


def test_run_says_when_a_key_is_set_but_the_package_is_missing(tmp_path: Path, monkeypatch):
    import sys
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.setitem(sys.modules, "anthropic", None)                          # import anthropic -> ImportError
    cfg, fetch = _reading_board(tmp_path)
    report, n = jw.run(cfg, tmp_path / "s.json", None, False, fetch, today=date(2026, 11, 23))
    assert n == 1 and "anthropic package could not be loaded" in report


def test_no_verify_note_when_the_location_itself_names_europe():
    j = jw.classify(jw.Job("c", "ashby", "1", "t", ["Europe", "Israel (remote)"], True, "u", "Our team is Europe-based."))
    assert (j.verdict, j.verify) == ("europe-remote", "")


# --------------------------------------------------------------------------- application-form location choices

@pytest.fixture(autouse=True)
def _no_form_posts(monkeypatch):
    """Tests are offline: the Ashby form request must never reach the network."""
    monkeypatch.setattr(jw, "post_json", lambda url, body: None)


ASHBY_FORM = {"data": {"jobPosting": {"applicationForm": {"sections": [{"fieldEntries": [
    {"field": {"type": "Location", "title": "Current Location"}},
    {"field": {"type": "ValueSelect", "title": "Preferred Location",
               "selectableValues": [{"label": l} for l in ("NYC", "BOS", "Zurich", "US Remote", "EU Remote")]}},
    {"field": {"type": "MultiValueSelect", "title": "Willing to relocate?",
               "selectableValues": [{"label": l} for l in ("Boston", "NYC", "Zurich", "No")]}},
    {"field": {"type": "ValueSelect", "title": "How did you hear about us?",
               "selectableValues": [{"label": l} for l in ("Job board", "Referral")]}},
]}]}}}}
GREENHOUSE_FORM = {"questions": [
    {"label": "Which location do you prefer?", "fields": [{"values": [{"label": "Remote - Europe"}, {"label": "Boston"}]}]},
    {"label": "Country", "fields": [{"values": [{"label": c} for c in
                                               ["United Kingdom", "United States of America", "Argentina", "Armenia",
                                                "Australia", "Austria", "Belarus", "Brazil", "Canada", "China",
                                                "Croatia", "Cyprus", "Czechia", "Denmark", "Estonia", "Finland"]]}]},
    {"label": "Are you legally authorized to work in the job location?", "fields": [{"values": [{"label": "Yes"}, {"label": "No"}]}]},
    {"label": "Do you currently reside within the continental United States?", "fields": [{"values": [{"label": "Yes"}, {"label": "No"}]}]},
    {"label": "LinkedIn Profile", "fields": [{"values": []}]},
]}


def test_only_location_preference_questions_count():
    assert jw.location_choices(jw.parse_ashby_form(ASHBY_FORM)) == ["NYC", "BOS", "Zurich", "US Remote", "EU Remote"]
    assert jw.location_choices(jw.parse_greenhouse_form(GREENHOUSE_FORM)) == ["Remote - Europe", "Boston"]
    assert jw.location_choices([]) == [] and jw.parse_ashby_form(None) == [] and jw.parse_greenhouse_form({"x": 1}) == []
    assert jw.parse_ashby_form({"errors": [{"message": "schema changed"}]}) == []


def test_form_choices_decide_an_otherwise_unclear_role():
    j = jw.Job("Proxima", "ashby", "1", "Computational Biologist", ["Zurich", "Boston", "Remote", "New York"], None, "u", "Build pipelines.")
    assert jw.classify(j).verdict == "remote-unclear"
    j.form = ["NYC", "BOS", "Zurich", "US Remote", "EU Remote"]
    assert (jw.classify(j).scope, j.verdict) == ("europe-wide", "europe-remote")
    assert 'application form offers "US Remote", "EU Remote"' in j.reasons
    us = jw.Job("c", "ashby", "2", "t", ["Remote"], None, "u", "x", form=["US Remote", "NYC"])
    assert jw.classify(us).verdict == "us-remote"
    office = jw.Job("c", "ashby", "3", "t", ["Remote"], None, "u", "x", form=["Zurich", "Boston"])
    assert jw.classify(office).verdict == "remote-unclear"                       # offices only: still unclear


def test_fetch_form_asks_the_right_place_and_survives_failures():
    posts = []
    def post(url, body):
        posts.append((url, body)); return json.dumps(ASHBY_FORM)
    j = jw.Job("Proxima", "ashby", "abc", "t", ["Remote"], None, "u", "x", slug="proxima")
    assert jw.fetch_form(j, get=lambda url: None, post=post) == ["NYC", "BOS", "Zurich", "US Remote", "EU Remote"]
    assert "non-user-graphql" in posts[0][0] and posts[0][1]["variables"] == \
        {"organizationHostedJobsPageName": "proxima", "jobPostingId": "abc"}
    gets = []
    def get(url):
        gets.append(url); return json.dumps(GREENHOUSE_FORM)
    g = jw.Job("Acme", "greenhouse_eu", "77", "t", ["Remote"], None, "u", "x", slug="acme")
    assert jw.fetch_form(g, get=get, post=post) == ["Remote - Europe", "Boston"]
    assert gets == ["https://boards-api.greenhouse.io/v1/boards/acme/jobs/77?questions=true"]
    def boom(*a):
        raise OSError("down")
    assert jw.fetch_form(j, get=boom, post=boom) == [] and jw.fetch_form(g, get=boom, post=boom) == []
    assert jw.fetch_form(jw.Job("c", "lever", "1", "t", ["Remote"], None, "u", "x", slug="c"), get=boom, post=boom) is None
    assert jw.fetch_form(jw.Job("c", "ashby", "1", "t", ["Remote"], None, "u", "x"), get=boom, post=boom) is None   # no slug


def test_run_reads_the_form_of_an_unclear_role_once(tmp_path: Path):
    ashby = {"jobs": [
        {"id": "p1", "title": "Computational Biologist", "location": "Zurich", "isListed": True,
         "secondaryLocations": [{"location": "Boston"}, {"location": "Remote"}],
         "jobUrl": "https://jobs.ashbyhq.com/proxima/p1", "descriptionPlain": "Build pipelines."},
        {"id": "p2", "title": "Bioinformatics Scientist", "location": "Remote, Europe", "isListed": True,
         "jobUrl": "https://jobs.ashbyhq.com/proxima/p2", "descriptionPlain": "Build pipelines."},
    ]}
    cfg = tmp_path / "companies.toml"
    cfg.write_text('[filters]\ninclude_titles = ["computational biolog", "bioinformatic"]\n'
                   '[[company]]\nname = "Proxima"\nats = "ashby"\nslug = "proxima"\n')
    posts = []
    def post(url, body):
        posts.append(body["variables"]["jobPostingId"]); return json.dumps(ASHBY_FORM)
    fetch = fake_fetch({("ashby", "proxima"): ashby})
    report, n = jw.run(cfg, tmp_path / "s.json", None, False, fetch, today=date(2026, 11, 23), post=post)
    top = report.split("## Remote, with a Europe signal")[1].split("\n## ")[0]
    assert n == 2 and "Computational Biologist" in top and 'application form offers "US Remote", "EU Remote"' in report
    assert posts == ["p1"]                                                       # not asked for the role that was already clear
    assert json.loads((tmp_path / "s.json").read_text())["forms"]["ashby:Proxima:p1"]["choices"][-1] == "EU Remote"
    jw.run(cfg, tmp_path / "s.json", None, True, fetch, today=date(2026, 11, 24), post=post)
    assert posts == ["p1"]                                                       # cached
    saved = json.loads((tmp_path / "s.json").read_text())["forms"]["ashby:Proxima:p1"]
    assert (saved["date"], saved["last"]) == ("2026-11-23", "2026-11-24")        # used again, so kept longer


def test_form_choices_reach_the_model_and_count_as_quotable():
    j = jw.classify(jw.Job("Acme", "ashby", "1", "Bioinformatician", ["Remote, Germany"], None, "u", POSTING, form=["EU Remote", "Berlin"]))
    client = FakeClient(answer=FULL)
    jw.ask_model(j, client)
    assert "Application form location choices: EU Remote; Berlin" in client.messages.calls[0]["messages"][0]["content"]
    assert jw.quote_found("EU Remote; Berlin", j)


def test_quotes_from_the_lines_the_model_is_shown_are_found():
    # found by running the real model on 78 live roles: 42 quotes began with the "Locations:" label it was shown
    j = jw.classify(jw.Job("Acme", "ashby", "1", "Bioinformatician", ["Europe", "Europe - Remote"], None, "u", POSTING,
                           form=["EU Remote", "Berlin"]))
    assert jw.quote_found("Locations: Europe; Europe - Remote", j)
    assert jw.quote_found("Application form location choices: EU Remote; Berlin", j)
    assert jw.quote_found("Europe", j)                                           # short, but a real location entry
    assert jw.quote_found("You can work from any EU country, through our employer of record", j)   # punctuation differs
    assert not jw.quote_found("Open to candidates anywhere in Europe.", j)
    assert not jw.quote_found("EU", j) and not jw.quote_found("", j)
    sent = FakeClient(answer=FULL); jw.ask_model(j, sent)
    assert jw.quote_found(sent.messages.calls[0]["messages"][0]["content"].splitlines()[2], j)   # the Locations line as sent


def test_only_questions_about_where_you_want_to_work_count_on_the_form():
    # found on live boards: these were counted as location choices and one put a US/Canada role in the top group
    not_preferences = [
        ("Where is your home base? Please select the location and time zone you live and work from:",
         ["Canada — Eastern Time", "United States — Pacific Time", "Europe - CET", "Other Globally"]),
        ("What is your right to work in this location?", ["I'm a citizen or have permanent residency", "I'd need a visa"]),
        ("Where did you hear about this role?", ["Built In", "Glassdoor", "LinkedIn (post)"]),
        ("Which is your background (remote sensing or other)?", ["Soccer analytics", "Sports analytics, but not soccer"]),
        ("Are you able to work from our London office 3 days a week?", ["Yes", "No", "Yes but I may require flexibility"]),
    ]
    assert jw.location_choices(not_preferences) == []
    for title in ("Preferred Location", "Which location do you prefer?", "Which office would you like to work from?",
                  "Location preference", "Where would you like to be based?", "Desired work location"):
        assert jw.location_choices([(title, ["Boston", "EU Remote"])]) == ["Boston", "EU Remote"], title


def test_based_in_europe_counts_only_when_it_is_about_the_candidate_or_the_role():
    text = "We are a globally distributed team, with business operations based in New York City and engineering based in Europe and New York."
    assert scope_of(["Berlin, Remote in Germany", "Berlin"], text=text) == ("europe-single", "country-remote")
    assert scope_of(["Remote"], text="We serve EU-based customers.") == ("none", "remote-unclear")
    assert scope_of(["Remote"], text="Candidates must be based in Europe.") == ("europe-wide", "europe-remote")
    assert scope_of(["Remote"], text="You should be Europe-based.") == ("europe-wide", "europe-remote")
    assert scope_of(["Germany"], flag=True, text="This role is Europe-based.") == ("europe-wide", "europe-remote")


# --------------------------------------------------------------------------- home country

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
    assert scope_of(["Remote - Prague"]) == ("europe-single", "country-remote")  # Prague is one more foreign city
    assert scope_of(["Remote, Portugal", "Remote, Spain"]) == ("europe-wide", "europe-remote")
    assert "Portugal" in jw.VERDICTS_FOR(jw.HOME)["europe-partial"]
    assert "Portugal" in jw.read_prompt() and "Lisbon" in jw.read_prompt() and "Czech" not in jw.read_prompt()


def test_home_places_match_whole_words():
    jw.set_home({"home": {"country": "Niger", "places": ["niger"]}})
    assert scope_of(["Remote - Nigeria"]) == ("elsewhere", "elsewhere-remote")


def test_home_named_reading_needs_a_home_place():
    assert jw.apply_reading(read_job(), reading("home_named", ["Vietnam"])).verdict == "elsewhere-remote"
    assert jw.apply_reading(read_job(), reading("home_named", ["Czech Republic"])).verdict == "europe-remote"


def test_a_home_in_the_european_table_is_home_not_a_foreign_country():
    jw.set_home({"home": {"country": "Germany", "places": ["germany", "deutschland", "berlin"]}})
    j = jw.classify(jw.Job("c", "ashby", "1", "t", ["Remote, Germany"], None, "u", "x"))
    assert (j.scope, j.verdict) == ("europe-wide", "europe-remote") and "germany" not in j.reasons[-1]
    assert scope_of(["Remote, Deutschland"]) == ("europe-wide", "europe-remote")
    assert scope_of(["Remote, France", "Remote, Spain"]) == ("europe-single", "country-remote")


# --------------------------------------------------------------------------- check-model

def test_check_model_reports_success_and_each_failure(monkeypatch):
    lines = []
    assert jw.check_model(FakeClient(answer=FULL), out=lines.append) == 0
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
        jw.ask_model(read_job(), FakeClient(answer=FULL, stop="max_tokens"), strict=True)


# --------------------------------------------------------------------------- state pruning

def test_unused_readings_and_forms_are_dropped_after_60_days():
    state = {"readings": {"a": {"date": "2026-01-01", "last": "2026-09-01"}, "b": {"date": "2026-01-01", "last": "2026-11-20"},
                          "c": {"date": "2026-11-01"}, "d": {"failed": 3, "date": "2026-08-01"}},
             "forms": {"a": {"choices": [], "date": "2026-08-01"}, "b": {"choices": ["EU Remote"], "date": "2026-08-01", "last": "2026-11-22"}}}
    assert jw.prune_state(state, date(2026, 11, 23)) == 3
    assert sorted(state["readings"]) == ["b", "c"] and sorted(state["forms"]) == ["b"]
    reader = jw.Reader({"readings": {"ashby:Acme:1": {**YES, "date": "2026-01-01"}}}, None, cap=5, today=date(2026, 11, 23))
    reader(read_job(), new=False)
    assert reader.readings["ashby:Acme:1"]["last"] == "2026-11-23"


def test_the_czech_language_is_not_a_home_place():
    job = read_job(text="This role is remote. Fluent Czech required.")
    r = reading("home_named", [], quote="Fluent Czech required.")
    assert jw.apply_reading(job, r).verdict == "remote-unclear"
    assert '"Czech Republic"' in jw.read_prompt() and '"Czech",' not in jw.read_prompt()


def test_czech_places_are_known_to_users_living_elsewhere():
    jw.set_home({"home": {"country": "Portugal", "places": ["portugal", "lisbon"]}})
    assert scope_of(["Remote, Czech Republic"]) == ("europe-single", "country-remote")
    assert scope_of(["Remote - Prague"]) == ("europe-single", "country-remote")
    assert scope_of(["Remote, Czechia", "Remote, Germany", "Remote, France"]) == ("europe-multi", "europe-partial")


# --------------------------------------------------------------------------- budgets and rotation for discovered boards

def test_discovered_boards_rotate_with_hit_boards_first():
    boards = {f"workable:b{i}": {"ats": "workable", "slug": f"b{i}"} for i in range(6)}
    boards["workable:b1"]["checked"] = "2026-11-20"
    boards["workable:b2"]["checked"] = "2026-11-01"
    boards["workable:b3"].update(checked="2026-11-22", hit="2026-11-10")
    boards["ashby:a0"] = {"ats": "ashby", "slug": "a0", "checked": "2026-11-22"}
    boards["workable:gone"] = {"ats": "workable", "slug": "gone", "dead": "2026-11-01"}
    todo, skipped = jw.plan_discovered(boards, {"workable": 4}, date(2026, 11, 23))
    assert [s for _, a, s in todo if a == "workable"] == ["b3", "b0", "b4", "b5"]   # hit, then never checked
    assert ("a0", "ashby", "a0") in todo and skipped == {"workable": 2}             # b2 and b1 wait; dead is not counted


def test_a_throttled_system_stops_for_the_run_and_nothing_is_marked_failed():
    seen = []
    def fetch(url):
        seen.append(url)
        if "workable" in url and len([u for u in seen if "workable" in u]) > 2:
            raise jw.Throttled("429")
        return json.dumps({"jobs": []})
    boards = [(f"w{i}", "workable", f"w{i}") for i in range(10)] + [("a", "ashby", "a")]
    jobs, failures, cut = jw.collect(boards, fetch, workers=1)
    assert failures == [] and cut == {"workable": 8} and len([u for u in seen if "workable" in u]) == 3
    assert any("ashbyhq" in u for u in seen)                                        # other systems carry on


def test_a_paced_system_is_spaced_and_does_not_hold_up_the_others(monkeypatch):
    sleeps = []
    monkeypatch.setattr(jw.time, "sleep", lambda s: sleeps.append(s))
    fetch = lambda url: json.dumps({"jobs": []})
    boards = [(f"w{i}", "workable", f"w{i}") for i in range(3)] + [("a", "ashby", "a")]
    jobs, failures, cut = jw.collect(boards, fetch, workers=2, intervals={"workable": 1.0})
    assert failures == [] and cut == {} and len(sleeps) >= 2 and all(0 < s <= 1.0 for s in sleeps)


def test_throttled_on_the_first_request_reads_nothing_and_marks_nothing(tmp_path: Path):
    dfile = tmp_path / "discovered.json"
    dfile.write_text(json.dumps({"boards": {f"workable:w{i}": {"ats": "workable", "slug": f"w{i}"} for i in range(30)}}))
    cfg = tmp_path / "c.toml"
    cfg.write_text(DISC_CONFIG.format(file=dfile.as_posix()).split("[[company]]")[0])
    def fetch(url):
        raise jw.Throttled("HTTP 429")
    report, _ = jw.run(cfg, tmp_path / "s.json", None, False, fetch, today=date(2026, 11, 23))
    assert "Workable: 0 of 30 discovered boards read this run" in report and "## Errors" not in report
    assert "nothing was pruned" not in report
    assert not any("dead" in b or "checked" in b for b in json.loads(dfile.read_text())["boards"].values())


def test_run_reads_discovered_boards_within_the_budget(tmp_path: Path):
    dfile = tmp_path / "discovered.json"
    dfile.write_text(json.dumps({"boards": {f"workable:w{i}": {"ats": "workable", "slug": f"w{i}"} for i in range(3)}}))
    cfg = tmp_path / "c.toml"
    cfg.write_text(DISC_CONFIG.format(file=dfile.as_posix()).split("[[company]]")[0]
                   + "[discovery.budget]\nworkable = 2\n[discovery.interval]\nworkable = 0\n")
    fetch = fake_fetch({("workable", f"w{i}"): WORKABLE for i in range(3)})
    report, _ = jw.run(cfg, tmp_path / "s.json", None, False, fetch, today=date(2026, 11, 23))
    boards = json.loads(dfile.read_text())["boards"]
    assert sorted(b.get("checked", "-") for b in boards.values()) == ["-", "2026-11-23", "2026-11-23"]
    assert "Workable: 2 of 3 discovered boards read this run" in report
    hit = [b for b in boards.values() if b.get("checked")]
    assert all(b.get("hit") == "2026-11-23" for b in hit)          # WORKABLE has a title-matched role


def test_common_crawl_429_is_still_retried_with_backoff(monkeypatch):
    calls = []
    def fetch_text(url, timeout=None):
        calls.append(url)
        if len(calls) < 3:
            raise jw.Throttled("HTTP 429")
        return "ok"
    monkeypatch.setattr(jw, "fetch_text", fetch_text)
    assert jw.fetch_patient("https://index.commoncrawl.org/x", sleep=lambda s: None) == "ok" and len(calls) == 3


# --------------------------------------------------------------------------- Workday

WORKDAY_LIST = {"total": 2, "jobPostings": [
    {"title": "Computational Biologist", "externalPath": "/job/Basel/Computational-Biologist_X_1",
     "locationsText": "5 Locations", "postedOn": "Posted Today", "bulletFields": ["X_1"]},
    {"title": "Office Assistant", "externalPath": "/job/Kaiseraugst/Office-Assistant_X_2",
     "locationsText": "Kaiseraugst", "postedOn": "Posted 3 Days Ago", "bulletFields": ["X_2"]},
]}
WORKDAY_DETAIL = {"jobPostingInfo": {
    "title": "Computational Biologist", "jobDescription": "<p>Analyse <b>single-cell</b> data with us.</p>",
    "location": "Basel", "additionalLocations": ["Prague", "Remote - Europe"], "remoteType": "Remote",
    "startDate": "2026-11-20", "jobReqId": "X_1",
    "externalUrl": "https://roche.wd3.myworkdayjobs.com/roche-ext/job/Basel/Computational-Biologist_X_1"}}
ROCHE = "roche.wd3.myworkdayjobs.com/roche/roche-ext"


def test_workday_search_dedupes_across_keywords_and_builds_urls():
    posts = []
    def post(url, body):
        posts.append((url, body["searchText"], body["offset"])); return json.dumps(WORKDAY_LIST)
    jobs = jw.fetch_workday("Roche", ROCHE, ["bioinformatics", "single cell"], post=post)
    assert len(jobs) == 2 and len(posts) == 2
    assert posts[0][0] == "https://roche.wd3.myworkdayjobs.com/wday/cxs/roche/roche-ext/jobs"
    assert jobs[0].url.startswith("https://roche.wd3.myworkdayjobs.com/roche-ext/job/") and jobs[0].text == ""
    assert jobs[0].slug == ROCHE and jobs[0].ats == "workday"


def test_workday_search_pages_until_the_total():
    page = lambda off: {"total": 45 if off == 0 else 0, "jobPostings": [
        {"title": f"Scientist {off + i}", "externalPath": f"/job/Basel/S_{off + i}", "locationsText": "Basel"}
        for i in range(min(20, 45 - off))]}
    offsets = []
    def post(url, body):
        offsets.append(body["offset"]); return json.dumps(page(body["offset"]))
    assert len(jw.fetch_workday("Roche", ROCHE, ["scientist"], post=post)) == 45 and offsets == [0, 20, 40]


def test_workday_detail_fills_text_locations_and_remote():
    j = jw.Job("Roche", "workday", "X_1", "Computational Biologist", ["5 Locations"], None,
               "https://roche.wd3.myworkdayjobs.com/roche-ext/job/Basel/X_1", slug=ROCHE)
    gets = []
    jw.fill_workday(j, get=lambda url: (gets.append(url), json.dumps(WORKDAY_DETAIL))[1])
    assert gets == ["https://roche.wd3.myworkdayjobs.com/wday/cxs/roche/roche-ext/job/Basel/X_1"]
    assert j.locations == ["Basel", "Prague", "Remote - Europe"] and j.remote_flag is True and j.posted == "2026-11-20"
    assert "<" not in j.text and jw.classify(j).verdict == "europe-remote"


def test_workday_hybrid_and_country():
    detail = {"jobPostingInfo": {**WORKDAY_DETAIL["jobPostingInfo"], "additionalLocations": [],
                                 "remoteType": "Hybrid", "location": "Mississauga",
                                 "country": {"descriptor": "Canada"}}}
    j = jw.Job("Roche", "workday", "X_1", "t", ["Mississauga"], None,
               "https://roche.wd3.myworkdayjobs.com/roche-ext/job/Basel/X_1", slug=ROCHE)
    jw.fill_workday(j, get=lambda url: json.dumps(detail))
    assert j.locations == ["Hybrid - Mississauga, Canada"] and j.remote_flag is None


def test_workday_site_is_found_on_a_company_website():
    html = '<a href="https://gsk.wd5.myworkdayjobs.com/en-US/GSKCareers">Careers</a>'
    assert ("workday", "gsk.wd5.myworkdayjobs.com/gsk/GSKCareers") in jw.scan_html(html)
    assert ("workday", "roche.wd3.myworkdayjobs.com/roche/roche-ext") in jw.scan_html(
        '<a href="https://roche.wd3.myworkdayjobs.com/roche-ext">Jobs</a>')


def test_run_reads_workday_details_for_matching_new_roles_only(tmp_path: Path):
    cfg = tmp_path / "c.toml"
    cfg.write_text('[filters]\ninclude_titles = ["computational biolog"]\n[workday]\nkeywords = ["biology"]\n'
                   f'[[company]]\nname = "Roche"\nats = "workday"\nslug = "{ROCHE}"\n')
    gets = []
    def fetch(url):
        gets.append(url); return json.dumps(WORKDAY_DETAIL) if "/wday/cxs/" in url else None
    post = lambda url, body: json.dumps(WORKDAY_LIST)
    report, n = jw.run(cfg, tmp_path / "s.json", None, False, fetch, today=date(2026, 11, 23), post=post)
    assert n == 1 and "Computational Biologist" in report and "Office Assistant" not in report
    assert gets == ["https://roche.wd3.myworkdayjobs.com/wday/cxs/roche/roche-ext/job/Basel/Computational-Biologist_X_1"]
    jw.run(cfg, tmp_path / "s.json", None, False, fetch, today=date(2026, 11, 24), post=post)
    assert len(gets) == 1                                                       # seen: no second detail request


# --------------------------------------------------------------------------- Teamtailor

TEAMTAILOR = {"version": "https://jsonfeed.org/version/1.1", "items": [
    {"id": "fb8c-1", "title": "Bioinformatics Scientist", "url": "https://acme.teamtailor.com/jobs/101-bioinformatics-scientist",
     "date_published": "2026-11-16T10:25:07+01:00", "content_html": "<p>Join our <b>genomics</b> team.</p>",
     "_jobposting": {"@type": "JobPosting", "title": "Bioinformatics Scientist",
                     "identifier": {"@type": "PropertyValue", "name": "Acme", "value": "101"},
                     "jobLocation": [{"@type": "Place", "address": {"addressLocality": "Stockholm", "addressCountry": "SE"}}],
                     "jobLocationType": "TELECOMMUTE", "applicantLocationRequirements": [{"@type": "Country", "name": "Europe"}]}},
    {"id": "fb8c-2", "title": "Lab Technician", "url": "https://acme.teamtailor.com/jobs/102-lab-technician",
     "date_published": "2026-11-10T09:00:00+01:00", "content_html": "<p>In our lab.</p>",
     "_jobposting": {"@type": "JobPosting", "title": "Lab Technician",
                     "jobLocation": [{"@type": "Place", "address": {"addressLocality": "Uppsala", "addressCountry": "SE"}}]}},
]}


def test_teamtailor_feed():
    jobs = jw.parse_teamtailor("Acme", TEAMTAILOR, "teamtailor", "acme")
    a, b = jobs
    assert a.id and a.url.startswith("https://") and a.posted == "2026-11-16" and "<" not in a.text
    assert a.remote_flag is True and "Europe" in a.locations and jw.classify(a).verdict == "europe-remote"
    assert b.remote_flag is None and jw.classify(b).verdict in ("europe-onsite", "other")
    assert jw.ENDPOINTS["teamtailor"].format(slug="acme") == "https://acme.teamtailor.com/jobs.json"
    assert jw.board_url("teamtailor", "careers.example.com") == "https://careers.example.com/jobs.json"


def test_teamtailor_board_is_read_and_found_on_websites():
    seen = []
    def fetch(url):
        seen.append(url); return json.dumps(TEAMTAILOR)
    assert len(jw.fetch_board("Acme", "teamtailor", "careers.example.com", fetch)) == 2
    assert seen == ["https://careers.example.com/jobs.json"]
    assert ("teamtailor", "acme") in jw.scan_html('<a href="https://acme.teamtailor.com/jobs">Jobs</a>')


def test_teamtailor_feed_is_a_board_and_odd_locations_are_skipped():
    assert jw.is_board("teamtailor", TEAMTAILOR) and not jw.is_board("teamtailor", {"html": "x"})
    odd = {"items": [{"id": "1", "title": "t", "url": "u", "_jobposting": {"jobLocation": ["Remote", None]}}]}
    assert jw.parse_teamtailor("Acme", odd, "teamtailor", "acme")[0].locations == []


def test_probe_never_guesses_teamtailor_by_name():
    seen = []
    def fetch(url):
        seen.append(url); return None
    jw.probe("Acme Bio", fetch)
    assert seen and not any("teamtailor" in u for u in seen)


# --------------------------------------------------------------------------- unresolved companies

def test_unresolved_companies_get_a_reason():
    pages = {"https://a.example": '<a href="/careers">Careers</a>', "https://a.example/careers": '<a href="https://acme.bamboohr.com/jobs">Jobs</a>',
             "https://b.example": "<p>Hello</p>"}
    def fetch(url):
        if "c.example" in url: raise OSError("down")
        return pages.get(url.rstrip("/"))
    companies = [{"name": "A", "website": "https://a.example"}, {"name": "B", "website": "https://b.example"},
                 {"name": "C", "website": "https://c.example"}, {"name": "D"}, {"name": "E", "ats": "ashby", "slug": "e"}]
    state = {"resolved": {"E": {"ats": "ashby", "slug": "e"}}}
    assert jw.explain_unresolved(companies, state, fetch) == [
        ("A", "careers page uses bamboohr"), ("B", "no careers page found"),
        ("C", "website did not answer"), ("D", "no website in the config")]


def test_unresolved_careers_page_without_a_known_system_and_the_cli(monkeypatch, tmp_path, capsys):
    pages = {"https://f.example": '<a href="/jobs">Jobs</a>', "https://f.example/jobs": "<p>Email us your CV</p>"}
    fetch = lambda url: pages.get(url.rstrip("/"))
    companies = [{"name": "F", "website": "https://f.example"}, {"name": "G", "website": "https://g.example"}]
    state = {"resolved": {"G": {"ats": None, "checked": "2026-11-17"}}}
    assert jw.explain_unresolved(companies, state, fetch) == [
        ("F", "careers page has no known job system"), ("G", "website did not answer")]
    cfg = tmp_path / "c.toml"
    cfg.write_text('[[company]]\nname = "F"\nwebsite = "https://f.example"\n')
    monkeypatch.setattr(jw, "fetch_text", fetch)
    assert jw.main(["unresolved", "--config", str(cfg), "--state", str(tmp_path / "none.json")]) == 0
    out = capsys.readouterr().out
    assert "careers page has no known job system: 1" in out and "F" in out


def test_a_workday_link_on_a_website_resolves():
    page = '<a href="https://roche.wd3.myworkdayjobs.com/en-US/roche-ext">Careers</a>'
    post = lambda url, body: json.dumps(WORKDAY_LIST)
    found = jw.resolve_from_website("Roche", "https://roche.example", lambda url: page, post=post)
    assert found and (found["ats"], found["slug"]) == ("workday", ROCHE) and found["n_jobs"] == 2


def test_workday_details_stop_at_the_first_429(tmp_path: Path):
    listing = {"total": 3, "jobPostings": [
        {"title": f"Computational Biologist {i}", "externalPath": f"/job/Basel/CB_{i}", "locationsText": "Basel"}
        for i in range(3)]}
    cfg = tmp_path / "c.toml"
    cfg.write_text('[filters]\ninclude_titles = ["computational biolog"]\n[workday]\nkeywords = ["biology"]\n'
                   f'[[company]]\nname = "Roche"\nats = "workday"\nslug = "{ROCHE}"\n')
    gets = []
    def fetch(url):
        gets.append(url); raise jw.Throttled("HTTP 429")
    report, _ = jw.run(cfg, tmp_path / "s.json", None, True, fetch, today=date(2026, 11, 23),
                       post=lambda url, body: json.dumps(listing))
    assert len(gets) == 1                                                       # three matching roles, one request


def test_named_boards_cut_by_a_429_are_named_in_the_report(tmp_path: Path):
    cfg = tmp_path / "c.toml"
    cfg.write_text('[filters]\ninclude_titles = ["scientist"]\n'
                   '[[company]]\nname = "Acme"\nats = "workable"\nslug = "acme"\n'
                   '[[company]]\nname = "Beta"\nats = "workable"\nslug = "beta"\n')
    def fetch(url):
        raise jw.Throttled("HTTP 429")
    report, _ = jw.run(cfg, tmp_path / "s.json", None, False, fetch, today=date(2026, 11, 23))
    assert "Acme" in report and "Beta" in report and "HTTP 429" in report
    assert "discovered boards read" not in report


def test_one_workday_host_throttling_does_not_stop_the_others():
    other = "gsk.wd5.myworkdayjobs.com/gsk/GSKCareers"
    def post(url, body):
        if "roche" in url:
            raise jw.Throttled("HTTP 429")
        return json.dumps(WORKDAY_LIST)
    boards = [("Roche", "workday", ROCHE), ("GSK", "workday", other)]
    jobs, failures, cut = jw.collect(boards, lambda u: None, workers=1, post=post, keywords=["biology"])
    assert cut == {"workday": 1} and len(jobs) == 2 and failures == []


def test_greenhouse_eu_boards_are_read_through_the_one_greenhouse_api():
    # boards-api.eu.greenhouse.io does not resolve; boards-api.greenhouse.io serves EU boards too (measured
    # 2026-11-24 on "ebury"). Same host, so a 429 stops both, and guessing "greenhouse" already finds EU boards.
    assert jw.board_url("greenhouse_eu", "ebury") == "https://boards-api.greenhouse.io/v1/boards/ebury/jobs?content=true"
    assert jw.throttle_key("greenhouse_eu", "ebury") == jw.throttle_key("greenhouse", "acme") == "greenhouse"
    assert "greenhouse_eu" in jw.NOT_GUESSED


def test_board_detection_is_spread_over_runs():
    # Re-checking every company without a board on the same day sent thousands of guesses at once and Workable
    # and Personio answered 429 before the boards were read (live run, 2026-11-24). A run now detects at most
    # `limit` companies: never-checked ones first, then the longest unchecked.
    asked = []
    def fetch(url):
        asked.append(url)
        return None
    companies = [{"name": n} for n in ["New A", "New B", "Old", "Older", "Recent"]]
    state = {"resolved": {"Old": {"ats": None, "checked": "2026-11-10"}, "Older": {"ats": None, "checked": "2026-11-01"},
                          "Recent": {"ats": None, "checked": "2026-11-23"}}}
    boards, notes = jw.resolve_boards(companies, state, date(2026, 11, 24), fetch, limit=3)
    assert {n for n, v in state["resolved"].items() if v["checked"] == "2026-11-24"} == {"New A", "New B", "Older"}
    assert state["resolved"]["Old"]["checked"] == "2026-11-10"
    assert any("1 company waits" in n for n in notes)
    assert jw.DETECT_PER_RUN == 25


def test_a_name_that_does_not_resolve_is_a_network_problem_not_a_gone_board():
    # Recruitee and Personio answer DNS for any company name (checked 2026-11-24 with a made-up name), so a lookup
    # failure means the network is down. Treating it as "gone" pruned 125 live Recruitee boards in a run during
    # which the machine's network dropped.
    import socket, urllib.error
    dns_down = urllib.error.URLError(socket.gaierror(8, "nodename nor servname provided, or not known"))
    for ats in ("recruitee", "personio", "personio_com", "workable"):
        assert not jw.board_is_gone(ats, dns_down)
    assert jw.board_is_gone("recruitee", LookupError("recruitee board 'x' not found"))


def test_greenhouse_boards_are_read_on_a_rotation_too():
    # Greenhouse answered 429 after about 1,270 requests in three live runs (named, learned and discovered boards
    # together), and EU boards, read last, were never reached. Both now have a budget that, with ~270 named and
    # learned Greenhouse boards, stays under that.
    boards = {f"{a}:{i}": {"ats": a, "slug": f"{a[:2]}{i}"} for a, n in (("greenhouse", 1000), ("greenhouse_eu", 500))
              for i in range(n)}
    todo, waiting = jw.plan_discovered(boards, jw.DISCOVERY_BUDGET, date(2026, 11, 24))
    counts = {a: sum(1 for _, x, _ in todo if x == a) for a in ("greenhouse", "greenhouse_eu")}
    assert counts == {"greenhouse": 600, "greenhouse_eu": 250} and waiting == {"greenhouse": 400, "greenhouse_eu": 250}


# --------------------------------------------------------------------------- role details from the reading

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


def test_unstated_seniority_is_stored_empty_and_a_full_reading_is_cached_whole():
    assert jw.apply_reading(read_job(), {**FULL, "seniority": "unstated"}).seniority == ""
    state = {"readings": {}}
    jw.Reader(state, FakeClient(answer=FULL), cap=5, today=date(2026, 11, 24))(read_job(), new=True)
    j = jw.Reader(state, None, cap=5, today=date(2026, 11, 25))(read_job(), new=False)
    assert j.skills == ["Python", "scRNA-seq"]


# --------------------------------------------------------------------------- fit to a profile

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


def test_fit_caps_and_ties():
    many = "Single-cell scRNA Machine Learning C++ Scientist"
    assert fit_of(many)[0] == 4                                                     # title points capped at +4
    assert fit_of("Data Scientist", text="single cell, scRNA, machine learning, C++")[0] == 3


FIT_ROLES = {"jobs": [
    {"id": f"f{i}", "title": t, "location": "Remote, Europe", "isListed": True,
     "jobUrl": f"https://jobs.ashbyhq.com/{slug}/f{i}", "descriptionPlain": "Build pipelines."}
    for i, (t, slug) in enumerate([("Computational Biologist", "a"), ("Single-Cell Computational Biologist", "b"),
                                   ("Computational Biologist, Sales Support", "c")])]}


def fit_config(tmp_path, profile: bool):
    cfg = tmp_path / "c.toml"
    text = '[filters]\ninclude_titles = ["computational biolog"]\n'
    if profile:
        text += '[profile]\nwant = ["single[- ]cell"]\navoid = ["sales"]\nlevels = ["senior"]\n'
    for name in ("Alpha", "Beta", "Gamma"):
        text += f'[[company]]\nname = "{name}"\nats = "ashby"\nslug = "{name.lower()}"\n'
    cfg.write_text(text)
    return cfg


def test_run_orders_each_group_by_fit_and_shows_why(tmp_path: Path):
    # Alpha: plain title (fit 3), Beta: single-cell (5), Gamma: sales (0)
    fetch = fake_fetch({("ashby", "alpha"): {"jobs": [FIT_ROLES["jobs"][0]]}, ("ashby", "beta"): {"jobs": [FIT_ROLES["jobs"][1]]},
                        ("ashby", "gamma"): {"jobs": [FIT_ROLES["jobs"][2]]}})
    report, _ = jw.run(fit_config(tmp_path, True), tmp_path / "s.json", None, True, fetch, today=date(2026, 11, 23))
    order = [c for c in ("Beta", "Alpha", "Gamma")]
    assert sorted(order, key=report.index) == ["Beta", "Alpha", "Gamma"]
    assert "  - fit: 5 (title match, single-cell)" in report and "  - fit: 0 (title match, avoid: sales)" in report
    lines = report.splitlines()
    assert lines[lines.index("  - fit: 5 (title match, single-cell)") - 1].startswith("- **[Single-Cell")
    report2, _ = jw.run(fit_config(tmp_path, False), tmp_path / "s2.json", None, True, fetch, today=date(2026, 11, 23))
    assert sorted(["Alpha", "Beta", "Gamma"], key=report2.index) == ["Alpha", "Beta", "Gamma"] and "fit:" not in report2


def test_report_shows_level_salary_and_a_cut_summary():
    j = jw.apply_reading(read_job(["Remote, Europe"]), {**FULL, "seniority": "staff_principal",
                                                        "summary": "Builds pipelines " + "and more pipelines " * 20})
    lines = jw._verdict_groups([j], "##")
    assert "  - role: staff principal · EUR 90.000 – 110.000 gross p.a." in lines
    summary = next(l for l in lines if l.startswith("  - summary: "))
    text = summary.removeprefix("  - summary: ")
    assert len(text) <= 201 and text.endswith("…") and not text[:-1].endswith(" ")
    assert jw.cut_words("short", 200) == "short"
    plain = jw._verdict_groups([read_job(["Remote, Europe"])], "##")
    assert not any(l.startswith(("  - role:", "  - summary:")) for l in plain)


def test_profile_patterns_that_match_almost_anything_fail_at_start():
    with pytest.raises(ValueError, match=r"\[profile\] want entry 'c\+\+'.*c\\\\\+\\\\\+"):
        jw.load_profile({"profile": {"want": ["c++"]}})           # possessive quantifier since Python 3.11: matches "c"
    with pytest.raises(ValueError, match=r"\[profile\] avoid entry 'x\*'"):
        jw.load_profile({"profile": {"avoid": ["x*"]}})           # matches the empty string
    assert jw.load_profile({"profile": {"want": [r"c\+\+", "r&d"]}}).want[0].search("C++ developer")


def test_student_roles_are_not_penalised_for_their_level(tmp_path: Path):
    profile = jw.load_profile(PROFILE)
    intern = jw.Job("c", "ashby", "1", "Single-cell Intern", ["Remote"], None, "u", "x"); intern.seniority = "intern"
    assert jw.fit(intern, profile, strict=False, levels=False) == (2, ["single-cell"])
    assert jw.fit(intern, profile, strict=False) == (0, ["single-cell", "level: intern"])


# --------------------------------------------------------------------------- digest

def djob(title="Computational Biologist", company="Proxima", verdict="europe-remote", **kw):
    j = jw.Job(company, "ashby", title, title, ["Remote"], None, "https://example.com/" + title.replace(" ", "-"), "x")
    j.verdict = verdict
    for k, v in kw.items(): setattr(j, k, v)
    return j


def test_digest_lines_are_short_and_complete():
    full = djob(where="anywhere", seniority="staff_principal", salary="EUR 90–110k", fit=8, verify="check it",
                summary="Builds single-cell analysis pipelines for a drug discovery team.")
    assert jw._digest_line(full) == [
        "- **[Computational Biologist](https://example.com/Computational-Biologist)** · Proxima · anywhere · staff principal · EUR 90–110k · fit 8 ⚠ check",
        "  Builds single-cell analysis pipelines for a drug discovery team."]
    assert jw._digest_line(djob(company="Cradle")) == ["- **[Computational Biologist](https://example.com/Computational-Biologist)** · Cradle · Remote"]
    assert "fit" not in " ".join(jw._digest_line(full, public=True))
    assert jw._md("C++ [Senior] | R&D_lead *new*") == r"C++ \[Senior\] \| R&D\_lead \*new\*"


def test_digest_groups_order_counts_and_no_why_lines():
    jobs = [djob("A", verdict="us-remote"), djob("B"), djob("C", verdict="remote-unclear", reasons=["scope: none"])]
    d = jw.render_digest(jobs, date(2026, 11, 24))
    heads = [l for l in d.splitlines() if l.startswith("## ")]
    assert heads == ["## Remote, with a Europe signal", "## Remote, region unclear (ask the recruiter)", "## Remote, US or Canada"]
    assert d.splitlines()[0] == "# jobwatch, 2026-11-24" and "2 new roles" in d.splitlines()[1] and "3 in all" in d.splitlines()[1]
    assert "why" not in d and "scope" not in d


def test_digest_is_cut_between_roles_and_says_so():
    jobs = [djob(f"Role {i}", summary="x" * 150) for i in range(400)]
    d = jw.render_digest(jobs, date(2026, 11, 24), limit=5000)
    assert len(d) <= 5000 and d.rstrip().splitlines()[-1].startswith("…and ") and "full report" in d
    assert all(l.startswith(("#", "- **[", "  ", "…")) or not l or l[0].isdigit() for l in d.splitlines())


def test_public_digest_keeps_only_its_groups_and_public_wording():
    jobs = [djob("A", verdict="us-remote"), djob("B", verify="rules and model disagree; check the posting", fit=5)]
    d = jw.render_digest(jobs, date(2026, 11, 24), title="Remote AI-bio roles open to Europe", groups=["europe-remote"],
                         students=[djob("S")], broad=[djob("X")], public=True)
    assert d.startswith("# Remote AI-bio roles open to Europe, 2026-11-24") and "US or Canada" not in d
    assert "fit" not in d and "model" not in d and "Student" not in d and "Broader" not in d and "⚠ check" in d
    assert "No new roles" in jw.render_digest([], date(2026, 11, 24), groups=["europe-remote"], public=True)


def test_digest_escapes_markdown_and_keeps_short_cuts():
    line = jw._digest_line(djob("ML [Senior] *new*", company="R_D | Co", locations=["Remote; " * 20]))[0]
    assert r"**[ML \[Senior\] \*new\*](" in line and r"R\_D \| Co" in line
    assert len(jw.cut_words("a" * 250)) == 200 and jw.cut_words("a" * 250).endswith("…")


def test_run_writes_the_digest_and_the_public_digest(tmp_path: Path, capsys):
    roles = [("e", "Remote, Europe"), ("u", "Remote"), ("g", "Remote, Germany"), ("s", "Remote - US")]
    ashby = {"jobs": [{"id": i, "title": f"Computational Biologist {i}", "location": loc, "isListed": True,
                       "jobUrl": f"https://jobs.ashbyhq.com/acme/{i}", "descriptionPlain": "Build pipelines."}
                      for i, loc in roles]}
    cfg = tmp_path / "c.toml"
    base = ('[filters]\ninclude_titles = ["computational biolog"]\n'
            '[[company]]\nname = "Acme"\nats = "ashby"\nslug = "acme"\n')
    cfg.write_text(base + '[public_digest]\ntitle = "Remote AI-bio roles open to Europe"\ngroups = ["europe-remote"]\n')
    fetch = fake_fetch({("ashby", "acme"): ashby})
    report, n = jw.run(cfg, tmp_path / "s.json", tmp_path / "report.md", False, fetch, today=date(2026, 11, 24),
                       digest_out=tmp_path / "digest.md", public_out=tmp_path / "public.md")
    digest, public = (tmp_path / "digest.md").read_text(), (tmp_path / "public.md").read_text()
    assert "why:" in report and "why" not in digest
    assert digest.count("- **[") == 4 and public.count("- **[") == 1
    assert public.startswith("# Remote AI-bio roles open to Europe, 2026-11-24")
    cfg.write_text(base)                                                         # no [public_digest]: nothing written
    jw.run(cfg, tmp_path / "s2.json", None, False, fetch, today=date(2026, 11, 24),
           digest_out=tmp_path / "d2.md", public_out=tmp_path / "p2.md")
    assert (tmp_path / "d2.md").exists() and not (tmp_path / "p2.md").exists()
    assert "[public_digest]" in capsys.readouterr().out


def test_public_digest_with_groups_outside_notify_does_not_crash():
    d = jw.render_digest([djob("A", verdict="us-remote")], date(2026, 11, 24), groups=["us-remote"], public=True)
    assert "- **[A]" in d


def test_public_digest_headings_and_lines_hold_nothing_internal():
    jobs = [djob("A", verdict="europe-partial", summary="Model paraphrase of the role.")]
    d = jw.render_digest(jobs, date(2026, 11, 24), groups=["europe-partial"], public=True)
    assert "## Remote, several European countries listed" in d
    assert "verify" not in d and "Czechia" not in d and "paraphrase" not in d


def test_digest_orders_each_group_like_the_report():
    jobs = [djob("Low", company="Zeta", fit=1), djob("High", company="Alpha", fit=9), djob("Mid", company="Beta", fit=9),
            djob("G", company="A", verdict="country-remote", where="Germany", fit=9),
            djob("F", company="B", verdict="country-remote", where="France", fit=1)]
    lines = [l for l in jw.render_digest(jobs, date(2026, 11, 24)).splitlines() if l.startswith("- **[")]
    assert [l.split("[")[1].split("]")[0] for l in lines] == ["High", "Mid", "Low", "F", "G"]


def test_digest_count_includes_new_student_and_broad_roles():
    d = jw.render_digest([], date(2026, 11, 24), students=[djob("S", verdict="europe-onsite")],
                         broad=[djob("B", verdict="us-remote")])
    assert d.splitlines()[1] == "1 new role, 2 in all."


# --------------------------------------------------------------------------- digest polish

def test_digest_header_is_one_short_line():
    jobs = [djob("A", verdict="us-remote"), djob("B"), djob("C", verdict="remote-unclear")]
    assert jw.render_digest(jobs, date(2026, 11, 24)).splitlines()[1] == "2 new roles, 3 in all."
    one = jw.render_digest([djob("B")], date(2026, 11, 24), students=[djob("S")])
    assert one.splitlines()[1] == "2 new roles, 2 in all."
    assert jw.render_digest([djob("B")], date(2026, 11, 24)).splitlines()[1] == "1 new role, 1 in all."


def test_discovered_boards_show_the_name_the_board_gives():
    # A discovered board is known only by its slug ("pfm"); the board itself names the company. The name used in
    # saved state (job.company) stays the slug, so nothing already seen or read looks new.
    gh = {"jobs": [{**GREENHOUSE["jobs"][1], "company_name": "Precision for Medicine"}]}
    j = jw.parse_greenhouse("pfm", gh, "greenhouse", "pfm")[0]
    assert (j.company, j.shown) == ("pfm", "Precision for Medicine")
    assert jw.parse_greenhouse("Acme Bio", gh, "greenhouse", "pfm")[0].shown == "Acme Bio"     # a name you chose stays
    assert jw.parse_workable("acme-w", {**WORKABLE, "name": "Acme Robotics"}, "workable", "acme-w")[0].shown == "Acme Robotics"
    rc = {"offers": [{**RECRUITEE["offers"][0], "company_name": "Accso – Accelerated Solutions GmbH"}]}
    assert jw.parse_recruitee("accso", rc, "recruitee", "accso")[0].shown == "Accso – Accelerated Solutions GmbH"
    assert jw.parse_lever("brillio-2", LEVER, "lever", "brillio-2")[0].shown == "brillio-2"   # Lever gives no name
    j.verdict = "europe-remote"
    assert " · Precision for Medicine · " in jw._digest_line(j)[0]
    assert ", Precision for Medicine · " in "\n".join(jw._verdict_groups([j], "##"))


def test_the_same_posting_on_two_boards_is_listed_once(tmp_path: Path):
    # Two related companies posted the identical role (same title, places and 9,741-character text) on two boards.
    text = "Principal Biostatistician leading statistical work on oncology trials. " * 10
    def board(i):
        return {"jobs": [{"id": i, "title": "Principal Biostatistician", "location": "Remote, Poland", "isListed": True,
                          "jobUrl": f"https://jobs.ashbyhq.com/b{i}/{i}", "descriptionPlain": text}]}
    cfg = tmp_path / "c.toml"
    cfg.write_text('[filters]\ninclude_titles = ["biostatistician"]\n'
                   '[[company]]\nname = "Precision for Medicine"\nats = "ashby"\nslug = "b1"\n'
                   '[[company]]\nname = "Precision Medicine Group"\nats = "ashby"\nslug = "b2"\n')
    fetch = fake_fetch({("ashby", "b1"): board(1), ("ashby", "b2"): board(2)})
    report, n = jw.run(cfg, tmp_path / "s.json", tmp_path / "r.md", False, fetch, today=date(2026, 11, 24),
                       digest_out=tmp_path / "d.md")
    assert report.count("Principal Biostatistician") == 1 and (tmp_path / "d.md").read_text().count("- **[") == 1
    # Short or empty descriptions are not proof of the same posting.
    short = {("ashby", "b1"): {"jobs": [{**board(1)["jobs"][0], "descriptionPlain": "Join us."}]},
             ("ashby", "b2"): {"jobs": [{**board(2)["jobs"][0], "descriptionPlain": "Join us."}]}}
    report, n = jw.run(cfg, tmp_path / "s2.json", None, False, fake_fetch(short), today=date(2026, 11, 24))
    assert report.count("Principal Biostatistician") == 2


def test_digest_cut_line_says_role_for_one():
    jobs = [djob(f"Role {i}", summary="x" * 150) for i in range(30)]
    full = jw.render_digest(jobs, date(2026, 11, 24))
    d = jw.render_digest(jobs, date(2026, 11, 24), limit=len(full) - 10)
    assert d.rstrip().splitlines()[-1] == "…and 1 more role; the full report is attached to the workflow run."


def test_ashby_boards_known_by_slug_get_their_name_once():
    # Ashby's board API gives no company name; its job-board page asks organizationFromHostedJobsPageName.
    asked = []
    def post(url, body):
        asked.append(body["variables"]["organizationHostedJobsPageName"])
        if "ApiOrganizationFromHostedJobsPageName" not in url:
            return None
        return json.dumps({"data": {"organization": {"name": {"sandboxaq": "SandboxAQ"}.get(asked[-1])}}})
    def ajob(company, slug):
        j = jw.Job(company, "ashby", "1", "t", ["Remote"], None, "u", "x")
        j.slug = slug
        return j
    jobs = [ajob("sandboxaq", "sandboxaq"), ajob("sandboxaq", "sandboxaq"), ajob("Acme Bio", "acme"), ajob("gone", "gone")]
    names = {}
    assert jw.name_boards(jobs, names, post) == 2                           # one request per board, never for named ones
    assert [j.shown for j in jobs] == ["SandboxAQ", "SandboxAQ", "Acme Bio", "gone"] and names == {"ashby:sandboxaq": "SandboxAQ", "ashby:gone": ""}
    asked.clear()
    later = [ajob("sandboxaq", "sandboxaq")]
    assert jw.name_boards(later, names, post, limit=0) == 0 and later[0].shown == "SandboxAQ" and asked == []
    def throttled(url, body):
        raise jw.Throttled("HTTP 429")
    assert jw.name_boards([ajob("x", "x"), ajob("y", "y")], {}, throttled, workers=1) == 1   # stops at the first 429


def test_a_hidden_duplicate_counts_as_seen_with_the_one_shown(tmp_path: Path):
    # Review finding: only the copy shown was marked seen, so the hidden copy came back as new when its board was
    # read alone later (rotation), and the shown copy came back when a board read later won the tie.
    text = "Principal Biostatistician leading statistical work on oncology trials. " * 10
    def board(i):
        return {"jobs": [{"id": i, "title": "Principal Biostatistician", "location": "Remote, Europe", "isListed": True,
                          "jobUrl": f"https://jobs.ashbyhq.com/b{i}/{i}", "descriptionPlain": text}]}
    fetch = fake_fetch({("ashby", "b1"): board(1), ("ashby", "b2"): board(2)})
    head = '[filters]\ninclude_titles = ["biostatistician"]\n'
    one = '[[company]]\nname = "Precision for Medicine"\nats = "ashby"\nslug = "b1"\n'
    two = '[[company]]\nname = "Precision Medicine Group"\nats = "ashby"\nslug = "b2"\n'
    cfg, state = tmp_path / "c.toml", tmp_path / "s.json"
    cfg.write_text(head + one + two)
    assert jw.run(cfg, state, None, False, fetch, today=date(2026, 11, 24))[1] == 1
    cfg.write_text(head + two)                                                    # only the hidden copy's board
    assert jw.run(cfg, state, None, False, fetch, today=date(2026, 11, 25))[1] == 0
    state2 = tmp_path / "s2.json"
    jw.run(cfg, state2, None, False, fetch, today=date(2026, 11, 24))             # b2's copy seen first
    cfg.write_text(head + one + two)                                              # now b1's copy is the one shown
    assert jw.run(cfg, state2, None, False, fetch, today=date(2026, 11, 25))[1] == 0


def test_an_ashby_board_without_a_name_is_asked_once():
    asked = []
    def post(url, body):
        asked.append(body["variables"]["organizationHostedJobsPageName"])
        return json.dumps({"data": {"organization": None}})
    j = jw.Job("nameless", "ashby", "1", "t", ["Remote"], None, "u", "x")
    j.slug = "nameless"
    names = {}
    assert jw.name_boards([j], names, post) == 1 and names == {"ashby:nameless": ""} and j.shown == "nameless"
    assert jw.name_boards([j], names, post) == 0 and asked == ["nameless"]
    def broken(url, body):
        raise OSError("connection reset")
    names = {}
    jw.name_boards([j], names, broken)
    assert names == {}                                                             # a failed request is asked again


# --------------------------------------------------------------------------- Phenom

PHENOM = "careers.example.com/global/en"


def phenom_page(ddo: dict) -> str:
    """A Phenom page as served: the data sits in a script as `phApp.ddo = {...};`."""
    return ("<html><script>var phApp = phApp || {}; phApp.ddo = " + json.dumps(ddo)
            + "; phApp.experimentData = {};</script></html>")


def phenom_search(jobs, total=None):
    return phenom_page({"eagerLoadRefineSearch": {"status": 200, "hits": len(jobs), "totalHits": total or len(jobs),
                                                  "data": {"jobs": jobs}}})


PHENOM_JOBS = [
    {"jobId": "94139", "title": "Computational Biologist", "postedDate": "2026-11-20T00:00:00.000+0000",
     "location": "N/A, N/A, Spain", "multi_location_array": [{"location": "N/A, N/A, Spain"}, {"location": "Remote, Germany"}],
     "descriptionTeaser": "We are hiring"},
    {"jobId": "305714", "title": "Praktikant (m/w/d)", "location": "Darmstadt, Hessen, Germany"},
]


def test_phenom_search_dedupes_across_keywords_and_cleans_places():
    pages = {"bioinformatics": phenom_search(PHENOM_JOBS), "single%20cell": phenom_search(PHENOM_JOBS[:1])}
    asked = []
    def fetch(url):
        asked.append(url)
        return pages.get(url.split("keywords=")[1].split("&")[0])
    jobs = jw.fetch_board("Merck KGaA", "phenom", PHENOM, fetch, keywords=["bioinformatics", "single cell"])
    assert [j.title for j in jobs] == ["Computational Biologist", "Praktikant (m/w/d)"]
    j = jobs[0]
    assert (j.ats, j.id, j.slug, j.posted, j.text) == ("phenom", "94139", PHENOM, "2026-11-20", "")
    assert j.locations == ["Spain", "Remote, Germany"] and j.url == "https://careers.example.com/global/en/job/94139"
    assert asked[0] == "https://careers.example.com/global/en/search-results?keywords=bioinformatics"


def test_phenom_pages_only_while_the_search_holds():
    # A second page that ignores the keyword (seen live: 13 hits on page one, 915 on page two) ends the search.
    page1 = phenom_search([{"jobId": str(i), "title": f"Role {i}", "location": "Basel, Switzerland"} for i in range(10)], total=13)
    page2 = phenom_search([{"jobId": "x", "title": "Manager- A2R Finance", "location": "Seoul"}] * 10, total=915)
    fetch = lambda url: page2 if "from=10" in url else page1
    jobs = jw.fetch_board("Merck KGaA", "phenom", PHENOM, fetch, keywords=["bioinformatics"])
    assert len(jobs) == 10 and "Manager- A2R Finance" not in {j.title for j in jobs}


def test_phenom_site_that_is_not_there():
    for body in (None, "<html>a different careers site</html>"):
        with pytest.raises(LookupError):
            jw.fetch_board("X", "phenom", PHENOM, lambda url: body, keywords=["biology"])
    assert jw.throttle_key("phenom", PHENOM) == "careers.example.com"


def test_phenom_detail_fills_the_description():
    j = jw.fetch_board("Merck KGaA", "phenom", PHENOM, lambda url: phenom_search(PHENOM_JOBS[:1]), keywords=["b"])[0]
    detail = phenom_page({"jobDetail": {"data": {"job": {
        "description": "<p>Remote from anywhere in Europe.</p>", "multi_location": [{"location": "Remote, Germany"}]}}}})
    jw.fill_phenom(j, lambda url: detail if url == j.url else None)
    assert j.text == "Remote from anywhere in Europe." and j.locations == ["Remote, Germany"]
    with pytest.raises(LookupError):
        jw.fill_phenom(j, lambda url: None)


def test_run_reads_phenom_details_for_matching_new_roles(tmp_path: Path):
    cfg = tmp_path / "c.toml"
    cfg.write_text('[filters]\ninclude_titles = ["computational biolog"]\n[workday]\nkeywords = ["biology"]\n'
                   f'[[company]]\nname = "Merck KGaA"\nats = "phenom"\nslug = "{PHENOM}"\n')
    detail = phenom_page({"jobDetail": {"data": {"job": {"description": "<p>Remote from anywhere in Europe.</p>"}}}})
    gets = []
    def fetch(url):
        gets.append(url)
        return phenom_search(PHENOM_JOBS) if "search-results" in url else detail
    report, n = jw.run(cfg, tmp_path / "s.json", None, False, fetch, today=date(2026, 11, 24))
    assert "Computational Biologist" in report and "Merck KGaA" in report and "Europe" in report
    assert [u for u in gets if "/job/" in u] == ["https://careers.example.com/global/en/job/94139"]


def test_paced_systems_match_between_the_code_and_companies_toml():
    # GitHub's runners are throttled sooner than a home connection: on 2026-11-30 Workable stopped after 64 boards at
    # 1.25 s and Personio .com at its first request. Workable is slowed down and Personio gets paced lanes too.
    cfg = tomllib.loads((Path(__file__).parent.parent / "companies.toml").read_text())["discovery"]
    assert jw.DISCOVERY_INTERVAL == {"workable": 2.5, "recruitee": 1.25, "personio": 1.0, "personio_com": 1.0}
    assert jw.DISCOVERY_BUDGET["workable"] == 1200
    assert {a: float(v) for a, v in cfg["interval"].items()} == jw.DISCOVERY_INTERVAL
    assert cfg["budget"] == jw.DISCOVERY_BUDGET


def eval_job(n):
    r = next(r for r in json.loads((Path(__file__).parent.parent / "eval/roles.json").read_text()) if r["n"] == n)
    return jw.Job(company=r["company"], ats=r["ats"], id=r["id"], title=r["title"], locations=list(r["locations"]),
                  remote_flag=r["remote_flag"], url=r["url"], text=r["text"], slug=r["slug"],
                  form=list(r.get("form") or []), remote_weak=r.get("remote_weak", False))


def test_public_place_is_home_neutral():
    assert jw.public_place(eval_job(6)) == (["europe"], [])                       # Europe; Europe - Remote
    groups, countries = jw.public_place(eval_job(59))                             # Czech Republic - Remote, Cyprus
    assert groups == ["countries"] and countries == ["Czechia"]               # plain "Cyprus" is an office
    groups, countries = jw.public_place(eval_job(78))                             # 12 European countries + USA
    assert groups == ["countries", "us"] and "Czechia" in countries and len(countries) >= 10
    jw.set_home({"home": {"country": "Cyprus", "places": ["cyprus"]}})
    assert jw.public_place(eval_job(59))[0] == ["countries"]                      # [home] changes nothing
    assert jw.HOME.country == "Cyprus"                                            # and is restored afterwards


def test_public_place_worldwide_and_unclear():
    assert jw.public_place(jw.Job("A", "ashby", "1", "Scientist", ["Remote, Worldwide"], True, "u"))[0] == ["worldwide"]
    assert jw.public_place(jw.Job("A", "ashby", "1", "Scientist", ["Remote - US or Europe"], True, "u"))[0] == ["europe", "us"]
    assert jw.public_place(eval_job(36))[0] == ["unclear"]                       # "Remote Position"
    assert jw.public_place(eval_job(63))[0] == ["unclear"]                       # rules alone: text-only "anywhere"
    assert jw.public_place(jw.Job("A", "ashby", "1", "Scientist", ["Remote", "Berlin"], None, "u"))[0] == ["unclear"]


def test_public_place_follows_the_model_reading():
    job = eval_job(63)
    job.reading = reading("worldwide", quote="Fully remote - work from anywhere")
    assert jw.public_place(job)[0] == ["worldwide"]
    job.reading = reading("listed_countries", ["Brazil"], quote="Fully remote - work from anywhere")
    assert jw.public_place(job) == (["elsewhere"], [])
    job.reading = reading("office_only", ["Boston"], quote="Fully remote - work from anywhere")
    assert jw.public_place(job) == ([], [])


def test_export_role_carries_only_public_fields():
    job = jw.classify(jw.Job("acme", "ashby", "1", "Computational Biologist", ["Remote, Europe"], True,
                             "https://jobs.ashbyhq.com/acme/1", text="We  build\nmodels. " * 60, posted="2026-11-30",
                             display="Acme Bio"))
    job.fit, job.fit_why, job.verify = 9, ["secret"], "check"
    r = jw.export_role(job, "2026-12-01", broad=False, student=False)
    assert set(r) == {"key", "title", "company", "url", "system", "posted", "first_seen", "locations", "groups",
                      "countries", "evidence", "summary", "excerpt", "broad", "student", "board", "seen"}
    assert r["company"] == "Acme Bio" and r["system"] == "Ashby" and r["groups"] == ["europe"]
    assert r["evidence"] == "Listed as: Remote, Europe" and r["summary"] == ""
    assert len(r["excerpt"]) <= 400 and "  " not in r["excerpt"] and "\n" not in r["excerpt"]
    assert jw.export_role(jw.classify(jw.Job("a", "ashby", "2", "S", ["Boston"], False, "u")), "2026-12-01",
                          broad=False, student=False) is None


def test_export_evidence_prefers_the_model_quote():
    job = read_job()
    job.url = "https://jobs.ashbyhq.com/acme/1"
    job.reading = reading("europe_wide", quote="We are remote-first.")
    jw.apply_reading(job, job.reading)
    assert jw.export_role(job, "2026-12-01", False, False)["evidence"] == "“We are remote-first.”"


def test_first_seen_is_kept_and_pruned():
    state = {"first_seen": {"old": {"first": "2026-08-01", "last": "2026-09-01"}}}
    jw.record_first_seen(state, ["a"], date(2026, 12, 1))
    jw.record_first_seen(state, ["a"], date(2026, 12, 2))
    assert state["first_seen"]["a"] == {"first": "2026-12-01", "last": "2026-12-02"}
    assert "old" not in state["first_seen"]


def test_run_writes_every_role_to_json(tmp_path: Path):
    cfg = tmp_path / "companies.toml"; cfg.write_text(CONFIG)
    state, out = tmp_path / "state.json", tmp_path / "jobs.json"
    fetch = fake_fetch({("ashby", "proxima"): ASHBY, ("greenhouse", "acme"): GREENHOUSE})
    _, n_new = jw.run(cfg, state, None, False, fetch, today=date(2026, 10, 19), json_out=out)
    data = json.loads(out.read_text())
    assert n_new == 2                                                  # the issue count is unchanged
    assert any(r["groups"] == ["us"] for r in data["roles"])           # the US-only role is on the site
    assert data["counts"]["us"] >= 1 and data["boards_read"] >= 2
    assert all("fit" not in r for r in data["roles"])
    jw.run(cfg, state, None, False, fetch, today=date(2026, 10, 20), json_out=out)
    again = json.loads(out.read_text())
    assert {r["key"]: r["first_seen"] for r in again["roles"]} == {r["key"]: r["first_seen"] for r in data["roles"]}


def test_a_posting_on_two_boards_is_exported_once(tmp_path: Path):
    text = "Principal Biostatistician leading statistical work on oncology trials. " * 10
    def board(i):
        return {"jobs": [{"id": i, "title": "Principal Biostatistician", "location": "Remote, Poland", "isListed": True,
                          "jobUrl": f"https://jobs.ashbyhq.com/b{i}/{i}", "descriptionPlain": text}]}
    cfg = tmp_path / "c.toml"
    cfg.write_text('[filters]\ninclude_titles = ["biostatistician"]\n'
                   '[[company]]\nname = "Precision for Medicine"\nats = "ashby"\nslug = "b1"\n'
                   '[[company]]\nname = "Precision Medicine Group"\nats = "ashby"\nslug = "b2"\n')
    out = tmp_path / "jobs.json"
    jw.run(cfg, tmp_path / "s.json", None, False, fake_fetch({("ashby", "b1"): board(1), ("ashby", "b2"): board(2)}),
           today=date(2026, 11, 24), json_out=out)
    roles = json.loads(out.read_text())["roles"]
    assert [r["title"] for r in roles] == ["Principal Biostatistician"] and roles[0]["countries"] == ["Poland"]


def test_export_drops_a_role_whose_link_is_not_a_web_address():
    job = jw.classify(jw.Job("acme", "ashby", "1", "Computational Biologist", ["Remote, Europe"], True,
                             "javascript:alert(1)"))
    assert jw.export_role(job, "2026-12-01", False, False) is None


def test_anywhere_in_the_us_is_not_worldwide():
    # Review finding: "anywhere" or "global" next to a US or office place is not a worldwide role.
    def place(*locs):
        return jw.public_place(jw.Job("A", "ashby", "1", "Scientist", list(locs), True, "https://x.org/1"))[0]
    assert place("Remote - Anywhere in the US") == ["us"]
    assert place("Remote (Anywhere in US)") == ["us"]
    assert place("US - Remote (Anywhere)") == ["us"]
    assert "worldwide" not in place("Remote", "Global HQ - London")
    assert place("Remote - anywhere in Europe") == ["europe"]
    assert place("Remote, anywhere in the world") == ["worldwide"]


def test_evidence_quotes_the_description_when_it_decided():
    # Review finding: a role placed by its description showed only "Listed as: Remote".
    text = ("We build models for cancer genomics. " * 15 + "Applicants must reside in the United States and be "
            "authorized to work there. " + "We value curiosity. " * 5)
    job = jw.classify(jw.Job("acme", "ashby", "1", "Bioinformatics Scientist", ["Remote"], True,
                             "https://jobs.ashbyhq.com/acme/1", text=text))
    r = jw.export_role(job, "2026-12-01", False, False)
    assert r["groups"] == ["us"]
    assert r["evidence"].startswith("Listed as: Remote; the posting says: “")
    assert "must reside in the United States" in r["evidence"]
    eu = jw.classify(jw.Job("acme", "ashby", "2", "Bioinformatics Scientist", ["Remote"], True,
                            "https://jobs.ashbyhq.com/acme/2", text="You can work from anywhere in Europe. " + "x " * 50))
    assert "anywhere in Europe" in jw.export_role(eu, "2026-12-01", False, False)["evidence"]


def test_roles_on_a_board_not_read_today_stay_on_the_site(tmp_path: Path):
    # Review finding: boards are read in rotation and a throttled system is skipped for the day, so their roles
    # vanished from the site for days. Kept from the previous jobs.json for up to 14 days after last seen.
    cfg = tmp_path / "c.toml"
    cfg.write_text('[filters]\ninclude_titles = ["computational"]\nverdicts = ["us-remote", "europe-remote"]\n'
                   '[[company]]\nname = "P"\nats = "ashby"\nslug = "proxima"\n')
    state, prev, out = tmp_path / "s.json", tmp_path / "prev.json", tmp_path / "jobs.json"
    ok = fake_fetch({("ashby", "proxima"): ASHBY})
    def down(url):
        raise jw.urllib.error.URLError("timed out")
    jw.run(cfg, state, None, False, ok, today=date(2026, 12, 1), json_out=prev)
    first = json.loads(prev.read_text())["roles"]
    assert first and all(r["seen"] == "2026-12-01" and r["board"] == "ashby:proxima" for r in first)
    jw.run(cfg, state, None, False, down, today=date(2026, 12, 3), json_out=out, json_previous=prev)
    assert [r["key"] for r in json.loads(out.read_text())["roles"]] == [r["key"] for r in first]
    jw.run(cfg, state, None, False, down, today=date(2026, 12, 16), json_out=out, json_previous=prev)
    assert json.loads(out.read_text())["roles"] == []                       # 15 days unseen: dropped
    gone = fake_fetch({("ashby", "proxima"): {"jobs": []}})
    jw.run(cfg, state, None, False, gone, today=date(2026, 12, 3), json_out=out, json_previous=prev)
    assert json.loads(out.read_text())["roles"] == []                       # read, and the role is gone


def test_a_failed_export_does_not_stop_the_run(tmp_path: Path, monkeypatch):
    # Review finding: an error in the website export aborted the run before the state was saved.
    cfg = tmp_path / "companies.toml"; cfg.write_text(CONFIG)
    state = tmp_path / "state.json"
    def broken(*a, **k):
        raise ValueError("unexpected reading shape")
    monkeypatch.setattr(jw, "export_jobs", broken)
    report, n_new = jw.run(cfg, state, None, False, fake_fetch({("ashby", "proxima"): ASHBY, ("greenhouse", "acme"): GREENHOUSE}),
                           today=date(2026, 10, 19), json_out=tmp_path / "jobs.json")
    assert n_new == 2 and state.exists() and not (tmp_path / "jobs.json").exists()
    assert "jobs.json was not written (unexpected reading shape)" in report


LATCH = ("Location: remote or onsite at our Mission Bay office in San Francisco. Onsite is preferred. We have a "
         "global team, and remote teammates regularly visit the office. Benefits & Employment. In the US: full-time "
         "W-2. Health, dental, vision. Outside the US: contractor. Paid on performance. US benefits don't apply. ") * 2


def test_a_role_open_outside_the_us_as_a_contractor_is_worldwide():
    # LatchBio: "San Francisco (preferred)" is the only location, but the posting hires outside the US.
    job = jw.classify(jw.Job("latch", "ashby", "1", "AI Biologist - Aging & Longevity", ["San Francisco (preferred)"],
                             True, "https://jobs.ashbyhq.com/latch/1", text=LATCH))
    assert job.verdict == "europe-remote"                          # the owner can take it from Czechia
    r = jw.export_role(job, "2026-12-02", False, False)
    assert r["groups"] == ["worldwide", "us"]                      # open anywhere, the US included
    assert "Outside the US: contractor" in r["evidence"]
    us = jw.classify(jw.Job("acme", "ashby", "2", "Scientist", ["San Francisco"], True, "https://x.org/2",
                            text="Remote within the US. Outside the US we do not hire. " * 3))
    assert jw.public_place(us)[0] == ["us"]                         # no hiring outside the US: stays US


def test_outside_the_us_wording_that_closes_a_role_does_not_open_it():
    # Review finding: these sentences matched and pushed US roles into the top group.
    for text in ["Outside the United States, contractors are not eligible for this position.",
                 "We are unable to hire outside the U.S. Contractors and agencies, please do not contact us.",
                 "Benefits for employees outside the US (contractors are not eligible).",
                 "While we would love to hire anywhere in the world, this role is open in the US and UK only.",
                 "Our framework lets scientists anywhere in the world share results.",
                 "Our network connects remote labs anywhere in the world."]:
        job = jw.classify(jw.Job("a", "ashby", "1", "Scientist", ["San Francisco"], True, "https://x.org/1",
                                 text=text + " We build models. " * 5))
        assert job.verdict == "us-remote", text
        assert jw.public_place(job)[0] == ["us"], text
    for text in ["Outside the US: contractor.", "Outside the US, you'll join as a contractor.",
                 "We hire globally.", "You can work from anywhere in the world."]:
        job = jw.classify(jw.Job("a", "ashby", "1", "Scientist", ["San Francisco"], True, "https://x.org/1",
                                 text=text + " We build models. " * 5))
        assert jw.public_place(job)[0] == ["worldwide", "us"], text


def test_us_only_wording_beats_outside_the_us_wording():
    job = jw.classify(jw.Job("a", "ashby", "1", "Scientist", ["Remote - Europe"], True, "https://x.org/1",
                             text="Outside the US: contractor. You must be authorized to work in the United States. " * 3))
    assert "worldwide" not in jw.public_place(job)[0]
    office = jw.classify(jw.Job("a", "ashby", "2", "Scientist", ["Boston"], False, "https://x.org/2",
                                text="Outside the US: contractor. " * 3))
    assert not any("opens it beyond" in r for r in office.reasons)        # not remote: no such reason
