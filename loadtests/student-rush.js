// Many different students sign in at the same moment from one shared IP address
// (a campus Wi-Fi network), then open their dashboard.
// Create the accounts first with loadtests/seed_students.py.
import http from "k6/http";
import { check } from "k6";
import { Counter, Rate, Trend } from "k6/metrics";

const base = (__ENV.BASE_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");
if (!/^http:\/\/(?:127\.0\.0\.1|localhost)(?::\d+)?$/i.test(base)) {
  throw new Error("This test is restricted to a local HTTP server (localhost or 127.0.0.1).");
}
const students = Number(__ENV.STUDENTS || "300");
const pages = ["/api/auth/me", "/api/profile", "/api/dashboard", "/api/notifications", "/api/notifications/unread-count", "/api/programs", "/api/announcements"];

export const options = {
  scenarios: { rush: { executor: "per-vu-iterations", vus: students, iterations: 1, maxDuration: "90s" } },
  summaryTrendStats: ["med", "p(95)", "max"],
};
const signedIn = new Rate("students_signed_in");
const pageOk = new Rate("pages_loaded");
const loginTime = new Trend("login_time", true);
const status = { 403: new Counter("status_403"), 429: new Counter("status_429"), 500: new Counter("status_500"), 503: new Counter("status_503") };
const count = (response) => { if (status[response.status]) status[response.status].add(1); };

export default function () {
  const login = http.post(`${base}/api/auth/login`, JSON.stringify({ email: `load-${__VU}@example.test`, password: "load-test-password" }),
    { headers: { "Content-Type": "application/json" }, timeout: "60s" });
  count(login);
  loginTime.add(login.timings.duration);
  signedIn.add(login.status === 200);
  if (login.status !== 200) return;
  const headers = { Authorization: `Bearer ${login.json("access_token")}` };
  for (const response of http.batch(pages.map((path) => ["GET", base + path, null, { headers, timeout: "60s" }]))) {
    count(response);
    pageOk.add(response.status === 200);
    check(response, { "page loaded": (r) => r.status === 200 });
  }
}
