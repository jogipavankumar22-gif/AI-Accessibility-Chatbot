import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAccessibility } from './AccessibilityContext';
import { useAuth } from './AuthContext';
import { useSpeech } from '../hooks/useSpeech';
import { api, extractErrorMessage } from '../services/api';
import { ACTION_SPEC, AUTO_LISTEN_UTTERANCE_MS, HELP_COMMAND_LIST, ROUTE_TITLES } from '../services/actionRegistry';

const AudioNavigationContext = createContext(null);

export const AUDIO_STATES = {
  IDLE: 'idle',
  LISTENING: 'listening',
  TRANSCRIBING: 'transcribing',
  UNDERSTANDING: 'understanding',
  AWAITING_CONFIRMATION: 'awaiting_confirmation',
  EXECUTING: 'executing',
  SPEAKING: 'speaking',
  ERROR_RECOVERY: 'error_recovery',
};

function buildDeterministicOverview(route, meta, guidanceLevel) {
  const pageName = meta?.pageName || ROUTE_TITLES[route] || 'VisionMate';
  const purpose = (meta?.purpose || '').trim();
  const actions = Array.isArray(meta?.availableActions) ? meta.availableActions.slice(0, 4) : [];
  const suggested = (meta?.suggestedCommand || '').trim();

  if (guidanceLevel === 'advanced') {
    return `${pageName}. ${purpose}`.trim();
  }

  if (guidanceLevel === 'beginner') {
    const parts = [pageName];
    if (purpose) parts.push(purpose);
    if (actions.length > 0) parts.push(`Available actions include ${actions.join(', ')}.`);
    if (suggested) parts.push(suggested);
    return parts.join(' ');
  }

  // intermediate
  const parts = [pageName];
  if (purpose) parts.push(purpose);
  if (actions.length > 0) parts.push(`You can ${actions.join(', ')}.`);
  return parts.join(' ');
}

