"""开发模式的代码监控和当前输入恢复。"""
import ast
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parent
STATE_ENV = "OVTOOLS_DEV_STATE"
CAPTURE = r"""(() => {
  const fields = Array.from(document.querySelectorAll('input,textarea,select')).map(e => ({
    value: e.value, checked: e.checked, type: e.type, tag: e.tagName
  }));
  const buttons = Array.from(document.querySelectorAll('nav button'));
  const active = buttons.findIndex(e => e.className.includes('bg-blue-50'));
  return {fields, active};
})()"""


def snapshot():
    result = {}
    for directory in (ROOT, ROOT / "ui", ROOT / "web" / "src"):
        if not directory.exists():
            continue
        files = directory.iterdir() if directory != ROOT / "web" / "src" else directory.rglob("*")
        for path in files:
            if path.is_file() and path.suffix in (".py", ".ts", ".tsx", ".css"):
                stat = path.stat()
                result[str(path)] = (stat.st_mtime_ns, stat.st_size)
    return result


def install(window):
    saved = os.environ.pop(STATE_ENV, "")
    if saved:
        def restore():
            state = json.dumps(json.loads(saved), ensure_ascii=True)
            window.evaluate_js("""(() => {
              const state = %s;
              const buttons = document.querySelectorAll('nav button');
              if (state.active >= 0 && buttons[state.active]) buttons[state.active].click();
              const fields = document.querySelectorAll('input,textarea,select');
              state.fields.forEach((data, i) => {
                const e = fields[i];
                if (!e || e.tagName !== data.tag || e.type !== data.type) return;
                const key = e.type === 'checkbox' || e.type === 'radio' ? 'checked' : 'value';
                const proto = e.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype
                  : e.tagName === 'SELECT' ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
                Object.getOwnPropertyDescriptor(proto, key).set.call(e, key === 'checked' ? data.checked : data.value);
                e.dispatchEvent(new Event('input', {bubbles: true}));
                e.dispatchEvent(new Event('change', {bubbles: true}));
              });
            })()""" % state)
        def loaded():
            threading.Timer(1.0, restore).start()
        window.events.loaded += loaded

    def watch():
        baseline = snapshot()
        pending = None
        changed_at = 0
        while True:
            time.sleep(1)
            try:
                current = snapshot()
                if current == baseline:
                    pending = None
                    continue
                if current != pending:
                    pending = current
                    changed_at = time.monotonic()
                    continue
                if time.monotonic() - changed_at < 1.5:
                    continue
                if any(t.name == "ovtools-worker" and t.is_alive() for t in threading.enumerate()):
                    continue
                changed = [Path(p) for p in current if current[p] != baseline.get(p)]
                for path in changed:
                    if path.suffix == ".py":
                        ast.parse(path.read_bytes(), filename=str(path))
                if any(ROOT / "web" / "src" in p.parents for p in changed):
                    result = subprocess.run(["npm.cmd" if os.name == "nt" else "npm", "run", "build"],
                                            cwd=ROOT / "web", capture_output=True, text=True,
                                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                    if result.returncode:
                        if sys.stderr:
                            print("前端构建失败，等待修复", result.stderr, file=sys.stderr, flush=True)
                        baseline = current
                        continue
                state = window.evaluate_js(CAPTURE)
                if not isinstance(state, dict):
                    raise RuntimeError("无法保存当前页面输入")
                os.environ[STATE_ENV] = json.dumps(state, ensure_ascii=True)
                os.execv(sys.executable, [sys.executable, "-B", str(ROOT / "__main__.py"), "--dev"] +
                         (["--debug"] if "--debug" in sys.argv else []))
            except (OSError, ValueError, SyntaxError, RuntimeError) as exc:
                if sys.stderr:
                    print("开发模式暂未重载:", exc, file=sys.stderr, flush=True)
                baseline = pending or baseline
    threading.Thread(target=watch, name="ovtools-dev-monitor", daemon=True).start()
