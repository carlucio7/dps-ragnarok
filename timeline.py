"""Linha do tempo de uma luta: o que estava no chefe, quem morreu, o que o chefe usou e o dano no tempo.

Os dados saem daqui prontos para a aba "Linha do tempo" (analysis_ui), que sobrepõe gráficos e marcações:

  - faixas: status no chefe (Garra Sombria, Pólen, Avanço Sísmico, Dor Máxima...), cada uma com os trechos ativos;
  - pontos: mortes, ressurreições, skills do chefe, dano refletido pela Dor Máxima, usos da Garra Sombria,
    golpes fortes e Elo Celestial;
  - linhas: começo de cada fase e do clímax;
  - golpes: dano de cada jogador no chefe, dano recebido e HP estimado do chefe, para as curvas.
"""

import bisect
import collections

import analysis as an
import contrib
import dedoduro as dd
import meter
from fmt import dec
from i18n import _

PAD_MS = 3000                 # folga antes e depois da luta
REFLECT_JOIN_MS = 150         # reflexos da mesma Dor Máxima chegam juntos: viram um ponto só
RELIEVE = 1166                # Alívio no chefe: val1 = redução de dano em % (10 por nível; cada Alma viva +1 nível)
HEAL = 28                     # Curar: o servidor manda curas de efeitos sem quem lançou (fonte 0)
# curas sem autor: status no curado -> skill que cura sozinha (Mediale Votum a cada 2 s, Talismã de Proteção a cada 3 s)
HEAL_EFFECTS = ((1197, 5269), (1356, 5418))
HP_STEP_MS = 1000             # sem golpes, a curva de HP ganha um ponto por segundo (a regeneração aparece)
HP_FLOOR = 0.005              # chefe com modelo, vivo: a curva estimada não encosta no zero antes da morte
HP_FIT = (0.5, 1.5)           # quanto a regeneração do modelo pode ser ajustada para a curva fechar na morte
# faixas ligadas ao abrir (as outras aparecem desligadas na lista)
DEFAULT_ON = {dd.DARK_CLAW, dd.FLORESCER, 1402, dd.MAX_PAIN, dd.RAID}   # RAID: o Ataque Surpresa (o usuário pediu para ver)
# cores das faixas (o resto usa a paleta dos jogadores)
LANE_COLORS = {dd.DARK_CLAW: "#a78bfa", dd.FLORESCER: "#4ade80", 1402: "#f59e0b", dd.MAX_PAIN: "#ef4444",
               1142: "#22d3ee", dd.VENOM_IMPRESS: "#a3e635", dd.RAID: "#f9a8d4"}
EVENT_COLORS = {"boss": "#f97316", "reflect": "#ef4444", "claw": "#a78bfa", "strong": "#fbbf24", "elo": "#38bdf8",
                "res": "#4ade80", "lex": "#e879f9"}
# força de cada golpe no chefe pela fração do HP que ele tirou: abaixo de 0,5%, de 0,5% a 1%, acima de 1% e acima
# de 5% (o 0,5% é o mesmo limite dos golpes fortes). Cores do mais fraco ao mais forte: no tema escuro cinza,
# amarelo, laranja e vermelho; no claro (amarelo e laranja não se distinguem em texto no fundo claro) cinza e um
# vermelho cada vez mais escuro
STRENGTH_LIMITS = (dd.STRONG_HIT, 0.01, 0.05)
STRENGTH_COLORS = {"dark": ("#94a3b8", "#fde047", "#fb923c", "#f43f5e"),
                   "light": ("#64748b", "#ef4444", "#b91c1c", "#7f1d1d")}
LEX_END = {"replaced": _("não dobrou nada: outra Lex foi posta antes do próximo golpe"),
           "off": _("gasta sem golpe à vista (fora da tela)"), "left": _("não foi gasta")}
# áreas no chão: cor de cada skill, as que começam desligadas e o que apaga uma área (skills usadas numa célula)
AREA_COLORS = {285: "#fb923c", 286: "#38bdf8", 287: "#bef264", 288: "#94a3b8", 405: "#e2e8f0", 2465: "#f87171",
               2466: "#3b82f6", 2467: "#059669", 2468: "#d6a38f"}    # as mesmas do gráfico de dano creditado
AREA_OFF = {288}              # Proteger Terreno não muda o dano: fica na lista, desligado
CHANGE_COLORS = {"bossel": "#f472b6", "bosssize": "#22d3ee"}
# a Transformação Grand Pere da Carta Jitterbug (e as outras transformações de carta): a faixa de cada jogador e o
# anel em volta dos golpes dados transformado, na curva de HP
TRANSFORM_COLOR = "#2dd4bf"
FORM_JOIN_MS = 300            # Mudar Propriedade junto com a troca de forma: vale para a forma nova
SIZE_PT = {"S": _("pequeno"), "M": _("médio"), "L": _("grande")}
# skills do chefe na Linha do tempo (o usuário, 2026-11-25): o Ganbantein, que apaga as áreas do chão, tem a faixa
# própria ("Ganbantein talvez deveria sua própria linha"); a fúria do Betelgeuse e a Quebra Aleatória (NPC_RANDOMBREAK:
# quebra equipamento de quem o chefe está atacando) que quebrou alguma coisa ganham o nome escrito mesmo com a faixa
# cheia. A Quebra que não quebrou fica só na lista ("a quebra só deve aparece se de fato conseguir quebrar algum
# equipamento"); a Remover Equipamento Sombrio (NPC_STRIP_SHADOW) é skill comum da faixa, sem destaque ("A remoção
# sombria polui"), com o que tirou no detalhe. O status de sem equipamento sombrio (1330–1336) chega para todos à
# vista; o aviso de equipamento quebrado (0x02bb) não veio para um membro do grupo à vista (ebf.rrf, 2026-12-07): de
# outro jogador o que se vê é a peça sair do visual (0x01d7) no mesmo instante da Quebra.
GANBANTEIN, RANDOM_BREAK, STRIP_SHADOW = 483, 777, 778
GANB_COLOR = "#fb7185"
FURY_BOSSES = {20994}         # Betelgeuse: a sala anuncia quando ele sai da área selada (meter.FURY_KEY)
EFFECT_MS = 500               # o efeito chega junto com o uso da skill (no mesmo instante nos replays)
REVESTIR = (54, 55, 56, 57)   # Revestir Arma, Escudo, Armadura e Capacete (a proteção química): nada quebra
NO_SHADOW = range(1330, 1337)  # sem equipamento sombrio (um status por peça)
SHADOW_PIECE = {1330: "Arma", 1331: "Armadura", 1332: "Escudo", 1333: "Sapato", 1334: "Colar", 1335: "Brinco"}
SHADOW_ALL = 1336              # todas as peças de uma vez
SHADOW_GUARD = 1247           # Proteção Shadow: nada é tirado


# janela da troca de fase do Betelgeuse (o usuário, 2026-11-25: "Quanto tempo o time tem para dar dano depois o chefe
# atinge o limite de hp da fase?"). Ele tem um relógio de 2 s: lança Invencibilidade (685, alguém morto) ou
# "Invencibilidade (desativar)" (686) a cada 2,00–2,02 s, no mesmo compasso em todas as fases. A fase acaba na batida
# seguinte ao limite: em 37 de 46 trocas o último golpe com dano entrou até 0,3 s antes dela, e depois nada (a fase
# seguinte nasce 10,8 s depois). Como na batida anterior a fase não acabou, o limite foi passado dentro do último
# ciclo. Os limites são do usuário: 90% da vida na fase 1 ("perdeu os 10%") e 60% na fase 2 ("o phase da fase 2
# para 3 seja em 60%"); nas gravações, 35 de 40 fases 1 e 14 de 19 fases 2 passaram do limite dentro do último
# ciclo (ou nasceram abaixo dele), e as outras têm a vida estimada. Dano até a batida conta, e pode até matar
# (betel-24-11: o Chute Meia-Lua 0,7 s depois do Firmamento).
CLOCK_SKILLS = (685, 686)
CLOCK_MS = 2010               # período do relógio quando a luta não dá para medir (2,00–2,02 s nos replays)
PHASE_LIMITS = {1: 0.90, 2: 0.60}   # vida que encerra a fase: 90% na 1 (perdeu 10%) e 60% na 2 (o usuário)
WINDOW_COLOR = "#bfdbfe"      # azul bem claro (o usuário: "Tente um azul claro, branco ou algo próximo")
DEATH_COLOR = "#f87171"
BLESS_COLOR = "#fcd34d"       # Bênção da Natureza (Animista), no membro do grupo que a recebeu
# conjurações interrompidas: a parada (0x01b9) contra a conjuração que corria e o golpe que quem conjurava levou
CAST_STOP_SLACK = 300         # a parada chega até isto depois do fim previsto da conjuração
CAST_HIT_MS = 1500            # o golpe que interrompe: até 1,5 s antes da parada (e até 50 ms depois dela)
CAST_MID_MS = 100             # parada a mais que isto do fim: a conjuração parou no meio


