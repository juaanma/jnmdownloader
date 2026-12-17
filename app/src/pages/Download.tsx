import { useEffect, useState } from "react";
import { getCurrentWebview } from "@tauri-apps/api/webview";
import { open } from "@tauri-apps/plugin-dialog";
import { AlertTriangle, Download as DownloadIcon, FileText, FolderOpen, Loader2, Music2, Sparkles } from "lucide-react";
import { call } from "../engine";
import { set, toast, useApp } from "../store";
import { Button, Card, Field, Page, Select, cx, mmss } from "../ui";

type Preview = { platform: string; kind: string; title: string; uploader: string; thumbnail: string | null; count: number; duration: number };

const PLATFORM: Record<string, { label: string; color: string }> = {
  spotify: { label: "Spotify", color: "bg-[#1db954]/15 text-[#1db954]" },
  youtube: { label: "YouTube", color: "bg-red-500/15 text-red-500" },
  youtube_music: { label: "YouTube Music", color: "bg-red-500/15 text-red-500" },
  soundcloud: { label: "SoundCloud", color: "bg-orange-500/15 text-orange-500" },
  search: { label: "Búsqueda", color: "bg-accent/15 text-accent" },
  other: { label: "Otro sitio", color: "bg-zinc-500/15 text-zinc-500" },
};
const KIND: Record<string, string> = { track: "Tema", album: "Álbum", playlist: "Playlist", channel: "Canal", artist: "Artista" };
export const FORMATS = [
  ["mp3", "MP3 320 kbps"], ["aiff", "AIFF"], ["wav", "WAV"], ["flac", "FLAC"], ["m4a", "M4A (AAC)"],
  ["original", "Original sin recodificar (mejor calidad)"],
];

