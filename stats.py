# -*- coding: utf-8 -*-
"""Os números de quem grava além do dano: atributos (ASPD, ATQ, precisão...), conjuração, recarga, pós-conjuração,
itens usados e skills que não saíram.

O que o replay traz (medido em gravações do ROLatam):
  * atributos: a sessão guarda os do começo da gravação e o jogo manda cada um quando muda (0x00b0, 0x00bd e
    0x0141). Só de quem grava.
  * conjuração: o tempo de cada conjuração já com todas as reduções (0x07fb), de todo mundo à vista. O replay não
    separa a parte fixa da variável: só o total que valeu naquele uso.
  * recarga: a de cada skill de quem grava, quando ela começa (0x043d).
  * pós-conjuração: o ícone dela em quem grava traz a duração de base e a que valeu depois das reduções.
  * itens usados: de todo mundo à vista (0x01c8).
  * skill que não saiu: o jogo responde a cada tentativa com a causa (0x0110); causa 4 = ainda em recarga.
"""

import bisect
import collections

import meter
import rrf
from i18n import _

# atributos mostrados, na ordem: (chave, nome, melhor quando "high" / "low" / None)
SHOWN = [("aspd", "ASPD", "high"), ("atk", "ATQ", "high"), ("matk", "ATQM", "high"), ("patk", "P.ATQ", "high"),
         ("smatk", "S.ATQM", "high"), ("hit", "Precisão", "high"), ("crit", "Crítico", "high"),
         ("crate", "C.Rate", "high"), ("flee", "Esquiva", "high"), ("def", "DEF", "high"), ("mdef", "DEFM", "high"),
         ("res", "RES", "high"), ("mres", "RESM", "high"), ("hplus", "H.Plus", "high"),
         ("maxhp", "HP máx.", "high"), ("maxsp", "SP máx.", "high")]
BASE = [("str", "FOR"), ("agi", "AGI"), ("vit", "VIT"), ("int", "INT"), ("dex", "DES"), ("luk", "SOR"),
        ("pow", "POW"), ("sta", "STA"), ("wis", "WIS"), ("spl", "SPL"), ("con", "CON"), ("crt", "CRT")]
# atributos que a janela do jogo mostra somando duas partes (a que vem dos atributos + a do equipamento)
PAIRS = {"atk": "atk2", "matk": "matk2", "def": "def2", "mdef": "mdef2", "flee": "flee2"}


def aspd_shown(amotion):
    """O jogo manda o intervalo entre ataques; a janela de atributos mostra (2000 - intervalo) / 10."""
    return (2000.0 - amotion) / 10.0


def span(c, rng):
    return (0, c.now) if rng is None else (max(0, rng[0]), min(c.now, rng[1]))


def values(c, rng=None):
    """{atributo: (média no trecho, menor, maior)} de quem grava. A ASPD já vem como o jogo mostra; ATQ, ATQM,
    DEF, DEFM e esquiva vêm com as duas partes somadas. Só entra o que o replay disse."""
    t0, t1 = span(c, rng)
    if t1 <= t0:
        t1 = t0 + 1
    out = {}
    for key, _name, _better in SHOWN:
        got = c.stat_span(key, t0, t1)
        if got is None:
            continue
        avg, lo, hi = got
        other = c.stat_span(PAIRS[key], t0, t1) if key in PAIRS else None
        if other is not None:
            avg, lo, hi = avg + other[0], lo + other[1], hi + other[2]
        if key == "aspd":
            avg, lo, hi = aspd_shown(avg), aspd_shown(hi), aspd_shown(lo)
        out[key] = (avg, lo, hi)
    for key, _name in BASE:
        v = c.stat_at(key, t0)
        if v is None:
            continue
        plus = c.stat_at(key, t1, c.stat_bonus.get(key))
        out[key] = (v + (plus or 0), v, plus)          # (total, base, bônus ou None)
    return out


def casts(c, rng=None, aid=None):
    """Conjuração e recarga por skill de um jogador (quem grava, se aid for None):
    [dict(skill, name, n, cast (média ms), cast_min, cast_max, cooldown (ms) ou None, stopped)]."""
    aid = c.me if aid is None else aid
    t0, t1 = span(c, rng)
    acc = collections.OrderedDict()
    for t, src, _raw, _dst, skill, ms in c.casts:
        if src == aid and t0 <= t <= t1:
            a = acc.setdefault(skill, [0, 0, None, 0])
            a[0] += 1
            a[1] += ms
            a[2] = ms if a[2] is None else min(a[2], ms)
            a[3] = max(a[3], ms)
    cds = collections.defaultdict(collections.Counter)
    if aid == c.me:
        for t, skill, ms in c.cooldowns:
            if t0 <= t <= t1:
                cds[skill][ms] += 1
    rows = []
    for skill in list(acc) + [s for s in cds if s not in acc]:
        a = acc.get(skill) or [0, 0, None, 0]
        cd = cds[skill].most_common(1)[0][0] if cds.get(skill) else None
        rows.append(dict(skill=skill, name=meter.skill_name(skill, meter.pretty_aegis(c.skill_aegis.get(skill))),
                         n=a[0] or sum(cds[skill].values()), cast=(a[1] / a[0]) if a[0] else None,
                         cast_min=a[2], cast_max=a[3] if a[0] else None, cooldown=cd))
    rows.sort(key=lambda r: -r["n"])
    return rows


def post_delay(c, rng=None):
    """A pós-conjuração de quem grava no trecho: dict(base, real, cut (redução, 0-1), n) ou None."""
    t0, t1 = span(c, rng)
    seen = collections.Counter((base, real) for t, base, real in c.post_delays if t0 <= t <= t1 and base)
    if not seen:
        return None
    (base, real), _n = seen.most_common(1)[0]
    return dict(base=base, real=real, cut=max(0.0, 1.0 - real / float(base)), n=sum(seen.values()))


def items_used(c, rng=None, aid=None):
    """Itens que o jogador usou no trecho: [dict(item, name, n)], do mais usado para o menos."""
    aid = c.me if aid is None else aid
    t0, t1 = span(c, rng)
    seen = collections.Counter(item for t, who, item in c.item_uses if who == aid and t0 <= t <= t1)
    return [dict(item=i, name=meter.item_name(i), n=n) for i, n in seen.most_common()]


def blocked(c, rng=None):
    """Quantas vezes quem grava tentou usar uma skill que ainda estava em recarga ou pós-conjuração."""
    t0, t1 = span(c, rng)
    return sum(1 for t, _skill, cause in c.skill_fails if cause == rrf.FAIL_DELAY and t0 <= t <= t1)


def stopped(c, rng=None, aid=None):
    """Conjurações do jogador interrompidas no trecho."""
    aid = c.me if aid is None else aid
    t0, t1 = span(c, rng)
    return sum(1 for t, who in c.cast_stops if who == aid and t0 <= t <= t1)


def stat_text(key, v):
    """O valor de um atributo como a janela do jogo mostra."""
    if v is None:
        return "—"
    if key == "aspd":
        from fmt import dec
        return dec("%.1f" % v)
    return "%d" % round(v)


def name_of(key):
    return _(dict((k, n) for k, n, _b in SHOWN).get(key) or dict(BASE).get(key) or key)


