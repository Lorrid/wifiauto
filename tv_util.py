#!/usr/bin/env python3
"""TV (telnet root, port 23) ile konusan kucuk yardimci."""
import base64
import os
import socket
import time

DEFAULT_HOST = os.environ.get("WIFIAUTO_TV_IP", "")


class TV:
    def __init__(self, host=DEFAULT_HOST, port=23):
        self.s = socket.create_connection((host, port), timeout=10)
        self.s.settimeout(1)
        time.sleep(1.5)
        try:
            self.s.recv(65536)  # banner / negotiation
        except socket.timeout:
            pass

    def close(self):
        try:
            self.s.close()
        except Exception:
            pass

    def send(self, text):
        self.s.sendall(text.encode())

    @staticmethod
    def _found_at_line_start(buf, marker):
        mb = marker.encode()
        idx = 0
        while True:
            i = buf.find(mb, idx)
            if i < 0:
                return False
            if i == 0 or buf[i - 1:i] in (b"\n", b"\r"):
                return True
            idx = i + 1

    def read_until(self, marker, timeout=15):
        buf = b""
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                d = self.s.recv(65536)
                if not d:
                    break
                buf += d
                if marker and self._found_at_line_start(buf, marker):
                    break
            except socket.timeout:
                continue
        return buf.decode("utf-8", "replace")

    def run(self, cmd, marker="__DONE__", timeout=15):
        self.send(cmd + "; echo " + marker + "\n")
        return self.read_until(marker, timeout)

    def run_plain(self, cmd, timeout=10):
        self.send(cmd + "\n")
        time.sleep(0.5)
        buf = b""
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                d = self.s.recv(65536)
                if not d:
                    break
                buf += d
            except socket.timeout:
                pass
        return buf.decode("utf-8", "replace")

    def push(self, local_path, remote_path):
        """Dosyayi base64 heredoc ile TV'ye yazar; chmod 755 yapar."""
        data = open(local_path, "rb").read()
        b64 = base64.b64encode(data).decode("ascii")
        tmp = "/tmp/push_%d.b64" % (int(time.time() * 1000) % 100000)
        self.send("cat > %s <<'XEOF'\n" % tmp)
        for i in range(0, len(b64), 512):
            self.send(b64[i:i + 512] + "\n")
        self.send("XEOF\n")
        time.sleep(0.3)
        out = self.run("base64 -d %s > %s && chmod 755 %s && rm -f %s" % (tmp, remote_path, remote_path, tmp),
                       marker="PUSH_%s_OK" % remote_path.replace("/", "_"),
                       timeout=15)
        return ("PUSH_%s_OK" % remote_path.replace("/", "_")) in out, out
