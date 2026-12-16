"""Command line: same engine as the app, for tests and automation.

    python -m djdl download "https://open.spotify.com/playlist/..." --format aiff
    python -m djdl analyze "C:\\Musica" --write-tags
    python -m djdl export "C:\\Musica" --out lista.txt --sort bpm --compatible 8A
    python -m djdl update
"""

import threading
from pathlib import Path
from typing import Any, Optional

import typer
from rich.console import Console
from rich.progress import BarColumn, Progress, TextColumn
from rich.table import Table

from . import config, export, rpc

app = typer.Typer(add_completion=False, help="Deckr: descarga, análisis y exportación para DJs.")
console = Console()
STATUS_ES = {"queued": "en cola", "searching": "buscando", "downloading": "descargando", "converting": "convirtiendo",
             "tagging": "etiquetando", "analyzing": "analizando", "done": "listo", "skipped": "ya estaba",
             "review": "revisar", "paused": "pausado", "cancelled": "cancelado", "error": "error",
             "retrying": "reintentando"}


@app.command()
def download(
    links: list[str] = typer.Argument(None, help="Links o búsquedas 'Artista - Título'"),
    file: Optional[Path] = typer.Option(None, "--file", "-f", help=".txt con un link o búsqueda por línea"),
    format: Optional[str] = typer.Option(None, help="mp3, aiff, wav, flac, m4a u original"),
    out: Optional[Path] = typer.Option(None, help="Carpeta de destino"),
    interactive: bool = typer.Option(False, "--interactive", "-i", help="Elegir a mano los temas dudosos"),
) -> None:
    """Descargar temas, álbumes o playlists."""
    inputs = list(links or []) + (rpc.read_lines(str(file)) if file else [])
    if not inputs:
        raise typer.BadParameter("Pasá al menos un link, una búsqueda o --file")
    rpc.setup_logging()
    pending = {"batches": len(inputs)}
    done = threading.Event()
    with Progress(TextColumn("{task.description}"), BarColumn(), TextColumn("{task.fields[status]}"),
                  console=console) as progress:
        tasks: dict[str, Any] = {}

        def on_event(event: str, data: dict[str, Any]) -> None:
            if event == "job":
                label = f"{data['artist']} - {data['title']}"[:60]
                if data["id"] not in tasks:
                    tasks[data["id"]] = progress.add_task(label, total=1.0, status="")
                status = STATUS_ES.get(data["status"], data["status"])
                if data.get("error") and data["status"] in ("error", "review", "retrying"):
                    status += f": {data['error']}"
                progress.update(tasks[data["id"]], completed=data["progress"], status=status)
            elif event in ("batch-done", "enqueue-error"):
                if event == "enqueue-error":
                    console.print(f"[red]{data['input']}: {data['message']}")
                pending["batches"] -= 1
                if pending["batches"] <= 0:
                    done.set()

        rpc.emit = on_event  # type: ignore[assignment]
        rpc.engine.manager.emit = on_event
        rpc.engine.library.emit = lambda *_: None
        rpc.engine.manager.enqueue(inputs, format, str(out) if out else None)
        done.wait()

    review = [j for j in rpc.engine.manager.jobs.values() if j.status == "review"]
    if review and interactive:
        for job in review:
            _choose(job)
    elif review:
        console.print(f"[yellow]{len(review)} temas no superaron el umbral: ver no_encontrados.txt "
                      "o repetir con --interactive")


def _choose(job: Any) -> None:
    pub = job.public()
    table = Table(title=f"{pub['artist']} - {pub['title']}")
    for col in ("#", "Puntaje", "Título", "Canal", "Duración", "URL"):
        table.add_column(col)
    for i, c in enumerate(job.candidates, 1):
        table.add_row(str(i), f"{c['score']:.0f}", c["title"], c["channel"], export.mmss(c.get("duration")), c["url"])
    console.print(table)
    pick = typer.prompt("Número a descargar (0 = saltear)", type=int, default=0)
    if 0 < pick <= len(job.candidates):
        finished = threading.Event()
        rpc.engine.manager.emit = lambda ev, d: finished.set() if ev == "job" and d["id"] == job.id and d[
            "status"] in ("done", "error", "skipped") else None
        rpc.engine.manager.choose(job.id, job.candidates[pick - 1]["url"])
        finished.wait()
        console.print(f"→ {job.status}: {job.path or job.error}")


@app.command()
def analyze(paths: list[Path], write_tags: bool = typer.Option(False, help="Escribir BPM y tonalidad en los tags"),
            force: bool = typer.Option(False, help="Reanalizar aunque esté en caché")) -> None:
    """Analizar carpetas o archivos que ya tenés."""
    rpc.setup_logging()
    with Progress(console=console) as progress:
        task = progress.add_task("Analizando", total=None)

        def on_event(event: str, data: dict[str, Any]) -> None:
            if event == "analysis-progress":
                progress.update(task, total=data["total"], completed=data["done"])
            elif event == "analysis-error":
                console.print(f"[red]{data['path']}: {data['message']}")

        rpc.engine.library.emit = on_event
        tracks = rpc.engine.library.ensure([str(p) for p in paths], write_tags, force)
    table = Table()
    for col in ("Artista", "Título", "BPM", "Key", "Energía", "LUFS", "Calidad"):
        table.add_column(col)
    for t in tracks:
        table.add_row(t["artist"], t["title"], f"{t['bpm']:.1f}", f"{t['key']} ({t['camelot']})", str(t["energy"]),
                      str(t["lufs"]), t["quality"])
    console.print(table)


@app.command("export")
def export_cmd(
    sources: list[Path] = typer.Argument(None, help="Carpetas o .m3u8 (vacío = toda la biblioteca analizada)"),
    out: Path = typer.Option(..., help="Archivo de salida: .txt, .csv o .json"),
    sort: str = typer.Option("playlist", help="playlist, bpm, camelot, energy o artist"),
    bpm: Optional[str] = typer.Option(None, help="Rango de BPM, ej: 120-130"),
    key: Optional[list[str]] = typer.Option(None, help="Camelot, ej: --key 8A --key 9A"),
    compatible: Optional[str] = typer.Option(None, help="Solo compatibles en la rueda Camelot con este código"),
    min_quality: Optional[str] = typer.Option(None, help="Sospechoso, Baja, Media, Alta o Lossless"),
) -> None:
    """Exportar a TXT, CSV (Excel) o JSON."""
    rpc.setup_logging()
    lo, _, hi = (bpm or "").partition("-")
    filters = {"bpm_min": float(lo) if lo else None, "bpm_max": float(hi) if hi else None, "keys_in": key,
               "compatible_with": compatible, "min_quality": min_quality}
    fmt = out.suffix.lstrip(".").lower()
    r = rpc.export_save(str(out), [str(s) for s in sources] if sources else None, fmt, sort, filters)
    console.print(f"[green]{r['count']} temas exportados a {r['path']}")


@app.command()
def update() -> None:
    """Actualizar el motor de descarga (yt-dlp). Hacelo cuando YouTube deje de funcionar."""
    console.print(rpc.update_ytdlp()["message"])


@app.command()
def spotify(client_id: Optional[str] = typer.Option(None), client_secret: Optional[str] = typer.Option(None)) -> None:
    """Guardar y/o probar las credenciales de Spotify."""
    if client_id and client_secret:
        console.print(rpc.spotify_save(client_id, client_secret)["message"])
    else:
        console.print(rpc.spotify_test()["message"])


@app.command()
def config_path() -> None:
    """Mostrar dónde se guardan configuración, base de datos y logs."""
    console.print(str(config.data_dir()))
