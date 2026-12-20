# -*- coding: utf-8 -*-
"""A faixa aberta das linhas das abas Habilidades e XP do widget (o usuário, 2026-12-19: "cada faixa do widget que o
jogador clicar, iria aparecer alguma coisa ... um breakdown com mais informações", como já havia no jogador da aba
Dano, no monstro da aba Alvos e no item da aba Drops) e a lista de quem esteve presente sem causar dano na aba Dano
("todo mundo que passa ia aparecendo ... presente, mas não deu dano").

O conteúdo vem do rowinfo (só contas). Peso ("verifique para não deixar pesado"): nada é calculado sem uma faixa
aberta; a aberta refaz a conta no máximo a cada 1 s (habilidade: só os golpes novos) ou 2 s (XP), ou a cada COST × o
que ela levou; a quebra das linhas é medida uma vez por conteúdo e largura; a lista de presentes é refeita no máximo
uma vez por segundo. Medido em 2026-12-19 numa sessão de 2 h 11 min (21,8 mil golpes, 5,9 mil abates, 230 jogadores
vistos): o desenho do widget leva o mesmo com ou sem faixa aberta (13 a 15 ms), a conta da faixa de 1 a 12 ms, a
primeira olhada de uma habilidade 8 a 10 ms, a lista de presentes 0,06 ms."""
import math
import time

import clientdata
import history
import i18n
import meter
import rowinfo
import sprites
import xp
from i18n import _
from ui_parts import mix

GREEN, RED = "#4ade80", "#f87171"
# a barra "onde foi o tempo" da faixa do próximo nível, nas cores do "Onde foi o tempo" da produção
BAND_COLORS = {"fight": "#22c55e", "walk": "#f59e0b", "idle": "#ef4444"}
REFRESH_S = 1.0               # a faixa aberta da habilidade refaz a conta no máximo a cada tanto (só os golpes novos)
XP_REFRESH_S = 2.0            # as da XP percorrem os abates da sessão (até uns 12 ms em 2 h de farm): mais espaçadas
COST = 20                     # ...ou a cada 20× o que a conta levou, se ela ficar cara
PRESENT_S = 1.0               # a lista de presentes da aba Dano: no máximo uma vez por segundo
ICON = 30                     # o ícone da habilidade (24 × 24 no jogo), no tamanho médio
CHART_W = 60                  # o gráfico dos últimos minutos da faixa do ritmo, no tamanho médio
ROW_H = 21                    # a altura de uma linha do widget (a mesma do dpsmeter)
LINE_H = 13                   # ...e a de uma linha de texto da faixa


def toggle(app, key):
    """O clique numa linha: abre a faixa dela (uma por vez) ou fecha."""
    app.info_open = None if app.info_open == key else key
    app._info = None
    app.draw_soon()


def fit(rows, n, key, slots):
    """As linhas que cabem em `n`, com a de chave `key` aberta (ocupa `slots` linhas; 0 = sem espaço, não abre).
    A aberta fica sempre inteira à vista: se ela está no fim da lista, as primeiras linhas saem."""
    i = next((k for k, r in enumerate(rows) if r.get("more") == key), None) if slots and key is not None else None
    if i is None:
        return list(rows[:n])
    slots = min(n, max(slots, rows[i].get("slots") or 0))      # a linha pode pedir uma faixa mais alta
    first = max(0, i + slots - n)
    out, used = [], 0
    for k, r in enumerate(rows[first:], first):
        span = slots if k == i else 1
        if used + span > n:
            break
        out.append(dict(r, span=span) if span > 1 else r)
        used += span
    return out


def want_slots(app, more):
    """Quantas linhas do widget a faixa aberta de `more` pede para o texto inteiro caber (None: ainda não foi
    desenhada, ou não é das que crescem). Vem do último desenho dela."""
    hit = getattr(app, "_info", None)
    if hit is None or hit[0][0] != more:
        return None
    return hit[2].get("slots")


