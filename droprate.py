# -*- coding: utf-8 -*-
"""A taxa de drop medida na gravação (o usuário, 2026-12-05: "Em drops eu quero ver o drop rate daquele item naquela
sessão e o monstro que mais dropa. Para não mostrarmos números nada confiáveis vamos fazer de forma que os números só
aparecem depois de mil abates naquele mapa. As informações podem ser - Drop rate ; histórico (puxa de outras sessões
no mesmo mapa com mais de mil abates se houver) com cor verde para melhor e vermelha para pior ; Monstro que mais
dropou. Se nada cumprir a regra aparece ainda sem informações").

A taxa é POR MAPA (o usuário, 2026-12-07: "O drop rate está por monstro e não por mapa. Isso implica alto rng na casa
dos 1000 abates e deixa a comparação bem inútil ... tem que ajustar pela quantidade de monstros no mapa relativo a
quantidade dos outros monstros"): quedas do item ÷ todos os abates vistos no mapa. Cada monstro pesa pelo tanto que
há dele, e a conta usa todos os abates da sessão em vez de só os de um tipo (menos sorte no número).

Como a conta é feita: cada item que cai no chão é ligado ao monstro que morreu logo antes. Medido nos replays
(2026-12-05): o item cai de 0 a 20 ms depois da morte de quem o deixou. Com uma skill em área vários monstros morrem
no mesmo instante; se são de tipos diferentes, a queda é repartida entre os tipos na proporção de quantos morreram de
cada um e da taxa que cada um mostra no resto da gravação (a conta se repete até as taxas pararem de mudar: o item
que só um tipo deixa cair acaba inteiro nesse tipo). Só o que está à vista entra: monstros que morrem fora da tela
não contam nem as mortes nem os itens.

O histórico compara com as outras sessões do mesmo mapa. Para a comparação ser justa quando a proporção de monstros
mudou de uma sessão para a outra (mais Parasitas numa, menos na outra), a taxa das outras sessões é refeita com a
proporção de monstros desta: a taxa de cada tipo lá, pesada pelos abates de cada tipo aqui (versus). A diferença só
ganha verde ou vermelho quando é maior do que a sorte explica (Z_LUCK desvios); senão, "≈".

O monstro que mais dropou é o que mais deixa o item cair POR ABATE DELE (não o que mais deixou cair no total: o
tipo com dez vezes mais monstros no mapa ganharia sempre), com um desconto para quem tem poucos abates (o limite de
baixo da taxa, wilson_low: 2 quedas em 20 abates não passam na frente de 30 em 600).

O histórico (historico_drops.json, ao lado da configuração) guarda um resumo por gravação e por mapa: as mortes de
cada tipo e as quedas de cada item por tipo. Como são contagens, mudar a conta vale para tudo o que já está guardado.
Os mapas com poucas mortes (SAVE_MIN_KILLS a MIN_KILLS) também ficam guardados: não entram no histórico de um item
(regra dos mil abates), mas entram nas somas por grupo do Histórico."""
import bisect
import collections
import math
import threading
import time

from fmt import dec, full
from i18n import _

MIN_KILLS = 1000              # regra do usuário: os números só aparecem com mil abates no mapa
SAVE_MIN_KILLS = 50           # o histórico guarda o mapa a partir disto (as somas por grupo juntam sessões curtas)
WINDOW_MS = 60                # o item cai até 20 ms depois da morte (medido); com folga
EM_ROUNDS = 30
EM_EPS = 1e-6
Z_LUCK = 1.64                 # diferença menor que isto (em desvios) pode ser só sorte: nem verde nem vermelho
Z_RANK = 1.96                 # o desconto de quem tem poucos abates, na escolha do monstro que mais dropa
FILE = "historico_drops.json"
REFRESH_S = 5.0               # o widget refaz a conta no máximo a cada tanto (numa thread)


def map_key(name):
    return (name or "").split("@")[-1].strip().lower()


