#!/usr/bin/env python3
"""Build Android independently, with an explicit shared-runtime allowlist."""
import argparse
import json
from pathlib import Path
import re
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ANDROID_FILES = (
    'plugin.json', '.codex-plugin/plugin.json', 'mcp.json', '.mcp.json',
    'README.md', 'THIRD_PARTY_NOTICES.md', 'requirements.txt',
    'skills/android-use/SKILL.md', 'skills/android-use-setup/SKILL.md',
)
# ScreenHub supplies the existing lease, pause, frame and gesture-event protocol.
# Its iPhone capture implementation is overridden by AndroidScreen.
SERVER_FILES = (
    'phone_protocol.py', 'platform_runtime.py', 'wda_screen.py', 'android_use.py', 'android_client.py',
    'android_controller.py', 'android_screen.py', 'android_video.py', 'android_widget.py',
    'android_clipboard.py',
)


def validate():
    manifest = json.loads((ROOT / 'android/plugin.json').read_text(encoding='utf-8'))
    overlay = json.loads((ROOT / 'android/.codex-plugin/plugin.json').read_text(encoding='utf-8'))
    assert manifest['name'] == 'android-use' and re.fullmatch(r'\d+\.\d+\.\d+', manifest['version'])
    assert all(manifest[key] == overlay[key] for key in ('name', 'version', 'description'))
    assert manifest['extensions']['com.openai']['interface'] == overlay['interface']
    assert overlay['mcpServers'] == './.mcp.json' and overlay['skills'] == './skills/'
    config = json.loads((ROOT / 'android/.mcp.json').read_text(encoding='utf-8'))
    assert config['mcpServers'] == json.loads((ROOT / 'android/mcp.json').read_text(encoding='utf-8'))['mcpServers']
    assert list(config['mcpServers']) == ['android_use']
    assert config['mcpServers']['android_use'] == {
        'type': 'stdio', 'command': 'sh', 'args': ['${PLUGIN_ROOT}/scripts/android_mcp.sh'],
    }
    for skill in ('android-use', 'android-use-setup'):
        assert ('name: ' + skill + '\n') in (ROOT / 'android/skills' / skill / 'SKILL.md').read_text(encoding='utf-8')
    sys.path.insert(0, str(ROOT / 'server'))
    from android_use import VERSION, TOOLS, SCREEN_URI
    assert VERSION == manifest['version'] and len(TOOLS) == 19
    assert sum(t.get('_meta', {}).get('ui', {}).get('visibility') == ['app'] for t in TOOLS) == 2
    assert next(t for t in TOOLS if t['name'] == 'pua_ready')['_meta']['ui']['resourceUri'] == SCREEN_URI
    return manifest


def windows_server_config():
    """Use inbox Windows PowerShell; no Bash, user paths or global MCP entry."""
    return {
        'type': 'stdio', 'command': 'powershell.exe',
        'args': ['-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                 '-File', '${PLUGIN_ROOT}/scripts/android_mcp.ps1'],
    }


def stage_plugin(stage, platform='macos'):
    if platform not in ('macos', 'windows'):
        raise ValueError('Unsupported Android package platform: ' + platform)
    launcher = 'scripts/android_mcp.ps1' if platform == 'windows' else 'scripts/android_mcp.sh'
    sources = [(ROOT / 'android' / name, name) for name in ANDROID_FILES]
    sources += [(ROOT / 'server' / name, 'server/' + name) for name in SERVER_FILES]
    sources += [(ROOT / name, name) for name in ('assets/phone-screen.html', 'assets/icon.svg', launcher, 'LICENSE')]
    sources.append((ROOT / 'THIRD_PARTY_NOTICES.md', 'SHARED_NOTICES.md'))
    for source, name in sources:
        if source.is_symlink():
            raise SystemExit('Refusing package symlink: ' + str(source))
        target = stage / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    sys.path.insert(0, str(ROOT / 'server'))
    from android_widget import android_html
    widget = stage / 'assets/phone-screen.html'
    widget.write_text(android_html(widget.read_text(encoding='utf-8')), encoding='utf-8')
    if platform == 'windows':
        for name in ('mcp.json', '.mcp.json'):
            path = stage / name
            config = json.loads(path.read_text(encoding='utf-8'))
            config['mcpServers']['android_use'] = windows_server_config()
            path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def build_package(manifest, platform='macos', output_dir=None):
    if platform not in ('macos', 'windows'):
        raise ValueError('Unsupported Android package platform: ' + platform)
    output = Path(output_dir) if output_dir is not None else ROOT / 'dist'
    suffix = '-windows' if platform == 'windows' else ''
    market = output / ('android-marketplace' + suffix)
    if market.resolve().parent != output.resolve():
        raise SystemExit('Refusing unsafe package marketplace: ' + str(market))
    catalog = market / '.agents/plugins/marketplace.json'
    stage = market / 'android-use'
    if stage.is_symlink() or stage.resolve().parent != market.resolve():
        raise SystemExit('Refusing unsafe package stage: ' + str(stage))
    archive_path = output / ('android-use-' + manifest['version'] + suffix + '.zip')
    if archive_path.is_symlink() or archive_path.resolve().parent != output.resolve():
        raise SystemExit('Refusing unsafe package archive: ' + str(archive_path))
    catalog.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / 'android/.agents/plugins/marketplace.json', catalog)
    if stage.exists():
        shutil.rmtree(stage)
    stage_plugin(stage, platform=platform)
    with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED) as archive:
        for source in sorted(stage.rglob('*')):
            if source.is_file():
                archive.write(source, Path('android-use') / source.relative_to(stage))
    return stage


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--validate-only', action='store_true')
    parser.add_argument('--platform', choices=('macos', 'windows'), default='macos')
    args = parser.parse_args()
    manifest = validate()
    if args.validate_only:
        print('Android manifests, skills and runtime contracts validated.')
        return
    print(build_package(manifest, platform=args.platform))


if __name__ == '__main__':
    main()
