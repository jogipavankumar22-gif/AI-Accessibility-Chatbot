import React, { createContext, useContext, useEffect, useState } from 'react';
import { api } from '../services/api';

const STORAGE_KEY = 'visionmate_preferences_v1';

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
  const [preferences, setPreferences] = useState(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      return saved ? { ...DEFAULT_PREFERENCES, ...JSON.parse(saved) } : DEFAULT_PREFERENCES;
    } catch {
      return DEFAULT_PREFERENCES;
    }
  });
  const [reopenPayload, setReopenPayload] = useState(null);
  const [activeMedia, setActiveMedia] = useState(null); // { type: 'image' | 'document', imageId?, documentId?, filename }

  // Sync preferences to DOM attributes and localStorage
  useEffect(() => {
    const root = document.documentElement;
    root.setAttribute('data-text-size', preferences.text_size);
    root.setAttribute('data-text-spacing', preferences.text_spacing);
    root.setAttribute('data-high-contrast', String(Boolean(preferences.high_contrast)));
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(preferences));
    } catch {
      // ignore storage quota errors
    }
  }, [preferences]);

  // Load saved preferences from backend on mount if available
  useEffect(() => {
    let active = true;
    api
      .getPreferences()
      .then((data) => {
        if (active && data?.accessibility_preferences) {
          setPreferences((prev) => ({ ...prev, ...data.accessibility_preferences }));
        }
      })
      .catch(() => {
        // Backend may not be running during offline/unit tests
      });
    return () => {
      active = false;
    };
  }, []);

  const updatePreferences = async (patch) => {
    const next = { ...preferences, ...patch };
    setPreferences(next);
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
