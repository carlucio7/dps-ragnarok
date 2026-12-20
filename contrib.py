"""Quanto dano cada buff e debuff rendeu numa luta contra chefe.

Estimativa pelo efeito conhecido de cada um (fórmulas do rAthena e textos do próprio cliente), aplicada golpe a
golpe só onde o efeito vale (elemento, físico ou mágico, corpo a corpo): é quanto o dano daquele golpe cairia sem
ele. Os efeitos de elemento do alvo (Vício Mágico, Pólen, Cinzas) somam na mesma parcela (100% + bônus) e dividem
o ganho entre si; os outros multiplicam o dano à parte.

Os buffs que somam com os atributos ou com os bônus dos equipamentos (os do Asceta das Almas, o Anel dos Nibelungos,
Competentia, Religio e Benedictum) só são estimados nos golpes de quem gravou: dele o jogo mostra os atributos e os equipamentos (gearstats.Gauge).
"""

import collections

import analysis as an
import dedoduro as dd
import gearstats
import meter
from i18n import _

LEX = 22
LEX_SKILLS = (78, 5072)       # Lex Aeterna e Vituperatum aplicam o status 22
WEB, WEB_SKILL = 129, 405     # Prisão de Teia: status no alvo e a skill


def _ele(bonus):
    return ("ele", bonus)


def _mul(bonus):
    return ("mul", bonus)


# efst -> (onde, regra mostrada, função(golpe, val1, chefe?) -> ("ele"|"mul", bônus em %) ou None)
EFFECTS = {
    1142: ("boss", _("+50% em todo o dano (todas as propriedades)"), lambda h, v, b: _ele(50)),
    dd.FLORESCER: ("boss", _("+100% no dano de fogo (resistência a fogo −100%)"),
                   lambda h, v, b: _ele(100) if h["el"] == "Fire" else None),
    1182: ("boss", _("+100% no dano de terra"), lambda h, v, b: _ele(100) if h["el"] == "Earth" else None),
    dd.VOLCANIC_ASH: ("boss", _("+50% no dano de fogo (iRO Wiki); chefes costumam ser imunes"),
                      lambda h, v, b: _ele(50) if h["el"] == "Fire" else None),
    dd.DARK_CLAW: ("boss", _("+30% por nível no dano físico corpo a corpo (metade em chefe)"),
                   lambda h, v, b: _mul((v or 150) / (2.0 if b else 1.0)) if h["phys"] and h["short"] else None),
    1402: ("boss", _("+50% no dano físico"), lambda h, v, b: _mul(50) if h["phys"] else None),
    1319: ("boss", _("+5% no dano físico de longe em chefe (+10% nos outros)"),
           lambda h, v, b: _mul(5 if b else 10) if h["phys"] and not h["short"] else None),
    1403: ("me", _("+5% por nível no dano físico"), lambda h, v, b: _mul(5 * (v or 10)) if h["phys"] else None),
    # buffs que o Animista (e o Invocador) dão: status em quem bate, crédito para quem deu, só se ele estiver no grupo
    # (pedido do usuário). O ganho depende da build, que o replay não mostra: o valor é o que a calculadora da LATAM
    # Tools dá com a build de Mestre Celestial do usuário (Firmamento de fogo no Betelgeuse).
    920: ("given", _("≈ +0,6% no dano (ATQ e ATQM +10%; estimativa da calculadora com uma build de Mestre Celestial)"),
          lambda h, v, b: _mul(0.6) if h["phys"] or h["magic"] else None),
    953: ("given", _("ATQ e ATQM +100: para quem gravou, pelos atributos e equipamentos dele; para os outros, "
                     "≈ +4,6% (calculadora, build de Mestre Celestial)"),
          lambda h, v, b: _mul(4.6) if h["phys"] or h["magic"] else None),
    1378: ("given", _("P.ATQ e S.ATQM +10 por nível: para quem gravou, pelo P.ATQ ou S.ATQM dele na hora; para os "
                      "outros, ≈ +15% no nível 5 (calculadora, build de Mestre Celestial)"),
           lambda h, v, b: _mul(15.1 * (v if v and 1 <= v <= 5 else 5) / 5.0) if h["phys"] or h["magic"] else None),
    # "own": só nos golpes de quem gravou (a conta está em OWN); dos outros o jogo não mostra nem os atributos nem os
    # equipamentos, e a Reencarnação, o Guerreiro e o Mago nem aparecem (pedido do usuário, 2026-12-16)
    1357: ("own", _("P.ATQ +2 por nível, pelo P.ATQ na hora do golpe (só nos golpes de quem gravou)"), None),
    1358: ("own", _("S.ATQM +2 por nível, pelo S.ATQM na hora do golpe (só nos golpes de quem gravou)"), None),
    1359: ("own", _("+4% por nível contra Água, Vento, Terra, Fogo e Neutro, somado aos bônus dos equipamentos contra "
                    "a propriedade (só nos golpes de quem gravou)"), None),
    1365: ("own", _("até +25% no dano corpo a corpo, à distância e mágico, somado aos mesmos bônus dos equipamentos "
                    "(só nos golpes de quem gravou)"), None),
    meter.RING_EFST: ("own", _("dano físico racial ou dano mágico +20%, quando o Anel sorteia um deles, somado aos "
                               "bônus dos equipamentos (só nos golpes de quem gravou)"), None),
    # os do Cardeal (pedido do usuário, 2026-12-16)
    1201: ("own", _("P.ATQ e S.ATQM +10 por nível, pelo P.ATQ ou S.ATQM na hora do golpe (só nos golpes de quem "
                    "gravou)"), None),
    1227: ("own", _("FEI +2 por nível, ou mais com o C.Mais do Cardeal: ATQM e S.ATQM no dano mágico (só nos golpes de "
                    "quem gravou; sem contar o que o FEI soma na fórmula da habilidade)"), None),
    1228: ("own", _("POD, CRV e CON +2 por nível, ou mais com o C.Mais do Cardeal: ATQ, P.ATQ e T.CRIT, e S.ATQM no dano "
                    "mágico (só nos golpes de quem gravou; sem contar o que o POD soma na fórmula da habilidade)"), None),
}


