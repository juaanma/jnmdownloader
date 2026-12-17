"""Turn messy text, a request ("30 tech house tracks like Fisher") or a screenshot into
'Artist - Title' lines the normal search/download flow already understands.

Key: ANTHROPIC_API_KEY in the same private .env as the Spotify keys (data folder).
"""

import base64
import json
import os
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from .spotify import env_file

MODEL = "claude-opus-5-5"
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}

SYSTEM = """You help a DJ build a download list. The input is one of:
- messy text with songs in it (set tracklists with timestamps, numbered lists, chat messages, comments);
- a request for songs ("30 tech house tracks like Fisher, 124-126 BPM");
- an image of a playlist, tracklist or flyer.
Return every song as artist + title. Keep the mix name in the title when given ("Losing It (Extended Mix)").
Links (http...) are copied unchanged into `links`. Skip IDs, "ID - ID" and unknown tracks.
For a request, only suggest real, released songs you are confident exist; if no number is given, suggest 20."""

SCHEMA = {
    "type": "object",
    "properties": {
        "tracks": {"type": "array", "items": {
            "type": "object",
            "properties": {"artist": {"type": "string"}, "title": {"type": "string"}},
            "required": ["artist", "title"], "additionalProperties": False}},
        "links": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["tracks", "links"],
    "additionalProperties": False,
}


def client() -> anthropic.Anthropic:
    load_dotenv(Path(__file__).parents[2] / ".env")  # engine/.env (development)
    load_dotenv(env_file(), override=True)
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError("Falta la clave de la IA: cargala en Configuración.")
    return anthropic.Anthropic()


def save_key(key: str) -> None:
    """Add or replace the key in the private .env, keeping the Spotify lines."""
    f = env_file()
    lines = [l for l in (f.read_text("utf-8").splitlines() if f.exists() else []) if not l.startswith("ANTHROPIC_API_KEY=")]
    f.write_text("\n".join([*lines, f"ANTHROPIC_API_KEY={key.strip()}"]) + "\n", encoding="utf-8")
    os.environ.pop("ANTHROPIC_API_KEY", None)


def to_lines(data: dict) -> list[str]:
    """'Artist - Title' search lines (what resolvers.detect treats as a search), links first."""
    tracks = [f"{t['artist'].strip()} - {t['title'].strip()}".strip(" -") for t in data["tracks"]]
    return [*data["links"], *dict.fromkeys(t for t in tracks if t)]


def make_list(text: str = "", image: str | None = None) -> list[str]:
    content: list[dict] = []
    if image:
        p = Path(image)
        media = IMAGE_TYPES.get(p.suffix.lower())
        if not media:
            raise ValueError("Formato de imagen no soportado (usá PNG, JPG, WEBP o GIF).")
        content.append({"type": "image", "source": {"type": "base64", "media_type": media,
                                                    "data": base64.standard_b64encode(p.read_bytes()).decode()}})
    if text.strip():
        content.append({"type": "text", "text": text})
    if not content:
        raise ValueError("Escribí algo o soltá una imagen.")
    try:
        with client().beta.messages.stream(
            model=MODEL, max_tokens=64000, system=SYSTEM,
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
            messages=[{"role": "user", "content": content}],
        ) as stream:
            msg = stream.get_final_message()
    except anthropic.AuthenticationError:
        raise RuntimeError("La clave de la IA no es válida: revisala en Configuración.")
    except anthropic.RateLimitError:
        raise RuntimeError("La IA está saturada o llegaste al límite de tu cuenta. Probá en un rato.")
    except anthropic.APIStatusError as e:
        if "credit" in str(e.message).lower():
            raise RuntimeError("Tu cuenta de Anthropic no tiene créditos: cargá saldo en console.anthropic.com.")
        raise RuntimeError(f"Error de la IA: {e.message}")
    except anthropic.APIConnectionError:
        raise RuntimeError("No hay conexión con la IA. Revisá internet.")
    if msg.stop_reason == "refusal":
        raise RuntimeError("La IA no quiso procesar ese pedido.")
    text_out = next((b.text for b in msg.content if b.type == "text"), "")
    return to_lines(json.loads(text_out))


def test_connection() -> dict:
    try:
        client().models.list(limit=1)
        return {"ok": True, "message": "Conexión con la IA correcta"}
    except anthropic.AuthenticationError:
        return {"ok": False, "message": "Clave inválida"}
    except Exception as e:
        return {"ok": False, "message": str(e)}
