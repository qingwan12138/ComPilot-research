"""Environment transfer tests use a miniature filesystem, never the real host."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tarfile

import pytest


SOURCE = Path(__file__).resolve().parents[1] / "scripts/cpu_environment_bundle.py"
spec = importlib.util.spec_from_file_location("cpu_environment_bundle", SOURCE)
bundle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bundle)


def fixture_tree(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    p = source / "root/runtime/bin/python"
    p.parent.mkdir(parents=True)
    p.write_bytes(b"pinned-python")
    p.chmod(0o755)
    (source / "root/runtime/config.json").write_text('{"fixed":true}')
    return source


def packed(tmp_path):
    source = fixture_tree(tmp_path)
    out = tmp_path / "env.tar.gz"
    manifest = bundle.pack_tree(source, ["root/runtime"], ["root/runtime"], out,
                                metadata={"native_acceptance": "FAIL"})
    return source, out, manifest


def test_roundtrip_is_exact_and_repeated_restore_is_noop(tmp_path):
    source, archive, manifest = packed(tmp_path)
    target = tmp_path / "target"
    target.mkdir()
    checked = bundle.inspect_archive(archive, manifest)
    first = bundle.restore_tree(archive, checked, target)
    assert first["created_files"] == 2
    assert (target / "root/runtime/bin/python").read_bytes() == b"pinned-python"
    second = bundle.restore_tree(archive, checked, target)
    assert second["created_files"] == 0
    assert second["unchanged_files"] == 2
    assert bundle.verify_tree(target, checked) == []
    assert checked["metadata"]["native_acceptance"] == "FAIL"


def test_existing_different_file_refuses_entire_restore_without_overwriting(tmp_path):
    source, archive, manifest = packed(tmp_path)
    target = tmp_path / "target"
    conflict = target / "root/runtime/config.json"
    conflict.parent.mkdir(parents=True)
    conflict.write_text("KEEP")
    with pytest.raises(ValueError, match="conflict"):
        bundle.restore_tree(archive, bundle.inspect_archive(archive, manifest), target)
    assert conflict.read_text() == "KEEP"
    assert not (target / "root/runtime/bin/python").exists()


def test_tampered_archive_rejected_before_any_write(tmp_path):
    source, archive, manifest = packed(tmp_path)
    with archive.open("ab") as stream:
        stream.write(b"tampered")
    with pytest.raises(ValueError, match="archive SHA-256"):
        bundle.inspect_archive(archive, manifest)


def test_tampered_manifest_rejected(tmp_path):
    _, archive, manifest = packed(tmp_path)
    manifest["entries"]["root/runtime/bin/python"]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="manifest SHA-256"):
        bundle.inspect_archive(archive, manifest)


def forged_archive(tmp_path, member, *, kind=None, link=None):
    archive = tmp_path / "forged.tar.gz"
    entry = {"kind": "file", "mode": 0o644, "size": 1, "sha256": hashlib.sha256(b"x").hexdigest()}
    info = tarfile.TarInfo(member)
    info.mode = 0o644
    info.size = 1
    if kind:
        info.type = kind
        info.size = 0
        info.linkname = link or ""
        entry = {"kind": "symlink", "target": link, "mode": 0o644}
    with tarfile.open(archive, "w:gz") as stream:
        stream.addfile(info, None if kind else io.BytesIO(b"x"))
    manifest = dict(schema=bundle.SCHEMA, allowed_prefixes=["root/runtime"],
                    entries={member: entry}, metadata={}, archive_sha256=bundle.sha(archive))
    return archive, bundle.seal(manifest)


@pytest.mark.parametrize("name", ["../escape", "/etc/passwd", "root/runtime/../../escape", "root/runtime/./x", "root/runtime\\x"])
def test_archive_path_traversal_is_rejected(tmp_path, name):
    archive, manifest = forged_archive(tmp_path, name)
    with pytest.raises(ValueError, match="path|prefix"):
        bundle.inspect_archive(archive, manifest)


def test_archive_symlink_escape_is_rejected(tmp_path):
    archive, manifest = forged_archive(tmp_path, "root/runtime/link", kind=tarfile.SYMTYPE, link="/etc/shadow")
    with pytest.raises(ValueError, match="symlink|prefix"):
        bundle.inspect_archive(archive, manifest)


def test_archive_hardlink_is_rejected(tmp_path):
    archive, manifest = forged_archive(tmp_path, "root/runtime/link", kind=tarfile.LNKTYPE, link="root/runtime/python")
    manifest["entries"]["root/runtime/link"] = dict(kind="file", mode=0o644, size=0, sha256=hashlib.sha256(b"").hexdigest())
    manifest = bundle.seal(manifest)
    with pytest.raises(ValueError, match="unsupported|type"):
        bundle.inspect_archive(archive, manifest)


def test_unlisted_member_rejected_even_if_outer_archive_hash_matches(tmp_path):
    source, archive, manifest = packed(tmp_path)
    archive, forged = forged_archive(tmp_path, "root/runtime/extra")
    manifest["archive_sha256"] = bundle.sha(archive)
    manifest = bundle.seal(manifest)
    with pytest.raises(ValueError, match="inventory"):
        bundle.inspect_archive(archive, manifest)


def test_missing_input_fails_instead_of_creating_incomplete_package(tmp_path):
    source = fixture_tree(tmp_path)
    with pytest.raises(FileNotFoundError):
        bundle.pack_tree(source, ["root/missing"], ["root"], tmp_path / "missing.tar.gz", metadata={})


def test_sufficient_disk_requires_payload_plus_reserve():
    with pytest.raises(ValueError, match="space"):
        bundle.require_space(free=100, payload=90, reserve=20)
    bundle.require_space(free=120, payload=90, reserve=20)


def test_package_version_mismatch_is_not_silently_accepted():
    assert bundle.package_delta({"gcc": "11", "make": "4"}, {"gcc": "12"}) == {"gcc": "11", "make": "4"}


def test_check_reports_all_missing_runtime_imports_without_stopping_at_first():
    probe = bundle.import_probe_source(["missing_one", "json", "missing_two"])
    namespace = {}
    exec(probe, namespace)
    results = namespace["results"]
    assert results["json"]["status"] == "PASS"
    assert results["missing_one"]["status"] == results["missing_two"]["status"] == "FAIL"


def test_existing_report_is_not_overwritten(tmp_path, monkeypatch):
    report = tmp_path / "earlier.json"
    report.write_text("KEEP")
    monkeypatch.setattr(bundle, "require_host", lambda *a: {})
    assert bundle.main(["check", "--manifest", str(tmp_path / "missing.json"),
                        "--manifest-sha256", "0" * 64, "--report", str(report)]) == 1
    assert report.read_text() == "KEEP"


def test_archive_must_not_have_child_beneath_a_symlink(tmp_path):
    _, archive, manifest = packed(tmp_path)
    manifest["entries"]["root/runtime/link"] = dict(kind="symlink", mode=0o777, target="bin")
    manifest["entries"]["root/runtime/link/python"] = manifest["entries"]["root/runtime/bin/python"]
    manifest = bundle.seal(manifest)
    with pytest.raises(ValueError, match="traverses symlink"):
        bundle.inspect_archive(archive, manifest)


def test_unknown_dangling_link_cannot_use_legacy_exception(tmp_path):
    archive, manifest = forged_archive(tmp_path, "root/runtime/link", kind=tarfile.SYMTYPE, link="missing")
    manifest["entries"]["root/runtime/link"]["preserved_missing_target"] = True
    manifest = bundle.seal(manifest)
    with pytest.raises(ValueError, match="absent from inventory"):
        bundle.inspect_archive(archive, manifest)


def test_system_link_target_is_exactly_allowlisted(tmp_path):
    archive, manifest = forged_archive(tmp_path, "root/runtime/link", kind=tarfile.SYMTYPE, link="/etc/shadow")
    manifest["entries"]["root/runtime/link"]["system_target_sha256"] = "0" * 64
    manifest = bundle.seal(manifest)
    with pytest.raises(ValueError, match="prefix"):
        bundle.inspect_archive(archive, manifest)
