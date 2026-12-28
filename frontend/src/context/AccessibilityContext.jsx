import React, { createContext, useContext, useEffect, useState } from 'react';
import { api } from '../services/api';
import { useAuth } from './AuthContext';

const LEGACY_STORAGE_KEY = 'visionmate_preferences_v1';

function getStorageKey(userId) {
  return userId ? `visionmate_preferences_v2_${userId}` : null;
}

export const DEFAULT_PREFERENCES = {
  text_size: 'medium',
  text_spacing: 'normal',
  high_contrast: false,
  speech_speed: 1.0,
  speech_volume: 1.0,
  preferred_language: 'en',
  preferred_voice: '',
  simplified_reading_mode: false,
  emergency_contact_name: '',
  emergency_contact_phone: '',
  audio_navigation_enabled: true,
  adaptive_bkt_enabled: true,
  guidance_mode: 'adaptive',
  auto_announcements: true,
  continuous_listening: false,
  voice_command_language: 'en',
};

const AccessibilityContext = createContext(null);

export function AccessibilityProvider({ children }) {
  const { user, registerCleanupHandler } = useAuth();
  const userId = user?.userId || '';

  const [preferences, setPreferences] = useState(() => {
    const key = getStorageKey(userId);
    if (!key) return DEFAULT_PREFERENCES;
    try {
      const saved = localStorage.getItem(key);
      return saved ? { ...DEFAULT_PREFERENCES, ...JSON.parse(saved) } : DEFAULT_PREFERENCES;
    } catch {
      return DEFAULT_PREFERENCES;
    }
  });
  const [reopenPayload, setReopenPayload] = useState(null);
  const [activeMedia, setActiveMedia] = useState(null); // { type: 'image' | 'document', imageId?, documentId?, filename }

  // Remove legacy un-scoped preference key so settings never leak across accounts
  useEffect(() => {
    try {
      localStorage.removeItem(LEGACY_STORAGE_KEY);
    } catch {
      // ignore storage errors
    }
  }, []);

  // Clear ephemeral in-memory context on logout
  useEffect(() => {
    return registerCleanupHandler(() => {
      setReopenPayload(null);
      setActiveMedia(null);
      setPreferences(DEFAULT_PREFERENCES);
    });
  }, [registerCleanupHandler]);

  // Sync preferences to DOM attributes and per-user localStorage
  useEffect(() => {
    const root = document.documentElement;
    root.setAttribute('data-text-size', preferences.text_size);
    root.setAttribute('data-text-spacing', preferences.text_spacing);
    root.setAttribute('data-high-contrast', String(Boolean(preferences.high_contrast)));
    const key = getStorageKey(userId);
    if (key) {
      try {
        localStorage.setItem(key, JSON.stringify(preferences));
      } catch {
        // ignore storage quota errors
      }
    }
  }, [preferences, userId]);

  // Reload user-specific preferences whenever authenticated user changes
  useEffect(() => {
    setReopenPayload(null);
    setActiveMedia(null);
    if (!userId) {
      setPreferences(DEFAULT_PREFERENCES);
      return;
    }
    const key = getStorageKey(userId);
    let initial = DEFAULT_PREFERENCES;
    if (key) {
      try {
        const saved = localStorage.getItem(key);
        if (saved) initial = { ...DEFAULT_PREFERENCES, ...JSON.parse(saved) };
      } catch {
        // ignore
      }
    }
    setPreferences(initial);

    let active = true;
    api
      .getPreferences()
      .then((data) => {
        if (active && data?.accessibility_preferences) {
          setPreferences({ ...DEFAULT_PREFERENCES, ...data.accessibility_preferences });
        }
      })
      .catch(() => {
        // Backend may not be running during offline/unit tests
      });
    return () => {
      active = false;
    };
  }, [userId]);

  const updatePreferences = async (patch) => {
    const next = { ...preferences, ...patch };
    setPreferences(next);
    if (!userId) return;
    try {
      await api.updatePreferences(next);
    } catch {
      // LocalStorage already persisted
    }
  };

  return (
    <AccessibilityContext.Provider
      value={{
        preferences,
        updatePreferences,
        reopenPayload,
        setReopenPayload,
        activeMedia,
        setActiveMedia,
      }}
    >
      {children}
    </AccessibilityContext.Provider>
  );
}

export function useAccessibility() {
  const ctx = useContext(AccessibilityContext);
  if (!ctx) {
    throw new Error('useAccessibility must be used inside AccessibilityProvider');
  }
  return ctx;
}
