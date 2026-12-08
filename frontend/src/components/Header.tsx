"use client";

import React, { useState, useRef, useEffect } from "react";
import {
  Search,
  Bell,
  Plus,
  LogOut,
  ChevronDown,
  User as UserIcon,
  Shield,
  Sparkles,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import GoogleAuthModal, { GoogleIcon } from "./GoogleAuthModal";
import GlobalSearch from "./GlobalSearch";

interface HeaderProps {
  title?: string;
  subtitle?: string;
  onActionClick?: (action: "deal" | "contact" | "agent") => void;
}

export default function Header({
  title = "Overview",
  subtitle = "Pipeline, revenue and activity",
  onActionClick,
}: HeaderProps) {
  const {
    user,
    isAuthenticated,
    logout,
    signInWithGoogleSSO,
    isFirebaseAvailable,
  } = useAuth();
  const [showDropdown, setShowDropdown] = useState(false);
  const [showAuthModal, setShowAuthModal] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  // Close dropdown on outside click
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (
        dropdownRef.current &&
        !dropdownRef.current.contains(event.target as Node)
      ) {
        setShowDropdown(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const getInitials = (name: string) => {
    return name
      .split(" ")
      .map((n) => n[0])
      .join("")
      .toUpperCase()
      .slice(0, 2);
  };

  const formatRole = (role?: string) => {
    switch (role) {
      case "revops_lead":
        return "RevOps Lead";
      case "admin":
        return "Platform Admin";
      case "sales_rep":
        return "Sales Rep";
      default:
        return "Workspace Member";
    }
  };

  return (
    <>
      <header className="h-16 border-b border-line bg-surface px-6 flex items-center justify-between sticky top-0 z-30">
        {/* Title & Context */}
        <div>
          <h1 className="text-base font-semibold text-fg tracking-tight flex items-center gap-2">
            {title}
          </h1>
          <p className="text-xs text-fg-muted hidden md:block">{subtitle}</p>
        </div>

        {/* Right Controls */}
        <div className="flex items-center gap-3">
          {/* Global Omnisearch */}
          <GlobalSearch className="hidden sm:block w-64 md:w-72 lg:w-80" />

          {/* Action Button */}
          {onActionClick && (
            <div className="flex items-center gap-2">
              <button
                onClick={() => onActionClick("deal")}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-accent hover:bg-accent-hover text-accent-fg text-xs font-semibold transition-colors cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>New Deal</span>
              </button>
            </div>
          )}

          {/* Notifications */}
          <button
            aria-label="View notifications"
            className="w-9 h-9 rounded-lg border border-line flex items-center justify-center text-fg-muted hover:text-fg hover:bg-surface-2 transition-colors relative cursor-pointer"
          >
            <Bell className="w-4 h-4" />
            <span className="absolute top-2 right-2 w-2 h-2 rounded-full bg-accent ring-2 ring-surface"></span>
          </button>

          {/* Dynamic Authenticated User or Google Sign-In */}
          {isAuthenticated && user ? (
            <div className="relative" ref={dropdownRef}>
              <button
                onClick={() => setShowDropdown(!showDropdown)}
                className="flex items-center gap-2.5 pl-3 py-1 border-l border-line hover:opacity-90 transition-opacity cursor-pointer group"
              >
                {user.avatar_url ? (
                  <img
                    src={user.avatar_url}
                    alt={user.full_name}
                    className="w-8 h-8 rounded-full bg-surface-2 object-cover"
                  />
                ) : (
                  <div className="w-8 h-8 rounded-full bg-accent-soft text-accent flex items-center justify-center font-semibold text-xs">
                    {getInitials(user.full_name || "User")}
                  </div>
                )}
                <div className="hidden sm:flex flex-col text-left">
                  <div className="flex items-center gap-1">
                    <span className="text-xs font-semibold text-fg leading-tight">
                      {user.full_name}
                    </span>
                    <ChevronDown className="w-3 h-3 text-fg-subtle" />
                  </div>
                  <span className="text-[11px] text-fg-subtle leading-tight">
                    {formatRole(user.role)}
                  </span>
                </div>
              </button>

              {/* User Account Menu Dropdown */}
              {showDropdown && (
                <div className="absolute right-0 mt-2 w-64 rounded-xl bg-surface border border-line-strong p-2 shadow-[var(--shadow-pop)] z-50 animate-fadeIn">
                  <div className="p-3 border-b border-line">
                    <p className="text-xs font-semibold text-fg truncate">
                      {user.full_name}
                    </p>
                    <p className="text-[11px] text-fg-muted truncate">
                      {user.email}
                    </p>
                    <div className="mt-2 flex items-center gap-1.5">
                      <span className="text-[10px] font-medium px-2 py-0.5 rounded-full bg-accent-soft text-accent">
                        {formatRole(user.role)}
                      </span>
                      <span className="text-[10px] font-medium px-2 py-0.5 rounded-full bg-ok/10 text-ok flex items-center gap-1">
                        <GoogleIcon className="w-2.5 h-2.5" />
                        Verified
                      </span>
                    </div>
                  </div>

                  <div className="p-1 space-y-0.5">
                    <button
                      onClick={() => {
                        setShowDropdown(false);
                        setShowAuthModal(true);
                      }}
                      className="w-full flex items-center gap-2 px-3 py-2 text-xs text-fg-muted hover:text-fg hover:bg-surface-2 rounded-lg transition-colors cursor-pointer text-left"
                    >
                      <GoogleIcon className="w-3.5 h-3.5" />
                      <span>Switch Google Account</span>
                    </button>

                    <button
                      onClick={() => {
                        setShowDropdown(false);
                        logout();
                      }}
                      className="w-full flex items-center gap-2 px-3 py-2 text-xs text-crit hover:bg-crit/10 rounded-lg transition-colors cursor-pointer text-left"
                    >
                      <LogOut className="w-3.5 h-3.5" />
                      <span>Sign Out</span>
                    </button>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div className="pl-3 border-l border-line">
              <button
                onClick={async () => {
                  if (isFirebaseAvailable) {
                    try {
                      await signInWithGoogleSSO();
                      return;
                    } catch (e) {
                      console.log(
                        "Firebase SSO popup cancelled or fallback needed",
                        e,
                      );
                    }
                  }
                  setShowAuthModal(true);
                }}
                className="flex items-center gap-2 px-3.5 py-1.5 rounded-lg bg-surface hover:bg-surface-2 border border-line-strong text-fg text-xs font-semibold transition-colors cursor-pointer"
              >
                <GoogleIcon className="w-4 h-4" />
                <span>Sign in with Google</span>
              </button>
            </div>
          )}
        </div>
      </header>

      {/* Google Sign-In & Sign-Up Modal */}
      <GoogleAuthModal
        isOpen={showAuthModal}
        onClose={() => setShowAuthModal(false)}
      />
    </>
  );
}
