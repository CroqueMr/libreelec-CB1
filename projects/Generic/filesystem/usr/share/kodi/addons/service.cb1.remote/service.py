# SPDX-License-Identifier: GPL-2.0-or-later
"""Local CB1 companion, accessible through Kodi's authenticated Studio handler."""
import base64
from functools import lru_cache
from io import BytesIO
import json
import os
import socket
import time
from pathlib import Path
from urllib.parse import unquote

import xbmc
import xbmcvfs
import xbmcgui

from webos import Display, Unavailable


def rpc(method, **params):
    response = json.loads(xbmc.executeJSONRPC(json.dumps(
        {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params})))
    if 'error' in response:
        raise Unavailable('library-unavailable')
    return response['result']


LIBRARY_TYPES = {'movie': 'Movie', 'episode': 'Episode', 'tvshow': 'TVShow', 'season': 'Season'}


def library_item(row, kind, show=None):
    resume = row.get('resume') or {}
    year = row.get('year') or (row.get('firstaired') or '')[:4]
    return {'kind': kind, 'item': row.get(kind + 'id'), 'title': (row.get('title') or row.get('label', ''))[:160],
            'show': row.get('showtitle', '')[:100], 'showId': row.get('tvshowid', show),
            'season': row.get('season'), 'episode': row.get('episode'), 'year': year,
            'duration': resume.get('total') or row.get('runtime'), 'resume': resume.get('position', 0),
            'watched': row.get('playcount', 0) > 0, 'cover': library_cover(row.get('art') or {})}


MUSIC = {'artist': 'Artists', 'album': 'Albums', 'genre': 'Genres', 'song': 'Songs',
         'recent': 'RecentlyAddedAlbums', 'playlist': 'Playlists'}
PLAYLISTS = 'special://musicplaylists/'


def music_playlists():
    # Keep paths local. Indices would silently change when a list is renamed.
    import hashlib
    _, names = xbmcvfs.listdir(PLAYLISTS)
    return {hashlib.sha256(name.encode()).hexdigest()[:24]: name for name in sorted(names)
            if '/' not in name and '\\' not in name and name.lower().endswith(('.m3u', '.m3u8', '.pls'))}


def music_library(req):
    kind, parent, item = req['kind'], req.get('parent'), req.get('item')
    if req['command'] == 'open':
        if kind == 'playlist' and isinstance(item, str) and item in (lists := music_playlists()):
            rpc('Player.Open', item={'file': PLAYLISTS + lists[item]})
        elif kind in ('album', 'song') and type(item) is int and item > 0:
            rpc('Player.Open', item={kind + 'id': item})
        else:
            raise ValueError('item')
        return {}

    query, start = req.get('query', ''), req.get('start', 0)
    if not isinstance(query, str) or len(query) > 120 or type(start) is not int or not 0 <= start <= 100000:
        raise ValueError('filter')
    if kind == 'playlist':
        entries = [{'kind': kind, 'item': key, 'music': True, 'title': Path(name).stem[:160]}
                   for key, name in music_playlists().items() if query.casefold() in name.casefold()]
        return {'items': entries[start:start + 24], 'total': len(entries)}

    media = 'album' if kind == 'recent' else kind
    fields = {'song': ['artist', 'album', 'duration', 'track'], 'album': ['artist', 'year']}
    args = {'properties': ['thumbnail'] + fields.get(media, []),
            'limits': {'start': start, 'end': start + 24}}
    if parent == 'playlist':
        if kind != 'song' or not isinstance(item, str) or item not in (lists := music_playlists()):
            raise ValueError('item')
        data = rpc('Files.GetDirectory', directory=PLAYLISTS + lists[item], media='music', **args)
        rows = data.get('files', [])
    else:
        if parent is not None:
            if ((parent, kind) not in (('artist', 'album'), ('album', 'song'), ('genre', 'song'))
                    or type(item) is not int or item <= 0):
                raise ValueError('parent')
            args['filter'] = {parent + 'id': item}
        elif query and kind not in ('genre', 'recent'):
            field = {'artist': 'artist', 'album': 'album', 'song': 'title'}[kind]
            args['filter'] = {'field': field, 'operator': 'contains', 'value': query}
        if kind != 'recent':
            args['sort'] = {'method': 'track' if parent == 'album' else 'label', 'order': 'ascending'}
        data = rpc('AudioLibrary.Get' + MUSIC[kind], **args)
        rows = data.get(media + 's', [])
    entries = []
    for row in rows:
        key = row.get(media + 'id', row.get('id'))
        entries.append({'kind': media, 'music': True, 'item': key,
                        'title': row.get('label', '')[:160], 'artist': ', '.join(row.get('artist') or [])[:160],
                        'album': row.get('album', '')[:160], 'duration': row.get('duration'),
                        'year': row.get('year'), 'cover': library_cover({'thumb': row.get('thumbnail')})})
    return {'items': entries, 'total': data.get('limits', {}).get('total', len(entries))}


