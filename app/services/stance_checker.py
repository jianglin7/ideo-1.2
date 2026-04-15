import sys
from app.modules.stance import usecase as _impl

sys.modules[__name__] = _impl
