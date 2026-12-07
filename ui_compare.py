# -*- coding: utf-8 -*-
"""Comparar dois grupos do Histórico lado a lado (o usuário, 2026-12-07: "Eu quero poder comparar dois grupos no
histórico. Se for preciso reformule a UI da aba. Adicione os recursos que fazem sentido para comparações").

Cada lista do Histórico (Farm, Caça de MVPs, Produção) monta os seus números aqui: build() devolve os dados da
comparação (seções de linhas "medida | A | B | diferença"), draw() desenha no quadro da aba e text() escreve a mesma
coisa em texto, para copiar. O melhor dos dois só fica em verde quando a diferença passa da sorte: nas taxas de drop
a conta é a do droprate (por mapa, com a mesma proporção de monstros nos dois grupos); na XP e nos abates, a variação
entre as sessões de cada grupo (com uma sessão só em algum deles, a sorte dos abates); nos itens, nas mortes e nos
achados, a sorte de uma contagem."""
import math

import droprate
import meter
from fmt import dec, dur, full, num
from i18n import _

Z = droprate.Z_LUCK
ITEM_ROWS = 40                # itens e monstros listados (os mais vistos)
MOB_ROWS = 12
DROP_MAPS = 2                 # mapas com a taxa de drop comparada (os de mais abates)


def _pct(x):
    return dec("%+.1f%%" % x).replace("-", "−")


def row(label, va, vb, fmt, better=None, z=None, color=None):
    """Uma linha: os dois valores (None = sem valor), como escrever, quem é melhor ("high": o maior; "low": o menor;
    None: só informa) e `z`, a diferença em desvios (None = sem teste)."""
    out = dict(label=label, a=fmt(va) if va is not None else "—", b=fmt(vb) if vb is not None else "—", diff="",
               win=None, sure=None, color=color)
    if better is None or va is None or vb is None or va == vb:
        return out
    win = "a" if (va > vb) == (better == "high") else "b"
    hi, lo = (va, vb) if win == "a" else (vb, va)          # hi: o do melhor
    out["win"] = win
    out["diff"] = ("%s %s" % (win.upper(), _pct(100.0 * (hi - lo) / abs(lo)))) if lo else win.upper()
    if z is not None:
        out["sure"] = abs(z) >= Z
    return out


def welch(xa, xb):
    """A diferença das médias de duas listas em desvios (None com menos de dois valores em alguma)."""
    if len(xa) < 2 or len(xb) < 2:
        return None
    ma, mb = sum(xa) / len(xa), sum(xb) / len(xb)
    va = sum((x - ma) ** 2 for x in xa) / (len(xa) - 1)
    vb = sum((x - mb) ** 2 for x in xb) / (len(xb) - 1)
    se = math.sqrt(va / len(xa) + vb / len(xb))
    if se <= 0:
        return None if ma == mb else math.copysign(99.0, ma - mb)
    return (ma - mb) / se


def poisson(na, ta, nb, tb):
    """Duas contagens (na em ta, nb em tb: horas, tentativas...) comparadas em desvios; None sem nada contado."""
    if ta <= 0 or tb <= 0 or na + nb <= 0:
        return None
    p = (na + nb) / float(ta + tb)
    return (na / float(ta) - nb / float(tb)) / math.sqrt(p * (1.0 / ta + 1.0 / tb))


def share(na, ta, nb, tb):
    """Duas proporções (na de ta, nb de tb) comparadas em desvios; None quando não há o que comparar."""
    if ta <= 0 or tb <= 0:
        return None
    p = (na + nb) / float(ta + tb)
    se = math.sqrt(p * (1.0 - p) * (1.0 / ta + 1.0 / tb))
    return (na / float(ta) - nb / float(tb)) / se if se > 0 else None


def _tot(recs, key):
    return sum(r.get(key) or 0 for r in recs)


def _hours(recs):
    return _tot(recs, "dur") / 3600000.0


def _each(recs, fn):
    return [v for v in (fn(r) for r in recs) if v is not None]


def _rate(v):
    """Um "por hora": uma casa até 100, inteiro acima."""
    return dec("%.1f" % v) if abs(v) < 100 else full(round(v))


