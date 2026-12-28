import React from 'react';
import {
  Mic,
  MicOff,
  Square,
  RotateCcw,
  HelpCircle,
  Check,
  X,
  Volume2,
} from 'lucide-react';
import { useAccessibility } from '../context/AccessibilityContext';
import { AUDIO_STATES, useAudioNavigation } from '../context/AudioNavigationContext';

const STATE_LABELS = {
  [AUDIO_STATES.IDLE]: 'Ready',
  [AUDIO_STATES.LISTENING]: 'Listening...',
  [AUDIO_STATES.TRANSCRIBING]: 'Transcribing...',
  [AUDIO_STATES.UNDERSTANDING]: 'Understanding...',
  [AUDIO_STATES.AWAITING_CONFIRMATION]: 'Awaiting Confirmation',
  [AUDIO_STATES.EXECUTING]: 'Executing...',
  [AUDIO_STATES.SPEAKING]: 'Speaking',
  [AUDIO_STATES.ERROR_RECOVERY]: 'Needs Attention',
};

export function GlobalAudioNavBar() {
  const { preferences } = useAccessibility();
  const {
    lifecycleState,
    lastAnnouncement,
    errorMessage,
    pendingConfirmation,
    helpOpen,
    setHelpOpen,
    helpCommands,
    announce,
    toggleListening,
    stopSpeaking,
    confirmPending,
    cancelPending,
  } = useAudioNavigation();

  if (!preferences.audio_navigation_enabled) {
    return null;
  }

  const isListening = lifecycleState === AUDIO_STATES.LISTENING;
  const isSpeaking = lifecycleState === AUDIO_STATES.SPEAKING;

  return (
    <div className="mb-4 space-y-2">
      <div
        role="region"
        aria-label="Global Audio Navigation"
        className="vm-card bg-white rounded-2xl px-4 py-3 border border-slate-200 shadow-sm flex flex-wrap items-center justify-between gap-3"
      >
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={toggleListening}
            aria-label={isListening ? 'Stop voice command listening' : 'Speak voice command (Alt+M)'}
            className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl font-semibold text-sm min-h-[40px] text-white transition-colors ${
              isListening
                ? 'bg-rose-600 hover:bg-rose-700 animate-pulse'
                : 'bg-[#0F2347] hover:bg-[#1a3668]'
            }`}
          >
            {isListening ? (
              <MicOff className="w-4 h-4" aria-hidden="true" />
            ) : (
              <Mic className="w-4 h-4" aria-hidden="true" />
            )}
            <span>{isListening ? 'Stop Listening' : 'Voice Nav'}</span>
          </button>

          <span className="inline-flex items-center gap-1.5 text-xs font-semibold px-2.5 py-1 rounded-full bg-teal-50 text-teal-900 border border-teal-200">
            <Volume2 className="w-3.5 h-3.5 text-teal-700" aria-hidden="true" />
            <span>{STATE_LABELS[lifecycleState] || 'Ready'}</span>
          </span>

          {preferences.continuous_listening && (
            <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-amber-100 text-amber-900">
              Continuous Listening On
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {isSpeaking && (
            <button
              type="button"
              onClick={stopSpeaking}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold min-h-[38px]"
              aria-label="Stop speaking"
            >
              <Square className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Stop</span>
            </button>
          )}

          <button
            type="button"
            disabled={!lastAnnouncement}
            onClick={() => announce(lastAnnouncement, { forceSpeak: true })}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 disabled:opacity-50 text-xs font-semibold min-h-[38px]"
            aria-label="Repeat last announcement (Alt+R)"
          >
            <RotateCcw className="w-3.5 h-3.5 text-[#0F2347]" aria-hidden="true" />
            <span>Repeat</span>
          </button>

          <button
            type="button"
            onClick={() => setHelpOpen((o) => !o)}
            aria-expanded={helpOpen}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold min-h-[38px]"
            aria-label="Voice commands help (Alt+H)"
          >
            <HelpCircle className="w-3.5 h-3.5 text-teal-700" aria-hidden="true" />
            <span>Help</span>
          </button>
        </div>
      </div>

      {pendingConfirmation && (
        <div
          role="alertdialog"
          aria-labelledby="confirm-action-title"
          className="vm-card bg-amber-50 border-2 border-amber-400 rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3"
        >
          <p id="confirm-action-title" className="text-sm font-semibold text-amber-950">
            {pendingConfirmation.prompt}
          </p>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={confirmPending}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-sm font-semibold min-h-[40px]"
            >
              <Check className="w-4 h-4" aria-hidden="true" />
              <span>Confirm</span>
            </button>
            <button
              type="button"
              onClick={cancelPending}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-200 hover:bg-slate-300 text-slate-900 text-sm font-semibold min-h-[40px]"
            >
              <X className="w-4 h-4" aria-hidden="true" />
              <span>Cancel</span>
            </button>
          </div>
        </div>
      )}

      {errorMessage && (
        <div
          role="alert"
          className="vm-card bg-rose-50 border border-rose-300 text-rose-900 rounded-xl px-4 py-2.5 text-xs font-medium"
        >
          {errorMessage}
        </div>
      )}

      {helpOpen && (
        <div
          role="dialog"
          aria-label="Available Voice Commands"
          className="vm-card bg-white border border-slate-200 rounded-2xl p-4 shadow-sm space-y-2"
        >
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-[#0F2347]">
              Voice Commands & Shortcuts (Alt+M Mic, Alt+R Repeat, Alt+H Help, Esc Stop)
            </h2>
            <button
              type="button"
              onClick={() => setHelpOpen(false)}
              className="p-1.5 rounded-lg hover:bg-slate-100"
              aria-label="Close voice help"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
          <ul className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
            {helpCommands.map((item, idx) => (
              <li key={idx} className="p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                <p className="font-semibold text-[#0F2347]">{item.command}</p>
                <p className="vm-muted text-slate-600 mt-0.5">{item.description}</p>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
