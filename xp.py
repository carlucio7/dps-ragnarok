# -*- coding: utf-8 -*-
"""Estimativa da XP de base dos abates de quem grava.

O replay não grava a XP ganha: só a XP total no início de cada gravação (sessão, chunk 1015). A estimativa é

    XP de um abate = XP do monstro × penalidade de nível ÷ 100 (arredondada para baixo) × parte do dano × fator

- XP do monstro: data/mob_exp.json (rAthena, mais os monstros novos com a XP do Divine Pride).
- Penalidade de nível: a mesma tabela do rAthena e do Divine Pride (nível do monstro − nível do jogador).
- Parte do dano: quanto do dano no monstro foi de quem grava, entre os que bateram nele há pouco (SHARE_RECENT_MS),
  com o bônus por atacante (+5% para cada um a mais: ATTACKER_BONUS). A divisão igual do grupo não entra: nas gravações com ela ligada
  (ami2-calibragem, asdasdsa; 4 membros no mapa, 2 só seguindo) a XP exata bateu com a parte de quem grava sem
  dividir (real/estimativa 1,00 e 1,04) e não com ela dividida pelos do mapa (3,99 e 3,80). Fica anotada.
- EXP de MVP: o valor exato que o jogo manda (0x010b). É uma parte da XP do chefe (não vem por cima dela): quem
  leva o MVP recebe esse valor sem o bônus dos itens e o resto como abate, sem a tabela de nível (_mvp_deaths).
- Fator: [(1 + evento, VIP e Cetro) × (1 + itens e Njord) + manual e Kafra] × Milagre (dobra), medido com a
  XP exata que o servidor manda pela rede (ver BONUSES). Os bônus que aparecem como status (manual,
  Njord, Milagre, VIP...) são seguidos golpe a golpe; o que o replay não mostra (evento do servidor, algum item)
  vira uma correção sobre a lista, medida com XP exata: duas gravações seguidas do mesmo personagem (a XP no
  começo da seguinte) ou uma subida de nível no meio da gravação (o jogo manda o nível novo, e a XP de cada nível
  é conhecida). Gravações curtas não calibram, e cada medida pesa pela XP que ela cobre.
"""

import bisect
import datetime
import json
import os
import re
import statistics
import sys
import threading
import weakref

_DATA = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "data")

try:
    with open(os.path.join(_DATA, "mob_exp.json"), encoding="utf-8") as _f:
        MOB_EXP = {int(k): v for k, v in json.load(_f).items()}
except (OSError, ValueError):
    MOB_EXP = {}

# diferença (nível do monstro − nível do jogador) -> % da XP (a do rAthena e do iRO Wiki; o Petite 16+ níveis acima
# rende 434 = 1.086 × 40% nos bancos de dados). Um replay parecia mostrar 100% nos 16+ acima: eram Hodes contados
# como Petite pelo AID reaproveitado (_all_kills), e com o monstro certo a regra de 40% fecha
PENALTY_UP = ((16, 40), (15, 115), (14, 120), (13, 125), (12, 130), (11, 135), (10, 140), (9, 135), (8, 130),
              (7, 125), (6, 120), (5, 115), (4, 110), (3, 105))
PENALTY_DOWN = ((-31, 10), (-26, 35), (-21, 60), (-16, 85), (-11, 90), (-6, 95))
# Mapas em que o servidor não aplica a tabela de diferença de nível (nem o bônus do monstro acima, nem a penalidade
# do monstro abaixo): a Ilusão da Tartaruga. Medido no LATAM em 2026-12-07 dos dois lados: nível 249 em monstros de
# 157 a 162 pagou a XP cheia (2º andar, 5 espécies, 50 abates com a XP exata da rede; a tabela daria 10%), e nível 150
# a 152 nos mesmos monstros (5 a 12 acima; a tabela daria 115 a 140%) fechou a 1% sem a tabela e a 25% com ela, com
# abates nos dois andares. O rAthena marca TODAS as cavernas ilusionais assim (npc/re/mapflag/norenewalpenalty.txt),
# mas no LATAM as outras medidas aplicam a tabela: Gêmeas e Luanda dos dois lados (os mesmos 249: 10% exatos), Ursinho
# e Submarina (1º andar) no bônus do monstro acima. Sem medida, e por isso com a tabela: Lua, Gelo, Vampiro,
# Labirinto e o 2º andar da Submarina
NO_LEVEL_MOD = frozenset(("tur_d03_i", "tur_d04_i"))
# a próxima gravação começou até 3 min depois do fim desta. Parar e começar outra no jogo leva de 1,5 a 3 min (nome do
# arquivo, o resumo na tela...): com 1 min, nenhum reinício de calibração do usuário em 2026-11-18 media. Nos
# intervalos medidos, os abates fora da gravação somaram no máximo ~25 s de farm (até ~4% num trecho de 10 min).
CALIBRATE_GAP_S = 180
KILL_MAP_SHARE = 0.95         # a medida é do mapa que deu 95% da XP dos abates (o caminho pela cidade não conta)
CALIBRATE_MIN_KILLS = 3
CALIBRATE_MIN_MS = 10 * 60000  # trecho curto não calibra (30 s de gravação davam um fator 20% errado)...
CALIBRATE_MIN_FRAC = 0.01     # ...a não ser que já tenha rendido 1% do nível (o que vier primeiro)
CALIBRATE_KEEP = 60           # medidas guardadas por personagem (cada mapa usa as dele; a média pesa pela XP coberta)
# memória longa: valem as medidas de até 30 dias antes da mais nova (de qualquer personagem). O jogo muda a cada
# ~15 dias e os eventos duram um fim de semana ou um mês: quando uma medida nova discorda das antigas do mesmo mapa,
# as antigas desse mapa saem (o evento mudou)
CALIBRATE_FRESH_S = 30 * 86400
CHANGE_FIT = (0.12, 0.20)     # discordância que conta como mudança no mapa: trecho longo (150+ abates) e curto
#                              (eventos mudam 20% ou mais; abates divididos no grupo já fazem 8% de diferença)
CHANGE_LONG_KILLS = 150
BASE_SPREAD = 0.08            # o normal do personagem: os mapas que rendem até 8% acima do que rende menos
SERVER_RECENT_S = 24 * 3600   # XP acima da lista: as medidas do último dia em outros mapas dizem se é o mapa (detect_server)
STALE_S = 2 * 24 * 3600       # sem medida exata na faixa há mais que isto: a tela da XP sugere gravar de novo
LEARN_KEEP, LEARN_UNKNOWN = 1000, 300  # registro do que o programa aprende (para o relatório; arquivo próprio)
LEARN_DROP_RECS = 1000                 # gravações com drops guardadas no registro
LEARN_QUESTS = 500                     # recompensas de missão aprendidas guardadas no registro (para o relatório)
# efeitos de drop que o replay mostra em quem grava: Chiclete (CASH_RECEIVEITEM, com o %), bônus de drop por período
# (do item ou da conta, como o VIP e o Manual Kafra), EXP e drop, exclusivo
DROP_EFST = (252, 922, 938, 983, 1084, 1086, 1119)
DROP_ALONE_MS = 350           # o item cai até 0,3 s depois da morte: abate sem outra morte tão perto diz de quem caiu
PACE_MS = 10 * 60000          # o tempo até o nível usa o ritmo dos últimos 10 min de farm
WARMUP_MS, WARMUP_FRAC = 10 * 60000, 0.01   # a previsão só aparece depois de 10 min de farm ou 1% do nível
FARM_FRAC = 0.4               # o farm começa no 1º minuto que rende 40% do melhor minuto (antes: preparação)

# XP de cada nível nas classes 4 do LATAM: a tabela do rAthena até o nível 219 e, do 220 em diante, a do nível
# anterior × 1,22, arredondada para baixo (o rAthena usa × 1,14 aí). Conferido nos replays: sai exatamente o que o
# jogo mandou nos níveis 200, 201, 224 e do 240 ao 248. 250 é o máximo.
FOURTH_JOBS = set(range(4252, 4265)) | set(range(4278, 4282)) | set(range(4302, 4309)) | {4316}
TABLE_4TH_FROM = 220
MAX_LEVEL_4TH = 250


_BASE_EXP = None
_MAX_LEVEL = {}                  # {classe: nível máximo} da mesma tabela


def _base_exp():
    """{classe: {nível: XP}} da tabela do rAthena (data/base_exp.json, tools/build_base_exp.py), lida uma vez."""
    global _BASE_EXP
    if _BASE_EXP is None:
        _BASE_EXP = {}
        try:
            with open(os.path.join(_DATA, "base_exp.json"), encoding="utf-8") as f:
                for g in json.load(f).get("groups", []):
                    # o último nível vem com 999999999 (não há nível seguinte): fica de fora
                    levels = {int(k): int(v) for k, v in g.get("exp", {}).items()
                              if int(v) != 999999999 and int(k) < int(g.get("max") or 9999)}
                    for job in g.get("jobs", []):
                        _BASE_EXP[int(job)] = levels
                        if g.get("max"):
                            _MAX_LEVEL[int(job)] = int(g["max"])
        except (OSError, ValueError, TypeError, AttributeError):
            pass
    return _BASE_EXP


def max_level(job):
    """O nível máximo da classe: 250 nas 4ªs classes do LATAM (o rAthena já vai a 275), senão o da tabela do
    rAthena (99 nas classes 1 e 2, 200 nas 3ªs e na Doram). None para classe fora da tabela."""
    if job in FOURTH_JOBS:
        return MAX_LEVEL_4TH
    _base_exp()
    return _MAX_LEVEL.get(job)


def table_need(job, level):
    """XP do nível `level` (para chegar ao seguinte) pela tabela conhecida, ou None. As classes seguem a tabela do
    rAthena, que confere com o que o jogo manda (classe 2 no 76, 3ª classe do 134 ao 190, 4ª classe no 200 e no
    201), menos onde o ROLatam ainda não reduziu a XP: as classes 1 e 2 do 79 ao 98 (já gravadas no
    data/base_exp.json, tools/build_base_exp.py) e a 4ª classe a partir do 220: cada nível pede 22% a mais que o
    anterior."""
    table = _base_exp().get(job, {})
    if job in FOURTH_JOBS:
        if level >= MAX_LEVEL_4TH:
            return None
        if level >= TABLE_4TH_FROM:
            need = table.get(TABLE_4TH_FROM - 1)
            for _i in range(level - TABLE_4TH_FROM + 1):
                need = need * 122 // 100 if need else None
            return need
    return table.get(level)


def penalty(diff):
    for d, rate in PENALTY_UP:
        if diff >= d:
            return rate
    for d, rate in PENALTY_DOWN:
        if diff <= d:
            return rate
    return 100


def level_mod(diff, mapname=None):
    """% da XP do monstro pela diferença de nível num abate no mapa `mapname`: a tabela (penalty), ou 100 nos mapas
    que não a aplicam (NO_LEVEL_MOD)."""
    if mapname and map_key(mapname) in NO_LEVEL_MOD:
        return 100
    return penalty(diff)


def _level_mods(c):
    """(instante, diferença de nível) -> % da XP do monstro no mapa em que quem grava estava naquele instante (o
    mapa como em _map_at)."""
    spans = sorted(c.map_spans()) if hasattr(c, "map_spans") else []
    flat = [map_key(m) in NO_LEVEL_MOD for _s, _e, m in spans]
    base = map_key(getattr(c, "map", None) or getattr(getattr(c, "session", None), "map", None)) in NO_LEVEL_MOD
    if not base and True not in flat:
        return lambda t, diff: penalty(diff)
    starts = [s for s, _e, _m in spans]

    def mod(t, diff):
        i = bisect.bisect_right(starts, t) - 1
        return 100 if (flat[i] if i >= 0 else base) else penalty(diff)
    return mod


_CACHE = {}


def _names_version():
    try:
        import clientdata
        return clientdata.NAMES.version
    except Exception:  # noqa: BLE001
        return 0


def _kill_state(c):
    """Os abates da gravação, refeitos só quando chega algo novo. O dano em cada monstro é somado aos poucos (só
    os golpes que ainda não entraram): numa sessão longa, reler todos os golpes a cada desenho travava o widget."""
    st = _life_state(c)
    sig = (c.version, len(c.death_log), len(c.hits), repr(getattr(c, "members_over", None)))
    if st["sig"] != sig:
        st["sig"] = sig
        st["res"] = _all_kills(c, st["life"])
        times = st["times"] = [r["t"] for r in st["res"][0]]
        st["ordered"] = all(a <= b for a, b in zip(times, times[1:]))
    return st


def loot_mine(c, kill):
    """O item que caiu do monstro da morte `kill` (a posição dela em c.death_log) é de quem grava? No jogo a
    prioridade para pegar o item é de quem mais bateu no monstro. True: quem grava bateu e ninguém bateu mais;
    False: outro jogador bateu mais (ou só os outros bateram); None: não se viu ninguém bater, não dá para saber."""
    st = _life_state(c)
    mine, top = st["loot"].get(kill) or (0, 0)
    log = c.death_log
    extra = (getattr(c, "off_life", None) or {}).get(log[kill]) if 0 <= kill < len(log) else None
    if extra:                            # monstro fora do filtro "Contar dano em": só se sabe o seu dano e o de todos
        mine, top = mine + extra[0], max(top, extra[1] - extra[0])
    if mine <= 0 and top <= 0:
        return None
    return mine > 0 and mine >= top


def _life_state(c):
    """O dano somado por vida de cada monstro (_lives), em dia com os golpes e as mortes que chegaram."""
    st = _CACHE.get("k")
    hits, deaths = c.hits, c.death_log
    first = hits[0] if hits else None
    names = _names_version()
    if (st is None or st["c"]() is not c or st["n"] > len(hits) or st["nd"] > len(deaths)
            or (st["n"] and st["first"] is not first) or st["names"] != names):
        st = _CACHE["k"] = dict(c=weakref.ref(c), n=0, nd=0, first=first, mine={}, total={}, life={}, loot={},
                                sig=None, res=([], 0), times=[], ordered=True, names=names)
    _lives(c, st)
    return st


def _lives(c, st):
    """Soma o dano por vida de cada monstro: o jogo reaproveita o AID (o monstro que renasce e, depois de trocar de
    mapa, um outro qualquer), então cada morte fecha a soma daquele AID e o próximo começa do zero. Golpes e mortes
    que ainda não entraram, em ordem de tempo (o golpe que matou vem antes da morte no mesmo instante):
    st["life"][índice da morte em c.death_log] = (dano de quem grava, dano de todos, dano do grupo, atacantes, quem deu
    o último golpe) na vida que acabou nela, só de quem bateu nos últimos SHARE_RECENT_MS antes da morte (o servidor
    só divide a XP com esses; sem ninguém nesse tempo, de todos).
    st["loot"][índice da morte] = (dano de quem grava, o maior dano de outro atacante) na vida inteira: de quem é
    o item que o monstro deixou cair (loot_mine)."""
    hits, deaths = c.hits, c.death_log
    i, j, nh, nd = st["n"], st["nd"], len(hits), len(deaths)
    if i >= nh and j >= nd:
        return
    life, me = st["life"], c.me
    per = st.setdefault("per", {})        # monstro -> {atacante: [dano, último golpe, do grupo?, de quem grava?]}
    last = st.setdefault("last", {})      # quem deu o último golpe em cada monstro: quem matou (o Milagre dele vale)
    party = c.party
    ents = c.entities
    while i < nh or j < nd:
        if j >= nd or (i < nh and hits[i].t <= deaths[j][0]):
            h = hits[i]
            i += 1
            if h.dmg > 0:
                d = h.dst
                # cada jogador conta como um atacante; o homúnculo conta à parte (no rAthena ele tem a linha dele)
                e = ents.get(h.raw)
                key = ("h", h.src) if e is not None and e.kind == "homun" else h.src
                rows = per.get(d)
                if rows is None:
                    rows = per[d] = {}
                row = rows.get(key)
                if row is None:
                    row = rows[key] = [0, 0, h.src == me or h.src in party, h.src == me]
                row[0] += h.dmg
                row[1] = h.t
                last[d] = h.src
        else:
            t, aid = deaths[j]
            every = list((per.pop(aid, None) or {}).values())
            rows = [r for r in every if t - r[1] <= SHARE_RECENT_MS] or every
            life[j] = (sum(r[0] for r in rows if r[3]), sum(r[0] for r in rows), sum(r[0] for r in rows if r[2]),
                       len(rows), last.pop(aid, None))
            if every and "loot" in st:
                st["loot"][j] = (sum(r[0] for r in every if r[3]), max([r[0] for r in every if not r[3]] or [0]))
            j += 1
    st["n"], st["nd"], st["first"] = nh, nd, (hits[0] if hits else None)


def kills(c, rng=None):
    """Abates em que quem grava bateu: (linhas, abates sem XP conhecida).
    linha: t, aid, mob, name, lv, share (parte do dano), pen (%), xp (sem o fator)."""
    st = _kill_state(c)
    if rng is None:
        return st["res"]
    rows = st["res"][0]
    if st["ordered"]:
        rows = rows[bisect.bisect_left(st["times"], rng[0]):bisect.bisect_right(st["times"], rng[1])]
    else:
        rows = [r for r in rows if rng[0] <= r["t"] <= rng[1]]
    return rows, sum(1 for r in rows if r["xp"] is None)


def level_at(c, t):
    """Nível de base de quem grava no instante t (o do começo, mais as subidas no meio da gravação)."""
    lv = c.session.base_level or 1
    for when, new in getattr(c, "level_ups", ()):
        if when <= t:
            lv = new
    return lv


def _same_map(a, b):
    """Os dois nomes são do mesmo mapa? Sem diferença de maiúsculas, e a instância conta (0q81@ch_t não é 0q83@ch_t);
    só quando um dos dois vem sem a instância (o nome de base) vale o mapa de base."""
    if not a or not b:
        return False
    a, b = a.strip().lower(), b.strip().lower()
    return a == b or (("@" in a) != ("@" in b) and map_key(a) == map_key(b))


def _party_sign(c, aid, lo, hi):
    """Algum sinal do membro `aid` em [lo, hi)? Sinal: a vida e a posição no minimapa (party_seen), que o jogo só manda
    dos membros que estão no mapa de quem grava. O personagem visto na tela não conta: quem ainda não entrou no grupo
    também aparece (no hgftb nqy, um jogador farmava no mapa antes de entrar no grupo aos 37:48)."""
    ts = (getattr(c, "party_seen", None) or {}).get(aid)
    if not ts:
        return False
    j = bisect.bisect_left(ts, lo)
    return j < len(ts) and ts[j] < hi


def member_on_map(c, aid, t, span):
    """O membro `aid` do grupo está no mapa de quem grava em t? `span` = (início, fim, mapa) do trecho de quem grava
    nesse mapa. Vale o mapa que a lista do grupo dava para ele em t (party_maps): o retrato do grupo no cabeçalho da
    gravação (o mapa de cada membro e quem está offline, desde o instante 0: rrf.party_at_start) e as atualizações que
    o jogo manda a todo o grupo a cada troca de mapa, entrada ou saída do jogo de qualquer membro. Parado ou longe, o
    membro no mesmo mapa conta (o leech fica minutos sem mandar posição nem vida). Depois de uma entrada da lista os
    sinais não valem: logo depois de trocar de mapa o jogo manda a posição do membro no mapa NOVO a todo o grupo.
    Sem lista nenhuma até t (gravação sem o retrato), o membro que deu sinal no trecho antes da primeira entrada dele
    na lista já estava lá desde o começo do trecho (quem chega a um mapa entra na lista). Com o retrato no cabeçalho,
    quem não estava nele entrou no grupo depois (no aaaaaaa.rrf um sinal chegava ms antes da entrada na lista e o
    membro contava desde o começo do trecho). Só jogadores: os espíritos do Mestre Elemental (Ardor, Serpens...) mandam
    a vida ao grupo (0x080e) como um membro, e no mesmo replay contavam 3 a mais no mapa."""
    e = c.entities.get(aid)
    if e is not None and e.kind != "pc":
        return False
    s0, s1, here = span
    log = (getattr(c, "party_maps", None) or {}).get(aid) or ()
    i = bisect.bisect_right([tt for tt, _m in log], t) - 1
    if i >= 0:
        return _same_map(log[i][1], here)
    if getattr(c, "roster_at_start", False):
        return False
    return _party_sign(c, aid, s0, min(s1 + 1, log[0][0]) if log else s1 + 1)


def party_on_map(c, t, where=None, raw=False):
    """Quantos do grupo estão no mapa de quem grava no instante t, contando quem grava (1 sem grupo), até 12. A divisão
    igual vale para todos os membros que estão no mesmo mapa (o usuário, teste54: "Os outros jogadores só precisam
    estar no mesmo mapa para a XP ser dividida"); member_on_map diz quem está. `where`: o mapa, se não for o da
    gravação em t."""
    span = None
    for sp in c.map_spans():
        if sp[0] <= t:
            span = sp
        else:
            break
    if span is None:
        return 1
    if where is not None:
        span = (span[0], span[1], where)
    over = None if raw else getattr(c, "members_over", None)
    if over and map_key(span[2]) in over:
        return max(1, min(over[map_key(span[2])], EVEN_MAX))       # a pessoa corrigiu quantos recebem (teste65)
    n = 1 + sum(1 for aid in getattr(c, "party", ()) if aid != c.me and member_on_map(c, aid, t, span))
    return min(n, EVEN_MAX)


# A EXP de MVP (aviso 0x010b) chega junto da morte do chefe: até este tanto de distância é a mesma morte
MVP_NEAR_MS = 1500
# ...e os dois ganhos de XP de base do chefe (o do MVP e o do abate) vêm logo depois do aviso, nesta ordem
MVP_GAIN_MS = 300


def _mvp_match(c):
    """[(instante do aviso de EXP de MVP, valor, índice em c.death_log da morte do chefe)], na ordem dos avisos. Com
    várias mortes ao lado (as crias somem com o chefe), é a do monstro de maior XP na tabela.
    Medido em 2026-12-14 com a XP exata de 22 chefes de 14 espécies (Hatii, Rainha Scaraba, Pesar Noturno,
    Besouro-Ladrão Dourado, Kiel-D-01, RSX-0806, Bijou, Fofinho, Espadachim Anônima, Miragem de Amdarais, Senhor dos
    Orcs e chefes de instância), todos 31 níveis ou mais abaixo de quem matou: o servidor paga dois ganhos de XP de
    base no mesmo instante. O do MVP é o valor do aviso × [(1 + g) + p], sem o bônus dos itens e do Njord (k: 5% e
    10% nas sessões medidas). O do abate é (XP da tabela − o valor do aviso) × [(1 + g)(1 + k) + p], inteiro: a
    tabela de nível, que daria 10%, não entra. O aviso é 50% da XP da tabela na maioria (20% no Bijou, 40% na
    Espadachim Anônima) e traz o bônus de atacantes junto (52,5% com dois batendo). O programa contava o chefe pela
    tabela de nível e somava o aviso inteiro por cima, com k: até 10 vezes a menos para quem mata chefe fraco, 50%
    a mais para quem mata no nível dele. Não medido: o chefe mais forte que quem mata, e a parte de quem bate sem
    levar o MVP (segue como estava)."""
    told = getattr(c, "mvp_exp", None)
    if not told:
        return ()
    deaths = c.death_log
    # o chefe morre antes do aviso: passado o tempo de casar, as mortes novas não mudam mais nada
    key = (len(told), len(deaths) if c.now - told[-1][0] <= MVP_NEAR_MS else -1)
    hit = getattr(c, "_mvp_hit", None)
    if hit is not None and hit[0] == key:
        return hit[1]
    who = getattr(c, "death_who", None) or {}
    times = [t for t, _a in deaths]
    out, used = [], set()
    for tp, v in told:
        if v <= 0:
            continue
        best = None
        for j in range(bisect.bisect_left(times, tp - MVP_NEAR_MS), bisect.bisect_right(times, tp + MVP_NEAR_MS)):
            if j in used:
                continue
            t, aid = deaths[j]
            e = c.entities.get(aid)
            kind, job = who.get((t, aid)) or ((e.kind, e.job) if e is not None else (None, None))
            if kind != "mob":
                continue
            data = MOB_EXP.get(job) or LEARNED_MOBS.get(job)
            score = (data[1] if data else 0, -abs(t - tp))
            if best is None or score > best[0]:
                best = (score, j)
        if best is not None:
            used.add(best[1])
            out.append((tp, v, best[1]))
    c._mvp_hit = (key, out)
    return out


def _mvp_deaths(c):
    """{índice da morte em c.death_log: EXP de MVP que o jogo avisou por ela} (_mvp_match)."""
    return {j: v for _tp, v, j in _mvp_match(c)}


def _mvp_gain_kill(c, match, took, t):
    """A morte do chefe, (t, aid), para um ganho de XP de base que chegou logo depois do aviso de MVP dele: os dois
    primeiros (o do MVP e o do abate). None para os outros ganhos. O leitor casa cada ganho com a morte mais antiga
    ainda sem XP: o ganho do MVP ficava com o chefe (ou com uma cria dele) e o do abate sobrava sem morte, na conta
    de "XP sem abate ao lado". `took`: {índice do aviso: ganhos já dados a ele}."""
    for i in range(len(match) - 1, -1, -1):
        tp, _v, j = match[i]
        if tp > t:
            continue
        if t - tp > MVP_GAIN_MS:
            break
        if took.get(i, 0) < 2:
            took[i] = took.get(i, 0) + 1
            return tuple(c.death_log[j])
    return None


def mvp_part(a):
    """Quanto do fator de um abate vale para a EXP de MVP, com os bônus `a` do instante (parts_at): ela vem sem o
    bônus dos itens e do Njord (k)."""
    g1, p1 = 1.0 + a["g"] / 100.0, a["p"] / 100.0
    return (g1 + p1) / (g1 * (1.0 + a["k"] / 100.0) + p1)