def _blessing(g, t, info, v):
    return g.trait(t, info, v if v and v > 5 else 10 * (v or 0))


# a conta pelos atributos e equipamentos de quem gravou: efst -> função(medidor, t, golpe, val1) -> % ou None. Os
# valores de val1 foram medidos nas gravações: o Guerreiro e a Bênção da Natureza mandam o próprio bônus (10, 50), o
# Mago manda o nível (5 = +10), os Elementos e a Reencarnação mandam a porcentagem (20, 25)
OWN = {953: lambda g, t, info, v: g.flat(t, info, 100),
       1378: _blessing,
       1357: lambda g, t, info, v: g.trait(t, info, v or 0) if info["phys"] else None,
       1358: lambda g, t, info, v: g.trait(t, info, 2 * (v or 0)) if info["magic"] else None,
       1359: lambda g, t, info, v: g.element_pct(t, info, v or 20),
       1365: lambda g, t, info, v: g.reach(t, info, v or 25),
       1201: lambda g, t, info, v: g.trait(t, info, 10 * (v or 5)),
       1227: lambda g, t, info, v: g.religio(t, info, v),
       1228: lambda g, t, info, v: g.benedictum(t, info, v),
       meter.RING_EFST: lambda g, t, info, v: g.ring(t, info, v)}


class _Own:
    """O ganho dos efeitos de OWN nos golpes de quem gravou (o medidor só é montado no primeiro que precisar)."""

    def __init__(self, c, x, key, boss):
        self.c, self.key, self.boss, self._gauge = c, key, boss, None

    def gain(self, efst, h, info, v):
        """("mul", %) ou None."""
        if h.src != self.c.me or h.raw != h.src or not (info["phys"] or info["magic"]):
            return None
        if self._gauge is None:
            gearstats.start()
            e = self.c.entities.get(self.key)
            el = dd.boss_element(self.c, self.key)
            self._gauge = gearstats.Gauge(self.c, e.job if e else 0, el[0] if el else None, self.boss)
        pct = OWN[efst](self._gauge, h.t, info, v)
        return _mul(pct) if pct and pct > 0 else None


def waiting():
    """A lista de itens do jogo (os bônus dos equipamentos) ainda está carregando?"""
    return gearstats.loading()


