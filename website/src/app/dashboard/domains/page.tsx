'use client';

import { FormEvent, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { ArrowLeft, Search } from 'lucide-react';
import { apiCheckDomainAvailability, DomainAvailability, getToken } from '@/lib/api';

export default function DomainMarketplacePage() {
  const router = useRouter();
  const [domain, setDomain] = useState('');
  const [results, setResults] = useState<DomainAvailability[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const exactDomainSearch = domain.trim().includes('.');

  async function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!getToken()) {
      router.push('/login');
      return;
    }
    setBusy(true);
    setError('');
    setResults([]);
    try {
      const response = await apiCheckDomainAvailability(domain.trim().toLowerCase());
      setResults(response.results);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Domain search failed. Try again.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="min-h-screen bg-[#060606] text-[#F3F3EF] font-mono">
      <header className="border-b border-hairline px-5 sm:px-10 py-4 flex items-center justify-between">
        <Link href="/dashboard" className="inline-flex items-center gap-2 hud-micro hover:text-vermilion">
          <ArrowLeft size={15} /> DASHBOARD
        </Link>
        <span className="hud-micro text-muted">BLOCKHOST DOMAINS</span>
      </header>
      <section className="max-w-4xl mx-auto px-5 py-12 sm:py-20">
        <p className="hud-micro text-vermilion">// DOMAIN REGISTRATION</p>
        <h1 className="font-display font-bold text-4xl mt-3">Find your domain</h1>
        <p className="text-sm text-muted normal-case leading-6 mt-3 max-w-2xl">
          {`Enter a full domain to check that exact address, or a name to compare 20 popular extensions.`} Registration and renewal checkout are not available yet.
        </p>

        <form onSubmit={search} className="mt-9 flex flex-col sm:flex-row gap-3">
          <label htmlFor="domain" className="sr-only">Domain name</label>
          <input
            id="domain"
            type="text"
            required
            maxLength={253}
            autoComplete="url"
            placeholder="blockhost or blockhost.com"
            value={domain}
            onChange={(event) => setDomain(event.target.value)}
            className="min-w-0 flex-1 border border-hairline bg-[#0A0A0A] px-4 py-3 text-sm outline-none focus:border-vermilion"
          />
          <button disabled={busy} className="btn-brutalist inline-flex items-center justify-center gap-2 px-5 py-3 text-xs font-bold disabled:opacity-50">
            <Search size={15} /> {busy ? 'SEARCHING' : 'SEARCH DOMAIN'}
          </button>
        </form>

        {error && <p role="alert" className="mt-5 border-l-2 border-red-500 pl-3 text-sm text-red-300">{error}</p>}
        {results.length > 0 && (
          <section aria-live="polite" className="mt-8 border-t border-hairline">
            <h2 className="py-4 font-display text-lg font-bold">Results for {domain.trim()}</h2>
            <ul className="divide-y divide-hairline">
            {results.map((result) => (
                <li key={result.domain} className="flex flex-wrap items-center justify-between gap-3 py-4">
                  <div>
                    <h3 className="font-display text-xl font-bold">{result.domain}</h3>
                    <p className="mt-1 text-xs text-muted normal-case">
                      {result.status === 'unknown'
                        ? 'The registrar could not verify this extension. Try again later.'
                        : result.premium
                          ? 'Premium domain; pricing may differ.'
                          : `Registrar status: ${result.status}`}
                    </p>
                  </div>
                  <span className={result.available ? 'hud-micro text-emerald-400' : result.status === 'unknown' ? 'hud-micro text-amber-300' : 'hud-micro text-muted'}>
                    {result.available ? 'AVAILABLE' : result.status === 'unknown' ? 'UNVERIFIED' : 'TAKEN'}
                  </span>
                  {result.available && (
                    <Link
                      href={`/dashboard/domains/checkout?domain=${encodeURIComponent(result.domain)}`}
                      className="btn-brutalist px-4 py-2 text-xs font-bold"
                    >
                      CONTINUE
                    </Link>
                  )}
                </li>
              ))}
            </ul>
            <p className="py-4 text-xs text-muted normal-case">Availability only. Domain registration, pricing, and renewal checkout are not enabled yet.</p>
          </section>
        )}
      </section>
    </main>
  );
}
