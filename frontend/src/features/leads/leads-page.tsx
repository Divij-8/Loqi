"use client";

import {
  ArrowDownWideNarrow,
  ArrowUpDown,
  Building2,
  ChevronLeft,
  ChevronRight,
  Filter,
  RotateCcw,
  Search,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { ApiError, apiRequest } from "@/lib/api/client";
import type { Lead, LeadScore, LeadSearchResponse } from "@/lib/api/types";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorPanel } from "@/components/ui/error-panel";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { LoadingBlock } from "@/components/ui/loading-block";
import { PageHeader } from "@/components/ui/page-header";
import { StatusBadge } from "@/components/ui/status-badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  initialLeadFilters,
  searchLeads,
  type LeadFilters,
} from "@/features/leads/lead-search";

const sortFields = [
  ["created_at", "Created date"],
  ["updated_at", "Updated date"],
  ["lead_status", "Lead status"],
  ["company_name", "Company name"],
  ["company_domain", "Company domain"],
  ["industry", "Industry"],
  ["company_size", "Company size"],
  ["contact_name", "Contact name"],
];

const advancedFields: Array<[keyof LeadFilters, string]> = [
  ["domain", "Domain"],
  ["industry", "Industry"],
  ["country", "Country"],
  ["state", "State / region"],
  ["city", "City"],
  ["company_size", "Company size"],
  ["email", "Email address"],
  ["job_title", "Job title"],
  ["department", "Department"],
  ["data_source_id", "Data source ID"],
  ["created_from", "Created from"],
  ["created_to", "Created to"],
  ["updated_from", "Updated from"],
  ["updated_to", "Updated to"],
];

function contactName(lead: Lead): string {
  const contact = lead.contact;
  if (!contact) {
    return "No contact";
  }
  return (
    contact.full_name ||
    [contact.first_name, contact.last_name].filter(Boolean).join(" ") ||
    "Unnamed contact"
  );
}

function companyName(lead: Lead): string {
  return lead.company?.name ?? "Unnamed company";
}

function formatDate(value: string | undefined): string {
  if (!value) {
    return "—";
  }
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(
    new Date(value),
  );
}

async function loadScores(
  leads: Lead[],
  signal: AbortSignal,
): Promise<Record<string, LeadScore | null>> {
  const scores: Record<string, LeadScore | null> = {};
  let nextIndex = 0;
  const worker = async () => {
    while (nextIndex < leads.length && !signal.aborted) {
      const lead = leads[nextIndex];
      nextIndex += 1;
      try {
        scores[lead.id] = await apiRequest<LeadScore>(
          `leads/${encodeURIComponent(lead.id)}/score`,
          { signal },
        );
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) {
          scores[lead.id] = null;
          continue;
        }
        throw error;
      }
    }
  };
  await Promise.all(
    Array.from({ length: Math.min(4, leads.length) }, () => worker()),
  );
  return scores;
}