def _gain(own, efst, fn, h, info, v, boss):
    """O que um efeito fez num golpe: pela conta de quem gravou quando dá, ou pela regra fixa."""
    if efst in OWN:
        got = own.gain(efst, h, info, v)
        if got is not None or fn is None:
            return got
    return fn(info, v, boss) if fn is not None else None


NAME = {1142: None}          # nomes vêm de meter.status_name (com o nome do simulador, ex.: Cometa)

# Áreas no chão do Mestre Elemental. O replay não traz status de quem está em cima: vale a posição de cada um no
# instante do golpe. Chave = −skill (não colide com os ids de status). "src": vale para quem bate de dentro da área;
# "dst": para o alvo que está em cima dela. Valores do rAthena (battle_attr_fix), na mesma parcela do elemento em
# que entram Pólen e Cometa: Vulcão/Dilúvio/Furacão somam para o atacante; cada Insígnia abre o alvo para o
# elemento que vence o dela (Terra → fogo, Fogo → água, Água → vento, Vento → terra).
FIELD_PCT = (10, 14, 17, 19, 20)
INSIGNIA_PCT = 50
AREAS = {-285: ("src", "Fire"), -286: ("src", "Water"), -287: ("src", "Wind"),
         -2468: ("dst", "Fire"), -2465: ("dst", "Water"), -2466: ("dst", "Wind"), -2467: ("dst", "Earth")}
AREA_KIND = _("Área no chão")


SKILL_NAMED = {1378: 5448}    # o ícone se chama Bênção do Espírito Animal; a skill, que todos conhecem, Bênção da Natureza


def effect_name(key):
    """Nome de um efeito: status (id positivo) ou área no chão (−skill)."""
    if key in SKILL_NAMED:
        return meter.skill_name(SKILL_NAMED[key])
    return meter.skill_name(-key) if key < 0 else meter.status_name(key)


def area_pct(key, level):
    if AREAS[key][0] == "dst":
        return INSIGNIA_PCT
    return FIELD_PCT[max(1, min(level or 5, 5)) - 1]


def area_rule(key, level):
    side, el = AREAS[key]
    name = dd.ELEMENT_PT.get(el, el).lower()
    if side == "src":
        return _("+%d%% no dano de %s de quem bate de dentro da área (rAthena)") % (area_pct(key, level), name)
    return _("+%d%% no dano de %s no alvo que está em cima dela (rAthena)") % (area_pct(key, level), name)


def live_areas(c, x):
    """{chave: áreas que estiveram no chão durante a luta}."""
    out = {}
    for key in AREAS:
        areas = c.areas_of(-key, x.start, x.end)
        if areas:
            out[key] = areas
    return out


def area_bonus(c, live, info, h):
    """[(chave, quem pôs a área, bônus em %)] das áreas que valem neste golpe."""
    out = []
    for key, areas in live.items():
        side, el = AREAS[key]
        if info["el"] != el:
            continue
        if side == "src":
            e = c.entities.get(h.raw)
            if h.raw != h.src and e is not None and e.kind != "pc":
                continue                         # golpe de invocação: a posição dela não se vê
            pos = c.pos_at(h.src, h.t)
        else:
            pos = c.pos_at(h.dst_raw, h.t)
        a = next((a for a in areas if c.in_area(a, pos, h.t)), None)
        if a is not None:
            out.append((key, c.resolve(a["src"]), area_pct(key, a["level"])))
    return out


def area_uptime(c, x, key, areas, player=None):
    """[(início, fim)] em que a área valia: o chefe em cima dela (Insígnias) ou, nas de atacante, o jogador
    escolhido dentro dela (sem jogador escolhido: a área no chão)."""
    if AREAS[key][0] == "dst":
        return [sp for p in x.phases for sp in c.inside_spans(areas, p["aid"], p["start"], p["end"])]
    if player:
        return c.inside_spans(areas, player, x.start, x.end)
    return [sp for a in areas for sp in c.area_spans(a)]


