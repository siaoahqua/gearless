import { useState } from "react";
import { SearchIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Drawer,
  DrawerClose,
  DrawerContent,
  DrawerDescription,
  DrawerFooter,
  DrawerHeader,
  DrawerTitle,
} from "@/components/ui/drawer";
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import { Spinner } from "@/components/ui/spinner";
import { ReprocessDialog } from "@/components/reprocess-dialog";
import type { EmailMatch } from "@/lib/types";

export function ProcessEmailsModal({
  open,
  onOpenChange,
  onPreviewEmails,
  onProcessEmails,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onPreviewEmails: (from: Date, to: Date) => Promise<EmailMatch[] | null>;
  onProcessEmails: (matches: EmailMatch[]) => Promise<boolean>;
}) {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [matches, setMatches] = useState<EmailMatch[]>([]);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [processing, setProcessing] = useState(false);

  const scanEmails = async (from: Date, to: Date) => {
    const result = await onPreviewEmails(from, to);
    if (result === null) return false;
    setMatches(result);
    setSelectedIds(new Set(result.map((match) => match.id)));
    setDrawerOpen(true);
    return true;
  };

  const toggleSelected = (id: string, checked: boolean) => {
    setSelectedIds((current) => {
      const next = new Set(current);
      if (checked) next.add(id);
      else next.delete(id);
      return next;
    });
  };

  const allSelected =
    matches.length > 0 && selectedIds.size === matches.length;

  const processSelected = async () => {
    const selected = matches.filter((match) => selectedIds.has(match.id));
    if (!selected.length) return;
    setProcessing(true);
    try {
      const ok = await onProcessEmails(selected);
      if (ok) {
        setDrawerOpen(false);
        setSelectedIds(new Set());
      }
    } finally {
      setProcessing(false);
    }
  };

  return (
    <>
      <ReprocessDialog
        open={open}
        onOpenChange={onOpenChange}
        onSubmit={scanEmails}
      />

      <Drawer open={drawerOpen} onOpenChange={setDrawerOpen}>
        <DrawerContent className="max-h-[85vh]">
          <DrawerHeader>
            <DrawerTitle>Matching emails</DrawerTitle>
            <DrawerDescription>
              {matches.length
                ? `${matches.length} matching email${matches.length === 1 ? "" : "s"} found. Select which to check.`
                : "No matching emails were found in that range."}
            </DrawerDescription>
          </DrawerHeader>

          <div className="flex-1 overflow-y-auto px-4 pb-2">
            {matches.length === 0 ? (
              <Empty className="border">
                <EmptyHeader>
                  <EmptyMedia variant="icon">
                    <SearchIcon />
                  </EmptyMedia>
                  <EmptyTitle>No matching emails</EmptyTitle>
                  <EmptyDescription>
                    Try a wider date range or check the watched address.
                  </EmptyDescription>
                </EmptyHeader>
              </Empty>
            ) : (
              <>
                <div className="sticky top-0 z-10 flex items-center gap-2 border-b bg-popover py-2">
                  <Checkbox
                    id="select-all-emails"
                    checked={allSelected}
                    onCheckedChange={(value) =>
                      setSelectedIds(
                        value
                          ? new Set(matches.map((match) => match.id))
                          : new Set(),
                      )
                    }
                  />
                  <label
                    htmlFor="select-all-emails"
                    className="text-sm font-medium"
                  >
                    Select all
                  </label>
                  <span className="ml-auto text-xs text-muted-foreground">
                    {selectedIds.size} selected
                  </span>
                </div>

                <div className="divide-y">
                  {matches.map((match) => {
                    const identifierItems = match.identifiers?.length
                      ? match.identifiers
                      : Object.entries(match.variables || {})
                          .filter(([, value]) => value)
                          .map(([key, value]) => ({
                            label: key,
                            value,
                          }));
                    const identifiers = identifierItems
                      .map((item) =>
                        item.value
                          ? `${item.label || "Identifier"}: ${item.value}`
                          : "",
                      )
                      .filter(Boolean)
                      .join(" · ");
                    return (
                      <label
                        key={match.id}
                        className="flex cursor-pointer items-start gap-3 py-3"
                      >
                        <Checkbox
                          checked={selectedIds.has(match.id)}
                          onCheckedChange={(value) =>
                            toggleSelected(match.id, Boolean(value))
                          }
                          className="mt-0.5"
                        />
                        <div className="min-w-0 flex-1 space-y-1">
                          <div className="line-clamp-2 text-sm font-medium">
                            {match.subject || "No subject"}
                          </div>
                          <div className="text-xs text-muted-foreground">
                            {match.received || ""}
                            {identifiers ? ` · ${identifiers}` : ""}
                          </div>
                        </div>
                      </label>
                    );
                  })}
                </div>
              </>
            )}
          </div>

          <DrawerFooter className="flex-row justify-end">
            <DrawerClose asChild>
              <Button variant="outline">Cancel</Button>
            </DrawerClose>
            <Button
              onClick={processSelected}
              disabled={!selectedIds.size || processing}
            >
              {processing ? <Spinner /> : null}
              Process selected ({selectedIds.size})
            </Button>
          </DrawerFooter>
        </DrawerContent>
      </Drawer>
    </>
  );
}
