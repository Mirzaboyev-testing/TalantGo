"""Admin site: full details of every signed-up student, company and university (2026-12-01, the owner asked to see
phones, faculty, group, field and who the person is, without asking the student's consent)."""
from sqlalchemy import update

from app.core.db import SessionLocal
from app.models import User
from app.services import admin_access
from tests.conftest import owner_headers as owner
from tests.test_admin_access import account_id
from tests.test_career import make_student, uni_id
from tests.test_pipeline_and_inbox import API, live_job
from tests.test_ranking_and_admin import staff_account
from tests.test_university_panel2 import staff_form


async def student_with_contacts(client, make_user, name="Dilnoza Aliyeva") -> dict:
    student = await make_student(client, make_user, name)
    async with SessionLocal() as session:
        await session.execute(update(User).where(User.id == student["id"]).values(
            phone="+998 90 123-45-67", group_name="825-23", job_fields=["data"], work_industries=["it"],
            show_phone=False, city="Toshkent"))
        await session.commit()
    return student


async def test_the_list_shows_who_each_student_is_and_how_to_reach_them(client, make_user):
    student = await student_with_contacts(client, make_user)
    admin = await owner(client)
    rows = (await client.get(f"{API}/admin/users", headers=admin)).json()
    row = next(r for r in rows if r["id"] == student["id"])
    # the phone shows even though the student keeps it hidden from peers: admins don't need the student's consent
    assert row["phone"] == "+998 90 123-45-67" and row["group_name"] == "825-23"
    assert row["faculty"] == "Iqtisodiyot" and row["course"] == 3 and row["university_name"]
    assert row["job_fields"] == ["data"] and row["work_industries"] == ["it"] and row["track_id"]

    card = (await client.get(f"{API}/admin/users/{student['id']}", headers=admin)).json()
    assert card["phone"] == "+998 90 123-45-67" and card["track_title"] and card["university_ref"]["short_name"] == "TDIU"
    assert card["skills"] == ["SQL", "Excel", "Power BI"] and card["languages"] == ["Ingliz B2"]
    assert card["student_number"] == "HEMIS-Dilnoza Aliyeva"          # the owner has the "students" permission
    assert card["consent_at"] and card["company"] is None and card["staff"] is None
    assert card["submissions"] == 0 and card["applications"] == 0
    assert (await client.get(f"{API}/admin/users/999999", headers=admin)).status_code == 404


async def test_search_by_phone_name_university_or_company_in_the_body(client, make_user):
    student = await student_with_contacts(client, make_user)
    other = await make_student(client, make_user, "Bekzod Rozmatov")
    hr, _ = await live_job(client, make_user)
    admin = await owner(client)

    async def found(**body) -> set[int]:
        r = await client.post(f"{API}/admin/users/search", json=body, headers=admin)
        assert r.status_code == 200, r.text
        return {u["id"] for u in r.json()}

    # any way of writing the number finds it: spaces, dashes, with or without the country code
    for typed in ("90 123 45 67", "901234567", "+998901234567", "123-45"):
        ids = await found(q=typed)
        assert student["id"] in ids and other["id"] not in ids, typed
    assert student["id"] not in await found(q="12")                       # two digits are not a phone search
    assert student["id"] in await found(q="dilnoza") and other["id"] not in await found(q="dilnoza")
    assert {student["id"], other["id"]} <= await found(q="TDIU")         # the university's short name
    assert hr["id"] in await found(q="Data Solutions")                    # the company's name
    assert await found(account_type="employer") == {hr["id"]}
    assert student["id"] in await found(account_type="student") and hr["id"] not in await found(account_type="student")


