// Admin site: everything stored about one student, company or university, opened from its list (2026-12-01:
// the owner asked to see phones, who the person is, university, faculty, group, field... without asking students).
import { useEffect, useState, type ReactNode } from "react";
import { absoluteUrl, JOB_KIND, type AdminCompany, type AdminCompanyPerson, type Catalog } from "../../api";
import { formatDateTime } from "../../i18n";
import { Icon } from "../../icons";
import { openLink } from "../../tg";
import { Avatar, ErrorText, message, Sheet } from "../../ui";
import { copyText } from "../student/competitions/kit";
import { COOP, POS } from "../university/AdminStaffQueue";
import type { StaffRow } from "../university/uapi";
import { peopleApi, type AdminUniversityDetail, type AdminUserDetail } from "./peopleApi";

const date = (iso: string | null | undefined) => formatDateTime(iso, false);
const telHref = (phone: string) => `tel:${phone.replace(/[^\d+]/g, "")}`;
const tgName = (s: string) => s.trim().replace(/^https?:\/\/t\.me\//, "").replace(/^@/, "");
const course = (c: number | null) => (!c ? "" : c === 7 ? "magistratura" : `${c}-kurs`);
const ACCOUNT: Record<string, string> = { student: "Talaba", employer: "Korxona xodimi", university: "Universitet xodimi" };
const VERIFY: Record<string, string> = { none: "so'ralmagan", pending: "tasdiq kutmoqda", verified: "tasdiqlangan", rejected: "rad etilgan" };
const STAFF: Record<string, string> = { pending: "kutmoqda", needs_info: "ma'lumot so'ralgan", approved: "tasdiqlangan", rejected: "rad etilgan" };
const COMPANY: Record<string, string> = { pending: "kutilmoqda", approved: "tasdiqlangan", rejected: "rad etilgan" };

/** A phone number you can call with one tap and copy with another. */
export function Phone({ phone, verified }: { phone: string; verified?: boolean }) {
  if (!phone) return <span className="hint">telefon yo'q</span>;
  return (
    <span className="ad-phone">
      <a href={telHref(phone)}><Icon name="phone" size={14} />{phone}</a>
      {verified && <span className="hint" title="Telegram orqali ulashilgan"> ✓</span>}
      <button type="button" className="ad-copy" title="Nusxa olish" aria-label="Telefonni nusxalash"
              onClick={(e) => { e.stopPropagation(); void copyText(phone, "Telefon nusxalandi"); }}><Icon name="copy" size={14} /></button>
    </span>
  );
}

export function Telegram({ username }: { username: string | null | undefined }) {
  const name = username ? tgName(username) : "";
  if (!name) return null;
  return <a href={`https://t.me/${name}`} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()}>@{name}</a>;
}

