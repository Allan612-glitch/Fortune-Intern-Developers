import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { ChevronDown, Plus } from "lucide-react";
import {
  createFinEvent,
  createFinProgram,
  decideFinConnectRegistration,
  decideFinLabApplication,
  deleteFinEvent,
  deleteFinProgram,
  registrationStatusLabel,
  updateFinEvent,
  updateFinProgram,
  type FinConnectAdminEvent,
  type FinConnectAdminProgram,
  type FinConnectRegistration,
  type FinConnectRegistrationStatus,
  type FinEventArea,
  type FinEventIcon,
  type FinEventInput,
  type FinEventTone,
  type FinLabApplication,
  type FinProgramInput,
} from "../services/finConnect";
import { Field, PanelDialog, button, dateTime, failureMessage, field, primary, useRequest } from "../pages/AdminWorkflowUI";
import { AdminTable } from "./AdminTable";
import AsyncState from "./AsyncState";
import RowActions from "./RowActions";

const pageSize = 25;
const statusFilters: { value: FinConnectRegistrationStatus | ""; label: string }[] = [
  { value: "pending", label: "Awaiting approval" },
  { value: "approved", label: "Approved" },
  { value: "rejected", label: "Not approved" },
  { value: "", label: "All" },
];
const statusBadge: Record<FinConnectRegistrationStatus, string> = {
  pending: "bg-amber-50 text-amber-900",
  approved: "bg-emerald-50 text-emerald-800",
  rejected: "bg-secondary text-primary",
};

function Collapsible({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return <section className="admin-panel mt-4 overflow-hidden">
    <button type="button" aria-expanded={open} aria-controls={id}
      className="flex min-h-12 w-full items-center justify-between gap-3 p-4 text-left font-semibold hover:bg-secondary sm:px-5"
      onClick={() => setOpen(value => !value)}>
      {title} <ChevronDown aria-hidden="true" className={`size-4 ${open ? "rotate-180" : ""}`} />
    </button>
    {open && <div id={id} className="border-t border-border">{children}</div>}
  </section>;
}

const areaLabels: Record<FinEventArea, string> = {
  programs: "Programs & Events (has a Register button)",
  lab: "Developer Lab cohort (has an Apply button)",
  partners: "Partners (Request an invite by email)",
};
const iconLabels: Record<FinEventIcon, string> = {
  cast: "Broadcast", chart: "Chart", pen: "Design pen", cap: "Graduation cap", net: "Network", book: "Book", code: "Code",
};
const toneLabels: Record<FinEventTone, string> = {
  navy: "Navy", blue: "Blue", green: "Green", orange: "Orange", wine: "Wine", gold: "Gold",
};
const lines = (value: string) => value.split("\n").map(line => line.trim()).filter(Boolean);

function Switch({ on, label, busy, onToggle }: { on: boolean; label: string; busy: boolean; onToggle: () => void }) {
  return <button type="button" role="switch" aria-checked={on} disabled={busy} aria-label={`${label}: ${on ? "on" : "off"}`}
    onClick={onToggle} className="inline-flex min-h-11 items-center gap-2 text-sm font-semibold disabled:opacity-50">
    <span aria-hidden="true" className={`relative h-6 w-11 rounded-full transition-colors ${on ? "bg-primary" : "bg-border"}`}>
      <span className={`absolute top-0.5 size-5 rounded-full bg-white shadow transition-[left] ${on ? "left-[1.375rem]" : "left-0.5"}`} />
    </span>
    {on ? "On" : "Off"}
  </button>;
}

function VisibleBadge({ visible, note }: { visible: boolean; note?: string }) {
  return <>
    <span className={`inline-flex rounded-md px-2 py-1 text-xs font-medium ${visible ? "bg-emerald-50 text-emerald-800" : "bg-secondary text-primary"}`}>
      {visible ? "Shown" : "Hidden"}
    </span>
    {note && <p className="mt-1 text-xs text-muted-foreground">{note}</p>}
  </>;
}

/** Asks once more before deleting a program or event. */
function DeleteConfirm({ title, busy, onDelete, onCancel }: { title: string; busy: boolean; onDelete: () => void; onCancel: () => void }) {
  return <div className="grid gap-4">
    <p className="text-sm">Delete <b>{title}</b>? This cannot be undone. To hide it for now, switch it off instead.</p>
    <div className="flex flex-wrap gap-2">
      <button type="button" className={`${button} text-red-800`} disabled={busy} onClick={onDelete}>{busy ? "Deleting…" : "Delete"}</button>
      <button type="button" className={button} disabled={busy} onClick={onCancel}>Cancel</button>
    </div>
  </div>;
}

/** A dialog that is open while `open` is true. */
function FormDialog({ open, title, onClose, children }: { open: boolean; title: string; onClose: () => void; children: ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const node = dialog.current;
    if (!node) return;
    if (open && !node.open) node.showModal();
    if (!open && node.open) node.close();
  }, [open]);
  useEffect(() => {
    const node = dialog.current;
    if (!node) return;
    node.addEventListener("close", onClose);
    return () => node.removeEventListener("close", onClose);
  }, [onClose]);
  return <PanelDialog dialog={dialog} title={title}>{open && children}</PanelDialog>;
}

