import { useEffect, useState } from "react";
import { open } from "@tauri-apps/plugin-dialog";
import { openUrl } from "@tauri-apps/plugin-opener";
import { CheckCircle2, ExternalLink, FolderOpen, Loader2, RefreshCw, XCircle } from "lucide-react";
import { call } from "../engine";
import { saveConfig, toast, useApp, type Config } from "../store";
import { Button, Card, Field, Input, Page, Select, Switch } from "../ui";
import { FORMATS } from "./Download";

export default function SettingsPage() {
  const config = useApp((s) => s.config);
  const engine = useApp((s) => s.engine);
  if (!config) return null;
  const info = engine.state === "ok" ? engine.info : null;
  const save = (c: Partial<Config>) => saveConfig(c);

  return (
    <Page title="Configuración">
      <div className="mx-auto flex max-w-3xl flex-col gap-5">
        <Section title="Descargas">
          <Field label="Carpeta de destino">
            <div className="flex gap-2">
              <Input readOnly value={config.output_dir} className="flex-1" />
              <Button onClick={async () => { const d = await open({ directory: true, defaultPath: config.output_dir }); if (typeof d === "string") save({ output_dir: d }); }}>
                <FolderOpen className="size-4" /> Cambiar
              </Button>
            </div>
          </Field>
          <div className="grid grid-cols-2 gap-4">
            <Field label="Formato por defecto">
              <Select value={config.format} onChange={(e) => save({ format: e.target.value })}>
                {FORMATS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </Select>
            </Field>
            <Field label="Descargas simultáneas">
              <Select value={config.workers} onChange={(e) => save({ workers: Number(e.target.value) })}>
                {[1, 2, 3, 4, 5, 6, 8].map((n) => <option key={n} value={n}>{n}</option>)}
              </Select>
            </Field>
          </div>
          <TemplateField value={config.filename_template} onSave={(v) => save({ filename_template: v })} />
          <Field label="Organización de carpetas">
            <Select value={config.organize} onChange={(e) => save({ organize: e.target.value })}>
              <option value="playlist">Una carpeta por playlist / álbum</option>
              <option value="artist">Por artista</option>
              <option value="genre">Por género</option>
              <option value="flat">Todo en la misma carpeta</option>
            </Select>
          </Field>
          <Field label="Cookies de YouTube" hint="Si YouTube pide «confirmar que no sos un bot», elegí el navegador donde tenés YouTube abierto con tu cuenta. Firefox es el más confiable; con Chrome/Edge cerralos antes de descargar.">
            <Select value={config.cookies_browser} onChange={(e) => save({ cookies_browser: e.target.value })}>
              <option value="">No usar cookies</option>
              {["firefox", "chrome", "edge", "brave", "opera", "vivaldi"].map((b) => <option key={b} value={b}>{b[0].toUpperCase() + b.slice(1)}</option>)}
            </Select>
          </Field>
          <Switch checked={config.write_m3u8} onChange={(v) => save({ write_m3u8: v })} label="Crear un .m3u8 por playlist, en el orden original" />
        </Section>

        <Section title="Coincidencias Spotify → YouTube">
          <Field label={`Confianza mínima: ${config.match_threshold}`} hint="Debajo de este puntaje no se descarga: el tema queda en «Revisar» y en no_encontrados.txt.">
            <input type="range" min={50} max={95} step={1} value={config.match_threshold} onChange={(e) => save({ match_threshold: Number(e.target.value) })} className="accent-accent" />
          </Field>
        </Section>

        <SpotifySection />
        <AiSection />

        <Section title="Análisis">
          <div className="grid grid-cols-2 gap-4">
            <Field label="BPM mínimo" hint="Rango para corregir mitad/doble (64 → 128).">
              <Input type="number" defaultValue={config.bpm_min} onBlur={(e) => save({ bpm_min: Number(e.target.value) })} />
            </Field>
            <Field label="BPM máximo">
              <Input type="number" defaultValue={config.bpm_max} onBlur={(e) => save({ bpm_max: Number(e.target.value) })} />
            </Field>
          </div>
          <Switch checked={config.write_analysis_tags} onChange={(v) => save({ write_analysis_tags: v })} label="Escribir BPM y tonalidad en los tags al analizar música que ya tenía" />
          <Switch checked={config.normalize} onChange={(v) => save({ normalize: v })} label="Crear además una copia con volumen normalizado al descargar (el original no se toca)" />
          {config.normalize && (
            <Field label="Objetivo de normalización (LUFS)">
              <Input type="number" defaultValue={config.normalize_target_lufs} onBlur={(e) => save({ normalize_target_lufs: Number(e.target.value) })} className="w-32" />
            </Field>
          )}
        </Section>

        <Section title="Apariencia">
          <div className="grid grid-cols-2 gap-4">
            <Field label="Tema">
              <Select value={config.theme} onChange={(e) => save({ theme: e.target.value })}>
                <option value="dark">Oscuro</option>
                <option value="light">Claro</option>
              </Select>
            </Field>
            <Field label="Idioma" hint="Por ahora la app está solo en español.">
              <Select value={config.language} disabled>
                <option value="es">Español</option>
              </Select>
            </Field>
          </div>
        </Section>

        <Section title="Motor">
          <div className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm">
            <Status ok={!!info?.ffmpeg} label="ffmpeg" text={info?.ffmpeg ? "encontrado" : "no encontrado"} />
            <Status ok={!!info?.js_runtime} label="Intérprete JS para YouTube" text={info?.js_runtime ?? "no encontrado"} />
            <span className="text-zinc-500">Motor de descarga (yt-dlp): {info?.ytdlp}</span>
            <span className="text-zinc-500">Motor BEATDECK {info?.version} · Python {info?.python}</span>
          </div>
          <UpdateButton />
        </Section>
      </div>
    </Page>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <Card className="flex flex-col gap-4">
      <h2 className="font-semibold">{title}</h2>
      {children}
    </Card>
  );
}

function Status({ ok, label, text }: { ok: boolean; label: string; text: string }) {
  return (
    <span className="flex items-center gap-2">
      {ok ? <CheckCircle2 className="size-4 text-emerald-500" /> : <XCircle className="size-4 text-red-500" />}
      {label}: <span className="text-zinc-500">{text}</span>
    </span>
  );
}

function TemplateField({ value, onSave }: { value: string; onSave: (v: string) => void }) {
  const [v, setV] = useState(value);
  const example = v
    .replace("{artist}", "Fisher").replace("{title}", "Losing It").replace("{version}", "Extended Mix")
    .replace("{album}", "Losing It").replace("{year}", "2018").replace("{track}", "1");
  return (
    <Field label="Nombre de archivo" hint={<>Campos: {"{artist} {title} {version} {album} {year} {track}"} · Ejemplo: <b>{example}.mp3</b></>}>
      <Input value={v} onChange={(e) => setV(e.target.value)} onBlur={() => v !== value && onSave(v)} />
    </Field>
  );
}

function SpotifySection() {
  const [id, setId] = useState("");
  const [secret, setSecret] = useState("");
  const [state, setState] = useState<{ ok: boolean; message: string } | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    call<{ configured: boolean }>("spotify_status").then((r) => r.configured && setState({ ok: true, message: "Credenciales cargadas" }));
  }, []);
  const run = async (method: string, params = {}) => {
    setBusy(true);
    try {
      setState(await call<{ ok: boolean; message: string }>(method, params));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Section title="Spotify (opcional)">
      <p className="-mt-2 text-sm text-zinc-500">
        Los links de Spotify funcionan sin configurar nada. Con una app gratuita de Spotify for Developers se suman ISRC,
        sello y género a los tags, y se leen playlists de más de 100 temas.{" "}
        <button className="inline-flex items-center gap-1 text-accent hover:underline" onClick={() => openUrl("https://developer.spotify.com/dashboard")}>
          Abrir el Dashboard <ExternalLink className="size-3" />
        </button>
      </p>
      <div className="grid grid-cols-2 gap-4">
        <Field label="Client ID"><Input value={id} onChange={(e) => setId(e.target.value)} placeholder="Pegá el Client ID" /></Field>
        <Field label="Client Secret"><Input type="password" value={secret} onChange={(e) => setSecret(e.target.value)} placeholder="Pegá el Client Secret" /></Field>
      </div>
      <div className="flex items-center gap-3">
        <Button variant="primary" disabled={busy || !id || !secret} onClick={() => run("spotify_save", { client_id: id, client_secret: secret }).then(() => (setId(""), setSecret("")))}>
          Guardar y probar
        </Button>
        <Button disabled={busy} onClick={() => run("spotify_test")}>
          {busy && <Loader2 className="size-4 animate-spin" />} Probar conexión
        </Button>
        {state && <Status ok={state.ok} label="Spotify" text={state.message} />}
      </div>
      <p className="text-xs text-zinc-500">Las claves se guardan solo en tu PC, en un archivo .env privado de BEATDECK.</p>
    </Section>
  );
}