export default function DownloadPage({ goQueue }: { goQueue: () => void }) {
  const config = useApp((s) => s.config);
  const engine = useApp((s) => s.engine);
  const [text, setText] = useState("");
  const [format, setFormat] = useState<string | null>(null);
  const [folder, setFolder] = useState<string | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [spotifyOk, setSpotifyOk] = useState(true);
  const [aiBusy, setAiBusy] = useState(false);

  const lines = text.split(/\r?\n/).map((l) => l.trim()).filter((l) => l && !l.startsWith("#"));

  useEffect(() => {
    call<{ configured: boolean }>("spotify_status").then((r) => setSpotifyOk(r.configured));
  }, []);

  // Live preview of a single link, debounced
  useEffect(() => {
    setPreview(null);
    setPreviewError(null);
    if (lines.length !== 1) return;
    const input = lines[0];
    let cancelled = false;
    const t = setTimeout(() => {
      setLoading(true);
      call<Preview>("preview", { text: input })
        .then((p) => !cancelled && setPreview(p))
        .catch((e) => !cancelled && setPreviewError(e.message))
        .finally(() => !cancelled && setLoading(false));
    }, 700);
    return () => {
      cancelled = true;
      clearTimeout(t);
      setLoading(false);
    };
  }, [lines.join("\n")]);

  // Drop a .txt with one link per line
  useEffect(() => {
    const un = getCurrentWebview().onDragDropEvent(async (e) => {
      if (e.payload.type === "enter" || e.payload.type === "over") setDragging(true);
      else if (e.payload.type === "leave") setDragging(false);
      else if (e.payload.type === "drop") {
        setDragging(false);
        const images = e.payload.paths.filter((p) => /\.(png|jpe?g|webp|gif)$/i.test(p));
        for (const image of images) await askAi({ image });
        const txts = e.payload.paths.filter((p) => p.toLowerCase().endsWith(".txt"));
        if (images.length) return;
        if (!txts.length) return toast("Soltá un .txt con un link por línea o una captura de un tracklist", "error");
        const all = (await Promise.all(txts.map((path) => call<string[]>("read_lines", { path })))).flat();
        setText((t) => [t.trim(), ...all].filter(Boolean).join("\n"));
        toast(`${all.length} líneas cargadas`, "ok");
      }
    });
    return () => void un.then((f) => f());
  }, []);

  // The AI only rewrites the box: the user checks the list before downloading
  const askAi = async (params: { text?: string; image?: string }) => {
    setAiBusy(true);
    try {
      const out = await call<string[]>("ai_list", params);
      if (!out.length) return toast("La IA no encontró temas", "error");
      setText((t) => (params.image ? [t.trim(), ...out].filter(Boolean) : out).join("\n"));
      toast(`La IA armó ${out.length} líneas: revisalas y tocá Descargar`, "ok");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setAiBusy(false);
    }
  };

  const pickFolder = async () => {
    const dir = await open({ directory: true, defaultPath: folder ?? config?.output_dir });
    if (typeof dir === "string") setFolder(dir);
  };

  const start = async () => {
    set((s) => ({ resolving: s.resolving + lines.length })); // before the call: the reply events can come first
    try {
      await call("enqueue", { inputs: lines, format: format ?? config?.format, folder });
    } catch (e) {
      set((s) => ({ resolving: Math.max(0, s.resolving - lines.length) }));
      return toast((e as Error).message, "error");
    }
    toast(lines.length === 1 ? "Agregado a la cola" : `${lines.length} links agregados a la cola`, "ok");
    setText("");
    goQueue();
  };

  const needsSpotify = !spotifyOk && lines.some((l) => /spotify.*playlist/.test(l));
  const info = engine.state === "ok" ? engine.info : null;

  return (
    <Page title="Descargar" subtitle="Pegá links de Spotify, YouTube, YouTube Music o SoundCloud, o escribí «Artista - Título». Para listas desordenadas o pedidos, usá «Ordenar con IA».">
      <div className="mx-auto flex max-w-3xl flex-col gap-5">
        {info && !info.ffmpeg && (
          <Banner>No se encontró ffmpeg. Instalalo con <code>winget install Gyan.FFmpeg</code> y reiniciá BEATDECK.</Banner>
        )}
        {needsSpotify && <Banner>Sin credenciales de Spotify se leen hasta 100 temas por playlist. Para playlists más largas cargalas en Configuración (es gratis).</Banner>}

        <div
          className={cx(
            "relative rounded-2xl border-2 border-dashed transition-colors",
            dragging ? "border-accent bg-accent/5" : "border-transparent",
          )}
        >
          <textarea
            autoFocus
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={"https://open.spotify.com/playlist/…\nhttps://www.youtube.com/watch?v=…\nFisher - Losing It"}
            className="h-40 w-full resize-none rounded-xl border border-zinc-300 bg-white p-4 font-mono text-sm outline-none transition-colors placeholder:text-zinc-400 focus:border-accent focus:ring-4 focus:ring-accent/15 dark:border-zinc-700/80 dark:bg-zinc-900 dark:placeholder:text-zinc-600"
          />
          <div className="pointer-events-none absolute right-4 bottom-3 flex items-center gap-1.5 text-xs text-zinc-500">
            <FileText className="size-3.5" /> Arrastrá un .txt o una captura de un tracklist
          </div>
        </div>

        {lines.length === 1 && (loading || preview || previewError) && (
          <Card className="flex items-center gap-4 p-4">
            {loading ? (
              <div className="flex items-center gap-3 text-sm text-zinc-500">
                <Loader2 className="size-4 animate-spin" /> Leyendo el link…
              </div>
            ) : previewError ? (
              <div className="flex items-center gap-2 text-sm text-red-500">
                <AlertTriangle className="size-4 shrink-0" /> {previewError}
              </div>
            ) : (
              preview && (
                <>
                  {preview.thumbnail ? (
                    <img src={preview.thumbnail} alt="" className="size-20 rounded-lg object-cover shadow-md" />
                  ) : (
                    <div className="grid size-20 place-items-center rounded-lg bg-zinc-200 dark:bg-zinc-800">
                      <Music2 className="size-8 text-zinc-500" />
                    </div>
                  )}
                  <div className="min-w-0 flex-1">
                    <div className="mb-1 flex items-center gap-2">
                      <span className={cx("rounded-md px-2 py-0.5 text-xs font-medium", PLATFORM[preview.platform]?.color)}>
                        {PLATFORM[preview.platform]?.label}
                      </span>
                      <span className="text-xs text-zinc-500">{KIND[preview.kind] ?? preview.kind}</span>
                    </div>
                    <div className="truncate text-lg font-semibold">{preview.title}</div>
                    <div className="truncate text-sm text-zinc-500">
                      {[preview.uploader, preview.kind !== "track" && `${preview.count} temas`, preview.duration ? mmss(preview.duration) : null]
                        .filter(Boolean)
                        .join(" · ")}
                    </div>
                  </div>
                </>
              )
            )}
          </Card>
        )}
        {lines.length > 1 && <p className="text-sm text-zinc-500">{lines.length} links o búsquedas para descargar.</p>}

        <div className="grid grid-cols-[1fr_1.4fr] gap-4">
          <Field label="Formato">
            <Select value={format ?? config?.format ?? "mp3"} onChange={(e) => setFormat(e.target.value)}>
              {FORMATS.map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Carpeta">
            <button
              onClick={pickFolder}
              className="flex h-9 items-center gap-2 truncate rounded-lg border border-zinc-300 bg-white px-3 text-left text-sm hover:border-accent dark:border-zinc-700/80 dark:bg-zinc-900"
            >
              <FolderOpen className="size-4 shrink-0 text-zinc-500" />
              <span className="truncate">{folder ?? config?.output_dir}</span>
            </button>
          </Field>
        </div>
        {(format ?? config?.format) !== "original" && (
          <p className="-mt-2 text-xs text-zinc-500">
            Convertir a 320/WAV/AIFF/FLAC no mejora la calidad del original de la plataforma; «Original» la conserva tal cual.
          </p>
        )}

        <div className="flex justify-end gap-3">
          <Button disabled={!text.trim() || aiBusy || engine.state !== "ok"} onClick={() => askAi({ text })} className="h-11 px-5"
            title="Convierte texto desordenado, un pedido («20 temas de tech house estilo Fisher») o un tracklist en una lista para bajar">
            {aiBusy ? <Loader2 className="size-4 animate-spin" /> : <Sparkles className="size-4" />} Ordenar con IA
          </Button>
          <Button variant="primary" disabled={!lines.length || engine.state !== "ok"} onClick={start} className="h-11 px-6">
            <DownloadIcon className="size-4" /> Descargar{lines.length > 1 ? ` (${lines.length})` : preview?.count && preview.count > 1 ? ` ${preview.count} temas` : ""}
          </Button>
        </div>
      </div>
    </Page>
  );
}

function Banner({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex items-start gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-sm text-amber-700 dark:text-amber-300">
      <AlertTriangle className="mt-0.5 size-4 shrink-0" />
      <div>{children}</div>
    </div>
  );
}
