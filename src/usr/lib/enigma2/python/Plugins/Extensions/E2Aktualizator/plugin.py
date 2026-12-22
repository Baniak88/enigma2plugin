# -*- coding: utf-8 -*-
# Aktualizator E2 dla OpenATV (Python 3)
# Lista kanałów Bzyk83 • pikony do listy • skórka TvSat • OSCam Stability
import os
import re

from enigma import getDesktop

from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.Label import Label
from Components.ProgressBar import ProgressBar
from Components.Sources.List import List
from Components.config import config, configfile, ConfigSubsection, ConfigSelection, ConfigText, ConfigYesNo, getConfigListEntry
from Plugins.Plugin import PluginDescriptor
from Screens.ChoiceBox import ChoiceBox
from Screens.Console import Console
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Screens.Standby import TryQuitMainloop
from twisted.internet import reactor, threads

from . import core, ui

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
cfg.autocheck = ConfigYesNo(default=True)
cfg.picon_tag = ConfigText(default="", fixed_size=False)   # „wydanie|v2|rozmiar|styl|katalog” ostatniego pobrania

WIDTH = getDesktop(0).size().width()

# klucz, nazwa w menu, podpis, opis w panelu po prawej
MENU = [
	("wszystko", "Aktualizuj wszystko", "Lista, pikony, skórka i OSCam po kolei",
		"Lista kanałów (zapisana konfiguracja), potem pikony, skórka TvSat i OSCam. Na końcu restart GUI."),
	("lista", "Lista kanałów Bzyk83", "Bukiety i satelity z najnowszego pliku",
		"Wybierasz konfigurację satelitów, a wtyczka pobiera najnowszy plik. Obecne bukiety trafiają do kopii zapasowej."),
	("picony", "Pikony do listy kanałów", "Tylko kanały z Twoich bukietów",
		"Dopasowanie po numerze usługi (SRP), a brakujące i niezgodne z nazwą po nazwie kanału. Na końcu powstaje raport kanałów bez logo."),
	("raport", "Kanały bez pikon", "Raport z ostatniego pobierania",
		"Kanały, dla których nadal nie ma pikony, z nazwą pliku do wgrania i bukietem."),
	("skorka", "Skórka TvSat", "Instalacja i włączenie skórki",
		"Instaluje najnowszy pakiet skórki TvSat i może ją od razu włączyć."),
	("oscam", "OSCam Stability", "Instalacja, diagnoza i naprawa",
		"Instalacja z kontrolą SHA256, konfiguracja w /etc/tuxbox/config, WebIF i uruchomienie. Przy działającej instalacji diagnoza i naprawa."),
	("zrodla", "Źródła aktualizacji", "Wersje zainstalowane i dostępne",
		"Sprawdza wszystkie źródła i pokazuje, co można zaktualizować oraz które źródło nie odpowiada."),
	("wtyczka", "Aktualizacja wtyczki", "Nowa wersja Aktualizatora E2",
		"Porównuje wersję wtyczki z repozytorium i instaluje nowszą."),
	("ustawienia", "Ustawienia", "Pikony, OSCam, menu rozszerzeń",
		"Katalog, rozmiar i styl pikon, czyszczenie starych pikon, port WebIF, sprawdzanie źródeł."),
]
SOURCE_URL = dict((key, url) for key, _, url in core.SOURCES)

STATE_TEXT = {
	"ok": "Aktualna",
	"update": "Nowa wersja",
	"new": "Do instalacji",
	"error": "Błąd źródła",
	"na": "Niedostępna",
}


def state_columns(result):
	"""Tekst stanu w kolumnie zielonej, żółtej albo czerwonej."""
	state = result["state"] if result else ""
	text = STATE_TEXT.get(state, "")
	return (text if state == "ok" else "", text if state in ("update", "new") else "", text if state in ("error", "na") else "")


def picon_signature(tag):
	# v2: dobór z kontrolą nazwy – pikony pobrane starszą wtyczką wymagają ponownego pobrania
	return "|".join((tag, "v2", cfg.picon_size.value, cfg.picon_style.value, cfg.picon_dir.value))


def picon_installed():
	"""Data ostatnio pobranego wydania, o ile rozmiar, styl i katalog są te same co teraz."""
	tag = cfg.picon_tag.value.split("|")[0]
	return tag[:10] if tag and cfg.picon_tag.value == picon_signature(tag) else ""


