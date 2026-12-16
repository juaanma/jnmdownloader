"""Entry point for the packaged engine (PyInstaller). Same as `python -m djdl`."""

import multiprocessing
import runpy

if __name__ == "__main__":
    multiprocessing.freeze_support()  # must run first: analysis worker processes re-enter here
    runpy.run_module("djdl", run_name="__main__", alter_sys=True)
