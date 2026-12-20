# -*- coding: utf-8 -*-
"""Indícios de trapaça (beta) no widget (o usuário, 2026-12-19: "lá em dano, onde que você consegue ver abrir um
breakdown ... com o nome dele ... Apareceria lá, por exemplo, trapaças, bot. Trapaças, autopot ... uma lista"): a
linha na faixa aberta de um jogador da aba Dano e a marca na linha dele; as contas são do indicios.py.

O peso (medido em 533 gravações; de novo em 587 na teste10: 1,1 ms e 169 ms): a conta de uma gravação leva 0,8 ms na mediana e 158 ms na pior (202 mil golpes). Com
a aba Dano à vista ela é refeita no máximo a cada LIVE_S (a cada OPEN_S com a faixa de um jogador aberta), nunca
mais que 1/COST do tempo, e só quando a gravação andou; fora da aba Dano nada roda. A marca de cada linha é uma
consulta ao que já está guardado (0,07 ms para 12 linhas; o desenho da aba fica igual ao de antes: 16,9 ms com a
marca e 16,5 ms com os indícios desligados). A soma no arquivo acontece só quando a gravação acaba (e, numa
sessão deixada para trás com vários jogos abertos, no máximo a cada 5 minutos)."""
import hashlib
import sys
import time

import indicios
import ui_rowinfo
from fmt import dec
from i18n import _

LIVE_S = 30.0
OPEN_S = 5.0
COST = 100
LEFT_S = 300.0
_AT = {}                      # gravação -> quando foi somada pela última vez nesta execução
ME = "me"                     # a chave de quem grava na conta da gravação aberta (ele não vai para o arquivo)
MARK = " (!)"                 # letras comuns: o sinal "⚠" vem de outra fonte e custava de 6 a 9 ms por desenho (medido)
WARN, WARN_LIGHT = "#f59e0b", "#b45309"


def tone(theme):
    """A cor da linha de indícios: âmbar, mais escuro num tema claro (o âmbar comum some no fundo branco)."""
    try:
        bg = theme["bg"].lstrip("#")
        light = (int(bg[0:2], 16) * 299 + int(bg[2:4], 16) * 587 + int(bg[4:6], 16) * 114) / 1000.0 > 150
    except (KeyError, ValueError, IndexError, AttributeError):
        light = False
    return WARN_LIGHT if light else WARN


def on(app):
    return bool(app.cfg.get("cheat_beta", True))


def rec_key(c):
    """A chave da gravação no arquivo: um resumo (o arquivo não guarda o nome de quem gravou)."""
    import history
    return hashlib.md5(history.farm_key(c).encode("utf-8", "replace")).hexdigest()[:16]


def _gid(c, aid):
    e = c.entities.get(aid)
    return getattr(e, "gid", 0) or 0 if e is not None else 0


def live(app, cb, fast=False):
    """(a chave, {id do personagem: contagens}) do que a gravação aberta mostra até aqui."""
    now = time.monotonic()
    got = app._cheat_live
    if got is not None and got[0] == id(cb):
        if got[5] == cb.version or now - got[1] < max(OPEN_S if fast else LIVE_S, COST * got[2]):
            return got[3], got[4]
    t = time.perf_counter()
    key, by = None, {}
    try:
        st = app.cheat_store()
        ev = indicios.evidence(cb, st.base, st.fast_ok, own=True)[0]
        key = rec_key(cb)
        for aid, counts in ev.items():
            if aid == cb.me:                   # quem grava: só o no-delay, e só desta gravação
                by[ME] = counts
                continue
            gid = _gid(cb, aid)
            if gid:
                by[gid] = indicios.merge(by.get(gid), counts)
    except Exception:  # noqa: BLE001 - os indícios são um extra: um erro neles não derruba o widget
        app.log_error(*sys.exc_info())
    app._cheat_live = (id(cb), now, time.perf_counter() - t, key, by, cb.version)
    return key, by


def of(app, cb, aid, fast=False):
    """Os indícios de um jogador à vista, [(sinal, chance, chances, casos)]: o guardado mais a gravação aberta.
    De quem grava, só o no-delay desta gravação (nada dele fica guardado)."""
    if cb is None or not on(app):
        return []
    if aid == cb.me:
        return indicios.verdicts(live(app, cb, fast)[1].get(ME), ok=app.cheat_store().wall_ok)
    gid = _gid(cb, aid)
    if not gid:
        return []
    key, by = live(app, cb, fast)
    st = app.cheat_store()
    return indicios.verdicts(st.view(gid, key, by.get(gid)), st.boost(gid), st.wall_ok)


def mark(app, cb, aid):
    """A marca ao lado do nome de quem tem algum indício à mostra."""
    return MARK if of(app, cb, aid) else ""


def lines(app, cb, aid, measure, width, max_lines=2):
    """As linhas de indícios da faixa de um jogador (nenhuma, uma ou duas)."""
    vs = of(app, cb, aid, fast=True)
    if not vs:
        return []
    text = "%s: %s" % (_("Indícios (beta)"), indicios.text(vs, dec))
    return [t for t, _tone in ui_rowinfo.flow([(text, None)], measure, lambda i: width, max_lines=max_lines)]


def add(app, c, left=False):
    """Soma a gravação no arquivo (ela acabou, foi deixada para trás, ou é um replay lido até o fim). `left` = a
    sessão segue aberta em outro jogo: com vários jogos abertos o widget troca de sessão a toda hora, então a que
    ficou para trás é somada no máximo a cada LEFT_S (o fim dela e o fechar do programa somam sempre)."""
    if c is None or not on(app):
        return
    try:
        key = rec_key(c)
        now = time.monotonic()
        if left and now - _AT.get(key, -LEFT_S) < LEFT_S:
            return
        sig = (key, int(c.now // 60000))
        if sig in app.cheat_seen:
            return
        app.cheat_seen.add(sig)
        _AT[key] = now
        st = app.cheat_store()
        ev, rates = indicios.evidence(c, st.base, st.fast_ok)
        seen = indicios.presence(c)

        def who(aid):
            gid = _gid(c, aid)
            return (gid, getattr(c.entities.get(aid), "job", 0)) if gid else None

        when = getattr(c.session, "recorded_at", None) or ()
        day = "%04d-%02d-%02d" % tuple(when[:3]) if len(when) >= 3 else ""
        if (ev or rates or seen) and st.absorb(key, ev, rates, who, seen=seen, day=day):
            st.save()
        app._cheat_live = None
    except Exception:  # noqa: BLE001
        app.log_error(*sys.exc_info())


def toggle(app):
    app.cfg["cheat_beta"] = not on(app)
    app._cheat_live = None
    app.save()
    app.dirty = True


def clear(app):
    from tkinter import messagebox
    st = app.cheat_store()
    if not messagebox.askyesno(
            _("Indícios de trapaça (beta)"),
            _("Apagar os indícios guardados de %d personagens? A contagem recomeça do zero.") % st.watched(),
            parent=app.root):
        return
    st.clear()
    app.cheat_seen.clear()
    app._cheat_live = None
    app.dirty = True


def menu_items(app, m):
    import tkinter as tk
    var = app.keep(tk.BooleanVar(app.root, on(app)))
    m.add_checkbutton(label=_("Indícios de trapaça (beta)"), variable=var, command=lambda: toggle(app))
    m.add_command(label=_("Apagar os indícios guardados…"), command=lambda: clear(app))
