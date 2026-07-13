# Changelog

## 0.2.1

- Dodano brakujący `README_EN.md`.
- Dodano pełną dokumentację HTML PL i EN do katalogu `docs/`.
- Dodano stronę wyboru języka `docs/index.html`.
- Kod aplikacji pozostaje zgodny funkcjonalnie z wersją 0.2.0.

## 0.2.0

- Zebrano wszystkie poprawki instalatora i patchera z wersji 0.1.1–0.1.5.
- Patcher działa na przypiętym upstreamie `dd565c8` i obsługuje wielokrotne dopasowania w `directory.c`.
- Poprawiono kompilację chroot przez dołączenie `$(CHROOTFLAGS)` do `CFLAGS`.
- Usługa TNFS startuje z `WorkingDirectory=/srv/tnfs/tenants`.
- Instalator nie modyfikuje NGINX-a i nie wykonuje żadnych operacji na UFW.
- Panel domyślnie nasłuchuje na `0.0.0.0:8088`; adres jest konfigurowalny przez `TNFS_PANEL_BIND`.
- Dodano kompletny interfejs PL/EN zapamiętywany w sesji.
- Poprawiono rozmieszczenie checkboxów po lewej stronie etykiet.
- Poprawiono układ tworzenia katalogu: pole i przycisk są w jednym wierszu.
- Logo `T` prowadzi do strony głównej.
- Poprawiono równe, naturalne wysokości kart logowania w obu językach.
- Odświeżono wygląd panelu, formularzy, wyboru plików, dashboardu i administracji.
- Zachowano bazę SQLite oraz katalogi użytkowników podczas aktualizacji.

## 0.1.5

- Naprawiono kompilację z obsługą chroot i parametrów `-u`/`-g`.

## 0.1.4

- Naprawiono patchowanie wielu fallbacków w `directory.c`.

## 0.1.3

- Zastępowanie całej funkcji `tnfs_decode()` zamiast kruchego fragmentu regex.

## 0.1.2

- Uodporniono dopasowania patchera na tabulatory i wyrównanie kodu upstream.

## 0.1.1

- Instalator przestał modyfikować istniejący NGINX.
