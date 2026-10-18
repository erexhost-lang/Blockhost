'use client';

import React, { useState } from 'react';
import Link from 'next/link';

const TOML_SPEC = `[service]
name = "fastapi-core"
runtime = "python:3.12"
entrypoint = "uvicorn main:app --host 0.0.0.0 --port 8000"
internal_port = 8000

[scaling]
min_replicas = 0
max_replicas = 5
idle_sleep_minutes = 15     # WakeProxy scale-to-zero when zero traffic
wake_latency_ms = 400

[resources]
cpu_cores = 1.0
memory_limit = "2GB"
storage_nvme = "10GB"

[database]
attach = ["postgres_main", "redis_queue"]
auto_migration = true
migration_command = "alembic upgrade head"
atomic_guard_snapshot = true # Takes pg_dump before applying schema changes

[autohealer]
enabled = true
intercept_panic = true
recovery_sla_ms = 14
notify_slack = true`;

const PYTHON_SAMPLE = `from fastapi import FastAPI, WebSocket
import asyncio

app = FastAPI(title="Blockhost Continuous Microservice")

@app.get("/")
def health():
    return {"status": "nominal", "enclave": "gvisor", "wake_ms": 38}

@app.websocket("/ws")
async def live_stream(ws: WebSocket):
    await ws.accept()
    # Unlike serverless, BlockHost never severs WebSockets after 10 seconds
    while True:
        await asyncio.sleep(1)
        await ws.send_json({"heartbeat": "active", "timeout_risk": "0.00%"})`;

