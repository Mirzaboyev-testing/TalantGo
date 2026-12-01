import { useCallback, useEffect, useState } from "react";
import { api, loadCatalog, type AdminTrack, type AdminUser, type Catalog } from "../../api";
import { formatDateTime } from "../../i18n";
import { ask } from "../../tg";
import { ErrorText, message, toast } from "../../ui";
import type { AdminCtx } from "./AdminSite";
import { Phone, Telegram, UserSheet } from "./Details";
import { POS } from "../university/AdminStaffQueue";
import { peopleApi, type UserSearch } from "./peopleApi";

// Telegram users are students or mentors; admins are separate website accounts ("Adminlar").
type Level = "student" | "mentor";
const LEVEL_LABEL: Record<Level, string> = { student: "Talaba", mentor: "Mentor" };
const levelOf = (u: AdminUser): Level => (u.role === "student" ? "student" : "mentor");

const STAFF_STATE: Record<string, string> = { pending: "tasdiq kutmoqda", needs_info: "ma'lumot so'ralgan", approved: "tasdiqlangan", rejected: "rad etilgan" };
// filters: [id, label, search]
const FILTERS: [string, string, UserSearch][] = [
  ["", "Hammasi", {}], ["student", "Talabalar", { account_type: "student" }], ["employer", "Korxona xodimlari", { account_type: "employer" }],
  ["university", "Universitet xodimlari", { account_type: "university" }], ["mentor", "Mentorlar", { role: "mentor" }],
  ["blocked", "Bloklangan", { blocked: true }],
];

function ago(iso: string | null): string {
  if (!iso) return "hali kirmagan";
  const days = Math.floor((Date.now() - new Date(iso).getTime()) / 86400000);
  return days <= 0 ? "bugun kirgan" : `${days} kun oldin kirgan`;
}

export default function Users({ ctx, onShowWork }: { ctx: AdminCtx; onShowWork: (u: { id: number; name: string }) => void }) {
  const [q, setQ] = useState("");
  const [role, setRole] = useState("");
  const [users, setUsers] = useState<AdminUser[] | null>(null);
  const [tracks, setTracks] = useState<AdminTrack[]>([]);
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    // sent in the body (POST): a phone number typed into the search must not end up in a URL
    const filter = FILTERS.find(([id]) => id === role)?.[2] ?? {};
    setUsers(null); setError("");
    peopleApi.search({ ...filter, q: q.trim() }).then(setUsers, (e) => setError(message(e)));
  }, [q, role]);

  useEffect(() => { load(); }, [role]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    api.admin.tracks().then(setTracks, () => {});
    loadCatalog().then(setCatalog, () => {});
  }, []);

  const replace = (u: AdminUser) => setUsers((cur) => cur?.map((x) => (x.id === u.id ? u : x)) ?? null);

  return (
    <div>
      <form className="row" onSubmit={(e) => { e.preventDefault(); load(); }}>
        <input className="grow" value={q} placeholder="Ism, telefon, email, guruh, fakultet, universitet yoki korxona" onChange={(e) => setQ(e.target.value)} />
        <button className="btn small" type="submit">Qidirish</button>
      </form>
      <div className="chips" style={{ margin: "8px 0" }}>
        {FILTERS.map(([id, label]) => (
          <button key={id} className={`chip ${role === id ? "on" : ""}`} onClick={() => setRole(id)}>{label}</button>
        ))}
        <button className="chip" onClick={load}>Yangilash</button>
      </div>
      <p className="hint">
        Mentorlar tengdoshlar tasdiqlagan ishlarni yakuniy tasdiqlaydi.
        {" "}Sayt adminlari «Adminlar» bo'limida boshqariladi.
      </p>
      <ErrorText error={error} />
      {!users && !error && <div className="hint">Yuklanmoqda…</div>}
      {users?.length === 0 && <div className="hint">Hech kim topilmadi</div>}
      {users && users.length > 0 && <div className="hint" style={{ marginBottom: 6 }}>{users.length === 500 ? "Oxirgi 500 kishi ko'rsatildi: qidiruvdan foydalaning" : `${users.length} kishi`}</div>}
      {users?.map((u) => (
        <UserCard key={u.id} user={u} ctx={ctx} track={tracks.find((t) => t.id === u.track_id)} catalog={catalog}
                  onChanged={replace} onOpen={() => setOpen(u.id)} onShowWork={() => onShowWork({ id: u.id, name: u.full_name })} />
      ))}
      {open !== null && <UserSheet id={open} catalog={catalog} onClose={() => setOpen(null)} />}
    </div>
  );
}

