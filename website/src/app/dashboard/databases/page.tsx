'use client';

import { FormEvent, useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { ArrowLeft, Copy, Database, Eye, RefreshCw, Square, Play, Trash2, LoaderCircle, CircleCheck, CircleX } from 'lucide-react';
import { DatabaseInstance, Project, apiCreateDatabase, apiCreateProject, apiDeleteDatabase, apiGetDatabaseCredentials, apiGetDatabases, apiGetProjects, apiRestartDatabase, apiStartDatabase, apiStopDatabase, getToken } from '@/lib/api';

export default function DatabasesPage() {
  const router = useRouter();
  const [items, setItems] = useState<DatabaseInstance[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [busyId, setBusyId] = useState('');
  const [busyAction, setBusyAction] = useState('');
  const [name, setName] = useState('');
  const [engine, setEngine] = useState<'postgresql' | 'mysql' | 'redis'>('postgresql');
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [credentials, setCredentials] = useState<{ id: string; url: string; password: string } | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [dbs, projs] = await Promise.all([apiGetDatabases(), apiGetProjects()]);
      setItems(dbs); setProjects(projs); setError('');
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not load databases.'); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { if (!getToken()) { router.push('/login'); return; } void refresh(); }, [refresh, router]);
  useEffect(() => {
    const timer = window.setInterval(() => { void refresh(); }, 5000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  async function create(event: FormEvent) {
    event.preventDefault(); setCreating(true); setError(''); setMessage('');
    try {
      let projectId = projects[0]?.id;
      if (!projectId) projectId = (await apiCreateProject('Default Project')).id;
      const result = await apiCreateDatabase({ name: name.trim(), engine, version: engine === 'postgresql' ? '16' : engine === 'mysql' ? '8' : '7', ram_limit_mb: 512, project_id: projectId });
      setCredentials({ id: result.id, url: result.connection_url || '', password: result.db_password || '' });
      setName(''); setMessage('Database provisioning requested. Save the credentials now; they will not be shown again.');
      await refresh();
    } catch (e) { setError(e instanceof Error ? e.message : 'Database creation failed.'); }
    finally { setCreating(false); }
  }

  async function run(id: string, action: string, fn: () => Promise<unknown>, text: string) {
    setBusyId(id); setBusyAction(action); setError(''); setMessage('');
    try {
      await fn();
      if (action === 'delete') setItems(current => current.filter(item => item.id !== id));
      await refresh();
      setMessage(text);
    }
    catch (e) { setError(e instanceof Error ? e.message : 'Database action failed.'); }
    finally { setBusyId(''); setBusyAction(''); }
  }

  async function revealCredentials(item: DatabaseInstance) {
    setBusyId(item.id); setError('');
    try {
      const result = await apiGetDatabaseCredentials(item.id);
      setCredentials({ id: item.id, url: result.connection_url, password: result.db_password });
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not load database credentials.'); }
    finally { setBusyId(''); }
  }

  return <main className="min-h-screen bg-[#060606] text-[#F3F3EF] font-mono">
    <header className="border-b border-hairline px-5 sm:px-10 py-4 flex flex-wrap items-center justify-between gap-4">
      <Link href="/dashboard" className="inline-flex items-center gap-2 hud-micro hover:text-vermilion"><ArrowLeft size={15}/> OVERVIEW</Link>
      <nav className="flex gap-4 hud-micro text-muted"><Link href="/dashboard/apps">APPS</Link><Link className="text-foreground" href="/dashboard/databases">DATABASES</Link><Link href="/dashboard/vps">VPS</Link><Link href="/dashboard/plans">PLANS</Link></nav>
    </header>
    <section className="max-w-6xl mx-auto px-5 py-9 sm:py-12">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-hairline pb-6"><div><p className="hud-micro text-vermilion">// DATA SERVICES</p><h1 className="font-display text-3xl font-bold mt-2">Managed databases</h1><p className="text-sm text-muted normal-case mt-2">PostgreSQL, MySQL, and Redis instances</p></div><button onClick={() => void refresh()} title="Refresh databases" className="border border-hairline p-2 hover:border-vermilion"><RefreshCw size={16}/></button></div>
      {error && <p role="alert" className="mt-5 border-l-2 border-red-500 pl-3 text-sm text-red-300">{error}</p>}
      {message && <p role="status" className="mt-5 border-l-2 border-emerald-500 pl-3 text-sm text-emerald-300">{message}</p>}
      {credentials && <section className="mt-6 border border-amber-400/50 p-4"><h2 className="font-bold text-amber-300">Database credentials</h2><p className="mt-2 text-xs text-muted normal-case">Treat this connection URL like a password. It is visible only to your account.</p><code className="mt-3 block break-all text-xs">{credentials.url}</code><button onClick={() => void navigator.clipboard.writeText(credentials.url)} className="mt-3 inline-flex items-center gap-2 btn-brutalist px-3 py-2 text-xs"><Copy size={14}/> COPY CONNECTION URL</button></section>}

      <form onSubmit={create} className="grid gap-3 border-b border-hairline py-6 sm:grid-cols-[1fr_180px_auto]">
        <label className="sr-only" htmlFor="database-name">Database name</label><input id="database-name" required maxLength={100} value={name} onChange={e => setName(e.target.value)} placeholder="production-db" className="min-w-0 border border-hairline bg-[#0A0A0A] px-3 py-3 text-sm outline-none focus:border-vermilion"/>
        <label className="sr-only" htmlFor="database-engine">Database engine</label><select id="database-engine" value={engine} onChange={e => setEngine(e.target.value as typeof engine)} className="border border-hairline bg-[#0A0A0A] px-3 py-3 text-sm"><option value="postgresql">PostgreSQL 16</option><option value="mysql">MySQL 8</option><option value="redis">Redis 7</option></select>
        <button disabled={creating} className="btn-brutalist-vermilion px-5 py-3 text-xs font-bold disabled:opacity-50">{creating ? 'CREATING...' : 'CREATE DATABASE'}</button>
      </form>

      {loading ? <p className="py-12 text-sm text-muted">Loading databases...</p> : items.length === 0 ? <div className="py-12 border-b border-hairline"><Database size={24} className="text-muted"/><h2 className="mt-4 font-display text-xl font-bold">No managed databases</h2><p className="mt-2 text-sm text-muted normal-case">Create one above. Provisioning requires an available hosting node.</p></div> : <ul className="divide-y divide-hairline">{items.map(item => {
        const transitional = ['created', 'building'].includes(item.state);
        const statusColor = item.state === 'running' ? 'text-emerald-400' : item.state === 'error' || item.state === 'crash_loop' ? 'text-red-300' : 'text-amber-300';
        const stateLabel: Record<string, string> = { running: 'Accepting connections', building: 'Provisioning or restarting', created: 'Waiting for provisioning', suspended: 'Stopped by request', stopped: 'Stopped', error: 'Action failed; inspect worker logs', crash_loop: 'Repeated startup failure' };
        return <li key={item.id} className="flex flex-wrap items-center justify-between gap-4 py-5"><div className="min-w-0"><div className="flex flex-wrap items-center gap-3"><Link href={`/dashboard/databases/${item.id}`} className="font-display text-xl font-bold hover:text-vermilion underline underline-offset-4 decoration-hairline">{item.name}</Link><span className={`inline-flex items-center gap-1.5 hud-micro ${statusColor}`}>{item.state === 'running' ? <CircleCheck size={14}/> : item.state === 'error' || item.state === 'crash_loop' ? <CircleX size={14}/> : transitional ? <LoaderCircle size={14} className="animate-spin"/> : <span className="h-2 w-2 rounded-full bg-current"/>}{item.state.toUpperCase()}</span></div><p className={`mt-1 text-xs normal-case ${statusColor}`}>{stateLabel[item.state] || 'Status reported by worker'}</p><p className="mt-2 text-xs text-muted">{item.engine.toUpperCase()} {item.version} · {item.ram_limit_mb} MB · {item.cpu_limit} vCPU · {item.storage_limit_mb} MB</p><p className="mt-1 text-xs text-muted break-all">{item.internal_hostname}:{item.internal_port} {item.engine === 'redis' ? '(DB 0)' : `/ ${item.db_name}`}</p>{credentials?.id === item.id && <code className="mt-3 block max-w-2xl break-all border border-hairline bg-black p-3 text-xs text-amber-200">{credentials.url}</code>}</div><div className="flex items-center gap-2"><span aria-live="polite" className="min-w-20 text-right text-xs text-amber-300">{busyId === item.id ? `${busyAction}...` : ''}</span><button disabled={busyId === item.id} title="Show connection credentials" onClick={() => void revealCredentials(item)} className="border border-hairline p-2 disabled:opacity-50"><Eye size={15}/></button>{item.state === 'running' ? <button disabled={busyId === item.id} title="Stop database" onClick={() => void run(item.id, 'Stopping', () => apiStopDatabase(item.id), 'Stop request accepted. The database status is shown above.')} className="border border-hairline p-2 disabled:opacity-50"><Square size={15}/></button> : <button disabled={busyId === item.id} title="Start database" onClick={() => void run(item.id, 'Starting', () => apiStartDatabase(item.id), 'Start request accepted. The database status is shown above.')} className="border border-hairline p-2 disabled:opacity-50"><Play size={15}/></button>}<button disabled={busyId === item.id} title="Restart database" onClick={() => void run(item.id, 'Restarting', () => apiRestartDatabase(item.id), 'Restart request accepted. The database status is shown above.')} className="border border-hairline p-2 disabled:opacity-50"><RefreshCw size={15}/></button><button disabled={busyId === item.id} title="Delete database and its data" onClick={() => { if (confirm(`Permanently delete ${item.name} and its data?`)) void run(item.id, 'Deleting', () => apiDeleteDatabase(item.id), 'Database deleted.'); }} className="border border-hairline p-2 text-red-300 disabled:opacity-50"><Trash2 size={15}/></button></div></li>;
      })}</ul>}
      <p className="mt-6 text-xs text-muted normal-case">Backups, restores, and database credential rotation need additional dedicated screens before this is a complete managed-database product.</p>
    </section>
  </main>;
}
