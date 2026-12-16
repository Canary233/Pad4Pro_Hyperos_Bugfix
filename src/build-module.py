#!/usr/bin/env python3
"""Build a KernelSU ZIP from the verified v4 ROM patch plan, without repacking images."""
import argparse
import io
import json
from pathlib import Path
import re
import runpy
import subprocess
import tarfile
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
ROM = runpy.run_path(str(HERE / 'patch-rom.py'))
ASSETS = ROM['ASSETS']
TMP = ROM['WORKSPACE_TMP']
MODULE_PROP = (HERE / 'KernelSU模块/module.prop').read_text(encoding='utf8').rstrip() + '\n'
PROPS = dict(line.split('=', 1) for line in MODULE_PROP.splitlines() if line and not line.startswith('#'))
VERSION = PROPS['version']
if not re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+', VERSION):
    raise ValueError('模块版本格式应为 v主版本.次版本.修订号')
OUTPUT = HERE.parent / f'Canary233-OPD2409-KSU-{VERSION}.zip'
FIRMWARE = '/odm/firmware/wireless_pen/{}/cps8601_firmware.bin'
GUARD = '/vendor/bin/thermal_guard.sh'


def update_metadata():
    feed = PROPS['updateJson']
    suffix = '/main/update.json'
    if not feed.startswith('https://raw.githubusercontent.com/') or not feed.endswith(suffix):
        raise ValueError('updateJson 应指向 GitHub 主分支的 update.json')
    # Pin both links to a tag so a cached feed still fetches the matching release.
    raw = feed.removesuffix(suffix)
    repo = raw.removeprefix('https://raw.githubusercontent.com/')
    return {
        'version': VERSION,
        'versionCode': int(PROPS['versionCode']),
        'zipUrl': f'https://github.com/{repo}/releases/download/{VERSION}/{OUTPUT.name}',
        'changelog': f'{raw}/{VERSION}/changelog.md',
    }


def pen_service(data):
    # Share the panel monitor's timer. No extra wakeup alarm or polling process.
    edits = {
        b'oppo_pencil_ble': b'opd2409_ble',
        b'oppo_pencil_dock': b'opd2409_dock',
        b'setprop sys.oppo_pencil.address': b'setprop "$PEN_ICON_PROPERTY"',
        b'while :; do\n    if ! read -r panel_state': (
            (ASSETS / 'wifi-idle.sh').read_bytes()
            + b'\n' + (ASSETS / 'audio-idle.sh').read_bytes()
            + b'\nwhile :; do\n    sync_wifi_idle_delay\n    if ! read -r panel_state'),
        b'        refresh_pencil_state Off\n': (
            b'        refresh_pencil_state Off\n        adsp_tick "$panel_state"\n'),
        b'    note_check_at=0\n    if [ -n "$event_reader" ]': (
            b'    adsp_tick On\n    note_check_at=0\n    if [ -n "$event_reader" ]'),
    }
    for before, after in edits.items():
        if before not in data:
            raise ValueError(f'笔服务入口已改变 {before!r}')
        data = data.replace(before, after)
    return data


def build_app_image(work, assets):
    """Give the apps and Bluetooth a read-only filesystem with their Android labels."""
    archive = work / 'apps.tar'
    output = work / 'apps.erofs'
    directories = {str(parent) for key in assets for parent in Path(key).parents}
    with tarfile.open(archive, 'w', format=tarfile.PAX_FORMAT) as tar:
        for key in sorted(directories | assets.keys()):
            entry = tarfile.TarInfo(key.lstrip('/') or '.')
            label = 'system_lib_file' if key.startswith('/vendor/btfix') else 'system_file'
            entry.pax_headers['SCHILY.xattr.security.selinux'] = f'u:object_r:{label}:s0' + chr(0)
            if key in directories:
                entry.type = tarfile.DIRTYPE
                entry.mode = 0o755
                tar.addfile(entry)
            else:
                entry.size = len(assets[key])
                entry.mode = 0o644
                tar.addfile(entry, io.BytesIO(assets[key]))
    subprocess.run(['mkfs.erofs', '--tar=f', '-T1797336000',
                    '-U30401670-8186-476d-9e4c-30043dc7347b', output, archive], check=True)
    for key, data in assets.items():
        if subprocess.check_output(['dump.erofs', '--path=' + key, '--cat', output]) != data:
            raise ValueError(f'只读模块文件回读失败 {key}')
    return output.read_bytes()


