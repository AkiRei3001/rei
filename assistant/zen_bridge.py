#!/usr/bin/python -I
"""Bridge between the Zen extension and Rei. Started by Zen; only this user can connect."""
import json, os, queue, socket, struct, sys, threading
YOL = os.environ.get("REI_TABS_SOCKET") or os.path.join(os.environ["XDG_RUNTIME_DIR"], "rei-tabs.sock")
cevap = queue.Queue()


def oku():
    while len(b := sys.stdin.buffer.read(4)) == 4:
        cevap.put(json.loads(sys.stdin.buffer.read(struct.unpack("=I", b)[0])))
    os._exit(0)


threading.Thread(target=oku, daemon=True).start()
if os.path.exists(YOL):
    os.unlink(YOL)
os.umask(0o177)
s = socket.socket(socket.AF_UNIX)
s.bind(YOL)
s.listen(4)
no = 0
while True:
    b, _ = s.accept()
    try:
        b.settimeout(3)
        no += 1
        m = json.dumps({**json.loads(b.makefile().readline()), "no": no}).encode()
        sys.stdout.buffer.write(struct.pack("=I", len(m)) + m)
        sys.stdout.buffer.flush()
        while (c := cevap.get(timeout=5)).get("no") != no:
            pass
        b.sendall(json.dumps(c).encode() + b"\n")
    except (queue.Empty, OSError, ValueError):
        pass
    finally:
        b.close()
