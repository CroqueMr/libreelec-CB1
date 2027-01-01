# SPDX-License-Identifier: GPL-2.0-or-later
"""Cancellable LE notification query, independent of CB1's signed updater."""
import subprocess
import time

# The resolver can block beyond both the socket timeout and the lifetime
# of Kodi's current Python interpreter. Keep this one read interruptible.
_LOOKUP = """
import sys
import urllib.request
with urllib.request.urlopen(sys.stdin.buffer.read().decode(), timeout=12) as result:
    sys.stdout.buffer.write(result.read())
"""


def query(url, monitor, python="/usr/bin/python3"):
    if monitor.abortRequested():
        return None
    deadline = time.monotonic() + 24
    with subprocess.Popen([python, "-I", "-c", _LOOKUP], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as reader:
        # Keep the optional system identifier out of the process list.
        data = url.encode()
        try:
            while not monitor.abortRequested() and time.monotonic() < deadline:
                try:
                    body, _ = reader.communicate(data, timeout=.2)
                except subprocess.TimeoutExpired:
                    data = None
                else:
                    if reader.returncode == 0 and not monitor.abortRequested():
                        return body.decode().strip()
                    break
        finally:
            if reader.poll() is None:
                reader.kill()
    return None
