# -*- coding: utf-8 -*-
"""A página "Como funciona" da aba XP da análise (o usuário, teste52 e teste53).

De cima para baixo: a conta de cada abate (as quatro peças), o quadro de como os bônus formam o fator (com um exemplo
de números ao lado, em conta corrida), as duas divisões do grupo lado a lado (com a barra de quem fica com quanto), o
que sabemos e o que presumimos, quando a estimativa é mais e menos precisa e como calibrar.

Os quadros são Canvas que acompanham a largura da página (Board): cada um se refaz quando a largura ou o zoom mudam, o
texto quebra pela largura (create_text com width) e a altura do Canvas é a do desenho. Mudar a altura não refaz nada
(a largura é a mesma), então não há laço de <Configure>.
"""

import tkinter as tk
import tkinter.font as tkfont

import ui_parts
from analysis_ui import ScrollFrame
from fmt import dec, full
from i18n import _

# a cor de cada grupo de bônus no quadro, na ordem da conta; o texto fica nas cores do tema (a cor é só da faixa)
HUES = ("#5b9cff", "#c084fc", "#4ade80", "#fbbf24", "#ff7a59")
TWO_COLS = 560            # abaixo desta largura (px a 100%) os cartões lado a lado ficam um embaixo do outro
NARROW_TEXT = 260         # o quadro dos bônus com menos que isto para o texto: o exemplo entra embaixo do texto
MAX_W = 1000              # largura máxima da página (px a 100%): com a análise maximizada as linhas ficavam compridas


def _dark(color):
    try:
        r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    except (TypeError, ValueError):
        return True
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255.0 < 0.5


