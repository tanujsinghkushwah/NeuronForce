"use client";

import React from "react";

interface NeuronForceLogoProps {
  className?: string;
  size?: "sm" | "md" | "lg";
  showText?: boolean;
  showSubtitle?: boolean;
}

/**
 * NeuronForce mark: one continuous trace that reads three ways.
 * - An "N": the monogram.
 * - A checkmark: every change the agent proposes is approved by a person.
 * - A rising line: a dip, then a climb to the target (the "Force" behind the pipeline).
 * The dots at each turn are neurons: the agent's reasoning shown as visible steps
 * rather than a black box. The trace ends in a larger node, the outcome it reaches.
 *
 * Flat, single-colour and token-driven, so it follows the light/dark theme and
 * stays legible down to a 16px favicon. Keep public/neuronforce-logo.svg in sync.
 */
export const NF_MARK_PATH = "M7.5 24.75V12.25L17.5 22.25L24 8.75";

export function NeuronForceIcon({
  className = "w-9 h-9",
}: {
  className?: string;
}) {
  return (
    <svg
      viewBox="0 0 32 32"
      xmlns="http://www.w3.org/2000/svg"
      role="img"
      aria-label="NeuronForce"
      className={`shrink-0 ${className}`}
    >
      <rect width="32" height="32" rx="8" className="fill-accent" />
      <path
        d={NF_MARK_PATH}
        fill="none"
        className="stroke-accent-fg"
        strokeWidth="2.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="7.5" cy="12.25" r="2.5" className="fill-accent-fg" />
      <circle cx="17.5" cy="22.25" r="2.5" className="fill-accent-fg" />
      <circle cx="24" cy="8.75" r="3.1" className="fill-accent-fg" />
    </svg>
  );
}

export default function NeuronForceLogo({
  className = "",
  size = "md",
  showText = true,
  showSubtitle = true,
}: NeuronForceLogoProps) {
  const iconSizeClasses = {
    sm: "w-7 h-7",
    md: "w-9 h-9",
    lg: "w-11 h-11",
  };

  const textClasses = {
    sm: "text-sm",
    md: "text-base",
    lg: "text-lg",
  };

  return (
    <div className={`flex items-center gap-2.5 ${className}`}>
      <NeuronForceIcon className={iconSizeClasses[size]} />

      {showText && (
        <div className="flex flex-col leading-tight">
          <span
            className={`font-bold tracking-tight text-fg ${textClasses[size]}`}
          >
            Neuron<span className="text-accent">Force</span>
          </span>

          {showSubtitle && (
            <span className="text-[10px] font-medium text-fg-subtle">
              Autonomous AI Sales Cloud
            </span>
          )}
        </div>
      )}
    </div>
  );
}