def _per_hour(n, hours):
    return "×%s · %s/h" % (full(n), _rate(n / hours)) if hours > 0 else "×%s" % full(n)


def _side(name, recs, noun_fn):
    return dict(name=name, recs=recs, sub="%s · %s" % (noun_fn(len(recs)), dur(_tot(recs, "dur"))))


def _when(r):
    w = r.get("recorded_at") or ()
    return "%02d/%02d %02d:%02d" % (w[2], w[1], w[3], w[4]) if len(w) >= 5 else ""


LEGEND = ("A e B são os dois grupos. Verde: o melhor dos dois, quando a diferença passa da sorte. "
          "≈: a diferença cabe na sorte.")


# ------------------------------------------------------------------ farm

def farm(page, name_a, ra, name_b, rb):
    import ui_production
    import xp
    app = page.win.app
    A, B = _side(name_a, ra, ui_production.sessions_text), _side(name_b, rb, ui_production.sessions_text)
    ha, hb = _hours(ra), _hours(rb)
    xa, xb = _tot(ra, "xp"), _tot(rb, "xp")
    ka, kb = _tot(ra, "kills"), _tot(rb, "kills")

    def per(v, h):
        return v / h if h > 0 and v is not None else None

    def s_xp(r):
        d = r.get("dur") or 0
        return (r["xp"] / (d / 3600000.0)) if d > 0 and r.get("xp") else None

    def s_kpm(r):
        d = r.get("dur") or 0
        return ((r.get("kills") or 0) / (d / 60000.0)) if d > 0 else None

    def s_xpk(r):
        return (r["xp"] / float(r["kills"])) if r.get("xp") and r.get("kills") else None

    def spread(fn, va, vb, floor=True):
        """A variação entre as sessões; com uma sessão só em algum grupo, a sorte dos abates (um piso)."""
        z = welch(_each(ra, fn), _each(rb, fn))
        if z is None and floor and va and vb and ka and kb:
            z = math.log(va / float(vb)) / math.sqrt(1.0 / ka + 1.0 / kb)
        return z

    def who(recs):
        names = sorted({ui_production._who(r) for r in recs if ui_production._who(r) != "—"})
        return (", ".join(names[:2]) + ("…" if len(names) > 2 else "")) or None

    def where(recs):
        per_map = {}
        for r in recs:
            for m, k in r.get("maps") or ([[r["map"], r.get("kills") or 0]] if r.get("map") else []):
                per_map[m] = per_map.get(m, 0) + k
        names = [m for m, _k in sorted(per_map.items(), key=lambda kv: -kv[1])]
        return (", ".join(names[:2]) + ("…" if len(names) > 2 else "")) or None

    def level(recs):
        lo = [r["level"] for r in recs if r.get("level")]
        hi = [r.get("level_end") or r["level"] for r in recs if r.get("level")]
        if not lo:
            return None
        return "%d" % min(lo) if min(lo) == max(hi) else "%d–%d" % (min(lo), max(hi))

    one = lambda v: dec("%.1f" % v)                       # noqa: E731
    xph_a, xph_b = per(xa or None, ha), per(xb or None, hb)
    kpm_a, kpm_b = per(ka, ha * 60.0), per(kb, hb * 60.0)
    for side, recs in ((A, ra), (B, rb)):                  # quem, onde e em que nível cada grupo jogou
        lv = level(recs)
        side["sub"] = " · ".join(x for x in (side["sub"], who(recs), where(recs), (_("nível %s") % lv) if lv else "")
                                 if x)
    rows = [row(_("Sessões"), len(ra), len(rb), full),
            row(_("Tempo de farm"), _tot(ra, "dur"), _tot(rb, "dur"), dur),
            row(_("XP por hora"), xph_a, xph_b, num, "high", spread(s_xp, xph_a, xph_b))]
    if ha and hb and all(r.get("pct") is not None for r in ra + rb):
        pa, pb = _tot(ra, "pct") / ha, _tot(rb, "pct") / hb
        rows.append(row(_("XP por hora (% do nível)"), pa, pb, lambda v: dec("%.2f%%" % v), "high",
                        spread(lambda r: r.get("per_hour_pct"), pa, pb)))
    pick_a, pick_b = _tot(ra, "picked"), _tot(rb, "picked")
    die_a, die_b = _tot(ra, "deaths"), _tot(rb, "deaths")
    rows += [row(_("Abates por minuto"), kpm_a, kpm_b, one, "high", spread(s_kpm, kpm_a, kpm_b)),
             row(_("XP por abate"), xa / float(ka) if xa and ka else None, xb / float(kb) if xb and kb else None, num,
                 "high", spread(s_xpk, None, None, floor=False)),
             row(_("Itens pegos por hora"), per(pick_a, ha), per(pick_b, hb), _rate, "high",
                 poisson(pick_a, ha, pick_b, hb)),
             row(_("Mortes por hora"), per(die_a, ha), per(die_b, hb), lambda v: dec("%.2f" % v), "low",
                 poisson(die_a, ha, die_b, hb)),
             row(_("Abates"), ka, kb, full), row(_("XP ganha"), xa or None, xb or None, num),
             row(_("MVPs"), _tot(ra, "mvps"), _tot(rb, "mvps"), full)]
    sections = [dict(title=_("Resumo"), rows=rows)]
    notes = []
    if min(len(ra), len(rb)) < 2:
        notes.append(_("Com uma sessão só num grupo, a XP e os abates são comparados só pela sorte dos abates; com "
                       "duas ou mais sessões em cada grupo entra a variação entre as sessões."))

    # ---- a taxa de drop por mapa (os resumos de drop das sessões de cada grupo)
    try:
        hidden = app.hidden_items()
    except AttributeError:
        hidden = set()
    favs = set(app.cfg.get("drop_favs") or [])

    known = {item: name for r in ra + rb for item, name, _n in r.get("items") or [] if name}

    def item_name(item, name=None):
        return ("★ " if item in favs else "") + (name or known.get(item) or meter.item_name(item) or "#%d" % item)

    def item_color(item):
        try:
            return app.item_color(item)
        except Exception:  # noqa: BLE001 - sem a cor, a letra de sempre
            return None

    store = getattr(app, "drop_history", None)
    drecs = list(store.records) if store is not None else []
    keys_a, keys_b = {r.get("key") for r in ra}, {r.get("key") for r in rb}
    da = [d for d in drecs if d.get("rec") in keys_a]
    db = [d for d in drecs if d.get("rec") in keys_b]
    common = {}
    for m in {d.get("map") for d in da} & {d.get("map") for d in db}:
        pa, pb = droprate.pool([d for d in da if d.get("map") == m]), droprate.pool([d for d in db if d.get("map") == m])
        common[m] = (pa, pb)
    for m, (pa, pb) in sorted(common.items(), key=lambda kv: -min(kv[1][0]["kills"], kv[1][1]["kills"]))[:DROP_MAPS]:
        title = xp.map_title(m) or m
        title = "%s (%s)" % (title, m) if title != m else m
        if min(pa["kills"], pb["kills"]) < droprate.MIN_KILLS:
            notes.append(_("Taxa de drop em %s: ainda sem informações (A com %s abates e B com %s; a comparação "
                           "começa com %s em cada grupo).") % (title, full(pa["kills"]), full(pb["kills"]),
                                                               full(droprate.MIN_KILLS)))
            continue
        drows = []
        for item in set(droprate.items_of(pa)) | set(droprate.items_of(pb)):
            if item in hidden:
                continue
            v = droprate.versus(pa, pb, item, mix="both")
            if v is None:
                continue
            fa, fb = droprate.falls_of(pa, item), droprate.falls_of(pb, item)
            r = row(item_name(item), v["a"], v["b"], lambda x: dec(droprate.pct(x)), "high", v["z"], item_color(item))
            r["a"] = "%s · %s" % (r["a"], _("%s em %s") % (droprate.count(fa), full(pa["kills"])))
            r["b"] = "%s · %s" % (r["b"], _("%s em %s") % (droprate.count(fb), full(pb["kills"])))
            drows.append((item not in favs, -(fa + fb), r["label"], r))
        if drows:
            sections.append(dict(title=_("Taxa de drop em %s") % title, rows=[x[3] for x in sorted(drows)[:ITEM_ROWS]],
                                 notes=[_("Itens caídos ÷ abates no mapa, com a mesma proporção de monstros nos dois "
                                          "grupos.")]))
    got_a, got_b = len({d.get("rec") for d in da}), len({d.get("rec") for d in db})
    if (da or db) and (got_a < len(ra) or got_b < len(rb)):
        notes.append(_("Taxa de drop: A com os dados de %d de %d sessões e B com %d de %d (das outras a gravação não "
                       "está mais na pasta).") % (got_a, len(ra), got_b, len(rb)))
    elif not da and not db:
        notes.append(_("Taxa de drop: nenhuma destas sessões tem os dados de drop guardados (a gravação não está mais "
                       "na pasta)."))

    # ---- os itens pegos e os monstros, por hora
    def items(recs):
        out = {}
        for r in recs:
            for item, name, n in r.get("items") or []:
                out[item] = (name, out.get(item, (name, 0))[1] + n)
        return out
    ia, ib = items(ra), items(rb)
    irows = []
    for item in set(ia) | set(ib):
        if item in hidden:
            continue
        na, nb = ia.get(item, ("", 0))[1], ib.get(item, ("", 0))[1]
        r = row(item_name(item, (ia.get(item) or ib.get(item))[0]), per(na, ha), per(nb, hb), _rate, "high",
                poisson(na, ha, nb, hb), item_color(item))
        r["a"], r["b"] = _per_hour(na, ha), _per_hour(nb, hb)
        irows.append((item not in favs, -max(na, nb), r["label"], r))
    if irows:
        sections.append(dict(title=_("Itens que você pegou"), rows=[x[3] for x in sorted(irows)[:ITEM_ROWS]]))

    def mobs(recs):
        out = {}
        for r in recs:
            for name, k in r.get("mobs") or []:
                out[name] = out.get(name, 0) + k
        return out
    ma, mb = mobs(ra), mobs(rb)
    mrows = []
    for name in set(ma) | set(mb):
        na, nb = ma.get(name, 0), mb.get(name, 0)
        r = row(name, na, nb, full)
        r["a"] = "%s · %d%%" % (_per_hour(na, ha), round(100.0 * na / ka)) if ka else _per_hour(na, ha)
        r["b"] = "%s · %d%%" % (_per_hour(nb, hb), round(100.0 * nb / kb)) if kb else _per_hour(nb, hb)
        mrows.append((-max(na, nb), name, r))
    if mrows:
        sections.append(dict(title=_("Monstros"), rows=[x[2] for x in sorted(mrows)[:MOB_ROWS]],
                             notes=[_("Abates, por hora e a parte de cada monstro nos abates do grupo.")]))
    chart = None
    if len(ra) + len(rb) >= 3:
        def bars(recs):
            rs = sorted(recs, key=lambda r: r.get("recorded_at") or [])
            return [(_when(r), s_xp(r)) for r in rs if s_xp(r) is not None]
        chart = dict(title=_("XP por hora de cada sessão"), a=bars(ra), b=bars(rb), fmt=num)
        if not (chart["a"] and chart["b"]):
            chart = None
    return dict(title=_("Comparação de farm"), a=A, b=B, sections=sections, chart=chart, notes=notes)


