"use client";

import {
  BarChart3,
  Building2,
  ChevronDown,
  Command,
  FileUp,
  KeyRound,
  LayoutDashboard,
  Menu,
  Search,
  Settings2,
  ShieldAlert,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { Toaster } from "sonner";
import { ApiError, apiRequest } from "@/lib/api/client";
import type { Workspace } from "@/lib/api/types";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";

const navigation = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/leads", label: "Leads", icon: Search },
  { href: "/imports", label: "Imports", icon: FileUp },
  { href: "/scoring", label: "Scoring", icon: BarChart3 },
  { href: "/api-keys", label: "API Keys", icon: KeyRound },
  { href: "/settings", label: "Settings", icon: Settings2 },
];

function Navigation({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  return (
    <nav aria-label="Main navigation" className="space-y-1">
      {navigation.map(({ href, label, icon: Icon }) => {
        const active = pathname === href || (href !== "/" && pathname.startsWith(href));
        return (
          <Link
            key={href}
            href={href}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            className={`group flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
              active
                ? "bg-white/10 text-white"
                : "text-slate-300 hover:bg-white/5 hover:text-white"
            }`}
          >
            <Icon aria-hidden="true" className="size-[18px] shrink-0" />
            <span>{label}</span>
            {label === "API Keys" && (
              <span className="ml-auto size-1.5 rounded-full bg-teal-300" />
            )}
          </Link>
        );
      })}
    </nav>
  );
}

function Brand() {
  return (
    <Link href="/" className="flex items-center gap-3" aria-label="Loqi overview">
      <span className="flex size-9 items-center justify-center rounded-xl bg-teal-400 text-sm font-bold text-slate-950">
        L
      </span>
      <span className="text-[17px] font-semibold tracking-tight text-white">loqi</span>
    </Link>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [workspaceError, setWorkspaceError] = useState<string | null>(null);
  const [workspaceLoading, setWorkspaceLoading] = useState(true);
  const [mobileNavigationOpen, setMobileNavigationOpen] = useState(false);
  const pathname = usePathname();
  const currentPage = navigation.find((item) => item.href === pathname)?.label ?? "Loqi";

  useEffect(() => {
    let active = true;
    apiRequest<Workspace>("workspaces/me")
      .then((result) => {
        if (active) {
          setWorkspace(result);
          setWorkspaceError(null);
        }
      })
      .catch((error: unknown) => {
        if (active) {
          setWorkspace(null);
          setWorkspaceError(
            error instanceof ApiError && error.status === 401
              ? "Workspace key needs attention"
              : error instanceof Error
                ? error.message
                : "Unable to reach the workspace API",
          );
        }
      })
      .finally(() => {
        if (active) {
          setWorkspaceLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="min-h-screen bg-background text-foreground">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[252px] flex-col bg-[#101b2a] px-4 py-5 lg:flex">
        <div className="px-2">
          <Brand />
        </div>
        <div className="mt-10 px-2">
          <p className="mb-3 text-[10px] font-semibold tracking-[0.16em] text-slate-500 uppercase">
            Workspace
          </p>
          <div className="flex items-center gap-3 rounded-xl border border-white/10 bg-white/[0.04] p-3">
            <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-slate-700/70 text-teal-200">
              <Building2 aria-hidden="true" className="size-[17px]" />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-sm font-medium text-white">
                {workspaceLoading ? "Connecting…" : workspace?.name ?? "Workspace"}
              </span>
              <span className="block truncate text-xs text-slate-400">
                {workspace?.slug ?? (workspaceError ? "Connection unavailable" : "Loading workspace")}
              </span>
            </span>
            <ChevronDown aria-hidden="true" className="size-4 text-slate-500" />
          </div>
        </div>
        <div className="mt-9 px-2">
          <p className="mb-3 text-[10px] font-semibold tracking-[0.16em] text-slate-500 uppercase">
            Workspace tools
          </p>
          <Navigation />
        </div>
        <div className="mt-auto rounded-xl border border-amber-200/10 bg-amber-100/[0.06] p-3">
          <div className="flex items-center gap-2 text-xs font-medium text-amber-100">
            <ShieldAlert aria-hidden="true" className="size-4 text-amber-300" />
            Local development mode
          </div>
          <p className="mt-1.5 text-xs leading-5 text-slate-400">
            Single workspace only. Browser authentication is not configured for production.
          </p>
        </div>
      </aside>

      <div className="min-h-screen lg:pl-[252px]">
        <header className="sticky top-0 z-20 flex h-[68px] items-center justify-between border-b border-slate-200/80 bg-white/95 px-4 backdrop-blur sm:px-7 lg:px-9">
          <div className="flex items-center gap-3">
            <Dialog open={mobileNavigationOpen} onOpenChange={setMobileNavigationOpen}>
              <DialogTrigger
                render={
                  <Button
                    variant="outline"
                    size="icon"
                    className="lg:hidden"
                    aria-label="Open navigation"
                  />
                }
              >
                <Menu aria-hidden="true" />
              </DialogTrigger>
              <DialogContent className="left-0 top-0 h-dvh w-[min(84vw,320px)] max-w-none translate-x-0 translate-y-0 rounded-none border-0 bg-[#101b2a] p-5 text-white sm:max-w-none">
                <DialogHeader className="mb-7">
                  <DialogTitle className="text-white">
                    <Brand />
                  </DialogTitle>
                </DialogHeader>
                <Navigation onNavigate={() => setMobileNavigationOpen(false)} />
                <div className="mt-8 rounded-xl border border-amber-200/10 bg-amber-100/[0.06] p-3 text-xs leading-5 text-slate-300">
                  Local development, single-workspace access.
                </div>
              </DialogContent>
            </Dialog>
            <span className="hidden text-sm text-slate-500 sm:inline">Workspace</span>
            <span aria-hidden="true" className="hidden text-slate-300 sm:inline">/</span>
            <h1 className="text-sm font-semibold text-slate-900">{currentPage}</h1>
          </div>
          <div className="flex items-center gap-3">
            {workspaceError ? (
              <Link
                href="/settings"
                className="flex items-center gap-2 text-xs font-medium text-amber-700 hover:text-amber-900"
              >
                <span className="size-2 rounded-full bg-amber-500" />
                <span className="hidden sm:inline">{workspaceError}</span>
                <span className="sm:hidden">API status</span>
              </Link>
            ) : (
              <div className="flex items-center gap-2 text-xs font-medium text-emerald-700">
                <span className="size-2 rounded-full bg-emerald-500" />
                <span className="hidden sm:inline">
                  {workspaceLoading ? "Connecting to API" : "API connected"}
                </span>
              </div>
            )}
            <span className="hidden h-6 w-px bg-slate-200 sm:block" />
            <div className="hidden items-center gap-2 sm:flex">
              <span className="flex size-8 items-center justify-center rounded-full bg-slate-100 text-slate-600">
                <Command aria-hidden="true" className="size-4" />
              </span>
              <span className="max-w-40 truncate text-xs font-medium text-slate-600">
                {workspace?.name ?? "Loqi workspace"}
              </span>
            </div>
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1540px] px-4 py-7 sm:px-7 sm:py-9 lg:px-10">
          {children}
        </main>
      </div>
      <Toaster position="top-right" closeButton richColors />
    </div>
  );
}
