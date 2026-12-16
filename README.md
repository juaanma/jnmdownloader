# Deckr (nombre provisorio)

App de escritorio para DJs: descarga temas, álbumes y playlists (Spotify, YouTube, YouTube Music, SoundCloud),
los etiqueta con metadatos completos y carátula, analiza BPM, tonalidad (Camelot), energía, loudness y **calidad
real** (detecta falsos 320 kbps), y exporta tu biblioteca a TXT, CSV (Excel) o JSON.

> **Aviso legal:** herramienta para uso personal. Respetá los términos de servicio de cada plataforma y los
> derechos de autor: descargá solo música que tengas derecho a usar. Deckr **no** descarga audio de Spotify ni
> evade ningún DRM: de Spotify solo lee metadatos con su API oficial; el audio se busca en YouTube Music/YouTube.

---

## Para usarla (usuario final)

1. Ejecutá `Deckr_x.y.z_x64-setup.exe`. No pide permisos de administrador ni necesita Python, ffmpeg ni nada más.
2. Abrí **Deckr** desde el escritorio o el menú Inicio.
3. (Opcional, para links de Spotify) cargá tus credenciales en **Configuración → Spotify**. Ver la guía abajo.

### Las secciones

| Sección | Qué hace |
|---|---|
| **Descargar** | Pegá uno o varios links (uno por línea) o «Artista - Título». Muestra carátula, nombre y cantidad de temas antes de confirmar. Podés arrastrar un `.txt` con un link por línea. |
| **Cola** | Cada tema con su progreso, velocidad y estado. Pausar, cancelar, reintentar. Los temas dudosos quedan en **Revisar**: escuchás los candidatos y elegís. |
| **Biblioteca** | Todos tus temas analizados (aguanta 10.000+). Ordenar, buscar, filtrar por BPM/calidad y por la **rueda Camelot**. Doble clic = preescuchar. Clic derecho = abrir carpeta, editar tags, reanalizar, copia normalizada. |
| **Analizar** | Analiza música que ya tenías (carpetas enteras). Opcional: escribir BPM y tonalidad en los tags. |
| **Exportar** | TXT legible, CSV para Excel en español o JSON, con resumen, orden y filtros. Vista previa antes de guardar. |
| **Configuración** | Carpeta, formato, descargas simultáneas, nombres de archivo, organización, Spotify, tema claro/oscuro, actualizar el motor de descarga. |

### Sobre la calidad de audio

- **Original sin recodificar** guarda el audio tal como lo entrega la plataforma (opus/m4a): es lo que mejor conserva la calidad.
- Convertir a **MP3 320 / WAV / AIFF / FLAC no agrega calidad** por encima del original. Sirve solo por compatibilidad
  con tu equipo o software (por ejemplo, CDJs viejos que no leen opus).
- Por eso un AIFF bajado de YouTube aparece como **Sospechoso** en la columna Calidad: es honesto, no es lossless real.
- Niveles: **Lossless** (espectro completo) · **Alta** (corte ≥ 19,5 kHz) · **Media** (16–19,5 kHz) · **Baja** (< 16 kHz) ·
  **Sospechoso** (el archivo dice ser mejor de lo que es: un «320» que corta en 16 kHz o un FLAC hecho desde un MP3).

### Guía: credenciales de Spotify (gratis, 2 minutos)

1. Entrá a <https://developer.spotify.com/dashboard> con tu cuenta de Spotify y aceptá los términos.
2. **Create app** → nombre: `Deckr`, descripción: `uso personal`, Redirect URI: `http://127.0.0.1:8888/callback`
   (no se usa, pero el formulario lo pide). Marcá **Web API** y guardá.
3. Entrá a la app → **Settings** → copiá el **Client ID** y, con **View client secret**, el **Client Secret**.
4. En Deckr: **Configuración → Spotify** → pegá ambos → **Guardar y probar**.

Las claves quedan solo en tu PC (`%APPDATA%\Deckr\.env`).