function AiSection() {
  const [key, setKey] = useState("");
  const [state, setState] = useState<{ ok: boolean; message: string } | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    call<{ configured: boolean }>("ai_status").then((r) => r.configured && setState({ ok: true, message: "Clave cargada" }));
  }, []);
  const run = async (method: string, params = {}) => {
    setBusy(true);
    try {
      setState(await call<{ ok: boolean; message: string }>(method, params));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Section title="IA (listas, pedidos y capturas)">
      <p className="-mt-2 text-sm text-zinc-500">
        Con «Ordenar con IA» en Descargar, Claude convierte tracklists desordenados, pedidos («20 temas de tech house estilo Fisher») o
        capturas de pantalla en una lista para bajar. Necesitás una clave de API de Anthropic (se paga por uso, centavos por lista).{" "}
        <button className="inline-flex items-center gap-1 text-accent hover:underline" onClick={() => openUrl("https://console.anthropic.com/settings/keys")}>
          Crear clave <ExternalLink className="size-3" />
        </button>
      </p>
      <Field label="Clave de API"><Input type="password" value={key} onChange={(e) => setKey(e.target.value)} placeholder="sk-ant-…" /></Field>
      <div className="flex items-center gap-3">
        <Button variant="primary" disabled={busy || !key} onClick={() => run("ai_save", { key }).then(() => setKey(""))}>
          Guardar y probar
        </Button>
        <Button disabled={busy} onClick={() => run("ai_test")}>
          {busy && <Loader2 className="size-4 animate-spin" />} Probar conexión
        </Button>
        {state && <Status ok={state.ok} label="IA" text={state.message} />}
      </div>
      <p className="text-xs text-zinc-500">La clave se guarda solo en tu PC, en el mismo archivo .env privado que las de Spotify.</p>
    </Section>
  );
}

