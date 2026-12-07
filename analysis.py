"""Analises sobre os eventos guardados pelo Combat (mesmas contas do Ragna Recap /
ragreplaystats: por jogador, por monstro, habilidades do monstro, janela de DPS).

Todas as funcoes recebem um intervalo `rng` = (t0, t1) em ms do replay (inclusivo)
e devolvem listas de dicts prontas para tabela/grafico.
"""

import collections
import math
import weakref

import meter
import rrf
from i18n import _

_MONSTERS = {}                # monsters(): {"c": a gravação (ref. fraca), "sig": o estado dela, (rng, group): linhas}
_SAME = {}                    # contas da gravação parada (golpes do recorte, golpes finais, jogadores): ver _same


def _in(rng, t):
    return rng is None or rng[0] <= t <= rng[1]


def _same(c):
    """O lugar das contas guardadas enquanto a gravação e os nomes não mudam. O Resumo e o cabeçalho da análise pedem
    as mesmas várias vezes (os golpes do recorte saíam 7 vezes ao abrir, cada uma varrendo os ~250 mil golpes de um
    replay grande). Ao vivo a gravação muda a todo instante e isto só recomeça vazio."""
    sig = (c.version, len(c.hits), c.names_stamp())
    m = _SAME
    if m.get("c") is None or m["c"]() is not c or m.get("sig") != sig or len(m) > 40:
        m.clear()
        m.update(c=weakref.ref(c), sig=sig)
    return m


def _rkey(rng):
    return tuple(rng) if rng is not None else None


def out_hits(c, rng):
    m = _same(c)
    key = ("out", _rkey(rng))
    hs = m.get(key)
    if hs is None:
        if rng is None:
            hs = [h for h in c.hits if h.out]
        else:
            lo, hi = rng
            hs = [h for h in c.hits if h.out and lo <= h.t <= hi]
        m[key] = hs
    return list(hs)


def in_hits(c, rng):
    m = _same(c)
    key = ("in", _rkey(rng))
    hs = m.get(key)
    if hs is None:
        if rng is None:
            hs = [h for h in c.hits if not h.out]
        else:
            lo, hi = rng
            hs = [h for h in c.hits if not h.out and lo <= h.t <= hi]
        m[key] = hs
    return list(hs)


def _mob_key(h, group):
    return h.dst if group else h.dst_raw


def player_level(c, aid):
    """Nível de base de um jogador: o de quem grava pela sessão e pelas subidas; o dos outros pela lista do grupo
    ou pelo pacote de aparecer. None se não se sabe."""
    if aid == c.me:
        ups = getattr(c, "level_ups", None)
        return ups[-1][1] if ups else (c.session.base_level or None)
    p = (getattr(c, "party_info", None) or {}).get(aid) or {}
    look = (getattr(c, "looks", None) or {}).get(aid) or {}
    return p.get("level") or look.get("level") or None


_VIEWS = {}                   # (letra da posição, desenho) -> item, da lista de itens do jogo


def view_item(letter, view):
    """O item do jogo com esse desenho na posição (t topo, m meio, l baixo, r capa), ou None. Vários itens dividem
    o mesmo desenho: vale o primeiro, como na aba Visuais."""
    if not view:
        return None
    if not _VIEWS:
        _VIEWS[None] = None                          # marca de "já tentou"
        try:
            import gamecache
            import xp
            path = xp._iteminfo_path()
            info = gamecache.items(path) if path else {}
            classnum, slots = info.get("classnum") or {}, info.get("slots") or {}
            for item in sorted(slots):
                for ch in slots[item]:
                    _VIEWS.setdefault((ch, classnum.get(item)), item)
        except (OSError, ValueError, KeyError, IndexError, ImportError):
            pass
    return _VIEWS.get((letter, view))


LOOK_ROWS = (("weapon", "Arma", None), ("shield", "Escudo", None), ("head_top", "Chapéu de cima", "t"),
             ("head_mid", "Chapéu do meio", "m"), ("head_bottom", "Chapéu de baixo", "l"), ("robe", "Capa", "r"))


def player_profile(c, aid):
    """[dict(key, value)] do que o replay diz de um jogador: classe, nível, sexo, clã e cargo, grupo, mapa, o que
    está vestindo (arma e escudo pelo item, chapéus e capa pelo desenho) e a Redenção."""
    rows = []

    def add(key, value):
        if value not in (None, ""):
            rows.append(dict(key=_(key), value=value))

    look = (getattr(c, "looks", None) or {}).get(aid) or {}
    party = (getattr(c, "party_info", None) or {}).get(aid) or {}
    named = (getattr(c, "name_info", None) or {}).get(aid)
    add("Classe", job_of(c, aid))
    lv = player_level(c, aid)
    add("Nível de base", "%d" % lv if lv else None)
    if look.get("sex") in (0, 1):
        add("Sexo", _("masculino") if look["sex"] == 1 else _("feminino"))
    if named:
        grp, guild, pos, _title = named
        add("Clã", guild or None)
        add("Cargo no clã", pos or None)
        add("Grupo", grp or None)
    elif look.get("guild"):
        add("Clã", _("clã nº %d") % look["guild"])
    if party:
        state = _("online") if party.get("online") else _("offline")
        if party.get("leader"):
            state += " · " + _("líder do grupo")
        add("No grupo", state)
        add("Mapa", party.get("map") or None)
    for key, label, letter in LOOK_ROWS:
        v = look.get(key)
        if not v:
            continue
        item = v if letter is None else view_item(letter, v)
        add(label, meter.item_name(item) if item else _("desenho %d") % v)
    links = c.devotion_links() if hasattr(c, "devotion_links") else {}
    name = meter.skill_name(255)
    if aid in links:
        mine = links[aid]
        add(name, _("protegeu %d jogador(es) na gravação") % len(mine))
    got = [(g, sum(e - s for s, e in sp)) for g, t in links.items() for a, sp in t.items() if a == aid]
    if got:
        add(_("Protegido pela %s") % name, ", ".join("%s (%s)" % (c.name_of(g), _dur(ms)) for g, ms in got))
    return rows


def player_look(c, aid):
    """(visual, itens vestidos) de um jogador para o guarda-roupa (sprites.look_at), ou None sem o que desenhar: quem
    grava pelo começo da gravação e pelo que veste agora; os outros pelo pacote com que apareceram na tela (classe,
    sexo, cabelo, cores, chapéus, capa, arma e escudo)."""
    if aid == c.me:
        look = getattr(c.session, "look", None)
        return (dict(look), dict(c.worn_at(c.now))) if look else None
    e = c.entities.get(aid)
    lk = (getattr(c, "looks", None) or {}).get(aid)
    if e is None or e.kind != "pc" or not lk or lk.get("sex") not in (0, 1):
        return None
    return dict(job=e.job, option=getattr(e, "option", 0) or 0, sex=lk["sex"], hair=lk.get("hair") or 1,
                hair_color=lk.get("hair_color") or 0, cloth_color=lk.get("cloth_color") or 0,
                low=lk.get("head_bottom") or 0, top=lk.get("head_top") or 0, mid=lk.get("head_mid") or 0,
                robe=lk.get("robe") or 0, weapon=lk.get("weapon") or 0, shield=lk.get("shield") or 0), {}


def player_card(c, aid):
    """O que a gravação diz de um jogador, para a faixa dele na aba Dano do widget (o usuário, 2026-12-05: "sprite,
    nível, nome da guilda, arma e escudo e o nome dos visuais"): dict(job, level, guild (o nome do clã; "clã nº N"
    quando o jogo só mandou o número; "" sem clã), weapon e shield (os nomes dos itens, ou ""), visuals (os nomes
    do que aparece nele na cabeça, em cima, no meio e embaixo, e nas costas, sem repetir)). De quem grava vale o que
    ele veste agora (o visual na frente do equipamento comum); dos outros, o pacote com que apareceram na tela: a
    arma e o escudo de quem já estava na tela quando a gravação começou só chegam quando ele troca ou reaparece."""
    named = (getattr(c, "name_info", None) or {}).get(aid)
    look = (getattr(c, "looks", None) or {}).get(aid) or {}
    visuals = []

    def name(item):
        return (meter.item_name(item) if item else "") or ""

    def add(item):
        text = name(item)
        if text and text not in visuals:
            visuals.append(text)
    if aid == c.me:
        worn = c.worn_at(c.now)

        def pick(*bits):
            it = next((worn[b] for b in bits if b in worn), None)
            return it.item_id if it is not None else None
        weapon, shield = name(pick(2)), name(pick(32))
        for bits in ((1024, 256), (2048, 512), (4096, 1), (8192, 4)):
            add(pick(*bits))
    else:
        weapon, shield = name(look.get("weapon")), name(look.get("shield"))
        for key, _label, letter in LOOK_ROWS:
            if letter is not None and look.get(key):
                add(view_item(letter, look[key]))
    if shield == weapon:
        shield = ""                                # arma de duas mãos: o mesmo item nas duas
    guild = (named[1] if named else "") or ""
    if not guild and aid != c.me and look.get("guild"):
        guild = _("clã nº %d") % look["guild"]
    return dict(job=job_of(c, aid), level=player_level(c, aid), guild=guild, weapon=weapon, shield=shield,
                visuals=visuals)


def job_of(c, aid):
    if aid == c.me:
        return meter.job_name(c.session.job)
    e = c.entities.get(aid)
    if e is None:
        return ""
    if e.kind == "pc":
        return meter.job_name(e.job)
    return {"homun": _("Homúnculo"), "merc": _("Mercenário"), "elem": _("Elemental"), "abr": "ABR",
            "bionic": _("Planta"), "mob": _("Invocação")}.get(e.kind, "")


def source_label(c, h):
    """Nome da skill, com a invocacao na frente quando nao foi o proprio jogador."""
    name = meter.skill_name(h.skill, meter.pretty_aegis(c.skill_aegis.get(h.skill)) if h.raw == c.me else None)
    if h.raw != h.src:
        e = c.entities.get(h.raw)
        if e is not None and e.kind not in ("unknown",):
            return "%s: %s" % (c.name_of(h.raw), name)
    return name


def killing_blows(c, rng=None):
    """AID morto -> (dono do ultimo golpe aliado antes da morte, quando morreu)."""
    m = _same(c)
    key = ("blows", _rkey(rng))
    out = m.get(key)
    if out is None:
        out = m[key] = _killing_blows(c, rng)
    return dict(out)


def _killing_blows(c, rng):
    last = {}
    out = {}
    deaths = sorted((t, aid) for aid, t in c.deaths.items() if _in(rng, t))
    if not deaths:
        return out
    pending = {aid: t for t, aid in deaths}
    for h in c.hits:
        if h.out and h.dst_raw in pending and h.t <= pending[h.dst_raw]:
            last[h.dst_raw] = h.src
    for t, aid in deaths:
        if aid in last:
            out[aid] = (last[aid], t)
    return out


def players(c, rng, dur_ms):
    """Uma linha por jogador no recorte (dano, DPS, golpes, abates, mortes...), do maior dano para o menor. Guardada
    enquanto a gravação e os nomes não mudam (o cabeçalho e o Resumo pedem a mesma); cada um recebe cópias."""
    m = _same(c)
    key = ("players", _rkey(rng), dur_ms)
    rows = m.get(key)
    if rows is None:
        rows = m[key] = _players(c, rng, dur_ms)
    return [dict(r) for r in rows]


def _players(c, rng, dur_ms):
    agg = {}
    for h in out_hits(c, rng):
        a = agg.get(h.src)
        if a is None:
            a = agg[h.src] = dict(aid=h.src, total=0, hits=0, crits=0, misses=0, max_hit=0, mobs=set(), times=[])
        a["times"].append(h.t)
        a["total"] += h.dmg
        a["hits"] += 1
        a["crits"] += h.crit
        a["misses"] += h.miss
        if h.dmg > a["max_hit"]:
            a["max_hit"] = h.dmg
        a["mobs"].add(h.dst)
    kills = collections.Counter(k for k, _t in killing_blows(c, rng).values())
    total = sum(a["total"] for a in agg.values()) or 1
    extra = players_extra(c, rng)
    rows = []
    for a in agg.values():
        x = extra.get(a["aid"]) or {}
        rows.append(dict(aid=a["aid"], name=c.name_of(a["aid"]), job=job_of(c, a["aid"]), me=a["aid"] == c.me,
                         level=player_level(c, a["aid"]),
                         total=a["total"], dps=a["total"] * 1000.0 / max(1, dur_ms), share=a["total"] / total,
                         adps=a["total"] * 1000.0 / meter.active_ms(sorted(a["times"])),
                         hits=a["hits"], crits=a["crits"], misses=a["misses"], max_hit=a["max_hit"],
                         crit_pct=(a["crits"] / float(a["hits"])) if a["hits"] else None,
                         mobs=len(a["mobs"]), kills=kills.get(a["aid"], 0), party=c.in_party(a["aid"]),
                         taken=x.get("taken", 0), deaths=x.get("deaths", 0), uses=x.get("uses", 0),
                         items=x.get("items", 0)))
    # quem é do grupo e não deu dano (suportes) também aparece: com o que usou, o que recebeu e as mortes
    for aid in sorted(set(c.party) - set(agg)):
        x = extra.get(aid) or {}
        e = c.entities.get(aid)
        if e is None or e.kind != "pc" or not (x.get("uses") or x.get("taken") or x.get("deaths") or x.get("items")):
            continue
        rows.append(dict(aid=aid, name=c.name_of(aid), job=job_of(c, aid), me=False, total=0, dps=0.0, share=0.0,
                         level=player_level(c, aid),
                         adps=None, hits=0, crits=0, misses=0, max_hit=None, crit_pct=None, mobs=0, kills=0,
                         party=True, taken=x.get("taken", 0), deaths=x.get("deaths", 0), uses=x.get("uses", 0),
                         items=x.get("items", 0)))
    rows.sort(key=lambda r: (-r["total"], -r["uses"]))
    return rows


def players_extra(c, rng):
    """{aid: dict(deaths, taken, uses (skills sem dano), items (itens usados))} de cada jogador no recorte."""
    out = collections.defaultdict(lambda: dict(deaths=0, taken=0, uses=0, items=0))
    for t, aid in c.death_log:
        if _in(rng, t):
            out[aid]["deaths"] += 1
    for h in in_hits(c, rng):
        out[h.dst]["taken"] += h.dmg
    for t, src, _raw, _dst, _skill in c.uses:
        if _in(rng, t):
            out[src]["uses"] += 1
    for t, aid, _item in getattr(c, "item_uses", ()):
        if _in(rng, t):
            out[aid]["items"] += 1
    return out


