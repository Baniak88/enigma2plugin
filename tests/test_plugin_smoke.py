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


def _install_stubs():
	def mod(name, **attrs):
		m = types.ModuleType(name)
		m.__dict__.update(attrs)
		sys.modules[name] = m
		return m

	size = types.SimpleNamespace(width=lambda: 1920)
	mod("enigma", getDesktop=lambda i: types.SimpleNamespace(size=lambda: size),
		eDVBDB=types.SimpleNamespace(getInstance=lambda: types.SimpleNamespace(reloadServicelist=lambda: None, reloadBouquets=lambda: None)))
	mod("Components")
	mod("Components.ActionMap", ActionMap=lambda *a, **k: None)
	mod("Components.ConfigList", ConfigListScreen=type("ConfigListScreen", (), {"__init__": lambda self, lst, session=None: self.__setitem__("config", _Widget(lst))}))
	mod("Components.Label", Label=_Widget)
	mod("Components.MenuList", MenuList=_Widget)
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

	def test_skins_are_valid_xml(self):
		import xml.etree.ElementTree as ET
		for cls in (self.plugin.E2Aktualizator, self.plugin.E2AktSettings):
			root = ET.fromstring(cls.skin)
			self.assertEqual(root.tag, "screen")
		self.assertEqual(self.plugin._skin(900, 600, 38, 23, 19, 304).count("<widget"), 7)

	def test_all_steps(self):
		core = self.core
		core.fetch_channel_lists = lambda: [{"name": "hb", "label": "HB", "stamp": "2026-11", "url": "u"},
			{"name": "dual", "label": "Dual", "stamp": "2026-11", "url": "u"}]
		core.update_channel_list = lambda item, progress: {"name": item["name"], "stamp": item["stamp"], "bouquets": 3,
			"channels": 10, "missing": [], "satellites": True, "backup": "/b.tar.gz"}
		core.find_picon_release = lambda s, st: {"tag": "2026-11-21--01", "size": 1, "url": "u"}
		core.wanted_picons = lambda e2dir=None: {"1_0_1_1_1_1_1_0_0_0"}
		core.update_picons = lambda *a: {"tag": "2026-11-21", "dest": "/p", "matched": 9, "channels": 10, "files": 9, "removed": 0,
			"srp": 8, "snp": 1, "missing": 1, "missing_names": ["Kanał X"], "report": "/r.txt"}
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
