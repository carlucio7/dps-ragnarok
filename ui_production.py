# -*- coding: utf-8 -*-
"""Aba Produtividade da análise: a sessão de produção do replay aberto (o quadro que o usuário aprovou em 2026-11-18:
cartões, "Produtividade ao longo da sessão", colunas por minuto com a média tracejada e a grade com a quantidade de
cada minuto), a Bancada de Poções (rendimento esperado pelas fórmulas da browiki e custo por unidade) e os cartões do
modo produção do widget (o que ele mostra e que buffs avisar).
"""

import math
import sys
import time
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

import cards
import i18n
import meter
import production as pr
import sounds
import stats
import ui_parts
from analysis_ui import ScrollFrame, Table
from fmt import dur, full, num
from i18n import _

SKILL_ORDER = (pr.BIONIC, pr.S_PHARMACY, pr.PHARMACY, pr.COOKING)
ORIGINS = {"shop": "loja", "cart": "carrinho", "storage": "armazém", "other": "outro"}
TIME_PARTS = [("craft", "Criando"), ("buy", "Comprando (loja ou sentado)"), ("cart", "Carrinho ou armazém"),
              ("stop", "Parado")]
SRC_TAG = {"replay": "do replay", "user": "você", "default": "padrão", "npc": "NPC"}
STAT_NAMES = {"int": "INT", "dex": "DES", "luk": "SOR", "crt": "CRV", "aspd": "ASPD"}
# quando o modo produção avisa um buff (na ordem de production.ALERT_WHEN; o modelo dos efeitos acompanhados)
ALERT_WHEN_TEXT = ("Sem aviso", "Ao começar", "Ao acabar", "Antes de acabar")
TONE_TEXT = {"grave": "Grave", "medio": "Médio", "agudo": "Agudo", "bem agudo": "Bem agudo"}   # os da aba Cartões


def _fx_text(s, n):
    """O que um "E se eu usar..." soma: "+15 SOR"; o Vanilmirth, "+5% em Preparar Poção"."""
    if s == "pp":
        return _("+%d%% em %s") % (n, meter.skill_name(pr.PHARMACY))
    return "+%d %s" % (n, _(STAT_NAMES[s]))


def _lum(h):
    r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _nice_step(top, n=6):
    target = max(1.0, top * 1.17)
    for step in (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000, 20000, 25000, 50000,
                 100000):
        if math.ceil(target / step) <= n:
            return math.ceil(target / step) * step, step
    return math.ceil(target / 100000) * 100000, 100000


def _fmt1(v):
    s = "%.1f" % v
    return s if i18n.LANG == "en" else s.replace(".", ",")


def _fmt2(v):
    s = "%.2f" % v
    return s if i18n.LANG == "en" else s.replace(".", ",")


def _pct(p):
    if p >= 0.9995:
        return "100%"
    if 0 < p < 0.001:
        return "<" + _fmt1(0.1) + "%"
    return _fmt1(100 * p) + "%"


