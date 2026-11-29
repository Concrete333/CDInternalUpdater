# Crimson Desert Internal Graphics Updater

After a Steam patch, this tool updates the ten graphics files used by [Internal Graphics Overhaul 4.1.0](https://www.nexusmods.com/crimsondesert/mods/651). It works with Definitive Mod Manager (DMM) on 64-bit Windows.

## How to use it

1. Let Steam finish updating Crimson Desert, then close the game. Open DMM and make sure Internal Graphics Overhaul 4.1.0 is installed.
2. [Download CDInternalUpdater.exe](https://github.com/Concrete333/CDInternalUpdater/releases/download/v1.0.1/CDInternalUpdater.exe). Put it in a folder of its own and double-click it. If it asks for a folder, drag that folder into the window and press Enter.
3. When the update finishes, make sure the mod is enabled in DMM and launch the game as usual.

Keep the updater folder. It holds the original 4.1.0 files and your backups. After the next Steam patch, run the same updater again.

**Prefer the scripts?** Install [64-bit Python 3.13 for Windows](https://www.python.org/downloads/windows/), download the [v1.0.1 source ZIP](https://github.com/Concrete333/CDInternalUpdater/archive/refs/tags/v1.0.1.zip), choose **Extract All**, then double-click **Rebase.cmd**. The first run downloads the Python packages it needs.

## Game patches and mod updates

The updater reads the graphics files from your installed Steam patch. If it can't combine the changes safely, it leaves your installed files alone. Keep the folder whose name ends in `-needs-review` if you report the problem.

A game patch can also break the mod's plugin. After launching, you can check `bin64/CrimsonInternalGraphics.log` in the game folder. Look for `applied=10/10`, `stale=0` and `rejected=0`. If the log says the engine XML parser signature was not found, the mod itself needs an update.

**A new version of Internal Graphics Overhaul?** Follow the mod author's instructions for that version. This updater supports 4.1.0 only. It stops before replacing a different plugin or graphics files it doesn't recognize.

## Recovery

- **Asked for the original files?** Extract the original 4.1.0 mod download. Copy its `CrimsonInternalGraphicsData` folder beside the updater, name the copy `original-4.1.0`, and run the updater again.
- **Want to undo an update?** Close the game. Open the backup folder printed by the updater and look in `locations.json`. For each entry listed, open the matching backup folder (`dmm` or `game`) and copy its `baseline` and `enhanced` folders to the location shown. Allow Windows to replace the files.

<details>
<summary>Command-line options and build instructions</summary>

Use `--stage-only` to preview the updated files. To specify a folder, pass `--game-dir`, `--dmm-dir` or `--staging-dir` followed by the path in quotes. If you moved the game, select its new folder in DMM first.

These commands build the EXE with 64-bit Python 3.13 on Windows.

~~~powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-build.txt
.\.venv\Scripts\python.exe build_windows.py
~~~

The build writes `dist/CDInternalUpdater.exe`. Use `--licenses` to print the bundled notices. The archive reader comes from [CDMW Full](https://github.com/Ratty123/CDMW-Full) under [its MIT license](LICENSE-CDMW.txt).

</details>
