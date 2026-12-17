"""Builds the zip of each add-on at the root of the repository, from its folder (Z-Export/ -> Z-Export.zip).

The zip contains the files of the folder (.py, .blend, _Readme.md...), without sub-folders, backups (.blend1)
or __pycache__. It is the file to install in Blender (Edit > Preferences > Add-ons > Install from Disk)
and the one people download on GitHub.
A zip is rewritten only when one of its files changed.

Usage (in this folder):  python make_zips.py            all the add-ons
                         python make_zips.py Z-Export   only this one
"""
import pathlib
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent
SKIP_SUFFIXES = {".blend1", ".pyc", ".zip"}


def files_of(folder):
    return sorted(f for f in folder.iterdir() if f.is_file() and f.suffix not in SKIP_SUFFIXES)


def same_content(zip_path, files):
    if not zip_path.exists():
        return False
    with zipfile.ZipFile(zip_path) as z:
        if sorted(z.namelist()) != sorted(f.name for f in files):
            return False
        return all(z.read(f.name) == f.read_bytes() for f in files)


def main():
    wanted = set(sys.argv[1:])
    for folder in sorted(p for p in ROOT.iterdir() if p.is_dir() and p.name.startswith("Z-")):
        if wanted and folder.name not in wanted:
            continue
        files = files_of(folder)
        if not any(f.suffix == ".py" for f in files):
            print(f"{folder.name}: pas de .py, zip non fait")
            continue
        target = ROOT / f"{folder.name}.zip"
        if same_content(target, files):
            print(f"{folder.name}.zip : inchangé")
            continue
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            for f in files:
                z.write(f, f.name)
        print(f"{folder.name}.zip : refait ({', '.join(f.name for f in files)})")


if __name__ == "__main__":
    main()