def _clock(rec_at, ms):
    try:
        s = (rec_at[3] * 3600 + rec_at[4] * 60 + rec_at[5] + int(ms // 1000)) % 86400
    except (TypeError, IndexError):
        s = int(ms // 1000)
    return "%02d:%02d" % (s // 3600, s // 60 % 60)


def _crafts_txt(n):
    return _("1 criação") if n == 1 else _("%s criações") % full(n)


def _rr(x0, y0, x1, y1, r):
    """Os pontos de um retângulo arredondado (create_polygon com smooth=True)."""
    r = max(0.0, min(r, (x1 - x0) / 2.0, (y1 - y0) / 2.0))
    return [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1, x0, y1,
            x0, y1 - r, x0, y0 + r, x0, y0]


def _on(color):
    """A cor do texto em cima de `color`."""
    return "#111111" if _lum(color) > 0.5 else "#ffffff"


class ProductionTab:
    def __init__(self, win, nb):
        self.win = win
        c = win.c
        tab = tk.Frame(nb, bg=c["panel"])
        nb.add(tab, text=_("Produtividade"))
        self.tab = tab
        self.sub = ttk.Notebook(tab, style="Sub.TNotebook")
        self.sub.pack(fill="both", expand=True, padx=6, pady=(6, 4))
        self.session = SessionPage(self, self.sub)
        self.bench = BenchPage(self, self.sub)
        self.cards = CardsPage(self, self.sub)
        self.history = HistoryPage(self, self.sub)
        self.sub.bind("<<NotebookTabChanged>>", lambda e: self.refresh(self.win.combat(), force=True))
        self.sig = None

    def cfg(self):
        return self.win.app.cfg

    def save(self):
        try:
            self.win.app.save()
        except Exception:  # noqa: BLE001 - salvar a configuração não pode derrubar a aba
            pass

    def page(self):
        try:
            return self.sub.index(self.sub.select())
        except tk.TclError:
            return 0

    def show_bench(self):
        self.sub.select(1)

    def refresh(self, c, force=False):
        page = self.page()
        if page == 3:                          # o Histórico não depende do replay aberto
            self.history.refresh(force=force)
            return
        tr = c.prod if c is not None else None
        sig = (page, id(c), tr.version if tr else None, int(c.now // 5000) if c is not None else 0)
        if sig == self.sig and not force:
            return
        self.sig = sig
        if page == 0:
            self.session.refresh(c)
        elif page == 1:
            self.bench.refresh(c)
        else:
            self.cards.refresh(c)


# ------------------------------------------------------------ Sessão

class SessionPage:
    """O quadro aprovado, desenhado num Canvas só (cartões, produtividade, gráfico e grade), e as tabelas de tempo,
    rendimento, custo e material embaixo."""

    def __init__(self, owner, nb):
        self.owner = owner
        win = self.win = owner.win
        c = win.c
        tab = tk.Frame(nb, bg=c["panel"])
        nb.add(tab, text=_("Sessão"))
        self.scroll = ScrollFrame(tab, win)
        inner = self.scroll.inner
        self.board = tk.Canvas(inner, bg=c["panel"], highlightthickness=0, bd=0, height=200)
        self.board.pack(fill="x", padx=10, pady=(8, 0))
        self.board.bind("<Configure>", lambda e: self.draw())
        self.board.bind("<Motion>", self.hover)
        self.board.bind("<Leave>", lambda e: self.tip.hide())
        self.board.bind("<Button-1>", self.click)
        self.tip = ui_parts.Tip(win)
        self.data = None
        self.c = None
        self.hits = []
        self.width = 0

    def refresh(self, c):
        self.c = c
        dark = _lum(self.win.c["bg"]) < 0.5
        self.data = pr.summarize(c, dark=dark) if c is not None else None
        self.draw()

    # ---------------------------------------------------------- desenho

    def text(self, x, y, txt, font="text", color="fg", anchor="nw", width=None, **kw):
        cv = self.board
        args = dict(text=txt, font=self.win.f[font], fill=self.win.c.get(color, color), anchor=anchor)
        if width:
            args["width"] = width
        args.update(kw)
        return cv.create_text(x, y, **args)

    def draw(self):
        cv = self.board
        cv.delete("all")
        self.hits = []
        win, col = self.win, self.win.c
        z = win.dpi * getattr(win, "zoom", 1.0)
        W = max(200, cv.winfo_width())
        self.width = W
        d = self.data
        y = 6 * z
        if d is None:
            msg = (_("Nenhuma criação neste replay.") if self.c is not None else _("Sem replay aberto."))
            self.text(0, y, msg, "head")
            y += 26 * z
            hint = _("A aba conta o que você cria com Preparar Poção, Culinária Avançada, Farmacologia Avançada e "
                     "Manipular Poção: cada item por minuto, de onde veio o material, quanto custou e onde foi o "
                     "tempo. Ao vivo, a primeira criação pergunta no widget se você quer começar a sessão de "
                     "produção. Antes de produzir, confira a Bancada de Poções ao lado.")
            tid = self.text(0, y, hint, "text", "muted", width=min(W, 760 * z))
            y = cv.bbox(tid)[3] + 10 * z
            cv.configure(height=y)
            return
        items = d["items"][:8]
        stack = sorted(items, key=lambda it: it["first"])
        rec_at = self.c.session.recorded_at
        # cabeçalho
        skills = sorted({(it["skill"], it["level"]) for it in items if it["skill"]}, key=lambda s: s[0])
        head = " · ".join(_("%s nível %d") % (meter.skill_name(s), lv) if lv else meter.skill_name(s)
                          for s, lv in skills)
        self.text(0, y, _("Sessão de produção") + (" · " + head if head else ""), "head")
        y += 24 * z
        y = self.draw_profit(y, W, z)          # o lucro da sessão em destaque (o usuário, teste36)
        # cartões: um por item e o total
        tiles = [(it["short"], full(it["total"]), _crafts_txt(it["crafts"]),
                  (_("minuto %d") % (it["first"] + 1)) if it["first"] == it["last"]
                  else _("minutos %d a %d") % (it["first"] + 1, it["last"] + 1), it["color"]) for it in items]
        if len(items) > 1:
            mins = int(d["t_end"] // 60000)
            tiles.append((_("Total"), full(d["total"]["units"]), _crafts_txt(d["total"]["crafts"]),
                          _("em %d minutos") % mins if mins != 1 else _("em 1 minuto"), None))
        gap = 12 * z
        cols = max(1, min(len(tiles), int((W + gap) // (150 * z + gap))))
        tw = (W - gap * (cols - 1)) / cols
        th = 84 * z
        for k, (name, value, sub1, sub2, color) in enumerate(tiles):
            r, cidx = divmod(k, cols)
            x0, y0 = cidx * (tw + gap), y + r * (th + gap)
            cv.create_rectangle(x0, y0, x0 + tw, y0 + th, fill=col["tile"], outline="")
            tx = x0 + 12 * z
            if color:
                cv.create_rectangle(tx, y0 + 13 * z, tx + 10 * z, y0 + 23 * z, fill=color, outline="")
                tx += 16 * z
            self.text(tx, y0 + 10 * z, name, "small", "muted")
            self.text(x0 + 12 * z, y0 + 28 * z, value, "tile")
            self.text(x0 + 12 * z, y0 + 54 * z, sub1 + "\n" + sub2, "small", "muted")
        y += ((len(tiles) + cols - 1) // cols) * (th + gap)
        # produtividade ao longo da sessão
        lines = []
        for it in sorted(items, key=lambda it: -it["total"]):
            lines.append((it["color"], pr.rate_line(it["short"], full(round(it["avg_on"])), it["minutes_on"])))
        if len(items) > 1:
            unit = d["unit"]
            what = (pr.plural_pt(unit).lower() if i18n.LANG == "pt" and unit and len(unit.split()) == 1
                    else _("itens"))
            lines.append((None, _("%s %s por minuto em produção, somando os %d · %d min") % (
                full(round(d["total"]["avg_on"])), what, len(items), d["total"]["minutes_on"])))
        bh = (30 + 20 * len(lines)) * z
        cv.create_rectangle(0, y, W, y + bh, fill=col["tile"], outline="")
        self.text(16 * z, y + 8 * z, _("Produtividade ao longo da sessão"), "head", "muted")
        ly = y + 30 * z
        for color, txt in lines:
            if color:
                cv.create_rectangle(16 * z, ly + 4 * z, 26 * z, ly + 14 * z, fill=color, outline="")
            self.text(34 * z, ly, txt, "text")
            ly += 20 * z
        y += bh + 16 * z
        # gráfico: colunas empilhadas por minuto, média em produção de cada item tracejada
        n = d["n_min"]
        peak = max([m["total"] for m in d["minutes"]] + [1])
        ymax, ystep = _nice_step(peak)
        left = max(win.f["small"].measure(full(ymax)), 30 * z) + 12 * z
        ch = 260 * z
        top, bottom = y + 22 * z, y + ch
        pw = W - left - 8 * z
        cv.create_text(left - 8 * z, top - 18 * z, text=_("por minuto"), anchor="w", font=win.f["small"],
                       fill=col["muted"])
        k = 0
        while k <= ymax:
            yy = bottom - (bottom - top) * k / float(ymax)
            cv.create_line(left, yy, W - 8 * z, yy, fill=col["grid"])
            cv.create_text(left - 6 * z, yy, text=full(k), anchor="e", font=win.f["small"], fill=col["muted"])
            k += ystep
        slot = pw / float(n)
        bw = max(1.0, slot * 0.8)
        for i in range(n):
            x0 = left + i * slot + (slot - bw) / 2
            acc = 0
            for it in stack:
                v = it["u"][i]
                if not v:
                    continue
                y1 = bottom - (bottom - top) * acc / float(ymax)
                acc += v
                y2 = bottom - (bottom - top) * acc / float(ymax)
                cv.create_rectangle(x0, y2, x0 + bw, y1, fill=it["color"], outline="")
            self.hits.append(((x0 - (slot - bw) / 2, top, x0 + bw + (slot - bw) / 2, bottom), ("min", i)))
        step = 5 if n <= 60 else 10 if n <= 120 else 15 if n <= 240 else 30
        for i in range(n):
            if i == 0 or (i + 1) % step == 0:
                cv.create_text(left + (i + 0.5) * slot, bottom + 4 * z, text=str(i + 1), anchor="n",
                               font=win.f["small"], fill=col["muted"])
        cv.create_line(left, bottom, W - 8 * z, bottom, fill=col["muted"])
        cv.create_text(left + pw / 2, bottom + 20 * z, anchor="n", font=win.f["small"], fill=col["muted"],
                       text=_("minuto da gravação (início às %s)") % _clock(rec_at, 0))
        # médias tracejadas (só quando os itens vêm um depois do outro, como no quadro aprovado)
        spans = sorted((it["first"], it["last"]) for it in items)
        serial = all(b0 - a1 + 1 <= 1 for (a0, b0), (a1, b1) in zip(spans, spans[1:]))
        boxes = []
        if serial:
            for it in stack:
                yy = bottom - (bottom - top) * it["avg_on"] / float(ymax)
                cv.create_line(left + it["first"] * slot, yy, left + (it["last"] + 1) * slot, yy, fill=col["fg"],
                               width=max(1, int(2 * z)), dash=(6, 4))
                txt = _("%s · média %s") % (it["short"], full(round(it["avg_on"])))
                w = win.f["small"].measure(txt)
                x0 = left + (it["first"] + it["last"] + 1) / 2.0 * slot - w / 2
                x0 = max(left, min(W - 8 * z - w, x0))
                if any(x0 < r + 8 * z and x0 + w > l - 8 * z for l, r in boxes):
                    continue
                boxes.append((x0, x0 + w))
                self.text(x0, top - 2 * z, txt, "small", "fg")
        y = bottom + 44 * z
        # grade de minutos: 10 por linha, com a hora do começo da linha
        lab_w = 46 * z
        cw = (W - lab_w - 9 * 4 * z) / 10.0
        rh = 50 * z
        for r in range((n + 9) // 10):
            yy = y + r * (rh + 4 * z)
            self.text(0, yy + rh / 2, _clock(rec_at, r * 600000), "small", "muted", anchor="w")
            for cidx in range(10):
                i = r * 10 + cidx
                if i >= n:
                    break
                x0 = lab_w + cidx * (cw + 4 * z)
                cv.create_rectangle(x0, yy, x0 + cw, yy + rh, fill=col["tile"], outline="")
                parts = [it for it in items if it["u"][i]]
                self.text(x0 + 6 * z, yy + 4 * z, _("min %d") % (i + 1), "small", "muted")
                if not parts:
                    val = "–"
                elif len(parts) == 2:
                    val = "·".join(full(it["u"][i]) for it in parts)
                else:
                    val = full(sum(it["u"][i] for it in parts))
                self.text(x0 + 6 * z, yy + 18 * z, val, "head", "fg" if parts else "muted")
                bx = x0 + 6 * z
                for it in parts:
                    w = max(2 * z, (cw - 12 * z) * it["u"][i] / float(peak))
                    cv.create_rectangle(bx, yy + rh - 10 * z, bx + w, yy + rh - 6 * z, fill=it["color"], outline="")
                    bx += w + 2 * z
                self.hits.append(((x0, yy, x0 + cw, yy + rh), ("min", i)))
        y += ((n + 9) // 10) * (rh + 4 * z) + 18 * z
        y = self.draw_tables(y, W, z)
        cv.configure(height=y + 10 * z)

    def section(self, y, title, z):
        self.text(0, y, title, "head")
        return y + 24 * z

    def row(self, y, W, z, cells, color=None, bar=None, muted=False):
        """Uma linha de tabela: cells = [(texto, x relativo 0..1, âncora)]; bar = (fração, cor) embaixo."""
        cv = self.board
        h = 22 * z
        lead = 0
        if color:
            cv.create_rectangle(0, y + 6 * z, 10 * z, y + 16 * z, fill=color, outline="")
            lead = 16 * z
        for k, (txt, fx, anchor) in enumerate(cells):
            self.text(fx * W + (lead if k == 0 else 0), y + h / 2, txt, "text", "muted" if muted else "fg",
                      anchor=anchor)
        if bar:
            frac, bc = bar
            cv.create_rectangle(0, y + h, W, y + h + 3 * z, fill=self.win.c["track"], outline="")
            cv.create_rectangle(0, y + h, max(0, min(1, frac)) * W, y + h + 3 * z, fill=bc, outline="")
            h += 6 * z
        return y + h + 2 * z

    # ---------------------------------------------------------- o lucro no topo

    def draw_profit(self, y, W, z):
        """O lucro estimado da sessão em destaque no topo (o usuário, teste36: "deixe o lucro da sessão com destaque no
        topo"): o valor grande, a venda, o material, o lucro por hora e o gasto na loja do lado, e a faixa com a parte
        do material e a do lucro na venda. Sem preço de venda, o convite para informar na Bancada (o clique abre)."""
        cv, col, f = self.board, self.win.c, self.win.f
        d, c = self.data, self.c
        pp = pr.profit_parts(self.owner.cfg(), c, d)
        has = pp["priced"] > 0
        good = pp["profit"] >= 0
        h = (100 if has else 64) * z
        cv.create_polygon(_rr(0, y, W, y + h, 10 * z), smooth=True, fill=col["tile"], outline="")
        cv.create_polygon(_rr(0, y, 6 * z, y + h, 3 * z), smooth=True,
                          fill=(col["good"] if good else col["bad"]) if has else col["muted"], outline="")
        x = 22 * z
        self.text(x, y + 10 * z, _("Lucro estimado da sessão").upper(), "small", "muted")
        span = (d["time"] or {}).get("total") or 0
        side = []
        if has:
            side.append((_("Venda"), full(round(pp["revenue"])) + " z"))
            side.append((_("Material"), full(round(pp["cost"])) + " z"))
            if span >= 60000:
                side.append((_("Lucro por hora"), full(round(pp["profit"] * 3600000.0 / span)) + " z"))
        if d["spent"]:
            side.append((_("Gasto na loja"), full(d["spent"]) + " z"))
        if has:
            big = full(round(pp["profit"])) + " z"
            self.text(x, y + 26 * z, big, "big", "fg" if good else "bad")
            left_end = x + f["big"].measure(big) + 30 * z
        else:
            tid = self.text(x, y + 30 * z, _("Informe os preços de venda na Bancada de Poções para ver o lucro"), "head",
                            "accent")
            b = cv.bbox(tid)
            cv.create_line(b[0], b[3], b[2], b[3], fill=col["accent"])
            self.hits.append(((b[0], b[1], b[2], b[3]), ("bench", None)))
            left_end = b[2] + 30 * z
        sx = W - 18 * z                       # os números do lado, da direita para a esquerda, enquanto couberem
        for label, value in reversed(side):
            w = max(f["head"].measure(value), f["small"].measure(label.upper()))
            if sx - w < left_end:
                break
            self.text(sx, y + 10 * z, label.upper(), "small", "muted", anchor="ne")
            self.text(sx, y + 28 * z, value, "head", anchor="ne")
            sx -= w + 28 * z
        if has and pp["revenue"] > 0:
            by = y + 66 * z
            cost = min(1.0, pp["cost"] / pp["revenue"])
            parts = [(cost, ui_parts.mix(col["tile"], col["muted"], 0.7)), (1.0 - cost, col["good"])] if good \
                else [(1.0, col["bad"])]
            self.seg_bar(x, by, W - 18 * z, 12 * z, parts, z)
            note = (_("material %s da venda · lucro %s") % (_pct(cost), _pct(1.0 - cost))) if good \
                else _("o material custou mais que a venda")
            if pp["unpriced"]:
                note += " · " + (_("1 item sem preço de venda") if pp["unpriced"] == 1
                                 else _("%d itens sem preço de venda") % pp["unpriced"])
            self.text(x, by + 16 * z, note, "small", "muted")
        return y + h + 14 * z

    # ---------------------------------------------------------- a parte de baixo, em quadros

    def draw_tables(self, y, W, z):
        """A parte de baixo em quadros (o usuário, teste36: "Na parte de baixo adicione mais cores, linhas, quadros"):
        onde foi o tempo (a faixa da sessão, uma por produto e o jogo), o rendimento de cada item (a faixa de quanto
        saiu por criação e as falhas), custo e lucro (a conta de cada unidade) e o material (de onde veio)."""
        y = self.panel_time(y, W, z)
        y = self.panel_yield(y, W, z)
        y = self.panel_cost(y, W, z)
        return self.panel_material(y, W, z)

    def panel(self, y, W, z, title, note=None):
        """Começa um quadro: o fundo arredondado, a faixa na cor de destaque à esquerda e o título (com uma nota ao
        lado). end_panel acerta a altura quando o conteúdo acaba."""
        cv, col = self.board, self.win.c
        bg = cv.create_polygon(_rr(0, y, W, y + 44 * z, 10 * z), smooth=True, fill=col["tile"], outline="")
        stripe = cv.create_polygon(_rr(0, y, 5 * z, y + 44 * z, 2.5 * z), smooth=True, fill=col["accent"], outline="")
        tid = self.text(22 * z, y + 12 * z, title, "head")
        if note:
            self.text(cv.bbox(tid)[2] + 10 * z, y + 14 * z, note, "small", "muted")
        return dict(y=y, bg=bg, stripe=stripe), y + 42 * z

    def end_panel(self, pn, y, W, z):
        cv = self.board
        y1 = y + 10 * z
        cv.coords(pn["bg"], *_rr(0, pn["y"], W, y1, 10 * z))
        cv.coords(pn["stripe"], *_rr(0, pn["y"], 5 * z, y1, 2.5 * z))
        return y1 + 16 * z

    def seg_bar(self, x0, y, x1, h, parts, z, labels=False, fill=True):
        """Uma faixa em pedaços [(fração, cor)], com 2 px entre eles e as pontas arredondadas, em cima do trilho.
        fill: os pedaços enchem a faixa (frações relativas); senão, cada fração é da largura toda. labels: o % dentro
        dos pedaços largos."""
        cv, col = self.board, self.win.c
        cv.create_polygon(_rr(x0, y, x1, y + h, min(4 * z, h / 2.0)), smooth=True, fill=col["track"], outline="")
        parts = [(fr, c) for fr, c in parts if fr > 0]
        norm = (sum(fr for fr, _c in parts) or 1.0) if fill else 1.0
        gap = 2 * z
        room = (x1 - x0) - gap * max(0, len(parts) - 1)
        x = x0
        for fr, color in parts:
            w = room * fr / norm
            if w >= 1:
                cv.create_polygon(_rr(x, y, x + w, y + h, min(3 * z, h / 2.0, w / 2.0)), smooth=True, fill=color,
                                  outline="")
                if labels and w >= 46 * z:
                    cv.create_text(x + w / 2, y + h / 2, text=_pct(fr / norm), font=self.win.f["small"],
                                   fill=_on(color))
            x += w + gap

    def pill(self, x, y, text, color, z):
        """Uma etiqueta arredondada na cor dada (as origens do material); devolve onde ela acaba."""
        cv, col, font = self.board, self.win.c, self.win.f["small"]
        w, h = font.measure(text) + 14 * z, 18 * z
        cv.create_polygon(_rr(x, y, x + w, y + h, h / 2.0), smooth=True, fill=ui_parts.mix(col["tile"], color, 0.22),
                          outline=ui_parts.mix(col["tile"], color, 0.8))
        cv.create_text(x + w / 2, y + h / 2, text=text, font=font, fill=col["fg"])
        return x + w + 6 * z

    def stat_box(self, x, y, w, z, label, value, color="fg", note=None):
        """Um quadrinho de número dentro de um quadro: o nome em cima, o valor (na cor dada) e uma nota embaixo."""
        cv, col = self.board, self.win.c
        h = (62 if note else 46) * z
        cv.create_polygon(_rr(x, y, x + w, y + h, 8 * z), smooth=True, fill=col["panel"], outline=col["grid"])
        self.text(x + 10 * z, y + 6 * z, label.upper(), "small", "muted")
        self.text(x + 10 * z, y + 22 * z, value, "head", color)
        if note:
            self.text(x + 10 * z, y + 42 * z, note, "small", "muted")
        return h

    def stat_row(self, y, x0, x1, z, boxes):
        """Uma fileira de quadrinhos de número [(nome, valor, cor, nota)], da mesma largura."""
        if not boxes:
            return y
        gap = 12 * z
        w = (x1 - x0 - gap * (len(boxes) - 1)) / float(len(boxes))
        h = 0
        for k, (label, value, color, note) in enumerate(boxes):
            h = max(h, self.stat_box(x0 + k * (w + gap), y, w, z, label, value, color, note))
        return y + h + 10 * z

    def zebra(self, k, x0, x1, y, h, z):
        if k % 2:
            self.board.create_rectangle(x0 - 8 * z, y, x1 + 8 * z, y + h, fill=self.win.c["panel"], outline="")

    def panel_time(self, y, W, z):
        d, c, col = self.data, self.c, self.win.c
        ts = d["time"]
        if not (ts and ts["total"] > 0):
            return y
        cv, tr = self.board, c.prod
        pn, y = self.panel(y, W, z, _("Onde foi o tempo"), _("da primeira criação à última"))
        x0, x1 = 22 * z, W - 18 * z
        colors = {"craft": col["good"], "buy": col["mid"], "cart": col["muted"], "stop": col["bad"]}
        tot = float(ts["total"])
        self.seg_bar(x0, y, x1, 18 * z, [(ts["parts"].get(k, 0) / tot, colors[k]) for k, _l in TIME_PARTS], z,
                     labels=True)
        y += 28 * z
        for i, (key, label) in enumerate(TIME_PARTS):
            ms = ts["parts"].get(key, 0)
            n_stops = ts["stops"].get(key, 0)
            extra = (" · " + (_("1 parada") if n_stops == 1 else _("%d paradas") % n_stops)) if n_stops else ""
            if i:
                cv.create_line(x0, y, x1, y, fill=col["grid"])
            cv.create_rectangle(x0, y + 8 * z, x0 + 10 * z, y + 18 * z, fill=colors[key], outline="")
            self.text(x0 + 16 * z, y + 5 * z, _(label), "text", "fg" if ms else "muted")
            self.text(x1, y + 5 * z, (_("%s · %s de %s") % (dur(ms), _pct(ms / tot), dur(tot))) + extra, "text",
                      "fg" if ms else "muted", anchor="ne")
            y += 26 * z
        items = d["items"]
        if len(items) > 1:                    # uma faixa por produto, nas mesmas cores
            y += 6 * z
            self.text(x0, y, _("Por produto"), "small", "muted")
            y += 20 * z
            name_w = max(self.win.f["text"].measure(it["short"]) for it in items) + 36 * z
            for it in items:
                ps = pr.product_stats(c, it["id"])
                tsi = ps["time"] if ps else None
                cv.create_rectangle(x0, y + 5 * z, x0 + 10 * z, y + 15 * z, fill=it["color"], outline="")
                self.text(x0 + 16 * z, y + 2 * z, it["short"], "text")
                if tsi and tsi["total"]:
                    t2 = float(tsi["total"])
                    txt = _("criando %s · comprando %s · em %s") % (_pct(tsi["parts"]["craft"] / t2),
                                                                     _pct(tsi["parts"]["buy"] / t2), dur(t2))
                    bx1 = x1 - self.win.f["small"].measure(txt) - 16 * z
                    self.seg_bar(x0 + name_w, y + 4 * z, max(x0 + name_w + 60 * z, bx1), 12 * z,
                                 [(tsi["parts"].get(k, 0) / t2, colors[k]) for k, _l in TIME_PARTS], z)
                    self.text(x1, y + 2 * z, txt, "small", "muted", anchor="ne")
                y += 24 * z
        # o ritmo e o jogo, em quadrinhos
        y += 8 * z
        boxes = []
        if d["rhythm"]:
            boxes.append((_("Ritmo"), _("%s s por criação") % _fmt2(d["rhythm"] / 1000.0), "fg",
                          _("a mediana entre uma criação e a outra")))
        f = self.win.app.watcher.file
        reader = getattr(f, "reader", None) if f is not None and getattr(f, "combat", None) is c else None
        fs = stats.frame_stats(getattr(reader, "frames", None), getattr(reader, "stalls", None),
                               (tr.crafts[0][0], max(tr.crafts[-1][0], tr.crafts[0][0] + 1))) if reader else None
        if fs:
            boxes.append((_("FPS do jogo"), _("%d em média") % round(fs["fps"]), "fg",
                          _("o pior segundo: %d") % round(fs["fps_min"] or 0)))
            boxes.append((_("Travadas"), _("%d de %s s ou mais") % (fs["freezes"], _fmt1(stats.FREEZE_MS / 1000.0)),
                          "good" if not fs["freezes"] else "mid",
                          (_("%s s travado no total") % _fmt1(fs["stall_ms"] / 1000.0))
                          + ((_(" (a maior: %s s)") % _fmt1(fs["worst"] / 1000.0)) if fs["worst"] else "")))
        y = self.stat_row(y, x0, x1, z, boxes)
        self.text(x0, y, _("Sentado conta como compra: a macro senta para comprar no NPC sem sair do lugar."), "small",
                  "muted")
        y += 16 * z
        return self.end_panel(pn, y, W, z)

    def panel_yield(self, y, W, z):
        d, c, col = self.data, self.c, self.win.c
        cfg = self.owner.cfg()
        cv, tr = self.board, c.prod
        pn, y = self.panel(y, W, z, _("Rendimento por criação"),
                           _("verde: o máximo; amarelo: abaixo dele; vermelho: falha"))
        x0, x1 = 22 * z, W - 18 * z
        val, _src = pr.profile(cfg, c)
        prof = dict(job=val["job"], research=val["research"], fcp=val["fcp"], base=None,
                    lv={k: v for k, v in val["lv"].items()})
        bar_w = min(320 * z, (x1 - x0) * 0.4)
        rules = []
        for k, it in enumerate(d["items"]):
            self.zebra(k, x0, x1, y - 4 * z, 52 * z, z)
            cv.create_rectangle(x0, y + 5 * z, x0 + 10 * z, y + 15 * z, fill=it["color"], outline="")
            self.text(x0 + 16 * z, y + 1 * z, it["name"], "head")
            chk = pr.yield_check(c, it, prof)
            if chk and it["skill"] == pr.PHARMACY:
                exp = _("fórmula: chance de sucesso %s") % _pct(chk["chance_max"])
            elif chk:
                exp = _("fórmula: %s em média · chance de %s: %s") % (_fmt1(chk["expected"]), _(chk["max"]),
                                                                     _pct(chk["chance_max"]))
            else:
                exp = _("sem fórmula conhecida para este item")
            self.text(x1, y + 3 * z, exp, "small", "muted", anchor="ne")
            per = it["per_craft"]
            lv = it["level"] or tr.skill_lv.get(it["skill"])
            ok = pr.ok_min(it["skill"], lv)
            fl = pr.failures(tr, it["id"])
            n_all = float(sum(per.values()) + fl["outright"]) or 1.0
            parts = []
            for q, n in sorted(per.items(), reverse=True):
                color = it["color"] if ok is None else (col["good"] if q >= ok else col["mid"] if q >= ok - 3
                                                        else col["bad"])
                parts.append((n / n_all, color))
            if fl["outright"]:
                parts.append((fl["outright"] / n_all, col["bad"]))
            self.seg_bar(x0 + 16 * z, y + 26 * z, x0 + 16 * z + bar_w, 12 * z, parts, z)
            seen = "  ·  ".join("%d: %s" % (q, _pct(n / n_all)) for q, n in sorted(per.items(), reverse=True)[:4])
            if fl["outright"]:
                seen += "  ·  " + _("falhou: %s") % _pct(fl["outright"] / n_all)
            seen += _(" (média %s)") % _fmt1(it["total"] / float(max(1, it["crafts"])))
            self.text(x0 + 28 * z + bar_w, y + 24 * z, seen, "text")
            rule = pr.fail_rule(it["skill"], lv)
            line = "%s: %s" % (meter.skill_name(it["skill"]), rule) if rule else None
            if line and line not in rules:
                rules.append(line)
            y += 52 * z
        fl = pr.failures(tr)
        rate = fl["n"] / float(max(1, fl["tries"]))
        y += 6 * z
        boxes = [(_("Falhas de criação"), _("%s de %s (%s)") % (full(fl["n"]), full(fl["tries"]), _pct(rate)),
                  "good" if not fl["n"] else ("mid" if rate < 0.05 else "bad"),
                  (_("conta como falha: %s") % "; ".join(rules)) if rules else None),
                 (_("Material não existe"), full(d["no_mat"]), "fg", _("criações tentadas sem o material na bolsa"))]
        if d["ok_msgs"]:
            boxes.append((_("Mensagens \"Sucesso\""), full(d["ok_msgs"]), "fg", _("o jogo diz uma por criação")))
        y = self.stat_row(y, x0, x1, z, boxes)
        for t, i, q, o in d["outside"][:4]:
            self.text(x0, y, _("Fora da conta: %s %s tirados do %s aos %s (não foram criados aqui)")
                      % (full(q), meter.item_name(i), _(ORIGINS.get(o, o)), dur(t)), "small", "muted", width=x1 - x0)
            y += 18 * z
        return self.end_panel(pn, y, W, z)

    def panel_cost(self, y, W, z):
        d, c, col = self.data, self.c, self.win.c
        cfg = self.owner.cfg()
        cv, tr = self.board, c.prod
        pn, y = self.panel(y, W, z, _("Custo e lucro"), _("por unidade: cinza o material, verde o lucro"))
        x0, x1 = 22 * z, W - 18 * z
        val, _src = pr.profile(cfg, c)
        disc = val["discount"]
        rows = []
        for it in d["items"]:
            if not it["recipe"]:
                continue
            cost, missing = pr.recipe_cost(cfg, it["recipe"], tr, disc, it["skill"], observed=True)
            per_craft = it["total"] / float(max(1, it["crafts"]))
            unit = cost / per_craft if per_craft else 0
            sale, _s = pr.price(cfg, it["id"])
            rows.append((it, cost, unit, missing, sale))
        top = max([max(r[2], r[4] or 0) for r in rows] + [1])
        gray = ui_parts.mix(col["tile"], col["muted"], 0.7)
        for k, (it, cost, unit, missing, sale) in enumerate(rows):
            self.zebra(k, x0, x1, y - 4 * z, 50 * z, z)
            cv.create_rectangle(x0, y + 5 * z, x0 + 10 * z, y + 15 * z, fill=it["color"], outline="")
            self.text(x0 + 16 * z, y + 1 * z, it["name"], "head")
            txt = _("custo %s z por criação · %s z por unidade") % (full(cost), full(round(unit)))
            if missing:
                txt += _(" (%d sem preço)") % missing
            self.text(x0 + (x1 - x0) * 0.30, y + 3 * z, txt, "text")
            if sale:
                profit = (sale - unit) * it["total"]
                self.text(x1, y + 3 * z, _("venda %s z · lucro %s z") % (full(sale), full(round(profit))), "text",
                          "good" if profit >= 0 else "bad", anchor="ne")
                parts = [(unit / top, gray), ((sale - unit) / top, col["good"])] if sale >= unit \
                    else [(sale / top, gray), ((unit - sale) / top, col["bad"])]
            else:
                tid = self.text(x1, y + 3 * z, _("defina o preço de venda na Bancada"), "text", "accent", anchor="ne")
                b = cv.bbox(tid)
                self.hits.append(((b[0], b[1], b[2], b[3]), ("bench", None)))
                parts = [(unit / top, gray)]
            self.seg_bar(x0 + 16 * z, y + 26 * z, x1, 10 * z, parts, z, fill=False)
            y += 50 * z
        pp = pr.profit_parts(cfg, c, d)
        y += 6 * z
        boxes = []
        if d["spent"]:
            boxes.append((_("Gasto na loja"), full(d["spent"]) + " z", "fg", _("preços da lista do NPC no replay")))
        if pp["priced"]:
            boxes.append((_("Venda"), full(round(pp["revenue"])) + " z", "fg", None))
            boxes.append((_("Material"), full(round(pp["cost"])) + " z", "fg", None))
            boxes.append((_("Lucro estimado da sessão"), full(round(pp["profit"])) + " z",
                          "good" if pp["profit"] >= 0 else "bad", None))
        y = self.stat_row(y, x0, x1, z, boxes)
        return self.end_panel(pn, y, W, z)

    def panel_material(self, y, W, z):
        d, col = self.data, self.win.c
        cv = self.board
        if not d["supplies"]:
            return y
        pn, y = self.panel(y, W, z, _("Material"), _("o que foi gasto e de onde veio"))
        x0, x1 = 22 * z, W - 18 * z
        tones = {"shop": col["mid"], "cart": col["muted"], "storage": col["muted"], "other": col["grid"]}
        top = max([sp["used"] for sp in d["supplies"]] + [1])
        f = self.win.f
        name_w = max(f["text"].measure(sp["name"]) for sp in d["supplies"]) + 24 * z
        used_w = max(f["text"].measure(_("gasto %s") % full(sp["used"])) for sp in d["supplies"]) + 20 * z
        bar_w = 150 * z
        for k, sp in enumerate(d["supplies"]):
            self.zebra(k, x0, x1, y - 3 * z, 30 * z, z)
            self.text(x0, y + 3 * z, sp["name"], "text")
            self.text(x0 + name_w, y + 3 * z, _("gasto %s") % full(sp["used"]), "text", "muted")
            main = max(sp["origins"].items(), key=lambda kv: kv[1][1])[0] if sp["origins"] else None
            bx = x0 + name_w + used_w
            self.seg_bar(bx, y + 7 * z, bx + bar_w, 10 * z, [(sp["used"] / float(top), tones.get(main, col["grid"]))],
                         z, fill=False)
            x = bx + bar_w + 14 * z
            if not sp["origins"]:
                x = self.pill(x, y + 3 * z, _("já estava na bolsa"), col["grid"], z)
            for o, v in sorted(sp["origins"].items(), key=lambda kv: -kv[1][1]):
                x = self.pill(x, y + 3 * z, _("%s %d vezes (%s un.)") % (_(ORIGINS.get(o, o)), v[0], full(v[1])),
                              tones.get(o, col["grid"]), z)
            extra = []
            if sp["batch"]:
                extra.append(_("lote %s") % full(sp["batch"]))
            if sp["crafts_per_buy"]:
                extra.append(_("%s criações por compra") % _fmt1(sp["crafts_per_buy"]))
            if sp["price"]:
                extra.append(_("NPC %s z (com desconto %s z)") % (full(sp["price"][0]), full(sp["price"][1])))
            if extra:
                txt = " · ".join(extra)
                if x + f["small"].measure(txt) > x1:          # sem lugar: na linha de baixo
                    y += 22 * z
                    x = bx + bar_w + 14 * z
                self.text(x, y + 5 * z, txt, "small", "muted")
            y += 30 * z
        return self.end_panel(pn, y, W, z)

    # ---------------------------------------------------------- dica

    def hit_at(self, e):
        return next((h for box, h in self.hits if box[0] <= e.x <= box[2] and box[1] <= e.y <= box[3]), None)

    def click(self, e):
        hit = self.hit_at(e)
        if hit and hit[0] == "bench":         # "Informe os preços de venda na Bancada...": abre a Bancada
            self.owner.show_bench()

    def hover(self, e):
        d = self.data
        hit = self.hit_at(e)
        try:
            self.board.configure(cursor="hand2" if hit and hit[0] == "bench" else "")
        except tk.TclError:
            pass
        if d is None or hit is None or hit[0] != "min":
            self.tip.hide()
            return
        i = hit[1]
        rec_at = self.c.session.recorded_at
        m = d["minutes"][i]

        def fill(frame):
            win = self.win
            title = _("Minuto %d · %s–%s") % (i + 1, _clock(rec_at, i * 60000), _clock(rec_at, (i + 1) * 60000))
            win.label(frame, title, "head", "fg", "tip", anchor="w").pack(fill="x")
            parts = [it for it in d["items"] if it["u"][i]]
            if not parts:
                win.label(frame, _("nenhuma criação"), "small", "muted", "tip", anchor="w").pack(fill="x")
            for it in parts:
                win.label(frame, _("%s: %s (%s)") % (it["short"], full(it["u"][i]), _crafts_txt(it["n"][i])),
                          "small", "fg", "tip", anchor="w").pack(fill="x")
            if len(parts) > 1:
                win.label(frame, _("total: %s") % full(m["total"]), "small", "fg", "tip", anchor="w").pack(fill="x")
            for it in d["items"]:
                if it["first"] <= i <= it["last"]:
                    win.label(frame, _("média em produção (%s): %s/min") % (it["short"], full(round(it["avg_on"]))),
                              "small", "muted", "tip", anchor="w").pack(fill="x")
            if m["no_mat"]:
                win.label(frame, _("Material não existe: %d") % m["no_mat"], "small", "muted", "tip",
                          anchor="w").pack(fill="x")
            if m["secs"] < 59.5:
                win.label(frame, _("só %d s gravados") % round(m["secs"]), "small", "muted", "tip",
                          anchor="w").pack(fill="x")
        self.tip.show(("prodmin", i), e.x_root, e.y_root, fill)


# ------------------------------------------------------------ Bancada de Poções

class BenchPage:
    """Os números do personagem (do replay quando ele traz, o resto a pessoa informa), as receitas das quatro skills
    numa tabela (chance, rendimento esperado, custo por uso e por unidade, lucro) e os preços de todos os materiais e
    produtos. Nada aqui é destruído e refeito enquanto a pessoa digita: a tabela é um Canvas redesenhado, e a lista de
    preços só se refaz quando os itens dela mudam (antes a rolagem pulava para o topo a cada preço informado)."""

    # (chave, rótulo ou id da skill cujo nome é o rótulo, menor, maior)
    FIELDS = [("base", "Nível de base", 1, 275), ("job", "Nível de classe", 1, 70),
              ("int", "INT", 1, 600), ("dex", "DES", 1, 600), ("luk", "SOR", 1, 600), ("crt", "CRV", 0, 400),
              ("discount", "Desconto (%)", 0, 24),
              ("research", pr.RESEARCH, 0, 10), ("fcp", pr.FCP, 0, 5),
              ("lv%d" % pr.S_PHARMACY, pr.S_PHARMACY, 1, 10), ("lv%d" % pr.BIONIC, pr.BIONIC, 1, 5),
              ("lv%d" % pr.PHARMACY, pr.PHARMACY, 1, 10), ("lv%d" % pr.COOKING, pr.COOKING, 1, 2)]
    COLS = 7

    def __init__(self, owner, nb):
        self.owner = owner
        win = self.win = owner.win
        c = win.c
        tab = tk.Frame(nb, bg=c["panel"])
        nb.add(tab, text=_("Bancada de Poções"))
        self.scroll = ScrollFrame(tab, win)
        inner = self.inner = self.scroll.inner
        self.c = None
        self.vars = {}
        self.entries = {}
        self.tags = {}
        self.busy = False
        self.after = None
        self.rows = []                # o que a tabela das receitas desenha (refeito em render)
        self.price_sig = None
        self.price_info = {}          # item -> rótulo da informação ao lado do preço (atualizado sem refazer a lista)
        self.icon_tries = self.price_tries = 0      # os ícones que ainda não vieram (o jogo sendo lido): de novo
        self.filter_after = None
        head = tk.Frame(inner, bg=c["panel"])
        head.pack(fill="x", padx=12, pady=(10, 2))
        win.label(head, _("Personagem"), "head", "fg", "panel", anchor="w").pack(side="left")
        self.who = win.label(head, "", "small", "muted", "panel", anchor="w")
        self.who.pack(side="left", padx=10)
        ttk.Button(head, text=_("Voltar aos números do replay"), style="An.TButton",
                   command=self.reset_char).pack(side="right")
        self.note = win.label(inner, "", "small", "muted", "panel", anchor="w", justify="left")
        self.note.pack(fill="x", padx=12)
        ui_parts.follow_wrap(inner, self.note, int(24 * win.dpi), 300)
        grid = tk.Frame(inner, bg=c["panel"])
        grid.pack(fill="x", padx=12, pady=(6, 4))
        for k, (key, label, lo, hi) in enumerate(self.FIELDS):
            cell = tk.Frame(grid, bg=c["tile"], padx=8, pady=5)
            cell.grid(row=k // self.COLS, column=k % self.COLS, sticky="nsew", padx=(0, 6), pady=(0, 6))
            grid.columnconfigure(k % self.COLS, weight=1, uniform="f")
            win.label(cell, meter.skill_name(label) if isinstance(label, int) else _(label), "small", "muted", "tile",
                      anchor="w").pack(fill="x")
            row = tk.Frame(cell, bg=c["tile"])
            row.pack(fill="x")
            var = tk.StringVar(win.top, "")
            ent = tk.Entry(row, textvariable=var, width=6, font=win.f["text"], **ui_parts.field_look(c))
            ent.pack(side="left", ipady=2)
            tag = win.label(row, "", "small", "muted", "tile", anchor="w")
            tag.pack(side="left", padx=6)
            self.vars[key] = (var, lo, hi)
            self.entries[key] = ent
            self.tags[key] = tag
            var.trace_add("write", lambda *_a, k=key: self.changed(k))
        # e se eu usar... (a ordem em que se marca é a ordem de uso: nos palitos e no bolinho vale o primeiro)
        wf = tk.Frame(inner, bg=c["panel"])
        wf.pack(fill="x", padx=12, pady=(2, 2))
        win.label(wf, _("E se eu usar:"), "small", "muted", "panel").grid(row=0, column=0, sticky="nw", padx=(0, 8))
        self.whatif = {}
        self.proc_stat = tk.StringVar(win.top, _("SOR"))
        self.proc_n = tk.StringVar(win.top, "200")
        for k, (key, name, fx) in enumerate(pr.WHATIF):
            v = tk.BooleanVar(win.top, False)
            cell = tk.Frame(wf, bg=c["panel"])
            cell.grid(row=k // 4, column=1 + k % 4, sticky="w", padx=(0, 14), pady=1)
            label = meter.item_name(name) if isinstance(name, int) else _(name)
            if key == "vanil":                  # o nome da skill do homúnculo, como o jogo escreve
                label = _("Vanilmirth: %s") % meter.skill_name(pr.HVAN_INSTRUCT)
            if key == "proc":                   # o proc: INT ou SOR, de 100 a 225 (o usuário, teste40)
                ttk.Checkbutton(cell, text=label, variable=v, style="An.TCheckbutton",
                                command=self.whatif_changed).pack(side="left")
                box = ttk.Combobox(cell, textvariable=self.proc_stat, values=[_("SOR"), _("INT")], state="readonly",
                                   width=5, style="An.TCombobox", font=win.f["text"])
                box.pack(side="left", padx=4)
                box.bind("<<ComboboxSelected>>", lambda e: self.proc_changed())
                tk.Entry(cell, textvariable=self.proc_n, width=5, font=win.f["text"],
                         **ui_parts.field_look(c)).pack(side="left", ipady=2)
                self.proc_n.trace_add("write", lambda *_a: self.proc_changed())
                win.label(cell, _("(de %d a %d)") % (pr.PROC_MIN, pr.PROC_MAX), "small", "muted",
                          "panel").pack(side="left", padx=4)
            else:
                fxt = " ".join(_fx_text(s, n) for s, n in fx.items())
                ttk.Checkbutton(cell, text="%s (%s)" % (label, fxt), variable=v, style="An.TCheckbutton",
                                command=self.whatif_changed).pack(side="left")
            self.whatif[key] = v
        # a regra dos palitos e do bolinho (o usuário, teste40: "Na bancada tem que explicar isso")
        rule = win.label(inner, _("Palitos e Bolinho Divino: só um bônus por atributo, e vale o primeiro que você usar. "
                                  "O palito dá +15 e o bolinho +10: use o palito antes do bolinho, porque com o "
                                  "bolinho primeiro você perde os +5 do palito. A comida soma por fora. Marque na "
                                  "ordem em que você usa."), "small", "muted", "panel", anchor="w", justify="left")
        rule.pack(fill="x", padx=12)
        ui_parts.follow_wrap(inner, rule, int(24 * win.dpi), 300)
        self.whatif_note = win.label(inner, "", "small", "fg", "panel", anchor="w", justify="left")
        self.whatif_note.pack(fill="x", padx=12, pady=(2, 6))
        ui_parts.follow_wrap(inner, self.whatif_note, int(24 * win.dpi), 300)
        self.formula = win.label(inner, "", "small", "muted", "panel", anchor="w", justify="left")
        self.formula.pack(fill="x", padx=12, pady=(0, 6))
        ui_parts.follow_wrap(inner, self.formula, int(24 * win.dpi), 300)
        self.table = tk.Canvas(inner, bg=c["panel"], highlightthickness=0, bd=0, height=100)
        self.table.pack(fill="x", padx=12)
        self.table.bind("<Configure>", lambda e: self.draw_table())
        # preços: busca, materiais à esquerda e produtos (preço de venda) à direita
        ph = tk.Frame(inner, bg=c["panel"])
        ph.pack(fill="x", padx=12, pady=(14, 2))
        win.label(ph, _("Preços (zeny por unidade)"), "head", "fg", "panel", anchor="w").pack(side="left")
        win.label(ph, _("Buscar item:"), "small", "muted", "panel").pack(side="left", padx=(18, 4))
        self.filter_var = tk.StringVar(win.top, "")
        tk.Entry(ph, textvariable=self.filter_var, width=22, font=win.f["text"],
                 **ui_parts.field_look(c)).pack(side="left", ipady=2)
        self.filter_var.trace_add("write", lambda *_a: self.filter_soon())
        hint = win.label(inner, _("Vazio usa o preço do replay (a lista do NPC, já com o desconto) ou o de NPC da "
                                  "Bancada. Os produtos precisam do seu preço de venda para o lucro."),
                         "small", "muted", "panel", anchor="w", justify="left")
        hint.pack(fill="x", padx=12)
        self.prices = tk.Frame(inner, bg=c["panel"])
        self.prices.pack(fill="x", padx=12, pady=(6, 12))

    def cfg(self):
        return self.owner.cfg()

    # ---------------------------------------------------------- rolagem

    def keep_scroll(self, fn):
        """Faz `fn` sem a rolagem sair do lugar (em pixels, mesmo que a altura mude)."""
        cv = self.scroll.canvas
        try:
            total = float(cv.bbox("all")[3] if cv.bbox("all") else 1) or 1.0
            top_px = cv.yview()[0] * total
        except (tk.TclError, TypeError):
            top_px, total = 0, 1.0
        fn()

        def back():
            try:
                cv.update_idletasks()
                new_total = float(cv.bbox("all")[3] if cv.bbox("all") else 1) or 1.0
                cv.yview_moveto(top_px / new_total)
            except tk.TclError:
                pass
        cv.after_idle(back)

    def refresh(self, c):
        self.c = c
        p = pr.settings(self.cfg())
        for key, v in self.whatif.items():
            v.set(key in p["whatif"])
        stat, n = pr.proc_value(p.get("proc"))
        self.busy = True
        try:
            self.proc_stat.set(_("INT") if stat == "int" else _("SOR"))
            if self.proc_n.get().strip() != str(n):
                self.proc_n.set(str(n))
        finally:
            self.busy = False
        self.keep_scroll(lambda: (self.fill_fields(), self.render()))

    def fill_fields(self):
        val, src = pr.profile(self.cfg(), self.c)
        focus = self.win.top.focus_get()
        self.busy = True
        try:
            for key, (var, _lo, _hi) in self.vars.items():
                if key.startswith("lv"):
                    sk = int(key[2:])
                    v, s = val["lv"][sk], src["lv"][sk]
                else:
                    v, s = val[key], src[key]
                if self.entries[key] is not focus:          # não mexe no campo em que a pessoa está digitando
                    var.set(str(v))
                self.tags[key].configure(text=_(SRC_TAG.get(s, s)),
                                         fg=self.win.c["accent"] if s == "replay" else self.win.c["muted"])
        finally:
            self.busy = False
        c = self.c
        if c is not None:
            name = c.name_of(c.me) if meter.HIDE_NAMES else c.session.player
            self.who.configure(text=_("%s · %s nível %s") % (name, meter.job_name(c.session.job), val["base"]))
        else:
            self.who.configure(text=_("sem replay aberto: os números ficam guardados como padrão"))
        notes = [_("Os números marcados \"do replay\" vêm da gravação (níveis das skills, nível de base e atributos com "
                   "os buffs da última criação; o desconto, da lista de compra do NPC). Troque o que estiver errado: "
                   "fica guardado para este personagem.")]
        if src.get("job") == "replay":
            notes.append(_("Confira o nível de classe: ele vem de um campo do replay que ainda não foi conferido com o "
                           "jogo."))
        self.note.configure(text=" ".join(notes))

    def changed(self, key):
        if self.busy:
            return
        var, lo, hi = self.vars[key]
        txt = var.get().strip()
        cfg = self.cfg()
        if txt == "":
            value = None
        else:
            try:
                value = max(lo, min(hi, int(txt)))
            except ValueError:
                return
        if key.startswith("lv"):
            pr.set_profile(cfg, self.c, None, value, skill=int(key[2:]))
        else:
            pr.set_profile(cfg, self.c, key, value)
        self.tags[key].configure(text=_(SRC_TAG["user"]) if value is not None else "", fg=self.win.c["muted"])
        self.soon()

    def whatif_changed(self):
        """A ordem em que se marca fica guardada: é a ordem de uso (nos palitos e no bolinho vale o primeiro)."""
        p = pr.settings(self.cfg())
        on = {k for k, v in self.whatif.items() if v.get()}
        p["whatif"] = [k for k in p["whatif"] if k in on] + [k for k in self.whatif if k in on and k not in p["whatif"]]
        self.soon()

    def proc_changed(self):
        if self.busy:
            return
        try:
            n = int(self.proc_n.get().strip())
        except ValueError:
            return
        pr.settings(self.cfg())["proc"] = dict(stat="int" if self.proc_stat.get() == _("INT") else "luk", n=n)
        self.soon()

    def whatif_text(self, whatif, proc):
        """O que os "E se eu usar..." marcados somam agora, e onde um palito ou o bolinho não somou (veio depois)."""
        bonus, clash = pr.whatif_report(whatif, proc)
        names = {k: (meter.item_name(n) if isinstance(n, int) else _(n)) for k, n, _fx in pr.WHATIF}
        parts = [("%s +%d%%" % (meter.skill_name(pr.PHARMACY), n)) if s == "pp" else "%s +%d" % (_(STAT_NAMES[s]), n)
                 for s, n in bonus.items() if n]
        if not parts:
            return ""
        out = _("Somando: %s.") % " · ".join(parts)
        for s, first, lost in clash:
            out += " " + _("Em %s vale %s; %s não soma (veio depois).") % (
                _(STAT_NAMES[s]), names[first], ", ".join(names[k] for k in lost))
            if first == "bolinho" and any(k != "bolinho" for k in lost):
                out += " " + _("Com o palito antes do bolinho, seriam +5 de %s.") % _(STAT_NAMES[s])
        return out

    def reset_char(self):
        p = pr.settings(self.cfg())
        p["chars"].pop(pr.char_key(self.c) if self.c is not None else "0", None)
        self.owner.save()
        self.keep_scroll(lambda: (self.fill_fields(), self.render()))

    def soon(self):
        if self.after is not None:
            try:
                self.win.top.after_cancel(self.after)
            except tk.TclError:
                pass
        self.after = self.win.top.after(350, self.commit)

    def commit(self):
        self.after = None
        self.owner.save()
        self.keep_scroll(self.render)

    # ---------------------------------------------------------- receitas

    def render(self):
        """Refaz as contas (as linhas da tabela) e redesenha; a lista de preços só se a lista de itens mudou."""
        cfg = self.cfg()
        val, _src = pr.profile(cfg, self.c)
        whatif = pr.settings(cfg)["whatif"]
        proc = pr.settings(cfg).get("proc")
        tr = self.c.prod if self.c is not None else None
        disc = val["discount"]
        self.whatif_note.configure(text=self.whatif_text(whatif, proc))
        sf = pr.formula_stats(val, pr.S_PHARMACY, whatif, proc)
        sb = pr.formula_stats(val, pr.BIONIC, whatif, proc)
        sc = pr.formula_stats(val, pr.COOKING, whatif, proc)
        far_a = sf["int"] + sf["dex"] // 2 + sf["luk"] + sf["job"] + (sf["base"] - 100) + sf["research"] * 5
        bio_a = sb["int"] // 3 + sb["crt"] + sb["luk"] // 3 + sb["base"] // 5 + (sb["base"] - 100) + sb["research"] * 5
        cook = sc["job"] // 4 + sc["dex"] // 3 + sc["luk"] // 2
        self.formula.configure(text=_("Farmacologia Avançada: A = %d + 30~150%s · B = taxa + %d · máximo %d      "
                                      "Manipular Poção: A = %d + 50~200 · B = taxa + %d · máximo %d") % (
            far_a, (" + %d×(4~10)" % sf["fcp"]) if sf["fcp"] else "", pr.far_factor(pr.clamp(sf["lv"], 1, 10)),
            pr.max_yield(pr.S_PHARMACY, sf["lv"]), bio_a, pr.bio_factor(pr.clamp(sb["lv"], 1, 5)),
            pr.max_yield(pr.BIONIC, sb["lv"])) + "      " + _(
            "Culinária Avançada: Criação = %d · Dificuldade = 30~150 + 15") % cook)
        made = {x[1] for x in tr.crafts} if tr is not None else set()
        used = {x[3] for x in tr.crafts if x[3]} if tr is not None else set()
        order = sorted(SKILL_ORDER, key=lambda s: (s not in used, SKILL_ORDER.index(s)))
        rows = []
        for skill in order:
            st = pr.formula_stats(val, skill, whatif, proc)
            rows.append(("head", skill, st["lv"]))
            recs = sorted((r for r in pr.RECIPES if r[1] == skill),
                          key=lambda r: (r[0] not in made, meter.item_name(r[0])))
            for item, _sk, taxa, recipe in recs:
                f = pr.formula(item, skill, st)
                mats = pr.recipe_mats(recipe, skill, st["lv"])
                cost, missing = pr.recipe_cost(cfg, recipe, tr, disc, skill, lv=st["lv"])
                per_use = f["expected"] if f else 0
                unit = cost / per_use if per_use else None
                sale, _s = pr.price(cfg, item)
                lines = []
                for m, q in mats:
                    p, _src2 = pr.price(cfg, m, tr, disc)
                    lines.append((m, "%d %s%s" % (q, meter.item_name(m), (" · " + full(p * q) + " z") if p is not None
                                                  else " · " + _("sem preço"))))
                rows.append(("recipe", dict(item=item, skill=skill, taxa=taxa, f=f, cost=cost, missing=missing,
                                            unit=unit, sale=sale, made=item in made, mats=lines)))
        self.rows = rows
        self.draw_table()
        self.render_prices(val, tr, disc, made)

    def draw_table(self):
        """As receitas: o ícone e o nome do produto, a taxa, a chance (na Manipular Poção, a do 12 acumulada ao lado da
        do 15), o rendimento, os custos e o lucro; embaixo, cada material com o ícone (o usuário, teste40: "Eu quero
        os sprites de todos os ingredientes e produtos")."""
        cv = self.table
        cv.delete("all")
        win, col = self.win, self.win.c
        z = win.dpi * getattr(win, "zoom", 1.0)
        W = max(400, cv.winfo_width())
        cols = [(_("Produto"), 0.0, "w"), (_("Taxa"), 0.31, "e"), (_("Chance"), 0.45, "e"),
                (_("Por uso"), 0.52, "e"), (_("Custo por uso"), 0.65, "e"), (_("Custo por unidade"), 0.81, "e"),
                (_("Lucro por unidade"), 1.0, "e")]
        big, small = int(round(24 * z)), int(round(18 * z))
        lh = small + 6 * z                     # a altura de cada linha de material
        later = False                          # algum ícone ainda não veio (o jogo sendo lido): desenha de novo
        y = 2 * z
        for kind, *data in self.rows:
            if kind == "head":
                skill, lv = data
                y += 8 * z
                cv.create_text(0, y, anchor="nw", text=_("%s nível %d") % (meter.skill_name(skill), lv) + (
                    _(" · consome 1 %s por uso") % meter.item_name(pr.PER_USE[skill][0]) if skill in pr.PER_USE
                    else ""), font=win.f["head"], fill=col["fg"])
                y += 22 * z
                for name, fx, anchor in cols:
                    cv.create_text(fx * W, y, anchor="n" + anchor, text=name, font=win.f["small"], fill=col["muted"])
                y += 18 * z
                cv.create_line(0, y, W, y, fill=col["grid"])
                y += 4 * z
                continue
            r = data[0]
            f = r["f"]
            # o material começa embaixo do nome (não do ícone do produto) e quebra em quantas linhas precisar (o
            # usuário, teste40: "a bancada vai precisar de mais linhas e espaçamentos. Os sprites estão sobrepondo")
            nx = 12 * z + big
            mlines, cur, x = [], [], nx
            for m, txt in r["mats"]:
                w = small + 5 * z + win.f["small"].measure(txt)
                if cur and x + w > W - 6 * z:
                    mlines.append(cur)
                    cur, x = [], nx
                cur.append((m, txt, x))
                x += w + 18 * z
            if cur:
                mlines.append(cur)
            rh = 34 * z + len(mlines) * lh + 8 * z
            if r["made"]:
                cv.create_rectangle(0, y, W, y + rh - 3 * z, fill=col["tile"], outline="")
            cv.create_line(0, y + rh - 1, W, y + rh - 1, fill=col["grid"])
            c1 = y + 17 * z                         # o meio da linha do produto
            img = ui_parts.item_photo(win, r["item"], big)
            if img is not None:
                cv.create_image(6 * z, c1, image=img, anchor="w")
            later = later or (img is None and win.icons.waiting)
            name = meter.item_name(r["item"]) + ("  ●" if r["made"] else "")
            nid = cv.create_text(nx, c1, anchor="w", text=name, font=win.f["text"], fill=col["fg"])
            ui_parts_fit(cv, nid, name, 0.31 * W - 44 * z - nx)
            cv.create_text(0.31 * W, c1, anchor="e", text=str(r["taxa"]) if r["skill"] != pr.PHARMACY else "—",
                           font=win.f["text"], fill=col["muted"])
            if f is None:
                chance, color, per = "—", col["muted"], "—"
            elif r["skill"] == pr.PHARMACY:
                lo, hi = f["lo"], f["hi"]
                chance = _pct(f["best"]) if abs(hi - lo) < 1e-9 else "%s–%s" % (_pct(lo), _pct(hi))
                color = col["good"] if f["best"] >= 0.995 else col["mid"] if f["best"] >= 0.5 else col["bad"]
                per = _fmt2(f["expected"])
            elif f.get("ok") is not None and f.get("ok_label") != f["best_label"]:
                # a chance de 12 acumulada ao lado da de 15 (o usuário, teste40: "Se a chance de 15 for 1% a chance de
                # 12 é 100% e não 99%"); a cor é a do 12, que já não é falha
                chance = "%s: %s · %s: %s" % (f["ok_label"], _pct(f["ok"]), f["best_label"], _pct(f["best"]))
                color = col["good"] if f["ok"] >= 0.995 else col["mid"] if f["ok"] >= 0.5 else col["bad"]
                per = _fmt1(f["expected"])
            else:
                chance = "%s: %s" % (_(f["best_label"]), _pct(f["best"]))
                color = col["good"] if f["best"] >= 0.995 else col["mid"] if f["best"] >= 0.5 else col["bad"]
                per = _fmt1(f["expected"])
            cv.create_text(0.45 * W, c1, anchor="e", text=chance, font=win.f["text"], fill=color)
            cv.create_text(0.52 * W, c1, anchor="e", text=per, font=win.f["text"], fill=col["fg"])
            cv.create_text(0.65 * W, c1, anchor="e", text=full(r["cost"]) + " z", font=win.f["text"],
                           fill=col["mid"] if r["missing"] else col["fg"])
            unit = (full(round(r["unit"])) + " z") if r["unit"] is not None else "—"
            if r["missing"]:
                unit += _(" (%d sem preço)") % r["missing"]
            cv.create_text(0.81 * W, c1, anchor="e", text=unit, font=win.f["text"],
                           fill=col["mid"] if r["missing"] else col["fg"])
            if r["sale"] and r["unit"] is not None:
                profit = r["sale"] - r["unit"]
                cv.create_text(W, c1, anchor="e", text=full(round(profit)) + " z", font=win.f["text"],
                               fill=col["good"] if profit > 0 else col["bad"])
            else:
                cv.create_text(W, c1, anchor="e", text=_("sem preço de venda"), font=win.f["small"],
                               fill=col["muted"])
            yy = y + 34 * z + lh / 2                 # o material, cada um com o ícone
            for line in mlines:
                for m, txt, x in line:
                    img = ui_parts.item_photo(win, m, small)
                    if img is not None:
                        cv.create_image(x, yy, image=img, anchor="w")
                    later = later or (img is None and win.icons.waiting)
                    cv.create_text(x + small + 5 * z, yy, anchor="w", text=txt, font=win.f["small"], fill=col["muted"])
                yy += lh
            y += rh
        cv.configure(height=y + 6 * z)
        if later and self.icon_tries < 20:
            self.icon_tries += 1
            self.win.top.after(700, self.draw_table)

    # ---------------------------------------------------------- preços

    def price_items(self, tr, made):
        mats, prods = [], []
        for item, skill, _t, recipe in pr.RECIPES:
            if item not in prods:
                prods.append(item)
            for m, _q in pr.recipe_mats(recipe, skill):
                if m not in mats:
                    mats.append(m)
        if tr is not None:
            for x in tr.crafts:
                if x[1] not in prods:
                    prods.append(x[1])
                for m, _q in x[6]:
                    if m not in mats:
                        mats.append(m)
        key = lambda i: (i not in made, meter.item_name(i).lower())   # noqa: E731
        used = {m for x in tr.crafts for m, _q in x[6]} if tr is not None else set()
        mats.sort(key=lambda i: (i not in used, meter.item_name(i).lower()))
        prods.sort(key=key)
        q = self.filter_var.get().strip().lower()
        if q:
            mats = [i for i in mats if q in meter.item_name(i).lower()]
            prods = [i for i in prods if q in meter.item_name(i).lower()]
        return mats, prods

    def price_text(self, item, is_mat, tr, disc):
        cfg = self.cfg()
        if not is_mat:
            return "" if pr.settings(cfg)["prices"].get(str(item)) else _("informe o preço de venda")
        p, _src = pr.price(dict(prod=dict(prices={})), item, tr, disc)
        if tr is not None and item in tr.prices:
            return _("no replay: %s z (com desconto)") % full(tr.prices[item][1])
        if p is not None:
            return (_("NPC: %s z (com %d%% de desconto)") % (full(p), disc) if item not in pr.NO_DISCOUNT
                    else _("NPC: %s z (sem desconto)") % full(p))
        return _("mercado: informe o preço")

    def render_prices(self, val, tr, disc, made, force=False):
        win, col = self.win, self.win.c
        mats, prods = self.price_items(tr, made)
        sig = (tuple(mats), tuple(prods))
        if sig == self.price_sig and not force:
            for (item, is_mat), lbl in self.price_info.items():      # só os textos ao lado
                try:
                    lbl.configure(text=self.price_text(item, is_mat, tr, disc))
                except tk.TclError:
                    pass
            return
        self.price_sig = sig
        for w in self.prices.winfo_children():
            w.destroy()
        self.price_info = {}
        prices = pr.settings(self.cfg())["prices"]
        px = int(round(18 * win.dpi * getattr(win, "zoom", 1.0)))     # o ícone de cada item (o usuário, teste40)
        later = False
        for side, (title, ids, is_mat) in enumerate(((_("Materiais"), mats, True),
                                                     (_("Produtos (preço de venda)"), prods, False))):
            box = tk.Frame(self.prices, bg=col["panel"])
            box.grid(row=0, column=side, sticky="nw", padx=(0, 24))
            self.prices.columnconfigure(side, weight=1, uniform="p")
            win.label(box, title, "small", "muted", "panel", anchor="w").grid(row=0, column=0, columnspan=4,
                                                                             sticky="w", pady=(0, 2))
            for r, item in enumerate(ids, start=1):
                img = ui_parts.item_photo(win, item, px)
                later = later or (img is None and win.icons.waiting)
                if img is not None:
                    tk.Label(box, image=img, bg=col["panel"], bd=0).grid(row=r, column=0, sticky="w", padx=(0, 6))
                win.label(box, meter.item_name(item) + ("  ●" if item in made else ""), "text", "fg", "panel",
                          anchor="w").grid(row=r, column=1, sticky="w", padx=(0, 10))
                user = prices.get(str(item))
                var = tk.StringVar(win.top, str(user) if user else "")
                ent = tk.Entry(box, textvariable=var, width=11, font=win.f["text"], **ui_parts.field_look(col))
                ent.grid(row=r, column=2, sticky="w", pady=3)
                var.trace_add("write", lambda *_a, i=item, v=var: self.price_changed(i, v))
                lbl = win.label(box, self.price_text(item, is_mat, tr, disc), "small", "muted", "panel", anchor="w")
                lbl.grid(row=r, column=3, sticky="w", padx=8)
                self.price_info[(item, is_mat)] = lbl
            if not ids:
                win.label(box, _("nenhum item com esse nome"), "small", "muted", "panel", anchor="w").grid(
                    row=1, column=0, columnspan=4, sticky="w")
        if later and self.price_tries < 20:        # o jogo ainda sendo lido: a lista sai de novo, com os ícones
            self.price_tries += 1
            self.price_sig = None
            self.win.top.after(900, lambda: self.keep_scroll(lambda: self.render_prices(val, tr, disc, made)))

    def filter_soon(self):
        if self.filter_after is not None:
            try:
                self.win.top.after_cancel(self.filter_after)
            except tk.TclError:
                pass

        def run():
            self.filter_after = None
            val, _src = pr.profile(self.cfg(), self.c)
            tr = self.c.prod if self.c is not None else None
            made = {x[1] for x in tr.crafts} if tr is not None else set()
            self.keep_scroll(lambda: self.render_prices(val, tr, val["discount"], made))
        self.filter_after = self.win.top.after(250, run)

    def price_changed(self, item, var):
        txt = var.get().strip().replace(".", "")
        prices = pr.settings(self.cfg())["prices"]
        if not txt:
            prices.pop(str(item), None)
        else:
            try:
                prices[str(item)] = max(0, int(txt))
            except ValueError:
                return
        if self.after is not None:
            try:
                self.win.top.after_cancel(self.after)
            except tk.TclError:
                pass
        self.after = self.win.top.after(600, self.commit)


def _when(rec):
    """Quando a gravação começou ("2026-11-27 14:11"); sem isso, quando o resumo foi salvo."""
    r = rec.get("recorded_at")
    if r and len(r) >= 5:
        return "%04d-%02d-%02d %02d:%02d" % tuple(r[:5])
    t = rec.get("saved_at")
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(t)) if t else "—"


def _who(rec):
    """O personagem e a classe (só a classe com os nomes escondidos)."""
    job = meter.job_name(rec["job"]) if rec.get("job") else ""
    if meter.HIDE_NAMES or not rec.get("char"):
        return job or "—"
    return "%s (%s)" % (rec["char"], job) if job else rec["char"]


def group_word():
    """O "Grupo" do Histórico: em inglês "Group" (o "Grupo" do jogo, a party, já é "Party" no catálogo)."""
    return "Grupo" if i18n.LANG == "pt" else _("Grupo (do histórico)")


def sessions_text(n):
    return _("1 sessão") if n == 1 else _("%d sessões") % n


def head_text(rec, kind):
    """O título do resumo escolhido: o nome que o usuário deu na frente e o grupo no fim."""
    text = " · ".join(x for x in (kind, _when(rec), _who(rec), rec.get("map") or "", dur(rec.get("dur") or 0)) if x)
    if rec.get("label"):
        text = rec["label"] + " — " + text
    if rec.get("group"):
        text += " · " + _("grupo %s") % rec["group"]
    return text


class HistoryTools:
    """O nome e o grupo das sessões do Histórico (o usuário, 2026-12-05: "poder renomear algum histórico e poder
    adicioná-lo a algum grupo. Esse recurso facilitaria comparar diferentes estratégias"), iguais nas três listas
    (Farm, Caça de MVPs e Produção): os botões Renomear e Grupo, o filtro por grupo, as colunas Nome e Grupo e o
    botão direito numa linha. Quem usa tem store(), table, win, refresh(), delete(), rid e multi."""

    ALL, LOOSE = None, ""         # o filtro: todos os grupos, ou só as sessões sem grupo
    cmp_kind = "farm"             # a comparação que o ui_compare monta para esta lista ("farm", "hunt", "prod")

    def tools(self, bar):
        """Os botões na barra, depois de Excluir e Limpar todos."""
        self.group_filter = self.ALL
        self._menu = None
        self._bar = bar
        self.cmp = None               # (grupo A, grupo B) da comparação aberta (2026-12-07), ou None
        self.cmp_bar = self.cmp_data = None
        ttk.Button(bar, text=_("Renomear"), style="An.TButton", command=self.rename).pack(side="left")
        self.group_btn = ttk.Button(bar, text=group_word() + " ▾", style="An.TButton", command=self.group_popup)
        self.group_btn.pack(side="left", padx=6)
        self.filter_btn = ttk.Button(bar, text=self.filter_text(), style="An.TButton", command=self.filter_popup)
        self.filter_btn.pack(side="left")
        self.cmp_btn = ttk.Button(bar, text=_("Comparar grupos"), style="An.TButton", command=self.compare_toggle)
        self.cmp_btn.pack(side="left", padx=6)
        if self.cmp_kind != "hunt":   # a caça atravessa gravações: o resumo dela não aponta para um arquivo
            ttk.Button(bar, text=_("Abrir gravação"), style="An.TButton",
                       command=self.open_recording).pack(side="left")

    @staticmethod
    def with_tags(cols):
        """As colunas da lista com o Nome e o Grupo logo depois da primeira (Quando)."""
        return cols[:1] + [("label", _("Nome"), 120, "w", "text"), ("group", group_word(), 150, "w", "text")] + cols[1:]

    def tagged(self, row, rec):
        row["label"], row["group"] = rec.get("label") or "", rec.get("group") or ""
        if self.cmp is not None:      # na comparação, de que lado cada sessão está
            side = "A" if (rec.get("group") or "") == self.cmp[0] else "B"
            row["group"] = "%s · %s" % (side, self.compare_name(rec.get("group") or ""))
        return row

    def filter_text(self):
        f = self.group_filter
        return _("Mostrar: %s") % (_("todos") if f is self.ALL else _("sem grupo") if f == self.LOOSE else f) + " ▾"

    def shown(self, st):
        """Os resumos que o filtro de grupo deixa passar (o filtro de um grupo que acabou volta para todos). Com a
        comparação aberta: só as sessões dos dois grupos, as do A primeiro."""
        if self.cmp is not None:
            a, b = self.cmp
            return ([r for r in st.records if (r.get("group") or "") == a]
                    + [r for r in st.records if (r.get("group") or "") == b])
        f = self.group_filter
        if f is not self.ALL and f != self.LOOSE and f not in st.groups():
            f = self.group_filter = self.ALL
        self.filter_btn.configure(text=self.filter_text())
        if f is self.ALL:
            return list(st.records)
        return [r for r in st.records if (r.get("group") or "") == f]

    def chosen(self):
        return [r["id"] for r in self.table.selected_all()]

    def _popup(self, m, widget=None, event=None):
        self._menu = m                # guardado: sem isso o menu some antes de abrir
        if event is not None:
            m.tk_popup(event.x_root, event.y_root)
        else:
            m.tk_popup(widget.winfo_rootx(), widget.winfo_rooty() + widget.winfo_height())

    def rename(self):
        st, ids = self.store(), self.chosen()
        if st is None or not ids:
            return
        title = _("Renomear sessão") if len(ids) == 1 else _("Renomear %d sessões") % len(ids)
        name = simpledialog.askstring(title, _("Nome (em branco tira o nome):"), parent=self.win.top,
                                      initialvalue=(st.get(ids[0]) or {}).get("label", ""))
        if name is None:
            return
        st.tag(ids, label=name.strip()[:60])
        self.refresh(force=True)

    def group_items(self, m):
        """As entradas de grupo de um menu: cada grupo que existe (o das sessões escolhidas marcado), Novo grupo e
        Tirar do grupo."""
        st, ids = self.store(), self.chosen()
        if st is None:
            return
        cur = {(st.get(i) or {}).get("group") or "" for i in ids}
        state = "normal" if ids else "disabled"
        groups = st.groups()
        for g in groups:
            m.add_command(label=("✓ " if cur == {g} else "    ") + g, state=state,
                          command=lambda g=g: self.set_group(g))
        if groups:
            m.add_separator()
        m.add_command(label=_("Novo grupo…"), state=state, command=self.new_group)
        m.add_command(label=_("Tirar do grupo"), state="normal" if cur - {""} else "disabled",
                      command=lambda: self.set_group(""))

    def group_popup(self):
        m = tk.Menu(self.win.top, tearoff=0)
        self.group_items(m)
        self._popup(m, widget=self.group_btn)

    def new_group(self):
        name = simpledialog.askstring(_("Novo grupo"), _("Nome do grupo:"), parent=self.win.top)
        if name and name.strip():
            self.set_group(name.strip()[:40])

    def set_group(self, group):
        st, ids = self.store(), self.chosen()
        if st is None or not ids:
            return
        st.tag(ids, group=group)
        self.refresh(force=True)

    def filter_popup(self):
        st = self.store()
        if st is None:
            return
        counts = {}
        for r in st.records:
            counts[r.get("group") or ""] = counts.get(r.get("group") or "", 0) + 1
        m = tk.Menu(self.win.top, tearoff=0)

        def add(label, value, n):
            m.add_command(label=("✓ " if self.group_filter == value else "    ") + "%s (%d)" % (label, n),
                          command=lambda: self.set_filter(value))
        add(_("Todos"), self.ALL, len(st.records))
        for g in st.groups():
            add(g, g, counts[g])
        if st.groups():
            add(_("Sem grupo"), self.LOOSE, counts.get("", 0))
        self._popup(m, widget=self.filter_btn)

    def set_filter(self, value):
        self.group_filter = value
        self.rid, self.multi = None, []
        self.refresh(force=True)

    def row_popup(self, e):
        """Botão direito numa sessão: renomear, pôr num grupo, excluir (vale para as escolhidas)."""
        tree = self.table.tree
        iid = tree.identify_row(e.y)
        if not iid:
            return
        if iid not in tree.selection():
            tree.selection_set(iid)
        m = tk.Menu(self.win.top, tearoff=0)
        if self.cmp_kind != "hunt":
            m.add_command(label=_("Abrir gravação"), command=self.open_recording,
                          state="normal" if len(self.chosen()) == 1 else "disabled")
        m.add_command(label=_("Renomear…"), command=self.rename)
        sub = tk.Menu(m, tearoff=0)
        self.group_items(sub)
        m.add_cascade(label=group_word(), menu=sub)
        st = self.store()
        mine = {(st.get(i) or {}).get("group") or "" for i in self.chosen()} if st is not None else set()
        others = [g for g in (self.compare_choices(st) if st is not None else []) if g not in mine]
        if len(mine) == 1 and others:           # o grupo desta sessão ao lado de outro
            cm = tk.Menu(m, tearoff=0)
            g0 = next(iter(mine))
            for g in others:
                cm.add_command(label=self.compare_name(g), command=lambda g=g: self.compare_open(g0, g))
            m.add_cascade(label=_("Comparar %s com") % self.compare_name(g0), menu=cm)
        m.add_separator()
        m.add_command(label=_("Excluir"), command=self.delete)
        self._popup(m, event=e)

    # ------------------------------------------------ abrir a gravação de uma sessão (2026-12-07)

    def open_recording(self, e=None):
        """Abre no widget a gravação da sessão escolhida, se o arquivo dela ainda estiver nas pastas (o usuário,
        2026-12-07: "Quando eu esqueço de salvar uma sessão de rede em replay como eu a vejo novamente? Se existe
        essa possibilidade hoje está muito escondida"). Também no clique duplo na linha."""
        if e is not None and not self.table.tree.identify_row(e.y):
            return                    # clique duplo no cabeçalho
        st, ids = self.store(), self.chosen()
        if st is None or len(ids) != 1:
            return
        rec = st.get(ids[0]) or {}
        app = self.win.app
        path = app.find_recording(rec)
        if path is None:
            name = rec.get("file") or ""
            messagebox.showinfo(_("Abrir gravação"),
                                (_("A gravação desta sessão (%s) não está mais nas pastas: só o resumo ficou "
                                   "guardado.") % name) if name
                                else _("Este resumo não guardou o nome da gravação."), parent=self.win.top)
            return
        app.open_recording(path)

    # ------------------------------------------------ comparar dois grupos (2026-12-07)

    def compare_choices(self, st):
        """Os lados que dá para comparar: cada grupo e, se há sessões sem grupo, elas (LOOSE)."""
        out = list(st.groups())
        if any(not r.get("group") for r in st.records):
            out.append(self.LOOSE)
        return out

    @staticmethod
    def compare_name(group):
        return group if group else _("Sem grupo")

    def compare_toggle(self):
        """O botão Comparar grupos: abre a comparação (os grupos das sessões escolhidas, se forem dois; senão os dois
        grupos de sessões mais novas) ou fecha a que está aberta."""
        if self.cmp is not None:
            self.compare_close()
            return
        st = self.store()
        if st is None:
            return
        if not st.groups() or len(self.compare_choices(st)) < 2:
            messagebox.showinfo(_("Comparar grupos"),
                                _("Para comparar, dê um grupo às sessões: escolha as sessões na lista (Ctrl ou Shift "
                                  "para várias) e use o botão %s. Com dois grupos, este botão mostra os dois lado a "
                                  "lado.") % (group_word() + " ▾"), parent=self.win.top)
            return
        picked = []
        for i in self.chosen():
            g = (st.get(i) or {}).get("group") or ""
            if g not in picked:
                picked.append(g)
        if len(picked) != 2:
            picked = []
            for r in st.records:                # a mais nova primeiro
                if r.get("group") and r["group"] not in picked:
                    picked.append(r["group"])
            picked = (picked + [self.LOOSE])[:2]
        self.compare_open(picked[0], picked[1])

    def compare_open(self, a, b):
        self.cmp = (a, b)
        self.compare_show()
        self.rid, self.multi = None, []
        self.refresh(force=True)

    def compare_close(self):
        self.cmp = self.cmp_data = None
        if self.cmp_bar is not None:
            self.cmp_bar.pack_forget()
        self.filter_btn.state(["!disabled"])
        self.rid, self.multi = None, []
        self.refresh(force=True)

    def compare_show(self):
        """A barra da comparação, logo abaixo dos botões: os dois grupos (cada um num menu), Trocar, Copiar e
        Fechar."""
        win = self.win
        if self.cmp_bar is None:
            box = self.cmp_bar = tk.Frame(self._bar.master, bg=win.c["panel"])
            win.label(box, _("Comparar"), "text", "fg", "panel").pack(side="left")
            self.cmp_a = ttk.Button(box, style="An.TButton", command=lambda: self.compare_popup(0))
            self.cmp_a.pack(side="left", padx=(8, 6))
            win.label(box, _("com"), "text", "muted", "panel").pack(side="left")
            self.cmp_b = ttk.Button(box, style="An.TButton", command=lambda: self.compare_popup(1))
            self.cmp_b.pack(side="left", padx=6)
            ttk.Button(box, text="⇄ " + _("Trocar"), style="An.TButton", command=self.compare_swap).pack(side="left")
            self.cmp_copy = ttk.Button(box, text=_("Copiar"), style="An.TButton", command=self.compare_copy)
            self.cmp_copy.pack(side="left", padx=6)
            ttk.Button(box, text=_("Fechar comparação"), style="An.TButton",
                       command=self.compare_close).pack(side="left")
            win.label(box, _("A lista mostra só as sessões dos dois grupos."), "small", "muted",
                      "panel").pack(side="left", padx=12)
        self.cmp_bar.pack(fill="x", padx=10, pady=(0, 6), after=self._bar)
        self.cmp_a.configure(text="A: %s ▾" % self.compare_name(self.cmp[0]))
        self.cmp_b.configure(text="B: %s ▾" % self.compare_name(self.cmp[1]))
        self.filter_btn.state(["disabled"])

    def compare_popup(self, side):
        st = self.store()
        if st is None or self.cmp is None:
            return
        counts = {}
        for r in st.records:
            counts[r.get("group") or ""] = counts.get(r.get("group") or "", 0) + 1
        m = tk.Menu(self.win.top, tearoff=0)
        for g in self.compare_choices(st):
            m.add_command(label=("✓ " if self.cmp[side] == g else "    ")
                          + "%s (%d)" % (self.compare_name(g), counts.get(g, 0)),
                          command=lambda g=g: self.compare_set(side, g))
        self._popup(m, widget=(self.cmp_a, self.cmp_b)[side])

    def compare_set(self, side, group):
        a, b = self.cmp
        if group == (a, b)[1 - side]:           # o grupo do outro lado: os dois trocam de lugar
            a, b = b, a
        elif side == 0:
            a = group
        else:
            b = group
        self.compare_open(a, b)

    def compare_swap(self):
        if self.cmp is not None:
            self.compare_open(self.cmp[1], self.cmp[0])

    def compare_copy(self):
        """A comparação em texto na área de transferência (para colar numa conversa)."""
        if not self.cmp_data:
            return
        import ui_compare
        top, btn = self.win.top, self.cmp_copy
        try:
            top.clipboard_clear()
            top.clipboard_append(ui_compare.text(self.cmp_data))
            btn.configure(text=_("Copiado ✓"))
            top.after(1500, lambda: btn.winfo_exists() and btn.configure(text=_("Copiar")))
        except tk.TclError:
            pass

    def compare_draw(self, cv, z):
        """Com a comparação aberta, o quadro mostra os dois grupos lado a lado no lugar do resumo da sessão. True se
        desenhou."""
        if self.cmp is None:
            return False
        st = self.store()
        if st is None:
            return False
        import ui_compare
        win, col = self.win, self.win.c
        a, b = self.cmp
        ra = [r for r in st.records if (r.get("group") or "") == a]
        rb = [r for r in st.records if (r.get("group") or "") == b]
        if not ra or not rb:
            self.cmp_data = None
            cv.create_text(0, 4 * z, anchor="nw", font=win.f["head"], fill=col["muted"],
                           text=_("Um dos grupos não tem mais sessões: escolha outro na barra da comparação."))
            cv.configure(height=40 * z)
            return True
        data = self.cmp_data = ui_compare.build(self.cmp_kind, self, self.compare_name(a), ra,
                                                self.compare_name(b), rb)
        cv.configure(height=ui_compare.draw(self, cv, data, z) + 12 * z)
        return True


class HistoryPage(HistoryTools):
    """Histórico (o usuário, teste40: "Resumos das sessões de produção vão sendo salvos automaticamente e podem ser
    visto lá. Como na aba testes"): a lista das sessões salvas, a mais nova em cima, e o resumo da escolhida: o lucro,
    cada produto com as médias e as falhas, onde foi o tempo, o material, os atributos do fim e os cartões que a
    sessão ganhou. O resumo é guardado quando a sessão acaba (production.History), então fica de pé sem o replay."""

    cmp_kind = "prod"
    COLS = [("when", "Quando", 122, "w", "text"), ("char", "Personagem", 170, "w", "text"),
            ("dur", "Duração", 70, "e", "dur"), ("items", "Produtos", 260, "w", "text"),
            ("units", "Criados", 80, "e", "big"), ("rate", "Por minuto", 80, "e", "big"),
            ("profit", "Lucro", 90, "e", "num")]

    def __init__(self, owner, nb):
        self.owner = owner
        win = self.win = owner.win
        c = win.c
        tab = tk.Frame(nb, bg=c["panel"])
        nb.add(tab, text=_("Histórico"))
        bar = tk.Frame(tab, bg=c["panel"])
        bar.pack(fill="x", padx=10, pady=(10, 4))
        ttk.Button(bar, text=_("Excluir"), style="An.TButton", command=self.delete).pack(side="left")
        ttk.Button(bar, text=_("Limpar todos"), style="An.TButton", command=self.clear).pack(side="left", padx=6)
        self.tools(bar)
        hint = win.label(tab, _("Cada sessão de produção é salva aqui sozinha quando a gravação acaba, e também quando "
                                "você abre um replay com criações. Clique numa para ver o resumo; com Ctrl ou Shift, "
                                "escolha várias para ver a soma."), "small", "muted", "panel", anchor="w",
                         justify="left")
        hint.pack(fill="x", padx=10, pady=(0, 6))
        ui_parts.follow_wrap(tab, hint, int(24 * win.dpi), 200)
        self.table = Table(tab, win, self.with_tags([(k, _(t), w, a, kind) for k, t, w, a, kind in self.COLS]),
                           height=6, on_select=self.picked, multi=True)
        self.table.pack(fill="x", padx=10)
        self.table.tree.bind("<Button-3>", self.row_popup)
        self.table.tree.bind("<Double-Button-1>", self.open_recording)
        body = tk.Frame(tab, bg=c["panel"])
        body.pack(fill="both", expand=True)
        self.scroll = ScrollFrame(body, win)
        self.board = tk.Canvas(self.scroll.inner, bg=c["panel"], highlightthickness=0, bd=0, height=120)
        self.board.pack(fill="x", padx=10, pady=(8, 0))
        self.board.bind("<Configure>", lambda e: self.draw())
        self.rid = None
        self.seen = None
        self.icon_tries = 0
        self.multi = []               # as sessões escolhidas juntas (Ctrl ou Shift), somadas (teste71)

    def store(self):
        return getattr(self.win.app, "prod_history", None)

    def money(self, rec):
        """(lucro, venda, material, lucro por hora) do resumo com os preços de agora da Bancada; num resumo antigo, os
        guardados nele. O lucro é None sem nenhum preço de venda."""
        pp = pr.history_profit(self.owner.cfg(), rec)
        if pp is None:
            return rec.get("profit"), rec.get("revenue"), rec.get("cost"), rec.get("per_hour")
        if not pp["priced"]:
            return None, None, None, None
        return pp["profit"], pp["revenue"], pp["cost"], pp["per_hour"]

    def refresh(self, force=False):
        st = self.store()
        if st is None:
            return
        # os preços da Bancada entram na conta: informar um preço refaz o lucro de todas as sessões
        sig = (st.version, repr(sorted(pr.settings(self.owner.cfg())["prices"].items())))
        if sig == self.seen and not force:
            return
        self.seen = sig
        recs = self.shown(st)
        rows = [self.tagged(dict(
            id=r["id"], when=_when(r), char=_who(r), dur=r.get("dur"),
            items=", ".join(it.get("short") or meter.item_name(it["id"]) for it in r.get("items") or []),
            units=r.get("units"), rate=round(r.get("avg_on") or 0), profit=self.money(r)[0]), r) for r in recs]
        self.table.set_rows(rows, key_fn=lambda row: row["id"])
        ids = {r["id"] for r in recs}
        if self.rid not in ids:
            self.rid = recs[0]["id"] if recs else None
        self.multi = [i for i in self.multi if i in ids]
        if len(self.multi) > 1:                # a soma escolhida continua escolhida
            self.table.tree.selection_set(self.multi)
        elif self.rid is not None:
            self.multi = []
            self.table.select(self.rid)
        self.icon_tries = 0
        self.draw()

    def picked(self, row):
        sel = [r["id"] for r in self.table.selected_all()]
        if len(sel) > 1:                       # várias com Ctrl ou Shift: a soma delas (teste71)
            if sel != self.multi:
                self.multi = sel
                self.draw()
            return
        was, self.multi = self.multi, []
        if row is not None and row["id"] != self.rid:
            self.rid = row["id"]
            self.icon_tries = 0
            self.draw()
        elif was:
            self.draw()

    def delete(self):
        st = self.store()
        sel = self.table.selected_all()
        if st is None or not sel:
            return
        st.delete([r["id"] for r in sel])
        self.rid = None
        self.refresh(force=True)

    def clear(self):
        st = self.store()
        n = len(st.records) if st is not None else 0
        if not n or not messagebox.askyesno(_("Limpar o histórico"),
                                            _("Apagar as %d sessões salvas? Não dá para desfazer.") % n,
                                            icon="warning", parent=self.win.top):
            return
        st.clear()
        self.rid = None
        self.refresh(force=True)

    def draw_sum(self, cv, recs, z, W):
        """As sessões de produção escolhidas juntas (o usuário, teste71: "ao selecionar vários os resumos fossem
        somados abaixo"): os números somados (o lucro com os preços de agora da Bancada) e cada produto com o total e em
        quantas sessões ele entrou."""
        win, col = self.win, self.win.c
        y = 4 * z
        n = len(recs)
        ms = sum(r.get("dur") or 0 for r in recs)
        priced = [p for p in (self.money(r)[0] for r in recs) if p is not None]
        profit = sum(priced)
        cv.create_text(0, y, anchor="nw", text=_("%d sessões de produção somadas") % n + " · " + dur(ms),
                       font=win.f["head"], fill=col["fg"])
        y += 28 * z
        tiles = [(_("Sessões"), full(n), col["accent"]), (_("Tempo"), dur(ms), col["fg"]),
                 (_("Criados"), full(sum(r.get("units") or 0 for r in recs)), col["fg"]),
                 (_("Lucro estimado"), (num(profit) + " z") if priced else _("sem preço de venda"),
                  (col["good"] if profit > 0 else col["bad"]) if priced else col["muted"]),
                 (_("Gasto na loja"), num(sum(r.get("spent") or 0 for r in recs)) + " z", col["fg"])]
        gap = 10 * z
        k_ = max(1, min(len(tiles), int((W + gap) // (150 * z + gap))))
        tw, th = (W - gap * (k_ - 1)) / k_, 58 * z
        for k, (label, value, color) in enumerate(tiles):
            r_, c_ = divmod(k, k_)
            x0, y0 = c_ * (tw + gap), y + r_ * (th + gap)
            cv.create_rectangle(x0, y0, x0 + tw, y0 + th, fill=col["tile"], outline="")
            cv.create_text(x0 + 10 * z, y0 + 8 * z, anchor="nw", text=label, font=win.f["small"], fill=col["muted"])
            big = len(value) <= 11
            vid = cv.create_text(x0 + 10 * z, y0 + (26 if big else 32) * z, anchor="nw", text=value,
                                 font=win.f["tile" if big else "text"], fill=color)
            ui_parts_fit(cv, vid, value, tw - 16 * z)
        y += ((len(tiles) + k_ - 1) // k_) * (th + gap) + 8 * z
        # as sessões de grupos diferentes lado a lado: o que cada grupo rendeu (comparar estratégias)
        groups = pr.history_groups(recs)
        if groups:
            cv.create_text(0, y, anchor="nw", text=_("Por grupo"), font=win.f["head"], fill=col["fg"])
            y += 24 * z
            for g, rs in groups:
                gms = sum(r.get("dur") or 0 for r in rs)
                units = sum(r.get("units") or 0 for r in rs)
                on_min = sum((r.get("units") or 0) / float(r["avg_on"]) for r in rs if r.get("avg_on"))
                parts = [sessions_text(len(rs)),
                         _("%s por minuto em produção") % (full(round(units / on_min)) if on_min else "—")]
                gains = [p for p in (self.money(r)[0] for r in rs) if p is not None]
                if gains and gms:
                    parts.append(_("lucro por hora %s") % (num(sum(gains) / (gms / 3600000.0)) + " z"))
                cv.create_text(0, y, anchor="nw", text=g or _("Sem grupo"), font=win.f["text"], fill=col["fg"])
                cv.create_text(min(W, 680 * z), y, anchor="ne", text=" · ".join(parts), font=win.f["text"],
                               fill=col["muted"])
                y += 20 * z
            y += 8 * z
        per = {}
        for r in recs:
            for it in r.get("items") or []:
                d = per.setdefault(it["id"], [0, 0, 0])
                d[0] += it.get("total") or 0
                d[1] += 1
                d[2] += it.get("fails") or 0
        cv.create_text(0, y, anchor="nw", text=_("Produtos"), font=win.f["head"], fill=col["fg"])
        y += 24 * z
        for item, (total, k, fails) in sorted(per.items(), key=lambda kv: -kv[1][0]):
            right = (_("×%s em %d sessões") % (full(total), k)) if k > 1 else _("×%s em 1 sessão") % full(total)
            if fails:
                right += " · " + _("%s falhas") % full(fails)
            cv.create_text(0, y, anchor="nw", text=meter.item_name(item), font=win.f["text"], fill=col["fg"])
            cv.create_text(min(W, 520 * z), y, anchor="ne", text=right, font=win.f["text"], fill=col["muted"])
            y += 20 * z
        if priced and len(priced) < n:
            y += 6 * z
            cv.create_text(0, y, anchor="nw", font=win.f["small"], fill=col["muted"],
                           text=_("O lucro soma as %d sessões com preço de venda; as outras ficam de fora.")
                           % len(priced))
            y += 18 * z
        return y

    def draw(self):
        cv = self.board
        cv.delete("all")
        win, col = self.win, self.win.c
        z = win.dpi * getattr(win, "zoom", 1.0)
        W = max(300, cv.winfo_width())
        if self.compare_draw(cv, z):          # dois grupos lado a lado (Comparar grupos)
            return
        st = self.store()
        recs = [st.get(i) for i in self.multi if st.get(i) is not None] if st is not None else []
        if len(recs) > 1:
            cv.configure(height=self.draw_sum(cv, recs, z, W) + 12 * z)
            return
        rec = st.get(self.rid) if st is not None and self.rid else None
        y = 4 * z
        if rec is None:
            msg = (_("Escolha uma sessão na lista.") if st is not None and st.records
                   else _("Nenhuma sessão de produção salva ainda."))
            cv.create_text(0, y, anchor="nw", text=msg, font=win.f["head"], fill=col["muted"])
            cv.configure(height=40 * z)
            return
        cfg = self.owner.cfg()
        dark = _lum(col["bg"]) < 0.5
        items = rec.get("items") or []
        colors = pr.pick_colors(items, dark) if items else {}
        later = False
        cv.create_text(0, y, anchor="nw", text=head_text(rec, _("Sessão de produção")), font=win.f["head"],
                       fill=col["fg"])
        y += 28 * z
        # os números da sessão (o lucro com os preços de agora da Bancada)
        profit, revenue, cost, per_hour = self.money(rec)

        def zeny(v):
            return (num(v) + " z") if v is not None else "—"
        tiles = [(_("Lucro estimado"), zeny(profit) if profit is not None else _("sem preço de venda"),
                  col["muted"] if profit is None else col["good"] if profit > 0 else col["bad"],
                  "tile" if profit is not None else "text"),       # o aviso em letra menor (cabe no quadro)
                 (_("Venda"), zeny(revenue) if profit is not None else "—", col["fg"]),
                 (_("Material"), zeny(cost) if profit is not None else "—", col["fg"]),
                 (_("Lucro por hora"), zeny(per_hour), col["fg"]),
                 (_("Gasto na loja"), zeny(rec.get("spent") or 0), col["fg"]),
                 (_("Criados"), full(rec.get("units") or 0), col["fg"]),
                 (_("Por minuto em produção"), full(round(rec.get("avg_on") or 0)), col["fg"])]
        gap = 10 * z
        n = max(1, min(len(tiles), int((W + gap) // (150 * z + gap))))
        tw, th = (W - gap * (n - 1)) / n, 58 * z
        for k, (label, value, color, *font) in enumerate(tiles):
            r_, c_ = divmod(k, n)
            x0, y0 = c_ * (tw + gap), y + r_ * (th + gap)
            cv.create_rectangle(x0, y0, x0 + tw, y0 + th, fill=col["tile"], outline="")
            cv.create_text(x0 + 10 * z, y0 + 8 * z, anchor="nw", text=label, font=win.f["small"], fill=col["muted"])
            big = (font or ["tile"])[0] == "tile"
            vid = cv.create_text(x0 + 10 * z, y0 + (26 if big else 32) * z, anchor="nw", text=value,
                                 font=win.f["tile" if big else "text"], fill=color)
            ui_parts_fit(cv, vid, value, tw - 16 * z)
        y += ((len(tiles) + n - 1) // n) * (th + gap) + 8 * z
        # cada produto
        cv.create_text(0, y, anchor="nw", text=_("Produtos"), font=win.f["head"], fill=col["fg"])
        y += 24 * z
        heads = [(_("Produto"), 0.0, "w"), (_("Criados"), 0.42, "e"), (_("Criações"), 0.52, "e"),
                 (_("Por minuto"), 0.63, "e"), (_("Por hora"), 0.75, "e"), (_("Falhas"), 0.89, "e"),
                 (_("Minutos"), 1.0, "e")]
        for name, fx, anchor in heads:
            cv.create_text(fx * W, y, anchor="n" + anchor, text=name, font=win.f["small"], fill=col["muted"])
        y += 18 * z
        cv.create_line(0, y, W, y, fill=col["grid"])
        y += 2 * z
        px = int(round(22 * z))
        for k, it in enumerate(items):
            rh = 30 * z
            if k % 2:
                cv.create_rectangle(0, y, W, y + rh, fill=col["row_alt"], outline="")
            cy = y + rh / 2
            cv.create_rectangle(4 * z, cy - 5 * z, 14 * z, cy + 5 * z, fill=colors.get(it["id"], col["accent"]),
                                outline="")
            img = ui_parts.item_photo(win, it["id"], px)
            if img is not None:
                cv.create_image(20 * z, cy, image=img, anchor="w")
            later = later or (img is None and win.icons.waiting)
            name = meter.item_name(it["id"])
            nx = 26 * z + px
            nid = cv.create_text(nx, cy, anchor="w", text=name, font=win.f["text"], fill=col["fg"])
            ui_parts_fit(cv, nid, name, 0.42 * W - 70 * z - nx)
            per_h = it.get("per_h")
            nf, tries = it.get("fails") or 0, it.get("tries") or 0
            cells = [(0.42, full(it["total"]), col["fg"]), (0.52, full(it["crafts"]), col["muted"]),
                     (0.63, full(round(it["avg_on"])), col[pr.rate_level(cfg, it["avg_on"], it["id"])]),
                     (0.75, full(per_h) if per_h is not None else "—",
                      col[pr.hour_level(cfg, per_h, it["id"])] if per_h is not None else col["muted"]),
                     (0.89, ("%s (%s)" % (full(nf), _pct(nf / float(tries)))) if nf and tries else full(nf),
                      col["bad"] if nf else col["muted"]),
                     (1.0, str(it.get("minutes_on") or 0), col["muted"])]
            for fx, txt, color in cells:
                cv.create_text(fx * W, cy, anchor="e", text=txt, font=win.f["text"], fill=color)
            y += rh
        y += 14 * z
        # onde foi o tempo
        t = rec.get("time")
        if t:
            cv.create_text(0, y, anchor="nw", text=_("Onde foi o tempo"), font=win.f["head"], fill=col["fg"])
            y += 24 * z
            parts = [(t.get("craft", 0), col["good"], _("Criando")), (t.get("buy", 0), col["mid"], _("Comprando")),
                     (t.get("cart", 0), col["accent"], _("Carrinho ou armazém")),
                     (t.get("stop", 0), col["bad"], _("Parado"))]
            x, bh = 0.0, 14 * z
            for frac, color, _label in parts:
                w = max(0.0, frac) * W
                if w >= 1:
                    cv.create_rectangle(x, y, max(x + 1, x + w - 2 * z), y + bh, fill=color, outline="")
                x += w
            y += bh + 6 * z
            txt = " · ".join("%s %s" % (label, _pct(frac)) for frac, _c, label in parts if frac > 0.0005)
            cv.create_text(0, y, anchor="nw", text=txt, font=win.f["small"], fill=col["muted"])
            y += 24 * z
        # o material gasto
        sup = rec.get("supplies") or []
        if sup:
            cv.create_text(0, y, anchor="nw", text=_("Material gasto"), font=win.f["head"], fill=col["fg"])
            y += 26 * z
            x, sp = 0.0, int(round(20 * z))
            for m, used in sup:
                txt = "%s× %s" % (full(used), meter.item_name(m))
                w = sp + 6 * z + win.f["small"].measure(txt) + 20 * z
                if x > 0 and x + w > W:
                    x, y = 0.0, y + 26 * z
                img = ui_parts.item_photo(win, m, sp)
                if img is not None:
                    cv.create_image(x, y + 10 * z, image=img, anchor="w")
                later = later or (img is None and win.icons.waiting)
                cv.create_text(x + sp + 6 * z, y + 10 * z, anchor="w", text=txt, font=win.f["small"], fill=col["fg"])
                x += w
            y += 34 * z
        # os atributos no fim (as cores do widget)
        attrs = rec.get("attrs") or []
        if attrs:
            cv.create_text(0, y, anchor="nw", text=_("Atributos no fim da sessão"), font=win.f["head"],
                           fill=col["fg"])
            y += 26 * z
            x = 0.0
            for k, v, where in attrs:
                color = pr.ATTR_COLORS.get(k, col["accent"])
                label = _(STAT_NAMES.get(k, k.upper()))
                value = ("%d" % round(v)) if v is not None else "—"
                w = win.f["small"].measure(label) + 8 * z + win.f["head"].measure(value) + 22 * z
                cv.create_polygon(_rr(x, y, x + w, y + 24 * z, 5 * z), smooth=True,
                                  fill=ui_parts.mix(col["tile"], color, 0.22),
                                  outline=ui_parts.mix(col["tile"], color, 0.75))
                cv.create_text(x + 10 * z, y + 12 * z, anchor="w", text=label, font=win.f["small"],
                               fill=color if dark else ui_parts.mix(color, "#000000", 0.45))
                cv.create_text(x + w - 10 * z, y + 12 * z, anchor="e", text=value, font=win.f["head"],
                               fill=col["muted"] if (v is None or where == "default") else col["fg"])
                x += w + 6 * z
            y += 36 * z
        # os cartões que a sessão ganhou
        cards = rec.get("cards") or []
        if cards:
            cv.create_text(0, y, anchor="nw", text=_("Cartões da sessão"), font=win.f["head"], fill=col["fg"])
            y += 26 * z
            x = 0.0
            for _key, title, chip in cards:
                txt = title + (("  " + chip) if chip else "")
                w = win.f["small"].measure(txt) + 22 * z
                if x > 0 and x + w > W:
                    x, y = 0.0, y + 30 * z
                cv.create_polygon(_rr(x, y, x + w, y + 24 * z, 12 * z), smooth=True, fill=col["tile"],
                                  outline=col["accent"])
                cv.create_text(x + w / 2, y + 12 * z, text=txt, font=win.f["small"], fill=col["fg"])
                x += w + 8 * z
            y += 34 * z
        cv.configure(height=y + 10 * z)
        if later and self.icon_tries < 20:
            self.icon_tries += 1
            self.win.top.after(700, self.draw)


def ui_parts_fit(cv, item, text, max_w):
    """Corta com reticências o texto de um item do Canvas que passa de max_w."""
    try:
        box = cv.bbox(item)
        if not box or box[2] - box[0] <= max_w:
            return
        lo, hi = 0, len(text)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            cv.itemconfigure(item, text=text[:mid] + "…")
            b = cv.bbox(item)
            if b[2] - b[0] <= max_w:
                lo = mid
            else:
                hi = mid - 1
        cv.itemconfigure(item, text=text[:lo] + "…")
    except tk.TclError:
        pass


# ------------------------------------------------------------ Cartões do modo produção

class CardsPage:
    def __init__(self, owner, nb):
        self.owner = owner
        win = self.win = owner.win
        c = win.c
        tab = tk.Frame(nb, bg=c["panel"])
        nb.add(tab, text=_("Cartões"))
        self.scroll = ScrollFrame(tab, win)
        self.inner = self.scroll.inner
        self.built = False
        self.sig = None

    def cfg(self):
        return self.owner.cfg()

    def refresh(self, c):
        """A página só depende da configuração, não do replay: ela se refaz na primeira vez e quando muda a lista de
        sons da pasta (o menu do widget troca a pasta); as mudanças feitas aqui se refazem sozinhas. Até o teste44 ela
        se refazia a cada 5 s de replay lido, e a caixa aberta fechava no meio da escolha (o usuário: "a tela de
        cartões ficava atualizando com frequência oque atrapalhava de setar os alertas")."""
        folder = self.cfg().get("sound_folder") or ""
        sig = (folder, sounds.stamp(folder))
        if self.built and sig == self.sig:
            return
        self.sig = sig
        self.build()

    def build(self):
        win, col = self.win, self.win.c
        cfg = self.cfg()
        p = pr.settings(cfg)
        self.built = True
        for w in self.inner.winfo_children():
            w.destroy()
        box = tk.Frame(self.inner, bg=col["panel"])
        box.pack(fill="x", padx=12, pady=10)
        win.label(box, _("Modo produção do widget"), "head", "fg", "panel", anchor="w").pack(fill="x")
        txt = win.label(box, _("Ao vivo, a primeira criação com Preparar Poção, Culinária Avançada, Farmacologia "
                               "Avançada ou Manipular Poção abre no widget o cartão \"Deseja iniciar sessão de "
                               "produção?\". Em produção, o widget mostra só o que importa para a criação, com uma aba "
                               "por produto (o clique ou a rodinha do mouse troca de produto), nas linhas que você "
                               "escolher aqui, na ordem daqui. O ✕ do cartão recusa só aquela gravação."),
                        "small", "muted", "panel", anchor="w", justify="left")
        txt.pack(fill="x", pady=(2, 8))
        ui_parts.follow_wrap(box, txt, 0, 300)
        ask = tk.BooleanVar(win.top, bool(cfg.get("prod_ask", True)))

        def set_ask():
            cfg["prod_ask"] = bool(ask.get())
            self.owner.save()
        ttk.Checkbutton(box, text=_("Perguntar ao criar e ao abrir um replay com criações (o cartão \"Sessão de "
                                    "produção\")"),
                        variable=ask, style="An.TCheckbutton", command=set_ask).pack(anchor="w")
        lines = tk.Frame(self.inner, bg=col["panel"], padx=12, pady=8)
        lines.pack(fill="x", padx=12, pady=(0, 10))
        win.label(lines, _("Linhas do widget em produção (as de cima primeiro; as setas sobem e descem cada linha; "
                           "cabem tantas quantas linhas o widget tiver)"), "head", "fg", "panel", anchor="w").grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(0, 6))
        order = p["lines"] + [k for k in pr.LINE_KEYS if k not in p["lines"]]
        names = {k: (n, d) for k, n, d in pr.LINES}
        for r, key in enumerate(order, start=1):
            on = tk.BooleanVar(win.top, key in p["lines"])
            if key in p["lines"]:             # as setas ao lado do nome (o usuário não sabia o que eram, lá na ponta)
                i = p["lines"].index(key)
                up = ttk.Button(lines, text="↑", width=3, style="An.TButton", command=lambda k=key: self.move(k, -1))
                up.grid(row=r, column=0, padx=(0, 2), pady=1)
                dn = ttk.Button(lines, text="↓", width=3, style="An.TButton", command=lambda k=key: self.move(k, 1))
                dn.grid(row=r, column=1, padx=(0, 10), pady=1)
                if i == 0:
                    up.state(["disabled"])
                if i == len(p["lines"]) - 1:
                    dn.state(["disabled"])
            ttk.Checkbutton(lines, text=_(names[key][0]), variable=on, style="An.TCheckbutton",
                            command=lambda k=key, v=on: self.toggle_line(k, v.get())).grid(row=r, column=2,
                                                                                         sticky="w")
            win.label(lines, _(names[key][1]), "small", "muted", "panel", anchor="w").grid(row=r, column=3,
                                                                                          sticky="w", padx=10)
        lines.columnconfigure(3, weight=1)
        # as cores como o usuário escreveu (teste43): "Dourado: Verde - Acima de 1200 / Amarelo - Entre 800 e 1200 /
        # Vermelho - Abaixo de 800. Aí para elixir vermelho e azul você cobra 20% a mais de produtividade". O Dourado
        # (e os outros produtos) tem os limites digitados; o Azul e o Vermelho, os mesmos com a porcentagem a mais
        lim = tk.Frame(self.inner, bg=col["panel"], padx=12, pady=4)
        lim.pack(fill="x", padx=12, pady=(0, 10))
        win.label(lim, _("Cores das médias e do último minuto"), "head", "fg", "panel", anchor="w").pack(fill="x")
        fields, shown = {}, []

        def text(row, t, color="muted"):
            w = win.label(row, t, "small", color, "panel")
            w.pack(side="left")
            return w

        def dot(row, tone):
            tk.Label(row, text="●", bg=col["panel"], fg=col[tone], font=win.f["small"]).pack(side="left",
                                                                                             padx=(14, 3))

        def entry(row, key, default):
            var = fields[key] = tk.StringVar(win.top, str(p.get(key, default)))
            tk.Entry(row, textvariable=var, width=7, font=win.f["text"],
                     **ui_parts.field_look(col)).pack(side="left", padx=4, ipady=2)

        for title, green, yellow in ((_("Por minuto"), "green_min", "yellow_min"),
                                     (_("Por hora"), "hour_green", "hour_yellow")):
            win.label(lim, title, "small", "fg", "panel", anchor="w").pack(fill="x", pady=(6, 2))
            row = tk.Frame(lim, bg=col["panel"])
            row.pack(fill="x", padx=(10, 0))
            text(row, _("Elixir Dourado e os outros produtos:"))
            dot(row, "good")
            text(row, _("Verde acima de"))
            entry(row, green, 0)
            dot(row, "mid")
            text(row, _("Amarelo entre"))
            entry(row, yellow, 0)
            mid_to = text(row, "")
            dot(row, "bad")
            red = text(row, "")
            # o Azul e o Vermelho com a porcentagem a mais (o usuário, teste36: 20%) e os do Manipular Poção com a
            # porcentagem a menos (teste45: 70%); a porcentagem fica na linha de por minuto e vale para as duas
            bands = []
            for key, label, word, which, default in (
                    ("fast_pct", _("Elixir Azul e Vermelho:"), _("% a mais"), "fast", pr.FAST_PCT),
                    ("slow_pct", _("Manipular Poção (Frasco de Terrário e os outros):"), _("% a menos"), "slow",
                     pr.BIONIC_PCT)):
                band = tk.Frame(lim, bg=col["panel"])
                band.pack(fill="x", padx=(10, 0), pady=(3, 0))
                text(band, label)
                if green == "green_min":
                    entry(band, key, default)
                    text(band, word)
                dot(band, "good")
                b_green = text(band, "")
                dot(band, "mid")
                b_mid = text(band, "")
                dot(band, "bad")
                b_red = text(band, "")
                bands.append((which, b_green, b_mid, b_red))
            shown.append((green, yellow, mid_to, red, bands))

        def show_bands():
            """As faixas que dependem do que foi digitado: o fim do amarelo, o vermelho e as do Azul e do Vermelho e
            as do Manipular Poção."""
            facs = {"fast": pr.item_factor(cfg, pr.FAST_ITEMS[0]), "slow": pr.slow_factor(cfg)}
            for green, yellow, mid_to, red, bands in shown:
                g, y = p.get(green, 0), p.get(yellow, 0)
                try:
                    mid_to.configure(text=_("e %s") % full(g))
                    red.configure(text=_("Vermelho abaixo de %s") % full(y))
                    for which, b_green, b_mid, b_red in bands:
                        gf, yf = int(round(g * facs[which])), int(round(y * facs[which]))
                        b_green.configure(text=_("Verde acima de %s") % full(gf))
                        b_mid.configure(text=_("Amarelo entre %s e %s") % (full(yf), full(gf)))
                        b_red.configure(text=_("Vermelho abaixo de %s") % full(yf))
                except tk.TclError:
                    pass
        show_bands()
        note_box = tk.Frame(self.inner, bg=col["panel"], padx=12)
        note_box.pack(fill="x", padx=12, pady=(0, 10))
        note = win.label(note_box, _("Cada produto tem a sua aba no widget, com as cores dele: a média por minuto e o "
                                     "último minuto usam os limites por minuto; a média por hora, os por hora; no "
                                     "Elixir Azul e no Vermelho, os dois sobem pela porcentagem acima, e nos produtos "
                                     "do Manipular Poção, que esperam o proc da bota, descem. O cartão \"Potou fofo\" "
                                     "do fim da sessão vale quando a média por minuto do elixir fica no vermelho. O "
                                     "peso fica verde de 85% a 89% e vermelho a partir de 90%, quando as skills "
                                     "travam."), "small", "muted", "panel", anchor="w", justify="left")
        note.pack(fill="x")
        ui_parts.follow_wrap(note_box, note, 24, 300)

        def set_lim(*_a):
            for key, var in fields.items():
                try:
                    p[key] = max(0, int(var.get().strip().replace(".", "")))
                except ValueError:
                    continue
            show_bands()
            self.owner.save()
        for var in fields.values():
            var.trace_add("write", set_lim)
        al = tk.Frame(self.inner, bg=col["panel"], padx=12, pady=8)
        al.pack(fill="x", padx=12, pady=(0, 10))
        win.label(al, _("Avisos de buff em produção"), "head", "fg", "panel", anchor="w").grid(
            row=0, column=0, columnspan=7, sticky="w")
        al.columnconfigure(6, weight=1)                    # a sobra fica à direita: as caixas de cada buff juntas
        # o som de cada buff (o usuário, teste44: "Nos avisos de buff adicione o barulho dos procs podendo ao começar e
        # ao acabar"): a lista de sons dos efeitos acompanhados da aba Cartões, um ao começar e outro ao acabar
        hint = win.label(al, _("Como os efeitos acompanhados da aba Cartões: cada buff pode avisar no widget ao "
                               "começar, ao acabar ou alguns segundos antes de acabar (por 20 s, na linha \"Aviso de "
                               "buff\", na posição dela na lista acima: vermelho quando acaba, amarelo antes, verde "
                               "quando começa) e tocar um som ao começar e outro ao acabar, da mesma lista de sons dos "
                               "efeitos acompanhados, com os da sua pasta de sons. O aviso de antes de acabar toca o "
                               "som de acabar. Escolher um som toca ele uma vez."), "small", "muted", "panel",
                         anchor="w", justify="left")
        hint.configure(wraplength=860)
        hint.grid(row=1, column=0, columnspan=7, sticky="w", pady=(0, 6))
        ui_parts.follow_wrap(al, hint, 24, 300)
        for i, head in enumerate((_("Buff"), _("Aviso no widget"), _("Segundos antes"), _("Som ao começar"),
                                  _("Som ao acabar"), _("Tom"))):
            win.label(al, head, "small", "muted", "panel", anchor="w").grid(row=2, column=i, sticky="w",
                                                                            padx=(0, 10))
        whens = [_(t) for t in ALERT_WHEN_TEXT]
        tones = [_(TONE_TEXT[t]) for t in pr.ALERT_TONES]
        names = self.sound_names()
        rules = pr.alert_rules(cfg)
        snds = pr.alert_sounds(cfg)
        for k, efst in enumerate(pr.ALERT_EFSTS):
            when, before = rules[efst]
            sd = snds[efst]
            r = 3 + k                                          # um buff por linha
            win.label(al, meter.status_name(efst), "text", "fg", "panel", anchor="w").grid(
                row=r, column=0, sticky="w", padx=(0, 10), pady=2)
            wv = tk.StringVar(win.top, whens[pr.ALERT_WHEN.index(when)])
            wb = ttk.Combobox(al, textvariable=wv, values=whens, state="readonly", width=16, style="An.TCombobox",
                              font=win.f["text"])
            wb.grid(row=r, column=1, sticky="w", padx=(0, 10), pady=2)
            bv = tk.StringVar(win.top, "%d s" % before)
            bb = ttk.Combobox(al, textvariable=bv, values=["%d s" % s for s in cards.BEFORE_CHOICES], width=7,
                              style="An.TCombobox", font=win.f["text"],
                              state="normal" if when == "before" else "disabled")
            bb.grid(row=r, column=2, sticky="w", padx=(0, 10), pady=2)
            wb.bind("<<ComboboxSelected>>", lambda e, ef=efst, v=wv, b=bb: self.alert_when(ef, v, b))
            for ev in ("<<ComboboxSelected>>", "<Return>", "<FocusOut>"):
                bb.bind(ev, lambda e, ef=efst, v=bv: self.alert_before(ef, v))
            sv = tk.StringVar(win.top, self.sound_label(sd["start"]))
            nv = tk.StringVar(win.top, self.sound_label(sd["end"]))
            tv = tk.StringVar(win.top, _(TONE_TEXT[sd["tone"]]))
            sb = ttk.Combobox(al, textvariable=sv, values=names, state="readonly", width=15, style="An.TCombobox",
                              font=win.f["text"])
            sb.grid(row=r, column=3, sticky="w", padx=(0, 10), pady=2)
            eb = ttk.Combobox(al, textvariable=nv, values=names, state="readonly", width=15, style="An.TCombobox",
                              font=win.f["text"])
            eb.grid(row=r, column=4, sticky="w", padx=(0, 10), pady=2)
            tb = ttk.Combobox(al, textvariable=tv, values=tones, state="readonly", width=10, style="An.TCombobox",
                              font=win.f["text"])
            tb.grid(row=r, column=5, sticky="w", pady=2)
            self.tone_state(tb, sd)
            for which, b in (("start", sb), ("end", eb), ("tone", tb)):
                b.bind("<<ComboboxSelected>>",
                       lambda e, ef=efst, w=which, s=sv, n=nv, t=tv, x=tb: self.alert_sound(ef, w, s, n, t, x))

    def sound_names(self):
        """A lista de sons dos avisos: "Sem som", os do programa e os da pasta de sons da pessoa (a mesma dos efeitos
        acompanhados da aba Cartões)."""
        cfg = self.cfg()
        used = [k for sd in pr.alert_sounds(cfg).values() for k in (sd["start"], sd["end"]) if k]
        mine, total = sounds.short_list(cfg.get("sound_folder"), used)
        return ([_("Sem som")] + [_(sounds.NAMES[k]) for k in sounds.KEYS] + [n for _k, n in mine]
                + ([self.pick_entry(total)] if total > len(mine) else []))

    @staticmethod
    def pick_entry(total):
        """A entrada das caixas de som que abre a janela de busca dos sons da pasta (a pasta grande não cabe)."""
        return _("Escolher da pasta (%s)…") % full(total)

    @staticmethod
    def sound_label(key):
        if not key:
            return _("Sem som")
        return _(sounds.NAMES[key]) if key in sounds.NAMES else sounds.label(key)

    def sound_key(self, name):
        """A chave do som pelo nome da lista ("" = sem som)."""
        k = next((k for k in sounds.KEYS if _(sounds.NAMES[k]) == name), None)
        return k or next((k for k, n in sounds.custom_sounds(self.cfg().get("sound_folder")) if n == name), "")

    @staticmethod
    def tone_state(box, sd):
        """O tom só vale para os sons do programa (os da pasta tocam como são, como na aba Cartões)."""
        own = any(k and not sounds.is_custom(k) for k in (sd["start"], sd["end"]))
        try:
            box.configure(state="readonly" if own else "disabled")
        except tk.TclError:
            pass

    def alert_sound(self, efst, which, start_var, end_var, tone_var, tone_box):
        """O som de começar, o de acabar ou o tom do buff; o som escolhido toca uma vez (como na aba Cartões)."""
        cfg = self.cfg()
        tone = next((t for t in pr.ALERT_TONES if _(TONE_TEXT[t]) == tone_var.get()), None)
        picking = self.pick_entry(len(sounds.custom_sounds(cfg.get("sound_folder"))))
        if which in ("start", "end") and (start_var if which == "start" else end_var).get() == picking:
            # a pasta grande: a escolha é na janela de busca; a caixa volta ao som em uso até lá
            var = start_var if which == "start" else end_var
            old = pr.alert_sounds(cfg)[efst]
            var.set(self.sound_label(old[which]))

            def picked(key):
                pr.set_alert_sound(cfg, efst, **{which: key})
                self.owner.save()
                self.mod_play(key, pr.alert_sounds(cfg)[efst]["tone"])
                self.build()                        # as caixas passam a listar o som novo
            self.win.app.pick_sound(old[which], picked, parent=self.win.top, tone=old["tone"])
            return
        pr.set_alert_sound(cfg, efst, start=self.sound_key(start_var.get()), end=self.sound_key(end_var.get()),
                           tone=tone)
        self.owner.save()
        sd = pr.alert_sounds(cfg)[efst]
        self.tone_state(tone_box, sd)
        if which == "tone":                    # o tom: toca o som do programa que o buff tiver
            key = next((k for k in (sd["start"], sd["end"]) if k and not sounds.is_custom(k)), "")
        else:
            key = sd[which]
        if key:
            self.mod_play(key, sd["tone"])

    def mod_play(self, key, tone):
        # o módulo que está rodando (no exe é o __main__; um "import dpsmeter" carregaria outra cópia do programa)
        mod = sys.modules[type(self.win.app).__module__]
        mod.play_sound((key, tone), self.cfg().get("tracker_volume", 40))

    def alert_when(self, efst, var, box):
        """Quando o buff avisa (sem aviso, ao começar, ao acabar ou antes de acabar); os segundos só valem no
        "antes"."""
        whens = [_(t) for t in ALERT_WHEN_TEXT]
        when = pr.ALERT_WHEN[whens.index(var.get())] if var.get() in whens else "off"
        pr.set_alert_rule(self.cfg(), efst, when=when)
        try:
            box.configure(state="normal" if when == "before" else "disabled")
        except tk.TclError:
            pass
        self.owner.save()

    def alert_before(self, efst, var):
        """Quantos segundos antes de acabar ("30 s", "1:30"...); um texto que não é número volta ao de antes."""
        secs = cards.parse_secs(var.get(), 1, pr.ALERT_BEFORE_MAX)
        if secs is None:
            var.set("%d s" % pr.alert_rules(self.cfg())[efst][1])
            return
        pr.set_alert_rule(self.cfg(), efst, before=secs)
        var.set("%d s" % secs)
        self.owner.save()

    def toggle_line(self, key, on):
        p = pr.settings(self.cfg())
        p["lines"] = [k for k in p["lines"] if k != key] + ([key] if on else [])
        self.owner.save()
        self.build()

    def move(self, key, step):
        p = pr.settings(self.cfg())
        ls = p["lines"]
        i = ls.index(key)
        j = max(0, min(len(ls) - 1, i + step))
        ls[i], ls[j] = ls[j], ls[i]
        self.owner.save()
        self.build()

