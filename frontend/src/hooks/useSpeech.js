import { useCallback, useEffect, useState } from 'react';
import { useAccessibility } from '../context/AccessibilityContext';
import { globalSpeechManager } from '../services/globalSpeechManager';

export function useSpeech() {
  const { preferences, updatePreferences } = useAccessibility();
  const [snap, setSnap] = useState(() => globalSpeechManager.getSnapshot());

  useEffect(() => {
    globalSpeechManager.syncPreferences(preferences);
  }, [preferences]);

  useEffect(() => {
    return globalSpeechManager.subscribe(setSnap);
  }, []);

  const speak = useCallback((text, langOverride) => globalSpeechManager.speak(text, langOverride), []);
  const stop = useCallback(() => globalSpeechManager.stop(), []);
  const pause = useCallback(() => globalSpeechManager.pause(), []);
  const resume = useCallback(() => globalSpeechManager.resume(), []);
  const repeat = useCallback(() => globalSpeechManager.repeat(), []);
  const cancel = useCallback(() => globalSpeechManager.cancel(), []);
  const isSpeaking = useCallback(() => globalSpeechManager.isSpeaking(), []);
  const clearQueue = useCallback(() => globalSpeechManager.clearQueue(), []);

  const setSpeed = useCallback(
    (newSpeed) => {
      const rate = Number(newSpeed) || 1.0;
      globalSpeechManager.syncPreferences({ speech_speed: rate });
      updatePreferences({ speech_speed: rate });
    },
    [updatePreferences]
  );

  return {
    status: snap.status,
    activeText: snap.activeText,
    speed: preferences.speech_speed || 1.0,
    setSpeed,
    voices: snap.voices,
    speak,
    pause,
    resume,
    stop,
    repeat,
    cancel,
    isSpeaking,
    clearQueue,
  };
}
