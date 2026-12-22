export type ApiOptions = {
  method?: string;
  body?: unknown;
};

export function isTauri() {
  return typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
}

export function isMockMode() {
  return (
    !isTauri() &&
    (import.meta.env.DEV || new URLSearchParams(window.location.search).has("mock"))
  );
}

type TauriInvoke = (command: string, args?: Record<string, unknown>) => Promise<unknown>;

async function tauriInvoke(command: string, args?: Record<string, unknown>) {
  const api = (window as unknown as { __TAURI_INTERNALS__?: { invoke: TauriInvoke } })
    .__TAURI_INTERNALS__;
  if (!api?.invoke) throw new Error("The desktop bridge is not available.");
  return api.invoke(command, args);
}

export async function api<T>(path: string, options: ApiOptions = {}): Promise<T> {
  const method = (options.method || "GET").toUpperCase();
  const body = options.body ?? null;

  if (isMockMode()) {
    const { mockApi } = await import("./mock");
    return mockApi<T>(path, method, body);
  }

  if (isTauri()) {
    const result = (await tauriInvoke("api_request", {
      path,
      method,
      body,
    })) as { status: number; data: T & { error?: string } };
    if (result.status < 200 || result.status >= 300) {
      throw new Error(result.data?.error || `HTTP ${result.status}`);
    }
    return result.data;
  }

  const response = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
  return data;
}

export type UpdateInfo = {
  version: string;
  current_version: string;
  notes?: string | null;
  date?: string | null;
};

export async function checkForUpdate(): Promise<UpdateInfo | null> {
  return (await tauriInvoke("check_update")) as UpdateInfo | null;
}

export async function installUpdate(): Promise<void> {
  await tauriInvoke("install_update");
}

export async function quitDesktop() {
  if (isTauri()) {
    await tauriInvoke("quit_app");
  }
}
