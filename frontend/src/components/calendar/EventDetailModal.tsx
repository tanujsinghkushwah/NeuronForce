"use client";

import React from "react";
import { CalendarEvent } from "../../types/crm";
import {
  X,
  Clock,
  Video,
  MapPin,
  Users,
  Trash2,
  Calendar,
  ExternalLink,
  ShieldCheck,
} from "lucide-react";

interface EventDetailModalProps {
  event: CalendarEvent | null;
  onClose: () => void;
  onDelete: (id: number) => void;
}

export default function EventDetailModal({
  event,
  onClose,
  onDelete,
}: EventDetailModalProps) {
  if (!event) return null;

  const startDate = new Date(event.start_time);
  const endDate = new Date(event.end_time);

  const formatTime = (d: Date) =>
    d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

  const formatDate = (d: Date) =>
    d.toLocaleDateString(undefined, {
      weekday: "long",
      month: "short",
      day: "numeric",
      year: "numeric",
    });

  const isVideoCall =
    event.location?.toLowerCase().includes("zoom") ||
    event.location?.toLowerCase().includes("meet") ||
    event.location?.toLowerCase().includes("teams");

  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4 animate-in fade-in duration-200">
      <div className="glass-dropdown w-full max-w-lg p-6 rounded-xl border border-line shadow-[var(--shadow-pop)] relative">
        {/* Top Header bar with color accent */}
        <div className="flex items-start justify-between gap-4 mb-4">
          <div className="flex items-center gap-2.5">
            <span
              className="w-3.5 h-3.5 rounded-full ring-4"
              style={{
                backgroundColor: event.color || "#6366f1",
                boxShadow: `0 0 12px ${event.color || "#6366f1"}80`,
              }}
            />
            <span
              className="text-[11px] font-bold capitalize px-2.5 py-0.5 rounded-full border"
              style={{
                borderColor: event.color || "#6366f1",
                color: event.color || "#6366f1",
                backgroundColor: `${event.color || "#6366f1"}15`,
              }}
            >
              {event.event_type}
            </span>
          </div>

          <div className="flex items-center gap-1">
            <button
              onClick={() => {
                if (confirm(`Cancel and delete meeting "${event.title}"?`)) {
                  onDelete(event.id);
                  onClose();
                }
              }}
              title="Delete engagement"
              className="p-1.5 rounded-lg text-fg-muted hover:text-crit hover:bg-crit/10 transition-colors cursor-pointer"
            >
              <Trash2 className="w-4 h-4" />
            </button>
            <button
              onClick={onClose}
              className="p-1.5 rounded-lg text-fg-muted hover:text-fg hover:bg-surface-2 transition-colors cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Title */}
        <h3 className="text-xl font-bold text-fg mb-2 leading-snug">
          {event.title}
        </h3>

        {/* Description / Agenda */}
        {event.description && (
          <p className="text-xs text-fg-muted leading-relaxed mb-5 p-3 rounded-xl bg-surface-2 border border-line">
            {event.description}
          </p>
        )}

        {/* Meeting Specs */}
        <div className="space-y-3.5 text-xs text-fg mb-6">
          {/* Date & Time */}
          <div className="flex items-start gap-3">
            <Calendar className="w-4 h-4 text-accent shrink-0 mt-0.5" />
            <div>
              <div className="font-semibold text-fg">
                {formatDate(startDate)}
              </div>
              <div className="text-fg-muted text-[11px] flex items-center gap-1.5 mt-0.5">
                <Clock className="w-3 h-3 text-fg-muted" />
                <span>
                  {formatTime(startDate)} – {formatTime(endDate)}
                </span>
                <span className="text-fg-subtle">•</span>
                <span>
                  {Math.round(
                    (endDate.getTime() - startDate.getTime()) / 60000,
                  )}{" "}
                  mins
                </span>
              </div>
            </div>
          </div>

          {/* Location / Meeting Room */}
          {event.location && (
            <div className="flex items-start gap-3">
              {isVideoCall ? (
                <Video className="w-4 h-4 text-info shrink-0 mt-0.5" />
              ) : (
                <MapPin className="w-4 h-4 text-warn shrink-0 mt-0.5" />
              )}
              <div className="flex-1 flex items-center justify-between">
                <div>
                  <div className="font-semibold text-fg">
                    {event.location}
                  </div>
                  <div className="text-fg-muted text-[11px]">
                    {isVideoCall
                      ? "Virtual Video Conference Room"
                      : "In-person / Phone"}
                  </div>
                </div>

                {isVideoCall && (
                  <button
                    onClick={() =>
                      alert(`Launching ${event.location} video room...`)
                    }
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-info/10 hover:bg-info/10 text-info border border-info/30 font-medium text-[11px] transition-all cursor-pointer"
                  >
                    <span>Join</span>
                    <ExternalLink className="w-3 h-3" />
                  </button>
                )}
              </div>
            </div>
          )}

          {/* Attendees */}
          {event.attendees && event.attendees.length > 0 && (
            <div className="flex items-start gap-3">
              <Users className="w-4 h-4 text-ok shrink-0 mt-0.5" />
              <div className="flex-1">
                <div className="font-semibold text-fg mb-1.5">
                  Confirmed Attendees ({event.attendees.length})
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {event.attendees.map((attendee, idx) => (
                    <span
                      key={idx}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-surface-2 border border-line text-[11px] text-fg-muted"
                    >
                      <span className="w-1.5 h-1.5 rounded-full bg-ok" />
                      <span>{attendee}</span>
                    </span>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* CRM Deal / Opportunity status */}
          <div className="flex items-center gap-2 p-2.5 rounded-xl bg-accent/10 border border-accent/30 text-accent text-[11px]">
            <ShieldCheck className="w-4 h-4 text-accent shrink-0" />
            <span>
              Synced with Salesforce-compatible pipeline opportunity timeline
            </span>
          </div>
        </div>

        {/* Action footer */}
        <div className="flex items-center justify-end gap-2.5 pt-4 border-t border-line">
          <button
            onClick={onClose}
            className="px-4 py-2 rounded-xl bg-surface-2 hover:bg-surface-2 text-fg text-xs font-semibold transition-all cursor-pointer"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
