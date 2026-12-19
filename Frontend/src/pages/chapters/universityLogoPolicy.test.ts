import { it as test } from "node:test"
import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { universityLogos } from "./universityLogos"

const config = JSON.parse(readFileSync(new URL("../../../vercel.json", import.meta.url), "utf8"))
const headers = config.headers.find((entry: { source: string }) => entry.source === "/(.*)").headers
const policy: string = headers.find((entry: { key: string }) => entry.key === "Content-Security-Policy").value
const directives = Object.fromEntries(policy.split(";").map((part) => part.trim().split(/\s+/)).filter(([name]) => name).map(([name, ...values]) => [name, values]))
const host = "https://id-preview--0e7060b8-0443-4760-9b3e-2a238343ae64.lovable.app"

test("all fourteen official logos are allowed by the published image rule", () => {
  assert.equal(Object.keys(universityLogos).length, 14)
  for (const url of Object.values(universityLogos)) {
    assert.equal(new URL(url).origin, host)
    assert.ok(directives["img-src"].includes(new URL(url).origin))
  }
})

test("the logo permission is exact and restricted to images", () => {
  assert.deepEqual(directives["img-src"], ["'self'", "data:", "blob:", "https://images.unsplash.com", "https://fortune-intern-developers-backend.vercel.app", host])
  for (const [name, values] of Object.entries(directives)) {
    if (name !== "img-src") assert.ok(!values.includes(host))
  }
  assert.deepEqual(directives["default-src"], ["'self'"])
  assert.deepEqual(directives["object-src"], ["'none'"])
  assert.deepEqual(directives["frame-ancestors"], ["'self'"])
})
