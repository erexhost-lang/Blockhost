'use client';

import React, { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { gsap } from '@/lib/gsap';
import {
  Rocket,
  Terminal,
  ArrowRight,
  CheckCircle2,
  Copy,
  Check,
  RefreshCw,
  Sparkles,
  ExternalLink,
  Shield,
  Zap,
} from 'lucide-react';
import { sounds } from '@/lib/audio';

type TabType = 'cli' | 'git' | 'studio';

interface DeployLog {
  text: string;
  type: 'cmd' | 'info' | 'success' | 'url';
  delay: number;
}

const TAB_SCRIPTS: Record<TabType, DeployLog[]> = {
  cli: [
    { text: '$ bh deploy --env production', type: 'cmd', delay: 200 },
    { text: '→ Scanning workspace... Python 3.12 (FastAPI + Celery) detected', type: 'info', delay: 700 },
    { text: '→ Packaging root tree (18.4 MB) with gVisor sandbox enclave', type: 'info', delay: 1300 },
    { text: '→ Provisioning Caddy TLS certificate at edge [14 global nodes]', type: 'info', delay: 1900 },
    { text: '✔ Container online in 1.48s — 0 cold start penalty', type: 'success', delay: 2500 },
    { text: 'https://whispering-leaf-82.blockhost.io', type: 'url', delay: 3100 },
  ],
  git: [
    { text: '$ git push blockhost main', type: 'cmd', delay: 200 },
    { text: 'remote: Hook received. Triggering zero-downtime rolling build', type: 'info', delay: 700 },
    { text: 'remote: Building Next.js 14 standalone bundle with optimized caching', type: 'info', delay: 1300 },
    { text: 'remote: Attaching managed PostgreSQL 16 & Redis replica', type: 'info', delay: 1900 },
    { text: '✔ Deployed commit 89f4b1e to live edge network in 28s', type: 'success', delay: 2500 },
    { text: 'https://app-prod.blockhost.io', type: 'url', delay: 3100 },
  ],
  studio: [
    { text: 'Studio AI: "Create a Real-time AI Voice Transcription FastAPI service"', type: 'cmd', delay: 200 },
    { text: '✦ Neural synthesizer generating code structure, models & websocket handlers', type: 'info', delay: 700 },
    { text: '✦ Auto-configuring GPU acceleration & Celery background queue', type: 'info', delay: 1300 },
    { text: '✦ Deploying directly to dedicated Blockhost micro-container', type: 'info', delay: 1900 },
    { text: '✔ Full-stack AI application generated and live in 19.2s', type: 'success', delay: 2500 },
    { text: 'https://studio-ai-transcribe.blockhost.io', type: 'url', delay: 3100 },
  ],
};

export default function HeroSection() {
  const heroRef = useRef<HTMLDivElement>(null);
  const headlineRef = useRef<HTMLHeadingElement>(null);
  const subtitleRef = useRef<HTMLParagraphElement>(null);
  const ctaGroupRef = useRef<HTMLDivElement>(null);
  const terminalRef = useRef<HTMLDivElement>(null);

  const [activeTab, setActiveTab] = useState<TabType>('cli');
  const [activeLogs, setActiveLogs] = useState<DeployLog[]>([]);
  const [isDeploying, setIsDeploying] = useState(false);
  const [copied, setCopied] = useState(false);

  // GSAP Entrance Animations
  useEffect(() => {
    const ctx = gsap.context(() => {
      const tl = gsap.timeline({ defaults: { ease: 'power3.out' } });

      tl.fromTo(
        '.hero-pill',
        { opacity: 0, y: -20, scale: 0.9 },
        { opacity: 1, y: 0, scale: 1, duration: 0.8, delay: 0.2 }
      )
        .fromTo(
          '.hero-word',
          { opacity: 0, y: 40, rotateX: -25 },
          {
            opacity: 1,
            y: 0,
            rotateX: 0,
            duration: 0.9,
            stagger: 0.08,
          },
          '-=0.5'
        )
        .fromTo(
          subtitleRef.current,
          { opacity: 0, y: 24 },
          { opacity: 1, y: 0, duration: 0.8 },
          '-=0.5'
        )
        .fromTo(
          ctaGroupRef.current,
          { opacity: 0, y: 20 },
          { opacity: 1, y: 0, duration: 0.8 },
          '-=0.5'
        )
        .fromTo(
          terminalRef.current,
          { opacity: 0, y: 45, scale: 0.96 },
          { opacity: 1, y: 0, scale: 1, duration: 1.1, ease: 'expo.out' },
          '-=0.4'
        );
    }, heroRef);

    return () => ctx.revert();
  }, []);

  // Deploy terminal simulation
  const runDeploy = (tab: TabType) => {
    setIsDeploying(true);
    setActiveLogs([]);
    sounds.playWhoosh();

    const script = TAB_SCRIPTS[tab];
    script.forEach((log) => {
      setTimeout(() => {
        setActiveLogs((prev) => [...prev, log]);
        sounds.playClick(800 + Math.random() * 200, 0.02);
      }, log.delay);
    });

    setTimeout(() => {
      setIsDeploying(false);
      sounds.playChime();
    }, 3400);
  };

  useEffect(() => {
    runDeploy(activeTab);
  }, [activeTab]);

  const copyUrl = (url: string) => {
    navigator.clipboard.writeText(url);
    setCopied(true);
    sounds.playChime();
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <section
      ref={heroRef}
      className="relative min-h-[92vh] overflow-hidden pt-24 pb-16 sm:pt-32 sm:pb-24 flex flex-col justify-center"
    >
      {/* Dynamic Ambient Background Glows */}
      <div className="pointer-events-none absolute left-1/2 top-10 -translate-x-1/2 h-[500px] w-[880px] rounded-full bg-gradient-to-b from-emerald-500/15 via-teal-500/10 to-transparent blur-[140px]" />
      <div className="pointer-events-none absolute -top-40 right-10 h-[400px] w-[500px] rounded-full bg-white/[0.03] blur-[120px]" />

      <div className="relative mx-auto max-w-6xl px-4 sm:px-6 text-center">
        {/* Eco-Cloud Top Status Pill */}
        <div className="hero-pill inline-flex items-center gap-2.5 rounded-full border border-emerald-500/30 bg-emerald-950/20 px-4 py-1.5 backdrop-blur-xl shadow-[0_0_25px_rgba(16,185,129,0.2)]">
          <span className="relative flex h-2 w-2">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
            <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500"></span>
          </span>
          <span className="font-mono text-xs tracking-wide text-emerald-300">
            Auto-Sleep Cloud · 0W Idle Energy · Sub-38ms Instant Wake
          </span>
          <span className="hidden sm:inline-block h-3 w-[1px] bg-emerald-800" />
          <span className="hidden sm:inline-block font-mono text-[11px] text-zinc-400">
            gVisor Sandbox
          </span>
        </div>

        {/* Editorial Kinetic Headline */}
        <h1
          ref={headlineRef}
          style={{ perspective: '1000px' }}
          className="mx-auto mt-8 max-w-5xl text-[clamp(2.5rem,8vw,6.5rem)] font-extrabold tracking-tight leading-[0.96] text-zinc-50"
        >
          <span className="inline-block hero-word">Deploy</span>{' '}
          <span className="inline-block hero-word bg-gradient-to-r from-emerald-300 via-teal-200 to-emerald-400 bg-clip-text text-transparent">
            anything.
          </span>
          <br />
          <span className="inline-block hero-word">Scale</span>{' '}
          <span className="inline-block hero-word bg-gradient-to-b from-white via-zinc-200 to-zinc-500 bg-clip-text text-transparent">
            everything.
          </span>
        </h1>

        {/* Persuasive High-Conversion Subtitle */}
        <p
          ref={subtitleRef}
          className="mx-auto mt-7 max-w-2xl text-base sm:text-lg leading-relaxed text-zinc-400 font-normal"
        >
          The high-speed cloud platform for full-stack <span className="text-zinc-200 font-medium">Python, FastAPI, Next.js</span>, and{' '}
          <span className="text-zinc-200 font-medium">Docker</span> apps. Containers sleep quietly when idle to save up to{' '}
          <span className="text-emerald-400 font-medium">70% on your cloud bill</span>, then wake in milliseconds.
        </p>

        {/* Interactive Action Buttons */}
        <div
          ref={ctaGroupRef}
          className="mt-9 flex flex-col items-center justify-center gap-3.5 sm:flex-row"
        >
          <Link
            href="/register"
            onClick={() => sounds.playClick(700, 0.05)}
            className="group relative inline-flex w-full items-center justify-center gap-2.5 overflow-hidden rounded-xl bg-white px-8 py-4 text-sm font-semibold text-black transition-all duration-300 hover:bg-emerald-50 hover:shadow-[0_0_35px_rgba(52,211,153,0.5)] sm:w-auto"
          >
            <Rocket className="h-4 w-4 text-emerald-950 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5" />
            <span>Start Free Deployment</span>
            <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
          </Link>

          <a
            href="#lifecycle"
            onClick={() => sounds.playClick(500, 0.04)}
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl border border-white/10 bg-white/5 px-7 py-4 text-sm font-medium text-zinc-300 backdrop-blur-xl transition-all hover:border-emerald-500/40 hover:bg-white/[0.08] hover:text-white sm:w-auto"
          >
            <Zap className="h-4 w-4 text-emerald-400" />
            <span>Interactive Eco-Architecture</span>
          </a>
        </div>

        {/* ----------------- 3D Interactive Terminal Card ----------------- */}
        <div
          ref={terminalRef}
          className="relative mx-auto mt-14 max-w-3xl text-left"
        >
          {/* Subtle Outer Neon Aura */}
          <div className="pointer-events-none absolute -inset-1 rounded-3xl bg-gradient-to-r from-emerald-500/20 via-teal-500/10 to-emerald-500/20 blur-xl opacity-75" />

          <div className="relative overflow-hidden rounded-2xl border border-white/10 bg-[#0d0d12]/95 backdrop-blur-2xl shadow-2xl shadow-black/80">
            {/* Terminal Header Bar with Tabs */}
            <div className="flex flex-wrap items-center justify-between border-b border-white/5 bg-white/[0.02] px-4 py-3 sm:px-5">
              <div className="flex items-center gap-2">
                <span className="h-3 w-3 rounded-full bg-rose-500/80" />
                <span className="h-3 w-3 rounded-full bg-amber-500/80" />
                <span className="h-3 w-3 rounded-full bg-emerald-500/80" />

                {/* Tab Switchers */}
                <div className="ml-3 flex items-center gap-1 rounded-lg bg-black/40 p-1 border border-white/5">
                  <button
                    onClick={() => {
                      setActiveTab('cli');
                      sounds.playClick();
                    }}
                    className={`flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-mono transition-all ${
                      activeTab === 'cli'
                        ? 'bg-white/15 text-white shadow-sm'
                        : 'text-zinc-500 hover:text-zinc-300'
                    }`}
                  >
                    <Terminal className="h-3 w-3 text-emerald-400" />
                    bh CLI
                  </button>

                  <button
                    onClick={() => {
                      setActiveTab('git');
                      sounds.playClick();
                    }}
                    className={`flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-mono transition-all ${
                      activeTab === 'git'
                        ? 'bg-white/15 text-white shadow-sm'
                        : 'text-zinc-500 hover:text-zinc-300'
                    }`}
                  >
                    git push
                  </button>

                  <button
                    onClick={() => {
                      setActiveTab('studio');
                      sounds.playClick();
                    }}
                    className={`flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-mono transition-all ${
                      activeTab === 'studio'
                        ? 'bg-white/15 text-white shadow-sm'
                        : 'text-zinc-500 hover:text-zinc-300'
                    }`}
                  >
                    <Sparkles className="h-3 w-3 text-amber-400" />
                    AI Studio
                  </button>
                </div>
              </div>

              {/* Rerun Deploy Simulation Button */}
              <button
                onClick={() => runDeploy(activeTab)}
                disabled={isDeploying}
                className="mt-2 sm:mt-0 flex items-center gap-1.5 rounded-md border border-white/10 bg-white/5 px-2.5 py-1 text-xs font-mono text-zinc-300 transition-colors hover:border-emerald-500/40 hover:text-emerald-400 disabled:opacity-50"
              >
                <RefreshCw className={`h-3 w-3 ${isDeploying ? 'animate-spin text-emerald-400' : ''}`} />
                <span>{isDeploying ? 'Building...' : 'Test Deploy'}</span>
              </button>
            </div>

            {/* Terminal Console Output */}
            <div className="min-h-[190px] p-4 sm:p-5 font-mono text-[13px] leading-relaxed space-y-2">
              {activeLogs.map((log, index) => {
                if (log.type === 'cmd') {
                  return (
                    <div key={index} className="flex items-center gap-2 text-white font-medium">
                      <span className="text-emerald-400">❯</span>
                      <span>{log.text.replace('$ ', '')}</span>
                    </div>
                  );
                }
                if (log.type === 'info') {
                  return (
                    <div key={index} className="text-zinc-400 pl-4">
                      {log.text}
                    </div>
                  );
                }
                if (log.type === 'success') {
                  return (
                    <div key={index} className="flex items-center gap-2 text-emerald-300 pl-4 font-semibold">
                      <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0" />
                      <span>{log.text.replace('✔ ', '')}</span>
                    </div>
                  );
                }
                if (log.type === 'url') {
                  return (
                    <div
                      key={index}
                      className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-emerald-500/25 bg-emerald-950/20 p-3 pl-4"
                    >
                      <div className="flex items-center gap-2 text-white">
                        <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
                        <span className="text-xs text-zinc-400">Live URL:</span>
                        <a
                          href={log.text}
                          target="_blank"
                          rel="noreferrer"
                          className="text-xs sm:text-sm font-semibold text-emerald-300 underline decoration-emerald-500/50 underline-offset-4 hover:text-emerald-200 flex items-center gap-1"
                        >
                          {log.text}
                          <ExternalLink className="h-3 w-3 inline" />
                        </a>
                      </div>

                      <button
                        onClick={() => copyUrl(log.text)}
                        className="flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/10 px-2.5 py-1 text-xs text-zinc-200 transition-colors hover:bg-white/20"
                        title="Copy deployment URL"
                      >
                        {copied ? (
                          <>
                            <Check className="h-3.5 w-3.5 text-emerald-400" />
                            <span className="text-emerald-400">Copied</span>
                          </>
                        ) : (
                          <>
                            <Copy className="h-3.5 w-3.5 text-zinc-400" />
                            <span>Copy</span>
                          </>
                        )}
                      </button>
                    </div>
                  );
                }
                return null;
              })}

              {isDeploying && (
                <div className="flex items-center gap-2 pl-4 text-zinc-500 animate-pulse">
                  <span className="h-3 w-1.5 bg-emerald-400" />
                  <span>Streaming build output...</span>
                </div>
              )}
            </div>

            {/* Bottom Telemetry Status Strip */}
            <div className="flex flex-wrap items-center justify-between border-t border-white/5 bg-white/[0.015] px-4 py-2.5 font-mono text-[11px] text-zinc-500">
              <div className="flex items-center gap-3">
                <span className="flex items-center gap-1.5 text-emerald-400">
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                  Idle Sleep Engine Active
                </span>
                <span className="text-zinc-700">·</span>
                <span>Latency: ~14ms</span>
              </div>
              <div className="flex items-center gap-2">
                <Shield className="h-3 w-3 text-zinc-400" />
                <span>Isolated gVisor Kernel</span>
              </div>
            </div>
          </div>
        </div>

        {/* Modern Stack Pill Row */}
        <div className="mx-auto mt-14 flex max-w-4xl flex-wrap items-center justify-center gap-3 text-xs text-zinc-400">
          <span className="font-mono uppercase tracking-[0.2em] text-zinc-600">First-class runtimes:</span>
          {[
            'Python 3.12 (FastAPI / Flask)',
            'Next.js 14 App Router',
            'Celery Workers',
            'PostgreSQL 16',
            'Redis 7',
            'Custom Dockerfiles',
          ].map((item) => (
            <span
              key={item}
              className="rounded-full border border-white/10 bg-white/[0.03] px-3 py-1 font-mono text-zinc-300 transition-colors hover:border-emerald-500/30 hover:text-emerald-300"
            >
              {item}
            </span>
          ))}
        </div>
      </div>
    </section>
  );
}