# ------------------------------------------------------------------ caça de MVPs

def hunt(page, name_a, ra, name_b, rb):
    def noun(n):
        return _("1 caça") if n == 1 else _("%d caças") % n
    A, B = _side(name_a, ra, noun), _side(name_b, rb, noun)

    def finds(recs):
        return [r["found_after"] for r in recs if r.get("found") and r.get("found_after") is not None]

    def count(recs, key):
        return sum(1 for r in recs if r.get(key))
    na, nb = len(ra), len(rb)
    fa, fb = count(ra, "found"), count(rb, "found")
    ta, tb = finds(ra), finds(rb)
    ka, kb = count(ra, "dead"), count(rb, "dead")

    def of(k, n):
        return lambda v: "%s · %d%%" % (_("%d de %d") % (k, n), round(100 * v))
    rows = [row(_("Caças"), na, nb, full), row(_("Tempo de caça"), _tot(ra, "dur"), _tot(rb, "dur"), dur)]
    r = row(_("Achou o MVP"), fa / float(na) if na else None, fb / float(nb) if nb else None, str, "high",
            share(fa, na, fb, nb))
    r["a"], r["b"] = of(fa, na)(fa / float(na or 1)), of(fb, nb)(fb / float(nb or 1))
    rows.append(r)
    rows.append(row(_("Tempo médio até achar"), sum(ta) / len(ta) if ta else None, sum(tb) / len(tb) if tb else None,
                    dur, "low", welch(ta, tb)))
    rows.append(row(_("Tempo de caça por MVP achado"), _tot(ra, "dur") / float(fa) if fa else None,
                    _tot(rb, "dur") / float(fb) if fb else None, dur, "low"))
    r = row(_("MVP morto"), ka / float(na) if na else None, kb / float(nb) if nb else None, str, "high",
            share(ka, na, kb, nb))
    r["a"], r["b"] = of(ka, na)(ka / float(na or 1)), of(kb, nb)(kb / float(nb or 1))
    rows.append(r)
    one = lambda v: dec("%.1f" % v)                       # noqa: E731
    rows += [row(_("Teleportes por caça"), _tot(ra, "teleports") / float(na) if na else None,
                 _tot(rb, "teleports") / float(nb) if nb else None, one),
             row(_("Espelhos Convexos por caça"), _tot(ra, "mirror") / float(na) if na else None,
                 _tot(rb, "mirror") / float(nb) if nb else None, one),
             row(_("Vezes na tela por caça"), _tot(ra, "sightings") / float(na) if na else None,
                 _tot(rb, "sightings") / float(nb) if nb else None, one)]
    sections = [dict(title=_("Resumo"), rows=rows)]
    per = {}
    for side, recs in (("a", ra), ("b", rb)):
        for r in recs:
            for name in r.get("mvp") or ["?"]:
                d = per.setdefault(name, dict(a=[0, 0], b=[0, 0]))
                d[side][0] += 1
                d[side][1] += 1 if r.get("found") else 0
    mrows = []
    for name, d in sorted(per.items(), key=lambda kv: -(kv[1]["a"][0] + kv[1]["b"][0])):
        r = row(name, None, None, str)
        r["a"] = _("%d caças · achou %d") % tuple(d["a"]) if d["a"][0] else "—"
        r["b"] = _("%d caças · achou %d") % tuple(d["b"]) if d["b"][0] else "—"
        mrows.append(r)
    if len(mrows) > 1:
        sections.append(dict(title=_("MVPs"), rows=mrows[:MOB_ROWS]))
    return dict(title=_("Comparação de caças"), a=A, b=B, sections=sections, chart=None, notes=[])


