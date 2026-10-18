'use client';

import React from 'react';
import { Check, X, Sparkles } from 'lucide-react';

const COMPARISON_ROWS = [
  {
    feature: 'Execution Timeout Limits',
    blockhost: 'Infinite (24/7 containers)',
    vercel: '10s – 60s hard timeout',
    render: 'No timeout, but high idle cost',
    aws: '15m (Lambda) or raw EC2 bill',
    highlight: true,
  },
  {
    feature: 'Auto-Sleep Idle Savings',
    blockhost: 'Yes (Save up to 70% bill)',
    vercel: 'N/A (Serverless edge only)',
    render: 'No (bills 720h / month)',
    aws: 'No (bills 24/7 unless manually stopped)',
    highlight: true,
  },
  {
    feature: 'Persistent WebSockets',
    blockhost: 'Native Caddy edge proxy',
    vercel: 'Severed / Unsupported',
    render: 'Supported (Paid plan)',
    aws: 'Requires ALB & Target Group setup',
  },
  {
    feature: 'Full Python & Celery Support',
    blockhost: 'Native (Docker + Redis queue)',
    vercel: 'Limited to stateless handlers',
    render: 'Supported',
    aws: 'Complex ECS / Fargate task defs',
  },
  {
    feature: 'AI Studio (Prompt to Cloud)',
    blockhost: 'Integrated Blockhost Studio',
    vercel: 'None',
    render: 'None',
    aws: 'None',
    highlight: true,
  },
  {
    feature: 'Managed Postgres & Redis',
    blockhost: '1-click instant provisioning',
    vercel: 'Third-party addon billing',
    render: '1-click (Expensive tier)',
    aws: 'RDS / ElastiCache setup maze',
  },
  {
    feature: 'Hardware gVisor Sandboxing',
    blockhost: 'Standard on all nodes',
    vercel: 'Shared firecracker microVM',
    render: 'Standard Docker host',
    aws: 'Nitro / Firecracker',
  },
];

export default function ComparisonMatrix() {
  return (
    <section className="relative py-24 sm:py-32 dot-rule overflow-hidden">
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <div className="mx-auto max-w-2xl text-center mb-16">
          <p className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.2em] text-emerald-400">
            <Sparkles className="h-3.5 w-3.5" />
            Clear Comparison
          </p>
          <h2 className="mt-3 text-3xl sm:text-5xl font-bold tracking-tight text-zinc-50">
            Why developers choose Blockhost.
          </h2>
          <p className="mt-4 text-base text-zinc-400">
            How we compare against frontend platforms and traditional legacy hyperscalers.
          </p>
        </div>

        {/* Matrix Table */}
        <div className="overflow-x-auto rounded-3xl border border-white/10 bg-zinc-950/80 backdrop-blur-2xl shadow-2xl">
          <table className="w-full text-left font-mono text-xs sm:text-sm">
            <thead>
              <tr className="border-b border-white/10 bg-white/[0.02]">
                <th className="p-4 sm:p-5 text-zinc-400 font-medium">Capability</th>
                <th className="p-4 sm:p-5 text-emerald-300 font-bold bg-emerald-950/20 border-x border-emerald-500/20">
                  <div className="flex items-center gap-1.5">
                    <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
                    Blockhost Cloud
                  </div>
                </th>
                <th className="p-4 sm:p-5 text-zinc-400 font-medium">Vercel</th>
                <th className="p-4 sm:p-5 text-zinc-400 font-medium">Render</th>
                <th className="p-4 sm:p-5 text-zinc-400 font-medium">AWS ECS</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {COMPARISON_ROWS.map((row) => (
                <tr
                  key={row.feature}
                  className={`transition-colors hover:bg-white/[0.02] ${
                    row.highlight ? 'bg-white/[0.01]' : ''
                  }`}
                >
                  <td className="p-4 sm:p-5 font-sans font-semibold text-zinc-200">
                    {row.feature}
                  </td>
                  <td className="p-4 sm:p-5 font-bold text-emerald-300 bg-emerald-950/15 border-x border-emerald-500/20">
                    <div className="flex items-center gap-2">
                      <Check className="h-4 w-4 text-emerald-400 shrink-0" />
                      <span>{row.blockhost}</span>
                    </div>
                  </td>
                  <td className="p-4 sm:p-5 text-zinc-400">{row.vercel}</td>
                  <td className="p-4 sm:p-5 text-zinc-400">{row.render}</td>
                  <td className="p-4 sm:p-5 text-zinc-400">{row.aws}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
