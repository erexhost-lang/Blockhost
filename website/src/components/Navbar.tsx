'use client';

import React, { useState, useEffect } from 'react';
import Link from 'next/link';
import { Menu, X, Coins, LogOut, LayoutDashboard, Volume2, VolumeX, Sparkles } from 'lucide-react';
import { getToken, getUser, clearAuth, User } from '@/lib/api';
import { sounds } from '@/lib/audio';

export function BlockhostMark({ className = 'h-5 w-5' }: { className?: string }) {
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src="/leaf-logo.svg"
      alt="Blockhost"
      className={`${className} object-contain transition-transform duration-300 hover:rotate-6 hover:scale-105`}
      draggable={false}
    />
  );
}

const LINKS = [
  { href: '#lifecycle', label: 'Architecture' },
  { href: '#features', label: 'Features' },
  { href: '#python', label: 'Python & WebSockets' },
  { href: '#calculator', label: 'Savings' },
  { href: '#pricing', label: 'Pricing' },
];

export default function Navbar() {
  const [open, setOpen] = useState(false);
  const [currentUser, setCurrentUser] = useState<User | null>(null);
  const [isMuted, setIsMuted] = useState(true);

  useEffect(() => {
    const token = getToken();
    const user = getUser();
    if (token && user) {
      setCurrentUser(user);
    }
    setIsMuted(sounds.getMuted());
  }, []);

  const handleLogout = () => {
    clearAuth();
    setCurrentUser(null);
    window.location.href = '/';
  };

  const toggleSound = () => {
    const nextMuted = sounds.toggleMute();
    setIsMuted(nextMuted);
  };

  return (
    <nav className="sticky top-0 z-50 border-b border-white/10 bg-black/80 backdrop-blur-2xl">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
        {/* Brand Logo */}
        <Link
          href="/"
          onClick={() => sounds.playClick(600, 0.02)}
          className="group flex items-center gap-3"
        >
          <div className="relative flex items-center justify-center">
            <div className="absolute -inset-1 rounded-full bg-emerald-500/20 blur-sm opacity-0 group-hover:opacity-100 transition-opacity" />
            <BlockhostMark className="h-7 w-7 brightness-125 relative" />
          </div>
          <span className="text-base font-bold tracking-tight text-white flex items-center gap-1.5">
            Blockhost
            <span className="rounded-full bg-emerald-500/15 border border-emerald-500/30 px-1.5 py-0.2 text-[9px] font-mono font-medium text-emerald-300">
              Cloud
            </span>
          </span>
        </Link>

        {/* Desktop Links */}
        <div className="hidden items-center gap-1 lg:flex">
          {LINKS.map((l) => (
            <a
              key={l.href}
              href={l.href}
              onClick={() => sounds.playClick(800, 0.015)}
              className="rounded-lg px-3 py-1.5 text-xs font-medium text-zinc-400 transition-colors hover:text-white hover:bg-white/5"
            >
              {l.label}
            </a>
          ))}
          <a
            href="https://github.com/seems/blockhost-cli"
            target="_blank"
            rel="noreferrer"
            className="rounded-lg px-3 py-1.5 text-xs font-mono text-zinc-500 transition-colors hover:text-zinc-300"
          >
            CLI ↗
          </a>
        </div>

        {/* Right CTA / Session Controls */}
        <div className="hidden items-center gap-3 sm:flex">
          {/* Subtle sound toggle button */}
          <button
            onClick={toggleSound}
            className="p-2 rounded-lg border border-white/5 bg-white/[0.02] text-zinc-400 hover:text-white hover:border-white/20 transition-all"
            title={isMuted ? 'Enable micro-haptic sound effects' : 'Mute sound effects'}
            aria-label="Toggle sound"
          >
            {isMuted ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4 text-emerald-400" />}
          </button>

          {currentUser ? (
            <>
              <Link
                href="/dashboard"
                className="flex items-center gap-1.5 rounded-full border border-amber-500/25 bg-amber-500/10 px-3 py-1 text-xs text-amber-300 font-mono hover:bg-amber-500/20 transition-all"
              >
                <Coins className="h-3.5 w-3.5 text-amber-400" />
                <span>{currentUser.blockcoin_balance?.toLocaleString() ?? 0} credits</span>
              </Link>

              <Link
                href="/dashboard"
                className="cta-glow flex items-center gap-1.5 rounded-xl bg-white px-4 py-2 text-xs font-semibold text-black transition-all hover:bg-zinc-200"
              >
                <LayoutDashboard className="h-3.5 w-3.5" />
                Console
              </Link>

              <button
                onClick={handleLogout}
                className="rounded-lg p-2 text-zinc-400 hover:text-rose-400 transition-colors"
                title="Log out"
              >
                <LogOut className="h-4 w-4" />
              </button>
            </>
          ) : (
            <>
              <Link
                href="/login"
                onClick={() => sounds.playClick()}
                className="rounded-xl border border-white/10 px-4 py-2 text-xs font-medium text-zinc-300 transition-colors hover:border-white/25 hover:text-white"
              >
                Log In
              </Link>
              <Link
                href="/register"
                onClick={() => sounds.playClick()}
                className="cta-glow rounded-xl bg-white px-4 py-2 text-xs font-semibold text-black transition-all hover:bg-emerald-50 hover:shadow-[0_0_25px_rgba(52,211,153,0.4)]"
              >
                Sign Up Free
              </Link>
            </>
          )}
        </div>

        {/* Mobile menu toggle */}
        <button
          className="rounded-lg p-2 text-zinc-400 hover:text-white lg:hidden"
          onClick={() => setOpen((v) => !v)}
          aria-label="Toggle navigation menu"
        >
          {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {/* Mobile Drawer */}
      {open && (
        <div className="border-t border-white/10 px-4 py-4 lg:hidden space-y-2 bg-black/95 backdrop-blur-2xl">
          {LINKS.map((l) => (
            <a
              key={l.href}
              href={l.href}
              onClick={() => setOpen(false)}
              className="block rounded-lg px-3 py-2 text-sm text-zinc-300 hover:bg-white/10"
            >
              {l.label}
            </a>
          ))}
          <div className="pt-2 border-t border-white/10 space-y-2">
            {currentUser ? (
              <>
                <Link
                  href="/dashboard"
                  onClick={() => setOpen(false)}
                  className="block rounded-lg px-3 py-2 text-sm text-white bg-white/10"
                >
                  Console ({currentUser.blockcoin_balance?.toLocaleString() ?? 0} credits)
                </Link>
                <button
                  onClick={handleLogout}
                  className="block w-full text-left rounded-lg px-3 py-2 text-sm text-rose-400 hover:bg-white/5"
                >
                  Log Out
                </button>
              </>
            ) : (
              <>
                <Link
                  href="/login"
                  onClick={() => setOpen(false)}
                  className="block rounded-lg px-3 py-2 text-sm text-zinc-300 hover:bg-white/5"
                >
                  Log In
                </Link>
                <Link
                  href="/register"
                  onClick={() => setOpen(false)}
                  className="block rounded-lg px-3 py-2 text-sm text-center font-semibold text-black bg-white"
                >
                  Sign Up Free
                </Link>
              </>
            )}
          </div>
        </div>
      )}
    </nav>
  );
}
