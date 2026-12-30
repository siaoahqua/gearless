import {
  AlertCircleIcon,
  CheckIcon,
  ChevronsUpDownIcon,
  CopyIcon,
  ExternalLinkIcon,
  MailIcon,
  MoreHorizontalIcon,
  XIcon,
} from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/status-badge";
import { VehicleTable } from "@/components/vehicle-table";
import {
  AccidentReportCards,
  ClaimCards,
  PolicyCards,
} from "@/components/detail-cards";
import { ReasonRow } from "@/components/reason-row";
import { classifyIdentifier } from "@/lib/identifier";
import { sourceLabel, statusLabel, statusTone } from "@/lib/format";
import type { HistoryDetail, ResultData, ReviewItem } from "@/lib/types";

function Section({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section className="flex flex-col gap-3">
      <h3 className="text-sm font-medium">{title}</h3>
      {children}
    </section>
  );
}

export function CaseSheet({
  open,
  onOpenChange,
  item,
  review,
  loading,
  error,
  onComplete,
  onDismiss,
  onOpenInGears,
  onCopy,
  onSendEmail,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  item: HistoryDetail | null;
  review: ReviewItem | null;
  loading: boolean;
  error: string | null;
  onComplete: (id: number) => void;
  onDismiss: (id: number) => void;
  onOpenInGears: (data: ResultData) => Promise<void>;
  onCopy: (item: HistoryDetail, review: ReviewItem | null) => void;
  onSendEmail: (data: ResultData) => void;
}) {
  const result = item?.result || {};
  const summary = result.summary || {};
  const identifier = result.input || item?.nric || review?.nric || "Case";
  const type =
    review?.identifier_type ||
    item?.identifier_type ||
    classifyIdentifier(identifier).identifierType ||
    "Check";
  const tone = item?.manual_complete
    ? "ok"
    : item?.dismissed
      ? "neutral"
      : review
        ? "warn"
        : item
          ? statusTone(item)
          : "neutral";
  const status = item?.manual_complete
    ? "Marked as completed"
    : item?.dismissed
      ? "Dismissed"
      : review
        ? "Needs review"
        : item
          ? statusLabel(item)
          : "Loading";

  const fields =
    summary.fields && summary.fields.length ? summary.fields : review?.context || [];
  const reviewVehicles = review?.vehicles || [];
  const groups = summary.vehicle_groups || [];

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent className="w-full gap-0 p-0 sm:!max-w-2xl">
        <SheetHeader className="gap-2 border-b p-6 pr-14">
          <div className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
            {review ? "Review case" : "Stored check"}
          </div>
          <SheetTitle className="text-2xl">
            {item ? identifier : "Loading..."}
          </SheetTitle>
          <SheetDescription className="sr-only">
            Details and actions for this check.
          </SheetDescription>
          {item ? (
            <div className="flex flex-wrap gap-2 pt-1">
              <Badge variant="outline">{type}</Badge>
              {item.source !== "email" ? (
                <Badge variant="secondary">{sourceLabel(item.source)}</Badge>
              ) : null}
              <StatusBadge tone={tone}>{status}</StatusBadge>
            </div>
          ) : null}
        </SheetHeader>

        <ScrollArea className="min-h-0 w-full min-w-0 flex-1">
          <div className="flex w-full min-w-0 max-w-full flex-col gap-6 p-6 pb-8">
            {loading ? (
              <div className="flex flex-col gap-4">
                <Skeleton className="h-5 w-1/2" />
                <Skeleton className="h-20 w-full" />
                <Skeleton className="h-5 w-1/3" />
                <Skeleton className="h-28 w-full" />
              </div>
            ) : error ? (
              <Alert variant="destructive">
                <AlertCircleIcon />
                <AlertTitle>Could not load this check</AlertTitle>
                <AlertDescription>{error}</AlertDescription>
              </Alert>
            ) : item ? (
              <>
                {item.error ? (
                  <Alert variant="destructive">
                    <AlertCircleIcon />
                    <AlertTitle>Check error</AlertTitle>
                    <AlertDescription>{item.error}</AlertDescription>
                  </Alert>
                ) : null}

                {item.email_subject ? (
                  <p className="text-sm text-muted-foreground">
                    {item.email_subject}
                  </p>
                ) : null}

                {!review && item.issues?.length ? (
                  <div className="rounded-md border bg-muted/30 p-3">
                    <h3 className="mb-2 text-sm font-medium">
                      What needs attention
                    </h3>
                    <ul className="flex flex-col gap-2">
                      {item.issues.map((reason, index) => (
                        <ReasonRow key={index} reason={reason} />
                      ))}
                    </ul>
                  </div>
                ) : null}

                {review && (review.reasons || []).length ? (
                  <div className="rounded-md border bg-muted/30 p-3">
                    <h3 className="mb-2 text-sm font-medium">
                      Why this needs review
                    </h3>
                    <ul className="flex flex-col gap-2">
                      {(review.reasons || []).map((reason, index) => (
                        <ReasonRow key={index} reason={reason} />
                      ))}
                    </ul>
                  </div>
                ) : null}

                {fields.length ? (
                  <Section title={summary.title || "Details"}>
                    <dl className="grid gap-6 sm:grid-cols-2">
                      {fields.map((field, index) => (
                        <div key={index} className="flex flex-col gap-1">
                          <dt className="text-xs font-medium text-muted-foreground">
                            {field.label}
                          </dt>
                          <dd className="text-sm">{field.value || "–"}</dd>
                        </div>
                      ))}
                    </dl>
                  </Section>
                ) : null}

                {reviewVehicles.length ? (
                  <Section title="Vehicles">
                    <VehicleTable vehicles={reviewVehicles} />
                    <p className="text-xs text-muted-foreground">
                      {reviewVehicles.some((vehicle) => vehicle.attention)
                        ? "Vehicles that need attention are highlighted. Open the full result in GEARS for the insurance policy view."
                        : "All vehicles for this check are shown. Open the full result in GEARS for the insurance policy view."}
                    </p>
                  </Section>
                ) : groups.length ? (
                  groups.map((group, index) => (
                    <Section key={index} title={group.type || "Vehicles"}>
                      <VehicleTable vehicles={group.vehicles || []} />
                    </Section>
                  ))
                ) : fields.length === 0 ? (
                  <p className="text-sm text-muted-foreground">
                    No stored details for this check.
                  </p>
                ) : null}

                <ClaimCards claims={summary.claims} />
                <AccidentReportCards claims={summary.claims} />
                <PolicyCards policies={summary.policies} />

                {item.result ? (
                  <>
                    <Separator />
                    <Collapsible>
                      <CollapsibleTrigger
                        render={
                          <Button
                            variant="ghost"
                            size="sm"
                            className="w-full justify-between px-0"
                          />
                        }
                      >
                        Technical details
                        <ChevronsUpDownIcon />
                      </CollapsibleTrigger>
                      <CollapsibleContent>
                        <pre className="mt-2 max-h-72 overflow-auto rounded-md border bg-muted/50 p-3 font-mono text-[11px] leading-relaxed whitespace-pre-wrap text-muted-foreground">
                          {JSON.stringify(item.result, null, 2)}
                        </pre>
                      </CollapsibleContent>
                    </Collapsible>
                  </>
                ) : null}
              </>
            ) : null}
          </div>
        </ScrollArea>

        <SheetFooter className="flex-row items-center gap-2 border-t p-4">
          {review ? (
            <ButtonGroup className="flex-1">
              <Button
                className="flex-1"
                onClick={() => item && onComplete(item.id)}
              >
                <CheckIcon />
                Mark as completed
              </Button>
              <Button
                variant="outline"
                className="flex-1"
                onClick={() => item && onDismiss(item.id)}
              >
                <XIcon />
                Dismiss
              </Button>
            </ButtonGroup>
          ) : (
            <Button
              className="flex-1"
              onClick={() => item?.result && onOpenInGears(item.result)}
              disabled={!item?.result?.billableActionID}
            >
              <ExternalLinkIcon />
              Open in GEARS
            </Button>
          )}

          <DropdownMenu>
            <DropdownMenuTrigger
              render={
                <Button
                  variant="outline"
                  size="icon"
                  aria-label="More actions"
                />
              }
            >
              <MoreHorizontalIcon />
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-52">
              {review ? (
                <>
                  <DropdownMenuItem
                    disabled={!item?.result?.billableActionID}
                    onClick={() =>
                      item?.result && onOpenInGears(item.result)
                    }
                  >
                    <ExternalLinkIcon />
                    Open in GEARS
                  </DropdownMenuItem>
                  <DropdownMenuSeparator />
                </>
              ) : null}
              <DropdownMenuItem
                disabled={!item?.result}
                onClick={() => item && onCopy(item, review)}
              >
                <CopyIcon />
                Copy
              </DropdownMenuItem>
              <DropdownMenuItem
                disabled={!item?.result}
                onClick={() => item?.result && onSendEmail(item.result)}
              >
                <MailIcon />
                Send email
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </SheetFooter>
      </SheetContent>
    </Sheet>
  );
}
