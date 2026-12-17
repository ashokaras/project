# Chanel's stage

The model picker and stage that play Chanel's approved body clips. Runs on Windows (and the Mac). Loads no AI
model: it only plays video clips, so any normal PC runs it.

## Windows: first time

1. Install **Python 3.12** from https://www.python.org/downloads/ and tick **"Add python.exe to PATH"**.
2. Install **Google Chrome** (Edge also works).
3. Download this project: **Code > Download ZIP** on GitHub and unzip it, or `git clone` it.
4. From the hard disk, copy these two folders into the project folder, keeping the same place:
   - `logs\body\samples\approved` (the clip videos)
   - `logs\body\approved` (the dress pictures)
5. Double-click **`Start Stage.bat`**. The first time it sets itself up (a few minutes, needs internet).

## Every day

Double-click **`Start Stage.bat`**. The stage opens in its own window. Close the window and the stage stops by
itself.

## New clips

New clips come as new files in `logs\body\samples\approved` (hard disk) plus updated lists
`logs\body\samples\index*.json` (this repository: **Download ZIP** again or `git pull`). Close and reopen the
stage to load them.

## Notes

- Apple Music control is a Mac-only feature; on Windows play music from any player.
- If something goes wrong, the stage writes what happened to `logs\stage_app.log`.
