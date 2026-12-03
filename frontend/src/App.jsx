import { Children, cloneElement, isValidElement, useEffect, useRef, useState } from "react";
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
  Download,
  Zap,
  Clock,
  Trash2,
  RefreshCw,
  Bookmark,
  History,
  Filter,
  X,
} from "lucide-react";

import EntityTimeline from "./EntityTimeline.jsx";
import "./App.css";

const API_BASE = (
  import.meta.env.VITE_API_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");
const API_URL = `${API_BASE}/api/chat`;
const API_STREAM_URL = `${API_BASE}/api/chat/stream`;
const HEALTH_URL = `${API_BASE}/health`;
const CACHE_STATS_URL = `${API_BASE}/api/cache/stats`;
const CACHE_CLEAR_URL = `${API_BASE}/api/cache/clear`;
const SESSIONS_URL = `${API_BASE}/api/sessions`;
const BOOKMARKS_URL = `${API_BASE}/api/bookmarks`;

const SOURCE_FILTER_OPTIONS = [
  { id: "database", label: "Database" },
  { id: "document", label: "Docs" },
  { id: "email", label: "Email" },
  { id: "slack", label: "Slack" },
  { id: "log", label: "Logs" },
];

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

function findMatchingSource(citationToken, sources = []) {
  const exact = sources.find((s) => s.citation === citationToken);
  if (exact) return exact;

  // Handle combined citations like [DOC: a.pdf#p1, DOC: a.pdf#p2]
  const inner = citationToken.slice(1, -1);
  const firstRef = inner.split(",")[0]?.trim();
  if (!firstRef) return null;

  const prefixMatch = citationToken.match(/^\[(SQL|DOC|LOG|EMAIL|SLACK):/);
  const candidate = firstRef.includes(":")
    ? `[${firstRef}]`
    : prefixMatch
      ? `[${prefixMatch[1]}: ${firstRef}]`
      : null;

  return candidate ? sources.find((s) => s.citation === candidate) || null : null;
}

function renderTextWithCitations(text, sources, activeCitation, onOpenSource) {
  const regex = /(\[(?:SQL|DOC|LOG|EMAIL|SLACK):\s*[^\]]+\])/g;
  const parts = text.split(regex);
  if (parts.length === 1) return text;

  return parts.map((part, idx) => {
    if (!part) return null;
    if (regex.test(part)) {
      regex.lastIndex = 0;
      const matched = findMatchingSource(part, sources);
      if (matched) {
        const type = getSourceType(matched.citation).toLowerCase();
        const isActive = activeCitation === matched.citation;
        return (
          <button
            key={`cite-${idx}`}
            type="button"
            className={`inline-citation-pill ${type} ${isActive ? "active" : ""}`}
            onClick={() => onOpenSource(matched)}
            title="Inspect original evidence"
          >
            {part}
          </button>
        );
      }
    }
    regex.lastIndex = 0;
    return part;
  });
}

function decorateChildren(children, sources, activeCitation, onOpenSource) {
  return Children.map(children, (child) => {
    if (typeof child === "string") {
      return renderTextWithCitations(child, sources, activeCitation, onOpenSource);
    }
    if (isValidElement(child) && child.props?.children) {
      return cloneElement(child, {
        ...child.props,
        children: decorateChildren(
          child.props.children,
          sources,
          activeCitation,
          onOpenSource,
        ),
      });
    }
    return child;
  });
}

function parseKeyValueLines(content, bodyMarker) {
  const lines = content.split("\n");
  const meta = [];
  let bodyStart = -1;

  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i];
    if (bodyMarker && line.trim().startsWith(bodyMarker)) {
      bodyStart = i + 1;
      break;
    }
    const sep = line.indexOf(":");
    if (sep > 0 && sep < 28) {
      const key = line.slice(0, sep).trim();
      const val = line.slice(sep + 1).trim();
      if (key && val) {
        meta.push({ key, val });
      }
    }
  }

  const body =
    bodyStart >= 0 ? lines.slice(bodyStart).join("\n").trim() : content;
  return { meta, body };
}

