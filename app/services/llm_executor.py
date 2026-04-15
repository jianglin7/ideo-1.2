import sys
from app.infra.llm import executor as _impl

sys.modules[__name__] = _impl
