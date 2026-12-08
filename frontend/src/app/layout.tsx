import type { Metadata } from "next";
import { Instrument_Sans } from "next/font/google";
import "./globals.css";
import "./theme.css";
import Sidebar from "../components/Sidebar";
import { AuthProvider } from "../context/AuthContext";
import { ThemeProvider } from "../context/ThemeContext";
import AuthScreenGuard from "../components/AuthScreenGuard";

const ui = Instrument_Sans({
  subsets: ["latin"],
  variable: "--font-ui",
  display: "swap",
});

export const metadata: Metadata = {
  title: "NeuronForce | Autonomous AI-Powered CRM Platform",
  description:
    "A modern, high-performance alternative to Salesforce with transparent AI agents, sub-100ms latency, and clear cost/confidence observability.",
  icons: {
    icon: "/neuronforce-logo.svg",
    shortcut: "/neuronforce-logo.svg",
    apple: "/neuronforce-logo.svg",
  },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark h-full" suppressHydrationWarning>
      <body
        className={`${ui.variable} min-h-screen flex antialiased selection:bg-accent/25 selection:text-fg`}
        suppressHydrationWarning
      >
        <ThemeProvider>
          <AuthProvider>
            <Sidebar />
            <main className="flex-1 min-w-0 flex flex-col relative overflow-y-auto">
              <AuthScreenGuard>{children}</AuthScreenGuard>
            </main>
          </AuthProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
