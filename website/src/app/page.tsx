'use client';

import React from 'react';
import { motion, useScroll, useTransform } from 'framer-motion';
import {
  ArrowRight,
  Bot,
  Check,
  Cloud,
  Coins,
  Database,
  Globe,
  Lock,
  MoonStar,
  Rocket,
  ShieldCheck,
  Terminal,
  Zap,
} from 'lucide-react';
import Navbar, { BlockhostMark } from '@/components/Navbar';
import Footer from '@/components/Footer';

/* ---------------------------------- motion ---------------------------------- */

const fadeUp = {
  hidden: { opacity: 0, y: 24 },
  show: { opacity: 1, y: 0 },
};

const stagger = {
  hidden: {},
  show: { transition: { staggerChildren: 0.08, delayChildren: 0.1 } },
};

function Reveal({
  children,
  className,
  delay = 0,
}: {
  children: React.ReactNode;
  className?: string;
  delay?: number;
}) {
  return (
    <motion.div
      className={className}
      initial={{ opacity: 0, y: 28 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: '-80px' }}
      transition={{ duration: 0.6, delay, ease: [0.21, 0.47, 0.32, 0.98] }}
    >
      {children}
    </motion.div>
  );
}

/* ------------------------------ terminal card ------------------------------- */

const DEPLOY_LINES: { text: string; tone: 'cmd' | 'ok' | 'live' }[] = [
  { text: '$ bh deploy', tone: 'cmd' },
  { text: '✔ Bundling 12 files...', tone: 'ok' },
  { text: '✔ Uploading to Blockhost Cloud...', tone: 'ok' },
  { text: '✔ Provisioning SSL Certificate...', tone: 'ok' },
  { text: 'Live at: https://my-app.blockhost.io', tone: 'live' },
];

function DeployTerminal() {
  return (
    <motion.div
      initial={{ opacity: 0, y: 32 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.7, delay: 0.55, ease: [0.21, 0.47, 0.32, 0.98] }}
      className="relative mx-auto mt-16 max-w-3xl"
    >
      <div className="pointer-events-none absolute -inset-x-10 -top-8 h-48 rounded-full bg-white/[0.05] blur-[100px]" />
      <div className="relative overflow-hidden rounded-2xl border border-white/10 bg-zinc-950/90 shadow-2xl shadow-black/70 backdrop-blur-xl">
        <div className="flex items-center gap-2 border-b border-white/5 bg-white/[0.03] px-4 py-3">
          <span className="h-3 w-3 rounded-full bg-zinc-700" />
          <span className="h-3 w-3 rounded-full bg-zinc-700" />
          <span className="h-3 w-3 rounded-full bg-zinc-700" />
          <span className="ml-3 flex items-center gap-1.5 font-mono text-[11px] text-zinc-500">
            <Terminal className="h-3 w-3" /> bh — zsh
          </span>
        </div>
        <div className="space-y-2.5 px-4 py-5 font-mono text-[12px] sm:px-5 sm:text-[13px] leading-relaxed sm:text-sm">
          {DEPLOY_LINES.map((line, i) => (
            <motion.p
              key={line.text}
              initial={{ opacity: 0, x: -8 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: 0.8 + i * 0.45, duration: 0.35 }}
              className={
                line.tone === 'cmd'
                  ? 'text-white'
                  : line.tone === 'ok'
                    ? 'text-zinc-400'
                    : 'text-zinc-100'
              }
            >
              {line.tone === 'live' ? (
                <>
                  Live at:{' '}
                  <span className="text-white underline decoration-zinc-500 underline-offset-4">
                    https://my-app.blockhost.io
                  </span>
                  <span className="terminal-cursor ml-1.5 inline-block h-4 w-2 translate-y-0.5 bg-zinc-200" />
                </>
              ) : (
                line.text
              )}
            </motion.p>
          ))}
        </div>
      </div>
    </motion.div>
  );
}

/* --------------------------------- bento grid -------------------------------- */

