import React, { useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useAudioNavigation } from '../context/AudioNavigationContext';
import {
  ArrowRight,
  Camera,
  Eye,
  FileText,
  Globe,
  Mic,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';

const FEATURES = [
  {
    title: 'AI Image Understanding',
    description:
      'Upload photos or capture live camera views to get detailed scene descriptions, object identification, and follow-up Q&A.',
    icon: Camera,
  },
  {
    title: 'OCR & Smart Reading',
    description:
      'Extract text from signboards, medicine labels, receipts, and PDFs with simple-language explanations and key info detection.',
    icon: FileText,
  },
  {
    title: 'Voice Assistant',
    description:
      'Speak naturally to ask questions, control app features hands-free, and listen to responses with full playback controls.',
    icon: Mic,
  },
  {
    title: 'Multilingual Support',
    description:
      'Translate and listen in English, Telugu, Hindi, and more—designed for clarity and effortless comprehension.',
    icon: Globe,
  },
];

export function LandingPage() {
  const { registerPageMetadata } = useAudioNavigation();

  useEffect(() => {
    return registerPageMetadata('/', {
      pageName: 'VisionMate Home',
      purpose: 'Welcome page introducing VisionMate multimodal accessibility tools.',
      stateSummary: 'Ready to explore VisionMate.',
      availableActions: ['Open Dashboard', 'Open Accessibility Settings', 'Read the page'],
      suggestedCommand: 'Say Open Dashboard or Open Settings.',
    });
  }, [registerPageMetadata]);

  return (
    <div className="space-y-10">
      {/* Hero Section */}
      <section className="rounded-3xl bg-gradient-to-br from-[#0F2347] via-[#132f5e] to-[#0D9488] text-white p-6 sm:p-10 lg:p-14 shadow-lg">
        <div className="max-w-3xl space-y-6">
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-white/15 text-teal-200 text-sm font-medium">
            <Sparkles className="w-4 h-4" aria-hidden="true" />
            <span>Multimodal AI Accessibility Assistant</span>
          </div>

          <div className="flex items-center gap-4">
            <div className="p-3.5 rounded-2xl bg-teal-500/20 border border-teal-300/30">
              <Eye className="w-10 h-10 text-teal-300" aria-hidden="true" />
            </div>
            <h1 className="text-3xl sm:text-5xl font-extrabold tracking-tight">VisionMate</h1>
          </div>

          <p className="text-base sm:text-xl text-slate-100 leading-relaxed">
            Understand your surroundings, read printed or handwritten documents aloud, and interact
            effortlessly using voice, text, and images—built from the ground up for visually
            impaired users and anyone with reading difficulties.
          </p>

          <div className="flex flex-wrap gap-4 pt-2">
            <Link
              to="/dashboard"
              className="inline-flex items-center gap-2 px-6 py-3.5 rounded-xl bg-teal-500 hover:bg-teal-400 text-[#091730] font-bold text-base min-h-[48px] transition-colors shadow-md"
            >
              <span>Get Started</span>
              <ArrowRight className="w-5 h-5" aria-hidden="true" />
            </Link>
            <Link
              to="/settings"
              className="inline-flex items-center gap-2 px-6 py-3.5 rounded-xl bg-white/15 hover:bg-white/25 text-white font-semibold text-base min-h-[48px] transition-colors"
            >
              <span>Accessibility Settings</span>
            </Link>
            <Link
              to="/login"
              className="inline-flex items-center gap-2 px-6 py-3.5 rounded-xl bg-white/15 hover:bg-white/25 text-white font-semibold text-base min-h-[48px] transition-colors"
            >
              <span>Sign In</span>
            </Link>
          </div>
        </div>
      </section>

      {/* Core Capabilities */}
      <section aria-labelledby="features-heading" className="space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-2">
          <div>
            <h2 id="features-heading" className="text-2xl font-bold text-[#0F2347] dark:text-inherit">
              Designed for Independence
            </h2>
            <p className="vm-muted text-slate-600 mt-1">
              Every tool adapts to your preferred text size, contrast, language, and speech speed.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
          {FEATURES.map(({ title, description, icon: Icon }) => (
            <article
              key={title}
              className="vm-card bg-white rounded-2xl p-6 shadow-sm border border-slate-200 flex flex-col gap-3"
            >
              <div className="w-12 h-12 rounded-xl bg-[#0F2347]/10 text-[#0F2347] flex items-center justify-center">
                <Icon className="w-6 h-6" aria-hidden="true" />
              </div>
              <h3 className="text-lg font-bold">{title}</h3>
              <p className="vm-muted text-slate-600 text-sm leading-relaxed">{description}</p>
            </article>
          ))}
        </div>
      </section>

      {/* Safety & Reliability Notice */}
      <section className="vm-card bg-white rounded-2xl p-6 border border-slate-200 flex items-start gap-4">
        <ShieldCheck className="w-7 h-7 text-teal-600 shrink-0 mt-0.5" aria-hidden="true" />
        <div className="text-sm space-y-1">
          <h2 className="font-bold text-base">Safety & Transparency Commitment</h2>
          <p className="vm-muted text-slate-600">
            VisionMate clearly indicates when AI interpretations may be uncertain. It is an
            assistive companion and should not replace mobility aids, medical advice, or emergency
            services.
          </p>
        </div>
      </section>
    </div>
  );
}
