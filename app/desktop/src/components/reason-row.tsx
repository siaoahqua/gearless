import {
  AlertCircleIcon,
  AlertTriangleIcon,
  CarIcon,
  InfoIcon,
  ShieldCheckIcon,
  type LucideIcon,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { reasonKind } from "@/lib/format";
import type { Reason } from "@/lib/types";

const iconFor: Record<string, LucideIcon> = {
  error: AlertCircleIcon,
  ncd: CarIcon,
  claims: ShieldCheckIcon,
  accidents: AlertTriangleIcon,
  missing: InfoIcon,
};

export function reasonIcon(reason: Reason) {
  return iconFor[reasonKind(reason)] || InfoIcon;
}

export function ReasonRow({ reason }: { reason: Reason }) {
  const kind = reasonKind(reason);
  const Icon = iconFor[kind] || InfoIcon;
  return (
    <li className="flex items-start gap-2.5 text-sm">
      <Icon
        className={cn(
          "mt-0.5 size-4 shrink-0",
          kind === "error" ? "text-destructive" : "text-muted-foreground",
        )}
      />
      <span className="leading-normal">{reason.text}</span>
    </li>
  );
}
