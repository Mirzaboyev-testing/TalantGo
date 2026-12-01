"""Messages between students inside the platform (docs/16-hamjamiyat.md), whatever their Telegram settings.

Anyone in the community may write to another member. When the other person does not follow the one who started,
the thread waits in their «So'rovlar»: they accept it, answer it (which accepts it) or decline it. Until then the
starter can send at most PENDING_MAX messages, and a declined thread takes no more. A block (either way) closes the
thread and hides it from the person who blocked. The company ↔ student chat stays in api/chat.py.
"""
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from ..core import ratelimit
from ..models import DmMessage, DmThread, Follow, User, UserBlock
from ..services import inbox
from ..services import social as sc
from .deps import CurrentUser, Session

router = APIRouter(tags=["dm"])
PAGE = 200
PENDING_MAX = 3               # messages the starter may send before the other person accepts
NEW_A_DAY = 20                # new threads one person may open in a day


def _side(t: DmThread, user_id: int) -> str:
    return "a" if t.user_a_id == user_id else "b"


def _other_id(t: DmThread, user_id: int) -> int:
    return t.user_b_id if t.user_a_id == user_id else t.user_a_id


def _unread(t: DmThread, user_id: int) -> int:
    return t.a_unread if _side(t, user_id) == "a" else t.b_unread


class Ctx:
    """What a list or a thread needs to know about the viewer: whom they follow, whom they blocked or were blocked by."""

    def __init__(self, me: User, following: set[int], followers: set[int], blocked_by_me: set[int], blocked_me: set[int]) -> None:
        self.me, self.following, self.followers = me, following, followers
        self.blocked_by_me, self.blocked_me = blocked_by_me, blocked_me

    def is_request(self, t: DmThread) -> bool:
        """A request in MY inbox: someone else started it, I have not accepted, answered or declined it, and I do not
        follow them. (A declined one opened again from an old link shows as a plain thread: answering reopens it.)"""
        return (t.started_by_id != self.me.id and not t.accepted and not t.declined
                and t.started_by_id not in self.following)

    def declined_by_me(self, t: DmThread) -> bool:
        return (t.started_by_id != self.me.id and t.declined and not t.accepted
                and t.started_by_id not in self.following)

    def pending(self, t: DmThread) -> bool:
        """I started it and the other person has not accepted yet (following me counts as accepted)."""
        return (t.started_by_id == self.me.id and not t.accepted and not t.declined
                and _other_id(t, self.me.id) not in self.followers)


async def _ctx(session, me: User) -> Ctx:
    following = set((await session.execute(select(Follow.followee_id).where(Follow.follower_id == me.id))).scalars())
    followers = set((await session.execute(select(Follow.follower_id).where(Follow.followee_id == me.id))).scalars())
    by_me = set((await session.execute(select(UserBlock.blocked_id).where(UserBlock.blocker_id == me.id))).scalars())
    me_blocked = set((await session.execute(select(UserBlock.blocker_id).where(UserBlock.blocked_id == me.id))).scalars())
    return Ctx(me, following, followers, by_me, me_blocked)


async def _accepted_by_follow(session, t: DmThread) -> bool:
    """The other person follows the starter: no request needed."""
    other = t.user_b_id if t.started_by_id == t.user_a_id else t.user_a_id
    return bool(t.started_by_id) and await sc.follows(session, other, t.started_by_id)


async def _why_not(session, ctx: Ctx, t: DmThread, other: User | None) -> str | None:
    """Why I cannot write in this thread now, or None."""
    oid = _other_id(t, ctx.me.id)
    if oid in ctx.blocked_by_me:
        return "Siz bu talabani bloklagansiz"
    if oid in ctx.blocked_me or not sc.is_member(other):
        return "Bu talabaga hozircha yozib bo'lmaydi"
    if t.started_by_id == ctx.me.id and not t.accepted and not await _accepted_by_follow(session, t):
        if t.declined:
            return "Bu talaba hozircha xabar qabul qilmayapti"
        mine = await session.scalar(select(func.count()).select_from(DmMessage).where(
            DmMessage.thread_id == t.id, DmMessage.sender_id == ctx.me.id)) or 0
        if mine >= PENDING_MAX:
            return f"So'rov qabul qilinmaguncha {PENDING_MAX} tagacha xabar yuborish mumkin: javobni kuting"
    return None


