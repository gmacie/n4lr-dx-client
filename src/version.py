"""The app's version, and the User-Agent its web requests send.

The User-Agent carries the version so that the sites the app downloads from
(LoTW, country-files.com, GitHub...) can tell releases apart in their logs:
if one release misbehaves, they can see which, and whether people have moved
on from it.
"""

APP_VERSION = "0.9.31"
USER_AGENT = f"N4LR-DX-Client/{APP_VERSION}"
