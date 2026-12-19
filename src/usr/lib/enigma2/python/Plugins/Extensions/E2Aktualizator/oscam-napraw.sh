#!/bin/sh
# OSCam Stability: podstawowa konfiguracja, wybór softcamu, uruchomienie i diagnoza.
# Istniejących plików konfiguracji NIE nadpisuje.
# Użycie: sh oscam-napraw.sh [port_webif]   (domyślnie 83)
PORT=${1:-83}
SERVICE=/etc/init.d/softcam.oscam-stability
CFGFILE=/etc/oscam-stability.configdir
DEFAULT=/etc/tuxbox/config
ERR=0
ok() { echo "[OK]    $*"; }
bad() { echo "[BLAD]  $*"; ERR=1; }

[ "$(id -u)" = 0 ] || { echo "Uruchom jako root."; exit 1; }
[ -x "$SERVICE" ] || { echo "Brak $SERVICE - najpierw zainstaluj OSCam Stability."; exit 1; }

find_config() {
	CONFIG=
	COUNT=0
	if [ -f "$CFGFILE" ]; then
		read -r CONFIG < "$CFGFILE"
		COUNT=1
		return
	fi
	SEEN=
	for d in /etc/tuxbox/config /etc/tuxbox/config/oscam* /etc/oscam /var/tuxbox/config /var/tuxbox/config/oscam*; do
		[ -f "$d/oscam.conf" ] || continue
		real=$(readlink -f "$d" 2>/dev/null || echo "$d")
		case " $SEEN " in *" $real "*) continue ;; esac
		SEEN="$SEEN $real"
		COUNT=$((COUNT + 1))
		[ -n "$CONFIG" ] || CONFIG=$real
	done
}

echo "=== 1. Konfiguracja"
find_config
if [ -z "$CONFIG" ]; then
	echo "Brak oscam.conf - tworze podstawowa konfiguracje w $DEFAULT (WebIF port $PORT)"
	mkdir -p "$DEFAULT"
	cat > "$DEFAULT/oscam.conf" <<EOF
# Utworzone przez Aktualizator E2 - podstawowa konfiguracja OSCam Stability
[global]
logfile                       = /tmp/oscam.log
maxlogsize                    = 512
nice                          = -1
clienttimeout                 = 5000
fallbacktimeout               = 2500
waitforcards                  = 1
preferlocalcards              = 1

[dvbapi]
enabled                       = 1
au                            = 1
pmt_mode                      = 0
request_mode                  = 1
user                          = dvbapiau
boxtype                       = dreambox

[webif]
httpport                      = $PORT
httprefresh                   = 15
httpallowed                   = 127.0.0.1,192.168.0.0-192.168.255.255,10.0.0.0-10.255.255.255,172.16.0.0-172.31.255.255
EOF
	[ -f "$DEFAULT/oscam.user" ] || cat > "$DEFAULT/oscam.user" <<EOF
[account]
user                          = dvbapiau
group                         = 1
au                            = 1
EOF
	[ -f "$DEFAULT/oscam.server" ] || cat > "$DEFAULT/oscam.server" <<EOF
# Czytniki dodaj w WebIF (Readers) albo tutaj. Przyklad karty w czytniku dekodera:
#[reader]
#label                        = karta
#protocol                     = internal
#device                       = /dev/sci0
#group                        = 1
#emmcache                     = 1,3,2,0
EOF
	[ -f "$DEFAULT/oscam.dvbapi" ] || : > "$DEFAULT/oscam.dvbapi"
	chmod 755 "$DEFAULT"
	CONFIG=$DEFAULT
	COUNT=1
	ok "Utworzono $DEFAULT/oscam.conf, oscam.user, oscam.server, oscam.dvbapi"
else
	ok "Konfiguracja: $CONFIG (bez zmian)"
fi
if [ ! -f "$CFGFILE" ]; then
	printf '%s\n' "$CONFIG" > "$CFGFILE"
	[ "$COUNT" -gt 1 ] && echo "Znaleziono $COUNT konfiguracje - uzywam $CONFIG (zapisano w $CFGFILE)"
fi

