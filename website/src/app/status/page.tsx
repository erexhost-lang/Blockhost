import Link from 'next/link';

export default function StatusPage() {
  return (
    <main className="min-h-screen bg-[#060606] text-[#F3F3EF] font-mono">
      <header className="border-b border-hairline px-5 sm:px-10 py-4">
        <Link href="/" className="hud-micro font-bold hover:text-vermilion">
          BLOCKHOST // STATUS
        </Link>
      </header>
      <section className="max-w-3xl mx-auto px-5 py-20 space-y-6">
        <p className="hud-micro text-vermilion">// SERVICE STATUS</p>
        <h1 className="font-display font-bold text-4xl sm:text-6xl">PUBLIC STATUS DATA IS NOT AVAILABLE</h1>
        <p className="text-sm leading-7 text-muted normal-case">
          BlockHost does not yet publish a live status feed or measured uptime history. We will publish
          service health and incident updates here when the monitoring feed is connected.
        </p>
        <p className="text-sm text-muted normal-case">
          For help with an active deployment, sign in to your account or contact BlockHost support.
        </p>
        <div className="flex gap-4 pt-3 hud-micro">
          <Link href="/login" className="border border-hairline px-4 py-2 hover:border-vermilion">[ LOG IN ]</Link>
          <Link href="/" className="border border-hairline px-4 py-2 hover:border-vermilion">[ HOME ]</Link>
        </div>
      </section>
    </main>
  );
}
