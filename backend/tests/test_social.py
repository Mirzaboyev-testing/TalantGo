"""The student community (docs/16-hamjamiyat.md): follows and counts, blocks, finding people by name in Latin or
Cyrillic and by filters, the person page, messages between students with requests (accept, answer, decline, the
pending limit), notices to followers about new posts, and the feed's «following» scope."""
from sqlalchemy import update

from app.core.db import SessionLocal
from app.models import User
from tests.test_career import uni_id
from tests.test_signup_and_tests import approved_employer, full_student

API = "/api/v1"


async def student(client, make_user, name: str, **changes) -> dict:
    u = await full_student(client, make_user, name)
    if "university" in changes:
        changes["university_id"] = await uni_id(changes.pop("university"))
    if changes:
        r = await client.patch(f"{API}/me", json=changes, headers=u["headers"])
        assert r.status_code == 200, r.text
    return u


async def notices(client, who: dict) -> list[dict]:
    return (await client.get(f"{API}/me/notifications", headers=who["headers"])).json()["items"]


async def follow(client, who: dict, target: dict):
    return await client.post(f"{API}/people/{target['id']}/follow", headers=who["headers"])


async def test_follow_counts_and_notice(client, make_user):
    ali, vali, gani = (await student(client, make_user, "Ali Karimov"), await student(client, make_user, "Vali Saidov"),
                       await student(client, make_user, "Gani Rustamov"))
    r = await follow(client, vali, ali)
    assert r.status_code == 200 and r.json() == {"following": True, "followers_n": 1}
    assert (await follow(client, vali, ali)).json()["followers_n"] == 1            # twice is still one
    await follow(client, gani, ali)
    await follow(client, ali, vali)
    page = (await client.get(f"{API}/people/{ali['id']}", headers=vali["headers"])).json()
    assert page["followers_n"] == 2 and page["following_n"] == 1
    assert page["following"] is True and page["follows_me"] is True and page["can_message"] is True
    mine = (await client.get(f"{API}/people/{ali['id']}", headers=ali["headers"])).json()
    assert mine["is_me"] is True and mine["can_message"] is False
    # one collapsed notice for two new followers
    n = [x for x in await notices(client, ali) if x["kind"] == "follow_new"]
    assert len(n) == 1 and "2 ta yangi kuzatuvchi" in n[0]["text"]
    lists = (await client.get(f"{API}/people/{ali['id']}/followers", headers=gani["headers"])).json()
    assert {p["full_name"] for p in lists} == {"Vali Saidov", "Gani Rustamov"}
    following = (await client.get(f"{API}/people/{ali['id']}/following", headers=gani["headers"])).json()
    assert [p["full_name"] for p in following] == ["Vali Saidov"]
    r = await client.delete(f"{API}/people/{ali['id']}/follow", headers=vali["headers"])
    assert r.json() == {"following": False, "followers_n": 1}
    # nobody follows themselves
    assert (await follow(client, ali, ali)).status_code == 404


async def test_people_search_latin_cyrillic_and_filters(client, make_user):
    me = await student(client, make_user, "Ali Karimov", job_fields=["data"])
    await student(client, make_user, "Алимова Муслима", course=3)
    await student(client, make_user, "Xo'jayev Bobur", skills=["SQL", "Power BI"], job_fields=["marketing"])
    await student(client, make_user, "Sardor Toshmatov", university="TATU", faculty="Kompyuter injiniringi")
    unfinished = await make_user("Yashirin Talaba")                                  # no consent: never shown
    names = lambda r: [p["full_name"] for p in r.json()]                             # noqa: E731
    r = await client.get(f"{API}/people", params={"q": "alimova"}, headers=me["headers"])
    assert names(r) == ["Алимова Муслима"]
    r = await client.get(f"{API}/people", params={"q": "Хўжаев"}, headers=me["headers"])
    assert names(r) == ["Xo'jayev Bobur"]
    r = await client.get(f"{API}/people", params={"q": "xojayev"}, headers=me["headers"])
    assert names(r) == []                                                           # the apostrophe is a letter
    r = await client.get(f"{API}/people", params={"q": "xoʻjayev"}, headers=me["headers"])
    assert names(r) == ["Xo'jayev Bobur"]
    r = await client.get(f"{API}/people", params={"q": "power bi"}, headers=me["headers"])
    assert names(r) == ["Xo'jayev Bobur"]
    r = await client.get(f"{API}/people", params={"q": "TATU"}, headers=me["headers"])
    assert names(r) == ["Sardor Toshmatov"]
    r = await client.get(f"{API}/people", params={"q": "50%_"}, headers=me["headers"])
    assert r.status_code == 200 and names(r) == []
    r = await client.get(f"{API}/people", params={"university": "mine"}, headers=me["headers"])
    assert "Sardor Toshmatov" not in names(r) and "Ali Karimov" not in names(r)
    r = await client.get(f"{API}/people", params={"course": 3}, headers=me["headers"])
    assert names(r) == ["Алимова Муслима"]
    r = await client.get(f"{API}/people", params={"field": "marketing"}, headers=me["headers"])
    assert names(r) == ["Xo'jayev Bobur"]
    everyone = names(await client.get(f"{API}/people", headers=me["headers"]))
    assert "Yashirin Talaba" not in everyone and len(everyone) == 3
    assert (await client.get(f"{API}/people/{unfinished['id']}", headers=me["headers"])).status_code == 404
    # «Siz uchun»: the same university and faculty come before another university
    assert everyone.index("Sardor Toshmatov") == len(everyone) - 1
    sug = names(await client.get(f"{API}/people/suggestions", headers=me["headers"]))
    assert set(sug) == set(everyone)