def _cut(text, measure, width, sep):
    """Corta `text` para caber em `width`: (o começo, o resto, True se o corte caiu entre dois pedaços unidos por
    `sep`; False se foi entre duas palavras de uma frase). Sem nenhum corte que caiba, a primeira palavra fica."""
    parts = text.split(sep)
    for n in range(len(parts) - 1, 0, -1):
        head = sep.join(parts[:n])
        if measure(head) <= width:
            return head, sep.join(parts[n:]), True
    words = parts[0].split(" ")
    for n in range(len(words) - 1, 0, -1):
        head = " ".join(words[:n])
        if measure(head) <= width:
            return head, text[len(head) + 1:], False
    return words[0], text[len(words[0]) + 1:], False


def flow(lines, measure, width_of, max_lines=rowinfo.MAX_LINES, sep=" · "):
    """As linhas da faixa do jeito que cabem na largura: [(texto, tom)], no máximo `max_lines`. O que não cabe
    numa linha (`width_of(i)` = a largura da linha i da tela, `measure(texto)` = a largura do texto) desce para a
    linha de baixo, cortado de preferência entre dois pedaços unidos por `sep` e, numa frase, entre duas palavras,
    enquanto sobrar linha na faixa. Sem sobra, o resto fica de fora (o começo de cada linha vale mais que o fim da
    anterior), com reticências quando a frase ficou pela metade."""
    lines = [(text, tone) for text, tone in lines if text][:max_lines]
    spare = max_lines - len(lines)
    out = []
    for text, tone in lines:
        while True:
            width = width_of(len(out))
            if measure(text) <= width:
                out.append((text, tone))
                break
            head, rest, clean = _cut(text, measure, width, sep)
            if spare <= 0 or not rest:
                out.append((head if clean or not rest else head + "…", tone))
                break
            out.append((head, tone))
            spare -= 1
            text = rest
    return out


def _content(app, cb, r):
    """O que a faixa aberta mostra: dict(lines, chart, spec (o ícone), link (a ação do atalho)). Guardado por
    REFRESH_S (as linhas da XP só mudam a cada abate)."""
    more = r["more"]
    rng = app.view_rng(cb)
    key = (more, id(cb), rng[0] if rng else None, app.cfg["session"], app.enc_back, i18n.LANG)
    now = time.monotonic()
    hit = app._info
    if hit is not None and hit[0] == key and now < hit[1]:
        return hit[2]
    data = dict(lines=[], chart=[], spec=None, link=None)
    again = False
    try:
        if more[0] == "skill":
            skey = (more[1], more[2])
            lo = rng[0] if rng else None
            w = app._skill_watch
            if w is None or not w.same(cb, skey, lo):
                w = app._skill_watch = rowinfo.SkillWatch(cb, skey, lo)
            if w.feed(rng[1] if rng else None):
                data["lines"] = rowinfo.skill_lines(w, r.get("sinfo") or {})
            else:                              # sessão de muitas horas: os golpes vêm aos pedaços, sem prender a tela
                data["lines"] = [(_("Somando os golpes…"), "muted")]
                again = True
            art = cb.skill_aegis.get(more[2]) if not more[1] else None
            if art:
                data["spec"] = ("icon", more[2], art.lower())
            data["link"] = "skill"
        else:
            hit = app._xp_est                  # a conta que a aba XP acabou de fazer para as linhas dela
            est = (hit[2] if hit is not None and hit[0] == id(cb) and hit[1] == rng
                   else xp.party_est(cb, app.cfg, xp.estimate(cb, app.cfg, rng), rng))
            live = not cb.finished and not app.by_hand(cb)
            hist = getattr(getattr(app, "farm_history", None), "records", None)
            data["lines"], extra = rowinfo.xp_lines(cb, app.cfg, more[1], rng, est, live, hist,
                                                    history.farm_key(cb) if hist else None)
            data.update(extra)
            data["link"] = "xp"
            data["grow"] = True                # a faixa da aba XP cresce com o texto (draw e want_slots)
    except Exception:  # noqa: BLE001 - a faixa é um extra: um erro nela não derruba o widget
        app.log_error(*__import__("sys").exc_info())
    cost = time.monotonic() - now
    if again:
        app._info = None
        app.root.after(30, app.draw_soon)
    else:
        app._info = (key, now + cost + max(REFRESH_S if more[0] == "skill" else XP_REFRESH_S, COST * cost), data)
    return data


