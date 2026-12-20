import { it as test } from "node:test"
import assert from "node:assert/strict"
import { availableRoleSeats, canExportDirectory } from "./roleActions"
import type { Executive } from "../../services/chapters"
const seat = (id: string, status: string): Executive => ({ id, status, chapter: "atu", role: "Campus Ambassador", name: "", bio: "", email: "", phone: "", resp: [], photo: null })
test("students can choose open roles but not filled roles", () => {
  assert.deepEqual(availableRoleSeats([seat("filled", "active"), seat("open", "seat")]).map((entry) => entry.id), ["open"])
  assert.deepEqual(availableRoleSeats([seat("filled", "active")]), [])
})

test("directory exports are available only to administrators", () => {
  assert.equal(canExportDirectory(false), false)
  assert.equal(canExportDirectory(true), true)
})
