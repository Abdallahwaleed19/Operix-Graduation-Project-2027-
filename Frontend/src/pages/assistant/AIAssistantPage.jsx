import React, { useState, useEffect, useRef, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import Navbar from '../../components/common/Navbar';
import {
  Send, Bot, Trash2, ShieldCheck, CheckCircle2, ArrowRight, BookOpen,
  AlertCircle, Plus, Search, MessageSquare, PanelLeftClose, PanelLeftOpen,
  Copy, Check, RotateCcw, Edit3, ChevronDown, ChevronUp, Sparkles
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
  const parts = String(text).split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return (
        <code key={idx} style={{ background: 'rgba(15,23,42,0.12)', padding: '1px 5px', borderRadius: '4px', fontSize: '0.9em' }}>
          {part.slice(1, -1)}
        </code>
      );
    }
    return part;
  });
}

function MarkdownContent({ content }) {
  const blocks = String(content || '').split(/```([\s\S]*?)```/g);
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', lineHeight: 1.65 }}>
      {blocks.map((block, bIdx) => {
        if (bIdx % 2 === 1) {
          return (
            <pre key={bIdx} dir="ltr" style={{ background: '#0f172a', color: '#e2e8f0', padding: '10px 12px', borderRadius: '8px', overflowX: 'auto', fontSize: '12.5px' }}>
              <code>{block.replace(/^[a-z]+\n/i, '')}</code>
            </pre>
          );
        }
        const lines = block.split('\n');
        const elements = [];
        let i = 0;
        while (i < lines.length) {
          const line = lines[i];
          if (line.trim().startsWith('|') && i + 1 < lines.length && lines[i + 1].includes('---')) {
            const headers = line.split('|').map(s => s.trim()).filter(Boolean);
            i += 2;
            const rows = [];
            while (i < lines.length && lines[i].trim().startsWith('|')) {
              rows.push(lines[i].split('|').map(s => s.trim()).filter(Boolean));
              i++;
            }
            elements.push(
              <div key={`tbl-${i}`} style={{ overflowX: 'auto', margin: '4px 0' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12.5px' }}>
                  <thead>
                    <tr>
                      {headers.map((h, hi) => (
                        <th key={hi} style={{ textAlign: 'start', padding: '6px 10px', borderBottom: '1px solid var(--border-color)', fontWeight: 700 }}>{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((r, ri) => (
                      <tr key={ri}>
                        {r.map((cell, ci) => (
                          <td key={ci} style={{ padding: '6px 10px', borderBottom: '1px solid rgba(148,163,184,0.2)' }}>{renderInlineMarkdown(cell)}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
            continue;
          }
          if (line.startsWith('### ')) {
            elements.push(<h4 key={`h3-${i}`} style={{ margin: '4px 0', fontSize: '15px', fontWeight: 700 }}>{renderInlineMarkdown(line.slice(4))}</h4>);
          } else if (line.startsWith('#### ')) {
            elements.push(<h5 key={`h4-${i}`} style={{ margin: '4px 0', fontSize: '13.5px', fontWeight: 700 }}>{renderInlineMarkdown(line.slice(5))}</h5>);
          } else if (line.trim().startsWith('- ')) {
            elements.push(<div key={`li-${i}`} style={{ paddingInlineStart: '12px' }}>• {renderInlineMarkdown(line.trim().slice(2))}</div>);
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
  text: 'مرحباً! أنا المساعد الذكي لمنصة Operix للسلامة الصناعية. اسألني بالعربية أو الإنجليزية عن الحوادث، الكاميرات، قواعد السلامة، أو التقارير.\n\nHello! I am your Operix Industrial AI Safety Assistant. Ask me in Arabic or English about incidents, cameras, safety rules, or factory telemetry.',
  citations: [],
  proposedActions: [],
  followUpQuestions: ['إيه حالة السلامة في المصنع؟', 'هاتلي الحوادث الحرجة', 'What are the active safety rules?']
};

export default function AIAssistantPage() {
  const navigate = useNavigate();
  const messagesEndRef = useRef(null);

  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [conversations, setConversations] = useState([]);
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

  const loadConversations = async (q = '') => {
    try {
      const list = await assistantService.listConversations(q);
      setConversations(Array.isArray(list) ? list : []);
    } catch {
      // ignore if offline
    }
  };

  useEffect(() => {
    loadConversations();
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  const grouped = useMemo(() => groupConversationsByDate(conversations), [conversations]);

  const handleNewChat = () => {
    setConversationId(null);
    setMessages([WELCOME_MSG]);
  };

  const handleSelectConversation = async (convId) => {
    try {
      const detail = await assistantService.getConversation(convId);
      setConversationId(detail.id);
      const mapped = (detail.messages || []).map(m => ({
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
    } catch (err) {
      setActionFeedback({ type: 'error', message: err.message || 'Failed to load conversation.' });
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
    } catch {
      setRenamingId(null);
    }
  };

  const handleDeleteConversation = async (convId, e) => {
    if (e) e.stopPropagation();
    try {
      await assistantService.clearConversation(convId);
      if (conversationId === convId) handleNewChat();
      await loadConversations(searchQuery);
    } catch (err) {
      setActionFeedback({ type: 'error', message: err.message });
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

    setMessages(prev => [...prev, userMsg]);
    if (textToSend === undefined) setInputQuery('');
    setIsLoading(true);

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
      setMessages(prev => [...prev, assistantMsg]);
      loadConversations(searchQuery);
    } catch (err) {
      setMessages(prev => [
        ...prev,
        {
          sender: 'assistant',
          time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          text: err.message || "Couldn't reach Operix AI Assistant.",
          citations: [],
          proposedActions: []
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

  return (
    <>
      <Navbar
        title="AI Safety Assistant"
        subtitle="Hybrid RAG · Arabic & English · Role-Enforced"
        rightActions={
          <div style={{ display: 'flex', gap: '8px' }}>
            <button
              className="btn btn-secondary btn-sm"
              onClick={() => setSidebarOpen(v => !v)}
              style={{ display: 'flex', alignItems: 'center', gap: '6px' }}
            >
              {sidebarOpen ? <PanelLeftClose size={15} /> : <PanelLeftOpen size={15} />}
              <span>{sidebarOpen ? 'Hide History' : 'Show History'}</span>
            </button>
            <button
              className="btn btn-primary btn-sm"
              onClick={handleNewChat}
              style={{ display: 'flex', alignItems: 'center', gap: '6px' }}
            >
              <Plus size={15} />
              <span>New Chat</span>
            </button>
          </div>
        }
      />

      <div className="page-container" style={{ paddingBottom: '1rem' }}>
        {actionFeedback && (
          <div style={{
            marginBottom: '0.75rem',
            padding: '10px 14px',
            borderRadius: '8px',
            fontSize: '13px',
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
            backgroundColor: actionFeedback.type === 'success' ? 'var(--success-bg)' : 'rgba(239, 68, 68, 0.1)',
            border: `1px solid ${actionFeedback.type === 'success' ? 'var(--success-border)' : 'rgba(239, 68, 68, 0.3)'}`,
            color: actionFeedback.type === 'success' ? 'var(--success-text)' : '#EF4444'
          }}>
            {actionFeedback.type === 'success' ? <CheckCircle2 size={16} /> : <AlertCircle size={16} />}
            <span>{actionFeedback.message}</span>
          </div>
        )}

        <div className="operix-card" style={{ display: 'flex', padding: 0, height: 'calc(100vh - 175px)', minHeight: '600px', overflow: 'hidden' }}>
          {/* Conversation History Sidebar */}
          {sidebarOpen && (
            <aside style={{
              width: '270px',
              borderRight: '1px solid var(--border-color)',
              display: 'flex',
              flexDirection: 'column',
              padding: '12px',
              background: 'var(--bg-secondary, rgba(15,23,42,0.02))'
            }}>
              <button
                className="btn btn-primary btn-sm"
                onClick={handleNewChat}
                style={{ width: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '6px', marginBottom: '10px' }}
              >
                <Plus size={15} />
                <span>New Chat</span>
              </button>

              <div style={{ position: 'relative', marginBottom: '10px' }}>
                <Search size={14} style={{ position: 'absolute', left: '10px', top: '50%', transform: 'translateY(-50%)', color: 'var(--text-muted)' }} />
                <input
                  type="text"
                  className="form-control"
                  placeholder="Search chats..."
                  value={searchQuery}
                  onChange={(e) => {
                    setSearchQuery(e.target.value);
                    loadConversations(e.target.value);
                  }}
                  style={{ paddingLeft: '30px', fontSize: '12.5px', height: '34px' }}
                />
              </div>

              <div style={{ flex: 1, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: '12px' }}>
                {Object.entries(grouped).map(([groupName, items]) => (
                  items.length > 0 && (
                    <div key={groupName}>
                      <div style={{ fontSize: '11px', fontWeight: 700, color: 'var(--text-muted)', padding: '2px 6px', textTransform: 'uppercase' }}>
                        {groupName}
                      </div>
                      {items.map(c => (
                        <div
                          key={c.id}
                          onClick={() => handleSelectConversation(c.id)}
                          style={{
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'space-between',
                            gap: '6px',
                            padding: '7px 8px',
                            borderRadius: '6px',
                            cursor: 'pointer',
                            fontSize: '12.5px',
                            backgroundColor: conversationId === c.id ? 'rgba(30, 58, 95, 0.12)' : 'transparent',
                            fontWeight: conversationId === c.id ? 600 : 400
                          }}
                        >
                          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', minWidth: 0, flex: 1 }}>
                            <MessageSquare size={13} style={{ flexShrink: 0 }} />
                            {renamingId === c.id ? (
                              <input
                                autoFocus
                                value={renameText}
                                onChange={e => setRenameText(e.target.value)}
                                onBlur={() => handleRenameSubmit(c.id)}
                                onKeyDown={e => e.key === 'Enter' && handleRenameSubmit(c.id)}
                                onClick={e => e.stopPropagation()}
                                style={{ width: '100%', fontSize: '12px', padding: '2px 4px' }}
                              />
                            ) : (
                              <span dir={isArabicText(c.title) ? 'rtl' : 'ltr'} style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                                {c.title}
                              </span>
                            )}
                          </div>
                          <div style={{ display: 'flex', gap: '4px', flexShrink: 0 }}>
                            <button
                              title="Rename"
                              onClick={(e) => { e.stopPropagation(); setRenamingId(c.id); setRenameText(c.title); }}
                              style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--text-muted)', padding: '2px' }}
                            >
                              <Edit3 size={12} />
                            </button>
                            <button
                              title="Delete"
                              onClick={(e) => handleDeleteConversation(c.id, e)}
                              style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#EF4444', padding: '2px' }}
                            >
                              <Trash2 size={12} />
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )
                ))}
                {conversations.length === 0 && (
                  <div style={{ fontSize: '12px', color: 'var(--text-muted)', textAlign: 'center', marginTop: '2rem' }}>
                    No saved conversations yet.
                  </div>
                )}
              </div>
            </aside>
          )}

          {/* Main Chat Area */}
          <div style={{ flex: 1, display: 'flex', flexDirection: 'column', minWidth: 0 }}>
            <div style={{ flex: 1, overflowY: 'auto', padding: '1.25rem', display: 'flex', flexDirection: 'column', gap: '1.1rem' }}>
              {messages.map((m, idx) => {
                const rtl = isArabicText(m.text);
                return (
                  <div
                    key={idx}
                    dir={rtl ? 'rtl' : 'ltr'}
                    className={`chat-bubble ${m.sender}`}
                    style={{ maxWidth: '86%', alignSelf: m.sender === 'user' ? 'flex-end' : 'flex-start' }}
                  >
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
                      <div style={{ marginTop: '12px', maxHeight: '200px', background: 'rgba(255,255,255,0.7)', padding: '10px', borderRadius: '8px' }}>
                        <Bar
                          data={{
                            labels: m.structuredData.chart.labels,
                            datasets: [{
                              label: m.structuredData.chart.title,
                              data: m.structuredData.chart.values,
                              backgroundColor: '#1e3a5f'
                            }]
                          }}
                          options={{ responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } }}
                        />
                      </div>
                    )}

                    {/* Collapsible Sources */}
                    {m.citations?.length > 0 && (
                      <div style={{ marginTop: '10px', paddingTop: '8px', borderTop: '1px solid rgba(148,163,184,0.25)' }}>
                        <button
                          onClick={() => setExpandedSources(prev => ({ ...prev, [idx]: !prev[idx] }))}
                          style={{ background: 'none', border: 'none', cursor: 'pointer', fontSize: '11.5px', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '4px', color: 'inherit', padding: 0 }}
                        >
                          <BookOpen size={12} />
                          <span>{rtl ? `المصادر الموثقة (${m.citations.length})` : `Verified Sources (${m.citations.length})`}</span>
                          {expandedSources[idx] ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
                        </button>
                        {expandedSources[idx] && (
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: '6px' }}>
                            {m.citations.map((c, cIdx) => (
                              <div key={cIdx} title={c.snippet} style={{ fontSize: '11px', padding: '3px 8px', borderRadius: '4px', background: 'rgba(15,23,42,0.08)', border: '1px solid var(--border-color)' }}>
                                {c.source_title || c.source_id}
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}

                    {/* Interactive Actions */}
                    {m.proposedActions?.length > 0 && (
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: '10px' }}>
                        {m.proposedActions.map((a, aIdx) => (
                          <button
                            key={aIdx}
                            disabled={actionExecuting === a.action_id}
                            onClick={() => handleExecuteAction(a)}
                            className="btn btn-sm btn-primary"
                            style={{ fontSize: '11.5px', display: 'inline-flex', alignItems: 'center', gap: '5px' }}
                          >
                            <ShieldCheck size={12} />
                            <span>{a.title}</span>
                            <ArrowRight size={12} />
                          </button>
                        ))}
                      </div>
                    )}

                    {/* Follow-up Suggestions */}
                    {m.followUpQuestions?.length > 0 && idx === messages.length - 1 && (
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: '10px' }}>
                        {m.followUpQuestions.map((fq, fIdx) => (
                          <button
                            key={fIdx}
                            onClick={() => handleSend(fq)}
                            disabled={isLoading}
                            className="btn btn-secondary btn-sm"
                            style={{ fontSize: '11.5px', borderRadius: '9999px', display: 'inline-flex', alignItems: 'center', gap: '4px' }}
                          >
                            <Sparkles size={11} />
                            <span>{fq}</span>
                          </button>
                        ))}
                      </div>
                    )}

                    {/* Copy & Retry toolbar on Assistant messages */}
                    {m.sender === 'assistant' && idx > 0 && (
                      <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginTop: '8px', fontSize: '11px', opacity: 0.7 }}>
                        <button onClick={() => handleCopy(m.text, idx)} style={{ background: 'none', border: 'none', cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: '4px', color: 'inherit', padding: 0 }}>
                          {copiedIdx === idx ? <Check size={12} /> : <Copy size={12} />}
                          <span>{copiedIdx === idx ? (rtl ? 'تم النسخ' : 'Copied') : (rtl ? 'نسخ' : 'Copy')}</span>
                        </button>
                        {m.promptUsed && (
                          <button onClick={() => handleSend(m.promptUsed)} style={{ background: 'none', border: 'none', cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: '4px', color: 'inherit', padding: 0 }}>
                            <RotateCcw size={12} />
                            <span>{rtl ? 'إعادة المحاولة' : 'Retry'}</span>
                          </button>
                        )}
                        {m.isMock && <span>· Mock Mode</span>}
                      </div>
                    )}
                  </div>
                );
              })}

              {isLoading && (
                <div className="chat-bubble assistant" style={{ maxWidth: '50%', display: 'flex', alignItems: 'center', gap: '8px' }}>
                  <Bot size={16} />
                  <span style={{ fontSize: '13px' }}>جاري تحليل البيانات... / Analyzing Operix records...</span>
                </div>
              )}
              <div ref={messagesEndRef} />
            </div>

            {/* Multiline Input */}
            <form
              onSubmit={(e) => { e.preventDefault(); handleSend(); }}
              style={{ borderTop: '1px solid var(--border-color)', padding: '12px 16px', display: 'flex', gap: '10px', alignItems: 'flex-end' }}
            >
              <textarea
                rows={2}
                dir={inputIsArabic ? 'rtl' : 'ltr'}
                className="form-control"
                placeholder="اكتب سؤالك بالعربية أو الإنجليزية (Enter للإرسال، Shift+Enter لسطر جديد)..."
                value={inputQuery}
                disabled={isLoading}
                onChange={(e) => setInputQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    handleSend();
                  }
                }}
                style={{ resize: 'none', flex: 1 }}
              />
              <button
                type="submit"
                disabled={isLoading || !inputQuery.trim()}
                className="btn btn-primary"
                style={{ height: '44px', padding: '0 1.25rem', display: 'flex', alignItems: 'center', gap: '6px' }}
              >
                <Send size={15} />
                <span>Send</span>
              </button>
            </form>
          </div>
        </div>
      </div>
    </>
  );
}
