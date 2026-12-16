#!/usr/bin/env python3
"""Build a patched HyperOS 4 port package on WSL/Linux."""

import argparse
from collections import defaultdict
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
WORKSPACE_TMP = HERE.parent / '.tmp'
ASSETS = HERE / '补丁素材'
PATCHES = ('lhdc', 'pencil', 'wifi-mac',
           'iorap', 'qti-debug', 'about-model', 'analytics-timeout',
           'notification', 'media-volume', 'standby', 'wifi-runtime-pm')
QTI_SEEK_POLICIES = {
    'qesdksec': '75a2eac23f4475e6da6bcd7c1e6dadc867f43b43331a8d0d6d8d25164299a206',
    'qsap_qapeservice': '59053f383d0d5bbedd4945bf31c381b2f6b9da21ac6b946e1fa0f8a0a90e2a00',
    'syshealthmon': 'ba59ffcc5a421c01c099cb93b25d89a0e39abb8f96132c3ead60365e11bfcae1',
}
SUPER = Path('images/super.img')
OUTPUT_NAME = re.compile(r'OPD2409-HyperOS4(?:\.\d+)*-.+')
OUTPUT_RECORD = '.opd2409-patch-rom'
OUTPUT_ID = b'OPD2409 patch-rom.py\n'
APK = '/app/SecurityCoreAdd/SecurityCoreAdd.apk'
ANALYTICS_APK = '/app/AnalyticsCore/AnalyticsCore.apk'
ANALYTICS_FIXED_SHA = '1f94e12419add3bf76de836c736e7ee11e9731dd201312a19c0630705620618d'
ANALYTICS_INPUT_SHAS = {
    'bd695cdb057b697ea79ba6e98c57c124efe347167bc0f8a6f02099c1096631b2',  # Original 6.31.0
    '0122f67c918a1d9cd247cae5bd5b7040fc1feb81007414714c9d522ba70c8227',  # Patched 6.31.0
    'a3656199f013e2f68bc20022f941122a13ce99e33c5df1cef054c9267189d73f',  # Original 6.33.0
    'b5b283f17da40c86277771baae0ab7380fa64b544196655a900244fb10d57695',  # Patched 6.33.0 before update restriction
}
NOTIFICATION_APK = '/app/MiLinkOS4Cn/MiLinkOS4Cn.apk'
NOTIFICATION_INPUT_SHA = 'ec1f0f9ee49adb32a907060eae52d05753c5c8ab4d1d5eabb2adb9435c2aef3f'
NOTIFICATION_FIXED_SHA = '4fdbae2a0aac57772dbd83a8bcb20511fa3e7dbcf3425c031a32a1b8e29e4d96'
PENCIL_FIXED_SHA = 'e058e498cac6f137243ae101b458f90e2db88680145d33abf09e1b7bbc3eec16'
PENCIL_INPUT_SHAS = {
    '529bb84e274c5772169c3af7f82bbc913ab29e29d1e400ad0fe8f863066b6aea',  # Original
    '7ff95604b34c9d7801c5349855d4f63b7862673cec5873ee982acf5651dd5f28',  # Connected banner
}
BT = '/btfix/libbluetooth_jni.so'
LHDC_FIXED_SHA = '761f17af835a42cfb4ecd1c830d3d671bec3cfa29e580a887e08b602c08054e3'
LHDC_INPUT_SHAS = {
    '7a7820d581a73e6de23ab8db5907bd11d2f7ac477f588e58eb0f34483cae42c0',
    '30f70d74a1f3760da3720c16a744b9a9fb79889914337daeaf7f6153e2254458',
    'b2a49a3133d2fa9c11b1cb49e47c845f0692de3904f516e9841a536e566964a6',
    'f8936f1d1d0f47765bcd5b3767a4547ba1a09d7af76b0276fd3f5408bbef8535',
}
LHDC_CDSP_FILES = {
    '/bin/opd2409-lhdcv5-cdspd': {
        'c34130f824e016db894f93d65a4adbf421d905c656ddd13f891112a1cbb64211',
        'e825cfdcda5a441970c1ecac0afd92c5e02f2ebda5c988e1ec89c54fea3d8c13',
    },
    '/lib/rfsa/adsp/liblhdcv5_dsp_skel.so': {
        'd8bc5efd5d9f4ea36a5fe017b103b85471efc07c204bb40665d69ba0e1a9a1c0',
        '10cd5c39bf1c54dc0f77f472def4853a9caa19d04712bc1ffe1fd374b7cf69df',
    },
    '/etc/init/opd2409-lhdcv5-cdspd.rc': {
        '2ecc716bca536941a44c77bc082bda65863a98f8d464fad75503090805958c3e',
    },
}
LHDC_SINK_HOOK = '/lib64/liblhdcv5-sink-hook.so'
LHDC_SINK_HOOK_SHAS = {
    '68d7b6375902c0edb782155ad6d85c9a7353976102a2769c4f87d6ac8f67beb5',
    'e9f64950b2e600391cfc04c97bc7c845455569ce08dbe13b3db0a5ebb994434a',
}
LHDC_SINK_PROPERTY = b'bluetooth.profile.a2dp.sink.enabled='
LHDC_VENDOR_CONTEXTS = '/etc/selinux/vendor_file_contexts'
LHDC_VENDOR_CONTEXT_LINES = (
    b'/vendor/bin/opd2409-lhdcv5-cdspd u:object_r:vendor_cdsprpcd_exec:s0',
    b'/vendor/lib/rfsa/adsp/liblhdcv5_dsp_skel\\.so u:object_r:adsprpcd_file:s0',
)
LHDC_SYSTEM_EXT_POLICY = '/etc/selinux/system_ext_sepolicy.cil'
LHDC_SYSTEM_EXT_POLICY_APPEND = (
    b'(allow bluetooth_202404 vendor_cdsprpcd (unix_stream_socket (connectto)))\n'
)
SYSTEM_LABEL = b'u:object_r:system_file:s0'
VENDOR_LABEL = b'u:object_r:vendor_file:s0'
PEN_FIRMWARE = '/firmware/wireless_pen/{project}/cps8601_firmware.bin'
PEN_FIRMWARE_SHA = '33a4ab21db5e92af7f144fecf3d86f64137079d22e4890902d6da24dd6aa1ee4'
SEP = '/etc/selinux/'
PENCIL_POLICY = ('system_ext_sepolicy.cil', 'system_ext_file_contexts', 'system_ext_property_contexts')
PENCIL_FILES = {'/etc/init/oppo-pencil.rc': 'oppo-pencil.rc', **{
    f'/etc/oppo-pencil/{name}': name
    for name in ('pencil-bond.jar', 'pencil-bond-battery.jar', 'service.sh', 'ble.sh', 'dock.sh')
}}
PENCIL_PREVIOUS_FILES = {
    'oppo-pencil.rc': {
        '5eaf41ac6ab9f263a4b5914d0ea06a5b79ebc630516f9658ca95f8008fb41700',
        '0392e94312421dfe79c128f6bd4afe0c8a8e0dcb291b2b48dc04a4267e019c3b',
    },
    'service.sh': {
        'cfdf4cba97329c5fd8e1259aab75640bae201fabb9e69d3e6ec737fde40ba53e',  # v19
        '28b0b6879d5e0261664e44a2da435b0daf568417d5c9b7cd2d752bca17be8ba5',  # Before deferred dock notice
        'f244b5ab01403d22e5a4e475edb7aadcb8cb34bd704008dc51cab5e303df9f3a',  # Before button support
        '4feed0bafdad6a7c2cc0631c5be1ae865545b7371ed23cd7224f1ef73822d0c0',  # Before Live Updates
        '3d6378c22af9a5dc265a18c6d5e8efcf04e808a653e417e327120bdbecaf20ab',  # Live Updates version
        '5e72e729ed7f07b96353ae6a4e0113bba8880ab4c97f31e6bdba52aa8c5951f7',  # First official dock prompt
    },
    'dock.sh': {
        'aa448eb867412ed8e894ddf0a3a77cd01c3880679cfb1599b4d4e81552adc54b',  # v23
        '91069ceac947923a053ccd159780b1910d3fb46a69ee92eb209b1842e758d3b1',  # Before dock read retry
        'ff9baf51c881467538e674baa28421b1c5a530a647baafaf8eb76d955b85bfe7',
        'f3e56aa17eb0216dffa7429ab39b67cddb6fd705640dba841fde8ddd0bedcb17',  # First responsive dock script
    },
    'pencil-bond-battery.jar': {
        '70efde6b2aff0c6f7158a8901dd764cebae9323e04ba36229c97cba33d673532',
        '923287be1bedde9ba3d87f107bbca38051c1439a81587ef80e7c8c2813f9fb15',  # v23
    },
}
PENCIL_BATTERY_JAR_SHA = 'b9f510aadc79ee951368b0f8899385286bcf78497f6119e68f085a62433aa18d'
PENCIL_DOCK_PROPERTY = b'ctl.start$oppo_pencil_dock u:object_r:oppo_pencil_ctl_prop:s0 exact string\n'
PENCIL_VERSION = b'OS4.0.6.0.XPYCNXM'
PENCIL_POLICY_BASE = (
    '63491bd82a2c64e006f169d923e56b9511a99b04fc80b113830a3ff604bbeb51',
    '50c6339fa86c3192e86d6091df1a2a56b9886d420ac0142ef33eaf99a3c98dd8',
    'dda37316c4f91d691a62c7ef3e5adb9638d68ad417793f7c42123cf55411ea7c',
)
LEGACY_DISPLAY_RC_SHA = '3d371235eeab6e1dcb445c953e43483bdb7819b194c752e0c9c47787aa8e1378'
WIFI_PM_NODE = (b'/devices/platform/soc/1c00000.pcie/pci0000:00/0000:00:00.0/'
                b'0000:01:00.0/power/autosuspend_delay_ms')
