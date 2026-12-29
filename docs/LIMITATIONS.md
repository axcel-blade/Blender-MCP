# Limitations

- **macOS is not tested in Blender.** The server, its tests and the installer run on macOS in CI, but the add-on was never used in Blender on a Mac.
- Blender must be open, with the add-on on and its bridge running. `open_blender` can start it.
- `execute_blender_code` is not a sandbox ([SECURITY.md](../SECURITY.md)).
- Viewport screenshots need a visible 3D Viewport.
- Imported and generated models arrive at any scale, so they must be scaled in the scene.
- On Windows, Python 3.11 cannot start the server from a folder with a non-English letter in its path. The project uses Python 3.13, which can.

What was tested is in [TEST_REPORT.md](TEST_REPORT.md).
