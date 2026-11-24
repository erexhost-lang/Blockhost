import Link from 'next/link';

const PLANS = [
  {
    name: 'Hobby',
    price: '$0',
    description: 'Try BlockHost Cloud with a small app.',
    items: [
      'Up to 3 apps and 1 managed database',
      'Up to 1 GB RAM and 5 GB storage per app',
      '150 compute GB-hours and 50 GB bandwidth per month',
      'Apps may sleep after 15 minutes idle',
    ],
  },
  {
    name: 'Pro',
    price: '$20/month',
    description: 'Higher app limits and custom domains.',
    items: [
      'Up to 25 apps and 10 managed databases',
      'Up to 4 GB RAM and 20 GB storage per app',
      'Custom domains with automated TLS',
      '2,000 compute GB-hours and 1,000 GB bandwidth per month',
      '$20 monthly usage credit; compute and bandwidth overages may apply',
    ],
  },
];

export default function PricingPage() {
  return (
    <main className="min-h-screen bg-[#060606] text-[#F3F3EF] font-mono">
      <header className="border-b border-hairline px-5 sm:px-10 py-4 flex justify-between">
        <Link href="/" className="hud-micro font-bold hover:text-vermilion">BLOCKHOST</Link>
        <Link href="/login" className="hud-micro hover:text-vermilion">[ LOG IN ]</Link>
      </header>
      <section className="max-w-6xl mx-auto px-5 py-16 sm:py-24">
        <p className="hud-micro text-vermilion">// PRODUCT CATALOG</p>
        <h1 className="font-display font-bold text-4xl sm:text-6xl mt-3">APP PLATFORM PLANS</h1>
        <p className="text-sm text-muted normal-case leading-7 max-w-3xl mt-5">
          BlockHost is operated as a hosted service. Start with app hosting in one account. VPS and Studio AI
          have separate availability and usage terms shown in their product flows.
        </p>
        <div className="grid md:grid-cols-2 gap-6 mt-12">
          {PLANS.map((plan) => (
            <article key={plan.name} className="border border-hairline bg-[#0A0A0A] p-6 sm:p-8">
              <div className="hud-micro text-vermilion">{plan.name.toUpperCase()}</div>
              <h2 className="font-display font-bold text-3xl mt-3">{plan.price}</h2>
              <p className="hud-micro text-muted normal-case mt-2">{plan.description}</p>
              <ul className="mt-7 space-y-3 hud-micro text-muted normal-case">
                {plan.items.map((item) => <li key={item}>• {item}</li>)}
              </ul>
              <Link href="/register" className="inline-block mt-8 btn-brutalist px-5 py-3 text-xs font-bold">
                CREATE AN ACCOUNT
              </Link>
            </article>
          ))}
        </div>
        <section className="mt-16 border-t border-hairline pt-10">
          <p className="hud-micro text-vermilion">// DOMAINS</p>
          <div className="mt-3 flex flex-col md:flex-row md:items-end justify-between gap-5">
            <div>
              <h2 className="font-display font-bold text-3xl">Register separately. Renew transparently.</h2>
              <p className="text-sm text-muted normal-case leading-6 max-w-2xl mt-3">
                Domain pricing will be shown per name, including renewal pricing, before purchase. Availability search is being prepared; registration checkout is not open yet.
              </p>
            </div>
            <Link href="/dashboard/domains" className="btn-brutalist px-5 py-3 text-xs font-bold whitespace-nowrap">
              SEARCH A DOMAIN
            </Link>
          </div>
        </section>
        <section className="mt-10 border-t border-hairline pt-10">
          <p className="hud-micro text-vermilion">// VIRTUAL PRIVATE SERVERS</p>
          <h2 className="font-display font-bold text-3xl mt-3">VPS plans are separate from app hosting.</h2>
          <p className="text-sm text-muted normal-case leading-6 max-w-2xl mt-3">
            VPS packages, regions, and pricing will be published once provisioning, renewal, and server-management workflows are ready. No VPS plan is currently available for purchase.
          </p>
        </section>
        <p className="hud-micro text-muted normal-case text-xs leading-6 mt-8 max-w-3xl">
          Wallet credits use integer cents: 100 credits equal USD $1.00. Usage limits and charges are shown in
          the account dashboard. Enterprise plans and a public uptime SLA are not currently offered.
        </p>
      </section>
    </main>
  );
}