def library(req):
    if isinstance(req.get('kind'), str) and req['kind'] in MUSIC:
        return music_library(req)
    kind = req.get('kind')
    if req['command'] == 'library' and kind == 'continue':
        # The two libraries use separate id spaces and separate playback histories.
        recent = []
        for media in ('movie', 'episode'):
            data = rpc('VideoLibrary.Get' + LIBRARY_TYPES[media] + 's',
                       properties=library_fields(media) + ['lastplayed'],
                       filter={'field': 'inprogress', 'operator': 'true', 'value': ''},
                       sort={'method': 'lastplayed', 'order': 'descending'}, limits={'end': 10})
            for row in data.get(media + 's', []):
                bookmark = row.get('resume') or {}
                at, total = bookmark.get('position', 0), bookmark.get('total', 0)
                if at > 0 and (not total or at < total):
                    recent.append((row.get('lastplayed') or '', media, row))
        recent.sort(key=lambda entry: entry[0], reverse=True)
        return {'items': [library_item(row, media) for _, media, row in recent[:10]]}
    if not isinstance(kind, str) or kind not in LIBRARY_TYPES:
        raise ValueError('kind')
    key = kind + 'id'
    if req['command'] == 'open':
        item = req['item']
        if (kind not in ('movie', 'episode') or type(item) is not int or item <= 0
                or type(req.get('resume')) is not bool):
            raise ValueError('item')
        rpc('Player.Open', item={key: item}, options={'resume': req['resume']})
        return {}
    if 'item' in req:
        item = req['item']
        if kind == 'season' or type(item) is not int or item <= 0:
            raise ValueError('item')
        fields = ['plot', 'rating', 'art'] + (['genre'] if kind != 'episode' else [])
        details = rpc('VideoLibrary.Get' + LIBRARY_TYPES[kind] + 'Details',
                      **{key: item, 'properties': fields}).get(kind + 'details', {})
        return {'cover': library_cover(details.get('art') or {}, large=True),
                'plot': (details.get('plot') or '')[:6000], 'rating': details.get('rating'),
                'genre': ', '.join((details.get('genre') or [])[:3])[:120]}
    query, start = req.get('query', ''), req.get('start', 0)
    if not isinstance(query, str) or len(query) > 120 or type(start) is not int or not 0 <= start <= 100000:
        raise ValueError('filter')
    args = {'properties': library_fields(kind), 'limits': {'start': start, 'end': start + 24}}
    show = req.get('showId')
    if kind == 'season' or 'showId' in req or 'season' in req:
        if type(show) is not int or show <= 0 or kind not in ('season', 'episode'):
            raise ValueError('show')
        args['tvshowid'] = show
        if kind == 'episode':
            season = req.get('season')
            if type(season) is not int or season < 0:
                raise ValueError('season')
            args.update(season=season, sort={'method': 'episode', 'order': 'ascending'})
    else:
        args['sort'] = {'method': 'dateadded', 'order': 'descending'}
        if query:
            rule = {'field': 'title', 'operator': 'contains', 'value': query}
            args['filter'] = {'or': [rule, {**rule, 'field': 'tvshow'}]} if kind == 'episode' else rule
    data = rpc('VideoLibrary.Get' + LIBRARY_TYPES[kind] + 's', **args)
    items = [library_item(row, kind, show) for row in data.get(kind + 's', [])]
    return {'items': items, 'total': data.get('limits', {}).get('total', len(items))}


