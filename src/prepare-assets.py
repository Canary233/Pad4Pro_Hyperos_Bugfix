"""Recover the prebuilt Android components from the published KernelSU ZIP."""
import argparse
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
from zipfile import ZipFile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package', type=Path, nargs='?', help='已下载的模块 ZIP，省略时从 GitHub Releases 下载')
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    builder = runpy.run_path(str(here / 'build-module.py'))
    rom = builder['ROM']
    components = {
        'AnalyticsCore-OPD2409-6.33.0-restricted.apk': ('/product' + rom['ANALYTICS_APK'], rom['ANALYTICS_FIXED_SHA']),
        'MiLinkOS4Cn-OPD2409-notification.apk': ('/product' + rom['NOTIFICATION_APK'], rom['NOTIFICATION_FIXED_SHA']),
        'SecurityCoreAdd-Pencil2-banner.apk': ('/product' + rom['APK'], rom['PENCIL_FIXED_SHA']),
        'libbluetooth_jni.lhdcv5.so': ('/vendor' + rom['BT'], rom['LHDC_FIXED_SHA']),
    }
    tmp = builder['TMP']
    tmp.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=tmp) as folder:
        package = args.package
        if package is None:
            feed = json.loads((here.parent / 'update.json').read_text(encoding='utf8'))
            package = Path(folder) / 'module.zip'
            subprocess.run(['curl', '--fail', '--location', '--retry', '2', '--proto', '=https',
                            '--output', package, '--url', feed['zipUrl']], check=True)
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
