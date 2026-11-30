# -*- coding: utf-8 -*-
"""O widget no modo Caça de MVPs (o usuário, 2026-11-28: "No modo Caça de MVPs o widget muda para aparecer o minimapa.
Informações poderiam ficar em cima e em baixo do mapa, além do que o jogador definiu como destaque. O minimapa pode ter
duas formas de visualização 1) Normal e 2) Apenas onde é possível andar"). No teste62: o widget fica do tamanho que
estava (o mapa cabe nas linhas dele), o mapa escuro (o que já foi olhado escurece, sem as cores de calor: o usuário,
"Acho que escuro fica mais bonito") e a aba Spawn, com os MVPs mortos e quando renascem.

O mapa é uma imagem só (Tk): o minimapa do jogo no tamanho da tela, em LEVELS versões (três tons de olhado e o normal),
feitas num fio à parte; a imagem mostrada é composta copiando, da versão do nível dele, cada bloco da grade que mudou de
nível (o Tk copia retângulos em C). Por cima, itens do canvas: o quadrado que a gravação vê, quem grava, o MVP (na
tela, no Espelho ou onde sumiu), o túmulo e as zonas mais prováveis numeradas. O clique no mapa copia o /navi daquele
ponto (no jogo, Ctrl+V no chat mostra o caminho)."""
import threading
import time
import tkinter as tk

import hunt
from fmt import dur
from i18n import _

LEVELS = 4
PLAIN = 3                              # 0, 1, 2: olhado agora há pouco, há um tempo, há mais tempo; 3: normal
BURN_F = (0.30, 0.45, 0.62)            # o minimapa do jogo, em cinza, escurecido nos três tons do olhado
BURN_MIX = (0.30, 0.52, 0.74)          # "Só andável": do tom da parede ao do andável
WALK_RGB = (0x3b, 0x41, 0x4d)          # "Só onde dá para andar": o andável
WALL_RGB = (0x12, 0x14, 0x19)          # ...e o resto
FLOOR_RGB = (0x9a, 0x9e, 0xa6)         # Normal, minimapa cinza de caverna (hunt.MapData.gray_tones): o andável claro
WALL_HINT = (0x2a, 0x2e, 0x36)         # ...e o que o jogo pinta de chão fora do andável, um tom acima da parede
AGES = (180.0, 600.0, 1800.0)          # s: até aqui o olhado fica em cada tom (o que teleporta sozinho: × τ/120)
BOTTOM_H = 38                          # as duas linhas embaixo do mapa (sem escala)
SPAWN_ROW_H = 24                       # cada MVP na aba Spawn: o nome e a contagem (sem escala)
SPAWN_OPEN_H = 100                     # ...aberta: o desenho do MVP, as propriedades, as informações e as ações
SPAWN_SPRITE = 50                      # o desenho do MVP na faixa aberta (o usuário, teste63: "Adicione um pequeno
                                       # sprite do mvp e algumas informações como tamanho, raça e propriedade")
FAV_COLOR = "#fbbf24"                  # o dourado dos favoritos (como a estrela dos Drops)
ZONE_COLOR = "#facc15"
STATUS_COLORS = {"live": "#ef4444", "lost": "#fb923c", "search": None, "dead": "#9ca3af", "respawn": "#4ade80"}
SPAWN_COLORS = {"window": "#4ade80", "wait": "#f59e0b", "maybe": "#f59e0b", "unknown": None, "up": "#86efac",
                "alive": None}
SRC_TEXT = {"kill": "na tela", "tomb": "túmulo", "mirror": "Espelho"}


def tint(rgb, level, walk, walk_view):
    """A cor do ponto em cada nível: o que já foi olhado fica escuro; o que não é andável fica como estava."""
    r, g, b = rgb
    if not walk or level >= PLAIN:
        return "#%02x%02x%02x" % (r, g, b)
    if walk_view:
        f = BURN_MIX[level]
        wr, wg, wb = WALL_RGB
        return "#%02x%02x%02x" % (int(wr + (r - wr) * f), int(wg + (g - wg) * f), int(wb + (b - wb) * f))
    gray = (r * 30 + g * 59 + b * 11) // 100
    v = int(gray * BURN_F[level])
    return "#%02x%02x%02x" % (v, v, min(255, v + 6))


def gray_tone(rgb, walk, tones, flat):
    """Um cinza do minimapa de caverna, com o claro e o escuro trocados (o jogo desenha o chão quase preto, e o
    escurecer do olhado não aparecia: o usuário, teste65, "O mapa do rsx não está marcando"). O andável fica claro; o
    resto, escuro, e o que o jogo pinta de chão fora do andável fica um tom acima (num minimapa liso, parede)."""
    if walk:
        return FLOOR_RGB
    fl, wl = tones
    v = hunt.gray_lum(rgb)
    if flat or v < fl - 12 or abs(v - wl) < abs(v - fl):
        return WALL_RGB
    return WALL_HINT


