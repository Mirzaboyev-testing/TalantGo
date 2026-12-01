"""Management API for the admin website. Admin accounts (email + password) run the app; only owners
approve admins and change the bot token and review rules. Every change is written to the audit log."""
import csv
import io
import re
import secrets
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import aliased

from ..core.config import settings
from ..models import (APPLICATION_STATES, AdminAccount, AdminNotification, Complaint, CompanyTest, Announcement, Application, AuditLog, Challenge, ChallengeEntry, Company, Group,
                      GroupMember, GroupMessage, Job, PasswordRequest, Role, Status, Submission, Task, Track, University, User)
from ..schemas import (AdminSubmissionOut, AdminTaskOut, AdminTrackOut, AdminUserOut, AdminUserSearch, AnnouncementIn,
                       AnnouncementOut, AuditOut, BotStatusOut, BotTokenIn, CompanyOut, PointsAdjustIn,
                       ReviewDecisionIn, ReviewOut, TaskIn, TaskPatch, TrackIn, TrackPatch, UniversityIn,
                       UniversityOut, UniversityPatch, UserPatch)
from ..services import admin_access, ai_review, announcements, bots, files, settings_store, telegram_bot
from ..services import inbox as user_inbox
from ..services.applications import company_staff_ids
from ..services.admin_accounts import hash_password
from ..services.career import decide_verification
from ..services.catalog import clean_faculties
from ..services.rules import Rules, get_rules, save_rules
from .deps import AdminActor, OwnerActor, Session, audit
from ..seed import add_official_groups
from .jobs import job_out
from ..core.brand import BRAND

router = APIRouter(prefix="/admin", tags=["admin"])
VERIFIED = (Status.peer_verified, Status.mentor_verified)


def _verified_count():
    return (select(func.count()).where(Submission.user_id == User.id, Submission.status.in_(VERIFIED))
            .correlate(User).scalar_subquery())


# --------------------------------------------------------------------------- who am I, overview

@router.get("/stats")
async def stats(_: AdminActor, session: Session) -> dict:
    week_ago = datetime.now(UTC) - timedelta(days=7)
    inviter = aliased(User)
    by_status = dict((await session.execute(
        select(Submission.status, func.count()).group_by(Submission.status))).all())
    per_track = (await session.execute(
        select(Track.icon, Track.title, func.count(User.id))
        .outerjoin(User, User.track_id == Track.id).group_by(Track.id).order_by(Track.sort_order))).all()
    top = (await session.execute(select(User.full_name, User.group_name, User.points)
                                 .where(User.is_blocked.is_(False)).order_by(User.points.desc()).limit(5))).all()
    count = lambda *where: session.scalar(select(func.count()).select_from(User).where(*where))  # noqa: E731
    return {
        "users": await count(),
        "with_track": await count(User.track_id.isnot(None)),
        "seen_7d": await count(User.last_seen_at >= week_ago),
        "active_7d": await count(User.last_active_on >= (datetime.now(UTC) - timedelta(days=7)).date()),
        "mentors": await count(User.role == Role.mentor),
        "blocked": await count(User.is_blocked.is_(True)),
        "submissions": {s.value: by_status.get(s, 0) for s in Status},
        "per_track": [{"icon": i, "title": t, "students": n} for i, t, n in per_track],
        "top": [{"name": n, "group": g, "points": p} for n, g, p in top],
        "top_inviters": [{"name": n, "count": c} for n, c in (await session.execute(
            select(inviter.full_name, func.count(User.id)).join(inviter, User.referred_by_id == inviter.id)
            .group_by(inviter.id, inviter.full_name).order_by(func.count(User.id).desc()).limit(5))).all()],
    }


# --------------------------------------------------------------------------- users

def _user_out(u: User, verified: int) -> AdminUserOut:
    return AdminUserOut.model_validate(u).model_copy(update={
        "verified_tasks": verified, "has_telegram": u.telegram_id is not None,
        "university_name": u.university_ref.name if u.university_ref else None,
        "company_name": u.company.name if u.company else None,
        "staff_university_name": u.staff_university.name if u.staff_university else None})


async def _find_users(session: Session, body: AdminUserSearch) -> list[AdminUserOut]:
    """Name, @username, e-mail, group, faculty, position, university or company name, or part of a phone number
    (digits only, so "90 123-45-67" finds +998901234567)."""
    verified = _verified_count().label("verified")
    query = select(User, verified)
    text = body.q.strip()
    if text:
        like = f"%{text}%"
        unis = select(University.id).where(University.name.ilike(like) | University.short_name.ilike(like))
        match = (User.full_name.ilike(like) | User.username.ilike(like) | User.group_name.ilike(like)
                 | User.email.ilike(like) | User.faculty.ilike(like) | User.job_title.ilike(like)
                 | User.staff_position.ilike(like) | User.university_id.in_(unis) | User.staff_university_id.in_(unis)
                 | User.company_id.in_(select(Company.id).where(Company.name.ilike(like))))
        digits = re.sub(r"\D", "", text)
        if len(digits) >= 3:
            match = match | func.regexp_replace(User.phone, r"\D", "", "g").contains(digits)
        query = query.where(match)
    if body.role:
        query = query.where(User.role == body.role)
    if body.account_type:
        query = query.where(User.account_type == body.account_type)
    if body.track_id:
        query = query.where(User.track_id == body.track_id)
    if body.blocked is not None:
        query = query.where(User.is_blocked.is_(body.blocked))
    rows = (await session.execute(query.order_by(User.created_at.desc()).limit(500))).all()
    return [_user_out(u, n) for u, n in rows]


@router.get("/users", response_model=list[AdminUserOut])
async def users(_: AdminActor, session: Session,
                q: str | None = Query(default=None, max_length=80),
                role: Role | None = None, track_id: int | None = None,
                blocked: bool | None = None,
                account_type: Literal["student", "employer", "university"] | None = None) -> list[AdminUserOut]:
    return await _find_users(session, AdminUserSearch(q=q or "", role=role, track_id=track_id, blocked=blocked,
                                                      account_type=account_type))


@router.post("/users/search", response_model=list[AdminUserOut])
async def search_users(body: AdminUserSearch, _: AdminActor, session: Session) -> list[AdminUserOut]:
    """The same list with the search in the body: the admin site uses this one, so phone numbers stay out of URLs."""
    return await _find_users(session, body)


