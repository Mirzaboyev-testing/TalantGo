import enum
import secrets
from datetime import date, datetime

from sqlalchemy import (BigInteger, Boolean, CheckConstraint, Date, DateTime, Enum, Float, ForeignKey,
                        Index, Integer, String, Text, UniqueConstraint, func)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .core.db import Base


class Role(str, enum.Enum):
    student = "student"
    mentor = "mentor"
    admin = "admin"


class Status(str, enum.Enum):
    pending = "pending"                  # waiting for reviews
    peer_verified = "peer_verified"      # enough peers approved: points awarded
    mentor_verified = "mentor_verified"  # a mentor signed off: bonus awarded, highest trust
    rejected = "rejected"                # can be resubmitted as a new round


class ReviewKind(str, enum.Enum):
    peer = "peer"
    mentor = "mentor"
    ai = "ai"                            # the Gemini first pass: counts as one peer vote


AI_REVIEWER_NAME = "AI yordamchi"


def _enum(cls: type[enum.Enum], name: str) -> Enum:
    return Enum(cls, name=name, values_callable=lambda e: [m.value for m in e])


# Plain strings with CHECK constraints (not PostgreSQL enums) for values that will keep growing.
ACCOUNT_TYPES = ("student", "employer", "university")
VERIFICATION = ("none", "pending", "verified", "rejected")
REVIEW_STATES = ("pending", "approved", "rejected")
JOB_KINDS = ("internship", "part_time", "junior", "project")
WORK_MODES = ("office", "remote", "hybrid")
JOB_STATES = ("pending", "approved", "rejected", "closed")
APPLICATION_STATES = ("new", "viewed", "shortlisted", "interview", "offer", "hired", "rejected", "withdrawn")
# who may move an application where (services/applications.py enforces it)
ACTIVE_APPLICATION_STATES = ("new", "viewed", "shortlisted", "interview", "offer")
CONTACT_STATES = ("pending", "accepted", "declined")


def _in(column: str, values: tuple[str, ...], name: str) -> CheckConstraint:
    return CheckConstraint(f"{column} IN ({', '.join(repr(v) for v in values)})", name=name)


