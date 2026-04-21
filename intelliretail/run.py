"""
Launcher for IntelliRetail FastAPI server.
Run from anywhere:  python intelliretail/run.py
Or from inside intelliretail/:  python run.py
"""
import os
import sys

# Ensure the intelliretail/ folder is on the Python path so that
# `import backend.xxx` always resolves correctly.
here = os.path.dirname(os.path.abspath(__file__))
if here not in sys.path:
    sys.path.insert(0, here)

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "backend.main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,  # Disabled reload to prevent crashes
    )
