"use client";

import React, { useState, useEffect } from "react";
import Header from "@/components/Header";
import { api } from "@/lib/api";
import {
  Ticket,
  TicketStats,
  TicketPriority,
  TicketStatus,
  TicketCategory,
} from "@/types/crm";
import {
  LifeBuoy,
  Plus,
  AlertTriangle,
  Clock,
  CheckCircle2,
  Filter,
  Search,
  MessageSquare,
  Sparkles,
  UserCheck,
  Send,
  ShieldAlert,
  ChevronRight,
  RefreshCw,
  Tag,
  ArrowUpRight,
  SlidersHorizontal,
  Flame,
  Check,
} from "lucide-react";

export default function TicketsPage() {
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [stats, setStats] = useState<TicketStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState(() => {
    if (typeof window !== "undefined") {
      return new URLSearchParams(window.location.search).get("search") || "";
    }
    return "";
  });
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [priorityFilter, setPriorityFilter] = useState<string>("all");
  const [selectedTicket, setSelectedTicket] = useState<Ticket | null>(null);

  // New Ticket Modal
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newDesc, setNewDesc] = useState("");
  const [newPriority, setNewPriority] = useState<TicketPriority>("medium");
  const [newCategory, setNewCategory] = useState<TicketCategory>("general");
  const [newReporterName, setNewReporterName] = useState("");
  const [newReporterEmail, setNewReporterEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);

  // Message reply in drawer
  const [replyText, setReplyText] = useState("");
  const [isInternalNote, setIsInternalNote] = useState(false);
  const [sendingReply, setSendingReply] = useState(false);
  const [triagingAI, setTriagingAI] = useState(false);

  const loadData = async () => {
    try {
      setLoading(true);
      const [ticketsData, statsData] = await Promise.all([
        api.getTickets(),
        api.getTicketStats().catch(() => null),
      ]);
      setTickets(ticketsData);
      if (statsData) setStats(statsData);
      if (selectedTicket) {
        const refreshed = ticketsData.find((t) => t.id === selectedTicket.id);
        if (refreshed) setSelectedTicket(refreshed);
      }
    } catch (err) {
      console.error("Failed to load tickets:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleCreateTicket = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim()) return;
    try {
      setSubmitting(true);
      const created = await api.createTicket({
        title: newTitle,
        description: newDesc,
        priority: newPriority,
        category: newCategory,
        reporter_name: newReporterName || "Internal User",
        reporter_email: newReporterEmail || "support@neuronforce.ai",
        ai_triage: true,
      });
      setIsCreateOpen(false);
      setNewTitle("");
      setNewDesc("");
      await loadData();
      setSelectedTicket(created);
    } catch (err) {
      console.error("Failed to create ticket:", err);
    } finally {
      setSubmitting(false);
    }
  };

  const handleSendReply = async () => {
    if (!selectedTicket || !replyText.trim()) return;
    try {
      setSendingReply(true);
      await api.addTicketMessage(selectedTicket.id, {
        body: replyText,
        author_name: "Alex Rivera (RevOps Lead)",
        author_email: "alex.rivera@neuronforce.ai",
        is_internal: isInternalNote,
      });
      setReplyText("");
      const updated = await api.getTicket(selectedTicket.id);
      setSelectedTicket(updated);
      setTickets((prev) =>
        prev.map((t) => (t.id === updated.id ? updated : t)),
      );
    } catch (err) {
      console.error("Failed to send reply:", err);
    } finally {
      setSendingReply(false);
    }
  };

  const handleUpdateStatus = async (status: TicketStatus) => {
    if (!selectedTicket) return;
    try {
      const updated = await api.updateTicket(selectedTicket.id, { status });
      setSelectedTicket(updated);
      setTickets((prev) =>
        prev.map((t) => (t.id === updated.id ? updated : t)),
      );
      loadData();
    } catch (err) {
      console.error("Failed to update status:", err);
    }
  };

  const handleRunAITriage = async () => {
    if (!selectedTicket) return;
    try {
      setTriagingAI(true);
      const res = await api.runTicketAITriage(selectedTicket.id);
      const updated = await api.getTicket(selectedTicket.id);
      setSelectedTicket(updated);
      setTickets((prev) =>
        prev.map((t) => (t.id === updated.id ? updated : t)),
      );
    } catch (err) {
      console.error("AI triage failed:", err);
    } finally {
      setTriagingAI(false);
    }
  };

  const filteredTickets = tickets.filter((t) => {
    const matchesSearch =
      t.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
      t.ticket_number.toLowerCase().includes(searchQuery.toLowerCase()) ||
      (t.reporter_name &&
        t.reporter_name.toLowerCase().includes(searchQuery.toLowerCase()));
    const matchesStatus = statusFilter === "all" || t.status === statusFilter;
    const matchesPriority =
      priorityFilter === "all" || t.priority === priorityFilter;
    return matchesSearch && matchesStatus && matchesPriority;
  });

  const getPriorityBadge = (p: TicketPriority) => {
    switch (p) {
      case "critical":
        return "bg-crit/10 text-crit border border-crit/30";
      case "high":
        return "bg-warn/10 text-warn border border-warn/30";
      case "medium":
        return "bg-accent/10 text-accent border border-accent/30";
      default:
        return "bg-fg-subtle/15 text-fg-muted border border-line";
    }
  };

  const getStatusBadge = (s: TicketStatus) => {
    switch (s) {
      case "open":
        return "bg-ok/10 text-ok border border-ok/30";
      case "in_progress":
        return "bg-info/10 text-info border border-info/30";
      case "resolved":
        return "bg-info/10 text-info border border-info/30";
      case "closed":
        return "bg-fg-subtle/15 text-fg-muted border border-line";
      default:
        return "bg-accent/10 text-accent border border-accent/30";
    }
  };

  return (
    <div className="flex-1 flex flex-col min-h-screen overflow-x-hidden">
      <Header title="Service cases" subtitle="Support queue and SLA status" />

      <main className="flex-1 p-6 max-w-7xl w-full mx-auto space-y-6">
        {/* Page Top Banner */}
        <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4 pb-2 border-b border-line">
          <div>
            <div className="flex items-center gap-2">
              <span className="p-1.5 rounded-lg bg-accent/10 text-accent border border-accent/30">
                <LifeBuoy className="w-5 h-5" />
              </span>
              <h1 className="text-2xl font-bold text-fg tracking-tight">
                Service Cloud{" "}
                <span className="text-accent font-normal">
                  / Cases & SLAs
                </span>
              </h1>
            </div>
            <p className="text-xs text-fg-muted mt-1">
              Autonomous customer service case management, real-time SLA breach
              timers, and Gemini-powered triage.
            </p>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={loadData}
              disabled={loading}
              className="p-2 rounded-xl bg-surface-2 hover:bg-surface-2 text-fg-muted hover:text-fg transition-all border border-line"
              title="Refresh tickets"
            >
              <RefreshCw
                className={`w-4 h-4 ${loading ? "animate-spin" : ""}`}
              />
            </button>

            <button
              onClick={() => setIsCreateOpen(true)}
              className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-accent hover:bg-accent-hover text-accent-fg font-medium text-sm transition-all shadow-lg "
            >
              <Plus className="w-4 h-4" />
              <span>New Support Case</span>
            </button>
          </div>
        </div>

        {/* Top KPI Metrics Cards */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <div className="p-4 rounded-xl bg-surface-2 border border-line backdrop-blur-xl">
            <div className="flex items-center justify-between text-fg-muted text-xs">
              <span>Total Active Cases</span>
              <LifeBuoy className="w-4 h-4 text-accent" />
            </div>
            <div className="text-2xl font-bold text-fg mt-2">
              {stats?.total ?? tickets.length}
            </div>
            <div className="text-[11px] text-ok mt-1 flex items-center gap-1">
              <span>{stats?.open ?? 0} open</span> •{" "}
              <span>{stats?.in_progress ?? 0} in progress</span>
            </div>
          </div>

          <div className="p-4 rounded-xl bg-surface-2 border border-line backdrop-blur-xl">
            <div className="flex items-center justify-between text-fg-muted text-xs">
              <span>Critical Incidents</span>
              <Flame className="w-4 h-4 text-crit animate-pulse" />
            </div>
            <div className="text-2xl font-bold text-crit mt-2">
              {stats?.critical ??
                tickets.filter((t) => t.priority === "critical").length}
            </div>
            <div className="text-[11px] text-fg-muted mt-1">
              1-hour SLA target
            </div>
          </div>

          <div className="p-4 rounded-xl bg-surface-2 border border-line backdrop-blur-xl">
            <div className="flex items-center justify-between text-fg-muted text-xs">
              <span>SLA Breached / At Risk</span>
              <Clock className="w-4 h-4 text-warn" />
            </div>
            <div className="text-2xl font-bold text-warn mt-2">
              {stats?.sla_breached ??
                tickets.filter((t) => t.sla_breached).length}
            </div>
            <div className="text-[11px] text-fg-muted mt-1">
              Requires immediate action
            </div>
          </div>

          <div className="p-4 rounded-xl bg-surface-2 border border-line backdrop-blur-xl">
            <div className="flex items-center justify-between text-fg-muted text-xs">
              <span>Resolution Rate</span>
              <CheckCircle2 className="w-4 h-4 text-info" />
            </div>
            <div className="text-2xl font-bold text-info mt-2">
              {stats?.resolution_rate ?? 0}%
            </div>
            <div className="text-[11px] text-fg-muted mt-1">
              {stats?.resolved ?? 0} cases resolved
            </div>
          </div>
        </div>

        {/* Filter & Search Bar */}
        <div className="p-3 rounded-xl bg-surface-2 border border-line flex flex-col md:flex-row items-center justify-between gap-3">
          <div className="relative w-full md:w-80">
            <Search className="w-4 h-4 text-fg-muted absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search by title, TKT-ID, or reporter..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-3 py-2 rounded-xl bg-surface-2 border border-line text-xs text-fg placeholder:text-fg-subtle focus:outline-none focus:border-accent transition-all"
            />
          </div>

          <div className="flex items-center gap-2 w-full md:w-auto overflow-x-auto pb-1 md:pb-0">
            {/* Status pills */}
            {(["all", "open", "in_progress", "resolved"] as const).map((s) => (
              <button
                key={s}
                onClick={() => setStatusFilter(s)}
                className={`px-3 py-1.5 rounded-xl text-xs font-medium capitalize transition-all whitespace-nowrap ${
                  statusFilter === s
                    ? "bg-accent text-accent-fg"
                    : "bg-surface-2 text-fg-muted hover:text-fg hover:bg-surface-2"
                }`}
              >
                {s.replace("_", " ")}
              </button>
            ))}

            <div className="h-4 w-px bg-surface-2 mx-1 hidden md:block" />

            {/* Priority pills */}
            {(["all", "critical", "high", "medium", "low"] as const).map(
              (p) => (
                <button
                  key={p}
                  onClick={() => setPriorityFilter(p)}
                  className={`px-3 py-1.5 rounded-xl text-xs font-medium capitalize transition-all whitespace-nowrap ${
                    priorityFilter === p
                      ? "bg-accent-soft text-accent font-semibold"
                      : "bg-surface-2 text-fg-muted hover:text-fg hover:bg-surface-2"
                  }`}
                >
                  {p}
                </button>
              ),
            )}
          </div>
        </div>

        {/* Tickets Grid / List */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Main Tickets List (2 cols) */}
          <div className="lg:col-span-2 space-y-3">
            {loading ? (
              <div className="p-12 text-center text-fg-subtle text-sm">
                <RefreshCw className="w-6 h-6 animate-spin mx-auto mb-2 text-accent" />
                Loading service cases...
              </div>
            ) : filteredTickets.length === 0 ? (
              <div className="p-12 text-center rounded-xl bg-surface-2 border border-line text-fg-muted text-sm">
                No tickets match the selected filters.
              </div>
            ) : (
              filteredTickets.map((ticket) => {
                const isSelected = selectedTicket?.id === ticket.id;
                return (
                  <div
                    key={ticket.id}
                    onClick={() => setSelectedTicket(ticket)}
                    className={`p-4 rounded-xl border transition-all cursor-pointer backdrop-blur-xl group ${
                      isSelected
                        ? "bg-accent/10 border-accent/30 shadow-lg "
                        : "bg-surface-2 border-line hover:border-line hover:bg-surface-2"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs font-bold text-accent">
                            {ticket.ticket_number}
                          </span>
                          <span
                            className={`text-[10px] capitalize font-bold px-2 py-0.5 rounded-full ${getPriorityBadge(ticket.priority)}`}
                          >
                            {ticket.priority}
                          </span>
                          <span
                            className={`text-[10px] capitalize font-bold px-2 py-0.5 rounded-full ${getStatusBadge(ticket.status)}`}
                          >
                            {ticket.status.replace("_", " ")}
                          </span>
                          <span className="text-[10px] text-fg-muted bg-surface-2 px-2 py-0.5 rounded-full capitalize">
                            {ticket.category}
                          </span>
                        </div>

                        <h3 className="text-sm font-semibold text-fg group-hover:text-accent transition-colors">
                          {ticket.title}
                        </h3>

                        {ticket.description && (
                          <p className="text-xs text-fg-muted line-clamp-1">
                            {ticket.description}
                          </p>
                        )}
                      </div>

                      <ChevronRight
                        className={`w-4 h-4 text-fg-subtle transition-transform ${isSelected ? "translate-x-1 text-accent" : ""}`}
                      />
                    </div>

                    <div className="mt-3 pt-3 border-t border-line flex items-center justify-between text-xs text-fg-muted">
                      <div className="flex items-center gap-3">
                        <span className="flex items-center gap-1">
                          <UserCheck className="w-3.5 h-3.5 text-fg-subtle" />
                          {ticket.assigned_to || "Unassigned"}
                        </span>
                        <span>•</span>
                        <span>
                          {ticket.reporter_name ||
                            ticket.reporter_email ||
                            "Direct"}
                        </span>
                      </div>

                      <div className="flex items-center gap-3">
                        {ticket.sla_breached ? (
                          <span className="text-crit font-medium flex items-center gap-1 text-[11px]">
                            <ShieldAlert className="w-3.5 h-3.5" />
                            SLA Breached
                          </span>
                        ) : ticket.sla_due_at ? (
                          <span className="text-fg-muted flex items-center gap-1 text-[11px]">
                            <Clock className="w-3.5 h-3.5 text-fg-subtle" />
                            SLA due soon
                          </span>
                        ) : null}

                        <span className="flex items-center gap-1 text-[11px] text-fg-subtle">
                          <MessageSquare className="w-3 h-3" />
                          {ticket.messages?.length || 0}
                        </span>
                      </div>
                    </div>
                  </div>
                );
              })
            )}
          </div>

          {/* Right Column: Ticket Inspector / Copilot Drawer (1 col) */}
          <div className="lg:col-span-1">
            {selectedTicket ? (
              <div className="p-5 rounded-xl bg-surface-2 border border-line backdrop-blur-2xl space-y-5 sticky top-20">
                <div className="flex items-center justify-between pb-3 border-b border-line">
                  <div>
                    <span className="font-mono text-xs text-accent font-bold">
                      {selectedTicket.ticket_number}
                    </span>
                    <h2 className="text-sm font-bold text-fg mt-0.5">
                      {selectedTicket.title}
                    </h2>
                  </div>

                  <div className="flex items-center gap-1">
                    <button
                      onClick={handleRunAITriage}
                      disabled={triagingAI}
                      className="p-1.5 rounded-lg bg-info/10 text-info hover:bg-info/10 border border-info/30 transition-all text-xs flex items-center gap-1"
                      title="Run Gemini AI Triage"
                    >
                      <Sparkles
                        className={`w-3.5 h-3.5 ${triagingAI ? "animate-spin" : ""}`}
                      />
                      <span className="text-[10px] font-semibold">Triage</span>
                    </button>
                  </div>
                </div>

                {/* Status Switcher */}
                <div className="space-y-1.5">
                  <span className="text-[11px] capitalize text-fg-muted font-semibold">
                    Case Lifecycle Status
                  </span>
                  <div className="grid grid-cols-4 gap-1">
                    {(
                      [
                        "open",
                        "in_progress",
                        "resolved",
                        "closed",
                      ] as TicketStatus[]
                    ).map((st) => (
                      <button
                        key={st}
                        onClick={() => handleUpdateStatus(st)}
                        className={`py-1.5 px-1 rounded-lg text-[10px] font-bold capitalize transition-all ${
                          selectedTicket.status === st
                            ? "bg-accent text-accent-fg shadow-md"
                            : "bg-surface-2 text-fg-muted hover:text-fg hover:bg-surface-2"
                        }`}
                      >
                        {st.replace("_", " ")}
                      </button>
                    ))}
                  </div>
                </div>

                {/* AI Copilot Triage Box */}
                {selectedTicket.ai_triage &&
                  Object.keys(selectedTicket.ai_triage).length > 0 && (
                    <div className="p-3.5 rounded-xl bg-surface-2 border border-accent/30 space-y-2">
                      <div className="flex items-center justify-between text-xs">
                        <div className="flex items-center gap-1.5 text-info font-semibold">
                          <Sparkles className="w-3.5 h-3.5" />
                          <span>Agentforce AI Triage</span>
                        </div>
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-info/10 text-info font-mono">
                          Urgency: {selectedTicket.ai_triage.urgency_score ?? 7}
                          /10
                        </span>
                      </div>

                      <div className="text-[11px] text-fg-muted space-y-1">
                        <p>
                          <strong className="text-fg-muted">Sentiment:</strong>{" "}
                          <span className="capitalize">
                            {selectedTicket.ai_triage.sentiment ||
                              selectedTicket.sentiment ||
                              "Neutral"}
                          </span>
                        </p>
                        {selectedTicket.ai_triage
                          .estimated_resolution_hours && (
                          <p>
                            <strong className="text-fg-muted">
                              Est. Resolution:
                            </strong>{" "}
                            {
                              selectedTicket.ai_triage
                                .estimated_resolution_hours
                            }{" "}
                            hours
                          </p>
                        )}
                      </div>

                      {selectedTicket.ai_suggested_response && (
                        <div className="pt-2 border-t border-accent/30">
                          <div className="flex items-center justify-between text-[10px] text-accent mb-1">
                            <span>Suggested Fast-Response:</span>
                            <button
                              onClick={() =>
                                setReplyText(
                                  selectedTicket.ai_suggested_response || "",
                                )
                              }
                              className="text-info hover:text-info underline"
                            >
                              Use Draft
                            </button>
                          </div>
                          <p className="text-[11px] text-fg-muted italic bg-surface-2 p-2 rounded-lg border border-line">
                            "{selectedTicket.ai_suggested_response}"
                          </p>
                        </div>
                      )}
                    </div>
                  )}

                {/* Thread Messages */}
                <div className="space-y-2">
                  <div className="flex items-center justify-between text-[11px] capitalize text-fg-muted font-semibold">
                    <span>Conversation & Notes</span>
                    <span className="text-[10px] text-fg-subtle font-normal">
                      {selectedTicket.messages?.length || 0} items
                    </span>
                  </div>

                  <div className="max-h-60 overflow-y-auto space-y-2 pr-1">
                    {selectedTicket.messages &&
                    selectedTicket.messages.length > 0 ? (
                      selectedTicket.messages.map((m) => (
                        <div
                          key={m.id}
                          className={`p-2.5 rounded-xl text-xs space-y-1 ${
                            m.is_internal
                              ? "bg-warn/10 border border-warn/30 text-warn"
                              : m.is_ai_generated
                                ? "bg-info/10 border border-info/30 text-info"
                                : "bg-surface-2 border border-line text-fg-muted"
                          }`}
                        >
                          <div className="flex items-center justify-between text-[10px] text-fg-muted">
                            <span className="font-semibold text-fg">
                              {m.author_name}
                              {m.is_internal && (
                                <span className="text-warn ml-1.5 font-normal">
                                  (Internal Note)
                                </span>
                              )}
                              {m.is_ai_generated && (
                                <span className="text-info ml-1.5 font-normal">
                                  (AI Generated)
                                </span>
                              )}
                            </span>
                            <span>
                              {new Date(m.created_at).toLocaleTimeString([], {
                                hour: "2-digit",
                                minute: "2-digit",
                              })}
                            </span>
                          </div>
                          <p className="text-[11px] leading-relaxed">
                            {m.body}
                          </p>
                        </div>
                      ))
                    ) : (
                      <div className="text-center p-4 text-xs text-fg-subtle">
                        No replies yet in this thread.
                      </div>
                    )}
                  </div>
                </div>

                {/* Reply Input Box */}
                <div className="space-y-2 pt-2 border-t border-line">
                  <div className="flex items-center justify-between text-xs">
                    <label className="text-[11px] text-fg-muted font-medium">
                      Add Message or Note
                    </label>
                    <button
                      type="button"
                      onClick={() => setIsInternalNote(!isInternalNote)}
                      className={`text-[10px] px-2 py-0.5 rounded-full transition-all ${
                        isInternalNote
                          ? "bg-warn/10 text-warn border border-warn/30"
                          : "bg-surface-2 text-fg-muted hover:text-fg"
                      }`}
                    >
                      {isInternalNote
                        ? "✓ Internal Note"
                        : "+ Mark as Internal"}
                    </button>
                  </div>

                  <textarea
                    rows={3}
                    placeholder={
                      isInternalNote
                        ? "Write an internal team note..."
                        : "Write customer response..."
                    }
                    value={replyText}
                    onChange={(e) => setReplyText(e.target.value)}
                    className="w-full p-2.5 rounded-xl bg-surface-2 border border-line text-xs text-fg placeholder:text-fg-subtle focus:outline-none focus:border-accent resize-none"
                  />

                  <div className="flex justify-end">
                    <button
                      onClick={handleSendReply}
                      disabled={sendingReply || !replyText.trim()}
                      className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-accent hover:bg-accent-hover disabled:opacity-50 text-accent-fg font-medium text-xs transition-all shadow-md "
                    >
                      <Send className="w-3 h-3" />
                      <span>
                        {sendingReply
                          ? "Sending..."
                          : isInternalNote
                            ? "Post Note"
                            : "Send Reply"}
                      </span>
                    </button>
                  </div>
                </div>
              </div>
            ) : (
              <div className="p-8 rounded-xl bg-surface-2 border border-line text-center text-fg-subtle text-xs">
                Select a ticket from the list to view live conversation threads,
                SLA timers, and AI Copilot triage.
              </div>
            )}
          </div>
        </div>

        {/* Create Ticket Modal */}
        {isCreateOpen && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-md">
            <div className="w-full max-w-lg rounded-xl bg-surface border border-line p-6 space-y-4 shadow-[var(--shadow-pop)]">
              <div className="flex items-center justify-between pb-2 border-b border-line">
                <div className="flex items-center gap-2">
                  <LifeBuoy className="w-5 h-5 text-accent" />
                  <h3 className="text-base font-bold text-fg">
                    Create New Support Case
                  </h3>
                </div>
                <button
                  onClick={() => setIsCreateOpen(false)}
                  className="text-fg-muted hover:text-fg text-xs p-1"
                >
                  ✕
                </button>
              </div>

              <form onSubmit={handleCreateTicket} className="space-y-4 text-xs">
                <div>
                  <label className="block text-fg-muted font-medium mb-1">
                    Case Subject *
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. Single Sign-On Okta metadata sync error"
                    value={newTitle}
                    onChange={(e) => setNewTitle(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-surface-2 border border-line text-fg placeholder:text-fg-subtle focus:outline-none focus:border-accent"
                  />
                </div>

                <div>
                  <label className="block text-fg-muted font-medium mb-1">
                    Description
                  </label>
                  <textarea
                    rows={3}
                    placeholder="Detailed symptoms, error codes, and customer impact..."
                    value={newDesc}
                    onChange={(e) => setNewDesc(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-surface-2 border border-line text-fg placeholder:text-fg-subtle focus:outline-none focus:border-accent resize-none"
                  />
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-fg-muted font-medium mb-1">
                      Priority
                    </label>
                    <select
                      value={newPriority}
                      onChange={(e) =>
                        setNewPriority(e.target.value as TicketPriority)
                      }
                      className="w-full px-3 py-2 rounded-xl bg-surface border border-line text-fg focus:outline-none focus:border-accent"
                    >
                      <option value="critical">Critical (1 hr SLA)</option>
                      <option value="high">High (4 hr SLA)</option>
                      <option value="medium">Medium (24 hr SLA)</option>
                      <option value="low">Low (72 hr SLA)</option>
                    </select>
                  </div>

                  <div>
                    <label className="block text-fg-muted font-medium mb-1">
                      Category
                    </label>
                    <select
                      value={newCategory}
                      onChange={(e) =>
                        setNewCategory(e.target.value as TicketCategory)
                      }
                      className="w-full px-3 py-2 rounded-xl bg-surface border border-line text-fg focus:outline-none focus:border-accent"
                    >
                      <option value="technical">Technical / API</option>
                      <option value="billing">Billing / Invoicing</option>
                      <option value="bug">Software Bug</option>
                      <option value="onboarding">Onboarding / SSO</option>
                      <option value="general">General Support</option>
                      <option value="feature_request">Feature Request</option>
                    </select>
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-fg-muted font-medium mb-1">
                      Reporter Name
                    </label>
                    <input
                      type="text"
                      placeholder="e.g. Sarah Chen"
                      value={newReporterName}
                      onChange={(e) => setNewReporterName(e.target.value)}
                      className="w-full px-3 py-2 rounded-xl bg-surface-2 border border-line text-fg placeholder:text-fg-subtle focus:outline-none focus:border-accent"
                    />
                  </div>

                  <div>
                    <label className="block text-fg-muted font-medium mb-1">
                      Reporter Email
                    </label>
                    <input
                      type="email"
                      placeholder="e.g. sarah.chen@techcorp.io"
                      value={newReporterEmail}
                      onChange={(e) => setNewReporterEmail(e.target.value)}
                      className="w-full px-3 py-2 rounded-xl bg-surface-2 border border-line text-fg placeholder:text-fg-subtle focus:outline-none focus:border-accent"
                    />
                  </div>
                </div>

                <div className="p-3 rounded-xl bg-accent/10 border border-accent/30 text-[11px] text-fg-muted flex items-center gap-2">
                  <Sparkles className="w-4 h-4 text-info shrink-0" />
                  <span>
                    Gemini AI Triage will automatically assign priority score
                    and draft a recommended response upon creation.
                  </span>
                </div>

                <div className="flex justify-end gap-2 pt-2 border-t border-line">
                  <button
                    type="button"
                    onClick={() => setIsCreateOpen(false)}
                    className="px-4 py-2 rounded-xl bg-surface-2 hover:bg-surface-2 text-fg-muted text-xs transition-all"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={submitting || !newTitle.trim()}
                    className="px-4 py-2 rounded-xl bg-accent hover:bg-accent-hover disabled:opacity-50 text-accent-fg font-medium text-xs transition-all shadow-lg "
                  >
                    {submitting ? "Creating..." : "Create Case"}
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