# Corpo a corpo ou de longe, como no rAthena (battle_range_type): alcance menor que 5 é corpo a corpo e alcance
# negativo é o da arma (corpo a corpo, menos nas skills de arco e de arma de fogo e nas do Animista, que a calculadora
# do latam-tools põe como de longe). Algumas fogem da regra: chegam de longe mas contam como corpo a corpo (a
# calculadora concorda no Impacto Brutal, Revoada Sombria, Avanço Sísmico e Salto Revés) ou o contrário.
LONG_WEAPON = ("AC_", "HT_", "SN_", "RA_", "WH_", "MA_", "GS_", "RL_", "NW_", "SH_")
ALWAYS_SHORT = {"NJ_KIRIKAGE", "DK_SERVANT_W_PHANTOM", "SHC_SAVAGE_IMPACT", "SHC_FATAL_SHADOW_CROW", "MT_RUSH_QUAKE",
                "ABC_UNLUCKY_RUSH", "MH_THE_ONE_FIGHTER_RISES"}
ALWAYS_LONG = {"KN_BRANDISHSPEAR", "ML_BRANDISH", "SR_RAMPAGEBLASTER", "NW_THE_VIGILANTE_AT_NIGHT",
               "BO_ACIDIFIED_ZONE_WATER_ATK", "BO_ACIDIFIED_ZONE_FIRE_ATK", "BO_ACIDIFIED_ZONE_GROUND_ATK",
               "BO_ACIDIFIED_ZONE_WIND_ATK"}


def melee(skill):
    """O golpe desta skill conta como corpo a corpo (vale a Garra Sombria, não o Esporo)? Ataque básico: sim."""
    if not skill:
        return True
    sk = dd.SKILL_DB.get(str(skill)) or {}
    name = sk.get("n") or ""
    if name in ALWAYS_SHORT or name in ALWAYS_LONG:
        return name in ALWAYS_SHORT
    rng = sk.get("r", 1) or 0
    if rng < 0:                                  # o alcance da arma (Firmamento: −9, Golpe Fulminante: −1)
        return not name.startswith(LONG_WEAPON)
    return rng < 5


def classify(x, h):
    """Tipo do golpe: físico/mágico, corpo a corpo e elemento (como o Dedo Duro vê)."""
    sk = (dd.SKILL_DB.get(str(h.skill)) or {}) if h.skill else {}
    kind = sk.get("t", "W") if h.skill else "W"
    el = dd.hit_element(h.skill)
    if el == "Weapon":
        el = dd.weapon_element(x, h.src, h.t) if h.raw == h.src else None
    return dict(phys=kind == "W", magic=kind == "M", short=kind == "W" and melee(h.skill), el=el,
                crit=bool(h.crit))


def _spans(c, aid, efst):
    return sorted((s, e, c.status_val.get((a, ef, s))) for a, ef, s, e in c.statuses(aid) if ef == efst)


def lex_applications(c, x):
    """Cada Lex Aeterna posta no chefe e o que houve com ela: [dict(t, src, skill, hit, end)] em ordem de tempo.
    Cada aplicação no chefe dobra o próximo golpe com dano nele: `hit` é esse golpe. Sem golpe, `end` diz por quê:
    "replaced" (outra Lex foi posta antes do próximo golpe: não acumula, e o golpe fica com a mais nova, como no
    crédito de dano), "off" (o status desligou sem golpe à vista: gasta fora da tela) ou "left" (ficou pendente até
    o fim). `src`: quem lançou (None quando só o status apareceu, sem o uso da skill à vista).

    A aplicação é o uso da skill no chefe (Lex Aeterna, Vituperatum) ou o status ligando sem uso visto. Não dá para
    usar só o status: com o Cardeal lançando várias por segundo, o jogo liga o status uma vez e só desliga no fim da
    sequência, embora cada Lex seja gasta pelo golpe seguinte (no replay de 4 min, 2 trechos de status e 21 Lex
    gastas, cada uma até ~200 ms depois do uso). Lex de novo num alvo que ainda tem uma não acumula."""
    aids = set(x.boss_aids)
    apps = [dict(t=u[0], src=u[2], skill=u[4], target=u[3], hit=None, end="left")
            for u in c.uses if u[4] in LEX_SKILLS and u[3] in aids]
    events = [(a["t"], 0, a) for a in apps]
    seen = {(a["t"], a["target"]) for a in apps}
    for a, ef, s, e in c.statuses():
        if ef == LEX and a in aids:
            if not any(abs(s - t) <= 300 and a == b for t, b in seen):
                app = dict(t=s, src=None, skill=None, target=a, hit=None, end="left")
                apps.append(app)
                events.append((s, 0, app))
            events.append((e, 2, None))              # o status desligou: a Lex foi gasta (talvez fora da tela)
    events += [(h.t, 1, h) for h in x.hits if h.dmg > 0]
    events.sort(key=lambda e: (e[0], e[1]))          # no mesmo ms: uso, golpe e só depois o status desligando
    # as fases do chefe nunca estão vivas juntas: uma Lex pendente vale para a luta
    pending = None
    for _t, kind, obj in events:
        if kind == 0:
            if pending is not None:
                pending["end"] = "replaced"
            pending = obj
        elif kind == 2:
            if pending is not None:
                pending["end"] = "off"
            pending = None
        elif pending is not None:
            pending["hit"], pending["end"] = obj, None
            pending = None
    apps.sort(key=lambda a: a["t"])
    return apps


