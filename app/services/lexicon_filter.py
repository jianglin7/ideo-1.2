import sys
from app.modules.ideology import repository as _impl

sys.modules[__name__] = _impl
