import sys
from app.modules.ideology import slicer as _impl

sys.modules[__name__] = _impl
