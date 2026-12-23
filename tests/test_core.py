# -*- coding: utf-8 -*-
"""Testy logiki wtyczki bez dekodera: python3 -m unittest discover -s tests"""
import io
import os
import shutil
import sys
import tarfile
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src", "usr", "lib", "enigma2", "python", "Plugins", "Extensions", "E2Aktualizator"))
import core  # noqa: E402

OSCAM_INSTALL_SH = os.path.join(HERE, "data", "oscam-install.sh")
REAL_PICON_IPK = os.environ.get("E2AKT_REAL_PICON_IPK")  # opcjonalny test na prawdziwym pakiecie picons/picons


def make_ar(path, members):
	with open(path, "wb") as f:
		f.write(b"!<arch>\n")
		for name, data in members:
			header = "%-16s%-12s%-6s%-6s%-8s%-10s`\n" % (name + "/", 0, 0, 0, "100644", len(data))
			f.write(header.encode("ascii"))
			f.write(data)
			if len(data) % 2:
				f.write(b"\n")


def make_snp_ipk(path):
	buf = io.BytesIO()
	with tarfile.open(fileobj=buf, mode="w:gz") as tar:
		for name, target in (("./picon/polsatnews.png", "logos/polsatnews.png"), ("./picon/tvn 7.png", "logos/tvn7.png")):
			ti = tarfile.TarInfo(name)
			ti.type, ti.linkname = tarfile.SYMTYPE, target
			tar.addfile(ti)
		for name, data in (("./picon/logos/polsatnews.png", b"PNG-PNEWS"), ("./picon/logos/tvn7.png", b"PNG-TVN7")):
			ti = tarfile.TarInfo(name)
			ti.size = len(data)
			tar.addfile(ti, io.BytesIO(data))
	make_ar(path, [("debian-binary", b"2.0\n"), ("control.tar.gz", b"x"), ("data.tar.gz", buf.getvalue())])


LAMEDB = """eDVB services /4/
transponders
end
services
00007777:00c00000:0001:0001:1:0
Polsat News HD
p:Polsat
00000005:00c00000:0003:0004:22:0
TVN 7
p:TVN
end
"""


def make_picon_ipk(path, mode="gz"):
	buf = io.BytesIO()
	with tarfile.open(fileobj=buf, mode="w:" + mode) as tar:
		def add_dir(name):
			ti = tarfile.TarInfo(name)
			ti.type = tarfile.DIRTYPE
			tar.addfile(ti)

		def add_file(name, data):
			ti = tarfile.TarInfo(name)
			ti.size = len(data)
			tar.addfile(ti, io.BytesIO(data))

		def add_link(name, target, hard=False):
			ti = tarfile.TarInfo(name)
			ti.type = tarfile.LNKTYPE if hard else tarfile.SYMTYPE
			ti.linkname = target
			tar.addfile(ti)

		add_dir("./picon/")
		# symlinki przed plikami docelowymi – jak w picons/picons
		add_link("./picon/1_0_1_1B1D_C88_13E_820000_0_0_0.png", "logos/tvp1.png")
		add_link("./picon/1_0_1_3DD3_640_13E_820000_0_0_0.png", "logos/alias.png")  # łańcuch dowiązań
		add_link("./picon/1_0_1_9999_1_1_C00000_0_0_0.png", "logos/obcy.png")      # spoza listy
		add_dir("./picon/logos/")
		add_link("./picon/logos/alias.png", "polsat.png")
		add_file("./picon/logos/tvp1.png", b"PNG-TVP1")
		add_file("./picon/logos/polsat.png", b"PNG-POLSAT")
		add_file("./picon/logos/obcy.png", b"PNG-OBCY")
		add_file("./picon/1_0_1_2_3_4_C00000_0_0_0.png", b"PNG-REGULAR")
		add_link("./picon/1_0_1_5_3_4_C00000_0_0_0.png", "./picon/1_0_1_2_3_4_C00000_0_0_0.png", hard=True)
	make_ar(path, [("debian-binary", b"2.0\n"), ("control.tar.gz", b"x"), ("data.tar." + mode, buf.getvalue())])


