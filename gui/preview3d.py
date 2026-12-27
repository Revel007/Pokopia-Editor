"""Small 3D scenes outside the island: a blueprint (gui/bpclean.py) or one item (the Items tool of the Island Map).

The scenes themselves are in gui/sandbox.py; the 3D view (gui/view3d.py) shows them like an island.
ItemPreview is the box in the Items tool: the item picked, in the colours picked, turned by dragging. It draws off
screen and paints the picture, so the window around it stays a normal one (a live 3D view would change how Qt puts the
whole window together, on the 2D map too).
"""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

import pokopia_island as pi
from gui import theme as T
from gui.sandbox import item_scene


def shade(name, k=1.0):
    c = QColor(T.P[name])
    return tuple(min(255, int(v * k)) for v in (c.red(), c.green(), c.blue()))


class ItemRenderer:
    """Pictures of single items as game models, drawn by a 3D view in a window that never comes on screen. (Without any
    window Qt makes a new graphics device for each picture and loses the models put on the old one, Qt 6.12.)"""

    def __init__(self):
        from gui.view3d import View3D
        self.win = QWidget(None, Qt.Tool)
        self.win.setAttribute(Qt.WA_DontShowOnScreen)
        self.win.setAttribute(Qt.WA_ShowWithoutActivating)
        self.win.setAttribute(Qt.WA_QuitOnClose, False)
        v = self.view = View3D(self.win)
        v.setMinimumSize(1, 1)
        v.intro, v.studio, v.shadow_size = False, QColor(0, 0, 0, 0), 1024
        v.animate, v.cam.closest = False, 0.5
        v.lib_source = lambda: self.lib
        self.lib, self._full, self._item = None, None, None
        self.error = None

    def has(self, item, library):
        return library is not None and item in library.items

    def render(self, library, var, extra, yaw, pitch, w, h, plate=True):
        """QImage w x h (device pixels) of an object of variation var, or None (no model, no 3D graphics)."""
        item = pi.part_size(var)[0]
        if self.error or not self.has(item, library):
            return None
        from gui import mesh3d as m3
        v = self.view
        if self._full is not library or self._item != item:
            self.lib, self._full, self._item = library.subset([item]), library, item
            v.models_changed()
        sb = item_scene(var, extra, self.lib.models[self.lib.items[item][0]][0], shade('tilehi'), shade('line2'), plate)
        v.isl = None
        v.set_island_now(sb, m3.object_meshes(sb, sb.zones[0], 1 << 30, self.lib))
        r = v.devicePixelRatioF()
        size = QSize(max(1, round(w / r)), max(1, round(h / r)))
        if self.win.size() != size or not self.win.isVisible():
            self.win.resize(size)
            v.setGeometry(0, 0, size.width(), size.height())
            self.win.show()
        v.fit(now=True)
        v.cam.set_goal(yaw=yaw, pitch=pitch, dist=v.cam.dist * 0.88, now=True)
        img = v.grabFramebuffer()
        if v._lib is not self.lib and not v.error:
            img = v.grabFramebuffer()           # the first frame put the model on the graphics card
        if v.error or img.isNull() or v._res is None:
            self.error = v.error or 'no 3D graphics'
            return None
        img.reinterpretAsFormat(QImage.Format_RGBA8888_Premultiplied)
        return img


_RENDERER = None


def renderer():
    """The shared ItemRenderer, or None when this computer cannot draw 3D."""
    global _RENDERER
    if _RENDERER is None:
        try:
            _RENDERER = ItemRenderer()
        except Exception as ex:                 # no 3D graphics: the picture falls back to the item's icon
            _RENDERER = ex
    return _RENDERER if isinstance(_RENDERER, ItemRenderer) else None


def close():
    """Let go of the hidden view before the window's own graphics go (called when the editor closes)."""
    global _RENDERER
    if isinstance(_RENDERER, ItemRenderer):
        _RENDERER.win.close()
        _RENDERER.win.deleteLater()
    _RENDERER = None


class ItemPreview(QWidget):
    """The picked item in 3D, in its colours. Drag to turn it, double-click for the front again."""
    YAW, PITCH = 0.42, 0.36

    def __init__(self, assets, height=158):
        super().__init__()
        self.assets = assets
        self.var, self.extra = None, 0
        self.yaw, self.pitch, self._from = self.YAW, self.PITCH, None
        self._img, self._key, self.note = None, None, ''
        self.setFixedHeight(height)
        self.setCursor(Qt.OpenHandCursor)
        self.setToolTip('Drag: turn it  ·  Double-click: from the front')
        self._timer = QTimer(self, singleShot=True, interval=0, timeout=self.update)

    def set_object(self, var, extra=0):
        if var != self.var:
            self.yaw, self.pitch = self.YAW, self.PITCH
        if (var, extra) != (self.var, self.extra):
            self.var, self.extra = var, extra
            self.update()

    def refresh(self):
        """The game models were loaded or built: draw again."""
        self._key = None
        self.update()

    def picture(self):
        from gui import models3d as md
        lib = md.loaded()
        r = self.devicePixelRatioF()
        key = (self.var, self.extra, round(self.yaw, 3), round(self.pitch, 3), self.width(), self.height(), r,
               id(lib), T.NAME)
        if key != self._key:
            self._key, self._img = key, None
            ren = renderer() if lib is not None and self.var else None
            if ren is not None:
                self._img = ren.render(lib, self.var, self.extra, self.yaw, self.pitch,
                                       round(self.width() * r), round(self.height() * r))
        return self._img

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        box = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(box, 10, 10)
        p.fillPath(path, QColor(T.P['tile']))
        img = self.picture() if self.var else None
        if img is not None:
            p.setClipPath(path)
            p.drawImage(QRectF(self.rect()), img)
            p.setClipping(False)
        elif self.var:
            # no model for it (or no game files yet): the item's picture, with its first colour beside it
            pm = self.assets.item(pi.part_size(self.var)[0], 84)
            if pm is not None:
                sz = pm.deviceIndependentSize()
                p.drawPixmap(QPointF(box.center().x() - sz.width() / 2, box.center().y() - sz.height() / 2), pm)
            dots = [pi.PAINT_COLORS[v][1] for v in pi.unpack_paint(self.extra) if v in pi.PAINT_COLORS]
            for k, c in enumerate(dots):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(c))
                p.drawEllipse(QRectF(box.right() - 26 - 20 * k, box.top() + 10, 14, 14))
        if self.note:
            p.setPen(QColor(T.P['muted']))
            p.setFont(T.font(8))
            p.drawText(box.adjusted(8, 0, -8, -5), Qt.AlignHCenter | Qt.AlignBottom, self.note)
        p.setPen(QColor(T.P['line']))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.end()

    def mousePressEvent(self, e):
        if e.button() in (Qt.LeftButton, Qt.MiddleButton):
            self._from = (e.position(), self.yaw, self.pitch)
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self._from:
            d = e.position() - self._from[0]
            self.yaw = self._from[1] - d.x() * 0.012
            self.pitch = max(-0.15, min(1.45, self._from[2] + d.y() * 0.009))
            self._timer.start()

    def mouseReleaseEvent(self, e):
        self._from = None
        self.setCursor(Qt.OpenHandCursor)

    def mouseDoubleClickEvent(self, e):
        self.yaw, self.pitch = self.YAW, self.PITCH
        self.update()
