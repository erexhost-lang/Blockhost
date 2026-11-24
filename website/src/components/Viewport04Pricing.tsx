import Link from 'next/link';

export default function Viewport04Pricing() {
  return (
    <section id="pricing" className="relative py-24 px-5 sm:px-10 border-b border-hairline bg-[#060606]">
      <div className="max-w-5xl mx-auto">
        <p className="hud-micro text-vermilion">// BLOCKHOST CLOUD PLANS</p>
        <h2 className="font-display font-bold text-4xl sm:text-6xl mt-3">START WITH APP HOSTING</h2>
        <p className="hud-micro text-muted normal-case leading-6 max-w-2xl mt-5">
          One account to manage your deployments. Resource allowances and usage charges are visible before
          you subscribe. VPS and managed AI are separate services with their own availability and terms.
        </p>
        <div className="grid md:grid-cols-2 gap-5 mt-10">
          <div className="border border-hairline bg-[#0A0A0A] p-6">
            <p className="hud-micro text-vermilion">HOBBY</p>
            <p className="font-display font-bold text-3xl mt-2">$0</p>
            <p className="hud-micro text-muted normal-case mt-3">3 apps, 1 managed database, 150 compute GB-hours, 50 GB bandwidth.</p>
          </div>
          <div className="border border-hairline bg-[#0A0A0A] p-6">
            <p className="hud-micro text-vermilion">PRO</p>
            <p className="font-display font-bold text-3xl mt-2">$20/month</p>
            <p className="hud-micro text-muted normal-case mt-3">Higher app limits, custom domains, $20 usage credit, and metered overages.</p>
          </div>
        </div>
        <Link href="/pricing" className="inline-block mt-8 btn-brutalist px-5 py-3 text-xs font-bold">
          REVIEW PLAN DETAILS
        </Link>
      </div>
    </section>
  );
}
