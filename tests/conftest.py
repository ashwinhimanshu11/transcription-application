import sys, os, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("GTS_DATA_DIR", tempfile.mkdtemp(prefix="gts-test-"))
