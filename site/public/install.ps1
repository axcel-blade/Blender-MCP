# Blender MCP remote installer for Windows
# Usage:
#   irm https://axcel-blade.github.io/Blender-MCP/install.ps1 | iex
#   & ([scriptblock]::Create((irm https://axcel-blade.github.io/Blender-MCP/install.ps1))) -Uninstall
# Save this file as UTF-8 without BOM. A BOM breaks irm|iex on Windows PowerShell 5.1.

param(
    # Remove Blender MCP instead of installing it.
    [switch]$Uninstall
)
$ErrorActionPreference = "Stop"

$RepoUrl = "https://github.com/axcel-blade/Blender-MCP.git"
$Branch = if ($env:BLENDER_MCP_BRANCH) { $env:BLENDER_MCP_BRANCH } else { "main" }
$InstallDir = if ($env:BLENDER_MCP_HOME) {
    $env:BLENDER_MCP_HOME
} else {
    Join-Path $env:USERPROFILE "Blender-MCP"
}

# ---------------------------------------------------------------- uninstall
# Says what would be lost if the clone was deleted. Empty: nothing.
function Get-UnsavedWork([string]$Dir) {
    $ErrorActionPreference = "Continue"
    if (git -C $Dir status --porcelain -- . ":(exclude)uv.lock" 2>$null) { return "it has changed files" }
    if (git -C $Dir log --branches --not --remotes --oneline 2>$null) { return "it has commits that are not on GitHub" }
    if (git -C $Dir stash list 2>$null) { return "it has stashed changes" }
}

function Uninstall-Server {
    $project = Join-Path $InstallDir "pyproject.toml"
    if (-not ((Test-Path $project) -and ((Get-Content $project -Raw) -match '(?m)^name = "blender-mcp"'))) {
        throw "Blender MCP is not installed in $InstallDir. For another folder set BLENDER_MCP_HOME. Nothing was removed."
    }
    $dir = (Resolve-Path $InstallDir).Path
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { $env:Path = "$(Join-Path $env:USERPROFILE '.local\bin');$env:Path" }
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw "uv is needed to uninstall: https://docs.astral.sh/uv/" }

    $temp = Join-Path ([IO.Path]::GetTempPath()) ("blender-mcp-uninstall-" + [guid]::NewGuid().ToString("N"))
    [void](New-Item -ItemType Directory $temp)
    Push-Location $temp  # outside the clone, so that nothing in it is in use
    try {
        $script = Join-Path $dir "site\public\uninstall.py"
        if (Test-Path $script) { Copy-Item $script "uninstall.py" }
        else { Invoke-WebRequest "https://axcel-blade.github.io/Blender-MCP/uninstall.py" -OutFile "uninstall.py" -UseBasicParsing }
        uv run --no-project python "uninstall.py" $dir
        if ($LASTEXITCODE -ne 0) { throw "Could not remove Blender MCP from the AI clients. The folder $dir was kept." }
    } finally {
        Pop-Location
        Remove-Item $temp -Recurse -Force -ErrorAction SilentlyContinue
    }

    $why = if (-not (Test-Path (Join-Path $dir ".git"))) { "it is not a Git clone" }
        elseif (-not (Get-Command git -ErrorAction SilentlyContinue)) { "Git is not there to check it for changes" }
        else { Get-UnsavedWork $dir }
    if ($why) {
        Write-Warning "Kept $dir, because $why. Delete it yourself if you do not need it."
    } else {
        if ($PWD.Path.StartsWith($dir, [StringComparison]::OrdinalIgnoreCase)) { Set-Location $env:USERPROFILE }
        try { Remove-Item $dir -Recurse -Force } catch { throw "Some files are in use. Quit your AI clients and run this again. ($_)" }
        Write-Host "Removed $dir"
    }
    Write-Host "Blender MCP was removed. Restart your AI clients." -ForegroundColor Green
    Write-Host "Not touched: Git, uv, Python, Node.js, pnpm, and the .blender-mcp.bak copies of client configs."
}

if ($Uninstall -or $env:BLENDER_MCP_UNINSTALL -eq "1") {
    Uninstall-Server
    return
}

Write-Host "Blender MCP installer for Windows" -ForegroundColor Cyan
Write-Host "Install dir: $InstallDir"
Write-Host "Branch:      $Branch"

