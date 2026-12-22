import { useEffect, useState } from "react";
import { subHours } from "date-fns";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Spinner } from "@/components/ui/spinner";
import { DateTimePicker } from "@/components/datetime-picker";

export function ReprocessDialog({
  open,
  onOpenChange,
  onSubmit,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSubmit: (from: Date, to: Date) => Promise<boolean>;
}) {
  const [from, setFrom] = useState(() => subHours(new Date(), 24));
  const [to, setTo] = useState(() => new Date());
  const [busy, setBusy] = useState(false);
  const invalid = from.getTime() >= to.getTime();

  useEffect(() => {
    if (!open) return;
    const now = new Date();
    setTo(now);
    setFrom(subHours(now, 24));
  }, [open]);

  const submit = async () => {
    if (invalid) return;
    setBusy(true);
    try {
      const ok = await onSubmit(from, to);
      if (ok) onOpenChange(false);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:!max-w-md">
        <DialogHeader>
          <DialogTitle>Scan emails</DialogTitle>
          <DialogDescription>
            Choose the date and time range to scan for matching emails.
          </DialogDescription>
        </DialogHeader>

        <FieldGroup>
          <Field>
            <FieldLabel>From</FieldLabel>
            <DateTimePicker value={from} onChange={setFrom} />
          </Field>
          <Field>
            <FieldLabel>To</FieldLabel>
            <DateTimePicker value={to} onChange={setTo} />
          </Field>
        </FieldGroup>

        {invalid ? (
          <p className="text-sm text-destructive">
            The start time must be before the end time.
          </p>
        ) : null}

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={busy}>
            Cancel
          </Button>
          <Button onClick={submit} disabled={invalid || busy}>
            {busy ? <Spinner /> : null}
            Scan emails
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