V21_WIFI_CONTEXT = (b'\n(genfscon sysfs "' + WIFI_PM_NODE + b'" (u object_r sysfs_power ((s0) (s0))))\n')
V21_WIFI_RC = (b'on property:ro.boot.prjname=24924 && property:sys.boot_completed=1 && '
              b'property:wlan.driver.status=ok && property:wifi.active.interface=wlan0\n'
              b'    write /sys' + WIFI_PM_NODE + b' 200\n')
WIFI_IDLE_POLICY = (
    b'\n(type vendor_sysfs_opd2409_wifi_idle)\n'
    b'(roletype object_r vendor_sysfs_opd2409_wifi_idle)\n'
    b'(typeattributeset fs_type (vendor_sysfs_opd2409_wifi_idle))\n'
    b'(typeattributeset sysfs_type (vendor_sysfs_opd2409_wifi_idle))\n'
    b'(genfscon sysfs "' + WIFI_PM_NODE + b'" (u object_r vendor_sysfs_opd2409_wifi_idle ((s0) (s0))))\n'
    b'(allow thermal_guard vendor_sysfs_opd2409_wifi_idle (file (read open getattr write)))\n'
)
WIFI_RC = b'''on post-fs-data && property:ro.boot.prjname=24924 && property:vendor.oplus.caihong.serialno= && property:ro.boot.serialno=*
    setprop vendor.oplus.caihong.serialno ${ro.boot.serialno}
'''
ABOUT_MODEL_RC = b'''on post-fs-data && property:ro.boot.prjname=24924 && property:ro.miui.cust_model=
    setprop ro.miui.cust_model "OPPO Pad4 Pro"
'''
MARKET_NAME_RC = b'''on early-init && property:ro.boot.prjname=24924 && property:ro.product.marketname=
    setprop ro.product.marketname "OPPO Pad4 Pro"
'''
MEDIA_VOLUME_RC = b'''on early-init && property:ro.boot.prjname=24924 && property:ro.config.media_vol_steps=
    setprop ro.config.media_vol_steps 150
'''
MEDIA_VOLUME_TABLE = '/etc/default_volume_tables.xml'
MEDIA_VOLUME_TABLE_INPUT_SHA = '700b3e3979801bc09875e948bfae489d4c488e8b17911e8dcc2eebbfd17bb4ec'
MEDIA_VOLUME_TABLE_FIXED_SHA = '5b47b7a84df16baaa426ab525fc4f1b2e4653de7140e935210c788c51e7667b9'
MEDIA_VOLUME_POLICY = '/etc/audio_policy_volumes.xml'
MEDIA_VOLUME_POLICY_INPUT_SHA = '6732440a6237e80159e71cd4b861d94b9aed6908070a43786f9e216bfbb3f2c7'
MEDIA_VOLUME_POLICY_PREVIOUS_SHA = 'e8d644312d1f8168acfc86e7f91c61fb153d372623d18b04d0f2ec7bf585a9c1'
MEDIA_VOLUME_POLICY_FIXED_SHA = 'e24ee19a5770975041327927e6f523f61bfe245e9c5643f573d28143cff580af'


