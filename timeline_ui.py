# -*- coding: utf-8 -*-
"""Aba "Linha do tempo" da análise: curvas e marcações da luta sobrepostas no mesmo eixo de tempo.

Em cima, as curvas (DPS do grupo e de cada jogador, HP estimado do chefe, dano recebido); embaixo, uma faixa
por marcação (Garra Sombria, Pólen, Avanço Sísmico e Dor Máxima no chefe, mortes, skills do chefe, dano
refletido...). Em cima da curva de HP, os eventos-chave: golpes acima de 5% do HP e as Lex Aeterna que dobraram um
golpe forte. Arrastar no gráfico ou girar a roda do mouse aproxima; duplo clique volta para a luta toda.
A lista embaixo mostra cada evento com décimo de segundo (os golpes no chefe com a cor da força); clicar num evento
marca o instante no gráfico.
"""

import bisect
import collections
import tkinter as tk
from tkinter import ttk

import analysis as an
import timeline as tl
import ui_parts
from analysis_ui import HpPicker, ScrollFrame, Table, _lum, _mix, _nice
from fmt import dec, dur, full, num
from i18n import _

LANE_H = 20                   # altura de cada faixa (antes do zoom da janela); encolhe até LANE_MIN
LANE_MIN = 13
PLOT_MIN = 120                # as curvas ficam com pelo menos essa altura
SMOOTH = [(0, _("sem média")), (1000, _("média de 1 s")), (3000, _("média de 3 s")), (5000, _("média de 5 s"))]
TIME_STEPS = (100, 200, 500, 1000, 2000, 5000, 10000, 15000, 30000, 60000, 120000, 300000)
CURVES = [("group", _("DPS do grupo")), ("hp", _("HP do chefe (estimado)")), ("taken", _("Dano recebido pelo grupo"))]
MIN_VIEW_MS = 1000
# ordem na lista de eventos do mesmo instante (a mesma de quando os golpes vinham junto com o resto)
ROW_ORDER = {"hit": 1, "mobhit": 1, "pskill": 2, "mobskill": 2, "status": 3, "area": 3, "transform": 3}
# lista de eventos: cada golpe no chefe com a cor da força (% do HP que ele tirou) no fundo da linha ("row") ou na
# cor do texto ("text"; "off" tira a cor)
STRENGTH_STYLE = "row"
# em cima da curva de HP do chefe vão só os eventos-chave, para as bolinhas não tomarem o gráfico: os golpes acima de
# 5% do HP (faixa de força 3) e as Lex Aeterna que dobraram um golpe forte, de 0,5% do HP ou mais (anel em volta do
# golpe dobrado, que leva a cor da força dele). As faixas desses dois saem do gráfico (voltam com a curva de HP
# desligada); a lista continua com tudo
CURVE_BAND = 3
CURVE_LEX_BAND = 1
DOT_LANES = ("strong", "lex")
DOT_R = (2.6, 2.6, 3.3, 4.2)                # raio da bolinha na curva por força
DEATH_ROWS = 5                              # mortes ao mesmo tempo: até 5 listras na faixa
TF_RING_R = 6.6                             # anel do golpe dado transformado (por fora do anel da Lex, de 4,8)
# fundo da linha por força: (cor misturada ao fundo do painel, quanto dela); o texto continua na cor de sempre
ROW_TINT = {"dark": (("#94a3b8", 0.20), ("#fde047", 0.24), ("#fb923c", 0.30), ("#f43f5e", 0.38)),
            "light": (("#64748b", 0.28), ("#ef4444", 0.22), ("#ef4444", 0.40), ("#ef4444", 0.60))}


def ink(win, color):
    """Cor para texto: no tema claro, as cores vivas (verde, amarelo, ciano) escurecem para dar para ler."""
    return color if _lum(win.c["bg"]) < 0.5 else _mix(color, win.c["fg"], 0.45)


def strength_colors(win):
    """Cores das 4 faixas de força (do golpe mais fraco ao mais forte) no tema da janela: pontos no gráfico e
    texto da lista."""
    return tl.STRENGTH_COLORS["dark" if _lum(win.c["bg"]) < 0.5 else "light"]


def strength_tints(win):
    """Fundo das linhas da lista por força, no tema da janela (o texto continua legível)."""
    return [_mix(win.c["panel"], col, k) for col, k in ROW_TINT["dark" if _lum(win.c["bg"]) < 0.5 else "light"]]


def strength_labels():
    """["< 0,5%", "0,5–1%", "1–5%", "> 5%"], dos limites das faixas."""
    lo, mid, hi = ("%g" % (v * 100) for v in tl.STRENGTH_LIMITS)
    return [dec("< %s%%" % lo), dec("%s–%s%%" % (lo, mid)), dec("%s–%s%%" % (mid, hi)), dec("> %s%%" % hi)]


