#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Buduje packages/enigma2-plugin-extensions-e2aktualizator_<wersja>_all.ipk z katalogu src/.

Użycie:  python3 build_ipk.py
"""
import gzip
import io
import os
import re
import tarfile

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "src")
OUT = os.path.join(ROOT, "packages")
CORE = os.path.join(SRC, "usr/lib/enigma2/python/Plugins/Extensions/E2Aktualizator/core.py")
PKG = "enigma2-plugin-extensions-e2aktualizator"
MTIME = 1766102400  # stała data => powtarzalne paczki

with open(CORE, encoding="utf-8") as f:
	VERSION = re.search(r'^VERSION = "([^"]+)"', f.read(), re.M).group(1)

CONTROL = """Package: %s
Version: %s
Description: Aktualizator E2 - lista kanalow Bzyk83, pikony do listy, skorka TvSat, OSCam Stability
Architecture: all
Section: extra
Priority: optional
Maintainer: Baniak88 <https://github.com/Baniak88/enigma2plugin>
Homepage: https://github.com/Baniak88/enigma2plugin
Depends: enigma2
""" % (PKG, VERSION)

POSTINST = """#!/bin/sh
echo "Aktualizator E2 %s zainstalowany. Uruchom ponownie GUI, aby wtyczka pojawila sie w menu."
exit 0
""" % VERSION

POSTRM = """#!/bin/sh
# pliki usuwa opkg; sprzątamy tylko cache Pythona (bezpieczne także przy aktualizacji)
D=/usr/lib/enigma2/python/Plugins/Extensions/E2Aktualizator
rm -rf "$D/__pycache__"
rmdir "$D" 2>/dev/null
exit 0
"""


def _info(name, size=0, mode=0o644, kind=tarfile.REGTYPE):
	ti = tarfile.TarInfo(name)
	ti.size, ti.mode, ti.type, ti.mtime = size, mode, kind, MTIME
	ti.uid = ti.gid = 0
	ti.uname = ti.gname = "root"
	return ti


def tar_gz(entries):
	"""entries: lista (nazwa, bajty|None dla katalogu, tryb)."""
	raw = io.BytesIO()
	with tarfile.open(fileobj=raw, mode="w", format=tarfile.GNU_FORMAT) as tar:
		for name, data, mode in entries:
			if data is None:
				tar.addfile(_info(name, mode=mode, kind=tarfile.DIRTYPE))
			else:
				tar.addfile(_info(name, len(data), mode), io.BytesIO(data))
	out = io.BytesIO()
	with gzip.GzipFile(fileobj=out, mode="wb", mtime=MTIME) as gz:
		gz.write(raw.getvalue())
	return out.getvalue()


def data_entries():
	entries = [("./", None, 0o755)]
	for dirpath, dirnames, filenames in os.walk(SRC):
		dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
		rel = os.path.relpath(dirpath, SRC)
		if rel != ".":
			entries.append(("./" + rel + "/", None, 0o755))
		for fn in sorted(filenames):
			if fn.endswith((".pyc", ".pyo")):
				continue
			with open(os.path.join(dirpath, fn), "rb") as f:
				entries.append(("./" + os.path.normpath(os.path.join(rel, fn)), f.read(), 0o644))
	return entries


def ar(path, members):
	with open(path, "wb") as f:
		f.write(b"!<arch>\n")
		for name, data in members:
			f.write(("%-16s%-12d%-6d%-6d%-8s%-10d`\n" % (name, MTIME, 0, 0, "100644", len(data))).encode("ascii"))
			f.write(data)
			if len(data) % 2:
				f.write(b"\n")


def main():
	os.makedirs(OUT, exist_ok=True)
	control = tar_gz([
		("./", None, 0o755),
		("./control", CONTROL.encode(), 0o644),
		("./postinst", POSTINST.encode(), 0o755),
		("./postrm", POSTRM.encode(), 0o755),
	])
	name = "%s_%s_all.ipk" % (PKG, VERSION)
	path = os.path.join(OUT, name)
	ar(path, [("debian-binary", b"2.0\n"), ("control.tar.gz", control), ("data.tar.gz", tar_gz(data_entries()))])
	with open(os.path.join(OUT, "LATEST"), "w") as f:
		f.write(name + "\n")
	print(path)


if __name__ == "__main__":
	main()
