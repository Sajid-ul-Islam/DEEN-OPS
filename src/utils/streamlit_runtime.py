"""Narrow Streamlit runtime adapter for non-presentation layers.

Processing and service modules use these small hooks instead of importing the
UI framework directly. This keeps framework access explicit and provides one
seam for tests or a future non-Streamlit runtime.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Callable, Iterator

import streamlit as _st


def cache_data(*args: Any, **kwargs: Any) -> Callable[..., Any]:
    return _st.cache_data(*args, **kwargs)


def get_session_state() -> Any:
    return _st.session_state


def show_error(message: str) -> None:
    _st.error(message)


@contextmanager
def spinner(message: str) -> Iterator[None]:
    with _st.spinner(message):
        yield


class _RuntimeAPI:
    """Compatibility surface limited to the runtime features services require."""

    cache_data = staticmethod(cache_data)
    spinner = staticmethod(spinner)
    error = staticmethod(show_error)

    @property
    def session_state(self) -> Any:
        return get_session_state()

    @property
    def secrets(self) -> Any:
        return _st.secrets


runtime = _RuntimeAPI()