function AppUpdateButton() {
  const [busy, setBusy] = useState(false);
  const run = async () => {
    setBusy(true);
    try {
      const { check } = await import("@tauri-apps/plugin-updater");
      const update = await check();
      if (!update) return toast("BEATDECK está actualizado", "ok");
      toast(`Descargando BEATDECK ${update.version}…`);
      await update.downloadAndInstall();
      const { relaunch } = await import("@tauri-apps/plugin-process");
      await relaunch();
    } catch (e) {
      toast(`No se pudo buscar actualizaciones: ${(e as Error).message ?? e}`, "error");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Button disabled={busy} onClick={run}>
      {busy ? <Loader2 className="size-4 animate-spin" /> : <RefreshCw className="size-4" />} Buscar actualizaciones de BEATDECK
    </Button>
  );
}

function UpdateButton() {
  const [busy, setBusy] = useState(false);
  return (
    <div className="flex flex-wrap items-start gap-3">
      <AppUpdateButton />
      <div>
      <Button
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          try {
            const r = await call<{ ok: boolean; message: string }>("update_ytdlp");
            toast(r.message, r.ok ? "ok" : "error");
          } catch (e) {
            toast((e as Error).message, "error");
          } finally {
            setBusy(false);
          }
        }}
      >
        {busy ? <Loader2 className="size-4 animate-spin" /> : <RefreshCw className="size-4" />} Actualizar motor de descarga
      </Button>
      <p className="mt-1.5 text-xs text-zinc-500">Si YouTube deja de descargar, casi siempre se arregla con esto.</p>
      </div>
    </div>
  );
}
