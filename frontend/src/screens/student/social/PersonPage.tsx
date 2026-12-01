// A student's page in Hamjamiyat (docs/16-hamjamiyat.md §2.8), /talaba/hamjamiyat/odam/<id>: cover, photo, name and
// tick, headline and study; Kuzatuvchilar · Kuzatilmoqda · Ball; Kuzatish, «Xabar yozish» and «…» (block). Then the
// public part of the CV (no files): about, skills, job fields, languages, experience, projects, certificates, and
// the person's posts. Phone and Telegram only when the person opened them. My own page offers «Profilni tahrirlash».
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { absoluteUrl, api, ApiError, formatPhone, loadCatalog, type Catalog, type Me, type Post } from "../../../api";
import { formatDateTime, t, useLang } from "../../../i18n";
import { Icon, type IconName } from "../../../icons";
import { courseText } from "../../../labels";
import { navigate } from "../../../router";
import { messagePath, personPath, socialApi, type PersonProfile } from "../../../socialApi";
import { ask, haptic, insideTelegram, openLink } from "../../../tg";
import { ErrorText, initials, message, nameTone, toast } from "../../../ui";
import { EmptyState } from "../../employer/kit";
import { OverflowMenu, type MenuItem } from "../feedKit";
import PostCard, { type PostPatch } from "../PostCard";
import { TrustBadge } from "../StudentProfile";
import { FIELD_ICONS, fieldLabel } from "../StudentSignup";
import FollowButton from "./FollowButton";
import FollowList, { type FollowTab } from "./FollowList";
import { FollowsChip, VerifiedTick, softCover } from "./PersonCard";
import "./social.css";

const PEOPLE_PATH = "/talaba/hamjamiyat/odamlar";
const POSTS_PAGE = 10;
const date = (iso: string | null | undefined) => (iso ? formatDateTime(iso, false) : "");
const range = (from: string | null | undefined, to: string | null | undefined, open = false) =>
  from ? `${date(from)} — ${to ? date(to) : open ? t("st.pf.now") : ""}`.replace(/ — $/, "") : "";

/** Outside links: a new tab on the website, Telegram's own browser inside the Mini App. */
function External({ href, className, children }: { href: string; className?: string; children: ReactNode }) {
  const url = /^https?:\/\//i.test(href) ? href : `https://${href}`;
  return (
    <a className={className} href={url} target="_blank" rel="noopener noreferrer nofollow"
       onClick={(e) => { e.stopPropagation(); if (insideTelegram) { e.preventDefault(); openLink(url); } }}>{children}</a>
  );
}

function Section({ title, icon, className = "", children }: { title: string; icon: IconName; className?: string; children: ReactNode }) {
  return (
    <section className={`co-card sc-sec ${className}`}>
      <div className="co-card-head">
        <b className="sc-sec-title"><span className="st-about-icon"><Icon name={icon} size={16} /></span>{title}</b>
      </div>
      {children}
    </section>
  );
}

function PageSkeleton() {
  return (
    <div className="sc-person-skel" aria-hidden="true">
      <div className="st-pf-head">
        <div className="sc-skel-cover" />
        <div className="sc-skel-head-body">
          <span className="sc-skel-avatar huge" />
          <span className="sc-skel-lines"><i /><i /><i className="short" /></span>
        </div>
      </div>
      <div className="st-skeleton-grid"><span /><span /></div>
    </div>
  );
}

