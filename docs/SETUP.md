# Local setup and run

Use the **project root** as your working directory: `python_animate` (the folder that contains `main.py`, `config.py`, and `requirements.txt`). The app resolves paths from there via `PROJECT_ROOT` in `config.py`.

## 1. Open a terminal in the project folder

```powershell
cd c:\workspace\python_animate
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

## Note on alternate entry points

The repository may include other scripts under subfolders (for example `shorts` or `shortsversion1`). Use those only if you intend to run those variants; the main orchestrator is **`main.py`** at the project root.
