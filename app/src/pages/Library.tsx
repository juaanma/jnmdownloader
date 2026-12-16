import { useEffect, useMemo, useRef, useState } from "react";
import { convertFileSrc } from "@tauri-apps/api/core";
import { revealItemInDir } from "@tauri-apps/plugin-opener";
import { useVirtualizer } from "@tanstack/react-virtual";
import { ArrowDown, ArrowUp, Disc3, FolderOpen, Music2, Pause, Pencil, Play, RefreshCw, Search, Trash2, Volume2, X } from "lucide-react";
import { call } from "../engine";
import CamelotWheel, { compatible } from "../components/CamelotWheel";
import { set, toast, useApp, type Track } from "../store";
import { Button, CamelotPill, Dialog, Field, Input, Page, QualityBadge, Select, cx, mmss } from "../ui";

const QUALITY_RANK: Record<string, number> = { Sospechoso: 0, Baja: 1, Media: 2, Alta: 3, Lossless: 4 };
type SortKey = "artist" | "title" | "bpm" | "camelot" | "energy" | "lufs" | "quality" | "duration";
const COLS: { key: SortKey | null; label: string; w: string; right?: boolean }[] = [
  { key: null, label: "", w: "48px" },
  { key: "artist", label: "Artista", w: "minmax(100px,1fr)" },
  { key: "title", label: "Título", w: "minmax(120px,1.4fr)" },
  { key: "bpm", label: "BPM", w: "64px", right: true },
  { key: "camelot", label: "Key", w: "92px" },
  { key: "energy", label: "Energía", w: "76px" },
  { key: "lufs", label: "LUFS", w: "64px", right: true },
  { key: "duration", label: "Dur.", w: "56px", right: true },
  { key: "quality", label: "Calidad", w: "96px" },
];
const GRID = COLS.map((c) => c.w).join(" ");

const sortValue = (t: Track, k: SortKey): string | number => {
  if (k === "camelot") return t.camelot ? parseInt(t.camelot) * 2 + (t.camelot.endsWith("B") ? 1 : 0) : 99;
  if (k === "quality") return QUALITY_RANK[t.quality] ?? -1;
  if (k === "artist" || k === "title") return (t[k] || "").toLowerCase();
  return (t[k] as number) ?? -999;
};

