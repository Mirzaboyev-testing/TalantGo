// Pieces shared by the two thread panes of «Xabarlar» (docs/16-hamjamiyat.md): times and day labels in Tashkent time,
// a name search that reads Cyrillic as Latin, the bubble list with day separators, the composer (Enter sends, a draft
// is kept per thread) and the outbox that shows a message at once and sends them one after another.
import { Fragment, useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { formatDateTime, t, useLang } from "../../../i18n";
import { Icon } from "../../../icons";
import { autoGrow, message, sendsOnEnter } from "../../../ui";
import { linkify } from "../feedKit";

const TZ = "Asia/Tashkent";
const DAY = 86_400_000;
const dayOf = (ms: number) => formatDateTime(new Date(ms).toISOString(), false);   // 02.12.2026 in Tashkent

/** 14:05 in Tashkent time. */
export const clock = (iso: string) =>
  new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: TZ });

/** The list's time: 14:05 today, "Kecha", 28.11 this year, 28.11.2025 before. */
export function listTime(iso: string | null): string {
  if (!iso) return "";
  const ms = Date.parse(iso), now = Date.now(), day = dayOf(ms), today = dayOf(now);
  if (day === today) return clock(iso);
  if (day === dayOf(now - DAY)) return t("dm.yesterday");
  return day.slice(6) === today.slice(6) ? day.slice(0, 5) : day;
}

/** The separator between days in a thread: "Bugun", "Kecha" or the date. */
export function dayLabel(iso: string): string {
  const day = dayOf(Date.parse(iso)), now = Date.now();
  if (day === dayOf(now)) return t("dm.today");
  if (day === dayOf(now - DAY)) return t("dm.yesterday");
  return day;
}

const CYR: Record<string, string> = {
  а: "a", б: "b", в: "v", г: "g", д: "d", е: "e", ё: "yo", ж: "j", з: "z", и: "i", й: "y", к: "k", л: "l", м: "m",
  н: "n", о: "o", п: "p", р: "r", с: "s", т: "t", у: "u", ф: "f", х: "x", ц: "ts", ч: "ch", ш: "sh", щ: "sh", ъ: "",
  ы: "i", ь: "", э: "e", ю: "yu", я: "ya", ў: "o", қ: "q", ғ: "g", ҳ: "h",
};
/** A name reduced for search: lower case, Cyrillic read as Latin, no apostrophes, "iye" as "ie" (Aliyev = Алиев). */
const fold = (s: string) => [...s.toLowerCase()].map((ch) => CYR[ch] ?? ch).join("")
  .replace(/[ʻʼ‘’'`´]/g, "").replace(/iy(?=[aeou])/g, "i").replace(/\s+/g, " ").trim();
/** Whether a name matches what was typed in the search box. */
export const matches = (name: string, q: string) => !q.trim() || fold(name).includes(fold(q));

/** One message as the bubble list draws it; `state` marks one still in the outbox. */
export interface Msg { id: number | string; mine: boolean; text: string; at: string; author?: string; state?: "sending" | "failed"; error?: string }

/** Joins a freshly loaded thread with the one on screen: messages sent meanwhile (newer than the load) stay. */
export function mergeView<V extends { thread: { id: number }; messages: { id: number }[] }>(fresh: V, cur: V | null): V {
  if (!cur || cur.thread.id !== fresh.thread.id) return fresh;
  const top = fresh.messages.reduce((a, m) => Math.max(a, m.id), 0);
  const extra = cur.messages.filter((m) => m.id > top);
  return extra.length ? { ...fresh, messages: [...fresh.messages, ...extra] } : fresh;
}

/** The latest value of a callback, for effects and timers that must not restart when the parent re-renders. */
export function useLatest<T>(value: T) {
  const ref = useRef(value);
  useEffect(() => { ref.current = value; });
  return ref;
}

const GROUP_MS = 5 * 60_000;
const joins = (a: Msg | undefined, b: Msg | undefined) => !!a && !!b && a.mine === b.mine && a.author === b.author
  && dayOf(Date.parse(a.at)) === dayOf(Date.parse(b.at)) && Math.abs(Date.parse(b.at) - Date.parse(a.at)) < GROUP_MS;

/** The bubbles with day separators; messages close together from one side are drawn as a group. Stays at the bottom
 * while the reader is there, and jumps there when they send something. */
export function MessageList({ messages, hello, onRetry, onDiscard }: {
  messages: Msg[]; hello?: ReactNode; onRetry?: (id: Msg["id"]) => void; onDiscard?: (id: Msg["id"]) => void;
}) {
  useLang();
  const box = useRef<HTMLDivElement>(null);
  const stick = useRef(true);
  const last = messages[messages.length - 1];
  useLayoutEffect(() => {
    const el = box.current;
    if (el && (stick.current || last?.mine)) el.scrollTop = el.scrollHeight;
  }, [messages.length, last?.id, last?.mine]);
  return (
    <div ref={box} className="dm-messages" role="log" aria-live="polite"
         onScroll={(e) => { const el = e.currentTarget; stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80; }}>
      {messages.length === 0 && hello && <div className="dm-hello">{hello}</div>}
      {messages.map((m, i) => {
        const prev = messages[i - 1], next = messages[i + 1];
        const newDay = !prev || dayOf(Date.parse(prev.at)) !== dayOf(Date.parse(m.at));
        const joinPrev = joins(prev, m), joinNext = joins(m, next);
        return (
          <Fragment key={m.id}>
            {newDay && <div className="dm-day"><span>{dayLabel(m.at)}</span></div>}
            <div className={`dm-bubble ${m.mine ? "mine" : ""} ${joinPrev ? "join-prev" : ""} ${joinNext ? "join-next" : ""} ${m.state ?? ""}`}>
              {!m.mine && m.author && !joinPrev && <div className="dm-author">{m.author}</div>}
              <span className="dm-text">{linkify(m.text)}</span>
              <span className="dm-meta" title={m.state === "sending" ? t("dm.sending") : formatDateTime(m.at)}>
                {m.state === "sending" && <Icon name="clock" size={12} />}
                {m.state === "failed" && <Icon name="help" size={12} />}
                {clock(m.at)}
              </span>
            </div>
            {m.state === "failed" && (
              <div className="dm-failed" role="alert">
                <span>{m.error || t("dm.failed")}</span>
                {onRetry && <button type="button" onClick={() => onRetry(m.id)}>{t("dm.retry")}</button>}
                {onDiscard && <button type="button" onClick={() => onDiscard(m.id)}>{t("dm.discard")}</button>}
              </div>
            )}
          </Fragment>
        );
      })}
    </div>
  );
}

const drafts = new Map<string, string>();      // unsent text per thread, kept while the app is open

/** The message box: Enter sends on a computer, Shift+Enter (or Enter on a phone) starts a new line. */
export function Composer({ draftKey, onSend }: { draftKey: string; onSend: (text: string) => void }) {
  useLang();
  const [text, setText] = useState(() => drafts.get(draftKey) ?? "");
  const box = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    if (el.value) autoGrow(el);
    if (window.matchMedia("(pointer: fine)").matches) el.focus({ preventScroll: true });
  }, []);
  const change = (v: string) => { setText(v); if (v) drafts.set(draftKey, v); else drafts.delete(draftKey); };
  const submit = () => {
    const body = text.trim();
    if (!body) return;
    onSend(body);
    change("");
    if (box.current) { box.current.style.height = "auto"; box.current.focus(); }
  };
  return (
    <form className="dm-compose" onSubmit={(e) => { e.preventDefault(); submit(); }}>
      <textarea ref={box} rows={1} value={text} maxLength={2000} placeholder={t("st.msg.write")} aria-label={t("st.msg.write")}
                onChange={(e) => { change(e.target.value); autoGrow(e.target); }}
                onKeyDown={(e) => { if (sendsOnEnter(e)) { e.preventDefault(); submit(); } }} />
      <button className="dm-send" type="submit" disabled={!text.trim()} aria-label={t("s.common.send")} title={t("s.common.send")}>
        <Icon name="send" size={18} />
      </button>
    </form>
  );
}

