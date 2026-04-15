import sys
from app.infra.llm import client as _impl

sys.modules[__name__] = _impl
