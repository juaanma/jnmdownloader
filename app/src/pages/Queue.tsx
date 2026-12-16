import { memo, useMemo, useRef, useState } from "react";
import { revealItemInDir } from "@tauri-apps/plugin-opener";
import {
  AlertCircle, Check, CheckCircle2, Clock, FolderOpen, Loader2, Music2, Pause, Play, RotateCcw, Search, SkipForward, X,
} from "lucide-react";
import { call } from "../engine";
import { getState, set, toast, useApp, type Candidate, type Job, type Status } from "../store";
import { Button, Dialog, Input, Page, Progress, cx, mmss } from "../ui";

const STATUS: Record<Status, { label: string; tone: string; spin?: boolean }> = {
  queued: { label: "En cola", tone: "text-zinc-500" },
  searching: { label: "Buscando", tone: "text-accent-2", spin: true },
  downloading: { label: "Descargando", tone: "text-accent", spin: true },
  converting: { label: "Convirtiendo", tone: "text-accent", spin: true },
  tagging: { label: "Etiquetando", tone: "text-accent", spin: true },
  analyzing: { label: "Analizando", tone: "text-accent-2", spin: true },
  retrying: { label: "Reintentando", tone: "text-amber-500", spin: true },
  done: { label: "Listo", tone: "text-emerald-500" },
  skipped: { label: "Ya estaba", tone: "text-emerald-500" },
  review: { label: "Revisar", tone: "text-amber-500" },
  paused: { label: "Pausado", tone: "text-zinc-500" },
  cancelled: { label: "Cancelado", tone: "text-zinc-500" },
  error: { label: "Error", tone: "text-red-500" },
};
const ACTIVE: Status[] = ["searching", "downloading", "converting", "tagging", "analyzing", "retrying"];

const speed = (b: number | null) => (b ? `${(b / 1_048_576).toFixed(1)} MB/s` : "");

export default function QueuePage() {
  const order = useApp((s) => s.jobOrder);
  const jobs = useApp((s) => s.jobs);
  const resolving = useApp((s) => s.resolving);
  const [filter, setFilter] = useState<"all" | "active" | "review" | "error">("all");
  const [reviewing, setReviewing] = useState<string | null>(null);

  const list = useMemo(() => {
    const all = order.map((id) => jobs[id]).filter(Boolean);
    if (filter === "active") return all.filter((j) => ACTIVE.includes(j.status) || j.status === "queued");
    if (filter === "review") return all.filter((j) => j.status === "review");
    if (filter === "error") return all.filter((j) => j.status === "error");
    return all;
  }, [order, jobs, filter]);

  const counts = useMemo(() => {
    const c = { total: order.length, done: 0, active: 0, review: 0, error: 0 };
    for (const id of order) {
      const s = jobs[id]?.status;
      if (s === "done" || s === "skipped") c.done++;
      else if (s === "review") c.review++;
      else if (s === "error") c.error++;
      else if (s && (ACTIVE.includes(s) || s === "queued")) c.active++;
    }
    return c;
  }, [order, jobs]);

  const clear = async () => {
    await call("jobs_clear");
    const keep = getState().jobOrder.filter((id) => !["done", "skipped", "cancelled"].includes(getState().jobs[id]?.status));
    set((s) => ({ jobOrder: keep, jobs: Object.fromEntries(keep.map((id) => [id, s.jobs[id]])) }));
  };

  const retryAll = () => list.filter((j) => j.status === "error").forEach((j) => call("job_retry", { id: j.id }));

  return (
    <Page
      title="Cola"
      subtitle={counts.total ? `${counts.done} de ${counts.total} listos · ${counts.active} en curso` : "Todavía no hay descargas."}
      actions={
        <>
          {counts.error > 0 && (
            <Button size="sm" onClick={retryAll}>
              <RotateCcw className="size-3.5" /> Reintentar errores
            </Button>
          )}
          <Button size="sm" variant="ghost" onClick={clear} disabled={!counts.done}>
            Limpiar terminados
          </Button>
        </>
      }
    >
      <div className="mb-4 flex gap-1">
        {(
          [
            ["all", `Todos ${counts.total}`],
            ["active", `En curso ${counts.active}`],
            ["review", `Revisar ${counts.review}`],
            ["error", `Errores ${counts.error}`],
          ] as const
        ).map(([k, l]) => (
          <button
            key={k}
            onClick={() => setFilter(k)}
            className={cx(
              "rounded-full px-3 py-1 text-xs font-medium transition-colors",
              filter === k ? "bg-accent text-white" : "bg-zinc-200/70 text-zinc-600 hover:bg-zinc-300/70 dark:bg-zinc-800 dark:text-zinc-400",
            )}
          >
            {l}
          </button>
        ))}
      </div>
      <div className="flex flex-col gap-2">
        {resolving > 0 && (
          <div className="flex items-center gap-3 rounded-xl border border-dashed border-zinc-300 p-4 text-sm text-zinc-500 dark:border-zinc-700">
            <Loader2 className="size-4 animate-spin text-accent" />
            Leyendo {resolving === 1 ? "el link" : `${resolving} links`}… las playlists grandes pueden tardar unos segundos.
          </div>
        )}
        {list.map((j) => (
          <JobCard key={j.id} job={j} onReview={() => setReviewing(j.id)} />
        ))}
      </div>
      {reviewing && jobs[reviewing] && <ReviewDialog job={jobs[reviewing]} onClose={() => setReviewing(null)} />}
    </Page>
  );
}

