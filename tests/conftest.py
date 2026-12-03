import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# `app.main` crée l'application à l'import : on l'oriente vers une base jetable et le faux modèle.
os.environ.setdefault("PROMPTARENA_PROVIDER", "mock")
os.environ.setdefault("PROMPTARENA_DB", str(Path(tempfile.mkdtemp()) / "import.db"))
