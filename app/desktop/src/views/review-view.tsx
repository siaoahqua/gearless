import {
  CarIcon,
  CheckIcon,
  ClipboardCheckIcon,
  SlidersHorizontalIcon,
  XIcon,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import { ReasonRow } from "@/components/reason-row";
import { StatusBadge } from "@/components/status-badge";
import {
  attentionVehicles,
  formatTime,
  severityOf,
} from "@/lib/format";
import type { ReviewItem } from "@/lib/types";

const FILTERS = [
  { value: "all", label: "All" },
  { value: "missing", label: "Missing data" },
  { value: "ncd", label: "NCD change" },
  { value: "accidents", label: "Accidents" },
  { value: "claims", label: "Claims" },
  { value: "error", label: "Errors" },
];

function CaseCard({
  item,
  onOpen,
  onComplete,
  onDismiss,
}: {
  item: ReviewItem;
  onOpen: (id: number) => void;
  onComplete: (id: number) => void;
  onDismiss: (id: number) => void;
}) {
  const severity = severityOf(item);
  const reasons = item.reasons?.length
    ? item.reasons
    : [{ kind: item.severity || "missing", text: item.reason || "Needs review" }];
  const vehicles = attentionVehicles(item.vehicles);

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-2">
          {item.nric || "Unknown"}
        </CardTitle>
        <CardDescription>
          {item.email_subject || `Checked ${formatTime(item.time)}`}
        </CardDescription>
        <CardAction>
          <div className="flex flex-wrap items-center justify-end gap-2">
            <Badge variant="outline">{item.identifier_type || "Check"}</Badge>
            <StatusBadge tone="warn">Needs review</StatusBadge>
          </div>
        </CardAction>
      </CardHeader>

      <CardContent className="flex flex-col gap-4">
        <ul className="flex flex-col gap-2">
          {reasons.map((reason, index) => (
            <ReasonRow key={index} reason={reason} />
          ))}
        </ul>

        {vehicles.length ? (
          <div className="flex flex-wrap gap-2">
            {vehicles.slice(0, 3).map((vehicle, index) => (
              <Badge
                key={`${vehicle.vrn}-${index}`}
                variant="outline"
                className="gap-1.5 font-normal"
              >
                <CarIcon />
                <span className="font-medium">{vehicle.vrn || "–"}</span>
                <span className="text-muted-foreground">
                  NCD {vehicle.currentNcd || "–"} → {vehicle.renewalNcd || "–"}
                </span>
              </Badge>
            ))}
            {vehicles.length > 3 ? (
              <Badge variant="secondary">+{vehicles.length - 3} more</Badge>
            ) : null}
          </div>
        ) : null}

        {(item.context || []).length ? (
          <dl className="grid gap-4 sm:grid-cols-3">
            {(item.context || []).slice(0, 3).map((field, index) => (
              <div key={index} className="flex flex-col gap-1">
                <dt className="text-xs font-medium text-muted-foreground">
                  {field.label}
                </dt>
                <dd className="text-sm">{field.value}</dd>
              </div>
            ))}
          </dl>
        ) : (
          <p className="text-sm text-muted-foreground">
            {(item.vehicles || []).length > 0
              ? `${item.vehicles?.length} vehicle${item.vehicles?.length === 1 ? "" : "s"} checked`
              : "Open the case for the full result"}
          </p>
        )}

        {severity === "error" ? (
          <Badge variant="destructive" className="w-fit">
            Error found during the check
          </Badge>
        ) : null}
      </CardContent>

      <CardFooter className="justify-between gap-3 border-t">
        <span className="text-xs text-muted-foreground">
          {formatTime(item.time)}
        </span>
        <ButtonGroup>
          <Button size="sm" onClick={() => onOpen(item.id)}>
            Review case
          </Button>
          <Button
            size="icon-sm"
            variant="outline"
            onClick={() => onComplete(item.id)}
            aria-label="Mark as completed"
          >
            <CheckIcon />
          </Button>
          <Button
            size="icon-sm"
            variant="outline"
            onClick={() => onDismiss(item.id)}
            aria-label="Dismiss"
          >
            <XIcon />
          </Button>
        </ButtonGroup>
      </CardFooter>
    </Card>
  );
}

