'use client';

import React, { useState } from 'react';

type PillarType = 'studio' | 'cli' | 'healer';

interface PillarData {
  id: PillarType;
  badge: string;
  tag: string;
  title: string;
  sub: string;
  workflow: { step: string; detail: string }[];
  terminal: { cmd: string; lines: string[] };
}

const PILLARS: Record<PillarType, PillarData> = {
  studio: {
    id: 'studio',
    badge: 'PILLAR 01 // VIBE CODE TO BARE-METAL',
    tag: 'VIBE',
    title: 'BlockHost Studio',
    sub: 'Prompt-driven autonomous app creation in browser, compiled directly to live containers.',
    workflow: [
      { step: '01. PROMPT DISPATCH', detail: 'Type app spec in natural language. Neural engine writes FastAPI backend + React frontend.' },
      { step: '02. REALTIME SANDBOX', detail: 'Preview live WebSocket state and PostgreSQL models instantly in browser.' },
      { step: '03. ZERO-DEVOPS DEPLOY', detail: 'Click Deploy. BlockHost locks dependencies via SHA-256 and syncs with your local CLI repository.' },
    ],
    terminal: {
      cmd: 'studio --create "FastAPI SaaS with Celery workers and Postgres 16"',
      lines: [
        '✦ Neural synthesizer generating project tree & schemas...',
        '→ Auto-generating models.py, worker.py, and requirements.txt [0.8s]',
        '→ Initializing schema migration (alembic) with automated pg_dump guard...',
        '→ Synchronizing repository with SHA-256 lock: 0x9b4f2c01...',
        '✔ APP GENERATED & DEPLOYED IN 3.84S // LIVE: https://studio-app.blockhost.app',
      ],
    },
  },
  cli: {
    id: 'cli',
    badge: 'PILLAR 02 // BRING YOUR OWN KEY ($0 MARKUP)',
    tag: 'BYOK',
    title: 'BlockHost CLI (bh)',
    sub: 'Terminal coding micro-agent using your own Anthropic, Gemini, or OpenRouter keys.',
    workflow: [
      { step: '01. ZERO AI MARKUP', detail: 'Plug in your own API keys. We charge $0 middleman markup on tokens.' },
      { step: '02. SECRET SCRUBBING', detail: 'BlockHost automatically scrubs .env credentials before log aggregation.' },
      { step: '03. ATOMIC DEPLOY', detail: 'bh deploy creates an isolated gVisor container and outputs an Anycast live URL.' },
    ],
    terminal: {
      cmd: 'bh deploy --byok anthropic --env production',
      lines: [
        '→ Scanning workspace tree (FastAPI + Next.js standalone detected)...',
        '→ Checking .env for unencrypted secrets... [3 secrets scrubbed and vaulted]',
        '→ Creating verified pg_dump snapshot before production mount...',
        '→ Compiling gVisor enclave hypervisor image... [1.14s]',
        '✔ CONTAINER ACTIVE // ZERO COLD START // https://api-core.blockhost.app',
      ],
    },
  },
  healer: {
    id: 'healer',
    badge: 'PILLAR 03 // 2:14 AM UNHANDLED EXCEPTION',
    tag: 'DAEMON',
    title: 'AutoHealer Daemon',
    sub: 'Autonomous supervisor that catches 500 status spikes, deadlocks, and memory leaks.',
    workflow: [
      { step: '01. PANIC INTERCEPT', detail: 'Hypervisor boundary detects unhandled exception at 2:14 AM.' },
      { step: '02. SNAPSHOT ISOLATE', detail: 'Captures full memory traceback and spins up a sandboxed diagnostic agent.' },
      { step: '03. 14MS HOT-PATCH', detail: 'Restores healthy replica without dropping active TCP or WebSocket connections.' },
    ],
    terminal: {
      cmd: 'bh autohealer --status --traceback-live',
      lines: [
        '[2:14:02 AM] ERROR: Worker thread 2 raised Unhandled ZeroDivisionError in /api/order',
        '[2:14:02 AM] AutoHealer hypervisor interceptor triggered [T+0.003s]',
        '[2:14:02 AM] Memory state frozen to NVMe cache // Diagnostic agent dispatched',
        '[2:14:02 AM] Healthy verified replica hot-swapped into load balancer in 14.1ms',
        '✔ HEAL CONFIRMED // ZERO DROPPED SOCKETS // 1-CLICK PATCH READY IN CONSOLE',
      ],
    },
  },
};

