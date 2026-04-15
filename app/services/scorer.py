import sys
from app.modules.ideology import scorer as _impl

sys.modules[__name__] = _impl
