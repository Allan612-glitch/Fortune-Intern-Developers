import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import logo from "../../assets/logo.webp";
import ThemeToggle from "../ThemeToggle";
import Icon from "../ui/Icon";

const links = [
  { label: "Home", to: "/" },
  { label: "Opportunities", to: "/#internships" },
  { label: "About", to: "/about" },
  { label: "FAQs", to: "/faq" },
  { label: "Contact", to: "/contact" },
];

export default function PublicHeader() {
  const { pathname } = useLocation();
  const [mobileMenu, setMobileMenu] = useState(false);

  return (
    <header className="story-header sticky top-0 z-50 border-b border-border/70 bg-white/95 backdrop-blur-md">
      <div className="mx-auto flex h-18 max-w-7xl items-center px-4 sm:px-6">
        <Link to="/" className="flex items-center gap-2.5" onClick={() => setMobileMenu(false)}>
          <img
            src={logo}
            alt=""
            className="h-10 w-10 rounded-xl object-contain"
          />
          <div className="text-left leading-tight">
            <p className="font-display text-lg text-primary">Fortune</p>
            <p className="text-[9px] font-bold uppercase tracking-[0.18em]">
              <span className="text-accent">Intern</span>{" "}
              <span className="text-foreground">Network</span>
            </p>
          </div>
        </Link>

        <nav className="ml-auto hidden items-center gap-7 md:flex" aria-label="Primary navigation">
          {links.map((item) => {
            const active = pathname === item.to;
            return (
              <Link
                key={item.to}
                to={item.to}
                aria-current={active ? "page" : undefined}
                className={`inline-block text-sm font-medium underline decoration-2 underline-offset-[10px] transition-colors hover:text-primary hover:decoration-accent ${
                  active ? "text-primary decoration-accent" : "text-muted-foreground decoration-transparent"
                }`}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="ml-7 hidden items-center md:flex">
          <Link
            to="/login"
            className="rounded-xl bg-accent px-5 py-2.5 text-sm font-semibold text-accent-foreground transition-colors hover:bg-amber-300"
          >
            Sign In
          </Link>
        </div>

        <button
          type="button"
          onClick={() => setMobileMenu((open) => !open)}
          className="ml-auto flex h-10 w-10 items-center justify-center rounded-xl border border-border md:hidden"
          aria-label="Toggle navigation"
          aria-expanded={mobileMenu}
        >
          <Icon name={mobileMenu ? "close" : "menu"} className="h-5 w-5" />
        </button>
        <ThemeToggle className="ml-2 sm:ml-4" />
      </div>

      {mobileMenu && (
        <div className="border-t border-border bg-white px-4 py-4 md:hidden">
          <nav className="space-y-1" aria-label="Mobile navigation">
            {links.map((item) => {
              const active = pathname === item.to;
              return (
                <Link
                  key={item.to}
                  to={item.to}
                  aria-current={active ? "page" : undefined}
                  onClick={() => setMobileMenu(false)}
                  className={`block w-full rounded-xl px-3 py-3 text-left text-sm font-medium hover:bg-secondary ${
                    active ? "bg-secondary text-primary" : "text-foreground"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
          <div className="mt-4 border-t border-border pt-4">
            <Link
              to="/login"
              onClick={() => setMobileMenu(false)}
              className="block w-full rounded-xl bg-accent py-3 text-center text-sm font-semibold text-accent-foreground transition-colors hover:bg-amber-300"
            >
              Sign In
            </Link>
          </div>
        </div>
      )}
    </header>
  );
}