class PatchError(Exception):
    pass


def run(*argv):
    result = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if result.returncode:
        error = result.stderr.decode(errors='replace').strip()
        raise PatchError(f'{argv[0]} 执行失败（{result.returncode}）\n{error}')
    return result.stdout


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require_workspace_metadata():
    descriptor, name = tempfile.mkstemp(prefix='.metadata-check-', dir=WORKSPACE_TMP)
    os.close(descriptor)
    path = Path(name)
    try:
        os.chown(path, 1000, 1004)
        os.chmod(path, 0o640)
        label = b'u:object_r:vendor_configs_file:s0'
        os.setxattr(path, 'security.selinux', label)
        info = path.stat()
        if (info.st_uid != 1000 or info.st_gid != 1004 or
                stat.S_IMODE(info.st_mode) != 0o640 or
                os.getxattr(path, 'security.selinux') != label or
                'security.selinux' not in os.listxattr(path)):
            raise PatchError('WSL 工作区没有保留 Linux 文件元数据，请在同一 WSL 会话中用 metadata 选项挂载工作盘后重试')
    except OSError as error:
        raise PatchError(f'WSL 工作区无法保存 Linux 文件元数据：{error}') from error
    finally:
        path.unlink(missing_ok=True)


def patch_media_volume_tables(data):
    if digest(data) == MEDIA_VOLUME_TABLE_FIXED_SHA:
        return data
    if digest(data) != MEDIA_VOLUME_TABLE_INPUT_SHA:
        raise PatchError(f'vendor:{MEDIA_VOLUME_TABLE} 的 SHA-256 已变化，需重新适配')

    for name in ('DEFAULT_MEDIA_VOLUME_CURVE', 'DEFAULT_DEVICE_CATEGORY_SPEAKER_VOLUME_CURVE'):
        marker = f'<reference name="{name}">'.encode()
        if data.count(marker) != 1:
            raise PatchError(f'vendor:{MEDIA_VOLUME_TABLE} 缺少唯一曲线 {name}')
        start = data.index(marker)
        end = data.find(b'</reference>', start)
        if end < 0:
            raise PatchError(f'vendor:{MEDIA_VOLUME_TABLE} 曲线 {name} 未闭合')
        block = data[start:end]
        old_points = (b'<point>1,-5800</point>', b'<point>20,-4000</point>')
        if any(block.count(point) != 1 for point in old_points):
            raise PatchError(f'vendor:{MEDIA_VOLUME_TABLE} 曲线 {name} 的低音量控制点已变化')
        newline = b'\r\n' if b'\r\n' in block else b'\n'
        block = block.replace(old_points[0], b'<point>1,-3600</point>')
        block = block.replace(
            old_points[1],
            b'<point>6,-3300</point>' + newline + b'        <point>20,-3000</point>',
        )
        data = data[:start] + block + data[end:]

    if digest(data) != MEDIA_VOLUME_TABLE_FIXED_SHA:
        raise PatchError(f'vendor:{MEDIA_VOLUME_TABLE} 曲线修补结果指纹异常')
    return data


def patch_media_speaker(data):
    fingerprint = digest(data)
    if fingerprint == MEDIA_VOLUME_POLICY_FIXED_SHA:
        return data
    if fingerprint not in (MEDIA_VOLUME_POLICY_INPUT_SHA, MEDIA_VOLUME_POLICY_PREVIOUS_SHA):
        raise PatchError(f'vendor:{MEDIA_VOLUME_POLICY} 已变化，需复核媒体外放曲线')

    # Assistant audio also uses the shared speaker reference. Override music alone.
    shared = b'''<volume stream="AUDIO_STREAM_MUSIC" deviceCategory="DEVICE_CATEGORY_SPEAKER"
                                        ref="DEFAULT_DEVICE_CATEGORY_SPEAKER_VOLUME_CURVE"/>'''
    curve = b'''<volume stream="AUDIO_STREAM_MUSIC" deviceCategory="DEVICE_CATEGORY_SPEAKER">
        <point>1,-5400</point>
        <point>6,-4200</point>
        <point>20,-3000</point>
        <point>60,-1700</point>
        <point>100,0</point>
    </volume>'''
    if fingerprint == MEDIA_VOLUME_POLICY_PREVIOUS_SHA:
        shared = curve.replace(b'1,-5400', b'1,-4800').replace(b'6,-4200', b'6,-3900')
    result = data.replace(shared, curve, 1)
    if digest(result) != MEDIA_VOLUME_POLICY_FIXED_SHA:
        raise PatchError(f'vendor:{MEDIA_VOLUME_POLICY} 媒体外放曲线修补结果指纹异常')
    return result


def checked_asset(name, expected):
    data = (ASSETS / name).read_bytes()
    if digest(data) != expected:
        raise PatchError(f'补丁素材的 SHA-256 不匹配：{name}')
    return data


class SuperImage:
    def __init__(self, path):
        self.path = path
        self.metadata = run('lpdump', path)
        table = self.metadata.decode().split('Super partition layout:', 1)[0]
        self.partitions = {}
        for section in re.split(r'^\s*Name: ', table, flags=re.M)[1:]:
            name = section.splitlines()[0].strip()
            if not name.endswith('_a'):
                continue
            extents = re.findall(r'^\s*(\d+)\s*\.\.\s*(\d+)\s+linear super (\d+)\s*$', section, re.M)
            other = re.findall(r'^\s*\d+\s*\.\.\s*\d+\s+.+$', section, re.M)
            if len(extents) == len(other) == 1 and extents[0][0] == '0':
                _, last, sector = map(int, extents[0])
                if sector > 0 and (sector + last + 1) * 512 <= path.stat().st_size:
                    self.partitions[name[:-2]] = sector * 512, (last + 1) * 512

    def region(self, part):
        if part not in self.partitions:
            raise PatchError(f'{part}_a 需要位于 super 中的单段 EROFS 分区')
        return self.partitions[part]

    def cat(self, part, path, optional=False):
        offset, _ = self.region(part)
        result = subprocess.run(['dump.erofs', f'--offset={offset}', f'--path={path}', '--cat', self.path],
                                capture_output=True, check=False)
        missing = f'<E> erofs: read inode failed @ {path}'.encode()
        if optional and not result.stdout and result.stderr.strip() == missing:
            return None
        if not result.returncode and not result.stderr:
            return result.stdout
        raise PatchError(f'读取 {part}:{path} 失败\n{result.stderr.decode(errors="replace")}')