BOUQUET = """#NAME Polskie
#SERVICE 1:64:1:0:0:0:0:0:0:0::--- znacznik ---
#DESCRIPTION --- znacznik ---
#SERVICE 1:0:19:1B1D:C88:13E:820000:0:0:0:
#SERVICE 1:0:19:3dd3:640:13e:820000:0:0:0:
#SERVICE 1:0:1:2:3:4:C00000:0:0:0:
#SERVICE 1:0:16:5:3:4:C00000:0:0:0:
#SERVICE 1:0:1:7777:1:1:C00000:0:0:0:
#SERVICE 1:134:1:0:0:0:0:0:0:0:FROM BOUQUET "alternatives.x.tv" ORDER BY bouquet
#SERVICE 4097:0:1:0:0:0:0:0:0:0:http%3a//example/stream:IPTV
"""


class ChannelListPage(unittest.TestCase):
	HTML = """
	<a href="https://enigma2.hswg.pl/wp-content/uploads/2026/10/hb.zip">HB</a>
	<a href="https://enigma2.hswg.pl/wp-content/uploads/2026/11/hb.zip">HB</a>
	<a href="https://enigma2.hswg.pl/wp-content/uploads/2026/11/dual.zip">Dual</a>
	<a href="https://enigma2.hswg.pl/wp-content/uploads/2026/11/dual-1.zip">Dual poprawiona</a>
	<a href="/wp-content/uploads/2026/10/8x1.zip">8x1</a>
	<a href="https://enigma2.hswg.pl/wp-content/uploads/2026/10/Bzyk83Downloader.zip">plugin</a>
	<a href="https://enigma2.hswg.pl/wp-content/uploads/2025/12/novalista.zip">nowa</a>
	<a href="https://enigma2.hswg.pl/wp-content/uploads/2026/07/userbouquet.skyde_icam.zip">bukiet</a>
	"""

	def test_newest_per_list(self):
		lists = core.parse_channel_lists(self.HTML)
		by = {x["name"]: x for x in lists}
		self.assertEqual([x["name"] for x in lists], ["hb", "dual", "8x1", "novalista"])
		self.assertEqual(by["hb"]["url"], "https://enigma2.hswg.pl/wp-content/uploads/2026/11/hb.zip")
		self.assertEqual(by["dual"]["url"], "https://enigma2.hswg.pl/wp-content/uploads/2026/11/dual-1.zip")
		self.assertEqual(by["8x1"]["url"], "https://enigma2.hswg.pl/wp-content/uploads/2026/10/8x1.zip")
		self.assertEqual(by["hb"]["stamp"], "2026-11")
		self.assertEqual(by["dual"]["stamp"], "2026-11 (popr. 1)")
		self.assertEqual(by["novalista"]["label"], "novalista")
		self.assertNotIn("bzyk83downloader", by)


