import { useEffect, useState } from "react";
import { CopyIcon, MinusIcon, SquareIcon, XIcon } from "lucide-react";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { Button } from "@/components/ui/button";
import { isTauri } from "@/lib/api";
import { cn } from "@/lib/utils";

export function WindowControls() {
  const [maximized, setMaximized] = useState(false);

  useEffect(() => {
    if (!isTauri()) return;
    const appWindow = getCurrentWindow();
    let unlisten: (() => void) | undefined;

    const sync = () => {
      appWindow.isMaximized().then(setMaximized).catch(() => {});
    };

    sync();
    appWindow
      .onResized(sync)
      .then((cleanup) => {
        unlisten = cleanup;
      })
      .catch(() => {});

    return () => unlisten?.();
  }, []);

  const run = (action: "minimize" | "maximize" | "close") => {
    if (!isTauri()) return;
    const appWindow = getCurrentWindow();
    if (action === "minimize") void appWindow.minimize();
    if (action === "maximize") void appWindow.toggleMaximize();
    if (action === "close") void appWindow.close();
  };

  return (
    <div
      className="ml-1 flex items-center gap-0.5 border-l pl-2"
      data-tauri-drag-region="false"
    >
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={() => run("minimize")}
        aria-label="Minimize"
      >
        <MinusIcon />
      </Button>
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={() => run("maximize")}
        aria-label={maximized ? "Restore" : "Maximize"}
      >
        {maximized ? <CopyIcon className="size-3.5" /> : <SquareIcon className="size-3.5" />}
      </Button>
      <Button
        variant="ghost"
        size="icon-sm"
        className={cn("hover:bg-destructive hover:text-white")}
        onClick={() => run("close")}
        aria-label="Close"
      >
        <XIcon />
      </Button>
    </div>
  );
}
