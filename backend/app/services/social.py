"""The student community (docs/16-hamjamiyat.md, 2026-12-01): who counts as a member, follows and blocks, finding
people (by name in Latin or Cyrillic, study, skills; «Siz uchun» order without a query) and how a person looks on a
card. The routes are in api/social.py (people, follows, blocks) and api/dm.py (messages between students).

Members are students who finished signing up (the consent shows their name and study to others) and are not blocked
by an admin. A block between two members (either way) hides them from each other's search, ends follows and closes
messages.
"""
import re

from fastapi import HTTPException
from sqlalchemy import and_, case, false, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Follow, Post, University, User, UserBlock
from . import inbox
from .feed import short, study_line

PAGE = 20


def is_member(u: User | None) -> bool:
    return u is not None and u.account_type == "student" and u.consent_at is not None and not u.is_blocked


def require_member(user: User) -> User:
    if user.account_type != "student":
        raise HTTPException(403, "Hamjamiyat talabalar uchun")
    if user.consent_at is None:
        raise HTTPException(403, "Avval ro'yxatdan o'tishni yakunlang")
    return user


def members():
    """WHERE part: the people a member can find and follow."""
    return and_(User.account_type == "student", User.consent_at.isnot(None), User.is_blocked.is_(False))


def not_blocked_with(me_id: int):
    """WHERE part: nobody I blocked and nobody who blocked me."""
    mine = select(UserBlock.blocked_id).where(UserBlock.blocker_id == me_id)
    theirs = select(UserBlock.blocker_id).where(UserBlock.blocked_id == me_id)
    return and_(User.id.not_in(mine), User.id.not_in(theirs))


async def blocked_between(session: AsyncSession, a: int, b: int) -> str | None:
    """"me" when a blocked b, "them" when b blocked a, None otherwise."""
    rows = (await session.execute(select(UserBlock.blocker_id).where(
        or_(and_(UserBlock.blocker_id == a, UserBlock.blocked_id == b),
            and_(UserBlock.blocker_id == b, UserBlock.blocked_id == a))))).scalars().all()
    if a in rows:
        return "me"
    return "them" if rows else None


async def get_member(session: AsyncSession, me: User, user_id: int) -> User:
    """Another member, or 404 (also when that person blocked me: a block looks like the account is not there)."""
    u = await session.get(User, user_id)
    if not is_member(u) or u.id == me.id or await blocked_between(session, me.id, u.id) == "them":
        raise HTTPException(404, "Talaba topilmadi")
    return u


async def follows(session: AsyncSession, follower_id: int, followee_id: int) -> bool:
    return bool(await session.scalar(select(Follow.id).where(Follow.follower_id == follower_id,
                                                              Follow.followee_id == followee_id)))


async def counts(session: AsyncSession, user_id: int) -> tuple[int, int]:
    """(followers, following), only members who are still active."""
    active = select(User.id).where(members())
    followers = await session.scalar(select(func.count()).select_from(Follow).where(
        Follow.followee_id == user_id, Follow.follower_id.in_(active))) or 0
    following = await session.scalar(select(func.count()).select_from(Follow).where(
        Follow.follower_id == user_id, Follow.followee_id.in_(active))) or 0
    return followers, following


# --------------------------------------------------------------------------- search: Latin and Cyrillic spellings

_LAT2CYR = [("o'", "ў"), ("g'", "ғ"), ("sh", "ш"), ("ch", "ч"), ("yo", "ё"), ("yu", "ю"), ("ya", "я"), ("ye", "е"), ("ts", "ц"),
            ("a", "а"), ("b", "б"), ("d", "д"), ("e", "е"), ("f", "ф"), ("g", "г"), ("h", "ҳ"), ("i", "и"), ("j", "ж"),
            ("k", "к"), ("l", "л"), ("m", "м"), ("n", "н"), ("o", "о"), ("p", "п"), ("q", "қ"), ("r", "р"), ("s", "с"),
            ("t", "т"), ("u", "у"), ("v", "в"), ("x", "х"), ("y", "й"), ("z", "з")]
_CYR2LAT = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z", "и": "i",
            "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
            "ф": "f", "х": "x", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "'", "ы": "i", "ь": "", "э": "e",
            "ю": "yu", "я": "ya", "ў": "o'", "қ": "q", "ғ": "g'", "ҳ": "h"}
_APOSTROPHES = re.compile(r"[ʻʼ’‘`´]")


def _to_cyr(word: str) -> str:
    out, i = [], 0
    while i < len(word):
        for lat, cyr in _LAT2CYR:
            if word.startswith(lat, i):
                out.append(cyr)
                i += len(lat)
                break
        else:
            out.append(word[i])
            i += 1
    return "".join(out)


def _to_lat(word: str) -> str:
    """е is "ye" at the start of a word and after a vowel (Хўжаев → xo'jayev, Ергаш → yergash)."""
    out = []
    for i, ch in enumerate(word):
        if ch == "е" and (i == 0 or word[i - 1] in "аеёиоуўэюяъь"):
            out.append("ye")
        else:
            out.append(_CYR2LAT.get(ch, ch))
    return "".join(out)