export default function DocsPage() {
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const handleCopy = (text: string, id: string) => {
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  return (
    <div className="min-h-screen bg-[#060606] text-[#F3F3EF] font-mono selection:bg-[#E63900] selection:text-[#F3F3EF] flex flex-col justify-between">
      {/* Header */}
      <header className="sticky top-0 z-40 border-b border-hairline bg-[#060606]/95 backdrop-blur-md px-5 sm:px-10 py-4 flex items-center justify-between">
        <Link href="/" className="hud-micro text-foreground font-bold flex items-center gap-2 hover:text-vermilion transition-colors">
          <span className="w-2 h-2 bg-vermilion inline-block" />
          <span>BLOCKHOST // DOCUMENTATION SPECIFICATION</span>
        </Link>

        <div className="flex items-center gap-4">
          <Link href="/pricing" className="hud-micro text-muted hover:text-foreground transition-colors">
            [ PRICING ]
          </Link>
          <Link href="/status" className="hud-micro text-muted hover:text-foreground transition-colors">
            [ STATUS ]
          </Link>
          <Link href="/login" className="hud-micro text-foreground hover:text-vermilion transition-colors border border-hairline px-3 py-1">
            [ LOG IN ]
          </Link>
          <Link href="/register" className="hud-micro text-background bg-foreground hover:bg-vermilion hover:text-foreground transition-colors px-3 py-1 font-bold">
            [ SIGN UP FREE ]
          </Link>
        </div>
      </header>

      {/* Docs Body: Sidebar + Main Content */}
      <div className="max-w-7xl w-full mx-auto px-5 sm:px-10 py-12 grid grid-cols-1 lg:grid-cols-12 gap-10">
        {/* Left Sticky Sidebar */}
        <aside className="lg:col-span-3 space-y-6">
          <div className="border border-hairline bg-[#0E0E0E] p-5 space-y-4 sticky top-24">
            <div className="hud-micro text-vermilion font-bold">// MANUAL SECTIONS</div>
            <nav className="space-y-2 hud-micro">
              <a href="#quickstart" className="block text-foreground hover:text-vermilion transition-colors">
                01. CLI Quickstart &amp; Install
              </a>
              <a href="#toml-spec" className="block text-muted hover:text-foreground transition-colors">
                02. blockhost.toml Spec
              </a>
              <a href="#autohealer" className="block text-muted hover:text-foreground transition-colors">
                03. AutoHealer Daemon
              </a>
              <a href="#byok" className="block text-muted hover:text-foreground transition-colors">
                04. BYOK AI Key Setup
              </a>
              <a href="#vps" className="block text-muted hover:text-foreground transition-colors">
                05. Managed AI VPS &amp; SSH
              </a>
              <a href="#aup" className="block text-muted hover:text-foreground transition-colors">
                06. Acceptable Use Policy
              </a>
            </nav>
          </div>
        </aside>

        {/* Right Main Documentation Content */}
        <main className="lg:col-span-9 space-y-16">
          {/* Section 01: CLI Quickstart */}
          <section id="quickstart" className="border-b border-hairline pb-12 space-y-5">
            <div className="hud-micro text-vermilion font-bold">// 01. CLI INSTALLATION &amp; DEPLOYMENT</div>
            <h2 className="font-display font-bold text-3xl text-foreground uppercase tracking-tight">
              CLI Quickstart
            </h2>
            <p className="hud-micro text-muted normal-case text-xs leading-relaxed">
              The BlockHost CLI (`bh`) is a single compiled binary micro-agent for instant terminal deploy,
              local container mirroring, and secret scrubbing.
            </p>

            <div className="border border-hairline bg-black p-4 space-y-2">
              <div className="flex items-center justify-between hud-micro text-muted">
                <span>INSTALL VIA SHELL // LINUX &amp; MACOS</span>
                <button
                  onClick={() => handleCopy('curl -fsSL https://blockhost.app/install.sh | sh', 'c1')}
                  className="hud-micro text-foreground hover:text-vermilion"
                >
                  {copiedId === 'c1' ? '[ COPIED ]' : '[ COPY ]'}
                </button>
              </div>
              <pre className="text-xs text-foreground font-mono">$ curl -fsSL https://blockhost.app/install.sh | sh</pre>
            </div>

            <div className="border border-hairline bg-black p-4 space-y-2">
              <div className="flex items-center justify-between hud-micro text-muted">
                <span>INSTALL VIA PYTHON PACKAGE MANAGER (PIP)</span>
                <button
                  onClick={() => handleCopy('pip install blockhost-cli', 'c2')}
                  className="hud-micro text-foreground hover:text-vermilion"
                >
                  {copiedId === 'c2' ? '[ COPIED ]' : '[ COPY ]'}
                </button>
              </div>
              <pre className="text-xs text-foreground font-mono">$ pip install blockhost-cli</pre>
            </div>

            <div className="border border-hairline bg-[#0E0E0E] p-5 space-y-3">
              <div className="hud-micro text-foreground font-bold">DEPLOYING YOUR REPOSITORY:</div>
              <pre className="text-xs text-muted font-mono leading-relaxed">
                $ cd your-project{'\n'}
                $ bh login           # Opens browser authorization{'\n'}
                $ bh deploy          # Scans workspace, compiles gVisor microVM, returns live URL
              </pre>
            </div>
          </section>

          {/* Section 02: blockhost.toml Specification */}
          <section id="toml-spec" className="border-b border-hairline pb-12 space-y-5">
            <div className="hud-micro text-vermilion font-bold">// 02. DECLARATIVE RUNTIME SPECIFICATION</div>
            <h2 className="font-display font-bold text-3xl text-foreground uppercase tracking-tight">
              `blockhost.toml` Spec
            </h2>
            <p className="hud-micro text-muted normal-case text-xs leading-relaxed">
              Place a `blockhost.toml` in your repository root to configure autonomous scaling,
              WakeProxy sleep parameters, atomic database migrations, and AutoHealer rules.
            </p>

            <div className="border border-hairline bg-black p-5 space-y-2">
              <div className="flex items-center justify-between hud-micro text-muted border-b border-hairline pb-2 mb-2">
                <span>CONFIG SPEC // blockhost.toml</span>
                <button
                  onClick={() => handleCopy(TOML_SPEC, 'c3')}
                  className="hud-micro text-foreground hover:text-vermilion"
                >
                  {copiedId === 'c3' ? '[ COPIED TOML ]' : '[ COPY TOML ]'}
                </button>
              </div>
              <pre className="text-xs text-muted leading-relaxed overflow-x-auto">
                <code>{TOML_SPEC}</code>
              </pre>
            </div>
          </section>

          {/* Section 03: AutoHealer Architecture */}
          <section id="autohealer" className="border-b border-hairline pb-12 space-y-5">
            <div className="hud-micro text-vermilion font-bold">// 03. HYPERVISOR CRASH RECOVERY</div>
            <h2 className="font-display font-bold text-3xl text-foreground uppercase tracking-tight">
              AutoHealer Daemon
            </h2>
            <p className="hud-micro text-muted normal-case text-xs leading-relaxed">
              AutoHealer runs outside guest OS memory. When an unhandled exception or 500 status loop occurs,
              the daemon captures a memory dump, hot-patches from a verified snapshot in 14ms, and prepares an AI fix.
            </p>

            <div className="border border-hairline bg-[#0E0E0E] p-5 space-y-3">
              <div className="hud-micro text-foreground font-bold">RECOVERY VERIFICATION COMMAND:</div>
              <pre className="text-xs text-muted font-mono leading-relaxed">
                $ bh autohealer --status{'\n'}
                $ bh autohealer --test-panic     # Simulates SIGSEGV to verify 14ms recovery
              </pre>
            </div>
          </section>

          {/* Section 04: BYOK Key Setup */}
          <section id="byok" className="border-b border-hairline pb-12 space-y-5">
            <div className="hud-micro text-vermilion font-bold">// 04. BRING YOUR OWN KEYS</div>
            <h2 className="font-display font-bold text-3xl text-foreground uppercase tracking-tight">
              BYOK AI Key Setup
            </h2>
            <p className="hud-micro text-muted normal-case text-xs leading-relaxed">
              We charge zero markup on tokens. Configure your Anthropic, OpenAI, or OpenRouter keys locally:
            </p>
            <div className="border border-hairline bg-black p-4 text-xs font-mono text-muted space-y-1">
              <div>$ bh config set anthropic_api_key sk-ant-...</div>
              <div>$ bh config set openrouter_api_key sk-or-...</div>
              <div>$ bh config set gemini_api_key AIzaSy...</div>
            </div>
          </section>

          {/* Section 05: Acceptable Use Policy */}
          <section id="aup" className="space-y-5">
            <div className="hud-micro text-vermilion font-bold">// 05. COMPLIANCE &amp; LEGAL</div>
            <h2 className="font-display font-bold text-3xl text-foreground uppercase tracking-tight">
              Acceptable Use Policy (AUP)
            </h2>
            <div className="border border-hairline bg-[#0E0E0E] p-6 space-y-3 hud-micro text-muted normal-case text-xs leading-relaxed">
              <p>
                BlockHost maintains strict egress monitoring to safeguard our AMD EPYC bare-metal IP reputation.
                The following workloads are permanently forbidden and subject to instant automated node termination:
              </p>
              <ul className="list-disc pl-5 space-y-1 text-foreground">
                <li>Cryptocurrency mining (Proof of Work or background hashing).</li>
                <li>Outbound DDoS amplification or port probing.</li>
                <li>Phishing proxies, malware hosting, or spam relays.</li>
              </ul>
              <p className="pt-2 text-[10px]">
                Valid SaaS backends, autonomous AI agents, persistent WebSocket servers, and managed databases are 100% permitted.
              </p>
            </div>
          </section>
        </main>
      </div>

      {/* Footer */}
      <footer className="border-t border-hairline px-5 sm:px-10 py-8 hud-micro text-muted flex flex-col sm:flex-row items-center justify-between gap-4">
        <div>BLOCKHOST INC. // SPEC.DOCUMENTATION // BARE-METAL MANUAL</div>
        <Link href="/" className="hover:text-foreground transition-colors">
          [ ← RETURN TO OFFICE DIRECTORY ]
        </Link>
      </footer>
    </div>
  );
}
