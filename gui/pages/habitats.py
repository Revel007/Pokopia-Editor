"""Habitat Guide: every Pokédex entry and the habitats its Pokémon can appear in.

The list on the left is the Pokédex in slot order; selecting an entry shows its portrait, number and every habitat
from the game's own hint table on the right. Legendary, Mythical and other Pokémon the game files give no habitat to
are kept in the list and say so instead of disappearing.
"""
import json
import os

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QStackedWidget, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

import pokopia_island as pi
import pokopia_save as ps
from gui import i18n, theme as T
from gui import widgets as W
from gui.dialogs import Dialog
from gui.pages.base import Page

PORTRAIT = 38

# habitat number -> recipe (what it is built from), from the same table the Island Map uses
_RECIPES = None


def recipes():
    global _RECIPES
    if _RECIPES is None:
        try:
            with open(os.path.join(pi.DATA, 'habitat_recipes.json'), encoding='utf-8') as f:
                _RECIPES = {r['dex']: r for r in json.load(f)}
        except (OSError, ValueError, KeyError):
            _RECIPES = {}
    return _RECIPES


def recipe_needs(r):
    """The readable list of what building a habitat places, as the Island Map shows it."""
    out = []
    for p in r.get('parts', ()):
        if p['kind'] == 'item':
            exact = ps.item_name(p['item']).lower() == p['label'].lower()
            out.append(f'{p["count"]} × {ps.item_name(p["item"])}' + ('' if exact else f' (for "{p["label"]}")'))
        elif p['kind'] == 'liquid':
            out.append(f'{p["count"]} × {p["label"].lower()} (dug into the ground)')
    return out


def habitat_pokemon():
    """habitat number -> the Pokédex slots whose Pokémon can appear there."""
    out = {}
    for slot, hs in ps.POKEMON_HABITATS.items():
        for h in hs:
            out.setdefault(h, []).append(slot)
    return out


POKEMON_IN_HABITAT = habitat_pokemon()


class ClickableRow(QFrame):
    """A habitat row that opens its details when clicked."""
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName('SubCard')
        self.setCursor(Qt.PointingHandCursor)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(e)


