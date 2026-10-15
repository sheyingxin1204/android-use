"""Discover optional video tools without running binaries or touching a phone."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server'))
from android_video import executable


class VideoDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory()
        self.root=Path(self.temporary.name)
        self.home=self.root/'isolated home'
        self.home.mkdir()
        self.config=self.home/'runtime.json'
        self.tools={}
        for name in ('scrcpy','ffmpeg'):
            tool=self.root/(name+'.exe')
            tool.touch()
            self.tools[name]=str(tool)
        self.environment=patch.dict(os.environ,{'ANDROID_USE_HOME':str(self.home)},clear=True)
        self.environment.start()

    def tearDown(self):
        self.environment.stop()
        self.temporary.cleanup()

    def save(self,value):
        self.config.write_text(json.dumps(value),encoding='utf-8')

    def test_runtime_configuration_precedes_path_for_both_video_tools(self):
        self.save({**self.tools,'adb':'unrelated-local-setting','unknown':'ignored'})
        with patch('android_video.shutil.which',return_value='path-tool') as which:
            for name,path in self.tools.items():
                self.assertEqual(executable(name),path)
            which.assert_not_called()

    def test_default_home_uses_user_local_share_when_home_override_is_absent(self):
        default=self.root/'.local/share/android-use'
        default.mkdir(parents=True)
        (default/'runtime.json').write_text(json.dumps(self.tools),encoding='utf-8-sig')
        os.environ.pop('ANDROID_USE_HOME')
        with patch('android_video.Path.home',return_value=self.root),patch('android_video.shutil.which') as which:
            self.assertEqual(executable('scrcpy'),self.tools['scrcpy'])
            which.assert_not_called()

    def test_explicit_environment_tool_overrides_runtime_configuration(self):
        self.save(self.tools)
        override=self.root/'other scrcpy.exe'
        override.touch()
        with patch.dict(os.environ,{'ANDROID_USE_SCRCPY':str(override)}),patch('android_video.shutil.which') as which:
            self.assertEqual(executable('scrcpy'),str(override))
            which.assert_not_called()

    def test_invalid_or_empty_environment_override_cannot_silently_select_another_tool(self):
        self.save(self.tools)
        for override in ('',str(self.root/'missing.exe'),str(self.root)):
            with self.subTest(override=override),patch.dict(os.environ,{'ANDROID_USE_SCRCPY':override}), \
                 patch('android_video.shutil.which',return_value=self.tools['scrcpy']) as which:
                self.assertIsNone(executable('scrcpy'))
                which.assert_not_called()

    def test_missing_malformed_or_nonobject_config_falls_back_to_path(self):
        for raw in (None,'{broken','["not a mapping"]','null','42','"text"'):
            with self.subTest(raw=raw):
                if raw is None:
                    if self.config.exists():self.config.unlink()
                else:self.config.write_text(raw,encoding='utf-8')
                with patch('android_video.shutil.which',return_value='path-scrcpy'):
                    self.assertEqual(executable('scrcpy'),'path-scrcpy')

    def test_unusable_configured_paths_fall_back_to_path(self):
        for value in (None,False,12,[],{},'', 'relative-scrcpy.exe',str(self.root),str(self.root/'missing.exe')):
            with self.subTest(value=value):
                self.save({'scrcpy':value})
                with patch('android_video.shutil.which',return_value='path-scrcpy'):
                    self.assertEqual(executable('scrcpy'),'path-scrcpy')

    def test_unknown_fields_do_not_enable_arbitrary_configured_executables(self):
        self.save({'adb':self.tools['scrcpy'],'unknown':self.tools['ffmpeg']})
        with patch('android_video.shutil.which',return_value='path-adb'):
            self.assertEqual(executable('adb'),'path-adb')

    def test_macos_fallback_remains_available_without_path_or_configuration(self):
        self.save({'unknown':'ignored'})
        expected=Path('/opt/homebrew/bin/scrcpy')
        with patch('android_video.shutil.which',return_value=None), \
             patch('android_video.Path.is_file',autospec=True,side_effect=lambda path:path==expected):
            self.assertEqual(executable('scrcpy'),str(expected))


if __name__=='__main__':unittest.main()