def _all_kills(c, life=None):
    """As linhas dos abates. `life`: {índice da morte: (dano de quem grava, dano de todos) na vida que acabou nela},
    se já somado (_kill_state). O monstro de cada abate é o que tinha o AID na hora da morte (c.death_who): com o
    AID reaproveitado depois de trocar de mapa, 28 Hodes de um replay viravam Petites (e a XP saía 40% da certa)."""
    if life is None:
        st = dict(n=0, nd=0, mine={}, total={}, life={})
        _lives(c, st)
        life = st["life"]
    who = getattr(c, "death_who", None) or {}
    off = getattr(c, "off_life", None) or {}
    rows, unknown = [], 0
    share_at = getattr(c, "share_at", None)
    seen_lv = getattr(c, "mob_levels", None) or {}
    mod = _level_mods(c)
    mvp_of = _mvp_deaths(c)
    for j, (t, aid) in enumerate(c.death_log):
        e = c.entities.get(aid)
        kind, job = who.get((t, aid)) or ((e.kind, e.job) if e is not None else (None, None))
        if kind != "mob" or c.is_friendly(aid):
            continue
        own, everyone, party_dmg, attackers, killer = (tuple(life.get(j, ())) + (0, 0, 0, 0, None))[:5]
        extra = off.get((t, aid))
        if extra:                        # monstros fora do filtro "Contar dano em": o abate vale XP do mesmo jeito
            own, everyone, party_dmg = own + extra[0], everyone + extra[1], party_dmg + extra[0]
        even = 1 if share_at is not None and share_at(t) == 1 else 0   # divisão igual ligada
        if not everyone or not (party_dmg if even else own):
            continue                     # na divisão igual vale o abate do grupo, mesmo sem golpe de quem grava
        bonus = 1.0 + ATTACKER_BONUS * (min(max(attackers, 1), ATTACKER_MAX) - 1)
        n_map = 1
        if even:                         # a parte do grupo, com 20% a mais por membro, dividida pelos do mapa
            n_map = party_on_map(c, t)
            share = party_dmg / float(everyone) * bonus * (1.0 + EVEN_BONUS * (n_map - 1)) / n_map
        else:
            share = own / float(everyone) * bonus
        if e is not None and e.job == job:
            name = c.name_of(aid)
        else:                            # o AID agora é de outra coisa: o nome do que morreu (o do jogo, teste72)
            from i18n import _
            name = (c.job_name(job) if hasattr(c, "job_name") else meter_name(job)) or _("Monstro %d") % job
        data = MOB_EXP.get(job)
        learned = False
        if not data and job in LEARNED_MOBS:      # o que este PC aprendeu com a XP exata da rede (net_learn_mobs)
            data, learned = LEARNED_MOBS[job], True
        if not data:                     # sem dado; XP 0 = o monstro não dá XP (instância, desafio...)
            unknown += 1
            rows.append(dict(t=t, aid=aid, mob=job, name=name, lv=None, share=share, pen=None, xp=None,
                             attackers=attackers, even=even, part=own / float(everyone), members=n_map, killer=killer))
            if mvp_of and mvp_of.get(j):
                rows[-1]["mvp"] = mvp_of[j]
            continue
        # o nível que o jogo mandou quando o monstro apareceu vale mais que o da tabela: o servidor conta a penalidade
        # por ele, e há monstro que o LATAM tem com outro nível (os Ursinhos da Ilusão: 160 no jogo, 155 no rAthena)
        lv = seen_lv.get(job) or data[0]
        told = mvp_of.get(j) if mvp_of else None
        if told:                         # o chefe de quem levou o MVP: sem a tabela de nível, e o aviso sai da XP dele
            pen = 100
            base_xp = max(0.0, data[1] - told / bonus) * share
        else:
            pen = mod(t, lv - level_at(c, t))         # a tabela, ou 100 no mapa que não a aplica (NO_LEVEL_MOD)
            base_xp = (data[1] * pen // 100) * share
        rows.append(dict(t=t, aid=aid, mob=job, name=name, lv=lv, share=share, pen=pen,
                         xp=base_xp, attackers=attackers, even=even, part=own / float(everyone),
                         members=n_map, killer=killer, learned=learned))
        if told:
            rows[-1]["mvp"] = told
    return rows, unknown


# O primeiro passo do fator (o Milagre e o alvo da Oposição) é de quem matou e vale para a XP inteira do monstro,
# antes de ela ser dividida: no rAthena (mob_dead) é o bônus "comum à divisão normal e à do grupo", da Bênção Estelar
# de quem deu o golpe final. O usuário (teste70): "o Mestre estelar procou milagre ... e a xp do grupo todo dobrou";
# no replay 0205 o status 160 ligou no Mestre Celestial aos 16,95 min, e com ele os dois trechos medidos do Cardeal
# fecham no mesmo fator (2,50 e 2,59; sem ele, 2,24 de diferença entre os dois). Só na divisão igual: na individual o
# LATAM paga o abate dividido de um jeito que ainda não se sabe, e ali fica como era (o de quem grava).
MIRACLE_EFST = 160


def party_miracles(c):
    """{aid: [(início, fim)]} do Milagre (status 160) nos outros jogadores: o jogo manda o status de quem está perto.
    Lido aos poucos (os acabados uma vez só). A morte não tira o Milagre: o medidor fecha os status de quem morre, e aí
    vale o "acabou" que veio depois ou a hora inteira."""
    st = _CACHE.get("pmir")
    log = c.status_log
    if st is None or st["c"]() is not c or st["n"] > len(log):
        st = _CACHE["pmir"] = dict(c=weakref.ref(c), n=0, done=[])
    done = st["done"]
    for i in range(st["n"], len(log)):
        a, ef, s, e = log[i]
        if ef == MIRACLE_EFST and a != c.me:
            done.append((a, s, e))
    st["n"] = len(log)
    after = getattr(c, "status_after", None) or {}
    died = getattr(c, "_died_with", None) or {}
    lens = getattr(c, "status_len", None) or {}
    out = {}
    for a, s, e in done:
        end = after.get((a, MIRACLE_EFST, s))
        if end is None and died.get((a, MIRACLE_EFST)) == s:
            ln = lens.get((a, MIRACLE_EFST, s))       # fechado pela morte, sem o "acabou" ainda: segue valendo
            end = min(c.now, s + ln) if ln else c.now
        out.setdefault(a, []).append((s, e if end is None else end))
    for (a, ef), v in list(c.status_on.items()):
        if ef == MIRACLE_EFST and a != c.me:
            out.setdefault(a, []).append((v[0], c.active_end((a, ef), v[0])))
    return out


def kill_first(c, r, sets, pm=None, forced=None):
    """O primeiro passo do fator (%) de um abate que outro jogador matou na divisão igual do grupo: o Milagre dele
    (o % do Milagre da lista) ou 0; None = o de quem grava (o Milagre e o alvo da Oposição dele, como sempre). As
    marcas da Oposição dos outros não aparecem na gravação. `forced`: o Milagre trocado no simulador (("on", %) ou
    ("off",))."""
    k = r.get("killer")
    if not r.get("even") or k is None or k == c.me:
        return None
    if forced:
        return float(forced[1]) if forced[0] == "on" else 0.0
    st = sets.get("miracle") or {}
    if not st.get("on", True):
        return 0.0
    for s, e in (party_miracles(c) if pm is None else pm).get(k, ()):
        if s <= r["t"] <= e:
            return float(st.get("pct", 100.0))
    return 0.0


def by_monster(rows):
    """Resumo por monstro: nome, nível, abates, % de penalidade, XP sem o fator (desconhecida = None)."""
    agg = {}
    for r in rows:
        a = agg.get(r["mob"])
        if a is None:
            a = agg[r["mob"]] = dict(key=r["mob"], name=r["name"], lv=r["lv"], kills=0, pen=r["pen"],
                                     xp=0.0 if r["xp"] is not None else None)
        a["kills"] += 1
        if a["xp"] is not None and r["xp"] is not None:
            a["xp"] += r["xp"]
    return sorted(agg.values(), key=lambda a: (-(a["xp"] or 0), -a["kills"]))


def _seconds(when):
    try:
        return datetime.datetime(*when).timestamp()
    except (TypeError, ValueError, OverflowError):
        return None


def need(c, cfg, level):
    """XP do nível `level` para quem grava: a que o jogo mandou no começo da gravação, a que ele mandou em outra
    gravação dessa classe (cfg["xp_levels"]) ou a da tabela conhecida, nessa ordem: o que veio do jogo vale mais
    que a tabela (a do rAthena já errou no ROLatam). None se não se sabe."""
    ses = c.session
    if getattr(c, "xp_needs", None):
        sent = net_needs(c).get(level)    # a rede: o servidor manda a XP do nível a cada mapa carregado
        if sent:
            return sent
    if level == ses.base_level and ses.next_exp:
        return ses.next_exp
    seen = ((cfg or {}).get("xp_levels") or {}).get(str(ses.job), {}).get(str(level))
    if isinstance(seen, (int, float)) and 0 < seen < 999999999:
        return seen
    return table_need(ses.job, level)


# --- XP exata da captura de rede -----------------------------------------------------------------------------
# O replay do jogo não guarda a XP (só a do começo da gravação). Na rede o servidor avisa cada ganho (0x0acc: quanto
# entrou, no mesmo instante da morte do monstro) e a barra (0x0acb: a XP no nível a cada ganho, e a XP do nível
# inteiro a cada mapa carregado). Numa sessão da captura de rede (meter.Combat.net) a tela da XP deixa de estimar:
# o total, o ritmo e a posição no nível são os do servidor, missões e abates do grupo incluídos. As contas da
# calibração (calib_list, com xp_locked) seguem pela lista: é a diferença entre a lista e o real que elas medem, e
# na rede o real é exato em qualquer trecho, sem precisar subir de nível nem digitar leituras.
QUEST_GAIN_MS = 1500          # ganho sem abate ao lado, até isto de uma entrega de missão: é a recompensa dela
# A XP exata da rede calibra a lista de bônus (as medidas guardadas por mapa) e ensina missões e monstros só na sessão
# que começou com o personagem entrando no jogo (net_trusted): aí o programa conhece o equipamento e os efeitos desde
# o primeiro instante, como num replay. Na sessão pega no meio do jogo ele não sabe o que está vestido nem o Milagre
# que já estava ligado (o servidor reenvia quase todos os efeitos a cada mapa carregado, mas nunca o Milagre), e a
# lista sem eles daria uma medida de 2x ou 3x que estragaria a previsão das gravações comuns: ali a rede só mostra a
# XP exata.
NET_CALIBRATE = True
NET_RATIO_OK = (0.6, 1.6)     # real ÷ lista do trecho fora disto: falta algo grande na lista; fica só no registro
NET_STEADY = 1.15             # os terços do trecho discordam mais que isto entre si: a medida entra como frágil
NET_PASSIVE = 0.02            # XP sem abate de quem joga acima disto dos abates: o trecho conta como de grupo
NET_QUEST_WAIT_MS = 3000      # a recompensa grande vem em parcelas: a missão só é aprendida depois disto da entrega
NET_QUEST_CLEAR_MS = 60000    # XP do grupo chegando a menos disto da entrega: a recompensa não dá para separar
NET_QUEST_FIT = 0.01          # a recompensa exata confere com a conhecida até isto
NET_MOB_MIN = 5               # abates sozinho de um monstro sem XP na tabela para o programa aprender a XP dele
NET_MOB_SPREAD = 0.01         # ...todos a 1% uns dos outros
NET_MOB_RATIO = 0.05          # ...e com a lista fechando a 5% nos monstros conhecidos da sessão (ou sem nenhum)
# {monstro: [nível, XP]} que este PC aprendeu com a XP exata da rede (cfg["xp_mobs"], net_learn_mobs): só os que a
# tabela do programa não tem. As linhas desses abates levam learned=True (não entram na conferência da lista)
LEARNED_MOBS = {}


def use_learned(cfg):
    """Carrega a tabela aprendida da configuração (o widget chama ao abrir; net_learn_mobs, quando ela muda)."""
    new = {}
    for k, v in ((cfg or {}).get("xp_mobs") or {}).items():
        try:
            mob, lv, base = int(k), int(v[0]), int(v[1])
        except (TypeError, ValueError, IndexError):
            continue
        if not MOB_EXP.get(mob) and lv > 0 and base >= 0:
            new[mob] = [lv, base]
    if new != LEARNED_MOBS:
        LEARNED_MOBS.clear()
        LEARNED_MOBS.update(new)
        _CACHE.pop("k", None)             # as linhas dos abates são refeitas com a tabela nova
        _CACHE.pop("m", None)


def net_trusted(c):
    """A lista de bônus vale desde o primeiro instante desta sessão da rede (equipamento e efeitos conhecidos)? Só na
    que começou com o personagem entrando no jogo; a pega no meio do jogo só mostra a XP exata."""
    return bool(getattr(c, "net", False) and getattr(c, "net_fresh", False) and getattr(c, "xp_gains", None))


def net_exact(c, cfg=None):
    """A gravação veio da captura de rede e trouxe a XP exata, e esta conta pode usá-la? (As da calibração não.)"""
    if not getattr(c, "net", False) or not getattr(c, "xp_gains", None):
        return False
    cfg = cfg or {}
    return "xp_locked" not in cfg and cfg.get("xp_net", True) is not False


def _net_state(c):
    """As somas da XP exata, refeitas só com o que chegou de novo: dict(times [t de cada ganho de base], acc [soma
    até ele], by_kill {(t da morte, aid): XP}, kills [(t da morte, aid, XP)] na ordem em que chegaram, ktimes [t de
    cada uma], other [(t, XP) sem abate ao lado])."""
    st = getattr(c, "_net_xp", None)
    n = len(c.xp_gains)
    if st is None or st["n"] > n:
        st = c._net_xp = dict(n=0, times=[], acc=[], by_kill={}, kills=[], ktimes=[], other=[])
    if st["n"] < n:
        total = st["acc"][-1] if st["acc"] else 0
        times, acc, by, other = st["times"], st["acc"], st["by_kill"], st["other"]
        klist, ktimes = st["kills"], st["ktimes"]
        match = _mvp_match(c)
        took, free = st.setdefault("mvp_took", {}), st.setdefault("mvp_free", [])
        for row in c.xp_gains[st["n"]:n]:
            t, amount, var = row[0], row[1], row[2]
            kill = row[4] if len(row) > 4 else None
            if var != 1:                          # 2 = XP de classe
                continue
            if match and amount > 0:              # os dois ganhos do chefe (o do MVP e o do abate) são da morte dele
                boss = _mvp_gain_kill(c, match, took, t)
                if boss is not None:
                    if kill is not None and kill != boss:
                        free.append(kill)         # a morte que o leitor gastou com este ganho volta a esperar o dela
                    kill = boss
                elif kill is None and free:
                    while free and t - free[0][0] > MVP_GAIN_MS:
                        del free[0]
                    if free:
                        kill = free.pop(0)
            total += amount
            times.append(t)
            acc.append(total)
            if kill is not None:
                by[kill] = by.get(kill, 0) + amount
                klist.append((kill[0], kill[1], amount))
                ktimes.append(kill[0])
            else:
                other.append((t, amount))
        st["n"] = n
    return st


def net_gain(c, t0=None, t1=None):
    """XP de base que o servidor avisou no trecho [t0, t1] (a gravação inteira sem os limites)."""
    st = _net_state(c)
    times, acc = st["times"], st["acc"]
    if not times:
        return 0
    hi = bisect.bisect_right(times, t1) if t1 is not None else len(times)
    lo = bisect.bisect_left(times, t0) if t0 is not None else 0
    return (acc[hi - 1] if hi else 0) - (acc[lo - 1] if lo else 0)


def _deliveries(c):
    """[(t, missão)] das entregas de quem joga que pagam XP, em ordem: as missões concluídas (as de espera, que só
    acabam, não) e as entregas sem missão (handins)."""
    out = [(t, q) for t, q in getattr(c, "quests_done", ()) if not quest_wait(q)]
    out += [(t, q) for t, q, _i in handins(c)]
    out.sort()
    return out


def net_other(c, rng=None):
    """Os ganhos sem abate ao lado no recorte: ([(t, XP)] de missões entregues, [(t, XP)] do resto: abates do grupo
    fora da tela, prêmios). O servidor não diz de onde a XP veio (o campo de origem do aviso vem sempre 0, até nas
    missões): quem separa é o programa, pela morte vista ao lado do ganho e pela entrega ao lado dele."""
    other = _net_state(c)["other"]
    if rng is not None:
        other = [g for g in other if rng[0] <= g[0] <= rng[1]]
    if not other:
        return [], []
    done = [t for t, _q in _deliveries(c)]
    quest, rest = [], []
    for t, x in other:
        i = bisect.bisect_left(done, t - QUEST_GAIN_MS)
        (quest if i < len(done) and done[i] <= t + QUEST_GAIN_MS else rest).append((t, x))
    return quest, rest


def _quest_pay(c, gains):
    """{instante da entrega: XP} das recompensas de missão `gains` ([(t, XP)], de net_other). Cada uma vai para a
    última entrega até ela: a recompensa chega junto da saída da missão da lista, e as grandes vêm em parcelas nos
    milissegundos seguintes (o Jantar do Diabo paga em 20 de uma vez). Sem entrega antes, para a primeira depois."""
    times = sorted({t for t, _q in _deliveries(c)})
    pay = {}
    for t, x in gains:
        i = bisect.bisect_right(times, t) - 1
        if i >= 0 and t - times[i] <= QUEST_GAIN_MS:
            td = times[i]
        elif i + 1 < len(times) and times[i + 1] - t <= QUEST_GAIN_MS:
            td = times[i + 1]
        else:
            continue
        pay[td] = pay.get(td, 0.0) + x
    return pay


def _net_farm(c, rng=None):
    """[(t, XP)] dos ganhos de farm da rede no recorte, em ordem: os abates e o que veio sem abate ao lado (o grupo
    matando longe de quem só recebe); as recompensas de missão não."""
    st = _net_state(c)
    kt, kl = st["ktimes"], st["kills"]
    lo = bisect.bisect_left(kt, rng[0]) if rng is not None else 0
    hi = bisect.bisect_right(kt, rng[1]) if rng is not None else len(kt)
    out = [(t, x) for t, _a, x in kl[lo:hi]] + net_other(c, rng)[1]
    out.sort()
    return out


def net_needs(c):
    """{nível: XP do nível inteiro} que o servidor mandou nesta sessão (0x0acb, a cada mapa carregado e a cada
    subida: o aviso vem junto com a subida, então vale o nível de logo depois dele)."""
    needs = getattr(c, "xp_needs", None)
    if not needs or not c.session.base_level:
        return {}
    hit = getattr(c, "_net_needs", None)
    key = (len(needs), len(getattr(c, "level_ups", ())), c.session.base_level)
    if hit is None or hit[0] != key:
        hit = c._net_needs = (key, {level_at(c, t + 250): nd for t, nd in needs if 0 < nd < 999999999999})
    return hit[1]


def level_of_need(nd, job=None):
    """O nível cuja XP inteira é `nd`, pelas tabelas conhecidas (da classe, ou de qualquer uma quando todas as que
    têm esse valor concordam). None se não dá para dizer. Numa sessão da rede pega no meio do jogo é assim que o
    nível aparece para quem está sem grupo (o servidor manda a XP do nível, não o nível)."""
    found = set()
    jobs = [job] if job else list(_base_exp()) + [4252]
    for j in jobs:
        top = max_level(j) or 0
        for lv in range(1, top):
            if table_need(j, lv) == nd:
                found.add(lv)
                break
    return found.pop() if len(found) == 1 else None


def _net_anchors(c):
    """Os pontos de XP exata de uma sessão da rede, poucos: o começo (o cabeçalho, ou o primeiro aviso), o primeiro
    aviso depois de cada subida de nível e o último aviso. A barra do servidor já tem as mortes e as missões."""
    marks = c.xp_marks
    ses = c.session
    if not marks or not ses.base_level:
        return None
    key = (len(marks), len(getattr(c, "level_ups", ())), ses.base_level, ses.base_exp)
    hit = getattr(c, "_net_an", None)
    if hit is not None and hit[0] == key:
        return hit[1]
    times = [t for t, _x in marks]
    if ses.base_exp is not None:
        out = [(0, ses.base_level, ses.base_exp)]
    else:
        # o cabeçalho veio sem a XP (sessão pega no meio do jogo): o começo é o primeiro aviso menos o ganho que o
        # gerou (o total chega logo depois do ganho; sem ganho ao lado, é a barra reenviada num mapa carregado)
        t1, x1 = marks[0]
        first = next((g[1] for g in c.xp_gains if g[2] == 1 and t1 - 100 <= g[0] <= t1), 0)
        before = [g for g in c.xp_gains if g[2] == 1 and g[0] < t1 - 100]
        out = [(0, level_at(c, 0), max(0, x1 - first))] if not before else [(t1 + 1, level_at(c, t1), x1)]
    for t_up, lv in getattr(c, "level_ups", ()):
        i = bisect.bisect_left(times, t_up - 200)
        # o primeiro aviso do nível novo: a XP caiu em relação ao aviso anterior (a sobra do abate que subiu)
        while i < len(marks) and i > 0 and marks[i][1] >= marks[i - 1][1] and marks[i][0] <= t_up + 2000:
            i += 1
        if i < len(marks) and marks[i][0] <= t_up + 2000:
            out.append((max(marks[i][0] + 1, t_up), lv, marks[i][1]))
        else:
            out.append((t_up, lv, 0))
    last_t, last_x = marks[-1]
    if last_t + 1 > out[-1][0]:
        out.append((last_t + 1, level_at(c, last_t + 250), last_x))
    out.sort(key=lambda a: a[0])
    c._net_an = (key, out)
    return out


def _net_segments(c, cfg):
    """Os trechos de farm de uma sessão da rede, um por mapa: [(início, fim, XP real dos abates, rótulo)], do
    primeiro ao último abate que rendeu XP no trecho. É o que a calibração compara com a lista (como fazia com a
    subida de nível), agora sem as missões nem a XP que o grupo ganhou longe: só o que os abates vistos renderam."""
    st = _net_state(c)
    kt, kl = st["ktimes"], st["kills"]
    if len(kt) < 2:
        return []
    cut = getattr(c, "reset_t", None)
    edges = [0] + [t for t in _farm_cuts(c)] + [c.now + 1]
    out = []
    for k, (a, b) in enumerate(zip(edges, edges[1:])):
        if cut is not None and a < cut:
            a = cut
        i0, i1 = bisect.bisect_left(kt, a), bisect.bisect_left(kt, b)
        if i1 - i0 >= 2:
            gain = sum(x for _t, _a, x in kl[i0:i1])
            if gain > 0:
                out.append((kt[i0], kt[i1 - 1], gain, "rede%d" % k))
    return out


def _net_measure(c, cfg, rng=None):
    """A lista de bônus ao lado do servidor nos abates do recorte que têm XP na tabela do programa: dict(real [XP
    que o servidor deu por eles], lista [a que a lista daria aos mesmos], n, ratio, factor [o da lista], missed [XP
    que a lista contou em abates que não renderam nada], far [XP sem abate ao lado], loose [XP de mortes vistas sem
    golpe do grupo], pairs [(t, real, lista, monstro)]); None sem abates que sirvam. Regrava os totais das linhas com os da
    lista: quem mostra a conta da tela depois chama estimate de novo."""
    st = _net_state(c)
    by = st["by_kill"]
    lst = estimate(c, calib_list(cfg), rng)
    real = est = base = missed = 0.0
    pairs, seen = [], set()
    for r in lst["rows"]:
        seen.add((r["t"], r["aid"]))
        # o chefe de quem levou o MVP fica de fora: a XP exata dele traz a parte de MVP junto, que a lista conta à parte
        if not r["xp"] or not r.get("total") or r.get("learned") or r.get("mvp"):
            continue
        g = by.get((r["t"], r["aid"]))
        if g:
            real += g
            est += r["total"]
            base += r["xp"]
            pairs.append((r["t"], g, r["total"], r["mob"]))
        else:
            missed += r["total"]
    if not pairs:
        return None
    kt, kl = st["ktimes"], st["kills"]
    lo = bisect.bisect_left(kt, rng[0]) if rng is not None else 0
    hi = bisect.bisect_right(kt, rng[1]) if rng is not None else len(kt)
    loose = float(sum(x for t, aid, x in kl[lo:hi] if (t, aid) not in seen))
    far = float(sum(x for _t, x in net_other(c, rng)[1]))
    return dict(real=real, lista=est, n=len(pairs), ratio=real / est, factor=est / base if base else None,
                real_factor=real / base if base else None, missed=missed, far=far, loose=loose, pairs=pairs)


def net_vs_list(c, cfg, rng=None):
    """A conferência da lista de bônus numa sessão da rede (_net_measure, sem os pares), ou None fora dela ou sem
    abates que sirvam. ratio 1,00 = a lista acerta; outra coisa = falta um bônus nela, o grupo dividiu diferente ou a
    XP do monstro na tabela está errada."""
    if not net_exact(c, cfg):
        return None
    m = _net_measure(c, cfg, rng)
    estimate(c, cfg, rng)                     # as linhas voltam a ter os totais da conta da tela
    if m is None:
        return None
    m = dict(m)
    m.pop("pairs")
    return m


NET_MOB_RATIO_MIN = 20        # abates de um monstro no trecho para a razão dele ir para o registro


def _mob_ratios(m):
    """[[monstro, real ÷ lista, abates]] dos monstros com NET_MOB_RATIO_MIN abates ou mais no trecho medido (até 8,
    dos mais abatidos): no mesmo trecho os bônus são os mesmos para todos, então o monstro que foge dos outros tem a
    XP da tabela diferente da do servidor."""
    by = {}
    for _t, g, est, mob in m["pairs"]:
        a = by.setdefault(mob, [0.0, 0.0, 0])
        a[0] += g
        a[1] += est
        a[2] += 1
    rows = [[mob, round(a[0] / a[1], 4), a[2]] for mob, a in by.items() if a[2] >= NET_MOB_RATIO_MIN and a[1]]
    return sorted(rows, key=lambda r: -r[2])[:8]


def _net_unsteady(m):
    """Os terços do trecho (na ordem dos abates) discordam entre si mais que NET_STEADY em real ÷ lista? Algo mudou
    no meio que a lista não viu (um efeito de antes da sessão que acabou, um bônus que o programa não conhece)."""
    pairs = m["pairs"]
    if len(pairs) < 30:
        return False
    k = len(pairs) // 3
    rs = []
    for part in (pairs[:k], pairs[k:2 * k], pairs[2 * k:]):
        est = sum(p[2] for p in part)
        if est:
            rs.append(sum(p[1] for p in part) / est)
    return len(rs) == 3 and max(rs) > NET_STEADY * min(rs)


def _net_estimate(c, cfg, rng, res):
    """A estimativa `res` com os números do servidor no lugar: cada abate com a XP que rendeu de verdade (0 se o
    servidor não deu nada por ele), o total exato do recorte, as missões entregues com o que pagaram."""
    st = _net_state(c)
    by = st["by_kill"]
    rows = res["rows"]
    kill_xp = known = base = own = 0.0
    unknown = 0
    seen = set()
    for r in rows:
        key = (r["t"], r["aid"])
        seen.add(key)
        g = by.get(key)
        if g is None:
            r["total"] = 0.0
            continue
        r["total"] = float(g)
        kill_xp += g
        if r.get("part"):                         # quem joga bateu nele (senão foi só o grupo)
            own += g
        if r["xp"]:
            base += r["xp"]
            known += g
        else:
            unknown += 1
    # mortes à vista que renderam XP sem golpe do grupo visto (não são linhas dos abates)
    kt, kl = st["ktimes"], st["kills"]
    lo = bisect.bisect_left(kt, rng[0]) if rng is not None else 0
    hi = bisect.bisect_right(kt, rng[1]) if rng is not None else len(kt)
    loose = [(t, float(x)) for t, aid, x in kl[lo:hi] if (t, aid) not in seen]
    total = float(net_gain(c, rng[0], rng[1]) if rng is not None else net_gain(c))
    quest_gains, rest = net_other(c, rng)
    quest_xp = float(sum(x for _t, x in quest_gains))
    pay = _quest_pay(c, quest_gains)              # cada recompensa (com as parcelas dela) na entrega que a pagou
    same = {}
    for q in res["quests"]:
        same[q["t"]] = same.get(q["t"], 0) + 1
    quests = [dict(q, xp=pay.get(q["t"], 0.0) / same[q["t"]]) for q in res["quests"]]
    span = res["span"]
    long_enough = span and span > 60000
    farm = total - quest_xp                       # o ritmo é o do farm: abates vistos e os do grupo, sem as missões
    per_min = farm * 60000.0 / span if long_enough else None
    nxt = (need(c, cfg, level_at(c, c.now)) if c.session.base_level else None) or c.session.next_exp
    pct_min = (100.0 * per_min / nxt) if per_min is not None and nxt else None
    seen_xp = float(sum(x for _t, x in loose))
    far = float(sum(x for _t, x in rest))
    out = dict(res)
    # origin: de onde a XP veio, pelo que o programa viu: abates em que quem joga bateu, abates à vista só do grupo,
    # ganhos sem morte ao lado (o grupo matando fora da tela, prêmios) e missões
    out.update(xp=total, kill_xp=kill_xp, quest_xp=quest_xp, quests=quests, mvp_xp=0.0, quests_unknown=0, base=base,
               unknown=0, factor=(known / base) if base else 1.0, source=("rede", None), correction=1.0,
               per_min=per_min, per_hour=per_min * 60 if per_min is not None else None, per_min_pct=pct_min,
               per_hour_pct=pct_min * 60 if pct_min is not None else None,
               pct=(100.0 * total / nxt) if nxt else None, net=True, extra=sorted(rest + loose), no_table=unknown,
               origin=dict(own=own, party=kill_xp - own + seen_xp, far=far, quest=quest_xp))
    return out


def net_rates(c):
    """As taxas que o servidor informou nesta sessão (0x097b, quando o personagem entra no jogo; só a captura de rede
    traz): dict(t, exp, death, drop [% totais], event [o que os eventos somam à XP, em pontos de %], drop_event,
    parts {origem: (XP, morte, drop)}); None se a sessão não trouxe (a pega no meio do jogo não traz)."""
    rates = getattr(c, "server_rates", None)
    if not rates:
        return None
    t, exp, death, drop, parts = rates[-1][:5]
    # a parte "premium" seria a conta VIP, que no LATAM chega como efeito (o status 984, com o % dele): fica de fora
    ev = [v for k, v in parts.items() if k != "premium"]
    return dict(t=t, exp=exp, death=death, drop=drop, parts=dict(parts),
                event=sum(v[0] for v in ev) if parts else exp - 100.0,
                drop_event=sum(v[2] for v in ev) if parts else drop - 100.0)


def net_events(c):
    """((t, evento do servidor em %), ...) que o próprio servidor informou ao longo da sessão (0x097b: quando o
    personagem entra no jogo e a cada troca das taxas), sem repetir o que não mudou; () se a sessão não trouxe. Medido
    em 2026-12-11: o evento foi de +100% a +110% por uma hora no meio de uma sessão, e o aviso veio na hora."""
    out = []
    for row in getattr(c, "server_rates", None) or ():
        t, exp, _death, _drop, parts = row[:5]
        ev = [v for k, v in parts.items() if k != "premium"]
        pct = float(int(round(sum(v[0] for v in ev) if parts else exp - 100.0)))
        if 0 <= pct <= 1000 and (not out or out[-1][1] != pct):
            out.append((t, pct))
    return tuple(out)


def net_server(c, cfg):
    """O evento do servidor dito pelo próprio servidor (net_rates): no modo automático, o % dele passa a valer para a
    faixa de nível do personagem, no lugar da dedução pela XP exata (detect_server), e as medidas de antes na faixa,
    feitas com o evento errado, saem. Uma vez por aviso do servidor (o da entrada no jogo e cada troca das taxas no
    meio da sessão): se a pessoa trocar o evento à mão depois, vale o que ela marcou até o servidor avisar de novo.
    Devolve o % novo (0 = sem evento) se mudou o que valia, senão None."""
    r = net_rates(c)
    seen = len(getattr(c, "server_rates", None) or ())
    if r is None or int(getattr(c, "_net_server_done", 0)) >= seen:
        return None
    if (cfg.get("xp_mode") if cfg.get("xp_mode") in MODES else "auto") != "auto" or not _fresh(c):
        return None
    if not c.session.base_level or not c.session.recorded_at:
        return None                               # o nível ainda não chegou: tenta de novo na próxima
    c._net_server_done = seen
    pct = int(round(r["event"]))
    if not 0 <= pct <= 1000:
        return None
    cur = settings(dict(cfg, xp_locked=False), c)["server"]      # o marcado para a faixa, sem o desta sessão
    now = int(round(cur["pct"])) if cur["on"] else 0
    band = band_of(c.session.base_level)
    when = "%04d-%02d-%02d %02d:%02d" % tuple(c.session.recorded_at[:5])
    server_confirm(cfg, (band,), when)            # o próprio servidor informou o evento: a faixa está conferida
    if now == pct:
        return None
    cfg.setdefault("xp_server_band", {})[band] = dict(on=pct > 0, pct=pct or 100, auto=True, since=when, src="rede")
    t_rec = _when(when)
    for g, e in (cfg.get("xp_corr") or {}).items():
        if isinstance(e, dict) and _same_band(cfg, g, band):
            e["samples"] = [x for x in e.get("samples", []) if t_rec is None or _when(x[2]) is None
                            or _when(x[2]) >= t_rec]
    lrn = _learn(cfg)
    lrn["server"] = (lrn["server"] + [dict(date=when[:10], old=now, new=pct, band=band, src="rede")])[-50:]
    touch_learn(lrn)
    _CACHE.pop("sc", None)
    return pct


def server_said(c, cfg):
    """O evento do servidor que vale na conta desta sessão é o que o próprio servidor informou nela? (Para a tela
    dizer de onde ele veio.)"""
    r = net_rates(c)
    if r is None:
        return False
    cur = settings(cfg or {}, c)["server"]
    return (int(round(cur["pct"])) if cur["on"] else 0) == int(round(r["event"]))


def net_learn_quests(c, cfg):
    """A recompensa exata das missões entregues numa sessão da rede completa (net_trusted): o servidor avisa quanto
    cada uma pagou. A recompensa sem bônus é a paga ÷ o multiplicador da regra (quest_mult: 1 + evento + VIP + Cetro +
    Kafra + manual; os ramos do Milagre ficaram da regra de antes e não acontecem mais): se
    difere da conhecida, vale a medida (cfg["xp_quests"]). Com Milagre e a recompensa conhecida, dá para ver se ele
    dobrou essa missão: há as que ele não dobra (nas capturas de 2026-11-11 o Jantar do Diabo dobrou e o Mímico,
    entregue 44 ms depois, não), e essas ficam marcadas (mir=False, _quest_first). Tudo vai para o registro de
    aprendizado. Ficam de fora as entregas no mesmo instante de outra, as sem missão (o lanche: a recompensa depende
    do item) e as que têm XP do grupo chegando por perto. True se a configuração mudou."""
    if not QUEST_XP_ON or not net_trusted(c) or not gear_ready():
        return False
    gains, rest = net_other(c)
    if not gains:
        return False
    seen = getattr(c, "_net_q_seen", None)
    if seen is None:
        seen = c._net_q_seen = set()
    pay = _quest_pay(c, gains)
    if all(td in seen for td in pay):
        return False
    lc = calib_list(cfg)
    wins, sets = windows(c, lc), settings(lc, c)
    rows = {}
    for q in quest_rows(c, lc, None, wins, sets):
        rows.setdefault(q["t"], []).append(q)
    name = os.path.basename(getattr(c, "path", None) or "")
    when = "%04d-%02d-%02d" % tuple(c.session.recorded_at[:3]) if c.session.recorded_at else ""
    far = sorted(t for t, _x in rest)
    learned = False
    for td, total in sorted(pay.items()):
        if td in seen or c.now - td < NET_QUEST_WAIT_MS:
            continue
        seen.add(td)
        qs = rows.get(td) or []
        i = bisect.bisect_left(far, td - NET_QUEST_CLEAR_MS)
        if len(qs) != 1 or qs[0].get("handin") or (i < len(far) and far[i] <= td + NET_QUEST_CLEAR_MS):
            continue
        qid = qs[0]["quest"]
        with_m, no_m = quest_mult(td, wins, sets), quest_mult(td, wins, sets, False)
        known = quest_base(qid, cfg)
        lv = level_at(c, td)
        src = "%s#rede@%d" % (name, td)
        old = (cfg.get("xp_quests") or {}).get(str(qid))
        old_mir = old.get("mir") if isinstance(old, dict) else None
        if with_m == no_m:                        # sem Milagre na entrega: a conta só fecha de um jeito
            entry = dict(base=int(round(total / no_m)), level=lv, mult=round(no_m, 3), src="rede", rule=QUEST_RULE)
            _quest_log(cfg, src, qid, dict(entry, paid=int(total), net=1), when, known)
            if known and abs(entry["base"] / known - 1.0) <= NET_QUEST_FIT:
                continue                          # confere com o que o programa já sabia
            cfg.setdefault("xp_quests", {})[str(qid)] = entry
            learned = True
        elif known:                               # com Milagre: dobrou esta missão ou não?
            paid = total / known
            mir = True if abs(paid / with_m - 1.0) <= NET_QUEST_FIT else (
                False if abs(paid / no_m - 1.0) <= NET_QUEST_FIT else None)
            entry = dict(base=int(round(known)), level=lv, mult=round(no_m if mir is False else with_m, 3), src="rede",
                         rule=QUEST_RULE)
            if mir is None:                       # não fecha de nenhum dos dois jeitos: só o registro, para estudo
                _quest_log(cfg, src, qid, dict(entry, base=int(round(total / with_m)), paid=int(total), net=1,
                                               doubt=1), when, known)
                continue
            _quest_log(cfg, src, qid, dict(entry, paid=int(total), net=1, mir=1 if mir else 0), when, known)
            if mir is False and old_mir is not False:
                cfg.setdefault("xp_quests", {})[str(qid)] = dict(entry, mir=False)
                learned = True
            elif mir and old_mir is False:
                old.pop("mir", None)
                learned = True
        else:                                     # com Milagre e sem recompensa conhecida: não dá para separar
            _quest_log(cfg, src, qid, dict(base=int(round(total / with_m)), level=lv, mult=round(with_m, 3),
                                           paid=int(total), net=1, doubt=1), when, None)
    return learned


def net_learn_mobs(c, cfg):
    """A XP dos monstros que a tabela do programa não tem, pelos abates sozinho de uma sessão da rede completa
    (net_trusted): XP do abate ÷ o fator da lista naquele instante ÷ a penalidade de nível (o nível do monstro vem
    no pacote de aparecer dele). Vai para o registro de aprendizado (o relatório mostra) e, com NET_MOB_MIN abates a
    1% uns dos outros e a lista fechando nos monstros conhecidos da sessão, para a tabela aprendida deste PC
    (cfg["xp_mobs"], LEARNED_MOBS): as gravações comuns nesse mapa passam a ter estimativa. True se ela mudou."""
    if not net_trusted(c) or not gear_ready():
        return False
    rows = [r for r in kills(c)[0] if r["xp"] is None or r.get("learned")]
    # refeito quando há bem mais abates que da última vez (5 a mais, ou 20%): numa sessão longa num mapa de monstros
    # novos a conta não se repete a cada chamada; com a sessão encerrada, uma última vez
    last = getattr(c, "_net_mobs_n", 0)
    done = bool(getattr(c, "finished", False))
    if not rows or (len(rows) < max(last + 5, int(last * 1.2)) and not (done and len(rows) > last)):
        return False
    c._net_mobs_n = len(rows)
    by = _net_state(c)["by_kill"]
    lc = calib_list(cfg)
    wins, sets, marks, spots = windows(c, lc), settings(lc, c), marks_of(c, lc), event_spots(c)
    parts = _parts(c, lc, wins, sets)
    levels = getattr(c, "mob_levels", None) or {}
    mod = _level_mods(c)
    obs, names = {}, {}
    for r in rows:
        g, lv = by.get((r["t"], r["aid"])), levels.get(r["mob"])
        # só o abate inteiro de quem joga: sozinho e sem divisão (a parte do grupo é outra conta); o chefe de quem
        # levou o MVP também não (a XP exata dele traz a parte de MVP junto e não segue a tabela de nível)
        if (not g or not lv or r.get("even") or r.get("attackers", 1) > 1 or abs(r["share"] - 1.0) > 1e-9
                or r.get("mvp")):
            continue
        pen = mod(r["t"], lv - level_at(c, r["t"]))
        k = factor_at(r["t"], wins, sets, r["mob"], marks, parts.at(r["t"]), spots)
        if pen and k:
            obs.setdefault(r["mob"], []).append(g / k * 100.0 / pen)
            names[r["mob"]] = r["name"]
    if not obs:
        return False
    m = _net_measure(c, cfg)
    estimate(c, cfg)                              # as linhas voltam a ter os totais da conta da tela
    ratio = m["ratio"] if m and m["n"] >= 20 else None
    lrn = _learn(cfg)
    when = "%04d-%02d-%02d" % tuple(c.session.recorded_at[:3]) if c.session.recorded_at else ""
    changed = touched = False
    for mob, vals in obs.items():
        vals.sort()
        mid = vals[len(vals) // 2]
        cut = len(vals) // 10 if len(vals) >= 10 else 0      # com muitos abates, as pontas (um bônus trocando) saem
        spread = (vals[len(vals) - 1 - cut] - vals[cut]) / mid if mid else 1.0
        e = lrn["unknown"].setdefault(str(mob), dict(name=names[mob], recs={}, maps={}))
        info = dict(lv=levels[mob], base=int(round(mid)), n=len(vals), spread=round(spread, 4), date=when,
                    me=level_at(c, c.now), ratio=round(ratio, 3) if ratio else None)
        if e.get("net") != info:
            e["net"] = info
            touched = True
        if (len(vals) >= NET_MOB_MIN and spread <= NET_MOB_SPREAD
                and (ratio is None or abs(ratio - 1.0) <= NET_MOB_RATIO)):
            new = [levels[mob], int(round(mid))]
            store = cfg.setdefault("xp_mobs", {})
            if store.get(str(mob)) != new:
                store[str(mob)] = new
                changed = True
    if touched:
        touch_learn(lrn)
    if changed:
        use_learned(cfg)
    return changed


def net_learn(c, cfg):
    """O que uma sessão da rede completa ensina com a XP exata: a recompensa das missões entregues e a XP dos
    monstros que a tabela não tem. True se algo mudou na configuração."""
    if not net_trusted(c) or not gear_ready():
        return False
    a = net_learn_quests(c, cfg)
    b = net_learn_mobs(c, cfg)
    return bool(a or b)


def anchors(c):
    """Pontos em que a XP de quem grava é exata: [(t, nível, XP no nível)] — o começo da gravação e cada subida
    de nível (XP 0 no nível novo; a sobra do abate ou da entrega que subiu fica de fora: costuma ser pouca, e onde
    não é, level_segments e learn_quests deixam o trecho de fora)."""
    ses = c.session
    if getattr(c, "net", False) and getattr(c, "xp_marks", None):
        net = _net_anchors(c)             # a sessão da captura de rede: a barra de XP que o servidor mandou
        if net is not None:
            return list(net)
    if ses.base_exp is None or not ses.base_level:
        return []
    return [(0, ses.base_level, ses.base_exp)] + [(t, lv, 0) for t, lv in getattr(c, "level_ups", ())]


# Leituras da XP digitadas por quem joga (o usuário, 2026-11-28): o % da barra de XP do jogo num instante. Cada uma é
# um ponto de XP conhecida no meio da gravação, com o erro do arredondamento da barra (meia casa do que foi digitado:
# "28,9" = 0,05% do nível). Entre o último ponto exato (começo da gravação ou subida de nível) e a última leitura, a XP
# real do trecho é conhecida: as leituras do meio se cancelam e o erro é só o das pontas. No nível 248 (0,5% a 1% do
# nível a cada 10 min) uma leitura aos 10 min mede com ±5% a ±10%, aos 30 min com ±1,7% a ±3,3%; nos níveis em que se
# ganham vários % em 10 min, a primeira já fica abaixo de 1%
READ_ASK_PCT = 2.5            # abates à vista: a leitura é pedida quando a barra andou isto (% do nível) desde o último
                              # ponto exato; a meia casa da barra (0,05%) pesa aí ±2% (no replay do amigo, aos 43 min)
READ_ASK_MAX_MS = 45 * 60000  # ...ou depois disto de farm, o que vier antes (no nível alto a barra anda devagar)
READ_LONGE_FIRST_MS = 10 * 60000   # membros matando longe: a 1ª leitura quando o ritmo firmou (os grupos demoram a se
                                   # formar: no replay do amigo os 10 primeiros min renderam 0,16%, depois ~0,75%)
READ_LONGE_GAP_MS = 15 * 60000     # e a 2ª pelo menos isto depois da 1ª (ou o tempo de a barra andar READ_ASK_PCT)
READ_GOOD_U = 0.02            # incerteza boa: não pede mais
READ_MAX_U = 0.10             # acima disso a leitura não calibra (só acerta o nível mostrado)
READ_FIRM_U = 0.03            # acima disso a medida guardada no mapa é frágil (só vale sem medida firme)
READ_MAX = 2                  # leituras pedidas por mapa (o usuário, 2026-11-28: se o jogador precisa ficar informando
                              # repetidas vezes, o programa não está prevendo nada; teste65: no máximo duas)
READ_KEEP = 60                # gravações com leituras guardadas na configuração


def reading_key(c):
    """A gravação das leituras na configuração: o arquivo e a hora em que ela começou."""
    s = c.session
    return "%s|%04d-%02d-%02d %02d:%02d:%02d" % ((os.path.basename(getattr(c, "path", None) or "?"),)
                                                + tuple(s.recorded_at[:6]))


def readings(c, cfg):
    """[(t, nível, % digitado, resolução em %)] das leituras desta gravação, em ordem (cfg["xp_readings"])."""
    out = []
    for r in ((cfg or {}).get("xp_readings") or {}).get(reading_key(c)) or []:
        try:
            t, lv, pct, res = int(r[0]), int(r[1]), float(r[2]), float(r[3])
        except (TypeError, ValueError, IndexError):
            continue
        if 0 <= pct < 100 and lv > 0 and res > 0:
            out.append((t, lv, pct, res))
    return sorted(out)


def reading_res(text):
    """A resolução (em %) do que foi digitado: "28,9" -> 0,1; "28,93" -> 0,01; "28" -> 1."""
    text = (text or "").strip().replace("%", "").replace(",", ".")
    dec = len(text.split(".", 1)[1]) if "." in text else 0
    return 10.0 ** -min(dec, 4)


def add_reading(c, cfg, t, level, pct, res):
    """Guarda a leitura (troca a que estiver a menos de 1 s dela) e deixa só as gravações mais recentes."""
    store = cfg.setdefault("xp_readings", {})
    key = reading_key(c)
    rows = [r for r in store.get(key, []) if abs(r[0] - t) > 1000]
    rows.append([int(t), int(level), round(float(pct), 4), float(res)])
    store[key] = sorted(rows)
    if len(store) > READ_KEEP:
        for k in sorted(store, key=lambda k: k.split("|", 1)[-1])[:-READ_KEEP]:
            del store[k]
    _CACHE.pop("sc", None)


def drop_readings(c, cfg):
    """Apaga as leituras desta gravação."""
    if ((cfg or {}).get("xp_readings") or {}).pop(reading_key(c), None) is not None:
        _CACHE.pop("sc", None)
        return True
    return False


def drop_last_reading(c, cfg):
    """Desfaz a última leitura desta gravação (a mais nova no tempo da gravação, que é a digitada por último).
    Devolve ela (t, nível, %, resolução) ou None."""
    store = (cfg or {}).get("xp_readings") or {}
    key = reading_key(c)
    rows = sorted(store.get(key) or [], key=lambda r: r[0])
    if not rows:
        return None
    last = rows.pop()
    if rows:
        store[key] = rows
    else:
        store.pop(key, None)
    _CACHE.pop("sc", None)
    return tuple(last)


def reading_digits(res):
    """Casas decimais de uma leitura pela resolução dela: 1 -> 0, 0,1 -> 1, 0,01 -> 2."""
    for d in range(5):
        if res >= 10.0 ** -d - 1e-12:
            return d
    return 4


def reading_clock(c, t):
    """A hora do relógio (HH:MM) do instante t (ms) da gravação, ou None."""
    rec = getattr(c.session, "recorded_at", None)
    start = _seconds(tuple(rec[:6])) if rec else None
    if start is None:
        return None
    return datetime.datetime.fromtimestamp(start + t / 1000.0).strftime("%H:%M")


# A conferência da leitura digitada (o usuário, teste60: "E o que acontece se informar errado?"): a leitura vale como
# verdade, e a última da gravação vira a medida do mapa (e pode tirar as antigas dele, como se o evento tivesse
# mudado). A janelinha compara o digitado com o esperado e pede para confirmar quando ele cai fora da faixa: a XP real
# desde o último ponto conhecido costuma ficar entre READ_DOUBT × a estimada (READ_DOUBT_OWN quando esta gravação já
# mediu a dela, por uma subida de nível ou por uma leitura)
READ_DOUBT = (0.4, 2.5)
READ_DOUBT_OWN = (0.6, 1.7)
READ_DOUBT_SLACK = 0.1        # % do nível a mais nas pontas: a barra arredonda (meia casa), a leitura anterior também
READ_DOUBT_TOP = 1.1          # evento do servidor ainda sem conferência (server_open): a faixa esperada vai até o
                              # maior evento da lista (SERVER_CHOICES) com esta folga


def reading_expect(c, cfg):
    """O que a barra de XP do jogo deve mostrar agora: dict(level, pct estimado, lo, hi em % do nível) ou None (sem
    ponto conhecido ou sem a XP do nível). Parte do último ponto conhecido (começo da gravação, subida de nível ou a
    leitura anterior, com o meio erro dela), soma a XP estimada desde ele vezes READ_DOUBT e tira o que as mortes sem
    seguro levaram. No grupo com a divisão igual e ainda sem ritmo medido, os abates dos membros longe não aparecem:
    só o mínimo vale."""
    pr = progress(c, cfg)
    if not pr or not pr.get("need") or pr.get("pct") is None:
        return None
    an = [p for p in points(c, cfg) if p[0] <= c.now]
    kept = getattr(c, "reset_level", None)
    if kept is not None and kept[0] <= c.now and (not an or an[-1][0] < kept[0]):
        an.append((kept[0], kept[1], kept[2], 0.0))
    if not an:
        return None
    x0, h = an[-1][2], an[-1][3]
    nd = float(pr["need"])
    lost = pr.get("lost") or 0.0
    gain = max(0.0, pr["xp"] + lost - x0)
    if unseen_lately(c, cfg):
        lo_f, hi_f = READ_DOUBT if party_rate(c, cfg) else (0.0, None)
    else:
        sc = session_correction(c, cfg)
        lo_f, hi_f = READ_DOUBT_OWN if sc and sc[2] in ("nivel", "leitura") else READ_DOUBT
        if server_open(c, cfg):           # o evento pode ser qualquer um da lista: o maior tem de caber
            hi_f = max(hi_f, READ_DOUBT_TOP * (1.0 + max(SERVER_CHOICES) / 100.0))
    lo = (x0 - h + lo_f * gain - lost) * 100.0 / nd - READ_DOUBT_SLACK
    hi = 99.99 if hi_f is None else (x0 + h + hi_f * gain) * 100.0 / nd + READ_DOUBT_SLACK
    return dict(level=pr["level"], pct=pr["pct"], lo=max(0.0, lo), hi=min(99.99, hi))


def reading_doubt(exp, level, pct):
    """Por que a leitura digitada parece errada: "level" (não é o nível da gravação), "pct" (fora da faixa de
    reading_expect) ou None. A janelinha só pede para conferir: "Usar mesmo assim" guarda."""
    if not exp:
        return None
    if level != exp["level"]:
        return "level"
    if not exp["lo"] <= pct <= exp["hi"]:
        return "pct"
    return None


def points(c, cfg):
    """Os pontos de XP conhecida da gravação, em ordem: [(t, nível, XP no nível, meio erro em XP)] — os exatos
    (anchors, erro 0) e as leituras digitadas (meia resolução da barra)."""
    pts = [(t, lv, x, 0.0) for t, lv, x in anchors(c)]
    for t, lv, pct, res in readings(c, cfg):
        nd = need(c, cfg, lv)
        if nd:
            pts.append((t, lv, pct / 100.0 * nd, res / 200.0 * nd))
    return sorted(pts, key=lambda p: (p[0], p[3]))


# As leituras e o mapa de passagem (o replay "up malaka", 2026-12-07: 3 abates num mapa e 21 no seguinte, em 1 min, a
# caminho do mapa de farm): cada um contava como mapa de farm novo, o aviso pedia uma leitura de partida aos 1:12 e
# outra aos 1:40, e o ponto exato do começo da gravação deixava de valer (a medida passava a precisar de duas
# leituras, com a meia casa pesando o dobro). Para as leituras, o mapa só é de farm quando os abates nele somam
# READ_PASS_MS; os de passagem ficam no trecho em volta (0,5% da XP naquela gravação; _kill_map dá o mapa do trecho
# pelos 95% da XP crua).
READ_PASS_MS = 3 * 60000


def _farm_cuts(c, stay=0):
    """Os instantes em que quem grava passa a farmar em outro mapa: a chegada a um mapa com abates (pelo menos
    CALIBRATE_MIN_KILLS com XP) diferente do anterior com abates. Ida à cidade e volta ao mesmo mapa não corta. Um
    trecho medido pelas leituras não atravessa um corte: cada mapa de farm tem a sua medida, e no mapa novo o aviso
    pede leituras de novo. `stay` (as leituras passam READ_PASS_MS): o mapa só conta quando os abates nele, do
    primeiro ao último de cada passagem, somam esse tempo; antes disso é mapa de passagem e não corta."""
    rows = [r for r in kills(c)[0] if r["xp"]]
    spans = sorted(c.map_spans())
    key = (id(c), len(rows), len(spans), stay)
    slot = "cuts_stay" if stay else "cuts"
    hit = _CACHE.get(slot)
    if hit and hit[0] == key:
        return hit[1]
    starts = [s for s, _e, _m in spans]
    count = [0] * len(spans)
    first = [None] * len(spans)
    last = [None] * len(spans)
    for r in rows:
        i = bisect.bisect_right(starts, r["t"]) - 1
        if i >= 0:
            count[i] += 1
            first[i] = r["t"] if first[i] is None else min(first[i], r["t"])
            last[i] = r["t"] if last[i] is None else max(last[i], r["t"])
    cuts, prev, spent = [], None, {}
    for i, ((s, _e, m), n) in enumerate(zip(spans, count)):
        if n < CALIBRATE_MIN_KILLS:
            continue
        k = map_key(m)
        spent[k] = spent.get(k, 0) + last[i] - first[i]
        if stay and spent[k] < stay:
            continue                              # ainda de passagem
        if prev is not None and k != prev:
            cuts.append(s)
        prev = k
    _CACHE[slot] = (key, cuts)
    return cuts


def reading_chains(c, cfg):
    """Os trechos medidos pelas leituras: [(início, fim, XP real, incerteza relativa)]. Cada um vai de um ponto exato
    (ou da primeira leitura, sem XP no começo da gravação ou no mapa de farm) até a última leitura do mesmo nível antes
    do ponto exato seguinte, sem atravessar a troca de mapa de farm (_farm_cuts). Fica de fora o trecho já medido por
    uma subida de nível (level_segments, que é exato), o que tem uma leitura de outro nível, o cortado pelo Zerar e o
    que tem missão entregue."""
    pts = points(c, cfg)
    cut = getattr(c, "reset_t", None)
    covered = [(t0, t1) for t0, t1, _g in level_segments(c, cfg)]
    farm = _farm_cuts(c, READ_PASS_MS)
    out = []
    i = 0
    while i < len(pts):
        start = pts[i]
        k = bisect.bisect_right(farm, start[0])
        j = i + 1
        last = None
        # as leituras até o próximo ponto exato, no mesmo mapa de farm
        while j < len(pts) and pts[j][3] > 0 and bisect.bisect_right(farm, pts[j][0]) == k:
            if pts[j][1] == start[1]:
                last = pts[j]
            j += 1
        i = j if j > i + 1 else i + 1
        if last is None or (start[3] > 0 and last is start):
            continue
        t0, lv, x0, h0 = start
        t1, _lv, x1, h1 = last
        if any(a <= t0 and t1 <= b for a, b in covered) or (cut is not None and t0 < cut <= t1) or unsure(c, t0, t1):
            continue
        gain = x1 - x0 + death_loss(c, cfg, t0, x0, lv, t1)[0]
        if gain > 0:
            out.append((t0, t1, gain, (h0 + h1) / gain))
    return out


def reading_state(c, cfg):
    """Para a tela, no mapa de farm de agora (desde o último _farm_cuts): dict(n leituras, u incerteza da medida pelas
    leituras ou None, last instante da última, chain o trecho (início, fim) que ela mede)."""
    farm = _farm_cuts(c, READ_PASS_MS)
    since = farm[-1] if farm else 0
    rs = [r for r in readings(c, cfg) if r[0] >= since]
    ch = [x for x in reading_chains(c, cfg) if x[1] >= since]
    last = ch[-1] if ch else None
    return dict(n=len(rs), u=last[3] if last else None, last=rs[-1][0] if rs else None,
                chain=(last[0], last[1]) if last else None)


def reading_done(c, cfg):
    """As leituras já mediram o mapa de farm de agora: incerteza até READ_GOOD_U, ou as READ_MAX leituras pedidas com
    uma medida que calibra (até READ_MAX_U). Aí o aviso de gravar de novo não aparece: a correção desta gravação já
    usa a medida, e no fim da gravação ela fica guardada no mapa."""
    st = reading_state(c, cfg)
    return st["u"] is not None and (st["u"] <= READ_GOOD_U or (st["n"] >= READ_MAX and st["u"] <= READ_MAX_U))


def _even_in(c, t0, t1):
    """O trecho tem abate pela divisão igual do grupo com outros membros no mapa? Os abates dos membros fora da tela
    (a mais de 14 células de quem grava) não aparecem na gravação: a XP real do trecho pode ter mais do que os abates
    vistos explicam (o cardeal que só buffa sobe de XP com os abates do grupo). Esse trecho não decide o evento do
    servidor e a leitura nele vira medida frágil do mapa."""
    return any(r.get("even") and r.get("members", 1) > 1 for r in kills(c, (t0, t1))[0])


PARTY_SAMPLE_MS = 60000           # de quanto em quanto tempo _party_in olha se havia grupo no mapa
PARTY_RATE_MIN_MS = 5 * 60000     # o ritmo pelas leituras no grupo precisa de pelo menos isto entre os dois pontos
# As sessões de rede do usuário em grupo na amicitia2 (13 e 14/12, níveis 230 a 240, XP exata de cada abate), lidas
# como replay: o ritmo do grupo muda muito de um grupo para outro (~240%/h do nível num, ~110%/h e ~75%/h nos outros,
# no mesmo mapa; o usuário: "a diferença grande entre grupos bons e ruins"), então ele tem de ser medido em cada
# grupo. As subidas de nível são pontos exatos e não mediam nada: o ritmo só ia de leitura a leitura no mesmo nível.
# Sem digitar a barra, a tela ficava 35 e 33 pontos do nível abaixo em média (só os abates à vista); contando as
# subidas, 6,6 e 2,6. E com uma leitura só e o começo exato da gravação no mesmo nível a 2ª não era pedida: o ritmo dos
# primeiros 10 min (o grupo ainda pegando ritmo) valia até o fim, 32 pontos abaixo; com as duas, 0,1
PARTY_EXACT_OK_MS = 20 * 60000    # um trecho exato (subida a subida) com isto de "longe" mede o grupo sem leitura
PARTY_SPAN_MS = 60 * 60000        # o ritmo vai do ponto mais antigo até isto antes da ponta (o grupo muda com o tempo)
LEVEL_SERVICE_MS = 2 * 60000      # subida sem abate nenhum nisto antes (o serviço de nível na cidade, a entrega): corta


def party_now(c, t=None):
    """Divisão igual ligada e outro membro do grupo no mapa de quem grava em t (agora)? A XP de quem grava vem também
    dos abates dos membros longe dele, fora da tela, que a gravação não vê (o usuário, 2026-11-28: "Os membros do
    grupo saem pra matar longe do Cardeal")."""
    t = c.now if t is None else t
    share_at = getattr(c, "share_at", None)
    return share_at is not None and share_at(t) == 1 and party_on_map(c, t) > 1


def _party_in(c, t0, t1):
    """O trecho passou por um grupo com a divisão igual e outros membros no mapa (um abate dividido, ou party_now
    nas pontas e a cada PARTY_SAMPLE_MS)? A XP real dele tem abates que a gravação não vê: não entra na correção da
    gravação, não mede o mapa nem as missões e não decide o evento do servidor."""
    key = ("party_in", id(c), t0, t1, len(getattr(c, "exp_share", ()) or ()),
           sum(len(v) for v in (getattr(c, "party_maps", None) or {}).values()))
    hit = _CACHE.get(key)
    if hit is not None:
        return hit
    res = _even_in(c, t0, t1)
    t = t0
    while not res and t < t1:
        res = party_now(c, t)
        t += PARTY_SAMPLE_MS
    res = res or party_now(c, t1)
    if len(_CACHE) > 4000:
        for k in [k for k in _CACHE if isinstance(k, tuple) and k and k[0] == "party_in"]:
            del _CACHE[k]
    _CACHE[key] = res
    return res


def _hunt_map(c):
    """Quem grava está num mapa de caça (com monstros na tabela do /navi)? Na cidade o grupo não ganha XP."""
    return bool(spawn_table().get(map_key(c.map or c.session.map)))


# ------------------------------------------------------------------ o cenário do grupo (teste65)
# O usuário (2026-11-28): "Penso que deveriamos estar cenários base para o programa detectar" (sozinho, com slaves,
# dando leech, grupo normal, grupo bom, nível baixo...). Com a divisão igual e outros no mapa há dois jeitos de contar:
# "vistos" (a XP vem dos abates à vista: quem grava mata e os outros ficam parados ou o acompanham, ou o grupo mata
# junto e perto) e "longe" (membros saem matando fora da tela: a XP que não se vê só aparece pelas leituras). O replay
# do amigo (gdbv n.rrf, 2,5 h dando leech para 3 parados) era "vistos" e o teste58 contou como "longe": no fim do farm
# mostrava ~23% com a barra em 27,3%. Quem é o quê sai das posições no minimapa (o jogo manda as de cada membro no mapa
# a cada ~20 s) e dos encontros: o membro na tela batendo em monstro ensina que ele mata (o usuário: "Ao se
# encontrarem o programa aprende"). A pessoa pode trocar o cenário e quantos recebem a XP, nesta gravação e mapa (o
# usuário: "O programa detecta 4, ele corrige pra 5. Não quero que o programa dependa disso, contudo").
SCEN_WINDOW_MS = 15 * 60000   # o que cada membro fez nos últimos 15 min
SCEN_MIN_MS = 3 * 60000       # nos primeiros 3 min no mapa ainda não se sabe: abates à vista
SCEN_STEP_MS = 60000          # o cenário muda no máximo de minuto em minuto
SCEN_SAMPLE_MS = 30000        # de quanto em quanto tempo olha a distância de cada membro
FAR_CELLS = 20                # longe de quem grava: além da tela (14 a 15 células), com folga
MOVE_KILLER = 60              # células andadas (ou teleportadas) em 15 min: quem sai para matar anda muito mais que
                              # isso; os 3 do amigo andaram ~250 em 2,5 h, quase tudo na volta para a cidade
FAR_SHARE = 0.5               # e passa pelo menos metade do tempo longe
SEEN_HIT_MIN = 3              # golpes do membro em monstros vistos nos encontros: ele está matando
SCEN_KINDS = ("vistos", "longe")
SCEN_KEEP = 30                # escolhas da pessoa guardadas (gravação e mapa)


def _member_hits(c):
    """{aid: [instantes]} dos golpes em monstros que cada membro do grupo deu à vista, somados aos poucos."""
    st = _CACHE.get("mh")
    if st is None or st["c"]() is not c or st["n"] > len(c.hits):
        st = _CACHE["mh"] = dict(c=weakref.ref(c), n=0, by={})
    hits, by, party, ents = c.hits, st["by"], c.party, c.entities
    for i in range(st["n"], len(hits)):
        h = hits[i]
        if h.dmg > 0 and h.src != c.me and h.src in party:
            e = ents.get(h.dst)
            if e is not None and e.kind == "mob":
                by.setdefault(h.src, []).append(h.t)
    st["n"] = len(hits)
    return by


def member_kind(c, aid, t):
    """O que o membro `aid` fez nos SCEN_WINDOW_MS antes de t: dict(kind, moved (células), far (fração do tempo longe
    de quem grava), hits (golpes vistos)). kind: "longe" (fica longe e anda muito, ou foi visto batendo: sai matando
    fora da tela), "perto" (bate perto de quem grava: os abates dele estão à vista) ou "parado" (não bate, ou mal sai do
    lugar: leech, slave, suporte)."""
    t0 = max(0, t - SCEN_WINDOW_MS)
    log = (getattr(c, "party_pos", None) or {}).get(aid) or ()
    ts = [p[0] for p in log]
    i0 = max(0, bisect.bisect_left(ts, t0) - 1)
    pts = log[i0:bisect.bisect_right(ts, t)]
    moved = sum(max(abs(b[1] - a[1]), abs(b[2] - a[2])) for a, b in zip(pts, pts[1:]))
    far = n = 0
    tt = t0
    while tt <= t:
        j = bisect.bisect_right(ts, tt) - 1
        me = c.pos_at(c.me, tt) if j >= 0 else None
        if me is not None:
            n += 1
            far += max(abs(log[j][1] - me[0]), abs(log[j][2] - me[1])) > FAR_CELLS
        tt += SCEN_SAMPLE_MS
    far_f = far / float(n) if n else 0.0
    ht = _member_hits(c).get(aid) or ()
    hits = bisect.bisect_right(ht, t) - bisect.bisect_left(ht, t0)
    if far_f >= FAR_SHARE and (moved >= MOVE_KILLER or hits >= SEEN_HIT_MIN):
        kind = "longe"
    elif hits >= SEEN_HIT_MIN:
        kind = "perto"
    else:
        kind = "parado"
    return dict(kind=kind, moved=moved, far=far_f, hits=hits)


def _map_at(c, t):
    m = None
    for s, _e, mp in c.map_spans():
        if s <= t:
            m = mp
        else:
            break
    return map_key(m or c.map or c.session.map)


def _scen_key(c, t):
    return "%s|%s" % (reading_key(c), _map_at(c, t))


def scen_override(c, cfg, t=None):
    """A escolha da pessoa para o mapa de quem grava em t, nesta gravação: dict(kind, members) ou None."""
    d = ((cfg or {}).get("xp_scen") or {}).get(_scen_key(c, c.now if t is None else t))
    return d if isinstance(d, dict) and d else None


def sync_members(c, cfg):
    """Põe na gravação quantos recebem a XP que a pessoa escolheu em cada mapa (party_on_map usa; os abates são
    refeitos quando muda)."""
    pref = reading_key(c) + "|"
    over = {k[len(pref):]: int(d["members"]) for k, d in ((cfg or {}).get("xp_scen") or {}).items()
            if k.startswith(pref) and isinstance(d, dict) and d.get("members")}
    c.members_over = over or None


def set_scen_override(c, cfg, kind=False, members=False):
    """Troca a escolha da pessoa no mapa de agora, nesta gravação: kind "vistos"/"longe" (None = automático);
    members 1..12 (0/None = automático). Devolve a escolha (ou None, tudo automático)."""
    store = cfg.setdefault("xp_scen", {})
    key = _scen_key(c, c.now)
    d = dict(store.get(key) or {})
    if kind is not False:
        if kind in SCEN_KINDS:
            d["kind"] = kind
        else:
            d.pop("kind", None)
    if members is not False:
        if members:
            d["members"] = max(1, min(EVEN_MAX, int(members)))
        else:
            d.pop("members", None)
    store.pop(key, None)
    if d:
        store[key] = d                    # a mais nova no fim
    for k in list(store)[:-SCEN_KEEP]:
        del store[k]
    sync_members(c, cfg)
    for k in ("sc", "scen"):
        _CACHE.pop(k, None)
    return d or None


def scen_label(kind, parts):
    """O nome do cenário para a tela: "Dando leech para 3", "Com 2 acompanhando", "Grupo junto (abates à vista)" ou
    "Grupo matando longe"."""
    from i18n import _
    if kind == "longe":
        return _("Grupo matando longe")
    kinds = [p["kind"] for p in parts.values()]
    if kinds and all(k == "parado" for k in kinds):
        if sum(p["far"] for p in parts.values()) / len(kinds) >= FAR_SHARE:
            return _("Dando leech para %d") % len(kinds)
        return _("Com %d acompanhando") % len(kinds)
    return _("Grupo junto (abates à vista)")


def scenario(c, cfg, t=None):
    """O cenário da XP em t (agora): dict(kind ("solo", "vistos" ou "longe"), auto (o detectado), label (do que vale),
    auto_label, members (quantos recebem a XP, com quem grava), auto_members (pela lista do grupo), over (a escolha da
    pessoa ou None), parts ({aid: member_kind})). Sem a divisão igual ou sozinho no mapa: "solo"."""
    sync_members(c, cfg)
    t = c.now if t is None else t
    over = scen_override(c, cfg, t)
    share_at = getattr(c, "share_at", None)
    even = share_at is not None and share_at(t) == 1
    # a divisão entra na chave: ela desliga por segundos dentro de um minuto (cada saída de membro, _pieces)
    key = (id(c), int(t // SCEN_STEP_MS), even, repr(over), len(c.hits) // 100,
           sum(len(v) for v in (getattr(c, "party_pos", None) or {}).values()) // 20)
    cache = _CACHE.setdefault("scen", {})
    hit = cache.get(key)
    if hit is not None:
        return hit
    auto_n = party_on_map(c, t, raw=True) if even else 1
    n = party_on_map(c, t) if even else 1
    if not even or n <= 1:
        res = dict(kind="solo", auto="solo", label=None, auto_label=None, members=n, auto_members=auto_n, over=over,
                   parts={})
    else:
        span = None
        for sp in c.map_spans():
            if sp[0] <= t:
                span = sp
            else:
                break
        since = span[0] if span else 0
        others = [aid for aid in getattr(c, "party", ()) if aid != c.me and span is not None
                  and member_on_map(c, aid, t, span)]
        parts = {aid: member_kind(c, aid, t) for aid in others}
        if t - since < SCEN_MIN_MS:
            auto = "vistos"
        else:
            auto = "longe" if any(p["kind"] == "longe" for p in parts.values()) else "vistos"
        kind = over["kind"] if over and over.get("kind") in SCEN_KINDS else auto
        res = dict(kind=kind, auto=auto, label=scen_label(kind, parts), auto_label=scen_label(auto, parts),
                   members=n, auto_members=auto_n, over=over, parts=parts)
    if len(cache) > 3000:
        cache.clear()
    cache[key] = res
    return res


def unseen_now(c, cfg, t=None):
    """O grupo tem XP que a gravação não vê (cenário "longe"): a XP, o ritmo e o nível vão pelas leituras."""
    return scenario(c, cfg, t)["kind"] == "longe"


def _unseen_in(c, cfg, t0, t1):
    """O trecho passou pelo cenário "longe" (de minuto em minuto e nas pontas)?"""
    if not _party_in(c, t0, t1):
        return False
    t = t0
    while t < t1:
        if unseen_now(c, cfg, t):
            return True
        t += SCEN_STEP_MS
    return unseen_now(c, cfg, t1)


# No LATAM cada saída de membro passa a divisão da XP para "cada um com a sua" (0x0101 = 0 antes e depois do 0x0105) e
# o líder religa quando vê (0x07d8 = 1). No replay de um jogador num grupo de 12 na clock_01 (247aaa.rrf, 30/11) foram
# 11 vezes em 107 min, de 4 s a 7,5 min desligada; nesse meio tempo a XP é a de cada um (os abates à vista contam
# inteiros). A tela largava o que as leituras mediram a cada saída: com elas, caía de ~15% para ~1,6% e voltava. Agora
# a XP depois de um ponto conhecido soma cada pedaço pelo que ele foi (_seen_split), e o ritmo da previsão e o aviso das
# leituras seguem os do grupo por UNSEEN_HOLD_MS depois que a divisão desliga com membros ainda no mapa
UNSEEN_HOLD_MS = 10 * 60000


def _recent_longe(c, cfg, t):
    """Houve cenário "longe" nos UNSEEN_HOLD_MS antes de t (de minuto em minuto)?"""
    x = max(0, t - UNSEEN_HOLD_MS)
    while x < t:
        if unseen_now(c, cfg, x):
            return True
        x += SCEN_STEP_MS
    return False


def _early_guess(c, cfg, since, end, ongoing):
    """(longe, decidido) para os primeiros SCEN_MIN_MS num trecho de mapa que começou em `since` (a tela diz "vistos"
    porque ainda não se sabe): o cenário do primeiro minuto depois deles com a divisão ligada, no mesmo trecho. Sem
    ele ainda (o trecho segue), o provisório: "longe" se ele valia nos UNSEEN_HOLD_MS antes da chegada (a volta da
    cidade ao mapa em que o grupo mata longe)."""
    share_at = c.share_at
    x = since + SCEN_MIN_MS
    while x <= min(end, c.now):
        if share_at(x) == 1:
            return unseen_now(c, cfg, x), True
        x += SCEN_STEP_MS
    if ongoing:
        return _recent_longe(c, cfg, since), False
    return False, True


def _pieces(c, cfg, t0, t1):
    """[(início, fim, longe)] de t0 a t1, cortado nos minutos e nas trocas da divisão da XP; cada pedaço com o cenário
    do começo dele. Nos primeiros SCEN_MIN_MS num mapa o cenário ainda não se sabe: ali vale o de logo depois
    (_early_guess; no 247aaa o grupo já matava longe desde o começo, e o ritmo da 1ª leitura saía 26%/h em vez de
    ~20%/h). Os pedaços passados não mudam (o cenário em t só usa o que veio até t) e ficam guardados nas gravações com
    o retrato do grupo no cabeçalho (sem ele, o sinal de um membro mais tarde no trecho conta para trás)."""
    cuts = {t0, t1}
    m = (int(t0) // SCEN_STEP_MS + 1) * SCEN_STEP_MS
    while m < t1:
        cuts.add(m)
        m += SCEN_STEP_MS
    for t, _v in getattr(c, "exp_share", None) or ():
        if t0 < t < t1:
            cuts.add(t)
    st = _CACHE.get("pieces")
    if st is None or st["c"]() is not c:
        st = _CACHE["pieces"] = dict(c=weakref.ref(c), d={})
    keep = getattr(c, "roster_at_start", False)
    store = st["d"]
    if len(store) > 20000:
        store.clear()
    spans = c.map_spans()
    starts = [s for s, _e, _m in spans]
    share_at = getattr(c, "share_at", None)
    out = []
    ts = sorted(cuts)
    for a, b in zip(ts, ts[1:]):
        if b <= a:
            continue
        key = (a, repr(scen_override(c, cfg, a)))
        u = store.get(key) if keep else None
        if u is None:
            final = True
            i = bisect.bisect_right(starts, a) - 1
            if i >= 0 and a - starts[i] < SCEN_MIN_MS and share_at is not None and share_at(a) == 1:
                u, final = _early_guess(c, cfg, starts[i], spans[i][1], i == len(spans) - 1)
            else:
                u = unseen_now(c, cfg, a)
            if keep and final and a + SCEN_STEP_MS < c.now:
                store[key] = u
        out.append((a, b, u))
    return out


def _seen_split(c, cfg, t0, t1):
    """(ms no cenário "longe", XP dos abates à vista fora dele) de t0 a t1: nos pedaços "longe" a XP vem pelo ritmo
    das leituras; fora deles (a divisão desligada por uma saída de membro, o grupo junto, sozinho) pelos abates que a
    gravação vê, com o fator de cada um (estimate)."""
    ps = _pieces(c, cfg, t0, t1)
    longe = sum(b - a for a, b, u in ps if u)
    if all(u for _a, _b, u in ps):
        return longe, 0.0
    rows = sorted((r["t"], r["total"]) for r in estimate(c, cfg)["rows"] if r.get("total"))
    ts = [t for t, _x in rows]
    acc = [0.0]
    for _t, x in rows:
        acc.append(acc[-1] + x)
    other = 0.0
    for a, b, u in ps:
        if not u:
            other += acc[bisect.bisect_right(ts, b)] - acc[bisect.bisect_right(ts, a)]
    return longe, other


def unseen_lately(c, cfg):
    """O cenário "longe" agora, ou há pouco: até UNSEEN_HOLD_MS depois que a divisão desligou com membros ainda no
    mapa (uma saída de membro; o líder religa), e nos primeiros SCEN_MIN_MS de volta a um mapa (o cenário ainda não se
    sabe) se ele valia nos UNSEEN_HOLD_MS antes da chegada. O ritmo da previsão e o aviso das leituras seguem os do
    grupo."""
    if unseen_now(c, cfg):
        return True
    if party_on_map(c, c.now, raw=True) <= 1:
        return False                      # o grupo acabou, quem grava saiu dele ou está noutro mapa: sozinho
    log = getattr(c, "exp_share", None) or ()
    if log and log[-1][1] != 1:           # a divisão desligou e o líder ainda não religou
        t_off = log[-1][0]
        return 0 < t_off and c.now - t_off <= UNSEEN_HOLD_MS and unseen_now(c, cfg, t_off - 1)
    spans = c.map_spans()
    if spans and c.now - spans[-1][0] < SCEN_MIN_MS:
        return _recent_longe(c, cfg, spans[-1][0])
    return False


def _party_since(c):
    """A chegada ao mapa de caça de agora, para as leituras com membros matando longe. A volta ao mesmo mapa depois de
    uma passagem curta por outro (a cidade, a Kafra, a torre no caminho: menos de READ_LONGE_FIRST_MS lá e sem abates)
    não recomeça a conta: no aaaaaaa.rrf o jogador foi à cidade e voltou em 2 min, e a faixa pedia de novo as duas
    leituras do mapa (o usuário: no máximo duas por mapa)."""
    spans = c.map_spans()
    if not spans:
        return 0
    here = map_key(spans[-1][2])
    since = spans[-1][0]
    ts = None
    for s, e, m in reversed(spans[:-1]):
        if map_key(m) == here:
            since = s
            continue
        if e - s >= READ_LONGE_FIRST_MS:
            break
        if ts is None:
            ts = sorted(r["t"] for r in kills(c)[0] if r["xp"])
        if bisect.bisect_right(ts, e) - bisect.bisect_left(ts, s) >= CALIBRATE_MIN_KILLS:
            break
    return since


def _level_base(c, cfg, lo, hi):
    """{nível: XP de todos os níveis de `lo` até ele (sem ele)}, de lo a hi: o eixo único em que um trecho pode
    atravessar subidas de nível. Para no primeiro nível sem tabela."""
    acc, base = 0.0, {}
    for lv in range(lo, hi + 1):
        base[lv] = acc
        nd = need(c, cfg, lv)
        if not nd:
            break
        acc += nd
    return base


def _rate_breaks(c, cfg):
    """Instantes antes dos quais o ritmo do grupo não pode começar: a entrega de missão (a recompensa não é dos
    abates) e a subida de nível sem abate nenhum perto (na sessão de 14/12 do usuário, três níveis de uma vez na cidade
    depois da Asa de Borboleta: 91,9B que nenhum grupo deu)."""
    out = [q[0] for q in getattr(c, "quests_done", ()) or ()]
    ts = None
    for t, _lv in getattr(c, "level_ups", ()):
        if ts is None:
            ts = sorted(r["t"] for r in kills(c)[0] if r["xp"])
        if bisect.bisect_right(ts, t) == bisect.bisect_left(ts, t - LEVEL_SERVICE_MS) and not unseen_now(c, cfg, t - 1):
            out.append(t)
    return sorted(out)


def _loss_across(c, cfg, a, b):
    """A XP que as mortes sem seguro tiraram do ponto a ao ponto b ((t, nível, XP no nível, ...)), nível a nível."""
    lost = 0.0
    t0, x0, lv = a[0], a[2], a[1]
    for t, nl in getattr(c, "level_ups", ()):
        if a[0] < t <= b[0]:
            lost += death_loss(c, cfg, t0, x0, lv, t)[0]
            t0, x0, lv = t, 0.0, nl
    return lost + death_loss(c, cfg, t0, x0, lv, b[0])[0]


def party_rate(c, cfg):
    """O ritmo de XP do grupo para os pedaços em que membros matam longe (cenário "longe", teste65), medido entre dois
    pontos de XP conhecida (leituras e subidas de nível): a XP que a barra andou menos a dos abates à vista nos pedaços
    fora do "longe" (_seen_split), sobre o tempo "longe" (pelo menos PARTY_RATE_MIN_MS). A ponta é a leitura mais nova
    ou a subida de nível com o grupo matando longe; o começo, o ponto mais antigo do farm de agora até PARTY_SPAN_MS
    antes dela, que não seja o começo da gravação (o grupo se formando, o primeiro abate minutos depois: no replay do
    amigo o ritmo saía 0,43% a cada 10 min contra ~0,75% do farm) quando há outro, depois da última entrega de missão e
    da última subida sem abate (_rate_breaks). Um trecho atravessa subidas: a XP vai pelo eixo único (_level_base), e
    a XP por abate não muda com o nível. dict(rate = XP por ms, t0, t1, u incerteza relativa, exact, longe) ou None
    (sem dois pontos que meçam um trecho "longe": com os abates à vista, leech, slaves ou grupo junto, a XP vai pelos
    abates e a leitura corrige o fator). u = 1 enquanto o grupo não foi medido de verdade (menos de duas leituras e
    nenhum trecho exato de PARTY_EXACT_OK_MS fora do começo da gravação): a 2ª leitura ainda é pedida. Vale também com
    a divisão desligada agora: party_view soma cada pedaço pelo que ele foi."""
    pts = points(c, cfg)
    if len(pts) < 2 or not any(p[0] > 0 for p in pts):
        return None
    key = (id(c), repr(pts), len(c.death_log), len(c.hits) // 200, len(getattr(c, "exp_share", ()) or ()),
           repr([(cfg or {}).get(k) for k in EST_KEYS]))
    hit = _CACHE.get("prate")
    if hit is not None and hit[0] == key:
        return hit[1]
    res = None
    base = _level_base(c, cfg, min(p[1] for p in pts), max(p[1] for p in pts))
    pts = [p for p in pts if p[1] in base]
    ups = {t for t, _lv in getattr(c, "level_ups", ())}
    brk = _rate_breaks(c, cfg)
    cuts = _farm_cuts(c, READ_PASS_MS)
    for j in range(len(pts) - 1, 0, -1):
        e = pts[j]
        if e[3] <= 0 and not (e[0] in ups and unseen_now(c, cfg, e[0] - 1)):
            continue                      # a ponta: uma leitura, ou a subida de nível com o grupo matando longe
        lim = max([x for x in brk if x < e[0]] + [x for x in cuts if x <= e[0]] + [0])
        cand = [p for p in pts[:j] if p[0] >= lim and e[0] - p[0] >= PARTY_RATE_MIN_MS]
        if not cand:
            continue
        later = [p for p in cand if p[0] > 0]
        near = [p for p in later if e[0] - p[0] <= PARTY_SPAN_MS]
        s = near[0] if near else (later[-1] if later else cand[0])
        gain = base[e[1]] + e[2] - base[s[1]] - s[2] + _loss_across(c, cfg, s, e)
        if gain <= 0:
            continue
        longe, other = _seen_split(c, cfg, s[0], e[0])
        if longe < PARTY_RATE_MIN_MS or gain - other <= 0:
            continue
        exact = s[3] <= 0 and e[3] <= 0
        u = (s[3] + e[3]) / gain
        nread = sum(1 for p in pts if s[0] <= p[0] <= e[0] and p[3] > 0)
        if nread < 2 and not (exact and s[0] > 0 and longe >= PARTY_EXACT_OK_MS):
            u = 1.0                       # o ritmo do grupo varia de 5 em 5 min: ainda não mediu o grupo de verdade
        res = dict(rate=(gain - other) / float(longe), t0=s[0], t1=e[0], u=u, exact=exact, longe=longe)
        break
    _CACHE["prate"] = (key, res)
    return res


def party_view(c, cfg):
    """Os números da tela da XP num grupo com a divisão igual, pelas leituras: dict(xp = ganha desde o começo da
    gravação até agora, per_min, rate, u), ou None (fora do grupo ou sem ritmo medido). Até o último ponto conhecido a
    XP é a que a barra mostrou; dali até agora, o ritmo medido."""
    pr = party_rate(c, cfg)
    if not pr:
        return None
    pts = points(c, cfg)
    total = 0.0
    for a, b in zip(pts, pts[1:]):
        if b[1] == a[1]:
            total += b[2] - a[2] + death_loss(c, cfg, a[0], a[2], a[1], b[0])[0]
        elif b[1] == a[1] + 1 and not b[3]:             # a subida de nível: o resto do nível e o que já tem no novo
            nd = need(c, cfg, a[1])
            if not nd:
                return None
            total += nd - a[2] + b[2]
        else:
            return None
    if c.now > pts[-1][0]:                # depois do último ponto: o ritmo nos pedaços "longe", os abates vistos fora
        longe, other = _seen_split(c, cfg, pts[-1][0], c.now)
        total += pr["rate"] * longe + other
    return dict(xp=max(0.0, total), per_min=pr["rate"] * 60000.0, rate=pr["rate"], u=pr["u"])


def party_est(c, cfg, est, rng=None):
    """A estimativa da tela num grupo com a divisão igual (party_now): o total e o ritmo pelas leituras (party_view),
    com est["party"] = "leituras"; sem ritmo medido ainda, est["party"] = "vistos" (só os abates que a gravação viu,
    abaixo do real). Fora do grupo, ou num recorte (uma luta), a estimativa como veio. As leituras seguem valendo com
    a divisão desligada (uma saída de membro) e depois que o grupo acaba: o ritmo do grupo só até ali, e o ritmo por
    minuto passa a ser a média da gravação quando o grupo deixa de matar longe (unseen_lately)."""
    if rng is not None or est.get("net"):
        return est                        # a XP exata da rede já tem os abates do grupo, vistos ou não
    pv = party_view(c, cfg)
    if pv is None:
        if not unseen_now(c, cfg):
            return est
        out = dict(est)
        out["party"] = "vistos"
        return out
    out = dict(est)
    nxt = c.session.next_exp
    per_min = pv["per_min"]
    if not unseen_lately(c, cfg):
        per_min = pv["xp"] * 60000.0 / c.now if c.now > 60000 else pv["per_min"]
    # "subidas": nenhuma leitura digitada, o ritmo veio das subidas de nível no grupo
    src = "leituras" if readings(c, cfg) else "subidas"
    out.update(xp=pv["xp"], per_min=per_min, per_hour=per_min * 60, party=src, party_u=pv["u"],
               per_min_pct=(100.0 * per_min / nxt) if nxt else None,
               per_hour_pct=(6000.0 * per_min / nxt) if nxt else None,
               pct=(100.0 * pv["xp"] / nxt) if nxt else None)
    return out


def _party_wanted(c, cfg):
    """A faixa com membros matando longe (cenário "longe"): lá a leitura é o único jeito de saber a XP que não se vê
    (o cardeal pode não ver abate nenhum). Num mapa de caça, no máximo READ_MAX leituras (teste65): a 1ª quando o
    ritmo firmou (READ_LONGE_FIRST_MS no mapa: os grupos demoram a se formar), a 2ª pelo menos READ_LONGE_GAP_MS depois
    (ou o tempo de a barra andar READ_ASK_PCT no ritmo provisório), até READ_ASK_MAX_MS. Quem demora para informar não
    perde a conta: o ritmo vai da 1ª à 2ª leitura, quando ela vier."""
    if not _hunt_map(c):
        return False
    since = _party_since(c)
    rs = [r for r in readings(c, cfg) if r[0] >= since]
    pr = party_rate(c, cfg)
    u = pr["u"] if pr and pr["t1"] >= since else None
    if len(rs) >= READ_MAX or (u is not None and u <= READ_GOOD_U):
        return False
    if not rs:
        return c.now - since >= READ_LONGE_FIRST_MS
    gap = READ_LONGE_GAP_MS
    nd = need(c, cfg, rs[-1][1])
    if pr and pr["rate"] > 0 and nd:
        gap = max(gap, READ_ASK_PCT / 100.0 * nd / pr["rate"])
    return c.now - rs[-1][0] >= min(gap, READ_ASK_MAX_MS)


def reading_busy(c, cfg):
    """O mapa de farm de agora já tem leituras e elas mediram ou ainda vão medir (o aviso amarelo pede a próxima): o
    aviso de gravar de novo fica quieto. Volta só se as READ_MAX leituras não deram medida que calibre."""
    st = reading_state(c, cfg)
    if not st["n"]:
        return False
    return (st["u"] is not None and st["u"] <= READ_MAX_U) or st["n"] < READ_MAX


def _ask_due(c, cfg, st, rows):
    """Com os abates à vista, a leitura é pedida quando vale mais (teste65, proposta 4): a 1ª quando a barra andou
    READ_ASK_PCT desde o último ponto exato (pela estimativa) ou depois de READ_ASK_MAX_MS de farm; a 2ª, só se a 1ª
    ficou larga, quando a barra andou o dobro do que tinha andado na 1ª (a meia casa pesa a metade) ou
    READ_ASK_MAX_MS depois dela. O fator é XP por abate: o começo lento não atrapalha, e uma leitura tardia mede mais
    (o usuário: "temos que pensar em um cenário no qual o usuário demora muito para informar a xp").
    Com o evento do servidor ainda sem conferência (server_open), a 1ª é pedida pela estimativa com o maior evento da
    lista, desde que o trecho já sirva para medir o evento (o tamanho de _big: CALIBRATE_MIN_MS ou CALIBRATE_MIN_FRAC
    do nível pela lista)."""
    cuts = _farm_cuts(c, READ_PASS_MS)
    cut = cuts[-1] if cuts else 0
    an = [p for p in anchors(c) if cut <= p[0] <= c.now]
    rs = [r for r in readings(c, cfg) if cut <= r[0] <= c.now]
    if an:                                # ponto exato neste mapa de farm: uma leitura mede sozinha
        t0, lv = an[-1][0], an[-1][1]
    elif rs:                              # o mapa de farm novo: a 1ª leitura dele é o ponto de partida
        t0, lv = rs[0][0], rs[0][1]
    else:
        return True                       # a leitura de partida no mapa novo, com o farm já começado
    nd = need(c, cfg, lv)
    farm0 = max(t0, rows[0]["t"])
    if not nd:
        return c.now - farm0 >= READ_ASK_MAX_MS
    gain = 100.0 * estimate(c, cfg, (t0, c.now))["xp"] / nd
    after = [r for r in rs if r[0] > t0]
    if not after:
        top = 1.0 + max(SERVER_CHOICES) / 100.0   # o maior evento multiplica a lista por isto, no máximo
        if (gain < READ_ASK_PCT <= gain * top
                and (c.now - t0 >= CALIBRATE_MIN_MS or gain >= 100.0 * CALIBRATE_MIN_FRAC) and server_open(c, cfg)):
            gain = 100.0 * estimate(c, _server_top(cfg), (t0, c.now))["xp"] / nd
        return gain >= READ_ASK_PCT or c.now - farm0 >= READ_ASK_MAX_MS
    last = after[-1][0]
    first = 100.0 * estimate(c, cfg, (t0, last))["xp"] / nd
    return gain >= max(2.0 * first, READ_ASK_PCT) or c.now - last >= READ_ASK_MAX_MS


def reading_wanted(c, cfg):
    """A tela da XP pede uma leitura da barra? Gravando (não num replay que já acabou), num mapa ainda sem medida (ou com
    a medida velha: stale_hint), menos de READ_MAX leituras e a medida pelas leituras ainda larga (acima de
    READ_GOOD_U), quando _ask_due diz que é a hora. Com membros matando longe (cenário "longe"), _party_wanted. No mapa
    medido, só com a faixa sem medida há dias ou o evento do servidor de outro dia (_measured_quiet)."""
    if getattr(c, "net", False) and getattr(c, "xp_gains", None):
        return False                      # a rede traz a XP exata: nada a digitar
    if (c.session.base_exp is not None and not getattr(c, "by_hand", False) and not getattr(c, "finished", False)
            and unseen_lately(c, cfg)):
        return _party_wanted(c, cfg)
    here = _hint_map(c, cfg) if c.session.base_exp is not None else None
    if not here or getattr(c, "by_hand", False):
        return False
    p = predict(cfg, c.session.gid, here, band_of(c.session.base_level))
    st = reading_state(c, cfg)
    if _measured_quiet(c, cfg, p, st):
        return False
    if st["n"] >= READ_MAX or (st["u"] is not None and st["u"] <= READ_GOOD_U):
        return False
    spans = [s for s, _e, m in c.map_spans() if map_key(m) == here]
    rows = [r for r in kills(c, (spans[-1] if spans else 0, c.now))[0] if r["xp"]]
    return len(rows) >= CALIBRATE_MIN_KILLS and _ask_due(c, cfg, st, rows)


def calibrating(c, cfg, wanted=None):
    """A estimativa do mapa de farm de agora ainda calibra pelas leituras e nada falta de quem joga agora (o usuário,
    teste60: "durante os 10 minutos de calibração pode aparecer um letreiro 'Estimativa de XP calibrando' na cor verde
    pro usuário ficar tranquilo de que está tudo certo"): as condições da faixa amarela (reading_wanted), com algum
    abate com XP no mapa (com membros matando longe, um mapa de caça), mas antes da hora de pedir (_ask_due,
    _party_wanted). Some quando a medida fica boa (READ_GOOD_U), com as READ_MAX
    leituras ou num mapa já medido. `wanted`: o reading_wanted já calculado."""
    if wanted is None:
        wanted = reading_wanted(c, cfg)
    if wanted or c.session.base_exp is None or getattr(c, "by_hand", False) or getattr(c, "finished", False):
        return False
    if getattr(c, "net", False) and getattr(c, "xp_gains", None):
        return False
    if unseen_lately(c, cfg):
        if not _hunt_map(c):
            return False
        since = _party_since(c)
        rs = [r for r in readings(c, cfg) if r[0] >= since]
        pr = party_rate(c, cfg)
        u = pr["u"] if pr and pr["t1"] >= since else None
        return len(rs) < READ_MAX and (u is None or u > READ_GOOD_U)
    here = _hint_map(c, cfg)
    if not here:
        return False
    p = predict(cfg, c.session.gid, here, band_of(c.session.base_level))
    st = reading_state(c, cfg)
    if _measured_quiet(c, cfg, p, st):
        return False
    if st["n"] >= READ_MAX or (st["u"] is not None and st["u"] <= READ_GOOD_U):
        return False
    spans = [s for s, _e, m in c.map_spans() if map_key(m) == here]
    # antes do primeiro abate com XP no mapa (a cidade, a chegada), nada a calibrar ainda
    return any(r["xp"] for r in kills(c, (spans[-1] if spans else 0, c.now))[0])


def level_segments(c, cfg):
    """Trechos da gravação com a XP real exata: de um ponto exato até a subida de nível seguinte.
    [(início, fim, XP real)]. Fica de fora o nível em que um abate sozinho vale 10% ou mais do nível, e o seguinte:
    a sobra do abate que subiu passa para o nível novo sem aparecer (um Salgueiro dá mais que o nível 1 inteiro)."""
    out = []
    an = anchors(c)
    cut = getattr(c, "reset_t", None)   # o Zerar apagou os abates de antes: trecho que começou antes dele não mede
    lumpy = False                       # o nível anterior tinha abates grandes: o começo deste não é exato
    for (t0, lv, x0), (t1, lv1, _x) in zip(an, an[1:]):
        nd = need(c, cfg, lv)
        was, lumpy = lumpy, bool(nd) and _lumpy(c, cfg, t0, t1, nd)
        if lv1 == lv + 1 and nd and not lumpy and not was and (cut is None or t0 >= cut):
            # o que os abates renderam de fato: a XP do nível mais o que as mortes sem seguro tiraram no caminho
            out.append((t0, t1, nd - x0 + death_loss(c, cfg, t0, x0, lv, t1)[0]))
    return out


LUMPY_FRAC = 0.10


def _lumpy(c, cfg, t0, t1, nd):
    """True se algum abate do trecho vale (pela lista, com os bônus) LUMPY_FRAC ou mais da XP do nível."""
    rows = estimate(c, calib_list(cfg), (t0, t1))["rows"]
    return any((r.get("total") or 0) >= LUMPY_FRAC * nd for r in rows)


# Morte: sem seguro o jogo tira 5% da XP do nível (nunca deixa abaixo de 0). Sem perda: o jogo gasta o Seguro
# Estendido no instante da morte (manda como item usado por quem grava); o Seguro de Vida e o período sem penalidade
# da conta ("Pen. de Morte") aparecem como status ativos na hora
DEATH_LOSS = 0.05
INSURANCE_ITEMS = {6413}                         # Seguro Estendido
INSURANCE_EFST = {251, 941}                      # CASH_DEATHPENALTY (Seguro de Vida), AID_PERIOD_DEADPENALTY
INSURANCE_MS = 2000
# Bônus por atacante: cada atacante a mais no monstro dá +5% sobre a parte de cada um. Medido em 2026-12-14 com a XP
# exata de 321 abates com outro atacante (uma semana de sessões da rede): com os dois batendo até a morte, quem grava
# recebeu a parte do dano dele × 1,05 (36 de 36 abates; × 1,10 com três atacantes; o bônus de MVP também vem × 1,05
# quando dois bateram no chefe). O rAthena dá +25% (exp_bonus_attacker), o que o programa usava: previa 19% a mais
# nesses abates. O teto de 12 atacantes é o do rAthena (não medido).
ATTACKER_BONUS = 0.05
ATTACKER_MAX = 12
# Só entra na divisão quem bateu no monstro há pouco. Na mesma medida: com o último golpe do outro a menos de 2 s da
# morte, a XP veio dividida (37 de 39); com ele a mais de 5 s, veio inteira, como sozinho (175 de 176: o monstro que
# outro jogador acertou e largou, o caso comum nos mapas cheios), mesmo com o outro ainda na tela (30 de 30: não é
# sair de perto nem teleportar que tira da divisão, é parar de bater); entre 2 s e 5 s, dos dois jeitos. No caso
# inverso (quem grava bateu, parou e outro matou mais de 30 s depois) não veio XP nenhuma (4 de 4). O programa somava
# o dano de todos na vida inteira do monstro e previa 20% a 60% a menos nesses abates. Se ninguém bateu nos últimos
# segundos (o monstro morreu de outra coisa), vale a soma da vida inteira, como antes.
SHARE_RECENT_MS = 3000
# a divisão igual do grupo (browiki, Grupo: "Ao dividir a experiência, haverá um bônus de EXP por membro do grupo": 2
# membros 120% no total, 3 140%, 4 160%... até 12 com 320%): a XP do abate vezes (1 + 20% por membro além do
# primeiro), dividida entre todos os membros que estão no mesmo mapa (member_on_map: a lista do grupo e os sinais)
EVEN_BONUS = 0.20
EVEN_MAX = 12


def insured(c, t):
    """A morte de quem grava em t não tirou XP (seguro gasto ou ativo)?"""
    me = c.me
    if any(who == me and item in INSURANCE_ITEMS and t - 200 <= u <= t + INSURANCE_MS
           for u, who, item in getattr(c, "item_uses", ())):
        return True
    if hasattr(c, "insured_msg") and c.insured_msg(t, INSURANCE_MS + 1000):
        return True                      # "O 'Seguro Estendido' foi consumido automaticamente, pois você morreu."
    return any(ef in INSURANCE_EFST and st <= t <= e + 50 for _a, ef, st, e in c.statuses(me))


def lost_deaths(c, t0=0, t1=None):
    """Instantes em que quem grava morreu sem seguro no trecho (cada uma tirou 5% da XP do nível). A morte dos
    últimos 2 s ainda espera: o aviso de que o seguro foi gasto chega logo depois dela."""
    t1 = c.now if t1 is None else t1
    me = c.me
    return [t for t, aid in c.death_log if aid == me and t0 <= t <= t1 and not insured(c, t)
            and c.now - t >= INSURANCE_MS]


def died_in(c, t0, t1):
    """True se quem grava morreu sem seguro no trecho (perdeu XP). Com o Seguro Estendido gasto (ou o Seguro de
    Vida ativo) a morte não tira nada."""
    return bool(lost_deaths(c, t0, t1))


def death_loss(c, cfg, t0, x0, lv, t1):
    """(XP que as mortes sem seguro de quem grava tiraram entre t0 e t1, quantas foram): cada uma tira 5% da XP do
    nível `lv`, nunca mais do que havia (x0 em t0 mais os abates até a morte, pela lista)."""
    deaths = lost_deaths(c, t0, t1)
    nd = need(c, cfg, lv) if deaths else None
    if not nd:
        return 0.0, 0
    lcfg = calib_list(cfg)                            # pela lista: a correção medida usa estes trechos
    lost = 0.0
    for td in deaths:
        here = x0 + (estimate(c, lcfg, (t0, td))["xp"] if td > t0 else 0.0) - lost
        lost += min(DEATH_LOSS * nd, max(0.0, here))
    return lost, len(deaths)


def death_text(n, pct):
    """Aviso curto das mortes sem seguro: "morte sem seguro −5%"."""
    from i18n import _
    p = "%.0f%%" % pct                                 # número inteiro: não depende da vírgula do idioma
    return (_("morte sem seguro −%s") % p) if n == 1 else (_("%d mortes sem seguro −%s") % (n, p))


def unsure(c, t0, t1):
    """O trecho tem XP que não vem dos abates (missão entregue): não calibra. A perda das mortes sem seguro é
    conhecida (5% do nível) e entra de volta na XP real do trecho (level_segments, exact_segments)."""
    return quest_in(c, t0, t1)


def quest_in(c, t0, t1):
    """True se quem grava concluiu ou entregou alguma missão no trecho: a XP da recompensa não vem de abate, então
    o trecho não serve para medir a XP dos abates (uma entrega de diária no Porão rendeu 3% do nível de uma vez).
    O fim de uma espera ("[Espera] ...") não conta: não dá XP. A missão que subiu o nível vem no mesmo instante da
    subida (LEVELUP_TICK_MS): conta para os dois trechos em volta dela. A entrega do lanche (handins) conta também."""
    lo = _quest_lo(c, t0)
    return (any(lo <= t <= t1 + LEVELUP_TICK_MS and not quest_wait(q) for t, q in getattr(c, "quests_done", ()))
            or bool(handins(c, (lo, t1 + LEVELUP_TICK_MS))))


# A entrega que sobe o nível chega no mesmo instante da subida (mesmo milissegundo, antes do pacote do nível): a XP
# dela é do nível que fechou, e a sobra passa para o nível novo sem aparecer
LEVELUP_TICK_MS = 50


def _at_levelup(ta, t, up=True):
    """True se a entrega em t foi a que subiu o nível no ponto exato ta (up: ta é uma subida, não o começo). O pacote
    da missão chega até uns 25 ms antes ou depois do pacote do nível (replays de leveling de 2026-12-06: de 23 ms
    depois a 18 ms antes)."""
    return up and abs(t - ta) <= LEVELUP_TICK_MS


def _quest_lo(c, t0):
    """De onde olhar as entregas de um trecho que começa em t0: se t0 é uma subida de nível, a entrega que a causou
    pode ter chegado milissegundos antes dela, e a sobra dessa recompensa está no nível novo sem aparecer (um trecho
    assim media 2,8 vezes a lista: o programa o tomava por limpo e calibrava o mapa com ele)."""
    if t0 > 0 and any(t == t0 for t, _lv in getattr(c, "level_ups", ())):
        return t0 - LEVELUP_TICK_MS
    return t0


def _list_xp(c, cfg, rng):
    """XP dos abates do trecho pela lista de bônus (sem correção e sem missões), ou None se não dá para medir: sem
    XP de abates, ou com abates sem XP conhecida que podem pesar (_kill_band)."""
    band = _kill_band(c, cfg, rng)
    return band[0] if band and band[0] else None


# Abate de monstro sem XP conhecida (cópia invocada nova, monstro de evento, monstro que o programa ainda não tem):
# antes, um só deixava o trecho inteiro sem medida, e com ele a troca do evento e as missões da gravação (160
# Quimeras da escolta do MVP de Amicitia, 2026-11-21, apagaram três gravações). Agora cada um vale entre 0 e o maior
# abate conhecido do trecho; se essa faixa inteira não passa de UNKNOWN_SHARE da lista, o trecho mede com eles pela
# metade dela (erro de no máximo metade disso). Faixa maior, ou um chefe sem XP conhecida, e o trecho não mede.
UNKNOWN_SHARE = 0.03


def _kill_band(c, cfg, rng):
    """(XP dos abates do trecho pela lista, meia largura da faixa dos abates sem XP conhecida), ou None quando eles
    podem pesar mais que UNKNOWN_SHARE (ou um deles é chefe). Sem abate desconhecido: (XP da lista, 0)."""
    est = estimate(c, calib_list(cfg), rng)
    kill = est["kill_xp"] + est.get("mvp_xp", 0.0)
    if not est["unknown"]:
        return kill, 0.0
    unk = [r for r in est["rows"] if r["xp"] is None]
    if any(_unknown_boss(c, r["mob"]) for r in unk):
        return None
    top = max((r["total"] or 0.0 for r in est["rows"] if r["xp"] is not None), default=0.0)
    width = len(unk) * top
    if not kill or width > UNKNOWN_SHARE * kill:
        return None
    return kill + width / 2.0, width / 2.0


def _unknown_boss(c, mob):
    """O monstro sem XP conhecida é chefe ou MVP (marca do pacote de aparecer ou classe no rAthena)? Esse pode valer
    muito mais que os comuns do trecho."""
    import meter
    return bool((getattr(c, "job_marks", None) or {}).get(mob)) or bool(meter.rathena_boss(mob))


def session_correction(c, cfg):
    """(real ÷ lista, XP real coberta, origem) desta gravação, ou None: as subidas de nível ("nivel") e os trechos
    medidos pelas leituras da XP que quem joga digitou ("leitura", com incerteza até READ_MAX_U)."""
    # os trechos já fecharam (terminam numa subida de nível ou numa leitura): não mudam com o que chega depois
    sig = (id(c), len(getattr(c, "level_ups", ())), len(getattr(c, "quests_done", ())),
           len(getattr(c, "quests_added", ())), repr(sorted((cfg or {}).get("xp_bonuses", {}).items())),
           repr(sorted(((cfg or {}).get("xp_server_band") or {}).items())), repr(readings(c, cfg)))
    hit = _CACHE.get("sc")
    if hit and hit[0] == sig:
        return hit[1]
    real = est = 0.0
    kind = "nivel"
    segs = [(t0, t1, gain, None) for t0, t1, gain in level_segments(c, cfg)] + reading_chains(c, cfg)
    for t0, t1, gain, u in segs:
        if unsure(c, t0, t1) or (u is not None and u > READ_MAX_U) or _unseen_in(c, cfg, t0, t1):
            continue
        e = _list_xp(c, cfg, (t0, t1))
        if e:
            real += gain
            est += e
            if u is not None:
                kind = "leitura"
    res = (real / est, real, kind) if est else None
    _CACHE["sc"] = (sig, res)
    return res


def _all_samples(cfg):
    """{personagem: [medidas que ainda valem]} de todos os personagens. Medida: [razão, XP coberta, quando, origem,
    mapa, abates, frágil (1/0), revisão da lista do mapa (só quando não é 0)]. Valem as de até 30 dias antes da mais
    nova de qualquer personagem e, na faixa de nível em que o automático trocou o evento do servidor, só as de depois
    da troca (server_since); as feitas com a lista de antes de um mapa que mudou (LIST_REV) não valem."""
    raw = {g: list((e or {}).get("samples") or []) for g, e in ((cfg or {}).get("xp_corr") or {}).items()}
    newest = max((_when(x[2]) for xs in raw.values() for x in xs if _when(x[2]) is not None), default=None)
    since = {}
    out = {}
    for g, xs in raw.items():
        band = _char_band(cfg, g)
        if band not in since:
            since[band] = _when(server_since(cfg, band)) if band else None
        cut = since[band]
        keep = [x for x in xs if _rev_ok(x) and (
            _when(x[2]) is None
            or ((newest is None or newest - _when(x[2]) <= CALIBRATE_FRESH_S) and (cut is None or _when(x[2]) >= cut)))]
        if keep:
            out[g] = keep
    return out


# O evento do servidor ainda sem conferência (o replay "up malaka", 2026-12-07: instalação nova, servidor com +100%,
# nível 245): a 1ª leitura esperava a estimativa do próprio programa chegar a READ_ASK_PCT, e a estimativa, sem o
# evento, andava a metade do real (2,11% em 33 min, com a barra em 3,86%): o pedido não apareceu na gravação inteira.
# Enquanto o evento da faixa de nível é uma incógnita, a 1ª leitura é pedida pela estimativa com o maior evento da
# lista (SERVER_CHOICES). No pior caso (não há evento nenhum, só o VIP) a barra andou ~0,9% e a meia casa pesa ±5%:
# abaixo de READ_MAX_U (calibra o mapa) e o bastante para separar os eventos, que diferem 29% ou mais; a 2ª leitura,
# pela regra de sempre, afina. Conferido o evento, volta a regra de sempre (uma leitura só costuma bastar).
def server_open(c, cfg):
    """O evento do servidor da faixa de nível de quem grava ainda é uma incógnita? No automático, sem evento deduzido
    para a faixa (cfg["xp_server_band"]), sem evento marcado na lista, sem conferência guardada (server_confirm) e sem
    medida nenhuma que corrija a lista (a desta gravação, a do mapa, a do personagem, a do registro: com ela a
    estimativa já segue a XP real)."""
    cfg = cfg or {}
    if (cfg.get("xp_mode") if cfg.get("xp_mode") in MODES else "auto") != "auto":
        return False                              # fora do automático a conta é a que a pessoa escolheu
    band = band_of(c.session.base_level)
    bands = cfg.get("xp_server_band") or {}
    own = _char_band(cfg, c.session.gid)
    if isinstance(bands.get(band), dict) or (own and isinstance(bands.get(own), dict)):
        return False
    if ((cfg.get("xp_bonuses") or {}).get("server") or {}).get("on"):
        return False                              # marcado, pela pessoa ou por uma versão de antes das faixas
    ok = cfg.get("xp_server_ok")
    if isinstance(ok, dict) and band in ok:
        return False
    return not correction(c, cfg)[0]


def server_confirm(cfg, bands=None, when=None):
    """Anota em cfg["xp_server_ok"] que o evento do servidor das faixas `bands` (todas, sem dizer) foi conferido em
    `when` ("AAAA-MM-DD HH:MM"): a XP exata fechou com o que estava marcado (detect_server) ou a pessoa mexeu no evento
    à mão (a aba XP). O evento que o automático troca já fica em cfg["xp_server_band"]. True se a anotação mudou."""
    ok = cfg.get("xp_server_ok")
    if not isinstance(ok, dict):
        ok = cfg["xp_server_ok"] = {}
    changed = False
    for b in (bands or (band_of(0), band_of(BAND_LEVEL))):
        if ok.get(b) != (when or ""):
            ok[b] = when or ""
            changed = True
    return changed


def _server_top(cfg):
    """A configuração com o maior evento do servidor da lista (SERVER_CHOICES) marcado, em todas as faixas."""
    bon = dict((cfg or {}).get("xp_bonuses") or {})
    bon["server"] = dict(on=True, pct=float(max(SERVER_CHOICES)))
    return dict(cfg or {}, xp_bonuses=bon, xp_server_band={})


# O evento do servidor acaba ou começa sem aviso, e o replay não traz a XP (2026-12-16: o +100% de XP acabou; um Asceta
# 229 no mapa novo dele viu "150% por hora, 35 min" e levou 45, com o programa dizendo "vai subir" e 10% faltando: a
# faixa 200+ estava conferida em +100% pelas subidas de nível dos dias anteriores, e a lista andava 25% acima da XP
# real até a subida de nível trocar o evento). Num mapa sem medida a leitura já é pedida; num mapa medido, não: a
# previsão ficava alta até a próxima subida (horas no nível 240+). Com o evento conferido só num dia anterior do
# servidor, a primeira gravação do dia pede uma leitura também no mapa medido; ela corrige esta gravação na hora
# (session_correction) e, ao fechar, a conta do evento (detect_server) confere ou troca o evento com ela.
EVENT_DAY_H = 4               # o dia do servidor vira às 4 h (o reset das diárias)


def _server_day(secs):
    """O dia do servidor (datetime.date) de um instante em segundos de _when: vira às EVENT_DAY_H horas."""
    return (datetime.datetime(2000, 1, 1) + datetime.timedelta(seconds=secs - EVENT_DAY_H * 3600)).date()


def day_of(secs):
    """"DD/MM" de um instante em segundos de _when (para os textos)."""
    return (datetime.datetime(2000, 1, 1) + datetime.timedelta(seconds=secs)).strftime("%d/%m")


def event_checked(cfg, band):
    """Quando o evento do servidor da faixa `band` foi conferido pela última vez, em segundos de _when (None se nunca):
    a conferência guardada (server_confirm), a troca do automático (server_since) ou a medida exata mais nova da
    faixa (ela fecha com a lista do evento que valia)."""
    ok = ((cfg or {}).get("xp_server_ok") or {}).get(band)
    whens = [_when(ok) if isinstance(ok, str) else None, _when(server_since(cfg, band)), last_measure(cfg, band)]
    whens = [w for w in whens if w is not None]
    return max(whens) if whens else None


def event_stale(c, cfg):
    """O evento do servidor que vale para quem grava foi conferido só num dia anterior do servidor (event_checked)?
    No automático, fora da captura de rede (lá o servidor diz o evento ao entrar) e com o evento já conhecido (o
    evento em aberto é o server_open). Devolve o instante da última conferência (segundos de _when) ou None."""
    cfg = cfg or {}
    if (cfg.get("xp_mode") if cfg.get("xp_mode") in MODES else "auto") != "auto":
        return None
    if net_rates(c) is not None or net_exact(c, cfg) or not c.session.recorded_at or not c.session.base_level:
        return None
    rec = _when("%04d-%02d-%02d %02d:%02d" % tuple(c.session.recorded_at[:5]))
    if rec is None or server_open(c, cfg):
        return None
    last = event_checked(cfg, band_of(c.session.base_level))
    if last is None or _server_day(last) >= _server_day(rec):
        return None
    return last


def _measured_quiet(c, cfg, p, st):
    """No mapa de farm com medida exata (p de predict) nada a pedir? Sim, sem leitura nesta gravação, a não ser que a
    faixa esteja sem medida há dias (stale_hint) ou o evento do servidor seja de outro dia (event_stale); com o evento
    de outro dia, a leitura do dia que calibra (até READ_MAX_U) basta: o mapa já tem medida, não se pede a 2ª."""
    if not (p and p[1] in MEASURED) or stale_hint(c, cfg):
        return False
    if event_stale(c, cfg) is None:
        return not st["n"]
    return bool(st["n"]) and st["u"] is not None and st["u"] <= READ_MAX_U


def server_since(cfg, band):
    """Desde quando vale o evento do servidor que o automático deduziu para a faixa: "AAAA-MM-DD HH:MM" da gravação
    que o deduziu, ou None. As configurações de antes desta anotação valem desde o dia da última troca da faixa no
    registro de aprendizado que levou ao evento marcado agora."""
    e = ((cfg or {}).get("xp_server_band") or {}).get(band) if band else None
    if not isinstance(e, dict):
        return None
    since = e.get("since")
    if isinstance(since, str) and _when(since) is not None:
        return since
    if not e.get("auto") or not isinstance(e.get("pct"), (int, float)):
        return None
    cur = e["pct"] if e.get("on") else 0
    lrn = (cfg or {}).get("xp_learn")
    days = [x["date"] for x in ((lrn.get("server") if isinstance(lrn, dict) else None) or [])
            if isinstance(x, dict) and isinstance(x.get("date"), str) and x.get("band") in (band, None)
            and isinstance(x.get("new"), (int, float)) and x["new"] == cur and _when(x["date"][:10] + " 00:00")]
    return max(days)[:10] + " 00:00" if days else None


def _fresh_samples(c, cfg):
    """As medidas guardadas do personagem que ainda valem."""
    return _all_samples(cfg).get(str(c.session.gid), [])


def _weighted(samples):
    """(média das razões pesada pela XP de cada medida, nº de medidas) ou None. A medida frágil (os bônus ligaram ou
    desligaram no meio do trecho, e a lista dele depende do instante exato: _fragile) só entra quando o grupo não tem
    nenhuma firme. Na Amicitia (2026-11-21) uma gravação de aquecimento, com o Milagre, o manual, o Njord e o Cetro
    entrando aos poucos, puxava a média do mapa para baixo junto da medida firme de dois dias antes."""
    firm = [x for x in samples if not _fragile(x)]
    if firm:
        samples = firm
    w = sum(x[1] for x in samples)
    return (sum(x[0] * x[1] for x in samples) / w, len(samples)) if w else None


# A lista de um mapa mudou numa versão do programa (monstros com outra XP, mapa sem a tabela de nível): a medida feita
# nele com a lista de antes corrigia o erro que a lista tinha, e com a lista nova corrigiria em dobro (a Ilusão da
# Tartaruga media 0,75 no nível 150 e 10,8 no 249; com a lista de agora mede 1,0). Cada medida guarda a revisão da
# lista do mapa com que foi feita (oitavo campo da guardada, "lrev" no registro; sem marca: 0) e só vale a da revisão
# de agora. 1 (2026-12-07): Ursinho (XP e nível do LATAM), Tartaruga (sem a tabela de nível), Luanda (XP × 1,5)
LIST_REV = {"ein_d02_i": 1, "tur_d03_i": 1, "tur_d04_i": 1, "com_d02_i": 1}


def _rev_ok(x):
    """A medida guardada foi feita com a lista de agora do mapa dela (LIST_REV)?"""
    return (x[7] if len(x) >= 8 and x[7] else 0) == LIST_REV.get(_sample_map(x), 0)


def _fragile(x):
    """A medida guardada é frágil (sétimo campo, das versões que o anotam; as mais antigas contam como firmes)?"""
    return len(x) >= 7 and bool(x[6])


def _sample_map(x):
    return x[4] if len(x) >= 5 and x[4] else ""


def _sample_kills(x):
    return x[5] if len(x) >= 6 and x[5] else 100


def _baseline(samples):
    """O normal do personagem, para mapa que ele nunca mediu: a média dos mapas que rendem menos (até 8% acima do
    mais baixo). O Monster Spotlight só aumenta a XP, então os mapas sem evento ficam no grupo de baixo. Os mapas de
    outra versão no LATAM (foreign_map: a Biosfera rende uns 15% da lista) ficam de fora: puxariam o normal para
    baixo e todo mapa ainda sem medida sairia com a XP deles."""
    samples = [x for x in samples if not foreign_map(_sample_map(x))]
    by = {}
    for x in samples:
        if _sample_map(x):
            by.setdefault(_sample_map(x), []).append(x)
    means = {}
    for m, xs in by.items():
        w = _weighted(xs)
        if w:
            means[m] = w[0]
    if not means:
        w = _weighted(samples)
        return w[0] if w else None
    lo = min(means.values())
    w = _weighted([x for m, xs in by.items() if m in means and means[m] <= lo * (1 + BASE_SPREAD) for x in xs])
    return w[0] if w else None


MEASURED = ("mapa", "personagens", "registro")   # de onde vem a correção quando o mapa já tem medida exata


def predict(cfg, gid, mapname, band=None):
    """A correção de um personagem num mapa: (correção, de onde, nº de medidas) ou None. De onde:
    "mapa" — as medidas dele nesse mapa;
    "personagens" — o mapa medido por outros personagens: quanto ele rende a mais para eles (sobre o normal de cada
                    um), vezes o normal deste (1 se ele ainda não tem medida nenhuma);
    "registro" — o mapa medido em gravações anteriores que a configuração não guarda (a leitura da pasta, ou medidas
                 apagadas ao mudar os bônus): da mesma forma, quanto ele rendeu a mais sobre o normal da época;
    "personagem" — mapa que ninguém mediu: o normal dele."""
    allc = _all_samples(cfg)
    mine = allc.get(str(gid), [])
    m = map_key(mapname or "")
    if m:
        w = _weighted([x for x in mine if _sample_map(x) == m])
        if w:
            return w[0], "mapa", w[1]
    base_me = _baseline(mine) if mine else None
    if m:
        band = band or _char_band(cfg, gid)  # só os personagens da mesma faixa de nível emprestam medidas
        log_bands = _log_bands(cfg)
        for source, groups, skip in (("personagens", allc, str(gid)), ("registro", _log_samples(cfg), None)):
            eff = weight = 0.0
            n = 0
            for g, xs in groups.items():
                other = _char_band(cfg, g) if source == "personagens" else log_bands.get(g)
                if band and other and other != band:
                    continue
                on = [x for x in xs if _sample_map(x) == m] if g != skip else []
                b = _baseline(xs) if on else None
                w = _weighted(on) if on else None
                if b and w:
                    k = sum(_sample_kills(x) for x in on)       # entre personagens pesa pelos abates, não pela XP
                    eff += w[0] / b * k
                    weight += k
                    n += len(on)
            if weight:
                return (base_me or 1.0) * eff / weight, source, n
    if base_me:
        return base_me, "personagem", len(mine)
    return None


def _log_samples(cfg):
    """As medidas do registro de aprendizado no formato das guardadas ({personagem: [[razão, XP, quando, origem, mapa,
    abates, frágil]]}): sem as de trecho com entrega de missão e só as de até 30 dias antes da mais nova. O registro guarda
    tudo o que foi medido, também o que a configuração não tem: a leitura das gravações que já estavam na pasta e as
    medidas apagadas ao mudar os bônus. Como cada uma vale sobre o normal do personagem na época (predict), uma lista
    que mudou depois não atrapalha. Guardadas enquanto o registro não muda."""
    lrn = (cfg or {}).get("xp_learn")
    if not isinstance(lrn, dict) or not isinstance(lrn.get("measures"), list) or not lrn["measures"]:
        return {}
    key = (id(lrn), lrn.get("rev"), len(lrn["measures"]))
    hit = _CACHE.get("log")
    if hit and hit[0] == key:
        return hit[1]
    # sem as feitas com a lista de antes de um mapa que mudou (LIST_REV) e sem as da rede fora da faixa (odd: falta
    # algo grande na lista; ficam no registro só para o relatório)
    raw = [x for x in lrn["measures"] if isinstance(x, dict) and x.get("ratio") and x.get("map") and x.get("char")
           and not x.get("quests") and not x.get("party") and (x.get("gain") or 0) > 0 and not x.get("odd")
           and int(x.get("lrev") or 0) == LIST_REV.get(map_key(x["map"]), 0)]
    newest = max((_when(x.get("date")) for x in raw if _when(x.get("date")) is not None), default=None)
    out = {}
    for x in raw:
        w = _when(x.get("date"))
        if newest is not None and w is not None and newest - w > CALIBRATE_FRESH_S:
            continue
        out.setdefault(str(x["char"]), []).append([float(x["ratio"]), float(x["gain"]), x.get("date"), x.get("src"),
                                                   map_key(x["map"]), int(x.get("kills") or 0),
                                                   1 if x.get("fragile") else 0])
    _CACHE["log"] = (key, out)
    return out


def _log_bands(cfg):
    """{personagem: faixa de nível} pela medida mais nova de cada um no registro de aprendizado."""
    lrn = (cfg or {}).get("xp_learn")
    if not isinstance(lrn, dict) or not isinstance(lrn.get("measures"), list):
        return {}
    key = (id(lrn), lrn.get("rev"), len(lrn["measures"]))
    hit = _CACHE.get("logband")
    if hit and hit[0] == key:
        return hit[1]
    newest = {}
    for x in lrn["measures"]:
        if isinstance(x, dict) and x.get("char") and isinstance(x.get("level"), (int, float)):
            if str(x.get("date") or "") >= newest.get(str(x["char"]), ("", 0))[0]:
                newest[str(x["char"])] = (str(x.get("date") or ""), x["level"])
    out = {g: band_of(lv) for g, (_d, lv) in newest.items()}
    _CACHE["logband"] = (key, out)
    return out


def stored_correction(c, cfg, mapname=None):
    """(correção, nº de medidas) ou None. Com `mapname`, as medidas feitas nesse mapa, se houver (cada mapa rende
    de um jeito: o Monster Spotlight dá mais só a alguns monstros de alguns mapas); senão, todas as do
    personagem, menos as dos mapas de outra versão no LATAM (foreign_map), que só valem para eles."""
    samples = _fresh_samples(c, cfg)
    if mapname:
        here = [x for x in samples if _sample_map(x) == map_key(mapname)]
        if here:
            return _weighted(here)
    return _weighted([x for x in samples if not foreign_map(_sample_map(x))])


def map_corrections(c, cfg):
    """{mapa: correção} dos mapas que têm medidas próprias do personagem."""
    by = {}
    for x in _fresh_samples(c, cfg):
        if _sample_map(x):
            by.setdefault(_sample_map(x), []).append(x)
    out = {}
    for m, xs in by.items():
        w = _weighted(xs)
        if w:
            out[m] = w[0]
    return out


def own_samples(c, cfg, mapname=None):
    """Quantas medidas o personagem tem no mapa (o atual, sem `mapname`)."""
    m = map_key(mapname or c.map or c.session.map)
    return sum(1 for x in _fresh_samples(c, cfg) if _sample_map(x) == m)


def _kill_corrections(c, cfg, source, corr):
    """Função t -> correção do abate em t: com as medidas guardadas, a do mapa em que ele aconteceu (predict); a
    da subida de nível desta gravação vale para a gravação inteira."""
    if not source or source[0] != "medido" or source[1] in ("nivel", "leitura"):
        return lambda t: corr
    spans = sorted(c.map_spans())
    names = [map_key(m) for _s, _e, m in spans]
    if len(set(names)) <= 1:
        return lambda t: corr                            # um mapa só: a correção dele
    starts = [s for s, _e, _m in spans]
    memo = {}

    def at(t):
        i = bisect.bisect_right(starts, t) - 1
        m = names[i] if i >= 0 else ""
        if m not in memo:
            p = predict(cfg, c.session.gid, m, band_of(c.session.base_level)) if m else None
            memo[m] = p[0] if p else corr
        return memo[m]
    return at


def _when(text):
    """Segundos de uma data "AAAA-MM-DD HH:MM" das medidas guardadas (None se não der para ler)."""
    try:
        return (datetime.datetime.strptime(text, "%Y-%m-%d %H:%M") - datetime.datetime(2000, 1, 1)).total_seconds()
    except (TypeError, ValueError):
        return None


def correction(c, cfg):
    """A correção que vale agora: a das subidas de nível desta gravação, senão a média guardada.
    (correção, origem) ou (None, None)."""
    sc = session_correction(c, cfg)
    if sc:
        return sc[0], sc[2]
    # a do mapa em que quem grava está
    p = predict(cfg, c.session.gid, c.map or c.session.map, band_of(c.session.base_level))
    if p:
        return p[0], p[2]
    return None, None


def correction_kind(c, cfg):
    """De onde vem a correção agora: "nivel", "mapa", "personagens", "registro", "personagem" ou None."""
    sc = session_correction(c, cfg)
    if sc:
        return sc[2]
    p = predict(cfg, c.session.gid, c.map or c.session.map, band_of(c.session.base_level))
    return p[1] if p else None


def calibration_hint(c, cfg):
    """Mapa ainda sem medida (nem deste personagem, nem de outro, nem no registro de gravações anteriores), 10 min de
    farm nele e nenhuma subida de nível na gravação: a tela da XP sugere parar e gravar de novo (duas gravações
    seguidas dão a XP exata, e a previsão passa a valer para o mapa). Só quando gravar de novo mede mesmo este mapa
    (_remeasure_ok). Devolve o mapa ou None. Não aparece em replay que já acabou de gravar."""
    if net_exact(c, cfg):
        return None                              # a rede já mostra a XP exata: não há o que pedir
    here = _hint_map(c, cfg)
    if not here or reading_busy(c, cfg) or party_now(c):
        return None
    p = predict(cfg, c.session.gid, here, band_of(c.session.base_level))
    if p and p[1] in MEASURED:
        return None
    return here if _remeasure_ok(c, cfg, here) else None


def stale_hint(c, cfg):
    """Nenhuma medida exata na faixa de nível do personagem (dele ou dos outros personagens da faixa) há STALE_S: a
    tela da XP sugere gravar de novo, como no mapa sem medida. O evento do servidor só se ajusta numa medida exata
    (detect_server): quando ele acaba, sem medida nova a previsão continua com o evento por dias (a XP ~40% acima do
    real com VIP, Cetro e evento de +100%). Mesmas condições do calibration_hint (gravando, 10 min de farm, gravar de
    novo mede mesmo). Devolve há quantos dias foi a última medida, ou None."""
    if net_exact(c, cfg):
        return None
    here = _hint_map(c, cfg)
    if not here or not c.session.recorded_at or reading_busy(c, cfg) or party_now(c):
        return None
    last = last_measure(cfg, band_of(c.session.base_level))
    rec = _when("%04d-%02d-%02d %02d:%02d" % tuple(c.session.recorded_at[:5]))
    if last is None or rec is None:
        return None
    age = rec + c.now / 1000.0 - last
    if age < STALE_S or not _remeasure_ok(c, cfg, here):
        return None
    return int(age // 86400)


def last_measure(cfg, band):
    """Quando foi a medida exata mais nova dos personagens da faixa `band` (as guardadas na configuração e as do
    registro de aprendizado), em segundos de _when; None sem nenhuma."""
    dates = [x[2] for g, xs in ((cfg or {}).get("xp_corr") or {}).items() if isinstance(xs, dict)
             and _same_band(cfg, g, band) for x in (xs.get("samples") or [])]
    lrn = (cfg or {}).get("xp_learn")
    if isinstance(lrn, dict) and isinstance(lrn.get("measures"), list):
        dates += [x.get("date") for x in lrn["measures"] if isinstance(x, dict)
                  and band_of(x.get("level")) == band and isinstance(x.get("level"), (int, float))]
    whens = [w for w in (_when(d) for d in dates) if w is not None]
    return max(whens) if whens else None


def _hint_map(c, cfg):
    """O mapa onde quem grava está, se a tela da XP pode sugerir gravar de novo: modo automático ou medido, gravando
    (não num replay que já acabou), personagem conhecido e nenhuma subida de nível na gravação (ela já mede)."""
    mode = cfg.get("xp_mode") if cfg.get("xp_mode") in MODES else "auto"
    if mode not in ("auto", "medido") or getattr(c, "finished", False) or not c.session.gid:
        return None
    if c.session.base_exp is None or getattr(c, "level_ups", None):
        return None
    return map_key(c.map or c.session.map) or None


def _remeasure_ok(c, cfg, here):
    """Gravar de novo agora mede mesmo o mapa `here`? 10 min de farm nele, e o trecho desde o começo da gravação sem
    entrega de missão, sem abates sem XP conhecida que pesem (_kill_band), sem Zerar, e com a XP dos abates dele
    deste mapa (senão a pessoa reiniciava e o aviso voltava)."""
    spans = [s for s, _e, m in c.map_spans() if map_key(m) == here]
    rows = [r for r in kills(c, (spans[-1] if spans else 0, c.now))[0] if r["xp"]]
    if len(rows) < CALIBRATE_MIN_KILLS or c.now - rows[0]["t"] < CALIBRATE_MIN_MS:
        return False
    an = anchors(c)
    t0 = an[-1][0] if an else 0                      # o trecho que a gravação seguinte vai medir (exact_segments)
    cut = getattr(c, "reset_t", None)
    if ((cut is not None and cut > t0) or unsure(c, t0, c.now)
            or (kills(c, (t0, c.now))[1] and _kill_band(c, cfg, (t0, c.now)) is None)):
        return False
    return _kill_map(c, t0, c.now) == here


def meter_name(mob):
    """Nome do monstro pela base do programa (None se ela não conhece)."""
    import meter
    return meter.monster_name(mob)


def _learn(cfg):
    """O registro do que o programa aprende (cfg["xp_learn"]): medidas, mudanças nos mapas, evento do servidor e
    monstros sem XP na base. Só neste PC; o relatório (xpreport) mostra sem nada pessoal."""
    lrn = cfg.setdefault("xp_learn", {})
    for k, v in (("measures", []), ("unknown", {}), ("server", []), ("changes", []), ("drops", {}), ("names", {}),
                 ("quests", []), ("maps", {})):
        if not isinstance(lrn.get(k), type(v)):
            lrn[k] = v
    if not isinstance(lrn.get("secret"), str):
        # sorteio feito uma vez neste PC: as marcas dos registros no relatório (para não contar duas vezes o que vier
        # repetido em relatórios seguidos) não deixam descobrir o nome da gravação
        lrn["secret"] = os.urandom(8).hex()
        touch_learn(lrn)
    return lrn


def touch_learn(lrn):
    """Marca que o registro de aprendizado mudou: o widget grava o arquivo dele (aprendizado.json) na próxima vez
    que salvar a configuração."""
    lrn["rev"] = int(lrn.get("rev") or 0) + 1


def _measure_log(c, cfg, t0, t1, gain, ratio, mapname, src, when):
    """Uma medida para o registro: quando, mapa, duração, abates, real ÷ lista, classe e nível, mortes, missões,
    bônus (quanto do trecho cada um valeu), os monstros que mais renderam e quantos abates foram divididos."""
    rows = kills(c, (t0, t1))[0]
    base = {}
    for r in rows:
        if r["xp"]:
            base[r["mob"]] = base.get(r["mob"], 0.0) + r["xp"]
    tot = sum(base.values()) or 1.0
    mobs = [[m, round(100.0 * v / tot)] for m, v in sorted(base.items(), key=lambda kv: -kv[1])[:6]]
    bon = {}
    for k, v in sim_real(c, cfg, (t0, t1)).items():
        if v.get("cover") is None:
            if v.get("counted"):
                bon[k] = [100, v["pct"]]
        elif v["cover"] > 0.005:
            bon[k] = [round(100 * v["cover"]), v["pct"]]
    mine = [t for t, aid in c.death_log if aid == c.me and t0 <= t <= t1]
    lost = len(lost_deaths(c, t0, t1))
    # cada entrega de missão com os bônus ativos no instante: juntando relatórios, diz quais multiplicam a XP dela
    wins, sets = windows(c, cfg), settings(cfg, c)
    quest_at, edge = [], []
    ups = [t for t, _lv in getattr(c, "level_ups", ())]
    turned = list(getattr(c, "quests_done", ())) + [(t, q) for t, q, _i in handins(c)]
    for t, q in sorted(turned):
        if t0 <= t <= t1 + LEVELUP_TICK_MS:
            on = {}
            for b in BONUSES:
                if b["key"] in QUEST_LOG_KEYS:
                    pct = _pct_at(b, t, wins, sets)
                    if pct is not None:
                        on[b["key"]] = pct
            quest_at.append([q, on])
            # entregue no instante de uma subida: a sobra passou para o outro nível sem aparecer (não serve para medir)
            at_start = t0 in ups and t <= t0 + LEVELUP_TICK_MS
            at_end = abs(t - t1) <= LEVELUP_TICK_MS and any(abs(u - t1) <= LEVELUP_TICK_MS for u in ups)
            if at_start or at_end:
                edge.append(q)
    return dict(src=src, date=when, map=mapname, mins=round((t1 - t0) / 60000.0, 1), kills=len(rows), ratio=ratio,
                gain=int(gain), char=str(c.session.gid), job=c.session.job, level=level_at(c, t0), deaths=lost,
                insured=len(mine) - lost, quests=[x[0] for x in quest_at],
                quest_at=quest_at, edge=edge, bonus=bon, mobs=mobs,
                shared=sum(1 for r in rows if r.get("attackers", 1) > 1),
                even=sum(1 for r in rows if r.get("even")),
                mvp=int(sum(v for t, v in getattr(c, "mvp_exp", ()) if t0 <= t <= t1)),
                party=len(c.party), spot_list=bool(event_spots(c)), unknown=sum(1 for r in rows if r["xp"] is None))


def _learn_recording(c, cfg, name, when, logs):
    """Guarda no registro as medidas desta gravação (refeitas se ela for lida de novo; `logs` None: as que ele já
    tem ficam) e os monstros que não têm XP na base, com o mapa de cada abate."""
    lrn = _learn(cfg)
    if logs is not None:
        lrn["measures"] = ([x for x in lrn["measures"] if not str(x.get("src", "")).startswith(name + "#")]
                           + logs)[-LEARN_KEEP:]
    from i18n import _
    for r in kills(c)[0]:                    # o nome que o jogo mostrou (monstros novos não estão na base)
        nm = r["name"]
        if (nm and not nm.startswith("\x1c") and nm != _("Monstro %d") % r["mob"] and str(r["mob"]) not in
                lrn["names"] and not meter_name(r["mob"])):
            lrn["names"][str(r["mob"])] = nm
    spans = sorted(c.map_spans())
    starts = [s for s, _e, _m in spans]
    unknown = {}
    for r in kills(c)[0]:
        if r["xp"] is None or r.get("learned"):
            i = bisect.bisect_right(starts, r["t"]) - 1
            m = map_key(spans[i][2]) if i >= 0 else map_key(c.session.map)
            u = unknown.setdefault(r["mob"], dict(name=r["name"], maps={}))
            u["maps"][m] = u["maps"].get(m, 0) + 1
    for mob, u in unknown.items():
        e = lrn["unknown"].setdefault(str(mob), dict(name=u["name"], recs={}, maps={}))
        e["name"], e["last"] = u["name"], when[:10]
        e["recs"][name] = sum(u["maps"].values())            # a mesma gravação conta uma vez
        for m, n in u["maps"].items():
            e["maps"][m] = max(e["maps"].get(m, 0), n)
        if len(e["recs"]) > 40:
            e["recs"] = dict(list(e["recs"].items())[-40:])
    if len(lrn["unknown"]) > LEARN_UNKNOWN:
        keep = sorted(lrn["unknown"].items(), key=lambda kv: kv[1].get("last", ""))[-LEARN_UNKNOWN:]
        lrn["unknown"] = dict(keep)
    log_map_mix(lrn, c, name, when)
    drops = drop_log(c)
    if drops:
        lrn["drops"][name] = dict(date=when[:10], mobs=drops)
        rates = net_rates(c)
        if rates is not None:                 # a taxa de drop que o servidor informou na sessão (só a rede traz)
            lrn["drops"][name]["rate"] = rates["drop"]
        if len(lrn["drops"]) > LEARN_DROP_RECS:
            lrn["drops"] = dict(sorted(lrn["drops"].items(), key=lambda kv: kv[1].get("date", ""))[-LEARN_DROP_RECS:])
    touch_learn(lrn)                          # o widget salva quando muda (gravação sem XP exata também)


def drop_context(c):
    """Função t -> os bônus de drop ativos em quem grava no instante t, como texto curto ("252:100+983"; "-" sem
    nenhum): o efeito e, quando o jogo manda, o valor dele (o % do Chiclete)."""
    wins = []
    for ef in DROP_EFST:
        for s, e in c.lasting(ef):
            val = c.status_val.get((c.me, ef, s)) or 0
            wins.append((s, e, "%d:%d" % (ef, val) if val else "%d" % ef))

    def at(t):
        return "+".join(sorted({tag for s, e, tag in wins if s <= t <= e})) or "-"
    return at


def drop_log(c):
    """Drops da gravação para o registro: {monstro: {bônus de drop: [abates, {item: quantos caíram}]}}, dos monstros
    que quem grava matou dando a maior parte do dano (a chance de drop é a de quem mata), só nos abates isolados (sem
    outra morte de monstro até 0,35 s antes ou depois): numa rajada de mortes não dá para saber de quem caiu cada
    item, e contar os itens da rajada num abate só inflava a taxa."""
    ctx = drop_context(c)
    deaths = sorted((t, aid) for t, aid in c.death_log if c.entities.get(aid) is not None
                    and c.entities[aid].kind == "mob" and not c.is_friendly(aid))
    times = [t for t, _a in deaths]
    alone = set()                       # (aid, hora da morte): o jogo reaproveita o aid quando o monstro renasce
    for i, (t, aid) in enumerate(deaths):
        if (i == 0 or t - times[i - 1] > DROP_ALONE_MS) and (i + 1 == len(times) or times[i + 1] - t > DROP_ALONE_MS):
            alone.add((aid, t))
    by_death = {}
    for d in c.drops:
        if not d.get("fell"):
            continue
        j = bisect.bisect_right(times, d["t"]) - 1           # a última morte até o item cair
        if j >= 0 and d["t"] - times[j] <= DROP_ALONE_MS and (deaths[j][1], times[j]) in alone:
            by_death.setdefault((deaths[j][1], times[j]), []).append(d)
    out = {}
    for r in kills(c)[0]:
        if r.get("part", r["share"]) < 0.5 or (r["aid"], r["t"]) not in alone:      # a parte do dano, sem o bônus
            continue
        row = out.setdefault(str(r["mob"]), {}).setdefault(ctx(r["t"]), [0, {}])
        row[0] += 1
        for d in by_death.get((r["aid"], r["t"]), ()):
            row[1][str(d["item"])] = row[1].get(str(d["item"]), 0) + d["count"]
    return out


# Medida frágil: a XP pela lista do trecho depende muito do instante exato em que os bônus ligaram ou desligaram (o
# trecho que começa com Milagre, manual, Njord e Cetro entrando nos primeiros minutos). No estudo das 264 gravações
# da pasta (2026-11-21) esses trechos mediram bem na média, mas uma medida dessas que discorda das do mapa não prova
# que o mapa mudou: ela entra junto com as outras e não as apaga (_check_change)
TIMING_SHIFT_MS = 2 * 60000   # o teste: cada bônus que começou ou acabou no meio da gravação valendo 2 min depois
TIMING_FRAGILE = 0.10         # a lista do trecho muda mais que isso com o teste: a medida é frágil


def timing_sensitivity(c, cfg, rng):
    """Quanto a XP pela lista do recorte muda se cada bônus que começou ou acabou no meio da gravação tivesse valido
    TIMING_SHIFT_MS depois (fração; 0 = nada muda, negativo = a lista cai). Os bônus que já estavam ativos no começo
    da gravação e os que seguem até o fim ficam como estão."""
    rows = [r for r in kills(c, rng)[0] if r["xp"]]
    if not rows:
        return 0.0
    wins, sets, marks, spots = windows(c, cfg), settings(cfg, c), marks_of(c, cfg), event_spots(c)
    d, end = TIMING_SHIFT_MS, c.now - 1000
    late = {k: (ws if k == "spot" else [(s + d if s > 5000 else s, e + d if e < end else e, v) for s, e, v in ws])
            for k, ws in wins.items()}
    now_parts, late_parts = _Parts(wins, sets), _Parts(late, sets)
    pm = party_miracles(c)
    a = b = 0.0
    for r in rows:
        kf = kill_first(c, r, sets, pm)
        a += r["xp"] * factor_at(r["t"], wins, sets, r["mob"], marks, now_parts.at(r["t"]), spots, kf)
        b += r["xp"] * factor_at(r["t"], late, sets, r["mob"], marks, late_parts.at(r["t"]), spots, kf)
    return b / a - 1.0 if a else 0.0


def _check_change(cfg, gid, x, keep=None):
    """Medida nova que discorda das antigas do mesmo personagem no mesmo mapa (mais que 12% num trecho longo, 20%
    num curto): o mapa mudou (evento começou ou acabou). As medidas antigas desse mapa saem, de todos os personagens,
    e a mudança vai para o registro. `keep()` True: a medida discorda, mas não prova que o mapa mudou (medida frágil,
    replay aberto à mão): as antigas ficam e ela entra junto com elas."""
    m = _sample_map(x)
    p = predict(cfg, gid, m) if m else None
    if not p or p[1] != "mapa":
        return False
    fit = CHANGE_FIT[0] if _sample_kills(x) >= CHANGE_LONG_KILLS else CHANGE_FIT[1]
    if abs(x[0] / p[0] - 1.0) <= fit:
        return False
    if keep is not None and keep():
        return False
    t_new = _when(x[2])
    band = _char_band(cfg, gid)
    for g, e in ((cfg.get("xp_corr") or {}).items()):
        if not isinstance(e, dict) or not _same_band(cfg, g, band):
            continue                              # personagem de outra faixa de nível: as medidas dele ficam
        e["samples"] = [y for y in e.get("samples", []) if _sample_map(y) != m
                        or (t_new is not None and _when(y[2]) is not None and _when(y[2]) >= t_new)]
    lrn = _learn(cfg)
    lrn["changes"] = (lrn["changes"] + [dict(date=x[2][:10], map=m, old=round(p[0], 3), new=round(x[0], 3))])[-100:]
    touch_learn(lrn)
    _CACHE.pop("sc", None)
    return True


def calibrate(c, cfg, xp_after, live=True):
    """Guarda em cfg["xp_corr"][personagem] as medidas de "XP real ÷ XP pela lista" desta gravação: cada trecho
    até uma subida de nível e o trecho até a gravação seguinte (se ela começou logo depois). Trecho com menos de
    10 min não conta. Também anota a XP do nível que o jogo mandou (cfg["xp_levels"]). Devolve a correção média
    nova ou None. `live` False: replay aberto à mão, que pode ser de outro jogador (com outros bônus de conta):
    mede e guarda, mas não troca o evento do servidor nem apaga as medidas que o mapa já tem."""
    s = c.session
    if not getattr(c, "path", None) or not s.gid or not gear_ready():
        return None
    # a faixa de nível do personagem (BAND_LEVEL): o evento e as medidas dos outros só valem dentro dela
    e0 = (cfg.get("xp_corr") or {}).get(str(s.gid))
    if isinstance(e0, dict):
        was, now_band = e0.get("band"), band_of(s.base_level)
        bands = cfg.get("xp_server_band") or {}
        if was and was != now_band and now_band not in bands and isinstance(bands.get(was), dict):
            # passou de faixa: a nova, ainda sem evento deduzido, começa com o que ele já tinha (as medidas dele eram
            # sobre esse evento)
            cfg.setdefault("xp_server_band", {})[now_band] = dict(bands[was])
        e0["band"] = now_band
    if s.base_level and s.next_exp and s.next_exp != 999999999:
        cfg.setdefault("xp_levels", {}).setdefault(str(s.job), {})[str(s.base_level)] = s.next_exp
    remember_manual(c, cfg)
    remember_marks(c, cfg)
    segs = exact_segments(c, cfg, xp_after)
    detect_spot(c, cfg, segs)                    # marcas automáticas de versões anteriores saem
    if live:
        detect_server(c, cfg, segs)              # antes de medir: a correção é sobre a lista já acertada
    when = "%04d-%02d-%02d %02d:%02d" % tuple(s.recorded_at[:5])
    name = os.path.basename(c.path)
    since = _when(server_since(cfg, band_of(s.base_level)))
    if since is not None and _when(when) is not None and _when(when) < since:
        # gravação de antes da troca do evento da faixa (um replay antigo aberto à mão): a lista com o evento de hoje
        # não a mede, e a medida dela no registro, feita com o evento da época, fica como estava
        _learn_recording(c, cfg, name, when, None)
        return None
    new, logs = [], []
    reading_u = {(t0, t1): u for t0, t1, _g, u in reading_chains(c, cfg)}
    net = bool(getattr(c, "net", False) and getattr(c, "xp_gains", None))
    for t0, t1, gain, tag in segs:
        if not _big(c, cfg, t0, t1, gain):
            continue
        nm = None
        if net:
            # a rede: a XP que o servidor deu pelos abates do trecho ao lado da que a lista dá por eles. O abate que a
            # lista conta e não rendeu nada entra na lista: num replay comum ela o contaria do mesmo jeito. Missões e
            # XP que o grupo ganhou longe ficam de fora das duas (o servidor avisa cada ganho em separado)
            nm = _net_measure(c, cfg, (t0, t1))
            if nm is None:
                continue
            gain, est = nm["real"], nm["lista"] + nm["missed"]
        else:
            est = _list_xp(c, cfg, (t0, t1))
        if not est:
            continue
        m = _kill_map(c, t0, t1) or ""
        src = "%s#%s" % (name, tag)
        ratio = round(gain / est, 4)
        fragile = 1 if abs(timing_sensitivity(c, cfg, (t0, t1))) > TIMING_FRAGILE else 0
        if tag.startswith("leitura") and reading_u.get((t0, t1), 0) > READ_FIRM_U:
            fragile = 1                                # a leitura digitada ainda larga: só vale sem medida firme
        party = _party_in(c, t0, t1)
        unseen = party and not net and _unseen_in(c, cfg, t0, t1)
        log = dict(_measure_log(c, cfg, t0, t1, gain, ratio, m, src, when), fragile=fragile, party=1 if party else 0)
        lrev = LIST_REV.get(m, 0)                      # a revisão da lista do mapa com que esta medida é feita
        if lrev:
            log["lrev"] = lrev
        odd = False
        if net:
            if nm["far"] + nm["loose"] > NET_PASSIVE * gain:
                party = True                           # XP de abates dos outros chegando: o trecho conta como de grupo
            if _net_unsteady(nm):
                fragile = 1                            # algo mudou no meio que a lista não viu
            # fora da faixa: falta algo grande na lista (um efeito de antes da sessão?); não vira medida do mapa
            odd = not NET_RATIO_OK[0] <= ratio <= NET_RATIO_OK[1]
            log.update(fragile=fragile, party=1 if party else 0, net=1, odd=1 if odd else 0,
                       mob_ratio=_mob_ratios(nm))
        logs.append(log)
        if odd:
            continue
        # trecho com missão entregue, ou com XP que não se vê (membros matando longe), vai só para o registro; no
        # grupo com os abates à vista (leech, slaves, grupo junto) a medida vale para o mapa, mas frágil: a divisão do
        # grupo ainda não foi conferida com XP exata, e ela só vale enquanto o mapa não tiver uma firme (teste65). Na
        # rede a missão e a XP de longe já estão fora da medida
        if net or (not unsure(c, t0, t1) and not unseen):
            new.append([ratio, gain, when, src, m, len(kills(c, (t0, t1))[0]), 1 if party else fragile]
                       + ([lrev] if lrev else []))
    if net:
        net_learn(c, cfg)
        estimate(c, cfg)                               # as linhas dos abates voltam a ter os totais da conta da tela
    else:
        learn_quests(c, cfg, segs)
    _learn_recording(c, cfg, name, when, logs)
    if not new:
        return None
    entry = cfg.setdefault("xp_corr", {}).setdefault(str(s.gid), {})
    entry["band"] = band_of(s.base_level)
    entry["samples"] = [x for x in entry.get("samples", []) if not x[3].startswith(name + "#")]
    for x in new:
        # o mapa mudou: as medidas antigas dele saem; não por uma medida frágil nem por um replay aberto à mão
        _check_change(cfg, s.gid, x, keep=lambda x=x: not live or _fragile(x))
    entry["samples"] = (entry["samples"] + new)[-CALIBRATE_KEEP:]
    return stored_correction(c, cfg)[0]


def exact_segments(c, cfg, xp_after=None):
    """Trechos da gravação com a XP real exata: [(início, fim, XP real, rótulo)]. Cada subida de nível fecha um; com
    `xp_after`, o último vai até o começo da gravação seguinte do personagem, se ela começou logo depois."""
    s = c.session
    if getattr(c, "net", False) and getattr(c, "xp_gains", None):
        # a rede: a XP real dos abates de cada mapa de farm, sem precisar de subida de nível; só na sessão que
        # começou com o personagem entrando no jogo (net_trusted)
        return _net_segments(c, cfg) if NET_CALIBRATE and net_trusted(c) else []
    segs = [(t0, t1, gain, "%d" % i) for i, (t0, t1, gain) in enumerate(level_segments(c, cfg))]
    an = anchors(c)
    cut = getattr(c, "reset_t", None)   # Zerar depois do último ponto exato: os abates do trecho não estão todos
    nxt = xp_after(c.path, s) if xp_after is not None and getattr(c, "path", None) else None
    if an and nxt and nxt.get("exp") is not None and (cut is None or an[-1][0] >= cut):
        start, other = _seconds(s.recorded_at), _seconds(nxt["when"])
        if start is not None and other is not None and other - (start + c.now / 1000.0) <= CALIBRATE_GAP_S:
            t0, lv, x0 = an[-1]                 # do último ponto exato até o começo da gravação seguinte
            gain = None
            if nxt["level"] == lv:
                gain = nxt["exp"] - x0
            elif nxt["level"] == lv + 1 and need(c, cfg, lv):
                gain = need(c, cfg, lv) - x0 + nxt["exp"]
            if gain and gain > 0:
                segs.append((t0, c.now, gain + death_loss(c, cfg, t0, x0, lv, c.now)[0], "fim"))
    # os trechos medidos pelas leituras digitadas: só os que a XP exata não cobre (com a gravação seguinte logo depois,
    # o trecho do último ponto exato até ela é exato e vale mais que a leitura)
    last_exact = an[-1][0] if an else None
    fim = any(tag == "fim" for _a, _b, _g, tag in segs)
    for k, (t0, t1, gain, u) in enumerate(reading_chains(c, cfg)):
        if u <= READ_MAX_U and not (fim and last_exact is not None and t0 >= last_exact):
            segs.append((t0, t1, gain, "leitura%d" % k))
    return segs


def _big(c, cfg, t0, t1, gain):
    """O trecho serve para medir: 10 min ou 1% do nível, e pelo menos 3 abates."""
    nd = need(c, cfg, level_at(c, t0))
    big = t1 - t0 >= CALIBRATE_MIN_MS or (nd and gain >= CALIBRATE_MIN_FRAC * nd)
    return bool(big) and len(kills(c, (t0, t1))[0]) >= CALIBRATE_MIN_KILLS


def _manual_blind(c, t0, t1):
    """True se no trecho valeu um manual sem o valor (já ativo no começo da gravação) e sem um último % lembrado:
    a lista pode estar errada por causa dele, não do evento do servidor."""
    return any(v <= 0 and s < t1 and e > t0 for s, e, v in _lasting_vals(c, 250))


def _one_map(c, t0, t1):
    """O mapa do trecho, se ele se passou todo num mapa só (None se houve troca de mapa no meio)."""
    names = {map_key(m) for s, e, m in c.map_spans() if s < t1 and e > t0}
    return names.pop() if len(names) == 1 else None


def _kill_map(c, t0, t1):
    """O mapa do trecho pelos abates: o que deu pelo menos 95% da XP crua dos abates (map_key). A gravação que começa
    na cidade ou na entrada da torre e segue para o mapa de farm é medida do mapa de farm (antes ficava sem mapa, e o
    aviso de calibrar voltava). Sem abates com XP, o mapa único do trecho; None se a XP se divide entre mapas."""
    rows = [r for r in kills(c, (t0, t1))[0] if r["xp"]]
    if not rows:
        one = _one_map(c, t0, t1)
        return map_key(one) if one else None
    spans = sorted(c.map_spans())
    starts = [s for s, _e, _m in spans]
    by = {}
    for r in rows:
        i = bisect.bisect_right(starts, r["t"]) - 1
        m = map_key(spans[i][2]) if i >= 0 else map_key(c.session.map)
        by[m] = by.get(m, 0.0) + r["xp"]
    m, v = max(by.items(), key=lambda kv: kv[1])
    return m if m and v >= KILL_MAP_SHARE * sum(by.values()) else None


def detect_spot(c, cfg, segs=None, xp_after=None):
    """As marcas automáticas de spotlight por mapa (das versões anteriores) saem: agora cada mapa aprende quanto
    rende a mais com a XP exata (stored_correction por mapa) e a lista do evento conta monstro a monstro. As medidas
    feitas com uma marca automática saem junto (eram sobre a lista com ela). A marca feita à mão fica. Devolve o
    mapa que mudou ou None."""
    gone = [k for k, e in (cfg.get("xp_spot") or {}).items() if isinstance(e, dict) and e.get("auto")]
    for k in gone:
        del cfg["xp_spot"][k]
    entry = (cfg.get("xp_corr") or {}).get(str(c.session.gid))
    if gone and entry:
        drop = {map_key(k) for k in gone}
        entry["samples"] = [x for x in entry.get("samples", []) if _sample_map(x) not in drop]
    if gone:
        _CACHE.pop("sc", None)
    return map_key(gone[0]) if gone else None


def detect_server(c, cfg, segs=None, xp_after=None):
    """Deduz o evento do servidor da XP exata (só no modo automático). Em cada trecho exato que serve (sem entrega
    de missão, sem manual de valor desconhecido), a lista é refeita com o evento em 0, 50, 100 e 200%; se um deles
    fecha a 6% do real e o que está marcado erra mais de 12%, o programa marca esse (e esquece as medidas de antes
    desta gravação, que eram de outro evento). Vale só para a faixa de nível do personagem (BAND_LEVEL): o evento
    deduzido fica em cfg["xp_server_band"] (com "since", a gravação que o deduziu) e as medidas esquecidas são as dessa
    faixa. Devolve o % novo (0 = sem evento) ou None se nada mudou."""
    if (cfg.get("xp_mode") if cfg.get("xp_mode") in MODES else "auto") != "auto" or not _fresh(c) or not gear_ready():
        return None
    if net_rates(c) is not None:
        return None                               # o próprio servidor informou o evento nesta sessão (net_server)
    band = band_of(c.session.base_level)
    segs = exact_segments(c, cfg, xp_after) if segs is None else segs
    known = (cfg.get("xp_manual_last") or {}).get(str(c.session.gid))
    use = [(t0, t1, gain) for t0, t1, gain, _tag in segs
           if not unsure(c, t0, t1) and _big(c, cfg, t0, t1, gain) and (known or not _manual_blind(c, t0, t1))
           and not _foreign_in(c, t0, t1)           # a lista de outra versão diz nada do evento
           and not _party_in(c, t0, t1)]            # no grupo, abates fora da tela: a XP a mais não é do evento
    cur = settings(cfg, c)["server"]                # o da faixa do personagem
    now = cur["pct"] if cur["on"] else 0
    pcts = set(SERVER_CHOICES) | {now}
    lists = {}
    for pct in pcts:
        bon = dict(cfg.get("xp_bonuses") or {})
        bon["server"] = dict(on=pct > 0, pct=pct or 100)
        lists[pct] = [_list_xp(c, dict(cfg, xp_bonuses=bon, xp_server_band={}), (t0, t1)) for t0, t1, _g in use]
    # o trecho que não mede (abates sem XP conhecida que podem pesar) fica de fora; os outros ainda dizem o evento
    keep = [i for i in range(len(use)) if all(lists[p][i] for p in pcts)]
    real = sum(use[i][2] for i in keep)
    if not real:
        return None
    fits = {p: real / sum(lists[p][i] for i in keep) for p in pcts}
    use = [use[i] for i in keep]
    best = min(SERVER_CHOICES, key=lambda p: abs(fits[p] - 1.0))
    if best == now and abs(fits[now] - 1.0) <= SERVER_FIT:
        # a XP exata fechou com o evento marcado: a faixa está conferida (a 1ª leitura volta à regra de sempre)
        server_confirm(cfg, (band,), "%04d-%02d-%02d %02d:%02d" % tuple(c.session.recorded_at[:5]))
    if best == now or abs(fits[best] - 1.0) > SERVER_FIT or abs(fits[now] - 1.0) < SERVER_MISS:
        return None
    t_rec = _when("%04d-%02d-%02d %02d:%02d" % tuple(c.session.recorded_at[:5]))
    recent = [x for g, xs in _all_samples(cfg).items() if _same_band(cfg, g, band) for x in xs
              if t_rec is not None and _when(x[2]) is not None and t_rec - _when(x[2]) <= SERVER_RECENT_S]
    if fits[now] > 1.0:
        # XP acima da lista num mapa, mas as medidas recentes de outros mapas (dos personagens da faixa) fecham com
        # ela: é coisa do mapa (o spotlight dá mais a alguns monstros), não do servidor; a correção do mapa cuida
        here = {_kill_map(c, t0, t1) or "" for t0, t1, _g in use}
        other = [x for x in recent if _sample_map(x) and _sample_map(x) not in here
                 and not foreign_map(_sample_map(x))]
        w = _weighted([[x[0], _sample_kills(x)] for x in other])
        if w and abs(w[0] - 1.0) <= SERVER_FIT:
            return None
    when = "%04d-%02d-%02d %02d:%02d" % tuple(c.session.recorded_at[:5])
    cfg.setdefault("xp_server_band", {})[band] = dict(on=best > 0, pct=best or 100, auto=True, since=when)
    # as medidas de antes desta gravação (da faixa) saem todas, como quando a pessoa troca o evento à mão: as do último
    # dia foram feitas com o % errado, e as mais velhas, certas para a época delas, carregam o que a época tinha e a
    # lista não via. No teste do usuário (jor_ab02, 2026-11-25, o evento caiu de +100% para +50%) a primeira medida
    # depois da troca fechou exata (100,3%), mas três medidas da época do +100% (uma com uma marca da Oposição de fora da
    # gravação) deixavam a previsão do mapa 7% acima do real. O mapa sem medida nova usa o registro de aprendizado
    # (predict), que guarda o quanto cada mapa rende a mais sobre o normal.
    for g, e in (cfg.get("xp_corr") or {}).items():
        if isinstance(e, dict) and _same_band(cfg, g, band):
            e["samples"] = [x for x in e.get("samples", []) if t_rec is None or _when(x[2]) is None
                            or _when(x[2]) >= t_rec]
    lrn = _learn(cfg)
    lrn["server"] = (lrn["server"] + [dict(date="%04d-%02d-%02d" % tuple(c.session.recorded_at[:3]), old=now,
                                           new=best, band=band)])[-50:]
    touch_learn(lrn)
    _CACHE.pop("sc", None)
    return best


def learn_levels(c, cfg):
    """Ao vivo, a cada subida de nível: aprende a recompensa das missões dos níveis que acabaram de fechar (a conta de
    learn_quests), sem esperar a gravação seguinte começar. Com isso a missão que se repete a cada nível (as diárias
    da Sociedade de Monstros, renovadas com Água Mineral) já entra certa no nível seguinte da mesma gravação. Cada
    nível é visto uma vez; os rótulos são os mesmos da calibração (exact_segments), então a anotação no registro de
    aprendizado é trocada, não repetida, quando a gravação seguinte começa. True se aprendeu alguma."""
    if getattr(c, "net", False) and getattr(c, "xp_gains", None):
        # a rede traz a recompensa exata de cada entrega (net_learn, só na sessão desde o login); a conta pela lista
        # não entra: na sessão pega no meio do jogo a lista erra muito, e o erro iria todo para a missão
        return net_learn(c, cfg)
    if not QUEST_XP_ON or not gear_ready() or not getattr(c, "quests_done", None):
        return False
    upto = getattr(c, "quests_learned_upto", None)
    segs = [(t0, t1, gain, "%d" % i) for i, (t0, t1, gain) in enumerate(level_segments(c, cfg))
            if upto is None or t1 > upto]
    if not segs:
        return False
    c.quests_learned_upto = segs[-1][1]
    return learn_quests(c, cfg, segs)


def learn_quests(c, cfg, segs):
    """Aprende a XP das missões num trecho com XP exata: real − abates − as missões já conhecidas do trecho, quando
    isso pesa pelo menos um quarto dele (abaixo disso o erro dos abates engole a conta). Uma missão a medir: a
    recompensa dela. Várias entregues juntas (as diárias do mesmo NPC): o total dividido entre elas, valendo só
    quando forem entregues juntas de novo (sozinha, cada uma pode render bem diferente: em Hugel, de 8 a 48 milhões).
    Trecho sem abates também serve: gravar, entregar e gravar de novo dá a recompensa exata. A já conhecida só é
    reaprendida se errar mais de 15%. Fica de fora o trecho com uma entrega no instante de uma subida de nível, na
    ponta ou no começo: a sobra dela passa para o nível novo sem aparecer. Guarda a recompensa sem bônus em
    cfg["xp_quests"], que vale mais que a tabela (é o que o jogo pagou no LATAM). True se aprendeu alguma."""
    if not QUEST_XP_ON:
        return False
    corr0 = correction(c, cfg)[0]
    corr = corr0 or 1.0
    # sem medida exata dos abates (evento do servidor desmarcado, nenhum nível sem missão...) a lista pode errar
    # muito, e o erro iria todo para a missão: aí ela só é aprendida se pesar quase o trecho todo
    share_min = QUEST_LEARN_MIN if corr0 else QUEST_LEARN_BLIND
    learned = False
    name = os.path.basename(getattr(c, "path", None) or "")
    when = "%04d-%02d-%02d" % tuple(c.session.recorded_at[:3]) if c.session.recorded_at else ""
    for t0, t1, gain, tag in segs:
        qs = quest_rows(c, cfg, (_quest_lo(c, t0), t1 + LEVELUP_TICK_MS))
        if not qs or any(_at_levelup(t0, q["t"], t0 > 0) for q in qs) or _party_in(c, t0, t1):
            continue
        if tag != "fim" and any(abs(q["t"] - t1) <= LEVELUP_TICK_MS for q in qs):
            continue                                  # a entrega subiu o nível: a sobra dela não aparece
        band = _kill_band(c, cfg, (t0, t1))
        if band is None:
            continue                                  # abates sem XP conhecida que podem pesar
        kill, loose = band[0] * corr, band[1] * corr  # loose: o quanto eles podem mexer nos abates
        pending = [q for q in qs if q["xp"] is None or _quest_partners(cfg, q["quest"])]
        known = [q for q in qs if q not in pending]
        if pending:
            rest = gain - kill - sum(q["xp"] for q in known)
            if rest < share_min * gain or loose > QUEST_BAND * rest:
                continue
            ids = sorted({q["quest"] for q in pending})
            entries = []
            for q in pending:                     # a mesma missão entregue mais de uma vez conta em cada entrega
                entry = dict(base=int(round(rest / len(pending) / q["mult"])), level=level_at(c, q["t"]),
                             mult=round(q["mult"], 3), rule=QUEST_RULE)
                if len(ids) > 1:
                    entry["with"] = [i for i in ids if i != q["quest"]]
                entries.append((q, entry))
            if any(whole_level(e["level"], e["base"] * e["mult"], e["mult"]) for _q, e in entries):
                continue                          # os abates do trecho não entraram: não é a recompensa
            for q, entry in entries:
                cfg.setdefault("xp_quests", {})[str(q["quest"])] = entry
                _quest_log(cfg, "%s#%s" % (name, tag), q["quest"], entry, when, None)
            learned = True
        elif known and len({q["quest"] for q in known}) == 1 and not known[0].get("handin"):
            # a única missão do trecho, entregue uma vez ou mais (a Água Mineral renova a espera da Sociedade de
            # Monstros: a mesma missão várias vezes no dia, cada entrega com a recompensa inteira)
            q = known[0]
            rest = gain - kill
            if rest < share_min * gain or loose > QUEST_BAND * rest:
                continue
            entry = dict(base=int(round(rest / sum(x["mult"] for x in known))), level=level_at(c, q["t"]),
                         mult=round(q["mult"], 3), rule=QUEST_RULE)
            if whole_level(entry["level"], entry["base"] * entry["mult"], entry["mult"]):
                continue                              # os abates do trecho não entraram: não é a recompensa
            _quest_log(cfg, "%s#%s" % (name, tag), q["quest"], entry, when, q["base"])
            if abs(entry["base"] / q["base"] - 1.0) <= QUEST_RELEARN_FIT:
                continue                              # a recompensa conhecida confere
            cfg.setdefault("xp_quests", {})[str(q["quest"])] = entry
            learned = True
    return learned


def _quest_log(cfg, src, qid, entry, when, known):
    """Anota no registro de aprendizado uma recompensa medida (vai para o relatório): a missão, a recompensa sem
    bônus, o nível, o multiplicador da hora, as missões com que ela veio junto e a recompensa que o programa já
    conhecia (quando a medida só confere a tabela). A mesma gravação lida de novo troca a anotação."""
    lrn = _learn(cfg)
    obs = dict(src=src, quest=qid, base=entry["base"], level=entry.get("level"), mult=entry.get("mult"), date=when)
    if entry.get("with"):
        obs["with"] = list(entry["with"])
    for k in ("paid", "net", "mir", "doubt", "rule"):   # da rede: quanto o servidor pagou, se o Milagre dobrou, medida em dúvida
        if entry.get(k) is not None:
            obs[k] = entry[k]
    if known:
        obs["known"] = int(round(known))
    lrn["quests"] = ([x for x in lrn["quests"] if not (x.get("src") == src and x.get("quest") == qid)]
                     + [obs])[-LEARN_QUESTS:]
    touch_learn(lrn)


def _quest_partners(cfg, qid):
    """As missões com que esta foi aprendida em grupo (o total do grupo dividido entre elas), ou um conjunto vazio."""
    learned = ((cfg or {}).get("xp_quests") or {}).get(str(qid))
    if not isinstance(learned, dict) or learned.get("rule") != QUEST_RULE:
        return set()
    return set(learned.get("with") or ())


# Bônus de XP. Os detectáveis valem só enquanto o status está ativo em quem grava; os consumíveis (manuais)
# competem entre si: vale só o maior. A conta foi medida abate a abate com a XP exata que o servidor manda pela
# rede (capturas de 2026-11-11, mais de 1.300 abates; o replay não grava esses pacotes):
#
#     XP = XP do monstro × penalidade × [ (1 + g) × (1 + k) + p ] × (1 + primeiro passo)
#
#   g ("role" g): evento do servidor e os bônus de conta (VIP, Cetro);
#   k: o que aumenta a XP de cada abate e multiplica só o grupo g: texto dos itens e Banquete de Njord;
#   p: o que soma por fora, sobre a XP crua do monstro: manuais e o Kafra Buff (status "Manual de Mascar");
#   primeiro passo: Milagre (+100%, dobra tudo) ou, sem ele, o alvo da Oposição no dia certo (mark_pct).
# Fatores medidos com evento 100, VIP 20, Cetro 30 e Kafra 50: 3,000; com 15% de itens 3,375; com Njord 4,875;
# com Milagre o dobro; com manual de 100% mais 1,0 antes de dobrar. VIP + Cetro e Kafra valem os mesmos 50
# pontos em quem foi medido, então qual dos dois fica em g é o mais provável (o Kafra é da família dos manuais),
# não medido. O bônus das missões é outra conta: quest_mult.
# Evento do servidor e outros não aparecem no replay: a pessoa marca. val=True: o % vem do status quando o
# jogo manda (Njord 60, manual 50...).
BONUSES = [
    dict(key="server", name="Evento do servidor", pct=100, status=None, on=False, role="g"),
    dict(key="vip", name="VIP (Bônus de EXP II, 30 dias)", pct=20, status=984, on=True, lasting=True, role="g"),
    dict(key="scepter", name="Cetro do Coração Lunar (Bônus de EXP, 24 h)", pct=30, status=939, on=True, lasting=True,
         role="g"),
    dict(key="kafra", name="Kafra Buff / Manual Kafra (7 dias)", pct=50, status=1085, on=True, lasting=True, role="p"),
    dict(key="manual", name="Manual de combate (consumível)", pct=50, status=250, on=True, group="consumível",
         lasting=True, val=True, role="p"),
    dict(key="njord", name="Banquete de Njord", pct=60, status=78, on=True, val=True, role="k"),
    dict(key="miracle", name="Milagre Solar, Lunar e Estelar (multiplica os outros bônus)", pct=100,
         status="milagre", on=True, role="first"),
    # spotlight: os monstros da lista do evento rendem mais (event_spots, com o % de cada um); para os de fora da
    # lista vale o mapa marcado (cfg xp_spot, à mão ou pelo automático), com o % do mapa. Multiplica tudo
    dict(key="spot", name="Monster Spotlight (lista do evento ou mapa marcado)", pct=20, status="mapa", on=True,
         val=True, role="spot"),
    dict(key="gear", name="Equipamentos, visuais e cartas (texto dos itens)", pct=0, status="equipamento", on=True,
         val=True, role="k"),
    # bônus "[Durante o Evento]" do texto dos itens (ex.: Carta Baby Shark): o evento do item costuma acabar antes
    # do item sair do jogo, então fica desligado até a pessoa marcar
    dict(key="gear_event", name="Bônus de evento dos itens ([Durante o Evento])", pct=0, status=None, on=False),
    dict(key="other", name="Outros (equipamentos, cartas, alvos do ódio...)", pct=0, status=None, on=False),
]
# manuais de XP (consumíveis; não acumulam entre si), com o bônus do texto do item na LATAM (Divine Pride)
MANUALS = [("Manual de Combate", 50), ("Manual de Combate com Chiclete", 50), ("Manual de Campo Avançado", 100),
           ("Enciclopédia de Combate", 200), ("Manual de Combate HE", 200), ("Manual de Combate x3", 300)]
# "auto" (padrão): a lista, com a correção medida assim que existir uma, e o evento do servidor deduzido da XP exata
MODES = ("auto", "lista", "medido", "fixo")
# Os bônus que o programa vê na gravação (status, Milagre, equipamento) sempre contam, menos no modo "Pela lista
# abaixo": lá a caixa "Contar" e o % valem; para ver a XP sem um deles há o simulador. As medidas de XP exata são
# sempre sobre esta lista travada. Um amigo do usuário (2026-11-22) tinha desmarcado o Njord e o Cetro no automático:
# as medidas saíram sobre uma lista sem eles, uma gravação de aquecimento passou por firme e a previsão errou 37%.
LOCKED = tuple(b["key"] for b in BONUSES if b["status"] not in (None, "mapa"))
LOCKED_PCT = tuple(k for k in LOCKED if k != "manual")    # o manual usado continua escolhível (o jogo nem sempre manda)


def locked(cfg):
    """Os bônus vistos na gravação (LOCKED) contam sempre? Sim, menos em "Pela lista abaixo". As contas da calibração
    passam xp_locked=True (calib_list): as medidas são sempre sobre a lista travada."""
    cfg = cfg or {}
    if "xp_locked" in cfg:
        return bool(cfg["xp_locked"])
    return (cfg.get("xp_mode") if cfg.get("xp_mode") in MODES else "auto") != "lista"


def calib_list(cfg):
    """A configuração das contas pela lista da calibração: sem correção, com os bônus vistos sempre contando."""
    return dict(cfg or {}, xp_mode="lista", xp_locked=True)


def overridden(cfg):
    """O modo da pessoa conta sempre um bônus visto na gravação que ela desmarcou (ou cujo % ela mudou)?"""
    return locked(cfg) and settings(cfg or {}) != settings(dict(cfg or {}, xp_locked=False))


# Faixas de nível: o evento que o automático deduz, a limpeza das medidas quando ele troca ou quando um mapa muda e as
# medidas emprestadas de outro personagem ficam dentro da faixa (o usuário, 2026-11-22: um Ferreiro abaixo do 100,
# que sobe de nível a cada poucos minutos, troca de mapa e entrega missões, mexia na conta de um Mestre Celestial 230).
# Medido nas gravações da pasta, cada jogador com a própria configuração: trechos longos com mediana 2,9% e 80% até
# 9,5% (antes 3,0% e 19,9%); o amigo foi de 20,5% para 9,5%. O evento marcado à mão vale para todas as faixas.
BAND_LEVEL = 200


def band_of(level):
    """Faixa de nível do personagem: "200+" (as classes 4) ou "<200"."""
    return "200+" if (level or 0) >= BAND_LEVEL else "<200"


def _char_band(cfg, gid):
    """A faixa do personagem pela última calibração dele (None nas configurações de antes desta regra)."""
    e = ((cfg or {}).get("xp_corr") or {}).get(str(gid))
    return e.get("band") if isinstance(e, dict) else None


def _same_band(cfg, gid, band):
    """O personagem está na faixa `band`? Sem saber a dele (ou sem faixa pedida), conta junto, como antes."""
    b = _char_band(cfg, gid)
    return b is None or band is None or b == band
SERVER_CHOICES = (0, 50, 100, 200)   # o evento do servidor costuma ser +50%, +100% ou +200%
SERVER_FIT, SERVER_MISS = 0.06, 0.12  # o evento deduzido tem de fechar a 6% do real, e o marcado errar mais de 12%
SPOT_CHOICES = (20.0, 50.0)           # os que o jogo usa: +20% nos mapas de nível alto, +50% nos de nível mais baixo


# Monster Spotlight: os monstros da lista do evento rendem mais (+50% até o nível 212, +20% do 213 em diante), só
# eles: medido com a XP exata no Lago do Abismo 4, no Formigueiro e no Labirinto, onde o mapa todo × 1,5 dava 16% a
# 26% a mais que o real. data/spotlight.json traz a lista de cada período do evento (a imagem oficial).
def _spot_events():
    try:
        with open(os.path.join(_DATA, "spotlight.json"), encoding="utf-8") as f:
            raw = json.load(f).get("events", [])
    except (OSError, ValueError, AttributeError):
        return []
    out = []
    for ev in raw:
        try:
            start = datetime.date(*(int(x) for x in ev["from"].split("-")))
            end = datetime.date(*(int(x) for x in ev["to"].split("-")))
            out.append((start, end, {int(k): float(v) for k, v in ev["mobs"].items()}))
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return out


SPOT_EVENTS = _spot_events()


def spot_event(c):
    """(início, fim, {monstro: %}) do Monster Spotlight que valia no dia da gravação, ou None."""
    try:
        day = datetime.date(*c.session.recorded_at[:3])
    except (TypeError, ValueError, AttributeError):
        return None
    for ev in SPOT_EVENTS:
        if ev[0] <= day <= ev[1]:
            return ev
    return None


def event_spots(c):
    """{monstro: %} da lista do Monster Spotlight que valia no dia da gravação, ou {}."""
    ev = spot_event(c)
    return ev[2] if ev else {}


def spot_kills(c, rng=None):
    """Abates de quem grava em monstros da lista do spotlight no recorte: {%: {nome: abates}}."""
    spots = event_spots(c)
    out = {}
    if spots:
        for r in kills(c, rng)[0]:
            pct = spots.get(r["mob"])
            if pct:
                names = out.setdefault(pct, {})
                names[r["name"]] = names.get(r["name"], 0) + 1
    return out


def map_key(name):
    """Nome do mapa sem o prefixo da instância ("0ex1@jorlab" -> "jorlab"), em minúsculas."""
    return (name or "").split("@")[-1].strip().lower()


def _day_of(c):
    """O dia da gravação (date), ou None."""
    try:
        return datetime.date(*c.session.recorded_at[:3])
    except (TypeError, ValueError, AttributeError):
        return None


def spot_window(entry):
    """(início, fim) do Monster Spotlight da lista (data/spotlight.json) que valia no dia em que o mapa foi marcado
    (entry["when"]), ou None: marca feita fora de um evento conhecido, que vale até a pessoa desmarcar."""
    try:
        day = datetime.date(*(int(x) for x in str(entry.get("when") or "").split("-")))
    except (TypeError, ValueError, AttributeError):
        return None
    for ev in SPOT_EVENTS:
        if ev[0] <= day <= ev[1]:
            return ev[0], ev[1]
    return None


def spot_maps(cfg, c=None):
    """{mapa: %} dos mapas marcados como spotlight (cfg xp_spot: {mapa: {"pct", "when", "auto"}}). Com `c`, só as
    marcas que valem no dia da gravação: a feita durante um Monster Spotlight da lista acaba com ele (spot_window).
    O usuário, 2026-12-13: marcou Jormungand em novembro e, com o evento encerrado, a marca seguia somando +20% (a
    XP exata de 13 mil abates fechou sem ela)."""
    day = _day_of(c) if c is not None else None
    out = {}
    for name, entry in ((cfg or {}).get("xp_spot") or {}).items():
        pct = entry.get("pct") if isinstance(entry, dict) else None
        if isinstance(pct, (int, float)) and pct > 0:
            win = spot_window(entry) if day is not None else None
            if win is None or win[0] <= day <= win[1]:
                out[map_key(name)] = float(pct)
    return out


def spot_ended(cfg, name, day=None):
    """O dia em que acabou o spotlight marcado no mapa `name`, se a marca já não vale em `day` (hoje, sem dizer): a
    marca feita durante um evento da lista que terminou antes. None se ela vale (ou o mapa não está marcado)."""
    day = day or datetime.date.today()
    for key, entry in ((cfg or {}).get("xp_spot") or {}).items():
        if map_key(key) == map_key(name) and isinstance(entry, dict):
            win = spot_window(entry)
            if win is not None and day > win[1]:
                return win[1]
    return None


def settings(cfg, c=None):
    """{chave: {"on", "pct"}} dos bônus, com os padrões para o que a pessoa ainda não mexeu. Com `c`, o manual leva
    também "last": o % do último manual visto nesse personagem (para quando o manual já estava ativo no começo da
    gravação e o jogo não manda o valor)."""
    saved = cfg.get("xp_bonuses") or {}
    lock = locked(cfg)
    out = {}
    for b in BONUSES:
        st = saved.get(b["key"]) or {}
        pct = st.get("pct")
        pct = float(pct) if isinstance(pct, (int, float)) else b["pct"]
        on = bool(st.get("on", b["on"]))
        if lock and b["key"] in LOCKED:       # visto na gravação: conta, com o % do jogo ou o padrão
            on = True
            if b["key"] in LOCKED_PCT:
                pct = float(b["pct"])
        out[b["key"]] = dict(on=on, pct=pct)
    if c is not None:
        last = (cfg.get("xp_manual_last") or {}).get(str(c.session.gid))
        if isinstance(last, (int, float)) and last > 0:
            out["manual"]["last"] = float(last)
        # o manual que já estava ativo no começo: a duração dele diz quais valores cabem (MANUAL_BY_MIN)
        fits = MANUAL_BY_MIN.get(_full_min(c, 250, 0))
        if fits and (out["manual"].get("last") or out["manual"]["pct"]) not in fits:
            out["manual"]["last"] = fits[0]
        # o evento que o automático deduziu para a faixa de nível do personagem vale no lugar do geral; a faixa ainda
        # sem evento deduzido usa o da faixa de onde o personagem veio (acabou de passar do 199 para o 200)
        bands = cfg.get("xp_server_band") or {}
        over = bands.get(band_of(c.session.base_level))
        if over is None:
            own = _char_band(cfg, c.session.gid)
            over = bands.get(own) if own else None
        if isinstance(over, dict) and isinstance(over.get("pct"), (int, float)):
            out["server"] = dict(on=bool(over.get("on")), pct=float(over["pct"]))
        # a sessão da captura em que o próprio servidor informou as taxas: vale o que ele informou em cada momento
        # dela ("net": a troca no meio da sessão também), no lugar do evento da faixa, que é o de hoje. Como os bônus
        # vistos na gravação: sempre, menos em "Pela lista abaixo"
        told = net_events(c)
        if told and lock:
            out["server"] = dict(on=told[-1][1] > 0, pct=told[-1][1] or out["server"]["pct"], net=told)
    return out


MAX_AGE_S = 24 * 3600         # o automático só mexe na configuração com gravação de até um dia (None = qualquer)


def _fresh(c):
    """A gravação é de agora (até um dia)? Abrir um replay antigo não pode mudar o evento do servidor de hoje."""
    if MAX_AGE_S is None:
        return True
    start = _seconds(c.session.recorded_at)
    if start is None:
        return False
    import time
    return time.time() - (start + c.now / 1000.0) <= MAX_AGE_S


def remember_manual(c, cfg):
    """Guarda o % do último manual que o jogo mandou para quem grava (cfg["xp_manual_last"]). True se mudou."""
    vals = [(s, v) for s, _e, v in _lasting_vals(c, 250) if v > 0]
    if not vals or not c.session.gid or not _fresh(c):
        return False
    pct = max(vals)[1]
    store = cfg.setdefault("xp_manual_last", {})
    if store.get(str(c.session.gid)) == pct:
        return False
    store[str(c.session.gid)] = pct
    return True


def _moment(c):
    """O que a gravação tem agora, para guardar contas enquanto nada muda (as janelas dos bônus, o começo do
    farm): várias partes da tela pedem a mesma conta no mesmo desenho."""
    m = _CACHE.get("m")
    sig = (c.version, c.now, len(c.status_log), len(c.status_on), len(getattr(c, "equip_log", ())), id(GEAR.table),
           tuple(tuple(x) for x in c.miracles), len(c.death_log), len(c.hits))
    if m is None or m["c"]() is not c or m["sig"] != sig:
        m = _CACHE["m"] = dict(c=weakref.ref(c), sig=sig, wins={}, fac={}, farm=(), est={}, evi=None)
    return m


def windows(c, cfg=None):
    """Quando cada bônus detectável esteve ativo em quem grava: {chave: [(início, fim, valor)]}.
    cfg: para saber se os bônus "[Durante o Evento]" dos itens estão marcados."""
    event_on = settings(cfg or {})["gear_event"]["on"]
    off = event_off(cfg or {})
    spots = tuple(sorted(spot_maps(cfg, c).items()))
    store = _moment(c)["wins"]
    out = store.get((event_on, off, spots))
    if out is None:
        out = store[(event_on, off, spots)] = _windows(c, event_on, off, dict(spots))
    return dict(out)


def _windows(c, event_on, off, spots=None):
    mine = {}                        # status de quem grava, por efeito (uma passada só pelo registro)
    for s in c.statuses(c.me):
        mine.setdefault(s[1], []).append(s)
    out = {}
    for b in BONUSES:
        if b["status"] is None:
            continue
        if b["status"] == "milagre":
            out[b["key"]] = [(s, e, 0) for s, e in c.miracle_windows()]
            continue
        if b["status"] == "equipamento":
            out[b["key"]] = gear_windows(c, event_on, off)
            continue
        if b["status"] == "mapa":     # o tempo passado em cada mapa marcado como spotlight, com o % dele
            out[b["key"]] = [(s, e, spots[map_key(m)]) for s, e, m in c.map_spans()
                             if map_key(m) in spots] if spots else []
            continue
        sts = mine.get(b["status"], ())
        if b.get("lasting") and b.get("val"):    # manuais: não acabam com a morte e trazem o % no status
            out[b["key"]] = _fill_vals(c, b["status"], _lasting_vals(c, b["status"], sts))
            continue
        if b.get("lasting"):          # bônus de conta/período não acabam com a morte
            # o % que o servidor manda no efeito, quando manda (milésimos de %: VIP 20000, Cetro 30000); 0 = o da lista
            sent = sorted((s, _sent_pct(c.status_val.get((a, ef, s)))) for a, ef, s, _e in sts)
            out[b["key"]] = [(s, e, next((v for st, v in reversed(sent) if v and s <= st <= e), 0))
                             for s, e in c.lasting(b["status"], sts)]
            continue
        out[b["key"]] = sorted((s, e, c.status_val.get((a, ef, s)) or 0) for a, ef, s, e in sts)
    return out


def _sent_pct(v):
    """O % de um bônus de conta pelo valor que o servidor manda no efeito (milésimos de %: 20000 = +20%), ou 0 se o
    valor não tem essa cara (aí vale o % da lista)."""
    return v / 1000.0 if isinstance(v, (int, float)) and 1000 <= v <= 1000000 and v % 100 == 0 else 0


def _lasting_vals(c, efst, sts=None):
    """[(início, fim, valor)] de um status de quem grava que não acaba com a morte, com o valor que o jogo
    mandou (0 = não veio: o status já estava ativo quando a gravação começou). `sts`: os status de quem grava, se
    já estiverem à mão."""
    out = []
    for a, ef, st, e in (c.statuses(c.me) if sts is None else sts):
        if ef == efst:
            out.append((st, c.lasting_end(a, ef, st, e), c.status_val.get((a, ef, st)) or 0))
    return sorted(out)


# O manual que já estava ativo quando o replay comum começou vem sem o valor: o cabeçalho só traz a duração. Medido
# em 2026-12-14 em 574 vezes que o jogo mandou o efeito (uma semana de sessões da rede e 10 replays de outro
# jogador): os de 30 min valiam +50% (161) ou +100% (2), os de 1 hora +200% (340: a Kafra dos Biscoitos) ou +100%
# (69). Nos replays do outro jogador a conta com +50% no lugar dos +200% deixava a XP real 30% a 55% acima da lista;
# com +200% fechou a 1%. O valor que falta é, nesta ordem: o de outra aplicação da mesma duração na mesma gravação
# (a mais próxima), o último visto no personagem ou o digitado, se combinam com a duração, e o mais comum dela.
MANUAL_BY_MIN = {30: (50.0, 100.0), 60: (200.0, 100.0)}


def _full_min(c, efst, start):
    """A duração inteira (min) da aplicação do efeito de quem grava que começou em `start`, ou None."""
    total = (getattr(c, "status_full", None) or {}).get((efst, start))
    return int(round(total / 60000.0)) if total else None


def _fill_vals(c, efst, rows):
    """As janelas de um efeito com valor (o manual) com o valor que faltava (0: já estava ativo no começo) vindo de
    outra aplicação da mesma duração nesta gravação, a mais próxima no tempo; sem outra, fica 0 (settings: "last")."""
    if all(v for _s, _e, v in rows):
        return rows
    known = [(s, v, _full_min(c, efst, s)) for s, _e, v in rows if v]
    out = []
    for s, e, v in rows:
        if not v:
            d = _full_min(c, efst, s)
            same = [(abs(ks - s), kv) for ks, kv, kd in known if d and kd == d]
            v = min(same)[1] if same else 0
        out.append((s, e, v))
    return out


def _pct_at(b, t, wins, sets):
    """% do bônus num instante, ou None se ele não conta (desmarcado ou o status não estava ativo)."""
    st = sets[b["key"]]
    told = st.get("net")
    if told:                                   # o evento que o servidor informou ao longo da sessão (settings)
        pct = told[0][1]
        for when, v in told:
            if when <= t:
                pct = v
        return pct or None
    if not st["on"]:
        return None
    if b["status"] is None:
        return st["pct"]
    hit = None
    for s, e, v in wins.get(b["key"], ()):     # janelas em ordem de início: vale a última que cobre t
        if s <= t <= e:
            hit = v
    if hit is None:
        return None
    if (b.get("val") or b.get("lasting")) and hit > 0:    # Njord e manuais trazem o % no próprio status; os
        return hit                                         # bônus de conta, quando o servidor manda (_windows)
    return st.get("last") or st["pct"]         # sem o valor: o último manual visto no personagem, senão o digitado


def parts_at(t, wins, sets):
    """Bônus (%) de cada papel num instante: {"g", "k", "p", "first"}, com a regra dos consumíveis (vale o maior)."""
    out, group = {"g": 0.0, "k": 0.0, "p": 0.0, "first": 0.0, "spot": 0.0}, {}
    for b in BONUSES:
        pct = _pct_at(b, t, wins, sets)
        if pct is None:
            continue
        role = b.get("role", "p")
        if b.get("group"):
            group[(role, b["group"])] = max(group.get((role, b["group"]), 0.0), pct)
        else:
            out[role] += pct
    for (role, _name), pct in group.items():
        out[role] += pct
    return out


def bonus_at(t, wins, sets):
    """Soma simples dos bônus num instante (%), sem o Milagre. Só para mostrar: a conta de verdade é factor_at."""
    a = parts_at(t, wins, sets)
    return a["g"] + a["k"] + a["p"]


# Alvos da Oposição (Bênção Solar, Lunar e Estelar no nível 5): o Solar rende +50% nos dias pares do mês, o Lunar
# +50% nos ímpares e o Estelar +100% nos dias múltiplos de 5 (regra do rAthena; medido: Jeniffer marcada como Lunar
# rendeu ×1,5 no dia 11, e os alvos Solar e Estelar não renderam nada a mais). Com Milagre todo monstro dobra e a
# marca não soma. O replay só mostra a marca quando a pessoa usa a Oposição durante a gravação, mas no jogo ela fica
# no personagem até outra entrar na mesma casa (nas gravações da pasta a mesma casa troca de monstro, até duas vezes
# na mesma gravação; marcar de novo o mesmo monstro vem como "já marcado"). Então o programa guarda a última marca
# vista de cada casa do personagem (cfg["xp_marks"], remember_marks) e a conta nas gravações seguintes até a
# gravação mostrar outra (o usuário, 2026-11-25: marcou o monstro no 0162 e ele seguiu marcado no 0163, que contou
# 15% a menos sem isso). A troca feita fora da gravação o programa não vê.
MARK_PCT = (50.0, 50.0, 100.0)


def _own_marks(c):
    """[(t, casa, monstro, marcou agora?)] das marcas que a gravação mostra, em ordem. O "já marcado" sem nada antes
    na mesma casa vale desde o começo da gravação (t = 0); depois de uma marca na mesma casa ele só confirma (fica no
    t dele)."""
    out, seen = [], set()
    for t, slot, mob, already in sorted(getattr(c, "hate_marks", ())):
        out.append((0 if already and slot not in seen else t, slot, mob, not already))
        seen.add(slot)
    return sorted(out)


def marks_of(c, cfg=None):
    """(data e hora do começo da gravação, [(t, casa, id do monstro)]) dos alvos da Oposição, ou None. Com `cfg`,
    entram também as marcas guardadas do personagem (remember_marks) feitas antes de a gravação começar: valem desde
    o começo, até a gravação mostrar outra marca na casa (o "já marcado" no começo da gravação vale no lugar)."""
    own = _own_marks(c)
    rows = []
    start_s = _seconds(c.session.recorded_at)
    known = ((cfg or {}).get("xp_marks") or {}).get(str(c.session.gid)) if cfg and c.session.gid else None
    if isinstance(known, dict) and start_s is not None:
        at_start = {slot for t, slot, _m, _new in own if t == 0}
        for slot, val in sorted(known.items()):
            try:
                slot, mob, since = int(slot), int(val[0]), float(val[1])
            except (TypeError, ValueError, IndexError):
                continue
            if slot not in at_start and mob and since <= start_s:
                rows.append((0, slot, mob))
    # as guardadas primeiro e a ordem só pelo tempo (estável): no mesmo instante vale a que a gravação mostra
    rows = sorted(rows + [(t, slot, mob) for t, slot, mob, _new in own], key=lambda r: r[0])
    if not rows:
        return None
    try:
        start = datetime.datetime(*c.session.recorded_at[:6])
    except (TypeError, ValueError):
        return None
    return start, rows


def remember_marks(c, cfg):
    """Guarda a última marca da Oposição vista em cada casa de quem grava: cfg["xp_marks"][personagem][casa] =
    [monstro, desde quando (segundos)]. "Desde" é o momento em que ela foi feita, ou o começo da gravação quando o
    jogo disse que ela já estava lá (o mesmo monstro visto de novo assim guarda o momento mais antigo). Informação
    mais velha que a guardada não troca nada. Só gravação de agora (como o manual). True se mudou."""
    own = _own_marks(c)
    start_s = _seconds(c.session.recorded_at)
    if not own or not c.session.gid or start_s is None or not _fresh(c):
        return False
    store = cfg.setdefault("xp_marks", {}).setdefault(str(c.session.gid), {})
    changed = False
    for t, slot, mob, new in own:
        since = int(start_s + t / 1000.0)
        old = store.get(str(slot))
        valid = isinstance(old, list) and len(old) == 2 and all(isinstance(v, (int, float)) for v in old)
        if valid and old[0] == mob and not new:
            want = [mob, min(old[1], since)]
        elif valid and since < old[1]:
            continue                            # de uma gravação de antes da guardada
        else:
            want = [mob, since]
        if want != old:
            store[str(slot)] = want
            changed = True
    return changed


def mark_pct(marks, t, mob):
    """% do primeiro passo para um abate de `mob` em t pelo alvo da Oposição (0 se não é alvo ou não é o dia)."""
    if not marks or mob is None:
        return 0.0
    start, rows = marks
    cur = {}
    for when, slot, m in rows:
        if when <= t:
            cur[slot] = m
    day = (start + datetime.timedelta(milliseconds=t)).day
    ok = (day % 2 == 0, day % 2 == 1, day % 5 == 0)
    return max([MARK_PCT[s] for s in range(3) if cur.get(s) == mob and ok[s]] or [0.0])


def factor_at(t, wins, sets, mob=None, marks=None, parts=None, spots=None, first=None):
    """Fator de XP de um abate: [(1 + g) × (1 + k) + p] × (1 + primeiro passo) × (1 + spotlight). `mob` e `marks`
    (marks_of) entram para o alvo da Oposição, quando não há Milagre. `parts`: os bônus do instante, se já
    calculados. `spots` (event_spots): o monstro da lista do spotlight vale o % dele, no lugar do mapa marcado.
    `first`: o primeiro passo de quem matou (kill_first), no lugar do de quem grava."""
    a = parts_at(t, wins, sets) if parts is None else parts
    if first is None:
        first = a["first"] or mark_pct(marks, t, mob)
    spot = a.get("spot", 0.0)
    if spots and mob in spots and (sets.get("spot") or {}).get("on", True):
        spot = spots[mob]
    return (((1.0 + a["g"] / 100.0) * (1.0 + a["k"] / 100.0) + a["p"] / 100.0) * (1.0 + first / 100.0)
            * (1.0 + spot / 100.0))


class _Parts:
    """parts_at com memória. Entre duas mudanças de qualquer bônus (um começa ou acaba) as janelas que cobrem o
    instante são as mesmas, então o resultado também: numa sessão longa são milhares de abates para poucas dezenas
    de trechos."""

    def __init__(self, wins, sets):
        self.wins, self.sets, self.memo = wins, sets, {}
        # ...e as trocas do evento que o servidor informou na sessão também mudam o resultado
        told = [when for when, _v in (sets.get("server") or {}).get("net") or ()]
        self.starts = sorted([s for ws in wins.values() for s, _e, _v in ws] + told)
        self.ends = sorted(e for ws in wins.values() for _s, e, _v in ws)

    def at(self, t):
        # quantas janelas já começaram e quantas já acabaram: isso fixa quais cobrem o instante
        key = (bisect.bisect_right(self.starts, t), bisect.bisect_left(self.ends, t))
        a = self.memo.get(key)
        if a is None:
            a = self.memo[key] = parts_at(t, self.wins, self.sets)
        return a


def _parts(c, cfg, wins, sets):
    store = _moment(c)["fac"]
    key = (settings(cfg or {})["gear_event"]["on"], event_off(cfg or {}), repr(sorted(sets.items())),
           repr(sorted(spot_maps(cfg, c).items())))
    p = store.get(key)
    if p is None:
        p = store[key] = _Parts(wins, sets)
    return p


def detected(c, cfg=None):
    """{chave: fração da gravação em que o bônus esteve ativo} dos detectáveis (0 = não apareceu)."""
    span = max(1, c.now)
    out = {}
    for key, ws in windows(c, cfg).items():
        merged = []                    # janelas que se sobrepõem (manual renovado) contam uma vez
        for s, e, _v in sorted(ws):
            s, e = max(0, s), min(e, c.now)
            if merged and s <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], e)
            elif e > s:
                merged.append([s, e])
        out[key] = min(1.0, sum(e - s for s, e in merged) / float(span))
    return out


def factor(c, cfg):
    """(fator fixo ou None, origem, correção sobre a lista). None = pela lista de bônus, golpe a golpe.
    origem: ("lista", None) | ("medido", "nivel" ou nº de medidas) | ("fixo", bônus %)."""
    mode = cfg.get("xp_mode") if cfg.get("xp_mode") in MODES else "auto"
    if mode in ("auto", "medido"):
        corr, how = correction(c, cfg)
        if corr:
            return None, ("medido", how), corr
    if mode == "fixo" and isinstance(cfg.get("xp_fixed"), (int, float)):
        return (100.0 + cfg["xp_fixed"]) / 100.0, ("fixo", cfg["xp_fixed"]), 1.0
    # "auto" sem nenhuma medida ainda: vale a lista, mas a previsão é só aproximada (a tela diz isso)
    return None, ("auto" if mode == "auto" else "lista", None), 1.0


# Fora do automático (o usuário, 2026-11-22: "um aviso para o caso de a pessoa não utilizar o automático e o
# automático chegar a um valor muito diferente"): a tela avisa quando ele estimaria AUTO_GAP ou mais de diferença
AUTO_GAP = 0.15


def auto_gap(c, cfg, rng=None):
    """Fora do automático: (diferença, XP pelo automático, XP pelo modo escolhido) do recorte quando o automático
    daria AUTO_GAP ou mais de diferença (ele corrige a lista pela XP exata medida e conta os bônus que aparecem na
    gravação); senão None."""
    cfg = cfg or {}
    if (cfg.get("xp_mode") if cfg.get("xp_mode") in MODES else "auto") == "auto":
        return None
    mine = estimate(c, cfg, rng)["xp"]
    auto = estimate(c, dict(cfg, xp_mode="auto"), rng)["xp"]
    if not mine or not auto:
        return None
    diff = auto / mine - 1.0
    return (diff, auto, mine) if abs(diff) >= AUTO_GAP else None


# XP das missões: o replay mostra a entrega (a missão sai da lista), não quanto ela rende. A recompensa sem bônus vem
# do que o programa aprendeu ao fechar um nível (learn_quests, cfg["xp_quests"]: o que o jogo pagou no LATAM) ou da
# tabela data/quest_exp.json (tools/build_quest_exp.py: o medido no LATAM, o RewardEXP do jogo e os scripts do
# rAthena). Ela entra na posição no nível e no tempo até o próximo (progress), não no ritmo dos abates nem na
# calibração (trecho com entrega não mede os abates: quest_in). Missão sem recompensa conhecida fica fora da conta e
# a tela avisa; as de espera ("[Espera] ...", CoolTimeQuest) saem da lista sem dar XP.
# Bônus da missão (2026-12-07): 1 + evento do servidor + VIP + Cetro + Kafra + manual, tudo somado: a taxa de EXP da
# conta, a mesma que o jogo mostra em "Taxa de EXP". O Banquete de Njord, os itens, o Milagre e o spotlight são dos
# abates e não contam. Medido com a XP exata da captura de rede (dezembro de 2026): 7705, 7742, 7595 e 7597 pagaram
# a recompensa do jogo × 3,0 (evento 100, VIP 20, Cetro 30, Kafra 50), a 16662 pagou × 3,0, × 3,0 e × 2,7 (sem Cetro,
# com manual de 50) sobre a mesma base, a 12561 × 3,0 duas vezes. Nos replays de leveling de 2026-12-06, "Investigar
# as Gêmeas" (27 milhões no jogo) pagou 73,2 e 72,7 milhões a dois personagens com evento 100, VIP e Kafra (× 2,7),
# um com o Njord e 85% de itens e o outro sem Njord e com 10%. Fecha também com o que já se tinha: o Mímico da captura
# de 2026-11-11 (× 4,0 exato: evento 100, VIP, Cetro, Kafra e manual de 100), o Jantar do Diabo da mesma entrega
# (× 4,0 sobre 1.396.693.600: o LATAM paga o dobro do iRO nele) e a Sociedade de Monstros (× 3,5). A regra de antes,
# (1 + manual + Kafra) × Njord × Milagre, dava a metade em quem tem evento, VIP e Cetro e mudava com o Njord. As
# recompensas aprendidas com ela (sem a marca QUEST_RULE) deixam de valer: a tabela e a próxima medida as trocam.
QUEST_XP_ON = True
QUEST_LEARN_MIN = 0.25               # só aprende a XP de uma missão que pese pelo menos isso do trecho exato
QUEST_LEARN_BLIND = 0.67             # ...ou isto, quando os abates ainda não têm medida exata (a lista pode errar muito)
QUEST_RELEARN_FIT = 0.15             # missão já conhecida só é reaprendida se o medido errar mais que isso
QUEST_BAND = 0.05                    # abates sem XP conhecida no trecho podem mexer no máximo isso na recompensa
# bônus anotados em cada entrega de missão no registro de aprendizado (o relatório junta e mostra quais valem)
QUEST_LOG_KEYS = ("server", "vip", "scepter", "kafra", "manual", "njord", "miracle", "gear")

_QUEST_DATA = None


def _quest_data():
    """({missão: XP sem bônus}, {missões de espera}, {espera que nasce numa entrega: dict(base, items={item: XP})})
    de data/quest_exp.json, lido uma vez."""
    global _QUEST_DATA
    if _QUEST_DATA is None:
        exp, wait, handin = {}, set(), {}
        try:
            with open(os.path.join(_DATA, "quest_exp.json"), encoding="utf-8") as f:
                d = json.load(f)
            exp = {int(k): int(v) for k, v in (d.get("exp") or {}).items()}
            wait = {int(q) for q in d.get("zero") or ()}
            for q, v in (d.get("handin") or {}).items():
                handin[int(q)] = dict(base=int(v["base"]),
                                      items={int(i): int(x) for i, x in (v.get("items") or {}).items()})
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            pass
        _QUEST_DATA = (exp, wait, handin)
    return _QUEST_DATA


HANDIN_ITEM_MS = 200          # o item entregue sai da bolsa no mesmo instante em que a espera nasce


def handins(c, rng=None):
    """Entregas que não fecham missão nenhuma: o jogo só abre uma espera e paga na hora (o Lanche do Diabo da Torre
    do Relógio: entregam-se 100 do item do dia e nasce "[Espera] Lanche do Diabo"). [(t, espera, item ou None)]; o
    item é o que saiu da bolsa no mesmo instante, se for um dos que a tabela conhece."""
    table = _quest_data()[2]
    out = []
    for t, q in getattr(c, "quests_added", ()):
        if q in table and (rng is None or rng[0] <= t <= rng[1]):
            items = table[q]["items"]
            item = next((i for tt, i, _n in getattr(c, "bag_out", ()) if abs(tt - t) <= HANDIN_ITEM_MS and i in items),
                        None)
            out.append((t, q, item))
    return out


def quest_wait(qid):
    """True se a missão é de espera: ela sai da lista quando a espera acaba, sem dar XP."""
    return qid in _quest_data()[1]


def quest_base(qid, cfg):
    """Recompensa da missão sem bônus: a aprendida ao fechar um nível, senão a da tabela; None se não se sabe (ou
    com QUEST_XP_ON desligado). A aprendida que é a XP do nível inteiro não vale (whole_level)."""
    if not QUEST_XP_ON:
        return None
    learned = ((cfg or {}).get("xp_quests") or {}).get(str(qid))
    if (isinstance(learned, dict) and isinstance(learned.get("base"), (int, float)) and learned["base"] > 0
            and learned.get("rule") == QUEST_RULE
            and not whole_level(learned.get("level"), learned["base"] * (learned.get("mult") or 1.0),
                                learned.get("mult"))):
        return float(learned["base"])
    exp = _quest_data()[0].get(qid)
    return float(exp) if exp else None


_LEVEL_NEEDS = {}


def whole_level(level, pay, mult):
    """True se `pay` (o que a missão teria pago numa entrega) é a XP inteira do nível `level` em alguma tabela, ou a
    metade, um terço... (a mesma missão entregue mais de uma vez no trecho): a medida não contou os abates do trecho.
    A 1.10.0 fazia isso depois de um Zerar no meio da gravação (os abates de antes sumiam): a missão ficava valendo o
    nível todo e o "já subiu" aparecia logo depois de cada entrega dela. Uma medida de verdade não dá isso: o nível
    que só missões fecharam termina na entrega que subiu o nível, e essa fica de fora (learn_quests)."""
    if not isinstance(level, int) or not pay or level <= 0:
        return False
    needs = _LEVEL_NEEDS.get(level)
    if needs is None:
        needs = {t.get(level) for t in _base_exp().values()} | {table_need(min(FOURTH_JOBS), level)}
        needs.discard(None)
        needs = _LEVEL_NEEDS[level] = tuple(needs)
    for k in range(1, 7):
        tol = 0.5 * (mult or 1.0) * k + 2             # a recompensa fica guardada arredondada, sem o multiplicador
        if any(abs(pay * k - n) <= tol for n in needs):
            return True
    return False


QUEST_ROLES = {"server": "g", "vip": "g", "scepter": "g", "manual": "p", "kafra": "p"}   # os que valem na missão
QUEST_RULE = 2            # a regra com que a recompensa aprendida foi guardada (1, sem marca: a de antes)


def _quest_first(cfg, qid):
    """O Milagre dobra a recompensa desta missão? Sim, a não ser que a XP exata da rede tenha mostrado que não
    (net_learn_quests)."""
    e = ((cfg or {}).get("xp_quests") or {}).get(str(qid))
    return not (isinstance(e, dict) and e.get("mir") is False)


def quest_mult(t, wins, sets, first=True):
    """Multiplicador da XP de missão num instante: 1 + evento do servidor + VIP + Cetro + Kafra + manual, somados
    (QUEST_ROLES). `first` ficou da regra de antes (o Milagre não entra na missão)."""
    pct = 0.0
    for b in BONUSES:
        if b["key"] in QUEST_ROLES:
            v = _pct_at(b, t, wins, sets)
            if v is not None:
                pct += v
    return 1.0 + pct / 100.0


def quest_rows(c, cfg, rng=None, wins=None, sets=None):
    """Missões entregues por quem grava no recorte: [dict(t, quest, base, mult, xp)] (xp None = recompensa que o
    programa ainda não conhece). As de espera ficam de fora: a saída delas da lista não é uma entrega. As entregas
    sem missão (o lanche, ver handins) entram com handin=True e o item entregue (a recompensa depende dele)."""
    done = [(t, q) for t, q in getattr(c, "quests_done", ())
            if (rng is None or rng[0] <= t <= rng[1]) and not quest_wait(q)]
    hand = handins(c, rng)
    if not done and not hand:
        return []
    wins = windows(c, cfg) if wins is None else wins
    sets = settings(cfg, c) if sets is None else sets
    delivered = {q for _t, q in done}
    out = []
    for t, q in done:
        base = quest_base(q, cfg)
        if base and not _quest_partners(cfg, q) <= delivered:
            base = None                     # aprendida em grupo: só vale quando o grupo é entregue junto
        mult = quest_mult(t, wins, sets, _quest_first(cfg, q))
        out.append(dict(t=t, quest=q, base=base, mult=mult, xp=base * mult if base else None))
    if hand:
        table = _quest_data()[2]
        for t, q, item in hand:
            base = float(table[q]["items"].get(item, table[q]["base"])) if QUEST_XP_ON else None
            mult = quest_mult(t, wins, sets)
            out.append(dict(t=t, quest=q, base=base, mult=mult, xp=base * mult if base else None, item=item,
                            handin=True))
        out.sort(key=lambda r: r["t"])
    return out


def quests_uncounted(c, cfg=None):
    """Quantas missões foram entregues desde o último ponto exato (começo da gravação ou subida de nível) sem a
    XP entrar na conta. Enquanto houver alguma, o nível mostrado está abaixo do real e o tempo até o próximo nível,
    acima: a tela avisa."""
    an = anchors(c)
    pts = points(c, cfg or {})
    since = pts[-1][0] if pts else 0                 # a leitura digitada já traz a XP das missões de antes dela
    return sum(1 for q in quest_rows(c, cfg or {}, (since, c.now))
               if q["xp"] is None and not _at_levelup(since, q["t"], len(an) > 1 and since == an[-1][0]))


# o que da configuração entra na conta da estimativa (a guardada vale enquanto isto e a gravação não mudarem)
EST_KEYS = ("xp_mode", "xp_fixed", "xp_bonuses", "xp_corr", "xp_manual_last", "xp_spot", "xp_event_off", "xp_event_on",
            "xp_quests", "xp_mobs", "xp_net",
            "xp_levels", "xp_locked", "xp_server_band", "xp_marks", "xp_readings", "xp_scen")


def estimate(c, cfg, rng=None):
    """XP de base estimada no recorte: dict(xp (abates + missões), kill_xp, quest_xp, quests (quest_rows),
    quests_unknown, base, kills, unknown, factor (médio dos abates), source, per_hour, per_min, per_min_pct (% do
    nível por minuto; ritmo só dos abates), rows (com "total" de cada abate)).
    Guardada enquanto a gravação e a configuração não mudam: a aba XP pedia a mesma conta ~10 vezes por desenho.
    As linhas dos abates são as mesmas em toda conta, então a guardada regrava nelas os totais dela."""
    sync_members(c, cfg)                  # quantos recebem, se a pessoa corrigiu (os abates são refeitos)
    store = _moment(c)["est"]
    # o registro de aprendizado entra pela versão dele (predict usa as medidas de lá: "registro")
    key = (tuple(rng) if rng is not None else None, repr([(cfg or {}).get(k) for k in EST_KEYS]), QUEST_XP_ON,
           ((cfg or {}).get("xp_learn") or {}).get("rev"))
    hit = store.get(key)
    if hit is not None:
        res, totals = hit
        for r, t in zip(res["rows"], totals):
            r["total"] = t
        return dict(res)
    res = _estimate(c, cfg, rng)
    if net_exact(c, cfg):
        res = _net_estimate(c, cfg, rng, res)
    if len(store) > 32:
        store.clear()
    store[key] = (res, [r.get("total") for r in res["rows"]])
    return dict(res)


def _estimate(c, cfg, rng=None):
    rows, unknown = kills(c, rng)
    f, source, corr = factor(c, cfg)
    wins = sets = None
    if f is None:
        wins, sets, marks = windows(c, cfg), settings(cfg, c), marks_of(c, cfg)
        parts = _parts(c, cfg, wins, sets)
        spots = event_spots(c)
        kcorr = _kill_corrections(c, cfg, source, corr)    # cada abate com a correção do mapa em que aconteceu
        pm = party_miracles(c)
    total = base = 0.0
    for r in rows:
        if r["xp"] is None:
            r["total"] = None
            continue
        k = f if f is not None else (factor_at(r["t"], wins, sets, r["mob"], marks, parts.at(r["t"]), spots,
                                               kill_first(c, r, sets, pm)) * kcorr(r["t"]))
        r["total"] = r["xp"] * k
        base += r["xp"]
        total += r["total"]
    mvp_xp, mvps = 0.0, 0
    for t, v in getattr(c, "mvp_exp", ()):
        if v > 0 and (rng is None or rng[0] <= t <= rng[1]):
            if f is not None:
                k = f
            else:                        # a EXP de MVP vem sem o bônus dos itens e do Njord (_mvp_match)
                a = parts.at(t)
                k = factor_at(t, wins, sets, None, marks, a, spots) * mvp_part(a) * kcorr(t)
            mvp_xp += v * k
            mvps += 1
    quests = quest_rows(c, cfg, rng, wins, sets)
    quest_xp = sum(q["xp"] for q in quests if q["xp"])
    span = (rng[1] - rng[0]) if rng else c.now
    long_enough = span and span > 60000
    per_min = total * 60000.0 / span if long_enough else None
    nxt = c.session.next_exp
    pct_min = (100.0 * per_min / nxt) if per_min is not None and nxt else None
    return dict(xp=total + quest_xp + mvp_xp, kill_xp=total, quest_xp=quest_xp, quests=quests, mvp_xp=mvp_xp, mvps=mvps,
                quests_unknown=sum(1 for q in quests if q["xp"] is None), base=base, kills=len(rows), unknown=unknown,
                factor=(total / base) if base else (f or 1.0),
                source=source, correction=corr, per_hour=per_min * 60 if per_min is not None else None, per_min=per_min,
                per_min_pct=pct_min, per_hour_pct=pct_min * 60 if pct_min is not None else None,
                pct=(100.0 * (total + quest_xp + mvp_xp) / nxt) if nxt else None,
                kills_per_min=len(rows) * 60000.0 / span if long_enough else None, span=span, rows=rows)


SIM_KEYS = ("server", "vip", "scepter", "kafra", "manual", "njord", "gear", "miracle")


def sim_real(c, cfg, rng=None):
    """Como cada bônus valeu de verdade no recorte, para o simulador mostrar ao lado de cada um:
    {chave: dict(counted (entra na conta da lista?), cover (fração do recorte em que esteve ativo; None para o que
    o replay não mostra, como o evento do servidor), ms (por quanto tempo), pct (o % que valeu))}."""
    sets, wins = settings(cfg, c), windows(c, cfg)
    t0, t1 = rng if rng else (0, c.now)
    span = max(1, t1 - t0)
    out = {}
    for b in BONUSES:
        key = b["key"]
        if key not in SIM_KEYS:
            continue
        st = sets[key]
        if b["status"] is None:
            out[key] = dict(counted=bool(st["on"]), cover=None, ms=None, pct=float(st["pct"]))
            continue
        merged, val = [], 0.0
        ws = list(wins.get(key, ()))
        if key == "miracle":              # o Milagre de quem matou, na divisão igual do grupo, também valeu
            killers = {r.get("killer") for r in kills(c, rng)[0] if r.get("even")} - {None, c.me}
            pm = party_miracles(c) if killers else {}
            ws += [(s, e, 0) for k in killers for s, e in pm.get(k, ())]
        for s, e, v in sorted(ws):
            s, e = max(s, t0), min(e, t1)
            if e <= s:
                continue
            val = max(val, v or 0)
            if merged and s <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], e)
            else:
                merged.append([s, e])
        pct = val if ((b.get("val") or b.get("lasting")) and val > 0) else (st.get("last") or st["pct"])
        active = min(span, sum(e - s for s, e in merged))
        out[key] = dict(counted=bool(st["on"]), cover=active / float(span), ms=active, pct=float(pct))
    return out


def _overridden(c, cfg, over):
    """(janelas, ajustes) dos bônus com os trocados no simulador: `over` {chave: ("on", %) o recorte inteiro com
    esse %, ou ("off",) desligado}; o resto como valeu na gravação."""
    wins, sets = dict(windows(c, cfg)), dict(settings(cfg, c))
    for b in BONUSES:
        o = (over or {}).get(b["key"]) if b["key"] in SIM_KEYS else None
        if not o:
            continue
        if o[0] == "off":
            st = dict(sets[b["key"]], on=False)
            st.pop("net", None)
            sets[b["key"]] = st
            continue
        st = dict(sets[b["key"]], on=True, pct=float(o[1]))
        st.pop("last", None)
        st.pop("net", None)
        sets[b["key"]] = st
        if b["status"] is not None:               # ativo o recorte inteiro (o % vai na janela, quando o bônus o traz)
            wins[b["key"]] = [(-1, 10 ** 15, float(o[1]) if b.get("val") else 0)]
    return wins, sets


def simulate(c, cfg, rng, over):
    """A XP dos abates do recorte trocando alguns bônus. `over`: {chave: ("on", %) para valer o tempo todo com esse
    %, ou ("off",) para não valer}; o que não está em `over` vale como valeu na gravação (as mesmas janelas e
    valores da estimativa). Mesma fórmula e mesma correção medida da estimativa: sem nada em `over` o resultado é
    o da lista de bônus. Devolve dict(xp, base, factor, per_min, per_hour)."""
    rows, _unknown = kills(c, rng)
    _f, source, corr = factor(c, cfg)
    kcorr = _kill_corrections(c, cfg, source, corr)
    wins, sets = _overridden(c, cfg, over)
    marks = marks_of(c, cfg)
    parts = _Parts(wins, sets)
    spots = event_spots(c)
    pm, forced = party_miracles(c), (over or {}).get("miracle")
    total = base = 0.0
    for r in rows:
        if r["xp"] is None:
            continue
        total += r["xp"] * factor_at(r["t"], wins, sets, r["mob"], marks, parts.at(r["t"]), spots,
                                     kill_first(c, r, sets, pm, forced)) * kcorr(r["t"])
        base += r["xp"]
    span = (rng[1] - rng[0]) if rng else c.now
    per_min = total * 60000.0 / span if span and span > 60000 else None
    return dict(xp=total if base else None, base=base, factor=(total / base) if base else None, per_min=per_min,
                per_hour=per_min * 60 if per_min is not None else None)


def timeline(c, cfg, rng=None, bucket_ms=60000):
    """XP estimada por minuto e acumulada (em % do nível quando o jogo mandou quanto falta):
    [(início do minuto, XP no minuto, XP acumulada)]."""
    est = estimate(c, cfg, rng)
    start = rng[0] if rng else 0
    end = rng[1] if rng else c.now
    n = max(1, int((end - start + bucket_ms - 1) // bucket_ms))
    buckets = [0.0] * n
    for r in est["rows"]:
        if r.get("total"):
            buckets[min(n - 1, max(0, int((r["t"] - start) // bucket_ms)))] += r["total"]
    for q in est["quests"]:                      # a entrega de missão entra no minuto em que aconteceu
        if q["xp"]:
            buckets[min(n - 1, max(0, int((q["t"] - start) // bucket_ms)))] += q["xp"]
    for t, x in est.get("extra") or ():          # a rede: o que o grupo matou fora da tela
        buckets[min(n - 1, max(0, int((t - start) // bucket_ms)))] += x
    out, acc = [], 0.0
    for i, v in enumerate(buckets):
        acc += v
        out.append((start + i * bucket_ms, v, acc))
    return out, est


# --- bônus de XP dos equipamentos, visuais e cartas (texto do item no jogo instalado) ---------------------

# todas as formas do iteminfo em português (2026-11-29): "EXP adquirida por/ao derrotar/de monstros", "EXP recebida de
# monstros", "EXP ao derrotar monstros", o "adqurida" escrito errado e os bônus negativos. Os "da raça X" ficam de fora
EXP_LINE = re.compile(r"(?i)^EXP (?:(?:obtida|adquirida|adqurida|recebida) )?(?:por|ao derrotar|de) monstros "
                      r"([+-]\d+)%( adicional)?\.?$")
# cabeçalhos de condição antes das linhas de XP (todos os do iteminfo em português de 2026-11-29)
COND_HEADS = (
    ("each", re.compile(r"(?i)^a cada (\d+ )?refinos?:$")),                 # "A cada 3 refinos:", "A cada refino:"
    ("refine", re.compile(r"(?i)^refino \+(\d+) ou mais:$")),               # "Refino +9 ou mais:"
    ("lvmin", re.compile(r"(?i)^nv\. (?:de )?base (\d+) ou mais:$")),        # "Nv. base 175 ou mais:"
    ("lvmax", re.compile(r"(?i)^nv\. (?:de )?base (?:(\d+) ou menos|até (\d+)):$")),   # "Nv. base até 99:"
    ("setsum", re.compile(r"(?i)^soma dos refinos do conjunto (\d+) ou mais:$")),
    ("grade", re.compile(r"(?i)^grau ([a-d]) ou mais:$")),                    # "Grau C ou mais:"
)
GRADES = {"d": 1, "c": 2, "b": 3, "a": 4}     # o grau do item no pacote: 0 nenhum, 1 D, 2 C, 3 B, 4 A
NULLIFY = re.compile(r"(?i)anula os b[ôo]nus")                               # "Anula os bônus deste anel."
_WORD = re.compile(r"\w+")
# itens cujo evento já acabou: não contam nem com os bônus de evento ligados, a não ser que a pessoa marque de novo
# (xp_event_on). O usuário (2026-11-29): "Tire as cartas do evento ... também. Evento já acabou há muitos meses" —
# as cartas Baby Shark e Família Tubarão, as únicas cartas do jogo com bônus de XP de evento
EVENT_ENDED = frozenset({300834, 300835})
_SLOTS = re.compile(r"\s*\[\d\]$")


def _norm(name):
    return " ".join(_SLOTS.sub("", name or "").lower().split())


def _event_sig(lines):
    """Assinatura do bloco "[Durante o Evento]" de um item: as palavras em minúsculas, sem o s do plural. Os itens de
    um mesmo evento trazem o mesmo bloco (a Carta Baby Shark e a Carta Família Tubarão só diferem em
    "monstro"/"monstros"), então desligar um desliga os outros (event_off)."""
    words = []
    for line in lines:
        for w in _WORD.findall(line.lower()):
            words.append(w[:-1] if len(w) > 3 and w.endswith("s") else w)
    return " ".join(words) or "evento"


def _cond_of(line):
    """A condição de um cabeçalho ("A cada 3 refinos:" -> ("each", 3)), ("?", 0) se for outro cabeçalho (termina
    em ":"), ou None se a linha não é cabeçalho."""
    for kind, pat in COND_HEADS:
        m = pat.match(line)
        if m:
            if kind == "grade":
                return kind, GRADES[m.group(1).lower()]
            num = next((g for g in m.groups() if g), None)
            return kind, int(num) if num else 1
    return ("?", 0) if line.endswith(":") else None


def parse_gear(items):
    """{item: [(%, nomes do conjunto ou None, evento, condições)]} das descrições (iteminfo em português).
    evento: False, ou a assinatura do bloco "[Durante o Evento]" (_event_sig). condições: ((tipo, valor), ...) do
    cabeçalho acima da linha: "each" a % vale por N refinos do item; "refine" refino mínimo; "lvmin"/"lvmax" nível de
    base de quem veste; "setsum" soma dos refinos do conjunto; "grade" grau mínimo do item; "?" cabeçalho que o
    programa não entende (não conta). Um item que "anula os bônus" a partir de um nível ganha o "lvmax" em tudo.
    Fica de fora o que depende de algo que o replay não mostra (raça do monstro, chance...)."""
    out = {}
    for item, info in items.items():
        if not isinstance(item, int) or not isinstance(info, dict):
            continue
        desc = info.get("identifiedDescriptionName") or {}
        lines = [re.sub(r"\^[0-9a-fA-F]{6}", "", desc[k]).strip() for k in sorted(k for k in desc if isinstance(k, int))
                 if isinstance(desc[k], str)]
        if not any("EXP" in line for line in lines):
            continue
        event, group, collecting, entries = False, None, False, []
        cond = ()
        nullify = None
        for n, line in enumerate(lines):
            head = _cond_of(line) if line.endswith(":") else None
            if line.startswith("---"):
                event, group, collecting, cond = False, None, False, ()
            elif line == "-":
                group, collecting, cond = None, False, ()
            elif line.lower().startswith("[durante o evento]"):
                block = []
                for nxt in lines[n + 1:]:
                    if nxt.startswith("---"):
                        break
                    block.append(nxt)
                event, cond = _event_sig(block), ()
            elif line.lower() == "conjunto":
                group, collecting, cond = [], True, ()
            elif head is not None:
                collecting = False
                cond = (head,)
            elif collecting and "%" not in line and "+" not in line and not line.endswith("."):
                group.append(line)
            else:
                collecting = False
                if NULLIFY.search(line) and cond and cond[0][0] == "lvmin":
                    nullify = cond[0][1]
                m = EXP_LINE.match(line)
                if m:
                    entries.append((int(m.group(1)), tuple(group) if group else None, event, cond))
        if nullify:
            entries = [(p, g, e, c + (("lvmax", nullify - 1),)) for p, g, e, c in entries]
        if entries:
            out[item] = entries
    return out


class _Gear:
    """Tabela dos bônus dos itens, lida numa thread (o iteminfo leva ~1 s)."""

    def __init__(self):
        self.table, self.names, self.kinds, self._thread = None, {}, {}, None
        self.fam = {}                 # item -> itens com o mesmo bloco "[Durante o Evento]" (o mesmo evento)
        self.display = {}             # item -> nome que o jogo mostra (a lista para a busca do aviso de item)
        self.art = {}                 # item -> nome do arquivo da ilustração dele no data.grf
        self.heals = set()            # itens que recuperam HP ou SP (poções, elixires)
        self.plain = frozenset()      # os consumíveis (itemkind.parse_usable): a lista dos efeitos acompanhados
        self.timed = frozenset()      # os que têm efeito que dura (acompanhados, mostram o tempo)
        self.casts = frozenset()      # os que conjuram uma skill (o efeito, se houver, chega logo depois do uso)

    def start(self, path):
        if self.table is not None or self._thread is not None or not path:
            return

        def run():
            try:
                # o resumo da lista de itens vem do disco enquanto o arquivo do jogo não mudar (gamecache): rodar
                # o iteminfo inteiro leva mais de 1 s de processamento, e a janela fica lenta enquanto isso
                import gamecache
                d = gamecache.items(path)
                self.timed, self.casts = d["timed"], d["casts"]
                self.plain = d["plain"]                              # antes dos nomes: quem olha os nomes já os acha
                self.names, self.display, self.art, self.kinds = d["names"], d["display"], d["art"], d["kinds"]
                self.heals = d["heals"]
                self.fam = families(d["table"])
                self.table = d["table"]
            except (OSError, ValueError, IndexError, KeyError):
                self.table = {}
            finally:
                self._thread = None
        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()

    def reload(self, path):
        """O jogo atualizou com o programa aberto: lê a lista de novo. O que já estava segue valendo até a nova
        ficar pronta (e continua valendo se ela não abrir)."""
        if self.table is None or self._thread is not None or not path:
            return

        def run():
            try:
                import gamecache
                d = gamecache.items(path)
                self.timed, self.casts = d["timed"], d["casts"]
                self.plain = d["plain"]                              # antes dos nomes: quem olha os nomes já os acha
                self.names, self.display, self.art, self.kinds = d["names"], d["display"], d["art"], d["kinds"]
                self.heals = d["heals"]
                self.fam = families(d["table"])
                self.table = d["table"]
            except (OSError, ValueError, IndexError, KeyError):
                pass
            finally:
                self._thread = None
        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()

    @property
    def loading(self):
        return self._thread is not None


GEAR = _Gear()


def _iteminfo_path():
    try:
        import clientdata
        grf = clientdata.NAMES.grf
    except ImportError:
        grf = None
    return os.path.join(os.path.dirname(grf), "System", "iteminfo_new.lub") if grf else None


def gear_ready():
    """A lista de itens do jogo já carregou (ou não há jogo instalado)? Antes disso o bônus dos itens vestidos não
    entra na conta, e medir contra a XP exata daria o resultado errado."""
    path = _iteminfo_path()
    GEAR.start(path)
    return not path or GEAR.table is not None


def families(table):
    """{item: frozenset dos itens com o mesmo bloco "[Durante o Evento]"} (os de um evento só)."""
    by = {}
    for i, entries in table.items():
        for e in entries:
            if e[2]:
                by.setdefault(e[2], set()).add(i)
    return {i: frozenset(ids) for ids in by.values() for i in ids}


def _ids(values):
    out = set()
    for i in values or []:
        try:
            out.add(int(i))
        except (TypeError, ValueError):
            pass
    return out


def event_off(cfg, fam=None):
    """Itens cujo bônus "[Durante o Evento]" não conta: os que a pessoa desmarcou, os de evento acabado (EVENT_ENDED,
    se a pessoa não marcou de novo: xp_event_on) e os do mesmo evento que eles (o mesmo bloco no texto do item). No
    teste triplo de 2026-11-29 a Carta Família Tubarão da Diva contava +15% com a Carta Baby Shark, do mesmo evento,
    já desmarcada: a XP exata da Diva só fechou sem ela."""
    fam = GEAR.fam if fam is None else fam
    on = _ids(cfg.get("xp_event_on"))
    out = _ids(cfg.get("xp_event_off")) | (EVENT_ENDED - on)
    for i in list(out):
        out |= fam.get(i, frozenset())
    return frozenset(out - on)


def event_toggle(cfg, item, fam=None):
    """Liga ou desliga o bônus de evento do item e dos do mesmo evento; devolve True se ligou."""
    fam = GEAR.fam if fam is None else fam
    group = set(fam.get(item, ())) | {item}
    turn_on = item in event_off(cfg, fam)
    off, on = _ids(cfg.get("xp_event_off")), _ids(cfg.get("xp_event_on"))
    if turn_on:
        off, on = off - group, on | group
    else:
        off, on = off | group, on - group
    cfg["xp_event_off"], cfg["xp_event_on"] = sorted(off), sorted(on)
    return turn_on


def event_items(c):
    """{item: %} dos itens com bônus "[Durante o Evento]" vestidos em algum momento da gravação (guardado enquanto a
    gravação não muda: percorre todas as trocas de equipamento, ~80 ms num replay grande)."""
    GEAR.start(_iteminfo_path())
    m = _moment(c)
    if m["evi"] is None:
        m["evi"] = _event_items(c)
    return dict(m["evi"])


def _event_items(c):
    table = GEAR.table or {}
    out = {}
    for _t, state in getattr(c, "equip_log", None) or []:
        for it in state.values():
            for i in [it.item_id] + [x for x in it.cards if x]:
                pct = sum(e[0] for e in table.get(i, ()) if e[2])
                if pct:
                    out[i] = pct
    return out


def _set_name(n):
    """O nome de uma peça citada num conjunto, como o do item vestido. O texto às vezes cita entre colchetes
    ("[Greva Sombria do Perito]"): 61 conjuntos com XP só batem sem eles. "[Visual] X" fica como está."""
    nn = _norm(n)
    return nn[1:-1].strip() if nn.startswith("[") and nn.endswith("]") else nn


def gear_bonus(worn, event_on, table=None, names=None, event_off=frozenset(), level=None):
    """(% de XP dos itens vestidos, [itens que deram bônus]) para {bit do slot: Item}.
    event_off: itens cujo bônus de evento não conta mesmo com event_on. As condições do texto (parse_gear) usam o refino
    e o grau do item vestido (os de uma carta, os do item onde ela está) e o nível `level` de quem veste (sem ele, as
    de nível contam): o Gorro Felino Mágico +14 do Cardeal do teste triplo = 4 × 3% = +12%. `level` pode ser um nível
    por item ({item: nível}, de gear_levels): o jogo confere a condição de nível de cada peça em momentos próprios."""
    table = GEAR.table if table is None else table
    names = GEAR.names if names is None else names
    if not table or not worn:
        return 0, []
    ids = set()
    refine, grade, by_name = {}, {}, {}
    for it in worn.values():
        r = getattr(it, "refine", 0) or 0
        gr = getattr(it, "grade", 0) or 0
        by_name[names.get(it.item_id)] = by_name.get(names.get(it.item_id), 0) + r
        for i in [it.item_id] + [c for c in it.cards if c]:
            ids.add(i)
            refine[i] = max(refine.get(i, 0), r)
            grade[i] = max(grade.get(i, 0), gr)
    worn_names = {names.get(i) for i in ids}
    total, who = 0, []
    for i in sorted(ids):
        got = 0
        lv = level.get(i) if isinstance(level, dict) else level
        for entry in table.get(i, ()):
            pct, group, event = entry[:3]
            cond = entry[3] if len(entry) > 3 else ()
            if event and (not event_on or i in event_off):
                continue
            if group and not all(_norm(n) in worn_names or _set_name(n) in worn_names for n in group):
                continue
            ok = True
            for kind, val in cond or ():
                if kind == "each":
                    pct = pct * (refine.get(i, 0) // max(1, val))
                elif kind == "refine":
                    ok = ok and refine.get(i, 0) >= val
                elif kind == "lvmin":
                    ok = ok and (lv is None or lv >= val)
                elif kind == "lvmax":
                    ok = ok and (lv is None or lv <= val)
                elif kind == "grade":
                    ok = ok and grade.get(i, 0) >= val
                elif kind == "setsum":
                    parts = {_set_name(n) for n in group or ()} | {names.get(i)}
                    ok = ok and sum(by_name.get(n, 0) for n in parts) >= val
                else:                                  # cabeçalho que o programa não entende: não conta
                    ok = False
            if ok:
                got += pct
        if got:
            total += got
            who.append(i)
    return total, who


def gear_windows(c, event_on, event_off=frozenset()):
    """[(início, fim, %)] do bônus dos itens vestidos. Trocas de equipamento seguidas que dão a mesma % viram uma
    janela só, e a % de cada troca é calculada uma vez (há quem troque de equipamento mais de mil vezes numa
    sessão: refazer tudo a cada abate deixava a conta da XP cada vez mais lenta)."""
    GEAR.start(_iteminfo_path())
    if GEAR.table is None:
        return []
    log = getattr(c, "equip_log", None) or [(0, {})]
    moves = getattr(c, "server_moves", None) or []
    ups = getattr(c, "level_ups", None) or []
    start = c.session.base_level or 1
    g = _CACHE.get("g")
    key = (event_on, event_off, id(GEAR.table), start)
    if (g is None or g["c"]() is not c or g["first"] is not log[0] or g["key"] != key
            or len(g["since"]) > len(log)):
        g = _CACHE["g"] = dict(c=weakref.ref(c), first=log[0], key=key, since=[], rows=[], pct={})
    since, rows, pcts = g["since"], g["rows"], g["pct"]
    for i in range(len(since), len(log)):      # desde quando cada peça está vestida (a mesma peça = o mesmo objeto)
        prev = since[i - 1] if i else {}
        since.append({id(it): prev.get(id(it), log[i][0]) for it in log[i][1].values()})
    up_t = [u[0] for u in ups]

    def entry(i, end):
        # As condições de nível das peças (Medalha de Experiência: 10% até o 174 e 4% do 175 em diante; Bolsa Mágica
        # do Antonio: 10% até o 99) valem pelo nível de quando o JOGO as confere: ao vestir a peça e a cada troca de
        # servidor de mapa (no ROLatam, cada troca de mapa). Medido nas sessões de leveling de 2026-12-12/13: do 99
        # ao 110 sem sair do mapa a Bolsa seguiu pagando 10%; do 170 ao 180 a Medalha e os Sombrios de EXP só caíram
        # depois de trocar de mapa. Até a 2.3.0 valia só o nível de quando a peça foi vestida
        t, state = log[i]
        if not state:
            return []
        a, b = bisect.bisect_right(moves, t), bisect.bisect_left(moves, end)
        cuts = [t] + moves[a:b] + [end]
        out = []
        for n in range(len(cuts) - 1):
            if cuts[n + 1] <= cuts[n] and n + 2 < len(cuts):
                continue                          # duas trocas no mesmo instante
            seen = cuts[n] if n else (moves[a - 1] if a else None)     # a última troca de servidor de mapa até aqui
            levels = {}
            for it in state.values():
                ev = since[i][id(it)]
                if seen is not None and seen > ev:
                    ev = seen
                k = bisect.bisect_right(up_t, ev)
                lv = ups[k - 1][1] if k else start
                levels[it.item_id] = lv
                for card in it.cards:
                    if card:
                        levels[card] = lv
            sig = (i, tuple(sorted(levels.items())))
            pct = pcts.get(sig)
            if pct is None:
                pct = pcts[sig] = gear_bonus(state, event_on, event_off=event_off, level=levels)[0]
            out.append((cuts[n], cuts[n + 1], pct))
        return out

    for i in range(len(rows), len(log) - 1):   # a troca que já tem a seguinte não muda mais; só a última cresce
        rows.append(entry(i, log[i + 1][0]))
    out = []
    for part in rows[:len(log) - 1] + [entry(len(log) - 1, max(c.now, log[-1][0]))]:
        for a, b, pct in part:
            if not pct:
                continue
            if out and out[-1][1] == a and out[-1][2] == pct:
                out[-1] = (out[-1][0], b, pct)
            else:
                out.append((a, b, pct))
    return out


def gear_levels(c, t):
    """{item vestido (e cada carta dele): o nível que vale para as condições de nível do texto} no instante t: o de
    quando a peça foi vestida ou o da última troca de servidor de mapa, o que veio depois (ver gear_windows)."""
    since, state = {}, {}
    for when, st in getattr(c, "equip_log", None) or ():
        if when > t:
            break
        since = {id(it): since.get(id(it), when) for it in st.values()}
        state = st
    moves = getattr(c, "server_moves", None) or []
    k = bisect.bisect_right(moves, t)
    seen = moves[k - 1] if k else None
    out = {}
    for it in state.values():
        ev = since[id(it)]
        if seen is not None and seen > ev:
            ev = seen
        lv = level_at(c, ev)
        out[it.item_id] = lv
        for card in it.cards:
            if card:
                out[card] = lv
    return out



def recordings_before(path, session, limit=20):
    """Gravações anteriores do mesmo personagem na mesma pasta, da mais nova para a mais velha:
    [{"path", "when"}]."""
    import meter
    if not path or not session.gid:
        return []
    folder = os.path.dirname(path)
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    out = []
    for name in names:
        p = os.path.join(folder, name)
        if not name.lower().endswith(".rrf") or os.path.normcase(p) == os.path.normcase(path):
            continue
        info = meter._xp_info(p)
        if info and info[0] == session.gid and info[1] < session.recorded_at:
            out.append(dict(path=p, when=info[1]))
    out.sort(key=lambda r: r["when"], reverse=True)
    return out[:limit]


def summary(c, cfg, rng=None):
    """Números para comparar duas gravações: duração, XP (total, por minuto e por hora, em % do nível quando dá),
    abates, abates por minuto e fator."""
    est = estimate(c, cfg, rng)
    return dict(span=est["span"], xp=est["xp"], pct=est["pct"], per_min=est["per_min"],
                per_min_pct=est["per_min_pct"], per_hour=est["per_hour"], per_hour_pct=est["per_hour_pct"],
                kills=est["kills"], kills_per_min=est["kills_per_min"], factor=est["factor"],
                level=c.session.base_level, unknown=est["unknown"])


def progress(c, cfg, t=None):
    """Onde quem grava está no nível no instante t (agora): dict(level, xp, need, pct, since) ou None. Parte do
    último ponto exato (começo da gravação ou a última subida de nível) mais a XP estimada desde então."""
    t = c.now if t is None else t
    exact = [a for a in anchors(c) if a[0] <= t]
    # o último ponto conhecido: exato (começo da gravação ou subida de nível) ou a leitura que quem joga digitou
    an = [p[:3] for p in points(c, cfg) if p[0] <= t]
    up = bool(an) and len(exact) > 1 and an[-1] == exact[-1]     # o último ponto é uma subida de nível
    kept = getattr(c, "reset_level", None)
    if kept is not None and kept[0] <= t and (not an or an[-1][0] < kept[0]):
        an.append(kept)                 # o Zerar apagou os abates de antes: parte de onde estava no nível (keep_level)
        up = False
    if not an:
        return None
    ta, lv, x0 = an[-1]
    nd = need(c, cfg, lv)
    xpv = x0
    pr = party_rate(c, cfg) if t >= c.now and not net_exact(c, cfg) else None
    if t > ta and pr:
        # no grupo: o ritmo medido pelas leituras nos pedaços "longe" (os abates longe não aparecem) e os abates vistos
        # nos outros (a divisão desligada por uma saída de membro, o grupo que acabou)
        longe, other = _seen_split(c, cfg, ta, t)
        xpv += pr["rate"] * longe + other
    elif t > ta:
        est = estimate(c, cfg, (ta, t))
        # a entrega no instante da subida foi o que subiu: a XP dela é do nível que fechou, não deste
        xpv += est["xp"] - sum(q["xp"] for q in est["quests"] if q["xp"] and _at_levelup(ta, q["t"], up))
    lost, deaths = death_loss(c, cfg, ta, x0, lv, t)       # morte sem seguro: −5% do nível cada
    xpv = max(0.0, xpv - lost)
    return dict(level=lv, xp=xpv, need=nd, pct=(100.0 * xpv / nd) if nd else None, since=ta, lost=lost,
                deaths=deaths)


def keep_level(c, cfg):
    """Antes do Zerar, que apaga os abates: guarda onde quem grava está no nível agora (progress usa isso como ponto
    de partida, senão a posição no nível voltava para trás). As medidas com XP exata deixam de fora o trecho cortado
    (level_segments, exact_segments)."""
    if not c.death_log:
        return
    pr = progress(c, cfg)
    if pr is not None:
        c.reset_level = (c.now, pr["level"], pr["xp"])


def death_note(c, cfg):
    """(mortes sem seguro desde o último ponto exato, % do nível que elas tiraram) ou None, para o aviso."""
    pr = progress(c, cfg)
    if not pr or not pr.get("deaths") or not pr.get("need"):
        return None
    return pr["deaths"], 100.0 * pr["lost"] / pr["need"]


HUNT_ROWS = 6                 # quantas caças em andamento a aba XP mostra (medido: até 6 de uma vez num mapa)
HUNT_FRESH_MS = 10 * 60000    # fora do mapa da caça, ela fica na aba por este tempo depois do último abate que contou
HUNT_MAX_PARTS = 8            # até quantos objetivos a ordem do objetivo é levada a sério (o jogo usa 1, 2, 3)


def hunts(c):
    """Missões de caça de quem grava que contaram nesta gravação, na ordem em que cada uma começou a contar (a linha
    dela não troca de lugar a cada abate). Cada uma: dict(quest, parts=[(contagem, meta) ou None], mobs=[id do
    monstro ou None], places=[mapa ou None], count, goal, t (último progresso), t0 (o primeiro), map (o mapa do
    último), full, done).
    Os objetivos vêm inteiros quando o jogo listou a missão (meter.quest_goals: ao entrar no servidor de mapa ou ao
    aceitar a missão), também os que ainda não contaram nada (0/20). Sem a lista (replay do jogo começado com a
    missão já aceita) só aparece o objetivo que já contou; o que se sabe que existe sem ter contado fica None ("?").
    full: o jogo listou todos os objetivos. done: todos completos, só afirmado com a lista inteira (sem ela, a
    missão de dois monstros parecia pronta com o primeiro completo)."""
    out = []
    listed_all = getattr(c, "quest_goals", None) or {}
    prog = getattr(c, "quest_prog", None) or {}
    for quest, seen in getattr(c, "quest_hunts", {}).items():
        if not seen:
            continue
        listed = listed_all.get(quest) or {}
        keys = set(seen) | set(listed)
        if not listed:
            for ident in {k[0] for k in seen}:        # antes do 2º objetivo existe o 1º (a ordem começa em 1)
                top = max(k[1] for k in seen if k[0] == ident)
                if 1 < top <= HUNT_MAX_PARTS:
                    keys |= {(ident, n) for n in range(1, top)}
        parts, mobs, places = [], [], []
        for k in sorted(keys):
            info = listed.get(k)
            if k in seen:
                parts.append((seen[k][0], seen[k][1]))
            elif info is not None:
                parts.append((info[0], info[1]))
            else:
                parts.append(None)
            mobs.append(info[2] if info is not None else None)
            places.append(info[3] if info is not None else None)
        known = [p for p in parts if p is not None and p[1] > 0]
        full = bool(listed) and len(known) == len(parts)
        t0, where = prog.get(quest) or (min(v[2] for v in seen.values()), None)
        out.append(dict(quest=quest, parts=parts, mobs=mobs, places=places, count=sum(min(p) for p in known),
                        goal=sum(p[1] for p in known), t=max(v[2] for v in seen.values()), t0=t0, map=where,
                        full=full, done=full and all(p[0] >= p[1] for p in known)))
    out.sort(key=lambda r: (r["t0"], r["quest"]))
    return out


def hunt_text(h):
    """As contagens da caça, objetivo por objetivo, na ordem do jogo: "3/20 · 1/20". O objetivo completo vira "✓"
    enquanto outro ainda falta (o que sobra para caçar fica à vista); o que não se conhece, "?"."""
    parts = h["parts"]
    open_ = any(p is None or p[1] <= 0 or p[0] < p[1] for p in parts)
    out = []
    for p in parts:
        if p is None:
            out.append("?")
        elif p[1] <= 0:
            out.append("%d/?" % p[0])            # a meta não veio (missão aceita sem o pacote das metas)
        elif len(parts) > 1 and open_ and p[0] >= p[1]:
            out.append("✓")
        else:
            out.append("%d/%d" % p)
    return " · ".join(out)


def hunt_sum(h):
    """A caça de vários objetivos num número só, "42/45" (a faixa fixa, quando as contagens de cada um não cabem).
    None quando há um objetivo só ou algum que não se conhece (a soma seria a de uma parte da missão)."""
    parts = h["parts"]
    if len(parts) < 2 or any(p is None or p[1] <= 0 for p in parts):
        return None
    return "%d/%d" % (h["count"], h["goal"])


def hunt_frac(h):
    """Quanto da caça está feito, de 0 a 1 (a barra da linha). O objetivo que não se conhece conta como não
    começado, com a meta média dos outros."""
    parts = h["parts"]
    if not h["goal"] or not parts:
        return 0.0
    known = sum(1 for p in parts if p is not None and p[1] > 0)
    return min(1.0, h["count"] / (float(h["goal"]) * len(parts) / max(1, known)))


def hunt_targets(h):
    """O alvo de cada objetivo da caça: o nome do monstro, ou o do mapa quando vale qualquer monstro dele; None
    quando o jogo não disse (missão sem a lista)."""
    import meter
    out = []
    for mob, place in zip(h["mobs"], h["places"]):
        if place:
            out.append(map_title(place) or place)
        elif mob:
            out.append(meter.monster_name(mob) or None)
        else:
            out.append(None)
    return out


def hunt_view(c, limit=HUNT_ROWS):
    """O que a aba XP mostra das caças: (em andamento, prontas para entregar). Em andamento: as que contaram neste
    mapa; sem nenhuma aqui (na cidade, no mapa novo antes do primeiro abate que conta), as que contaram nos últimos
    HUNT_FRESH_MS. A caça largada em outro mapa não fica ocupando a aba; volta quando contar de novo. No máximo
    `limit` (as que contaram por último), sempre na ordem em que começaram."""
    hs = hunts(c)
    ready = [h for h in hs if h["done"]]
    here, now = getattr(c, "map", None), getattr(c, "now", 0)
    live = [h for h in hs if not h["done"] and h["map"] is not None and h["map"] == here]
    if not live:
        live = [h for h in hs if not h["done"] and now - h["t"] <= HUNT_FRESH_MS]
    if len(live) > limit:
        keep = {h["quest"] for h in sorted(live, key=lambda h: -h["t"])[:limit]}
        live = [h for h in live if h["quest"] in keep]
    return live, ready


def farm_start(c):
    """Quando o farm começou de verdade: o começo do 1º minuto que rendeu pelo menos 40% do melhor minuto até agora
    (os primeiros minutos costumam ser preparação: buffs, ir até o mapa, alguns abates no caminho). None sem abates."""
    m = _moment(c)
    if not m["farm"]:
        m["farm"] = (_farm_start(c),)
    return m["farm"][0]


def _farm_start(c):
    rows = [r for r in kills(c)[0] if r["t"] <= c.now and r["xp"]]
    if not rows and getattr(c, "net", False) and getattr(c, "xp_gains", None):
        # a rede, sem nenhum abate com XP na tabela (quem só recebe XP do grupo, mapa de monstros novos): pelos ganhos
        # de verdade. Havendo abates com XP na tabela vale a conta de sempre, que não tem os bônus: o Milagre que liga
        # no meio da sessão dobra os ganhos, e por eles o farm "recomeçaria" ali
        gains = [(t, x) for t, x in _net_farm(c) if t <= c.now and x > 0]
        if gains:
            mins = {}
            for t, x in gains:
                mins[t // 60000] = mins.get(t // 60000, 0.0) + x
            best = max(mins.values())
            first = min(m for m, v in mins.items() if v >= FARM_FRAC * best)
            return max(gains[0][0], first * 60000)
    if not rows:
        return None
    mins = {}
    for r in rows:
        mins[r["t"] // 60000] = mins.get(r["t"] // 60000, 0.0) + r["xp"]
    best = max(mins.values())
    first = min(m for m, v in mins.items() if v >= FARM_FRAC * best)
    return max(rows[0]["t"], first * 60000)


def no_known_xp(c):
    """Há abates, mas nenhum que renda XP pela base do programa (monstros que ela ainda não tem, ou que não dão
    XP): a previsão não tem como sair do "calculando"."""
    if getattr(c, "net", False) and getattr(c, "xp_gains", None):
        return False                             # a rede traz a XP de cada abate, com ou sem o monstro na tabela
    rows, _unknown = kills(c)
    return bool(rows) and not any(r["xp"] for r in rows)


def warming_up(c, cfg):
    """True enquanto a previsão ainda não vale: menos de 10 min de farm e menos de 1% do nível ganho. Gravação que
    continua a anterior (carry_from) conta o farm do fim dela: reiniciar para calibrar não volta ao "calculando…"."""
    k = carry(c)
    if k is not None and k["warm"]:
        return False
    start = farm_start(c)
    if start is None and not (k and k["rows"]):
        return True
    farm = (c.now - start) if start is not None else 0
    if farm + (k["farm_ms"] if k else 0) >= WARMUP_MS:
        return False
    nd = need(c, cfg, c.session.base_level) if c.session.base_level else None
    got = k["farm_xp"] if k else 0.0
    if start is not None:
        est = estimate(c, cfg, (0, c.now))
        # na rede o farm é tudo que não é missão (quem só recebe XP do grupo não tem abates dele)
        got += (est["xp"] - est["quest_xp"]) if est.get("net") else est["kill_xp"]
    return not (nd and got >= WARMUP_FRAC * nd)


def recent_parts(c, cfg):
    """O trecho que dá o ritmo recente: os últimos 10 min de farm (contando do começo do farm, não da gravação).
    (recorte desta gravação ou None, XP dos abates do fim da gravação anterior que completam os 10 min, tempo de
    caça deles), ou None enquanto aquece (warming_up). Sem gravação anterior ligada (carry_from): (recorte, 0, 0)."""
    if warming_up(c, cfg):
        return None
    start = farm_start(c)
    own = min(PACE_MS, c.now - start) if start is not None else 0
    rng = (c.now - own, c.now) if own > 0 else None
    k = carry(c)
    rest = PACE_MS - own
    rows = [(t, x) for t, x in k["rows"] if t >= -rest] if k is not None and rest > 0 else []
    if not rows:
        return (rng, 0.0, 0.0) if rng else None
    return rng, sum(x for _t, x in rows), _active_of(sorted(t for t, _x in rows), -rest, 0)


def recent_range(c, cfg):
    """O recorte desta gravação no ritmo recente (recent_parts), ou None."""
    parts = recent_parts(c, cfg)
    return parts[0] if parts else None


def recent_pace(c, cfg):
    """XP por minuto de caça no trecho recente (recent_parts), ou None enquanto aquece. Cada abate conta com o
    Milagre de agora (now_rows), não com o que valeu nele."""
    net = net_exact(c, cfg)
    pr = None if net else party_rate(c, cfg)
    if pr and unseen_lately(c, cfg):      # no grupo matando longe: o ritmo medido pelas leituras
        return pr["rate"] * 60000.0
    parts = recent_parts(c, cfg)
    if parts is None:
        return None
    rng, more, more_ms = parts
    got = sum(x for _t, x in now_rows(c, cfg, rng)) if rng else 0.0      # ritmo só dos abates
    ms = (active_ms(c, rng) if rng else 0.0) + more_ms
    if net and rng:
        # ...e, na rede, o que veio sem abate de quem joga (o grupo matando fora da tela): entra na XP e no tempo de
        # caça, senão quem só recebe ficava com 10 min de XP sobre 1 min de caça
        extra = estimate(c, cfg, rng).get("extra") or ()
        if extra:
            got += sum(x for _t, x in extra)
            times = sorted([r["t"] for r in kills(c, rng)[0]] + [t for t, _x in extra])
            ms = _active_of(times, rng[0], rng[1]) + more_ms
    rate = (got + more * carry_scale(c, cfg)) * 60000.0 / ms if ms > 0 else 0.0
    return rate if rate > 0 else None


# O Milagre dobra a XP de uma vez quando liga e quando acaba, e o ritmo dos últimos 10 min misturava abates de antes e
# de depois dele por 10 min. Um jogador no clock_01 (2026-11-19) subiu para o 250 uns 8 min depois do previsto: o
# Milagre acabou 14 min antes da subida, e a previsão seguiu no ritmo dobrado. Agora cada abate do trecho vale o
# primeiro passo do fator de agora (o Milagre; sem ele, o alvo da Oposição). Os outros bônus ficam como valeram:
# repesar todos pelo fator de agora piorou a previsão (o Njord e os manuais vão e voltam). Prever que o Milagre acaba
# na hora marcada também piorou: ele renova a cada 25 a 45 min de farm em quem tem.
def _first_step(a, t, mob, marks, first=None):
    """O primeiro passo do fator de um abate (factor_at): 1 + o Milagre ou, sem ele, o alvo da Oposição; `first`: o de
    quem matou (kill_first)."""
    return 1.0 + ((a["first"] or mark_pct(marks, t, mob)) if first is None else first) / 100.0


def now_rows(c, cfg, rng):
    """[(t, XP)] dos abates do recorte, cada um com o primeiro passo do fator de agora (o Milagre) no lugar do que
    valeu nele. No modo fixo (sem Milagre na conta), a XP de cada um como foi."""
    rows = [r for r in estimate(c, cfg, rng)["rows"] if r.get("total")]
    if not rows or factor(c, cfg)[0] is not None:
        return [(r["t"], r["total"]) for r in rows]
    wins, sets, marks = windows(c, cfg), settings(cfg, c), marks_of(c, cfg)
    parts = _parts(c, cfg, wins, sets)
    a_now = parts.at(c.now)
    pm = party_miracles(c)
    return [(r["t"], r["total"] * _first_step(a_now, c.now, r["mob"], marks, kill_first(c, dict(r, t=c.now), sets, pm))
             / _first_step(parts.at(r["t"]), r["t"], r["mob"], marks, kill_first(c, r, sets, pm))) for r in rows]


def miracle_step(c, cfg):
    """O multiplicador do Milagre agora: 2,0 com ele (o % dele), 1,0 sem (e no modo fixo)."""
    if factor(c, cfg)[0] is not None:
        return 1.0
    wins, sets = windows(c, cfg), settings(cfg, c)
    return 1.0 + _parts(c, cfg, wins, sets).at(c.now)["first"] / 100.0


def carry_scale(c, cfg):
    """Quanto a XP que veio do fim da gravação anterior (carry) vale no Milagre de agora: ele pode ter ligado ou
    acabado entre uma gravação e a outra."""
    k = carry(c)
    if not k or not k.get("m"):
        return 1.0
    return miracle_step(c, cfg) / k["m"]


# Reiniciar a gravação (para calibrar) não zera o ritmo do "Até o próximo nível": a gravação que começa até 1 min
# depois do fim da anterior, do mesmo personagem, guarda os abates dos últimos 10 min de farm dela (só o tempo e a
# XP de cada um: a gravação anterior não fica presa na memória). O widget liga as duas quando passa de uma para a
# outra, e de novo quando mede a XP da anterior (a correção pode ter mudado com a medida).
CARRY_GAP_S = CALIBRATE_GAP_S


def carry(c):
    """O fim da gravação anterior que esta continua (carry_from): dict(rows [(ms antes do fim dela, XP)], farm_ms,
    farm_xp, warm (ela já tinha passado do aquecimento), gap (s entre as duas)), ou None."""
    return getattr(c, "carry", None)


def carry_from(c, prev, cfg):
    """Liga a gravação `c` à `prev` se `c` começou até 1 min depois do fim de `prev` (mesmo personagem). True se
    ligou. Abre uma gravação velha no meio (ou de outro personagem) e nada muda."""
    if c is None or prev is None or c is prev:
        return False
    s, p = c.session, prev.session
    if not s.gid or s.gid != p.gid:
        return False
    start, before = _seconds(s.recorded_at), _seconds(p.recorded_at)
    if start is None or before is None or start <= before:
        return False
    gap = start - (before + prev.now / 1000.0)
    if gap > CARRY_GAP_S:
        return False
    fs = farm_start(prev)
    rows, farm_ms, farm_xp = [], 0.0, 0.0
    if fs is not None:
        est = estimate(prev, cfg, (fs, prev.now))
        farm_ms, farm_xp = float(prev.now - fs), est["kill_xp"]
        # cada abate com o Milagre do fim dela (now_rows); "m" diz qual era, para a nova repesar se ele mudou
        rows = sorted((t - prev.now, x) for t, x in now_rows(prev, cfg, (max(fs, prev.now - PACE_MS), prev.now)))
    old = carry(prev)
    if old is not None and farm_ms < PACE_MS:
        # a anterior também continuava outra (reiniciou duas vezes seguidas): os abates de lá completam os 10 min
        # (o intervalo entre as gravações fica de fora do tempo de caça pela regra das pausas)
        k = carry_scale(prev, cfg)
        rows = [(t - prev.now, x * k) for t, x in old["rows"] if t - prev.now >= -PACE_MS] + rows
        farm_ms += old["farm_ms"]
        farm_xp += old["farm_xp"]
    c.carry = dict(rows=rows, farm_ms=farm_ms, farm_xp=farm_xp, warm=not warming_up(prev, cfg), gap=gap,
                   m=miracle_step(prev, cfg))
    return True


# O ritmo do "Até o próximo nível" conta só o tempo caçando: o intervalo entre abates que passa de 30 s (ou de 3× o
# intervalo típico do trecho, numa caça lenta) é pausa e sai da conta (ir à cidade, trocar de mapa, esperar buff).
# Medido nas gravações de leveling de dois jogadores (2026-11-19): com o tempo todo, a previsão saía longa demais
# (mediana do erro 22% e 30%, os 20% piores acima de 49% e 101%); só com o tempo caçando, 20% e 27% (44% e 67%).
IDLE_GAP_MS = 30000
IDLE_TYPICAL = 3


def active_ms(c, rng):
    """Quanto do recorte foi caça: o recorte menos a parte de cada intervalo sem abate (contando as pontas) que passa
    do limite de pausa. Nunca menos que 1 min (ou o recorte, se for menor): dois abates seguidos não viram um ritmo."""
    t0, t1 = rng
    return _active_of(sorted(r["t"] for r in kills(c, rng)[0]), t0, t1)


def _active_of(times, t0, t1):
    """active_ms de uma lista ordenada de tempos de abate no recorte (t0, t1)."""
    inner = [b - a for a, b in zip(times, times[1:])]
    limit = max(IDLE_GAP_MS, IDLE_TYPICAL * statistics.median(inner)) if inner else IDLE_GAP_MS
    edges = [t0] + times + [t1]
    idle = sum(g - limit for g in (b - a for a, b in zip(edges, edges[1:])) if g > limit)
    span = t1 - t0
    return max(span - idle, min(span, 60000))


def time_to_level(c, cfg, per_min=None):
    """(ms até o próximo nível, XP que falta) ou (None, None). Usa a posição no nível (progress) e o ritmo dos
    últimos minutos (ou `per_min`, se vier); 0 se a estimativa já passou do nível."""
    pr = progress(c, cfg)
    rate = per_min or recent_pace(c, cfg)
    if pr is None or not pr["need"] or not rate or rate <= 0:
        return None, None
    left = pr["need"] - pr["xp"]
    if left <= 0:
        return 0, 0
    return left / rate * 60000.0, left


def span_text(ms):
    """Duração longa em palavras: "45 min", "3 h 20 min", "4 dias 6 h"."""
    from i18n import _
    minutes = int(ms // 60000)
    if minutes < 60:
        return _("%d min") % max(1, minutes)
    hours, minutes = divmod(minutes, 60)
    if hours < 48:
        return _("%d h %02d min") % (hours, minutes)
    days, hours = divmod(hours, 24)
    return _("%d dias %d h") % (days, hours)


# --- simulador: "e se eu caçasse no mapa X?" -----------------------------------------------------------------------
#
# A mistura de monstros de um mapa vem dos abates da própria pessoa nele (o registro de aprendizado guarda, por
# gravação, quantos de cada monstro ela matou em cada mapa: é o que ela caça de verdade) ou, sem isso, de quantos
# nascem de cada um (data/map_spawns.json: a lista do /navi do jogo, com os mapas novos do LATAM; o rAthena só nos
# que o /navi não tem). A conta troca cada abate do recorte por um abate "médio" do mapa X, no mesmo instante (os
# bônus de cada momento valem igual: Njord, Milagre, manual...), com a penalidade de nível de cada monstro de X, o
# spotlight deles e a correção medida em X.

MAP_MIX_MIN = 30              # abates num mapa para a mistura da pessoa valer no lugar da do /navi
MAP_MIX_RECS = 20             # gravações guardadas por mapa no registro
LEARN_MAPS = 300              # mapas guardados no registro
MAP_MIX_PASS = 10             # menos abates que isto numa gravação: só passou pelo mapa (não entra)
MAP_LEVEL_SHARE = 0.05        # a faixa de nível de um mapa: só os monstros com pelo menos isto da mistura
_SPAWNS = None
_SPAWN_SRC = {}               # mapa -> "jogo" (o /navi do cliente do LATAM) | "rathena" (os que o /navi não tem)
_MAP_NAMES = {}               # mapa -> o nome dele no /navi
_NAVI_LEVELS = {}             # monstro -> o nível dele no /navi do LATAM


def spawn_table():
    """{mapa: [(monstro, quantos nascem)]} de data/map_spawns.json, lido uma vez: os do /navi do jogo ("maps") e os
    que só o rAthena tem ("rathena")."""
    global _SPAWNS
    if _SPAWNS is None:
        _SPAWNS = {}
        try:
            with open(os.path.join(_DATA, "map_spawns.json"), encoding="utf-8") as f:
                data = json.load(f)
            for key, source in (("maps", "jogo"), ("rathena", "rathena")):
                for m, mobs in (data.get(key) or {}).items():
                    if m not in _SPAWNS:
                        _SPAWNS[m] = [(int(mob), int(n)) for mob, n in mobs]
                        _SPAWN_SRC[m] = source
            _MAP_NAMES.update({str(m): str(n) for m, n in (data.get("names") or {}).items()})
            _NAVI_LEVELS.update({int(m): int(v) for m, v in (data.get("levels") or {}).items()})
        except (OSError, ValueError, TypeError, AttributeError):
            pass
    return _SPAWNS


def latam_level(mob):
    """O nível do monstro no LATAM (o /navi do jogo), ou None."""
    spawn_table()
    return _NAVI_LEVELS.get(mob)


def map_title(mapname):
    """O nome do mapa no /navi do jogo ("" se não tiver)."""
    spawn_table()
    return _MAP_NAMES.get(map_key(mapname), "")


def _huntable(mix):
    """A parte da mistura que conta: monstros com XP conhecida, sem as plantas e os cogumelos (XP quase nada, ninguém
    caça). {monstro: peso}"""
    known = {m: w for m, w in mix.items() if MOB_EXP.get(m)}
    top = max((MOB_EXP[m][1] for m in known), default=0)
    return {m: w for m, w in known.items() if MOB_EXP[m][1] > 0 and MOB_EXP[m][1] >= 0.01 * top}


FOREIGN_SHARE = 0.3       # parte da mistura com outro nível no LATAM a partir da qual o mapa é "de outra versão"
_FOREIGN = {}
# A Biosfera de Varmundt (bl_grass, bl_lava, bl_ice, bl_death; os monstros "[Eco]" 21548 a 21578): no LATAM ela é a
# versão de antes da reforma coreana de 17/08/2022 (níveis 245 a 251 no /navi do jogo, uns 3M de HP); a nossa tabela
# é a coreana de depois dela (níveis 252 a 255, 21 a 31M de HP, XP "muito maior que antes" pela nota da Gravity).
# Medido no LATAM (RagnarokReplay_0004 → mtk farm, bl_lava, 24/10/2026, 17 abates sozinho em 63 s): a XP real foi
# 11 a 17% da lista com os bônus (conforme o evento do servidor daquele dia, que o replay não mostra). Só para o
# simulador explicar: a tabela não muda; uma caçada medida no mapa é que corrige (predict).
BIO_MOBS = range(21548, 21579)
BIO_LATAM = (0.11, 0.17)


def latam_other(mix):
    """Os monstros da mistura que contam (_huntable) com outro nível no LATAM (o /navi do jogo) que na nossa tabela de
    XP, que é a coreana: ([(monstro, nível da tabela, nível no LATAM)], parte deles na mistura de 0 a 1)."""
    known = _huntable(mix or {})
    wsum = float(sum(known.values()))
    other = [(m, MOB_EXP[m][0], latam_level(m)) for m in known
             if latam_level(m) and latam_level(m) != MOB_EXP[m][0]]
    return other, (sum(known[m] for m, _a, _b in other) / wsum if other and wsum else 0.0)


def foreign_map(mapname):
    """True se no LATAM o mapa é de outra versão que a da nossa tabela de XP: FOREIGN_SHARE ou mais da mistura dele
    (a do /navi do jogo) tem outro nível lá — a Biosfera (BIO_MOBS), algumas Ilusões. A XP medida num mapa assim vale
    só para ele: fica fora do "normal" do personagem (_baseline), da média geral e da comparação entre mapas que
    separa o spotlight do evento do servidor; e um trecho nele não decide o evento do servidor."""
    m = map_key(mapname or "")
    got = _FOREIGN.get(m)
    if got is None:
        spawns = spawn_table().get(m) if m else None
        got = _FOREIGN[m] = bool(spawns) and latam_other(dict(spawns))[1] >= FOREIGN_SHARE
    return got


def _foreign_in(c, t0, t1):
    """True se o trecho passou por algum mapa de outra versão (foreign_map)."""
    return any(foreign_map(m) for s, e, m in c.map_spans() if s < t1 and e > t0)


def map_levels(mix):
    """(nível médio, menor, maior) dos monstros que contam na mistura de um mapa (a média pelo peso de cada um; a
    faixa sem os raros), ou None."""
    hunt = _huntable(mix or {})
    wsum = float(sum(hunt.values()))
    if not wsum:
        return None
    avg = sum(MOB_EXP[m][0] * w for m, w in hunt.items()) / wsum
    main = [MOB_EXP[m][0] for m, w in hunt.items() if w >= MAP_LEVEL_SHARE * wsum] or [MOB_EXP[m][0] for m in hunt]
    return avg, min(main), max(main)


def log_map_mix(lrn, c, name, when):
    """Guarda no registro quantos de cada monstro quem grava matou em cada mapa nesta gravação (a mesma gravação lida
    de novo troca a anotação)."""
    spans = sorted(c.map_spans())
    starts = [s for s, _e, _m in spans]
    per = {}
    for r in kills(c)[0]:
        i = bisect.bisect_right(starts, r["t"]) - 1
        m = map_key(spans[i][2]) if i >= 0 else map_key(c.session.map)
        if m:
            mobs = per.setdefault(m, {})
            mobs[str(r["mob"])] = mobs.get(str(r["mob"]), 0) + 1
    maps = lrn.setdefault("maps", {})
    for m, mobs in per.items():
        if sum(mobs.values()) < MAP_MIX_PASS:
            continue
        e = maps.setdefault(m, dict(recs={}))
        e.setdefault("recs", {})[name] = mobs
        e["last"] = when[:10]
        if len(e["recs"]) > MAP_MIX_RECS:
            e["recs"] = dict(list(e["recs"].items())[-MAP_MIX_RECS:])
    if len(maps) > LEARN_MAPS:
        lrn["maps"] = dict(sorted(maps.items(), key=lambda kv: str(kv[1].get("last") or ""))[-LEARN_MAPS:])


def map_mix(cfg, mapname):
    """(mistura {monstro: peso}, origem "seus" | "jogo" | "rathena") do mapa, ou (None, None) se não se sabe."""
    m = map_key(mapname)
    own = {}
    entry = (((cfg or {}).get("xp_learn") or {}).get("maps") or {}).get(m) or {}
    for mobs in (entry.get("recs") or {}).values():
        for mob, n in (mobs or {}).items():
            try:
                own[int(mob)] = own.get(int(mob), 0) + int(n)
            except (TypeError, ValueError):
                continue
    if sum(own.values()) >= MAP_MIX_MIN:
        return own, "seus"
    spawns = spawn_table().get(m)
    if spawns:
        return dict(spawns), _SPAWN_SRC.get(m, "jogo")
    return None, None


def sim_maps(cfg, level=None):
    """Os mapas que dá para simular: [(mapa, origem, abates seus, (nível médio, menor, maior) ou None)]. Com `level`
    (o de quem gravou), primeiro os de monstros de nível mais perto do dele; sem, primeiro os que a pessoa caçou."""
    own = {}
    for m, e in ((((cfg or {}).get("xp_learn") or {}).get("maps")) or {}).items():
        n = sum(sum(v.values()) for v in (e.get("recs") or {}).values() if isinstance(v, dict))
        if n >= MAP_MIX_MIN:
            own[m] = n
    out = []
    for m in set(own) | set(spawn_table()):
        mix, source = map_mix(cfg, m)
        if mix:
            out.append((m, source, own.get(m, 0), map_levels(mix)))
    if level:
        out.sort(key=lambda r: (r[3] is None, abs(r[3][0] - level) if r[3] else 0, -r[2], r[0]))
    else:
        out.sort(key=lambda r: (r[1] != "seus", -r[2], r[0]))
    return out


def sim_map(c, cfg, rng, mapname, over=None):
    """A XP do recorte se cada abate dele (o mesmo número, nos mesmos instantes) fosse num monstro do mapa
    `mapname`, na proporção da mistura do mapa; `over`: os bônus trocados no simulador (como em simulate).
    dict(xp, base_xp (o recorte como foi, pela mesma conta), kills, per_kill, per_min, per_hour, source, corr,
    mobs=[dict(mob, name, lv, share (da mistura), pen, per_kill)], unknown (parte da mistura sem XP conhecida)) ou
    None (mapa sem mistura ou recorte sem abates)."""
    mix, source = map_mix(cfg, mapname)
    rows, _unk = kills(c, rng)
    if not mix or not rows:
        return None
    total_w = float(sum(mix.values()))
    unknown = 1.0 - sum(w for m, w in mix.items() if MOB_EXP.get(m)) / total_w if total_w else 1.0
    known = _huntable(mix)        # plantas e cogumelos (XP quase nada) ninguém caça: ficam de fora da média
    wsum = float(sum(known.values()))
    if not wsum:
        return None
    f, source_f, corr = factor(c, cfg)
    mode = cfg.get("xp_mode") if cfg.get("xp_mode") in MODES else "auto"
    p = (predict(cfg, c.session.gid, mapname, band_of(c.session.base_level))
         if mode in ("auto", "medido") and f is None else None)
    corr_x = p[0] if p else corr
    wins = sets = marks = parts = spots = None
    if f is None:
        if over:
            wins, sets = _overridden(c, cfg, over)
            parts = _Parts(wins, sets)
        else:
            wins, sets = windows(c, cfg), settings(cfg, c)
            parts = _parts(c, cfg, wins, sets)
        marks, spots = marks_of(c, cfg), event_spots(c)
    spot_x = spot_maps(cfg, c).get(map_key(mapname), 0.0)
    pm = party_miracles(c) if f is None else {}
    total = 0.0
    per_mob = {m: 0.0 for m in known}
    for r in rows:
        lv = level_at(c, r["t"])
        share = r["share"]
        if f is None:
            a = dict(parts.at(r["t"]), spot=spot_x)       # o spotlight é o do mapa X, não o do mapa de verdade
            kf = kill_first(c, r, sets, pm)
        for m, w in known.items():
            data = MOB_EXP[m]
            pen = level_mod(data[0] - lv, mapname)
            k = f if f is not None else factor_at(r["t"], wins, sets, m, marks, a, spots, kf) * corr_x
            v = (data[1] * pen // 100) * share * k
            per_mob[m] += v
            total += v * w / wsum
    n = len(rows)
    span = (rng[1] - rng[0]) if rng else c.now
    per_min = total * 60000.0 / span if span and span > 60000 else None
    base = estimate(c, cfg, rng)["kill_xp"]
    level = level_at(c, rng[1] if rng else c.now)
    from i18n import _
    mobs = [dict(mob=m, name=meter_name(m) or _("Monstro %d") % m, lv=MOB_EXP[m][0], share=w / wsum,
                 pen=level_mod(MOB_EXP[m][0] - level, mapname), per_kill=per_mob[m] / n)
            for m, w in sorted(known.items(), key=lambda kv: -kv[1])]
    # monstros que no LATAM têm outro nível (o /navi do jogo) que o da nossa tabela de XP: lá eles são de outra versão
    # (a Biosfera, algumas Ilusões), e a XP da tabela pode não bater com a do LATAM
    other, share = latam_other(mix)
    return dict(xp=total, base_xp=base, kills=n, per_kill=total / n, per_min=per_min,
                per_hour=per_min * 60 if per_min is not None else None, source=source, corr=corr_x,
                mobs=mobs, unknown=unknown, map=map_key(mapname), latam_other=other,
                measured=bool(p and p[1] in MEASURED), latam_share=share,
                bio_share=sum(w for m, w in known.items() if m in BIO_MOBS) / wsum)
