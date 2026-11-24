'use client';

import { Suspense, useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { ArrowLeft, ExternalLink, FileText, Play, RefreshCw, Settings2, Square, Trash2 } from 'lucide-react';
import { AppDeployment, AppSettingsUpdate, apiDeleteApp, apiDeployApp, apiGetAppLogs, apiGetApps, apiRestartApp, apiStopApp, apiUpdateAppSettings, apiUploadAppSource, getToken } from '@/lib/api';

type SettingsDraft = {
  build_command: string;
  start_command: string;
  install_command: string;
  runtime_version: string;
  output_directory: string;
  health_check_path: string;
  github_branch: string;
  internal_port: string;
};

function AppsPageContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [apps, setApps] = useState<AppDeployment[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState('');
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [logsFor, setLogsFor] = useState('');
  const [logs, setLogs] = useState<string[]>([]);
  const [settingsFor, setSettingsFor] = useState('');
  const [settingsDraft, setSettingsDraft] = useState<SettingsDraft | null>(null);
  const [sourceFile, setSourceFile] = useState<File | null>(null);

  const refresh = useCallback(async () => {
    try { setApps(await apiGetApps()); setError(''); }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not load applications.'); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { if (!getToken()) { router.push('/login'); return; } void refresh(); }, [refresh, router]);

  useEffect(() => {
    const requestedId = searchParams.get('settings');
    if (!requestedId || !apps.length) return;
    const app = apps.find(item => item.id === requestedId);
    if (!app) return;
    setSettingsFor(app.id);
    setSettingsDraft({
      build_command: app.build_command || '',
      start_command: app.start_command || '',
      install_command: app.install_command || '',
      runtime_version: app.runtime_version || '',
      output_directory: app.output_directory || '',
      health_check_path: app.health_check_path || '',
      github_branch: app.github_branch || 'main',
      internal_port: String(app.internal_port),
    });
  }, [apps, searchParams]);

  async function action(id: string, fn: () => Promise<unknown>, message: string) {
    setBusyId(id); setError(''); setNotice('');
    try { await fn(); await refresh(); setNotice(message); }
    catch (e) { setError(e instanceof Error ? e.message : 'Action failed.'); }
    finally { setBusyId(''); }
  }

  async function showLogs(app: AppDeployment) {
    setLogsFor(app.id); setLogs([]);
    try { const response = await apiGetAppLogs(app.id); setLogs(Array.isArray(response) ? response : response.logs || []); }
    catch (e) { setLogs([e instanceof Error ? e.message : 'Could not load application logs.']); }
  }

  function editSettings(app: AppDeployment) {
    setSettingsFor(settingsFor === app.id ? '' : app.id);
    setSettingsDraft({
      build_command: app.build_command || '',
      start_command: app.start_command || '',
      install_command: app.install_command || '',
      runtime_version: app.runtime_version || '',
      output_directory: app.output_directory || '',
      health_check_path: app.health_check_path || '',
      github_branch: app.github_branch || 'main',
      internal_port: String(app.internal_port),
    });
    setSourceFile(null);
    setError('');
  }

  async function saveAndRedeploy(app: AppDeployment) {
    if (!settingsDraft) return;
    if (app.source_type === 'upload' && !sourceFile) {
      setError('Choose an updated ZIP or TAR.GZ archive before redeploying this uploaded app.');
      return;
    }
    const settings: AppSettingsUpdate = {
      ...settingsDraft,
      build_command: settingsDraft.build_command || null,
      start_command: settingsDraft.start_command || null,
      install_command: settingsDraft.install_command || null,
      runtime_version: settingsDraft.runtime_version || null,
      output_directory: settingsDraft.output_directory || null,
      health_check_path: settingsDraft.health_check_path || null,
      github_branch: settingsDraft.github_branch || 'main',
      internal_port: Number(settingsDraft.internal_port),
    };
    setBusyId(app.id);
    setError('');
    setNotice('');
    try {
      await apiUpdateAppSettings(app.id, settings);
      if (app.source_type === 'upload' && sourceFile) await apiUploadAppSource(app.id, sourceFile);
      await apiDeployApp(app.id);
      await refresh();
      setNotice('Settings saved; deployment started.');
      setSettingsFor('');
      setSettingsDraft(null);
      setSourceFile(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not save settings or start deployment.');
    } finally {
      setBusyId('');
    }
  }

  return <main className="min-h-screen bg-[#060606] text-[#F3F3EF] font-mono">
    <header className="border-b border-hairline px-5 sm:px-10 py-4 flex flex-wrap items-center justify-between gap-4"><Link href="/dashboard" className="inline-flex items-center gap-2 hud-micro hover:text-vermilion"><ArrowLeft size={15}/> OVERVIEW</Link><nav className="flex gap-4 hud-micro text-muted"><Link className="text-foreground" href="/dashboard/apps">APPS</Link><Link href="/dashboard/databases">DATABASES</Link><Link href="/dashboard/vps">VPS</Link><Link href="/dashboard/plans">PLANS</Link></nav></header>
    <section className="max-w-6xl mx-auto px-5 py-9 sm:py-12">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-hairline pb-6"><div><p className="hud-micro text-vermilion">// APPLICATION WORKLOADS</p><h1 className="font-display text-3xl font-bold mt-2">Applications</h1><p className="text-sm text-muted normal-case mt-2">{apps.length} app{apps.length === 1 ? '' : 's'} in your account</p></div><div className="flex gap-2"><button onClick={() => void refresh()} title="Refresh applications" className="border border-hairline p-2 hover:border-vermilion"><RefreshCw size={16}/></button><Link href="/dashboard" className="btn-brutalist-vermilion px-4 py-2.5 text-xs font-bold">CREATE APP</Link></div></div>
      {error && <p role="alert" className="mt-5 border-l-2 border-red-500 pl-3 text-sm text-red-300">{error}</p>}{notice && <p role="status" className="mt-5 border-l-2 border-emerald-500 pl-3 text-sm text-emerald-300">{notice}</p>}
      {loading ? <p className="py-12 text-sm text-muted">Loading applications...</p> : apps.length === 0 ? <div className="py-16 border-b border-hairline"><h2 className="font-display text-xl font-bold">No applications yet</h2><p className="text-sm text-muted normal-case mt-2">Create an app from the overview to get started.</p><Link href="/dashboard" className="inline-flex mt-5 btn-brutalist px-4 py-2 text-xs">GO TO OVERVIEW</Link></div> : <ul className="divide-y divide-hairline">{apps.map(app => <li key={app.id} className="py-5 grid gap-4 lg:grid-cols-[minmax(0,1fr)_auto]"><div className="min-w-0"><div className="flex flex-wrap items-center gap-3"><h2 className="font-display text-xl font-bold break-words">{app.name}</h2><span className={`hud-micro ${app.state === 'running' ? 'text-emerald-400' : app.state === 'error' ? 'text-red-300' : 'text-amber-300'}`}>{app.state.toUpperCase()}</span></div><p className="mt-2 text-xs text-muted break-all">{app.github_repo_url || app.docker_image || app.source_type} · {app.deployment_kind} · {app.ram_limit_mb} MB RAM · {app.cpu_limit} vCPU</p>{app.error_message && <p className="mt-2 text-xs text-red-300 normal-case">{app.error_message}</p>}{app.public_url && <a href={app.public_url} target="_blank" rel="noreferrer" className="mt-2 inline-flex items-center gap-1 text-xs text-vermilion hover:underline">{app.public_url}<ExternalLink size={12}/></a>}{logsFor === app.id && <pre className="mt-4 max-h-64 overflow-auto border border-hairline bg-black p-3 text-xs text-emerald-200 whitespace-pre-wrap">{logs.length ? logs.join('\n') : 'No runtime logs available.'}</pre>}
          {settingsFor === app.id && settingsDraft && <div className="mt-5 border border-hairline p-4 space-y-4"><div><h3 className="font-bold text-sm">Build &amp; runtime settings</h3><p className="mt-1 text-xs text-muted normal-case">Blank command fields use the framework defaults. Saving here rebuilds and redeploys the app.</p></div>
            <div className="grid gap-3 sm:grid-cols-2">{([
              ['install_command', 'Install command', 'npm install'], ['build_command', 'Build command', 'npm run build'], ['start_command', 'Start command', 'npm start'], ['runtime_version', 'Runtime version', '20'], ['output_directory', 'Static output directory', 'dist'], ['health_check_path', 'Health check path', '/']
            ] as const).map(([key, label, placeholder]) => <label key={key} className="block text-xs text-muted">{label}<input value={settingsDraft[key]} onChange={e => setSettingsDraft({ ...settingsDraft, [key]: e.target.value })} placeholder={placeholder} className="mt-1 w-full border border-hairline bg-[#101010] p-2 text-foreground" /></label>)}
              <label className="block text-xs text-muted">Internal port<input type="number" min={1} max={65535} value={settingsDraft.internal_port} onChange={e => setSettingsDraft({ ...settingsDraft, internal_port: e.target.value })} className="mt-1 w-full border border-hairline bg-[#101010] p-2 text-foreground" /></label>
              {app.source_type === 'github' && <label className="block text-xs text-muted">Git branch<input value={settingsDraft.github_branch} onChange={e => setSettingsDraft({ ...settingsDraft, github_branch: e.target.value })} className="mt-1 w-full border border-hairline bg-[#101010] p-2 text-foreground" /></label>}
            </div>
            {app.source_type === 'upload' && <label className="block text-xs text-muted">Updated source archive<input type="file" accept=".zip,.tar.gz,.tgz" onChange={e => setSourceFile(e.target.files?.[0] || null)} className="mt-1 block w-full text-xs file:mr-3 file:border-0 file:bg-[#202020] file:px-3 file:py-2 file:text-foreground" /><span className="mt-1 block normal-case">Upload a fresh project archive for every code update.</span></label>}
            {app.source_type === 'github' && <div className="border-l-2 border-hairline pl-3 text-xs normal-case"><p>Edit your code and push to this repository branch to update the app. You can also manually redeploy the latest commit here.</p>{app.webhook_url && <p className="mt-2 break-all text-muted">For automatic deploys, add this URL as a GitHub repository webhook with push events: <code className="text-foreground">{app.webhook_url}</code></p>}</div>}
            <div className="flex flex-wrap gap-2"><button disabled={busyId === app.id} onClick={() => void saveAndRedeploy(app)} className="btn-brutalist-vermilion px-4 py-2 text-xs disabled:opacity-50">{busyId === app.id ? 'BUILDING & DEPLOYING…' : 'SAVE & REDEPLOY'}</button><button onClick={() => { setSettingsFor(''); setSettingsDraft(null); }} className="border border-hairline px-4 py-2 text-xs">CANCEL</button></div>
          </div>}
        </div>
        <div className="flex flex-wrap items-start gap-2">{app.state === 'running' ? <button disabled={busyId === app.id} title="Stop app" onClick={() => void action(app.id, () => apiStopApp(app.id), 'Application stopped.')} className="border border-hairline p-2 hover:border-vermilion disabled:opacity-50"><Square size={15}/></button> : <button disabled={busyId === app.id} title="Deploy app" onClick={() => void action(app.id, () => apiDeployApp(app.id), 'Deployment requested.')} className="border border-hairline p-2 hover:border-vermilion disabled:opacity-50"><Play size={15}/></button>}<button disabled={busyId === app.id} title="Configure build, runtime and source" onClick={() => editSettings(app)} className="border border-hairline p-2 hover:border-vermilion disabled:opacity-50"><Settings2 size={15}/></button><button disabled={busyId === app.id} title="Restart app" onClick={() => void action(app.id, () => apiRestartApp(app.id), 'Restart requested.')} className="border border-hairline p-2 hover:border-vermilion disabled:opacity-50"><RefreshCw size={15}/></button><button title="View runtime logs" onClick={() => void showLogs(app)} className="border border-hairline p-2 hover:border-vermilion"><FileText size={15}/></button><button disabled={busyId === app.id} title="Delete app" onClick={() => { if (confirm(`Permanently delete ${app.name}?`)) void action(app.id, () => apiDeleteApp(app.id), 'Application deleted.'); }} className="border border-hairline p-2 text-red-300 hover:border-red-400 disabled:opacity-50"><Trash2 size={15}/></button></div>
      </li>)}</ul>}
      <p className="mt-6 text-xs text-muted normal-case">Logs here are runtime container logs. Build logs and deployment history are not yet exposed as a complete user-facing timeline.</p>
    </section>
  </main>;
}

export default function AppsPage() {
  return (
    <Suspense fallback={<main className="min-h-screen bg-[#060606] text-[#F3F3EF] font-mono p-10"><p className="text-sm text-muted">Loading applications...</p></main>}>
      <AppsPageContent />
    </Suspense>
  );
}