class ChannelListInstall(unittest.TestCase):
	def setUp(self):
		self.tmp = tempfile.mkdtemp()
		self.e2 = os.path.join(self.tmp, "enigma2")
		self.tux = os.path.join(self.tmp, "tuxbox")
		self.bak = os.path.join(self.tmp, "backup")
		os.makedirs(self.e2)
		for name in ("lamedb", "lamedb5", "bouquets.tv", "userbouquet.stary.tv", "settings"):
			with open(os.path.join(self.e2, name), "w") as f:
				f.write("stare")

	def tearDown(self):
		shutil.rmtree(self.tmp)

	def make_zip(self):
		path = os.path.join(self.tmp, "dual.zip")
		with zipfile.ZipFile(path, "w") as z:
			root = "Bzyk83 Dual 26.11.2026/"
			z.writestr(root + "lamedb", "eDVB services /4/\n")
			z.writestr(root + "bouquets.tv", '#NAME User - bouquets (TV)\n#SERVICE 1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "userbouquet.pl.tv" ORDER BY bouquet\n#SERVICE 1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "userbouquet.brak.tv" ORDER BY bouquet\n')
			z.writestr(root + "bouquets.radio", "#NAME Radio\n")
			z.writestr(root + "userbouquet.pl.tv", BOUQUET)
			z.writestr(root + "satellites.xml", "<satellites/>")
			z.writestr(root + "README.txt", "opis")
			z.writestr("__MACOSX/" + root + "._lamedb", "smieci")
		return path

	def test_install_replaces_old_list(self):
		res = core.install_channel_list(self.make_zip(), self.e2, self.tux, self.bak)
		files = sorted(os.listdir(self.e2))
		self.assertEqual(files, ["bouquets.radio", "bouquets.tv", "lamedb", "settings", "userbouquet.pl.tv"])
		self.assertEqual(res["bouquets"], 2)
		self.assertEqual(res["missing"], ["userbouquet.brak.tv"])
		self.assertEqual(res["channels"], 6)
		self.assertTrue(res["satellites"])
		self.assertTrue(os.path.isfile(os.path.join(self.tux, "satellites.xml")))
		with tarfile.open(res["backup"]) as t:
			names = sorted(t.getnames())
		self.assertIn("enigma2/lamedb5", names)
		self.assertIn("enigma2/userbouquet.stary.tv", names)
		self.assertNotIn("enigma2/settings", names)
		# ponowna instalacja tego samego satellites.xml nie wymaga restartu
		self.assertFalse(core.install_channel_list(self.make_zip(), self.e2, self.tux, self.bak)["satellites"])

	def test_rejects_zip_without_list(self):
		path = os.path.join(self.tmp, "zly.zip")
		with zipfile.ZipFile(path, "w") as z:
			z.writestr("plugin/plugin.py", "x")
		with self.assertRaises(core.UpdaterError):
			core.install_channel_list(path, self.e2, self.tux, self.bak)
		self.assertTrue(os.path.isfile(os.path.join(self.e2, "lamedb5")))


