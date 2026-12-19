# Aktualizator E2 — wtyczka dla OpenATV

Jedna wtyczka Enigma2 (Python 3, OpenATV 7.x/8.x) do:

| Funkcja | Źródło |
|---|---|
| **Lista kanałów** – zawsze najnowsze pliki (HB, Dual, 3×1 … 8×1) | [enigma2.hswg.pl – listy Bzyk83](https://enigma2.hswg.pl/listy-kanalow-e2-by-bzyk83/) |
| **Pikony pasujące do listy** – tylko kanały z Twoich bukietów | najnowsze wydanie [picons/picons](https://github.com/picons/picons/releases) (SRP) |
| **Skórka TvSat** – najnowszy `.ipk`, opcjonalne włączenie | [Baniak88/enigma2-skin](https://github.com/Baniak88/enigma2-skin) |
| **OSCam Stability** – instalacja i aktualizacja z kontrolą SHA256 | [Baniak88/oscam-stabilny](https://github.com/Baniak88/oscam-stabilny) |

## Instalacja na dekoderze

Przez SSH/Telnet jako root:

```sh
wget -qO- https://raw.githubusercontent.com/Baniak88/enigma2plugin/main/installer.sh | sh
```

albo ręcznie:

```sh
wget -O /tmp/e2akt.ipk https://raw.githubusercontent.com/Baniak88/enigma2plugin/main/packages/enigma2-plugin-extensions-e2aktualizator_1.1.0_all.ipk
opkg install /tmp/e2akt.ipk
```

Po instalacji zrestartuj GUI. Wtyczka jest w **Menu → Wtyczki → Aktualizator E2** oraz w menu rozszerzeń (niebieski przycisk).

## Obsługa

| Przycisk | Działanie |
|---|---|
| OK / zielony | wykonaj zaznaczoną pozycję |
| żółty | ustawienia |
| niebieski | **Wszystko po kolei**: lista → pikony → skórka → OSCam → restart GUI |
| czerwony / EXIT | zamknij |

### Lista kanałów
Wtyczka czyta stronę Bzyk83 i dla każdej konfiguracji bierze **najnowszy** plik (data z adresu `wp-content/uploads/RRRR/MM/`), więc nowe wydania list są widoczne bez aktualizacji wtyczki. Przed instalacją:

- obecne `lamedb`, `lamedb5`, `bouquets.*`, `userbouquet.*`, `alternatives.*` i `satellites.xml` trafiają do kopii `lista-kanalow-RRRRMMDD-GGMMSS.tar.gz` (na `/media/hdd/backup/e2aktualizator`, a bez dysku do `/home/root/e2aktualizator-backup`; trzymanych jest 5 ostatnich),
- stare bukiety są usuwane, nowe kopiowane, po czym Enigma2 przeładowuje listę bez restartu,
- jeśli w paczce jest inny `satellites.xml`, wtyczka poprosi o restart GUI.

Przywracanie kopii: `tar -xzf lista-kanalow-….tar.gz -C /tmp` i skopiowanie plików z `/tmp/enigma2` do `/etc/enigma2`.

### Pikony
Strona Bzyk83 nie udostępnia pikon, dlatego wtyczka pobiera najnowszy pakiet SRP z picons/picons (ok. 27 MB dla 220×132, 14 MB dla 100×60), a z niego kopiuje **tylko** logotypy usług z zainstalowanych bukietów — z uwzględnieniem tych samych zamienników, których szuka OpenATV (typ usługi 1, przestrzeń nazw bez podsieci). Dowiązania z pakietu zamieniane są na zwykłe pliki, więc pikony działają także na FAT32 (pendrive).

Ustawienia: katalog (`/usr/share/enigma2/picon`, `/media/hdd/picon`, `/media/usb/picon`, `/media/mmc/picon`), rozmiar, styl tła i opcjonalne usuwanie pikon SRP spoza listy (pikony z nazwami kanałów zostają). Pliki tymczasowe trafiają na dysk/USB, a bez nich do `/tmp`.

Kanały, których nie ma w zbiorze picons/picons (np. IPTV), zostaną bez logotypu — wtyczka pokazuje, ile kanałów dopasowano.

### Skórka TvSat
Wtyczka odczytuje najnowszy `enigma2-plugin-skins-tvsat_*_all.ipk` z katalogu `packages/` repozytorium skórki i instaluje go przez `opkg` w oknie konsoli. Potem proponuje ustawienie `TvSat/skin.xml` jako aktywnej skórki i restart GUI. Wariant Standard / Duże napisy wybierasz we wtyczce **TvSat — wygląd**.

### OSCam Stability — pełna instalacja
Jedno polecenie w menu wykonuje wszystko:

1. oryginalny `install.sh` z oscam-stabilny (wykrycie architektury, SHA256, kopia konfiguracji),
2. jeśli nie ma żadnego `oscam.conf` – tworzy `/etc/tuxbox/config/` z `oscam.conf` (dvbapi + WebIF), `oscam.user` (dvbapiau), `oscam.server` (wzór czytnika) i `oscam.dvbapi`; **istniejącej konfiguracji nie nadpisuje**,
3. zatrzymuje dotychczasowy softcam, ustawia `oscam-stability` jako aktywny (`/etc/init.d/softcam`) i uruchamia go,
4. diagnoza: katalog, `oscam.conf`, proces, port WebIF (domyślnie **83**, zmienisz w ustawieniach).

WebIF: `http://IP_DEKODERA:83` – bez hasła, dostępny tylko z sieci lokalnej (hasło ustawisz w WebIF → Config → WebIf). Czytniki dodajesz w WebIF → Readers.

Gdy OSCam Stability jest już zainstalowany, pozycja **OSCam** aktualizuje go do nowszej wersji albo sprawdza stan i proponuje naprawę.

Naprawa bez wtyczki (terminal, root):

```sh
wget -qO- https://raw.githubusercontent.com/Baniak88/enigma2plugin/main/src/usr/lib/enigma2/python/Plugins/Extensions/E2Aktualizator/oscam-napraw.sh | sh
```

Obecnie opublikowana jest tylko paczka ARMv7 (preview). Na ARM64 i innych procesorach wtyczka pokaże komunikat instalatora i nic nie zainstaluje.

### Aktualizacja wtyczki
Pozycja **Sprawdź aktualizację tej wtyczki** porównuje wersję z `packages/LATEST` w tym repozytorium.

## Dla programisty

```
src/usr/lib/enigma2/python/Plugins/Extensions/E2Aktualizator/
  core.py     logika bez zależności od Enigma2 (pobieranie, ZIP, ipk/tar, opkg)
  plugin.py   ekrany Enigma2, ustawienia, kolejka „Wszystko”
tests/        testy jednostkowe + test dymny UI na atrapach modułów Enigma2
build_ipk.py  buduje packages/<nazwa>_<wersja>_all.ipk i packages/LATEST
```

```sh
python3 -m unittest discover -s tests          # testy
python3 build_ipk.py                           # paczka (wersja z core.VERSION)
```

Test na prawdziwym pakiecie pikon: `E2AKT_REAL_PICON_IPK=/ścieżka/do/pakietu.ipk python3 -m unittest discover -s tests`.

**Status:** logika przetestowana na PC (w tym na prawdziwym pakiecie picons/picons); wtyczka nie była jeszcze uruchomiona na fizycznym dekoderze.
