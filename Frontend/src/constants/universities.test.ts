import { it as test } from "node:test"
import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { ghanaUniversities } from "./universities"

test("shared university list has 14 institutions plus Other", () => {
  assert.equal(ghanaUniversities.length, 15)
  assert.equal(ghanaUniversities[ghanaUniversities.length - 1], "Other")
  assert.equal(new Set(ghanaUniversities).size, ghanaUniversities.length)
})

test("both sign-up and internship application import the shared university list", () => {
  const auth = readFileSync(new URL("../pages/AuthPage.tsx", import.meta.url), "utf8")
  const apply = readFileSync(new URL("../components/ApplyFormModal.tsx", import.meta.url), "utf8")
  assert.match(auth, /from "\.\.\/constants\/universities"/)
  assert.match(apply, /from "\.\.\/constants\/universities"/)
})
