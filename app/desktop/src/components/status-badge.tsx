import {
  AlertCircleIcon,
  CheckCircle2Icon,
  CircleIcon,
  ClockIcon,
  type LucideIcon,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { Tone } from "@/lib/format";

const toneConfig: Record<
  Tone,
  { variant: "default" | "secondary" | "destructive" | "outline"; icon: LucideIcon }
> = {
  ok: { variant: "secondary", icon: CheckCircle2Icon },
  warn: { variant: "outline", icon: ClockIcon },
  bad: { variant: "destructive", icon: AlertCircleIcon },
  neutral: { variant: "secondary", icon: CircleIcon },
};

export function StatusBadge({
  tone = "neutral",
  className,
  children,
}: {
  tone?: Tone;
  className?: string;
  children: React.ReactNode;
}) {
  const config = toneConfig[tone] || toneConfig.neutral;
  const Icon = config.icon;
  return (
    <Badge variant={config.variant} className={cn("gap-1", className)}>
      <Icon />
      {children}
    </Badge>
  );
}