def live_names():
	"""Nazwy kanałów z pamięci dekodera – po zmianie nazwy przez nadawcę są nowsze niż w plikach listy."""
	from enigma import eServiceCenter, eServiceReference
	center = eServiceCenter.getInstance()
	names = {}
	for name, channel in core.bouquet_channels().items():
		if not channel["ref"].startswith("1:"):
			continue
		ref = eServiceReference(":".join(channel["ref"].split(":")[:10]) + ":")
		info = center.info(ref)
		live = info and info.getName(ref)
		# nazwa nadana w bukiecie (#DESCRIPTION) jest tą, którą widać na liście
		if live and live.strip("<>()").lower() not in ("n/a", "na", "") and not channel["custom"]:
			names[name] = live
	return names


class SourceCheck(object):
	"""Sprawdzanie źródeł w tle; ekran można w tym czasie zamknąć."""

	def startCheck(self):
		if self.checking:
			return
		self.checking = True
		self.setStatus("Sprawdzanie źródeł aktualizacji…")
		d = threads.deferToThread(core.check_sources, cfg.lista.value, cfg.zainstalowana.value,
			cfg.picon_size.value, cfg.picon_style.value, picon_installed(), self._sourceFound)
		d.addCallback(self._checkDone)
		d.addErrback(self._checkFailed)

	def _sourceFound(self, key, result):
		reactor.callFromThread(self._showSource, key, result)

	# Enigma2 czyści __dict__ zamkniętego ekranu, stąd getattr zamiast self.alive
	def _showSource(self, key, result):
		if getattr(self, "alive", False):
			self.sources[key] = result
			self.updateRows()

	def _checkDone(self, results):
		if not getattr(self, "alive", False):
			return
		self.checking = False
		if not getattr(self, "busy", False):
			updates = sum(1 for r in results.values() if r["state"] == "update")
			errors = sum(1 for r in results.values() if r["state"] == "error")
			text = "Dostępne aktualizacje: %d" % updates if updates else "Brak nowych aktualizacji"
			self.setStatus(text + (" • źródła z błędem: %d" % errors if errors else ""))

	def _checkFailed(self, failure):
		print("[E2Aktualizator] check: %s" % failure.getErrorMessage())
		if getattr(self, "alive", False):
			self.checking = False
			self.setStatus("Nie udało się sprawdzić źródeł")


