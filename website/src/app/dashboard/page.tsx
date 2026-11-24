'use client';

import React, { useState, useEffect, useCallback } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import {
  AppDeployment,
  DatabaseInstance,
  Project,
  SubscriptionResponse,
  CreditBalance,
  CreditPack,
  User,
  getUser,
  getToken,
  clearAuth,
  apiGetMe,
  apiGetSubscription,
  apiGetCredits,
  apiGetCreditPacks,
  apiCheckoutPack,
  apiGetApps,
  apiCreateApp,
  apiUploadAppSource,
  apiDeployApp,
  apiRestartApp,
  apiStopApp,
  apiDeleteApp,
  apiGetAppLogs,
  AppLogType,
  apiGetDatabases,
  apiCreateDatabase,
  apiStartDatabase,
  apiStopDatabase,
  apiRestartDatabase,
  apiDeleteDatabase,
  apiGetProjects,
  apiCreateProject,
  CreateAppPayload,
  CreateDatabasePayload,
} from '@/lib/api';

export default function DashboardPage() {
  const router = useRouter();

  // User & Data state
  const [user, setUser] = useState<User | null>(null);
  const [subData, setSubData] = useState<SubscriptionResponse | null>(null);
  const [credits, setCredits] = useState<CreditBalance | null>(null);
  const [creditPacks, setCreditPacks] = useState<CreditPack[]>([]);
  const [apps, setApps] = useState<AppDeployment[]>([]);
  const [databases, setDatabases] = useState<DatabaseInstance[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [deletingAppId, setDeletingAppId] = useState<string | null>(null);

  // Active view tab: 'apps' | 'databases' | 'wallet' | 'limits'
  const [activeTab, setActiveTab] = useState<'apps' | 'databases' | 'wallet' | 'limits'>('apps');

  // Modals state
  const [showDeployModal, setShowDeployModal] = useState(false);
  const [showDbModal, setShowDbModal] = useState(false);
  const [showWalletModal, setShowWalletModal] = useState(false);
  const [logsModalApp, setLogsModalApp] = useState<AppDeployment | null>(null);
  const [appLogs, setAppLogs] = useState<string[]>([]);
  const [loadingLogs, setLoadingLogs] = useState(false);
  const [logsType, setLogsType] = useState<AppLogType>('build');

  // Create App Form State
  const [appName, setAppName] = useState('');
  const [sourceType, setSourceType] = useState<'github' | 'upload' | 'docker'>('github');
  const [deploymentKind, setDeploymentKind] = useState('dockerfile');
  const [sourceFile, setSourceFile] = useState<File | null>(null);
  const [customImage, setCustomImage] = useState('');
  const [githubUrl, setGithubUrl] = useState('');
  const [githubBranch, setGithubBranch] = useState('main');
  const [appPort, setAppPort] = useState(8000);
  const [appRam, setAppRam] = useState(512);
  const [creatingApp, setCreatingApp] = useState(false);
  const [appError, setAppError] = useState<string | null>(null);

  // Create Database Form State
  const [dbName, setDbName] = useState('');
  const [dbEngine, setDbEngine] = useState<'postgresql' | 'redis' | 'mysql'>('postgresql');
  const [dbRam, setDbRam] = useState(512);
  const [creatingDb, setCreatingDb] = useState(false);
  const [dbError, setDbError] = useState<string | null>(null);
  const [createdDbResult, setCreatedDbResult] = useState<any>(null);

  // Copy indicator state
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const handleCopy = (text: string, id: string) => {
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  // Load all dashboard data
  const loadDashboardData = useCallback(async () => {
    try {
      const [subRes, creditsRes, packsRes, appsRes, dbsRes, projsRes, meRes] = await Promise.allSettled([
        apiGetSubscription(),
        apiGetCredits(),
        apiGetCreditPacks(),
        apiGetApps(),
        apiGetDatabases(),
        apiGetProjects(),
        apiGetMe(),
      ]);

      if (subRes.status === 'fulfilled') setSubData(subRes.value);
      if (creditsRes.status === 'fulfilled') setCredits(creditsRes.value);
      if (packsRes.status === 'fulfilled') setCreditPacks(packsRes.value);
      if (appsRes.status === 'fulfilled') setApps(appsRes.value);
      if (dbsRes.status === 'fulfilled') setDatabases(dbsRes.value);
      if (projsRes.status === 'fulfilled') setProjects(projsRes.value);
      if (meRes.status === 'fulfilled') setUser(meRes.value);
    } catch (err) {
      console.error('Failed to load dashboard data:', err);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    const token = getToken();
    const currentUser = getUser();
    if (!token) {
      router.push('/login');
      return;
    }
    setUser(currentUser);
    loadDashboardData();
  }, [router, loadDashboardData]);

  const hasPendingDeployments = apps.some((app) => app.state === 'created' || app.state === 'building');
  useEffect(() => {
    if (!hasPendingDeployments) return;
    let active = true;
    const refreshDeployments = async () => {
      try {
        const latest = await apiGetApps();
        if (active) setApps(latest);
      } catch {
        // Keep the last known deployment state during temporary API interruptions.
      }
    };
    const timer = window.setInterval(() => void refreshDeployments(), 3000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [hasPendingDeployments]);

  const handleRefresh = () => {
    setRefreshing(true);
    loadDashboardData();
  };

  const handleLogout = () => {
    clearAuth();
    router.push('/login');
  };

  // Quotas
  const maxApps = subData?.entitlements?.max_apps ?? 3;
  const publishedAppsCount = apps.length;
  const isUnlimitedApps = maxApps === -1;
  const appsLeft = isUnlimitedApps ? 'UNLIMITED' : Math.max(0, maxApps - publishedAppsCount);

  const maxDbs = subData?.entitlements?.max_databases ?? 1;
  const currentDbsCount = databases.length;
  const isUnlimitedDbs = maxDbs === -1;
  const dbsLeft = isUnlimitedDbs ? 'UNLIMITED' : Math.max(0, maxDbs - currentDbsCount);

  // Handlers
  const handleCreateApp = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!appName.trim()) {
      setAppError('APPLICATION IDENTIFIER REQUIRED.');
      return;
    }

    if (!isUnlimitedApps && publishedAppsCount >= maxApps) {
      setAppError(`QUOTA REACHED (${maxApps}/${maxApps}). UPGRADE PLAN TO DEPLOY MORE CONTAINERS.`);
      return;
    }

    setCreatingApp(true);
    setAppError(null);

    let chosenImage = customImage.trim();
    let chosenPort = Number(appPort) || 8000;
    if (!Number.isInteger(chosenPort) || chosenPort < 1 || chosenPort > 65535) {
      setAppError('INTERNAL PORT MUST BE BETWEEN 1 AND 65535.');
      setCreatingApp(false);
      return;
    }
    if (!Number.isInteger(appRam) || appRam < 128) {
      setAppError('ALLOCATED RAM MUST BE AT LEAST 128 MB.');
      setCreatingApp(false);
      return;
    }
    let chosenSource = 'docker_image';
    let chosenGithub: string | undefined = undefined;
    if (sourceType === 'github') {
      if (!githubUrl.trim()) {
        setAppError('GITHUB REPOSITORY URL REQUIRED.');
        setCreatingApp(false);
        return;
      }
      chosenSource = 'github';
      chosenGithub = githubUrl.trim();
      chosenImage = '';
    } else if (sourceType === 'upload') {
      if (!sourceFile) {
        setAppError('SELECT A ZIP OR TAR.GZ SOURCE ARCHIVE.');
        setCreatingApp(false);
        return;
      }
      chosenSource = 'upload';
      chosenImage = '';
    } else {
      if (!chosenImage) {
        setAppError('DOCKER IMAGE DESIGNATION REQUIRED.');
        setCreatingApp(false);
        return;
      }
    }

    try {
      const payload: CreateAppPayload = {
        name: appName.trim().toLowerCase().replace(/\s+/g, '-'),
        source_type: chosenSource,
        deployment_kind: sourceType === 'docker' ? 'docker_image' : deploymentKind,
        docker_image: chosenImage || undefined,
        github_repo_url: chosenGithub,
        github_branch: githubBranch,
        internal_port: chosenPort,
        ram_limit_mb: appRam,
      };

      const newApp = await apiCreateApp(payload);

      if (sourceType === 'upload' && sourceFile) {
        await apiUploadAppSource(newApp.id, sourceFile);
        await apiDeployApp(newApp.id);
      }

      setShowDeployModal(false);
      setAppName('');
      setCustomImage('');
      setGithubUrl('');
      setSourceFile(null);
      await loadDashboardData();
    } catch (err: any) {
      setAppError(err?.message || 'FAILED TO INITIALIZE CONTAINER DEPLOYMENT.');
    } finally {
      setCreatingApp(false);
    }
  };

  const handleCreateDb = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!dbName.trim()) {
      setDbError('DATABASE INSTANCE NAME REQUIRED.');
      return;
    }

    if (!isUnlimitedDbs && currentDbsCount >= maxDbs) {
      setDbError(`DATABASE QUOTA REACHED (${maxDbs}/${maxDbs}). UPGRADE TO PRO.`);
      return;
    }

    setCreatingDb(true);
    setDbError(null);

    try {
      let targetProjectId = projects[0]?.id;
      if (!targetProjectId) {
        const newProj = await apiCreateProject('Default Project');
        targetProjectId = newProj.id;
        setProjects([newProj]);
      }

      const versionMap: Record<string, string> = {
        postgresql: '16',
        redis: '7',
        mysql: '8',
      };

      const payload: CreateDatabasePayload = {
        name: dbName.trim().toLowerCase().replace(/\s+/g, '-'),
        engine: dbEngine,
        version: versionMap[dbEngine] || 'latest',
        ram_limit_mb: dbRam,
        project_id: targetProjectId,
      };

      const result = await apiCreateDatabase(payload);
      setCreatedDbResult(result);
      await loadDashboardData();
    } catch (err: any) {
      setDbError(err?.message || 'DATABASE PROVISIONING FAILED.');
    } finally {
      setCreatingDb(false);
    }
  };

  const handleRestartApp = async (id: string) => {
    try {
      await apiRestartApp(id);
      await loadDashboardData();
    } catch (err: any) {
      alert(`Restart failed: ${err?.message}`);
    }
  };

  const handleStopApp = async (id: string) => {
    try {
      await apiStopApp(id);
      await loadDashboardData();
    } catch (err: any) {
      alert(`Stop failed: ${err?.message}`);
    }
  };

  const handleDeleteApp = async (id: string, name: string) => {
    if (!confirm(`CONFIRM: PERMANENTLY DESTROY CONTAINER "${name}"?`)) return;
    setDeletingAppId(id);
    try {
      await apiDeleteApp(id);
      await loadDashboardData();
    } catch (err: any) {
      alert(`Delete failed: ${err?.message}`);
    } finally {
      setDeletingAppId(null);
    }
  };

  const handleViewLogs = async (app: AppDeployment) => {
    setLogsModalApp(app);
    setLogsType('build');
    setAppLogs([]);
  };

  useEffect(() => {
    if (!logsModalApp) return;
    let active = true;
    const refreshLogs = async () => {
      setLoadingLogs(true);
      try {
        const res = await apiGetAppLogs(logsModalApp.id, logsType);
        const lines = Array.isArray(res) ? res : res?.lines || res?.logs || [];
        if (active) {
          setAppLogs(lines.length ? lines : [
            logsType === 'build'
              ? '[BUILD]: Build output will appear here when available.'
              : logsType === 'runtime'
                ? '[RUNTIME]: No container output yet. It appears after the app starts.'
                : '[CRASH]: No failed deployment output recorded.',
          ]);
        }
      } catch (error: any) {
        if (active) setAppLogs([`[ERROR]: ${error?.message || 'Unable to fetch deployment logs.'}`]);
      } finally {
        if (active) setLoadingLogs(false);
      }
    };
    void refreshLogs();
    const timer = window.setInterval(() => void refreshLogs(), 2500);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [logsModalApp, logsType]);

  const handleBuyPack = async (packId: string) => {
    try {
      const res = await apiCheckoutPack(packId);
      if (res && res.checkout_url) {
        window.location.href = res.checkout_url;
        return;
      }
    } catch (err: any) {
      alert(`Checkout failed: ${err?.message || 'Unknown error'}`);
    }
  };

  const handleStartDb = async (id: string) => {
    try {
      await apiStartDatabase(id);
      await loadDashboardData();
    } catch (err: any) {
      alert(`Failed to start: ${err?.message}`);
    }
  };

  const handleStopDb = async (id: string) => {
    try {
      await apiStopDatabase(id);
      await loadDashboardData();
    } catch (err: any) {
      alert(`Failed to stop: ${err?.message}`);
    }
  };

  const handleRestartDb = async (id: string) => {
    try {
      await apiRestartDatabase(id);
      await loadDashboardData();
    } catch (err: any) {
      alert(`Failed to restart: ${err?.message}`);
    }
  };

  const handleDeleteDb = async (id: string, name: string) => {
    if (!confirm(`CONFIRM: PERMANENTLY DESTROY DATABASE "${name}"? DATA WILL BE IRRECOVERABLE.`)) return;
    try {
      await apiDeleteDatabase(id);
      await loadDashboardData();
    } catch (err: any) {
      alert(`Failed to delete: ${err?.message}`);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-[#060606] text-[#F3F3EF] flex flex-col items-center justify-center font-mono">
        <div className="hud-micro text-vermilion mb-2 flex items-center gap-2">
          <span className="w-2 h-2 bg-vermilion inline-block animate-ping" />
          <span>LOADING ACCOUNT...</span>
        </div>
        <div className="hud-micro text-muted">FETCHING PROJECTS AND USAGE</div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#060606] text-[#F3F3EF] flex flex-col font-mono selection:bg-[#E63900] selection:text-[#F3F3EF]">
      {/* Top Console Navigation Bar */}
      <header className="sticky top-0 z-40 border-b border-hairline bg-[#060606]/95 backdrop-blur-md px-5 sm:px-8 py-3.5 flex flex-wrap items-center justify-between gap-4">
        {/* Left: Brand & System Header */}
        <div className="flex items-center gap-4">
          <Link href="/" className="hud-micro text-foreground font-bold flex items-center gap-2 hover:text-vermilion transition-colors">
            <span className="w-2 h-2 bg-vermilion inline-block" />
            <span>BLOCKHOST // SYS.CONSOLE</span>
          </Link>
          <span className="hidden sm:inline-block hud-micro text-muted">
            PLATFORM: BLOCKHOST CLOUD
          </span>
        </div>

        <nav aria-label="Dashboard sections" className="flex items-center gap-3 hud-micro text-muted">
          <Link href="/dashboard/apps" className="hover:text-foreground">APPS</Link>
          <Link href="/dashboard/databases" className="hover:text-foreground">DATABASES</Link>
          <Link href="/dashboard/vps" className="hover:text-foreground">VPS</Link>
          <Link href="/dashboard/plans" className="hover:text-foreground">PLANS</Link>
        </nav>

        {/* Right: Telemetry & User Controls */}
        <div className="flex items-center gap-3">
          <div className="hidden md:flex items-center gap-2 border border-hairline bg-[#0E0E0E] px-3 py-1 hud-micro">
            <span className="pulse-vermilion inline-block w-1.5 h-1.5 bg-vermilion" />
            <span className="text-foreground">ACCOUNT</span>
            <span className="text-muted">// USAGE STATUS</span>
          </div>

          <button
            onClick={() => setActiveTab('wallet')}
            className="hud-micro border border-hairline bg-[#0E0E0E] px-3 py-1 hover:border-vermilion transition-colors"
          >
            CREDITS: <span className="text-vermilion font-bold">{credits?.balance ?? user?.blockcoin_balance ?? 0}</span> <span className="text-muted text-[9px]">($0.01/CREDIT)</span>
          </button>

          <button
            onClick={handleRefresh}
            disabled={refreshing}
            className="btn-brutalist px-3 py-1 text-[10px] font-bold"
            title="Refresh cluster data"
          >
            {refreshing ? '[ SYNCING... ]' : '[ SYNC ]'}
          </button>

          <button
            onClick={handleLogout}
            className="btn-brutalist px-3 py-1 text-[10px] text-muted hover:text-vermilion hover:border-vermilion"
          >
            [ LOGOUT ]
          </button>
        </div>
      </header>

      {/* Main Console Layout */}
      <div className="flex-1 px-5 sm:px-8 py-8 max-w-7xl w-full mx-auto space-y-8">
        {/* System Status Eyebrow Row */}
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 border-b border-hairline pb-6">
          <div>
            <div className="hud-micro text-vermilion mb-1">
              OPERATOR: {user?.email || 'DEV@BLOCKHOST.IO'}
            </div>
            <h1 className="font-display font-bold text-3xl sm:text-4xl text-foreground uppercase tracking-tight">
              AUTONOMOUS CLUSTER MANAGER
            </h1>
            <p className="hud-micro text-muted mt-1 normal-case text-xs">
              Direct telemetry into self-healing microVMs, PostgreSQL databases, and edge routers.
            </p>
          </div>

          {/* Quick Trigger Buttons */}
          <div className="flex items-center gap-3">
            <Link href="/dashboard/apps" className="btn-brutalist px-4 py-2.5 text-xs font-bold">
              [ MANAGE APPS ]
            </Link>
            <Link href="/dashboard/domains" className="btn-brutalist px-4 py-2.5 text-xs font-bold">
              [ DOMAINS ]
            </Link>
            <button
              onClick={() => {
                setShowDeployModal(true);
                setAppError(null);
              }}
              className="btn-brutalist-vermilion px-4 py-2.5 text-xs font-bold"
            >
              [ + DEPLOY APPLICATION ]
            </button>
            <button
              onClick={() => {
                setShowDbModal(true);
                setDbError(null);
                setCreatedDbResult(null);
              }}
              className="btn-brutalist px-4 py-2.5 text-xs font-bold"
            >
              [ + PROVISION DATABASE ]
            </button>
          </div>
        </div>

        {/* Tab Navigation */}
        <div className="flex border-b border-hairline gap-2 overflow-x-auto pb-px">
          <button
            onClick={() => setActiveTab('apps')}
            className={`px-4 py-2 text-xs font-mono uppercase tracking-wider transition-all border-b-2 ${
              activeTab === 'apps'
                ? 'border-vermilion text-foreground font-bold bg-white/[0.02]'
                : 'border-transparent text-muted hover:text-foreground'
            }`}
          >
            01 // APPLICATIONS [{apps.length}/{isUnlimitedApps ? '∞' : maxApps}]
          </button>
          <button
            onClick={() => setActiveTab('databases')}
            className={`px-4 py-2 text-xs font-mono uppercase tracking-wider transition-all border-b-2 ${
              activeTab === 'databases'
                ? 'border-vermilion text-foreground font-bold bg-white/[0.02]'
                : 'border-transparent text-muted hover:text-foreground'
            }`}
          >
            02 // DATABASES [{databases.length}/{isUnlimitedDbs ? '∞' : maxDbs}]
          </button>
          <button
            onClick={() => setActiveTab('wallet')}
            className={`px-4 py-2 text-xs font-mono uppercase tracking-wider transition-all border-b-2 ${
              activeTab === 'wallet'
                ? 'border-vermilion text-foreground font-bold bg-white/[0.02]'
                : 'border-transparent text-muted hover:text-foreground'
            }`}
          >
            03 // WALLET &amp; CREDITS [{credits?.balance ?? 0}]
          </button>
          <button
            onClick={() => setActiveTab('limits')}
            className={`px-4 py-2 text-xs font-mono uppercase tracking-wider transition-all border-b-2 ${
              activeTab === 'limits'
                ? 'border-vermilion text-foreground font-bold bg-white/[0.02]'
                : 'border-transparent text-muted hover:text-foreground'
            }`}
          >
            04 // QUOTAS &amp; HARDWARE SPECS
          </button>
        </div>

        {/* ============================================================== */}
        {/* TAB 01: APPLICATIONS                                           */}
        {/* ============================================================== */}
        {activeTab === 'apps' && (
          <div className="space-y-6">
            <div className="flex items-center justify-between hud-micro text-muted">
              <span>ACTIVE GVISOR ENCLAVES // AUTOHEALER ACTIVE</span>
              <span>SLOTS AVAILABLE: {appsLeft}</span>
            </div>

            {apps.length === 0 ? (
              <div className="border border-hairline bg-[#0A0A0A] p-12 text-center space-y-4">
                <div className="hud-micro text-vermilion font-bold">[ NO WORKLOADS DEPLOYED ]</div>
                <h3 className="font-display font-bold text-xl uppercase text-foreground">
                  The cluster has no active containers
                </h3>
                <p className="hud-micro text-muted max-w-md mx-auto normal-case text-xs">
                  Deploy a Python FastAPI microservice, Next.js web application, or custom Docker image.
                </p>
                <button
                  onClick={() => setShowDeployModal(true)}
                  className="btn-brutalist-vermilion px-5 py-2.5 text-xs font-bold mt-2"
                >
                  [ DEPLOY FIRST CONTAINER ]
                </button>
              </div>
            ) : (
              <div className="border border-hairline overflow-x-auto">
                <table className="w-full text-left font-mono border-collapse min-w-[760px]">
                  <thead>
                    <tr className="border-b border-hairline bg-[#0E0E0E] hud-micro text-muted">
                      <th className="p-4 font-semibold">APPLICATION &amp; INGESTION</th>
                      <th className="p-4 font-semibold">STATE // AUTOHEAL</th>
                      <th className="p-4 font-semibold">PORT &amp; PUBLIC URL</th>
                      <th className="p-4 font-semibold">ENCLAVE LIMITS</th>
                      <th className="p-4 font-semibold text-right">ACTIONS</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-hairline">
                    {apps.map((app) => {
                      const isRunning = app.state === 'running';
                      const isSuspended = app.state === 'suspended';
                      const isBuilding = app.state === 'building' || app.state === 'created';
                      const isError = app.state === 'error' || app.state === 'crash_loop';

                      return (
                        <tr key={app.id} className="hover:bg-white/[0.02] transition-colors">
                          <td className="p-4">
                            <div className="font-bold text-foreground text-sm flex items-center gap-2">
                              <Link href={`/dashboard/apps?settings=${encodeURIComponent(app.id)}`} className="hover:text-vermilion hover:underline underline-offset-4" title={`Manage ${app.name}`}>
                                {app.name}
                              </Link>
                              <span className="hud-micro text-[9px] text-muted border border-hairline px-1.5 py-0.2">
                                {app.source_type}
                              </span>
                            </div>
                            <div className="hud-micro text-muted text-[10px] mt-1 truncate max-w-xs">
                              {app.docker_image || app.github_repo_url || 'gVisor microVM'}
                            </div>
                          </td>

                          <td className="p-4 font-mono text-xs">
                            {isRunning && (
                              <span className="text-foreground font-bold flex items-center gap-1.5">
                                <span className="w-1.5 h-1.5 bg-vermilion inline-block" />
                                [ ACTIVE // RUNNING ]
                              </span>
                            )}
                            {isSuspended && (
                              <span className="text-muted font-bold flex items-center gap-1.5">
                                <span className="w-1.5 h-1.5 bg-amber-500 inline-block" />
                                [ SLEEPING // 0 WATTS ]
                              </span>
                            )}
                            {isBuilding && (
                              <div className="text-muted font-bold flex items-start gap-1.5">
                                <span className="w-1.5 h-1.5 mt-1 bg-foreground inline-block animate-pulse shrink-0" />
                                <span>
                                  <span className="block">[ {app.state === 'created' ? 'QUEUED' : 'IN PROGRESS'} ]</span>
                                  <span className="block mt-1 max-w-[190px] text-[10px] font-normal normal-case leading-relaxed">
                                    {app.build_progress || (app.state === 'created'
                                      ? 'Waiting for a worker to pick up this deployment'
                                      : app.source_type === 'github'
                                        ? 'Cloning source from GitHub'
                                        : 'Preparing the application container')}
                                  </span>
                                </span>
                              </div>
                            )}
                            {isError && (
                              <span className="text-vermilion font-bold flex items-center gap-1.5">
                                <span className="w-1.5 h-1.5 bg-vermilion inline-block" />
                                [ PANIC // RECOVERING ]
                              </span>
                            )}
                          </td>

                          <td className="p-4 font-mono text-xs">
                            <div className="text-muted text-[10px]">PORT {app.internal_port}</div>
                            {app.public_url ? (
                              <a
                                href={app.public_url}
                                target="_blank"
                                rel="noreferrer"
                                className="text-foreground hover:text-vermilion underline decoration-hairline text-xs font-semibold block mt-0.5"
                              >
                                {app.public_url} ↗
                              </a>
                            ) : (
                              <span className="text-muted text-xs">Awaiting Ingress TLS</span>
                            )}
                          </td>

                          <td className="p-4 font-mono text-xs text-muted">
                            <div>{app.ram_limit_mb}MB RAM</div>
                            <div className="text-[10px]">{app.cpu_limit || 1} DEDICATED VCPU</div>
                          </td>

                          <td className="p-4 text-right">
                            <div className="flex items-center justify-end gap-2">
                              <button
                                onClick={() => handleViewLogs(app)}
                                className="btn-brutalist px-2.5 py-1 text-[10px]"
                                title="View container logs"
                              >
                                [ LOGS ]
                              </button>
                              <button
                                onClick={() => handleRestartApp(app.id)}
                                className="btn-brutalist px-2.5 py-1 text-[10px]"
                                title="Restart container"
                              >
                                [ RESTART ]
                              </button>
                              <button
                                onClick={() => (isRunning ? handleStopApp(app.id) : apiDeployApp(app.id).then(loadDashboardData))}
                                className="btn-brutalist px-2.5 py-1 text-[10px]"
                              >
                                {isRunning ? '[ STOP ]' : '[ WAKE ]'}
                              </button>
                              <button
                                disabled={deletingAppId === app.id}
                                onClick={() => handleDeleteApp(app.id, app.name)}
                                className="btn-brutalist px-2.5 py-1 text-[10px] text-muted hover:text-vermilion hover:border-vermilion disabled:opacity-50"
                                title="Delete container"
                              >
                                {deletingAppId === app.id ? '[ STOPPING & DELETING… ]' : '[ × ]'}
                              </button>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {/* ============================================================== */}
        {/* TAB 02: DATABASES                                              */}
        {/* ============================================================== */}
        {activeTab === 'databases' && (
          <div className="space-y-6">
            <div className="flex items-center justify-between hud-micro text-muted">
              <span>MANAGED POSTGRESQL &amp; REDIS CLUSTERS</span>
              <span>SLOTS AVAILABLE: {dbsLeft}</span>
            </div>

            {databases.length === 0 ? (
              <div className="border border-hairline bg-[#0A0A0A] p-12 text-center space-y-4">
                <div className="hud-micro text-vermilion font-bold">[ NO MANAGED DATABASES ]</div>
                <h3 className="font-display font-bold text-xl uppercase text-foreground">
                  Zero active database clusters
                </h3>
                <p className="hud-micro text-muted max-w-md mx-auto normal-case text-xs">
                  Spin up an isolated PostgreSQL 16 or Redis 7 instance with high-speed NVMe storage.
                </p>
                <button
                  onClick={() => setShowDbModal(true)}
                  className="btn-brutalist-vermilion px-5 py-2.5 text-xs font-bold mt-2"
                >
                  [ PROVISION FIRST DATABASE ]
                </button>
              </div>
            ) : (
              <div className="border border-hairline overflow-x-auto">
                <table className="w-full text-left font-mono border-collapse min-w-[760px]">
                  <thead>
                    <tr className="border-b border-hairline bg-[#0E0E0E] hud-micro text-muted">
                      <th className="p-4 font-semibold">INSTANCE &amp; ENGINE</th>
                      <th className="p-4 font-semibold">HOST &amp; PORT</th>
                      <th className="p-4 font-semibold">MEMORY ENCLAVE</th>
                      <th className="p-4 font-semibold">CONNECTION URI</th>
                      <th className="p-4 font-semibold text-right">ACTIONS</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-hairline">
                    {databases.map((db) => {
                      const connUri = db.connection_url || (
                        db.engine === 'redis'
                          ? `redis://default:••••@${db.internal_hostname}:${db.internal_port}/0`
                          : `${db.engine}://${db.db_username || 'user'}:••••@${db.internal_hostname}:${db.internal_port}/${db.db_name}`
                      );
                      const isCopied = copiedId === db.id;

                      return (
                        <tr key={db.id} className="hover:bg-white/[0.02] transition-colors">
                          <td className="p-4">
                            <Link href={`/dashboard/databases/${db.id}`} className="font-bold text-foreground text-sm hover:text-vermilion underline underline-offset-4 decoration-hairline">
                              {db.name}
                            </Link>
                            <div className="hud-micro text-vermilion text-[10px] mt-0.5 uppercase">
                              {db.engine} v{db.version}
                            </div>
                          </td>

                          <td className="p-4 font-mono text-xs text-muted">
                            <div className="text-foreground">{db.internal_hostname || 'localhost'}</div>
                            <div className="text-[10px]">PORT {db.internal_port}</div>
                          </td>

                          <td className="p-4 font-mono text-xs text-muted">
                            <div>{db.ram_limit_mb}MB RAM</div>
                            <div className="text-[10px]">PERSISTENT NVME</div>
                          </td>

                          <td className="p-4 font-mono text-xs">
                            <button
                              onClick={() => handleCopy(db.connection_url || connUri, db.id)}
                              className="btn-brutalist px-3 py-1 text-[10px] flex items-center gap-1.5"
                            >
                              <span>{isCopied ? '[ COPIED URI ]' : '[ COPY CONNECTION URI ]'}</span>
                            </button>
                          </td>

                          <td className="p-4 text-right">
                            <div className="flex items-center justify-end gap-2">
                              <button
                                onClick={() => handleRestartDb(db.id)}
                                className="btn-brutalist px-2.5 py-1 text-[10px]"
                              >
                                [ RESTART ]
                              </button>
                              <button
                                onClick={() => (db.state === 'running' ? handleStopDb(db.id) : handleStartDb(db.id))}
                                className="btn-brutalist px-2.5 py-1 text-[10px]"
                              >
                                {db.state === 'running' ? '[ STOP ]' : '[ START ]'}
                              </button>
                              <button
                                onClick={() => handleDeleteDb(db.id, db.name)}
                                className="btn-brutalist px-2.5 py-1 text-[10px] text-muted hover:text-vermilion hover:border-vermilion"
                              >
                                [ × ]
                              </button>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {/* ============================================================== */}
        {/* TAB 03: WALLET & CREDITS                                       */}
        {/* ============================================================== */}
        {activeTab === 'wallet' && (
          <div className="space-y-8">
            {/* Balance Overview Card */}
            <div className="border border-hairline bg-[#0A0A0A] p-6 sm:p-8">
              <div className="hud-micro text-vermilion mb-1">// ACCOUNT WALLET (100 CREDITS = $1.00 USD)</div>
              <div className="flex flex-col sm:flex-row sm:items-baseline justify-between gap-4">
                <div>
                  <div className="font-display font-bold text-4xl sm:text-5xl text-foreground">
                    {credits?.balance ?? user?.blockcoin_balance ?? 0}
                  </div>
                  <div className="hud-micro text-muted mt-1">
                    ESTIMATED VALUE: ~${credits?.usd_value != null ? Number(credits.usd_value).toFixed(2) : (((credits?.balance ?? user?.blockcoin_balance ?? 0) / 100).toFixed(2))} USD
                  </div>
                </div>

                <div className="hud-micro text-muted text-xs max-w-sm normal-case">
                  Credits are account balance units. 100 credits equal USD $1.00. Services show their usage and charges in credits.
                </div>
              </div>
            </div>

            {/* Credit Packs Grid */}
            <div>
              <div className="hud-micro text-muted mb-4">// SELECT REPLENISHMENT BUNDLE (100 CREDITS = $1.00 USD)</div>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
                {[
                  { id: 'starter', credits: 1000, usd: 10, tag: 'STARTER' },
                  { id: 'growth', credits: 5000, usd: 50, tag: 'GROWTH' },
                  { id: 'scale', credits: 10000, usd: 100, tag: 'SCALE' },
                ].map((pack) => (
                  <div key={pack.id} className="border border-hairline bg-[#0E0E0E] p-6 flex flex-col justify-between space-y-6">
                    <div>
                      <div className="hud-micro text-vermilion text-[10px]">{pack.tag}</div>
                      <div className="font-display font-bold text-3xl text-foreground mt-2">
                        {pack.credits.toLocaleString()} CREDITS
                      </div>
                      <div className="hud-micro text-muted text-xs mt-1">
                        ${pack.usd} USD
                      </div>
                    </div>

                    <button
                      onClick={() => handleBuyPack(pack.id)}
                      className="w-full btn-brutalist-vermilion py-2.5 text-xs font-bold"
                    >
                      [ ACQUIRE PACK // ${pack.usd} ]
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* ============================================================== */}
        {/* TAB 04: QUOTAS & SPECS                                         */}
        {/* ============================================================== */}
        {activeTab === 'limits' && (
          <div className="space-y-6">
            <div className="border border-hairline bg-[#0A0A0A] p-6 sm:p-8">
              <div className="hud-micro text-vermilion mb-1">// HARDWARE QUOTAS &amp; ENCLAVE SPECS</div>
              <h3 className="font-display font-bold text-2xl text-foreground uppercase">
                Active Subscription Plan: {subData?.plan?.name || 'BUILDER TIER'}
              </h3>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mt-8 pt-6 border-t border-hairline">
                <div>
                  <div className="hud-micro text-muted">RAM LIMIT PER MICROVM</div>
                  <div className="font-display font-bold text-2xl text-foreground mt-1">
                    {subData?.entitlements?.max_ram_mb_per_app || 4096} MB
                  </div>
                  <div className="hud-micro text-muted text-[10px] mt-0.5">DEDICATED HOST RAM</div>
                </div>
                <div>
                  <div className="hud-micro text-muted">COMPUTE TIME INCLUDED</div>
                  <div className="font-display font-bold text-2xl text-foreground mt-1">
                    {subData?.entitlements?.included_compute_gb_hr || 750} GB-HRS
                  </div>
                  <div className="hud-micro text-muted text-[10px] mt-0.5">MONTHLY ROLLING POOL</div>
                </div>
                <div>
                  <div className="hud-micro text-muted">BANDWIDTH EGRESS</div>
                  <div className="font-display font-bold text-2xl text-foreground mt-1">
                    {subData?.entitlements?.included_bandwidth_gb || 100} GB
                  </div>
                  <div className="hud-micro text-muted text-[10px] mt-0.5">GLOBAL ANYCAST INGRESS</div>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* ============================================================== */}
      {/* MODAL 01: CREATE APPLICATION                                   */}
      {/* ============================================================== */}
      {showDeployModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/85 backdrop-blur-md">
          <div className="w-full max-w-lg border border-hairline bg-[#0C0C0C] p-6 sm:p-8 space-y-6">
            <div className="flex items-center justify-between border-b border-hairline pb-4">
              <div>
                <div className="hud-micro text-vermilion">// INITIALIZE NEW RUNTIME</div>
                <h3 className="font-display font-bold text-xl uppercase text-foreground">
                  Deploy Application
                </h3>
              </div>
              <button
                onClick={() => setShowDeployModal(false)}
                className="hud-micro text-muted hover:text-foreground"
              >
                [ CLOSE × ]
              </button>
            </div>

            {appError && (
              <div className="p-3 border border-vermilion bg-vermilion/10 text-vermilion hud-micro font-bold">
                [ ERROR ]: {appError}
              </div>
            )}

            <form onSubmit={handleCreateApp} className="space-y-4">
              <div>
                <label className="block hud-micro text-muted mb-1 font-bold">
                  APPLICATION IDENTIFIER
                </label>
                <input
                  type="text"
                  value={appName}
                  onChange={(e) => setAppName(e.target.value)}
                  placeholder="my-fastapi-service"
                  required
                  className="w-full bg-[#141414] border border-hairline px-3 py-2 text-xs text-foreground placeholder:text-muted/60 focus:border-foreground focus:outline-none font-mono"
                />
              </div>

              <div>
                <label className="block hud-micro text-muted mb-1 font-bold">
                  INGESTION SOURCE TYPE
                </label>
                <div className="grid grid-cols-3 gap-2">
                  {(['github', 'upload', 'docker'] as const).map((t) => (
                    <button
                      key={t}
                      type="button"
                      onClick={() => setSourceType(t)}
                      className={`py-2 text-[10px] font-mono uppercase tracking-wider border transition-colors ${
                        sourceType === t
                          ? 'border-vermilion bg-[#1A1A1A] text-foreground font-bold'
                          : 'border-hairline text-muted hover:text-foreground'
                      }`}
                    >
                      {t}
                    </button>
                  ))}
                </div>
              </div>

              {(sourceType === 'github' || sourceType === 'upload') && (
                <div>
                  <label className="block hud-micro text-muted mb-1 font-bold">
                    FRAMEWORK BUILD
                  </label>
                  <select
                    value={deploymentKind}
                    onChange={(e) => setDeploymentKind(e.target.value)}
                    className="w-full bg-[#141414] border border-hairline px-3 py-2 text-xs text-foreground focus:border-foreground focus:outline-none font-mono"
                  >
                    <option value="dockerfile">Detect supported framework</option>
                    <option value="nextjs">Next.js</option>
                    <option value="fastapi">FastAPI</option>
                    <option value="static_site">Static HTML / Nginx</option>
                    <option value="xania">Xania</option>
                  </select>
                  <p className="mt-2 text-[10px] text-muted normal-case">Django and PHP buildpacks are not implemented yet. Production source builds remain disabled until isolated builders are available.</p>
                </div>
              )}

              {sourceType === 'github' && (
                <div>
                  <label className="block hud-micro text-muted mb-1 font-bold">
                    GITHUB REPOSITORY URL
                  </label>
                  <input
                    type="url"
                    value={githubUrl}
                    onChange={(e) => setGithubUrl(e.target.value)}
                    placeholder="https://github.com/org/repo"
                    className="w-full bg-[#141414] border border-hairline px-3 py-2 text-xs text-foreground placeholder:text-muted/60 focus:border-foreground focus:outline-none font-mono"
                  />
                  <input
                    type="text"
                    value={githubBranch}
                    onChange={(e) => setGithubBranch(e.target.value)}
                    placeholder="main"
                    aria-label="Git branch"
                    className="mt-2 w-full bg-[#141414] border border-hairline px-3 py-2 text-xs text-foreground placeholder:text-muted/60 focus:border-foreground focus:outline-none font-mono"
                  />
                </div>
              )}

              {sourceType === 'upload' && (
                <div>
                  <label className="block hud-micro text-muted mb-1 font-bold" htmlFor="source-archive">SOURCE ARCHIVE</label>
                  <input id="source-archive" type="file" accept=".zip,.tar.gz,.tgz" onChange={(e) => setSourceFile(e.target.files?.[0] || null)} className="w-full text-xs text-muted file:mr-3 file:border-0 file:bg-[#202020] file:px-3 file:py-2 file:text-xs file:text-foreground" />
                  <p className="mt-2 text-[10px] text-muted normal-case">ZIP, TGZ, or TAR.GZ up to 100 MB. Include the app source and dependency manifest.</p>
                </div>
              )}

              {sourceType === 'docker' && (
                <div>
                  <label className="block hud-micro text-muted mb-1 font-bold">
                    DOCKER IMAGE REGISTRY TARGET
                  </label>
                  <input
                    type="text"
                    value={customImage}
                    onChange={(e) => setCustomImage(e.target.value)}
                    placeholder="python:3.12-slim"
                    className="w-full bg-[#141414] border border-hairline px-3 py-2 text-xs text-foreground placeholder:text-muted/60 focus:border-foreground focus:outline-none font-mono"
                  />
                </div>
              )}

              <div className="grid grid-cols-2 gap-3 pt-2">
                <div>
                  <label className="block hud-micro text-muted mb-1 font-bold">
                    INTERNAL PORT
                  </label>
                  <input
                    type="number"
                    value={appPort}
                    min={1}
                    max={65535}
                    onChange={(e) => setAppPort(Number(e.target.value))}
                    className="w-full bg-[#141414] border border-hairline px-3 py-2 text-xs text-foreground font-mono"
                  />
                </div>
                <div>
                  <label className="block hud-micro text-muted mb-1 font-bold">
                    ALLOCATED RAM (MB)
                  </label>
                  <input
                    type="number"
                    value={appRam}
                    min={128}
                    onChange={(e) => setAppRam(Number(e.target.value))}
                    className="w-full bg-[#141414] border border-hairline px-3 py-2 text-xs text-foreground font-mono"
                  />
                </div>
              </div>

              <div className="pt-4 flex items-center justify-end gap-3 border-t border-hairline">
                <button
                  type="button"
                  onClick={() => setShowDeployModal(false)}
                  className="btn-brutalist px-4 py-2 text-xs"
                >
                  [ CANCEL ]
                </button>
                <button
                  type="submit"
                  disabled={creatingApp}
                  className="btn-brutalist-vermilion px-5 py-2 text-xs font-bold"
                >
                  {creatingApp ? '[ DEPLOYING... ]' : '[ INITIATE DEPLOY ]'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ============================================================== */}
      {/* MODAL 02: CREATE DATABASE                                      */}
      {/* ============================================================== */}
      {showDbModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/85 backdrop-blur-md">
          <div className="w-full max-w-lg border border-hairline bg-[#0C0C0C] p-6 sm:p-8 space-y-6">
            <div className="flex items-center justify-between border-b border-hairline pb-4">
              <div>
                <div className="hud-micro text-vermilion">// PROVISION STORAGE CLUSTER</div>
                <h3 className="font-display font-bold text-xl uppercase text-foreground">
                  New Database Instance
                </h3>
              </div>
              <button
                onClick={() => setShowDbModal(false)}
                className="hud-micro text-muted hover:text-foreground"
              >
                [ CLOSE × ]
              </button>
            </div>

            {dbError && (
              <div className="p-3 border border-vermilion bg-vermilion/10 text-vermilion hud-micro font-bold">
                [ ERROR ]: {dbError}
              </div>
            )}

            {createdDbResult ? (
              <div className="space-y-4">
                <div className="p-3 border border-hairline bg-white/5 text-foreground hud-micro font-bold">
                  DATABASE PROVISIONED SUCCESSFULLY
                </div>
                <div className="hud-micro text-muted">CONNECTION STRING:</div>
                <div className="p-3 bg-black border border-hairline text-xs font-mono break-all text-vermilion">
                  {createdDbResult.connection_url}
                </div>
                <button
                  onClick={() => handleCopy(createdDbResult.connection_url, 'created-db')}
                  className="btn-brutalist px-4 py-2 text-xs w-full"
                >
                  {copiedId === 'created-db' ? '[ COPIED ]' : '[ COPY CONNECTION STRING ]'}
                </button>
                <button
                  onClick={() => setShowDbModal(false)}
                  className="btn-brutalist-vermilion px-4 py-2 text-xs w-full"
                >
                  [ DONE ]
                </button>
              </div>
            ) : (
              <form onSubmit={handleCreateDb} className="space-y-4">
                <div>
                  <label className="block hud-micro text-muted mb-1 font-bold">
                    DATABASE IDENTIFIER
                  </label>
                  <input
                    type="text"
                    value={dbName}
                    onChange={(e) => setDbName(e.target.value)}
                    placeholder="production-db"
                    required
                    className="w-full bg-[#141414] border border-hairline px-3 py-2 text-xs text-foreground placeholder:text-muted/60 focus:border-foreground focus:outline-none font-mono"
                  />
                </div>

                <div>
                  <label className="block hud-micro text-muted mb-1 font-bold">
                    DATABASE ENGINE
                  </label>
                  <div className="grid grid-cols-3 gap-2">
                    {(['postgresql', 'redis', 'mysql'] as const).map((eng) => (
                      <button
                        key={eng}
                        type="button"
                        onClick={() => setDbEngine(eng)}
                        className={`py-2 text-[10px] font-mono uppercase tracking-wider border transition-colors ${
                          dbEngine === eng
                            ? 'border-vermilion bg-[#1A1A1A] text-foreground font-bold'
                            : 'border-hairline text-muted hover:text-foreground'
                        }`}
                      >
                        {eng}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <label className="block hud-micro text-muted mb-1 font-bold">
                    ALLOCATED RAM (MB)
                  </label>
                  <input
                    type="number"
                    value={dbRam}
                    onChange={(e) => setDbRam(Number(e.target.value))}
                    className="w-full bg-[#141414] border border-hairline px-3 py-2 text-xs text-foreground font-mono"
                  />
                </div>

                <div className="pt-4 flex items-center justify-end gap-3 border-t border-hairline">
                  <button
                    type="button"
                    onClick={() => setShowDbModal(false)}
                    className="btn-brutalist px-4 py-2 text-xs"
                  >
                    [ CANCEL ]
                  </button>
                  <button
                    type="submit"
                    disabled={creatingDb}
                    className="btn-brutalist-vermilion px-5 py-2 text-xs font-bold"
                  >
                    {creatingDb ? '[ PROVISIONING... ]' : '[ PROVISION CLUSTER ]'}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}

      {/* ============================================================== */}
      {/* MODAL 03: CONTAINER LOGS TERMINAL VIEWER                       */}
      {/* ============================================================== */}
      {logsModalApp && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/85 backdrop-blur-md">
          <div className="w-full max-w-3xl border border-hairline bg-[#080808] p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-hairline pb-3">
              <div className="flex items-center gap-2">
                <span className="w-2 h-2 bg-vermilion inline-block" />
                <span className="hud-micro text-foreground font-bold">
                  {logsType.toUpperCase()} LOGS // {logsModalApp.name}
                </span>
              </div>
              <button
                onClick={() => setLogsModalApp(null)}
                className="hud-micro text-muted hover:text-foreground"
              >
                [ CLOSE × ]
              </button>
            </div>

            <div className="flex gap-2 border-b border-hairline pb-3" role="tablist" aria-label="Deployment log type">
              {(['build', 'runtime', 'crash'] as const).map((type) => (
                <button
                  key={type}
                  type="button"
                  role="tab"
                  aria-selected={logsType === type}
                  onClick={() => setLogsType(type)}
                  className={`border px-3 py-1 hud-micro uppercase ${logsType === type ? 'border-vermilion text-foreground' : 'border-hairline text-muted hover:text-foreground'}`}
                >
                  {type}
                </button>
              ))}
              <span className="ml-auto hud-micro text-muted" aria-live="polite">
                {loadingLogs ? 'REFRESHING...' : 'AUTO-REFRESH 2.5S'}
              </span>
            </div>

            <div className="bg-black border border-hairline p-4 min-h-[300px] max-h-[460px] overflow-y-auto font-mono text-xs text-muted leading-relaxed space-y-1">
              {loadingLogs ? (
                <div className="text-vermilion">[ FETCHING LATEST LOGS... ]</div>
              ) : appLogs.length === 0 ? (
                <div>No logs recorded yet.</div>
              ) : (
                appLogs.map((log, idx) => (
                  <div key={idx} className="font-mono text-xs text-[#E0E0DC]">
                    {log}
                  </div>
                ))
              )}
            </div>

            <div className="flex items-center justify-between pt-2 border-t border-hairline">
              <span className="hud-micro text-muted">{logsModalApp.state.toUpperCase()} // {logsType.toUpperCase()} OUTPUT</span>
              <button
                onClick={() => handleCopy(appLogs.join('\n'), 'logs')}
                className="btn-brutalist px-3 py-1 text-[10px]"
              >
                {copiedId === 'logs' ? '[ COPIED LOGS ]' : '[ COPY ALL LOGS ]'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
