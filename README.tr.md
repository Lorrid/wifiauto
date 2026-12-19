# wifiauto — root'lu LG webOS TV'ler için WiFi Auto Tazele

[English](README.md) | **Türkçe**

Bir launcher tile'ı (web uygulaması) + küçük bir arka plan betiği. TV her
uyandığında (suspend'den, kısa kapat-açtan ya da soğuk açılıştan) Wi-Fi'yi
**bir kez** kapatıp açar; böylece TV taze bir bağlantıya kavuşur.

Neden: LG C2 (webOS 26) üzerinde geliştirildiği TV'de, suspend'den uyandıktan
sonra kurulan Wi-Fi bağlantısı birkaç dakika içinde bozuluyor ve arayüz hâlâ
bağlı görünmesine rağmen (`carrier=1`, connman `online`) veri geçirmeyi
kesiyordu; kernel/wpa/connman loglarında hiçbir şey yoktu. Wi-Fi'yi elle
kapatıp açmak sorunu saatlerce çözüyordu. `wifiauto` tam olarak bunu
otomatikleştirir.

## Nasıl çalışır

- **Uygulama** `org.wifiauto.app` (tile adı **WiFi Auto**, web uygulaması):
  ayar ve durum arayüzü. Arayüz `http://127.0.0.1:8123` üzerindeki yerel
  API ile konuşur. Arayüz dili Türkçe (varsayılan) veya İngilizce'dir;
  başlıktaki düğmeyle değiştirilir.
- **Betik** `app/server.js`: uygulama dizininin içinde duran düz bir Node
  betiği (TV'nin kendi `/usr/bin/node`'unu kullanır). Yerel API'yi sunar,
  uyanmayı izler ve tazelemeyi yapar.
- **Boot hook**: `/var/lib/webosbrew/init.d/91-wifiauto`, her açılışta
  `node .../org.wifiauto.app/server.js --boot` çalıştırır (Homebrew Channel
  `init.d` mekanizması).
- **Durum**: `/var/lib/webosbrew/wifiauto/settings.json`, `wifiauto.log`.

Başka homebrew uygulamalarına bağımlılık yoktur (GlassHouse vb. gerekmez).
Root + Homebrew Channel gerekir.

### Uyanma algılama

1. **Suspend → Active** (uzun uyku): 1 sn'lik tik, duvar saatinin 30 sn'den
   fazla atladığını fark eder (süreç suspend'de donar).
2. **Active Standby → Active** (TV uyumadan önce kısa kapat-aç):
   `luna://com.webos.service.tvpower/power/getPowerState` saniyede bir
   sorgulanır; `Active`'e geçiş uyanma sayılır.
3. **Soğuk açılış**: boot hook `--boot` geçirir; ağ geldikten sonra bir kez
   tazeleme yapılır ("soğuk açılışta da tazele" açıksa).

Uyanmadan sonra `delayAfterWake` saniye beklenir,
`connmanctl disable wifi` çalıştırılır, `offDuration` saniye beklenir,
`connmanctl enable wifi` çalıştırılır; ardından `wlan0`'da carrier ve
varsayılan rota görülene kadar (en fazla 30 sn) beklenir. İki ayar da 0.5 sn
adımlıdır.

### Ayarlar (uygulama içinden)

- Otomatik tazeleme (açık/kapalı)
- Uyandıktan sonra bekleme: 0–30 sn, 0.5 adım (varsayılan 0.5)
- Wi-Fi kapalı kalma süresi: 0.5–10 sn, 0.5 adım (varsayılan 0.5)
- Soğuk açılışta da tazele (varsayılan açık)
- Kısa kapat-açta da tazele — Active Standby dönüşü (varsayılan açık)
- Düğmeler: **Şimdi tazele (test)**, **Betiği kaldır…**

### Kaldırma

- **Uygulamada "Betiği kaldır…"**: betiği durdurur; boot hook, ayarlar ve
  logu siler. Uygulama kurulu kalır ama bir şey yapmaz.
- **Uygulamayı TV'den kaldırma**: betik 30 sn içinde fark eder ve kendini
  (hook + durum) temizler; hook da açılışta uygulama yoksa kendini siler.
- PC'den: `python uninstall.py <TV-IP>` betiği durdurur, hook ve durumu
  siler, uygulamayı kaldırır.

## Kurulum (PC'den)

Gereksinimler: root'lu LG webOS TV + Homebrew Channel (port 23 telnet root
kabuk verir), PC'de Python 3.

```
python build_ipk.py          # dist/wifiauto.ipk üretir
python install.py <TV-IP>    # ipk'yı gönderir, appInstallService ile kurar,
                             # boot hook'u yazar, betiği başlatır
```

IP yerine `WIFIAUTO_TV_IP` ortam değişkeni de kullanılabilir. İkonlar
`make_icons.py` ile üretilir (stdlib PNG yazıcı).

## Yerel API (`127.0.0.1:8123`)

| Metot | Yol | Ne yapar |
|---|---|---|
| GET | `/api/status` | ayarlar, son uyanma, son tazeleme, log kuyruğu |
| POST | `/api/settings` | ayarları günceller |
| POST | `/api/refresh` | şimdi tazele |
| POST | `/api/remove` | betiği durdurur; hook ve durumu siler |

## Dizin yapısı

```
app/appinfo.json      webOS uygulama manifesti (id org.wifiauto.app)
app/index.html        ayar/durum arayüzü (TR varsayılan + EN)
app/server.js         betik: API + uyanma algılama + toggle
app/assets/           ikonlar (make_icons.py üretir)
hook/91-wifiauto      boot hook
build_ipk.py          dist/wifiauto.ipk üretir
make_icons.py         app/assets/*.png üretir
install.py            TV'ye telnet ile kurar
uninstall.py          TV'den kaldırır
tv_util.py            install/uninstall'ın kullandığı küçük telnet yardımcısı
```

## Notlar

- Betiğin log satırları Türkçe'dir.
- TV'de log okuma: `tail -f /var/lib/webosbrew/wifiauto/wifiauto.log`
- LG OLED42C24LA (C2), webOS 26 (SDK 11.2.0), firmware 43.21.74 üzerinde
  test edildi; diğer modellerde farklılık gösterebilir.
- Lisans: MIT.
