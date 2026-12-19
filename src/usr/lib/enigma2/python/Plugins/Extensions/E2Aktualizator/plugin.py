# -*- coding: utf-8 -*-
# Aktualizator E2 dla OpenATV (Python 3)
# Lista kanałów Bzyk83 • pikony do listy • skórka TvSat • OSCam Stability
from enigma import getDesktop

from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.Label import Label
from Components.MenuList import MenuList
from Components.config import config, configfile, ConfigSubsection, ConfigSelection, ConfigText, ConfigYesNo, getConfigListEntry
from Plugins.Plugin import PluginDescriptor
from Screens.ChoiceBox import ChoiceBox
from Screens.Console import Console
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Screens.Standby import TryQuitMainloop
from twisted.internet import reactor, threads

from . import core

PICON_DIRS = [
	("/usr/share/enigma2/picon", "pamięć dekodera (/usr/share/enigma2/picon)"),
	("/media/hdd/picon", "dysk HDD (/media/hdd/picon)"),
	("/media/usb/picon", "pendrive USB (/media/usb/picon)"),
	("/media/mmc/picon", "karta / eMMC (/media/mmc/picon)"),
]

config.plugins.e2aktualizator = ConfigSubsection()
cfg = config.plugins.e2aktualizator
cfg.lista = ConfigText(default="dual", fixed_size=False)
cfg.zainstalowana = ConfigText(default="", fixed_size=False)
cfg.picon_dir = ConfigSelection(default="/usr/share/enigma2/picon", choices=PICON_DIRS)
cfg.picon_size = ConfigSelection(default="220x132-190x102", choices=list(core.PICON_SIZES))
cfg.picon_style = ConfigSelection(default="light.on.transparent", choices=list(core.PICON_STYLES))
cfg.picon_clean = ConfigYesNo(default=False)
cfg.picon_snp = ConfigYesNo(default=True)
cfg.picony_po_liscie = ConfigYesNo(default=True)
cfg.oscam_port = ConfigSelection(default="83", choices=[("83", "83"), ("8888", "8888"), ("8080", "8080"), ("16002", "16002")])
cfg.extmenu = ConfigYesNo(default=True)

FHD = getDesktop(0).size().width() >= 1920

MENU = [
	("lista", "Lista kanałów Bzyk83 – aktualizuj"),
	("picony", "Pikony do listy kanałów – pobierz / aktualizuj"),
	("raport", "Kanały bez pikon – raport"),
	("skorka", "Skórka TvSat – instaluj / aktualizuj"),
	("oscam", "OSCam Stability – instaluj / aktualizuj"),
	("wszystko", "Wszystko po kolei"),
	("ustawienia", "Ustawienia"),
	("wtyczka", "Sprawdź aktualizację tej wtyczki"),
]

INFO = {
	"lista": "Pobiera najnowsze pliki list ze strony enigma2.hswg.pl (Bzyk83). Wybierasz konfigurację satelitów; obecne bukiety trafiają do kopii zapasowej.",
	"picony": "Pikony z picons/picons tylko dla kanałów z Twoich bukietów: najpierw po numerze usługi (SRP), brakujące po nazwie kanału. Na końcu raport kanałów bez logo.",
	"raport": "Lista kanałów, dla których nadal nie ma pikony – z nazwą pliku do wgrania i bukietem.",
	"skorka": "Instaluje najnowszy pakiet .ipk skórki TvSat z GitHub Baniak88/enigma2-skin i może ją od razu włączyć.",
	"oscam": "Pełna instalacja OSCam Stability (Baniak88/oscam-stabilny, SHA256): konfiguracja /etc/tuxbox/config, WebIF, wybór softcamu i uruchomienie. Przy działającej instalacji – diagnoza i naprawa.",
	"wszystko": "Lista kanałów (zapisana konfiguracja) → pikony → skórka TvSat → OSCam, na końcu restart GUI.",
	"ustawienia": "Katalog, rozmiar i styl pikon, czyszczenie starych pikon, pozycja w menu rozszerzeń.",
	"wtyczka": "Porównuje wersję z repozytorium GitHub Baniak88/enigma2plugin.",
}


