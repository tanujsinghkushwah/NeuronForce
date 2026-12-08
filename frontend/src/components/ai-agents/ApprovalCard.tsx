"use client";

import React, { useState } from "react";
import {
  ArrowRight,
  Check,
  Mail,
  PencilLine,
  Plus,
  ShieldCheck,
  Trash2,
  X,
  AlertTriangle,
} from "lucide-react";
import { ApprovalAction, ApprovalDecision } from "../../types/agent";

interface Props {
  actions: ApprovalAction[];
  disabled?: boolean;
  onDecide: (decisions: ApprovalDecision[]) => void;
}

const KIND_META = {
  create: { icon: Plus, label: "Create", tone: "text-ok bg-ok/10 border-ok/30" },
  update: { icon: PencilLine, label: "Update", tone: "text-warn bg-warn/10 border-warn/30" },
  delete: { icon: Trash2, label: "Delete", tone: "text-crit bg-crit/10 border-crit/30" },
  email: { icon: Mail, label: "Send email", tone: "text-info bg-info/10 border-info/30" },
} as const;

function fmt(v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "number") return v.toLocaleString();
  return String(v);
}

export default function ApprovalCard({ actions, disabled, onDecide }: Props) {
  // edits[actionId][key] = edited value;  included[actionId] = approve this one?
  const [edits, setEdits] = useState<Record<string, Record<string, any>>>({});
  const [included, setIncluded] = useState<Record<string, boolean>>(
    Object.fromEntries(actions.map((a) => [a.id, true])),
  );

  const setEdit = (id: string, key: string, value: any) =>
    setEdits((prev) => ({ ...prev, [id]: { ...(prev[id] || {}), [key]: value } }));

  const submit = (approveAll: boolean) => {
    onDecide(
      actions.map((a) => ({
        id: a.id,
        approve: approveAll && included[a.id] !== false,
        args: edits[a.id] && Object.keys(edits[a.id]).length ? edits[a.id] : undefined,
      })),
    );
  };

  const approvedCount = actions.filter((a) => included[a.id] !== false).length;
  const hasExternal = actions.some((a) => a.risk === "external");

  return (
    <div className="agent-approval-card rounded-2xl border border-warn/30 bg-surface overflow-hidden">
      <div className="px-4 py-2.5 bg-warn/10 border-b border-warn/30 flex items-center gap-2 text-xs">
        <ShieldCheck className="w-4 h-4 text-warn" />
        <span className="font-bold text-warn">Review before I make changes</span>
        <span className="text-[10px] text-warn ml-auto">
          Nothing has been changed yet
        </span>
      </div>

      <div className="divide-y divide-line">
        {actions.map((a) => {
          const meta = KIND_META[a.kind] || KIND_META.create;
          const Icon = meta.icon;
          const off = included[a.id] === false;
          return (
            <div key={a.id} className={`p-4 space-y-3 ${off ? "opacity-50" : ""}`}>
              <div className="flex items-center gap-2 flex-wrap">
                <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold border ${meta.tone}`}>
                  <Icon className="w-3 h-3" />
                  {meta.label}
                </span>
                <span className="text-xs font-semibold text-fg">{a.title}</span>
                {a.target?.label && (
                  <span className="text-[11px] text-fg-muted">· {a.target.label}</span>
                )}
                {actions.length > 1 && (
                  <label className="ml-auto flex items-center gap-1.5 text-[11px] text-fg-muted cursor-pointer">
                    <input
                      type="checkbox"
                      checked={!off}
                      onChange={(e) => setIncluded((p) => ({ ...p, [a.id]: e.target.checked }))}
                      className="accent-indigo-500"
                    />
                    Include
                  </label>
                )}
              </div>

              {a.warning && (
                <div className="flex items-center gap-1.5 text-[11px] text-crit bg-crit/10 border border-crit/30 rounded-lg px-2.5 py-1.5">
                  <AlertTriangle className="w-3.5 h-3.5" />
                  {a.warning}
                </div>
              )}

              {/* Update: field-by-field diff */}
              {a.kind === "update" && (
                <div className="rounded-xl border border-line overflow-hidden">
                  {a.diff.map((d) => (
                    <div key={d.key} className="grid grid-cols-[110px_1fr] items-center gap-2 px-3 py-2 text-xs border-b border-line last:border-0">
                      <span className="text-fg-muted">{d.label}</span>
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-fg-subtle line-through">{fmt(d.from)}</span>
                        <ArrowRight className="w-3 h-3 text-fg-subtle" />
                        <input
                          disabled={disabled || off}
                          defaultValue={String(d.to ?? "")}
                          onChange={(e) =>
                            setEdit(a.id, d.key, d.type === "number" ? Number(e.target.value) : e.target.value)
                          }
                          className="min-w-[8rem] flex-1 bg-surface border border-line rounded-md px-2 py-1 text-ok font-semibold focus:outline-none focus:border-accent"
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Create / email: editable payload */}
              {(a.kind === "create" || a.kind === "email") && (
                <div className="space-y-2">
                  {a.fields.map((f) => (
                    <div key={f.key} className={f.type === "textarea" ? "" : "grid grid-cols-[110px_1fr] items-center gap-2"}>
                      <label className="text-[11px] text-fg-muted block mb-1">{f.label}</label>
                      {f.type === "textarea" ? (
                        <textarea
                          disabled={disabled || off || !f.editable}
                          defaultValue={String(f.value ?? "")}
                          rows={Math.min(10, Math.max(3, String(f.value ?? "").split("\n").length + 1))}
                          onChange={(e) => setEdit(a.id, f.key, e.target.value)}
                          className="w-full bg-surface border border-line rounded-lg px-3 py-2 text-xs text-fg focus:outline-none focus:border-accent font-sans leading-relaxed"
                        />
                      ) : (
                        <input
                          disabled={disabled || off || !f.editable}
                          defaultValue={String(f.value ?? "")}
                          onChange={(e) =>
                            setEdit(a.id, f.key, f.type === "number" ? Number(e.target.value) : e.target.value)
                          }
                          className="w-full bg-surface border border-line rounded-md px-2.5 py-1.5 text-xs text-fg focus:outline-none focus:border-accent disabled:text-fg-muted"
                        />
                      )}
                    </div>
                  ))}
                </div>
              )}

              {a.kind === "delete" && (
                <div className="text-xs text-crit">This will permanently remove “{a.target?.label}”.</div>
              )}
            </div>
          );
        })}
      </div>

      <div className="px-4 py-3 bg-surface border-t border-line flex items-center gap-2 flex-wrap">
        <button
          disabled={disabled || approvedCount === 0}
          onClick={() => submit(true)}
          className="px-4 py-2 rounded-xl bg-accent hover:bg-accent-hover text-accent-fg text-xs font-semibold transition-all cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed flex items-center gap-1.5 active:scale-95"
        >
          <Check className="w-3.5 h-3.5" />
          {hasExternal && approvedCount === 1 && actions[0].kind === "email"
            ? "Send email"
            : actions.length > 1
              ? `Approve ${approvedCount} action${approvedCount === 1 ? "" : "s"}`
              : "Approve"}
        </button>
        <button
          disabled={disabled}
          onClick={() => submit(false)}
          className="px-4 py-2 rounded-xl bg-surface-2 hover:bg-crit/10 border border-line hover:border-crit/30 text-fg-muted hover:text-crit text-xs font-semibold transition-colors cursor-pointer disabled:opacity-40 flex items-center gap-1.5"
        >
          <X className="w-3.5 h-3.5" />
          Reject
        </button>
        {hasExternal && (
          <span className="text-[10px] text-fg-subtle ml-auto">Emails are sent for real and logged on the contact.</span>
        )}
      </div>
    </div>
  );
}