def collect(image, work):
    changes, removed = ROM['plan_patches'](image, ROM['PATCHES'])
    updates = {f'/{part}{path}': data for part, paths in changes.items()
               for path, data in paths.items()}
    apps = ('AnalyticsCore', 'SecurityCoreAdd', 'MiLinkOS4Cn')
    expected_oat = {f'/app/{app}/oat/arm64/{app}.{ext}' for app in apps[:2]
                    for ext in ('odex', 'vdex')}
    if dict(removed) != {'product': expected_oat}:
        raise ValueError('原包预编译文件列表已变化')
    mounted = {f'/product/app/{app}/{app}.apk' for app in apps}
    mounted.update(f'/vendor/etc/seccomp_policy/{name}.policy' for name in ROM['QTI_SEEK_POLICIES'])
    mounted.update([GUARD, FIRMWARE.format(24924), '/vendor' + ROM['BT'],
                    '/vendor' + ROM['MEDIA_VOLUME_TABLE'], '/vendor' + ROM['MEDIA_VOLUME_POLICY']])
    # RC changes are handled at runtime. No full policy files are loaded by the module.
    runtime = {'/system_ext' + path for path in ROM['PENCIL_FILES']}
    runtime.update('/system_ext/etc/selinux/' + name for name in ROM['PENCIL_POLICY'])
    runtime.update('/system_ext/etc/init/' + name + '.rc' for name in (
        'opd2409-market-name', 'opd2409-about-model',
        'opd2409-media-volume', 'opd2409-wifi-factory-mac', 'init.milletmonitor', 'init.launch_boost'))
    runtime.add('/vendor/etc/selinux/vendor_sepolicy.cil')
    image_only = {'/vendor/etc/init/hw/init.qcom.rc', '/vendor/etc/init/hw/init.qti.ufs.rc'}
    difference = updates.keys() ^ (mounted | runtime | image_only)
    if difference:
        raise ValueError(f'需要 v4 原包或重新适配差异 {sorted(difference)}')

    active = {path: updates[path] for path in mounted}
    active[FIRMWARE.format(24926)] = image.cat('odm', FIRMWARE.format(24926).removeprefix('/odm'))
    active[GUARD] = (ASSETS / 'thermal_guard.sh').read_bytes()
    apps = {path: data for path, data in active.items()
            if path.startswith(('/product/app/', '/vendor/btfix/'))}
    files = {'payload' + path: data for path, data in active.items() if path not in apps}
    files['apps.erofs'] = build_app_image(work, apps)
    files['skip_mount'] = b''
    for name in ROM['PENCIL_FILES'].values():
        if name.endswith('.rc'):
            continue
        data = updates['/system_ext/etc/oppo-pencil/' + name]
        if name == 'service.sh':
            data = pen_service(data)
        if name.endswith('.sh'):
            data = data.replace(b'/system_ext/etc/oppo-pencil/', b'/dev/opd2409_pen/')
        files['pen/' + name] = data
    files['module.prop'] = MODULE_PROP.encode('utf8')
    for name in ('customize.sh', 'action.sh', 'early.sh', 'start.sh',
                 'post-fs-data.sh', 'boot-completed.sh', 'initrc/opd2409.rc'):
        files[name] = (HERE / 'KernelSU模块' / name).read_text(encoding='utf8').rstrip().encode() + b'\n'
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='作者 v4 ZIP 或含 images/super.img 的目录')
    args = parser.parse_args()
    metadata = update_metadata()
    TMP.mkdir(exist_ok=True)
    tempfile.tempdir = str(TMP)
    with tempfile.TemporaryDirectory(dir=TMP) as folder:
        work = Path(folder)
        path = ROM['materialize'](args.source.resolve(strict=True), work / 'rom', True)
        files = collect(ROM['SuperImage'](path), work)
        output = work / OUTPUT.name
        with ZipFile(output, 'w') as archive:
            for name, data in sorted(files.items()):
                info = ZipInfo(name, (2026, 12, 15, 0, 0, 0))
                info.external_attr = (0o100755 if name.endswith('.sh') else 0o100644) << 16
                archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=6)
        with ZipFile(output) as archive:
            if archive.namelist() != sorted(files) or any(archive.read(k) != v for k, v in files.items()):
                raise ValueError('ZIP 回读校验失败')
        feed = work / 'update.json'
        feed.write_text(json.dumps(metadata, indent=2) + '\n', encoding='utf8')
        output.replace(OUTPUT)
        feed.replace(OUTPUT.parent / feed.name)
        print(len(files), 'files', OUTPUT.name, feed.name)


if __name__ == '__main__':
    main()
