# Chanel's stage

The model picker and stage that play Chanel's approved body clips. Runs on Windows (and the Mac). It loads no AI
model, it only plays video clips, so any normal PC runs it.

This repository holds the **code and clip lists**. The **videos and dress pictures** are not on GitHub; they come
from the hard disk (folder `Chanel Stage` on the Seagate drive).

---

## Windows setup: the commands

Open **PowerShell** (Start menu, type `powershell`, Enter) and run these one by one.

**1. Install Python 3.12, Git and Chrome** (skip any you already have):

```powershell
winget install -e --id Python.Python.3.12
winget install -e --id Git.Git
winget install -e --id Google.Chrome
```

Then **close PowerShell and open a new one**, so it finds the new programs.

**2. Download the project to `C:\Chanel Stage`:**

```powershell
git clone https://github.com/ashokaras/project "C:\Chanel Stage"
```

**3. Copy the videos and pictures from the hard disk.** Plug in the Seagate drive and check its letter in File
Explorer. The commands below use `D:`; change it if yours differs.

```powershell
robocopy "D:\Chanel Stage\logs\body\samples\approved" "C:\Chanel Stage\logs\body\samples\approved" /E
robocopy "D:\Chanel Stage\logs\body\approved" "C:\Chanel Stage\logs\body\approved" *.png
```

**4. Start the stage:**

```powershell
& "C:\Chanel Stage\Start Stage.bat"
```

The first start sets itself up (a few minutes, needs internet) and puts a **Chanel Stage** shortcut on the
Desktop. From then on, just double-click that shortcut.

> No hard disk at hand? Instead of steps 2 and 3, copy the whole `Chanel Stage` folder from the Seagate drive to
> `C:\Chanel Stage` (it already holds code, videos and pictures) and do step 4.

---

## Every day

Double-click **Chanel Stage** on the Desktop (or `Start Stage.bat` in the folder). The stage opens in its own
window. Close the window and the stage stops by itself.

## When new clips arrive

```powershell
cd "C:\Chanel Stage"
git pull
robocopy "D:\Chanel Stage\logs\body\samples\approved" "C:\Chanel Stage\logs\body\samples\approved" /E
robocopy "D:\Chanel Stage\logs\body\approved" "C:\Chanel Stage\logs\body\approved" *.png
```

`git pull` brings the new clip lists, `robocopy` the new videos and pictures. Then close and reopen the stage.

---

## What `Start Stage.bat` does

It is the Windows version of the Mac's Stage.app. Each time you double-click it:

1. **First time only:** makes a private Python environment in the `.venv` folder, installs the four packages from
   `requirements.txt` (FastAPI, Uvicorn, NumPy, OpenCV), and puts the **Chanel Stage** shortcut on the Desktop.
2. Checks that the videos (`logs\body\samples\approved`) and pictures (`logs\body\approved`) are there, and says
   which folder to copy if one is missing.
3. Starts the stage server hidden in the background (no black window) on `http://127.0.0.1:7870/`.
4. Opens the stage in its own Chrome window (Edge if Chrome is missing).
5. When that window is closed, the server stops by itself.

If something goes wrong, the stage writes what happened to `C:\Chanel Stage\logs\stage_app.log`.

## What is where

| Folder / file | What it is | Comes from |
|---|---|---|
| `Start Stage.bat` | double-click to open the stage | GitHub |
| `stage.py`, `stage_launch.py`, `tango\` | the app | GitHub |
| `requirements.txt` | the Python packages it needs | GitHub |
| `assets\body_models\models.json` | Chanel's card, stint timings | GitHub |
| `logs\body\samples\index*.json` | which clips each dress has (one list per dress) | GitHub |
| `logs\body\approved\index.json` | the dress names | GitHub |
| `logs\body\samples\approved\<dress>\*.mp4` | the clip videos, one folder per dress | hard disk |
| `logs\body\approved\*.png` | the dress pictures for the picker | hard disk |

## Notes

- Apple Music control is a Mac-only feature; on Windows play music from any player.
- If `winget` is not found, install Python 3.12 from https://www.python.org/downloads/ (tick **"Add python.exe to
  PATH"**), Git from https://git-scm.com/download/win and Chrome from https://www.google.com/chrome/.
