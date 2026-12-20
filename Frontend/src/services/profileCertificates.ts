import { fromBackendApplication } from "./applications";
import type { BackendApplication } from "./platform";

export function certificateReady(item: BackendApplication) {
  return fromBackendApplication(item).status === "Accepted" && item.documents_sent &&
    Boolean(item.supervisor_assessment_filename) && item.certificate_approved;
}

export function certificateStage(item: BackendApplication) {
  if (certificateReady(item)) return "Certificate ready";
  if (fromBackendApplication(item).status !== "Accepted") return "Awaiting application acceptance";
  if (!item.documents_sent) return "Awaiting placement documents";
  if (!item.supervisor_assessment_filename) return "Supervisor assessment required";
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