# ------------------------------------------------------------------ produção

def prod(page, name_a, ra, name_b, rb):
    import ui_production
    A, B = _side(name_a, ra, ui_production.sessions_text), _side(name_b, rb, ui_production.sessions_text)
    money = page.money

    def stats(recs):
        gains = [(money(r)[0], r.get("dur") or 0, money(r)[3]) for r in recs]
        priced = [g for g in gains if g[0] is not None]
        on_min = sum((r.get("units") or 0) / float(r["avg_on"]) for r in recs if r.get("avg_on"))
        ms = sum(g[1] for g in priced)
        return dict(units=_tot(recs, "units"), on_min=on_min, profit=sum(g[0] for g in priced) if priced else None,
                    hour=(sum(g[0] for g in priced) / (ms / 3600000.0)) if priced and ms else None,
                    hours=[g[2] for g in priced if g[2] is not None],
                    rates=[r["avg_on"] for r in recs if r.get("avg_on")], spent=_tot(recs, "spent"))
    sa, sb = stats(ra), stats(rb)
    zeny = lambda v: num(v) + " z"                         # noqa: E731
    rows = [row(_("Sessões"), len(ra), len(rb), full), row(_("Tempo"), _tot(ra, "dur"), _tot(rb, "dur"), dur),
            row(_("Criados"), sa["units"], sb["units"], full),
            row(_("Por minuto em produção"), sa["units"] / sa["on_min"] if sa["on_min"] else None,
                sb["units"] / sb["on_min"] if sb["on_min"] else None, lambda v: full(round(v)), "high",
                welch(sa["rates"], sb["rates"])),
            row(_("Lucro por hora"), sa["hour"], sb["hour"], zeny, "high", welch(sa["hours"], sb["hours"])),
            row(_("Lucro estimado"), sa["profit"], sb["profit"], zeny),
            row(_("Gasto na loja"), sa["spent"], sb["spent"], zeny)]
    sections = [dict(title=_("Resumo"), rows=rows)]
    ha, hb = _hours(ra), _hours(rb)

    def items(recs):
        out = {}
        for r in recs:
            for it in r.get("items") or []:
                name = it.get("short") or meter.item_name(it["id"])
                out[it["id"]] = (name, out.get(it["id"], (name, 0))[1] + (it.get("total") or 0))
        return out
    ia, ib = items(ra), items(rb)
    irows = []
    for item in set(ia) | set(ib):
        na, nb = ia.get(item, ("", 0))[1], ib.get(item, ("", 0))[1]
        r = row((ia.get(item) or ib.get(item))[0], na, nb, full)
        r["a"], r["b"] = (_per_hour(na, ha) if na else "—"), (_per_hour(nb, hb) if nb else "—")
        irows.append((-max(na, nb), r["label"], r))
    if irows:
        sections.append(dict(title=_("Produtos"), rows=[x[2] for x in sorted(irows)[:ITEM_ROWS]]))
    notes = []
    if min(len(ra), len(rb)) < 2:
        notes.append(_("Com uma sessão só num grupo não dá para separar a diferença da variação entre as sessões: os "
                       "números aparecem sem o verde."))
    return dict(title=_("Comparação de produção"), a=A, b=B, sections=sections, chart=None, notes=notes)