def tally(c, deaths=None, drops=None, spans=None):
    """{mapa: dict(kills (mortes de monstro vistas), mobs {tipo: mortes}, items {item: dict(falls (quedas ligadas a
    uma morte), loose (quedas sem morte logo antes: item largado por um jogador, monstro que morreu fora da tela),
    by {tipo: quedas atribuídas})})} da gravação inteira. `deaths`, `drops` e `spans`: cópias de c.death_log,
    c.drops e c.map_spans() (a conta numa thread não percorre as listas que a tela ainda enche)."""
    spans = c.map_spans() if spans is None else spans
    deaths = c.death_log if deaths is None else deaths
    drops = c.drops if drops is None else drops
    starts = [s[0] for s in spans]
    names = [map_key(s[2]) for s in spans]
    one = names[0] if len(set(names)) == 1 else None      # um mapa só: sem procurar o de cada instante

    def where(t):
        if one is not None:
            return one
        i = bisect.bisect_right(starts, t) - 1
        return names[i] if i >= 0 else ""
    times = collections.defaultdict(list)          # mapa -> instantes das mortes (em ordem)
    jobs = collections.defaultdict(list)           # mapa -> o tipo de cada morte
    who_of = c.death_who
    friendly = {}
    for t, aid in deaths:
        who = who_of.get((t, aid))
        if not who or who[0] != "mob" or not who[1]:
            continue                               # jogador ou NPC
        f = friendly.get(aid)
        if f is None:
            f = friendly[aid] = bool(c.is_friendly(aid))
        if f:
            continue                               # a invocação de um jogador
        m = where(t)
        times[m].append(t)
        jobs[m].append(who[1])
    out = {}
    for m, js in jobs.items():
        out[m] = dict(kills=len(js), mobs=dict(collections.Counter(js)), items={})
    # (mapa, item) -> {quem morreu na janela (tipo, quantos)...: quantas quedas assim}; as quedas iguais contam
    # juntas (quase todas são de um monstro só: a repartição percorre poucas linhas)
    events = collections.defaultdict(collections.Counter)
    loose = collections.Counter()
    for d in drops:
        if not d.get("fell"):
            continue
        m = where(d["t"])
        ts = times.get(m)
        if ts is None:
            out.setdefault(m, dict(kills=0, mobs={}, items={}))
            loose[(m, d["item"])] += 1
            continue
        lo, hi = bisect.bisect_left(ts, d["t"] - WINDOW_MS), bisect.bisect_right(ts, d["t"])
        if hi <= lo:
            loose[(m, d["item"])] += 1
        elif hi - lo == 1:
            events[(m, d["item"])][((jobs[m][lo], 1),)] += 1
        else:
            events[(m, d["item"])][tuple(sorted(collections.Counter(jobs[m][lo:hi]).items()))] += 1
    for (m, item), evs in events.items():
        mobs = out[m]["mobs"]
        by = collections.defaultdict(float)
        mixed = []
        for e, k in evs.items():
            if len(e) == 1:
                by[e[0][0]] += k                   # um tipo só na janela: a queda é dele
            else:
                mixed.append((e, k))
        if mixed:
            sure = dict(by)
            types = set(sure)
            for e, _k in mixed:
                types.update(j for j, _n in e)
            rate = {j: (sure.get(j, 0.0) / float(mobs.get(j) or 1)) or 1e-4 for j in types}
            for _round in range(EM_ROUNDS):
                by = collections.defaultdict(float, sure)
                for e, k in mixed:
                    tot = sum(n * rate[j] for j, n in e)
                    if tot <= 0:                   # todos os tipos da janela zeraram: reparte pelas mortes
                        tot = float(sum(n for _j, n in e))
                        for j, n in e:
                            by[j] += k * n / tot
                        continue
                    for j, n in e:
                        by[j] += k * n * rate[j] / tot
                new = {j: by[j] / float(mobs.get(j) or 1) for j in types}
                done = all(abs(new[j] - rate[j]) <= EM_EPS for j in types)
                rate = new
                if done:
                    break
        out[m]["items"][item] = dict(falls=sum(evs.values()), loose=loose.pop((m, item), 0),
                                     by={j: w for j, w in by.items() if w >= 0.005})
    for (m, item), k in loose.items():             # só quedas soltas (sem morte por perto)
        out[m]["items"][item] = dict(falls=0, loose=k, by={})
    return out


