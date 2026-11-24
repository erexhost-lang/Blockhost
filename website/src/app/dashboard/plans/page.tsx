'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { ArrowLeft, Check, RefreshCw } from 'lucide-react';
import { PlatformPlanInfo, SubscriptionResponse, apiCancelPlatformSubscription, apiGetPlatformPlans, apiGetSubscription, apiStartPlatformCheckout, getToken } from '@/lib/api';

export default function PlansPage() {
  const router = useRouter();
  const [plans, setPlans] = useState<PlatformPlanInfo[]>([]);
  const [account, setAccount] = useState<SubscriptionResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  async function refresh() {
    setLoading(true); setError('');
    try { const [p, s] = await Promise.all([apiGetPlatformPlans(), apiGetSubscription()]); setPlans(p); setAccount(s); }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not load plan information.'); }
    finally { setLoading(false); }
  }
  useEffect(() => { if (!getToken()) { router.push('/login'); return; } void refresh(); }, [router]);

  async function checkout(plan: PlatformPlanInfo) {
    setBusy(plan.id); setError('');
    try { const result = await apiStartPlatformCheckout(plan.id); window.location.assign(result.checkout_url); }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not start Paddle checkout.'); setBusy(''); }
  }

  async function cancel() {
    if (!confirm('Schedule cancellation at the end of the current paid period? Access remains until then.')) return;
    setBusy('cancel'); setError('');
    try { const result = await apiCancelPlatformSubscription(); setNotice(`Cancellation scheduled${result.effective_at ? ` for ${new Date(result.effective_at).toLocaleDateString()}` : ''}.`); await refresh(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not schedule cancellation.'); }
    finally { setBusy(''); }
  }

  return <main className="min-h-screen bg-[#060606] text-[#F3F3EF] font-mono">
    <header className="border-b border-hairline px-5 sm:px-10 py-4 flex flex-wrap items-center justify-between gap-4"><Link href="/dashboard" className="inline-flex items-center gap-2 hud-micro hover:text-vermilion"><ArrowLeft size={15}/> OVERVIEW</Link><nav className="flex gap-4 hud-micro text-muted"><Link href="/dashboard/apps">APPS</Link><Link href="/dashboard/databases">DATABASES</Link><Link href="/dashboard/vps">VPS</Link><Link className="text-foreground" href="/dashboard/plans">PLANS & BILLING</Link></nav></header>
    <section className="max-w-6xl mx-auto px-5 py-9 sm:py-12"><div className="flex justify-between items-end gap-4 border-b border-hairline pb-6"><div><p className="hud-micro text-vermilion">// PRODUCTS & BILLING</p><h1 className="font-display text-3xl font-bold mt-2">Plans and services</h1><p className="text-sm text-muted normal-case mt-2">Separate availability and terms for each BlockHost product.</p></div><button onClick={() => void refresh()} title="Refresh plan details" className="border border-hairline p-2"><RefreshCw size={16}/></button></div>
      {error && <p role="alert" className="mt-5 border-l-2 border-red-500 pl-3 text-sm text-red-300">{error}</p>}{notice && <p role="status" className="mt-5 border-l-2 border-emerald-500 pl-3 text-sm text-emerald-300">{notice}</p>}
      <section className="py-8 border-b border-hairline"><div className="flex flex-wrap items-center justify-between gap-4"><div><p className="hud-micro text-vermilion">APP PLATFORM</p><h2 className="font-display text-2xl font-bold mt-2">{account?.plan.name || 'Loading plan...'}</h2><p className="mt-1 text-sm text-muted normal-case">{account?.plan.tagline}</p></div><div className="text-right"><p className="font-display text-2xl font-bold">{account?.plan.price_monthly ? `${account.plan.currency} ${account.plan.price_monthly}/mo` : 'Free'}</p><p className="hud-micro text-muted mt-1">CURRENT PLAN</p></div></div>
        {account && <div className="grid gap-4 sm:grid-cols-3 mt-6 border-t border-hairline pt-5 text-sm"><div><span className="text-muted">Apps</span><p className="mt-1">{account.entitlements.max_apps === -1 ? 'Unlimited' : account.entitlements.max_apps}</p></div><div><span className="text-muted">Databases</span><p className="mt-1">{account.entitlements.max_databases === -1 ? 'Unlimited' : account.entitlements.max_databases}</p></div><div><span className="text-muted">Subscription</span><p className="mt-1">{account.subscription?.status || 'No paid subscription'}</p></div></div>}
        {account?.subscription && !account.subscription.cancel_at_period_end && <button disabled={busy === 'cancel'} onClick={() => void cancel()} className="mt-5 border border-hairline px-3 py-2 text-xs text-muted hover:border-red-400 hover:text-red-300 disabled:opacity-50">{busy === 'cancel' ? 'SCHEDULING...' : 'CANCEL AT PERIOD END'}</button>}
      </section>

      <section className="py-8 border-b border-hairline"><div className="flex items-baseline justify-between gap-4"><div><p className="hud-micro text-vermilion">// PLAN CATALOG</p><h2 className="font-display text-2xl font-bold mt-2">App hosting plans</h2></div><span className="hud-micro text-muted">PADDLE CHECKOUT</span></div>
        {loading ? <p className="py-8 text-sm text-muted">Loading current plans...</p> : <div className="grid gap-6 md:grid-cols-2 mt-6">{plans.filter(p => !p.is_custom).map(plan => <article key={plan.id} className="border border-hairline p-5 sm:p-6"><div className="flex justify-between gap-4"><div><h3 className="font-display text-xl font-bold">{plan.name}</h3><p className="mt-1 text-xs text-muted normal-case">{plan.tagline}</p></div><p className="font-display text-xl font-bold whitespace-nowrap">{plan.price_monthly ? `${plan.currency} ${plan.price_monthly}/mo` : 'Free'}</p></div><ul className="mt-5 space-y-2 text-sm text-muted normal-case">{plan.features.map(feature => <li key={feature} className="flex gap-2"><Check size={14} className="mt-1 shrink-0 text-emerald-400"/><span>{feature}</span></li>)}</ul>{plan.tier !== 'hobby' && <button disabled={!!busy} onClick={() => void checkout(plan)} className="mt-6 btn-brutalist-vermilion px-4 py-2.5 text-xs font-bold disabled:opacity-50">{busy === plan.id ? 'OPENING PADDLE...' : account?.plan.id === plan.id ? 'CURRENT PLAN' : 'UPGRADE WITH PADDLE'}</button>}</article>)}</div>}
      </section>

      <section className="grid gap-8 py-8 md:grid-cols-2"><div><p className="hud-micro text-vermilion">// DOMAINS</p><h2 className="font-display text-xl font-bold mt-2">Domain services</h2><p className="mt-3 text-sm text-muted normal-case leading-6">Search availability is available. Domain purchase, renewal pricing, and registrar order management are not active yet.</p><Link href="/dashboard/domains" className="inline-flex mt-4 btn-brutalist px-4 py-2 text-xs">DOMAIN SEARCH</Link></div><div><p className="hud-micro text-vermilion">// VIRTUAL PRIVATE SERVERS</p><h2 className="font-display text-xl font-bold mt-2">VPS services</h2><p className="mt-3 text-sm text-muted normal-case leading-6">VPS plans and customer ordering are not available yet. No VPS charge or provisioning can be started here.</p><Link href="/dashboard/vps" className="inline-flex mt-4 btn-brutalist px-4 py-2 text-xs">VPS AVAILABILITY</Link></div></section>
      <p className="border-t border-hairline pt-5 text-xs text-muted normal-case">Paddle subscription checkout and cancellation are connected. Invoice history, refunds, tax documents, payment-failure recovery controls, and billing support still need dedicated product workflows.</p>
    </section>
  </main>;
}
