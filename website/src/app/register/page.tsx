'use client';

import React, { useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { apiSignup, apiVerifyEmail, apiResendVerification } from '@/lib/api';

export default function RegisterPage() {
  const router = useRouter();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [nickname, setNickname] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [verificationPending, setVerificationPending] = useState(false);
  const [otp, setOtp] = useState('');
  const [developmentOtp, setDevelopmentOtp] = useState<string | null>(null);
  const [resending, setResending] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email || !password) {
      setError('PROVISIONING FAILED: EMAIL AND PASSWORD REQUIRED.');
      return;
    }
    setLoading(true);
    setError(null);
    setMessage(null);
    try {
      const res = await apiSignup(email, password, nickname || undefined);
      if (res?.status === 'verification_required') {
        setVerificationPending(true);
        setDevelopmentOtp(res.development_otp || null);
        setMessage(`Account created. Enter the 6-digit verification code sent to ${email}.`);
        return;
      }
    } catch (err: any) {
      if (err?.message === 'Email already registered') {
        setVerificationPending(true);
        setDevelopmentOtp(null);
        setMessage(`This email already has an account. Resend a verification code to ${email} if it is not verified.`);
      } else {
        setError(err?.message || 'PROVISIONING REJECTED BY ORCHESTRATOR.');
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
      const res = await apiResendVerification(email);
      setMessage(res.message || 'If the account is awaiting verification, a new code was sent.');
      setDevelopmentOtp(res.development_otp || null);
    } catch (err: any) {
      setError(err?.message || 'Could not resend the verification code.');
    } finally {
      setResending(false);
    }
  };

  return (
    <div className="relative min-h-screen bg-[#060606] text-[#F3F3EF] flex flex-col justify-between p-6 sm:p-12 font-mono selection:bg-[#E63900] selection:text-[#F3F3EF]">
      {/* Background Watermark */}
      <div className="pointer-events-none fixed inset-0 z-0 overflow-hidden select-none opacity-[0.03] text-[#F3F3EF]">
        <div className="giant-display uppercase whitespace-nowrap -ml-4 leading-[0.8] mt-24">
          PROVISIONING
        </div>
      </div>

      {/* Top Header Eyebrow */}
      <div className="relative z-10 w-full flex items-center justify-between border-b border-hairline pb-4">
        <Link href="/" className="hud-micro text-foreground font-bold flex items-center gap-2 hover:text-vermilion transition-colors">
          <span className="w-1.5 h-1.5 bg-vermilion inline-block" />
          <span>BLOCKHOST // SYS.PROVISION</span>
        </Link>
        <div className="hud-micro text-muted">
          CREATE A BLOCKHOST ACCOUNT
        </div>
      </div>

      {/* Center Provisioning Card */}
      <div className="relative z-10 my-auto mx-auto w-full max-w-md py-10">
        <div className="border border-hairline bg-[#0A0A0A] p-6 sm:p-8 backdrop-blur-sm">
          {/* Card Header */}
          <div className="border-b border-hairline pb-4 mb-6">
            <div className="hud-micro text-vermilion mb-1">
              // NEW CLUSTER ENTITY
            </div>
            <h1 className="font-display font-bold text-2xl sm:text-3xl uppercase tracking-tight text-foreground">
              PROVISION NODE
            </h1>
            <p className="hud-micro text-muted mt-1 normal-case font-mono text-[11px]">
              Deploy full-stack Python workloads, Next.js, and dedicated AI VPS instances.
            </p>
          </div>

          {/* Feedback Banners */}
          {error && (
            <div className="mb-6 p-3 border border-vermilion bg-vermilion/10 text-vermilion hud-micro font-bold">
              [ ERROR ]: {error}
            </div>
          )}

          {message && (
            <div className="mb-6 p-3 border border-hairline bg-white/5 text-foreground hud-micro font-bold">
              [ NOTIFICATION ]: {message}
            </div>
          )}

          {developmentOtp && verificationPending && (
            <div role="status" className="mb-6 border border-amber-500/50 bg-amber-500/10 p-4 text-sm text-amber-200">
              <div className="hud-micro text-amber-300">LOCAL DEVELOPMENT CODE</div>
              <div className="mt-2 font-mono text-2xl font-bold tracking-[0.2em]">{developmentOtp}</div>
              <div className="mt-2 text-xs normal-case text-amber-100/70">This code is exposed only when the backend explicitly enables local OTP testing.</div>
            </div>
          )}

          {/* Form */}
          {verificationPending ? (
            <form onSubmit={handleVerify} className="space-y-4">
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
              <button type="button" onClick={() => { setVerificationPending(false); setMessage(null); setError(null); }} className="w-full text-xs text-muted hover:text-foreground py-2">
                Use a different email
              </button>
            </form>
          ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block hud-micro text-muted mb-1.5 font-bold">
                CALLSIGN / OPERATOR NICKNAME
              </label>
              <input
                type="text"
                value={nickname}
                onChange={(e) => setNickname(e.target.value)}
                placeholder="dev-01"
                className="w-full bg-[#121212] border border-hairline px-3.5 py-2.5 text-xs text-foreground placeholder:text-muted/60 focus:border-foreground focus:outline-none transition-colors font-mono"
              />
            </div>

            <div>
              <label className="block hud-micro text-muted mb-1.5 font-bold">
                OPERATOR EMAIL IDENTIFIER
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
              <label className="block hud-micro text-muted mb-1.5 font-bold">
                MASTER ACCESS KEY (MIN 8 CHARS)
              </label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••••••"
                required
                className="w-full bg-[#121212] border border-hairline px-3.5 py-2.5 text-xs text-foreground placeholder:text-muted/60 focus:border-foreground focus:outline-none transition-colors font-mono"
              />
            </div>

            <div className="p-3 border border-hairline bg-black/60 hud-micro text-muted text-[10px]">
              GRANTED AT INITIALIZATION: <span className="text-foreground font-bold">10 FREE COMPUTE CREDITS ($10.00 USD VALUE)</span>.
              NO CREDIT CARD REQUIRED FOR SANDBOX TIER.
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full btn-brutalist-vermilion py-3 text-xs font-bold disabled:opacity-50 mt-2"
            >
              {loading ? '[ INITIALIZING ENCLAVE... ]' : '[ PROVISION DEVELOPER ACCOUNT ]'}
            </button>
          </form>
          )}

          {/* Switch to Login */}
          <div className="mt-6 pt-5 border-t border-hairline text-center hud-micro text-muted">
            ALREADY HOLD AN ACTIVE CREDENTIAL?{' '}
            <Link href="/login" className="text-foreground hover:text-vermilion font-bold transition-colors">
              [ AUTHENTICATE ]
            </Link>
          </div>
        </div>
      </div>

      {/* Bottom Footer Metadata */}
      <div className="relative z-10 w-full flex flex-col sm:flex-row items-center justify-between border-t border-hairline pt-4 hud-micro text-muted gap-2">
        <div>PROVISIONING PROTOCOL // STRICT GVISOR ENCLAVE ISOLATION</div>
        <Link href="/" className="hover:text-foreground transition-colors">
          [ ← RETURN TO OFFICE DIRECTORY ]
        </Link>
      </div>
    </div>
  );
}
