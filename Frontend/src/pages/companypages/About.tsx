const WhatWeDo = [
  {title: "Internship placement", info: "We match students to roles aligned with their course of study across our partner network in banking, telecoms, energy, health, insurance, construction and consumer goods."},
  {title: "Official documentation", info: "We issue verified internship letters, supervisor assessment forms and certificates of completion, each carrying a unique reference for authentication."},
  {title: "FIN Academy", info: "Skills tracks in software engineering, data analytics, marketing strategy and leadership development."},
  {title: "Student support", info: "The Super AI assistant, application tracking and responsive customer service."}
]

export default function About() {
  return (
    <div className="company-shell landing-fonts min-h-screen bg-surface">
      <main className="company-page py-10 sm:py-14">
        <div className="mx-auto max-w-4xl space-y-6 text-foreground/90">
          <div className="company-card company-hero-card p-6 sm:p-8">
            <p className="company-eyebrow">About FIN</p>
            <h1 className="company-title font-extrabold">
              About Fortune Intern Network
            </h1>
            <div className="mt-4 h-[3px] w-16 rounded-full bg-accent" />
            <p className="mt-5 text-base leading-relaxed text-muted-foreground sm:text-lg">
              <span className="font-bold text-foreground">Fortune Intern Network (FIN)</span> is a Ghanaian student development organisation bridging tertiary education and the world of work. We connect students with opportunities that matter.
            </p>
          </div>

          <section className="company-card p-6 sm:p-8">
            <h2 className="text-xl font-extrabold text-primary sm:text-2xl mb-4">What we do</h2>
            <ul className="list-disc pl-6 space-y-4 text-base leading-relaxed text-muted-foreground sm:text-lg">
              {WhatWeDo.map((item, index) => (
                <li key={index}>
                  <span className="font-bold text-foreground">{item.title}.</span> {item.info}
                </li>
              ))}
            </ul>
          </section>

          <section className="company-card p-6 sm:p-8">
            <h2 className="text-xl font-extrabold text-primary sm:text-2xl mb-4">Where we work</h2>
            <p className="text-base leading-relaxed text-muted-foreground sm:text-lg">
              We operate from Accra and Kumasi, including the FIN chapter at Kwame Nkrumah University of Science and Technology, and serve students of recognised tertiary institutions across Ghana.
            </p>
          </section>

          <section className="company-card p-6 sm:p-8">
            <h2 className="text-xl font-extrabold text-primary sm:text-2xl mb-4">Our commitments</h2>
            <ul className="list-disc pl-6 space-y-4 text-base leading-relaxed text-muted-foreground sm:text-lg">
              <li>Transparent pricing, with any processing fees clearly shown.</li>
              <li>Privacy by design under the Data Protection Act, 2012 (Act 843). We collect only what each service needs.</li>
            </ul>
          </section>

          <p className="text-sm text-muted-foreground px-1">Last Updated: September 2026</p>
        </div>
      </main>
    </div>
  );
}
