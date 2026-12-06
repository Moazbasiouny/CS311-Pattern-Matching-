"""A tiny timeout guard so a buggy loop FAILS a test instead of hanging the run.

    @time_limit(20)
    def test_something(self): ...

Two implementations, chosen automatically:

* Unix (SIGALRM available, main thread): an interval timer raises AssertionError
  inside the running code.  This is the original behaviour and is unchanged.
* Windows and any platform without SIGALRM: a watcher thread (``threading.Timer``)
  asks the interpreter to raise the same AssertionError inside the test thread
  (``PyThreadState_SetAsyncExc``).  Like SIGALRM, this interrupts pure-Python
  infinite loops.  It cannot interrupt a single blocking C call (for example
  ``time.sleep``) until that call returns.  If ``ctypes`` or that API is missing
  (not CPython), the decorator cannot guard and simply runs the function; the
  infinite-loop test in test_window_opt.py runs in a separate process with a hard
  limit, so it then FAILS instead of hanging.
"""

import ctypes
import functools
import signal
import threading


def _message(fn, seconds):
    return f"{fn.__name__} exceeded {seconds} s (possible infinite loop)"


def _unix_guard(fn, seconds, args, kwargs):
    def on_alarm(signum, frame):
        raise AssertionError(_message(fn, seconds))

    old_handler = signal.signal(signal.SIGALRM, on_alarm)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        return fn(*args, **kwargs)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old_handler)


class _Expired(BaseException):
    """Raised asynchronously in the test thread; converted to AssertionError."""


def _set_async_exc(thread_id, exc_type):
    """Ask the interpreter to raise exc_type in a thread (None clears a pending one)."""
    set_exc = ctypes.pythonapi.PyThreadState_SetAsyncExc
    # a bare None becomes a NULL pointer, which CLEARS a pending exception
    # (py_object(None) would instead pass the None object itself)
    arg = None if exc_type is None else ctypes.py_object(exc_type)
    return set_exc(ctypes.c_ulong(thread_id), arg)


def _thread_guard(fn, seconds, args, kwargs):
    try:
        ctypes.pythonapi.PyThreadState_SetAsyncExc     # exists on CPython only
    except AttributeError:
        return fn(*args, **kwargs)           # cannot guard on this interpreter

    thread_id = threading.get_ident()
    fired = threading.Event()

    def fire():
        fired.set()
        _set_async_exc(thread_id, _Expired)

    timer = threading.Timer(seconds, fire)
    timer.daemon = True
    timer.start()
    try:
        return fn(*args, **kwargs)
    except _Expired:
        raise AssertionError(_message(fn, seconds)) from None
    finally:
        timer.cancel()
        if fired.is_set():
            # The timer may have fired just as fn finished: clear any exception
            # still pending so it cannot strike later, unrelated code.
            _set_async_exc(thread_id, None)


def time_limit(seconds: float):
    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            if hasattr(signal, "SIGALRM"):
                return _unix_guard(fn, seconds, args, kwargs)
            return _thread_guard(fn, seconds, args, kwargs)
        wrapper._guarded = True
        return wrapper
    return decorator


def time_limit_thread(seconds: float):
    """The Windows/portable guard on its own (used by the tests on every platform)."""
    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            return _thread_guard(fn, seconds, args, kwargs)
        wrapper._guarded = True
        return wrapper
    return decorator
