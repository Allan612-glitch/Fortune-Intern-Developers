import { useState } from "react";
import { Link } from "react-router-dom";
import { printCompletionCertificate } from "../services/platform";
import { certificateStage, profileCertificateGroups } from "../services/profileCertificates";
import { useProfileApplications } from "./useProfileApplications";
import { studentLink } from "./StudentPortalUI";
import AsyncState from "./AsyncState";

export default function ProfileCertificates() {
  const { items, loading, error, refresh } = useProfileApplications();
  const [busy, setBusy] = useState("");
  const [printError, setPrintError] = useState("");
  const { approved, progress } = profileCertificateGroups(items);
  async function print(id: string) {
    setBusy(id); setPrintError("");
    try { await printCompletionCertificate(id); }
    catch (failure) { setPrintError(failure instanceof Error ? failure.message : "Unable to prepare your certificate. Please try again."); }
    finally { setBusy(""); }
  }
  return <section className="space-y-3" aria-label="Your certificates">
    <div className="student-panel p-3 sm:p-4">
      <h2 className="text-base font-semibold">Certificates</h2>
      <p className="mt-1 text-sm text-muted-foreground">Your official FIN certificates appear here after internship completion, supervisor assessment submission and FIN approval.</p>
      <p className="mt-2 text-sm text-muted-foreground">Print / Save certificate as PDF opens your browser’s print options. Choose Save as PDF to save the file; on a phone, use the available save or share option.</p>
      <button type="button" className={`${studentLink} mt-3`} disabled={loading} onClick={refresh}>Refresh certificates</button>
    </div>
    {loading ? <AsyncState kind="loading" message="Loading your certificates…" /> : error ? <AsyncState kind="error" message={error} onRetry={refresh} /> : <>
      {printError && <p className="student-panel p-3 text-sm text-red-600" role="alert">{printError}</p>}
      <section aria-label="Approved certificates" className="student-panel p-3 sm:p-4">
        <h3 className="text-sm font-semibold">Approved certificates</h3>
        {!approved.length ? <p className="mt-2 text-sm text-muted-foreground">No approved certificates yet. Complete your internship and submit the signed and stamped supervisor assessment for FIN review.</p> :
          <ul className="mt-3 grid gap-3 sm:grid-cols-2">{approved.map(item => <li key={item.id} className="min-w-0 rounded-xl border border-border bg-secondary p-3">
            <p className="text-xs font-semibold text-primary">Certificate ready</p>
            <h4 className="mt-1 break-words text-sm font-semibold">{item.program_name}</h4>
            <p className="mt-1 break-words text-sm text-muted-foreground">{item.host_company_name || "Host organization not recorded"}</p>
            <p className="mt-2 text-xs text-muted-foreground">Internship dates: {item.internship_start_date || "Not recorded"} to {item.internship_end_date || "Not recorded"}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              <button type="button" className={`${studentLink} max-w-full py-2 text-left`} disabled={Boolean(busy)} aria-busy={busy === item.id} onClick={() => void print(item.id)}>{busy === item.id ? "Preparing certificate…" : "Print / Save certificate as PDF"}</button>
              <Link className="inline-flex min-h-10 items-center text-sm font-semibold text-primary underline" to={`/app/applications?${new URLSearchParams({ ref: item.id })}`}>View application</Link>
            </div>
          </li>)}</ul>}
      </section>
      <section aria-label="In-progress applications" className="student-panel p-3 sm:p-4">
        <h3 className="text-sm font-semibold">In-progress applications</h3>
        {!progress.length ? <p className="mt-2 text-sm text-muted-foreground">No applications are currently progressing towards a certificate.</p> :
          <ul className="mt-3 grid gap-3 sm:grid-cols-2">{progress.map(item => <li key={item.id} className="min-w-0 rounded-xl border border-border bg-secondary p-3">
            <h4 className="break-words text-sm font-semibold">{item.program_name}</h4>
            <p className="mt-1 break-words text-sm text-muted-foreground">{item.host_company_name || "Host organization not recorded"}</p>
            <p className="mt-2 text-sm font-semibold">{certificateStage(item)}</p>
            <Link className={`${studentLink} mt-3`} to={`/app/applications?${new URLSearchParams({ ref: item.id })}`}>View application and next steps</Link>
          </li>)}</ul>}
      </section>
    </>}
  </section>;
}
