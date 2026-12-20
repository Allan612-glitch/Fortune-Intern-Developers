import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import type { AppUser, AppPage } from "../App";
import AsyncState from "../components/AsyncState";
import { getDashboard, listPrograms, type DashboardSummary, type Program } from "../services/platform";
import { applicationCheckoutEnabled } from "../services/applicationCheckout";
import applicationStudent from "../assets/application-student.jpg";
import finConnectBackground from "../assets/fin-connect-background.webp";
import finChaptersBackground from "../assets/fin-chapters-background.webp";

const process = [
  {
    step: "01",
    title: "Discover",
    desc: "Find roles matched to your course, skills, and preferred location.",
  },
  {
    step: "02",
    title: "Complete your application",
    desc: "Fill in your details and attach a cv if you have one.",
  },
  {
    step: "03",
    title: "Pay and submit",
    desc: "Pay processing fee to receive your recommendation letter and supervisor assessment form.",
  },
  {
    step: "04",
    title: "Track application",
    desc: "Send your internship letter to the company while FIN does a follow up on your application for you.",
  },
  {
    step: "05",
    title: "Completion & Certification",
    desc: "After you complete your internship program, upload a signed and stamped supervisor assessment form for that particular internship program. Once FIN reviews and approves, you can download your official internship certificate.",
  },
];

interface HomePageProps {
  user: AppUser;
  setPage: (p: AppPage) => void;
}

// Same navy and gold card style as the Chapters card on the landing page.
const communityCards = [
  {
    eyebrow: "One network, many doorways",
    title: "FIN Connect",
    background: finConnectBackground,
    backgroundPosition: "center 40%",
    desc: "Explore our live programs, the curriculum, the Developer Lab and our partner ecosystem.",
    action: "Explore FIN Connect",
    to: "/app/fin-connect",
  },
  {
    eyebrow: "Find your FIN community",
    title: "FIN Chapters",
    background: finChaptersBackground,
    backgroundPosition: "center 30%",
    desc: "Discover the campus communities connecting students across Ghana, meet the founding team, and see how FIN helps students learn, lead, and grow.",
    action: "Explore FIN Chapters",
    to: "/chapters",
  },
];