echo "=== 2. Wybor i uruchomienie softcamu"
CUR=$(readlink /etc/init.d/softcam 2>/dev/null)
case "$CUR" in
	softcam.oscam-stability|"$SERVICE") ;;
	"")
		if [ -e /etc/init.d/softcam ]; then
			mv /etc/init.d/softcam "/etc/init.d/softcam.bak-$(date +%Y%m%d%H%M%S)"
			echo "Przeniesiono nietypowy /etc/init.d/softcam do kopii"
		fi ;;
	*)
		echo "Zatrzymuje obecny softcam: $CUR"
		/etc/init.d/softcam stop >/dev/null 2>&1 ;;
esac
OTHER=
for p in /proc/[0-9]*; do
	exe=$(readlink "$p/exe" 2>/dev/null) || continue
	case "$exe" in
		/usr/lib/oscam-stability/*) ;;
		*/oscam*|*/OSCam*|*/Oscam*)
			echo "Zatrzymuje inny OSCam: $exe (PID ${p#/proc/})"
			kill "${p#/proc/}" 2>/dev/null
			OTHER="$OTHER ${p#/proc/}" ;;
	esac
done
for i in 1 2 3 4 5; do
	ALIVE=
	for pid in $OTHER; do [ -d "/proc/$pid" ] && ALIVE="$ALIVE $pid"; done
	[ -z "$ALIVE" ] && break
	sleep 1
done
for pid in $ALIVE; do kill -9 "$pid" 2>/dev/null; done
ln -sfn softcam.oscam-stability /etc/init.d/softcam
ok "Wybrany softcam: oscam-stability"
# wyjście do pliku: proces w tle nie może trzymać potoku konsoli Enigma2
"$SERVICE" restart > /tmp/oscam-stability-start.log 2>&1 < /dev/null
cat /tmp/oscam-stability-start.log
rm -f /tmp/oscam-stability-start.log

echo "=== 3. Diagnoza"
find_config
[ -d "$CONFIG" ] && ok "Katalog $CONFIG" || bad "Brak katalogu konfiguracji"
[ -f "$CONFIG/oscam.conf" ] && ok "oscam.conf" || bad "Brak oscam.conf"
RUN=0
for i in 1 2 3 4 5; do
	"$SERVICE" status >/dev/null 2>&1 && { RUN=1; break; }
	sleep 1
done
[ "$RUN" = 1 ] && ok "$("$SERVICE" status)" || bad "OSCam nie pracuje"
WEB=$(sed -n 's/^[[:space:]]*httpport[[:space:]]*=[[:space:]]*+\{0,1\}\([0-9][0-9]*\).*/\1/p' "$CONFIG/oscam.conf" 2>/dev/null | tail -n 1)
if [ -z "$WEB" ] || [ "$WEB" = 0 ]; then
	bad "WebIF wylaczony (brak httpport w $CONFIG/oscam.conf)"
else
	HEX=$(printf '%04X' "$WEB")
	TCP=
	for f in /proc/net/tcp /proc/net/tcp6; do [ -r "$f" ] && TCP="$TCP $f"; done
	OPEN=0
	for i in 1 2 3 4 5 6 7 8; do
		if awk -v p=":$HEX" '$4 == "0A" && substr($2, length($2) - 4) == p { f = 1 } END { exit (f ? 0 : 1) }' $TCP 2>/dev/null; then
			OPEN=1
			break
		fi
		sleep 1
	done
	IP=$(ip -4 addr show 2>/dev/null | awk '/inet / && $2 !~ /^127\./ { sub("/.*", "", $2); print $2; exit }')
	[ "$OPEN" = 1 ] && ok "Port $WEB otwarty - WebIF: http://${IP:-IP_DEKODERA}:$WEB" || bad "Port $WEB zamkniety"
fi
if [ "$ERR" != 0 ]; then
	LOG=$(sed -n 's/^[[:space:]]*logfile[[:space:]]*=[[:space:]]*\([^;]*\).*/\1/p' "$CONFIG/oscam.conf" 2>/dev/null | head -n 1)
	LOG=${LOG:-/tmp/oscam.log}
	[ -f "$LOG" ] && { echo "--- ostatnie linie $LOG"; tail -n 15 "$LOG"; }
fi
exit $ERR
