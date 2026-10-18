'use client';

import React from 'react';
import Link from 'next/link';

export default function BrutalistFooter() {
  return (
    <footer className="relative z-20 bg-[#060606] border-t border-hairline px-5 sm:px-10 py-16">
      {/* Giant Bleed Footer Headline */}
      <div className="border-b border-hairline pb-12 mb-14 overflow-hidden">
        <div className="hud-micro text-vermilion mb-2 flex items-center gap-2">
          <span className="w-1.5 h-1.5 bg-vermilion inline-block" />
          <span>BARE-METAL CLOUD VELOCITY</span>
        </div>
        <div className="giant-display text-foreground whitespace-nowrap text-3xl sm:text-7xl lg:text-[7rem] leading-none tracking-tight">
          DEPLOY IN 4 SECONDS
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-4 gap-10 border-b border-hairline pb-12">
        {/* Brand Col */}
        <div className="md:col-span-1">
          <div className="hud-micro text-foreground font-bold flex items-center gap-2">
            <span className="w-2 h-2 bg-vermilion inline-block" />
            <span>BLOCKHOST // AUTONOMOUS CLOUD</span>
          </div>
          <p className="hud-micro text-muted text-[10px] mt-3 leading-relaxed normal-case">
            The vertically integrated AI cloud platform. Build in Studio or our BYOK Terminal CLI.
            Zero-DevOps deployment, self-healing containers, and bare-metal velocity.
          </p>
        </div>

        {/* Column 2: Product */}
        <div>
          <div className="hud-micro text-vermilion font-bold mb-3">// PRODUCT</div>
          <ul className="space-y-2 hud-micro">
            <li>
              <a href="http://localhost:3000/" target="_blank" rel="noreferrer" className="text-muted hover:text-foreground transition-colors">
                Studio (Web IDE) ↗
              </a>
            </li>
            <li>
              <Link href="/docs" className="text-muted hover:text-foreground transition-colors">
                CLI (`bh deploy`)
              </Link>
            </li>
            <li>
              <Link href="/pricing" className="text-muted hover:text-foreground transition-colors">
                Managed AI VPS
              </Link>
            </li>
            <li>
              <a href="#loop" className="text-muted hover:text-foreground transition-colors">
                AutoHealer Daemon
              </a>
            </li>
          </ul>
        </div>

        {/* Column 3: Resources */}
        <div>
          <div className="hud-micro text-vermilion font-bold mb-3">// RESOURCES</div>
          <ul className="space-y-2 hud-micro">
            <li>
              <Link href="/docs" className="text-muted hover:text-foreground transition-colors">
                Documentation
              </Link>
            </li>
            <li>
              <Link href="/docs#toml-spec" className="text-muted hover:text-foreground transition-colors">
                `blockhost.toml` Spec
              </Link>
            </li>
            <li>
              <Link href="/status" className="text-muted hover:text-foreground transition-colors">
                System Status (99.99%)
              </Link>
            </li>
            <li>
              <Link href="/pricing" className="text-muted hover:text-foreground transition-colors">
                Pricing &amp; Specs Calculator
              </Link>
            </li>
          </ul>
        </div>

        {/* Column 4: Legal & Policies */}
        <div>
          <div className="hud-micro text-vermilion font-bold mb-3">// LEGAL &amp; POLICIES</div>
          <ul className="space-y-2 hud-micro text-muted">
            <li>
              <Link href="/docs#terms" className="hover:text-foreground transition-colors">
                Terms of Service
              </Link>
            </li>
            <li>
              <Link href="/docs#privacy" className="hover:text-foreground transition-colors">
                Privacy Policy
              </Link>
            </li>
            <li>
              <Link href="/docs#aup" className="hover:text-foreground transition-colors">
                Acceptable Use Policy (AUP)
              </Link>
            </li>
            <li>
              <Link href="/status#security" className="hover:text-foreground transition-colors">
                gVisor Security Architecture
              </Link>
            </li>
          </ul>
        </div>
      </div>

      {/* Bottom Sub-bar */}
      <div className="mt-8 flex flex-col sm:flex-row items-center justify-between gap-4 hud-micro text-muted">
        <div>
          SPECIFICATION: EDITORIAL BRUTALISM // REVISION: 2026.4
        </div>
        <div className="flex items-center gap-4">
          <span className="text-vermilion">ALL CLUSTERS OPERATIONAL</span>
          <span>©2026 BLOCKHOST INC.</span>
        </div>
      </div>
    </footer>
  );
}
