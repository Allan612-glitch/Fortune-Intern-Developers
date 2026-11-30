import React, { useState } from "react";
import { Link } from "react-router-dom";
import Icon from "../../components/ui/Icon";
import { ApiError } from "../../services/api";
import { sendContactMessage } from "../../services/contact";

export default function ContactUs() {
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [feedback, setFeedback] = useState<{ type: "success" | "error"; message: string } | null>(null);

    async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (isSubmitting) return;

        const form = event.currentTarget;
        const formData = new FormData(form);
        setIsSubmitting(true);
        setFeedback(null);
        try {
            await sendContactMessage({
                name: String(formData.get("name") || ""),
                email: String(formData.get("email") || ""),
                message: String(formData.get("message") || ""),
                consent: formData.get("consent") === "on",
            });
            form.reset();
            setFeedback({ type: "success", message: "Your message has been sent. We’ll respond within one to two working days." });
        } catch (error) {
            setFeedback({
                type: "error",
                message: error instanceof ApiError && error.status === 503
                    ? "We couldn’t send your message right now. Please email fortuneintern.gh@gmail.com."
                    : "We couldn’t send your message. Please try again or email fortuneintern.gh@gmail.com.",
            });
        } finally {
            setIsSubmitting(false);
        }
    }

    return (
        <div className="company-shell landing-fonts min-h-screen bg-surface">
          <main className="company-page py-10 sm:py-14">
            <div className="mx-auto max-w-3xl space-y-6 text-foreground/90">
              <div className="company-card company-hero-card p-6 sm:p-8">
                <p className="company-eyebrow">Customer Service</p>
                <h1 className="company-title font-extrabold">
                  Contact Us
                </h1>
                <div className="mt-4 h-[3px] w-16 rounded-full bg-accent" />
                <p className="company-copy mt-4">
                  Reach out by email, phone, or send us a direct message below. Our team in Accra responds within one to two working days.
                </p>
              </div>

              <div className="company-card p-6 sm:p-8">
                  <ul className="space-y-4">
                      <li className="flex items-center gap-3">
                        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-blue-50 text-blue-600"><Icon name="email" className="h-5 w-5" /></span>
                        <a href="mailto:fortuneintern.gh@gmail.com" className="text-primary font-medium underline underline-offset-2">fortuneintern.gh@gmail.com</a>
                      </li>
                      <li className="flex items-center gap-3">
                        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-50 text-emerald-700"><Icon name="phone" className="h-5 w-5" /></span>
                        <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-muted-foreground">
                          <a href="tel:+233200313672" className="text-primary font-medium underline underline-offset-2">+233 20 031 3672</a>
                          <span>and</span>
                          <a href="tel:+233257038948" className="text-primary font-medium underline underline-offset-2">+233 25 703 8948</a>
                        </span>
                      </li>
                      <li className="flex items-center gap-3">
                        <a href="https://whatsapp.com/channel/0029Val97zy1yT2BGkOZi511" target="_blank" rel="noopener noreferrer" aria-label="Fortune Intern WhatsApp Channel" className="flex items-center gap-3 text-emerald-700 hover:opacity-80 transition-opacity">
                          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-50"><Icon name="whatsapp" className="h-5 w-5" /></span>
                          <span className="underline underline-offset-2 font-medium">Join our WhatsApp channel for updates</span>
                        </a>
                      </li>
                      <li className="flex items-center gap-3">
                        <a href="https://www.linkedin.com/company/fortune-intern-network/" target="_blank" rel="noopener noreferrer" aria-label="Fortune Intern on LinkedIn" className="flex items-center gap-3 text-blue-700 hover:opacity-80 transition-opacity">
                          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-blue-50"><Icon name="linkedin" className="h-5 w-5" /></span>
                          <span className="underline underline-offset-2 font-medium">Fortune Intern Network</span>
                        </a>
                      </li>
                      <li className="flex items-center gap-3">
                        <a href="https://x.com/fortune_intern1" target="_blank" rel="noopener noreferrer" aria-label="Fortune Intern on X" className="flex items-center gap-3 text-foreground hover:opacity-80 transition-opacity">
                          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-slate-100"><Icon name="x" className="h-5 w-5" /></span>
                          <span className="underline underline-offset-2 font-medium">@fortune_intern1</span>
                        </a>
                      </li>
                      <li className="flex items-center gap-3">
                        <a href="https://www.instagram.com/fortuneintern/" target="_blank" rel="noopener noreferrer" aria-label="Fortune Intern on Instagram" className="flex items-center gap-3 text-foreground hover:opacity-80 transition-opacity">
                          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-pink-50 text-[#C13584]"><Icon name="instagram" className="h-5 w-5" /></span>
                          <span className="underline underline-offset-2 font-medium">@fortuneintern</span>
                        </a>
                      </li>
                      <li className="flex items-center gap-3">
                        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-amber-50 text-amber-700"><Icon name="pin" className="h-5 w-5" /></span>
                        <span className="text-muted-foreground">Accra and Kumasi, Ghana</span>
                      </li>
                  </ul>
              </div>

              <section className="company-card p-6 sm:p-8">
                <h2 className="font-extrabold text-primary mb-6 text-2xl sm:text-3xl">Send us a message</h2>

                <form className="flex flex-col gap-5" onSubmit={handleSubmit}>
                    <div className="flex flex-col">
                        <label htmlFor="contact-name" className="mb-2 font-bold text-sm text-foreground">Your full name</label>
                        <input id="contact-name" name="name" type="text" required className="bg-card p-3 border border-border rounded-xl text-foreground outline-none transition-colors focus:border-ring focus:ring-2 focus:ring-ring/20"/>
                    </div>

                    <div className="flex flex-col">
                        <label htmlFor="contact-email" className="mb-2 font-bold text-sm text-foreground">Your email address</label>
                        <input id="contact-email" name="email" type="email" required className="bg-card p-3 border border-border rounded-xl text-foreground outline-none transition-colors focus:border-ring focus:ring-2 focus:ring-ring/20"/>
                    </div>

                    <div className="flex flex-col">
                        <label htmlFor="contact-message" className="mb-2 font-bold text-sm text-foreground">How can we help?</label>
                        <textarea id="contact-message" name="message" rows={6} required className="bg-card p-3 border border-border rounded-xl text-foreground outline-none transition-colors focus:border-ring focus:ring-2 focus:ring-ring/20 resize-y"></textarea>
                    </div>

                   <div className="flex items-start gap-3 mt-1">
                      <input id="contact-consent" name="consent" type="checkbox" required className="mt-1 w-4 h-4 shrink-0 cursor-pointer accent-[var(--primary)]" />
                     <p className="text-sm text-muted-foreground">
                       I consent to Fortune Intern Network processing the information provided in this form for the purpose of responding to my enquiry, in line with the <Link to="/privacy-policy" className="font-bold text-primary underline">Privacy Policy</Link>.
                     </p>
                   </div>

                    <div>
                         <button type="submit" disabled={isSubmitting} className="bg-primary text-primary-foreground font-bold py-3 px-6 rounded-xl mt-2 hover:bg-primary-hover transition-colors disabled:cursor-not-allowed disabled:opacity-60">
                             {isSubmitting ? "Sending..." : "Send message"}
                        </button>
                    </div>
                     <p className="text-muted-foreground text-sm">We respond within one to two working days.</p>
                     {feedback && (
                         <p role="status" aria-live="polite" className={`text-sm font-medium ${feedback.type === "success" ? "text-emerald-700" : "text-red-700"}`}>
                             {feedback.message}
                         </p>
                     )}
                </form>
              </section>
            </div>
          </main>
        </div>
    );
}