function FormButtons({ saving, label, onCancel }: { saving: boolean; label: string; onCancel: () => void }) {
  return <div className="flex flex-wrap gap-2 pt-2">
    <button type="submit" className={primary} disabled={saving}>{saving ? "Saving…" : label}</button>
    <button type="button" className={button} disabled={saving} onClick={onCancel}>Cancel</button>
  </div>;
}

// ---------------------------------------------------------------------------
// Programs
// ---------------------------------------------------------------------------

function ProgramForm({ program, onSaved, onCancel }: {
  program: FinConnectAdminProgram | null;
  onSaved: () => void;
  onCancel: () => void;
}) {
  const [title, setTitle] = useState(program?.title ?? "");
  const [tag, setTag] = useState(program?.tag ?? "Free · ");
  const [lecture, setLecture] = useState(program?.lecture ?? "");
  const [jobs, setJobs] = useState(program?.jobs.join("\n") ?? "");
  const [people, setPeople] = useState(program?.people.join("\n") ?? "");
  const [demand, setDemand] = useState(program?.demand ?? "");
  const [show, setShow] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const input: FinProgramInput = { title, tag, lecture, jobs: lines(jobs), people: lines(people), demand };
    setSaving(true);
    setError("");
    (program ? updateFinProgram(program.id, input) : createFinProgram({ ...input, is_active: show }))
      .then(onSaved)
      .catch(failure => setError(failureMessage(failure)))
      .finally(() => setSaving(false));
  };

  return <form onSubmit={submit} className="grid gap-4">
    <Field name="Title">
      <input className={field} required minLength={2} maxLength={200} value={title} onChange={event => setTitle(event.target.value)} />
    </Field>
    <Field name="Short line under the title (for example “Free · Every 3 weeks”)">
      <input className={field} required minLength={2} maxLength={120} value={tag} onChange={event => setTag(event.target.value)} />
    </Field>
    <Field name="Educational lecture: why it matters">
      <textarea className={`${field} min-h-32`} required maxLength={5000} value={lecture} onChange={event => setLecture(event.target.value)} />
    </Field>
    <Field name="Jobs you can get (one per line, optional)">
      <textarea className={`${field} min-h-24`} value={jobs} onChange={event => setJobs(event.target.value)} />
    </Field>
    <Field name="Personalities who show the path (one per line, optional)">
      <textarea className={`${field} min-h-24`} value={people} onChange={event => setPeople(event.target.value)} />
    </Field>
    <Field name="Demand today (optional)">
      <textarea className={`${field} min-h-20`} maxLength={2000} value={demand} onChange={event => setDemand(event.target.value)} />
    </Field>
    {!program && <label className="flex min-h-11 items-center gap-2 text-sm font-medium">
      <input type="checkbox" className="size-4" checked={show} onChange={event => setShow(event.target.checked)} />
      Show to visitors straight away
    </label>}
    {error && <p role="alert" className="text-sm text-red-800">{error}</p>}
    <FormButtons saving={saving} label={program ? "Save changes" : "Create program"} onCancel={onCancel} />
  </form>;
}

