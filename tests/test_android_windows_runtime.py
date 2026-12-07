"""Real host primitives and Android 17 metadata failure regressions; no phone."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'server'))
from android_client import AndroidClient, AndroidError, adb_path
from android_clipboard import _dib
from android_video import dependencies
from platform_runtime import WINDOWS, lock_file, unlock_file, pipe_ready, subprocess_options


class HostRuntimeTests(unittest.TestCase):
    def test_second_process_cannot_take_a_live_operation_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'operation.lock'
            with path.open('a') as stream:
                lock_file(stream)
                program='''import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from platform_runtime import lock_file
with Path(sys.argv[2]).open('a') as stream:
    try:lock_file(stream,blocking=False)
    except BlockingIOError:print('busy')
    else:print('acquired')
'''
                command=[sys.executable,'-c',program,str(ROOT/'server'),str(path)]
                blocked=subprocess.run(command,capture_output=True,text=True,timeout=5,**subprocess_options())
                self.assertEqual((blocked.returncode,blocked.stdout.strip()),(0,'busy'),blocked.stderr)
                unlock_file(stream)
                acquired=subprocess.run(command,capture_output=True,text=True,timeout=5,**subprocess_options())
                self.assertEqual((acquired.returncode,acquired.stdout.strip()),(0,'acquired'),acquired.stderr)

    def test_real_pipe_readiness_times_out_then_reads_and_detects_eof(self):
        child=subprocess.Popen([sys.executable,'-u','-c','import time;time.sleep(.3);print("frame");time.sleep(.1)'],
                               stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,**subprocess_options())
        try:
            self.assertFalse(pipe_ready(child.stdout,.02))
            self.assertTrue(pipe_ready(child.stdout,3))
            self.assertEqual(child.stdout.readline().strip(),b'frame')
            child.wait(timeout=3)
            self.assertTrue(pipe_ready(child.stdout,.1))
            self.assertEqual(child.stdout.read(),b'')
        finally:
            if child.poll() is None:child.kill();child.wait(timeout=3)
            child.stdout.close()

    @unittest.skipUnless(WINDOWS,'Windows SDK path and process flags')
    def test_windows_sdk_adb_discovery_and_hidden_process_flags(self):
        with tempfile.TemporaryDirectory() as directory:
            adb=Path(directory)/'Android/Sdk/platform-tools/adb.exe'
            adb.parent.mkdir(parents=True);adb.touch()
            with patch.dict(os.environ,{'LOCALAPPDATA':directory,'USERPROFILE':directory},clear=True),patch('android_client.shutil.which',return_value=None):
                self.assertEqual(adb_path(),str(adb))
            normal=subprocess_options();worker=subprocess_options(detached=True)
            self.assertTrue(normal['creationflags']&subprocess.CREATE_NO_WINDOW)
            self.assertTrue(worker['creationflags']&subprocess.DETACHED_PROCESS)
            self.assertTrue(worker['startupinfo'].dwFlags&subprocess.STARTF_USESHOWWINDOW)

    def test_adb_shell_uses_android_quoting_and_never_inherits_mcp_stdin(self):
        client=AndroidClient('usb',adb='adb')
        done=Mock(returncode=0,stdout=b'ok',stderr=b'')
        with patch('android_client.subprocess.run',return_value=done) as run:
            self.assertEqual(client.command(['shell','echo','space and $literal']), 'ok')
        self.assertEqual(run.call_args.args[0],['adb','-s','usb','shell',"echo 'space and $literal'"])
        self.assertEqual(run.call_args.kwargs['stdin'],subprocess.DEVNULL)
        self.assertNotIn('shell',run.call_args.kwargs)

    def test_windows_scrcpy_distribution_finds_adjacent_server(self):
        with tempfile.TemporaryDirectory() as directory:
            scrcpy=Path(directory)/'scrcpy.exe';scrcpy.touch()
            jar=Path(directory)/'scrcpy-server';jar.touch()
            ffmpeg=Path(directory)/'ffmpeg.exe';ffmpeg.touch()
            with patch.dict(os.environ,{'ANDROID_USE_SCRCPY':str(scrcpy),'ANDROID_USE_FFMPEG':str(ffmpeg)},clear=True), \
                 patch('android_video.subprocess.check_output',return_value='scrcpy 3.3.4 <https://github.com/Genymobile/scrcpy>\n'):
                actual=dependencies()
                self.assertTrue(Path(actual[0]).samefile(jar))
                self.assertEqual(actual[1],'3.3.4')
                self.assertTrue(Path(actual[2]).samefile(ffmpeg))

    def test_home_override_and_utf8_widget_work_in_fresh_stdio_server(self):
        with tempfile.TemporaryDirectory() as directory:
            env={**os.environ,'ANDROID_USE_HOME':directory,'PYTHONUTF8':'0'}
            env.pop('ANDROID_USE_STATE_DIR',None)

            def rpc(*requests):
                wire=''.join(json.dumps({'jsonrpc':'2.0','id':index,**request})+'\n'
                             for index,request in enumerate(requests,1))
                done=subprocess.run([sys.executable,str(ROOT/'server/android_use.py')],input=wire,
                                    encoding='utf-8',capture_output=True,timeout=8,env=env,**subprocess_options())
                self.assertEqual(done.returncode,0,done.stderr)
                replies=[json.loads(line) for line in done.stdout.splitlines()]
                self.assertEqual(len(replies),len(requests),done.stdout)
                for reply in replies:self.assertNotIn('error',reply)
                return [reply['result'] for reply in replies]

            initialized,resources=rpc({'method':'initialize'},{'method':'resources/list'})
            server=initialized['serverInfo']
            self.assertEqual(server['name'],'android-use')
            [resource]=resources['resources']
            self.assertEqual(resource['uri'],f"ui://android-use/screen-{server['version']}.html")
            [read]=rpc({'method':'resources/read','params':{'uri':resource['uri']}})
            [widget]=read['contents']
            self.assertEqual(widget['uri'],resource['uri'])
            self.assertIn('data-platform="android"',widget['text'])
            self.assertIn('截图',widget['text'])
            self.assertTrue((Path(directory)/'state').is_dir())

    def test_clipboard_dib_has_native_dimensions_without_bmp_file_header(self):
        from PIL import Image
        image=io.BytesIO();Image.new('RGBA',(3,7),(20,30,40,255)).save(image,format='PNG')
        dib=_dib(image.getvalue())
        self.assertNotEqual(dib[:2],b'BM')
        self.assertEqual(int.from_bytes(dib[4:8],'little'),3)
        self.assertEqual(int.from_bytes(dib[8:12],'little'),7)
        self.assertEqual(int.from_bytes(dib[14:16],'little'),24)


class Android17MetadataTests(unittest.TestCase):
    ERROR={'code':-32001,'message':'java.lang.IllegalStateException: ApplicationSharedMemory not initialized'}
    XML='<hierarchy rotation="0"><node package="com.android.settings" bounds="[0,0][1256,2760]"/></hierarchy>'
    ACTIVITY='    topResumedActivity=ActivityRecord{91911695 u0 com.android.settings/.Settings$MoreSystemSettingsActivity t6640}\n'

    def client(self,error=None,xml=None,size='Physical size: 1256x2760',activity=None):
        client=AndroidClient('usb',adb='adb');client.port=1234
        first=Mock(status=200);first.read.return_value=json.dumps({'error':error or self.ERROR}).encode()
        second=Mock(status=200);second.read.return_value=json.dumps({'result':xml or self.XML}).encode()
        connections=[Mock(),Mock()]
        connections[0].getresponse.return_value=first;connections[1].getresponse.return_value=second
        client.command=Mock(side_effect=[size,self.ACTIVITY if activity is None else activity])
        return client,connections

    def test_known_framework_defect_uses_checked_geometry_and_foreground(self):
        client,connections=self.client()
        with patch('android_client.http.client.HTTPConnection',side_effect=connections):
            self.assertEqual(client.rpc('deviceInfo'),{'displayWidth':1256,'displayHeight':2760,'displayRotation':0,
                                                      'currentPackageName':'com.android.settings','metadataSource':'adb-android17'})
        self.assertEqual(client.mutations,0)
        self.assertEqual(len(client.records),2)

    def test_override_and_rotated_display_use_native_action_coordinates(self):
        client,connections=self.client(xml=self.XML.replace('rotation="0"','rotation="1"'),
                                       size='Physical size: 1256x2760\nOverride size: 1080x2400')
        with patch('android_client.http.client.HTTPConnection',side_effect=connections):result=client.rpc('deviceInfo')
        self.assertEqual((result['displayWidth'],result['displayHeight'],result['displayRotation']),(2400,1080,1))

    def test_other_rpc_errors_and_action_errors_never_use_metadata_fallback(self):
        for method,error in [('deviceInfo',{'message':'java.lang.IllegalStateException: unrelated failure'}),('click',self.ERROR)]:
            with self.subTest(method=method):
                client,connections=self.client(error=error)
                with patch('android_client.http.client.HTTPConnection',side_effect=connections):
                    with self.assertRaises(AndroidError) as failure:client.rpc(method,mutation=method=='click')
                self.assertEqual(failure.exception.code,'automation_error')
                self.assertEqual(failure.exception.uncertain,method=='click')
                client.command.assert_not_called()

    def test_unverified_bounds_rotation_or_foreground_stop_the_operation(self):
        for kwargs in ({'size':'Physical size: 999999x2760'},
                       {'xml':self.XML.replace('rotation="0"','rotation="8"')},
                       {'activity':self.ACTIVITY.replace('com.android.settings/','com.unseen.app/')},
                       {'activity':self.ACTIVITY+self.ACTIVITY.replace('com.android.settings/','com.other.app/')},
                       {'activity':''}):
            with self.subTest(kwargs=kwargs):
                client,connections=self.client(**kwargs)
                with patch('android_client.http.client.HTTPConnection',side_effect=connections):
                    with self.assertRaises(AndroidError) as failure:client.rpc('deviceInfo')
                self.assertEqual(failure.exception.code,'device_metadata_unavailable')
                self.assertEqual(client.mutations,0)


if __name__=='__main__':unittest.main()
