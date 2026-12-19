#!/bin/sh
# Instalacja / aktualizacja wtyczki Aktualizator E2 na OpenATV:
#   wget -qO- https://raw.githubusercontent.com/Baniak88/enigma2plugin/main/installer.sh | sh
set -e
RAW=https://raw.githubusercontent.com/Baniak88/enigma2plugin/main/packages
NAME=$(wget -qO- "$RAW/LATEST" | head -n1 | tr -d '\r')
case "$NAME" in
	enigma2-plugin-extensions-e2aktualizator_*_all.ipk) ;;
	*) echo "Nie udalo sie odczytac najnowszej wersji wtyczki."; exit 1 ;;
esac
echo "Pobieranie $NAME"
wget -q -O "/tmp/$NAME" "$RAW/$NAME"
opkg install "/tmp/$NAME"
rm -f "/tmp/$NAME"
echo "Gotowe. Uruchom ponownie GUI: Menu -> Standby/Restart -> Restart GUI (lub: init 4; sleep 3; init 3)"
