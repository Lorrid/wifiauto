#!/usr/bin/env python3
"""wifiauto kaldirma: arka plan betigini durdurur, boot hook'u ve durum
klasorunu siler, uygulamayi TV'den kaldirir.

Kullanim: python uninstall.py [TV-IP]
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from tv_util import TV, DEFAULT_HOST  # noqa: E402

APP_ID = "org.wifiauto.app"
APP_DIR = "/media/developer/apps/usr/palm/applications/" + APP_ID


def main():
    host = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_HOST
    if not host:
        print("Kullanim: python uninstall.py <TV-IP>   (veya WIFIAUTO_TV_IP ortam degiskeni)")
        return 1
    tv = TV(host)

    print("[1/4] arka plan betigi durduruluyor...")
    tv.run_plain("pkill -f '%s/server.js' 2>/dev/null; true" % APP_ID, timeout=1)

    print("[2/4] boot hook + durum klasoru siliniyor...")
    out = tv.run("rm -f /var/lib/webosbrew/init.d/91-wifiauto; rm -rf /var/lib/webosbrew/wifiauto; ls /var/lib/webosbrew/init.d/ | grep -c wifiauto")
    print(out[-400:])

    print("[3/4] uygulama TV'den kaldiriliyor...")
    tv.send("luna-send -n 1 -f luna://com.webos.appInstallService/remove '{\"id\":\"%s\"}' 2>&1 | head -4\n" % APP_ID)
    time.sleep(3)
    print(tv.read_until("~ #", timeout=10)[-600:])

    print("[4/4] dogrulama...")
    out = tv.run("ls %s 2>&1 | head -2" % APP_DIR)
    print(out[-400:])

    tv.close()
    print("bitti.")


if __name__ == "__main__":
    main()