function tryParseJsonObject(text) {
  try {
    const parsed = JSON.parse(text);
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      return parsed;
    }
  } catch {
    return null;
  }
  return null;
}

function StructuredSourcePreview({ source }) {
  const parsedDb =
    source.source_type === "database"
      ? tryParseJsonObject(source.content)
      : null;

  if (parsedDb) {
    const entries = Object.entries(parsedDb);
    return (
      <div className="evidence-kv-wrap">
        <table className="evidence-kv-table">
          <tbody>
            {entries.map(([key, val]) => (
              <tr key={key}>
                <th>{key}</th>
                <td>{val === null || val === undefined ? "—" : String(val)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }

  if (source.source_type === "email") {
    const { meta, body } = parseKeyValueLines(source.content, "Email Body:");
    if (meta.length > 0) {
      return (
        <div className="structured-comm-preview">
          <div className="structured-meta-grid">
            {meta.slice(0, 7).map((item) => (
              <div key={item.key} className="structured-meta-row">
                <span>{item.key}</span>
                <strong>{item.val}</strong>
              </div>
            ))}
          </div>
          <pre>{body}</pre>
        </div>
      );
    }
  }

  if (source.source_type === "slack") {
    const { meta, body } = parseKeyValueLines(source.content, "Message:");
    if (meta.length > 0) {
      return (
        <div className="structured-comm-preview">
          <div className="structured-meta-grid">
            {meta
              .filter((m) =>
                ["Channel", "User", "Employee ID", "User Role", "Timestamp"].includes(
                  m.key,
                ),
              )
              .map((item) => (
                <div key={item.key} className="structured-meta-row">
                  <span>{item.key}</span>
                  <strong>{item.val}</strong>
                </div>
              ))}
          </div>
          <pre>{body}</pre>
        </div>
      );
    }
  }

  return (
    <pre
      className={
        source.source_type === "database" || source.source_type === "log"
          ? "mono-preview"
          : ""
      }
    >
      {source.content}
    </pre>
  );
}

// =====================================================
// MAIN APPLICATION
// =====================================================

function App() {
  // Chat state
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);

  // Selected source & message sync in the evidence panel
  const [activeSource, setActiveSource] = useState(null);
  const [selectedMsgIndex, setSelectedMsgIndex] = useState(null);
  const [expandedSource, setExpandedSource] = useState(false);

  // Copy button states
  const [copiedMsgIndex, setCopiedMsgIndex] = useState(null);
  const [copiedSourceRef, setCopiedSourceRef] = useState(false);

  // Live backend health & cache state
  const [health, setHealth] = useState({
    status: "checking",
    chromaVectors: null,
    sqliteReady: false,
  });
  const [useCache, setUseCache] = useState(true);
  const [cacheStats, setCacheStats] = useState(null);
  const [showCachePanel, setShowCachePanel] = useState(false);
  const [clearingCache, setClearingCache] = useState(false);

  // Source filters, streaming status, sessions & bookmarks, timeline tab
  const [selectedSourceTypes, setSelectedSourceTypes] = useState([]);
  const [streamStatus, setStreamStatus] = useState("");
  const [sessions, setSessions] = useState([]);
  const [activeSessionId, setActiveSessionId] = useState(null);
  const [showSessionsDrawer, setShowSessionsDrawer] = useState(false);
  const [bookmarks, setBookmarks] = useState([]);
  const [evidenceTab, setEvidenceTab] = useState("sources");

  // References
  const inputRef = useRef(null);
  const bottomRef = useRef(null);

  // Whether the user has started a conversation
  const started = messages.length > 0;

  // Latest non-error AI response
  let latestAnswerIndex = -1;
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    if (messages[i].role === "assistant" && !messages[i].error) {
      latestAnswerIndex = i;
      break;
    }
  }
  const latestAnswer =
    latestAnswerIndex >= 0 ? messages[latestAnswerIndex] : null;

  // Synced sidebar message (falls back to latestAnswer)
  const displayedMsgIndex =
    selectedMsgIndex !== null &&
    messages[selectedMsgIndex]?.role === "assistant" &&
    !messages[selectedMsgIndex]?.error
      ? selectedMsgIndex
      : latestAnswerIndex;
  const displayedAnswer =
    displayedMsgIndex >= 0 ? messages[displayedMsgIndex] : null;

  // Poll backend /health once on mount
  useEffect(() => {
    let cancelled = false;
    async function checkHealth() {
      try {
        const res = await fetch(HEALTH_URL);
        if (!res.ok) throw new Error("Unhealthy");
        const data = await res.json();
        if (!cancelled) {
          setHealth({
            status: "online",
            chromaVectors: data.chroma_vectors ?? null,
            sqliteReady: Boolean(data.sqlite_ready),
          });
        }
      } catch {
        if (!cancelled) {
          setHealth({
            status: "offline",
            chromaVectors: null,
            sqliteReady: false,
          });
        }
      }
    }
    checkHealth();
    fetchCacheStats();
    fetchSessions();
    fetchBookmarks();
    return () => {
      cancelled = true;
    };
  }, []);

  async function fetchSessions() {
    try {
      const res = await fetch(SESSIONS_URL);
      if (res.ok) {
        const data = await res.json();
        setSessions(data.sessions || []);
      }
    } catch {
      // Ignore if offline
    }
  }

  async function fetchBookmarks() {
    try {
      const res = await fetch(BOOKMARKS_URL);
      if (res.ok) {
        const data = await res.json();
        setBookmarks(data.bookmarks || []);
      }
    } catch {
      // Ignore if offline
    }
  }

  async function persistSession(nextMessages, firstQuestion) {
    try {
      const title =
        firstQuestion?.slice(0, 64) ||
        nextMessages.find((m) => m.role === "user")?.content?.slice(0, 64) ||
        "Investigation";
      const res = await fetch(SESSIONS_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          session_id: activeSessionId,
          title,
          messages: nextMessages,
        }),
      });
      if (res.ok) {
        const saved = await res.json();
        setActiveSessionId(saved.session_id);
        fetchSessions();
      }
    } catch {
      // Ignore persistence errors
    }
  }

  async function loadSession(sessionId) {
    try {
      const res = await fetch(`${SESSIONS_URL}/${sessionId}`);
      if (!res.ok) return;
      const data = await res.json();
      setMessages(data.messages || []);
      setActiveSessionId(data.session_id);
      setActiveSource(null);
      setSelectedMsgIndex(null);
      setShowSessionsDrawer(false);
    } catch {
      // Ignore
    }
  }

  async function removeSession(sessionId, event) {
    event.stopPropagation();
    try {
      const res = await fetch(`${SESSIONS_URL}/${sessionId}`, {
        method: "DELETE",
      });
      if (res.ok) {
        if (activeSessionId === sessionId) {
          setActiveSessionId(null);
        }
        fetchSessions();
      }
    } catch {
      // Ignore
    }
  }

  async function toggleBookmark(source) {
    if (!source) return;
    try {
      const res = await fetch(BOOKMARKS_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          citation: source.citation,
          source_type: source.source_type || "source",
          title: source.title || source.citation,
          snippet: (source.content || "").slice(0, 300),
        }),
      });
      if (res.ok) {
        fetchBookmarks();
      }
    } catch {
      // Ignore
    }
  }

  function toggleSourceFilter(filterId) {
    setSelectedSourceTypes((prev) =>
      prev.includes(filterId)
        ? prev.filter((item) => item !== filterId)
        : [...prev, filterId],
    );
  }

  async function fetchCacheStats() {
    try {
      const res = await fetch(CACHE_STATS_URL);
      if (res.ok) {
        const data = await res.json();
        setCacheStats(data);
      }
    } catch {
      // Ignore if backend is offline
    }
  }

  async function handleClearCache() {
    if (clearingCache) return;
    setClearingCache(true);
    try {
      const res = await fetch(`${CACHE_CLEAR_URL}?target=all`, {
        method: "POST",
      });
      if (res.ok) {
        const data = await res.json();
        setCacheStats(data.stats || null);
      }
    } catch {
      // Ignore network error
    } finally {
      setClearingCache(false);
    }
  }

  // Automatically scroll to the latest message
  useEffect(() => {
    bottomRef.current?.scrollIntoView({
      behavior: "smooth",
    });
  }, [messages, loading]);

  // =====================================================
  // SEND QUESTION TO FASTAPI
  // =====================================================

  async function sendQuestion(value, options = {}) {
    const text = value.trim();

    if (!text || loading) return;

    const effectiveUseCache =
      options.bypassCache === true ? false : useCache;
    const sourceTypesPayload =
      selectedSourceTypes.length > 0 ? selectedSourceTypes : null;

    const historyPayload = messages
      .filter((msg) => !msg.error && msg.content)
      .slice(-10)
      .map((msg) => ({
        role: msg.role,
        content: msg.content,
      }));

    setQuestion("");
    setActiveSource(null);
    setSelectedMsgIndex(null);
    setExpandedSource(false);
    setStreamStatus("Connecting...");

    const userMsg = {
      role: "user",
      content: text,
    };
    const baseMessages = [...messages, userMsg];
    setMessages(baseMessages);
    setLoading(true);

    try {
      const response = await fetch(API_STREAM_URL, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          question: text,
          history: historyPayload,
          use_cache: effectiveUseCache,
          source_types: sourceTypesPayload,
        }),
      });

      if (!response.ok || !response.body) {
        let errDetail = "Something went wrong. Please try again.";
        try {
          const errJson = await response.json();
          errDetail = errJson.detail || errDetail;
        } catch {
          // Ignore JSON parse error
        }
        throw new Error(errDetail);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let streamedText = "";
      let finalPayload = null;
      let streamingMsgAdded = false;

      const upsertStreamingAssistant = (contentText) => {
        setMessages((prev) => {
          const copy = [...prev];
          if (!streamingMsgAdded) {
            streamingMsgAdded = true;
            return [
              ...copy,
              {
                role: "assistant",
                content: contentText,
                citations: [],
                sources: [],
                streaming: true,
                error: false,
              },
            ];
          }
          copy[copy.length - 1] = {
            ...copy[copy.length - 1],
            content: contentText,
          };
          return copy;
        });
      };

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const events = buffer.split("\n\n");
        buffer = events.pop() || "";

        for (const rawEvent of events) {
          const line = rawEvent
            .split("\n")
            .find((l) => l.startsWith("data: "));
          if (!line) continue;
          const evt = JSON.parse(line.slice(6));

          if (evt.type === "status") {
            setStreamStatus(evt.message || "Investigating...");
          } else if (evt.type === "token") {
            streamedText += evt.text || "";
            upsertStreamingAssistant(streamedText);
          } else if (evt.type === "complete") {
            finalPayload = evt.payload;
          } else if (evt.type === "error") {
            throw new Error(evt.message || "Streaming error.");
          }
        }
      }

      if (!finalPayload) {
        throw new Error("Stream ended without a final response.");
      }

      const finalAssistantMsg = {
        role: "assistant",
        content: finalPayload.answer,
        citations: finalPayload.citations || [],
        sources: finalPayload.sources || [],
        documentResults: finalPayload.document_results ?? 0,
        sqlResults: finalPayload.sql_results ?? 0,
        sqlError: finalPayload.sql_error ?? null,
        grounding: finalPayload.grounding ?? null,
        cacheStatus: finalPayload.cache_status ?? "miss",
        matchedCachedQuestion: finalPayload.matched_cached_question ?? null,
        latencyMs: finalPayload.latency_ms ?? null,
        suggestedFollowups: finalPayload.suggested_followups ?? [],
        sourceQuestion: text,
        streaming: false,
        error: false,
      };

      const completedMessages = [...baseMessages, finalAssistantMsg];
      setMessages(completedMessages);
      fetchCacheStats();
      persistSession(completedMessages, text);
    } catch (error) {
      setMessages([
        ...baseMessages,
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
      setStreamStatus("");
      inputRef.current?.focus();
    }
  }

  function handleSubmit(event) {
    event.preventDefault();
    sendQuestion(question);
  }

  function startNewChat() {
    setMessages([]);
    setQuestion("");
    setActiveSource(null);
    setSelectedMsgIndex(null);
    setExpandedSource(false);
    setActiveSessionId(null);

    setTimeout(() => {
      inputRef.current?.focus();
    }, 50);
  }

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

  function exportReport(message, index) {
    const prevUser =
      index > 0 && messages[index - 1]?.role === "user"
        ? messages[index - 1].content
        : "Investigation Query";

    const sourcesSection = (message.sources || [])
      .map(
        (s) =>
          `### ${s.citation} (${s.source_type.toUpperCase()})\n**Title:** ${s.title}\n\n\`\`\`\n${s.content}\n\`\`\``,
      )
      .join("\n\n");

    const markdown = [
      "# OnlyRags Investigation Report",
      "",
      `**Generated:** ${new Date().toISOString()}`,
      `**Document chunks inspected:** ${message.documentResults ?? 0}`,
      `**SQL records retrieved:** ${message.sqlResults ?? 0}`,
      `**Unique cited sources:** ${message.sources?.length ?? 0}`,
      "",
      "## Question",
      prevUser,
      "",
      "## Grounded Answer",
      message.content,
      "",
      "## Cited Evidence",
      sourcesSection || "_No cited sources._",
    ].join("\n");

    const blob = new Blob([markdown], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `onlyrags-report-${Date.now()}.md`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  function openSource(source, msgIndex = null) {
    setActiveSource(source);
    if (msgIndex !== null) {
      setSelectedMsgIndex(msgIndex);
    }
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
          <button
            type="button"
            className="cache-status-pill"
            onClick={() => {
              fetchSessions();
              fetchBookmarks();
              setShowSessionsDrawer((prev) => !prev);
            }}
            title="Saved investigations and bookmarked evidence"
          >
            <History size={14} />
            <span>
              Saved ({sessions.length})
              {bookmarks.length > 0 ? ` · ★ ${bookmarks.length}` : ""}
            </span>
          </button>

          <div className="cache-menu-wrap">
            <button
              type="button"
              className={`cache-status-pill ${useCache ? "enabled" : "disabled"}`}
              onClick={() => {
                fetchCacheStats();
                setShowCachePanel((prev) => !prev);
              }}
              title="Inspect embedding & query cache metrics"
            >
              <Zap size={14} />
              <span>
                Cache {useCache ? "On" : "Off"}
                {cacheStats?.query_cache?.hits
                  ? ` · ${cacheStats.query_cache.hits} hit${cacheStats.query_cache.hits === 1 ? "" : "s"}`
                  : ""}
              </span>
            </button>

            {showCachePanel && (
              <div className="cache-popover">
                <div className="cache-popover-header">
                  <strong>Cache &amp; Performance</strong>
                  <button
                    type="button"
                    className={`cache-toggle-btn ${useCache ? "on" : "off"}`}
                    onClick={() => setUseCache((prev) => !prev)}
                  >
                    {useCache ? "Enabled" : "Bypassed"}
                  </button>
                </div>

                {cacheStats ? (
                  <div className="cache-stats-grid">
                    <div className="cache-stat-card">
                      <span className="cache-stat-label">Embedding Cache</span>
                      <span className="cache-stat-value">
                        {cacheStats.embedding_cache.l1_entries} L1 /{" "}
                        {cacheStats.embedding_cache.l2_entries} L2
                      </span>
                      <span className="cache-stat-sub">
                        {cacheStats.embedding_cache.hits} hits (
                        {cacheStats.embedding_cache.hit_rate_pct}%)
                      </span>
                    </div>

                    <div className="cache-stat-card">
                      <span className="cache-stat-label">Query Cache</span>
                      <span className="cache-stat-value">
                        {cacheStats.query_cache.entries} entries
                      </span>
                      <span className="cache-stat-sub">
                        {cacheStats.query_cache.exact_hits} exact ·{" "}
                        {cacheStats.query_cache.semantic_hits} semantic
                      </span>
                    </div>

                    <div className="cache-stat-card">
                      <span className="cache-stat-label">LLM Calls Saved</span>
                      <span className="cache-stat-value">
                        {cacheStats.telemetry.llm_calls_saved}
                      </span>
                      <span className="cache-stat-sub">
                        Avg {cacheStats.telemetry.avg_latency_ms}ms
                      </span>
                    </div>
                  </div>
                ) : (
                  <p className="cache-empty-note">
                    Connect to backend to view live cache metrics.
                  </p>
                )}

                <div className="cache-popover-footer">
                  <button
                    type="button"
                    className="cache-clear-btn"
                    onClick={handleClearCache}
                    disabled={clearingCache}
                  >
                    <Trash2 size={13} />
                    {clearingCache ? "Clearing..." : "Clear All Caches"}
                  </button>
                </div>
              </div>
            )}
          </div>

          <span className={`workspace-label ${health.status}`}>
            <span className={`status-dot ${health.status}`} />
            {health.status === "online" && health.chromaVectors !== null
              ? `${health.chromaVectors.toLocaleString()} vectors${health.sqliteReady ? " • SQLite ready" : ""}`
              : health.status === "offline"
                ? "Backend offline"
                : "AI Investigation Assistant"}
          </span>

          {started && (
            <button className="new-chat-button" onClick={startNewChat}>
              <Plus size={17} />
              <span>New chat</span>
            </button>
          )}
        </div>
      </header>

      {showSessionsDrawer && (
        <div className="sessions-drawer">
          <div className="sessions-drawer-header">
            <strong>Saved Investigations &amp; Bookmarks</strong>
            <button
              type="button"
              className="source-icon-btn"
              onClick={() => setShowSessionsDrawer(false)}
            >
              <X size={14} />
            </button>
          </div>

          <div className="sessions-drawer-section">
            <div className="sessions-section-label">Recent Sessions</div>
            {sessions.length === 0 ? (
              <p className="cache-empty-note">No saved investigations yet.</p>
            ) : (
              <div className="sessions-list">
                {sessions.map((s) => (
                  <div
                    key={s.session_id}
                    className={`session-row ${activeSessionId === s.session_id ? "active" : ""}`}
                    onClick={() => loadSession(s.session_id)}
                  >
                    <div className="session-row-info">
                      <strong>{s.title}</strong>
                      <small>{s.message_count} messages</small>
                    </div>
                    <button
                      type="button"
                      className="session-delete-btn"
                      onClick={(e) => removeSession(s.session_id, e)}
                      title="Delete session"
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="sessions-drawer-section">
            <div className="sessions-section-label">Bookmarked Evidence</div>
            {bookmarks.length === 0 ? (
              <p className="cache-empty-note">No bookmarked citations yet.</p>
            ) : (
              <div className="sessions-list">
                {bookmarks.map((b) => (
                  <div key={b.citation} className="bookmark-row">
                    <div>
                      <strong>{b.citation}</strong>
                      <small>{b.title}</small>
                    </div>
                    <button
                      type="button"
                      className="session-delete-btn"
                      onClick={() => toggleBookmark(b)}
                      title="Remove bookmark"
                    >
                      <X size={13} />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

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
                              <span
                                className={`answer-tag ${
                                  message.grounding &&
                                  message.grounding.total_claims > 0 &&
                                  message.grounding.score_pct < 90
                                    ? "partial-grounding"
                                    : ""
                                }`}
                                title={
                                  message.grounding?.unverified_claims?.length
                                    ? `Unmatched claims: ${message.grounding.unverified_claims.join(", ")}`
                                    : "All entity IDs and numeric claims verified against retrieved evidence"
                                }
                              >
                                <ShieldCheck size={13} />
                                {message.grounding &&
                                message.grounding.total_claims > 0
                                  ? `Verified Grounding • ${message.grounding.score_pct}% (${message.grounding.verified_claims}/${message.grounding.total_claims})`
                                  : "Evidence-based"}
                              </span>
                            )}
                          </div>

                          <div className="answer-content">
                            <ReactMarkdown
                              components={{
                                p: ({ children }) => (
                                  <p>
                                    {decorateChildren(
                                      children,
                                      message.sources,
                                      activeSource?.citation,
                                      (src) => openSource(src, index),
                                    )}
                                  </p>
                                ),
                                li: ({ children }) => (
                                  <li>
                                    {decorateChildren(
                                      children,
                                      message.sources,
                                      activeSource?.citation,
                                      (src) => openSource(src, index),
                                    )}
                                  </li>
                                ),
                              }}
                            >
                              {message.content}
                            </ReactMarkdown>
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

                                {message.latencyMs && (
                                  <span
                                    className={`latency-badge ${
                                      message.cacheStatus === "exact_hit" ||
                                      message.cacheStatus === "semantic_hit"
                                        ? "cache-hit"
                                        : ""
                                    }`}
                                    title={
                                      message.matchedCachedQuestion
                                        ? `Matched: "${message.matchedCachedQuestion}"`
                                        : `Retrieval: ${message.latencyMs.retrieval_ms}ms · SQL: ${message.latencyMs.sql_ms}ms · LLM: ${message.latencyMs.llm_ms}ms`
                                    }
                                  >
                                    {message.cacheStatus === "exact_hit" ? (
                                      <>
                                        <Zap size={13} />
                                        Exact Cache · {message.latencyMs.total_ms}ms
                                      </>
                                    ) : message.cacheStatus === "semantic_hit" ? (
                                      <>
                                        <Zap size={13} />
                                        Semantic Cache · {message.latencyMs.total_ms}ms
                                      </>
                                    ) : (
                                      <>
                                        <Clock size={13} />
                                        {(message.latencyMs.total_ms / 1000).toFixed(1)}s
                                      </>
                                    )}
                                  </span>
                                )}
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
                                              source.citation &&
                                            displayedMsgIndex === index
                                              ? "active-chip"
                                              : ""
                                          }`}
                                          onClick={() =>
                                            openSource(source, index)
                                          }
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

                              {message.suggestedFollowups?.length > 0 && (
                                <div className="followup-chips">
                                  <span className="inline-citations-title">
                                    Suggested follow-ups
                                  </span>
                                  <div className="followup-chips-list">
                                    {message.suggestedFollowups.map(
                                      (followup, fIdx) => (
                                        <button
                                          key={`followup-${index}-${fIdx}`}
                                          type="button"
                                          className="followup-chip"
                                          onClick={() => sendQuestion(followup)}
                                          disabled={loading}
                                        >
                                          {followup}
                                        </button>
                                      ),
                                    )}
                                  </div>
                                </div>
                              )}
                            </>
                          )}

                          <div className="answer-actions">
                            {!message.error && message.sourceQuestion && (
                              <button
                                onClick={() =>
                                  sendQuestion(message.sourceQuestion, {
                                    bypassCache: true,
                                  })
                                }
                                disabled={loading}
                                title="Re-run investigation bypassing cache"
                              >
                                <RefreshCw size={15} />
                                Fresh run
                              </button>
                            )}

                            {!message.error && (
                              <button
                                onClick={() => exportReport(message, index)}
                                title="Export Markdown report"
                              >
                                <Download size={15} />
                                Export report
                              </button>
                            )}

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
                      <span>{streamStatus || "Investigating across database, docs & logs..."}</span>
                    </div>
                  </div>
                )}

                <div ref={bottomRef} />
              </div>

              {/* Source-type filters */}
              <div className="source-filter-bar">
                <span className="source-filter-label">
                  <Filter size={12} />
                  Scope:
                </span>
                <button
                  type="button"
                  className={`source-filter-pill ${selectedSourceTypes.length === 0 ? "active" : ""}`}
                  onClick={() => setSelectedSourceTypes([])}
                >
                  All
                </button>
                {SOURCE_FILTER_OPTIONS.map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    className={`source-filter-pill ${selectedSourceTypes.includes(opt.id) ? "active" : ""}`}
                    onClick={() => toggleSourceFilter(opt.id)}
                  >
                    {opt.label}
                  </button>
                ))}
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

                <div className="sources-heading-text">
                  <h3>Evidence & sources</h3>
                  <p>
                    {displayedMsgIndex !== latestAnswerIndex &&
                    displayedAnswer
                      ? `Viewing turn #${Math.floor(displayedMsgIndex / 2) + 1}`
                      : "References from the latest answer"}
                  </p>
                </div>

                {displayedMsgIndex !== latestAnswerIndex && latestAnswer && (
                  <button
                    className="jump-latest-btn"
                    onClick={() => {
                      setSelectedMsgIndex(null);
                      setActiveSource(null);
                    }}
                  >
                    Latest
                  </button>
                )}
              </div>

              {displayedAnswer ? (
                <>
                  {/* Source statistics */}
                  <div className="source-stats">
                    <div className="source-stat purple-stat">
                      <FileText size={17} />

                      <div>
                        <strong>{displayedAnswer.documentResults ?? 0}</strong>
                        <span>Document chunks</span>
                      </div>
                    </div>

                    <div className="source-stat blue-stat">
                      <Database size={17} />

                      <div>
                        <strong>{displayedAnswer.sqlResults ?? 0}</strong>
                        <span>SQL records</span>
                      </div>
                    </div>
                  </div>

                  {/* Source list heading + Timeline toggle */}
                  <div className="evidence-tabs">
                    <button
                      type="button"
                      className={`evidence-tab-btn ${evidenceTab === "sources" ? "active" : ""}`}
                      onClick={() => setEvidenceTab("sources")}
                    >
                      Sources ({displayedAnswer.sources?.length ?? 0})
                    </button>
                    <button
                      type="button"
                      className={`evidence-tab-btn ${evidenceTab === "timeline" ? "active" : ""}`}
                      onClick={() => setEvidenceTab("timeline")}
                    >
                      Timeline &amp; Entities
                    </button>
                  </div>

                  {evidenceTab === "timeline" ? (
                    <EntityTimeline
                      sources={displayedAnswer.sources || []}
                      onOpenSource={(src) => {
                        setEvidenceTab("sources");
                        openSource(src, displayedMsgIndex);
                      }}
                    />
                  ) : (
                    <>
                  {/* Actual sources */}
                  {displayedAnswer.sources?.length > 0 ? (
                    <div className="sources-list">
                      {displayedAnswer.sources.map((source, index) => {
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
                            onClick={() =>
                              openSource(source, displayedMsgIndex)
                            }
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
                            className={`source-icon-btn ${bookmarks.some((b) => b.citation === activeSource.citation) ? "bookmarked" : ""}`}
                            onClick={() => toggleBookmark(activeSource)}
                            title="Bookmark this evidence"
                          >
                            <Bookmark size={13} />
                            <span>
                              {bookmarks.some((b) => b.citation === activeSource.citation)
                                ? "Saved"
                                : "Save"}
                            </span>
                          </button>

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

                      <StructuredSourcePreview source={activeSource} />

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
