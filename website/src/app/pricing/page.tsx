'use client';

import React, { useState } from 'react';
import Link from 'next/link';

type Currency = 'USD' | 'INR';

export default function PricingPage() {
  const [currency, setCurrency] = useState<Currency>('USD');
  const [containersCount, setContainersCount] = useState(4);
  const [ramPerContainer, setRamPerContainer] = useState(2); // GB
  const [idleHours, setIdleHours] = useState(16); // hrs/day idle

  // Exchange rate & calculations
  const inrRate = 83.5;
  const traditionalCostUSD = Math.round(containersCount * ramPerContainer * 0.016 * 24 * 30.5);
  const blockhostActiveHours = Math.max(1, 24 - idleHours);
  const blockhostCostUSD = Math.max(
    5,
    Math.round(containersCount * ramPerContainer * 0.016 * blockhostActiveHours * 30.5 * 0.85)
  );

  const formatPrice = (usd: number) => {
    if (currency === 'INR') {
      return `₹${Math.round(usd * inrRate).toLocaleString()}`;
    }
    return `$${usd}`;
  };

  const PAAS_TIERS = [
    {
      name: 'SANDBOX',
      usd: 0,
      inr: 0,
      ram: '512 MB Shared',
      cpu: 'Shared Core',
      storage: '1 GB NVMe',
      bandwidth: '5 GB / mo',
      autoHealer: 'Standard Reset',
      domains: '1 Custom Domain',
      action: 'START FREE',
    },
    {
      name: 'BUILDER',
      usd: 5,
      inr: 399,
      ram: '2 GB Dedicated',
      cpu: '1 Dedicated vCPU',
      storage: '10 GB NVMe',
      bandwidth: '100 GB / mo',
      autoHealer: '14ms Hot-Patching',
      domains: 'Unlimited + TLS',
      action: 'DEPLOY BUILDER',
    },
    {
      name: 'PRO STUDIO',
      usd: 15,
      inr: 1199,
      ram: '4 GB Dedicated',
      cpu: '2 Dedicated vCPUs',
      storage: '30 GB NVMe',
      bandwidth: '500 GB / mo',
      autoHealer: 'Proactive OOM & Leak Guard',
      domains: 'Global Anycast CDN',
      action: 'DEPLOY PRO',
    },
  ];

  const VPS_TIERS = [
    {
      name: 'NANO 4GB',
      usd: 9,
      inr: 749,
      ram: '4 GB ECC DDR5',
      cpu: '2 Dedicated AMD EPYC',
      storage: '60 GB NVMe PCIe 5.0',
      network: '1 Static IPv4 + IPv6',
      stack: 'Python 3.12, Docker, Ollama',
      action: 'PROVISION NANO',
    },
    {
      name: 'PRO 8GB',
      usd: 18,
      inr: 1499,
      ram: '8 GB ECC DDR5',
      cpu: '4 Dedicated AMD EPYC',
      storage: '160 GB NVMe PCIe 5.0',
      network: '1 Static IPv4 + 10 Gbps Port',
      stack: 'CUDA 12.4, PyTorch, vLLM',
      action: 'PROVISION PRO',
    },
    {
      name: 'ULTRA 16GB',
      usd: 35,
      inr: 2999,
      ram: '16 GB ECC DDR5',
      cpu: '8 Dedicated AMD EPYC',
      storage: '320 GB NVMe PCIe 5.0',
      network: '2 Static IPv4 + 10 Gbps Port',
      stack: 'High-Throughput Model Serving',
      action: 'PROVISION ULTRA',
    },
  ];

  return (
    <div className="min-h-screen bg-[#060606] text-[#F3F3EF] font-mono selection:bg-[#E63900] selection:text-[#F3F3EF] flex flex-col justify-between">
      {/* Top Header Bar */}
      <header className="sticky top-0 z-40 border-b border-hairline bg-[#060606]/95 backdrop-blur-md px-5 sm:px-10 py-4 flex items-center justify-between">
        <Link href="/" className="hud-micro text-foreground font-bold flex items-center gap-2 hover:text-vermilion transition-colors">
          <span className="w-2 h-2 bg-vermilion inline-block" />
          <span>BLOCKHOST // PRICING SPECIFICATION</span>
        </Link>

        <div className="flex items-center gap-4">
          {/* Currency Toggle */}
          <div className="flex border border-hairline bg-black p-0.5">
            <button
              onClick={() => setCurrency('USD')}
              className={`px-3 py-1 font-mono text-xs font-bold transition-colors ${
                currency === 'USD' ? 'bg-foreground text-background' : 'text-muted hover:text-foreground'
              }`}
            >
              USD ($)
            </button>
            <button
              onClick={() => setCurrency('INR')}
              className={`px-3 py-1 font-mono text-xs font-bold transition-colors ${
                currency === 'INR' ? 'bg-foreground text-background' : 'text-muted hover:text-foreground'
              }`}
            >
              INR (₹)
            </button>
          </div>

          <Link href="/login" className="hud-micro text-foreground hover:text-vermilion transition-colors border border-hairline px-3 py-1.5">
            [ LOG IN ]
          </Link>
          <Link href="/register" className="hud-micro text-background bg-foreground hover:bg-vermilion hover:text-foreground transition-colors px-3 py-1.5 font-bold">
            [ SIGN UP FREE ]
          </Link>
        </div>
      </header>

      {/* Main Content Area */}
      <main className="max-w-7xl w-full mx-auto px-5 sm:px-10 py-16 space-y-16">
        {/* Title */}
        <div className="border-b border-hairline pb-8">
          <div className="hud-micro text-vermilion mb-1">// FINANCIAL SPECIFICATION &amp; REASONING</div>
          <h1 className="font-display font-bold text-4xl sm:text-6xl uppercase tracking-tight text-foreground">
            PRICING ARCHITECTURE
          </h1>
          <p className="hud-micro text-muted normal-case text-sm max-w-2xl mt-2 leading-relaxed">
            Zero lock-in tricks, no 200% renewal hikes, and no 10-second serverless execution timeouts.
            Transparent bare-metal PaaS and dedicated AI VPS nodes.
          </p>

          <div className="mt-4 p-3 border border-hairline bg-[#0E0E0E] hud-micro text-muted flex items-center gap-2">
            <span className="w-1.5 h-1.5 bg-vermilion inline-block" />
            <span className="text-foreground font-bold">PAYMENT GUARANTEE:</span>
            <span>Supports UPI, Cards &amp; NetBanking via Razorpay (India) + Global Stripe (Worldwide).</span>
          </div>
        </div>

        {/* Section 1: Serverless App Hosting (PaaS) */}
        <div className="space-y-6">
          <div className="flex items-center justify-between hud-micro">
            <span className="text-vermilion font-bold">[ TRACK 01 // INSTANT APP HOSTING (PAAS) ]</span>
            <span className="text-muted">SCALE-TO-ZERO ECONOMICS // GVISOR ENCLAVES</span>
          </div>

          <div className="border border-hairline overflow-x-auto">
            <table className="w-full text-left font-mono border-collapse min-w-[700px]">
              <thead>
                <tr className="border-b border-hairline bg-[#0E0E0E] hud-micro text-muted">
                  <th className="p-4 font-semibold">PLAN TIER</th>
                  <th className="p-4 font-semibold">RATE</th>
                  <th className="p-4 font-semibold">MEMORY &amp; CPU</th>
                  <th className="p-4 font-semibold">NVME CACHE</th>
                  <th className="p-4 font-semibold">AUTOHEALER</th>
                  <th className="p-4 font-semibold">INGRESS DOMAINS</th>
                  <th className="p-4 font-semibold text-right">ACTION</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {PAAS_TIERS.map((tier) => (
                  <tr key={tier.name} className="hover:bg-white/[0.02] transition-colors">
                    <td className="p-4 font-display font-bold text-lg text-foreground">
                      {tier.name}
                    </td>
                    <td className="p-4 font-display font-bold text-xl text-foreground">
                      {currency === 'USD' ? `$${tier.usd}` : `₹${tier.inr}`}
                      <span className="hud-micro text-muted text-[10px]">/MO</span>
                    </td>
                    <td className="p-4 text-xs text-foreground">{tier.ram} / {tier.cpu}</td>
                    <td className="p-4 text-xs text-muted">{tier.storage}</td>
                    <td className="p-4 text-xs text-foreground">{tier.autoHealer}</td>
                    <td className="p-4 text-xs text-muted">{tier.domains}</td>
                    <td className="p-4 text-right">
                      <Link href="/register" className="btn-brutalist px-3.5 py-1.5 text-[10px] font-bold inline-block">
                        [ {tier.action} ]
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Section 2: Dedicated Managed AI VPS */}
        <div className="space-y-6">
          <div className="flex items-center justify-between hud-micro">
            <span className="text-vermilion font-bold">[ TRACK 02 // DEDICATED MANAGED AI VPS ]</span>
            <span className="text-muted">AMD EPYC BARE-METAL // DIRECT ROOT SSH</span>
          </div>

          <div className="border border-hairline overflow-x-auto">
            <table className="w-full text-left font-mono border-collapse min-w-[700px]">
              <thead>
                <tr className="border-b border-hairline bg-[#0E0E0E] hud-micro text-muted">
                  <th className="p-4 font-semibold">NODE TIER</th>
                  <th className="p-4 font-semibold">RATE</th>
                  <th className="p-4 font-semibold">COMPUTE &amp; RAM</th>
                  <th className="p-4 font-semibold">PCIE 5.0 STORAGE</th>
                  <th className="p-4 font-semibold">STATIC NETWORK</th>
                  <th className="p-4 font-semibold">AI RUNTIMES</th>
                  <th className="p-4 font-semibold text-right">ACTION</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {VPS_TIERS.map((tier) => (
                  <tr key={tier.name} className="hover:bg-white/[0.02] transition-colors">
                    <td className="p-4 font-display font-bold text-lg text-foreground">
                      {tier.name}
                    </td>
                    <td className="p-4 font-display font-bold text-xl text-foreground">
                      {currency === 'USD' ? `$${tier.usd}` : `₹${tier.inr}`}
                      <span className="hud-micro text-muted text-[10px]">/MO</span>
                    </td>
                    <td className="p-4 text-xs text-foreground">{tier.ram} / {tier.cpu}</td>
                    <td className="p-4 text-xs text-muted">{tier.storage}</td>
                    <td className="p-4 text-xs text-foreground">{tier.network}</td>
                    <td className="p-4 text-xs text-muted">{tier.stack}</td>
                    <td className="p-4 text-right">
                      <Link href="/register" className="btn-brutalist px-3.5 py-1.5 text-[10px] font-bold inline-block">
                        [ {tier.action} ]
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Section 3: Interactive WakeProxy Savings Calculator */}
        <div className="border border-hairline bg-[#0A0A0A] p-6 sm:p-10 space-y-8">
          <div className="border-b border-hairline pb-4 flex items-center justify-between">
            <div>
              <div className="hud-micro text-vermilion">// WAKEPROXY REASONING CALCULATOR</div>
              <h2 className="font-display font-bold text-2xl uppercase text-foreground">
                Auto-Sleep vs 24/7 Traditional Billing
              </h2>
            </div>
            <span className="hud-micro text-muted">UP TO 70% CLOUD BILL REDUCTION</span>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
            {/* Sliders */}
            <div className="lg:col-span-7 space-y-6">
              <div>
                <div className="flex justify-between hud-micro mb-2">
                  <span className="text-foreground">ACTIVE WORKLOADS / CONTAINERS:</span>
                  <span className="text-vermilion font-bold">{containersCount} CONTAINERS</span>
                </div>
                <input
                  type="range"
                  min="1"
                  max="20"
                  value={containersCount}
                  onChange={(e) => setContainersCount(Number(e.target.value))}
                  className="w-full accent-vermilion bg-hairline h-1.5 cursor-pointer"
                />
              </div>

              <div>
                <div className="flex justify-between hud-micro mb-2">
                  <span className="text-foreground">ALLOCATED MEMORY PER CONTAINER:</span>
                  <span className="text-vermilion font-bold">{ramPerContainer} GB RAM</span>
                </div>
                <div className="grid grid-cols-4 gap-2">
                  {[1, 2, 4, 8].map((ram) => (
                    <button
                      key={ram}
                      onClick={() => setRamPerContainer(ram)}
                      className={`py-2 text-xs font-mono border ${
                        ramPerContainer === ram
                          ? 'border-vermilion bg-white/5 text-foreground font-bold'
                          : 'border-hairline text-muted hover:text-foreground'
                      }`}
                    >
                      {ram} GB
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <div className="flex justify-between hud-micro mb-2">
                  <span className="text-foreground">AVERAGE IDLE HOURS / DAY:</span>
                  <span className="text-vermilion font-bold">{idleHours} HRS / DAY IDLE</span>
                </div>
                <input
                  type="range"
                  min="4"
                  max="22"
                  value={idleHours}
                  onChange={(e) => setIdleHours(Number(e.target.value))}
                  className="w-full accent-vermilion bg-hairline h-1.5 cursor-pointer"
                />
              </div>
            </div>

            {/* Results Block */}
            <div className="lg:col-span-5 border border-hairline p-6 bg-black space-y-6">
              <div className="hud-micro text-muted">// FINANCIAL COMPARISON</div>

              <div className="space-y-4">
                <div className="flex justify-between items-baseline border-b border-hairline pb-2">
                  <span className="hud-micro text-muted">TRADITIONAL 24/7 HOST (AWS/RAILWAY):</span>
                  <span className="font-mono text-sm text-muted line-through">
                    {formatPrice(traditionalCostUSD)}/MO
                  </span>
                </div>

                <div className="flex justify-between items-baseline border-b border-hairline pb-2">
                  <span className="hud-micro text-foreground font-bold">BLOCKHOST (WAKEPROXY SLEEP):</span>
                  <span className="font-display font-bold text-2xl text-vermilion">
                    {formatPrice(blockhostCostUSD)}/MO
                  </span>
                </div>

                <div className="hud-micro text-foreground flex items-center justify-between pt-2">
                  <span>ANNUAL CAPITAL SAVED:</span>
                  <span className="font-bold text-foreground">
                    {formatPrice((traditionalCostUSD - blockhostCostUSD) * 12)} / YR
                  </span>
                </div>
              </div>

              <Link
                href="/register"
                className="w-full btn-brutalist-vermilion py-3 text-xs font-bold text-center block"
              >
                [ PROVISION CLUSTER WITH WAKEPROXY ]
              </Link>
            </div>
          </div>
        </div>

        {/* Section 4: AI Credit Consumption Rules (BYOK Policy) */}
        <div className="border border-hairline bg-[#0E0E0E] p-6 sm:p-8 space-y-4">
          <div className="hud-micro text-vermilion font-bold">// 1:1 CREDIT PARITY &amp; BYOK POLICY</div>
          <h3 className="font-display font-bold text-xl text-foreground uppercase">
            1 Credit = $1.00 USD (Zero Middleman Token Markup)
          </h3>
          <p className="hud-micro text-muted normal-case text-xs leading-relaxed max-w-3xl">
            Blockhost unifies compute and AI execution on a simple 1:1 ledger: <strong className="text-foreground">1 Credit = $1.00 USD</strong>.
            You can also supply your own Anthropic Claude 3.5 Sonnet, OpenAI GPT-4o, or OpenRouter API keys in the Studio and CLI.
            Our infrastructure acts as pure bare-metal execution, costing $0 additional for AI model routing.
          </p>
        </div>
      </main>

      {/* Footer */}
      <footer className="border-t border-hairline px-5 sm:px-10 py-8 hud-micro text-muted flex flex-col sm:flex-row items-center justify-between gap-4">
        <div>BLOCKHOST INC. // SPEC.PRICING // MONTH-TO-MONTH BARE-METAL</div>
        <Link href="/" className="hover:text-foreground transition-colors">
          [ ← RETURN TO OFFICE DIRECTORY ]
        </Link>
      </footer>
    </div>
  );
}