def library_fields(kind):
    common = ['title', 'art', 'playcount']
    if kind == 'season':
        return common + ['tvshowid', 'showtitle', 'season', 'episode']
    if kind == 'tvshow':
        return common + ['year', 'season', 'episode']
    return common + ['resume', 'runtime'] + (['tvshowid', 'showtitle', 'season', 'episode', 'firstaired']
                                             if kind == 'episode' else ['year'])


def cached_art(url):
    # JSON-RPC wraps file names in image://. Match Kodi's image cache key.
    wrapped = url.startswith('image://') and url.endswith('/') and '@' not in url
    source = unquote(url[8:-1]) if wrapped else url
    root = Path(xbmcvfs.translatePath('special://profile/Thumbnails/'))
    key = xbmc.getCacheThumbName(source).split('.')[0]
    paths = [root / key[0] / (key + suffix) for suffix in ('.jpg', '.png')]
    if (wrapped and source.startswith('/') and not source.startswith('//') and
            source.lower().endswith(('.jpg', '.jpeg', '.png'))):
        # Only prime local artwork. A network fetch would block the remote.
        if not any(path.is_file() for path in paths):
            xbmcvfs.File(url).close()
    return (path for path in paths if path.is_file())


@lru_cache(maxsize=96)
def thumbnail(image, mtime_ns, large=False):
    from PIL import Image
    with Image.open(image, formats=('JPEG', 'PNG')) as src:
        src.thumbnail((360, 540) if large else (96, 144), Image.Resampling.BILINEAR)
        out = BytesIO()
        src.convert('RGB').save(out, 'JPEG', quality=88 if large else 82)
    # Leave room for all 24 records and their metadata in the 1 MiB reply.
    if out.tell() <= (160000 if large else 24000):
        return 'data:image/jpeg;base64,' + base64.b64encode(out.getvalue()).decode()


def library_cover(art, large=False):
    for field in ('poster', 'tvshow.poster', 'season.poster', 'thumb'):
        if not art.get(field):
            continue
        try:
            for image in cached_art(art[field]):
                cover = thumbnail(image, image.stat().st_mtime_ns, large)
                if cover:
                    return cover
        except (OSError, ValueError, ImportError, RuntimeError):
            continue
    return None


def poster():
    tags = ('MusicPlayer.Cover',) if xbmc.getCondVisibility('Player.HasAudio + !Player.HasVideo') else (
        'VideoPlayer.Art(poster)', 'VideoPlayer.Cover')
    for tag in tags:
        url = xbmc.getInfoLabel(tag)
        if not url:
            continue
        for image in cached_art(url):
            with image.open('rb') as f:
                data = f.read(700001)
            if len(data) <= 700000 and data.startswith((b'\xff\xd8', b'\x89PNG')):
                mime = 'jpeg' if image.suffix == '.jpg' else 'png'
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
            home = xbmcgui.Window(10000)
            turned_off = False
            while not monitor.abortRequested():
                ready = bool(tv.config["enabled"] and tv.config.get("key") and tv.config["sleep"]
                             and tv.config["wake"] and tv.config["mac"] and access_enabled(tv))
                if ready != bool(home.getProperty("CB1.DisplayReady")):
                    home.setProperty("CB1.DisplayReady", "1" if ready else "")
                request = home.getProperty("CB1.PanelRequest")
                if request:
                    home.clearProperty("CB1.PanelRequest")
                    try:
                        if ready and request == "blank" and home.getProperty("CB1.Blanked"):
                            if tv.connected() and tv.snapshot()["input"] == tv.config["port"]:
                                tv.handle({"command": "standby"})
                                turned_off = True
                                xbmc.log("CB1 Remote: screen standby requested", xbmc.LOGINFO)
                        elif request == "wake" and turned_off:
                            turned_off = False
                            if ready:
                                tv.wake(tv.config["source"])
                                xbmc.log("CB1 Remote: screen wake requested", xbmc.LOGINFO)
                    except Exception:
                        xbmc.log("CB1 Remote: screen control failed", xbmc.LOGWARNING)
                        tv.close()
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