const BENTO = [
  {
    icon: Cloud,
    title: 'Zero-Config Deploys',
    body: 'Connect your GitHub repo or use the Blockhost CLI (`bh`). We auto-detect your framework (Next.js, FastAPI, Node) and build it automatically. No Dockerfile required.',
    className: 'md:col-span-2',
    chip: (
      <div className="mt-5 rounded-lg border border-white/10 bg-black/50 p-3.5 font-mono text-[11px] text-zinc-400 sm:text-xs">
        <span className="text-white">$</span> git push blockhost main
        <span className="ml-3 rounded bg-white/10 px-1.5 py-0.5 text-zinc-200">✓ deployed in 34s</span>
      </div>
    ),
  },
  {
    icon: MoonStar,
    title: "Don't pay for idle servers.",
    body: 'Traditional hosts charge you 24/7. Blockhost puts your containers to sleep when they receive zero traffic, and wakes them up in milliseconds when a user visits. Save up to 70% on your cloud bill.',
    className: 'md:row-span-2',
    stat: (
      <div className="mt-6 space-y-3">
        <div className="flex items-center justify-between rounded-lg border border-white/10 bg-black/40 px-4 py-3">
          <span className="text-xs text-zinc-500">Traditional host</span>
          <span className="font-mono text-sm text-zinc-400 line-through">$58/mo</span>
        </div>
        <div className="flex items-center justify-between rounded-lg border border-white/15 bg-white/[0.06] px-4 py-3">
          <span className="text-xs text-zinc-300">Blockhost auto-sleep</span>
          <span className="font-mono text-sm text-white">$17/mo</span>
        </div>
        <p className="text-center font-mono text-[11px] uppercase tracking-[0.25em] text-zinc-500">−70% cloud bill</p>
      </div>
    ),
  },
  {
    icon: Database,
    title: 'Postgres & Redis in 1 Click',
    body: 'Spin up a production-ready PostgreSQL 16 database in seconds. Get a connection string instantly injected into your app environment.',
  },
  {
    icon: Globe,
    title: 'Edge Routing & TLS',
    body: "Bring your custom domain. We provision Let's Encrypt SSL certificates and route traffic through our global Caddy edge network automatically.",
  },
  {
    icon: ShieldCheck,
    title: 'Enterprise-grade Sandboxing',
    body: 'Every app runs in an isolated Docker container with gVisor kernel protection and strict egress firewalls. Your code and data are safe.',
    className: 'md:col-span-3',
  },
];

/* ------------------------------- python wedge -------------------------------- */

const WS_LINES: { t: string; c?: string }[][] = [
  [{ t: 'from', c: 'text-white font-medium' }, { t: ' fastapi ' }, { t: 'import', c: 'text-white font-medium' }, { t: ' FastAPI, WebSocket' }],
  [{ t: '' }],
  [{ t: 'app = ' }, { t: 'FastAPI', c: 'text-white font-medium' }, { t: '()' }],
  [{ t: '' }],
  [{ t: '@app.websocket', c: 'text-zinc-500' }, { t: '(', c: 'text-zinc-600' }, { t: '"/ws"', c: 'text-zinc-300' }, { t: ')' }],
  [{ t: 'async def', c: 'text-white font-medium' }, { t: ' ws' }, { t: '(socket: ' }, { t: 'WebSocket', c: 'text-white font-medium' }, { t: '):' }],
  [{ t: '    await', c: 'text-white font-medium' }, { t: ' socket.accept()' }],
  [{ t: '    while True', c: 'text-white font-medium' }, { t: ':' }],
  [{ t: '        data = ' }, { t: 'await', c: 'text-white font-medium' }, { t: ' socket.receive_text()' }],
  [{ t: '        await', c: 'text-white font-medium' }, { t: ' socket.send_text(' }, { t: 'f"echo: {data}"', c: 'text-zinc-400' }, { t: ')' }],
];

