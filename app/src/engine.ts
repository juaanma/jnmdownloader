import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";

type Message = {
  id?: number | null;
  result?: unknown;
  error?: { code: number; message: string };
  event?: string;
  data?: any;
};

let nextId = 1;
const pending = new Map<number, { resolve: (v: any) => void; reject: (e: Error) => void }>();
const listeners = new Map<string, Set<(data: any) => void>>();

function dispatch(event: string, data: any) {
  listeners.get(event)?.forEach((cb) => cb(data));
}

const ready = Promise.all([
  listen<Message>("engine", ({ payload }) => {
    if (payload.event) return dispatch(payload.event, payload.data);
    const p = payload.id != null ? pending.get(payload.id) : undefined;
    if (!p) return;
    pending.delete(payload.id!);
    payload.error ? p.reject(new Error(payload.error.message)) : p.resolve(payload.result);
  }),
  listen("engine-exit", () => {
    pending.forEach((p) => p.reject(new Error("El motor se cerró")));
    pending.clear();
    dispatch("engine-exit", null);
  }),
]);

/** Call a method of the Python engine and wait for its result. */
export function call<T = unknown>(method: string, params: Record<string, unknown> = {}): Promise<T> {
  const id = nextId++;
  return new Promise<T>((resolve, reject) => {
    pending.set(id, { resolve, reject });
    ready
      .then(() => invoke("engine_send", { message: JSON.stringify({ id, method, params }) }))
      .catch((e) => {
        pending.delete(id);
        reject(new Error(String(e)));
      });
  });
}

/** Subscribe to events pushed by the engine ("job", "track", "batch-done"…). Returns unsubscribe. */
export function on(event: string, cb: (data: any) => void): () => void {
  if (!listeners.has(event)) listeners.set(event, new Set());
  listeners.get(event)!.add(cb);
  return () => listeners.get(event)!.delete(cb);
}