# ------------------------------------------------------------------ as contas em cima das contagens
# `stats` é sempre a contagem de um mapa: a de tally(c)[mapa], um resumo guardado no histórico (as chaves em texto)
# ou vários resumos somados (pool).

def mobs_of(stats):
    """{tipo de monstro: mortes} com as chaves em número."""
    return {int(j): int(n) for j, n in (stats.get("mobs") or {}).items() if n}


def by_of(stats, item):
    """{tipo de monstro: quedas do item atribuídas a ele} neste mapa (vazio se o item não caiu de monstro)."""
    items = stats.get("items") or {}
    it = items.get(item)
    if it is None:
        it = items.get(str(item))
    if not it:
        return {}
    by = it["by"] if "by" in it else it
    return {int(j): float(w) for j, w in by.items() if w}


def falls_of(stats, item):
    """As quedas do item ligadas a uma morte de monstro neste mapa."""
    return sum(by_of(stats, item).values())


def items_of(stats):
    """Os itens que caíram de monstro neste mapa (números)."""
    out = []
    for i, it in (stats.get("items") or {}).items():
        by = it["by"] if "by" in it else it
        if any(by.values()):
            out.append(int(i))
    return out


def wilson_low(drops, kills, z=Z_RANK):
    """O limite de baixo da taxa `drops`/`kills` (intervalo de Wilson): com poucos abates fica bem abaixo da taxa
    vista, com muitos encosta nela."""
    if kills <= 0:
        return 0.0
    p = min(1.0, max(0.0, drops / float(kills)))
    zz = z * z
    return max(0.0, (p + zz / (2.0 * kills) - z * math.sqrt(p * (1.0 - p) / kills + zz / (4.0 * kills * kills)))
               / (1.0 + zz / kills))


def by_monster(stats, item):
    """O item em cada tipo de monstro do mapa, do que mais deixa cair por abate para o que menos:
    [dict(mob, kills, share (a parte dele nos abates do mapa), drops, rate, low (wilson_low))]. Os tipos que nunca
    deixaram o item ficam de fora."""
    mobs = mobs_of(stats)
    total = float(stats.get("kills") or sum(mobs.values()) or 1)
    rows = []
    for j, w in by_of(stats, item).items():
        k = mobs.get(j) or 0
        if k > 0 and w > 0:
            rows.append(dict(mob=j, kills=k, share=k / total, drops=w, rate=w / float(k), low=wilson_low(w, k)))
    rows.sort(key=lambda r: (-r["low"], -r["drops"], r["mob"]))
    return rows


def best(stats, item):
    """O monstro que mais deixa o item cair por abate dele neste mapa (com o desconto de quem tem poucos abates):
    dict(mob, drops (quedas atribuídas a ele), kills (mortes dele), rate, share (a parte dele nos abates do mapa),
    falls (quedas do item no mapa)) ou None."""
    rows = by_monster(stats, item)
    if not rows:
        return None
    r = rows[0]
    return dict(mob=r["mob"], drops=r["drops"], kills=r["kills"], rate=r["rate"], share=r["share"],
                falls=falls_of(stats, item))


def _spread(p):
    """A variância de uma queda por abate com a taxa `p` (perto de 100% a conta de sim ou não dá zero: um piso)."""
    return max(p * (1.0 - p), 0.05 * p)


