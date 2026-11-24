'use client';

import { FormEvent, useEffect, useState } from 'react';
import Link from 'next/link';
import { apiConfirmPasswordReset, apiRequestPasswordReset } from '@/lib/api';

export default function ResetPasswordPage() {
  const [token, setToken] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [message, setMessage] = useState('');
  const [developmentResetLink, setDevelopmentResetLink] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setToken(new URLSearchParams(window.location.search).get('token') || '');
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError('');
    setMessage('');
    try {
      if (token) {
        if (password.length < 12) throw new Error('Use a password with at least 12 characters.');
        const result = await apiConfirmPasswordReset(token, password);
        setMessage(result.message);
        setToken('');
      } else {
        const result = await apiRequestPasswordReset(email);
        setMessage(result.message);
        setDevelopmentResetLink(result.development_reset_token
          ? `${window.location.origin}/reset-password?token=${encodeURIComponent(result.development_reset_token)}`
          : '');
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to process this request.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="min-h-screen bg-[#060606] text-[#F3F3EF] flex items-center justify-center p-6 font-mono">
      <section className="w-full max-w-md border border-white/15 bg-[#0A0A0A] p-7">
        <p className="text-xs text-[#E63900] mb-3">BLOCKHOST // ACCOUNT RECOVERY</p>
        <h1 className="text-2xl font-bold uppercase mb-2">{token ? 'Set a new password' : 'Reset password'}</h1>
        <p className="text-sm text-white/60 mb-6">
          {token ? 'Choose a new password. This also signs out existing sessions and CLI tokens.' : 'Enter your account email. If password reset is available, we will send a one-time link.'}
        </p>
        {error && <p role="alert" className="mb-4 border border-red-700 p-3 text-sm text-red-300">{error}</p>}
        {message && <p role="status" className="mb-4 border border-emerald-700 p-3 text-sm text-emerald-300">{message}</p>}
        {developmentResetLink && <p className="mb-4 break-all border border-amber-700 p-3 text-sm text-amber-200">Development reset link: <a className="underline" href={developmentResetLink}>Open password reset</a></p>}
        {!message.startsWith('Password changed') && (
          <form onSubmit={submit} className="space-y-4">
            {!token ? (
              <label className="block text-xs">
                EMAIL
                <input className="mt-2 w-full border border-white/20 bg-black p-3" type="email" value={email} onChange={e => setEmail(e.target.value)} required autoComplete="email" />
              </label>
            ) : (
              <label className="block text-xs">
                NEW PASSWORD (12 CHARACTERS MINIMUM)
                <input className="mt-2 w-full border border-white/20 bg-black p-3" type="password" value={password} onChange={e => setPassword(e.target.value)} required minLength={12} autoComplete="new-password" />
              </label>
            )}
            <button disabled={busy} className="w-full bg-[#E63900] p-3 text-sm font-bold disabled:opacity-50">
              {busy ? 'WORKING…' : token ? 'SAVE PASSWORD' : 'SEND RESET LINK'}
            </button>
          </form>
        )}
        <p className="mt-6 text-center text-xs text-white/60"><Link href="/login" className="underline hover:text-white">Return to login</Link></p>
      </section>
    </main>
  );
}
