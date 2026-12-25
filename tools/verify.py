"""Verify the public skill against the approved v1.3 archive."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

root = Path(__file__).resolve().parents[1]
archive = root / "kcct-share-v1.3.zip"
digest = sha256(archive.read_bytes()).hexdigest()
if digest != "8feaccade48064d353bba604f0c44bde4970b40f032c431e9802ec7bc78dae0d":
    raise SystemExit("Unexpected v1.3 archive digest")
if (root / "SHA256SUMS.txt").read_text().split() != [digest, archive.name]:
    raise SystemExit("Checksum file differs")
files = {p.relative_to(root).as_posix(): p for p in (root / "kcct-share").rglob("*") if p.is_file()}
with ZipFile(archive) as z:
    if set(z.namelist()) != files.keys():
        raise SystemExit("Archive and directory file lists differ")
    for name, path in files.items():
        if path.is_symlink() or path.read_bytes() != z.read(name):
            raise SystemExit(f"Unexpected contents: {name}")
print(f"Verified archive and {len(files)} files")
