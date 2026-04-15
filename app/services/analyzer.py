import sys
from app.modules.ideology import analyzer as _impl

sys.modules[__name__] = _impl
