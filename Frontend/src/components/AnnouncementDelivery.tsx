import { useEffect, useState } from "react";
import { deliverAnnouncementEmails, type EmailDelivery } from "../services/platform";

/** Sends queued announcement emails while the page is open and shows how many are left. */
export default function AnnouncementDelivery({ trigger }: { trigger: number }) {
  const [delivery, setDelivery] = useState<EmailDelivery | null>(null);
  const [totals, setTotals] = useState({ sent: 0, failed: 0 });
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let active = true;
    let timer: number | undefined;
    let sent = 0;
    let failed = 0;
    let failures = 0;
    const run = async () => {
      try {
        const next = await deliverAnnouncementEmails();
        if (!active) return;
        failures = 0;
        sent += next.sent;
        failed += next.failed;
        setError("");
        setDelivery(next);
        setTotals({ sent, failed });
        if (next.pending > 0 && !next.paused) timer = window.setTimeout(() => void run(), next.sent ? 0 : 5000);
      } catch (requestError) {
        if (!active) return;
        failures += 1;
        if (failures < 4) timer = window.setTimeout(() => void run(), 5000 * failures);
        else setError(requestError instanceof Error ? requestError.message : "Unable to send the remaining emails.");
      }
    };
    void run();
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [trigger, retry]);

  const pending = delivery?.pending ?? 0;
  if (!error && !pending && !totals.sent && !totals.failed) return null;
  const count = (value: number) => value.toLocaleString();
  return (
    <div role="status" className="rounded-xl border border-border bg-white p-3 text-sm text-foreground">
      {pending > 0 && !delivery?.paused && !error && (
        <p>Sending announcement emails: {count(totals.sent)} sent, {count(pending)} left. Keep this page open to finish sooner.</p>
      )}
      {pending > 0 && delivery?.paused === "quota" && (
        <p>The Resend plan limit was reached. {count(pending)} emails are saved and will continue when the limit resets or the plan is upgraded.</p>
      )}
      {pending > 0 && delivery?.paused === "not_configured" && <p>Email is not set up, so {count(pending)} emails are waiting.</p>}
      {pending === 0 && !error && <p>Announcement emails finished: {count(totals.sent)} sent.</p>}
      {totals.failed > 0 && <p className="text-red-800">{count(totals.failed)} could not be sent.</p>}
      {error && <p className="text-red-800">Email sending stopped: {error}</p>}
      {(error || (pending > 0 && delivery?.paused)) && (
        <button type="button" onClick={() => setRetry((value) => value + 1)} className="mt-2 font-semibold text-primary hover:underline">Try again</button>
      )}
    </div>
  );
}