function ProgramsManager({ revision, onChanged }: { revision: number; onChanged: () => void }) {
  const [editing, setEditing] = useState<FinConnectAdminProgram | "new" | null>(null);
  const [removing, setRemoving] = useState<FinConnectAdminProgram | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const result = useRequest<FinConnectAdminProgram[]>("/api/admin/fin-connect/programs", revision);

  const run = (id: string, action: () => Promise<unknown>, done?: () => void) => {
    setBusy(id);
    setError("");
    action().then(() => { done?.(); onChanged(); }).catch(failure => { done?.(); setError(failureMessage(failure)); }).finally(() => setBusy(""));
  };
  const toggle = (program: FinConnectAdminProgram) =>
    run(program.id, () => updateFinProgram(program.id, { is_active: !program.is_active }));

  if (!result) return <AsyncState kind="loading" message="Loading programs…" />;
  if (result.error) return <AsyncState kind="error" message={result.error} onRetry={onChanged} />;
  const programs = result.data ?? [];

  return <>
    <div className="flex flex-wrap items-start justify-between gap-3 p-4">
      <p className="max-w-prose text-sm text-muted-foreground">
        Programs appear under Programs &amp; Events on the landing page. Switch one off to hide it and its events and stop new
        registrations; registrations already sent are kept. A program with events or registrations cannot be deleted.
      </p>
      <button type="button" className={primary} onClick={() => setEditing("new")}>
        <Plus aria-hidden="true" className="size-4" /> New program
      </button>
    </div>
    {error && <p role="alert" className="px-4 pb-3 text-sm text-red-800">{error}</p>}
    {programs.length === 0 ? <p className="px-4 pb-4 text-sm text-muted-foreground">No programs yet.</p> :
      <AdminTable name="FIN Connect programs" columns={["Program", "Visitors", "Events", "Awaiting approval", "Switch", <span key="actions" className="sr-only">Actions</span>]}>
        {programs.map(program => <tr role="row" key={program.id}>
          <td role="cell" data-label="Program" className="break-words">
            <p className="font-semibold">{program.title}</p>
            <p className="text-xs text-muted-foreground">{program.tag}</p>
          </td>
          <td role="cell" data-label="Visitors"><VisibleBadge visible={program.is_active} /></td>
          <td role="cell" data-label="Events">{program.event_count}</td>
          <td role="cell" data-label="Awaiting approval">{program.pending_count}</td>
          <td role="cell" data-label="Switch">
            <Switch on={program.is_active} label={program.title} busy={busy === program.id} onToggle={() => toggle(program)} />
          </td>
          <td role="cell" className="admin-table-actions">
            <RowActions label={`Actions for ${program.title}`} actions={[
              { label: "Edit", run: () => setEditing(program) },
              { label: program.is_active ? "Switch off" : "Switch on", disabled: busy === program.id, run: () => toggle(program) },
              { label: "Delete", danger: true, disabled: busy === program.id, run: () => { setError(""); setRemoving(program); } },
            ]} />
          </td>
        </tr>)}
      </AdminTable>}
    <LastChange dates={programs.map(program => program.updated_at)} />
    <FormDialog open={editing !== null} title={editing === "new" ? "New program" : "Edit program"} onClose={() => setEditing(null)}>
      <ProgramForm key={editing === "new" ? "new" : editing?.id} program={editing === "new" ? null : editing}
        onSaved={() => { setEditing(null); onChanged(); }} onCancel={() => setEditing(null)} />
    </FormDialog>
    <FormDialog open={removing !== null} title="Delete program" onClose={() => setRemoving(null)}>
      {removing && <DeleteConfirm title={removing.title} busy={busy === removing.id} onCancel={() => setRemoving(null)}
        onDelete={() => run(removing.id, () => deleteFinProgram(removing.id), () => setRemoving(null))} />}
    </FormDialog>
  </>;
}

