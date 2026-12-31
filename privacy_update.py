"""更新已有工程的隐私模板。"""
import json
import os
from pathlib import Path
import re
import subprocess
from xml.dom import minidom
from xml.parsers.expat import ExpatError

from .packer import TEMPLATE_DIR, detect_package
from .paths_config import ANDROID_APP_JAVA_DIR, ANDROID_APP_STRINGS_XML, ANDROID_MODULE_STRINGS_XML


def _git(project, *args):
    result = subprocess.run(
        ["git", "-C", str(project), *args], capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=120,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise ValueError(result.stderr.strip() or result.stdout.strip() or "Git 操作失败")
    return result.stdout.strip()


def _strings(source, existing):
    document = minidom.parseString(source)
    root = document.documentElement
    old_root = minidom.parseString(existing).documentElement
    if root.tagName != "resources" or old_root.tagName != "resources":
        raise ValueError("strings.xml 缺少 resources 根元素")

    def app_name(parent):
        items = [node for node in parent.childNodes
                 if node.nodeType == node.ELEMENT_NODE and node.tagName == "string"
                 and node.getAttribute("name") == "app_name"]
        if len(items) > 1:
            raise ValueError("strings.xml 中存在多个 app_name")
        return items[0] if items else None

    old_name = app_name(old_root)
    if old_name is None:
        return source
    node = document.importNode(old_name, True)
    for attr in old_root.attributes.values():
        if attr.name.startswith("xmlns:") and not node.hasAttribute(attr.name):
            node.setAttribute(attr.name, attr.value)
    target = app_name(root)
    if target:
        root.replaceChild(node, target)
    else:
        first = root.firstChild
        root.insertBefore(document.createTextNode("\n    "), first)
        root.insertBefore(node, first)
    return (root.toxml() + "\n").encode("utf-8")


def privacy_update_pipeline(text, _template_text="", progress_cb=None):
    logs = []
    try:
        data = json.loads(text)
        raw = (data.get("project_dir") or "").strip().strip('"').strip("'")
        privacy_url = (data.get("privacy_url") or "").strip()
        if not raw or not os.path.isdir(raw):
            raise ValueError("请输入有效的 Android 工程根目录")
        project = Path(raw).resolve()
        detect_package(project)
        if _git(project, "rev-parse", "--is-inside-work-tree") != "true":
            raise ValueError("工程不在 Git 工作区中")
        if progress_cb:
            progress_cb(10, 100, "正在拉取远程更新")
        logs.append(_git(project, "pull", "--ff-only", "--no-rebase", "--no-autostash"))
        package = detect_package(project)
        folder = project / ANDROID_APP_JAVA_DIR / Path(*package.split("."))
        matches = list(folder.glob("*PrivacyHelper.java"))
        if len(matches) != 1:
            raise ValueError(f"{folder} 下应有一个 PrivacyHelper.java，实际找到 {len(matches)} 个")
        java = matches[0]
        strings = project / ANDROID_APP_STRINGS_XML
        alternate = project / ANDROID_MODULE_STRINGS_XML
        if not strings.exists() and alternate.is_file():
            strings = alternate
        for path in (java, strings):
            if not path.resolve().is_relative_to(project):
                raise ValueError(f"目标指向工程外部：{path}")
            if _git(project, "status", "--porcelain", "--", str(path)):
                raise ValueError(f"目标有未提交改动，请先处理：{path}")
        source = Path(TEMPLATE_DIR)
        code = (source / "Java" / "PrivacyHelper.java").read_text(encoding="utf-8")
        code = re.sub(r"\bPrivacyHelper\b", lambda _: java.stem, code.replace("${applicationId}", package))
        url = re.compile(r'(\bString\s+PRIVACY_URL\s*=\s*)("(?:\\.|[^"\\])*")')
        previous = url.search(java.read_text(encoding="utf-8-sig"))
        literal = json.dumps(privacy_url, ensure_ascii=False) if privacy_url else (previous[2] if previous else None)
        if literal is not None:
            code, count = url.subn(lambda m: m[1] + literal, code)
            if count != 1:
                raise ValueError("模板中应有一个 PRIVACY_URL 字符串声明")
        original = strings.read_bytes() if strings.exists() else b"<resources/>"
        merged = _strings((source / "res" / "values" / "strings.xml").read_bytes(), original)
        if java.read_text(encoding="utf-8-sig") != code:
            java.write_text(code, encoding="utf-8")
            logs.append(f"已更新：{java}")
        else:
            logs.append(f"内容一致：{java}")
        if merged != original:
            strings.parent.mkdir(parents=True, exist_ok=True)
            strings.write_bytes(merged)
            logs.append(f"已重建字符串文件，保留 app_name：{strings}")
        else:
            logs.append(f"字符串文件内容一致：{strings}")
        return {"panes": [("执行日志", "\n".join(logs))], "warnings": [],
                "package": package, "target_dir": str(project), "notice": "隐私模板同步完成"}
    except (OSError, ValueError, TypeError, ExpatError, subprocess.TimeoutExpired) as exc:
        message = str(exc)
        return {"panes": [("执行日志", "\n".join(logs)), ("警告", message)],
                "warnings": [message], "alert": message}
