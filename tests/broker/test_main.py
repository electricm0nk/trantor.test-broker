import json
import threading
import urllib.request

import pytest

from broker.__main__ import build


def test_main_serves_configured_machines_with_file_tokens(tmp_path):
    tokens = tmp_path / "tok"
    tokens.mkdir()
    (tokens / "codex").write_text("tok-codex-main-test\n")
    srv = build("config", tokens, str(tmp_path / "b.db"), ("127.0.0.1", 0))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    req = urllib.request.Request(f"http://127.0.0.1:{srv.server_port}/status", headers={"Authorization": "Bearer tok-codex-main-test"})
    with urllib.request.urlopen(req) as r:
        names = [m["name"] for m in json.loads(r.read())["machines"]]
    srv.shutdown()
    assert names == ["test-01", "test-02"]


def test_main_refuses_to_start_without_tokens(tmp_path):
    (tmp_path / "tok").mkdir()
    with pytest.raises(SystemExit):
        build("config", tmp_path / "tok", ":memory:")
