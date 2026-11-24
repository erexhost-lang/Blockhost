'use client';

import { Suspense } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { ArrowLeft, LockKeyhole } from 'lucide-react';

function DomainCheckoutContent() {
  const searchParams = useSearchParams();
  const domain = (searchParams.get('domain') || '').trim().toLowerCase();
  const validDomain = /^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$/i.test(domain);

  return (
    <main className="min-h-screen bg-[#060606] text-[#F3F3EF] font-mono">
      <header className="border-b border-hairline px-5 sm:px-10 py-4 flex items-center justify-between">
        <Link href="/dashboard/domains" className="inline-flex items-center gap-2 hud-micro hover:text-vermilion">
          <ArrowLeft size={15} /> DOMAIN SEARCH
        </Link>
        <span className="hud-micro text-muted">BLOCKHOST CHECKOUT</span>
      </header>

      <section className="max-w-4xl mx-auto px-5 py-10 sm:py-16">
        <p className="hud-micro text-vermilion">// DOMAIN REGISTRATION</p>
        <h1 className="font-display font-bold text-3xl sm:text-4xl mt-3">Review your domain</h1>
        {!validDomain ? (
          <div className="mt-8 border-t border-hairline py-6">
            <p className="text-sm text-muted normal-case">No valid domain was selected. Return to search and choose an available result.</p>
            <Link href="/dashboard/domains" className="btn-brutalist inline-flex mt-6 px-4 py-3 text-xs font-bold">SEARCH DOMAINS</Link>
          </div>
        ) : (
          <>
            <div className="mt-8 border-y border-hairline py-6 flex flex-wrap items-center justify-between gap-4">
              <div>
                <p className="hud-micro text-muted">SELECTED DOMAIN</p>
                <p className="font-display text-2xl sm:text-3xl font-bold mt-2 break-all">{domain}</p>
              </div>
              <span className="hud-micro text-emerald-400">AVAILABILITY CHECKED</span>
            </div>

            <div className="grid gap-8 py-8 md:grid-cols-[1fr_280px]">
              <section>
                <h2 className="font-display text-xl font-bold">Registration details</h2>
                <p className="mt-3 text-sm leading-6 text-muted normal-case">
                  Domain registration requires verified registrant contact details and a supported payment method. We will collect those only when the complete purchase flow is ready.
                </p>
                <div className="mt-6 border-l-2 border-amber-400 pl-4 py-1">
                  <p className="text-sm font-bold text-amber-300">Checkout is not active yet</p>
                  <p className="mt-2 text-xs leading-5 text-muted normal-case">
                    BlockHost has not configured customer pricing, payment authorization, or registrar order tracking. No charge or registration will be submitted from this page.
                  </p>
                </div>
              </section>

              <aside className="border-t border-hairline pt-5 md:border-l md:border-t-0 md:pl-6 md:pt-0">
                <h2 className="font-display text-lg font-bold">Order summary</h2>
                <dl className="mt-5 space-y-4 text-sm">
                  <div className="flex justify-between gap-3"><dt className="text-muted">Domain</dt><dd className="text-right break-all">{domain}</dd></div>
                  <div className="flex justify-between gap-3"><dt className="text-muted">Term</dt><dd>1 year</dd></div>
                  <div className="border-t border-hairline pt-4 flex justify-between gap-3 font-bold"><dt>Total</dt><dd>Not available</dd></div>
                </dl>
                <button type="button" disabled className="mt-6 w-full btn-brutalist inline-flex items-center justify-center gap-2 px-4 py-3 text-xs font-bold opacity-50 cursor-not-allowed">
                  <LockKeyhole size={14} /> CHECKOUT UNAVAILABLE
                </button>
                <p className="mt-3 text-[11px] leading-5 text-muted normal-case">Price and renewal terms must be shown before purchase can be enabled.</p>
              </aside>
            </div>
          </>
        )}
      </section>
    </main>
  );
}

export default function DomainCheckoutPage() {
  return <Suspense fallback={<main className="min-h-screen bg-[#060606]" />}><DomainCheckoutContent /></Suspense>;
}