class Picons(unittest.TestCase):
	def setUp(self):
		self.tmp = tempfile.mkdtemp()
		self.e2 = os.path.join(self.tmp, "enigma2")
		os.makedirs(self.e2)
		with open(os.path.join(self.e2, "userbouquet.pl.tv"), "w") as f:
			f.write(BOUQUET)

	def tearDown(self):
		shutil.rmtree(self.tmp)

	def test_names_and_variants(self):
		self.assertEqual(core.picon_name("1:0:19:1b1d:C88:13E:820000:0:0:0:"), "1_0_19_1B1D_C88_13E_820000_0_0_0")
		self.assertIsNone(core.picon_name("1:64:1:0:0:0:0:0:0:0:"))
		self.assertIsNone(core.picon_name("1:134:1:0:0:0:0:0:0:0:FROM BOUQUET"))
		self.assertIsNone(core.picon_name("4097:0:1:0:0:0:0:0:0:0:http"))
		self.assertEqual(core.picon_variants("1_0_19_1B1D_C88_13E_820001_0_0_0"), [
			"1_0_19_1B1D_C88_13E_820001_0_0_0",
			"1_0_19_1B1D_C88_13E_820000_0_0_0",
			"1_0_1_1B1D_C88_13E_820000_0_0_0",
		])
		self.assertEqual(core.picon_variants("4097_0_19_1_2_3_C00000_0_0_0")[-1], "1_0_1_1_2_3_C00000_0_0_0")
		self.assertEqual(len(core.wanted_picons(self.e2)), 6)

	def _run(self, mode):
		ipk = os.path.join(self.tmp, "p.ipk")
		make_picon_ipk(ipk, mode)
		work = os.path.join(self.tmp, "work")
		os.makedirs(work)
		data = core.extract_ipk_data(ipk, work)
		wanted = set()
		for n in core.wanted_picons(self.e2):
			if core.SRP_NAME_RE.match(n):
				wanted.update(core.picon_variants(n))
		dest = os.path.join(self.tmp, "picon-" + mode)
		got = core.extract_matching_picons(data, wanted, dest)
		self.assertEqual(sorted(got), [
			"1_0_1_1B1D_C88_13E_820000_0_0_0",
			"1_0_1_2_3_4_C00000_0_0_0",
			"1_0_1_3DD3_640_13E_820000_0_0_0",
			"1_0_1_5_3_4_C00000_0_0_0",
		])
		def read(name):
			with open(os.path.join(dest, name + ".png"), "rb") as f:
				return f.read()
		self.assertEqual(read("1_0_1_1B1D_C88_13E_820000_0_0_0"), b"PNG-TVP1")
		self.assertEqual(read("1_0_1_3DD3_640_13E_820000_0_0_0"), b"PNG-POLSAT")
		self.assertEqual(read("1_0_1_5_3_4_C00000_0_0_0"), b"PNG-REGULAR")
		self.assertFalse(any(os.path.islink(os.path.join(dest, f)) for f in os.listdir(dest)))

	def test_extract_gz(self):
		self._run("gz")

	def test_extract_xz(self):
		self._run("xz")

	def test_extract_xz_without_python_lzma(self):
		orig = core.tarfile.open

		def fake_open(*args, **kwargs):
			if kwargs.get("mode") == "r|*":
				raise tarfile.CompressionError("brak lzma")
			return orig(*args, **kwargs)
		core.tarfile.open = fake_open
		try:
			self._run("xz")
		finally:
			core.tarfile.open = orig

	def _update(self, by_name, srp_only_bouquet=False):
		ipk = os.path.join(self.tmp, "remote.ipk")
		make_picon_ipk(ipk, "gz")
		snp = os.path.join(self.tmp, "remote-snp.ipk")
		make_snp_ipk(snp)
		dest = os.path.join(self.tmp, "picon")
		os.makedirs(dest, exist_ok=True)
		open(os.path.join(dest, "1_0_1_DEAD_1_1_C00000_0_0_0.png"), "w").close()
		open(os.path.join(dest, "moja_nazwa.png"), "w").close()
		calls = []

		def release(size, style, kind="srp"):
			calls.append(kind)
			path = ipk if kind == "srp" else snp
			return {"tag": "2026-11-21--01-40-43", "url": "file://" + path, "size": os.path.getsize(path)}
		orig = core.find_picon_release
		core.find_picon_release = release
		try:
			res = core.update_picons(dest, "220x132-190x102", "light.on.transparent", clean=True, e2dir=self.e2,
				by_name=by_name, report_path=os.path.join(self.tmp, "raport.txt"))
		finally:
			core.find_picon_release = orig
		self.assertTrue(os.path.exists(os.path.join(dest, "moja_nazwa.png")))
		return res, calls, dest

	def test_update_picons_srp_only(self):
		res, calls, _ = self._update(by_name=False)
		self.assertEqual(calls, ["srp"])
		self.assertEqual((res["channels"], res["matched"], res["srp"], res["snp"], res["files"], res["removed"], res["missing"]), (6, 4, 4, 0, 4, 1, 2))
		with open(res["report"], encoding="utf-8") as f:
			report = f.read()
		self.assertIn("1_0_1_7777_1_1_C00000_0_0_0.png | userbouquet.pl.tv", report)

	def test_update_picons_fills_missing_by_name(self):
		with open(os.path.join(self.e2, "lamedb"), "w") as f:
			f.write(LAMEDB)
		res, calls, dest = self._update(by_name=True)
		self.assertEqual(calls, ["srp", "utf8snp"])
		self.assertEqual((res["matched"], res["srp"], res["snp"], res["missing"]), (5, 4, 1, 1))
		with open(os.path.join(dest, "1_0_1_7777_1_1_C00000_0_0_0.png"), "rb") as f:
			self.assertEqual(f.read(), b"PNG-PNEWS")
		self.assertTrue(os.path.exists(os.path.join(self.tmp, "raport.txt")))

	def test_iptv_repairs_existing_and_shared_zero(self):
		with open(os.path.join(self.e2, "userbouquet.pl.tv"), "w", encoding="utf-8") as f:
			f.write("#NAME PL\n"
				"#SERVICE 4097:0:1:107D:1:CE2:0:0:0:0:http%3a//example/a:PL| CANAL+ FILM FHD\n"
				"#SERVICE 4097:0:1:0:0:0:0:0:0:0:http%3a//example/b:PL| Kanał Zero HD\n"
				"#SERVICE 4097:0:1:0:0:0:0:0:0:0:http%3a//example/c:PL| Eleven Sports 1 HD\n")
		dest = os.path.join(self.tmp, "picon")
		os.makedirs(dest)
		wrong = "4097_0_1_107D_1_CE2_0_0_0_0"
		shared = "4097_0_1_0_0_0_0_0_0_0"
		for name in (wrong, shared):
			with open(os.path.join(dest, name + ".png"), "wb") as f:
				f.write(b"wrong")
		logos = {"canal+ film hd": b"FILM", "kanal zero tv": b"ZERO", "eleven sports 1": b"ELEVEN"}
		def extract(kind, size, style, wanted, out, progress, label):
			got = set(wanted) & set(logos) if kind == "utf8snp" else set()
			for name in got:
				with open(os.path.join(out, name + ".png"), "wb") as f:
					f.write(logos[name])
			return {"tag": "test"}, got
		from unittest.mock import patch
		with patch.object(core, "_download_and_extract", extract):
			result = core.update_picons(dest, "220x132-190x102", "light.on.transparent", e2dir=self.e2,
				report_path=os.path.join(self.tmp, "report.txt"))
		self.assertEqual(result["matched"], 3)
		self.assertFalse(os.path.exists(os.path.join(dest, shared + ".png")))
		with open(os.path.join(dest, wrong + ".png"), "rb") as f:
			self.assertEqual(f.read(), b"FILM")
		with open(os.path.join(result["backup"], wrong + ".png"), "rb") as f:
			self.assertEqual(f.read(), b"wrong")
		for label, logo in (("PL| Kanał Zero HD", b"ZERO"), ("PL| Eleven Sports 1 HD", b"ELEVEN")):
			with open(os.path.join(dest, core.snp_candidates(label)[0] + ".png"), "rb") as f:
				self.assertEqual(f.read(), logo)


	def test_snp_names(self):
		self.assertEqual(core.snp_candidates("Polsat News HD"), ["polsat news hd", "polsatnewshd", "polsat news", "polsatnews"])
		self.assertEqual(core.snp_candidates("TVP3 Poznań")[:2], ["tvp3 poznan\u0301", "tvp3poznan"])
		self.assertEqual(core.snp_candidates("Canal+ Sport 2"), ["canal+ sport 2", "canalplussport2"])
		self.assertEqual(core.snp_candidates("SID 0x1234"), [])

	def test_channel_names_from_lamedb_and_description(self):
		with open(os.path.join(self.e2, "lamedb"), "w") as f:
			f.write(LAMEDB)
		with open(os.path.join(self.e2, "userbouquet.opis.tv"), "w") as f:
			f.write("#NAME x\n#SERVICE 1:0:16:5:3:4:C00000:0:0:0:\n#DESCRIPTION TVN Siedem\n")
		ch = core.bouquet_channels(self.e2)
		self.assertEqual(ch["1_0_16_5_3_4_C00000_0_0_0"]["names"], ["TVN Siedem", "TVN 7"])
		self.assertEqual(ch["1_0_1_7777_1_1_C00000_0_0_0"]["names"], ["Polsat News HD"])

	@unittest.skipUnless(REAL_PICON_IPK, "ustaw E2AKT_REAL_PICON_IPK=ścieżka do pakietu picons/picons")
	def test_real_package(self):
		work = os.path.join(self.tmp, "work")
		os.makedirs(work)
		data = core.extract_ipk_data(REAL_PICON_IPK, work)
		refs = ["1:0:19:1B1D:C88:13E:820000:0:0:0:", "1:0:1:141A:5DC:13E:820000:0:0:0:"]
		wanted = set()
		for r in refs:
			wanted.update(core.picon_variants(core.picon_name(r)))
		got = core.extract_matching_picons(data, wanted, os.path.join(self.tmp, "real"))
		self.assertIn("1_0_1_141A_5DC_13E_820000_0_0_0", got)
		for name in got:
			with open(os.path.join(self.tmp, "real", name + ".png"), "rb") as f:
				self.assertEqual(f.read(8), b"\x89PNG\r\n\x1a\n")


