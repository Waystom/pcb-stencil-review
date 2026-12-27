"""Extract a trusted, saved .eprj3 board using a disposable local copy."""

import base64
import json
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

from .gerber import ReviewError


class Editor:
    def __init__(self, exe="lceda-pro"):
        self.exe = exe
        self.root = None

    def _run(self, *args):
        result = subprocess.run([self.exe, *args], check=False, capture_output=True, timeout=180)
        try:
            response = json.loads(result.stdout)
        except ValueError as exc:
            raise ReviewError(f"嘉立创 EDA CLI 返回异常，命令 {args[0]}") from exc
        if result.returncode or response.get("ok") is not True:
            raise ReviewError(f"嘉立创 EDA CLI {args[0]} 失败，{response.get('error')}")
        return response["value"]

    @contextmanager
    def _session(self, *options):
        # Explicit per-session mode avoids relying on cloud services while rendering.
        sid = self._run("open", "--headless", "--mode", "offline", *options)["sessionId"]
        try:
            yield sid
        finally:
            closed = self._run("session", "close", "--session", sid, "--destroy")
            if closed.get("status") != "closed":
                raise ReviewError(f"临时会话未关闭，请检查 session list，ID 为 {sid}")

    def _project_root(self):
        if self.root is None:
            doctor = self._run("doctor")
            if not doctor.get("connected") or not doctor.get("versionMatch"):
                raise ReviewError("请先启动与 CLI 版本匹配的嘉立创 EDA 专业版客户端")
            if self._run("mode", "query")["mode"] not in ("OFFLINE", "HALF_OFFLINE"):
                raise ReviewError("请在半离线或离线模式使用本地工程")
            with self._session() as sid:
                roots = self._run(
                    "invoke",
                    "--session",
                    sid,
                    "--code",
                    "return await eda.sys_FileSystem.getProjectsPaths()",
                )
            if not roots:
                raise ReviewError("未找到可用工程目录")
            self.root = Path(roots[0]).resolve(strict=True)
        return self.root

    def read(self, project: Path):
        root = self._project_root()
        if not (project.parent / "pcb").is_dir():
            raise ReviewError("缺少与 .eprj3 同级的 pcb 目录，请先完整解压工程")
        with tempfile.TemporaryDirectory(prefix="stencil-review-", dir=root) as scratch:
            copy = Path(scratch) / project.name
            shutil.copyfile(project, copy)
            for folder in ["pcb", "sch"]:
                src = project.parent / folder
                if src.exists():
                    if src.is_symlink() or any(item.is_symlink() for item in src.rglob("*")):
                        raise ReviewError("工程目录包含符号链接，请使用独立副本")
                    shutil.copytree(src, copy.parent / folder)
            with self._session("--path", copy.as_posix()) as sid:
                info = self._run(
                    "invoke",
                    "--session",
                    sid,
                    "--code-file",
                    Path(__file__).with_name("extract.js").as_posix(),
                    "--timeout",
                    "150000",
                )
            return base64.b64decode(info["gerber"], validate=True), info["pads"]
