import { useSyncExternalStore } from "react";
import { isPermissionGranted, requestPermission, sendNotification } from "@tauri-apps/plugin-notification";
import { call, on } from "./engine";

export type Status =
  | "queued" | "searching" | "downloading" | "converting" | "tagging" | "analyzing" | "done" | "skipped"
  | "review" | "paused" | "cancelled" | "error" | "retrying";

export type Candidate = {
  url: string; title: string; channel: string; duration: number | null; score: number; source: string;
  thumbnail?: string;
};

export type Job = {
  id: string; batch: string; batch_title: string; index: number; title: string; artist: string;
  thumbnail: string | null; status: Status; progress: number; speed: number | null; error: string | null;
  path: string | null; score: number | null; candidates: Candidate[];
};

export type Track = {
  path: string; filename: string; artist: string; title: string; album: string; label: string; year: string;
  genre: string; isrc: string; source: string; bpm: number; key: string; key_short: string; camelot: string;
  energy: number; lufs: number | null; true_peak: number | null; duration: number; format: string; codec: string;
  bitrate: number; sample_rate: number; channels: number; size: number; quality: string; quality_note: string;
  cover: string | null;
};

export type Config = {
  output_dir: string; format: string; workers: number; filename_template: string; organize: string;
  write_m3u8: boolean; cookies_browser: string; match_threshold: number; bpm_min: number; bpm_max: number; write_analysis_tags: boolean;
  normalize: boolean; normalize_target_lufs: number; export_fields: string[]; language: string; theme: string;
};

export type EngineInfo = { version: string; python: string; ffmpeg: boolean; js_runtime: string | null; ytdlp: string };
export type Toast = { id: number; kind: "ok" | "error" | "info"; text: string };

type State = {
  engine: { state: "connecting" } | { state: "ok"; info: EngineInfo } | { state: "error"; message: string };
  jobs: Record<string, Job>;
  jobOrder: string[];
  resolving: number; // links sent to the queue that are still being read
  tracks: Record<string, Track>;
  analysis: { done: number; total: number; current: string | null } | null;
  analysisLog: { path: string; message: string }[];
  config: Config | null;
  toasts: Toast[];
};

let state: State = {
  engine: { state: "connecting" }, jobs: {}, jobOrder: [], resolving: 0, tracks: {}, analysis: null, analysisLog: [],
  config: null, toasts: [],
};
const subs = new Set<() => void>();

export function set(fn: (s: State) => Partial<State>) {
  state = { ...state, ...fn(state) };
  subs.forEach((cb) => cb());
}

/** Read a slice of the global state. The selector must return a stable reference (no new objects). */
export function useApp<T>(select: (s: State) => T): T {
  return useSyncExternalStore(
    (cb) => (subs.add(cb), () => subs.delete(cb)),
    () => select(state),
  );
}

export const getState = () => state;

let toastId = 1;
export function toast(text: string, kind: Toast["kind"] = "info") {
  const id = toastId++;
  set((s) => ({ toasts: [...s.toasts, { id, kind, text }] }));
  setTimeout(() => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })), kind === "error" ? 7000 : 4000);
}

export async function saveConfig(changes: Partial<Config>) {
  try {
    const config = await call<Config>("set_config", { changes });
    set(() => ({ config }));
  } catch (e) {
    toast(String((e as Error).message), "error");
  }
}

async function notify(title: string, body: string) {
  let ok = await isPermissionGranted();
  if (!ok) ok = (await requestPermission()) === "granted";
  if (ok) sendNotification({ title, body });
}

/** Wire engine events into the store. Called once at startup. */
export function startSync() {
  call<EngineInfo>("ping")
    .then((info) => set(() => ({ engine: { state: "ok", info } })))
    .catch((e) => set(() => ({ engine: { state: "error", message: e.message } })));
  call<Config>("get_config").then((config) => set(() => ({ config })));
  call<Job[]>("jobs").then((jobs) =>
    set(() => ({ jobs: Object.fromEntries(jobs.map((j) => [j.id, j])), jobOrder: jobs.map((j) => j.id) })),
  );
  call<Track[]>("library").then((tracks) => set(() => ({ tracks: Object.fromEntries(tracks.map((t) => [t.path, t])) })));

  on("job", (job: Job) =>
    set((s) => ({
      jobs: { ...s.jobs, [job.id]: job },
      jobOrder: s.jobs[job.id] ? s.jobOrder : [...s.jobOrder, job.id],
    })),
  );
  on("track", (t: Track) => set((s) => ({ tracks: { ...s.tracks, [t.path]: t } })));
  on("analysis-progress", (p) =>
    set((s) => ({ analysis: p.done >= p.total ? null : p, analysisLog: p.done === 0 ? [] : s.analysisLog })),
  );
  on("analysis-error", (e) => set((s) => ({ analysisLog: [...s.analysisLog.slice(-200), e] })));
  const resolved = () => set((s) => ({ resolving: Math.max(0, s.resolving - 1) }));
  on("batch", resolved);
  on("enqueue-error", (e) => {
    resolved();
    toast(`${e.input}: ${e.message}`, "error");
  });
  on("batch-done", (b) => {
    const ok = (b.counts.done ?? 0) + (b.counts.skipped ?? 0);
    const bad = (b.counts.error ?? 0) + (b.counts.review ?? 0);
    const text = `${ok} listos${bad ? `, ${bad} para revisar` : ""}`;
    toast(`${b.title}: ${text}`, bad ? "info" : "ok");
    notify(`Terminó: ${b.title}`, text);
  });
  on("engine-exit", () => set(() => ({ engine: { state: "error", message: "El motor se cerró. Reiniciá la app." } })));
}
