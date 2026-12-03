"use client";

import {
  ArrowDownToLine,
  ArrowRight,
  BarChart3,
  Building2,
  CircleHelp,
  FileUp,
  UsersRound,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "@/lib/api/client";
import type {
  ImportResult,
  LeadSearchResponse,
  ScoringRule,
} from "@/lib/api/types";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorPanel } from "@/components/ui/error-panel";
import { PageHeader } from "@/components/ui/page-header";
import { StatusBadge } from "@/components/ui/status-badge";

function SummaryCard({
  label,
  value,
  description,
  icon,
  unavailable = false,
}: {
  label: string;
  value: string;
  description: string;
  icon: React.ReactNode;
  unavailable?: boolean;
}) {
  return (
    <Card className="min-w-0 border-slate-200/80 shadow-sm shadow-slate-900/[0.02]">
      <CardContent className="flex items-start justify-between gap-4 p-5">
        <div className="min-w-0">
          <p className="text-sm font-medium text-slate-500">{label}</p>
          <p className="mt-3 text-[28px] leading-none font-semibold tracking-tight text-slate-950">
            {value}
          </p>
          <p className="mt-2 text-xs leading-5 text-slate-500">{description}</p>
        </div>
        <span
          className={`flex size-10 shrink-0 items-center justify-center rounded-xl ${
            unavailable ? "bg-slate-100 text-slate-400" : "bg-teal-50 text-teal-800"
          }`}
        >
          {icon}
        </span>
      </CardContent>
    </Card>
  );
}