export default function PersonPage({ me, id, onBack }: { me: Me; id: number; onBack: () => void }) {
  useLang();
  const [p, setP] = useState<PersonProfile | null>(null);
  const [missing, setMissing] = useState(false);
  const [error, setError] = useState("");
  const [list, setList] = useState<FollowTab | null>(null);
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => { loadCatalog().then(setCatalog, () => {}); }, []);
  const load = useCallback(async () => {
    try {
      const r = await socialApi.person(id);
      setP(r); setMissing(false); setError("");
    } catch (e) {
      if (e instanceof ApiError && (e.status === 404 || e.status === 422)) setMissing(true);
      else setError(message(e));
    }
  }, [id]);
  useEffect(() => {
    setP(null); setMissing(false); setError(""); setList(null);
    void load();
  }, [load]);

  const back = (
    <button type="button" className="sc-back" onClick={onBack}><Icon name="back" size={18} />{t("common.back")}</button>
  );

  if (missing) {
    return (
      <div className="co-page st-page sc-person">
        {back}
        <EmptyState icon="user" title={t("sc.pp.not_found")} text={t("sc.pp.not_found_text")}
                    action={<button type="button" className="btn small" onClick={() => navigate(PEOPLE_PATH)}><Icon name="users" size={16} />{t("sc.pp.to_people")}</button>} />
      </div>
    );
  }
  if (!p) {
    return (
      <div className="co-page st-page sc-person">
        {back}
        {error ? (
          <div className="co-card sc-error">
            <ErrorText error={error} />
            <button type="button" className="btn small ghost" onClick={() => { setError(""); void load(); }}>{t("sc.people.retry")}</button>
          </div>
        ) : <PageSkeleton />}
      </div>
    );
  }

  const study = [p.university_name || p.university, p.faculty, courseText(p.course)].filter(Boolean).join(" · ");
  const patch = (x: Partial<PersonProfile>) => setP((cur) => (cur ? { ...cur, ...x } : cur));

  async function block() {
    if (!p || !(await ask(t("sc.pp.block_ask", { name: p.full_name })))) return;
    setBusy(true);
    try {
      await socialApi.block(p.id);
      haptic("success");
      toast(t("sc.pp.blocked_toast", { name: p.full_name }));
      await load();
    } catch (e) { toast(message(e), "error"); }
    finally { setBusy(false); }
  }
  async function unblock() {
    if (!p) return;
    setBusy(true);
    try {
      await socialApi.unblock(p.id);
      toast(t("sc.pp.unblocked_toast", { name: p.full_name }));
      await load();
    } catch (e) { toast(message(e), "error"); }
    finally { setBusy(false); }
  }
  async function copyLink() {
    try {
      await navigator.clipboard.writeText(absoluteUrl(personPath(id)));
      toast(t("sc.pp.link_copied"));
    } catch (e) { toast(message(e), "error"); }
  }

  const menu: MenuItem[] = [{ label: t("sc.pp.copy_link"), icon: "copy", onClick: copyLink }];
  if (!p.is_me) {
    menu.push(p.blocked
      ? { label: t("sc.pp.unblock"), icon: "lock", onClick: unblock }
      : { label: t("sc.pp.block"), icon: "lock", onClick: block, danger: true });
  }

  const hasContacts = Boolean(p.phone || p.telegram || p.github_url || p.linkedin_url);
  const fields = p.job_fields.filter((k) => k !== "other" || p.job_fields.length === 1);
  const hasSide = hasContacts || p.skills.length > 0 || fields.length > 0 || p.languages.length > 0;

  return (
    <div className="co-page st-page sc-person">
      {back}
      <section className="st-pf-head sc-head">
        <div className="st-pf-cover sc-cover" style={p.cover_url ? { backgroundImage: `url(${p.cover_url})` } : softCover(p.full_name)} />
        <div className="st-pf-body">
          <div className="st-pf-avatar sc-avatar">
            {p.photo_url ? <img src={p.photo_url} alt="" /> : <span className="st-pf-initials" style={nameTone(p.full_name)}>{initials(p.full_name)}</span>}
          </div>
          <div className="st-pf-main">
            <div className="st-pf-title">
              <div style={{ minWidth: 0 }}>
                <h1>{p.full_name}{p.verified && <VerifiedTick size={20} />}</h1>
                {p.headline && <div className="st-pf-headline">{p.headline}</div>}
                <div className="st-pf-meta">
                  {study && <span><Icon name="school" size={15} />{study}</span>}
                  {p.graduation_year && <span><Icon name="calendar" size={15} />{t("sc.pp.grad", { year: p.graduation_year })}</span>}
                </div>
                {!p.is_me && !p.blocked && <div className="sc-head-chip"><FollowsChip person={p} /></div>}
              </div>
              <div className="st-pf-actions sc-actions">
                {p.is_me ? (
                  <button type="button" className="btn small" onClick={() => navigate("/talaba/profil")}><Icon name="edit" size={16} />{t("sc.pp.edit")}</button>
                ) : p.blocked ? null : (
                  <>
                    <FollowButton id={p.id} following={p.following} followsMe={p.follows_me} followersN={p.followers_n} size="normal"
                                  onChange={(s) => patch({ following: s.following, followers_n: s.followers_n })} />
                    {p.can_message && (
                      <button type="button" className="btn ghost sc-msg" onClick={() => navigate(messagePath(p.id))}>
                        <Icon name="send" size={17} /><span className="sc-msg-long">{t("sc.pp.message")}</span><span className="sc-msg-short">{t("sc.write")}</span>
                      </button>
                    )}
                  </>
                )}
                <div className="sc-menu"><OverflowMenu items={menu} label={t("sc.pp.menu")} /></div>
              </div>
            </div>
          </div>
        </div>
        <div className="sc-counts">
          <button type="button" onClick={() => setList("followers")} disabled={p.blocked}>
            <b>{p.followers_n}</b><span>{t("sc.followers")}</span>
          </button>
          <button type="button" onClick={() => setList("following")} disabled={p.blocked}>
            <b>{p.following_n}</b><span>{t("sc.following_n")}</span>
          </button>
          <div><b>{p.points}</b><span>{t("sc.points")}</span></div>
        </div>
      </section>

      {p.blocked && (
        <div className="co-card sc-blocked">
          <span className="sc-blocked-icon"><Icon name="lock" size={20} /></span>
          <div className="grow">
            <b>{t("sc.pp.blocked_title")}</b>
            <p className="hint">{t("sc.pp.blocked_text")}</p>
          </div>
          <button type="button" className="btn small ghost" disabled={busy} onClick={unblock}>{t("sc.pp.unblock")}</button>
        </div>
      )}

      <div className={`sc-layout ${hasSide ? "" : "single"}`}>
        <div className="sc-main">
          {(p.bio || p.goals.length > 0) && (
            <Section title={t("sc.pp.about")} icon="user" className="sc-o-about">
              {p.bio && <p className="st-pre sc-bio">{p.bio}</p>}
              {p.goals.length > 0 && (
                <div className="sc-goals">
                  <span className="hint">{t("sc.pp.goals")}</span>
                  <div className="sc-tags">{p.goals.map((g) => <span key={g} className="co-tag"><Icon name="target" size={13} />{g}</span>)}</div>
                </div>
              )}
            </Section>
          )}

          {p.experience.length > 0 && (
            <Section title={t("sc.pp.experience")} icon="briefcase" className="sc-o-exp">
              <ol className="st-timeline">
                {p.experience.map((o) => (
                  <li key={o.id}>
                    <span className="st-timeline-dot"><Icon name="building" size={16} /></span>
                    <div className="grow" style={{ minWidth: 0 }}>
                      <div className="sc-exp-top">
                        <div style={{ minWidth: 0 }}>
                          <b>{o.position || t(`outcome.kind.${o.kind}`)}</b>
                          <div>{o.company} · <span className="hint">{t(`outcome.kind.${o.kind}`)}</span></div>
                          {o.started_on && <div className="hint">{range(o.started_on, o.ended_on, true)}</div>}
                        </div>
                        <TrustBadge trust={o.trust ?? (o.confirmed ? "company" : "self")} />
                      </div>
                      {o.description && <p className="st-pre sc-exp-desc">{o.description}</p>}
                    </div>
                  </li>
                ))}
              </ol>
            </Section>
          )}

          {p.projects.length > 0 && (
            <Section title={t("sc.pp.projects")} icon="grid" className="sc-o-proj">
              <div className="st-pf-grid">
                {p.projects.map((pr) => {
                  const body = (
                    <>
                      <div className="st-pf-shot" style={pr.cover_url ? { backgroundImage: `url(${pr.cover_url})` } : undefined}>
                        {!pr.cover_url && <Icon name="grid" size={28} />}
                      </div>
                      <div className="st-pf-card-body">
                        <b>{pr.title}</b>
                        {(pr.org || pr.date_from) && <span className="hint">{[pr.org, range(pr.date_from, pr.date_to)].filter(Boolean).join(" · ")}</span>}
                        {pr.description && <p className="sc-proj-desc">{pr.description}</p>}
                        {pr.skills.length > 0 && <div className="st-pf-skills">{pr.skills.slice(0, 5).map((s) => <span key={s}>{s}</span>)}</div>}
                        {pr.link && <span className="sc-proj-link"><Icon name="link" size={14} />{t("sc.pp.open")}</span>}
                      </div>
                    </>
                  );
                  return pr.link
                    ? <External key={pr.id} href={pr.link} className="st-pf-card sc-proj">{body}</External>
                    : <div key={pr.id} className="st-pf-card sc-proj static">{body}</div>;
                })}
              </div>
            </Section>
          )}

          {p.certificates.length > 0 && (
            <Section title={t("sc.pp.certificates")} icon="award" className="sc-o-cert">
              <div className="st-card-grid two">
                {p.certificates.map((c) => (
                  <div key={c.id} className="st-cert">
                    <span className="st-cert-icon"><Icon name="award" size={22} /></span>
                    <div className="grow" style={{ minWidth: 0 }}>
                      <b>{c.title}</b>
                      <div className="hint">{[c.org, c.date_from && t("st.pf.issued_on", { date: date(c.date_from) })].filter(Boolean).join(" · ")}</div>
                      {c.credential_id && <div className="hint">ID: {c.credential_id}</div>}
                      {c.link && <External href={c.link} className="sc-cert-link">{t("st.pf.check")}<Icon name="arrow" size={14} /></External>}
                    </div>
                  </div>
                ))}
              </div>
            </Section>
          )}

          {!p.blocked && <PersonPosts me={me} userId={p.id} />}
        </div>

        <aside className="sc-side">
          {hasContacts && (
            <Section title={t("sc.pp.contacts")} icon="phone" className="sc-o-contacts">
              <div className="sc-contacts">
                {p.phone && (
                  <a className="sc-contact" href={`tel:${p.phone}`}>
                    <span className="sc-contact-icon"><Icon name="phone" size={17} /></span>
                    <span><small>{t("sc.pp.phone")}</small><b>{formatPhone(p.phone)}</b></span>
                  </a>
                )}
                {p.telegram && (
                  <External className="sc-contact" href={`https://t.me/${p.telegram}`}>
                    <span className="sc-contact-icon tg"><Icon name="send" size={17} /></span>
                    <span><small>{t("sc.pp.telegram")}</small><b>@{p.telegram}</b></span>
                  </External>
                )}
                {p.linkedin_url && (
                  <External className="sc-contact" href={p.linkedin_url}>
                    <span className="sc-contact-icon"><Icon name="link" size={17} /></span>
                    <span><small>LinkedIn</small><b>{p.linkedin_url.replace(/^https?:\/\/(www\.)?/, "")}</b></span>
                  </External>
                )}
                {p.github_url && (
                  <External className="sc-contact" href={p.github_url}>
                    <span className="sc-contact-icon"><Icon name="code" size={17} /></span>
                    <span><small>GitHub</small><b>{p.github_url.replace(/^https?:\/\/(www\.)?/, "")}</b></span>
                  </External>
                )}
              </div>
            </Section>
          )}

          {p.skills.length > 0 && (
            <Section title={t("sc.pp.skills")} icon="star" className="sc-o-skills">
              <div className="st-pf-skills big">{p.skills.map((s) => <span key={s}>{s}</span>)}</div>
            </Section>
          )}

          {fields.length > 0 && (
            <Section title={t("sc.pp.fields")} icon="target" className="sc-o-fields">
              <div className="sc-tags">
                {fields.map((k) => <span key={k} className="co-tag"><Icon name={FIELD_ICONS[k] ?? "spark"} size={14} />{fieldLabel(k, catalog)}</span>)}
              </div>
            </Section>
          )}

          {p.languages.length > 0 && (
            <Section title={t("sc.pp.languages")} icon="translate" className="sc-o-langs">
              <div className="sc-tags">{p.languages.map((l) => <span key={l} className="co-tag"><Icon name="globe" size={13} />{l}</span>)}</div>
            </Section>
          )}
        </aside>
      </div>

      {list && (
        <FollowList userId={p.id} meId={me.id} name={p.full_name} tab={list}
                    counts={{ followers: p.followers_n, following: p.following_n }}
                    onClose={() => setList(null)} onChanged={() => void load()} />
      )}
    </div>
  );
}