@router.get("/users/{user_id}")
async def user_detail(user_id: int, actor: AdminActor, session: Session) -> dict:
    """Everything stored about one person, for the admin's card: who they are, how to reach them, their study or
    work place and what they did on the site. Student consent is not needed here (the owner's decision 2026-12-01);
    the student number (HEMIS ID) shows only with the "students" permission, like the verification queue."""
    from ..services import staff as staff_service
    u = await session.get(User, user_id)
    if u is None:
        raise HTTPException(404, "Foydalanuvchi topilmadi")
    verified = await session.scalar(select(func.count()).where(Submission.user_id == u.id, Submission.status.in_(VERIFIED)))
    count = lambda model, *where: session.scalar(select(func.count()).select_from(model).where(*where))  # noqa: E731
    inviter = await session.get(User, u.referred_by_id) if u.referred_by_id else None
    uni = u.university_ref
    company = u.company
    out = {
        **_user_out(u, verified or 0).model_dump(mode="json"),
        "photo_url": u.photo_url, "headline": u.headline, "bio": u.bio,
        "track_title": u.track.title if u.track else None,
        "university_ref": {"id": uni.id, "name": uni.name, "short_name": uni.short_name, "city": uni.city} if uni else None,
        "graduation_year": u.graduation_year, "gpa": u.gpa, "gpa_scale": u.gpa_scale,
        "student_number": u.student_number if "students" in admin_access.effective(actor.account) else None,
        "skills": u.skills, "languages": u.languages, "job_types": u.job_types, "goals": u.goals,
        "github_url": u.github_url, "linkedin_url": u.linkedin_url,
        "show_phone": u.show_phone, "show_telegram": u.show_telegram, "visible_to_employers": u.visible_to_employers,
        "cv_public": u.cv_public, "cv_url": f"{settings.public_url.rstrip('/')}/cv/{u.cv_slug}" if u.cv_public else None,
        "verified_by": u.verified_by, "verified_at": u.verified_at, "verification_note": u.verification_note,
        "consent_at": u.consent_at, "language": u.language, "streak_count": u.streak_count,
        "last_active_on": u.last_active_on, "tg_blocked": u.tg_blocked_at is not None,
        "portfolio_n": u.portfolio_n,
        "referred_by": {"id": inviter.id, "full_name": inviter.full_name} if inviter else None,
        "invited": await count(User, User.referred_by_id == u.id),
        "submissions": await count(Submission, Submission.user_id == u.id),
        "applications": await count(Application, Application.user_id == u.id),
        "company": {"id": company.id, "name": company.name, "status": company.status, "stir": company.stir,
                    "industry": company.industry, "city": company.city, "website": company.website,
                    "telegram": company.telegram, "email": company.email} if company else None,
        "staff": await staff_service.row(session, u) if u.staff_status else None,
    }
    return out


@router.post("/users/{user_id}/reset-password")
async def reset_user_password(user_id: int, actor: OwnerActor, session: Session) -> dict:
    """For a website account whose owner forgot the password: a temporary one to hand over.
    Owner only: whoever holds the temporary password controls the account."""
    user = await session.get(User, user_id)
    if user is None or not user.email:
        raise HTTPException(404, "Bu foydalanuvchida email bilan kirish yo'q")
    return await _temporary_password(session, actor, user)


async def _temporary_password(session: Session, actor, user: User) -> dict:
    """A temporary password the person must replace on the first sign-in; every old session ends."""
    import asyncio
    temporary = secrets.token_urlsafe(9)
    user.password_hash = await asyncio.to_thread(hash_password, temporary)
    user.token_version = (user.token_version or 0) + 1
    user.must_change_password = True
    audit(session, actor, "user.password_reset", f"{user.full_name} (#{user.id})", user.email)
    await _close_requests(session, actor, PasswordRequest.user_id == user.id)
    await session.commit()
    await user_inbox.push(session, [user.id], "password_reset",
                          "Parolingiz Careerup admini tomonidan tiklandi. Admin bergan vaqtinchalik parol bilan kiring "
                          "va darhol yangi parol qo'ying.")
    return {"temporary_password": temporary, "email": user.email}


async def _close_requests(session: Session, actor, where, status: str = "done") -> None:
    rows = (await session.execute(select(PasswordRequest).where(where, PasswordRequest.status == "open"))).scalars()
    for r in rows:
        r.status, r.handled_by, r.handled_at = status, actor.name[:160], datetime.now(UTC)


@router.patch("/users/{user_id}", response_model=AdminUserOut)
async def update_user(user_id: int, body: UserPatch, actor: AdminActor, session: Session) -> AdminUserOut:
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(404, "Foydalanuvchi topilmadi")
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    changes.pop("is_owner", None)                # admin rights live in website accounts, not Telegram users
    if changes.get("role") is Role.admin:
        raise HTTPException(422, "Telegram foydalanuvchisiga faqat talaba yoki mentor roli beriladi")
    if "company_id" in changes:
        if not await session.get(Company, changes["company_id"]):
            raise HTTPException(404, "Kompaniya topilmadi")
        changes["account_type"] = "employer"
    before = {k: getattr(user, k) for k in changes}
    for field, value in changes.items():
        setattr(user, field, value)
    audit(session, actor, "user.update", f"{user.full_name} (#{user.id})",
          ", ".join(f"{k}: {getattr(before[k], 'value', before[k])} → {getattr(v, 'value', v)}" for k, v in changes.items()))
    await session.commit()
    if "company_id" in changes:
        await session.refresh(user, ["company"])       # the card shows the new company's name
    verified = await session.scalar(select(func.count()).where(Submission.user_id == user.id,
                                                               Submission.status.in_(VERIFIED)))
    return _user_out(user, verified or 0)


@router.post("/users/{user_id}/points")
async def adjust_points(user_id: int, body: PointsAdjustIn, actor: OwnerActor, session: Session) -> dict:
    """Manual correction (e.g. an offline workshop). Owner only, always with a reason in the log."""
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(404, "Foydalanuvchi topilmadi")
    user.points = max(user.points + body.delta, 0)
    audit(session, actor, "user.points", f"{user.full_name} (#{user.id})", f"{body.delta:+d}: {body.reason}")
    await session.commit()
    return {"points": user.points}


# --------------------------------------------------------------------------- submissions

def _submission_out(s: Submission) -> AdminSubmissionOut:
    return AdminSubmissionOut(
        id=s.id, status=s.status, round=s.round, points_awarded=s.points_awarded, proof_url=s.proof_url,
        note=s.note, task_title=s.task.title, track_title=s.task.track.title, author_id=s.user_id,
        author_name=s.user.full_name, updated_at=s.updated_at, ai_note=s.ai_note,
        files=[files.file_out(f) for f in s.current_files],
        reviews=[ReviewOut(reviewer_name=r.reviewer_name, kind=r.kind, approved=r.approved,
                           comment=r.comment, created_at=r.created_at) for r in s.current_reviews])


@router.get("/submissions", response_model=list[AdminSubmissionOut])
async def submissions(_: AdminActor, session: Session, status: Status | None = None,
                      track_id: int | None = None, user_id: int | None = None) -> list[AdminSubmissionOut]:
    query = select(Submission).join(Task)
    if status:
        query = query.where(Submission.status == status)
    if track_id:
        query = query.where(Task.track_id == track_id)
    if user_id:
        query = query.where(Submission.user_id == user_id)
    rows = (await session.execute(query.order_by(Submission.updated_at.desc()).limit(200))).scalars()
    return [_submission_out(s) for s in rows]


@router.delete("/submissions/{submission_id}", status_code=204)
async def delete_submission(submission_id: int, actor: AdminActor, session: Session,
                            reason: str = Query(min_length=5, max_length=300)) -> None:
    """Removes spam or copied work and takes back the points it earned."""
    sub = await session.get(Submission, submission_id)
    if sub is None:
        raise HTTPException(404, "Ish topilmadi")
    author = await session.get(User, sub.user_id)
    author.points = max(author.points - sub.points_awarded, 0)
    audit(session, actor, "submission.delete", f"{author.full_name}: {sub.task.title}",
          f"-{sub.points_awarded} ball. Sabab: {reason}")
    await session.delete(sub)
    await session.commit()


# --------------------------------------------------------------------------- tracks and tasks

@router.get("/tracks", response_model=list[AdminTrackOut])
async def all_tracks(_: AdminActor, session: Session) -> list[AdminTrackOut]:
    students = select(func.count()).where(User.track_id == Track.id).correlate(Track).scalar_subquery()
    tasks = select(func.count()).where(Task.track_id == Track.id).correlate(Track).scalar_subquery()
    rows = (await session.execute(select(Track, students, tasks).order_by(Track.sort_order, Track.id))).all()
    return [AdminTrackOut.model_validate(t).model_copy(update={"student_count": s, "task_count": n}) for t, s, n in rows]


