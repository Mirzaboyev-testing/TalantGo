// The student community (docs/16-hamjamiyat.md): people, follows, blocks and messages between students. One file for
// the types and calls, shared by the Odamlar tab, the person page, the home suggestions and the Xabarlar section.
import { request, type MyOutcome, type PortfolioItem } from "./api";

export interface PersonCard {
  id: number; full_name: string; photo_url: string | null; headline: string; study: string;
  university_id: number | null; university: string; verified: boolean; job_fields: string[]; points: number;
  followers_n: number; following: boolean; follows_me: boolean;
}
export interface PersonProfile extends PersonCard {
  following_n: number; is_me: boolean; blocked: boolean; can_message: boolean;
  phone: string | null; telegram: string | null; cover_url: string | null; bio: string; skills: string[];
  languages: string[]; goals: string[]; university_name: string; faculty: string; course: number | null;
  graduation_year: number | null; github_url: string; linkedin_url: string;
  experience: MyOutcome[]; projects: PortfolioItem[]; certificates: PortfolioItem[];
  stats: { points?: number; streak?: number; verified_tasks?: number; rank_overall?: number };
}
export interface FollowState { following: boolean; followers_n: number }
export interface PeopleQuery { q?: string; university?: "mine" | "all"; course?: number | null; field?: string; offset?: number; limit?: number }

export interface DmPerson { id: number | null; full_name: string; photo_url: string | null; study: string; verified: boolean }
export interface DmThread {
  id: number; other: DmPerson; unread: number;
  is_request: boolean;           // waits in MY «So'rovlar»: accept, answer or decline
  pending: boolean;              // I started it and the other person has not accepted yet
  last_message_at: string | null; last: { text: string; mine: boolean; at: string } | null;
}
export interface DmMessage { id: number; mine: boolean; text: string; at: string }
export interface DmView { thread: DmThread; messages: DmMessage[]; can_write: boolean; why_not: string | null }

const q = (params: Record<string, string | number | null | undefined>) => {
  const s = new URLSearchParams(Object.entries(params).filter(([, v]) => v != null && v !== "").map(([k, v]) => [k, String(v)]));
  return s.toString() ? `?${s}` : "";
};

export const socialApi = {
  people: (p: PeopleQuery = {}) => request<PersonCard[]>("GET", `/people${q({ ...p })}`),
  suggestions: (limit = 8) => request<PersonCard[]>("GET", `/people/suggestions?limit=${limit}`),
  person: (id: number) => request<PersonProfile>("GET", `/people/${id}`),
  // a person's posts: api.feed.userPosts(id, before)
  follow: (id: number) => request<FollowState>("POST", `/people/${id}/follow`),
  unfollow: (id: number) => request<FollowState>("DELETE", `/people/${id}/follow`),
  followers: (id: number, offset = 0) => request<PersonCard[]>("GET", `/people/${id}/followers?offset=${offset}`),
  following: (id: number, offset = 0) => request<PersonCard[]>("GET", `/people/${id}/following?offset=${offset}`),
  block: (id: number) => request<{ blocked: boolean }>("POST", `/people/${id}/block`),
  unblock: (id: number) => request<{ blocked: boolean }>("DELETE", `/people/${id}/block`),
  blocks: () => request<PersonCard[]>("GET", "/me/blocks"),
  // messages between students
  dms: (box: "main" | "requests" = "main") => request<DmThread[]>("GET", `/me/dms?box=${box}`),
  dmUnread: () => request<{ unread: number; requests: number }>("GET", "/me/dms/unread"),
  openDm: (userId: number) => request<DmView>("POST", "/me/dms", { user_id: userId }),
  dm: (id: number) => request<DmView>("GET", `/me/dms/${id}`),
  sendDm: (id: number, text: string) => request<DmMessage>("POST", `/me/dms/${id}/messages`, { text }),
  acceptDm: (id: number) => request<DmView>("POST", `/me/dms/${id}/accept`),
  declineDm: (id: number) => request<{ ok: boolean }>("POST", `/me/dms/${id}/decline`),
};

/** Where a person's page is in the student panel. */
export const personPath = (id: number) => `/talaba/hamjamiyat/odam/${id}`;
/** Opens (or creates) the message thread with a student. */
export const messagePath = (userId: number) => `/talaba/xabarlar?user=${userId}`;
