# SPDX-License-Identifier: GPL-2.0-or-later
"""One explicitly paired webOS display. No network activity while disabled."""
import hashlib
import ipaddress
import json
import os
import re
import socket
import ssl
import time
from pathlib import Path

NETWORKS = tuple(map(ipaddress.ip_network, ('192.168.0.0/16', '172.16.0.0/12', '10.0.0.0/8')))
MODES = ('cinema', 'expert1', 'expert2', 'filmMaker', 'standard', 'vivid', 'game',
         'hdrCinema', 'hdrCinemaBright', 'hdrFilmMaker', 'hdrStandard', 'hdrGame',
         'dolbyHdrCinema', 'dolbyHdrCinemaBright', 'dolbyHdrStandard', 'dolbyHdrGame')
RANGES = {'backlight': (0, 100), 'contrast': (0, 100), 'brightness': (0, 100),
          'color': (0, 100), 'tint': (-50, 50), 'sharpness': (0, 50),
          'truMotionJudder': (0, 10), 'truMotionBlur': (0, 10),
          'colorTemperature': (-50, 50)}
CHOICES = {'pictureMode': MODES, 'colorGamut': ('auto', 'wide', 'extended', 'native'),
           'peakBrightness': ('off', 'low', 'medium', 'high'),
           'dynamicToneMapping': ('off', 'on'), 'realCinema': ('off', 'on'),
           'noiseReduction': ('off', 'low', 'medium', 'high', 'auto'),
           'truMotionMode': ('off', 'cinematicMovement', 'natural', 'smooth', 'user')}
DEFAULTS = {'enabled': False, 'wake': False, 'sleep': False, 'source': False,
            'shortcut': False, 'port': 'HDMI_1', 'mac': ''}
PERMISSIONS = ['CONTROL_AUDIO', 'CONTROL_POWER', 'CONTROL_INPUT_TV',
               'READ_CURRENT_CHANNEL', 'READ_INSTALLED_APPS', 'READ_RUNNING_APPS',
               'READ_TV_CURRENT_TIME', 'READ_INPUT_DEVICE_LIST', 'READ_SETTINGS',
               'WRITE_SETTINGS', 'READ_POWER_STATE']


class Unavailable(Exception):
    pass


def private_ip(value):
    ip = ipaddress.IPv4Address(str(value))
    if not any(ip in block for block in NETWORKS):
        raise ValueError('address')
    return str(ip)


def local_mac(address):
    """Use only the resolved neighbour of this connected LAN display, never its gateway."""
    try:
        table = Path('/proc/net/arp').read_text(encoding='ascii')
    except (OSError, UnicodeError):
        return ''
    matches = set()
    for row in table.splitlines():
        fields = row.split()
        if len(fields) != 6 or fields[0] != address:
            continue
        try:
            if int(fields[1], 16) != 1 or not int(fields[2], 16) & 2:
                continue
            mac = fields[3].lower()
            if not re.fullmatch('(?:[0-9a-f]{2}:){5}[0-9a-f]{2}', mac):
                continue
            if int(mac[:2], 16) & 1 or mac == '00:00:00:00:00:00':
                continue
            matches.add(mac)
        except ValueError:
            continue
    return matches.pop() if len(matches) == 1 else ''


def discover():
    # Ignore LOCATION headers. Only return the responding TV address to the picker.
    found = set()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        message = ('M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n'
                   'MAN: "ssdp:discover"\r\nMX: 1\r\nST: urn:schemas-upnp-org:device:MediaRenderer:1\r\n\r\n')
        sock.sendto(message.encode(), ('239.255.255.250', 1900))
        end = time.monotonic() + 1.4
        while time.monotonic() < end and len(found) < 12:
            sock.settimeout(max(.01, end - time.monotonic()))
            try:
                data, peer = sock.recvfrom(4096)
                if re.search(rb'webos|lge\.com|lg smart', data, re.I):
                    found.add(private_ip(peer[0]))
            except ValueError:
                continue
            except socket.timeout:
                break
    return sorted(found)


