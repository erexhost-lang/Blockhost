'use client';

import React, { useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { apiLogin } from '@/lib/api';

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email || !password) {
      setError('AUTHENTICATION FAILED: EMAIL AND PASSWORD REQUIRED.');
      return;
    }
    setLoading(true);
    setError(null);
    try {
      await apiLogin(email, password);
      router.push('/dashboard');
    } catch (err: any) {
      setError(err?.message || 'AUTHENTICATION REJECTED: INVALID CREDENTIALS.');
    } finally {
      setLoading(false);
    }
  };

  const fillDevAccount = async () => {
    setEmail('dev@laptop.dev');
    setPassword('devpass123');
    setLoading(true);
    setError(null);
    try {
      await apiLogin('dev@laptop.dev', 'devpass123');
      router.push('/dashboard');
    } catch (err: any) {
      setError(err?.message || 'DEV AUTHENTICATION REJECTED.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="relative min-h-screen bg-[#060606] text-[#F3F3EF] flex flex-col justify-between p-6 sm:p-12 font-mono selection:bg-[#E63900] selection:text-[#F3F3EF]">
      {/* Background Parallax Subtle Watermark */}
      <div className="pointer-events-none fixed inset-0 z-0 overflow-hidden select-none opacity-[0.03] text-[#F3F3EF]">
        <div className="giant-display uppercase whitespace-nowrap -ml-4 leading-[0.8] mt-24">
          AUTHENTICATION
        </div>
      </div>

      {/* Top Header Eyebrow */}
      <div className="relative z-10 w-full flex items-center justify-between border-b border-hairline pb-4">
        <Link href="/" className="hud-micro text-foreground font-bold flex items-center gap-2 hover:text-vermilion transition-colors">
          <span className="w-1.5 h-1.5 bg-vermilion inline-block" />
          <span>BLOCKHOST // SYS.AUTH</span>
        </Link>
        <div className="hud-micro text-muted">
          SECURITY PROTOCOL: GVISOR ENCLAVE // TLS 1.3
        </div>
      </div>

      {/* Center Auth Card */}
      <div className="relative z-10 my-auto mx-auto w-full max-w-md py-10">
        <div className="border border-hairline bg-[#0A0A0A] p-6 sm:p-8 backdrop-blur-sm">
          {/* Card Header */}
          <div className="border-b border-hairline pb-4 mb-6">
            <div className="hud-micro text-vermilion mb-1">
              // CLOUD CONSOLE ACCESS
            </div>
            <h1 className="font-display font-bold text-2xl sm:text-3xl uppercase tracking-tight text-foreground">
              AUTHENTICATE
            </h1>
            <p className="hud-micro text-muted mt-1 normal-case font-mono text-[11px]">
              Access cluster telemetry, container deployments, and managed databases.
            </p>
          </div>

          {/* Error Banner */}
          {error && (
            <div className="mb-6 p-3 border border-vermilion bg-vermilion/10 text-vermilion hud-micro font-bold">
              [ ERROR ]: {error}
            </div>
          )}

          {/* Form */}
          <form onSubmit={handleSubmit} className="space-y-5">
            <div>
              <label className="block hud-micro text-muted mb-1.5 font-bold">
                DEVELOPER EMAIL IDENTIFIER
              </label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="developer@domain.com"
                required
                className="w-full bg-[#121212] border border-hairline px-3.5 py-2.5 text-xs text-foreground placeholder:text-muted/60 focus:border-foreground focus:outline-none transition-colors font-mono"
              />
            </div>

            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="block hud-micro text-muted font-bold">
                  CRYPTOGRAPHIC SECRET / PASSWORD
                </label>
              </div>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••••••"
                required
                className="w-full bg-[#121212] border border-hairline px-3.5 py-2.5 text-xs text-foreground placeholder:text-muted/60 focus:border-foreground focus:outline-none transition-colors font-mono"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full btn-brutalist-vermilion py-3 text-xs font-bold disabled:opacity-50 mt-2"
            >
              {loading ? '[ AUTHENTICATING... ]' : '[ AUTHORIZE SESSION ]'}
            </button>
          </form>

          {/* Dev Quick Login Helper */}
          <div className="mt-6 pt-5 border-t border-hairline">
            <button
              onClick={fillDevAccount}
              disabled={loading}
              className="w-full btn-brutalist py-2.5 text-[10px] text-muted hover:text-foreground"
            >
              [ DEV CONSOLE // AUTOLOGIN WITH MOCK ACCOUNT ]
            </button>
          </div>

          {/* Switch to Register */}
          <div className="mt-5 pt-4 border-t border-hairline text-center hud-micro text-muted">
            NO CREDENTIAL INITIATED?{' '}
            <Link href="/register" className="text-foreground hover:text-vermilion font-bold transition-colors">
              [ PROVISION ACCOUNT ]
            </Link>
          </div>
        </div>
      </div>

      {/* Bottom Footer Metadata */}
      <div className="relative z-10 w-full flex flex-col sm:flex-row items-center justify-between border-t border-hairline pt-4 hud-micro text-muted gap-2">
        <div>EPHEMERAL TOKEN STORAGE // LOCALSTORAGE ISOLATION</div>
        <Link href="/" className="hover:text-foreground transition-colors">
          [ ← RETURN TO OFFICE DIRECTORY ]
        </Link>
      </div>
    </div>
  );
}
