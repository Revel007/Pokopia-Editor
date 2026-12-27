"""Messages between the backend and the page, through the launcher (its editor_cmds.rs passes them on unread).

To the page, each with its length (u32, little endian) in front:
  J{...}                        a JSON object; "t" says what it is
  B<u32 length of the JSON>{...}<bytes>    data for the 3D view: {"scene", "name", "at", "size"}, in pieces of PIECE bytes at most
From the page: one JSON object per line.
"""
import json
import os
import struct
import sys
import threading

PIECE = 8 << 20


class Wire:
    def __init__(self, fd=None):
        # print() and libraries must not write between the messages: they get stderr
        if fd is None:
            fd = os.dup(1)
            os.dup2(2, 1)
            if sys.platform == 'win32':
                import msvcrt
                msvcrt.setmode(fd, os.O_BINARY)
        self._out = os.fdopen(fd, 'wb')
        self._lock = threading.Lock()

    def _send(self, *parts):
        with self._lock:
            try:
                self._out.write(struct.pack('<I', sum(map(len, parts))))
                for p in parts:
                    self._out.write(p)
                self._out.flush()
            except OSError:         # the launcher closed its end: the end of stdin ends this program too
                pass

    def message(self, **m):
        self._send(b'J', json.dumps(m, ensure_ascii=False).encode('utf-8'))

    def data(self, scene, name, data):
        view = memoryview(data)
        for at in range(0, max(1, len(view)), PIECE):
            head = json.dumps({'scene': scene, 'name': name, 'at': at, 'size': len(view)}).encode('utf-8')
            self._send(b'B', struct.pack('<I', len(head)), head, view[at:at + PIECE])
