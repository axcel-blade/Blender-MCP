"""Runs the uninstall option of the one-line installer for this system in a made-up user folder."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SERVER = "blender-mcp"
WINDOWS = sys.platform == "win32"

pytestmark = pytest.mark.skipif(
    not (shutil.which("uv") and shutil.which("git")), reason="needs uv and git"
)


def git(folder: Path, *args: str) -> None:
    user = ["-c", "user.name=test", "-c", "user.email=test@localhost"]
    subprocess.run(["git", "-C", str(folder), *user, *args], check=True, capture_output=True)


def config(folder: Path) -> str:
    entry = {"command": "uv", "args": ["run", "--directory", str(folder), SERVER]}
    return json.dumps({"mcpServers": {"other": {"command": "x"}, SERVER: entry}, "theme": "dark"})


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class Box:
    def __init__(self, base: Path) -> None:
        self.home = base / "Müller home"
        self.app = self.home / "the app"
        self.data = self.home / "AppData" / "Roaming" if WINDOWS else self.home / ".config"
        if sys.platform == "darwin":
            self.data = self.home / "Library" / "Application Support"
        source = base / "origin"
        write(source / "pyproject.toml", f'[project]\nname = "{SERVER}"\n')
        script = ROOT / "site" / "public" / "uninstall.py"
        write(source / "site" / "public" / "uninstall.py", script.read_text(encoding="utf-8"))
        subprocess.run(["git", "init", "-q", str(source)], check=True)
        git(source, "add", "-A")
        git(source, "commit", "-qm", "test")
        self.home.mkdir()
        clone = ["git", "clone", "-q", str(source), str(self.app)]
        subprocess.run(clone, check=True, capture_output=True)

    def uninstall(self) -> subprocess.CompletedProcess[str]:
        env = {
            **os.environ,
            "HOME": str(self.home),
            "USERPROFILE": str(self.home),
            "APPDATA": str(self.data),
            "LOCALAPPDATA": str(self.home / "AppData" / "Local"),
            "XDG_CONFIG_HOME": str(self.home / ".config"),
            "UV_PYTHON": sys.executable,
            "BLENDER_MCP_HOME": str(self.app),
            "BLENDER_MCP_UNINSTALL": "1",
        }
        script = ROOT / "site" / "public"
        if WINDOWS:
            command = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"]
            command.append(str(script / "install.ps1"))
        else:
            command = ["bash", str(script / "install.sh")]
        return subprocess.run(
            command, env=env, capture_output=True, text=True, errors="replace", check=False
        )


@pytest.fixture
def box(tmp_path: Path) -> Box:
    return Box(tmp_path)


def test_removes_the_program_and_only_its_own_entries(box: Box) -> None:
    claude = write(box.data / "Claude" / "claude_desktop_config.json", config(box.app))
    cursor = write(box.home / ".cursor" / "mcp.json", config(box.home / "another copy"))
    args = json.dumps(["run", "--directory", str(box.app), SERVER])
    codex = write(
        box.home / ".codex" / "config.toml",
        f'[a]\nb = 1\n\n[mcp_servers.{SERVER}]\ncommand = "uv"\nargs = {args}\n\n'
        '[mcp_servers.other]\ncommand = "x"\n',
    )
    blender = {"win32": box.data / "Blender Foundation" / "Blender", "darwin": box.data / "Blender"}
    addons = blender.get(sys.platform, box.data / "blender") / "4.2" / "scripts" / "addons"
    write(addons / "blender_mcp_addon" / "__init__.py", "")
    write(addons / "mine" / "__init__.py", "")
    result = box.uninstall()
    assert result.returncode == 0, result.stdout + result.stderr
    assert not box.app.exists(), result.stdout + result.stderr
    assert json.loads(claude.read_text(encoding="utf-8")) == {
        "mcpServers": {"other": {"command": "x"}},
        "theme": "dark",
    }
    assert Path(f"{claude}.blender-mcp.bak").is_file()
    assert SERVER in json.loads(cursor.read_text(encoding="utf-8"))["mcpServers"]
    toml = codex.read_text(encoding="utf-8")
    assert SERVER not in toml
    assert "[a]" in toml and "[mcp_servers.other]" in toml
    assert [folder.name for folder in addons.iterdir()] == ["mine"]


def test_keeps_a_clone_with_changes(box: Box) -> None:
    write(box.app / "mine.txt", "x")
    assert box.uninstall().returncode == 0
    assert (box.app / "mine.txt").exists()
    git(box.app, "add", "-A")
    git(box.app, "commit", "-qm", "mine")
    assert box.uninstall().returncode == 0
    assert (box.app / "mine.txt").exists()


def test_touches_no_other_folder(box: Box) -> None:
    write(box.app / "pyproject.toml", '[project]\nname = "something-else"\n')
    claude = write(box.data / "Claude" / "claude_desktop_config.json", config(box.app))
    assert box.uninstall().returncode != 0
    assert box.app.exists()
    assert SERVER in claude.read_text(encoding="utf-8")
