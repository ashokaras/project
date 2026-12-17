# Chanel's stage

The model picker and stage that play Chanel's approved body clips. Runs on Windows (and the Mac). Loads no AI
model: it only plays video clips, so any normal PC runs it.

## What is where

| Folder / file | What it is | Comes from |
|---|---|---|
| `Start Stage.bat` | double-click to open the stage (the Windows "Stage.app") | this repository |
| `stage.py`, `stage_launch.py`, `tango\` | the app itself | this repository |
| `assets\body_models\models.json` | Chanel's card, stint timings | this repository |
| `logs\body\samples\index*.json` | which clips each dress has (one list per dress) | this repository |
| `logs\body\approved\index.json` | the dress names | this repository |
| `logs\body\samples\approved\<dress>\*.mp4` | the clip videos, one folder per dress | hard disk |
| `logs\body\approved\*.png` | the dress pictures for the picker | hard disk |

## Windows: first time

1. Install **Python 3.12** from https://www.python.org/downloads/ and tick **"Add python.exe to PATH"**.
2. Install **Google Chrome** (Edge also works).
3. Put the project folder on the PC, for example `C:\Chanel Stage`:
   - from the hard disk: copy the whole `Chanel Stage` folder (code, videos and pictures already inside), or
   - from GitHub: **Code > Download ZIP**, unzip, then copy `logs\body\samples\approved` and the `*.png` files of
     `logs\body\approved` from the hard disk into the same places.
4. Double-click **`Start Stage.bat`**. The first time it sets itself up (a few minutes, needs internet) and puts a
   **Chanel Stage** shortcut on the Desktop.

## Every day

Double-click **Chanel Stage** on the Desktop (or `Start Stage.bat`). The stage opens in its own window. Close the
window and the stage stops by itself.

## New clips

New clips = new videos in `logs\body\samples\approved\<dress>\` plus updated lists `logs\body\samples\index*.json`.
Copy both over the old ones (hard disk, or GitHub **Download ZIP** for the lists), then close and reopen the stage.

## Notes

- Apple Music control is a Mac-only feature; on Windows play music from any player.
- If something goes wrong, the stage writes what happened to `logs\stage_app.log`.
