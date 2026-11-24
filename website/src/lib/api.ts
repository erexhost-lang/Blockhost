// API client for Blockhost Frontend & Dashboard

export interface User {
  id: string;
  email: string;
  nickname?: string;
  name?: string;
  blockcoin_balance: number;
  email_verified: boolean;
}

export interface PlanEntitlements {
  max_apps: number;
  max_databases: number;
  max_ram_mb_per_app: number;
  max_cpu_per_app: number;
  max_storage_mb_per_app: number;
  custom_domains: boolean;
  auto_sleep_minutes: number | null;
  included_bandwidth_gb: number;
  included_compute_gb_hr: number;
  monthly_credit_usd: number;
  teams: boolean;
}

export interface PlanInfo {
  id: string;
  tier: string;
  name: string;
  tagline: string;
  price_monthly: string | null;
  currency: string;
  features: string[];
}

export interface PlatformPlanInfo extends PlanInfo {
  active: boolean;
  is_custom: boolean;
  sort_order: number;
  entitlements: PlanEntitlements;
}

export interface UsageMetric {
  used: number;
  included: number;
  unit_price: number | null;
  billable_overage: number;
}

export interface UsageSummary {
  period: string;
  plan_id: string;
  tier: string;
  compute_gb_hr: UsageMetric;
  bandwidth_gb: UsageMetric;
  estimated_overage_usd: number;
  hard_cap_exceeded: boolean;
  spend_cap_usd: number | null;
  cap_utilization_pct: number | null;
}

export interface SubscriptionResponse {
  plan: PlanInfo;
  entitlements: PlanEntitlements;
  subscription: {
    id: string;
    status: string | null;
    provider: string | null;
    expires_at: string | null;
    provider_subscription_id?: string | null;
    cancel_at_period_end?: boolean;
    grace_period_ends_at?: string | null;
  } | null;
  usage: UsageSummary;
}

export interface CreditBalance {
  balance: number;
  currency: string;
  usd_value: number;
}

export interface CreditPack {
  id: string;
  credits: number;
  usd: number;
  price_id_configured: boolean;
}

export interface DomainAvailability {
  domain: string;
  available: boolean;
  status: string;
  premium: boolean;
  environment: 'sandbox' | 'live';
  can_purchase: false;
  purchase_message: string;
}

export interface DomainSearchResponse {
  name: string;
  results: DomainAvailability[];
}

export interface AppDeployment {
  id: string;
  owner_id: string;
  name: string;
  deployment_kind: string;
  source_type: string;
  docker_image?: string | null;
  github_repo_url?: string | null;
  github_branch?: string;
  build_command?: string | null;
  start_command?: string | null;
  install_command?: string | null;
  output_directory?: string | null;
  runtime_version?: string | null;
  health_check_path?: string | null;
  startup_timeout_seconds?: number;
  webhook_url?: string | null;
  internal_port: number;
  ram_limit_mb: number;
  cpu_limit: number;
  storage_limit_mb: number;
  state: 'created' | 'building' | 'running' | 'suspended' | 'stopped' | 'error' | 'crash_loop' | string;
  build_progress?: string | null;
  health_status: string;
  restart_count: number;
  error_message?: string | null;
  container_id?: string | null;
  host_port?: number | null;
  default_domain?: string | null;
  public_url?: string | null;
  created_at: string;
  updated_at: string;
}

export interface DatabaseInstance {
  id: string;
  project_id: string;
  name: string;
  engine: 'postgresql' | 'redis' | 'mysql' | string;
  version: string;
  internal_hostname: string;
  internal_port: number;
  db_name: string;
  db_username: string;
  ram_limit_mb: number;
  cpu_limit: number;
  storage_limit_mb: number;
  state: 'created' | 'running' | 'stopped' | 'error' | string;
  created_at: string;
  updated_at: string;
  db_password?: string;
  connection_url?: string;
}

export interface Project {
  id: string;
  owner_id: string;
  name: string;
  created_at: string;
  updated_at: string;
}

// Token & Session Storage
const TOKEN_KEY = 'bh_auth_token';
const USER_KEY = 'bh_auth_user';

