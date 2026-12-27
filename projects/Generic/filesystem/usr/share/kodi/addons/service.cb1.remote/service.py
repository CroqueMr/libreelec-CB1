# SPDX-License-Identifier: GPL-2.0-or-later
"""Local CB1 companion, accessible through Kodi's authenticated Studio handler."""
import base64
import json
import os
import socket
import time
from pathlib import Path

import xbmc
import xbmcvfs

from webos import Display, Unavailable


def rpc(method, **params):
    response = json.loads(xbmc.executeJSONRPC(json.dumps(
        {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params})))
    if 'error' in response:
        raise Unavailable('library-unavailable')
    return response['result']


def library(req):
    kind = req.get('kind')
    if kind not in ('movie', 'episode'):
        raise ValueError('kind')
    key = kind + 'id'
    if req['command'] == 'open':
        item = req['item']
        if type(item) is not int or item <= 0 or type(req.get('resume')) is not bool:
            raise ValueError('item')
        rpc('Player.Open', item={key: item}, options={'resume': req['resume']})
        return {}
    query, start = req.get('query', ''), req.get('start', 0)
    if not isinstance(query, str) or len(query) > 120 or type(start) is not int or not 0 <= start <= 100000:
        raise ValueError('filter')
    fields = ['title', 'resume', 'runtime']
    fields += ['showtitle', 'season', 'episode'] if kind == 'episode' else ['year']
    args = {'properties': fields, 'limits': {'start': start, 'end': start + 24},
            'sort': {'method': 'dateadded', 'order': 'descending'}}
    if query:
        rule = {'field': 'title', 'operator': 'contains', 'value': query}
        args['filter'] = {'or': [rule, {**rule, 'field': 'tvshow'}]} if kind == 'episode' else rule
    data = rpc('VideoLibrary.Get' + kind.title() + 's', **args)
    items = [{'item': row[key], 'title': row.get('title', row.get('label', ''))[:160],
              'show': row.get('showtitle', '')[:100], 'season': row.get('season'),
              'episode': row.get('episode'), 'year': row.get('year'),
              'duration': row.get('runtime'), 'resume': row.get('resume', {}).get('position', 0)}
             for row in data.get(kind + 's', [])]
    return {'items': items, 'total': data.get('limits', {}).get('total', len(items))}


def poster():
    # Only use Kodi's local cache. No video capture, SMB access or outbound URL.
    root = Path(xbmcvfs.translatePath('special://profile/Thumbnails/'))
    for tag in ('VideoPlayer.Art(poster)', 'VideoPlayer.Cover'):
        url = xbmc.getInfoLabel(tag)
        if not url:
            continue
        key = xbmc.getCacheThumbName(url).split('.')[0]
        for fmt in ('jpg', 'png'):
            image = root / key[0] / (key + '.' + fmt)
            if image.is_file():
                with image.open('rb') as f:
                    data = f.read(700001)
                if len(data) <= 700000 and data.startswith((b'\xff\xd8', b'\x89PNG')):
                    mime = 'jpeg' if fmt == 'jpg' else 'png'
                    return {'poster': 'data:image/' + mime + ';base64,' + base64.b64encode(data).decode()}
    return {}


def access_enabled(tv):
    # The keyboard shortcut and power automation run outside the HTTP handler.
    if xbmc.getCondVisibility('System.GetBool(dvbridge.studio)'):
        return True
    tv.switch_until = 0
    if tv.ws or tv.pending:
        tv.close()
    return False


def dispatch(tv, req):
    if not isinstance(req, dict) or req.get('op') != 'remoteService':
        raise ValueError('request')
    if not access_enabled(tv):
        raise Unavailable('remote-disabled')
    if req.get('command') in ('library', 'open'):
        return library(req)
    if req.get('command') == 'poster':
        return poster()
    return tv.handle(req)


def serve(conn, tv):
    conn.settimeout(.75)
    try:
        msg = conn.recv(4097)
        if not msg or len(msg) > 4096:
            return
        result = {**dispatch(tv, json.loads(msg)), 'ok': True}
    except (ValueError, KeyError, TypeError):
        result = {'ok': False, 'reason': 'invalid-request'}
    except Unavailable as error:
        result = {'ok': False, 'reason': str(error)}
    except Exception:
        tv.close()
        result = {'ok': False, 'reason': 'tv-offline'}
    payload = json.dumps({**result, 'version': 1}, ensure_ascii=False).encode()
    for pos in range(0, len(payload), 49152):
        conn.sendall(payload[pos:pos + 49152])


def run():
    monitor = xbmc.Monitor()
    tv = Display(xbmcvfs.translatePath('special://profile/addon_data/service.cb1.remote/display.json'))
    path = Path(xbmcvfs.translatePath('special://temp/cb1-remote.sock'))
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as server:
        path.unlink(missing_ok=True)
        server.bind(str(path))
        os.chmod(path, 0o600)
        server.listen(4)
        server.settimeout(.5)
        try:
            if tv.config['enabled'] and tv.config.get('key') and tv.config['wake'] and access_enabled(tv):
                try:
                    if tv.connected():
                        if tv.config['source']:
                            tv.request('tv/switchInput', {'inputId': tv.config['port']})
                    else:
                        tv.wake(tv.config['source'])
                except Unavailable:
                    tv.close()
                except Exception:
                    tv.close()
                    if tv.config['mac'] and not tv.blocked:
                        try:
                            tv.wake(tv.config['source'])
                        except OSError:
                            pass
            while not monitor.abortRequested():
                if (tv.ws or tv.pending or tv.switch_until) and access_enabled(tv):
                    if tv.pending and time.monotonic() > tv.pending[2]:
                        tv.close()
                    if tv.switch_until:
                        try:
                            tv.tick()
                        except Exception:
                            tv.close()
                try:
                    conn, _ = server.accept()
                    with conn:
                        serve(conn, tv)
                except (socket.timeout, OSError):
                    continue
        finally:
            path.unlink(missing_ok=True)
            try:
                if (tv.config['enabled'] and tv.config.get('key') and tv.config['sleep']
                        and access_enabled(tv) and tv.connected() and tv.snapshot()['input'] == tv.config['port']):
                    tv.request('system/turnOff')
            except Exception:
                pass
            tv.close()


if __name__ == '__main__':
    run()
