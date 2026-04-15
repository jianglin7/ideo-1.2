import sys
from app.modules.value_judgment import pipeline as _impl

sys.modules[__name__] = _impl