def _slugify(title: str) -> str:
    table = str.maketrans({"ʻ": "", "'": "", "’": "", "ʼ": ""})
    return re.sub(r"[^a-z0-9]+", "-", title.lower().translate(table)).strip("-")[:40] or "yonalish"


@router.post("/tracks", response_model=AdminTrackOut, status_code=201)
async def create_track(body: TrackIn, actor: AdminActor, session: Session) -> AdminTrackOut:
    slug, n = body.slug or _slugify(body.title), 1
    base = slug
    while await session.scalar(select(func.count()).select_from(Track).where(Track.slug == slug)):
        n += 1
        slug = f"{base[:36]}-{n}"
    last = await session.scalar(select(func.max(Track.sort_order)))
    track = Track(slug=slug, title=body.title, icon=body.icon or "📘", description=body.description,
                  sort_order=(last or 0) + 1)
    session.add(track)
    audit(session, actor, "track.create", body.title)
    await session.commit()
    await add_official_groups(session)              # every track gets its open group
    return AdminTrackOut.model_validate(track)


@router.patch("/tracks/{track_id}", response_model=AdminTrackOut)
async def update_track(track_id: int, body: TrackPatch, actor: AdminActor, session: Session) -> AdminTrackOut:
    track = await session.get(Track, track_id)
    if track is None:
        raise HTTPException(404, "Yo'nalish topilmadi")
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    for field, value in changes.items():
        setattr(track, field, value)
    audit(session, actor, "track.update", track.title, ", ".join(f"{k}: {v}" for k, v in changes.items()))
    await session.commit()
    return AdminTrackOut.model_validate(track)


@router.get("/tasks", response_model=list[AdminTaskOut])
async def all_tasks(_: AdminActor, session: Session, track_id: int | None = None) -> list[Task]:
    query = select(Task).join(Track)
    if track_id:
        query = query.where(Task.track_id == track_id)
    return list((await session.execute(query.order_by(Track.sort_order, Task.sort_order))).scalars())


@router.post("/tasks", response_model=AdminTaskOut, status_code=201)
async def create_task(body: TaskIn, actor: AdminActor, session: Session) -> Task:
    track = await session.get(Track, body.track_id)
    if track is None:
        raise HTTPException(404, "Yo'nalish topilmadi")
    last = await session.scalar(select(func.max(Task.sort_order)).where(Task.track_id == body.track_id))
    task = Task(**body.model_dump(), sort_order=(last or 0) + 1)
    session.add(task)
    audit(session, actor, "task.create", f"{track.title}: {body.title}")
    await session.commit()
    return task


@router.patch("/tasks/{task_id}", response_model=AdminTaskOut)
async def update_task(task_id: int, body: TaskPatch, actor: AdminActor, session: Session) -> Task:
    task = await session.get(Task, task_id)
    if task is None:
        raise HTTPException(404, "Topshiriq topilmadi")
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    for field, value in changes.items():
        setattr(task, field, value)
    audit(session, actor, "task.update", task.title, ", ".join(f"{k}: {v}" for k, v in changes.items() if k != "description"))
    await session.commit()
    return task


# --------------------------------------------------------------------------- announcements

@router.get("/announcements", response_model=list[AnnouncementOut])
async def list_announcements(_: AdminActor, session: Session) -> list[Announcement]:
    return list((await session.execute(select(Announcement).order_by(Announcement.id.desc()).limit(30))).scalars())


@router.post("/announcements", response_model=AnnouncementOut, status_code=201)
async def send_announcement(body: AnnouncementIn, actor: AdminActor, session: Session) -> Announcement:
    """Everyone in the audience gets it in the bell; those with Telegram also get it from the bot (if one is set up)."""
    students = body.audience == "students"
    group = ((body.group_name or "").strip() or None) if students else None
    track = await session.get(Track, body.track_id) if students and body.track_id else None
    uni = await session.get(University, body.university_id) if students and body.university_id else None
    people = (await session.execute(announcements.audience_query(
        body.audience, track.id if track else None, group, uni.id if uni else None))).all()
    if not people:
        raise HTTPException(400, "Bu auditoriyada hech kim yo'q")
    has_bot = bool(await settings_store.get_value(session, settings_store.BOT_TOKEN))
    recipients = await announcements.bot_recipients(session, people) if has_bot else []
    audience = " · ".join(filter(None, [announcements.KINDS[body.audience], track.title if track else None,
                                        uni.short_name if uni else None, f"guruh {group}" if group else None]))
    row = Announcement(text=body.text.strip(), audience=audience, created_by=actor.name, total=len(recipients),
                       in_app=len(people), finished_at=None if recipients else datetime.now(UTC))
    session.add(row)
    announcements.store(session, row, people)
    audit(session, actor, "announcement.send", audience, body.text[:200])
    await session.commit()
    if recipients:
        announcements.start(row.id, recipients)
    return row


# --------------------------------------------------------------------------- owner settings

@router.get("/rules", response_model=Rules)
async def read_rules(_: AdminActor, session: Session) -> Rules:
    return await get_rules(session)


@router.put("/rules", response_model=Rules)
async def update_rules(body: Rules, actor: OwnerActor, session: Session) -> Rules:
    audit(session, actor, "rules.update", "", body.model_dump_json())
    return await save_rules(session, body)


async def _bot_status(session: Session) -> BotStatusOut:
    hint = await settings_store.get_hint(session, settings_store.BOT_TOKEN)
    _, previous = await bots.current_and_previous(session)
    info = await bots.get_info(session)
    return BotStatusOut(configured=hint is not None, hint=hint, public_url=settings.public_url,
                        username=await bots.username(session) if hint else None,
                        previous_username=info.get("previous_username") if previous else None)


@router.get("/bot", response_model=BotStatusOut)
async def bot_status(_: AdminActor, session: Session) -> BotStatusOut:
    return await _bot_status(session)


@router.put("/bot", response_model=BotStatusOut)
async def save_bot_token(body: BotTokenIn, actor: OwnerActor, session: Session) -> BotStatusOut:
    """A different bot's token makes it the app's bot; the old bot is kept as a signpost to it."""
    try:
        me = await telegram_bot.call(body.token, "getMe")
    except telegram_bot.BotError as exc:
        raise HTTPException(400, f"Token ishlamadi: {exc}") from exc
    current = await settings_store.get_value(session, settings_store.BOT_TOKEN)
    if current and current != body.token:
        old_username = (await bots.get_info(session)).get("username")
        if not old_username:
            try:
                old_username = (await telegram_bot.call(current, "getMe")).get("username")
            except telegram_bot.BotError:
                old_username = None
        replaced = await settings_store.get_value(session, settings_store.PREVIOUS_BOT_TOKEN)
        if replaced and replaced not in (current, body.token):
            try:                               # the bot two changes ago stops receiving updates it can't answer
                await telegram_bot.call(replaced, "deleteWebhook")
            except telegram_bot.BotError:
                pass
        await settings_store.set_value(session, settings_store.PREVIOUS_BOT_TOKEN, current)
        await bots.set_info(session, previous_username=old_username)
        audit(session, actor, "bot.token", f"@{old_username} -> @{me.get('username')}",
              "yangi bot ulandi, eski bot yangisiga yo'naltiradi")
    else:
        audit(session, actor, "bot.token", f"@{me.get('username')}", "token almashtirildi")
    await settings_store.set_value(session, settings_store.BOT_TOKEN, body.token)
    await bots.set_info(session, username=me.get("username"))
    return await _bot_status(session)