class Display:
    def __init__(self, path):
        self.path = Path(path)
        self.config = DEFAULTS.copy()
        self.ws = None
        self.pending = None
        self.counter = 0
        self.blocked = False
        self.next_attempt = 0
        self.switch_until = 0
        self.last = None
        try:
            self.config.update(json.loads(self.path.read_text()))
        except (OSError, ValueError):
            pass

    def save(self):
        self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        tmp = self.path.with_suffix('.tmp')
        with os.fdopen(os.open(tmp, os.O_CREAT | os.O_TRUNC | os.O_WRONLY | os.O_NOFOLLOW, 0o600), 'w') as f:
            json.dump(self.config, f)
        os.replace(tmp, self.path)

    def close(self):
        if self.ws:
            self.ws.shutdown()
        self.ws = None
        self.pending = self.last = None
        self.next_attempt = time.monotonic() + 4

    def public(self):
        return {**{k: self.config[k] for k in DEFAULTS}, 'paired': bool(self.config.get('key')),
                'address': self.config.get('address', ''), 'pending': bool(self.pending),
                'revoked': self.blocked, 'model': self.config.get('model', '')}

    def remember_mac(self):
        # A manual value always wins. A change of interface must not leave
        # an automatically learned address tied to a previous connection.
        if self.config['mac'] and not self.config.get('mac_auto'):
            return
        mac = local_mac(self.config['address'])
        if mac and mac != self.config['mac']:
            self.config.update(mac=mac, mac_auto=True)
            self.save()

    def receive(self):
        message = self.ws.recv()
        if not message:
            self.close()
            raise OSError('webOS disconnected')
        return json.loads(message)

    def connect(self, address, pair=False):
        import websocket
        self.close()
        # webOS uses self-signed certificates. Bind the first accepted TV before
        # presenting its saved client key on any later connection.
        self.ws = websocket.create_connection(
            'wss://%s:3001' % private_ip(address), timeout=1.6, suppress_origin=True,
            http_no_proxy=['*'], redirect_limit=0,
            sslopt={'cert_reqs': ssl.CERT_NONE, 'check_hostname': False})
        fingerprint = hashlib.sha256(self.ws.sock.getpeercert(binary_form=True)).hexdigest()
        payload = {'pairingType': 'PROMPT', 'forcePairing': False, 'manifest': {
            'manifestVersion': 1, 'appVersion': '1.0',
            'permissions': PERMISSIONS, 'localizedAppNames': {'': 'CB1 Remote'}}}
        if not pair:
            if self.config.get('certificate') != fingerprint:
                self.blocked = True
                self.close()
                raise Unavailable('tv-changed')
            # Existing pairings can learn the MAC even if webOS is temporarily busy.
            self.remember_mac()
            payload['client-key'] = self.config['key']
        self.ws.send(json.dumps({'type': 'register', 'id': 'pair', 'payload': payload}))
        if pair:
            self.pending = (address, fingerprint, time.monotonic() + 60)
        else:
            self.registered(False)

    def registered(self, pair=True):
        from websocket import WebSocketTimeoutException
        self.ws.settimeout(.18 if pair else 1.5)
        try:
            data = self.receive()
        except (TimeoutError, WebSocketTimeoutException):
            if pair and time.monotonic() < self.pending[2]:
                return
            raise
        if data.get('type') == 'response' and pair and time.monotonic() < self.pending[2]:
            return
        if data.get('type') != 'registered':
            self.blocked = not pair
            self.close()
            raise Unavailable('pair-refused')
        if pair:
            key = data.get('payload', {}).get('client-key')
            if not isinstance(key, str) or not key:
                self.close()
                raise Unavailable('pair-refused')
            self.config.update(address=self.pending[0], certificate=self.pending[1], key=key)
            self.remember_mac()
            self.pending = None
            self.blocked = False
            self.save()
        self.ws.settimeout(1.2)
        if pair:
            self.config['model'] = str(self.read('system/getSystemInfo').get('modelName', 'LG webOS'))[:80]
            self.save()

    def request(self, route, payload=None):
        self.counter += 1
        tag = str(self.counter)
        self.ws.send(json.dumps({'type': 'request', 'id': tag, 'uri': 'ssap://' + route,
                                 'payload': payload or {}}))
        for _ in range(5):
            data = self.receive()
            if data.get('id') == tag:
                reply = data.get('payload') or {}
                if data.get('type') != 'response' or reply.get('returnValue') is False:
                    raise Unavailable('not-supported')
                return reply
        raise OSError('missing response')

    def read(self, route, payload=None):
        try:
            return self.request(route, payload)
        except Unavailable:
            return {}

    def connected(self):
        if self.blocked or self.pending or not self.config.get('key'):
            return False
        if not self.ws and time.monotonic() >= self.next_attempt:
            self.connect(self.config['address'])
        return self.ws is not None

    def snapshot(self):
        app = self.read('com.webos.applicationManager/getForegroundAppInfo').get('appId', '')
        volume = self.read('audio/getVolume')
        volume = volume.get('volumeStatus', volume)
        inputs = self.read('tv/getExternalInputList').get('devices', [])
        ports = {d['id']: d.get('appId') for d in inputs if re.fullmatch('HDMI_[1-9]', d.get('id', ''))}
        settings = self.read('settings/getSystemSettings', {
            'category': 'picture', 'keys': list(RANGES) + list(CHOICES)}).get('settings', {})
        mode = settings.get('pictureMode', '')
        picture = {}
        if app and mode:
            for k, v in settings.items():
                if k in RANGES and re.fullmatch('-?[0-9]{1,3}', str(v)):
                    lo, hi = RANGES[k]
                    if lo <= int(v) <= hi:
                        picture[k] = {'value': int(v), 'min': lo, 'max': hi}
                if k in CHOICES and v in CHOICES[k]:
                    options = CHOICES[k]
                    if k == 'pictureMode':
                        family = lambda x: 'dv' if x.startswith('dolby') else 'hdr' if x.startswith('hdr') else 'sdr'
                        options = [opt for opt in options if family(opt) == family(v)]
                    picture[k] = {'value': v, 'options': options}
        return {'online': True, 'volume': volume.get('volume'),
                'muted': volume.get('muteStatus', volume.get('muted', volume.get('mute'))),
                'input': next((k for k, v in ports.items() if app and app == v), ''),
                'inputs': list(ports), 'mode': mode, 'picture': picture,
                'context': [self.config.get('address'), app, mode]}

    def apply(self, name, value, context, expected):
        before = self.snapshot()
        control = before['picture'].get(name)
        if not control or context != before['context'] or control['value'] != expected:
            raise Unavailable('picture-changed')
        if name in RANGES:
            if type(value) is not int or not control['min'] <= value <= control['max']:
                raise ValueError('range')
        elif value not in control['options']:
            raise ValueError('option')
        self.request('settings/setSystemSettings', {'category': 'picture', 'settings': {name: value}})
        after = self.snapshot()
        if (after['context'][:2] != context[:2] or (name != 'pictureMode' and after['context'] != context)
                or after['picture'].get(name, {}).get('value') != value):
            raise Unavailable('not-confirmed')
        self.last = (name, control['value'], after['context'], value)
        return after

    def wake(self, switch):
        if self.config['mac']:
            mac = bytes.fromhex(self.config['mac'].replace(':', ''))
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                sock.sendto(b'\xff' * 6 + mac * 16, ('255.255.255.255', 9))
        elif not self.connected():
            raise Unavailable('mac-required')
        self.next_attempt = 0
        self.switch_until = time.monotonic() + 30 if switch else 0

    def tick(self):
        if time.monotonic() >= self.switch_until:
            self.switch_until = 0
        elif self.connected():
            self.switch_until = 0
            self.request('tv/switchInput', {'inputId': self.config['port']})

    def handle(self, request):
        cmd = request['command']
        cfg = self.config
        value = request.get('value')
        if cmd == 'configure':
            key = request['name']
            if key not in DEFAULTS or type(value) is not type(DEFAULTS[key]):
                raise ValueError('option')
            if key == 'mac' and value and not re.fullmatch('(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}', value):
                raise ValueError('mac')
            if key == 'port' and not re.fullmatch('HDMI_[1-9]', value):
                raise ValueError('input')
            if key == 'mac':
                cfg.pop('mac_auto', None)
            cfg[key] = value
            if not cfg['enabled']:
                self.close()
                self.switch_until = 0
            self.save()
        elif cmd == 'forget':
            self.close()
            self.blocked = False
            self.switch_until = 0
            self.config = DEFAULTS.copy()
            self.path.unlink(missing_ok=True)
        elif cmd == 'config':
            pass
        elif not cfg['enabled']:
            raise Unavailable('lg-disabled')
        elif cmd == 'discover':
            return {'devices': discover()}
        elif cmd == 'pair':
            self.switch_until = 0
            if cfg.get('key') and cfg['address'] != value:
                raise Unavailable('forget-first')
            self.connect(private_ip(value), True)
        elif cmd == 'cancelPair':
            self.close()
        elif cmd == 'status' and self.pending:
            if time.monotonic() >= self.pending[2]:
                self.close()
                raise Unavailable('pair-refused')
            self.registered()
        elif cmd in ('wake', 'input', 'shortcut') and cfg.get('key'):
            if cmd == 'shortcut' and not cfg['shortcut']:
                raise Unavailable('shortcut-off')
            self.wake(cmd != 'wake' or cfg['source'])
        elif not self.connected():
            if cmd != 'status':
                raise Unavailable('tv-offline')
        elif cmd == 'standby':
            self.switch_until = 0
            self.remember_mac()
            self.request('system/turnOff')
            self.close()
        elif cmd in ('volume', 'mute', 'hdmi', 'picture', 'undo', 'status'):
            if cmd == 'volume' and type(value) is int and 0 <= value <= 100:
                self.request('audio/setVolume', {'volume': value})
            elif cmd == 'mute' and type(value) is bool:
                self.request('audio/setMute', {'mute': value})
            elif cmd == 'hdmi' and value in self.snapshot()['inputs']:
                self.switch_until = 0
                self.request('tv/switchInput', {'inputId': value})
            elif cmd == 'picture':
                return {**self.public(), **self.apply(request['name'], value, request['context'],
                                                      request['expected']), 'undo': True}
            elif cmd == 'undo' and self.last:
                after = self.apply(*self.last)
                self.last = None
                return {**self.public(), **after}
            elif cmd != 'status':
                raise ValueError('command')
            return {**self.public(), **self.snapshot(), 'undo': self.last is not None}
        else:
            raise ValueError('command')
        return {**self.public(), 'online': False}
