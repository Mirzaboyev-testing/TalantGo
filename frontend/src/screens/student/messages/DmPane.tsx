// An open thread with another student (docs/16-hamjamiyat.md 2.5): the person's name links to their page, a request
// waits for Qabul qilish / Rad etish / Bloklash (answering accepts it too), the one who started sees how many messages
// a request allows, and a closed thread says why in place of the message box. Refreshed every few seconds.
import { useCallback, useEffect, useRef, useState, type MouseEvent } from "react";
import { t, useLang } from "../../../i18n";
import { Icon } from "../../../icons";
import { everyVisible } from "../../../poll";
import { navigate } from "../../../router";
import { personPath, socialApi, type DmThread, type DmView } from "../../../socialApi";
import { ask, haptic } from "../../../tg";
import { Avatar, ErrorText, message, toast } from "../../../ui";
import { OverflowMenu, Verified, type MenuItem } from "../feedKit";
import { Composer, MessageList, PaneError, PaneHead, PaneLoading, mergeView, useLatest, useOutbox, type Msg } from "./kit";

const POLL_MS = 5000;

/** A plain click goes through the app's router; Ctrl/Cmd-click still opens a new tab. */
const goTo = (path: string) => (e: MouseEvent<HTMLAnchorElement>) => {
  if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  navigate(path);
};

export default function DmPane({ id, onBack, onThread, onAccepted, onGone }: {
  id: number;
  onBack: () => void;
  /** after every load: the thread as the server sees it now, and whether new messages from the other side came */
  onThread: (thread: DmThread, incoming: boolean) => void;
  onAccepted: () => void;
  /** the thread left the list: declined or blocked */
  onGone: (id: number) => void;
}) {
  useLang();
  const [view, setView] = useState<DmView | null>(null);
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");
  const [acting, setActing] = useState(false);
  const top = useRef(0);
  const first = useRef(true);
  const cb = useLatest({ onThread, onAccepted, onGone });

  const load = useCallback(async () => {
    try {
      const v = await socialApi.dm(id);
      const incoming = !first.current && v.messages.some((m) => !m.mine && m.id > top.current);
      first.current = false;
      top.current = v.messages.reduce((a, m) => Math.max(a, m.id), top.current);
      setView((cur) => mergeView(v, cur));
      setError("");
      cb.current.onThread(v.thread, incoming);
    } catch (e) { setError(message(e)); }
  }, [id, cb]);

  const outbox = useOutbox(async (text) => {
    const m = await socialApi.sendDm(id, text);
    top.current = Math.max(top.current, m.id);
    setView((cur) => cur && ({ ...cur, messages: cur.messages.some((x) => x.id === m.id) ? cur.messages : [...cur.messages, m] }));
    void load();                       // the server may have accepted the request or reached its limit
  });
  const busy = useLatest(outbox.busy);
  useEffect(() => {
    void load();
    return everyVisible(() => { if (!busy.current()) void load(); }, POLL_MS);
  }, [load, busy]);

  if (!view) return error ? <PaneError onBack={onBack} error={error} /> : <PaneLoading onBack={onBack} />;

  const th = view.thread;
  const other = th.other;
  const name = other.full_name || t("dm.deleted_user");

  async function act(run: () => Promise<void>) {
    setActing(true); setActionError("");
    try { await run(); } catch (e) { setActionError(message(e)); haptic("error"); } finally { setActing(false); }
  }
  const accept = () => act(async () => {
    const v = await socialApi.acceptDm(th.id);
    setView((cur) => mergeView(v, cur));
    haptic("success");
    toast(t("dm.accepted"));
    cb.current.onAccepted();
  });
  const decline = () => act(async () => {
    await socialApi.declineDm(th.id);
    toast(t("dm.declined"));
    cb.current.onGone(th.id);
  });
  const block = async () => {
    if (other.id == null || !(await ask(t("dm.block_confirm", { name })))) return;
    const who = other.id;
    await act(async () => {
      await socialApi.block(who);
      haptic("success");
      toast(t("dm.blocked", { name }));
      cb.current.onGone(th.id);
    });
  };

  const menu: MenuItem[] = other.id == null ? [] : [
    { label: t("dm.view_profile"), icon: "user", onClick: () => navigate(personPath(other.id!)) },
    { label: t("dm.block"), icon: "lock", onClick: () => void block(), danger: true },
  ];
  const whoInner = (
    <>
      <Avatar name={name} url={other.photo_url} />
      <span className="dm-head-text">
        <span className="dm-head-name"><b>{name}</b>{other.verified && <Verified />}</span>
        {other.study && <span className="dm-head-sub">{other.study}</span>}
      </span>
    </>
  );
  const messages: Msg[] = [...view.messages, ...outbox.shown];

  return (
    <>
      <PaneHead onBack={onBack}
                who={other.id != null
                  ? <a className="dm-head-who" href={personPath(other.id)} onClick={goTo(personPath(other.id))}>{whoInner}</a>
                  : <div className="dm-head-who">{whoInner}</div>}
                menu={<OverflowMenu items={menu} label={t("dm.menu")} />} />
      <MessageList messages={messages} hello={th.is_request ? undefined : t("dm.hello")}
                   onRetry={outbox.retry} onDiscard={outbox.discard} />
      <div className="dm-foot">
        <ErrorText error={actionError} />
        {th.is_request && (
          <div className="dm-request">
            <div className="dm-request-text">
              <b>{t("dm.request_title", { name })}</b>
              <span>{t("dm.request_hint")}</span>
            </div>
            <div className="dm-request-actions">
              <button type="button" className="btn small" disabled={acting} onClick={accept}><Icon name="tick" size={16} />{t("dm.accept")}</button>
              <button type="button" className="btn small ghost" disabled={acting} onClick={decline}>{t("dm.decline")}</button>
              {other.id != null && <button type="button" className="btn small bad" disabled={acting} onClick={() => void block()}>{t("dm.block")}</button>}
            </div>
          </div>
        )}
        {th.pending && view.can_write && (
          <div className="dm-note"><Icon name="clock" size={15} />{view.messages.length ? t("dm.pending_note") : t("dm.pending_first", { name })}</div>
        )}
        {view.can_write
          ? <Composer draftKey={`dm-${th.id}`} onSend={outbox.send} />
          : <div className="dm-locked"><Icon name="lock" size={16} /><span>{view.why_not}</span></div>}
      </div>
    </>
  );
}
