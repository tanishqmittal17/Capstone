"""
IntelliRetail – server launcher.

Run this from the Retail_Management folder:
    python run.py

It automatically:
  • sets the working directory to intelliretail/ (so `backend` is importable)
  • uses the venv Python interpreter
  • starts Uvicorn with --reload for development
"""

import os
import subprocess
import sys
import argparse
from pathlib import Path

ROOT = Path(__file__).parent
INTELLIRETAIL = ROOT / "intelliretail"

# Use the venv Python on Windows; fall back to the current interpreter.
VENV_PYTHON = ROOT / "venv" / "Scripts" / "python.exe"
PYTHON = str(VENV_PYTHON) if VENV_PYTHON.exists() else sys.executable

parser = argparse.ArgumentParser(prog="run.py", description="Start IntelliRetail server (optionally seed DB)")
parser.add_argument("--seed", action="store_true", help="Run data/seed_database.py before starting the server")
args = parser.parse_args()

print(f"Starting IntelliRetail server …")
print(f"  Working directory : {INTELLIRETAIL}")
print(f"  Python            : {PYTHON}")
print(f"  URL               : http://localhost:8000")
print(f"  API docs          : http://localhost:8000/docs\n")

# Optionally run the seed script before starting the server when SEED_DB env var is set.
seed_flag = args.seed or os.environ.get("SEED_DB", "").lower() in ("1", "true", "yes")
if seed_flag:
    print("\n" + "="*60)
    print("  SEED MODE: Setting up database and loading test data")
    print("="*60 + "\n")
    
    # Use the improved setup_and_seed.py script
    seed_proc = subprocess.run([PYTHON, "setup_and_seed.py"], cwd=str(INTELLIRETAIL))
    
    if seed_proc.returncode != 0:
        print(f"\n❌ Seed script exited with code {seed_proc.returncode}")
        print("Please fix the errors above before starting the server.\n")
        sys.exit(1)
    else:
        print("\n" + "="*60)
        print("  ✓ Database ready! Starting server...")
        print("="*60 + "\n")

subprocess.run(
    [
        PYTHON, "-m", "uvicorn",
        "backend.main:app",
        "--reload",
        "--host", "0.0.0.0",
        "--port", "8000",
    ],
    cwd=str(INTELLIRETAIL),
)
