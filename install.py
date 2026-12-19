#!/usr/bin/env python3
"""wifiauto kurulumu: ipk uretir, TV'ye gonderir, dev/install ile kurar,
boot hook'u yazar, arka plan betigini baslatir.

Kullanim: python install.py [TV-IP]
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from tv_util import TV, DEFAULT_HOST  # noqa: E402
from build_ipk import build          # noqa: E402

APP_ID = "org.wifiauto.app"
APP_DIR = "/media/developer/apps/usr/palm/applications/" + APP_ID
HOOK = "/var/lib/webosbrew/init.d/91-wifiauto"
HOOK_SRC = os.path.join(HERE, "hook", "91-wifiauto")


def main():
    host = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_HOST
    if not host:
        print("Kullanim: python install.py <TV-IP>   (veya WIFIAUTO_TV_IP ortam degiskeni)")
        return 1
    print("[i] TV:", host)
    ipk = build()
    tv = TV(host)

    print("[1/6] eski surec durduruluyor...")
    tv.run_plain("pkill -f '%s/server.js' 2>/dev/null; true" % APP_ID, timeout=2)

    print("[2/6] ipk TV'ye gonderiliyor...")
    ok, out = tv.push(ipk, "/media/developer/temp/wifiauto.ipk")
    print("     ", "OK" if ok else "HATA")

    print("[3/6] uygulama kuruluyor (dev/install)...")
    cmd = ("luna-send -i -w 45000 -f luna://com.webos.appInstallService/dev/install "
           "'{\"id\":\"%s\",\"ipkUrl\":\"/media/developer/temp/wifiauto.ipk\",\"subscribe\":true}'" % APP_ID)
    tv.send(cmd + "\n")
    time.sleep(2)
    out = tv.read_until("~ #", timeout=45)
    print(out[-1500:])

    print("[4/6] kurulum dogrulaniyor...")
    out = tv.run("ls -la %s/ 2>&1 | head -8" % APP_DIR)
    installed = "appinfo.json" in out
    print("     ", "uygulama dizini OK" if installed else "UYGULAMA DIZINI YOK!")
    if not installed:
        print(out[-800:])
        print("KURULUM BASARISIZ — yukaridaki luna-send ciktisina bak.")
        tv.close()
        return 1

    print("[5/6] boot hook yaziliyor...")
    ok, out = tv.push(HOOK_SRC, HOOK)
    print("     ", "OK" if ok else "HATA")

    print("[6/6] arka plan betigi baslatiliyor...")
    tv.run_plain("nohup /usr/bin/node %s/server.js >/dev/null 2>&1 &" % APP_DIR, timeout=1)
    time.sleep(2.5)
    out = tv.run("wget -qO- http://127.0.0.1:8123/api/status | head -c 600", timeout=8)
    print(out[-900:])

    tv.close()
    print()
    print("[KURULUM TAMAM] Uygulama tile'i: 'WiFi Auto' (uygulama listesinde).")
    print("API: http://127.0.0.1:8123/api/status  |  log: /var/lib/webosbrew/wifiauto/wifiauto.log")
    print("Kaldirmak: python uninstall.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
