# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the shipping add-on with a local Kodi and webOS test double."""
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
ADDON = ROOT / 'projects/Generic/filesystem/usr/share/kodi/addons/service.cb1.remote'


def load(name):
    spec = importlib.util.spec_from_file_location(name, ADDON / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    # Keep Python bytecode out of the system add-on copied into the image.
    with patch.object(sys, 'dont_write_bytecode', True):
        spec.loader.exec_module(module)
    return module


webos = load('webos')
with patch.dict(sys.modules, {'webos': webos, 'xbmc': Mock(), 'xbmcvfs': Mock()}):
    remote = load('service')


class Companion(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tv = webos.Display(Path(tmp.name) / 'display.json')
        self.tv.request = Mock()
        remote.xbmc.reset_mock()
        remote.xbmc.getCondVisibility.return_value = True

    def paired(self):
        self.tv.config.update(enabled=True, address='192.168.1.10', certificate='example', key='private')
        self.tv.ws = Mock()

    def test_shared_switch_blocks_local_commands_and_cancels_pending_tv_work(self):
        self.paired()
        self.tv.config['shortcut'] = True
        self.tv.switch_until = time.monotonic() + 10
        self.tv.pending = ('192.168.1.10', 'example', time.monotonic() + 60)
        connection = self.tv.ws
        remote.xbmc.getCondVisibility.return_value = False
        for command in ('shortcut', 'input', 'wake', 'standby', 'pair', 'status', 'open', 'library'):
            with self.assertRaisesRegex(webos.Unavailable, 'remote-disabled'):
                remote.dispatch(self.tv, dict(op='remoteService', command=command))
        remote.xbmc.getCondVisibility.assert_called_with('System.GetBool(dvbridge.studio)')
        connection.shutdown.assert_called_once()
        self.assertFalse(self.tv.switch_until)
        self.assertIsNone(self.tv.pending)
        self.tv.request.assert_not_called()
        remote.xbmc.executeJSONRPC.assert_not_called()
        remote.xbmc.getCondVisibility.return_value = True
        public = remote.dispatch(self.tv, dict(op='remoteService', command='config'))
        self.assertTrue(public['paired'])
        self.assertNotIn('key', public)

    def test_power_sync_checks_shared_switch_at_start_and_shutdown(self):
        self.paired()
        self.tv.config.update(wake=True, source=True, sleep=True, port='HDMI_2')
        self.tv.connected = Mock(return_value=True)
        self.tv.snapshot = Mock(return_value={'input': 'HDMI_2'})
        remote.xbmc.Monitor.return_value.abortRequested.return_value = True
        switch = ('tv/switchInput', {'inputId': 'HDMI_2'})
        standby = ('system/turnOff',)
        for start, stop, expected in ((False, False, []), (True, False, [switch]),
                                      (True, True, [switch, standby])):
            self.tv.request.reset_mock()
            with (patch.object(remote, 'Display', return_value=self.tv),
                  patch.object(remote.xbmcvfs, 'translatePath', return_value=str(self.tv.path.with_suffix('.sock'))),
                  patch.object(remote, 'socket'), patch.object(remote, 'os'),
                  patch.object(remote.xbmc, 'getCondVisibility', side_effect=[start, stop])):
                remote.run()
            self.assertEqual([call.args for call in self.tv.request.call_args_list], expected)

    def test_disabled_means_no_tv_access(self):
        self.tv.connect = Mock()
        for op in ('pair', 'status', 'volume', 'standby', 'wake', 'input', 'shortcut', 'picture'):
            with self.assertRaisesRegex(webos.Unavailable, 'lg-disabled'):
                self.tv.handle({'command': op})
        self.tv.connect.assert_not_called()
        self.tv.request.assert_not_called()
        self.assertNotIn('key', self.tv.public())

    def test_lan_only(self):
        for addr in ('127.0.0.1', '8.8.8.8', 'localhost', '192.168.1.4:9000', '169.254.1.2'):
            with self.assertRaises(ValueError):
                webos.private_ip(addr)
        self.assertEqual('192.168.2.90', webos.private_ip('192.168.2.90'))

    @unittest.skipUnless(hasattr(os, 'O_NOFOLLOW'), 'Linux filesystem')
    def test_pair_and_reconnect(self):
        self.tv.handle({'command': 'configure', 'name': 'enabled', 'value': True})
        socket_client = Mock()
        socket_client.sock.getpeercert.return_value = b'first'
        socket_client.recv.side_effect = [
            '{"type":"response"}',
            '{"type":"registered","payload":{"client-key":"private"}}'
        ]
        ws = Mock(WebSocketTimeoutException=TimeoutError)
        ws.create_connection.return_value = socket_client
        with patch.dict(sys.modules, {'websocket': ws}):
            self.tv.request.return_value = {'modelName': 'OLED'}
            self.assertTrue(self.tv.handle({'command': 'pair', 'value': '192.168.1.10'})['pending'])
            self.assertTrue(self.tv.handle({'command': 'status'})['pending'])
            public = self.tv.handle({'command': 'status'})
            self.assertTrue(public['paired'])
            self.assertNotIn('private', json.dumps(public))
            self.assertNotIn('certificate', public)
            self.assertEqual(0o600, self.tv.path.stat().st_mode & 0o777)
            self.tv.close()
            socket_client.send.reset_mock()
            socket_client.sock.getpeercert.return_value = b'replacement'
            with self.assertRaisesRegex(webos.Unavailable, 'tv-changed'):
                self.tv.connect('192.168.1.10')
            socket_client.send.assert_not_called()
            self.assertTrue(self.tv.public()['revoked'])
            self.tv.handle({'command': 'forget'})
            self.assertFalse(self.tv.path.exists())

    def test_input_only_when_requested(self):
        self.paired()
        with self.assertRaisesRegex(webos.Unavailable, 'shortcut-off'):
            self.tv.handle({'command': 'shortcut'})
        self.tv.config['shortcut'] = True
        self.tv.handle({'command': 'shortcut'})
        self.tv.tick()
        self.tv.tick()
        self.tv.request.assert_called_once_with('tv/switchInput', {'inputId': 'HDMI_1'})
        self.tv.switch_until = time.monotonic() - 1
        self.tv.tick()
        self.assertFalse(self.tv.switch_until)
        self.tv.request.assert_called_once()

    def test_change_only_on_original_input_and_mode(self):
        self.paired()
        current = {'picture': {'backlight': {'min': 0, 'max': 100, 'value': 60}},
                   'context': ['192.168.1.10', 'hdmi1', 'cinema']}
        after = {**current, 'picture': {'backlight': {'min': 0, 'max': 100, 'value': 65}}}
        self.tv.snapshot = Mock(return_value=current)
        req = dict(command='picture', name='backlight', context=current['context'], expected=60, value=65)
        for override in ({'expected': 62}, {'name': 'invalid'}, {'context': ['192.168.1.10', 'hdmi2', 'cinema']}):
            with self.assertRaisesRegex(webos.Unavailable, 'picture-changed'):
                self.tv.handle({**req, **override})
        for v in (None, -1, 101, False):
            with self.assertRaises(ValueError):
                self.tv.handle({**req, 'value': v})
        self.tv.request.assert_not_called()
        with self.assertRaisesRegex(webos.Unavailable, 'not-confirmed'):
            self.tv.handle(req)
        self.assertIsNone(self.tv.last)
        self.tv.snapshot.side_effect = [current, after, after, current]
        self.assertTrue(self.tv.handle(req)['undo'])
        self.assertEqual(self.tv.handle({'command': 'undo'})['picture'], current['picture'])
        self.assertIsNone(self.tv.last)

    def test_library_filter_and_open(self):
        replies = [{'result': {'episodes': [{'episodeid': 87, 'title': 'Pilot', 'resume': {'position': 324}}],
                               'limits': {'total': 1}}}, {'result': 'OK'}]
        remote.xbmc.executeJSONRPC.side_effect = list(map(json.dumps, replies))
        first = remote.library(dict(command='library', kind='episode', query='Star'))
        self.assertEqual(324, first['items'][0]['resume'])
        args = json.loads(remote.xbmc.executeJSONRPC.call_args.args[0])
        self.assertNotIn('year', args['params']['properties'])
        self.assertEqual(['title', 'tvshow'], [x['field'] for x in args['params']['filter']['or']])
        remote.library(dict(command='open', kind='episode', item=87, resume=True))
        args = json.loads(remote.xbmc.executeJSONRPC.call_args.args[0])
        self.assertEqual({'item': {'episodeid': 87}, 'options': {'resume': True}}, args['params'])
        for invalid in ({'kind': 'file'}, {'item': 0}, {'item': True}, {'resume': 'true'}):
            with self.assertRaises(ValueError):
                remote.library({**dict(command='open', kind='movie', item=41, resume=True), **invalid})
        self.assertEqual(2, remote.xbmc.executeJSONRPC.call_count)

    @unittest.skipUnless(hasattr(socket, 'AF_UNIX') and hasattr(socket, 'SOCK_SEQPACKET'),
                         'Requires a Unix sequenced-packet socket')
    def test_poster_chunking(self):
        poster = 'x' * 930000
        server, client = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        with server, client, patch.object(remote, 'poster', return_value={'poster': poster}):
            client.sendall(b'{"op":"remoteService","command":"poster"}')
            client.settimeout(3)
            with ThreadPoolExecutor(max_workers=1) as pool:
                reading = pool.submit(lambda: b''.join(iter(lambda: client.recv(49152), b'')))
                remote.serve(server, self.tv)
                server.shutdown(socket.SHUT_WR)
                self.assertEqual(poster, json.loads(reading.result())['poster'])

    @unittest.skipUnless(os.environ.get('KODI_NATIVE_SOURCE_TREE'), 'Requires Kodi source')
    def test_remote_is_local_scoped_and_capture_free(self):
        kodi = Path(os.environ['KODI_NATIVE_SOURCE_TREE'])
        root = kodi / 'xbmc/network/httprequesthandler'
        handler = (root / 'HTTPStudioHandler.cpp').read_text(encoding='utf-8')
        self.assertIn('path == REMOTE_API && !LocalRemotePeer(request)', handler)
        self.assertIn('if (!CB1::Studio::RemoteOperation(op))', handler)
        self.assertIn('path == "/cb1/api" && !request.webserver->HasStudioSession(request)', handler)
        self.assertIn('op.starts_with("remote") && !m_request.webserver->HasStudioSession(m_request)', handler)
        self.assertIn('return CB1::Studio::RemoteService(request);', handler)
        native = (root / 'CB1StudioRemote.cpp').read_text(encoding='utf-8')
        for guard in ('IsInputHidden()', 'IsPassthrough()', 'PlaybackOpenSerial()', 'CurvePreviewToken()'):
            self.assertIn(guard, native)
        ui = kodi / 'system/cb1-studio'
        self.assertNotIn('studio.js', (ui / 'remote.html').read_text(encoding='utf-8'))
        js = (ui / 'remote.js').read_text(encoding='utf-8')
        self.assertIn("fetch('/cb1/remote/api'", js)
        self.assertIn("credentials:'omit'", js)
        self.assertNotIn('password', (ui / 'remote.html').read_text(encoding='utf-8'))
        for call in ("'capture'", "'videoAnalyzer'", "'previewQuick'", 'jsonrpc'):
            self.assertNotIn(call, js)
        self.assertIn('document.hidden', js)
