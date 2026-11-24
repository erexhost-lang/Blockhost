'use client';

import React, { useEffect, useRef, useState } from 'react';
import { gsap, ScrollTrigger } from '@/lib/gsap';
import {
  Cpu,
  ShieldCheck,
  Moon,
  Zap,
  ArrowRight,
  Sparkles,
  Server,
  Activity,
  Layers,
  Lock,
} from 'lucide-react';
import { sounds } from '@/lib/audio';

interface Step {
  id: string;
  badge: string;
  title: string;
  kicker: string;
  description: string;
  statLabel: string;
  statValue: string;
  features: string[];
  icon: typeof Cpu;
}

const STEPS: Step[] = [
  {
    id: 'step-1',
    badge: 'Stage 01 / Ingestion',
    kicker: 'Zero Dockerfile Required',
    title: 'Code Ingestion & Smart Detection',
    description:
      'Push your code via git push, CLI (bh deploy), or prompt in Blockhost Studio. Our build engine inspects requirements.txt, pyproject.toml, or package.json, automatically creating a hardened container image.',
    statLabel: 'Build & Layer Cache',
    statValue: '1.2s avg',
    features: ['FastAPI / Flask / Django', 'Next.js 14 Standalone', 'Celery Background Workers'],
    icon: Layers,
  },
  {
    id: 'step-2',
    badge: 'Stage 02 / Enclave',
    kicker: 'Hardware-grade Sandboxing',
    title: 'Isolated gVisor Kernel Sandbox',
    description:
      'Unlike shared serverless multi-tenancy, every application runs inside an isolated gVisor container sandbox. Ephemeral memory encryption and egress firewalls guarantee zero side-channel leaks.',
    statLabel: 'Kernel Overhead',
    statValue: '<1.5%',
    features: ['gVisor Hypervisor', 'Encrypted NVMe Volumes', 'Automated Egress Firewalls'],
    icon: ShieldCheck,
  },
  {
    id: 'step-3',
    badge: 'Stage 03 / The Autumn Sleep',
    kicker: 'Don’t Pay For Zero Traffic',
    title: 'Auto-Sleep Idle Hibernate',
    description:
      'When your container experiences zero traffic for 15 minutes, Blockhost freezes memory to ultra-fast NVMe storage and halts CPU cycles. Your hourly cost drops to $0.00 while maintaining persistent state.',
    statLabel: 'Cloud Bill Reduction',
    statValue: '−70%',
    features: ['Zero Idle CPU Bill', 'State Frozen to NVMe', 'Preserved Redis & Postgres'],
    icon: Moon,
  },
  {
    id: 'step-4',
    badge: 'Stage 04 / Spring Flash',
    kicker: 'Instant Sub-millisecond Wake',
    title: '38ms Zero-Timeout Wakeup',
    description:
      'The moment an HTTP request or persistent WebSocket handshake arrives at our Anycast edge proxy, the microVM wakes in 38ms. No 10-second serverless timeout. No cold-start user drops.',
    statLabel: 'Wakeup Latency',
    statValue: '38 ms',
    features: ['Caddy Anycast Proxy', 'Persistent WebSockets', 'Zero Connection Drops'],
    icon: Zap,
  },
];

