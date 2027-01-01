"""Where the phone is now, over Athena's own line."""

from athena import old_way, where


def address():
    """Its address, or None. Where it was the last time is only knocked at; when nobody opens there,
    it is looked for."""
    return where.phone(old_way.link() or next(iter(where.before()), None))


def here():
    """Whether it can be called this moment."""
    a, port = address(), where.line()
    return bool(a and port) and where.knock(a, port, 1.5)