def support_uses(c, rng, aid):
    """Skills sem dano (buffs, curas, debuffs) que o jogador usou no recorte: [dict(skill, name, uses, targets)]."""
    agg = {}
    for t, src, _raw, dst, skill in c.uses:
        if src != aid or not _in(rng, t):
            continue
        a = agg.get(skill)
        if a is None:
            a = agg[skill] = dict(skill=skill, name=meter.skill_name(skill), uses=0, who=set())
        a["uses"] += 1
        if dst:
            a["who"].add(c.resolve(dst))
    rows = [dict(skill=a["skill"], name=a["name"], uses=a["uses"], targets=len(a["who"])) for a in agg.values()]
    rows.sort(key=lambda r: -r["uses"])
    return rows


def _cast_avg(c, rng, src_filter):
    acc = {}
    for t, src, raw, _dst, skill, ms in c.casts:
        if _in(rng, t) and src_filter(src, raw):
            a = acc.setdefault(skill, [0, 0])
            a[0] += 1
            a[1] += ms
    return {k: (v[1] / v[0] if v[0] else None) for k, v in acc.items()}


def player_skills(c, rng, aid, dur_ms):
    agg = collections.OrderedDict()
    for h in out_hits(c, rng):
        if h.src != aid:
            continue
        key = (h.raw, h.skill)
        a = agg.get(key)
        if a is None:
            a = agg[key] = dict(name=source_label(c, h), skill=h.skill, total=0, hits=0, multi=0, max_hit=0)
        a["total"] += h.dmg
        a["hits"] += 1
        a["multi"] += h.hits
        a["max_hit"] = max(a["max_hit"], h.dmg)
    casts = _cast_avg(c, rng, lambda src, raw: src == aid)
    total = sum(a["total"] for a in agg.values()) or 1
    rows = []
    for a in agg.values():
        rows.append(dict(a, avg=a["total"] / a["hits"], avg_multi=a["multi"] / a["hits"],
                         cast=casts.get(a["skill"]), share=a["total"] / total,
                         dps=a["total"] * 1000.0 / max(1, dur_ms)))
    rows.sort(key=lambda r: -r["total"])
    return rows


# HP dos chefes por dificuldade (calculadora da LATAM Tools; a base do medidor tem só o da dificuldade
# máxima). O replay não diz a dificuldade: ela é deduzida do dano (ver boss_hp) ou escolhida na análise.
BOSS_LEVELS = {20994: [(_("Selado"), 500000000), (_("Nível 1"), 800000000), (_("Nível 2"), 1100000000),
                       (_("Nível 3"), 1400000000), (_("Nível 4"), 1700000000), (_("Nível 5"), 2000000000)]}
# Aquila (Destruição da Aeronave): vida da wiki por dificuldade. A dificuldade vem da redução de dano do chefe
# no estado normal (Alívio: 10% Econômica, 50% Executiva, 80% Primeira Classe; 99% é o modo de defesa).
AQUILA = (21531, 21588)       # normal e em sobrecarga
for _mob in AQUILA:
    BOSS_LEVELS[_mob] = [(_("Econômica"), 300000000), (_("Executiva"), 500000000), (_("Primeira Classe"), 600000000)]
RELIEVE_LEVEL = {_mob: {10: 0, 50: 1, 80: 2} for _mob in AQUILA}
BOSS_USUAL = {20994: 1, 21531: 1, 21588: 1}   # o nível que os grupos costumam fazer (Betelgeuse: todos os abates)
# Pontuação da dificuldade anunciada na sala que só fecha com um nível de HP (dito por quem joga). Pontos por
# estrela de cada opção (browiki): Saúde 15, Ataque 20, Regeneração 30, Defesa 50, Armadilha 85; selada vale 0.
# 925 = tudo no máximo menos a Saúde, que fica selada; 675 = Saúde e Defesa seladas (Aliviar 0) e o resto no
# máximo, para matar com um golpe só. As outras pontuações (400, 600...) não dizem o HP, e num golpe só quase todo
# o dano é sobra: o dano também não diz.
POINTS_LEVEL = {20994: {925: 0, 675: 0}}
POINTS_BEFORE_MS = 60000      # o anúncio vem poucos segundos antes de o chefe aparecer
# Regeneração (fração do HP máx. por segundo). O replay não mostra o HP, mas nos abates o dano além do HP
# cresce com a duração da luta: ~0,8M/s no Nível 1 (~6% do HP por minuto), mais ~18M de overkill.
BOSS_REGEN = {20994: 0.001}
# Chefes com regeneração medida pelo Sentido (frações do HP máx.). Aquila na Executiva, em duas lutas com o HP lido
# muitas vezes (RagnarokReplay_0139 e 0154):
# - a cada 2 s, no relógio do próprio chefe, ele ganha 0,18% (`base`) em qualquer estado (normal, modo de defesa,
#   sobrecarga), mesmo apanhando;
# - na sobrecarga cada tique ganha mais 0,0405% (`ramp`) por tique já passado desde que ela ligou: nada a mais no
#   1º, +0,0405% no 2º, +0,081% no 3º... até 20 tiques (40 s, `ramp_ticks`); dali em diante +0,81%, quase 1% do HP
#   por tique com o normal. Cada sobrecarga recomeça do zero (como o dano dele, que cresce até ~40 s);
# - a quebra de defesa (os Tetra Vortex nele mesmo) não tira vida: na 0139, de 0 a 1,7M por quebra.
# As 8 leituras da 0154 (começada no meio, 74 s de sobrecarga) fecham com erro de até 0,23M (0,05% do HP), e a 0139
# (500M lidos antes do 1º golpe, 10 leituras, 5 quebras) morre no golpe certo. O modelo antigo (só em sobrecarga,
# 0,54%/s, e 4,4% por quebra) errava até 29M. A sobrecarga vem dos anúncios da sala (`room`), que chegam a qualquer
# distância: a troca de sprite só chega com ele à vista. Sem os anúncios (replay antigo), vale a forma (`form`).
# A curva usa a média contínua dos tiques (o relógio do chefe só é conhecido quando ele nasce à vista).
# A Primeira Classe ainda não tem leitura: vai com o dobro (`scale`; a luta de 24 min sem abate pede pelo menos
# isso, como já pedia); a Econômica, como a Executiva. `scale` é por dificuldade, na ordem de BOSS_LEVELS.
BOSS_MODEL = {_mob: dict(base=0.0018, ramp=0.000405, ramp_ticks=20, tick_ms=2000, scale=(1.0, 1.0, 2.0), form=21588,
                         room=True)
              for _mob in AQUILA}
# Chefes de vida conhecida que a base do programa não tem (a Juncea de Simulação: a Divine Pride diz 225.503.800, e
# o Sentido leu exatamente isso antes do 1º golpe na RagnarokReplay_0138). Ela se cura inteira com "Curar" (o pacote
# traz quanto: o meter guarda em mob_heals), então o dano até morrer passa muito da vida.
KNOWN_HP = {21533: 225503800}
# Fantasma de Amdarais (Glast Heim Infernal, o desafio): vida por dificuldade da wiki (hazyforest, instances:ogh_cm:
# 450M + 150M × nível, 2B no 10). Ele cura boa parte do dano que leva, então o dano visto passa muito da vida (2,3B
# sem morrer no nível 5): a dificuldade vem da fala do Oscar depois do abate ("vocês derrotaram ... na dificuldade
# N") ou da cura. Não há pacote de cura nem de HP: é um modelo, ajustado em 5 lutas (2 com a fala do Oscar). Num
# abate visto do começo, ~65% de cada golpe volta ~1 s depois (fecha os níveis 1 e 2–3 conhecidos); a cura parece
# crescer com a dificuldade (no nível 7, 93–99%), então sem abate (ou com a luta já em andamento) o programa só
# diz "no mínimo", com a cura de 95% (`frac_max`): o mínimo assim nunca passa do nível real nas lutas conhecidas.
# A Fantasma de Himmelmez sai no lugar dele com chance de 5% × o nível (dito por quem joga: 50% no nível 10). A wiki
# dá a mesma fórmula de vida e a mesma regeneração para o chefe da instância, e ela leva a mesma cura do Amdarais.
# O usuário (2026-11-25): os dados da internet sobre a luta valem em todos os níveis, sem precisar de gravações de
# outras dificuldades. A cura de 95% com o chefe vivo fica: com a de 65% a 0039 (nível 7) daria "no mínimo Nível 8".
AMDARAIS, HIMMELMEZ = 20573, 20572
for _mob in (AMDARAIS, HIMMELMEZ):
    BOSS_LEVELS[_mob] = [(_("Nível %d") % _n, _hp) for _n, _hp in enumerate(
        (600000000, 750000000, 900000000, 1050000000, 1200000000, 1350000000, 1500000000, 1650000000, 1800000000,
         2000000000), 1)]
BOSS_HEAL = {_mob: dict(frac=0.65, frac_max=0.95, delay_ms=1000) for _mob in (AMDARAIS, HIMMELMEZ)}
SAID_LEVEL = {AMDARAIS, HIMMELMEZ}   # chefes cuja dificuldade um NPC diz depois do abate (meter.LEVEL_SAY_KEY)
SAID_AFTER_MS = 600000        # a fala vem depois da morte do chefe, ao pegar a recompensa


def boss_scale(model, mob, hp):
    """Fator da regeneração do modelo para a dificuldade cuja vida é `hp` (o da Executiva se não achar)."""
    scale = model.get("scale", 1.0)
    if not isinstance(scale, tuple):
        return scale
    levels = [v for _n, v in BOSS_LEVELS.get(mob, [])]
    i = levels.index(hp) if hp in levels else BOSS_USUAL.get(mob, 0)
    return scale[min(i, len(scale) - 1)]


