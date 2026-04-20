# Local setup and run

Use the **project root** as your working directory (the folder that contains `main.py`, `config.py`, and `requirements.txt`). The app resolves paths from there via `PROJECT_ROOT` in `config.py`.

## 1. Open a terminal in the project folder

```powershell
cd c:\workspace\EducationVideo
```

(Adjust the path if your clone lives elsewhere.)

## 2. Create a virtual environment

```powershell
python -m venv .venv
```

If `python` is not on your PATH, try:

```powershell
py -3.11 -m venv .venv
```

## 3. Activate the virtual environment (PowerShell)

```powershell
.\.venv\Scripts\Activate.ps1
```

If execution policy blocks activation, allow scripts for your user (one-time):

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

## 4. Install dependencies

```powershell
pip install -r requirements.txt
```

## 5. Configuration

Create or copy a **`.env`** file in the project root with the variables expected by `config.py` (for example `OPENAI_API_KEY`, and `GOOGLE_APPLICATION_CREDENTIALS` if you use Google APIs).

Optional: set a default **video length preset** for the whole machine/session:

```env
VIDEO_LENGTH_TARGET=15
```

Allowed values: **`7`**, **`10`**, **`15`**, **`20`** (aliases for the longest preset: `20+`, `long`, `extended`, `full`). If the value is invalid, the code falls back to **`10`**. See `config.py` for slide counts per preset.

## 6. Run the pipeline

Run commands from the **same project root** folder:

```powershell
python main.py --all
```

Other examples:

```powershell
python main.py --step 1
python main.py --from-step 3
python main.py --help
```

### Video length (`VIDEO_LENGTH_TARGET` / `--length`)

Presets control **how many slides** are planned in step 1 and how **tight slide voiceover** is in step 1b (word-range scaling). They do **not** lower `CODE_MAX_LINES` or the code-demo narration budget—the on-screen editor example stays substantive.

**Default for a run** comes from `.env` (`VIDEO_LENGTH_TARGET`). **Override for one command only** with `--length`:

```powershell
python main.py --all --length 7
python main.py --step 1 --step 1b --length 15
python main.py --from-step 1 --length 20
```

Show the active preset and slide count (and other step list info):

```powershell
python main.py --list
```

After you change the preset, regenerate content that depends on it—at minimum **step 1** (outline + slides + code) and **step 1b** (narration), then the downstream render/upload steps you use.

## Note on alternate entry points

The repository may include other scripts under subfolders (for example `shorts` or `shortsversion1`). Use those only if you intend to run those variants; the main orchestrator is **`main.py`** at the project root.