function Link({ url, text }: { url: string; text?: string }) {
  if (!url) return null;
  const href = /^https?:\/\//.test(url) ? url : `https://${url}`;
  return <a href={href} target="_blank" rel="noreferrer">{text ?? url.replace(/^https?:\/\//, "")}</a>;
}

/** One labelled line; empty values are left out so the card shows only what is known. */
function Row({ label, children }: { label: string; children: ReactNode }) {
  if (children === null || children === undefined || children === "" || children === false) return null;
  if (Array.isArray(children) && children.filter(Boolean).length === 0) return null;
  return <><dt>{label}</dt><dd>{children}</dd></>;
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return <section className="ad-section"><h3>{title}</h3><dl className="ad-fields">{children}</dl></section>;
}

function Head({ name, photo, sub, onClose }: { name: string; photo?: string | null; sub: ReactNode; onClose: () => void }) {
  return (
    <div className="ad-head">
      <Avatar name={name} url={photo} />
      <div className="grow"><b>{name}</b><div className="hint">{sub}</div></div>
      <button className="btn small ghost ad-close" aria-label="Yopish" onClick={onClose}><Icon name="close" size={16} /></button>
    </div>
  );
}

const list = (xs: (string | null | undefined | false)[]) => xs.filter(Boolean).join(" · ");
const labels = (keys: string[], map?: Record<string, string>) => keys.map((k) => map?.[k] ?? k).join(", ");

// --------------------------------------------------------------------------- a person

export function UserSheet({ id, catalog, onClose }: { id: number; catalog: Catalog | null; onClose: () => void }) {
  const [u, setU] = useState<AdminUserDetail | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { peopleApi.user(id).then(setU, (e) => setError(message(e))); }, [id]);

  return (
    <Sheet onClose={onClose}>
      {!u ? <div className="hint">{error ? <ErrorText error={error} /> : "Yuklanmoqda…"}</div> : (
        <div className="ad-sheet">
          <Head name={u.full_name} photo={u.photo_url} onClose={onClose}
                sub={list([ACCOUNT[u.account_type], u.role === "mentor" && "mentor", u.is_blocked && "bloklangan", u.headline])} />
          <Section title="Aloqa">
            <Row label="Telefon"><Phone phone={u.phone} verified={u.phone_verified} /></Row>
            <Row label="Email">{u.email && <a href={`mailto:${u.email}`}>{u.email}</a>}</Row>
            <Row label="Telegram">{u.username ? <Telegram username={u.username} /> : u.has_telegram ? "ulangan (username yo'q)" : "ulanmagan"}
              {u.tg_blocked && <span className="hint"> · botni bloklagan</span>}</Row>
            <Row label="Shahar">{u.city}</Row>
            <Row label="LinkedIn">{u.linkedin_url && <Link url={u.linkedin_url} />}</Row>
            <Row label="GitHub">{u.github_url && <Link url={u.github_url} />}</Row>
          </Section>

          {u.account_type === "student" && (
            <Section title="O'qishi">
              <Row label="Universitet">{u.university_ref?.name ?? u.university}</Row>
              <Row label="Fakultet">{u.faculty}</Row>
              <Row label="Kurs">{course(u.course)}</Row>
              <Row label="Guruh">{u.group_name}</Row>
              <Row label="Bitirish yili">{u.graduation_year}</Row>
              <Row label="GPA">{u.gpa != null && `${u.gpa} / ${u.gpa_scale}`}</Row>
              <Row label="Talaba ID">{u.student_number}</Row>
              <Row label="Talabaligi">{list([VERIFY[u.verification] ?? u.verification, u.verified_by, date(u.verified_at)])}
                {u.verification_note && <div className="hint">Izoh: {u.verification_note}</div>}</Row>
            </Section>
          )}

          {u.account_type === "student" && (
            <Section title="Yo'nalish va soha">
              <Row label="Yo'nalish">{u.track_title}</Row>
              <Row label="Ish sohasi">{labels(u.job_fields, catalog?.job_fields)}</Row>
              <Row label="Qiziqqan sanoat">{labels(u.work_industries, catalog?.industries)}</Row>
              <Row label="Ish turi">{labels(u.job_types, JOB_KIND as Record<string, string>)}</Row>
              <Row label="Ishga tayyor">{u.open_to_work ? "ha" : "yo'q"}</Row>
              <Row label="Ko'nikmalar">{u.skills.join(", ")}</Row>
              <Row label="Tillar">{u.languages.join(", ")}</Row>
              <Row label="O'zi haqida">{u.bio && <span style={{ whiteSpace: "pre-line" }}>{u.bio}</span>}</Row>
              <Row label="CV">{u.cv_url ? <Link url={u.cv_url} text="ochiq CV" /> : "yopiq"}</Row>
            </Section>
          )}

          {u.company && (
            <Section title="Korxonasi">
              <Row label="Korxona">{u.company.name} <span className="hint">({COMPANY[u.company.status] ?? u.company.status})</span></Row>
              <Row label="Lavozimi">{u.job_title}</Row>
              <Row label="STIR">{u.company.stir}</Row>
              <Row label="Soha">{catalog?.industries[u.company.industry] ?? u.company.industry}</Row>
              <Row label="Shahar">{u.company.city}</Row>
              <Row label="Sayt">{u.company.website && <Link url={u.company.website} />}</Row>
              <Row label="Telegram">{u.company.telegram && <Telegram username={u.company.telegram} />}</Row>
              <Row label="Email">{u.company.email}</Row>
            </Section>
          )}

          {u.staff && (
            <Section title="Universitetdagi ishi">
              <StaffFields s={u.staff} />
            </Section>
          )}

          <Section title="Saytda">
            <Row label="Ro'yxatdan o'tgan">{formatDateTime(u.created_at)}</Row>
            <Row label="Oxirgi kirgan">{u.last_seen_at ? formatDateTime(u.last_seen_at) : "hali kirmagan"}</Row>
            <Row label="Rozilik berilgan">{date(u.consent_at)}</Row>
            <Row label="Kim taklif qilgan">{u.referred_by?.full_name}</Row>
            <Row label="Taklif qilganlari">{u.invited > 0 && `${u.invited} kishi`}</Row>
            {u.account_type === "student" && <>
              <Row label="Ball">{`${u.points} ball · ${u.verified_tasks} tasdiqlangan ish · ${u.submissions} topshiriq`}</Row>
              <Row label="Arizalar">{`${u.applications} ta`}</Row>
              <Row label="Portfolio">{`${u.portfolio_n} ta`}</Row>
              <Row label="Ko'rinishi">{list([u.show_phone ? "telefoni tengdoshlarga ochiq" : "telefoni yopiq",
                                             u.visible_to_employers ? "korxonalarga ko'rinadi" : "korxonalardan yashirin"])}</Row>
            </>}
          </Section>
        </div>
      )}
    </Sheet>
  );
}

function StaffFields({ s }: { s: StaffRow }) {
  return <>
    <Row label="Universitet">{s.university}{s.new_university && <span className="hint"> (yangi qo'shilgan)</span>}</Row>
    <Row label="Lavozimi">{POS[s.position] ?? s.position}</Row>
    <Row label="Bo'limi">{s.department}</Row>
    <Row label="Telefon"><Phone phone={s.phone} /></Row>
    <Row label="Ish emaili">{s.work_email && <a href={`mailto:${s.work_email}`}>{s.work_email}</a>}</Row>
    <Row label="Hisob emaili">{s.email}</Row>
    <Row label="Telegram">{s.username && <Telegram username={s.username} />}</Row>
    <Row label="Holati">{list([STAFF[s.status] ?? s.status, s.role === "lead" && "rahbar", s.reviewed_by, date(s.reviewed_at)])}
      {s.review_note && <div className="hint">Izoh: {s.review_note}</div>}</Row>
    <Row label="Yuborilgan">{date(s.submitted_at)}</Row>
    <Row label="Hujjat">{s.doc && <a href={absoluteUrl(s.doc.url)} onClick={(e) => { e.preventDefault(); openLink(absoluteUrl(s.doc!.url)); }}>{s.doc.name}</a>}</Row>
    <Row label="Hamkorlik">{labels(s.cooperation, COOP)}</Row>
  </>;
}

// --------------------------------------------------------------------------- a company

function PersonLine({ p, first }: { p: AdminCompanyPerson; first: boolean }) {
  return (
    <div className="ad-person">
      <b>{p.full_name}</b>{first && <span className="hint"> · ro'yxatdan o'tkazgan</span>}{p.is_blocked && <span className="badge rejected"> bloklangan</span>}
      <div className="hint">{p.job_title}</div>
      <div className="ad-contacts">
        <Phone phone={p.phone} />
        {p.email && <a href={`mailto:${p.email}`}>{p.email}</a>}
        <Telegram username={p.username} />
        {!p.has_telegram && <span className="hint">Telegram ulanmagan</span>}
      </div>
      <div className="hint">Ro'yxatdan o'tgan: {date(p.created_at)} · {p.last_seen_at ? `oxirgi kirgan: ${date(p.last_seen_at)}` : "hali kirmagan"}</div>
    </div>
  );
}

export function CompanySheet({ c, catalog, onClose }: { c: AdminCompany; catalog: Catalog | null; onClose: () => void }) {
  const docs = c.documents.filter((d) => d.kind !== "logo");
  return (
    <Sheet onClose={onClose}>
      <div className="ad-sheet">
        <Head name={c.name} photo={c.logo_url ? absoluteUrl(c.logo_url) : null} onClose={onClose}
              sub={list([COMPANY[c.status] ?? c.status, catalog?.industries[c.industry] ?? c.industry, c.city])} />
        <section className="ad-section">
          <h3>HR xodimlar ({c.people.length})</h3>
          {c.people.length === 0 ? <div className="hint">Hech kim biriktirilmagan</div>
            : c.people.map((p, i) => <PersonLine key={p.id} p={p} first={i === 0} />)}
          {c.contact_role && <div className="hint">Ro'yxatdan o'tkazgan shaxs: {catalog?.contact_roles[c.contact_role] ?? c.contact_role}</div>}
        </section>
        <Section title="Korxona">
          <Row label="STIR">{c.stir}</Row>
          <Row label="Turi">{list([catalog?.legal_forms_all?.[c.legal_form] ?? c.legal_form, catalog?.ownership[c.ownership] ?? c.ownership])}</Row>
          <Row label="Xodimlar soni">{c.size}</Row>
          <Row label="Manzil">{list([c.city, c.address])}</Row>
          <Row label="Sayt">{c.website && <Link url={c.website} />}</Row>
          <Row label="Telegram">{c.telegram && <Telegram username={c.telegram} />}</Row>
          <Row label="Email">{c.email && <a href={`mailto:${c.email}`}>{c.email}</a>}</Row>
          <Row label="Hamkorlik">{labels(c.cooperation, catalog?.cooperation)}</Row>
          <Row label="Kerakli talabalar">{list([labels(c.wanted_fields.filter((f) => f !== "other"), catalog?.job_fields), c.wanted_other])}</Row>
          <Row label="Vakansiyalar">{`${c.jobs_total} ta (${c.jobs_live} tasi e'lon qilingan)`}</Row>
          <Row label="Hujjatlar">{docs.length === 0 ? <span className="badge rejected">Hujjat yo'q</span> : docs.map((d) => (
            <div key={d.id}><a href={absoluteUrl(d.url)} onClick={(e) => { e.preventDefault(); openLink(absoluteUrl(d.url)); }}>
              {d.kind === "registration" ? "Guvohnoma / ustav" : "Vakolat xati"}</a></div>))}</Row>
          <Row label="Ta'rif">{c.description && <span style={{ whiteSpace: "pre-line" }}>{c.description}</span>}</Row>
        </Section>
        <Section title="Saytda">
          <Row label="Ro'yxatdan o'tgan">{formatDateTime(c.created_at)}</Row>
          <Row label="Tekshiruvga yuborilgan">{c.submitted_at && formatDateTime(c.submitted_at)}</Row>
          <Row label="Qaror">{c.reviewed_at && formatDateTime(c.reviewed_at)}</Row>
          <Row label="Izoh">{c.review_note}</Row>
        </Section>
      </div>
    </Sheet>
  );
}

// --------------------------------------------------------------------------- a university

export function UniversitySheet({ id, onClose }: { id: number; onClose: () => void }) {
  const [u, setU] = useState<AdminUniversityDetail | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { peopleApi.university(id).then(setU, (e) => setError(message(e))); }, [id]);

  return (
    <Sheet onClose={onClose}>
      {!u ? <div className="hint">{error ? <ErrorText error={error} /> : "Yuklanmoqda…"}</div> : (
        <div className="ad-sheet">
          <Head name={u.name} photo={u.logo_url ? absoluteUrl(u.logo_url) : null} onClose={onClose}
                sub={list([u.short_name, u.region || u.city, !u.is_active && "yashirilgan"])} />
          <section className="ad-section">
            <h3>Ro'yxatdan o'tgan xodimlar ({u.staff.length})</h3>
            {u.staff.length === 0 ? <div className="hint">Hali hech kim yo'q</div> : u.staff.map((s) => (
              <div key={s.id} className="ad-person">
                <b>{s.full_name}</b>
                <dl className="ad-fields"><StaffFields s={{ ...s, university: null, new_university: false }} /></dl>
              </div>
            ))}
          </section>
          <Section title="Talabalar">
            <Row label="Saytda">{`${u.students} ta (${u.students_verified} tasi tasdiqlangan)`}</Row>
            <Row label="Rasmiy soni">{u.students_total}</Row>
            <Row label="Fakultetlar bo'yicha">{u.by_faculty.length > 0 && u.by_faculty.map((f) => (
              <div key={f.faculty}>{f.faculty}: {f.students}</div>))}</Row>
          </Section>
          <Section title="Universitet aloqalari">
            <Row label="Telefon">{u.phone && <Phone phone={u.phone} />}</Row>
            <Row label="Email">{u.email && <a href={`mailto:${u.email}`}>{u.email}</a>}</Row>
            <Row label="Manzil">{list([u.region, u.city, u.address])}</Row>
            <Row label="Sayt">{u.website && <Link url={u.website} />}</Row>
            <Row label="Telegram">{u.telegram && <Telegram username={u.telegram} />}</Row>
            <Row label="Ijtimoiy tarmoq">{u.social && <Link url={u.social} />}</Row>
            <Row label="Tashkil topgan">{u.founded_year}</Row>
            <Row label="Hamkorlik">{labels(u.cooperation, COOP)}</Row>
            <Row label="Memorandum">{u.mou && <a href={absoluteUrl(u.mou.url)} onClick={(e) => { e.preventDefault(); openLink(absoluteUrl(u.mou!.url)); }}>{u.mou.name}</a>}</Row>
            <Row label="Ta'rif">{u.description && <span style={{ whiteSpace: "pre-line" }}>{u.description}</span>}</Row>
          </Section>
        </div>
      )}
    </Sheet>
  );
}
