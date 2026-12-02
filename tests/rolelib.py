import importlib
from pathlib import Path
import sys


TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

_shim = sys.modules[__name__]
del sys.modules[__name__]
try:
    _implementation = importlib.import_module("rolelib")
finally:
    sys.modules[__name__] = _shim

__all__ = _implementation.__all__
globals().update({name: getattr(_implementation, name) for name in __all__})
