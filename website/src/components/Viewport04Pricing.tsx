'use client';

import React, { useState } from 'react';
import Link from 'next/link';

type PricingTrack = 'paas' | 'vps';
type Currency = 'USD' | 'INR';

interface PricingPlan {
  tier: string;
  priceUSD: string;
  priceINR: string;
  period: string;
  cpuRam: string;
  storage: string;
  healer: string;
  ingress: string;
  tag: string;
  action: string;
}

const PAAS_PLANS: PricingPlan[] = [
  {
    tier: 'SANDBOX',
    priceUSD: '$0',
    priceINR: '₹0',
    period: '/MO',
    cpuRam: 'Shared vCPU // 512MB RAM',
    storage: '1GB NVMe Persistent Cache',
    healer: 'Standard Crash Recovery',
    ingress: '1 Custom Domain + Wildcard TLS',
    tag: 'EXPLORATION // VIBE CODE',
    action: 'START FREE',
  },
  {
    tier: 'BUILDER',
    priceUSD: '$5',
    priceINR: '₹399',
    period: '/MO',
    cpuRam: '1 Dedicated vCPU // 2GB RAM',
    storage: '10GB NVMe Persistent Volume',
    healer: '14ms Hot-Patch + Live Rollback',
    ingress: 'Unlimited Custom Domains + HTTP/3',
    tag: 'PRODUCTION SAAS APPS',
    action: 'DEPLOY BUILDER',
  },
  {
    tier: 'PRO STUDIO',
    priceUSD: '$15',
    priceINR: '₹1,199',
    period: '/MO',
    cpuRam: '2 Dedicated vCPUs // 4GB RAM',
    storage: '30GB NVMe Persistent Volume',
    healer: 'Proactive OOM & Leak Interceptor',
    ingress: 'Global Anycast Edge + Managed Postgres 16',
    tag: 'SCALE & HIGH CONCURRENCY',
    action: 'DEPLOY PRO STUDIO',
  },
];

const VPS_PLANS: PricingPlan[] = [
  {
    tier: 'NANO 4GB',
    priceUSD: '$9',
    priceINR: '₹749',
    period: '/MO',
    cpuRam: '2 Dedicated AMD EPYC Cores // 4GB ECC DDR5',
    storage: '60GB NVMe PCIe 5.0 (7,200 MB/s)',
    healer: 'Hypervisor Health Daemon + Snapshot',
    ingress: '1 Dedicated Static IPv4 + IPv6',
    tag: 'AI AGENTS & DISCORD BOTS',
    action: 'PROVISION NANO',
  },
  {
    tier: 'PRO 8GB',
    priceUSD: '$18',
    priceINR: '₹1,499',
    period: '/MO',
    cpuRam: '4 Dedicated AMD EPYC Cores // 8GB ECC DDR5',
    storage: '160GB NVMe PCIe 5.0 (7,200 MB/s)',
    healer: 'Automated Snapshot Mirroring',
    ingress: '1 Dedicated Static IPv4 + 10 Gbps Port',
    tag: 'VLLM, PYTORCH & CELERY',
    action: 'PROVISION PRO',
  },
  {
    tier: 'ULTRA 16GB',
    priceUSD: '$35',
    priceINR: '₹2,999',
    period: '/MO',
    cpuRam: '8 Dedicated AMD EPYC Cores // 16GB ECC DDR5',
    storage: '320GB NVMe PCIe 5.0 (7,200 MB/s)',
    healer: 'Continuous Hardware Node Watcher',
    ingress: '2 Dedicated Static IPv4 + 10 Gbps Port',
    tag: 'DEDICATED MODEL INFERENCE',
    action: 'PROVISION ULTRA',
  },
];

