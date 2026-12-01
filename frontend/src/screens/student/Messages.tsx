// «Xabarlar» for students (docs/16-hamjamiyat.md 2.5–2.6): one list of student and company threads, newest first, with
// filters Hammasi · Talabalar · Korxonalar · So'rovlar and a search by name. The open thread is on the right on a
// computer and covers the screen on a phone. Addresses: ?dm=<id> a student thread, ?c=<id> a company thread (older
// notification links), ?user=<id> opens or starts the thread with a student (the "Yozish" buttons), ?company=<id>
// starts one with a company. The list refreshes every 30 seconds, an open thread every few seconds.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, type ChatThread, type Me } from "../../api";
import { t, useLang } from "../../i18n";
import { Icon } from "../../icons";
import { everyVisible } from "../../poll";
import { navigate, useSearch } from "../../router";
import { socialApi, type DmThread } from "../../socialApi";
import { backButton } from "../../tg";
import { Avatar, ErrorText, message } from "../../ui";
import { PageHead } from "../employer/kit";
import { Verified } from "./feedKit";
import CompanyPane from "./messages/CompanyPane";
import DmPane from "./messages/DmPane";
import { PaneLoading, listTime, matches } from "./messages/kit";
import "./messages/messages.css";

const BASE = "/talaba/xabarlar";
const PEOPLE = "/talaba/hamjamiyat/odamlar";
const JOBS = "/talaba/vakansiyalar";
const FILTERS = ["all", "students", "companies", "requests"] as const;
type Filter = (typeof FILTERS)[number];
type Startable = { id: number; name: string; logo: string | null };

/** A thread as the list draws it, whoever it is with. */
interface Row {
  key: string; kind: "dm" | "co"; id: number; name: string; photo: string | null; verified: boolean;
  text: string | null; mine: boolean; at: string | null; unread: number; pending: boolean; closed: boolean;
}
const dmRow = (x: DmThread): Row => ({
  key: `dm-${x.id}`, kind: "dm", id: x.id, name: x.other.full_name || t("dm.deleted_user"), photo: x.other.photo_url,
  verified: x.other.verified, text: x.last?.text ?? null, mine: !!x.last?.mine, at: x.last?.at ?? x.last_message_at,
  unread: x.unread, pending: x.pending, closed: false,
});
const coRow = (x: ChatThread): Row => ({
  key: `co-${x.id}`, kind: "co", id: x.id, name: x.company, photo: x.company_logo, verified: false,
  text: x.last?.text ?? null, mine: x.last?.side === "student", at: x.last?.at ?? x.last_message_at,
  unread: x.unread, pending: false, closed: x.closed,
});
const stamp = (r: Row) => (r.at ? Date.parse(r.at) : 0);
const pathOf = (r: Row) => `${BASE}?${r.kind === "dm" ? "dm" : "c"}=${r.id}`;

