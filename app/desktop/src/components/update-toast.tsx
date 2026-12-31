import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardAction,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { CloseButton } from "@/components/ui/close-button";

export function UpdateToast({
  id,
  version,
  onInstall,
}: {
  id: string | number;
  version: string;
  onInstall: () => void;
}) {
  return (
    <Card
      size="sm"
      className="w-[356px] max-w-[calc(100vw-2rem)] gap-3 shadow-lg"
    >
      <CardHeader>
        <CardTitle>Update available</CardTitle>
        <CardDescription>
          gearless v{version} is ready to install.
        </CardDescription>
        <CardAction>
          <CloseButton onClick={() => toast.dismiss(id)} />
        </CardAction>
      </CardHeader>
      <CardFooter className="justify-end">
        <Button
          size="sm"
          onClick={() => {
            toast.dismiss(id);
            onInstall();
          }}
        >
          Update now
        </Button>
      </CardFooter>
    </Card>
  );
}