def versus(a, b, item, mix="a"):
    """A taxa do item em `a` contra a de `b` (contagens de um mapa), com a mesma proporção de monstros nas duas: só
    os tipos que morreram nas duas entram, e cada um pesa pelos abates dele em `a` (mix="a": "as outras sessões com
    os monstros desta") ou nas duas juntas (mix="both": dois grupos, sem um ser a referência).
    dict(a, b (as taxas com essa proporção), z (a diferença em desvios: acima de Z_LUCK não é só sorte), cover (a
    parte dos abates de `a` que entrou na comparação)) ou None sem tipo em comum."""
    am, bm = mobs_of(a), mobs_of(b)
    ab, bb = by_of(a, item), by_of(b, item)
    common = [j for j in am if bm.get(j)]
    if not common:
        return None
    w = {j: float(am[j] + (bm[j] if mix == "both" else 0)) for j in common}
    tot = sum(w.values())
    ra = sum(w[j] * ab.get(j, 0.0) / am[j] for j in common) / tot
    rb = sum(w[j] * bb.get(j, 0.0) / bm[j] for j in common) / tot
    ka, kb = sum(am[j] for j in common), sum(bm[j] for j in common)
    p0 = (sum(ab.get(j, 0.0) for j in common) + sum(bb.get(j, 0.0) for j in common)) / float(ka + kb)
    var = _spread(p0) * sum((w[j] / tot) ** 2 * (1.0 / am[j] + 1.0 / bm[j]) for j in common)
    z = (ra - rb) / math.sqrt(var) if var > 0 else 0.0
    return dict(a=ra, b=rb, z=z, cover=ka / float(sum(am.values()) or 1))


def verdict(z):
    """True (o primeiro é melhor), False (pior) ou None (a diferença cabe na sorte)."""
    if z is None or abs(z) < Z_LUCK:
        return None
    return z > 0


def pool(recs):
    """Vários resumos do histórico do MESMO mapa somados numa contagem só: dict(kills, mobs, items {item: {tipo:
    quedas}}, sessions)."""
    mobs = collections.Counter()
    items = collections.defaultdict(lambda: collections.defaultdict(float))
    kills = 0
    for r in recs:
        kills += r.get("kills") or 0
        for j, n in mobs_of(r).items():
            mobs[j] += n
        for i in items_of(r):
            for j, w in by_of(r, i).items():
                items[i][j] += w
    return dict(kills=kills, mobs=dict(mobs), items={i: dict(by) for i, by in items.items()}, sessions=len(recs))


def item_map(tl, item, prefer=None):
    """O mapa em que o item mais caiu nesta gravação (o `prefer`, o de agora, quando ele caiu lá), ou None."""
    falls = {m: st["items"][item]["falls"] for m, st in tl.items() if item in st["items"]
             and st["items"][item]["falls"]}
    if not falls:
        return None
    if prefer in falls:
        return prefer
    return max(falls.items(), key=lambda kv: kv[1])[0]


def records(c, key, tl=None, min_kills=SAVE_MIN_KILLS):
    """Os resumos desta gravação para o histórico, um por mapa com `min_kills` mortes ou mais (JSON: chaves em
    texto). `key` identifica a gravação (a mesma de novo troca o resumo)."""
    tl = tally(c) if tl is None else tl
    out = []
    when = list(getattr(c.session, "recorded_at", None) or ())
    times = map_times(c)
    for m, st in tl.items():
        if not m or st["kills"] < min_kills:
            continue
        out.append(dict(id="%s|%s" % (key, m), key="%s|%s" % (key, m), rec=key, recorded_at=when, map=m,
                        ms=int(times.get(m) or 0),
                        kills=st["kills"], mobs={str(j): n for j, n in st["mobs"].items()},
                        items={str(i): {str(j): round(w, 2) for j, w in it["by"].items()}
                               for i, it in st["items"].items() if it["by"]},
                        saved_at=int(time.time())))
    return out


def past(recs, map_name, item, now=None, skip=None):
    """O mesmo item nas outras gravações guardadas no mesmo mapa (cada uma com MIN_KILLS mortes ou mais; `skip` = a
    chave desta gravação): dict(drops, kills (as quedas e os abates delas somados), crude (drops ÷ kills), rate (a
    taxa delas com a proporção de monstros desta gravação, `now` = a contagem dela; sem `now`, a crua), z (esta
    contra elas, em desvios; None sem `now`), sessions) ou None sem nenhuma."""
    old = [r for r in recs if r.get("map") == map_name and not (skip is not None and r.get("rec") == skip)
           and (r.get("kills") or 0) >= MIN_KILLS]
    if not old:
        return None
    st = pool(old)
    if not st["kills"]:
        return None
    drops = falls_of(st, item)
    crude = drops / float(st["kills"])
    out = dict(drops=drops, kills=st["kills"], crude=crude, rate=crude, z=None, sessions=len(old))
    v = versus(now, st, item) if now is not None else None
    if v is not None:
        # a taxa delas "nesta sessão": nos tipos em comum, a de lá com os abates daqui; nos tipos que só morreram
        # aqui não há o que comparar (entram iguais dos dois lados)
        mine = falls_of(now, item) / float(now.get("kills") or 1)
        out["rate"] = max(0.0, mine - (v["a"] - v["b"]) * v["cover"])
        out["z"] = v["z"]
    return out