export default function Messages({ onUnread }: { me: Me; onUnread: () => void }) {
  const lang = useLang();
  const search = useSearch();
  const dmId = search.dm ? Number(search.dm) || null : null;
  const coId = !dmId && search.c ? Number(search.c) || null : null;
  const openKey = dmId ? `dm-${dmId}` : coId ? `co-${coId}` : null;

  const [dms, setDms] = useState<DmThread[] | null>(null);
  const [requests, setRequests] = useState<DmThread[]>([]);
  const [companies, setCompanies] = useState<ChatThread[] | null>(null);
  const [canStart, setCanStart] = useState<Startable[]>([]);
  const [filter, setFilter] = useState<Filter>("all");
  const [q, setQ] = useState("");
  const [error, setError] = useState("");
  const [startError, setStartError] = useState("");
  const unreadCb = useRef(onUnread);
  useEffect(() => { unreadCb.current = onUnread; });

  const loadList = useCallback(async () => {
    const [main, req, co] = await Promise.allSettled([socialApi.dms("main"), socialApi.dms("requests"), api.chats()]);
    if (main.status === "fulfilled") setDms(main.value); else setDms((cur) => cur ?? []);
    if (req.status === "fulfilled") setRequests(req.value);
    if (co.status === "fulfilled") { setCompanies(co.value.threads); setCanStart(co.value.can_start); } else setCompanies((cur) => cur ?? []);
    // one side failing (say, the community is not open to this account yet) still shows the other
    setError(main.status === "rejected" && co.status === "rejected" ? message(main.reason) : "");
  }, []);
  useEffect(() => { void loadList(); return everyVisible(() => void loadList(), 30000); }, [loadList]);

  // ?user=<id> from a "Yozish" button, ?company=<id> from a company's page: open (or create) the thread, then show it
  // at ?dm= / ?c=. Once per address, even when React runs the effect twice.
  const started = useRef("");
  useEffect(() => {
    const key = search.user ? `u${search.user}` : search.company ? `c${search.company}` : "";
    if (!key || started.current === key) return;
    started.current = key;
    setStartError("");
    const job = search.user
      ? socialApi.openDm(Number(search.user)).then((v) => `${BASE}?dm=${v.thread.id}`)
      : api.startChat(Number(search.company)).then((v) => `${BASE}?c=${v.thread.id}`);
    job.then((to) => { navigate(to, { replace: true }); void loadList(); },
                 (e) => { setStartError(message(e)); navigate(BASE, { replace: true }); })
      .finally(() => { started.current = ""; });
  }, [search.user, search.company, loadList]);
  const opening = !openKey && !!(search.user || search.company);

  // Back from a thread: to the list it was opened from (the browser's history), or to the list's address when the
  // thread was opened straight from a link (a notification, a Telegram message).
  const fromList = useRef(false);
  useEffect(() => { if (!openKey) fromList.current = false; }, [openKey]);
  const goBack = useCallback(() => {
    if (fromList.current) { fromList.current = false; window.history.back(); } else navigate(BASE, { replace: true });
  }, []);
  const open = (path: string) => {
    const replace = openKey !== null;          // moving between threads does not pile up history
    if (!replace) fromList.current = true;
    setStartError("");
    navigate(path, { replace });
  };
  useEffect(() => (openKey || opening ? backButton(goBack) : undefined), [openKey, opening, goBack]);

  // the open thread was loaded: its row shows what the server says now, and the menu badge is refreshed when
  // something was read
  const lists = useRef({ dms, requests, companies });
  useEffect(() => { lists.current = { dms, requests, companies }; });
  const onDmThread = useCallback((th: DmThread, incoming: boolean) => {
    const { dms: main, requests: req } = lists.current;
    if (main === null) { unreadCb.current(); return; }             // the first list load is on its way and brings it
    const inMain = main.find((x) => x.id === th.id), inReq = req.find((x) => x.id === th.id);
    const prev = inMain ?? inReq;
    if (!prev) {
      if (th.last) { void loadList(); unreadCb.current(); }       // a new thread got its first message
      return;
    }
    if (Boolean(inReq) !== th.is_request) void loadList();          // a request was accepted (or answered)
    else {
      const put = (list: DmThread[]) => list.map((x) => (x.id === th.id ? th : x));
      if (inMain) setDms((cur) => cur && put(cur)); else setRequests(put);
    }
    if (prev.unread > 0 || incoming) unreadCb.current();
  }, [loadList]);
  const onCoThread = useCallback((th: ChatThread, incoming: boolean) => {
    if (lists.current.companies === null) { unreadCb.current(); return; }
    const prev = lists.current.companies.find((x) => x.id === th.id);
    if (!prev) { void loadList(); unreadCb.current(); return; }
    setCompanies((cur) => cur && cur.map((x) => (x.id === th.id ? th : x)));
    if (prev.unread > 0 || incoming) unreadCb.current();
  }, [loadList]);
  const onAccepted = useCallback(() => { void loadList(); unreadCb.current(); }, [loadList]);
  const onGone = useCallback((id: number) => {
    setDms((cur) => cur && cur.filter((x) => x.id !== id));
    setRequests((cur) => cur.filter((x) => x.id !== id));
    unreadCb.current();
    goBack();
  }, [goBack]);

  const rows = useMemo(() => {
    void lang;                                                       // the deleted user's name is translated
    const main = (dms ?? []).map(dmRow), co = (companies ?? []).map(coRow);
    const pick = filter === "students" ? main : filter === "companies" ? co : filter === "requests" ? requests.map(dmRow) : [...main, ...co];
    return pick.filter((r) => matches(r.name, q)).sort((a, b) => stamp(b) - stamp(a) || b.id - a.id)
      .map((r) => (r.key === openKey && r.unread ? { ...r, unread: 0 } : r));   // the open thread is being read
  }, [dms, requests, companies, filter, q, lang, openKey]);
  const starts = filter === "all" || filter === "companies" ? canStart.filter((c) => matches(c.name, q)) : [];
  const loaded = dms !== null && companies !== null;
  const showRequestsEntry = loaded && !q.trim() && requests.length > 0 && (filter === "all" || filter === "students");

  async function startCompany(c: Startable) {
    try { const v = await api.startChat(c.id); open(`${BASE}?c=${v.thread.id}`); void loadList(); }
    catch (e) { setStartError(message(e)); }
  }

  return (
    <div className="co-page st-page dm-page">
      <PageHead title={t("dm.title")} sub={t("dm.sub")}
                actions={<button type="button" className="btn small ghost" onClick={() => navigate(PEOPLE)}><Icon name="edit" size={16} />{t("dm.new")}</button>} />
      <ErrorText error={startError || error} />
      <div className={`dm-shell ${openKey || opening ? "has-open" : ""}`}>
        <aside className="dm-list" aria-label={t("dm.title")}>
          <div className="dm-list-top">
            <label className="dm-search">
              <Icon name="search" size={16} />
              <input type="search" value={q} placeholder={t("dm.search")} aria-label={t("dm.search")} onChange={(e) => setQ(e.target.value)}
                     onKeyDown={(e) => { if (e.key === "Escape") setQ(""); }} />
              {q && <button type="button" className="dm-search-clear" aria-label={t("dm.search_clear")} onClick={() => setQ("")}><Icon name="close" size={14} /></button>}
            </label>
            <div className="dm-filters" role="tablist" aria-label={t("dm.filters")}>
              {FILTERS.map((f) => (
                <button key={f} type="button" role="tab" aria-selected={filter === f} className={`dm-filter ${filter === f ? "on" : ""}`} onClick={() => setFilter(f)}>
                  {t(`dm.f.${f}`)}
                  {f === "requests" && requests.length > 0 && <span className="dm-filter-n">{requests.length}</span>}
                </button>
              ))}
            </div>
          </div>
          <div className="dm-rows">
            {!loaded && <ListSkeleton />}
            {showRequestsEntry && (
              <button type="button" className="dm-row dm-req-entry" onClick={() => setFilter("requests")}>
                <span className="dm-req-ico"><Icon name="inbox" size={20} /></span>
                <span className="dm-row-main">
                  <span className="dm-row-line"><b className="dm-row-name">{t("dm.req_entry")}</b></span>
                  <span className="dm-row-line">
                    <span className="dm-row-text">{requests.length === 1
                      ? t("dm.req_entry_one", { name: requests[0].other.full_name })
                      : t("dm.req_entry_many", { name: requests[0].other.full_name, n: requests.length - 1 })}</span>
                    <span className="dm-badge">{requests.length}</span>
                  </span>
                </span>
              </button>
            )}
            {loaded && rows.map((r) => <ThreadRow key={r.key} row={r} on={r.key === openKey} onOpen={() => open(pathOf(r))} />)}
            {loaded && rows.length === 0 && (q.trim()
              ? <div className="dm-empty"><Icon name="search" size={24} /><b>{t("dm.empty.search", { q: q.trim() })}</b></div>
              : <Empty filter={filter} />)}
            {loaded && starts.length > 0 && (
              <div className="dm-start">
                <div className="dm-section">{t("st.msg.start")}</div>
                {starts.map((c) => (
                  <button key={c.id} type="button" className="dm-row" onClick={() => void startCompany(c)}>
                    <Avatar name={c.name} url={c.logo} className="square" />
                    <span className="dm-row-main">
                      <span className="dm-row-line"><b className="dm-row-name">{c.name}</b><span className="dm-tag">{t("dm.company")}</span></span>
                      <span className="dm-row-line"><span className="dm-row-text">{t("st.msg.start_hint")}</span></span>
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>
        </aside>
        <section className="dm-pane">
          {dmId ? <DmPane key={dmId} id={dmId} onBack={goBack} onThread={onDmThread} onAccepted={onAccepted} onGone={onGone} />
            : coId ? <CompanyPane key={coId} id={coId} onBack={goBack} onThread={onCoThread} />
            : opening ? <PaneLoading onBack={goBack} />
            : (
              <div className="dm-placeholder">
                <span className="dm-placeholder-ico"><Icon name="chat" size={28} /></span>
                <b>{t("st.msg.pick")}</b>
                <span className="hint">{t("dm.pick_hint")}</span>
              </div>
            )}
        </section>
      </div>
    </div>
  );
}

function ThreadRow({ row: r, on, onOpen }: { row: Row; on: boolean; onOpen: () => void }) {
  useLang();
  return (
    <button type="button" className={`dm-row ${on ? "on" : ""} ${r.unread > 0 ? "unread" : ""}`} onClick={onOpen} aria-current={on ? "true" : undefined}>
      <Avatar name={r.name} url={r.photo} className={r.kind === "co" ? "square" : ""} />
      <span className="dm-row-main">
        <span className="dm-row-line">
          <b className="dm-row-name">{r.name}</b>
          {r.verified && <Verified />}
          {r.kind === "co" && <span className="dm-tag">{t("dm.company")}</span>}
          <time className="dm-row-time" dateTime={r.at ?? undefined}>{listTime(r.at)}</time>
        </span>
        <span className="dm-row-line">
          <span className="dm-row-text">
            {r.closed && <span className="dm-row-lock" title={t("dm.closed")}><Icon name="lock" size={13} /></span>}
            {r.text == null ? t("st.msg.no_messages") : <>{r.mine && <span className="dm-you">{t("st.msg.you")}: </span>}{r.text}</>}
          </span>
          {r.unread > 0 ? <span className="dm-badge">{r.unread > 99 ? "99+" : r.unread}</span>
            : r.pending ? <span className="dm-wait">{t("dm.waiting")}</span> : null}
        </span>
      </span>
    </button>
  );
}

function Empty({ filter }: { filter: Filter }) {
  useLang();
  if (filter === "requests") {
    return <div className="dm-empty"><Icon name="inbox" size={26} /><b>{t("dm.empty.requests")}</b><span className="hint">{t("dm.empty.requests_hint")}</span></div>;
  }
  if (filter === "companies") {
    return (
      <div className="dm-empty">
        <Icon name="building" size={26} /><b>{t("dm.empty.companies")}</b><span className="hint">{t("st.msg.empty_student")}</span>
        <button type="button" className="btn small ghost" onClick={() => navigate(JOBS)}>{t("dm.empty.jobs")}</button>
      </div>
    );
  }
  return (
    <div className="dm-empty">
      <Icon name={filter === "students" ? "users" : "chat"} size={26} />
      <b>{filter === "students" ? t("dm.empty.students") : t("dm.empty.all")}</b>
      <span className="hint">{t("dm.empty.all_hint")}</span>
      <button type="button" className="btn small" onClick={() => navigate(PEOPLE)}><Icon name="search" size={16} />{t("dm.empty.find")}</button>
    </div>
  );
}

function ListSkeleton() {
  return (
    <div aria-busy="true">
      {[62, 48, 70, 54, 40].map((w) => (
        <div key={w} className="dm-row dm-skel">
          <span className="dm-skel-ava" />
          <span className="dm-skel-lines"><i style={{ width: `${w}%` }} /><i /></span>
        </div>
      ))}
    </div>
  );
}
