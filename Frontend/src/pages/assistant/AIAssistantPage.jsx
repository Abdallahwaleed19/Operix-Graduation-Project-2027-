import React, { useState, useEffect, useRef, useMemo, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { LiveStatusIndicator } from '../../components/common/IndustrialUI';
import OperixRobotMascot, { OperixRobotAvatar } from '../../components/common/OperixRobotMascot';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import {
  Send, Bot, User as UserIcon, Trash2, ShieldCheck, CheckCircle2, ArrowRight,
  BookOpen, AlertCircle, Plus, Search, MessageSquare, PanelLeftClose, PanelLeftOpen,
  Copy, Check, RotateCcw, Edit3, ChevronDown, ChevronUp, Sparkles, RefreshCw, X, Lock
} from 'lucide-react';
import { Bar } from 'react-chartjs-2';
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  BarElement,
  Title,
  Tooltip,
  Legend
} from 'chart.js';
import { assistantService } from '../../services';

ChartJS.register(CategoryScale, LinearScale, BarElement, Title, Tooltip, Legend);

const isArabicText = (text = '') => /[\u0600-\u06FF]/.test(text);

function groupConversationsByDate(items = []) {
  const now = new Date();
  const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const yesterdayStart = todayStart - 86400000;
  const weekStart = todayStart - 7 * 86400000;

  const groups = { Today: [], Yesterday: [], 'Previous 7 Days': [], Older: [] };
  for (const item of items) {
    const ts = new Date(item.updated_at || item.created_at).getTime();
    if (ts >= todayStart) groups.Today.push(item);
    else if (ts >= yesterdayStart) groups.Yesterday.push(item);
    else if (ts >= weekStart) groups['Previous 7 Days'].push(item);
    else groups.Older.push(item);
  }
  return groups;
}

function renderInlineMarkdown(text) {
  const parts = String(text).split(/(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
      return <em key={idx}>{part.slice(1, -1)}</em>;
    }
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <code
          key={idx}
          className="font-mono"
          style={{
            background: 'rgba(15,23,42,0.12)',
            padding: '1px 6px',
            borderRadius: '4px',
            fontSize: '0.88em'
          }}
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    return part;
  });
}

function CodeBlock({ rawBlock }) {
  const [copied, setCopied] = useState(false);
  const langMatch = rawBlock.match(/^([a-zA-Z0-9_-]+)\n/);
  const lang = langMatch ? langMatch[1] : '';
  const code = langMatch ? rawBlock.slice(langMatch[0].length) : rawBlock;

  return (
    <div dir="ltr" style={{ borderRadius: '8px', overflow: 'hidden', border: '1px solid rgba(148,163,184,0.2)', background: '#0f172a' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '5px 10px', background: 'rgba(255,255,255,0.05)', fontSize: '11px', color: '#94a3b8' }}>
        <span className="font-mono">{lang || 'code'}</span>
        <button
          type="button"
          onClick={() => {
            navigator.clipboard?.writeText(code);
            setCopied(true);
            setTimeout(() => setCopied(false), 1500);
          }}
          style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', color: '#cbd5e1', fontSize: '11px' }}
        >
          {copied ? <Check size={11} /> : <Copy size={11} />}
          <span>{copied ? 'Copied' : 'Copy'}</span>
        </button>
      </div>
      <pre className="font-mono" style={{ margin: 0, color: '#e2e8f0', padding: '10px 12px', overflowX: 'auto', fontSize: '12.5px', lineHeight: 1.5 }}>
        <code>{code}</code>
      </pre>
    </div>
  );
}

