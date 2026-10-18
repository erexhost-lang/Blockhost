'use client';

import React from 'react';

export default function Viewport02Manifesto() {
  return (
    <section id="manifesto" className="relative min-h-[90vh] py-24 px-5 sm:px-10 border-b-hairline z-20 bg-[#060606]/90 backdrop-blur-sm">
      {/* Section Eyebrow Bar */}
      <div className="w-full flex items-center justify-between border-b border-hairline pb-4 mb-14">
        <div className="hud-micro text-foreground font-semibold flex items-center gap-2">
          <span className="w-1.5 h-1.5 bg-vermilion inline-block" />
          <span>VIEWPORT 02 // THE MANIFESTO &amp; THE ARCHITECTURAL PROBLEM</span>
        </div>
        <div className="hud-micro text-muted">
          DOC.REF: BH-MANIFESTO-2026 // CLOSED LOOP
        </div>
      </div>

      {/* Main Brutalist Statement */}
      <div className="max-w-6xl">
        <p className="hud-micro text-vermilion mb-4 tracking-[0.16em]">
          // THE CORE THESIS
        </p>
        <blockquote className="font-display font-bold text-foreground text-3xl sm:text-5xl lg:text-[4.2rem] leading-[0.98] tracking-tight uppercase">
          &ldquo;STOP DUCT-TAPING FOUR PLATFORMS TOGETHER. WE UNIFIED THE BROWSER STUDIO, THE TERMINAL CODING AGENT, AND SELF-HEALING LINUX COMPUTE INTO ONE CLOSED LOOP.&rdquo;
        </blockquote>
      </div>

      {/* The 3-Column Contrast Strip */}
      <div className="mt-16 pt-10 border-t border-hairline">
        <div className="hud-micro text-muted mb-6 flex items-center justify-between">
          <span>// THE 3-COLUMN CONTRAST STRIP</span>
          <span className="text-foreground">HOW WE REPLACE FRAGMENTED STACKS</span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 border border-hairline divide-y md:divide-y-0 md:divide-x divide-hairline bg-[#0A0A0A]">
          {/* Contrast 01: vs Lovable / Bolt */}
          <div className="p-6 sm:p-8 space-y-3">
            <div className="hud-micro text-vermilion font-bold">
              CONTRAST 01 // VS. LOVABLE / BOLT
            </div>
            <h3 className="font-display font-bold text-xl text-foreground uppercase">
              They choke on real backends.
            </h3>
            <p className="hud-micro text-muted normal-case font-mono text-xs leading-relaxed">
              Browser toy generators die when you need raw Celery background queues, persistent WebSockets, or heavy PyTorch models.
              Blockhost provisions real Docker containers with persistent PostgreSQL 16, Redis, and raw TCP/UDP networking.
            </p>
          </div>

          {/* Contrast 02: vs Cursor + Railway */}
          <div className="p-6 sm:p-8 space-y-3 bg-white/[0.01]">
            <div className="hud-micro text-vermilion font-bold">
              CONTRAST 02 // VS. CURSOR + RAILWAY
            </div>
            <h3 className="font-display font-bold text-xl text-foreground uppercase">
              They don&apos;t talk to production.
            </h3>
            <p className="hud-micro text-muted normal-case font-mono text-xs leading-relaxed">
              Coding editors don&apos;t know what happened to your live server. When production crashes at 2 AM, Railway just logs a 500 error.
              Our CLI and AutoHealer daemon know your live hypervisor memory, capture tracebacks, and hot-patch crashes in 14ms.
            </p>
          </div>

          {/* Contrast 03: vs Hostinger VPS */}
          <div className="p-6 sm:p-8 space-y-3">
            <div className="hud-micro text-vermilion font-bold">
              CONTRAST 03 // VS. HOSTINGER VPS
            </div>
            <h3 className="font-display font-bold text-xl text-foreground uppercase">
              They hike renewals by 200%.
            </h3>
            <p className="hud-micro text-muted normal-case font-mono text-xs leading-relaxed">
              Legacy VPS hosts dump you into an unconfigured Ubuntu terminal, lack automated SSL/firewalls, and shock you with renewal markups.
              We give you a pre-wired AI agent inside every bare-metal VPS at flat, month-to-month pricing with zero renewal traps.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
