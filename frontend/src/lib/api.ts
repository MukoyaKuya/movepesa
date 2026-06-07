const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';

type RequestOptions = {
  method?: string;
  headers?: Record<string, string>;
  body?: unknown;
  withAuth?: boolean;
};

async function request<T = unknown>(endpoint: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', headers = {}, body, withAuth = true } = options;

  const config: RequestInit = {
    method,
    headers: {
      'Content-Type': 'application/json',
      ...headers,
    },
  };

  if (withAuth) {
    const token = typeof window !== 'undefined' ? localStorage.getItem('access_token') : null;
    if (token) {
      (config.headers as Record<string, string>)['Authorization'] = `Bearer ${token}`;
    }
  }

  if (body && method !== 'GET') {
    config.body = JSON.stringify(body);
  }

  const response = await fetch(`${API_URL}${endpoint}`, config);

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: response.statusText }));
    throw new Error(error.detail || error.message || `Request failed: ${response.status}`);
  }

  return response.json();
}

export const api = {
  // Auth
  login: (email: string, password: string) =>
    request<{ access: string; refresh: string }>('/auth/login/', {
      method: 'POST',
      body: { email, password },
      withAuth: false,
    }),

  register: (data: { email: string; username: string; password: string; company_name?: string }) =>
    request<{ access: string; refresh: string; user: Record<string, unknown> }>('/auth/registration/', {
      method: 'POST',
      body: data,
      withAuth: false,
    }),

  refreshToken: (refresh: string) =>
    request<{ access: string }>('/auth/token/refresh/', {
      method: 'POST',
      body: { refresh },
      withAuth: false,
    }),

  // Profile
  getProfile: () => request<Record<string, unknown>>('/profile/'),
  updateProfile: (data: Record<string, unknown>) =>
    request<Record<string, unknown>>('/profile/', { method: 'PATCH', body: data }),

  regenerateAPIKey: () =>
    request<{ api_key: string; message: string }>('/profile/regenerate-key/', { method: 'POST' }),

  // Payments
  stkPush: (data: { amount: number; phone_number: string; account_reference: string; transaction_desc?: string }) =>
    request('/payments/stk-push/', { method: 'POST', body: data }),

  queryStkPush: (checkout_request_id: string) =>
    request('/payments/stk-push/query/', { method: 'POST', body: { checkout_request_id } }),

  getTransactions: (params?: string) =>
    request<{ results: Record<string, unknown>[]; count: number }>(`/transactions/${params || ''}`),

  getTransaction: (id: string) => request(`/transactions/${id}/`),

  // Payment Links
  getPaymentLinks: () => request<{ results: Record<string, unknown>[] }>('/payment-links/'),
  createPaymentLink: (data: { amount: number; title: string; description?: string }) =>
    request('/payment-links/', { method: 'POST', body: data }),
  deletePaymentLink: (id: string) =>
    request(`/payment-links/${id}/`, { method: 'DELETE' }),

  // API Keys
  getAPIKeys: () => request<{ results: Record<string, unknown>[] }>('/api-keys/'),
  createAPIKey: (name: string) =>
    request('/api-keys/', { method: 'POST', body: { name } }),
  deleteAPIKey: (id: number) =>
    request(`/api-keys/${id}/`, { method: 'DELETE' }),

  // Webhooks
  getWebhooks: () => request<{ results: Record<string, unknown>[] }>('/webhooks/'),
  createWebhook: (data: { url: string; events?: string[] }) =>
    request('/webhooks/', { method: 'POST', body: data }),
  deleteWebhook: (id: string) =>
    request(`/webhooks/${id}/`, { method: 'DELETE' }),

  // Reconciliation
  getPendingTransactions: () =>
    request<ReconciliationResponse>('/payments/reconciliation/', { method: 'GET' }),

  reconcileTransaction: (id: string) =>
    request<ReconciliationResult>(`/payments/reconciliation/${id}/`, { method: 'POST' }),

  reconcileAll: () =>
    request<{ message: string; count: number }>('/payments/reconciliation/', { method: 'POST' }),
};

export type PendingTransaction = {
  id: string;
  amount: string;
  phone_number: string;
  account_reference: string;
  status: string;
  checkout_request_id: string;
  reconciliation_attempts: number;
  age_seconds: number;
  created_at: string;
};

export type ReconciledTransaction = {
  id: string;
  amount: string;
  phone_number: string;
  account_reference: string;
  status: 'success' | 'failed';
  checkout_request_id: string;
  receipt_number: string;
  result_code: string;
  result_desc: string;
  reconciliation_attempts: number;
  reconciled_at: string;
  created_at: string;
};

export type ReconciliationResponse = {
  pending: {
    count: number;
    results: PendingTransaction[];
  };
  reconciled: ReconciledTransaction[];
};

export type ReconciliationResult = {
  id: string;
  status: string;
  previous_status: string;
  receipt_number: string;
  result_code: string;
  result_desc: string;
  reconciliation_attempts: number;
  message: string;
};