class Oscam(unittest.TestCase):
	def setUp(self):
		with open(OSCAM_INSTALL_SH) as f:
			self.script = f.read()

	def test_armv7(self):
		plan = core.parse_oscam_installer(self.script, "armv7l")
		self.assertEqual(plan["tag"], "h11s-armv7-preview-1")
		self.assertEqual(plan["version"], "1.3.0")
		self.assertTrue(plan["url"].endswith("/releases/download/h11s-armv7-preview-1/oscam-stability_1.3.0_armv7-static-preview.ipk"))

	def test_arm64_and_other(self):
		with self.assertRaisesRegex(core.UpdaterError, "ARM64"):
			core.parse_oscam_installer(self.script, "aarch64")
		with self.assertRaisesRegex(core.UpdaterError, "mips"):
			core.parse_oscam_installer(self.script, "mips")

	def test_update_script_is_valid_shell(self):
		plan = core.parse_oscam_installer(self.script, "armv7l")
		self.assertIn(core.oscam_fix_cmd(83), core.oscam_install_cmd(83))
		self.assertTrue(core.oscam_update_cmd(plan, 8888).endswith(core.oscam_fix_cmd(8888)))
		self.assertTrue(os.path.isfile(core.OSCAM_FIX_SCRIPT))
		self.assertEqual(os.system("sh -n '%s'" % core.OSCAM_FIX_SCRIPT), 0)
		for cmd in (core.oscam_update_cmd(plan), core.oscam_install_cmd(), core.opkg_install_cmd("https://x/y.ipk", "y.ipk", True)):
			path = os.path.join(tempfile.gettempdir(), "e2akt-sh-test.sh")
			with open(path, "w") as f:
				f.write(cmd)
			self.assertEqual(os.system("sh -n " + path), 0, cmd)


