import { useEffect, useMemo, useState } from "react";
import { getCurrentWebview } from "@tauri-apps/api/webview";
import { open } from "@tauri-apps/plugin-dialog";
import { Activity, FolderPlus, Loader2, X } from "lucide-react";
import { call } from "../engine";
import { toast, useApp } from "../store";
import { Button, Card, CamelotPill, Page, Progress, QualityBadge, Switch } from "../ui";

export default function AnalyzePage() {
  const config = useApp((s) => s.config);
  const progress = useApp((s) => s.analysis);
  const errors = useApp((s) => s.analysisLog);
  const tracks = useApp((s) => s.tracks);
  const [paths, setPaths] = useState<string[]>([]);
  const [writeTags, setWriteTags] = useState<boolean | null>(null);
  const [force, setForce] = useState(false);
  const [startedAt, setStartedAt] = useState<number | null>(null);

  useEffect(() => {
    const un = getCurrentWebview().onDragDropEvent((e) => {
      if (e.payload.type === "drop") { const dropped = e.payload.paths; setPaths((p) => [...new Set([...p, ...dropped])]); }
    });
    return () => void un.then((f) => f());
  }, []);

  const add = async () => {
    const dirs = await open({ directory: true, multiple: true });
    if (dirs) setPaths((p) => [...new Set([...p, ...(Array.isArray(dirs) ? dirs : [dirs])])]);
  };

  const start = async () => {
    await call("analyze", { paths, write_tags: writeTags ?? config?.write_analysis_tags ?? false, force });
    setStartedAt(Date.now());
    toast("Análisis iniciado", "ok");
  };

  // last analyzed tracks inside the chosen folders, newest first
  const recent = useMemo(
    () => Object.values(tracks).filter((t) => paths.some((p) => t.path.startsWith(p))).slice(-30).reverse(),
    [tracks, paths],
  );

  return (
    <Page title="Analizar" subtitle="BPM, tonalidad, energía, loudness y calidad real de la música que ya tenés.">
      <div className="mx-auto flex max-w-3xl flex-col gap-5">
        <Card>
          <div className="mb-3 flex items-center justify-between">
            <h3 className="font-medium">Carpetas o archivos</h3>
            <Button size="sm" onClick={add}>
              <FolderPlus className="size-3.5" /> Agregar carpeta
            </Button>
          </div>
          {paths.length ? (
            <ul className="flex flex-col gap-1">
              {paths.map((p) => (
                <li key={p} className="flex items-center justify-between rounded-lg bg-zinc-100 px-3 py-1.5 text-sm dark:bg-zinc-800/60">
                  <span className="truncate">{p}</span>
                  <Button size="icon" variant="ghost" onClick={() => setPaths(paths.filter((x) => x !== p))} aria-label="Quitar">
                    <X className="size-3.5" />
                  </Button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="rounded-lg border border-dashed border-zinc-300 p-6 text-center text-sm text-zinc-500 dark:border-zinc-700">
              Arrastrá carpetas o archivos de audio acá, o tocá «Agregar carpeta».
            </p>
          )}
          <div className="mt-4 flex flex-col gap-3">
            <Switch
              checked={writeTags ?? config?.write_analysis_tags ?? false}
              onChange={setWriteTags}
              label="Escribir BPM y tonalidad en los tags de los archivos"
            />
            <Switch checked={force} onChange={setForce} label="Reanalizar aunque ya estén en caché" />
          </div>
          <div className="mt-5 flex justify-end">
            <Button variant="primary" disabled={!paths.length || !!progress} onClick={start}>
              {progress ? <Loader2 className="size-4 animate-spin" /> : <Activity className="size-4" />} Analizar
            </Button>
          </div>
        </Card>

        {progress && (
          <Card>
            <div className="mb-2 flex justify-between text-sm">
              <span>
                Analizando {progress.done} de {progress.total}
              </span>
              <span className="text-zinc-500">{startedAt && progress.done > 0 ? eta(startedAt, progress.done, progress.total) : ""}</span>
            </div>
            <Progress value={progress.total ? progress.done / progress.total : 0} />
            {progress.current && <p className="mt-2 truncate text-xs text-zinc-500">{progress.current}</p>}
          </Card>
        )}

        {errors.length > 0 && (
          <Card className="border-red-500/30">
            <h3 className="mb-2 text-sm font-medium text-red-500">{errors.length} archivos no se pudieron analizar</h3>
            <ul className="max-h-40 overflow-auto text-xs text-zinc-500">
              {errors.map((e) => (
                <li key={e.path} className="truncate">
                  {e.path}: {e.message}
                </li>
              ))}
            </ul>
          </Card>
        )}

        {recent.length > 0 && (
          <Card className="p-0">
            <ul className="divide-y divide-zinc-200 dark:divide-zinc-800">
              {recent.map((t) => (
                <li key={t.path} className="flex items-center gap-3 px-4 py-2 text-sm">
                  <span className="min-w-0 flex-1 truncate">
                    <span className="font-medium">{t.title}</span> <span className="text-zinc-500">{t.artist}</span>
                  </span>
                  <span className="w-14 text-right tabular-nums">{t.bpm?.toFixed(1)}</span>
                  <CamelotPill code={t.camelot} />
                  <QualityBadge quality={t.quality} note={t.quality_note} />
                </li>
              ))}
            </ul>
          </Card>
        )}
      </div>
    </Page>
  );
}

function eta(start: number, done: number, total: number) {
  const s = ((Date.now() - start) / done) * (total - done) / 1000;
  return s < 60 ? `~${Math.ceil(s)} s restantes` : `~${Math.ceil(s / 60)} min restantes`;
}