def clock(c, aids):
    """(batidas vistas do relógio de 2 s do chefe, período em ms) ou None sem batidas suficientes."""
    beats = sorted({u[0] for u in c.uses if u[4] in CLOCK_SKILLS and u[2] in aids})
    gaps = sorted(b - a for a, b in zip(beats, beats[1:]) if 1900 <= b - a <= 2100)
    if len(beats) < 2:
        return None
    return beats, gaps[len(gaps) // 2] if gaps else CLOCK_MS


def next_beat(beats, period, t):
    """A primeira batida em t ou depois: a vista, ou a conta a partir da vista mais próxima antes de t."""
    seen = [b for b in beats if t <= b < t + period + 100]
    if seen:
        return seen[0]
    prev = [b for b in beats if b < t]
    base = prev[-1] if prev else beats[0]
    if base > t:                                   # t antes da primeira batida vista: volta de período em período
        while base - period >= t:
            base -= period
        return base
    k = -(-(t - base) // period)
    return base + k * period


def phase_windows(c, x, hp_points=None):
    """Janela da troca de fase em cada fase que acabou trocando (ou com o chefe morto dentro dela): [dict(start, end,
    at, hp, n, name, how, limit, kill, died, aid)]. end = a batida do relógio (a conferência do servidor) que encerrou
    a fase; start = a batida anterior: a faixa é o ciclo inteiro, sempre do mesmo tamanho. at = quando a vida do chefe
    (a curva de HP da aba, `hp_points`; sem ela, o dano somado) ficou abaixo do limite da fase (how "limite": 90% na
    fase 1, 60% na fase 2) ou quando a fase nasceu já abaixo dele (how "nasceu": a fase 2 que acaba na primeira
    batida), com a vida nesse momento em hp; None quando o limite não dá para achar no ciclo (how "ciclo")."""
    aids = {p["aid"] for p in x.phases}
    ck = clock(c, aids)
    if ck is None:
        return []
    beats, period = ck
    fight = sorted((h.t, h.dmg) for h in x.hits if h.dmg > 0)
    times = [t for t, _v in hp_points] if hp_points else []

    def hp_at(t):
        """A vida do chefe (fração) em t: a curva da aba, ou 1 - o dano somado sobre a vida máxima."""
        if times:
            return hp_points[max(0, bisect.bisect_right(times, t) - 1)][1]
        if x.hp:
            return max(0.0, 1.0 - sum(dmg for t2, dmg in fight if t2 <= t) / float(x.hp))
        return None

    out = []
    for i, p in enumerate(x.phases):
        hits = [h.t for h in x.hits if h.dst_raw == p["aid"] and h.dmg > 0]
        if not hits:
            continue
        last = max(hits)
        died = c.deaths.get(p["aid"])
        kill = died is not None and 0 <= died - last < 2000
        if i + 1 == len(x.phases) and not (kill and p["n"] < 3):
            continue                       # a última fase: morreu de vez, ou a luta acabou sem troca
        end = next_beat(beats, period, last)
        cycle = end - period
        start, how = cycle, "ciclo"
        if p["appear"] > cycle:
            start, how = p["appear"], "nasceu"
        lim = PHASE_LIMITS.get(p["n"])
        cross = None
        if lim is not None and hp_points:
            cross = next((t for t, v in hp_points if t >= p["appear"] - 1000 and v < lim), None)
        elif lim is not None and x.hp:
            acc = 0
            for t, dmg in fight:
                acc += dmg
                if acc >= (1.0 - lim) * x.hp:
                    cross = t
                    break
        if cross is not None and start < cross <= end:
            start, how = cross, "limite"
        if kill and start >= last:
            continue                       # o golpe que passou do limite foi o que matou: não houve janela
        # a faixa é o ciclo inteiro que terminou na conferência do servidor, sempre do mesmo tamanho, com os golpes
        # fortes em qualquer ponto dela (o usuário, 2026-11-26: "Vamos testar mover a janela de dano para o momento da
        # conferência do servidor"; antes, a faixa ia do limite até a conferência e tinha de 0 a 2 s)
        out.append(dict(start=cycle, end=end, at=start if how != "ciclo" else None, n=p["n"], how=how, limit=lim,
                        kill=kill, died=died if kill else None, name=_("Fase %d") % p["n"], aid=p["aid"],
                        hp=hp_at(start) if how != "ciclo" else None))
    return out


def broken_parts(c, aid, t):
    """As peças de `aid` que quebraram perto de t: as do aviso do jogo (0x02bb) e as que saíram do visual dele no
    mesmo instante (arma, escudo e chapéus: o que se vê de outro jogador, para quem o aviso não veio no ebf.rrf)."""
    bits = 0
    for t2, a, pos in getattr(c, "broken", ()):
        if a == aid and abs(t2 - t) <= EFFECT_MS:
            bits |= pos
    for t2, a, bit in getattr(c, "look_lost", ()):
        if a == aid and abs(t2 - t) <= EFFECT_MS:
            bits |= bit
    return [_(label) for bit, label in meter.EQUIP_SLOTS if bits & bit]


def _has(c, aid, ids, t):
    return any(ef in ids and s <= t <= e for _a, ef, s, e in c.statuses(aid))


def boss_effect(c, u, tgt):
    """O que a Quebra Aleatória ou a Remover Equipamento Sombrio fez no alvo: (pegou?, texto do detalhe)."""
    if u[4] == RANDOM_BREAK:
        parts = broken_parts(c, tgt, u[0])
        if parts:
            return True, _("quebrou: %s") % ", ".join(parts)
        if _has(c, tgt, REVESTIR, u[0]):
            return False, _("nada quebrou (com Revestir)")
        # de outro jogador só se vê o que muda o visual (arma, escudo, chapéus): a armadura pode ter quebrado
        return False, _("nada quebrou") if tgt == c.me else _("nada quebrou à vista")
    # a duração que o jogo mandou (15 s nos replays): o trecho visto acaba antes se o alvo morre
    got = [(ef, c.status_len.get((tgt, ef, s)) or (e - s)) for _a, ef, s, e in c.statuses(tgt)
           if ef in NO_SHADOW and abs(s - u[0]) <= EFFECT_MS]
    if got:
        secs = dd._secs(max(ln for _ef, ln in got))
        pieces = sorted({ef for ef, _ln in got if ef in SHADOW_PIECE})
        if any(ef == SHADOW_ALL for ef, _ln in got) or len(pieces) == len(SHADOW_PIECE):
            return True, _("tirou todo o equipamento sombrio por %s") % secs
        if not pieces:
            return True, _("tirou equipamento sombrio por %s") % secs
        return True, _("tirou equipamento sombrio (%s) por %s") % (", ".join(_(SHADOW_PIECE[ef]) for ef in pieces), secs)
    return False, (_("nada tirou (com Proteção Shadow)") if _has(c, tgt, (SHADOW_GUARD,), u[0])
                   else _("nada tirou"))


def cast_breaks(c, t0, t1):
    """Conjurações que pararam sem a skill sair em [t0, t1]: [dict(t, who, src, skill, dst, start, ms, hit)], com
    hit = o golpe que interrompeu (um meter.Hit) ou None (parou sem ataque à vista: quem conjurava cancelou ou perdeu
    o alvo). Medido em 60 replays (2026-12-05): o golpe que interrompe chega junto com a parada (monstros: 44 de 47
    entre 0 e 20 ms; jogadores: até 100 ms, ou 0,3 a 1,5 s antes quando o dano só entra no fim do movimento de quem
    bate; no mesmo teste 3 s antes, ao acaso, quase nenhum golpe). Nas conjurações muito curtas o servidor manda a
    parada no fim de várias, com a skill saindo ou não: essas só entram com um golpe no instante da parada."""
    stops = [(t, who) for t, who in c.cast_stops if t0 <= t <= t1]
    if not stops:
        return []
    whos = {w for _t, w in stops}
    casts = collections.defaultdict(list)          # quem -> conjurações dele, na ordem
    for u in c.casts:
        if u[2] in whos:
            casts[u[2]].append(u)
    lo, hi = t0 - 60000, t1 + 1000
    taken = collections.defaultdict(list)          # quem -> golpes com dano que levou
    done = collections.defaultdict(list)           # quem -> (instante, skill) do que saiu de fato
    for h in c.hits:
        if h.t < lo or h.t > hi:
            continue
        if h.dst_raw in whos and not h.miss and h.dmg > 0:
            taken[h.dst_raw].append(h)
        if h.raw in whos and h.skill:
            done[h.raw].append((h.t, h.skill))
    for u in c.uses:
        if u[2] in whos and lo <= u[0] <= hi:
            done[u[2]].append((u[0], u[4]))
    out = []
    for t, who in stops:
        mine = casts.get(who, ())
        k = bisect.bisect_right([u[0] for u in mine], t) - 1
        if k < 0 or t > mine[k][0] + mine[k][5] + CAST_STOP_SLACK:
            continue                               # parada sem conjuração conhecida: nada a dizer
        u = mine[k]
        start, skill, ms = u[0], u[4], u[5]
        until = t + CAST_STOP_SLACK
        if k + 1 < len(mine):
            until = min(until, mine[k + 1][0] - 1)  # o que sai depois da conjuração seguinte é dela
        if any(s == skill and start <= ut <= until for ut, s in done.get(who, ())):
            continue                               # a skill saiu: a parada só fechou a barra
        hit = None
        for h in reversed(taken.get(who, ())):
            if h.t <= t + 50:
                hit = h if h.t >= t - CAST_HIT_MS else None
                break
        mid = start + ms - t > CAST_MID_MS
        if hit is not None and not mid and t - hit.t > CAST_MID_MS:
            hit = None
        if hit is None and not mid:
            continue
        out.append(dict(t=t, who=who, src=u[1], skill=skill, dst=u[3], start=start, ms=ms, hit=hit))
    return out


def strength(pct):
    """Faixa de força de um golpe que tirou `pct` (fração) do HP do chefe: 0 (abaixo de 0,5%), 1 (de 0,5% a 1%),
    2 (acima de 1%) ou 3 (acima de 5%)."""
    lo, mid, hi = STRENGTH_LIMITS
    return 0 if pct < lo else 1 if pct <= mid else 2 if pct <= hi else 3


def of_hp(pct):
    """"2,41% do HP": a fração do HP do chefe que um golpe tirou, no detalhe do golpe."""
    return _("%s do HP") % dec("%.2f%%" % (pct * 100))


def fights(c, rng=None):
    """[(rótulo, chave)] das lutas contra chefe, MVPs primeiro."""
    return [(dd.fight_label(c, f), f["key"]) for f in dd.boss_fights(c, rng)]


def _lane(key, name, kind, color, on, items):
    return dict(key=key, name=name, kind=kind, color=color, on=on, items=items)


def boss_change_lanes(c, x, t0, t1):
    """Faixas "Propriedade" e "Tamanho" do chefe, só nas lutas em que ele troca: um trecho por valor, a começar
    pelo que ele tinha antes da primeira troca. A propriedade muda com Mudar Propriedade e volta à da forma quando
    ele troca de forma ou de fase (é outro monstro); o tamanho é o de cada forma."""
    def element_of(job):
        m = dd.BOSS_ELEMENTS.get(job)
        if m is None:
            row = dd.MOB_DB.get(str(job))
            m = (row["e"], row["l"]) if row else None
        return "%s %d" % (an.element_name(m[0]), m[1]) if m else _("original")

    steps = []                                  # (t, ordem, propriedade ou None, tamanho ou None)
    for p in x.phases:
        e = c.entities.get(p["aid"])
        job = e.job if e is not None else 0
        steps.append((t0 if p is x.phases[0] else p["appear"], 0, element_of(job), SIZE_PT.get(meter.MOB_SIZE.get(job))))
    forms = []
    for aid in x.boss_aids:
        for t, cls in c.sprite_log.get(aid, ()):
            if t0 <= t <= t1:
                steps.append((t, 1, element_of(cls), SIZE_PT.get(meter.MOB_SIZE.get(cls))))
                forms.append(t)
    changed = False
    for b in c.boss_alerts.values():
        if b.get("element") and b.get("aid") in x.boss_aids and t0 <= b["t"] <= t1:
            # o Aquila troca de propriedade no instante em que volta da sobrecarga: a troca vale na forma nova
            near = [t for t in forms if abs(t - b["t"]) <= FORM_JOIN_MS]
            steps.append((max(near) if near else b["t"], 2, an.element_name(b["element"]), None))
            changed = True
    steps.sort(key=lambda s: s[:2])
    lanes = []
    for key, name, col, wanted in (("bossel", _("Propriedade"), 2, changed), ("bosssize", _("Tamanho"), 3, True)):
        spans, cur, since = [], None, t0
        for st in steps:
            if st[col] is None or st[col] == cur:
                continue
            if cur is not None and st[0] > since:
                spans.append((since, st[0], cur))
            cur, since = st[col], max(t0, st[0])
            if spans and spans[-1][2] == cur:   # voltou ao mesmo valor no mesmo instante: o trecho continua
                since = spans.pop()[0]
        if cur is not None and t1 > since:
            spans.append((since, t1, cur))
        if wanted and len(spans) > 1:           # só quando houve troca de verdade
            lanes.append(_lane(key, name, "span", CHANGE_COLORS[key], True, spans))
    return lanes


def build(c, key, rng=None):
    """Tudo o que a aba precisa da luta contra `key` (chave do chefe, como no Dedo Duro)."""
    if not any(h.out and h.dst == key and an._in(rng, h.t) for h in c.hits):
        return None
    x = dd.Ctx(c, key, rng)
    t0, t1 = x.start - PAD_MS, x.end + PAD_MS
    players = x.party + [a for a in x.others if a not in x.party]
    pset = set(players) | {c.me}

    # golpes no chefe (curvas por jogador e HP) e dano recebido pelos jogadores
    out = [(h.t, h.src, h.dmg) for h in x.hits]
    taken = [(h.t, h.dst, h.dmg) for h in c.hits if not h.out and t0 <= h.t <= t1 and h.dst in pset]
    # HP estimado: começa cheio, perde o dano visto e regenera até encher. Sem modelo, `regen` é a fração do HP por
    # segundo (Betelgeuse); com modelo (an.BOSS_MODEL: o Aquila, medido pelo Sentido), é o fator do modelo para a
    # dificuldade (1 = o medido), e a regeneração cresce na sobrecarga
    e = c.entities.get(key)
    mob = e.job if e is not None else 0
    model = an.BOSS_MODEL.get(mob) if x.hp_table else None
    regen = (an.boss_scale(model, mob, x.hp) if model else an.BOSS_REGEN.get(mob, 0)) if x.hp_table else 0
    wins = an.overload_windows(c, x.boss_aids, model, 0, x.end) if model else None

    steps = sorted([(t, d, 0.0) for t, _a, d in out] + [(x.end, 0, 0.0)])
    stop = x.end if x.killed else x.end + PAD_MS
    # chefe que cura parte de cada golpe pouco depois (an.BOSS_HEAL: Amdarais): a cura entra como dano negativo
    heal = an.BOSS_HEAL.get(mob) if x.hp_table else None
    if heal:
        steps = sorted(steps + [(t + heal["delay_ms"], -heal["frac"] * d, 0.0) for t, _a, d in out
                                if t + heal["delay_ms"] <= stop])
    # curas que o pacote mostrou no chefe (Curar com o valor curado: a Juncea se cura até o cheio)
    steps = sorted(steps + [(t, -v, 0.0) for t, v in an.mob_heals(c, x.boss_aids, x.start, stop)])
    # vida atual mandada pelo servidor (os adversários da arena noturna a mandam quando se movem): cada leitura acerta a
    # curva no valor de verdade, com as curas que o dano sozinho não mostra (o Bruto se cura 2,5% de cada vez)
    reads = [(t, None, hp / float(x.hp)) for a in x.boss_aids for t, hp in getattr(c, "hp_seen", {}).get(a, ())
             if x.hp and t0 <= t <= t1]
    # Sentido usado por alguém do grupo: o HP que o servidor mandou acerta a curva naquele instante
    sense_all = an.sense_reads(c, key)
    sense = [(t, hp) for t, hp in sense_all if t0 <= t <= t1]
    sense_steps = [(t, None, min(1.0, hp / float(x.hp))) for t, hp in sense if x.hp]
    if reads:
        steps = sorted(steps + reads, key=lambda s: s[0])
    # gravação começada com a luta em andamento: a última leitura do Sentido antes do 1º golpe diz de onde a curva
    # parte (com a regeneração até ali), e não do cheio
    midway = an.caught_midway(c, key)
    before = [(t, hp) for t, hp in sense_all if t <= x.start] if x.hp and midway else []
    # o relógio da regeneração do chefe com modelo é o nascimento dele: visto nascer, contam os tiques de verdade (e a
    # curva ganha um ponto por tique, sem degraus)
    born = getattr(c, "_born", {}).get(key) if model and not midway else None
    step_ms = model["tick_ms"] if born is not None else HP_STEP_MS

    def curve(rate, floor=0.0, st=None):
        """(pontos da curva, valor sem piso depois do último golpe) com a regeneração `rate` (fração do HP por
        segundo, ou o fator do modelo)."""
        st = steps if st is None else st
        def gained(a, b):                  # regeneração entre a e b
            if model:
                return rate * an.model_gain(model, wins, a, b, born)
            return rate * (b - a) / 1000.0
        frac = 1.0
        if before:
            frac = min(1.0, before[-1][1] / float(x.hp) + gained(before[-1][0], x.start))
        pts, last, raw = [(x.start, frac)], x.start, frac
        for t, d, lost in st:
            while rate and frac < 1.0:
                # sem golpes, um ponto por segundo; com o relógio do chefe, um ponto logo depois de cada tique
                nxt = last + step_ms if born is None else born + ((last - born) // step_ms + 1) * step_ms
                if nxt >= t:
                    break
                frac = min(1.0, frac + gained(last, nxt))
                last = nxt
                pts.append((last, frac))
            if d is None:                  # leitura do servidor: vale o valor dele
                raw = frac = min(1.0, lost)
            elif x.hp:
                raw = min(1.0, min(1.0, frac + gained(last, t)) - d / x.hp - lost)   # a cura não passa do cheio
                frac = max(floor, raw)
            last = t
            pts.append((t, frac))
        return pts, raw

    fitted = None
    # ele morreu no último golpe: se o modelo já fecha ali (a vida acaba dentro do último golpe), fica o modelo; senão
    # a regeneração desta luta é a que faz a curva fechar no meio do último golpe (dentro de HP_FIT)
    if model and regen and x.killed and x.hp and out and not midway and \
            not -out[-1][2] / x.hp <= curve(regen, -1e9)[1] <= 0.0:
        target = -0.5 * out[-1][2] / x.hp
        lo, hi = HP_FIT[0] * regen, HP_FIT[1] * regen
        for _i in range(30):
            mid = (lo + hi) / 2.0
            if curve(mid, -1e9)[1] < target:       # sem piso: o valor do fim só sobe com a regeneração
                lo = mid
            else:
                hi = mid
        fitted = (lo + hi) / 2.0
    # Sentido com o chefe já ferido: a regeneração desta luta é a que leva a curva até o HP lido (sem salto ali). O
    # chefe com modelo medido (Aquila) fica com o modelo: as leituras só acertam a curva onde caem
    hurt = next(((t, v) for t, _d, v in sense_steps if v < 1.0 and t > x.start), None)
    if hurt is not None and fitted is None and not model and not an.caught_midway(c, key):
        base = [s for s in steps if s[0] <= hurt[0]] + [(hurt[0], 0, 0.0)]
        lo, hi = 0.0, max(5 * regen, 0.01)
        if curve(lo, -1e9, base)[1] <= hurt[1]:
            for _i in range(30):
                mid = (lo + hi) / 2.0
                if curve(mid, -1e9, base)[1] < hurt[1]:
                    lo = mid
                else:
                    hi = mid
            fitted = (lo + hi) / 2.0
        else:
            fitted = 0.0                   # houve dano que o replay não mostrou: a leitura acerta a curva ali
    if sense_steps:
        steps = sorted(steps + sense_steps, key=lambda s: s[0])
    hp = curve(fitted if fitted is not None else regen, HP_FLOOR if model else 0.0)[0]
    if x.killed:
        hp.append((x.end, 0.0))

    windows = phase_windows(c, x, hp)
    # o chefe de cada fase só some na batida que encerra a fase: os status que o medidor fechou no último evento dele,
    # sem o "acabou" do servidor, vão até essa batida (o usuário, 2026-11-26: "Os debuffs não estão durante até o fim
    # da janela de dano"; no betelwipeeee a Garra, o Pólen e o Cometa acabavam às 03:38,2, na Quebra Aleatória, e a
    # fase só acabou na batida das 03:38,6)
    cut = {w["aid"]: w["end"] for w in windows if not w["kill"]}
    closed = getattr(c, "_died_with", {})

    def st_end(a, ef, s, e):
        end = cut.get(a)
        if end is None or closed.get((a, ef)) != s or not end - 2 * CLOCK_MS <= e < end:
            return e
        ln = c.status_len.get((a, ef, s))
        return max(e, min(end, s + ln)) if ln else end

    lanes = []
    # status no chefe: as regras do Dedo Duro + a Dor Máxima
    rules = [dd.Rule([dd.MAX_PAIN])] + dd.BOSS_DEBUFFS
    for i, rule in enumerate(rules):
        raw = [(s, st_end(a, ef, s, e)) for a in x.boss_aids for ef, s, e in x.st.get(a, ()) if ef in rule.ids]
        spans = [(max(s, t0), min(e, t1)) for s, e in dd._merge(raw) if e >= t0 and s <= t1]
        if spans:
            color = LANE_COLORS.get(rule.first, an_palette(i))
            lanes.append(_lane("st%d" % rule.first, rule.name, "span", color, rule.first in DEFAULT_ON, spans))
    # Alívio do chefe: um trecho por nível, com a redução de dano (as Almas vivas sobem o nível)
    relief = sorted((max(s, t0), min(st_end(a, ef, s, e), t1), "-%d%%" % c.status_val.get((a, RELIEVE, s), 0))
                    for a, ef, s, e in c.statuses() if a in x.boss_aids and ef == RELIEVE and e >= t0 and s <= t1)
    # o Ataque Surpresa que veio do golpe (x.raid: o servidor não manda o status): o trecho diz o +15%, e a lista diz
    # quem acertou (cada acerto renova os 10 s)
    raid_events = []
    lane = next((l for l in lanes if l["key"] == "st%d" % dd.RAID), None) if x.raid else None
    if lane is not None:
        raid_name = lane["name"]
        lane["items"] = [(s, e, "+%d%%" % dd.RAID_BOSS_PCT) for s, e in lane["items"]]
        lane["own_events"] = True
        raid_hits = sorted((h.t, h.src) for h in x.hits if h.skill == dd.RAID_SKILL and h.dmg > 0 and h.dst_raw in x.raid)
        for s, e in dd._merge([sp for v in x.raid.values() for sp in v]):
            for k, (t, a) in enumerate(h for h in raid_hits if s <= h[0] <= e):
                if t0 <= t <= t1:
                    raid_events.append(dict(
                        t=t, kind="status", lane=lane["key"], aid=a, who=c.name_of(a), value=None,
                        what=(_("No chefe: %s começou") if k == 0 else _("No chefe: %s renovado")) % raid_name,
                        detail=_("+%d%% de dano recebido por %s, pelo golpe que acertou (o jogo não manda esse "
                                 "status)") % (dd.RAID_BOSS_PCT, dd._secs(dd.RAID_MS))))
            if t0 <= e <= t1 and e < c.now:
                raid_events.append(dict(t=e, kind="status", lane=lane["key"], aid=None, who="", value=None,
                                        what=_("No chefe: %s acabou") % raid_name,
                                        detail=_("durou %s") % dd._secs(e - s)))
    if relief:
        lanes.insert(0, _lane("st%d" % RELIEVE, _("Alívio (redução de dano)"), "span", "#94a3b8", True, relief))
    # propriedade e tamanho do chefe, nas lutas em que ele troca: logo abaixo do Alívio
    lanes[1 if relief else 0:1 if relief else 0] = boss_change_lanes(c, x, t0, t1)
    # áreas no chão (Vulcão, Insígnias, Proteger Terreno, Prisão de Teia): uma faixa por skill, com os trechos em
    # que havia alguma no chão; cada começo e fim vai para a lista de eventos com quem pôs e o que a apagou
    area_spans, area_events = collections.defaultdict(list), []
    area_cuts = collections.defaultdict(list)       # skill -> [(fim, por quê)] das áreas que um monstro apagou
    for a in c.areas:
        name = meter.skill_name(a["skill"])
        for s, e in c.area_spans(a):
            if e < t0 or s > t1:
                continue
            area_spans[a["skill"]].append((max(s, t0), min(e, t1)))
            who = c.resolve(a["src"])
            base = dict(kind="area", lane="ar%d" % a["skill"], aid=who, who=c.name_of(who), value=None)
            if s >= t0 and s > 0:                  # em t = 0 ela veio na foto do começo: não começou ali
                area_events.append(dict(base, t=s, what=_("No chão: %s começou") % name,
                                        detail=_("nível %d") % a["level"]))
            if e <= t1 and e < c.now:
                cause = an.area_end_cause(c, a, e)
                # a que veio na foto do começo (t = 0) já estava no chão antes: a conta e - s seria só o pedaço gravado
                lasted = (_("já estava no chão quando a gravação começou") if s <= 0
                          else _("durou %s") % dd._secs(e - s))
                area_events.append(dict(base, t=e, what=_("No chão: %s acabou") % name,
                                        detail=lasted + (" · " + cause if cause else "")))
                u = an.area_eraser(c, a, e) if cause else None
                if u is not None and not c.is_friendly(u[2]):
                    area_cuts[a["skill"]].append((e, cause))    # o ✕ no fim do trecho, na faixa da área
            # o monstro que apagou só um pedaço (o Ganbantein leva as células até 4 de onde cai): o ✕ no meio do
            # trecho, e o resto segue no chão (o usuário, 2026-11-30: "O ganbantein queimou ou não o vulcão?")
            for tc, n, total, u in an.area_bites(c, a, s, e):
                if t0 <= tc <= t1:
                    why = an.area_bite_text(c, u)
                    area_cuts[a["skill"]].append((tc, _("perdeu %d de %d células") % (n, total) + " · " + why))
                    area_events.append(dict(base, t=tc, what=_("No chão: %s perdeu %d de %d células") % (name, n, total),
                                            detail=why))
    for skill, spans in sorted(area_spans.items()):
        lane = _lane("ar%d" % skill, meter.skill_name(skill), "span", AREA_COLORS.get(skill, "#94a3b8"),
                     skill not in AREA_OFF, [tuple(sp) for sp in dd._merge(spans)])
        lane["area"] = True
        lane["cuts"] = sorted(area_cuts.get(skill, []))
        lanes.append(lane)
    # Redenção (Devotion): uma faixa por Guardião Real com quantos ele protegia (até 5); cada vínculo vai para a lista
    dev_events, dev_name = [], meter.skill_name(dd.DEVOTION_SKILL)
    for rg, targets in sorted(c.devotion_links(t0, t1).items() if hasattr(c, "devotion_links") else []):
        lane_key = "dv%d" % rg
        for a, spans in targets.items():
            for s, e in spans:
                base = dict(kind="devotion", lane=lane_key, aid=a, who=c.name_of(a), value=None)
                dev_events.append(dict(base, t=s, what=_("%s: protegido por %s") % (dev_name, c.name_of(rg)), detail=""))
                if e < min(t1, c.now):
                    dev_events.append(dict(base, t=e, what=_("%s: saiu") % dev_name,
                                           detail=devotion_end(c, rg, a, e) + " · " + _("durou %s") % dd._secs(e - s)))
        # cada trecho com quantos e quem ele protegia: o mouse em cima da faixa mostra os nomes
        items = [(s, e, "%d/%d" % (len(who), meter.DEVOTION_MAX),
                  _("Protegidos: %s") % ", ".join(sorted((c.name_of(a) for a in who), key=str.lower)))
                 for s, e, who in devotion_spans(targets, t1)]
        if items:
            lane = _lane(lane_key, _("%s de %s") % (dev_name, c.name_of(rg)), "span", "#60a5fa", True, items)
            lane.update(own_events=True, player=True)
            lanes.append(lane)
    # a Transformação Grand Pere da Carta Jitterbug (o "piano") e as outras transformações de carta de cada jogador:
    # uma faixa por jogador, com o começo e o fim na lista de eventos; os golpes dados transformado ganham a marca
    tf = {}
    for a, spans in c.transform_spans().items():
        spans = [sp for sp in spans if sp[1] >= t0 and sp[0] <= t1]
        if a in pset and spans:
            tf[a] = spans
    tf_starts = {a: [s for s, _e, _m in spans] for a, spans in tf.items()}
    tf_events = []
    for a in ([c.me] if c.me in tf else []) + [p for p in players if p in tf and p != c.me]:
        spans = tf[a]
        mobs = {m for _s, _e, m in spans}
        # o nome curto, como o usuário pediu: um monstro só (o normal) dá "Grand Pere"; de outro jogador, "Grand Pere
        # de Aria"; mais de um monstro: "Transformação", com o monstro em cada trecho
        one = len(mobs) == 1
        items = [(max(s, t0), min(e, t1)) + (() if one else ("(%s)" % (meter.transform_mob_name(m) or "?"),))
                 for s, e, m in spans]
        what = (meter.transform_mob_name(next(iter(mobs))) if one else None) or _("Transformação")
        name = what if a == c.me else _("%s de %s") % (what, c.name_of(a))
        lane = _lane("tf%d" % a, name, "span", TRANSFORM_COLOR, True, items)
        lane.update(own_events=True, player=True)
        lanes.append(lane)
        for s, e, m in spans:
            base = dict(kind="transform", lane=lane["key"], aid=a, who=c.name_of(a), value=None)
            if s >= t0:
                tf_events.append(dict(base, t=s, what=_("Transformação começou"),
                                      detail=meter.transform_mob_name(m) or ""))
            if e <= t1 and e < c.now:        # acabou (no tempo ou numa morte): sem dizer que "morreu"
                tf_events.append(dict(base, t=e, what=_("Transformação acabou"), detail=_("durou %s") % dd._secs(e - s)))

    # Bênção da Natureza do Animista: 10 s de P.ATQ e S.ATQM no membro do grupo que a recebeu (depois, 1 min sem
    # poder receber de novo); uma faixa com um trecho por bênção e o nome de quem recebeu
    bless_name = meter.skill_name(dd.BLESSING_SKILL)
    bless, bless_events = [], []
    seen_bless = [(a, s, e) for a, ef, s, e in c.statuses() if ef == dd.BLESSING and a in pset]
    blessed = []                       # (quem recebeu, início, fim, quem deu, saiu do uso?)
    for a, s, e in seen_bless:
        giver = next((u[2] for u in c.uses if u[4] == dd.BLESSING_SKILL and u[3] == a and -2000 <= s - u[0] <= 1000),
                     None)
        blessed.append((a, s, e, giver, False))
    # o status da Bênção de outro jogador não chega a quem grava (o Animista que lançou só vê o uso, no
    # RagnarokReplay_0222): os 10 s saem do uso, até a morte de quem recebeu
    for u in c.uses:
        if u[4] != dd.BLESSING_SKILL or u[3] not in pset:
            continue
        if any(a == u[3] and -2000 <= s - u[0] <= 1000 for a, s, _e in seen_bless):
            continue
        end = u[0] + dd.BLESSING_MS
        died = next((t for t, a2 in c.death_log if a2 == u[3] and u[0] < t < end), None)
        blessed.append((u[3], u[0], died if died is not None else end, u[2], True))
    for a, s, e, giver, inferred in sorted(blessed, key=lambda r: r[1]):
        if e < t0 or s > t1:
            continue
        bless.append((max(s, t0), min(e, t1), c.name_of(a)))
        base = dict(kind="bless", lane="bless", aid=a, who=c.name_of(a), value=None, target=giver)
        if s >= t0:
            detail = _("de %s") % c.name_of(giver) if giver is not None else ""
            if inferred:
                detail += (" · " if detail else "") + _("pelo uso: o jogo não manda esse status de outro jogador")
            bless_events.append(dict(base, t=s, what=_("%s começou") % bless_name, detail=detail))
        if e <= t1 and e < c.now:
            bless_events.append(dict(base, t=e, what=_("%s acabou") % bless_name, detail=_("durou %s") % dd._secs(e - s)))
    if bless:
        lane = _lane("bless", bless_name, "span", BLESS_COLOR, True, sorted(bless))
        lane.update(own_events=True, player=True)
        lanes.append(lane)

    def tf_at(h):
        """O monstro da transformação de quem deu o golpe `h` naquele instante (o Grand Pere), ou None. Só os golpes
        do próprio jogador: o de uma invocação dele não leva o bônus."""
        if h.raw != h.src:
            return None
        spans = tf.get(h.raw)
        if not spans:
            return None
        i = bisect.bisect_right(tf_starts[h.raw], h.t) - 1
        return spans[i][2] if i >= 0 and spans[i][0] <= h.t <= spans[i][1] else None

    events = []

    def ev(t, kind, lane, aid, what, detail="", value=None):
        who = c.name_of(aid) if aid is not None else (_("chefe") if kind in ("boss", "reflect") else "")
        events.append(dict(t=t, kind=kind, lane=lane, aid=aid, who=who, what=what, detail=detail, value=value))

    # mortes e ressurreições dos jogadores
    for d in an.deaths(c, (t0, t1)):
        if d["aid"] not in pset:
            continue
        ev(d["t"], "death", "deaths", d["aid"], _("morreu"), death_cause(d))
    for t, a in c.res_log:
        if t0 <= t <= t1 and a in pset:
            ev(t, "res", "deaths", a, _("ressuscitou"))
    # skills que o chefe usou (o dano que a Dor Máxima devolve fica nos pontos de reflexo)
    seen = set()
    for u in c.uses:
        if t0 <= u[0] <= t1 and (u[1] in x.boss_aids or u[1] == key) and u[4] != 717:
            k = (u[0] // 300, u[4])
            if k not in seen:
                seen.add(k)
                # skill jogada numa célula (Ganbantein, Chuva de Meteoros): em cima de quem caiu; numa pessoa: em quem
                on = an.ground_use_on(c, u, pset) if u[3] == 0 else []
                tgt = on[0] if on else (u[3] if u[3] and u[3] not in x.boss_aids and u[3] != key else None)
                detail = (_("em cima de %s") % ", ".join(c.name_of(a) for a in on) if on
                          else _("em %s") % c.name_of(tgt) if tgt is not None else "")
                prio = False
                if u[4] in (RANDOM_BREAK, STRIP_SHADOW) and tgt is not None:
                    hit, what = boss_effect(c, u, tgt)
                    if u[4] == RANDOM_BREAK and not hit:
                        continue              # não quebrou: só na lista das skills dos monstros, com o porquê
                    detail += " · " + what
                    prio = u[4] == RANDOM_BREAK
                ev(u[0], "boss", "ganb" if u[4] == GANBANTEIN else "boss", None, meter.skill_name(u[4]), detail)
                if tgt is not None:
                    events[-1]["target"] = tgt
                if prio:
                    events[-1]["prio"] = True
    # fúria do Betelgeuse: a sala avisa quando ele sai de cima da área selada
    boss_ent = c.entities.get(key)
    if boss_ent is not None and boss_ent.job in FURY_BOSSES:
        for t in getattr(c, "boss_fury", ()):
            if t0 <= t <= t1:
                ev(t, "boss", "boss", None, _("Fúria"),
                   _("saiu de cima da área selada e liberou todo o poder por um breve período"))
                events[-1]["prio"] = True
    # dano devolvido pela Dor Máxima: um ponto por onda, com o total e quantos jogadores levaram
    back = sorted((h for h in c.hits if not h.out and h.src == key and h.skill in dd.REFLECT_SKILLS
                   and t0 <= h.t <= t1), key=lambda h: h.t)
    wave = []
    for h in back + [None]:
        if wave and (h is None or h.t - wave[-1].t > REFLECT_JOIN_MS):
            total = sum(w.dmg for w in wave)
            if total > 0:
                ev(wave[0].t, "reflect", "reflect", None, _("Dor Máxima devolveu %s") % an._full(total),
                   _("%d jogadores atingidos, maior: %s") % (len({w.dst for w in wave}), an._full(max(w.dmg for w in wave))),
                   value=total)
            wave = []
        if h is not None:
            wave.append(h)
    # Garra Sombria de cada Executor
    for a in players:
        if dd.JOB_SKILLS.get(dd.job_id(c, a), set()) & dd.DARK_CLAW_SKILLS:
            for t, _cd in dd.claw_casts(x, a):
                if t0 <= t <= t1:
                    ev(t, "claw", "claw", a, _("usou %s") % meter.skill_name(5001))
    # Lex Aeterna (e Vituperatum) no chefe: cada uma dobra o próximo golpe com dano nele. Um ponto por Lex posta,
    # com quem lançou e o golpe que ela dobrou, ou por que não dobrou nada (a mesma conta do crédito de dano)
    for app in contrib.lex_applications(c, x):
        if not t0 <= app["t"] <= t1:
            continue
        lex = meter.skill_name(app["skill"] or contrib.LEX_SKILLS[0])
        h = app["hit"]
        if h is not None:
            detail = _("dobrou %s de %s: %s (a Lex rendeu %s)") % (
                meter.skill_name(h.skill) if h.skill else _("ataque básico"), c.name_of(h.src), an._full(h.dmg),
                an._full(h.dmg // 2))
        else:
            detail = LEX_END[app["end"]]
        ev(app["t"], "lex", "lex", app["src"], _("usou %s") % lex if app["src"] is not None else
           _("%s no chefe (sem o uso à vista)") % lex, detail, value=h.dmg / 2.0 if h is not None else None)
        events[-1]["used"] = h is not None
        if h is not None:
            events[-1]["target"] = h.src           # em "Quem", a Lex aparece também para quem teve o golpe dobrado
            events[-1]["hit_t"] = h.t              # na curva de HP, a Lex fica no golpe que ela dobrou,
            if x.hp:                               # com a cor da força dele (fração do HP que o golpe tirou)
                events[-1]["hit_pct"] = h.dmg / x.hp
    # golpes fortes (mesmo limite do Dedo Duro) e Elo Celestial
    limit = dd.STRONG_HIT * x.hp
    for h in x.hits:
        if limit and h.dmg >= limit:
            mob_tf = tf_at(h)
            ev(h.t, "strong", "strong", h.src, meter.skill_name(h.skill),
               an._full(h.dmg) + " · " + of_hp(h.dmg / x.hp) + (" · " + meter.transform_tag(mob_tf) if mob_tf else ""),
               value=h.dmg)
            events[-1]["pct"] = h.dmg / x.hp      # fração do HP do chefe que o golpe tirou (cor pela força)
            if mob_tf:
                events[-1]["tf"] = mob_tf         # dado transformado: anel em volta do golpe na curva de HP
    for u in c.uses:
        if t0 <= u[0] <= t1 and u[4] == dd.ELO_SKILL and u[2] in pset:
            ev(u[0], "elo", "elo", u[2], _("usou %s") % meter.skill_name(dd.ELO_SKILL))
    # eventos individuais (só na lista): cada golpe, dos jogadores e dos monstros. Numa luta longa são mais de cem
    # mil, e as duas faixas começam desligadas: os eventos são montados na primeira vez que alguém liga uma delas
    # (hit_events); aqui só se vê se existem, para as faixas aparecerem na lista
    fight_hits = [h for h in c.hits if t0 <= h.t <= t1]
    hit_lanes = set()
    if any(h.out and h.src in pset for h in fight_hits):
        hit_lanes.add("hits")
    if any(not h.out for h in fight_hits):
        hit_lanes.add("mobhits")
    made = []

    def hit_events():
        """Os eventos de cada golpe da luta (faixas "golpe a golpe"), feitos uma vez e guardados."""
        if not made:
            names, out_ = {}, []

            def name(a):
                n = names.get(a)
                if n is None:
                    n = names[a] = c.name_of(a)
                return n
            for h in fight_hits:
                what = meter.skill_name(h.skill) if h.skill else _("ataque básico")
                if h.miss:
                    detail = _("errou %s") % name(h.dst_raw)
                else:
                    detail = _("%s em %s") % (an._full(h.dmg), name(h.dst_raw)) + (_(" (crítico)") if h.crit else "")
                if h.out and h.src in pset:
                    # golpe no chefe: a fração do HP que ele tirou (cor pela força) vai também no detalhe
                    pct = h.dmg / x.hp if x.hp and h.dst == key and not h.miss else None
                    if limit and h.dmg >= limit and h.dst == key:
                        detail += " · " + _("golpe forte")
                    if pct is not None:
                        detail += " · " + of_hp(pct)
                    mob_tf = tf_at(h)
                    if mob_tf:
                        detail += " · " + meter.transform_tag(mob_tf)          # "transformado em Grand Pere"
                    out_.append(dict(t=h.t, kind="hit", lane="hits", aid=h.src, who=name(h.src), what=what,
                                     detail=detail, value=h.dmg, target=h.dst_raw))
                    if pct is not None:
                        out_[-1]["pct"] = pct
                    if mob_tf:
                        out_[-1]["tf"] = mob_tf
                elif not h.out:
                    out_.append(dict(t=h.t, kind="mobhit", lane="mobhits", aid=None, who=name(h.raw), what=what,
                                     detail=detail, value=h.dmg, mob=True, target=h.dst))
            out_.sort(key=lambda e: e["t"])
            made.append(out_)
        return made[0]
    effects = collections.defaultdict(list)       # curado -> [(status, início, fim)] dos efeitos que curam sozinhos
    for a, ef, st, en in c.statuses():
        if ef in dict(HEAL_EFFECTS):
            effects[a].append((ef, st, en))
    for u in c.uses:
        if t0 <= u[0] <= t1 and u[4] != 717:
            tgt = _(" em %s") % c.name_of(u[3]) if u[3] and u[3] != u[2] else ""
            if not u[2] and u[3] in pset:
                # sem quem lançou: o jogo mostra o efeito no curado (Mediale Votum, Talismã de Proteção...)
                if u[4] == HEAL:
                    seen = [sk for ef, sk in HEAL_EFFECTS
                            if any(e2 == ef and st <= u[0] <= en for e2, st, en in effects.get(u[3], ()))]
                    src = " / ".join(meter.skill_name(sk) for sk in (seen or [sk for _ef, sk in HEAL_EFFECTS]))
                    ev(u[0], "pskill", "pskills", u[3], _("recebeu cura de um efeito"),
                       (_("de %s") if seen else _("provavelmente de %s")) % src)
                else:
                    ev(u[0], "pskill", "pskills", u[3], _("recebeu %s de um efeito") % meter.skill_name(u[4]), "")
                events[-1]["target"] = u[3]
                continue
            if u[2] in pset or c.is_friendly(u[2]):
                ev(u[0], "pskill", "pskills", u[1] if u[1] in pset else u[2], _("usou %s") % dd.use_name(c, u),
                   ((c.name_of(u[2]) if u[2] != u[1] else "") + tgt).strip())
                events[-1]["target"] = u[3]
                if u[4] in contrib.LEX_SKILLS and u[3] in x.boss_aids:
                    events[-1]["lex"] = True        # a faixa da Lex já mostra este uso, com o que houve com ela
            else:
                on = an.ground_use_on(c, u, pset) if u[3] == 0 else []
                if on:
                    tgt = _("em cima de %s") % ", ".join(c.name_of(a) for a in on)
                if u[4] in (RANDOM_BREAK, STRIP_SHADOW) and u[3]:
                    tgt += " · " + boss_effect(c, u, u[3])[1]        # quebrou / tirou, ou por que não
                ev(u[0], "mobskill", "mobskills", None, _("usou %s") % meter.skill_name(u[4]), tgt.strip())
                events[-1].update(who=c.name_of(u[2]), mob=True, target=on[0] if on else u[3])
    for u in c.casts:
        # conjuração instantânea (0 s, ex.: Cardeal com conjuração instantânea) só repete o "usou" que vem junto
        if t0 <= u[0] <= t1 and u[5] > 0:
            what = _("conjurou %s (%s)") % (meter.skill_name(u[4]), dd._secs(u[5]))
            tgt = _("em %s") % c.name_of(u[3]) if u[3] and u[3] != u[2] else ""
            if u[2] in pset or c.is_friendly(u[2]):
                ev(u[0], "pskill", "pskills", u[1] if u[1] in pset else u[2], what, tgt)
                events[-1]["target"] = u[3]
            else:
                ev(u[0], "mobskill", "mobskills", None, what, tgt)
                events[-1].update(who=c.name_of(u[2]), mob=True, target=u[3])
    # a conjuração que parou no meio (o usuário, 2026-12-05: "mostre se o cast foi interrompido por algum ataque"):
    # uma linha no instante da parada, com o golpe que interrompeu e quem deu
    for b in cast_breaks(c, t0, t1):
        h, parts = b["hit"], []
        if h is not None:
            what = _("conjuração de %s interrompida") % meter.skill_name(b["skill"])
            parts.append(_("por %s de %s (%s)") % (meter.skill_name(h.skill) if h.skill else _("ataque básico"),
                                                   c.name_of(h.src), an._full(h.dmg)))
            if b["t"] - h.t > CAST_MID_MS:
                parts.append(_("golpe %s antes") % dd._secs(b["t"] - h.t))
        else:
            what = _("conjuração de %s cancelada") % meter.skill_name(b["skill"])
            parts.append(_("sem ataque à vista"))
        if b["start"] + b["ms"] - b["t"] > CAST_MID_MS:
            parts.append(_("aos %s de %s") % (dd._secs(b["t"] - b["start"]), dd._secs(b["ms"])))
        other = h.src if h is not None else b["dst"]
        if b["who"] in pset or c.is_friendly(b["who"]):
            ev(b["t"], "pskill", "pskills", b["src"] if b["src"] in pset else b["who"], what, " · ".join(parts))
            events[-1]["target"] = other
        else:
            ev(b["t"], "mobskill", "mobskills", None, what, " · ".join(parts))
            events[-1].update(who=c.name_of(b["who"]), mob=True, target=other)
    for e_ in events:
        if e_["kind"] in ("boss", "reflect"):
            e_["mob"] = True
    events.sort(key=lambda e: e["t"])

    used = {e["lane"] for e in events} | hit_lanes
    # mortes: uma faixa contínua de cada morte até a volta; com mais de um morto, o número no trecho e os nomes no
    # mouse (o usuário, 2026-11-25: "a morte de um jogador como uma faixa continua e não apenas um ponto"). Cada morte
    # e ressurreição continua na lista de eventos
    # as mortes de todo o gráfico, com a folga antes e depois da luta, como na lista (o usuário, 2026-11-30: "Não to
    # vendo a parte de morte": no RagnarokReplay_0222 o Cardeal morreu 2,4 s depois do último golpe visto, e a faixa
    # só pegava as mortes até 1 s depois da luta); quem já estava morto antes do gráfico e voltou nele, do começo
    dead_links = {}
    for a in pset:
        sp = [(s, min(b, t1)) for s, b in x.dead_at(a, t0, t1) if s <= t1 and b >= t0]
        for t, a2 in c.res_log:
            if a2 == a and t0 < t <= t1 and not any(s <= t <= b for s, b in sp):
                sp.append((t0, t))
        if sp:
            dead_links[a] = sorted(sp)
    if dead_links or any(e["lane"] == "deaths" for e in events):
        items = [(s, e, "", _("Mortos: %s") % ", ".join(sorted((c.name_of(a) for a in who), key=str.lower)))
                 for s, e, who in devotion_spans(dead_links, t1) if e > s]
        lanes.append(_lane("deaths", _("Mortes"), "span", DEATH_COLOR, True, items))
        lanes[-1]["player"] = True                # no painel, junto do que acontece nos jogadores
        lanes[-1]["own_events"] = True            # cada morte e volta já está na lista (não vira "No chefe: ...")
        # o desenho: uma listra por morte, na cor do jogador (o 2º desenho, 2026-11-26: "Tente um design diferente
        # para a faixa de mortes"); os trechos acima só servem para o mouse dizer quem estava morto
        lanes[-1]["bars"] = bars = sorted((s, e, a) for a, sp in dead_links.items() for s, e in sp if e > s)
        ends = []
        for s, e, _a in bars:                     # quantas listras: o máximo de mortos ao mesmo tempo
            r = next((i for i, end in enumerate(ends) if end <= s), None)
            if r is None:
                ends.append(e)
            else:
                ends[r] = e
        lanes[-1]["rows"] = len(ends)
    for k, name, color in (("boss", _("Skills do chefe"), EVENT_COLORS["boss"]),
                           ("ganb", meter.skill_name(GANBANTEIN), GANB_COLOR),
                           ("reflect", _("Dano refletido"), EVENT_COLORS["reflect"]),
                           ("claw", _("Usos da %s") % meter.skill_name(5001), EVENT_COLORS["claw"]),
                           ("lex", meter.skill_name(contrib.LEX_SKILLS[0]), EVENT_COLORS["lex"]),
                           ("strong", _("Golpes fortes (≥ 0,5% do HP)"), EVENT_COLORS["strong"]),
                           ("elo", meter.skill_name(dd.ELO_SKILL), EVENT_COLORS["elo"])):
        if k in used:
            lanes.append(_lane(k, name, "point", color, k != "elo",
                               [e for e in events if e["lane"] == k]))
            if k == "ganb":
                lanes[-1]["nolabels"] = True       # a faixa já diz o nome: só as marcas (em quem caiu, no mouse)
    # só na lista (são muitos para o gráfico). As skills dos jogadores começam ligadas: a lista segue os jogadores
    # marcados (quem gravou, de início), então dá para ver cada skill usada, inclusive as novas como Poder Esmagador
    # "dano" = cada golpe que acertou ou errou; "outras skills" = o que foi usado sem causar dano (buffs, curas,
    # debuffs) e as conjurações
    for k, name, color, on in (("hits", _("Dano dos jogadores, golpe a golpe"), None, False),
                               ("pskills", _("Outras skills dos jogadores"), None, True),
                               ("mobhits", _("Dano dos monstros, golpe a golpe"), EVENT_COLORS["boss"], False),
                               ("mobskills", _("Outras skills dos monstros"), EVENT_COLORS["boss"], False)):
        if k in used:
            lanes.append(_lane(k, name, "list", color, on, []))
    starts = [(p["appear"], x.phase_name(p) if x.multi else None) for p in x.phases]
    marks = [(t, label or _("Início")) for t, label in starts]
    if x.climax < x.end:
        marks.append((x.climax, _("Clímax")))
    dmg = collections.Counter(a for _t, a, _d in out)
    # quem bateu, do maior dano para o menor, e depois o resto do grupo, que não bate mas aparece na lista de
    # eventos (o Cardeal com a Lex Aeterna, por exemplo)
    order = sorted(dmg, key=lambda a: -dmg[a])
    for a in [c.me] + list(x.party):
        if a not in dmg and a not in order:
            order.append(a)
    return dict(key=key, name=c.target_name(key), t0=t0, t1=t1, start=x.start, end=x.end, killed=x.killed,
                out=out, taken=taken, hp=hp, hp_known=True, hp_max=x.hp, hp_label=x.hp_label, lanes=lanes,
                regen=regen, regen_fit=fitted,
                events=events, hit_events=hit_events,
                marks=sorted(marks), players=order, party=set(x.party), dmg=dmg,
                names={a: c.name_of(a) for a in order}, starts=starts, phase_dmg=dd.phase_damage(x),
                lane_events=status_events(c, lanes) + area_events + dev_events + tf_events + bless_events + raid_events,
                windows=windows)


def devotion_spans(links, t1):
    """[(início, fim, [protegidos])] de um Guardião Real a partir dos vínculos {protegido: [(início, fim)]}: um trecho
    para cada vez que a lista de protegidos muda."""
    edges = sorted({t for sp in links.values() for s, e in sp for t in (s, min(e, t1))})
    out = []
    for s, e in zip(edges, edges[1:]):
        who = sorted(a for a, sp in links.items() if any(ss <= s and e <= ee for ss, ee in sp))
        if not who:
            continue
        if out and out[-1][1] == s and out[-1][2] == who:
            out[-1] = (out[-1][0], e, who)
        else:
            out.append((s, e, who))
    return out


def devotion_end(c, rg, a, t):
    """Por que o vínculo da Redenção de `rg` em `a` acabou em t."""
    if any(x == a and abs(td - t) <= 300 for td, x in c.death_log):
        return _("morreu")
    if any(x == rg and abs(td - t) <= 300 for td, x in c.death_log):
        return _("o Guardião Real morreu")
    if any(abs(tm - t) <= 1000 for tm, _m in c.map_log):
        return _("troca de mapa")
    dist = max((d for tt, tg, d in c.devotion.get(rg, ()) if tt <= t), default=0)
    pa, pr = c.pos_at(a, t), c.pos_at(rg, t)
    if dist and pa and pr and max(abs(pa[0] - pr[0]), abs(pa[1] - pr[1])) > dist:
        return _("ficou longe demais (mais de %d células)") % dist
    return _("acabou ou foi refeito")


def status_events(c, lanes):
    """Começo e fim de cada trecho das faixas de status, para a lista de eventos."""
    out = []
    for lane in lanes:
        if lane["kind"] != "span" or lane.get("area") or lane.get("own_events"):
            continue
        for item in lane["items"]:
            s, e = item[0], item[1]
            # status que está NO chefe (Garra Sombria, Pólen...): quem pôs nem sempre aparece, então "Quem" fica vazio
            if len(item) > 2:                   # trecho com valor (Alívio): só a mudança, com o valor novo
                out.append(dict(t=s, kind="status", lane=lane["key"], aid=None, who="",
                                what=_("No chefe: %s %s") % (lane["name"], item[2]),
                                detail=_("durou %s") % dd._secs(e - s), value=None))
                continue
            out.append(dict(t=s, kind="status", lane=lane["key"], aid=None, who="",
                            what=_("No chefe: %s começou") % lane["name"], detail="", value=None))
            out.append(dict(t=e, kind="status", lane=lane["key"], aid=None, who="",
                            what=_("No chefe: %s acabou") % lane["name"], detail=_("durou %s") % dd._secs(e - s),
                            value=None))
    return out


def death_cause(d):
    """Texto curto da causa da morte (como na aba Mortes)."""
    if d["trap"]:
        return _("Armadilha do mapa")
    if d["fusion"]:
        return _("União Solar, Lunar e Estelar (atacou com %s de HP)") % (
            "%d%%" % round(d["hp_pct"] * 100) if d.get("hp_pct") is not None else "?")
    if d["no_hit"]:
        return _("sem golpe visível (efeito, debuff ou algo fora da tela)")
    if d["special"] == "boom":
        return _("%s · %s (dano fixo, sem número na tela)") % (d["skill"], d["killer"])
    if d["special"] == "offscreen":
        return _("provável golpe de %s fora da tela (sobrecarga há %d s)") % (
            d["killer"], round(d["overload_ms"] / 1000.0))
    return "%s · %s · %s" % (d["skill"], d["killer"], an._full(d["hit"]))


def series(points, a, b, bucket, window):
    """Média móvel (centrada, `window` ms) por segundo de [(t, valor)] em baldes de `bucket` ms entre a e b."""
    n = max(1, int((b - a) // bucket) + 1)
    sums = [0.0] * n
    for t, v in points:
        if a <= t < a + n * bucket:
            sums[int((t - a) // bucket)] += v
    k = max(1, int(round(window / bucket)))
    half = k // 2
    pre = [0.0]
    for s in sums:
        pre.append(pre[-1] + s)
    out = []
    for i in range(n):
        lo, hi = max(0, i - half), min(n, i - half + k)
        out.append((pre[hi] - pre[lo]) * 1000.0 / (k * bucket))
    return [a + i * bucket for i in range(n)], out


def an_palette(i):
    pal = ["#22d3ee", "#f472b6", "#a3e635", "#d6a38f", "#94a3b8", "#2dd4bf", "#e879f9", "#fde047"]
    return pal[i % len(pal)]