def plan_patches(image, selected):
    changes = defaultdict(dict)
    remove = defaultdict(set)

    def add(part, path, data):
        changes[part][path] = data

    def match(part, path, expected):
        data = image.cat(part, path)
        if digest(data) != expected:
            raise PatchError(f'{part}:{path} 的 SHA-256 已变化（{digest(data)}），需重新适配')
        return data

    def add_rc(filename, data):
        path = '/etc/init/' + filename
        old = image.cat('system_ext', path, optional=True)
        if old not in (None, data):
            raise PatchError(f'已存在自定义 init 文件：{path}')
        if old is None:
            add('system_ext', path, data)

    def edit_rc(part, path, expected_hashes, edits):
        old = image.cat(part, path)
        if all(old.count(after) == 1 for _, after in edits):
            return
        if digest(old) not in expected_hashes:
            raise PatchError(f'{part}:{path} 的启动配置已变化，需重新适配')
        new = old
        for before, after in edits:
            if new.count(before) != 1:
                raise PatchError(f'{part}:{path} 缺少预期的启动配置')
            new = new.replace(before, after)
        add(part, path, new)

    def replace_line(part, path, baseline, before, after):
        old = image.cat(part, path)
        if old.count(after) == 1 and digest(old.replace(after, before)) == baseline:
            return
        if digest(old) != baseline or old.count(before) != 1:
            raise PatchError(f'{part}:{path} 待机配置变化，请核对新版原包')
        add(part, path, old.replace(before, after))

    if 'standby' in selected:
        for name, baseline in QTI_SEEK_POLICIES.items():
            replace_line('vendor', f'/etc/seccomp_policy/{name}.policy', baseline,
                         b'pread64: 1\n', b'pread64: 1\nlseek: 1\n')
        replace_line('system_ext', '/etc/init/init.milletmonitor.rc',
                     'c4f01393bea227d42b14342a2b9736acae5111c968bc60dcea37094d646f943d',
                     b'    onrestart setprop sys.millet.monitor 2\n', b'    oneshot\n')

    if 'standby' in selected or 'wifi-runtime-pm' in selected:
        path = '/bin/thermal_guard.sh'
        current = image.cat('vendor', path)
        guard = checked_asset('thermal_guard.sh',
                              '6efbd5313ec7f04d474f204916babfa721e0ab06bcd6c29e38ce02310f49bfb3')
        idle = checked_asset('wifi-idle.sh',
                             '0a784e6349bf81e54faefccbec76aa1381030f31f72770b8affdb9e4a9ba85e6')
        combined = guard.replace(b'POLICY_KEY=\nLASTB=', idle + b'POLICY_KEY=\nLASTB=')
        combined = combined.replace(b'  # bouncing', b'  sync_wifi_idle_delay\n  # bouncing')
        if current not in (guard, combined):
            match('vendor', path, '61296a667ee67e99f810c5742f744f3bfdb99b01892a7dd44f2d5e75b0392ee2')
        match('vendor', '/etc/thermal_guard/policy.conf',
              '214640a6ec9230bd89b6e40397347b9fc59455eed0d39903b29b59408c3b8905')
        if current != combined:
            target = combined if 'wifi-runtime-pm' in selected else guard
            if current != target:
                add('vendor', path, target)

    if 'wifi-runtime-pm' in selected:
        # ueventd loads the board's persist copy. Retire only the unused v20 edit.
        path = '/etc/wifi/peach_v2/WCNSS_qcom_cfg.ini'
        config = image.cat('vendor', path)
        if digest(config) == '1d98b29fb7bc2f2725d05d02e69439ccb02322600f1829c6d8ba94ac27b87995':
            add('vendor', path, config.replace(b'gRuntimePMDelay=200\n', b'gRuntimePMDelay=500\n'))
        elif digest(config) != '86362c47167eaaf7c1f46a034193b7a9774b3332723fe3088bf69770acef7b92':
            raise PatchError('Wi-Fi 驱动配置已变化，请核对 PCIe 设备及休眠参数')
        rc = '/etc/init/opd2409-wifi-runtime-pm.rc'
        previous = image.cat('system_ext', rc, optional=True)
        if previous is not None:
            if previous != V21_WIFI_RC:
                raise PatchError('已有其他 Wi-Fi 电源配置，请先核对')
            remove['system_ext'].add(rc)
        path = '/etc/selinux/vendor_sepolicy.cil'
        policy = image.cat('vendor', path)
        if digest(policy.removesuffix(WIFI_IDLE_POLICY)) != '74e2cb5b99deaeb38b944067e0364b32fde5542f06da01b0aacb71650b75a888':
            raise PatchError('Wi-Fi 空闲电源节点的 vendor 策略基线变化')
        if not policy.endswith(WIFI_IDLE_POLICY):
            add('vendor', path, policy + WIFI_IDLE_POLICY)

    # Only retire our own legacy device-name override when updating an old image.
    display_rc = '/etc/init/opd2409-wireless-display.rc'
    previous = image.cat('system_ext', display_rc, optional=True)
    if previous is not None and digest(previous) == LEGACY_DISPLAY_RC_SHA:
        remove['system_ext'].add(display_rc)

    if 'about-model' in selected:
        add_rc('opd2409-about-model.rc', ABOUT_MODEL_RC)
        add_rc('opd2409-market-name.rc', MARKET_NAME_RC)

    if 'media-volume' in selected:
        for part, path in (('system', '/system/build.prop'), ('system_ext', '/etc/build.prop'),
                           ('product', '/etc/build.prop'), ('vendor', '/build.prop'),
                           ('odm', '/etc/build.prop')):
            props = image.cat(part, path)
            values = re.findall(rb'^ro\.config\.media_vol_steps=(.*)$', props, re.M)
            if any(value.strip() != b'150' for value in values):
                raise PatchError(f'media-volume: {part}:{path} 已指定媒体音量档数，需复核新版音量范围')
        add_rc('opd2409-media-volume.rc', MEDIA_VOLUME_RC)
        old_tables = image.cat('vendor', MEDIA_VOLUME_TABLE)
        new_tables = patch_media_volume_tables(old_tables)
        if new_tables != old_tables:
            add('vendor', MEDIA_VOLUME_TABLE, new_tables)
        old_policy = image.cat('vendor', MEDIA_VOLUME_POLICY)
        new_policy = patch_media_speaker(old_policy)
        if new_policy != old_policy:
            add('vendor', MEDIA_VOLUME_POLICY, new_policy)

    if 'analytics-timeout' in selected:
        apk = checked_asset('AnalyticsCore-OPD2409-6.33.0-restricted.apk', ANALYTICS_FIXED_SHA)
        installed_sha = digest(image.cat('product', ANALYTICS_APK))
        if installed_sha != ANALYTICS_FIXED_SHA:
            if installed_sha not in ANALYTICS_INPUT_SHAS:
                raise PatchError(f'product:{ANALYTICS_APK} 的 SHA-256 已变化（{installed_sha}），需重新适配')
            add('product', ANALYTICS_APK, apk)
        for suffix in ('odex', 'vdex'):
            path = f'/app/AnalyticsCore/oat/arm64/AnalyticsCore.{suffix}'
            if image.cat('product', path, optional=True) is not None:
                remove['product'].add(path)

    if 'notification' in selected:
        apk = checked_asset('MiLinkOS4Cn-OPD2409-notification.apk', NOTIFICATION_FIXED_SHA)
        installed_sha = digest(image.cat('product', NOTIFICATION_APK))
        if installed_sha != NOTIFICATION_FIXED_SHA:
            if installed_sha != NOTIFICATION_INPUT_SHA:
                raise PatchError(f'product:{NOTIFICATION_APK} 的 SHA-256 已变化（{installed_sha}），需重新适配')
            add('product', NOTIFICATION_APK, apk)
        for arch in ('arm64', 'arm'):
            for suffix in ('odex', 'vdex', 'art'):
                path = f'/app/MiLinkOS4Cn/oat/{arch}/MiLinkOS4Cn.{suffix}'
                if image.cat('product', path, optional=True) is not None:
                    remove['product'].add(path)

    if 'lhdc' in selected:
        match('vendor', '/etc/init/btfix.rc', 'e34224dc4de699ed4256a2605dc773c4daefa72c136b00a5b135ca02b0fed314')
        match('vendor', '/bin/btfix.sh', '53c9fe378db5f73e7d7b38a5f799174f4ecf79aeb0e81f54f02b6c2e27255bf0')
        fixed = checked_asset('libbluetooth_jni.lhdcv5.so', LHDC_FIXED_SHA)
        installed = image.cat('vendor', BT)
        if installed != fixed:
            if digest(installed) not in LHDC_INPUT_SHAS:
                raise PatchError(f'vendor:{BT} 的 SHA-256 已变化（{digest(installed)}），需重新适配')
            add('vendor', BT, fixed)

        for path, expected_shas in LHDC_CDSP_FILES.items():
            installed = image.cat('vendor', path, optional=True)
            if installed is None:
                continue
            if digest(installed) not in expected_shas:
                raise PatchError(f'vendor:{path} 的 SHA-256 已变化，拒绝移除未知文件')
            remove['vendor'].add(path)

        installed_hook = image.cat('system_ext', LHDC_SINK_HOOK, optional=True)
        if installed_hook is not None:
            if digest(installed_hook) not in LHDC_SINK_HOOK_SHAS:
                raise PatchError(f'system_ext:{LHDC_SINK_HOOK} 的 SHA-256 已变化，拒绝移除未知文件')
            remove['system_ext'].add(LHDC_SINK_HOOK)

        build_props = image.cat('system_ext', '/etc/build.prop')
        property_lines = [line for line in build_props.splitlines()
                          if line.startswith(LHDC_SINK_PROPERTY)]
        if len(property_lines) > 1:
            raise PatchError(f'system_ext build.prop 中 {LHDC_SINK_PROPERTY.decode()} 存在重复项')
        if property_lines:
            if property_lines[0] != LHDC_SINK_PROPERTY + b'true':
                raise PatchError(f'system_ext build.prop 中 {property_lines[0]!r} 与预期不符')
            updated_props = [line for line in build_props.splitlines()
                             if not line.startswith(LHDC_SINK_PROPERTY)]
            add('system_ext', '/etc/build.prop', b'\n'.join(updated_props) + b'\n')

        context_data = image.cat('vendor', LHDC_VENDOR_CONTEXTS)
        context_lines = context_data.splitlines()
        context_removals = []
        for entry in LHDC_VENDOR_CONTEXT_LINES:
            expression = entry.split(b' ', 1)[0]
            matches = [line for line in context_lines if line.split()[:1] == [expression]]
            expected = [line for line in matches if line == entry]
            if matches != expected:
                raise PatchError(f'vendor file_contexts 中 {expression.decode()} 存在冲突')
            context_removals.extend(expected)
        if context_removals:
            updated_contexts = [line for line in context_lines if line not in context_removals]
            add('vendor', LHDC_VENDOR_CONTEXTS,
                b'\n'.join(updated_contexts) + (b'\n' if context_data.endswith(b'\n') else b''))

        policy = image.cat('system_ext', LHDC_SYSTEM_EXT_POLICY)
        if policy.endswith(LHDC_SYSTEM_EXT_POLICY_APPEND):
            add('system_ext', LHDC_SYSTEM_EXT_POLICY,
                policy[:-len(LHDC_SYSTEM_EXT_POLICY_APPEND)])
        elif LHDC_SYSTEM_EXT_POLICY_APPEND.rstrip(b'\n') in policy.splitlines():
            raise PatchError('system_ext SELinux 策略中的 CDSP 规则位置异常，拒绝删除')

    if 'pencil' in selected:
        build = image.cat('product', '/etc/build.prop').splitlines()
        if b'ro.build.version.incremental=' + PENCIL_VERSION not in build:
            raise PatchError('pencil: 新版本需复核触控、SurfaceFlinger 模式和锁屏便签接口')
        path = PEN_FIRMWARE.format(project='24924')
        installed = image.cat('odm', path, optional=True)
        if installed is None:
            match('odm', PEN_FIRMWARE.format(project='24926'), PEN_FIRMWARE_SHA)
            add('odm', path, checked_asset('cps8601_firmware-24924.bin', PEN_FIRMWARE_SHA))
        elif digest(installed) != PEN_FIRMWARE_SHA:
            raise PatchError(f'pencil: odm:{path} 的 SHA-256 已变化，需复核固件兼容性')

        apk = checked_asset('SecurityCoreAdd-Pencil2-banner.apk', PENCIL_FIXED_SHA)
        installed_sha = digest(image.cat('product', APK))
        if installed_sha != PENCIL_FIXED_SHA:
            if installed_sha not in PENCIL_INPUT_SHAS:
                raise PatchError(f'product:{APK} 的 SHA-256 已变化（{installed_sha}），需重新适配')
            add('product', APK, apk)
        for suffix in ('odex', 'vdex'):
            path = f'/app/SecurityCoreAdd/oat/arm64/SecurityCoreAdd.{suffix}'
            if image.cat('product', path, optional=True) is not None:
                remove['product'].add(path)
        for path, name in PENCIL_FILES.items():
            data = (checked_asset(name, PENCIL_BATTERY_JAR_SHA) if name == 'pencil-bond-battery.jar'
                    else (ASSETS / name).read_bytes())
            old = image.cat('system_ext', path, optional=True)
            if old == data:
                continue
            if old is not None and digest(old) not in PENCIL_PREVIOUS_FILES.get(name, ()):
                raise PatchError(f'pencil: 已存在不同版本的文件：{path}')
            add('system_ext', path, data)
        for name, baseline in zip(PENCIL_POLICY, PENCIL_POLICY_BASE):
            path = SEP + name
            old = changes.get('system_ext', {}).get(path, image.cat('system_ext', path))
            suffix = (ASSETS / (name + '.append')).read_bytes()
            current = old
            if path == LHDC_SYSTEM_EXT_POLICY:
                current = current.removesuffix(LHDC_SYSTEM_EXT_POLICY_APPEND)
                current = current.removesuffix(V21_WIFI_CONTEXT)
            if current.endswith(suffix):
                continue
            previous = suffix.removesuffix(PENCIL_DOCK_PROPERTY)
            if previous != suffix and current.endswith(previous) and digest(current[:-len(previous)]) == baseline:
                add('system_ext', path, current + PENCIL_DOCK_PROPERTY + old[len(current):])
            elif digest(current) == baseline:
                add('system_ext', path, current + suffix + old[len(current):])
            else:
                raise PatchError(f'pencil: SELinux 基线已变化：{path}')

    if 'wifi-mac' in selected:
        match('odm', '/bin/nvram_server', '9c2e802a318ec69868d5b35eb5ccfa9951e7c3bdba9fd1191930c47ad4f3e3be')
        match('odm', '/bin/nvram_qmi', '174e4b0f4383f8635e86894a69cc14ce10043b6485ce61ecb84da53f6154e865')
        platform = image.cat('system', '/system/etc/selinux/plat_sepolicy.cil')
        if b'(allow init property_type (property_service (set)))' not in platform:
            raise PatchError('wifi-mac: 需确认 init 可以写入 OPPO vendor 属性')
        add_rc('opd2409-wifi-factory-mac.rc', WIFI_RC)

    if 'iorap' in selected:
        edit_rc('system_ext', '/etc/init/init.launch_boost.rc',
                ('fc8952d3a009c795dced757f865e4629969b9c8ad1696cd9fa7b7c776d211002',), (
                    (b'service iorapd /system_ext/bin/iorapd\n    class main\n',
                     b'service iorapd /system_ext/bin/iorapd\n    class main\n    disabled\n'),
                    (b'on property:persist.sys.stability.PrereadEnable=true\n',
                     b'on property:persist.sys.stability.PrereadEnable=true && property:ro.boot.prjname=24926\n'),
                ))

    if 'qti-debug' in selected:
        if image.cat('vendor', '/bin/init.qti.ufs.debug.sh', optional=True) is None:
            edit_rc('vendor', '/etc/init/hw/init.qti.ufs.rc',
                    ('a2fb0a6e80ec8f8eeff93de9f173d516b1af39ecb7739b117b3433d584e9d11c',), (
                        (b'on init\n    exec u:r:vendor-qti-testscripts:s0 -- /vendor/bin/sh /vendor/bin/init.qti.ufs.debug.sh\n',
                         b'# UFS debug script is absent in this build.\n'),
                    ))
        if image.cat('product', '/etc/init.qcom.testscripts.sh', optional=True) is None:
            edit_rc('vendor', '/etc/init/hw/init.qcom.rc',
                    (
                        'd8169175c012a781facbdffcb18ba7b3a9d2439ec73345ceb064da9d83c1c2d7',  # v2
                        'c14ebc72a782a143bdd82f19c2b0ee7c52a1e9bfe22260b2afdd07089448b33c',  # v3
                    ), (
                        (b'    start qti-testscripts\n', b'    # qti-testscripts script is absent in this build.\n'),
                    ))

    if 'wifi-runtime-pm' in selected:
        path = LHDC_SYSTEM_EXT_POLICY
        policy = changes.get('system_ext', {}).get(path, image.cat('system_ext', path))
        current = policy.removesuffix(LHDC_SYSTEM_EXT_POLICY_APPEND)
        if current.endswith(V21_WIFI_CONTEXT):
            add('system_ext', path, current.removesuffix(V21_WIFI_CONTEXT) + policy[len(current):])

    return changes, remove


