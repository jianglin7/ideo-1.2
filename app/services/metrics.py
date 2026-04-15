import sys
from app.infra.llm import metrics as _impl

sys.modules[__name__] = _impl
