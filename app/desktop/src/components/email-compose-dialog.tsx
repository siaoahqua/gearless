import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Field, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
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
import type { ReplyTemplate } from "@/lib/types";

export type ComposeState = {
  to: string;
  subject: string;
  body: string;
  templateId?: string;
  checkedEmailId?: number;
};

export function EmailComposeDialog({
  open,
  onOpenChange,
  value,
  onChange,
  onSend,
  busy,
  templates,
  onSelectTemplate,
  onRecipientBlur,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  value: ComposeState | null;
  onChange: (value: ComposeState) => void;
  onSend: () => void;
  busy: boolean;
  templates: ReplyTemplate[];
  onSelectTemplate: (templateId: string) => void;
  onRecipientBlur: () => void;
}) {
  const items = templates.map((template) => ({
    label: template.name,
    value: template.id,
  }));
  const currentId = value?.templateId || templates[0]?.id || "default";

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:!max-w-xl">
        <DialogHeader>
          <DialogTitle>Send email</DialogTitle>
          <DialogDescription>
            Choose the recipient and review the details before sending.
          </DialogDescription>
        </DialogHeader>

        {value ? (
          <div className="flex flex-col gap-4">
            <Field>
              <FieldLabel htmlFor="compose-to">To</FieldLabel>
              <Input
                id="compose-to"
                type="email"
                value={value.to}
                onChange={(event) =>
                  onChange({ ...value, to: event.target.value })
                }
                onBlur={onRecipientBlur}
                placeholder="name@example.com"
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="compose-subject">Subject</FieldLabel>
              <Input
                id="compose-subject"
                value={value.subject}
                onChange={(event) =>
                  onChange({ ...value, subject: event.target.value })
                }
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="compose-body">Content</FieldLabel>
              <Textarea
                id="compose-body"
                value={value.body}
                onChange={(event) =>
                  onChange({ ...value, body: event.target.value })
                }
                className="h-64 max-h-[50vh] overflow-y-auto [field-sizing:fixed] font-mono text-xs leading-relaxed"
              />
            </Field>
          </div>
        ) : null}

        <DialogFooter className="flex flex-row items-center justify-between gap-2 sm:justify-between">
          <Select
            items={items}
            value={currentId}
            onValueChange={(id) => {
              if (id && id !== currentId) onSelectTemplate(id);
            }}
            disabled={!value || busy}
          >
            <SelectTrigger
              className="w-full max-w-48"
              aria-label="Email template"
            >
              <SelectValue placeholder="Select a template" />
            </SelectTrigger>
            <SelectContent align="start">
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
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              onClick={() => onOpenChange(false)}
              disabled={busy}
            >
              Cancel
            </Button>
            <Button
              onClick={onSend}
              disabled={
                busy ||
                !value ||
                !value.to.includes("@") ||
                !value.body.trim()
              }
            >
              Send email
            </Button>
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
