import { it as test } from "node:test"
import assert from "node:assert/strict"
import { defaultFaqCategory, filterFaqs, faqs } from "./faqData"

test("FAQs initially show only Getting started questions", () => {
  assert.equal(defaultFaqCategory, "start")
  assert.deepEqual(filterFaqs().map(({ item }) => item.q), [
    "What exactly is Fortune Intern Network?",
    "Who can join FIN?",
    "Does it cost anything to sign up or browse?",
    "How do I apply, step by step?",
  ])
})

test("visitors can choose All questions or a different topic", () => {
  assert.equal(filterFaqs("all").length, faqs.length)
  const payments = filterFaqs("pay")
  assert.ok(payments.length > 0)
  assert.ok(payments.every(({ item }) => item.cat === "pay"))
  assert.ok(!payments.some(({ item }) => item.cat === "start"))
})

test("search stays within the selected topic and retains original answer indices", () => {
  const matches = filterFaqs("start", "  WHO CAN JOIN  ")
  assert.equal(matches.length, 1)
  assert.equal(matches[0].item.q, "Who can join FIN?")
  assert.equal(faqs[matches[0].index], matches[0].item)
  assert.equal(filterFaqs("start", "refund").length, 0)
  assert.ok(filterFaqs("all", "refund").length > 0)
})
