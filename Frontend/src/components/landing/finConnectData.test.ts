import { it as test } from "node:test"
import assert from "node:assert/strict"
import { programsDoorwayText } from "./finConnectData"

test("the Programs & Events slide counts the programs that are switched on", () => {
  assert.deepEqual(programsDoorwayText(7), {
    description: "Seven flagship programs with lectures and career paths, plus a live calendar of summits, bootcamps and seminars.",
    meta: "7 programs · Free for now · Register with the desk",
  })
  assert.match(programsDoorwayText(1).meta, /^1 program ·/)
  assert.match(programsDoorwayText(1).description, /^One flagship program with/)
  assert.match(programsDoorwayText(25).description, /^25 flagship programs/)
  assert.doesNotMatch(programsDoorwayText(0).meta, /\d/)
})
