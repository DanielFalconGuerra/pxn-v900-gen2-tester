#!/usr/bin/python3
"""Minijuego para validar el volante PXN V900 Gen2. Lee evdev directamente."""
import os, sys, struct, time, math, random, json, fcntl
import cairo
DEV = '/dev/input/by-id/usb-LiteStar_V900GEN2-event-joystick'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'resultado.json')
EV = 'llHHi'; SZ = struct.calcsize(EV)
W, H = 1280, 720
BG, PANEL, FG, DIM = (.07,.08,.11), (.12,.14,.18), (.95,.95,.97), (.6,.64,.7)
OK, BAD, ACC = (.3,.85,.5), (.95,.4,.35), (1,.75,.2)

def btn_num(code):
    if 288 <= code < 304: return code - 288
    if code >= 704: return code - 704 + 16
    return code

def name(k):
    k = k.replace('_', ' ').replace('boton', 'botón').replace('vibracion', 'vibración')
    return k[0].upper() + k[1:]

class Wheel:
    def __init__(self):
        self.fd = None; self.ax = {}; self.eff = {}; self.retry = 0; self.open()
    def open(self):
        try: self.fd = os.open(DEV, os.O_RDWR | os.O_NONBLOCK)
        except OSError: self.fd = None; return
        self.eff = {}
        for c in (0, 2, 5):
            self.ax[c] = struct.unpack('6i', fcntl.ioctl(self.fd, 0x80184540 + c, bytes(24)))[0]
        if self.ax[0] == 0: self.ax[0] = 32768   # aun sin leer: suponer centro
        bodies = {1: (0x50, struct.pack('HH', 65535, 65535)),
                  2: (0x51, struct.pack('HHhhHHHHH', 0x5a, 40, 26000, 0, 0, 0, 0, 0, 0)),
                  3: (0x52, struct.pack('hHHHH', 26000, 0, 0, 0, 0))}
        for n, (typ, body) in bodies.items():
            b = bytearray(48); struct.pack_into('HhHHHHH', b, 0, typ, -1, 0x4000, 0, 0, 700, 0)
            b[16:16+len(body)] = body
            try: fcntl.ioctl(self.fd, 0x40304580, b); self.eff[n] = struct.unpack_from('h', b, 2)[0]
            except OSError: pass
    def lost(self):
        try: os.close(self.fd)
        except OSError: pass
        self.fd = None
    def poll(self):
        """Devuelve [(tipo, codigo, valor)]"""
        if self.fd is None:
            if time.time() > self.retry: self.retry = time.time() + 1; self.open()
            return []
        out = []
        while True:
            try: d = os.read(self.fd, SZ * 64)
            except BlockingIOError: break
            except OSError: self.lost(); break
            if not d: break
            for i in range(0, len(d), SZ):
                _, _, t, c, v = struct.unpack(EV, d[i:i+SZ])
                if t == 3: self.ax[c] = v
                if t in (1, 3): out.append((t, c, v))
        return out
    def rumble(self, n):
        if self.fd is None or n not in self.eff: return False
        try: os.write(self.fd, struct.pack(EV, 0, 0, 0x15, self.eff[n], 1)); return True
        except OSError: return False

STEPS = [('volante', 'Gira el volante a tope a la IZQUIERDA y luego a la DERECHA'),
         ('acelerador', 'Pisa DESPACIO el ACELERADOR a fondo y suéltalo'),
         ('freno', 'Pisa DESPACIO el FRENO a fondo y suéltalo'),
         ('leva_subir', 'Pulsa la leva DERECHA (subir marcha)'),
         ('leva_bajar', 'Pulsa la leva IZQUIERDA (bajar marcha)'),
         ('cruceta', 'Pulsa la cruceta en las CUATRO direcciones'),
         ('boton_A', 'Pulsa el botón A'), ('boton_B', 'Pulsa el botón B'),
         ('boton_X', 'Pulsa el botón X'), ('boton_Y', 'Pulsa el botón Y'),
         ('vibracion_1', '¿Notas la vibración 1?'), ('vibracion_2', '¿Notas la vibración 2?'),
         ('vibracion_3', '¿Notas la vibración 3?')]
VMAX = [0, 80, 135, 190, 245, 300]; ACCEL = [0, 110, 85, 65, 52, 42]