def rrect(cv, x1, y1, x2, y2, r, **kw):
    r = max(0.0, min(r, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    pts = [x1 + r, y1, x1 + r, y1, x2 - r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y1 + r,
           x2, y2 - r, x2, y2 - r, x2, y2, x2 - r, y2, x2 - r, y2, x1 + r, y2, x1 + r, y2,
           x1, y2, x1, y2 - r, x1, y2 - r, x1, y1 + r, x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, **kw)


def write(cv, x, y, text, font, color, width=None, anchor="nw", justify="left"):
    """Escreve e devolve (item, altura em px)."""
    kw = dict(text=text, font=font, fill=color, anchor=anchor, justify=justify)
    if width:
        kw["width"] = max(20, int(width))
    item = cv.create_text(x, y, **kw)
    box = cv.bbox(item)
    return item, ((box[3] - box[1]) if box else 0)


def fonts(win):
    """As letras da análise, as negritas e a dos símbolos (refeitas quando o zoom muda)."""
    got = getattr(win, "_xphow_fonts", None)
    if got and got[0] == win.zoom:
        return got[1]
    f = dict(win.f)
    for name, base in (("bold", "text"), ("bold_s", "small")):
        ft = tkfont.Font(win.top, font=win.f[base])
        ft.configure(weight="bold")
        f[name] = ft
    fams = set(tkfont.families(win.top))
    f["sym"] = tkfont.Font(win.top, family="Segoe UI Symbol" if "Segoe UI Symbol" in fams else "Arial",
                           size=win.f["head"].cget("size"))
    win._xphow_fonts = (win.zoom, f)
    return f


def _bullets(cv, f, c, x, y, items, width, z):
    """Itens com marcador e recuo; devolve o y depois do último."""
    for item in items:
        write(cv, x, y, "•", f["small"], c["muted"])
        _i, h = write(cv, x + 12 * z, y, item, f["small"], c["fg"], width=width - 12 * z)
        y += h + 4 * z
    return y


class Board:
    """Um Canvas que desenha `paint(win, cv, largura)` (devolve a altura usada) e se refaz quando a largura ou o zoom
    mudam. Escondido (largura 1), espera: o <Configure> de quando a página aparece desenha."""

    def __init__(self, win, parent, paint):
        self.win, self.paint, self.key = win, paint, None
        self.cv = tk.Canvas(parent, bg=win.c["tile"], highlightthickness=0, bd=0, width=1, height=1)
        self.cv.bind("<Configure>", lambda e: self.redraw())
        if not hasattr(win, "boards"):
            win.boards = []
        win.boards.append(self)

    def redraw(self):
        try:
            w = self.cv.winfo_width()
        except tk.TclError:                  # a janela fechou
            return
        if w < 80:
            return
        w = min(w, int(MAX_W * self.win.dpi * self.win.zoom))
        key = (w, self.win.zoom)
        if key == self.key:
            return
        self.key = key
        self.cv.delete("all")
        h = self.paint(self.win, self.cv, w)
        self.cv.configure(height=max(1, int(round(h))))


# ------------------------------------------------------------------ a conta de cada abate

def paint_chain(win, cv, W):
    """XP do monstro × penalidade de nível × a sua parte × fator de bônus: quatro peças com a origem de cada uma."""
    c, f = win.c, fonts(win)
    z = win.dpi * win.zoom
    dark = _dark(c["tile"])
    chips = [(_("XP do monstro"), _("da tabela do rAthena e da Divine Pride")),
             (_("Penalidade de nível"), _("de 10% a 140%, pela diferença entre o nível do monstro e o seu")),
             (_("A sua parte"), _("pelo seu dano ou pela divisão do grupo (veja abaixo)")),
             (_("Fator de bônus"), _("os bônus, como no quadro abaixo"))]
    padx, pady, opw, r = 10 * z, 7 * z, 24 * z, 6 * z
    made = []
    for title, cap in chips:
        w_in = max(f["bold"].measure(title), min(150 * z, f["small"].measure(cap)))
        w_in = min(w_in, W - 2 * padx)
        t_item, t_h = write(cv, 0, 0, title, f["bold"], c["fg"], width=w_in)
        c_item, c_h = write(cv, 0, 0, cap, f["small"], c["muted"], width=w_in)
        made.append((t_item, c_item, w_in + 2 * padx, t_h, c_h))
    chip_h = max(m[3] + m[4] for m in made) + 2 * pady + 2 * z
    x = y = 0.0
    for i, (t_item, c_item, w, t_h, _c_h) in enumerate(made):
        if i and x + opw + w > W:             # não cabe nesta linha: a conta continua embaixo
            x, y = 0.0, y + chip_h + 8 * z
        if i:
            write(cv, x + opw / 2.0, y + chip_h / 2.0, "×", f["head"], c["muted"], anchor="center")
            x += opw
        last = i == len(made) - 1
        if last:                              # o fator: a peça que o quadro de baixo abre
            box = rrect(cv, x, y, x + w, y + chip_h, r, fill=ui_parts.mix(c["tile"], c["accent"], 0.14),
                        outline=c["accent"], width=max(1, int(round(1.5 * z))))
        else:
            box = rrect(cv, x, y, x + w, y + chip_h, r, fill=ui_parts.mix(c["tile"], c["fg"], 0.08 if dark else 0.06),
                        outline="")
        cv.tag_lower(box)
        cv.coords(t_item, x + padx, y + pady)
        cv.coords(c_item, x + padx, y + pady + t_h + 2 * z)
        x += w
    return y + chip_h + 2 * z


# ------------------------------------------------------------------ como os bônus se combinam

def tape_rows():
    """(operador, cor, o que entra, como combina, o passo do exemplo, o total até ali). O exemplo usa os fatores que
    a XP exata do jogo confirmou (xp.BONUSES: evento 100, VIP 20, Cetro 30, Njord 60, itens 15, manual e Kafra 50)."""
    return [
        (None, HUES[0], _("1 + Evento do servidor + VIP + Cetro do Coração Lunar"), _("somam entre si"),
         dec("1 + 1.00 + 0.20 + 0.30"), dec("2.50")),
        ("×", HUES[1], _("1 + Banquete de Njord + equipamentos, visuais e cartas"),
         _("somam entre si e multiplicam o grupo de cima"), dec("× (1 + 0.60 + 0.15)"), dec("4.375")),
        ("+", HUES[2], _("Manual de combate + Kafra Buff"), _("somam por fora; entre os manuais, vale o maior"),
         dec("+ (0.50 + 0.50)"), dec("5.375")),
        ("×", HUES[3], _("Milagre Solar, Lunar e Estelar"),
         _("dobra tudo; sem ele, o alvo da Oposição rende ×1,5 ou ×2 nos dias dele"), "× 2", dec("10.75")),
        ("×", HUES[4], _("Monster Spotlight"), _("×1,5 ou ×1,2, só nos monstros da lista do evento"), dec("× 1.2"),
         dec("12.9")),
    ]


def _op(cv, x, y, rad, sym, f, c, dark):
    cv.create_oval(x - rad, y - rad, x + rad, y + rad, outline="",
                   fill=ui_parts.mix(c["tile"], c["fg"], 0.14 if dark else 0.10))
    cv.create_text(x, y, text=sym, font=f["head"], fill=c["fg"], anchor="center")


def paint_tape(win, cv, W):
    """Os grupos de bônus em fila, na ordem da conta, com o operador de cada um à esquerda e o exemplo à direita: o
    passo e o total até ali, como numa fita de calculadora. Por último, o fator do exemplo."""
    c, f = win.c, fonts(win)
    z = win.dpi * win.zoom
    dark = _dark(c["tile"])
    rows = tape_rows()
    total = dec("12.9")
    opw, bar, padx, pady, gap, r = 30 * z, 4 * z, 10 * z, 7 * z, 6 * z, 5 * z
    ex_w = max([f["bold"].measure(row[4]) for row in rows] + [f["small"].measure("= " + row[5]) for row in rows]
               + [f["big"].measure(total), f["small"].measure(_("exemplo"))]) + 2 * padx
    ex_w = max(ex_w, 110 * z)
    narrow = W - opw - ex_w - bar - 2 * padx < NARROW_TEXT * z
    x0 = opw
    text_x = x0 + bar + padx
    text_w = (W - text_x - padx) if narrow else (W - ex_w - text_x - padx)
    line = ui_parts.mix(c["tile"], c["fg"], 0.18)
    s_h, r_h = f["bold"].metrics("linespace"), f["small"].metrics("linespace")
    y = 0.0
    if not narrow:
        write(cv, W - padx, y, _("exemplo"), f["small"], c["muted"], anchor="ne")
        y += r_h + 3 * z
    for op, hue, title, how, step, run in rows:
        _t, t_h = write(cv, text_x, y + pady, title, f["bold"], c["fg"], width=text_w)
        _h, h_h = write(cv, text_x, y + pady + t_h + z, how, f["small"], c["muted"], width=text_w)
        inner = t_h + z + h_h
        if narrow:
            _e, e_h = write(cv, text_x, y + pady + inner + 3 * z, "%s   = %s" % (step, run), f["bold_s"], c["fg"],
                            width=text_w)
            h = inner + 3 * z + e_h + 2 * pady
        else:
            h = max(inner, s_h + r_h) + 2 * pady
            top = y + (h - s_h - r_h) / 2.0
            write(cv, W - padx, top, step, f["bold"], c["fg"], anchor="ne")
            write(cv, W - padx, top + s_h, "= " + run, f["small"], c["muted"], anchor="ne")
            cv.create_line(W - ex_w, y + pady, W - ex_w, y + h - pady, fill=line)
        box = rrect(cv, x0, y, W, y + h, r, fill=ui_parts.mix(c["tile"], hue, 0.14 if dark else 0.10), outline="")
        cv.tag_lower(box)
        rrect(cv, x0, y, x0 + bar, y + h, bar / 2.0, fill=hue, outline="")
        if op:
            _op(cv, opw / 2.0 - 2 * z, y + h / 2.0, 10 * z, op, f, c, dark)
        y += h + gap
    # o fator do exemplo
    _t, t_h = write(cv, text_x, y + pady, _("Fator de bônus deste exemplo"), f["bold"], c["fg"], width=text_w)
    _h, h_h = write(cv, text_x, y + pady + t_h + z, _("cada abate rende a XP do monstro × a penalidade × a sua parte "
                                                       "× %s") % total, f["small"], c["muted"], width=text_w)
    inner = t_h + z + h_h
    big_h = f["big"].metrics("linespace")
    if narrow:
        _b, b_h = write(cv, text_x, y + pady + inner + 3 * z, total, f["big"], c["accent"])
        h = inner + 3 * z + b_h + 2 * pady
    else:
        h = max(inner, big_h) + 2 * pady
        write(cv, W - padx, y + h / 2.0, total, f["big"], c["accent"], anchor="e")
    box = rrect(cv, x0, y, W, y + h, r, fill=ui_parts.mix(c["tile"], c["accent"], 0.12), outline=c["accent"],
                width=max(1, int(round(1.5 * z))))
    cv.tag_lower(box)
    _op(cv, opw / 2.0 - 2 * z, y + h / 2.0, 10 * z, "=", f, c, dark)
    return y + h + 2 * z


# ------------------------------------------------------------------ a divisão no grupo

def group_cards():
    k = full(1000)
    return [
        dict(title=_("Dividido individualmente"), sub=_("quem bateu ganha pela parte do dano que deu"),
             segs=[(0.6, (_("você · 60%"), "60%"), full(630), True),
                   (0.4, (_("outro jogador · 40%"), _("outro · 40%")), full(420), False)],
             items=[_("Bônus de atacantes: +5% para cada jogador a mais que bateu no monstro."),
                    _("Exemplo: um monstro de %s XP; você deu 60%% do dano e outro jogador, 40%%. Você ganha %s × "
                      "60%% × 1,05 = %s; o outro, %s.") % (k, k, full(630), full(420)),
                    _("Só divide quem bateu nos últimos segundos antes de o monstro morrer: o monstro que outro "
                      "jogador acertou e largou rende a XP inteira para quem mata.")]),
        dict(title=_("Dividido igualmente"),
             sub=_("a XP é dividida entre os membros que estão no mesmo mapa, mesmo quem não bateu nem se mexeu"),
             segs=[(0.25, (_("você"),), full(400), True)] + [(0.25, (), full(400), False)] * 3,
             items=[_("Bônus do grupo: +20% para cada membro no mapa além do primeiro (até 12)."),
                    _("Exemplo: um membro mata sozinho um monstro de %s XP, com 4 membros no mapa. A XP vira %s × 1,6 "
                      "= %s, e cada um dos 4 ganha %s.") % (k, k, full(1600), full(400)),
                    _("Se alguém de fora do grupo também bateu, só a parte do dano que o grupo deu é dividida.")]),
    ]


def _cards(win, cv, W, draw_one, fill, outline):
    """Dois cartões lado a lado (um embaixo do outro se a largura não der), com a mesma altura lado a lado.
    `draw_one(i, x, y, largura)` desenha o conteúdo e devolve a altura dele; `fill(i)` e `outline(i)` dão as cores
    do fundo e da borda (borda: (cor, espessura) ou None)."""
    z = win.dpi * win.zoom
    two = W >= TWO_COLS * z
    gap, r = 12 * z, 8 * z
    cw = (W - gap) / 2.0 if two else float(W)
    tops, hs, y_next = [], [], 0.0
    for i in range(2):
        x, y = ((i * (cw + gap)), 0.0) if two else (0.0, y_next)
        h = draw_one(i, x, y, cw)
        tops.append((x, y))
        hs.append(h)
        y_next = y + h + gap
    if two:
        hs = [max(hs)] * 2
    for i, ((x, y), h) in enumerate(zip(tops, hs)):
        ol = outline(i)
        box = rrect(cv, x, y, x + cw, y + h, r, fill=fill(i), outline=ol[0] if ol else "",
                    width=ol[1] if ol else 0)
        cv.tag_lower(box)
    return max(y + h for (_x, y), h in zip(tops, hs)) + 2 * z


def paint_group(win, cv, W):
    """As duas divisões do grupo lado a lado, cada uma com a barra de quem fica com quanto no exemplo."""
    c, f = win.c, fonts(win)
    z = win.dpi * win.zoom
    dark = _dark(c["tile"])
    cards = group_cards()
    pad, bar_h = 12 * z, 22 * z
    other = ui_parts.mix(c["tile"], c["fg"], 0.24 if dark else 0.18)
    # lado a lado, as barras ficam na mesma altura: o topo delas é o do cartão de título e legenda mais altos
    two = W >= TWO_COLS * z
    cw0 = ((W - 12 * z) / 2.0 if two else float(W)) - 2 * pad
    heads = []
    for card in cards:
        a, ha = write(cv, 0, 0, card["title"], f["head"], c["fg"], width=cw0)
        b, hb = write(cv, 0, 0, card["sub"], f["small"], c["muted"], width=cw0)
        cv.delete(a, b)
        heads.append(ha + z + hb)
    head_h = max(heads) if two else None

    def one(i, x, y, cw):
        card = cards[i]
        ix, iw = x + pad, cw - 2 * pad
        cy = y + pad
        _t, h = write(cv, ix, cy, card["title"], f["head"], c["fg"], width=iw)
        cy += h + z
        _s, h = write(cv, ix, cy, card["sub"], f["small"], c["muted"], width=iw)
        cy = (y + pad + head_h if head_h is not None else cy + h) + 8 * z
        sx = ix
        for frac, labels, value, mine in card["segs"]:
            sw = iw * frac
            cv.create_rectangle(sx + z, cy, sx + sw - z, cy + bar_h, outline="", fill=c["accent"] if mine else other)
            if labels:                        # o rótulo que couber (o longo, senão o curto, senão cortado)
                room = sw - 10 * z
                label = next((s for s in labels if f["bold_s"].measure(s) <= room), None)
                label = label or ui_parts.fit(f["bold_s"], labels[-1], room)
                write(cv, sx + 6 * z, cy + bar_h / 2.0, label, f["bold_s"], c["tile"] if mine else c["fg"],
                      anchor="w")
            write(cv, sx + sw / 2.0, cy + bar_h + 3 * z, value + " XP", f["bold_s"], c["fg"], anchor="n")
            sx += sw
        cy += bar_h + 3 * z + f["bold_s"].metrics("linespace") + 8 * z
        cy = _bullets(cv, f, c, ix, cy, card["items"], iw, z)
        return cy - 4 * z + pad - y

    line = ui_parts.mix(c["tile"], c["fg"], 0.16)
    return _cards(win, cv, W, one, lambda i: ui_parts.mix(c["tile"], c["fg"], 0.05 if dark else 0.035),
                  lambda i: (line, 1))


# ------------------------------------------------------------------ quando é mais e menos precisa

def accuracy_cards():
    return [
        ("good", "✓", _("Mais precisa"), [
            _("Num mapa já medido: com duas gravações seguidas de 10 minutos ou uma subida de nível inteira na "
              "gravação. Nas gravações de teste, o erro ficou perto de 1% nos trechos com 300 abates ou mais e de 3% "
              "nos de menos de 50."),
            _("Caçando sozinho ou em grupo com \"Dividido individualmente\"."),
            _("Em mapas comuns, com monstros que a tabela conhece."),
            _("Com o evento do servidor marcado certo e os bônus que o replay mostra."),
            _("Em sessões longas, com muitos abates no mesmo mapa.")]),
        ("mid", "⚠", _("Menos precisa"), [
            _("Num mapa ainda sem medida, ou logo depois de o evento do servidor mudar: vale só a lista de bônus."),
            _("Em grupo com \"Dividido igualmente\": a regra ainda não foi conferida com a XP exata do LATAM."),
            _("Com monstros que a tabela não conhece (instâncias novas) ou missões que o programa ainda não aprendeu."),
            _("Com muitos golpes de fora da tela ou de invocações."),
            _("Em gravações curtas, com poucos abates."),
            _("Com bônus que o replay não mostra: eventos sazonais, bônus \"[Durante o Evento]\" dos itens e o Monster "
              "Spotlight fora da lista que o programa traz.")]),
    ]


def paint_accuracy(win, cv, W):
    """Dois cartões: quando a estimativa é mais precisa (verde, ✓) e menos precisa (âmbar, ⚠)."""
    c, f = win.c, fonts(win)
    z = win.dpi * win.zoom
    dark = _dark(c["tile"])
    cards = accuracy_cards()
    pad = 12 * z

    def one(i, x, y, cw):
        key, icon, title, items = cards[i]
        col = c[key]
        ix, iw = x + pad, cw - 2 * pad
        cy = y + pad
        write(cv, ix, cy, icon, f["sym"], col)
        icon_w = f["sym"].measure(icon) + 6 * z
        _t, h = write(cv, ix + icon_w, cy, title, f["head"], col, width=iw - icon_w)
        cy += max(h, f["sym"].metrics("linespace")) + 6 * z
        cy = _bullets(cv, f, c, ix, cy, items, iw, z)
        return cy - 4 * z + pad - y

    width = max(1, int(round(1.5 * z)))
    return _cards(win, cv, W, one, lambda i: ui_parts.mix(c["tile"], c[cards[i][0]], 0.08 if dark else 0.05),
                  lambda i: (c[cards[i][0]], width))


# ------------------------------------------------------------------ a página

def known_items():
    return [
        _("A XP total no começo de cada gravação e em cada subida de nível: exatas, do próprio jogo."),
        _("Quais monstros morreram e quem deu dano em cada um: o replay grava os golpes."),
        _("O nível e a XP de base de cada monstro: as tabelas do rAthena e da Divine Pride."),
        _("A penalidade pela diferença entre o seu nível e o do monstro: a regra do jogo."),
        _("A XP de cada nível: a tabela do jogo, com as diferenças do LATAM conferidas."),
        _("Quando VIP, Cetro do Coração Lunar, Kafra Buff, manuais, Banquete de Njord e Milagre estão ativos, e o bônus "
          "de XP do texto dos itens que você veste: o replay mostra."),
        _("Os monstros do Monster Spotlight: a lista oficial do evento, no período que o programa traz."),
        _("Os alvos da Oposição: o replay mostra a marca quando você a faz, e o programa a guarda para as próximas "
          "gravações."),
        _("A \"Divisão da EXP\" do grupo (Dividido individualmente ou Dividido igualmente): o jogo avisa."),
        _("Quem está no grupo e em que mapa cada membro está: a gravação traz a lista do grupo de quando ela começou, "
          "com o mapa de cada membro e quem está offline, e o jogo manda a lista de novo a cada troca de mapa, entrada "
          "ou saída do jogo. O membro conta mesmo parado: quem só acompanha o grupo, sem bater, entra na divisão."),
        _("Quando você morre e se estava protegido contra perder XP (Seguro Estendido gasto na morte, Seguro de Vida ou "
          "a proteção da conta): o replay mostra. Sem proteção, cada morte tira 5% da XP do nível, e o programa "
          "desconta."),
        _("A EXP de MVP: o jogo manda o valor exato. Ela é uma parte da XP do chefe e vem sem o bônus dos itens; o "
          "resto vem como abate, sem a penalidade de nível."),
        _("A divisão com outro atacante (a parte do dano, +5% por jogador a mais, só entre quem bateu nos últimos "
          "segundos): medida com a XP exata do jogo."),
    ]


def presumed_items():
    return [
        _("O evento do servidor: o replay não mostra. Vale o que você marcar, ou o que o modo Automático deduz da XP "
          "exata."),
        _("A ordem do quadro dos bônus: medida com a XP exata do jogo, mas nem toda combinação de bônus foi vista."),
        _("A divisão igual do grupo (+20% por membro no mapa): a regra da browiki, ainda não conferida com a XP exata "
          "do LATAM."),
        _("A saída de alguém do grupo: nas gravações de farm em grupo ninguém saiu, então o aviso que o jogo manda "
          "nessa hora ainda não foi visto. O programa tira quem saiu da conta e segue a volta para individual que o "
          "jogo faz."),
        _("A sua parte do dano: golpes que o replay não mostra (de fora da tela, de algumas invocações) mudam a parte."),
        _("Monstros novos ou de instância que a tabela não conhece: a XP deles fica de fora (aparece como "
          "desconhecida)."),
        _("A XP das missões: só a das missões que o programa conhece ou já aprendeu."),
        _("O Monster Spotlight fora do período da lista que o programa traz e os eventos que ele não conhece "
          "(sazonais, bônus \"[Durante o Evento]\" dos itens): valem o que você marcar ou a medida do mapa."),
    ]


def calibrate_items():
    return [
        _("O jeito mais rápido: quando a faixa amarela \"Ajude a calibrar\" pedir (ou clicando na linha do nível), "
          "olhe a barra de XP do jogo e digite o % como ela mostra. Cada leitura vira um ponto de XP conhecida e calibra "
          "na hora, sem parar a gravação. Duas ou três leituras, uma a cada 10 minutos, deixam a medida firme."),
        _("Em grupo com \"Dividido igualmente\", os abates dos membros longe de você não aparecem na gravação. Aí "
          "a XP por hora, o nível e o tempo até o próximo vêm das suas leituras da barra e das suas subidas de "
          "nível: a faixa \"Ajude a calibrar\" pede também para quem não vê abate nenhum (o cardeal que só "
          "buffa). O ritmo muda muito de um grupo para outro, por isso ele é medido em cada grupo. Esses "
          "trechos não medem o mapa: a XP a mais pode ser de quem matou longe."),
        _("A melhor forma: grave sessões de 10 minutos e, ao parar uma, comece outra imediatamente (o programa aceita "
          "até 3 minutos entre as duas). Cada gravação seguida dá a XP exata do trecho anterior, e o modo Automático "
          "passa a corrigir a estimativa daquele mapa com essa medida. Trechos de menos de 10 min não contam."),
        _("Uma subida de nível inteira dentro da gravação também é uma medida exata."),
        _("Durante a medida, farme no mesmo mapa e com os mesmos bônus, e repita algumas vezes para ela ficar firme."),
        _("Marque os bônus certos na lista \"Bônus de XP\", principalmente o evento do servidor; quando o evento mudar, "
          "meça de novo."),
    ]


def build(win, sub):
    """Monta a página dentro do caderno `sub` da aba XP e devolve o quadro dela."""
    c = win.c
    how = tk.Frame(sub, bg=c["tile"])
    page = ScrollFrame(how, win, bg="tile").inner
    texts = []

    def para(text, kind="small", color="fg"):
        lbl = win.label(page, text, kind, color, "tile", anchor="w", justify="left", wraplength=700)
        lbl.pack(fill="x", padx=12, pady=(2, 0) if kind == "small" else (14, 4))
        texts.append(lbl)

    def board(paint):
        Board(win, page, paint).cv.pack(fill="x", padx=12, pady=(4, 2))

    def bullets(items):
        for item in items:
            para("•  " + item)

    para(_("Como a XP é estimada: o que sabemos e o que presumimos"), "head")
    para(_("O jogo não grava no replay a XP que você ganha, só a XP total no começo de cada gravação e a cada subida "
           "de nível. Entre esses pontos, o programa soma a XP de cada monstro que você ajudou a matar, pela conta "
           "abaixo. As missões e a EXP de MVP entram por fora."))
    para(_("A conta de cada abate"), "text", "accent")
    board(paint_chain)
    para(_("Como os bônus se combinam"), "text", "accent")
    board(paint_tape)
    para(_("No exemplo: evento do servidor +100%, VIP +20%, Cetro +30%, Banquete de Njord +60%, itens +15%, manual "
           "+50%, Kafra Buff +50%, Milagre e um monstro do Monster Spotlight com +20%. Essa ordem foi medida com a XP "
           "exata do jogo (os fatores 3,375, 4,875, 6,75, 9,75 e 11,75 bateram). As missões têm outra conta: 1 + "
           "evento do servidor + VIP + Cetro + Kafra Buff + manual, tudo somado; Banquete de Njord, itens e Milagre "
           "não entram."), "small", "muted")
    para(_("A sua parte em grupo"), "text", "accent")
    board(paint_group)
    para(_("O jogo avisa qual das duas o grupo escolheu na \"Divisão da EXP\", e o programa segue a escolha a cada "
           "abate. Na divisão igual contam todos os membros do grupo que estão no mesmo mapa que você, mesmo parados: a "
           "gravação traz a lista do grupo com o mapa de cada um."),
         "small", "muted")
    para(_("O que sabemos (vem do jogo ou de tabelas conferidas)"), "text", "accent")
    bullets(known_items())
    para(_("O que presumimos (pode errar)"), "text", "accent")
    bullets(presumed_items())
    para(_("Quando a estimativa é mais e menos precisa"), "text", "accent")
    board(paint_accuracy)
    para(_("Como calibrar (o que deixa a estimativa exata)"), "text", "accent")
    bullets(calibrate_items())
    tk.Frame(page, bg=c["tile"], height=12).pack(fill="x")
    _follow_wrap(win, how, texts, 48, 300)
    return how


def _follow_wrap(win, box, labels, margin, minimum):
    """ui_parts.follow_wrap com teto: os textos quebram na largura da página, até MAX_W (a dos quadros)."""
    state = [0]

    def fit(e):
        if e.widget is not box:
            return
        room = max(minimum, min(e.width - margin, int(MAX_W * win.dpi * win.zoom) - 12))
        if room < state[0] or room - state[0] >= 24:
            state[0] = max(minimum, room - 12)
            for lbl in labels:
                lbl.configure(wraplength=state[0])
    box.bind("<Configure>", fit, add="+")