export default function Viewport04Pricing() {
  const [track, setTrack] = useState<PricingTrack>('paas');
  const [currency, setCurrency] = useState<Currency>('USD');

  const currentPlans = track === 'paas' ? PAAS_PLANS : VPS_PLANS;

  return (
    <section id="pricing" className="relative min-h-screen py-24 px-5 sm:px-10 border-b-hairline z-20 bg-[#060606]/95 backdrop-blur-sm">
      {/* Header Bar */}
      <div className="w-full flex items-center justify-between border-b border-hairline pb-4 mb-14">
        <div className="hud-micro text-foreground font-semibold flex items-center gap-2">
          <span className="w-1.5 h-1.5 bg-vermilion inline-block" />
          <span>SECTION 05 // DUAL-TRACK ARCHITECTURAL PRICING MATRIX</span>
        </div>
        <div className="hud-micro text-muted">
          NO HIDDEN EGRESS // RAW COMPUTE ALLOCATION
        </div>
      </div>

      {/* Main Title & Track + Currency Switchers */}
      <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-6 mb-12">
        <div>
          <h2 className="font-display font-bold text-3xl sm:text-5xl text-foreground uppercase tracking-tight">
            PRICING MATRIX
          </h2>
          <p className="hud-micro text-muted normal-case font-mono mt-2 text-xs sm:text-sm max-w-xl">
            Choose between autonomous serverless application hosting with scale-to-zero economics,
            or dedicated bare-metal managed AI virtual private servers.
          </p>
        </div>

        {/* Controls: Track and Currency */}
        <div className="flex flex-wrap items-center gap-3">
          {/* Currency Switcher */}
          <div className="flex border border-hairline bg-black p-1">
            <button
              onClick={() => setCurrency('USD')}
              className={`px-3 py-1.5 font-mono text-xs font-bold transition-colors ${
                currency === 'USD'
                  ? 'bg-foreground text-background'
                  : 'text-muted hover:text-foreground'
              }`}
            >
              USD ($)
            </button>
            <button
              onClick={() => setCurrency('INR')}
              className={`px-3 py-1.5 font-mono text-xs font-bold transition-colors ${
                currency === 'INR'
                  ? 'bg-foreground text-background'
                  : 'text-muted hover:text-foreground'
              }`}
            >
              INR (₹)
            </button>
          </div>

          {/* Brutalist Track Toggle */}
          <div className="flex border border-hairline bg-black p-1">
            <button
              onClick={() => setTrack('paas')}
              className={`px-4 py-2 font-mono text-xs font-bold uppercase tracking-wider transition-all ${
                track === 'paas'
                  ? 'bg-foreground text-background'
                  : 'text-muted hover:text-foreground'
              }`}
            >
              [ 01 // APP PAAS ]
            </button>
            <button
              onClick={() => setTrack('vps')}
              className={`px-4 py-2 font-mono text-xs font-bold uppercase tracking-wider transition-all ${
                track === 'vps'
                  ? 'bg-foreground text-background'
                  : 'text-muted hover:text-foreground'
              }`}
            >
              [ 02 // MANAGED AI VPS ]
            </button>
          </div>
        </div>
      </div>

      {/* Brutalist Architectural Spec Table */}
      <div className="border border-hairline overflow-x-auto">
        <table className="w-full text-left font-mono border-collapse min-w-[720px]">
          <thead>
            <tr className="border-b border-hairline bg-[#0E0E0E] hud-micro text-muted">
              <th className="p-4 sm:p-5 font-semibold">TIER &amp; DESIGNATION</th>
              <th className="p-4 sm:p-5 font-semibold">CPU / MEMORY SPEC</th>
              <th className="p-4 sm:p-5 font-semibold">NVME STORAGE</th>
              <th className="p-4 sm:p-5 font-semibold">AUTOHEALER / NETWORK</th>
              <th className="p-4 sm:p-5 font-semibold text-right">RATE</th>
              <th className="p-4 sm:p-5 font-semibold text-right">ACTION</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-hairline">
            {currentPlans.map((plan) => {
              const displayPrice = currency === 'USD' ? plan.priceUSD : plan.priceINR;

              return (
                <tr
                  key={plan.tier}
                  className="hover:bg-white/[0.02] transition-colors group"
                >
                  {/* Tier */}
                  <td className="p-4 sm:p-5">
                    <div className="font-display font-bold text-foreground text-lg uppercase tracking-tight">
                      {plan.tier}
                    </div>
                    <div className="hud-micro text-vermilion text-[9px] mt-0.5">
                      {plan.tag}
                    </div>
                  </td>

                  {/* CPU / RAM */}
                  <td className="p-4 sm:p-5 text-xs text-foreground font-mono">
                    {plan.cpuRam}
                  </td>

                  {/* Storage */}
                  <td className="p-4 sm:p-5 text-xs text-muted font-mono">
                    {plan.storage}
                  </td>

                  {/* Healer / Ingress */}
                  <td className="p-4 sm:p-5 text-xs font-mono">
                    <div className="text-foreground">{plan.healer}</div>
                    <div className="text-muted text-[10px] mt-0.5">{plan.ingress}</div>
                  </td>

                  {/* Price */}
                  <td className="p-4 sm:p-5 text-right font-mono">
                    <span className="font-display font-bold text-2xl text-foreground">
                      {displayPrice}
                    </span>
                    <span className="hud-micro text-muted text-[10px]">
                      {plan.period}
                    </span>
                  </td>

                  {/* CTA Action */}
                  <td className="p-4 sm:p-5 text-right">
                    <Link
                      href="/register"
                      className="inline-block btn-brutalist px-4 py-2 text-[10px] font-bold"
                    >
                      [ {plan.action} ]
                    </Link>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* 1-Line Honesty Badge & Payment Gateway Assurance */}
      <div className="mt-8 pt-6 border-t border-hairline space-y-3">
        <div className="hud-micro text-foreground font-bold flex items-center gap-2">
          <span className="w-1.5 h-1.5 bg-vermilion inline-block" />
          <span>HONESTY GUARANTEE: Flat month-to-month billing. No 24-month lock-in tricks. Cancel or export in one click.</span>
        </div>
        <div className="hud-micro text-muted flex flex-wrap items-center justify-between gap-3 text-[10px]">
          <span>PAYMENT NETWORKS: Supports UPI, Cards &amp; NetBanking via Razorpay + Global Stripe</span>
          <Link href="/pricing" className="text-foreground hover:text-vermilion transition-colors font-bold">
            [ VIEW FULL HARDWARE COMPARISON CALCULATOR → ]
          </Link>
        </div>
      </div>
    </section>
  );
}
