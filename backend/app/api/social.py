"""People, follows and blocks in the student community (docs/16-hamjamiyat.md). Rules: services/social.py."""
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import delete, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from ..core import ratelimit
from ..models import Follow, User, UserBlock
from ..services import inbox
from ..services import social as sc
from ..services.cv import build_cv, public_view
from .deps import CurrentUser, Session

router = APIRouter(tags=["social"])


@router.get("/people")
async def people(user: CurrentUser, session: Session, q: str = Query(default="", max_length=80),
                 university: Literal["mine", "all"] = "all", course: int | None = Query(default=None, ge=1, le=8),
                 field: str = Query(default="", max_length=40),
                 offset: int = Query(default=0, ge=0, le=2000), limit: int = Query(default=sc.PAGE, ge=1, le=50)) -> list[dict]:
    """Search (every word in the name, headline, faculty, skills, goals or university; Latin or Cyrillic) or, without
    a query, everyone in «Siz uchun» order."""
    me = sc.require_member(user)
    query = select(User).where(sc.members(), User.id != me.id, sc.not_blocked_with(me.id))
    if (found := sc.matches(q)) is not None:
        query = query.where(found)
    if university == "mine":
        if not me.university_id:
            return []
        query = query.where(User.university_id == me.university_id)
    if course:
        query = query.where(User.course == course)
    if field:
        query = query.where(User.job_fields.contains([field]))
    rows = (await session.execute(query.order_by(*sc.for_you(me)).offset(offset).limit(limit))).scalars().all()
    return await sc.cards(session, list(rows), me.id)


@router.get("/people/suggestions")
async def suggestions(user: CurrentUser, session: Session, limit: int = Query(default=8, ge=1, le=20)) -> list[dict]:
    """People to follow: not followed yet, «Siz uchun» order."""
    me = sc.require_member(user)
    followed = select(Follow.followee_id).where(Follow.follower_id == me.id)
    rows = (await session.execute(select(User).where(sc.members(), User.id != me.id, sc.not_blocked_with(me.id),
                                                     User.id.not_in(followed))
                                  .order_by(*sc.for_you(me)).limit(limit))).scalars().all()
    return await sc.cards(session, list(rows), me.id)


@router.get("/people/{user_id}")
async def person(user_id: int, user: CurrentUser, session: Session) -> dict:
    """A member's page: card, counts, contacts the person opened, the public part of their CV."""
    me = sc.require_member(user)
    if user_id == me.id:
        u = me
    else:
        u = await sc.get_member(session, me, user_id)
    followers_n, following_n = await sc.counts(session, u.id)
    base = (await sc.cards(session, [u], me.id))[0]
    cv = public_view(await build_cv(session, u, contacts=False))
    blocked = None if u.id == me.id else await sc.blocked_between(session, me.id, u.id)
    return {
        **base, "followers_n": followers_n, "following_n": following_n, "is_me": u.id == me.id,
        "blocked": blocked == "me", "can_message": u.id != me.id and blocked is None,
        "phone": u.phone if u.show_phone and u.phone else None,
        "telegram": u.username if u.show_telegram and u.username else None,
        "cover_url": cv.get("cover_url"), "bio": u.bio, "skills": list(u.skills or []), "languages": list(u.languages or []),
        "goals": list(u.goals or []), "university_name": cv.get("university") or "", "faculty": u.faculty,
        "course": u.course, "graduation_year": u.graduation_year, "github_url": u.github_url,
        "linkedin_url": u.linkedin_url, "experience": cv.get("experience", []), "projects": cv.get("projects", []),
        "certificates": cv.get("certificates", []), "stats": cv.get("stats", {}),
    }


async def _follow_out(session: Session, me_id: int, target_id: int) -> dict:
    followers_n, _ = await sc.counts(session, target_id)
    return {"following": await sc.follows(session, me_id, target_id), "followers_n": followers_n}