class OscamHealth(unittest.TestCase):
	def setUp(self):
		self.root = tempfile.mkdtemp()

	def tearDown(self):
		shutil.rmtree(self.root)

	def put(self, path, text):
		full = os.path.join(self.root, path.lstrip("/"))
		os.makedirs(os.path.dirname(full), exist_ok=True)
		with open(full, "w") as f:
			f.write(text)

	def test_fresh_install_without_config(self):
		h = core.oscam_health(self.root)
		self.assertEqual(h["problems"], ["Brakuje katalogu /etc/tuxbox/config/", "Brakuje oscam.conf",
			"OSCam Stability nie jest wybrany jako softcam", "OSCam nie pracuje"])

	def test_configured_and_listening(self):
		self.put("/etc/tuxbox/config/oscam.conf", "[webif]\nhttpport = 83\n")
		self.put("/proc/net/tcp", "  sl  local_address rem_address   st\n   0: 00000000:0053 00000000:0000 0A 0\n")
		self.put("/var/run/oscam-stability/oscam.pid", "1234\n")
		os.makedirs(os.path.join(self.root, "proc/1234"))
		os.symlink("/usr/lib/oscam-stability/oscam-arm", os.path.join(self.root, "proc/1234/exe"))
		os.makedirs(os.path.join(self.root, "etc/init.d"))
		os.symlink("softcam.oscam-stability", os.path.join(self.root, "etc/init.d/softcam"))
		h = core.oscam_health(self.root)
		self.assertEqual(h["problems"], [])
		self.assertEqual((h["config"], h["port"]), ("/etc/tuxbox/config", 83))
		self.put("/proc/net/tcp", "header\n")
		self.assertEqual(core.oscam_health(self.root)["problems"], ["Port 83 jest zamknięty"])


