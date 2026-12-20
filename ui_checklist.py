# -*- coding: utf-8 -*-
"""O checklist de efeitos num chefe, na tela (as contas estão em checklist.py): o cartão no widget, que aparece
quando a luta contra o chefe da lista começa (ou quando quem grava usa a skill do gatilho) e marca cada efeito
enquanto ele está ativo, e a página "Checklist" da aba Cartões, onde se escolhe o gatilho e os efeitos.

O cartão é baixo (o título e uma linha por efeito, em duas colunas quando não cabem), encostado no fim das linhas do
widget: o DPS de cima segue à vista durante a luta. Marcar um efeito anima (o quadrado estoura e uma faixa verde
varre a linha, ANIM_S); perder um efeito pisca em vermelho; com todos marcados a moldura fica verde e pulsa
(DONE_S). Os dois sons (ao marcar e ao completar) são da lista de cada chefe e nascem desligados.

Peso: sem lista nenhuma, nada é olhado. Com lista, a conta de cada passo é a de checklist.state (os monstros novos
e um dicionário por efeito); os quadros extras da animação (FRAME_MS) só correm enquanto ela dura."""
import math
import sys
import time
import tkinter as tk
from tkinter import ttk

import cards
import checklist
import meter
import sounds
from i18n import _
from ui_parts import mix

ROW_H = 21                    # a altura de uma linha do widget (a mesma do dpsmeter)
CARD_BG, CARD_DIM, CARD_WHITE = "#14161c", "#a3a8b5", "#ffffff"
GREEN, RED = "#22c55e", "#ef4444"
ANIM_S = 0.7                  # a animação de marcar (ou de perder) um efeito
DONE_S = 1.6                  # a moldura pulsando quando a lista completa
FRAME_MS = 40                 # um quadro a cada tanto enquanto a animação roda (o laço normal é de 150 ms)
HEAD_H, LINE_H, PAD = 19, 16, 5
TOP_GAP = 4                   # o cartão nunca passa disto do topo do widget
# o exemplo da prévia: um efeito marcado a cada tanto, a lista completa por uns segundos, e de novo
SAMPLE_STEP_S, SAMPLE_HOLD_S = 1.3, 3.0
SAMPLE_BOSS = 20994
NONE = "Sem som"