class Game:
    def __init__(self, dev):
        self.dev = dev; self.restart()
    def restart(self):
        self.res = {}; self.map = {}; self.step = 0; self.phase = 'test'; self.msg = ''; self.begin()
    # ---- comprobacion guiada
    def begin(self):
        self.lo = self.hi = self.dev.ax.get(0, 32768); self.ped = {}; self.dirs = set(); self.t0 = time.time()
        if self.step >= len(STEPS): self.start_race(); return
        k = STEPS[self.step][0]
        if k.startswith('vibracion'): self.vib()
    def vib(self):
        if not self.dev.rumble(int(STEPS[self.step][0][-1])): self.msg = 'No se pudo enviar esta vibración'
    def done(self, ok, detail):
        self.res[STEPS[self.step][0]] = {'ok': ok, 'detalle': detail}; self.msg = ''
        self.save(); self.step += 1; self.begin()
    def save(self):
        try:
            with open(OUT, 'w') as f:
                json.dump({'fecha': time.strftime('%F %T'), 'resultado': self.res, 'asignacion': self.map}, f, indent=1, ensure_ascii=False)
        except OSError as e: self.msg = f'No se pudo guardar: {e}'
    def test_event(self, t, c, v):
        k = STEPS[self.step][0]
        if k == 'volante' and (t, c) == (3, 0):
            self.lo = min(self.lo, v); self.hi = max(self.hi, v)
            if self.lo < 3000 and self.hi > 62500: self.done(True, f'{self.lo}–{self.hi}')
        elif k in ('acelerador', 'freno') and t == 3 and c not in (0, 16, 17):
            if c in self.map.values(): self.msg = 'Ese es el acelerador: pisa el otro pedal'; return
            p = self.ped.setdefault(c, {'mid': set(), 'top': False})
            if not p['top'] and 6500 < v < 59000: p['mid'].add(v // 3000)
            if v >= 59000: p['top'] = True
            if p['top'] and v < 2000:
                g = len(p['mid']) >= 3; self.map[k] = c
                self.done(True, f'eje {c}, ' + ('gradual' if g else 'salta de golpe'))
        elif k.startswith('leva') and t == 1 and v == 1:
            if c in self.map.values(): self.msg = f'El botón {btn_num(c)} ya es la otra leva'; return
            self.map[k] = c; self.done(True, f'botón {btn_num(c)}')
        elif k == 'cruceta' and t == 3 and c in (16, 17) and v:
            self.dirs.add((c, v))
            if len(self.dirs) == 4: self.done(True, '4 direcciones')
        elif k.startswith('boton') and t == 1 and v == 1:
            if c in self.map.values(): self.msg = f'El botón {btn_num(c)} ya está asignado'; return
            self.map[k] = c; self.done(True, f'botón {btn_num(c)}')
        elif k.startswith('vibracion') and t == 1 and v == 1 and time.time() - self.t0 > .4:
            if c == self.map.get('boton_A'): self.done(True, 'notada')
            elif c == self.map.get('boton_B'): self.done(False, 'no notada')
    def key(self, k):
        if k == 'r': self.restart(); return
        if k == 'c': self.quick(); return
        if self.phase == 'test':
            s = STEPS[self.step][0]
            if s.startswith('vibracion'):
                if k == 's': self.done(True, 'notada')
                elif k == 'n': self.done(False, 'no notada')
                elif k == 'v': self.vib()
            elif k == 'space': self.done(False, 'sin respuesta')
        elif self.phase == 'end' and k == 'Return': self.start_race()
    def quick(self):
        try:
            with open(OUT) as f: o = json.load(f)
            m = o['asignacion']; m['acelerador'], m['freno'], m['leva_subir'], m['leva_bajar']
        except (OSError, ValueError, KeyError): self.msg = 'Completa antes la comprobación'; return
        self.map, self.res, self.msg = m, o['resultado'], ''; self.start_race()
    # ---- carrera
    def start_race(self):
        self.phase = 'race'; self.x = 0; self.v = 0; self.d = 0; self.gear = 1; self.left = 60
        self.coins = self.hits = 0; self.crash = 0; self.sens = getattr(self, 'sens', 2.5); self.offt = 0
        r = random.Random(); self.items = []; p = 900
        while p < 100000:
            self.items.append([p, r.choice([-130, 0, 130]), 'coin' if r.random() < .65 else 'cone']); p += r.randint(300, 560)
    def center(self, d):
        return min(1, d / 800) * (180 * math.sin(d / 1400) + 90 * math.sin(d / 600))
    def pedal(self, k):
        c = self.map.get(k); return max(0, min(1, self.dev.ax.get(c, 0) / 65535)) if c is not None else 0
    def steer(self):
        return max(-1, min(1, (self.dev.ax.get(0, 32768) - 32768) / 32768 * getattr(self, 'sens', 2.5)))
    def race_event(self, t, c, v):
        if t == 1 and v == 1:
            if c == self.map.get('leva_subir'): self.gear = min(5, self.gear + 1)
            elif c == self.map.get('leva_bajar'): self.gear = max(1, self.gear - 1)
        elif (t, c) == (3, 17) and v: self.sens = max(1, min(6, self.sens - v * .5))
    def tick(self, dt):
        for e in self.dev.poll():
            if self.phase == 'test': self.test_event(*e)
            elif self.phase == 'race': self.race_event(*e)
            elif self.phase == 'end' and e[0] == 1 and e[2] == 1 and e[1] == self.map.get('boton_A'): self.start_race()
        if self.phase != 'race' or self.dev.fd is None: return
        g = self.gear; self.left -= dt; self.crash = max(0, self.crash - dt)
        gas, brk = self.pedal('acelerador'), self.pedal('freno')
        if self.v < VMAX[g]:
            low = min(1, .25 + self.v / max(1, VMAX[g - 1])) if g > 1 else 1
            self.v = min(VMAX[g], self.v + gas * ACCEL[g] * low * dt)
        else: self.v -= 50 * dt
        self.v -= (brk * 130 + (1 - gas) * 10) * dt
        off = abs(self.x - self.center(self.d)) > 200
        if off:
            if self.v > 110: self.v -= 120 * dt
            self.offt -= dt
            if self.offt <= 0 and self.v > 5: self.dev.rumble(2); self.offt = .7
        self.v = max(0, self.v)
        self.d += self.v * 5 * dt
        self.x = max(-420, min(420, self.x + self.steer() * self.v * 2.2 * dt))
        rest = []
        for it in self.items:
            if abs(it[0] - self.d) < 48 and abs(self.x - self.center(it[0]) - it[1]) < 46:
                if it[2] == 'coin': self.coins += 1
                else: self.hits += 1; self.v *= .35; self.crash = .4; self.dev.rumble(1)
            elif it[0] > self.d - 300: rest.append(it)
        self.items = rest
        if self.left <= 0:
            self.phase = 'end'; self.res['carrera'] = {'ok': True, 'detalle': f'{self.coins} monedas, {self.hits} choques, {self.d/5/3.6:.0f} m'}; self.save()
    # ---- dibujo
    def text(self, cr, s, x, y, size=20, col=FG, bold=False, center=False):
        cr.select_font_face('Sans', 0, 1 if bold else 0); cr.set_font_size(size); cr.set_source_rgb(*col)
        if center: x -= cr.text_extents(s).x_advance / 2
        cr.move_to(x, y); cr.show_text(s); cr.new_path()
    def bar(self, cr, x, y, w, frac, col, label):
        self.text(cr, label, x, y - 8, 15, DIM)
        cr.set_source_rgb(.22,.25,.3); cr.rectangle(x, y, w, 14); cr.fill()
        cr.set_source_rgb(*col); cr.rectangle(x, y, w * frac, 14); cr.fill()
    def mark(self, cr, x, y, col, kind):
        cr.set_source_rgb(*col); cr.set_line_width(3)
        if kind == 'ok': pts = [[(-6, 0), (-2, 5), (7, -6)]]
        elif kind == 'bad': pts = [[(-5, -5), (5, 5)], [(-5, 5), (5, -5)]]
        else: cr.arc(x, y, 5 if kind else 2, 0, 2 * math.pi); cr.fill(); return
        for l in pts:
            cr.move_to(x + l[0][0], y + l[0][1])
            for a, b in l[1:]: cr.line_to(x + a, y + b)
            cr.stroke()
    def panel(self, cr):
        cr.set_source_rgb(*PANEL); cr.rectangle(900, 0, 380, H); cr.fill()
        self.text(cr, 'Controles', 925, 42, 22, FG, True)
        y = 76
        for i, (k, _) in enumerate(STEPS):
            r = self.res.get(k); cur = self.phase == 'test' and i == self.step
            col = OK if r and r['ok'] else BAD if r else ACC if cur else DIM
            self.mark(cr, 932, y - 6, col, 'ok' if r and r['ok'] else 'bad' if r else 'cur' if cur else '')
            self.text(cr, name(k), 950, y, 16, FG if r or cur else DIM, cur)
            if r: self.text(cr, r['detalle'], 1080, y, 14, col)
            y += 29
        st = (self.dev.ax.get(0, 32768)) / 65535
        self.text(cr, 'Volante', 925, 492, 15, DIM)
        cr.set_source_rgb(.22,.25,.3); cr.rectangle(925, 500, 330, 14); cr.fill()
        cr.set_source_rgb(*ACC); cr.rectangle(925 + 330 * st - 4, 496, 8, 22); cr.fill()
        gk, bk = self.map.get('acelerador', 2), self.map.get('freno', 5)
        val = lambda c: max(0, min(1, self.dev.ax.get(c, 0) / 65535))
        self.bar(cr, 925, 552, 330, val(gk), OK, 'Acelerador' if 'acelerador' in self.map else f'Pedal (eje {gk})')
        self.bar(cr, 925, 602, 330, val(bk), BAD, 'Freno' if 'freno' in self.map else f'Pedal (eje {bk})')
        self.text(cr, 'C: carrera   R: comprobar todo   F11: pantalla   Esc: salir', 925, 690, 13, DIM)
    def draw_test(self, cr):
        k, txt = STEPS[self.step]
        self.text(cr, f'Paso {self.step+1} de {len(STEPS)}', 450, 170, 20, DIM, center=True)
        self.text(cr, txt, 450, 225, 26, FG, True, True)
        cr.save(); cr.translate(450, 410); cr.rotate((self.dev.ax.get(0, 32768) - 32768) / 32768 * math.pi * .75)
        cr.set_source_rgb(*ACC); cr.set_line_width(20); cr.arc(0, 0, 110, 0, 2 * math.pi); cr.stroke()
        cr.set_line_width(16)
        for a in (0, math.pi, math.pi / 2): cr.move_to(0, 0); cr.line_to(105 * math.cos(a), 105 * math.sin(a)); cr.stroke()
        cr.set_source_rgb(*FG); cr.arc(0, 0, 26, 0, 2 * math.pi); cr.fill(); cr.restore()
        hint = 'S o botón A: sí     N o botón B: no     V: repetir' if k.startswith('vib') else 'Sin prisa. Si no responde, pulsa ESPACIO para saltarlo'
        self.text(cr, hint, 450, 600, 18, DIM, center=True)
        if self.msg: self.text(cr, self.msg, 450, 640, 18, ACC, center=True)
    def draw_race(self, cr):
        cr.save(); cr.rectangle(0, 0, 900, H); cr.clip()
        cr.set_source_rgb(.16,.36,.2); cr.paint()
        cy = 610; X = lambda wx: 450 + wx - self.x * .6; Y = lambda d: cy - (d - self.d) * .6
        ds = [self.d - 200 + i * 25 for i in range(52)]
        def strip(o1, o2, col):
            cr.set_source_rgb(*col)
            for i, d in enumerate(ds): (cr.line_to if i else cr.move_to)(X(self.center(d) + o1), Y(d))
            for d in reversed(ds): cr.line_to(X(self.center(d) + o2), Y(d))
            cr.close_path(); cr.fill()
        strip(-215, 215, (.9,.9,.9)); strip(-203, 203, (.24,.25,.29))
        cr.set_source_rgb(.8,.8,.8); cr.set_line_width(5)
        s = math.floor((self.d - 200) / 90) * 90
        for i in range(15):
            d = s + i * 90
            for o in (-67, 67): cr.move_to(X(self.center(d) + o), Y(d)); cr.line_to(X(self.center(d + 40) + o), Y(d + 40)); cr.stroke()
        for d, o, kind in self.items:
            if not self.d - 200 < d < self.d + 1100: continue
            x, y = X(self.center(d) + o), Y(d)
            if kind == 'coin':
                cr.set_source_rgb(*ACC); cr.arc(x, y, 17, 0, 2 * math.pi); cr.fill()
                cr.set_source_rgb(.75,.5,.05); cr.set_line_width(3); cr.arc(x, y, 11, 0, 2 * math.pi); cr.stroke()
            else:
                cr.set_source_rgb(.95,.4,.15); cr.move_to(x, y - 26); cr.line_to(x + 21, y + 18); cr.line_to(x - 21, y + 18); cr.close_path(); cr.fill()
                cr.set_source_rgb(1,1,1); cr.rectangle(x - 10, y - 4, 20, 7); cr.fill()
        cr.save(); cr.translate(X(self.x), cy); cr.rotate(self.steer() * .35)
        cr.set_source_rgb(.05,.05,.06)
        for a, b in ((-31, -34), (21, -34), (-31, 16), (21, 16)): cr.rectangle(a, b, 10, 22); cr.fill()
        cr.set_source_rgb(*(BAD if self.crash else (.25,.55,.98))); cr.rectangle(-25, -46, 50, 92); cr.fill()
        cr.set_source_rgb(.1,.15,.25); cr.rectangle(-19, -20, 38, 18); cr.fill(); cr.rectangle(-19, 22, 38, 11); cr.fill(); cr.restore()
        cr.set_source_rgba(.05,.06,.08,.82); cr.rectangle(0, 0, 900, 64); cr.fill()
        for i, s in enumerate((f'{self.v:.0f} km/h', f'Marcha {self.gear}', f'Monedas {self.coins}', f'Choques {self.hits}', f'{max(0, self.left):.0f} s')):
            self.text(cr, s, 25 + i * 180, 42, 24, FG, True)
        if self.v >= VMAX[self.gear] - 2 and self.gear < 5: self.text(cr, '¡Sube de marcha!', 450, 105, 26, ACC, True, True)
        elif self.v < 1: self.text(cr, 'Pisa el acelerador', 450, 105, 26, ACC, True, True)
        self.text(cr, f'Cruceta arriba/abajo: sensibilidad {self.sens:.1f}', 20, 705, 15, FG); cr.restore()
    def draw(self, cr):
        cr.set_source_rgb(*BG); cr.paint()
        if self.phase == 'race': self.draw_race(cr)
        elif self.phase == 'test': self.draw_test(cr)
        else:
            bad = [name(k) for k, r in self.res.items() if not r['ok']]
            self.text(cr, 'Carrera terminada', 450, 250, 38, FG, True, True)
            self.text(cr, self.res['carrera']['detalle'], 450, 305, 24, ACC, center=True)
            self.text(cr, 'Todos los controles funcionan' if not bad else 'Sin confirmar:', 450, 375, 22, BAD if bad else OK, True, True)
            for i in range(0, len(bad), 4): self.text(cr, ', '.join(bad[i:i+4]), 450, 410 + i * 7, 18, FG, center=True)
            self.text(cr, 'Intro o botón A: otra carrera', 450, 540, 18, DIM, center=True)
        self.panel(cr)
        if self.dev.fd is None:
            cr.set_source_rgba(0, 0, 0, .8); cr.paint()
            self.text(cr, 'Conecta el volante', W / 2, H / 2, 36, ACC, True, True)

def main():
    import gi
    gi.require_version('Gtk', '3.0'); gi.require_foreign('cairo')
    from gi.repository import Gtk, Gdk, GLib
    g = Game(Wheel()); win = Gtk.Window(title='Prueba de volante'); win.set_default_size(W, H)
    da = Gtk.DrawingArea(); win.add(da); st = {'t': time.monotonic(), 'full': False}
    def draw(w, cr):
        a, b = w.get_allocated_width(), w.get_allocated_height(); s = min(a / W, b / H)
        cr.set_source_rgb(*BG); cr.paint(); cr.translate((a - W * s) / 2, (b - H * s) / 2); cr.scale(s, s)
        cr.rectangle(0, 0, W, H); cr.clip(); g.draw(cr)
    def tick():
        n = time.monotonic(); g.tick(min(.05, n - st['t'])); st['t'] = n; da.queue_draw(); return True
    def key(w, e):
        k = Gdk.keyval_name(e.keyval)
        if k == 'Escape': Gtk.main_quit()
        elif k == 'F11': st['full'] = not st['full']; (win.fullscreen if st['full'] else win.unfullscreen)()
        else: g.key('Return' if k == 'KP_Enter' else k if len(k) > 1 else k.lower())
        return True
    da.connect('draw', draw); win.connect('key-press-event', key); win.connect('destroy', Gtk.main_quit)
    GLib.timeout_add(16, tick); win.show_all(); Gtk.main()

if __name__ == '__main__': main()
