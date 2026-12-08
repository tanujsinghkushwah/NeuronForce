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
    <div className="agent-input-card rounded-2xl border border-accent/30 bg-surface overflow-hidden">
      <div className="px-4 py-2.5 bg-accent/10 border-b border-accent/30 flex items-center gap-2 text-xs">
        <HelpCircle className="w-4 h-4 text-accent" />
        <span className="font-semibold text-accent flex-1">{request.question}</span>
        <button
          onClick={onCancel}
          disabled={disabled}
          title="Cancel this request"
          className="p-1 rounded-md text-fg-muted hover:text-crit hover:bg-crit/10 cursor-pointer"
        >
          <X className="w-3.5 h-3.5" />
        </button>
      </div>

      <div className="p-4 space-y-4">
        {request.fields.map((f) => (
          <div key={f.key} className="space-y-2">
            <div className="text-[11px] font-bold uppercase tracking-wider text-fg-muted">{f.label}</div>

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
                          ? "bg-accent/10 border-accent text-fg"
                          : "bg-surface-2 border-line text-fg hover:border-accent/30 hover:bg-accent/10"
                      }`}
                    >
                      <div className="font-semibold">{o.label}</div>
                      {o.description && (
                        <div className="text-[10px] text-fg-muted mt-0.5 font-normal">{o.description}</div>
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
                      other[f.key] ? "border-accent text-accent" : "border-line text-fg-muted hover:text-fg"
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
                            ? "bg-accent/10 border-accent text-fg"
                            : "bg-surface-2 border-line text-fg hover:border-accent/30"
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
                  className="w-full max-w-xs bg-surface border border-line rounded-lg px-3 py-1.5 text-xs text-fg focus:outline-none focus:border-accent"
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
                            ? "bg-accent/10 border-accent text-fg"
                            : "bg-surface-2 border-line text-fg hover:border-accent/30"
                        }`}
                      >
                        <div className="font-semibold">{o.label}</div>
                        {o.description && <div className="text-[10px] text-ok">{o.description}</div>}
                      </button>
                    ))}
                  </div>
                )}
                <input
                  type={f.kind === "date" ? "date" : "datetime-local"}
                  disabled={disabled}
                  value={String(values[f.key] || "")}
                  onChange={(e) => set(f.key, e.target.value)}
                  className="bg-surface border border-line rounded-lg px-3 py-1.5 text-xs text-fg focus:outline-none focus:border-accent [color-scheme:dark]"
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
                className="w-full bg-surface border border-line rounded-lg px-3 py-1.5 text-xs text-fg placeholder:text-fg-subtle focus:outline-none focus:border-accent"
              />
            )}
          </div>
        ))}
      </div>

      {(!quickReply || Object.values(other).some(Boolean)) && (
        <div className="px-4 py-3 bg-surface border-t border-line flex items-center gap-2">
          <button
            disabled={disabled || !ready}
            onClick={() => submit()}
            className="px-4 py-2 rounded-xl bg-accent hover:bg-accent-hover text-accent-fg text-xs font-bold transition-all cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed flex items-center gap-1.5 active:scale-95"
          >
            Continue
            <CornerDownLeft className="w-3.5 h-3.5" />
          </button>
          <span className="text-[10px] text-fg-subtle">I’ll pick up where we left off.</span>
        </div>
      )}
    </div>
  );
}
