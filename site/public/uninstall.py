"""Removes Blender MCP from AI clients and its add-on from Blender.

The installers run it when they uninstall.

Usage: python uninstall.py <install folder>

Needs only Python. Keeps entries that start another copy of the server. Copies every file to
"<name>.blender-mcp.bak" before it is changed. The install folder itself is not deleted.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

SERVER = "blender-mcp"
BACKUP = ".blender-mcp.bak"
TABLE = re.compile(
    rf"(?ms)^\[mcp_servers\.{re.escape(SERVER)}(?:\.[^\]]*)?\][^\n]*\n"
    rf".*?(?=^\[(?!mcp_servers\.{re.escape(SERVER)}[\].])|\Z)"
)


def plain(text: str) -> str:
    """Makes paths comparable, however their slashes and non-English letters are written."""
    text = re.sub(r"(?<!\\)\\u([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), text)
    text = re.sub(r"[\\/]+", "/", text)
    return text.lower() if sys.platform == "win32" else text


def warn(message: str) -> None:
    print(f"warning: {message}", file=sys.stderr)


def app_data(home: Path) -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming")
    if sys.platform == "darwin":
        return home / "Library" / "Application Support"
    return Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")


def json_configs(home: Path) -> list[tuple[Path, str]]:
    data = app_data(home)
    storage = data / "Code" / "User" / "globalStorage"
    configs = [
        (home / ".cursor" / "mcp.json", "mcpServers"),
        (data / "Claude" / "claude_desktop_config.json", "mcpServers"),
        (home / ".codeium" / "windsurf" / "mcp_config.json", "mcpServers"),
        (home / ".gemini" / "settings.json", "mcpServers"),
        (home / ".gemini" / "config" / "mcp_config.json", "mcpServers"),
        (storage / "saoudrizwan.claude-dev" / "settings" / "cline_mcp_settings.json", "mcpServers"),
        (storage / "rooveterinaryinc.roo-cline" / "settings" / "mcp_settings.json", "mcpServers"),
        (data / "Code" / "User" / "mcp.json", "servers"),
        (data / "Code - Insiders" / "User" / "mcp.json", "servers"),
    ]
    # The Microsoft Store version of Claude Desktop keeps its config in its own folder.
    if sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        packages = Path(os.environ["LOCALAPPDATA"]) / "Packages"
        store = "LocalCache/Roaming/Claude/claude_desktop_config.json"
        configs += [(package / store, "mcpServers") for package in packages.glob("Claude_*")]
    return configs


def clean_json(path: Path, key: str, root: str) -> None:
    if not path.is_file():
        return
    text = path.read_text(encoding="utf-8-sig")
    if f'"{SERVER}"' not in text:
        return
    try:
        config = json.loads(text)
    except ValueError:
        warn(f'{path} is not plain JSON. Remove "{SERVER}" there yourself.')
        return
    servers = config.get(key) if isinstance(config, dict) else None
    if not isinstance(servers, dict) or SERVER not in servers:
        return
    entry = servers[SERVER]
    args = entry.get("args", []) if isinstance(entry, dict) else []
    if plain(root) not in [plain(str(arg)) for arg in args]:
        warn(f'kept "{SERVER}" in {path}, because it starts another copy of the server.')
        return
    shutil.copyfile(path, f"{path}{BACKUP}")
    del servers[SERVER]
    path.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Removed from {path}")


def clean_codex(home: Path, root: str) -> None:
    path = home / ".codex" / "config.toml"
    if not path.is_file():
        return
    text = path.read_text(encoding="utf-8")
    table = "".join(TABLE.findall(text))
    if not table:
        return
    if f'"{plain(root)}"' not in plain(table).replace("'", '"'):
        warn(f'kept "{SERVER}" in {path}, because it starts another copy of the server.')
        return
    shutil.copyfile(path, f"{path}{BACKUP}")
    path.write_text(TABLE.sub("", text).rstrip() + "\n", encoding="utf-8")
    print(f"Removed from {path}")


def clean_claude_code(root: str) -> None:
    claude = shutil.which("claude")
    if not claude:
        return
    known = subprocess.run(
        [claude, "mcp", "get", SERVER], capture_output=True, text=True, check=False
    )
    if known.returncode != 0 or f"{plain(root)} " not in f"{plain(known.stdout)} ":
        return
    command = [claude, "mcp", "remove", "--scope", "user", SERVER]
    if subprocess.run(command, capture_output=True, check=False).returncode == 0:
        print("Removed from Claude Code")


def remove_addon(home: Path) -> None:
    bases = [
        Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming")
        / "Blender Foundation"
        / "Blender",
        home / ".config" / "blender",
        home / "Library" / "Application Support" / "Blender",
    ]
    for base in bases:
        for addon in base.glob("*/scripts/addons/blender_mcp_addon"):
            shutil.rmtree(addon)
            print(f"Removed {addon}")


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python uninstall.py <install folder>", file=sys.stderr)
        return 2
    root = sys.argv[1].rstrip("/\\")
    home = Path.home()
    for path, key in json_configs(home):
        clean_json(path, key, root)
    clean_codex(home, root)
    clean_claude_code(root)
    remove_addon(home)
    return 0


if __name__ == "__main__":
    sys.exit(main())