def report(c, item, recs=(), key=None, prefer=None, tl=None):
    """O que a faixa do item mostra: dict(state, ...).
    state "none": o item não caiu de monstro nenhum à vista (prêmio de MVP, item de outro jogador);
    state "wait": caiu, mas o mapa ainda não tem MIN_KILLS mortes: dict(map, kills, need);
    state "ok": dict(map, kills (os abates do mapa), falls (as quedas do item no mapa), rate (falls ÷ kills),
    mob, mob_drops, mob_kills, mob_rate, mob_share (o monstro que mais deixa o item cair por abate dele),
    past (o histórico: past(...) ou None), better (True melhor que o histórico, False pior, None sem histórico ou
    com a diferença dentro da sorte), luck (True: há histórico e a diferença cabe na sorte))."""
    tl = tally(c) if tl is None else tl
    m = item_map(tl, item, map_key(prefer) if prefer else None)
    if m is None:
        return dict(state="none")
    st = tl[m]
    if st["kills"] < MIN_KILLS:
        return dict(state="wait", map=m, kills=st["kills"], need=MIN_KILLS - st["kills"])
    b = best(st, item)
    if b is None:
        return dict(state="none")
    old = past(recs, m, item, st, key)
    better = verdict(old["z"]) if old is not None else None
    return dict(state="ok", map=m, kills=st["kills"], falls=b["falls"], rate=b["falls"] / float(st["kills"]),
                mob=b["mob"], mob_drops=b["drops"], mob_kills=b["kills"], mob_rate=b["rate"], mob_share=b["share"],
                past=old, better=better, luck=old is not None and better is None)


# ------------------------------------------------------------------ o item em cada mapa do histórico
# O usuário (2026-12-19): "mostrar mais informações do drop rate, mostrar onde que é o melhor mapa para ele farmar
# aquele item, ou pelo menos no histórico do jogador". Cada mapa entra com as sessões dele somadas (regra dos mil
# abates no mapa). O melhor para farmar é o que rende mais do item POR HORA (a taxa por abate não diz quão rápido se
# mata em cada mapa); o tempo no mapa está no resumo desde 2026-12-19 e, nos antigos, vem da duração da gravação
# repartida pelos abates de cada mapa (Histórico de farm). Se algum mapa ficar sem o tempo, a ordem é pela taxa por
# abate (com o desconto de quem tem poucos abates, wilson_low).

def map_times(c):
    """{mapa: ms que a gravação passou nele}."""
    out = collections.Counter()
    for a, b, name in c.map_spans():
        out[map_key(name)] += max(0, b - a)
    return dict(out)


def _rec_ms(rec, farm):
    ms = rec.get("ms")
    if ms:
        return float(ms)
    f = (farm or {}).get(rec.get("rec"))
    if not f or not f.get("dur"):
        return None
    maps = f.get("maps") or []
    tot = sum(n for _m, n in maps)
    here = sum(n for m, n in maps if map_key(m) == rec.get("map"))
    return f["dur"] * here / float(tot) if tot > 0 and here > 0 else None


