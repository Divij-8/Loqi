import { AlertCircle, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";

export function ErrorPanel({
  message,
  onRetry,
  compact = false,
}: {
  message: string;
  onRetry?: () => void;
  compact?: boolean;
}) {
  return (
    <div
      role="alert"
      className={`flex gap-3 rounded-xl border border-rose-200 bg-rose-50 text-rose-900 ${
        compact ? "items-center p-3" : "items-start p-4"
      }`}
    >
      <AlertCircle aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-rose-600" />
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium">{message}</p>
        {!compact && (
          <p className="mt-1 text-xs leading-5 text-rose-800/80">
            The request was not treated as successful. Check the API connection and retry.
          </p>
        )}
      </div>
      {onRetry && (
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="border-rose-200 bg-white text-rose-800 hover:bg-rose-100"
          onClick={onRetry}
        >
          <RefreshCw aria-hidden="true" />
          Retry
        </Button>
      )}
    </div>
  );
}
