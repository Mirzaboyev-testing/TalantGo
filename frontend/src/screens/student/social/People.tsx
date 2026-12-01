// «Odamlar» in Hamjamiyat (docs/16-hamjamiyat.md §2.7): find any student by name (Latin or Cyrillic), headline,
// faculty, skills or university; filter by university, course and job field. Without a query the server orders
// people «Siz uchun» (same faculty, same university, same job field, people my follows follow, then points).
// Cards in a grid, 20 at a time with «Ko'proq ko'rsatish».
import { useCallback, useEffect, useRef, useState } from "react";
import { loadCatalog, type Catalog, type Me } from "../../../api";
import { t, useLang } from "../../../i18n";
import { Icon } from "../../../icons";
import { courseText } from "../../../labels";
import { socialApi, type PersonCard as Person } from "../../../socialApi";
import { ErrorText, message } from "../../../ui";
import { EmptyState } from "../../employer/kit";
import { fieldLabel } from "../StudentSignup";
import PersonCard from "./PersonCard";
import "./social.css";

const PAGE = 20;
const COURSES = [1, 2, 3, 4, 5, 6, 7];          // 7 = Magistratura
const DEBOUNCE_MS = 300;

const withoutDupes = (rows: Person[]) => rows.filter((p, i) => rows.findIndex((x) => x.id === p.id) === i);

function SkeletonCard() {
  return (
    <div className="sc-card sc-card-skel" aria-hidden="true">
      <div className="sc-card-cover" />
      <span className="sc-skel-avatar big" />
      <span className="sc-skel-lines center"><i /><i /><i className="short" /></span>
      <span className="sc-skel-btn" />
    </div>
  );
}

