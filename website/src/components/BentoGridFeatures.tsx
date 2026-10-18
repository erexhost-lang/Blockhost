'use client';

import React, { useState } from 'react';
import {
  Cloud,
  Database,
  Globe,
  ShieldCheck,
  Bot,
  Coins,
  Copy,
  Check,
  ArrowUpRight,
  ExternalLink,
} from 'lucide-react';
import { sounds } from '@/lib/audio';

interface BentoItem {
  icon: typeof Cloud;
  title: string;
  tagline: string;
  body: string;
  colSpan?: string;
  renderInteractive?: () => React.ReactNode;
}

export default function BentoGridFeatures() {
  const [dbCopied, setDbCopied] = useState(false);
  const [activeEdgeNode, setActiveEdgeNode] = useState('sfo1');

  const copyDb = () => {
    navigator.clipboard.writeText('postgres://bh_user:enc_token@db-cluster.blockhost.io:5432/production');
    setDbCopied(true);
    sounds.playChime();
    setTimeout(() => setDbCopied(false), 2000);
  };

  const EDGE_NODES = [
    { id: 'sfo1', name: 'San Francisco', ping: '8ms', status: 'Optimal' },
    { id: 'iad1', name: 'N. Virginia', ping: '12ms', status: 'Optimal' },
    { id: 'lhr1', name: 'London', ping: '14ms', status: 'Optimal' },
    { id: 'fra1', name: 'Frankfurt', ping: '16ms', status: 'Optimal' },
    { id: 'sin1', name: 'Singapore', ping: '19ms', status: 'Optimal' },
    { id: 'hnd1', name: 'Tokyo', ping: '22ms', status: 'Optimal' },
  ];

  return (
    <section id="features" className="relative py-24 sm:py-32 dot-rule overflow-hidden">
      {/* Background ambient lighting */}
      <div className="pointer-events-none absolute left-1/2 top-1/4 -translate-x-1/2 h-[500px] w-[800px] rounded-full bg-emerald-500/[0.03] blur-[150px]" />

      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <div className="mx-auto max-w-2xl text-center mb-16">
          <p className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.2em] text-emerald-400">
            <span className="h-2 w-2 rounded-full bg-emerald-400" />
            Core Infrastructure
          </p>
          <h2 className="mt-3 text-3xl sm:text-5xl font-bold tracking-tight text-zinc-50">
            Engineered for developers who ship.
          </h2>
          <p className="mt-4 text-base text-zinc-400">
            No YAML archaeology. No SSL renewals. No surprise serverless cold drops.
          </p>
        </div>

        {/* Bento Grid */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
          {/* Card 1: Zero-Config Deploys (2 cols) */}
          <div className="md:col-span-2 group relative overflow-hidden rounded-3xl border border-white/10 bg-zinc-950/70 p-7 sm:p-8 backdrop-blur-2xl transition-all duration-300 hover:border-emerald-500/30 hover:shadow-[0_0_40px_-15px_rgba(16,185,129,0.3)]">
            <div className="pointer-events-none absolute -right-16 -top-16 h-40 w-40 rounded-full bg-emerald-500/10 blur-3xl transition-opacity group-hover:opacity-100 opacity-50" />

            <div className="flex items-center justify-between">
              <span className="flex h-11 w-11 items-center justify-center rounded-2xl border border-emerald-500/30 bg-emerald-950/40 text-emerald-300">
                <Cloud className="h-5 w-5" />
              </span>
              <span className="font-mono text-xs text-zinc-500">Autonomous Ingestion</span>
            </div>

            <h3 className="mt-5 text-xl font-bold text-white">Zero-Config Deploys</h3>
            <p className="mt-2 text-sm leading-relaxed text-zinc-400 max-w-xl">
              Connect your GitHub repository or use the Blockhost CLI (<code className="text-zinc-200">bh</code>).
              We auto-detect your stack (Next.js 14, FastAPI, Flask, Django, Node, Docker) and build with instant layer caching.
            </p>

            <div className="mt-6 rounded-xl border border-white/10 bg-black/60 p-4 font-mono text-xs text-zinc-300 flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <span className="text-emerald-400">❯</span>
                <span>git push blockhost main</span>
              </div>
              <span className="rounded-md border border-emerald-500/30 bg-emerald-950/40 px-2 py-0.5 text-emerald-300 font-semibold text-[11px]">
                ✓ Deployed in 28s
              </span>
            </div>
          </div>

          {/* Card 2: Managed Postgres 16 & Redis (1 col) */}
          <div className="group relative overflow-hidden rounded-3xl border border-white/10 bg-zinc-950/70 p-7 sm:p-8 backdrop-blur-2xl transition-all duration-300 hover:border-emerald-500/30 hover:shadow-[0_0_40px_-15px_rgba(16,185,129,0.3)]">
            <div className="pointer-events-none absolute -right-16 -top-16 h-36 w-36 rounded-full bg-teal-500/10 blur-3xl opacity-50" />

            <span className="flex h-11 w-11 items-center justify-center rounded-2xl border border-teal-500/30 bg-teal-950/40 text-teal-300">
              <Database className="h-5 w-5" />
            </span>

            <h3 className="mt-5 text-xl font-bold text-white">Postgres 16 & Redis</h3>
            <p className="mt-2 text-sm leading-relaxed text-zinc-400">
              Provision high-performance PostgreSQL 16 and Redis clusters in 1 click. Connection strings are instantly injected.
            </p>

            <div className="mt-6 rounded-xl border border-white/10 bg-black/60 p-3 flex items-center justify-between text-xs font-mono">
              <span className="text-zinc-400 truncate max-w-[160px]">
                postgres://...prod
              </span>
              <button
                onClick={copyDb}
                className="flex items-center gap-1 text-emerald-400 hover:text-emerald-300 transition-colors text-[11px]"
              >
                {dbCopied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                <span>{dbCopied ? 'Copied' : 'Copy'}</span>
              </button>
            </div>
          </div>

          {/* Card 3: Global Edge & Auto-TLS (1 col) */}
          <div className="group relative overflow-hidden rounded-3xl border border-white/10 bg-zinc-950/70 p-7 sm:p-8 backdrop-blur-2xl transition-all duration-300 hover:border-emerald-500/30 hover:shadow-[0_0_40px_-15px_rgba(16,185,129,0.3)]">
            <span className="flex h-11 w-11 items-center justify-center rounded-2xl border border-emerald-500/30 bg-emerald-950/40 text-emerald-300">
              <Globe className="h-5 w-5" />
            </span>

            <h3 className="mt-5 text-xl font-bold text-white">Global Edge Network</h3>
            <p className="mt-2 text-sm leading-relaxed text-zinc-400">
              Route traffic through our Anycast edge proxy with automated Let&apos;s Encrypt wildcard certificates and HTTP/3 support.
            </p>

            {/* Interactive edge node switcher */}
            <div className="mt-5 space-y-1.5 font-mono text-xs">
              {EDGE_NODES.slice(0, 3).map((node) => (
                <div
                  key={node.id}
                  onClick={() => setActiveEdgeNode(node.id)}
                  className={`flex items-center justify-between rounded-lg px-2.5 py-1.5 cursor-pointer transition-colors ${
                    activeEdgeNode === node.id
                      ? 'bg-emerald-950/40 border border-emerald-500/30 text-emerald-300'
                      : 'hover:bg-white/5 text-zinc-400'
                  }`}
                >
                  <span>{node.name}</span>
                  <span className="text-emerald-400 font-bold">{node.ping}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Card 4: AI Studio Integration (2 cols) */}
          <div className="md:col-span-2 group relative overflow-hidden rounded-3xl border border-white/10 bg-zinc-950/70 p-7 sm:p-8 backdrop-blur-2xl transition-all duration-300 hover:border-emerald-500/30 hover:shadow-[0_0_40px_-15px_rgba(16,185,129,0.3)]">
            <div className="pointer-events-none absolute -right-16 -top-16 h-48 w-48 rounded-full bg-emerald-500/10 blur-3xl opacity-60" />

            <div className="flex items-center justify-between">
              <span className="flex h-11 w-11 items-center justify-center rounded-2xl border border-amber-500/30 bg-amber-950/40 text-amber-300">
                <Bot className="h-5 w-5" />
              </span>
              <span className="rounded-full bg-amber-500/10 border border-amber-500/30 px-2.5 py-0.5 font-mono text-[11px] text-amber-300">
                Prompt to Production
              </span>
            </div>

            <h3 className="mt-5 text-xl font-bold text-white">Blockhost Studio AI</h3>
            <p className="mt-2 text-sm leading-relaxed text-zinc-400 max-w-xl">
              Don&apos;t want to write repetitive boilerplate? Describe the application you want in plain English.
              Our neural generator builds the Python backend, React frontend, database migrations, and deploys it in one seamless flow.
            </p>

            <div className="mt-6 flex flex-col sm:flex-row items-center justify-between gap-4 rounded-xl border border-white/10 bg-black/60 p-4 font-mono text-xs">
              <div className="flex items-center gap-2 text-zinc-300">
                <span className="text-amber-400">✦</span>
                <span className="italic text-zinc-400">&ldquo;Build an async document OCR service with FastAPI & Celery&rdquo;</span>
              </div>
              <a
                href="http://localhost:3000/"
                target="_blank"
                rel="noreferrer"
                className="flex items-center gap-1.5 rounded-lg bg-white px-3.5 py-1.5 text-xs font-semibold text-black transition-colors hover:bg-zinc-200 shrink-0"
              >
                <span>Open Studio</span>
                <ExternalLink className="h-3 w-3" />
              </a>
            </div>
          </div>

          {/* Card 5: Enterprise-grade Sandboxing (3 cols) */}
          <div className="md:col-span-3 group relative overflow-hidden rounded-3xl border border-white/10 bg-zinc-950/70 p-7 sm:p-8 backdrop-blur-2xl transition-all duration-300 hover:border-emerald-500/30">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6 items-center">
              <div className="flex items-center gap-3 md:col-span-1">
                <span className="flex h-12 w-12 items-center justify-center rounded-2xl border border-emerald-500/30 bg-emerald-950/40 text-emerald-300 shrink-0">
                  <ShieldCheck className="h-6 w-6" />
                </span>
                <div>
                  <h3 className="text-lg font-bold text-white">Hardware gVisor Enclave</h3>
                  <p className="text-xs text-zinc-500 font-mono">Zero Shared Kernel Exploit Surface</p>
                </div>
              </div>

              <p className="text-sm leading-relaxed text-zinc-400 md:col-span-2">
                Every container is sandboxed with Google gVisor kernel interceptors, dedicated memory regions,
                and hardware cryptographic boundaries. Your secrets, database keys, and proprietary models never leak across tenants.
              </p>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