/** The person's posts, newest first, rendered with the feed's own card (reactions and comments work here too). */
function PersonPosts({ me, userId }: { me: Me; userId: number }) {
  useLang();
  const [items, setItems] = useState<Post[] | null>(null);
  const [next, setNext] = useState<number | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    setItems(null); setNext(null); setError("");
    api.feed.userPosts(userId, null, POSTS_PAGE).then((page) => {
      if (!live) return;
      setItems(page.items); setNext(page.next);
    }, (e) => { if (live) setError(message(e)); });
    return () => { live = false; };
  }, [userId]);

  async function loadMore() {
    if (!next || loadingMore) return;
    setLoadingMore(true); setError("");
    try {
      const page = await api.feed.userPosts(userId, next, POSTS_PAGE);
      setItems((cur) => {
        const all = [...(cur ?? []), ...page.items];
        return all.filter((x, i) => all.findIndex((y) => y.id === x.id) === i);
      });
      setNext(page.next);
    } catch (e) { setError(message(e)); }
    finally { setLoadingMore(false); }
  }

  const patch = useCallback((id: number, pp: PostPatch) => {
    setItems((cur) => cur?.map((x) => (x.id === id ? { ...x, ...(typeof pp === "function" ? pp(x) : pp) } : x)) ?? cur);
  }, []);
  const replace = useCallback((post: Post) => setItems((cur) => cur?.map((x) => (x.id === post.id ? post : x)) ?? cur), []);
  const remove = useCallback((id: number) => setItems((cur) => cur?.filter((x) => x.id !== id) ?? cur), []);

  return (
    <section className="sc-posts sc-o-posts" aria-label={t("sc.pp.posts")}>
      <h2 className="sc-posts-title"><Icon name="megaphone" size={18} />{t("sc.pp.posts")}</h2>
      {!items && !error && (
        <div className="fd-card fd-skel" aria-hidden="true">
          <div className="fd-skel-head"><span className="fd-skel-avatar" /><span className="fd-skel-lines"><i /><i /></span></div>
          <i /><i /><i className="short" />
        </div>
      )}
      {items?.length === 0 && (
        <div className="co-card sc-posts-empty"><Icon name="megaphone" size={22} /><span className="hint">{t("sc.pp.posts_empty")}</span></div>
      )}
      {items?.map((post) => <PostCard key={post.id} post={post} me={me} onPatch={patch} onReplace={replace} onRemove={remove} />)}
      {error && <ErrorText error={error} />}
      {items && next && (
        <button type="button" className="btn ghost sc-more" disabled={loadingMore} onClick={loadMore}>
          {loadingMore ? t("common.loading") : t("sc.pp.posts_more")}
        </button>
      )}
    </section>
  );
}
