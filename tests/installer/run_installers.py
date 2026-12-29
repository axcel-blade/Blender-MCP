"""Runs the Windows or macOS installers end to end in a made-up user folder.

    uv run --no-project python tests/installer/run_installers.py

The user folder has a space and a non-English letter in its name. Your own user folder, client
configs and Blender are not touched. The Linux installers have run-in-container.sh.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WINDOWS = sys.platform == "win32"
SERVER = "blender-mcp"
BRANCH = "ci-under-test"
REPO_URL = "https://github.com/axcel-blade/Blender-MCP.git"
OTHER = {"command": "x", "args": ["Müller"]}


def git(folder: Path, *args: str) -> str:
    user = ["-c", "user.name=test", "-c", "user.email=test@localhost"]
    command = ["git", "-C", str(folder), *user, *args]
    return subprocess.run(command, check=True, capture_output=True, encoding="utf-8").stdout


def snapshot(target: Path) -> None:
    """Commits the working tree, with uncommitted changes, to a new repository."""
    target.mkdir()
    for name in git(ROOT, "ls-files", "-co", "--exclude-standard", "-z").split("\0"):
        if name and (ROOT / name).is_file():
            (target / name).parent.mkdir(parents=True, exist_ok=True)
            (target / name).write_bytes((ROOT / name).read_bytes())
    git(target, "init", "-q", "-b", BRANCH)
    git(target, "add", "-A")
    git(target, "commit", "-qm", "installer test")


class Box:
    def __init__(self, base: Path) -> None:
        self.home = base / "Müller home"
        self.clone = self.home / "the clone"
        self.app = self.home / "the app"
        if WINDOWS:
            self.data = self.home / "AppData" / "Roaming"
            blender = self.data / "Blender Foundation" / "Blender"
        else:
            self.data = self.home / "Library" / "Application Support"
            blender = self.data / "Blender"
        self.addons = blender / "4.2" / "scripts" / "addons"
        storage = self.data / "Code" / "User" / "globalStorage"
        self.configs = {
            self.home / ".cursor" / "mcp.json": "mcpServers",
            self.home / ".codeium" / "windsurf" / "mcp_config.json": "mcpServers",
            self.home / ".gemini" / "config" / "mcp_config.json": "mcpServers",
            self.data / "Claude" / "claude_desktop_config.json": "mcpServers",
            self.data / "Code" / "User" / "mcp.json": "servers",
            storage
            / "saoudrizwan.claude-dev"
            / "settings"
            / "cline_mcp_settings.json": "mcpServers",
        }
        self.toml = self.home / ".codex" / "config.toml"
        for folder in [self.addons, self.toml.parent, *(path.parent for path in self.configs)]:
            folder.mkdir(parents=True, exist_ok=True)
        for path, key in self.configs.items():
            text = json.dumps({key: {"other": OTHER}}, ensure_ascii=False)
            path.write_text(text, encoding="utf-8")
        source = base / "source"
        snapshot(source)
        subprocess.run(["git", "clone", "-q", str(source), str(self.clone)], check=True)
        # The one-line installers clone from GitHub. Give them the snapshot instead.
        (self.home / ".gitconfig").write_text(
            f'[url "{source.as_posix()}"]\n\tinsteadOf = {REPO_URL}\n', encoding="utf-8"
        )
        cache = subprocess.run(["uv", "cache", "dir"], capture_output=True, text=True, check=True)
        private = ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "XDG_CONFIG_HOME", "VIRTUAL_ENV")
        self.env = {
            **{key: value for key, value in os.environ.items() if key.upper() not in private},
            "HOME": str(self.home),
            "USERPROFILE": str(self.home),
            "APPDATA": str(self.data),
            "LOCALAPPDATA": str(self.home / "AppData" / "Local"),
            "UV_CACHE_DIR": cache.stdout.strip(),
            "UV_PYTHON": sys.executable,
            "BLENDER_MCP_HOME": str(self.app),
            "BLENDER_MCP_BRANCH": BRANCH,
        }

    def run(self, script: Path, *, uninstall: bool = False) -> None:
        print(
            f"\n==> {script.name} from {script.parent}{' (uninstall)' if uninstall else ''}",
            flush=True,
        )
        if WINDOWS:
            command = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"]
            command += [str(script), *(["-Uninstall"] if uninstall else [])]
            subprocess.run(command, env=self.env, cwd=self.home, check=True)
        elif script.parent.name == "public":  # like "curl ... | sh"
            command = ["sh", "-s", "--", *(["--uninstall"] if uninstall else [])]
            with script.open("rb") as text:
                subprocess.run(command, env=self.env, cwd=self.home, check=True, stdin=text)
        else:
            command = ["bash", str(script), *(["--uninstall"] if uninstall else [])]
            subprocess.run(command, env=self.env, cwd=self.home, check=True)

    def check(self, root: Path | None) -> None:
        """Every client must start the server in root, or not have it when root is None."""
        for path, key in self.configs.items():
            servers = json.loads(path.read_text(encoding="utf-8"))[key]
            assert servers["other"] == OTHER, f"another server was changed in {path}: {servers}"
            if root is None:
                assert SERVER not in servers, f"entry left in {path}"
                continue
            args = servers[SERVER]["args"]
            assert Path(args[2]) == root, f"wrong folder in {path}: {args}"
            assert [*args[:2], *args[3:]] == ["run", "--directory", SERVER], f"{path}: {args}"
        toml = self.toml.read_text(encoding="utf-8") if self.toml.is_file() else ""
        assert toml.count(f"[mcp_servers.{SERVER}]") == (0 if root is None else 1), toml
        assert (self.addons / "blender_mcp_addon").is_dir() == (root is not None), "add-on"
        print(f"    OK: {root or 'removed'}", flush=True)


def main() -> None:
    if not WINDOWS and sys.platform != "darwin":
        sys.exit("For Linux use tests/installer/docker-test.sh.")
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    local = "windows/install.ps1" if WINDOWS else "macos/install.sh"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        box = Box(Path(temp).resolve())
        clone_installer = box.clone / "installers" / local
        one_line = ROOT / "site" / "public" / Path(local).name
        box.run(clone_installer)
        box.check(box.clone)
        box.run(clone_installer, uninstall=True)
        box.check(None)
        box.run(one_line)
        box.check(box.app)
        box.run(one_line)  # an update
        box.check(box.app)
        box.run(one_line, uninstall=True)
        box.check(None)
        assert not box.app.exists(), "install folder left"
    print("\nPASS")


if __name__ == "__main__":
    main()
