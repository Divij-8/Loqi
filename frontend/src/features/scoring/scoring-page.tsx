"use client";

import {
  AlertTriangle,
  Check,
  CircleHelp,
  Pencil,
  Plus,
  RefreshCw,
  ShieldCheck,
  ToggleLeft,
  Trash2,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { toast } from "sonner";
import { apiRequest } from "@/lib/api/client";
import type {
  ScoringConfiguration,
  ScoringConfigurationUpdate,
  ScoringField,
  ScoringOperator,
  ScoringRule,
  ScoringRuleCreate,
  ScoringRuleUpdate,
  ScoreBatchResponse,
} from "@/lib/api/types";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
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

const scoringFields = [
  "company.name",
  "company.domain",
  "company.industry",
  "company.sub_industry",
  "company.employee_count",
  "company.company_size",
  "company.country",
  "company.state",
  "company.city",
  "contact.first_name",
  "contact.last_name",
  "contact.full_name",
  "contact.job_title",
  "contact.department",
  "contact.seniority",
  "contact.business_email",
  "contact.phone_number",
  "lead.status",
  "lead.verification_status",
] as const satisfies readonly ScoringField[];

const scoringOperators = [
  "equals",
  "not_equals",
  "contains",
  "not_contains",
  "greater_than",
  "less_than",
  "in",
  "not_in",
  "is_empty",
  "is_not_empty",
] as const satisfies readonly ScoringOperator[];

const configurationSchema = z
  .object({
    medium_threshold: z.coerce.number().int().min(0).max(99),
    high_threshold: z.coerce.number().int().min(1).max(100),
  })
  .refine((value) => value.medium_threshold < value.high_threshold, {
    message: "High must be greater than medium.",
    path: ["high_threshold"],
  });

type ConfigurationFormInput = z.input<typeof configurationSchema>;
type ConfigurationFormValues = z.output<typeof configurationSchema>;

const ruleFormSchema = z
  .object({
    name: z.string().trim().min(1, "Enter a rule name.").max(100),
    description: z.string().max(1000),
    field: z.enum(scoringFields),
    operator: z.enum(scoringOperators),
    value: z.string(),
    points: z.coerce.number().int().min(0).max(100),
    priority: z.coerce.number().int().min(0).max(1_000_000),
    is_active: z.boolean(),
  })
  .refine(
    (value) =>
      ["is_empty", "is_not_empty"].includes(value.operator) ||
      value.value.trim().length > 0,
    {
      message: "Enter a comparison value for this operator.",
      path: ["value"],
    },
  );

type RuleFormInput = z.input<typeof ruleFormSchema>;
type RuleFormValues = z.output<typeof ruleFormSchema>;

function pretty(value: string): string {
  return value.replaceAll(".", " / ").replaceAll("_", " ");
}

function formatRuleValue(value: unknown): string {
  if (Array.isArray(value)) {
    return value.map(String).join(", ");
  }
  return value === null || value === undefined ? "" : String(value);
}

function toRuleValue(value: string, field: ScoringField, operator: ScoringOperator): unknown {
  if (operator === "is_empty" || operator === "is_not_empty") {
    return null;
  }
  const entries = ["in", "not_in"].includes(operator)
    ? value.split(",").map((item) => item.trim()).filter(Boolean)
    : undefined;
  const normalize = (item: string) =>
    field === "company.employee_count" ? Number(item) : item;
  if (entries) {
    return entries.map(normalize);
  }
  return normalize(value.trim());
}

function rulePayload(values: RuleFormValues): ScoringRuleCreate {
  return {
    name: values.name.trim(),
    description: values.description.trim() || null,
    field: values.field,
    operator: values.operator,
    value: toRuleValue(values.value, values.field, values.operator),
    points: values.points,
    priority: values.priority,
    is_active: values.is_active,
  };
}

function RuleEditor({
  rule,
  onSaved,
  onClose,
}: {
  rule: ScoringRule | null;
  onSaved: () => void;
  onClose: () => void;
}) {
  const [requestError, setRequestError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const form = useForm<RuleFormInput, unknown, RuleFormValues>({
    resolver: zodResolver(ruleFormSchema),
    defaultValues: {
      name: "",
      description: "",
      field: scoringFields[0],
      operator: "equals",
      value: "",
      points: 10,
      priority: 100,
      is_active: true,
    },
  });
  const { reset } = form;
  const operator = useWatch({ control: form.control, name: "operator" });

  useEffect(() => {
    if (rule) {
      const field = scoringFields.find((item) => item === rule.field) ?? scoringFields[0];
      const selectedOperator =
        scoringOperators.find((item) => item === rule.operator) ?? "equals";
      reset({
        name: rule.name,
        description: rule.description ?? "",
        field,
        operator: selectedOperator,
        value: formatRuleValue(rule.value),
        points: rule.points,
        priority: rule.priority,
        is_active: rule.is_active,
      });
    } else {
      reset({
        name: "",
        description: "",
        field: scoringFields[0],
        operator: "equals",
        value: "",
        points: 10,
        priority: 100,
        is_active: true,
      });
    }
  }, [reset, rule]);

  const submit = async (values: RuleFormValues) => {
    setRequestError(null);
    setSaving(true);
    const payload = rulePayload(values);
    try {
      if (rule) {
        const update: ScoringRuleUpdate = payload;
        await apiRequest<ScoringRule>(`scoring/rules/${encodeURIComponent(rule.id)}`, {
          method: "PATCH",
          body: JSON.stringify(update),
        });
      } else {
        await apiRequest<ScoringRule>("scoring/rules", {
          method: "POST",
          body: JSON.stringify(payload),
        });
      }
      toast.success(rule ? "Scoring rule updated" : "Scoring rule created");
      onSaved();
    } catch (error) {
      setRequestError(
        error instanceof Error ? error.message : "The scoring rule could not be saved.",
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <DialogContent className="max-h-[90dvh] max-w-2xl overflow-y-auto">
      <DialogHeader>
        <DialogTitle>{rule ? "Edit scoring rule" : "Create scoring rule"}</DialogTitle>
        <DialogDescription>
          Rules are evaluated by the Django scoring engine. Workspace limits and field/operator compatibility are validated by the API.
        </DialogDescription>
      </DialogHeader>
      <form
        onSubmit={(event) => void form.handleSubmit(submit)(event)}
        className="space-y-4"
      >
        <Field
          id="rule-name"
          label="Rule name"
          error={form.formState.errors.name?.message}
        >
          <Input id="rule-name" className="h-10" {...form.register("name")} />
        </Field>
        <Field
          id="rule-description"
          label="Description"
          hint="Optional context shown with the rule."
          error={form.formState.errors.description?.message}
        >
          <Input
            id="rule-description"
            className="h-10"
            {...form.register("description")}
          />
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="rule-field" label="Field" error={form.formState.errors.field?.message}>
            <select id="rule-field" className="control-select h-10 w-full" {...form.register("field")}>
              {scoringFields.map((field) => (
                <option key={field} value={field}>{pretty(field)}</option>
              ))}
            </select>
          </Field>
          <Field
            id="rule-operator"
            label="Operator"
            error={form.formState.errors.operator?.message}
          >
            <select
              id="rule-operator"
              className="control-select h-10 w-full"
              {...form.register("operator")}
            >
              {scoringOperators.map((item) => (
                <option key={item} value={item}>{pretty(item)}</option>
              ))}
            </select>
          </Field>
        </div>
        {!["is_empty", "is_not_empty"].includes(operator) && (
          <Field
            id="rule-value"
            label="Comparison value"
            hint={["in", "not_in"].includes(operator) ? "Separate list values with commas." : undefined}
            error={form.formState.errors.value?.message}
          >
            <Input id="rule-value" className="h-10" {...form.register("value")} />
          </Field>
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="rule-points" label="Points" error={form.formState.errors.points?.message}>
            <Input
              id="rule-points"
              type="number"
              min={0}
              max={100}
              className="h-10"
              {...form.register("points")}
            />
          </Field>
          <Field
            id="rule-priority"
            label="Priority"
            hint="Lower priority values are evaluated first."
            error={form.formState.errors.priority?.message}
          >
            <Input
              id="rule-priority"
              type="number"
              min={0}
              max={1_000_000}
              className="h-10"
              {...form.register("priority")}
            />
          </Field>
        </div>
        <label className="flex items-start gap-3 rounded-lg border border-slate-200 p-3">
          <input type="checkbox" className="mt-1 accent-teal-700" {...form.register("is_active")} />
          <span>
            <span className="block text-sm font-medium text-slate-800">Active rule</span>
            <span className="mt-0.5 block text-xs text-slate-500">
              Active rules participate in deterministic scoring.
            </span>
          </span>
        </label>
        {requestError && <ErrorPanel message={requestError} compact />}
        <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
          <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
          <Button type="submit" disabled={saving} className="gap-2">
            {saving && <RefreshCw aria-hidden="true" className="animate-spin" />}
            {saving ? "Saving…" : rule ? "Save changes" : "Create rule"}
          </Button>
        </div>
      </form>
    </DialogContent>
  );
}

function ConfigurationPanel({
  configuration,
  onUpdated,
}: {
  configuration: ScoringConfiguration | null;
  onUpdated: (value: ScoringConfiguration) => void;
}) {
  const [requestError, setRequestError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const form = useForm<ConfigurationFormInput, unknown, ConfigurationFormValues>({
    resolver: zodResolver(configurationSchema),
    defaultValues: { medium_threshold: 40, high_threshold: 70 },
  });
  const { reset } = form;

  useEffect(() => {
    if (configuration) {
      reset(configuration);
    }
  }, [configuration, reset]);

  const submit = async (values: ConfigurationFormValues) => {
    setRequestError(null);
    setSaving(true);
    try {
      const updated = await apiRequest<ScoringConfiguration>(
        "scoring/configuration",
        { method: "PUT", body: JSON.stringify(values satisfies ScoringConfigurationUpdate) },
      );
      onUpdated(updated);
      toast.success("Scoring thresholds saved");
    } catch (error) {
      setRequestError(error instanceof Error ? error.message : "Thresholds could not be saved.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card className="border-slate-200/80 shadow-sm shadow-slate-900/[0.02]">
      <CardHeader className="border-b border-slate-100 px-5 py-4">
        <CardTitle className="text-base">Score thresholds</CardTitle>
        <CardDescription className="mt-1">
          Low is below medium; medium begins at its threshold and high begins at its threshold.
        </CardDescription>
      </CardHeader>
      <CardContent className="p-5">
        <form
          onSubmit={(event) => void form.handleSubmit(submit)(event)}
          className="space-y-4"
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              id="medium-threshold"
              label="Medium threshold"
              error={form.formState.errors.medium_threshold?.message}
            >
              <Input
                id="medium-threshold"
                type="number"
                min={0}
                max={99}
                className="h-10"
                {...form.register("medium_threshold")}
              />
            </Field>
            <Field
              id="high-threshold"
              label="High threshold"
              error={form.formState.errors.high_threshold?.message}
            >
              <Input
                id="high-threshold"
                type="number"
                min={1}
                max={100}
                className="h-10"
                {...form.register("high_threshold")}
              />
            </Field>
          </div>
          <div className="rounded-lg bg-slate-50 p-3 text-xs text-slate-600">
            Current range: low 0–{configuration ? configuration.medium_threshold - 1 : 39}, medium{" "}
            {configuration?.medium_threshold ?? 40}–{configuration ? configuration.high_threshold - 1 : 69}, high{" "}
            {configuration?.high_threshold ?? 70}–100.
          </div>
          {requestError && <ErrorPanel message={requestError} compact />}
          <Button type="submit" disabled={saving} className="gap-2">
            {saving && <RefreshCw aria-hidden="true" className="animate-spin" />}
            Save thresholds
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}

export function ScoringPage() {
  const [rules, setRules] = useState<ScoringRule[]>([]);
  const [configuration, setConfiguration] = useState<ScoringConfiguration | null>(null);
  const [batchResult, setBatchResult] = useState<ScoreBatchResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editorOpen, setEditorOpen] = useState(false);
  const [editingRule, setEditingRule] = useState<ScoringRule | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<ScoringRule | null>(null);
  const [batchConfirmOpen, setBatchConfirmOpen] = useState(false);
  const [batchLimit, setBatchLimit] = useState(50);
  const [staleOnly, setStaleOnly] = useState(true);
  const [batchLoading, setBatchLoading] = useState(false);
  const [deleteLoading, setDeleteLoading] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const loadScoring = useCallback(async () => {
    try {
      const [nextRules, nextConfiguration] = await Promise.all([
        apiRequest<ScoringRule[]>("scoring/rules"),
        apiRequest<ScoringConfiguration>("scoring/configuration"),
      ]);
      setRules(nextRules);
      setConfiguration(nextConfiguration);
      setError(null);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : "Scoring data could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, []);

  const retryScoring = () => {
    setLoading(true);
    setError(null);
    void loadScoring();
  };

  useEffect(() => {
    // Scoring state updates follow the asynchronous API responses.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void loadScoring();
  }, [loadScoring]);

  const activePoints = useMemo(
    () => rules.filter((rule) => rule.is_active).reduce((total, rule) => total + rule.points, 0),
    [rules],
  );

  const updateRuleState = async (rule: ScoringRule) => {
    setActionError(null);
    try {
      const action = rule.is_active ? "deactivate" : "activate";
      const updated = await apiRequest<ScoringRule>(
        `scoring/rules/${encodeURIComponent(rule.id)}/${action}`,
        { method: "POST" },
      );
      setRules((current) => current.map((item) => item.id === updated.id ? updated : item));
      toast.success(updated.is_active ? "Rule activated" : "Rule deactivated");
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "The rule could not be updated.");
    }
  };

  const deleteRule = async () => {
    if (!deleteTarget) {
      return;
    }
    setDeleteLoading(true);
    setActionError(null);
    try {
      await apiRequest<void>(`scoring/rules/${encodeURIComponent(deleteTarget.id)}`, {
        method: "DELETE",
      });
      setRules((current) => current.filter((rule) => rule.id !== deleteTarget.id));
      setDeleteTarget(null);
      toast.success("Scoring rule deleted");
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "The rule could not be deleted.");
    } finally {
      setDeleteLoading(false);
    }
  };

  const runBatch = async () => {
    setBatchLoading(true);
    setActionError(null);
    try {
      const result = await apiRequest<ScoreBatchResponse>("scoring/rescore-batch", {
        method: "POST",
        body: JSON.stringify({ limit: batchLimit, stale_only: staleOnly }),
      });
      setBatchResult(result);
      setBatchConfirmOpen(false);
      toast.success(`Rescored ${result.processed_count} leads`);
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Batch rescoring failed.");
    } finally {
      setBatchLoading(false);
    }
  };

  const openNewRule = () => {
    setEditingRule(null);
    setEditorOpen(true);
  };

  const openEditRule = (rule: ScoringRule) => {
    setEditingRule(rule);
    setEditorOpen(true);
  };

  return (
    <>
      <PageHeader
        eyebrow="Deterministic qualification"
        title="Scoring"
        description="Configure workspace thresholds and rules evaluated by the Django scoring engine."
        actions={
          <Button onClick={openNewRule} className="h-10 gap-2">
            <Plus aria-hidden="true" />
            New rule
          </Button>
        }
      />

      {error && (
        <div className="mb-5">
          <ErrorPanel message={error} onRetry={retryScoring} />
        </div>
      )}
      {actionError && (
        <div className="mb-5">
          <ErrorPanel message={actionError} compact />
        </div>
      )}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.3fr)_minmax(320px,0.7fr)]">
        <Card className="border-slate-200/80 shadow-sm shadow-slate-900/[0.02]">
          <CardHeader className="flex flex-row items-start justify-between gap-4 border-b border-slate-100 px-5 py-4">
            <div>
              <CardTitle className="text-base">Scoring rules</CardTitle>
              <CardDescription className="mt-1">
                Rules evaluate in priority order; total active points are limited to 100.
              </CardDescription>
            </div>
            <Badge variant="outline" className="shrink-0">
              {rules.length} / 100 rules
            </Badge>
          </CardHeader>
          <CardContent className="p-0">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 bg-slate-50/60 px-5 py-3">
              <div className="flex items-center gap-2 text-sm text-slate-600">
                <ShieldCheck aria-hidden="true" className="size-4 text-teal-700" />
                Active points
                <span className={activePoints > 100 ? "font-semibold text-rose-700" : "font-semibold text-slate-900"}>
                  {activePoints} / 100
                </span>
              </div>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setBatchConfirmOpen(true)}
                className="gap-2"
              >
                <RefreshCw aria-hidden="true" />
                Rescore batch
              </Button>
            </div>
            {loading ? (
              <div className="p-5"><LoadingBlock rows={4} /></div>
            ) : rules.length === 0 ? (
              <EmptyState
                icon={<CircleHelp aria-hidden="true" className="size-5" />}
                title="No scoring rules yet"
                description="Create a rule to define which lead attributes contribute to qualification."
                action={<Button onClick={openNewRule} className="gap-2"><Plus />Create first rule</Button>}
              />
            ) : (
              <Table className="min-w-[700px]">
                <TableHeader>
                  <TableRow className="border-slate-100 hover:bg-transparent">
                    <TableHead className="pl-5">Rule</TableHead>
                    <TableHead>Condition</TableHead>
                    <TableHead>Points</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead className="pr-5 text-right">Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rules.map((rule) => (
                    <TableRow key={rule.id} className="border-slate-100">
                      <TableCell className="max-w-[200px] pl-5">
                        <span className="block truncate text-sm font-semibold text-slate-900">
                          {rule.name}
                        </span>
                        <span className="mt-1 block truncate text-xs text-slate-500">
                          Priority {rule.priority}
                        </span>
                      </TableCell>
                      <TableCell className="max-w-[280px] whitespace-normal">
                        <span className="block text-xs font-medium text-slate-700">
                          {pretty(rule.field)} {pretty(rule.operator)}
                        </span>
                        <span className="mt-1 block break-words text-xs text-slate-500">
                          {formatRuleValue(rule.value) || "—"}
                        </span>
                      </TableCell>
                      <TableCell className="font-semibold text-slate-800">
                        {rule.points} pts
                      </TableCell>
                      <TableCell>
                        <StatusBadge value={rule.is_active ? "active" : "inactive"} />
                      </TableCell>
                      <TableCell className="pr-5">
                        <div className="flex justify-end gap-1">
                          <Button
                            variant="ghost"
                            size="icon"
                            aria-label={`Edit ${rule.name}`}
                            onClick={() => openEditRule(rule)}
                          >
                            <Pencil aria-hidden="true" />
                          </Button>
                          <Button
                            variant="ghost"
                            size="icon"
                            aria-label={`${rule.is_active ? "Deactivate" : "Activate"} ${rule.name}`}
                            onClick={() => void updateRuleState(rule)}
                          >
                            <ToggleLeft aria-hidden="true" />
                          </Button>
                          <Button
                            variant="ghost"
                            size="icon"
                            aria-label={`Delete ${rule.name}`}
                            className="text-rose-700 hover:bg-rose-50 hover:text-rose-800"
                            onClick={() => setDeleteTarget(rule)}
                          >
                            <Trash2 aria-hidden="true" />
                          </Button>
                        </div>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>

        <div className="space-y-5">
          <ConfigurationPanel
            configuration={configuration}
            onUpdated={setConfiguration}
          />
          <div className="flex gap-3 rounded-xl border border-teal-100 bg-teal-50/70 p-4 text-teal-950">
            <CircleHelp aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-teal-800" />
            <div>
              <p className="text-sm font-semibold">Scoring stays deterministic</p>
              <p className="mt-1 text-xs leading-5 text-teal-900/80">
                This page submits rules and thresholds to the API. It does not calculate lead scores in the browser.
              </p>
            </div>
          </div>
        </div>
      </div>

      {batchResult && (
        <Card className="mt-5 border-slate-200/80 shadow-sm shadow-slate-900/[0.02]">
          <CardHeader className="border-b border-slate-100 px-5 py-4">
            <CardTitle className="text-base">Latest batch rescore</CardTitle>
            <CardDescription className="mt-1">
              API processed {batchResult.processed_count} of up to {batchResult.limit} requested leads
              {batchResult.stale_only ? " (stale records only)" : ""}.
            </CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            {batchResult.results.length === 0 ? (
              <EmptyState
                icon={<Check aria-hidden="true" className="size-5" />}
                title="No leads required rescoring"
                description="The API returned an empty batch for the current stale-only selection."
              />
            ) : (
              <Table>
                <TableHeader>
                  <TableRow className="border-slate-100 hover:bg-transparent">
                    <TableHead className="pl-5">Lead ID</TableHead>
                    <TableHead>Score</TableHead>
                    <TableHead>Category</TableHead>
                    <TableHead>Qualification</TableHead>
                    <TableHead className="pr-5">Scored at</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {batchResult.results.map((score) => (
                    <TableRow key={score.lead_id} className="border-slate-100">
                      <TableCell className="pl-5 font-mono text-xs">{score.lead_id}</TableCell>
                      <TableCell className="font-semibold">{score.score} / 100</TableCell>
                      <TableCell><StatusBadge value={score.category} /></TableCell>
                      <TableCell><StatusBadge value={score.qualification_status} /></TableCell>
                      <TableCell className="pr-5 text-xs text-slate-500">
                        {new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(score.scored_at))}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>
      )}

      <Dialog open={editorOpen} onOpenChange={setEditorOpen}>
        {editorOpen && (
          <RuleEditor
            rule={editingRule}
            onClose={() => setEditorOpen(false)}
            onSaved={() => {
              setEditorOpen(false);
              void loadScoring();
            }}
          />
        )}
      </Dialog>

      <AlertDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => {
          if (!open && !deleteLoading) {
            setDeleteTarget(null);
          }
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete this scoring rule?</AlertDialogTitle>
            <AlertDialogDescription>
              “{deleteTarget?.name}” will be removed from this workspace. Existing score snapshots may become stale.
            </AlertDialogDescription>
          </AlertDialogHeader>
          {actionError && <ErrorPanel message={actionError} compact />}
          <AlertDialogFooter>
            <AlertDialogCancel disabled={deleteLoading}>Cancel</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              disabled={deleteLoading}
              onClick={() => void deleteRule()}
              className="gap-2"
            >
              {deleteLoading && <RefreshCw aria-hidden="true" className="animate-spin" />}
              Delete rule
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      <AlertDialog open={batchConfirmOpen} onOpenChange={setBatchConfirmOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Run a synchronous batch rescore?</AlertDialogTitle>
            <AlertDialogDescription>
              This request updates score snapshots for up to {batchLimit} workspace leads. It runs synchronously and cannot be cancelled after submission.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <div className="space-y-4">
            <Field id="batch-limit" label="Maximum leads">
              <select
                id="batch-limit"
                className="control-select h-10 w-full"
                value={batchLimit}
                onChange={(event) => setBatchLimit(Number(event.target.value))}
              >
                {[10, 25, 50].map((limit) => <option key={limit} value={limit}>{limit} leads</option>)}
              </select>
            </Field>
            <label className="flex items-center gap-3 rounded-lg border border-slate-200 p-3 text-sm text-slate-700">
              <input
                type="checkbox"
                checked={staleOnly}
                onChange={(event) => setStaleOnly(event.target.checked)}
                className="accent-teal-700"
              />
              Rescore stale leads only
            </label>
            <p className="flex gap-2 text-xs leading-5 text-amber-800">
              <AlertTriangle aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
              Batch operations are synchronous. Keep the requested limit small enough for your workspace.
            </p>
          </div>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={batchLoading}>Cancel</AlertDialogCancel>
            <AlertDialogAction
              disabled={batchLoading}
              onClick={() => void runBatch()}
              className="gap-2"
            >
              {batchLoading && <RefreshCw aria-hidden="true" className="animate-spin" />}
              Confirm rescore
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}