@router.put("/bot/previous", response_model=BotStatusOut)
async def set_previous_bot(body: BotTokenIn, actor: OwnerActor, session: Session) -> BotStatusOut:
    """Brings back an old bot as a signpost to the current one (when its token was replaced without
    being kept): people who open it are sent to the new bot and can still sign in."""
    current = await settings_store.get_value(session, settings_store.BOT_TOKEN)
    if not current:
        raise HTTPException(400, "Avval ilova botining tokenini saqlang")
    if body.token == current:
        raise HTTPException(400, "Bu token ilovaning hozirgi botiniki. Eski botning tokenini kiriting")
    try:
        me = await telegram_bot.call(body.token, "getMe")
    except telegram_bot.BotError as exc:
        raise HTTPException(400, f"Token ishlamadi: {exc}") from exc
    await settings_store.set_value(session, settings_store.PREVIOUS_BOT_TOKEN, body.token)
    await bots.set_info(session, previous_username=me.get("username"))
    if settings.public_url.startswith("https://"):
        try:
            await telegram_bot.retire(body.token, settings.public_url, await bots.username(session))
        except telegram_bot.BotError as exc:
            raise HTTPException(400, f"Token saqlandi, lekin eski botni sozlab bo'lmadi: {exc}. «Botni ulash» ni bosing") from exc
    audit(session, actor, "bot.previous.set", f"@{me.get('username')}", "eski bot yangisiga yo'naltiradi")
    await session.commit()
    return await _bot_status(session)


@router.post("/bot/previous/forget", response_model=BotStatusOut)
async def forget_previous_bot(actor: OwnerActor, session: Session) -> BotStatusOut:
    """Stops the old bot (after everyone has moved): it no longer answers or carries messages."""
    _, previous = await bots.current_and_previous(session)
    if previous:
        try:
            await telegram_bot.call(previous, "deleteWebhook")
        except telegram_bot.BotError:
            pass                             # the token may already be revoked; forgetting it is enough
        await settings_store.delete_value(session, settings_store.PREVIOUS_BOT_TOKEN)
        info = await bots.get_info(session)
        audit(session, actor, "bot.previous.forget", f"@{info.get('previous_username')}")
        await bots.set_info(session, previous_username=None)
    return await _bot_status(session)


async def _bot_token(session: Session) -> str:
    token = await settings_store.get_value(session, settings_store.BOT_TOKEN)
    if not token:
        raise HTTPException(400, "Avval bot tokenini saqlang")
    return token


@router.post("/bot/test")
async def test_bot(_: AdminActor, session: Session) -> dict:
    try:
        me = await telegram_bot.call(await _bot_token(session), "getMe")
    except telegram_bot.BotError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "username": me.get("username"), "name": me.get("first_name")}


@router.post("/bot/connect")
async def connect_bot(actor: OwnerActor, session: Session) -> dict:
    """Points the bot's menu button and webhook at this server. Needs a public https address."""
    if not settings.public_url.startswith("https://"):
        raise HTTPException(400, "Telegram faqat https manzil bilan ishlaydi: PUBLIC_URL serverdagi domen bo'lishi kerak")
    try:
        me = await telegram_bot.connect(await _bot_token(session), settings.public_url)
    except telegram_bot.BotError as exc:
        raise HTTPException(400, str(exc)) from exc
    await bots.set_info(session, username=me.get("username"))
    _, previous = await bots.current_and_previous(session)
    previous_note = None
    if previous:
        try:
            await telegram_bot.retire(previous, settings.public_url, me.get("username"))
        except telegram_bot.BotError as exc:     # the new bot works either way; report the old one's state
            previous_note = f"Eski botni sozlab bo'lmadi: {exc}"
    audit(session, actor, "bot.connect", settings.public_url)
    await session.commit()
    return {"ok": True, "username": me.get("username"), "previous_username": (await bots.get_info(session)).get("previous_username"),
            "previous_error": previous_note}


class AiSettingsIn(BaseModel):
    enabled: bool
    assistant: bool = True
    model: str
    api_key: str = ""


class AiStatusOut(BaseModel):
    enabled: bool
    assistant: bool
    model: str
    configured: bool
    hint: str | None
    models: list[str]


async def _ai_status(session: Session) -> AiStatusOut:
    config = await ai_review.get_config(session)
    hint = await settings_store.get_hint(session, settings_store.GEMINI_KEY)
    return AiStatusOut(enabled=config.enabled, assistant=config.assistant, model=config.model, configured=hint is not None, hint=hint,
                       models=list(ai_review.MODELS))


@router.get("/ai", response_model=AiStatusOut)
async def ai_status(_: AdminActor, session: Session) -> AiStatusOut:
    return await _ai_status(session)


@router.put("/ai", response_model=AiStatusOut)
async def save_ai(body: AiSettingsIn, actor: OwnerActor, session: Session) -> AiStatusOut:
    try:
        config = ai_review.AiConfig(enabled=body.enabled, assistant=body.assistant, model=body.model.strip())
    except ValueError as exc:
        raise HTTPException(422, "Model nomi noto'g'ri, masalan: gemini-3.8-flash") from exc
    key = body.api_key.strip() or await settings_store.get_value(session, settings_store.GEMINI_KEY)
    if body.api_key.strip() or config.enabled or (config.assistant and key):
        if not key:
            raise HTTPException(400, "Avval Gemini API kalitini kiriting")
        try:
            await ai_review.ping(key, config.model)
        except ai_review.AiError as exc:
            raise HTTPException(400, f"Gemini ishlamadi: {exc}") from exc
    if body.api_key.strip():
        await settings_store.set_value(session, settings_store.GEMINI_KEY, key)
    state = "tekshiruv yoqildi" if config.enabled else "tekshiruv o'chirildi"
    chat = "chat yoqildi" if config.assistant else "chat o'chirildi"
    audit(session, actor, "ai.update", "", f"{state}, {chat}, {config.model}")
    await ai_review.save_config(session, config)
    return await _ai_status(session)


@router.post("/ai/test")
async def test_ai(_: AdminActor, session: Session) -> dict:
    key = await settings_store.get_value(session, settings_store.GEMINI_KEY)
    if not key:
        raise HTTPException(400, "Avval Gemini API kalitini saqlang")
    config = await ai_review.get_config(session)
    try:
        reply = await ai_review.ping(key, config.model)
    except ai_review.AiError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "model": config.model, "reply": reply[:80]}


# --------------------------------------------------------------------------- audit and export

@router.get("/audit", response_model=list[AuditOut])
async def audit_log(_: AdminActor, session: Session) -> list[AuditLog]:
    return list((await session.execute(select(AuditLog).order_by(AuditLog.id.desc()).limit(200))).scalars())


@router.get("/export/users.csv")
async def export_users(actor: AdminActor, session: Session) -> StreamingResponse:
    verified = _verified_count().label("verified")
    rows = (await session.execute(select(User, verified).order_by(User.points.desc()))).all()
    buf = io.StringIO()
    buf.write("﻿")                                  # Excel opens UTF-8 correctly with a BOM
    out = csv.writer(buf)
    out.writerow(["Ism", "Username", "Universitet", "Guruh", "Yo'nalish", "Rol", "Ball",
                  "Tasdiqlangan ishlar", "Seriya", "CV ochiq", "Ro'yxatdan o'tgan"])
    from .university import cell                    # typed text must not run as a formula in Excel
    for u, n in rows:
        out.writerow([cell(u.full_name), cell(u.username or ""), cell(u.university), cell(u.group_name),
                      cell(u.track.title) if u.track else "", u.role.value, u.points, n, u.streak_count,
                      "ha" if u.cv_public else "yo'q", u.created_at.date().isoformat()])
    audit(session, actor, "export.users", f"{len(rows)} qator")
    await session.commit()
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": 'attachment; filename="careerup-talabalar.csv"'})


