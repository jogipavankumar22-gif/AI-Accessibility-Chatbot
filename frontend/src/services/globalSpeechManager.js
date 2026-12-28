import { api } from '../services/api';

export function cleanTextForSpeech(text) {
  if (!text) return '';
  return text
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/`/g, '')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/https?:\/\/\S+/g, ' ')
    .replace(/^\s{0,3}#{1,6}\s+/gm, '')
    .replace(/[*_~]+/g, '')
    .replace(/\|/g, ', ')
    .replace(/\n{2,}/g, '. ')
    .replace(/[ \t]{2,}/g, ' ')
    .trim();
}

/**
 * Singleton Global Speech Manager shared across the entire VisionMate application.
 * Guarantees that at most ONE application-generated voice speaks at any time,
 * and cancels in-flight async TTS fetches when interrupted or superseded.
 */
class GlobalSpeechManager {
  constructor() {
    this.status = 'idle'; // idle | loading | playing | paused
    this.activeText = '';
    this.lastText = '';
    this.lastLang = 'en';
    this.voices = [];
    this.audioEl = null;
    this.objectUrl = null;
    this.requestId = 0;
    this.listeners = new Set();
    this.latestPrefs = {
      speech_speed: 1.0,
      speech_volume: 1.0,
      preferred_language: 'en',
      preferred_voice: '',
    };

    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      const loadVoices = () => {
        this.voices = window.speechSynthesis.getVoices() || [];
        this._emit();
      };
      loadVoices();
      window.speechSynthesis.onvoiceschanged = loadVoices;
    }
  }

  subscribe(listener) {
    this.listeners.add(listener);
    listener(this.getSnapshot());
    return () => {
      this.listeners.delete(listener);
    };
  }

  getSnapshot() {
    return {
      status: this.status,
      activeText: this.activeText,
      voices: this.voices,
      speed: this.latestPrefs.speech_speed || 1.0,
    };
  }

  _emit() {
    const snap = this.getSnapshot();
    this.listeners.forEach((fn) => fn(snap));
  }

  syncPreferences(prefs) {
    if (!prefs) return;
    this.latestPrefs = { ...this.latestPrefs, ...prefs };
    if (this.audioEl) {
      this.audioEl.playbackRate = this.latestPrefs.speech_speed || 1.0;
      this.audioEl.volume = this.latestPrefs.speech_volume ?? 1.0;
    }
  }

  isSpeaking() {
    return this.status === 'playing' || this.status === 'loading';
  }

  clearQueue() {
    this.requestId += 1;
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
  }

  _cleanupAudio() {
    if (this.audioEl) {
      this.audioEl.onplay = null;
      this.audioEl.onpause = null;
      this.audioEl.onended = null;
      this.audioEl.onerror = null;
      this.audioEl.pause();
      this.audioEl.currentTime = 0;
      this.audioEl = null;
    }
    if (this.objectUrl) {
      URL.revokeObjectURL(this.objectUrl);
      this.objectUrl = null;
    }
  }

  stop() {
    this.requestId += 1;
    this._cleanupAudio();
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
    this.activeText = '';
    this.status = 'idle';
    this._emit();
  }

  cancel() {
    this.stop();
  }

  _speakWithBrowserFallback(rawText, spokenText, language, reqId) {
    if (reqId !== this.requestId) return;
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) {
      this.activeText = '';
      this.status = 'idle';
      this._emit();
      return;
    }

    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(spokenText);
    utterance.rate = this.latestPrefs.speech_speed || 1.0;
    utterance.volume = this.latestPrefs.speech_volume ?? 1.0;
    const targetLang = language || this.latestPrefs.preferred_language || 'en';
    utterance.lang = targetLang;

    if (this.latestPrefs.preferred_voice) {
      const matched = this.voices.find((v) => v.name === this.latestPrefs.preferred_voice);
      if (matched) utterance.voice = matched;
    } else {
      const langPrefix = targetLang.toLowerCase().split('-')[0];
      const matchedByLang = this.voices.find((v) =>
        (v.lang || '').toLowerCase().startsWith(langPrefix)
      );
      if (matchedByLang) utterance.voice = matchedByLang;
    }

    utterance.onstart = () => {
      if (reqId !== this.requestId) {
        window.speechSynthesis.cancel();
        return;
      }
      this.activeText = rawText;
      this.status = 'playing';
      this._emit();
    };
    utterance.onpause = () => {
      if (reqId !== this.requestId) return;
      this.status = 'paused';
      this._emit();
    };
    utterance.onresume = () => {
      if (reqId !== this.requestId) return;
      this.status = 'playing';
      this._emit();
    };
    utterance.onend = () => {
      if (reqId !== this.requestId) return;
      this.activeText = '';
      this.status = 'idle';
      this._emit();
    };
    utterance.onerror = () => {
      if (reqId !== this.requestId) return;
      this.activeText = '';
      this.status = 'idle';
      this._emit();
    };

    window.speechSynthesis.speak(utterance);
  }

  async speak(text, langOverride) {
    if (!text || !text.trim()) return;
    // Immediately cancel any active or in-flight speech before starting new speech
    this.stop();
    const currentReqId = this.requestId;
    const spokenText = cleanTextForSpeech(text) || text.trim();
    const lang = langOverride || this.latestPrefs.preferred_language || 'en';

    this.activeText = text;
    this.lastText = text;
    this.lastLang = lang;
    this.status = 'loading';
    this._emit();

    try {
      const blob = await api.textToSpeech(
        spokenText,
        lang,
        (this.latestPrefs.speech_speed || 1.0) < 0.85
      );
      // Discard stale async response if superseded or cancelled while fetching
      if (currentReqId !== this.requestId) return;

      const url = URL.createObjectURL(blob);
      this.objectUrl = url;
      const audio = new Audio(url);
      audio.playbackRate = this.latestPrefs.speech_speed || 1.0;
      audio.volume = this.latestPrefs.speech_volume ?? 1.0;

      audio.onplay = () => {
        if (currentReqId !== this.requestId) {
          audio.pause();
          return;
        }
        this.status = 'playing';
        this._emit();
      };
      audio.onpause = () => {
        if (currentReqId !== this.requestId) return;
        if (!audio.ended) {
          this.status = 'paused';
          this._emit();
        }
      };
      audio.onended = () => {
        if (currentReqId !== this.requestId) return;
        this._cleanupAudio();
        this.activeText = '';
        this.status = 'idle';
        this._emit();
      };
      audio.onerror = () => {
        if (currentReqId !== this.requestId) return;
        this._cleanupAudio();
        this._speakWithBrowserFallback(text, spokenText, lang, currentReqId);
      };

      this.audioEl = audio;
      await audio.play();
    } catch {
      if (currentReqId !== this.requestId) return;
      this._cleanupAudio();
      this._speakWithBrowserFallback(text, spokenText, lang, currentReqId);
    }
  }

  pause() {
    if (this.audioEl && !this.audioEl.paused) {
      this.audioEl.pause();
      this.status = 'paused';
      this._emit();
    } else if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.pause();
      this.status = 'paused';
      this._emit();
    }
  }

  resume() {
    if (this.audioEl && this.audioEl.paused) {
      this.audioEl.play();
      this.status = 'playing';
      this._emit();
    } else if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.resume();
      this.status = 'playing';
      this._emit();
    }
  }

  async repeat() {
    if (!this.lastText) return;
    await this.speak(this.lastText, this.lastLang);
  }
}

export const globalSpeechManager = new GlobalSpeechManager();
