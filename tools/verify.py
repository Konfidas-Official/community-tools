"""Verify the public skill against the approved v1.3.2 archive."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

root = Path(__file__).resolve().parents[1]
archive = root / "kcct-share-v1.3.2.zip"
digest = sha256(archive.read_bytes()).hexdigest()
if digest != "e70c4f60e1d028978d0676a43e55f8f7672d40feac43205c1f5f82cc8e988585":
    raise SystemExit("Unexpected v1.3.2 archive digest")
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
