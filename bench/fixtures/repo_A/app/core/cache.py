"""프로세스 메모리 TTL 캐시 헬퍼.

사용 예:
    @ttl_cache(seconds=300)
    def list_rooms(): ...

키는 `모듈.함수이름:인자` 형태로 만든다. `invalidate(prefix)`는 키가 prefix로 시작하는 항목을 지운다.
(예: `invalidate("app.api.rooms._active_rooms")`)
"""
import time
from functools import wraps
from typing import Any, Callable

_store: dict[str, tuple[float, Any]] = {}


def _key(fn: Callable, args: tuple, kwargs: dict) -> str:
    return f"{fn.__module__}.{fn.__name__}:{args!r}:{sorted(kwargs.items())!r}"


def ttl_cache(seconds: int) -> Callable:
    def deco(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args, **kwargs):
            k = _key(fn, args, kwargs)
            hit = _store.get(k)
            now = time.monotonic()
            if hit and hit[0] > now:
                return hit[1]
            value = fn(*args, **kwargs)
            _store[k] = (now + seconds, value)
            return value

        return wrapper

    return deco


def invalidate(prefix: str) -> int:
    keys = [k for k in _store if k.startswith(prefix)]
    for k in keys:
        del _store[k]
    return len(keys)
