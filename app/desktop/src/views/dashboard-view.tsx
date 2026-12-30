import {
  ArrowRightIcon,
  ArrowUpRightIcon,
  CheckCircle2Icon,
  ChevronRightIcon,
  ClipboardListIcon,
  MailIcon,
  ShieldCheckIcon,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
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
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { PageHeader } from "@/components/page-header";
import { reasonIcon } from "@/components/reason-row";
import { activityEvents } from "@/lib/activity";
import { timeAgo } from "@/lib/format";
import type { EmailStatus, LogEntry, ReviewItem, Status } from "@/lib/types";

function StatCard({
  label,
  value,
  sub,
  hint,
  onClick,
}: {
  label: string;
  value: string;
  sub: string;
  hint: string;
  onClick?: () => void;
}) {
  return (
    <Card
      onClick={onClick}
      className={
        onClick
          ? "cursor-pointer transition-colors hover:bg-muted/40"
          : undefined
      }
    >
      <CardHeader>
        <CardDescription>{label}</CardDescription>
        <CardTitle className="text-2xl font-semibold tracking-tight tabular-nums">
          {value}
        </CardTitle>
        <CardAction>
          <Badge variant="outline">{sub}</Badge>
        </CardAction>
      </CardHeader>
      <CardFooter className="justify-between gap-2 text-xs text-muted-foreground">
        <span>{hint}</span>
        {onClick ? <ArrowUpRightIcon className="size-3.5" /> : null}
      </CardFooter>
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
  onOpenAutomation,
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
  onOpenAutomation: () => void;
}) {
  const stats = status?.history_stats;
  const total = stats?.needs_review ?? reviewItems.length;
  const items = reviewItems.slice(0, 4);
  const events = activityEvents(email, jobLogs).slice(0, 12);
  const hour = new Date().getHours();
  const greeting =
    hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
  const signedIn = Boolean(status?.token?.valid);

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Dashboard"
        description={`${greeting}, ${userName || "User"}.`}
        actions={
          <Button variant="outline" size="sm" onClick={onOpenAutomation}>
            Open automation
            <ArrowUpRightIcon />
          </Button>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Checks today"
          value={stats ? String(stats.today_total || 0) : "–"}
          sub={stats ? `${stats.today_success || 0} completed` : "Waiting"}
          hint="Since midnight"
        />
        <StatCard
          label="Needs review"
          value={stats ? String(stats.needs_review || 0) : "–"}
          sub={stats?.needs_review ? "Open cases" : "All clear"}
          hint="Review queue"
          onClick={onOpenReview}
        />
        <StatCard
          label="Mailing list"
          value={String(pendingReplies)}
          sub={pendingReplies ? "Waiting" : "All clear"}
          hint="Replies to approve"
          onClick={onOpenMail}
        />
        <StatCard
          label="Automation"
          value={stats ? String(stats.email_total || 0) : "–"}
          sub="Email checks"
          hint="Outlook monitor"
        />
      </div>

      <div className="grid items-start gap-4 lg:grid-cols-7">
        <Card className="lg:col-span-4">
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
              <Empty className="rounded-none border-t border-dashed">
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
            ) : (
              <Table>
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    <TableHead className="pl-5">Case</TableHead>
                    <TableHead>Reason</TableHead>
                    <TableHead className="hidden sm:table-cell">When</TableHead>
                    <TableHead className="w-10 pr-5">
                      <span className="sr-only">Open</span>
                    </TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {items.map((item) => {
                    const primary = item.reasons?.[0];
                    const reasons = item.reasons || [];
                    const text =
                      primary?.text || item.reason || "Needs review";
                    const extra =
                      reasons.length > 1
                        ? ` +${reasons.length - 1} more`
                        : "";
                    const Icon = primary
                      ? reasonIcon(primary)
                      : ClipboardListIcon;
                    return (
                      <TableRow
                        key={item.id}
                        className="cursor-pointer"
                        onClick={() => onOpenCase(item.id)}
                      >
                        <TableCell className="pl-5 font-medium whitespace-nowrap">
                          {item.nric || "Unknown"}
                        </TableCell>
                        <TableCell className="max-w-[260px]">
                          <div className="flex min-w-0 items-center gap-2">
                            <Icon className="size-4 shrink-0 text-muted-foreground" />
                            <span className="truncate text-muted-foreground">
                              {text}
                              {extra}
                            </span>
                          </div>
                        </TableCell>
                        <TableCell className="hidden text-muted-foreground whitespace-nowrap sm:table-cell">
                          {timeAgo(item.time)}
                        </TableCell>
                        <TableCell className="pr-5 text-right">
                          <ChevronRightIcon className="ml-auto size-4 text-muted-foreground" />
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>

        <div className="flex flex-col gap-4 lg:col-span-3">
          <Card>
            <CardHeader>
              <CardTitle>Activity</CardTitle>
              <CardDescription>Latest monitor events</CardDescription>
              <CardAction>
                <Badge variant={email?.running ? "secondary" : "outline"}>
                  {email?.running ? "Live" : "Paused"}
                </Badge>
              </CardAction>
            </CardHeader>
            <CardContent>
              {events.length ? (
                <ScrollArea className="h-48 pr-3">
                  <div className="flex flex-col gap-3">
                    {events.map((event, index) => (
                      <div
                        key={`${event.time}-${index}`}
                        className="flex gap-3 text-xs leading-relaxed"
                      >
                        <span className="w-14 shrink-0 tabular-nums text-muted-foreground">
                          {event.time || "–"}
                        </span>
                        <span className="min-w-0">{event.message}</span>
                      </div>
                    ))}
                  </div>
                </ScrollArea>
              ) : (
                <p className="text-sm text-muted-foreground">
                  No activity yet.
                </p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Automation</CardTitle>
              <CardDescription>Monitor and GEARS connection</CardDescription>
            </CardHeader>
            <CardContent>
              <ItemGroup className="gap-2">
                <Item variant="muted" size="sm">
                  <ItemMedia variant="icon">
                    <MailIcon />
                  </ItemMedia>
                  <ItemContent>
                    <ItemTitle>Email monitor</ItemTitle>
                    <ItemDescription>
                      {email?.running
                        ? "Watching Outlook for NCD mail"
                        : "Not running"}
                    </ItemDescription>
                  </ItemContent>
                  <ItemActions>
                    <Badge variant={email?.running ? "secondary" : "outline"}>
                      {email?.running
                        ? email?.status === "error"
                          ? "Retrying"
                          : "Running"
                        : "Paused"}
                    </Badge>
                  </ItemActions>
                </Item>
                <Item variant="muted" size="sm">
                  <ItemMedia variant="icon">
                    <ShieldCheckIcon />
                  </ItemMedia>
                  <ItemContent>
                    <ItemTitle>GEARS session</ItemTitle>
                    <ItemDescription>
                      {signedIn ? "Signed in and ready" : "Sign-in needed"}
                    </ItemDescription>
                  </ItemContent>
                  <ItemActions>
                    <Badge variant={signedIn ? "secondary" : "destructive"}>
                      {signedIn ? "Connected" : "Sign in"}
                    </Badge>
                  </ItemActions>
                </Item>
              </ItemGroup>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
