import { Link } from "react-router-dom";
import { useProfileApplications } from "./useProfileApplications";
import AsyncState from "./AsyncState";
import { studentLink } from "./StudentPortalUI";

export default function ProfileApplicationDocuments() {
  const { items, loading, error, refresh } = useProfileApplications();
  const uploads = items.filter(item => item.resume_filename || item.supervisor_assessment_filename);
  return <section className="student-panel p-3 sm:p-4" aria-label="Application uploads">
    <h3 className="text-sm font-semibold">Application uploads</h3>
    <p className="mt-1 text-sm text-muted-foreground">Files already submitted with your applications are linked here, not copied into profile uploads. Open the application to access its CV and assessment details.</p>
    {loading ? <AsyncState kind="loading" message="Loading application uploads…" /> : error ? <AsyncState kind="error" message={error} onRetry={refresh} /> :
      !uploads.length ? <p className="mt-3 text-sm text-muted-foreground">No application documents uploaded yet.</p> :
        <ul className="mt-3 grid gap-3 sm:grid-cols-2">{uploads.map(item => <li key={item.id} className="min-w-0 rounded-xl border border-border bg-secondary p-3">
          <h4 className="break-words text-sm font-semibold">{item.program_name}</h4>
          {item.resume_filename && <p className="mt-2 break-words text-sm"><span className="font-semibold">Application CV:</span> {item.resume_filename}</p>}
          {item.supervisor_assessment_filename && <p className="mt-2 break-words text-sm"><span className="font-semibold">Submitted supervisor assessment:</span> {item.supervisor_assessment_filename}</p>}
          <Link className={`${studentLink} mt-3`} to={`/app/applications?${new URLSearchParams({ ref: item.id })}`}>View application documents</Link>
        </li>)}</ul>}
  </section>;
}