def lex_consumed(c, x):
    """Golpes (id) que gastaram uma Lex Aeterna (ver lex_applications)."""
    return {id(a["hit"]) for a in lex_applications(c, x) if a["hit"] is not None}


def fight(c, key, rng=None, player=None):
    """Contribuição de cada efeito numa luta contra `key` (todos os jogadores ou só `player`).
    Devolve (linhas, dano total considerado)."""
    if not any(h.out and h.dst == key and an._in(rng, h.t) for h in c.hits):
        return [], 0
    x = dd.Ctx(c, key, rng, judge=True)       # sem o fim em que o grupo já não lutava: ele derrubava o tempo ativo
    e = c.entities.get(key)
    boss = bool(e and (e.boss or c.is_mvp(key)))
    hits = [h for h in x.hits if player is None or h.src == player]
    total = sum(h.dmg for h in hits)
    contrib, affected, n = collections.Counter(), collections.Counter(), collections.Counter()
    spans = {}

    def active(aid, efst, t):
        k = (aid, efst)
        if k not in spans:
            spans[k] = _spans(c, aid, efst)
        return next((v for s, e_, v in spans[k] if s <= t < e_), False)
    given = {}

    def given_on(aid, efst, t):                     # buff dado por alguém do grupo (Animista)
        k = (aid, efst)
        if k not in given:
            given[k] = given_spans(c, x, aid, efst)
        return next((v for s, e_, v, _w in given[k] if s <= t < e_), False)
    lex_hits = lex_consumed(c, x)
    live = live_areas(c, x)
    own = _Own(c, x, key, boss)
    for h in hits:
        if h.dmg <= 0:
            continue
        info = classify(x, h)
        ele, mul = {}, {}
        for efst, (where, _rule, fn) in EFFECTS.items():
            if where == "own" and h.src != c.me:
                continue
            if where in ("given", "own"):
                v = given_on(h.src, efst, h.t)
            else:
                v = active(h.dst_raw if where == "boss" else h.src, efst, h.t)
            if v is False:
                continue
            r = _gain(own, efst, fn, h, info, v, boss)
            if r is None:
                continue
            (ele if r[0] == "ele" else mul)[efst] = r[1]
        for akey, _who, b in area_bonus(c, live, info, h):
            ele[akey] = b
        base = 100.0 + sum(ele.values())
        for efst, b in ele.items():
            contrib[efst] += h.dmg * b / base
            affected[efst] += h.dmg
            n[efst] += 1
        for efst, b in mul.items():
            contrib[efst] += h.dmg * b / (100.0 + b)
            affected[efst] += h.dmg
            n[efst] += 1
        if id(h) in lex_hits:               # Lex Aeterna: este golpe veio dobrado
            contrib[LEX] += h.dmg / 2.0
            affected[LEX] += h.dmg
            n[LEX] += 1
    rows = []
    wins = [w for p in x.phases for w in p["win"]]
    win_ms = dd._total(wins) or 1
    for efst in set(EFFECTS) | {LEX}:
        where = EFFECTS[efst][0] if efst in EFFECTS else "boss"
        if where == "boss":
            on = [(s, e_) for p in x.phases for s, e_, _v in _spans(c, p["aid"], efst)]
        elif where == "own":                # só de quem gravou: com outro jogador escolhido, nada a estimar
            on = ([(s, e_) for s, e_, _v, _w in given_spans(c, x, c.me, efst)] if player in (None, c.me) else [])
        elif where == "given":
            on = [(s, e_) for a in ([player] if player else x.party) for s, e_, _v, _w in given_spans(c, x, a, efst)]
        else:
            on = [(s, e_) for a in ([player] if player else x.party) for s, e_, _v in _spans(c, a, efst)]
        up = dd._total(dd._intersect(dd._merge(on), wins)) / float(win_ms) if on else 0.0
        rule = EFFECTS[efst][1] if efst in EFFECTS else _("dobra o próximo golpe depois de cada uso (golpes dobrados: %d)") % n[efst]
        if not on and not contrib[efst]:
            used = efst == dd.VOLCANIC_ASH and any(u[4] == dd.ASH_SKILL and x.start - 5000 <= u[0] <= x.end
                                                   for u in c.casts)
            if not used:
                continue
            rule = _("usada, mas o status nunca apareceu no chefe: imune")
        if where != "boss" and not up and not contrib[efst]:
            continue            # um buff de outra hora da gravação
        if efst == LEX:
            up = None           # o status fica ligado na sequência inteira de Lex: "ativo" não diz nada aqui
        rows.append(dict(key=efst, efst=efst, name=effect_name(efst), where=where, rule=rule,
                         uptime=up, affected=affected[efst], contrib=contrib[efst], hits=n[efst],
                         share=contrib[efst] / float(total) if total else 0.0))
    for akey, areas in live.items():
        on = area_uptime(c, x, akey, areas, player)
        up = dd._total(dd._intersect(dd._merge(on), wins)) / float(win_ms) if on else 0.0
        rows.append(dict(key=akey, efst=akey, name=effect_name(akey), kind_txt=AREA_KIND,
                         where="boss" if AREAS[akey][0] == "dst" else "me",
                         rule=area_rule(akey, max(a["level"] for a in areas)), uptime=up, affected=affected[akey],
                         contrib=contrib[akey], hits=n[akey], share=contrib[akey] / float(total) if total else 0.0))
    # Prisão de Teia: só o reconhecimento. A skill não pode ser usada em várias instâncias; lá o efeito só aparece
    # pelo autocast do Arco de Trepadeira. A leitura fica para esse caso, sem medir quanto ela rende.
    web_on = [(s, e_) for p in x.phases for s, e_, _v in _spans(c, p["aid"], WEB)]
    web_used = sum(1 for u in c.uses if u[4] == WEB_SKILL and x.start - 5000 <= u[0] <= x.end)
    if web_on or web_used:
        rule = (_("o próximo golpe de fogo sai dobrado e a teia some (rAthena)") if web_on
                else _("usada %d vez(es), mas o status não apareceu no chefe") % web_used)
        up = dd._total(dd._intersect(dd._merge(web_on), wins)) / float(win_ms) if web_on else 0.0
        rows.append(dict(key=WEB, efst=WEB, name=meter.status_name(WEB), where="boss", rule=rule, uptime=up,
                         affected=0, contrib=0, hits=0, share=0.0))
    rows.sort(key=lambda r: -r["contrib"])
    return rows, total


