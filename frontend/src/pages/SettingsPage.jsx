import React, { useEffect, useRef, useState } from 'react';
import { CheckCircle2, RotateCcw, HelpCircle } from 'lucide-react';
import { useAccessibility } from '../context/AccessibilityContext';
import { useAudioNavigation } from '../context/AudioNavigationContext';
import { useSpeech } from '../hooks/useSpeech';
import { SpeechControls } from '../components/SpeechControls';
import { AUTO_LISTEN_UTTERANCE_MS } from '../services/actionRegistry';

const PHONE_REGEX = /^\+?[0-9\s\-().]{7,20}$/;

function validateContactName(value) {
  const trimmed = value.trim();
  if (!trimmed) return '';
  if (trimmed.length < 2) return 'Contact name must be at least 2 characters.';
  if (trimmed.length > 80) return 'Contact name must be 80 characters or fewer.';
  return '';
}

function validateContactPhone(value) {
  const trimmed = value.trim();
  if (!trimmed) return '';
  if (!PHONE_REGEX.test(trimmed)) {
    return 'Enter a valid phone number (7–20 digits, optional +, spaces, or hyphens).';
  }
  return '';
}

const INPUT_CLASS =
  'vm-input w-full h-11 rounded-xl border border-slate-300 bg-white px-3.5 text-sm text-slate-900 ' +
  'focus:outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-500/30 transition-colors';