# Adds the folders that installers put on PATH and keeps the entries this session already has.
function Refresh-Path {
    $paths = @(
        [Environment]::GetEnvironmentVariable("Path", "Machine"),
        [Environment]::GetEnvironmentVariable("Path", "User"),
        (Join-Path $env:USERPROFILE ".local\bin"),
        (Join-Path $env:ProgramFiles "Git\cmd"),
        (Join-Path $env:ProgramFiles "nodejs"),
        (Join-Path $env:APPDATA "npm"),
        (Join-Path $env:LOCALAPPDATA "pnpm"),
        (Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Links"),
        $env:Path
    )
    $env:Path = (($paths -join ";") -split ";" | Where-Object { $_ } | Select-Object -Unique) -join ";"
}

# Returns the path of the first copy of a program that really runs. This skips the Microsoft
# Store placeholder for python, and the .ps1 versions of npm and pnpm, which the default
# Windows execution policy blocks.
function Find-Program([string]$Name) {
    $ErrorActionPreference = "Continue"  # error output of a program must not stop the installer
    foreach ($command in @(Get-Command $Name -CommandType Application -All -ErrorAction SilentlyContinue)) {
        try { $output = & $command.Source --version 2>$null } catch { continue }
        if ($LASTEXITCODE -eq 0 -and $output) { return $command.Source }
    }
}

# Check the program again afterwards: winget also reports an error when nothing had to be done.
function Install-WithWinget([string]$PackageId, [string]$DisplayName) {
    $winget = Find-Program "winget"
    if (-not $winget) { return }
    Write-Host "Installing $DisplayName via winget ($PackageId)..."
    & $winget install "--id=$PackageId" -e --source winget --accept-package-agreements --accept-source-agreements | Out-Host
    Refresh-Path
}

function Ensure-Git {
    if (Find-Program "git") { return }
    Install-WithWinget "Git.Git" "Git for Windows"
    if (-not (Find-Program "git")) {
        throw "git is required and could not be auto-installed. Install Git for Windows (https://git-scm.com/download/win), open a new terminal, and re-run."
    }
}

function Ensure-Uv {
    if (Find-Program "uv") { return }
    Install-WithWinget "astral-sh.uv" "uv"
    if (-not (Find-Program "uv")) {
        Write-Host "winget install failed or unavailable; trying uv bootstrap script..."
        # A separate process, because the script refuses to run under the default execution policy.
        powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex" | Out-Host
        Refresh-Path
    }
    if (-not (Find-Program "uv")) {
        throw "uv not found after install. Open a new terminal and re-run."
    }
}

function Ensure-Python {
    if ((Find-Program "python") -or (Find-Program "py")) { return }
    Install-WithWinget "Python.Python.3.12" "Python 3.12"
    if (-not ((Find-Program "python") -or (Find-Program "py"))) {
        Write-Warning "Python could not be auto-installed. Continuing because uv downloads and manages Python for this project."
    }
}

function Ensure-Node {
    if (Find-Program "node") { return }
    Install-WithWinget "OpenJS.NodeJS.LTS" "Node.js LTS"
    if (-not (Find-Program "node")) {
        Write-Warning "Node.js could not be auto-installed. Install Node.js LTS manually if needed: https://nodejs.org"
    }
}

function Ensure-Pnpm {
    if (Find-Program "pnpm") { return }
    $npm = Find-Program "npm"
    if ($npm) {
        Write-Host "Installing pnpm via npm..."
        & $npm install -g pnpm@10 | Out-Host
        Refresh-Path
    }
    if (-not (Find-Program "pnpm")) { Install-WithWinget "pnpm.pnpm" "pnpm" }
    if (-not (Find-Program "pnpm")) {
        Write-Warning "pnpm could not be auto-installed. Run 'npm install -g pnpm@10' in a new terminal if needed."
    }
}

function Ensure-Repo {
    if (Test-Path (Join-Path $InstallDir ".git")) {
        Write-Host "Updating existing clone..."
        Set-Location $InstallDir
        $dirty = git status --porcelain --untracked-files=no
        if ($dirty) {
            $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
            Write-Host "Local changes found; stashing them as blender-mcp-installer-$stamp (restore with: git -C `"$InstallDir`" stash pop)" -ForegroundColor Yellow
            git stash push -m "blender-mcp-installer-$stamp"
            Assert-Exit "git stash"
        }
        git fetch origin
        Assert-Exit "git fetch"
        git checkout $Branch
        Assert-Exit "git checkout $Branch"
        git pull --ff-only origin $Branch
        Assert-Exit "git pull"
        return
    }
    if (Test-Path $InstallDir) {
        throw "Directory exists but is not a git repo: $InstallDir. Set BLENDER_MCP_HOME or remove it."
    }
    Write-Host "Cloning $RepoUrl ($Branch)..."
    git clone --branch $Branch --single-branch $RepoUrl $InstallDir
    Assert-Exit "git clone"
    Set-Location $InstallDir
}

function Assert-Exit([string]$What, [string]$Hint = "") {
    if ($LASTEXITCODE -ne 0) {
        $msg = "$What failed (exit code $LASTEXITCODE)."
        if ($Hint) { $msg += " $Hint" }
        throw $msg
    }
}

function Stop-RunningServers([string]$Root) {
    # A running MCP server (started by Claude, Cursor, etc.) keeps .venv\Scripts\blender-mcp.exe
    # locked, and uv sync then fails with "os error 32". Stop those processes first.
    $venv = [System.IO.Path]::GetFullPath((Join-Path $Root ".venv")).TrimEnd('\') + '\'
    $procs = Get-Process -ErrorAction SilentlyContinue | Where-Object {
        try { $_.Path -and $_.Path.StartsWith($venv, [System.StringComparison]::OrdinalIgnoreCase) } catch { $false }
    }
    if (-not $procs) { return }
    Write-Host "Stopping running Blender MCP processes that lock the venv (your MCP client will restart them):" -ForegroundColor Yellow
    foreach ($p in $procs) {
        Write-Host "  $($p.ProcessName) (PID $($p.Id))"
        try { Stop-Process -Id $p.Id -Force -ErrorAction Stop } catch {
            Write-Host "  Could not stop PID $($p.Id): $($_.Exception.Message)" -ForegroundColor Yellow
        }
    }
    Start-Sleep -Milliseconds 500
}

function Save-JsonNoBom([string]$Path, $Object) {
    $text = $Object | ConvertTo-Json -Depth 20
    $utf8NoBom = New-Object System.Text.UTF8Encoding $false
    [System.IO.File]::WriteAllText($Path, $text + [Environment]::NewLine, $utf8NoBom)
}

function Set-JsonMcpServer([string]$ConfigPath, [string]$RootKey, $Entry) {
    # Writes the blender-mcp entry under $RootKey. Creates the file if the
    # client's folder exists (client installed) but the config does not.
    $dir = Split-Path $ConfigPath -Parent
    if (-not (Test-Path $dir)) { return }
    $json = $null
    if (Test-Path $ConfigPath) {
        $raw = Get-Content $ConfigPath -Raw -Encoding UTF8
        if ($raw -and $raw.Trim()) {
            try { $json = $raw | ConvertFrom-Json } catch {
                Write-Warning "Skipped $ConfigPath (not plain JSON; comments?). Add blender-mcp manually."
                return
            }
        }
        Copy-Item $ConfigPath "$ConfigPath.blender-mcp.bak" -Force
    }
    if (-not $json) { $json = [pscustomobject]@{} }
    if (-not $json.$RootKey) {
        $json | Add-Member -NotePropertyName $RootKey -NotePropertyValue ([pscustomobject]@{}) -Force
    }
    $json.$RootKey | Add-Member -NotePropertyName "blender-mcp" -NotePropertyValue $Entry -Force
    Save-JsonNoBom $ConfigPath $json
    Write-Host "Configured $ConfigPath"
}

function Invoke-Quiet([scriptblock]$Block) {
    $old = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try { & $Block *> $null; return ($LASTEXITCODE -eq 0) } catch { return $false } finally { $ErrorActionPreference = $old }
}

function Register-McpClients([string]$RepoRoot) {
    $mcpArgs = @("run", "--directory", "$RepoRoot", "blender-mcp")
    $std = [pscustomobject]@{ command = "uv"; args = $mcpArgs }
    $vsc = [pscustomobject]@{ type = "stdio"; command = "uv"; args = $mcpArgs }

    # Clients configured through a JSON "mcpServers" file
    Set-JsonMcpServer (Join-Path $env:USERPROFILE ".cursor\mcp.json") "mcpServers" $std
    Set-JsonMcpServer (Join-Path $env:APPDATA "Claude\claude_desktop_config.json") "mcpServers" $std
    # Microsoft Store (MSIX) Claude Desktop keeps its config in a virtualized AppData
    $pkgs = Join-Path $env:LOCALAPPDATA "Packages"
    if (Test-Path $pkgs) {
        Get-ChildItem $pkgs -Directory -Filter "Claude_*" -ErrorAction SilentlyContinue | ForEach-Object {
            Set-JsonMcpServer (Join-Path $_.FullName "LocalCache\Roaming\Claude\claude_desktop_config.json") "mcpServers" $std
        }
    }
    Set-JsonMcpServer (Join-Path $env:USERPROFILE ".codeium\windsurf\mcp_config.json") "mcpServers" $std
    Set-JsonMcpServer (Join-Path $env:USERPROFILE ".gemini\settings.json") "mcpServers" $std
    # Google Antigravity (app, IDE and CLI) reads ~/.gemini/config/mcp_config.json. Its default
    # 180 s per tool call is shorter than long renders and bakes, so allow up to an hour.
    $agHome = Join-Path $env:USERPROFILE ".gemini"
    if ((Test-Path (Join-Path $agHome "antigravity")) -or (Test-Path (Join-Path $agHome "config"))) {
        [void](New-Item -ItemType Directory -Force (Join-Path $agHome "config"))
        $ag = [pscustomobject]@{ command = "uv"; args = $mcpArgs; timeoutSeconds = 3600 }
        Set-JsonMcpServer (Join-Path $agHome "config\mcp_config.json") "mcpServers" $ag
    }
    Set-JsonMcpServer (Join-Path $env:APPDATA "Code\User\globalStorage\saoudrizwan.claude-dev\settings\cline_mcp_settings.json") "mcpServers" $std
    Set-JsonMcpServer (Join-Path $env:APPDATA "Code\User\globalStorage\rooveterinaryinc.roo-cline\settings\mcp_settings.json") "mcpServers" $std

    # VS Code / VS Code Insiders (Copilot agent mode) use "servers"
    Set-JsonMcpServer (Join-Path $env:APPDATA "Code\User\mcp.json") "servers" $vsc
    Set-JsonMcpServer (Join-Path $env:APPDATA "Code - Insiders\User\mcp.json") "servers" $vsc

    # Claude Code: use its CLI (user scope)
    if (Get-Command claude -ErrorAction SilentlyContinue) {
        [void](Invoke-Quiet { claude mcp remove --scope user blender-mcp })
        if (Invoke-Quiet { claude mcp add --scope user blender-mcp -- uv @mcpArgs }) {
            Write-Host "Configured Claude Code (user scope)"
        } else { Write-Warning "Claude Code: 'claude mcp add' failed. Add blender-mcp manually." }
    }

    # Codex: use its CLI, else append to ~/.codex/config.toml
    if (Get-Command codex -ErrorAction SilentlyContinue) {
        [void](Invoke-Quiet { codex mcp remove blender-mcp })
        if (Invoke-Quiet { codex mcp add blender-mcp -- uv @mcpArgs }) {
            Write-Host "Configured Codex"
        } else { Write-Warning "Codex: 'codex mcp add' failed. Add blender-mcp manually." }
    } else {
        $toml = Join-Path $env:USERPROFILE ".codex\config.toml"
        if (Test-Path (Split-Path $toml)) {
            $p = $RepoRoot -replace '\\', '/'
            $text = ""
            if (Test-Path $toml) {
                $text = [System.IO.File]::ReadAllText($toml)
                Copy-Item $toml "$toml.blender-mcp.bak" -Force
            }
            # Drop any existing blender-mcp table (and sub-tables) so a reinstall updates the path.
            $text = [regex]::Replace($text, '(?ms)^\[mcp_servers\.blender-mcp(?:\.[^\]]*)?\][^\r\n]*\r?\n.*?(?=^\[(?!mcp_servers\.blender-mcp[\].])|\z)', '')
            $text = $text.TrimEnd()
            if ($text) { $text += "`n`n" }
            $text += "[mcp_servers.blender-mcp]`ncommand = `"uv`"`nargs = [`"run`", `"--directory`", `"$p`", `"blender-mcp`"]`n"
            [System.IO.File]::WriteAllText($toml, $text, (New-Object System.Text.UTF8Encoding $false))
            Write-Host "Configured $toml"
        }
    }
}

Write-Host "Checking and auto-installing prerequisites (Git, uv, Python, Node.js, pnpm)..."
Ensure-Git
Ensure-Uv
Ensure-Python
Ensure-Node
Ensure-Pnpm
Ensure-Repo

Write-Host "Syncing project with uv..."
Stop-RunningServers $InstallDir
# An activated venv from another checkout only triggers a uv warning; ignore it.
Remove-Item Env:VIRTUAL_ENV -ErrorAction SilentlyContinue
uv sync
Assert-Exit "uv sync" "If a file is still locked, close Claude/Cursor/other MCP clients and re-run."

Write-Host "Installing Blender addon..."
uv run blender-mcp install-addon
Assert-Exit "Installing the Blender addon"

Write-Host "Configuring AI clients..."
Register-McpClients $InstallDir

Write-Host ""
Write-Host "Next steps:" -ForegroundColor Green
Write-Host "1. Open Blender -> Edit -> Preferences -> Add-ons -> enable 'Blender MCP'"
Write-Host "2. In the 3D Viewport press N -> Blender MCP -> Start"
Write-Host "3. Fully quit and reopen your AI client(s)"
Write-Host "Done. Repo: $InstallDir"
