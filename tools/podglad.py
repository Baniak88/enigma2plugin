#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rysuje podgląd ekranów wtyczki do docs/*.png z tych samych układów, których używa dekoder.

Użycie:  python3 tools/podglad.py [szerokość]      (wymaga Pillow; domyślnie 1920)

Dane na obrazach są przykładowe. Tekst, który nie mieści się w swoim polu, jest zgłaszany i
kończy skrypt błędem. Font to DejaVu Sans – szerszy niż typowe fonty skórek, więc próba jest ostrzejsza.
"""
import os
import sys
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import test_plugin_smoke as stubs  # noqa: E402

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
WIDTH = int(sys.argv[1]) if len(sys.argv) > 1 else 1920
OUT = os.path.join(ROOT, "docs")
problems = []


def color(text):
	return "#" + text[-6:]


def pair(el, key):
	return tuple(int(v) for v in el.get(key).split(","))


def wrap(text, font, width):
	lines = []
	for para in text.split("\n"):
		line = ""
		for word in para.split(" "):
			test = (line + " " + word).strip()
			if line and font.getlength(test) > width:
				lines.append(line)
				line = word
			else:
				line = test
		lines.append(line)
	return lines


def draw_text(d, box, text, size, fill, halign="left", valign="top", single=False, where=""):
	if not text:
		return
	x, y, w, h = box
	font = ImageFont.truetype(FONT, size)
	lines = [text] if single else wrap(text, font, w)
	line_h = int(size * 1.2)
	if max(font.getlength(t) for t in lines) > w or len(lines) * line_h > h + 2:
		problems.append("%s: „%s” nie mieści się w %dx%d (font %d)" % (where, text, w, h, size))
	top = y + (h - line_h * len(lines)) // 2 if valign == "center" else y
	for i, line in enumerate(lines):
		length = font.getlength(line)
		left = x + {"left": 0, "center": (w - length) / 2, "right": w - length}[halign]
		d.text((left, top + i * line_h), line, font=font, fill=fill)


def template(source):
	flags = {"RT_HALIGN_LEFT": 0, "RT_HALIGN_RIGHT": 1, "RT_HALIGN_CENTER": 2, "RT_VALIGN_CENTER": 4, "RT_ELLIPSIS": 8}
	names = dict(flags, gFont=lambda family, size: size, MultiContentEntryText=lambda **kw: kw)
	return eval(source, {"__builtins__": {}}, names)


def render(screen, filename):
	root = ET.fromstring(screen.skin)
	img = Image.new("RGB", pair(root, "size"), color(root.get("backgroundColor")))
	d = ImageDraw.Draw(img)
	for el in root:
		name = el.get("name") or el.get("source") or "tekst"
		x, y = pair(el, "position")
		w, h = pair(el, "size")
		box = (x, y, w, h)
		where = "%s/%s" % (root.get("name"), name)
		size = int((el.get("font") or "x;0").split(";")[1])
		if el.get("render") == "Listbox":
			tpl = template(el.find("convert").text)
			item = tpl["itemHeight"]
			widget = screen[name]
			for i, row in enumerate(widget.list[:h // item]):
				selected = i == widget.index
				if selected:
					d.rectangle((x, y + i * item, x + w - 1, y + (i + 1) * item - 1), fill=color(el.get("backgroundColorSelected")))
				for c in tpl["template"]:
					fill = "#%06x" % ((c["color_sel"] if selected else c["color"]) & 0xFFFFFF)
					draw_text(d, (x + c["pos"][0], y + i * item + c["pos"][1]) + c["size"], row[c["text"]], tpl["fonts"][c["font"]], fill,
						"right" if c["flags"] & 1 else "left", "center", True, where)
		elif name == "config":
			item = int(el.get("itemHeight"))
			widget = screen[name]
			for i, (label, value) in enumerate((e[0], shown(e[1])) for e in widget.list):
				top = y + i * item
				if i == widget.index:
					d.rectangle((x, top, x + w - 1, top + item - 1), fill=color(el.get("backgroundColorSelected")))
				pad = item // 5
				font = ImageFont.truetype(FONT, size)
				vsize = int(el.get("valueFont").split(";")[1])
				if font.getlength(label) + ImageFont.truetype(FONT, vsize).getlength(value) + 3 * pad > w:
					problems.append("%s: „%s” nachodzi na wartość „%s”" % (where, label, value))
				draw_text(d, (x + pad, top, w - 2 * pad, item), label, size, color(el.get("foregroundColor")), "left", "center", True, where)
				draw_text(d, (x + pad, top, w - 2 * pad, item), value, vsize, color(el.get("foregroundColor")), "right", "center", True, where)
		elif name == "progress":
			if getattr(screen[name], "visible", True):
				d.rectangle((x, y, x + w - 1, y + h - 1), fill=color(el.get("backgroundColor")))
				d.rectangle((x, y, x + w * screen[name].value // 100, y + h - 1), fill=color(el.get("foregroundColor")))
		elif el.tag == "eLabel" and el.get("text") is None:
			d.rectangle((x, y, x + w - 1, y + h - 1), fill=color(el.get("backgroundColor")))
		else:
			text = el.get("text") or {"Title": screen.title, "global.CurrentTime": "20:15"}.get(name)
			if text is None:
				text = screen[name].text
			draw_text(d, box, text, size, color(el.get("foregroundColor")), el.get("halign", "left"), el.get("valign", "top"), False, where)
	img.save(os.path.join(OUT, filename), optimize=True)
	print(filename)


def shown(value):
	"""Tekst wartości tak, jak pokazuje go ConfigSelection / ConfigYesNo."""
	if isinstance(value.value, bool):
		return "tak" if value.value else "nie"
	return dict(getattr(value, "choices", None) or []).get(value.value, value.value)


def main():
	os.makedirs(OUT, exist_ok=True)
	stubs._install_stubs(WIDTH)

	class Value(stubs._Val):
		def __init__(self, default=None, choices=None, **kw):
			stubs._Val.__init__(self, default)
			self.choices = choices
	sys.modules["Components.config"].ConfigSelection = Value
	from Plugins.Extensions.E2Aktualizator import plugin, core
	session = stubs.Session([])

	def src(installed, available, state, error=""):
		return {"installed": installed, "available": available, "state": state, "error": error}
	sources = {
		"lista": src("dual 2026-11", "dual 2026-12", "update"),
		"picony": src("2026-12-20", "2026-12-20", "ok"),
		"skorka": src("0.6.7", "0.6.8", "update"),
		"oscam": src("", "1.3.0", "new"),
		"wtyczka": src(core.VERSION, core.VERSION, "ok"),
	}
	suffix = "" if WIDTH == 1920 else "-%d" % WIDTH

	plugin.cfg.zainstalowana.value = "dual 2026-11"
	screen = plugin.E2Aktualizator(session)
	screen.sources = dict(sources)
	screen["menu"].index = 1
	screen.updateRows()
	screen.setStatus("Dostępne aktualizacje: 2")
	render(screen, "ekran-glowny%s.png" % suffix)
	screen["menu"].index = 2
	screen.updateRows()
	screen.setStatus("Pobieranie pikon SRP: 64% z 27 MB")
	render(screen, "ekran-pobieranie%s.png" % suffix)
	# pozostałe pozycje tylko sprawdzamy, bez zapisu osobnych obrazów
	for i in range(len(plugin.MENU)):
		screen["menu"].index = i
		screen.updateRows()
		render(screen, ".tmp.png")

	bad = dict(sources, lista=src("dual 2026-11", "", "error",
		"Nie udało się pobrać https://enigma2.hswg.pl/listy-kanalow-e2-by-bzyk83/\n<urlopen error timed out>"))
	screen = plugin.E2AktSources(session, bad)
	screen.updateRows()
	screen.setStatus("Dostępne aktualizacje: 1 • źródła z błędem: 1")
	render(screen, "ekran-zrodla%s.png" % suffix)

	screen = plugin.E2AktSettings(session)
	for i in range(len(screen["config"].list)):
		screen["config"].index = i
		screen.updateHelp()
		render(screen, ".tmp.png")
	screen["config"].index = 2
	screen.updateHelp()
	render(screen, "ekran-ustawienia%s.png" % suffix)

	report = os.path.join(OUT, ".raport.txt")
	names = ["Przykład %d HD" % n for n in range(1, 11)]
	keys = ["1_0_19_%X_%X_13E_820000_0_0_0" % (0x1130 + n * 7, 0x190 + n * 100) for n in range(10)]
	core.write_missing_report(report, keys, dict((k, {"names": [n], "bouquet": "userbouquet.przyklad.tv"}) for k, n in zip(keys, names)))
	screen = plugin.E2AktReport(session, report)
	screen["status"].setText("Plik raportu: /media/hdd/e2aktualizator-brakujace-pikony.txt")
	render(screen, "ekran-raport%s.png" % suffix)
	for name in (".raport.txt", ".tmp.png"):
		os.remove(os.path.join(OUT, name))
	for p in sorted(set(problems)):
		print("PROBLEM", p)
	return 1 if problems else 0


if __name__ == "__main__":
	sys.exit(main())
