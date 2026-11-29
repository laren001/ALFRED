/**
 * API Client — ALFRED Frontend
 * Thin wrapper around fetch with error handling, auth, and TypeScript-like responses
 */

const DEFAULT_HEADERS = {
  'Content-Type': 'application/json',
  'Accept': 'application/json',
};

export class ApiError extends Error {
  constructor(message, status, data) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.data = data;
  }
}

export class ApiClient {
  constructor(baseUrl = '', options = {}) {
    this.baseUrl = baseUrl.replace(/\/+$/, '');
    this.defaultHeaders = { ...DEFAULT_HEADERS, ...options.headers };
    this.timeout = options.timeout || 30000;
  }

  async request(endpoint, options = {}) {
    const url = `${this.baseUrl}${endpoint}`;
    const method = (options.method || 'GET').toUpperCase();
    const headers = { ...this.defaultHeaders, ...options.headers };

    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), this.timeout);

    const config = {
      method,
      headers,
      signal: controller.signal,
      credentials: 'same-origin',
    };

    if (options.body && method !== 'GET' && method !== 'HEAD') {
      config.body = typeof options.body === 'string' ? options.body : JSON.stringify(options.body);
    }

    try {
      const response = await fetch(url, config);
      clearTimeout(timeoutId);

      const contentType = response.headers.get('content-type') || '';
      const isJson = contentType.includes('application/json');
      const data = isJson ? await response.json() : await response.text();

      if (!response.ok) {
        const message = isJson && data?.error ? data.error : `HTTP ${response.status}: ${response.statusText}`;
        throw new ApiError(message, response.status, data);
      }

      return data;
    } catch (err) {
      clearTimeout(timeoutId);
      if (err instanceof ApiError) throw err;
      if (err.name === 'AbortError') throw new ApiError('Request timeout', 408);
      throw new ApiError(err.message || 'Network error', 0);
    }
  }

  get(endpoint, params) {
    const url = params ? `${endpoint}?${new URLSearchParams(params).toString()}` : endpoint;
    return this.request(url, { method: 'GET' });
  }

  post(endpoint, body) {
    return this.request(endpoint, { method: 'POST', body });
  }

  put(endpoint, body) {
    return this.request(endpoint, { method: 'PUT', body });
  }

  patch(endpoint, body) {
    return this.request(endpoint, { method: 'PATCH', body });
  }

  delete(endpoint) {
    return this.request(endpoint, { method: 'DELETE' });
  }

  // Convenience methods for ALFRED endpoints
  async sendCommand(transcript, actor = 'demo-user', model) {
    return this.post('/api/commands', { transcript, actor, model });
  }

  async approvePlan(planId, method, confirmation, actor) {
    return this.post(`/api/plans/${planId}/approve`, { method, confirmation, actor });
  }

  async getState() {
    return this.get('/api/state');
  }

  async getModels() {
    return this.get('/api/models');
  }

  async getVoices() {
    return this.get('/api/tts/voices');
  }

  async speak(text, voice, speed) {
    return this.post('/api/tts', { text, voice, speed });
  }

  // Email endpoints
  async readEmails(folder = 'INBOX', limit = 20, offset = 0) {
    return this.get('/api/email/read', { folder, limit, offset });
  }

  async searchEmails(query, limit = 20) {
    return this.get('/api/email/search', { q: query, limit });
  }

  async getEmail(messageId) {
    return this.get(`/api/email/${messageId}`);
  }

  async sendEmail(to, subject, body, threadId) {
    return this.post('/api/email/send', { to, subject, body, thread_id: threadId });
  }

  async replyEmail(messageId, body) {
    return this.post(`/api/email/${messageId}/reply`, { body });
  }

  async triageEmails(limit = 50) {
    return this.post('/api/email/triage', { limit });
  }

  async processEmails(limit = 20) {
    return this.post('/api/email/process', { limit });
  }

  // Briefing endpoints
  async generateBriefing(type, context = {}) {
    return this.post('/api/briefing/generate', { type, context });
  }

  async getBriefingSchedule() {
    return this.get('/api/briefing/schedule');
  }

  async startBriefings() {
    return this.post('/api/briefing/start');
  }

  async stopBriefings() {
    return this.post('/api/briefing/stop');
  }

  async triggerNudge() {
    return this.post('/api/briefing/nudge');
  }

  // Routing
  async classifyIntent(text) {
    return this.post('/api/route/classify', { text });
  }
}

/**
 * Create a default API client instance
 */
export const api = new ApiClient('');