BUILD = dict(farm=farm, hunt=hunt, prod=prod)


def build(kind, page, name_a, recs_a, name_b, recs_b):
    return BUILD[kind](page, name_a, recs_a, name_b, recs_b)


# ------------------------------------------------------------------ a tela e o texto

def colors(col):
    """A cor de cada grupo no quadro (A, B)."""
    return dict(a=col["accent"], b=col["mid"])


def draw(page, cv, data, z):
    """Desenha a comparação no quadro da aba. Devolve o y de baixo."""
    import ui_production
    win, col = page.win, page.win.c
    f = win.f
    W = min(max(300, cv.winfo_width()), 1040 * z)
    side_color = colors(col)
    y = 4 * z
    cv.create_text(0, y, anchor="nw", text=data["title"], font=f["head"], fill=col["fg"])
    y += 28 * z
    for side in ("a", "b"):
        d = data[side]
        cv.create_rectangle(0, y + 3 * z, 12 * z, y + 15 * z, fill=side_color[side], outline="")
        t = cv.create_text(18 * z, y, anchor="nw", text="%s · %s" % (side.upper(), d["name"]), font=f["head"],
                           fill=col["fg"])
        ui_production.ui_parts_fit(cv, t, "%s · %s" % (side.upper(), d["name"]), W * 0.6)
        box = cv.bbox(t)
        cv.create_text((box[2] if box else 18 * z) + 10 * z, y + 2 * z, anchor="nw", text=d["sub"], font=f["small"],
                       fill=col["muted"])
        y += 22 * z
    t = cv.create_text(0, y + 2 * z, anchor="nw", text=_(LEGEND), font=f["small"], fill=col["muted"], width=W)
    box = cv.bbox(t)
    y = (box[3] if box else y + 18 * z) + 10 * z
    xa, xb, xd = W * 0.58, W * 0.82, W
    for sec in data["sections"]:
        cv.create_text(0, y, anchor="nw", text=sec["title"], font=f["head"], fill=col["fg"])
        for x, side in ((xa, "a"), (xb, "b")):
            cv.create_rectangle(x - 22 * z, y + 5 * z, x - 14 * z, y + 13 * z, fill=side_color[side], outline="")
            cv.create_text(x, y + 2 * z, anchor="ne", text=side.upper(), font=f["small"], fill=col["muted"])
        cv.create_text(xd, y + 2 * z, anchor="ne", text=_("Diferença"), font=f["small"], fill=col["muted"])
        y += 24 * z
        for k, r in enumerate(sec["rows"]):
            if k % 2 == 0:
                cv.create_rectangle(-4 * z, y - 2 * z, W + 4 * z, y + 18 * z, fill=col["row_alt"], outline="")
            sure = r["sure"] is True
            ta = cv.create_text(xa, y, anchor="ne", text=r["a"], font=f["text"],
                                fill=col["good"] if sure and r["win"] == "a" else col["fg"])
            cv.create_text(xb, y, anchor="ne", text=r["b"], font=f["text"],
                           fill=col["good"] if sure and r["win"] == "b" else col["fg"])
            diff = ("≈ " + r["diff"]) if r["sure"] is False else r["diff"]
            cv.create_text(xd, y, anchor="ne", text=diff, font=f["text"], fill=col["good"] if sure else col["muted"])
            t = cv.create_text(0, y, anchor="nw", text=r["label"], font=f["text"], fill=r["color"] or col["fg"])
            box = cv.bbox(ta)
            ui_production.ui_parts_fit(cv, t, r["label"], max(60 * z, (box[0] if box else xa) - 12 * z))
            y += 20 * z
        for note in sec.get("notes") or ():
            t = cv.create_text(0, y + 2 * z, anchor="nw", text=note, font=f["small"], fill=col["muted"], width=W)
            box = cv.bbox(t)
            y = (box[3] if box else y + 18 * z)
        y += 12 * z
    ch = data.get("chart")
    if ch:
        cv.create_text(0, y, anchor="nw", text=ch["title"], font=f["head"], fill=col["fg"])
        y += 26 * z
        top = max([v for _w, v in ch["a"] + ch["b"]] + [1e-9])
        H = 46 * z
        for side in ("a", "b"):
            vals = ch[side]
            bw = min(18 * z, max(3 * z, (W - 190 * z) / max(1, len(vals)) - 3 * z))
            x = 0
            for _when_text, v in vals:
                cv.create_rectangle(x, y + H - max(1, H * v / top), x + bw, y + H, fill=side_color[side], outline="")
                x += bw + 3 * z
            mean = sum(v for _w, v in vals) / len(vals)
            ym = y + H - H * mean / top
            cv.create_line(0, ym, x + 6 * z, ym, fill=col["fg"], dash=(3, 3))
            lo, hi = min(v for _w, v in vals), max(v for _w, v in vals)
            text = "%s · %s" % (side.upper(), _("média %s") % ch["fmt"](mean))
            if len(vals) > 1:
                text += " · " + _("de %s a %s") % (ch["fmt"](lo), ch["fmt"](hi))
            cv.create_text(x + 12 * z, y + H / 2, anchor="w", text=text, font=f["small"], fill=col["muted"])
            y += H + 10 * z
        y += 6 * z
    for note in data.get("notes") or ():
        t = cv.create_text(0, y, anchor="nw", text=note, font=f["small"], fill=col["muted"], width=W)
        box = cv.bbox(t)
        y = (box[3] if box else y + 18 * z) + 4 * z
    return y


def text(data):
    """A comparação em texto (para colar numa conversa)."""
    out = [data["title"]]
    for side in ("a", "b"):
        out.append("%s = %s (%s)" % (side.upper(), data[side]["name"], data[side]["sub"]))
    for sec in data["sections"]:
        out += ["", sec["title"]]
        for r in sec["rows"]:
            diff = ("≈ " + r["diff"]) if r["sure"] is False else r["diff"]
            out.append("%s: A %s · B %s%s" % (r["label"], r["a"], r["b"], ("  (%s)" % diff) if diff else ""))
    ch = data.get("chart")
    if ch:
        out += ["", ch["title"]]
        for side in ("a", "b"):
            out.append("%s: %s" % (side.upper(), ", ".join(ch["fmt"](v) for _w, v in ch[side])))
    return "\n".join(out) + "\n"