function formatDate(value: string | null): string {
  if (!value) {
    return "Not available";
  }
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

export function OverviewPage() {
  const [totalLeads, setTotalLeads] = useState<number | null>(null);
  const [activeRules, setActiveRules] = useState<number | null>(null);
  const [importResult, setImportResult] = useState<ImportResult | null>(null);
  const [importUnavailable, setImportUnavailable] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadOverview = useCallback(async () => {
    const [leadResponse, rulesResponse] = await Promise.allSettled([
      apiRequest<LeadSearchResponse>("leads?page=1&page_size=1"),
      apiRequest<ScoringRule[]>("scoring/rules"),
    ]);

    if (leadResponse.status === "fulfilled") {
      setTotalLeads(leadResponse.value.pagination.total);
    }
    if (rulesResponse.status === "fulfilled") {
      setActiveRules(rulesResponse.value.filter((rule) => rule.is_active).length);
    }
    const failures = [leadResponse, rulesResponse].filter(
      (result) => result.status === "rejected",
    );
    if (failures.length > 0) {
      const firstFailure = failures[0];
      setError(
        firstFailure.status === "rejected" && firstFailure.reason instanceof Error
          ? firstFailure.reason.message
          : "Some overview information could not be loaded.",
      );
    } else {
      setError(null);
    }

    const importId = window.sessionStorage.getItem("loqi.latestImportId");
    if (importId) {
      try {
        const latestImport = await apiRequest<ImportResult>(
          `imports/${encodeURIComponent(importId)}`,
        );
        setImportResult(latestImport);
        setImportUnavailable(false);
      } catch {
        setImportResult(null);
        setImportUnavailable(true);
      }
    } else {
      setImportResult(null);
      setImportUnavailable(false);
    }
    setLoading(false);
  }, []);

  const retryOverview = () => {
    setLoading(true);
    setError(null);
    void loadOverview();
  };

  useEffect(() => {
    // Overview state updates follow asynchronous API responses.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void loadOverview();
  }, [loadOverview]);

  return (
    <>
      <PageHeader
        eyebrow="Workspace overview"
        title="A clear view of your pipeline"
        description="Lead records, imports, and deterministic qualification for this workspace."
        actions={
          <>
            <Button
              variant="outline"
              nativeButton={false}
              render={<Link href="/leads" />}
              className="h-10 gap-2"
            >
              <UsersRound aria-hidden="true" />
              Search leads
            </Button>
            <Button
              nativeButton={false}
              render={<Link href="/imports" />}
              className="h-10 gap-2"
            >
              <FileUp aria-hidden="true" />
              Import CSV
            </Button>
          </>
        }
      />

      {error && (
        <div className="mb-5">
          <ErrorPanel message={error} onRetry={retryOverview} />
        </div>
      )}

      <section
        aria-label="Workspace metrics"
        className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4"
      >
        <SummaryCard
          label="Total leads"
          value={
            loading && totalLeads === null
              ? "—"
              : totalLeads === null
                ? "Unavailable"
                : totalLeads.toLocaleString()
          }
          description="Workspace total from the lead-search API."
          icon={<UsersRound aria-hidden="true" className="size-5" />}
        />
        <SummaryCard
          label="Active scoring rules"
          value={
            loading && activeRules === null
              ? "—"
              : activeRules === null
                ? "Unavailable"
                : String(activeRules)
          }
          description="Current active rules from workspace scoring."
          icon={<BarChart3 aria-hidden="true" className="size-5" />}
        />
        <SummaryCard
          label="Lead status distribution"
          value="Unavailable"
          description="The current API does not expose aggregate status counts."
          icon={<CircleHelp aria-hidden="true" className="size-5" />}
          unavailable
        />
        <SummaryCard
          label="Score distribution"
          value="Unavailable"
          description="The current API does not expose aggregate score counts."
          icon={<CircleHelp aria-hidden="true" className="size-5" />}
          unavailable
        />
      </section>

      <div className="mt-6 grid gap-5 xl:grid-cols-[minmax(0,1.35fr)_minmax(320px,0.65fr)]">
        <Card className="border-slate-200/80 shadow-sm shadow-slate-900/[0.02]">
          <CardHeader className="flex flex-row items-start justify-between gap-3 border-b border-slate-100 px-5 py-4">
            <div>
              <CardTitle className="text-base">Recent import</CardTitle>
              <CardDescription className="mt-1">
                Latest import started in this browser session.
              </CardDescription>
            </div>
            <Button
              variant="ghost"
              size="sm"
              nativeButton={false}
              render={<Link href="/imports" />}
              className="gap-1.5 text-teal-800"
            >
              View imports <ArrowRight aria-hidden="true" />
            </Button>
          </CardHeader>
          <CardContent className="p-5">
            {importResult ? (
              <div>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-3">
                    <span className="flex size-10 items-center justify-center rounded-xl bg-slate-100 text-slate-600">
                      <FileUp aria-hidden="true" className="size-5" />
                    </span>
                    <div>
                      <p className="text-sm font-medium text-slate-900">
                        Import {importResult.id.slice(0, 8)}
                      </p>
                      <p className="mt-0.5 text-xs text-slate-500">
                        {formatDate(importResult.created_at)}
                      </p>
                    </div>
                  </div>
                  <StatusBadge value={importResult.status} />
                </div>
                <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
                  {[
                    ["Rows", importResult.total_records],
                    ["Accepted", importResult.accepted_records],
                    ["Rejected", importResult.rejected_records],
                    ["Duplicates", importResult.duplicate_records],
                  ].map(([label, count]) => (
                    <div key={label} className="rounded-lg bg-slate-50 p-3">
                      <p className="text-xs text-slate-500">{label}</p>
                      <p className="mt-1 text-lg font-semibold text-slate-900">{count}</p>
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <EmptyState
                icon={<ArrowDownToLine aria-hidden="true" className="size-5" />}
                title={importUnavailable ? "Import history unavailable" : "No import in this session"}
                description={
                  importUnavailable
                    ? "The saved import could not be retrieved from the workspace API."
                    : "The API does not provide an import-history list. Start a CSV import to see its actual result here."
                }
                action={
                  <Button
                    nativeButton={false}
                    render={<Link href="/imports" />}
                    className="gap-2"
                  >
                    <FileUp aria-hidden="true" />
                    Start an import
                  </Button>
                }
              />
            )}
          </CardContent>
        </Card>

        <Card className="border-slate-200/80 shadow-sm shadow-slate-900/[0.02]">
          <CardHeader className="border-b border-slate-100 px-5 py-4">
            <CardTitle className="text-base">Get started</CardTitle>
            <CardDescription className="mt-1">
              Work with the capabilities already available in this workspace.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 p-3">
            <Link
              href="/imports"
              className="flex items-center gap-3 rounded-lg p-3 transition-colors hover:bg-slate-50"
            >
              <span className="flex size-9 items-center justify-center rounded-lg bg-teal-50 text-teal-800">
                <FileUp aria-hidden="true" className="size-[18px]" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-medium text-slate-900">Import a CSV</span>
                <span className="mt-0.5 block text-xs text-slate-500">
                  Map company and contact fields.
                </span>
              </span>
              <ArrowRight aria-hidden="true" className="size-4 text-slate-400" />
            </Link>
            <Link
              href="/leads"
              className="flex items-center gap-3 rounded-lg p-3 transition-colors hover:bg-slate-50"
            >
              <span className="flex size-9 items-center justify-center rounded-lg bg-slate-100 text-slate-700">
                <Building2 aria-hidden="true" className="size-[18px]" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-medium text-slate-900">
                  Search the workspace
                </span>
                <span className="mt-0.5 block text-xs text-slate-500">
                  Filter and review existing lead records.
                </span>
              </span>
              <ArrowRight aria-hidden="true" className="size-4 text-slate-400" />
            </Link>
            <Link
              href="/scoring"
              className="flex items-center gap-3 rounded-lg p-3 transition-colors hover:bg-slate-50"
            >
              <span className="flex size-9 items-center justify-center rounded-lg bg-amber-50 text-amber-800">
                <BarChart3 aria-hidden="true" className="size-[18px]" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-medium text-slate-900">
                  Configure scoring
                </span>
                <span className="mt-0.5 block text-xs text-slate-500">
                  Use deterministic rules and thresholds.
                </span>
              </span>
              <ArrowRight aria-hidden="true" className="size-4 text-slate-400" />
            </Link>
          </CardContent>
        </Card>
      </div>
    </>
  );
}