class MapImage:
    """O minimapa no tamanho da tela em LEVELS versões (feitas num fio) e a imagem composta."""

    def __init__(self, md, size, view):
        self.md, self.size, self.view = md, size, view
        self.rows = None
        self.variants = []
        self.image = None
        self.levels = None
        self.failed = False
        self._thread = threading.Thread(target=self._build, daemon=True)
        self._thread.start()

    def key(self):
        return self.md.name, self.size, self.view

    def _build(self):
        try:
            md, D = self.md, self.size
            use_px = self.view != "walk" and md.px is not None and md.bw > 0 and md.bh > 0
            flat = md.flat_floor() if use_px else None       # minimapa liso: as paredes do .gat por cima (Osíris)
            gray = md.gray_tones() if use_px else None       # caverna: o chão escuro do jogo vira claro (o RSX-0806)
            cache = {}
            out = [[] for _i in range(LEVELS)]
            xs = [(px * md.w) // D for px in range(D)]
            sxs = [(px * md.bw) // D for px in range(D)] if use_px else None
            for py in range(D):
                y = md.h - 1 - (py * md.h) // D
                wrow = md.walk[y * md.w:(y + 1) * md.w]
                prow = None
                if use_px:
                    sy = (py * md.bh) // D
                    prow = md.px[sy * md.bw:(sy + 1) * md.bw]
                lines = [[] for _i in range(LEVELS)]
                for i in range(D):
                    walk = wrow[xs[i]]
                    if prow is not None:
                        p = prow[sxs[i]]
                        rgb = tuple(p[:3]) if p[3] else WALL_RGB
                        if not p[3]:
                            pass
                        elif gray is not None and max(rgb) - min(rgb) <= hunt.GRAY_SPREAD:
                            rgb = gray_tone(rgb, walk, gray, flat is not None and rgb == flat)
                        elif flat is not None and not walk and rgb == flat:
                            rgb = WALL_RGB
                    else:
                        rgb = WALK_RGB if walk else WALL_RGB
                    key = (rgb, walk)
                    cols = cache.get(key)
                    if cols is None:
                        cols = cache[key] = [tint(rgb, lv, walk, not use_px) for lv in range(LEVELS)]
                    for lv in range(LEVELS):
                        lines[lv].append(cols[lv])
                for lv in range(LEVELS):
                    out[lv].append("{" + " ".join(lines[lv]) + "}")
            self.rows = out
        except Exception:  # noqa: BLE001 - sem a imagem, o widget diz que o mapa não abriu
            self.failed = True

    def ready(self, master):
        """Cria as imagens do Tk aos poucos (uma por chamada: cada uma leva uns 50 ms); True com a composta pronta."""
        if self.image is not None:
            return True
        if self.rows is None:
            return False
        if len(self.variants) < LEVELS:
            img = tk.PhotoImage(master=master, width=self.size, height=self.size)
            img.put(" ".join(self.rows[len(self.variants)]))
            self.variants.append(img)
            return False
        self.image = tk.PhotoImage(master=master, width=self.size, height=self.size)
        self.image.tk.call(str(self.image), "copy", str(self.variants[PLAIN]))
        self.rows = None
        return True

    def update(self, h, levels):
        """Copia, da versão do nível, cada bloco que mudou de nível."""
        if self.image is None:
            return
        D, md, k, gw = self.size, self.md, h.k, h.gw
        if self.levels is None or len(self.levels) != len(levels):
            self.levels = [PLAIN] * len(levels)
        call, img = self.image.tk.call, str(self.image)
        names = [str(v) for v in self.variants]
        for b, lv in enumerate(levels):
            if lv == self.levels[b]:
                continue
            self.levels[b] = lv
            bx, by = b % gw, b // gw
            x0, x1 = (bx * k * D) // md.w, min(D, ((bx + 1) * k * D) // md.w)
            y1, y0 = D - (by * k * D) // md.h, max(0, D - ((by + 1) * k * D) // md.h)
            if x1 > x0 and y1 > y0:
                call(img, "copy", names[lv], "-from", x0, y0, x1, y1, "-to", x0, y0)


def block_levels(h, now):
    """O tom de cada bloco: há quanto tempo a tela passou por ele sem o MVP (o que teleporta sozinho volta mais
    rápido). Morto, nada escurece."""
    n = len(h.wf)
    out = [PLAIN] * n
    if h.dead is not None:
        return out
    scale = hunt.tele_tau(h.tele) / 120.0 if h.tele is not None else 1.0
    ages = [a * scale for a in AGES]
    seen, wf = h.seen, h.wf
    for b in range(n):
        s = seen[b]
        if s is None or not wf[b]:
            continue
        age = now - s
        for lv, lim in enumerate(ages):
            if age < lim:
                out[b] = lv
                break
    return out


# ------------------------------------------------------------------ o estado da tela (no widget)

class View:
    """O que o widget guarda da caça: a sessão (hunt.Session), a imagem do mapa, as chances da última conta e onde o
    mouse está no mapa."""

    def __init__(self, cfg):
        self.sess = hunt.Session(cfg)
        self.img = None
        self.probs = None
        self.zones = []
        self.calc_at = 0.0
        self.step_at = 0.0
        self.now = None               # a hora (s) da gravação na última conta
        self.hover = None             # (x, y) da célula sob o mouse
        self.map_box = None           # (x0, y0, lado) do mapa no canvas
        self.flash = None             # (texto, quando) mostrado embaixo do mapa
        self.tick_at = 0.0            # o último segundo da contagem regressiva desenhado
        self.spawn_first = 0          # a primeira linha mostrada da aba Spawn (a rodinha rola)
        self.spawn_open = None        # a faixa aberta da aba Spawn (o clique abre e fecha)
        self.spawn_view = (0, 0, 0)   # (primeira, mostradas, total) no último desenho
        self.sprite_wait = None       # o desenho da faixa aberta que ainda está sendo feito

    def image_for(self, md, size, view, resizing=False):
        """A imagem do mapa no tamanho `size`; arrastando o canto do widget, a que já existe (a nova sai quando ele
        para: refazer a cada passo do arraste era o que deixava o redimensionar lento)."""
        if self.img is None or self.img.key() != (md.name, size, view):
            if resizing and self.img is not None and self.img.md is md and self.img.view == view:
                return self.img
            self.img = MapImage(md, size, view)
        return self.img


def tick(app, c, now_wall):
    """No laço do widget: lê a gravação (a cada 0,5 s), toca os sons dos acontecimentos e refaz as chances (a cada
    1 s). True se a tela precisa redesenhar."""
    v = app.hunt_view
    if v is None:
        return False
    dirty = False
    if hunt.settings(app.cfg)["panel"] == "spawn" and now_wall - v.tick_at >= 1.0:
        v.tick_at = now_wall
        dirty = True                                       # a contagem regressiva da aba Spawn anda a cada segundo
    if c is None:
        return dirty
    if now_wall - v.step_at >= 0.5 or not v.sess.caught_up():
        v.step_at = now_wall
        try:
            events = v.sess.step(c)
        except Exception:  # noqa: BLE001 - a caça é um extra: um erro nela não derruba o widget
            app.log_error(*__import__("sys").exc_info())
            events = []
        # só o que acabou de acontecer toca, um som de cada acontecimento por leitura (o que a leitura alcança atrasada
        # fica quieto: ligar a caça no meio da gravação não dispara os alarmes de antes)
        fresh = v.sess.base + c.now / 1000.0 - hunt.EVENT_FRESH_S if v.sess.base is not None else None
        played = set()
        for ta, ev, _mob in events:
            vc = hunt.voice(app.cfg, ev)
            if vc and ev not in played and (fresh is None or ta >= fresh):
                played.add(ev)
                app.play_hunt_sound(vc)
        if events:
            app.save()
            dirty = True
    h = v.sess.hunt()
    if h is not None and v.sess.base is not None and now_wall - v.calc_at >= 1.0:
        v.calc_at = now_wall
        v.now = v.sess.base + min(c.now, v.sess.t_done or c.now) / 1000.0
        st = h.status(v.now)
        v.probs = None if st in ("dead", "live") else h.probs(v.now)
        v.zones = h.zones(v.probs) if v.probs else []
        if v.img is not None and v.img.image is not None:
            v.img.update(h, block_levels(h, v.now))
        dirty = True
    if v.img is not None and v.img.image is None and not v.img.failed:
        if v.img.ready(app.root):
            v.calc_at = 0.0                # a composta ficou pronta: a próxima conta pinta os blocos
        dirty = True
    return dirty


def target_name(h):
    if h is None or not h.targets:
        return None
    return hunt.boss_name(sorted(h.targets)[0])


def status_text(h, now):
    """(texto curto do estado, cor ou None)."""
    st = h.status(now)
    if st == "live":
        src = h.live[3] if h.live and now - h.live[0] <= hunt.LIVE_S else (h.anchor[3] if h.anchor else "tela")
        return (_("na tela!") if src == "tela" else _("no Espelho")), STATUS_COLORS["live"]
    if st == "lost":
        return _("sumiu há %s") % dur(max(0, now - h.anchor[0]) * 1000), STATUS_COLORS["lost"]
    if st == "dead":
        until = h.dead.get("until")
        if until:
            return _("morto · volta em %s") % dur(max(0, until - now) * 1000), STATUS_COLORS["dead"]
        if h.dead.get("no_time") or h.dead.get("upto"):
            return _("morto · sem coleta"), STATUS_COLORS["dead"]       # sem a hora da morte, sem número (teste68)
        tt = h.dead.get("tomb_time")
        if tt:
            return _("morto às %02d:%02d") % tuple(tt), STATUS_COLORS["dead"]
        return _("morto há %s") % dur(max(0, now - h.dead["t"]) * 1000), STATUS_COLORS["dead"]
    if st == "respawn":
        return _("pode ter renascido"), STATUS_COLORS["respawn"]
    return _("procurando"), None


def draw_top(app, c):
    """No lugar do DPS: o MVP caçado e o estado (na tela, no Espelho, sumiu, morto), e a linha de baixo com o tempo de
    caça neste mapa, os teleportes nele e quanto dele a tela já cobriu."""
    v, cv, s, t, W = app.hunt_view, app.canvas, app.s, app.t, app.W
    sess = v.sess
    h = sess.hunt()
    y1, y2 = 41 * s, 62 * s
    if c is None:
        cv.create_text(12 * s, y1, anchor="w", text=_("Caça de MVPs"), font=app.fonts["title"], fill=t["fg"])
        cv.create_text(12 * s, y2, anchor="w", text=_("Comece a gravar no jogo"), font=app.fonts["small"],
                       fill=t["muted"])
        return
    if h is None:
        if sess.map in sess.failed:
            msg = _("Sem o mapa %s no jogo") % (sess.map or "?")
        else:
            msg = _("Carregando o mapa %s…") % (sess.map or "")
        cv.create_text(12 * s, y1, anchor="w", text=_("Caça de MVPs"), font=app.fonts["title"], fill=t["fg"])
        cv.create_text(12 * s, y2, anchor="w", text=msg, font=app.fonts["small"], fill=t["muted"])
        return
    now = v.now if v.now is not None else sess.base + c.now / 1000.0
    name = target_name(h) or _("Nenhum MVP conhecido neste mapa")
    text, color = status_text(h, now)
    # o estado à direita, numa pílula da cor dele
    f = app.fonts["small"]
    pw = f.measure(text) + 16 * s
    x1 = W - 12 * s
    col = color or t["muted"]
    cv.create_polygon(_round(x1 - pw, y1 - 9 * s, x1, y1 + 9 * s, 9 * s), smooth=True,
                      fill=_mix(t["bg"], col, 0.22), outline="")
    cv.create_text(x1 - pw / 2, y1, text=text, font=f, fill=app.readable(col) if color else t["fg"])
    nid = cv.create_text(12 * s, y1, anchor="w", text=name, font=app.fonts["title"], fill=t["fg"])
    app.clip_text(nid, name, x1 - pw - 8 * s)
    # a propriedade, o tamanho e a raça depois do nome (o usuário, teste63: "o nome do MVP ... Espaço ....
    # Propriedade/tamanho/raça. Ex Eddga     Fogo1/Grande/Bruto"); sem lugar, vão para o começo da linha de baixo
    props = hunt.props_text(sorted(h.targets)[0]) if h.targets else ""
    if props:
        px = cv.bbox(nid)[2] + 12 * s
        if x1 - pw - 10 * s - px >= f.measure(props):
            cv.create_text(px, y1 + 1 * s, anchor="w", text=props, font=f, fill=t["muted"])
            props = ""
    bits = [_("caçando %s") % dur(max(0.0, h.time_on) * 1000),
            (_("%d teleporte") if h.teleports == 1 else _("%d teleportes")) % h.teleports,
            _("%d%% visto") % round(100 * h.seen_share())]
    if h.teleporter:
        bits.append(_("teleporta sozinho"))
    if props:
        bits = [props] + bits
    if not sess.caught_up():
        bits = [_("lendo a gravação…")] + bits
    lid = cv.create_text(12 * s, y2, anchor="w", text=" · ".join(bits), font=f, fill=t["muted"])
    app.clip_text(lid, " · ".join(bits), W - 24 * s)


def draw_chips(app):
    """Na linha das abas: o jeito de ver o mapa (Normal / Só andável), a aba Spawn e Sair."""
    hs = hunt.settings(app.cfg)
    s = app.s
    spawn = hs["panel"] == "spawn"
    f = app.fonts["tab"]
    tabs = [(("btn", "hunt_normal"), _("Normal"), not spawn and hs["view"] != "walk"),
            (("btn", "hunt_walk"), _("Só andável"), not spawn and hs["view"] == "walk"),
            (("btn", "hunt_spawn"), _("Spawn"), spawn)]
    room = app.W - 20 * s - 4 * s * len(tabs)      # 10 de cada lado, 4 depois de cada aba
    # o botão de sair encolhe ("Sair da caça", "Sair", "✕") e depois o respiro das abas (como nas abas do DPS): no
    # widget estreito o "Sair" cobria o "Spawn"
    for label in (_("Sair da caça"), _("Sair"), "✕"):
        texts = [f.measure(text) for _k, text, _a in tabs] + [f.measure(label)]
        pad = 16 * s
        if sum(texts) + pad * len(texts) > room:
            pad = max(6 * s, (room - sum(texts)) / float(len(texts)))
        if sum(texts) + pad * len(texts) <= room:
            break
    x = 10 * s
    for key, text, active in tabs:
        x = app.chip(key, x, text, active, pad=pad) + 4 * s
    w = f.measure(label) + pad
    app.chip(("btn", "hunt_off"), max(x, app.W - 10 * s - w), label, False, outline=True, pad=pad)


def body_box(app):
    """(x0, y0, largura, altura) do espaço das linhas do widget (onde vão o mapa e a aba Spawn)."""
    s = app.s
    y0 = (app.rows_y0() + 2) * s
    return 10 * s, y0, app.W - 20 * s, app.rows_h_px() - 2 * s


def map_side(app):
    """O lado do mapa: o que couber nas linhas do widget (o usuário, teste62: "Quando eu mudei para o modo mvp hunt o
    widget aumentou de tamanho. Quero que mantenha as mesmas dimensões"), menos as duas linhas embaixo dele."""
    _x0, _y0, w, h = body_box(app)
    return int(max(40, min(w, h - BOTTOM_H * app.s)))


def cell_xy(app, ex, ey):
    """A célula (x, y) do mapa sob o ponto (ex, ey) do canvas, ou None fora do mapa."""
    v = app.hunt_view
    h = v.sess.hunt() if v is not None else None
    if h is None or v.map_box is None:
        return None
    x0, y0, D = v.map_box
    if not (x0 <= ex < x0 + D and y0 <= ey < y0 + D):
        return None
    md = h.md
    return int((ex - x0) * md.w / D), md.h - 1 - int((ey - y0) * md.h / D)


def draw_body(app, c):
    """O mapa com as marcas e as duas linhas embaixo dele, ou a aba Spawn."""
    if hunt.settings(app.cfg)["panel"] == "spawn":
        draw_spawn(app)
        return
    v, cv, s, t, W = app.hunt_view, app.canvas, app.s, app.t, app.W
    sess = v.sess
    h = sess.hunt()
    D = map_side(app)
    bx0, y0, bw, _bh = body_box(app)
    x0 = bx0 + (bw - D) / 2.0
    v.map_box = (x0, y0, D)
    cv.create_rectangle(x0 - 1, y0 - 1, x0 + D, y0 + D, outline=_mix(t["bg"], t["fg"], 0.18), fill=t["btn"])
    by = y0 + D + 6 * s
    if h is None:
        if c is None:                                      # nada gravando: a aba Spawn funciona mesmo assim
            msg = _("O mapa aparece quando o jogo começar a gravar. A aba Spawn funciona sem gravação.")
        elif sess.map in sess.failed:
            msg = "—"
        else:
            msg = _("Carregando o mapa…")
        cv.create_text(x0 + D / 2, y0 + D / 2, text=msg, font=app.fonts["small"], fill=t["muted"], width=D - 20 * s,
                       justify="center")
        return
    md = h.md
    view = hunt.settings(app.cfg)["view"]
    img = v.image_for(md, D, view, resizing=bool(getattr(app, "resize", None)))
    if img.image is not None:
        cv.create_image(x0, y0, anchor="nw", image=img.image)
        if img.size != D:                             # arrastando o canto: a imagem de antes, recortada
            cv.create_rectangle(x0 + D, y0 - 1, x0 + img.size + 2, y0 + img.size + 2, fill=t["bg"], outline="")
            cv.create_rectangle(x0 - 1, y0 + D, x0 + img.size + 2, y0 + img.size + 2, fill=t["bg"], outline="")
    else:
        cv.create_text(x0 + D / 2, y0 + D / 2, text=_("Desenhando o mapa…"), font=app.fonts["text"], fill=t["muted"])
    app.hits.append((("huntmap", None), (x0, y0, x0 + D, y0 + D)))

    def px(x, y):
        return x0 + (x + 0.5) * D / md.w, y0 + (md.h - y - 0.5) * D / md.h
    now = v.now if v.now is not None else sess.base + c.now / 1000.0
    st = h.status(now)
    # as zonas mais prováveis, numeradas
    zf = app.fonts["small"]
    for i, (zx, zy, _m) in enumerate(v.zones):
        X, Y = px(zx, zy)
        r = 7 * s
        cv.create_oval(X - r, Y - r, X + r, Y + r, fill=ZONE_COLOR, outline="#1e1f24")
        cv.create_text(X, Y, text=str(i + 1), font=zf, fill="#1e1f24")
    # o quadrado que a gravação vê e quem grava
    p = c.pos_at(c.me, c.now) if c is not None else None
    if p is not None and hunt.map_key(c.map or c.session.map) == md.name:
        X, Y = px(p[0], p[1])
        hw = (hunt.VIEW + 0.5) * D / md.w
        hh = (hunt.VIEW + 0.5) * D / md.h
        cv.create_rectangle(X - hw, Y - hh, X + hw, Y + hh, outline=t["accent"], width=max(1, int(s)))
        r = 3.5 * s
        cv.create_oval(X - r, Y - r, X + r, Y + r, fill=t["accent"], outline="#ffffff")
    # o MVP: agora (na tela ou no Espelho) ou onde sumiu
    a = h.anchor
    if a is not None and st in ("live", "lost"):
        X, Y = px(a[1], a[2])
        r = (6 if st == "live" else 5) * s
        if st == "live":
            glow = r + (2 + (app.phase % 4)) * s
            cv.create_oval(X - glow, Y - glow, X + glow, Y + glow, outline="#ef4444", width=max(1, int(s)))
            cv.create_oval(X - r, Y - r, X + r, Y + r, fill="#ef4444", outline="#ffffff", width=max(1, int(s)))
        else:
            cv.create_oval(X - r, Y - r, X + r, Y + r, outline="#fb923c", width=max(2, int(2 * s)))
    if h.tomb is not None and st in ("dead", "respawn"):          # o túmulo: onde ele morreu
        X, Y = px(h.tomb[0], h.tomb[1])
        draw_tomb(cv, X, Y, 6 * s, s)
    # embaixo: onde ele está (clique copia o /navi), ou as zonas; e uma dica
    f = app.fonts["small"]
    line1, act, warn = "", None, False
    if a is not None and st in ("live", "lost"):
        fresh = now - a[0] <= hunt.LIVE_S
        when = _("agora") if fresh else _("há %s") % dur(max(0, now - a[0]) * 1000)
        src = _("No Espelho") if a[3] == "espelho" else _("Na tela")
        line1 = _("%s %s em %d/%d · copiar /navi") % (src, when, a[1], a[2])
        act = "hunt_navi"
    elif st == "dead":
        dd = h.dead
        until = dd.get("until")
        when = (_("às %02d:%02d") % tuple(dd["tomb_time"])) if dd.get("tomb_time") else \
            _("às %s") % time.strftime("%H:%M", time.localtime(dd["t"]))
        if dd.get("src") == "espelho":
            line1 = _("O Espelho disse quando ele volta: a caça recomeça sozinha")
        elif dd.get("no_time"):
            # o túmulo visto sem o clique: a hora da morte falta (o usuário, teste63: "é melhor aparecer um sinal de
            # alerta amarelo: Clique no túmulo para registrar ou informe manualmente")
            line1 = _("⚠ Clique no túmulo para registrar a hora, ou informe aqui")
            act, warn = "hunt_tomb_time", True
        elif until:
            line1 = _("Morreu %s · volta entre %s e %s") % (
                when, time.strftime("%H:%M", time.localtime(until)),
                time.strftime("%H:%M", time.localtime(until + hunt.RESPAWN_WINDOW_MIN * 60)))
        elif dd.get("src") == "túmulo":
            line1 = _("Morreu %s (túmulo em %d/%d)") % ((when,) + tuple(h.tomb or (0, 0)))
        else:
            line1 = _("Morreu %s na tela") % when
    elif v.zones:
        line1 = "   ".join("%d) %d/%d %s" % (i + 1, zx, zy, _pct(m)) for i, (zx, zy, m) in enumerate(v.zones))
    else:
        line1 = _("Ande ou teleporte: o que você vê sem ele escurece")
    if v.flash and time.time() - v.flash[1] < 3.0:
        line1, act, warn = v.flash[0], None, False
    lid = cv.create_text(bx0 + 2 * s, by + 6 * s, anchor="w", text=line1, font=f,
                         fill=app.marquee_colors()[1] if warn else (t["accent"] if act else t["fg"]))
    app.clip_text(lid, line1, W - 24 * s)
    if act:
        bb = cv.bbox(lid)
        if bb:
            app.hits.append((("btn", act), (bb[0] - 2, bb[1] - 2, bb[2] + 2, bb[3] + 2)))
    if h.teleporter:
        tip = _("Este MVP teleporta sozinho: o que você olhou volta a valer em segundos")
    elif v.zones:
        tip = _("Zonas: onde ficar para ter mais chance de vê-lo")
    else:
        tip = _("Ele anda pouco: o que você olhou volta a valer devagar, pelas beiradas")
    if st == "dead":
        if h.dead.get("no_time"):
            tip = _("Túmulo visto às %s, sem coleta da hora da morte") % time.strftime(
                "%H:%M", time.localtime(h.dead["t"]))
        else:
            tip = (_("A caça recomeça sozinha quando ele voltar") if h.dead.get("until") else
                   _("Botão direito no mapa: marque o tempo para ele renascer"))
    if v.hover is not None:
        tip = _("Clique: copiar /navi %d/%d") % v.hover
    tid = cv.create_text(bx0 + 2 * s, by + 22 * s, anchor="w", text=tip, font=f, fill=t["muted"])
    app.clip_text(tid, tip, W - 24 * s)


def _pct(m):
    """A chance de uma zona: "21%", "<1%"."""
    return "<1%" if m < 0.005 else "%d%%" % round(100 * m)


def draw_tomb(cv, X, Y, r, s):
    cv.create_rectangle(X - r * 0.7, Y - r * 0.4, X + r * 0.7, Y + r * 1.1, fill="#9ca3af", outline="#1e1f24")
    cv.create_oval(X - r * 0.7, Y - r * 1.1, X + r * 0.7, Y + r * 0.3, fill="#9ca3af", outline="#1e1f24")
    cv.create_line(X, Y - r * 0.75, X, Y + r * 0.6, fill="#1e1f24", width=max(1, int(s)))
    cv.create_line(X - r * 0.35, Y - r * 0.35, X + r * 0.35, Y - r * 0.35, fill="#1e1f24", width=max(1, int(s)))


# ------------------------------------------------------------------ a aba Spawn

def clock(ts):
    return time.strftime("%H:%M", time.localtime(ts))


def spawn_texts(row, now):
    """(o tempo à direita, a cor) de um MVP da aba Spawn: a contagem regressiva até a janela de renascer abrir."""
    st, lo, hi = row["state"], row["lo"], row["hi"]
    if st == "wait":
        return dur(max(0, lo - now) * 1000), SPAWN_COLORS["wait"]
    if st == "window":
        return _("pode estar vivo"), SPAWN_COLORS["window"]
    if st == "maybe":
        # o túmulo visto sem o clique: a hora da morte não foi coletada, e o "≤ 2:06:52" não dizia nada (o usuário,
        # teste67: "O problema é só esse número sem sentido. Se o usuário não coletou a hora deve aparecer 'Sem
        # coleta'")
        return _("Sem coleta"), SPAWN_COLORS["maybe"]
    if st == "up":
        return _("já renasceu"), SPAWN_COLORS["up"]
    if st == "alive":
        return _("vivo"), None
    return "?", None


def spawn_details(app, row):
    """As linhas de quem abre a faixa: onde e quando morreu, a janela de renascer e o aviso. Sem a hora da morte, o
    que fazer no lugar do "renasce até" (sem coleta, o número não diz nada: teste68)."""
    died, lo, hi = row["died"], row["lo"], row["hi"]
    src = _(SRC_TEXT.get(row["src"], "túmulo"))
    first = [row["map"] or "?"]
    if died is not None:
        first.append(_("morreu %s (%s)") % (clock(died), src))
    else:
        first.append(_("túmulo visto %s") % clock(row["seen"]))
    if row["state"] == "alive" and row.get("alive"):
        first.append(_("vivo às %s") % clock(row["alive"]))
    second = []
    if died is None and row["state"] == "maybe":
        second.append(_("sem coleta: clique no túmulo no jogo"))
    elif lo is not None and hi is not None:
        second.append(_("renasce %s–%s") % (clock(lo), clock(hi)))
    elif hi is not None:
        second.append(_("renasce até %s") % clock(hi))
    else:
        second.append(_("tempo de renascer desconhecido"))
    a = hunt.spawn_alert(app.cfg, row["key"])
    if a:
        second.append(_("aviso %d min antes") % a["min"])
    return " · ".join(first), " · ".join(second)


def draw_spawn(app):
    """A aba Spawn (o usuário, teste62: "Ela recorda os mvps que eu matei ou vi o tumulo e diz quando eles vão nascer
    novamente"; teste63: "Vamos testar Só o nome do mvp e o horário, com as demais informações aparecendo se o usuário
    clicar na faixa. Marcou como favorito também muda a cor"): uma faixa por MVP, só o nome e a contagem regressiva, o
    próximo a renascer primeiro; o favorito em dourado. O clique abre a faixa: onde e quando morreu, a janela de
    renascer e as ações (o /navi até o túmulo, favorito, aviso). A rodinha rola; o botão direito tem tudo."""
    v, cv, s, t, W = app.hunt_view, app.canvas, app.s, app.t, app.W
    x0, y0, w, h = body_box(app)
    v.map_box = None
    now = time.time()
    rows = hunt.spawn_rows(app.cfg, now)
    f, fs = app.fonts["text"], app.fonts["small"]
    flash = v.flash[0] if v.flash and time.time() - v.flash[1] < 3.0 else None
    if not rows:
        cy = y0 + h / 2
        cv.create_text(W / 2, cy - 10 * s, text=_("Nenhum MVP morto à vista ainda"), font=f, fill=t["fg"])
        cv.create_text(W / 2, cy + 2 * s, anchor="n", text=_("Os mortos na tela, os túmulos e o Espelho entram aqui. "
                                                             "Clique no túmulo no jogo para pegar a hora."),
                       font=fs, fill=t["muted"], width=w - 10 * s, justify="center")
        v.spawn_view = (0, 0, 0)
        return
    keys = [r["key"] for r in rows]
    if v.spawn_open not in keys:
        v.spawn_open = None
    bottom = y0 + h - 16 * s                               # a linha de baixo (dica, ou "N de M")
    first = max(0, min(v.spawn_first, len(rows) - 1))
    _prefetch(rows, first)
    y, shown = y0, 0
    for row in rows[first:]:
        opened = row["key"] == v.spawn_open
        lay = _act_layout(fs, spawn_acts(row), x0 + 9 * s, x0 + w - 7 * s, 12 * s) if opened else []
        rh = ((SPAWN_OPEN_H + 15 * (lay[-1][3] if lay else 0)) if opened else SPAWN_ROW_H) * s
        if y + rh - 3 * s > bottom and shown:
            break
        right, color = spawn_texts(row, now)
        y1 = y + rh - 3 * s
        fav = row["fav"]
        fill = _mix(t["track"], FAV_COLOR, 0.20) if fav else t["track"]
        cv.create_polygon(_round(x0, y, x0 + w, y1, 4 * s), smooth=True, fill=fill, outline="")
        if fav:                                            # o favorito: faixa dourada e a borda da esquerda
            cv.create_rectangle(x0, y + 2 * s, x0 + 3 * s, y1 - 2 * s, fill=FAV_COLOR, outline="")
        cy = y + (SPAWN_ROW_H - 3) * s / 2.0
        big = row["state"] == "wait"                       # "Sem coleta" (maybe) na letra pequena
        rid = cv.create_text(x0 + w - 7 * s, cy, anchor="e", text=right, font=app.fonts["num"] if big else fs,
                             fill=app.readable(color) if color else t["muted"])
        name = hunt.boss_name(row["mob"])
        nid = cv.create_text(x0 + 9 * s, cy, anchor="w", text=name, font=f,
                             fill=app.readable(FAV_COLOR) if fav else t["fg"])
        app.clip_text(nid, name, cv.bbox(rid)[0] - 8 * s)
        app.hits.append((("spawnrow", row["key"]), (x0, y, x0 + w, y1)))
        if opened:
            # o desenho do MVP à esquerda; ao lado a propriedade, o tamanho e a raça, onde e quando morreu e a janela
            # de renascer; embaixo as ações
            tx = x0 + 9 * s
            spec = ("mob", row["mob"])
            try:
                import clientdata
                import sprites
                sprites.MONSTERS.start(clientdata.NAMES.grf)
                want = sprites.MONSTERS.expected(spec)
            except Exception:  # noqa: BLE001 - sem o desenho a faixa abre do mesmo jeito
                want = False
            if want:
                box = SPAWN_SPRITE * s
                sy0 = y + 24 * s
                cv.create_oval(tx + box / 2 - 18 * s, sy0 + box - 4 * s, tx + box / 2 + 18 * s, sy0 + box + 2 * s,
                               fill=_mix(t["track"], "#000000", 0.25), outline="")
                photo = app.sprite_photo(spec, int(box - 4 * s), int(box))
                if photo is not None:
                    cv.create_image(tx + box / 2, sy0 + box, anchor="s", image=photo)
                else:
                    _wait_sprite(app, spec)                # redesenha assim que o desenho ficar pronto
                tx += box + 10 * s
            props = hunt.props_text(row["mob"])
            l1, l2 = spawn_details(app, row)
            for k, (line, col) in enumerate(((props, t["fg"]), (l1, t["muted"]), (l2, t["muted"]))):
                if not line:
                    continue
                lid = cv.create_text(tx, y + (32 + 15 * k) * s, anchor="w", text=line, font=fs, fill=col)
                app.clip_text(lid, line, x0 + w - 7 * s)
            # as ações embaixo do desenho, em quantas linhas precisar: links na cor do tema (o mesmo do botão
            # direito); a hora que falta em amarelo
            for act, label, ax, line in lay:
                aid = cv.create_text(ax, y + (84 + 15 * line) * s, anchor="w", text=label, font=fs,
                                     fill=app.marquee_colors()[1] if act == "time" else t["accent"])
                bb = cv.bbox(aid)
                app.hits.append((("spawnact", "%s|%s" % (act, row["key"])), (bb[0] - 3, bb[1] - 3, bb[2] + 3,
                                                                            bb[3] + 3)))
        y += rh
        shown += 1
    v.spawn_first = first
    v.spawn_view = (first, shown, len(rows))
    if flash:
        tip, col = flash, t["accent"]
    elif shown < len(rows):
        tip, col = _("%d de %d · a rodinha rola") % (shown, len(rows)), t["muted"]
    else:
        tip, col = _("Clique numa faixa: mais informações"), t["muted"]
    tid = cv.create_text(x0 + 2 * s, bottom + 8 * s, anchor="w", text=tip, font=fs, fill=col)
    app.clip_text(tid, tip, x0 + w)


def _prefetch(rows, first):
    """Os desenhos dos MVPs da lista, feitos de antemão (os que aparecem primeiro): abrir a faixa não espera por ele
    (o usuário, teste66: "Quando clico na faixa do mvp está um pouco lento para abrir, provavelmente por causa do
    sprite")."""
    try:
        import clientdata
        import sprites
        sprites.MONSTERS.start(clientdata.NAMES.grf)
        order = rows[first:] + rows[:first]
        sprites.MONSTERS.prefetch([("mob", r["mob"]) for r in order if r.get("mob") is not None])
    except Exception:  # noqa: BLE001 - sem os desenhos a lista funciona do mesmo jeito
        pass


def _wait_sprite(app, spec, tries=75):
    """O desenho da faixa aberta ainda não estava pronto: olha a cada 40 ms (até 3 s) e redesenha quando ficar."""
    v = app.hunt_view
    if v is None or getattr(v, "sprite_wait", None) == spec:
        return
    v.sprite_wait = spec
    import sprites

    def check(n):
        if app.hunt_view is not v or v.sprite_wait != spec:
            return
        if repr(spec) in sprites.MONSTERS.cache or n <= 0:
            v.sprite_wait = None
            app.draw_soon()
            return
        app.root.after(40, lambda: check(n - 1))
    app.root.after(40, lambda: check(tries))


def spawn_acts(row):
    """As ações da faixa aberta: [(chave, rótulo)]."""
    acts = []
    if row.get("died") is None and row["state"] in ("maybe", "unknown"):
        acts.append(("time", _("⌚ Informar a hora")))         # o túmulo visto sem o clique (teste63)
    if row.get("pos"):
        acts.append(("navi", _("Copiar /navi")))
    acts.append(("fav", _("★ Tirar dos favoritos") if row["fav"] else _("☆ Favoritar")))
    acts.append(("alert", _("♪ Aviso…")))
    return acts


def _act_layout(font, acts, x_start, x_end, gap):
    """[(chave, rótulo, x, linha)]: as ações lado a lado, passando para a linha de baixo quando a próxima não cabe."""
    out, x, line = [], x_start, 0
    for act, label in acts:
        wd = font.measure(label)
        if x > x_start and x + wd > x_end:
            line += 1
            x = x_start
        out.append((act, label, x, line))
        x += wd + gap
    return out


def toggle_spawn(app, key):
    """O clique numa faixa da aba Spawn: abre (as informações e as ações) ou fecha."""
    v = app.hunt_view
    if v is not None:
        v.spawn_open = None if v.spawn_open == key else key
        app.draw_soon()                       # na hora, sem esperar o laço do widget (teste67)


def spawn_row(app, key):
    return next((r for r in hunt.spawn_rows(app.cfg, time.time()) if r["key"] == key), None)


def copy_spawn(app, key):
    """O clique num MVP da aba Spawn: copia o /navi até o túmulo (ou até onde ele morreu)."""
    v = app.hunt_view
    row = spawn_row(app, key)
    if v is None or row is None:
        return
    if not row.get("pos"):
        v.flash = (_("Sem o lugar do túmulo deste MVP"), time.time())
        app.dirty = True
        return
    cmd = hunt.navi(row["map"], row["pos"][0], row["pos"][1])
    try:
        app.root.clipboard_clear()
        app.root.clipboard_append(cmd)
    except tk.TclError:
        return
    v.flash = (_("Copiado: %s (Ctrl+V no chat do jogo)") % cmd, time.time())
    app.dirty = True


def copy_navi(app, x, y):
    """Copia o /navi até (x, y) (a célula andável mais perto) e mostra embaixo do mapa."""
    v = app.hunt_view
    h = v.sess.hunt() if v is not None else None
    if h is None:
        return
    md = h.md
    x, y = md.nearest_walk(x, y, 12)
    cmd = hunt.navi(md.name, x, y)
    try:
        app.root.clipboard_clear()
        app.root.clipboard_append(cmd)
    except tk.TclError:
        return
    v.flash = (_("Copiado: %s (Ctrl+V no chat do jogo)") % cmd, time.time())
    app.dirty = True


def _mix(a, b, f):
    a, b = a.lstrip("#"), b.lstrip("#")
    ra, ga, ba = int(a[0:2], 16), int(a[2:4], 16), int(a[4:6], 16)
    rb, gb, bb = int(b[0:2], 16), int(b[2:4], 16), int(b[4:6], 16)
    return "#%02x%02x%02x" % (int(ra + (rb - ra) * f), int(ga + (gb - ga) * f), int(ba + (bb - ba) * f))


def _round(x0, y0, x1, y1, r):
    """Os pontos de um retângulo de cantos redondos (polígono suave do Tk), como o round_rect_pts do widget."""
    return [x0 + r, y0, x0 + r, y0, x1 - r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y0 + r, x1, y1 - r, x1, y1 - r,
            x1, y1, x1 - r, y1, x1 - r, y1, x0 + r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y1 - r, x0, y0 + r,
            x0, y0 + r, x0, y0]
