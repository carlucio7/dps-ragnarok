# -*- coding: utf-8 -*-
"""A aba Histórico da análise (o usuário, 2026-11-28: "eu gostei bastante da aba histórico para o produção e gostaria
que ela existisse também para sessões de farm e de caça de mvps. Mesmo modelo, alimentação diferente"): três sub-abas,
Farm, Caça de MVPs e Produção (a mesma página da aba Produtividade), cada uma com a lista das sessões salvas, a mais
nova em cima, e o resumo da escolhida embaixo. Os resumos ficam em history.py (farm e caça) e production.History."""
import time
import tkinter as tk
from tkinter import messagebox, ttk

import meter
import ui_parts
import ui_production
from analysis_ui import ScrollFrame, Table
from fmt import dec, dur, full, num, pct_cut
from i18n import _

_when = ui_production._when
_who = ui_production._who


class _Owner:
    """O que a página do Histórico da produção pede de quem a tem (ui_production.HistoryPage): a janela e a
    configuração."""

    def __init__(self, win):
        self.win = win

    def cfg(self):
        return self.win.app.cfg


class HistoryTab:
    def __init__(self, win, nb):
        self.win = win
        tab = tk.Frame(nb, bg=win.c["panel"])
        nb.add(tab, text=_("Histórico"))
        sub = self.sub = ttk.Notebook(tab, style="An.TNotebook")
        sub.pack(fill="both", expand=True, padx=6, pady=6)
        self.farm = Page(win, sub, _("Farm"), "farm_history", FARM_COLS, farm_row, draw_farm,
                         _("Cada gravação de farm (10 abates ou mais com XP) é salva aqui sozinha quando acaba, e também "
                           "quando você abre um replay de farm. Clique numa para ver o resumo; com Ctrl ou Shift, "
                           "escolha várias para ver a soma; clique duplo abre a gravação."),
                         _("Nenhuma sessão de farm salva ainda."), sum_fn=draw_farm_sum)
        self.hunt = Page(win, sub, _("Caça de MVPs"), "hunt_history", HUNT_COLS, hunt_row, draw_hunt,
                         _("Cada caça (do ligar ao desligar o modo Caça de MVPs no widget) é salva aqui. Clique numa "
                           "para ver o resumo; com Ctrl ou Shift, escolha várias para ver a soma."),
                         _("Nenhuma caça salva ainda: ligue a Caça de MVPs no ícone do mapa do widget."),
                         sum_fn=draw_hunt_sum)
        self.prod = ui_production.HistoryPage(_Owner(win), sub)
        sub.tab(2, text=_("Produção"))          # a página da produção se chama "Histórico" na aba Produtividade
        # trocar de sub-aba carrega a lista dela (o usuário, teste63: "A nova aba de histórico não está funcionando para
        # caça e produção"): a janela só refaz sozinha com dados novos do replay, e sem gravação nada chegava a elas
        sub.bind("<<NotebookTabChanged>>", lambda e: self.refresh(force=True))

    def refresh(self, force=False):
        try:
            page = self.sub.index(self.sub.select())
        except tk.TclError:
            page = 0
        (self.farm, self.hunt, self.prod)[page].refresh(force=force)


