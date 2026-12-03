"use client";

import {
  AlertTriangle,
  ExternalLink,
  KeyRound,
  Server,
  ShieldCheck,
  Workflow,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "@/lib/api/client";
import type { Workspace } from "@/lib/api/types";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { ErrorPanel } from "@/components/ui/error-panel";
import { LoadingBlock } from "@/components/ui/loading-block";
import { PageHeader } from "@/components/ui/page-header";

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-1 border-b border-slate-100 py-3 last:border-0 sm:flex-row sm:items-center sm:justify-between">
      <dt className="text-xs font-medium text-slate-500">{label}</dt>
      <dd className="break-all text-sm text-slate-800">{value}</dd>
    </div>
  );
}

export function SettingsPage() {
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadWorkspace = useCallback(async () => {
    try {
      setWorkspace(await apiRequest<Workspace>("workspaces/me"));
      setError(null);
    } catch (loadError) {
      setError(
        loadError instanceof Error ? loadError.message : "Workspace details could not be loaded.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  const retryWorkspace = () => {
    setLoading(true);
    setError(null);
    void loadWorkspace();
  };

  useEffect(() => {
    // Workspace state updates follow the asynchronous API response.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void loadWorkspace();
  }, [loadWorkspace]);

  return (
    <>
      <PageHeader
        eyebrow="Workspace administration"
        title="Settings"
        description="Workspace details and the current development-only API connection model."
      />

      <div className="mb-5 flex gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-amber-950">
        <AlertTriangle aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-amber-700" />
        <div>
          <p className="text-sm font-semibold">Not production authentication</p>
          <p className="mt-1 text-xs leading-5 text-amber-900/80">
            Django currently has workspace API keys, not human accounts or browser sessions. This UI is enabled only with the localhost development proxy and one server-side workspace key.
          </p>
        </div>
      </div>

      {error && (
        <div className="mb-5">
          <ErrorPanel message={error} onRetry={retryWorkspace} />
        </div>
      )}

      <div className="grid gap-5 xl:grid-cols-2">
        <Card className="border-slate-200/80 shadow-sm shadow-slate-900/[0.02]">
          <CardHeader className="border-b border-slate-100 px-5 py-4">
            <CardTitle className="flex items-center gap-2 text-base">
              <Workflow aria-hidden="true" className="size-4 text-teal-700" />
              Workspace
            </CardTitle>
            <CardDescription className="mt-1">
              Resolved by Django from the configured workspace API key.
            </CardDescription>
          </CardHeader>
          <CardContent className="p-5">
            {loading ? (
              <LoadingBlock rows={3} />
            ) : workspace ? (
              <dl>
                <Detail label="Workspace name" value={workspace.name} />
                <Detail label="Slug" value={workspace.slug} />
                <Detail label="Workspace ID" value={workspace.id} />
                <Detail
                  label="Created"
                  value={new Intl.DateTimeFormat(undefined, {
                    dateStyle: "medium",
                    timeStyle: "short",
                  }).format(new Date(workspace.created_at))}
                />
              </dl>
            ) : (
              <p className="text-sm text-slate-500">
                Workspace information is unavailable until the server-side API key is configured.
              </p>
            )}
          </CardContent>
        </Card>

        <Card className="border-slate-200/80 shadow-sm shadow-slate-900/[0.02]">
          <CardHeader className="border-b border-slate-100 px-5 py-4">
            <CardTitle className="flex items-center gap-2 text-base">
              <Server aria-hidden="true" className="size-4 text-slate-600" />
              API connection
            </CardTitle>
            <CardDescription className="mt-1">
              Secrets remain on the Next.js server and are forwarded only to Django.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 p-5">
            <div className="flex gap-3">
              <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-teal-50 text-teal-800">
                <ShieldCheck aria-hidden="true" className="size-4" />
              </span>
              <div>
                <p className="text-sm font-medium text-slate-800">Server-side bearer key</p>
                <p className="mt-1 text-xs leading-5 text-slate-500">
                  Configure LOQI_API_KEY in the local server environment. It must not use a NEXT_PUBLIC_ prefix or browser storage.
                </p>
              </div>
            </div>
            <div className="flex gap-3">
              <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-700">
                <KeyRound aria-hidden="true" className="size-4" />
              </span>
              <div>
                <p className="text-sm font-medium text-slate-800">No login or member roles</p>
                <p className="mt-1 text-xs leading-5 text-slate-500">
                  The current API cannot authenticate or authorize individual browser users.
                </p>
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs leading-5 text-slate-600">
              Never run this local BFF on a public interface. The dev server binds to 127.0.0.1 and refuses upstream API access outside development mode.
            </div>
            <Button
              variant="outline"
              nativeButton={false}
              render={<Link href="/api-keys" />}
              className="gap-2"
            >
              Manage workspace keys
              <ExternalLink aria-hidden="true" />
            </Button>
          </CardContent>
        </Card>
      </div>
    </>
  );
}