class University(Base):
    __tablename__ = "universities"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    short_name: Mapped[str] = mapped_column(String(40))
    city: Mapped[str] = mapped_column(String(60), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # the public profile, edited by the university's approved staff
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    website: Mapped[str] = mapped_column(String(256), default="", server_default="")
    region: Mapped[str] = mapped_column(String(60), default="", server_default="")
    # university panel v2 (2026-11-17): contacts, channels, what it does with companies, official size
    telegram: Mapped[str] = mapped_column(String(128), default="", server_default="")
    social: Mapped[str] = mapped_column(String(256), default="", server_default="")        # Instagram, LinkedIn...
    email: Mapped[str] = mapped_column(String(120), default="", server_default="")
    phone: Mapped[str] = mapped_column(String(20), default="", server_default="")
    address: Mapped[str] = mapped_column(String(200), default="", server_default="")
    founded_year: Mapped[int | None] = mapped_column(Integer)
    students_total: Mapped[int | None] = mapped_column(Integer)      # official headcount: platform coverage %
    cooperation: Mapped[list[str]] = mapped_column(ARRAY(String(24)), default=list, server_default="{}")
    show_as_partner: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # faculties offered in the sign-up form after the university is picked: seeded from the researched
    # catalog (seed_data/faculties.json), then edited by the university's staff or an admin
    faculties: Mapped[list[str]] = mapped_column(ARRAY(String(120)), default=list, server_default="{}")
    logo_file_id: Mapped[int | None] = mapped_column(ForeignKey("submission_files.id", ondelete="SET NULL",
                                                                use_alter=True, name="fk_universities_logo_file"))
    mou_file_id: Mapped[int | None] = mapped_column(ForeignKey("submission_files.id", ondelete="SET NULL",
                                                               use_alter=True, name="fk_universities_mou_file"))


class Company(Base):
    __tablename__ = "companies"
    __table_args__ = (_in("status", REVIEW_STATES, "company_status_valid"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    stir: Mapped[str | None] = mapped_column(String(9), unique=True)     # taxpayer ID, checked by an admin
    industry: Mapped[str] = mapped_column(String(80), default="")
    website: Mapped[str] = mapped_column(String(256), default="")
    city: Mapped[str] = mapped_column(String(60), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    legal_form: Mapped[str] = mapped_column(String(24), default="", server_default="")    # catalog.LEGAL_FORMS
    size: Mapped[str] = mapped_column(String(16), default="", server_default="")          # catalog.COMPANY_SIZES
    telegram: Mapped[str] = mapped_column(String(128), default="", server_default="")
    address: Mapped[str] = mapped_column(String(200), default="", server_default="")
    email: Mapped[str] = mapped_column(String(120), default="", server_default="")
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    review_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # sign-up details asked since 2026-11-17 (older companies have them empty)
    ownership: Mapped[str] = mapped_column(String(16), default="", server_default="")         # catalog.OWNERSHIP
    contact_role: Mapped[str] = mapped_column(String(16), default="", server_default="")      # catalog.CONTACT_ROLES
    cooperation: Mapped[list[str]] = mapped_column(ARRAY(String(16)), default=list, server_default="{}")
    # which students it wants: the job functions students and jobs use (catalog.JOB_FIELDS), and its own words
    # when "other" is picked (2026-11-30; before that a list of the platform's tracks, kept for old rows)
    wanted_fields: Mapped[list[str]] = mapped_column(ARRAY(String(24)), default=list, server_default="{}")
    wanted_other: Mapped[str] = mapped_column(String(120), default="", server_default="")
    wanted_track_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list, server_default="{}")
    show_as_partner: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # files kept like submission files (random name on disk, signed links): the registration certificate or
    # charter, the letter of authority of a representative, and the logo (shown publicly once approved)
    registration_doc_id: Mapped[int | None] = mapped_column(ForeignKey("submission_files.id", ondelete="SET NULL",
                                                                use_alter=True, name="fk_companies_registration_doc"))
    authority_doc_id: Mapped[int | None] = mapped_column(ForeignKey("submission_files.id", ondelete="SET NULL",
                                                                use_alter=True, name="fk_companies_authority_doc"))
    logo_file_id: Mapped[int | None] = mapped_column(ForeignKey("submission_files.id", ondelete="SET NULL",
                                                                use_alter=True, name="fk_companies_logo_file"))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))      # sent (again) for review
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Track(Base):
    __tablename__ = "tracks"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(40), unique=True)
    title: Mapped[str] = mapped_column(String(120))
    icon: Mapped[str] = mapped_column(String(8), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    tasks: Mapped[list["Task"]] = relationship(back_populates="track", order_by="Task.sort_order", lazy="raise")


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        UniqueConstraint("track_id", "sort_order"),
        CheckConstraint("points > 0", name="task_points_positive"),
        CheckConstraint("week > 0", name="task_week_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"), index=True)
    week: Mapped[int] = mapped_column(Integer)
    sort_order: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text)
    proof_hint: Mapped[str] = mapped_column(Text, default="")
    points: Mapped[int] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # "submission": a proof link reviewed by peers; "profile": done inside the app, checked by the system
    kind: Mapped[str] = mapped_column(String(16), default="submission", server_default="submission")
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))  # a mentor's task
    criteria: Mapped[str] = mapped_column(Text, default="", server_default="")   # how the work is judged (people and AI)

    track: Mapped[Track] = relationship(back_populates="tasks", lazy="selectin")
    created_by: Mapped["User | None"] = relationship(foreign_keys=[created_by_id], lazy="selectin")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("points >= 0", name="user_points_nonnegative"),
        CheckConstraint("streak_count >= 0", name="user_streak_nonnegative"),
        Index("ix_users_goals", "goals", postgresql_using="gin"),
        Index("ix_users_track_points", "track_id", "points"),
        Index("ix_users_skills", "skills", postgresql_using="gin"),
        _in("account_type", ACCOUNT_TYPES, "user_account_type_valid"),
        _in("verification", VERIFICATION, "user_verification_valid"),
        CheckConstraint("course IS NULL OR course BETWEEN 1 AND 7", name="user_course_range"),
        CheckConstraint("gpa IS NULL OR (gpa >= 0 AND gpa <= gpa_scale)", name="user_gpa_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)   # None: a website-only account
    email: Mapped[str | None] = mapped_column(String(160), unique=True)          # website sign-in, stored lower-case
    password_hash: Mapped[str] = mapped_column(String(255), default="", server_default="")
    # raised by a password change or reset: every session token made before it stops working (core/security.py)
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")  # temporary one
    # what the bot may send (services/notify.py): {"telegram": false} stops copies, "muted" lists categories
    notify_prefs: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    tg_blocked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))   # the bot could not reach them
    username: Mapped[str | None] = mapped_column(String(64))
    full_name: Mapped[str] = mapped_column(String(128))
    photo_url: Mapped[str | None] = mapped_column(String(512))
    role: Mapped[Role] = mapped_column(_enum(Role, "user_role"), default=Role.student)
    track_id: Mapped[int | None] = mapped_column(ForeignKey("tracks.id", ondelete="SET NULL"))
    university: Mapped[str] = mapped_column(String(120), default="")
    group_name: Mapped[str] = mapped_column(String(40), default="", index=True)
    bio: Mapped[str] = mapped_column(Text, default="")
    name_set_by_user: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    onboarding_nudged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))   # sign-up reminder sent
    headline: Mapped[str] = mapped_column(String(120), default="", server_default="")   # "Iqtisodiyot talabasi | Data Analytics"
    goals: Mapped[list[str]] = mapped_column(ARRAY(String(40)), default=list, server_default="{}")
    github_url: Mapped[str] = mapped_column(String(256), default="")
    linkedin_url: Mapped[str] = mapped_column(String(256), default="")
    points: Mapped[int] = mapped_column(Integer, default=0)
    streak_count: Mapped[int] = mapped_column(Integer, default=0)
    last_active_on: Mapped[date | None] = mapped_column(Date)
    cv_slug: Mapped[str] = mapped_column(String(16), unique=True, default=lambda: secrets.token_urlsafe(8))
    cv_public: Mapped[bool] = mapped_column(Boolean, default=False)
    is_owner: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    account_type: Mapped[str] = mapped_column(String(16), default="student", server_default="student")
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))   # personal-data consent
    consent_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")   # catalog.CONSENT_VERSION
    work_industries: Mapped[list[str]] = mapped_column(ARRAY(String(24)), default=list, server_default="{}")
    job_fields: Mapped[list[str]] = mapped_column(ARRAY(String(24)), default=list, server_default="{}")   # catalog.JOB_FIELDS
    job_title: Mapped[str] = mapped_column(String(120), default="", server_default="")   # an employer's position
    # student career profile (what employers filter on)
    university_id: Mapped[int | None] = mapped_column(ForeignKey("universities.id", ondelete="SET NULL"), index=True)
    faculty: Mapped[str] = mapped_column(String(120), default="", server_default="")
    course: Mapped[int | None] = mapped_column(Integer)
    graduation_year: Mapped[int | None] = mapped_column(Integer)
    gpa: Mapped[float | None] = mapped_column(Float)
    gpa_scale: Mapped[int] = mapped_column(Integer, default=5, server_default="5")
    student_number: Mapped[str] = mapped_column(String(32), default="", server_default="")   # HEMIS ID, private
    skills: Mapped[list[str]] = mapped_column(ARRAY(String(40)), default=list, server_default="{}")
    languages: Mapped[list[str]] = mapped_column(ARRAY(String(40)), default=list, server_default="{}")
    job_types: Mapped[list[str]] = mapped_column(ARRAY(String(16)), default=list, server_default="{}")
    city: Mapped[str] = mapped_column(String(60), default="", server_default="")
    phone: Mapped[str] = mapped_column(String(20), default="", server_default="")
    phone_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")   # shared via Telegram
    show_phone: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")       # visible to peers
    # Telegram @username in the peers list: off until the student switches it on (2026-11-19 live test)
    show_telegram: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    referred_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    open_to_work: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    verification: Mapped[str] = mapped_column(String(16), default="none", server_default="none")
    verified_by: Mapped[str] = mapped_column(String(160), default="", server_default="")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verification_note: Mapped[str] = mapped_column(Text, default="", server_default="")
    # employer and university staff accounts
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"), index=True)
    staff_university_id: Mapped[int | None] = mapped_column(ForeignKey("universities.id", ondelete="SET NULL"))
    staff_status: Mapped[str] = mapped_column(String(16), default="", server_default="")
    staff_position: Mapped[str] = mapped_column(String(120), default="", server_default="")
    # university staff request details (2026-11-17). staff_status: "" / pending / needs_info / approved / rejected;
    # staff_role "lead" approves colleagues of the same university (the first approved person becomes lead)
    staff_role: Mapped[str] = mapped_column(String(12), default="", server_default="")
    staff_department: Mapped[str] = mapped_column(String(120), default="", server_default="")
    staff_work_email: Mapped[str] = mapped_column(String(120), default="", server_default="")
    staff_doc_id: Mapped[int | None] = mapped_column(ForeignKey("submission_files.id", ondelete="SET NULL",
                                                                use_alter=True, name="fk_users_staff_doc"))
    # what else the request said (cooperation, channels, memorandum file...): applied to the university on approval
    staff_extra: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    staff_review_note: Mapped[str] = mapped_column(Text, default="", server_default="")
    staff_reviewed_by: Mapped[str] = mapped_column(String(160), default="", server_default="")
    staff_submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    staff_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    language: Mapped[str] = mapped_column(String(5), default="uz", server_default="uz")         # uz / ru / en
    # the student can hide from the companies' named list; applications still share the profile
    visible_to_employers: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # student panel v2, phase 2 (2026-11-17): an uploaded photo (photo_url then points to it and Telegram no longer
    # overwrites it), a LinkedIn-style cover, and how many portfolio entries the profile has (for completeness)
    avatar_file_id: Mapped[int | None] = mapped_column(ForeignKey("submission_files.id", ondelete="SET NULL",
                                                                  use_alter=True, name="fk_users_avatar_file"))
    cover_file_id: Mapped[int | None] = mapped_column(ForeignKey("submission_files.id", ondelete="SET NULL",
                                                                 use_alter=True, name="fk_users_cover_file"))
    portfolio_n: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    track: Mapped[Track | None] = relationship(lazy="selectin")
    university_ref: Mapped[University | None] = relationship(foreign_keys=[university_id], lazy="selectin")
    company: Mapped[Company | None] = relationship(lazy="selectin")
    staff_university: Mapped[University | None] = relationship(foreign_keys=[staff_university_id], lazy="selectin")