def _skin(width, height, item_h, font, small, menu_h):
	button_w = (width - 60 - 30) // 4
	keys = ""
	for i, (name, color) in enumerate((("key_red", "#00c41e1e"), ("key_green", "#0000a651"), ("key_yellow", "#00c8a000"), ("key_blue", "#001e5fc4"))):
		x = 30 + i * (button_w + 10)
		keys += '<eLabel position="%d,%d" size="%d,5" backgroundColor="%s" />' % (x, height - 62, button_w, color)
		keys += '<widget name="%s" position="%d,%d" size="%d,50" font="Regular;%d" halign="center" valign="center" transparent="1" />' % (name, x, height - 57, button_w, small)
	return """
	<screen name="E2Aktualizator" position="center,center" size="%d,%d" title="Aktualizator E2">
		<widget name="menu" position="30,20" size="%d,%d" font="Regular;%d" itemHeight="%d" scrollbarMode="showOnDemand" />
		<eLabel position="30,%d" size="%d,2" backgroundColor="#00505050" />
		<widget name="info" position="30,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00b0b0b0" />
		<widget name="status" position="30,%d" size="%d,%d" font="Regular;%d" foregroundColor="#0033cc77" />
		%s
	</screen>""" % (
		width, height,
		width - 60, menu_h, font, item_h,
		menu_h + 30, width - 60,
		menu_h + 45, width - 60, small * 3 + 20, small,
		height - 62 - small - 30, width - 60, small + 14, small,
		keys)