async def test_block_hides_and_closes(client, make_user):
    ali, vali = await student(client, make_user, "Ali Karimov"), await student(client, make_user, "Vali Saidov")
    await follow(client, ali, vali)
    await follow(client, vali, ali)
    r = await client.post(f"{API}/people/{vali['id']}/block", headers=ali["headers"])
    assert r.json() == {"blocked": True}
    # follows are gone both ways, the blocked person cannot find, open or follow me
    assert (await client.get(f"{API}/people/{vali['id']}", headers=ali["headers"])).json()["followers_n"] == 0
    assert (await client.get(f"{API}/people/{ali['id']}", headers=vali["headers"])).status_code == 404
    assert (await follow(client, vali, ali)).status_code == 404
    assert "Ali Karimov" not in [p["full_name"] for p in (await client.get(f"{API}/people", headers=vali["headers"])).json()]
    assert (await client.post(f"{API}/me/dms", json={"user_id": ali["id"]}, headers=vali["headers"])).status_code == 404
    page = (await client.get(f"{API}/people/{vali['id']}", headers=ali["headers"])).json()
    assert page["blocked"] is True and page["can_message"] is False
    assert [p["full_name"] for p in (await client.get(f"{API}/me/blocks", headers=ali["headers"])).json()] == ["Vali Saidov"]
    await client.delete(f"{API}/people/{vali['id']}/block", headers=ali["headers"])
    assert (await client.get(f"{API}/people/{ali['id']}", headers=vali["headers"])).status_code == 200


