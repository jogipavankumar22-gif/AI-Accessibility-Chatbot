import React, { useEffect, useRef, useState } from 'react';
import { Camera, Upload, Send, Loader2, ImageIcon, X } from 'lucide-react';
import { useAccessibility } from '../context/AccessibilityContext';
import { useAudioNavigation } from '../context/AudioNavigationContext';
import { useSpeech } from '../hooks/useSpeech';
import { api } from '../services/api';
import { SpeechControls } from '../components/SpeechControls';
import { AlertBanner } from '../components/AlertBanner';
import { LoadingSkeleton } from '../components/LoadingSkeleton';

export function VisionPage() {
  const { preferences, reopenPayload, setReopenPayload, setActiveMedia } = useAccessibility();
  const { registerPageHandlers, registerPageMetadata, announce, recordObservation } = useAudioNavigation();
  const speech = useSpeech();

  const [file, setFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState('');
  const [analyzing, setAnalyzing] = useState(false);
  const [analysis, setAnalysis] = useState(null);
  const [error, setError] = useState('');

  // Follow-up contextual Q&A
  const [question, setQuestion] = useState('');
  const [asking, setAsking] = useState(false);
  const [chatHistory, setChatHistory] = useState([]);

  // Camera capture state
  const [cameraOpen, setCameraOpen] = useState(false);
  const [cameraError, setCameraError] = useState('');
  const [cameraGuidance, setCameraGuidance] = useState('');
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const guidanceIntervalRef = useRef(null);

  useEffect(() => {
    if (reopenPayload?.type === 'image') {
      const img = reopenPayload.data;
      setPreviewUrl(img.image_reference || '');
      setAnalysis({
        image_id: img.image_id,
        conversation_id: img.conversation_id,
        description: img.ai_description,
        detected_objects: img.detected_objects || [],
        uncertainty_notice:
          'AI-generated visual descriptions may be imprecise. Verify safety-critical details independently.',
      });
      setActiveMedia({
        type: 'image',
        imageId: img.image_id,
        documentId: null,
        filename: img.filename || 'Reopened image',
      });
      setReopenPayload(null);
    } else if (reopenPayload?.type === 'conversation') {
      const conv = reopenPayload.conversation;
      const img = reopenPayload.data;
      setPreviewUrl(img?.image_reference || '');
      setAnalysis({
        image_id: conv?.image_id || img?.image_id || null,
        conversation_id: conv?.conversation_id,
        description: img?.ai_description || conv?.title || 'Continued conversation',
        detected_objects: img?.detected_objects || [],
        uncertainty_notice:
          'AI-generated visual descriptions may be imprecise. Verify safety-critical details independently.',
      });
      setChatHistory(conv?.messages || []);
      if (conv?.image_id) {
        setActiveMedia({
          type: 'image',
          imageId: conv.image_id,
          documentId: null,
          filename: img?.filename || conv.title || 'Conversation image',
        });
      }
      setReopenPayload(null);
    }
  }, [reopenPayload, setReopenPayload, setActiveMedia]);

  const stopCamera = () => {
    if (guidanceIntervalRef.current) {
      clearInterval(guidanceIntervalRef.current);
      guidanceIntervalRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraGuidance('');
    setCameraOpen(false);
  };

  useEffect(() => () => stopCamera(), []);

  const openCamera = async () => {
    setCameraError('');
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraError('Camera access is not supported in this browser.');
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'environment' },
      });
      streamRef.current = stream;
      setCameraOpen(true);
      setTimeout(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
        }
      }, 50);
      if (guidanceIntervalRef.current) clearInterval(guidanceIntervalRef.current);
      guidanceIntervalRef.current = setInterval(async () => {
        if (!videoRef.current || !videoRef.current.videoWidth) return;
        const canvas = document.createElement('canvas');
        canvas.width = 320;
        canvas.height = 240;
        const ctx = canvas.getContext('2d');
        ctx.drawImage(videoRef.current, 0, 0, 320, 240);
        const frameUrl = canvas.toDataURL('image/jpeg', 0.6);
        try {
          const g = await api.getCameraGuidance({
            imageDataUrl: frameUrl,
            language: preferences.preferred_language,
          });
          setCameraGuidance(g.guidance_text);
        } catch {
          // ignore transient frame errors
        }
      }, 3500);
      recordObservation('camera_operation', true);
    } catch (err) {
      setCameraError(`Camera permission denied or unavailable: ${err.message}`);
    }
  };

  const capturePhoto = () => {
    if (!videoRef.current) return;
    const video = videoRef.current;
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      (blob) => {
        if (blob) {
          const captured = new File([blob], 'camera-capture.jpg', { type: 'image/jpeg' });
          setFile(captured);
          setPreviewUrl(URL.createObjectURL(captured));
          setAnalysis(null);
          setChatHistory([]);
          stopCamera();
        }
      },
      'image/jpeg',
      0.9
    );
  };

  const handleFileChange = (e) => {
    const selected = e.target.files?.[0];
    if (!selected) return;
    setFile(selected);
    setPreviewUrl(URL.createObjectURL(selected));
    setAnalysis(null);
    setChatHistory([]);
    setError('');
  };

  const handleAnalyze = async () => {
    if (!file) return;
    setAnalyzing(true);
    setError('');
    try {
      const res = await api.analyzeImage(file, preferences.preferred_language);
      setAnalysis(res);
      setChatHistory([]);
      setActiveMedia({
        type: 'image',
        imageId: res.image_id,
        documentId: null,
        filename: res.filename || file.name,
      });
      recordObservation('image_capture', true);
      return res.description;
    } catch (err) {
      setError(err.message);
      return '';
    } finally {
      setAnalyzing(false);
    }
  };

  useEffect(() => {
    return registerPageHandlers('/vision', {
      open_camera: async () => {
        await openCamera();
        return 'Camera opened. Point at the object or document and say Capture photo.';
      },
      capture_photo: async () => {
        capturePhoto();
        return 'Photo captured. Say Analyze image to describe it.';
      },
      close_camera: async () => {
        stopCamera();
        return 'Camera closed.';
      },
      analyze_image: async () => {
        if (!file) return 'Please upload or capture an image first.';
        const desc = await handleAnalyze();
        return desc || '';
      },
      read_aloud: async () => {
        if (analysis?.description) {
          await announce(analysis.description, { forceSpeak: true });
        }
      },
    });
  });

  useEffect(() => {
    const stateSummary = analyzing
      ? 'Analyzing the image. Please wait.'
      : cameraOpen
      ? `Camera is open. ${cameraGuidance || ''}`
      : analysis
      ? 'Image analysis is ready. You can listen to the description or ask follow-up questions.'
      : 'No image analyzed yet. You can upload an image or open the camera.';
    return registerPageMetadata('/vision', {
      pageName: 'AI Image Assistant',
      purpose: 'Describe scenes, identify objects, and answer follow-up questions about images.',
      stateSummary,
      resultsText: analysis?.description || '',
      errorText: error || cameraError,
      availableActions: ['Upload Image', 'Open camera', 'Capture photo', 'Analyze image', 'Read aloud'],
      suggestedCommand: analysis ? 'Say Read the results or ask a follow-up question.' : 'Say Open camera.',
    });
  }, [registerPageMetadata, analyzing, cameraOpen, cameraGuidance, analysis, error, cameraError]);

  const handleAskFollowUp = async (e) => {
    e.preventDefault();
    if (!question.trim() || !analysis) return;
    const userQ = question.trim();
    setQuestion('');
    setAsking(true);
    setError('');
    try {
      const res = await api.chat({
        message: userQ,
        conversationId: analysis.conversation_id,
        imageId: analysis.image_id,
        language: preferences.preferred_language,
        simpleMode: preferences.simplified_reading_mode,
      });
      setChatHistory((prev) => [...prev, { role: 'user', content: userQ }, { role: 'assistant', content: res.reply }]);
    } catch (err) {
      setError(err.message);
    } finally {
      setAsking(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl sm:text-3xl font-bold text-[#0F2347]">AI Image Assistant</h1>
        <p className="vm-muted text-slate-600 mt-1">
          Upload an image or capture a photo to hear a detailed description, identified objects, and ask follow-up questions.
        </p>
      </div>

      {/* Upload & Camera Controls */}
      <div className="vm-card bg-white rounded-2xl p-6 shadow-sm border border-slate-200 space-y-4">
        <div className="flex flex-wrap gap-3">
          <label className="inline-flex items-center gap-2 px-5 py-3 rounded-xl bg-[#0F2347] hover:bg-[#1a3668] text-white font-semibold cursor-pointer min-h-[44px]">
            <Upload className="w-5 h-5" aria-hidden="true" />
            <span>Upload Image</span>
            <input
              type="file"
              accept="image/*"
              onChange={handleFileChange}
              className="sr-only"
              aria-label="Upload image file"
            />
          </label>

          <button
            type="button"
            onClick={openCamera}
            className="inline-flex items-center gap-2 px-5 py-3 rounded-xl bg-teal-600 hover:bg-teal-700 text-white font-semibold min-h-[44px]"
          >
            <Camera className="w-5 h-5" aria-hidden="true" />
            <span>Use Camera</span>
          </button>

          <button
            type="button"
            disabled={!file || analyzing}
            onClick={handleAnalyze}
            className="inline-flex items-center gap-2 px-5 py-3 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white font-semibold min-h-[44px]"
          >
            {analyzing && <Loader2 className="w-5 h-5 animate-spin" aria-hidden="true" />}
            <span>{analyzing ? 'Analyzing...' : 'Analyze Image'}</span>
          </button>
        </div>

        {cameraError && <AlertBanner type="error" message={cameraError} />}
        {error && <AlertBanner type="error" message={error} />}

        {/* Live Camera Modal / Area */}
        {cameraOpen && (
          <div className="p-4 rounded-2xl bg-slate-900 text-white space-y-3">
            <div className="flex items-center justify-between">
              <span className="font-semibold">Camera Preview</span>
              <button
                type="button"
                onClick={stopCamera}
                className="p-2 rounded-lg bg-white/10 hover:bg-white/20 min-h-[44px] min-w-[44px] flex items-center justify-center"
                aria-label="Close camera"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              className="w-full max-h-80 rounded-xl object-contain bg-black"
            />
            {cameraGuidance && (
              <p role="status" aria-live="polite" className="text-xs text-teal-300 font-medium">
                {cameraGuidance}
              </p>
            )}
            <button
              type="button"
              onClick={capturePhoto}
              className="w-full sm:w-auto px-6 py-3 rounded-xl bg-teal-500 hover:bg-teal-400 text-slate-950 font-bold min-h-[44px]"
            >
              Capture Photo
            </button>
          </div>
        )}
      </div>

      {/* Adaptive Side-by-Side (Desktop) / Stacked (Mobile) Preview & Description */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
        {/* Image Preview */}
        <section className="vm-card bg-white rounded-2xl p-5 shadow-sm border border-slate-200 space-y-3">
          <h2 className="font-bold text-lg">Image Preview</h2>
          {previewUrl ? (
            <img
              src={previewUrl}
              alt="Uploaded or captured preview for AI analysis"
              className="w-full max-h-[420px] object-contain rounded-xl bg-slate-100"
            />
          ) : (
            <div className="h-64 rounded-xl border-2 border-dashed border-slate-300 flex flex-col items-center justify-center text-slate-500 gap-2 p-4 text-center">
              <ImageIcon className="w-10 h-10" aria-hidden="true" />
              <p className="text-sm">No image selected yet. Upload a photo or use your camera.</p>
            </div>
          )}
        </section>

        {/* AI Description & Detected Objects */}
        <section className="vm-card bg-white rounded-2xl p-5 shadow-sm border border-slate-200 space-y-4">
          <h2 className="font-bold text-lg">AI Scene Description</h2>
          {analyzing ? (
            <LoadingSkeleton lines={5} />
          ) : analysis ? (
            <div className="space-y-4">
              <p className="leading-relaxed whitespace-pre-wrap">{analysis.description}</p>
              <SpeechControls
                text={analysis.description}
                speech={speech}
                language={preferences.preferred_language}
              />

              {analysis.detected_objects?.length > 0 && (
                <div className="space-y-2 pt-2 border-t border-slate-200">
                  <h3 className="font-bold text-base">Identified Objects & Uses</h3>
                  <ul className="space-y-2">
                    {analysis.detected_objects.map((obj, idx) => (
                      <li
                        key={idx}
                        className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-sm"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-bold text-[#0F2347]">{obj.name}</span>
                          <span className="text-xs px-2 py-0.5 rounded-full bg-teal-100 text-teal-800">
                            {obj.confidence_note}
                          </span>
                        </div>
                        {obj.purpose && <p className="vm-muted text-slate-600 mt-1">{obj.purpose}</p>}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <AlertBanner type="info" title="AI Uncertainty Notice" message={analysis.uncertainty_notice} />
            </div>
          ) : (
            <p className="vm-muted text-slate-500 text-sm">
              Upload or capture an image, then click &ldquo;Analyze Image&rdquo; to see the description here.
            </p>
          )}
        </section>
      </div>

      {/* Contextual Follow-Up Questions */}
      {analysis && (
        <section className="vm-card bg-white rounded-2xl p-6 shadow-sm border border-slate-200 space-y-4">
          <h2 className="font-bold text-lg">Ask a Follow-Up Question About This Image</h2>
          {chatHistory.length > 0 && (
            <div className="space-y-3 max-h-80 overflow-y-auto pr-1">
              {chatHistory.map((msg, i) => (
                <div
                  key={i}
                  className={`p-3.5 rounded-xl text-sm ${
                    msg.role === 'user'
                      ? 'bg-[#0F2347] text-white ml-auto max-w-[85%]'
                      : 'bg-slate-100 text-slate-900 mr-auto max-w-[85%] space-y-2'
                  }`}
                >
                  <p className="whitespace-pre-wrap">{msg.content}</p>
                  {msg.role === 'assistant' && (
                    <SpeechControls
                      text={msg.content}
                      speech={speech}
                      language={preferences.preferred_language}
                      label="Read Aloud"
                    />
                  )}
                </div>
              ))}
            </div>
          )}

          <form onSubmit={handleAskFollowUp} className="flex flex-col sm:flex-row gap-3">
            <label htmlFor="image-followup-input" className="sr-only">
              Ask a question about the image
            </label>
            <input
              id="image-followup-input"
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder='e.g., "Where is the water bottle?" or "Is the path clear?"'
              className="vm-input flex-1 rounded-xl border border-slate-300 px-4 py-3 text-sm min-h-[44px]"
            />
            <button
              type="submit"
              disabled={asking || !question.trim()}
              className="inline-flex items-center justify-center gap-2 px-5 py-3 rounded-xl bg-teal-600 hover:bg-teal-700 disabled:opacity-50 text-white font-semibold min-h-[44px]"
            >
              {asking ? (
                <Loader2 className="w-5 h-5 animate-spin" aria-hidden="true" />
              ) : (
                <Send className="w-5 h-5" aria-hidden="true" />
              )}
              <span>Ask</span>
            </button>
          </form>
        </section>
      )}
    </div>
  );
}
