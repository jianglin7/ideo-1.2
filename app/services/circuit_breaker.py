import sys
from app.infra.llm import circuit_breaker as _impl

sys.modules[__name__] = _impl
