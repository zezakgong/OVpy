"""已套用打包机模板的工程：同步隐私弹窗的两个源文件。"""
import json
import os
from pathlib import Path
import re
import subprocess
from xml.dom import minidom
from xml.parsers.expat import ExpatError

from .packer import TEMPLATE_DIR, detect_package
from .paths_config import (ANDROID_APP_JAVA_DIR, ANDROID_APP_STRINGS_XML,
                           ANDROID_MODULE_STRINGS_XML, TPL_JAVA, TPL_RES_STRINGS_XML)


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
        names = [node for node in parent.childNodes
                 if node.nodeType == node.ELEMENT_NODE and node.tagName == "string"
                 and node.getAttribute("name") == "app_name"]
        if len(names) > 1:
            raise ValueError("strings.xml 中存在多个 app_name")
        return names[0] if names else None

    original_name = app_name(old_root)
    if original_name is None:
        return source
    name = document.importNode(original_name, True)
    # 保留 app_name 可能引用的、原先声明在 resources 上的命名空间。
    for attr in old_root.attributes.values():
        if attr.name.startswith("xmlns:") and not name.hasAttribute(attr.name):
            name.setAttribute(attr.name, attr.value)
    placeholder = app_name(root)
    if placeholder is not None:
        root.replaceChild(name, placeholder)
    else:
        first = root.firstChild
        root.insertBefore(document.createTextNode("\n    "), first)
        root.insertBefore(name, first)
    return (root.toxml() + "\n").encode("utf-8")


def privacy_update_pipeline(text, _template_text="", progress_cb=None):
    logs = []
    try:
        privacy_url = ""
        if text.startswith("工程目录："):
            text, _, privacy_url = text[len("工程目录："):].partition("\n隐私协议：")
        privacy_url = privacy_url.strip()
        raw = text.strip().strip('"')
        project = Path(raw).resolve()
        if not raw or not project.is_dir():
            raise ValueError("请输入 Android 工程根目录")
        detect_package(project)
        if _git(project, "rev-parse", "--is-inside-work-tree") != "true":
            raise ValueError("工程不在 Git 工作区中")
        if progress_cb:
            progress_cb(10, 100, "正在拉取远程更新…")
        logs.append(_git(project, "pull", "--ff-only", "--no-rebase", "--no-autostash"))
        package = detect_package(project)
        folder = project / ANDROID_APP_JAVA_DIR / Path(*package.split("."))
        matches = list(folder.glob("*PrivacyHelper.java"))
        if len(matches) != 1:
            raise ValueError(f"{folder} 下应有一个以 PrivacyHelper.java 结尾的文件，找到 {len(matches)} 个")
        java = matches[0]
        strings = project / ANDROID_APP_STRINGS_XML
        alternate = project / ANDROID_MODULE_STRINGS_XML
        if not strings.exists() and alternate.is_file():
            strings = alternate
        logs.append(f"目标字符串文件：{strings}")
        for path in (java, strings):
            if not path.resolve().is_relative_to(project):
                raise ValueError(f"目标指向工程外部：{path}")
            if _git(project, "status", "--porcelain", "--", str(path)):
                raise ValueError(f"目标有未提交改动，请先处理：{path}")
        src = Path(TEMPLATE_DIR)
        code = (src / TPL_JAVA / "PrivacyHelper.java").read_text(encoding="utf-8")
        code = re.sub(r"\bPrivacyHelper\b", lambda _: java.stem, code.replace("${applicationId}", package))
        url = re.compile(r'(\bString\s+PRIVACY_URL\s*=\s*)("(?:\\.|[^"\\])*")')
        previous = url.search(java.read_text(encoding="utf-8-sig"))
        literal = previous[2] if previous else None
        if privacy_url:
            literal = json.dumps(privacy_url, ensure_ascii=False)
        if literal is not None:
            code, count = url.subn(lambda m: m[1] + literal, code)
            if count != 1:
                raise ValueError("模板中应有一个 PRIVACY_URL 字符串声明")
        source = (src / TPL_RES_STRINGS_XML).read_bytes()
        original = strings.read_bytes() if strings.exists() else b"<resources/>"
        merged = _strings(source, original)
        if java.read_text(encoding="utf-8-sig") != code:
            java.write_text(code, encoding="utf-8")
            logs.append(f"已更新：{java}")
        else:
            logs.append(f"内容一致：{java}")
        if merged != original:
            strings.parent.mkdir(parents=True, exist_ok=True)
            strings.write_bytes(merged)
            logs.append("已按模板重建 strings.xml，原工程仅沿用 app_name")
        else:
            logs.append("strings.xml 已与生成结果一致，无需写入")
        return dict(panes=[("执行日志", "\n".join(logs))], warnings=[], package=package,
                    notice="隐私模板同步完成")
    except (OSError, ValueError, ExpatError, subprocess.TimeoutExpired) as exc:
        return dict(panes=[("执行日志", "\n".join(logs)), ("警告", str(exc))],
                    warnings=[str(exc)], package="", alert=str(exc), notice="隐私模板同步中止")

