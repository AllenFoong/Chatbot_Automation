"""登录失败太多次就要等一下（D87）。LOGIN_LIMIT=on 才有作用：线上测试版打开；电脑 B 只听 127.0.0.1，照旧不限制。

- 同一个用户名 15 分钟内错 5 次、整个网站错 30 次 → 429，等最旧的那一次过了 15 分钟。已经登录的人不受影响。
- 记在内存里：线上测试版只有一个程序；重新启动会清掉。
- 不看 IP：在代理后面，别人可以假造 X-Forwarded-For。
- 一次只验证一个密码：Argon2 一次用 64 MB，免费主机只有 512 MB，同时很多个登录会让程序被停掉。
"""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from .config import login_limit_enabled

WINDOW_SECONDS = 15 * 60
MAX_PER_USERNAME = 5
MAX_TOTAL = 30


class TooManyAttempts(Exception):
    def __init__(self, retry_after: int):
        super().__init__(retry_after)
        self.retry_after = retry_after


class LoginLimiter:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._failures: deque[tuple[float, str]] = deque()      # 最多 MAX_TOTAL 个，不会越来越大

    @contextmanager
    def attempt(self, username: str) -> Iterator[Callable[[], None]]:
        """with limiter.attempt(name) as failed: 验证密码，错了就 failed()。太多次：raise TooManyAttempts。"""
        with self._lock:
            now = self._clock()
            while self._failures and now - self._failures[0][0] >= WINDOW_SECONDS:
                self._failures.popleft()
            mine = [t for t, name in self._failures if name == username]
            blocked_by = (mine[0] if len(mine) >= MAX_PER_USERNAME
                          else self._failures[0][0] if len(self._failures) >= MAX_TOTAL else None)
            if blocked_by is not None:
                raise TooManyAttempts(max(1, int(blocked_by + WINDOW_SECONDS - now)))
            yield lambda: self._failures.append((now, username))


_limiter = LoginLimiter()


@contextmanager
def login_attempt(username: str) -> Iterator[Callable[[], None]]:
    if not login_limit_enabled():
        yield lambda: None
        return
    with _limiter.attempt(username) as failed:
        yield failed
