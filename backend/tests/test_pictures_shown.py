"""Uploaded pictures reach the lists that show the person or organisation (2026-12-01): a company's logo on its
partnership rows, a university's logo on its events, a student's photo on the rating, in group members and on the
company's dashboard, instead of initials."""
from types import SimpleNamespace

from sqlalchemy import update

from app.api.events import _organiser
from app.core.db import SessionLocal
from app.models import Company, User
from tests.test_career import make_student, uni_id, upload_doc
from tests.test_company_panel import PNG
from tests.test_pipeline_and_inbox import API, applied_student, live_job
from tests.test_university_panel import approved_staff

PHOTO = "https://t.me/i/userpic/320/aziza.jpg"


async def _photo(user_id: int, url: str = PHOTO) -> None:
    async with SessionLocal() as session:
        await session.execute(update(User).where(User.id == user_id).values(photo_url=url))
        await session.commit()


async def test_partner_rows_carry_the_company_logo(client, make_user):
    hr, _ = await live_job(client, make_user)
    staff = await approved_staff(client, make_user)
    logo = await upload_doc(client, hr["headers"], "logo.png", PNG)
    async with SessionLocal() as session:
        await session.execute(update(Company).where(Company.id == hr["company_id"]).values(logo_file_id=logo))
        await session.commit()
    tdiu = await uni_id("TDIU")
    r = await client.post(f"{API}/employer/universities/{tdiu}/partnership", json={}, headers=hr["headers"])
    assert r.status_code == 201 and r.json()["company_logo"] == f"{API}/public/companies/{hr['company_id']}/logo?v={logo}"
    row = (await client.get(f"{API}/university/partners", headers=staff["headers"])).json()[0]
    assert row["company_logo"] == f"{API}/public/companies/{hr['company_id']}/logo?v={logo}"
    assert (await client.get(row["company_logo"])).status_code == 200


def test_university_events_carry_the_university_logo():
    uni = SimpleNamespace(id=4, short_name="TDIU", logo_file_id=17)
    shown = _organiser(SimpleNamespace(company_id=None, university_id=4, university=uni))
    assert shown["organiser_logo"] == "/api/v1/public/universities/4/logo?v=17"
    plain = _organiser(SimpleNamespace(company_id=None, university_id=4, university=SimpleNamespace(id=4, short_name="TDIU", logo_file_id=None)))
    assert plain["organiser_logo"] is None


async def test_rating_and_group_members_show_the_photo(client, make_user):
    a, b = await make_student(client, make_user, "Aziza"), await make_student(client, make_user, "Bekzod")
    await _photo(a["id"])
    rows = (await client.get(f"{API}/leaderboard", headers=b["headers"])).json()["rows"]
    photos = {r["id"]: r["photo_url"] for r in rows}
    assert photos[a["id"]] == PHOTO and photos[b["id"]] is None

    g = (await client.post(f"{API}/groups", json={"name": "SQL o'rganamiz"}, headers=a["headers"])).json()
    members = (await client.get(f"{API}/groups/{g['id']}", headers=a["headers"])).json()["member_list"]
    assert members[0]["photo_url"] == PHOTO


async def test_company_dashboard_shows_the_applicant_photo(client, make_user):
    hr, job = await live_job(client, make_user)
    student = await applied_student(client, make_user, job)
    await _photo(student["id"])
    d = (await client.get(f"{API}/employer/dashboard", headers=hr["headers"])).json()
    assert d["recent"][0]["photo_url"] == PHOTO