export default function LibraryPage({ goAnalyze }: { goAnalyze: () => void }) {
  const tracksMap = useApp((s) => s.tracks);
  const [q, setQ] = useState("");
  const [bpmMin, setBpmMin] = useState("");
  const [bpmMax, setBpmMax] = useState("");
  const [minQ, setMinQ] = useState("");
  const [key, setKey] = useState<string | null>(null);
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean }>({ key: "artist", desc: false });
  const [menu, setMenu] = useState<{ x: number; y: number; t: Track } | null>(null);
  const [editing, setEditing] = useState<Track | null>(null);
  const [playing, setPlaying] = useState<Track | null>(null);

  const all = useMemo(() => Object.values(tracksMap), [tracksMap]);
  const counts = useMemo(() => {
    const c: Record<string, number> = {};
    for (const t of all) if (t.camelot) c[t.camelot] = (c[t.camelot] ?? 0) + 1;
    return c;
  }, [all]);

  const rows = useMemo(() => {
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    const keys = key ? compatible(key) : null;
    const lo = parseFloat(bpmMin);
    const hi = parseFloat(bpmMax);
    const out = all.filter(
      (t) =>
        (!words.length || words.every((w) => `${t.artist} ${t.title} ${t.album} ${t.genre} ${t.label}`.toLowerCase().includes(w))) &&
        (!keys || keys.includes(t.camelot)) &&
        (isNaN(lo) || t.bpm >= lo) &&
        (isNaN(hi) || t.bpm <= hi) &&
        (!minQ || (QUALITY_RANK[t.quality] ?? -1) >= QUALITY_RANK[minQ]),
    );
    const dir = sort.desc ? -1 : 1;
    return out.sort((a, b) => {
      const x = sortValue(a, sort.key);
      const y = sortValue(b, sort.key);
      return x < y ? -dir : x > y ? dir : 0;
    });
  }, [all, q, key, bpmMin, bpmMax, minQ, sort]);

  const parent = useRef<HTMLDivElement>(null);
  const virt = useVirtualizer({ count: rows.length, getScrollElement: () => parent.current, estimateSize: () => 48, overscan: 12 });

  useEffect(() => {
    const close = () => setMenu(null);
    window.addEventListener("click", close);
    return () => window.removeEventListener("click", close);
  }, []);

  const act = async (what: string, t: Track) => {
    setMenu(null);
    try {
      if (what === "reveal") await revealItemInDir(t.path);
      if (what === "reanalyze") {
        await call("analyze", { paths: [t.path], force: true });
        toast("Reanalizando…");
      }
      if (what === "normalize") {
        toast("Creando copia normalizada…");
        const r = await call<{ path: string }>("normalize", { path: t.path });
        toast(`Copia creada: ${r.path.split(/[\\/]/).pop()}`, "ok");
      }
      if (what === "forget") {
        await call("forget", { paths: [t.path] });
        set((s) => {
          const tracks = { ...s.tracks };
          delete tracks[t.path];
          return { tracks };
        });
      }
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  const header = (c: (typeof COLS)[number]) => (
    <button
      key={c.label}
      disabled={!c.key}
      onClick={() => c.key && setSort((s) => ({ key: c.key!, desc: s.key === c.key ? !s.desc : false }))}
      className={cx("flex items-center gap-1 truncate px-2 text-left text-xs font-medium tracking-wide text-zinc-500 uppercase", c.right && "justify-end", c.key && "hover:text-zinc-900 dark:hover:text-zinc-200")}
    >
      {c.label}
      {sort.key === c.key && (sort.desc ? <ArrowDown className="size-3" /> : <ArrowUp className="size-3" />)}
    </button>
  );

  return (
    <Page
      title="Biblioteca"
      subtitle={`${rows.length} de ${all.length} temas`}
      actions={
        <Button size="sm" onClick={goAnalyze}>
          <FolderOpen className="size-3.5" /> Agregar carpeta
        </Button>
      }
    >
      <div className="flex h-full gap-6">
        <div className="flex min-w-0 flex-1 flex-col">
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <div className="relative min-w-52 flex-1">
              <Search className="absolute top-2.5 left-3 size-4 text-zinc-500" />
              <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Buscar artista, título, sello, género…" className="w-full pl-9" />
            </div>
            <Input value={bpmMin} onChange={(e) => setBpmMin(e.target.value)} placeholder="BPM mín" className="w-24" inputMode="decimal" />
            <Input value={bpmMax} onChange={(e) => setBpmMax(e.target.value)} placeholder="BPM máx" className="w-24" inputMode="decimal" />
            <Select value={minQ} onChange={(e) => setMinQ(e.target.value)} aria-label="Calidad mínima">
              <option value="">Cualquier calidad</option>
              <option value="Baja">Baja o mejor</option>
              <option value="Media">Media o mejor</option>
              <option value="Alta">Alta o mejor</option>
              <option value="Lossless">Solo lossless</option>
            </Select>
          </div>

          {all.length === 0 ? (
            <div className="grid flex-1 place-items-center rounded-xl border border-dashed border-zinc-300 text-center dark:border-zinc-800">
              <div>
                <Disc3 className="mx-auto mb-3 size-10 text-zinc-400" />
                <p className="font-medium">Tu biblioteca está vacía</p>
                <p className="mt-1 text-sm text-zinc-500">Descargá temas o analizá una carpeta con tu música.</p>
                <Button className="mt-4" variant="primary" onClick={goAnalyze}>
                  Analizar una carpeta
                </Button>
              </div>
            </div>
          ) : (
            <div className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-xl border border-zinc-200 dark:border-zinc-800/80">
              <div className="grid h-9 shrink-0 items-center border-b border-zinc-200 bg-zinc-50 dark:border-zinc-800 dark:bg-zinc-900" style={{ gridTemplateColumns: GRID }}>
                {COLS.map(header)}
              </div>
              <div ref={parent} className="min-h-0 flex-1 overflow-auto">
                <div style={{ height: virt.getTotalSize(), position: "relative" }}>
                  {virt.getVirtualItems().map((v) => {
                    const t = rows[v.index];
                    return (
                      <div
                        key={t.path}
                        onDoubleClick={() => setPlaying(t)}
                        onContextMenu={(e) => {
                          e.preventDefault();
                          setMenu({ x: e.clientX, y: e.clientY, t });
                        }}
                        className={cx(
                          "absolute inset-x-0 grid cursor-default items-center text-sm hover:bg-accent/5",
                          playing?.path === t.path && "bg-accent/10",
                          v.index % 2 === 1 && "bg-zinc-50/50 dark:bg-zinc-900/30",
                        )}
                        style={{ top: v.start, height: v.size, gridTemplateColumns: GRID }}
                      >
                        <div className="px-2">
                          {t.cover ? (
                            <img src={convertFileSrc(t.cover)} alt="" loading="lazy" className="size-8 rounded object-cover" />
                          ) : (
                            <div className="grid size-8 place-items-center rounded bg-zinc-200 dark:bg-zinc-800">
                              <Music2 className="size-3.5 text-zinc-500" />
                            </div>
                          )}
                        </div>
                        <div className="truncate px-2 text-zinc-500 dark:text-zinc-400">{t.artist}</div>
                        <div className="truncate px-2 font-medium">{t.title}</div>
                        <div className="px-2 text-right tabular-nums">{t.bpm?.toFixed(1)}</div>
                        <div className="flex items-center gap-2 truncate px-2">
                          <CamelotPill code={t.camelot} />
                          <span className="truncate text-xs text-zinc-500">{t.key_short}</span>
                        </div>
                        <div className="flex items-center gap-1.5 px-2">
                          <div className="h-1.5 w-10 overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800">
                            <div className="h-full rounded-full bg-gradient-to-r from-accent-2 to-accent" style={{ width: `${(t.energy ?? 0) * 10}%` }} />
                          </div>
                          <span className="text-xs tabular-nums text-zinc-500">{t.energy}</span>
                        </div>
                        <div className="px-2 text-right tabular-nums text-zinc-500">{t.lufs ?? "—"}</div>
                        <div className="px-2 text-right tabular-nums text-zinc-500">{mmss(t.duration)}</div>
                        <div className="px-2">
                          <QualityBadge quality={t.quality} note={t.quality_note} />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
          )}
          {playing && <Player track={playing} onClose={() => setPlaying(null)} />}
        </div>

        <aside className="hidden w-[210px] shrink-0 flex-col items-center gap-3 lg:flex">
          <CamelotWheel selected={key} onSelect={setKey} counts={counts} size={210} />
          <p className="text-center text-xs text-zinc-500">
            {key ? `Mostrando ${key} y sus compatibles: ${compatible(key).join(", ")}` : "Tocá una tonalidad para ver los temas que mezclan armónicamente."}
          </p>
          {key && (
            <Button size="sm" variant="ghost" onClick={() => setKey(null)}>
              <X className="size-3.5" /> Quitar filtro
            </Button>
          )}
        </aside>
      </div>

      {menu && (
        <div
          className="fixed z-50 min-w-52 rounded-xl border border-zinc-200 bg-white p-1 text-sm shadow-xl dark:border-zinc-700 dark:bg-zinc-900"
          style={{ left: Math.min(menu.x, window.innerWidth - 220), top: Math.min(menu.y, window.innerHeight - 220) }}
          onClick={(e) => e.stopPropagation()}
        >
          {(
            [
              [Play, "Preescuchar", () => (setPlaying(menu.t), setMenu(null))],
              [FolderOpen, "Abrir carpeta", () => act("reveal", menu.t)],
              [Pencil, "Editar tags", () => (setEditing(menu.t), setMenu(null))],
              [RefreshCw, "Reanalizar", () => act("reanalyze", menu.t)],
              [Volume2, "Crear copia normalizada", () => act("normalize", menu.t)],
              [Trash2, "Quitar de la biblioteca", () => act("forget", menu.t)],
            ] as const
          ).map(([Icon, label, fn]) => (
            <button key={label} onClick={fn} className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left hover:bg-zinc-100 dark:hover:bg-zinc-800">
              <Icon className="size-4 text-zinc-500" /> {label}
            </button>
          ))}
        </div>
      )}
      {editing && <EditTags track={editing} onClose={() => setEditing(null)} />}
    </Page>
  );
}

function Player({ track, onClose }: { track: Track; onClose: () => void }) {
  const ref = useRef<HTMLAudioElement>(null);
  const [paused, setPaused] = useState(false);
  useEffect(() => {
    ref.current?.play().catch(() => toast("Este formato no se puede preescuchar (AIFF no lo soporta el reproductor integrado)", "error"));
  }, [track.path]);
  return (
    <div className="mt-3 flex items-center gap-3 rounded-xl border border-zinc-200 bg-white p-2.5 dark:border-zinc-800 dark:bg-zinc-900">
      <Button size="icon" variant="primary" onClick={() => (paused ? ref.current?.play() : ref.current?.pause())} aria-label={paused ? "Reproducir" : "Pausar"}>
        {paused ? <Play className="size-4" /> : <Pause className="size-4" />}
      </Button>
      <div className="w-48 min-w-0">
        <div className="truncate text-sm font-medium">{track.title}</div>
        <div className="truncate text-xs text-zinc-500">{track.artist} · {track.bpm?.toFixed(1)} BPM · {track.camelot}</div>
      </div>
      <audio ref={ref} src={convertFileSrc(track.path)} controls onPlay={() => setPaused(false)} onPause={() => setPaused(true)} className="h-8 flex-1" />
      <Button size="icon" variant="ghost" onClick={onClose} aria-label="Cerrar reproductor">
        <X className="size-4" />
      </Button>
    </div>
  );
}

function EditTags({ track, onClose }: { track: Track; onClose: () => void }) {
  const [f, setF] = useState({
    title: track.title, artist: track.artist, album: track.album, genre: track.genre, label: track.label,
    date: track.year, isrc: track.isrc, bpm: String(track.bpm ?? ""), key: track.key_short,
  });
  const [saving, setSaving] = useState(false);
  const save = async () => {
    setSaving(true);
    try {
      await call("edit_tags", { path: track.path, fields: f });
      toast("Tags guardados", "ok");
      onClose();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setSaving(false);
    }
  };
  const input = (k: keyof typeof f, label: string) => (
    <Field label={label}>
      <Input value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} />
    </Field>
  );
  return (
    <Dialog open onClose={onClose} title="Editar tags">
      <div className="grid grid-cols-2 gap-3">
        <div className="col-span-2">{input("title", "Título")}</div>
        <div className="col-span-2">{input("artist", "Artista")}</div>
        {input("album", "Álbum")}
        {input("label", "Sello")}
        {input("genre", "Género")}
        {input("date", "Año")}
        {input("bpm", "BPM")}
        {input("key", "Tonalidad (ej: Am, 8A)")}
        <div className="col-span-2">{input("isrc", "ISRC")}</div>
      </div>
      <div className="mt-5 flex justify-end gap-2">
        <Button variant="ghost" onClick={onClose}>
          Cancelar
        </Button>
        <Button variant="primary" onClick={save} disabled={saving}>
          Guardar
        </Button>
      </div>
    </Dialog>
  );
}
