"""
Share links: a team and its format packed into the link itself, so anyone can open the team and its full analysis.

A team's own link (/team?t=<id>) only finds a team saved on this machine or in this browser. A share link carries the
paste instead: version 1 is "1" + base64url(zlib(format id + newline + paste)), about 300 to 700 characters for a
full six. Nothing is uploaded, and the link never expires. Opening one analyses the team and saves it as the
visitor's own (app.team_page), so their edits never touch the sharer's copy.
"""
import base64
import re
import zlib

from metamatch import config

VERSION = "1"
MAX_BYTES = 8192   # a decompressed paste longer than this isn't a team; stops a crafted link from expanding huge
_CODE = re.compile(r"[?&]s=([A-Za-z0-9_-]+)")


def encode(paste, format_id):
    """The share code for a paste in a format."""
    from metamatch.storage import normalise
    raw = f"{format_id}\n{normalise(paste)}".encode("utf-8")
    return VERSION + base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode("ascii").rstrip("=")


def decode(code):
    """(paste, format id) from a share code, or None when it's broken, cut off or not a team in a known format."""
    if not code or not code.startswith(VERSION):
        return None
    body = code[len(VERSION):]
    try:
        data = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
        inflater = zlib.decompressobj()
        raw = inflater.decompress(data, MAX_BYTES + 1)
        if len(raw) > MAX_BYTES or not inflater.eof:
            return None
        text = raw.decode("utf-8")
    except (ValueError, zlib.error, UnicodeDecodeError):
        return None
    format_id, _, paste = text.partition("\n")
    if format_id not in config.FORMATS or not paste.strip():
        return None
    return paste, format_id


def link(paste, format_id):
    """The link to share: always on the live site, so it opens for anyone even when made on a local copy."""
    return f"{config.PUBLIC_URL}/team?s={encode(paste, format_id)}"


def code_in(text):
    """The share code in a pasted share link, or None."""
    m = _CODE.search(text or "")
    return m.group(1) if m and "/team" in text else None
