import { apiRequest } from "./api";

/**
 * FIN Connect programs and events, registrations for them, and Developer Lab applications.
 * Backend: Backend/api/routes/fin_connect.py
 *
 *   GET    /api/fin-connect/catalog                     public       -> FinCatalog (switched-on items)
 *   POST   /api/fin-connect/registrations               signed in    -> FinConnectRegistration
 *   GET    /api/fin-connect/registrations/mine          signed in    -> FinConnectRegistration[]
 *   GET    /api/admin/fin-connect/programs              programs     -> FinConnectAdminProgram[]
 *   POST   /api/admin/fin-connect/programs              programs     -> FinConnectAdminProgram
 *   PATCH  /api/admin/fin-connect/programs/{id}         programs     -> FinConnectAdminProgram
 *   DELETE /api/admin/fin-connect/programs/{id}         programs
 *   GET    /api/admin/fin-connect/events                programs     -> FinConnectAdminEvent[]
 *   POST   /api/admin/fin-connect/events                programs     -> FinConnectAdminEvent
 *   PATCH  /api/admin/fin-connect/events/{id}           programs     -> FinConnectAdminEvent
 *   DELETE /api/admin/fin-connect/events/{id}           programs
 *   GET    /api/admin/fin-connect/registrations         programs     -> FinConnectRegistration[]
 *   PATCH  /api/admin/fin-connect/registrations/{id}    programs     -> FinConnectRegistration
 *   POST   /api/fin-connect/lab-applications            signed in    -> FinLabApplication
 *   GET    /api/fin-connect/lab-applications/mine       signed in    -> FinLabApplication[]
 *   GET    /api/admin/fin-connect/lab-applications      programs     -> FinLabApplication[]
 *   PATCH  /api/admin/fin-connect/lab-applications/{id} programs     -> FinLabApplication
 */

export type FinConnectRegistrationStatus = "pending" | "approved" | "rejected";
/** The FIN Connect window that shows an event. "programs" events have a Register button; "lab" events an Apply button. */
export type FinEventArea = "programs" | "lab" | "partners";
export type FinEventIcon = "cast" | "chart" | "pen" | "cap" | "net" | "book" | "code";
export type FinEventTone = "green" | "navy" | "blue" | "orange" | "wine" | "gold";

export interface FinProgram {
  id: string;
  title: string;
  tag: string;
  lecture: string;
  jobs: string[];
  people: string[];
  demand: string;
}

export interface FinEvent {
  id: string;
  area: FinEventArea;
  /** The program a Register press signs up for. Set only for "programs" events. */
  program_id: string | null;
  icon: FinEventIcon;
  tone: FinEventTone;
  /** Day of the event as YYYY-MM-DD. Past events are hidden on the landing page. */
  date: string;
  title: string;
  location: string;
  body: string;
}

export interface FinCatalog {
  programs: FinProgram[];
  events: FinEvent[];
}

export interface FinConnectAdminProgram extends FinProgram {
  is_active: boolean;
  event_count: number;
  pending_count: number;
  registration_count: number;
  updated_at: string | null;
}

export interface FinConnectAdminEvent extends FinEvent {
  is_active: boolean;
  /** False when the event is on but its program is off. */
  visible: boolean;
  pending_count: number;
  registration_count: number;
  updated_at: string | null;
}

export type FinProgramInput = Omit<FinProgram, "id"> & { is_active?: boolean };
export type FinEventInput = Omit<FinEvent, "id"> & { is_active?: boolean };

export interface FinConnectRegistration {
  id: string;
  program_id: string;
  program_title: string;
  event_id: string | null;
  event_title: string | null;
  phone: string;
  institution: string;
  chapter_city: string | null;
  note: string | null;
  status: FinConnectRegistrationStatus;
  created_at: string;
  decided_at: string | null;
  applicant_name: string | null;
  applicant_email: string | null;
  decided_by_name: string | null;
}

export interface FinConnectRegistrationInput {
  program_id: string;
  event_id: string | null;
  phone: string;
  institution: string;
  chapter_city: string;
  note: string;
}