# --- dano creditado a cada jogador ------------------------------------------------------------------------------

# skills que põem cada efeito no chefe (data/efst.json, do rAthena); o Avanço Sísmico deixa um status no chefe
# (1402) que o rAthena não liga à skill
APPLY_SKILLS = {1402: (5296,)}
APPLY_WINDOW = (4000, 300)    # quem usou a skill até 4 s antes (ou 0,3 s depois) de o status aparecer no chefe


def _apply_skills(efst):
    if efst in APPLY_SKILLS:
        return set(APPLY_SKILLS[efst])
    return set((meter.EFST.get(str(efst)) or {}).get("s") or ())


def appliers(c, x, efst):
    """[(início, fim, quem pôs ou None)] dos trechos de um efeito no chefe: quem usou a skill que põe o efeito
    logo antes de ele aparecer (uso, conjuração ou golpe da skill). Sem o uso à vista, o único do grupo cuja classe
    tem a skill: o Pólen nasce quando o chefe pisa no Florescer, que o Magus pôs bem antes (num Betelgeuse de amigo
    os 81M do Pólen ficavam "sem dono" e o Magus, com 4 mil)."""
    sk = _apply_skills(efst)
    acts = sorted([(u[0], u[2]) for u in c.uses if u[4] in sk] + [(u[0], u[2]) for u in c.casts if u[4] in sk]
                  + [(h.t, h.src) for h in c.hits if h.out and h.skill in sk])
    able = [a for a in x.party if dd.JOB_SKILLS.get(dd.job_id(c, a), set()) & sk]
    before, after = APPLY_WINDOW
    out = []
    for p in x.phases:
        for s, e, v in _spans(c, p["aid"], efst):
            who = None
            for t, a in acts:
                if s - before <= t <= s + after:
                    who = a
            if who is None and len(able) == 1:
                who = able[0]
            out.append((s, e, who, v))
    return out


