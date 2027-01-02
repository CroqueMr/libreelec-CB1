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
with patch.dict(sys.modules, {'webos': webos, 'xbmc': Mock(), 'xbmcgui': Mock(), 'xbmcvfs': Mock()}):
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
    def test_generic_image_starts_the_service_with_its_websocket_client(self):
        package = (ROOT / 'packages/mediacenter/kodi/package.mk').read_text()
        self.assertIn('PKG_DEPENDS_TARGET+=" websocket-client"', package)
        self.assertIn('-v "service.cb1.remote" "${ADDON_MANIFEST}"', package)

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

    def test_only_one_complete_ethernet_neighbour_of_the_tv_is_eligible(self):
        target = '192.168.1.10'
        mac = 'ac:bc:de:23:45:67'
        other = 'ac:bc:de:23:45:68'
        table = ('192.168.1.1 0x1 0x2 ac:bc:00:11:22:33 * eth0\n'
                 f'{target} 0x1 0x0 {other} * eth0\n'
                 f'{target} 0x1 0x2 ff:ff:ff:ff:ff:ff * eth0\n'
                 f'{target} 0x1 0x2 00:00:00:00:00:00 * eth0\n')
        with patch.object(Path, 'read_text', return_value=table) as arp:
            self.assertEqual(webos.local_mac(target), '')
            arp.return_value += f'{target} 0x1 0x2 {mac.upper()} * wlan0\n'
            self.assertEqual(webos.local_mac(target), mac)
            arp.return_value += f'{target} 0x1 0x2 {other} * eth0\n'
            self.assertEqual(webos.local_mac(target), '')
            arp.side_effect = OSError
            self.assertEqual(webos.local_mac(target), '')

    def test_learn_wol_for_existing_pair_and_keep_manual_override(self):
        self.paired()
        one, two = 'ac:bc:de:23:45:67', 'ac:bc:de:23:45:68'
        with patch.object(webos, 'local_mac', side_effect=(one, '', two)) as query:
            self.tv.remember_mac()
            self.assertEqual(webos.Display(self.tv.path).config['mac'], one)
            self.tv.remember_mac()
            self.assertEqual(self.tv.config['mac'], one)
            self.tv.remember_mac()
            self.assertEqual(self.tv.config['mac'], two)
            self.tv.handle({'command': 'configure', 'name': 'mac', 'value': one})
            self.tv.remember_mac()
            self.assertEqual(self.tv.config['mac'], one)
            self.assertEqual(query.call_count, 3)
        # A stale TV socket can survive standby. Wake must still transmit.
        with patch.object(socket, 'socket') as sock:
            self.tv.wake(False)
            sock.return_value.__enter__.return_value.sendto.assert_called_once_with(
                b'\xff'*6 + bytes.fromhex(one.replace(':', ''))*16, ('255.255.255.255', 9))
        self.tv.ws.recv.return_value = ''
        with self.assertRaises(OSError):
            self.tv.receive()
        self.assertIsNone(self.tv.ws)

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

    def test_remote_continue_uses_native_bookmarks_and_media_type(self):
        rows = [{'movies': [{'movieid': 8, 'title': 'Movie', 'lastplayed': '2026-01-03',
                             'resume': {'position': 85, 'total': 210}},
                            {'movieid': 9, 'resume': {'position': 42, 'total': 42}}]},
                {'episodes': [{'episodeid': 8, 'title': 'Pilot', 'lastplayed': '2026-02-01',
                               'resume': {'position': 29, 'total': 92}}]}]
        with patch.object(remote, 'rpc', side_effect=rows) as call:
            feed = remote.library(dict(command='library', kind='continue'))
        self.assertEqual([(i['kind'], i['item'], i['duration']) for i in feed['items']],
                         [('episode', 8, 92), ('movie', 8, 210)])
        self.assertEqual('inprogress', call.call_args.kwargs['filter']['field'])

    def test_remote_series_specials_and_compact_details(self):
        with patch.object(remote, 'rpc', side_effect=[
                {'tvshows': [{'tvshowid': 7, 'title': 'Show'}]},
                {'seasons': [{'seasonid': 3, 'season': 0, 'label': 'Specials'}]},
                {'episodes': [{'episodeid': 27, 'season': 0, 'episode': 2}]},
                {'episodedetails': {'plot': 'Synopsis', 'file': '/path'}}]) as call:
            def page(kind, **args):
                return remote.library(dict(command='library', kind=kind, **args))
            self.assertEqual(7, page('tvshow')['items'][0]['item'])
            self.assertEqual(7, page('season', showId=7)['items'][0]['showId'])
            self.assertEqual(27, page('episode', showId=7, season=0)['items'][0]['item'])
            self.assertEqual(0, call.call_args.kwargs['season'])
            self.assertEqual(7, call.call_args.kwargs['tvshowid'])
            details = page('episode', item=27)
            self.assertEqual('Synopsis', details['plot'])
            self.assertNotIn('file', details)
            self.assertEqual('VideoLibrary.GetEpisodeDetails', call.call_args.args[0])
            for args in ({'kind': 'season', 'showId': False}, {'kind': 'episode', 'season': 1},
                         {'kind': 'episode', 'showId': 7, 'season': -1}, {'kind': 'movie', 'item': True}):
                with self.assertRaises(ValueError):
                    page(**args)
            for kind in ('season', 'tvshow', 'continue'):
                with self.assertRaises(ValueError):
                    remote.library(dict(command='open', kind=kind, item=7, resume=False))
            self.assertEqual(4, call.call_count)

    def test_music_tracks_are_ordered_and_open_by_database_id(self):
        data = {'songs': [{'songid': 42, 'label': 'Two', 'artist': ['Duo'], 'album': 'One',
                          'duration': 131, 'file': '/local/path.flac'}], 'limits': {'total': 4}}
        with patch.object(remote, 'rpc', return_value=data) as rpc:
            rows = remote.library(dict(command='library', kind='song', parent='album', item=7))
            self.assertEqual({'albumid': 7}, rpc.call_args.kwargs['filter'])
            self.assertEqual('track', rpc.call_args.kwargs['sort']['method'])
            self.assertEqual(4, rows['total'])
            track = rows['items'][0]
            self.assertEqual((42, 'Duo', 131), (track['item'], track['artist'], track['duration']))
            self.assertNotIn('/local', json.dumps(rows))
            remote.library(dict(command='open', kind='song', item=track['item']))
            rpc.assert_called_with('Player.Open', item={'songid': 42})
            for bad in (True, 0, '42', '/local/path.flac'):
                with self.assertRaises(ValueError):
                    remote.library(dict(command='open', kind='song', item=bad))

    def test_music_playlists_are_local_and_stable_across_reordering(self):
        with patch.object(remote.xbmcvfs, 'listdir', return_value=([], ['Set.m3u', 'ignore.txt'])) as ls, \
                patch.object(remote, 'rpc') as rpc:
            items = remote.library(dict(command='library', kind='playlist'))['items']
            self.assertEqual(['Set'], [x['title'] for x in items])
            ls.return_value = ([], ['Another.m3u', 'Set.m3u'])
            remote.library(dict(command='open', kind='playlist', item=items[0]['item']))
            rpc.assert_called_once_with('Player.Open', item={'file': 'special://musicplaylists/Set.m3u'})
            with self.assertRaises(ValueError):
                remote.library(dict(command='open', kind='playlist', item='../Set.m3u'))

    def test_library_filter_and_open(self):
        replies = [{'result': {'episodes': [{'episodeid': 87, 'title': 'Pilot', 'resume': {'position': 324}}],
                               'limits': {'total': 1}}}, {'result': 'OK'}]
        remote.xbmc.executeJSONRPC.side_effect = list(map(json.dumps, replies))
        first = remote.library(dict(command='library', kind='episode', query='Star'))
        self.assertEqual(324, first['items'][0]['resume'])
        self.assertIsNone(first['items'][0]['cover'])
        args = json.loads(remote.xbmc.executeJSONRPC.call_args.args[0])
        self.assertIn('art', args['params']['properties'])
        self.assertNotIn('year', args['params']['properties'])
        self.assertEqual(['title', 'tvshow'], [x['field'] for x in args['params']['filter']['or']])
        remote.library(dict(command='open', kind='episode', item=87, resume=True))
        args = json.loads(remote.xbmc.executeJSONRPC.call_args.args[0])
        self.assertEqual({'item': {'episodeid': 87}, 'options': {'resume': True}}, args['params'])
        for invalid in ({'kind': 'file'}, {'item': 0}, {'item': True}, {'resume': 'true'}):
            with self.assertRaises(ValueError):
                remote.library({**dict(command='open', kind='movie', item=41, resume=True), **invalid})
        self.assertEqual(2, remote.xbmc.executeJSONRPC.call_count)

    def test_library_uses_series_poster_before_episode_still(self):
        cache = self.tv.path.parent
        cached = cache / 'd' / 'deadbeef.jpg'
        cached.parent.mkdir()
        series = 'image://%2fstorage%2fSeries%2fShow%20A%2fposter.jpg/'
        with (patch.object(remote.xbmcvfs, 'translatePath', return_value=str(cache)),
              patch.object(remote.xbmc, 'getCacheThumbName', return_value='deadbeef.tbn') as key,
              patch.object(remote.xbmcvfs, 'File') as load,
              patch.object(remote, 'thumbnail', return_value='small cover') as resize):
            load.return_value.close.side_effect = cached.touch
            art = {'tvshow.poster': series, 'thumb': 'still.jpg'}
            self.assertEqual('small cover', remote.library_cover(art))
            self.assertEqual('small cover', remote.library_cover(art))
            key.assert_called_with('/storage/Series/Show A/poster.jpg')
            load.assert_called_once_with(series)
            resize.assert_called_with(cached, cached.stat().st_mtime_ns, False)
            self.assertEqual('small cover', remote.library_cover(art, large=True))
            resize.assert_called_with(cached, cached.stat().st_mtime_ns, True)
            resize.side_effect = OSError('unreadable')
            self.assertIsNone(remote.library_cover({'poster': series}))

    def test_missing_network_poster_does_not_fetch_or_break_search(self):
        with (patch.object(remote.xbmcvfs, 'translatePath', return_value=str(self.tv.path.parent)),
              patch.object(remote.xbmc, 'getCacheThumbName', return_value='deadbeef.tbn'),
              patch.object(remote.xbmcvfs, 'File') as load):
            for url in ('https%3a%2f%2fexample.org', 'smb%3a%2f%2fmedia', '%2f%2fmedia'):
                self.assertIsNone(remote.library_cover({'poster': 'image://' + url + '%2fposter.jpg/'}))
            load.assert_not_called()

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
        self.assertNotIn("credentials:'omit'", js)
        self.assertIn("credentials:'same-origin'", js)
        self.assertIn("location.replace('/cb1/?remote=1')", js)
        self.assertIn("path == REMOTE_API && !request.webserver->HasStudioSession(request)", handler)
        self.assertIn("location.replace('/cb1/remote/')", (ui / 'studio.js').read_text(encoding='utf-8'))
        self.assertNotIn('password', (ui / 'remote.html').read_text(encoding='utf-8'))
        for call in ("'capture'", "'videoAnalyzer'", "'previewQuick'", 'jsonrpc'):
            self.assertNotIn(call, js)
        self.assertIn('document.hidden', js)
