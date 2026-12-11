"""Finish a Windows build by collecting notices and archiving its onedir folder."""
from pathlib import Path
from importlib import metadata
import hashlib
import shutil
import subprocess
import sys
import zipfile

BASE = Path(__file__).resolve().parent
PACKAGES = ('Pillow', 'numpy', 'opencv-python-headless', 'fonttools', 'tkinterdnd2', 'pyinstaller')


def collect(dist):
    notices = dist / 'licenses'
    shutil.copytree(BASE / 'licenses', notices, dirs_exist_ok=True)
    shutil.copy2(BASE / 'THIRD_PARTY.md', dist)
    versions = ['Python ' + sys.version]
    for package in PACKAGES:
        wheel = metadata.distribution(package)
        versions.append(f'{package} {wheel.version}')
        for file in wheel.files or ():
            if '..' in file.parts:
                continue
            if not any(word in file.name.lower() for word in ('license', 'licence', 'copying', 'notice', 'copyright')):
                continue
            src = Path(wheel.locate_file(file))
            if src.is_file():
                target = notices / package / file
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, target)
    python_home = Path(sys.base_prefix)
    shutil.copy2(python_home / 'LICENSE.txt', notices / 'Python-LICENSE.txt')
    for source in (python_home / 'tcl').rglob('license*'):
        if source.is_file():
            target = notices / source.relative_to(python_home)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    for name in ('ffmpeg', 'ffprobe', 'ffplay'):
        exe = dist / 'ffmpeg' / (name + '.exe')
        with exe.open('rb') as stream:
            versions.append(f'{exe.name} SHA-256 {hashlib.file_digest(stream,"sha256").hexdigest()}')
        result = subprocess.run([str(exe), '-version'], capture_output=True, check=True)
        versions.append((result.stdout + result.stderr).decode('utf-8', 'replace'))
    (notices / 'build-versions.txt').write_text('\n'.join(versions), encoding='utf-8')


def main():
    dist = BASE / 'dist' / 'Picalmo'
    collect(dist)
    output = dist.parent / 'Picalmo-v2.2.37-Windows.zip'
    temp = output.with_suffix('.tmp')
    try:
        with zipfile.ZipFile(temp, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for item in sorted(dist.rglob('*')):
                archive.write(item, item.relative_to(dist.parent))
        temp.replace(output)
    finally:
        temp.unlink(missing_ok=True)
    print(output)


if __name__ == '__main__':
    main()