def draw(app, r, x0, ya, x1, yb):
    """Desenha a faixa aberta de uma linha das abas Habilidades e XP: à esquerda o ícone da habilidade (do jogo) ou
    o gráfico dos últimos minutos; ao lado as linhas; no canto, o atalho para a análise."""
    cb = app.combat()
    if cb is None:
        return
    c, s, t = app.canvas, app.s, app.t
    data = _content(app, cb, r)
    tones = dict(fg=t["fg"], muted=t["muted"], good=app.readable(GREEN), bad=app.readable(RED))
    font = app.fonts["small"]
    tx = x0 + 8 * s
    spec = data.get("spec")
    if spec is not None:
        photo, coming = None, False
        try:
            sprites.MONSTERS.start(clientdata.NAMES.grf)
            coming = bool(clientdata.NAMES.grf) and bool(sprites.MONSTERS.expected(spec))
            if coming:
                photo = app.sprite_photo(spec, int(ICON * s), int(ICON * s))
                if photo is None:
                    app.wait_target_sprite(spec)
        except Exception:  # noqa: BLE001 - sem o ícone a faixa abre do mesmo jeito
            photo, coming = None, False
        if photo is not None:
            c.create_image(tx + ICON * s / 2, ya + 5 * s + ICON * s / 2, image=photo)
        if coming:                             # o lugar do ícone fica reservado: o texto não pula quando ele chega
            tx += (ICON + 8) * s
    chart = data.get("chart") or []
    if len(chart) >= 3 and max(chart) > 0:
        w, top, base = CHART_W * s, ya + 6 * s, yb - 5 * s
        peak = float(max(chart))
        # as colunas dividem a largura toda: com poucas (3 blocos de 10 min numa sessão de meia hora) elas ficavam
        # com a largura de 1 de 30 e espremidas no canto direito (o usuário, 2026-12-20)
        bw = w / float(len(chart))
        c.create_line(tx, base, tx + w, base, fill=mix(t["track"], t["muted"], 0.5))
        x = tx
        for i, v in enumerate(chart):
            h = (base - top) * v / peak
            if h >= 1:
                c.create_rectangle(x + i * bw, base - h, x + (i + 1) * bw - max(1, s * 0.5), base, outline="",
                                   fill=t["accent"] if i >= len(chart) - (data.get("recent") or rowinfo.RECENT_MIN)
                                   else t["bar"])
        tx += w + 8 * s
    link_x = x1 - 6 * s
    if data.get("link"):
        lid = c.create_text(x1 - 6 * s, ya + 7 * s, anchor="e", text=_("Ver na análise"), font=font, fill=t["accent"])
        bb = c.bbox(lid)
        app.hits.append((("iact", data["link"]), (bb[0] - 3, bb[1] - 3, bb[2] + 3, bb[3] + 3)))
        link_x = bb[0] - 8 * s
    ly = ya + 7 * s
    ends = lambda i: link_x if i == 0 else x1 - 6 * s      # a primeira linha acaba antes do atalho
    parts = [b for b in (data.get("bands") or ()) if b[2] > 0]
    if parts:
        # onde foi o tempo: a barra colorida na primeira linha (até o atalho) e a legenda embaixo, com o quadradinho
        # da cor de cada parte; as linhas de texto vêm depois, na largura toda
        whole = float(sum(b[2] for b in parts))
        colors = dict(BAND_COLORS, dead=t["muted"])
        x = tx
        for key, _label, ms in parts:
            w = (link_x - tx) * ms / whole
            if w >= 1:
                c.create_rectangle(x, ya + 4 * s, max(x + 1, x + w - s), ya + 10 * s, outline="", fill=colors[key])
            x += w
        lx, ly = tx, ya + 19 * s
        for key, label, ms in parts:
            text = "%s %.0f%%" % (label, 100.0 * ms / whole)
            wide = font.measure(text)
            if lx > tx and lx + 9 * s + wide > x1 - 6 * s:         # não coube: a legenda segue na linha de baixo
                lx, ly = tx, ly + 13 * s
            c.create_rectangle(lx, ly - 3 * s, lx + 6 * s, ly + 3 * s, outline="", fill=colors[key])
            c.create_text(lx + 9 * s, ly, anchor="w", text=text, font=font, fill=t["fg"])
            lx += 9 * s + wide + 10 * s
        ly += 13 * s
        ends = lambda i: x1 - 6 * s
    # as linhas de texto que cabem nesta altura (meio pixel de folga: a altura pedida é a conta exata)
    fits = max(1, int((yb - 5 * s - ly + 0.5 * s) // (LINE_H * s)) + 1)
    lines = data.get("lines") or ()
    grow = bool(data.get("grow"))
    room = fits if grow else min(data.get("max_lines") or rowinfo.MAX_LINES, fits)
    fkey = (int(ends(0) - tx), int(x1 - 6 * s - tx), s, room)
    if data.get("flow_key") != fkey:           # a quebra das linhas mede o texto: uma vez por conteúdo e largura
        data["flow_key"] = fkey
        width_of = lambda i: ends(i) - tx
        if grow:
            # a frase que não cabe desce de linha, e a faixa pede ao widget as linhas de que precisa (want_slots);
            # enquanto não as tem (ou o widget não tem como dar), vale o corte de antes: o começo de cada linha
            whole = flow(lines, font.measure, width_of, max(rowinfo.LINE_CAP, len(lines)))
            data["slots"] = min(rowinfo.MAX_SLOTS, int(math.ceil(
                (ROW_H + (ly - ya) / s + (len(whole) - 1) * LINE_H + 8) / float(ROW_H))))
            data["flow"] = whole if len(whole) <= room else flow(lines, font.measure, width_of, room)
        else:
            data["flow"] = flow(lines, font.measure, width_of, room)
    if grow:
        # a altura mudou de necessidade: um desenho a mais (uma vez por conteúdo e altura), para a faixa se ajustar
        have = int(round((yb - ya) / (ROW_H * s) + 1.0))
        if data["slots"] != have and data.get("asked") != (data["slots"], have):
            data["asked"] = (data["slots"], have)
            app.draw_soon()
    for i, (text, tone) in enumerate(data["flow"]):
        lid = c.create_text(tx, ly, anchor="w", text=text, font=font, fill=tones.get(tone, t["fg"]))
        app.clip_text(lid, text, ends(i))
        ly += LINE_H * s


def act(app, what):
    """O atalho "Ver na análise" da faixa aberta."""
    cb = app.combat()
    if what == "skill" and cb is not None:
        app.open_player(cb.me)                # a aba Jogadores, em quem grava: a tabela das habilidades dele
    elif what == "xp":
        app.open_analysis("xp")


# ------------------------------------------------------------------ os presentes da aba Dano

def present(app, snap):
    """Os jogadores que estiveram à vista e não causaram dano na visão, [dict como os de snapshot()["players"], com
    present=True]: quem grava primeiro (se não bateu), depois os do grupo e os outros, por nome. A janela: a luta da
    visão (do primeiro ao último golpe; até agora se ela ainda corre) ou, na sessão inteira e sem luta nenhuma, desde
    que quem grava entrou no mapa de agora."""
    cb = app.combat()
    if cb is None or not app.cfg.get("show_present", True):
        return []
    lo, hi, live = (cb.map_log[-1][0] if cb.map_log else 0), cb.now, True
    if snap is not None and not app.cfg["session"]:
        enc = cb.encounter(app.enc_back)
        if enc is not None:
            live = cb.is_live(enc)
            lo, hi = enc.start, (cb.now if live else enc.last)
    key = (id(cb), lo, None if live else hi, cb.names_stamp())
    now = time.monotonic()
    hit = app._present
    if hit is not None and hit[0] == key and now < hit[1]:
        aids = hit[2]
    else:
        aids = cb.present(lo, hi)
        app._present = (key, now + PRESENT_S, aids)
    dealt = {p["aid"] for p in snap["players"]} if snap is not None else set()
    out = []
    for aid in aids:
        if aid in dealt or aid == cb.me:
            continue
        e = cb.entities.get(aid)
        if e is None or e.kind != "pc":
            continue
        out.append(_row(cb, aid))
    out.sort(key=lambda p: (not p["party"], p["name"].lower()))
    if cb.me not in dealt:
        out.insert(0, _row(cb, cb.me))
    return out


def _row(cb, aid):
    return dict(aid=aid, name=cb.name_of(aid), me=aid == cb.me, party=cb.in_party(aid), total=0, dps=0.0, share=0.0,
                adps=0.0, active_ms=0, hits=0, max_hit=0, present=True)
