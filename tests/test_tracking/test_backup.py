import hashlib
from types import SimpleNamespace

import pytest

from services.tracking import backup
from tests.test_tracking.test_service import config


class Bucket:
    def __init__(self, name):
        self.name = name
        self.items = {}
        self.sequence = 100

    def add(self, name, data):
        self.sequence += 1
        blob = SimpleNamespace(
            name=name,
            generation=self.sequence,
            size=len(data),
            crc32c=hashlib.sha256(data).hexdigest(),
            data=data,
        )
        self.items[(name, self.sequence)] = blob
        return blob

    def get_blob(self, name):
        items = [x for (key, _), x in self.items.items() if key == name]
        return max(items, key=lambda x: x.generation) if items else None

    def blob(self, name, generation=None):
        if generation is not None:
            return self.items[(name, generation)]
        return SimpleNamespace(
            download_as_bytes=lambda: self.get_blob(name).data,
            upload_from_string=lambda data, **kw: self.add(name, data),
        )

    def copy_blob(self, source, destination, name, **kwargs):
        assert kwargs["if_source_generation_match"] == source.generation
        assert kwargs["if_generation_match"] == 0 and destination.get_blob(name) is None
        return destination.add(name, source.data)


class Client:
    def __init__(self):
        self.buckets = {}

    def bucket(self, name):
        return self.buckets.setdefault(name, Bucket(name))

    def list_blobs(self, source, **kwargs):
        assert kwargs == {"prefix": "artifacts/", "versions": True}
        return list(source.items.values())


def test_versioned_backup_restores_after_primary_bytes_are_lost():
    c = Client()
    p = config()
    source = c.bucket(p["artifact_bucket"])
    source.add("artifacts/owned/result.json", b"previous synthetic result")
    source.add("artifacts/owned/result.json", b"accepted synthetic result")
    receipt = backup.capture(p, c, database_backup_id="synthetic-backup-1")
    source.items.clear()
    destination = p | {
        "mode": "restore",
        "artifact_bucket": "qtr-jarvis-stage-mlflow-restore-abcd1234",
    }
    result = backup.restore(destination, receipt["manifest"], receipt["sha256"], c)
    assert result["restored_objects"] == 1
    assert (
        c.bucket(destination["artifact_bucket"]).get_blob("artifacts/owned/result.json").data
        == b"accepted synthetic result"
    )
    assert source.items == {}


def test_corrupt_retained_copy_never_publishes_a_complete_backup():
    c = Client()
    p = config()
    source = c.bucket(p["artifact_bucket"])
    blob = source.add("artifacts/owned/result.json", b"accepted")
    dest = c.bucket(p["backup_bucket"])
    dest.add("generations/" + blob.name + "/" + str(blob.generation), b"corrupt")
    with pytest.raises(ValueError, match="checksum"):
        backup.capture(p, c)
    assert not any(name.startswith("manifests/") for name, _ in dest.items)


def test_changed_manifest_is_rejected_before_restore_writes():
    c = Client()
    p = config()
    c.bucket(p["artifact_bucket"]).add("artifacts/owned/result.json", b"accepted")
    receipt = backup.capture(p, c)
    destination = p | {
        "mode": "restore",
        "artifact_bucket": "qtr-jarvis-stage-mlflow-restore-abcd1234",
    }
    with pytest.raises(ValueError, match="identity"):
        backup.restore(destination, receipt["manifest"], "0" * 64, c)
    assert destination["artifact_bucket"] not in c.buckets