class E2Aktualizator(Screen):
	if FHD:
		skin = _skin(1300, 900, 56, 32, 28, 8 * 56)
	else:
		skin = _skin(900, 600, 38, 23, 19, 8 * 38)

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle("Aktualizator E2 %s" % core.VERSION)
		self["menu"] = MenuList([(label, key) for key, label in MENU])
		self["info"] = Label("")
		self["status"] = Label("")
		self["key_red"] = Label("Zamknij")
		self["key_green"] = Label("Wykonaj")
		self["key_yellow"] = Label("Ustawienia")
		self["key_blue"] = Label("Wszystko")
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"ok": self.run,
			"green": self.run,
			"cancel": self.exit,
			"red": self.exit,
			"yellow": self.openSettings,
			"blue": self.runAll,
		}, -1)
		self.busy = False
		self.queue = None          # kroki trybu „Wszystko”
		self.needRestart = False
		self["menu"].onSelectionChanged.append(self.updateInfo)
		self.onLayoutFinish.append(self.updateInfo)

	# ------------------------------------------------------------------ pomocnicze
	def updateInfo(self):
		cur = self["menu"].getCurrent()
		text = INFO.get(cur[1], "") if cur else ""
		if cur and cur[1] == "lista" and cfg.zainstalowana.value:
			text += "\nZainstalowana: %s" % cfg.zainstalowana.value
		self["info"].setText(text)

	def setStatus(self, text):
		self["status"].setText(text)

	def progress(self, text):
		reactor.callFromThread(self.setStatus, text)

	def runBg(self, func, callback, *args):
		self.busy = True
		d = threads.deferToThread(func, *args)
		d.addCallback(self._bgDone, callback)
		d.addErrback(self._bgError)

	def _bgDone(self, result, callback):
		self.busy = False
		callback(result)

	def _bgError(self, failure):
		self.busy = False
		self.queue = None
		self.setStatus("Błąd")
		self.session.open(MessageBox, "Błąd:\n%s" % failure.getErrorMessage(), MessageBox.TYPE_ERROR)

	def ask(self, text, callback, default=True):
		self.session.openWithCallback(callback, MessageBox, text, MessageBox.TYPE_YESNO, default=default)

	def notify(self, text, error=False, then=None):
		mtype = MessageBox.TYPE_ERROR if error else MessageBox.TYPE_INFO
		if self.queue is not None:
			# w trybie „Wszystko” błąd kroku pokazujemy, a potem idziemy dalej
			self.setStatus(text.split("\n")[0])
			if error:
				self.session.openWithCallback(lambda *a: self.nextStep(), MessageBox, text, mtype)
			else:
				self.nextStep()
		elif then:
			self.session.openWithCallback(lambda *a: then(), MessageBox, text, mtype)
		else:
			self.session.open(MessageBox, text, mtype)

	def exit(self):
		if self.busy:
			self.setStatus("Poczekaj – trwa operacja…")
			return
		self.close()

	def run(self):
		if self.busy:
			return
		cur = self["menu"].getCurrent()
		if not cur:
			return
		action = cur[1]
		if action == "wszystko":
			return self.runAll()
		if action == "ustawienia":
			return self.openSettings()
		self.queue = None
		getattr(self, "do_" + action)()

	def openSettings(self):
		if not self.busy:
			self.session.openWithCallback(lambda *a: self.updateInfo(), E2AktSettings)

	# ------------------------------------------------------------------ tryb „Wszystko”
	def runAll(self):
		if self.busy:
			return
		self.ask("Wykonać po kolei:\n• lista kanałów Bzyk83 (%s)\n• pikony do listy\n• skórka TvSat\n• OSCam Stability\n\nNa końcu nastąpi restart GUI." % core.list_label(cfg.lista.value), self._runAllConfirmed)

	def _runAllConfirmed(self, answer):
		if not answer:
			return
		self.queue = ["lista", "picony", "skorka", "oscam"]
		self.needRestart = True
		self.nextStep()

	def nextStep(self):
		if self.queue is None:
			return
		if not self.queue:
			self.queue = None
			self.setStatus("Gotowe")
			self.askRestart("Wszystkie kroki zakończone.")
			return
		getattr(self, "do_" + self.queue.pop(0))()

	def stopQueue(self):
		self.queue = None
		self.setStatus("Przerwano")

	def askRestart(self, text):
		self.ask("%s\nZrestartować teraz interfejs GUI?" % text, lambda a: a and self.session.open(TryQuitMainloop, 3))

	# ------------------------------------------------------------------ lista kanałów
	def do_lista(self):
		self.setStatus("Pobieranie spisu list ze strony Bzyk83…")
		self.runBg(core.fetch_channel_lists, self._listsFetched)

	def _listsFetched(self, lists):
		self.setStatus("")
		if self.queue is not None:
			item = next((x for x in lists if x["name"] == cfg.lista.value), None)
			if item:
				return self._listInstall(item)
		current = cfg.zainstalowana.value
		choices = []
		selection = 0
		for i, item in enumerate(lists):
			label = "%s  [%s]" % (item["label"], item["stamp"])
			if current == "%s %s" % (item["name"], item["stamp"]):
				label += "  ✓ zainstalowana"
			choices.append((label, item))
			if item["name"] == cfg.lista.value:
				selection = i
		self.session.openWithCallback(self._listChosen, ChoiceBox, title="Wybierz listę kanałów Bzyk83", list=choices, selection=selection)

	def _listChosen(self, choice):
		if not choice:
			return self.stopQueue()
		item = choice[1]

		def confirmed(answer):
			if answer:
				self._listInstall(item)
			else:
				self.stopQueue()
		self.ask("Zainstalować listę %s z %s?\n\nObecne bukiety i lamedb zostaną zastąpione.\nKopia zapasowa: %s"
			% (item["label"], item["stamp"], core.default_backup_dir()), confirmed)

	def _listInstall(self, item):
		self.runBg(core.update_channel_list, self._listInstalled, item, self.progress)

	def _listInstalled(self, res):
		try:
			from enigma import eDVBDB
			db = eDVBDB.getInstance()
			db.reloadServicelist()
			db.reloadBouquets()
		except Exception as err:
			print("[E2Aktualizator] reload: %s" % err)
		cfg.lista.value = res["name"]
		cfg.zainstalowana.value = "%s %s" % (res["name"], res["stamp"])
		cfg.lista.save()
		cfg.zainstalowana.save()
		configfile.save()
		self.updateInfo()
		text = "Lista %s (%s) zainstalowana.\nBukiety: %d, kanały: %d.\nKopia poprzedniej listy:\n%s" % (
			core.list_label(res["name"]), res["stamp"], res["bouquets"], res["channels"], res["backup"])
		if res["missing"]:
			text += "\n\nUwaga: brak %d plików bukietów: %s" % (len(res["missing"]), ", ".join(res["missing"][:5]))
		if res["satellites"]:
			text += "\n\nZaktualizowano satellites.xml – wymagany restart GUI."
			self.needRestart = True
		if self.queue is not None:
			return self.notify(text)
		if cfg.picony_po_liscie.value:
			self.ask(text + "\n\nPobrać teraz pikony pasujące do nowej listy?", lambda a: self.do_picony() if a else self._maybeRestart())
		else:
			self.notify(text, then=self._maybeRestart)

	def _maybeRestart(self):
		if self.needRestart and self.queue is None:
			self.needRestart = False
			self.askRestart("Zmiany wymagają restartu GUI.")

	# ------------------------------------------------------------------ pikony
	def do_picony(self):
		self.setStatus("Szukanie najnowszych pikon…")
		self.runBg(core.find_picon_release, self._piconRelease, cfg.picon_size.value, cfg.picon_style.value)

	def _piconRelease(self, release):
		self.setStatus("")
		channels = len(core.wanted_picons())
		if not channels:
			return self.notify("W bukietach nie ma kanałów. Najpierw zainstaluj listę kanałów.", error=True)
		if self.queue is not None:
			return self._piconStart(True)
		size = " (%d MB)" % (release["size"] // 1048576) if release["size"] else ""
		self.ask("Pikony picons/picons z %s%s\nKanałów w bukietach: %d\nKatalog: %s\nRozmiar: %s\nStyl: %s\nUsuwanie nieużywanych: %s\n\nKontynuować?" % (
			release["tag"][:10], size, channels, cfg.picon_dir.value, cfg.picon_size.value, cfg.picon_style.value,
			"tak" if cfg.picon_clean.value else "nie"), self._piconStart)

	def _piconStart(self, answer):
		if not answer:
			return self.stopQueue()
		self.runBg(core.update_picons, self._piconsDone, cfg.picon_dir.value, cfg.picon_size.value,
			cfg.picon_style.value, cfg.picon_clean.value, self.progress, core.E2_DIR, cfg.picon_snp.value)

	def do_raport(self):
		import os
		path = core.default_report_path()
		if not os.path.isfile(path):
			return self.notify("Brak raportu – wszystkie kanały mają pikony albo pikony nie były jeszcze pobierane.")
		self.session.open(Console, title="Kanały bez pikon", cmdlist=["cat '%s'" % path])

	def _piconsDone(self, res):
		try:
			from Components.Renderer import Picon
			Picon.initPiconPaths()
			if hasattr(Picon, "resetPiconPath"):
				Picon.resetPiconPath()
		except Exception as err:
			print("[E2Aktualizator] picon paths: %s" % err)
		text = "Pikony %s zapisane w %s\nKanały z pikoną: %d z %d\n• po numerze usługi: %d\n• dopełnione po nazwie: %d" % (
			res["tag"][:10], res["dest"], res["matched"], res["channels"], res["srp"], res["snp"])
		if res["removed"]:
			text += "\nUsunięto nieużywanych: %d" % res["removed"]
		if res["missing"]:
			text += "\n\nBez pikony: %d, np.: %s" % (res["missing"], ", ".join(res["missing_names"]))
			text += "\nPełna lista: Kanały bez pikon – raport\n(%s)" % res["report"]
		self.notify(text, then=self._maybeRestart)

	# ------------------------------------------------------------------ skórka
	def do_skorka(self):
		self.setStatus("Sprawdzanie wersji skórki TvSat…")
		self.runBg(core.latest_skin, self._skinChecked)

	def _skinChecked(self, info):
		self.setStatus("")
		self.skinInfo = info
		same = info["installed"] == info["version"]
		if self.queue is not None:
			if same:
				return self._skinActivate()
			return self._skinInstall(True)
		if same:
			self.ask("TvSat %s jest już zainstalowana.\nZainstalować ponownie?" % info["version"], self._skinInstall, default=False)
		else:
			self.ask("Zainstalować skórkę TvSat %s?\nZainstalowana: %s" % (info["version"], info["installed"] or "brak"), self._skinInstall)

	def _skinInstall(self, answer):
		if not answer:
			return self._skinActivate() if self.queue is None else self.stopQueue()
		info = self.skinInfo
		reinstall = info["installed"] == info["version"]
		cmd = core.opkg_install_cmd(info["url"], "tvsat.ipk", reinstall)
		self.session.openWithCallback(lambda *a: self._skinActivate(), Console, title="Instalacja TvSat %s" % info["version"], cmdlist=[cmd])

	def _skinActivate(self):
		if not core.opkg_installed_version(core.SKIN_PKG):
			return self.notify("Skórka TvSat nie została zainstalowana – sprawdź komunikaty w konsoli.", error=True)
		if config.skin.primary_skin.value == core.SKIN_FILE:
			if self.queue is not None:
				return self.nextStep()
			return self.notify("Skórka TvSat jest aktywna. Po aktualizacji zrestartuj GUI.", then=lambda: self.askRestart("Wczytać nową wersję skórki?"))

		def activate(answer):
			if answer:
				config.skin.primary_skin.value = core.SKIN_FILE
				config.skin.primary_skin.save()
				configfile.save()
				self.needRestart = True
			if self.queue is not None:
				self.nextStep()
			elif answer:
				self.session.open(TryQuitMainloop, 3)
		self.ask("Ustawić TvSat jako aktywną skórkę%s?\n(Wtyczki → TvSat – wygląd: Standard / Duże napisy)" % ("" if self.queue is not None else " i zrestartować GUI"), activate)

	# ------------------------------------------------------------------ OSCam
	def do_oscam(self):
		self.setStatus("Sprawdzanie OSCam Stability…")
		self.runBg(core.oscam_status, self._oscamChecked)

	def _oscamChecked(self, st):
		self.setStatus("")
		port = int(cfg.oscam_port.value)
		if not st["installed"]:
			if st["error"]:
				return self.notify("OSCam Stability: %s\n(architektura %s)" % (st["error"], st["arch"]), error=True)
			return self.ask("Zainstalować OSCam Stability %s (%s)?\n\n• instalacja z kontrolą SHA256 i kopią konfiguracji\n• konfiguracja w /etc/tuxbox/config (istniejąca zostaje bez zmian)\n• WebIF na porcie %d\n• OSCam Stability jako aktywny softcam i uruchomienie" % (
				st["plan"]["version"], st["arch"], port), lambda a: self._oscamRun(a, core.oscam_install_cmd(port)))
		plan = st["plan"]
		if plan and core.version_tuple(plan["version"]) > core.version_tuple(st["installed"]):
			return self.ask("Zaktualizować OSCam Stability %s → %s?\nKonfiguracja zostanie skopiowana do /root/oscam-stability-backup, potem OSCam zostanie uruchomiony." % (
				st["installed"], plan["version"]), lambda a: self._oscamRun(a, core.oscam_update_cmd(plan, port)))
		self._oscamHealth(offerFix=True)

	def _oscamRun(self, answer, cmd):
		if not answer:
			return self.nextStep()
		self.session.openWithCallback(lambda *a: self._oscamHealth(offerFix=False), Console, title="OSCam Stability", cmdlist=[cmd])

	def _oscamHealth(self, offerFix):
		version = core.opkg_installed_version(core.OSCAM_PKG)
		if not version:
			return self.notify("OSCam Stability nie został zainstalowany – sprawdź komunikaty w konsoli.", error=True)
		h = core.oscam_health()
		if not h["problems"]:
			return self.notify("OSCam Stability %s działa.\nKonfiguracja: %s\nWebIF: http://IP_DEKODERA:%s\n(bez hasła, tylko z sieci lokalnej – hasło ustawisz w WebIF → Config → WebIf)\nCzytniki dodaj w WebIF → Readers." % (
				version, h["config"], h["port"]))
		problems = "\n".join("• " + x for x in h["problems"])
		if offerFix:
			return self.ask("OSCam Stability %s – problemy:\n%s\n\nNaprawić? Utworzę brakującą konfigurację (WebIF port %s), ustawię OSCam Stability jako softcam i uruchomię go. Istniejących plików nie nadpisuję." % (
				version, problems, cfg.oscam_port.value), self._oscamFix)
		self.notify("OSCam Stability %s – nadal problemy:\n%s\n\nSzczegóły były w oknie konsoli (log: /tmp/oscam.log)." % (version, problems), error=True)

	def _oscamFix(self, answer):
		if not answer:
			return self.nextStep()
		self.session.openWithCallback(lambda *a: self._oscamHealth(offerFix=False), Console, title="OSCam Stability – naprawa",
			cmdlist=[core.oscam_fix_cmd(int(cfg.oscam_port.value))])

	# ------------------------------------------------------------------ samoaktualizacja
	def do_wtyczka(self):
		self.setStatus("Sprawdzanie wersji wtyczki…")
		self.runBg(core.latest_plugin, self._pluginChecked)

	def _pluginChecked(self, info):
		self.setStatus("")
		if not info["newer"]:
			return self.notify("Masz aktualną wersję %s." % core.VERSION)
		self.ask("Dostępna wersja %s (masz %s). Zaktualizować?" % (info["version"], core.VERSION), lambda a: a and self.session.openWithCallback(
			lambda *x: self.askRestart("Wtyczka zaktualizowana."), Console, title="Aktualizacja wtyczki",
			cmdlist=[core.opkg_install_cmd(info["url"], "e2aktualizator.ipk")]))


class E2AktSettings(ConfigListScreen, Screen):
	if FHD:
		skin = """
		<screen name="E2AktSettings" position="center,center" size="1200,560" title="Ustawienia">
			<widget name="config" position="30,20" size="1140,440" font="Regular;32" itemHeight="55" scrollbarMode="showOnDemand" />
			<eLabel position="30,488" size="280,5" backgroundColor="#00c41e1e" />
			<eLabel position="330,488" size="280,5" backgroundColor="#0000a651" />
			<widget name="k_red" position="30,493" size="280,50" font="Regular;28" halign="center" valign="center" transparent="1" />
			<widget name="k_green" position="330,493" size="280,50" font="Regular;28" halign="center" valign="center" transparent="1" />
		</screen>"""
	else:
		skin = """
		<screen name="E2AktSettings" position="center,center" size="820,380" title="Ustawienia">
			<widget name="config" position="20,15" size="780,300" font="Regular;22" itemHeight="37" scrollbarMode="showOnDemand" />
			<eLabel position="20,330" size="190,4" backgroundColor="#00c41e1e" />
			<eLabel position="220,330" size="190,4" backgroundColor="#0000a651" />
			<widget name="k_red" position="20,334" size="190,36" font="Regular;19" halign="center" valign="center" transparent="1" />
			<widget name="k_green" position="220,334" size="190,36" font="Regular;19" halign="center" valign="center" transparent="1" />
		</screen>"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle("Aktualizator E2 – ustawienia")
		entries = [
			getConfigListEntry("Katalog pikon", cfg.picon_dir),
			getConfigListEntry("Rozmiar pikon", cfg.picon_size),
			getConfigListEntry("Styl pikon", cfg.picon_style),
			getConfigListEntry("Dopełniaj brakujące pikony po nazwie kanału", cfg.picon_snp),
			getConfigListEntry("Usuwaj pikony spoza listy", cfg.picon_clean),
			getConfigListEntry("Proponuj pikony po zmianie listy", cfg.picony_po_liscie),
			getConfigListEntry("Port WebIF OSCam (nowa konfiguracja)", cfg.oscam_port),
			getConfigListEntry("Pokaż w menu rozszerzeń (BLUE)", cfg.extmenu),
		]
		ConfigListScreen.__init__(self, entries, session=session)
		self["k_red"] = Label("Anuluj")
		self["k_green"] = Label("Zapisz")
		self["e2akt_actions"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"ok": self.save,
			"green": self.save,
			"red": self.cancel,
			"cancel": self.cancel,
		}, -2)

	def save(self):
		for entry in self["config"].list:
			entry[1].save()
		configfile.save()
		self.close(True)

	def cancel(self):
		for entry in self["config"].list:
			entry[1].cancel()
		self.close(False)


def main(session, **kwargs):
	session.open(E2Aktualizator)


def Plugins(**kwargs):
	name = "Aktualizator E2"
	desc = "Lista Bzyk83, pikony, skórka TvSat, OSCam"
	result = [PluginDescriptor(name=name, description=desc, where=PluginDescriptor.WHERE_PLUGINMENU, icon="plugin.png", fnc=main)]
	if cfg.extmenu.value:
		result.append(PluginDescriptor(name=name, description=desc, where=PluginDescriptor.WHERE_EXTENSIONSMENU, fnc=main))
	return result
