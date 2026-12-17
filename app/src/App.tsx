import { useEffect, useMemo, useState } from "react";
import { getVersion } from "@tauri-apps/api/app";
import { Activity, CheckCircle2, Download, FileOutput, Info, Library, ListOrdered, Settings, XCircle, type LucideIcon } from "lucide-react";
import { useApp } from "./store";
import { cx } from "./ui";
import Logo from "./components/Logo";
import DownloadPage from "./pages/Download";
import QueuePage from "./pages/Queue";
import LibraryPage from "./pages/Library";
import AnalyzePage from "./pages/Analyze";
import ExportPage from "./pages/Export";
import SettingsPage from "./pages/Settings";

type Section = "download" | "queue" | "library" | "analyze" | "export" | "settings";
const SECTIONS: { id: Section; label: string; icon: LucideIcon }[] = [
  { id: "download", label: "Descargar", icon: Download },
  { id: "queue", label: "Cola", icon: ListOrdered },
  { id: "library", label: "Biblioteca", icon: Library },
  { id: "analyze", label: "Analizar", icon: Activity },
  { id: "export", label: "Exportar", icon: FileOutput },
  { id: "settings", label: "Configuración", icon: Settings },
];
const BUSY = ["queued", "searching", "downloading", "converting", "tagging", "analyzing", "retrying"];

export default function App() {
  const [active, setActive] = useState<Section>("download");
  const theme = useApp((s) => s.config?.theme ?? "dark");
  const jobs = useApp((s) => s.jobs);
  const tracks = useApp((s) => s.tracks);
  const analysis = useApp((s) => s.analysis);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme !== "light");
  }, [theme]);

  const badges = useMemo(() => {
    const list = Object.values(jobs);
    return {
      queue: list.filter((j) => BUSY.includes(j.status)).length || null,
      review: list.filter((j) => j.status === "review").length || null,
      library: Object.keys(tracks).length || null,
    };
  }, [jobs, tracks]);

  const page = {
    download: <DownloadPage goQueue={() => setActive("queue")} />,
    queue: <QueuePage />,
    library: <LibraryPage goAnalyze={() => setActive("analyze")} />,
    analyze: <AnalyzePage />,
    export: <ExportPage />,
    settings: <SettingsPage />,
  }[active];

  return (
    <div className="flex h-full">
      <aside className="flex w-60 shrink-0 flex-col border-r border-zinc-200 bg-white dark:border-white/[.06] dark:bg-zinc-900/40 dark:backdrop-blur-xl">
        <div className="flex items-center gap-2.5 px-5 py-6">
          <Logo className="size-8" />
          <span className="text-brand font-display text-xl font-bold tracking-wide">BEATDECK</span>
        </div>
        <nav className="flex flex-1 flex-col gap-1 px-3">
          {SECTIONS.map(({ id, label, icon: Icon }) => {
            const count = id === "queue" ? badges.queue : id === "library" ? badges.library : null;
            return (
              <button
                key={id}
                onClick={() => setActive(id)}
                aria-current={active === id ? "page" : undefined}
                className={cx(
                  "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors duration-150",
                  active === id
                    ? "bg-accent/12 text-zinc-900 shadow-[inset_2px_0_0_var(--color-accent)] dark:bg-gradient-to-r dark:from-accent/20 dark:to-transparent dark:text-white"
                    : "text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900 dark:text-zinc-400 dark:hover:bg-zinc-800/60 dark:hover:text-zinc-100",
                )}
              >
                <Icon className={cx("size-4", active === id && "text-accent")} />
                <span className="flex-1 text-left">{label}</span>
                {id === "queue" && badges.review && <span className="rounded-full bg-amber-500 px-1.5 text-[10px] font-bold text-white">{badges.review}</span>}
                {count != null && <span className="text-xs tabular-nums text-zinc-400">{count}</span>}
                {id === "analyze" && analysis && <span className="size-2 animate-pulse rounded-full bg-accent-2" />}
              </button>
            );
          })}
        </nav>
        <EngineBadge />
      </aside>
      <main key={active} className="min-w-0 flex-1 animate-[fade_.18s_ease-out]">
        {page}
      </main>
      <Toasts />
    </div>
  );
}

function EngineBadge() {
  const status = useApp((s) => s.engine);
  const [version, setVersion] = useState("");
  // the app's version (tauri.conf.json, set by release.ps1), not the engine's, so it changes with each update
  useEffect(() => void getVersion().then(setVersion), []);
  const [dot, text] =
    status.state === "ok"
      ? ["bg-emerald-500", `Actualización v${version}`]
      : status.state === "error"
        ? ["bg-red-500", status.message]
        : ["bg-amber-500 animate-pulse", "Conectando con el motor…"];
  return (
    <div className="m-3 flex items-center gap-2 rounded-lg bg-zinc-100 px-3 py-2 text-xs text-zinc-500 dark:bg-zinc-800/50 dark:text-zinc-400" role="status">
      <span className={`size-2 shrink-0 rounded-full ${dot}`} />
      <span className="truncate" title={text}>
        {text}
      </span>
    </div>
  );
}

function Toasts() {
  const toasts = useApp((s) => s.toasts);
  return (
    <div className="pointer-events-none fixed right-5 bottom-5 z-50 flex w-96 flex-col gap-2" aria-live="polite">
      {toasts.map((t) => {
        const Icon = t.kind === "ok" ? CheckCircle2 : t.kind === "error" ? XCircle : Info;
        return (
          <div
            key={t.id}
            className="pointer-events-auto flex animate-[toast_.2s_ease-out] items-start gap-3 rounded-xl border border-zinc-200 bg-white p-3 text-sm shadow-xl dark:border-white/10 dark:bg-zinc-900/90 dark:backdrop-blur-md"
          >
            <Icon className={cx("mt-0.5 size-4 shrink-0", t.kind === "ok" ? "text-emerald-500" : t.kind === "error" ? "text-red-500" : "text-accent")} />
            <span className="break-words">{t.text}</span>
          </div>
        );
      })}
    </div>
  );
}
