const API_URL =
  process.env.NEXT_PUBLIC_API_URL ||
  (typeof window !== 'undefined'
    ? `${window.location.protocol}//${window.location.hostname}:8100`
    : 'http://localhost:8100');

interface FetchOptions extends RequestInit {
  token?: string;
}

// Callback invoked after a successful silent token refresh so the auth
// context (or any other subscriber) can update its in-memory state.
let _onTokenRefresh: ((accessToken: string, refreshToken: string) => void) | null = null;
export function onTokenRefresh(cb: typeof _onTokenRefresh) { _onTokenRefresh = cb; }

async function fetchAPI(endpoint: string, options: FetchOptions = {}): Promise<any> {
  const { token, ...fetchOptions } = options;
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string>),
  };

  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const response = await fetch(`${API_URL}${endpoint}`, {
    ...fetchOptions,
    headers,
  });

  // Auto-refresh on 401 if we have a refresh token
  if (response.status === 401 && token && typeof window !== 'undefined') {
    const refreshToken = localStorage.getItem('refresh_token');
    if (refreshToken) {
      try {
        const refreshRes = await fetch(`${API_URL}/api/auth/refresh`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ refresh_token: refreshToken }),
        });
        if (refreshRes.ok) {
          const tokens = await refreshRes.json();
          localStorage.setItem('access_token', tokens.access_token);
          localStorage.setItem('refresh_token', tokens.refresh_token);
          _onTokenRefresh?.(tokens.access_token, tokens.refresh_token);
          // Retry the original request with the new token
          headers['Authorization'] = `Bearer ${tokens.access_token}`;
          const retry = await fetch(`${API_URL}${endpoint}`, { ...fetchOptions, headers });
          if (!retry.ok) {
            const error = await retry.json().catch(() => ({ detail: 'An error occurred' }));
            throw new Error(error.detail || `HTTP ${retry.status}`);
          }
          if (retry.status === 204) return null;
          return retry.json();
        }
      } catch {
        // Refresh failed — fall through to original error
      }
    }
  }

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'An error occurred' }));
    throw new Error(error.detail || `HTTP ${response.status}`);
  }

  if (response.status === 204) return null;
  return response.json();
}

// Auth
export const authAPI = {
  login: (email: string, password: string) =>
    fetchAPI('/api/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }),
  register: (email: string, password: string, full_name: string) =>
    fetchAPI('/api/auth/register', { method: 'POST', body: JSON.stringify({ email, password, full_name }) }),
  refresh: (refresh_token: string) =>
    fetchAPI('/api/auth/refresh', { method: 'POST', body: JSON.stringify({ refresh_token }) }),
  me: (token: string) =>
    fetchAPI('/api/auth/me', { token }),
  updateProfile: (token: string, data: { full_name?: string }) =>
    fetchAPI('/api/auth/me', { token, method: 'PATCH', body: JSON.stringify(data) }),
  changePassword: (token: string, current_password: string, new_password: string) =>
    fetchAPI('/api/auth/change-password', { token, method: 'POST', body: JSON.stringify({ current_password, new_password }) }),
  forgotPassword: (email: string) =>
    fetchAPI('/api/auth/forgot-password', { method: 'POST', body: JSON.stringify({ email }) }),
  resetPassword: (token: string, new_password: string) =>
    fetchAPI('/api/auth/reset-password', { method: 'POST', body: JSON.stringify({ token, new_password }) }),
};

// Assessments
export const assessmentsAPI = {
  create: (token: string, data: { supplier_name: string; country_code: string; sector?: string }) =>
    fetchAPI('/api/assessments/', { token, method: 'POST', body: JSON.stringify(data) }),
  list: (token: string) =>
    fetchAPI('/api/assessments/', { token }),
  get: (token: string, id: string) =>
    fetchAPI(`/api/assessments/${id}`, { token }),
  cancel: (token: string, id: string) =>
    fetchAPI(`/api/assessments/${id}/cancel`, { token, method: 'POST' }),
  delete: (token: string, id: string) =>
    fetchAPI(`/api/assessments/${id}`, { token, method: 'DELETE' }),
  results: (token: string, id: string) =>
    fetchAPI(`/api/assessments/${id}/results`, { token }),
  statusStreamUrl: (id: string, token: string) =>
    `${API_URL}/api/assessments/${id}/status-stream?token=${encodeURIComponent(token)}`,
};

// SRMF Config (admin)
export const configAPI = {
  list: (token: string) =>
    fetchAPI('/api/admin/srmf-configs/', { token }),
  get: (token: string, key: string) =>
    fetchAPI(`/api/admin/srmf-configs/${key}`, { token }),
  patchRiskFramework: (token: string, data: Record<string, unknown>) =>
    fetchAPI('/api/admin/srmf-configs/risk-framework', { token, method: 'PATCH', body: JSON.stringify(data) }),
  patchEntityResolution: (token: string, data: Record<string, unknown>) =>
    fetchAPI('/api/admin/srmf-configs/entity-resolution', { token, method: 'PATCH', body: JSON.stringify(data) }),
  patchSourceCatalog: (token: string, data: Record<string, unknown>) =>
    fetchAPI('/api/admin/srmf-configs/source-catalog', { token, method: 'PATCH', body: JSON.stringify(data) }),
  patchPrompts: (token: string, data: Record<string, unknown>) =>
    fetchAPI('/api/admin/srmf-configs/prompts', { token, method: 'PATCH', body: JSON.stringify(data) }),
  history: (token: string, key: string) =>
    fetchAPI(`/api/admin/srmf-configs/${key}/history`, { token }),
  reset: (token: string, key: string) =>
    fetchAPI(`/api/admin/srmf-configs/${key}/reset`, { token, method: 'POST' }),
};

// Users (admin)
export const usersAPI = {
  list: (token: string) =>
    fetchAPI('/api/users/', { token }),
  create: (token: string, data: { email: string; password: string; full_name: string; role: string }) =>
    fetchAPI('/api/users/', { token, method: 'POST', body: JSON.stringify(data) }),
  update: (token: string, userId: string, data: Record<string, unknown>) =>
    fetchAPI(`/api/users/${userId}`, { token, method: 'PATCH', body: JSON.stringify(data) }),
  resetPassword: (token: string, userId: string, new_password: string) =>
    fetchAPI(`/api/users/${userId}/reset-password`, { token, method: 'POST', body: JSON.stringify({ new_password }) }),
};