class Opkg(unittest.TestCase):
	def test_status(self):
		with tempfile.NamedTemporaryFile("w", delete=False) as f:
			f.write("Package: inny\nVersion: 1\nStatus: install ok installed\n\n"
				"Package: enigma2-plugin-skins-tvsat\nVersion: 0.6.7\nStatus: install ok installed\n\n")
		try:
			self.assertEqual(core.opkg_installed_version("enigma2-plugin-skins-tvsat", (f.name,)), "0.6.7")
			self.assertIsNone(core.opkg_installed_version("brak", (f.name,)))
		finally:
			os.remove(f.name)

	def test_latest_skin_from_api(self):
		orig = core.http_get
		core.http_get = lambda url, timeout=60: (b'[{"name":"enigma2-plugin-skins-tvsat_0.6.9_all.ipk"},'
			b'{"name":"enigma2-plugin-skins-tvsat_0.6.10_all.ipk"},{"name":"TvSat-0.6.10.tar.gz"}]')
		try:
			info = core.latest_skin()
		finally:
			core.http_get = orig
		self.assertEqual(info["version"], "0.6.10")
		self.assertTrue(info["url"].endswith("/packages/enigma2-plugin-skins-tvsat_0.6.10_all.ipk"))


class SourcesTest(unittest.TestCase):
	def test_state(self):
		self.assertEqual(core.source_state("", "1.0"), "new")
		self.assertEqual(core.source_state("0.6.9", "0.6.10", True), "update")
		self.assertEqual(core.source_state("0.7.0", "0.6.10", True), "ok")
		self.assertEqual(core.source_state("dual 2026-10", "dual 2026-11"), "update")

	def test_one_failing_source_does_not_stop_others(self):
		def boom():
			raise core.UpdaterError("brak sieci")
		stubs = {
			"fetch_channel_lists": boom,
			"find_picon_release": lambda size, style: {"tag": "2026-12-20--02-53-46"},
			"latest_skin": lambda: {"installed": "0.6.7", "version": "0.6.8"},
			"oscam_status": lambda: {"arch": "aarch64", "installed": None, "plan": None, "error": "ARM64"},
			"latest_plugin": lambda: {"version": core.VERSION, "newer": False},
		}
		saved = dict((k, getattr(core, k)) for k in stubs)
		order = []
		try:
			for k, v in stubs.items():
				setattr(core, k, v)
			res = core.check_sources("dual", "dual 2026-11", "s", "t", "2026-12-20", lambda k, r: order.append(k))
		finally:
			for k, v in saved.items():
				setattr(core, k, v)
		self.assertEqual(order, [s[0] for s in core.SOURCES])
		self.assertEqual([res[k]["state"] for k in order], ["error", "ok", "update", "na", "ok"])
		self.assertEqual((res["lista"]["installed"], res["lista"]["error"]), ("dual 2026-11", "brak sieci"))

	def test_report_roundtrip(self):
		with tempfile.TemporaryDirectory() as tmp:
			path = os.path.join(tmp, "r.txt")
			core.write_missing_report(path, ["1_0_1"], {"1_0_1": {"names": ["A | B"], "bouquet": "userbouquet.x.tv"}})
			self.assertEqual(core.read_missing_report(path), [("A | B", "1_0_1.png", "userbouquet.x.tv")])


if __name__ == "__main__":
	unittest.main()
