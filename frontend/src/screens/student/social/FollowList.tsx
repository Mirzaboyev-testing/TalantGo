// «Kuzatuvchilar» / «Kuzatilmoqda» (docs/16-hamjamiyat.md §2.2): a sheet with both lists of one person, 40 at a time,
// each row with its own follow button. FollowCounts is the «12 kuzatuvchi · 5 kuzatilmoqda» line of the student's
// own profile, which opens the same sheet.
import { useCallback, useEffect, useRef, useState } from "react";
import { t, useLang } from "../../../i18n";
import { Icon } from "../../../icons";
import { navigate } from "../../../router";
import { socialApi, type PersonCard as Person } from "../../../socialApi";
import { ErrorText, Sheet, message } from "../../../ui";
import { Tabs } from "../../employer/kit";
import { SheetHead } from "../feedKit";
import { PersonRow } from "./PersonCard";
import "./social.css";

export type FollowTab = "followers" | "following";
const PAGE = 40;          // the server sends twice the people page for these lists
const PEOPLE_PATH = "/talaba/hamjamiyat/odamlar";

export default function FollowList({ userId, meId, name, tab: initial, counts, onClose, onChanged }: {
  userId: number;
  meId: number;
  name: string;
  tab: FollowTab;
  counts?: { followers: number; following: number };
  onClose: () => void;
  /** a follow or unfollow happened inside: the page behind may refresh its counts */
  onChanged?: () => void;
}) {
  useLang();
  const [tab, setTab] = useState<FollowTab>(initial);
  const [rows, setRows] = useState<Person[] | null>(null);
  const [more, setMore] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);
  const req = useRef(0);
  const changed = useRef(false);
  const isMe = userId === meId;

  const fetchPage = useCallback((which: FollowTab, offset: number) =>
    (which === "followers" ? socialApi.followers(userId, offset) : socialApi.following(userId, offset)), [userId]);

  useEffect(() => {
    const id = ++req.current;
    setRows(null); setMore(false); setError("");
    fetchPage(tab, 0).then((r) => {
      if (id !== req.current) return;
      setRows(r ?? []); setMore((r ?? []).length >= PAGE);
    }, (e) => { if (id === req.current) setError(message(e)); });
  }, [tab, fetchPage, reload]);

  async function loadMore() {
    if (!rows || loadingMore) return;
    const id = req.current;
    setLoadingMore(true); setError("");
    try {
      const r = (await fetchPage(tab, rows.length)) ?? [];
      if (id !== req.current) return;
      setRows((cur) => [...(cur ?? []), ...r.filter((x) => !(cur ?? []).some((c) => c.id === x.id))]);
      setMore(r.length >= PAGE);
    } catch (e) { setError(message(e)); }
    finally { setLoadingMore(false); }
  }

  const close = useCallback(() => {
    if (changed.current) onChanged?.();
    onClose();
  }, [onClose, onChanged]);
  const patch = (id: number, p: Partial<Person>) => {
    changed.current = true;
    setRows((cur) => cur?.map((x) => (x.id === id ? { ...x, ...p } : x)) ?? cur);
  };

  const emptyText = tab === "followers"
    ? t(isMe ? "sc.list.empty_followers_me" : "sc.list.empty_followers")
    : t(isMe ? "sc.list.empty_following_me" : "sc.list.empty_following");

  return (
    <Sheet onClose={close}>
      <SheetHead title={name} onClose={close} />
      <div className="sc-list-tabs">
        <Tabs<FollowTab> value={tab} onChange={setTab}
              items={[["followers", t("sc.followers"), counts?.followers], ["following", t("sc.following_n"), counts?.following]]} />
      </div>
      <div className="sc-list" role="list">
        {!rows && !error && Array.from({ length: 5 }, (_, i) => (
          <div key={i} className="sc-row sc-row-skel" aria-hidden="true"><span className="sc-skel-avatar" /><span className="sc-skel-lines"><i /><i /></span></div>
        ))}
        {rows?.length === 0 && (
          <div className="sc-list-empty">
            <span className="sc-list-empty-icon"><Icon name="users" size={24} /></span>
            <b>{emptyText}</b>
            {isMe && (
              <>
                <span className="hint">{t("sc.list.empty_me_hint")}</span>
                <button type="button" className="btn small soft" onClick={() => { close(); navigate(PEOPLE_PATH); }}>
                  <Icon name="search" size={15} />{t("sc.list.find")}
                </button>
              </>
            )}
          </div>
        )}
        {rows?.map((p) => <div role="listitem" key={p.id}><PersonRow person={p} meId={meId} onChange={patch} onOpen={close} /></div>)}
        {error && (
          <div className="sc-error">
            <ErrorText error={error} />
            <button type="button" className="btn small ghost" onClick={() => (rows ? loadMore() : setReload((n) => n + 1))}>{t("sc.people.retry")}</button>
          </div>
        )}
        {rows && more && (
          <button type="button" className="btn ghost sc-more" disabled={loadingMore} onClick={loadMore}>
            {loadingMore ? t("common.loading") : t("sc.people.more")}
          </button>
        )}
      </div>
    </Sheet>
  );
}

/** «12 kuzatuvchi · 5 kuzatilmoqda» for the student's own profile; each number opens the lists. Hidden until known. */
export function FollowCounts({ meId, name }: { meId: number; name: string }) {
  useLang();
  const [counts, setCounts] = useState<{ followers: number; following: number } | null>(null);
  const [open, setOpen] = useState<FollowTab | null>(null);
  const load = useCallback(() => {
    socialApi.person(meId).then((p) => setCounts({ followers: p.followers_n, following: p.following_n }), () => {});
  }, [meId]);
  useEffect(load, [load]);
  if (!counts) return null;
  return (
    <>
      <div className="sc-mycounts">
        <button type="button" onClick={() => setOpen("followers")}><b>{counts.followers}</b><span>{t("sc.followers")}</span></button>
        <button type="button" onClick={() => setOpen("following")}><b>{counts.following}</b><span>{t("sc.following_n")}</span></button>
      </div>
      {open && <FollowList userId={meId} meId={meId} name={name} tab={open} counts={counts} onClose={() => setOpen(null)} onChanged={load} />}
    </>
  );
}
