"""Runs the prerequisite functions of the Windows installers with the default execution policy.

winget, npm and the other programs are fakes in a temporary folder, so nothing is installed.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
INSTALLERS = ["installers/windows/install.ps1", "site/public/install.ps1"]

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows installer")


def write(path: Path, *lines: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\r\n".join(lines) + "\r\n", encoding="ascii", newline="")


def version(path: Path, text: str) -> None:
    write(path, "@echo off", f"echo {text}")


@pytest.fixture
def box(tmp_path: Path) -> Path:
    version(tmp_path / "files" / "tool.cmd", "1.0.0")
    write(
        tmp_path / "files" / "npm.cmd",
        "@echo off",
        'if "%1"=="--version" (echo 10.9.0& exit /b 0)',
        'echo %*>>"%SANDBOX%\\npm.log"',
        'mkdir "%APPDATA%\\npm" 2>nul',
        'copy /y "%SANDBOX%\\files\\tool.cmd" "%APPDATA%\\npm\\pnpm.cmd" >nul',
    )
    write(tmp_path / "files" / "npm.ps1", "throw 'npm.ps1 was used'")
    write(
        tmp_path / "bin" / "winget.cmd",
        "@echo off",
        'if "%1"=="--version" (echo v1.30.0& exit /b 0)',
        'echo %*>>"%SANDBOX%\\winget.log"',
        'echo %* | find "NodeJS" >nul && goto node',
        'echo %* | find "astral-sh.uv" >nul && goto uv',
        "exit /b 1",
        ":node",
        'mkdir "%ProgramFiles%\\nodejs" 2>nul',
        'copy /y "%SANDBOX%\\files\\tool.cmd" "%ProgramFiles%\\nodejs\\node.cmd" >nul',
        'copy /y "%SANDBOX%\\files\\npm.*" "%ProgramFiles%\\nodejs" >nul',
        "exit /b 0",
        ":uv",
        'mkdir "%USERPROFILE%\\.local\\bin" 2>nul',
        'copy /y "%SANDBOX%\\files\\tool.cmd" "%USERPROFILE%\\.local\\bin\\uv.cmd" >nul',
        "exit /b 0",
    )
    version(tmp_path / "session-only" / "git.cmd", "git version 2.50.0")
    return tmp_path


def run(box: Path, installer: str) -> str:
    source = (ROOT / installer).read_text(encoding="utf-8")
    match = re.search(
        r"^function Refresh-Path \{.*?^function Ensure-Pnpm \{.*?^\}$", source, re.S | re.M
    )
    assert match, f"prerequisite functions not found in {installer}"
    # Keep the PATH of this computer out of the test.
    block = match[0].replace("[Environment]::GetEnvironmentVariable(", "[string]::Concat(")
    script = box / "run.txt"
    script.write_text(
        "$ErrorActionPreference = 'Stop'\n"
        + block
        + "\nEnsure-Git; Ensure-Uv; Ensure-Python; Ensure-Node; Ensure-Pnpm\n"
        + "Write-Host \"PATH $env:Path\"\nWrite-Host 'FINISHED'\n",
        encoding="utf-8",
    )
    system_root = os.environ.get("SYSTEMROOT", r"C:\Windows")
    system32 = Path(system_root) / "System32"
    result = subprocess.run(
        [
            str(system32 / "WindowsPowerShell" / "v1.0" / "powershell.exe"),
            "-NoProfile",
            "-ExecutionPolicy",
            "Restricted",
            "-Command",
            f"& ([scriptblock]::Create([IO.File]::ReadAllText('{script}')))",
        ],
        check=False,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=120,
        env={
            "SystemRoot": system_root,
            "PATHEXT": ".COM;.EXE;.BAT;.CMD",
            "ComSpec": str(system32 / "cmd.exe"),
            "TEMP": str(box),
            "TMP": str(box),
            "SANDBOX": str(box),
            "USERPROFILE": str(box / "user"),
            "APPDATA": str(box / "roaming"),
            "LOCALAPPDATA": str(box / "local"),
            "ProgramFiles": str(box / "programs"),
            "Path": f"{box / 'bin'};{box / 'session-only'};{system32}",
        },
    )
    return result.stdout + result.stderr


@pytest.mark.parametrize("installer", INSTALLERS)
def test_installs_missing_programs(box: Path, installer: str) -> None:
    write(
        box / "bin" / "python.cmd",
        "@echo off",
        "echo Python was not found 1>&2",
        "exit /b 9009",
    )
    output = run(box, installer)
    assert "FINISHED" in output, output
    winget = (box / "winget.log").read_text()
    # The Microsoft Store placeholder is not Python, so the installer tries to install it.
    for package in ("astral-sh.uv", "Python.Python.3.12", "OpenJS.NodeJS.LTS"):
        assert package in winget
    assert "Git.Git" not in winget
    assert "pnpm.pnpm" not in winget
    assert "install -g pnpm@10" in (box / "npm.log").read_text()
    assert str(box / "session-only") in output


@pytest.mark.parametrize("installer", INSTALLERS)
def test_installs_nothing_when_everything_is_present(box: Path, installer: str) -> None:
    for name in ("uv", "python", "node", "pnpm"):
        version(box / "session-only" / f"{name}.cmd", "3.12.0")
    output = run(box, installer)
    assert "FINISHED" in output, output
    assert not (box / "winget.log").exists()
    assert not (box / "npm.log").exists()
