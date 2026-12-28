const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
const DEFAULT_TIMEOUT_MS = 45000;

let currentAuthToken = '';
let sessionEpoch = 0;
let unauthorizedHandler = null;
const pendingControllers = new Set();

export function setAuthToken(token) {
  currentAuthToken = token || '';
}

export function getAuthToken() {
  return currentAuthToken;
}

export function getSessionEpoch() {
  return sessionEpoch;
}

export function setUnauthorizedHandler(fn) {
  unauthorizedHandler = typeof fn === 'function' ? fn : null;
}

export function cancelPendingUserRequests() {
  sessionEpoch += 1;
  for (const controller of pendingControllers) {
    try {
      controller.abort();
    } catch {
      // ignore abort errors
    }
  }
  pendingControllers.clear();
}

export function extractErrorMessage(err, fallback = 'An unexpected error occurred.') {
  if (!err) return fallback;
  if (typeof err === 'string') {
    return err.trim() || fallback;
  }
  if (Array.isArray(err)) {
    const parts = err
      .map((item) => {
        if (typeof item === 'string') return item;
        if (item && typeof item === 'object') {
          const msg = extractErrorMessage(item.msg || item.message || item.detail, '');
          if (msg && Array.isArray(item.loc) && item.loc.length > 0) {
            const field = item.loc[item.loc.length - 1];
            return field && field !== 'body' ? `${field}: ${msg}` : msg;
          }
          return msg;
        }
        return '';
      })
      .filter(Boolean);
    return parts.length > 0 ? parts.join(' ') : fallback;
  }
  if (typeof err === 'object') {
    const candidates = [
      err.response?.data?.detail,
      err.response?.data?.message,
      err.response?.data?.error,
      err.detail,
      err.message,
      err.error,
      err.msg,
    ];
    for (const candidate of candidates) {
      if (candidate !== undefined && candidate !== null) {
        const extracted = extractErrorMessage(candidate, '');
        if (extracted && extracted !== '[object Object]') {
          return extracted;
        }
      }
    }
  }
  return fallback;
}

