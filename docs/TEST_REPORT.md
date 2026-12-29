# Test report

- **Date:** 2026-12-29
- **Environment:** Windows 11 Pro, Python 3.11 and 3.13. CI also uses Windows, macOS and Ubuntu.

## Automated checks

| Check | Windows | macOS |
|---|---|---|
| Unit tests with a simulated Blender | Pass | In CI |
| Installers: install, update and uninstall in a user folder named `Müller home` (`tests/installer/run_installers.py`) | Pass | In CI |

CI results are on the [Actions page](https://github.com/axcel-blade/Blender-MCP/actions/workflows/ci.yml).

## Not tested

- Blender on macOS.
- Blender on Windows for this report. It changed the installers, CI and documentation, not the tools or the add-on. Earlier tests in Blender were not
  written down here.
