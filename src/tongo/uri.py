"""Helpers for injecting, stripping and inspecting MongoDB URI credentials.

Used by the connection modals to compose a final connect URI from
separate username / password fields, and to strip the password from a
URI before persisting it to ``connections.toml`` -- passwords are
never written to disk by tongo.
"""

from __future__ import annotations

from urllib.parse import quote, unquote, urlsplit, urlunsplit


def inject_credentials(uri: str, username: str | None, password: str | None) -> str:
    """Return ``uri`` with the given ``username``/``password`` in its userinfo.

    Any existing userinfo on the URI is replaced. Both arguments are
    percent-encoded so credentials containing reserved characters
    (``@``, ``:``, ``/`` ...) round-trip safely.
    """
    parts = urlsplit(uri)
    host = parts.netloc.split("@", 1)[-1]
    new_netloc = _compose_netloc(host, username, password)
    return urlunsplit(parts._replace(netloc=new_netloc))


def strip_password(uri: str) -> str:
    """Return ``uri`` with any password removed from its userinfo.

    The username, if present, is preserved. Used to derive the
    persistable form of a connect URI; tongo never writes passwords
    to disk.
    """
    parts = urlsplit(uri)
    if "@" not in parts.netloc:
        return uri
    userinfo, host = parts.netloc.rsplit("@", 1)
    if ":" not in userinfo:
        return uri
    user = userinfo.split(":", 1)[0]
    new_netloc = f"{user}@{host}" if user else host
    return urlunsplit(parts._replace(netloc=new_netloc))


def needs_password(uri: str) -> bool:
    """Return True when ``uri`` has a username but no usable password.

    A URI like ``mongodb://admin@host/`` or ``mongodb://admin:@host/``
    qualifies; tongo prompts for the password at connect time before
    handing it to Motor.
    """
    parts = urlsplit(uri)
    if "@" not in parts.netloc:
        return False
    userinfo = parts.netloc.rsplit("@", 1)[0]
    if not userinfo:
        return False
    if ":" in userinfo:
        return userinfo.split(":", 1)[1] == ""
    return True


def extract_username(uri: str) -> str | None:
    """Return the URL-decoded username from ``uri``, or ``None`` if absent."""
    parts = urlsplit(uri)
    if "@" not in parts.netloc:
        return None
    userinfo = parts.netloc.rsplit("@", 1)[0]
    raw_user = userinfo.split(":", 1)[0] if ":" in userinfo else userinfo
    return unquote(raw_user) or None


def _compose_netloc(host: str, username: str | None, password: str | None) -> str:
    if not username and not password:
        return host
    if username and password:
        userinfo = f"{quote(username, safe='')}:{quote(password, safe='')}"
    elif username:
        userinfo = quote(username, safe="")
    else:
        userinfo = f":{quote(password or '', safe='')}"
    return f"{userinfo}@{host}"