// ---------------------------------------------------------------------------
// Events
// ---------------------------------------------------------------------------

function EventForm({ event, programs, onSaved, onCancel }: {
  event: FinConnectAdminEvent | null;
  programs: FinConnectAdminProgram[];
  onSaved: () => void;
  onCancel: () => void;
}) {
  const [area, setArea] = useState<FinEventArea>(event?.area ?? "programs");
  const [programId, setProgramId] = useState(event?.program_id ?? "");
  const [title, setTitle] = useState(event?.title ?? "");
  const [date, setDate] = useState(event?.date ?? "");
  const [location, setLocation] = useState(event?.location ?? "");
  const [body, setBody] = useState(event?.body ?? "");
  const [icon, setIcon] = useState<FinEventIcon>(event?.icon ?? "cast");
  const [tone, setTone] = useState<FinEventTone>(event?.tone ?? "navy");
  const [show, setShow] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const locked = (event?.registration_count ?? 0) > 0;

  const submit = (formEvent: FormEvent<HTMLFormElement>) => {
    formEvent.preventDefault();
    const input: FinEventInput = {
      area, program_id: area === "programs" ? programId : null, title, date, location, body, icon, tone,
    };
    setSaving(true);
    setError("");
    (event ? updateFinEvent(event.id, input) : createFinEvent({ ...input, is_active: show }))
      .then(onSaved)
      .catch(failure => setError(failureMessage(failure)))
      .finally(() => setSaving(false));
  };

  return <form onSubmit={submit} className="grid gap-4">
    <Field name="Title">
      <input className={field} required minLength={2} maxLength={200} value={title} onChange={formEvent => setTitle(formEvent.target.value)} />
    </Field>
    <Field name="Where it shows">
      <select className={field} value={area} disabled={locked} onChange={formEvent => setArea(formEvent.target.value as FinEventArea)}>
        {(Object.keys(areaLabels) as FinEventArea[]).map(value => <option key={value} value={value}>{areaLabels[value]}</option>)}
      </select>
    </Field>
    {area === "programs" && <Field name="Program students register for">
      <select className={field} required value={programId} disabled={locked} onChange={formEvent => setProgramId(formEvent.target.value)}>
        <option value="">Choose a program</option>
        {programs.map(program => <option key={program.id} value={program.id}>{program.title}{program.is_active ? "" : " (switched off)"}</option>)}
      </select>
    </Field>}
    {locked && <p className="text-xs text-muted-foreground">Students have registered or applied for this event, so where it shows and its program cannot change.</p>}
    <div className="grid gap-4 sm:grid-cols-2">
      <Field name="Date">
        <input type="date" className={field} required value={date} onChange={formEvent => setDate(formEvent.target.value)} />
      </Field>
      <Field name="Location">
        <input className={field} required minLength={2} maxLength={200} value={location} onChange={formEvent => setLocation(formEvent.target.value)} />
      </Field>
    </div>
    <Field name="Description">
      <textarea className={`${field} min-h-24`} required maxLength={2000} value={body} onChange={formEvent => setBody(formEvent.target.value)} />
    </Field>
    <div className="grid gap-4 sm:grid-cols-2">
      <Field name="Card icon">
        <select className={field} value={icon} onChange={formEvent => setIcon(formEvent.target.value as FinEventIcon)}>
          {(Object.keys(iconLabels) as FinEventIcon[]).map(value => <option key={value} value={value}>{iconLabels[value]}</option>)}
        </select>
      </Field>
      <Field name="Card colour">
        <select className={field} value={tone} onChange={formEvent => setTone(formEvent.target.value as FinEventTone)}>
          {(Object.keys(toneLabels) as FinEventTone[]).map(value => <option key={value} value={value}>{toneLabels[value]}</option>)}
        </select>
      </Field>
    </div>
    {!event && <label className="flex min-h-11 items-center gap-2 text-sm font-medium">
      <input type="checkbox" className="size-4" checked={show} onChange={formEvent => setShow(formEvent.target.checked)} />
      Show to visitors straight away
    </label>}
    <p className="text-xs text-muted-foreground">
      Events are hidden from visitors automatically once their date has passed.
      {area === "lab" && " For a Lab cohort, its Apply button goes with it, so use the last day to apply (or the start date)."}
    </p>
    {error && <p role="alert" className="text-sm text-red-800">{error}</p>}
    <FormButtons saving={saving} label={event ? "Save changes" : "Create event"} onCancel={onCancel} />
  </form>;
}