class Page(ui_production.HistoryTools):
    """Uma lista de resumos e o resumo escolhido (o mesmo modelo do Histórico da produção), com o nome e o grupo
    que o usuário dá a cada sessão (ui_production.HistoryTools)."""

    def __init__(self, win, nb, title, attr, cols, row_fn, draw_fn, hint_text, empty_text, sum_fn=None):
        self.win, self.attr, self.row_fn, self.draw_fn, self.empty = win, attr, row_fn, draw_fn, empty_text
        self.sum_fn = sum_fn          # as sessões escolhidas juntas (Ctrl ou Shift), somadas (teste71)
        self.cmp_kind = "farm" if attr == "farm_history" else "hunt"
        self.multi = []
        c = win.c
        tab = tk.Frame(nb, bg=c["panel"])
        nb.add(tab, text=title)
        bar = tk.Frame(tab, bg=c["panel"])
        bar.pack(fill="x", padx=10, pady=(10, 4))
        ttk.Button(bar, text=_("Excluir"), style="An.TButton", command=self.delete).pack(side="left")
        ttk.Button(bar, text=_("Limpar todos"), style="An.TButton", command=self.clear).pack(side="left", padx=6)
        self.tools(bar)
        # a dica numa linha só dela (2026-12-07: com Comparar grupos e Abrir gravação na barra ela não cabia ao lado)
        hint = win.label(tab, hint_text, "small", "muted", "panel", anchor="w", justify="left")
        hint.pack(fill="x", padx=10, pady=(0, 6))
        ui_parts.follow_wrap(tab, hint, int(24 * win.dpi), 200)
        self.table = Table(tab, win, self.with_tags([(k, _(t), w, a, kind) for k, t, w, a, kind in cols]), height=6,
                           on_select=self.picked, multi=True)
        self.table.pack(fill="x", padx=10)
        self.table.tree.bind("<Button-3>", self.row_popup)
        if self.cmp_kind != "hunt":
            self.table.tree.bind("<Double-Button-1>", self.open_recording)
        body = tk.Frame(tab, bg=c["panel"])
        body.pack(fill="both", expand=True)
        self.scroll = ScrollFrame(body, win)
        self.board = tk.Canvas(self.scroll.inner, bg=c["panel"], highlightthickness=0, bd=0, height=120)
        self.board.pack(fill="x", padx=10, pady=(8, 0))
        self.board.bind("<Configure>", lambda e: self.draw())
        self.rid = None
        self.seen = None

    def store(self):
        return getattr(self.win.app, self.attr, None)

    def refresh(self, force=False):
        st = self.store()
        if st is None:
            return
        if st.version == self.seen and not force:
            return
        self.seen = st.version
        recs = self.shown(st)
        self.table.set_rows([self.tagged(self.row_fn(r), r) for r in recs], key_fn=lambda row: row["id"])
        ids = {r["id"] for r in recs}
        if self.rid not in ids:
            self.rid = recs[0]["id"] if recs else None
        self.multi = [i for i in self.multi if i in ids]
        if len(self.multi) > 1:                # a soma escolhida continua escolhida
            self.table.tree.selection_set(self.multi)
        elif self.rid is not None:
            self.multi = []
            self.table.select(self.rid)
        self.draw()

    def picked(self, row):
        sel = [r["id"] for r in self.table.selected_all()]
        if len(sel) > 1 and self.sum_fn is not None:     # várias com Ctrl ou Shift: a soma delas (teste71)
            if sel != self.multi:
                self.multi = sel
                self.draw()
            return
        was, self.multi = self.multi, []
        if row is not None and row["id"] != self.rid:
            self.rid = row["id"]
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

    def draw(self):
        cv = self.board
        cv.delete("all")
        win, col = self.win, self.win.c
        z = win.dpi * getattr(win, "zoom", 1.0)
        if self.compare_draw(cv, z):          # dois grupos lado a lado (Comparar grupos)
            return
        st = self.store()
        recs = [st.get(i) for i in self.multi if st.get(i) is not None] if st is not None else []
        if len(recs) > 1 and self.sum_fn is not None:
            cv.configure(height=self.sum_fn(self, cv, recs, z) + 12 * z)
            return
        rec = st.get(self.rid) if st is not None and self.rid else None
        if rec is None:
            msg = _("Escolha uma sessão na lista.") if st is not None and st.records else self.empty
            cv.create_text(0, 4 * z, anchor="nw", text=msg, font=win.f["head"], fill=col["muted"])
            cv.configure(height=40 * z)
            return
        h = self.draw_fn(self, cv, rec, z)
        cv.configure(height=h + 12 * z)