class E2Aktualizator(SourceCheck, Screen):
	skin = ui.main_skin(WIDTH)

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle("Aktualizator E2 %s" % core.VERSION)
		self.alive = True
		self.checking = False
		self.sources = {}
		self["menu"] = List(self.menuRows())
		for name in ("detail_title", "info", "installed", "available", "source"):
			self[name] = Label("")
		self["progress"] = ProgressBar()
		self["progress"].hide()
		self["status"] = Label("")
		self["key_red"] = Label("Zamknij")
		self["key_green"] = Label("Wykonaj")
		self["key_yellow"] = Label("Ustawienia")
		self["key_blue"] = Label("Aktualizuj wszystko")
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
		self.onLayoutFinish.append(self.layoutReady)

	# ------------------------------------------------------------------ pomocnicze
	def layoutReady(self):
		self.updateInfo()
		if cfg.autocheck.value:
			self.startCheck()

	def menuRows(self):
		return [(key, title, subtitle) + state_columns(self.sources.get(key)) for key, title, subtitle, _ in MENU]

	def updateRows(self):
		self["menu"].updateList(self.menuRows())
		self.updateInfo()

	def updateInfo(self):
		cur = self["menu"].getCurrent()
		if not cur:
			return
		key = cur[0]
		result = self.sources.get(key) or {}
		installed = result.get("installed", "")
		if not installed:
			installed = {"lista": cfg.zainstalowana.value, "picony": picon_installed(), "wtyczka": core.VERSION}.get(key, "")
		self["detail_title"].setText(cur[1])
		self["info"].setText(next(m[3] for m in MENU if m[0] == key))
		self["installed"].setText(installed or "–")
		self["available"].setText(result.get("available") or "–")
		self["source"].setText(SOURCE_URL.get(key, "–"))

	def markInstalled(self, key, installed, available=None):
		"""Odświeża stan pozycji po instalacji bez ponownego pytania źródła."""
		result = self.sources.get(key)
		available = available or (result or {}).get("available")
		if available:
			self.sources[key] = {"installed": installed or "", "available": available, "error": "",
				"state": core.source_state(installed, available, key in ("skorka", "oscam"))}
			self.updateRows()

	def setStatus(self, text):
		self["status"].setText(text)
		percent = re.search(r"(\d+)%", text)
		if percent:
			self["progress"].setValue(int(percent.group(1)))
			self["progress"].show()
		else:
			self["progress"].hide()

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
		self.alive = False
		self.close()

	def run(self):
		if self.busy:
			return
		cur = self["menu"].getCurrent()
		if not cur:
			return
		action = cur[0]
		if action == "wszystko":
			return self.runAll()
		if action == "ustawienia":
			return self.openSettings()
		if action == "zrodla":
			return self.openSources()
		self.queue = None
		getattr(self, "do_" + action)()

	def openSettings(self):
		if not self.busy:
			self.session.openWithCallback(self._settingsClosed, E2AktSettings)

	def _settingsClosed(self, saved=False):
		if saved:
			# inny rozmiar, styl lub katalog = pikony do ponownego pobrania
			self.markInstalled("picony", picon_installed())
		self.updateInfo()

	def openSources(self):
		self.session.openWithCallback(self._sourceChosen, E2AktSources, self.sources)

	def _sourceChosen(self, key=None):
		self.updateRows()
		if key and not self.busy:
			self.queue = None
			getattr(self, "do_" + key)()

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
		self.markInstalled("lista", cfg.zainstalowana.value, cfg.zainstalowana.value)
		self.setStatus("Lista kanałów zainstalowana")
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
		try:
			names = live_names()   # eServiceCenter tylko w głównym wątku
		except Exception as err:
			print("[E2Aktualizator] live names: %s" % err)
			names = {}
		self.runBg(core.update_picons, self._piconsDone, cfg.picon_dir.value, cfg.picon_size.value,
			cfg.picon_style.value, cfg.picon_clean.value, self.progress, core.E2_DIR, cfg.picon_snp.value, None, names)

	def do_raport(self):
		path = core.default_report_path()
		if not os.path.isfile(path):
			return self.notify("Brak raportu – wszystkie kanały mają pikony albo pikony nie były jeszcze pobierane.")
		self.session.open(E2AktReport, path)

	def _piconsDone(self, res):
		try:
			from Components.Renderer import Picon
			Picon.initPiconPaths()
			if hasattr(Picon, "resetPiconPath"):
				Picon.resetPiconPath()
		except Exception as err:
			print("[E2Aktualizator] picon paths: %s" % err)
		cfg.picon_tag.value = picon_signature(res["tag"])
		cfg.picon_tag.save()
		configfile.save()
		self.markInstalled("picony", res["tag"][:10], res["tag"][:10])
		self.setStatus("Pikony: %d z %d kanałów" % (res["matched"], res["channels"]))
		text = "Pikony %s zapisane w %s\nKanały z pikoną: %d z %d\n• po numerze usługi: %d\n• dopełnione po nazwie: %d\n• poprawione (logo innego kanału): %d" % (
			res["tag"][:10], res["dest"], res["matched"], res["channels"], res["srp"], res["snp"], res["fixed"])
		if res["removed"]:
			text += "\nUsunięto nieużywanych: %d" % res["removed"]
		if res["missing"]:
			text += "\n\nBez pikony: %d, np.: %s" % (res["missing"], ", ".join(res["missing_names"]))
			text += "\nPełna lista: Kanały bez pikon\n(%s)" % res["report"]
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
		self.markInstalled("skorka", core.opkg_installed_version(core.SKIN_PKG), self.skinInfo["version"])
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
		self.markInstalled("oscam", version)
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
	skin = ui.settings_skin(WIDTH)

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle("Aktualizator E2 – ustawienia")
		entries = [
			getConfigListEntry("Katalog pikon", cfg.picon_dir,
				"Gdzie zapisywać pikony. Przy małej pamięci dekodera wybierz dysk, pendrive albo kartę."),
			getConfigListEntry("Rozmiar pikon", cfg.picon_size,
				"220×132 dla skórek Full HD. 100×60 zajmuje najmniej miejsca."),
			getConfigListEntry("Styl pikon", cfg.picon_style,
				"Jasne logo pasuje do ciemnych skórek, np. TvSat. Ciemne logo do jasnych."),
			getConfigListEntry("Sprawdzaj pikony po nazwie kanału", cfg.picon_snp,
				"Uzupełnia brakujące pikony i poprawia logo, które należy do innego kanału. Wymaga drugiego pobrania."),
			getConfigListEntry("Usuwaj pikony spoza listy", cfg.picon_clean,
				"Kasuje pikony kanałów, których nie ma w bukietach. Pikony zapisane pod nazwą kanału zostają."),
			getConfigListEntry("Proponuj pikony po zmianie listy", cfg.picony_po_liscie,
				"Po instalacji listy kanałów wtyczka zapyta o pobranie pasujących pikon."),
			getConfigListEntry("Port WebIF OSCam", cfg.oscam_port,
				"Używany tylko przy tworzeniu nowej konfiguracji. Istniejący oscam.conf zostaje bez zmian."),
			getConfigListEntry("Sprawdzaj źródła po otwarciu", cfg.autocheck,
				"Po uruchomieniu wtyczka sprawdza w tle, czy są nowe wersje. Niczego nie instaluje bez pytania."),
			getConfigListEntry("Pokaż w menu rozszerzeń", cfg.extmenu,
				"Skrót do wtyczki pod niebieskim przyciskiem. Zmiana działa po restarcie GUI."),
		]
		ConfigListScreen.__init__(self, entries, session=session)
		self["help"] = Label("")
		self["key_red"] = Label("Anuluj")
		self["key_green"] = Label("Zapisz")
		# OK obsługuje ConfigListScreen (wybór wartości z listy), zapis jest pod zielonym
		self["e2akt_actions"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"green": self.save,
			"red": self.cancel,
			"cancel": self.cancel,
		}, -2)
		self["config"].onSelectionChanged.append(self.updateHelp)
		self.onLayoutFinish.append(self.updateHelp)

	def updateHelp(self):
		cur = self["config"].getCurrent()
		self["help"].setText(cur[2] if cur and len(cur) > 2 else "")

	def save(self):
		for entry in self["config"].list:
			entry[1].save()
		configfile.save()
		self.close(True)

	def cancel(self):
		for entry in self["config"].list:
			entry[1].cancel()
		self.close(False)


