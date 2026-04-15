import sys
from app.modules.blacklist import repository as _impl

sys.modules[__name__] = _impl
