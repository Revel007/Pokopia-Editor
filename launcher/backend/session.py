"""The open save and what the page asks of it. Slow work runs in one worker thread; only the newest request counts."""
import json
import os
import threading
import traceback

import pokopia_save as ps
import scene
from gui import i18n
from gui import models3d as md
from gui.i18n import tr


class Session:
    def __init__(self, wire, save, state, romfs):
        self.wire, self.romfs = wire, romfs
        self.save = ps.SaveFolder(save)
        self.files = self.save.stage_files()
        self.prefs_path = os.path.join(state, 'launcher.json')
        self.prefs = self._read_prefs()
        self.newest = 0             # number of the scene the page wants
        self.shown = None           # (island, zone) it has or is getting
        self.job = None             # a request that waits for the worker
        self.lid_y = None           # a lid height that waits
        self.wake = threading.Condition()
        self.closing = False
        self.worker = threading.Thread(target=self._work, daemon=True)
        self.worker.start()

    # ---------------------------------------------------------------- settings of this version
    def _read_prefs(self):
        try:
            with open(self.prefs_path, encoding='utf-8') as f:
                p = json.load(f)
            return p if isinstance(p, dict) else {}
        except (OSError, ValueError):
            return {}

    def _keep(self, **new):
        self.prefs.update(new)
        try:
            with open(self.prefs_path + '.new', 'w', encoding='utf-8') as f:
                json.dump(self.prefs, f)
            os.replace(self.prefs_path + '.new', self.prefs_path)
        except OSError as e:
            print('settings not kept:', e)

    # ---------------------------------------------------------------- from the page
    def on(self, m):
        handler = getattr(self, 'on_' + str(m.get('t')), None)
        if handler is None:
            return print('unknown message:', m.get('t'))
        handler(m)

    def on_hello(self, m):
        """The page is there: its texts in the player's language, and the islands of the save."""
        areas = [{'id': n, 'name': tr(ps.name_of(ps.AREA_NAMES, n, 'Area'))} for n in self.files]
        last = self.prefs.get('area')
        self.wire.message(t='start', language=i18n.LANG, texts={s: tr(s) for s in m.get('texts', []) if isinstance(s, str)},
                          areas=areas, area=last if last in self.files else next(iter(self.files), None),
                          view=self.prefs.get('view') or {})

    def on_open(self, m):
        """{scene, area, zone, models}: send this area. The page waits until 'scene' or 'scene_failed' comes."""
        with self.wake:
            self.newest = int(m['scene'])
            self.job, self.lid_y = m, None
            self.wake.notify()

    def on_lid(self, m):
        """{scene, y}: the lid for looking inside at this height; of several in a row only the last counts."""
        with self.wake:
            if int(m['scene']) == self.newest:
                self.lid_y = int(m['y'])
                self.wake.notify()

    def on_view(self, m):
        """The page's view options, kept for the next time."""
        if isinstance(m.get('view'), dict):
            self._keep(view=m['view'])

    def close(self):
        with self.wake:
            self.closing, self.newest = True, -1
            self.wake.notify()

    # ---------------------------------------------------------------- the worker
    def _work(self):
        while True:
            with self.wake:
                while not (self.closing or self.job or self.lid_y is not None):
                    self.wake.wait()
                if self.closing:
                    return
                job, y = self.job, self.lid_y
                self.job, self.lid_y = None, None
            n = int(job['scene']) if job else self.newest
            try:
                if job:
                    self._scene(n, job)
                if y is not None and self.shown:
                    data, w, d = scene.lid(*self.shown, y)
                    self.wire.data(n, f'lid {y} {w} {d}', data)
            except scene.Stopped:
                pass
            except Exception as e:      # say it in the page; the editor goes on
                traceback.print_exc()
                if job and n == self.newest:
                    self.shown = None
                    self.wire.message(t='scene_failed', scene=n, text=tr(f'Cannot read this island:\n{e}'))

    def _check(self, n):
        if n != self.newest:
            raise scene.Stopped

    def _say(self, n, text, part):
        """How far it is, 0..1; None: not known."""
        self._check(n)
        self.wire.message(t='loading', scene=n, text=tr(text), part=part)

    def _scene(self, n, m):
        area = int(m['area'])
        isl = self.save.islands.get(area)
        if isl is None:
            import pokopia_island as pi
            self._say(n, f'Reading {ps.name_of(ps.AREA_NAMES, area, "the island")}…', None)
            isl = pi.load(self.files[area], area)
            # one island takes about 140 MB: besides the edited ones only the last one stays
            for old in [k for k, i in self.save.islands.items() if not i.edited][:-1]:
                del self.save.islands[old]
            self.save.islands[area] = isl
        zones = isl.zones
        zone = zones[m['zone']] if isinstance(m.get('zone'), int) and 0 <= m['zone'] < len(zones) else zones[0]
        self.shown = (isl, zone)
        lib, problem = self._models(n) if m.get('models', True) else (None, None)
        last = [-1]

        def step(f):
            self._check(n)
            if int(f * 20) != last[0]:
                last[0] = int(f * 20)
                self._say(n, 'Building the 3D view…', f)
        bufs, info = scene.build(isl, zone, self.save.common, area, lib, step)
        for name, data in bufs.items():
            self._check(n)
            self.wire.data(n, name, data)
        self._keep(area=area)
        self.wire.message(t='scene', scene=n, area=area, zone=zones.index(zone), problem=problem,
                          zones=[{'name': tr(z.title), 'note': tr(z.note)} for z in zones], **info)

    def _models(self, n):
        """(model library or None, what went wrong or None): built from the player's game files the first time and when they
        changed. The page waits for it."""
        import pokopia_models as pm
        romfs, problem = pm.normalize(self.romfs), None
        if romfs and (not md.built() or md.stale(romfs)):
            def progress(f, text):
                self._say(n, f'Building game models  ·  {int(f * 100)}%', f)
            try:
                pm.build(romfs, md.models_dir(), progress, lambda: n != self.newest)
                md.reset()
            except (pm.Cancelled, scene.Stopped):
                raise scene.Stopped from None
            except Exception as e:      # a full disk, a damaged file: the objects show as icons and boxes
                traceback.print_exc()
                problem = tr(f'Could not build the game models: {e}')
        if md.loaded() is None:
            self._say(n, 'Loading game models…', None)
        lib = md.library()
        if lib is None and not problem:
            problem = tr(f'Could not build the game models: {md.error() or "no game files"}')
        return lib, problem