def regular_path(tree, path):
    target = tree / path.lstrip('/')
    if target.resolve() != target or (target.exists() and not target.is_file()):
        raise PatchError(f'EROFS 中的目标不是普通文件：{path}')
    return target


def update_sepolicy(tree, old_policy):
    directory = tree / SEP.strip('/')
    ident = directory / 'system_ext_sepolicy_and_mapping.sha256'
    known = ident.read_text().strip()
    mappings = [path.read_bytes() for path in sorted((directory / 'mapping').glob('*.cil'))
                if digest(old_policy + path.read_bytes()) == known]
    if not mappings:
        raise PatchError('找不到与原策略摘要对应的 SELinux mapping')
    ident.write_text(digest((directory / PENCIL_POLICY[0]).read_bytes() + mappings[0]) + '\n')


def write_partition(image, part, payload):
    offset, capacity = image.region(part)
    length = payload.stat().st_size
    if length > capacity:
        raise PatchError(f'{part} 需 {length} 字节，分区只有 {capacity} 字节')
    with image.path.open('r+b') as dest, payload.open('rb') as source:
        dest.seek(offset)
        shutil.copyfileobj(source, dest, 4 << 20)
        tail = capacity - length
        zeros = bytes(4 << 20)
        while tail:
            count = min(tail, len(zeros))
            dest.write(zeros[:count])
            tail -= count


