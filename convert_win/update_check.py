"""Once a day, ask GitHub whether a newer release exists. One anonymous GET, standard library only.

Nothing is downloaded or installed here. The answer is trusted only as far as: a final (not draft, not prerelease) release,
a tag that looks like vX.Y.Z, and a page address inside this project's releases.
"""
import json
import logging
import re
import time

log = logging.getLogger("convert")
API = "https://api.github.com/repos/TheCreator0169/convert/releases/latest"
PAGE_PREFIX = "https://github.com/TheCreator0169/convert/releases/"
PAGE_RE = re.compile(r"https://github\.com/TheCreator0169/convert/releases/[A-Za-z0-9._/-]*", re.ASCII)
DAY = 24 * 3600
TIMEOUT = 5  # seconds
MAX_BYTES = 1 << 20


def parse(tag):
    """'v0.1.12' or '0.1.12' -> (0, 1, 12); anything else -> None."""
    m = re.fullmatch(r"v?(\d{1,6})\.(\d{1,6})\.(\d{1,6})", tag.strip(), re.ASCII) if isinstance(tag, str) else None
    return tuple(int(x) for x in m.groups()) if m else None


def newer(tag, current):
    a, b = parse(tag), parse(current)
    return a is not None and b is not None and a > b


def due(last, now=None):
    """True when the last attempt is a day old or more, never happened, or lies in the future (clock moved back)."""
    now = time.time() if now is None else now
    return not (0 <= now - last < DAY)


def fetch_latest():
    """(tag, page address) of the latest release, or None on any problem (offline, rate limit, odd answer)."""
    import urllib.request  # loaded on first use: 100 ms of every start otherwise

    req = urllib.request.Request(API, headers={"User-Agent": "Convert-update-check", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            if r.status != 200:
                return None
            data = json.loads(r.read(MAX_BYTES).decode("utf-8"))
    except Exception as e:  # offline, timeout, HTTP error, cut-off body, bad JSON, absurdly nested JSON: all mean "no answer"
        log.info("update check: no answer (%s)", type(e).__name__)
        return None
    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
        return None
    tag, url = data.get("tag_name"), data.get("html_url")
    if parse(tag) is None or not safe_page(url):
        return None
    log.info("update check: latest release is %s", tag)
    return tag, url


def newer_release_url(current):
    """The release page to show when a newer version exists, else None."""
    found = fetch_latest()
    return found[1] if found and newer(found[0], current) else None


def safe_page(url):
    return isinstance(url, str) and PAGE_RE.fullmatch(url) is not None
