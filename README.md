# Crimson Desert Internal Graphics Updater

Use this after Steam patches Crimson Desert to update the graphics files for [Internal Graphics Overhaul](https://www.nexusmods.com/crimsondesert/mods/651). It reapplies the mod's changes to ten files that control lighting, shadows and other effects. You'll need the mod installed in Definitive Mod Manager (DMM).

## Run the updater

1. [Download CDInternalUpdater.exe for 64-bit Windows](https://github.com/Concrete333/CDInternalUpdater/releases/download/v1.0.2/CDInternalUpdater.exe). Save it in a folder you can find again, such as `Documents\Crimson Desert Updater`.
2. Let Steam finish updating the game. Close Crimson Desert, open DMM, then double-click **CDInternalUpdater.exe**. If it asks where DMM or the game is installed, drag the requested folder from File Explorer into the updater window and press **Enter**.
3. When the update finishes, make sure Internal Graphics Overhaul is enabled in DMM and start the game. Keep the updater in this folder and run it again after the next Steam patch.

If the updater finds graphics files it cannot recognize, it stops and keeps your settings. If the game and mod change the same setting and the updater can't combine them, it leaves your installed files alone. Include the folder ending in `-needs-review` if you report the problem.

<details>
<summary>Run the Python scripts instead</summary>

Install [64-bit Python 3.13 for Windows](https://www.python.org/downloads/windows/). Download the [source ZIP](https://github.com/Concrete333/CDInternalUpdater/archive/refs/tags/v1.0.2.zip), right-click it and choose **Extract All**. Open the extracted folder and double-click **Rebase.cmd**. The first run downloads the Python packages it needs.

</details>

## Undo an update

The updater automatically saves the files it replaces. Close Crimson Desert before restoring them.

1. In File Explorer, open the folder where you saved the updater, then open `staging`. Each Steam patch has its own folder. Open the one for the update you want to undo, then open `backups`.
2. Choose the folder dated when you ran the updater. For example, this backup was made on 29 November 2026 at 1:13 pm.

   ```text
   staging\Crimson-Desert-IGO-4.1.0-Steam-26949954\backups\20261129-131355-683987
   ```

3. Inside that dated folder, open `locations.json` with Notepad. It lists the folder on your PC that goes with each backup, labeled `dmm` or `game`.
4. Open `dmm` in the backup if it's there. Select the two folders named `baseline` and `enhanced` and copy them. In a second File Explorer window, open the `CrimsonInternalGraphicsData` folder listed next to `dmm` in Notepad. Paste the two folders there and choose **Replace the files in the destination**.
5. If the backup contains `game`, do the same with its `baseline` and `enhanced` folders, using the location listed next to `game`.

<details>
<summary>Check that the mod loaded</summary>

After starting the game, open `bin64\CrimsonInternalGraphics.log` in the Crimson Desert folder with Notepad. If all ten graphics files loaded, you'll see `applied=10/10`, `stale=0` and `rejected=0`.

</details>

<details>
<summary>Command-line options and building the EXE</summary>

Use `--stage-only` to preview the updated files. Use `--dmm-dir` or `--game-dir` to specify the DMM or game folder, or `--staging-dir` to choose where to save the preview and backups. Put each folder path in quotes.

To build the EXE from the source folder on Windows, run these commands with 64-bit Python 3.13 installed.

~~~powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-build.txt
.\.venv\Scripts\python.exe build_windows.py
~~~

The EXE is saved in `dist`. Run it with `--licenses` to read the license notices. The archive reader comes from [CDMW Full](https://github.com/Ratty123/CDMW-Full) under [its MIT license](LICENSE-CDMW.txt).

</details>

This updater supports 4.1.0 only.
