const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
const DEFAULT_TIMEOUT_MS = 45000;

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
  const timer = setTimeout(() => controller.abort(), DEFAULT_TIMEOUT_MS);
  try {
    const res = await fetch(url, { ...options, signal: controller.signal });
    return await handleResponse(res);
  } catch (err) {
    if (err?.name === 'AbortError') {
      throw new Error('Request timed out. Please try again.');
    }
    if (err instanceof TypeError) {
      throw new Error('Unable to reach VisionMate backend. Please ensure the backend server is running.');
    }
    throw new Error(extractErrorMessage(err, 'Request failed. Please try again.'));
  } finally {
    clearTimeout(timer);
  }
}

async function handleResponse(res) {
  if (!res.ok) {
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

  async getPreferences() {
    const res = await request(`${API_BASE}/preferences`);
    return res.json();
  },

  async updatePreferences(preferences) {
    const res = await request(`${API_BASE}/preferences`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_id: 'default-user', preferences }),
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
        user_id: 'default-user',
      }),
    });
    return res.json();
  },

  async getBktProfile() {
    const res = await request(`${API_BASE}/bkt/profile?user_id=default-user`);
    return res.json();
  },

  async observeBktSkill({ skillId, correct, eventType = 'task_execution' }) {
    const res = await request(`${API_BASE}/bkt/observe`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        user_id: 'default-user',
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
      body: JSON.stringify({ user_id: 'default-user' }),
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
};
