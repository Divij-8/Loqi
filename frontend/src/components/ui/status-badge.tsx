import { Badge } from "@/components/ui/badge";

const statusClasses: Record<string, string> = {
  new: "border-sky-200 bg-sky-50 text-sky-800",
  in_progress: "border-amber-200 bg-amber-50 text-amber-800",
  converted: "border-emerald-200 bg-emerald-50 text-emerald-800",
  closed: "border-slate-200 bg-slate-100 text-slate-600",
  archived: "border-slate-200 bg-slate-100 text-slate-500",
  low: "border-slate-200 bg-slate-100 text-slate-700",
  medium: "border-amber-200 bg-amber-50 text-amber-800",
  high: "border-emerald-200 bg-emerald-50 text-emerald-800",
  qualified: "border-emerald-200 bg-emerald-50 text-emerald-800",
  unqualified: "border-slate-200 bg-slate-100 text-slate-600",
};

export function StatusBadge({ value }: { value: string }) {
  return (
    <Badge
      variant="outline"
      className={`capitalize ${statusClasses[value] ?? "border-slate-200 bg-slate-50 text-slate-600"}`}
    >
      {value.replaceAll("_", " ")}
    </Badge>
  );
}
