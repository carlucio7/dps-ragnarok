# -*- coding: utf-8 -*-
"""O cartão do fim da luta contra chefe: o que mostrar e em que ordem.

O usuário, 2026-12-16: "revise os cartões que aparecem após derrotar algum chefe. Hoje derrotei a Bijou com meu
inquisidor e a matei com 1 hit. O cartão verde após mata-la mostrava uma "falta" do dedo duro informando que faltou
estigma no alvo. Isso não tem nada a ver e há informações muito mais relevantes para serem mostradas ao final."

Então o cartão conta a luta: o seu dano e a sua parte, o maior golpe, o MVP e o prêmio, o que caiu e as mortes. Do Dedo
Duro só entram os erros graves (até GRAVE_MAX); o resto é uma linha com a contagem. Sozinho ou numa luta rápida, sem
erro grave, o Dedo Duro não aparece.

build(c, key, r) lê a gravação e o resultado de dedoduro.analyze; lines(d) faz o título e as linhas. O desenho fica no
widget (dpsmeter.draw_summary_card) e na aba Cartões (ui_cards)."""
import collections

import meter
from dedoduro import DPS_SHARE
from fmt import dec, dur, num
from i18n import _

WHITE, DIM = "#ffffff", "#a3a8b5"
GREEN, GOLD, RED, AMBER = "#4ade80", "#fbbf24", "#fca5a5", "#fcd34d"
GRAVE_MAX = 2                 # tipos de erro grave mostrados no cartão (a lista inteira está na aba Dedo Duro)
WHO_MAX = 2                   # nomes em cada um
DROPS_MAX = 3
NEAR_MS = 2500                # o aviso de MVP, o prêmio e os itens chegam até isso depois da morte
SECS_MS = 60000               # luta mais curta que isso: o tempo sai em segundos, com um decimal


def took(ms):
    """9,8 s ou 02:34."""
    return dec("%.1f s" % (max(100, ms) / 1000.0)) if ms < SECS_MS else dur(ms)


def build(c, key, r):
    """Os dados do cartão, ou None quando nem quem grava nem o grupo bateram no chefe (o MVP de outro grupo)."""
    if not r or not any(p["dmg"] for p in r["party"]):
        return None
    rows = sorted((p for p in r["party"] + r["others"] if p["dmg"]), key=lambda p: -p["dmg"])
    mine = next((i for i, p in enumerate(rows) if p.get("me")), None)
    hits = [h for h in c.hits if h.out and h.dst == key and h.dmg > 0 and r["start"] <= h.t <= r["end"]]
    best = max((h for h in hits if h.src == c.me), key=lambda h: h.dmg, default=None)
    end = r["end"]
    near = lambda t: -500 <= t - end <= NEAR_MS                                        # noqa: E731
    mvp = next((a for t, a in c.mvp_log if near(t)), None) if r["killed"] and c.is_mvp(key) else None
    e = c.entities.get(key)
    drops = []
    for d in c.drops if r["killed"] else ():
        who = d.get("mob_ent")
        if d["fell"] and near(d["t"]) and who is not None and e is not None and who.job == e.job:
            drops.append((d["item"], d["count"]))
    bad = [a for a in r["alerts"] if a["sev"] >= 1]
    grave = collections.OrderedDict()           # o mesmo erro de várias pessoas sai numa linha só
    for a in bad:
        if a["sev"] == 2:
            grave.setdefault(a["what"], []).append(a["who"])
    shown = list(grave.items())[:GRAVE_MAX]
    dead = {bool(p["me"]): 0 for p in r["party"]}
    for p in r["party"]:
        dead[bool(p["me"])] += p.get("deaths") or 0
    return dict(
        key=key, name=c.name_of(key), killed=r["killed"], ms=r["fight_ms"], one=len(hits) == 1,
        dmg=rows[mine]["dmg"] if mine is not None else 0, share=rows[mine]["share"] if mine is not None else None,
        rank=mine + 1 if mine is not None else None, players=len(rows), total=r["total"],
        best=(best.dmg, meter.skill_name(best.skill)) if best is not None else None,
        mvp=c.name_of(mvp) if mvp is not None else None, mvp_me=mvp is not None and mvp == c.me,
        mvp_exp=sum(v for t, v in getattr(c, "mvp_exp", ()) if near(t)) if r["killed"] else 0,
        prizes=[i for t, i in c.mvp_items if near(t)] if r["killed"] else [], drops=drops,
        my_deaths=dead.get(True, 0), deaths=sum(dead.values()), party=len(r["party"]),
        quick=bool(r.get("quick")),
        alerts=[(what, ", ".join(who[:WHO_MAX]) + (_(" e mais %d") % (len(who) - WHO_MAX) if len(who) > WHO_MAX else ""))
                for what, who in shown],
        more=len(bad) - sum(len(who) for _w, who in shown))


