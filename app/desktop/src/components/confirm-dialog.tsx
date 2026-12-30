import { useRef } from "react";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import type { ConfirmState } from "@/lib/types";

export function ConfirmDialog({
  state,
  onCancel,
  onConfirm,
}: {
  state: ConfirmState | null;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  // Keep the last dialog content while the dialog plays the close animation so
  // the text does not flash to a fallback title after Cancel is pressed.
  const lastState = useRef<ConfirmState | null>(null);
  if (state) lastState.current = state;
  const view = state ?? lastState.current;

  return (
    <AlertDialog open={Boolean(state)} onOpenChange={(open) => !open && onCancel()}>
      {view ? (
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{view.title || "Are you sure?"}</AlertDialogTitle>
            <AlertDialogDescription className="whitespace-pre-line">
              {view.text}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              variant={view.danger === false ? "default" : "destructive"}
              onClick={onConfirm}
            >
              {view.confirmLabel || "Continue"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      ) : null}
    </AlertDialog>
  );
}
