import sys
from app.modules.stance import router as _impl

sys.modules[__name__] = _impl
