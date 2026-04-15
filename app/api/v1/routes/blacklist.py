import sys
from app.modules.blacklist import router as _impl

sys.modules[__name__] = _impl
