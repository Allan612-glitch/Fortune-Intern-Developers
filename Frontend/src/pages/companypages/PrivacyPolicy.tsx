export default function PrivacyPolicy() {
  return (
    <div className="company-shell landing-fonts min-h-screen bg-surface">
      <main className="company-page py-10 sm:py-14">
        <div className="mx-auto max-w-4xl space-y-6 text-foreground/90">
          <div className="company-card company-hero-card p-6 sm:p-8">
            <p className="company-eyebrow">Legal &amp; Privacy</p>
            <h1 className="company-title font-extrabold">
              Privacy Policy
            </h1>
            <div className="mt-4 h-[3px] w-16 rounded-full bg-accent" />
            <p className="mt-5 text-base leading-relaxed text-muted-foreground sm:text-lg">
              <span className="font-bold text-foreground">Fortune Intern Network (FIN)</span> respects your privacy. This policy explains what we collect, why we collect it, how we protect it and the rights you hold under the Data Protection Act, 2012 (Act 843) of Ghana.
            </p>
          </div>

          <section className="company-card p-6 sm:p-8 space-y-8 text-base leading-relaxed text-muted-foreground sm:text-lg">
            <div>
              <h2 className="text-xl font-extrabold text-primary sm:text-2xl mb-4">1. Information We Collect</h2>
              <ul className="list-disc pl-6 space-y-3">
                <li><span className="font-bold text-foreground">Account data:</span> name, email address, username and password.</li>
                <li><span className="font-bold text-foreground">Application data:</span> institution, index number, date of birth, course or programme, year of study, phone number, host company, company address and uploaded documents such as resumes, introduction letters and certificates.</li>
                <li><span className="font-bold text-foreground">Work and study registration data:</span> name, account email, date of birth, phone number, institution, chapter, preferred role, availability, weekly hours and consent timestamp.</li>
                <li><span className="font-bold text-foreground">Payment data:</span> when fees are paid, Paystack processes the payment. Card and mobile money credentials are entered on the Paystack checkout and never reach our servers. Our finance ledger stores the verified transaction reference, amount, payment date and account details. Paystack receives your email address, name and index number with the payment and keeps its own payment records.</li>
                <li><span className="font-bold text-foreground">Support data:</span> messages you send us and your recorded cookie consent choice.</li>
              </ul>
            </div>

            <div>
              <h2 className="text-xl font-extrabold text-primary sm:text-2xl mb-4">2. How We Use Your Data</h2>
              <ul className="list-disc pl-6 space-y-3">
                <li>Verify your identity and process applications.</li>
                <li>Issue and authenticate letters, assessment forms and certificates.</li>
                <li>Communicate status updates and respond to enquiries.</li>
                <li>Improve the platform and meet legal obligations.</li>
              </ul>
              <p className="mt-4">
                Our lawful bases are your consent, performance of a contract, compliance with legal obligations and our legitimate interest in security and fraud prevention.
              </p>
            </div>

            <div>
              <h2 className="text-xl font-extrabold text-primary sm:text-2xl mb-4">3. Data Sharing</h2>
              <p>
                We share your professional profile with the host organisations you apply to, payment details with Paystack when processing a payment, and data with our hosting provider for service delivery. We disclose data to regulators or courts only where legally required. We do not sell personal data.
              </p>
              <p className="mt-4">
                <span className="font-bold text-foreground">Letter verification:</span> our verification page is public so that employers and institutions can check a letter. Anyone who enters a valid letter reference there can see that the letter is genuine, the full name of the person it was issued to and the company that person applied for. We show no other details.
              </p>
            </div>

            <div>
              <h2 className="text-xl font-extrabold text-primary sm:text-2xl mb-4">4. Security</h2>
              <p>
                We use encrypted connections, strict access controls and we do not store card details. Session data may remain on your device so you stay signed in. Report suspected breaches to us immediately; we notify the Data Protection Commission where the law requires.
              </p>
            </div>

            <div>
              <h2 className="text-xl font-extrabold text-primary sm:text-2xl mb-4">5. Cookies and Similar Technologies</h2>
              <p>
                This section explains how Fortune Intern Network uses cookies and similar technologies, including browser local storage, on our portal.
              </p>
              <h3 className="text-lg font-bold text-foreground mt-6 mb-3 sm:text-xl">What we use and why</h3>
              <ul className="list-disc pl-6 space-y-4">
                <li>
                  <span className="font-bold text-foreground">Necessary, no consent required:</span> session and login storage, saved document fields and your consent record. The portal cannot function without these.
                </li>
                <li>
                  <span className="font-bold text-foreground">Sign-in cookie, no consent required:</span> when you sign in we set one cookie named <span className="font-mono text-base">fortune-intern-refresh-token</span>. It is HttpOnly, so page scripts cannot read it, and it is sent only to our sign-in endpoints to keep you signed in. If you choose &quot;Remember me&quot; it lasts 30 days. Otherwise it is removed when you close your browser. Signing out removes it.
                </li>
                <li>
                  <span className="font-bold text-foreground">Analytics and marketing:</span> none at present. If introduced, they load only after you accept and this policy is updated.
                </li>
              </ul>
              <h3 className="text-lg font-bold text-foreground mt-6 mb-3 sm:text-xl">Third-party services</h3>
              <ul className="list-disc pl-6 space-y-3">
                <li>Paystack sets checkout cookies on its own domain during payment.</li>
                <li>Google Fonts and content delivery networks receive your IP address when assets load but set no cookies.</li>
                <li>Social platforms are involved only when you click through to them.</li>
              </ul>
              <h3 className="text-lg font-bold text-foreground mt-6 mb-3 sm:text-xl">Your choices</h3>
              <p>
                The banner offers &quot;Accept all cookies&quot; or &quot;Reject all cookies&quot;. Rejecting keeps only the necessary storage active, which is the safe default. You may change your choice at any time using the &quot;Cookie settings&quot; link in the site footer. Blocking necessary storage signs you out and removes saved progress.
              </p>
            </div>

            <div>
              <h2 className="text-xl font-extrabold text-primary sm:text-2xl mb-4">6. Your Rights</h2>
              <p>
                You may request access to your data, correction of inaccuracies, deletion where lawful, restriction or objection to processing and withdrawal of consent at any time. You may also complain to the Data Protection Commission of Ghana. We ask that you contact us first so we can resolve matters quickly.
              </p>
            </div>

            <div>
              <h2 className="text-xl font-extrabold text-primary sm:text-2xl mb-4">7. Data Retention</h2>
              <p>
                Application records, including any resume attached to an application, are deleted three years after the internship cycle they belong to closes. Personal internship applications not linked to a listed program are deleted three years after submission. Both are deleted earlier if your account is deleted. Documents you upload to your profile are deleted when your account is deleted. Records showing that you accepted the Terms and Conditions and this Privacy Policy are kept while your account is open and for three years after it is closed. When you ask us to delete your account, your account and files are permanently deleted after a 30-day waiting period. We do not store card or mobile money details. Payment records are held by Paystack under its own retention rules.
              </p>
              <p className="mt-4">Work and study registrations are retained until your account is deleted.</p>
            </div>

            <div>
              <h2 className="text-xl font-extrabold text-primary sm:text-2xl mb-4">8. Children</h2>
              <p>
                Our services target tertiary students. Applicants must be at least 16, and applications from people under 16 are rejected. Applications from people under 18 are flagged for review by our team. We do not knowingly collect data from children under 16.
              </p>
            </div>

            <div>
              <h2 className="text-xl font-extrabold text-primary sm:text-2xl mb-4">9. International Transfers</h2>
              <p>
                Hosting and content delivery may process data outside Ghana under contractual safeguards. Payments are processed in Ghana by Paystack.
              </p>
            </div>

            <div>
              <h2 className="text-xl font-extrabold text-primary sm:text-2xl mb-4">10. Changes and Contact</h2>
              <p>
                Material changes are announced on the portal. Contact us at{" "}
                <a href="mailto:fortuneintern.gh@gmail.com" className="text-primary font-medium underline">fortuneintern.gh@gmail.com</a>,{" "}
                <a href="tel:+233200313672" className="text-primary font-medium underline">+233 20 031 3672</a> or{" "}
                <a href="tel:+233257038948" className="text-primary font-medium underline">+233 25 703 8948</a>, Accra and Kumasi, Ghana.
              </p>
            </div>
          </section>

          <p className="text-sm text-muted-foreground px-1">Last updated: November 2026</p>
        </div>
      </main>
    </div>
  );
}
