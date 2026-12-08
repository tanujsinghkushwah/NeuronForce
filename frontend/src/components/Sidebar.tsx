"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  Users,
  Kanban,
  Sparkles,
  BarChart3,
  Calendar,
  Settings,
  Megaphone,
  LifeBuoy,
  Sun,
  Moon,
} from "lucide-react";
import NeuronForceLogo from "./NeuronForceLogo";
import { useTheme } from "../context/ThemeContext";

interface NavItem {
  name: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
}

const sections: { label?: string; items: NavItem[] }[] = [
  {
    items: [
      { name: "Dashboard", href: "/", icon: LayoutDashboard },
      { name: "AI Assistant", href: "/ai-agents", icon: Sparkles },
    ],
  },
  {
    label: "Sales",
    items: [
      { name: "Contacts", href: "/contacts", icon: Users },
      { name: "Deals", href: "/deals", icon: Kanban },
      { name: "Calendar", href: "/calendar", icon: Calendar },
    ],
  },
  {
    label: "Service & marketing",
    items: [
      { name: "Service cases", href: "/tickets", icon: LifeBuoy },
      { name: "Campaigns", href: "/campaigns", icon: Megaphone },
    ],
  },
  {
    label: "Insight",
    items: [
      { name: "Analytics", href: "/analytics", icon: BarChart3 },
      { name: "Settings", href: "/settings", icon: Settings },
    ],
  },
];

export default function Sidebar() {
  const pathname = usePathname();
  const { theme, setTheme } = useTheme();

  return (
    <aside className="w-60 shrink-0 border-r border-line bg-surface flex flex-col h-screen sticky top-0 z-40 select-none">
      <div className="h-16 px-4 flex items-center border-b border-line">
        <Link href="/" className="flex items-center">
          <NeuronForceLogo size="md" />
        </Link>
      </div>

      <nav className="flex-1 px-3 py-4 overflow-y-auto space-y-5" aria-label="Main">
        {sections.map((section, i) => (
          <div key={i} className="space-y-0.5">
            {section.label && (
              <div className="px-3 pb-1 text-xs font-medium text-fg-subtle">{section.label}</div>
            )}
            {section.items.map((item) => {
              const isActive = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={isActive ? "page" : undefined}
                  className={`relative flex items-center gap-3 px-3 py-2 rounded-lg text-sm transition-colors ${
                    isActive
                      ? "bg-accent-soft text-accent font-semibold"
                      : "text-fg-muted hover:text-fg hover:bg-surface-2 font-medium"
                  }`}
                >
                  {isActive && <span className="absolute left-0 top-2 bottom-2 w-[3px] rounded-r bg-accent" />}
                  <Icon className="w-4 h-4 shrink-0" />
                  <span>{item.name}</span>
                </Link>
              );
            })}
          </div>
        ))}
      </nav>

      <div className="p-3 border-t border-line">
        <div
          role="group"
          aria-label="Colour theme"
          className="flex items-center p-0.5 rounded-lg bg-surface-2 border border-line"
        >
          {(
            [
              { id: "light", label: "Light", Icon: Sun },
              { id: "dark", label: "Dark", Icon: Moon },
            ] as const
          ).map(({ id, label, Icon }) => (
            <button
              key={id}
              id={`theme-${id}-btn`}
              onClick={() => setTheme(id)}
              aria-pressed={theme === id}
              className={`flex-1 flex items-center justify-center gap-1.5 py-1.5 rounded-md text-xs font-medium transition-colors cursor-pointer ${
                theme === id ? "bg-surface text-fg shadow-[var(--shadow)]" : "text-fg-subtle hover:text-fg"
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {label}
            </button>
          ))}
        </div>
      </div>
    </aside>
  );
}
