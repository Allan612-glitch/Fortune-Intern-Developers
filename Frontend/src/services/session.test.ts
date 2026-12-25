import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

class Memory {
  values = new Map<string, string>();
  getItem(key: string) { return this.values.get(key) ?? null; }
  setItem(key: string, value: string) { this.values.set(key, value); }
  removeItem(key: string) { this.values.delete(key); }
}
const localStorage = new Memory();
const sessionStorage = new Memory();
localStorage.setItem("fortune-intern-access-token", "saved-by-an-old-version");
const page = Object.assign(new EventTarget(), { localStorage, sessionStorage, location: { pathname: "/" } });
Object.assign(globalThis, { window: page, localStorage, sessionStorage });

const api: typeof import("./api") = await import("./api?session-test" as string);
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const stored = () => [...localStorage.values.values(), ...sessionStorage.values.values()].join();

test("the token is never written to browser storage", () => {
  assert.equal(localStorage.getItem("fortune-intern-access-token"), null);
  api.setAccessToken("secret-token", true);
  assert.equal(api.getAccessToken(), "secret-token");
  assert.doesNotMatch(stored(), /secret-token/);
  assert.equal(api.isSignedIn(), true);
  api.setAccessToken(null);
  assert.equal(api.isSignedIn(), false);
});

test("after a reload, calls made together share one new token", async () => {
  api.setAccessToken(null);
  localStorage.setItem("fortune-intern-signed-in", "1");
  const calls: string[] = [];
  globalThis.fetch = (async (url: string, init: RequestInit) => {
    calls.push(url);
    if (url.endsWith("/refresh")) return json({ access_token: "fresh", remember_me: true });
    return json({ sent: new Headers(init.headers).get("Authorization") });
  }) as typeof fetch;
  const answers = await Promise.all(["/api/profile", "/api/dashboard"].map((path) => api.apiRequest<{ sent: string }>(path)));
  assert.deepEqual(answers.map((answer) => answer.sent), ["Bearer fresh", "Bearer fresh"]);
  assert.equal(calls.filter((url) => url.endsWith("/refresh")).length, 1);
});

test("visitors and ended sessions can still load public pages", async () => {
  api.setAccessToken(null);
  const calls: string[] = [];
  globalThis.fetch = (async (url: string) => {
    calls.push(url);
    return url.endsWith("/refresh") ? json({}, 401) : json([]);
  }) as typeof fetch;
  await api.apiRequest("/api/programs");
  assert.equal(calls.length, 1);
  localStorage.setItem("fortune-intern-signed-in", "1");
  await api.apiRequest("/api/programs");
  assert.equal(api.isSignedIn(), false);
});

test("the website passes sign-in calls to the backend before its catch-all page rule", () => {
  const { rewrites } = JSON.parse(readFileSync("vercel.json", "utf8")) as { rewrites: { source: string; destination: string }[] };
  assert.equal(rewrites[0].source, "/api/auth/:path*");
  assert.match(rewrites[0].destination, /^https:\/\/[\w.-]+\/api\/auth\/:path\*$/);
});
