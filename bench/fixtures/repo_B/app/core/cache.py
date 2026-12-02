"""프로세스 메모리 TTL 캐시 헬퍼.

사용 예:
    @ttl_cache(seconds=300)
    def list_rooms(): ...

키는 함수 이름과 인자로 만든다. `invalidate(prefix)`로 함수 이름 접두사가 같은 항목을 지운다.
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
