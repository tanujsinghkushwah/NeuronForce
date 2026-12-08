"use client";

import React, { useMemo, useState } from "react";
import { CornerDownLeft, HelpCircle, X } from "lucide-react";
import { InputField, InputRequest } from "../../types/agent";

interface Props {
  request: InputRequest;
  disabled?: boolean;
  onSubmit: (answers: Record<string, any>) => void;
  onCancel: () => void;
}

const isPicker = (f: InputField) =>
  (f.kind === "choice" || f.kind === "entity" || f.kind === "multi_choice") && f.options.length > 0;

export default function InputRequestCard({ request, disabled, onSubmit, onCancel }: Props) {
  const [values, setValues] = useState<Record<string, any>>(() =>
    Object.fromEntries(
      request.fields.map((f) => [f.key, f.suggested !== undefined && f.suggested !== null ? f.suggested : ""]),
    ),
  );
  const [other, setOther] = useState<Record<string, boolean>>({});

  const set = (key: string, v: any) => setValues((p) => ({ ...p, [key]: v }));

  // One question, one pick-list: a single click answers it (quick-reply feel)
  const quickReply = request.fields.length === 1 && isPicker(request.fields[0]) && request.fields[0].kind !== "multi_choice";

  const ready = useMemo(
    () =>
      request.fields.every(
        (f) => f.required === false || (values[f.key] !== "" && values[f.key] !== undefined && values[f.key] !== null),
      ),
    [request.fields, values],
  );

  const submit = (override?: Record<string, any>) => {
    const answers: Record<string, any> = {};
    const src = override || values;
    for (const f of request.fields) {
      const v = src[f.key];
      if (v !== "" && v !== undefined && v !== null) answers[f.key] = v;
    }
    onSubmit(answers);
  };

  return (
    <div className="agent-input-card rounded-2xl border border-indigo-500/30 bg-slate-950/80 overflow-hidden">
      <div className="px-4 py-2.5 bg-indigo-500/10 border-b border-indigo-500/20 flex items-center gap-2 text-xs">
        <HelpCircle className="w-4 h-4 text-indigo-300" />
        <span className="font-semibold text-indigo-100 flex-1">{request.question}</span>
        <button
          onClick={onCancel}
          disabled={disabled}
          title="Cancel this request"
          className="p-1 rounded-md text-slate-400 hover:text-rose-300 hover:bg-rose-500/10 cursor-pointer"
        >
          <X className="w-3.5 h-3.5" />
        </button>
      </div>

      <div className="p-4 space-y-4">
        {request.fields.map((f) => (
          <div key={f.key} className="space-y-2">
            <div className="text-[11px] font-bold uppercase tracking-wider text-slate-400">{f.label}</div>

            {/* Pick-list (stage, contact, company…) */}
            {isPicker(f) && (
              <div className={f.kind === "entity" ? "grid gap-1.5" : "flex flex-wrap gap-1.5"}>
                {f.options.map((o) => {
                  const selected = String(values[f.key]) === String(o.value) && !other[f.key];
                  const base =
                    f.kind === "entity"
                      ? "text-left px-3 py-2 rounded-xl border text-xs transition-all cursor-pointer"
                      : "px-3 py-1.5 rounded-full border text-xs transition-all cursor-pointer";
                  return (
                    <button
                      key={String(o.value)}
                      disabled={disabled}
                      onClick={() => {
                        setOther((p) => ({ ...p, [f.key]: false }));
                        if (quickReply) {
                          submit({ ...values, [f.key]: o.value });
                        } else set(f.key, o.value);
                      }}
                      className={`${base} ${
                        selected
                          ? "bg-indigo-600/30 border-indigo-400 text-white"
                          : "bg-white/5 border-white/10 text-slate-200 hover:border-indigo-400/60 hover:bg-indigo-500/10"
                      }`}
                    >
                      <div className="font-semibold">{o.label}</div>
                      {o.description && (
                        <div className="text-[10px] text-slate-400 mt-0.5 font-normal">{o.description}</div>
                      )}
                    </button>
                  );
                })}
                {request.allow_free_text && f.kind !== "entity" && (
                  <button
                    onClick={() => {
                      setOther((p) => ({ ...p, [f.key]: true }));
                      set(f.key, "");
                    }}
                    className={`px-3 py-1.5 rounded-full border border-dashed text-xs cursor-pointer ${
                      other[f.key] ? "border-indigo-400 text-indigo-200" : "border-white/20 text-slate-400 hover:text-slate-200"
                    }`}
                  >
                    Something else…
                  </button>
                )}
              </div>
            )}

            {/* Number with presets */}
            {f.kind === "number" && (
              <div className="space-y-1.5">
                {f.options.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {f.options.map((o) => (
                      <button
                        key={String(o.value)}
                        disabled={disabled}
                        onClick={() => set(f.key, o.value)}
                        className={`px-3 py-1.5 rounded-full border text-xs cursor-pointer ${
                          String(values[f.key]) === String(o.value)
                            ? "bg-indigo-600/30 border-indigo-400 text-white"
                            : "bg-white/5 border-white/10 text-slate-200 hover:border-indigo-400/60"
                        }`}
                      >
                        {o.label}
                      </button>
                    ))}
                  </div>
                )}
                <input
                  type="number"
                  disabled={disabled}
                  value={values[f.key]}
                  placeholder={f.placeholder || "Enter a number"}
                  onChange={(e) => set(f.key, e.target.value)}
                  className="w-full max-w-xs bg-slate-900/80 border border-white/10 rounded-lg px-3 py-1.5 text-xs text-white focus:outline-none focus:border-indigo-500"
                />
              </div>
            )}

            {/* Date/time with suggested free slots */}
            {(f.kind === "datetime" || f.kind === "date") && (
              <div className="space-y-1.5">
                {f.options.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {f.options.map((o) => (
                      <button
                        key={String(o.value)}
                        disabled={disabled}
                        onClick={() => set(f.key, o.value)}
                        className={`px-3 py-1.5 rounded-xl border text-xs text-left cursor-pointer ${
                          String(values[f.key]) === String(o.value)
                            ? "bg-indigo-600/30 border-indigo-400 text-white"
                            : "bg-white/5 border-white/10 text-slate-200 hover:border-indigo-400/60"
                        }`}
                      >
                        <div className="font-semibold">{o.label}</div>
                        {o.description && <div className="text-[10px] text-emerald-400">{o.description}</div>}
                      </button>
                    ))}
                  </div>
                )}
                <input
                  type={f.kind === "date" ? "date" : "datetime-local"}
                  disabled={disabled}
                  value={String(values[f.key] || "")}
                  onChange={(e) => set(f.key, e.target.value)}
                  className="bg-slate-900/80 border border-white/10 rounded-lg px-3 py-1.5 text-xs text-white focus:outline-none focus:border-indigo-500 [color-scheme:dark]"
                />
              </div>
            )}

            {/* Free text (names, emails, body…) and "Something else…" for pick-lists */}
            {(f.kind === "text" || (isPicker(f) && other[f.key]) || (isPicker(f) && f.options.length === 0)) && (
              <input
                type="text"
                disabled={disabled}
                autoFocus={!!other[f.key]}
                value={String(values[f.key] ?? "")}
                placeholder={f.placeholder || `Enter ${f.label.toLowerCase()}`}
                onChange={(e) => set(f.key, e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && ready) submit();
                }}
                className="w-full bg-slate-900/80 border border-white/10 rounded-lg px-3 py-1.5 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-indigo-500"
              />
            )}
          </div>
        ))}
      </div>

      {(!quickReply || Object.values(other).some(Boolean)) && (
        <div className="px-4 py-3 bg-slate-900/70 border-t border-white/10 flex items-center gap-2">
          <button
            disabled={disabled || !ready}
            onClick={() => submit()}
            className="px-4 py-2 rounded-xl bg-gradient-to-r from-indigo-600 to-cyan-500 hover:from-indigo-500 hover:to-cyan-400 text-white text-xs font-bold transition-all cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed flex items-center gap-1.5 active:scale-95"
          >
            Continue
            <CornerDownLeft className="w-3.5 h-3.5" />
          </button>
          <span className="text-[10px] text-slate-500">I’ll pick up where we left off.</span>
        </div>
      )}
    </div>
  );
}
