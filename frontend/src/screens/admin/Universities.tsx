import { useCallback, useEffect, useState } from "react";
import { api, type University } from "../../api";
import { ErrorText, message } from "../../ui";
import { useCan } from "./AdminSite";
import { UniversitySheet } from "./Details";

type Row = University & { is_active: boolean; students: number; region: string; staff: number; staff_waiting: number };
const SHOW: [string, string, (u: Row) => boolean][] = [
  ["all", "Hammasi", () => true],
  ["signed", "Ro'yxatdan o'tganlar", (u) => u.staff + u.staff_waiting + u.students > 0],
  ["staff", "Xodimi bor", (u) => u.staff + u.staff_waiting > 0],
];

export default function Universities() {
  const can = useCan();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [f, setF] = useState({ name: "", short_name: "", city: "" });
  const [error, setError] = useState("");
  const [q, setQ] = useState("");
  const [show, setShow] = useState("all");
  const [open, setOpen] = useState<number | null>(null);
  const load = useCallback(() => api.admin.universities().then(setRows, (e) => setError(message(e))), []);
  useEffect(() => { void load(); }, [load]);

  async function add() {
    try {
      await api.admin.addUniversity({ name: f.name.trim(), short_name: f.short_name.trim(), city: f.city.trim() });
      setF({ name: "", short_name: "", city: "" });
      void load();
    } catch (e) {
      setError(message(e));
    }
  }

  async function toggle(u: Row) {
    try {
      await api.admin.editUniversity(u.id, { is_active: !u.is_active });
      void load();
    } catch (e) {
      setError(message(e));
    }
  }

  return (
    <div>
      <div className="card">
        <b>Universitet qo'shish</b>
        <label>To'liq nomi</label>
        <input value={f.name} maxLength={200} onChange={(e) => setF({ ...f, name: e.target.value })} />
        <div className="row">
          <div className="grow"><label>Qisqa nomi</label><input value={f.short_name} maxLength={40} placeholder="TDIU" onChange={(e) => setF({ ...f, short_name: e.target.value })} /></div>
          <div className="grow"><label>Shahar</label><input value={f.city} maxLength={60} onChange={(e) => setF({ ...f, city: e.target.value })} /></div>
        </div>
        <ErrorText error={error} />
        <button className="btn small" style={{ marginTop: 8 }} disabled={f.name.trim().length < 3 || f.short_name.trim().length < 2} onClick={add}>Qo'shish</button>
      </div>
      <input value={q} placeholder="Universitet nomi, qisqa nomi yoki shahar" onChange={(e) => setQ(e.target.value)} style={{ margin: "12px 0 6px" }} />
      <div className="chips" style={{ marginBottom: 8 }}>
        {SHOW.map(([id, label, test]) => (
          <button key={id} className={`chip ${show === id ? "on" : ""}`} onClick={() => setShow(id)}>
            {label}{rows && id !== "all" && ` (${rows.filter(test).length})`}
          </button>
        ))}
      </div>
      {!can("universities") && <p className="hint">Xodimlarning telefoni va hujjatlarini ko'rish uchun «Universitetlarni tasdiqlash» ruxsati kerak (ilova egasi beradi).</p>}
      {rows?.filter((u) => (SHOW.find(([id]) => id === show)?.[2] ?? (() => true))(u) && matches(u, q)).map((u) => (
        <div key={u.id} className="card" style={u.is_active ? undefined : { opacity: 0.5 }}>
          <div className="row between">
            <div className="grow" style={{ minWidth: 0 }}>
              <b>{u.short_name}</b> <span className="hint">{u.region || u.city}</span>
              <div className="hint">{u.name}</div>
              <div className="hint">{u.students} talaba · {u.staff} xodim{u.staff_waiting > 0 && ` · ${u.staff_waiting} so'rov kutmoqda`}</div>
            </div>
            <div className="row wrap" style={{ justifyContent: "flex-end" }}>
              {can("universities") && <button className="btn small" style={{ width: "auto" }} onClick={() => setOpen(u.id)}>Batafsil</button>}
              <button className="btn small ghost" style={{ width: "auto" }} onClick={() => toggle(u)}>{u.is_active ? "Yashirish" : "Ko'rsatish"}</button>
            </div>
          </div>
          <Faculties uni={u} onSaved={load} onError={setError} />
        </div>
      ))}
      {open !== null && <UniversitySheet id={open} onClose={() => setOpen(null)} />}
    </div>
  );
}

function matches(u: Row, q: string): boolean {
  const text = q.trim().toLowerCase();
  return !text || [u.name, u.short_name, u.city, u.region].some((w) => (w ?? "").toLowerCase().includes(text));
}

/** The faculty list students pick from at sign-up: one per line (the university's staff can edit it too). */
function Faculties({ uni, onSaved, onError }: { uni: Row; onSaved: () => void; onError: (e: string) => void }) {
  const [text, setText] = useState((uni.faculties ?? []).join("\n"));
  const [busy, setBusy] = useState(false);
  const list = text.split("\n").map((x) => x.trim()).filter((x) => x.length >= 2);
  async function save() {
    setBusy(true);
    try { await api.admin.editUniversity(uni.id, { faculties: list }); onSaved(); }
    catch (e) { onError(message(e)); }
    finally { setBusy(false); }
  }
  return (
    <details style={{ marginTop: 8 }}>
      <summary className="hint" style={{ cursor: "pointer" }}>Fakultetlar: {(uni.faculties ?? []).length} ta</summary>
      <textarea value={text} rows={Math.min(14, Math.max(4, list.length + 1))} placeholder="Har qatorda bitta fakultet"
                onChange={(e) => setText(e.target.value)} style={{ marginTop: 6 }} />
      <button className="btn small" style={{ marginTop: 6, width: "auto" }} disabled={busy} onClick={save}>{busy ? "Saqlanmoqda…" : "Saqlash"}</button>
    </details>
  );
}
