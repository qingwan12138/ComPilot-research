"""Read the sealed Phase 1 archive into a fresh directory for offline replay."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory

ARCHIVE_SHA256 = "63dcebde0f034ca0591b6a331e247724c0904f93221a6dc3b62c61701d0b6516"

def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

@contextmanager
def extracted_runs(archive, temp_parent=None, wanted=None):
    """Yield a run directory and its verified manifest. Never extract into the archive."""
    if digest(archive) != ARCHIVE_SHA256:
        raise ValueError("Phase 1 evidence archive digest mismatch")
    with TemporaryDirectory(dir=temp_parent, prefix="phase1-replay-") as tmp, tarfile.open(archive) as sealed:
        runs = Path(tmp)
        manifest = json.load(sealed.extractfile("phase1_manifest.json"))
        rows = {row["id"]: row for row in manifest["runs"]}
        selected = set(rows) if wanted is None else set(wanted)
        if len(rows) != 45 or not selected <= rows.keys():
            raise ValueError("Unexpected or unregistered run")
        for run_id in sorted(selected):
            row = rows[run_id]
            member = sealed.getmember(row["bundle"])
            if row["status"] != "COMPLETED" or not member.isfile():
                raise ValueError(f"Incomplete run {run_id}")
            with sealed.extractfile(member) as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != row["sha256"]:
                    raise ValueError(f"Bundle digest mismatch for {run_id}")
            with sealed.extractfile(member) as stream, tarfile.open(fileobj=stream, mode="r|gz") as bundle:
                for item in bundle:
                    name = Path(item.name)
                    if (not name.parts or name.parts[0] != run_id or ".." in name.parts
                            or not (item.isfile() or item.isdir())):
                        raise ValueError(f"Unexpected bundle member {item.name}")
                    bundle.extract(item, runs, filter="data")
        yield runs, manifest