# --- gargalos: para onde foi o tempo da rotação ------------------------------------------------------------------
# Cada ação de quem grava (conjuração, uso de skill, skill no chão, ou o primeiro golpe de uma skill de dano sem nada
# disso) e, entre o disparo de uma e o começo da seguinte, o que segurou: a pós-conjuração (o ícone dela diz quando
# começou e quanto durou), a recarga da skill seguinte (o jogo manda quando começa e quanto dura), a animação da
# skill (o cliente do jogo só manda a próxima quando ela acaba; a do Estigma não depende da ASPD, a das outras cai com
# ela), a animação de ataque (o
# intervalo de ataque da ASPD) e o resto: a rede, o jogo travado, ou quem joga. O tempo conjurando conta à parte.
ROT_PAUSE_MS = 3000           # mais que isso entre duas ações: pausa, fora da conta
SAME_USE_MS = 150             # fim de conjuração e uso da mesma skill até isso de diferença: o mesmo uso
HIT_USE_MS = 250              # golpes da mesma skill (vários alvos, várias batidas) dentro disso: um uso
CAST_HIT_MS = 600             # golpe de uma skill até isso depois de um uso dela já contado: é desse uso...
CLAIM_MAX_MS = 2000           # a recarga de um uso chega até isso depois do disparo dele (numa travada, bem depois)
# skills que batem em ondas depois do uso: os golpes até esse tempo depois dele são do mesmo uso. Medido nos testes do
# Mestre Celestial (2026-11-26, 129 usos da Explosão Galáctica e 43 da Constelação): a Explosão bate a cada 0,3 s
# (às vezes com 0,6 s a 2,5 s entre uma onda e outra) até 4,2 s depois do uso, no máximo 4,7 s; a Constelação, até
# 1,5 s. Antes cada onda depois de CAST_HIT_MS virava uma ação, e a aba Testes inventava passos e voltas incompletas
WAVE_SKILLS = {5473: 5000, 5471: 1800}
# dano que outra skill (ou o fim do tempo) dispara, e não um uso: a explosão da marca do Arranjo Musical, que a Fúria
# Estridente estoura. O uso do Arranjo já vem em pacote; sem isso, cada explosão virava mais uma ação dele
TRIGGERED_SKILLS = {meter.BLEND_SKILL}
HOLD_MS = 1500                # skill sem conjuração que o servidor segurou (a janela de combo do Punho do Dragão, por
                              # exemplo): o "começou" chega na hora e o uso só quando a espera acaba; é a mesma ação,
                              # e ela conta no instante do uso
LAG_MIN_MS = 30               # golpe que chegou isso ou mais depois do melhor da luta: atrasado
FREEZE_MS = 300               # travada do jogo contada à parte (as menores entram no tempo de processamento)
# animação da skill: depois de uma skill (ou de uma skill para outra), a espera mais curta que se repete. Medido no
# Inquisidor (2026-11-24): depois do Estigma a próxima skill sai 768 ms depois (o ataque 3 do corpo, 8 quadros x 4 x
# 24 ms, sem ASPD) mais o ping; depois do Toque Intercessor, 768 x a animação de ataque / 432 mais o ping (essa cai
# com a ASPD). Com uma macro de espera fixa, a espera da macro aparece aqui também
FIXED_MIN_N = 6               # intervalos vistos depois da skill para achar a animação dela
LOCK_PCT = 0.1                # o piso: o 10º percentil desses intervalos
LOCK_BAND_MS = 50             # "colado no piso": até isso acima dele
LOCK_SHARE = 0.5              # é animação quando metade ou mais dos intervalos ficam colados no piso
FIXED_MIN_MS = 60             # abaixo disso não é animação de skill
# tecla recusada no meio da espera (causa 4, "ainda não dá"): durante a animação o cliente segura a tecla e só a manda
# no fim; se ele mandou e o servidor recusou, a animação já tinha acabado e quem segurava era o servidor (a
# pós-conjuração, a recarga). A tecla recusada se perde, e o tempo até a próxima tecla aceita é perdido por ela. As
# recusas logo depois da ação anterior (antes de o cliente saber dela, um ping) não dizem nada: Ressuscitar com 210
# ms de pós-conjuração (2026-11-24) teve 96 recusas entre 137 e 235 ms; Lex Aeterna, só entre 22 e 69 ms
EARLY_MIN_MS = 100
# espera parada com o jogo desenhando menos que isso do FPS médio do teste: o jogo estava travando (processamento), não
# você. No Ressuscitar de 2026-11-24, uma espera de 0,84 s teve 13 FPS com o teste em 95: o tempo parado dela é do jogo
LOW_FPS_SHARE = 0.4
# espera em que o piso do passo (a animação da skill) acaba até isso depois da recarga ou da pós-conjuração: quem segura
# é o servidor, e o jogo leva sempre um tanto a mais depois dele. A espera do servidor fica com o tempo dela e a
# animação, com o resto do piso. Ressonância (2026-11-26, Diva): recarga de 150 ms e piso de 0,18 a 0,20 s, com ping de
# 50 ms e com ping de 380 a 400 ms (a VPN), então o que passa da recarga não é a rede; Fúria Estridente: recarga de
# 305 ms e piso de 309; Ressuscitar: pós de 218 ms e piso de 247. O Lex Aeterna (pós de 210 ms e piso de 620) fica todo
# na animação: reduzir a pós não o acelera
SERVER_SLACK_MS = 100
# pacotes amontoados: uma espera tanto assim mais curta que a recarga da skill não existe no servidor; com o ping alto
# (a VPN, 380 a 400 ms) os pacotes chegam em rajadas e o tempo de cada espera fica distorcido (esperas de 29 ms numa
# skill de recarga de 150 ms). JITTER_MIN delas ou mais: o teste avisa
JITTER_TOL_MS = 40
JITTER_MIN = 3
# transformado em monstro (o "piano" da Carta Jitterbug, pergaminhos de transformação), o jogo desenha o monstro e
# cada skill espera a animação de ataque dele (Grand Pere: 27 quadros de 100 ms)
TRANSFORM_CODES = ("ACTIVE_MONSTER_TRANSFORM", "MONSTER_TRANSFORM")
TRANSFORM_EFST = {int(k) for k, v in meter.EFST.items() if v.get("c") in TRANSFORM_CODES}
ROT_PARTS = ("cast", "delay", "cooldown", "anim", "fixed", "transform", "ping", "lag", "proc", "early", "free")
WAIT_PARTS = ROT_PARTS[1:]
ROT_NAMES = {"cast": "Conjurando", "delay": "Pós-conjuração", "cooldown": "Esperando recarga",
             "anim": "Animação de ataque (ASPD)", "fixed": "Animação da skill",
             "transform": "Transformado (Jitterbug e outras)",
             "ping": "Ida e volta ao servidor (ping)",
             "lag": "Lag (rede)", "proc": "Processamento (FPS e travadas)",
             "early": "Apertou cedo e o jogo recusou",
             "free": "Não atacou/não usou habilidade"}
# o que mais segurou um passo de combo, curto
HOLD_NAMES = {"delay": "pós-conjuração", "cooldown": "recarga", "anim": "ASPD", "fixed": "animação",
              "transform": "transformado", "ping": "ida e volta", "lag": "lag", "proc": "processamento",
              "early": "apertou cedo", "free": "você"}
# os grupos da aba Testes (o usuário, 2026-11-26: "para facilitar a visualização podemos dividir os gargalos em 4
# grupos"): o que a build do personagem muda, o computador, a rede ou o jogo, as esperas do jogo (já com a ASPD) e o
# jogador. Cada parte em um grupo só
ROT_GROUPS = (("Gargalos do personagem", ("delay", "cast")),
              ("Gargalos do computador, rede ou jogo", ("proc", "ping", "lag")),
              ("Recargas e animações (já com a ASPD)", ("cooldown", "fixed", "anim", "transform")),
              ("Demora do jogador", ("free", "early")))
# combos: as sequências de skills que se repetem
COMBO_MIN = 3                 # voltas para uma sequência contar como combo
COMBO_SHOW = 3                # combos guardados por teste
COMBO_TIE = 0.9               # outra skill de partida que explica até 10% menos ações ainda concorre
OPENER_TIE = 0.8              # ...e a que abre as sequências, até 20% menos (Estigma → Toque → Fogueira com o Estigma às
                              # vezes repetido: o Toque cobria um pouco mais e a volta virava "Toque → Fogueira → Estigma")
