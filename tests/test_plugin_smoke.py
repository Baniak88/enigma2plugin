# -*- coding: utf-8 -*-
"""Test dymny interfejsu na atrapach modułów Enigma2 (bez dekodera)."""
import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PY = os.path.join(HERE, "..", "src", "usr", "lib", "enigma2", "python")


class _Val(object):
	def __init__(self, default=None, **kw):
		self.value = default

	def save(self):
		pass

	def cancel(self):
		pass


class _Sub(object):
	pass


class _Widget(object):
	def __init__(self, *a, **kw):
		self.text = a[0] if a else ""
		self.list = a[0] if a and isinstance(a[0], list) else []
		self.index = 0
		self.onSelectionChanged = []

	def setText(self, text):
		self.text = text

	def getCurrent(self):
		return self.list[self.index] if self.list else None

	def updateList(self, rows):
		self.list = rows

	def setValue(self, value):
		self.value = value

	def show(self):
		self.visible = True

	def hide(self):
		self.visible = False


class _Screen(object):
	def __init__(self, session, *a, **kw):
		self.session = session
		self.widgets = {}
		self.onLayoutFinish = []
		self.closed = None

	def __setitem__(self, key, value):
		self.widgets[key] = value

	def __getitem__(self, key):
		return self.widgets[key]

	def __contains__(self, key):
		return key in self.widgets

	def setTitle(self, title):
		self.title = title

	def close(self, *a):
		self.closed = a


class _MessageBox(object):
	TYPE_YESNO, TYPE_INFO, TYPE_ERROR = 0, 1, 3


def _install_stubs(width=1920):
	def mod(name, **attrs):
		m = types.ModuleType(name)
		m.__dict__.update(attrs)
		sys.modules[name] = m
		return m

	size = types.SimpleNamespace(width=lambda: width)
	mod("enigma", getDesktop=lambda i: types.SimpleNamespace(size=lambda: size),
		eDVBDB=types.SimpleNamespace(getInstance=lambda: types.SimpleNamespace(reloadServicelist=lambda: None, reloadBouquets=lambda: None)))
	mod("Components")
	mod("Components.ActionMap", ActionMap=lambda *a, **k: None)
	mod("Components.ConfigList", ConfigListScreen=type("ConfigListScreen", (), {"__init__": lambda self, lst, session=None: self.__setitem__("config", _Widget(lst))}))
	mod("Components.Label", Label=_Widget)
	mod("Components.ProgressBar", ProgressBar=_Widget)
	mod("Components.Sources")
	mod("Components.Sources.List", List=_Widget)
	config = _Sub()
	config.plugins = _Sub()
	config.skin = _Sub()
	config.skin.primary_skin = _Val("PLi-FullNightHD/skin.xml")
	mod("Components.config", config=config, configfile=_Val(), ConfigSubsection=_Sub, ConfigSelection=_Val,
		ConfigText=_Val, ConfigYesNo=_Val, getConfigListEntry=lambda *a: a)
	mod("Components.Renderer")
	mod("Components.Renderer.Picon", initPiconPaths=lambda: None, resetPiconPath=lambda: None)
	mod("Plugins")
	mod("Plugins.Plugin", PluginDescriptor=type("PluginDescriptor", (), {
		"WHERE_PLUGINMENU": 1, "WHERE_EXTENSIONSMENU": 2, "__init__": lambda self, **kw: self.__dict__.update(kw)}))
	mod("Plugins.Extensions")
	mod("Screens")
	for name in ("ChoiceBox", "Console", "Standby"):
		mod("Screens." + name, **{name: type(name, (), {}), "TryQuitMainloop": type("TryQuitMainloop", (), {})})
	mod("Screens.MessageBox", MessageBox=_MessageBox)
	mod("Screens.Screen", Screen=_Screen)
	mod("twisted")
	mod("twisted.internet", reactor=types.SimpleNamespace(callFromThread=lambda f, *a: f(*a)),
		threads=types.SimpleNamespace())
	sys.modules["Plugins.Extensions"].__path__ = [os.path.join(PY, "Plugins", "Extensions")]


class _Deferred(object):
	def __init__(self, func, args):
		self.func, self.args = func, args

	def addCallback(self, cb, *extra):
		self.cb, self.extra = cb, extra

	def addErrback(self, eb):
		try:
			result = self.func(*self.args)
		except Exception as err:
			return eb(types.SimpleNamespace(getErrorMessage=lambda: str(err)))
		self.cb(result, *self.extra)


