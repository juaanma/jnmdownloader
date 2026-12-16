import json
import subprocess
import sys
from pathlib import Path

from djdl.rpc import handle


def test_ping():
    assert handle('{"id": 1, "method": "ping"}')["result"]["engine"] == "djdl"


def test_unknown_method():
    assert handle('{"id": 2, "method": "nope"}')["error"]["code"] == -32601


def test_bad_json():
    assert handle("{not json")["error"]["code"] == -32700


def test_bad_params_do_not_crash():
    assert handle('{"id": 3, "method": "ping", "params": {"x": 1}}')["error"]["code"] == -32000


def test_concurrent_requests_with_stdin_open():
    """Like the app: stdin stays open and several heavy requests arrive at once (import deadlock regression)."""
    import queue
    import threading

    p = subprocess.Popen([sys.executable, "-m", "djdl"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         text=True, encoding="utf-8", cwd=Path(__file__).parents[1])
    lines: queue.Queue = queue.Queue()
    threading.Thread(target=lambda: [lines.put(l) for l in p.stdout], daemon=True).start()
    try:
        for i, m in enumerate(["ping", "get_config", "jobs", "library"], 1):
            p.stdin.write(json.dumps({"id": i, "method": m}) + "\n")
        p.stdin.flush()
        ids = {json.loads(lines.get(timeout=60))["id"] for _ in range(4)}
        assert ids == {1, 2, 3, 4}
    finally:
        p.kill()


def test_engine_process_end_to_end():
    out = subprocess.run(
        [sys.executable, "-m", "djdl"],
        input='{"id": 7, "method": "ping"}\n',
        capture_output=True, text=True, encoding="utf-8",
        cwd=Path(__file__).parents[1], timeout=30,
    )
    assert json.loads(out.stdout)["id"] == 7
