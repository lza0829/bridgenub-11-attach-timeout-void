"""仓根 conftest：保证任意目录下启动 pytest 都能 import 到 backend/app。"""
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parent / "backend"
if _BACKEND.is_dir() and str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))
