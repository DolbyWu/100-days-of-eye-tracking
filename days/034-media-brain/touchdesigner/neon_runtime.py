"""Resolve the optional external Neon Python environment for this project."""
import os
from pathlib import Path


def day34_neon_python(folder):
    override = os.environ.get("DAY34_NEON_PYTHON")
    if override:
        return Path(override).expanduser()
    venv = Path(folder) / ".venv"
    return venv / "Scripts" / "python.exe" if os.name == "nt" else venv / "bin" / "python"