# --------------------------------------------------------------------------- moderation queues

@router.get("/inbox")
async def inbox(actor: AdminActor, session: Session) -> dict:
    """Counts behind the badges: everything that waits for an admin decision."""
    count = lambda model, *where: session.scalar(select(func.count()).select_from(model).where(*where))  # noqa: E731
    return {
        "verifications": await count(User, User.verification == "pending", User.account_type == "student"),
        "companies": await count(Company, Company.status == "pending"),
        "jobs": await count(Job, Job.status == "pending"),
        "staff": await count(User, User.staff_status == "pending"),
        "tests": await count(CompanyTest, CompanyTest.status == "pending"),
        "complaints": await count(Complaint, Complaint.status == "open"),
        "password_requests": await count(PasswordRequest, PasswordRequest.status == "open") if actor.is_owner else 0,
    }


# --------------------------------------------------------------------------- the admin bell (services/admin_inbox.py)

class AdminReadIn(BaseModel):
    ids: list[int] | None = Field(default=None, max_length=200)     # None: everything


def _notice_out(n: AdminNotification) -> dict:
    return {"id": n.id, "kind": n.kind, "text": n.text, "link": n.link, "created_at": n.created_at,
            "read": n.read_at is not None}


async def _admin_unread(session: Session, account_id: int) -> int:
    return await session.scalar(select(func.count()).select_from(AdminNotification).where(
        AdminNotification.account_id == account_id, AdminNotification.read_at.is_(None)))


@router.get("/notifications")
async def admin_notifications(actor: AdminActor, session: Session, before_id: int | None = None,
                              limit: int = Query(default=30, ge=1, le=100)) -> dict:
    query = select(AdminNotification).where(AdminNotification.account_id == actor.account.id)
    if before_id:
        query = query.where(AdminNotification.id < before_id)
    rows = (await session.execute(query.order_by(AdminNotification.id.desc()).limit(limit))).scalars().all()
    return {"items": [_notice_out(n) for n in rows], "unread": await _admin_unread(session, actor.account.id),
            "more": len(rows) == limit}


@router.get("/notifications/unread")
async def admin_unread(actor: AdminActor, session: Session) -> dict:
    return {"unread": await _admin_unread(session, actor.account.id)}


@router.post("/notifications/read")
async def admin_mark_read(body: AdminReadIn, actor: AdminActor, session: Session) -> dict:
    from sqlalchemy import update
    query = update(AdminNotification).where(AdminNotification.account_id == actor.account.id,
                                            AdminNotification.read_at.is_(None))
    if body.ids is not None:
        query = query.where(AdminNotification.id.in_(body.ids))
    await session.execute(query.values(read_at=datetime.now(UTC)))
    await session.commit()
    return {"unread": await _admin_unread(session, actor.account.id)}


# --------------------------------------------------------------------------- forgotten passwords (owner only)

@router.get("/password-requests")
async def password_requests(_: OwnerActor, session: Session, status: str = "open") -> list[dict]:
    rows = (await session.execute(select(PasswordRequest).where(PasswordRequest.status == status)
                                  .order_by(PasswordRequest.id.desc()).limit(100))).scalars().all()
    out = []
    for r in rows:
        user = await session.get(User, r.user_id) if r.user_id else None
        account = await session.get(AdminAccount, r.admin_account_id) if r.admin_account_id else None
        out.append({"id": r.id, "kind": r.kind, "email": r.email, "full_name": r.full_name, "phone": r.phone,
                    "note": r.note, "status": r.status, "created_at": r.created_at, "handled_by": r.handled_by,
                    # what the platform knows, to compare with what the person wrote before trusting them
                    "account": ({"name": user.full_name, "phone": user.phone, "account_type": user.account_type,
                                 "has_telegram": user.telegram_id is not None, "blocked": user.is_blocked} if user
                                else {"name": account.name, "role": account.role, "status": account.status} if account
                                else None)})
    return out


@router.post("/password-requests/{request_id}/reset")
async def password_request_reset(request_id: int, actor: OwnerActor, session: Session) -> dict:
    r = await session.get(PasswordRequest, request_id)
    if r is None or r.status != "open":
        raise HTTPException(404, "So'rov topilmadi yoki yopilgan")
    if r.kind == "admin":
        account = await session.get(AdminAccount, r.admin_account_id) if r.admin_account_id else None
        if account is None:
            raise HTTPException(404, "Bu email bilan admin hisobi yo'q")
        return await reset_password(account.id, actor, session)
    user = await session.get(User, r.user_id) if r.user_id else None
    if user is None or not user.email:
        raise HTTPException(404, "Bu email bilan akkaunt topilmadi: so'rovni yoping")
    return await _temporary_password(session, actor, user)


@router.post("/password-requests/{request_id}/close")
async def password_request_close(request_id: int, actor: OwnerActor, session: Session) -> dict:
    r = await session.get(PasswordRequest, request_id)
    if r is None or r.status != "open":
        raise HTTPException(404, "So'rov topilmadi yoki yopilgan")
    r.status, r.handled_by, r.handled_at = "closed", actor.name[:160], datetime.now(UTC)
    audit(session, actor, "password_request.close", r.email)
    await session.commit()
    return {"status": r.status}


@router.get("/verifications")
async def verifications(_: AdminActor, session: Session, status: str = "pending") -> list[dict]:
    rows = (await session.execute(select(User).where(User.verification == status, User.account_type == "student")
                                  .order_by(User.created_at).limit(200))).scalars()
    return [{"id": u.id, "full_name": u.full_name, "username": u.username,
             "university": u.university_ref.name if u.university_ref else None, "faculty": u.faculty,
             "course": u.course, "group_name": u.group_name, "student_number": u.student_number,
             "verification": u.verification, "verified_by": u.verified_by} for u in rows]


@router.post("/verifications/{user_id}")
async def decide(user_id: int, body: ReviewDecisionIn, actor: AdminActor, session: Session) -> dict:
    student = await session.get(User, user_id)
    if student is None:
        raise HTTPException(404, "Foydalanuvchi topilmadi")
    audit(session, actor, "verification.decide", f"{student.full_name} (#{student.id})",
          ("tasdiqlandi" if body.approve else "rad etildi") + (f": {body.note}" if body.note else ""))
    await decide_verification(session, student, body.approve, BRAND, body.note.strip())
    return {"verification": student.verification}


@router.get("/companies")
async def companies(_: AdminActor, session: Session, status: str | None = None) -> list[dict]:
    """Companies with what the check needs: the person who signed up, their role and the documents."""
    from .employer import company_documents
    query = select(Company)
    if status:
        query = query.where(Company.status == status)
    rows = list((await session.execute(query.order_by(Company.created_at.desc()).limit(300))).scalars())
    ids = [c.id for c in rows]
    people: dict[int, list[User]] = {}
    for u in (await session.execute(select(User).where(User.company_id.in_(ids)).order_by(User.id))).scalars():
        people.setdefault(u.company_id, []).append(u)
    jobs = {cid: (total, live) for cid, total, live in (await session.execute(
        select(Job.company_id, func.count(), func.count().filter(Job.status == "approved"))
        .where(Job.company_id.in_(ids)).group_by(Job.company_id))).all()}
    out = []
    for c in rows:
        staff = people.get(c.id, [])
        # the first person is the one who signed the company up; every HR account is listed with its contacts
        person_out = lambda p: {"id": p.id, "full_name": p.full_name, "job_title": p.job_title, "phone": p.phone,  # noqa: E731
                                "email": p.email, "username": p.username, "has_telegram": p.telegram_id is not None,
                                "is_blocked": p.is_blocked, "last_seen_at": p.last_seen_at, "created_at": p.created_at}
        total, live = jobs.get(c.id, (0, 0))
        out.append({**CompanyOut.model_validate(c).model_dump(mode="json"),
                    "documents": await company_documents(session, c),
                    "contact": person_out(staff[0]) if staff else None,
                    "people": [person_out(p) for p in staff],
                    "jobs_total": total, "jobs_live": live})
    return out


