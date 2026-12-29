# MCP clients

The installers set up every client they find ([INSTALLATION.md](INSTALLATION.md)). This page is for doing it by hand.

## Example files

Copy the `blender-mcp` entry into the config of your client and replace the paths with your own. Quit the client fully afterwards.

| Client | Windows | macOS |
|---|---|---|
| Claude Desktop | [claude_desktop_config.json](../examples/claude_desktop_config.json) | [claude_desktop_config.macos.json](../examples/claude_desktop_config.macos.json) |
| Cursor | [cursor.mcp.json](../examples/cursor.mcp.json) | [cursor.mcp.macos.json](../examples/cursor.mcp.macos.json) |
| VS Code | [vscode.mcp.json](../examples/vscode.mcp.json) | [vscode.mcp.macos.json](../examples/vscode.mcp.macos.json) |

## Where the configs are

| Client | Windows | macOS |
|---|---|---|
| Claude Desktop | `%APPDATA%\Claude\claude_desktop_config.json` | `~/Library/Application Support/Claude/claude_desktop_config.json` |
| Cursor | `%USERPROFILE%\.cursor\mcp.json` | `~/.cursor/mcp.json` |
| VS Code | `%APPDATA%\Code\User\mcp.json` | `~/Library/Application Support/Code/User/mcp.json` |

Claude Code, on both systems:

```bash
claude mcp add --scope user blender-mcp -- uv run --directory "/path/to/Blender-MCP" blender-mcp
```

## macOS: "uv" is not found

Applications that you open from the Dock may not see the programs of your Terminal. Run `which uv` in Terminal and use the full path it prints as
the `command`, as the macOS example files do.

## Check it

Ask the assistant to call `get_addon_status`.