export function getToken(): string | null {
  if (typeof window === 'undefined') return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function getUser(): User | null {
  if (typeof window === 'undefined') return null;
  const raw = localStorage.getItem(USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

export function setAuth(token: string, user: User): void {
  if (typeof window === 'undefined') return;
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function clearAuth(): void {
  if (typeof window === 'undefined') return;
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

export async function apiFetch<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(options.headers || {});

  if (!headers.has('Content-Type') && !(options.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json');
  }

  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const url = endpoint.startsWith('http') ? endpoint : endpoint;
  const res = await fetch(url, {
    ...options,
    headers,
  });

  if (res.status === 401) {
    clearAuth();
    if (typeof window !== 'undefined' && !window.location.pathname.startsWith('/login')) {
      window.location.href = '/login';
    }
  }

  if (!res.ok) {
    let errorDetail = `Request failed: ${res.statusText}`;
    try {
      const data = await res.json();
      if (typeof data.detail === 'string') {
        errorDetail = data.detail;
      } else if (data.detail && typeof data.detail.message === 'string') {
        errorDetail = data.detail.message;
      } else if (Array.isArray(data.detail)) {
        errorDetail = data.detail.map((issue: any) => {
          const location = Array.isArray(issue?.loc) ? issue.loc.filter(Boolean).join('.') : 'request';
          const message = typeof issue?.msg === 'string' ? issue.msg : 'Invalid value';
          return `${location}: ${message}`;
        }).join('; ') || errorDetail;
      } else if (data.message) {
        errorDetail = data.message;
      }
    } catch {
      // fallback
    }
    throw new Error(errorDetail);
  }

  if (res.status === 204) {
    return null as unknown as T;
  }

  return res.json();
}

// ---------------------------------------------------------------------------
// Auth Endpoints
// ---------------------------------------------------------------------------
export async function apiLogin(email: string, password: string): Promise<{ access_token: string; user: User }> {
  const data = await apiFetch<{ access_token: string; user: User }>('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
  });
  setAuth(data.access_token, data.user);
  return data;
}

export async function apiVerifyEmail(email: string, otp: string): Promise<{ access_token: string; user: User }> {
  const data = await apiFetch<{ access_token: string; user: User }>('/api/auth/verify-email', {
    method: 'POST',
    body: JSON.stringify({ email, otp }),
  });
  setAuth(data.access_token, data.user);
  return data;
}

export async function apiResendVerification(email: string): Promise<{ status: string; message: string; development_otp?: string | null }> {
  return apiFetch('/api/auth/resend-verification', {
    method: 'POST',
    body: JSON.stringify({ email }),
  });
}

export async function apiRequestPasswordReset(email: string): Promise<{ status: string; message: string; development_reset_token?: string }> {
  return await apiFetch('/api/auth/password-reset/request', {
    method: 'POST',
    body: JSON.stringify({ email }),
  });
}

export async function apiConfirmPasswordReset(token: string, newPassword: string): Promise<{ status: string; message: string }> {
  return await apiFetch('/api/auth/password-reset/confirm', {
    method: 'POST',
    body: JSON.stringify({ token, new_password: newPassword }),
  });
}

export async function apiSignup(email: string, password: string, nickname?: string): Promise<any> {
  return await apiFetch('/api/auth/signup', {
    method: 'POST',
    body: JSON.stringify({ email, password, nickname: nickname || email.split('@')[0] }),
  });
}

export async function apiGetMe(): Promise<User> {
  const user = await apiFetch<User>('/api/auth/me');
  if (typeof window !== 'undefined') {
    localStorage.setItem(USER_KEY, JSON.stringify(user));
  }
  return user;
}

// ---------------------------------------------------------------------------
// Billing, Entitlements & Credits
// ---------------------------------------------------------------------------
export async function apiGetSubscription(): Promise<SubscriptionResponse> {
  return await apiFetch<SubscriptionResponse>('/api/billing/platform/subscription');
}

export async function apiGetPlatformPlans(): Promise<PlatformPlanInfo[]> {
  return apiFetch<PlatformPlanInfo[]>('/api/billing/platform/plans');
}

export async function apiStartPlatformCheckout(planId: string): Promise<{ checkout_url: string }> {
  return apiFetch<{ checkout_url: string }>(`/api/billing/platform/checkout/${encodeURIComponent(planId)}`);
}

export async function apiCancelPlatformSubscription(): Promise<{ scheduled: boolean; effective_at: string | null }> {
  return apiFetch<{ scheduled: boolean; effective_at: string | null }>('/api/billing/platform/subscription', { method: 'DELETE' });
}

export async function apiGetCredits(): Promise<CreditBalance> {
  return await apiFetch<CreditBalance>('/api/credits/balance');
}

export async function apiCheckDomainAvailability(domain: string): Promise<DomainSearchResponse> {
  return apiFetch<DomainSearchResponse>(`/api/domains/availability?domain=${encodeURIComponent(domain)}`);
}

export async function apiGetCreditPacks(): Promise<CreditPack[]> {
  return await apiFetch<CreditPack[]>('/api/credits/packs');
}

export async function apiCheckoutPack(packId: string): Promise<any> {
  return await apiFetch(`/api/credits/checkout/${packId}`, {
    method: 'POST',
  });
}

// ---------------------------------------------------------------------------
// Apps & Deployments
// ---------------------------------------------------------------------------
export async function apiGetApps(): Promise<AppDeployment[]> {
  return await apiFetch<AppDeployment[]>('/api/apps');
}

export interface CreateAppPayload {
  name: string;
  deployment_kind?: string;
  source_type?: string;
  docker_image?: string;
  github_repo_url?: string;
  github_branch?: string;
  internal_port: number;
  ram_limit_mb: number;
  cpu_limit?: number;
  storage_limit_mb?: number;
  project_id?: string | null;
}

export async function apiCreateApp(payload: CreateAppPayload): Promise<AppDeployment> {
  return await apiFetch<AppDeployment>('/api/apps', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function apiUploadAppSource(id: string, file: File): Promise<{ status: string; size_bytes: number }> {
  const body = new FormData();
  body.append('file', file);
  return apiFetch<{ status: string; size_bytes: number }>(`/api/apps/${id}/source`, { method: 'POST', body });
}

export interface AppSettingsUpdate {
  build_command?: string | null;
  start_command?: string | null;
  install_command?: string | null;
  output_directory?: string | null;
  runtime_version?: string | null;
  health_check_path?: string | null;
  github_branch?: string | null;
  internal_port?: number;
  startup_timeout_seconds?: number;
}

export async function apiUpdateAppSettings(id: string, settings: AppSettingsUpdate): Promise<AppDeployment> {
  return apiFetch<AppDeployment>(`/api/apps/${id}/settings`, {
    method: 'PATCH',
    body: JSON.stringify(settings),
  });
}

export async function apiDeployApp(id: string): Promise<AppDeployment> {
  return await apiFetch<AppDeployment>(`/api/apps/${id}/deploy`, {
    method: 'POST',
  });
}

export async function apiRestartApp(id: string): Promise<AppDeployment> {
  return await apiFetch<AppDeployment>(`/api/apps/${id}/restart`, {
    method: 'POST',
  });
}

export async function apiStopApp(id: string): Promise<AppDeployment> {
  return await apiFetch<AppDeployment>(`/api/apps/${id}/stop`, {
    method: 'POST',
  });
}

export async function apiDeleteApp(id: string): Promise<void> {
  return await apiFetch<void>(`/api/apps/${id}`, {
    method: 'DELETE',
  });
}

export type AppLogType = 'build' | 'runtime' | 'crash';

export async function apiGetAppLogs(
  id: string,
  type: AppLogType = 'runtime',
): Promise<string[] | { lines?: string[]; logs?: string[]; type?: AppLogType; error?: string }> {
  return await apiFetch<string[] | { lines?: string[]; logs?: string[]; type?: AppLogType; error?: string }>(
    `/api/apps/${id}/logs?type=${type}`,
  );
}

// ---------------------------------------------------------------------------
// Databases
// ---------------------------------------------------------------------------
export async function apiGetDatabases(): Promise<DatabaseInstance[]> {
  return await apiFetch<DatabaseInstance[]>('/api/databases');
}

export async function apiGetDatabase(id: string): Promise<DatabaseInstance> {
  return await apiFetch<DatabaseInstance>(`/api/databases/${id}`);
}

export async function apiGetDatabaseCredentials(id: string): Promise<{ db_password: string; connection_url: string }> {
  return apiFetch<{ db_password: string; connection_url: string }>(`/api/databases/${id}/credentials`);
}

export interface CreateDatabasePayload {
  name: string;
  engine: 'postgresql' | 'redis' | 'mysql';
  version: string;
  ram_limit_mb: number;
  project_id: string;
  cpu_limit?: number;
  storage_limit_mb?: number;
}

export async function apiCreateDatabase(payload: CreateDatabasePayload): Promise<DatabaseInstance> {
  return await apiFetch<DatabaseInstance>('/api/databases', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function apiStartDatabase(id: string): Promise<DatabaseInstance> {
  return await apiFetch<DatabaseInstance>(`/api/databases/${id}/start`, {
    method: 'POST',
  });
}

export async function apiStopDatabase(id: string): Promise<DatabaseInstance> {
  return await apiFetch<DatabaseInstance>(`/api/databases/${id}/stop`, {
    method: 'POST',
  });
}

export async function apiRestartDatabase(id: string): Promise<DatabaseInstance> {
  return await apiFetch<DatabaseInstance>(`/api/databases/${id}/restart`, {
    method: 'POST',
  });
}

export async function apiDeleteDatabase(id: string): Promise<void> {
  return await apiFetch<void>(`/api/databases/${id}`, {
    method: 'DELETE',
  });
}

// ---------------------------------------------------------------------------
// Projects
// ---------------------------------------------------------------------------
export async function apiGetProjects(): Promise<Project[]> {
  return await apiFetch<Project[]>('/api/projects');
}

export async function apiCreateProject(name: string): Promise<Project> {
  return await apiFetch<Project>('/api/projects', {
    method: 'POST',
    body: JSON.stringify({ name }),
  });
}