@router.post("/companies/{company_id}/review", response_model=CompanyOut)
async def review_company(company_id: int, body: ReviewDecisionIn, actor: AdminActor, session: Session) -> Company:
    company = await session.get(Company, company_id)
    if company is None:
        raise HTTPException(404, "Kompaniya topilmadi")
    company.status, company.review_note = ("approved" if body.approve else "rejected"), body.note.strip()
    company.reviewed_at = datetime.now(UTC)
    audit(session, actor, "company.review", company.name, f"{company.status}: STIR {company.stir or '-'} {body.note}")
    await session.commit()
    await user_inbox.push(session, await company_staff_ids(session, company.id), "company_review",
                     f"{company.name} tasdiqlandi. Endi vakansiya joylashingiz va talabalarni ko'rishingiz mumkin."
                     if body.approve else f"{company.name} tasdiqlanmadi. Izoh: {body.note or '-'}",
                     link="/korxona/profil", params={"approved": body.approve, "note": body.note})
    return company


@router.get("/jobs")
async def jobs(_: AdminActor, session: Session, status: str | None = None) -> list:
    query = select(Job)
    if status:
        query = query.where(Job.status == status)
    return [job_out(j) for j in (await session.execute(query.order_by(Job.created_at.desc()).limit(300))).scalars()]


@router.post("/jobs/{job_id}/review")
async def review_job(job_id: int, body: ReviewDecisionIn, actor: AdminActor, session: Session):
    job = await session.get(Job, job_id)
    if job is None:
        raise HTTPException(404, "Vakansiya topilmadi")
    if body.approve and job.company.status != "approved":
        raise HTTPException(409, "Avval kompaniyani tasdiqlang")
    if job.status == "closed":
        raise HTTPException(409, "Kompaniya bu vakansiyani yopgan")
    # the note is the reason a job went back; an approved job keeps none (JobOut also reaches students)
    job.status, job.review_note = ("approved", "") if body.approve else ("rejected", body.note.strip())
    audit(session, actor, "job.review", f"{job.company.name}: {job.title}", f"{job.status} {body.note}")
    await session.commit()
    await user_inbox.push(session, await company_staff_ids(session, job.company_id), "job_review",
                     f"«{job.title}» vakansiyasi e'lon qilindi." if body.approve
                     else f"«{job.title}» vakansiyasi qaytarildi. Izoh: {body.note or '-'}",
                     link="/korxona/vakansiyalar", params={"approved": body.approve, "job": job.title, "note": body.note})
    return job_out(job)


@router.get("/staff")
async def staff_requests(_: AdminActor, session: Session, status: str = "pending") -> list[dict]:
    """University staff by state, with what the check needs: phone, work email, position document, the
    university (a proposed new one is marked) and who already leads that university."""
    from ..services import staff as staff_service
    states = ("pending", "needs_info") if status == "open" else (status,)
    rows = (await session.execute(select(User).where(User.staff_status.in_(states))
                                  .order_by(User.staff_submitted_at.desc().nulls_last(), User.created_at))).scalars().all()
    return [await staff_service.row(session, u) for u in rows]


class StaffDecisionIn(BaseModel):
    decision: Literal["approve", "needs_info", "reject"] | None = None
    approve: bool | None = None          # older form of the same call
    note: str = ""


@router.post("/staff/{user_id}/review")
async def review_staff(user_id: int, body: StaffDecisionIn, actor: AdminActor, session: Session) -> dict:
    """Owner, or an account the owner gave "universities": staff can verify students, so this access is checked
    by a person (call the university).
    "needs_info" sends the request back with a question; the person edits and sends it again."""
    from ..services import staff as staff_service
    user = await session.get(User, user_id)
    if user is None or not user.staff_status:
        raise HTTPException(404, "So'rov topilmadi")
    decision = body.decision or ("approve" if body.approve else "reject")
    uni = user.staff_university.name if user.staff_university else "?"
    audit(session, actor, "staff.review", f"{user.full_name} ({uni})", f"{decision} {body.note}".strip())
    # the older call (approve: false) had no reason; a "needs_info" or "reject" decision must give one
    note = body.note or ("Tasdiqlanmadi" if body.decision is None and decision == "reject" else "")
    await staff_service.decide(session, user, decision, note, BRAND)
    return {"status": user.staff_status, "role": user.staff_role}


@router.post("/staff/{user_id}/revoke")
async def revoke_staff(user_id: int, body: StaffDecisionIn, actor: AdminActor, session: Session) -> dict:
    from ..services import staff as staff_service
    user = await session.get(User, user_id)
    if user is None or user.account_type != "university":
        raise HTTPException(404, "Xodim topilmadi")
    audit(session, actor, "staff.revoke", user.full_name, body.note)
    await staff_service.revoke(session, user, body.note, BRAND)
    return {"status": user.staff_status}


@router.get("/universities")
async def admin_universities(_: AdminActor, session: Session) -> list[dict]:
    students = (select(func.count()).where(User.university_id == University.id, User.account_type == "student")
                .correlate(University).scalar_subquery())
    staff = {uid: (approved, waiting) for uid, approved, waiting in (await session.execute(
        select(User.staff_university_id, func.count().filter(User.staff_status == "approved"),
               func.count().filter(User.staff_status.in_(("pending", "needs_info"))))
        .where(User.staff_university_id.isnot(None)).group_by(User.staff_university_id))).all()}
    rows = (await session.execute(select(University, students).order_by(University.name))).all()
    # counts only: the staff's names and contacts are in /universities/{id}, behind the "universities" permission
    return [{**UniversityOut.model_validate(u).model_dump(), "is_active": u.is_active, "students": n,
             "region": u.region, "staff": staff.get(u.id, (0, 0))[0], "staff_waiting": staff.get(u.id, (0, 0))[1]}
            for u, n in rows]


@router.get("/universities/{university_id}")
async def university_detail(university_id: int, _: AdminActor, session: Session) -> dict:
    """One university for the admin's card: its profile and contacts, the staff who signed up for it (phone, work
    e-mail, position, document) and how many students it has, overall, verified and per faculty."""
    from ..services import staff as staff_service
    from .university import _profile
    uni = await session.get(University, university_id)
    if uni is None:
        raise HTTPException(404, "Universitet topilmadi")
    people = (await session.execute(select(User).where(User.staff_university_id == uni.id, User.staff_status != "")
                                    .order_by(User.staff_submitted_at.desc().nulls_last(), User.created_at))).scalars().all()
    of_uni = (User.university_id == uni.id, User.account_type == "student")
    total, verified = (await session.execute(select(func.count(), func.count().filter(User.verification == "verified"))
                                             .where(*of_uni))).one()
    faculties = (await session.execute(select(User.faculty, func.count()).where(*of_uni).group_by(User.faculty)
                                       .order_by(func.count().desc()))).all()
    return {**await _profile(session, uni), "is_active": uni.is_active,
            "staff": [await staff_service.row(session, u) for u in people],
            "students": total, "students_verified": verified,
            "by_faculty": [{"faculty": f or "—", "students": n} for f, n in faculties]}