function PythonCodePanel() {
  return (
    <div className="overflow-hidden rounded-2xl border border-white/10 bg-zinc-950/90 shadow-2xl shadow-black/60">
      <div className="flex items-center justify-between border-b border-white/5 bg-white/[0.03] px-4 py-2.5">
        <span className="font-mono text-[11px] text-zinc-500">main.py — WebSocket chat</span>
        <span className="flex items-center gap-1.5 rounded-full border border-white/15 bg-white/5 px-2.5 py-0.5 font-mono text-[10px] text-zinc-300">
          <span className="h-1.5 w-1.5 rounded-full bg-zinc-300" /> running
        </span>
      </div>
      <pre className="overflow-x-auto p-4 font-mono sm:p-5 text-[12.5px] leading-[1.75] sm:text-[13px]">
        <code>
          {WS_LINES.map((line, i) => (
            <div key={i} className={line.length === 1 && line[0].t === '' ? 'h-4' : ''}>
              {line.map((tok, j) => (
                <span key={j} className={tok.c ?? 'text-zinc-300'}>
                  {tok.t}
                </span>
              ))}
            </div>
          ))}
        </code>
      </pre>
      <div className="border-t border-white/5 bg-white/[0.02] px-5 py-3 font-mono text-[11px] text-zinc-500">
        <span className="text-white">$</span> bh deploy <span className="mx-2 text-zinc-700">·</span>
        <span className="text-zinc-300">long-running process detected — no timeout applied</span>
      </div>
    </div>
  );
}

/* --------------------------------- pricing ----------------------------------- */

const PLANS = [
  {
    name: 'Hobby',
    price: '$5',
    period: '/mo',
    tagline: 'Perfect for portfolio sites and Discord bots.',
    features: ['512MB RAM', '1GB storage', '1 custom domain', 'Auto-sleep enabled', 'Community support'],
    cta: 'Start Deploying',
    featured: false,
  },
  {
    name: 'Pro',
    price: '$20',
    period: '/mo',
    tagline: 'Perfect for production SaaS apps.',
    features: [
      '4GB RAM',
      '10GB storage',
      'Unlimited domains',
      'Auto-sleep enabled',
      '2,000 credits every month (token-metered)',
      'Priority builds',
    ],
    cta: 'Go Pro',
    featured: true,
  },
  {
    name: 'Enterprise',
    price: 'Custom',
    period: '',
    tagline: 'For teams with compliance and scale requirements.',
    features: ['Dedicated nodes', 'gVisor isolation', '99.99% SLA', 'Centralized billing', 'Priority support'],
    cta: 'Contact Sales',
    featured: false,
  },
];

/* ----------------------------------- page ------------------------------------ */

