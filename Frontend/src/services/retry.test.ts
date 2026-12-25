import assert from "node:assert/strict";
import test from "node:test";
import { retryDelay } from "./retry";

test("busy answers are retried after the time the server asks for", () => {
  assert.equal(retryDelay(503, "3", 1, 0), 3000);
  assert.equal(retryDelay(504, null, 1, 0), 1000);
  assert.equal(retryDelay(null, null, 2, 0), 2000);
  assert.equal(retryDelay(503, "3", 1, 1), 4500);
});
test("final answers, long waits and repeated failures are shown to the student", () => {
  assert.equal(retryDelay(401, null, 1), null);
  assert.equal(retryDelay(500, null, 1), null);
  assert.equal(retryDelay(429, "600", 1), null);
  assert.equal(retryDelay(429, null, 1), null);
  assert.equal(retryDelay(503, "3", 3), null);
});
