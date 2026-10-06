'use client';

import React, { useState, useEffect } from 'react';
import Link from 'next/link';
import { Menu, X, Coins, LogOut, LayoutDashboard } from 'lucide-react';
import { getToken, getUser, clearAuth, User } from '@/lib/api';

export function BlockhostMark({ className = 'h-5 w-5' }: { className?: string }) {
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src="/leaf-logo.svg"
      alt="Blockhost"
      className={`${className} object-contain`}
      draggable={false}
    />
  );
}

const LINKS = [
  { href: '#features', label: 'Features' },
  { href: '#python', label: 'Python' },
  { href: '#studio', label: 'AI Studio' },
  { href: '#pricing', label: 'Pricing' },
];

export default function Navbar() {
  const [open, setOpen] = useState(false);
  const [currentUser, setCurrentUser] = useState<User | null>(null);

  useEffect(() => {
    const token = getToken();
    const user = getUser();
    if (token && user) {
      setCurrentUser(user);
    }
  }, []);

  const handleLogout = () => {
    clearAuth();
    setCurrentUser(null);
    window.location.href = '/';
  };

  return (
    <nav className="sticky top-0 z-50 border-b border-zinc-900 bg-black/80 backdrop-blur-xl">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-4 sm:px-6">
        <Link href="/" className="flex items-center gap-2.5">
          <BlockhostMark className="h-7 w-7 brightness-125" />
          <span className="text-[15px] font-semibold tracking-tight text-white">Blockhost</span>
        </Link>

        <div className="hidden items-center gap-1 md:flex">
          {LINKS.map((l) => (
            <a
              key={l.href}
              href={l.href}
              className="rounded-md px-3 py-1.5 text-sm text-zinc-400 transition-colors hover:text-white"
            >
              {l.label}
            </a>
          ))}
          <a
            href="https://github.com/seems/blockhost-cli"
            target="_blank"
            rel="noreferrer"
            className="rounded-md px-3 py-1.5 text-sm text-zinc-400 transition-colors hover:text-white"
          >
            CLI
          </a>
        </div>

        <div className="hidden items-center gap-3 md:flex">
          {currentUser ? (
            <>
              <Link
                href="/dashboard"
                className="flex items-center gap-1.5 rounded-full border border-amber-500/20 bg-amber-500/10 px-3 py-1 text-xs text-amber-300 font-mono hover:bg-amber-500/20 transition-all"
              >
                <Coins className="h-3.5 w-3.5 text-amber-400" />
                <span>{currentUser.blockcoin_balance?.toLocaleString() ?? 0} credits</span>
              </Link>

              <Link
                href="/dashboard"
                className="cta-glow flex items-center gap-1.5 rounded-md bg-white px-3.5 py-1.5 text-sm font-medium text-black transition-colors hover:bg-zinc-200"
              >
                <LayoutDashboard className="h-3.5 w-3.5" />
                Console
              </Link>

              <button
                onClick={handleLogout}
                className="rounded-md p-1.5 text-zinc-400 hover:text-red-400 transition-colors"
                title="Log out"
              >
                <LogOut className="h-4 w-4" />
              </button>
            </>
          ) : (
            <>
              <Link
                href="/login"
                className="rounded-md border border-zinc-800 px-3.5 py-1.5 text-sm text-zinc-200 transition-colors hover:border-zinc-600 hover:text-white"
              >
                Log In
              </Link>
              <Link
                href="/register"
                className="cta-glow rounded-md bg-white px-3.5 py-1.5 text-sm font-medium text-black transition-colors hover:bg-zinc-200"
              >
                Sign Up
              </Link>
            </>
          )}
        </div>

        <button
          className="rounded-md p-1.5 text-zinc-400 hover:text-white md:hidden"
          onClick={() => setOpen((v) => !v)}
          aria-label="Toggle menu"
        >
          {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {open && (
        <div className="border-t border-zinc-900 px-4 py-3 md:hidden space-y-2">
          {LINKS.map((l) => (
            <a key={l.href} href={l.href} className="block rounded-md px-3 py-2 text-sm text-zinc-300 hover:bg-zinc-900">
              {l.label}
            </a>
          ))}
          {currentUser ? (
            <>
              <Link href="/dashboard" className="block rounded-md px-3 py-2 text-sm text-white bg-white/10">
                Open Console ({currentUser.blockcoin_balance?.toLocaleString() ?? 0} credits)
              </Link>
              <button
                onClick={handleLogout}
                className="block w-full text-left rounded-md px-3 py-2 text-sm text-red-400 hover:bg-zinc-900"
              >
                Log Out
              </button>
            </>
          ) : (
            <>
              <Link href="/login" className="block rounded-md px-3 py-2 text-sm text-zinc-300 hover:bg-zinc-900">
                Log In
              </Link>
              <Link href="/register" className="block rounded-md px-3 py-2 text-sm text-white bg-white/10">
                Sign Up
              </Link>
            </>
          )}
        </div>
      )}
    </nav>
  );
}