export default function HomePage() {
  const { scrollY } = useScroll();
  const heroGlowOpacity = useTransform(scrollY, [0, 500], [1, 0.2]);

  return (
    <div className="min-h-screen bg-[#0A0A0A] text-zinc-100">
      <Navbar />

      {/* ============ Hero ============ */}
      <section className="relative overflow-hidden">
        <div className="hero-grid pointer-events-none absolute inset-0" />
        <motion.div
          style={{ opacity: heroGlowOpacity }}
          className="pointer-events-none absolute left-1/2 top-0 h-[420px] w-[900px] -translate-x-1/2 rounded-full bg-white/[0.05] blur-[140px]"
        />
        <div className="relative mx-auto max-w-6xl px-4 pb-10 pt-20 text-center sm:px-6 sm:pt-28">
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5 }}
            className="mx-auto mb-7 inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3.5 py-1.5 text-[11px] text-zinc-300 sm:text-xs"
          >
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-white" />
            Now deploying Python, Next.js, and Docker workloads
          </motion.div>

          <motion.h1
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, delay: 0.1, ease: [0.21, 0.47, 0.32, 0.98] }}
            className="mx-auto max-w-4xl text-[clamp(2.75rem,9.5vw,8rem)] font-bold leading-[0.95] tracking-tighter text-zinc-50"
          >
            Deploy anything.
            <br />
            <span className="bg-gradient-to-b from-white to-zinc-500 bg-clip-text text-transparent">
              Scale everything.
            </span>
          </motion.h1>

          <motion.p
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, delay: 0.22, ease: [0.21, 0.47, 0.32, 0.98] }}
            className="mx-auto mt-7 max-w-2xl text-base leading-relaxed text-zinc-400 sm:text-lg"
          >
            The modern cloud platform for full-stack Python, Next.js, and Docker apps. Push your
            code, and we handle the servers, SSL, and scaling.
          </motion.p>

          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, delay: 0.34, ease: [0.21, 0.47, 0.32, 0.98] }}
            className="mt-9 flex flex-col items-center justify-center gap-3 sm:flex-row"
          >
            <a
              href="http://localhost:8000/register"
              className="cta-glow inline-flex w-full items-center justify-center gap-2 rounded-xl bg-white px-7 py-3.5 text-sm font-semibold text-black transition-colors hover:bg-zinc-200 sm:w-auto"
            >
              <Rocket className="h-4 w-4" />
              Start Deploying
            </a>
            <a
              href="https://github.com/seems/blockhost-cli"
              target="_blank"
              rel="noreferrer"
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl border border-white/10 bg-white/5 px-7 py-3.5 text-sm font-medium text-zinc-200 backdrop-blur transition-colors hover:border-white/25 hover:text-white sm:w-auto"
            >
              Read the Docs
            </a>
          </motion.div>

          <DeployTerminal />
        </div>

        {/* stack strip */}
        <div className="dot-rule bg-white/[0.01]">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-center gap-x-8 gap-y-2 px-4 py-5 text-xs text-zinc-600 sm:px-6">
            <span className="font-medium uppercase tracking-[0.2em] text-zinc-700">Built for the modern stack</span>
            {['FastAPI', 'Next.js', 'Node.js', 'Postgres 16', 'Redis', 'Docker'].map((s) => (
              <span key={s} className="font-mono">
                {s}
              </span>
            ))}
          </div>
        </div>
      </section>

      {/* ============ Bento features ============ */}
      <section id="features" className="py-20 sm:py-28">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <Reveal className="mx-auto max-w-2xl text-center">
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-zinc-500">Features</p>
            <h2 className="mt-3 text-4xl font-bold tracking-tighter text-zinc-50 sm:text-5xl">
              Everything you need to ship.
            </h2>
            <p className="mt-4 text-base text-zinc-400">
              No YAML archaeology. No SSL renewals. No surprise bills.
            </p>
          </Reveal>

          <motion.div
            variants={stagger}
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, margin: '-60px' }}
            className="mt-16 grid grid-cols-1 gap-4 md:grid-cols-3"
          >
            {BENTO.map((b) => (
              <motion.div
                key={b.title}
                variants={fadeUp}
                whileHover={{ scale: 1.02 }}
                transition={{ type: 'spring', stiffness: 300, damping: 22 }}
                className={`group relative overflow-hidden rounded-2xl border border-white/10 bg-white/5 p-6 backdrop-blur-xl transition-all duration-300 hover:border-white/30 hover:shadow-[0_0_50px_-12px_rgba(255,255,255,0.25)] ${b.className ?? ''}`}
              >
                <div className="pointer-events-none absolute -right-10 -top-10 h-28 w-28 rounded-full bg-white/0 blur-2xl transition-colors duration-300 group-hover:bg-white/10" />
                <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-white/15 bg-white/5 text-zinc-100">
                  <b.icon className="h-5 w-5" />
                </span>
                <h3 className="mt-5 text-lg font-semibold text-zinc-50">{b.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-zinc-400">{b.body}</p>
                {b.chip}
                {b.stat}
              </motion.div>
            ))}
          </motion.div>
        </div>
      </section>

      {/* ============ Python wedge ============ */}
      <section id="python" className="dot-rule py-20 sm:py-28">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <div className="grid items-center gap-14 lg:grid-cols-2">
            <Reveal>
              <p className="text-xs font-semibold uppercase tracking-[0.2em] text-zinc-500">
                The Python wedge
              </p>
              <h2 className="mt-3 text-4xl font-bold leading-[1.05] tracking-tighter text-zinc-50 sm:text-5xl">
                Built for Python. Not just static sites.
              </h2>
              <p className="mt-5 text-base leading-relaxed text-zinc-400">
                Vercel is great for Next.js frontends. But when you need long-running Python
                processes, WebSockets, Celery workers, or heavy AI models, serverless times out.
              </p>
              <p className="mt-4 text-base leading-relaxed text-zinc-400">
                Blockhost runs <span className="text-white">real Docker containers</span>. No
                10-second timeouts. No cold starts.
              </p>
              <div className="mt-7 flex flex-wrap gap-2">
                {['WebSockets', 'Celery workers', 'AI models', 'Long-running tasks'].map((t) => (
                  <span
                    key={t}
                    className="rounded-full border border-dotted border-zinc-600 bg-white/[0.03] px-3 py-1 font-mono text-xs text-zinc-300"
                  >
                    {t}
                  </span>
                ))}
              </div>
            </Reveal>
            <Reveal delay={0.12}>
              <PythonCodePanel />
            </Reveal>
          </div>
        </div>
      </section>

      {/* ============ AI Studio teaser ============ */}
      <section id="studio" className="dot-rule py-20 sm:py-28">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <Reveal>
            <div className="relative overflow-hidden rounded-3xl border border-white/10 bg-gradient-to-b from-white/[0.05] to-transparent p-6 text-center sm:p-16">
              <div className="pointer-events-none absolute -top-24 left-1/2 h-56 w-[600px] -translate-x-1/2 rounded-full bg-white/[0.07] blur-[110px]" />
              <div className="relative">
                <span className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/5 px-3.5 py-1.5 text-xs text-zinc-200">
                  <Bot className="h-3.5 w-3.5" />
                  Blockhost Studio — AI app generation, deployed on Blockhost
                </span>
                <h2 className="mx-auto mt-6 max-w-3xl text-4xl font-bold tracking-tighter text-zinc-50 sm:text-5xl">
                  From prompt to production.
                </h2>
                <p className="mx-auto mt-5 max-w-2xl text-base leading-relaxed text-zinc-400">
                  Don&apos;t want to write the boilerplate? Open Blockhost Studio. Describe the app
                  you want in plain English, and our AI will generate the full-stack code and deploy
                  it directly to your cloud.
                </p>
                <div className="mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row">
                  <a
                    href="http://localhost:3000/"
                    className="cta-glow inline-flex items-center justify-center gap-2 rounded-xl bg-white px-6 py-3 text-sm font-semibold text-black transition-colors hover:bg-zinc-200"
                  >
                    <Zap className="h-4 w-4" />
                    Try the AI Studio
                  </a>
                  <span className="text-xs text-zinc-600">
                    Same account. Same credits. No setup.
                  </span>
                </div>
              </div>
            </div>
          </Reveal>
        </div>
      </section>

      {/* ============ Pricing ============ */}
      <section id="pricing" className="dot-rule py-20 sm:py-28">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <Reveal className="mx-auto max-w-2xl text-center">
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-zinc-500">Pricing</p>
            <h2 className="mt-3 text-4xl font-bold tracking-tighter text-zinc-50 sm:text-5xl">
              Pricing that scales with you.
            </h2>
            <p className="mt-4 text-base text-zinc-400">
              No surprise bills. No hidden egress fees. Flat, predictable pricing.
            </p>
          </Reveal>

          <div className="mx-auto mt-16 grid max-w-5xl grid-cols-1 gap-5 lg:grid-cols-3">
            {PLANS.map((t, i) => (
              <Reveal key={t.name} delay={i * 0.1}>
                <motion.div
                  whileHover={{ scale: 1.02 }}
                  transition={{ type: 'spring', stiffness: 300, damping: 22 }}
                  className={`relative flex h-full flex-col rounded-2xl border p-7 backdrop-blur-xl ${
                    t.featured
                      ? 'border-white/40 bg-white/[0.06] shadow-[0_0_70px_-18px_rgba(255,255,255,0.35)]'
                      : 'border-white/10 bg-white/5'
                  }`}
                >
                  {t.featured && (
                    <span className="absolute -top-3 left-7 rounded-full bg-white px-3 py-0.5 text-[11px] font-semibold text-black">
                      Most popular
                    </span>
                  )}
                  <div className="text-sm font-semibold text-zinc-100">{t.name}</div>
                  <div className="mt-3 flex items-baseline gap-1">
                    <span className="text-5xl font-bold tracking-tighter text-zinc-50">{t.price}</span>
                    {t.period && <span className="text-sm text-zinc-500">{t.period}</span>}
                  </div>
                  <p className="mt-3 text-sm text-zinc-400">{t.tagline}</p>
                  <a
                    href="http://localhost:8000/register"
                    className={`mt-6 inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold transition-colors ${
                      t.featured
                        ? 'cta-glow bg-white text-black hover:bg-zinc-200'
                        : 'border border-white/10 bg-white/5 text-zinc-100 hover:border-white/30 hover:text-white'
                    }`}
                  >
                    {t.cta}
                    <ArrowRight className="h-3.5 w-3.5" />
                  </a>
                  <ul className="mt-7 space-y-3">
                    {t.features.map((f) => (
                      <li key={f} className="flex gap-2.5 text-sm text-zinc-300">
                        <Check className="mt-0.5 h-4 w-4 shrink-0 text-white" />
                        <span className="leading-relaxed">{f}</span>
                      </li>
                    ))}
                  </ul>
                </motion.div>
              </Reveal>
            ))}
          </div>

          <Reveal delay={0.2} className="mt-12 text-center">
            <p className="inline-flex items-center gap-2 text-sm text-zinc-500">
              <Coins className="h-4 w-4 text-zinc-300" />
              Credits are shared across Blockhost Cloud, Blockhost Studio, and the Blockhost CLI — one balance, every product.
            </p>
          </Reveal>
        </div>
      </section>

      {/* ============ Final CTA ============ */}
      <section className="dot-rule py-20 sm:py-28">
        <div className="mx-auto max-w-6xl px-4 text-center sm:px-6">
          <Reveal>
            <BlockhostMark className="mx-auto h-12 w-12 brightness-125" />
            <h2 className="mt-8 text-4xl font-bold tracking-tighter text-zinc-50 sm:text-5xl">
              Ready to deploy your first app?
            </h2>
            <p className="mx-auto mt-4 max-w-xl text-base text-zinc-400">
              Push your code — or just describe it. Your containers are seconds away.
            </p>
            <div className="mt-9 flex flex-col items-center justify-center gap-3 sm:flex-row">
              <a
                href="http://localhost:8000/register"
                className="cta-glow inline-flex items-center justify-center gap-2 rounded-xl bg-white px-7 py-3.5 text-sm font-semibold text-black transition-colors hover:bg-zinc-200"
              >
                Get Started
                <ArrowRight className="h-4 w-4" />
              </a>
              <a
                href="https://github.com/seems/blockhost-cli"
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center justify-center gap-2 rounded-xl border border-white/10 bg-white/5 px-7 py-3.5 text-sm font-medium text-zinc-200 backdrop-blur transition-colors hover:border-white/25"
              >
                <Terminal className="h-4 w-4" />
                Install Blockhost CLI
              </a>
            </div>
            <p className="mt-6 inline-flex items-center gap-1.5 text-xs text-zinc-600">
              <Lock className="h-3 w-3" /> Your keys stay in your browser. Secrets scrubbed from every stream.
            </p>
          </Reveal>
        </div>
      </section>

      <Footer />
    </div>
  );
}
