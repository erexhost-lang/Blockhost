'use client';

import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import { ArrowLeft, CircleCheck, CircleX, Copy, Eye, LoaderCircle, Play, RefreshCw, Square, Trash2 } from 'lucide-react';
import { apiDeleteDatabase, apiGetDatabase, apiGetDatabaseCredentials, apiRestartDatabase, apiStartDatabase, apiStopDatabase, DatabaseInstance, getToken } from '@/lib/api';

export default function DatabaseDetailsPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const id = params.id;
  const [database, setDatabase] = useState<DatabaseInstance | null>(null);
  const [credentials, setCredentials] = useState('');
  const [busy, setBusy] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const refresh = useCallback(async () => {
    try { setDatabase(await apiGetDatabase(id)); setError(''); }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not load this database.'); }
    finally { setLoading(false); }
  }, [id]);

  useEffect(() => { if (!getToken()) { router.push('/login'); return; } void refresh(); }, [refresh, router]);
  useEffect(() => { const timer = window.setInterval(() => void refresh(), 5000); return () => window.clearInterval(timer); }, [refresh]);

  async function action(label: string, fn: () => Promise<unknown>, success: string) {
    setBusy(label); setError(''); setNotice('');
    try { await fn(); await refresh(); setNotice(success); }
    catch (e) { setError(e instanceof Error ? e.message : `Could not ${label.toLowerCase()} database.`); }
    finally { setBusy(''); }
  }

  const isRunning = database?.state === 'running';
  const isError = database?.state === 'error' || database?.state === 'crash_loop';
  const isTransitional = database?.state === 'created' || database?.state === 'building';
  const statusText: Record<string, string> = { running: 'Accepting connections', created: 'Waiting for provisioning', building: 'Provisioning or restarting', suspended: 'Stopped by request', stopped: 'Stopped', error: 'Startup or lifecycle action failed', crash_loop: 'Repeated startup failure' };

  return <main className="min-h-screen bg-[#060606] text-[#F3F3EF] font-mono">
    <header className="border-b border-hairline px-5 sm:px-10 py-4 flex flex-wrap items-center justify-between gap-4">
      <Link href="/dashboard/databases" className="inline-flex items-center gap-2 hud-micro hover:text-vermilion"><ArrowLeft size={15}/> DATABASES</Link>
      <nav className="flex gap-4 hud-micro text-muted"><Link href="/dashboard/apps">APPS</Link><Link className="text-foreground" href="/dashboard/databases">DATABASES</Link><Link href="/dashboard/vps">VPS</Link><Link href="/dashboard/plans">PLANS</Link></nav>
    </header>
    <section className="max-w-5xl mx-auto px-5 py-9 sm:py-12">
      {loading && !database ? <p className="py-12 text-sm text-muted">Loading database...</p> : database ? <>
        <div className="flex flex-wrap items-end justify-between gap-4 border-b border-hairline pb-6">
          <div><p className="hud-micro text-vermilion">// DATABASE INSTANCE</p><h1 className="font-display text-3xl font-bold mt-2">{database.name}</h1><p className={`mt-2 inline-flex items-center gap-2 text-sm ${isRunning ? 'text-emerald-400' : isError ? 'text-red-300' : 'text-amber-300'}`}>{isRunning ? <CircleCheck size={16}/> : isError ? <CircleX size={16}/> : isTransitional ? <LoaderCircle size={16} className="animate-spin"/> : <span className="h-2 w-2 rounded-full bg-current"/>}{database.state.toUpperCase()} <span className="text-muted">· {statusText[database.state] || 'State reported by worker'}</span></p></div>
          <button onClick={() => void refresh()} title="Refresh database status" className="border border-hairline p-2 hover:border-vermilion"><RefreshCw size={16}/></button>
        </div>
        {error && <p role="alert" className="mt-5 border-l-2 border-red-500 pl-3 text-sm text-red-300">{error}</p>}
        {notice && <p role="status" className="mt-5 border-l-2 border-emerald-500 pl-3 text-sm text-emerald-300">{notice}</p>}
        <div className="grid gap-x-8 sm:grid-cols-2 border-b border-hairline py-6 text-sm">
          <div className="py-3 border-b border-hairline"><span className="hud-micro text-muted">ENGINE</span><p className="mt-1">{database.engine.toUpperCase()} {database.version}</p></div>
          <div className="py-3 border-b border-hairline"><span className="hud-micro text-muted">DATABASE</span><p className="mt-1">{database.engine === 'redis' ? '0 (Default Redis DB)' : database.db_name}</p></div>
          <div className="py-3 border-b border-hairline"><span className="hud-micro text-muted">INTERNAL ENDPOINT</span><p className="mt-1 break-all">{database.internal_hostname}:{database.internal_port}</p></div>
          <div className="py-3 border-b border-hairline"><span className="hud-micro text-muted">RESOURCE LIMITS</span><p className="mt-1">{database.ram_limit_mb} MB RAM · {database.cpu_limit} vCPU · {database.storage_limit_mb} MB storage</p></div>
          <div className="py-3 border-b border-hairline"><span className="hud-micro text-muted">USERNAME</span><p className="mt-1">{database.db_username}</p></div>
          <div className="py-3 border-b border-hairline"><span className="hud-micro text-muted">CREATED</span><p className="mt-1">{new Date(database.created_at).toLocaleString()}</p></div>
        </div>
        <div className="flex flex-wrap items-center gap-2 py-6 border-b border-hairline">
          <button disabled={!!busy} onClick={() => void action(isRunning ? 'Stopping' : 'Starting', () => isRunning ? apiStopDatabase(id) : apiStartDatabase(id), `${isRunning ? 'Stop' : 'Start'} request accepted.`)} className="inline-flex items-center gap-2 btn-brutalist px-3 py-2 text-xs disabled:opacity-50">{isRunning ? <Square size={14}/> : <Play size={14}/>} {isRunning ? 'STOP DATABASE' : 'START DATABASE'}</button>
          <button disabled={!!busy} onClick={() => void action('Restarting', () => apiRestartDatabase(id), 'Restart request accepted.')} className="inline-flex items-center gap-2 btn-brutalist px-3 py-2 text-xs disabled:opacity-50"><RefreshCw size={14}/> RESTART</button>
          <button disabled={!!busy} onClick={() => void action('Loading credentials', async () => { const result = await apiGetDatabaseCredentials(id); setCredentials(result.connection_url); }, 'Credentials loaded.')} className="inline-flex items-center gap-2 btn-brutalist px-3 py-2 text-xs disabled:opacity-50"><Eye size={14}/> SHOW CONNECTION URL</button>
          <span aria-live="polite" className="text-xs text-amber-300">{busy ? `${busy}...` : ''}</span>
          <button disabled={!!busy} onClick={() => { if (confirm(`Permanently delete ${database.name} and its data?`)) void action('Deleting', async () => { await apiDeleteDatabase(id); router.replace('/dashboard/databases'); }, 'Database deleted.'); }} title="Delete database and data" className="ml-auto border border-red-900 p-2 text-red-300 hover:border-red-400 disabled:opacity-50"><Trash2 size={15}/></button>
        </div>
        {credentials && <section className="py-6"><h2 className="hud-micro text-amber-300">// SENSITIVE CONNECTION URL</h2><p className="mt-2 text-xs text-muted normal-case">Keep this secret. Anyone with this URL may be able to access your database.</p><code className="mt-3 block break-all border border-hairline bg-black p-4 text-xs text-amber-100">{credentials}</code><button onClick={() => void navigator.clipboard.writeText(credentials)} className="mt-3 inline-flex items-center gap-2 btn-brutalist px-3 py-2 text-xs"><Copy size={14}/> COPY CONNECTION URL</button></section>}
      </> : !error && <p className="py-12 text-sm text-muted">Database not found.</p>}
    </section>
  </main>;
}
