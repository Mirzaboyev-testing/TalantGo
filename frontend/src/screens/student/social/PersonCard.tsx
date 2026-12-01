// A student in Hamjamiyat (docs/16-hamjamiyat.md §2.7): the grid card of «Odamlar» and the one-line row of the
// followers sheet and the home «Tanishing» card. Photo, name and tick, headline or study line, followers count,
// «Sizni kuzatadi», Kuzatish and Yozish. The card opens the person's page; the buttons do their own thing.
// No phone or Telegram here: they are only on the person's page, and only when the person opened them.
import type { MouseEvent } from "react";
import { t, useLang } from "../../../i18n";
import { Icon } from "../../../icons";
import { navigate } from "../../../router";
import { messagePath, personPath, type FollowState, type PersonCard as Person } from "../../../socialApi";
import { Avatar, nameTone } from "../../../ui";
import FollowButton from "./FollowButton";
import "./social.css";

/** A soft wash in the person's own avatar hue (same name, same colour everywhere), for a missing cover. */
export function softCover(name: string): React.CSSProperties {
  const hue = Number(/hsl\((\d+)/.exec(nameTone(name).background)?.[1] ?? 145);
  return {
    backgroundImage: `radial-gradient(420px 160px at 88% 0%, hsl(${(hue + 40) % 360} 80% 88% / .9), transparent 70%),
      linear-gradient(135deg, hsl(${hue} 62% 86%), hsl(${(hue + 25) % 360} 70% 93%) 60%, hsl(${(hue + 50) % 360} 75% 96%))`,
  };
}

/** Clicks on the card open the page, but not clicks on its buttons and links (they handle themselves). */
export function openFrom(e: MouseEvent, id: number) {
  if ((e.target as HTMLElement).closest("button, a, input, select")) return;
  navigate(personPath(id));
}

/** In-app link to a person's page (keeps a real href for a new tab and screen readers). */
export function PersonLink({ id, className, children, label, onOpen }: {
  id: number; className?: string; children: React.ReactNode; label?: string; onOpen?: () => void;
}) {
  return (
    <a className={className} href={personPath(id)} aria-label={label}
       onClick={(e) => { if (e.metaKey || e.ctrlKey || e.shiftKey) return; e.preventDefault(); onOpen?.(); navigate(personPath(id)); }}>
      {children}
    </a>
  );
}

export function VerifiedTick({ size = 15 }: { size?: number }) {
  useLang();
  return <span className="sc-tick" title={t("fd.verified")} aria-label={t("fd.verified")}><Icon name="verified" size={size} /></span>;
}

/** «Sizni kuzatadi», or «Bir-biringizni kuzatasiz» when I follow back. */
export function FollowsChip({ person }: { person: Pick<Person, "following" | "follows_me"> }) {
  useLang();
  if (!person.follows_me) return null;
  return (
    <span className={`sc-chip ${person.following ? "mutual" : ""}`}>
      <Icon name={person.following ? "users" : "user"} size={12} />
      {person.following ? t("sc.mutual") : t("sc.follows_you")}
    </span>
  );
}

/** "TDIU · Iqtisodiyot · 3-kurs" that breaks only between its parts (never inside "3-kurs"). */
export function StudyLine({ text }: { text: string }) {
  const parts = text.split(" · ").filter(Boolean);
  return <>{parts.map((x, i) => <span key={i} className="sc-nowrap">{x}{i < parts.length - 1 ? " ·" : ""}{i < parts.length - 1 ? " " : ""}</span>)}</>;
}

const write = (id: number) => (e: MouseEvent) => { e.stopPropagation(); navigate(messagePath(id)); };
const patchFollow = (s: FollowState): Partial<Person> => ({ following: s.following, followers_n: s.followers_n });

export default function PersonCard({ person: p, onChange }: { person: Person; onChange: (id: number, patch: Partial<Person>) => void }) {
  useLang();
  const sub = p.headline || p.study;
  return (
    <article className="sc-card" onClick={(e) => openFrom(e, p.id)}>
      <div className="sc-card-cover" style={softCover(p.full_name)} aria-hidden="true" />
      <PersonLink id={p.id} className="sc-card-avatar" label={t("sc.open_person", { name: p.full_name })}>
        <Avatar name={p.full_name} url={p.photo_url} />
      </PersonLink>
      <div className="sc-card-body">
        <PersonLink id={p.id} className="sc-card-name">
          <span className="sc-name-text">{p.full_name}</span>{p.verified && <VerifiedTick />}
        </PersonLink>
        {sub && <div className="sc-card-sub">{p.headline || <StudyLine text={p.study} />}</div>}
        {p.headline && p.study && <div className="sc-card-study">{p.study}</div>}
        <div className="sc-card-meta">
          <span><Icon name="users" size={13} />{t("sc.followers_n", { n: p.followers_n })}</span>
        </div>
        <FollowsChip person={p} />
      </div>
      <div className="sc-card-actions">
        <FollowButton id={p.id} following={p.following} followsMe={p.follows_me} followersN={p.followers_n}
                      onChange={(s) => onChange(p.id, patchFollow(s))} short className="sc-grow" />
        <button type="button" className="btn small ghost sc-write" onClick={write(p.id)} aria-label={t("sc.write")} title={t("sc.write")}>
          <Icon name="send" size={15} /><span className="sc-write-label">{t("sc.write")}</span>
        </button>
      </div>
    </article>
  );
}

/** One line: photo, name, headline or study, and the follow button (none for myself). */
export function PersonRow({ person: p, meId, onChange, onOpen }: {
  person: Person; meId: number; onChange: (id: number, patch: Partial<Person>) => void; onOpen?: () => void;
}) {
  useLang();
  const isMe = p.id === meId;
  return (
    <div className="sc-row" onClick={(e) => { if ((e.target as HTMLElement).closest("button, a")) return; onOpen?.(); navigate(personPath(p.id)); }}>
      <PersonLink id={p.id} className="sc-row-avatar" label={t("sc.open_person", { name: p.full_name })} onOpen={onOpen}>
        <Avatar name={p.full_name} url={p.photo_url} />
      </PersonLink>
      <div className="sc-row-text">
        <PersonLink id={p.id} className="sc-row-name" onOpen={onOpen}>
          <span className="sc-name-text">{p.full_name}</span>{p.verified && <VerifiedTick size={14} />}
        </PersonLink>
        {(p.headline || p.study) && <div className="sc-row-sub">{p.headline || p.study}</div>}
        {p.follows_me && !isMe && <FollowsChip person={p} />}
      </div>
      {isMe ? <span className="sc-you">{t("sc.you")}</span> : (
        <FollowButton id={p.id} following={p.following} followsMe={p.follows_me} followersN={p.followers_n}
                      onChange={(s) => onChange(p.id, patchFollow(s))} />
      )}
    </div>
  );
}