@router.post("/people/{user_id}/follow")
async def follow(user_id: int, user: CurrentUser, session: Session) -> dict:
    me = sc.require_member(user)
    target = await sc.get_member(session, me, user_id)
    if await sc.blocked_between(session, me.id, target.id):
        raise HTTPException(409, "Bu talabani bloklagansiz: avval blokdan chiqaring")
    ratelimit.limit(f"follow:{me.id}", 200, 24 * 3600, "Bir kunda 200 tadan ortiq odamni kuzatib bo'lmaydi")
    added = (await session.execute(pg_insert(Follow).values(follower_id=me.id, followee_id=target.id)
                                   .on_conflict_do_nothing(index_elements=["follower_id", "followee_id"])
                                   .returning(Follow.id))).scalar_one_or_none()
    await session.commit()
    if added:
        await inbox.push(session, [target.id], "follow_new", f"{me.full_name} sizni kuzata boshladi",
                         link=f"/talaba/hamjamiyat/odam/{me.id}", params={"name": me.full_name},
                         group=f"follow:{target.id}", many=" · {count} ta yangi kuzatuvchi")
    return await _follow_out(session, me.id, target.id)


@router.delete("/people/{user_id}/follow")
async def unfollow(user_id: int, user: CurrentUser, session: Session) -> dict:
    me = sc.require_member(user)
    await session.execute(delete(Follow).where(Follow.follower_id == me.id, Follow.followee_id == user_id))
    await session.commit()
    return await _follow_out(session, me.id, user_id)


async def _follow_list(session: Session, me: User, user_id: int, column, other, offset: int) -> list[dict]:
    if user_id != me.id:
        await sc.get_member(session, me, user_id)
    rows = (await session.execute(
        select(User).join(Follow, other == User.id).where(column == user_id, sc.members(), sc.not_blocked_with(me.id))
        .order_by(Follow.id.desc()).offset(offset).limit(sc.PAGE * 2))).scalars().all()
    return await sc.cards(session, list(rows), me.id)


@router.get("/people/{user_id}/followers")
async def followers(user_id: int, user: CurrentUser, session: Session, offset: int = Query(default=0, ge=0)) -> list[dict]:
    me = sc.require_member(user)
    return await _follow_list(session, me, user_id, Follow.followee_id, Follow.follower_id, offset)


@router.get("/people/{user_id}/following")
async def following(user_id: int, user: CurrentUser, session: Session, offset: int = Query(default=0, ge=0)) -> list[dict]:
    me = sc.require_member(user)
    return await _follow_list(session, me, user_id, Follow.follower_id, Follow.followee_id, offset)


@router.post("/people/{user_id}/block")
async def block(user_id: int, user: CurrentUser, session: Session) -> dict:
    """No follows either way, no messages either way; the person is hidden from search and their thread from my list."""
    me = sc.require_member(user)
    target = await sc.get_member(session, me, user_id)
    await session.execute(pg_insert(UserBlock).values(blocker_id=me.id, blocked_id=target.id)
                          .on_conflict_do_nothing(index_elements=["blocker_id", "blocked_id"]))
    await session.execute(delete(Follow).where(or_(
        (Follow.follower_id == me.id) & (Follow.followee_id == target.id),
        (Follow.follower_id == target.id) & (Follow.followee_id == me.id))))
    await session.commit()
    return {"blocked": True}


@router.delete("/people/{user_id}/block")
async def unblock(user_id: int, user: CurrentUser, session: Session) -> dict:
    me = sc.require_member(user)
    await session.execute(delete(UserBlock).where(UserBlock.blocker_id == me.id, UserBlock.blocked_id == user_id))
    await session.commit()
    return {"blocked": False}


@router.get("/me/blocks")
async def my_blocks(user: CurrentUser, session: Session) -> list[dict]:
    me = sc.require_member(user)
    rows = (await session.execute(select(User).join(UserBlock, UserBlock.blocked_id == User.id)
                                  .where(UserBlock.blocker_id == me.id).order_by(UserBlock.id.desc()))).scalars().all()
    return await sc.cards(session, list(rows), me.id)
