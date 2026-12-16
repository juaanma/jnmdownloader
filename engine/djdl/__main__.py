import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()  # analysis worker processes in the packaged .exe
    import os

    from . import config

    if getattr(sys, "frozen", False):
        updated = config.data_dir() / "yt-dlp.pyz"  # yt-dlp updated from Settings, newer than the bundled one
        if updated.exists():
            sys.path.insert(0, str(updated))
        # librosa's numba cache can't live next to the (read-only, source-less) packaged modules
        os.environ.setdefault("NUMBA_CACHE_DIR", str(config.data_dir() / "numba-cache"))

    if len(sys.argv) > 1:  # `djdl-engine download …` = the CLI; no arguments = the app's engine
        from .cli import app
        app()
    else:
        from .rpc import serve
        serve()
