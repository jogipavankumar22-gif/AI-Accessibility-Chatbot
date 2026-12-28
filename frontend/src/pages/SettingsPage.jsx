import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { CheckCircle2, RotateCcw, HelpCircle } from 'lucide-react';
import { useAccessibility } from '../context/AccessibilityContext';
import { useAudioNavigation } from '../context/AudioNavigationContext';
import { useAuth } from '../context/AuthContext';
import { useSpeech } from '../hooks/useSpeech';
import { SpeechControls } from '../components/SpeechControls';
import { AUTO_LISTEN_UTTERANCE_MS } from '../services/actionRegistry';
import { api, extractErrorMessage } from '../services/api';

const PHONE_REGEX = /^\+?[0-9\s\-().]{7,20}$/;
const PASSWORD_CHANGE_SUCCESS_MESSAGE =
  'Your password has been changed successfully. Please sign in again using your new password.';

const CARD_CLASS =
  'vm-card bg-white rounded-2xl p-5 sm:p-6 shadow-sm border border-slate-200 min-w-0 space-y-5';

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
  const location = useLocation();
  const navigate = useNavigate();
  const { preferences, updatePreferences } = useAccessibility();
  const { bktProfile, resetLearningProfile, setHelpOpen, registerPageMetadata } = useAudioNavigation();
  const { user, logout } = useAuth();
  const speech = useSpeech();
  const [savedNotice, setSavedNotice] = useState(false);
  const saveTimerRef = useRef(null);

  const [contactName, setContactName] = useState(preferences.emergency_contact_name || '');
  const [contactPhone, setContactPhone] = useState(preferences.emergency_contact_phone || '');
  const [nameError, setNameError] = useState('');
  const [phoneError, setPhoneError] = useState('');

  // Account & Security state
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showCurrentPwd, setShowCurrentPwd] = useState(false);
  const [showNewPwd, setShowNewPwd] = useState(false);
  const [showConfirmPwd, setShowConfirmPwd] = useState(false);
  const [pwdLoading, setPwdLoading] = useState(false);
  const [pwdError, setPwdError] = useState('');
  const [pwdSuccess, setPwdSuccess] = useState('');

  const securitySectionRef = useRef(null);
  const currentPasswordRef = useRef(null);
  const redirectTimerRef = useRef(null);

  const hasPassword = user?.hasPassword !== false;

  useEffect(() => {
    setContactName(preferences.emergency_contact_name || '');
    setContactPhone(preferences.emergency_contact_phone || '');
  }, [preferences.emergency_contact_name, preferences.emergency_contact_phone]);

  useEffect(() => {
    return () => {
      if (saveTimerRef.current) clearTimeout(saveTimerRef.current);
      if (redirectTimerRef.current) clearTimeout(redirectTimerRef.current);
    };
  }, []);

  // Voice navigation to "security" scrolls to Account & Security and focuses the first field.
  // It never reads, announces, or submits password values.
  const focusSecuritySection = useCallback(() => {
    const section = securitySectionRef.current;
    if (section && typeof section.scrollIntoView === 'function') {
      section.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
    if (hasPassword && currentPasswordRef.current) {
      currentPasswordRef.current.focus();
    }
  }, [hasPassword]);

  useEffect(() => {
    if (location.state?.focusSection === 'security') {
      const timer = setTimeout(focusSecuritySection, 120);
      return () => clearTimeout(timer);
    }
    return undefined;
  }, [location.state, focusSecuritySection]);

  useEffect(() => {
    const onFocusSection = (event) => {
      if (event?.detail === 'security') {
        focusSecuritySection();
      }
    };
    window.addEventListener('visionmate:focus-section', onFocusSection);
    return () => window.removeEventListener('visionmate:focus-section', onFocusSection);
  }, [focusSecuritySection]);

  useEffect(() => {
    return registerPageMetadata('/settings', {
      pageName: 'Settings',
      purpose:
        'Customize text size, contrast, speech speed, language, audio navigation, BKT guidance, emergency contact, and account security.',
      stateSummary: `Audio navigation is ${preferences.audio_navigation_enabled ? 'on' : 'off'}. Guidance mode is ${preferences.guidance_mode || 'adaptive'}.`,
      errorText: nameError || phoneError || pwdError,
      availableActions: [
        'Change text size',
        'Toggle High Contrast',
        'Toggle Audio Navigation',
        'Reset Learning Progress',
        'Open security settings',
      ],
      suggestedCommand: 'Say Read the page or High contrast.',
    });
  }, [
    registerPageMetadata,
    preferences.audio_navigation_enabled,
    preferences.guidance_mode,
    nameError,
    phoneError,
    pwdError,
  ]);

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

  const handleChangePassword = async (e) => {
    e.preventDefault();
    setPwdError('');
    setPwdSuccess('');
    if (!currentPassword) {
      setPwdError('Please enter your current password.');
      return;
    }
    if (!newPassword || newPassword.length < 8) {
      setPwdError('New password must be at least 8 characters.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setPwdError('New password and confirmation do not match.');
      return;
    }
    if (newPassword === currentPassword) {
      setPwdError('New password must be different from your current password.');
      return;
    }
    setPwdLoading(true);
    try {
      const res = await api.changePassword({ currentPassword, newPassword, confirmPassword });
      setPwdSuccess(res?.message || PASSWORD_CHANGE_SUCCESS_MESSAGE);
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      setShowCurrentPwd(false);
      setShowNewPwd(false);
      setShowConfirmPwd(false);
      if (redirectTimerRef.current) clearTimeout(redirectTimerRef.current);
      redirectTimerRef.current = setTimeout(() => {
        logout();
        navigate('/login', { replace: true });
      }, 2500);
    } catch (err) {
      setPwdError(
        extractErrorMessage(err, 'Unable to change password. Please verify your current password.')
      );
    } finally {
      setPwdLoading(false);
    }
  };

  return (
    <div className="space-y-6 w-full min-w-0">
      {/* Header with reserved status slot so saving never shifts the form */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-2xl sm:text-3xl font-bold text-[#0F2347]">Settings</h1>
          <p className="vm-muted text-slate-600 mt-1">
            Manage accessibility, voice, account security, and emergency preferences.
          </p>
        </div>

        <div
          className="min-h-[44px] flex items-center sm:justify-end shrink-0"
          role="status"
          aria-live="polite"
        >
          {savedNotice && (
            <div className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-50 border border-emerald-300 text-emerald-900 text-sm font-semibold shadow-sm">
              <CheckCircle2 className="w-4 h-4 text-emerald-700 shrink-0" aria-hidden="true" />
              <span>Preferences saved</span>
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 items-start">
        {/* Card 1 — Accessibility */}
        <section className={CARD_CLASS} aria-labelledby="card-accessibility-heading">
          <h2 id="card-accessibility-heading" className="font-bold text-base text-[#0F2347]">
            Accessibility
          </h2>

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
                  aria-pressed={preferences.text_size === opt.id}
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
                  aria-pressed={preferences.text_spacing === sp}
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

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="flex items-center justify-between gap-3 p-4 rounded-xl bg-slate-50 border border-slate-200 min-w-0">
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

            <div className="flex items-center justify-between gap-3 p-4 rounded-xl bg-slate-50 border border-slate-200 min-w-0">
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
        </section>

        {/* Card 2 — Voice & Language */}
        <section className={CARD_CLASS} aria-labelledby="card-voice-heading">
          <h2 id="card-voice-heading" className="font-bold text-base text-[#0F2347]">
            Voice &amp; Language
          </h2>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-5 items-start">
            <div className="space-y-2 min-w-0">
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

            <div className="space-y-2 min-w-0">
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

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-5 items-start">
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

          <div>
            <SpeechControls
              text="This is a sample of your current VisionMate speech speed and volume settings."
              speech={speech}
              language={preferences.preferred_language}
              label="Test Voice Settings"
            />
          </div>
        </section>

        {/* Card 3 — Account & Security */}
        <section
          ref={securitySectionRef}
          id="account-security"
          className={`${CARD_CLASS} scroll-mt-6`}
          aria-labelledby="card-security-heading"
        >
          <div>
            <h2 id="card-security-heading" className="font-bold text-base text-[#0F2347]">
              Account &amp; Security
            </h2>
            <p className="vm-muted text-xs text-slate-600 mt-0.5">
              Manage how you sign in. Changing your password signs out active sessions on all devices.
            </p>
          </div>

          {!hasPassword ? (
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
              <p className="text-sm font-semibold text-[#0F2347]">Google-managed account</p>
              <p className="text-xs text-slate-700">
                This account uses Google Sign-In. Your password and sign-in security are managed by
                your Google Account.
              </p>
              <a
                href="https://myaccount.google.com/security"
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center min-h-[44px] text-sm font-semibold text-teal-800 underline hover:text-teal-900"
              >
                Open Google Account security settings
              </a>
            </div>
          ) : (
            <form
              onSubmit={handleChangePassword}
              className="space-y-4 w-full"
              noValidate
              aria-describedby="password-requirements"
            >
              {pwdError && (
                <div
                  role="alert"
                  aria-live="assertive"
                  className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs font-medium"
                >
                  {pwdError}
                </div>
              )}
              {pwdSuccess && (
                <div
                  role="status"
                  aria-live="polite"
                  className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-medium"
                >
                  {pwdSuccess}
                </div>
              )}

              <div className="space-y-1.5">
                <label htmlFor="current-password" className="block text-xs font-semibold text-slate-700">
                  Current Password
                </label>
                <div className="relative">
                  <input
                    ref={currentPasswordRef}
                    id="current-password"
                    name="currentPassword"
                    type={showCurrentPwd ? 'text' : 'password'}
                    autoComplete="current-password"
                    value={currentPassword}
                    onChange={(e) => setCurrentPassword(e.target.value)}
                    placeholder="Enter current password"
                    className={`${INPUT_CLASS} pr-16`}
                  />
                  <button
                    type="button"
                    onClick={() => setShowCurrentPwd((s) => !s)}
                    aria-label={showCurrentPwd ? 'Hide current password' : 'Show current password'}
                    className="absolute right-3 top-1/2 -translate-y-1/2 min-h-[36px] px-1 text-slate-600 hover:text-slate-900 text-xs font-semibold"
                  >
                    {showCurrentPwd ? 'Hide' : 'Show'}
                  </button>
                </div>
              </div>

              <div className="space-y-1.5">
                <label htmlFor="new-password" className="block text-xs font-semibold text-slate-700">
                  New Password
                </label>
                <div className="relative">
                  <input
                    id="new-password"
                    name="newPassword"
                    type={showNewPwd ? 'text' : 'password'}
                    autoComplete="new-password"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="At least 8 characters"
                    className={`${INPUT_CLASS} pr-16`}
                  />
                  <button
                    type="button"
                    onClick={() => setShowNewPwd((s) => !s)}
                    aria-label={showNewPwd ? 'Hide new password' : 'Show new password'}
                    className="absolute right-3 top-1/2 -translate-y-1/2 min-h-[36px] px-1 text-slate-600 hover:text-slate-900 text-xs font-semibold"
                  >
                    {showNewPwd ? 'Hide' : 'Show'}
                  </button>
                </div>
              </div>

              <div className="space-y-1.5">
                <label htmlFor="confirm-new-password" className="block text-xs font-semibold text-slate-700">
                  Confirm New Password
                </label>
                <div className="relative">
                  <input
                    id="confirm-new-password"
                    name="confirmPassword"
                    type={showConfirmPwd ? 'text' : 'password'}
                    autoComplete="new-password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    placeholder="Re-enter new password"
                    className={`${INPUT_CLASS} pr-16`}
                  />
                  <button
                    type="button"
                    onClick={() => setShowConfirmPwd((s) => !s)}
                    aria-label={showConfirmPwd ? 'Hide confirm password' : 'Show confirm password'}
                    className="absolute right-3 top-1/2 -translate-y-1/2 min-h-[36px] px-1 text-slate-600 hover:text-slate-900 text-xs font-semibold"
                  >
                    {showConfirmPwd ? 'Hide' : 'Show'}
                  </button>
                </div>
              </div>

              <ul id="password-requirements" className="text-xs text-slate-600 list-disc pl-5 space-y-0.5">
                <li>Password must be at least 8 characters.</li>
                <li>New password must be different from your current password.</li>
                <li>After the change, sign in again with your new password.</li>
              </ul>

              <button
                type="submit"
                disabled={pwdLoading}
                className="h-11 px-5 rounded-xl bg-[#0F2347] hover:bg-[#1a3668] disabled:opacity-60 text-white font-semibold text-sm inline-flex items-center justify-center gap-2 transition-colors shadow-sm"
              >
                {pwdLoading && (
                  <span
                    className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin"
                    aria-hidden="true"
                  />
                )}
                <span>{pwdLoading ? 'Changing Password...' : 'Change Password'}</span>
              </button>
            </form>
          )}
        </section>

        {/* Card 4 — Emergency SOS Contact */}
        <section className={CARD_CLASS} aria-labelledby="card-emergency-heading">
          <div>
            <h2 id="card-emergency-heading" className="font-bold text-base text-[#0F2347]">
              Emergency SOS Contact
            </h2>
            <p className="vm-muted text-xs text-slate-600 mt-0.5">
              Used only when you confirm an Emergency SOS alert.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 items-start">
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
        </section>

        {/* Card 5 — Voice Navigation & Adaptive BKT Assistance (existing extra settings) */}
        <section
          className={`${CARD_CLASS} lg:col-span-2`}
          aria-labelledby="card-navigation-heading"
        >
          <div>
            <h2 id="card-navigation-heading" className="font-bold text-base text-[#0F2347]">
              Audio Navigation &amp; Adaptive Assistance (BKT)
            </h2>
            <p className="vm-muted text-xs text-slate-600 mt-0.5">
              Control global voice navigation, adaptive spoken guidance, and your learning profile.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="flex items-center justify-between gap-3 p-4 rounded-xl bg-slate-50 border border-slate-200 min-w-0">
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

            <div className="flex items-center justify-between gap-3 p-4 rounded-xl bg-slate-50 border border-slate-200 min-w-0">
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

            <div className="flex items-center justify-between gap-3 p-4 rounded-xl bg-slate-50 border border-slate-200 min-w-0">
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

            <div className="flex items-center justify-between gap-3 p-4 rounded-xl bg-slate-50 border border-slate-200 min-w-0">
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

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-5 items-start">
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
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2 text-xs">
                {Object.values(bktProfile.skills).map((sk) => (
                  <div
                    key={sk.skill_id}
                    className="p-2.5 rounded-lg bg-white border border-slate-200 flex items-center justify-between gap-2 min-w-0"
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
        </section>
      </div>
    </div>
  );
}