def selinux_labels(tree):
    # Some WSL filesystems accept a named read but hide security.* from mkfs and rsync.
    labels = {}
    if 'security.selinux' not in os.listxattr(tree):
        raise PatchError(f'{tree} 无法读取分区根目录 SELinux 标签，停止构建')
    labels[Path('.')] = os.getxattr(tree, 'security.selinux')
    for root, dirs, files in os.walk(tree):
        for name in dirs + files:
            path = Path(root) / name
            if 'security.selinux' in os.listxattr(path, follow_symlinks=False):
                labels[path.relative_to(tree)] = os.getxattr(path, 'security.selinux', follow_symlinks=False)
    if len(labels) == 1:
        raise PatchError(f'{tree} 未能枚举 SELinux 标签，停止构建')
    return labels


def rebuild(image, part, writes, removals, workers):
    offset, capacity = image.region(part)
    label = VENDOR_LABEL if part in ('vendor', 'odm') else SYSTEM_LABEL
    with tempfile.TemporaryDirectory(prefix=f'hyperos-{part}-', dir=WORKSPACE_TMP) as tmp:
        work = Path(tmp)
        tree = work / 'tree'
        print(f'重建 {part}_a', flush=True)
        run('fsck.erofs', '--xattrs', f'--extract={tree}', f'--offset={offset}', image.path)
        original_labels = selinux_labels(tree)
        old_policy = None
        if SEP + PENCIL_POLICY[0] in writes:
            old_policy = regular_path(tree, SEP + PENCIL_POLICY[0]).read_bytes()
        for path, data in writes.items():
            file = regular_path(tree, path)
            new = not file.exists()
            if not file.parent.exists():
                missing_dirs = []
                parent = file.parent
                while not parent.exists():
                    missing_dirs.append(parent)
                    parent = parent.parent
                for directory in reversed(missing_dirs):
                    directory.mkdir(mode=0o755)
                    os.setxattr(directory, 'security.selinux', label)
            file.write_bytes(data)
            if part == 'product' and path in (ANALYTICS_APK, NOTIFICATION_APK, APK):
                # PackageManager validates the system APK parse cache against this directory.
                os.utime(file.parent)
            if new:
                file.chmod(0o644)
                os.setxattr(file, 'security.selinux', label)
        if old_policy is not None:
            update_sepolicy(tree, old_policy)
        for path in removals:
            regular_path(tree, path).unlink()
        info = run('dump.erofs', '-s', f'--offset={offset}', image.path)
        uuid = re.search(rb'^Filesystem UUID:\s+(\S+)', info, flags=re.M)
        if not uuid:
            raise PatchError(f'{part}: 无法读取 EROFS UUID')
        result = work / 'partition.img'
        run('mkfs.erofs', '--quiet', f'--workers={workers}', '-zlz4hc', '-U', uuid[1].decode(), result, tree)
        imsize = result.stat().st_size
        if imsize > capacity:
            raise PatchError(f'{part} 需 {imsize} 字节，分区只有 {capacity} 字节')
        verified = work / 'verified'
        run('fsck.erofs', '--xattrs', f'--extract={verified}', result)
        verified_labels = selinux_labels(verified)
        for path, context in original_labels.items():
            if '/' + path.as_posix() not in removals and verified_labels.get(path) != context:
                raise PatchError(f'{part}: 原分区 SELinux 标签回读不一致 /{path}')
        diff = run('rsync', '-aHAXnic', '--delete', f'{tree}/', f'{verified}/')
        if diff:
            raise PatchError(f'{part}: EROFS 文件或元数据回读不一致\n{diff.decode(errors="replace")[:2000]}')
        write_partition(image, part, result)
        for path, data in writes.items():
            if image.cat(part, path) != data:
                raise PatchError(f'写入 super 后无法回读：{part}:{path}')
        for path in removals:
            if image.cat(part, path, optional=True) is not None:
                raise PatchError(f'写入 super 后仍存在旧缓存：{part}:{path}')


