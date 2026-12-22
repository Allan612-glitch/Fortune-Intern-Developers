import { fromBackendApplication } from "./applications";
import type { BackendApplication } from "./platform";

export function certificateReady(item: BackendApplication) {
  return fromBackendApplication(item).status === "Accepted" &&
    Boolean(item.supervisor_assessment_filename) && item.certificate_approved;
}

export function certificateStage(item: BackendApplication) {
  if (certificateReady(item)) return "Certificate ready";
  if (fromBackendApplication(item).status !== "Accepted") return "Awaiting application acceptance";
  if (!item.supervisor_assessment_filename) {
    return item.documents_sent ? "Supervisor assessment required" : "Awaiting placement documents";
  }
  return "Awaiting certificate approval";
}

export function profileCertificateGroups(items: BackendApplication[]) {
  const sorted = [...items].sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));
  return {
    approved: sorted.filter(certificateReady),
    progress: sorted.filter(item => !certificateReady(item) &&
      !["Rejected", "Withdrawn"].includes(fromBackendApplication(item).status)),
  };
}
