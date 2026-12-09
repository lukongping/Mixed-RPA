"""确保 workflow-service 根目录在 sys.path 中，供 tests 导入 app 包。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