class Submission(Base):
    __tablename__ = "submissions"
    __table_args__ = (
        UniqueConstraint("user_id", "task_id"),
        CheckConstraint("points_awarded >= 0", name="submission_points_nonnegative"),
        CheckConstraint("round >= 1", name="submission_round_positive"),
        Index("ix_submissions_status_task", "status", "task_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    proof_url: Mapped[str] = mapped_column(String(512))
    note: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[Status] = mapped_column(_enum(Status, "submission_status"), default=Status.pending)
    round: Mapped[int] = mapped_column(Integer, default=1)
    points_awarded: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # AI first pass for the current round: "" (off), checking, done, unsure (left to people), failed
    ai_state: Mapped[str] = mapped_column(String(16), default="", server_default="")
    ai_note: Mapped[str] = mapped_column(Text, default="", server_default="")    # the AI's remark when unsure

    task: Mapped[Task] = relationship(lazy="selectin")
    user: Mapped[User] = relationship(lazy="selectin")
    reviews: Mapped[list["Review"]] = relationship(back_populates="submission", lazy="selectin",
                                                   order_by="Review.created_at", cascade="all, delete-orphan")
    files: Mapped[list["SubmissionFile"]] = relationship(back_populates="submission", lazy="selectin",
                                                         order_by="SubmissionFile.id", cascade="all, delete-orphan")

    @property
    def current_reviews(self) -> list["Review"]:
        return [r for r in self.reviews if r.round == self.round]

    @property
    def current_files(self) -> list["SubmissionFile"]:
        return [f for f in self.files if f.round == self.round]


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (UniqueConstraint("submission_id", "reviewer_id", "round"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("submissions.id", ondelete="CASCADE"), index=True)
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)  # empty: AI
    round: Mapped[int] = mapped_column(Integer)
    kind: Mapped[ReviewKind] = mapped_column(_enum(ReviewKind, "review_kind"))
    approved: Mapped[bool] = mapped_column(Boolean)
    comment: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    submission: Mapped[Submission] = relationship(back_populates="reviews", lazy="raise")
    reviewer: Mapped[User | None] = relationship(lazy="selectin")

    @property
    def reviewer_name(self) -> str:
        return self.reviewer.full_name if self.reviewer else AI_REVIEWER_NAME


class SubmissionFile(Base):
    """A file attached to a submission (Excel, PDF, screenshot...). Uploaded first, attached on submit."""
    __tablename__ = "submission_files"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    submission_id: Mapped[int | None] = mapped_column(ForeignKey("submissions.id", ondelete="CASCADE"), index=True)
    round: Mapped[int] = mapped_column(Integer, default=1)
    filename: Mapped[str] = mapped_column(String(200))
    stored_name: Mapped[str] = mapped_column(String(64), unique=True)       # random name on disk
    mime: Mapped[str] = mapped_column(String(120))
    size: Mapped[int] = mapped_column(Integer)
    # kept on the profile (photo, cover, portfolio): not a pending upload waiting for a submission
    kept: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    submission: Mapped[Submission | None] = relationship(back_populates="files", lazy="raise")


class AssistantMessage(Base):
    """One turn of a person's Careerup AI conversation. Readable by that person and admins only."""
    __tablename__ = "assistant_messages"
    __table_args__ = (CheckConstraint("role IN ('user', 'model')", name="assistant_role_valid"),
                      Index("ix_assistant_messages_user_id_id", "user_id", "id"))

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(8))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TaskQuestion(Base):
    """A student's question about a task. Answers are visible to everyone on the track, like a FAQ."""
    __tablename__ = "task_questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text, default="")
    answered_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    task: Mapped[Task] = relationship(lazy="selectin")
    user: Mapped[User] = relationship(foreign_keys=[user_id], lazy="selectin")
    answered_by: Mapped[User | None] = relationship(foreign_keys=[answered_by_id], lazy="selectin")


class AppSetting(Base):
    """Encrypted operator settings pasted in the admin page (bot token, later AI keys)."""
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    ciphertext: Mapped[str] = mapped_column(Text)
    hint: Mapped[str] = mapped_column(String(64))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class AppConfig(Base):
    """Plain (non-secret) settings the owner can change, such as the review rules."""
    __tablename__ = "app_config"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class AuditLog(Base):
    """Every management action, so admins are accountable for what they change."""
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str] = mapped_column(String(160))
    action: Mapped[str] = mapped_column(String(60))
    target: Mapped[str] = mapped_column(String(200), default="")
    details: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class Announcement(Base):
    __tablename__ = "announcements"

    id: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    audience: Mapped[str] = mapped_column(String(200))
    created_by: Mapped[str] = mapped_column(String(160))
    total: Mapped[int] = mapped_column(Integer, default=0)
    sent: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    in_app: Mapped[int] = mapped_column(Integer, default=0, server_default="0")    # bell copies (everyone in the audience)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Job(Base):
    """Early-career only: internships, part-time, junior roles and paid projects."""
    __tablename__ = "jobs"
    __table_args__ = (
        _in("kind", JOB_KINDS, "job_kind_valid"),
        _in("work_mode", WORK_MODES, "job_work_mode_valid"),
        _in("status", JOB_STATES, "job_status_valid"),
        CheckConstraint("salary_from IS NULL OR salary_from >= 0", name="job_salary_nonnegative"),
        CheckConstraint("salary_to IS NULL OR salary_from IS NULL OR salary_to >= salary_from", name="job_salary_order"),
        Index("ix_jobs_status_created", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(16))
    work_mode: Mapped[str] = mapped_column(String(16), default="office")
    city: Mapped[str] = mapped_column(String(60), default="")
    is_paid: Mapped[bool] = mapped_column(Boolean, default=True)
    salary_from: Mapped[int | None] = mapped_column(Integer)          # so'm per month
    salary_to: Mapped[int | None] = mapped_column(Integer)
    hours_per_week: Mapped[int | None] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(Text)
    requirements: Mapped[str] = mapped_column(Text, default="")
    skills: Mapped[list[str]] = mapped_column(ARRAY(String(40)), default=list, server_default="{}")
    track_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list, server_default="{}")
    job_fields: Mapped[list[str]] = mapped_column(ARRAY(String(24)), default=list, server_default="{}")   # catalog.JOB_FIELDS
    counts_as_practice: Mapped[bool] = mapped_column(Boolean, default=False)   # usable as malakaviy amaliyot
    deadline: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    review_note: Mapped[str] = mapped_column(Text, default="")
    views: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    company: Mapped[Company] = relationship(lazy="selectin")


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (UniqueConstraint("job_id", "user_id"), _in("status", APPLICATION_STATES, "application_status_valid"))

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="new")
    employer_note: Mapped[str] = mapped_column(Text, default="")
    interview_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    interview_place: Mapped[str] = mapped_column(String(300), default="", server_default="")   # address or call link
    interview_reminded_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))   # the time reminded about
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    job: Mapped[Job] = relationship(lazy="selectin")
    user: Mapped[User] = relationship(lazy="selectin")