def _thread_out(ctx: Ctx, t: DmThread, other: User | None, last: DmMessage | None) -> dict:
    return {"id": t.id, "other": sc.mini(other), "unread": _unread(t, ctx.me.id),
            "is_request": ctx.is_request(t), "pending": ctx.pending(t),
            "last_message_at": t.last_message_at,
            "last": {"text": last.text[:140], "mine": last.sender_id == ctx.me.id, "at": last.created_at} if last else None}


def _visible_where(me_id: int):
    return or_(DmThread.user_a_id == me_id, DmThread.user_b_id == me_id)


async def _list(session, me: User, box: str) -> list[dict]:
    ctx = await _ctx(session, me)
    rows = (await session.execute(select(DmThread).where(_visible_where(me.id), DmThread.last_message_at.isnot(None))
                                  .order_by(DmThread.last_message_at.desc(), DmThread.id.desc()).limit(300))).scalars().all()
    keep = []
    for t in rows:
        oid = _other_id(t, me.id)
        if oid in ctx.blocked_by_me:
            continue                                              # hidden from the person who blocked
        if ctx.declined_by_me(t):
            continue                                              # I declined it
        request = ctx.is_request(t)
        if (box == "requests") != request:
            continue
        keep.append(t)
    if not keep:
        return []
    users = {u.id: u for u in (await session.execute(select(User).where(
        User.id.in_({_other_id(t, me.id) for t in keep})))).scalars()}
    last_ids = select(func.max(DmMessage.id)).where(DmMessage.thread_id.in_([t.id for t in keep])).group_by(DmMessage.thread_id)
    lasts = {m.thread_id: m for m in (await session.execute(select(DmMessage).where(DmMessage.id.in_(last_ids)))).scalars()}
    return [_thread_out(ctx, t, users.get(_other_id(t, me.id)), lasts.get(t.id)) for t in keep]


async def _view(session, me: User, t: DmThread, mark_read: bool = True) -> dict:
    ctx = await _ctx(session, me)
    msgs = (await session.execute(select(DmMessage).where(DmMessage.thread_id == t.id)
                                  .order_by(DmMessage.id.desc()).limit(PAGE))).scalars().all()
    side = _side(t, me.id)
    if mark_read and _unread(t, me.id):
        await session.execute(update(DmThread).where(DmThread.id == t.id).values(**{f"{side}_unread": 0}))
        await session.commit()
        await session.refresh(t)
    other = await session.get(User, _other_id(t, me.id))
    why = await _why_not(session, ctx, t, other)
    return {"thread": _thread_out(ctx, t, other, msgs[0] if msgs else None),
            "messages": [{"id": m.id, "mine": m.sender_id == me.id, "text": m.text, "at": m.created_at} for m in reversed(msgs)],
            "can_write": why is None, "why_not": why}


async def _mine(session, me: User, thread_id: int) -> DmThread:
    t = await session.get(DmThread, thread_id)
    if t is None or me.id not in (t.user_a_id, t.user_b_id):
        raise HTTPException(404, "Suhbat topilmadi")
    return t


# --------------------------------------------------------------------------- routes

@router.get("/me/dms")
async def my_dms(user: CurrentUser, session: Session, box: Literal["main", "requests"] = "main") -> list[dict]:
    return await _list(session, sc.require_member(user), box)


@router.get("/me/dms/unread")
async def dm_unread(user: CurrentUser, session: Session) -> dict:
    """Unread messages in accepted threads, and the number of requests that wait with something unread."""
    if user.account_type != "student" or user.consent_at is None:
        return {"unread": 0, "requests": 0}
    main = await _list(session, user, "main")
    requests = await _list(session, user, "requests")
    return {"unread": sum(t["unread"] for t in main), "requests": sum(1 for t in requests if t["unread"])}


class StartIn(BaseModel):
    user_id: int


@router.post("/me/dms", status_code=201)
async def open_dm(body: StartIn, user: CurrentUser, session: Session) -> dict:
    """Opens the thread with a member (or returns the one there is). Nothing is sent until the first message."""
    me = sc.require_member(user)
    other = await sc.get_member(session, me, body.user_id)
    a, b = sorted((me.id, other.id))
    find = select(DmThread).where(DmThread.user_a_id == a, DmThread.user_b_id == b)
    t = (await session.execute(find)).scalar_one_or_none()
    if t is None:
        if await sc.blocked_between(session, me.id, other.id):
            raise HTTPException(409, "Siz bu talabani bloklagansiz: avval blokdan chiqaring")
        # opening only shows the message box; the daily limit counts first messages (dm_send)
        ratelimit.limit(f"dm-open:{me.id}", 200, 24 * 3600, "Bugun juda ko'p suhbat ochdingiz: ertaga davom eting")
        accepted = await sc.follows(session, other.id, me.id)
        # two clicks at once must not fail on the unique pair: insert if missing, then read
        await session.execute(pg_insert(DmThread).values(user_a_id=a, user_b_id=b, started_by_id=me.id, accepted=accepted)
                              .on_conflict_do_nothing(index_elements=["user_a_id", "user_b_id"]))
        await session.commit()
        t = (await session.execute(find)).scalar_one()
    return await _view(session, me, t)


