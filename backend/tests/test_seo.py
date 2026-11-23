"""Search readiness: robots.txt, sitemap.xml, a head per public page (title, description, canonical, robots) and
structured data (Organization on the home page, JobPosting on each live vacancy)."""
import json
import re

from app.core.db import SessionLocal
from app.services import seo
from tests.conftest import owner_headers as owner
from tests.test_career import JOB
from tests.test_pipeline_and_inbox import API, live_job
from tests.test_university_panel import approved_staff, uni_id

INDEX = """<!doctype html><html lang="uz"><head>
<title>Careerup: talabalar uchun tajriba, amaliyot va birinchi ish</title>
<meta name="description" content="eski" />
<meta property="og:type" content="website" />
<meta property="og:title" content="eski" />
<meta property="og:image" content="/icon-512.png" />
<meta property="og:description" content="eski" />
<meta name="robots" content="index, follow" />
</head><body><div id="root"></div><noscript>JavaScript kerak</noscript></body></html>"""


async def head(path: str) -> dict:
    async with SessionLocal() as session:
        return await seo.head_for(session, path)


def jsonld(page: str) -> list[dict]:
    return [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)]


async def test_robots_keeps_panels_out_and_points_to_the_sitemap(client):
    r = await client.get("/robots.txt")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")
    lines = r.text.splitlines()
    for rule in ("Disallow: /api/", "Disallow: /admin", "Disallow: /talaba/", "Disallow: /korxona$", "Disallow: /kirish"):
        assert rule in lines
    # the public lists share a prefix with the panels: they must stay open
    assert not any(line.startswith("Disallow: /korxonalar") or line.startswith("Disallow: /universitetlar") for line in lines)
    assert f"Sitemap: {seo.base()}/sitemap.xml" in lines


async def test_sitemap_lists_live_jobs_approved_companies_and_joined_universities_only(client, make_user):
    hr, job = await live_job(client, make_user)
    await approved_staff(client, make_user, short="TDIU")
    r = await client.get("/sitemap.xml")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/xml")
    locs = re.findall(r"<loc>(.*?)</loc>", r.text)
    b = seo.base()
    assert locs[0] == f"{b}/" and f"{b}/vakansiyalar" in locs and f"{b}/biz-haqimizda" in locs
    assert f"{b}/vakansiyalar/{job['id']}" in locs and f"{b}/korxonalar/{hr['company_id']}" in locs
    tdiu, tatu = await uni_id("TDIU"), await uni_id("TATU")
    assert f"{b}/universitetlar/{tdiu}" in locs and f"{b}/universitetlar/{tatu}" not in locs   # catalogue only
    assert not any("/talaba" in u or "/kirish" in u or "/admin" in u for u in locs)

    # a closed job leaves the sitemap; its page is no longer indexed
    await client.post(f"{API}/employer/jobs/{job['id']}/close", headers=hr["headers"])
    assert f"{b}/vakansiyalar/{job['id']}" not in (await client.get("/sitemap.xml")).text
    gone = await head(f"vakansiyalar/{job['id']}")
    assert gone["robots"].startswith("noindex") and gone["canonical"] is None


async def test_job_page_gets_its_own_title_and_a_job_posting(client, make_user):
    hr, job = await live_job(client, make_user)
    h = await head(f"vakansiyalar/{job['id']}")
    assert h["title"].startswith(f"{JOB['title']} — ") and "Toshkent" in h["title"] and h["robots"] == "index, follow"
    assert h["canonical"] == f"{seo.base()}/vakansiyalar/{job['id']}"
    posting = h["jsonld"][0]
    assert posting["@type"] == "JobPosting" and posting["employmentType"] == "INTERN"
    assert posting["jobLocation"]["address"] == {"@type": "PostalAddress", "addressCountry": "UZ", "addressLocality": "Toshkent"}
    assert posting["baseSalary"]["currency"] == "UZS" and posting["baseSalary"]["value"]["maxValue"] == 3_000_000
    assert posting["hiringOrganization"]["name"] and posting["datePosted"]

    page = seo.render(INDEX, h)
    assert page.count("<title>") == 1 and f"<title>{JOB['title']} — " in page
    assert f'<link rel="canonical" href="{seo.base()}/vakansiyalar/{job["id"]}" />' in page
    assert f'<meta property="og:image" content="{seo.base()}/icon-512.png" />' in page
    assert '<meta property="og:type" content="article" />' in page and "eski" not in page
    assert jsonld(page)[0]["title"] == JOB["title"]
    assert f"<noscript><h1>{JOB['title']}" in page


async def test_text_from_companies_cannot_break_out_of_the_head(client, make_user):
    admin = await owner(client)
    hr, _ = await live_job(client, make_user)
    evil = {**JOB, "title": 'Stajyor </script><script>alert(1)</script> "x"', "work_mode": "remote"}
    job = (await client.post(f"{API}/employer/jobs", json=evil, headers=hr["headers"])).json()
    await client.post(f"{API}/admin/jobs/{job['id']}/review", json={"approve": True}, headers=admin)
    h = await head(f"vakansiyalar/{job['id']}")
    page = seo.render(INDEX, h)
    assert "<script>alert(1)" not in page
    assert page.count("</script>") == 1                       # only the JSON-LD block's own end tag
    posting = jsonld(page)[0]
    assert posting["title"] == evil["title"] and posting["jobLocationType"] == "TELECOMMUTE"


async def test_home_lists_and_private_screens(client, make_user):
    home = await head("")
    assert home["canonical"] == f"{seo.base()}/" and {b["@type"] for b in home["jsonld"]} == {"Organization", "WebSite"}
    lists = await head("vakansiyalar")
    assert lists["title"].startswith("Vakansiyalar") and lists["canonical"] == f"{seo.base()}/vakansiyalar"
    for private in ("talaba", "talaba/profil", "korxona", "universitet/talabalar", "admin", "kirish", "kirish/korxona",
                    "parol-tiklash"):
        h = await head(private)
        assert h["robots"] == "noindex, nofollow" and h["canonical"] is None and h["jsonld"] == [], private
        assert 'content="noindex, nofollow"' in seo.render(INDEX, h)
    for unknown in ("bunday-sahifa-yoq", "vakansiyalar/abc", "vakansiyalar/999999", "korxonalar/1/2"):
        assert (await head(unknown))["robots"].startswith("noindex"), unknown

    # a catalogue university is reachable but not indexed until someone from it joins
    tatu = await uni_id("TATU")
    assert (await head(f"universitetlar/{tatu}"))["robots"] == "noindex, follow"
    await approved_staff(client, make_user, short="TATU")
    assert (await head(f"universitetlar/{tatu}"))["robots"] == "index, follow"