async function request(url, options = {}) {
  const controller = new AbortController();
  const requestEpoch = sessionEpoch;
  pendingControllers.add(controller);
  const timer = setTimeout(() => controller.abort(), DEFAULT_TIMEOUT_MS);
  const headers = new Headers(options.headers || {});
  if (currentAuthToken && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${currentAuthToken}`);
  }
  try {
    const res = await fetch(url, {
      ...options,
      headers,
      credentials: 'include',
      signal: controller.signal,
    });
    if (requestEpoch !== sessionEpoch) {
      throw new Error('Session changed. Request cancelled.');
    }
    return await handleResponse(res, url);
  } catch (err) {
    if (err?.name === 'AbortError') {
      throw new Error('Request timed out or was cancelled. Please try again.');
    }
    if (err instanceof TypeError) {
      throw new Error('Unable to reach VisionMate backend. Please ensure the backend server is running.');
    }
    throw new Error(extractErrorMessage(err, 'Request failed. Please try again.'));
  } finally {
    clearTimeout(timer);
    pendingControllers.delete(controller);
  }
}

async function handleResponse(res, url = '') {
  if (!res.ok) {
    if (
      res.status === 401 &&
      !url.includes('/auth/login') &&
      !url.includes('/auth/signup') &&
      unauthorizedHandler
    ) {
      unauthorizedHandler();
    }
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      detail = extractErrorMessage(data, detail);
    } catch {
      // ignore json parse error
    }
    throw new Error(detail);
  }
  return res;
}

export const api = {
  baseUrl: API_BASE,

  async getHealth() {
    const res = await request(`${API_BASE}/health`);
    return res.json();
  },

  async uploadFile(file) {
    const form = new FormData();
    form.append('file', file);
    const res = await request(`${API_BASE}/upload`, { method: 'POST', body: form });
    return res.json();
  },

  async analyzeImage(file, language = 'en', promptHint = '') {
    const form = new FormData();
    form.append('file', file);
    form.append('language', language);
    form.append('prompt_hint', promptHint);
    const res = await request(`${API_BASE}/analyze-image`, { method: 'POST', body: form });
    return res.json();
  },

  async extractOCR(file, language = 'en', explain = true) {
    const form = new FormData();
    form.append('file', file);
    form.append('language', language);
    form.append('explain', String(explain));
    const res = await request(`${API_BASE}/ocr`, { method: 'POST', body: form });
    return res.json();
  },

  async chat({ message, conversationId, imageId, documentId, language = 'en', simpleMode = false }) {
    const res = await request(`${API_BASE}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        message,
        conversation_id: conversationId || null,
        image_id: imageId || null,
        document_id: documentId || null,
        language,
        simple_mode: simpleMode,
      }),
    });
    return res.json();
  },

  async speechToText(audioBlob, language = '') {
    const form = new FormData();
    form.append('file', audioBlob, 'recording.webm');
    if (language) form.append('language', language);
    const res = await request(`${API_BASE}/speech-to-text`, { method: 'POST', body: form });
    return res.json();
  },

  async textToSpeech(text, language = 'en', slow = false) {
    const res = await request(`${API_BASE}/text-to-speech`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, language, slow }),
    });
    return res.blob();
  },

  async translate({ text, targetLanguage, sourceLanguage = 'auto', simplify = false }) {
    const res = await request(`${API_BASE}/translate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        text,
        target_language: targetLanguage,
        source_language: sourceLanguage,
        simplify,
      }),
    });
    return res.json();
  },

  async summarize({ text, language = 'en', simpleMode = true }) {
    const res = await request(`${API_BASE}/summarize`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, language, simple_mode: simpleMode }),
    });
    return res.json();
  },

  async readCurrency(file, language = 'en') {
    const form = new FormData();
    form.append('file', file);
    form.append('language', language);
    const res = await request(`${API_BASE}/currency-reader`, { method: 'POST', body: form });
    return res.json();
  },

  async readHandwriting(file, language = 'en') {
    const form = new FormData();
    form.append('file', file);
    form.append('language', language);
    const res = await request(`${API_BASE}/handwriting-reader`, { method: 'POST', body: form });
    return res.json();
  },

  async getHistory() {
    const res = await request(`${API_BASE}/history`);
    return res.json();
  },

  async deleteHistory(id) {
    const res = await request(`${API_BASE}/history/${encodeURIComponent(id)}`, { method: 'DELETE' });
    return res.json();
  },

  async clearHistory() {
    const res = await request(`${API_BASE}/history`, { method: 'DELETE' });
    return res.json();
  },

  async listConversations() {
    const res = await request(`${API_BASE}/conversations`);
    return res.json();
  },

  async getConversation(id) {
    const res = await request(`${API_BASE}/conversations/${encodeURIComponent(id)}`);
    return res.json();
  },

  async renameConversation(id, title) {
    const res = await request(`${API_BASE}/conversations/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title }),
    });
    return res.json();
  },

  async deleteConversation(id) {
    const res = await request(`${API_BASE}/conversations/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    });
    return res.json();
  },

  async getImage(id) {
    const res = await request(`${API_BASE}/images/${encodeURIComponent(id)}`);
    return res.json();
  },

  async getDocument(id) {
    const res = await request(`${API_BASE}/documents/${encodeURIComponent(id)}`);
    return res.json();
  },

  async getPreferences() {
    const res = await request(`${API_BASE}/preferences`);
    return res.json();
  },

  async updatePreferences(preferences) {
    const res = await request(`${API_BASE}/preferences`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ preferences }),
    });
    return res.json();
  },

  async recognizeIntent({ transcript, currentRoute = '/', language = 'en' }) {
    const res = await request(`${API_BASE}/navigation/intent`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        transcript,
        current_route: currentRoute,
        language,
      }),
    });
    return res.json();
  },

  async getBktProfile() {
    const res = await request(`${API_BASE}/bkt/profile`);
    return res.json();
  },

  async observeBktSkill({ skillId, correct, eventType = 'task_execution' }) {
    const res = await request(`${API_BASE}/bkt/observe`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        skill_id: skillId,
        correct,
        event_type: eventType,
      }),
    });
    return res.json();
  },

  async resetBktProfile() {
    const res = await request(`${API_BASE}/bkt/reset`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({}),
    });
    return res.json();
  },

  async getCameraGuidance({ imageDataUrl, language = 'en' }) {
    const res = await request(`${API_BASE}/camera/guidance`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ image_data_url: imageDataUrl, language }),
    });
    return res.json();
  },

  async getPageOverview(payload) {
    const res = await request(`${API_BASE}/navigation/page-overview`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return res.json();
  },

  async login({ email, password }) {
    const res = await request(`${API_BASE}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });

    return res.json();
  },

  async signup({ email, password }) {
    const res = await request(`${API_BASE}/auth/signup`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });
    return res.json();
  },

  async logout() {
    const res = await request(`${API_BASE}/auth/logout`, {
      method: 'POST',
    });
    return res.json();
  },


  async changePassword({ currentPassword, newPassword, confirmPassword }) {
    const res = await request(`${API_BASE}/auth/change-password`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        current_password: currentPassword,
        new_password: newPassword,
        confirm_password: confirmPassword,
      }),
    });
    return res.json();
  },

  async googleAuth(credential) {
    const res = await request(`${API_BASE}/auth/google`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ credential }),
    });
    return res.json();
  },

  async linkGoogle(credential) {
    const res = await request(`${API_BASE}/auth/google/link`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ credential }),
    });
    return res.json();
  },

  async getMe() {
    const res = await request(`${API_BASE}/auth/me`);
    return res.json();
  },
};
