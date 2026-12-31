import { createElement, useCallback, useEffect, useRef, useState } from "react";
import { getVersion } from "@tauri-apps/api/app";
import { listen } from "@tauri-apps/api/event";
import { toast } from "sonner";
import { UpdateToast } from "@/components/update-toast";
import {
  checkForUpdate,
  installUpdate,
  isTauri,
  type UpdateInfo,
} from "@/lib/api";

export type UpdaterStatus =
  | "idle"
  | "checking"
  | "available"
  | "downloading"
  | "installing"
  | "error";

export type UpdaterState = {
  status: UpdaterStatus;
  currentVersion: string;
  availableVersion: string | null;
  notes: string | null;
  downloaded: number;
  total: number | null;
  error: string | null;
};

const DEFAULT_VERSION = "3.0.2";

export function useUpdater() {
  const [state, setState] = useState<UpdaterState>({
    status: "idle",
    currentVersion: DEFAULT_VERSION,
    availableVersion: null,
    notes: null,
    downloaded: 0,
    total: null,
    error: null,
  });
  const currentVersionRef = useRef(DEFAULT_VERSION);
  const updateRef = useRef<UpdateInfo | null>(null);
  const notifiedRef = useRef<string | null>(null);
  const busyRef = useRef(false);

  useEffect(() => {
    if (!isTauri()) return;
    getVersion()
      .then((version) => {
        currentVersionRef.current = version;
        setState((prev) => ({ ...prev, currentVersion: version }));
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!isTauri()) return;
    let unlisten: (() => void) | undefined;
    listen<{ downloaded: number; total: number | null }>(
      "updater-progress",
      (event) => {
        setState((prev) => {
          if (prev.status !== "downloading" && prev.status !== "installing") {
            return prev;
          }
          const total = event.payload.total ?? prev.total;
          const finished =
            prev.status === "downloading" &&
            total != null &&
            total > 0 &&
            event.payload.downloaded >= total;
          return {
            ...prev,
            downloaded: event.payload.downloaded,
            total,
            status: finished ? "installing" : prev.status,
          };
        });
      },
    )
      .then((fn) => {
        unlisten = fn;
      })
      .catch(() => {});
    return () => {
      unlisten?.();
    };
  }, []);

  const installNow = useCallback(async () => {
    if (busyRef.current) return;
    if (!updateRef.current) return;
    if (!isTauri()) return;
    busyRef.current = true;
    setState((prev) => ({
      ...prev,
      status: "downloading",
      downloaded: 0,
      total: null,
      error: null,
    }));
    try {
      await installUpdate();
      // On Windows the app exits while the installer runs and restarts itself.
      busyRef.current = false;
      setState((prev) => ({
        ...prev,
        status: "idle",
        availableVersion: null,
        downloaded: 0,
        total: null,
      }));
      updateRef.current = null;
      toast.success("Update installed", {
        description: "Restart gearless to use the new version.",
      });
    } catch (err) {
      busyRef.current = false;
      const message = err instanceof Error ? err.message : String(err);
      setState((prev) => ({ ...prev, status: "error", error: message }));
      toast.error("Update failed", { description: message });
    }
  }, []);

  const checkForUpdates = useCallback(
    async (options: { auto?: boolean } = {}) => {
      if (busyRef.current) return;
      if (!isTauri()) {
        if (!options.auto) {
          toast("Up to date", {
            description: `You're on the latest version (v${currentVersionRef.current}).`,
          });
        }
        return;
      }
      busyRef.current = true;
      setState((prev) => ({ ...prev, status: "checking", error: null }));
      try {
        const update = await checkForUpdate();
        if (update) {
          updateRef.current = update;
          setState((prev) => ({
            ...prev,
            status: "available",
            availableVersion: update.version,
            notes: update.notes ?? null,
            error: null,
          }));
          if (notifiedRef.current !== update.version) {
            notifiedRef.current = update.version;
            toast.custom(
              (id) =>
                createElement(UpdateToast, {
                  id,
                  version: update.version,
                  onInstall: () => {
                    void installNow();
                  },
                }),
              {
                duration: 15000,
                unstyled: true,
                closeButton: false,
              },
            );
          }
        } else {
          updateRef.current = null;
          setState((prev) => ({
            ...prev,
            status: "idle",
            availableVersion: null,
            notes: null,
            error: null,
          }));
          if (!options.auto) {
            toast("Up to date", {
              description: `You're on the latest version (v${currentVersionRef.current}).`,
            });
          }
        }
      } catch (err) {
        const message = err instanceof Error ? err.message : String(err);
        if (options.auto) {
          // Background checks stay quiet when offline or GitHub is unreachable.
          setState((prev) => ({ ...prev, status: "idle" }));
        } else {
          setState((prev) => ({ ...prev, status: "error", error: message }));
        }
      } finally {
        busyRef.current = false;
      }
    },
    [installNow],
  );

  return {
    updater: state,
    checkForUpdates,
    installNow,
  };
}