def by_map(recs, item, farm=None, skip=None, live=None, min_kills=MIN_KILLS):
    """O item em cada mapa do histórico: ([dict(map, kills, drops, rate, low, sessions, per_hour (None sem o tempo),
    here (é um mapa da gravação aberta))], "hour" ou "kill" (como a lista está ordenada)), o melhor primeiro. Só os
    mapas com `min_kills` abates somados e pelo menos uma queda do item. `farm`: {chave da gravação: resumo do
    Histórico de farm}; `skip`: a chave da gravação aberta (o resumo guardado dela sai) e `live`: (a contagem dela de
    agora, tally(c), e map_times(c)) entra no lugar."""
    groups = collections.defaultdict(list)
    for r in recs:
        if skip is not None and r.get("rec") == skip:
            continue
        if r.get("map"):
            groups[r["map"]].append((r, _rec_ms(r, farm)))
    here = set()
    if live is not None:
        tl, times = live
        for m, st in tl.items():
            if m and st.get("kills"):
                groups[m].append((st, float(times.get(m) or 0) or None))
                here.add(m)
    rows = []
    for m, pairs in groups.items():
        st = pool([p[0] for p in pairs])
        drops = falls_of(st, item)
        if st["kills"] < min_kills or drops <= 0:
            continue
        timed = [(p[0], p[1]) for p in pairs if p[1]]
        per_hour = None
        if len(timed) == len(pairs):
            ms = sum(t for _r, t in timed)
            per_hour = drops * 3600000.0 / ms if ms > 0 else None
        rows.append(dict(map=m, kills=st["kills"], drops=drops, rate=drops / float(st["kills"]),
                         low=wilson_low(drops, st["kills"]), sessions=len(pairs), per_hour=per_hour, here=m in here))
    mode = "hour" if rows and all(r["per_hour"] is not None for r in rows) else "kill"
    if mode == "hour":
        rows.sort(key=lambda r: (-r["per_hour"], r["map"]))
    else:
        rows.sort(key=lambda r: (-r["low"], -r["drops"], r["map"]))
    return rows, mode


def map_names(rows, name_of=None):
    """{mapa: o nome para a tela}: o do jogo (`name_of`), ou o código do mapa sem ele; dois mapas da lista com o
    mesmo nome (andares de um calabouço) levam o código junto, para não parecerem um só."""
    names = {r["map"]: ((name_of(r["map"]) if name_of else "") or r["map"]) for r in rows}
    seen = collections.Counter(names.values())
    return {m: ("%s [%s]" % (n, m) if seen[n] > 1 and n != m else n) for m, n in names.items()}


def map_text(r, name=None, short=False):
    """Um mapa da lista de by_map numa frase curta: "Nome 0,52% · 14/h"; `short` (a faixa do widget, estreita):
    o nome e só o número que ordena a lista, "Nome · 14/h" (ou "Nome · 0,52%" sem o tempo)."""
    hour = None
    if r["per_hour"] is not None:
        hour = _("%s/h") % dec("%.1f" % r["per_hour"] if r["per_hour"] < 100 else "%.0f" % r["per_hour"])
    if short:
        return "%s · %s" % (name or r["map"], hour or dec(pct(r["rate"])))
    text = "%s %s" % (name or r["map"], dec(pct(r["rate"])))
    return text + " · " + hour if hour else text


def best_map_line(rows, name_of=None):
    """A linha do melhor mapa na faixa do item, (texto, tom), ou None sem o que dizer (nenhum mapa com mil abates
    e o item no histórico). O nome do mapa vem primeiro: numa faixa estreita, é o número que fica de fora."""
    if not rows:
        return None
    names = map_names(rows, name_of)
    top = rows[0]
    if len(rows) == 1:
        if top["here"]:
            return _("Melhor mapa: só este tem mil abates no seu histórico"), "muted"
        return _("Melhor mapa: %s") % map_text(top, names[top["map"]], True), "muted"
    if top["here"]:
        return _("Este é o seu melhor mapa · 2º: %s") % map_text(rows[1], names[rows[1]["map"]], True), "good"
    return _("Melhor mapa: %s") % map_text(top, names[top["map"]], True), "fg"


def maps_line(rows, mode, name_of=None, top=6):
    """A linha dos melhores mapas do item na aba Drops da análise, o melhor primeiro: cada mapa com os itens por
    hora (quando o tempo de todos é conhecido) ou a taxa por abate. Curta, para caberem vários. "" sem mapa nenhum."""
    if not rows:
        return ""
    names = map_names(rows, name_of)
    bits = []
    for r in rows[:top]:
        v = r["per_hour"]
        bits.append("%s %s" % (names[r["map"]], dec("%.1f" % v if v < 100 else "%.0f" % v) if mode == "hour"
                               else dec(pct(r["rate"]))))
    head = (_("Melhores mapas no seu histórico (itens por hora): %s") if mode == "hour"
            else _("Melhores mapas no seu histórico (taxa por abate): %s"))
    text = head % " · ".join(bits)
    if len(rows) > top:
        text += " · +%d" % (len(rows) - top)
    return text


