"use client";

import {
  AlertCircle,
  Check,
  FileSpreadsheet,
  FileUp,
  RefreshCw,
  Upload,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { toast } from "sonner";
import { apiRequest } from "@/lib/api/client";
import type { ImportResult } from "@/lib/api/types";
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
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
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
import { csvFields, MAX_CSV_BYTES, parseCsvHeader, type CsvField } from "@/features/imports/csv-mapping";

const importFormSchema = z.object({
  duplicate_policy: z.enum(["skip", "update", "report_conflict"]),
  data_source_id: z.string().optional(),
});

type ImportFormValues = z.infer<typeof importFormSchema>;

const pageSize = 25;

function formatBytes(bytes: number): string {
  return bytes >= 1024 * 1024
    ? `${(bytes / (1024 * 1024)).toFixed(1)} MB`
    : `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

function formatDate(value: string | null): string {
  return value
    ? new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(
        new Date(value),
      )
    : "Not available";
}

export function ImportPage() {
  const fileInput = useRef<HTMLInputElement>(null);
  const idempotencyKey = useRef<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [headers, setHeaders] = useState<string[]>([]);
  const [mapping, setMapping] = useState<Partial<Record<CsvField, string>>>({});
  const [fileError, setFileError] = useState<string | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [resultError, setResultError] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [resultPage, setResultPage] = useState(1);
  const form = useForm<ImportFormValues>({
    resolver: zodResolver(importFormSchema),
    defaultValues: { duplicate_policy: "skip", data_source_id: "" },
  });

  const selectFile = useCallback(async (selected: File | undefined) => {
    setFileError(null);
    setResult(null);
    setUploadError(null);
    setResultError(null);
    setHeaders([]);
    setMapping({});
    idempotencyKey.current = null;
    if (!selected) {
      setFile(null);
      return;
    }
    if (!selected.name.toLowerCase().endsWith(".csv")) {
      setFile(null);
      setFileError("Choose a CSV file. Excel files are not supported by this import API.");
      return;
    }
    if (selected.size > MAX_CSV_BYTES) {
      setFile(null);
      setFileError("This file exceeds the API's 10 MiB upload limit.");
      return;
    }
    setFile(selected);
    try {
      const firstHeaders = parseCsvHeader(await selected.text()).filter(Boolean);
      if (firstHeaders.length === 0) {
        setFileError("The CSV header row is empty.");
      } else {
        setHeaders(firstHeaders);
      }
    } catch {
      setFileError("The CSV header could not be read. The API accepts UTF-8 CSV files.");
    }
  }, []);

  const loadImport = useCallback(async (batchId: string) => {
    try {
      const current = await apiRequest<ImportResult>(
        `imports/${encodeURIComponent(batchId)}`,
      );
      setResultError(null);
      setResult(current);
      setResultPage(1);
      window.sessionStorage.setItem("loqi.latestImportId", current.id);
    } catch (error) {
      setResultError(
        error instanceof Error ? error.message : "The import result could not be retrieved.",
      );
    }
  }, []);

  useEffect(() => {
    const batchId = window.sessionStorage.getItem("loqi.latestImportId");
    if (batchId) {
      // Import data is fetched asynchronously and updated after the API response.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      void loadImport(batchId);
    }
  }, [loadImport]);

  const submitImport = async (values: ImportFormValues) => {
    setUploadError(null);
    setResultError(null);
    if (!file) {
      setFileError("Choose a CSV file before submitting.");
      return;
    }
    const selectedMapping = Object.fromEntries(
      Object.entries(mapping).filter((entry): entry is [string, string] => Boolean(entry[1])),
    );
    if (Object.keys(selectedMapping).length === 0) {
      setFileError("Map at least one CSV column before submitting.");
      return;
    }

    idempotencyKey.current ??= crypto.randomUUID();
    const formData = new FormData();
    formData.append("file", file);
    formData.append("column_mapping", JSON.stringify(selectedMapping));
    formData.append("duplicate_policy", values.duplicate_policy);
    if (values.data_source_id?.trim()) {
      formData.append("data_source_id", values.data_source_id.trim());
    }

    setUploading(true);
    try {
      const submitted = await apiRequest<ImportResult>("imports", {
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey.current },
        body: formData,
      });
      window.sessionStorage.setItem("loqi.latestImportId", submitted.id);
      setResult(submitted);
      setResultPage(1);
      toast.success(
        submitted.status === "failed" ? "Import finished with a file error" : "CSV import submitted",
      );
      await loadImport(submitted.id);
    } catch (error) {
      setUploadError(
        error instanceof Error ? error.message : "The CSV import could not be submitted.",
      );
    } finally {
      setUploading(false);
    }
  };

  const rowResults = result?.row_results ?? [];
  const totalResultPages = Math.max(1, Math.ceil(rowResults.length / pageSize));
  const visibleRows = rowResults.slice((resultPage - 1) * pageSize, resultPage * pageSize);

  return (
    <>
      <PageHeader
        eyebrow="Data ingestion"
        title="Import a CSV"
        description="Map a UTF-8 CSV file to the workspace's company and contact fields."
      />

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.25fr)_minmax(300px,0.75fr)]">
        <Card className="border-slate-200/80 shadow-sm shadow-slate-900/[0.02]">
          <CardHeader className="border-b border-slate-100 px-5 py-4">
            <CardTitle className="text-base">Upload and map columns</CardTitle>
            <CardDescription className="mt-1">
              CSV only · 10 MiB maximum · up to 10,000 data rows
            </CardDescription>
          </CardHeader>
          <CardContent className="p-5">
            <form
              onSubmit={(event) => void form.handleSubmit(submitImport)(event)}
              className="space-y-6"
            >
              <input
                ref={fileInput}
                type="file"
                accept=".csv,text/csv"
                className="sr-only"
                onChange={(event) => void selectFile(event.currentTarget.files?.[0])}
                aria-label="Choose a CSV file"
              />
              <button
                type="button"
                onClick={() => fileInput.current?.click()}
                onDragOver={(event) => event.preventDefault()}
                onDrop={(event) => {
                  event.preventDefault();
                  void selectFile(event.dataTransfer.files[0]);
                }}
                className="flex min-h-40 w-full flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-slate-50/60 px-5 py-6 text-center transition-colors hover:border-teal-400 hover:bg-teal-50/30 focus-visible:ring-2 focus-visible:ring-teal-700"
              >
                <span className="flex size-11 items-center justify-center rounded-xl bg-white text-teal-800 shadow-sm">
                  <Upload aria-hidden="true" className="size-5" />
                </span>
                <span className="mt-3 text-sm font-semibold text-slate-800">
                  {file ? file.name : "Drop a CSV file here, or browse"}
                </span>
                <span className="mt-1 text-xs text-slate-500">
                  {file ? `${formatBytes(file.size)} · ${headers.length} columns detected` : "UTF-8 CSV up to 10 MiB"}
                </span>
              </button>
              {fileError && (
                <p role="alert" className="flex items-center gap-2 text-sm text-rose-700">
                  <AlertCircle aria-hidden="true" className="size-4" />
                  {fileError}
                </p>
              )}

              {headers.length > 0 && (
                <section aria-labelledby="mapping-heading">
                  <div className="mb-3 flex items-center justify-between gap-3">
                    <div>
                      <h3 id="mapping-heading" className="text-sm font-semibold text-slate-900">
                        Column mapping
                      </h3>
                      <p className="mt-1 text-xs text-slate-500">
                        Unmapped columns are ignored. The API validates each row.
                      </p>
                    </div>
                    <span className="text-xs text-slate-500">{headers.length} source columns</span>
                  </div>
                  <div className="max-h-[430px] space-y-4 overflow-y-auto rounded-xl border border-slate-200 p-4">
                    {(["Company", "Contact"] as const).map((group) => (
                      <div key={group}>
                        <h4 className="mb-2 text-xs font-semibold tracking-wide text-slate-500 uppercase">
                          {group}
                        </h4>
                        <div className="grid gap-x-4 gap-y-3 sm:grid-cols-2">
                          {csvFields
                            .filter((field) => field.group === group)
                            .map((field) => (
                              <Field key={field.key} id={`mapping-${field.key}`} label={field.label}>
                                <select
                                  id={`mapping-${field.key}`}
                                  className="control-select h-9 w-full"
                                  value={mapping[field.key] ?? ""}
                                  onChange={(event) =>
                                    setMapping((current) => ({
                                      ...current,
                                      [field.key]: event.target.value,
                                    }))
                                  }
                                >
                                  <option value="">Do not map</option>
                                  {headers.map((header, index) => (
                                    <option key={`${index}-${header}`} value={header}>
                                      {header}
                                    </option>
                                  ))}
                                </select>
                              </Field>
                            ))}
                        </div>
                      </div>
                    ))}
                  </div>
                </section>
              )}

              <div className="grid gap-4 sm:grid-cols-2">
                <Field
                  id="duplicate-policy"
                  label="Duplicate policy"
                  hint="Choose how matching company or contact records are handled."
                  error={form.formState.errors.duplicate_policy?.message}
                >
                  <select
                    id="duplicate-policy"
                    className="control-select h-10 w-full"
                    {...form.register("duplicate_policy")}
                  >
                    <option value="skip">Skip existing matches</option>
                    <option value="update">Update supplied fields</option>
                    <option value="report_conflict">Report conflicts</option>
                  </select>
                </Field>
                <Field
                  id="data-source-id"
                  label="Data source ID (optional)"
                  hint="Leave blank to use the workspace's CSV upload source."
                  error={form.formState.errors.data_source_id?.message}
                >
                  <Input
                    id="data-source-id"
                    placeholder="UUID"
                    className="h-10"
                    {...form.register("data_source_id")}
                  />
                </Field>
              </div>

              {uploadError && <ErrorPanel message={uploadError} compact />}
              <div className="flex flex-col-reverse gap-3 border-t border-slate-100 pt-4 sm:flex-row sm:items-center sm:justify-between">
                <p className="text-xs leading-5 text-slate-500">
                  Imports run synchronously. A successful response is returned only after the API processes the file.
                </p>
                <Button type="submit" disabled={uploading} className="h-10 gap-2">
                  {uploading ? (
                    <RefreshCw aria-hidden="true" className="animate-spin" />
                  ) : (
                    <FileUp aria-hidden="true" />
                  )}
                  {uploading ? "Importing…" : "Import CSV"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        <Card className="h-fit border-slate-200/80 shadow-sm shadow-slate-900/[0.02]">
          <CardHeader className="border-b border-slate-100 px-5 py-4">
            <CardTitle className="text-base">Import requirements</CardTitle>
            <CardDescription className="mt-1">
              These limits are enforced by the Django import API.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 p-5">
            {[
              ["CSV format", "UTF-8 text with a header row. Excel files are not accepted."],
              ["File size", "Up to 10 MiB."],
              ["Rows", "Up to 10,000 data rows per file."],
              ["Mapping", "Map at least one supported field to an exact CSV header."],
              ["Retry safety", "A request idempotency key protects a repeated submission in this page session."],
            ].map(([label, description]) => (
              <div key={label} className="flex gap-3">
                <Check aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-teal-700" />
                <div>
                  <p className="text-sm font-medium text-slate-800">{label}</p>
                  <p className="mt-1 text-xs leading-5 text-slate-500">{description}</p>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>

      <section className="mt-6" aria-labelledby="import-result-heading">
        <Card className="border-slate-200/80 shadow-sm shadow-slate-900/[0.02]">
          <CardHeader className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-4">
            <div>
              <CardTitle id="import-result-heading" className="text-base">
                Import result
              </CardTitle>
              <CardDescription className="mt-1">
                Row outcomes are retrieved from the API using the returned import ID.
              </CardDescription>
            </div>
            {result && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="gap-2"
                onClick={() => void loadImport(result.id)}
              >
                <RefreshCw aria-hidden="true" />
                Refresh result
              </Button>
            )}
          </CardHeader>
          <CardContent className="p-5">
            {resultError && (
              <div className="mb-4">
                <ErrorPanel
                  message={resultError}
                  onRetry={() => {
                    const batchId = result?.id ?? window.sessionStorage.getItem("loqi.latestImportId");
                    if (batchId) {
                      void loadImport(batchId);
                    }
                  }}
                />
              </div>
            )}
            {result ? (
              <>
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div className="flex items-center gap-3">
                    <span className="flex size-10 items-center justify-center rounded-xl bg-slate-100 text-slate-600">
                      <FileSpreadsheet aria-hidden="true" className="size-5" />
                    </span>
                    <div>
                      <p className="text-sm font-semibold text-slate-900">
                        Import {result.id.slice(0, 8)}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">{formatDate(result.created_at)}</p>
                    </div>
                  </div>
                  <StatusBadge value={result.status} />
                </div>
                <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
                  {[
                    ["Total rows", result.total_records],
                    ["Accepted", result.accepted_records],
                    ["Rejected", result.rejected_records],
                    ["Duplicates", result.duplicate_records],
                  ].map(([label, count]) => (
                    <div key={label} className="rounded-lg bg-slate-50 p-3">
                      <p className="text-xs text-slate-500">{label}</p>
                      <p className="mt-1 text-lg font-semibold text-slate-900">{count}</p>
                    </div>
                  ))}
                </div>
                {rowResults.length > 0 ? (
                  <div className="mt-5">
                    <h3 className="mb-2 text-sm font-semibold text-slate-900">Row outcomes</h3>
                    <Table>
                      <TableHeader>
                        <TableRow className="border-slate-100 hover:bg-transparent">
                          <TableHead>Row</TableHead>
                          <TableHead>Status</TableHead>
                          <TableHead>Issue</TableHead>
                          <TableHead>Fields</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {visibleRows.map((row) => (
                          <TableRow key={`${row.row_number}-${row.code}`} className="border-slate-100">
                            <TableCell className="font-mono text-xs">{row.row_number}</TableCell>
                            <TableCell><StatusBadge value={row.status} /></TableCell>
                            <TableCell className="max-w-[360px] whitespace-normal">
                              <p className="text-sm text-slate-700">{row.message}</p>
                              <p className="mt-1 font-mono text-[11px] text-slate-400">{row.code}</p>
                            </TableCell>
                            <TableCell className="text-xs text-slate-500">
                              {row.fields.join(", ") || "—"}
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                    <div className="mt-3 flex items-center justify-between text-xs text-slate-500">
                      <span>
                        Showing {(resultPage - 1) * pageSize + 1}–
                        {Math.min(resultPage * pageSize, rowResults.length)} of {rowResults.length}
                      </span>
                      <div className="flex items-center gap-2">
                        <Button
                          variant="outline"
                          size="sm"
                          disabled={resultPage <= 1}
                          onClick={() => setResultPage((current) => Math.max(1, current - 1))}
                        >
                          Previous
                        </Button>
                        <span>{resultPage} / {totalResultPages}</span>
                        <Button
                          variant="outline"
                          size="sm"
                          disabled={resultPage >= totalResultPages}
                          onClick={() => setResultPage((current) => Math.min(totalResultPages, current + 1))}
                        >
                          Next
                        </Button>
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="mt-4">
                    <EmptyState
                      icon={<Check aria-hidden="true" className="size-5" />}
                      title="No row issues reported"
                      description="The API returned no rejected or duplicate row outcomes for this import."
                    />
                  </div>
                )}
              </>
            ) : (
              <EmptyState
                icon={<FileSpreadsheet aria-hidden="true" className="size-5" />}
                title="No import result yet"
                description="Submit a CSV to see the actual accepted, rejected, and duplicate rows returned by the API."
              />
            )}
          </CardContent>
        </Card>
      </section>
    </>
  );
}
