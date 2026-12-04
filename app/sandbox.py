"""C 代码的编译与运行（判题的执行层）。

安全边界（必须在答辩时主动说清）：
- 这里只做"超时 + 工作目录隔离 + 资源限制"，不是真正的沙箱。
- 真正运行学生代码应放在 E 的 Docker 容器里：无网络、非 root、只读挂载、跑完即毁。
- 本地开发没有 Docker 时，这个模块足够跑测试与演示。

编译器查找顺序：GCC_PATH → PATH 里的 gcc/cc/clang → Windows 上 winget 安装的 WinLibs。
找不到编译器时抛 CompilerUnavailable，由接口层转成 503，而不是把学生判错。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .config import settings


class CompilerUnavailable(RuntimeError):
    """服务器上没有 C 编译器。"""


@dataclass
class RunResult:
    status: str                 # ok / compile_error / runtime_error / timeout
    stdout: str = ""
    stderr: str = ""


def _winget_winlibs_candidates() -> list[Path]:
    """Windows 上用 winget 装的 WinLibs：包目录里带 mingw64/bin/gcc.exe。"""
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return []
    root = Path(local) / "Microsoft" / "WinGet" / "Packages"
    if not root.exists():
        return []
    hits: list[Path] = []
    for pkg in root.glob("*WinLibs*"):
        hits.extend(pkg.glob("**/bin/gcc.exe"))
    return hits


@lru_cache(maxsize=1)
def find_compiler() -> str:
    """返回可用的编译器路径；找不到抛 CompilerUnavailable。"""
    configured = settings.gcc_path
    if configured:
        if Path(configured).exists():
            return str(Path(configured))
        found = shutil.which(configured)
        if found:
            return found

    for name in ("gcc", "cc", "clang"):
        found = shutil.which(name)
        if found:
            return found

    candidates = _winget_winlibs_candidates()
    if candidates:
        return str(sorted(candidates)[0])

    raise CompilerUnavailable(
        "未找到 C 编译器：请安装 gcc（Windows 可执行 "
        "winget install BrechtSanders.WinLibs.POSIX.UCRT），"
        "或在 .env 中设置 GCC_PATH"
    )


def has_compiler() -> bool:
    try:
        find_compiler()
        return True
    except CompilerUnavailable:
        return False


def _limits(timeout: float):
    """POSIX 下限制 CPU 时间和内存；Windows 不支持 preexec_fn。"""
    if os.name != "posix":
        return None

    def _apply() -> None:  # pragma: no cover - 只在 Linux/Docker 生效
        import resource

        cpu = int(timeout) + 1
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
        mem = 256 * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (mem, mem))

    return _apply


def run_c(source: str, stdin: str = "", timeout: float | None = None) -> RunResult:
    """编译并运行一段完整 C 程序。编译失败/超时/运行时错误都返回状态，不抛异常。"""
    compiler = find_compiler()
    timeout = timeout or settings.judge_timeout

    with tempfile.TemporaryDirectory(prefix="cjudge_") as tmp:
        tmp_path = Path(tmp)
        src = tmp_path / "main.c"
        exe = tmp_path / ("main.exe" if os.name == "nt" else "main")
        src.write_text(source, encoding="utf-8")

        try:
            build = subprocess.run(
                [compiler, "-std=c99", "-O2", "-Wall", "-o", str(exe), str(src)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=settings.compile_timeout,
                cwd=str(tmp_path),
            )
        except subprocess.TimeoutExpired:
            return RunResult("compile_error", stderr="编译超时")

        if build.returncode != 0:
            return RunResult("compile_error", stderr=(build.stderr or build.stdout)[:1500])

        try:
            run = subprocess.run(
                [str(exe)],
                input=stdin,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                cwd=str(tmp_path),
                preexec_fn=_limits(timeout),
            )
        except subprocess.TimeoutExpired:
            return RunResult("timeout", stderr=f"运行超过 {timeout:g} 秒")

        if run.returncode != 0:
            return RunResult(
                "runtime_error",
                stdout=run.stdout[:2000],
                stderr=(run.stderr or f"进程退出码 {run.returncode}")[:1500],
            )

        return RunResult("ok", stdout=run.stdout, stderr=run.stderr[:1500])
