# -*- coding: utf-8 -*-
"""Aktualizator E2 – logika bez zależności od Enigma2 (testowalna na PC).

Funkcje:
  * listy kanałów Bzyk83 z enigma2.hswg.pl (zawsze najnowsze pliki ze strony),
  * pikony SRP z picons/picons dopasowane do usług w zainstalowanych bukietach,
  * skórka TvSat z github.com/Baniak88/enigma2-skin,
  * OSCam Stability z github.com/Baniak88/oscam-stabilny,
  * samoaktualizacja z github.com/Baniak88/enigma2plugin.
"""
import fnmatch
import glob
import json
import os
import posixpath
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
import unicodedata
import zipfile
from urllib.request import Request, urlopen

VERSION = "1.3.1"
UA = "Mozilla/5.0 (Linux; Enigma2) E2Aktualizator/" + VERSION

E2_DIR = "/etc/enigma2"
TUXBOX_DIR = "/etc/tuxbox"

BZYK_PAGE = "https://enigma2.hswg.pl/listy-kanalow-e2-by-bzyk83/"
BZYK_HOST = "https://enigma2.hswg.pl"

PICONS_API = "https://api.github.com/repos/picons/picons/releases?per_page=20"
PICONS_HTML = "https://github.com/picons/picons/releases"
PICONS_DL = "https://github.com/picons/picons/releases/download/%s/%s"

SKIN_PKG = "enigma2-plugin-skins-tvsat"
SKIN_API = "https://api.github.com/repos/Baniak88/enigma2-skin/contents/packages?ref=main"
SKIN_RAW = "https://raw.githubusercontent.com/Baniak88/enigma2-skin/main/"
SKIN_FILE = "TvSat/skin.xml"

OSCAM_PKG = "enigma2-softcams-oscam-stability"
OSCAM_REPO = "Baniak88/oscam-stabilny"
OSCAM_INSTALL_URL = "https://raw.githubusercontent.com/Baniak88/oscam-stabilny/main/install.sh"
OSCAM_FIX_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "oscam-napraw.sh")
OSCAM_SERVICE = "/etc/init.d/softcam.oscam-stability"
OSCAM_CONFIG_CANDIDATES = ("/etc/tuxbox/config", "/etc/tuxbox/config/oscam*", "/etc/oscam", "/var/tuxbox/config", "/var/tuxbox/config/oscam*")

PLUGIN_PKG = "enigma2-plugin-extensions-e2aktualizator"
PLUGIN_RAW = "https://raw.githubusercontent.com/Baniak88/enigma2plugin/main/"

LIST_LABELS = (
	("hb", "Hot Bird 13°E"),
	("dual", "Dual 13°E + 19.2°E"),
	("3x1", "3×1: 13°E, 19.2°E, 23.5°E"),
	("4x1", "4×1: 13°E, 19.2°E, 23.5°E, 28.2°E"),
	("5x1", "5×1: 13°E, 16°E, 19.2°E, 23.5°E, 28.2°E"),
	("6x1", "6×1: 4.8°E, 13°E, 16°E, 19.2°E, 23.5°E, 28.2°E"),
	("8x1", "8×1: 4.8°E … 28.2°E, 5°W, 0.8°W"),
)

PICON_SIZES = (
	("220x132-190x102", "220×132 (Full HD)"),
	("100x60-86x46", "100×60 (HD, mało miejsca)"),
)
PICON_STYLES = (
	("light.on.transparent", "jasne logo, przezroczyste tło (ciemne skórki)"),
	("dark.on.transparent", "ciemne logo, przezroczyste tło"),
	("dark.on.reflection", "ciemne logo z odbiciem"),
)


class UpdaterError(Exception):
	pass


def _noop(*args):
	pass


# --------------------------------------------------------------------------- HTTP

def _urlopen(url, timeout):
	return urlopen(Request(url, headers={"User-Agent": UA, "Accept": "*/*"}), timeout=timeout)


def _external_download(url, dest, timeout):
	"""Zapas dla starszych obrazów, w których urllib nie radzi sobie z TLS."""
	commands = (
		["wget", "-q", "-T", str(timeout), "-U", UA, "-O", dest, url],
		["curl", "-fsSL", "--connect-timeout", "20", "-A", UA, "-o", dest, url],
	)
	for cmd in commands:
		if shutil.which(cmd[0]) is None:
			continue
		try:
			if subprocess.call(cmd) == 0 and os.path.getsize(dest) > 0:
				return True
		except (OSError, subprocess.SubprocessError):
			pass
	return False


def download(url, dest, progress=_noop, timeout=60):
	"""Pobiera url do pliku dest. progress(pobrane_bajty, rozmiar_lub_0)."""
	part = dest + ".part"
	try:
		with _urlopen(url, timeout) as resp, open(part, "wb") as out:
			total = int(resp.headers.get("Content-Length") or 0)
			done = 0
			last = 0.0
			while True:
				chunk = resp.read(256 * 1024)
				if not chunk:
					break
				out.write(chunk)
				done += len(chunk)
				now = time.time()
				if now - last > 0.5:
					progress(done, total)
					last = now
		if total and done != total:
			raise UpdaterError("Przerwane pobieranie (%d z %d B)" % (done, total))
		os.replace(part, dest)
		return dest
	except Exception as err:
		_silent_remove(part)
		if _external_download(url, part, timeout):
			os.replace(part, dest)
			return dest
		_silent_remove(part)
		raise UpdaterError("Nie udało się pobrać %s\n%s" % (url, err))


def http_get(url, timeout=60):
	try:
		with _urlopen(url, timeout) as resp:
			return resp.read()
	except Exception as err:
		# osobny plik na wywołanie – źródła sprawdzane są równolegle z innymi operacjami
		fd, tmp = tempfile.mkstemp(prefix="e2akt-get-")
		os.close(fd)
		try:
			if _external_download(url, tmp, timeout):
				with open(tmp, "rb") as f:
					return f.read()
		finally:
			_silent_remove(tmp)
		raise UpdaterError("Nie udało się pobrać %s\n%s" % (url, err))


def _silent_remove(path):
	try:
		os.remove(path)
	except OSError:
		pass


def version_tuple(text):
	return tuple(int(x) for x in re.findall(r"\d+", text or ""))


