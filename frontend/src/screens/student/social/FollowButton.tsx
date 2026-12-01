// «Kuzatish» / «Kuzatilmoqda» (docs/16-hamjamiyat.md §2.1): one-way follow without approval. The change shows at once
// (with the followers count), the server's answer then corrects it; a second click unfollows. When the other person
// already follows me the button says «Javoban kuzatish».
import { useRef } from "react";
import { t, useLang } from "../../../i18n";
import { Icon } from "../../../icons";
import { socialApi, type FollowState } from "../../../socialApi";
import { haptic } from "../../../tg";
import { message, toast } from "../../../ui";
import "./social.css";

export default function FollowButton({ id, following, followsMe, followersN, onChange, size = "small", block, short, className = "" }: {
  id: number;
  following: boolean;
  followsMe?: boolean;
  followersN: number;
  onChange: (state: FollowState) => void;
  size?: "small" | "normal";
  block?: boolean;
  /** narrow cards: always «Kuzatish» (the card's own chip already says «Sizni kuzatadi») */
  short?: boolean;
  className?: string;
}) {
  useLang();
  const busy = useRef(false);

  async function toggle(e: React.MouseEvent) {
    e.stopPropagation();
    if (busy.current) return;
    busy.current = true;
    const before: FollowState = { following, followers_n: followersN };
    const next = !following;
    onChange({ following: next, followers_n: Math.max(0, followersN + (next ? 1 : -1)) });
    haptic("light");
    try {
      const r = next ? await socialApi.follow(id) : await socialApi.unfollow(id);
      if (r) onChange(r);
    } catch (err) {
      onChange(before);
      toast(message(err), "error");
    } finally { busy.current = false; }
  }

  const label = following ? t("sc.following") : followsMe && !short ? t("sc.follow_back") : t("sc.follow");
  return (
    <button type="button" aria-pressed={following} title={following ? t("sc.unfollow_hint") : undefined}
            className={`btn ${size === "small" ? "small" : ""} ${following ? "ghost" : ""} sc-follow ${following ? "on" : ""} ${block ? "sc-block" : ""} ${className}`.trim()}
            onClick={toggle}>
      <Icon name={following ? "tick" : "plus"} size={size === "small" ? 15 : 17} />
      <span className="sc-follow-label">{label}</span>
    </button>
  );
}