@router.post("/universities", response_model=UniversityOut, status_code=201)
async def add_university(body: UniversityIn, actor: AdminActor, session: Session) -> University:
    if await session.scalar(select(func.count()).select_from(University).where(University.name == body.name.strip())):
        raise HTTPException(409, "Bu universitet ro'yxatda bor")
    uni = University(name=body.name.strip(), short_name=body.short_name.strip(), city=body.city.strip())
    session.add(uni)
    audit(session, actor, "university.create", uni.name)
    await session.commit()
    return uni


@router.patch("/universities/{university_id}", response_model=UniversityOut)
async def edit_university(university_id: int, body: UniversityPatch, actor: AdminActor, session: Session) -> University:
    uni = await session.get(University, university_id)
    if uni is None:
        raise HTTPException(404, "Universitet topilmadi")
    for field, value in body.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(uni, field, clean_faculties(value) if field == "faculties" else value)
    audit(session, actor, "university.update", uni.name)
    await session.commit()
    return uni


# --------------------------------------------------------------------------- dashboard

TASHKENT = ZoneInfo("Asia/Tashkent")


def _period(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    to = date_to or datetime.now(TASHKENT).date()
    frm = date_from or to - timedelta(days=29)
    if frm > to:
        raise HTTPException(422, "«Dan» sanasi «gacha» sanasidan keyin bo'lmasin")
    if (to - frm).days > 366:
        raise HTTPException(422, "Oraliq bir yildan oshmasin")
    return frm, to


async def _per_day(session: Session, column, frm: date, to: date, *where) -> list[int]:
    day = func.date(func.timezone("Asia/Tashkent", column))
    rows = dict((await session.execute(select(day, func.count()).where(day >= frm, day <= to, *where)
                                       .group_by(day))).all())
    return [rows.get(frm + timedelta(days=i), 0) for i in range((to - frm).days + 1)]


@router.get("/dashboard")
async def dashboard(_: AdminActor, session: Session,
                    date_from: date | None = Query(default=None, alias="from"),
                    date_to: date | None = Query(default=None, alias="to")) -> dict:
    """Numbers for the admin home page within a date range (Tashkent days, both ends included)."""
    frm, to = _period(date_from, date_to)
    day = lambda col: func.date(func.timezone("Asia/Tashkent", col))  # noqa: E731
    in_period = lambda col: (day(col) >= frm) & (day(col) <= to)  # noqa: E731
    students = User.account_type == "student"
    count = lambda model, *where: session.scalar(select(func.count()).select_from(model).where(*where))  # noqa: E731
    week_ago = datetime.now(UTC) - timedelta(days=7)

    apps_by_status = dict((await session.execute(
        select(Application.status, func.count()).where(in_period(Application.created_at))
        .group_by(Application.status))).all())
    subs_by_status = dict((await session.execute(
        select(Submission.status, func.count()).where(in_period(Submission.created_at))
        .group_by(Submission.status))).all())
    recent_apps = (await session.execute(
        select(Application).where(in_period(Application.created_at))
        .order_by(Application.created_at.desc()).limit(10))).scalars().all()
    recent_subs = (await session.execute(
        select(Submission).where(in_period(Submission.created_at))
        .order_by(Submission.created_at.desc()).limit(10))).scalars().all()
    per_track = (await session.execute(
        select(Track.icon, Track.title, func.count(User.id)).outerjoin(User, (User.track_id == Track.id) & students)
        .group_by(Track.id).order_by(func.count(User.id).desc()))).all()
    per_uni = (await session.execute(
        select(University.short_name, func.count(User.id)).join(User, User.university_id == University.id)
        .where(students).group_by(University.id).order_by(func.count(User.id).desc()).limit(6))).all()

    return {
        "from": frm, "to": to,
        "kpis": {
            "students": await count(User, students),
            "new_students": await count(User, students, in_period(User.created_at)),
            "active_7d": await count(User, students, User.last_seen_at >= week_ago),
            "verified_students": await count(User, students, User.verification == "verified"),
            "submissions": sum(subs_by_status.values()),
            "awaiting_review": await count(Submission, Submission.status.in_([Status.pending, Status.peer_verified])),
            "companies": await count(Company, Company.status == "approved"),
            "live_jobs": await count(Job, Job.status == "approved"),
            "queue": (await count(User, User.verification == "pending")) + (await count(Company, Company.status == "pending"))
                     + (await count(Job, Job.status == "pending")) + (await count(User, User.staff_status == "pending"))
                     + (await count(AdminAccount, AdminAccount.status == "pending"))
                     + (await count(CompanyTest, CompanyTest.status == "pending")),
        },
        "applications": {s: apps_by_status.get(s, 0) for s in APPLICATION_STATES},
        "submissions_by_status": {s.value: subs_by_status.get(s, 0) for s in Status},
        "series": {
            "dates": [frm + timedelta(days=i) for i in range((to - frm).days + 1)],
            "registrations": await _per_day(session, User.created_at, frm, to, students),
            "submissions": await _per_day(session, Submission.created_at, frm, to),
            "applications": await _per_day(session, Application.created_at, frm, to),
        },
        "recent_applications": [{"id": a.id, "candidate": a.user.full_name, "job": a.job.title,
                                 "company": a.job.company.name, "status": a.status, "created_at": a.created_at}
                                for a in recent_apps],
        "recent_submissions": [{"id": s.id, "student": s.user.full_name, "task": s.task.title,
                                "track": s.task.track.title, "status": s.status.value, "created_at": s.created_at}
                               for s in recent_subs],
        "per_track": [{"icon": i, "title": t, "students": n} for i, t, n in per_track],
        "per_university": [{"name": n, "students": c} for n, c in per_uni],
    }


# --------------------------------------------------------------------------- applications

@router.get("/applications")
async def applications(_: AdminActor, session: Session, status: str | None = None,
                       q: str | None = Query(default=None, max_length=80),
                       date_from: date | None = Query(default=None, alias="from"),
                       date_to: date | None = Query(default=None, alias="to")) -> list[dict]:
    query = select(Application).join(Job).join(Company).join(User, User.id == Application.user_id)
    if status:
        query = query.where(Application.status == status)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(User.full_name.ilike(like) | Job.title.ilike(like) | Company.name.ilike(like))
    if date_from or date_to:
        frm, to = _period(date_from, date_to)
        day = func.date(func.timezone("Asia/Tashkent", Application.created_at))
        query = query.where(day >= frm, day <= to)
    rows = (await session.execute(query.order_by(Application.created_at.desc()).limit(500))).scalars()
    return [{"id": a.id, "candidate": a.user.full_name, "username": a.user.username, "phone": a.user.phone,
             "university": a.user.university_ref.short_name if a.user.university_ref else None,
             "job": a.job.title, "kind": a.job.kind, "company": a.job.company.name, "status": a.status,
             "note": a.note, "created_at": a.created_at, "updated_at": a.updated_at} for a in rows]


# --------------------------------------------------------------------------- admin accounts (owner)

def _account_out(a: AdminAccount) -> dict:
    return {"id": a.id, "name": a.name, "email": a.email, "role": a.role, "status": a.status,
            "created_at": a.created_at, "last_login_at": a.last_login_at,
            "permissions": sorted(admin_access.effective(a)), "custom_permissions": a.permissions is not None}


@router.get("/permissions")
async def permissions(_: AdminActor) -> dict:
    """The permissions the owner can switch on, grouped, and each role's defaults."""
    return admin_access.catalog()


@router.get("/accounts")
async def accounts(_: OwnerActor, session: Session) -> list[dict]:
    rows = (await session.execute(select(AdminAccount).order_by(
        (AdminAccount.status == "pending").desc(), AdminAccount.created_at))).scalars()
    return [_account_out(a) for a in rows]


class AccountPatch(BaseModel):
    role: Literal["owner", "admin", "moderator", "analyst"] | None = None
    status: Literal["active", "disabled"] | None = None
    permissions: list[str] | None = Field(default=None, max_length=50)     # the owner's choice for this account
    reset_permissions: bool = False                                          # back to the role's defaults


@router.patch("/accounts/{account_id}")
async def update_account(account_id: int, body: AccountPatch, actor: OwnerActor, session: Session) -> dict:
    account = await session.get(AdminAccount, account_id)
    if account is None:
        raise HTTPException(404, "Hisob topilmadi")
    changes = body.model_dump(exclude_none=True)
    losing_owner = account.role == "owner" and account.status == "active" and (
        changes.get("role", "owner") != "owner" or changes.get("status") == "disabled")
    if losing_owner and await session.scalar(select(func.count()).select_from(AdminAccount).where(
            AdminAccount.role == "owner", AdminAccount.status == "active")) <= 1:
        raise HTTPException(400, "Kamida bitta faol ega qolishi kerak")
    perms = changes.pop("permissions", None)
    reset = changes.pop("reset_permissions", False)
    if perms is not None and (unknown := set(perms) - set(admin_access.PERMISSIONS)):
        raise HTTPException(422, f"Noma'lum ruxsat: {', '.join(sorted(unknown))}")
    before = admin_access.effective(account)
    for field, value in changes.items():
        setattr(account, field, value)
    if perms is not None:
        account.permissions = sorted(set(perms))
    elif reset or "role" in changes:            # a new role starts from that role's defaults
        account.permissions = None
    after = admin_access.effective(account)
    details = [f"{k}: {v}" for k, v in changes.items()]
    if after != before:
        details += [f"+{p}" for p in sorted(after - before)] + [f"-{p}" for p in sorted(before - after)]
    audit(session, actor, "account.update", account.email, ", ".join(details))
    await session.commit()
    return _account_out(account)


@router.post("/accounts/{account_id}/reset-password")
async def reset_password(account_id: int, actor: OwnerActor, session: Session) -> dict:
    """Sets a temporary password, shown once; the person changes it after signing in."""
    account = await session.get(AdminAccount, account_id)
    if account is None:
        raise HTTPException(404, "Hisob topilmadi")
    temporary = secrets.token_urlsafe(9)
    account.password_hash = hash_password(temporary)
    account.must_change_password = True          # the owner knows this one: the admin replaces it on first sign-in
    audit(session, actor, "account.reset", account.email)
    await _close_requests(session, actor, PasswordRequest.admin_account_id == account.id)
    await session.commit()
    return {"temporary_password": temporary}


@router.get("/export/applications.csv")
async def export_applications(actor: AdminActor, session: Session) -> StreamingResponse:
    rows = await applications(actor, session, status=None, q=None, date_from=None, date_to=None)
    buf = io.StringIO()
    buf.write("\ufeff")
    out = csv.writer(buf)
    out.writerow(["Nomzod", "Telefon", "Universitet", "Vakansiya", "Kompaniya", "Holat", "Sana"])
    from .university import cell                    # typed text must not run as a formula in Excel
    for r in rows:
        out.writerow([cell(r["candidate"]), cell(r["phone"]), cell(r["university"] or ""), cell(r["job"]),
                      cell(r["company"]), r["status"], r["created_at"].astimezone(TASHKENT).strftime("%Y-%m-%d %H:%M")])
    audit(session, actor, "export.applications", f"{len(rows)} qator")
    await session.commit()
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": 'attachment; filename="careerup-arizalar.csv"'})


# --------------------------------------------------------------------------- groups

@router.get("/groups")
async def admin_groups(_: AdminActor, session: Session) -> list[dict]:
    """All groups with sizes. Private groups show only their name and size: their messages stay private
    unless someone reports a problem and the owner decides to archive the group."""
    members = select(func.count()).where(GroupMember.group_id == Group.id).correlate(Group).scalar_subquery()
    msgs = select(func.count()).where(GroupMessage.group_id == Group.id).correlate(Group).scalar_subquery()
    rows = (await session.execute(select(Group, members, msgs).order_by(Group.is_official.desc(), Group.created_at.desc()))).all()
    return [{"id": g.id, "name": g.name, "is_private": g.is_private, "is_official": g.is_official,
             "is_archived": g.is_archived, "members": m, "messages": n, "created_at": g.created_at} for g, m, n in rows]


@router.get("/groups/{group_id}/messages")
async def admin_group_messages(group_id: int, _: AdminActor, session: Session) -> list[dict]:
    group = await session.get(Group, group_id)
    if group is None:
        raise HTTPException(404, "Guruh topilmadi")
    if group.is_private:
        raise HTTPException(403, "Shaxsiy guruh xabarlari faqat a'zolarga ko'rinadi")
    rows = (await session.execute(select(GroupMessage).where(GroupMessage.group_id == group_id)
                                  .order_by(GroupMessage.id.desc()).limit(200))).scalars()
    return [{"id": m.id, "author": m.user.full_name if m.user else "—", "text": m.text, "deleted": m.deleted_at is not None,
             "created_at": m.created_at} for m in rows]


@router.delete("/group-messages/{message_id}", status_code=204)
async def admin_delete_message(message_id: int, actor: AdminActor, session: Session) -> None:
    msg = await session.get(GroupMessage, message_id)
    if msg is None:
        raise HTTPException(404, "Xabar topilmadi")
    msg.deleted_at = datetime.now(UTC)
    audit(session, actor, "group.message.delete", f"guruh #{msg.group_id}", msg.text[:200])
    await session.commit()


@router.post("/groups/{group_id}/archive")
async def archive_group(group_id: int, actor: AdminActor, session: Session) -> dict:
    group = await session.get(Group, group_id)
    if group is None:
        raise HTTPException(404, "Guruh topilmadi")
    group.is_archived = not group.is_archived
    audit(session, actor, "group.archive" if group.is_archived else "group.restore", group.name)
    await session.commit()
    return {"is_archived": group.is_archived}


# --------------------------------------------------------------------------- challenges

@router.get("/challenges")
async def admin_challenges(_: AdminActor, session: Session) -> list[dict]:
    entries = select(func.count()).where(ChallengeEntry.challenge_id == Challenge.id).correlate(Challenge).scalar_subquery()
    rows = (await session.execute(select(Challenge, entries).order_by(Challenge.created_at.desc()).limit(300))).all()
    return [{"id": c.id, "title": c.title, "track": c.track.title if c.track else "Hamma", "prize": c.prize,
             "points": c.points, "mentor": c.created_by.full_name if c.created_by else None, "entries": n,
             "starts_at": c.starts_at, "ends_at": c.ends_at, "is_archived": c.is_archived} for c, n in rows]


@router.post("/challenges/{challenge_id}/archive")
async def archive_challenge(challenge_id: int, actor: AdminActor, session: Session) -> dict:
    c = await session.get(Challenge, challenge_id)
    if c is None:
        raise HTTPException(404, "Chellenj topilmadi")
    c.is_archived = not c.is_archived
    audit(session, actor, "challenge.archive" if c.is_archived else "challenge.restore", c.title)
    await session.commit()
    return {"is_archived": c.is_archived}
