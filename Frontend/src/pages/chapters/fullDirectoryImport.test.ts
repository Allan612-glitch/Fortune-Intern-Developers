import { describe, it as test } from "node:test"
import assert from "node:assert/strict"
import { parseFullDirectory } from "./fullDirectoryImport"
const chapter = { id: "campus", name: "Campus", inst: "Campus", type: "Other Institution", city: "", region: "", notes: "Pending establishment" }
const executive = (id: string, role: string) => ({ id, role, chapter: "campus", name: "Named member", status: "active", email: "private@example.test", phone: "0123456789", bio: "", resp: ["Documented duty"], photo: null })
describe("complete directory import", () => {
  test("keeps exact deputy roles, responsibilities and private contacts", () => {
    const input = { chapters: [chapter], executives: [executive("one", "Media Head"), executive("two", "Deputy Media Head")] }
    assert.deepEqual(parseFullDirectory(JSON.stringify(input)), input)
  })
  test("does not add old chapters or generate undocumented seats", () => {
    assert.deepEqual(parseFullDirectory(JSON.stringify({ chapters: [chapter], executives: [] })), { chapters: [chapter], executives: [] })
  })
  test("rejects executive references outside the document", () => {
    assert.throws(() => parseFullDirectory(JSON.stringify({ chapters: [chapter], executives: [{ ...executive("one", "President"), chapter: "absent" }] })))
  })
  test("rejects duplicate IDs", () => {
    assert.throws(() => parseFullDirectory(JSON.stringify({ chapters: [chapter, chapter], executives: [] })))
  })
  test("leaves legacy text imports separate", () => { assert.equal(parseFullDirectory("Campus Ambassador: Name"), null) })
})

import { CHAPTERS, buildSeats, restrictToDocument } from "./data"
test("only the fourteen documented institutions are initial chapters", () => {
  assert.deepEqual(CHAPTERS.map((c) => c.id), ["knust", "upsa", "unimac", "ucc", "ug", "uenr", "wisconsin", "kstu", "gctu", "htu", "pentecost", "uds", "atu", "holy-spirit-college"])
  assert.equal(buildSeats().length, 53)
  assert.ok(buildSeats().every((e) => !e.email && !e.phone))
})
test("undocumented universities cannot appear from old saved directory data", () => {
  const result = restrictToDocument({ chapters: [CHAPTERS[0], { ...chapter, id: "not-documented" }], executives: [{ ...executive("one", "President"), chapter: CHAPTERS[0].id }, { ...executive("two", "President"), chapter: "not-documented" }] })
  assert.deepEqual(result.chapters.map((c) => c.id), ["knust"])
  assert.equal(result.executives.length, 1)
})