export function ReviewView({
  items,
  filter,
  onFilterChange,
  onOpenCase,
  onComplete,
  onDismiss,
  onNavigate,
}: {
  items: ReviewItem[];
  filter: string;
  onFilterChange: (value: string) => void;
  onOpenCase: (id: number) => void;
  onComplete: (id: number) => void;
  onDismiss: (id: number) => void;
  onNavigate: (view: "search") => void;
}) {
  const filtered = items.filter((item) => {
    if (filter === "all") return true;
    return (item.reasons || []).some((reason) => {
      const text = String(reason.text || "").toLowerCase();
      const kind = String(reason.kind || "").toLowerCase();
      if (filter === "error")
        return kind === "error" || text.includes("invalid") || text.includes("failed");
      if (filter === "accidents") return text.includes("accident");
      if (filter === "claims") return text.includes("claim") || kind === "claims";
      if (filter === "ncd") return text.includes("ncd") || kind === "ncd";
      return (
        !text.includes("accident") &&
        !text.includes("claim") &&
        !text.includes("ncd") &&
        kind !== "error"
      );
    });
  });

  const hasActiveFilter = filter !== "all";

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h1 className="text-2xl font-semibold tracking-tight">Review</h1>
          <p className="text-sm text-muted-foreground">
            {items.length === 0
              ? "No cases need review"
              : items.length === 1
                ? "1 case needs attention"
                : `${items.length} cases need attention`}
          </p>
        </div>
        <Popover>
          <span className="relative">
            <PopoverTrigger asChild>
              <Button
                variant={hasActiveFilter ? "secondary" : "outline"}
                size="icon-sm"
                aria-label="Filters"
                aria-pressed={hasActiveFilter}
              >
                <SlidersHorizontalIcon />
              </Button>
            </PopoverTrigger>
            {hasActiveFilter ? (
              <span className="pointer-events-none absolute -top-0.5 -right-0.5 size-2 rounded-full bg-primary" />
            ) : null}
          </span>
          <PopoverContent align="end" className="w-72 space-y-4">
            <div className="space-y-2">
              <p className="text-xs font-medium text-muted-foreground">
                Filter by reason
              </p>
              <Tabs value={filter} onValueChange={onFilterChange}>
                <TabsList className="grid h-auto w-full grid-cols-2 gap-0.5 group-data-horizontal/tabs:h-auto">
                  {FILTERS.map((entry) => (
                    <TabsTrigger
                      key={entry.value}
                      value={entry.value}
                      className="h-7"
                    >
                      {entry.label}
                    </TabsTrigger>
                  ))}
                </TabsList>
              </Tabs>
            </div>
            {hasActiveFilter ? (
              <Button
                variant="ghost"
                size="sm"
                className="w-full"
                onClick={() => onFilterChange("all")}
              >
                Clear filter
              </Button>
            ) : null}
          </PopoverContent>
        </Popover>
      </div>

      {filtered.length === 0 ? (
        <Card>
          <Empty>
            <EmptyHeader>
              <EmptyMedia variant="icon">
                <ClipboardCheckIcon />
              </EmptyMedia>
              <EmptyTitle>
                {items.length > 0 ? "No cases in this filter" : "Nothing needs review"}
              </EmptyTitle>
              <EmptyDescription>
                {items.length > 0
                  ? "Try another filter to see the other cases."
                  : "All checks are complete."}
              </EmptyDescription>
            </EmptyHeader>
            {items.length === 0 ? (
              <EmptyContent>
                <Button onClick={() => onNavigate("search")}>Check something</Button>
              </EmptyContent>
            ) : null}
          </Empty>
        </Card>
      ) : (
        <div className="flex flex-col gap-4">
          {filtered.map((item) => (
            <CaseCard
              key={item.id}
              item={item}
              onOpen={onOpenCase}
              onComplete={onComplete}
              onDismiss={onDismiss}
            />
          ))}
        </div>
      )}
    </div>
  );
}