export default function LifecycleSection() {
  const containerRef = useRef<HTMLDivElement>(null);
  const stageVisualRef = useRef<HTMLDivElement>(null);
  const [activeStep, setActiveStep] = useState(0);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    // Desktop GSAP ScrollTrigger pinning
    const ctx = gsap.context(() => {
      // Pin the section on screens wider than 1024px
      const mm = gsap.matchMedia();

      mm.add('(min-width: 1024px)', () => {
        ScrollTrigger.create({
          trigger: container,
          start: 'top top+=70',
          end: '+=2400',
          pin: true,
          scrub: 0.5,
          onUpdate: (self) => {
            const stepIndex = Math.min(
              STEPS.length - 1,
              Math.floor(self.progress * STEPS.length)
            );
            setActiveStep(stepIndex);
          },
        });
      });
    }, container);

    return () => ctx.revert();
  }, []);

  const selectStep = (index: number) => {
    setActiveStep(index);
    sounds.playClick(600 + index * 100, 0.04);
  };

  const curr = STEPS[activeStep];
  const Icon = curr.icon;

  return (
    <section
      id="lifecycle"
      ref={containerRef}
      className="relative min-h-screen py-24 px-4 sm:px-6 dot-rule overflow-hidden"
    >
      {/* Background ambient lighting */}
      <div className="pointer-events-none absolute left-1/4 top-1/2 -translate-y-1/2 -translate-x-1/2 h-[500px] w-[500px] rounded-full bg-emerald-500/[0.04] blur-[150px]" />
      <div className="pointer-events-none absolute right-1/4 top-1/3 h-[400px] w-[400px] rounded-full bg-teal-500/[0.04] blur-[130px]" />

      <div className="mx-auto max-w-6xl">
        {/* Section Header */}
        <div className="text-center max-w-2xl mx-auto mb-16">
          <p className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.2em] text-emerald-400">
            <Sparkles className="h-3.5 w-3.5" />
            The Living Cloud Ecosystem
          </p>
          <h2 className="mt-3 text-3xl sm:text-5xl font-bold tracking-tight text-zinc-50">
            How Blockhost auto-sleeps and wakes in milliseconds.
          </h2>
          <p className="mt-4 text-base text-zinc-400">
            The elegance of nature meets enterprise microVM sandboxing.
          </p>
        </div>

        {/* Step Indicator Tabs for Click or Mobile Navigation */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5 mb-10">
          {STEPS.map((s, idx) => (
            <button
              key={s.id}
              onClick={() => selectStep(idx)}
              className={`flex items-center gap-2.5 rounded-xl border p-3 text-left transition-all ${
                activeStep === idx
                  ? 'border-emerald-500/50 bg-emerald-950/30 text-white shadow-[0_0_20px_rgba(16,185,129,0.2)]'
                  : 'border-white/5 bg-white/[0.02] text-zinc-500 hover:border-white/20 hover:text-zinc-300'
              }`}
            >
              <span
                className={`flex h-6 w-6 items-center justify-center rounded-lg font-mono text-xs font-bold ${
                  activeStep === idx ? 'bg-emerald-400 text-black' : 'bg-white/10 text-zinc-400'
                }`}
              >
                0{idx + 1}
              </span>
              <span className="font-mono text-xs font-medium truncate">{s.kicker}</span>
            </button>
          ))}
        </div>

        {/* Two-Column Interactive Stage */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center min-h-[460px]">
          {/* Left Column: Narrative Content */}
          <div className="lg:col-span-5 space-y-6">
            <div className="inline-flex items-center gap-2 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3.5 py-1 text-xs font-mono text-emerald-300">
              <Icon className="h-3.5 w-3.5 text-emerald-400" />
              <span>{curr.badge}</span>
            </div>

            <h3 className="text-2xl sm:text-4xl font-bold tracking-tight text-white leading-tight">
              {curr.title}
            </h3>

            <p className="text-base leading-relaxed text-zinc-400">
              {curr.description}
            </p>

            {/* Live Metric Banner */}
            <div className="flex items-center justify-between rounded-xl border border-white/10 bg-white/[0.03] p-4 backdrop-blur-xl">
              <div>
                <div className="text-xs font-mono uppercase tracking-wider text-zinc-500">
                  {curr.statLabel}
                </div>
                <div className="mt-1 text-2xl font-bold font-mono tracking-tight text-emerald-400">
                  {curr.statValue}
                </div>
              </div>
              <div className="h-10 w-[1px] bg-white/10" />
              <div className="text-right">
                <div className="text-xs font-mono uppercase tracking-wider text-zinc-500">State</div>
                <div className="mt-1 flex items-center gap-1.5 font-mono text-xs text-zinc-300 justify-end">
                  <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
                  Active Cluster
                </div>
              </div>
            </div>

            {/* Feature tags */}
            <div className="flex flex-wrap gap-2 pt-2">
              {curr.features.map((feat) => (
                <span
                  key={feat}
                  className="rounded-lg border border-white/10 bg-black/40 px-3 py-1 font-mono text-xs text-zinc-300 flex items-center gap-1.5"
                >
                  <span className="text-emerald-400">✓</span> {feat}
                </span>
              ))}
            </div>
          </div>

          {/* Right Column: Holographic Interactive Rack Stage */}
          <div
            ref={stageVisualRef}
            className="lg:col-span-7 relative rounded-3xl border border-white/10 bg-gradient-to-b from-white/[0.04] to-black/60 p-6 sm:p-8 backdrop-blur-2xl shadow-2xl overflow-hidden"
          >
            {/* Visual Glassmorphic Grid and Radar */}
            <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_50%_50%,rgba(16,185,129,0.08),transparent_70%)]" />

            {/* Header Telemetry */}
            <div className="flex items-center justify-between border-b border-white/10 pb-4">
              <div className="flex items-center gap-2 font-mono text-xs text-zinc-400">
                <Server className="h-4 w-4 text-emerald-400" />
                <span>Node: anycast-edge-ord1</span>
                <span className="text-zinc-600">/</span>
                <span className="text-emerald-400">gVisor-microVM</span>
              </div>
              <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 font-mono text-[11px] text-emerald-300">
                100% Green Energy
              </span>
            </div>

            {/* Dynamic Stage Canvas Graphics */}
            <div className="relative my-8 flex flex-col items-center justify-center min-h-[260px]">
              {/* STAGE 01 GRAPHIC: Ingestion */}
              {activeStep === 0 && (
                <div className="space-y-4 w-full max-w-md animate-fade-in">
                  <div className="flex items-center justify-between rounded-xl border border-white/10 bg-black/50 p-3 font-mono text-xs">
                    <span className="text-zinc-400">Input:</span>
                    <span className="text-emerald-300">git push blockhost main</span>
                  </div>
                  <div className="grid grid-cols-3 gap-2 text-center font-mono text-[11px]">
                    <div className="rounded-lg border border-emerald-500/30 bg-emerald-950/20 p-2.5 text-emerald-300">
                      Python 3.12 ✓
                    </div>
                    <div className="rounded-lg border border-emerald-500/30 bg-emerald-950/20 p-2.5 text-emerald-300">
                      FastAPI ✓
                    </div>
                    <div className="rounded-lg border border-emerald-500/30 bg-emerald-950/20 p-2.5 text-emerald-300">
                      Celery ✓
                    </div>
                  </div>
                  <div className="text-center font-mono text-xs text-zinc-500 pt-2">
                    Build time: <span className="text-white">1.18 seconds</span> · Automatic Layer Cache
                  </div>
                </div>
              )}

              {/* STAGE 02 GRAPHIC: gVisor Sandbox Enclave */}
              {activeStep === 1 && (
                <div className="relative flex flex-col items-center justify-center w-full max-w-md py-4">
                  <div className="relative flex h-28 w-28 items-center justify-center rounded-3xl border-2 border-emerald-400 bg-emerald-950/30 shadow-[0_0_50px_rgba(16,185,129,0.35)]">
                    <Lock className="h-12 w-12 text-emerald-300 animate-pulse" />
                    <div className="absolute -top-3 -right-3 rounded-full bg-emerald-400 px-2 py-0.5 font-mono text-[10px] font-bold text-black">
                      gVisor
                    </div>
                  </div>
                  <div className="mt-5 text-center font-mono text-xs text-zinc-300 space-y-1">
                    <p className="text-white font-semibold">User Space Kernel Sandboxing</p>
                    <p className="text-zinc-500">Intercepts all syscalls · Zero host OS vulnerability</p>
                  </div>
                </div>
              )}

              {/* STAGE 03 GRAPHIC: The Autumn Sleep */}
              {activeStep === 2 && (
                <div className="w-full max-w-md space-y-4">
                  <div className="rounded-2xl border border-amber-500/30 bg-amber-950/20 p-5 text-center">
                    <Moon className="h-10 w-10 text-amber-300 mx-auto mb-2" />
                    <div className="font-mono text-sm font-bold text-amber-200">
                      Container Sleeping (0W Idle)
                    </div>
                    <p className="mt-1 font-mono text-xs text-amber-400/80">
                      Memory checkpointed to NVMe storage. CPU halted.
                    </p>
                  </div>
                  <div className="flex items-center justify-between rounded-xl border border-white/10 bg-black/40 px-4 py-2.5 font-mono text-xs">
                    <span className="text-zinc-500">Hourly Running Cost:</span>
                    <span className="font-bold text-emerald-400">$0.000 / hr</span>
                  </div>
                </div>
              )}

              {/* STAGE 04 GRAPHIC: 38ms Flash Wakeup */}
              {activeStep === 3 && (
                <div className="w-full max-w-md space-y-4">
                  <div className="rounded-2xl border border-emerald-500/40 bg-emerald-950/30 p-5 text-center shadow-[0_0_40px_rgba(16,185,129,0.25)]">
                    <Zap className="h-10 w-10 text-emerald-300 mx-auto mb-2 animate-bounce" />
                    <div className="font-mono text-sm font-bold text-emerald-200">
                      Flash Wakeup Complete (38ms)
                    </div>
                    <p className="mt-1 font-mono text-xs text-emerald-400">
                      Incoming request routed · Full memory state restored instantly.
                    </p>
                  </div>
                  <div className="grid grid-cols-2 gap-2 text-center font-mono text-xs">
                    <div className="rounded-xl border border-white/10 bg-black/40 p-2.5">
                      <span className="text-zinc-500 block text-[10px]">TIMEOUT THRESHOLD</span>
                      <span className="text-white font-bold">Infinite (No limits)</span>
                    </div>
                    <div className="rounded-xl border border-white/10 bg-black/40 p-2.5">
                      <span className="text-zinc-500 block text-[10px]">WEBSOCKET DURATION</span>
                      <span className="text-emerald-400 font-bold">24 / 7 Persistent</span>
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* Bottom Status bar */}
            <div className="flex items-center justify-between border-t border-white/10 pt-4 font-mono text-[11px] text-zinc-500">
              <div className="flex items-center gap-1.5">
                <Activity className="h-3.5 w-3.5 text-emerald-400" />
                <span>Service status: live monitoring not published yet</span>
              </div>
              <div className="text-emerald-400 font-medium">Stage 0{activeStep + 1} of 04</div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