function EventsManager({ revision, onChanged }: { revision: number; onChanged: () => void }) {
  const [editing, setEditing] = useState<FinConnectAdminEvent | "new" | null>(null);
  const [removing, setRemoving] = useState<FinConnectAdminEvent | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const result = useRequest<FinConnectAdminEvent[]>("/api/admin/fin-connect/events", revision);
  const programsResult = useRequest<FinConnectAdminProgram[]>("/api/admin/fin-connect/programs", revision);

  const run = (id: string, action: () => Promise<unknown>, done?: () => void) => {
    setBusy(id);
    setError("");
    action().then(() => { done?.(); onChanged(); }).catch(failure => { done?.(); setError(failureMessage(failure)); }).finally(() => setBusy(""));
  };
  const toggle = (event: FinConnectAdminEvent) =>
    run(event.id, () => updateFinEvent(event.id, { is_active: !event.is_active }));

  if (!result || !programsResult) return <AsyncState kind="loading" message="Loading events…" />;
  const failed = result.error || programsResult.error;
  if (failed) return <AsyncState kind="error" message={failed} onRetry={onChanged} />;
  const events = result.data ?? [];
  const programs = programsResult.data ?? [];
  const titles = Object.fromEntries(programs.map(program => [program.id, program.title]));
  const today = new Date().toISOString().slice(0, 10);

  return <>
    <div className="flex flex-wrap items-start justify-between gap-3 p-4">
      <p className="max-w-prose text-sm text-muted-foreground">
        Dated event cards. Program events have a Register button for their program. Developer Lab cohorts have an Apply
        button; their applications appear under FIN Developer Lab applications. Partner events keep their email button. An event with registrations cannot be deleted; switch it off instead.
      </p>
      <button type="button" className={primary} onClick={() => setEditing("new")}>
        <Plus aria-hidden="true" className="size-4" /> New event
      </button>
    </div>
    {error && <p role="alert" className="px-4 pb-3 text-sm text-red-800">{error}</p>}
    {events.length === 0 ? <p className="px-4 pb-4 text-sm text-muted-foreground">No events yet.</p> :
      <AdminTable name="FIN Connect events" columns={["Event", "Visitors", "Awaiting approval", "Switch", <span key="actions" className="sr-only">Actions</span>]}>
        {events.map(event => <tr role="row" key={event.id}>
          <td role="cell" data-label="Event" className="break-words">
            <p className="font-semibold">{event.title}</p>
            <p className="text-xs text-muted-foreground">
              {new Date(`${event.date}T00:00:00`).toLocaleDateString(undefined, { dateStyle: "medium" })} · {event.location}
            </p>
            <p className="text-xs text-muted-foreground">
              {event.program_id ? titles[event.program_id] ?? event.program_id : event.area === "lab" ? "Developer Lab cohort" : "Partners"}
            </p>
          </td>
          <td role="cell" data-label="Visitors">
            <VisibleBadge visible={event.visible && event.date >= today}
              note={event.is_active && !event.visible ? "Its program is switched off" : event.date < today ? "Date has passed" : undefined} />
          </td>
          <td role="cell" data-label="Awaiting approval">{event.pending_count}</td>
          <td role="cell" data-label="Switch">
            <Switch on={event.is_active} label={event.title} busy={busy === event.id} onToggle={() => toggle(event)} />
          </td>
          <td role="cell" className="admin-table-actions">
            <RowActions label={`Actions for ${event.title}`} actions={[
              { label: "Edit", run: () => setEditing(event) },
              { label: event.is_active ? "Switch off" : "Switch on", disabled: busy === event.id, run: () => toggle(event) },
              { label: "Delete", danger: true, disabled: busy === event.id, run: () => { setError(""); setRemoving(event); } },
            ]} />
          </td>
        </tr>)}
      </AdminTable>}
    <LastChange dates={events.map(event => event.updated_at)} />
    <FormDialog open={editing !== null} title={editing === "new" ? "New event" : "Edit event"} onClose={() => setEditing(null)}>
      <EventForm key={editing === "new" ? "new" : editing?.id} event={editing === "new" ? null : editing} programs={programs}
        onSaved={() => { setEditing(null); onChanged(); }} onCancel={() => setEditing(null)} />
    </FormDialog>
    <FormDialog open={removing !== null} title="Delete event" onClose={() => setRemoving(null)}>
      {removing && <DeleteConfirm title={removing.title} busy={busy === removing.id} onCancel={() => setRemoving(null)}
        onDelete={() => run(removing.id, () => deleteFinEvent(removing.id), () => setRemoving(null))} />}
    </FormDialog>
  </>;
}

