import * as React from "react";
import { XIcon } from "lucide-react";
import { cn } from "cn";
import { Button } from "@/components/ui/button";

function CloseButton({
  className,
  children,
  ...props
}: React.ComponentProps<typeof Button>) {
  return (
    <Button
      variant="ghost"
      size="icon-sm"
      className={cn("bg-secondary", className)}
      {...props}
    >
      <XIcon />
      {children ?? <span className="sr-only">Close</span>}
    </Button>
  );
}

export { CloseButton };
