"use client";

import {
  AlertTriangle,
  Check,
  Copy,
  KeyRound,
  Plus,
  RefreshCw,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { toast } from "sonner";
import { apiRequest } from "@/lib/api/client";
import type { APIKey, IssuedAPIKey } from "@/lib/api/types";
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
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorPanel } from "@/components/ui/error-panel";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { LoadingBlock } from "@/components/ui/loading-block";
import { PageHeader } from "@/components/ui/page-header";

const createKeySchema = z.object({
  name: z.string().trim().min(1, "Enter a key name.").max(100),
});

type CreateKeyValues = z.infer<typeof createKeySchema>;
type KeyAction = { type: "rotate" | "revoke"; key: APIKey } | null;

function keyMetadata(key: IssuedAPIKey): APIKey {
  return {
    id: key.id,
    name: key.name,
    created_at: key.created_at,
    revoked_at: key.revoked_at,
  };
}

function formatDate(value: string): string {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

export function APIKeysPage() {
  const [keys, setKeys] = useState<APIKey[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [issuedKey, setIssuedKey] = useState<IssuedAPIKey | null>(null);
  const [pendingAction, setPendingAction] = useState<KeyAction>(null);
  const [actionLoading, setActionLoading] = useState(false);
  const [copied, setCopied] = useState(false);
  const form = useForm<CreateKeyValues>({
    resolver: zodResolver(createKeySchema),
    defaultValues: { name: "" },
  });

  const loadKeys = useCallback(async () => {
    try {
      const items = await apiRequest<APIKey[]>("workspaces/me/api-keys");
      setKeys(items);
      setLoadError(null);
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : "API keys could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, []);

  const retryLoadKeys = () => {
    setLoading(true);
    setLoadError(null);
    void loadKeys();
  };

  useEffect(() => {
    // This starts an async API request; state updates follow its response.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void loadKeys();
  }, [loadKeys]);

  const createKey = form.handleSubmit(async (values) => {
    setActionError(null);
    try {
      const created = await apiRequest<IssuedAPIKey>("workspaces/me/api-keys", {
        method: "POST",
        body: JSON.stringify({ name: values.name.trim() }),
      });
      setKeys((current) => [...current, keyMetadata(created)]);
      setIssuedKey(created);
      setCopied(false);
      form.reset({ name: "" });
      toast.success("API key created");
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "The API key could not be created.");
    }
  });

  const runKeyAction = async () => {
    if (!pendingAction) {
      return;
    }
    setActionLoading(true);
    setActionError(null);
    const { type, key } = pendingAction;
    try {
      if (type === "rotate") {
        const rotated = await apiRequest<IssuedAPIKey>(
          `workspaces/me/api-keys/${encodeURIComponent(key.id)}/rotate`,
          {
            method: "POST",
            body: JSON.stringify({ name: key.name }),
          },
        );
        const metadata = keyMetadata(rotated);
        await loadKeys();
        setKeys((current) => current.some((item) => item.id === metadata.id)
          ? current
          : [...current, metadata]);
        setIssuedKey(rotated);
        setCopied(false);
        toast.success("API key rotated");
      } else {
        await apiRequest<void>(
          `workspaces/me/api-keys/${encodeURIComponent(key.id)}`,
          { method: "DELETE" },
        );
        await loadKeys();
        toast.success("API key revoked");
      }
      setPendingAction(null);
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "The key action could not be completed.");
    } finally {
      setActionLoading(false);
    }
  };

  const copySecret = async () => {
    if (!issuedKey) {
      return;
    }
    try {
      await navigator.clipboard.writeText(issuedKey.api_key);
      setCopied(true);
      toast.success("Secret copied");
    } catch {
      setCopied(false);
      setActionError("Clipboard access was unavailable. Select and copy the secret manually.");
    }
  };

  return (
    <>
      <PageHeader
        eyebrow="Workspace access"
        title="API keys"
        description="Manage workspace credentials. Newly issued secrets are displayed once and are never stored in browser storage."
      />

      <div className="mb-5 flex gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-amber-950">
        <AlertTriangle aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-amber-700" />
        <div>
          <p className="text-sm font-semibold">Local development only</p>
          <p className="mt-1 text-xs leading-5 text-amber-900/80">
            This page uses a server-configured workspace key through a localhost-only BFF. It is not human-user authentication or production multi-tenant access control.
          </p>
        </div>
      </div>

      {actionError && (
        <div className="mb-5">
          <ErrorPanel message={actionError} compact />
        </div>
      )}
      {loadError && (
        <div className="mb-5">
          <ErrorPanel message={loadError} onRetry={retryLoadKeys} />
        </div>
      )}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.3fr)_minmax(300px,0.7fr)]">
        <Card className="border-slate-200/80 shadow-sm shadow-slate-900/[0.02]">
          <CardHeader className="border-b border-slate-100 px-5 py-4">
            <CardTitle className="flex items-center gap-2 text-base">
              <KeyRound aria-hidden="true" className="size-4 text-slate-500" />
              Workspace keys
            </CardTitle>
            <CardDescription className="mt-1">
              Key IDs and status are returned by the API; secret values are not retrievable.
            </CardDescription>
          </CardHeader>
          <CardContent className="p-5">
            {loading ? (
              <LoadingBlock rows={3} />
            ) : keys.length === 0 ? (
              <EmptyState
                icon={<KeyRound aria-hidden="true" className="size-5" />}
                title="No keys returned"
                description="The workspace API did not return any API keys."
              />
            ) : (
              <div className="space-y-2">
                {keys.map((key) => (
                  <div
                    key={key.id}
                    className="flex flex-col gap-3 rounded-xl border border-slate-200 p-4 sm:flex-row sm:items-center"
                  >
                    <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-600">
                      <KeyRound aria-hidden="true" className="size-4" />
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="truncate text-sm font-semibold text-slate-900">{key.name}</p>
                        <Badge
                          variant="outline"
                          className={
                            key.revoked_at
                              ? "border-slate-200 bg-slate-50 text-slate-500"
                              : "border-emerald-200 bg-emerald-50 text-emerald-800"
                          }
                        >
                          {key.revoked_at ? "Revoked" : "Active"}
                        </Badge>
                      </div>
                      <p className="mt-1 break-all font-mono text-[11px] text-slate-500">
                        {key.id}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">
                        Created {formatDate(key.created_at)}
                        {key.revoked_at && ` · Revoked ${formatDate(key.revoked_at)}`}
                      </p>
                    </div>
                    {!key.revoked_at && (
                      <div className="flex shrink-0 items-center gap-1">
                        <Button
                          variant="outline"
                          size="sm"
                          className="gap-1.5"
                          onClick={() => setPendingAction({ type: "rotate", key })}
                        >
                          <RefreshCw aria-hidden="true" />
                          Rotate
                        </Button>
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={`Revoke ${key.name}`}
                          className="text-rose-700 hover:bg-rose-50 hover:text-rose-800"
                          onClick={() => setPendingAction({ type: "revoke", key })}
                        >
                          <Trash2 aria-hidden="true" />
                        </Button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="h-fit border-slate-200/80 shadow-sm shadow-slate-900/[0.02]">
          <CardHeader className="border-b border-slate-100 px-5 py-4">
            <CardTitle className="text-base">Create an API key</CardTitle>
            <CardDescription className="mt-1">
              Give each integration a distinct name so it can be rotated independently.
            </CardDescription>
          </CardHeader>
          <CardContent className="p-5">
            <form onSubmit={createKey} className="space-y-4">
              <Field
                id="new-key-name"
                label="Key name"
                hint="Use an integration or environment name. Maximum 100 characters."
                error={form.formState.errors.name?.message}
              >
                <Input
                  id="new-key-name"
                  placeholder="e.g. Development integration"
                  className="h-10"
                  {...form.register("name")}
                />
              </Field>
              <Button type="submit" disabled={form.formState.isSubmitting} className="w-full gap-2">
                {form.formState.isSubmitting ? (
                  <RefreshCw aria-hidden="true" className="animate-spin" />
                ) : (
                  <Plus aria-hidden="true" />
                )}
                Create key
              </Button>
            </form>
            <div className="mt-5 rounded-lg border border-slate-200 bg-slate-50 p-3">
              <div className="flex gap-2">
                <ShieldCheck aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-teal-700" />
                <p className="text-xs leading-5 text-slate-600">
                  The Django API stores only key hashes. Copy the secret when it appears; it cannot be retrieved later.
                </p>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      <Dialog
        open={issuedKey !== null}
        onOpenChange={(open) => {
          if (!open) {
            setIssuedKey(null);
            setCopied(false);
          }
        }}
      >
        {issuedKey && (
          <DialogContent className="max-w-xl">
            <DialogHeader>
              <DialogTitle>Save this secret now</DialogTitle>
              <DialogDescription>
                This key was returned by Django and will not be shown again after you close this dialog.
              </DialogDescription>
            </DialogHeader>
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs leading-5 text-amber-900">
              Do not send this secret in support requests, URLs, screenshots, or source code. It is held in page memory only.
            </div>
            <div className="flex flex-col gap-2 sm:flex-row">
              <code className="min-w-0 flex-1 break-all rounded-lg bg-slate-950 p-3 text-xs leading-5 text-slate-100">
                {issuedKey.api_key}
              </code>
              <Button type="button" variant="outline" onClick={() => void copySecret()} className="shrink-0 gap-2">
                {copied ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />}
                {copied ? "Copied" : "Copy secret"}
              </Button>
            </div>
            <p className="text-xs text-slate-500">
              Key name: <span className="font-medium text-slate-700">{issuedKey.name}</span>
            </p>
          </DialogContent>
        )}
      </Dialog>

      <AlertDialog
        open={pendingAction !== null}
        onOpenChange={(open) => {
          if (!open && !actionLoading) {
            setPendingAction(null);
          }
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {pendingAction?.type === "rotate" ? "Rotate this API key?" : "Revoke this API key?"}
            </AlertDialogTitle>
            <AlertDialogDescription>
              {pendingAction?.type === "rotate"
                ? `The existing key “${pendingAction.key.name}” will be revoked and a replacement secret will be shown once.`
                : `“${pendingAction?.key.name}” will immediately stop authenticating API requests.`}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={actionLoading}>Cancel</AlertDialogCancel>
            <AlertDialogAction
              variant={pendingAction?.type === "revoke" ? "destructive" : "default"}
              disabled={actionLoading}
              onClick={() => void runKeyAction()}
              className="gap-2"
            >
              {actionLoading && <RefreshCw aria-hidden="true" className="animate-spin" />}
              {pendingAction?.type === "rotate" ? "Rotate key" : "Revoke key"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}
