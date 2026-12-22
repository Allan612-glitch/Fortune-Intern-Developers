import { it as test } from "node:test";
import assert from "node:assert/strict";
import { documentSizeError, MAX_DOCUMENT_BYTES } from "./uploadLimit";

test("documents up to 4 MB are allowed and anything larger is refused before upload", () => {
  assert.equal(MAX_DOCUMENT_BYTES, 4 * 1024 * 1024);
  assert.equal(documentSizeError({ size: MAX_DOCUMENT_BYTES }), "");
  assert.equal(documentSizeError({ size: MAX_DOCUMENT_BYTES + 1 }), "Documents must be 4 MB or smaller.");
  assert.equal(documentSizeError({ size: 10 * 1024 * 1024 }, "Supervisor assessments"), "Supervisor assessments must be 4 MB or smaller.");
});