export default function Viewport03Loop() {
  const [activePillar, setActivePillar] = useState<PillarType>('studio');
  const current = PILLARS[activePillar];

  return (
    <section id="loop" className="relative min-h-screen py-24 px-5 sm:px-10 border-b-hairline z-20 bg-[#060606]/95 backdrop-blur-sm">
      {/* Eyebrow Header */}
      <div className="w-full flex items-center justify-between border-b border-hairline pb-4 mb-14">
        <div className="hud-micro text-foreground font-semibold flex items-center gap-2">
          <span className="w-1.5 h-1.5 bg-vermilion inline-block" />
          <span>VIEWPORT 03 // THE 3-PILLAR ECOSYSTEM</span>
        </div>
        <div className="hud-micro text-muted">
          INTERACTIVE SERIF SWITCHER
        </div>
      </div>

      {/* Section Title */}
      <div className="max-w-4xl mb-12">
        <h2 className="font-display font-bold text-3xl sm:text-5xl text-foreground uppercase tracking-tight">
          HOW THE CLOSED LOOP OPERATES
        </h2>
        <p className="hud-micro text-muted normal-case font-mono mt-2 text-xs sm:text-sm">
          A unified engineering pipeline from natural language prompt to terminal BYOK and autonomous 2:14 AM self-healing.
        </p>
      </div>

      {/* 3-Pillar Interactive Serif Switcher Tabs */}
      <div className="grid grid-cols-1 md:grid-cols-3 border border-hairline divide-y md:divide-y-0 md:divide-x divide-hairline bg-[#0E0E0E]">
        {(['studio', 'cli', 'healer'] as const).map((key) => {
          const item = PILLARS[key];
          const isSelected = activePillar === key;
          return (
            <button
              key={key}
              onClick={() => setActivePillar(key)}
              className={`text-left p-6 sm:p-8 transition-colors ${
                isSelected
                  ? 'bg-black border-b-2 md:border-b-0 border-vermilion'
                  : 'hover:bg-white/[0.02]'
              }`}
            >
              <div className="hud-micro text-muted flex items-center justify-between mb-2">
                <span>{item.badge}</span>
                <span className={`px-2 py-0.5 text-[9px] font-bold ${isSelected ? 'bg-vermilion text-foreground' : 'border border-hairline'}`}>
                  {item.tag}
                </span>
              </div>
              <div className="editorial-serif text-2xl sm:text-3xl text-foreground italic">
                {item.title}
              </div>
              <p className="hud-micro text-muted text-[11px] mt-2 normal-case leading-relaxed">
                {item.sub}
              </p>
            </button>
          );
        })}
      </div>

      {/* Active Pillar Details: Workflow + Terminal Live Preview */}
      <div className="mt-8 border border-hairline grid grid-cols-1 lg:grid-cols-12 divide-y lg:divide-y-0 lg:divide-x divide-hairline bg-[#0A0A0A]">
        {/* Workflow column */}
        <div className="lg:col-span-5 p-6 sm:p-8 space-y-6">
          <div className="hud-micro text-vermilion">// EXECUTION PHASES</div>
          <div className="space-y-5">
            {current.workflow.map((w, idx) => (
              <div key={idx} className="border-b border-hairline pb-4 last:border-b-0">
                <div className="font-mono text-xs font-bold text-foreground">
                  {w.step}
                </div>
                <div className="hud-micro text-muted text-xs normal-case mt-1 leading-relaxed">
                  {w.detail}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Terminal preview column */}
        <div className="lg:col-span-7 p-6 sm:p-8 bg-black flex flex-col justify-between space-y-6">
          <div>
            <div className="flex items-center justify-between border-b border-hairline pb-3 mb-4">
              <div className="hud-micro text-foreground font-bold flex items-center gap-2">
                <span className="w-2 h-2 bg-vermilion inline-block" />
                <span>ACTIVE DAEMON STDOUT</span>
              </div>
              <span className="hud-micro text-muted">RUNTIME: GVISOR MICROVM</span>
            </div>

            <div className="flex items-center gap-2 font-mono text-xs text-foreground mb-4 bg-[#141414] p-3 border border-hairline">
              <span className="text-vermilion font-bold">$</span>
              <span>{current.terminal.cmd}</span>
            </div>

            <div className="font-mono text-xs text-muted leading-relaxed space-y-2">
              {current.terminal.lines.map((line, idx) => (
                <div
                  key={idx}
                  className={
                    line.startsWith('✔')
                      ? 'text-foreground font-bold pt-2'
                      : line.startsWith('✦') || line.startsWith('[2:14:02')
                      ? 'text-vermilion font-semibold'
                      : 'text-muted'
                  }
                >
                  {line}
                </div>
              ))}
            </div>
          </div>

          <div className="pt-4 border-t border-hairline flex items-center justify-between hud-micro text-muted">
            <span>ISOLATED KERNEL // SUB-38MS WAKE</span>
            <span className="text-vermilion">STATUS: NOMINAL</span>
          </div>
        </div>
      </div>

      {/* ============================================================== */}
      {/* SECTION 4: INFRASTRUCTURE & SECURITY SPECS (2x2 HAIRLINE GRID)  */}
      {/* ============================================================== */}
      <div className="mt-20 pt-16 border-t border-hairline">
        <div className="w-full flex items-center justify-between border-b border-hairline pb-4 mb-10">
          <div className="hud-micro text-foreground font-semibold flex items-center gap-2">
            <span className="w-1.5 h-1.5 bg-vermilion inline-block" />
            <span>SECTION 04 // HARDWARE &amp; SECURITY SPECIFICATION</span>
          </div>
          <div className="hud-micro text-muted">
            HARD TECHNICAL SPECIFICATIONS // ZERO LOCK-IN
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 border border-hairline divide-y md:divide-y-0 md:divide-x divide-hairline bg-[#0E0E0E]">
          {/* Spec 01: WakeProxy Scale-to-Zero */}
          <div className="p-6 sm:p-8 space-y-3 border-b md:border-b-0 border-hairline">
            <div className="hud-micro text-vermilion flex items-center justify-between">
              <span>METRIC 01 // AUTONOMOUS SLEEP</span>
              <span className="text-foreground font-bold">~400MS COLD START</span>
            </div>
            <h3 className="font-display font-bold text-2xl text-foreground uppercase">
              WakeProxy Scale-to-Zero
            </h3>
            <p className="hud-micro text-muted normal-case font-mono text-xs leading-relaxed">
              Never pay for idle servers. Hobby and staging apps automatically freeze memory to high-speed NVMe storage
              when inactive, awakening in ~400ms on the first inbound HTTP packet.
            </p>
            <div className="pt-4 border-t border-hairline flex items-center justify-between hud-micro text-muted text-[10px]">
              <span>IDLE COST: $0.00/HR</span>
              <span>MEMORY CHECKPOINT: NVME</span>
            </div>
          </div>

          {/* Spec 02: Atomic DB Migration Guards */}
          <div className="p-6 sm:p-8 space-y-3 border-b md:border-b-0 border-hairline bg-white/[0.01]">
            <div className="hud-micro text-vermilion flex items-center justify-between">
              <span>METRIC 02 // DATA SAFETY</span>
              <span className="text-foreground font-bold">ATOMIC PG_DUMP</span>
            </div>
            <h3 className="font-display font-bold text-2xl text-foreground uppercase">
              Atomic DB Migration Guards
            </h3>
            <p className="hud-micro text-muted normal-case font-mono text-xs leading-relaxed">
              Automatic point-in-time snapshot taken milliseconds before any schema migration hits production.
              If an ORM migration panics, BlockHost automatically rolls back database state instantly.
            </p>
            <div className="pt-4 border-t border-hairline flex items-center justify-between hud-micro text-muted text-[10px]">
              <span>AUTO SNAPSHOT: PRE-MIGRATE</span>
              <span>ROLLBACK TIME: &lt;1.2S</span>
            </div>
          </div>

          {/* Spec 03: Kernel-Level Isolation */}
          <div className="p-6 sm:p-8 space-y-3">
            <div className="hud-micro text-vermilion flex items-center justify-between">
              <span>METRIC 03 // SANDBOX ENCLAVE</span>
              <span className="text-foreground font-bold">GVISOR (RUNSC)</span>
            </div>
            <h3 className="font-display font-bold text-2xl text-foreground uppercase">
              Kernel-Level Isolation
            </h3>
            <p className="hud-micro text-muted normal-case font-mono text-xs leading-relaxed">
              Every container is locked down with Google gVisor user-space kernel interception, strict capability dropping,
              and strict PID limits. Zero shared host kernel exploit surface.
            </p>
            <div className="pt-4 border-t border-hairline flex items-center justify-between hud-micro text-muted text-[10px]">
              <span>CONTAINER HYPERVISOR: RUNSC</span>
              <span>EGRESS FIREWALL: AUTOMATED</span>
            </div>
          </div>

          {/* Spec 04: Zero Lock-In */}
          <div className="p-6 sm:p-8 space-y-3 bg-white/[0.01]">
            <div className="hud-micro text-vermilion flex items-center justify-between">
              <span>METRIC 04 // OPEN STANDARDS</span>
              <span className="text-foreground font-bold">DOCKER &amp; TOML</span>
            </div>
            <h3 className="font-display font-bold text-2xl text-foreground uppercase">
              Zero Lock-In
            </h3>
            <p className="hud-micro text-muted normal-case font-mono text-xs leading-relaxed">
              Standard Docker containers and a declarative `blockhost.toml` under the hood.
              Export your source code, download database dumps, or SSH directly into your Managed VPS at any time.
            </p>
            <div className="pt-4 border-t border-hairline flex items-center justify-between hud-micro text-muted text-[10px]">
              <span>EXPORT CAPABILITY: 1-CLICK</span>
              <span>ROOT SSH: INCLUDED IN VPS</span>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
