"""File and folder names that are valid on Windows and macOS."""

import re
from collections import defaultdict

_INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def clean(name: str, max_len: int = 150) -> str:
    """Replace characters Windows rejects, trim trailing dots/spaces and avoid reserved names."""
    name = re.sub(r"\s+", " ", _INVALID.sub("_", name)).strip().rstrip(". ")
    if name.split(".")[0].upper() in _RESERVED:
        name = "_" + name
    return name[:max_len].rstrip(". ") or "_"


def render(template: str, **fields: object) -> str:
    """Fill the filename template; empty fields leave no '()' or dangling ' - '."""
    out = template.format_map(defaultdict(str, {k: "" if v is None else str(v) for k, v in fields.items()}))
    out = re.sub(r"\(\s*\)|\[\s*\]", "", out)
    out = re.sub(r"^\s*-\s+|\s+-\s*$", "", out.strip())
    return clean(out)