def _round(x1, y1, x2, y2, r):
    r = max(0.0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    return [x1 + r, y1, x1 + r, y1, x2 - r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y1 + r,
            x2, y2 - r, x2, y2 - r, x2, y2, x2 - r, y2, x2 - r, y2, x1 + r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y2 - r, x1, y1 + r, x1, y1 + r, x1, y1]


# ------------------------------------------------------------------ o widget

def watch(app, c, wall):
    """A cada passo do widget: o checklist da luta de agora (só durante a gravação), os sons e a animação."""
    rows = checklist.lists(app.cfg) if app.cfg.get("checklists") else []
    st = None
    if rows and c is not None and not getattr(c, "finished", False):
        try:
            st = checklist.state(c, rows)
        except Exception:  # noqa: BLE001 - o checklist é um extra
            app.log_error(*sys.exc_info())
    old = getattr(app, "checklist", None)
    if st is None:
        if old is not None:
            app.checklist = None
            app.dirty = True
        return
    same = old is not None and old.get("c") is c and old["key"] == st["key"]
    marks = dict(old["marks"]) if same else {}
    voice = None
    if same:                          # (a primeira leitura da luta não anima nem toca: o que já estava, estava)
        was = {i["id"]: i["on"] for i in old["items"]}
        for it in st["items"]:
            if it["on"] and not was.get(it["id"]):
                marks[it["id"]] = ("on", wall)
                voice = voice or st["tick"]
            elif not it["on"] and was.get(it["id"]):
                marks[it["id"]] = ("off", wall)
    done_at = old.get("done_at") if same else None
    if st["done"] and same and not old["done"]:
        done_at = wall
        voice = st["done_snd"] or voice
    elif not st["done"]:
        done_at = None
    changed = not same or marks != old["marks"] or [(i["on"], i["left"]) for i in st["items"]] != [
        (i["on"], i["left"]) for i in old["items"]]
    st.update(marks=marks, done_at=done_at, closed=bool(same and old.get("closed")), c=c)
    app.checklist = st
    if changed:
        app.dirty = True
    if voice and not st["closed"]:
        try:
            app.play_fx_sound((voice, cards.DEFAULT_TONE))
        except Exception:  # noqa: BLE001
            app.log_error(*sys.exc_info())
    animate(app, wall)


def moving(app, now=None):
    """Há uma marca animando agora?"""
    st = getattr(app, "checklist", None)
    if not st or st.get("closed"):
        return False
    now = time.time() if now is None else now
    return (any(now - w < ANIM_S for _k, w in st["marks"].values())
            or bool(st.get("done_at") and now - st["done_at"] < DONE_S))


def animate(app, now=None):
    """Quadros extras enquanto uma marca anima (como a animação do resumo da sessão)."""
    if getattr(app, "_chk_job", None) is not None or not moving(app, now):
        return

    def frame():
        app._chk_job = None
        if not moving(app):
            app.dirty = True              # o quadro parado vem no laço normal
            return
        try:
            app.draw()
        except Exception:  # noqa: BLE001 - a animação é um extra
            app.log_error(*sys.exc_info())
            return
        app._chk_job = app.root.after(FRAME_MS, frame)
    app._chk_job = app.root.after(FRAME_MS, frame)


def close(app):
    """O ✕ do cartão: some até a próxima luta (outro chefe, ou este de novo)."""
    st = getattr(app, "checklist", None)
    if st:
        st["closed"] = True
        app.dirty = True


def height(app, n):
    """(colunas, linhas por coluna, altura em px) do cartão com `n` efeitos. Cabe nas linhas do widget numa coluna
    ou, se não, em duas; com muitos efeitos e poucas linhas ele sobe por cima das abas (a lista é o que a pessoa
    pediu para ver), até o topo do widget."""
    s = app.s
    free = (app.cfg["rows"] - app.tracker_n) * ROW_H
    room = free * s - 2 * s
    most = (app.rows_y0() + free - 2 - TOP_GAP) * s

    def tall(per):
        return (HEAD_H + per * LINE_H + PAD) * s
    cols = 1 if tall(n) <= room or n < 2 else 2
    per = (n + cols - 1) // cols
    while per > 1 and tall(per) > most:
        per -= 1
    return cols, per, tall(per)


def draw(app):
    """O cartão do checklist, encostado no fim das linhas (acima dos contadores dos efeitos acompanhados)."""
    st = getattr(app, "checklist", None)
    if not st or st.get("closed") or not st["items"]:
        return
    c, s, W = app.canvas, app.s, app.W
    now = time.time()
    items = st["items"]
    n = len(items)
    cols, per, h = height(app, n)
    bottom = (app.rows_y0() + (app.cfg["rows"] - app.tracker_n) * ROW_H - 2) * s
    top = bottom - h
    x0, x1 = 8 * s, W - 8 * s
    done = st["done"]
    k_done = now - st["done_at"] if st.get("done_at") else None
    pulse = abs(math.sin(k_done * math.pi * 2.5)) * (1 - k_done / DONE_S) if k_done is not None and k_done < DONE_S else 0.0
    col = GREEN if done else app.t["accent"]
    c.create_polygon(_round(x0, top, x1, bottom, 8 * s), smooth=True, fill=mix(CARD_BG, GREEN, 0.10 + 0.25 * pulse) if done else CARD_BG,
                     outline=mix(col, CARD_WHITE, 0.6 * pulse), width=max(1, int((2 + 2.5 * pulse) * s)))
    app.hits.append((("checklist", None), (x0, top, x1, bottom)))
    # o título: "Checklist · Betelgeuse", a conta (2/3) e o ✕
    hy = top + (HEAD_H / 2 + 1) * s
    over_x = app.hover == ("checklist_x", None)
    xid = c.create_text(x1 - 8 * s, hy, anchor="e", text="✕", font=app.fonts["small"],
                        fill=CARD_WHITE if over_x else CARD_DIM)
    xb = c.bbox(xid)
    app.hits.append((("checklist_x", None), (xb[0] - 6 * s, xb[1] - 4 * s, xb[2] + 6 * s, xb[3] + 4 * s)))
    count = _("Completo!") if done else "%d/%d" % (st["n"], n)
    cid = c.create_text(xb[0] - 7 * s, hy, anchor="e", text=count, font=app.fonts["num"],
                        fill=mix(GREEN, CARD_WHITE, 0.5 * pulse) if done else CARD_DIM)
    title = "%s · %s" % (_("Checklist"), st["name"])
    tid = c.create_text(x0 + 9 * s, hy, anchor="w", text=title, font=app.fonts["text"], fill=CARD_WHITE)
    app.clip_text(tid, title, c.bbox(cid)[0] - 6 * s)
    # os efeitos
    colw = (x1 - x0 - 2 * PAD * s) / cols
    lh = (LINE_H - 2) * s
    for i, it in enumerate(items[:per * cols]):
        cx0 = x0 + PAD * s + (i // per) * colw
        cx1 = cx0 + colw - (3 * s if cols > 1 and i // per < cols - 1 else 0)
        y = top + HEAD_H * s + (i % per) * LINE_H * s
        mark = st["marks"].get(it["id"])
        k = now - mark[1] if mark else None
        fresh = k is not None and 0 <= k < ANIM_S
        on = it["on"]
        if on:
            c.create_polygon(_round(cx0, y, cx1, y + lh, 4 * s), smooth=True, fill=mix(CARD_BG, GREEN, 0.14), outline="")
            if it["left"] is not None and it["total"]:
                # o tempo que falta do efeito: a parte mais forte da faixa esvazia
                frac = max(0.0, min(1.0, it["left"] / float(it["total"])))
                if frac > 0.02:
                    c.create_polygon(_round(cx0, y, cx0 + max(8 * s, (cx1 - cx0) * frac), y + lh, 4 * s), smooth=True,
                                     fill=mix(CARD_BG, GREEN, 0.30), outline="")
            if fresh and mark[0] == "on":
                # a faixa verde varre a linha da esquerda para a direita e apaga
                u = k / ANIM_S
                w = min(1.0, u / 0.4)
                fade = 1.0 - max(0.0, (u - 0.4) / 0.6)
                c.create_polygon(_round(cx0, y, cx0 + max(8 * s, (cx1 - cx0) * w), y + lh, 4 * s), smooth=True,
                                 fill=mix(CARD_BG, GREEN, 0.30 + 0.60 * fade), outline="")
        elif fresh and mark[0] == "off":
            # o efeito acabou: a linha pisca em vermelho e apaga
            c.create_polygon(_round(cx0, y, cx1, y + lh, 4 * s), smooth=True,
                             fill=mix(CARD_BG, RED, 0.55 * (1.0 - k / ANIM_S)), outline="")
        # o quadrado: vazio, ou verde com o ✓ (que estoura ao marcar)
        b = 9 * s
        grow = 1.0 + (0.7 * math.sin(min(1.0, k / 0.35) * math.pi) if fresh and mark[0] == "on" else 0.0)
        half = b / 2 * grow
        bx, by = cx0 + 5 * s + b / 2, y + lh / 2
        if on:
            c.create_rectangle(bx - half, by - half, bx + half, by + half, fill=GREEN, outline=mix(GREEN, CARD_WHITE, 0.3))
            c.create_line(bx - half * 0.55, by + half * 0.05, bx - half * 0.12, by + half * 0.48,
                          bx + half * 0.6, by - half * 0.5, fill=CARD_BG, width=max(1, int(1.8 * s * grow)),
                          capstyle="round", joinstyle="round")
        else:
            c.create_rectangle(bx - half, by - half, bx + half, by + half, fill="",
                               outline=mix(CARD_BG, RED, 0.9) if fresh else CARD_DIM)
        right = cx1 - 5 * s
        if on and it["left"] is not None:
            rid = c.create_text(right, by, anchor="e", text=cards.time_text(dict(left=it["left"])),
                                font=app.fonts["num"], fill=CARD_WHITE)
            right = c.bbox(rid)[0] - 5 * s
        nid = c.create_text(cx0 + 5 * s + b + 5 * s, by, anchor="w", text=it["name"], font=app.fonts["text"],
                            fill=CARD_WHITE if on else CARD_DIM)
        app.clip_text(nid, it["name"], right)


def sample(names, el, now, boss=None):
    """O estado de exemplo da prévia no instante `el` (s desde que ela começou): um efeito marcado a cada
    SAMPLE_STEP_S, a lista completa por SAMPLE_HOLD_S, e de novo."""
    n = len(names)
    cycle = (n + 1) * SAMPLE_STEP_S + SAMPLE_HOLD_S
    ph = el % cycle
    items, marks = [], {}
    for i, name in enumerate(names):
        at = (i + 1) * SAMPLE_STEP_S
        on = ph >= at
        total = 20000 + 6000 * (i % 3)
        items.append(dict(id=i, name=name, on=on, left=max(0, total - (ph - at) * 1000) if on else None,
                          total=total if on else None, since=None))
        if on:
            marks[i] = ("on", now - (ph - at))
    done = bool(n) and ph >= n * SAMPLE_STEP_S
    return dict(kind="mob", id=SAMPLE_BOSS, aid=0, key=0, left=None,
                name=boss or meter.monster_name(SAMPLE_BOSS) or "Betelgeuse",
                sprite=SAMPLE_BOSS, items=items, n=sum(1 for i in items if i["on"]), done=done, tick=None, done_snd=None,
                marks=marks, done_at=now - (ph - n * SAMPLE_STEP_S) if done else None, closed=False, c=None)


# ------------------------------------------------------------------ a página da aba Cartões

TRIGGERS = (("mob", "Chefe"), ("skill", "Skill usada por você"))
SKILL_ROWS = 400              # a tabela de skills tem ~1.500 nomes: a lista mostra até isto (a busca afina)


def secs_text(secs):
    return "%d s" % secs if secs < 120 else "%d min" % (secs // 60)


# o título da lista da direita: sem gatilho escolhido ela ainda não vale para nada, e diz isso
FX_HEAD = {False: "2. Efeitos cobrados (escolha o gatilho primeiro)", True: "2. Efeitos que o checklist cobra"}


class Page:
    """A página "Checklist" da aba Cartões: o gatilho (um chefe ou uma skill usada por quem grava), os efeitos da
    lista dele, onde olhar, por quanto tempo fica aberto e os sons."""

    def __init__(self, tab, page):
        from analysis_ui import Table
        import ui_parts
        self.tab, self.win = tab, tab.win
        win, c = self.win, self.win.c
        self.kind, self.ident = "mob", None
        self.sig = None
        # (o usuário, 2026-12-20: "esclareça que as opções à esquerda são os gatilhos e à direita o que o checklist
        # cobra. O usuário tem que selecionar primeiro o gatilho")
        note = win.label(page, _("À esquerda fica o gatilho: o chefe, ou a skill sua, que abre o checklist. À direita "
                                 "ficam os efeitos que o checklist cobra. Escolha primeiro o gatilho e depois os "
                                 "efeitos dele. Quando a luta contra o chefe começa, ou quando você usa a skill, o "
                                 "cartão aparece no widget e cada efeito fica marcado enquanto está ativo."),
                         "small", "muted", "tile", anchor="w", justify="left")
        note.pack(fill="x", padx=10, pady=(8, 6))
        ui_parts.follow_wrap(page, note, 24, 200)
        bar = tk.Frame(page, bg=c["tile"])
        bar.pack(fill="x", padx=10)
        win.label(bar, _("Tipo de gatilho:"), color="muted", bg="tile").pack(side="left")
        self.kind_var = tk.StringVar(win.top, "mob")
        for kind, text in TRIGGERS:
            tk.Radiobutton(bar, text=_(text), value=kind, variable=self.kind_var, command=self.kind_changed,
                           bg=c["tile"], fg=c["fg"], selectcolor=c["btn"], activebackground=c["tile"],
                           activeforeground=c["fg"], font=win.f["text"], highlightthickness=0).pack(side="left", padx=(6, 0))
        # embaixo primeiro (pack na ordem inversa): com a janela baixa as listas encolhem e as opções ficam
        each = tk.Frame(page, bg=c["panel"], padx=10, pady=5)
        each.pack(side="bottom", fill="x", padx=10, pady=(4, 8))
        self.title = win.label(each, "", "text", "muted", "panel", anchor="w", justify="left")
        self.title.grid(row=0, column=0, columnspan=6, sticky="ew", pady=(0, 3))
        each.columnconfigure(5, weight=1)
        ui_parts.follow_wrap(each, self.title, 24, 200)
        self.snd_vars, self.snd_boxes, self.play_btns = {}, {}, {}
        for row, (key, label) in enumerate((("tick", _("Som ao marcar:")), ("done", _("Som ao completar:"))), 1):
            win.label(each, label, color="muted", bg="panel").grid(row=row, column=0, sticky="w", padx=(0, 6), pady=1)
            var = self.snd_vars[key] = tk.StringVar(win.top, _(NONE))
            box = ttk.Combobox(each, textvariable=var, state="disabled", width=20, values=[], style="An.TCombobox",
                               font=win.f["text"])
            box.grid(row=row, column=1, sticky="w", padx=(0, 8), pady=1)
            box.bind("<<ComboboxSelected>>", lambda e, k=key: self.sound_selected(k))
            self.snd_boxes[key] = box
            btn = ttk.Button(each, text="▶ " + _("Ouvir"), style="An.TButton", state="disabled",
                             command=lambda k=key: self.play(k))
            btn.grid(row=row, column=2, sticky="w", pady=1)
            self.play_btns[key] = btn
        win.label(each, _("Onde olhar:"), color="muted", bg="panel").grid(row=1, column=3, sticky="w", padx=(14, 6))
        self.where_var = tk.StringVar(win.top, "")
        self.where_box = ttk.Combobox(each, textvariable=self.where_var, state="disabled", width=10,
                                      values=[_(checklist.WHERE_TEXT[w]) for w in checklist.WHERES],
                                      style="An.TCombobox", font=win.f["text"])
        self.where_box.grid(row=1, column=4, sticky="w", pady=1)
        self.where_box.bind("<<ComboboxSelected>>", lambda e: self.where_selected())
        win.label(each, _("Fica aberto por:"), color="muted", bg="panel").grid(row=2, column=3, sticky="w", padx=(14, 6))
        self.secs_var = tk.StringVar(win.top, "")
        self.secs_box = ttk.Combobox(each, textvariable=self.secs_var, state="disabled", width=10,
                                     values=[secs_text(n) for n in checklist.SECS_CHOICES], style="An.TCombobox",
                                     font=win.f["text"])
        self.secs_box.grid(row=2, column=4, sticky="w", pady=1)
        self.secs_box.bind("<<ComboboxSelected>>", lambda e: self.secs_selected())
        last = tk.Frame(each, bg=c["panel"])
        last.grid(row=3, column=0, columnspan=6, sticky="ew", pady=(3, 0))
        self.on_var = tk.BooleanVar(win.top, True)
        self.on_box = tk.Checkbutton(last, text=_("Mostrar este checklist"), variable=self.on_var,
                                     command=self.toggle_on, bg=c["panel"], fg=c["fg"], selectcolor=c["btn"],
                                     activebackground=c["panel"], activeforeground=c["fg"], font=win.f["text"],
                                     highlightthickness=0, state="disabled")
        self.on_box.pack(side="left")
        # só no de skill: o do chefe já dura a luta
        self.keep_var = tk.BooleanVar(win.top, False)
        self.keep_box = tk.Checkbutton(last, text=_("Manter aberto depois de completar"), variable=self.keep_var,
                                       command=self.toggle_keep, bg=c["panel"], fg=c["fg"], selectcolor=c["btn"],
                                       activebackground=c["panel"], activeforeground=c["fg"], font=win.f["text"],
                                       highlightthickness=0, state="disabled")
        self.keep_box.pack(side="left", padx=(14, 0))
        self.remove_btn = ttk.Button(last, text=_("Remover checklist"), style="An.TButton", state="disabled",
                                     command=self.remove)
        self.remove_btn.pack(side="right")
        # o gatilho e os efeitos lado a lado (cada lista com a busca em cima); as listas guardadas embaixo
        mid = tk.Frame(page, bg=c["tile"])
        mid.pack(fill="both", expand=True, padx=8, pady=(6, 2))
        mid.columnconfigure(0, weight=1, uniform="chk")
        mid.columnconfigure(1, weight=1, uniform="chk")
        mid.rowconfigure(1, weight=3)
        mid.rowconfigure(3, weight=2)
        col1 = tk.Frame(mid, bg=c["tile"])
        col1.grid(row=0, column=0, sticky="ew", padx=(2, 6), pady=(0, 2))
        win.label(col1, _("1. Gatilho (o que abre o checklist)"), "head", bg="tile", anchor="w").pack(fill="x",
                                                                                                    pady=(0, 3))
        bar1 = tk.Frame(col1, bg=c["tile"])
        bar1.pack(fill="x")
        win.label(bar1, _("Buscar:"), color="muted", bg="tile").pack(side="left")
        self.trig_q = tk.StringVar(win.top, "")
        ent = tk.Entry(bar1, textvariable=self.trig_q, width=20, font=win.f["text"], **ui_parts.field_look(c))
        ent.pack(side="left", padx=6, ipady=3, fill="x", expand=True)
        win.trace(self.trig_q, lambda *_a: self.fill_triggers())
        f_trig = tk.Frame(mid, bg=c["tile"])
        f_trig.grid(row=1, column=0, sticky="nsew", padx=(0, 4))
        self.t_trig = Table(f_trig, win, [("mark", "", 26, "center", "text"), ("name", _("Chefe"), 210, "w", "text"),
                                          ("level_txt", _("Nível"), 54, "center", "text")], height=4,
                            on_select=self.trigger_selected)
        self.t_trig.pack(fill="both", expand=True)
        col2 = tk.Frame(mid, bg=c["tile"])
        col2.grid(row=0, column=1, sticky="ew", padx=(6, 2), pady=(0, 2))
        self.fx_head = win.label(col2, _(FX_HEAD[False]), "head", "muted", "tile", anchor="w")
        self.fx_head.pack(fill="x", pady=(0, 3))
        bar2 = tk.Frame(col2, bg=c["tile"])
        bar2.pack(fill="x")
        win.label(bar2, _("Efeito:"), color="muted", bg="tile").pack(side="left")
        self.fx_q = tk.StringVar(win.top, "")
        ent2 = tk.Entry(bar2, textvariable=self.fx_q, width=14, font=win.f["text"], **ui_parts.field_look(c))
        ent2.pack(side="left", padx=6, ipady=3, fill="x", expand=True)
        win.trace(self.fx_q, lambda *_a: self.fill_effects())
        self.add_btn = ttk.Button(bar2, text=_("Pôr no checklist"), style="An.TButton", state="disabled",
                                  command=self.toggle_effect)
        self.add_btn.pack(side="right")
        f_fx = tk.Frame(mid, bg=c["tile"])
        f_fx.grid(row=1, column=1, sticky="nsew", padx=(4, 0))
        self.t_fx = Table(f_fx, win, [("mark", "", 26, "center", "text"), ("name", _("Efeito"), 190, "w", "text"),
                                      ("group_txt", _("Tipo"), 110, "w", "text")], height=4,
                          on_select=lambda r: self.effect_selected())
        self.t_fx.pack(fill="both", expand=True)
        self.t_fx.tree.bind("<Double-1>", lambda e: self.toggle_effect())
        self.mine_head = win.label(mid, "", "head", bg="tile", anchor="w")
        self.mine_head.grid(row=2, column=0, columnspan=2, sticky="ew", padx=2, pady=(6, 0))
        f_mine = tk.Frame(mid, bg=c["tile"])
        f_mine.grid(row=3, column=0, columnspan=2, sticky="nsew", pady=(2, 0))
        self.t_mine = Table(f_mine, win, [("name", _("Gatilho"), 170, "w", "text"),
                                          ("fx_txt", _("Efeitos"), 300, "w", "text"),
                                          ("snd_txt", _("Som"), 120, "w", "text")], height=3,
                            on_select=self.mine_selected)
        self.t_mine.pack(fill="both", expand=True)

    # ------------------------------------------------------------ dados

    def cfg(self):
        return self.win.app.cfg

    def current(self):
        """A lista do gatilho escolhido (None sem gatilho ou sem lista)."""
        return checklist.find(self.cfg(), self.kind, self.ident) if self.ident is not None else None

    def name(self, kind=None, ident=None):
        return checklist.trigger_name(kind or self.kind, self.ident if ident is None else ident)

    def sound_values(self):
        used = [r[k] for r in checklist.lists(self.cfg()) for k in checklist.SOUND_KEYS if r[k]]
        return [_(NONE)] + self.tab.sound_names(used)

    def sound_text(self, key):
        if not key:
            return _(NONE)
        return _(sounds.NAMES[key]) if key in sounds.NAMES else sounds.label(key)

    # ------------------------------------------------------------ listas

    def fill_triggers(self):
        have = {r["id"] for r in checklist.lists(self.cfg()) if r["kind"] == self.kind}
        if self.kind == "mob":
            found = checklist.bosses(self.trig_q.get())
        else:
            found = checklist.skills(self.trig_q.get())[:SKILL_ROWS]
        found = [r for r in found if r["id"] in have] + [r for r in found if r["id"] not in have]
        rows = [dict(key=r["id"], id=r["id"], name=r["name"], level_txt="%d" % r["level"] if r.get("level") else "",
                     mark="✓" if r["id"] in have else " ") for r in found]
        self.t_trig.set_title("name", _("Chefe") if self.kind == "mob" else _("Skill"))
        self.t_trig.show(["mark", "name", "level_txt"] if self.kind == "mob" else ["mark", "name"])
        self.t_trig.set_rows(rows, lambda r: r["key"], lambda r: ["good"] if r["mark"].strip() else [])
        if self.ident is not None and self.t_trig.tree.exists(str(self.ident)):
            self.t_trig.select(self.ident)                 # o escolhido fica marcado e à vista
            self.t_trig.tree.see(str(self.ident))

    def fill_effects(self):
        cur = self.current()
        have = set(cur["effects"]) if cur else set()
        q = self.fx_q.get()
        # sem busca: os debuffs (no alvo) ou os buffs de grupo (em você); com busca, qualquer status do catálogo
        where = cur["where"] if cur else checklist.DEFAULT_WHERE[self.kind]
        group = None if q.strip() else ("Debuff no alvo" if where == "target" else "Buff de grupo")
        found = [r for r in cards.search(q, group) if r["kind"] == "status"][:300]
        if group:                                  # ...e os que já estão na lista, mesmo de outro tipo
            ids = {r["id"] for r in found}
            found = [e for e in (cards.entry("status", i) for i in have if i not in ids) if e] + found
        rows = [dict(key=r["id"], id=r["id"], name=r["name"], group_txt=_(r["group"]),
                     mark="✓" if r["id"] in have else " ") for r in found]
        self.t_fx.set_rows(rows, lambda r: r["key"], lambda r: ["good"] if r["mark"].strip() else [])
        self.effect_selected()

    def fill_mine(self):
        rows = []
        for r in checklist.lists(self.cfg()):
            snd = " · ".join(self.sound_text(r[k]) for k in checklist.SOUND_KEYS if r[k]) or _(NONE)
            name = self.name(r["kind"], r["id"])
            rows.append(dict(key="%s:%d" % (r["kind"], r["id"]), kind=r["kind"], id=r["id"],
                             name=name if r["kind"] == "mob" else _("Skill: %s") % name,
                             fx_txt=", ".join(checklist.effect_name(i) for i in r["effects"]) or "—",
                             snd_txt=snd if r["on"] else _("desligado")))
        self.t_mine.set_rows(rows, lambda r: r["key"])
        self.mine_head.configure(text=_("Seus checklists (%d)") % len(rows))

    def fill_each(self):
        cur = self.current()
        picked = self.ident is not None
        self.fx_head.configure(text=_(FX_HEAD[picked]), fg=self.win.c["fg" if picked else "muted"])
        if self.ident is None:
            self.title.configure(text=_("Comece pelo gatilho: escolha um chefe na lista da esquerda.")
                                 if self.kind == "mob" else
                                 _("Comece pelo gatilho: escolha uma skill na lista da esquerda."))
        elif cur and cur["effects"]:
            fx = ", ".join(checklist.effect_name(i) for i in cur["effects"])
            self.title.configure(text=(_("Checklist de %s: %s") if self.kind == "mob" else
                                       _("Ao usar %s: %s")) % (self.name(), fx))
        else:
            self.title.configure(text=_("%s ainda não tem efeitos: escolha na lista da direita.") % self.name())
        state = "readonly" if cur else "disabled"
        values = self.sound_values()
        for k in checklist.SOUND_KEYS:
            self.snd_boxes[k].configure(values=values, state=state)
            self.snd_vars[k].set(self.sound_text(cur[k]) if cur else _(NONE))
            self.play_btns[k].configure(state="normal" if cur and cur[k] else "disabled")
        skill = bool(cur) and cur["kind"] == "skill"
        self.where_var.set(_(checklist.WHERE_TEXT[cur["where"] if cur else checklist.DEFAULT_WHERE[self.kind]]))
        self.where_box.configure(state="readonly" if skill else "disabled")     # no chefe, é sempre no chefe
        self.secs_var.set(secs_text(cur["secs"]) if skill else "")
        self.secs_box.configure(state="readonly" if skill else "disabled")      # o do chefe dura a luta
        self.on_var.set(bool(cur["on"]) if cur else True)
        self.on_box.configure(state="normal" if cur else "disabled")
        self.keep_var.set(bool(cur["keep"]) if skill else False)
        self.keep_box.configure(state="normal" if skill else "disabled")
        self.remove_btn.configure(state="normal" if cur else "disabled")

    def refresh(self):
        """Refaz as listas quando algo mudou (as listas guardadas, os sons da pasta, os nomes do jogo)."""
        cfg = self.cfg()
        sig = (repr(cfg.get("checklists")), cfg.get("sound_folder"), len(cards.catalog()), self.kind, self.ident,
               len(meter.MONSTERS))
        if sig == self.sig:
            return
        self.sig = sig
        self.fill_triggers()
        self.fill_effects()
        self.fill_mine()
        self.fill_each()

    def changed(self):
        self.sig = None
        self.tab.saved()
        self.refresh()
        self.preview()

    # ------------------------------------------------------------ escolhas

    def pick(self, kind, ident):
        self.kind, self.ident = kind, ident
        if self.kind_var.get() != kind:
            self.kind_var.set(kind)
        self.sig = None
        self.refresh()
        self.preview()

    def kind_changed(self):
        kind = self.kind_var.get()
        if kind != self.kind:
            self.trig_q.set("")
            self.pick(kind, None)

    def trigger_selected(self, row):
        if row is not None and row["id"] != self.ident:
            self.pick(self.kind, row["id"])

    def mine_selected(self, row):
        if row is not None and (row["kind"], row["id"]) != (self.kind, self.ident):
            self.pick(row["kind"], row["id"])

    def effect_selected(self):
        row = self.t_fx.selected()
        cur = self.current()
        inside = bool(row and cur and row["id"] in cur["effects"])
        self.add_btn.configure(text=_("Tirar do checklist") if inside else _("Pôr no checklist"),
                               state="normal" if row is not None and self.ident is not None else "disabled")

    def toggle_effect(self):
        row = self.t_fx.selected()
        if row is None or self.ident is None:
            return
        if checklist.toggle(self.cfg(), self.kind, self.ident, row["id"]) is None:
            return                         # a lista está cheia
        cur = self.current()
        if cur is not None and not cur["effects"]:
            checklist.remove(self.cfg(), self.kind, self.ident)        # tirou o último: a lista vazia sai
        self.changed()

    def set(self, key, value):
        if self.ident is not None and checklist.set_field(self.cfg(), self.kind, self.ident, key, value):
            self.changed()
            return True
        return False

    def remove(self):
        if self.ident is not None and checklist.remove(self.cfg(), self.kind, self.ident):
            self.changed()

    def toggle_on(self):
        self.set("on", self.on_var.get())

    def toggle_keep(self):
        self.set("keep", self.keep_var.get())

    def where_selected(self):
        where = next((w for w in checklist.WHERES if _(checklist.WHERE_TEXT[w]) == self.where_var.get()), None)
        if where:
            self.set("where", where)

    def secs_selected(self):
        secs = next((n for n in checklist.SECS_CHOICES if secs_text(n) == self.secs_var.get()), None)
        if secs:
            self.set("secs", secs)

    def sound_selected(self, key):
        cur = self.current()
        if cur is None:
            return
        name = self.snd_vars[key].get()
        if self.tab.is_pick_entry(name):
            # a pasta grande: a escolha é na janela de busca; a caixa volta ao som em uso até lá
            self.snd_vars[key].set(self.sound_text(cur[key]))
            self.win.app.pick_sound(cur[key] or sounds.DEFAULT, lambda snd, k=key: self.sound_picked(k, snd),
                                    parent=self.win.top, tone=cards.DEFAULT_TONE)
            return
        snd = None if name == _(NONE) else self.tab.sound_key(name)
        if self.set(key, snd) and snd:
            self.play(key)

    def sound_picked(self, key, snd):
        if self.set(key, snd):
            self.play(key)

    def play(self, key):
        cur = self.current()
        if cur is not None and cur[key]:
            self.tab.mod().play_sound((cur[key], cards.DEFAULT_TONE), self.cfg().get("tracker_volume", 40))

    def preview(self):
        """A prévia ao lado: o cartão de exemplo com os efeitos da lista escolhida (ou três sugeridos)."""
        cur = self.current()
        names = [checklist.effect_name(i) for i in cur["effects"]] if cur and cur["effects"] else None
        self.tab.show_preview(("checklist", (self.name() if self.ident is not None else None, names)))
