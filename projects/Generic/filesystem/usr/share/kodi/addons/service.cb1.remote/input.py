# SPDX-License-Identifier: GPL-2.0-or-later
import socket
import xbmcvfs

try:
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as client:
        client.settimeout(3)
        client.connect(xbmcvfs.translatePath('special://temp/cb1-remote.sock'))
        client.sendall(b'{"op":"remoteService","command":"shortcut"}')
        client.recv(4096)
except OSError:
    pass