async def test_company_rows_list_every_hr_person_and_the_jobs(client, make_user):
    hr, _ = await live_job(client, make_user)
    second = await make_user("HR Sardor")
    async with SessionLocal() as session:
        await session.execute(update(User).where(User.id == second["id"]).values(
            company_id=hr["company_id"], account_type="employer", phone="+998935554433", job_title="Rekruter"))
        await session.commit()
    admin = await owner(client)
    row = next(c for c in (await client.get(f"{API}/admin/companies", headers=admin)).json() if c["id"] == hr["company_id"])
    assert row["contact"]["phone"] == "+998901234567" and row["contact"]["full_name"] == "Nigora Karimova"
    assert [p["full_name"] for p in row["people"]] == ["Nigora Karimova", "HR Sardor"]
    assert row["people"][1]["phone"] == "+998935554433" and row["people"][1]["job_title"] == "Rekruter"
    assert row["jobs_total"] == 1 and row["jobs_live"] == 1

    card = (await client.get(f"{API}/admin/users/{hr['id']}", headers=admin)).json()
    assert card["company"]["name"] == "Data Solutions MChJ" and card["company_name"] == "Data Solutions MChJ"
    assert card["job_title"] == "HR menejer"


async def test_university_card_shows_staff_contacts_and_student_numbers(client, make_user):
    staff = await staff_form(client, make_user)
    assert staff["response"].status_code == 201
    await student_with_contacts(client, make_user)
    tdiu = await uni_id("TDIU")
    admin = await owner(client)

    row = next(u for u in (await client.get(f"{API}/admin/universities", headers=admin)).json() if u["id"] == tdiu)
    assert row["students"] == 1 and row["staff"] == 0 and row["staff_waiting"] == 1
    assert "phone" not in row                                             # the open list carries counts only

    card = (await client.get(f"{API}/admin/universities/{tdiu}", headers=admin)).json()
    assert card["students"] == 1 and card["students_verified"] == 0
    assert card["by_faculty"] == [{"faculty": "Iqtisodiyot", "students": 1}]
    person = card["staff"][0]
    assert person["full_name"] == "Aziza Karimova" and person["phone"] == "+998901234567"
    assert person["work_email"] == "karyera@tdiu.uz" and person["status"] == "pending" and person["doc"]["url"]
    assert (await client.get(f"{API}/admin/universities/999999", headers=admin)).status_code == 404

    staff_card = (await client.get(f"{API}/admin/users/{staff['id']}", headers=admin)).json()
    assert staff_card["staff"]["university"] and staff_card["staff_status"] == "pending"


async def test_details_follow_the_permissions_the_owner_switches(client, make_user):
    student = await student_with_contacts(client, make_user)
    tdiu = await uni_id("TDIU")
    analyst = await staff_account(client, "analyst", "analyst-details@careerup.test")
    for method, path in (("GET", f"/admin/users/{student['id']}"), ("POST", "/admin/users/search"),
                         ("GET", f"/admin/universities/{tdiu}")):
        r = await client.request(method, f"{API}{path}", json={} if method == "POST" else None, headers=analyst)
        assert r.status_code == 403, (path, r.status_code)
    assert (await client.get(f"{API}/admin/universities", headers=analyst)).status_code == 200     # counts stay open

    # "users" on, "students" off: the card opens, the student number (HEMIS ID) stays hidden
    owner_h = await owner(client)
    aid = await account_id(client, "analyst-details@careerup.test")
    await client.patch(f"{API}/admin/accounts/{aid}", json={"permissions": ["users"]}, headers=owner_h)
    card = (await client.get(f"{API}/admin/users/{student['id']}", headers=analyst)).json()
    assert card["phone"] == "+998 90 123-45-67" and card["student_number"] is None
    assert (await client.get(f"{API}/admin/universities/{tdiu}", headers=analyst)).status_code == 403

    await client.patch(f"{API}/admin/accounts/{aid}", json={"permissions": ["users", "students", "universities"]},
                       headers=owner_h)
    assert (await client.get(f"{API}/admin/users/{student['id']}", headers=analyst)).json()["student_number"]
    assert (await client.get(f"{API}/admin/universities/{tdiu}", headers=analyst)).status_code == 200


def test_new_routes_have_rules():
    assert admin_access.required("GET", "/admin/users/{user_id}") == "users"
    assert admin_access.required("POST", "/admin/users/search") == "users"
    assert admin_access.required("GET", "/admin/universities/{university_id}") == "universities"
    assert admin_access.required("GET", "/admin/universities") is None    # the catalogue list is an open read