const JobCard = memo(function JobCard({ job, onReview }: { job: Job; onReview: () => void }) {
  const st = STATUS[job.status] ?? STATUS.queued;
  const active = ACTIVE.includes(job.status);
  const act = (m: string) => () => call(m, { id: job.id }).catch((e) => toast(e.message, "error"));
  const Icon = job.status === "done" || job.status === "skipped" ? CheckCircle2 : job.status === "error" ? AlertCircle : job.status === "queued" ? Clock : null;
  return (
    <div className="flex items-center gap-4 rounded-xl border border-zinc-200 bg-white p-3 [content-visibility:auto] [contain-intrinsic-size:auto_72px] dark:border-zinc-800/80 dark:bg-zinc-900/50">
      {job.thumbnail ? (
        <img src={job.thumbnail} alt="" loading="lazy" className="size-12 shrink-0 rounded-md object-cover" />
      ) : (
        <div className="grid size-12 shrink-0 place-items-center rounded-md bg-zinc-200 dark:bg-zinc-800">
          <Music2 className="size-5 text-zinc-500" />
        </div>
      )}
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline gap-2">
          <span className="truncate font-medium">{job.title}</span>
          <span className="truncate text-sm text-zinc-500">{job.artist}</span>
        </div>
        <div className="mt-1 flex items-center gap-3 text-xs">
          <span className={cx("flex items-center gap-1.5 font-medium", st.tone)}>
            {st.spin ? <Loader2 className="size-3.5 animate-spin" /> : Icon && <Icon className="size-3.5" />}
            {st.label}
          </span>
          {job.status === "downloading" && <span className="text-zinc-500 tabular-nums">{Math.round(job.progress * 100)}% · {speed(job.speed)}</span>}
          {job.score != null && <span className="text-zinc-500">Coincidencia {Math.round(job.score)}%</span>}
          {job.error && <span className={cx("truncate", job.status === "error" ? "text-red-500" : "text-zinc-500")}>{job.error}</span>}
          <span className="ml-auto truncate text-zinc-400 dark:text-zinc-600">{job.batch_title}</span>
        </div>
        {(active || job.status === "paused") && <Progress value={job.progress} className="mt-2" />}
      </div>
      <div className="flex shrink-0 items-center gap-1">
        {(job.status === "review" || (job.candidates.length > 0 && job.status !== "done")) && (
          <Button size="sm" variant={job.status === "review" ? "primary" : "soft"} onClick={onReview}>
            <Search className="size-3.5" /> Revisar
          </Button>
        )}
        {(job.status === "done" || job.status === "skipped") && job.path && (
          <Button size="icon" variant="ghost" title="Mostrar en la carpeta" onClick={() => revealItemInDir(job.path!)}>
            <FolderOpen className="size-4" />
          </Button>
        )}
        {(active || job.status === "queued") && (
          <Button size="icon" variant="ghost" title="Pausar" onClick={act("job_pause")}>
            <Pause className="size-4" />
          </Button>
        )}
        {job.status === "paused" && (
          <Button size="icon" variant="ghost" title="Reanudar" onClick={act("job_retry")}>
            <Play className="size-4" />
          </Button>
        )}
        {(job.status === "error" || job.status === "cancelled") && (
          <Button size="icon" variant="ghost" title="Reintentar" onClick={act("job_retry")}>
            <RotateCcw className="size-4" />
          </Button>
        )}
        {!["done", "skipped", "cancelled"].includes(job.status) && (
          <Button size="icon" variant="ghost" title="Cancelar" onClick={act("job_cancel")}>
            <X className="size-4" />
          </Button>
        )}
      </div>
    </div>
  );
});

