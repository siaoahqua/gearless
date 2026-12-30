import { useState } from "react";
import { format, set } from "date-fns";
import { CalendarIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

export function DateTimePicker({
  value,
  onChange,
}: {
  value: Date;
  onChange: (value: Date) => void;
}) {
  const [open, setOpen] = useState(false);
  const timeValue = format(value, "HH:mm");

  const updateTime = (text: string) => {
    const [hours, minutes] = text.split(":").map(Number);
    if (!Number.isFinite(hours) || !Number.isFinite(minutes)) return;
    onChange(set(value, { hours, minutes, seconds: 0, milliseconds: 0 }));
  };

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger
        render={
          <Button
            type="button"
            variant="outline"
            className="w-full justify-between text-left font-normal"
          />
        }
      >
        <span className="flex items-center gap-2">
          <CalendarIcon />
          {format(value, "PPP")}
        </span>
        <span className="text-muted-foreground">{format(value, "p")}</span>
      </PopoverTrigger>
      <PopoverContent className="w-auto p-0" align="start">
        <Calendar
          mode="single"
          selected={value}
          defaultMonth={value}
          onSelect={(date) => {
            if (!date) return;
            onChange(
              set(date, {
                hours: value.getHours(),
                minutes: value.getMinutes(),
                seconds: 0,
                milliseconds: 0,
              }),
            );
          }}
        />
        <div className="border-t p-3">
          <Label htmlFor="datetime-time" className="mb-2 block text-xs">
            Time
          </Label>
          <Input
            id="datetime-time"
            type="time"
            value={timeValue}
            onChange={(event) => updateTime(event.target.value)}
          />
        </div>
      </PopoverContent>
    </Popover>
  );
}
