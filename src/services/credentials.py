"""LoTW login storage in the OS keyring (Windows Credential Manager).

No file fallback on purpose. The old app's fallback kept the encryption
key in a file right next to the encrypted password, which protects
nothing. If the keyring isn't available, the app asks for the password
each session instead.
"""

from __future__ import annotations

import logging

log = logging.getLogger(__name__)

SERVICE = "N4LR_DXClient"  # same name as the old app, so saved logins carry over
_USER_KEY = "lotw_username"
_PASS_KEY = "lotw_password"


def _keyring():
    import keyring  # imported lazily so the engine and tests don't need it

    return keyring


def save(username: str, password: str) -> bool:
    try:
        kr = _keyring()
        kr.set_password(SERVICE, _USER_KEY, username)
        kr.set_password(SERVICE, _PASS_KEY, password)
        return True
    except Exception as e:  # keyring missing or locked
        log.warning("Couldn't save LoTW login to the keyring: %s", type(e).__name__)
        return False


def load() -> tuple[str | None, str | None]:
    try:
        kr = _keyring()
        return kr.get_password(SERVICE, _USER_KEY), kr.get_password(SERVICE, _PASS_KEY)
    except Exception as e:
        log.warning("Couldn't read LoTW login from the keyring: %s", type(e).__name__)
        return None, None


def delete() -> None:
    try:
        kr = _keyring()
        for key in (_USER_KEY, _PASS_KEY):
            try:
                kr.delete_password(SERVICE, key)
            except Exception:
                pass
    except Exception:
        pass


def exists() -> bool:
    u, p = load()
    return bool(u and p)


# ---------------------------------------------------------------- cluster password
# A sysop's cluster password, kept in the keyring too (never in settings.json).

_CLUSTER_KEY = "cluster_password"


def save_cluster_password(password: str) -> bool:
    """Save it; an empty password removes it. False if the keyring failed."""
    try:
        kr = _keyring()
        if password:
            kr.set_password(SERVICE, _CLUSTER_KEY, password)
        else:
            try:
                kr.delete_password(SERVICE, _CLUSTER_KEY)
            except Exception:
                pass  # nothing saved
        return True
    except Exception as e:
        log.warning("Couldn't save the cluster password to the keyring: %s", type(e).__name__)
        return False


def load_cluster_password() -> str:
    try:
        return _keyring().get_password(SERVICE, _CLUSTER_KEY) or ""
    except Exception as e:
        log.warning("Couldn't read the cluster password from the keyring: %s", type(e).__name__)
        return ""