function UserCard({ user, ctx, track, catalog, onChanged, onOpen, onShowWork }: {
  user: AdminUser; ctx: AdminCtx; track?: AdminTrack; catalog: Catalog | null; onChanged: (u: AdminUser) => void;
  onOpen: () => void; onShowWork: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [pointsOpen, setPointsOpen] = useState(false);
  const [delta, setDelta] = useState("");
  const [reason, setReason] = useState("");
  const level = levelOf(user);
  const levels: Level[] = ["student", "mentor"];

  async function run(action: () => Promise<AdminUser>) {
    setBusy(true); setError("");
    try { onChanged(await action()); } catch (e) { setError(message(e)); } finally { setBusy(false); }
  }

  async function setLevel(next: Level) {
    if (next === level) return;
    if (next === "mentor" && !(await ask(`${user.full_name} mentor bo'lsinmi? U ishlarni yakuniy tasdiqlay oladi.`))) return;
    void run(() => api.admin.updateUser(user.id, { role: next }));
  }

  async function adjust() {
    setBusy(true); setError("");
    try {
      const r = await api.admin.adjustPoints(user.id, Number(delta), reason.trim());
      onChanged({ ...user, points: r.points });
      setPointsOpen(false); setDelta(""); setReason("");
    } catch (e) { setError(message(e)); } finally { setBusy(false); }
  }

  return (
    <div className="card" style={user.is_blocked ? { opacity: 0.6 } : undefined}>
      <div className="row between">
        <div className="grow" style={{ minWidth: 0 }}>
          <button type="button" className="ad-name" onClick={onOpen}>{user.full_name}</button>
          {user.account_type === "employer" && <span className="badge todo" style={{ marginLeft: 6 }}>korxona</span>}
          {user.account_type === "university" && <span className="badge todo" style={{ marginLeft: 6 }}>universitet</span>}
          {user.is_blocked && <span className="badge rejected" style={{ marginLeft: 6 }}>bloklangan</span>}
          {user.verification === "verified" && <span className="badge peer_verified" style={{ marginLeft: 6 }}>talabaligi tasdiqlangan</span>}
          {user.verification === "pending" && <span className="badge pending" style={{ marginLeft: 6 }}>tasdiq kutmoqda</span>}
          <div className="ad-contacts">
            <Phone phone={user.phone} verified={user.phone_verified} />
            {user.email && <span className="hint">{user.email}</span>}
            {user.username ? <Telegram username={user.username} /> : !user.has_telegram && <span className="hint">Telegram ulanmagan</span>}
          </div>
          <Who user={user} track={track} catalog={catalog} />
          <div className="hint">{user.points} ball · {user.verified_tasks} tasdiqlangan ish · ro'yxatdan o'tgan {formatDateTime(user.created_at, false)} · {ago(user.last_seen_at)}</div>
        </div>
        <select value={level} disabled={busy} style={{ width: "auto" }} onChange={(e) => void setLevel(e.target.value as Level)}>
          {levels.map((l) => <option key={l} value={l}>{LEVEL_LABEL[l]}</option>)}
        </select>
      </div>
      <div className="row wrap" style={{ marginTop: 8 }}>
        {user.verification === "pending" && (
          <button className="btn small" disabled={busy} onClick={async () => {
            setBusy(true); setError("");
            try {
              await api.admin.decideVerification(user.id, true, "");
              onChanged({ ...user, verification: "verified" });
              toast(`${user.full_name}: talabaligi tasdiqlandi`);
            } catch (e) { setError(message(e)); } finally { setBusy(false); }
          }}>Talabalikni tasdiqlash</button>
        )}
        <button className="btn small" onClick={onOpen}>Batafsil</button>
        <button className="btn small ghost" onClick={onShowWork}>Ishlari</button>
        {user.username && <a className="btn small ghost" href={`https://t.me/${user.username}`} target="_blank" rel="noreferrer">Yozish</a>}
        {user.email && (
          <button className="btn small ghost" disabled={busy} onClick={async () => {
            if (!(await ask(`${user.full_name} uchun vaqtinchalik parol yaratilsinmi? Eski parol ishlamay qoladi.`))) return;
            setBusy(true); setError("");
            try {
              const r = await api.admin.resetUserPassword(user.id);
              window.prompt(`${r.email} uchun vaqtinchalik parol (nusxa oling va egasiga bering):`, r.temporary_password);
            } catch (e) { setError(message(e)); } finally { setBusy(false); }
          }}>Parolni tiklash</button>
        )}
        {(
          <button className="btn small ghost" disabled={busy}
                  onClick={async () => (user.is_blocked || (await ask(`${user.full_name} bloklansinmi? U ilovaga kira olmaydi.`))) &&
                    run(() => api.admin.updateUser(user.id, { is_blocked: !user.is_blocked }))}>
            {user.is_blocked ? "Blokdan chiqarish" : "Bloklash"}
          </button>
        )}
        {ctx.isOwner && <button className="btn small ghost" onClick={() => setPointsOpen(!pointsOpen)}>Ball tuzatish</button>}
      </div>
      {pointsOpen && (
        <div style={{ marginTop: 8 }}>
          <div className="row">
            <input style={{ width: 110 }} value={delta} placeholder="+10 yoki -5" inputMode="numeric"
                   onChange={(e) => setDelta(e.target.value.replace(/[^\d-]/g, ""))} />
            <input className="grow" value={reason} placeholder="Sabab (jurnalga yoziladi)" onChange={(e) => setReason(e.target.value)} />
          </div>
          <button className="btn small" style={{ marginTop: 6 }} disabled={busy || !Number(delta) || reason.trim().length < 5} onClick={adjust}>Saqlash</button>
        </div>
      )}
      <ErrorText error={error} />
    </div>
  );
}

/** Where the person studies or works and what they are after: the lines the owner reads first. */
function Who({ user: u, track, catalog }: { user: AdminUser; track?: AdminTrack; catalog: Catalog | null }) {
  const join = (xs: (string | null | false | undefined)[]) => xs.filter(Boolean).join(" · ");
  if (u.account_type === "employer") {
    return <div className="ad-who">{join([u.company_name ?? "korxona biriktirilmagan", u.job_title])}</div>;
  }
  if (u.account_type === "university") {
    return <div className="ad-who">{join([u.staff_university_name, POS[u.staff_position] ?? u.staff_position, STAFF_STATE[u.staff_status] ?? u.staff_status])}</div>;
  }
  const fields = u.job_fields.map((f) => catalog?.job_fields[f] ?? f).join(", ");
  return <>
    <div className="ad-who">{join([u.university_name ?? u.university, u.faculty, !!u.course && (u.course === 7 ? "magistratura" : `${u.course}-kurs`),
                                   u.group_name && `guruh ${u.group_name}`]) || <span className="hint">o'qish joyi kiritilmagan</span>}</div>
    {(track || fields || u.city) && (
      <div className="hint">{join([track && `Yo'nalish: ${track.title.split(":")[0]}`, fields && `Soha: ${fields}`, u.city, u.open_to_work && "ishga tayyor"])}</div>
    )}
  </>;
}
