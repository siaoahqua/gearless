import {
  AlertCircleIcon,
  CheckCircle2Icon,
  InfoIcon,
} from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { CloseButton } from "@/components/ui/close-button";
import {
  Card,
  CardAction,
  CardContent,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { StatusBadge } from "@/components/status-badge";
import type { Status } from "@/lib/types";

export function AccountDialog({
  open,
  onOpenChange,
  status,
  credEmail,
  onCredEmailChange,
  credPassword,
  onCredPasswordChange,
  onSignIn,
  onSignInSaved,
  onSignOut,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  status: Status | null;
  credEmail: string;
  onCredEmailChange: (value: string) => void;
  credPassword: string;
  onCredPasswordChange: (value: string) => void;
  onSignIn: () => void;
  onSignInSaved: () => void;
  onSignOut: () => void;
}) {
  const token = status?.token || {};
  const creds = status?.credentials || {};
  const emailFull = creds.email_full || creds.email || "";

  const tokenBadge = token.valid
    ? { text: "Connected", tone: "ok" as const }
    : token.exists
      ? { text: "Sign-in expired", tone: "warn" as const }
      : { text: "Not signed in", tone: "neutral" as const };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="overflow-hidden p-0 sm:!max-w-lg" showCloseButton={false}>
        <DialogHeader className="sr-only">
          <DialogTitle>GEARS account</DialogTitle>
          <DialogDescription>Sign in to keep NCD checks running.</DialogDescription>
        </DialogHeader>

        <Card className="w-full border-0 shadow-none">
          <CardHeader>
            <CardTitle>GEARS account</CardTitle>
            <CardAction>
              <div className="flex items-center gap-1">
                <StatusBadge tone={tokenBadge.tone}>{tokenBadge.text}</StatusBadge>
                <CloseButton
                  onClick={() => onOpenChange(false)}
                  aria-label="Close account"
                />
              </div>
            </CardAction>
          </CardHeader>

          <CardContent className="flex flex-col gap-6">
            {token.valid ? (
              <Alert>
                <CheckCircle2Icon />
                <AlertTitle>Signed in to GEARS</AlertTitle>
                <AlertDescription>
                  Token valid until {token.expires_display || "later today"}.
                </AlertDescription>
              </Alert>
            ) : token.exists ? (
              <Alert variant="destructive">
                <AlertCircleIcon />
                <AlertTitle>Sign-in expired</AlertTitle>
                <AlertDescription>
                  Sign in again with your saved credentials.
                </AlertDescription>
              </Alert>
            ) : (
              <Alert>
                <InfoIcon />
                <AlertTitle>Not signed in</AlertTitle>
                <AlertDescription>
                  Sign in to keep checking NCD emails.
                </AlertDescription>
              </Alert>
            )}

            <FieldGroup>
              <div className="grid gap-2">
                <FieldLabel htmlFor="account-email">Email</FieldLabel>
                <Input
                  id="account-email"
                  type="email"
                  autoComplete="username"
                  placeholder={emailFull || "you@example.com"}
                  value={credEmail}
                  onChange={(event) => onCredEmailChange(event.target.value)}
                  disabled={Boolean(token.valid)}
                />
              </div>
              <div className="grid gap-2">
                <FieldLabel htmlFor="account-password">Password</FieldLabel>
                <Input
                  id="account-password"
                  type="password"
                  autoComplete="current-password"
                  placeholder="GEARS password"
                  value={credPassword}
                  onChange={(event) => onCredPasswordChange(event.target.value)}
                  disabled={Boolean(token.valid)}
                />
              </div>
              <Field>
                <FieldDescription>
                  Signing in saves these credentials with Windows DPAPI.
                </FieldDescription>
              </Field>
            </FieldGroup>
          </CardContent>

          <CardFooter className="flex-col gap-2">
            {token.valid ? (
              <Button
                variant="outline"
                className="w-full text-destructive"
                onClick={onSignOut}
              >
                Sign out
              </Button>
            ) : (
              <>
                <Button className="w-full" onClick={onSignIn}>
                  Sign in
                </Button>
                {creds.configured ? (
                  <Button
                    variant="outline"
                    className="w-full"
                    onClick={onSignInSaved}
                  >
                    Sign in using saved credentials
                  </Button>
                ) : null}
              </>
            )}
          </CardFooter>
        </Card>
      </DialogContent>
    </Dialog>
  );
}