COMBO_LONG = 1.25             # ...e ganha se as voltas dela forem tanto assim mais longas (abertura + repetição, ou
                              # o Chute Meia-Lua no lugar da Alvorada num spam de 1 Chute para 2 Alvoradas)
LONG_TIE = 0.75               # a de voltas tanto assim mais longas concorre com até 25% menos: volta longa varia mais e
                              # tem menos voltas repetidas (o Chute Meia-Lua → Alvorada ×2 com a Constelação e a Explosão
                              # Galáctica no meio de algumas cobria 79% do que a Alvorada cobria, e a volta virava
                              # "Alvorada → Chute Meia-Lua")
MACRO_MARGIN_MS = 30          # a espera sugerida para a macro: o mínimo do passo + isso. Os testes de macro do
                              # Inquisidor (2026-11-24) mostram: a skill apertada antes do fim da espera fica na fila
                              # do cliente e, com a macro repetindo, se perde; 24 a 38 ms depois do fim, nenhuma perda
MIX_MIN = 4                   # spam de duas skills: pelo menos isso de ações, cada skill pelo menos 2 vezes
UNIT_SHOW = 2                 # unidades do spam guardadas (Chute Meia-Lua → Alvorada ×2, Chute Meia-Lua → Alvorada)
LOST_SHARE = 0.5              # a volta mais repetida rende até isso do dano de uma com um passo a mais: esse passo se
                              # perdeu (a Fogueira, 93% do dano da volta do Inquisidor) e a volta completa é a outra
SLACK_TIGHT = 0.03            # volta até isso acima do mínimo do jogo: sem folga (com golpes perdidos, a macro anda
                              # mais rápido que o jogo e os comandos se acumulam na fila do cliente)
AMO_TOL = 2                   # ms de animação de ataque: ainda é a ASPD mais baixa do teste
# animações de skill que não dependem da ASPD, em ms. O cliente só manda a próxima skill quando a animação acaba, e o
# servidor recebe isso um ping depois: o que as esperas coladas passam dela é o ping (ida e volta)
FIXED_ANIM_MS = {5245: 768.0}     # Estigma: o ataque 3 do Inquisidor, 8 quadros x 4 x 24 ms (o kRO corrigiu em 2022)
PING_MIN_N = 5                # esperas coladas depois dessas skills para estimar o ping
PING_MAX_MS = 400


def _near(times, t, before, after):
    """Algum instante da lista ordenada `times` entre t - before e t + after?"""
    i = bisect.bisect_left(times, t - before)
    return i < len(times) and times[i] <= t + after


def actions(c, t0, t1):
    """[(início, disparo, skill)] das ações de quem grava entre t0 e t1, em ordem. Conjuração: do começo ao fim;
    uso sem dano e skill no chão: no instante do uso; skill de dano sem nada disso: o primeiro golpe de cada uso
    (golpes da mesma skill em vários alvos ou várias batidas contam uma vez; os de uma skill no chão, nenhuma).
    Skill sem conjuração que o servidor segurou (o uso chega até HOLD_MS depois do "começou"): uma ação, no uso."""
    me = c.me
    acts, fired = [], collections.defaultdict(list)
    waiting = collections.defaultdict(list)       # skill -> ações sem conjuração cujo uso ainda não chegou
    for t, _src, raw, _dst, skill, ms in c.casts:
        if raw == me and skill and t0 <= t <= t1:
            if not ms:
                waiting[skill].append(len(acts))
            acts.append([t, t + ms, skill])
            fired[skill].append(t + ms)
    for v in fired.values():
        v.sort()
    for t, _src, raw, _dst, skill in sorted(c.uses):
        if raw == me and skill and t0 <= t <= t1:
            held = waiting.get(skill)
            if _near(fired.get(skill, ()), t, SAME_USE_MS, SAME_USE_MS):
                if held:                                  # o uso da que acabou de começar: ela não espera mais
                    held[:] = [i for i in held if abs(acts[i][1] - t) > SAME_USE_MS]
                continue                                  # é o fim de uma conjuração já contada
            late = [i for i in held or () if acts[i][0] < t <= acts[i][0] + HOLD_MS]
            if late:                                      # o servidor segurou a skill até a espera anterior acabar
                i = late[-1]
                held.remove(i)
                fired[skill].remove(acts[i][1])
                acts[i][0] = acts[i][1] = t
                bisect.insort(fired[skill], t)
                continue
            acts.append([t, t, skill])
            bisect.insort(fired[skill], t)
    ground = {skill for (_t, raw, skill) in getattr(c, "ground_cells", {}) if raw == me}
    # cada recarga que o jogo manda é um uso: ela fica com a conjuração (ou o uso) mais recente da mesma skill desde a
    # recarga anterior dela (até CLAIM_MAX_MS antes), que ainda não tenha recarga; sem nenhuma, é um uso novo. Às vezes
    # o jogo manda o uso sem o "começou a conjurar" (instantânea), só golpe, recarga e pós; com a Ressonância a cada
    # 0,2 s, esse golpe caía dentro de CAST_HIT_MS do uso anterior e sumia (2026-11-26: testelag2 com 52 recargas e 35
    # ações, 0182 com 68 e 54, e a volta parecia de 0,4 s). Com o ping alto da VPN, dois usos chegaram a 70 ms um do
    # outro (os pacotes amontoados); numa travada, a conjuração chega no começo dela e a recarga só depois (0,4 a 0,6 s)
    cds = collections.defaultdict(list)
    for t, skill, _ms in c.cooldowns:
        if t0 <= t <= t1 and skill:
            cds[skill].append(t)
    if cds:
        own = collections.defaultdict(list)
        for i, (_a, f, s) in enumerate(acts):
            if s in cds:
                own[s].append((f, i))
        for s, times in cds.items():
            cand, used, prev_t = sorted(own.get(s, ())), set(), None
            for t in sorted(times):
                lo = t - CLAIM_MAX_MS if prev_t is None else max(t - CLAIM_MAX_MS, prev_t)
                pick = None
                for f, i in cand:
                    if f > t + 5:
                        break
                    if f > lo and i not in used:
                        pick = i                          # a mais recente sem recarga
                prev_t = t
                if pick is not None:
                    used.add(pick)
                    continue
                acts.append([t, t, s])
                bisect.insort(fired[s], t)
    last = {}
    for h in c.hits:
        if (not h.out or h.raw != me or not h.skill or h.skill in ground or h.skill in TRIGGERED_SKILLS
                or not t0 <= h.t <= t1):
            continue
        prev = last.get(h.skill)
        last[h.skill] = h.t
        if prev is not None and h.t - prev <= HIT_USE_MS:
            continue                                      # outro alvo ou outra batida do mesmo uso
        # o golpe de uma conjuração ou de um uso já contado (ou uma onda dele); o que chega um pouco antes do fim da
        # conjuração também é dela (o golpe veio 1 ms antes e contava como mais uma ação). Skill com recarga: todo uso
        # já veio pela recarga, e o golpe é de algum deles
        if h.skill in cds or _near(fired.get(h.skill, ()), h.t, WAVE_SKILLS.get(h.skill, CAST_HIT_MS), SAME_USE_MS):
            continue
        acts.append([h.t, h.t, h.skill])
        bisect.insort(fired[h.skill], h.t)
    acts.sort()
    return [tuple(a) for a in acts]


def _overlap(spans, a, b):
    """Quanto dos trechos ordenados `spans` cai entre a e b."""
    tot = 0
    for s0, s1 in spans:
        if s1 <= a:
            continue
        if s0 >= b:
            break
        tot += min(s1, b) - max(s0, a)
    return tot


