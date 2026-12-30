"""One-time download + on-disk caching of the upstream datasets.

Downloads land in a temp file next to the target and are moved into place with
os.replace only once complete. The old code wrote urlretrieve output straight
to the final path, so an interrupted first run left a truncated airports.dat
that os.path.exists happily accepted on every later start.

A truncated airports.dat is still valid CSV, so size is the only cheap sanity
check available. Each dataset carries its own expected minimum, rather than
the check being looked up from the file's name -- a cache file is only as
trustworthy as the dataset it is supposed to hold, not as its basename.
"""
import contextlib
import os
import tempfile
import urllib.request
from dataclasses import dataclass


@dataclass(frozen=True)
class Dataset:
    name: str
    url: str
    min_size: int


AIRPORTS = Dataset(
    name="airports.dat",
    url=("https://raw.githubusercontent.com/jpatokal/openflights/"
         "master/data/airports.dat"),
    min_size=500_000,        # the real file is about 1.1 MB
)

COUNTRIES = Dataset(
    name="countries.geojson",
    url=("https://raw.githubusercontent.com/vasturiano/globe.gl/"
         "master/example/datasets/ne_110m_admin_0_countries.geojson"),
    min_size=100_000,        # the real file is about 490 KB
)


def offline():
    """True when downloads are disabled by FLIGHT_TRACKER_OFFLINE.

    Set it to run strictly from the on-disk caches -- useful in CI, and for
    confirming the app really does start without a network.
    """
    return os.environ.get("FLIGHT_TRACKER_OFFLINE", "").lower() in (
        "1", "true", "yes")


def is_cached(dataset, path):
    """True if path holds a plausibly complete copy of dataset."""
    try:
        return os.path.getsize(path) >= dataset.min_size
    except OSError:
        return False


def download(dataset, path, timeout=60):
    """Fetch dataset to path atomically. Returns True on success."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".download-")
    os.close(fd)
    try:
        # dataset.url is one of the constants above, never user input.
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        with urllib.request.urlopen(dataset.url, timeout=timeout) as response:
            data = response.read()
        if len(data) < dataset.min_size:
            raise OSError(f"downloaded {len(data)} bytes, expected at least "
                          f"{dataset.min_size}")
        with open(tmp, "wb") as handle:
            handle.write(data)
        os.replace(tmp, path)
        return True
    finally:
        if os.path.exists(tmp):
            with contextlib.suppress(OSError):
                os.unlink(tmp)


def ensure(dataset, path, required=True):
    """Make sure path holds dataset, downloading it once if not.

    Returns True if the file is usable. Raises RuntimeError when a required
    dataset can be neither read nor fetched.
    """
    if is_cached(dataset, path):
        return True
    if offline():
        if required:
            raise RuntimeError(
                f"FLIGHT_TRACKER_OFFLINE is set and '{path}' is missing or "
                f"incomplete. Unset it, or fetch {dataset.url} manually."
            )
        return False
    try:
        print(f"Downloading {dataset.name} (one-time setup)...")
        return download(dataset, path)
    except Exception as exc:
        if required:
            raise RuntimeError(
                f"Could not download {dataset.url} and no usable local cache "
                f"was found at '{path}': {exc}"
            ) from exc
        print(f"Optional dataset unavailable ({dataset.name}): {exc}")
        return False
