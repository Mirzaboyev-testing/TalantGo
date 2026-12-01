import { useEffect, useState } from "react";
import type { Me } from "../../api";
import { t, useLang } from "../../i18n";
import { Icon, type IconName } from "../../icons";
import { navigate, useSearch } from "../../router";
import Groups from "../Groups";
import { PageHead } from "../employer/kit";
import Events from "./Events";
import Feed from "./Feed";
import People from "./social/People";
import PersonPage from "./social/PersonPage";

type View = "feed" | "people" | "groups" | "events";
const SLUG: Record<View, string> = { feed: "", people: "odamlar", groups: "guruhlar", events: "tadbirlar" };
const fromSlug = (s: string): View | null => (s === "odamlar" ? "people" : s === "guruhlar" ? "groups"
  : s === "tadbirlar" || s === "events" ? "events" : null);

/**
 * "Hamjamiyat" (docs/16-hamjamiyat.md, 2026-12-01): the posts feed, people (search, follow, write), groups and events.
 * The address follows the tab (/talaba/hamjamiyat/odamlar …); a person's page is /talaba/hamjamiyat/odam/<id>.
 * The points rating moved to Topshiriqlar → Reyting (it was in both places).
 */
export default function Community({ me, joinCode, onUnreadChange, section, personId }: {
  me: Me; joinCode: string | null; onUnreadChange: () => void; section: string; personId: number | null;
}) {
  useLang();
  // the feed comes first (2026-11-19); a group invite (?join=) still opens the groups
  const search = useSearch();
  const initial = fromSlug(section) ?? (search.join && !search.post ? "groups" : "feed");
  const [view, setView] = useState<View>(initial);
  useEffect(() => { const v = fromSlug(section); if (v) setView(v); }, [section]);
  useEffect(() => { if (search.post) setView("feed"); }, [search.post]);   // /talaba/hamjamiyat?post=<id>
  const pick = (v: View) => {
    setView(v);
    navigate(`/talaba/hamjamiyat${SLUG[v] ? `/${SLUG[v]}` : ""}`, { replace: personId === null });
  };

  if (personId) return <PersonPage me={me} id={personId} onBack={() => (window.history.length > 1 ? window.history.back() : pick("people"))} />;

  const tabs: { id: View; label: string; icon: IconName }[] = [
    { id: "feed", label: t("sc.tab.feed"), icon: "megaphone" },
    { id: "people", label: t("sc.tab.people"), icon: "users" },
    { id: "groups", label: t("sc.tab.groups"), icon: "chat" },
    { id: "events", label: t("sc.tab.events"), icon: "calendar" },
  ];
  return (
    <div className="co-page st-page st-community">
      <PageHead title={t("nav.student.community")} sub={t("sc.community_sub")} />
      <div className="co-tabs">
        {tabs.map((x) => <button key={x.id} className={view === x.id ? "on" : ""} onClick={() => pick(x.id)}><Icon name={x.icon} size={16} />{x.label}</button>)}
      </div>
      {view === "feed" && <Feed me={me} />}
      {view === "people" && <People me={me} />}
      {view === "groups" && <div className="st-legacy-left"><Groups joinCode={joinCode} onUnreadChange={onUnreadChange} /></div>}
      {view === "events" && <Events embedded />}
    </div>
  );
}
