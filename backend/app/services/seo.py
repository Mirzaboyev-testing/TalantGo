"""What search engines read before any JavaScript runs: a title, description and canonical address per public page,
structured data (the organisation; each vacancy as a JobPosting for Google's job search), sitemap.xml and robots.txt.

The web app is a single page, so every address used to answer with the same <title>. The server now fills the head
of index.html per address (main.py), and private screens (panels, sign-in) are kept out of search results."""
import html
import json
import re
from datetime import date, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.brand import BRAND
from ..core.config import settings
from ..models import Company, Job, University

SITE_TITLE = f"{BRAND}: talabalar uchun tajriba, amaliyot va birinchi ish"
SITE_DESCRIPTION = (f"{BRAND}: talabalar o'qish davomida haftalik real vazifalar bajarib tasdiqlangan portfolio yig'adi, "
                    "kompaniyalar esa ularni reyting bo'yicha tanlab amaliyot va ishga oladi.")
# screens behind a sign-in or one-time links: never in search results
PRIVATE = re.compile(r"^/(admin|talaba|korxona|universitet|kirish|parol-tiklash)(/|$)")
STATIC_PAGES = {
    "": (SITE_TITLE, SITE_DESCRIPTION),
    "vakansiyalar": (f"Vakansiyalar va amaliyotlar talabalar uchun — {BRAND}",
                     "O'zbekistondagi kompaniyalarning talabalar va yangi bitiruvchilar uchun amaliyot, yarim stavka "
                     "va junior vakansiyalari. Bir bosishda ariza bering."),
    "korxonalar": (f"Talabalar bilan ishlaydigan kompaniyalar — {BRAND}",
                   "Talabalarga amaliyot, vazifa va birinchi ish taklif qiladigan, admin tekshirgan kompaniyalar."),
    "universitetlar": (f"Universitetlar — {BRAND}",
                       "Platformaga qo'shilgan universitetlar: tasdiqlangan talabalar, hamkor kompaniyalar va bandlik."),
    "reyting": (f"Universitetlar reytingi: bitiruvchilar bandligi — {BRAND}",
                "Kompaniya tasdiqlagan ish va amaliyotlar asosidagi universitetlar reytingi."),
    "biz-haqimizda": (f"Biz haqimizda — {BRAND}",
                      f"{BRAND} talabalar, kompaniyalar va universitetlarni bog'laydi: real tajriba, tasdiqlangan "
                      "portfolio va birinchi ish."),
}
EMPLOYMENT = {"internship": "INTERN", "part_time": "PART_TIME", "junior": "FULL_TIME", "project": "CONTRACTOR"}


def base() -> str:
    return settings.public_url.rstrip("/")


def _plain(text: str, limit: int = 160) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


def _id(part: str) -> int | None:
    return int(part) if part.isdigit() and len(part) < 10 else None


def organization() -> dict:
    return {"@context": "https://schema.org", "@type": "Organization", "name": BRAND, "url": base() + "/",
            "logo": base() + "/icon-512.png", "sameAs": ["https://t.me/careerup_uz_bot"]}


def job_posting(job: Job) -> dict:
    data = {
        "@context": "https://schema.org", "@type": "JobPosting", "title": job.title,
        "description": html.escape(job.description, quote=False).replace("\n", "<br>")
                       + (("<br><br>" + html.escape(job.requirements, quote=False).replace("\n", "<br>"))
                          if job.requirements else ""),
        "datePosted": job.created_at.date().isoformat() if job.created_at else date.today().isoformat(),
        "employmentType": EMPLOYMENT.get(job.kind, "OTHER"),
        "hiringOrganization": {"@type": "Organization", "name": job.company.name,
                               **({"sameAs": job.company.website} if job.company.website else {})},
        "directApply": True, "url": f"{base()}/vakansiyalar/{job.id}",
    }
    if job.deadline:
        data["validThrough"] = f"{job.deadline.isoformat()}T23:59:59+05:00"
    if job.work_mode == "remote":
        data["jobLocationType"] = "TELECOMMUTE"
        data["applicantLocationRequirements"] = {"@type": "Country", "name": "UZ"}
    else:
        data["jobLocation"] = {"@type": "Place", "address": {"@type": "PostalAddress", "addressCountry": "UZ",
                                                             **({"addressLocality": job.city} if job.city else {})}}
    if job.is_paid and job.salary_from:
        value = {"@type": "QuantitativeValue", "unitText": "MONTH", "minValue": job.salary_from}
        if job.salary_to:
            value["maxValue"] = job.salary_to
        data["baseSalary"] = {"@type": "MonetaryAmount", "currency": "UZS", "value": value}
    return data


