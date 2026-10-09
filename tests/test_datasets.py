"""Caching and download safety for the upstream datasets."""
import os

import pytest

from flight_tracker import datasets


@pytest.fixture
def cache(tmp_path):
    return str(tmp_path / "airports.dat")


def write(path, size):
    with open(path, "wb") as handle:
        handle.write(b"x" * size)


def test_a_complete_cache_is_accepted(cache):
    write(cache, datasets.AIRPORTS.min_size + 10)
    assert datasets.is_cached(datasets.AIRPORTS, cache)


def test_a_truncated_cache_is_rejected(cache):
    """An interrupted first run used to leave a stub that was trusted forever."""
    write(cache, 1000)
    assert not datasets.is_cached(datasets.AIRPORTS, cache)


def test_a_missing_cache_is_rejected(tmp_path):
    assert not datasets.is_cached(datasets.AIRPORTS, str(tmp_path / "absent.dat"))


def test_validation_does_not_depend_on_the_file_name(tmp_path):
    """The size check belongs to the dataset, not to the path's basename."""
    odd_name = str(tmp_path / "whatever.bin")
    write(odd_name, 1000)
    assert not datasets.is_cached(datasets.AIRPORTS, odd_name)
    write(odd_name, datasets.COUNTRIES.min_size + 1)
    assert datasets.is_cached(datasets.COUNTRIES, odd_name)
    assert not datasets.is_cached(datasets.AIRPORTS, odd_name)


def test_offline_mode_is_read_from_the_environment(monkeypatch):
    for value in ("1", "true", "YES"):
        monkeypatch.setenv("FLIGHT_TRACKER_OFFLINE", value)
        assert datasets.offline()
    for value in ("", "0", "no"):
        monkeypatch.setenv("FLIGHT_TRACKER_OFFLINE", value)
        assert not datasets.offline()


def test_offline_refuses_a_required_dataset_with_a_useful_message(cache, monkeypatch):
    monkeypatch.setenv("FLIGHT_TRACKER_OFFLINE", "1")
    with pytest.raises(RuntimeError) as excinfo:
        datasets.ensure(datasets.AIRPORTS, cache)
    message = str(excinfo.value)
    assert "FLIGHT_TRACKER_OFFLINE" in message
    assert datasets.AIRPORTS.url in message      # tells you what to fetch
    assert cache in message                       # and where to put it


def test_offline_skips_an_optional_dataset_quietly(tmp_path, monkeypatch):
    monkeypatch.setenv("FLIGHT_TRACKER_OFFLINE", "1")
    assert datasets.ensure(datasets.COUNTRIES,
                           str(tmp_path / "countries.geojson"),
                           required=False) is False


def test_ensure_accepts_an_existing_complete_cache(cache, monkeypatch):
    monkeypatch.setenv("FLIGHT_TRACKER_OFFLINE", "1")
    write(cache, datasets.AIRPORTS.min_size + 1)
    assert datasets.ensure(datasets.AIRPORTS, cache) is True


def test_a_short_download_is_refused_and_leaves_no_file(cache, monkeypatch):
    """A captive-portal page or truncated response must not become the cache."""
    class FakeResponse:
        def read(self):
            return b"<html>Sign in to the WiFi</html>"

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setenv("FLIGHT_TRACKER_OFFLINE", "")
    monkeypatch.setattr(datasets.urllib.request, "urlopen",
                        lambda *args, **kwargs: FakeResponse())
    with pytest.raises(OSError, match="expected at least"):
        datasets.download(datasets.AIRPORTS, cache)
    assert not os.path.exists(cache)


def test_a_failed_download_leaves_no_temp_files(cache, monkeypatch):
    monkeypatch.setenv("FLIGHT_TRACKER_OFFLINE", "")

    def boom(*args, **kwargs):
        raise OSError("network is unreachable")

    monkeypatch.setattr(datasets.urllib.request, "urlopen", boom)
    with pytest.raises(OSError):
        datasets.download(datasets.AIRPORTS, cache)
    leftovers = [n for n in os.listdir(os.path.dirname(cache))
                 if n.startswith(".download-")]
    assert leftovers == []


def test_a_good_download_is_written_atomically(cache, monkeypatch):
    payload = b"y" * (datasets.AIRPORTS.min_size + 5)

    class FakeResponse:
        def read(self):
            return payload

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setenv("FLIGHT_TRACKER_OFFLINE", "")
    monkeypatch.setattr(datasets.urllib.request, "urlopen",
                        lambda *args, **kwargs: FakeResponse())
    assert datasets.download(datasets.AIRPORTS, cache) is True
    with open(cache, "rb") as handle:
        assert handle.read() == payload
    leftovers = [n for n in os.listdir(os.path.dirname(cache))
                 if n.startswith(".download-")]
    assert leftovers == []