export function AudioNavigationProvider({ children }) {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, registerCleanupHandler } = useAuth();
  const userId = user?.userId || '';
  const { preferences, updatePreferences, activeMedia } = useAccessibility();
  const speech = useSpeech();

  const [lifecycleState, setLifecycleState] = useState(AUDIO_STATES.IDLE);
  const [lastAnnouncement, setLastAnnouncement] = useState('');
  const [liveRegionText, setLiveRegionText] = useState('');
  const [lastTranscript, setLastTranscript] = useState('');
  const [errorMessage, setErrorMessage] = useState('');
  const [pendingConfirmation, setPendingConfirmation] = useState(null);
  const [bktProfile, setBktProfile] = useState(null);
  const [helpOpen, setHelpOpen] = useState(false);

  const pageHandlersRef = useRef({});
  const pageMetadataRef = useRef({});
  const mediaRecorderRef = useRef(null);
  const chunksRef = useRef([]);
  const isSpeakingRef = useRef(false);
  const continuousTimerRef = useRef(null);
  const autoResumeTimerRef = useRef(null);
  const cancelledRecordingRef = useRef(false);
  const manualStopRef = useRef(false);

  // Voice-only navigation tracking (prevents double speaking & StrictMode duplicates)
  const navSeqRef = useRef(0);
  const pendingVoiceNavRef = useRef(null); // { id: number, targetRoute: string }
  const handledNavIdRef = useRef(0);

  useEffect(() => {
    isSpeakingRef.current = speech.status === 'playing' || speech.status === 'loading';
    if (speech.status === 'playing') {
      setLifecycleState((prev) =>
        prev === AUDIO_STATES.AWAITING_CONFIRMATION ? prev : AUDIO_STATES.SPEAKING
      );
    } else if (speech.status === 'idle') {
      setLifecycleState((prev) =>
        prev === AUDIO_STATES.SPEAKING ? AUDIO_STATES.IDLE : prev
      );
    }
  }, [speech.status]);

  const refreshBktProfile = useCallback(async () => {
    if (!userId) {
      setBktProfile(null);
      return null;
    }
    try {
      const profile = await api.getBktProfile();
      setBktProfile(profile);
      return profile;
    } catch {
      return null;
    }
  }, [userId]);

  useEffect(() => {
    refreshBktProfile();
  }, [refreshBktProfile]);

  useEffect(() => {
    return registerCleanupHandler(() => {
      if (continuousTimerRef.current) {
        clearTimeout(continuousTimerRef.current);
        continuousTimerRef.current = null;
      }
      if (autoResumeTimerRef.current) {
        clearTimeout(autoResumeTimerRef.current);
        autoResumeTimerRef.current = null;
      }
      cancelledRecordingRef.current = true;
      const recorder = mediaRecorderRef.current;
      if (recorder && recorder.state !== 'inactive') {
        try {
          recorder.stop();
        } catch {
          // ignore
        }
      }
      speech.stop();
      setBktProfile(null);
      setLastAnnouncement('');
      setLiveRegionText('');
      setLastTranscript('');
      setErrorMessage('');
      setPendingConfirmation(null);
      setLifecycleState(AUDIO_STATES.IDLE);
    });
  }, [registerCleanupHandler, speech]);

  const recordObservation = useCallback(
    async (skillId, correct, eventType = 'task_execution') => {
      if (!preferences.adaptive_bkt_enabled || !skillId) return;
      try {
        const updated = await api.observeBktSkill({ skillId, correct, eventType });
        setBktProfile(updated);
      } catch {
        // Never block UX if BKT logging fails
      }
    },
    [preferences.adaptive_bkt_enabled]
  );

  const resetLearningProfile = useCallback(async () => {
    try {
      const fresh = await api.resetBktProfile();
      setBktProfile(fresh);
      return fresh;
    } catch {
      return null;
    }
  }, []);

  const getGuidanceLevel = useCallback(
    (skillId) => {
      if (preferences.guidance_mode === 'detailed') return 'beginner';
      if (preferences.guidance_mode === 'concise') return 'advanced';
      if (!preferences.adaptive_bkt_enabled) return 'intermediate';
      const skill = bktProfile?.skills?.[skillId];
      return skill?.assistance_level || 'beginner';
    },
    [bktProfile, preferences.adaptive_bkt_enabled, preferences.guidance_mode]
  );

  const announce = useCallback(
    async (text, { forceSpeak = false, langOverride } = {}) => {
      if (!text || !text.trim()) return;
      setLastAnnouncement(text);
      const shouldSpeak =
        forceSpeak || (preferences.audio_navigation_enabled && preferences.auto_announcements);
      if (shouldSpeak) {
        // Clear aria-live text when TTS speaks so screen reader + TTS do not overlap
        setLiveRegionText('');
        await speech.speak(text, langOverride || preferences.preferred_language);
      } else {
        setLiveRegionText(text);
      }
    },
    [preferences.audio_navigation_enabled, preferences.auto_announcements, preferences.preferred_language, speech]
  );

  const registerPageHandlers = useCallback((route, handlers) => {
    pageHandlersRef.current[route] = handlers;
    return () => {
      delete pageHandlersRef.current[route];
    };
  }, []);

  const registerPageMetadata = useCallback((route, metadata) => {
    pageMetadataRef.current[route] = metadata;
    return () => {
      delete pageMetadataRef.current[route];
    };
  }, []);

  // Speak a single deterministic overview ONLY when arriving via a voice navigation command
  useEffect(() => {
    speech.stop();

    const pending = pendingVoiceNavRef.current;
    if (!pending) {
      // Manual / browser / keyboard navigation: update screen-reader region silently, no TTS
      const title = ROUTE_TITLES[location.pathname] || 'VisionMate';
      setLiveRegionText(`${title}`);
      return undefined;
    }

    const matchesRoute =
      pending.targetRoute === '__back__' || pending.targetRoute === location.pathname;
    if (!matchesRoute || handledNavIdRef.current === pending.id) {
      return undefined;
    }

    const navId = pending.id;
    const timer = setTimeout(() => {
      if (handledNavIdRef.current === navId) return;
      handledNavIdRef.current = navId;
      pendingVoiceNavRef.current = null;

      if (!preferences.audio_navigation_enabled || !preferences.auto_announcements) {
        return;
      }

      const meta = pageMetadataRef.current[location.pathname] || {};
      const level = getGuidanceLevel('basic_navigation');
      const overview = buildDeterministicOverview(location.pathname, meta, level);
      announce(overview, { forceSpeak: true });
    }, 80);

    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.pathname]);

  const stopSpeaking = useCallback(() => {
    speech.stop();
    setLifecycleState(AUDIO_STATES.IDLE);
  }, [speech]);

  const cancelListeningOrConfirmation = useCallback(() => {
    manualStopRef.current = true;
    cancelledRecordingRef.current = true;
    if (continuousTimerRef.current) {
      clearTimeout(continuousTimerRef.current);
      continuousTimerRef.current = null;
    }
    if (autoResumeTimerRef.current) {
      clearTimeout(autoResumeTimerRef.current);
      autoResumeTimerRef.current = null;
    }
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      mediaRecorderRef.current.stop();
    }
    setPendingConfirmation(null);
    stopSpeaking();
    setErrorMessage('');
    setLifecycleState(AUDIO_STATES.IDLE);
  }, [stopSpeaking]);

  const executeValidatedIntent = useCallback(
    async (intent) => {
      const action = intent?.action;
      const spec = ACTION_SPEC[action];
      if (!spec) {
        await announce('That command is not supported. Say Help to hear available commands.', {
          forceSpeak: true,
        });
        setLifecycleState(AUDIO_STATES.IDLE);
        return;
      }

      const params = intent.parameters || {};
      const handlers = pageHandlersRef.current[location.pathname] || {};
      const meta = pageMetadataRef.current[location.pathname] || {};
      const level = getGuidanceLevel(spec.skillId);

      if (spec.requiresConfirmation && !intent._confirmed) {
        const promptText =
          action === 'trigger_sos'
            ? 'Are you sure you want to prepare an Emergency SOS alert? Say Yes to confirm or No to cancel.'
            : 'Are you sure you want to delete this history item? Say Yes to confirm or No to cancel.';
        setPendingConfirmation({ intent, prompt: promptText });
        setLifecycleState(AUDIO_STATES.AWAITING_CONFIRMATION);
        await announce(promptText, { forceSpeak: true });
        return;
      }

      setLifecycleState(AUDIO_STATES.EXECUTING);
      try {
        switch (action) {
          case 'navigate': {
            const targetRoute = params.route || '/dashboard';
            if (targetRoute !== '__back__' && targetRoute === location.pathname) {
              const label = params.label || ROUTE_TITLES[targetRoute] || 'this page';
              if (params.section) {
                window.dispatchEvent(
                  new CustomEvent('visionmate:focus-section', { detail: params.section })
                );
              }
              await announce(`You are already on ${label}.`, { forceSpeak: true });
              break;
            }
            speech.stop();
            const navId = ++navSeqRef.current;
            pendingVoiceNavRef.current = { id: navId, targetRoute };
            if (targetRoute === '__back__') {
              navigate(-1);
            } else {
              navigate(
                targetRoute,
                params.section ? { state: { focusSection: params.section } } : undefined
              );
            }
            await recordObservation('basic_navigation', true);
            break;
          }
          case 'scroll': {
            const dir = params.direction || 'down';
            const mainEl = document.getElementById('main-content');
            const target = mainEl && mainEl.scrollHeight > mainEl.clientHeight ? mainEl : window;
            if (dir === 'top') {
              target.scrollTo({ top: 0, behavior: 'smooth' });
            } else if (dir === 'bottom') {
              const maxH = mainEl ? mainEl.scrollHeight : document.body.scrollHeight;
              target.scrollTo({ top: maxH, behavior: 'smooth' });
            } else {
              const delta = dir === 'up' ? -420 : 420;
              target.scrollBy({ top: delta, behavior: 'smooth' });
            }
            await recordObservation('basic_navigation', true);
            await announce(`Scrolled ${dir}.`, { forceSpeak: level !== 'advanced' });
            break;
          }
          case 'open_camera':
          case 'capture_photo':
          case 'close_camera':
          case 'analyze_image':
          case 'switch_view':
          case 'copy_text':
          case 'summarize_document':
          case 'translate_text':
          case 'trigger_sos':
          case 'delete_history': {
            if (handlers[action]) {
              const resultText = await handlers[action](params);
              await recordObservation(spec.skillId, true);
              if (resultText) {
                await announce(resultText, { forceSpeak: true });
              }
            } else if (spec.route && location.pathname !== spec.route) {
              const routeName = ROUTE_TITLES[spec.route] || spec.route;
              const navId = ++navSeqRef.current;
              pendingVoiceNavRef.current = { id: navId, targetRoute: spec.route };
              navigate(spec.route);
              await announce(
                `Opening ${routeName}. Repeat that command once ready.`,
                { forceSpeak: true }
              );
            } else {
              await announce('That action is not available on this page right now.', {
                forceSpeak: true,
              });
            }
            break;
          }
          case 'read_aloud': {
            if (handlers.read_aloud) {
              await handlers.read_aloud(params);
            } else if (meta.resultsText) {
              await announce(meta.resultsText, { forceSpeak: true });
            } else if (lastAnnouncement) {
              await announce(lastAnnouncement, { forceSpeak: true });
            } else {
              await announce('Nothing to read aloud on this page yet.', { forceSpeak: true });
            }
            await recordObservation('speech_controls', true);
            break;
          }
          case 'read_results': {
            if (meta.resultsText) {
              await announce(meta.resultsText, { forceSpeak: true });
            } else {
              await announce('There are no generated results on this page yet.', { forceSpeak: true });
            }
            await recordObservation('speech_controls', true);
            break;
          }
          case 'read_error': {
            if (meta.errorText) {
              await announce(`Error: ${meta.errorText}`, { forceSpeak: true });
            } else if (errorMessage) {
              await announce(`Error: ${errorMessage}`, { forceSpeak: true });
            } else {
              await announce('There are no error messages on this page.', { forceSpeak: true });
            }
            break;
          }
          case 'pause_speech':
            speech.pause();
            await recordObservation('speech_controls', true);
            break;
          case 'resume_speech':
            speech.resume();
            await recordObservation('speech_controls', true);
            break;
          case 'stop_speech':
            stopSpeaking();
            await recordObservation('speech_controls', true);
            break;
          case 'set_speech_speed': {
            const nextSpeed = Math.min(
              1.6,
              Math.max(0.6, Number(preferences.speech_speed || 1.0) + Number(params.delta || 0))
            );
            await updatePreferences({ speech_speed: Number(nextSpeed.toFixed(1)) });
            await recordObservation('speech_controls', true);
            await announce(`Speech speed set to ${nextSpeed.toFixed(1)}x.`, { forceSpeak: true });
            break;
          }
          case 'update_accessibility': {
            if (params.setting === 'high_contrast') {
              const nextVal = !preferences.high_contrast;
              await updatePreferences({ high_contrast: nextVal });
              await recordObservation('accessibility_settings', true);
              await announce(`High contrast mode ${nextVal ? 'enabled' : 'disabled'}.`, {
                forceSpeak: true,
              });
            }
            break;
          }
          case 'repeat_announcement':
            if (lastAnnouncement) {
              await announce(lastAnnouncement, { forceSpeak: true });
            } else {
              await announce('There is no previous announcement to repeat.', { forceSpeak: true });
            }
            break;
          case 'help_commands': {
            setHelpOpen(true);
            const summary =
              'Available commands: Open Dashboard, AI Vision, Document Reader, History, Tools, or Settings. ' +
              'Scroll down or up. Read aloud, read results, pause, resume, stop speaking. Or ask any question.';
            await announce(summary, { forceSpeak: true });
            break;
          }
          case 'cancel_action':
            cancelListeningOrConfirmation();
            await announce('Cancelled.', { forceSpeak: true });
            break;
          case 'ask_question': {
            const question = params.question || lastTranscript;
            if (!question) break;
            const res = await api.chat({
              message: question,
              imageId: activeMedia?.imageId || null,
              documentId: activeMedia?.documentId || null,
              language: preferences.preferred_language,
              simpleMode: preferences.simplified_reading_mode,
            });
            await recordObservation('voice_questions', true);
            await announce(res.reply, { forceSpeak: true });
            break;
          }
          default:
            break;
        }
      } catch (err) {
        const msg = extractErrorMessage(err, 'Could not complete that action.');
        setErrorMessage(msg);
        setLifecycleState(AUDIO_STATES.ERROR_RECOVERY);
        await announce(msg, { forceSpeak: true });
      } finally {
        setLifecycleState((prev) =>
          prev === AUDIO_STATES.AWAITING_CONFIRMATION || prev === AUDIO_STATES.ERROR_RECOVERY
            ? prev
            : AUDIO_STATES.IDLE
        );
      }
    },
    [
      activeMedia,
      announce,
      cancelListeningOrConfirmation,
      errorMessage,
      getGuidanceLevel,
      lastAnnouncement,
      lastTranscript,
      location.pathname,
      navigate,
      preferences.high_contrast,
      preferences.preferred_language,
      preferences.simplified_reading_mode,
      preferences.speech_speed,
      recordObservation,
      speech,
      stopSpeaking,
      updatePreferences,
    ]
  );

  const confirmPending = useCallback(async () => {
    if (!pendingConfirmation) return;
    const confirmedIntent = { ...pendingConfirmation.intent, _confirmed: true };
    setPendingConfirmation(null);
    await executeValidatedIntent(confirmedIntent);
  }, [executeValidatedIntent, pendingConfirmation]);

  const cancelPending = useCallback(async () => {
    setPendingConfirmation(null);
    setLifecycleState(AUDIO_STATES.IDLE);
    await announce('Action cancelled.', { forceSpeak: true });
  }, [announce]);

  const processTranscript = useCallback(
    async (transcript) => {
      const clean = (transcript || '').trim();
      if (!clean) {
        setLifecycleState(AUDIO_STATES.IDLE);
        await announce('No speech was detected. Please try again.', { forceSpeak: true });
        return;
      }
      setLastTranscript(clean);
      setLifecycleState(AUDIO_STATES.UNDERSTANDING);

      try {
        const intent = await api.recognizeIntent({
          transcript: clean,
          currentRoute: location.pathname,
          language: preferences.voice_command_language || preferences.preferred_language,
        });

        if (pendingConfirmation) {
          if (intent.action === 'confirm_action') {
            await confirmPending();
            return;
          }
          if (intent.action === 'cancel_action') {
            await cancelPending();
            return;
          }
          await announce('Please say Yes to confirm or No to cancel.', { forceSpeak: true });
          return;
        }

        if (intent.ambiguous && intent.clarification_prompt) {
          await announce(intent.clarification_prompt, { forceSpeak: true });
          setLifecycleState(AUDIO_STATES.IDLE);
          return;
        }

        await executeValidatedIntent(intent);
      } catch (err) {
        const msg = extractErrorMessage(err, 'Could not understand that command.');
        setErrorMessage(msg);
        setLifecycleState(AUDIO_STATES.ERROR_RECOVERY);
        await announce(msg, { forceSpeak: true });
      }
    },
    [
      announce,
      cancelPending,
      confirmPending,
      executeValidatedIntent,
      location.pathname,
      pendingConfirmation,
      preferences.preferred_language,
      preferences.voice_command_language,
    ]
  );

  const stopListening = useCallback((isManual = true) => {
    if (isManual) {
      manualStopRef.current = true;
    }
    if (continuousTimerRef.current) {
      clearTimeout(continuousTimerRef.current);
      continuousTimerRef.current = null;
    }
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      mediaRecorderRef.current.stop();
    }
  }, []);

  const startListening = useCallback(async () => {
    if (!preferences.audio_navigation_enabled) return;
    if (mediaRecorderRef.current && mediaRecorderRef.current.state === 'recording') return;
    if (isSpeakingRef.current) {
      speech.stop();
    }
    manualStopRef.current = false;
    cancelledRecordingRef.current = false;
    if (continuousTimerRef.current) {
      clearTimeout(continuousTimerRef.current);
      continuousTimerRef.current = null;
    }
    if (autoResumeTimerRef.current) {
      clearTimeout(autoResumeTimerRef.current);
      autoResumeTimerRef.current = null;
    }
    setErrorMessage('');

    if (!navigator.mediaDevices?.getUserMedia) {
      const msg = 'Microphone recording is not supported in this browser.';
      setErrorMessage(msg);
      setLifecycleState(AUDIO_STATES.ERROR_RECOVERY);
      await announce(msg, { forceSpeak: true });
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      let submitted = false;
      chunksRef.current = [];
      recorder.ondataavailable = (e) => {
        if (e.data && e.data.size > 0) chunksRef.current.push(e.data);
      };
      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        if (continuousTimerRef.current) {
          clearTimeout(continuousTimerRef.current);
          continuousTimerRef.current = null;
        }
        if (submitted || cancelledRecordingRef.current) {
          return;
        }
        const blob = new Blob(chunksRef.current, { type: 'audio/webm' });
        if (!blob || blob.size === 0 || chunksRef.current.length === 0) {
          setLifecycleState(AUDIO_STATES.IDLE);
          return;
        }
        submitted = true;
        setLifecycleState(AUDIO_STATES.TRANSCRIBING);
        try {
          const stt = await api.speechToText(
            blob,
            preferences.voice_command_language || preferences.preferred_language
          );
          await processTranscript(stt.text);
        } catch (err) {
          const msg = extractErrorMessage(err, 'Voice transcription failed. Please try again.');
          setErrorMessage(msg);
          setLifecycleState(AUDIO_STATES.ERROR_RECOVERY);
          await announce(msg, { forceSpeak: true });
        }
      };
      mediaRecorderRef.current = recorder;
      recorder.start();
      setLifecycleState(AUDIO_STATES.LISTENING);

      if (preferences.continuous_listening) {
        continuousTimerRef.current = setTimeout(() => {
          continuousTimerRef.current = null;
          if (mediaRecorderRef.current && mediaRecorderRef.current.state === 'recording') {
            mediaRecorderRef.current.stop();
          }
        }, AUTO_LISTEN_UTTERANCE_MS);
      }
    } catch (err) {
      const msg = `Microphone permission denied or unavailable: ${err.message}`;
      setErrorMessage(msg);
      setLifecycleState(AUDIO_STATES.ERROR_RECOVERY);
      await announce(msg, { forceSpeak: true });
    }
  }, [
    announce,
    preferences.audio_navigation_enabled,
    preferences.continuous_listening,
    preferences.preferred_language,
    preferences.voice_command_language,
    processTranscript,
    speech,
  ]);

  const toggleListening = useCallback(() => {
    if (lifecycleState === AUDIO_STATES.LISTENING) {
      stopListening(true);
    } else {
      startListening();
    }
  }, [lifecycleState, startListening, stopListening]);

  // Resume auto-listening safely only when idle, not speaking, and not manually stopped
  useEffect(() => {
    if (
      preferences.audio_navigation_enabled &&
      preferences.continuous_listening &&
      lifecycleState === AUDIO_STATES.IDLE &&
      speech.status === 'idle' &&
      !manualStopRef.current &&
      !pendingConfirmation &&
      !errorMessage &&
      lastTranscript
    ) {
      autoResumeTimerRef.current = setTimeout(() => {
        if (!isSpeakingRef.current && !manualStopRef.current) {
          startListening();
        }
      }, 350);
      return () => {
        if (autoResumeTimerRef.current) {
          clearTimeout(autoResumeTimerRef.current);
          autoResumeTimerRef.current = null;
        }
      };
    }
    return undefined;
  }, [
    errorMessage,
    lastTranscript,
    lifecycleState,
    pendingConfirmation,
    preferences.audio_navigation_enabled,
    preferences.continuous_listening,
    speech.status,
    startListening,
  ]);

  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.altKey && e.key.toLowerCase() === 'm') {
        e.preventDefault();
        toggleListening();
      } else if (e.altKey && e.key.toLowerCase() === 'r') {
        e.preventDefault();
        if (lastAnnouncement) announce(lastAnnouncement, { forceSpeak: true });
      } else if (e.altKey && e.key.toLowerCase() === 'h') {
        e.preventDefault();
        setHelpOpen((o) => !o);
      } else if (e.key === 'Escape') {
        cancelListeningOrConfirmation();
        setHelpOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [announce, cancelListeningOrConfirmation, lastAnnouncement, toggleListening]);

  useEffect(() => {
    return () => {
      if (continuousTimerRef.current) clearTimeout(continuousTimerRef.current);
      if (autoResumeTimerRef.current) clearTimeout(autoResumeTimerRef.current);
      cancelledRecordingRef.current = true;
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
        mediaRecorderRef.current.stop();
      }
    };
  }, []);

  return (
    <AudioNavigationContext.Provider
      value={{
        lifecycleState,
        lastAnnouncement,
        lastTranscript,
        errorMessage,
        pendingConfirmation,
        bktProfile,
        helpOpen,
        setHelpOpen,
        helpCommands: HELP_COMMAND_LIST,
        speech,
        announce,
        processTranscript,
        startListening,
        stopListening,
        toggleListening,
        stopSpeaking,
        confirmPending,
        cancelPending,
        cancelListeningOrConfirmation,
        registerPageHandlers,
        registerPageMetadata,
        recordObservation,
        refreshBktProfile,
        resetLearningProfile,
        getGuidanceLevel,
      }}
    >
      <div className="sr-only" role="status" aria-live="polite" aria-atomic="true">
        {liveRegionText}
      </div>
      {children}
    </AudioNavigationContext.Provider>
  );
}

export function useAudioNavigation() {
  const ctx = useContext(AudioNavigationContext);
  if (!ctx) {
    throw new Error('useAudioNavigation must be used inside AudioNavigationProvider');
  }
  return ctx;
}