def tiles(page, cv, y, z, items):
    """Os quadros de números (como os do Histórico da produção): [(rótulo, valor, cor ou None)]. Devolve o y de baixo."""
    win, col = page.win, page.win.c
    W = max(300, cv.winfo_width())
    gap = 10 * z
    n = max(1, min(len(items), int((W + gap) // (150 * z + gap))))
    tw, th = (W - gap * (n - 1)) / n, 58 * z
    for k, (label, value, color) in enumerate(items):
        r_, c_ = divmod(k, n)
        x0, y0 = c_ * (tw + gap), y + r_ * (th + gap)
        cv.create_rectangle(x0, y0, x0 + tw, y0 + th, fill=col["tile"], outline="")
        cv.create_text(x0 + 10 * z, y0 + 8 * z, anchor="nw", text=label, font=win.f["small"], fill=col["muted"])
        big = len(value) <= 11                 # o texto comprido em letra menor (cabe no quadro)
        vid = cv.create_text(x0 + 10 * z, y0 + (26 if big else 32) * z, anchor="nw", text=value,
                             font=win.f["tile" if big else "text"], fill=color or col["fg"])
        ui_production.ui_parts_fit(cv, vid, value, tw - 16 * z)
    return y + ((len(items) + n - 1) // n) * (th + gap)


def lines(page, cv, y, z, title, rows, right=520):
    """Uma lista simples com título: [(texto da esquerda, texto da direita)]. `right`: onde o texto da direita
    encosta."""
    win, col = page.win, page.win.c
    W = max(300, cv.winfo_width())
    if not rows:
        return y
    cv.create_text(0, y, anchor="nw", text=title, font=win.f["head"], fill=col["fg"])
    y += 24 * z
    for row in rows:
        color = (row[2] if len(row) > 2 else None) or col["fg"]
        cv.create_text(0, y, anchor="nw", text=row[0], font=win.f["text"], fill=color)
        cv.create_text(min(W, right * z), y, anchor="ne", text=row[1], font=win.f["text"], fill=col["muted"])
        y += 20 * z
    return y + 8 * z


def group_lines(page, cv, y, z, recs, text_fn):
    """As sessões de grupos diferentes escolhidas juntas: uma linha por grupo com o que ele rendeu (o usuário,
    2026-12-05: os grupos servem para "comparar diferentes estratégias"). Nada com um grupo só."""
    import production
    rows = [(g or _("Sem grupo"), text_fn(rs)) for g, rs in production.history_groups(recs)]
    return lines(page, cv, y, z, _("Por grupo"), rows, right=680)


# ------------------------------------------------------------------ farm

FARM_COLS = [("when", "Quando", 122, "w", "text"), ("char", "Personagem", 170, "w", "text"),
             ("map", "Mapa", 110, "w", "text"), ("dur", "Duração", 70, "e", "dur"),
             ("xp", "XP", 80, "e", "text"), ("hour", "XP por hora", 90, "e", "text"),
             ("kills", "Abates", 70, "e", "big"), ("deaths", "Mortes", 60, "e", "big")]
SRC_TEXT = {"leituras": "pelas suas leituras", "subidas": "pelas suas subidas de nível",
            "vistos": "só os abates vistos", "medido": "medida",
            "leitura": "pela sua leitura", "auto": "aproximada", "lista": "pela lista", "fixo": "valor fixo"}


def _item_rows(page, items):
    """([(nome, "×n", cor)], quantos ocultos ficaram de fora): os itens pegos como na aba Drops do widget (o usuário,
    teste71: "A lista de drops no histórico não tá completa"): sem os ocultos, os favoritos primeiro, com as cores."""
    app = page.win.app
    try:
        hidden = app.hidden_items()
    except AttributeError:
        hidden = set()
    favs = set(app.cfg.get("drop_favs") or [])
    shown = sorted(((item, name, n) for item, name, n in items if item not in hidden),
                   key=lambda x: (x[0] not in favs, -x[2], x[1] or ""))
    rows = []
    for item, name, n in shown:
        try:
            color = app.item_color(item)
        except Exception:  # noqa: BLE001 - sem a cor, a letra de sempre
            color = None
        rows.append((("★ " if item in favs else "") + (name or meter.item_name(item) or "#%d" % item),
                     "×%s" % full(n), color))
    return rows, len(items) - len(shown)


OLD_NOTE = "Salva por uma versão anterior: só os 6 itens e os 6 monstros mais vistos. Abra o replay de novo para ver tudo."


def _pct_or_num(pct, value):
    if pct is not None:
        return dec("%.2f%%" % pct)
    return num(value) if value is not None else "—"


def farm_row(r):
    return dict(id=r["id"], when=_when(r), char=_who(r), map=r.get("map") or "", dur=r.get("dur"),
                xp=_pct_or_num(r.get("pct"), r.get("xp")), hour=_pct_or_num(r.get("per_hour_pct"), r.get("per_hour")),
                kills=r.get("kills"), deaths=r.get("deaths"))


def draw_farm(page, cv, rec, z):
    win, col = page.win, page.win.c
    y = 4 * z
    cv.create_text(0, y, anchor="nw", text=ui_production.head_text(rec, _("Sessão de farm")), font=win.f["head"],
                   fill=col["fg"])
    y += 28 * z
    src = _(SRC_TEXT.get(rec.get("src") or "", "estimada"))
    lv = rec.get("level")
    lv_end = rec.get("level_end")
    level = ("%d → %d" % (lv, lv_end)) if lv and lv_end and lv_end != lv else ("%d" % lv if lv else "—")
    if rec.get("level_pct") is not None:
        level += " · " + dec("%.1f%%" % min(99.9, pct_cut(rec["level_pct"])))
    y = tiles(page, cv, y, z, [
        (_("XP ganha") + " (" + src + ")", _pct_or_num(rec.get("pct"), rec.get("xp")), col["accent"]),
        (_("XP por hora"), _pct_or_num(rec.get("per_hour_pct"), rec.get("per_hour")), None),
        (_("Abates"), full(rec.get("kills") or 0), None),
        (_("Abates por minuto"), dec("%.1f" % rec["kills_per_min"]) if rec.get("kills_per_min") else "—", None),
        (_("Nível"), level, None),
        (_("Mortes"), full(rec.get("deaths") or 0), col["bad"] if rec.get("deaths") else None),
        (_("MVPs"), full(rec.get("mvps") or 0), None),
        (_("Itens pegos"), full(rec.get("picked") or 0), None)])
    y += 8 * z
    y = lines(page, cv, y, z, _("Monstros"), [(name, _("%s abates") % full(n)) for name, n in rec.get("mobs") or []])
    rows, hidden = _item_rows(page, rec.get("items") or [])
    y = lines(page, cv, y, z, _("Itens que você pegou"), rows)
    notes = []
    if hidden:
        notes.append(_("%d itens ocultos no widget ficam de fora (botão direito no widget › Itens ocultos).") % hidden)
    if not rec.get("v") and len(rec.get("items") or []) >= 6:
        notes.append(_(OLD_NOTE))
    for note in notes:
        cv.create_text(0, y, anchor="nw", text=note, font=win.f["small"], fill=col["muted"])
        y += 20 * z
    if len(rec.get("maps") or []) > 1:
        y = lines(page, cv, y, z, _("Mapas"), [(m, _("%s abates") % full(n)) for m, n in rec["maps"]])
    extra = []
    if (rec.get("party") or 1) > 1:
        extra.append(_("em grupo com a divisão igual (até %d no mapa)") % rec["party"])
    if rec.get("quests"):
        extra.append(_("%d missão(ões) entregue(s)") % rec["quests"])
    if rec.get("file"):
        extra.append(rec["file"])
    if extra:
        cv.create_text(0, y, anchor="nw", text=" · ".join(extra), font=win.f["small"], fill=col["muted"])
        y += 20 * z
    return y


def draw_farm_sum(page, cv, recs, z):
    """As sessões de farm escolhidas juntas (o usuário, teste71: "eu seleciono 3 replays e o histórico mostra
    Hallucigênia 2545 abates em 3 sessões"): os números somados, cada mapa com os abates e em quantas sessões, e os
    monstros e os itens mais vistos."""
    import xp
    win, col = page.win, page.win.c
    y = 4 * z
    n = len(recs)
    ms = sum(r.get("dur") or 0 for r in recs)
    kills = sum(r.get("kills") or 0 for r in recs)
    gained = sum(r.get("xp") or 0 for r in recs)
    chars = sorted({_who(r) for r in recs if _who(r)})
    head = _("%d sessões de farm somadas") % n + " · " + dur(ms) + (" · " + chars[0] if len(chars) == 1 else "")
    cv.create_text(0, y, anchor="nw", text=head, font=win.f["head"], fill=col["fg"])
    y += 28 * z
    minutes, hours = ms / 60000.0, ms / 3600000.0
    y = tiles(page, cv, y, z, [
        (_("Sessões"), full(n), col["accent"]),
        (_("Tempo de farm"), dur(ms), None),
        (_("Abates"), full(kills), None),
        (_("Abates por minuto"), dec("%.1f" % (kills / minutes)) if minutes else "—", None),
        (_("XP ganha"), num(gained) if gained else "—", None),
        (_("XP por hora"), num(gained / hours) if gained and hours else "—", None),
        (_("Mortes"), full(sum(r.get("deaths") or 0 for r in recs)), None),
        (_("MVPs"), full(sum(r.get("mvps") or 0 for r in recs)), None),
        (_("Itens pegos"), full(sum(r.get("picked") or 0 for r in recs)), None)])
    y += 8 * z

    def group_text(rs):
        gms = sum(r.get("dur") or 0 for r in rs)
        gx = sum(r.get("xp") or 0 for r in rs)
        gk = sum(r.get("kills") or 0 for r in rs)
        return " · ".join([ui_production.sessions_text(len(rs)),
                           _("XP por hora %s") % (num(gx / (gms / 3600000.0)) if gx and gms else "—"),
                           _("%s abates por minuto") % (dec("%.1f" % (gk / (gms / 60000.0))) if gms else "—")])
    y = group_lines(page, cv, y, z, recs, group_text)
    per_map, sess = {}, {}
    for r in recs:
        for m, k in r.get("maps") or ([[r["map"], r.get("kills") or 0]] if r.get("map") else []):
            per_map[m] = per_map.get(m, 0) + k
            sess[m] = sess.get(m, 0) + 1
    rows = []
    for m, k in sorted(per_map.items(), key=lambda kv: -kv[1]):
        title = xp.map_title(m) or m
        rows.append((("%s (%s)" % (title, m)) if title != m else m,
                     (_("%s abates em %d sessões") % (full(k), sess[m])) if sess[m] > 1
                     else _("%s abates em 1 sessão") % full(k)))
    y = lines(page, cv, y, z, _("Mapas"), rows)
    mobs, items = {}, {}
    for r in recs:
        for name, k in r.get("mobs") or []:
            mobs[name] = mobs.get(name, 0) + k
        for item, name, k in r.get("items") or []:
            items[item] = (name, items.get(item, (name, 0))[1] + k)
    y = lines(page, cv, y, z, _("Monstros"), [(name, _("%s abates") % full(k)) for name, k in
                                              sorted(mobs.items(), key=lambda kv: -kv[1])])
    rows, hidden = _item_rows(page, [(item, name, k) for item, (name, k) in items.items()])
    y = lines(page, cv, y, z, _("Itens que você pegou"), rows)
    notes = []
    if hidden:
        notes.append(_("%d itens ocultos no widget ficam de fora (botão direito no widget › Itens ocultos).") % hidden)
    if any(not r.get("v") and len(r.get("items") or []) >= 6 for r in recs):
        notes.append(_("Algumas sessões foram salvas por uma versão anterior, só com os 6 itens e os 6 monstros mais "
                       "vistos: abra os replays de novo para ver tudo."))
    for note in notes:
        cv.create_text(0, y, anchor="nw", text=note, font=win.f["small"], fill=col["muted"])
        y += 20 * z
    return y


# ------------------------------------------------------------------ caça de MVPs

HUNT_COLS = [("when", "Quando", 122, "w", "text"), ("char", "Personagem", 160, "w", "text"),
             ("map", "Mapa", 100, "w", "text"), ("mvp", "MVP", 130, "w", "text"), ("dur", "Duração", 70, "e", "dur"),
             ("found", "Achou", 90, "e", "text"), ("teleports", "Teleportes", 80, "e", "big"),
             ("result", "Fim", 140, "w", "text")]


def _result(r):
    st, dead = r.get("status"), r.get("dead")
    if dead:
        tt = dead.get("tomb_time")
        return (_("morto às %02d:%02d") % tuple(tt)) if tt else _("morto")
    return {"live": _("à vista"), "lost": _("sumiu"), "respawn": _("renasceu?")}.get(st, _("procurando"))


def hunt_row(r):
    found = (dur(r["found_after"]) if r.get("found_after") is not None else _("sim")) if r.get("found") else _("não")
    return dict(id=r["id"], when=_when(r), char=_who(r), map=r.get("map") or "", mvp=", ".join(r.get("mvp") or []),
                dur=r.get("dur"), found=found, teleports=r.get("teleports"), result=_result(r))


def draw_hunt(page, cv, rec, z):
    win, col = page.win, page.win.c
    y = 4 * z
    cv.create_text(0, y, anchor="nw", text=ui_production.head_text(rec, _("Caça de MVPs")), font=win.f["head"],
                   fill=col["fg"])
    y += 28 * z
    found = rec.get("found")
    y = tiles(page, cv, y, z, [
        (_("MVP"), ", ".join(rec.get("mvp") or []) or "—", col["accent"]),
        (_("Tempo de caça"), dur(rec.get("dur") or 0), None),
        (_("Achou em"), dur(rec["found_after"]) if found and rec.get("found_after") is not None
         else (_("achou") if found else _("não achou")), col["good"] if found else None),
        (_("Teleportes"), full(rec.get("teleports") or 0), None),
        (_("Espelhos Convexos"), full(rec.get("mirror") or 0), None),
        (_("Vezes na tela"), full(rec.get("sightings") or 0), None),
        (_("Mapa visto"), "%d%%" % round(100 * (rec.get("seen") or 0)), None),
        (_("Fim"), _result(rec), None)])
    dead = rec.get("dead")
    if dead and dead.get("back"):
        a, b = dead["back"]
        cv.create_text(0, y + 6 * z, anchor="nw", font=win.f["text"], fill=col["fg"],
                       text=_("Volta entre %s e %s") % (time.strftime("%H:%M", time.localtime(a)),
                                                       time.strftime("%H:%M", time.localtime(b))))
        y += 26 * z
    if len(rec.get("maps") or []) > 1:
        cv.create_text(0, y + 6 * z, anchor="nw", font=win.f["small"], fill=col["muted"],
                       text=_("Mapas: %s") % ", ".join(rec["maps"]))
        y += 22 * z
    return y


def draw_hunt_sum(page, cv, recs, z):
    """As caças escolhidas juntas (teste71): o tempo, quantas acharam o MVP e em quanto tempo, os teleportes e os
    Espelhos somados, e cada MVP com as caças dele."""
    win, col = page.win, page.win.c
    y = 4 * z
    n = len(recs)
    ms = sum(r.get("dur") or 0 for r in recs)
    found = sum(1 for r in recs if r.get("found"))
    finds = [r["found_after"] for r in recs if r.get("found") and r.get("found_after") is not None]
    cv.create_text(0, y, anchor="nw", text=_("%d caças somadas") % n + " · " + dur(ms), font=win.f["head"],
                   fill=col["fg"])
    y += 28 * z
    y = tiles(page, cv, y, z, [
        (_("Caças"), full(n), col["accent"]),
        (_("Tempo de caça"), dur(ms), None),
        (_("Achou"), _("%d de %d") % (found, n), col["good"] if found else None),
        (_("Tempo médio até achar"), dur(sum(finds) / len(finds)) if finds else "—", None),
        (_("Teleportes"), full(sum(r.get("teleports") or 0 for r in recs)), None),
        (_("Espelhos Convexos"), full(sum(r.get("mirror") or 0 for r in recs)), None),
        (_("Vezes na tela"), full(sum(r.get("sightings") or 0 for r in recs)), None),
        (_("MVP morto"), full(sum(1 for r in recs if r.get("dead"))), None)])

    def group_text(rs):
        got = [r["found_after"] for r in rs if r.get("found") and r.get("found_after") is not None]
        parts = [_("1 caça") if len(rs) == 1 else _("%d caças") % len(rs),
                 _("achou %d") % sum(1 for r in rs if r.get("found"))]
        if got:
            parts.append(_("até achar %s") % dur(sum(got) / len(got)))
        return " · ".join(parts)
    y = group_lines(page, cv, y + 8 * z, z, recs, group_text) - 8 * z
    per = {}
    for r in recs:
        for name in r.get("mvp") or ["?"]:
            d = per.setdefault(name, [0, 0, 0])
            d[0] += 1
            d[1] += 1 if r.get("found") else 0
            d[2] += r.get("dur") or 0
    return lines(page, cv, y + 8 * z, z, _("MVPs"), [(name, _("%d caças · achou %d · %s") % (d[0], d[1], dur(d[2])))
                                                    for name, d in sorted(per.items(), key=lambda kv: -kv[1][0])])