export default function People({ me }: { me: Me }) {
  useLang();
  const [text, setText] = useState("");
  const [q, setQ] = useState("");                 // the debounced query actually sent
  const [university, setUniversity] = useState<"all" | "mine">("all");
  const [course, setCourse] = useState<number | null>(null);
  const [field, setField] = useState("");
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [rows, setRows] = useState<Person[] | null>(null);
  const [more, setMore] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");
  const req = useRef(0);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => { loadCatalog().then(setCatalog, () => {}); }, []);
  useEffect(() => {
    const id = window.setTimeout(() => setQ(text.trim()), DEBOUNCE_MS);
    return () => window.clearTimeout(id);
  }, [text]);

  const query = useCallback((offset: number) => socialApi.people({
    q: q || undefined, university, course, field: field || undefined, offset, limit: PAGE,
  }), [q, university, course, field]);

  const load = useCallback(async () => {
    const id = ++req.current;
    setRows(null); setMore(false); setError("");
    try {
      const r = (await query(0)) ?? [];
      if (id !== req.current) return;
      setRows(r); setMore(r.length >= PAGE);
    } catch (e) { if (id === req.current) setError(message(e)); }
  }, [query]);
  useEffect(() => { void load(); }, [load]);

  async function loadMore() {
    if (!rows || loadingMore) return;
    const id = req.current;
    setLoadingMore(true); setError("");
    try {
      const r = (await query(rows.length)) ?? [];
      if (id !== req.current) return;
      setRows((cur) => withoutDupes([...(cur ?? []), ...r]));
      setMore(r.length >= PAGE);
    } catch (e) { if (id === req.current) setError(message(e)); }
    finally { setLoadingMore(false); }
  }

  const patch = useCallback((id: number, p: Partial<Person>) => {
    setRows((cur) => cur?.map((x) => (x.id === id ? { ...x, ...p } : x)) ?? cur);
  }, []);

  const filtersOn = (university !== "all" ? 1 : 0) + (course ? 1 : 0) + (field ? 1 : 0);
  const reset = () => { setUniversity("all"); setCourse(null); setField(""); setText(""); setQ(""); };
  const allFields = Object.keys(catalog?.job_fields ?? {});
  const mine = me.job_fields.filter((k) => allFields.includes(k) || !catalog);
  const others = allFields.filter((k) => !me.job_fields.includes(k));
  const hasUni = Boolean(me.university_ref);

  return (
    <div className="sc-people">
      <div className="co-card sc-search-card">
        <form className="sc-search" role="search" onSubmit={(e) => { e.preventDefault(); setQ(text.trim()); input.current?.blur(); }}>
          <Icon name="search" size={19} />
          <input ref={input} type="search" value={text} maxLength={80} placeholder={t("sc.people.search_ph")}
                 aria-label={t("sc.people.search_label")} enterKeyHint="search" autoComplete="off"
                 onChange={(e) => setText(e.target.value)} />
          {text && (
            <button type="button" className="sc-search-clear" aria-label={t("sc.people.clear")} title={t("sc.people.clear")}
                    onClick={() => { setText(""); setQ(""); input.current?.focus(); }}>
              <Icon name="close" size={16} />
            </button>
          )}
        </form>
        <div className="sc-filters" role="group" aria-label={t("sc.people.filters")}>
          {hasUni && (
            <div className="sc-seg" role="radiogroup">
              {(["all", "mine"] as const).map((u) => (
                <button key={u} type="button" role="radio" aria-checked={university === u} className={university === u ? "on" : ""}
                        onClick={() => setUniversity(u)}>
                  {u === "mine" && <Icon name="school" size={15} />}{t(u === "all" ? "sc.people.uni_all" : "sc.people.uni_mine")}
                </button>
              ))}
            </div>
          )}
          <label className={`sc-select ${course ? "on" : ""}`}>
            <Icon name="calendar" size={15} />
            <select value={course ?? ""} aria-label={t("sc.people.course_any")} onChange={(e) => setCourse(Number(e.target.value) || null)}>
              <option value="">{t("sc.people.course_any")}</option>
              {COURSES.map((c) => <option key={c} value={c}>{courseText(c)}</option>)}
            </select>
          </label>
          <label className={`sc-select wide ${field ? "on" : ""}`}>
            <Icon name="briefcase" size={15} />
            <select value={field} aria-label={t("sc.people.field_any")} onChange={(e) => setField(e.target.value)}>
              <option value="">{t("sc.people.field_any")}</option>
              {mine.length > 0 && (
                <optgroup label={t("sc.people.field_mine")}>
                  {mine.map((k) => <option key={k} value={k}>{fieldLabel(k, catalog)}</option>)}
                </optgroup>
              )}
              {others.length > 0 && (
                <optgroup label={mine.length ? t("sc.people.field_other") : t("sc.people.field_any")}>
                  {others.map((k) => <option key={k} value={k}>{fieldLabel(k, catalog)}</option>)}
                </optgroup>
              )}
            </select>
          </label>
          {filtersOn > 0 && <button type="button" className="sc-reset" onClick={reset}>{t("sc.people.reset")}</button>}
        </div>
      </div>

      <div className="sc-section-head">
        {q ? (
          <div><h2>{t("sc.people.results")}</h2><p className="hint">{t("sc.people.results_hint", { q })}</p></div>
        ) : (
          <div><h2><Icon name="spark" size={18} />{t("sc.people.for_you")}</h2><p className="hint">{t("sc.people.for_you_hint")}</p></div>
        )}
      </div>

      {error && (
        <div className="sc-error">
          <ErrorText error={error} />
          <button type="button" className="btn small ghost" onClick={() => (rows ? loadMore() : load())}>{t("sc.people.retry")}</button>
        </div>
      )}

      {!rows && !error && <div className="sc-grid">{Array.from({ length: 8 }, (_, i) => <SkeletonCard key={i} />)}</div>}

      {rows?.length === 0 && (q || filtersOn > 0 ? (
        <EmptyState icon="search" title={t("sc.people.empty")} text={t("sc.people.empty_hint")}
                    action={<button type="button" className="btn small ghost" onClick={reset}>{t("sc.people.reset")}</button>} />
      ) : (
        <EmptyState icon="users" title={t("sc.people.empty_all")} text={t("sc.people.empty_all_hint")} />
      ))}

      {rows && rows.length > 0 && (
        <div className="sc-grid">{rows.map((p) => <PersonCard key={p.id} person={p} onChange={patch} />)}</div>
      )}

      {rows && more && (
        <button type="button" className="btn ghost sc-more" disabled={loadingMore} onClick={loadMore}>
          {loadingMore ? t("common.loading") : t("sc.people.more")}
        </button>
      )}
    </div>
  );
}
