// «Tanishing» on the student's home page (docs/16-hamjamiyat.md §2.10): 3–4 students to follow, in «Siz uchun» order,
// each with a follow button, and «Hammasini ko'rish» to Hamjamiyat → Odamlar. Hidden when there is nobody to suggest
// (or the student cannot use the community yet). A followed person stays in the list with «Kuzatilmoqda».
import { useCallback, useEffect, useState } from "react";
import { t, useLang } from "../../../i18n";
import { Icon } from "../../../icons";
import { navigate } from "../../../router";
import { socialApi, type PersonCard as Person } from "../../../socialApi";
import { PersonRow } from "./PersonCard";
import "./social.css";

const PEOPLE_PATH = "/talaba/hamjamiyat/odamlar";

export default function SuggestCard({ meId }: { meId?: number }) {
  useLang();
  const [rows, setRows] = useState<Person[] | null>(null);
  useEffect(() => { socialApi.suggestions(4).then((r) => setRows(r ?? []), () => setRows([])); }, []);
  const patch = useCallback((id: number, p: Partial<Person>) => {
    setRows((cur) => cur?.map((x) => (x.id === id ? { ...x, ...p } : x)) ?? cur);
  }, []);
  if (!rows || rows.length === 0) return null;
  return (
    <div className="co-card sc-suggest">
      <div className="co-card-head">
        <div style={{ minWidth: 0 }}>
          <b className="sc-suggest-title"><Icon name="users" size={17} />{t("sc.suggest.title")}</b>
          <div className="hint">{t("sc.suggest.sub")}</div>
        </div>
      </div>
      <div className="sc-suggest-list">
        {rows.map((p) => <PersonRow key={p.id} person={p} meId={meId ?? -1} onChange={patch} />)}
      </div>
      <a className="sc-suggest-all" href={PEOPLE_PATH} onClick={(e) => { e.preventDefault(); navigate(PEOPLE_PATH); }}>
        {t("sc.suggest.all")}<Icon name="arrow" size={16} />
      </a>
    </div>
  );
}
