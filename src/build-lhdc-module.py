#!/usr/bin/env python3
"""Build the standalone KernelSU LHDC v5 software codec module."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SRC = HERE / 'LHDC模块'
ASSETS = HERE / '补丁素材'
ASSET = ASSETS / 'libbluetooth_jni.lhdcv5.so'
FIXED_SHA = '761f17af835a42cfb4ecd1c830d3d671bec3cfa29e580a887e08b602c08054e3'


def read_props():
    data = (SRC / 'module.prop').read_text(encoding='utf8').strip().splitlines()
    return dict(line.split('=', 1) for line in data if line and not line.startswith('#'))


def build():
    props = read_props()
    version = props['version']
    version_code = int(props['versionCode'])
    if hashlib.sha256(ASSET.read_bytes()).hexdigest() != FIXED_SHA:
        raise ValueError('LHDC 资产 SHA-256 不匹配')
    files = {
        'module.prop': (SRC / 'module.prop').read_bytes(),
        'customize.sh': (SRC / 'customize.sh').read_bytes(),
        'early.sh': (SRC / 'early.sh').read_bytes(),
        'post-fs-data.sh': (SRC / 'post-fs-data.sh').read_bytes(),
        'action.sh': (SRC / 'action.sh').read_bytes(),
        'skip_mount': b'',
        'payload/vendor/btfix/libbluetooth_jni.so': ASSET.read_bytes(),
    }
    output = ROOT / f'Canary233-OPD2409-LHDC-{version}.zip'
    with ZipFile(output, 'w') as archive:
        for name, data in sorted(files.items()):
            info = ZipInfo(name, (2026, 12, 15, 0, 0, 0))
            info.external_attr = (0o100755 if name.endswith('.sh') else 0o100644) << 16
            archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=6)
    with ZipFile(output) as archive:
        if archive.namelist() != sorted(files) or any(archive.read(name) != data for name, data in files.items()):
            raise ValueError('LHDC ZIP 回读校验失败')
    feed = {
        'version': version,
        'versionCode': version_code,
        'zipUrl': f'https://github.com/Canary233/Pad4Pro_Hyperos_Bugfix/releases/download/lhdc-{version}/{output.name}',
        'changelog': 'https://raw.githubusercontent.com/Canary233/Pad4Pro_Hyperos_Bugfix/main/lhdc-changelog.md',
    }
    (ROOT / 'lhdc-update.json').write_text(json.dumps(feed, indent=2) + '\n', encoding='utf8')
    print(output.name, output.stat().st_size, hashlib.sha256(output.read_bytes()).hexdigest())
    print(json.dumps(feed, ensure_ascii=False))


if __name__ == '__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    build()