function LeadDetails({
  lead,
  score,
  loading,
  onScore,
  scoring,
  error,
}: {
  lead: Lead | null;
  score: LeadScore | null | undefined;
  loading: boolean;
  onScore: () => void;
  scoring: boolean;
  error: string | null;
}) {
  if (!lead) {
    return null;
  }

  return (
    <DialogContent className="max-h-[88dvh] max-w-2xl overflow-y-auto p-0">
      <DialogHeader className="border-b border-slate-100 px-6 py-5">
        <p className="text-xs font-semibold tracking-[0.12em] text-teal-700 uppercase">
          Lead record
        </p>
        <DialogTitle className="pr-8 text-xl">{companyName(lead)}</DialogTitle>
        <p className="text-sm text-slate-500">{lead.company?.domain ?? "Company domain unavailable"}</p>
      </DialogHeader>
      <div className="space-y-6 px-6 py-5">
        <section>
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-900">Company</h3>
            <StatusBadge value={lead.status} />
          </div>
          <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
            {[
              ["Industry", lead.company?.industry],
              ["Sub-industry", lead.company?.sub_industry],
              ["Company size", lead.company?.company_size],
              ["Employees", lead.company?.employee_count?.toLocaleString()],
              ["Location", [lead.company?.city, lead.company?.state, lead.company?.country].filter(Boolean).join(", ")],
              ["Website", lead.company?.website],
            ].map(([label, value]) => (
              <div key={label}>
                <dt className="text-xs text-slate-500">{label}</dt>
                <dd className="mt-1 break-words text-sm text-slate-800">{value || "—"}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section className="border-t border-slate-100 pt-5">
          <h3 className="mb-3 text-sm font-semibold text-slate-900">Contact</h3>
          {lead.contact ? (
            <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
              {[
                ["Name", contactName(lead)],
                ["Job title", lead.contact.job_title],
                ["Email", lead.contact.business_email],
                ["Department", lead.contact.department],
                ["Seniority", lead.contact.seniority],
                ["Phone", lead.contact.phone_number],
              ].map(([label, value]) => (
                <div key={label}>
                  <dt className="text-xs text-slate-500">{label}</dt>
                  <dd className="mt-1 break-words text-sm text-slate-800">{value || "—"}</dd>
                </div>
              ))}
            </dl>
          ) : (
            <p className="text-sm text-slate-500">No contact is associated with this lead.</p>
          )}
        </section>

        <section className="border-t border-slate-100 pt-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">Deterministic score</h3>
              <p className="mt-1 text-xs text-slate-500">
                Retrieved from this lead&apos;s existing score endpoint.
              </p>
            </div>
            <Button onClick={onScore} disabled={scoring} size="sm" className="gap-2">
              <ArrowDownWideNarrow aria-hidden="true" />
              {scoring ? "Scoring…" : score ? "Refresh score" : "Score lead"}
            </Button>
          </div>
          {error && <ErrorPanel message={error} compact />}
          {loading ? (
            <LoadingBlock rows={2} />
          ) : score ? (
            <div className="rounded-xl border border-slate-200 bg-slate-50/80 p-4">
              <div className="flex flex-wrap items-end justify-between gap-3">
                <div className="flex items-baseline gap-2">
                  <span className="text-3xl font-semibold tracking-tight text-slate-950">
                    {score.score}
                  </span>
                  <span className="text-sm text-slate-500">/ 100</span>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge value={score.category} />
                  {score.stale && <span className="text-xs font-medium text-amber-700">Stale</span>}
                </div>
              </div>
              <p className="mt-1 text-xs text-slate-500">
                {score.qualification_status.replaceAll("_", " ")} · Scored{" "}
                {formatDate(score.scored_at)}
              </p>
              <div className="mt-4 space-y-3">
                {score.explanation.length === 0 ? (
                  <p className="text-sm text-slate-500">No scoring rules were evaluated.</p>
                ) : (
                  score.explanation.map((item) => (
                    <div key={item.rule_id} className="border-t border-slate-200 pt-3">
                      <div className="flex items-center justify-between gap-3">
                        <p className="text-sm font-medium text-slate-800">{item.name}</p>
                        <span className="text-xs font-semibold text-slate-600">
                          {item.points_awarded} pts
                        </span>
                      </div>
                      <p className="mt-1 text-xs leading-5 text-slate-500">
                        {item.explanation}
                      </p>
                    </div>
                  ))
                )}
              </div>
            </div>
          ) : (
            <p className="rounded-xl border border-dashed border-slate-300 px-4 py-5 text-sm text-slate-500">
              {loading ? "Loading score…" : "This lead has no saved score yet."}
            </p>
          )}
        </section>

        <section className="border-t border-slate-100 pt-5">
          <h3 className="mb-3 text-sm font-semibold text-slate-900">Record details</h3>
          <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
            <div>
              <dt className="text-xs text-slate-500">Lead ID</dt>
              <dd className="mt-1 break-all font-mono text-xs text-slate-700">{lead.id}</dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Source</dt>
              <dd className="mt-1 text-sm text-slate-800">
                {lead.data_source?.name ?? "Not specified"}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Created</dt>
              <dd className="mt-1 text-sm text-slate-800">{formatDate(lead.created_at)}</dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Updated</dt>
              <dd className="mt-1 text-sm text-slate-800">{formatDate(lead.updated_at)}</dd>
            </div>
          </dl>
        </section>
      </div>
    </DialogContent>
  );
}

export function LeadsPage() {
  const [formFilters, setFormFilters] = useState<LeadFilters>(initialLeadFilters);
  const [appliedFilters, setAppliedFilters] = useState<LeadFilters>(initialLeadFilters);
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<LeadSearchResponse | null>(null);
  const [scores, setScores] = useState<Record<string, LeadScore | null>>({});
  const [loading, setLoading] = useState(true);
  const [scoreLoading, setScoreLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [scoreError, setScoreError] = useState<string | null>(null);
  const [selectedLead, setSelectedLead] = useState<Lead | null>(null);
  const [scoringLeadId, setScoringLeadId] = useState<string | null>(null);
  const searchUrl = useMemo(
    () => `${page}:${JSON.stringify(appliedFilters)}`,
    [appliedFilters, page],
  );

  const loadResults = useCallback(
    async (signal: AbortSignal) => {
      try {
        const nextResult = await searchLeads(appliedFilters, page, signal);
        if (signal.aborted) {
          return;
        }
        setResult(nextResult);
        setScores({});
        setLoading(false);
        setScoreLoading(nextResult.items.length > 0);
        if (nextResult.items.length > 0) {
          try {
            const nextScores = await loadScores(nextResult.items, signal);
            if (!signal.aborted) {
              setScores(nextScores);
            }
          } catch (scoreLoadError) {
            if (!signal.aborted) {
              setScoreError(
                scoreLoadError instanceof Error
                  ? scoreLoadError.message
                  : "Lead scores could not be loaded.",
              );
            }
          } finally {
            if (!signal.aborted) {
              setScoreLoading(false);
            }
          }
        }
      } catch (loadError) {
        if (!signal.aborted) {
          setError(
            loadError instanceof Error ? loadError.message : "Lead search failed.",
          );
          setLoading(false);
        }
      }
    },
    [appliedFilters, page],
  );

  useEffect(() => {
    const controller = new AbortController();
    // Search state updates follow the asynchronous API responses.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void loadResults(controller.signal);
    return () => controller.abort();
  }, [loadResults, searchUrl]);

  const setFilter = (key: keyof LeadFilters, value: string) => {
    setFormFilters((current) => ({ ...current, [key]: value }));
  };

  const applyFilters = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setLoading(true);
    setError(null);
    setScoreError(null);
    setAppliedFilters(formFilters);
    setPage(1);
  };

  const resetFilters = () => {
    setLoading(true);
    setError(null);
    setScoreError(null);
    setFormFilters(initialLeadFilters);
    setAppliedFilters(initialLeadFilters);
    setPage(1);
  };

  const submitSortChange = (key: "sort_by" | "sort_order" | "page_size", value: string) => {
    setLoading(true);
    setError(null);
    setScoreError(null);
    const updated = { ...appliedFilters, [key]: value };
    setAppliedFilters(updated);
    setFormFilters((current) => ({ ...current, [key]: value }));
    setPage(1);
  };

  const scoreSelectedLead = async () => {
    if (!selectedLead) {
      return;
    }
    setScoringLeadId(selectedLead.id);
    setScoreError(null);
    try {
      const scored = await apiRequest<LeadScore>(
        `leads/${encodeURIComponent(selectedLead.id)}/score`,
        { method: "POST" },
      );
      setScores((current) => ({ ...current, [selectedLead.id]: scored }));
      toast.success("Lead score updated");
    } catch (scoreRequestError) {
      setScoreError(
        scoreRequestError instanceof Error
          ? scoreRequestError.message
          : "The lead could not be scored.",
      );
    } finally {
      setScoringLeadId(null);
    }
  };

  const changePage = (pageNumber: number) => {
    setLoading(true);
    setError(null);
    setScoreError(null);
    setPage(pageNumber);
  };

  const hasFilters = Object.entries(appliedFilters).some(
    ([key, value]) =>
      Boolean(value) &&
      !["page_size", "sort_by", "sort_order"].includes(key),
  );
  const pagination = result?.pagination;
  const selectedScore = selectedLead ? scores[selectedLead.id] : undefined;

  return (
    <>
      <PageHeader
        eyebrow="Workspace data"
        title="Leads"
        description="Search and qualify records in the authenticated workspace."
        actions={
          <div className="flex items-center gap-2 text-sm text-slate-500">
            <span className="size-2 rounded-full bg-emerald-500" />
            {pagination ? `${pagination.total.toLocaleString()} records` : "Workspace search"}
          </div>
        }
      />

      <Card className="border-slate-200/80 shadow-sm shadow-slate-900/[0.02]">
        <CardHeader className="flex flex-col gap-4 border-b border-slate-100 px-4 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-5">
          <CardTitle className="flex items-center gap-2 text-base">
            <Search aria-hidden="true" className="size-4 text-slate-400" />
            Lead search
          </CardTitle>
          <div className="flex flex-wrap items-center gap-2">
            <label className="sr-only" htmlFor="lead-sort">
              Sort leads by
            </label>
            <select
              id="lead-sort"
              aria-label="Sort leads by"
              className="control-select h-9 min-w-36"
              value={appliedFilters.sort_by}
              onChange={(event) => submitSortChange("sort_by", event.target.value)}
            >
              {sortFields.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
            <Button
              variant="outline"
              size="icon"
              aria-label={`Sort ${appliedFilters.sort_order === "desc" ? "ascending" : "descending"}`}
              onClick={() =>
                submitSortChange(
                  "sort_order",
                  appliedFilters.sort_order === "desc" ? "asc" : "desc",
                )
              }
            >
              {appliedFilters.sort_order === "desc" ? (
                <ArrowDownWideNarrow aria-hidden="true" />
              ) : (
                <ArrowUpDown aria-hidden="true" />
              )}
            </Button>
            <label className="sr-only" htmlFor="lead-page-size">
              Results per page
            </label>
            <select
              id="lead-page-size"
              aria-label="Results per page"
              className="control-select h-9 w-[92px]"
              value={appliedFilters.page_size}
              onChange={(event) => submitSortChange("page_size", event.target.value)}
            >
              {[25, 50, 100].map((size) => (
                <option key={size} value={size}>
                  {size} / page
                </option>
              ))}
            </select>
          </div>
        </CardHeader>
        <CardContent className="p-4 sm:p-5">
          <form onSubmit={applyFilters} className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_180px_auto]">
              <Field id="filter-company-name" label="Company">
                <div className="relative">
                  <Search aria-hidden="true" className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-slate-400" />
                  <Input
                    id="filter-company-name"
                    value={formFilters.company_name}
                    onChange={(event) => setFilter("company_name", event.target.value)}
                    placeholder="Search company name"
                    className="h-10 pl-9"
                  />
                </div>
              </Field>
              <Field id="filter-contact-name" label="Contact">
                <Input
                  id="filter-contact-name"
                  value={formFilters.contact_name}
                  onChange={(event) => setFilter("contact_name", event.target.value)}
                  placeholder="Name"
                  className="h-10"
                />
              </Field>
              <Field id="filter-lead-status" label="Lead status">
                <select
                  id="filter-lead-status"
                  className="control-select h-10 w-full"
                  value={formFilters.lead_status}
                  onChange={(event) => setFilter("lead_status", event.target.value)}
                >
                  <option value="">All statuses</option>
                  {["new", "in_progress", "converted", "closed", "archived"].map((status) => (
                    <option key={status} value={status}>
                      {status.replaceAll("_", " ")}
                    </option>
                  ))}
                </select>
              </Field>
              <div className="flex items-end gap-2">
                <Button type="submit" className="h-10 flex-1 gap-2">
                  <Search aria-hidden="true" />
                  Search
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="icon"
                  aria-label="Reset filters"
                  onClick={resetFilters}
                >
                  <RotateCcw aria-hidden="true" />
                </Button>
              </div>
            </div>

            <details className="group rounded-xl border border-slate-200 bg-slate-50/50">
              <summary className="flex cursor-pointer list-none items-center gap-2 px-4 py-3 text-sm font-medium text-slate-700 [&::-webkit-details-marker]:hidden">
                <SlidersHorizontal aria-hidden="true" className="size-4 text-slate-500" />
                More filters
                {hasFilters && (
                  <span className="ml-1 rounded-full bg-teal-100 px-2 py-0.5 text-[11px] font-semibold text-teal-800">
                    Active
                  </span>
                )}
                <Filter aria-hidden="true" className="ml-auto size-4 text-slate-400 transition-transform group-open:rotate-180" />
              </summary>
              <div className="grid gap-4 border-t border-slate-200 p-4 sm:grid-cols-2 lg:grid-cols-3">
                {advancedFields.map(([key, label]) => {
                  const isDate = key.endsWith("_from") || key.endsWith("_to");
                  return (
                    <Field key={key} id={`filter-${key}`} label={label}>
                      <Input
                        id={`filter-${key}`}
                        type={isDate ? "datetime-local" : "text"}
                        value={formFilters[key]}
                        onChange={(event) => setFilter(key, event.target.value)}
                        placeholder={key === "data_source_id" ? "UUID" : undefined}
                        className="h-9"
                      />
                    </Field>
                  );
                })}
                <Field id="filter-custom-entity" label="Custom field entity">
                  <select
                    id="filter-custom-entity"
                    className="control-select h-9 w-full"
                    value={formFilters.custom_field_entity}
                    onChange={(event) =>
                      setFilter("custom_field_entity", event.target.value)
                    }
                  >
                    <option value="">Choose entity</option>
                    {["lead", "company", "contact"].map((entity) => (
                      <option key={entity} value={entity}>
                        {entity}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field
                  id="filter-custom-key"
                  label="Custom field key"
                  hint="Enter all three custom-field filters together."
                >
                  <Input
                    id="filter-custom-key"
                    value={formFilters.custom_field_key}
                    onChange={(event) =>
                      setFilter("custom_field_key", event.target.value)
                    }
                    className="h-9"
                  />
                </Field>
                <Field id="filter-custom-value" label="Custom field value">
                  <Input
                    id="filter-custom-value"
                    value={formFilters.custom_field_value}
                    onChange={(event) =>
                      setFilter("custom_field_value", event.target.value)
                    }
                    className="h-9"
                  />
                </Field>
              </div>
            </details>
          </form>

          {scoreError && (
            <div className="mt-4">
              <ErrorPanel message={scoreError} compact />
            </div>
          )}
          {error && (
            <div className="mt-4">
              <ErrorPanel message={error} onRetry={() => {
                const controller = new AbortController();
                void loadResults(controller.signal);
              }} />
            </div>
          )}

          <div className="mt-5">
            {loading ? (
              <LoadingBlock rows={5} />
            ) : result && result.items.length === 0 ? (
              <EmptyState
                icon={<Building2 aria-hidden="true" className="size-5" />}
                title="No leads match these filters"
                description="Try a broader search or clear the current filters."
                action={
                  <Button variant="outline" onClick={resetFilters} className="gap-2">
                    <X aria-hidden="true" />
                    Clear filters
                  </Button>
                }
              />
            ) : result ? (
              <>
                <div className="md:hidden">
                  <div className="space-y-2">
                    {result.items.map((lead) => (
                      <button
                        key={lead.id}
                        type="button"
                        onClick={() => setSelectedLead(lead)}
                        className="w-full rounded-xl border border-slate-200 bg-white p-4 text-left transition-colors hover:border-teal-300 focus-visible:ring-2 focus-visible:ring-teal-700"
                      >
                        <div className="flex items-start justify-between gap-3">
                          <span className="min-w-0">
                            <span className="block truncate text-sm font-semibold text-slate-900">
                              {companyName(lead)}
                            </span>
                            <span className="mt-1 block truncate text-xs text-slate-500">
                              {lead.company?.domain ?? "Domain unavailable"}
                            </span>
                          </span>
                          <StatusBadge value={lead.status} />
                        </div>
                        <div className="mt-4 flex items-end justify-between gap-3">
                          <span>
                            <span className="block text-xs text-slate-500">Contact</span>
                            <span className="mt-1 block text-sm text-slate-800">{contactName(lead)}</span>
                          </span>
                          <span className="text-right">
                            <span className="block text-xs text-slate-500">Score</span>
                            {scores[lead.id] ? (
                              <span className="mt-1 flex items-center justify-end gap-1.5 text-sm font-semibold text-slate-900">
                                {scores[lead.id]?.score}
                                <StatusBadge value={scores[lead.id]?.category ?? "low"} />
                              </span>
                            ) : (
                              <span className="mt-1 block text-sm text-slate-500">
                                {scoreLoading ? "Loading…" : "Not scored"}
                              </span>
                            )}
                          </span>
                        </div>
                      </button>
                    ))}
                  </div>
                </div>

                <div className="hidden md:block">
                  <Table className="min-w-[830px]">
                    <TableHeader>
                      <TableRow className="border-slate-100 hover:bg-transparent">
                        <TableHead className="pl-4">Company</TableHead>
                        <TableHead>Contact</TableHead>
                        <TableHead>Status</TableHead>
                        <TableHead>Score</TableHead>
                        <TableHead>Updated</TableHead>
                        <TableHead className="pr-4 text-right">Details</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {result.items.map((lead) => (
                        <TableRow key={lead.id} className="border-slate-100">
                          <TableCell className="max-w-[260px] pl-4">
                            <button
                              type="button"
                              onClick={() => setSelectedLead(lead)}
                              className="text-left"
                            >
                              <span className="block truncate text-sm font-semibold text-slate-900 hover:text-teal-800">
                                {companyName(lead)}
                              </span>
                              <span className="mt-1 block truncate text-xs text-slate-500">
                                {lead.company?.domain ?? "—"}
                              </span>
                            </button>
                          </TableCell>
                          <TableCell className="max-w-[220px]">
                            <span className="block truncate text-sm text-slate-800">
                              {contactName(lead)}
                            </span>
                            <span className="mt-1 block truncate text-xs text-slate-500">
                              {lead.contact?.job_title ?? lead.contact?.business_email ?? "—"}
                            </span>
                          </TableCell>
                          <TableCell><StatusBadge value={lead.status} /></TableCell>
                          <TableCell>
                            {scores[lead.id] ? (
                              <span className="flex items-center gap-2">
                                <span className="font-semibold text-slate-900">{scores[lead.id]?.score}</span>
                                <StatusBadge value={scores[lead.id]?.category ?? "low"} />
                              </span>
                            ) : (
                              <span className="text-xs text-slate-500">
                                {scoreLoading ? "Loading…" : "Not scored"}
                              </span>
                            )}
                          </TableCell>
                          <TableCell className="text-xs text-slate-500">
                            {formatDate(lead.updated_at)}
                          </TableCell>
                          <TableCell className="pr-4 text-right">
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => setSelectedLead(lead)}
                            >
                              View
                            </Button>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
                <div className="mt-4 flex flex-col gap-3 border-t border-slate-100 pt-4 sm:flex-row sm:items-center sm:justify-between">
                  <p className="text-xs text-slate-500">
                    {pagination?.total
                      ? `Page ${pagination.page} of ${pagination.total_pages} · ${pagination.total.toLocaleString()} leads`
                      : "No results"}
                  </p>
                  <div className="flex items-center gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={!pagination || pagination.page <= 1}
                      onClick={() => changePage(Math.max(1, page - 1))}
                    >
                      <ChevronLeft aria-hidden="true" />
                      Previous
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={!pagination || pagination.page >= pagination.total_pages}
                      onClick={() =>
                        changePage(Math.min(pagination?.total_pages ?? page, page + 1))
                      }
                    >
                      Next
                      <ChevronRight aria-hidden="true" />
                    </Button>
                  </div>
                </div>
              </>
            ) : null}
          </div>
        </CardContent>
      </Card>

      <Dialog
        open={selectedLead !== null}
        onOpenChange={(open) => {
          if (!open) {
            setSelectedLead(null);
            setScoreError(null);
          }
        }}
      >
        {selectedLead && (
          <LeadDetails
            lead={selectedLead}
            score={selectedScore}
            loading={scoreLoading && selectedScore === undefined}
            onScore={() => void scoreSelectedLead()}
            scoring={scoringLeadId === selectedLead.id}
            error={scoreError}
          />
        )}
      </Dialog>
    </>
  );
}