def spellings(word: str) -> set[str]:
    """The word as typed, in the other script, and with Russian х for Uzbek ҳ (Хужамуродов)."""
    word = _APOSTROPHES.sub("'", word.lower())
    found = {word}
    if re.search(r"[a-z]", word):
        cyr = _to_cyr(word)
        found |= {cyr, cyr.replace("ҳ", "х"), cyr.replace("ў", "у").replace("ғ", "г").replace("қ", "к")}
    if re.search(r"[а-яёўқғҳ]", word):
        found.add(_to_lat(word))
    return {w for w in found if w}


def _like(word: str) -> str:
    """ILIKE pattern: the user's % and _ are literal; an apostrophe matches any apostrophe-like letter."""
    escaped = word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return "%" + escaped.replace("'", "_") + "%"


def matches(q: str):
    """WHERE part: every word of the query appears in the name, headline, faculty, skills, goals or university."""
    words = [w for w in re.split(r"\s+", q.strip())[:5] if w]
    if not words:
        return None
    parts = []
    for word in words:
        options = []
        for spelling in spellings(word):
            p = _like(spelling)
            unis = select(University.id).where(or_(University.short_name.ilike(p), University.name.ilike(p)))
            options += [User.full_name.ilike(p), User.headline.ilike(p), User.faculty.ilike(p),
                        func.array_to_string(User.skills, " ").ilike(p), func.array_to_string(User.goals, " ").ilike(p),
                        User.university_id.in_(unis)]
        parts.append(or_(*options))
    return and_(*parts)


def for_you(me: User):
    """«Siz uchun» order: same university and faculty, same university, shared job fields, followed by people I follow,
    then points."""
    same_uni = User.university_id == me.university_id if me.university_id else false()
    same_faculty = and_(same_uni, func.lower(User.faculty) == (me.faculty or "").lower()) if me.faculty else false()
    fields = User.job_fields.overlap(list(me.job_fields)) if me.job_fields else false()
    mine = select(Follow.followee_id).where(Follow.follower_id == me.id)
    friends_of_friends = User.id.in_(select(Follow.followee_id).where(Follow.follower_id.in_(mine)))
    score = (case((same_faculty, 4), else_=0) + case((same_uni, 3), else_=0) + case((fields, 2), else_=0)
             + case((friends_of_friends, 2), else_=0))
    return [score.desc(), User.points.desc(), User.id]


# --------------------------------------------------------------------------- how a person looks

async def cards(session: AsyncSession, users: list[User], me_id: int) -> list[dict]:
    """Person cards in a fixed number of queries whatever the page size."""
    if not users:
        return []
    ids = [u.id for u in users]
    active = select(User.id).where(members())
    followers = dict((await session.execute(select(Follow.followee_id, func.count()).where(
        Follow.followee_id.in_(ids), Follow.follower_id.in_(active)).group_by(Follow.followee_id))).all())
    i_follow = set((await session.execute(select(Follow.followee_id).where(
        Follow.follower_id == me_id, Follow.followee_id.in_(ids)))).scalars())
    follow_me = set((await session.execute(select(Follow.follower_id).where(
        Follow.followee_id == me_id, Follow.follower_id.in_(ids)))).scalars())
    return [card(u, followers.get(u.id, 0), u.id in i_follow, u.id in follow_me) for u in users]


def card(u: User, followers_n: int, following: bool, follows_me: bool) -> dict:
    return {"id": u.id, "full_name": u.full_name, "photo_url": u.photo_url, "headline": u.headline,
            "study": study_line(u), "university_id": u.university_id,
            "university": u.university_ref.short_name if u.university_ref else "",
            "verified": u.verification == "verified", "job_fields": list(u.job_fields or []), "points": u.points,
            "followers_n": followers_n, "following": following, "follows_me": follows_me}


def mini(u: User | None) -> dict:
    """The other person in a message thread."""
    if u is None:
        return {"id": None, "full_name": "", "photo_url": None, "study": "", "verified": False}
    return {"id": u.id, "full_name": u.full_name, "photo_url": u.photo_url, "study": study_line(u),
            "verified": u.verification == "verified"}


# --------------------------------------------------------------------------- notices

async def notify_followers(session: AsyncSession, post: Post, author: User) -> None:
    """A student's new post reaches their followers' bell (not Telegram: that would be noise). Posts of one author
    collapse into one unread row. «Faqat universitetim» posts reach only followers that university verified."""
    if post.author_kind != "student" or post.status != "visible":
        return
    query = select(User.id).join(Follow, Follow.follower_id == User.id).where(
        Follow.followee_id == author.id, members(), not_blocked_with(author.id))
    if post.visibility == "university":
        query = query.where(User.university_id == post.university_id, User.verification == "verified")
    ids = (await session.execute(query)).scalars().all()
    if not ids:
        return
    text = short(post.text, 100) if post.text else ""
    await inbox.push(session, ids, "follow_post",
                     f"{author.full_name} yangi post joyladi" + (f": {text}" if text else ""),
                     link=f"/talaba/hamjamiyat?post={post.id}", params={"name": author.full_name, "text": text},
                     telegram=False, group=f"fpost:{author.id}", many=" · {count} ta yangi post")
