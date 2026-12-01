"""Which students a company wants (2026-11-30): the job functions students and jobs use, plus its own words for
"other", instead of the platform's five course tracks. Earlier track choices move over once."""
from sqlalchemy import select, update

from app.api.employer import company_profile_check
from app.core.db import SessionLocal, engine
from app.core.upgrades import upgrade
from app.models import Company, Track
from tests.test_career import COMPANY, make_employer

API = "/api/v1"


async def test_company_picks_job_functions_and_writes_its_own(client, make_user):
    hr = await make_employer(client, make_user)
    h = hr["headers"]
    body = {**COMPANY, "cooperation": ["internship"]}

    r = await client.patch(f"{API}/employer/company", json={**body, "wanted_fields": ["banking"]}, headers=h)
    assert r.status_code == 422                                  # only the list's job functions

    c = (await client.patch(f"{API}/employer/company", headers=h, json={
        **body, "wanted_fields": ["finance", "marketing", "management"], "wanted_other": "  Bank ishi, sug'urta  "})).json()
    assert c["wanted_fields"] == ["finance", "marketing", "management", "other"] and c["wanted_other"] == "Bank ishi, sug'urta"

    # dropping "other" drops its words; an edit that leaves the fields out keeps them
    c = (await client.patch(f"{API}/employer/company", json={**body, "wanted_fields": ["finance"]}, headers=h)).json()
    assert c["wanted_fields"] == ["finance"] and c["wanted_other"] == ""
    c = (await client.patch(f"{API}/employer/company", json=body, headers=h)).json()
    assert c["wanted_fields"] == ["finance"]

    # the profile check counts it as filled in
    async with SessionLocal() as session:
        assert "tracks" not in company_profile_check(await session.get(Company, hr["company_id"]))["missing"]


async def test_earlier_track_choices_move_to_job_functions_once(client, make_user):
    hr = await make_employer(client, make_user)
    async with SessionLocal() as session:
        ids = dict((await session.execute(select(Track.slug, Track.id))).all())
        await session.execute(update(Company).where(Company.id == hr["company_id"]).values(
            wanted_track_ids=[ids["data-analytics"], ids["machine-learning"], ids["backend"]], wanted_fields=["marketing"]))
        await session.commit()

    for _ in range(2):                                           # runs on every start: the second run changes nothing
        async with engine.begin() as conn:
            await upgrade(conn)
        async with SessionLocal() as session:
            company = await session.get(Company, hr["company_id"])
            assert company.wanted_fields == ["data", "marketing", "software"] and company.wanted_track_ids == []
