import { useEffect, useState } from "react";
import { open, save } from "@tauri-apps/plugin-dialog";
import { revealItemInDir } from "@tauri-apps/plugin-opener";
import { FileDown, FolderOpen, Library, ListMusic, Loader2 } from "lucide-react";
import { call } from "../engine";
import { saveConfig, toast, useApp } from "../store";
import { Button, Card, Field, Input, Page, Progress, Select, Switch, cx } from "../ui";

const FIELD_LABELS: Record<string, string> = {
  artist: "Artista", title: "Título", version: "Versión", album: "Álbum", label: "Sello", year: "Año", genre: "Género",
  bpm: "BPM", key: "Key", camelot: "Camelot", energy: "Energía", lufs: "LUFS", true_peak: "Pico", duration: "Duración",
  format: "Formato", quality: "Calidad", isrc: "ISRC", source: "Fuente", path: "Archivo",
};
const CAMELOT = Array.from({ length: 12 }, (_, i) => [`${i + 1}A`, `${i + 1}B`]).flat();

export default function ExportPage() {
  const config = useApp((s) => s.config);
  const progress = useApp((s) => s.analysis);
  const [sources, setSources] = useState<string[]>([]);
  const [format, setFormat] = useState<"txt" | "csv" | "json">("txt");
  const [sort, setSort] = useState("playlist");
  const [bpmMin, setBpmMin] = useState("");
  const [bpmMax, setBpmMax] = useState("");
  const [key, setKey] = useState("");
  const [compat, setCompat] = useState(true);
  const [minQ, setMinQ] = useState("");
  const [preview, setPreview] = useState<{ text: string; count: number; truncated: boolean } | null>(null);
  const [busy, setBusy] = useState(false);

  const fields = config?.export_fields ?? [];
  const params = () => ({
    sources: sources.length ? sources : null,
    format, sort, fields,
    filters: {
      bpm_min: bpmMin ? parseFloat(bpmMin) : null,
      bpm_max: bpmMax ? parseFloat(bpmMax) : null,
      keys_in: key && !compat ? [key] : null,
      compatible_with: key && compat ? key : null,
      min_quality: minQ || null,
    },
  });

  useEffect(() => {
    if (!config) return;
    let stale = false;
    const t = setTimeout(() => {
      setBusy(true);
      call<{ text: string; count: number; truncated: boolean }>("export_preview", params())
        .then((p) => !stale && setPreview(p))
        .catch((e) => !stale && toast(e.message, "error"))
        .finally(() => !stale && setBusy(false));
    }, 400);
    return () => {
      stale = true;
      clearTimeout(t);
    };
  }, [sources.join("|"), format, sort, bpmMin, bpmMax, key, compat, minQ, fields.join(","), !!config]);

  const pickSource = async (dir: boolean) => {
    const p = await open(dir ? { directory: true } : { filters: [{ name: "Playlist", extensions: ["m3u8", "m3u"] }] });
    if (typeof p === "string") setSources([p]);
  };

  const doSave = async () => {
    const dest = await save({ defaultPath: `deckr-export.${format}`, filters: [{ name: format.toUpperCase(), extensions: [format] }] });
    if (!dest) return;
    const r = await call<{ path: string; count: number }>("export_save", { dest, ...params() });
    toast(`${r.count} temas exportados`, "ok");
    revealItemInDir(r.path);
  };

  const toggleField = (f: string) =>
    saveConfig({ export_fields: fields.includes(f) ? fields.filter((x) => x !== f) : Object.keys(FIELD_LABELS).filter((k) => k === f || fields.includes(k)) });

  return (
    <Page
      title="Exportar"
      subtitle="Tu biblioteca o una playlist a TXT, CSV (Excel) o JSON, con todos los datos de cada tema."
      actions={
        <Button variant="primary" onClick={doSave} disabled={!preview?.count}>
          <FileDown className="size-4" /> Guardar {format.toUpperCase()}
        </Button>
      }
    >
      <div className="grid h-full grid-cols-[340px_1fr] gap-6">
        <div className="flex flex-col gap-4 overflow-auto pr-1">
          <Card className="flex flex-col gap-3 p-4">
            <Field label="Origen">
              <div className="flex flex-col gap-1.5">
                <SourceBtn active={!sources.length} onClick={() => setSources([])} icon={Library} label="Toda la biblioteca" />
                <SourceBtn active={sources.length > 0 && !/\.m3u8?$/i.test(sources[0])} onClick={() => pickSource(true)} icon={FolderOpen}
                  label={sources.length && !/\.m3u8?$/i.test(sources[0]) ? sources[0] : "Una carpeta…"} />
                <SourceBtn active={sources.length > 0 && /\.m3u8?$/i.test(sources[0])} onClick={() => pickSource(false)} icon={ListMusic}
                  label={sources.length && /\.m3u8?$/i.test(sources[0]) ? sources[0] : "Una playlist .m3u8…"} />
              </div>
            </Field>
            <Field label="Formato">
              <div className="grid grid-cols-3 gap-1 rounded-lg bg-zinc-200/70 p-1 dark:bg-zinc-800">
                {(["txt", "csv", "json"] as const).map((f) => (
                  <button key={f} onClick={() => setFormat(f)}
                    className={cx("rounded-md py-1 text-sm font-medium", format === f ? "bg-white shadow dark:bg-zinc-700" : "text-zinc-500")}>
                    {f.toUpperCase()}
                  </button>
                ))}
              </div>
            </Field>
            <Field label="Orden">
              <Select value={sort} onChange={(e) => setSort(e.target.value)}>
                <option value="playlist">Orden de la playlist / carpeta</option>
                <option value="bpm">BPM</option>
                <option value="camelot">Tonalidad (Camelot)</option>
                <option value="energy">Energía</option>
                <option value="artist">Artista</option>
              </Select>
            </Field>
          </Card>
          <Card className="flex flex-col gap-3 p-4">
            <div className="grid grid-cols-2 gap-2">
              <Field label="BPM mín"><Input value={bpmMin} onChange={(e) => setBpmMin(e.target.value)} inputMode="decimal" /></Field>
              <Field label="BPM máx"><Input value={bpmMax} onChange={(e) => setBpmMax(e.target.value)} inputMode="decimal" /></Field>
            </div>
            <Field label="Tonalidad">
              <Select value={key} onChange={(e) => setKey(e.target.value)}>
                <option value="">Todas</option>
                {CAMELOT.map((k) => <option key={k} value={k}>{k}</option>)}
              </Select>
            </Field>
            {key && <Switch checked={compat} onChange={setCompat} label="Incluir compatibles en la rueda" />}
            <Field label="Calidad mínima">
              <Select value={minQ} onChange={(e) => setMinQ(e.target.value)}>
                <option value="">Cualquiera</option>
                <option value="Baja">Baja</option>
                <option value="Media">Media</option>
                <option value="Alta">Alta</option>
                <option value="Lossless">Lossless</option>
              </Select>
            </Field>
          </Card>
          <Card className="p-4">
            <span className="text-xs font-medium tracking-wide text-zinc-500 uppercase">Campos</span>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {Object.entries(FIELD_LABELS).map(([k, l]) => (
                <button key={k} onClick={() => toggleField(k)}
                  className={cx("rounded-full px-2.5 py-1 text-xs font-medium transition-colors",
                    fields.includes(k) ? "bg-accent/15 text-accent" : "bg-zinc-200/70 text-zinc-500 dark:bg-zinc-800")}>
                  {l}
                </button>
              ))}
            </div>
          </Card>
        </div>

        <div className="flex min-h-0 flex-col">
          <div className="mb-2 flex items-center gap-2 text-sm text-zinc-500">
            {busy && <Loader2 className="size-3.5 animate-spin" />}
            Vista previa{preview ? ` · ${preview.count} temas` : ""}{preview?.truncated ? " (recortada)" : ""}
          </div>
          {progress && (
            <div className="mb-2">
              <p className="mb-1 text-xs text-zinc-500">Analizando los temas que faltan: {progress.done}/{progress.total}</p>
              <Progress value={progress.done / Math.max(1, progress.total)} />
            </div>
          )}
          <pre className="min-h-0 flex-1 overflow-auto rounded-xl border border-zinc-200 bg-white p-4 font-mono text-xs leading-relaxed select-text dark:border-zinc-800 dark:bg-zinc-950">
            {preview?.text ?? ""}
          </pre>
        </div>
      </div>
    </Page>
  );
}

function SourceBtn({ active, onClick, icon: Icon, label }: { active: boolean; onClick: () => void; icon: typeof Library; label: string }) {
  return (
    <button onClick={onClick}
      className={cx("flex items-center gap-2 truncate rounded-lg border px-3 py-2 text-left text-sm transition-colors",
        active ? "border-accent bg-accent/10 text-accent" : "border-zinc-300 hover:border-accent dark:border-zinc-700")}>
      <Icon className="size-4 shrink-0" /> <span className="truncate">{label}</span>
    </button>
  );
}
