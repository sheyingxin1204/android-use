"""Windows package and real PowerShell stdio/argument regression coverage."""
import base64
import importlib.util
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import venv
import zipfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('android_windows_packaging', ROOT / 'scripts/package_android.py')
packaging = importlib.util.module_from_spec(spec)
spec.loader.exec_module(packaging)


class WindowsPackageTests(unittest.TestCase):
    def test_windows_archive_is_portable_and_preserves_source_manifests(self):
        original = {name: (ROOT / 'android' / name).read_bytes() for name in ('mcp.json', '.mcp.json')}
        manifest = json.loads((ROOT / 'android/plugin.json').read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory() as directory:
            stage = packaging.build_package(manifest, platform='windows', output_dir=directory)
            expected = set(packaging.ANDROID_FILES)
            expected.update('server/' + name for name in packaging.SERVER_FILES)
            expected.update(('assets/phone-screen.html', 'assets/icon.svg', 'scripts/android_mcp.ps1',
                             'LICENSE', 'SHARED_NOTICES.md'))
            self.assertEqual({p.relative_to(stage).as_posix() for p in stage.rglob('*') if p.is_file()}, expected)
            for name in ('mcp.json', '.mcp.json'):
                config = json.loads((stage / name).read_text(encoding='utf-8'))
                self.assertEqual(config['mcpServers']['android_use'], packaging.windows_server_config())
                self.assertNotIn(str(ROOT), (stage / name).read_text(encoding='utf-8'))
            self.assertEqual(stage.parent.name, 'android-marketplace-windows')
            catalog = json.loads((stage.parent / '.agents/plugins/marketplace.json').read_text(encoding='utf-8'))
            self.assertEqual(catalog['plugins'][0]['source']['path'], './android-use')
            archive_path = Path(directory) / ('android-use-' + manifest['version'] + '-windows.zip')
            with zipfile.ZipFile(archive_path) as archive:
                self.assertEqual(set(archive.namelist()), {'android-use/' + name for name in expected})
                for name in expected:
                    self.assertEqual(archive.read('android-use/' + name), (stage / name).read_bytes())
            self.assertIn('data-platform="android"', (stage / 'assets/phone-screen.html').read_text(encoding='utf-8'))
        for name, content in original.items():
            self.assertEqual((ROOT / 'android' / name).read_bytes(), content)

    def test_default_package_keeps_shell_launcher_and_archive_name(self):
        manifest = json.loads((ROOT / 'android/plugin.json').read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory() as directory:
            stage = packaging.build_package(manifest, output_dir=directory)
            self.assertEqual(stage.parent.name, 'android-marketplace')
            self.assertTrue((stage / 'scripts/android_mcp.sh').is_file())
            self.assertFalse((stage / 'scripts/android_mcp.ps1').exists())
            for name in ('mcp.json', '.mcp.json'):
                self.assertEqual((stage / name).read_bytes(), (ROOT / 'android' / name).read_bytes())
            self.assertTrue((Path(directory) / ('android-use-' + manifest['version'] + '.zip')).is_file())

    def test_unsupported_platform_cannot_clear_an_existing_stage(self):
        with tempfile.TemporaryDirectory() as directory:
            sentinel = Path(directory) / 'android-marketplace/android-use/local-file'
            sentinel.parent.mkdir(parents=True)
            sentinel.write_text('preserve', encoding='utf-8')
            with self.assertRaises(ValueError):
                packaging.build_package({'version': '0.1.6'}, platform='invalid', output_dir=directory)
            self.assertEqual(sentinel.read_text(encoding='utf-8'), 'preserve')


@unittest.skipUnless(os.name == 'nt', 'Requires Windows PowerShell and a Windows Python venv')
class WindowsLauncherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.root = Path(cls.directory.name) / "plugin's source"
        cls.home = Path(cls.directory.name) / '本机 runtime'
        (cls.root / 'scripts').mkdir(parents=True)
        (cls.root / 'server').mkdir()
        shutil.copy2(ROOT / 'scripts/android_mcp.ps1', cls.root / 'scripts/android_mcp.ps1')
        venv.EnvBuilder(with_pip=False).create(cls.home / 'venv')
        (cls.root / 'server/android_use.py').write_text(
            'import json, os, sys\n'
            'for line in sys.stdin:\n'
            ' print(json.dumps({"args": sys.argv[1:], "input": line, '
            '"state": os.environ.get("ANDROID_USE_STATE_DIR"), '
            '"adb": os.environ.get("ANDROID_USE_ADB")}, ensure_ascii=False), flush=True)\n'
            'sys.stderr.write("runtime diagnostic\\n")\n', encoding='utf-8')
        cls.powershell = shutil.which('powershell.exe')
        if not cls.powershell:
            cls.directory.cleanup()
            raise unittest.SkipTest('Windows PowerShell is unavailable')

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def launch(self, arguments=(), overrides=None):
        environment = os.environ.copy()
        environment['ANDROID_USE_HOME'] = str(self.home)
        environment.pop('ANDROID_USE_STATE_DIR', None)
        environment.pop('ANDROID_USE_ADB', None)
        environment.update(overrides or {})
        # Construct PowerShell literals so this exercises the launcher's native
        # binder, independently of powershell.exe's own command-line parser.
        def literal(value):
            return "'" + str(value).replace("'", "''") + "'"
        command = '& ' + literal(self.root / 'scripts/android_mcp.ps1')
        command += ''.join(' ' + literal(value) for value in arguments)
        encoded = base64.b64encode(command.encode('utf-16-le')).decode('ascii')
        return subprocess.run(
            [self.powershell, '-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
             '-EncodedCommand', encoded],
            input='{"method":"tools/list","text":"中文"}\n', capture_output=True,
            encoding='utf-8', env=environment, timeout=20)

    def test_stdio_and_json_quotes_unicode_empty_arguments_survive_powershell(self):
        payload = json.dumps({'text': '中文 "quoted" 💡', 'path': 'C:\\folder\\'}, ensure_ascii=False)
        arguments = ['--tool', 'pua_type_text', '--arguments', payload, '', 'C:\\trailing path\\']
        completed = self.launch(arguments)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result['args'], arguments)
        self.assertEqual(result['input'], '{"method":"tools/list","text":"中文"}\n')
        self.assertEqual(result['state'], str(self.home / 'state'))
        self.assertIn('runtime diagnostic', completed.stderr)

    def test_local_adb_fallback_and_explicit_overrides(self):
        local_adb = Path(self.directory.name) / 'local adb.exe'
        local_adb.touch()
        (self.home / 'runtime.json').write_text(json.dumps({'adb': str(local_adb)}), encoding='utf-8')
        try:
            completed = self.launch()
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertEqual(json.loads(completed.stdout)['adb'], str(local_adb))
            completed = self.launch(overrides={'ANDROID_USE_ADB': 'explicit-adb', 'ANDROID_USE_STATE_DIR': 'explicit-state'})
            self.assertEqual(completed.returncode, 0, completed.stderr)
            result = json.loads(completed.stdout)
            self.assertEqual(result['adb'], 'explicit-adb')
            self.assertEqual(result['state'], 'explicit-state')
        finally:
            (self.home / 'runtime.json').unlink()

    def test_missing_dependencies_fail_without_writing_protocol_stdout(self):
        completed = self.launch(overrides={'ANDROID_USE_HOME': str(self.home / 'missing')})
        self.assertNotEqual(completed.returncode, 0)
        self.assertEqual(completed.stdout, '')
        self.assertIn('install_android.ps1', completed.stderr)

    def test_interactive_mcp_replies_before_stdin_closes(self):
        environment = os.environ.copy()
        environment['ANDROID_USE_HOME'] = str(self.home)
        process = subprocess.Popen(
            [self.powershell, '-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
             '-File', str(self.root / 'scripts/android_mcp.ps1')],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            encoding='utf-8', env=environment)
        replies = queue.Queue()
        def read_replies():
            for line in process.stdout:
                replies.put(line)
        reader = threading.Thread(target=read_replies, daemon=True)
        reader.start()
        try:
            for message in ('initialize\n', 'tools/list\n'):
                process.stdin.write(message)
                process.stdin.flush()
                result = json.loads(replies.get(timeout=5))
                self.assertEqual(result['input'], message)
        finally:
            process.stdin.close()
            try:
                process.wait(timeout=10)
            finally:
                if process.poll() is None:
                    process.kill()
            reader.join(timeout=5)
            process.stdout.close()
            error_output = process.stderr.read()
            process.stderr.close()
        self.assertEqual(process.returncode, 0, error_output)

    def test_installer_rejects_npm_shim_before_any_installation(self):
        shim = Path(self.directory.name) / 'stale-codex.cmd'
        marker = Path(self.directory.name) / 'shim-was-run'
        shim.write_text('@echo off\r\necho unsafe > "' + str(marker) + '"\r\n', encoding='ascii')
        completed = subprocess.run(
            [self.powershell, '-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
             '-File', str(ROOT / 'scripts/install_android.ps1'), '-PythonPath', sys.executable,
             '-CodexPath', str(shim)], capture_output=True, encoding='utf-8', timeout=15)
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn('stale npm .cmd/.ps1 shims are not used', completed.stderr)
        self.assertFalse(marker.exists())


if __name__ == '__main__':
    unittest.main()
