import { it as test } from "node:test"
import assert from "node:assert/strict"
import { faqs } from "./faqData"
import { finDoorways, programs } from "./finConnectData"

test("FIN Connect programs and events are free for now", () => {
  assert.equal(programs.length, 7)
  assert.ok(programs.every((program) => program.fee === 0))
  assert.ok(programs.every((program) => !/(?:GHS|GH₵)\s*[1-9]/.test(program.tag)))
  assert.match(finDoorways.find((doorway) => doorway.id === "programs")?.meta || "", /Free for now/)
})

test("internship fee wording uses GHS 5 without legacy no-fee claims", () => {
  const copy = JSON.stringify(faqs)
  assert.match(copy, /GHS 5 processing fee per application/)
  assert.doesNotMatch(copy, /GH₵4|GHS 4|No application fee is currently collected|Application payment is temporarily bypassed|no fee is currently collected/i)
  assert.doesNotMatch(copy, /GHS (?:30|50|80|100)/)
  assert.doesNotMatch(copy, /GH₵5/)
  assert.doesNotMatch(copy, /roles, photos and contacts/i)
})
