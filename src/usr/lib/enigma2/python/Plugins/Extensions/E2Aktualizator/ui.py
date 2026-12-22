# -*- coding: utf-8 -*-
"""Układy ekranów (skórki) wtyczki – bez importów Enigma2, więc da się je sprawdzić na PC.

Wszystkie współrzędne podane są dla 1920×1080; pozostałe rozdzielczości powstają przez
przeliczenie w Pythonie, bo starsze OpenATV nie skalują szablonów TemplatedMultiContent.
Kolory są zapisane wprost, żeby ekrany wyglądały tak samo w każdej skórce systemowej.
"""
BG = "#000c0e10"
PANEL = "#0017191c"
SELECTED = "#0025473a"
WHITE = "#00f3f6fa"
MUTED = "#00c2ccd7"
GREEN = "#0000e676"
LINE = "#00303438"
RED = "#00ff6262"
YELLOW = "#00f5ce55"
BLUE = "#005eacff"

KEYS = (("key_red", RED), ("key_green", GREEN), ("key_yellow", YELLOW), ("key_blue", BLUE))

MENU_ROWS = 9
MENU_ROW_H = 84
SOURCE_ROW_H = 104
REPORT_ROW_H = 60


class Layout(object):
	def __init__(self, width):
		self.width = width

	def px(self, value):
		return value * self.width // 1920

	def box(self, x, y, w, h):
		p = self.px
		return 'position="%d,%d" size="%d,%d"' % (p(x), p(y), p(w), p(h))

	def rect(self, x, y, w, h, color):
		# linia musi mieć co najmniej 1 px także w HD
		p = self.px
		return '<eLabel position="%d,%d" size="%d,%d" backgroundColor="%s" />' % (p(x), p(y), max(1, p(w)), max(1, p(h)), color)

	def text(self, text, x, y, w, h, font, color=MUTED, extra=""):
		return '<eLabel text="%s" %s font="Regular;%d" foregroundColor="%s" backgroundColor="%s" transparent="1" %s/>' % (
			text, self.box(x, y, w, h), self.px(font), color, BG, extra)

	def label(self, name, x, y, w, h, font, color=WHITE, extra=""):
		return '<widget name="%s" %s font="Regular;%d" foregroundColor="%s" backgroundColor="%s" transparent="1" %s/>' % (
			name, self.box(x, y, w, h), self.px(font), color, BG, extra)

	def cell(self, x, y, w, h, font, index, color=WHITE, align="LEFT"):
		p = self.px
		return "MultiContentEntryText(pos=(%d,%d),size=(%d,%d),font=%d,flags=RT_HALIGN_%s|RT_VALIGN_CENTER|RT_ELLIPSIS,text=%d,color=0x%s,color_sel=0x%s)" % (
			p(x), p(y), p(w), p(h), font, align, index, color[1:], (WHITE if color == MUTED else color)[1:])

	def listbox(self, source, x, y, w, rows, row_h, fonts, cells):
		item = self.px(row_h)
		return """<widget source="%s" render="Listbox" position="%d,%d" size="%d,%d" backgroundColor="%s" foregroundColor="%s" backgroundColorSelected="%s" foregroundColorSelected="%s" enableWrapAround="1" scrollbarMode="showOnDemand">
			<convert type="TemplatedMultiContent">{"fonts":[%s],"itemHeight":%d,"template":[%s]}</convert>
		</widget>""" % (source, self.px(x), self.px(y), self.px(w), item * rows, BG, WHITE, SELECTED, WHITE,
			",".join('gFont("Regular",%d)' % self.px(f) for f in fonts), item, ",".join(cells))

	def screen(self, name, title, body, keys):
		parts = [
			self.rect(64, 46, 5, 34, GREEN),
			'<widget source="Title" render="Label" %s font="Regular;%d" foregroundColor="%s" backgroundColor="%s" transparent="1" />' % (
				self.box(84, 34, 1400, 60), self.px(42), WHITE, BG),
			'<widget source="global.CurrentTime" render="Label" %s font="Regular;%d" halign="right" foregroundColor="%s" backgroundColor="%s" transparent="1"><convert type="ClockToText">Default</convert></widget>' % (
				self.box(1600, 36, 256, 56), self.px(40), WHITE, BG),
			self.rect(64, 116, 1792, 2, LINE),
			self.rect(64, 116, 300, 2, GREEN),
			self.rect(64, 976, 1792, 2, LINE),
		]
		parts.extend(body)
		for i, (key, color) in enumerate(KEYS[:keys]):
			x = 64 + i * 448
			parts.append(self.rect(x, 1004, 6, 40, color))
			parts.append(self.label(key, x + 22, 998, 414, 52, 29, WHITE, 'valign="center" '))
		return '<screen name="%s" position="0,0" size="%d,%d" title="%s" flags="wfNoBorder" backgroundColor="%s">\n%s\n</screen>' % (
			name, self.width, self.width * 9 // 16, title, BG, "\n".join("\t" + p for p in parts))


def main_skin(width):
	s = Layout(width)
	return s.screen("E2Aktualizator", "Aktualizator E2", [
		s.listbox("menu", 64, 142, 1140, MENU_ROWS, MENU_ROW_H, (32, 24), [
			s.cell(24, 6, 780, 42, 0, 1),
			s.cell(24, 46, 780, 32, 1, 2, MUTED),
			# stan pozycji: jedna z trzech kolumn ma tekst, każda ma swój kolor
			s.cell(820, 0, 290, MENU_ROW_H, 1, 3, GREEN, "RIGHT"),
			s.cell(820, 0, 290, MENU_ROW_H, 1, 4, YELLOW, "RIGHT"),
			s.cell(820, 0, 290, MENU_ROW_H, 1, 5, RED, "RIGHT"),
		]),
		s.rect(1232, 142, 2, 756, LINE),
		s.label("detail_title", 1264, 146, 592, 52, 36),
		s.label("info", 1264, 214, 592, 370, 28, MUTED),
		s.text("ZAINSTALOWANA", 1264, 606, 592, 32, 22),
		s.label("installed", 1264, 638, 592, 44, 30),
		s.text("DOSTĘPNA", 1264, 700, 592, 32, 22),
		s.label("available", 1264, 732, 592, 44, 30, GREEN),
		s.text("ŹRÓDŁO", 1264, 794, 592, 32, 22),
		s.label("source", 1264, 826, 592, 72, 25, MUTED),
		s.label("status", 64, 914, 1140, 44, 28, GREEN, 'valign="center" '),
		'<widget name="progress" %s foregroundColor="%s" backgroundColor="%s" borderWidth="0" />' % (s.box(1264, 930, 592, 12), GREEN, LINE),
	], 4)


def settings_skin(width):
	s = Layout(width)
	return s.screen("E2AktSettings", "Ustawienia", [
		'<widget name="config" position="%d,%d" size="%d,%d" font="Regular;%d" valueFont="Regular;%d" itemHeight="%d" backgroundColor="%s" foregroundColor="%s" backgroundColorSelected="%s" foregroundColorSelected="%s" scrollbarMode="showOnDemand" />' % (
			s.px(64), s.px(142), s.px(1240), s.px(76) * 9, s.px(29), s.px(27), s.px(76), BG, WHITE, SELECTED, WHITE),
		s.rect(1332, 142, 2, 756, LINE),
		s.text("OPIS", 1364, 146, 492, 32, 22),
		s.label("help", 1364, 190, 492, 700, 28, MUTED),
		s.text("Lewo, prawo: zmień wartość • OK: wybierz z listy", 64, 914, 1240, 44, 26, MUTED, 'valign="center" '),
	], 2)


def sources_skin(width):
	s = Layout(width)
	return s.screen("E2AktSources", "Źródła aktualizacji", [
		s.text("ŹRÓDŁO", 88, 142, 700, 36, 22),
		s.text("ZAINSTALOWANA", 900, 142, 320, 36, 22),
		s.text("DOSTĘPNA", 1240, 142, 320, 36, 22),
		s.text("STAN", 1570, 142, 262, 36, 22, MUTED, 'halign="right" '),
		s.listbox("list", 64, 186, 1792, 5, SOURCE_ROW_H, (32, 24, 28), [
			s.cell(24, 12, 790, 44, 0, 1),
			s.cell(24, 56, 790, 34, 1, 2, MUTED),
			s.cell(836, 0, 330, SOURCE_ROW_H, 2, 3),
			s.cell(1176, 0, 330, SOURCE_ROW_H, 2, 4),
			s.cell(1506, 0, 262, SOURCE_ROW_H, 2, 5, GREEN, "RIGHT"),
			s.cell(1506, 0, 262, SOURCE_ROW_H, 2, 6, YELLOW, "RIGHT"),
			s.cell(1506, 0, 262, SOURCE_ROW_H, 2, 7, RED, "RIGHT"),
		]),
		s.rect(64, 726, 1792, 2, LINE),
		s.label("info", 88, 744, 1744, 150, 27, MUTED),
		s.label("status", 64, 914, 1792, 44, 28, GREEN, 'valign="center" '),
	], 3)


def report_skin(width):
	s = Layout(width)
	return s.screen("E2AktReport", "Kanały bez pikon", [
		s.text("KANAŁ", 88, 142, 560, 36, 22),
		s.text("PLIK PIKONY DO WGRANIA", 680, 142, 640, 36, 22),
		s.text("BUKIET", 1340, 142, 492, 36, 22),
		s.listbox("list", 64, 186, 1792, 12, REPORT_ROW_H, (29, 25), [
			s.cell(24, 0, 570, REPORT_ROW_H, 0, 0),
			s.cell(616, 0, 640, REPORT_ROW_H, 1, 1, MUTED),
			s.cell(1276, 0, 490, REPORT_ROW_H, 1, 2, MUTED),
		]),
		s.label("status", 64, 914, 1792, 44, 26, MUTED, 'valign="center" '),
	], 1)