def pct(rate):
    """A taxa como o jogo escreve: 2 casas (0,01% é o passo das tabelas de drop), mais uma abaixo de 0,1%."""
    v = rate * 100.0
    return ("%.3f%%" if 0 < v < 0.0995 else "%.2f%%") % v      # (0,0996% é "0,10%", não "0,100%")


def count(v):
    """Uma contagem de quedas (pode vir repartida entre dois tipos de monstro): inteira."""
    return full(int(round(v)))


def lines(rep, mob_name="", wide=False):
    """O que a tela escreve para um item (rep = report(...)), [(texto, tom)]: a taxa de drop no mapa nesta gravação;
    o histórico do mapa (tom "good" e ▲: esta gravação está melhor que as outras; "bad" e ▼: pior; "muted" e ≈: a
    diferença cabe na sorte); o monstro que mais deixa o item cair, com a taxa dele. Sem mil abates no mapa: "Ainda
    sem informações" e quantos faltam. Os outros tons: "fg" e "muted". `wide`: há espaço para dizer o que é o ≈."""
    if rep is None:
        return []
    if rep["state"] != "ok":
        why = (_("Faltam %s abates neste mapa (%s de %s)") % (full(rep["need"]), full(rep["kills"]), full(MIN_KILLS))
               if rep["state"] == "wait" else _("Este item não caiu de um monstro à vista."))
        return [(_("Ainda sem informações"), "fg"), (why, "muted")]
    out = [(_("Taxa de drop %s · %s em %s abates") % (dec(pct(rep["rate"])), count(rep["falls"]), full(rep["kills"])),
            "fg")]
    old = rep["past"]
    if old is None:
        out.append((_("Histórico: nenhuma outra sessão neste mapa"), "muted"))
    else:
        n = old["sessions"]
        text = _("Histórico %s · %s") % (dec(pct(old["rate"])), _("1 sessão") if n == 1 else _("%d sessões") % n)
        if rep["better"] is None:
            mark, tone = " ≈" + ((" " + _("(diferença dentro da sorte)")) if wide else ""), "muted"
        else:
            mark, tone = (" ▲", "good") if rep["better"] else (" ▼", "bad")
        out.append((text + mark, tone))
    out.append((_("Mais dropou (%s · %s em %s): %s") % (dec(pct(rep["mob_rate"])), count(rep["mob_drops"]),
                                                       full(rep["mob_kills"]), mob_name or "?"), "muted"))
    return out


class Live:
    """A conta para a tela, fora da thread dela (numa gravação longa a conta leva décimos de segundo; o usuário pede
    o widget sem engasgo): get() devolve a última conta pronta (None enquanto a primeira não sai) e, se a gravação
    andou, começa outra numa thread, no máximo a cada REFRESH_S. `busy` diz se há uma a caminho (a tela olha de novo
    em instantes)."""

    def __init__(self):
        self.owner = None
        self.sig = None
        self.result = None
        self.at = 0.0
        self.busy = False

    def get(self, c, wait=False):
        if c is not self.owner:
            self.owner, self.sig, self.result, self.at = c, None, None, 0.0
        sig = (len(c.death_log), len(c.drops))
        now = time.monotonic()
        if sig != self.sig and not self.busy and (self.result is None or now - self.at >= REFRESH_S):
            self.busy = True
            args = (c, sig, list(c.death_log), list(c.drops), c.map_spans())
            if wait:
                self._run(*args)
            else:
                threading.Thread(target=self._run, args=args, daemon=True).start()
        return self.result

    def _run(self, c, sig, deaths, drops, spans):
        try:
            res = tally(c, deaths, drops, spans)
        except Exception:  # noqa: BLE001 - a faixa fica "sem informações"; a conta tenta de novo depois
            res = None
        if c is self.owner:
            if res is not None:
                self.result, self.sig = res, sig
            self.at = time.monotonic()
        self.busy = False
