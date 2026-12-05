import hashlib
from pathlib import Path
import subprocess
import sys

CHECK_RELEASE = (Path(__file__).resolve().parents[1]
                 / "範例程式碼/verified_release_lab/check_release.py")
WHEEL = "release_note_lab-0.1.0-py3-none-any.whl"
SDIST = "release_note_lab-0.1.0.tar.gz"


def run_gate(dist: Path, mode: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(CHECK_RELEASE), str(dist), mode],
                          capture_output=True, text=True, timeout=10)


def test_incomplete_artifacts_leave_no_manifest_and_allow_retry(tmp_path):
    (tmp_path / SDIST).write_bytes(b"local synthetic source distribution")
    manifest = tmp_path / "SHA256SUMS"
    first = run_gate(tmp_path, "write")
    assert first.returncode != 0
    assert "Expected only the two lab artifacts" in first.stderr
    assert not manifest.exists()
    (tmp_path / WHEEL).write_bytes(b"local synthetic wheel")
    assert run_gate(tmp_path, "write").returncode == 0
    expected = "".join(
        f"{hashlib.sha256((tmp_path / name).read_bytes()).hexdigest()}  {name}\n"
        for name in (WHEEL, SDIST)
    ).encode("ascii")
    assert manifest.read_bytes() == expected
    assert run_gate(tmp_path, "verify").returncode == 0

    # Exclusive creation is still enforced even if the artifact bytes change.
    (tmp_path / WHEEL).write_bytes(b"changed local synthetic wheel")
    assert run_gate(tmp_path, "write").returncode != 0
    assert manifest.read_bytes() == expected
    assert run_gate(tmp_path, "verify").returncode != 0
