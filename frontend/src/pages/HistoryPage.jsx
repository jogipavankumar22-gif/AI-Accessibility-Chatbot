import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Search,
  Trash2,
  ExternalLink,
  ImageIcon,
  FileText,
  MessageSquare,
  Clock,
  Edit3,
  Check,
  X,
  Sparkles,
} from 'lucide-react';
import { useAccessibility } from '../context/AccessibilityContext';
import { useAudioNavigation } from '../context/AudioNavigationContext';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';
import { AlertBanner } from '../components/AlertBanner';
import { LoadingSkeleton } from '../components/LoadingSkeleton';

const FEATURE_FILTERS = [
  { id: 'all', label: 'All Features' },
  { id: 'ai_chat', label: 'AI Chat' },
  { id: 'ai_image_assistant', label: 'AI Vision' },
  { id: 'smart_document_reader', label: 'Doc Reader' },
  { id: 'translator', label: 'Translator' },
  { id: 'currency_reader', label: 'Currency' },
  { id: 'handwriting_reader', label: 'Handwriting' },
  { id: 'summarizer', label: 'Summarizer' },
  { id: 'voice_assistant', label: 'Voice' },
];

function getDateBucket(isoStr) {
  if (!isoStr) return 'Older';
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return 'Older';
  const now = new Date();
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const startOfYesterday = new Date(startOfToday);
  startOfYesterday.setDate(startOfToday.getDate() - 1);
  const startOfWeek = new Date(startOfToday);
  startOfWeek.setDate(startOfToday.getDate() - 7);

  if (d >= startOfToday) return 'Today';
  if (d >= startOfYesterday) return 'Yesterday';
  if (d >= startOfWeek) return 'This Week';
  return 'Older';
}

function formatFeatureLabel(feature) {
  const match = FEATURE_FILTERS.find((f) => f.id === feature);
  return match ? match.label : (feature || 'Activity').replace(/_/g, ' ');
}

