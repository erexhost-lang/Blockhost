'use client';

import React, { useState } from 'react';
import Link from 'next/link';
import confetti from 'canvas-confetti';
import { ArrowRight, Terminal, Copy, Check, Shield, Sparkles } from 'lucide-react';
import { sounds } from '@/lib/audio';
import { BlockhostMark } from './Navbar';

export default function FinalCTA() {
  const [copied, setCopied] = useState(false);
  const installCmd = 'curl -fsSL https://get.blockhost.io | sh';

  const handleCopyCmd = () => {
    navigator.clipboard.writeText(installCmd);
    setCopied(true);
    sounds.playChime();

    // Trigger elegant emerald leaf confetti burst
    confetti({
      particleCount: 50,
      spread: 70,
      origin: { y: 0.8 },
      colors: ['#10b981', '#34d399', '#6ee7b7', '#059669', '#ffffff'],
    });

    setTimeout(() => setCopied(false), 2200);
  };

  return (
    <section className="relative py-28 sm:py-36 dot-rule overflow-hidden">
      {/* Cinematic Glowing Portal */}
      <div className="pointer-events-none absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 h-[500px] w-[900px] rounded-full bg-gradient-to-b from-emerald-500/20 via-teal-500/10 to-transparent blur-[160px]" />

      <div className="relative mx-auto max-w-4xl px-4 sm:px-6 text-center">
        {/* Floating Brand Mark */}
        <div className="inline-flex p-3 rounded-3xl border border-emerald-500/30 bg-emerald-950/30 backdrop-blur-xl shadow-[0_0_40px_rgba(16,185,129,0.3)] mb-8">
          <BlockhostMark className="h-12 w-12 brightness-125" />
        </div>

        <h2 className="text-3xl sm:text-6xl font-extrabold tracking-tight text-zinc-50 leading-[1.05]">
          Ready to deploy your first container?
        </h2>

        <p className="mx-auto mt-6 max-w-xl text-base sm:text-lg leading-relaxed text-zinc-400">
          Push your code or describe it to Blockhost Studio. Your containers are seconds away from going live.
        </p>

        {/* Action Group */}
        <div className="mt-10 flex flex-col sm:flex-row items-center justify-center gap-4">
          <Link
            href="/register"
            onClick={() => sounds.playClick()}
            className="group inline-flex w-full sm:w-auto items-center justify-center gap-2.5 rounded-xl bg-white px-8 py-4 text-sm font-semibold text-black transition-all hover:bg-emerald-50 hover:shadow-[0_0_35px_rgba(52,211,153,0.5)]"
          >
            <span>Start Free Deployment</span>
            <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
          </Link>

          {/* Copy CLI curl command button */}
          <button
            onClick={handleCopyCmd}
            className="inline-flex w-full sm:w-auto items-center justify-center gap-2.5 rounded-xl border border-white/10 bg-white/5 px-6 py-4 text-xs sm:text-sm font-mono text-zinc-300 backdrop-blur-xl transition-all hover:border-emerald-500/40 hover:bg-white/10 hover:text-white"
          >
            <Terminal className="h-4 w-4 text-emerald-400" />
            <span>{installCmd}</span>
            {copied ? (
              <Check className="h-4 w-4 text-emerald-400 ml-1" />
            ) : (
              <Copy className="h-4 w-4 text-zinc-500 ml-1" />
            )}
          </button>
        </div>

        {/* Security / Privacy Guarantee */}
        <div className="mt-10 flex items-center justify-center gap-2 text-xs font-mono text-zinc-500">
          <Shield className="h-3.5 w-3.5 text-emerald-400" />
          <span>Zero key logging · Ephemeral gVisor memory · Instant free tier</span>
        </div>
      </div>
    </section>
  );
}