def model_gain(model, wins, a, b, born=None):
    """Fração do HP máx. que o chefe do modelo (BOSS_MODEL) regenera de `a` (exclusive) a `b` (ms): o tique normal o
    tempo todo e, dentro de cada sobrecarga de `wins`, a rampa que cresce com o tempo desde que ela ligou. Com o
    nascimento do chefe (`born`), contam os tiques de verdade, no relógio dele (bate com o Sentido até a unidade);
    sem ele (gravação começada no meio), a média contínua dos tiques."""
    if b <= a:
        return 0.0
    if born is not None:
        tick = model["tick_ms"]
        gain = 0.0
        t = born + ((a - born) // tick + 1) * tick
        while t <= b:
            gain += model["base"]
            for s, e in wins or ():
                if s <= t <= e:
                    gain += model["ramp"] * min((t - s) // tick, model["ramp_ticks"])
                    break
            t += tick
        return gain
    # média: o tique k da sobrecarga cai, em média, k + ½ tiques depois de ela ligar. A rampa contínua começa meio
    # tique depois, e assim o acumulado bate com o dos tiques
    tick = float(model["tick_ms"])
    gain = model["base"] * (b - a) / tick
    cap = model["ramp_ticks"] * tick          # a rampa para de crescer aqui (40 s)
    per = model["ramp"] / (tick * tick)        # fração por ms, por ms de sobrecarga
    for s, e in wins or ():
        s += tick / 2.0
        lo, hi = max(a, s) - s, min(b, e) - s  # tempo desde que a sobrecarga ligou (menos meio tique)
        if hi <= lo:
            continue
        rising = max(0.0, min(hi, cap) - lo)   # trecho ainda subindo: ganho ∫ per·τ dτ
        if rising:
            top = lo + rising
            gain += per * (top * top - lo * lo) / 2.0
        flat = hi - max(lo, cap)               # trecho no teto: ganho constante
        if flat > 0:
            gain += per * cap * flat
    return gain
LEVEL_SLACK = 0.05            # folga do dano: overkill de cada fase, ou a morte que o replay não mostrou
HP_CHOICE = {}                # (gravação, chave do chefe) -> nível escolhido na análise


def _choice_key(c, key):
    return (tuple(c.session.recorded_at), c.session.player, key)


def caught_midway(c, key):
    """A gravação começou com o chefe já na tela (o pacote de aparecimento dele não está no replay, ou ele está na
    foto do começo da gravação): o dano de antes não aparece, então mesmo um abate só diz o mínimo do HP. Nos
    replays, a 1ª fase sempre aparece de 0 a 3 s antes do 1º golpe; sem isso, a luta já estava em andamento. O
    chefe que estava na foto do começo e só depois "apareceu" (saiu da visão e voltou, ou teleportou, como o Aquila
    na quebra de defesa) também já estava em luta (RagnarokReplay_0154)."""
    return key not in c.spawned or key in getattr(c, "at_start", ())


def boss_points(c, key):
    """Pontos da dificuldade anunciados para a luta contra `key` (o último anúncio antes de o chefe aparecer), ou
    None. O anúncio só existe se a gravação começou antes dele."""
    points = getattr(c, "boss_points", None)
    if not points:
        return None
    seen = c.spawned.get(key)
    if seen is None:
        return points[-1][1]
    before = [p for t, p in points if seen - POINTS_BEFORE_MS <= t <= seen + 5000]
    return before[-1] if before else None


# Sentido usado no chefe por alguém do grupo: o servidor manda o HP ATUAL dele para o grupo todo (0x018c). Com o
# chefe cheio (antes do primeiro golpe, ou depois de regenerar tudo num wipe) o valor é o HP máximo e diz o nível
# exato; no meio da luta, só o mínimo. Nos replays: 800.000.000 antes da luta nos de 400 pontos, 500.000.000 no de
# 925; e no RagnarokReplay_0012 (600 pontos, 1,4B), sem ninguém batendo, +11.200.000 a cada 2 s (0,8% do HP).
SENSE_BEFORE_MS = 60000       # leituras até 1 min antes de o chefe aparecer ainda são dele
SENSE_AFTER_MS = 600000       # e até 10 min depois do último golpe nele (o wipe e a volta)
SENSE_UNSEEN = 0.25           # leitura no meio da luta que pediria mais que isso do HP em dano fora da tela...
SENSE_CLOSE = 0.05            # ...quando um nível menor fecha com o dano visto (até isso do HP): fica o menor


def sense_reads(c, key):
    """[(t, HP atual)] do Sentido no chefe `key` (pela classe dele, perto da luta)."""
    e = c.entities.get(key)
    if e is None or not getattr(c, "sense", None):
        return []
    aids = _boss_aids(c, key)
    times = [h.t for h in c.hits if h.out and h.dst in aids]
    seen = min([c.spawned[a] for a in aids if a in c.spawned] + times[:1] or [0])
    last = max(times) if times else c.now
    return c.sense_reads(e.job, seen - SENSE_BEFORE_MS, last + SENSE_AFTER_MS)


def sense_full(c, key):
    """HP máximo que o Sentido leu com o chefe cheio, para chefe sem tabela de dificuldades: a maior leitura antes do
    1º golpe visto, numa luta gravada desde que ele apareceu. None sem isso."""
    if caught_midway(c, key):
        return None
    aids = _boss_aids(c, key)
    first = min((h.t for h in c.hits if h.out and h.dst in aids and h.dmg > 0), default=None)
    reads = [hp for t, hp in sense_reads(c, key) if first is None or t < first]
    return max(reads) if reads else None


def sense_level(c, key, levels):
    """Índice do nível cujo HP o Sentido leu (o chefe estava cheio), ou None."""
    hps = [v for _n, v in levels]
    for _t, hp in sense_reads(c, key):
        if hp in hps:
            return hps.index(hp)
    return None


def boss_hp(c, key, total, killed, dur_ms=0):
    """(HP, rótulo, como) do chefe para as contas (clímax, golpes fortes, curva de HP). O que o Sentido mostrou
    vale acima das outras regras: o nível exato com o chefe cheio; no meio da luta, o HP nunca fica abaixo dele."""
    hp, label, how = _boss_hp(c, key, total, killed, dur_ms)
    if HP_CHOICE.get(_choice_key(c, key)) is not None:
        return hp, label, how
    reads = sense_reads(c, key)
    floor = max((v for _t, v in reads), default=0)
    if floor and hp < floor:
        e = c.entities.get(key)
        levels = BOSS_LEVELS.get(e.job if e is not None else 0)
        if levels:
            fit = [i for i, (_n, v) in enumerate(levels) if v >= floor]
            i = fit[0] if fit else len(levels) - 1
            return levels[i][1], levels[i][0], _("no mínimo este nível: o Sentido mostrou %s de HP") % _full(floor)
        return floor, "", _("no mínimo o HP que o Sentido mostrou")
    lower = _sense_lower(c, key, hp, reads)
    return lower if lower is not None else (hp, label, how)


def _sense_lower(c, key, hp, reads):
    """Nível deduzido do dano que uma leitura do Sentido no meio da luta desmente: com ele, o HP lido só fecharia com
    muito dano que o replay não mostrou (SENSE_UNSEEN do HP), e um nível menor fecha com o dano visto (SENSE_CLOSE).
    Ex.: dsadsa123 (555 pontos), 191.435.409 lido com 305M de dano visto: Nível 1 pediria 303M fora da tela; HP
    selado (500M) fecha. Só quando o nível veio da dedução pelo dano (não da escolha, dos pontos, da fala do NPC)."""
    e = c.entities.get(key)
    mob = e.job if e is not None else 0
    levels = BOSS_LEVELS.get(mob)
    if not levels or not reads or relieve_level(c, key) is not None or sense_level(c, key, levels) is not None:
        return None
    if boss_points(c, key) in POINTS_LEVEL.get(mob, {}) or (mob in SAID_LEVEL and said_level(c, key) is not None):
        return None
    aids = _boss_aids(c, key)
    first = min((h.t for h in c.hits if h.out and h.dst in aids and h.dmg > 0), default=None)
    if first is None:
        return None
    for t, v in reads:
        if t <= first or v >= hp:
            continue
        seen = sum(h.dmg for h in c.hits if h.out and h.dst in aids and h.dmg > 0 and h.t <= t)
        if hp - v - seen <= SENSE_UNSEEN * hp:
            return None                    # o nível escolhido fecha (a diferença é regeneração ou pouco dano)
        fit = [i for i, (_n, lv) in enumerate(levels) if v <= lv < hp and abs(lv - v - seen) <= SENSE_CLOSE * lv]
        if fit:
            i = fit[0]
            return levels[i][1], levels[i][0], _("pelo Sentido: %s de HP com %s de dano visto") % (_full(v), _full(seen))
        return None
    return None


def _boss_hp(c, key, total, killed, dur_ms=0):
    """(HP, rótulo, como) do chefe para as contas (clímax, golpes fortes, curva de HP).

    Com tabela de dificuldades, o dano esperado de um nível é o HP mais o que ele regenera em `dur_ms`. Morto, o
    nível cujo dano esperado mais se aproxima do dano feito; vivo (ou gravado com a luta em andamento), o nível de
    costume, ou o menor que comporta o dano visto se ele passou disso. Sem tabela: o HP que o servidor manda, o
    dano total se morreu, ou a base."""
    e = c.entities.get(key)
    midway = caught_midway(c, key)
    mob_id = e.job if e is not None else 0
    levels = BOSS_LEVELS.get(mob_id)
    if levels:
        pick = HP_CHOICE.get(_choice_key(c, key))
        if pick is not None:
            return levels[pick][1], levels[pick][0], _("escolhido")
        sensed = sense_level(c, key, levels)
        if sensed is not None:
            return levels[sensed][1], levels[sensed][0], _("pelo Sentido: o jogo mostrou %s de HP com o chefe cheio") % (
                _full(levels[sensed][1]))
        by_relief = relieve_level(c, key)
        if by_relief is not None:
            i, pct = by_relief
            return levels[i][1], levels[i][0], _("pela redução de dano do chefe (%d%%)") % pct
        points = boss_points(c, key)
        if points in POINTS_LEVEL.get(mob_id, {}):
            i = POINTS_LEVEL[mob_id][points]
            return levels[i][1], levels[i][0], _("pela dificuldade anunciada (%d pontos)") % points
        said = said_level(c, key) if mob_id in SAID_LEVEL else None
        if said is not None and 1 <= said <= len(levels):
            return levels[said - 1][1], levels[said - 1][0], _("pela fala do NPC depois do abate (dificuldade %d)") % said
        heal = BOSS_HEAL.get(mob_id)
        by_heal = _hp_by_heal(c, key, levels, heal, killed and not midway, midway) if heal else None
        if by_heal:
            return by_heal
        grow = 1 + BOSS_REGEN.get(mob_id, 0) * dur_ms / 1000.0      # HP + o que regenerou na luta
        when = _dur(dur_ms)
        if killed and not midway:
            i = min(range(len(levels)), key=lambda k: abs(math.log(max(1, total) / (levels[k][1] * grow))))
            return levels[i][1], levels[i][0], _("deduzido: morreu com %s de dano em %s de luta") % (
                _full(total), when)
        fit = [i for i, (_n, hp) in enumerate(levels) if hp * grow >= total * (1 - LEVEL_SLACK)]
        least = fit[0] if fit else len(levels) - 1
        usual = BOSS_USUAL.get(mob_id, 0)
        why = _("a gravação começou com a luta em andamento") if midway else _("não morreu")
        if least <= usual:
            return levels[usual][1], levels[usual][0], _("deduzido: %s, %s de dano visto em %s de luta "
                                                         "(o nível mais comum)") % (why, _full(total), when)
        return levels[least][1], levels[least][0], _("deduzido: %s, %s de dano visto em %s de luta (no "
                                                     "mínimo este nível)") % (why, _full(total), when)
    _mob, max_hp, _boss = monster_info(c, key)
    ann = getattr(c, "announced_hp", {}).get(key)
    if ann:
        return ann[0], "", _("anunciada pela arena (Barreira de Aura de %d estrelas)") % ann[1]
    if e is not None and e.max_hp and e.max_hp > 0:
        return e.max_hp, "", _("informado pelo servidor")
    full = sense_full(c, key)
    if full:
        return full, "", _("pelo Sentido: o jogo mostrou %s de HP com o chefe cheio") % _full(full)
    if mob_id in KNOWN_HP:          # o dano até morrer não diz: ela se cura
        return KNOWN_HP[mob_id], "", _("da base de dados")
    if killed and midway:
        return total, "", _("no mínimo o dano visto (a gravação começou com a luta em andamento)")
    if killed and max_hp > 0:
        # a base confere com o abate quando ele ainda estava vivo antes do golpe que matou e morreu com ele: num
        # abate de um golpe só (Torneio de Magia, Edda do Biolaboratório), o dano é o golpe inteiro, não a vida
        dmgs = [h.dmg for h in c.hits if h.out and h.dst == key and h.dmg > 0]
        if dmgs and total - dmgs[-1] < max_hp <= total:
            return max_hp, "", _("da base de dados (confere com o golpe que matou)")
    if killed:
        return total, "", _("dano até morrer")
    if max_hp >= total:
        return max_hp, "", _("da base de dados")
    return total, "", _("no mínimo o dano visto")


def _boss_aids(c, key):
    return {key} | {k for k, v in c.alias.items() if v == key}


def said_level(c, key):
    """Dificuldade que o NPC disse depois do abate deste chefe (o Oscar, na Glast Heim Infernal), ou None. A fala só
    está no replay se a gravação seguiu até a hora da recompensa."""
    said = getattr(c, "said_level", None)
    if not said:
        return None
    died = [c.deaths[a] for a in _boss_aids(c, key) if a in c.deaths]
    if not died:
        return None
    t0 = max(died)
    return next((n for t, n in said if t0 <= t <= t0 + SAID_AFTER_MS), None)


def heal_lost(c, key, model, frac=None):
    """[(t, vida perdida)] depois de cada golpe no chefe, com a cura do modelo (BOSS_HEAL: a fração `frac` de cada
    golpe volta `delay_ms` depois): o que o chefe perdeu de verdade, e não o dano visto."""
    aids = _boss_aids(c, key)
    hits = sorted((h.t, h.dmg) for h in c.hits if h.out and h.dst in aids and h.dmg > 0)
    frac, delay = model["frac"] if frac is None else frac, model["delay_ms"]
    out, heals, k, lost = [], [], 0, 0.0
    for t, dmg in hits:
        while k < len(heals) and heals[k][0] <= t:
            lost = max(0.0, lost - heals[k][1])
            k += 1
        lost += dmg
        heals.append((t + delay, frac * dmg))
        out.append((t, lost))
    return out


def _hp_by_heal(c, key, levels, model, killed, midway):
    """(HP, rótulo, como) de um chefe que cura o dano que leva (BOSS_HEAL), pela vida perdida de verdade. Morto: o
    nível em que ele morreria no último golpe (vida entre a perdida antes dele e a perdida com ele; se couberem
    vários, o menor); vivo, ou com a luta já em andamento quando a gravação começou: o menor nível que aguenta a
    maior perda vista com a cura mais alta (`frac_max`), um mínimo que não passa do real."""
    lost = heal_lost(c, key, model, None if killed else model.get("frac_max"))
    if not lost:
        return None
    if killed:
        before = max((v for _t, v in lost[:-1]), default=0.0)
        end = lost[-1][1]
        fit = [i for i, (_n, hp) in enumerate(levels) if before < hp <= end]
        if len(fit) > 1:
            return levels[fit[0]][1], levels[fit[0]][0], _(
                "deduzido pela cura do chefe: morreu com %s de vida perdida (pode ser de %s a %s)") % (
                _full(end), levels[fit[0]][0], levels[fit[-1]][0])
        i = fit[0] if fit else min(range(len(levels)), key=lambda k: abs(math.log(max(1.0, end) / levels[k][1])))
        return levels[i][1], levels[i][0], _("deduzido pela cura do chefe: morreu com %s de vida perdida") % _full(end)
    top = max(v for _t, v in lost)
    fit = [i for i, (_n, hp) in enumerate(levels) if hp > top]
    i = fit[0] if fit else len(levels) - 1
    why = _("a gravação começou com a luta em andamento") if midway else _("não morreu")
    return levels[i][1], levels[i][0], _("deduzido pela cura do chefe: %s, perdeu no máximo %s (no mínimo este "
                                          "nível)") % (why, _full(top))


def relieve_level(c, key):
    """(índice da dificuldade, %) pela redução de dano do chefe no estado normal, ou None (chefe sem essa regra)."""
    e = c.entities.get(key)
    table = RELIEVE_LEVEL.get(e.job if e is not None else 0)
    if not table:
        return None
    aids = {key} | {k for k, v in c.alias.items() if v == key}
    vals = sorted({c.status_val.get((a, ef, s), 0) for a, ef, s, _e in c.statuses() if a in aids and ef == 1166})
    for v in vals:
        if v in table:
            return table[v], v
    return None


def form_windows(c, aids, form, start, end):
    """[(início, fim)] em que o chefe estava na forma `form` (pelas trocas de sprite; a forma ao aparecer conta)."""
    out, on, since = [], False, start
    first = [c.entities[a].job for a in aids if a in c.entities]
    if first and first[0] == form:
        on = True
    for t, cls in sorted(x for a in aids for x in c.sprite_log.get(a, ())):
        if t > end:
            break
        if cls == form and not on:
            on, since = True, max(start, t)
        elif cls != form and on:
            on = False
            if t > since:
                out.append((since, t))
    if on:
        out.append((since, end))
    return out


def overload_windows(c, aids, model, start, end):
    """[(começo, fim)] da sobrecarga do chefe na luta (a rampa da regeneração): pelos anúncios da sala quando a
    gravação os tem (`room`), senão pela forma dele. O começo é o de verdade, mesmo antes da luta (a rampa conta
    dali); a sobrecarga que já vinha ligada quando a gravação começou conta do começo da gravação."""
    wins = []
    if model.get("room"):
        wins = [(s, end if e is None else e) for s, e in getattr(c, "overloads", ())
                if s <= end and (e is None or e >= start)]
    if not wins:
        wins = form_windows(c, aids, model["form"], 0, end)
    return [(s, min(end, e)) for s, e in wins if min(end, e) > max(start, s)]


def mob_heals(c, aids, start, end):
    """[(t, cura)] das curas que o pacote mostrou no chefe (Curar com o valor curado: a Juncea se cura até o cheio)."""
    return [(t, v) for t, a, v in getattr(c, "mob_heals", ()) if a in aids and start <= t <= end]


def hp_levels(c, key):
    """[(rótulo, HP)] das dificuldades do chefe (vazio se não há tabela)."""
    e = c.entities.get(key)
    return BOSS_LEVELS.get(e.job if e is not None else 0, [])


def choose_hp(c, key, index):
    """Fixa a dificuldade (índice em hp_levels) ou volta para a dedução (None)."""
    if index is None:
        HP_CHOICE.pop(_choice_key(c, key), None)
    else:
        HP_CHOICE[_choice_key(c, key)] = index


def hp_choice(c, key):
    return HP_CHOICE.get(_choice_key(c, key))


def monster_info(c, key):
    e = c.entities.get(key)
    mob_id = e.job if e is not None else 0
    max_hp = e.max_hp if e is not None and e.max_hp and e.max_hp > 0 else 0
    ann = getattr(c, "announced_hp", {}).get(key)
    if ann:                        # arena noturna: a vida anunciada (o servidor manda 2 bilhões, a da base)
        max_hp = ann[0]
    if not max_hp:
        m = meter.MONSTERS.get(str(mob_id))
        max_hp = (m.get("hp", 0) if m else 0) or KNOWN_HP.get(mob_id, 0)
    return mob_id, max_hp, bool(e is not None and e.boss)


def monsters(c, rng, group=True):
    """Dano em cada monstro (ou grupo de fases), do maior para o menor. A conta fica guardada enquanto a gravação,
    os nomes e o HP escolhido não mudam: o Resumo, a Linha do tempo, os Buffs, o Dedo Duro e a aba Monstros pedem a
    mesma (num replay grande, ~0,2 s cada vez). Cada um recebe cópias das linhas."""
    sig = (c.version, len(c.hits), c.names_stamp(), frozenset(HP_CHOICE.items()))
    m = _MONSTERS
    if m.get("c") is None or m["c"]() is not c or m.get("sig") != sig:
        m.clear()
        m.update(c=weakref.ref(c), sig=sig)
    key = (tuple(rng) if rng is not None else None, bool(group))
    rows = m.get(key)
    if rows is None:
        rows = m[key] = _monsters(c, rng, group)
    return [dict(r) for r in rows]


def _monsters(c, rng, group):
    agg = {}
    for h in out_hits(c, rng):
        k = _mob_key(h, group)
        a = agg.get(k)
        if a is None:
            a = agg[k] = dict(key=k, total=0, hits=0, attackers=set(), first=h.t, last=h.t, members=set())
        a["total"] += h.dmg
        a["hits"] += 1
        a["attackers"].add(h.src)
        a["last"] = h.t
        a["members"].add(h.dst_raw)
    blows = killing_blows(c, None)
    rows = []
    for a in agg.values():
        mob_id, max_hp, boss = monster_info(c, a["key"])
        death = None
        killer = None
        for m in a["members"]:
            if m in blows and (death is None or blows[m][1] > death):
                killer, death = blows[m]
        if hp_levels(c, a["key"]):
            max_hp = boss_hp(c, a["key"], a["total"], death is not None,
                             (death if death is not None else a["last"]) - a["first"])[0]     # pela dificuldade
        phases = c.phases.get(a["key"], 0) if group else 0
        name = c.name_of(a["key"]) + (" ★" if boss or phases > 1 else "")
        if phases > 1:
            name += _(" (%d fases)") % phases
        rows.append(dict(key=a["key"], name=name, mob_id=mob_id, boss=boss, total=a["total"], hits=a["hits"],
                         attackers=len(a["attackers"]), max_hp=max_hp or None,
                         ttk=(death - a["first"]) if death is not None else None,
                         killer=c.name_of(killer) if killer is not None else "", first=a["first"], last=a["last"]))
    rows.sort(key=lambda r: -r["total"])
    return rows


def monster_players(c, rng, key, group=True):
    agg = collections.Counter()
    hits = collections.Counter()
    for h in out_hits(c, rng):
        if _mob_key(h, group) == key:
            agg[h.src] += h.dmg
            hits[h.src] += 1
    total = sum(agg.values()) or 1
    return [dict(aid=a, name=c.name_of(a), job=job_of(c, a), me=a == c.me, total=v, share=v / total, hits=hits[a])
            for a, v in agg.most_common()]


def timeline(c, rng, bucket_ms, src=None, key=None, group=True, top=8):
    """Dano por intervalo de tempo. Devolve (inicios_ms, [(aid, nome, valores)]).
    src filtra um jogador; key filtra um monstro."""
    hs = [h for h in out_hits(c, rng)
          if (src is None or h.src == src) and (key is None or _mob_key(h, group) == key)]
    if not hs:
        return [], []
    t0 = rng[0] if rng else hs[0].t
    t1 = rng[1] if rng else hs[-1].t
    t0 = min(t0, hs[0].t)
    t1 = max(t1, hs[-1].t)
    n = max(1, int((t1 - t0) // bucket_ms) + 1)
    series = collections.OrderedDict()
    totals = collections.Counter()
    for h in hs:
        v = series.get(h.src)
        if v is None:
            v = series[h.src] = [0] * n
        v[min(n - 1, int((h.t - t0) // bucket_ms))] += h.dmg
        totals[h.src] += h.dmg
    order = [a for a, _ in totals.most_common()]
    out = [(a, c.name_of(a), series[a]) for a in order[:top]]
    if len(order) > top:
        rest = [0] * n
        for a in order[top:]:
            for i, x in enumerate(series[a]):
                rest[i] += x
        out.append((None, "outros", rest))
    return [t0 + i * bucket_ms for i in range(n)], out


def skills_against(c, rng, key, group=True):
    agg = collections.OrderedDict()
    for h in out_hits(c, rng):
        if _mob_key(h, group) != key:
            continue
        k = (h.src, h.raw, h.skill)
        a = agg.get(k)
        if a is None:
            a = agg[k] = dict(name=source_label(c, h), player=c.name_of(h.src), job=job_of(c, h.src),
                              src=h.src, skill=h.skill, total=0, hits=0, multi=0)
        a["total"] += h.dmg
        a["hits"] += 1
        a["multi"] += h.hits
    casts = {}
    for t, src, _raw, _dst, skill, ms in c.casts:
        if _in(rng, t):
            v = casts.setdefault((src, skill), [0, 0])
            v[0] += 1
            v[1] += ms
    rows = []
    for (src, _raw, skill), a in agg.items():
        cv = casts.get((src, skill))
        rows.append(dict(a, avg=a["total"] / a["hits"], avg_multi=a["multi"] / a["hits"],
                         cast=(cv[1] / cv[0]) if cv else None))
    rows.sort(key=lambda r: -r["total"])
    return rows


def monster_skills(c, rng, key, target=None):
    """Habilidades usadas pelo monstro (dano + suporte/debuff + conjuracoes)."""
    agg = {}

    def acc(skill):
        a = agg.get(skill)
        if a is None:
            a = agg[skill] = dict(skill=skill, name=meter.skill_name(skill), hits=0, total=0, nodmg=0,
                                  targets=set(), casts=0, cast_ms=0)
        return a

    for h in in_hits(c, rng):
        if h.src == key and (target is None or h.dst == target):
            a = acc(h.skill)
            a["hits"] += 1
            a["total"] += h.dmg
            a["targets"].add(h.dst)
    for t, src, _raw, dst, skill in c.uses:
        if src == key and _in(rng, t) and (target is None or c.resolve(dst) == target):
            a = acc(skill)
            a["nodmg"] += 1
            if dst:                               # skill usada numa célula (Chuva de Meteoros...) não tem alvo
                a["targets"].add(dst)
    if target is None:
        for t, src, _raw, _dst, skill, ms in c.casts:
            if src == key and _in(rng, t):
                a = acc(skill)
                a["casts"] += 1
                a["cast_ms"] += ms
    rows = []
    for a in agg.values():
        rows.append(dict(name=a["name"], skill=a["skill"], hits=a["hits"], total=a["total"],
                         avg=(a["total"] / a["hits"]) if a["hits"] else 0, nodmg=a["nodmg"],
                         targets=len(a["targets"]), cast=(a["cast_ms"] / a["casts"]) if a["casts"] else None))
    rows.sort(key=lambda r: (-r["total"], -r["hits"], -r["nodmg"]))
    return rows


def monster_report(c, rng, key):
    """O que o monstro fez no recorte: dano causado, em quantos golpes e jogadores, quem ele matou (golpe final),
    o maior golpe (com a skill e em quem), quem mais apanhou (com a skill que mais doeu) e o maior golpe de cada
    skill."""
    total = hits = 0
    by_victim = {}
    best = None
    skill_max = {}
    for h in in_hits(c, rng):
        if h.src != key or h.dmg <= 0 or h.miss:
            continue
        total += h.dmg
        hits += 1
        v = by_victim.setdefault(h.dst, [0, collections.Counter()])
        v[0] += h.dmg
        v[1][h.skill] += h.dmg
        if best is None or h.dmg > best.dmg:
            best = h
        if h.dmg > skill_max.get(h.skill, 0):
            skill_max[h.skill] = h.dmg
    dead = collections.Counter()
    for t, aid in c.death_log:
        if not _in(rng, t):
            continue
        e = c.entities.get(aid)
        if (aid == c.me or (e is not None and e.kind == "pc")) and _killer_aid(c, aid, t) == key:
            dead[aid] += 1
    kills = [c.name_of(a) + (" ×%d" % n if n > 1 else "") for a, n in dead.most_common()]
    top = None
    if by_victim:
        aid, (dmg, skills) = max(by_victim.items(), key=lambda kv: kv[1][0])
        top = dict(name=c.name_of(aid), dmg=dmg, skill=meter.skill_name(skills.most_common(1)[0][0]))
    return dict(total=total, hits=hits, victims=len(by_victim), kills=kills, deaths=sum(dead.values()),
                best=dict(dmg=best.dmg, skill=meter.skill_name(best.skill), victim=c.name_of(best.dst)) if best else None,
                top=top, skill_max=skill_max)


def monster_victims(c, rng, key):
    """Jogadores que o monstro atingiu (para o filtro das habilidades do monstro)."""
    agg = collections.Counter()
    for h in in_hits(c, rng):
        if h.src == key:
            agg[h.dst] += h.dmg
    for t, src, _raw, dst, _skill in c.uses:
        if src == key and _in(rng, t):
            agg[c.resolve(dst)] += 0
    return [(a, c.name_of(a)) for a, _ in agg.most_common() if c.is_friendly(a)]


def window_stats(c, aid, t0, t1):
    """Estatisticas da janela (aba Analise de DPS), como no Ragna Recap.
    O DPS usa do 1o ao ultimo golpe dentro da janela, nao as bordas da selecao."""
    hs = sorted((h for h in c.hits if h.out and h.src == aid and t0 <= h.t <= t1), key=lambda h: h.t)
    res = dict(window_ms=max(0, t1 - t0), events=len(hs), total=0, span_ms=0, dps=0, mean_gap=None,
               longest_gap=0, max_hit=0, avg_hit=0, distinct=0, top_skill="", top_skill_dmg=0, skills=[])
    if not hs:
        return res
    by_skill = collections.OrderedDict()
    longest = 0
    for i, h in enumerate(hs):
        res["total"] += h.dmg
        res["max_hit"] = max(res["max_hit"], h.dmg)
        k = (h.raw, h.skill)
        s = by_skill.get(k)
        if s is None:
            s = by_skill[k] = dict(name=source_label(c, h), total=0, hits=0, max_hit=0)
        s["total"] += h.dmg
        s["hits"] += 1
        s["max_hit"] = max(s["max_hit"], h.dmg)
        if i:
            longest = max(longest, h.t - hs[i - 1].t)
    span = hs[-1].t - hs[0].t
    res.update(span_ms=span, dps=(res["total"] * 1000.0 / span) if span > 0 else 0,
               mean_gap=(span / (len(hs) - 1)) if len(hs) > 1 else None, longest_gap=longest,
               avg_hit=res["total"] / len(hs), distinct=len(by_skill))
    total = res["total"] or 1
    skills = sorted(by_skill.values(), key=lambda s: -s["total"])
    for s in skills:
        s["share"] = s["total"] / total
        s["dps"] = (s["total"] * 1000.0 / span) if span > 0 else 0
    res["skills"] = skills
    res["top_skill"] = skills[0]["name"]
    res["top_skill_dmg"] = skills[0]["total"]
    return res


EDGE_MS = 5000      # folga nas bordas do encontro: conjuracao do chefe antes, morte logo depois


def scope_range(c, scope):
    """scope: None = sessao inteira; senao um Encounter. Devolve (rng, duracao_em_combate_ms).
    A sessao nao filtra nada (rng None)."""
    if scope is None:
        snap = c.snapshot(session=True)
        return None, snap["duration_ms"] if snap else 0
    live = c.is_live(scope)
    end = c.now if live else scope.last + EDGE_MS
    return (scope.start - EDGE_MS, end), scope.duration_ms(c.now if live else None)


# --- resumo do jogador e detalhes ----------------------------------------------

def summary(c, rng, dur_ms, aid=None):
    """Cartões da aba Resumo (como o "Resumo" do Ragna Recap, para quem gravou)."""
    aid = c.me if aid is None else aid
    mine = [h for h in out_hits(c, rng) if h.src == aid]
    taken = [h for h in in_hits(c, rng) if h.dst == aid]
    group = sum(h.dmg for h in out_hits(c, rng))
    dealt = sum(h.dmg for h in mine)
    best = max(mine, key=lambda h: h.dmg) if mine else None
    counts = collections.Counter(h.skill for h in mine if h.skill)
    top_skill, top_count = (counts.most_common(1)[0] if counts else (None, 0))
    blows = killing_blows(c, rng)
    kills = [k for k, (who, _t) in blows.items() if who == aid]
    boss_kills = sum(1 for k in kills if c.entities.get(k) is not None and c.entities[k].boss)
    span = (mine[-1].t - mine[0].t) if len(mine) > 1 else 0
    active = meter.active_ms(sorted(h.t for h in mine)) if mine else 0
    return dict(
        dealt=dealt, share=dealt / group if group else 0, group=group,
        dps=dealt * 1000.0 / max(1, dur_ms), effective_dps=(dealt * 1000.0 / span) if span else 0,
        active_ms=active, active_dps=(dealt * 1000.0 / active) if active else 0,
        hits=len(mine), misses=sum(h.miss for h in mine), crits=sum(h.crit for h in mine),
        best=dict(dmg=best.dmg, skill=source_label(c, best), target=c.target_name(best.dst), t=best.t) if best else None,
        top_skill=meter.skill_name(top_skill) if top_skill is not None else "", top_count=top_count,
        kills=len(kills), boss_kills=boss_kills,
        deaths=sum(1 for t, a in c.death_log if a == aid and _in(rng, t)),
        taken=sum(h.dmg for h in taken) + sum(trap_damage(c, x) for x in trap_hits(c, aid, *(rng or (None, None)))),
        taken_hits=len(taken) + len(trap_hits(c, aid, *(rng or (None, None)))),
        combat_ms=dur_ms, recorded_ms=c.now, entities=len(c.entities),
    )


def top_hits(c, rng, aid, n=10):
    hs = sorted((h for h in out_hits(c, rng) if h.src == aid), key=lambda h: -h.dmg)[:n]
    return [dict(t=h.t, name=source_label(c, h), target=c.target_name(h.dst), dmg=h.dmg, hits=h.hits) for h in hs]


def damage_taken(c, rng, aid):
    """Dano recebido por (monstro, habilidade)."""
    agg = collections.OrderedDict()
    for h in in_hits(c, rng):
        if h.dst != aid:
            continue
        k = (h.src, h.skill)
        a = agg.get(k)
        if a is None:
            a = agg[k] = dict(source=c.target_name(h.src), name=meter.skill_name(h.skill), total=0, hits=0, max_hit=0)
        a["total"] += h.dmg
        a["hits"] += 1
        a["max_hit"] = max(a["max_hit"], h.dmg)
    for x in trap_hits(c, aid, *(rng or (None, None))):
        a = agg.setdefault(("trap", 0), dict(source=TRAP_NAME, name=_("Armadilha"), total=0, hits=0, max_hit=0))
        dmg = trap_damage(c, x)
        a["total"] += dmg
        a["hits"] += 1
        a["max_hit"] = max(a["max_hit"], dmg)
    total = sum(a["total"] for a in agg.values()) or 1
    rows = [dict(a, share=a["total"] / total) for a in agg.values()]
    rows.sort(key=lambda r: -r["total"])
    return rows


def player_targets(c, rng, aid, group=True):
    """Monstros que o jogador atingiu."""
    agg = collections.OrderedDict()
    for h in out_hits(c, rng):
        if h.src != aid:
            continue
        k = _mob_key(h, group)
        a = agg.get(k)
        if a is None:
            a = agg[k] = dict(key=k, name=c.target_name(k) if group else c.name_of(k), total=0, hits=0, max_hit=0)
        a["total"] += h.dmg
        a["hits"] += 1
        a["max_hit"] = max(a["max_hit"], h.dmg)
    total = sum(a["total"] for a in agg.values()) or 1
    rows = [dict(a, share=a["total"] / total) for a in agg.values()]
    rows.sort(key=lambda r: -r["total"])
    return rows


def rolling_dps(values, bucket_ms, window_ms=5000):
    """DPS médio móvel (janela de `window_ms`) sobre o dano por intervalo."""
    k = max(1, int(round(window_ms / bucket_ms)))
    out, acc = [], 0
    for i, v in enumerate(values):
        acc += v
        if i >= k:
            acc -= values[i - k]
        out.append(acc * 1000.0 / (min(i + 1, k) * bucket_ms))
    return out


def share_text(c, rng, dur_ms, title):
    """Texto para colar no Discord/WhatsApp com o ranking do recorte."""
    rows = [r for r in players(c, rng, dur_ms) if r["total"]]
    lines = [_("%s — %s em combate") % (title, _dur(dur_ms))]
    for i, r in enumerate(rows[:10], 1):
        lines.append("%2d. %s (%s) — %s · %.1f%% · DPS %s" % (
            i, r["name"], r["job"] or "?", _full(r["total"]), r["share"] * 100, _full(round(r["dps"]))))
    return "\n".join(lines)


def _dur(ms):
    from fmt import dur
    return dur(ms)


def _full(v):
    return _fmt_full(v)


from fmt import dec as _fmt_dec, full as _fmt_full  # noqa: E402 - aqui embaixo, como antes (o import dentro da função custava a cada golpe)


# --- mortes ----------------------------------------------------------------------

RECAP_MS = 10000
LETHAL_MS = 1600          # a vida só cai ~1 s depois do pacote do golpe: quem matou pode não ser o último golpe
LAND_MS = 1200            # ...e depois disso o golpe já caiu: quem aparece vivo mais tarde não morreu dele
BOOM_BEFORE_MS = 500      # a morte vem até isto depois da Autodestruição
BOOM_AFTER_MS = 150       # ...ou um pouco antes, pela ordem dos pacotes
BOOM_REACH = 8            # a explosão alcança ~5 células; a posição do monstro é a do último passo (folga)
BOOM_CHASE_MS = 3000      # quem batia na vítima até isto antes da explosão estava colado nela
OFFSCREEN_MIN_MS = 15000  # sobrecarga do Aquila: o golpe dele dobra a cada ~5 s; antes disto não mata ninguém
OFFSCREEN_LAND_MS = 1000  # o golpe dele cai ~1 s depois de sair
FUSION_KILL_PCT = 0.25    # a União mata quem ataca com 20% de HP ou menos: acima disto (com folga) a causa é outra


TRAP_NAME = _("Armadilha do mapa")
# cor de cada propriedade de ataque (resumo da morte no widget e na análise)
ELEMENT_COLORS = {"Neutral": "#a1a1aa", "Water": "#38bdf8", "Earth": "#d9a05b", "Fire": "#f97316", "Wind": "#4ade80",
                  "Poison": "#a3e635", "Holy": "#fde047", "Dark": "#a78bfa", "Ghost": "#f0abfc", "Undead": "#94a3b8",
                  "Mixed": "#e5e7eb"}


def trap_hits(c, aid=None, t0=None, t1=None):
    """Armadilhas do mapa (Torre da Constelação) que atingiram aliados. O replay só traz o
    efeito visual e a queda de HP no mesmo instante: o dano é essa queda (% do HP máx.,
    irredutível). Quando a armadilha mata, a queda fica cortada no zero."""
    out = []
    for t, a in c.trap_log:
        if (aid is not None and a != aid) or (t0 is not None and not t0 <= t <= t1):
            continue
        log = c.hp_log.get(a, [])
        before = [x for x in log if x[0] < t and x[1] is not None]
        after = [x for x in log if t <= x[0] <= t + 400 and x[1] is not None]
        mx = max((v for x in log if x[0] <= t for v in (x[1], x[2]) if v), default=None)
        hb = before[-1][1] if before else None
        ha = min(x[1] for x in after) if after else None
        drop = (hb - ha) if hb is not None and ha is not None and hb > ha else None
        out.append(dict(t=t, aid=a, hp_before=hb, hp_after=ha, drop=drop, max_hp=mx,
                        pct=(drop / mx) if drop and mx and ha else None))
    return out


def trap_pct_near(c, t, window=20000):
    """% do HP máx. das armadilhas não letais por perto (a % depende da dificuldade e do HP
    do chefe, e é a mesma para todos naquele momento)."""
    pcts = sorted(x["pct"] for x in trap_hits(c, None, t - window, t + window) if x["pct"])
    return pcts[len(pcts) // 2] if pcts else None


def trap_damage(c, x):
    """Dano de uma armadilha: a queda de HP, ou a estimativa (% de HP máx.) quando ela matou."""
    if x["hp_after"]:
        return x["drop"] or 0
    pct = trap_pct_near(c, x["t"])
    return round(pct * x["max_hp"]) if pct and x["max_hp"] else (x["drop"] or 0)


def boom_near(c, aid, t, recent=()):
    """A Autodestruição que pegou `aid` na morte em t: (instante, monstro) ou None. Vale a de um monstro a até
    BOOM_REACH células, ou a de um que batia na vítima logo antes (estava colado). No Aquila ela tira um valor fixo
    de HP sem pacote de dano, então a morte fica sem golpe no replay."""
    me = c.pos_at(aid, t)
    best = None
    for when, mob, xy in reversed(c.booms):
        if when < t - BOOM_BEFORE_MS:
            break
        if when > t + BOOM_AFTER_MS:
            continue
        dist = max(abs(xy[0] - me[0]), abs(xy[1] - me[1])) if xy is not None and me is not None else None
        chased = any(h.raw == mob and when - BOOM_CHASE_MS <= h.t <= when for h in recent)
        if chased or (dist is not None and dist <= BOOM_REACH):
            rank = (0 if chased else 1, dist if dist is not None else 0)
            if best is None or rank < best[0]:
                best = (rank, when, mob)
    return best[1:] if best is not None else None


def offscreen_boss(c, t):
    """O Aquila em sobrecarga e fora da tela pouco antes de t: (chefe, ms de sobrecarga) ou None. De fora da tela
    o golpe dele não chega ao replay (nem aparece no jogo), e em sobrecarga ele acerta de longe e cada vez mais
    forte."""
    at = t - OFFSCREEN_LAND_MS
    ms = c.overload_at(at)
    if ms is None or ms < OFFSCREEN_MIN_MS:
        return None
    for boss, e in c.entities.items():
        if e.kind == "mob" and e.job in AQUILA and c.in_sight(boss, at) is False:
            return boss, ms
    return None


def death_recap(c, aid, t):
    """O que aconteceu com `aid` nos 10 s antes de morrer em `t`."""
    recent = [h for h in c.hits if not h.out and h.dst_raw == aid and t - RECAP_MS <= h.t <= t + 300]
    hp = [s for s in c.hp_log.get(aid, []) if t - RECAP_MS <= s[0] <= t and s[1] is not None]
    # HP máx. muda com buffs; usa o maior valor visto (HP máx. informado ou HP atual)
    seen = [x for s in c.hp_log.get(aid, []) if s[0] <= t for x in (s[1], s[2]) if x]
    max_hp = max(seen) if seen else None
    killing = next((h for h in reversed(recent) if h.t <= t + 300 and t - h.t <= 3000 and h.dmg > 0), None)
    hp_before = None
    # quem matou nem sempre é o último golpe: a vida só cai ~1 s depois do pacote, e nesse meio tempo chegam golpes
    # menores (ex.: os reflexos seguintes da Dor Máxima). Vale o primeiro dos últimos LETHAL_MS que sozinho era
    # maior que a vida que encontrou, desde que a vítima não tenha aparecido viva depois de ele cair
    alive = [s for s in c.hp_log.get(aid, []) if s[1] is not None and s[1] > 1 and t - 60000 <= s[0] <= t]
    single = None
    for h in recent:
        if h.dmg <= 0 or h.miss or not t - LETHAL_MS <= h.t <= t + 300:
            continue
        found = [s[1] for s in alive if s[0] <= h.t]
        if found and h.dmg >= found[-1] and not any(s[0] > h.t + LAND_MS for s in alive):
            single = (h, found[-1])
            break
    if single is not None:
        killing, hp_before = single
    elif killing is not None:
        before = [s for s in hp if s[0] <= killing.t]
        hp_before = before[-1][1] if before else None
        # o pacote do golpe chega antes de a vida cair (às vezes mais de 1 s, ex.: Dor Máxima); uma cura no meio
        # muda a vida que ele encontrou, então vale a última leitura (com vida) antes da morte
        later = [s for s in hp if killing.t < s[0] < t and s[1] > 1]
        if later:
            hp_before = later[-1][1]
    overkill = max(0, killing.dmg - hp_before) if killing is not None and hp_before is not None else 0
    # o último golpe visível não bastava para matar: foi algo fora da tela ou um efeito
    unclear = killing is not None and hp_before is not None and killing.dmg < hp_before
    hp_last = hp[-1][1] if hp else None
    hp_pct = (hp_last / max_hp) if hp_last is not None and max_hp else None
    # União Solar, Lunar e Estelar: atacar com 20% de HP ou menos mata na hora
    fusion = c.fused_at(aid, t) and (killing is None or unclear)
    fusion_cost = None
    if fusion and len(hp) >= 2:
        drops = sum(max(0, a[1] - b[1]) for a, b in zip(hp, hp[1:]))
        fusion_cost = max(0, drops - sum(h.dmg for h in recent))
    # armadilha do mapa no instante da morte
    traps = trap_hits(c, aid, t - RECAP_MS, t + 300)
    lethal = next((x for x in reversed(traps) if t - 400 <= x["t"] <= t + 300), None)
    trap_pct = trap_est = None
    if lethal is not None:
        trap_pct = lethal["pct"] or trap_pct_near(c, t)
        if trap_pct and (lethal["max_hp"] or max_hp):
            trap_est = trap_pct * (lethal["max_hp"] or max_hp)
        if lethal["hp_before"] is not None:
            hp_before = lethal["hp_before"]
        overkill = max(0, trap_est - lethal["hp_before"]) if trap_est and lethal["hp_before"] is not None else 0
        fusion = unclear = False
    # nenhum golpe explica a morte: a explosão de um monstro colado (os Robovacs do Aquila) ou o golpe do Aquila em
    # sobrecarga vindo de fora da tela
    special = special_src = special_t = overload_ms = None
    fusion_low = fusion and (hp_pct is None or hp_pct <= FUSION_KILL_PCT)
    if lethal is None and not fusion_low and (killing is None or unclear):
        boom = boom_near(c, aid, t, recent)
        off = None if boom is not None else offscreen_boss(c, t)
        if boom is not None:
            special, special_t, special_src = "boom", boom[0], boom[1]
        elif off is not None:
            special, special_t, special_src, overload_ms = "offscreen", t - OFFSCREEN_LAND_MS, off[0], off[1]
        if special is not None:
            hp_before = alive[-1][1] if alive else hp_before
            killing, unclear, overkill, fusion, fusion_cost = None, False, 0, False, None
    window5 = [h for h in recent if h.t >= t - 5000]
    taken5 = sum(h.dmg for h in window5) + sum(x["drop"] or 0 for x in traps if x["t"] >= t - 5000)
    active = sorted({c.status_label(a, e, s) for a, e, s, end in c.statuses(aid)
                     if s <= t <= end + 200 and meter.status_kind(e) not in ("Serviço", "Sistema")})
    rows = []
    for h in recent:
        rows.append(dict(rel=h.t - t, kind="dano", source=c.target_name(h.src),
                         name=meter.skill_name(h.skill) + (_(" (errou)") if h.miss else ""),
                         dmg=None if h.miss else h.dmg, hp=None, miss=h.miss,
                         element=attack_element(c, h.src, h.skill)))
    last_hp = None
    for st, hpv, _mx in hp:
        if hpv == last_hp:
            continue                            # o servidor repete o mesmo valor várias vezes
        last_hp = hpv
        rows.append(dict(rel=st - t, kind="hp", source="", name=_("HP atualizado"), dmg=None, hp=hpv, miss=False))
    for x in traps:
        dmg = x["drop"] if x["hp_after"] else (round(trap_est) if trap_est and x is lethal else x["drop"])
        pct = x["pct"] or (trap_pct if x is lethal else None)
        rows.append(dict(rel=x["t"] - t, kind="dano", source=TRAP_NAME,
                         name=_("Armadilha") + (_(" (%d%% do HP máx.)") % round(pct * 100) if pct else ""),
                         dmg=dmg, hp=x["hp_after"], miss=False))
    rows.sort(key=lambda r: (r["rel"], r["kind"] != "dano"))
    # quedas de HP sem golpe no mesmo instante, junto com algum efeito (mapa, debuff...)
    hit_times = [h.t for h in recent] + [x["t"] for x in traps]
    effects = c.effect_log.get(aid, [])
    my_attacks = [h.t for h in c.hits if h.out and h.src == aid and t - RECAP_MS <= h.t <= t]
    prev = None
    for st, hpv, _mx in hp:
        explained = prev is None or hpv >= prev[1] or any(prev[0] < ht <= st + 200 for ht in hit_times)
        if not explained and c.fused_at(aid, st) and any(abs(st - at) <= 400 for at in my_attacks):
            explained = True                      # custo de HP da União (2% por ataque)
        if not explained:
            near = sorted({e for et, e in effects if abs(et - st) <= 150})
            if near and not set(near) & set(rrf.MAP_DAMAGE_EFFECTS):        # armadilha já tem linha própria
                rows.append(dict(rel=st - t, kind="dano", source=_("Sem golpe visível"),
                                 name=_("HP perdido (efeitos no momento: %s)") % ", ".join(map(str, near)),
                                 dmg=prev[1] - hpv, hp=hpv, miss=False))
        prev = (st, hpv)
    if special == "boom":
        rows.append(dict(rel=special_t - t, kind="dano", source=c.target_name(special_src),
                         name=meter.skill_name(meter.SELF_DESTRUCT) + _(" (sem número na tela)"),
                         dmg=None, hp=None, miss=False))
    elif special == "offscreen":
        rows.append(dict(rel=special_t - t, kind="dano", source=c.target_name(special_src),
                         name=_("golpe fora da tela"), dmg=None, hp=None, miss=False))
    rows.sort(key=lambda r: (r["rel"], r["kind"] != "dano"))
    hp_loss = None
    if len(hp) >= 2 and not recent and not traps:
        hp_loss = max(s[1] for s in hp) - hp[-1][1]
    if lethal is not None:
        killer, skill, hit = TRAP_NAME, _("Armadilha"), round(trap_est) if trap_est else 0
    elif special is not None:
        killer, hit = c.target_name(special_src), 0
        skill = meter.skill_name(meter.SELF_DESTRUCT) if special == "boom" else _("golpe fora da tela")
    else:
        killer = c.target_name(killing.src) if killing else ""
        skill = meter.skill_name(killing.skill) if killing else ""
        hit = killing.dmg if killing else 0
    # o monstro que matou (para o desenho) e a propriedade do golpe final
    kill_src = special_src if special is not None else (killing.src if killing is not None and lethal is None else None)
    ke = c.entities.get(kill_src) if kill_src is not None else None
    killer_job = ke.job if ke is not None and ke.kind != "pc" and kill_src != c.me else None
    kill_element = (attack_element(c, killing.src, killing.skill)
                    if killing is not None and lethal is None and special is None and not unclear else None)
    return dict(
        killer_job=killer_job, kill_element=kill_element,
        t=t, aid=aid, name=c.name_of(aid), job=job_of(c, aid), me=aid == c.me,
        killer=killer, skill=skill, hit=hit, hp_before=hp_before, max_hp=max_hp, overkill=overkill,
        overkill_x=(hit / hp_before) if hit and hp_before else None,
        taken_5s=taken5, hits_5s=len(window5) + sum(1 for x in traps if x["t"] >= t - 5000), statuses=active,
        rows=rows, trap=lethal is not None, trap_pct=trap_pct, traps=len(traps),
        no_hit=killing is None and lethal is None and special is None, hp_loss=hp_loss, unclear=unclear,
        fusion=fusion, hp_last=hp_last, hp_pct=hp_pct, fusion_cost=fusion_cost,
        special=special, special_src=special_src, overload_ms=overload_ms, kill_hit=killing,
    )


DEATH_CARD_MS = 5000      # o resumo de morte do widget olha os 5 s antes da morte
HEALED_FRAC = 0.95        # ...mas se a vida voltou a 95% ou mais nesse meio tempo, o que veio antes não conta
MAXPAIN_ATK = meter.MAXPAIN_ATK   # reflexo da Dor Máxima: ~11% de um golpe no chefe, no mesmo instante, em todos em volta
MAXPAIN_RATIO = (0.08, 0.14, 0.11)
MIXED_ELEMENT_SKILLS = {2217}   # Tetra Vortex: um golpe de cada propriedade (fogo, água, vento, terra)


def element_name(el):
    """Nome da propriedade para mostrar ('' quando não se sabe)."""
    if not el:
        return ""
    if el == "Mixed":
        return _("várias")
    import dedoduro
    return dedoduro.ELEMENT_PT.get(el, el)


def element_advice(defense, level=1, top=2):
    """Contra um alvo de propriedade `defense` (nível `level`): ([(ataque, %)] melhores, [(ataque, %)] a evitar),
    pela tabela de vantagem elemental do rAthena. A evitar = 50% ou menos."""
    import dedoduro
    table = (dedoduro.RATHENA.get("attr") or {}).get(str(max(1, min(4, level or 1)))) or {}
    rates = [(atk, row.get(defense)) for atk, row in table.items() if row.get(defense) is not None]
    if not rates:
        return [], []
    best_pct = max(p for _a, p in rates)
    best = sorted([(a, p) for a, p in rates if p == best_pct or (p > 100 and p >= best_pct - 25)], key=lambda r: -r[1])
    if best_pct <= 100:
        best = []
    avoid = sorted([(a, p) for a, p in rates if p <= 50], key=lambda r: r[1])
    return best[:top], avoid[:top]


def my_attack_element(c, t, window=15000):
    """Propriedade da maior parte do dano de quem grava nos últimos `window` ms (skill de elemento fixo, ou o da arma:
    conversor/encantamento ativo, senão Neutro). None sem golpes."""
    import dedoduro
    agg = {}
    st = [(ef, s, e, c.status_val.get((a, ef, s), -1)) for a, ef, s, e in c.statuses(c.me)
          if ef in dedoduro.ENDOWS or ef == dedoduro.WEAPONPROPERTY]
    for h in c.hits:
        if not h.out or h.src != c.me or h.dmg <= 0 or not t - window <= h.t <= t:
            continue
        el = dedoduro.hit_element(h.skill)
        if el == "Weapon":
            el = "Neutral"
            for ef, s, e, v in st:
                if s <= h.t <= e:
                    if ef in dedoduro.ENDOWS:
                        el = dedoduro.ENDOWS[ef]
                    elif 0 <= v < len(dedoduro.ELEMENTS):
                        el = dedoduro.ELEMENTS[v]
        agg[el] = agg.get(el, 0) + h.dmg
    return max(agg, key=agg.get) if agg else None


def attack_element(c, src, skill):
    """Propriedade de um ataque de monstro: a fixa da skill; ataque básico e skills que usam a arma são neutros
    (monstro não tem arma). Para jogadores (arma desconhecida) devolve None."""
    import dedoduro                     # importa aqui: dedoduro importa este módulo
    if skill in MIXED_ELEMENT_SKILLS:
        return "Mixed"
    el = dedoduro.hit_element(skill)
    if el != "Weapon":
        return el
    e = c.entities.get(src)
    return None if src == c.me or (e is not None and e.kind == "pc") else "Neutral"


def death_window_start(c, aid, t, max_hp=None, window=DEATH_CARD_MS):
    """Desde quando o dano conta para a morte em `t`: os `window` ms antes, cortados na última vez que a vida
    voltou a 95% ou mais (ex.: tomou um Cometa, se curou e morreu num Tetra Vortex: só o Tetra conta) ou
    na morte anterior (morreu, voltou e morreu de novo)."""
    start = t - window
    prev = None
    for st, hp, mx in c.hp_log.get(aid, []):
        if hp is None or st >= t:
            continue
        top = mx or max_hp
        # só uma subida até 95%+ é cura: uma leitura de vida cheia logo depois de um golpe pode ser só o dano que
        # ainda não caiu (o jogo manda o golpe antes de tirar a vida), e esse golpe tem que contar
        if start < st and top and hp >= HEALED_FRAC * top and prev is not None and hp > prev:
            start = st
        prev = hp
    for dt, a in c.death_log:
        if a == aid and start < dt < t:
            start = dt
    return start


def death_card(c, aid, t, window=DEATH_CARD_MS):
    """Resumo curto de uma morte para o widget: o golpe final e as principais fontes de dano nos `window` ms antes
    (desde a última cura até 95% da vida, se houve), agrupadas por (monstro, skill), com a propriedade do ataque e a
    parte de cada uma no dano recebido."""
    rec = death_recap(c, aid, t)
    start = death_window_start(c, aid, t, rec["max_hp"], window)
    groups = collections.OrderedDict()

    def add(name, skill, element, dmg, src=None):
        g = groups.setdefault((name, skill), dict(source=name, skill=skill, element=element, dmg=0, hits=0,
                                                  mobs=set(), killing=False, job=None))
        g["dmg"] += dmg
        g["hits"] += 1
        if src is not None:
            g["mobs"].add(src)
            e = c.entities.get(src)
            if g["job"] is None and e is not None and e.kind != "pc" and src != c.me:
                g["job"] = e.job

    # o golpe que matou sempre conta: às vezes a vida só cai mais de 1 s depois do pacote do golpe, e uma cura no
    # meio desse tempo pareceria "antes" dele
    kh = rec["kill_hit"] or next((h for h in reversed(c.hits) if not h.out and h.dst_raw == aid and h.dmg > 0
                                  and not h.miss and t - 3000 <= h.t <= t + 300), None)
    for h in c.hits:
        if h.out or h.dst_raw != aid or h.miss or h.dmg <= 0 or not (start < h.t <= t + 300 or h is kh):
            continue
        add(c.name_of(h.src), meter.skill_name(h.skill), attack_element(c, h.src, h.skill), h.dmg, h.src)
    for r in rec["rows"]:                # armadilhas e HP perdido sem golpe visível
        if r["kind"] == "dano" and t + r["rel"] > start and r["dmg"] and r["source"] in (
                TRAP_NAME, _("Sem golpe visível")):
            add(r["source"], _("Armadilha") if r["source"] == TRAP_NAME else _("HP perdido"), None, r["dmg"])
    hp_seen = [(st, hp) for st, hp, mx in c.hp_log.get(aid, []) if start <= st <= t + 300 and hp is not None]
    if rec["special"]:
        # explosão sem pacote de dano / golpe de fora da tela: levou a vida que restava
        add(c.name_of(rec["special_src"]), rec["skill"], None, rec["hp_before"] or 0, rec["special_src"])
    elif not groups and rec["no_hit"]:
        # a vida caiu sem nenhum golpe no replay (efeito do mapa, algo fora da tela...): mostra quanto caiu
        before = [hp for st, hp in hp_seen if st < t and hp]
        if before:
            add(_("Sem golpe visível"), _("HP perdido"), None, before[-1])
    fusion = None
    if rec["fusion"]:
        # União Solar, Lunar e Estelar: cada ataque custa 2% da vida e atacar com 20% ou menos mata. O que a vida
        # caiu além dos golpes é dela, e é ela que matou
        drops = sum(max(0, a[1] - b[1]) for a, b in zip(hp_seen, hp_seen[1:]))
        hit_dmg = sum(g["dmg"] for g in groups.values())
        cost = max(0, drops - hit_dmg) or rec["hp_last"] or 0
        add(_("União Solar"), _("custo de HP dos ataques"), None, cost)
        fusion = groups[(_("União Solar"), _("custo de HP dos ataques"))]
    total = sum(g["dmg"] for g in groups.values())
    killer = c.name_of(rec["special_src"] if rec["special"] else (kh.src if kh is not None else 0))
    for g in groups.values():
        g["share"] = g["dmg"] / float(total) if total else 0.0
        g["count"] = len(g["mobs"])
        if fusion is not None:
            g["killing"] = g is fusion
        else:
            g["killing"] = (g["source"] == (TRAP_NAME if rec["trap"] else killer) and g["skill"] == rec["skill"])
        del g["mobs"]
    sources = sorted(groups.values(), key=lambda g: -g["dmg"])
    # Dor Máxima: o golpe no chefe que foi refletido (mesmo instante, o reflexo é ~11% dele)
    reflected = None
    if kh is not None and kh.skill == MAXPAIN_ATK and fusion is None:
        lo, hi, mid = MAXPAIN_RATIO
        trig = [h for h in c.hits if h.out and h.dst == kh.src and h.dmg > 0 and kh.t - 60 <= h.t <= kh.t + 30
                and lo <= kh.dmg / float(h.dmg) <= hi]
        if trig:
            h = min(trig, key=lambda x: abs(kh.dmg / float(x.dmg) - mid))
            reflected = dict(who=c.name_of(h.src), mine=h.src == aid, skill=meter.skill_name(h.skill), dmg=h.dmg)
    # o monstro do desenho: o do golpe final; numa armadilha, o que mais bateu; na União, nenhum (foi ela que matou)
    kill = next((g for g in sources if g["killing"]), None)
    sprite_mob = kill["job"] if kill is not None and kill["job"] else (None if fusion is not None else next(
        (g["job"] for g in sources if g["job"]), None))
    # quantas vezes `aid` já morreu neste encontro (contando esta): o título do widget vai mudando
    encs = [e for e in c.encounters() if e.start <= t]
    since = encs[-1].start if encs else 0
    nth = max(1, sum(1 for dt, a in c.death_log if a == aid and since <= dt <= t))
    return dict(rec, sources=sources, total=total, hits=sum(g["hits"] for g in sources), window=t - start, nth=nth,
                healed=start > t - window, reflected=reflected,
                killing_element=kill["element"] if kill is not None else None, sprite_mob=sprite_mob)


def _killer_aid(c, aid, t):
    """Quem deu o último golpe com dano (até 3 s antes da morte)."""
    for h in reversed(c.hits):
        if not h.out and h.dst_raw == aid and h.dmg > 0 and t - 3000 <= h.t <= t + 300:
            return h.src
    return None


def deaths(c, rng=None):
    """Mortes de jogadores (você, o grupo e quem estava na tela) no recorte."""
    out = []
    for t, aid in c.death_log:
        if not _in(rng, t):
            continue
        e = c.entities.get(aid)
        if aid == c.me or (e is not None and e.kind == "pc"):
            out.append(death_recap(c, aid, t))
    return out


# --- buffs -----------------------------------------------------------------------

def _windows(c, rng):
    """Trechos em combate (encontros) dentro do recorte."""
    out = []
    for enc in c.encounters():
        a, b = enc.start, (c.now if c.is_live(enc) else enc.last)
        cuts = [a] + [x for p in enc.pauses for x in p] + [b]      # tira as trocas de fase
        for s, e in zip(cuts[::2], cuts[1::2]):
            if rng is not None:
                s, e = max(s, rng[0]), min(e, rng[1])
            if e > s:
                out.append((s, e))
    return out


def _overlap(s, e, windows):
    return sum(max(0, min(e, b) - max(s, a)) for a, b in windows)


def _dead_spans(c, aid):
    """Trechos em que `aid` estava morto: da morte até voltar a agir (bater ou receber buff)."""
    spans = []
    starts = sorted(s for a, e, s, _end in c.statuses(aid)
                    if meter.status_kind(e) in ("Grupo/suporte", "Consumível"))
    for t, a in c.death_log:
        if a != aid:
            continue
        # voltou quando bateu de novo ou recebeu um buff de verdade (alguns status chegam junto com a morte)
        back = [h.t for h in c.hits if h.out and h.src == aid and h.t > t][:1]
        back += [s for s in starts if s > t + 1000][:1]
        spans.append((t, min(back) if back else c.now))
    return spans


def _subtract(windows, holes):
    out = []
    for a, b in windows:
        parts = [(a, b)]
        for x, y in holes:
            nxt = []
            for s, e in parts:
                if y <= s or x >= e:
                    nxt.append((s, e))
                    continue
                if x > s:
                    nxt.append((s, x))
                if y < e:
                    nxt.append((y, e))
            parts = nxt
        out += parts
    return out


def buff_uptime(c, aid, rng):
    """Buffs de `aid`: % do tempo em combate (vivo) em que estiveram ativos."""
    wins = _subtract(_windows(c, rng), _dead_spans(c, aid))
    total = sum(b - a for a, b in wins)
    agg = {}
    first = wins[0][0] if wins else None

    def key_of(a, efst, s):
        # transformação de carta: uma linha por monstro ("Transformação Grand Pere", a da Carta Jitterbug)
        return (efst, c.status_label(a, efst, s)) if efst == meter.TRANSFORM_EFST else efst
    for a, efst, s, e in c.statuses(aid):
        if rng is not None and (e < rng[0] or s > rng[1]):
            continue
        if meter.status_kind(efst) == "Sistema":
            continue
        k = key_of(a, efst, s)
        r = agg.get(k)
        if r is None:
            r = agg[k] = dict(efst=efst, name=c.status_label(a, efst, s), kind=meter.status_kind(efst),
                              on_ms=0, count=0, at_start=False, active=False, left=None)
            if efst == meter.TRANSFORM_EFST:
                r["mob"] = c.status_val.get((a, efst, s)) or 0
        r["on_ms"] += _overlap(s, e, wins)
        r["count"] += 1
        if first is not None and s <= first <= e:
            r["at_start"] = True
    for (a, efst), (s, tot, left) in c.status_on.items():
        # ativo: ligado e dentro do tempo que o jogo mandou (passado dele sem o "acabou", acabou: meter.active_end)
        k = key_of(a, efst, s)
        if a == aid and k in agg and c.status_active((a, efst)):
            agg[k]["active"] = True
            if left and left < 9999 * 1000:
                agg[k]["left"] = max(0, left - (c.now - c.status_seen.get((a, efst), s)))
    merged = {}
    for r in agg.values():
        m = merged.get(r["name"])
        if m is None:
            merged[r["name"]] = r
        else:
            m["on_ms"] = max(m["on_ms"], r["on_ms"])
            m["count"] += r["count"]
            m["at_start"] = m["at_start"] or r["at_start"]
            m["active"] = m["active"] or r["active"]
            m["left"] = m["left"] if m["left"] is not None else r["left"]
    rows = []
    for r in merged.values():
        r["uptime"] = (r["on_ms"] / total) if total else None
        rows.append(r)
    order = {"Grupo/suporte": 0, "Consumível": 1, "Classe/outros": 2, "Outro": 3, "Serviço": 4}
    rows.sort(key=lambda r: (order.get(r["kind"], 9), -(r["uptime"] or 0), r["name"]))
    return rows, total


def buff_desc(r):
    """A coluna "Efeito" de uma linha de buff_uptime: o texto do jogo; na transformação de carta (a Transformação
    Grand Pere), quantas vezes ativou e o que ela faz (vem em rajadas de poucos segundos: o tempo ativo sozinho diz
    pouco)."""
    if r.get("mob") is not None:
        times = _("ativou 1 vez") if r["count"] == 1 else _("ativou %d vezes") % r["count"]
        return "%s · %s" % (times, meter.transform_desc(r["mob"]))
    return meter.status_desc(r.get("efst"))


def mob_debuffs(c, rng, key, group=True):
    """Debuffs no monstro durante o tempo em que ele apanhou."""
    members = {key} | ({a for a, root in c.alias.items() if root == key} if group else set())
    span = [h.t for h in out_hits(c, rng) if _mob_key(h, group) == key]
    if not span:
        return [], 0
    win = [(span[0], span[-1])]
    total = span[-1] - span[0]
    agg = {}
    for a, efst, s, e in c.statuses():
        if a not in members or e < win[0][0] or s > win[0][1]:
            continue
        r = agg.get(efst)
        if r is None:
            r = agg[efst] = dict(efst=efst, name=meter.status_name(efst), on_ms=0, count=0,
                                 important=efst in meter.MOB_DEBUFFS)
        r["on_ms"] += _overlap(s, e, win)
        r["count"] += 1
    rows = [dict(r, uptime=(r["on_ms"] / total) if total else None) for r in agg.values()]
    rows.sort(key=lambda r: (not r["important"], -(r["uptime"] or 0)))
    return rows, total


# --- áreas no chão ------------------------------------------------------------------

AREA_ERASERS = {483, 288, 285, 286, 287}   # Ganbantein, Proteger Terreno e os três campos (um troca o outro)
AREA_ERASE_MS = 300


def cell_players(c, cell, t, aids=None):
    """Jogadores que estavam em cima da célula no instante t (ou colados nela, a 1 célula, se ninguém estava
    exatamente em cima). Vazio quando não há ninguém."""
    if cell is None:
        return []
    if aids is None:
        aids = [a for a in list(c.pos_t) if a == c.me or (a in c.entities and c.entities[a].kind == "pc")]
    best, out = 2, []
    for a in aids:
        p = c.pos_at(a, t)
        if p is None:
            continue
        d = max(abs(p[0] - cell[0]), abs(p[1] - cell[1]))
        if d < best:
            best, out = d, [a]
        elif d == best:
            out.append(a)
    return out


def ground_use_on(c, u, aids=None):
    """Em cima de quem caiu uma skill usada numa célula (`u` é um uso de c.uses sem alvo). O Ganbantein do
    Betelgeuse cai na célula de um jogador (94 de 106 nos replays), quase sempre em quem o chefe está batendo."""
    return cell_players(c, c.ground_cells.get((u[0], u[2], u[4])), u[0], aids)


def area_eraser(c, area, t):
    """O uso (de c.uses) que apagou a área no instante t: alguém usou, na mesma hora, uma skill que apaga ou troca
    o que está no chão (Ganbantein, Proteger Terreno, outro campo). None quando só acabou o tempo."""
    for u in c.uses:
        if u[3] == 0 and abs(u[0] - t) <= AREA_ERASE_MS and u[4] in AREA_ERASERS:
            if u[4] == area["skill"] and abs(u[0] - area["t"]) <= AREA_ERASE_MS:
                continue                          # o próprio lançamento desta área
            return u
    return None


AREA_BITE_CELLS = 4           # o Ganbantein apaga as células até 4 de onde cai (9×9)
AREA_BITE_GAP_MS = 100        # células que saem juntas: os pacotes chegam no mesmo instante ou com poucos ms


def area_bites(c, area, s, e):
    """Pedaços que um monstro apagou da área sem acabar com ela: o Ganbantein apaga as células até 4 de onde caiu, e
    o resto fica no chão (no dsads.rrf, 35 das 49 células do Vulcão; as 14 da borda ficaram até ele ser refeito).
    [(instante, células apagadas, células no chão antes, uso)] dentro do trecho (s, e); o fim do trecho fica de fora
    (ali ela saiu inteira, e area_end_cause conta). Só vale o uso que caiu perto das células que saíram."""
    units = area["units"]
    ends = sorted({u[1] for u in units if u[1] is not None and s <= u[1] < e})
    groups = []
    for t in ends:
        if groups and t - groups[-1][-1] <= AREA_BITE_GAP_MS:
            groups[-1].append(t)
        else:
            groups.append([t])
    out = []
    for g in groups:
        ta, tb = g[0], g[-1]
        gone = [u for u in units if u[1] is not None and ta <= u[1] <= tb]
        before = [u for u in units if u[0] < ta and (u[1] is None or u[1] >= ta)]
        if not gone or len(gone) >= len(before):
            continue                       # saiu inteira (um fim de trecho), ou não havia nada antes
        best = None
        for u in c.uses:
            if u[3] != 0 or u[4] not in AREA_ERASERS or abs(u[0] - ta) > AREA_ERASE_MS or c.is_friendly(u[2]):
                continue
            cell = c.ground_cells.get((u[0], u[2], u[4]))
            if cell is None:
                best = best or (99, u)
                continue
            dist = min(max(abs(x - cell[0]), abs(y - cell[1])) - r for _s, _e, x, y, r in gone)
            if dist <= AREA_BITE_CELLS and (best is None or dist < best[0]):
                best = (dist, u)
        if best is not None:
            out.append((ta, len(gone), len(before), best[1]))
    return out


def area_bite_text(c, u):
    """Quem apagou o pedaço da área (e em cima de quem a skill caiu)."""
    text = _("apagadas por %s (%s)") % (meter.skill_name(u[4]), c.name_of(c.resolve(u[2])))
    on = ground_use_on(c, u)
    if on:
        text += _(", que caiu em %s") % ", ".join(c.name_of(a) for a in on)
    return text


def area_end_cause(c, area, t):
    """Texto de por que a área saiu do chão no instante t (vazio quando só acabou o tempo). Quando foi skill de
    monstro, diz também em cima de quem ela caiu."""
    u = area_eraser(c, area, t)
    if u is None:
        return ""
    text = _("apagada por %s (%s)") % (meter.skill_name(u[4]), c.name_of(c.resolve(u[2])))
    if not c.is_friendly(u[2]):
        on = ground_use_on(c, u)
        if on:
            text += _(", que caiu em %s") % ", ".join(c.name_of(a) for a in on)
    return text


def item_opts(it):
    """Os textos das opções aleatórias de um item ("ATQ +5%")."""
    out = []
    for oid, val, _param in it.options:
        fmt_ = meter.game_name("option", oid, meter.RANDOM_OPTIONS.get(str(oid)))
        if fmt_:
            try:
                out.append(fmt_ % val if "%d" in fmt_ else fmt_.replace("%%", "%"))
            except (TypeError, ValueError):
                out.append(fmt_.replace("%%", "%"))
    return out


def equipment(c, t):
    """O que estava vestido no instante t: uma linha por slot, com o texto inteiro do item e os pedaços dele
    (refino, grau, cartas e encantamentos, opções) para o painel com os ícones."""
    return [dict(slot=label, item=meter.item_text(it), item_id=it.item_id, name=meter.item_name(it.item_id),
                 refine=it.refine, grade=meter.GRADES.get(it.grade, ""),
                 cards=[cid for cid in it.cards if cid > 0 and str(cid) in meter.ITEMS], opts=item_opts(it))
            for label, it in c.equipment_at(t)]


EQUIP_MERGE_MS = 3000         # trocas seguidas (um conjunto inteiro) contam como uma


def equip_moments(c):
    """[(t, [rótulos dos slots que mudaram])]: o início da gravação e cada troca de equipamento de quem grava."""
    out = [(0, [])]
    prev = None
    for t, state in c.equip_log:
        if prev is None:
            prev = state
            continue
        changed = [label for bit, label in meter.EQUIP_SLOTS if state.get(bit) is not prev.get(bit)]
        prev = state
        if not changed:
            continue
        if len(out) > 1 and t - out[-1][0] <= EQUIP_MERGE_MS:
            out[-1] = (t, out[-1][1] + [x for x in changed if x not in out[-1][1]])
        else:
            out.append((t, changed))
    return out


# --- MVP e saque ------------------------------------------------------------------------------------------------
# As regras do jogo (rAthena: mob_dead, get_mvp_player, pc_takeitem e map_addflooritem), conferidas com o MVP que o
# jogo anunciou: acertou 106 de 106 lutas gravadas (2026-11-24). Vale só o registro de dano do monstro que morreu (no
# Betelgeuse, a última fase: somando todas as fases a conta errava 4 de 106), e o dano dos espíritos do Mestre
# Elemental conta para o dono (sem ele a conta errava 1). O dano recebido nunca decidiu um MVP nas gravações: entra
# porque é a regra do rAthena.
LOOT_FIRST_BONUS = 0.30       # o primeiro da lista de dano ganha 30% do dano total, só na conta do saque
LOOT_TURNS_MS = (0, 3000, 5000, 7000)     # quando cada um pode pegar um item do chefe: 1º, 2º, 3º e os demais
LOOT_SLACK_MS = 300           # folga do relógio do replay ao conferir quem pegou na vez de quem
MVP_ANNOUNCE_MS = 3000        # o anúncio do MVP chega junto com a morte do chefe
OWN_ENTRY = ("homun", "pet")  # homúnculo e mascote têm linha própria no registro: não somam no MVP do dono
TURN_NAMES = ("1º", "2º", "3º", "qualquer um")


def _is_player(c, aid):
    e = c.entities.get(aid)
    return aid == c.me or (e is not None and e.kind == "pc")


def _dead_when(c, aid, t, hits):
    """True se `aid` estava morto no instante t: morreu antes e não deu sinal de vida depois (ressurreição, HP acima
    de 0 ou um golpe dele no chefe)."""
    last = None
    for when, a in c.death_log:
        if a == aid and when <= t:
            last = when
    if last is None:
        return False
    if any(a == aid and last < when <= t for when, a in c.res_log):
        return False
    if any(hp and last + 300 < when <= t for when, hp, _m in c.hp_log.get(aid, ())):
        return False
    return not any(h.raw == aid and last + 300 < h.t <= t for h in hits)


def boss_death(c, key, rng=None):
    """(forma que morreu, quando) de uma luta contra chefe, ou None se ele não morreu (no recorte). A forma que morreu
    é a última que apanhou (cada fase do Betelgeuse é um monstro novo)."""
    first, last = {}, 0
    for h in out_hits(c, None):
        if h.dst == key:
            first.setdefault(h.dst_raw, h.t)
            last = max(last, h.t)
    if not first:
        return None
    final = max(first, key=first.get)
    t = c.deaths.get(final)
    if t is None or t < last - 5000 or (rng and not rng[0] <= t <= rng[1]):
        return None
    return final, t


def _owner(entry):
    return entry[0] if isinstance(entry, tuple) else entry


def _loot_turn(a, ranked, share, party):
    """Vez de `a` pegar os itens do chefe: 0 = 1º, 1 = 2º, 2 = 3º, 3 = os demais. Com os itens divididos no grupo,
    quem é do grupo de um dos três pega na vez dele."""
    turn = ranked.index(a) if a in ranked else 3
    if share and a in party:
        turn = min([turn] + [i for i, b in enumerate(ranked) if b in party])
    return turn


def _secs(ms):
    return _fmt_dec("%.1f s" % (ms / 1000.0))


def _turn_txt(turn, by_party=False):
    """A vez de pegar os itens do chefe, por extenso: "1º, logo", "2º, a partir de 3 s"... (com os itens divididos
    no grupo, quem é do grupo de um dos três pega na vez dele: "1º, pelo grupo")."""
    when = _("logo") if turn == 0 else _("a partir de %d s") % (LOOT_TURNS_MS[turn] // 1000)
    name = _(TURN_NAMES[turn]) + (" (" + _("pelo grupo") + ")" if by_party and turn < 3 else "")
    return "%s, %s" % (name, when)


def _items_txt(drops):
    """Os itens do chefe que alguém pegou, juntando os iguais: "Elunium ×3, Carta Bafomé"."""
    total = collections.OrderedDict()
    for d in drops:
        total[d["name"]] = total.get(d["name"], 0) + (d["count"] or 1)
    return ", ".join(n if k <= 1 else "%s ×%d" % (n, k) for n, k in total.items())


def mvp_loot(c, key, rng=None):
    """Quem ficou com o MVP e com o saque de um chefe morto, e por quê. None se ele não morreu (no recorte).
    MVP (só chefes MVP): a maior conta de dano causado + dano recebido dos ataques normais do chefe, entre quem estava
    vivo quando ele morreu; as invocações contam para o dono e o homúnculo e o mascote têm conta própria (que também
    dá o MVP ao dono). Saque: o dano de cada jogador vivo com todas as invocações, mais 30% do dano total para o
    primeiro da lista (o primeiro a bater ou a apanhar do chefe que estava vivo na hora); os três maiores têm a vez de
    pegar os itens: só o 1º nos primeiros 3 s, o 2º a partir de 3 s, o 3º a partir de 5 s, qualquer um a partir de 7 s."""
    got = boss_death(c, key, rng)
    if got is None:
        return None
    boss, td = got
    lim = td + 50
    forms = {h.dst_raw for h in out_hits(c, None) if h.dst == key and h.t <= lim}
    hits = [h for h in out_hits(c, None) if h.dst_raw == boss and h.t <= lim]
    dealt, mvp_dealt, tanked, first = collections.Counter(), collections.Counter(), collections.Counter(), {}
    total = 0
    for h in hits:
        total += h.dmg
        if not _is_player(c, h.src):
            continue
        dealt[h.src] += h.dmg
        e = c.entities.get(h.raw)
        entry = (h.src, e.kind) if h.raw != h.src and e is not None and e.kind in OWN_ENTRY else h.src
        mvp_dealt[entry] += h.dmg
        first[entry] = min(first.get(entry, h.t), h.t)
    for h in in_hits(c, None):
        if h.raw != boss or h.skill or h.t > lim or h.dmg <= 0:
            continue
        e = c.entities.get(h.dst_raw)
        if _is_player(c, h.dst_raw):
            entry = h.dst_raw
        elif e is not None and e.kind in OWN_ENTRY and _is_player(c, h.dst):
            entry = (h.dst, e.kind)
        else:
            continue
        tanked[entry] += h.dmg
        first[entry] = min(first.get(entry, h.t), h.t)
    order = sorted(first, key=lambda e: (first[e], str(e)))         # a ordem do registro de dano do chefe
    players = []
    for e in order:
        if _owner(e) not in players:
            players.append(_owner(e))
    dead = {a: _dead_when(c, a, td, hits) for a in players}
    score = {e: mvp_dealt.get(e, 0) + tanked.get(e, 0) for e in order}
    alive = [e for e in order if not dead[_owner(e)]]
    is_mvp = c.is_mvp(boss)
    mvp_entry = max(alive, key=lambda e: score[e]) if is_mvp and alive else None    # empate: quem entrou antes
    mvp = _owner(mvp_entry) if mvp_entry is not None else None
    top_entry = max(order, key=lambda e: score[e]) if order else None
    first_pl = _owner(alive[0]) if alive else None
    bonus = int(total * LOOT_FIRST_BONUS) if first_pl is not None else 0
    loot = {a: dealt.get(a, 0) + (bonus if a == first_pl else 0) for a in players if not dead[a]}
    ranked = sorted(loot, key=lambda a: (-loot[a], players.index(a)))[:3]
    real = next((a for t, a in c.mvp_log if abs(t - td) <= MVP_ANNOUNCE_MS), None) if is_mvp else None
    share = c.item_share_at(td) if hasattr(c, "item_share_at") else None
    party = set(getattr(c, "party", ())) | {c.me}
    prizes = [meter.item_name(item) for t, item in c.mvp_items if abs(t - td) <= MVP_ANNOUNCE_MS]
    rows = []
    for a in players:
        mine = [e for e in order if _owner(e) == a]
        best = max(mine, key=lambda e: score[e])
        turn = None if dead[a] else _loot_turn(a, ranked, bool(share), party)
        own_turn = ranked.index(a) if a in ranked else 3
        mvp_txt = " ".join(x for x in (_("MVP") if a == mvp else "", "★" if a == real else "") if x)
        if mvp_txt and a == c.me and prizes:
            mvp_txt += " · " + _("prêmio na bolsa: %s") % ", ".join(prizes)
        rows.append(dict(key=a, aid=a, name=c.name_of(a), job=job_of(c, a), me=a == c.me, dealt=dealt.get(a, 0),
                         tanked=sum(tanked.get(e, 0) for e in mine), score=score[best],
                         state=_("morto") if dead[a] else _("vivo"), dead=dead[a],
                         bonus=bonus if a == first_pl else None, loot=loot.get(a),
                         rank=_(TURN_NAMES[ranked.index(a)]) if a in ranked else None, turn=turn,
                         turn_txt=_turn_txt(turn, turn != own_turn) if turn is not None else _("morto: sem vez"),
                         mvp_txt=mvp_txt or "—", mvp=a == mvp, real=a == real))
    rows.sort(key=lambda r: (-r["score"], r["name"]))
    # os itens que o chefe deixou cair: quem pegou, depois de quanto tempo e se era a vez dele
    drops = []
    for dr in c.drops:
        mob = dr.get("mob_ent")
        if not dr["fell"] or mob is None or mob.aid != boss or not td - 200 <= dr["t"] <= td + meter.LOOT_KILL_MS:
            continue
        by = dr["by"] if dr["by"] is not None else (c.me if dr["mine"] else None)
        after = dr["gone"] - dr["t"] if dr["gone"] is not None else None
        if by is not None:
            who = c.name_of(by)
        else:
            who = _("ninguém à vista") if after is not None else _("ficou no chão")
        row = dict(key="%d|%d" % (dr["t"], id(dr)), item=dr["item"], name=meter.item_name(dr["item"]),
                   count=dr["count"], by=by, by_name=who, after=None if after is None else _secs(after), ok=None,
                   turn_txt="")
        if by is not None and after is not None:
            turn = _loot_turn(by, ranked, share, party)
            row["ok"] = after + LOOT_SLACK_MS >= LOOT_TURNS_MS[turn]
            row["turn_txt"] = _("vez do %s") % _(TURN_NAMES[turn]) if turn < 3 else _("vez de qualquer um")
            if not row["ok"] and share is None:
                # o replay não disse se o grupo divide os itens: dividindo, quem é do grupo de um dos três pega na vez
                # dele (assim foram todos os casos vistos: os três e quem pegou eram do mesmo grupo)
                turn = _loot_turn(by, ranked, True, party)
                if after + LOOT_SLACK_MS >= LOOT_TURNS_MS[turn]:
                    row["ok"] = None
                    row["turn_txt"] = _("vez do %s, se o grupo divide os itens") % _(TURN_NAMES[turn])
            if row["ok"] is False:
                row["turn_txt"] += " · " + _("pegou antes da vez")
        drops.append(row)
    # quem ficou com o quê: os itens do chefe de cada um, juntando os iguais
    got = collections.defaultdict(list)
    for d in drops:
        if d["by"] is not None:
            got[d["by"]].append(d)
    for a in got:
        if a not in players:          # pegou sem estar no registro de dano do chefe: a vez de qualquer um
            turn = _loot_turn(a, ranked, bool(share), party)
            rows.append(dict(key=a, aid=a, name=c.name_of(a), job=job_of(c, a), me=a == c.me, dealt=0, tanked=0,
                             score=0, state=_("vivo"), dead=False, bonus=None, loot=None, rank=None, turn=turn,
                             turn_txt=_turn_txt(turn, turn != 3), mvp_txt="—", mvp=False, real=False, outside=True))
    for r in rows:
        r["got_txt"] = _items_txt(got.get(r["aid"], ())) or _("nada")
    # por quê, em frases: o que vale para as duas contas, as do MVP e as do saque, cada uma na sua parte
    common, mvp_lines, loot_lines = [], [], []
    nm = c.name_of
    if len(forms) > 1:
        common.append(_("Conta só o dano na forma que morreu: o jogo decide pelo registro do monstro que morreu, e "
                        "cada fase é um monstro novo."))
    if is_mvp:
        if mvp is not None:
            mvp_lines.append(_("MVP: %s, com a maior conta de dano causado + dano recebido dos ataques normais do "
                               "chefe (%s) entre quem estava vivo quando ele morreu.")
                             % (nm(mvp), _fmt_full(score[mvp_entry])))
        top = _owner(top_entry) if top_entry is not None else None
        if top is not None and dead[top] and top != mvp:
            mvp_lines.append(_("%s tinha a maior conta (%s), mas estava morto na hora: quem está morto não ganha "
                               "MVP.") % (nm(top), _fmt_full(score[top_entry])))
        if mvp_entry is not None and isinstance(mvp_entry, tuple):
            mvp_lines.append(_("A conta que deu o MVP foi a do homúnculo ou do mascote de %s (eles têm conta "
                               "própria).") % nm(mvp))
        if real is None:
            mvp_lines.append(_("O anúncio de MVP não veio no replay."))
        elif real == mvp:
            mvp_lines.append(_("O jogo confirmou: o anúncio de MVP foi para %s.") % nm(real))
        else:
            mvp_lines.append(_("O jogo anunciou %s como MVP: a conta daqui não bate (dano fora da tela, ou alguém "
                               "que saiu do mapa ou estava morto sem o replay mostrar).") % nm(real))
        if prizes:
            mvp_lines.append(_("Prêmio de MVP direto na sua bolsa: %s.") % ", ".join(prizes))
        mvp_lines.append(_("O MVP não tira nada do saque: os itens do chefe seguem a conta do saque, abaixo."))
    else:
        loot_lines.append(_("%s não é MVP: não há prêmio de MVP, só a vez de pegar os itens.") % nm(boss))
    if ranked:
        turns = ["%s %s" % (nm(a), _turn_txt(i)) for i, a in enumerate(ranked)]
        loot_lines.append(_("Vez de pegar os itens do chefe: %s; depois de 7 s, qualquer um.") % "; ".join(turns))
    if first_pl is not None:
        loot_lines.append(_("%s foi o primeiro a bater ou a apanhar do chefe: ganhou 30%% do dano total (+%s) na "
                            "conta do saque (não na do MVP).") % (nm(first_pl), _fmt_full(bonus)))
        started = _owner(order[0])
        if started != first_pl:
            loot_lines.append(_("Quem começou foi %s, mas estava morto na hora: o bônus passou para o próximo da "
                                "lista.") % nm(started))
        if share:
            loot_lines.append(_("O grupo divide os itens: quem é do grupo de um dos três pega na vez dele."))
    if drops:
        who_got = ["%s: %s" % (nm(a), _items_txt(ds)) for a, ds in got.items()]
        left = [d for d in drops if d["by"] is None]
        if left:
            who_got.append(_("ninguém pegou: %s") % _items_txt(left))
        loot_lines.append(_("Quem ficou com o quê: %s.") % " · ".join(who_got))
    else:
        loot_lines.append(_("Nenhum item do chefe caiu no chão à vista nesta gravação."))
    if any(r["ok"] is None and r["by"] is not None and r["after"] is not None for r in drops):
        loot_lines.append(_("O replay não trouxe se o grupo divide os itens: quem pegou cedo só podia se dividisse "
                            "(quem é do grupo de um dos três pega na vez dele)."))
    if any(r["ok"] is False for r in drops):
        loot_lines.append(_("Algum item foi pego antes da vez de quem pegou: o dano de alguém pode ter ficado fora "
                            "da tela."))
    return dict(boss=boss, name=nm(boss), t=td, mvp_boss=is_mvp, forms=len(forms), total=total, mvp=mvp, real=real,
                ranked=ranked, first=first_pl, bonus=bonus, rows=rows, drops=drops, prizes=prizes, share=share,
                common=common, mvp_lines=mvp_lines, loot_lines=loot_lines, lines=common + mvp_lines + loot_lines)