const json = (method: string, body: unknown) => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export function getFinCatalog() {
  return apiRequest<FinCatalog>("/api/fin-connect/catalog");
}

export function listMyFinConnectRegistrations() {
  return apiRequest<FinConnectRegistration[]>("/api/fin-connect/registrations/mine");
}

export function createFinConnectRegistration(input: FinConnectRegistrationInput) {
  return apiRequest<FinConnectRegistration>("/api/fin-connect/registrations", json("POST", input));
}

export function createFinProgram(input: FinProgramInput) {
  return apiRequest<FinConnectAdminProgram>("/api/admin/fin-connect/programs", json("POST", input));
}

export function updateFinProgram(id: string, changes: Partial<FinProgramInput>) {
  return apiRequest<FinConnectAdminProgram>(`/api/admin/fin-connect/programs/${encodeURIComponent(id)}`, json("PATCH", changes));
}

export function deleteFinProgram(id: string) {
  return apiRequest<void>(`/api/admin/fin-connect/programs/${encodeURIComponent(id)}`, { method: "DELETE" });
}

export function createFinEvent(input: FinEventInput) {
  return apiRequest<FinConnectAdminEvent>("/api/admin/fin-connect/events", json("POST", input));
}

export function updateFinEvent(id: string, changes: Partial<FinEventInput>) {
  return apiRequest<FinConnectAdminEvent>(`/api/admin/fin-connect/events/${encodeURIComponent(id)}`, json("PATCH", changes));
}

export function deleteFinEvent(id: string) {
  return apiRequest<void>(`/api/admin/fin-connect/events/${encodeURIComponent(id)}`, { method: "DELETE" });
}

export function decideFinConnectRegistration(id: string, status: "approved" | "rejected") {
  return apiRequest<FinConnectRegistration>(`/api/admin/fin-connect/registrations/${id}`, json("PATCH", { status }));
}

/** The registration a student currently holds for a program (and event), if any. */
export function activeRegistration(
  registrations: FinConnectRegistration[],
  programId: string,
  eventId: string | null,
) {
  return registrations.find(row =>
    row.program_id === programId && row.event_id === eventId && row.status !== "rejected");
}

export const registrationStatusLabel: Record<FinConnectRegistrationStatus, string> = {
  pending: "Awaiting approval",
  approved: "Approved",
  rejected: "Not approved",
};

/**
 * An application to join the FIN Developer Lab, either for a cohort (a "lab" event card) or general.
 * A student holds at most one that is not rejected per cohort, and one general one.
 */
export interface FinLabApplication {
  id: string;
  /** The cohort's event ID; null for a general application. */
  event_id: string | null;
  event_title: string | null;
  track: string;
  phone: string;
  institution: string;
  /** Always starts with http:// or https://. */
  portfolio_url: string | null;
  note: string | null;
  status: FinConnectRegistrationStatus;
  created_at: string;
  decided_at: string | null;
  applicant_name: string | null;
  applicant_email: string | null;
  decided_by_name: string | null;
}

export interface FinLabApplicationInput {
  event_id: string | null;
  track: string;
  phone: string;
  institution: string;
  portfolio_url: string;
  note: string;
}

export function listMyFinLabApplications() {
  return apiRequest<FinLabApplication[]>("/api/fin-connect/lab-applications/mine");
}

export function createFinLabApplication(input: FinLabApplicationInput) {
  return apiRequest<FinLabApplication>("/api/fin-connect/lab-applications", json("POST", input));
}

/** The application a student currently holds for a cohort (or the general one), if any. */
export function activeLabApplication(applications: FinLabApplication[], eventId: string | null) {
  return applications.find(row => row.event_id === eventId && row.status !== "rejected");
}

export function decideFinLabApplication(id: string, status: "approved" | "rejected") {
  return apiRequest<FinLabApplication>(`/api/admin/fin-connect/lab-applications/${id}`, json("PATCH", { status }));
}