async def test_messages_request_accept_and_limit(client, make_user):
    ali, vali = await student(client, make_user, "Ali Karimov"), await student(client, make_user, "Vali Saidov")
    view = (await client.post(f"{API}/me/dms", json={"user_id": vali["id"]}, headers=ali["headers"])).json()
    tid = view["thread"]["id"]
    assert view["can_write"] is True and view["messages"] == []
    # an empty thread shows nowhere
    assert (await client.get(f"{API}/me/dms", headers=ali["headers"])).json() == []
    for i in range(3):
        r = await client.post(f"{API}/me/dms/{tid}/messages", json={"text": f"Salom {i}"}, headers=ali["headers"])
        assert r.status_code == 201, r.text
    r = await client.post(f"{API}/me/dms/{tid}/messages", json={"text": "To'rtinchi"}, headers=ali["headers"])
    assert r.status_code == 403 and "3 tagacha" in r.json()["detail"]
    mine = (await client.get(f"{API}/me/dms", headers=ali["headers"])).json()
    assert mine[0]["pending"] is True and mine[0]["is_request"] is False
    # Vali does not follow Ali: it is a request in Vali's inbox, with one collapsed notice
    assert (await client.get(f"{API}/me/dms", headers=vali["headers"])).json() == []
    req = (await client.get(f"{API}/me/dms", params={"box": "requests"}, headers=vali["headers"])).json()
    assert len(req) == 1 and req[0]["is_request"] is True and req[0]["unread"] == 3
    assert (await client.get(f"{API}/me/dms/unread", headers=vali["headers"])).json() == {"unread": 0, "requests": 1}
    n = [x for x in await notices(client, vali) if x["kind"] == "dm_request"]
    assert len(n) == 1 and n[0]["link"] == f"/talaba/xabarlar?dm={tid}"
    # answering accepts it: both write freely, it moves to the main box
    r = await client.post(f"{API}/me/dms/{tid}/messages", json={"text": "Va alaykum"}, headers=vali["headers"])
    assert r.status_code == 201
    assert (await client.get(f"{API}/me/dms", params={"box": "requests"}, headers=vali["headers"])).json() == []
    assert (await client.post(f"{API}/me/dms/{tid}/messages", json={"text": "Rahmat"}, headers=ali["headers"])).status_code == 201
    view = (await client.get(f"{API}/me/dms/{tid}", headers=vali["headers"])).json()
    assert [m["text"] for m in view["messages"]] == ["Salom 0", "Salom 1", "Salom 2", "Va alaykum", "Rahmat"]
    assert [m["mine"] for m in view["messages"]] == [False, False, False, True, False]
    assert (await client.get(f"{API}/me/dms/unread", headers=vali["headers"])).json() == {"unread": 0, "requests": 0}
    # a third person cannot read it
    gani = await student(client, make_user, "Gani Rustamov")
    assert (await client.get(f"{API}/me/dms/{tid}", headers=gani["headers"])).status_code == 404


async def test_messages_follow_skips_request_and_decline(client, make_user):
    ali, vali, gani = (await student(client, make_user, "Ali Karimov"), await student(client, make_user, "Vali Saidov"),
                       await student(client, make_user, "Gani Rustamov"))
    await follow(client, vali, ali)                       # Vali follows Ali: Ali's message is no request
    tid = (await client.post(f"{API}/me/dms", json={"user_id": vali["id"]}, headers=ali["headers"])).json()["thread"]["id"]
    await client.post(f"{API}/me/dms/{tid}/messages", json={"text": "Salom"}, headers=ali["headers"])
    main = (await client.get(f"{API}/me/dms", headers=vali["headers"])).json()
    assert len(main) == 1 and main[0]["unread"] == 1 and main[0]["is_request"] is False
    assert [x["kind"] for x in await notices(client, vali) if x["kind"].startswith("dm_")] == ["dm_message"]
    # Gani's request is declined: it leaves the inbox and Gani cannot write more
    tid2 = (await client.post(f"{API}/me/dms", json={"user_id": vali["id"]}, headers=gani["headers"])).json()["thread"]["id"]
    await client.post(f"{API}/me/dms/{tid2}/messages", json={"text": "Tanishaylik"}, headers=gani["headers"])
    assert (await client.post(f"{API}/me/dms/{tid2}/accept", headers=gani["headers"])).status_code == 409
    assert (await client.post(f"{API}/me/dms/{tid2}/decline", headers=vali["headers"])).json() == {"ok": True}
    assert (await client.get(f"{API}/me/dms", params={"box": "requests"}, headers=vali["headers"])).json() == []
    r = await client.post(f"{API}/me/dms/{tid2}/messages", json={"text": "Yana"}, headers=gani["headers"])
    assert r.status_code == 403 and "qabul qilmayapti" in r.json()["detail"]
    # opened again from an old link it is a plain thread for Vali (no request banner), and answering reopens it
    again = (await client.get(f"{API}/me/dms/{tid2}", headers=vali["headers"])).json()
    assert again["thread"]["is_request"] is False and again["can_write"] is True
    assert (await client.post(f"{API}/me/dms/{tid2}/messages", json={"text": "Mayli"}, headers=vali["headers"])).status_code == 201
    assert (await client.post(f"{API}/me/dms/{tid2}/messages", json={"text": "Rahmat"}, headers=gani["headers"])).status_code == 201
    # a blocked person's thread disappears from the blocker's list and closes for both
    await client.post(f"{API}/people/{ali['id']}/block", headers=vali["headers"])
    assert (await client.post(f"{API}/me/dms/{tid}/accept", headers=vali["headers"])).status_code == 403
    assert [x["other"]["full_name"] for x in (await client.get(f"{API}/me/dms", headers=vali["headers"])).json()] == ["Gani Rustamov"]
    assert (await client.post(f"{API}/me/dms/{tid}/messages", json={"text": "?"}, headers=ali["headers"])).status_code == 403


