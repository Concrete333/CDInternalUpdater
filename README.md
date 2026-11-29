# Crimson Desert Internal Graphics Updater

Updates the render-pass XMLs for **Internal Graphics Overhaul 4.1.0** on the Steam version of Crimson Desert with Definitive Mod Manager (DMM).

## Download

- **Standalone Windows x64** — [Download CDInternalUpdater.exe](https://github.com/Concrete333/CDInternalUpdater/releases/latest/download/CDInternalUpdater.exe) to a writable folder. Double-click it to run. The unsigned executable includes Python and the merge code.
- **Readable scripts** — [Download the source ZIP](https://github.com/Concrete333/CDInternalUpdater/archive/refs/heads/main.zip), extract it, and run **Rebase.cmd**. This option needs [Python 3.11 or newer](https://www.python.org/downloads/windows/) and installs its Python dependencies on the first run.

## Run the updater

1. Install an original copy of [Internal Graphics Overhaul 4.1.0](https://www.nexusmods.com/crimsondesert/mods/651) in DMM.
2. Open DMM and close Crimson Desert. Run **CDInternalUpdater.exe** or **Rebase.cmd**. It finds the open DMM and reads the game folder from DMM's settings. If detection fails, paste or drag the requested folder into the window and press Enter.
3. Launch as usual once the updater finishes. If the ASI was enabled, its Steam copy is updated along with the DMM copy. If it was disabled, enable it in DMM for the test.

The first run saves a local copy of the original 4.1.0 XMLs for repeat updates. Each run stages its result under **staging** beside the launcher. The launcher prints the backup location for every swap. After launch, check **CrimsonInternalGraphics.log** in the game's **bin64** folder for **applied=10/10**, **stale=0** and **rejected=0**.

## Options and recovery

- Run **CDInternalUpdater.exe --stage-only** or **Rebase.cmd --stage-only** to inspect the staged files before applying them. You can also pass **--dmm-dir** or **--game-dir** followed by a quoted folder path. If you moved the game, select its new folder in DMM before applying the XMLs.
- If you have already rebased 4.1.0 before your first run, extract the original mod archive. Copy its **CrimsonInternalGraphicsData** folder beside the launcher, rename the copy **original-4.1.0**, and run again.
- For a rollback, close the game and copy the backed-up XMLs from the **dmm** and, if present, **game** backup folders to the corresponding locations shown in **locations.json** in that backup.
- A staging folder ending in **-needs-review** contains changes that need a manual merge. A future game patch can also require an ASI update if the plugin log says the engine XML parser signature was not found.

The read-only archive reader is adapted from [CDMW Full](https://github.com/Ratty123/CDMW-Full). See [its MIT license](LICENSE-CDMW.txt).

## Build the executable

In a 64-bit Python environment on Windows, install the runtime and build requirements and run the build script.

~~~powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-build.txt
.\.venv\Scripts\python.exe build_windows.py
~~~

The build writes **dist/CDInternalUpdater.exe**. Run it with **--licenses** to print the bundled third-party notices.
