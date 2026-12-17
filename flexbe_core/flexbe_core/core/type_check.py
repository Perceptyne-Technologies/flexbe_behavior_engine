"""Runtime checks of declared types: state parameters (type hints) and userdata keys (key_types)."""
import inspect
import types
import typing


def matches(value, tp):
    """Return True if value fits the type tp (builtins, list[X], dict[K, V], tuple, Optional/Union, Any, classes)."""
    if tp is typing.Any or tp is object:
        return True
    if tp is None or tp is type(None):
        return value is None
    if tp is float:  # an int is a fine float; a bool is not a number here
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if tp is int:
        return isinstance(value, int) and not isinstance(value, bool)
    if type(tp) is type:  # a plain class (str, bool, list, a message type): the common case
        return isinstance(value, tp)
    origin = typing.get_origin(tp)
    args = typing.get_args(tp)
    if origin in (typing.Union, types.UnionType):
        return any(matches(value, a) for a in args)
    if origin in (list, set, frozenset):
        return isinstance(value, origin) and all(matches(v, args[0]) for v in value) if args else isinstance(value, origin)
    if origin is tuple:
        if not isinstance(value, tuple):
            return False
        if len(args) == 2 and args[1] is Ellipsis:
            return all(matches(v, args[0]) for v in value)
        return not args or (len(args) == len(value) and all(matches(v, a) for v, a in zip(value, args)))
    if origin is dict:
        return isinstance(value, dict) and (not args or all(matches(k, args[0]) and matches(v, args[1])
                                                            for k, v in value.items()))
    if origin is typing.Literal:
        return value in args
    if isinstance(tp, type):
        return isinstance(value, tp)
    return True  # a type this checker doesn't know: don't block on it


def type_name(tp):
    """Readable name of a type, as written in source (int, list[float], Optional[str])."""
    return tp.__name__ if isinstance(tp, type) and not typing.get_args(tp) else str(tp).replace('typing.', '')


def describe(value):
    """Short repr of a value with its type, for error messages."""
    text = repr(value)
    return f'{text[:60]}... ({type(value).__name__})' if len(text) > 60 else f'{text} ({type(value).__name__})'


_init_hints = {}  # __init__ function -> (type hints, signature), or None when there is nothing to check


def _hints_of(init):
    if init not in _init_hints:
        try:
            hints = typing.get_type_hints(init)
        except Exception:  # unresolvable annotation: nothing to check against
            hints = {}
        hints.pop('return', None)
        _init_hints[init] = (hints, inspect.signature(init)) if hints else None
    return _init_hints[init]


def check_parameters(cls, args, kwargs, cause=None):
    """Check the arguments a state was constructed with against the type hints of its __init__."""
    found = _hints_of(cls.__init__)
    if found is None:
        return
    hints, signature = found
    try:
        bound = signature.bind(None, *args, **kwargs)
    except TypeError:
        return  # wrong arguments already failed in __init__ itself
    for name, value in bound.arguments.items():
        if name in hints and not matches(value, hints[name]):
            raise TypeError(f"{cls.__name__}: parameter '{name}' must be {type_name(hints[name])}, "
                            f'got {describe(value)}') from cause


def check_key_types(key_types, owner):
    """
    Check a state's key_types declaration: a dict of key name to type.

    It may name keys this instance doesn't declare (a key read only in some configurations), so it can be a
    literal in the source; tools that read the source check the names against the declared keys.
    """
    if not isinstance(key_types, dict):
        raise TypeError(f'{owner}: key_types must be a dict of key name to type, got {describe(key_types)}')
    for key, tp in key_types.items():
        if not (isinstance(tp, type) or typing.get_origin(tp) is not None or tp is typing.Any):
            raise TypeError(f"{owner}: key_types['{key}'] must be a type, got {tp!r}")
