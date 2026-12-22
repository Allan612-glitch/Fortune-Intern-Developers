import { it as test } from "node:test";
import assert from "node:assert/strict";
import { certificateReady, certificateStage, profileCertificateGroups } from "./profileCertificates";
import type { BackendApplication } from "./platform";
const item = (id: string, changes: Partial<BackendApplication> = {}): BackendApplication => ({
  id, user_id: "owner", program_id: null, program_name: "Internship", status: "accepted",
  documents_sent: true, supervisor_assessment_filename: "signed.pdf", certificate_approved: true,
  created_at: "2026-12-20T00:00:00Z", resume_filename: null, internship_start_date: "2026-10-01", internship_end_date: "2026-12-01",
  applicant_name: null, gender: null, student_index_number: null, year_of_study: null, suggested_company: null,
  requires_minor_review: false, applicant_institution: null, applicant_course: null, applicant_contact: null,
  host_company_name: null, host_company_address: null, ...changes,
});
test("profile certificates use the existing acceptance, documents, assessment and approval requirements", () => {
  assert.equal(certificateReady(item("ready")), true);
  for (const changes of [{ status: "review" }, { supervisor_assessment_filename: null }, { certificate_approved: false }]) {
    assert.equal(certificateReady(item("not-ready", changes)), false);
  }
});
test("an approved certificate stays available when the placement documents email was not delivered", () => {
  const approved = item("email-failed", { documents_sent: false });
  assert.equal(certificateReady(approved), true);
  assert.equal(certificateStage(approved), "Certificate ready");
  assert.deepEqual(profileCertificateGroups([approved]).approved.map(row => row.id), ["email-failed"]);
  assert.equal(certificateStage(item("waiting", { documents_sent: false, certificate_approved: false })), "Awaiting certificate approval");
});
test("approved certificates are separate from in-progress applications and closed applications are not in progress", () => {
  const groups = profileCertificateGroups([item("pending", { certificate_approved: false }), item("ready"), item("rejected", {status:"rejected"}), item("withdrawn", {status:"withdrawn"})]);
  assert.deepEqual(groups.approved.map(row => row.id), ["ready"]);
  assert.deepEqual(groups.progress.map(row => row.id), ["pending"]);
});
test("in-progress stages identify the next existing requirement", () => {
  assert.equal(certificateStage(item("a", {status:"submitted"})), "Awaiting application acceptance");
  assert.equal(certificateStage(item("b", {documents_sent:false, supervisor_assessment_filename:null})), "Supervisor assessment required");
  assert.equal(certificateStage(item("c", {supervisor_assessment_filename:null})), "Supervisor assessment required");
  assert.equal(certificateStage(item("d", {certificate_approved:false})), "Awaiting certificate approval");
});