@router.get("/me/dms/{thread_id}")
async def dm_thread(thread_id: int, user: CurrentUser, session: Session) -> dict:
    me = sc.require_member(user)
    return await _view(session, me, await _mine(session, me, thread_id))


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@router.post("/me/dms/{thread_id}/messages", status_code=201)
async def dm_send(thread_id: int, body: MessageIn, user: CurrentUser, session: Session) -> dict:
    me = sc.require_member(user)
    t = await _mine(session, me, thread_id)
    text = body.text.strip()
    if not text:
        raise HTTPException(422, "Xabar bo'sh")
    ratelimit.limit(f"chat:{me.id}", 30, 60, "Juda tez yozyapsiz: bir daqiqadan keyin davom eting")
    ctx = await _ctx(session, me)
    other = await session.get(User, _other_id(t, me.id))
    if (why := await _why_not(session, ctx, t, other)) is not None:
        raise HTTPException(403, why)
    if t.last_message_at is None and t.started_by_id == me.id:      # the first message of a new conversation
        ratelimit.limit(f"dm-new:{me.id}", NEW_A_DAY, 24 * 3600,
                        f"Bir kunda {NEW_A_DAY} tadan ortiq yangi suhbat boshlab bo'lmaydi: ertaga davom eting")
    was_request_for_other = t.started_by_id == me.id and not t.accepted and not await _accepted_by_follow(session, t)
    m = DmMessage(thread_id=t.id, sender_id=me.id, text=text)
    session.add(m)
    other_side = "b" if _side(t, me.id) == "a" else "a"
    values = {"last_message_at": datetime.now(UTC), f"{other_side}_unread": getattr(DmThread, f"{other_side}_unread") + 1}
    if t.started_by_id != me.id:
        values.update(accepted=True, declined=False)            # answering a request accepts it
    await session.execute(update(DmThread).where(DmThread.id == t.id).values(**values))
    await session.commit()
    await session.refresh(m)
    short = text if len(text) <= 120 else text[:117] + "…"
    kind = "dm_request" if was_request_for_other else "dm_message"
    lead = f"{me.full_name} sizga yozmoqchi" if kind == "dm_request" else me.full_name
    await inbox.push(session, [other.id], kind, f"{lead}: {short}", link=f"/talaba/xabarlar?dm={t.id}",
                     params={"name": me.full_name, "text": short}, group=f"dm:{t.id}", many=" · {count} ta yangi xabar")
    return {"id": m.id, "mine": True, "text": m.text, "at": m.created_at}


@router.post("/me/dms/{thread_id}/accept")
async def dm_accept(thread_id: int, user: CurrentUser, session: Session) -> dict:
    me = sc.require_member(user)
    t = await _mine(session, me, thread_id)
    if t.started_by_id == me.id:
        raise HTTPException(409, "O'zingiz boshlagan suhbatni qabul qilib bo'lmaydi")
    if await sc.blocked_between(session, me.id, _other_id(t, me.id)):
        raise HTTPException(403, "Bu talaba bilan yozishib bo'lmaydi: blok bor")
    t.accepted, t.declined = True, False
    await session.commit()
    return await _view(session, me, t)


@router.post("/me/dms/{thread_id}/decline")
async def dm_decline(thread_id: int, user: CurrentUser, session: Session) -> dict:
    """The request leaves my inbox and its starter cannot write any more (they are not told why)."""
    me = sc.require_member(user)
    t = await _mine(session, me, thread_id)
    if t.started_by_id == me.id:
        raise HTTPException(409, "O'zingiz boshlagan suhbatni rad etib bo'lmaydi")
    t.declined, t.accepted = True, False
    side = _side(t, me.id)
    setattr(t, f"{side}_unread", 0)
    await session.commit()
    return {"ok": True}
