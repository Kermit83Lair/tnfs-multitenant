# TNFS Multitenant 0.2.1 dla Ubuntu 26.04

Wieloużytkownikowy serwer TNFS oparty na `FujiNetWIFI/tnfsd`, z panelem WWW,
rejestracją kont i osobnym katalogiem dla każdego użytkownika.

## Najważniejsze funkcje

- rejestracja i logowanie użytkowników,
- oddzielny katalog UUID dla każdego konta,
- wysyłanie, pobieranie, usuwanie i zmiana nazw plików,
- tworzenie podkatalogów,
- osobny token TNFS niezależny od hasła do panelu,
- limit miejsca per konto,
- TNFS tylko do odczytu albo z zapisem,
- panel administratora,
- interfejs polski i angielski,
- obsługa UDP i TCP na porcie 16384,
- izolacja sesji użytkowników w zmodyfikowanym `tnfsd`.

## Architektura

```text
Przeglądarka --> Flask/Gunicorn 0.0.0.0:8088
                    ├── SQLite: /var/lib/tnfs-panel/tnfs.db
                    └── pliki:  /srv/tnfs/tenants/<UUID>

FujiNet/TNFS --> UDP/TCP 16384
                    └── zmodyfikowany tnfsd w chroot /srv/tnfs/tenants
                            └── autoryzacja przez lokalny Unix socket
```

Panel domyślnie nasłuchuje na wszystkich interfejsach pod portem `8088`, aby
można było wejść na niego bezpośrednio z sieci LAN. Adres można zmienić przez:

```text
TNFS_PANEL_BIND=0.0.0.0:8088
```

w pliku `/etc/tnfs-panel.env`.

Instalator **nie instaluje i nie modyfikuje NGINX-a** oraz **nie wykonuje żadnych
zmian w UFW ani innym firewallu systemowym**.

## Nowa instalacja

```bash
tar -xzf tnfs-multitenant-0.2.1.tar.gz
cd tnfs-multitenant-0.2.1
sudo ADMIN_USER=admin ADMIN_EMAIL=admin@example.org bash install.sh
```

Dane pierwszego administratora:

```bash
sudo cat /root/tnfs-initial-admin.txt
```

Panel:

```text
http://ADRES_SERWERA:8088/
```

TNFS:

```text
UDP 16384
TCP 16384
```

## Aktualizacja istniejącej instalacji 0.1.x

Nie trzeba usuwać bazy ani plików użytkowników:

```bash
tar -xzf tnfs-multitenant-0.2.1.tar.gz
cd tnfs-multitenant-0.2.1
sudo bash update.sh
```

Aktualizacja zachowuje:

```text
/var/lib/tnfs-panel/tnfs.db
/srv/tnfs/tenants
/etc/tnfs-panel.env
```

Kod aplikacji w `/opt/tnfs-multitenant` jest synchronizowany z nową paczką.
Stare katalogi `_backup_ui_*` utworzone przez wcześniejsze ręczne poprawki nie
są częścią nowej wersji i mogą zostać usunięte podczas synchronizacji.

## Logowanie do panelu

Otwórz:

```text
http://ADRES_SERWERA:8088/login
```

Pierwsze konto administracyjne ma dane zapisane w:

```bash
sudo cat /root/tnfs-initial-admin.txt
```

Hasło do panelu i token TNFS to dwie różne wartości.

## Połączenie z TNFS

Dla klienta obsługującego pola login i hasło:

```text
host:       adres serwera
port:       16384
login:      login z panelu
password:   wygenerowany token TNFS
mountpoint: /
```

Dla klienta bez osobnych pól login/hasło:

```text
/@LOGIN/TOKEN_TNFS
```

Token jest wyświetlany tylko po utworzeniu konta lub po jego ponownym
wygenerowaniu. W bazie znajduje się wyłącznie jego hash.

## Konta i dane

Baza kont:

```text
/var/lib/tnfs-panel/tnfs.db
```

Pliki użytkowników:

```text
/srv/tnfs/tenants/<tenant_uuid>/
```

Lista kont:

```bash
sqlite3 -header -column /var/lib/tnfs-panel/tnfs.db \
'SELECT id,username,email,tenant_uuid,quota_bytes/1024/1024 AS quota_mib,read_only,active,is_admin FROM users;'
```

Powiązanie kont z katalogami:

```bash
sqlite3 -header -column /var/lib/tnfs-panel/tnfs.db \
"SELECT username, '/srv/tnfs/tenants/' || tenant_uuid AS katalog FROM users;"
```

## Usługi i diagnostyka

```bash
sudo systemctl status tnfs-authd tnfs-panel tnfsd-multitenant --no-pager
sudo journalctl -u tnfs-authd -f
sudo journalctl -u tnfs-panel -f
sudo journalctl -u tnfsd-multitenant -f
sudo ss -lntup | grep -E ':8088|:16384'
```

Test panelu:

```bash
curl -I http://127.0.0.1:8088/login
```

Odpowiedź na `HEAD` może być `401`; zwykłe żądanie `GET` powinno zwrócić stronę:

```bash
curl -sS -o /dev/null -w 'HTTP %{http_code}\n' http://127.0.0.1:8088/login
```

## NGINX i HTTPS

Instalator pozostawia istniejący NGINX bez zmian. Przykład konfiguracji znajduje
się w:

```text
nginx/tnfs-panel.example.conf
```

Po uruchomieniu panelu przez HTTPS ustaw:

```bash
sudo sed -i 's/^TNFS_COOKIE_SECURE=.*/TNFS_COOKIE_SECURE=1/' /etc/tnfs-panel.env
sudo systemctl restart tnfs-panel
```

## Kopia zapasowa

```bash
sudo systemctl stop tnfs-panel tnfs-authd tnfsd-multitenant
sudo tar -C / -czf /root/tnfs-backup-$(date +%F-%H%M).tar.gz \
  var/lib/tnfs-panel srv/tnfs/tenants etc/tnfs-panel.env
sudo systemctl start tnfs-authd tnfs-panel tnfsd-multitenant
```

## Bezpieczeństwo

TNFS nie szyfruje transmisji. Token TNFS nie może być hasłem używanym w innym
miejscu. Do wystawienia panelu poza zaufaną sieć należy użyć HTTPS.

Izolację zapewniają katalog UUID per konto, przypisanie katalogu do sesji TNFS,
kontrola ścieżek i chroot. Jest to wersja MVP, bez zewnętrznego audytu
bezpieczeństwa, potwierdzania e-mail, 2FA, odzyskiwania hasła, płatności i
rozproszonego storage.

## Kod upstream

Domyślnie używana jest przetestowana rewizja:

```text
dd565c860e4ccd066e422ba98129d2b83c8c7b1b
```

Świadome użycie innej rewizji:

```bash
sudo TNFSD_REF=master bash install.sh
```

## Testy

```bash
./tests/run_tests.sh
```

## Odinstalowanie

```bash
sudo bash uninstall.sh
```

Usuwana jest aplikacja i usługi, ale pozostają baza, konfiguracja i pliki
użytkowników.


## Dokumentacja HTML

Otwórz:

```text
docs/index.html
```

Katalog zawiera pełną dokumentację po polsku i angielsku.
