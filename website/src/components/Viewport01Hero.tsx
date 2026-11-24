'use client';

import React, { useState } from 'react';
import Link from 'next/link';

export default function Viewport01Hero() {
  const [copiedCmd, setCopiedCmd] = useState<string | null>(null);
  const [cmdFlavor, setCmdFlavor] = useState<'curl' | 'pip'>('curl');

  const cliCommand =
    cmdFlavor === 'curl'
      ? 'curl -fsSL https://blockhost.app/install.sh | sh'
      : 'pip install blockhost-cli';

  const copyCommand = (cmd: string) => {
    navigator.clipboard.writeText(cmd);
    setCopiedCmd(cmd);
    setTimeout(() => setCopiedCmd(null), 2000);
  };

  return (
    <section className="relative min-h-[92vh] flex flex-col justify-between pt-24 pb-14 px-5 sm:px-10 border-b-hairline z-20">
      {/* Top Header Eyebrow */}
      <div className="w-full flex flex-wrap items-center justify-between border-b border-hairline pb-4 pt-2 gap-2">
        <div className="hud-micro text-foreground font-semibold flex items-center gap-2">
          <span className="w-1.5 h-1.5 bg-vermilion inline-block" />
          <span>AUTONOMOUS CLOUD INFRASTRUCTURE // SYS.2026</span>
        </div>
        <div className="hud-micro text-muted flex items-center gap-4">
          <span className="text-vermilion">14,892 DEPLOYMENTS ACTIVE</span>
          <span className="hidden sm:inline-block">LIVE BARE-METAL TELEMETRY</span>
        </div>
      </div>

      {/* Hero Headline Content */}
      <div className="my-auto py-12">
        <div className="hud-micro text-vermilion mb-4 flex items-center gap-2">
          <span className="w-1.5 h-1.5 bg-vermilion inline-block" />
          <span>BLOCKHOST CLOUD // AGENCY APP HOSTING</span>
        </div>

        <h1 className="giant-display text-foreground max-w-7xl">
          BUILD. DEPLOY. OPERATE.
        </h1>

        <div className="mt-4 flex flex-col lg:flex-row lg:items-end justify-between gap-8">
          <p className="max-w-xl text-base sm:text-lg text-muted font-mono leading-relaxed">
            A hosted developer platform for deploying web apps. Build with BlockHost Studio, deploy with Tiaga,
            and manage apps and VPS from one BlockHost account.
          </p>

          {/* Two Immediate Actions Above The Fold */}
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3 shrink-0">
            {/* Primary Action 1 */}
            <a
              href="http://localhost:3000/"
              target="_blank"
              rel="noreferrer"
              className="btn-brutalist-vermilion px-6 py-3.5 text-xs font-bold text-center"
            >
              [ OPEN STUDIO — FREE ]
            </a>

            {/* Primary Action 2: Copyable CLI command */}
            <div className="flex items-center border border-hairline bg-[#0E0E0E] px-3 py-2 text-xs font-mono">
              <div className="flex items-center gap-2 mr-3">
                <span className="text-vermilion font-bold">$</span>
                <span className="text-foreground font-semibold select-all text-[11px] sm:text-xs">
                  {cliCommand}
                </span>
              </div>

              <div className="flex items-center gap-1.5 border-l border-hairline pl-3">
                <button
                  onClick={() => setCmdFlavor(cmdFlavor === 'curl' ? 'pip' : 'curl')}
                  className="hud-micro text-muted hover:text-foreground text-[9px] mr-1"
                  title="Toggle between curl and pip"
                >
                  [{cmdFlavor.toUpperCase()}]
                </button>
                <button
                  onClick={() => copyCommand(cliCommand)}
                  className="btn-brutalist px-2 py-1 text-[10px] font-bold"
                >
                  {copiedCmd === cliCommand ? '[ COPIED ]' : '[ COPY ]'}
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Sub-strip: Quick Proof Points */}
      <div className="w-full border-t border-hairline pt-6 flex flex-wrap items-center justify-between gap-4 hud-micro text-muted">
        <div className="flex items-center gap-2">
          <span className="text-foreground font-bold">ZERO DEVOPS</span>
          <span>·</span>
          <span>NO YAML ARCHAEOLOGY</span>
          <span>·</span>
          <span>GVISOR HYPERVISOR MICROVMS</span>
        </div>
        <div className="flex items-center gap-4">
          <Link href="/pricing" className="text-foreground hover:text-vermilion transition-colors">
            [ VIEW DUAL-TRACK PRICING → ]
          </Link>
          <Link href="/docs" className="text-muted hover:text-foreground transition-colors">
            [ CLI DOCUMENTATION → ]
          </Link>
        </div>
      </div>
    </section>
  );
}
