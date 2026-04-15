import sys
from app.modules.sensitive import router as _impl

sys.modules[__name__] = _impl
