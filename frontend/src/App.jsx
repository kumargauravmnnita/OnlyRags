import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";

import {
  Search,
  Sparkles,
  ArrowUp,
  FileText,
  Database,
  ShieldCheck,
  Plus,
  Copy,
  Check,
  LoaderCircle,
  MessageCircle,
  ExternalLink,
  Mail,
  MessageSquare,
  Terminal,
  RotateCcw,
  Maximize2,
  Minimize2,
} from "lucide-react";

import "./App.css";

const API_BASE = (
  import.meta.env.VITE_API_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");
const API_URL = `${API_BASE}/api/chat`;

const suggestions = [
  {
    icon: Database,
    color: "purple",
    title: "Investigate payouts",
    question: "What was the gross and net payout for creator CR-208?",
  },
  {
    icon: FileText,
    color: "blue",
    title: "Explore documents",
    question: "Explain all six stages of creator onboarding.",
  },
  {
    icon: ShieldCheck,
    color: "orange",
    title: "Cross-source audit",
    question:
      "Investigate suspicious activity involving creator CR-208 across payouts, emails, Slack, and logs.",
  },
];

// =====================================================
// HELPER FUNCTIONS
// =====================================================

function getSourceType(citation) {
  if (citation.startsWith("[SQL:")) return "Database";
  if (citation.startsWith("[DOC:")) return "Document";
  if (citation.startsWith("[EMAIL:")) return "Email";
  if (citation.startsWith("[SLACK:")) return "Slack";
  if (citation.startsWith("[LOG:")) return "Log";

  return "Source";
}

function getSourceIcon(type) {
  if (type === "Database") return Database;
  if (type === "Email") return Mail;
  if (type === "Slack") return MessageSquare;
  if (type === "Log") return Terminal;

  return FileText;
}

// =====================================================
// MAIN APPLICATION
// =====================================================

function App() {
  // Chat state
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);

  // Selected source in the evidence panel
  const [activeSource, setActiveSource] = useState(null);
  const [expandedSource, setExpandedSource] = useState(false);

  // Copy button states
  const [copiedMsgIndex, setCopiedMsgIndex] = useState(null);
  const [copiedSourceRef, setCopiedSourceRef] = useState(false);

  // References
  const inputRef = useRef(null);
  const bottomRef = useRef(null);

  // Whether the user has started a conversation
  const started = messages.length > 0;

  // Find the latest non-error AI response (or latest AI response)
  const latestAnswer = [...messages]
    .reverse()
    .find((message) => message.role === "assistant" && !message.error);

  // Automatically scroll to the latest message
  useEffect(() => {
    bottomRef.current?.scrollIntoView({
      behavior: "smooth",
    });
  }, [messages, loading]);

  // =====================================================
  // SEND QUESTION TO FASTAPI
  // =====================================================

  async function sendQuestion(value) {
    const text = value.trim();

    if (!text || loading) return;

    // Build conversation history from prior non-error turns
    const historyPayload = messages
      .filter((msg) => !msg.error && msg.content)
      .slice(-10)
      .map((msg) => ({
        role: msg.role,
        content: msg.content,
      }));

    // Clear input and previously selected source
    setQuestion("");
    setActiveSource(null);
    setExpandedSource(false);

    // Display user question immediately
    setMessages((previous) => [
      ...previous,
      {
        role: "user",
        content: text,
      },
    ]);

    setLoading(true);

    try {
      const response = await fetch(API_URL, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          question: text,
          history: historyPayload,
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Something went wrong. Please try again.",
        );
      }

      // Save answer, citations and actual source evidence
      setMessages((previous) => [
        ...previous,
        {
          role: "assistant",
          content: data.answer,
          citations: data.citations || [],
          sources: data.sources || [],
          documentResults: data.document_results ?? 0,
          sqlResults: data.sql_results ?? 0,
          sqlError: data.sql_error ?? null,
          error: false,
        },
      ]);
    } catch (error) {
      // Handle backend or network errors
      setMessages((previous) => [
        ...previous,
        {
          role: "assistant",
          retryQuestion: text,
          content: error.message.includes("Failed to fetch")
            ? "Could not connect to the backend. Please check whether the FastAPI server is running."
            : error.message,
          citations: [],
          sources: [],
          error: true,
        },
      ]);
    } finally {
      setLoading(false);
      inputRef.current?.focus();
    }
  }

  // =====================================================
  // HANDLE INPUT SUBMISSION
  // =====================================================

  function handleSubmit(event) {
    event.preventDefault();
    sendQuestion(question);
  }

  // =====================================================
  // START NEW CHAT
  // =====================================================

  function startNewChat() {
    setMessages([]);
    setQuestion("");
    setActiveSource(null);
    setExpandedSource(false);

    setTimeout(() => {
      inputRef.current?.focus();
    }, 50);
  }

  // =====================================================
  // COPY HELPERS
  // =====================================================

  async function copyAnswer(text, index) {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedMsgIndex(index);
      setTimeout(() => {
        setCopiedMsgIndex(null);
      }, 1500);
    } catch {
      setCopiedMsgIndex(null);
    }
  }

  async function copySourceReference(citation) {
    try {
      await navigator.clipboard.writeText(citation);
      setCopiedSourceRef(true);
      setTimeout(() => {
        setCopiedSourceRef(false);
      }, 1500);
    } catch {
      setCopiedSourceRef(false);
    }
  }

  // =====================================================
  // OPEN SOURCE DETAILS
  // =====================================================

  function openSource(source) {
    setActiveSource(source);
    setCopiedSourceRef(false);
  }

  // =====================================================
  // RENDER APPLICATION
  // =====================================================

  return (
    <div className="app-shell">
      {/* HEADER */}
      <header className="topbar">
        <button
          className="brand"
          onClick={startNewChat}
          aria-label="OnlyRags home"
        >
          <span className="brand-icon">
            <Search size={22} strokeWidth={2.8} />
          </span>

          <span>
            Only<span className="brand-accent">Rags</span>
          </span>
        </button>

        <div className="header-right">
          <span className="workspace-label">
            <span className="status-dot" />
            AI Investigation Assistant
          </span>

          {started && (
            <button className="new-chat-button" onClick={startNewChat}>
              <Plus size={17} />
              <span>New chat</span>
            </button>
          )}
        </div>
      </header>

      {/* HOME SCREEN */}
      {!started ? (
        <main className="home-screen">
          <div className="hero-content">
            <div className="hero-badge">
              <Sparkles size={15} />
              Your AI-powered investigation partner
            </div>

            <h1>
              Find the evidence.
              <br />
              <span>Understand the story.</span>
            </h1>

            <p className="hero-description">
              Investigate creators, payments, compliance and more. Ask a
              question and let your data tell the story.
            </p>

            {/* Main question input */}
            <form
              className="question-form home-question-form"
              onSubmit={handleSubmit}
            >
              <Search className="input-search-icon" size={21} />

              <input
                ref={inputRef}
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                placeholder="Ask anything about your enterprise data..."
                aria-label="Ask an investigation question"
              />

              <button
                type="submit"
                className="send-button"
                disabled={!question.trim() || loading}
                aria-label="Send question"
              >
                <ArrowUp size={21} />
              </button>
            </form>

            {/* Suggested questions */}
            <div className="suggestion-heading">
              <span>Not sure where to start?</span>
              <strong>Try asking</strong>
            </div>

            <div className="suggestion-grid">
              {suggestions.map((item) => {
                const Icon = item.icon;

                return (
                  <button
                    className="suggestion-card"
                    key={item.title}
                    onClick={() => sendQuestion(item.question)}
                  >
                    <span className={`suggestion-icon ${item.color}`}>
                      <Icon size={21} />
                    </span>

                    <span className="suggestion-text">
                      <strong>{item.title}</strong>
                      <small>{item.question}</small>
                    </span>

                    <ArrowUp className="suggestion-arrow" size={17} />
                  </button>
                );
              })}
            </div>

            {/* Features */}
            <div className="feature-strip">
              <div>
                <FileText size={17} />
                <span>Document search</span>
              </div>

              <div>
                <Database size={17} />
                <span>Database insights</span>
              </div>

              <div>
                <ShieldCheck size={17} />
                <span>Evidence-backed answers</span>
              </div>
            </div>
          </div>

          <footer className="home-footer">
            <Sparkles size={13} />
            Built for smarter investigations
          </footer>
        </main>
      ) : (
        /* CHAT SCREEN */
        <main className="chat-screen">
          <div className="chat-heading">
            <div>
              <span className="section-eyebrow">INVESTIGATION WORKSPACE</span>
              <h2>Your investigation</h2>
              <p>Ask follow-up questions and explore the evidence.</p>
            </div>
          </div>

          <div className="chat-layout">
            {/* CONVERSATION PANEL */}
            <section className="conversation-panel">
              <div className="messages-list">
                {messages.map((message, index) => (
                  <div className={`message-row ${message.role}`} key={index}>
                    {message.role === "user" ? (
                      <div className="user-message">{message.content}</div>
                    ) : (
                      <>
                        <div className="assistant-avatar">
                          <Sparkles size={19} />
                        </div>

                        <article
                          className={`answer-card ${message.error ? "error-card" : ""}`}
                        >
                          <div className="answer-topline">
                            <div className="answer-label">
                              <span className="answer-status-dot" />
                              {message.error
                                ? "Request issue"
                                : "OnlyRags AI"}
                            </div>

                            {!message.error && (
                              <span className="answer-tag">
                                <ShieldCheck size={13} />
                                Evidence-based
                              </span>
                            )}
                          </div>

                          <div className="answer-content">
                            <ReactMarkdown>{message.content}</ReactMarkdown>
                          </div>

                          {message.error && message.retryQuestion && (
                            <div className="error-retry-bar">
                              <button
                                className="retry-button"
                                onClick={() =>
                                  sendQuestion(message.retryQuestion)
                                }
                                disabled={loading}
                              >
                                <RotateCcw size={13} />
                                Retry question
                              </button>
                            </div>
                          )}

                          {!message.error && (
                            <>
                              <div className="answer-meta">
                                <span>
                                  <FileText size={14} />
                                  {message.documentResults ?? 0} document chunks
                                </span>

                                <span>
                                  <Database size={14} />
                                  {message.sqlResults ?? 0} SQL records
                                </span>

                                <span>
                                  <ShieldCheck size={14} />
                                  {message.sources?.length ?? 0} cited sources
                                </span>
                              </div>

                              {message.sources?.length > 0 && (
                                <div className="inline-citations">
                                  <span className="inline-citations-title">
                                    Sources — click to inspect evidence
                                  </span>

                                  {message.sources.map(
                                    (source, sourceIndex) => {
                                      const type = getSourceType(
                                        source.citation,
                                      );
                                      return (
                                        <button
                                          key={`${source.citation}-${sourceIndex}`}
                                          className={`citation-chip ${
                                            activeSource?.citation ===
                                            source.citation
                                              ? "active-chip"
                                              : ""
                                          }`}
                                          onClick={() => openSource(source)}
                                          title="View original evidence"
                                        >
                                          <span
                                            className={`chip-badge ${type.toLowerCase()}`}
                                          >
                                            {type}
                                          </span>
                                          {source.citation}
                                        </button>
                                      );
                                    },
                                  )}
                                </div>
                              )}
                            </>
                          )}

                          <div className="answer-actions">
                            <button
                              onClick={() =>
                                copyAnswer(message.content, index)
                              }
                              title="Copy answer"
                            >
                              {copiedMsgIndex === index ? (
                                <Check size={15} />
                              ) : (
                                <Copy size={15} />
                              )}

                              {copiedMsgIndex === index
                                ? "Copied"
                                : "Copy answer"}
                            </button>
                          </div>
                        </article>
                      </>
                    )}
                  </div>
                ))}

                {loading && (
                  <div className="message-row assistant">
                    <div className="assistant-avatar">
                      <Sparkles size={19} />
                    </div>

                    <div className="loading-card">
                      <LoaderCircle className="loading-icon" size={20} />
                      <span>Investigating across database, docs & logs...</span>
                    </div>
                  </div>
                )}

                <div ref={bottomRef} />
              </div>

              {/* Follow-up input */}
              <form
                className="question-form chat-question-form"
                onSubmit={handleSubmit}
              >
                <input
                  ref={inputRef}
                  value={question}
                  onChange={(event) => setQuestion(event.target.value)}
                  placeholder="Ask a follow-up question..."
                  aria-label="Ask a follow-up question"
                  disabled={loading}
                />

                <button
                  type="submit"
                  className="send-button"
                  disabled={!question.trim() || loading}
                  aria-label="Send question"
                >
                  {loading ? (
                    <LoaderCircle className="loading-icon" size={19} />
                  ) : (
                    <ArrowUp size={21} />
                  )}
                </button>
              </form>

              <p className="input-disclaimer">
                AI-generated answers should be checked against their cited
                evidence.
              </p>
            </section>

            {/* EVIDENCE AND SOURCES PANEL */}
            <aside className="sources-panel">
              <div className="sources-heading">
                <div className="sources-title-icon">
                  <FileText size={19} />
                </div>

                <div>
                  <h3>Evidence & sources</h3>
                  <p>References from the latest answer</p>
                </div>
              </div>

              {latestAnswer ? (
                <>
                  {/* Source statistics */}
                  <div className="source-stats">
                    <div className="source-stat purple-stat">
                      <FileText size={17} />

                      <div>
                        <strong>{latestAnswer.documentResults ?? 0}</strong>
                        <span>Document chunks</span>
                      </div>
                    </div>

                    <div className="source-stat blue-stat">
                      <Database size={17} />

                      <div>
                        <strong>{latestAnswer.sqlResults ?? 0}</strong>
                        <span>SQL records</span>
                      </div>
                    </div>
                  </div>

                  {/* Source list heading */}
                  <div className="sources-list-heading">
                    <strong>Unique cited references</strong>
                    <span>{latestAnswer.sources?.length ?? 0}</span>
                  </div>

                  {/* Actual sources */}
                  {latestAnswer.sources?.length > 0 ? (
                    <div className="sources-list">
                      {latestAnswer.sources.map((source, index) => {
                        const type = getSourceType(source.citation);
                        const Icon = getSourceIcon(type);

                        return (
                          <button
                            className={`source-item ${
                              activeSource?.citation === source.citation
                                ? "selected"
                                : ""
                            }`}
                            key={`${source.citation}-${index}`}
                            onClick={() => openSource(source)}
                          >
                            <span
                              className={`source-type-icon ${type.toLowerCase()}`}
                            >
                              <Icon size={17} />
                            </span>

                            <span className="source-item-text">
                              <span className="source-item-header">
                                <span
                                  className={`source-type-pill ${type.toLowerCase()}`}
                                >
                                  {type}
                                </span>
                              </span>

                              <small>{source.citation}</small>
                            </span>

                            <ExternalLink size={14} />
                          </button>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="empty-sources">
                      <Search size={24} />
                      <p>No source details are available for this answer.</p>
                    </div>
                  )}

                  {/* SELECTED SOURCE DETAILS */}
                  {activeSource && (
                    <div
                      className={`source-detail ${expandedSource ? "source-detail-expanded" : ""}`}
                    >
                      <div className="source-detail-top">
                        <span
                          className={`source-type-pill ${getSourceType(activeSource.citation).toLowerCase()}`}
                        >
                          {activeSource.source_type.toUpperCase()} SOURCE
                        </span>

                        <div className="source-detail-actions">
                          <button
                            className="source-icon-btn"
                            onClick={() =>
                              copySourceReference(activeSource.citation)
                            }
                            title="Copy citation reference"
                          >
                            {copiedSourceRef ? (
                              <Check size={13} />
                            ) : (
                              <Copy size={13} />
                            )}
                            <span>{copiedSourceRef ? "Copied" : "Copy ref"}</span>
                          </button>

                          <button
                            className="source-icon-btn"
                            onClick={() =>
                              setExpandedSource((prev) => !prev)
                            }
                            title={
                              expandedSource
                                ? "Collapse preview"
                                : "Expand preview"
                            }
                          >
                            {expandedSource ? (
                              <Minimize2 size={13} />
                            ) : (
                              <Maximize2 size={13} />
                            )}
                          </button>
                        </div>
                      </div>

                      <p className="source-detail-citation">
                        {activeSource.citation}
                      </p>

                      <strong>{activeSource.title}</strong>

                      {activeSource.filename && (
                        <small>{activeSource.filename}</small>
                      )}

                      <pre
                        className={
                          activeSource.source_type === "database" ||
                          activeSource.source_type === "log"
                            ? "mono-preview"
                            : ""
                        }
                      >
                        {activeSource.content}
                      </pre>

                      <button
                        className="source-close-button"
                        onClick={() => {
                          setActiveSource(null);
                          setExpandedSource(false);
                        }}
                      >
                        Close evidence
                      </button>
                    </div>
                  )}
                </>
              ) : (
                <div className="empty-sources">
                  <MessageCircle size={25} />
                  <p>Your evidence sources will appear here after an answer.</p>
                </div>
              )}

              {/* Evidence reminder */}
              <div className="evidence-note">
                <ShieldCheck size={17} />
                <p>
                  Always verify important findings using the original source
                  records.
                </p>
              </div>
            </aside>
          </div>
        </main>
      )}
    </div>
  );
}

export default App;