def free_bytes(path):
	try:
		st = os.statvfs(path)
		return st.f_bavail * st.f_frsize
	except OSError:
		return 0


def pick_workdir(needed=0, candidates=("/media/hdd", "/media/usb", "/media/mmc", "/tmp")):
	"""Katalog roboczy z największą ilością wolnego miejsca (dysk/USB przed RAM)."""
	best, best_free = None, -1
	for base in candidates:
		if base != "/tmp" and not os.path.ismount(base):
			continue
		if not os.access(base, os.W_OK):
			continue
		free = free_bytes(base)
		if free > best_free:
			best, best_free = base, free
	if best is None or (needed and best_free < needed):
		raise UpdaterError("Za mało miejsca na pliki tymczasowe (potrzeba ok. %d MB). Podłącz dysk lub pendrive."
			% (needed // 1048576 + 1))
	work = os.path.join(best, "e2aktualizator-tmp")
	os.makedirs(work, exist_ok=True)
	return work


# --------------------------------------------------------------------------- opkg

def opkg_installed_version(package, status_files=("/var/lib/opkg/status", "/usr/lib/opkg/status")):
	for path in status_files:
		try:
			with open(path, encoding="utf-8", errors="ignore") as f:
				text = f.read()
		except OSError:
			continue
		for block in text.split("\n\n"):
			if re.search(r"^Package:\s*%s\s*$" % re.escape(package), block, re.M):
				if re.search(r"^Status:.*not-installed", block, re.M):
					return None
				m = re.search(r"^Version:\s*(\S+)", block, re.M)
				return m.group(1) if m else "?"
	return None


# --------------------------------------------------------------------------- listy kanałów

LINK_RE = re.compile(
	r"(?:https?://(?:www\.)?enigma2\.hswg\.pl)?/wp-content/uploads/(\d{4})/(\d{2})/([A-Za-z0-9_.\-]+)\.zip", re.I)
# „userbouquet.*.zip” na stronie to pojedynczy bukiet, a nie pełna lista z lamedb
LIST_EXCLUDE = ("downloader", "plugin", "picon", "kodi", "s4a", "userbouquet")
LIST_FILE_RE = re.compile(r"^(lamedb5?|bouquets\.(tv|radio)|userbouquet\..+|alternatives\..+|blacklist|whitelist)$", re.I)
OLD_LIST_RE = re.compile(r"^(lamedb5?|bouquets\.(tv|radio)|userbouquet\..+\.(tv|radio)|alternatives\..+\.(tv|radio))$")


def list_label(name):
	return dict(LIST_LABELS).get(name, name)


def parse_channel_lists(html):
	"""Zwraca najnowszy plik każdej listy: [{name, label, stamp, url}]."""
	found = {}
	for m in LINK_RE.finditer(html):
		year, month, fname = m.groups()
		low = fname.lower()
		if any(x in low for x in LIST_EXCLUDE):
			continue
		mm = re.match(r"^(.*?)(?:-(\d+))?$", low)
		name, suffix = mm.group(1), int(mm.group(2) or 0)
		key = (int(year), int(month), suffix)
		if name not in found or key > found[name]["key"]:
			found[name] = {
				"name": name,
				"label": list_label(name),
				# „-1”, „-2” w nazwie to poprawiony plik z tego samego miesiąca
				"stamp": "%s-%s" % (year, month) + (" (popr. %d)" % suffix if suffix else ""),
				"url": "%s/wp-content/uploads/%s/%s/%s.zip" % (BZYK_HOST, year, month, fname),
				"key": key,
			}
	order = [n for n, _ in LIST_LABELS]
	result = sorted(found.values(), key=lambda x: (order.index(x["name"]) if x["name"] in order else len(order), x["name"]))
	for item in result:
		del item["key"]
	return result


def fetch_channel_lists():
	html = http_get(BZYK_PAGE, 45).decode("utf-8", "ignore")
	lists = parse_channel_lists(html)
	if not lists:
		raise UpdaterError("Na stronie Bzyk83 nie znaleziono plików list kanałów.\nStrona mogła zmienić układ.")
	return lists


def _bouquet_files(e2dir):
	files = []
	for pattern in ("userbouquet.*.tv", "userbouquet.*.radio", "alternatives.*.tv", "alternatives.*.radio"):
		files.extend(glob.glob(os.path.join(e2dir, pattern)))
	return sorted(files)


def backup_channel_list(e2dir=E2_DIR, tuxdir=TUXBOX_DIR, backup_dir=None, keep=5):
	backup_dir = backup_dir or default_backup_dir()
	os.makedirs(backup_dir, exist_ok=True)
	path = os.path.join(backup_dir, "lista-kanalow-%s.tar.gz" % time.strftime("%Y%m%d-%H%M%S"))
	with tarfile.open(path, "w:gz") as tar:
		for name in sorted(os.listdir(e2dir)) if os.path.isdir(e2dir) else []:
			if OLD_LIST_RE.match(name) or name in ("blacklist", "whitelist"):
				tar.add(os.path.join(e2dir, name), arcname="enigma2/" + name)
		sat = os.path.join(tuxdir, "satellites.xml")
		if os.path.isfile(sat):
			tar.add(sat, arcname="tuxbox/satellites.xml")
	old = sorted(glob.glob(os.path.join(backup_dir, "lista-kanalow-*.tar.gz")))
	for stale in old[:-keep]:
		_silent_remove(stale)
	return path


def default_backup_dir():
	if os.path.ismount("/media/hdd") and os.access("/media/hdd", os.W_OK):
		return "/media/hdd/backup/e2aktualizator"
	return "/home/root/e2aktualizator-backup"


def install_channel_list(zip_path, e2dir=E2_DIR, tuxdir=TUXBOX_DIR, backup_dir=None):
	"""Instaluje listę z archiwum ZIP. Zwraca podsumowanie (dict)."""
	try:
		zf = zipfile.ZipFile(zip_path)
	except zipfile.BadZipFile:
		raise UpdaterError("Pobrany plik nie jest poprawnym archiwum ZIP.")
	with zf:
		infos = [i for i in zf.infolist() if not i.filename.endswith("/") and "__MACOSX" not in i.filename]
		by_dir = {}
		for info in infos:
			d, b = posixpath.split(info.filename.replace("\\", "/"))
			by_dir.setdefault(d, {})[b] = info
		roots = [d for d, files in by_dir.items()
			if any(k.lower() == "bouquets.tv" or k.lower().startswith("lamedb") for k in files)]
		if not roots:
			raise UpdaterError("Archiwum nie zawiera listy kanałów (brak lamedb / bouquets.tv).")
		root = max(roots, key=lambda d: (sum(1 for k in by_dir[d] if k.lower().startswith("userbouquet.")), -d.count("/")))
		files = {}
		for name, info in by_dir[root].items():
			if LIST_FILE_RE.match(name):
				low = name.lower()
				target = low if low.startswith(("lamedb", "bouquets.")) or low in ("blacklist", "whitelist") else name
				files[target] = info
		if "lamedb" not in files and "lamedb5" not in files:
			raise UpdaterError("W archiwum brakuje pliku lamedb.")
		if "bouquets.tv" not in files:
			raise UpdaterError("W archiwum brakuje pliku bouquets.tv.")
		sat = next((i for i in infos if posixpath.basename(i.filename).lower() == "satellites.xml"), None)

		os.makedirs(e2dir, exist_ok=True)
		backup = backup_channel_list(e2dir, tuxdir, backup_dir)
		for name in os.listdir(e2dir):
			if OLD_LIST_RE.match(name):
				_silent_remove(os.path.join(e2dir, name))
		for name, info in files.items():
			_atomic_write(os.path.join(e2dir, name), zf.read(info))
		sat_written = False
		if sat is not None:
			os.makedirs(tuxdir, exist_ok=True)
			data = zf.read(sat)
			target = os.path.join(tuxdir, "satellites.xml")
			old = None
			if os.path.isfile(target):
				with open(target, "rb") as f:
					old = f.read()
			if old != data:
				_atomic_write(target, data)
				sat_written = True

	with open(os.path.join(e2dir, "bouquets.tv"), encoding="utf-8", errors="ignore") as f:
		referenced = re.findall(r'FROM BOUQUET "([^"]+)"', f.read())
	missing = [b for b in referenced if not os.path.isfile(os.path.join(e2dir, b))]
	return {
		"root": root or "/",
		"files": len(files),
		"bouquets": len(referenced),
		"missing": missing,
		"channels": len(wanted_picons(e2dir)),
		"satellites": sat_written,
		"backup": backup,
	}


def _atomic_write(path, data):
	tmp = path + ".e2akt"
	with open(tmp, "wb") as f:
		f.write(data)
	os.replace(tmp, path)


def update_channel_list(item, progress=_noop, e2dir=E2_DIR, tuxdir=TUXBOX_DIR):
	tmp = "/tmp/e2akt-lista-%s.zip" % item["name"]
	progress("Pobieranie listy %s (%s)…" % (item["label"], item["stamp"]))
	download(item["url"], tmp, lambda d, t: progress("Pobieranie listy: %d kB" % (d // 1024)))
	try:
		progress("Instalowanie listy kanałów…")
		result = install_channel_list(tmp, e2dir, tuxdir)
	finally:
		_silent_remove(tmp)
	result["name"] = item["name"]
	result["stamp"] = item["stamp"]
	return result


# --------------------------------------------------------------------------- pikony

SERVICE_RE = re.compile(r"^#SERVICE\s+([0-9A-Fa-f]+(?::[0-9A-Fa-f]*){9})", re.M)
SRP_NAME_RE = re.compile(r"^[0-9A-F]+(?:_[0-9A-F]+){9}$")


def picon_name(ref):
	"""Nazwa pikony SRP (bez .png) dla referencji usługi albo None."""
	fields = ref.strip().upper().split(":")[:10]
	if len(fields) < 10 or not all(fields):
		return None
	try:
		flags = int(fields[1], 16)
		sid = int(fields[3], 16)
	except ValueError:
		return None
	# katalog / mustDescent / canDescent / znacznik / grupa (alternatywy)
	if flags & (0x1 | 0x2 | 0x4 | 0x40 | 0x80) or sid == 0:
		return None
	return "_".join(fields)


def picon_variants(name):
	"""Nazwy, pod którymi Enigma2 (OpenATV) szuka pikony – ta sama kolejność co getPiconName()."""
	fields = name.split("_")
	out = [name]
	if not fields[6].endswith("0000"):
		fields[6] = fields[6][:-4] + "0000"
		out.append("_".join(fields))
	if fields[0] != "1":
		fields[0] = "1"
		out.append("_".join(fields))
	if fields[2] != "1":
		fields[2] = "1"
		out.append("_".join(fields))
	return out


def wanted_picons(e2dir=E2_DIR):
	return set(bouquet_channels(e2dir))


SERVICE_FULL_RE = re.compile(r"^#SERVICE\s+(.+?)\s*$")


def lamedb_names(e2dir=E2_DIR):
	"""Nazwy usług z lamedb5 albo lamedb: {(sid, tsid, onid, ns): nazwa}."""
	names = {}
	path5 = os.path.join(e2dir, "lamedb5")
	try:
		if os.path.isfile(path5):
			with open(path5, encoding="utf-8", errors="ignore") as f:
				for line in f:
					m = re.match(r'^s:([0-9a-fA-F]+):([0-9a-fA-F]+):([0-9a-fA-F]+):([0-9a-fA-F]+):\d+:\d+(?::\d+)?,"(.*?)"', line)
					if m:
						names[(int(m.group(1), 16), int(m.group(3), 16), int(m.group(4), 16), int(m.group(2), 16))] = m.group(5)
			return names
		with open(os.path.join(e2dir, "lamedb"), encoding="utf-8", errors="ignore") as f:
			lines = f.read().split("\n")
	except OSError:
		return names
	try:
		i = lines.index("services") + 1
	except ValueError:
		return names
	while i + 1 < len(lines) and lines[i] != "end":
		parts = lines[i].split(":")
		if len(parts) >= 4:
			try:
				names[(int(parts[0], 16), int(parts[2], 16), int(parts[3], 16), int(parts[1], 16))] = lines[i + 1]
			except ValueError:
				pass
		i += 3
	return names


def bouquet_channels(e2dir=E2_DIR):
	"""{nazwa SRP: {"names": nazwy kanału, "ref": referencja, "bouquet": plik}} dla kanałów z bukietów."""
	lamedb = None
	channels = {}
	for path in _bouquet_files(e2dir):
		try:
			with open(path, encoding="utf-8", errors="ignore") as f:
				lines = f.read().splitlines()
		except OSError:
			continue
		for i, line in enumerate(lines):
			m = SERVICE_FULL_RE.match(line)
			if not m:
				continue
			ref = m.group(1)
			name = picon_name(ref)
			fields = ref.split(":", 11)
			iptv = len(fields) >= 12 and fields[0] in ("4097", "5001", "5002", "8193") and fields[1] == "0"
			if not name:
				if not iptv:
					continue
				label = fields[11].strip()
				if i + 1 < len(lines) and lines[i + 1].startswith("#DESCRIPTION"):
					label = lines[i + 1][12:].strip(": ")
				candidates = snp_candidates(label)
				if not candidates:
					continue
				name = candidates[0]
			entry = channels.setdefault(name, {"names": [], "ref": ":".join(fields[:10]), "bouquet": os.path.basename(path), "iptv": iptv})
			entry["iptv"] = entry["iptv"] or iptv
			entry.setdefault("refs", set()).add("_".join(ref.upper().split(":")[:10]))
			if len(fields) > 11 and fields[11].strip():
				entry["names"].append(fields[11].strip())
			if i + 1 < len(lines) and lines[i + 1].startswith("#DESCRIPTION"):
				entry["names"].append(lines[i + 1][12:].strip(": ").strip())
			if lamedb is None:
				lamedb = lamedb_names(e2dir)
			if not iptv:
				f = name.split("_")
				key = (int(f[3], 16), int(f[4], 16), int(f[5], 16), int(f[6], 16))
				if key in lamedb:
					entry["names"].append(lamedb[key])
	for entry in channels.values():
		entry["names"] = [n for n in dict.fromkeys(entry["names"]) if n]
	return channels


_SNP_BLACKLIST = set('\\/:*?"<>|\0')


def snp_candidates(service_name):
	"""Nazwy pikon po nazwie kanału – ta sama kolejność co getPiconName() w OpenATV."""
	name = "".join(c for c in service_name if not (0x80 <= ord(c) <= 0x9F))
	name = "".join(c for c in unicodedata.normalize("NFKD", name) if c not in _SNP_BLACKLIST and ord(c) > 31).strip().lower()
	if not name or "sid 0x" in name or name in ("__", ".", ".."):
		return []
	legacy = re.sub("[^a-z0-9]", "", name.replace("&", "and").replace("+", "plus").replace("*", "star"))
	strip = lambda x: re.sub(r"(fhd|uhd|hd|sd|4k)$", "", x).strip()
	out = [name, legacy, strip(name), strip(legacy)]
	return [x for x in dict.fromkeys(out) if x]


def iptv_source_names(label):
	"""Znane prefiksy dostawców i jakości; bez dopasowania przybliżonego."""
	label = unicodedata.normalize("NFKC", label)
	label = re.sub(r"^\s*(?:[A-Z]{2}(?:[- ]VIP)?|PLAY\+|4K)\s*\|\s*", "", label, flags=re.I)
	label = re.sub(r"(?:\s+(?:FHD|UHD|HD|SD|4K(?:/UHD|\+)?|UHD/4K|RAW|HEVC|H265)|\s+\(NA\))+$", "", label, flags=re.I).strip()
	key = re.sub(r"[^a-z0-9]", "", label.lower().replace("ł", "l"))
	if key in ("kanalzero", "kanalzerotv"):
		return ["kanal zero tv"]
	if key in ("canalfilm", "canalplusfilm"):
		return ["canal+ film hd", "canalplusfilmhd", "canalplusfilm"]
	return snp_candidates(label)


def known_logo(label):
	return tuple(iptv_source_names(label)) in (
		("kanal zero tv",),
		("canal+ film hd", "canalplusfilmhd", "canalplusfilm"),
	)


def source_identity(label):
	candidates = iptv_source_names(label)
	return candidates[-1] if candidates else ""


def picon_present(name, dest_dir):
	variants = picon_variants(name) if SRP_NAME_RE.match(name) else [name]
	return any(os.path.isfile(os.path.join(dest_dir, v + ".png")) for v in variants)


def find_picon_release(size, style, kind="srp"):
	prefix = "enigma2-plugin-picons-%s-full.%s.%s_" % (kind, size, style)
	try:
		releases = json.loads(http_get(PICONS_API, 30).decode("utf-8"))
		for rel in releases:
			tag = rel.get("tag_name", "")
			if tag.startswith("channellists") or rel.get("draft") or rel.get("prerelease"):
				continue
			for asset in rel.get("assets", []):
				name = asset.get("name", "")
				if name.startswith(prefix) and name.endswith(".ipk"):
					return {"tag": tag, "url": asset["browser_download_url"], "size": int(asset.get("size") or 0)}
	except Exception:
		pass  # np. limit zapytań API – zapasowo strona HTML
	html = http_get(PICONS_HTML, 30).decode("utf-8", "ignore")
	tags = sorted(set(re.findall(r"/picons/picons/releases/tag/(\d{4}-\d{2}-\d{2}--\d{2}-\d{2}-\d{2})", html)), reverse=True)
	if not tags:
		raise UpdaterError("Nie znaleziono aktualnego wydania pikon w picons/picons.")
	tag = tags[0]
	return {"tag": tag, "url": PICONS_DL % (tag, "%s%s_all.ipk" % (prefix, tag)), "size": 0}


def ar_members(path):
	with open(path, "rb") as f:
		if f.read(8) != b"!<arch>\n":
			raise UpdaterError("Pakiet pikon ma nieznany format (to nie jest .ipk).")
		while True:
			header = f.read(60)
			if len(header) < 60:
				return
			name = header[:16].decode("ascii", "ignore").strip().rstrip("/")
			size = int(header[48:58].decode("ascii").strip())
			offset = f.tell()
			yield name, offset, size
			f.seek(offset + size + (size % 2))


def extract_ipk_data(ipk_path, workdir):
	"""Wycina data.tar.* z pakietu .ipk (format ar albo tar.gz)."""
	with open(ipk_path, "rb") as f:
		is_ar = f.read(8).startswith(b"!<arch>")
	if not is_ar:
		with tarfile.open(ipk_path) as outer:
			member = next((m for m in outer.getmembers() if posixpath.basename(m.name).startswith("data.tar")), None)
			if member is None:
				raise UpdaterError("Pakiet nie zawiera data.tar.")
			dest = os.path.join(workdir, posixpath.basename(member.name))
			with outer.extractfile(member) as src, open(dest, "wb") as out:
				shutil.copyfileobj(src, out, 1 << 20)
			return dest
	for name, offset, size in ar_members(ipk_path):
		if name.startswith("data.tar"):
			dest = os.path.join(workdir, name)
			with open(ipk_path, "rb") as src, open(dest, "wb") as out:
				src.seek(offset)
				left = size
				while left:
					chunk = src.read(min(left, 1 << 20))
					if not chunk:
						raise UpdaterError("Uszkodzony pakiet pikon.")
					out.write(chunk)
					left -= len(chunk)
			return dest
	raise UpdaterError("Pakiet nie zawiera data.tar.")


class _TarStream(object):
	"""Strumieniowe czytanie tar(.gz/.xz); gdy Python nie ma lzma, używa xz/unxz."""

	def __init__(self, path):
		self.path = path
		self.proc = None
		self.tar = None

	def __enter__(self):
		try:
			self.tar = tarfile.open(self.path, mode="r|*")
		except (tarfile.CompressionError, tarfile.ReadError, ImportError):
			if not self.path.endswith((".xz", ".lzma")):
				raise UpdaterError("Nie można rozpakować %s" % os.path.basename(self.path))
			for cmd in (["xz", "-dc", self.path], ["unxz", "-c", self.path]):
				if shutil.which(cmd[0]):
					self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
					self.tar = tarfile.open(fileobj=self.proc.stdout, mode="r|")
					break
			else:
				raise UpdaterError("Brak obsługi xz (zainstaluj: opkg install xz).")
		return self.tar

	def __exit__(self, *exc):
		try:
			self.tar.close()
		finally:
			if self.proc:
				self.proc.stdout.close()
				self.proc.kill()
				self.proc.wait()
		return False


def _norm(path):
	path = posixpath.normpath(path)
	while path.startswith("./"):
		path = path[2:]
	return path.lstrip("/")


def extract_matching_picons(data_path, wanted, dest_dir, progress=_noop):
	"""Kopiuje z data.tar tylko pikony o nazwach z `wanted`. Obsługuje symlinki i hardlinki.

	wanted: zbiór nazw (zapis pod tą samą nazwą) albo słownik nazwa_w_pakiecie -> nazwy docelowe.
	"""
	if not isinstance(wanted, dict):
		wanted = {name: (name,) for name in wanted}
	os.makedirs(dest_dir, exist_ok=True)
	installed = set()
	claimed = set()   # pierwsze trafienie wygrywa (kolejność jak w pakiecie)
	pending = {}  # ścieżka w archiwum -> nazwy docelowe

	def write(fileobj, names):
		data = fileobj.read()
		for name in names:
			_atomic_write(os.path.join(dest_dir, name + ".png"), data)
			installed.add(name)

	def link_target(member):
		if member.issym():
			return _norm(posixpath.join(posixpath.dirname(member.name), member.linkname))
		return _norm(member.linkname)

	with _TarStream(data_path) as tar:
		for count, member in enumerate(tar, 1):
			if count % 2000 == 0:
				progress("Przeszukiwanie pakietu pikon: %d plików, dopasowano %d" % (count, len(installed)))
			base = posixpath.basename(member.name)
			if not base.endswith(".png") or posixpath.basename(posixpath.dirname(member.name)) != "picon":
				continue
			targets = [t for t in wanted.get(base[:-4], ()) if t not in installed and t not in claimed]
			if not targets:
				continue
			claimed.update(targets)
			if member.isfile():
				write(tar.extractfile(member), targets)
			elif member.issym() or member.islnk():
				pending.setdefault(link_target(member), set()).update(targets)

	rounds = 0
	while pending and rounds < 4:
		rounds += 1
		progress("Rozwiązywanie dowiązań pikon (%d)…" % len(pending))
		following = {}
		with _TarStream(data_path) as tar:
			for member in tar:
				path = _norm(member.name)
				names = pending.pop(path, None)
				if not names:
					continue
				if member.isfile():
					write(tar.extractfile(member), names)
				elif member.issym() or member.islnk():
					following.setdefault(link_target(member), set()).update(names)
				if not pending:
					break
		pending = following
	return installed


def _download_and_extract(kind, size, style, wanted, dest_dir, progress, label):
	progress("Szukanie najnowszych pikon %s (picons/picons)…" % label)
	release = find_picon_release(size, style, kind)
	needed = int(release["size"] * 2.2) if release["size"] else 400 * 1048576
	work = pick_workdir(needed)
	ipk = os.path.join(work, "picons-%s.ipk" % kind)
	try:
		def dl(done, total):
			if total:
				progress("Pobieranie pikon %s: %d%% z %d MB" % (label, done * 100 // total, total // 1048576))
			else:
				progress("Pobieranie pikon %s: %d MB" % (label, done // 1048576))
		download(release["url"], ipk, dl, timeout=90)
		progress("Rozpakowywanie pakietu pikon %s…" % label)
		data = extract_ipk_data(ipk, work)
		_silent_remove(ipk)
		return release, extract_matching_picons(data, wanted, dest_dir, progress)
	finally:
		shutil.rmtree(work, ignore_errors=True)


def default_report_path():
	if os.path.ismount("/media/hdd") and os.access("/media/hdd", os.W_OK):
		return "/media/hdd/e2aktualizator-brakujace-pikony.txt"
	return "/home/root/e2aktualizator-brakujace-pikony.txt"


def write_missing_report(path, missing, channels):
	os.makedirs(os.path.dirname(path), exist_ok=True)
	lines = [
		"Kanały bez pikony lub bez potwierdzonego dopasowania – Aktualizator E2 %s, %s" % (VERSION, time.strftime("%Y-%m-%d %H:%M")),
		"Brakujące / niepotwierdzone: %d. Format: nazwa kanału | plik pikony do dodania | bukiet" % len(missing),
		"Pikonę możesz wgrać ręcznie pod podaną nazwą albo zgłosić kanał na github.com/picons/picons",
		"",
	]
	for name in sorted(missing, key=lambda n: (channels[n]["bouquet"], (channels[n]["names"] or [n])[0].lower())):
		ch = channels[name]
		lines.append("%s | %s.png | %s" % ((ch["names"] or ["(bez nazwy)"])[0], name, ch["bouquet"]))
	with open(path, "w", encoding="utf-8") as f:
		f.write("\n".join(lines) + "\n")
	return path


def update_picons(dest_dir, size, style, clean=False, progress=_noop, e2dir=E2_DIR, by_name=True, report_path=None):
	channels = bouquet_channels(e2dir)
	if not channels:
		raise UpdaterError("W bukietach nie ma kanałów. Najpierw zainstaluj listę kanałów.")
	mount = _mount_of(dest_dir)
	if mount.startswith("/media/") and not os.path.ismount(mount):
		raise UpdaterError("Nośnik %s nie jest podłączony. Zmień katalog pikon w ustawieniach." % mount)
	os.makedirs(dest_dir, exist_ok=True)

	backup = None
	installed = set()
	conflicts = set()
	verified = set()
	owners = {}
	for name, ch in channels.items():
		for ref in ch.get("refs", ()):
			for variant in picon_variants(ref):
				owners.setdefault(variant, set()).add(name)

	def save_old(target):
		nonlocal backup
		if not os.path.lexists(target):
			return
		if backup is None:
			backup = tempfile.mkdtemp(prefix="e2akt-picon-backup-", dir=dest_dir)
		old = os.path.join(backup, os.path.basename(target))
		if not os.path.lexists(old):
			shutil.copy2(target, old, follow_symlinks=False)

	def publish(staged, source, output):
		target = os.path.join(dest_dir, output + ".png")
		with open(os.path.join(staged, source + ".png"), "rb") as f:
			data = f.read()
		if os.path.isfile(target):
			with open(target, "rb") as f:
				if f.read() == data:
					installed.add(output)
					return
		save_old(target)
		_atomic_write(target, data)
		installed.add(output)

	# SRP tylko dla usług satelitarnych (identyfikatory IPTV bywają sztuczne).
	wanted = {v for name, ch in channels.items() if not ch["iptv"] for v in picon_variants(name)}
	with tempfile.TemporaryDirectory(prefix="e2akt-srp-", dir=dest_dir) as staged:
		release, got = _download_and_extract("srp", size, style, wanted, staged, progress, "SRP")
		for name in got:
			publish(staged, name, name)
		srp_matched = sum(1 for n in channels if not channels[n]["iptv"] and any(v in got for v in picon_variants(n)))

	# SNP także dla istniejących pikon IPTV oraz znanych zmian nazw SAT.
	plans = {}
	name_owners = {}
	if by_name:
		for name, ch in channels.items():
			labels = ch["names"]
			if not (ch["iptv"] or not picon_present(name, dest_dir) or any(known_logo(label) for label in labels)):
				continue
			identities = {source_identity(label) for label in labels} - {""}
			if ch["iptv"] and len(identities) != 1:
				conflicts.add(name)
				continue
			candidates = list(dict.fromkeys(v for label in labels for v in (
				iptv_source_names(label) if ch["iptv"] or known_logo(label) else snp_candidates(label))))
			if not candidates:
				continue
			outputs = [name]
			if ch["iptv"]:
				outputs += [v for label in labels for v in snp_candidates(label)]
			outputs = list(dict.fromkeys(outputs))
			plans[name] = (candidates, outputs, identities)
			for output in outputs:
				name_owners.setdefault(output, set()).update(identities or {name})

	snp_matched = 0
	if plans:
		candidates = {v for plan in plans.values() for v in plan[0]}
		with tempfile.TemporaryDirectory(prefix="e2akt-snp-", dir=dest_dir) as staged:
			_, got = _download_and_extract("utf8snp", size, style, candidates, staged, progress, "po nazwie")
			for name, (candidates, outputs, identities) in plans.items():
				source = next((v for v in candidates if v in got), None)
				if source is None:
					if channels[name]["iptv"]:
						conflicts.add(name)  # stary plik nie oznacza potwierdzonego logo
					continue
				if any(len(name_owners[o]) > 1 for o in outputs):
					conflicts.add(name)
					continue
				for output in outputs:
					publish(staged, source, output)
				verified.add(name)
				snp_matched += 1

		# Wspólny SRP z SID=0 zasłania pikony SNP wszystkich różnych kanałów.
		# Usuwamy tylko wspólny plik po kopii, nigdy plik należący do SAT.
		for ref, names in owners.items():
			if not SRP_NAME_RE.fullmatch(ref) or int(ref.split("_")[3], 16) != 0:
				continue
			if not names.intersection(verified) or not all(channels[n]["iptv"] for n in names):
				continue
			identities = {source_identity(label) for n in names for label in channels[n]["names"]} - {""}
			if len(identities) < 2:
				continue
			target = os.path.join(dest_dir, ref + ".png")
			if os.path.lexists(target):
				save_old(target)
				os.remove(target)
				progress("Usunięto wspólną pikonę SID=0 (kopia zachowana): " + ref)

	removed = 0
	if clean:
		keep = set(owners) | set(installed)
		for fn in os.listdir(dest_dir):
			if fn.endswith(".png") and SRP_NAME_RE.match(fn[:-4]) and fn[:-4] not in keep:
				target = os.path.join(dest_dir, fn)
				save_old(target)
				_silent_remove(target)
				removed += 1

	# Nie raportuj samego istnienia starego pliku IPTV jako sukcesu, gdy SNP nie potwierdziło nazwy.
	missing = [n for n in channels if n in conflicts or not picon_present(n, dest_dir)]
	report = write_missing_report(report_path or default_report_path(), missing, channels) if missing else None
	if not missing:
		_silent_remove(report_path or default_report_path())
	if backup:
		progress("Kopia zmienionych pikon: " + backup)
	return {
		"channels": len(channels),
		"matched": len(channels) - len(missing),
		"srp": srp_matched,
		"snp": snp_matched,
		"files": len(installed),
		"removed": removed,
		"missing": len(missing),
		"missing_names": [(channels[n]["names"] or [n])[0] for n in missing[:8]],
		"report": report,
		"backup": backup,
		"conflicts": len(conflicts),
		"tag": release["tag"],
		"dest": dest_dir,
	}


def _mount_of(path):
	parts = os.path.abspath(path).split("/")
	return "/".join(parts[:3]) if len(parts) > 2 else path


def read_missing_report(path):
	"""Wiersze raportu brakujących pikon: [(kanał, plik, bukiet)]."""
	try:
		with open(path, encoding="utf-8", errors="ignore") as f:
			lines = f.read().splitlines()
	except OSError:
		return []
	body = lines[lines.index("") + 1:] if "" in lines else lines
	return [tuple(line.rsplit(" | ", 2)) for line in body if line.count(" | ") >= 2]


# --------------------------------------------------------------------------- skórka TvSat

SKIN_IPK_RE = re.compile(r"^enigma2-plugin-skins-tvsat_([0-9][0-9.]*)_all\.ipk$")


def latest_skin():
	names = []
	try:
		entries = json.loads(http_get(SKIN_API, 30).decode("utf-8"))
		names = [e.get("name", "") for e in entries if isinstance(e, dict)]
	except Exception:
		pass
	candidates = [(version_tuple(m.group(1)), m.group(1), n) for n in names for m in [SKIN_IPK_RE.match(n)] if m]
	if candidates:
		_, version, name = max(candidates)
	else:
		version = http_get(SKIN_RAW + "TvSat/VERSION", 30).decode("utf-8", "ignore").strip()
		if not re.match(r"^[0-9][0-9.]*$", version):
			raise UpdaterError("Nie udało się ustalić wersji skórki TvSat.")
		name = "%s_%s_all.ipk" % (SKIN_PKG, version)
	return {
		"version": version,
		"url": SKIN_RAW + "packages/" + name,
		"installed": opkg_installed_version(SKIN_PKG),
	}


def opkg_install_cmd(url, tmpname, reinstall=False):
	tmp = "/tmp/" + tmpname
	force = " --force-reinstall" if reinstall else ""
	return ("wget -T 90 -O %s '%s' && opkg install%s %s; RC=$?; rm -f %s; exit $RC"
		% (tmp, url, force, tmp, tmp))


# --------------------------------------------------------------------------- OSCam

def parse_oscam_installer(script, arch):
	"""Odczytuje z install.sh paczkę dla danej architektury. Zwraca dict albo zgłasza UpdaterError."""
	in_case = False
	patterns = None
	tag = asset = fail = None
	for raw in script.splitlines():
		line = raw.strip()
		if re.match(r'^case\s+"?\$ARCH"?\s+in', line):
			in_case = True
			continue
		if not in_case:
			continue
		if line == "esac":
			break
		m = re.match(r"^([^\s()=]+)\)\s*$", line)
		if m and patterns is None:
			patterns = m.group(1).split("|")
			tag = asset = fail = None
			continue
		if patterns is None:
			continue
		m = re.match(r"^(TAG|ASSET)=(\S+)$", line)
		if m:
			value = m.group(2).strip("\"'")
			if m.group(1) == "TAG":
				tag = value
			else:
				asset = value
			continue
		m = re.match(r'^fail\s+"(.*)"', line)
		if m:
			fail = m.group(1).replace("$ARCH", arch)
		if line.endswith(";;"):
			if any(fnmatch.fnmatch(arch, p) for p in patterns):
				if tag and asset:
					version = re.search(r"_(\d+(?:\.\d+)+)", asset)
					return {
						"tag": tag,
						"asset": asset,
						"version": version.group(1) if version else "",
						"url": "https://github.com/%s/releases/download/%s/%s" % (OSCAM_REPO, tag, asset),
					}
				raise UpdaterError(fail or "Brak paczki OSCam dla architektury %s." % arch)
			patterns = None
	raise UpdaterError("Brak paczki OSCam dla architektury %s." % arch)


def oscam_status(arch=None):
	arch = arch or os.uname()[4]
	script = http_get(OSCAM_INSTALL_URL, 30).decode("utf-8", "ignore")
	result = {"arch": arch, "installed": opkg_installed_version(OSCAM_PKG), "plan": None, "error": None}
	try:
		result["plan"] = parse_oscam_installer(script, arch)
	except UpdaterError as err:
		result["error"] = str(err)
	return result


def oscam_fix_cmd(port=83):
	"""Konfiguracja (jeśli brak), wybór softcamu, start i diagnoza – skrypt dołączony do wtyczki."""
	return "sh '%s' %d" % (OSCAM_FIX_SCRIPT, int(port))


def oscam_install_cmd(port=83):
	"""Pełna instalacja: oryginalny install.sh, a potem konfiguracja + uruchomienie."""
	return "\n".join([
		"wget -T 90 -O /tmp/oscam-install.sh '%s' || { echo 'Nie udalo sie pobrac install.sh'; exit 1; }" % OSCAM_INSTALL_URL,
		"sh /tmp/oscam-install.sh",
		"rm -f /tmp/oscam-install.sh",
		"if [ -x %s ]; then echo; %s; else echo 'OSCam Stability nie zostal zainstalowany.'; exit 1; fi" % (OSCAM_SERVICE, oscam_fix_cmd(port)),
	])


def _oscam_httpport(conf):
	try:
		with open(conf, encoding="utf-8", errors="ignore") as f:
			text = f.read()
	except OSError:
		return None
	ports = re.findall(r"^\s*httpport\s*=\s*\+?(\d+)", text, re.M | re.I)
	return int(ports[-1]) if ports else None


def _listening_ports(root=""):
	ports = set()
	for name in ("proc/net/tcp", "proc/net/tcp6"):
		try:
			with open(os.path.join(root or "/", name)) as f:
				next(f, None)
				for line in f:
					parts = line.split()
					if len(parts) > 3 and parts[3] == "0A":
						ports.add(int(parts[1].rsplit(":", 1)[1], 16))
		except (OSError, ValueError):
			pass
	return ports


def oscam_health(root=""):
	"""Stan OSCam Stability: konfiguracja, proces, wybór softcamu i port WebIF."""
	def p(path):
		return os.path.join(root, path.lstrip("/")) if root else path
	config = None
	try:
		with open(p("/etc/oscam-stability.configdir")) as f:
			config = f.readline().strip() or None
	except OSError:
		for pattern in OSCAM_CONFIG_CANDIDATES:
			found = [d for d in sorted(glob.glob(p(pattern))) if os.path.isfile(os.path.join(d, "oscam.conf"))]
			if found:
				config = found[0][len(root):] if root else found[0]
				break
	conf = bool(config) and os.path.isfile(p(os.path.join(config, "oscam.conf")))
	running = False
	try:
		with open(p("/var/run/oscam-stability/oscam.pid")) as f:
			pid = f.read().strip()
		running = pid.isdigit() and os.readlink(p("/proc/%s/exe" % pid)).startswith("/usr/lib/oscam-stability/")
	except OSError:
		pass
	try:
		selected = os.readlink(p("/etc/init.d/softcam")).endswith("softcam.oscam-stability")
	except OSError:
		selected = False
	port = _oscam_httpport(p(os.path.join(config, "oscam.conf"))) if conf else None
	port_open = bool(port) and port in _listening_ports(root)
	problems = []
	if not config or not os.path.isdir(p(config)):
		problems.append("Brakuje katalogu /etc/tuxbox/config/")
	if not conf:
		problems.append("Brakuje oscam.conf")
	if not selected:
		problems.append("OSCam Stability nie jest wybrany jako softcam")
	if not running:
		problems.append("OSCam nie pracuje")
	if conf and not port:
		problems.append("WebIF wyłączony (brak httpport)")
	elif port and not port_open:
		problems.append("Port %d jest zamknięty" % port)
	return {"config": config, "conf": conf, "running": running, "selected": selected,
		"port": port, "port_open": port_open, "problems": problems}


def oscam_update_cmd(plan, port=83):
	"""Aktualizacja już zainstalowanego OSCam Stability: SHA256 + kopia konfiguracji + opkg."""
	tmp = "/tmp/" + plan["asset"]
	return "\n".join([
		"set -e",
		"wget -T 90 -O %s '%s'" % (tmp, plan["url"]),
		"wget -T 90 -O %s.sha256 '%s.sha256'" % (tmp, plan["url"]),
		"if [ \"$(awk 'NR==1{print $1}' %s.sha256)\" != \"$(sha256sum %s | awk '{print $1}')\" ]; then echo 'SHA256 niezgodne - przerwano'; rm -f %s %s.sha256; exit 1; fi" % (tmp, tmp, tmp, tmp),
		"echo 'SHA256 OK'",
		"mkdir -p /root/oscam-stability-backup",
		"for d in /etc/tuxbox/config /etc/tuxbox/config/oscam* /etc/oscam; do if [ -f \"$d/oscam.conf\" ]; then tar -czf \"/root/oscam-stability-backup/config$(echo $d | tr / _)-$(date +%Y%m%d-%H%M%S).tar.gz\" -C / \"${d#/}\"; echo \"Kopia konfiguracji: $d\"; fi; done",
		"opkg install %s" % tmp,
		"rm -f %s %s.sha256" % (tmp, tmp),
		"echo",
		oscam_fix_cmd(port),
	])


# --------------------------------------------------------------------------- samoaktualizacja

def latest_plugin():
	name = http_get(PLUGIN_RAW + "packages/LATEST", 30).decode("utf-8", "ignore").strip()
	m = re.match(r"^%s_([0-9.]+)_all\.ipk$" % re.escape(PLUGIN_PKG), name)
	if not m:
		raise UpdaterError("Nieprawidłowy plik packages/LATEST w repozytorium wtyczki.")
	return {"version": m.group(1), "url": PLUGIN_RAW + "packages/" + name,
		"newer": version_tuple(m.group(1)) > version_tuple(VERSION)}


# --------------------------------------------------------------------------- przegląd źródeł

SOURCES = (
	("lista", "Lista kanałów Bzyk83", "enigma2.hswg.pl"),
	("picony", "Pikony", "github.com/picons/picons"),
	("skorka", "Skórka TvSat", "github.com/Baniak88/enigma2-skin"),
	("oscam", "OSCam Stability", "github.com/Baniak88/oscam-stabilny"),
	("wtyczka", "Aktualizator E2", "github.com/Baniak88/enigma2plugin"),
)


def source_state(installed, available, numeric=False):
	"""ok – aktualne, update – jest nowsze, new – jeszcze nie zainstalowane."""
	if not installed:
		return "new"
	if numeric:
		return "update" if version_tuple(available) > version_tuple(installed) else "ok"
	return "ok" if installed == available else "update"


def check_sources(list_name, list_installed, picon_size, picon_style, picon_installed, found=_noop):
	"""Sprawdza każde źródło niezależnie; błąd jednego nie blokuje pozostałych.

	list_installed: „nazwa data”, np. „dual 2026-11”; picon_installed: data wydania pikon.
	Zwraca {klucz: {installed, available, state, error}}, found(klucz, wynik) po każdym źródle.
	"""
	def lista():
		item = next((x for x in fetch_channel_lists() if x["name"] == list_name), None)
		if item is None:
			raise UpdaterError("Na stronie nie ma listy „%s”." % list_label(list_name))
		available = "%s %s" % (item["name"], item["stamp"])
		return list_installed, available, source_state(list_installed, available)

	def picony():
		available = find_picon_release(picon_size, picon_style)["tag"][:10]
		return picon_installed, available, source_state(picon_installed, available)

	def skorka():
		info = latest_skin()
		return info["installed"], info["version"], source_state(info["installed"], info["version"], True)

	def oscam():
		st = oscam_status()
		if st["error"]:
			return st["installed"], None, "na", "Brak paczki OSCam dla procesora %s." % st["arch"]
		return st["installed"], st["plan"]["version"], source_state(st["installed"], st["plan"]["version"], True)

	def wtyczka():
		info = latest_plugin()
		return VERSION, info["version"], "update" if info["newer"] else "ok"

	checks = {"lista": lista, "picony": picony, "skorka": skorka, "oscam": oscam, "wtyczka": wtyczka}
	results = {}
	for key, _, _ in SOURCES:
		try:
			installed, available, state, error = (checks[key]() + ("",))[:4]
		except Exception as err:
			installed, available, state, error = None, None, "error", str(err)
			if key == "lista":
				installed = list_installed
			elif key == "picony":
				installed = picon_installed
			elif key == "skorka":
				installed = opkg_installed_version(SKIN_PKG)
			elif key == "oscam":
				installed = opkg_installed_version(OSCAM_PKG)
			else:
				installed = VERSION
		results[key] = {"installed": installed or "", "available": available or "", "state": state, "error": error}
		found(key, results[key])
	return results
