"""Exercise early status and quit requests against a staged app, in an isolated home."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time


def check(bundle):
    binary = bundle / 'Contents/MacOS/Deckivo'
    with tempfile.TemporaryDirectory(prefix='deckivo.', dir='/private/tmp') as home:
        endpoint = Path(home) / 'Library/Application Support/Deckivo/private/launcher.sock'
        env = {**os.environ, 'HOME': home, 'CFFIXED_USER_HOME': home}
        proc = subprocess.Popen([str(binary)], env=env)
        try:
            for _ in range(300):
                if proc.poll() is not None:
                    raise RuntimeError('Dashboard stopped before startup')
                if endpoint.exists():
                    break
                time.sleep(.01)

            def request(cmd):
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as channel:
                    channel.settimeout(15)
                    channel.connect(str(endpoint))
                    channel.sendall(cmd + b'\n')
                    with channel.makefile('rb') as reply:
                        return json.loads(reply.readline(65536))

            state = request(b'status')
            if state['running'] or not state['version'] or not state['build']:
                raise RuntimeError('Unexpected dashboard state')
            if not request(b'quit')['accepted'] or proc.wait(timeout=25):
                raise RuntimeError('Clean shutdown failed')
            print('Dashboard ready and closed cleanly', state['version'], state['build'])
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


if __name__ == '__main__':
    check(Path(sys.argv[1]).resolve(strict=True))