def when(t, tenths=True):
    """00:22,1"""
    return dur(t) + (dec(".%d" % (int(t) % 1000 // 100)) if tenths else "")


def _secs(ms):
    return dec("%.1f s" % (ms / 1000.0))


def _tenth(t):
    """t arredondado ao décimo de segundo (when() corta): o começo, o fim e a duração da janela batem entre si."""
    return int((t + 50) // 100) * 100


def since(starts, t, short=False):
    """Quanto tempo depois do começo da fase (e da luta) `t` aconteceu. starts: [(quando, "Fase N" ou None)]."""
    if not starts:
        return ""
    fight = starts[0][0]
    if t < fight:
        return ("-" + _secs(fight - t)) if short else _("%s antes do começo da luta") % _secs(fight - t)
    at, label = [s for s in starts if s[0] <= t][-1]
    if short:
        return "%s +%s" % (label, _secs(t - at)) if label else "+" + _secs(t - fight)
    if label and at != fight:
        return _("%s depois do começo da %s (%s de luta)") % (_secs(t - at), label, _secs(t - fight))
    if label:
        return _("%s depois do começo da %s") % (_secs(t - at), label)
    return _("%s de luta") % _secs(t - fight)


def lane_weight(lane):
    """Altura da faixa em faixas normais: a de mortes cresce com o número de mortos ao mesmo tempo (até DEATH_ROWS)."""
    rows = min(lane.get("rows") or 1, DEATH_ROWS) if lane.get("bars") is not None else 1
    return 1.0 if rows <= 2 else min(2.5, rows / 2.0)


def lane_labels(items, xs, width, x_end, pad, lead=0):
    """Os nomes escritos na faixa das skills do chefe: [(x, texto, importante?)]. Os importantes ("prio": Ganbantein,
    Fúria, Quebra Aleatória que quebrou) saem sempre; colados um no outro viram um rótulo só, sem repetir o nome
    ("Ganbantein · Quebra Aleatória"; a rajada de cinco Ganbantein vira um). Os outros só quando cabem antes da próxima
    marca e sem encostar num importante. Antes, só cabendo: no betelwipeeee o Ganbantein que apagou o Vulcão e a
    Insígnia 0,5 s antes do Firmamento ficou sem nome, porque a Quebra Aleatória veio 0,9 s depois."""
    groups = []
    for x, e in zip(xs, items):
        if not e.get("prio"):
            continue
        # junta só o que cai embaixo do primeiro nome do grupo (sem ir emendando: no betelwipeeee a Fúria, 9 s depois,
        # virava parte do rótulo da Remover Equipamento Sombrio); o rótulo seguinte começa depois do anterior
        if groups and x <= groups[-1]["absorb"]:
            if e["what"] not in groups[-1]["names"]:
                groups[-1]["names"].append(e["what"])
        else:
            groups.append(dict(x=x, names=[e["what"]], absorb=x + width(e["what"]) + pad))
    # x devolvido = onde o texto começa (`lead` depois da marca); um não encosta no outro, e perto do fim do gráfico
    # os últimos recuam juntos até caber
    prio, last = [], None
    for g in groups:
        text = " · ".join(g["names"])
        x = g["x"] + lead if last is None else max(g["x"] + lead, last)
        last = x + width(text) + pad
        prio.append([x, text])
    limit = x_end
    for p in reversed(prio):
        w = width(p[1])
        if p[0] + w <= limit:
            break
        p[0] = limit - w
        limit = p[0] - pad
    out = [(x, text, True) for x, text in prio]
    taken = [(min(g["x"], x), x + width(text) + pad) for g, (x, text) in zip(groups, prio)]
    for k, (x, e) in enumerate(zip(xs, items)):
        if e.get("prio"):
            continue
        nxt = xs[k + 1] if k + 1 < len(xs) else x_end
        end = x + width(e["what"]) + pad
        if nxt - x > end - x and not any(a < end and x < b for a, b in taken):
            out.append((x + lead, e["what"], False))
    return sorted(out)


class TimelineChart(tk.Canvas):
    def __init__(self, parent, win, on_click=None, on_view=None):
        super().__init__(parent, highlightthickness=0, bd=0, bg=win.c["panel"], cursor="crosshair")
        self.win = win
        self.on_click = on_click      # clique sem arrastar: instante escolhido
        self.on_view = on_view        # o trecho visível mudou (zoom, arrastar, voltar)
        self._told = None
        self.full = None              # (início, fim) da luta
        self.view = None              # trecho visível
        self.curves = []              # dict(name, color, points, axis="dps"|"pct", kind="rate"|"step", width)
        self.lanes = []               # faixas ligadas (ver timeline.build)
        self.marks = []               # (t, rótulo): fases e clímax
        self.starts = []              # (t, "Fase N" ou None): começo de cada fase, para "x s depois do começo"
        self.smooth = 3000
        self.focus = None             # instante destacado (evento clicado na lista)
        self.dots = []                # faixas (golpes fortes, Lex) com os eventos-chave da curva de HP (CURVE_BAND)
        self.windows = []             # janelas da troca de fase (timeline.phase_windows)
        self.hover = None
        self.drag = None
        self.layout = None
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda e: self._set_hover(None))
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Double-Button-1>", lambda e: self.reset_view())
        self.bind("<MouseWheel>", self._wheel)

    # ------------------------------------------------------------ dados

    def set(self, full, curves, lanes, marks, smooth, keep_view=False, starts=(), dots=(), windows=()):
        if not keep_view or self.full != full or self.view is None:
            self.view = full
        self.full = full
        self.curves, self.lanes, self.marks, self.smooth = curves, lanes, marks, smooth
        self.starts = list(starts)
        self.dots = list(dots)
        self.windows = list(windows)
        self.redraw()

    def curve_marks(self, a, b):
        """Os eventos-chave em cima da curva de HP entre a e b: [(evento, instante na curva)]. O golpe acima de 5% do
        HP fica no instante dele; a Lex Aeterna que dobrou um golpe forte (0,5% do HP ou mais), no instante do golpe
        dobrado. Os golpes menores e as Lex que não dobraram nada ou dobraram golpe fraco ficam só na lista (na luta
        toda, dezenas deles viravam um borrão em cima da curva; num Betelgeuse, 21 das 28 Lex que dobraram foram em
        golpe fraco)."""
        out = []
        for lane in self.dots:
            for e in lane["items"]:
                if e["kind"] == "lex":
                    if e.get("hit_pct") is None or tl.strength(e["hit_pct"]) < CURVE_LEX_BAND:
                        continue
                    t = e["hit_t"]
                elif e.get("pct") is not None and tl.strength(e["pct"]) >= CURVE_BAND:
                    t = e["t"]
                else:
                    continue
                if a <= t <= b:
                    out.append((e, t))
        return out

    def reset_view(self):
        if self.full:
            self.view = self.full
            self.redraw()

    def show_time(self, t):
        """Marca o instante e, se ele estiver fora do trecho visível, centraliza nele."""
        self.focus = t
        if self.view and not self.view[0] <= t <= self.view[1]:
            span = self.view[1] - self.view[0]
            a = max(self.full[0], min(t - span / 2, self.full[1] - span))
            self.view = (a, a + span)
        self.redraw()

    # ------------------------------------------------------------ geometria

    def _z(self):
        return self.win.dpi * self.win.zoom

    def _layout(self):
        d, f = self._z(), self.win.f["small"]
        W, H = self.winfo_width(), self.winfo_height()
        label_w = max([f.measure(l["name"]) for l in self.lanes] + [f.measure("000,0M")]) + 14 * d
        pct = any(cv["axis"] == "pct" for cv in self.curves)
        legend = 20 * d if self.curves else 0
        x0, x1 = label_w, W - (44 * d if pct else 14 * d)
        y0 = 8 * d + legend
        axis = 24 * d
        # a faixa de mortes cresce com o número de mortos ao mesmo tempo (uma listra por morte, cada uma visível)
        weights = [lane_weight(l) for l in self.lanes]
        n = sum(weights)
        room = H - axis - y0 - PLOT_MIN * d - 8 * d
        lane_h = max(LANE_MIN * d, min(LANE_H * d, room / n)) if n else 0
        y1 = H - axis - n * lane_h - (8 * d if n else 0)
        y1 = max(y0 + 40 * d, y1)
        ys, y = [], y1 + 8 * d
        for wgt in weights:
            ys.append(y)
            y += wgt * lane_h
        return dict(x0=x0, x1=x1, y0=y0, y1=y1, lanes_y=y1 + 8 * d, lane_h=lane_h, lane_ys=ys,
                    lane_hs=[wgt * lane_h for wgt in weights], lanes_end=y, H=H, W=W, d=d, pct=pct,
                    legend=legend)

    def x_of(self, t):
        L = self.layout
        a, b = self.view
        return L["x0"] + (t - a) * (L["x1"] - L["x0"]) / max(1, b - a)

    def t_of(self, x):
        L = self.layout
        a, b = self.view
        x = min(max(x, L["x0"]), L["x1"])
        return a + (x - L["x0"]) * (b - a) / max(1, L["x1"] - L["x0"])

    # ------------------------------------------------------------ desenho

    def _bucket(self):
        a, b = self.view
        width = max(50, self.layout["x1"] - self.layout["x0"])
        want = (b - a) / (width / 3.0)
        return next((s for s in TIME_STEPS if s >= want), TIME_STEPS[-1])

    def _values(self, cv, ts, bucket):
        if cv["kind"] == "step":
            times = [p[0] for p in cv["points"]]
            out = []
            for t in ts:
                i = bisect.bisect_right(times, t + bucket) - 1
                out.append(cv["points"][i][1] if i >= 0 else cv["points"][0][1])
            return out
        # perto, a média encolhe junto: com 3 s de média não daria para ver o que aconteceu em 0,5 s
        window = max(bucket, min(self.smooth, (self.view[1] - self.view[0]) / 12.0))
        return tl.series(cv["points"], ts[0], ts[-1], bucket, window)[1]

    def redraw(self):
        self.delete("all")
        if self.on_view is not None and self.view != self._told:
            self._told = self.view
            self.on_view(self.view)
        c, f = self.win.c, self.win.f
        W, H = self.winfo_width(), self.winfo_height()
        if W < 80 or H < 80:
            return
        if not self.full:
            self.create_text(W / 2, H / 2, text=_("Escolha uma luta contra chefe."), fill=c["muted"], font=f["text"])
            return
        L = self.layout = self._layout()
        d, x0, x1, y0, y1 = L["d"], L["x0"], L["x1"], L["y0"], L["y1"]
        a, b = self.view
        bucket = self._bucket()
        ts = list(range(int(a), int(b) + 1, bucket)) or [int(a)]
        series = [(cv, self._values(cv, ts, bucket)) for cv in self.curves]
        top = max([max(v) for cv, v in series if cv["axis"] == "dps" and v] + [1])
        step = _nice(top / 4)
        ymax = step * max(1, -(-top // step))

        def yv(v, axis):
            frac = v if axis == "pct" else v / ymax
            return y1 - frac * (y1 - y0)

        # janela da troca de fase: uma faixa translúcida no fundo, o ciclo de 2 s que terminou na conferência do
        # servidor (a batida do relógio do chefe) que encerrou a fase
        wins = [(max(x0, self.x_of(w["start"])), min(x1, self.x_of(w["end"]))) for w in self.windows
                if w["end"] >= a and w["start"] <= b]
        for sx, ex in wins:
            self.create_rectangle(sx, y0, max(sx + 2, ex), y1, fill=_mix(c["panel"], tl.WINDOW_COLOR, 0.22),
                                  outline="")
        # grade, eixo do DPS (esquerda) e do HP (direita)
        for i in range(int(ymax // step) + 1):
            y = yv(i * step, "dps")
            self.create_line(x0, y, x1, y, fill=c["grid"])
            self.create_text(x0 - 6 * d, y, text=num(i * step), anchor="e", fill=c["muted"], font=f["small"])
        if L["pct"]:
            for p in (0, 25, 50, 75, 100):
                self.create_text(x1 + 6 * d, yv(p / 100.0, "pct"), text="%d%%" % p, anchor="w", fill=c["muted"],
                                 font=f["small"])
        # eixo do tempo (com décimos quando o trecho é curto)
        bottom = L["lanes_end"]
        tick = next((s for s in TIME_STEPS if s >= (b - a) / max(2, (x1 - x0) / (78 * d))), TIME_STEPS[-1])
        t = a - a % tick + (tick if a % tick else 0)
        while t <= b:
            x = self.x_of(t)
            self.create_line(x, y0, x, bottom, fill=_mix(c["panel"], c["grid"], 0.45))
            self.create_text(x, bottom + 5 * d, text=when(t, tick < 1000), anchor="n", fill=c["muted"],
                             font=f["small"])
            t += tick
        # faixas
        for i, lane in enumerate(self.lanes):
            ly, lh = L["lane_ys"][i], L["lane_hs"][i]
            color = lane["color"] or c["fg"]
            self.create_rectangle(x0, ly + 1.5 * d, x1, ly + lh - 1.5 * d, fill=c["track"], outline="")
            for sx, ex in wins:                         # a janela atravessa as faixas também
                self.create_rectangle(sx, ly + 1.5 * d, max(sx + 2, ex), ly + lh - 1.5 * d,
                                      fill=_mix(c["track"], tl.WINDOW_COLOR, 0.22), outline="")
            self.create_text(x0 - 6 * d, ly + lh / 2, text=lane["name"], anchor="e", fill=ink(self.win, color),
                             font=f["small"])
            if lane["kind"] == "span" and lane.get("bars") is not None:
                self._bars(lane, ly, lh, a, b)
            elif lane["kind"] == "span":
                for item in lane["items"]:
                    s, e = item[0], item[1]
                    if e < a or s > b:
                        continue
                    sx, ex = max(x0, self.x_of(s)), min(x1, self.x_of(e))
                    self.create_rectangle(sx, ly + 3.5 * d, max(sx + 2, ex), ly + lh - 3.5 * d,
                                          fill=_mix(c["panel"], color, 0.8), outline=c["panel"])
                    # valor do trecho (redução do Alívio), quando cabe
                    if len(item) > 2 and ex - sx > f["small"].measure(item[2]) + 6 * d:
                        self.create_text((sx + ex) / 2, ly + lh / 2, text=item[2], fill=c["bg"], font=f["small"])
                # área apagada por um monstro (o Ganbantein): um ✕ no fim do trecho
                for t_cut, _why in lane.get("cuts", ()):
                    if a <= t_cut <= b:
                        self.create_text(self.x_of(t_cut), ly + lh / 2, text="✕", font=f["small"],
                                         fill=ink(self.win, tl.EVENT_COLORS["reflect"]))
            else:
                self._points(lane, ly, lh, a, b)
        # marcas de fase e clímax (rótulos que se encostariam descem uma linha)
        ends = []
        for t, label in self.marks:
            if a <= t <= b:
                x = self.x_of(t)
                self.create_line(x, y0, x, bottom, fill=c["fg"], dash=(4, 3))
                row = next((k for k, e in enumerate(ends) if e < x), len(ends))
                w = f["small"].measure(label) + 10 * d
                if row == len(ends):
                    ends.append(x + w)
                else:
                    ends[row] = x + w
                self.create_text(x + 4 * d, y0 + 2 * d + row * 14 * d, text=label, anchor="nw", fill=c["fg"],
                                 font=f["small"])
        # curvas
        hp_line = None
        for cv, vals in series:
            pts = []
            for t, v in zip(ts, vals):
                pts += [self.x_of(t + bucket / 2), yv(v, cv["axis"])]
            if len(pts) >= 4:
                self.create_line(*pts, fill=cv["color"], width=max(1, cv.get("width", 2) * d))
                if cv["axis"] == "pct":
                    hp_line = (pts[0::2], pts[1::2])
        if self.dots and hp_line is not None:
            self._hp_dots(hp_line, a, b)
        # legenda das curvas (e das bolinhas na curva de HP)
        lx = x0
        for cv in self.curves:
            w = f["small"].measure(cv["name"]) + 30 * d
            if lx + w > x1:
                break
            self.create_rectangle(lx, 6 * d, lx + 10 * d, 16 * d, fill=cv["color"], outline="")
            self.create_text(lx + 15 * d, 11 * d, text=cv["name"], anchor="w", fill=c["fg"], font=f["small"])
            lx += w
        if self.windows:
            text = _("Janela de dano")
            w = f["small"].measure(text) + 30 * d
            if lx + w <= x1:
                self.create_rectangle(lx, 6 * d, lx + 10 * d, 16 * d, fill=_mix(c["panel"], tl.WINDOW_COLOR, 0.55),
                                      outline="")
                self.create_text(lx + 15 * d, 11 * d, text=text, anchor="w", fill=c["fg"], font=f["small"])
                lx += w
        if self.dots and hp_line is not None:
            self._dots_legend(lx, x1)
        if self.focus is not None and a <= self.focus <= b:
            x = self.x_of(self.focus)
            self.create_line(x, y0, x, bottom, fill=c["accent"], width=max(1, 2 * d))
        if self.drag is not None and self.drag[1] is not None:
            sa, sb = sorted((self.drag[0], self.drag[1]))
            self.create_rectangle(sa, y0, sb, bottom, outline=c["accent"], fill="", width=max(1, d))
        self.hover = None
        self._ts, self._series, self._bucket_ms = ts, series, bucket

    def _hp_dots(self, line, a, b):
        """Os eventos-chave (curve_marks) em cima da curva de HP do chefe, no ponto da linha desenhada no instante do
        golpe: bolinha na cor da força do golpe (maior quanto mais forte) e, na Lex, um anel em volta do golpe dobrado
        (um Firmamento dobrado: anel com a bolinha vermelha dentro)."""
        c, d = self.win.c, self._z()
        xs, ys = line

        def y_at(x):                                # altura da linha desenhada em x (entre dois pontos dela)
            i = bisect.bisect_left(xs, x)
            if i <= 0:
                return ys[0]
            if i >= len(xs):
                return ys[-1]
            span = xs[i] - xs[i - 1]
            return ys[i - 1] + (ys[i] - ys[i - 1]) * ((x - xs[i - 1]) / span if span else 0.0)
        bands = strength_colors(self.win)
        dots, rings, tf_rings = [], [], []
        for e, t in self.curve_marks(a, b):
            x = self.x_of(t)
            y = y_at(x)
            lex = e["kind"] == "lex"
            pct = e.get("hit_pct") if lex else e["pct"]
            band = tl.strength(pct) if pct is not None else 0
            col = bands[band] if pct is not None else self.win.color_of(e.get("target"))
            dots.append((band, x, y, col, DOT_R[band] * d))
            if lex:
                rings.append((x, y))
            if e.get("tf"):
                tf_rings.append((x, y))
        for _b, x, y, col, r in sorted(dots, key=lambda p: p[0]):     # os mais fortes por cima
            self.create_oval(x - r, y - r, x + r, y + r, fill=col, outline=c["panel"], width=max(1, d))
        lex, r = ink(self.win, tl.EVENT_COLORS["lex"]), 4.8 * d
        for x, y in rings:                          # por cima de tudo: o anel fica em volta do golpe dobrado
            self.create_oval(x - r, y - r, x + r, y + r, outline=lex, width=max(1, 1.6 * d))
        tfc, r = ink(self.win, tl.TRANSFORM_COLOR), TF_RING_R * d
        for x, y in tf_rings:                       # golpe dado transformado: um anel maior, por fora do da Lex
            self.create_oval(x - r, y - r, x + r, y + r, outline=tfc, width=max(1, 1.8 * d))

    def _dots_legend(self, lx, x1):
        """Legenda dos eventos-chave da curva de HP, depois da das curvas: golpe acima de 5% (bolinha) e Lex Aeterna
        que dobrou golpe forte (anel), só os que a luta tem."""
        c, f, d = self.win.c, self.win.f, self._z()
        names = {l["key"]: l["name"] for l in self.dots}
        marks = self.curve_marks(*self.full)
        kinds = {e["kind"] for e, _t in marks}
        tfs = {e["tf"] for e, _t in marks if e.get("tf")}
        items = []
        if "strong" in kinds:
            items.append(("strong", _("Golpes acima de %s do HP") % dec("%g%%" % (tl.STRENGTH_LIMITS[2] * 100))))
        if "lex" in kinds:
            items.append(("lex", _("%s que dobrou golpe forte") % names["lex"]))
        if tfs:
            items.append(("tf", _("Golpe dado transformado")))
        for key, text in items:
            w = f["small"].measure(text) + 30 * d
            if lx + w > x1:
                break
            cx, cy = lx + 5 * d, 11 * d
            if key == "lex":
                r = 4.5 * d
                self.create_oval(cx - r, cy - r, cx + r, cy + r, outline=ink(self.win, tl.EVENT_COLORS["lex"]),
                                 width=max(1, 1.6 * d))
            elif key == "tf":
                r = 5.2 * d
                self.create_oval(cx - r, cy - r, cx + r, cy + r, outline=ink(self.win, tl.TRANSFORM_COLOR),
                                 width=max(1, 1.8 * d))
            else:
                r = DOT_R[3] * d
                self.create_oval(cx - r, cy - r, cx + r, cy + r, fill=strength_colors(self.win)[3], outline=c["panel"],
                                 width=max(1, d))
            self.create_text(lx + 15 * d, 11 * d, text=text, anchor="w", fill=c["fg"], font=f["small"])
            lx += w

    def _bars(self, lane, ly, lh, a, b):
        """Mortes: uma listra fina por morte, na cor do jogador, da morte até a volta; as que acontecem ao mesmo tempo
        ficam uma embaixo da outra (até DEATH_ROWS; a partir daí dividem a última). As linhas são escolhidas com a
        luta toda, para não mudarem ao aproximar."""
        d = self._z()
        x0, x1 = self.layout["x0"], self.layout["x1"]
        top, bot = ly + 3 * d, ly + lh - 3 * d
        ends, placed = [], []
        for s, e, aid in lane["bars"]:
            r = next((i for i, end in enumerate(ends) if end <= s), None)
            if r is None:
                r = len(ends)
                ends.append(e)
            else:
                ends[r] = e
            placed.append((s, e, aid, r))
        rows = max(1, min(len(ends), DEATH_ROWS))
        h = (bot - top) / rows
        for s, e, aid, r in placed:
            if e < a or s > b:
                continue
            y = top + min(r, rows - 1) * h
            sx, ex = max(x0, self.x_of(s)), min(x1, self.x_of(e))
            self.create_rectangle(sx, y + 0.5, max(sx + 2, ex), y + max(1.5, h - 1), fill=self.win.color_of(aid),
                                  outline="")

    def _points(self, lane, ly, lh, a, b):
        c, f, d = self.win.c, self.win.f, self._z()
        mid = ly + lh / 2
        r = min(3.5 * d, lh / 3.5)
        color = lane["color"] or c["fg"]
        bands = strength_colors(self.win)
        items = [e for e in lane["items"] if a <= e["t"] <= b]
        biggest = max([e["value"] or 0 for e in items] + [1])
        xs = [self.x_of(e["t"]) for e in items]
        for k, e in enumerate(items):
            x = xs[k]
            if e["kind"] == "death":
                col = self.win.color_of(e["aid"])
                self.create_polygon(x, mid - r * 1.3, x + r, mid, x, mid + r * 1.3, x - r, mid, fill=col,
                                    outline=c["live"], width=max(1, d))
            elif e["kind"] == "res":
                col = self.win.color_of(e["aid"])
                self.create_oval(x - r * 0.8, mid - r * 0.8, x + r * 0.8, mid + r * 0.8, outline=col, width=max(1, d))
            elif e["kind"] == "reflect":
                h = (lh / 2 - 3 * d) * max(0.35, (e["value"] or 0) / biggest)
                self.create_rectangle(x - 2 * d, mid - h, x + 2 * d, mid + h, fill=color, outline="")
            elif e["kind"] in ("strong", "claw", "elo"):
                col = self.win.color_of(e["aid"]) if e["aid"] is not None else color
                if e.get("pct") is not None:                    # golpe forte: na cor da força dele
                    col = bands[tl.strength(e["pct"])]
                self.create_oval(x - r, mid - r, x + r, mid + r, fill=col, outline=color, width=max(1, d))
                if e.get("tf"):                                 # dado transformado: o anel dele em volta
                    k = r * 1.7
                    self.create_oval(x - k, mid - k, x + k, mid + k, outline=ink(self.win, tl.TRANSFORM_COLOR),
                                     width=max(1, 1.5 * d))
            elif e["kind"] == "lex":
                # Lex que dobrou um golpe: cheia, na cor de quem lançou; a que não dobrou nada: só o contorno
                col = self.win.color_of(e["aid"]) if e["aid"] is not None else color
                if e.get("used"):
                    self.create_oval(x - r, mid - r, x + r, mid + r, fill=col, outline=color, width=max(1, d))
                else:
                    self.create_oval(x - r * 0.8, mid - r * 0.8, x + r * 0.8, mid + r * 0.8, outline=col,
                                     width=max(1, 1.5 * d))
            else:
                self.create_line(x, ly + 3.5 * d, x, ly + lh - 3.5 * d, fill=color,
                                 width=max(1, (3 if e.get("prio") else 2) * d))
        # o nome das skills do chefe: os importantes sempre (Ganbantein, Fúria, Quebra que quebrou), os outros quando
        # cabem antes da próxima marca sem encostar num importante
        ticks = [(k, e) for k, e in enumerate(items) if e["kind"] not in (
            "death", "res", "reflect", "strong", "claw", "elo", "lex")]
        if not ticks or lane.get("nolabels"):
            return
        x1 = self.layout["x1"]
        for x, text, prio in lane_labels([e for _k, e in ticks], [xs[k] for k, _e in ticks],
                                         f["small"].measure, x1 - 2 * d, 10 * d, lead=3 * d):
            w = f["small"].measure(text)
            tx = max(self.layout["x0"], x)
            if prio:
                self.create_rectangle(tx - 2 * d, ly + 2.5 * d, tx + w + 2 * d, ly + lh - 2.5 * d, fill=c["track"],
                                      outline="")
            self.create_text(tx, mid, text=text, anchor="w", fill=c["fg"] if prio else c["muted"], font=f["small"])

    # ------------------------------------------------------------ mouse

    def _set_hover(self, x):
        self.hover = x
        self.delete("hover")
        if x is None or not self.full or not self.layout:
            return
        c, f, d = self.win.c, self.win.f, self._z()
        L = self.layout
        if not L["x0"] <= x <= L["x1"]:
            return
        t = self.t_of(x)
        bottom = L["lanes_end"]
        self.create_line(x, L["y0"], x, bottom, fill=c["muted"], tags="hover")
        lines = [(when(t), c["muted"])]
        rel = since(self.starts, t)
        if rel:
            lines.append((rel, c["muted"]))
        i = max(0, min(len(self._ts) - 1, int((t - self._ts[0]) // self._bucket_ms)))
        for cv, vals in self._series:
            if i < len(vals):
                v = vals[i]
                txt = "%d%%" % round(v * 100) if cv["axis"] == "pct" else full(round(v)) + "/s"
                lines.append(("%s: %s" % (cv["name"], txt), ink(self.win, cv["color"])))
        tol = max(100, (self.view[1] - self.view[0]) * 10 * d / max(1, L["x1"] - L["x0"]))
        for w in self.windows:                          # dentro da janela da troca de fase: até quando o dano conta
            if w["start"] <= t <= w["end"]:
                col = ink(self.win, tl.WINDOW_COLOR)
                we = _tenth(w["end"])                   # o ciclo inteiro: o começo é o fim menos o período
                ws = we - int(round((w["end"] - w["start"]) / 100.0)) * 100
                lines.append(("▮ %s · %s" % (_("Janela de dano"), w["name"]), col))
                lines.append(("    " + _("de %s a %s (entre duas conferências do servidor, a cada 2 s)")
                              % (when(ws), when(we)), col))
                lim = round(100 * w["limit"]) if w["limit"] else None
                if w.get("at") is not None:             # onde passou do limite (ou nasceu) e quanto faltava
                    wa = _tenth(w["at"])
                    parts = ([_("vida %s") % dec("%.1f%%" % (100 * w["hp"]))] if w.get("hp") is not None else []) \
                        + ([_("limite %d%%") % lim] if lim is not None else [])
                    at = when(wa) + (" (%s)" % ", ".join(parts) if parts else "")
                    text = (_("nasceu às %s, %s antes da conferência") if w["how"] == "nasceu"
                            else _("limite passado às %s, %s antes da conferência"))
                    lines.append(("    " + text % (at, _secs(we - wa)), col))
                elif lim is not None:                   # a vida estimada não mostra onde: só que foi nesse ciclo
                    lines.append(("    " + _("o limite de %d%% foi passado nesse intervalo") % lim, col))
                if w.get("died") is not None:
                    lines.append(("    " + _("chefe morto às %s") % when(_tenth(w["died"])), col))
        for lane in self.lanes:
            if lane["kind"] == "span":
                hit = next((item for item in lane["items"] if item[0] <= t <= item[1]), None)
                if hit is not None and lane.get("bars") is not None:     # mortes: só quem estava morto
                    lines.append(("● " + hit[3], ink(self.win, lane["color"] or c["fg"])))
                    hit = None
                if hit is not None:
                    text = "● " + lane["name"] + ((" " + hit[2]) if len(hit) > 2 else "")
                    lines.append((text, ink(self.win, lane["color"] or c["fg"])))
                    if len(hit) > 3 and hit[3]:                 # quem a Redenção protegia naquele trecho
                        lines.append(("    " + hit[3], ink(self.win, lane["color"] or c["fg"])))
                for t_cut, why in lane.get("cuts", ()):         # a área que o Ganbantein apagou
                    if abs(t_cut - t) <= tol:
                        lines.append(("✕ %s: %s" % (lane["name"], why), ink(self.win, tl.EVENT_COLORS["reflect"])))
        near = [e for lane in self.lanes if lane["kind"] == "point" for e in lane["items"] if abs(e["t"] - t) <= tol]
        if self.dots:                               # os eventos-chave da curva de HP também aparecem aqui
            seen = {id(e) for e in near}
            near += [e for e, _t in self.curve_marks(t - tol, t + tol) if id(e) not in seen]
        for e in sorted(near, key=lambda e: e["t"])[:10]:
            col = ink(self.win, self.win.color_of(e["aid"])) if e["aid"] is not None else c["fg"]
            who = (e["who"] + " ") if e["who"] else ""
            lines.append(("%s  %s%s%s" % (when(e["t"]), who, e["what"], (" — " + e["detail"]) if e["detail"] else ""),
                          col))
        w = max(f["small"].measure(s) for s, _c in lines) + 16 * d
        h = len(lines) * 16 * d + 8 * d
        bx = x + 12 * d if x + 12 * d + w < L["W"] - 4 * d else max(2, x - 12 * d - w)
        by = L["y0"] + 4 * d
        self.create_rectangle(bx, by, bx + w, by + h, fill=c["tip"], outline=c["grid"], tags="hover")
        for k, (s, col) in enumerate(lines):
            self.create_text(bx + 8 * d, by + 4 * d + k * 16 * d, text=s, anchor="nw", font=f["small"], fill=col,
                             tags="hover")

    def _motion(self, e):
        if self.drag is not None:
            return
        self._set_hover(e.x)

    def _press(self, e):
        if self.layout and self.layout["x0"] <= e.x <= self.layout["x1"]:
            self.drag = [e.x, None]

    def _drag(self, e):
        if self.drag is not None:
            self.drag[1] = min(max(e.x, self.layout["x0"]), self.layout["x1"])
            self.redraw()

    def _release(self, e):
        if self.drag is None:
            return
        start, end = self.drag
        self.drag = None
        if end is not None and abs(end - start) > 6:
            ta, tb = sorted((self.t_of(start), self.t_of(end)))
            if tb - ta < MIN_VIEW_MS:
                mid = (ta + tb) / 2
                ta, tb = mid - MIN_VIEW_MS / 2, mid + MIN_VIEW_MS / 2
            self.view = (ta, tb)
        elif self.on_click:
            self.focus = self.t_of(start)
            self.on_click(self.focus)
        self.redraw()

    def _wheel(self, e):
        if e.state & 0x4 or not self.full or not self.layout:
            return None                           # Ctrl + roda: tamanho da janela
        a, b = self.view
        t = self.t_of(e.x)
        k = 0.8 if e.delta > 0 else 1.25
        span = min(self.full[1] - self.full[0], max(MIN_VIEW_MS, (b - a) * k))
        frac = (t - a) / max(1, b - a)
        na = max(self.full[0], min(t - frac * span, self.full[1] - span))
        self.view = (na, na + span)
        self.redraw()
        return "break"


class TimelineTab:
    """Monta a aba e liga os controles: luta, média, curvas, jogadores, faixas e a lista de eventos."""

    def __init__(self, win, nb):
        self.win = win
        c = win.c
        self.key = None
        self.data = None
        self.cache = (None, None)
        self.on = {}                  # faixa/curva -> ligada (fica igual de uma luta para outra)
        self.players_on = None        # jogadores com curva própria (None = só quem gravou)
        self.panel_sig = None
        tab = tk.Frame(nb, bg=c["panel"])
        nb.add(tab, text=_("Linha do tempo"))
        self.frame = tab
        bar = tk.Frame(tab, bg=c["panel"])
        bar.pack(fill="x", padx=10, pady=(10, 4))
        win.label(bar, _("Luta:"), color="muted", bg="panel").pack(side="left")
        self.fight_var = tk.StringVar(win.top, "")
        self.fight_box = ttk.Combobox(bar, textvariable=self.fight_var, state="readonly", width=56,
                                      style="An.TCombobox", font=win.f["text"])
        self.fight_box.pack(side="left", padx=6)
        self.fight_box.bind("<<ComboboxSelected>>", lambda e: self.pick())
        self.fights = {}
        self.smooth_var = tk.StringVar(win.top, SMOOTH[2][1])
        sm = ttk.Combobox(bar, textvariable=self.smooth_var, values=[s[1] for s in SMOOTH], width=13,
                          state="readonly", style="An.TCombobox", font=win.f["text"])
        sm.pack(side="left", padx=(10, 0))
        sm.bind("<<ComboboxSelected>>", lambda e: self.draw())
        self.hp = HpPicker(bar, win)
        ttk.Button(bar, text=_("Ver a luta toda"), style="An.TButton",
                   command=lambda: self.chart.reset_view()).pack(side="right")
        win.label(tab, _("Arraste no gráfico ou gire a roda do mouse para aproximar; duplo clique volta. Passe o "
                         "mouse para ver o que acontecia em cada instante."), "small", "muted", "panel",
                  anchor="w").pack(fill="x", padx=12)
        pw = ttk.PanedWindow(tab, orient="vertical", style="An.TPanedwindow")
        pw.pack(fill="both", expand=True, pady=(4, 0))
        top = tk.Frame(pw, bg=c["panel"])
        bottom = tk.Frame(pw, bg=c["panel"])
        pw.add(top, weight=3)
        pw.add(bottom, weight=2)
        side_box = tk.Frame(top, bg=c["panel"], width=int(230 * win.dpi))
        side_box.pack(side="right", fill="y", padx=(0, 6))
        side_box.pack_propagate(False)
        self.side = ScrollFrame(side_box, win).inner
        self.chart = TimelineChart(top, win, on_click=self.time_picked, on_view=self.view_changed)
        self.chart.pack(side="left", fill="both", expand=True, padx=(4, 6), pady=(2, 4))
        self.bnb = ttk.Notebook(bottom, style="Sub.TNotebook")
        self.bnb.pack(fill="both", expand=True, padx=8, pady=(4, 8))
        ev_tab = tk.Frame(self.bnb, bg=c["panel"])
        self.bnb.add(ev_tab, text=_("Eventos"))
        ph_tab = tk.Frame(self.bnb, bg=c["panel"])
        self.bnb.add(ph_tab, text=_("Dano por fase"))
        ebar = tk.Frame(ev_tab, bg=c["panel"])
        ebar.pack(fill="x", padx=4, pady=(6, 4))
        self.ev_title = win.label(ebar, _("Eventos"), "head", bg="panel", anchor="w")
        self.ev_title.pack(side="left")
        win.label(ebar, _("Quem:"), color="muted", bg="panel").pack(side="left", padx=(16, 4))
        self.who_var = tk.StringVar(win.top, _("Jogadores marcados"))
        self.who_box = ttk.Combobox(ebar, textvariable=self.who_var, state="readonly", width=26,
                                    style="An.TCombobox", font=win.f["text"])
        self.who_box.pack(side="left")
        self.who_box.bind("<<ComboboxSelected>>", lambda e: self.fill_events())
        self.who_keys = {}
        self.visible_var = tk.BooleanVar(win.top, True)
        ttk.Checkbutton(ebar, text=_("Só o trecho visível do gráfico"), variable=self.visible_var,
                        style="An.TCheckbutton", command=self.fill_events).pack(side="left", padx=(16, 0))
        self.legend = tk.Frame(ebar, bg=c["panel"])  # cor pela força do golpe: o que cada cor quer dizer
        self.legend_sig = None
        self.table = Table(ev_tab, win, [
            ("time", _("Tempo"), 70, "e", "text"), ("since", _("Desde o começo"), 110, "w", "text"),
            ("what", _("O quê"), 230, "w", "text"),
            ("who", _("Quem"), 140, "w", "text"), ("detail", _("Detalhe"), 330, "w", "text")],
            height=6, on_select=self.event_picked, swatch=True)
        self.table.pack(fill="both", expand=True, padx=0, pady=(0, 4))
        # dano por fase: um resumo de cada fase e cada jogador por fase
        self.ph_sum = win.label(ph_tab, "", "text", "fg", "panel", anchor="w", justify="left")
        self.ph_sum.pack(fill="x", padx=6, pady=(8, 4))
        ui_parts.follow_wrap(ph_tab, self.ph_sum, 20)
        cols = [("name", _("Jogador"), 150, "w", "text"), ("job", _("Classe"), 120, "w", "text")]
        for i in range(3):
            cols += [("d%d" % i, _("Fase %d") % (i + 1), 110, "e", "big"), ("s%d" % i, "%", 60, "e", "pct"),
                     ("r%d" % i, "DPS", 90, "e", "big")]
        cols += [("total", _("Total"), 120, "e", "big"), ("share", _("% da luta"), 80, "e", "pct")]
        self.ph_table = Table(ph_tab, win, cols, height=6, swatch=True)
        self.ph_table.pack(fill="both", expand=True, padx=0, pady=(0, 4))

    # ------------------------------------------------------------ escolha da luta

    def pick(self):
        self.key = self.fights.get(self.fight_var.get())
        self.win.refresh(force=True)

    def refresh(self, c):
        rng = self.win.rng
        items = tl.fights(c, rng)
        self.fights = dict(items)
        labels = [lb for lb, _k in items]
        if list(self.fight_box["values"]) != labels:
            self.fight_box["values"] = labels
        keys = [k for _lb, k in items]
        if self.key not in keys:
            self.key = keys[0] if keys else None
        label = next((lb for lb, k in items if k == self.key), "")
        if self.fight_var.get() != label:
            self.fight_var.set(label)
        if self.key is None:
            self.data = None
            self.hp.sync(c, None)
            self.chart.set(None, [], [], [], 0)
            self.table.set_rows([], lambda r: 0)
            return
        self.hp.sync(c, self.key)
        sig = (id(c), c.version, self.key, rng, an.hp_choice(c, self.key))
        if self.cache[0] != sig:
            self.cache = (sig, tl.build(c, self.key, rng))
        keep = self.data is not None and self.data["key"] == self.key
        self.data = self.cache[1]
        if self.data is None:
            return
        for aid in self.data["players"]:
            self.win.color_of(aid)
        self.update_who(c)
        if self.players_on is None:
            self.players_on = {c.me} if c.me in self.data["players"] else set(self.data["players"][:1])
        self.build_side(c)
        self.draw(keep_view=keep)

    # ------------------------------------------------------------ controles do lado

    def build_side(self, c):
        d = self.data
        sig = (d["key"], tuple(l["key"] for l in d["lanes"]), tuple(d["players"]))
        if sig == self.panel_sig:
            return
        self.panel_sig = sig
        for w in self.side.winfo_children():
            w.destroy()
        win, col = self.win, self.win.c

        def head(text):
            win.label(self.side, text, "head", bg="panel", anchor="w").pack(fill="x", padx=6, pady=(8, 2))

        def check(key, text, color, default, store):
            var = tk.BooleanVar(win.top, store.get(key, default) if isinstance(store, dict) else key in store)
            color = ink(win, color)
            cb = tk.Checkbutton(self.side, text=text, variable=var, anchor="w", font=win.f["text"], fg=color,
                                bg=col["panel"], activebackground=col["panel"], activeforeground=color,
                                selectcolor=col["btn"], bd=0, highlightthickness=0,
                                command=lambda: self.toggle(key, var.get(), store))
            cb.pack(fill="x", padx=8)

        head(_("Curvas"))
        for key, name in CURVES:
            if key == "hp" and not d["hp_known"]:
                continue
            check(key, name, col["fg"] if key == "group" else (col["accent"] if key == "hp" else col["live"]),
                  key in ("group", "hp"), self.on)
        head(_("DPS de cada jogador"))
        for aid in d["players"]:
            mark = "" if aid in d["party"] or aid == c.me else _(" (fora do grupo)")
            if not d["dmg"].get(aid):
                mark += _(" (sem dano)")
            check(aid, c.name_of(aid) + mark, win.color_of(aid), False, self.players_on)
        spans = [l for l in d["lanes"] if l["kind"] == "span" and not l.get("area") and not l.get("player")]
        if spans:
            head(_("No chefe"))
            for lane in spans:
                check(lane["key"], lane["name"], lane["color"], lane["on"], self.on)
        areas = [l for l in d["lanes"] if l["kind"] == "span" and l.get("area")]
        if areas:
            head(_("Áreas no chão"))
            for lane in areas:
                check(lane["key"], lane["name"], lane["color"], lane["on"], self.on)
        # nos jogadores: a transformação de carta de cada um (Grand Pere) e a Redenção de cada Guardião Real
        mine = [l for l in d["lanes"] if l["kind"] == "span" and l.get("player")]
        if mine:
            head(_("Nos jogadores"))
            for lane in mine:
                check(lane["key"], lane["name"], lane["color"], lane["on"], self.on)
        points = [l for l in d["lanes"] if l["kind"] == "point"]
        if points:
            head(_("Eventos"))
            for lane in points:
                check(lane["key"], lane["name"], lane["color"] or col["fg"], lane["on"], self.on)
        only = [l for l in d["lanes"] if l["kind"] == "list"]
        if only:
            head(_("Só na lista de eventos"))
            for lane in only:
                check(lane["key"], lane["name"], lane["color"] or col["fg"], lane["on"], self.on)
            win.label(self.side, _("Dano: cada golpe, que acertou ou errou. Outras skills: o que foi usado sem causar "
                                   "dano (buffs, curas, debuffs) e as conjurações."), "small", "muted", "panel",
                      anchor="w", justify="left", wraplength=int(205 * win.dpi)).pack(fill="x", padx=8, pady=(2, 0))
        head(_("Marcações de fase"))
        check("marks", _("Fases e clímax"), col["fg"], True, self.on)
        if d.get("windows"):
            check("window", _("Janela de dano"), tl.WINDOW_COLOR, True, self.on)

    def toggle(self, key, value, store):
        if isinstance(store, dict):
            store[key] = value
        elif value:
            store.add(key)
        else:
            store.discard(key)
        self.draw(keep_view=True)
        if store is self.players_on or isinstance(store, dict):
            self.fill_events()                    # a lista de eventos segue o que está marcado

    # ------------------------------------------------------------ desenho

    def lane_on(self, lane):
        return self.on.get(lane["key"], lane["on"])

    def draw(self, keep_view=True):
        d = self.data
        if d is None:
            return
        c = self.win.c
        curves = []
        if self.on.get("group", True):
            curves.append(dict(name=_("DPS do grupo"), color=c["fg"], points=[(t, v) for t, _a, v in d["out"]],
                               axis="dps", kind="rate", width=2.4))
        for aid in d["players"]:
            if aid in self.players_on:
                curves.append(dict(name=d["names"].get(aid, "?"), color=self.win.color_of(aid),
                                   points=[(t, v) for t, a, v in d["out"] if a == aid], axis="dps", kind="rate",
                                   width=1.6))
        if self.on.get("taken", False):
            curves.append(dict(name=_("Dano recebido pelo grupo"), color=c["live"],
                               points=[(t, v) for t, _a, v in d["taken"]], axis="dps", kind="rate", width=1.6))
        if self.on.get("hp", True) and d["hp_known"]:
            level = " · ".join(filter(None, (d["hp_label"], num(d["hp_max"]))))      # "Nível 1 · 800M"
            curves.append(dict(name=_("HP do chefe (%s)") % level, color=c["accent"], points=d["hp"], axis="pct",
                               kind="step", width=1.8))
        lanes = [l for l in d["lanes"] if self.lane_on(l) and l["kind"] != "list"]
        # golpes fortes e Lex Aeterna: só os eventos-chave, em cima da curva de HP (CURVE_BAND); sem a curva, nas faixas
        dots = []
        if curves and curves[-1]["axis"] == "pct":
            dots = [l for l in lanes if l["key"] in DOT_LANES]
            lanes = [l for l in lanes if l["key"] not in DOT_LANES]
        marks = d["marks"] if self.on.get("marks", True) else []
        windows = (d.get("windows") or []) if self.on.get("window", True) else []
        smooth = next((ms for ms, lb in SMOOTH if lb == self.smooth_var.get()), 3000)
        self._filled = False
        self.chart.set((d["t0"], d["t1"]), curves, lanes, marks, smooth, keep_view=keep_view, starts=d["starts"],
                       dots=dots, windows=windows)
        if not self._filled:                      # o gráfico já encheu a lista ao avisar o trecho visível: uma vez basta
            self.fill_events()
        self.fill_phases()

    def fill_phases(self):
        d = self.data
        phases, rows = d.get("phase_dmg") or ([], [])
        self.ph_sum.configure(text="   ·   ".join(
            _("%s: %s em %s (%s/s), %d jogador(es)") % (p["name"], full(p["total"]), dur(p["ms"]), num(p["dps"]),
                                                      p["players"]) for p in phases))
        keys = ["name", "job"] + [k % p["i"] for p in phases for k in ("d%d", "s%d", "r%d")] + ["total", "share"]
        titles = {"d%d" % p["i"]: p["name"] for p in phases}
        if len(phases) <= 1:
            keys = [k for k in keys if not k.startswith(("s", "r")) or k == "share"]
        self.ph_table.show(keys, titles)
        self.ph_table.set_rows(rows, lambda r: r["key"], lambda r: ["me"] if r["me"] else [],
                               lambda r: self.win.color_of(r["aid"]))

    # ------------------------------------------------------------ lista de eventos

    def update_who(self, c):
        """Opções do filtro "Quem": os jogadores marcados no gráfico (padrão), todos, chefe e monstros e cada
        jogador da luta."""
        d = self.data
        keys = collections.OrderedDict([(_("Jogadores marcados"), "marked"), (_("Todos"), None),
                                        (_("Chefe e monstros"), "mob")])
        for aid in d["players"]:
            keys[c.name_of(aid)] = aid
        if list(self.who_keys) != list(keys):
            self.who_keys = keys
            self.who_box["values"] = list(keys)
        if self.who_var.get() not in keys:
            self.who_var.set(_("Jogadores marcados"))

    def view_changed(self, view):
        if self.visible_var.get():
            self.fill_events()

    def fill_events(self):
        """Eventos das marcações ligadas, de quem foi escolhido e (se marcado) só do trecho visível do gráfico."""
        self._filled = True
        d = self.data
        if d is None:
            self.table.set_rows([], lambda r: 0)
            return
        c = self.win.c
        on = {l["key"] for l in d["lanes"] if self.lane_on(l)}
        who = self.who_keys.get(self.who_var.get())
        marked = self.players_on or set()
        view = self.chart.view if self.visible_var.get() else None
        rows = []
        events = d["events"]
        if "hits" in on or "mobhits" in on:       # os golpe a golpe só são montados quando alguém liga a faixa
            events = events + d["hit_events"]()
        for e in events + d["lane_events"]:
            if e["lane"] not in on or (e["lane"] == "strong" and "hits" in on):
                continue                          # com todos os golpes ligados, o forte já vem marcado neles
            if e.get("lex") and "lex" in on:
                continue                          # a Lex no chefe já está na faixa dela, com o golpe que dobrou
            if view is not None and not view[0] <= e["t"] <= view[1]:
                continue
            if who == "mob" and not (e.get("mob") or e["kind"] == "status"):
                continue
            if who == "marked" and e["aid"] not in marked and e.get("target") not in marked:
                continue                          # só o que os jogadores marcados fizeram ou receberam
            if who not in (None, "mob", "marked") and e["aid"] != who and e.get("target") != who:
                continue
            rows.append(e)
        # no mesmo instante, a ordem de sempre: marcações, golpes, outras skills e por fim o começo e fim dos status
        rows.sort(key=lambda e: (e["t"], ROW_ORDER.get(e["kind"], 0)))
        colors = {l["key"]: l["color"] or c["fg"] for l in d["lanes"]}
        mode = STRENGTH_STYLE
        self.style_strength(mode)
        for i, e in enumerate(rows):
            e["time"] = when(e["t"])
            e["since"] = since(d["starts"], e["t"], short=True)
            e["row"] = "%d|%s|%s" % (e["t"], e["lane"], i)
            e["zebra"] = i % 2
        tags = None
        if mode == "text":
            tags = lambda e: ["str%d" % tl.strength(e["pct"])] if "pct" in e else []      # noqa: E731
        elif mode == "row":
            tags = lambda e: (["str%d" % tl.strength(e["pct"])] if "pct" in e      # noqa: E731
                              else ["zebra"] if e["zebra"] else [])
        zoomed = view is not None and self.chart.full is not None and tuple(view) != tuple(self.chart.full)
        self.ev_title.configure(text=(_("Eventos — %d no trecho visível") if zoomed else _("Eventos — %d")) % len(rows))
        self.table.set_rows(rows, lambda e: e["row"], tags,
                            lambda e: self.win.color_of(e["aid"]) if e["aid"] is not None else colors.get(e["lane"], c["fg"]))

    def style_strength(self, mode):
        """Cor pela força do golpe: as marcas das linhas da lista (cor do texto ou do fundo) e a legenda
        acima dela. No fundo, a listra das linhas ímpares sai: no Tk vale a marca criada antes, e a listra ("odd")
        cobriria a cor da força; a listra volta nas linhas sem força pela marca "zebra" (criada depois das da força)."""
        if mode == self.legend_sig:
            return
        self.legend_sig = mode
        win, c, tree = self.win, self.win.c, self.table.tree
        texts = strength_colors(win)
        tints = strength_tints(win)
        for i in range(4):
            tree.tag_configure("str%d" % i, foreground=texts[i] if mode == "text" else "",
                               background=tints[i] if mode == "row" else "")
        tree.tag_configure("zebra", background=c["row_alt"])
        tree.tag_configure("odd", background="" if mode == "row" else c["row_alt"])
        for w in self.legend.winfo_children():
            w.destroy()
        if mode == "off":
            self.legend.pack_forget()
            return
        win.label(self.legend, _("Força do golpe (% do HP do chefe):"), "small", "muted", "panel").pack(side="left")
        for i, text in enumerate(strength_labels()):
            tk.Label(self.legend, text=text, font=win.f["small"], fg=texts[i] if mode == "text" else c["fg"],
                     bg=tints[i] if mode == "row" else c["panel"], padx=5).pack(side="left", padx=(4, 0))
        self.legend.pack(side="right", padx=(10, 4))

    def event_picked(self, row):
        if row is not None:
            self.chart.show_time(row["t"])

    def time_picked(self, t):
        """Clique no gráfico: a lista pula para o primeiro evento daquele instante em diante."""
        rows = sorted(self.table.rows.values(), key=lambda r: r["t"])
        row = next((r for r in rows if r["t"] >= t - 150), rows[-1] if rows else None)
        if row is not None:
            tree = self.table.tree
            tree.selection_set(row["row"])
            tree.see(row["row"])