def _items(pairs):
    """'Elunium, Oridecon ×2 e mais 3'."""
    seen = {}
    for item, n in pairs:
        seen[item] = seen.get(item, 0) + n
    txt = ", ".join(meter.item_name(i) + (" ×%d" % n if n > 1 else "") for i, n in list(seen.items())[:DROPS_MAX])
    more = len(seen) - DROPS_MAX
    return txt + (_(" e mais %d") % more if more > 0 else "")


def lines(d):
    """(título, [(texto, cor)]) do cartão, do mais importante para o menos (o cartão mostra as que couberem)."""
    if not d["killed"]:
        title = _("%s: não morreu") % d["name"]
    elif d["one"]:
        title = _("%s: derrotado com 1 golpe") % d["name"]
    else:
        title = _("%s: derrotado em %s") % (d["name"], took(d["ms"]))
    out = []
    alone = d["players"] == 1 and d["dmg"] > 0
    support = not alone and (d["share"] or 0) < DPS_SHARE         # quase não bateu: o dano que interessa é o do grupo
    rate = lambda v: " · %s/s" % num(v * 1000.0 / d["ms"]) if d["ms"] >= 3000 else ""  # noqa: E731
    if alone and not d["one"]:
        out.append((_("Seu dano: %s") % num(d["dmg"]) + rate(d["dmg"]), WHITE))
    elif not support and not alone:
        out.append((_("Você: %s · %s do dano · %dº de %d") % (
            num(d["dmg"]), dec("%.1f%%" % (100 * d["share"])), d["rank"], d["players"]), WHITE))
    elif support:
        out.append((_("Dano do grupo: %s") % num(d["total"]) + rate(d["total"]), WHITE))
    if d["best"] and not support:
        out.append(((_("Golpe: %s · %s") if d["one"] else _("Maior golpe: %s · %s")) % (num(d["best"][0]), d["best"][1]),
                    WHITE if d["one"] else DIM))
    exp = " · " + _("EXP de MVP %s") % num(d["mvp_exp"]) if d["mvp_exp"] else ""
    if d["mvp_me"] and (not alone or exp):
        out.append((_("MVP: você") + exp, GOLD))
    elif d["mvp"] and not d["mvp_me"]:
        out.append((_("MVP: %s") % d["mvp"], DIM))
    if d["prizes"]:
        out.append((_("Prêmio de MVP: %s") % _items([(i, 1) for i in d["prizes"]]), GOLD))
    if d["drops"]:
        out.append((_("Caiu: %s") % _items(d["drops"]), GREEN))
    if d["deaths"]:
        if d["party"] == 1:
            out.append((_("Você morreu %d×") % d["deaths"], AMBER))
        else:
            out.append((_("Mortes no grupo: %d") % d["deaths"]
                        + (_(" · você %d×") % d["my_deaths"] if d["my_deaths"] else ""), AMBER))
    for what, who in d["alerts"]:
        out.append(("● %s · %s" % (what, who), RED))
    if d["more"] > 0:
        out.append((_("mais %d no Dedo Duro (clique para abrir)") % d["more"] if d["alerts"]
                    else _("Dedo Duro: %d de atenção (clique para abrir)") % d["more"], DIM))
    elif not d["alerts"] and d["party"] > 1 and not d["quick"]:
        out.append((_("Nada grave nem de atenção no Dedo Duro"), GREEN))
    return title, out
