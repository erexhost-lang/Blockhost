'use client';

import React, { useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { apiLogin, apiResendVerification, apiVerifyEmail } from '@/lib/api';

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [verificationPending, setVerificationPending] = useState(false);
  const [otp, setOtp] = useState('');
  const [resending, setResending] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email || !password) {
      setError('AUTHENTICATION FAILED: EMAIL AND PASSWORD REQUIRED.');
      return;
    }
    setLoading(true);
    setError(null);
    setMessage(null);
    try {
      await apiLogin(email, password);
      router.push('/dashboard');
    } catch (err: any) {
      if (err?.message?.toLowerCase().includes('email not verified')) {
        setVerificationPending(true);
        setMessage(`Verification code sent to ${email}. Enter the 6-digit code to continue.`);
      } else {
        setError(err?.message || 'AUTHENTICATION REJECTED: INVALID CREDENTIALS.');
      }
    } finally {
      setLoading(false);
    }
  };

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await apiVerifyEmail(email, otp);
      router.push('/dashboard');
    } catch (err: any) {
      setError(err?.message || 'The verification code is invalid or expired.');
    } finally {
      setLoading(false);
    }
  };

  const handleResend = async () => {
    setResending(true);
    setError(null);
    try {
      const result = await apiResendVerification(email);
      setMessage(result.message || `If ${email} is awaiting verification, a new code was sent.`);
    } catch (err: any) {
      setError(err?.message || 'Could not resend the verification code.');
    } finally {
      setResending(false);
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
          SECURE ACCOUNT ACCESS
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
          {message && (
            <div role="status" className="mb-6 p-3 border border-hairline bg-white/5 text-foreground hud-micro">
              {message}
            </div>
          )}

          {verificationPending ? (
          <form onSubmit={handleVerify} className="space-y-5">
            <div>
              <label htmlFor="verification-code" className="block hud-micro text-muted mb-1.5 font-bold">
                EMAIL VERIFICATION CODE
              </label>
              <input
                id="verification-code"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                pattern="[0-9]{6}"
                maxLength={6}
                value={otp}
                onChange={(e) => setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
                placeholder="000000"
                required
                className="w-full bg-[#121212] border border-hairline px-3.5 py-3 text-center text-lg tracking-[0.3em] text-foreground focus:border-foreground focus:outline-none font-mono"
              />
            </div>
            <button type="submit" disabled={loading || otp.length !== 6} className="w-full btn-brutalist-vermilion py-3 text-xs font-bold disabled:opacity-50">
              {loading ? '[ VERIFYING... ]' : '[ VERIFY EMAIL AND CONTINUE ]'}
            </button>
            <button type="button" onClick={handleResend} disabled={resending} className="w-full btn-brutalist py-3 text-xs font-bold disabled:opacity-50">
              {resending ? '[ SENDING... ]' : '[ RESEND VERIFICATION CODE ]'}
            </button>
            <button type="button" onClick={() => { setVerificationPending(false); setOtp(''); setMessage(null); setError(null); }} className="w-full text-xs text-muted hover:text-foreground py-2">
              Return to login
            </button>
          </form>
          ) : (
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
          )}

          {/* Switch to Register */}
          <div className="mt-5 pt-4 border-t border-hairline text-center hud-micro text-muted">
            <Link href="/reset-password" className="block mb-3 text-foreground hover:text-vermilion font-bold transition-colors">
              [ FORGOT PASSWORD ]
            </Link>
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
