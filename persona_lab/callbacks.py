"""Load a synchronous application callback named by the local CLI operator."""

from collections.abc import Callable
from importlib import import_module
from inspect import iscoroutinefunction


def load_callback(reference: str) -> Callable[..., object]:
    module_name, separator, function_name = reference.partition(":")
    if not separator or not function_name.isidentifier() or not all(
        part.isidentifier() for part in module_name.split(".")
    ):
        raise ValueError("Use a callback reference in the form package.module:function")

    try:
        module = import_module(module_name)
    except ImportError as exc:
        raise ValueError(f"Could not import callback module {module_name!r}") from exc

    callback = getattr(module, function_name, None)
    if not callable(callback) or iscoroutinefunction(callback):
        raise ValueError(f"Callback {reference!r} must be a synchronous callable")
    return callback
