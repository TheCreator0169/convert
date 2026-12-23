"""Once a day, ask GitHub whether a newer release exists; on the user's click, download its installer.

Anonymous GETs, standard library only. The answer is trusted only as far as: a final (not draft, not prerelease) release,
a tag that looks like vX.Y.Z, and a page address inside this project's releases. A downloaded installer is kept only when
its signature (tools\\release_sign.ps1, the maintainer's own key) matches its content AND that version.
"""
import hashlib
import json
import logging
import os
import re
import time
from pathlib import Path

log = logging.getLogger("convert")
API = "https://api.github.com/repos/TheCreator0169/convert/releases/latest"
PAGE_PREFIX = "https://github.com/TheCreator0169/convert/releases/"
PAGE_RE = re.compile(r"https://github\.com/TheCreator0169/convert/releases/[A-Za-z0-9._/-]*", re.ASCII)
DAY = 24 * 3600
TIMEOUT = 5  # seconds
MAX_BYTES = 1 << 20
DOWNLOAD = "https://github.com/TheCreator0169/convert/releases/download/"  # built here, never taken from the answer
MAX_SETUP = 300 << 20  # bytes; the installer is about 110 MB
PUBLIC_KEY = int(  # the modulus printed by tools\release_sign.ps1 -NewKey (not secret)
    "d2bde76123225d6296cde5403870520fcc145c628ef45904762628661f51fd6be1fbbccd780bd794638f3458329f06ff"
    "5f016aa19ff7382b11a817d3407006c3903ccf7f167ba15e7263efe201132fbe03f2450c15427e53d438e1086f81256f"
    "57751e11790a1b5fe7e60836cf017537a0da27efbae8db4def78cb93489de71a5e15ba4421bc4c796c16e253ceb7662c"
    "7197c45ad870b7146400fa6c542a97a61f9dce3af40600c107a15e91acebfcaa9f53397d93e93e5def220a2d407f691b"
    "5aac33b691ac56ae9a7278653beffd4e4bf16a1694242b08a7aedcfc1dc294490c57d0a2a6e26849400e4e6512e796c6"
    "070118ae89b4df238255cd276d8d0c8b581853de862d92465caee7b60c874997e3c67a4c452c59d7af74319415d26e35"
    "7ef9e3795dda4d61df36a73f4bd7214b07c68d75a58851f2ac9dacb8815bb0152469725f372a05f946855589c29995a7"
    "3f5c9aa72a43b385e2220e3fbd0a08c9d32e87c9e2f953d27fcae7298dc7121f7a1590891b1e104d1678ca4fd2309fb5"
, 16)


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


def message(tag, digest):
    """What is signed: the version is part of it, so an old signed installer cannot be passed off as a newer one."""
    return f"Convert update\n{tag}\n{digest}\n".encode()


def verify(data, signature, key=None):
    """True when `signature` is the RSA (PKCS#1 v1.5, SHA-256, exponent 65537) signature of `data`. The whole expected
    block is built and compared, so there is no padding parser to fool."""
    key = PUBLIC_KEY if key is None else key
    size = (key.bit_length() + 7) // 8
    if size < 256 or len(signature) != size:
        return False
    value = int.from_bytes(signature, "big")
    if value >= key:
        return False
    tail = bytes.fromhex("003031300d060960864801650304020105000420") + hashlib.sha256(data).digest()
    return pow(value, 65537, key).to_bytes(size, "big") == b"\x00\x01" + b"\xff" * (size - len(tail) - 2) + tail


def _get(url):
    import urllib.request

    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Convert-update-check"}), timeout=30)


def download(tag, folder):
    """The verified installer of release `tag` inside `folder`, or None (offline, no signature, wrong signature...)."""
    if parse(tag) is None:
        return None
    folder = Path(folder)
    name = f"Convert-Setup-{tag}.exe"
    part = folder / f"{name}.part"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("Convert-Setup-*"):  # one installer at a time
            old.unlink(missing_ok=True)
        url = f"{DOWNLOAD}{tag}/{name}"
        with _get(url + ".sig") as r:
            signature = r.read(1024)
        digest, size = hashlib.sha256(), 0
        with _get(url) as r, open(part, "wb") as f:
            while chunk := r.read(1 << 20):
                size += len(chunk)
                if size > MAX_SETUP:
                    raise ValueError("installer too large")
                digest.update(chunk)
                f.write(chunk)
        if not verify(message(tag, digest.hexdigest()), signature):
            raise ValueError("bad signature")
        os.replace(part, folder / name)
        return folder / name
    except Exception as e:  # any problem: nothing is run, the caller shows the release page instead
        log.warning("update not downloaded: %s: %s", type(e).__name__, e if isinstance(e, ValueError) else "")
        return None
    finally:
        try:
            part.unlink(missing_ok=True)
        except OSError:
            pass


def clean(folder):
    """Deletes installers left by an earlier update. One still in use stays until the next start."""
    for old in Path(folder).glob("Convert-Setup-*"):
        try:
            old.unlink()
        except OSError:
            pass


def safe_page(url):
    return isinstance(url, str) and PAGE_RE.fullmatch(url) is not None