export function SettingsPage() {
  const { preferences, updatePreferences } = useAccessibility();
  const { bktProfile, resetLearningProfile, setHelpOpen, registerPageMetadata } = useAudioNavigation();
  const speech = useSpeech();
  const [savedNotice, setSavedNotice] = useState(false);
  const saveTimerRef = useRef(null);

  const [contactName, setContactName] = useState(preferences.emergency_contact_name || '');
  const [contactPhone, setContactPhone] = useState(preferences.emergency_contact_phone || '');
  const [nameError, setNameError] = useState('');
  const [phoneError, setPhoneError] = useState('');

  useEffect(() => {
    setContactName(preferences.emergency_contact_name || '');
    setContactPhone(preferences.emergency_contact_phone || '');
  }, [preferences.emergency_contact_name, preferences.emergency_contact_phone]);

  useEffect(() => {
    return () => {
      if (saveTimerRef.current) clearTimeout(saveTimerRef.current);
    };
  }, []);

  useEffect(() => {
    return registerPageMetadata('/settings', {
      pageName: 'Accessibility Settings',
      purpose: 'Customize text size, contrast, speech speed, language, audio navigation, BKT guidance, and emergency contact.',
      stateSummary: `Audio navigation is ${preferences.audio_navigation_enabled ? 'on' : 'off'}. Guidance mode is ${preferences.guidance_mode || 'adaptive'}.`,
      errorText: nameError || phoneError,
      availableActions: ['Change text size', 'Toggle High Contrast', 'Toggle Audio Navigation', 'Reset Learning Progress'],
      suggestedCommand: 'Say Read the page or High contrast.',
    });
  }, [registerPageMetadata, preferences.audio_navigation_enabled, preferences.guidance_mode, nameError, phoneError]);

  const showSavedToast = () => {
    setSavedNotice(true);
    if (saveTimerRef.current) clearTimeout(saveTimerRef.current);
    saveTimerRef.current = setTimeout(() => setSavedNotice(false), 2500);
  };

  const handleChange = async (patch) => {
    await updatePreferences(patch);
    showSavedToast();
  };

  const handleContactNameChange = async (e) => {
    const val = e.target.value;
    setContactName(val);
    const err = validateContactName(val);
    setNameError(err);
    if (!err) {
      await handleChange({ emergency_contact_name: val });
    }
  };

  const handleContactPhoneChange = async (e) => {
    const val = e.target.value;
    setContactPhone(val);
    const err = validateContactPhone(val);
    setPhoneError(err);
    if (!err) {
      await handleChange({ emergency_contact_phone: val });
    }
  };

  return (
    <div className="space-y-6 max-w-4xl">
      {/* Header with reserved status slot so saving never shifts the form */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-2xl sm:text-3xl font-bold text-[#0F2347]">Accessibility Settings</h1>
          <p className="vm-muted text-slate-600 mt-1">
            Customize text size, contrast, speech speed, language, and emergency contact details.
          </p>
        </div>

        <div className="min-h-[44px] flex items-center sm:justify-end shrink-0" role="status" aria-live="polite">
          {savedNotice && (
            <div className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-50 border border-emerald-300 text-emerald-900 text-sm font-semibold shadow-sm">
              <CheckCircle2 className="w-4 h-4 text-emerald-700 shrink-0" aria-hidden="true" />
              <span>Preferences saved</span>
            </div>
          )}
        </div>
      </div>

      <form
        autoComplete="off"
        onSubmit={(e) => e.preventDefault()}
        className="vm-card bg-white rounded-2xl p-5 sm:p-6 shadow-sm border border-slate-200 space-y-7"
      >
        {/* Display & Reading Preferences */}
        <div className="space-y-5">
          <div className="space-y-2">
            <span id="text-size-label" className="block font-bold text-sm text-[#0F2347]">
              Text Size
            </span>
            <div
              className="grid grid-cols-2 sm:flex sm:flex-wrap gap-2.5"
              role="group"
              aria-labelledby="text-size-label"
            >
              {[
                { id: 'small', label: 'Small' },
                { id: 'medium', label: 'Medium' },
                { id: 'large', label: 'Large' },
                { id: 'xlarge', label: 'Extra Large' },
              ].map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => handleChange({ text_size: opt.id })}
                  className={`h-11 px-4 rounded-xl font-semibold text-sm border transition-colors ${
                    preferences.text_size === opt.id
                      ? 'bg-teal-600 text-white border-teal-600'
                      : 'border-slate-300 bg-white hover:bg-slate-100 text-slate-900'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-2">
            <span id="text-spacing-label" className="block font-bold text-sm text-[#0F2347]">
              Text Spacing
            </span>
            <div
              className="grid grid-cols-2 sm:flex gap-2.5"
              role="group"
              aria-labelledby="text-spacing-label"
            >
              {['normal', 'wide'].map((sp) => (
                <button
                  key={sp}
                  type="button"
                  onClick={() => handleChange({ text_spacing: sp })}
                  className={`h-11 px-4 rounded-xl font-semibold text-sm capitalize border transition-colors ${
                    preferences.text_spacing === sp
                      ? 'bg-[#0F2347] text-white border-[#0F2347]'
                      : 'border-slate-300 bg-white hover:bg-slate-100 text-slate-900'
                  }`}
                >
                  {sp}
                </button>
              ))}
            </div>
          </div>

          {/* High Contrast & Simplified Mode */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="flex items-center justify-between gap-3 p-4 rounded-xl bg-slate-50 border border-slate-200">
              <div className="min-w-0">
                <p className="font-bold text-sm text-[#0F2347]">High Contrast Mode</p>
                <p className="vm-muted text-xs text-slate-600">Stronger borders and dark theme</p>
              </div>
              <button
                type="button"
                role="switch"
                aria-label="Toggle High Contrast Mode"
                aria-checked={preferences.high_contrast}
                onClick={() => handleChange({ high_contrast: !preferences.high_contrast })}
                className={`h-11 px-4 rounded-xl font-bold text-sm shrink-0 transition-colors ${
                  preferences.high_contrast
                    ? 'bg-amber-400 text-black'
                    : 'bg-slate-200 hover:bg-slate-300 text-slate-800'
                }`}
              >
                {preferences.high_contrast ? 'ON' : 'OFF'}
              </button>
            </div>

            <div className="flex items-center justify-between gap-3 p-4 rounded-xl bg-slate-50 border border-slate-200">
              <div className="min-w-0">
                <p className="font-bold text-sm text-[#0F2347]">Simplified Reading</p>
                <p className="vm-muted text-xs text-slate-600">Short, plain-language AI replies</p>
              </div>
              <button
                type="button"
                role="switch"
                aria-label="Toggle Simplified Reading Mode"
                aria-checked={preferences.simplified_reading_mode}
                onClick={() =>
                  handleChange({ simplified_reading_mode: !preferences.simplified_reading_mode })
                }
                className={`h-11 px-4 rounded-xl font-bold text-sm shrink-0 transition-colors ${
                  preferences.simplified_reading_mode
                    ? 'bg-teal-600 text-white'
                    : 'bg-slate-200 hover:bg-slate-300 text-slate-800'
                }`}
              >
                {preferences.simplified_reading_mode ? 'ON' : 'OFF'}
              </button>
            </div>
          </div>
        </div>

        {/* Speech & Language Settings */}
        <div className="pt-6 border-t border-slate-200 space-y-5">
          <h2 className="font-bold text-base text-[#0F2347]">Voice & Language</h2>

          {/* Speech Speed & Volume */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 items-start">
            <div className="space-y-2">
              <label htmlFor="speech-speed" className="block font-bold text-sm text-[#0F2347]">
                Speech Speed: {preferences.speech_speed.toFixed(1)}x
              </label>
              <div className="h-11 flex items-center">
                <input
                  id="speech-speed"
                  type="range"
                  min="0.6"
                  max="1.6"
                  step="0.1"
                  value={preferences.speech_speed}
                  onChange={(e) => handleChange({ speech_speed: parseFloat(e.target.value) })}
                  className="w-full accent-teal-600 cursor-pointer"
                />
              </div>
            </div>

            <div className="space-y-2">
              <label htmlFor="speech-volume" className="block font-bold text-sm text-[#0F2347]">
                Speech Volume: {Math.round((preferences.speech_volume ?? 1) * 100)}%
              </label>
              <div className="h-11 flex items-center">
                <input
                  id="speech-volume"
                  type="range"
                  min="0.1"
                  max="1.0"
                  step="0.1"
                  value={preferences.speech_volume ?? 1.0}
                  onChange={(e) => handleChange({ speech_volume: parseFloat(e.target.value) })}
                  className="w-full accent-teal-600 cursor-pointer"
                />
              </div>
            </div>
          </div>

          {/* Preferred Language & Voice */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 items-start">
            <div className="space-y-2 min-w-0">
              <label htmlFor="pref-language" className="block font-bold text-sm text-[#0F2347]">
                Preferred Language
              </label>
              <select
                id="pref-language"
                name="preferredLanguage"
                value={preferences.preferred_language}
                onChange={(e) => handleChange({ preferred_language: e.target.value })}
                className={INPUT_CLASS}
              >
                <option value="en">English</option>
                <option value="te">Telugu</option>
                <option value="hi">Hindi</option>
                <option value="ta">Tamil</option>
                <option value="kn">Kannada</option>
                <option value="ml">Malayalam</option>
              </select>
            </div>

            <div className="space-y-2 min-w-0">
              <label htmlFor="pref-voice" className="block font-bold text-sm text-[#0F2347]">
                Browser Fallback Voice
              </label>
              <select
                id="pref-voice"
                name="preferredVoice"
                value={preferences.preferred_voice}
                onChange={(e) => handleChange({ preferred_voice: e.target.value })}
                className={`${INPUT_CLASS} truncate`}
              >
                <option value="">System Default</option>
                {speech.voices.map((v) => (
                  <option key={v.name} value={v.name}>
                    {v.name} ({v.lang})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="pt-1">
            <SpeechControls
              text="This is a sample of your current VisionMate speech speed and volume settings."
              speech={speech}
              language={preferences.preferred_language}
              label="Test Voice Settings"
            />
          </div>
        </div>

        {/* Emergency Contact (Visually separated from speech settings) */}
        <div className="pt-6 border-t border-slate-200 space-y-4">
          <div>
            <h2 className="font-bold text-base text-[#0F2347]">Emergency SOS Contact</h2>
            <p className="vm-muted text-xs text-slate-600 mt-0.5">
              Used only when you confirm an Emergency SOS alert.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 items-start">
            <div className="space-y-1.5 min-w-0">
              <label htmlFor="sos-name" className="block text-sm font-semibold text-[#0F2347]">
                Contact Name
              </label>
              <input
                id="sos-name"
                name="emergencyContactName"
                type="text"
                autoComplete="off"
                aria-autocomplete="none"
                aria-invalid={Boolean(nameError)}
                aria-describedby={nameError ? 'sos-name-error' : undefined}
                value={contactName}
                onChange={handleContactNameChange}
                placeholder="e.g., Family Member"
                className={`${INPUT_CLASS} ${nameError ? 'border-rose-500 focus:border-rose-600 focus:ring-rose-500/30' : ''}`}
              />
              {nameError && (
                <p id="sos-name-error" role="alert" className="text-xs font-medium text-rose-700">
                  {nameError}
                </p>
              )}
            </div>

            <div className="space-y-1.5 min-w-0">
              <label htmlFor="sos-phone" className="block text-sm font-semibold text-[#0F2347]">
                Contact Phone
              </label>
              <input
                id="sos-phone"
                name="emergencyContactPhone"
                type="tel"
                inputMode="tel"
                autoComplete="off"
                aria-autocomplete="none"
                aria-invalid={Boolean(phoneError)}
                aria-describedby={phoneError ? 'sos-phone-error' : undefined}
                value={contactPhone}
                onChange={handleContactPhoneChange}
                placeholder="e.g., +91 98765 43210"
                className={`${INPUT_CLASS} ${phoneError ? 'border-rose-500 focus:border-rose-600 focus:ring-rose-500/30' : ''}`}
              />
              {phoneError && (
                <p id="sos-phone-error" role="alert" className="text-xs font-medium text-rose-700">
                  {phoneError}
                </p>
              )}
            </div>
          </div>
        </div>

        {/* Audio Navigation & Adaptive BKT Assistance */}
        <div className="pt-6 border-t border-slate-200 space-y-5">
          <div>
            <h2 className="font-bold text-base text-[#0F2347]">
              Audio Navigation & Adaptive Assistance (BKT)
            </h2>
            <p className="vm-muted text-xs text-slate-600 mt-0.5">
              Control global voice navigation, adaptive spoken guidance, and your learning profile.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="flex items-center justify-between gap-3 p-4 rounded-xl bg-slate-50 border border-slate-200">
              <div className="min-w-0">
                <p className="font-bold text-sm text-[#0F2347]">Audio Navigation</p>
                <p className="vm-muted text-xs text-slate-600">Global voice command bar (Alt+M)</p>
              </div>
              <button
                type="button"
                role="switch"
                aria-label="Toggle Audio Navigation"
                aria-checked={preferences.audio_navigation_enabled}
                onClick={() =>
                  handleChange({ audio_navigation_enabled: !preferences.audio_navigation_enabled })
                }
                className={`h-11 px-4 rounded-xl font-bold text-sm shrink-0 transition-colors ${
                  preferences.audio_navigation_enabled
                    ? 'bg-teal-600 text-white'
                    : 'bg-slate-200 text-slate-800'
                }`}
              >
                {preferences.audio_navigation_enabled ? 'ON' : 'OFF'}
              </button>
            </div>

            <div className="flex items-center justify-between gap-3 p-4 rounded-xl bg-slate-50 border border-slate-200">
              <div className="min-w-0">
                <p className="font-bold text-sm text-[#0F2347]">Adaptive BKT Guidance</p>
                <p className="vm-muted text-xs text-slate-600">Tailor spoken help to skill mastery</p>
              </div>
              <button
                type="button"
                role="switch"
                aria-label="Toggle Adaptive BKT Guidance"
                aria-checked={preferences.adaptive_bkt_enabled}
                onClick={() =>
                  handleChange({ adaptive_bkt_enabled: !preferences.adaptive_bkt_enabled })
                }
                className={`h-11 px-4 rounded-xl font-bold text-sm shrink-0 transition-colors ${
                  preferences.adaptive_bkt_enabled
                    ? 'bg-teal-600 text-white'
                    : 'bg-slate-200 text-slate-800'
                }`}
              >
                {preferences.adaptive_bkt_enabled ? 'ON' : 'OFF'}
              </button>
            </div>

            <div className="flex items-center justify-between gap-3 p-4 rounded-xl bg-slate-50 border border-slate-200">
              <div className="min-w-0">
                <p className="font-bold text-sm text-[#0F2347]">Automatic Announcements</p>
                <p className="vm-muted text-xs text-slate-600">Announce page changes and actions</p>
              </div>
              <button
                type="button"
                role="switch"
                aria-label="Toggle Automatic Announcements"
                aria-checked={preferences.auto_announcements}
                onClick={() =>
                  handleChange({ auto_announcements: !preferences.auto_announcements })
                }
                className={`h-11 px-4 rounded-xl font-bold text-sm shrink-0 transition-colors ${
                  preferences.auto_announcements
                    ? 'bg-teal-600 text-white'
                    : 'bg-slate-200 text-slate-800'
                }`}
              >
                {preferences.auto_announcements ? 'ON' : 'OFF'}
              </button>
            </div>

            <div className="flex items-center justify-between gap-3 p-4 rounded-xl bg-slate-50 border border-slate-200">
              <div className="min-w-0">
                <p className="font-bold text-sm text-[#0F2347]">Continuous Listening (Opt-In)</p>
                <p className="vm-muted text-xs text-slate-600">
                  Auto-stop after {AUTO_LISTEN_UTTERANCE_MS / 1000}s per utterance
                </p>
              </div>
              <button
                type="button"
                role="switch"
                aria-label="Toggle Continuous Listening"
                aria-checked={preferences.continuous_listening}
                onClick={() =>
                  handleChange({ continuous_listening: !preferences.continuous_listening })
                }
                className={`h-11 px-4 rounded-xl font-bold text-sm shrink-0 transition-colors ${
                  preferences.continuous_listening
                    ? 'bg-amber-500 text-black'
                    : 'bg-slate-200 text-slate-800'
                }`}
              >
                {preferences.continuous_listening ? 'ON' : 'OFF'}
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 items-start">
            <div className="space-y-2 min-w-0">
              <label htmlFor="guidance-mode" className="block font-bold text-sm text-[#0F2347]">
                Guidance Mode
              </label>
              <select
                id="guidance-mode"
                name="guidanceMode"
                value={preferences.guidance_mode || 'adaptive'}
                onChange={(e) => handleChange({ guidance_mode: e.target.value })}
                className={INPUT_CLASS}
              >
                <option value="adaptive">Adaptive (BKT Automatic)</option>
                <option value="detailed">Detailed (Always Beginner Help)</option>
                <option value="concise">Concise (Minimal Narration)</option>
              </select>
            </div>

            <div className="space-y-2 min-w-0">
              <label htmlFor="voice-cmd-lang" className="block font-bold text-sm text-[#0F2347]">
                Voice Command Language
              </label>
              <select
                id="voice-cmd-lang"
                name="voiceCommandLanguage"
                value={preferences.voice_command_language || 'en'}
                onChange={(e) => handleChange({ voice_command_language: e.target.value })}
                className={INPUT_CLASS}
              >
                <option value="en">English</option>
                <option value="te">Telugu</option>
                <option value="hi">Hindi</option>
                <option value="ta">Tamil</option>
                <option value="kn">Kannada</option>
                <option value="ml">Malayalam</option>
              </select>
            </div>
          </div>

          {bktProfile?.skills && (
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
              <p className="text-xs font-bold text-[#0F2347] uppercase tracking-wide">
                Tracked Skill Mastery (BKT)
              </p>
              <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2 text-xs">
                {Object.values(bktProfile.skills).map((sk) => (
                  <div
                    key={sk.skill_id}
                    className="p-2.5 rounded-lg bg-white border border-slate-200 flex items-center justify-between gap-2"
                  >
                    <span className="font-medium truncate">{sk.label}</span>
                    <span className="px-2 py-0.5 rounded-full bg-teal-50 text-teal-900 font-semibold shrink-0">
                      {Math.round(sk.mastery * 100)}% ({sk.assistance_level})
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              onClick={() => setHelpOpen(true)}
              className="inline-flex items-center gap-2 h-11 px-4 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-sm font-semibold text-[#0F2347]"
            >
              <HelpCircle className="w-4 h-4 text-teal-700" aria-hidden="true" />
              <span>Command Help</span>
            </button>

            <button
              type="button"
              onClick={async () => {
                await resetLearningProfile();
                showSavedToast();
              }}
              className="inline-flex items-center gap-2 h-11 px-4 rounded-xl bg-rose-100 hover:bg-rose-200 text-rose-900 text-sm font-semibold"
            >
              <RotateCcw className="w-4 h-4" aria-hidden="true" />
              <span>Reset Learning Progress</span>
            </button>
          </div>
        </div>
      </form>
    </div>
  );
}
