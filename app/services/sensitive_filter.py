import sys
from app.modules.sensitive import repository as _impl

sys.modules[__name__] = _impl