def input_zip_members(archive):
    entries = archive.infolist()
    paths = [PurePosixPath(info.filename) for info in entries]
    if any(path.is_absolute() or '..' in path.parts or '\\' in info.filename or
           stat.S_ISLNK(info.external_attr >> 16) for path, info in zip(paths, entries)):
        raise PatchError('ZIP 有外部路径或符号链接')
    candidates = [path for path in paths if path.parts[-2:] == SUPER.parts and len(path.parts) <= 3]
    if len(candidates) != 1:
        raise PatchError('需要单一线刷/卡刷一体包，ZIP 内应包含 images/super.img')
    prefix = candidates[0].parts[:-2]
    members = {}
    for path, info in zip(paths, entries):
        if info.is_dir() or path.parts[:len(prefix)] != prefix:
            continue
        rel = Path(*path.parts[len(prefix):])
        if rel in members:
            raise PatchError(f'ZIP 中存在重复路径：{rel}')
        members[rel] = info
    return members


def materialize(source, stage, check):
    if source.is_dir():
        if not (source / SUPER).is_file() or (source / SUPER).resolve() != source / SUPER:
            raise PatchError('输入目录应包含普通文件 images/super.img')
        if check:
            return source / SUPER
        shutil.copytree(source, stage, symlinks=True)
    else:
        with zipfile.ZipFile(source) as archive:
            members = input_zip_members(archive)
            for rel, entry in members.items():
                if check and rel != SUPER:
                    continue
                path = stage / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(entry) as inp, path.open('xb') as out:
                    shutil.copyfileobj(inp, out, 4 << 20)
                mode = (entry.external_attr >> 16) & 0o777
                if mode:
                    path.chmod(mode)
    return stage / SUPER