class E2AktSources(SourceCheck, Screen):
	"""Wszystkie źródła z wersją zainstalowaną i dostępną. Zamyka się z kluczem wybranej pozycji."""
	skin = ui.sources_skin(WIDTH)

	def __init__(self, session, sources):
		Screen.__init__(self, session)
		self.setTitle("Źródła aktualizacji")
		self.alive = True
		self.checking = False
		self.sources = sources
		self["list"] = List(self.rows())
		self["info"] = Label("")
		self["status"] = Label("")
		self["key_red"] = Label("Zamknij")
		self["key_green"] = Label("Aktualizuj")
		self["key_yellow"] = Label("Sprawdź ponownie")
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"ok": self.choose,
			"green": self.choose,
			"cancel": self.exit,
			"red": self.exit,
			"yellow": self.startCheck,
		}, -1)
		self["list"].onSelectionChanged.append(self.updateInfo)
		self.onLayoutFinish.append(self.layoutReady)

	def layoutReady(self):
		self.updateInfo()
		if len(self.sources) < len(core.SOURCES):
			self.startCheck()

	def rows(self):
		rows = []
		for key, name, url in core.SOURCES:
			result = self.sources.get(key)
			rows.append((key, name, url, (result or {}).get("installed") or "–", (result or {}).get("available") or "–") + state_columns(result))
		return rows

	def setStatus(self, text):
		self["status"].setText(text)

	def updateRows(self):
		self["list"].updateList(self.rows())
		self.updateInfo()

	def updateInfo(self):
		cur = self["list"].getCurrent()
		result = self.sources.get(cur[0]) if cur else None
		if not result:
			text = ""
		elif result["error"]:
			text = result["error"]
		else:
			text = {
				"ok": "Masz najnowszą wersję.",
				"update": "Jest nowsza wersja. OK lub zielony przycisk rozpoczyna aktualizację.",
				"new": "Jeszcze nie zainstalowano przez tę wtyczkę. OK lub zielony przycisk rozpoczyna instalację.",
			}.get(result["state"], "")
		self["info"].setText(text)

	def choose(self):
		cur = self["list"].getCurrent()
		if cur:
			self.alive = False
			self.close(cur[0])

	def exit(self):
		self.alive = False
		self.close(None)


class E2AktReport(Screen):
	skin = ui.report_skin(WIDTH)

	def __init__(self, session, path):
		Screen.__init__(self, session)
		rows = core.read_missing_report(path)
		self.setTitle("Kanały bez pikon: %d" % len(rows))
		self["list"] = List(rows)
		self["status"] = Label("Plik raportu: %s" % path)
		self["key_red"] = Label("Zamknij")
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"ok": self.close,
			"cancel": self.close,
			"red": self.close,
		}, -1)


def main(session, **kwargs):
	session.open(E2Aktualizator)


def Plugins(**kwargs):
	name = "Aktualizator E2"
	desc = "Lista Bzyk83, pikony, skórka TvSat, OSCam"
	result = [PluginDescriptor(name=name, description=desc, where=PluginDescriptor.WHERE_PLUGINMENU, icon="plugin.png", fnc=main)]
	if cfg.extmenu.value:
		result.append(PluginDescriptor(name=name, description=desc, where=PluginDescriptor.WHERE_EXTENSIONSMENU, fnc=main))
	return result