def given_spans(c, x, aid, efst):
    """[(início, fim, val1, quem deu)] de um buff que outro jogador põe em `aid` (Chuva de Mariscos, Despertar, Bênção
    da Natureza, os do Asceta): quem usou a skill que põe o buff logo antes de ele aparecer (de preferência nele); sem
    o uso à vista, o único membro do grupo cuja classe tem a skill. Só fica o que veio de alguém do grupo.

    Um buff de grupo chega como um uso de cada membro nele mesmo, então o uso em si próprio só diz quem deu se a classe
    dele tem a skill (o Despertar do Balaio de Gato e a Chuva de Mariscos iam para quem recebeu, não para o Animista).
    No Anel dos Nibelungos, o val1 vira o bônus sorteado."""
    sk, acts, casts, able, seen = _given_base(c, x, efst)
    party = set(x.party)
    before, after = APPLY_WINDOW

    def giver(s):
        near = [(t, a, tgt) for t, a, tgt in acts if s - before <= t <= s + after]
        for found in ([a for _t, a, tgt in near if tgt == aid and a != aid],
                      [a for t, a in casts if s - before <= t <= s + after],
                      [a for _t, a, tgt in near if tgt == aid and a in able],
                      [a for _t, a, _g in near if a in able]):
            if found:
                return found[-1]
        if len(able) == 1:
            return able[0]
        return near[-1][1] if near and not able else None
    out = []
    spans = _spans(c, aid, efst)
    if efst == meter.RING_EFST:
        spans = [(s, e, c.ring_val.get((aid, s))) for s, e, _v in spans]
    if efst in GROUP_MS and aid != c.me:
        # o status nos outros só chega para parte do grupo, e às vezes sem o fim (quem saiu da tela ficava "com
        # Despertar" por minutos): o uso nele diz que recebeu, e o tempo é o do mesmo lançamento em quem mostrou o
        # status (ou o da skill no nível máximo)
        spans = [(s, min(e, s + GROUP_MS[efst]), v) for s, e, v in spans]
        for t, _a, tgt in acts:
            if tgt != aid or any(abs(s - t) <= 1000 for s, _e, _v in spans):
                continue
            ms = max([full for s, full in seen if abs(s - t) <= 1000], default=GROUP_MS[efst])
            end = min([t + ms] + [d for d, _b in x.dead_at(aid) if d > t])
            spans.append((t, end, None))
        spans.sort(key=lambda sp: sp[:2])
    for s, e, v in spans:
        who = giver(s)
        if who in party:
            out.append((s, e, v, who))
    return out


# buffs que o Animista lança no grupo todo: efst -> duração no nível máximo (Chuva de Mariscos, Despertar do Balaio de
# Gato; medidas em gravações de 2026-12-14)
GROUP_MS = {920: 180000, 953: 12000}


def _given_base(c, x, efst):
    """(skills, usos, conjurações, quem do grupo tem a skill, [(início, duração)] do status em quem mostrou) de um
    buff dado por outro, uma vez por luta olhada."""
    memo = x.__dict__.setdefault("given_memo", {})
    got = memo.get(efst)
    if got is None:
        sk = _apply_skills(efst)
        seen = []
        if efst in GROUP_MS:
            seen = [(s, min(e - s, GROUP_MS[efst])) for a, ef, s, e in c.statuses() if ef == efst]
        got = memo[efst] = (sk, sorted((u[0], u[2], u[3]) for u in c.uses if u[4] in sk),
                            sorted((u[0] + (u[5] or 0), u[2]) for u in c.casts if u[4] in sk),
                            [a for a in x.party if dd.JOB_SKILLS.get(dd.job_id(c, a), set()) & sk], seen)
    return got


