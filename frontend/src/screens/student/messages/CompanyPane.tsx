// An open thread with a company (student panel v2, phase 3; the old links in notifications use ?c=<id>): the company
// writes after the student applied or accepted its request, and the student can close the thread and open it again.
import { useCallback, useEffect, useRef, useState } from "react";
import { api, type ChatThread, type DirectView } from "../../../api";
import { t, useLang } from "../../../i18n";
import { everyVisible } from "../../../poll";
import { Avatar, ErrorText, message } from "../../../ui";
import { OverflowMenu, type MenuItem } from "../feedKit";
import { Composer, MessageList, PaneError, PaneHead, PaneLoading, mergeView, useLatest, useOutbox, type Msg } from "./kit";

const POLL_MS = 8000;

export default function CompanyPane({ id, onBack, onThread }: {
  id: number;
  onBack: () => void;
  onThread: (thread: ChatThread, incoming: boolean) => void;
}) {
  useLang();
  const [view, setView] = useState<DirectView | null>(null);
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");
  const top = useRef(0);
  const first = useRef(true);
  const cb = useLatest(onThread);

  const load = useCallback(async () => {
    try {
      const v = await api.chat(id);
      const incoming = !first.current && v.messages.some((m) => m.side === "company" && m.id > top.current);
      first.current = false;
      top.current = v.messages.reduce((a, m) => Math.max(a, m.id), top.current);
      setView((cur) => mergeView(v, cur));
      setError("");
      cb.current(v.thread, incoming);
    } catch (e) { setError(message(e)); }
  }, [id, cb]);

  const outbox = useOutbox(async (text) => {
    const m = await api.sendChat(id, text);
    top.current = Math.max(top.current, m.id);
    setView((cur) => cur && ({ ...cur, messages: cur.messages.some((x) => x.id === m.id) ? cur.messages : [...cur.messages, m] }));
    void load();                       // writing opens a closed thread again
  });
  const busy = useLatest(outbox.busy);
  useEffect(() => {
    void load();
    return everyVisible(() => { if (!busy.current()) void load(); }, POLL_MS);
  }, [load, busy]);

  if (!view) return error ? <PaneError onBack={onBack} error={error} /> : <PaneLoading onBack={onBack} />;
  const th = view.thread;

  async function toggleClose() {
    setActionError("");
    try { await api.closeChat(th.id, !th.closed); await load(); } catch (e) { setActionError(message(e)); }
  }
  const menu: MenuItem[] = [{ label: th.closed ? t("st.msg.reopen") : t("st.msg.close"), icon: th.closed ? "chat" : "lock", onClick: () => void toggleClose() }];
  const messages: Msg[] = [
    ...view.messages.map((m) => ({ id: m.id, mine: m.side === "student", text: m.text, at: m.at, author: m.side === "company" ? m.sender || undefined : undefined })),
    ...outbox.shown,
  ];

  return (
    <>
      <PaneHead onBack={onBack}
                who={(
                  <div className="dm-head-who">
                    <Avatar name={th.company} url={th.company_logo} className="square" />
                    <span className="dm-head-text">
                      <span className="dm-head-name"><b>{th.company}</b><span className="dm-tag">{t("dm.company")}</span></span>
                      <span className="dm-head-sub">{t("st.msg.company_hint")}</span>
                    </span>
                  </div>
                )}
                menu={<OverflowMenu items={menu} label={t("dm.menu")} />} />
      <MessageList messages={messages} hello={t("st.msg.hello_student")} onRetry={outbox.retry} onDiscard={outbox.discard} />
      <div className="dm-foot">
        <ErrorText error={actionError} />
        {th.closed && <div className="dm-note">{t("st.msg.closed_student")}</div>}
        {view.can_write && <Composer draftKey={`co-${th.id}`} onSend={outbox.send} />}
      </div>
    </>
  );
}
