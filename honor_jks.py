"""按包名查询荣耀上架所需的签名 SHA-256 指纹。"""
import os
import re
import subprocess

from . import build_env
from .google_sign import DEFAULT_ALIAS, DEFAULT_PASSWORD
from .paths_config import JKS_DIR


def honor_jks_pipeline(text, _template_text="", progress_cb=None):
    package = re.sub(r"^(?:应用包名|包名|package)\s*[:：=]\s*", "", (text or "").strip(), flags=re.I)
    try:
        if not re.fullmatch(r"[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+", package):
            raise ValueError("请输入有效的应用包名，例如 com.example.game")
        path = os.path.join(JKS_DIR, package + ".jks")
        if not os.path.isfile(path):
            raise FileNotFoundError(f"未找到签名文件：{path}")
        if progress_cb:
            progress_cb(15, 100, "正在读取证书指纹...")
        env = build_env.gradle_env()
        java_home = env.get("JAVA_HOME")
        keytool = os.path.join(java_home, "bin", "keytool.exe" if os.name == "nt" else "keytool") if java_home else "keytool"
        process = subprocess.run(
            [keytool, "-J-Duser.language=en", "-J-Duser.country=US", "-list", "-v",
             "-keystore", path, "-alias", DEFAULT_ALIAS, "-storepass", DEFAULT_PASSWORD],
            capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=60,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if process.returncode:
            raise RuntimeError(process.stderr.strip() or process.stdout.strip() or "keytool 执行失败")
        match = re.search(r"^\s*SHA256:\s*([0-9A-Fa-f:]+)\s*$", process.stdout, re.MULTILINE)
        if not match or not re.fullmatch(r"(?:[0-9A-Fa-f]{2}:){31}[0-9A-Fa-f]{2}", match.group(1)):
            raise ValueError("未在证书信息中找到有效的 SHA-256 指纹")
        fingerprint = match.group(1).upper()
        return {"panes": [("SHA-256 指纹", f"SHA256: {fingerprint}"), ("签名信息", process.stdout),
                          ("文件", path)], "warnings": [], "package": package,
                "notice": "签名指纹查询成功"}
    except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        message = str(exc)
        return {"panes": [("警告", message)], "warnings": [message],
                "package": package, "alert": message}