def old_outputs(paths, output):
    validated = []
    for path in paths:
        target = path.resolve(strict=True)
        if (path.is_symlink() or target.parent != output.parent or target == output
                or not OUTPUT_NAME.fullmatch(target.name)):
            raise PatchError(f'旧成品必须是以 OPD2409-HyperOS4 开头的同级路径：{path}')
        if target.is_dir():
            image = target / SUPER
            if not image.is_file() or image.resolve() != image:
                raise PatchError(f'旧成品未找到普通文件 images/super.img：{target}')
        elif target.is_file() and target.suffix.lower() == '.zip':
            with zipfile.ZipFile(target) as archive:
                input_zip_members(archive)
        else:
            raise PatchError(f'旧成品需要是线刷目录或卡刷 ZIP：{target}')
        validated.append(target)
    return list(dict.fromkeys(validated))


def previous_builds(output):
    if not OUTPUT_NAME.fullmatch(output.name):
        return []
    builds = []
    for candidate in output.parent.iterdir():
        if candidate.is_symlink() or not OUTPUT_NAME.fullmatch(candidate.name):
            continue
        if candidate.is_dir():
            record = candidate / OUTPUT_RECORD
            if not record.is_symlink() and record.is_file() and record.read_bytes() == OUTPUT_ID:
                builds.append(candidate)
        elif candidate.is_file() and candidate.suffix.lower() == '.zip':
            try:
                with zipfile.ZipFile(candidate) as archive:
                    if archive.comment == OUTPUT_ID:
                        builds.append(candidate)
            except zipfile.BadZipFile:
                continue
    return builds


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path, help='线刷包目录或一体包 ZIP')
    parser.add_argument('output', type=Path, nargs='?', help='新线刷包目录，或以 .zip 结尾的卡刷包')
    parser.add_argument('--check', action='store_true', help='检查兼容性，省略输出路径')
    parser.add_argument('--skip', action='append', default=[], choices=PATCHES, help='显式跳过一项，可重复')
    parser.add_argument('--retire', type=Path, action='append', default=[],
                        help='新版验证并发布后删除指定的同级旧成品，可重复')
    parser.add_argument('--workers', type=int, default=8, help='mkfs.erofs 并行线程数')
    args = parser.parse_args()
    if args.check == bool(args.output) or args.workers < 1:
        parser.error('预检使用 --check，构建指定输出路径。workers 必须为正整数。')
    if args.check and args.retire:
        parser.error('--retire 只用于构建')
    source = args.input.resolve(strict=True)
    output = args.output.resolve() if args.output else None
    if output and (output.exists() or (source.is_dir() and output.is_relative_to(source))):
        raise PatchError('输出必须是新路径，且在输入目录之外')
    if output and os.geteuid() != 0:
        raise PatchError('请用 sudo 运行构建以保留 Android UID、权限和 SELinux 标签')
    WORKSPACE_TMP.mkdir(parents=True, exist_ok=True)
    os.environ['TMPDIR'] = str(WORKSPACE_TMP)
    tempfile.tempdir = str(WORKSPACE_TMP)
    if output:
        require_workspace_metadata()
    retired = old_outputs([*args.retire, *previous_builds(output)], output) if output else []
    selected = [patch for patch in PATCHES if patch not in args.skip]
    zip_output = output is not None and output.suffix.lower() == '.zip'
    work_parent = output.parent if output and not zip_output else WORKSPACE_TMP
    print('本次处理 ' + ', '.join(selected), flush=True)
    with tempfile.TemporaryDirectory(prefix='.hyperos-patch-', dir=work_parent) as tmp:
        work = Path(tmp)
        stage = work / 'rom'
        path = materialize(source, stage, args.check)
        with path.open('rb') as file:
            sparse = file.read(4) == b'\x3a\xff\x26\xed'
        if sparse:
            raw = work / 'raw-super.img'
            run('simg2img', path, raw)
            if not args.check:
                raw.replace(path)
            else:
                path = raw
        image = SuperImage(path)
        changes, remove = plan_patches(image, selected)
        partitions = sorted(changes.keys() | remove.keys())
        print('待重建分区 ' + (', '.join(partitions) or '无'), flush=True)
        if args.check:
            return
        size = path.stat().st_size
        for part in partitions:
            rebuild(image, part, changes[part], remove[part], args.workers)
        if path.stat().st_size != size or image.metadata != run('lpdump', path):
            raise PatchError('super 尺寸或动态分区元数据变化')
        remaining, stale = plan_patches(image, selected)
        if remaining or stale:
            raise PatchError('已构建镜像未通过补丁复检')
        if zip_output:
            with tempfile.TemporaryDirectory(prefix='.hyperos-zip-', dir=output.parent) as publish:
                archive_path = Path(publish) / 'patched.zip'
                with zipfile.ZipFile(archive_path, 'x', zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
                    archive.comment = OUTPUT_ID
                    for file in sorted(stage.rglob('*')):
                        if file.is_symlink():
                            raise PatchError(f'无法将符号链接写入卡刷 ZIP：{file.relative_to(stage)}')
                        if not file.is_file() or file == stage / OUTPUT_RECORD:
                            continue
                        relative = file.relative_to(stage)
                        if relative != SUPER or sys.version_info < (3, 13):
                            archive.write(file, relative)
                            continue
                        # Avoid millions of 8 KiB reads from DrvFS for the full super image.
                        entry = zipfile.ZipInfo.from_file(file, relative)
                        entry.compress_type = zipfile.ZIP_DEFLATED
                        entry.compress_level = 1
                        with file.open('rb') as src, archive.open(entry, 'w') as dest:
                            shutil.copyfileobj(src, dest, 4 << 20)
                with zipfile.ZipFile(archive_path) as archive:
                    input_zip_members(archive)
                    if archive.testzip() is not None:
                        raise PatchError('卡刷 ZIP 校验失败')
                if output.exists():
                    raise PatchError('输出路径已存在')
                archive_path.rename(output)
        else:
            if output.exists():
                raise PatchError('输出路径已存在')
            record = stage / OUTPUT_RECORD
            if record.is_symlink() or (record.exists() and not record.is_file()):
                raise PatchError('构建标记路径不是普通文件')
            record.write_bytes(OUTPUT_ID)
            stage.rename(output)
    print(f'已验证并写出 {output}', flush=True)
    for target in old_outputs([path for path in retired if path.exists()], output):
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        print(f'已删除旧成品 {target}', flush=True)


if __name__ == '__main__':
    try:
        main()
    except (PatchError, OSError, zipfile.BadZipFile) as error:
        print(f'错误：{error}', file=sys.stderr)
        sys.exit(1)