def credit(c, key, rng=None):
    """Dano creditado a cada jogador numa luta contra `key`: a parte do dano que é dele (os golpes dele sem os
    efeitos dos outros) mais o que os efeitos que ele pôs renderam nos golpes de todo mundo.

    Num golpe com vários efeitos, o ganho (dano − dano sem nenhum) é dividido entre eles pelo peso de cada
    multiplicador (log): Lex ×2 e Pólen ×2 no mesmo golpe ficam com metade do ganho cada. Assim nada é contado
    duas vezes e tudo soma 100% do dano. Devolve (linhas, dano total); linha: aid (None = quem pôs não aparece no
    replay), own, via {efeito: dano}, total."""
    import math
    if not any(h.out and h.dst == key and an._in(rng, h.t) for h in c.hits):
        return [], 0
    x = dd.Ctx(c, key, rng, judge=True)
    e = c.entities.get(key)
    boss = bool(e and (e.boss or c.is_mvp(key)))
    boss_fx = {efst: appliers(c, x, efst) for efst, (where, _r, _f) in EFFECTS.items() if where == "boss"}
    lex_hits = lex_consumed(c, x)
    lex_uses = sorted((u[0], u[2]) for u in c.uses if u[4] in LEX_SKILLS and u[3] in x.boss_aids)
    live = live_areas(c, x)
    me_spans = {}
    mine = _Own(c, x, key, boss)
    own, via = collections.Counter(), collections.defaultdict(collections.Counter)
    total = 0
    for h in x.hits:
        if h.dmg <= 0:
            continue
        total += h.dmg
        info = classify(x, h)
        ele, mul = [], []
        for efst, (where, _rule, fn) in EFFECTS.items():
            if where == "boss":
                on = [(who, v) for s, e_, who, v in boss_fx[efst] if s <= h.t < e_]
                if not on:
                    continue
                who, v = on[-1]
            else:
                if where == "own" and h.src != c.me:
                    continue
                k = (h.src, efst)
                if k not in me_spans:           # "me": buff no próprio jogador (ex.: Investida do Engenheiro);
                    me_spans[k] = (given_spans(c, x, h.src, efst) if where in ("given", "own")   # quem deu
                                   else [(s, e_, vv, h.src) for s, e_, vv in _spans(c, h.src, efst)])
                on = next(((vv, w) for s, e_, vv, w in me_spans[k] if s <= h.t < e_), None)
                if on is None:
                    continue
                v, who = on
            r = _gain(mine, efst, fn, h, info, v, boss)
            if r is not None:
                (ele if r[0] == "ele" else mul).append((efst, who, r[1]))
        ele += area_bonus(c, live, info, h)     # áreas no chão: o crédito vai para quem pôs a área
        factors = []                            # (efeito, quem, multiplicador)
        sum_ele = sum(b for _e, _w, b in ele)
        if sum_ele:
            whole = (100.0 + sum_ele) / 100.0   # os de elemento somam numa parcela só e dividem o log dela
            factors += [(ef, who, whole ** (b / sum_ele)) for ef, who, b in ele]
        factors += [(ef, who, (100.0 + b) / 100.0) for ef, who, b in mul]
        if id(h) in lex_hits:
            prev = [w for t, w in lex_uses if t <= h.t]
            factors.append((LEX, prev[-1] if prev else None, 2.0))
        f_all = 1.0
        for _e, _w, m in factors:
            f_all *= m
        base = h.dmg / f_all
        own[h.src] += base
        if f_all > 1:
            gain, ln_all = h.dmg - base, math.log(f_all)
            for ef, who, m in factors:
                via[who][ef] += gain * math.log(m) / ln_all
    rows = []
    for aid in set(own) | set(via):
        v = dict(via.get(aid) or {})
        rows.append(dict(aid=aid, own=own.get(aid, 0.0), via=v, total=own.get(aid, 0.0) + sum(v.values())))
    rows.sort(key=lambda r: -r["total"])
    return rows, total