export default function HomePage({ user, setPage }: HomePageProps) {
  const [programs, setPrograms] = useState<Program[]>([]);
  const [dashboard, setDashboard] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [retryCount, setRetryCount] = useState(0);
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    Promise.all([listPrograms(), getDashboard()])
      .then(([openPrograms, summary]) => {
        if (!active) return;
        setPrograms(openPrograms);
        setDashboard(summary);
      })
      .catch((requestError) => {
        if (active) {
          setError(
            requestError instanceof Error
              ? requestError.message
              : "Unable to load your opportunities.",
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [retryCount]);

  const stat = (value?: number) => (loading || error ? "–" : String(value ?? 0));

  return (
    <div className="overflow-hidden bg-white">
      <section className="relative gradient-hero text-white overflow-hidden">
        <img
          src={applicationStudent}
          alt=""
          aria-hidden="true"
          width={736}
          height={413}
          fetchPriority="high"
          className="absolute inset-0 h-full w-full object-cover object-center"
        />
        <div
          aria-hidden="true"
          className="absolute inset-0"
          style={{ background: "linear-gradient(90deg, rgba(26, 31, 58, 0.88), rgba(26, 31, 58, 0.72))" }}
        />
        <div className="relative max-w-6xl mx-auto px-4 sm:px-6 py-10 lg:py-20 grid lg:grid-cols-[1.08fr_.92fr] gap-10 items-center">
          <div>
            <Link
              to="/"
              className="flex w-fit items-center gap-2 min-h-[44px] px-4 mb-6 rounded-xl border border-white/20 bg-white/10 text-white text-sm font-semibold hover:bg-white/15 transition-colors"
            >
              <svg
                className="w-4 h-4 flex-shrink-0"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
                aria-hidden="true"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M15 19l-7-7 7-7"
                />
              </svg>
              Back to landing page
            </Link>
            <div className="inline-flex items-center gap-2 text-white/70 text-xs font-semibold uppercase tracking-[0.18em] mb-5">
              Welcome back, {user.name.split(" ")[0]}
            </div>
            <h1 className="font-display font-extrabold text-4xl sm:text-5xl lg:text-6xl leading-[1.1] max-w-2xl">
              Your career starts with the{" "}
              <span className="text-[var(--story-gold)]">right opportunity.</span>
            </h1>
            <p className="font-display mt-5 text-white/65 text-base sm:text-lg max-w-xl leading-relaxed">
              Discover internships across Ghana, submit a standout application,
              and let FIN handle the outreach while you track every move.
            </p>
            <div className="flex flex-col sm:flex-row gap-3 mt-8">
              <button
                onClick={() => setPage("apply")}
                className="px-6 py-3.5 rounded-xl bg-accent text-accent-foreground text-sm font-bold hover:bg-amber-300 transition-colors"
              >
                Apply
              </button>
              <button
                onClick={() => setPage("programs")}
                className="px-6 py-3.5 rounded-xl border border-white/20 bg-white/10 text-white text-sm font-semibold hover:bg-white/15 transition-colors"
              >
                Explore programs
              </button>
            </div>
            {applicationCheckoutEnabled && (
              <div className="flex flex-wrap items-center gap-x-6 gap-y-2 mt-7 text-xs text-white/70">
                <span className="flex items-center gap-2">
                  <CheckIcon /> Secure Paystack checkout
                </span>
              </div>
            )}
          </div>

          <div className="relative">
            <div className="relative rounded-3xl bg-white text-foreground overflow-hidden border border-border">
              <div className="px-5 py-4 border-b border-border flex items-center justify-between">
                <div>
                  <p className="text-[10px] uppercase tracking-widest text-muted-foreground font-bold">
                    Application tracker
                  </p>
                  <p className="font-semibold text-sm mt-1">
                    Your progress this month
                  </p>
                </div>
                <span className="text-[10px] font-bold px-2.5 py-1.5 rounded-full bg-secondary text-primary">
                  {loading ? "Loading..." : error ? "Unavailable" : `${dashboard?.active_applications ?? 0} active`}
                </span>
              </div>
              <div className="p-5">
                <div
                  className={`grid grid-cols-4 gap-2 mb-6 ${loading ? "motion-safe:animate-pulse" : ""}`}
                  aria-busy={loading}
                >
                  {[
                    ["Applications", stat(dashboard?.total_applications)],
                    ["Active", stat(dashboard?.active_applications)],
                    ["Interviews", stat(dashboard?.interviews)],
                    ["Offers", stat(dashboard?.accepted_applications)],
                  ].map(([label, value], index) => (
                    <div
                      key={label}
                      className={`rounded-xl p-3 ${index === 3 ? "bg-accent" : "bg-secondary"}`}
                    >
                      <p className="text-xl font-display">{value}</p>
                      <p className="text-[9px] text-muted-foreground mt-1">
                        {label}
                      </p>
                    </div>
                  ))}
                </div>
                <div className="space-y-3">
                  {loading && (
                    <div
                      className="h-16 rounded-xl bg-muted motion-safe:animate-pulse"
                      aria-hidden="true"
                    />
                  )}
                  {(dashboard?.recent_applications || []).slice(0, 2).map((application) => (
                    <div
                      key={application.id}
                      className="flex items-center gap-3 border border-border rounded-xl p-3"
                    >
                      <div
                        className="w-10 h-10 rounded-xl flex items-center justify-center text-xs font-bold bg-secondary text-primary"
                      >
                        {application.program_name.slice(0, 2).toUpperCase()}
                      </div>
                      <div className="min-w-0 flex-1">
                        <p className="text-xs font-semibold truncate">
                          {application.program_name}
                        </p>
                      </div>
                      <span className="text-[10px] font-semibold px-2 py-1 rounded-full bg-secondary text-primary">{application.status}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>

      </section>

      <section className="bg-surface border-y border-border">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-12 lg:py-20 grid lg:grid-cols-[.8fr_1.2fr] gap-10 lg:gap-16 items-start">
          <div className="lg:sticky lg:top-20">
            <p className="text-xs uppercase tracking-[0.18em] font-bold text-[var(--gold-text)] mb-2">
              How Application Works
            </p>
            <h2 className="font-display text-3xl sm:text-4xl">
              Five clear steps for a stronger application
            </h2>
            <p className="text-sm text-muted-foreground leading-relaxed mt-4">
              You stay in control. Follow these five steps from application to certification.
            </p>
            <button
              onClick={() => setPage("programs")}
              className="mt-6 text-sm font-bold text-primary flex items-center gap-2 hover:gap-3 transition-all"
            >
              Find your next role <span>→</span>
            </button>
          </div>
          <div className="space-y-3">
            {process.map((item) => (
              <div
                key={item.step}
                className="rounded-2xl border border-border p-5 flex gap-5 bg-white"
              >
                <span className="font-mono text-xs font-bold text-primary bg-secondary rounded-lg w-9 h-9 flex items-center justify-center flex-shrink-0">
                  {item.step}
                </span>
                <div>
                  <h3 className="font-semibold text-sm">{item.title}</h3>
                  <p className="text-xs text-muted-foreground leading-relaxed mt-1">
                    {item.desc}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="max-w-6xl mx-auto px-4 sm:px-6 py-12 lg:py-20">
        <div className="flex items-center justify-between mb-6">
          <div>
            <p className="text-xs uppercase tracking-[0.18em] font-bold text-[var(--gold-text)] mb-2">
              Fresh opportunities
            </p>
            <h2 className="font-display text-3xl">Hiring now</h2>
          </div>
          <button
            onClick={() => setPage("programs")}
            className="text-sm font-semibold text-primary hover:underline"
          >
            View all roles
          </button>
        </div>
        {loading && (
          <div
            className="grid md:grid-cols-3 gap-4"
            aria-label="Loading opportunities"
            aria-live="polite"
          >
            <HomeCardSkeleton />
            <HomeCardSkeleton />
            <HomeCardSkeleton />
          </div>
        )}
        {!loading && error && (
          <AsyncState
            kind="error"
            message={error}
            onRetry={() => setRetryCount((count) => count + 1)}
          />
        )}
        {!loading && !error && programs.length === 0 && (
          <AsyncState
            kind="empty"
            message="No open programs right now. Please check back soon."
          />
        )}
        {!loading && !error && programs.length > 0 && (
        <div className="grid md:grid-cols-3 gap-4">
          {programs.slice(0, 3).map((program, index) => (
            <article
              key={program.id}
              className="bg-white border border-border rounded-2xl p-5 hover-lift"
            >
              <div className="flex items-start justify-between">
                <div
                  className={`w-11 h-11 rounded-xl flex items-center justify-center text-xs font-bold ${["bg-accent text-accent-foreground", "bg-amber-300 text-accent-foreground", "bg-primary text-white"][index % 3]}`}
                >
                  {program.company.slice(0, 2).toUpperCase()}
                </div>
                <span className="text-[10px] font-semibold px-2 py-1 rounded-full bg-accent/20 text-[var(--gold-text)]">
                  New
                </span>
              </div>
              <h3 className="font-semibold text-sm mt-5">{program.name}</h3>
              <p className="text-xs text-muted-foreground mt-1">
                {program.company}
              </p>
              <div className="flex items-center justify-between mt-5 pt-4 border-t border-border">
                <span className="text-[11px] text-muted-foreground">
                  {program.location}
                </span>
              </div>
              <button
                onClick={() => setPage("programs")}
                className="w-full mt-4 py-2.5 rounded-xl bg-secondary text-primary text-xs font-bold hover:bg-primary hover:text-white transition-colors"
              >
                View and apply
              </button>
            </article>
          ))}
        </div>
        )}
      </section>

      <section className="max-w-6xl mx-auto px-4 sm:px-6 pb-12 lg:pb-20 grid md:grid-cols-2 gap-4">
        {communityCards.map((card) => (
          <article
            key={card.to}
            className="chapter-callout fin-photo-panel flex flex-col items-center rounded-3xl p-7 sm:p-10 text-center"
          >
            <img
              src={card.background}
              alt=""
              aria-hidden="true"
              loading="lazy"
              decoding="async"
              className="fin-photo-background"
              style={{ objectPosition: card.backgroundPosition }}
            />
            <div className="fin-photo-overlay" aria-hidden="true" />
            <span className="text-xs uppercase tracking-[0.18em] font-bold text-[var(--story-gold)]">
              {card.eyebrow}
            </span>
            <h2 className="font-display text-3xl sm:text-4xl mt-3">
              {card.title}
            </h2>
            <p className="text-sm leading-relaxed mt-4 mb-8">{card.desc}</p>
            <Link
              to={card.to}
              className="mt-auto px-6 py-3.5 inline-flex items-center justify-center rounded-xl text-sm font-bold transition-colors"
            >
              {card.action}
            </Link>
          </article>
        ))}
      </section>

      <section className="max-w-6xl mx-auto px-4 sm:px-6 pb-14 lg:pb-20">
        <div className="gradient-hero rounded-3xl p-7 sm:p-10 text-white relative overflow-hidden">
          <img
            src={applicationStudent}
            alt=""
            aria-hidden="true"
            loading="lazy"
            decoding="async"
            className="absolute inset-0 h-full w-full object-cover object-center"
          />
          <div
            aria-hidden="true"
            className="absolute inset-0"
            style={{ background: "linear-gradient(90deg, rgba(26, 31, 58, 0.88), rgba(26, 31, 58, 0.72))" }}
          />
          <div className="relative flex flex-col lg:flex-row lg:items-center justify-between gap-6">
            <div>
              <p className="text-xs uppercase tracking-[0.18em] font-bold text-accent mb-2">
                Ready when you are
              </p>
              <h2 className="font-display text-3xl sm:text-4xl">
                Your next opportunity is already here.
              </h2>
              <p className="text-sm text-white/60 mt-3">
                Browse hundreds of roles from trusted companies across Ghana.
              </p>
            </div>
            <button
              onClick={() => setPage("programs")}
              className="px-6 py-3.5 rounded-xl bg-accent text-accent-foreground text-sm font-bold flex-shrink-0 hover:bg-amber-300 transition-colors"
            >
              Browse all internships
            </button>
          </div>
        </div>
      </section>
    </div>
  );
}

function CheckIcon({ className = "text-accent" }: { className?: string }) {
  return (
    <svg
      className={`w-4 h-4 ${className} flex-shrink-0`}
      fill="none"
      stroke="currentColor"
      viewBox="0 0 24 24"
    >
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth={2}
        d="M5 13l4 4L19 7"
      />
    </svg>
  );
}

function HomeCardSkeleton() {
  return (
    <div className="rounded-2xl border border-border bg-white p-5" aria-hidden="true">
      <div className="motion-safe:animate-pulse">
        <div className="h-11 w-11 rounded-xl bg-muted" />
        <div className="mt-5 h-4 w-4/5 rounded bg-muted" />
        <div className="mt-3 h-3 w-1/2 rounded bg-muted" />
        <div className="mt-5 h-10 w-full rounded-xl bg-muted" />
      </div>
    </div>
  );
}
