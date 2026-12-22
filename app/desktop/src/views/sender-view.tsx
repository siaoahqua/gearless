import {
  FileTextIcon,
  MailCheckIcon,
  SendIcon,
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
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { formatTime } from "@/lib/format";
import type { EmailReply, ReplyTemplate } from "@/lib/types";

function ReplyTemplateSelect({
  reply,
  templates,
  onSelectTemplate,
}: {
  reply: EmailReply;
  templates: ReplyTemplate[];
  onSelectTemplate: (replyId: number, templateId: string) => void;
}) {
  const configured = templates.find((item) => item.id === reply.template_id);
  const currentId = configured?.id || templates[0]?.id || "default";
  const currentLabel =
    reply.template_name ||
    configured?.name ||
    templates[0]?.name ||
    "Current template";
  const items = [
    { label: currentLabel, value: currentId },
    ...templates
      .filter((item) => item.id !== currentId)
      .map((item) => ({ label: item.name, value: item.id })),
  ];

  return (
    <Select
      items={items}
      value={currentId}
      onValueChange={(next) => {
        if (next && next !== currentId) onSelectTemplate(reply.id, next);
      }}
    >
      <SelectTrigger
        className="w-full max-w-48"
        aria-label="Email template"
      >
        <SelectValue />
      </SelectTrigger>
      <SelectContent align="end">
        <SelectGroup>
          <SelectLabel>Templates</SelectLabel>
          {items.map((item) => (
            <SelectItem key={item.value} value={item.value}>
              {item.label}
            </SelectItem>
          ))}
        </SelectGroup>
      </SelectContent>
    </Select>
  );
}

export function SenderView({
  replies,
  templates,
  onSend,
  onDismiss,
  onOpenCase,
  onSelectTemplate,
  onEditBody,
  onSaveBody,
}: {
  replies: EmailReply[];
  templates: ReplyTemplate[];
  onSend: (reply: EmailReply) => void;
  onDismiss: (reply: EmailReply) => void;
  onOpenCase: (id: number) => void;
  onSelectTemplate: (replyId: number, templateId: string) => void;
  onEditBody: (replyId: number, body: string) => void;
  onSaveBody: (replyId: number, body: string) => void;
}) {
  const pending = replies.filter((reply) => reply.status !== "sent");

  return (
    <div className="flex flex-col gap-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight">Mailing</h1>
        <p className="text-sm text-muted-foreground">
          {pending.length === 0
            ? "No replies waiting for approval"
            : pending.length === 1
              ? "1 reply waiting for approval"
              : `${pending.length} replies waiting for approval`}
        </p>
      </div>

      {pending.length === 0 ? (
        <Card>
          <Empty>
            <EmptyHeader>
              <EmptyMedia variant="icon">
                <MailCheckIcon />
              </EmptyMedia>
              <EmptyTitle>Nothing to send</EmptyTitle>
              <EmptyDescription>
                When an email is checked for NCD, the reply appears here for
                approval before it is sent.
              </EmptyDescription>
            </EmptyHeader>
          </Empty>
        </Card>
      ) : (
        <div className="flex flex-col gap-4">
          {pending.map((reply) => (
            <Card key={reply.id}>
              <CardHeader>
                <CardTitle className="flex flex-wrap items-center gap-2">
                  {reply.to_address || "Unknown sender"}
                </CardTitle>
                <CardDescription>
                  {reply.subject || "NCD reply"}
                </CardDescription>
                <CardAction>
                  <Badge variant="outline">
                    {reply.vrn || "Vehicle"}
                  </Badge>
                </CardAction>
              </CardHeader>

              <CardContent className="flex flex-col gap-3">
                <Textarea
                  value={reply.body || ""}
                  onChange={(event) =>
                    onEditBody(reply.id, event.target.value)
                  }
                  onBlur={(event) =>
                    onSaveBody(reply.id, event.target.value)
                  }
                  className="h-72 max-h-[55vh] overflow-y-auto [field-sizing:fixed] font-mono text-xs leading-relaxed"
                  aria-label="Reply body"
                />
                {reply.error ? (
                  <p className="text-sm text-destructive">{reply.error}</p>
                ) : null}
              </CardContent>

              <CardFooter className="justify-between gap-3 border-t">
                <span className="text-xs text-muted-foreground">
                  {formatTime(reply.created_at)}
                </span>
                <div className="flex items-center gap-2">
                  <ReplyTemplateSelect
                    reply={reply}
                    templates={templates}
                    onSelectTemplate={onSelectTemplate}
                  />
                  <ButtonGroup>
                    <Button onClick={() => onSend(reply)}>
                      <SendIcon />
                      Send reply
                    </Button>
                    <Button
                      variant="outline"
                      onClick={() =>
                        reply.search_id && onOpenCase(reply.search_id)
                      }
                      disabled={!reply.search_id}
                    >
                      <FileTextIcon />
                      Details
                    </Button>
                    <Button
                      size="icon"
                      variant="outline"
                      onClick={() => onDismiss(reply)}
                      aria-label="Dismiss reply"
                    >
                      <XIcon />
                    </Button>
                  </ButtonGroup>
                </div>
              </CardFooter>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