function MarkdownContent({ content }) {
  const blocks = String(content || '').split(/```([\s\S]*?)```/g);
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', lineHeight: 1.65 }}>
      {blocks.map((block, bIdx) => {
        if (bIdx % 2 === 1) {
          return <CodeBlock key={bIdx} rawBlock={block} />;
        }
        const lines = block.split('\n');
        const elements = [];
        let i = 0;
        while (i < lines.length) {
          const line = lines[i];
          if (line.trim().startsWith('|') && i + 1 < lines.length && lines[i + 1].includes('---')) {
            const headers = line.split('|').map((s) => s.trim()).filter(Boolean);
            i += 2;
            const rows = [];
            while (i < lines.length && lines[i].trim().startsWith('|')) {
              rows.push(lines[i].split('|').map((s) => s.trim()).filter(Boolean));
              i++;
            }
            elements.push(
              <div key={`tbl-${i}`} style={{ overflowX: 'auto', margin: '4px 0' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12.5px' }}>
                  <thead>
                    <tr>
                      {headers.map((h, hi) => (
                        <th key={hi} style={{ textAlign: 'start', padding: '6px 10px', borderBottom: '1px solid var(--border-color)', fontWeight: 700 }}>
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((r, ri) => (
                      <tr key={ri}>
                        {r.map((cell, ci) => (
                          <td key={ci} style={{ padding: '6px 10px', borderBottom: '1px solid rgba(148,163,184,0.2)' }}>
                            {renderInlineMarkdown(cell)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
            continue;
          }
          if (line.startsWith('## ')) {
            elements.push(<h3 key={`h2-${i}`} style={{ margin: '6px 0 2px', fontSize: '16px', fontWeight: 800 }}>{renderInlineMarkdown(line.slice(3))}</h3>);
          } else if (line.startsWith('### ')) {
            elements.push(<h4 key={`h3-${i}`} style={{ margin: '4px 0', fontSize: '15px', fontWeight: 700 }}>{renderInlineMarkdown(line.slice(4))}</h4>);
          } else if (line.startsWith('#### ')) {
            elements.push(<h5 key={`h4-${i}`} style={{ margin: '4px 0', fontSize: '13.5px', fontWeight: 700 }}>{renderInlineMarkdown(line.slice(5))}</h5>);
          } else if (/^\s*[-*]\s+/.test(line)) {
            elements.push(
              <div key={`li-${i}`} style={{ paddingInlineStart: '12px', display: 'flex', gap: '6px' }}>
                <span>•</span>
                <span>{renderInlineMarkdown(line.replace(/^\s*[-*]\s+/, ''))}</span>
              </div>
            );
          } else if (/^\s*\d+\.\s+/.test(line)) {
            const numMatch = line.match(/^\s*(\d+\.)\s+(.*)$/);
            elements.push(
              <div key={`ol-${i}`} style={{ paddingInlineStart: '10px', display: 'flex', gap: '6px' }}>
                <strong>{numMatch?.[1]}</strong>
                <span>{renderInlineMarkdown(numMatch?.[2] || line)}</span>
              </div>
            );
          } else if (line.trim()) {
            elements.push(<p key={`p-${i}`} style={{ margin: 0 }}>{renderInlineMarkdown(line)}</p>);
          }
          i++;
        }
        return <React.Fragment key={bIdx}>{elements}</React.Fragment>;
      })}
    </div>
  );
}

const WELCOME_MSG = {
  role: 'assistant',
  sender: 'assistant',
  time: '',
  text: 'مرحباً! أنا المساعد الذكي لمنصة Operix للسلامة الصناعية. اسألني سؤالًا محددًا بالعربية أو الإنجليزية عن الكاميرات، الحوادث، التنبيهات، قواعد السلامة، أو بياناتك وسأجيبك بدقة مباشرة.\n\nHello! I am your Operix Industrial AI Safety Assistant. Ask me a specific question in Arabic or English about cameras, incidents, alerts, safety rules, or your profile for a focused, accurate answer.',
  citations: [],
  proposedActions: [],
  followUpQuestions: [
    'كم كاميرا متصلة الآن؟',
    'هاتلي الحوادث الحرجة فقط',
    'إيه قواعد السلامة المفعّلة؟',
    'إيه التنبيهات غير المقروءة؟',
    'Show online cameras only',
    'What is the top recurring violation?'
  ]
};

export default function AIAssistantPage() {
  const navigate = useNavigate();
  const { hasPermission, isViewer } = useAuth();
  const canExecuteActions = hasPermission('assistant.action');
  const messagesEndRef = useRef(null);

  const [sidebarOpen, setSidebarOpen] = useState(() => (typeof window !== 'undefined' ? window.innerWidth > 960 : true));
  const [conversations, setConversations] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [historyError, setHistoryError] = useState('');
  const [loadingConv, setLoadingConv] = useState(false);

  const [searchQuery, setSearchQuery] = useState('');
  const [conversationId, setConversationId] = useState(null);
  const [renamingId, setRenamingId] = useState(null);
  const [renameText, setRenameText] = useState('');

  const [messages, setMessages] = useState([WELCOME_MSG]);
  const [inputQuery, setInputQuery] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [copiedIdx, setCopiedIdx] = useState(null);
  const [expandedSources, setExpandedSources] = useState({});
  const [actionExecuting, setActionExecuting] = useState(null);
  const [actionFeedback, setActionFeedback] = useState(null);

  const loadConversations = useCallback(async (q = '') => {
    setHistoryLoading(true);
    setHistoryError('');
    try {
      const list = await assistantService.listConversations(q);
      setConversations(Array.isArray(list) ? list : []);
    } catch (err) {
      setHistoryError(err?.message || 'Unable to load conversation history.');
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  useEffect(() => {
    loadConversations();
  }, [loadConversations]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  const grouped = useMemo(() => groupConversationsByDate(conversations), [conversations]);

  const handleNewChat = () => {
    setConversationId(null);
    setMessages([WELCOME_MSG]);
    setActionFeedback(null);
    if (typeof window !== 'undefined' && window.innerWidth <= 960) {
      setSidebarOpen(false);
    }
  };

  const handleSelectConversation = async (convId) => {
    setLoadingConv(true);
    setActionFeedback(null);
    try {
      const detail = await assistantService.getConversation(convId);
      setConversationId(detail.id);
      const mapped = (detail.messages || []).map((m) => ({
        id: m.id,
        sender: m.role === 'user' ? 'user' : 'assistant',
        text: m.content,
        language: m.language,
        structuredData: m.structured_data,
        citations: m.citations || [],
        proposedActions: m.suggested_actions || [],
        followUpQuestions: m.follow_up_questions || [],
        time: m.created_at ? new Date(m.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : ''
      }));
      setMessages(mapped.length ? mapped : [WELCOME_MSG]);
      if (typeof window !== 'undefined' && window.innerWidth <= 960) {
        setSidebarOpen(false);
      }
    } catch (err) {
      setActionFeedback({ type: 'error', message: err.message || 'Failed to load conversation.' });
    } finally {
      setLoadingConv(false);
    }
  };

  const handleRenameSubmit = async (convId) => {
    if (!renameText.trim()) {
      setRenamingId(null);
      return;
    }
    try {
      await assistantService.renameConversation(convId, renameText.trim());
      setRenamingId(null);
      await loadConversations(searchQuery);
    } catch (err) {
      setRenamingId(null);
      setActionFeedback({ type: 'error', message: err.message || 'Failed to rename conversation.' });
    }
  };

  const handleDeleteConversation = async (convId, e) => {
    if (e) e.stopPropagation();
    try {
      await assistantService.clearConversation(convId);
      if (conversationId === convId) {
        setConversationId(null);
        setMessages([WELCOME_MSG]);
      }
      await loadConversations(searchQuery);
    } catch (err) {
      setActionFeedback({ type: 'error', message: err.message || 'Failed to delete conversation.' });
    }
  };

  const handleSend = async (textToSend) => {
    const query = (textToSend !== undefined ? textToSend : inputQuery).trim();
    if (!query || isLoading) return;

    const userMsg = {
      sender: 'user',
      time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      text: query
    };

    setMessages((prev) => [...prev, userMsg]);
    if (textToSend === undefined) setInputQuery('');
    setIsLoading(true);
    setActionFeedback(null);

    try {
      const response = await assistantService.sendQuery(query, messages, conversationId);
      if (response.conversationId) {
        setConversationId(response.conversationId);
      }

      const assistantMsg = {
        sender: 'assistant',
        time: response.time,
        text: response.reply,
        source: response.source,
        citations: response.citations || [],
        proposedActions: response.proposedActions || [],
        structuredData: response.structuredData || null,
        followUpQuestions: response.followUpQuestions || [],
        language: response.language,
        isMock: response.isMock,
        promptUsed: query
      };
      setMessages((prev) => [...prev, assistantMsg]);
      loadConversations(searchQuery);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          sender: 'assistant',
          time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          text: err.message || "Couldn't reach Operix AI Assistant.",
          isError: true,
          citations: [],
          proposedActions: [],
          promptUsed: query
        }
      ]);
    } finally {
      setIsLoading(false);
    }
  };

  const handleExecuteAction = async (action) => {
    if (action.action_type === 'navigate' && action.route) {
      navigate(action.route);
      return;
    }
    if (!canExecuteActions) {
      setActionFeedback({
        type: 'error',
        message: 'Read-only access: your role cannot execute remediation actions.'
      });
      return;
    }
    setActionExecuting(action.action_id);
    setActionFeedback(null);
    try {
      const result = await assistantService.executeAction({
        actionId: action.action_id,
        actionType: action.action_type,
        parameters: action.parameters
      });
      setActionFeedback({
        type: 'success',
        message: result.message || `Action '${action.action_type}' executed.`
      });
    } catch (err) {
      setActionFeedback({
        type: 'error',
        message: err.message || 'Action denied by authorization or validation.'
      });
    } finally {
      setActionExecuting(null);
      setTimeout(() => setActionFeedback(null), 5000);
    }
  };

  const handleCopy = (text, idx) => {
    navigator.clipboard?.writeText(text);
    setCopiedIdx(idx);
    setTimeout(() => setCopiedIdx(null), 1500);
  };

  const inputIsArabic = isArabicText(inputQuery);
  const { t, isArabic } = useLanguage();

  return (
    <>
      <Navbar
        title={t('assistant.title')}
        subtitle={
          isViewer
            ? (isArabic ? 'ذكاء هجين RAG · عربي وإنجليزي · وضع القراءة فقط' : 'Hybrid RAG · Arabic & English · Read-Only Mode')
            : t('assistant.subtitle')
        }
        rightActions={
          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
            {isViewer && (
              <span className="status-pill neutral" style={{ fontSize: '11.5px' }}>
                <Lock size={12} /> {isArabic ? 'قراءة فقط' : 'Read-only'}
              </span>
            )}
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => setSidebarOpen((v) => !v)}
            >
              {sidebarOpen ? <PanelLeftClose size={15} /> : <PanelLeftOpen size={15} />}
              <span>{sidebarOpen ? (isArabic ? 'إخفاء السجل' : 'Hide History') : (isArabic ? 'السجل' : 'History')}</span>
            </button>
            <button type="button" className="btn btn-primary btn-sm" onClick={handleNewChat}>
              <Plus size={15} />
              <span>{t('assistant.newChat')}</span>
            </button>
          </div>
        }
      />

      <div className="page-container page-content" style={{ paddingBottom: '1rem' }}>
        <IndustrialPageBanner
          theme="assistant"
          compact
          title={t('assistant.bannerTitle')}
          description={t('assistant.bannerDesc')}
          badge={
            <LiveStatusIndicator
              label={isViewer ? (isArabic ? 'المساعد الذكي · قراءة فقط' : 'AI Copilot · Read-Only') : (isArabic ? 'محرك RAG متصل' : 'Hybrid RAG Online')}
              tone="online"
              pulse={true}
            />
          }
        />

        {actionFeedback && (
          <div className={`inline-feedback-banner ${actionFeedback.type === 'success' ? 'success' : 'error'}`}>
            {actionFeedback.type === 'success' ? <CheckCircle2 size={16} /> : <AlertCircle size={16} />}
            <span>{actionFeedback.message}</span>
          </div>
        )}

        <div className="operix-card assistant-shell" style={{ height: 'calc(100vh - 285px)', minHeight: '480px' }}>
          {/* Mobile Backdrop when History Drawer is open */}
          {sidebarOpen && (
            <div
              className="assistant-drawer-backdrop"
              onClick={() => setSidebarOpen(false)}
              aria-hidden="true"
            />
          )}

          {/* Conversation History Sidebar */}
          {sidebarOpen && (
            <aside className="assistant-history-sidebar" aria-label="Conversation History">
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '10px', gap: '8px' }}>
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={handleNewChat}
                  style={{ flex: 1 }}
                >
                  <Plus size={15} />
                  <span>{t('assistant.newChat')}</span>
                </button>
                <button
                  type="button"
                  className="btn-icon assistant-mobile-close"
                  onClick={() => setSidebarOpen(false)}
                  aria-label="Close history drawer"
                >
                  <X size={15} />
                </button>
              </div>

              <div className="input-with-icon" style={{ marginBottom: '10px' }}>
                <Search size={14} />
                <input
                  type="text"
                  className="form-control"
                  placeholder={t('assistant.searchConversations')}
                  value={searchQuery}
                  onChange={(e) => {
                    setSearchQuery(e.target.value);
                    loadConversations(e.target.value);
                  }}
                  style={{ fontSize: '12.5px', height: '34px' }}
                />
              </div>

              <div style={{ flex: 1, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: '12px' }}>
                {historyError ? (
                  <div style={{ padding: '12px', borderRadius: '8px', backgroundColor: 'var(--danger-bg)', color: 'var(--danger-text)', fontSize: '12px', display: 'flex', flexDirection: 'column', gap: '8px' }}>
                    <span>{historyError}</span>
                    <button type="button" className="btn btn-secondary btn-sm" onClick={() => loadConversations(searchQuery)}>
                      <RefreshCw size={12} /> Retry
                    </button>
                  </div>
                ) : historyLoading ? (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', padding: '4px' }}>
                    {[1, 2, 3, 4].map((n) => (
                      <div key={n} className="skeleton-card" style={{ height: '32px', borderRadius: '6px' }} />
                    ))}
                  </div>
                ) : conversations.length === 0 ? (
                  <div className="empty-state-box" style={{ padding: '2rem 0.75rem', border: 'none' }}>
                    <MessageSquare size={22} color="var(--text-light)" />
                    <span style={{ fontSize: '12px' }}>
                      {searchQuery ? (isArabic ? 'لا توجد محادثات مطابقة.' : 'No matching conversations.') : t('assistant.noConversations')}
                    </span>
                  </div>
                ) : (
                  Object.entries(grouped).map(
                    ([groupName, items]) =>
                      items.length > 0 && (
                        <div key={groupName}>
                          <div style={{ fontSize: '11px', fontWeight: 700, color: 'var(--text-muted)', padding: '2px 6px', textTransform: 'uppercase' }}>
                            {groupName}
                          </div>
                          {items.map((c) => {
                            const isActive = conversationId === c.id;
                            return (
                              <div
                                key={c.id}
                                onClick={() => handleSelectConversation(c.id)}
                                className={`assistant-history-item ${isActive ? 'active' : ''}`}
                              >
                                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', minWidth: 0, flex: 1 }}>
                                  <MessageSquare size={13} style={{ flexShrink: 0 }} />
                                  {renamingId === c.id ? (
                                    <input
                                      autoFocus
                                      value={renameText}
                                      onChange={(e) => setRenameText(e.target.value)}
                                      onBlur={() => handleRenameSubmit(c.id)}
                                      onKeyDown={(e) => {
                                        if (e.key === 'Enter') handleRenameSubmit(c.id);
                                        if (e.key === 'Escape') setRenamingId(null);
                                      }}
                                      onClick={(e) => e.stopPropagation()}
                                      className="form-control"
                                      style={{ width: '100%', fontSize: '12px', padding: '2px 6px', height: '24px' }}
                                    />
                                  ) : (
                                    <span
                                      dir={isArabicText(c.title) ? 'rtl' : 'ltr'}
                                      style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}
                                    >
                                      {c.title}
                                    </span>
                                  )}
                                </div>
                                <div style={{ display: 'flex', gap: '4px', flexShrink: 0 }}>
                                  <button
                                    type="button"
                                    title="Rename conversation"
                                    aria-label="Rename conversation"
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      setRenamingId(c.id);
                                      setRenameText(c.title);
                                    }}
                                    style={{ color: 'var(--text-muted)', padding: '2px' }}
                                  >
                                    <Edit3 size={12} />
                                  </button>
                                  <button
                                    type="button"
                                    title="Delete conversation"
                                    aria-label="Delete conversation"
                                    onClick={(e) => handleDeleteConversation(c.id, e)}
                                    style={{ color: '#EF4444', padding: '2px' }}
                                  >
                                    <Trash2 size={12} />
                                  </button>
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      )
                  )
                )}
              </div>
            </aside>
          )}

          {/* Main Chat Area */}
          <div style={{ flex: 1, display: 'flex', flexDirection: 'column', minWidth: 0 }}>
            <div style={{ flex: 1, overflowY: 'auto', padding: '1.25rem', display: 'flex', flexDirection: 'column', gap: '1.1rem' }}>
              {loadingConv ? (
                <div className="empty-state-box" style={{ flex: 1, border: 'none' }}>
                  <span>Loading conversation thread...</span>
                </div>
              ) : messages.length === 1 && messages[0].sender === 'assistant' ? (
                <div className="assistant-welcome-stage">
                  <OperixRobotMascot size={112} />

                  <div className="assistant-welcome-badge">
                    <Sparkles size={13} />
                    <span>{isArabic ? 'مساعد أوبيريكس الذكي' : 'OPERIX AI SAFETY ENGINE'}</span>
                  </div>

                  <h3 className="assistant-welcome-title">
                    {isArabic ? 'مرحباً! كيف يمكنني مساعدتك اليوم؟' : 'Hello! How can I assist your factory today?'}
                  </h3>

                  <p className="assistant-welcome-desc" dir={isArabic ? 'rtl' : 'ltr'}>
                    {isArabic
                      ? 'اسألني بالعربية أو الإنجليزية عن الحوادث، الكاميرات، قواعد السلامة، أو التقارير الفورية.'
                      : 'Ask me in Arabic or English about live incidents, cameras, safety rules, or factory telemetry.'}
                  </p>

                  {messages[0].followUpQuestions?.length > 0 && (
                    <div className="assistant-prompt-grid">
                      {messages[0].followUpQuestions.map((fq, fIdx) => (
                        <button
                          key={fIdx}
                          type="button"
                          onClick={() => handleSend(fq)}
                          disabled={isLoading}
                          className="assistant-prompt-chip"
                          dir={isArabicText(fq) ? 'rtl' : 'ltr'}
                        >
                          <Sparkles size={13} className="assistant-prompt-chip-icon" />
                          <span>{fq}</span>
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              ) : (
                messages.map((m, idx) => {
                  const rtl = isArabicText(m.text);
                  const isUser = m.sender === 'user';
                  return (
                    <div
                      key={m.id || idx}
                      dir={rtl ? 'rtl' : 'ltr'}
                      className={`chat-bubble ${m.sender} message-appear`}
                      style={{
                        maxWidth: '88%',
                        alignSelf: isUser ? 'flex-end' : 'flex-start',
                        border: m.isError ? '1px solid var(--danger-border)' : undefined,
                        backgroundColor: m.isError ? 'var(--danger-bg)' : undefined,
                        color: m.isError ? 'var(--danger-text)' : undefined
                      }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', gap: '7px', marginBottom: '7px', fontSize: '11.5px', opacity: 0.9 }}>
                        {isUser ? <UserIcon size={13} /> : <OperixRobotAvatar size={22} />}
                        <span style={{ fontWeight: 700 }}>{isUser ? 'You' : 'Operix AI'}</span>
                        {m.time && <span style={{ opacity: 0.7 }}>· {m.time}</span>}
                      </div>

                      <MarkdownContent content={m.text} />

                      {/* Structured KPIs */}
                      {m.structuredData?.kpis?.length > 0 && (
                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(120px, 1fr))', gap: '8px', marginTop: '12px' }}>
                          {m.structuredData.kpis.map((k, kIdx) => (
                            <div key={kIdx} style={{ padding: '8px 10px', borderRadius: '8px', background: 'rgba(15,23,42,0.06)', border: '1px solid var(--border-color)' }}>
                              <div style={{ fontSize: '11px', opacity: 0.75 }}>{k.label}</div>
                              <div style={{ fontSize: '16px', fontWeight: 700 }}>{k.value}</div>
                            </div>
                          ))}
                        </div>
                      )}

                      {/* Structured Chart */}
                      {m.structuredData?.chart?.labels?.length > 0 && (
                        <div style={{ marginTop: '12px', maxHeight: '200px', background: 'var(--bg-card)', padding: '10px', borderRadius: '8px', border: '1px solid var(--border-color)' }}>
                          <Bar
                            data={{
                              labels: m.structuredData.chart.labels,
                              datasets: [
                                {
                                  label: m.structuredData.chart.title,
                                  data: m.structuredData.chart.values,
                                  backgroundColor: '#22D3EE',
                                  borderRadius: 6
                                }
                              ]
                            }}
                            options={{ responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } }}
                          />
                        </div>
                      )}

                      {/* Collapsible Citations */}
                      {m.citations?.length > 0 && (
                        <div style={{ marginTop: '10px', paddingTop: '8px', borderTop: '1px solid rgba(148,163,184,0.25)' }}>
                          <button
                            type="button"
                            onClick={() => setExpandedSources((prev) => ({ ...prev, [idx]: !prev[idx] }))}
                            style={{ fontSize: '11.5px', fontWeight: 700, display: 'inline-flex', alignItems: 'center', gap: '5px', color: 'inherit', padding: 0 }}
                          >
                            <BookOpen size={12} />
                            <span>{rtl ? `المصادر الموثقة (${m.citations.length})` : `Verified Sources (${m.citations.length})`}</span>
                            {expandedSources[idx] ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
                          </button>
                          {expandedSources[idx] && (
                            <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', marginTop: '8px' }}>
                              {m.citations.map((c, cIdx) => (
                                <div
                                  key={cIdx}
                                  style={{
                                    fontSize: '11.5px',
                                    padding: '6px 10px',
                                    borderRadius: '6px',
                                    background: 'rgba(15,23,42,0.06)',
                                    border: '1px solid var(--border-color)'
                                  }}
                                >
                                  <div style={{ display: 'flex', justifyContent: 'space-between', fontWeight: 700, gap: '8px' }}>
                                    <span>{c.source_title || c.source_id}</span>
                                    {c.similarity_score != null && (
                                      <span className="font-mono" style={{ opacity: 0.75 }}>
                                        {Math.round(Number(c.similarity_score) * 100)}%
                                      </span>
                                    )}
                                  </div>
                                  {c.snippet && <div style={{ opacity: 0.85, marginTop: '2px' }}>{c.snippet}</div>}
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      )}

                      {/* Interactive Actions (Role-checked) */}
                      {m.proposedActions?.length > 0 && (
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: '10px' }}>
                          {m.proposedActions.map((a, aIdx) => {
                            const isNav = a.action_type === 'navigate';
                            if (!isNav && !canExecuteActions) return null;
                            return (
                              <button
                                key={aIdx}
                                type="button"
                                disabled={actionExecuting === a.action_id}
                                onClick={() => handleExecuteAction(a)}
                                className="btn btn-sm btn-primary"
                                style={{ fontSize: '11.5px' }}
                              >
                                <ShieldCheck size={12} />
                                <span>{a.title}</span>
                                <ArrowRight size={12} />
                              </button>
                            );
                          })}
                        </div>
                      )}

                      {/* Follow-up Suggestions */}
                      {m.followUpQuestions?.length > 0 && idx === messages.length - 1 && (
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: '10px' }}>
                          {m.followUpQuestions.map((fq, fIdx) => (
                            <button
                              key={fIdx}
                              type="button"
                              onClick={() => handleSend(fq)}
                              disabled={isLoading}
                              className="btn btn-secondary btn-sm"
                              style={{ fontSize: '11.5px', borderRadius: '9999px' }}
                            >
                              <Sparkles size={11} />
                              <span>{fq}</span>
                            </button>
                          ))}
                        </div>
                      )}

                      {/* Copy & Retry toolbar on Assistant messages */}
                      {!isUser && idx > 0 && (
                        <div style={{ display: 'flex', alignItems: 'center', gap: '12px', marginTop: '8px', fontSize: '11px', opacity: 0.75 }}>
                          <button
                            type="button"
                            onClick={() => handleCopy(m.text, idx)}
                            style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', color: 'inherit', padding: 0 }}
                          >
                            {copiedIdx === idx ? <Check size={12} /> : <Copy size={12} />}
                            <span>{copiedIdx === idx ? (rtl ? 'تم النسخ' : 'Copied') : (rtl ? 'نسخ' : 'Copy')}</span>
                          </button>
                          {m.promptUsed && (
                            <button
                              type="button"
                              onClick={() => handleSend(m.promptUsed)}
                              disabled={isLoading}
                              style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', color: 'inherit', padding: 0 }}
                            >
                              <RotateCcw size={12} />
                              <span>{rtl ? 'إعادة المحاولة' : 'Retry'}</span>
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })
              )}

              {isLoading && (
                <div className="chat-bubble assistant message-appear" style={{ maxWidth: '68%', display: 'flex', alignItems: 'center', gap: '12px' }}>
                  <OperixRobotAvatar size={24} />
                  <div className="ai-typing-indicator" aria-label="AI typing">
                    <span className="ai-typing-dot" />
                    <span className="ai-typing-dot" />
                    <span className="ai-typing-dot" />
                  </div>
                  <span style={{ fontSize: '12.5px', color: 'var(--text-secondary)' }}>
                    {t('assistant.thinking')}
                  </span>
                </div>
              )}
              <div ref={messagesEndRef} />
            </div>

            {/* Modern Glass Composer */}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSend();
              }}
              className="assistant-composer"
            >
              <textarea
                rows={2}
                dir={inputQuery ? (inputIsArabic ? 'rtl' : 'ltr') : (isArabic ? 'rtl' : 'ltr')}
                className="form-control assistant-composer-input"
                aria-label="Ask Operix AI Safety Assistant"
                placeholder={t('assistant.inputPlaceholder')}
                value={inputQuery}
                disabled={isLoading}
                onChange={(e) => setInputQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    handleSend();
                  }
                }}
              />
              <button
                type="submit"
                disabled={isLoading || !inputQuery.trim()}
                className="btn btn-primary assistant-composer-send"
              >
                <Send size={15} />
                <span>{t('assistant.sendBtn')}</span>
              </button>
            </form>
          </div>
        </div>
      </div>
    </>
  );
}