def lateness(c, t0, t1):
    """(instantes, atrasos) dos golpes de quem grava entre t0 e t1: quanto cada um chegou depois do melhor da luta
    (o relógio do servidor no pacote x a chegada). None se o replay não tem golpes com relógio no trecho."""
    ts = getattr(c, "tick_t", None)
    if not ts:
        return None
    i, j = bisect.bisect_left(ts, t0), bisect.bisect_right(ts, t1)
    if j - i < 5:
        return None
    lates = c.tick_late[i:j]
    base = min(lates)
    return list(ts[i:j]), [v - base for v in lates]


def transforms(c, t0, t1):
    """[(de, até)] em que quem grava estava transformado em monstro, dentro do trecho."""
    return sorted((max(st, t0), min(e, t1)) for _a, ef, st, e in c.statuses(c.me)
                  if ef in TRANSFORM_EFST and e > t0 and st < t1)


def _lock(v):
    """A animação de uma skill pelos intervalos depois dela: o piso (LOCK_PCT), se pelo menos LOCK_SHARE deles ficam
    colados nele (até LOCK_BAND_MS acima); senão None (quem varia é quem joga)."""
    if len(v) < FIXED_MIN_N:
        return None
    v = sorted(v)
    q = v[int(len(v) * LOCK_PCT)]
    if q < FIXED_MIN_MS:
        return None
    return q if sum(1 for x in v if x <= q + LOCK_BAND_MS) >= LOCK_SHARE * len(v) else None


def _median(v):
    v = sorted(v)
    n = len(v)
    return None if not n else (v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2.0)


def _fps_at(frames, ft, x, y):
    """O FPS do jogo entre x e y pelo contador de quadros dos registros (o último até x e o primeiro a partir de y),
    ou None sem registros dos dois lados."""
    i = bisect.bisect_right(ft, x) - 1
    j = bisect.bisect_left(ft, y)
    if i < 0 or j >= len(ft) or ft[j] <= ft[i]:
        return None
    return (frames[j][1] - frames[i][1]) * 1000.0 / (ft[j] - ft[i])


def _timeline(c, t0, t1, stalls=None, frames=None):
    """As ações de quem grava entre t0 e t1 e a espera antes de cada uma, dividida entre o que segurou: dict(acts,
    att (por ação: None na primeira, depois de uma pausa ou quando começou antes de a anterior disparar; senão
    {parte: ms} com WAIT_PARTS), need (por ação, alinhado com att: {"delay", "cooldown", "fixed", "anim": quanto
    cada espera pedia, em ms desde o disparo anterior} ou None), wins (as transformações), late (o relógio do servidor
    nos golpes, ou None)) ou None com menos de 3 ações."""
    acts = actions(c, t0, t1)
    if len(acts) < 3:
        return None
    delays = sorted((t, real) for t, _base, real in c.post_delays if t0 - 10000 <= t <= t1)
    d_times = [t for t, _r in delays]
    cds = collections.defaultdict(list)
    for t, skill, ms in c.cooldowns:
        if t0 - 300000 <= t <= t1:
            cds[skill].append((t, ms))
    late = lateness(c, t0, t1)
    stalls = sorted(st for st in stalls or () if st[1] >= t0 and st[0] <= t1)
    wins = transforms(c, t0, t1)
    refused = sorted(t for t, _sk, cause in c.skill_fails if cause == rrf.FAIL_DELAY and t0 - 1000 <= t <= t1)
    frames = list(frames or ())
    ft = [t for t, _n in frames]
    fps_avg = _fps_at(frames, ft, t0, t1) if frames else None
    prev = []                     # por ação: (disparo anterior, skill anterior) ou None
    frontier, last = None, None
    for a, f, s in acts:
        pf, ps = frontier, last
        if frontier is None or f >= frontier:
            frontier, last = f, s
        prev.append((pf, ps) if pf is not None and pf <= a and a - pf <= ROT_PAUSE_MS else None)
    # a animação de cada skill (de uma skill para outra, ou de uma skill para qualquer outra), fora das transformações
    seen = collections.defaultdict(list)
    for (a, _f, s), p in zip(acts, prev):
        if p is not None and not _overlap(wins, p[0], a):
            seen[(p[1], s)].append(a - p[0])
    others = collections.defaultdict(list)
    for (ps, s), v in seen.items():
        if s != ps:
            others[ps].extend(v)
    pair_lock = {k: _lock(v) for k, v in seen.items()}
    prev_lock = {k: _lock(v) for k, v in others.items()}

    def early_at(pf, a):
        """Uma tecla recusada no meio da espera (EARLY_MIN_MS depois da ação anterior ou mais, antes desta)?"""
        k = bisect.bisect_right(refused, pf + EARLY_MIN_MS)
        return k < len(refused) and refused[k] < a
    att, need, jitter = [], [], 0
    for (a, _f, s), p in zip(acts, prev):
        if p is None:
            att.append(None)
            need.append(None)
            continue
        pf, ps = p
        got = dict.fromkeys(WAIT_PARTS, 0)
        wait = a - pf
        if wait > 0 and wins and _overlap(wins, pf, a) * 2 >= wait:
            got["transform"] = wait                       # transformado: cada skill espera a animação do monstro
            att.append(got)
            need.append(None)
            continue
        # a pós-conjuração que ainda corria, a recarga desta skill que ainda corria, a animação da skill anterior e a
        # animação de ataque (ASPD) do disparo anterior
        d_end = pf
        for i in range(bisect.bisect_right(d_times, pf + SAME_USE_MS) - 1, -1, -1):
            t, real = delays[i]
            if t + real <= pf - 5000:
                break
            d_end = max(d_end, t + real)
        c_end, c_ms = pf, 0
        for t, ms in cds.get(s, ()):
            if t < a - SAME_USE_MS and t + ms > pf:
                c_end = max(c_end, t + ms)
            if t <= a + SAME_USE_MS:
                c_ms = ms                                 # a recarga da skill (a última vista até aqui)
        if c_ms and wait < c_ms - JITTER_TOL_MS and ps == s:
            jitter += 1                                   # mais curta que a recarga: os pacotes chegaram amontoados
        if len(seen.get((ps, s), ())) >= FIXED_MIN_N:
            lock = pair_lock.get((ps, s))
        else:
            lock = prev_lock.get(ps) if s != ps else None
        f_end = pf + (lock or 0)
        # o piso acaba logo depois da espera do servidor (SERVER_SLACK_MS): quem segura é o servidor
        srv, s_end = max((("cooldown", c_end), ("delay", d_end)), key=lambda kv: kv[1])
        server_step = bool(lock) and s_end > pf and f_end - s_end <= SERVER_SLACK_MS
        # tecla recusada no meio da espera (EARLY_MIN_MS depois da ação anterior ou mais) num passo que normalmente a
        # animação segura: desta vez quem segurou foi o servidor, e o que passou do fim da espera dele até a tecla
        # aceita foi perdido pela tecla recusada
        early = early_at(pf, a)
        if early and not server_step:
            f_end = pf
        n_end = pf + (c.stat_at("aspd", pf) or 0)
        # as esperas correm juntas: a que acabou por último é a que segurou, e leva todo o tempo de espera (diminuir
        # as outras não adiantaria nada). Empate: recarga, pós-conjuração, animação da skill, animação de ataque. No
        # passo que o servidor segura, a recarga (ou a pós) fica com o tempo dela e a animação com o resto do piso
        hold, end = max((("cooldown", c_end), ("delay", d_end), ("fixed", f_end), ("anim", n_end)),
                        key=lambda kv: kv[1])
        if hold == "fixed" and server_step:
            got[srv] = max(0, min(s_end, a) - pf)
            got["fixed"] = max(0, min(end, a) - min(s_end, a))
        else:
            got[hold] = max(0, min(end, a) - pf)
        need.append(dict(delay=d_end - pf, cooldown=c_end - pf, fixed=f_end - pf, anim=n_end - pf))
        free_from = max(end, pf)
        rest_ms = max(0, a - free_from)
        # o golpe desta ação chegou atrasado? com o jogo travado é processamento, com o jogo desenhando é a rede
        late_ms = 0
        if late is not None and rest_ms > 0:
            k = bisect.bisect_left(late[0], a - 2)
            if k < len(late[0]) and late[0][k] <= a + 2 and late[1][k] >= LAG_MIN_MS:
                late_ms = late[1][k]
        stalled = _overlap(stalls, free_from, a) if stalls else 0
        late_stalled = bool(late_ms and stalls and _overlap(stalls, a - late_ms, a) * 2 >= late_ms)
        got["lag"] = 0 if late_stalled else min(rest_ms, late_ms)
        got["proc"] = min(rest_ms - got["lag"], max(stalled, late_ms if late_stalled else 0))
        got["early" if early else "free"] = rest_ms - got["lag"] - got["proc"]
        if got["free"] > 0 and fps_avg:
            # parado com o jogo quase sem desenhar (sem chegar a congelar): o tempo é do jogo, não seu
            fps = _fps_at(frames, ft, free_from, a)
            if fps is not None and fps < LOW_FPS_SHARE * fps_avg:
                got["proc"] += got["free"]
                got["free"] = 0
        att.append(got)
    # o ping só pelo Estigma (a animação fixa dele). Pelas teclas recusadas não dá: com a VPN (ping de 380 a 400 ms) a
    # tecla aceita chegou os mesmos ~50 ms depois da recarga que sem ela (2026-11-26)
    return dict(acts=acts, att=att, need=need, wins=wins, late=late, seen=seen, pair_lock=pair_lock,
                prev_lock=prev_lock, ping=ping_estimate(dict(seen=seen)), jitter=jitter if jitter >= JITTER_MIN else 0)


