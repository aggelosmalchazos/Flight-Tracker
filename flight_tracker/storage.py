"""Reading and writing flight_history.json.

Three problems with how this used to work:

* `save_history` truncated and rewrote the only copy of the data in place, so
  a crash mid-write lost everything and there was no backup.
* Two open tabs each read the whole list, appended, and wrote it back, so the
  second save silently dropped the first tab's new flight.
* Derived fields were stored, so correcting the continent logic needed a
  migration pass over every record.

Writes now go to a temp file in the same directory and are moved into place
with os.replace, which is atomic on POSIX and Windows. Each write first rotates
the previous contents into a backup. Mutating callers can pass the version
token they last read; a mismatch raises ConcurrentModification instead of
overwriting someone else's change.
"""
import contextlib
import hashlib
import json
import os
import shutil
import tempfile

from .flights import INPUT_FIELDS, normalize_cabin, normalize_flight_no

#: How many rotated backups to keep.
BACKUP_COUNT = 5

#: Old field names -> current ones.
_RENAMES = {"reg": "registration"}

#: Fields the old schema stored that are now derived on read.
_DERIVED_LEGACY = (
    "distance", "distance_km", "label", "dep_name", "dest_name",
    "dep_country", "dest_country", "dep_continent", "dest_continent",
)


class ConcurrentModification(Exception):
    """The file changed since the caller last read it."""


class Store:
    def __init__(self, path):
        self.path = path

    # --- versioning ------------------------------------------------------

    def version(self):
        """Opaque token identifying the current file contents."""
        try:
            stat = os.stat(self.path)
        except OSError:
            return "empty"
        return hashlib.sha256(
            f"{stat.st_mtime_ns}:{stat.st_size}".encode()).hexdigest()[:16]

    # --- reading ---------------------------------------------------------

    def load(self):
        """Return stored input records. Never raises on a corrupt file."""
        if not os.path.exists(self.path):
            return []
        try:
            with open(self.path, encoding="utf-8") as handle:
                raw = json.load(handle)
        except (json.JSONDecodeError, OSError) as exc:
            # Keep the unreadable file so it can be recovered by hand rather
            # than being overwritten by the next save.
            broken = f"{self.path}.corrupt"
            with contextlib.suppress(OSError):
                shutil.copy2(self.path, broken)
                print(f"Could not parse {self.path} ({exc}); a copy is at {broken}")
            return []
        if not isinstance(raw, list):
            raw = raw.get("flights", []) if isinstance(raw, dict) else []
        return [migrate_record(record) for record in raw
                if isinstance(record, dict)]

    # --- writing ---------------------------------------------------------

    def save(self, records, expected_version=None):
        """Atomically replace the file. Returns the new version token."""
        if expected_version is not None and expected_version != self.version():
            raise ConcurrentModification(
                "flight_history.json changed in another tab or editor since "
                "this page loaded it. Reload to pick up those changes."
            )
        payload = [{key: record.get(key) for key in INPUT_FIELDS
                    if record.get(key) not in (None, "")
                    or key in ("id", "date", "dep_iata", "dest_iata")}
                   | {key: value for key, value in record.items()
                      if key.endswith("_override")}
                   for record in records]

        directory = os.path.dirname(os.path.abspath(self.path)) or "."
        os.makedirs(directory, exist_ok=True)
        self._rotate_backups()

        fd, tmp = tempfile.mkstemp(dir=directory, prefix=".flight_history-",
                                   suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2, ensure_ascii=False)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                with contextlib.suppress(OSError):
                    os.unlink(tmp)
        return self.version()

    def _rotate_backups(self):
        """Shift history.json -> .bak.1 -> .bak.2 ... dropping the oldest."""
        if not os.path.exists(self.path):
            return
        oldest = f"{self.path}.bak.{BACKUP_COUNT}"
        if os.path.exists(oldest):
            with contextlib.suppress(OSError):
                os.unlink(oldest)
        for index in range(BACKUP_COUNT - 1, 0, -1):
            source = f"{self.path}.bak.{index}"
            if os.path.exists(source):
                with contextlib.suppress(OSError):
                    os.replace(source, f"{self.path}.bak.{index + 1}")
        with contextlib.suppress(OSError):
            shutil.copy2(self.path, f"{self.path}.bak.1")


def migrate_record(record):
    """Bring any historical record shape up to the current input schema."""
    record = dict(record)
    for old, new in _RENAMES.items():
        if old in record and not record.get(new):
            record[new] = record.pop(old)

    # If the airport code is gone but the old record carried coordinates,
    # freeze them so the flight stays on the globe.
    for side, lat_key, lng_key in (("dep", "startLat", "startLng"),
                                   ("dest", "endLat", "endLng")):
        if record.get(lat_key) is not None and not record.get(f"{side}_iata"):
            record[f"{side}_lat_override"] = record[lat_key]
            record[f"{side}_lng_override"] = record[lng_key]

    for key in _DERIVED_LEGACY + ("startLat", "startLng", "endLat", "endLng"):
        record.pop(key, None)

    # Normalise the same fields the add/edit path normalises, so history
    # written by an older version groups correctly too. Without this, the
    # stored "A3 682 " stayed a different key from "A3682" forever.
    if record.get("flight_no"):
        record["flight_no"] = normalize_flight_no(record["flight_no"])
    if record.get("seat"):
        record["seat"] = str(record["seat"]).strip().upper()
    if record.get("registration"):
        record["registration"] = str(record["registration"]).strip().upper()
    if record.get("cabin"):
        record["cabin"] = normalize_cabin(record["cabin"])
    if record.get("booking_class"):
        record["booking_class"] = str(record["booking_class"]).strip().upper()[:2]
    if record.get("purpose"):
        record["purpose"] = str(record["purpose"]).strip().lower()
    if record.get("registration") in ("-", "N/A", "UNKNOWN"):
        record["registration"] = ""
    record.setdefault("status", "completed")

    keep = set(INPUT_FIELDS)
    return {key: value for key, value in record.items()
            if key in keep or key.endswith("_override")}
