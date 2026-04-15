import sys
from app.modules.ideology import router as _impl

sys.modules[__name__] = _impl
