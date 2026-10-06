'use client';

import React, { useState, useEffect, useCallback } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Activity,
  AlertCircle,
  ArrowRight,
  Check,
  ChevronRight,
  Clock,
  Coins,
  Copy,
  Cpu,
  Database,
  ExternalLink,
  Flame,
  Globe,
  HardDrive,
  Layers,
  Loader2,
  Lock,
  LogOut,
  MoonStar,
  Play,
  Plus,
  RefreshCw,
  Rocket,
  Server,
  Shield,
  ShieldCheck,
  Square,
  Terminal,
  Trash2,
  X,
  Zap,
} from 'lucide-react';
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
  apiGetSubscription,
  apiGetCredits,
  apiGetCreditPacks,
  apiGetApps,
  apiCreateApp,
  apiDeployApp,
  apiRestartApp,
  apiStopApp,
  apiDeleteApp,
  apiGetAppLogs,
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
import { BlockhostMark } from '@/components/Navbar';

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

  // Active view tab: 'apps' | 'databases' | 'wallet' | 'limits'
  const [activeTab, setActiveTab] = useState<'apps' | 'databases' | 'wallet' | 'limits'>('apps');

  // Modals state
  const [showDeployModal, setShowDeployModal] = useState(false);
  const [showDbModal, setShowDbModal] = useState(false);
  const [showWalletModal, setShowWalletModal] = useState(false);
  const [logsModalApp, setLogsModalApp] = useState<AppDeployment | null>(null);
  const [appLogs, setAppLogs] = useState<string[]>([]);
  const [loadingLogs, setLoadingLogs] = useState(false);

  // Create App Form State
  const [appName, setAppName] = useState('');
  const [sourceType, setSourceType] = useState<'preset' | 'docker' | 'github'>('preset');
  const [selectedPreset, setSelectedPreset] = useState('python-fastapi');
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

  // Presets mapping
  const PRESETS: Record<string, { image: string; port: number; name: string; desc: string }> = {
    'python-fastapi': {
      name: 'Python FastAPI',
      desc: 'Modern, high-performance async API template',
      image: 'python:3.11-slim',
      port: 8000,
    },
    'node-web': {
      name: 'Node.js Server',
      desc: 'Node.js 20 lightweight microservice',
      image: 'node:20-alpine',
      port: 3000,
    },
    'httpbin': {
      name: 'HTTPBin Testing Service',
      desc: 'HTTP request & response test service',
      image: 'kennethreitz/httpbin',
      port: 80,
    },
  };

  const handleCopy = (text: string, id: string) => {
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  // Load all dashboard data
  const loadDashboardData = useCallback(async () => {
    try {
      const [subRes, creditsRes, packsRes, appsRes, dbsRes, projsRes] = await Promise.allSettled([
        apiGetSubscription(),
        apiGetCredits(),
        apiGetCreditPacks(),
        apiGetApps(),
        apiGetDatabases(),
        apiGetProjects(),
      ]);

      if (subRes.status === 'fulfilled') setSubData(subRes.value);
      if (creditsRes.status === 'fulfilled') setCredits(creditsRes.value);
      if (packsRes.status === 'fulfilled') setCreditPacks(packsRes.value);
      if (appsRes.status === 'fulfilled') setApps(appsRes.value);
      if (dbsRes.status === 'fulfilled') setDatabases(dbsRes.value);
      if (projsRes.status === 'fulfilled') setProjects(projsRes.value);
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

  const handleRefresh = () => {
    setRefreshing(true);
    loadDashboardData();
  };

  const handleLogout = () => {
    clearAuth();
    router.push('/login');
  };

  // Calculations for Published Apps remaining
  const maxApps = subData?.entitlements?.max_apps ?? 3;
  const publishedAppsCount = apps.length;
  const isUnlimitedApps = maxApps === -1;
  const appsLeft = isUnlimitedApps ? 'Unlimited' : Math.max(0, maxApps - publishedAppsCount);
  const appsQuotaPct = isUnlimitedApps ? 0 : Math.min(100, Math.round((publishedAppsCount / maxApps) * 100));

  // Calculations for Databases remaining
  const maxDbs = subData?.entitlements?.max_databases ?? 1;
  const currentDbsCount = databases.length;
  const isUnlimitedDbs = maxDbs === -1;
  const dbsLeft = isUnlimitedDbs ? 'Unlimited' : Math.max(0, maxDbs - currentDbsCount);
  const dbsQuotaPct = isUnlimitedDbs ? 0 : Math.min(100, Math.round((currentDbsCount / maxDbs) * 100));

  // Create App Handler
  const handleCreateApp = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!appName.trim()) {
      setAppError('Please enter an application name.');
      return;
    }

    if (!isUnlimitedApps && publishedAppsCount >= maxApps) {
      setAppError(`App quota reached (${maxApps}/${maxApps}). Upgrade your plan to publish more apps.`);
      return;
    }

    setCreatingApp(true);
    setAppError(null);

    let chosenImage = customImage.trim();
    let chosenPort = Number(appPort) || 8000;
    let chosenSource = 'docker_image';
    let chosenGithub: string | undefined = undefined;

    if (sourceType === 'preset') {
      const preset = PRESETS[selectedPreset];
      chosenImage = preset.image;
      chosenPort = preset.port;
    } else if (sourceType === 'github') {
      if (!githubUrl.trim()) {
        setAppError('Please enter a GitHub repository URL.');
        setCreatingApp(false);
        return;
      }
      chosenSource = 'github';
      chosenGithub = githubUrl.trim();
      chosenImage = '';
    } else {
      if (!chosenImage) {
        setAppError('Please enter a Docker image name.');
        setCreatingApp(false);
        return;
      }
    }

    try {
      const payload: CreateAppPayload = {
        name: appName.trim().toLowerCase().replace(/\s+/g, '-'),
        source_type: chosenSource,
        deployment_kind: 'docker_image',
        docker_image: chosenImage || undefined,
        github_repo_url: chosenGithub,
        github_branch: githubBranch,
        internal_port: chosenPort,
        ram_limit_mb: appRam,
      };

      const newApp = await apiCreateApp(payload);

      // Trigger automatic initial deploy
      try {
        await apiDeployApp(newApp.id);
      } catch (deployErr) {
        console.warn('Initial deploy trigger notice:', deployErr);
      }

      setShowDeployModal(false);
      setAppName('');
      setCustomImage('');
      setGithubUrl('');
      await loadDashboardData();
    } catch (err: any) {
      setAppError(err?.message || 'Failed to deploy app.');
    } finally {
      setCreatingApp(false);
    }
  };

  // Create Database Handler
  const handleCreateDb = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!dbName.trim()) {
      setDbError('Please enter a database name.');
      return;
    }

    if (!isUnlimitedDbs && currentDbsCount >= maxDbs) {
      setDbError(`Database quota reached (${maxDbs}/${maxDbs}). Upgrade to Pro for 10 managed databases.`);
      return;
    }

    setCreatingDb(true);
    setDbError(null);

    try {
      // Ensure user has at least one project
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
      setDbError(err?.message || 'Failed to create database.');
    } finally {
      setCreatingDb(false);
    }
  };

  // App Action Handlers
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
    if (!confirm(`Are you sure you want to permanently delete app "${name}"?`)) return;
    try {
      await apiDeleteApp(id);
      await loadDashboardData();
    } catch (err: any) {
      alert(`Delete failed: ${err?.message}`);
    }
  };

  const handleViewLogs = async (app: AppDeployment) => {
    setLogsModalApp(app);
    setLoadingLogs(true);
    try {
      const res = await apiGetAppLogs(app.id);
      if (Array.isArray(res)) {
        setAppLogs(res);
      } else if (res && Array.isArray((res as any).logs)) {
        setAppLogs((res as any).logs);
      } else {
        setAppLogs(['No log entries recorded yet. Container may still be starting.']);
      }
    } catch {
      setAppLogs(['Could not retrieve container logs. Container may not be running yet.']);
    } finally {
      setLoadingLogs(false);
    }
  };

  // Database Action Handlers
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
    if (!confirm(`Are you sure you want to delete database "${name}"? All data inside will be wiped.`)) return;
    try {
      await apiDeleteDatabase(id);
      await loadDashboardData();
    } catch (err: any) {
      alert(`Failed to delete: ${err?.message}`);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-black text-white flex flex-col items-center justify-center">
        <BlockhostMark className="h-10 w-10 animate-pulse brightness-125 mb-4" />
        <div className="flex items-center gap-2 text-sm font-mono text-zinc-400">
          <Loader2 className="h-4 w-4 animate-spin text-zinc-300" /> Loading Blockhost Cloud Console...
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-black text-zinc-100 flex flex-col selection:bg-white/20">
      {/* Top Navigation */}
      <header className="sticky top-0 z-40 border-b border-zinc-900 bg-black/85 backdrop-blur-xl">
        <div className="mx-auto flex h-14 max-w-7xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-6">
            <Link href="/" className="flex items-center gap-2.5">
              <BlockhostMark className="h-7 w-7 brightness-125" />
              <span className="text-sm font-bold tracking-tight text-white">Blockhost</span>
              <span className="rounded bg-white/10 px-1.5 py-0.5 font-mono text-[10px] text-zinc-300">Console</span>
            </Link>

            <nav className="hidden md:flex items-center gap-1 font-mono text-xs">
              <button
                onClick={() => setActiveTab('apps')}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md transition-colors ${
                  activeTab === 'apps' ? 'bg-white/10 text-white font-medium' : 'text-zinc-400 hover:text-white'
                }`}
              >
                <Rocket className="h-3.5 w-3.5" /> Apps & Websites ({apps.length})
              </button>
              <button
                onClick={() => setActiveTab('databases')}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md transition-colors ${
                  activeTab === 'databases' ? 'bg-white/10 text-white font-medium' : 'text-zinc-400 hover:text-white'
                }`}
              >
                <Database className="h-3.5 w-3.5" /> Databases ({databases.length})
              </button>
              <button
                onClick={() => setActiveTab('wallet')}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md transition-colors ${
                  activeTab === 'wallet' ? 'bg-white/10 text-white font-medium' : 'text-zinc-400 hover:text-white'
                }`}
              >
                <Coins className="h-3.5 w-3.5" /> Wallet & Credits
              </button>
              <button
                onClick={() => setActiveTab('limits')}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md transition-colors ${
                  activeTab === 'limits' ? 'bg-white/10 text-white font-medium' : 'text-zinc-400 hover:text-white'
                }`}
              >
                <Layers className="h-3.5 w-3.5" /> Plan & Limits
              </button>
            </nav>
          </div>

          <div className="flex items-center gap-3">
            {/* Wallet Quick Balance Chip */}
            <button
              onClick={() => {
                setActiveTab('wallet');
                setShowWalletModal(true);
              }}
              className="flex items-center gap-2 rounded-full border border-amber-500/20 bg-amber-500/10 px-3 py-1 text-xs text-amber-300 hover:bg-amber-500/20 transition-all font-mono"
              title="Click to view Wallet and Credit Packs"
            >
              <Coins className="h-3.5 w-3.5 text-amber-400" />
              <span>{(credits?.balance ?? user?.blockcoin_balance ?? 0).toLocaleString()} credits</span>
              <span className="text-[10px] text-amber-400/70">(${((credits?.balance ?? user?.blockcoin_balance ?? 0) / 100).toFixed(2)})</span>
            </button>

            {/* Refresh Button */}
            <button
              onClick={handleRefresh}
              className={`p-1.5 rounded-md text-zinc-400 hover:text-white border border-zinc-800 hover:border-zinc-700 transition-colors ${
                refreshing ? 'animate-spin' : ''
              }`}
              title="Refresh resources"
            >
              <RefreshCw className="h-3.5 w-3.5" />
            </button>

            {/* User Profile & Sign Out */}
            <div className="flex items-center gap-2 border-l border-zinc-800 pl-3">
              <span className="font-mono text-xs text-zinc-400 hidden sm:inline-block max-w-[120px] truncate">
                {user?.email || 'User'}
              </span>
              <button
                onClick={handleLogout}
                className="p-1.5 rounded-md text-zinc-400 hover:text-red-400 transition-colors"
                title="Log out"
              >
                <LogOut className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>

        {/* Mobile Tab Bar */}
        <div className="flex md:hidden border-t border-zinc-900 px-4 py-2 gap-2 overflow-x-auto text-xs font-mono">
          <button
            onClick={() => setActiveTab('apps')}
            className={`px-2.5 py-1 rounded ${activeTab === 'apps' ? 'bg-white/10 text-white' : 'text-zinc-400'}`}
          >
            Apps ({apps.length})
          </button>
          <button
            onClick={() => setActiveTab('databases')}
            className={`px-2.5 py-1 rounded ${activeTab === 'databases' ? 'bg-white/10 text-white' : 'text-zinc-400'}`}
          >
            Databases ({databases.length})
          </button>
          <button
            onClick={() => setActiveTab('wallet')}
            className={`px-2.5 py-1 rounded ${activeTab === 'wallet' ? 'bg-white/10 text-white' : 'text-zinc-400'}`}
          >
            Wallet
          </button>
          <button
            onClick={() => setActiveTab('limits')}
            className={`px-2.5 py-1 rounded ${activeTab === 'limits' ? 'bg-white/10 text-white' : 'text-zinc-400'}`}
          >
            Plan Limits
          </button>
        </div>
      </header>

      {/* Main Container */}
      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-8 sm:px-6">
        {/* Top Summary Banner — HOW MANY APPS LEFT & WALLET MONITORING */}
        <div className="mb-8 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {/* Card 1: Apps Published & Remaining (Direct answer to user prompt!) */}
          <div className="rounded-xl border border-white/10 bg-zinc-950/70 p-5 shadow-lg backdrop-blur relative overflow-hidden">
            <div className="flex items-center justify-between text-xs text-zinc-400 mb-2">
              <span className="font-mono uppercase tracking-wider text-[11px]">Apps Left To Publish</span>
              <span className="rounded bg-zinc-800 px-2 py-0.5 text-[10px] font-mono uppercase text-zinc-300">
                {subData?.plan?.name || 'Hobby'}
              </span>
            </div>
            <div className="flex items-baseline gap-2">
              <span className="text-3xl font-extrabold tracking-tight text-white">{appsLeft}</span>
              <span className="text-xs text-zinc-400 font-mono">
                {isUnlimitedApps ? 'unlimited quota' : `apps available`}
              </span>
            </div>
            <div className="mt-3">
              <div className="flex justify-between text-[11px] font-mono text-zinc-500 mb-1">
                <span>{publishedAppsCount} published</span>
                <span>{isUnlimitedApps ? '∞' : `${maxApps} max`}</span>
              </div>
              <div className="h-1.5 w-full rounded-full bg-zinc-800 overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all duration-500 ${
                    appsQuotaPct >= 100 ? 'bg-amber-500' : 'bg-white'
                  }`}
                  style={{ width: `${appsQuotaPct}%` }}
                />
              </div>
            </div>
            {appsQuotaPct >= 100 && (
              <p className="mt-2 text-[11px] text-amber-400 font-mono">
                Limit reached. Upgrade to Pro for 25 apps.
              </p>
            )}
          </div>

          {/* Card 2: Managed Databases */}
          <div className="rounded-xl border border-white/10 bg-zinc-950/70 p-5 shadow-lg backdrop-blur">
            <div className="flex items-center justify-between text-xs text-zinc-400 mb-2">
              <span className="font-mono uppercase tracking-wider text-[11px]">Databases Left</span>
              <Database className="h-4 w-4 text-zinc-500" />
            </div>
            <div className="flex items-baseline gap-2">
              <span className="text-3xl font-extrabold tracking-tight text-white">{dbsLeft}</span>
              <span className="text-xs text-zinc-400 font-mono">
                {isUnlimitedDbs ? 'unlimited quota' : 'databases left'}
              </span>
            </div>
            <div className="mt-3">
              <div className="flex justify-between text-[11px] font-mono text-zinc-500 mb-1">
                <span>{currentDbsCount} active</span>
                <span>{isUnlimitedDbs ? '∞' : `${maxDbs} included`}</span>
              </div>
              <div className="h-1.5 w-full rounded-full bg-zinc-800 overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all duration-500 ${
                    dbsQuotaPct >= 100 ? 'bg-amber-500' : 'bg-emerald-500'
                  }`}
                  style={{ width: `${dbsQuotaPct}%` }}
                />
              </div>
            </div>
          </div>

          {/* Card 3: Wallet & Credits */}
          <div className="rounded-xl border border-white/10 bg-zinc-950/70 p-5 shadow-lg backdrop-blur">
            <div className="flex items-center justify-between text-xs text-zinc-400 mb-2">
              <span className="font-mono uppercase tracking-wider text-[11px]">Wallet Balance</span>
              <Coins className="h-4 w-4 text-amber-400" />
            </div>
            <div className="flex items-baseline gap-2">
              <span className="text-3xl font-extrabold tracking-tight text-white">
                {(credits?.balance ?? user?.blockcoin_balance ?? 0).toLocaleString()}
              </span>
              <span className="text-xs text-zinc-400 font-mono">credits</span>
            </div>
            <div className="mt-3 flex items-center justify-between">
              <span className="text-xs text-zinc-400 font-mono">
                USD Value: <span className="text-zinc-200 font-medium">${((credits?.balance ?? user?.blockcoin_balance ?? 0) / 100).toFixed(2)}</span>
              </span>
              <button
                onClick={() => {
                  setActiveTab('wallet');
                  setShowWalletModal(true);
                }}
                className="text-[11px] font-mono text-amber-400 hover:text-amber-300 underline underline-offset-2"
              >
                + Top Up
              </button>
            </div>
          </div>

          {/* Card 4: Platform Plan Status */}
          <div className="rounded-xl border border-white/10 bg-zinc-950/70 p-5 shadow-lg backdrop-blur">
            <div className="flex items-center justify-between text-xs text-zinc-400 mb-2">
              <span className="font-mono uppercase tracking-wider text-[11px]">Active Plan</span>
              <ShieldCheck className="h-4 w-4 text-emerald-400" />
            </div>
            <div className="flex items-baseline gap-2">
              <span className="text-3xl font-extrabold tracking-tight text-white capitalize">
                {subData?.plan?.tier || 'Hobby'}
              </span>
              <span className="text-xs text-zinc-400 font-mono">
                {subData?.plan?.price_monthly ? `$${subData.plan.price_monthly}/mo` : 'Free'}
              </span>
            </div>
            <div className="mt-3 flex items-center justify-between">
              <span className="text-xs text-zinc-400 font-mono">Auto-sleep: 15 min idle</span>
              <button
                onClick={() => setActiveTab('limits')}
                className="text-[11px] font-mono text-zinc-300 hover:text-white flex items-center gap-1"
              >
                View Limits <ChevronRight className="h-3 w-3" />
              </button>
            </div>
          </div>
        </div>

        {/* ========================================================================= */}
        {/* TAB 1: APPS & WEBSITES */}
        {/* ========================================================================= */}
        {activeTab === 'apps' && (
          <div className="space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-zinc-900 pb-4">
              <div>
                <h1 className="text-lg font-semibold tracking-tight text-white">Deployed Applications & Websites</h1>
                <p className="text-xs text-zinc-400 mt-0.5">
                  Containers run with isolated sandboxing, instant TLS, and auto-sleep scaling.
                </p>
              </div>

              <button
                onClick={() => {
                  setShowDeployModal(true);
                  setAppError(null);
                }}
                disabled={!isUnlimitedApps && publishedAppsCount >= maxApps}
                className="cta-glow flex items-center justify-center gap-2 rounded-lg bg-white px-4 py-2 text-xs font-semibold text-black transition-all hover:bg-zinc-200 disabled:opacity-40 disabled:pointer-events-none"
              >
                <Plus className="h-4 w-4" /> Deploy New App
              </button>
            </div>

            {apps.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-zinc-800 bg-zinc-950/40 p-12 text-center">
                <Rocket className="mx-auto h-10 w-10 text-zinc-600 mb-3" />
                <h3 className="text-sm font-semibold text-white">No applications deployed yet</h3>
                <p className="mt-1 text-xs text-zinc-400 max-w-sm mx-auto">
                  Deploy your first web application or microservice from a preset, Docker image, or GitHub repo.
                </p>
                <div className="mt-6 flex justify-center">
                  <button
                    onClick={() => setShowDeployModal(true)}
                    className="flex items-center gap-2 rounded-lg bg-white px-4 py-2 text-xs font-semibold text-black hover:bg-zinc-200 transition-colors"
                  >
                    <Plus className="h-4 w-4" /> Deploy App Now
                  </button>
                </div>
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                {apps.map((app) => {
                  const isRunning = app.state === 'running';
                  const isBuilding = app.state === 'building';
                  const isError = app.state === 'error' || app.state === 'crash_loop';
                  const liveUrl = app.public_url || (app.default_domain ? `https://${app.default_domain}` : null);

                  return (
                    <div
                      key={app.id}
                      className="rounded-xl border border-white/10 bg-zinc-950/80 p-5 shadow-lg backdrop-blur flex flex-col justify-between"
                    >
                      <div>
                        <div className="flex items-start justify-between gap-3 mb-3">
                          <div>
                            <div className="flex items-center gap-2">
                              <h3 className="text-base font-semibold text-white tracking-tight">{app.name}</h3>
                              <span
                                className={`flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[10px] font-mono uppercase tracking-wider ${
                                  isRunning
                                    ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/30'
                                    : isBuilding
                                    ? 'bg-amber-500/10 text-amber-400 border border-amber-500/30'
                                    : isError
                                    ? 'bg-red-500/10 text-red-400 border border-red-500/30'
                                    : 'bg-zinc-800 text-zinc-400'
                                }`}
                              >
                                <span
                                  className={`h-1.5 w-1.5 rounded-full ${
                                    isRunning
                                      ? 'bg-emerald-400 animate-pulse'
                                      : isBuilding
                                      ? 'bg-amber-400 animate-ping'
                                      : isError
                                      ? 'bg-red-400'
                                      : 'bg-zinc-500'
                                  }`}
                                />
                                {app.state}
                              </span>
                            </div>
                            <p className="text-xs font-mono text-zinc-500 mt-1 truncate max-w-sm">
                              {app.docker_image || app.github_repo_url || 'Custom Source'}
                            </p>
                          </div>

                          <div className="flex items-center gap-1.5">
                            {isRunning && (
                              <button
                                onClick={() => handleStopApp(app.id)}
                                className="p-1.5 rounded-md border border-zinc-800 text-zinc-400 hover:text-amber-400 hover:border-zinc-700 transition-colors"
                                title="Stop container"
                              >
                                <Square className="h-3.5 w-3.5" />
                              </button>
                            )}
                            <button
                              onClick={() => handleRestartApp(app.id)}
                              className="p-1.5 rounded-md border border-zinc-800 text-zinc-400 hover:text-white hover:border-zinc-700 transition-colors"
                              title="Restart / Redeploy"
                            >
                              <RefreshCw className="h-3.5 w-3.5" />
                            </button>
                            <button
                              onClick={() => handleViewLogs(app)}
                              className="p-1.5 rounded-md border border-zinc-800 text-zinc-400 hover:text-white hover:border-zinc-700 transition-colors"
                              title="View container logs"
                            >
                              <Terminal className="h-3.5 w-3.5" />
                            </button>
                            <button
                              onClick={() => handleDeleteApp(app.id, app.name)}
                              className="p-1.5 rounded-md border border-zinc-800 text-zinc-400 hover:text-red-400 hover:border-zinc-700 transition-colors"
                              title="Delete app"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        </div>

                        {app.error_message && (
                          <div className="mb-4 rounded-lg border border-red-500/20 bg-red-500/10 p-2.5 text-[11px] font-mono text-red-300">
                            {app.error_message}
                          </div>
                        )}

                        {/* Specs & URL Bar */}
                        <div className="grid grid-cols-2 gap-2 text-[11px] font-mono text-zinc-400 bg-zinc-900/60 rounded-lg p-2.5 mb-3 border border-zinc-800/80">
                          <div>
                            <span className="text-zinc-500">Port: </span>
                            <span className="text-zinc-200">:{app.internal_port}</span>
                          </div>
                          <div>
                            <span className="text-zinc-500">RAM: </span>
                            <span className="text-zinc-200">{app.ram_limit_mb} MB</span>
                          </div>
                        </div>
                      </div>

                      {/* Live URL Link */}
                      <div className="pt-2 border-t border-zinc-900 flex items-center justify-between">
                        {liveUrl ? (
                          <a
                            href={liveUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1.5 text-xs font-mono text-emerald-400 hover:text-emerald-300 transition-colors underline underline-offset-4 truncate max-w-[280px]"
                          >
                            <Globe className="h-3.5 w-3.5 shrink-0" />
                            <span className="truncate">{liveUrl}</span>
                            <ExternalLink className="h-3 w-3 shrink-0" />
                          </a>
                        ) : (
                          <span className="text-xs font-mono text-zinc-500">Domain pending provisioning...</span>
                        )}

                        <span className="text-[10px] font-mono text-zinc-500">
                          {new Date(app.created_at).toLocaleDateString()}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {/* ========================================================================= */}
        {/* TAB 2: DATABASES */}
        {/* ========================================================================= */}
        {activeTab === 'databases' && (
          <div className="space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-zinc-900 pb-4">
              <div>
                <h1 className="text-lg font-semibold tracking-tight text-white">Managed Databases</h1>
                <p className="text-xs text-zinc-400 mt-0.5">
                  Production-ready PostgreSQL, Redis, and MySQL with instant connection strings.
                </p>
              </div>

              <button
                onClick={() => {
                  setShowDbModal(true);
                  setDbError(null);
                  setCreatedDbResult(null);
                }}
                disabled={!isUnlimitedDbs && currentDbsCount >= maxDbs}
                className="cta-glow flex items-center justify-center gap-2 rounded-lg bg-white px-4 py-2 text-xs font-semibold text-black transition-all hover:bg-zinc-200 disabled:opacity-40 disabled:pointer-events-none"
              >
                <Plus className="h-4 w-4" /> Create Database
              </button>
            </div>

            {databases.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-zinc-800 bg-zinc-950/40 p-12 text-center">
                <Database className="mx-auto h-10 w-10 text-zinc-600 mb-3" />
                <h3 className="text-sm font-semibold text-white">No databases provisioned yet</h3>
                <p className="mt-1 text-xs text-zinc-400 max-w-sm mx-auto">
                  Spin up a managed PostgreSQL 16 or Redis 7 database in 1 click and inject it into your apps.
                </p>
                <div className="mt-6 flex justify-center">
                  <button
                    onClick={() => setShowDbModal(true)}
                    className="flex items-center gap-2 rounded-lg bg-white px-4 py-2 text-xs font-semibold text-black hover:bg-zinc-200 transition-colors"
                  >
                    <Plus className="h-4 w-4" /> Create Database Now
                  </button>
                </div>
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                {databases.map((db) => {
                  const isRunning = db.state === 'running' || db.state === 'created';
                  const connString = `${db.engine}://${db.db_username}:[PASSWORD]@${db.internal_hostname}:${db.internal_port}/${db.db_name}`;

                  return (
                    <div
                      key={db.id}
                      className="rounded-xl border border-white/10 bg-zinc-950/80 p-5 shadow-lg backdrop-blur flex flex-col justify-between"
                    >
                      <div>
                        <div className="flex items-start justify-between gap-3 mb-3">
                          <div>
                            <div className="flex items-center gap-2">
                              <h3 className="text-base font-semibold text-white tracking-tight">{db.name}</h3>
                              <span className="rounded bg-white/10 px-2 py-0.5 text-[10px] font-mono uppercase tracking-wider text-zinc-300">
                                {db.engine} {db.version}
                              </span>
                              <span
                                className={`flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-mono uppercase ${
                                  isRunning
                                    ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/30'
                                    : 'bg-zinc-800 text-zinc-400'
                                }`}
                              >
                                <span
                                  className={`h-1.5 w-1.5 rounded-full ${isRunning ? 'bg-emerald-400' : 'bg-zinc-500'}`}
                                />
                                {db.state}
                              </span>
                            </div>
                            <p className="text-xs font-mono text-zinc-500 mt-1">Host: {db.internal_hostname}</p>
                          </div>

                          <div className="flex items-center gap-1.5">
                            {db.state === 'running' ? (
                              <button
                                onClick={() => handleStopDb(db.id)}
                                className="p-1.5 rounded-md border border-zinc-800 text-zinc-400 hover:text-amber-400 hover:border-zinc-700 transition-colors"
                                title="Stop database"
                              >
                                <Square className="h-3.5 w-3.5" />
                              </button>
                            ) : (
                              <button
                                onClick={() => handleStartDb(db.id)}
                                className="p-1.5 rounded-md border border-zinc-800 text-zinc-400 hover:text-emerald-400 hover:border-zinc-700 transition-colors"
                                title="Start database"
                              >
                                <Play className="h-3.5 w-3.5" />
                              </button>
                            )}
                            <button
                              onClick={() => handleRestartDb(db.id)}
                              className="p-1.5 rounded-md border border-zinc-800 text-zinc-400 hover:text-white hover:border-zinc-700 transition-colors"
                              title="Restart database"
                            >
                              <RefreshCw className="h-3.5 w-3.5" />
                            </button>
                            <button
                              onClick={() => handleDeleteDb(db.id, db.name)}
                              className="p-1.5 rounded-md border border-zinc-800 text-zinc-400 hover:text-red-400 hover:border-zinc-700 transition-colors"
                              title="Delete database"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        </div>

                        {/* Connection URI Box */}
                        <div className="rounded-lg bg-black/70 border border-zinc-800 p-3 mb-3">
                          <div className="flex items-center justify-between text-[11px] font-mono text-zinc-400 mb-1.5">
                            <span>Connection String</span>
                            <button
                              onClick={() => handleCopy(connString, db.id)}
                              className="flex items-center gap-1 text-[11px] text-zinc-300 hover:text-white"
                            >
                              {copiedId === db.id ? (
                                <>
                                  <Check className="h-3 w-3 text-emerald-400" /> Copied!
                                </>
                              ) : (
                                <>
                                  <Copy className="h-3 w-3" /> Copy
                                </>
                              )}
                            </button>
                          </div>
                          <div className="font-mono text-xs text-zinc-300 break-all select-all">{connString}</div>
                        </div>

                        {/* Parameters Table */}
                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11px] font-mono text-zinc-400 bg-zinc-900/60 rounded-lg p-2.5 border border-zinc-800/80">
                          <div>
                            <span className="text-zinc-500 block">Database</span>
                            <span className="text-zinc-200 truncate block">{db.db_name}</span>
                          </div>
                          <div>
                            <span className="text-zinc-500 block">User</span>
                            <span className="text-zinc-200 truncate block">{db.db_username}</span>
                          </div>
                          <div>
                            <span className="text-zinc-500 block">Port</span>
                            <span className="text-zinc-200 block">{db.internal_port}</span>
                          </div>
                          <div>
                            <span className="text-zinc-500 block">RAM</span>
                            <span className="text-zinc-200 block">{db.ram_limit_mb} MB</span>
                          </div>
                        </div>
                      </div>

                      <div className="mt-4 pt-3 border-t border-zinc-900 flex justify-between items-center text-[11px] font-mono text-zinc-500">
                        <span>Provisioned {new Date(db.created_at).toLocaleDateString()}</span>
                        <span>Auto-backups: Enabled</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {/* ========================================================================= */}
        {/* TAB 3: WALLET & CREDITS */}
        {/* ========================================================================= */}
        {activeTab === 'wallet' && (
          <div className="space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-zinc-900 pb-4">
              <div>
                <h1 className="text-lg font-semibold tracking-tight text-white">Wallet & Usage Credits</h1>
                <p className="text-xs text-zinc-400 mt-0.5">
                  Credits meter token-based computing, AI studio sessions, and long-running services (1 credit = $0.01).
                </p>
              </div>

              <button
                onClick={() => setShowWalletModal(true)}
                className="cta-glow flex items-center justify-center gap-2 rounded-lg bg-white px-4 py-2 text-xs font-semibold text-black transition-all hover:bg-zinc-200"
              >
                <Plus className="h-4 w-4" /> Top Up Credits
              </button>
            </div>

            {/* Wallet Big Hero Card */}
            <div className="rounded-2xl border border-white/10 bg-gradient-to-br from-zinc-900 to-black p-6 sm:p-8 relative overflow-hidden shadow-2xl">
              <div className="pointer-events-none absolute -right-16 -top-16 h-64 w-64 rounded-full bg-amber-500/10 blur-[90px]" />
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-6">
                <div>
                  <span className="font-mono text-xs text-amber-400 flex items-center gap-1.5 mb-1">
                    <Coins className="h-4 w-4" /> Blockhost Credits Wallet
                  </span>
                  <div className="flex items-baseline gap-3">
                    <span className="text-4xl sm:text-5xl font-extrabold tracking-tight text-white">
                      {(credits?.balance ?? user?.blockcoin_balance ?? 0).toLocaleString()}
                    </span>
                    <span className="font-mono text-base text-zinc-400">credits</span>
                  </div>
                  <p className="mt-1 text-sm font-mono text-zinc-400">
                    USD Equivalent: <span className="text-white font-semibold">${((credits?.balance ?? user?.blockcoin_balance ?? 0) / 100).toFixed(2)} USD</span>
                  </p>
                </div>

                <div className="space-y-2">
                  <button
                    onClick={() => setShowWalletModal(true)}
                    className="flex w-full items-center justify-center gap-2 rounded-lg bg-white px-5 py-2.5 text-xs font-semibold text-black hover:bg-zinc-200 transition-colors shadow"
                  >
                    <Plus className="h-4 w-4" /> Purchase Credit Pack
                  </button>
                  <p className="text-[11px] font-mono text-zinc-500 text-center">Instant top-up via Paddle checkout</p>
                </div>
              </div>
            </div>

            {/* Credit Packs Grid */}
            <div className="pt-4">
              <h2 className="text-sm font-semibold text-white uppercase tracking-wider font-mono mb-4">
                Available Credit Packs
              </h2>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {creditPacks.map((pack) => (
                  <div
                    key={pack.id}
                    className="rounded-xl border border-white/10 bg-zinc-950/80 p-5 flex flex-col justify-between hover:border-zinc-700 transition-colors"
                  >
                    <div>
                      <div className="flex items-center justify-between mb-2">
                        <span className="font-mono text-xs uppercase tracking-wider text-zinc-400">{pack.id} Pack</span>
                        <span className="rounded bg-amber-500/10 px-2 py-0.5 font-mono text-[10px] text-amber-400">
                          {pack.credits >= 10000 ? '20% Bonus' : pack.credits >= 5000 ? '10% Bonus' : 'Standard'}
                        </span>
                      </div>
                      <div className="text-2xl font-bold text-white tracking-tight">
                        {pack.credits.toLocaleString()} <span className="text-xs font-normal text-zinc-400">credits</span>
                      </div>
                      <div className="text-lg font-mono text-zinc-200 mt-1">${pack.usd} USD</div>
                      <p className="text-xs text-zinc-500 mt-2">
                        Includes compute, LLM token requests, and bandwidth allocation.
                      </p>
                    </div>

                    <button
                      onClick={() => setShowWalletModal(true)}
                      className="mt-6 flex w-full items-center justify-center gap-2 rounded-lg border border-zinc-700 bg-zinc-900 py-2 text-xs font-medium text-white hover:bg-zinc-800 transition-colors"
                    >
                      Buy Pack <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* ========================================================================= */}
        {/* TAB 4: PLAN & LIMITS */}
        {/* ========================================================================= */}
        {activeTab === 'limits' && (
          <div className="space-y-6">
            <div className="border-b border-zinc-900 pb-4">
              <h1 className="text-lg font-semibold tracking-tight text-white">Platform Plan & Entitlements</h1>
              <p className="text-xs text-zinc-400 mt-0.5">
                Overview of your current resource caps, publish limits, and cloud compute capacity.
              </p>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {/* Entitlements Table */}
              <div className="rounded-xl border border-white/10 bg-zinc-950/80 p-6 space-y-4">
                <h3 className="text-sm font-semibold text-white uppercase tracking-wider font-mono">
                  Resource Allowances
                </h3>
                <div className="divide-y divide-zinc-900 text-xs font-mono">
                  <div className="flex justify-between py-2.5">
                    <span className="text-zinc-400">Max Published Apps:</span>
                    <span className="text-white font-semibold">
                      {isUnlimitedApps ? 'Unlimited' : `${maxApps} apps (${appsLeft} apps left)`}
                    </span>
                  </div>
                  <div className="flex justify-between py-2.5">
                    <span className="text-zinc-400">Max Managed Databases:</span>
                    <span className="text-white font-semibold">
                      {isUnlimitedDbs ? 'Unlimited' : `${maxDbs} databases (${dbsLeft} left)`}
                    </span>
                  </div>
                  <div className="flex justify-between py-2.5">
                    <span className="text-zinc-400">Max RAM Per App:</span>
                    <span className="text-white">{subData?.entitlements?.max_ram_mb_per_app ?? 1024} MB</span>
                  </div>
                  <div className="flex justify-between py-2.5">
                    <span className="text-zinc-400">Max CPU Cores Per App:</span>
                    <span className="text-white">{subData?.entitlements?.max_cpu_per_app ?? 1.0} vCPU</span>
                  </div>
                  <div className="flex justify-between py-2.5">
                    <span className="text-zinc-400">Storage Per App:</span>
                    <span className="text-white">
                      {(subData?.entitlements?.max_storage_mb_per_app ?? 5120) / 1024} GB NVMe
                    </span>
                  </div>
                  <div className="flex justify-between py-2.5">
                    <span className="text-zinc-400">Custom Domains:</span>
                    <span className={subData?.entitlements?.custom_domains ? 'text-emerald-400' : 'text-zinc-500'}>
                      {subData?.entitlements?.custom_domains ? 'Supported' : 'Pro only (blockhost subdomain default)'}
                    </span>
                  </div>
                  <div className="flex justify-between py-2.5">
                    <span className="text-zinc-400">Auto-sleep Policy:</span>
                    <span className="text-zinc-300">
                      {subData?.entitlements?.auto_sleep_minutes
                        ? `Sleep after ${subData.entitlements.auto_sleep_minutes}m idle`
                        : 'Cold-start prevention (always on)'}
                    </span>
                  </div>
                </div>
              </div>

              {/* Usage Summary */}
              <div className="rounded-xl border border-white/10 bg-zinc-950/80 p-6 space-y-4">
                <h3 className="text-sm font-semibold text-white uppercase tracking-wider font-mono">
                  Monthly Metered Consumption
                </h3>
                <div className="space-y-4 pt-2">
                  <div>
                    <div className="flex justify-between text-xs font-mono mb-1.5">
                      <span className="text-zinc-400">Compute Hours</span>
                      <span className="text-white">
                        {subData?.usage?.compute_gb_hr?.used?.toFixed(1) ?? '0.0'} / {subData?.usage?.compute_gb_hr?.included ?? 150} GB-hr
                      </span>
                    </div>
                    <div className="h-2 w-full rounded-full bg-zinc-800 overflow-hidden">
                      <div
                        className="h-full bg-blue-500 rounded-full"
                        style={{
                          width: `${Math.min(
                            100,
                            ((subData?.usage?.compute_gb_hr?.used ?? 0) / (subData?.usage?.compute_gb_hr?.included || 1)) * 100
                          )}%`,
                        }}
                      />
                    </div>
                  </div>

                  <div>
                    <div className="flex justify-between text-xs font-mono mb-1.5">
                      <span className="text-zinc-400">Egress Bandwidth</span>
                      <span className="text-white">
                        {subData?.usage?.bandwidth_gb?.used?.toFixed(1) ?? '0.0'} / {subData?.usage?.bandwidth_gb?.included ?? 50} GB
                      </span>
                    </div>
                    <div className="h-2 w-full rounded-full bg-zinc-800 overflow-hidden">
                      <div
                        className="h-full bg-emerald-500 rounded-full"
                        style={{
                          width: `${Math.min(
                            100,
                            ((subData?.usage?.bandwidth_gb?.used ?? 0) / (subData?.usage?.bandwidth_gb?.included || 1)) * 100
                          )}%`,
                        }}
                      />
                    </div>
                  </div>

                  <div className="rounded-lg border border-zinc-800 bg-black/60 p-4 mt-6">
                    <div className="flex items-center justify-between text-xs font-mono">
                      <span className="text-zinc-400">Need more apps or dedicated compute?</span>
                      <span className="font-semibold text-white">Upgrade to Pro</span>
                    </div>
                    <p className="mt-1 text-[11px] text-zinc-500">
                      Pro unlocks 25 apps, 10 databases, custom domains, and cold start prevention.
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}
      </main>

      {/* ========================================================================= */}
      {/* MODAL: DEPLOY APP */}
      {/* ========================================================================= */}
      <AnimatePresence>
        {showDeployModal && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm">
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="relative w-full max-w-lg rounded-2xl border border-white/10 bg-zinc-950 p-6 shadow-2xl overflow-hidden"
            >
              <div className="flex items-center justify-between border-b border-zinc-900 pb-3 mb-4">
                <div className="flex items-center gap-2">
                  <Rocket className="h-5 w-5 text-white" />
                  <h3 className="text-base font-semibold text-white">Deploy New Application</h3>
                </div>
                <button
                  onClick={() => setShowDeployModal(false)}
                  className="rounded-md p-1 text-zinc-400 hover:text-white"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              {appError && (
                <div className="mb-4 rounded-lg border border-red-500/20 bg-red-500/10 p-3 text-xs text-red-300 flex items-center gap-2">
                  <AlertCircle className="h-4 w-4 shrink-0" />
                  <span>{appError}</span>
                </div>
              )}

              <form onSubmit={handleCreateApp} className="space-y-4">
                <div>
                  <label className="block text-xs font-mono text-zinc-400 mb-1">Application Name</label>
                  <input
                    type="text"
                    value={appName}
                    onChange={(e) => setAppName(e.target.value)}
                    placeholder="my-web-service"
                    required
                    className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white placeholder-zinc-500 focus:border-zinc-500 focus:outline-none"
                  />
                </div>

                {/* Source Selection Mode */}
                <div>
                  <label className="block text-xs font-mono text-zinc-400 mb-1.5">Deployment Source</label>
                  <div className="grid grid-cols-3 gap-2">
                    <button
                      type="button"
                      onClick={() => setSourceType('preset')}
                      className={`py-2 px-3 rounded-lg border text-xs font-mono transition-colors ${
                        sourceType === 'preset'
                          ? 'border-white bg-white/10 text-white font-medium'
                          : 'border-zinc-800 bg-zinc-900 text-zinc-400 hover:border-zinc-700'
                      }`}
                    >
                      Presets
                    </button>
                    <button
                      type="button"
                      onClick={() => setSourceType('docker')}
                      className={`py-2 px-3 rounded-lg border text-xs font-mono transition-colors ${
                        sourceType === 'docker'
                          ? 'border-white bg-white/10 text-white font-medium'
                          : 'border-zinc-800 bg-zinc-900 text-zinc-400 hover:border-zinc-700'
                      }`}
                    >
                      Docker Image
                    </button>
                    <button
                      type="button"
                      onClick={() => setSourceType('github')}
                      className={`py-2 px-3 rounded-lg border text-xs font-mono transition-colors ${
                        sourceType === 'github'
                          ? 'border-white bg-white/10 text-white font-medium'
                          : 'border-zinc-800 bg-zinc-900 text-zinc-400 hover:border-zinc-700'
                      }`}
                    >
                      GitHub Repo
                    </button>
                  </div>
                </div>

                {/* Presets dropdown */}
                {sourceType === 'preset' && (
                  <div className="space-y-2">
                    {Object.entries(PRESETS).map(([key, item]) => (
                      <div
                        key={key}
                        onClick={() => {
                          setSelectedPreset(key);
                          setAppPort(item.port);
                        }}
                        className={`p-3 rounded-lg border cursor-pointer transition-all ${
                          selectedPreset === key
                            ? 'border-white/40 bg-white/5'
                            : 'border-zinc-800 bg-zinc-900/50 hover:border-zinc-700'
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <span className="text-xs font-semibold text-white">{item.name}</span>
                          <span className="font-mono text-[10px] text-zinc-400">Port {item.port}</span>
                        </div>
                        <p className="text-[11px] text-zinc-400 mt-0.5">{item.desc}</p>
                      </div>
                    ))}
                  </div>
                )}

                {/* Custom Docker image input */}
                {sourceType === 'docker' && (
                  <div>
                    <label className="block text-xs font-mono text-zinc-400 mb-1">Image Tag</label>
                    <input
                      type="text"
                      value={customImage}
                      onChange={(e) => setCustomImage(e.target.value)}
                      placeholder="e.g. python:3.11-slim or kennethreitz/httpbin"
                      required
                      className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white placeholder-zinc-500 focus:border-zinc-500 focus:outline-none font-mono"
                    />
                  </div>
                )}

                {/* GitHub input */}
                {sourceType === 'github' && (
                  <div className="space-y-3">
                    <div>
                      <label className="block text-xs font-mono text-zinc-400 mb-1">Repository URL</label>
                      <input
                        type="url"
                        value={githubUrl}
                        onChange={(e) => setGithubUrl(e.target.value)}
                        placeholder="https://github.com/username/my-app"
                        required
                        className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white placeholder-zinc-500 focus:border-zinc-500 focus:outline-none font-mono"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-mono text-zinc-400 mb-1">Branch</label>
                      <input
                        type="text"
                        value={githubBranch}
                        onChange={(e) => setGithubBranch(e.target.value)}
                        placeholder="main"
                        className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white placeholder-zinc-500 focus:border-zinc-500 focus:outline-none font-mono"
                      />
                    </div>
                  </div>
                )}

                {/* Port & Memory Settings */}
                <div className="grid grid-cols-2 gap-3 pt-2">
                  <div>
                    <label className="block text-xs font-mono text-zinc-400 mb-1">Container Port</label>
                    <input
                      type="number"
                      value={appPort}
                      onChange={(e) => setAppPort(Number(e.target.value))}
                      required
                      className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white font-mono focus:border-zinc-500 focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-mono text-zinc-400 mb-1">RAM Limit</label>
                    <select
                      value={appRam}
                      onChange={(e) => setAppRam(Number(e.target.value))}
                      className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white font-mono focus:border-zinc-500 focus:outline-none"
                    >
                      <option value={256}>256 MB</option>
                      <option value={512}>512 MB (Standard)</option>
                      <option value={1024}>1024 MB (1 GB)</option>
                    </select>
                  </div>
                </div>

                <div className="pt-4 flex justify-end gap-2 border-t border-zinc-900">
                  <button
                    type="button"
                    onClick={() => setShowDeployModal(false)}
                    className="rounded-lg border border-zinc-800 px-4 py-2 text-xs font-medium text-zinc-300 hover:bg-zinc-900 transition-colors"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={creatingApp}
                    className="flex items-center gap-2 rounded-lg bg-white px-4 py-2 text-xs font-semibold text-black hover:bg-zinc-200 transition-colors disabled:opacity-50"
                  >
                    {creatingApp ? (
                      <>
                        <Loader2 className="h-3.5 w-3.5 animate-spin" /> Provisioning...
                      </>
                    ) : (
                      <>
                        Deploy Application <Rocket className="h-3.5 w-3.5" />
                      </>
                    )}
                  </button>
                </div>
              </form>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* ========================================================================= */}
      {/* MODAL: CREATE DATABASE */}
      {/* ========================================================================= */}
      <AnimatePresence>
        {showDbModal && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm">
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="relative w-full max-w-lg rounded-2xl border border-white/10 bg-zinc-950 p-6 shadow-2xl overflow-hidden"
            >
              <div className="flex items-center justify-between border-b border-zinc-900 pb-3 mb-4">
                <div className="flex items-center gap-2">
                  <Database className="h-5 w-5 text-white" />
                  <h3 className="text-base font-semibold text-white">Create Managed Database</h3>
                </div>
                <button
                  onClick={() => setShowDbModal(false)}
                  className="rounded-md p-1 text-zinc-400 hover:text-white"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              {dbError && (
                <div className="mb-4 rounded-lg border border-red-500/20 bg-red-500/10 p-3 text-xs text-red-300 flex items-center gap-2">
                  <AlertCircle className="h-4 w-4 shrink-0" />
                  <span>{dbError}</span>
                </div>
              )}

              {createdDbResult ? (
                <div className="space-y-4">
                  <div className="rounded-lg border border-emerald-500/20 bg-emerald-500/10 p-4 text-xs text-emerald-300">
                    <p className="font-semibold text-emerald-200">Database Created Successfully!</p>
                    <p className="mt-1 text-[11px] text-zinc-400">
                      Save your credentials below. The database password is only displayed once.
                    </p>
                  </div>

                  <div className="space-y-2 text-xs font-mono">
                    <div className="rounded-lg bg-black border border-zinc-800 p-3">
                      <span className="text-zinc-500 block mb-1">Connection URL:</span>
                      <span className="text-white break-all select-all font-semibold">
                        {createdDbResult.connection_url}
                      </span>
                    </div>

                    <div className="rounded-lg bg-black border border-zinc-800 p-3">
                      <span className="text-zinc-500 block mb-1">Database Password:</span>
                      <span className="text-amber-400 break-all select-all font-semibold">
                        {createdDbResult.db_password}
                      </span>
                    </div>
                  </div>

                  <button
                    onClick={() => {
                      setShowDbModal(false);
                      setCreatedDbResult(null);
                    }}
                    className="w-full rounded-lg bg-white py-2 text-xs font-semibold text-black hover:bg-zinc-200 transition-colors"
                  >
                    Done & Close
                  </button>
                </div>
              ) : (
                <form onSubmit={handleCreateDb} className="space-y-4">
                  <div>
                    <label className="block text-xs font-mono text-zinc-400 mb-1">Database Name</label>
                    <input
                      type="text"
                      value={dbName}
                      onChange={(e) => setDbName(e.target.value)}
                      placeholder="production-db"
                      required
                      className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white placeholder-zinc-500 focus:border-zinc-500 focus:outline-none"
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-mono text-zinc-400 mb-1.5">Engine</label>
                    <div className="grid grid-cols-3 gap-2">
                      <button
                        type="button"
                        onClick={() => setDbEngine('postgresql')}
                        className={`p-3 rounded-lg border text-left transition-all ${
                          dbEngine === 'postgresql'
                            ? 'border-white bg-white/5 text-white'
                            : 'border-zinc-800 bg-zinc-900 text-zinc-400 hover:border-zinc-700'
                        }`}
                      >
                        <span className="text-xs font-bold block">PostgreSQL</span>
                        <span className="text-[10px] text-zinc-500">v16 Engine</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => setDbEngine('redis')}
                        className={`p-3 rounded-lg border text-left transition-all ${
                          dbEngine === 'redis'
                            ? 'border-white bg-white/5 text-white'
                            : 'border-zinc-800 bg-zinc-900 text-zinc-400 hover:border-zinc-700'
                        }`}
                      >
                        <span className="text-xs font-bold block">Redis</span>
                        <span className="text-[10px] text-zinc-500">v7 Cache</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => setDbEngine('mysql')}
                        className={`p-3 rounded-lg border text-left transition-all ${
                          dbEngine === 'mysql'
                            ? 'border-white bg-white/5 text-white'
                            : 'border-zinc-800 bg-zinc-900 text-zinc-400 hover:border-zinc-700'
                        }`}
                      >
                        <span className="text-xs font-bold block">MySQL</span>
                        <span className="text-[10px] text-zinc-500">v8 Database</span>
                      </button>
                    </div>
                  </div>

                  <div>
                    <label className="block text-xs font-mono text-zinc-400 mb-1">RAM Limit</label>
                    <select
                      value={dbRam}
                      onChange={(e) => setDbRam(Number(e.target.value))}
                      className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white font-mono focus:border-zinc-500 focus:outline-none"
                    >
                      <option value={256}>256 MB</option>
                      <option value={512}>512 MB (Hobby Included)</option>
                      <option value={1024}>1024 MB (1 GB)</option>
                    </select>
                  </div>

                  <div className="pt-4 flex justify-end gap-2 border-t border-zinc-900">
                    <button
                      type="button"
                      onClick={() => setShowDbModal(false)}
                      className="rounded-lg border border-zinc-800 px-4 py-2 text-xs font-medium text-zinc-300 hover:bg-zinc-900 transition-colors"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      disabled={creatingDb}
                      className="flex items-center gap-2 rounded-lg bg-white px-4 py-2 text-xs font-semibold text-black hover:bg-zinc-200 transition-colors disabled:opacity-50"
                    >
                      {creatingDb ? (
                        <>
                          <Loader2 className="h-3.5 w-3.5 animate-spin" /> Provisioning DB...
                        </>
                      ) : (
                        <>
                          Create Database <Database className="h-3.5 w-3.5" />
                        </>
                      )}
                    </button>
                  </div>
                </form>
              )}
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* ========================================================================= */}
      {/* MODAL: WALLET TOP UP */}
      {/* ========================================================================= */}
      <AnimatePresence>
        {showWalletModal && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm">
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="relative w-full max-w-lg rounded-2xl border border-white/10 bg-zinc-950 p-6 shadow-2xl overflow-hidden"
            >
              <div className="flex items-center justify-between border-b border-zinc-900 pb-3 mb-4">
                <div className="flex items-center gap-2">
                  <Coins className="h-5 w-5 text-amber-400" />
                  <h3 className="text-base font-semibold text-white">Purchase Credit Packs</h3>
                </div>
                <button
                  onClick={() => setShowWalletModal(false)}
                  className="rounded-md p-1 text-zinc-400 hover:text-white"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              <div className="mb-4 rounded-lg bg-zinc-900/60 border border-zinc-800 p-3 text-xs text-zinc-300">
                Current balance:{' '}
                <span className="font-mono font-bold text-amber-400">
                  {(credits?.balance ?? user?.blockcoin_balance ?? 0).toLocaleString()} credits
                </span>{' '}
                (${((credits?.balance ?? user?.blockcoin_balance ?? 0) / 100).toFixed(2)} USD).
              </div>

              <div className="space-y-3">
                {creditPacks.map((p) => (
                  <div
                    key={p.id}
                    className="flex items-center justify-between rounded-xl border border-zinc-800 bg-zinc-900/50 p-4 hover:border-zinc-700 transition-colors"
                  >
                    <div>
                      <span className="font-mono text-xs uppercase tracking-wider text-zinc-400">{p.id} Pack</span>
                      <div className="text-lg font-bold text-white tracking-tight">
                        {p.credits.toLocaleString()} credits
                      </div>
                      <span className="text-xs text-zinc-400 font-mono">${p.usd} USD</span>
                    </div>

                    <button
                      onClick={() => {
                        alert(
                          `Checkout for ${p.credits} credits ($${p.usd}) initiated. In local dev mode, balance is pre-seeded with 5,000 credits.`
                        );
                        setShowWalletModal(false);
                      }}
                      className="rounded-lg bg-white px-4 py-2 text-xs font-semibold text-black hover:bg-zinc-200 transition-colors"
                    >
                      Buy Pack
                    </button>
                  </div>
                ))}
              </div>

              <div className="mt-6 flex justify-end">
                <button
                  onClick={() => setShowWalletModal(false)}
                  className="rounded-lg border border-zinc-800 px-4 py-2 text-xs font-medium text-zinc-300 hover:bg-zinc-900 transition-colors"
                >
                  Close
                </button>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* ========================================================================= */}
      {/* MODAL: APP LOGS */}
      {/* ========================================================================= */}
      <AnimatePresence>
        {logsModalApp && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm">
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="relative w-full max-w-3xl rounded-2xl border border-white/10 bg-zinc-950 p-6 shadow-2xl flex flex-col max-h-[80vh]"
            >
              <div className="flex items-center justify-between border-b border-zinc-900 pb-3 mb-4">
                <div className="flex items-center gap-2">
                  <Terminal className="h-5 w-5 text-zinc-400" />
                  <h3 className="text-base font-semibold text-white">
                    Logs: <span className="font-mono text-zinc-300">{logsModalApp.name}</span>
                  </h3>
                </div>
                <button
                  onClick={() => setLogsModalApp(null)}
                  className="rounded-md p-1 text-zinc-400 hover:text-white"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              <div className="flex-1 overflow-y-auto rounded-lg bg-black p-4 font-mono text-xs text-zinc-300 border border-zinc-800 leading-relaxed whitespace-pre-wrap">
                {loadingLogs ? (
                  <div className="flex items-center gap-2 text-zinc-500">
                    <Loader2 className="h-4 w-4 animate-spin" /> Fetching container logs...
                  </div>
                ) : appLogs.length > 0 ? (
                  appLogs.join('\n')
                ) : (
                  'No log output recorded yet.'
                )}
              </div>

              <div className="mt-4 flex justify-between items-center text-xs font-mono text-zinc-500">
                <span>Real-time container stdout/stderr</span>
                <button
                  onClick={() => setLogsModalApp(null)}
                  className="rounded-lg bg-white px-4 py-1.5 text-xs font-semibold text-black hover:bg-zinc-200 transition-colors"
                >
                  Close
                </button>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </div>
  );
}
