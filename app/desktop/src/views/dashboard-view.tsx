import { Fragment } from "react";
import {
  ArrowRightIcon,
  CheckCircle2Icon,
  ChevronRightIcon,
  ClipboardListIcon,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import {
  Item,
  ItemActions,
  ItemContent,
  ItemDescription,
  ItemGroup,
  ItemMedia,
  ItemTitle,
} from "@/components/ui/item";
import { Separator } from "@/components/ui/separator";
import { ScrollArea } from "@/components/ui/scroll-area";
import { reasonIcon } from "@/components/reason-row";
import { activityEvents } from "@/lib/activity";
import { timeAgo } from "@/lib/format";
import type { EmailStatus, LogEntry, ReviewItem, Status } from "@/lib/types";

function StatCard({
  label,
  value,
  sub,
  onClick,
}: {
  label: string;
  value: string;
  sub: string;
  onClick?: () => void;
}) {
  return (
    <Card
      onClick={onClick}
      className={onClick ? "cursor-pointer transition-colors hover:bg-muted/20" : ""}
    >
      <CardHeader>
        <CardDescription>{label}</CardDescription>
        <CardTitle className="text-3xl font-semibold tracking-tight tabular-nums">
          {value}
        </CardTitle>
        <CardAction>
          <Badge variant="secondary">{sub}</Badge>
        </CardAction>
      </CardHeader>
    </Card>
  );
}

export function DashboardView({
  status,
  email,
  jobLogs,
  reviewItems,
  userName,
  pendingReplies,
  onOpenCase,
  onOpenReview,
  onOpenMail,
}: {
  status: Status | null;
  email: EmailStatus | null;
  jobLogs: LogEntry[];
  reviewItems: ReviewItem[];
  userName: string;
  pendingReplies: number;
  onOpenCase: (id: number) => void;
  onOpenReview: () => void;
  onOpenMail: () => void;
}) {
  const stats = status?.history_stats;
  const total = stats?.needs_review ?? reviewItems.length;
  const items = reviewItems.slice(0, 4);
  const events = activityEvents(email, jobLogs).slice(0, 12);
  const hour = new Date().getHours();
  const greeting =
    hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";

  return (
    <div className="flex flex-col gap-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
        <p className="text-sm text-muted-foreground">
          {greeting}, {userName || "User"}.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Checks today"
          value={stats ? String(stats.today_total || 0) : "–"}
          sub={stats ? `${stats.today_success || 0} completed` : "Waiting"}
        />
        <StatCard
          label="Needs review"
          value={stats ? String(stats.needs_review || 0) : "–"}
          sub={stats?.needs_review ? "Open cases" : "All clear"}
          onClick={onOpenReview}
        />
        <StatCard
          label="Mailing list"
          value={String(pendingReplies)}
          sub={pendingReplies ? "Waiting" : "All clear"}
          onClick={onOpenMail}
        />
        <StatCard
          label="Automation"
          value={stats ? String(stats.email_total || 0) : "–"}
          sub="Email checks"
        />
      </div>

      <div className="grid items-start gap-4 lg:grid-cols-2">
      <Card className="overflow-hidden">
        <CardHeader>
          <CardTitle>Needs review</CardTitle>
          <CardDescription>
            {total ? `${total} open case${total === 1 ? "" : "s"}` : "No open cases"}
          </CardDescription>
          <CardAction>
            <Button variant="outline" size="sm" onClick={onOpenReview}>
              View all
              <ArrowRightIcon />
            </Button>
          </CardAction>
        </CardHeader>
        <CardContent className="p-0">
          {items.length === 0 ? (
            <div className="px-6">
              <Empty className="border">
                <EmptyHeader>
                  <EmptyMedia variant="icon">
                    <CheckCircle2Icon />
                  </EmptyMedia>
                  <EmptyTitle>Nothing needs review</EmptyTitle>
                  <EmptyDescription>
                    All recent checks are complete.
                  </EmptyDescription>
                </EmptyHeader>
              </Empty>
            </div>
          ) : (
            <ItemGroup>
              {items.map((item, index) => {
                const primary = item.reasons?.[0];
                const reasons = item.reasons || [];
                const text = primary?.text || item.reason || "Needs review";
                const extra =
                  reasons.length > 1 ? ` +${reasons.length - 1} more` : "";
                const Icon = primary ? reasonIcon(primary) : ClipboardListIcon;
                return (
                  <Fragment key={item.id}>
                    <Item
                      asChild
                      size="sm"
                      className="cursor-pointer rounded-none px-6 py-3 text-left hover:bg-muted/50"
                    >
                      <button type="button" onClick={() => onOpenCase(item.id)}>
                        <ItemMedia variant="icon">
                          <Icon />
                        </ItemMedia>
                        <ItemContent className="min-w-0">
                          <ItemTitle>{item.nric || "Unknown"}</ItemTitle>
                          <ItemDescription>
                            {text}
                            {extra}
                          </ItemDescription>
                        </ItemContent>
                        <ItemActions className="shrink-0">
                          <span className="text-xs text-muted-foreground">
                            {timeAgo(item.time)}
                          </span>
                          <ChevronRightIcon className="size-4 text-muted-foreground" />
                        </ItemActions>
                      </button>
                    </Item>
                    {index < items.length - 1 ? (
                      <div className="px-6">
                        <Separator />
                      </div>
                    ) : null}
                  </Fragment>
                );
              })}
            </ItemGroup>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Activity</CardTitle>
          <CardAction>
            <Badge variant="outline">{email?.running ? "Live" : "Paused"}</Badge>
          </CardAction>
        </CardHeader>
        <CardContent>
          {events.length ? (
            <ScrollArea type="always" className="h-48">
              <div className="flex flex-col divide-y pr-3">
                {events.map((event, index) => (
                  <div
                    key={`${event.time}-${index}`}
                    className="flex gap-3 py-2 text-xs leading-relaxed first:pt-0"
                  >
                    <span className="w-14 shrink-0 tabular-nums text-muted-foreground">
                      {event.time || "—"}
                    </span>
                    <span className="min-w-0">{event.message}</span>
                  </div>
                ))}
              </div>
            </ScrollArea>
          ) : (
            <p className="text-sm text-muted-foreground">No activity yet.</p>
          )}
        </CardContent>
      </Card>
      </div>
    </div>
  );
}