async def head_for(session: AsyncSession, path: str) -> dict:
    """title, description, canonical, robots and structured data for one address of the web app."""
    from ..api.jobs import visible_jobs
    from ..api.public import joined_universities
    clean = "/" + path.strip("/")
    head = {"title": SITE_TITLE, "description": SITE_DESCRIPTION, "canonical": base() + clean,
            "robots": "index, follow", "jsonld": [], "og_type": "website"}
    if PRIVATE.match(clean):
        return {**head, "robots": "noindex, nofollow", "canonical": None}
    parts = [p for p in clean.split("/") if p]
    if not parts:
        head["jsonld"] = [organization(), {"@context": "https://schema.org", "@type": "WebSite", "name": BRAND,
                                           "url": base() + "/", "inLanguage": "uz"}]
        return head
    section, item = parts[0], (parts[1] if len(parts) > 1 else None)
    if section in STATIC_PAGES and item is None and len(parts) == 1:
        head["title"], head["description"] = STATIC_PAGES[section]
        return head
    missing = {**head, "title": f"Sahifa topilmadi — {BRAND}", "robots": "noindex, follow", "canonical": None}
    item_id = _id(item) if item else None
    if item_id is None or len(parts) != 2:
        return missing
    if section == "vakansiyalar":
        job = (await session.execute(visible_jobs().where(Job.id == item_id))).scalar_one_or_none()
        if job is None:
            return missing
        where = f", {job.city}" if job.city else ""
        return {**head, "title": f"{job.title} — {job.company.name}{where} | {BRAND}",
                "description": _plain(f"{job.company.name}: {job.description}"), "og_type": "article",
                "jsonld": [job_posting(job)]}
    if section == "korxonalar":
        company = await session.get(Company, item_id)
        if company is None or company.status != "approved":
            return missing
        return {**head, "title": f"{company.name} — talabalar uchun vakansiya va amaliyot | {BRAND}",
                "description": _plain(company.description or f"{company.name} kompaniyasi {BRAND}da.")}
    if section == "universitetlar":
        uni = await session.get(University, item_id)
        if uni is None or not uni.is_active:
            return missing
        joined = await session.scalar(select(func.count()).where(University.id == uni.id,
                                                                 University.id.in_(joined_universities())))
        # the 200+ catalogue entries stay reachable (the ranking links them) but only joined ones are indexed
        return {**head, "title": f"{uni.name} ({uni.short_name}) — talabalar va bandlik | {BRAND}",
                "description": _plain(uni.description or f"{uni.name}, {uni.city}: talabalar, hamkor kompaniyalar va "
                                                          "bitiruvchilar bandligi."),
                "robots": "index, follow" if joined else "noindex, follow"}
    return missing


def render(page: str, head: dict) -> str:
    """index.html with this page's head: title, description, Open Graph, canonical, robots, JSON-LD."""
    title, description = html.escape(head["title"]), html.escape(head["description"], quote=True)
    page = re.sub(r"<title>.*?</title>", f"<title>{title}</title>", page, count=1, flags=re.S)
    page = re.sub(r'<meta name="description" content="[^"]*"\s*/?>',
                  f'<meta name="description" content="{description}" />', page, count=1)
    page = re.sub(r'<meta property="og:title" content="[^"]*"\s*/?>',
                  f'<meta property="og:title" content="{title}" />', page, count=1)
    page = re.sub(r'<meta property="og:description" content="[^"]*"\s*/?>',
                  f'<meta property="og:description" content="{description}" />', page, count=1)
    page = re.sub(r'<meta property="og:image" content="[^"]*"\s*/?>',
                  f'<meta property="og:image" content="{html.escape(base())}/icon-512.png" />', page, count=1)
    page = re.sub(r'<meta property="og:type" content="[^"]*"\s*/?>',
                  f'<meta property="og:type" content="{head["og_type"]}" />', page, count=1)
    page = re.sub(r'<meta name="robots" content="[^"]*"\s*/?>',
                  f'<meta name="robots" content="{head["robots"]}" />', page, count=1)
    # crawlers that skip JavaScript still read what the page is about
    page = re.sub(r"<noscript>.*?</noscript>", f"<noscript><h1>{title}</h1><p>{description}</p></noscript>", page,
                  count=1, flags=re.S)
    extra = []
    if head.get("canonical"):
        url = html.escape(head["canonical"], quote=True)
        extra += [f'<link rel="canonical" href="{url}" />', f'<meta property="og:url" content="{url}" />']
    for block in head.get("jsonld", []):
        # text from companies must not end the script element: < > & become \u escapes, the JSON means the same
        data = json.dumps(block, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
        extra.append(f'<script type="application/ld+json">{data}</script>')
    if extra:
        page = page.replace("</head>", "    " + "\n    ".join(extra) + "\n  </head>", 1)
    return page


async def sitemap(session: AsyncSession) -> str:
    from ..api.jobs import visible_jobs
    from ..api.public import joined_universities
    today = date.today().isoformat()
    urls: list[tuple[str, str, str]] = [(base() + "/", today, "1.0")]
    urls += [(f"{base()}/{p}", today, "0.8") for p in STATIC_PAGES if p]
    for job in (await session.execute(visible_jobs().order_by(Job.id.desc()).limit(5000))).scalars():
        urls.append((f"{base()}/vakansiyalar/{job.id}", (job.created_at or datetime.now()).date().isoformat(), "0.9"))
    for cid, created in (await session.execute(select(Company.id, Company.created_at)
                                               .where(Company.status == "approved").limit(5000))).all():
        urls.append((f"{base()}/korxonalar/{cid}", (created or datetime.now()).date().isoformat(), "0.6"))
    for (uid,) in (await session.execute(select(University.id).where(
            University.is_active.is_(True), University.id.in_(joined_universities())).limit(5000))).all():
        urls.append((f"{base()}/universitetlar/{uid}", today, "0.6"))
    body = "".join(f"  <url><loc>{html.escape(u)}</loc><lastmod>{m}</lastmod><priority>{p}</priority></url>\n"
                   for u, m, p in urls)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"{body}</urlset>\n")


def robots() -> str:
    return "\n".join([
        "User-agent: *", "Allow: /",
        "Disallow: /api/", "Disallow: /admin",
        # the panels and sign-in; "$" keeps /korxonalar and /universitetlar (public lists) open
        "Disallow: /talaba$", "Disallow: /talaba/", "Disallow: /korxona$", "Disallow: /korxona/",
        "Disallow: /universitet$", "Disallow: /universitet/", "Disallow: /kirish", "Disallow: /parol-tiklash",
        "", f"Sitemap: {base()}/sitemap.xml", "",
    ])
