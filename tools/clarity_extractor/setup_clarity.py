"""Zero-pollution portable JDK 21 + Maven + Clarity 5.2.1 bootstrap script.
Downloads portable Temurin JDK 21 and Maven 3.9.9 locally under `tools/clarity_extractor/`
and builds `clarity-trace-extractor.jar` without touching Windows system PATH or registry.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import zipfile
from pathlib import Path
import requests

BASE_DIR = Path(__file__).resolve().parent
JDK_DIR = BASE_DIR / "jre"
MAVEN_DIR = BASE_DIR / "maven"
OUT_JAR = BASE_DIR / "clarity-trace-extractor.jar"

TEMURIN_JDK21_WIN64_API = (
    "https://api.adoptium.net/v3/binary/latest/21/ga/windows/x64/jdk/hotspot/normal/eclipse"
)
MAVEN_ZIP_URL = (
    "https://archive.apache.org/dist/maven/maven-3/3.9.9/binaries/apache-maven-3.9.9-bin.zip"
)


def find_java_exe() -> Path | None:
    if JDK_DIR.exists():
        matches = list(JDK_DIR.rglob("java.exe"))
        if matches:
            return matches[0]
    sys_java = shutil.which("java")
    return Path(sys_java) if sys_java else None


def find_mvn_cmd() -> Path | None:
    if MAVEN_DIR.exists():
        matches = list(MAVEN_DIR.rglob("mvn.cmd"))
        if matches:
            return matches[0]
    sys_mvn = shutil.which("mvn")
    return Path(sys_mvn) if sys_mvn else None


def _download_and_extract(url: str, dest_dir: Path, label: str) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    zip_path = dest_dir / "pkg.zip"
    print(f"[Clarity Setup] 正在下载便携版 {label} ...")
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        with zip_path.open("wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 256):
                if chunk:
                    f.write(chunk)
    print(f"[Clarity Setup] 正在解压 {label} 至 {dest_dir} ...")
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(dest_dir)
    zip_path.unlink(missing_ok=True)


def ensure_clarity_built(force_rebuild: bool = False) -> Path:
    java_exe = find_java_exe()
    if java_exe is None or not (java_exe.parent / "javac.exe").exists():
        _download_and_extract(TEMURIN_JDK21_WIN64_API, JDK_DIR, "Eclipse Temurin JDK 21 (Win64)")
        java_exe = find_java_exe()
    assert java_exe is not None, "便携版 JDK 21 安装失败"

    if OUT_JAR.exists() and not force_rebuild:
        return OUT_JAR

    mvn_cmd = find_mvn_cmd()
    if mvn_cmd is None:
        _download_and_extract(MAVEN_ZIP_URL, MAVEN_DIR, "Apache Maven 3.9.9")
        mvn_cmd = find_mvn_cmd()
    assert mvn_cmd is not None, "便携版 Maven 安装失败"

    java_home = str(java_exe.parent.parent)
    env = os.environ.copy()
    env["JAVA_HOME"] = java_home
    env["PATH"] = f"{java_exe.parent};{env.get('PATH', '')}"

    print("[Clarity Setup] 正在编译 Clarity 5.2.1 (7.42 .dem 帧提取器)...")
    subprocess.run(
        [str(mvn_cmd), "-q", "-DskipTests", "package"],
        cwd=str(BASE_DIR),
        env=env,
        check=True,
    )
    target_jar = BASE_DIR / "target" / "clarity-trace-extractor.jar"
    if not target_jar.exists():
        raise RuntimeError(f"未找到构建产物 {target_jar}")
    shutil.copy2(target_jar, OUT_JAR)
    print(f"[Clarity Setup] 构建完成: {OUT_JAR}")
    return OUT_JAR


if __name__ == "__main__":
    ensure_clarity_built()
