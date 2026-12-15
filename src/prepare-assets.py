"""Recover the prebuilt Android components from the published KernelSU ZIP."""
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
from zipfile import ZipFile


def main():
    here = Path(__file__).resolve().parent
    builder = runpy.run_path(str(here / 'build-module.py'))
    rom = builder['ROM']
    package = here.parent / 'downloads' / builder['OUTPUT'].name
    components = {
        'AnalyticsCore-OPD2409-6.33.0-restricted.apk': ('/product' + rom['ANALYTICS_APK'], rom['ANALYTICS_FIXED_SHA']),
        'MiLinkOS4Cn-OPD2409-notification.apk': ('/product' + rom['NOTIFICATION_APK'], rom['NOTIFICATION_FIXED_SHA']),
        'SecurityCoreAdd-Pencil2-banner.apk': ('/product' + rom['APK'], rom['PENCIL_FIXED_SHA']),
        'libbluetooth_jni.lhdcv5.so': ('/vendor' + rom['BT'], rom['LHDC_FIXED_SHA']),
    }
    tmp = builder['TMP']
    tmp.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=tmp) as folder:
        image = Path(folder) / 'apps.erofs'
        with ZipFile(package) as archive, archive.open('apps.erofs') as source, image.open('wb') as out:
            shutil.copyfileobj(source, out, 1024 * 1024)
        for name, (path, expected) in components.items():
            target = builder['ASSETS'] / name
            if target.exists():
                rom['checked_asset'](name, expected)
                continue
            data = subprocess.check_output(['dump.erofs', '--path=' + path, '--cat', image])
            if rom['digest'](data) != expected:
                raise ValueError(f'模块内的文件与构建版本不符 {path}')
            staged = Path(folder) / name
            staged.write_bytes(data)
            staged.replace(target)
            print(name)


if __name__ == '__main__':
    main()
