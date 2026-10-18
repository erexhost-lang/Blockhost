'use client';

import React, { useState } from 'react';
import Link from 'next/link';
import { Check, ArrowRight, Sparkles, Coins, Zap } from 'lucide-react';
import { sounds } from '@/lib/audio';

const TIERS = [
  {
    name: 'Hobby',
    priceMonthly: 5,
    priceAnnual: 4,
    period: '/month',
    tagline: 'Ideal for side projects, Discord bots, and personal portfolio sites.',
    features: [
      '512 MB High-Speed RAM',
      '1 GB NVMe persistent storage',
      'Auto-sleep enabled (0W idle)',
      '1 custom domain with auto-TLS',
      'Sub-40ms instant wakeup',
      'Community Discord support',
    ],
    cta: 'Start Deploying',
    featured: false,
  },
  {
    name: 'Pro',
    priceMonthly: 20,
    priceAnnual: 16,
    period: '/month',
    tagline: 'Designed for production SaaS applications and AI microservices.',
    features: [
      '4 GB Dedicated RAM',
      '10 GB NVMe persistent storage',
      'Unlimited custom domains & auto-TLS',
      '20 monthly compute credits ($20 USD value)',
      'Persistent WebSockets & Celery',
      'Priority builds & global edge routing',
      'Automated daily database backups',
    ],
    cta: 'Go Pro',
    featured: true,
  },
  {
    name: 'Enterprise',
    priceMonthly: 149,
    priceAnnual: 119,
    period: '/month',
    tagline: 'For engineering teams requiring dedicated nodes and SOC2 compliance.',
    features: [
      'Dedicated gVisor hypervisor nodes',
      '32 GB+ Scalable RAM',
      'Custom SLA guarantees (99.99%)',
      'Centralized team credit billing',
      'VPC peering & private egress IP',
      'Dedicated Slack support channel',
    ],
    cta: 'Contact Architecture Team',
    featured: false,
  },
];

export default function PricingSection() {
  const [annual, setAnnual] = useState(false);

  const toggleBilling = () => {
    setAnnual(!annual);
    sounds.playClick(650, 0.03);
  };

  return (
    <section id="pricing" className="relative py-24 sm:py-32 dot-rule overflow-hidden">
      {/* Background ambient lighting */}
      <div className="pointer-events-none absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 h-[600px] w-[800px] rounded-full bg-emerald-500/[0.03] blur-[160px]" />

      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <div className="mx-auto max-w-2xl text-center mb-12">
          <p className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.2em] text-emerald-400">
            <Coins className="h-3.5 w-3.5" />
            Transparent Cloud Economics
          </p>
          <h2 className="mt-3 text-3xl sm:text-5xl font-bold tracking-tight text-zinc-50">
            Pricing that scales with you.
          </h2>
          <p className="mt-4 text-base text-zinc-400">
            No surprise bandwidth bills. No hidden egress charges. Flat, predictable pricing.
          </p>

          {/* Billing Interval Switcher */}
          <div className="mt-8 inline-flex items-center gap-3 rounded-full border border-white/10 bg-black/60 p-1.5 backdrop-blur-xl">
            <button
              onClick={() => {
                setAnnual(false);
                sounds.playClick();
              }}
              className={`rounded-full px-4 py-1.5 text-xs font-mono font-medium transition-all ${
                !annual ? 'bg-white text-black shadow-md' : 'text-zinc-400 hover:text-white'
              }`}
            >
              Monthly
            </button>
            <button
              onClick={() => {
                setAnnual(true);
                sounds.playClick();
              }}
              className={`flex items-center gap-1.5 rounded-full px-4 py-1.5 text-xs font-mono font-medium transition-all ${
                annual
                  ? 'bg-emerald-400 text-black shadow-[0_0_15px_rgba(52,211,153,0.5)] font-bold'
                  : 'text-zinc-400 hover:text-white'
              }`}
            >
              <span>Annual</span>
              <span className="rounded-full bg-emerald-950/60 border border-emerald-500/40 px-1.5 py-0.2 text-[10px] text-emerald-300">
                Save 20%
              </span>
            </button>
          </div>
        </div>

        {/* Pricing Cards Grid */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3 max-w-5xl mx-auto">
          {TIERS.map((tier) => {
            const price = annual ? tier.priceAnnual : tier.priceMonthly;

            return (
              <div
                key={tier.name}
                className={`relative flex flex-col rounded-3xl border p-7 sm:p-8 backdrop-blur-2xl transition-all duration-300 ${
                  tier.featured
                    ? 'border-emerald-500/50 bg-gradient-to-b from-emerald-950/20 via-zinc-950/80 to-zinc-950/90 shadow-[0_0_50px_-10px_rgba(16,185,129,0.25)]'
                    : 'border-white/10 bg-zinc-950/70 hover:border-white/20'
                }`}
              >
                {tier.featured && (
                  <span className="absolute -top-3.5 left-8 rounded-full bg-emerald-400 px-3.5 py-1 text-xs font-bold font-mono text-black shadow-[0_0_15px_rgba(52,211,153,0.6)]">
                    Most Popular
                  </span>
                )}

                <div className="flex items-center justify-between">
                  <h3 className="text-lg font-bold text-white">{tier.name}</h3>
                  {tier.featured && <Zap className="h-4 w-4 text-emerald-400" />}
                </div>

                <div className="mt-4 flex items-baseline gap-1">
                  <span className="text-4xl sm:text-5xl font-extrabold font-mono tracking-tight text-white">
                    ${price}
                  </span>
                  <span className="text-xs font-mono text-zinc-500">{tier.period}</span>
                </div>

                <p className="mt-3 text-xs leading-relaxed text-zinc-400">{tier.tagline}</p>

                <Link
                  href="/register"
                  onClick={() => sounds.playClick()}
                  className={`mt-6 inline-flex items-center justify-center gap-2 rounded-xl px-5 py-3 text-xs sm:text-sm font-semibold transition-all ${
                    tier.featured
                      ? 'bg-emerald-400 text-black hover:bg-emerald-300 shadow-[0_0_25px_rgba(52,211,153,0.4)]'
                      : 'border border-white/10 bg-white/5 text-white hover:bg-white/10'
                  }`}
                >
                  <span>{tier.cta}</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>

                <div className="mt-8 pt-6 border-t border-white/5 space-y-3 flex-1">
                  <div className="text-[11px] font-mono uppercase tracking-wider text-zinc-500">
                    What&apos;s Included
                  </div>
                  <ul className="space-y-2.5">
                    {tier.features.map((f) => (
                      <li key={f} className="flex items-start gap-2.5 text-xs text-zinc-300">
                        <Check className="h-4 w-4 text-emerald-400 shrink-0 mt-0.5" />
                        <span className="leading-relaxed">{f}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            );
          })}
        </div>

        {/* Credit Note Footer */}
        <div className="mt-14 text-center">
          <p className="inline-flex items-center gap-2 text-xs sm:text-sm font-mono text-zinc-500">
            <Coins className="h-4 w-4 text-emerald-400" />
            Credits are unified at a 1:1 rate (1 credit = $1.00 USD) across Blockhost Cloud, Studio AI, and the CLI — one wallet, every service.
          </p>
        </div>
      </div>
    </section>
  );
}
