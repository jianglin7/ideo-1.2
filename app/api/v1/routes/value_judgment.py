import sys
from app.modules.value_judgment import router as _impl

sys.modules[__name__] = _impl