**Limitaciones de la API de Spotify (no dependen de Deckr):**
- Las playlists **editoriales o generadas por Spotify** (Today's Top Hits, Discover Weekly, Daily Mix…) están bloqueadas
  para apps nuevas. Solución: copiá los temas a una playlist tuya y usá ese link.
- Spotify ya no da BPM/tonalidad a apps nuevas: Deckr los calcula localmente analizando el audio.

---

## Solución de problemas

| Problema | Solución |
|---|---|
| YouTube no descarga / error 403 | **Configuración → Actualizar motor de descarga**. YouTube cambia seguido y yt-dlp se actualiza para seguirle el ritmo. |
| «La plataforma limitó las descargas (429)» | Bajá las descargas simultáneas a 1–2 y esperá unos minutos; Deckr reintenta solo. |
| Un tema quedó en «Revisar» | Ningún candidato superó el umbral. Tocá **Revisar**, escuchá y elegí, o pegá el link correcto. También queda anotado en `no_encontrados.txt` de la carpeta de destino. |
| Bajó una versión equivocada | Subí la **confianza mínima** en Configuración, o usá Revisar. |
| «Video privado» / «Bloqueado en tu país» / «Restringido por edad» | No se puede descargar ese video; el resto de la playlist sigue normalmente. |
| No reproduce un AIFF en la preescucha | El reproductor integrado no soporta AIFF; el archivo está bien (abrilo en tu software de DJ). |
| El BPM sale a la mitad o al doble | Ajustá el rango de BPM en Configuración → Análisis (por ejemplo 90–180 para drum & bass) y reanalizá. |
| Necesito ver qué pasó | Logs en `%APPDATA%\Deckr\logs\djdl.log` (en macOS: `~/Library/Application Support/Deckr/logs`). |

---

## Desarrollo

### Requisitos (Windows)

```powershell
winget install Python.Python.3.12
winget install OpenJS.NodeJS.LTS
winget install Microsoft.VisualStudio.2022.BuildTools --override "--quiet --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
winget install Rustlang.Rustup
winget install Gyan.FFmpeg
```
Cerrá y volvé a abrir la terminal después de instalar.

### Primera vez

```powershell
cd engine
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
cd ..\app
npm install
```

### Correr la app en modo desarrollo

```powershell
cd app
npm run tauri dev
```

### Tests

```powershell
cd engine
.\.venv\Scripts\python -m pytest
```

### Línea de comandos (mismo motor, para pruebas y automatización)

```powershell
cd engine
.\.venv\Scripts\python -m djdl download "https://open.spotify.com/playlist/..." --format aiff --out "D:\Musica"
.\.venv\Scripts\python -m djdl download --file links.txt --interactive   # elegir a mano los dudosos
.\.venv\Scripts\python -m djdl analyze "D:\Musica" --write-tags
.\.venv\Scripts\python -m djdl export "D:\Musica" --out lista.txt --sort camelot --compatible 8A --min-quality Alta
.\.venv\Scripts\python -m djdl export --out biblioteca.csv                 # toda la biblioteca, CSV para Excel
.\.venv\Scripts\python -m djdl update                                      # actualizar yt-dlp
.\.venv\Scripts\python -m djdl spotify --client-id XXX --client-secret YYY
```

### Armar el instalador de Windows

```powershell
.\build.ps1
```
Genera `app\src-tauri\target\release\bundle\nsis\Deckr_<versión>_x64-setup.exe` con el motor, ffmpeg (build LGPL)
y deno incluidos. Probalo en una PC limpia (o una máquina virtual de Windows) antes de compartirlo.

### macOS

Mismos pasos con `brew install python@3.12 node rust ffmpeg deno` y `.venv/bin/python` en lugar de
`.venv\Scripts\python`. El `.dmg` se arma en una Mac con `npm run tauri build -- --bundles dmg`, después de
empaquetar el motor con PyInstaller como en `build.ps1` y copiar `ffmpeg`, `ffprobe` y `deno` en `engine/dist/djdl-engine/`.
(Un `.dmg` no se puede generar desde Windows.)

### Actualizaciones automáticas (preparado)

La app trae el actualizador de Tauri. Para activarlo:
1. La clave de firma se generó en `%USERPROFILE%\.tauri\deckr.key` (**no la pierdas ni la compartas**; la pública ya está en `tauri.conf.json`).
2. Cambiá el endpoint en `app/src-tauri/tauri.conf.json` (`plugins.updater.endpoints`) por la URL de tu `latest.json`,
   por ejemplo un release de GitHub.
3. `build.ps1` firma el instalador; subí el `.exe`, su `.sig` y un `latest.json` a esa URL.
4. Los usuarios tocan **Configuración → Buscar actualizaciones de Deckr**.

### Estructura

```
engine/                     Motor Python (djdl)
  djdl/core/                resolvers (links), spotify, matcher, downloader (cola), tagger, naming
  djdl/analysis/            bpm, key + keys (Camelot), loudness (EBU R128), quality (espectro), library (caché + procesos)
  djdl/export/              TXT / CSV / JSON
  djdl/storage/             SQLite: historial de descargas y caché de análisis
  djdl/rpc.py               API para la app: JSON por stdin/stdout, un hilo por pedido, eventos de progreso
  djdl/cli.py               línea de comandos
  djdl/config.yaml          configuración por defecto, comentada
  tests/                    pytest
app/                        Interfaz: Tauri 2 + React + TypeScript + Tailwind
  src/pages/                Descargar, Cola, Biblioteca, Analizar, Exportar, Configuración
  src-tauri/src/lib.rs      lanza el motor y le pasa los mensajes
build.ps1                   instalador de Windows
```

### Licencias de terceros

ffmpeg se distribuye en su build LGPL (BtbN/FFmpeg-Builds) como archivos separados; yt-dlp (Unlicense), librosa (ISC),
mutagen (GPL-2.0+), deno (MIT). Si distribuís Deckr a terceros, incluí estos avisos de licencia.