class SavedJob(Base):
    """A vacancy a student bookmarked (the heart on the job card)."""
    __tablename__ = "saved_jobs"
    __table_args__ = (UniqueConstraint("user_id", "job_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ApplicationEvent(Base):
    """Every status change of an application, so the history (and the hiring statistics) can be trusted."""
    __tablename__ = "application_events"
    __table_args__ = (_in("actor", ("student", "employer", "admin", "system"), "application_event_actor_valid"),
                      Index("ix_application_events_application_id", "application_id", "id"))

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    from_status: Mapped[str] = mapped_column(String(16), default="")       # "" for the first submission
    to_status: Mapped[str] = mapped_column(String(16))
    actor: Mapped[str] = mapped_column(String(8))
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


OUTCOME_KINDS = ("full_time", "part_time", "internship", "dual_education")
OUTCOME_SOURCES = ("application", "self")


class EmploymentOutcome(Base):
    """Where a student works or interns. University statistics count only confirmed outcomes
    (a hire on the platform, or one the company or the university confirmed); what a student only
    reported is shown apart. `university_id` is the student's university when it was recorded."""
    __tablename__ = "employment_outcomes"
    __table_args__ = (_in("kind", OUTCOME_KINDS, "outcome_kind_valid"),
                      _in("source", OUTCOME_SOURCES, "outcome_source_valid"),
                      UniqueConstraint("application_id"))

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    university_id: Mapped[int | None] = mapped_column(ForeignKey("universities.id", ondelete="SET NULL"), index=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"))
    company_name: Mapped[str] = mapped_column(String(160))
    position: Mapped[str] = mapped_column(String(160), default="")
    kind: Mapped[str] = mapped_column(String(16))
    started_on: Mapped[date | None] = mapped_column(Date)
    ended_on: Mapped[date | None] = mapped_column(Date)                 # empty: still there (profile "Tajriba")
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    source: Mapped[str] = mapped_column(String(12))
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id", ondelete="SET NULL"))
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    confirmed_by: Mapped[str] = mapped_column(String(12), default="")          # company / university
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    student: Mapped[User] = relationship(lazy="selectin")


PORTFOLIO_KINDS = ("project", "certificate")


class PortfolioItem(Base):
    """A project or a certificate the student adds to the profile (student panel v2). Self-declared: shown with an
    "o'zi kiritgan" label, unlike work verified on the platform, which the portfolio adds on its own."""
    __tablename__ = "portfolio_items"
    __table_args__ = (_in("kind", PORTFOLIO_KINDS, "portfolio_kind_valid"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    title: Mapped[str] = mapped_column(String(160))
    org: Mapped[str] = mapped_column(String(160), default="")              # project: where / for whom; certificate: issuer
    date_from: Mapped[date | None] = mapped_column(Date)                    # project start / certificate issue date
    date_to: Mapped[date | None] = mapped_column(Date)                      # project end / certificate expiry
    description: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str] = mapped_column(String(512), default="")
    credential_id: Mapped[str] = mapped_column(String(120), default="")
    skills: Mapped[list[str]] = mapped_column(ARRAY(String(40)), default=list, server_default="{}")
    cover_file_id: Mapped[int | None] = mapped_column(ForeignKey("submission_files.id", ondelete="SET NULL"))
    file_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list, server_default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Partnership(Base):
    """A company and a university agreeing to work together (internships, tasks, hiring)."""
    __tablename__ = "partnerships"
    __table_args__ = (UniqueConstraint("company_id", "university_id"),
                      _in("status", ("pending", "accepted", "rejected"), "partnership_status_valid"),
                      _in("initiated_by", ("company", "university"), "partnership_initiator_valid"))

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    university_id: Mapped[int] = mapped_column(ForeignKey("universities.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    initiated_by: Mapped[str] = mapped_column(String(10))
    message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    company: Mapped[Company] = relationship(lazy="selectin")
    university: Mapped[University] = relationship(lazy="selectin")


class JobRecommendation(Base):
    """A university pointing its students to a vacancy (they get a notice; "Universitetim" lists it)."""
    __tablename__ = "job_recommendations"
    __table_args__ = (UniqueConstraint("university_id", "job_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    university_id: Mapped[int] = mapped_column(ForeignKey("universities.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    note: Mapped[str] = mapped_column(String(500), default="")
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    job: Mapped[Job] = relationship(lazy="selectin")


class Notification(Base):
    """The in-app inbox. Telegram is an extra channel; people who signed up on the website rely on this.
    `kind` + `params` let the app show the message in the reader's language; `text` is the Uzbek fallback."""
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_id_id", "user_id", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(40))
    text: Mapped[str] = mapped_column(Text)
    link: Mapped[str] = mapped_column(String(200), default="")               # an in-app path such as /talaba/arizalar
    params: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    # notices of one thread (a chat, a task's new entries) collapse into one unread row (services/inbox.py)
    group_key: Mapped[str] = mapped_column(String(60), default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ContactRequest(Base):
    """An employer asks to see an anonymous student's identity; the student decides."""
    __tablename__ = "contact_requests"
    __table_args__ = (UniqueConstraint("company_id", "student_id"), _in("status", CONTACT_STATES, "contact_status_valid"))

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    employer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    company: Mapped[Company] = relationship(lazy="selectin")
    student: Mapped[User] = relationship(foreign_keys=[student_id], lazy="selectin")
    job: Mapped[Job | None] = relationship(lazy="selectin")


# owner: everything; admin: everything but owner-only settings; moderator: checks and moderation;
# analyst: reads the numbers (api/deps.py enforces it)
ADMIN_ROLES = ("owner", "admin", "moderator", "analyst")
COMPLAINT_TARGETS = ("job", "company", "task", "user")


class Complaint(Base):
    """Someone reports a vacancy, company, task or person; an admin resolves or dismisses it."""
    __tablename__ = "complaints"
    __table_args__ = (_in("target_kind", COMPLAINT_TARGETS, "complaint_target_valid"),
                      _in("status", ("open", "resolved", "dismissed"), "complaint_status_valid"),
                      Index("ix_complaints_status_created", "status", "created_at"))

    id: Mapped[int] = mapped_column(primary_key=True)
    reporter_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    target_kind: Mapped[str] = mapped_column(String(10))
    target_id: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(40))
    text: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(10), default="open")
    admin_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    reporter: Mapped[User | None] = relationship(lazy="selectin")


class RankingSnapshot(Base):
    """A published university ranking: the period, the method settings and the rows as they were."""
    __tablename__ = "ranking_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True)
    period: Mapped[str] = mapped_column(String(60))
    config: Mapped[dict] = mapped_column(JSONB, default=dict)
    rows: Mapped[list] = mapped_column(JSONB, default=list)
    published_by: Mapped[str] = mapped_column(String(160), default="")
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AdminAccount(Base):
    """A person who manages CareerFlow on the admin website. Not a Telegram user."""
    __tablename__ = "admin_accounts"
    __table_args__ = (_in("role", ADMIN_ROLES, "admin_role_valid"),
                      _in("status", ("pending", "active", "disabled"), "admin_status_valid"))

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(16), default="admin")
    # what the owner switched on for this account (services/admin_access.py); null = the role's defaults
    permissions: Mapped[list[str] | None] = mapped_column(JSONB)
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)   # linked in "Profilim": bot copies of the bell
    # set by a temporary password from the owner (or manage.py): the admin site stays closed until it is replaced
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    status: Mapped[str] = mapped_column(String(16), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AdminNotification(Base):
    """The admin website's bell. Who gets a notice depends on the permissions the owner switched on
    (services/admin_inbox.py); `link` is an admin page id such as "queue" or "complaints"."""
    __tablename__ = "admin_notifications"
    __table_args__ = (Index("ix_admin_notifications_account_id_id", "account_id", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("admin_accounts.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(40))
    text: Mapped[str] = mapped_column(Text)
    link: Mapped[str] = mapped_column(String(60), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PasswordReset(Base):
    """A one-time password reset sent through the bot: a 6-digit code for the website form and a link.
    Only hashes are stored; services/password_reset.py decides how long it lives."""
    __tablename__ = "password_resets"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PasswordRequest(Base):
    """Someone without Telegram forgot a password and asks the owner (user accounts) or an admin account forgot
    its own. The owner checks who it is, by phone, before handing over a temporary password."""
    __tablename__ = "password_requests"
    __table_args__ = (_in("kind", ("user", "admin"), "password_request_kind_valid"),
                      _in("status", ("open", "done", "closed"), "password_request_status_valid"))

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(8), default="user")
    email: Mapped[str] = mapped_column(String(254))
    full_name: Mapped[str] = mapped_column(String(128), default="")
    phone: Mapped[str] = mapped_column(String(20), default="")
    note: Mapped[str] = mapped_column(Text, default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    admin_account_id: Mapped[int | None] = mapped_column(ForeignKey("admin_accounts.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(8), default="open")
    handled_by: Mapped[str] = mapped_column(String(160), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    handled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Group(Base):
    """A chat space inside CareerFlow. Official groups (the whole community, one per track) are open;
    groups people create themselves are private: invisible to others, joined only with the invite code."""
    __tablename__ = "groups"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(String(300), default="")
    is_private: Mapped[bool] = mapped_column(Boolean, default=True)
    is_official: Mapped[bool] = mapped_column(Boolean, default=False)
    auto_join_all: Mapped[bool] = mapped_column(Boolean, default=False)     # the whole-community group
    track_id: Mapped[int | None] = mapped_column(ForeignKey("tracks.id", ondelete="SET NULL"))  # track members auto-join
    invite_code: Mapped[str] = mapped_column(String(16), unique=True, default=lambda: secrets.token_urlsafe(9))
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class GroupMember(Base):
    __tablename__ = "group_members"
    __table_args__ = (UniqueConstraint("group_id", "user_id"), _in("role", ("owner", "member"), "group_member_role_valid"))

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(16), default="member")
    last_read_id: Mapped[int] = mapped_column(Integer, default=0)
    last_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped[User] = relationship(lazy="selectin")


class GroupMessage(Base):
    __tablename__ = "group_messages"
    __table_args__ = (Index("ix_group_messages_group_id_id", "group_id", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User | None] = relationship(lazy="selectin")


TASK_AUDIENCES = ("all", "track", "fields", "university", "selected")


class Challenge(Base):
    """A time-boxed contest a mentor runs, or a task a company gives students (company_id set):
    students submit work, the author scores it and names winners."""
    __tablename__ = "challenges"
    __table_args__ = (CheckConstraint("points >= 0", name="challenge_points_nonnegative"),
                      CheckConstraint("ends_at > starts_at", name="challenge_dates_order"))

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text)
    track_id: Mapped[int | None] = mapped_column(ForeignKey("tracks.id", ondelete="SET NULL"))   # None: everyone
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    prize: Mapped[str] = mapped_column(String(300), default="")
    points: Mapped[int] = mapped_column(Integer, default=20)          # for every accepted entry
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False)
    # company tasks: who may see and enter it (mentor challenges use track_id only)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    audience: Mapped[str] = mapped_column(String(12), default="all", server_default="all")      # TASK_AUDIENCES
    university_id: Mapped[int | None] = mapped_column(ForeignKey("universities.id", ondelete="SET NULL"))
    invited_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list, server_default="{}")
    # audience "fields" (2026-11-19): students with any of these job functions (catalog.JOB_FIELDS)
    job_fields: Mapped[list[str]] = mapped_column(ARRAY(String(24)), default=list, server_default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    deadline_reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))   # services/reminders.py

    track: Mapped[Track | None] = relationship(lazy="selectin")
    created_by: Mapped[User | None] = relationship(lazy="selectin")
    company: Mapped[Company | None] = relationship(lazy="selectin")


class ChallengeEntry(Base):
    __tablename__ = "challenge_entries"
    __table_args__ = (UniqueConstraint("challenge_id", "user_id"),
                      _in("status", ("submitted", "accepted", "rejected"), "challenge_entry_status_valid"),
                      CheckConstraint("place IS NULL OR place BETWEEN 1 AND 3", name="challenge_entry_place_range"),
                      CheckConstraint("score IS NULL OR score BETWEEN 0 AND 100", name="challenge_entry_score_range"))

    id: Mapped[int] = mapped_column(primary_key=True)
    challenge_id: Mapped[int] = mapped_column(ForeignKey("challenges.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    proof_url: Mapped[str] = mapped_column(String(512))
    note: Mapped[str] = mapped_column(Text, default="")
    # student panel v2, phase 3: files with the work (kept like profile files, opened with /media links)
    file_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list, server_default="{}")
    status: Mapped[str] = mapped_column(String(16), default="submitted")
    score: Mapped[int | None] = mapped_column(Integer)
    place: Mapped[int | None] = mapped_column(Integer)
    comment: Mapped[str] = mapped_column(Text, default="")
    points_awarded: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    challenge: Mapped[Challenge] = relationship(lazy="selectin")
    user: Mapped[User] = relationship(lazy="selectin")


# --------------------------------------------------------------------------- company tests and surveys

TEST_STATES = ("draft", "pending", "approved", "rejected", "closed")
TEST_AUDIENCES = ("all", "tracks", "fields", "applicants")
QUESTION_KINDS = ("single", "multi", "text")
ATTEMPT_STATES = ("in_progress", "submitted", "graded")


class CompanyTest(Base):
    """A test or survey a company gives students. Shown to students only after an admin approves it."""
    __tablename__ = "company_tests"
    __table_args__ = (
        _in("status", TEST_STATES, "company_test_status_valid"),
        _in("audience", TEST_AUDIENCES, "company_test_audience_valid"),
        CheckConstraint("time_limit_min IS NULL OR time_limit_min BETWEEN 1 AND 300", name="company_test_time_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    audience: Mapped[str] = mapped_column(String(16), default="all")
    track_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list, server_default="{}")
    job_fields: Mapped[list[str]] = mapped_column(ARRAY(String(24)), default=list, server_default="{}")   # audience "fields"
    deadline: Mapped[date | None] = mapped_column(Date)
    time_limit_min: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="draft", index=True)
    review_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    deadline_reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))   # services/reminders.py

    company: Mapped[Company] = relationship(lazy="selectin")
    job: Mapped[Job | None] = relationship(lazy="selectin")
    questions: Mapped[list["TestQuestion"]] = relationship(order_by="TestQuestion.sort_order", lazy="selectin",
                                                           cascade="all, delete-orphan")


class TestQuestion(Base):
    """single/multi: options with the indexes of the right ones; text: a written answer the company scores.
    A question worth 0 points with no right answer is a plain survey question."""
    __test__ = False                     # not a pytest test class
    __tablename__ = "test_questions"
    __table_args__ = (_in("kind", QUESTION_KINDS, "test_question_kind_valid"),
                      CheckConstraint("points BETWEEN 0 AND 100", name="test_question_points_range"))

    id: Mapped[int] = mapped_column(primary_key=True)
    test_id: Mapped[int] = mapped_column(ForeignKey("company_tests.id", ondelete="CASCADE"), index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    kind: Mapped[str] = mapped_column(String(8))
    text: Mapped[str] = mapped_column(Text)
    options: Mapped[list[str]] = mapped_column(ARRAY(String(300)), default=list, server_default="{}")
    correct: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list, server_default="{}")
    points: Mapped[int] = mapped_column(Integer, default=0)


class TestAttempt(Base):
    """One student's single go at a test. answers: [{question_id, choice: [int], text, points, comment}]."""
    __test__ = False
    __tablename__ = "test_attempts"
    __table_args__ = (UniqueConstraint("test_id", "user_id"),
                      _in("status", ATTEMPT_STATES, "test_attempt_status_valid"))

    id: Mapped[int] = mapped_column(primary_key=True)
    test_id: Mapped[int] = mapped_column(ForeignKey("company_tests.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="in_progress")
    answers: Mapped[list[dict]] = mapped_column(JSONB, default=list, server_default="[]")
    score: Mapped[float] = mapped_column(Float, default=0)
    max_score: Mapped[int] = mapped_column(Integer, default=0)
    late: Mapped[bool] = mapped_column(Boolean, default=False)
    feedback: Mapped[str] = mapped_column(Text, default="")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    graded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    test: Mapped[CompanyTest] = relationship(lazy="selectin")
    user: Mapped[User] = relationship(lazy="selectin")


class LoginRequest(Base):
    """Signing in on the website through the bot, or tying a website account to a Telegram account.
    The website shows a t.me link carrying `code`; the person confirms in the bot; the website polls."""
    __tablename__ = "login_requests"
    __table_args__ = (_in("status", ("pending", "claimed", "confirmed", "rejected", "conflict", "used"), "login_request_status_valid"),
                      _in("purpose", ("login", "link", "admin"), "login_request_purpose_valid"))

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    purpose: Mapped[str] = mapped_column(String(8), default="login")
    link_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))   # purpose=link
    link_admin_id: Mapped[int | None] = mapped_column(ForeignKey("admin_accounts.id", ondelete="CASCADE"))   # purpose=admin
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, index=True)     # who opened the link in the bot
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))        # the result
    status: Mapped[str] = mapped_column(String(12), default="pending")
    note: Mapped[str] = mapped_column(Text, default="")
    pin: Mapped[str] = mapped_column(String(6), default="", server_default="")        # shown in the bot, typed on the site
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    tg_username: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# --------------------------------------------------------------------------- university panel v2 (2026-11-17)

EVENT_KINDS = ("career_day", "job_fair", "hackathon", "workshop", "open_day", "meetup", "other")
EVENT_STATES = ("published", "cancelled")


ANNOUNCEMENT_CHANNELS = ("students", "companies", "public")
ANNOUNCEMENT_CATEGORIES = ("news", "career", "internship", "event", "scholarship", "other")


class UniversityAnnouncement(Base):
    """A career centre's announcement, with photos: to its own students (all, or by faculty / course / group),
    to its partner companies, and/or on its public page. Students and companies get it in their inbox."""
    __tablename__ = "university_announcements"

    id: Mapped[int] = mapped_column(primary_key=True)
    university_id: Mapped[int] = mapped_column(ForeignKey("universities.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(160), default="")
    text: Mapped[str] = mapped_column(Text)
    link: Mapped[str] = mapped_column(String(256), default="", server_default="")
    audience: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")     # the filters used
    recipients: Mapped[int] = mapped_column(Integer, default=0)
    channels: Mapped[list[str]] = mapped_column(ARRAY(String(12)), default=lambda: ["students"], server_default="{students}")
    category: Mapped[str] = mapped_column(String(16), default="news", server_default="news")
    photo_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list, server_default="{}")   # submission_files
    company_recipients: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    status: Mapped[str] = mapped_column(String(12), default="published", server_default="published")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    author: Mapped[User | None] = relationship(lazy="selectin")
    university: Mapped[University] = relationship(lazy="selectin")


class UniversityEvent(Base):
    """A career day, job fair, hackathon... organised by a university for its students (they sign up in the app)."""
    __tablename__ = "university_events"
    __table_args__ = (_in("kind", EVENT_KINDS, "university_event_kind_valid"),
                      _in("status", EVENT_STATES, "university_event_status_valid"))

    id: Mapped[int] = mapped_column(primary_key=True)
    # one organiser: a university (its own students) or, since student panel v2, a company (open to all students)
    university_id: Mapped[int | None] = mapped_column(ForeignKey("universities.id", ondelete="CASCADE"), index=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(16), default="career_day")
    description: Mapped[str] = mapped_column(Text, default="")
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    location: Mapped[str] = mapped_column(String(200), default="")
    online_url: Mapped[str] = mapped_column(String(256), default="")
    capacity: Mapped[int | None] = mapped_column(Integer)
    companies: Mapped[str] = mapped_column(String(300), default="")          # partner companies taking part
    audience: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")   # faculty / course limits
    status: Mapped[str] = mapped_column(String(12), default="published")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    university: Mapped[University | None] = relationship(lazy="selectin")
    company: Mapped[Company | None] = relationship(lazy="selectin")


class EventRegistration(Base):
    __tablename__ = "event_registrations"
    __table_args__ = (UniqueConstraint("event_id", "user_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("university_events.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    attended: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped[User] = relationship(lazy="selectin")


# --------------------------------------------------------------------------- company ↔ student messages (student panel v2)

class Conversation(Base):
    """One thread between a company and a student. Opened only after the student applied to the company or
    accepted its contact request; the student can close it, after which the company cannot write."""
    __tablename__ = "conversations"
    __table_args__ = (UniqueConstraint("company_id", "student_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    student_unread: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    company_unread: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    closed_by_student: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    company: Mapped[Company] = relationship(lazy="selectin")
    student: Mapped[User] = relationship(lazy="selectin")


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (_in("side", ("company", "student"), "chat_message_side_valid"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    sender_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    side: Mapped[str] = mapped_column(String(8))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

    sender: Mapped[User | None] = relationship(lazy="selectin")


# --------------------------------------------------------------------------- the public website (managed in admin)

class SiteMedia(Base):
    """An image an admin uploaded for the public website: a partner logo, a team photo or a page photo.
    Public by design (served at /api/v1/public/site/media/{id}); PNG, JPG or WEBP only, never SVG."""
    __tablename__ = "site_media"

    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(200))
    stored_name: Mapped[str] = mapped_column(String(64), unique=True)       # random name on disk
    mime: Mapped[str] = mapped_column(String(40))
    size: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SitePartner(Base):
    """A company or university in the moving "they trust us" strip on the home page. It can point to a
    company or university on the platform (its logo is used) or stand alone with an uploaded logo."""
    __tablename__ = "site_partners"
    __table_args__ = (_in("kind", ("company", "university"), "site_partner_kind_valid"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(160))
    website: Mapped[str | None] = mapped_column(String(300))
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"))
    university_id: Mapped[int | None] = mapped_column(ForeignKey("universities.id", ondelete="SET NULL"))
    logo_media_id: Mapped[int | None] = mapped_column(ForeignKey("site_media.id", ondelete="SET NULL"))
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    is_visible: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    company: Mapped[Company | None] = relationship(lazy="selectin")
    university: Mapped[University | None] = relationship(lazy="selectin")


class TeamMember(Base):
    """A person on the "About us" page. The role is written in each language (uz is required)."""
    __tablename__ = "team_members"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(120))
    role_ru: Mapped[str] = mapped_column(String(120), default="", server_default="")
    role_en: Mapped[str] = mapped_column(String(120), default="", server_default="")
    link: Mapped[str | None] = mapped_column(String(300))
    photo_media_id: Mapped[int | None] = mapped_column(ForeignKey("site_media.id", ondelete="SET NULL"))
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    is_visible: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# --------------------------------------------------------------------------- the posts feed ("Lenta", docs/12-talaba-postlar.md)

POST_AUTHOR_KINDS = ("student", "company", "university")
POST_KINDS = ("experience", "project", "achievement", "event", "question", "news")
POST_VISIBILITY = ("all", "university")
POST_STATES = ("visible", "hidden", "removed")          # hidden: by reports or an admin; removed: by its author
REACTION_KINDS = ("like", "congrats")
REPORT_REASONS = ("spam", "offensive", "false", "private", "other")


class Post(Base):
    """A post in the feed (api/feed.py). Students post most; approved companies and university staff post too.
    university_id: the university for a university post, the student's university at posting time for a student
    post (the "university" scope and the "only my university" visibility use it). Three reports from different
    people hide a post until an admin decides. Images are kept submission files shown through signed /media links."""
    __tablename__ = "posts"
    __table_args__ = (
        _in("author_kind", POST_AUTHOR_KINDS, "post_author_kind_valid"),
        _in("kind", POST_KINDS, "post_kind_valid"),
        _in("visibility", POST_VISIBILITY, "post_visibility_valid"),
        _in("status", POST_STATES, "post_status_valid"),
        CheckConstraint("cardinality(media_ids) <= 4", name="post_media_max"),
        Index("ix_posts_author_id_id", "author_id", "id"),
        Index("ix_posts_university_id_id", "university_id", "id"),
        Index("ix_posts_media_ids", "media_ids", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    author_kind: Mapped[str] = mapped_column(String(12))
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"))
    university_id: Mapped[int | None] = mapped_column(ForeignKey("universities.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(16))
    text: Mapped[str] = mapped_column(Text, default="", server_default="")
    media_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list, server_default="{}")
    visibility: Mapped[str] = mapped_column(String(12), default="all", server_default="all")
    status: Mapped[str] = mapped_column(String(12), default="visible", server_default="visible", index=True)
    # counters change in SQL (UPDATE ... SET n = n + 1): two people reacting at once must both count
    like_n: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    congrats_n: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    comments_n: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    reports_open: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    hidden_note: Mapped[str] = mapped_column(Text, default="", server_default="")      # the admin's reason
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PostReaction(Base):
    """One reaction per person and post ("Yoqdi" or "Tabriklayman"); picking the other one switches it."""
    __tablename__ = "post_reactions"
    __table_args__ = (_in("kind", REACTION_KINDS, "post_reaction_kind_valid"),)

    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    kind: Mapped[str] = mapped_column(String(12))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PostComment(Base):
    """A comment, one level deep: a reply to a reply is attached to the top-level comment."""
    __tablename__ = "post_comments"
    __table_args__ = (
        _in("status", POST_STATES, "post_comment_status_valid"),
        CheckConstraint("char_length(text) <= 1000", name="post_comment_text_len"),
        Index("ix_post_comments_post_id_id", "post_id", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("post_comments.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), default="visible", server_default="visible")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PostReport(Base):
    """A report on a post or a comment (exactly one of the two); one per person and target."""
    __tablename__ = "post_reports"
    __table_args__ = (
        UniqueConstraint("reporter_id", "post_id"),
        UniqueConstraint("reporter_id", "comment_id"),
        _in("reason", REPORT_REASONS, "post_report_reason_valid"),
        _in("status", ("open", "resolved"), "post_report_status_valid"),
        CheckConstraint("(post_id IS NULL) <> (comment_id IS NULL)", name="post_report_one_target"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int | None] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), index=True)
    comment_id: Mapped[int | None] = mapped_column(ForeignKey("post_comments.id", ondelete="CASCADE"), index=True)
    reporter_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    reason: Mapped[str] = mapped_column(String(12))
    note: Mapped[str] = mapped_column(String(500), default="", server_default="")
    status: Mapped[str] = mapped_column(String(10), default="open", server_default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# --------------------------------------------------------------------------- competitions, teams (docs/13-musobaqalar.md)

from sqlalchemy import text as _sql  # noqa: E402  (kept with the tables that use it)

TEAM_KINDS = ("persistent", "one_time")
COMPETITION_ORGANIZERS = ("company", "university", "platform")
COMPETITION_MODES = ("individual", "team")
COMPETITION_TEAM_KINDS = ("any", "persistent", "one_time")
COMPETITION_AUDIENCES = ("all", "fields", "university")
COMPETITION_STATES = ("draft", "published", "results", "archived")
ENTRY_STATES = ("registered", "eliminated", "withdrawn", "finished")


class Competition(Base):
    """An individual or team contest a company, a university or the platform (admin) runs, in 1–5 stages.
    university_id: the organizer university for a university's competition, else the audience university."""
    __tablename__ = "competitions"
    __table_args__ = (
        _in("organizer_kind", COMPETITION_ORGANIZERS, "competition_organizer_valid"),
        _in("mode", COMPETITION_MODES, "competition_mode_valid"),
        _in("team_kind", COMPETITION_TEAM_KINDS, "competition_team_kind_valid"),
        _in("audience", COMPETITION_AUDIENCES, "competition_audience_valid"),
        _in("status", COMPETITION_STATES, "competition_status_valid"),
        CheckConstraint("team_min >= 1 AND team_max >= team_min AND team_max <= 10", name="competition_team_size"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organizer_kind: Mapped[str] = mapped_column(String(12))
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    university_id: Mapped[int | None] = mapped_column(ForeignKey("universities.id", ondelete="SET NULL"), index=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_by_admin: Mapped[str] = mapped_column(String(160), default="", server_default="")
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    prize: Mapped[str] = mapped_column(String(300), default="", server_default="")
    mode: Mapped[str] = mapped_column(String(12), default="individual")
    team_kind: Mapped[str] = mapped_column(String(12), default="any", server_default="any")
    team_min: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    team_max: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    audience: Mapped[str] = mapped_column(String(12), default="all", server_default="all")
    job_fields: Mapped[list[str]] = mapped_column(ARRAY(String(24)), default=list, server_default="{}")
    registration_ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))        # the first stage's start
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))          # the last stage's end
    place_points: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=lambda: [50, 30, 20],
                                                    server_default="{50,30,20}")
    status: Mapped[str] = mapped_column(String(12), default="draft", server_default="draft", index=True)
    hidden: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")     # by an admin
    results_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    company: Mapped[Company | None] = relationship(lazy="selectin")
    university: Mapped[University | None] = relationship(lazy="selectin")
    stages: Mapped[list["CompetitionStage"]] = relationship(order_by="CompetitionStage.position", lazy="selectin",
                                                            cascade="all, delete-orphan")


class CompetitionStage(Base):
    __tablename__ = "competition_stages"
    __table_args__ = (UniqueConstraint("competition_id", "position"),
                      CheckConstraint("ends_at > starts_at", name="competition_stage_dates_order"),
                      CheckConstraint("advance_count IS NULL OR advance_count >= 1", name="competition_stage_advance"))

    id: Mapped[int] = mapped_column(primary_key=True)
    competition_id: Mapped[int] = mapped_column(ForeignKey("competitions.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)                     # 1, 2, 3...: "order" in the API
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    advance_count: Mapped[int | None] = mapped_column(Integer)         # how many go on to the next stage
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Team(Base):
    """A student team: persistent (season points, teammates can change) or one-time (made for one competition).
    Joined instantly with the 6-character invite code; the captain removes members and renews the code."""
    __tablename__ = "teams"
    __table_args__ = (_in("kind", TEAM_KINDS, "team_kind_valid"),
                      CheckConstraint("size_max BETWEEN 1 AND 10", name="team_size_max_range"),
                      CheckConstraint("points >= 0 AND wins >= 0", name="team_points_nonnegative"))

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    kind: Mapped[str] = mapped_column(String(12))
    competition_id: Mapped[int | None] = mapped_column(ForeignKey("competitions.id", ondelete="SET NULL"), index=True)
    captain_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    invite_code: Mapped[str] = mapped_column(String(8), unique=True)
    size_max: Mapped[int] = mapped_column(Integer, default=5)
    description: Mapped[str] = mapped_column(String(500), default="", server_default="")
    points: Mapped[int] = mapped_column(Integer, default=0, server_default="0")              # season points
    wins: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    competition: Mapped[Competition | None] = relationship(lazy="selectin")


class TeamMembership(Base):
    """A person in a team (the "team_members" table is the About page). left_at set: a former member."""
    __tablename__ = "team_memberships"
    __table_args__ = (_in("role", ("captain", "member"), "team_membership_role_valid"),
                      Index("uq_team_memberships_active", "team_id", "user_id", unique=True,
                            postgresql_where=_sql("left_at IS NULL")),
                      Index("ix_team_memberships_user_active", "user_id", postgresql_where=_sql("left_at IS NULL")))

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(8), default="member")
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CompetitionEntry(Base):
    """One participant of a competition: a student (individual mode) or a team (team mode)."""
    __tablename__ = "competition_entries"
    __table_args__ = (UniqueConstraint("competition_id", "user_id"), UniqueConstraint("competition_id", "team_id"),
                      _in("status", ENTRY_STATES, "competition_entry_status_valid"),
                      CheckConstraint("(user_id IS NULL) <> (team_id IS NULL)", name="competition_entry_one_owner"))

    id: Mapped[int] = mapped_column(primary_key=True)
    competition_id: Mapped[int] = mapped_column(ForeignKey("competitions.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(12), default="registered", server_default="registered")
    stage_reached: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    total_score: Mapped[int | None] = mapped_column(Integer)
    place: Mapped[int | None] = mapped_column(Integer)
    points_awarded: Mapped[int] = mapped_column(Integer, default=0, server_default="0")    # to each credited person
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class StageSubmission(Base):
    """The work of one entry in one stage; sent again before the deadline it is replaced. members: who was on the
    team when it was sent (they get the place points)."""
    __tablename__ = "stage_submissions"
    __table_args__ = (UniqueConstraint("stage_id", "entry_id"),
                      CheckConstraint("score IS NULL OR score BETWEEN 0 AND 100", name="stage_submission_score_range"))

    id: Mapped[int] = mapped_column(primary_key=True)
    stage_id: Mapped[int] = mapped_column(ForeignKey("competition_stages.id", ondelete="CASCADE"), index=True)
    entry_id: Mapped[int] = mapped_column(ForeignKey("competition_entries.id", ondelete="CASCADE"), index=True)
    proof_url: Mapped[str] = mapped_column(String(512), default="", server_default="")
    note: Mapped[str] = mapped_column(Text, default="", server_default="")
    file_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list, server_default="{}")
    submitted_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    score: Mapped[int | None] = mapped_column(Integer)
    comment: Mapped[str] = mapped_column(Text, default="", server_default="")
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    members: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list, server_default="{}")


# --------------------------------------------------------------------------- community: follows, blocks, student messages
# docs/16-hamjamiyat.md (2026-12-01): students follow students (one-way, no approval), block each other and write to
# each other inside the platform, whatever their Telegram settings.

class Follow(Base):
    __tablename__ = "follows"
    __table_args__ = (UniqueConstraint("follower_id", "followee_id"),
                      CheckConstraint("follower_id <> followee_id", name="follow_not_self"))

    id: Mapped[int] = mapped_column(primary_key=True)
    follower_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    followee_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UserBlock(Base):
    """A blocks B: no follows either way, no messages either way, and B's thread is hidden from A."""
    __tablename__ = "user_blocks"
    __table_args__ = (UniqueConstraint("blocker_id", "blocked_id"),
                      CheckConstraint("blocker_id <> blocked_id", name="user_block_not_self"))

    id: Mapped[int] = mapped_column(primary_key=True)
    blocker_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    blocked_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DmThread(Base):
    """A conversation between two students (user_a_id < user_b_id). It is a request in the other person's inbox until
    they accept it or answer, unless they follow the one who started it; a declined request takes no more messages."""
    __tablename__ = "dm_threads"
    __table_args__ = (UniqueConstraint("user_a_id", "user_b_id"),
                      CheckConstraint("user_a_id < user_b_id", name="dm_thread_ordered"))

    id: Mapped[int] = mapped_column(primary_key=True)
    user_a_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    user_b_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    started_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    accepted: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    declined: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    a_unread: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    b_unread: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DmMessage(Base):
    __tablename__ = "dm_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    thread_id: Mapped[int] = mapped_column(ForeignKey("dm_threads.id", ondelete="CASCADE"), index=True)
    sender_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
