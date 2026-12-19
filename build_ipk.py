#!/usr/bin/env python3
"""wifiauto webOS uygulama paketini (ipk) uretir: dist/wifiauto.ipk

ipk = ar arsivi: debian-binary + control.tar.gz + data.tar.gz
data.tar.gz -> usr/palm/applications/<appid>/...
"""
import io
import json
import os
import tarfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.join(HERE, "app")
DIST = os.path.join(HERE, "dist")
APP_ID = "org.wifiauto.app"


def add_tree(tar, base_dir, prefix=""):
    for root, dirs, files in os.walk(base_dir):
        dirs.sort()
        files.sort()
        for d in dirs:
            full = os.path.join(root, d)
            rel = os.path.relpath(full, base_dir).replace("\\", "/")
            ti = tar.gettarinfo(full, arcname=prefix + rel)
            ti.mode = 0o755
            tar.addfile(ti)
        for f in files:
            full = os.path.join(root, f)
            rel = os.path.relpath(full, base_dir).replace("\\", "/")
            ti = tar.gettarinfo(full, arcname=prefix + rel)
            ti.mode = 0o755 if f.endswith((".sh", ".js", ".cgi")) else 0o644
            with open(full, "rb") as fh:
                tar.addfile(ti, fh)


def tgz(bytes_io):
    return bytes_io.getvalue()


def build():
    os.makedirs(DIST, exist_ok=True)
    info = json.load(open(os.path.join(APP_DIR, "appinfo.json"), encoding="utf-8"))
    version = info["version"]

    # control.tar.gz
    cb = io.BytesIO()
    with tarfile.open(fileobj=cb, mode="w:gz") as tar:
        control = (
            "Package: %s\n"
            "Version: %s\n"
            "Section: misc\n"
            "Priority: optional\n"
            "Architecture: all\n"
            "Installed-Size: 200\n"
            "Maintainer: wifiauto\n"
            "Description: WiFi Auto Tazele - TV uyaninca Wi-Fi'yi otomatik kapatip acar\n"
            "webOS-Package-Format-Version: 2\n"
            % (APP_ID, version)
        ).encode("utf-8")
        ti = tarfile.TarInfo("./control")
        ti.size = len(control)
        ti.mode = 0o644
        ti.mtime = int(time.time())
        tar.addfile(ti, io.BytesIO(control))
    control_tgz = cb.getvalue()

    # data.tar.gz
    db = io.BytesIO()
    with tarfile.open(fileobj=db, mode="w:gz") as tar:
        add_tree(tar, APP_DIR, "usr/palm/applications/%s/" % APP_ID)
    data_tgz = db.getvalue()

    # ar archive
    def member(name, data):
        mtime = int(time.time())
        hdr = "%-16s%-12d%-6d%-6d%-8s%-10d`\n" % (name, mtime, 0, 0, "100644", len(data))
        out = hdr.encode("ascii") + data
        if len(data) % 2 == 1:
            out += b"\n"
        return out

    out = b"!<arch>\n"
    out += member("debian-binary", b"2.0\n")
    out += member("control.tar.gz", control_tgz)
    out += member("data.tar.gz", data_tgz)

    path = os.path.join(DIST, "wifiauto.ipk")
    with open(path, "wb") as f:
        f.write(out)
    print("yazildi:", path, len(out), "bayt")
    return path


if __name__ == "__main__":
    build()