async def test_followers_hear_of_new_posts_and_feed_scope(client, make_user):
    ali = await student(client, make_user, "Ali Karimov")
    vali = await student(client, make_user, "Vali Saidov")                           # TDIU, like Ali
    sardor = await student(client, make_user, "Sardor Toshmatov", university="TATU")
    gani = await student(client, make_user, "Gani Rustamov")                         # follows nobody
    async with SessionLocal() as s:                                                  # «only my university» needs verification
        await s.execute(update(User).where(User.id.in_([ali["id"], vali["id"]])).values(verification="verified"))
        await s.commit()
    await follow(client, vali, ali)
    await follow(client, sardor, ali)
    r = await client.post(f"{API}/posts", json={"kind": "achievement", "text": "Birinchi amaliyotimni boshladim!"},
                          headers=ali["headers"])
    assert r.status_code == 201, r.text
    post_id = r.json()["id"]
    for who in (vali, sardor):
        n = [x for x in await notices(client, who) if x["kind"] == "follow_post"]
        assert len(n) == 1 and n[0]["link"] == f"/talaba/hamjamiyat?post={post_id}"
    assert not [x for x in await notices(client, gani) if x["kind"] == "follow_post"]
    # a university-only post reaches only followers that university verified
    await client.post(f"{API}/posts", json={"kind": "event", "text": "TDIU ichki uchrashuv", "visibility": "university"},
                      headers=ali["headers"])
    v = [x for x in await notices(client, vali) if x["kind"] == "follow_post"]
    s = [x for x in await notices(client, sardor) if x["kind"] == "follow_post"]
    assert len(v) == 1 and "2 ta yangi post" in v[0]["text"]
    assert len(s) == 1 and "ta yangi post" not in s[0]["text"]
    feed = (await client.get(f"{API}/feed", params={"scope": "following"}, headers=sardor["headers"])).json()["items"]
    assert [p["id"] for p in feed] == [post_id]
    assert (await client.get(f"{API}/feed", params={"scope": "following"}, headers=gani["headers"])).json()["items"] == []


async def test_new_conversation_limit_counts_first_messages(client, make_user, monkeypatch):
    from app.api import dm as dm_api
    monkeypatch.setattr(dm_api, "NEW_A_DAY", 1)
    ali, vali, gani = (await student(client, make_user, "Ali Karimov"), await student(client, make_user, "Vali Saidov"),
                       await student(client, make_user, "Gani Rustamov"))
    t1 = (await client.post(f"{API}/me/dms", json={"user_id": vali["id"]}, headers=ali["headers"])).json()["thread"]["id"]
    t2 = (await client.post(f"{API}/me/dms", json={"user_id": gani["id"]}, headers=ali["headers"])).json()["thread"]["id"]
    assert (await client.post(f"{API}/me/dms/{t1}/messages", json={"text": "Salom"}, headers=ali["headers"])).status_code == 201
    assert (await client.post(f"{API}/me/dms/{t1}/messages", json={"text": "Yana"}, headers=ali["headers"])).status_code == 201
    r = await client.post(f"{API}/me/dms/{t2}/messages", json={"text": "Salom"}, headers=ali["headers"])
    assert r.status_code == 429 and "yangi suhbat" in r.json()["detail"]


async def test_only_students_use_the_community(client, make_user):
    hr = await approved_employer(client, make_user)
    ali = await student(client, make_user, "Ali Karimov")
    assert (await client.get(f"{API}/people", headers=hr["headers"])).status_code == 403
    assert (await client.post(f"{API}/people/{ali['id']}/follow", headers=hr["headers"])).status_code == 403
    assert (await client.post(f"{API}/me/dms", json={"user_id": ali["id"]}, headers=hr["headers"])).status_code == 403
    assert (await client.get(f"{API}/me/dms/unread", headers=hr["headers"])).json() == {"unread": 0, "requests": 0}
    # a student cannot open a thread with a company account either
    assert (await client.post(f"{API}/me/dms", json={"user_id": hr["id"]}, headers=ali["headers"])).status_code == 404
    unfinished = await make_user("Yangi Talaba")
    assert (await client.get(f"{API}/people", headers=unfinished["headers"])).status_code == 403