function LastChange({ dates }: { dates: (string | null)[] }) {
  const updated = dates.filter((value): value is string => Boolean(value)).sort().at(-1);
  return updated ? <p className="border-t border-border p-4 text-xs text-muted-foreground">Last change {dateTime(updated)}</p> : null;
}

function RegistrationQueue() {
  const [filter, setFilter] = useState<FinConnectRegistrationStatus | "">("pending");
  const [page, setPage] = useState(0);
  const [revision, setRevision] = useState(0);
  const [deciding, setDeciding] = useState("");
  const [error, setError] = useState("");
  const query = new URLSearchParams({ limit: String(pageSize + 1), offset: String(page * pageSize) });
  if (filter) query.set("status", filter);
  const result = useRequest<FinConnectRegistration[]>(`/api/admin/fin-connect/registrations?${query}`, revision);

  const decide = (row: FinConnectRegistration, status: "approved" | "rejected") => {
    setDeciding(row.id);
    setError("");
    decideFinConnectRegistration(row.id, status)
      .then(() => setRevision(value => value + 1))
      .catch(failure => setError(failureMessage(failure)))
      .finally(() => setDeciding(""));
  };

  return <>
    <div className="flex flex-wrap gap-2 p-4" role="group" aria-label="Show registrations">
      {statusFilters.map(option => <button key={option.label} type="button" aria-pressed={filter === option.value}
        className={`${button} ${filter === option.value ? "border-primary bg-secondary" : ""}`}
        onClick={() => { setFilter(option.value); setPage(0); }}>
        {option.label}
      </button>)}
    </div>
    <p className="px-4 pb-3 text-sm text-muted-foreground">The student gets a notification when you approve or decline a registration, and an email when you approve it.</p>
    {error && <p role="alert" className="px-4 pb-3 text-sm text-red-800">{error}</p>}
    {!result ? <AsyncState kind="loading" message="Loading registrations…" /> : result.error ?
      <AsyncState kind="error" message={result.error} onRetry={() => setRevision(value => value + 1)} /> :
      result.data && <>
        {result.data.length === 0 ? <p className="px-4 pb-4 text-sm text-muted-foreground">No registrations here.</p> :
          <AdminTable name="FIN Connect registrations" columns={["Applicant", "Registered for", "Institution", "Submitted", "Status", "Decision"]}>
            {result.data.slice(0, pageSize).map(row => <tr role="row" key={row.id}>
              <td role="cell" data-label="Applicant" className="break-words">
                <p className="font-semibold">{row.applicant_name ?? "Deleted account"}</p>
                <p className="text-xs text-muted-foreground">{row.applicant_email} · {row.phone}</p>
              </td>
              <td role="cell" data-label="Registered for" className="break-words">
                <p>{row.event_title ?? row.program_title}</p>
                {row.event_title && <p className="text-xs text-muted-foreground">{row.program_title}</p>}
              </td>
              <td role="cell" data-label="Institution" className="break-words">
                <p>{row.institution}</p>
                {row.chapter_city && <p className="text-xs text-muted-foreground">{row.chapter_city}</p>}
                {row.note && <p className="mt-1 text-xs text-muted-foreground">“{row.note}”</p>}
              </td>
              <td role="cell" data-label="Submitted">{dateTime(row.created_at)}</td>
              <td role="cell" data-label="Status">
                <span className={`inline-flex rounded-md px-2 py-1 text-xs font-medium ${statusBadge[row.status]}`}>{registrationStatusLabel[row.status]}</span>
                {row.decided_at && <p className="mt-1 text-xs text-muted-foreground">{row.decided_by_name ?? "Staff"} · {dateTime(row.decided_at)}</p>}
              </td>
              <td role="cell" data-label="Decision">
                <div className="flex flex-wrap gap-2">
                  {row.status !== "approved" && <button type="button" className={button} disabled={deciding === row.id}
                    onClick={() => decide(row, "approved")}>Approve</button>}
                  {row.status !== "rejected" && <button type="button" className={`${button} text-red-800`} disabled={deciding === row.id}
                    onClick={() => decide(row, "rejected")}>Reject</button>}
                </div>
              </td>
            </tr>)}
          </AdminTable>}
        {(page > 0 || result.data.length > pageSize) && <div className="flex items-center justify-end gap-3 border-t border-border p-4 text-sm">
          <button type="button" className={button} disabled={page === 0} onClick={() => setPage(value => value - 1)}>Previous</button>
          <span>Page {page + 1}</span>
          <button type="button" className={button} disabled={result.data.length <= pageSize} onClick={() => setPage(value => value + 1)}>Next</button>
        </div>}
      </>}
  </>;
}