class Session(object):
	def __init__(self, answers):
		self.answers = list(answers)
		self.opened = []

	def open(self, screen, *a, **kw):
		self.opened.append((getattr(screen, "__name__", screen), a, kw))

	def openWithCallback(self, cb, screen, *a, **kw):
		self.opened.append((getattr(screen, "__name__", screen), a, kw))
		name = getattr(screen, "__name__", "")
		if name == "_MessageBox":
			cb(self.answers.pop(0) if a and len(a) > 1 and a[1] == _MessageBox.TYPE_YESNO else True)
		elif name == "ChoiceBox":
			cb(kw["list"][1])
		else:
			cb()


class PluginSmoke(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		_install_stubs()
		sys.modules["twisted.internet"].threads.deferToThread = lambda f, *a: _Deferred(f, a)
		from Plugins.Extensions.E2Aktualizator import plugin, core
		cls.plugin, cls.core = plugin, core

	def test_descriptors(self):
		self.assertEqual(len(self.plugin.Plugins()), 2)

	def test_skins_match_screens(self):
		"""Każdy widget ze skórki istnieje w ekranie, mieści się na nim i ma poprawny szablon – w HD i Full HD."""
		import xml.etree.ElementTree as ET
		ui, p = self.plugin.ui, self.plugin
		screens = ((ui.main_skin, p.E2Aktualizator(Session([]))), (ui.settings_skin, p.E2AktSettings(Session([]))),
			(ui.sources_skin, p.E2AktSources(Session([]), {})), (ui.report_skin, p.E2AktReport(Session([]), "/brak")))
		for width in (1280, 1920):
			height = width * 9 // 16
			for skin, screen in screens:
				root = ET.fromstring(skin(width))
				used = set()
				for el in root:
					name = el.get("name") or el.get("source")
					if name and name not in ("Title", "global.CurrentTime"):
						self.assertIn(name, screen)
						used.add(name)
					x, y = map(int, el.get("position").split(","))
					w, h = map(int, el.get("size").split(","))
					self.assertTrue(w > 0 and h > 0 and x + w <= width and y + h <= height, (name, x, y, w, h))
					if el.get("render") == "Listbox":
						compile(el.find("convert").text, name, "eval")
				self.assertEqual(set(k for k in screen.widgets if k not in ("actions", "e2akt_actions")), used)

	def test_autocheck_fills_states(self):
		results = {"lista": {"installed": "dual 2026-10", "available": "dual 2026-11", "state": "update", "error": ""},
			"skorka": {"installed": "", "available": "", "state": "error", "error": "brak sieci"}}

		def check(*args):
			for key, res in results.items():
				args[-1](key, res)
			return results
		original, self.core.check_sources = self.core.check_sources, check
		try:
			screen = self.plugin.E2Aktualizator(Session([]))
			screen.layoutReady()
			rows = dict((r[0], r) for r in screen["menu"].list)
			self.assertEqual(rows["lista"][3:], ("", "Nowa wersja", ""))
			self.assertEqual(rows["skorka"][3:], ("", "", "Błąd źródła"))
			self.assertEqual(rows["ustawienia"][3:], ("", "", ""))
			self.assertEqual(screen["status"].text, "Dostępne aktualizacje: 1 • źródła z błędem: 1")
			screen.markInstalled("lista", "dual 2026-11")
			self.assertEqual(screen.sources["lista"]["state"], "ok")
			# wynik po zamknięciu ekranu (Enigma2 czyści wtedy __dict__) jest pomijany
			screen.__dict__.clear()
			screen._showSource("lista", results["lista"])
			screen._checkDone(results)
		finally:
			self.core.check_sources = original

	def test_sources_screen_starts_update(self):
		sources = dict((key, {"installed": "1", "available": "2", "state": "update", "error": ""}) for key, _, _ in self.core.SOURCES)
		screen = self.plugin.E2AktSources(Session([]), sources)
		screen.layoutReady()
		screen["list"].index = 2
		screen.choose()
		self.assertEqual(screen.closed, ("skorka",))

	def test_live_names_skip_custom_and_unknown(self):
		core, original = self.core, self.core.bouquet_channels
		core.bouquet_channels = lambda: dict((k, {"names": [], "custom": c, "ref": "1:0:1:%s:1:1:1:0:0:0:" % k}) for k, c in (("A", False), ("B", True), ("C", False)))
		names = {"A": "FilmMania", "B": "X", "C": "<n/a>"}
		enigma = sys.modules["enigma"]
		enigma.eServiceReference = lambda s: s
		info = types.SimpleNamespace(getName=lambda ref: names[ref.split(":")[3]])
		enigma.eServiceCenter = types.SimpleNamespace(getInstance=lambda: types.SimpleNamespace(info=lambda ref: info))
		try:
			self.assertEqual(self.plugin.live_names(), {"A": "FilmMania"})
		finally:
			core.bouquet_channels = original

	def test_progress_bar_follows_percent(self):
		screen = self.plugin.E2Aktualizator(Session([]))
		screen.progress("Pobieranie pikon SRP: 42% z 27 MB")
		self.assertEqual((screen["progress"].value, screen["progress"].visible), (42, True))
		screen.setStatus("Gotowe")
		self.assertFalse(screen["progress"].visible)

	def test_all_steps(self):
		core = self.core
		core.fetch_channel_lists = lambda: [{"name": "hb", "label": "HB", "stamp": "2026-11", "url": "u"},
			{"name": "dual", "label": "Dual", "stamp": "2026-11", "url": "u"}]
		core.update_channel_list = lambda item, progress: {"name": item["name"], "stamp": item["stamp"], "bouquets": 3,
			"channels": 10, "missing": [], "satellites": True, "backup": "/b.tar.gz"}
		core.find_picon_release = lambda s, st: {"tag": "2026-11-21--01", "size": 1, "url": "u"}
		core.wanted_picons = lambda e2dir=None: {"1_0_1_1_1_1_1_0_0_0"}
		core.update_picons = lambda *a: {"tag": "2026-11-21", "dest": "/p", "matched": 9, "channels": 10, "files": 9, "removed": 0,
			"srp": 8, "snp": 1, "fixed": 0, "missing": 1, "missing_names": ["Kanał X"], "report": "/r.txt"}
		core.latest_skin = lambda: {"version": "0.6.8", "url": "u", "installed": None}
		core.opkg_installed_version = lambda pkg: "1.3.0"
		core.oscam_status = lambda: {"arch": "armv7l", "installed": None, "plan": {"version": "1.3.0"}, "error": None}
		core.oscam_health = lambda: {"config": "/etc/tuxbox/config", "port": 83, "problems": []}

		# „Wszystko”: tak, aktywuj skórkę – tak, OSCam – tak, restart – tak
		session = Session([True, True, True, True])
		screen = self.plugin.E2Aktualizator(session)
		screen.runAll()
		names = [o[0] for o in session.opened]
		self.assertEqual(names.count("Console"), 2, names)
		self.assertEqual(names[-1], "TryQuitMainloop")
		self.assertEqual(self.plugin.config.skin.primary_skin.value, "TvSat/skin.xml")
		self.assertEqual(self.plugin.cfg.zainstalowana.value, "dual 2026-11")
		self.assertIsNone(screen.queue)
		self.assertFalse(screen.busy)

	def test_oscam_repair_offered(self):
		core = self.core
		core.oscam_status = lambda: {"arch": "armv7l", "installed": "1.3.0", "plan": {"version": "1.3.0"}, "error": None}
		core.opkg_installed_version = lambda pkg: "1.3.0"
		states = [{"config": None, "port": None, "problems": ["Brakuje oscam.conf", "Port 83 jest zamknięty"]},
			{"config": "/etc/tuxbox/config", "port": 83, "problems": []}]
		core.oscam_health = lambda: states.pop(0)
		session = Session([True])
		self.plugin.E2Aktualizator(session).do_oscam()
		console = [o for o in session.opened if o[0] == "Console"]
		self.assertEqual(console[0][2]["cmdlist"], [core.oscam_fix_cmd(83)])
		self.assertIn("działa", session.opened[-1][1][0])

	def test_error_is_reported(self):
		def boom():
			raise self.core.UpdaterError("brak sieci")
		self.core.fetch_channel_lists = boom
		session = Session([])
		screen = self.plugin.E2Aktualizator(session)
		screen.do_lista()
		self.assertIn("brak sieci", session.opened[-1][1][0])
		self.assertFalse(screen.busy)

	def test_settings_screen(self):
		screen = self.plugin.E2AktSettings(Session([]))
		screen.save()
		self.assertEqual(screen.closed, (True,))


if __name__ == "__main__":
	unittest.main()
