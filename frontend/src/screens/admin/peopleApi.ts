// Admin site: the full card of one signed-up person or university (backend/app/api/admin.py, 2026-12-01).
import { request, type AdminUser, type SubmittedFile } from "../../api";
import type { StaffRow } from "../university/uapi";

export interface AdminUserDetail extends AdminUser {
  photo_url: string | null; headline: string; bio: string; track_title: string | null;
  university_ref: { id: number; name: string; short_name: string; city: string } | null;
  graduation_year: number | null; gpa: number | null; gpa_scale: number;
  student_number: string | null;          // null without the "students" permission
  skills: string[]; languages: string[]; job_types: string[]; goals: string[];
  github_url: string; linkedin_url: string;
  show_phone: boolean; show_telegram: boolean; visible_to_employers: boolean; cv_public: boolean; cv_url: string | null;
  verified_by: string; verified_at: string | null; verification_note: string;
  consent_at: string | null; language: string; streak_count: number; last_active_on: string | null; tg_blocked: boolean;
  portfolio_n: number; referred_by: { id: number; full_name: string } | null; invited: number;
  submissions: number; applications: number;
  company: { id: number; name: string; status: string; stir: string | null; industry: string; city: string;
             website: string; telegram: string; email: string } | null;
  staff: StaffRow | null;
}

export interface AdminUniversityDetail {
  id: number; name: string; short_name: string; city: string; region: string; description: string; website: string;
  telegram: string; social: string; email: string; phone: string; address: string; founded_year: number | null;
  students_total: number | null; cooperation: string[]; show_as_partner: boolean; faculties: string[];
  logo_url: string | null; mou: SubmittedFile | null; is_active: boolean;
  staff: StaffRow[]; students: number; students_verified: number; by_faculty: { faculty: string; students: number }[];
}

export interface UserSearch { q?: string; role?: string; account_type?: string; blocked?: boolean }

export const peopleApi = {
  /** The search goes in the body: a phone number typed into it must not end up in a URL or a server log. */
  search: (body: UserSearch) => request<AdminUser[]>("POST", "/admin/users/search", body, true),
  user: (id: number) => request<AdminUserDetail>("GET", `/admin/users/${id}`, undefined, true),
  university: (id: number) => request<AdminUniversityDetail>("GET", `/admin/universities/${id}`, undefined, true),
};