function LabApplicationQueue({ revision: eventsRevision }: { revision: number }) {
  const [filter, setFilter] = useState<FinConnectRegistrationStatus | "">("pending");
  // "" = every application, "general" = sent without a cohort, otherwise a cohort's event ID.
  const [cohort, setCohort] = useState("");
  const events = useRequest<FinConnectAdminEvent[]>("/api/admin/fin-connect/events", eventsRevision);
  const cohorts = (events?.data ?? []).filter(event => event.area === "lab");
  const [page, setPage] = useState(0);
  const [revision, setRevision] = useState(0);
  const [deciding, setDeciding] = useState("");
  const [error, setError] = useState("");
  const query = new URLSearchParams({ limit: String(pageSize + 1), offset: String(page * pageSize) });
  if (filter) query.set("status", filter);
  if (cohort) query.set("cohort", cohort);
  const result = useRequest<FinLabApplication[]>(`/api/admin/fin-connect/lab-applications?${query}`, revision);

  const decide = (row: FinLabApplication, status: "approved" | "rejected") => {
    setDeciding(row.id);
    setError("");
    decideFinLabApplication(row.id, status)
      .then(() => setRevision(value => value + 1))
      .catch(failure => setError(failureMessage(failure)))
      .finally(() => setDeciding(""));
  };

  return <>
    <div className="flex flex-wrap gap-2 p-4" role="group" aria-label="Show Lab applications">
      {statusFilters.map(option => <button key={option.label} type="button" aria-pressed={filter === option.value}
        className={`${button} ${filter === option.value ? "border-primary bg-secondary" : ""}`}
        onClick={() => { setFilter(option.value); setPage(0); }}>
        {option.label}
      </button>)}
    </div>
    <div className="px-4 pb-3">
      <Field name="Cohort">
        <select className={`${field} sm:max-w-sm`} value={cohort} onChange={event => { setCohort(event.target.value); setPage(0); }}>
          <option value="">All cohorts</option>
          <option value="general">General (no cohort)</option>
          {cohorts.map(event => <option key={event.id} value={event.id}>{event.title}{event.is_active ? "" : " (switched off)"}</option>)}
        </select>
      </Field>
    </div>
    <p className="px-4 pb-3 text-sm text-muted-foreground">
      To open a new cohort, add a Developer Lab cohort under FIN CONNECT events. The student gets a notification when you
      approve or decline an application, and an email when you approve it.
    </p>
    {error && <p role="alert" className="px-4 pb-3 text-sm text-red-800">{error}</p>}
    {!result ? <AsyncState kind="loading" message="Loading Lab applications…" /> : result.error ?
      <AsyncState kind="error" message={result.error} onRetry={() => setRevision(value => value + 1)} /> :
      result.data && <>
        {result.data.length === 0 ? <p className="px-4 pb-4 text-sm text-muted-foreground">No applications here.</p> :
          <AdminTable name="FIN Developer Lab applications" columns={["Applicant", "Cohort", "Track", "Institution", "Submitted", "Status", "Decision"]}>
            {result.data.slice(0, pageSize).map(row => <tr role="row" key={row.id}>
              <td role="cell" data-label="Applicant" className="break-words">
                <p className="font-semibold">{row.applicant_name ?? "Deleted account"}</p>
                <p className="text-xs text-muted-foreground">{row.applicant_email} · {row.phone}</p>
              </td>
              <td role="cell" data-label="Cohort" className="break-words">{row.event_title ?? "General"}</td>
              <td role="cell" data-label="Track" className="break-words">
                <p>{row.track}</p>
                {row.portfolio_url && <a href={row.portfolio_url} target="_blank" rel="noopener noreferrer nofollow"
                  className="text-xs text-primary underline underline-offset-2 [overflow-wrap:anywhere]">{row.portfolio_url}</a>}
              </td>
              <td role="cell" data-label="Institution" className="break-words">
                <p>{row.institution}</p>
                {row.note && <p className="mt-1 text-xs text-muted-foreground">“{row.note}”</p>}
              </td>
              <td role="cell" data-label="Submitted">{dateTime(row.created_at)}</td>
              <td role="cell" data-label="Status">
                <span className={`inline-flex rounded-md px-2 py-1 text-xs font-medium ${statusBadge[row.status]}`}>{registrationStatusLabel[row.status]}</span>
                {row.decided_at && <p className="mt-1 text-xs text-muted-foreground">{row.decided_by_name ?? "Staff"} · {dateTime(row.decided_at)}</p>}
              </td>
              <td role="cell" data-label="Decision">
                <div className="flex flex-wrap gap-2">
                  {row.status !== "approved" && <button type="button" className={button} disabled={deciding === row.id}
                    onClick={() => decide(row, "approved")}>Approve</button>}
                  {row.status !== "rejected" && <button type="button" className={`${button} text-red-800`} disabled={deciding === row.id}
                    onClick={() => decide(row, "rejected")}>Reject</button>}
                </div>
              </td>
            </tr>)}
          </AdminTable>}
        {(page > 0 || result.data.length > pageSize) && <div className="flex items-center justify-end gap-3 border-t border-border p-4 text-sm">
          <button type="button" className={button} disabled={page === 0} onClick={() => setPage(value => value - 1)}>Previous</button>
          <span>Page {page + 1}</span>
          <button type="button" className={button} disabled={result.data.length <= pageSize} onClick={() => setPage(value => value + 1)}>Next</button>
        </div>}
      </>}
  </>;
}

/** FIN CONNECT registration and Developer Lab approvals, and the programs and events admins write, on the admin Programs tab. */
export default function FinConnectAdminPanel() {
  // Shared, so switching a program off also refreshes whether its events are shown.
  const [revision, setRevision] = useState(0);
  const changed = () => setRevision(value => value + 1);
  return <>
    <Collapsible id="fin-connect-admin-registrations" title="FIN CONNECT registrations">
      <RegistrationQueue />
    </Collapsible>
    <Collapsible id="fin-connect-admin-lab" title="FIN Developer Lab applications">
      <LabApplicationQueue revision={revision} />
    </Collapsible>
    <Collapsible id="fin-connect-admin-programs" title="FIN CONNECT programs">
      <ProgramsManager revision={revision} onChanged={changed} />
    </Collapsible>
    <Collapsible id="fin-connect-admin-events" title="FIN CONNECT events and Lab cohorts">
      <EventsManager revision={revision} onChanged={changed} />
    </Collapsible>
  </>;
}
