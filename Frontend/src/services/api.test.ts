import assert from "node:assert/strict";
import test from "node:test";
import { photoSource } from "./api";

test("stored photos load from the API and older photos stay as they are", () => {
  assert.match(photoSource("/api/profile-photos/abc") ?? "", /\/api\/profile-photos\/abc$/);
  assert.equal(photoSource("data:image/jpeg;base64,AAAA"), "data:image/jpeg;base64,AAAA");
  assert.equal(photoSource(""), "");
  assert.equal(photoSource(null), null);
});