interface Pending { key: string; text: string; at: string; failed: boolean; error?: string }

/** Messages typed but not yet confirmed by the server: shown at once, sent in order, a failed one can be resent. */
export function useOutbox(deliver: (text: string) => Promise<void>) {
  const [items, setItems] = useState<Pending[]>([]);
  const busy = useRef(0);
  const chain = useRef<Promise<void>>(Promise.resolve());
  const latest = useLatest(deliver);
  const run = useCallback((item: Pending) => {
    busy.current += 1;
    setItems((cur) => cur.map((x) => (x.key === item.key ? { ...x, failed: false, error: undefined } : x)));
    chain.current = chain.current.then(async () => {
      try {
        await latest.current(item.text);
        setItems((cur) => cur.filter((x) => x.key !== item.key));
      } catch (e) {
        setItems((cur) => cur.map((x) => (x.key === item.key ? { ...x, failed: true, error: message(e) } : x)));
      } finally { busy.current -= 1; }
    });
  }, [latest]);
  const send = useCallback((text: string) => {
    const item = { key: `out-${Date.now()}-${Math.random().toString(36).slice(2)}`, text, at: new Date().toISOString(), failed: false };
    setItems((cur) => [...cur, item]);
    run(item);
  }, [run]);
  const retry = useCallback((key: Msg["id"]) => { const it = items.find((x) => x.key === key); if (it) run(it); }, [items, run]);
  const discard = useCallback((key: Msg["id"]) => setItems((cur) => cur.filter((x) => x.key !== key)), []);
  const shown: Msg[] = items.map((x) => ({ id: x.key, mine: true, text: x.text, at: x.at, state: x.failed ? "failed" : "sending", error: x.error }));
  return { shown, send, retry, discard, busy: () => busy.current > 0 };
}

/** The header of an open thread: back arrow (phone), who it is with, and the "⋯" menu. */
export function PaneHead({ onBack, who, menu }: { onBack: () => void; who: ReactNode; menu?: ReactNode }) {
  useLang();
  return (
    <header className="dm-head">
      <button type="button" className="dm-back" aria-label={t("common.back")} title={t("common.back")} onClick={onBack}>
        <Icon name="back" size={20} />
      </button>
      {who}
      {menu}
    </header>
  );
}

/** A thread that is still loading: the header's place and a few grey bubbles. */
export function PaneLoading({ onBack }: { onBack: () => void }) {
  useLang();
  return (
    <>
      <PaneHead onBack={onBack} who={<div className="dm-head-who"><span className="dm-skel-ava" /><span className="dm-skel-lines"><i /><i /></span></div>} />
      <div className="dm-messages" aria-busy="true" aria-label={t("common.loading")}>
        <div className="dm-skel-bubble" style={{ width: "46%" }} />
        <div className="dm-skel-bubble mine" style={{ width: "34%" }} />
        <div className="dm-skel-bubble" style={{ width: "58%" }} />
      </div>
    </>
  );
}

/** A thread that could not be opened. */
export function PaneError({ onBack, error }: { onBack: () => void; error: string }) {
  useLang();
  return (
    <>
      <PaneHead onBack={onBack} who={<div className="dm-head-who" />} />
      <div className="dm-placeholder"><span className="dm-placeholder-ico"><Icon name="chat" size={26} /></span><b>{t("dm.not_found")}</b><span className="hint">{error}</span></div>
    </>
  );
}
