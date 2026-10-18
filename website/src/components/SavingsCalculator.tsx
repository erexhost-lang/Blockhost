'use client';

import React, { useState, useId } from 'react';
import Link from 'next/link';
import { Coins, Sparkles, TrendingDown, Leaf, ArrowRight } from 'lucide-react';
import { sounds } from '@/lib/audio';

export default function SavingsCalculator() {
  const [appsCount, setAppsCount] = useState(4);
  const [ramTier, setRamTier] = useState<number>(2); // GB
  const [idleHours, setIdleHours] = useState(16); // hrs/day idle

  const appsInputId = useId();
  const idleInputId = useId();

  // Price calculations
  // Traditional cloud charges ~ $12/GB-RAM per month 24/7
  const traditionalHourlyPerGb = 0.016; // ~$11.5/mo per GB
  const traditionalCost = Math.round(appsCount * ramTier * traditionalHourlyPerGb * 24 * 30.5);

  // Blockhost only charges for active hours (24 - idleHours)
  const activeHours = Math.max(1, 24 - idleHours);
  const blockhostCost = Math.max(
    5,
    Math.round(appsCount * ramTier * traditionalHourlyPerGb * activeHours * 30.5 * 0.85)
  );

  const monthlySavings = Math.max(0, traditionalCost - blockhostCost);
  const percentage = traditionalCost > 0 ? Math.round((monthlySavings / traditionalCost) * 100) : 0;
  const annualSavings = monthlySavings * 12;
  const co2SavedKg = Math.round((appsCount * idleHours * 30.5 * 0.045));

  return (
    <section id="calculator" className="relative py-24 sm:py-32 dot-rule overflow-hidden">
      {/* Background radial gradient */}
      <div className="pointer-events-none absolute right-1/4 top-1/2 -translate-y-1/2 h-[500px] w-[500px] rounded-full bg-emerald-500/[0.04] blur-[140px]" />

      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <div className="mx-auto max-w-2xl text-center mb-16">
          <p className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.2em] text-emerald-400">
            <Coins className="h-3.5 w-3.5" />
            Interactive Cloud Calculator
          </p>
          <h2 className="mt-3 text-3xl sm:text-5xl font-bold tracking-tight text-zinc-50">
            Calculate your auto-sleep savings.
          </h2>
          <p className="mt-4 text-base text-zinc-400">
            Traditional hosts bill you for 720 hours every month—even when no one is using your apps.
          </p>
        </div>

        {/* Calculator Grid */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center rounded-3xl border border-white/10 bg-zinc-950/80 p-6 sm:p-10 backdrop-blur-2xl shadow-2xl">
          {/* Controls Column */}
          <div className="lg:col-span-6 space-y-7">
            {/* Slider 1: App Count */}
            <div>
              <div className="flex justify-between items-center mb-2">
                <label htmlFor={appsInputId} className="text-sm font-medium text-zinc-200">
                  Number of Applications / Services
                </label>
                <span className="font-mono text-sm font-bold text-emerald-400 bg-emerald-950/40 px-2.5 py-0.5 rounded-lg border border-emerald-500/30">
                  {appsCount} {appsCount === 1 ? 'service' : 'services'}
                </span>
              </div>
              <input
                id={appsInputId}
                type="range"
                min="1"
                max="25"
                value={appsCount}
                onChange={(e) => {
                  setAppsCount(Number(e.target.value));
                  sounds.playClick(400 + Number(e.target.value) * 15, 0.015);
                }}
                className="w-full h-2 bg-zinc-800 rounded-lg appearance-none cursor-pointer accent-emerald-400"
              />
              <div className="flex justify-between text-[11px] font-mono text-zinc-600 mt-1">
                <span>1 app</span>
                <span>12 apps</span>
                <span>25 apps</span>
              </div>
            </div>

            {/* RAM Selector */}
            <div>
              <div className="flex justify-between items-center mb-2.5">
                <span className="text-sm font-medium text-zinc-200">Memory per Container</span>
                <span className="font-mono text-xs text-zinc-400">RAM allocation</span>
              </div>
              <div className="grid grid-cols-4 gap-2">
                {[
                  { label: '512 MB', value: 0.5 },
                  { label: '1 GB', value: 1 },
                  { label: '2 GB', value: 2 },
                  { label: '4 GB', value: 4 },
                ].map((tier) => (
                  <button
                    key={tier.label}
                    onClick={() => {
                      setRamTier(tier.value);
                      sounds.playClick(600, 0.02);
                    }}
                    className={`rounded-xl border py-2.5 font-mono text-xs font-semibold transition-all ${
                      ramTier === tier.value
                        ? 'border-emerald-500/50 bg-emerald-950/30 text-emerald-300 shadow-[0_0_15px_rgba(16,185,129,0.2)]'
                        : 'border-white/10 bg-white/[0.02] text-zinc-400 hover:border-white/20 hover:text-white'
                    }`}
                  >
                    {tier.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Slider 2: Idle Hours */}
            <div>
              <div className="flex justify-between items-center mb-2">
                <label htmlFor={idleInputId} className="text-sm font-medium text-zinc-200">
                  Daily Zero-Traffic / Idle Hours
                </label>
                <span className="font-mono text-sm font-bold text-amber-400 bg-amber-950/40 px-2.5 py-0.5 rounded-lg border border-amber-500/30">
                  {idleHours} hrs / day
                </span>
              </div>
              <input
                id={idleInputId}
                type="range"
                min="4"
                max="22"
                value={idleHours}
                onChange={(e) => {
                  setIdleHours(Number(e.target.value));
                  sounds.playClick(500 + Number(e.target.value) * 15, 0.015);
                }}
                className="w-full h-2 bg-zinc-800 rounded-lg appearance-none cursor-pointer accent-amber-400"
              />
              <div className="flex justify-between text-[11px] font-mono text-zinc-600 mt-1">
                <span>4 hrs (busy prod)</span>
                <span>16 hrs (typical SaaS/dev)</span>
                <span>22 hrs (internal tools)</span>
              </div>
            </div>
          </div>

          {/* Results Card Column */}
          <div className="lg:col-span-6 rounded-2xl border border-white/10 bg-black/50 p-6 sm:p-8 backdrop-blur-xl relative overflow-hidden">
            <div className="pointer-events-none absolute -right-12 -top-12 h-36 w-36 rounded-full bg-emerald-500/10 blur-2xl" />

            <div className="flex items-center justify-between">
              <span className="font-mono text-xs uppercase tracking-wider text-zinc-500">
                Monthly Cloud Bill Comparison
              </span>
              <span className="rounded-full bg-emerald-500/10 border border-emerald-500/30 px-3 py-0.5 font-mono text-xs font-bold text-emerald-400">
                Save ~{percentage}%
              </span>
            </div>

            {/* Animated Cost Comparison Bars */}
            <div className="mt-6 space-y-4">
              {/* Traditional Cloud */}
              <div>
                <div className="flex justify-between text-xs font-mono text-zinc-400 mb-1">
                  <span>Traditional Cloud (AWS / Render)</span>
                  <span className="line-through text-zinc-500 font-bold">${traditionalCost}/mo</span>
                </div>
                <div className="h-3 w-full bg-zinc-800/80 rounded-full overflow-hidden">
                  <div className="h-full bg-zinc-500 rounded-full w-full" />
                </div>
              </div>

              {/* Blockhost */}
              <div>
                <div className="flex justify-between text-xs font-mono text-zinc-200 mb-1">
                  <span className="flex items-center gap-1.5 font-bold text-emerald-300">
                    <Sparkles className="h-3 w-3 text-emerald-400" />
                    Blockhost with Auto-Sleep
                  </span>
                  <span className="font-bold text-emerald-400 text-sm">${blockhostCost}/mo</span>
                </div>
                <div className="h-3 w-full bg-zinc-800/80 rounded-full overflow-hidden">
                  <div
                    className="h-full bg-gradient-to-r from-emerald-500 to-teal-400 rounded-full transition-all duration-300 shadow-[0_0_12px_rgba(52,211,153,0.6)]"
                    style={{ width: `${Math.max(15, (blockhostCost / traditionalCost) * 100)}%` }}
                  />
                </div>
              </div>
            </div>

            {/* Net Savings Big Number */}
            <div className="mt-8 pt-6 border-t border-white/10 grid grid-cols-2 gap-4">
              <div>
                <div className="text-xs font-mono uppercase tracking-wider text-zinc-500">
                  Annual Savings
                </div>
                <div className="mt-1 text-2xl sm:text-3xl font-extrabold font-mono tracking-tight text-white flex items-center gap-1.5">
                  <TrendingDown className="h-5 w-5 text-emerald-400" />
                  ${annualSavings.toLocaleString()}
                </div>
              </div>

              <div>
                <div className="text-xs font-mono uppercase tracking-wider text-zinc-500">
                  Carbon Offset
                </div>
                <div className="mt-1 text-2xl sm:text-3xl font-extrabold font-mono tracking-tight text-emerald-300 flex items-center gap-1.5">
                  <Leaf className="h-5 w-5 text-emerald-400" />
                  {co2SavedKg} kg
                </div>
              </div>
            </div>

            {/* Quick Action */}
            <div className="mt-8">
              <Link
                href="/register"
                onClick={() => sounds.playClick()}
                className="w-full flex items-center justify-center gap-2 rounded-xl bg-white px-5 py-3 text-sm font-semibold text-black transition-all hover:bg-emerald-50 hover:shadow-[0_0_25px_rgba(52,211,153,0.4)]"
              >
                <span>Deploy with Auto-Sleep</span>
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
