"""A @slots class decorator: turns annotated attributes into __slots__."""
import sys
import typing

__all__ = ["slots"]


def _annotations(cls):
    """Annotations written in this class's own body, without evaluating them."""
    if sys.version_info >= (3, 14):
        import annotationlib
        return annotationlib.get_annotations(cls, format=annotationlib.Format.FORWARDREF)
    return cls.__dict__.get("__annotations__", {})


def _is_classvar(hint):
    if hint is typing.ClassVar or typing.get_origin(hint) is typing.ClassVar:
        return True
    return isinstance(hint, str) and hint.replace("typing.", "").startswith("ClassVar")


def _inherited_slots(cls):
    names = set()
    for klass in cls.__mro__[1:]:
        s = klass.__dict__.get("__slots__", ())
        names.update((s,) if isinstance(s, str) else s)
    return names


def _fix_super_cells(old_cls, new_cls):
    """Point zero-argument super() / __class__ in methods at the rebuilt class."""
    for value in new_cls.__dict__.values():
        funcs = []
        if isinstance(value, (classmethod, staticmethod)):
            funcs.append(value.__func__)
        elif isinstance(value, property):
            funcs.extend(f for f in (value.fget, value.fset, value.fdel) if f is not None)
        elif callable(value):
            funcs.append(value)
        for func in funcs:
            func = getattr(func, "__wrapped__", func) if not hasattr(func, "__code__") else func
            code = getattr(func, "__code__", None)
            if code is None or not func.__closure__:
                continue
            for name, cell in zip(code.co_freevars, func.__closure__):
                if name == "__class__" and cell.cell_contents is old_cls:
                    cell.cell_contents = new_cls


def slots(cls):
    """Rebuild cls with __slots__ made from its own (non-ClassVar) annotations.

    Annotations already slotted in a parent class are skipped. A class that
    defines __slots__ itself is returned unchanged.
    """
    if "__slots__" in cls.__dict__:
        return cls

    inherited = _inherited_slots(cls)
    new_slots = []
    for attr, hint in _annotations(cls).items():
        if _is_classvar(hint) or attr in inherited:
            continue
        if attr in cls.__dict__:
            raise TypeError(f"{cls.__name__}.{attr}: a slotted attribute can't have a "
                            f"class-level default; set it in __init__ instead")
        new_slots.append(attr)

    ns = dict(cls.__dict__)
    ns.pop("__dict__", None)
    ns.pop("__weakref__", None)
    ns["__slots__"] = tuple(new_slots)

    new_cls = type(cls)(cls.__name__, cls.__bases__, ns)   # keeps the metaclass
    new_cls.__qualname__ = cls.__qualname__
    _fix_super_cells(cls, new_cls)
    return new_cls