def rotation(c, rng=None, stalls=None, tl=None):
    """Para onde foi o tempo da rotação de quem grava no trecho: dict(cada parte em ms (ROT_PARTS), total, n
    (ações), rate (ações por segundo), order (as partes da que mais pesou para a que menos), main (a que mais
    pesou; a conjuração só quando nenhuma outra passa de 10%), skills=[dict(name, n, free (o tempo parado antes
    de usar, mediana em ms), limit (o que mais segurou antes dela))], lag_seen) ou None.
    Entre duas ações, a pós-conjuração, a recarga da skill seguinte, a animação da skill anterior e a animação de
    ataque (ASPD) correm juntas: a que acabou por último leva todo o tempo de espera. A animação da skill é a espera
    mais curta depois dela, quando pelo menos metade das esperas fica colada nela: o cliente do jogo só manda a
    próxima skill quando a animação acaba (a de quase todas cai com a ASPD; a do Estigma, não), e o servidor recebe
    isso um ping depois, que fica dentro dessa espera (com uma macro de espera fixa, a espera da macro aparece aqui
    também). Do que passa disso: "lag" quando o golpe chegou atrasado com o jogo desenhando normal (a rede, do
    servidor para você), "processamento" quando o jogo estava travado (`stalls`, do leitor do replay), "apertou cedo e
    o jogo recusou" quando uma tecla foi recusada no meio da espera (EARLY_MIN_MS: aí a animação não segurou, e o
    tempo até a tecla aceita foi perdido por ela; quando o piso do passo acaba logo depois da espera do servidor,
    SERVER_SLACK_MS, a espera do servidor fica com o tempo dela e a animação com o resto do piso), e o resto é "não
    atacou/não usou habilidade" (o jogo já deixava
    agir): você, a macro, ou um pico do lag do seu PC para o servidor. O ping em si só dá para ver depois de uma skill
    de animação fixa (ping_estimate).
    Transformado em monstro (o piano da Carta Jitterbug), toda a espera vai para "transformado".
    `tl`: a linha do tempo já calculada (_timeline)."""
    if tl is None:
        t0, t1 = span(c, rng)
        tl = _timeline(c, t0, t1, stalls)
    if tl is None:
        return None
    acts, att = tl["acts"], tl["att"]
    parts = dict.fromkeys(ROT_PARTS, 0)
    per = collections.defaultdict(lambda: dict(n=0, free=[], limit=collections.Counter()))
    counted = counted_ms = 0          # ações cuja espera entrou na conta (depois de pausa, não) e o tempo delas
    for (a, f, s), got in zip(acts, att):
        parts["cast"] += f - a
        per[s]["n"] += 1
        if got is None:
            continue
        counted += 1
        counted_ms += f - a + sum(got.values())
        for k, v in got.items():
            parts[k] += v
        per[s]["free"].append(got["free"])
        per[s]["limit"][max(got, key=got.get)] += 1
    total = sum(parts.values())
    if total <= 0:
        return None
    order = sorted(ROT_PARTS, key=lambda k: -parts[k])
    waits = [k for k in order if k != "cast"]
    main = waits[0]
    if order[0] == "cast" and parts[main] < 0.1 * total:
        main = "cast"
    skills = []
    for s, r in sorted(per.items(), key=lambda kv: -kv[1]["n"]):
        free = sorted(r["free"])
        skills.append(dict(name=meter.skill_name(s, meter.pretty_aegis(c.skill_aegis.get(s))), n=r["n"],
                           free=free[len(free) // 2] if free else None,
                           limit=r["limit"].most_common(1)[0][0] if r["limit"] else None))
    return dict(parts, total=total, n=len(acts), rate=counted * 1000.0 / counted_ms if counted_ms else None,
                order=order, main=main,
                skills=skills[:8], lag_seen=tl["late"] is not None)


def _squeeze_spans(seq):
    """[(passo, de, até)] de uma sequência de skills, com os índices de cada passo:
    - o spam de duas skills em qualquer ordem (MIX_MIN ações ou mais, as duas pelo menos 2 vezes): ("mix", A, B), na
      ordem em que apareceram. Assim "Chute Meia-Lua ↔ Alvorada" é o mesmo passo com 4 ou com 9 golpes;
    - a mesma skill seguida: ("rep", A, quantas vezes);
    - o resto: ("one", A)."""
    out, i, n = [], 0, len(seq)
    while i < n:
        s = seq[i]
        j, kinds = i, []
        while j < n and (seq[j] in kinds or len(kinds) < 2):
            if seq[j] not in kinds:
                kinds.append(seq[j])
            j += 1
        if len(kinds) == 2 and j - i >= MIX_MIN and min(seq[i:j].count(k) for k in kinds) >= 2:
            out.append((("mix", kinds[0], kinds[1]), i, j))
        elif i + 1 < n and seq[i + 1] == s:
            j = i
            while j < n and seq[j] == s:
                j += 1
            out.append((("rep", s, j - i), i, j))
        else:
            j = i + 1
            out.append((("one", s), i, j))
        i = j
    return out


def _squeeze(seq):
    return tuple(tok for tok, _a, _b in _squeeze_spans(seq))


def _combo_name(tokens, name):
    out = []
    for tok in tokens:
        if tok[0] == "one":
            out.append(name(tok[1]))
        elif tok[0] == "rep":
            out.append("%s ×%d" % (name(tok[1]), tok[2]))
        else:
            out.append("%s ↔ %s" % (name(tok[1]), name(tok[2])))
    return " → ".join(out)


def _ident(tok):
    """O que um passo de combo é, sem contar as repetições: a skill, ou o par de skills do spam."""
    return frozenset(tok[1:3]) if tok[0] == "mix" else tok[1]


def _has(ident, skill):
    return skill in ident if isinstance(ident, frozenset) else skill == ident


def _match(seq, full):
    """Os passos de `full` que a volta `seq` tem, pela maior subsequência comum (os dois como _ident; a volta pode ter
    passos a mais): (os índices de `full` que faltam, {índice em full: índice em seq} dos que casaram)."""
    n, m = len(seq), len(full)
    dp = [[0] * (m + 1) for _i in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            dp[i][j] = dp[i + 1][j + 1] + 1 if seq[i] == full[j] else max(dp[i + 1][j], dp[i][j + 1])
    got, i, j = {}, 0, 0
    while i < n and j < m:
        if seq[i] == full[j]:
            got[j] = i
            i += 1
            j += 1
        elif dp[i + 1][j] >= dp[i][j + 1]:
            i += 1
        else:
            j += 1
    return [k for k in range(m) if k not in got], got


def ping_estimate(tl):
    """O ping (ida e volta até o servidor) pelas esperas depois das skills de animação fixa (FIXED_ANIM_MS): a mediana
    do que as esperas coladas no piso passam da animação. None com menos de PING_MIN_N delas, ou se o piso fica abaixo
    da animação (o cliente mudou)."""
    v = sorted(g - FIXED_ANIM_MS[p] for (p, q), gaps in tl["seen"].items() if p in FIXED_ANIM_MS and q != p
               for g in gaps)
    if not v:
        return None
    floor = v[int(len(v) * LOCK_PCT)]
    near = [x for x in v if x <= floor + LOCK_BAND_MS]
    ping = _median(near)
    if len(near) < PING_MIN_N or floor < -20 or not 0 <= ping <= PING_MAX_MS:
        return None
    return int(round(ping))


def aspd_path(c, tl):
    """A ASPD de quem grava (como o jogo mostra) nas ações do trecho, fora das transformações: dict(first, last, low
    (a mais baixa), high) ou None."""
    ms = [c.stat_at("aspd", f) for a, f, _s in tl["acts"] if not _overlap(tl["wins"], a, f + 1)]
    ms = [m for m in ms if m is not None]
    if not ms:
        return None
    return dict(first=aspd_shown(ms[0]), last=aspd_shown(ms[-1]), low=aspd_shown(max(ms)), high=aspd_shown(min(ms)))


def combos(c, tl, rng):
    """Os combos de quem grava: as sequências de skills que se repetem (COMBO_MIN voltas ou mais), fora das
    transformações. A volta vai do uso da skill de partida até o próximo uso dela. A de partida é a que explica mais
    ações com voltas repetidas; entre as que explicam quase o mesmo (COMBO_TIE), ganha a de voltas bem mais longas
    (abertura + repetição: Constelação → Explosão Galáctica → Chute Meia-Lua ↔ Alvorada) ou, sem essa, a que mais
    começa as sequências. Dentro do spam de duas skills, as unidades também contam como combos (UNIT_SHOW): cada uma
    começa na skill menos usada do spam (Chute Meia-Lua → Alvorada ×2, ou só uma Alvorada).
    O principal é a volta completa: a mais repetida, ou uma com passos a mais quando a mais repetida rende até
    LOST_SHARE do dano dela (o passo que falta se perdeu: a Fogueira que a macro apertou cedo demais). A mesma volta
    sem algum passo é incompleta, menos quando o passo que falta estava em recarga (aí é outra volta, não uma perda);
    a última volta de cada sequência, sem a próxima skill de partida, só conta se estiver completa (incompleta, pode
    ser só o fim do teste).
    Devolve (combos, errado):
    combos = [dict(name, rounds, ms (volta mediana), total (o tempo nessas voltas, ms), best (a melhor volta: 10º
    percentil), dps (dano por segundo nas
    voltas), share (parte da luta nessas voltas), wrong (voltas com tentativa fora de ordem), floor (o mínimo do jogo
    por volta: a soma dos mínimos dos passos), slack (a volta mediana acima dele), steps=[dict(name, n, ms (de uma
    skill à seguinte, começo a começo: mediana), best (10º percentil), floor (o mínimo do passo com a ASPD mais baixa
    do teste: o 10º percentil das esperas medidas com ela, na luta inteira), macro (floor + MACRO_MARGIN_MS: a espera
    para a macro, um pouco depois do fim da espera do jogo; None com menos de COMBO_MIN medidas), hold (o que mais
    segurou: chave de HOLD_NAMES), post e amo (quanto a pós-conjuração e a animação de ataque da ASPD pediam no passo,
    mediana em ms: quando a animação da skill pede mais, reduzir as duas não acelera o passo), aspd (a ASPD com que o
    mínimo foi medido))]); no principal também main=True, complete e counted (voltas completas e
    contadas), missing ([[passo, voltas sem ele]]), lost e lost_share (o dano que as voltas incompletas deixaram de
    dar, contra a volta completa mediana, e a parte dele no que as voltas dariam; None sem volta completa medida),
    tight (golpes perdidos com as voltas coladas no mínimo do jogo: a macro anda mais rápido que o jogo e os comandos
    se acumulam) e aspd (a ASPD mais baixa do teste, a das esperas)]: o principal, os outros da volta do mais
    repetido para o menos, e depois as unidades do spam;
    errado = dict(n (tentativas que o jogo recusou por estarem fora de ordem), after_lost (quantas vieram logo depois
    de um golpe perdido: a skill de antes não chegou ao servidor), lost (ms a mais nas voltas com essas tentativas,
    contra a volta normal do combo principal; None sem combo)) ou None se não houve."""
    acts, att, wins = tl["acts"], tl["att"], tl["wins"]
    need = tl.get("need") or [None] * len(acts)
    t0, t1 = rng
    name = lambda s: meter.skill_name(s, meter.pretty_aegis(c.skill_aegis.get(s)))  # noqa: E731
    chains, cur, front = [], [], None
    for i, (a, f, _s) in enumerate(acts):
        if cur and a - front > ROT_PAUSE_MS:
            chains.append(cur)
            cur, front = [], None
        cur.append(i)
        front = f if front is None else max(front, f)
    if cur:
        chains.append(cur)
    starts = collections.Counter(acts[ch[0]][2] for ch in chains)
    fails = sorted((t, sk) for t, sk, cause in c.skill_fails if cause == rrf.FAIL_TARGET and t0 <= t <= t1)
    fail_t = [t for t, _sk in fails]
    has_fail = lambda x, y: bisect.bisect_left(fail_t, x) < bisect.bisect_left(fail_t, y)  # noqa: E731
    mine = sorted((h.t, h.dmg) for h in c.hits if h.out and h.raw == c.me and t0 <= h.t <= t1)
    ht = [t for t, _d in mine]
    cum = [0]
    for _t, d in mine:
        cum.append(cum[-1] + d)
    dmg = lambda x, y: cum[bisect.bisect_left(ht, y)] - cum[bisect.bisect_left(ht, x)]  # noqa: E731
    # cada par de ações seguidas na luta inteira (começo a começo: o horário do pacote é quando o servidor aceitou, e é
    # isso que a macro espera entre uma tecla e outra), com a animação de ataque de quando a primeira saiu. A ASPD mais
    # baixa do teste é a animação de ataque mais longa
    pairs, amos = collections.defaultdict(list), []
    for ch in chains:
        for i, j in zip(ch, ch[1:]):
            if not _overlap(wins, acts[i][0], acts[j][0]):
                m = c.stat_at("aspd", acts[i][1])
                pairs[(acts[i][2], acts[j][2])].append((acts[j][0] - acts[i][0], m))
                if m is not None:
                    amos.append(m)
    amo_low = max(amos) if amos else None

    def floor_of(p, q):
        """(o mínimo do passo p → q com a ASPD mais baixa do teste: o 10º percentil das esperas medidas com ela, ou de
        todas se ela não apareceu nesse passo; quantas esperas o passo teve na luta; a animação de ataque (ms) com que
        o mínimo foi medido)."""
        pg = pairs.get((p, q), ())
        low = [g for g, m in pg if amo_low is not None and m is not None and m >= amo_low - AMO_TOL]
        used = amo_low if low else _median([m for _g, m in pg if m is not None])
        low = sorted(low or [g for g, _m in pg])
        return (low[int(len(low) * LOCK_PCT)] if low else None), len(pg), used

    def entry(pat, rs):
        """O combo `pat` pelas voltas rs = [(primeira ação, a ação que fecha a volta)]."""
        durs = sorted(acts[i1][0] - acts[i0][0] for i0, i1 in rs)
        steps = {}
        for i0, i1 in rs:
            for j in range(i0, i1):
                st = steps.setdefault((acts[j][2], acts[j + 1][2]),
                                      dict(gaps=[], parts=collections.Counter(), post=[], amo=[]))
                st["gaps"].append(acts[j + 1][0] - acts[j][0])
                if att[j + 1]:
                    st["parts"].update({k: v for k, v in att[j + 1].items() if v})
                if need[j + 1]:                 # quanto a pós-conjuração e a ASPD pediam neste passo
                    st["post"].append(max(0, need[j + 1]["delay"]))
                    st["amo"].append(max(0, need[j + 1]["anim"]))
        rows, floors = [], []
        for (p, q), st in steps.items():
            g = sorted(st["gaps"])
            low, n, used = floor_of(p, q)
            floors.append(low if n >= COMBO_MIN else None)      # com menos medidas, o mínimo da volta fica sem conta
            rows.append(dict(name="%s → %s" % (name(p), name(q)), n=len(g), ms=_median(g),
                             best=g[int(len(g) * LOCK_PCT)], floor=low,
                             macro=low + MACRO_MARGIN_MS if low is not None and n >= COMBO_MIN else None,
                             hold=st["parts"].most_common(1)[0][0] if st["parts"] else "free",
                             post=_median(st["post"]), amo=_median(st["amo"]),
                             aspd=aspd_shown(used) if used is not None else None))
        total, med = sum(durs), _median(durs)
        floor = sum(floors) if floors and None not in floors else None
        return dict(name=_combo_name(pat, name), rounds=len(rs), ms=med, total=total,
                    best=durs[int(len(durs) * LOCK_PCT)],
                    dps=sum(dmg(acts[i0][0], acts[i1][0]) for i0, i1 in rs) * 1000.0 / total if total else 0,
                    share=total / float(max(1, t1 - t0)),
                    wrong=sum(1 for i0, i1 in rs if has_fail(acts[i0][0], acts[i1][0])), steps=rows,
                    floor=floor, slack=(med / float(floor) - 1) if floor else None)
    cands = []
    for x, n in collections.Counter(s for _a, _f, s in acts).items():
        if n <= COMBO_MIN:
            continue
        rounds = []
        for ch in chains:
            idx = [i for i in ch if acts[i][2] == x]
            for i0, i1 in zip(idx, idx[1:]):
                if not _overlap(wins, acts[i0][0], acts[i1][0]):
                    rounds.append((i0, i1, _squeeze(tuple(acts[i][2] for i in range(i0, i1)))))
        pats = collections.Counter(r[2] for r in rounds)
        # a forma da volta, sem contar quantas vezes uma skill se repetiu (Alvorada, Alvorada ×2 e ×3 têm a mesma
        # forma). Com a Alvorada sozinha fora, as voltas de 1 Chute Meia-Lua para 1 Alvorada não contavam junto com as
        # de 1 para 2, e a Alvorada virava a skill de partida: "Alvorada → Chute Meia-Lua", com Chutes "perdidos"
        # (2026-11-26, Mestre Celestial)
        shape = lambda p: tuple(("rep", t[1]) if t[0] in ("rep", "one") else t for t in p)  # noqa: E731
        shapes = collections.Counter(shape(r[2]) for r in rounds)
        good = [r for r in rounds if shapes[shape(r[2])] >= COMBO_MIN]
        if good:
            cands.append(dict(x=x, cov=sum(i1 - i0 for i0, i1, _p in good), rounds=rounds, pats=pats,
                              dur=_median([acts[i1][0] - acts[i0][0] for i0, i1, _p in good])))
    found, pick, full = [], None, None
    if cands:
        top = max(k["cov"] for k in cands)
        top_dur = max(cands, key=lambda k: k["cov"])["dur"]
        opener = starts.most_common(1)[0][0] if starts else None
        pool = [k for k in cands if k["cov"] >= (OPENER_TIE if k["x"] == opener else COMBO_TIE) * top
                or (k["cov"] >= LONG_TIE * top and k["dur"] >= COMBO_LONG * top_dur)]
        short = min(k["dur"] for k in pool)
        pool = [k for k in pool if k["dur"] >= COMBO_LONG * short] or pool
        uses = collections.Counter(s for _a, _f, s in acts)
        two = {k["x"] for k in pool}
        if len(two) == 2 and all({s for t in k["pats"].most_common(1)[0][0] for s in t[1:] if s in uses} <= two
                                 for k in pool):
            # spam de duas skills: a volta começa na menos usada (1 Chute Meia-Lua para 2 Alvoradas: o Chute)
            pick = min(pool, key=lambda k: (uses[k["x"]], -k["cov"], k["x"]))
        else:
            pick = max(pool, key=lambda k: (starts[k["x"]], k["cov"], -k["x"]))
        rounds = pick["rounds"]
        ident = lambda p: tuple(_ident(t) for t in p)  # noqa: E731
        rdmg = lambda i0, i1: dmg(acts[i0][0], acts[i1][0])  # noqa: E731
        by_shape = collections.defaultdict(list)
        for r in rounds:
            by_shape[ident(r[2])].append(r)
        med_d = lambda sh: _median([rdmg(i0, i1) for i0, i1, _p in by_shape[sh]]) or 0  # noqa: E731
        most = ident(pick["pats"].most_common(1)[0][0])
        # a volta completa: a mais repetida, ou uma com passos a mais quando a mais repetida rende até LOST_SHARE do
        # dano dela (o passo que falta se perdeu)
        over = [sh for sh in by_shape if sh != most and not _match(sh, most)[0] and med_d(sh) > 0
                and med_d(most) <= LOST_SHARE * med_d(sh)]
        full = max(over, key=lambda sh: (len(by_shape[sh]), len(sh), med_d(sh))) if over else most
        main_pat = collections.Counter(p for _i0, _i1, p in by_shape[full]).most_common(1)[0][0]
        shown = [main_pat] if over or pick["pats"][main_pat] >= COMBO_MIN else []
        for pat, n in pick["pats"].most_common():
            if n < COMBO_MIN or len(shown) >= COMBO_SHOW:
                break
            sh = ident(pat)
            if pat in shown or (sh != full and not _match(full, sh)[0]):
                continue                            # a volta completa sem algum passo: conta como incompleta
            shown.append(pat)
        for pat in shown:
            found.append(entry(pat, [(i0, i1) for i0, i1, p in rounds if p == pat]))
        if not shown or shown[0] != main_pat or len(full) < 2:
            full = None                     # spam de uma skill só (Lex Aeterna): toda volta é completa, sem conta
        else:
            cds = collections.defaultdict(list)
            for t, skill, ms in c.cooldowns:
                cds[skill].append((t, t + ms))
            for v in cds.values():
                v.sort()
            cd_t = {s: [a for a, _b in v] for s, v in cds.items()}

            def on_cd(s, t):
                """A skill s estava em recarga em t (a última recarga dela que começou até t ainda corria)?"""
                i = bisect.bisect_right(cd_t.get(s, ()), t) - 1
                return i >= 0 and t < cds[s][i][1]
            complete = counted = dealt = 0
            miss_n = collections.Counter()
            full_d, durs_all, inc = [], [], []
            for i0, i1, pat in rounds:
                miss, got = _match(ident(pat), full)
                if miss:
                    # o passo que faltou porque estava em recarga até a próxima skill da volta (ou até a volta acabar)
                    # não é perda: a volta é outra
                    spans = _squeeze_spans(tuple(acts[i][2] for i in range(i0, i1)))
                    real = []
                    for k in miss:
                        nxt = [got[j] for j in got if j > k]
                        end = acts[i0 + spans[min(nxt)][1]][0] if nxt else acts[i1][0]
                        tok = main_pat[k]
                        if not all(on_cd(s, end - 1) for s in (tok[1:3] if tok[0] == "mix" else tok[1:2])):
                            real.append(k)
                    if not real:
                        continue
                    miss_n.update(real)
                    inc.append((i0, i1))
                else:
                    complete += 1
                    if ident(pat) == full:
                        full_d.append(rdmg(i0, i1))
                counted += 1
                dealt += rdmg(i0, i1)
                durs_all.append(acts[i1][0] - acts[i0][0])
            for ch in chains:
                idx = [i for i in ch if acts[i][2] == pick["x"]]
                if not idx or idx[-1] == ch[-1] or _overlap(wins, acts[idx[-1]][0], acts[ch[-1]][1] + 1):
                    continue
                if not _match(ident(_squeeze(tuple(acts[i][2] for i in range(idx[-1], ch[-1] + 1)))), full)[0]:
                    complete += 1
                    counted += 1
            ref = _median(full_d)
            lost = sum(max(0, ref - rdmg(i0, i1)) for i0, i1 in inc) if ref is not None else None
            med_all = _median(durs_all)
            m0 = found[0]
            m0.update(main=True, complete=complete, counted=counted,
                      missing=[[_combo_name((main_pat[k],), name), n]
                               for k, n in sorted(miss_n.items(), key=lambda kv: (-kv[1], kv[0]))],
                      lost=lost,
                      lost_share=None if lost is None else (lost / float(dealt + lost) if dealt + lost > 0 else 0.0),
                      tight=bool(inc) and m0["floor"] is not None and (
                          (m0["slack"] is not None and m0["slack"] <= SLACK_TIGHT)
                          or (med_all is not None and med_all < m0["floor"])),
                      aspd=aspd_shown(amo_low) if amo_low is not None else None)
        # dentro do spam de duas skills: as unidades, da skill menos usada até a próxima vez dela
        units = collections.defaultdict(list)
        for i0, i1, _pat in pick["rounds"]:
            for tok, a, b in _squeeze_spans(tuple(acts[i][2] for i in range(i0, i1))):
                if tok[0] != "mix":
                    continue
                idx = range(i0 + a, i0 + b)
                cnt = collections.Counter(acts[i][2] for i in idx)
                lead = min(tok[1:], key=lambda s: (cnt[s], tok.index(s)))
                firsts = [i for i in idx if acts[i][2] == lead]
                for u0, u1 in zip(firsts, firsts[1:]):
                    units[_squeeze(tuple(acts[i][2] for i in range(u0, u1)))].append((u0, u1))
        for pat, rs in sorted(units.items(), key=lambda kv: -len(kv[1]))[:UNIT_SHOW]:
            if len(rs) >= COMBO_MIN:
                found.append(entry(pat, rs))
    if not fails:
        return found, None
    lost = None
    if found and pick is not None:
        normal = found[0]["ms"]
        lost = sum(max(0, acts[i1][0] - acts[i0][0] - normal) for i0, i1, _p in pick["rounds"]
                   if has_fail(acts[i0][0], acts[i1][0]))
    # recusada logo depois de um golpe perdido: a última skill que saiu é a de dois passos antes na volta completa (a
    # de antes não chegou ao servidor), ou nenhuma saiu (o começo do teste). O resto é ordem errada de verdade
    after = 0
    if full is not None and len(full) >= 3:
        a_t = [a for a, _f, _s in acts]
        for t, sk in fails:
            pos = [j for j, x in enumerate(full) if _has(x, sk)]
            if not pos:
                continue
            k = bisect.bisect_right(a_t, t) - 1
            last = acts[k][2] if k >= 0 and t - acts[k][0] <= ROT_PAUSE_MS else None
            if last is None or _has(full[(pos[0] - 2) % len(full)], last):
                after += 1
    return found, dict(n=len(fails), after_lost=after, lost=lost)


def transform_stats(c, tl, rng):
    """Transformado em monstro x normal no trecho: dict(ms (tempo transformado), n (vezes), rate_in / rate_out (ações
    por segundo), dps_in / dps_out (dano por segundo de quem grava)) ou None se não houve."""
    wins = tl["wins"]
    if not wins:
        return None
    t0, t1 = rng
    ms_in = sum(b - a for a, b in wins)
    ms_out = max(1, (t1 - t0) - ms_in)
    inside = lambda t: any(a <= t <= b for a, b in wins)  # noqa: E731
    n_in = sum(1 for a, _f, _s in tl["acts"] if inside(a))
    d_in = d_out = 0
    for h in c.hits:
        if h.out and h.raw == c.me and t0 <= h.t <= t1:
            if inside(h.t):
                d_in += h.dmg
            else:
                d_out += h.dmg
    return dict(ms=ms_in, n=len(wins), rate_in=n_in * 1000.0 / max(1, ms_in),
                rate_out=(len(tl["acts"]) - n_in) * 1000.0 / ms_out,
                dps_in=d_in * 1000.0 / max(1, ms_in), dps_out=d_out * 1000.0 / ms_out)


def gargalos(c, rng=None, stalls=None, frames=None):
    """Tudo dos gargalos de um trecho, com a linha do tempo calculada uma vez: dict(rot (rotation), combos, wrong,
    transform, ping (ping_estimate), aspd (aspd_path)) ou None com poucas ações. `frames`: o contador de quadros do
    leitor do replay (o tempo parado com o jogo quase sem desenhar vai para processamento)."""
    t0, t1 = span(c, rng)
    tl = _timeline(c, t0, t1, stalls, frames)
    if tl is None:
        return None
    found, wrong = combos(c, tl, (t0, t1))
    return dict(rot=rotation(c, tl=tl), combos=found, wrong=wrong, transform=transform_stats(c, tl, (t0, t1)),
                ping=tl.get("ping"), aspd=aspd_path(c, tl), jitter=tl.get("jitter") or 0)


def frame_stats(frames, stalls, rng):
    """FPS e travadas do jogo no trecho, pelo contador de quadros de cada registro do replay: dict(fps (média),
    fps_min (o pior segundo), freezes (travadas de FREEZE_MS ou mais), stall_ms (tempo travado no total), worst (a
    maior travada, ms)) ou None. Trecho sem pacote com o jogo desenhando normal não conta: é só silêncio (o boneco
    não manda nada entre um golpe e outro) ou a rede."""
    t0, t1 = rng
    pts = [(t, f) for t, f in frames or () if t0 <= t <= t1]
    if len(pts) < 3 or pts[-1][0] - pts[0][0] < 2000:
        return None
    fps = (pts[-1][1] - pts[0][1]) * 1000.0 / (pts[-1][0] - pts[0][0])
    worst, j = None, 0
    for i in range(len(pts)):
        while j < len(pts) and pts[j][0] - pts[i][0] < 1000:
            j += 1
        if j >= len(pts):
            break
        v = (pts[j][1] - pts[i][1]) * 1000.0 / (pts[j][0] - pts[i][0])
        worst = v if worst is None else min(worst, v)
    freezes = big = stall_ms = 0
    for a, b in stalls or ():
        if a < t0 or b > t1:
            continue
        stall_ms += b - a
        big = max(big, b - a)
        if b - a >= FREEZE_MS:
            freezes += 1
    return dict(fps=fps, fps_min=worst, freezes=freezes, stall_ms=stall_ms, worst=big or None)