export function HistoryPage() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const { setReopenPayload } = useAccessibility();
  const { registerPageHandlers, registerPageMetadata, announce } = useAudioNavigation();

  const [history, setHistory] = useState({
    conversations: [],
    analyzed_images: [],
    documents: [],
    activities: [],
  });
  const [query, setQuery] = useState('');
  const [featureFilter, setFeatureFilter] = useState('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [statusMsg, setStatusMsg] = useState('');
  const [confirmClear, setConfirmClear] = useState(false);
  const [editingConvId, setEditingConvId] = useState(null);
  const [editingTitle, setEditingTitle] = useState('');

  const loadHistory = useCallback(async () => {
    if (!user?.userId) {
      setHistory({ conversations: [], analyzed_images: [], documents: [], activities: [] });
      setLoading(false);
      return;
    }
    setLoading(true);
    setError('');
    try {
      const data = await api.getHistory();
      setHistory({
        conversations: data.conversations || [],
        analyzed_images: data.analyzed_images || [],
        documents: data.documents || [],
        activities: data.activities || [],
      });
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [user?.userId]);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  const handleDelete = async (id, label = 'item') => {
    setError('');
    try {
      await api.deleteHistory(id);
      setStatusMsg(`Deleted ${label}.`);
      announce(`Deleted ${label}.`);
      await loadHistory();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleClearAll = async () => {
    setError('');
    try {
      await api.clearHistory();
      setConfirmClear(false);
      setStatusMsg('Your personal history has been cleared.');
      announce('Your personal history has been cleared.');
      await loadHistory();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleRenameConversation = async (convId) => {
    const clean = editingTitle.trim();
    if (!clean) return;
    setError('');
    try {
      await api.renameConversation(convId, clean);
      setEditingConvId(null);
      setEditingTitle('');
      setStatusMsg('Conversation renamed.');
      announce('Conversation renamed.');
      await loadHistory();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleContinueConversation = (conv) => {
    if (conv.document_id) {
      const linkedDoc = history.documents.find((d) => d.document_id === conv.document_id);
      setReopenPayload({
        type: 'document',
        data: linkedDoc || { document_id: conv.document_id, filename: conv.title },
        conversation: conv,
      });
      navigate('/reader');
      return;
    }
    const linkedImg = conv.image_id
      ? history.analyzed_images.find((i) => i.image_id === conv.image_id)
      : null;
    setReopenPayload({
      type: 'conversation',
      data: linkedImg || null,
      conversation: conv,
    });
    navigate('/vision');
  };

  const q = query.toLowerCase().trim();

  const filteredActivities = useMemo(() => {
    return (history.activities || []).filter((act) => {
      if (featureFilter !== 'all' && act.feature !== featureFilter) return false;
      if (!q) return true;
      return (
        (act.title || '').toLowerCase().includes(q) ||
        (act.input_summary || '').toLowerCase().includes(q) ||
        (act.output_summary || '').toLowerCase().includes(q) ||
        (act.feature || '').toLowerCase().includes(q)
      );
    });
  }, [history.activities, featureFilter, q]);

  const groupedActivities = useMemo(() => {
    const buckets = { Today: [], Yesterday: [], 'This Week': [], Older: [] };
    for (const act of filteredActivities) {
      buckets[getDateBucket(act.created_at || act.timestamp)].push(act);
    }
    return buckets;
  }, [filteredActivities]);

  const filteredImages = useMemo(() => {
    if (featureFilter !== 'all' && featureFilter !== 'ai_image_assistant') return [];
    return (history.analyzed_images || []).filter(
      (img) =>
        !q ||
        (img.filename || '').toLowerCase().includes(q) ||
        (img.ai_description || '').toLowerCase().includes(q)
    );
  }, [history.analyzed_images, featureFilter, q]);

  const filteredDocs = useMemo(() => {
    if (
      featureFilter !== 'all' &&
      featureFilter !== 'smart_document_reader' &&
      featureFilter !== 'handwriting_reader'
    ) {
      return [];
    }
    return (history.documents || []).filter(
      (doc) =>
        !q ||
        (doc.filename || '').toLowerCase().includes(q) ||
        (doc.extracted_text || '').toLowerCase().includes(q)
    );
  }, [history.documents, featureFilter, q]);

  const filteredConvs = useMemo(() => {
    if (featureFilter !== 'all' && featureFilter !== 'ai_chat' && featureFilter !== 'ai_image_assistant') {
      return [];
    }
    return (history.conversations || []).filter(
      (conv) => !q || (conv.title || '').toLowerCase().includes(q)
    );
  }, [history.conversations, featureFilter, q]);

  const totalCount =
    (history.activities?.length || 0) +
    (history.analyzed_images?.length || 0) +
    (history.documents?.length || 0) +
    (history.conversations?.length || 0);

  useEffect(() => {
    return registerPageHandlers('/history', {
      delete_history: async () => {
        const firstConv = filteredConvs[0];
        if (!firstConv) return 'No conversation history item found to delete.';
        await handleDelete(firstConv.conversation_id, firstConv.title || 'conversation');
        return `Deleted conversation ${firstConv.title || 'item'}.`;
      },
    });
  });

  useEffect(() => {
    return registerPageMetadata('/history', {
      pageName: 'My History',
      purpose: 'Search, filter, reopen, rename, or delete your personal VisionMate activity and conversations.',
      stateSummary: loading
        ? 'Loading your personal history.'
        : `${filteredActivities.length} activities, ${filteredConvs.length} conversations, ${filteredImages.length} images, and ${filteredDocs.length} documents found.`,
      errorText: error,
      availableActions: ['Search history', 'Filter by feature', 'Continue conversation', 'Delete history'],
      suggestedCommand: 'Say Delete history or Open Settings.',
    });
  }, [
    registerPageMetadata,
    loading,
    filteredActivities.length,
    filteredConvs.length,
    filteredImages.length,
    filteredDocs.length,
    error,
  ]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold text-[#0F2347]">My History</h1>
          <p className="vm-muted text-slate-600 mt-1">
            Private activity, conversations, images, and documents for{' '}
            <span className="font-semibold text-[#0F2347]">{user?.email || user?.name || 'your account'}</span>.
          </p>
        </div>
        {totalCount > 0 && !confirmClear && (
          <button
            type="button"
            onClick={() => setConfirmClear(true)}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-rose-50 text-rose-700 border border-rose-200 hover:bg-rose-100 text-sm font-semibold min-h-[44px] self-start"
          >
            <Trash2 className="w-4 h-4" aria-hidden="true" />
            <span>Clear My History</span>
          </button>
        )}
      </div>

      {confirmClear && (
        <div
          role="alertdialog"
          aria-labelledby="clear-history-title"
          className="vm-card bg-rose-50 border border-rose-300 rounded-2xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
        >
          <div>
            <p id="clear-history-title" className="font-bold text-rose-900">
              Clear all of your personal history?
            </p>
            <p className="text-sm text-rose-800">
              This permanently removes your conversations, uploaded images, documents, and activity records. Other accounts are unaffected.
            </p>
          </div>
          <div className="flex gap-2 shrink-0">
            <button
              type="button"
              onClick={handleClearAll}
              className="px-4 py-2 rounded-xl bg-rose-700 text-white text-sm font-semibold min-h-[44px]"
            >
              Confirm Clear
            </button>
            <button
              type="button"
              onClick={() => setConfirmClear(false)}
              className="px-4 py-2 rounded-xl bg-white text-slate-800 border border-slate-300 text-sm font-semibold min-h-[44px]"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {/* Search & Feature Filters */}
      <div className="space-y-3">
        <div className="relative">
          <Search className="w-5 h-5 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" aria-hidden="true" />
          <label htmlFor="history-search" className="sr-only">
            Search your history
          </label>
          <input
            id="history-search"
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search your conversations, documents, translations, or images..."
            className="vm-input w-full rounded-xl border border-slate-300 bg-white pl-11 pr-4 py-3 text-sm min-h-[44px]"
          />
        </div>

        <div className="flex flex-wrap gap-2" role="group" aria-label="Filter history by feature">
          {FEATURE_FILTERS.map((f) => {
            const active = featureFilter === f.id;
            return (
              <button
                key={f.id}
                type="button"
                aria-pressed={active}
                onClick={() => setFeatureFilter(f.id)}
                className={`px-3 py-1.5 rounded-full text-xs font-semibold min-h-[36px] transition ${
                  active
                    ? 'bg-[#0F2347] text-white'
                    : 'bg-white text-slate-700 border border-slate-300 hover:bg-slate-100'
                }`}
              >
                {f.label}
              </button>
            );
          })}
        </div>
      </div>

      {statusMsg && <AlertBanner type="success" message={statusMsg} />}
      {error && <AlertBanner type="error" message={error} />}
      {loading && <LoadingSkeleton lines={5} />}

      {!loading && totalCount === 0 && (
        <div className="vm-card bg-white rounded-2xl p-8 border border-slate-200 text-center space-y-2">
          <Sparkles className="w-8 h-8 text-teal-600 mx-auto" aria-hidden="true" />
          <h2 className="text-lg font-bold text-[#0F2347]">No Personal History Yet</h2>
          <p className="vm-muted text-sm text-slate-600 max-w-md mx-auto">
            Your private AI conversations, image analyses, documents, translations, and currency checks will appear here as you use VisionMate.
          </p>
        </div>
      )}

      {!loading && totalCount > 0 && (
        <div className="space-y-8">
          {/* Date-Grouped Activity Timeline */}
          <section className="space-y-4">
            <h2 className="text-lg font-bold flex items-center gap-2 text-[#0F2347]">
              <Clock className="w-5 h-5 text-teal-600" aria-hidden="true" />
              <span>Activity Timeline ({filteredActivities.length})</span>
            </h2>
            {filteredActivities.length === 0 ? (
              <p className="vm-muted text-sm text-slate-500">No matching activity records.</p>
            ) : (
              Object.entries(groupedActivities).map(([bucket, items]) =>
                items.length === 0 ? null : (
                  <div key={bucket} className="space-y-2">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">{bucket}</h3>
                    <div className="space-y-2">
                      {items.map((act) => (
                        <article
                          key={act.record_id}
                          className="vm-card bg-white rounded-2xl p-4 border border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                        >
                          <div className="min-w-0 space-y-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-teal-50 text-teal-800 border border-teal-200">
                                {formatFeatureLabel(act.feature)}
                              </span>
                              <p className="font-bold text-sm truncate">{act.title}</p>
                            </div>
                            {act.output_summary && (
                              <p className="vm-muted text-xs text-slate-600 line-clamp-2">{act.output_summary}</p>
                            )}
                          </div>
                          <button
                            type="button"
                            onClick={() => handleDelete(act.record_id, act.title)}
                            aria-label={`Delete activity ${act.title}`}
                            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-rose-100 text-rose-700 text-xs font-semibold min-h-[36px] self-start sm:self-auto shrink-0"
                          >
                            <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                            <span>Delete</span>
                          </button>
                        </article>
                      ))}
                    </div>
                  </div>
                )
              )
            )}
          </section>

          {/* Conversations */}
          <section className="space-y-3">
            <h2 className="text-lg font-bold flex items-center gap-2 text-[#0F2347]">
              <MessageSquare className="w-5 h-5 text-teal-600" aria-hidden="true" />
              <span>Conversation Sessions ({filteredConvs.length})</span>
            </h2>
            {filteredConvs.length === 0 ? (
              <p className="vm-muted text-sm text-slate-500">No conversations match this filter.</p>
            ) : (
              <div className="space-y-3">
                {filteredConvs.map((conv) => (
                  <article
                    key={conv.conversation_id}
                    className="vm-card bg-white rounded-2xl p-4 border border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                  >
                    <div className="min-w-0 flex-1">
                      {editingConvId === conv.conversation_id ? (
                        <div className="flex items-center gap-2">
                          <label htmlFor={`rename-${conv.conversation_id}`} className="sr-only">
                            New conversation title
                          </label>
                          <input
                            id={`rename-${conv.conversation_id}`}
                            type="text"
                            value={editingTitle}
                            onChange={(e) => setEditingTitle(e.target.value)}
                            className="vm-input rounded-lg border border-slate-300 px-3 py-1.5 text-sm flex-1 min-h-[38px]"
                          />
                          <button
                            type="button"
                            onClick={() => handleRenameConversation(conv.conversation_id)}
                            aria-label="Save conversation title"
                            className="p-2 rounded-lg bg-teal-600 text-white min-h-[38px]"
                          >
                            <Check className="w-4 h-4" aria-hidden="true" />
                          </button>
                          <button
                            type="button"
                            onClick={() => setEditingConvId(null)}
                            aria-label="Cancel rename"
                            className="p-2 rounded-lg bg-slate-200 text-slate-700 min-h-[38px]"
                          >
                            <X className="w-4 h-4" aria-hidden="true" />
                          </button>
                        </div>
                      ) : (
                        <>
                          <p className="font-bold truncate">{conv.title}</p>
                          <p className="vm-muted text-xs text-slate-600">
                            {conv.messages?.length || 0} messages
                          </p>
                        </>
                      )}
                    </div>
                    <div className="flex flex-wrap gap-2 shrink-0">
                      <button
                        type="button"
                        onClick={() => handleContinueConversation(conv)}
                        className="inline-flex items-center gap-1 px-3 py-2 rounded-lg bg-teal-600 text-white text-xs font-semibold min-h-[38px]"
                      >
                        <ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />
                        <span>Continue</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setEditingConvId(conv.conversation_id);
                          setEditingTitle(conv.title || '');
                        }}
                        aria-label={`Rename conversation ${conv.title}`}
                        className="inline-flex items-center gap-1 px-3 py-2 rounded-lg bg-slate-100 text-slate-800 text-xs font-semibold min-h-[38px]"
                      >
                        <Edit3 className="w-3.5 h-3.5" aria-hidden="true" />
                        <span>Rename</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDelete(conv.conversation_id, conv.title || 'conversation')}
                        aria-label={`Delete conversation ${conv.title}`}
                        className="inline-flex items-center gap-1 px-3 py-2 rounded-lg bg-rose-100 text-rose-700 text-xs font-semibold min-h-[38px]"
                      >
                        <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                        <span>Delete</span>
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>

          {/* Analyzed Images */}
          <section className="space-y-3">
            <h2 className="text-lg font-bold flex items-center gap-2 text-[#0F2347]">
              <ImageIcon className="w-5 h-5 text-teal-600" aria-hidden="true" />
              <span>Analyzed Images ({filteredImages.length})</span>
            </h2>
            {filteredImages.length === 0 ? (
              <p className="vm-muted text-sm text-slate-500">No analyzed images match this filter.</p>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {filteredImages.map((img) => (
                  <article
                    key={img.image_id}
                    className="vm-card bg-white rounded-2xl p-4 border border-slate-200 flex gap-4 items-start"
                  >
                    {img.image_reference && (
                      <img
                        src={img.image_reference}
                        alt={img.filename}
                        className="w-20 h-20 rounded-xl object-cover shrink-0 bg-slate-100"
                      />
                    )}
                    <div className="flex-1 min-w-0 space-y-2">
                      <p className="font-bold truncate">{img.filename}</p>
                      <p className="vm-muted text-xs text-slate-600 line-clamp-2">{img.ai_description}</p>
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            setReopenPayload({ type: 'image', data: img });
                            navigate('/vision');
                          }}
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-teal-600 text-white text-xs font-semibold min-h-[36px]"
                        >
                          <ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />
                          <span>Reopen</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDelete(img.image_id, img.filename)}
                          aria-label={`Delete ${img.filename}`}
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-rose-100 text-rose-700 text-xs font-semibold min-h-[36px]"
                        >
                          <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                          <span>Delete</span>
                        </button>
                      </div>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>

          {/* Documents */}
          <section className="space-y-3">
            <h2 className="text-lg font-bold flex items-center gap-2 text-[#0F2347]">
              <FileText className="w-5 h-5 text-[#0F2347]" aria-hidden="true" />
              <span>Documents ({filteredDocs.length})</span>
            </h2>
            {filteredDocs.length === 0 ? (
              <p className="vm-muted text-sm text-slate-500">No documents match this filter.</p>
            ) : (
              <div className="space-y-3">
                {filteredDocs.map((doc) => (
                  <article
                    key={doc.document_id}
                    className="vm-card bg-white rounded-2xl p-4 border border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <p className="font-bold truncate">{doc.filename}</p>
                      <p className="vm-muted text-xs text-slate-600 line-clamp-1">{doc.extracted_text}</p>
                    </div>
                    <div className="flex gap-2 shrink-0">
                      <button
                        type="button"
                        onClick={() => {
                          setReopenPayload({ type: 'document', data: doc });
                          navigate('/reader');
                        }}
                        className="inline-flex items-center gap-1 px-3 py-2 rounded-lg bg-teal-600 text-white text-xs font-semibold min-h-[40px]"
                      >
                        <ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />
                        <span>Reopen</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDelete(doc.document_id, doc.filename)}
                        aria-label={`Delete ${doc.filename}`}
                        className="inline-flex items-center gap-1 px-3 py-2 rounded-lg bg-rose-100 text-rose-700 text-xs font-semibold min-h-[40px]"
                      >
                        <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                        <span>Delete</span>
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
