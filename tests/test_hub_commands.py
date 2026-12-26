"""Unit tests for the Hermes Menu Hub (hermesm hub) and the model swap helpers.

Fast tests run everywhere. Live tests (HERMESM_LIVE_TESTS=1) actually execute the
read-only commands behind the hub entries and assert they exit 0 -- set it when a
real gateway / HERMES_HOME is present.
"""

import inspect
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import hermes_menu as hm  # noqa: E402


def _entries():
    return [e for _section, entries in hm._hub_sections() for e in entries]


def _sections():
    return {section: entries for section, entries in hm._hub_sections()}


# --- structure ---

def test_hub_has_dedicated_tabs():
    sections = _sections()
    for name in ("COMS (agent bus)", "Local AI", "FreezeWatch", "Miscellaneous tools"):
        assert name in sections, "missing tab %r" % name
    wsl_tab = [s for s, es in sections.items() if any(e["argv"][0] == "wsl" for e in es)]
    assert wsl_tab == ["Miscellaneous tools"]
    for word in ("openhands", "patch-mini", "trading"):
        tabs = [s for s, es in sections.items() if any(e["argv"][0] == word for e in es)]
        assert tabs == ["Miscellaneous tools"], (word, tabs)


def _dispatched_words():
    """Command words compared against `command` in main(): if command (in (=)) "x" ...

    AST-based on purpose: a plain substring search over main()'s source passes even
    when a dispatch line is deleted, because the word also appears in menu labels,
    script paths and gateway sub-logic.
    """
    import ast
    tree = ast.parse(inspect.getsource(hm.main))
    words = set()

    def literals(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            words.add(node.value)
        elif isinstance(node, (ast.Tuple, ast.List, ast.Set)):
            for elt in node.elts:
                literals(elt)

    for node in ast.walk(tree):
        if isinstance(node, ast.Compare) and isinstance(node.left, ast.Name) and node.left.id == "command":
            for op, comp in zip(node.ops, node.comparators):
                if isinstance(op, (ast.In, ast.Eq)):
                    literals(comp)
    return words


def test_every_entry_is_unique_and_dispatched():
    entries = _entries()
    labels = [e["label"] for e in entries]
    assert len(labels) == len(set(labels)), "duplicate hub labels"
    dispatched = _dispatched_words()
    missing = sorted({e["argv"][0] for e in entries if e["argv"][0] not in dispatched})
    assert missing == [], "hub commands with no CLI dispatch: %r" % missing


def test_entry_modes_are_known():
    for e in _entries():
        assert e["mode"] in ("capture", "console", "swap"), e
        assert e["argv"], e
        if e["args"] == "file":
            assert e["mode"] in ("capture", "console"), e


# --- regression: the Out-GridView parameter-set bug ---

def test_gui_pick_uses_output_mode_without_pass_thru():
    src = inspect.getsource(hm._gui_pick)
    code_lines = [ln for ln in src.splitlines() if "Out-GridView" in ln and not ln.strip().startswith("#")]
    assert any("-OutputMode Multiple" in ln for ln in code_lines), code_lines
    assert code_lines and all("-PassThru" not in ln for ln in code_lines), code_lines


# --- model catalog helpers ---

def test_model_catalog_lists_the_default_model():
    default_model, default_provider, catalog = hm._load_model_catalog()
    assert default_model, "config.yaml should declare model.default"
    assert default_provider
    assert any(m == default_model for _p, m, _b in catalog)
    assert len(catalog) == len({(p, m) for p, m, _b in catalog}), "catalog rows must be unique"


def test_resolve_model_choice_forms():
    _dm, dp, catalog = hm._load_model_catalog()
    if not catalog:
        pytest.skip("no models parsed from config.yaml")
    provider, model, _base = catalog[0]
    assert hm._resolve_model_choice("1", catalog, dp) == catalog[0]
    assert hm._resolve_model_choice(model, catalog, dp) is not None
    by_route = hm._resolve_model_choice("%s/%s" % (provider, model), catalog, dp)
    assert by_route is not None and by_route[1] == model
    assert hm._resolve_model_choice("", catalog, dp) is None
    assert hm._resolve_model_choice("0", catalog, dp) is None
    assert hm._resolve_model_choice("999999", catalog, dp) is None


# --- hub window ---

def test_hub_window_builds_every_entry():
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display for tkinter")
    try:
        root.withdraw()
        app = hm._HubApp(root)
        root.update_idletasks()
        assert len(app.by_item) == len(_entries())
        assert app._busy() is False
        # selecting an entry shows its hint and arg row
        item = next(i for i, e in app.by_item.items() if e["label"].startswith("List recent conversations"))
        app.tree.focus(item)
        app.tree.selection_set(item)
        app._on_select()
        assert "Recent conversations" in app.hint.cget("text") or "recent conversations" in app.hint.cget("text").lower()
    finally:
        root.destroy()


# --- live calls (opt-in) ---

LIVE = pytest.mark.skipif(os.environ.get("HERMESM_LIVE_TESTS") != "1",
                          reason="set HERMESM_LIVE_TESTS=1 to run the real commands")

# (argv, allowed exit codes). freeze_status exits 1 when the collector is not running --
# it is REPORTING a stale/absent collector, so 1 is a valid outcome for a status command.
READ_ONLY_COMMANDS = [
    (["swap-model", "--list", "--no-gui"], (0,)),
    (["gateway-status"], (0,)),
    (["status"], (0,)),
    (["health"], (0,)),
    (["stalls"], (0,)),
    (["ai", "--no-remote"], (0,)),
    (["pi-models"], (0,)),
    (["coms-check"], (0,)),
    (["coms"], (0,)),
    (["freeze", "status"], (0, 1)),
    (["update-doctor"], (0,)),
    (["maintenance", "--dry-run"], (0,)),
]


@LIVE
@pytest.mark.parametrize("argv,allowed", READ_ONLY_COMMANDS, ids=lambda a: " ".join(a) if isinstance(a, list) else "ok")
def test_read_only_command_runs(argv, allowed):
    env = dict(os.environ, HERMES_HOME=hm.HERMES_HOME)
    result = subprocess.run([sys.executable, os.path.join(HERE, "hermes_menu.py")] + argv,
                            capture_output=True, text=True, encoding="utf-8", errors="replace",
                            stdin=subprocess.DEVNULL, timeout=300, env=env)
    assert result.returncode in allowed, result.stdout[-1500:] + result.stderr[-1500:]
    assert result.stdout.strip(), "command printed nothing"


# --- regressions from the review (scope-aware backup/restore, JSON guards, gateway rc) ---

def _temp_routing_db(tmp_path, rows):
    import sqlite3
    db = tmp_path / "state.db"
    conn = sqlite3.connect(str(db))
    conn.execute("CREATE TABLE gateway_routing (scope TEXT NOT NULL DEFAULT '', session_key TEXT NOT NULL,"
                 " entry_json TEXT NOT NULL, updated_at REAL NOT NULL, PRIMARY KEY (scope, session_key))")
    conn.execute("CREATE TABLE sessions (id TEXT PRIMARY KEY, title TEXT, display_name TEXT, source TEXT,"
                 " model TEXT, started_at REAL, last_activity_at REAL, ended_at REAL)")
    for scope, key, payload in rows:
        conn.execute("INSERT INTO gateway_routing VALUES (?,?,?,?)",
                     (scope, key, payload if isinstance(payload, str) else __import__("json").dumps(payload), 1.0))
    conn.commit()
    conn.close()
    return db


def test_swap_and_restore_are_scope_aware(tmp_path, monkeypatch):
    import json
    import sqlite3
    key = "agent:main:api_server:dm:dup"
    rows = [("", key, {"session_id": "S1", "last_prompt_tokens": 0}),
            (r"C:\sessions", key, {"session_id": "S1", "last_prompt_tokens": 32289})]
    db = _temp_routing_db(tmp_path, rows)
    monkeypatch.setattr(hm, "HERMES_HOME", str(tmp_path))
    monkeypatch.setattr(hm, "MODEL_SWAP_BACKUP_DIR", str(tmp_path))
    backups = []
    real_open = open

    def capturing_open(path, *a, **kw):
        if "w" in (a[0] if a else kw.get("mode", "")) and str(path).endswith(".json"):
            backups.append(str(path))
        return real_open(path, *a, **kw)

    monkeypatch.setattr("builtins.open", capturing_open)
    try:
        assert hm._apply_model_swap({"S1"}, "m-new", "prov", "http://x/v1", assume_yes=True)
    finally:
        monkeypatch.setattr("builtins.open", real_open)
    conn = sqlite3.connect(str(db))
    got = {(s, json.loads(e)["last_prompt_tokens"]) for s, e in conn.execute("SELECT scope, entry_json FROM gateway_routing")}
    conn.close()
    assert got == {("", 0), (r"C:\sessions", 32289)}, "apply must not copy one scope's payload into another"

    backup = backups[-1]
    saved = json.load(real_open(backup, encoding="utf-8"))
    assert isinstance(saved, list) and len(saved) == 2, "both scoped rows must be backed up"

    monkeypatch.setattr(hm, "port_is_listening", lambda *a, **k: False)
    assert hm._restore_model_swap(backup, assume_yes=True)
    conn = sqlite3.connect(str(db))
    got = {(s, json.loads(e)["last_prompt_tokens"]) for s, e in conn.execute("SELECT scope, entry_json FROM gateway_routing")}
    conn.close()
    assert got == {("", 0), (r"C:\sessions", 32289)}, "restore must return each scope's own payload"


def test_restore_rejects_non_dict_entries(tmp_path, monkeypatch):
    import json
    _temp_routing_db(tmp_path, [("", "k", {"session_id": "S1"})])
    backup = tmp_path / "bad.json"
    backup.write_text(json.dumps({"k": "not a dict"}), encoding="utf-8")
    monkeypatch.setattr(hm, "HERMES_HOME", str(tmp_path))
    monkeypatch.setattr(hm, "port_is_listening", lambda *a, **k: False)
    assert hm._restore_model_swap(str(backup), assume_yes=True) is False


def test_non_object_entry_json_does_not_crash(tmp_path, monkeypatch):
    _temp_routing_db(tmp_path, [("", "list-row", "[1,2]"), ("", "null-row", "null"),
                                ("", "ok-row", {"session_id": "S1"})])
    monkeypatch.setattr(hm, "HERMES_HOME", str(tmp_path))
    assert hm._apply_model_swap({"S1"}, "m", "p", "", assume_yes=True, dry_run=True)
    rows = hm._recent_sessions()  # must not raise on the list/null rows
    assert isinstance(rows, list)


def test_gateway_stop_refusal_blocks_the_swap(monkeypatch):
    monkeypatch.setattr(hm, "port_is_listening", lambda *a, **k: True)
    monkeypatch.setattr(hm, "_run_capture", lambda *a, **k: (1, "Refusing to stop the gateway"))
    monkeypatch.setattr(hm, "wait_for_port_closed", lambda *a, **k: True)
    assert hm._stop_gateway_for_swap(assume_yes=True) is False


def test_console_bat_is_cmd_safe():
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display for tkinter")
    try:
        app = hm._HubApp(root)
        bat = app._console_bat("Restart & Optimize %PATH% (x)", ["sessions", "prune", "30", "--yes", "& echo INJECTED"])
        with open(bat, "rb") as fh:
            raw = fh.read()
    finally:
        root.destroy()
    assert b"\r\r\n" not in raw, "CRLF must be written once"
    text = raw.decode("ascii")
    title = [ln for ln in text.splitlines() if ln.startswith("title")][0]
    assert "&" not in title, title
    assert "%" not in title.replace("%%", ""), "every %% must be doubled in the title: %r" % title
    body = [ln for ln in text.splitlines() if "hermes_menu.py" in ln][0]
    assert body.count("30") == 1 and body.count("--yes") == 1, "raw args must not be duplicated: %r" % body
    assert '"& echo INJECTED"' in body, "raw text must be quoted as data: %r" % body