class HabitatDetailDialog(Dialog):
    """Everything about one habitat: the Pokémon it attracts, what it is built from and a way to build it."""

    def __init__(self, app, habitat):
        super().__init__(app, i18n.tr(ps.HABITAT_NAMES[habitat]), 560, 440)
        self.habitat = habitat
        self.want_build = False
        self.lay.addWidget(W.label(f'#{habitat:03}', 'small'))
        self.lay.addWidget(W.label(ps.HABITAT_NAMES[habitat], 'h1', wrap=True))

        self.lay.addWidget(W.label('Pokémon', 'h2'))
        slots = POKEMON_IN_HABITAT.get(habitat, ())
        if slots:
            dex = dict(ps.COLLECTION['dex'])
            grid_box = QWidget()
            grid = QGridLayout(grid_box)
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setHorizontalSpacing(14)
            grid.setVerticalSpacing(6)
            for n, slot in enumerate(slots):
                entry = QWidget()
                hl = QHBoxLayout(entry)
                hl.setContentsMargins(0, 0, 0, 0)
                hl.setSpacing(8)
                avatar = QLabel()
                avatar.setFixedSize(30, 30)
                avatar.setAlignment(Qt.AlignCenter)
                resident = ps.DEX_RESIDENT[slot] if slot < len(ps.DEX_RESIDENT) else 0
                if resident:
                    avatar.setPixmap(app.assets.villager(resident, 28, circle=True))
                else:
                    avatar.setPixmap(T.glyph_pixmap(T.G['people'], 22, T.P['faint']))
                hl.addWidget(avatar)
                num = W.label(f'#{slot:03}', 'small')
                hl.addWidget(num)
                hl.addWidget(W.label(dex.get(slot, ''), 'h3'))
                grid.addWidget(entry, n // 2, n % 2)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 1)
            self.lay.addWidget(grid_box)
        else:
            self.lay.addWidget(W.label('No Pokémon listed for this habitat', 'muted', wrap=True))

        self.lay.addWidget(W.label('Materials', 'h2'))
        r = next((r for r in recipes().values() if r.get('type') == habitat), None)
        if r:
            needs = recipe_needs(r)
            notes = [p['note'] for p in r.get('parts', ()) if p['kind'] == 'note']
            self.lay.addWidget(W.bullets(needs + notes))
        else:
            self.lay.addWidget(W.label('This habitat has no material list in the game data', 'muted', wrap=True))

        self.lay.addStretch(1)
        self.b_build = W.button('Build this habitat', T.G['map'], self.build, accent=True,
                                tip='Go to the Island Map with this habitat ready to place')
        self.b_build.setEnabled(bool(r))
        self.lay.addLayout(W.hbox(None, W.button('Close', slot=self.reject), self.b_build))

    def build(self):
        self.want_build = True
        self.accept()


class HabitatDelegate(QStyledItemDelegate):
    """Two-line Pokémon rows: portrait, dex number and name, then the number of habitats."""

    def __init__(self, page):
        super().__init__()
        self.page = page

    def paint(self, p, opt, idx):
        d = idx.data(Qt.UserRole)
        sel = bool(opt.state & QStyle.State_Selected)
        r = QRectF(opt.rect)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(opt.rect, T.c('sel') if sel else T.c('tilehi') if opt.state & QStyle.State_MouseOver else T.c('card'))
        p.setPen(QPen(T.c('line'), 1))
        p.drawLine(r.bottomLeft(), r.bottomRight())
        r0 = d['resident']
        if r0:
            pm = self.page.app.assets.villager(r0, PORTRAIT, circle=True)
            p.drawPixmap(int(r.x() + 10), int(r.center().y() - PORTRAIT / 2), pm)
        else:
            pm = T.glyph_pixmap(T.G['people'], 26, T.P['faint'])
            p.drawPixmap(int(r.x() + 16), int(r.center().y() - 13), pm)
        x = r.x() + 58
        p.setFont(T.font(8.5, QFont.DemiBold))
        p.setPen(T.c('muted'))
        num = f'#{d["id"]:03}'
        p.drawText(QRectF(x, r.y() + 4, 40, 22), Qt.AlignLeft | Qt.AlignVCenter, num)
        p.setFont(T.font(10, QFont.DemiBold))
        p.setPen(T.c('text'))
        nx = x + p.fontMetrics().horizontalAdvance(num) + 8
        name = i18n.tr(d['name'])
        p.drawText(QRectF(nx, r.y() + 4, max(20, r.right() - nx - 10), 22), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(p.font()).elidedText(name, Qt.ElideRight, int(max(20, r.right() - nx - 10))))
        p.setFont(T.font(8.5))
        p.setPen(T.c('muted'))
        p.drawText(QRectF(x, r.y() + 25, r.right() - x - 12, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(p.font()).elidedText(i18n.tr(d['count']), Qt.ElideRight, int(r.right() - x - 12)))
        p.restore()

    def sizeHint(self, opt, idx):
        return QSize(120, 52)


class HabitatGuidePage(Page):
    title, nav, glyph = 'Habitat Guide', 'Habitat Guide', T.G['map']
    subtitle = 'Where each Pokémon appears'

    def build(self):
        self.rows = []
        for i, name in ps.COLLECTION['dex']:
            hs = [h for h in ps.POKEMON_HABITATS.get(i, []) if h < len(ps.HABITAT_NAMES) and ps.HABITAT_NAMES[h].strip()]
            r = ps.DEX_RESIDENT[i] if i < len(ps.DEX_RESIDENT) else 0
            find = '\n'.join([i18n.hay(name), *(i18n.hay(ps.HABITAT_NAMES[h]) for h in hs)])
            cnt = f'{len(hs)} habitat{"s" if len(hs) != 1 else ""}' if hs else 'No known habitat'
            self.rows.append({'id': i, 'name': name, 'find': find, 'resident': r, 'habitats': hs, 'count': cnt})

        lay = QVBoxLayout(self.root)
        lay.setContentsMargins(0, 0, 6, 0)
        row = QHBoxLayout()
        row.setSpacing(14)

        # left: the Pokédex list
        br = W.Card('Pokémon', None, T.G['people'], padding=12, spacing=8)
        br.setFixedWidth(350)
        self.total = W.label('', 'small')
        br.actions.addWidget(self.total)
        self.q = W.SearchField('Search Pokémon')
        self.q.textChanged.connect(lambda *_: self.fill(True))
        br.body.addWidget(self.q)
        self.list = QListWidget()
        self.list.setItemDelegate(HabitatDelegate(self))
        self.list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.list.setMouseTracking(True)
        self.list.setUniformItemSizes(True)
        self.list.setStyleSheet('QListWidget { background: transparent; border: none; }'
                                'QListWidget::item { background: transparent; border: none; }')
        self.list.itemSelectionChanged.connect(self.show_detail)
        br.body.addWidget(self.list, 1)
        self.left_empty = W.label('No match', 'muted', wrap=True)
        self.left_empty.setAlignment(Qt.AlignCenter)
        br.body.addWidget(self.left_empty, 1)
        row.addWidget(br)

        # right: the selected Pokémon and every habitat it can appear in
        detail = W.Card(padding=18, spacing=10)
        self.stack = QStackedWidget()
        self.stack.setStyleSheet('QStackedWidget { background: transparent; }')
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(10)
        head = QHBoxLayout()
        head.setSpacing(14)
        self.avatar = QLabel()
        self.avatar.setFixedSize(76, 76)
        self.avatar.setAlignment(Qt.AlignCenter)
        head.addWidget(self.avatar)
        who = QVBoxLayout()
        who.setSpacing(2)
        self.d_num = W.label('', 'small')
        self.d_name = W.label('', 'h1', wrap=True)
        self.d_count = W.label('', 'muted')
        who.addWidget(self.d_num)
        who.addWidget(self.d_name)
        who.addWidget(self.d_count)
        head.addLayout(who, 1)
        box.addLayout(head)
        self.habs_title = W.label('Habitats', 'h2')
        box.addWidget(self.habs_title)
        self.habs_box = QWidget()
        self.habs_lay = QVBoxLayout(self.habs_box)
        self.habs_lay.setContentsMargins(0, 0, 0, 0)
        self.habs_lay.setSpacing(8)
        box.addWidget(self.habs_box)
        self.none_panel = QFrame()
        self.none_panel.setObjectName('SubCard')
        none_lay = QVBoxLayout(self.none_panel)
        none_lay.setContentsMargins(14, 12, 14, 12)
        none_lay.setSpacing(4)
        none_lay.addWidget(W.label('No known habitat', 'h3'))
        none_lay.addWidget(W.label("The game's data lists no habitat for this Pokémon.", 'muted', wrap=True))
        box.addWidget(self.none_panel)
        box.addStretch(1)
        self.stack.addWidget(page)
        none = QWidget()
        none_box = QVBoxLayout(none)
        none_box.addStretch(1)
        empty = W.label('No match', 'muted', wrap=True)
        empty.setAlignment(Qt.AlignCenter)
        none_box.addWidget(empty)
        none_box.addStretch(1)
        self.stack.addWidget(none)
        detail.body.addWidget(self.stack, 1)
        row.addWidget(detail, 1)
        lay.addLayout(row, 1)
        self.total.setText(str(len(self.rows)))
        self.fill()

    def focus_search(self):
        self.q.setFocus()
        self.q.selectAll()

    def fill(self, reset=False):
        t = self.q.text().strip().lower()
        words = t.split()
        keep = self.list.currentItem().data(Qt.UserRole)['id'] if self.list.currentItem() else None
        scroll = 0 if reset else self.list.verticalScrollBar().value()
        self.list.blockSignals(True)
        self.list.clear()
        first = None
        for d in self.rows:
            if words and not all(w in d['find'] for w in words):
                continue
            it = QListWidgetItem()
            it.setData(Qt.UserRole, d)
            it.setToolTip(f'#{d["id"]:03} {i18n.tr(d["name"])}  ·  {i18n.tr(d["count"])}')
            self.list.addItem(it)
            if first is None:
                first = it
            if keep is not None and d['id'] == keep:
                self.list.setCurrentItem(it)
        if self.list.currentItem() is None and first is not None:
            self.list.setCurrentItem(first)
        self.list.blockSignals(False)
        has = self.list.count() > 0
        self.list.setVisible(has)
        self.left_empty.setVisible(not has)
        self.list.verticalScrollBar().setValue(scroll)
        self.show_detail()

    def show_detail(self):
        it = self.list.currentItem()
        if not it:
            self.stack.setCurrentIndex(1)
            return
        d = it.data(Qt.UserRole)
        self.stack.setCurrentIndex(0)
        if d['resident']:
            self.avatar.setPixmap(self.app.assets.villager(d['resident'], 72, circle=True))
        else:
            self.avatar.setPixmap(T.glyph_pixmap(T.G['people'], 54, T.P['faint']))
        self.d_num.setText(f'#{d["id"]:03}')
        self.d_name.setText(d['name'])
        self.d_count.setText(d['count'])
        while self.habs_lay.count():
            w = self.habs_lay.takeAt(0).widget()
            if w:
                w.deleteLater()
        has = bool(d['habitats'])
        self.habs_title.setVisible(has)
        self.habs_box.setVisible(has)
        self.none_panel.setVisible(not has)
        for h in d['habitats']:
            row = ClickableRow()
            row.setToolTip('View details and build it on the Island Map')
            row.clicked.connect(lambda hh=h: self.open_habitat(hh))
            lay = QHBoxLayout(row)
            lay.setContentsMargins(12, 9, 12, 9)
            lay.setSpacing(8)
            ic = QLabel()
            ic.setPixmap(T.glyph_pixmap(T.G['map'], 18, T.P['accent']))
            ic.setFixedWidth(22)
            lay.addWidget(ic)
            num = W.label(f'#{h:03}', 'small')
            num.setFixedWidth(36)
            lay.addWidget(num)
            lay.addWidget(W.label(ps.HABITAT_NAMES[h], 'h3', wrap=True), 1)
            go = QLabel()
            go.setPixmap(T.glyph_pixmap(T.G['next'], 14, T.P['muted']))
            go.setFixedWidth(18)
            lay.addWidget(go)
            self.habs_lay.addWidget(row)

    def open_habitat(self, h):
        dlg = HabitatDetailDialog(self.app, h)
        dlg.exec()
        if dlg.want_build:
            self.app.show_page('Island Map')
            self.app.pages['Island Map'].build_habitat(h)