function ReviewDialog({ job, onClose }: { job: Job; onClose: () => void }) {
  const audio = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState<string | null>(null);
  const [loadingUrl, setLoadingUrl] = useState<string | null>(null);
  const [manual, setManual] = useState("");

  const listen = async (c: Candidate) => {
    if (playing === c.url) {
      audio.current?.pause();
      return setPlaying(null);
    }
    setLoadingUrl(c.url);
    try {
      const { url } = await call<{ url: string }>("stream_url", { url: c.url });
      if (audio.current) {
        audio.current.src = url;
        await audio.current.play();
        setPlaying(c.url);
      }
    } catch (e) {
      toast(`No se pudo reproducir: ${(e as Error).message}`, "error");
    } finally {
      setLoadingUrl(null);
    }
  };

  const choose = async (url: string) => {
    audio.current?.pause();
    await call("job_choose", { id: job.id, url });
    toast("Descargando el elegido", "ok");
    onClose();
  };

  return (
    <Dialog open onClose={() => (audio.current?.pause(), onClose())} title={`Revisar: ${job.artist} - ${job.title}`} wide>
      <audio ref={audio} onEnded={() => setPlaying(null)} />
      <p className="mb-4 text-sm text-zinc-500">
        Ningún resultado superó el umbral de confianza, o querés confirmar cuál es. Escuchá los candidatos y elegí la versión correcta.
      </p>
      <div className="flex flex-col gap-2">
        {job.candidates.map((c) => (
          <div key={c.url} className="flex items-center gap-3 rounded-lg border border-zinc-200 p-2.5 dark:border-zinc-800">
            <Button size="icon" variant={playing === c.url ? "primary" : "soft"} onClick={() => listen(c)} aria-label="Escuchar">
              {loadingUrl === c.url ? <Loader2 className="size-4 animate-spin" /> : playing === c.url ? <Pause className="size-4" /> : <Play className="size-4" />}
            </Button>
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm font-medium">{c.title}</div>
              <div className="truncate text-xs text-zinc-500">
                {c.channel} · {c.duration ? mmss(c.duration) : "?"} · {c.source === "ytmusic" ? "YouTube Music" : "YouTube"}
              </div>
            </div>
            <span
              className={cx(
                "w-12 text-right text-sm font-semibold tabular-nums",
                c.score >= 75 ? "text-emerald-500" : c.score >= 55 ? "text-amber-500" : "text-red-500",
              )}
            >
              {Math.round(c.score)}
            </span>
            <Button size="sm" onClick={() => choose(c.url)}>
              <Check className="size-3.5" /> Elegir
            </Button>
          </div>
        ))}
        {!job.candidates.length && <p className="text-sm text-zinc-500">No se encontraron candidatos.</p>}
      </div>
      <div className="mt-5 flex gap-2">
        <Input className="flex-1" placeholder="…o pegá el link correcto de YouTube" value={manual} onChange={(e) => setManual(e.target.value)} />
        <Button disabled={!/^https?:\/\//.test(manual)} onClick={() => choose(manual)}>
          <SkipForward className="size-3.5" /> Usar este link
        </Button>
      </div>
    </Dialog>
  );
}
