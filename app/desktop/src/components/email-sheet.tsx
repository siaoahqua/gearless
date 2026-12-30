import {
  MailIcon,
  MoreHorizontalIcon,
  RotateCwIcon,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { StatusBadge } from "@/components/status-badge";
import { detectedIdentifiers } from "@/lib/email-history";
import { formatTime } from "@/lib/format";
import type { CheckedEmail, EmailHistoryItem } from "@/lib/types";

function InfoRow({ label, value }: { label: string; value?: string }) {
  return (
    <div className="flex flex-col gap-0.5">
      <dt className="text-xs font-medium text-muted-foreground">{label}</dt>
      <dd className="text-sm break-words">{value && value !== "-" ? value : "–"}</dd>
    </div>
  );
}

export function EmailSheet({
  open,
  onOpenChange,
  email,
  onCheckAgain,
  onReply,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  email: EmailHistoryItem | null;
  onCheckAgain: (id: number) => void;
  onReply: (email: CheckedEmail) => void;
}) {
  const sent = email?.kind === "sent" ? email : null;
  const checked = email?.kind === "checked" ? email : null;
  const identifiers = detectedIdentifiers(checked);
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent className="w-full gap-0 p-0 sm:!max-w-2xl">
        <SheetHeader className="gap-2 border-b p-6 pr-14">
          <div className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
            {sent ? "Outgoing email" : "Incoming email"}
          </div>
          <SheetTitle className="text-2xl break-words">
            {email?.subject || "Email"}
          </SheetTitle>
          <SheetDescription className="sr-only">
            {sent
              ? "Details and content for this outgoing email."
              : "Details and actions for this incoming email."}
          </SheetDescription>
          {email ? (
            <div className="flex flex-wrap gap-2 pt-1">
              <Badge variant="outline">Email</Badge>
              <StatusBadge tone={sent ? "ok" : "neutral"}>
                {sent ? "Outgoing" : "Incoming"}
              </StatusBadge>
            </div>
          ) : null}
        </SheetHeader>

        <ScrollArea className="min-h-0 w-full min-w-0 flex-1">
          <div className="flex w-full min-w-0 max-w-full flex-col gap-6 p-6 pb-8">
            {sent ? (
              <>
                <dl className="grid gap-4 sm:grid-cols-2">
                  <InfoRow label="To" value={sent.to_address} />
                  <InfoRow label="Sent" value={formatTime(sent.sent_at)} />
                </dl>

                <div className="rounded-md border bg-muted/30 p-4">
                  <h3 className="mb-3 text-sm font-medium">Content</h3>
                  {sent.body?.trim() ? (
                    <div className="text-sm leading-relaxed break-words whitespace-pre-wrap">
                      {sent.body}
                    </div>
                  ) : (
                    <p className="text-sm text-muted-foreground">
                      No content was stored with this email.
                    </p>
                  )}
                </div>
              </>
            ) : checked ? (
              <>
                <dl className="grid gap-4 sm:grid-cols-2">
                  <InfoRow label="From" value={checked.sender} />
                  <InfoRow label="Received" value={checked.received} />
                  <InfoRow
                    label="Checked"
                    value={formatTime(checked.checked_at)}
                  />
                  <InfoRow
                    label="Sent"
                    value={checked.sent_at ? formatTime(checked.sent_at) : "–"}
                  />
                </dl>

                <div className="rounded-md border bg-muted/30 p-4">
                  <h3 className="mb-3 text-sm font-medium">
                    Detected identifiers
                  </h3>
                  {identifiers.length ? (
                    <div className="flex flex-wrap gap-2">
                      {identifiers.map((item) => (
                        <Badge key={item} variant="secondary">
                          {item}
                        </Badge>
                      ))}
                    </div>
                  ) : (
                    <p className="text-sm text-muted-foreground">
                      No identifiers were stored with this email.
                    </p>
                  )}
                </div>
              </>
            ) : null}
          </div>
        </ScrollArea>

        {checked ? (
          <SheetFooter className="flex-row items-center gap-2 border-t p-4">
            <Button
              className="flex-1"
              onClick={() => onCheckAgain(checked.id)}
            >
              <RotateCwIcon />
              Check again
            </Button>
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
              <DropdownMenuContent align="end">
                <DropdownMenuItem onClick={() => onReply(checked)}>
                  <MailIcon />
                  Reply email
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </SheetFooter>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}
