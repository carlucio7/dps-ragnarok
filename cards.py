# -*- coding: utf-8 -*-
"""Gerenciador de cartões: o que o widget mostra por cima das linhas.

Duas listas:
  * os cartões do programa (resumo da morte, avisos do chefe, resumo da luta, item marcado, Milagre e os avisos do
    rodapé): continuam ligados por padrão, e cada um tem a sua caixa para desligar;
  * os efeitos que a pessoa escolheu acompanhar (qualquer buff, debuff, efeito de chão ou consumível): enquanto
    um deles está ativo, o widget mostra um contador no pé das linhas, com o tempo que falta quando o jogo manda a
    duração (os debuffs no chefe vêm com ela: Garra Sombria 20 s, Cometa 20 s, Pólen 30 s...) ou há quanto tempo
    está ativo quando não manda. Quando acaba, o contador pisca "acabou" por alguns segundos. Um consumível é
    acompanhado pelo item (o nome que a pessoa conhece): o contador começa quando ela usa e segue os efeitos que o
    item ligou.

O chefe em tempo real (2.5.0-teste8; as contas estão em bosslive.py) entra pela mesma lista: três linhas do tipo
"boss" (o HP estimado do chefe da luta, a precisão necessária dele com a chance de acerto de quem grava, e a chance
de crítico) e as skills do chefe que a pessoa escolher ("bskill": a linha aparece quando o chefe conjura ou usa a
skill, com som se ela quiser). Aparecem como qualquer efeito: contador, faixa fixa ou cartão.

Só acompanha o que foi escolhido: sem nada na lista, nada é olhado a cada leitura.
"""

import re

import bosslive
import clientdata
import i18n
import itemping
import meter
import sounds as sndlib
from i18n import _

# cartões do programa: (chave, nome, o que é, chave da configuração que liga/desliga ou None = lista cards_off)
SYSTEM = [
    ("death", "Resumo da morte", "Quando você morre: o golpe que matou e o que veio antes, por 10 s", "death_card"),
    ("boss_element", "Chefe trocou de propriedade ou ficou imune", "Com o que bater e o que evitar, por 5 s", None),
    ("boss_size", "Chefe mudou de tamanho", "O tamanho novo e o de antes, por 5 s", None),
    ("maxpain", "Dor Máxima ligou ou acabou", "Segurar os golpes grandes enquanto ela devolve dano", None),
    ("defense", "Modo defesa (Aquila)", "O dano quase não entra até a defesa cair", None),
    ("relief", "Aliviar muito alto (Betelgeuse)", "Almas ativas e a redução de dano do chefe", None),
    ("def_break", "A defesa caiu (Aquila)", "5 s de dano total", None),
    ("damage_heal", "Chefe se cura com o dano",
     "Por 30 s o dano físico, mágico ou especial vira cura no chefe (o Atroce do Laboratório)", None),
    ("summary", "Resumo da luta contra chefe", "No fim da luta: seu dano, o maior golpe, o MVP, o que caiu, as mortes e os erros graves", "fight_summary"),
    ("session", "Resumo da sessão", "Quando a gravação para: as informações que você escolher", "session_card"),
    ("prod", "Sessão de produção",
     "Ao criar com Preparar Poção, Culinária Avançada, Farmacologia Avançada ou Manipular Poção, e ao abrir um replay "
     "com essas criações: perguntar se quer o modo produção do widget (configure na aba Produtividade)", "prod_ask"),
    ("follow", "Gravação nova com um replay aberto",
     "Com um replay aberto à mão, quando o jogo começa a gravar outro: seguir a gravação nova ou ficar no aberto",
     None),
    ("ping", "Item marcado caiu", "O cartão com o mapa e as coordenadas (o som é à parte)", None),
    ("miracle", "Milagre Solar, Lunar e Estelar", "A faixa dourada quando o Milagre ativa", "alert_miracle"),
    ("buff_end", "Buff importante acabou", "Aviso no rodapé, no meio da luta", "alert_buffs"),
    ("death_foot", "Morte com overkill", "Aviso no rodapé", "alert_death"),
    ("fusion", "HP baixo com a União", "Aviso no rodapé (Mestre Taekwon)", "alert_fusion"),
    ("rec", "Jogo aberto sem gravar", "Lembrete no rodapé", "alert_rec"),
]
BOSS_KEYS = ("boss_element", "boss_size", "maxpain", "defense", "relief", "def_break",
             "damage_heal")                # dependem de alert_boss
MECH_KEY = {"maxpain_on": "maxpain", "maxpain_off": "maxpain", "defense": "defense", "relief": "relief",
            "def_break": "def_break", "heal_phys": "damage_heal", "heal_magic": "damage_heal",
            "heal_misc": "damage_heal"}
GROUPS = ["Debuff no alvo", "Buff de grupo", "Buff de classe e outros", "Consumível", "Efeito de chão", "Chefe",
          "Skill do chefe"]
# palavras a mais na busca das linhas do chefe (não aparecem)
BOSS_WORDS = {bosslive.HP: "vida hp chefe boss mvp monstro", bosslive.HIT: "req hit acerto esquiva flee agi up chefe boss",
              bosslive.CRIT: "critico crit chefe boss"}
KIND_GROUP = {"Grupo/suporte": "Buff de grupo", "Consumível": "Consumível"}
SUGGESTED = [730, 1142, 1183, 22, 1402]       # Garra Sombria, Cometa, Pólen, Lex Aeterna, Avanço Sísmico
# palavras a mais na busca (não aparecem): os jogadores chamam a Transformação Grand Pere de "piano"; o Anel dos
# Nibelungos se chama Harmonic Lick / Fraseo armónico no jogo em inglês e espanhol
RING_WORDS = "anel ring anillo nibelungos nibelungen"
SEARCH_EXTRA = {meter.RING_EFST: RING_WORDS}
TRANSFORM_EXTRA = {meter.PIANO_MOB: "piano carta jitterbug pere"}
# os bônus do Anel dos Nibelungos ("ring", 1 a 11): o de dano físico é o "bônus contra raças" (o usuário)
RING_EXTRA = {meter.RING_PHYSICAL: "contra racas raca ataque fisico"}
NO_TIMER = (9999,)            # "falta 9999 ms": o jogo não diz quanto falta
OVERDUE_MS = 1500             # contador vencido há mais que isso sem o fim ter chegado (alvo fora da tela): some
FLASH_S = 3.0                 # o "acabou" fica esse tempo
SOON_MS = 3000                # faltando menos que isto a linha fica amarela
ROW_CHOICES = (2, 3, 4, 5, 6)
# como um efeito acompanhado aparece no widget; "pin" (fixado na faixa fixa) fica guardado na lista de fixados
SHOWS = ("counter", "pin", "card")
SHOW_TEXT = {"counter": "contador", "pin": "faixa fixa", "card": "cartão"}
DEFAULT_ROWS = 4
MAX_TRACKED = 30
# som de cada efeito acompanhado: quando toca. None = o padrão da aba ("Som quando acabar")
SOUNDS = ("off", "start", "end", "before")
SOUND_TEXT = {"off": "sem som", "start": "ao começar", "end": "ao acabar", "before": "antes de acabar"}
BEFORE_CHOICES = (1, 2, 3, 5, 10, 15, 30, 45, 60, 90, 120, 180, 300)   # "antes de acabar": quantos segundos antes
MAX_BEFORE_S = 600            # dá para digitar qualquer número de segundos até isto
DEFAULT_BEFORE = 3
DEFAULT_TONE = "agudo"                          # os tons são os do aviso de item (itemping.TONES)
# temporizador: a duração que a pessoa escolhe (s); 0 = a do jogo
TIMER_CHOICES = (5, 10, 15, 20, 30, 45, 60, 90, 120, 180, 300, 600)
MAX_TIMER_S = 3600
SOUND_GAP_S = 0.6             # dois sons seguidos ficam pelo menos isso separados (vários efeitos ao mesmo tempo)
# Consumíveis. O jogo avisa "alguém usou o item X" (rrf.P_ITEM_USE) e manda, no mesmo instante, os efeitos que o item
# ligou em quem usou (medido em 2026-12-10 em 98 gravações da captura: 0 ms entre os dois em todos os consumíveis; nos
# pergaminhos que conjuram uma skill o efeito chega ~50 ms depois). Então um item acompanhado segue os efeitos que
# ligaram quando ele foi usado: o nome é o do item (o que a pessoa conhece: "Palitos de FOR", e não "Comida de FOR"),
# o tempo é o do efeito.
ITEM_NEAR_MS = 40             # "no mesmo instante" do uso
ITEM_CAST_MS = 250            # o efeito de um pergaminho que conjura uma skill chega até isto depois do uso
ITEM_SETTLE_MS = 400          # um uso mais velho que isto não é olhado de novo (o efeito dele já chegou)
ITEM_SAME_MS = 200            # dois efeitos postos com menos que isto de diferença vieram do mesmo uso (dois itens
#                               usados em seguida ficam a ~450 ms ou mais um do outro)
ITEM_RESENT_MS = 1500         # um efeito que chega com a duração maior que o que falta (por mais que isto) já vinha
#                               correndo: o jogo mandou de novo depois de uma morte ou de uma troca de mapa
ITEM_FX_FILE = "efeitos_dos_itens.json"       # o que este PC já viu: item -> os efeitos que ele liga
# Consumível sem efeito que dura (poção de cura, item que uma skill gasta: o Ácido Álgido do Atirar Ácido Álgido): o
# contador mostra quantos há na bolsa e desce conforme são gastos, e o som "antes de acabar" toca quando restam N ou
# menos (o mesmo número dos segundos). Item que uma skill gasta para fazer uma invocação (o Frasco de Terrário do
# Cultivar Bárbaro, meter.SUMMON_SKILLS): um contador por invocação viva, com o tempo dela, até acabar ou morrer.
# (O usuário, 2026-12-13.) Quanto esperar antes de dar por encerrada a invocação que sumiu, pelo motivo: morta, na
# hora; fora da tela (o mesmo aviso de quando o tempo dela acaba), o bastante para ela alcançar o dono; numa troca
# de mapa, o bastante para o mapa carregar (ela reaparece com o mesmo número)
SUMMON_GRACE_MS = {"died": 0, "out": 2000, "map": 8000}
# A semente: item -> efeitos, vistos nas mesmas gravações (para o efeito que já estava ativo quando a gravação começa
# ser reconhecido antes do primeiro uso). O que o programa vê depois vale por cima.
ITEM_FX = {
    657: (39,), 22543: (39,), 22544: (38,), 12684: (647,), 12427: (481,), 12424: (480,), 9908: (298,),
    23899: (271, 272, 273, 274, 275, 276, 685), 23898: (867,), 100333: (1065,), 23012: (995,), 22979: (250, 252),
    23549: (248,), 23550: (1031,), 23551: (1033,), 23552: (1032,), 12429: (491,), 12430: (492,), 12431: (493,),
    12432: (494,), 14534: (293,), 14535: (294,), 103272: (42, 1510), 103273: (1509,), 100232: (1170,), 12710: (41,),
    12596: (611,), 23204: (996,), 100061: (664,), 12792: (662,), 14616: (150, 271), 14621: (249, 276),
    12404: (579,), 14586: (305,), 22701: (247,), 12115: (64,), 12020: (64,), 14588: (10,), 14589: (12,),
    14590: (1121,), 14540: (302,),
}
_TAGS = re.compile(r"^(?:\s*\[[^\]]*\]\s*)+")
_FX = {"items": None, "rev": 0, "users": None}
_LINK = {}


# ------------------------------------------------------------------ cartões do programa

def enabled(cfg, key):
    """Este cartão do programa está ligado?"""
    spec = next((s for s in SYSTEM if s[0] == key), None)
    if spec is None:
        return True
    if spec[3]:
        return bool(cfg.get(spec[3], True))
    if key in BOSS_KEYS and not cfg.get("alert_boss", True):
        return False
    return key not in (cfg.get("cards_off") or [])


def set_enabled(cfg, key, on):
    """Liga ou desliga um cartão do programa."""
    spec = next((s for s in SYSTEM if s[0] == key), None)
    if spec is None:
        return
    if spec[3]:
        cfg[spec[3]] = bool(on)
        return
    off = [k for k in (cfg.get("cards_off") or []) if k != key]
    if key in BOSS_KEYS:
        if on and not cfg.get("alert_boss", True):
            # os avisos do chefe estavam todos desligados pelo menu: liga só este
            cfg["alert_boss"] = True
            off = [k for k in off if k not in BOSS_KEYS] + [k for k in BOSS_KEYS if k != key]
    if not on:
        off.append(key)
    cfg["cards_off"] = off
    if all(k in off for k in BOSS_KEYS):
        cfg["alert_boss"] = False
        cfg["cards_off"] = [k for k in off if k not in BOSS_KEYS]


def boss_card_key(info):
    """De que tipo é um aviso do chefe (para a caixa dele no gerenciador)."""
    if info.get("mech"):
        return MECH_KEY.get(info["mech"], "maxpain")
    if info.get("immune") or info.get("element"):
        return "boss_element"
    return "boss_size"


# ------------------------------------------------------------------ efeitos para acompanhar

_CAT = {}


def _gear():
    """A lista de itens do jogo (xp.GEAR), ou None."""
    try:
        import xp
        return xp.GEAR
    except ImportError:
        return None


def item_base(name):
    """"[Evento] Bolinho Divino" -> "Bolinho Divino": as versões de evento, de promoção... são o mesmo consumível."""
    base = _TAGS.sub("", name or "").strip()
    return base or (name or "").strip()


def item_fx():
    """{item: (efeitos que ele liga)}: a semente e, por cima, o que este PC já viu nas gravações."""
    fx = _FX["items"]
    if fx is None:
        fx = dict(ITEM_FX)
        try:
            import gamecache
            raw = gamecache.read_json(ITEM_FX_FILE)
            for k, v in ((raw or {}).get("items") or {}).items():
                ids = tuple(sorted({int(x) for x in v}))
                if ids:
                    fx[int(k)] = ids
        except (ValueError, TypeError, AttributeError):
            pass
        _FX["items"] = fx
    return fx


def _save_fx(fx):
    """Guarda o que foi visto e não está na semente (ao lado da configuração)."""
    import gamecache
    gamecache.write_json(ITEM_FX_FILE, {"v": 1, "items": {str(i): list(v) for i, v in sorted(fx.items())
                                                         if ITEM_FX.get(i) != v}})


def _learn(found):
    """Os efeitos que os usos acabaram de mostrar ({item: [efeitos]}) valem no lugar do que se sabia de cada item
    (o uso seguinte conserta uma coincidência). True se algo mudou."""
    fx = item_fx()
    changed = new = False
    for item, ids in found.items():
        ids = tuple(sorted(set(ids)))
        if ids and fx.get(item) != ids:
            new = new or item not in fx
            fx[item] = ids
            changed = True
    if changed:
        _FX["users"] = None
        _save_fx(fx)
        if new:
            _FX["rev"] += 1                # um item novo entra na busca entre os que têm efeito
    return changed


def _item_rows(g):
    """Os consumíveis da busca: uma linha por nome (as versões "[Evento] ...", "[Promo] ..." juntas), com os itens
    de usar do jogo (itemkind.parse_usable: o que se usa ou que uma skill gasta, sem as caixas, os materiais e os
    itens de missão) e os que este PC já viu ligarem um efeito. Em ordem de nome."""
    display = getattr(g, "display", None) or {}
    plain = getattr(g, "plain", None) or ()
    known = item_fx()
    rows = {}
    for item in sorted(set(plain) | set(known)):
        name = display.get(item)
        if not name:
            name = meter.item_name(item) if item in known else None
            if not name or name == "Item %d" % item:
                continue
        base = item_base(name)
        norm = itemping.norm(base)
        if not norm:
            continue
        row = rows.get(norm)
        if row is None:
            rows[norm] = dict(kind="item", id=item, ids=[item], name=base, group="Consumível", norm=norm,
                              tagged=name != base)
        else:
            row["ids"].append(item)
            if row["tagged"] and name == base:     # o item de nome sem etiqueta representa os outros
                row.update(id=item, tagged=False)
    return list(rows.values())


def catalog():
    """Tudo que dá para acompanhar: [dict(kind "status" | "area" | "ring" | "transform" | "item", id, ids, name,
    group, norm)], sem os status de sistema e de serviço. Status diferentes com o mesmo nome (níveis, versões) viram
    uma entrada só, e
    os itens de mesmo nome também. O efeito de consumível que tem o nome de um item ("Poção de Ouro") fica só como
    item na busca (quem já o acompanhava continua acompanhando)."""
    g = _gear()
    key = (i18n.LANG, clientdata.NAMES.version, id(getattr(g, "display", None)), id(getattr(g, "plain", None)),
           _FX["rev"])
    if _CAT.get("key") == key:
        return _CAT["rows"]
    merged = {}
    for k in meter.EFST:
        try:
            efst = int(k)
        except ValueError:
            continue
        kind = meter.status_kind(efst)
        if kind in ("Sistema", "Serviço") or efst == meter.TRANSFORM_EFST:
            continue                               # (a transformação tem uma entrada por monstro, mais abaixo)
        name = meter.status_name(efst)
        if not name or name.startswith("Status ") or (kind == "Outro" and efst not in meter.MOB_DEBUFFS):
            continue
        if not _named(efst):
            continue                               # só o código interno ("Abyss 002"): ninguém procura por isso
        group = "Debuff no alvo" if efst in meter.MOB_DEBUFFS else KIND_GROUP.get(kind, "Buff de classe e outros")
        row = merged.get((name, group))
        if row is None:
            merged[(name, group)] = dict(kind="status", id=efst, ids=[efst], name=name, group=group,
                                         norm=itemping.norm(name + " " + SEARCH_EXTRA.get(efst, "")))
        else:
            row["ids"].append(efst)
            if efst in SUGGESTED:
                row["id"] = efst
    # o mesmo buff com dois códigos, em grupos diferentes, aparecia duas vezes na busca: "Aumentar Agilidade" é o do
    # Noviço (de grupo) e também o que os monstros usam em si (classe e outros), e quem escolhia o segundo nunca via
    # a skill do Noviço (o usuário, 2026-12-20). Os buffs de mesmo nome viram uma entrada só, no grupo que vem
    # primeiro; os debuffs no alvo e os consumíveis seguem à parte (são outra coisa com o mesmo nome)
    first = {}
    for (name, group), row in sorted(merged.items(), key=lambda kv: GROUPS.index(kv[0][1])):
        if group in ("Debuff no alvo", "Consumível"):
            continue
        keep = first.setdefault(name, row)
        if keep is not row:
            keep["ids"] += row["ids"]
            if row["id"] in SUGGESTED and keep["id"] not in SUGGESTED:
                keep["id"] = row["id"]
            del merged[(name, group)]
    # cada bônus do Anel dos Nibelungos é um efeito à parte (o usuário: "a pessoa escolhe como vai aparecer"), para
    # dar para acompanhar só o que importa (o dano físico racial +20%); o Anel em si continua na lista e mostra qual
    # bônus veio
    rings = [dict(kind="ring", id=n, ids=[n], name=meter.ring_name(n), group="Buff de grupo",
                  norm=itemping.norm(" ".join((meter.ring_name(n), RING_WORDS, RING_EXTRA.get(n, "")))))
             for n in sorted(meter.RING_EFFECTS)]
    # cada transformação de carta ou item é um efeito à parte, pelo monstro (o usuário, 2026-12-15: "gere
    # acompanhamentos específicos para cada transformação"); a busca acha também pelo item que a dá
    forms = []
    for r in meter.transforms():
        name = meter.transform_name(r["id"])
        words = [name, r["name"], meter.monster_name(r["id"]) or "", TRANSFORM_EXTRA.get(r["id"], "")]
        words += [meter.item_name(i) for i in r.get("items") or []]
        forms.append(dict(kind="transform", id=r["id"], ids=list(r.get("ids") or [r["id"]]), name=name,
                          group="Buff de classe e outros", norm=itemping.norm(" ".join(words))))
    effects = list(merged.values())
    items = _item_rows(g)
    taken = {r["norm"] for r in items}
    guess = {}                    # nome do efeito de consumível -> os status dele (o palpite para o item de mesmo nome)
    shown = []
    for r in effects:
        plain = itemping.norm(r["name"])
        if r["group"] == "Consumível":
            guess.setdefault(plain, []).extend(r["ids"])
            if plain in taken:
                continue
        shown.append(r)
    rows = sorted(shown + rings + forms + items, key=lambda r: (GROUPS.index(r["group"]), r["norm"]))
    areas = []
    for skill in sorted(set(meter.AREA_SKILLS.values())):
        name = meter.skill_name(skill)
        areas.append(dict(kind="area", id=skill, ids=[skill], name=name, group="Efeito de chão",
                          norm=itemping.norm(name)))
    rows += areas
    # o chefe em tempo real: o HP, a precisão necessária e o crítico (bosslive.ROWS), e as skills que um chefe usa
    # (a tabela inteira de skills: os chefes usam as de monstro e as de jogador; as de mesmo nome viram uma só)
    boss = [dict(kind="boss", id=i, ids=[i], name=_(name), group="Chefe",
                 norm=itemping.norm(_(name) + " " + BOSS_WORDS.get(i, ""))) for i, name in bosslive.ROWS]
    users = {}                                    # skill -> nomes dos chefes vistos usando (bosslive.boss_skills)
    for mob, ids in bosslive.boss_skills().items():
        who = meter.monster_name(mob)
        for skill in ids if who else ():
            users.setdefault(skill, set()).add(who)
    named = {}
    for k in meter.SKILLS:
        try:
            skill = int(k)
        except ValueError:
            continue
        name = meter.skill_name(skill)
        if not name or (meter.SKILLS[k] or {}).get("parent"):
            continue
        row = named.get(name)
        if row is None:
            row = named[name] = dict(kind="bskill", id=skill, ids=[skill], name=name, group="Skill do chefe",
                                     users=set())
        else:
            row["ids"].append(skill)
        row["users"] |= users.get(skill, set())
    for row in named.values():
        # a busca acha a skill também pelo nome do chefe que a usa ("betelgeuse" lista as dele)
        row["users"] = sorted(row["users"])
        row["norm"] = itemping.norm(" ".join([row["name"]] + row["users"]))
        row["rare"] = not row["users"]            # nenhum chefe visto usando: só aparece na busca pelo nome
    # na frente, as que algum chefe foi visto usando; depois o resto da tabela de skills
    bskills = sorted(named.values(), key=lambda r: (not r["users"], itemping.norm(r["name"])))
    rows += boss + bskills
    _CAT.update(key=key, rows=rows, guess=guess,
                by={(r["kind"], i): r for r in effects + rings + forms + items + areas + boss + bskills
                    for i in r["ids"]})
    return rows


def _named(efst):
    """O status tem nome de verdade (na base em português ou no jogo instalado), não só o código interno?"""
    if efst in meter.MOB_DEBUFFS or efst == meter.TRANSFORM_EFST or meter._pt_has_name(efst):
        return True
    name = clientdata.NAMES.game_name("status", efst)
    return bool(name) and "%" not in name and not name.isupper()


def first_choice(kind, ident=None):
    """Como um efeito entra na lista quando a pessoa não escolheu: uma transformação de carta ou item (a do Grand
    Pere, da Carta Jitterbug, dura 5 s) vale ser vista na hora: cartão com o desenho do monstro e som ao começar (é
    quando soltar a skill forte). As linhas do chefe entram sem som (todo aviso novo nasce em silêncio). O resto
    entra como contador, com o som padrão da aba."""
    if kind in ("boss", "bskill"):
        return dict(sound="off")
    return dict(show="card", sound="start") if kind == "transform" else {}


def migrate(cfg):
    """A configuração de antes de cada transformação ter o acompanhamento dela: até a 2.4.0 havia um só ("Transformação
    Grand Pere e outras", o status 665, que disparava em qualquer transformação; o usuário, 2026-12-15: "O e outras
    gera confusão"). Quem o tinha acompanhava a da Carta Jitterbug: vira a Transformação Grand Pere, na lista e nos
    fixados do widget."""
    old, new = "fx:status:%d" % meter.TRANSFORM_EFST, "fx:transform:%d" % meter.PIANO_MOB
    for t in cfg.get("trackers") or []:
        if isinstance(t, dict) and t.get("kind") == "status" and t.get("id") == meter.TRANSFORM_EFST:
            t["kind"], t["id"] = "transform", meter.PIANO_MOB
            if t.get("where") not in where_choices("transform"):
                t["where"] = "me"
    pins = cfg.get("pins")
    if isinstance(pins, list) and old in pins:
        out = []
        for p in pins:
            p = new if p == old else p
            if p not in out:
                out.append(p)
        cfg["pins"] = out


def short_name(name):
    """"Cometa (Vício Mágico)" -> "Cometa" (para os botões de sugestão)."""
    return name.split(" (")[0]


def entry(kind, ident):
    """A entrada do catálogo de um efeito (por qualquer um dos ids dela), ou None."""
    catalog()
    return _CAT["by"].get((kind, ident))


def search(query, group=None, limit=None):
    """Efeitos cujo nome contém todas as palavras digitadas (sem acento, maiúsculas ou ordem); na frente, os que
    começam com o que foi digitado ("palitos" acha "Palitos de FOR" antes de "Cx Palitos de Laranja[20]"). Sem nada
    digitado, a lista inteira, tipo por tipo (até a 2.3.0 parava em 200 linhas, e os consumíveis e os efeitos de
    chão, que vêm por último, só apareciam buscando pelo nome ou filtrando pelo tipo)."""
    words = itemping.norm(query).split()
    head = " ".join(words)
    first, rest = [], []
    for r in catalog():
        if group and r["group"] != group:
            continue
        if not words and r.get("rare"):
            continue                  # (a tabela inteira de skills não entra na lista sem busca: são 1.400 linhas)
        if all(w in r["norm"] for w in words):
            (first if head and r["norm"].startswith(head) else rest).append(r)
    return (first + rest)[:limit]


def default_where(kind, ident):
    """Onde olhar um efeito por padrão: os debuffs, no alvo; o resto (os bônus do Anel também), em quem grava."""
    if kind in ("boss", "bskill"):
        return "target"
    return "target" if kind == "status" and ident in meter.MOB_DEBUFFS else ("any" if kind == "area" else "me")


def where_choices(kind):
    """Onde dá para olhar um efeito: área no chão, de qualquer um ou só as suas; bônus do Anel e transformação, em
    você ou em qualquer um à vista; consumível, em você (é você quem usa); o resto, em você ou no alvo."""
    return {"area": ("any", "me"), "ring": ("me", "any"), "transform": ("me", "any"),
            "item": ("me",), "boss": ("target",), "bskill": ("target",)}.get(kind, ("me", "target"))


def _int(v, lo, hi, default):
    try:
        v = int(v)
    except (TypeError, ValueError):
        return default
    return v if lo <= v <= hi else default


def tracked(cfg):
    """Os efeitos acompanhados: [dict(kind, id, where, show, sound, before, snd, tone, secs)], só os válidos.
    `show`: "counter" (contador no pé das linhas) ou "card" (cartão enquanto durar); o fixado na faixa fixa é outra
    lista (os fixados do widget). `sound`: quando tocar (SOUNDS) ou None = o padrão da aba; `before`: segundos antes
    de acabar; `snd`: qual som (sounds.KEYS); `tone`: o tom; `secs`: o temporizador escolhido (0 = a do jogo)."""
    out, seen = [], set()
    tones = {name for name, _hz in itemping.TONES}
    for t in cfg.get("trackers") or []:
        try:
            kind, ident = t["kind"], int(t["id"])
        except (KeyError, TypeError, ValueError):
            continue
        if kind == "status" and ident == meter.TRANSFORM_EFST:
            kind, ident = "transform", meter.PIANO_MOB        # a configuração de até a 2.4.0 (ver migrate)
        if kind == "transform":
            row = meter.transform_row(ident)
            if row is None:
                continue
            ident = row["id"]
        if kind not in ("status", "area", "ring", "transform", "item", "boss", "bskill") or (kind, ident) in seen:
            continue
        if kind == "boss" and ident not in BOSS_WORDS:
            continue
        if kind == "bskill" and str(ident) not in meter.SKILLS:
            continue
        if kind == "ring" and ident not in meter.RING_EFFECTS:
            continue
        if kind == "item" and ident <= 0:
            continue
        seen.add((kind, ident))
        where = t.get("where") if t.get("where") in ("me", "target", "any") else default_where(kind, ident)
        if kind in ("ring", "transform", "item", "boss", "bskill") and where not in where_choices(kind):
            where = default_where(kind, ident)
        out.append(dict(kind=kind, id=ident, where=where, show="card" if t.get("show") == "card" else "counter",
                        sound=t.get("sound") if t.get("sound") in SOUNDS else None,
                        before=_int(t.get("before"), 1, MAX_BEFORE_S, DEFAULT_BEFORE),
                        snd=t.get("snd") if sndlib.valid(t.get("snd")) else sndlib.DEFAULT,
                        tone=t.get("tone") if t.get("tone") in tones else DEFAULT_TONE,
                        secs=_int(t.get("secs"), 0, MAX_TIMER_S, 0)))
    return out[:MAX_TRACKED]


def sound_of(cfg, t):
    """Quando o efeito toca som: o escolhido nele ou, sem escolha, o padrão da aba ("Som quando acabar")."""
    if t.get("sound"):
        return t["sound"]
    return "end" if cfg.get("tracker_sound") else "off"


def sound_text(cfg, t):
    """O som do efeito em palavras: "ao acabar", "3 s antes de acabar", "sem som"."""
    mode = sound_of(cfg, t)
    if mode == "before":
        return before_text(t)
    return _(SOUND_TEXT[mode])


def before_text(t):
    """O "antes de acabar" em palavras: "3 s antes de acabar" ou, no item que mostra a quantidade, "com 50 ou menos"."""
    if item_mode(t) == "stock":
        return _("com %d ou menos") % t["before"]
    return _("%d s antes de acabar") % t["before"]


def item_mode(t):
    """Como um efeito acompanhado conta: "timer" (o tempo do efeito, ou o temporizador escolhido), "summon" (o tempo
    de cada invocação feita com o item) ou "stock" (a quantidade na bolsa: o consumível sem efeito que dura, que
    não promete duração na descrição e de que nenhum efeito foi visto)."""
    if t.get("kind") != "item" or t.get("secs"):
        return "timer"
    e = entry("item", t["id"])
    ids = e["ids"] if e else [t["id"]]
    if any(i in meter.SUMMON_ITEMS for i in ids):
        return "summon"
    timed = getattr(_gear(), "timed", None) or ()
    if _item_known(e, ids) or any(i in timed for i in ids):
        return "timer"
    return "stock"


def parse_secs(text, lo=1, hi=MAX_TIMER_S):
    """Segundos digitados numa caixa: "45", "45 s", "1:30" (minutos:segundos), "2,5". None se não for um número;
    o resultado fica entre lo e hi."""
    digits = (text or "").lower().replace("s", "").strip()
    if not digits:
        return None
    try:
        if ":" in digits:
            m, s = digits.split(":", 1)
            secs = int(m) * 60 + int(s)
        else:
            secs = int(float(digits.replace(",", ".")))
    except ValueError:
        return None
    return max(lo, min(hi, secs))


def timer_text(t):
    """O temporizador em palavras: "do jogo", "20 s", "1:30"; no item que mostra a quantidade na bolsa, "quantidade", e
    no que segue uma invocação, "da invocação"."""
    s = t.get("secs") or 0
    if not s:
        mode = item_mode(t)
        return _("quantidade") if mode == "stock" else (_("da invocação") if mode == "summon" else _("do jogo"))
    return "%d s" % s if s < 60 else ("%d:%02d" % divmod(s, 60))


def is_tracked(cfg, kind, ident):
    e = entry(kind, ident)
    ids = set(e["ids"]) if e else {ident}
    return any(t["kind"] == kind and t["id"] in ids for t in tracked(cfg))


_KEEP = object()


def track(cfg, kind, ident, on=True, where=None, show=None, sound=_KEEP, before=None, tone=None, secs=None,
          snd=None):
    """Põe ou tira um efeito da lista (ou troca onde olhar / como aparece / o som / o temporizador de um que já
    está, sem tirá-lo do lugar). `sound` None volta ao padrão da aba. Devolve True se mudou."""
    e = entry(kind, ident)
    ids = set(e["ids"]) if e else {ident}
    cur = tracked(cfg)
    same = lambda t: t["kind"] == kind and t["id"] in ids          # noqa: E731
    old = next((t for t in cur if same(t)), None) or {}
    if not on:
        new = [t for t in cur if not same(t)]
    else:
        first = {} if old else first_choice(kind, e["id"] if e else ident)
        item = dict(kind=kind, id=(e["id"] if e else ident),
                    where=where or old.get("where") or default_where(kind, ident),
                    show=show if show in ("counter", "card") else old.get("show", first.get("show", "counter")),
                    sound=(sound if sound in SOUNDS else None) if sound is not _KEEP else old.get("sound", first.get("sound")),
                    before=_int(before, 1, MAX_BEFORE_S, DEFAULT_BEFORE) if before is not None
                    else old.get("before", DEFAULT_BEFORE),
                    snd=snd if sndlib.valid(snd) else old.get("snd", sndlib.DEFAULT),
                    tone=tone if tone in {n for n, _h in itemping.TONES} else old.get("tone", DEFAULT_TONE),
                    secs=_int(secs, 0, MAX_TIMER_S, 0) if secs is not None else old.get("secs", 0))
        new = [item if same(t) else t for t in cur] if old else cur + [item]
    if new == cur:
        return False
    cfg["trackers"] = new[:MAX_TRACKED]
    return True


def name_of(t):
    e = entry(t["kind"], t["id"])
    if e:
        return e["name"]
    if t["kind"] == "item":
        return item_base(meter.item_name(t["id"]))
    if t["kind"] == "transform":
        return meter.transform_name(t["id"])
    if t["kind"] == "boss":
        return _(dict(bosslive.ROWS).get(t["id"], ""))
    return meter.skill_name(t["id"]) if t["kind"] in ("area", "bskill") else meter.status_name(t["id"])


def where_text(t):
    return {"me": _("em mim"), "target": _("no alvo"), "any": _("de qualquer um")}[t["where"]]


# ------------------------------------------------------------------ o que está ativo agora

def live(c, trackers):
    """Os efeitos acompanhados que estão ativos agora: [dict(key, name, where, target (nome ou None), left (ms que
    faltam ou None), total (ms ou None), since (ms ativo))], o que acaba antes primeiro. Um por efeito: no alvo
    vale o chefe (ou, sem chefe, o que tem mais tempo pela frente)."""
    if not trackers:
        return []
    want = {}
    areas = {}
    rings = {}                    # bônus do Anel dos Nibelungos acompanhados um a um (1 a 11)
    forms = {}                    # transformações acompanhadas uma a uma: monstro que o servidor manda -> a dela
    items = [t for t in trackers if t["kind"] == "item"]         # consumíveis: pelo uso do item
    bosses = [t for t in trackers if t["kind"] in ("boss", "bskill")]   # o chefe em tempo real (bosslive)
    for t in trackers:
        if t["kind"] in ("item", "boss", "bskill"):
            continue
        e = entry(t["kind"], t["id"])
        ids = e["ids"] if e else [t["id"]]
        for i in ids:
            {"area": areas, "ring": rings, "transform": forms}.get(t["kind"], want)[i] = t
    best = {}
    if want or rings or forms:
        seen_at = getattr(c, "status_seen", {})
        ring_val = getattr(c, "ring_val", {})
        for (aid, efst), (start, total, left) in c.status_on.items():
            picks = [want.get(efst)]
            ring = None
            if efst == meter.RING_EFST:
                ring = ring_val.get((aid, start))
                picks.append(rings.get(ring))
            elif efst == meter.TRANSFORM_EFST and forms:
                picks.append(forms.get(c.status_val.get((aid, efst, start))))
            for t in picks:
                row = _status_row(c, t, aid, efst, start, total, left, seen_at, ring) if t is not None else None
                if row is None:
                    continue
                old = best.get(row["key"])
                if old is None or (row["boss"], row["left"] if row["left"] is not None else 0) > (
                        old["boss"], old["left"] if old["left"] is not None else 0):
                    best[row["key"]] = row
    if areas:
        for a in reversed(getattr(c, "areas", ())):
            t = areas.get(a["skill"])
            if t is None or not any(u[1] is None for u in a["units"]):
                continue
            if t["where"] == "me" and a["src"] != c.me:
                continue
            key = "area:%d" % t["id"]
            if key not in best:
                secs = t.get("secs") or 0
                best[key] = dict(key=key, name=name_of(t), where=t["where"],
                                 target=None if a["src"] == c.me else c.name_of(a["src"]),
                                 left=max(0, secs * 1000 - (c.now - a["t"])) if secs else None,
                                 total=secs * 1000 if secs else None,
                                 since=c.now - a["t"], boss=False, mob=None)
    if items:
        _item_live(c, items, best)
    if bosses:
        try:
            _boss_live(c, bosses, best)
        except Exception as err:  # noqa: BLE001 - a linha do chefe é um extra: um erro nela não tira os outros contadores
            c._bosslive_err = repr(err)
    return sorted(best.values(), key=_order)


def _pct(v):
    """62 · 9,4 (abaixo de 10, com uma casa)."""
    from fmt import dec
    return "%d" % round(v) if v >= 10 or v <= 0 else dec("%.1f" % v)


def _boss_live(c, trackers, best):
    """As linhas do chefe em tempo real: o HP, a precisão necessária e o crítico do chefe da luta (o MVP ou o chefe
    menor em que o grupo bate), e as skills de chefe escolhidas."""
    from fmt import num
    live = bosslive.of(c)
    tgt = live.target(c)
    who = mob = st = None
    if tgt is not None:
        raw = tgt[1]
        who = c.name_of(raw)
        e = c.entities.get(raw)
        log = c.sprite_log.get(raw)
        mob = log[-1][1] if log else (e.job if e is not None else None)
        st = bosslive.mob_stats(e.job) if e is not None else None
        since = c.now - tgt[2]
    for t in trackers:
        k = "%s:%d" % (t["kind"], t["id"])
        if t["kind"] == "bskill":
            e = entry("bskill", t["id"])
            got = max((g for g in (live.skill(i) for i in (e["ids"] if e else [t["id"]])) if g), default=None)
            if got is None:
                continue
            t0, ms, by, ep = got
            row = dict(key="%s:%d" % (k, ep), tk=k, name=name_of(t), via=None, where="target", target=c.name_of(by),
                       boss=True, mob=None, noflash=True)
            if ms and c.now < t0 + ms:             # ainda conjurando: o tempo que falta para sair
                row.update(left=t0 + ms - c.now, total=ms, since=c.now - t0, via=_("conjurando"))
            else:
                secs = t.get("secs") or 0
                keep = secs * 1000 if secs else bosslive.SKILL_SHOW_MS
                gone = c.now - (t0 + ms)
                if gone > keep:
                    continue
                row.update(left=keep - gone if secs else None, total=keep if secs else None, since=gone)
            best[row["key"]] = row
            continue
        if tgt is None:
            continue
        row = dict(key=k, name=_(bosslive.SHORT[t["id"]]), via=None, where="target", target=who, left=None,
                   total=None, since=since, boss=True, mob=mob, noflash=True, pos=t["id"])
        if t["id"] == bosslive.HP:
            v = live.hp_of(c, tgt)
            if v is None:
                continue
            if v["over"]:                          # a vida cheia da base já foi toda e ele segue de pé: só o dano
                row.update(text=_("? · %s de dano") % num(v["dmg"]), fill=0.0)
            else:
                text = "%s%% · %s" % (_pct(100.0 * v["frac"]), num(v["hp"]))
                row.update(text=(_("até %s") % text) if v["upto"] else (text if v["exact"] else "~" + text),
                           fill=v["frac"], via=v["label"] or None)
        elif t["id"] == bosslive.HIT:
            if st is None:
                continue
            up = live.agi_up(c, tgt)
            inc = (tgt[1], bosslive.INC_AGI_EFST) in c.status_on
            req = bosslive.req_hit(st, up > 0, inc)
            hit = c.stat_at("hit", c.now)
            if hit is None:
                row.update(text="%d" % req, fill=1.0)
            else:
                chance = bosslive.hit_chance(hit, req)
                row.update(text=_("%d · acerto %d%%") % (req, chance), fill=chance / 100.0,
                           warn=chance < bosslive.WARN_HIT)
            if up or inc:                          # com o Aumentar Agilidade: de quem é a culpa e quanto falta
                row["via"] = meter.skill_name(bosslive.AGIUP)
                if up:
                    row["text"] += " · %d s" % round(up / 1000.0)
        else:
            crit = c.stat_at("crit", c.now)
            if st is None or crit is None:
                continue
            chance = bosslive.crit_chance(crit, st)
            row.update(text="%s%%" % _pct(chance), fill=chance / 100.0)
        best[k] = row


def _order(r):
    """A ordem dos contadores: o que acaba antes primeiro; depois os sem duração, o mais novo primeiro; por último as
    quantidades na bolsa, pelo nome (ficam no lugar enquanto descem). Na frente de tudo, as linhas do chefe em tempo
    real (o HP, a precisão e o crítico), sempre na mesma ordem: são o cabeçalho da luta."""
    if r.get("pos") is not None:
        return (-1, r["pos"], "")
    if r.get("count") is not None:
        return (2, 0, r["name"])
    if r["left"] is None:
        return (1, -r["since"], "")
    return (0, r["left"], "")


def _linkable(efst):
    """Este status pode ser o efeito de um item? (Os de sistema não: recarga do item, peso, pós-conjuração...)"""
    ok = _LINK.get(efst)
    if ok is None:
        ok = _LINK[efst] = meter.status_kind(efst) != "Sistema"
    return ok


def _by_skill(efst):
    """Uma skill põe este status (Bênção, Aspersio...)? Então ele pode vir de outra pessoa, e não só de um item."""
    return bool((meter.EFST.get(str(efst)) or {}).get("s"))


def item_scan(c):
    """Liga cada item que quem grava usou aos efeitos que ligaram nele no mesmo instante (ou logo depois, quando o
    item conjura uma skill: só se nada ligou no instante, e só em item que promete um efeito, pela descrição ou
    pelo que já se viu dele; uma poção de cura não fica com o buff que caiu 0,2 s depois). Devolve o que fica
    guardado na gravação: dict(owner={status: (item, começo do status)}, last={item: quando foi usado por último}).
    Só os usos novos são olhados a cada leitura; o que eles mostram fica guardado para as próximas gravações
    (ITEM_FX_FILE)."""
    uses = getattr(c, "item_uses", None) or ()
    st = getattr(c, "_item_fx", None)
    if st is None or st["pos"] > len(uses):
        st = dict(pos=0, owner={}, last={})
        try:
            c._item_fx = st
        except AttributeError:
            pass
    pos, n = st["pos"], len(uses)
    if pos >= n:
        return st
    me, now = c.me, c.now
    mine, found, settled = None, {}, True
    g = _gear()
    # o que promete um efeito pela descrição: fala de uma duração ou conjura uma skill
    promised = (getattr(g, "timed", None) or frozenset()) | (getattr(g, "casts", None) or frozenset())
    heals = getattr(g, "heals", None) or ()
    fx = item_fx()
    for k in range(pos, n):
        t, who, item = uses[k]
        done = now - t >= ITEM_SETTLE_MS
        if settled and done:
            st["pos"] = k + 1
        else:
            settled = False                # os mais novos são olhados de novo: o efeito pode chegar na próxima leitura
        if who != me:
            continue
        st["last"][item] = t
        if item in heals and item not in promised and item not in fx:
            # poção de cura: não liga efeito nenhum. Entre centenas de usos, um buff de outra pessoa acaba caindo
            # no mesmo instante de um deles, e a poção passaria a contar o tempo desse buff no lugar da quantidade
            continue
        if mine is None:
            seen = getattr(c, "status_seen", {})
            mine = [(efst, v[0], seen.get((aid, efst), v[0])) for (aid, efst), v in c.status_on.items() if aid == me]
        near = [(efst, start) for efst, start, at in mine if abs(at - t) <= ITEM_NEAR_MS and _linkable(efst)]
        if not near and (item in promised or item in fx):
            near = [(efst, start) for efst, start, at in mine if 0 < at - t <= ITEM_CAST_MS and _linkable(efst)]
        # um buff de skill que caiu no mesmo instante não é do item quando o item tem efeito próprio
        near = [x for x in near if not _by_skill(x[0])] or near
        for efst, start in near:
            st["owner"][efst] = (item, start)
        if done and near:
            found[item] = [efst for efst, _start in near]
    if found:
        _learn(found)
    return st


def _item_known(e, ids):
    """Os efeitos que um consumível costuma ligar: o que já foi visto de cada versão dele (ou a semente) e, sem
    isso, o efeito de consumível que tem o mesmo nome."""
    fx = item_fx()
    out = set()
    for i in ids:
        out.update(fx.get(i, ()))
    if not out and e is not None:
        out.update(_CAT.get("guess", {}).get(e["norm"], ()))
    return out


def _fx_users():
    """{efeito: os itens que o ligam}, do que se sabe de cada item."""
    fx = item_fx()
    got = _FX["users"]
    if got is None or got[0] is not fx:
        users = {}
        for item, ids in fx.items():
            for efst in ids:
                users.setdefault(efst, []).append(item)
        got = _FX["users"] = (fx, users)
    return got[1]


def _of_another(efst, known, ids, begins):
    """Sem o uso à vista, um efeito que dois consumíveis ligam (a FOR do Bolinho Divino e a dos Palitos de FOR) é do
    item que tem outro efeito posto no mesmo instante. True quando este item não tem nenhum e outro item tem (na
    dúvida, o efeito vale para os dois)."""
    others = [i for i in _fx_users().get(efst, ()) if i not in ids]
    if not others:
        return False
    t0 = begins[efst]
    for e in known:
        if e != efst and e in begins and abs(begins[e] - t0) <= ITEM_SAME_MS:
            return False
    fx = item_fx()
    for i in others:
        for e in fx.get(i, ()):
            if e not in known and e in begins and abs(begins[e] - t0) <= ITEM_SAME_MS:
                return True
    return False


def _item_live(c, trackers, best):
    """As linhas dos consumíveis acompanhados, em quem grava. Um efeito ativo é do item quando ligou no uso dele
    (item_scan). Sem o uso à vista, quando é um dos que o item costuma ligar e já vinha correndo (ativo no começo da
    gravação, ou mandado de novo pelo jogo depois de uma morte ou de uma troca de mapa), a não ser que tenha vindo
    junto com os efeitos de outro item (_of_another); ligado do zero sem o item ter sido usado, veio de outro lugar.
    O tempo é o do efeito que dura mais. Com um temporizador escolhido, ele conta do uso (ou, sem o uso à vista, de
    quando o efeito foi posto) e a linha some quando ele acaba; é assim que se acompanha um item sem efeito."""
    g = _gear()
    if g is not None and g.table is None:
        try:
            import xp
            g.start(xp._iteminfo_path())           # os nomes e as versões de cada consumível
        except Exception:  # noqa: BLE001 - sem a lista do jogo, cada item vale por si
            pass
    st = item_scan(c)
    owner, last = st["owner"], st["last"]
    me, now = c.me, c.now
    seen_at = getattr(c, "status_seen", {})
    since0 = getattr(c, "net_buffs_at", None) or 0       # até aqui o que estava ativo veio da lista do começo
    mine = [(efst, v[0], v[1], v[2]) for (aid, efst), v in c.status_on.items() if aid == me]
    begins = {}                   # quando cada efeito foi posto, pela duração e pelo que falta (ms da gravação)
    for efst, start, tot, left in mine:
        at = seen_at.get((me, efst), start)
        begins[efst] = at - (tot - left) if tot and left and tot >= left and left not in NO_TIMER else at
    art = getattr(g, "art", None) or {}
    timed = getattr(g, "timed", None) or ()
    bag = None
    for t in trackers:
        e = entry("item", t["id"])
        ids = e["ids"] if e else [t["id"]]
        secs = t.get("secs") or 0
        if not secs and any(i in meter.SUMMON_ITEMS for i in ids):
            _summon_live(c, t, ids, best)      # o item que vira invocação: o tempo de cada uma
            continue
        known = _item_known(e, ids)
        on = []                                # (quando ligou, quanto falta em ms ou None, duração)
        for efst, start, tot, left in mine:
            own = owner.get(efst)
            if own is not None and own[1] == start:
                if own[0] not in ids:
                    continue                   # este efeito veio de outro item
            elif efst not in known or (start > since0 and begins[efst] > start - ITEM_RESENT_MS):
                continue                       # sem o uso à vista: só o que o item costuma ligar e já vinha correndo
            elif _of_another(efst, known, ids, begins):
                continue                       # (e não o que veio junto com os efeitos de outro item)
            if left and left not in NO_TIMER:
                rem = left - (now - seen_at.get((me, efst), start))
                if rem >= -OVERDUE_MS:         # (vencido sem o fim ter chegado: não conta)
                    on.append((begins[efst], max(0, rem), tot or left))
            else:
                on.append((start, None, None))
        began = max([b for b, _rem, _tot in on] + [last[i] for i in ids if i in last and secs], default=None)
        if began is None:
            if not secs and not known and not any(i in timed for i in ids):
                # sem efeito que dura (cura, item gasto por skill): a quantidade na bolsa, enquanto houver
                if bag is None:
                    bag = _bag_counts(c)
                n = sum(bag.get(i, 0) for i in ids)
                if n > 0:
                    key = "item:%d" % t["id"]
                    peaks = c.__dict__.setdefault("_stock_peak", {})
                    peak = peaks[key] = max(peaks.get(key, 0), n)
                    pic = next((i for i in ids if art.get(i)), None)
                    best[key] = dict(key=key, name=name_of(t), via=None, where="me", target=None, left=None,
                                     total=None, since=0, boss=False, mob=None, count=n, peak=peak,
                                     low=t["before"],
                                     sprite=("item", pic, art[pic]) if pic is not None else None)
            continue
        if secs:                               # o temporizador escolhido, contado do uso
            total = secs * 1000
            rem = total - (now - began)
            if rem <= 0:
                continue                       # acabou
        else:
            timed = [(rem, tot) for _b, rem, tot in on if rem is not None]
            rem, total = max(timed) if timed else (None, None)
        key = "item:%d" % t["id"]
        pic = next((i for i in ids if art.get(i)), None)
        best[key] = dict(key=key, name=name_of(t), via=None, where="me", target=None, left=rem, total=total,
                         since=now - began, boss=False, mob=None,
                         sprite=("item", pic, art[pic]) if pic is not None else None)


def _bag_counts(c):
    """{item: quantos há na bolsa de quem grava} (a bolsa que a aba Produtividade segue: production.Tracker.bag)."""
    out = {}
    for item, qty in getattr(getattr(c, "prod", None), "bag", {}).values():
        out[item] = out.get(item, 0) + qty
    return out


def _summon_live(c, t, ids, best):
    """As invocações vivas feitas com um item acompanhado (meter.SUMMON_SKILLS): uma linha por invocação, com o nome
    dela, o item embaixo e o tempo que a skill dá no nível usado; sem o uso à vista (ela já estava invocada), há
    quanto tempo foi vista. Acaba quando o tempo vence, quando ela morre ou quando some por mais que o prazo do
    motivo (SUMMON_GRACE_MS)."""
    now = c.now
    for job, (t0, level, aid, gone) in (getattr(c, "summons", None) or {}).items():
        skill = meter.SUMMON_JOBS.get(job)
        spec = meter.SUMMON_SKILLS.get(skill)
        if spec is None or spec[1] not in ids:
            continue
        if gone is not None and now - gone[0] > SUMMON_GRACE_MS.get(gone[1], 0):
            continue
        total = left = None
        if level:
            total = spec[2][min(level, len(spec[2])) - 1] * 1000
            left = total - (now - t0)
            if left <= 0:
                continue                       # o tempo dela acabou (o aviso de que sumiu vem em seguida)
        key = "item:%d:%d" % (t["id"], job)
        unit = c.entities.get(aid) if aid is not None else None
        name = meter.monster_name(job) or (unit.name if unit is not None and unit.name else meter.skill_name(skill))
        best[key] = dict(key=key, tk="item:%d" % t["id"], name=name, via=name_of(t), where="me", target=None,
                         left=left, total=total, since=now - t0, boss=False, mob=job, sprite=None)


def _status_row(c, t, aid, efst, start, total, left, seen_at, ring=None):
    """A linha de um efeito acompanhado `t` por um status ativo (aid, efst desde `start`), ou None quando não é onde
    a pessoa escolheu olhar ou o fim já passou sem o aviso. `ring`: o bônus sorteado, quando o status é o Anel dos
    Nibelungos; a linha leva o bônus no nome ("Dano físico racial +20%") e o Anel em `via`."""
    mine = aid == c.me
    if t["where"] == "me" and not mine:
        return None
    if t["where"] == "target" and (mine or c.is_friendly(aid)):
        return None
    rem = None
    if t.get("secs"):                      # o temporizador escolhido vale no lugar da duração do jogo
        total = left = t["secs"] * 1000
        rem = max(0, left - (c.now - start))
    elif left and left not in NO_TIMER:
        rem = left - (c.now - seen_at.get((aid, efst), start))
        if rem < -OVERDUE_MS:
            return None                    # o fim não chegou (o alvo saiu da tela): não fica vencido na tela
        rem = max(0, rem)
    boss = (not mine) and c.is_mvp(aid)
    e = None if mine else c.entities.get(aid)
    mob = None                                 # o monstro em que o efeito está (o desenho do cartão)
    if e is not None and e.kind == "mob":
        log = c.sprite_log.get(aid)
        mob = log[-1][1] if log else e.job
    name, via = name_of(t), None
    if efst == meter.TRANSFORM_EFST:
        # transformado: o nome é o do monstro ("Transformação Grand Pere") e o cartão desenha o monstro
        val = c.status_val.get((aid, efst, start))
        name, mob = meter.transform_name(val), val or mob
    elif efst == meter.RING_EFST and meter.ring_effect(ring):
        name, via = meter.ring_effect(ring), meter.status_name(meter.RING_EFST)
    return dict(key="%s:%d" % (t["kind"], t["id"]), name=name, via=via, where=t["where"],
                target=None if mine else c.name_of(aid), left=rem, total=(total or left) if rem is not None else None,
                since=c.now - start, boss=boss, mob=mob)


class Watch:
    """Lembra o que estava ativo na leitura anterior, para o "acabou" piscar por FLASH_S."""

    def __init__(self):
        self.prev = {}
        self.gone = {}                # chave -> (linha, quando acabou)
        self.started = []             # as que começaram na última leitura (a primeira leitura não conta)
        self.fresh = True

    def reset(self):
        self.prev, self.gone, self.started, self.fresh = {}, {}, [], True

    def update(self, rows, now, flash=True):
        """(linhas para desenhar, as que acabaram agora). As que acabaram entram no fim, com `ended` = há quantos
        segundos."""
        cur = {r["key"]: r for r in rows}
        ended = [r for k, r in self.prev.items() if k not in cur]
        # as que começaram agora; na primeira leitura (replay aberto no meio) o que já estava ativo não conta
        self.started = [] if self.fresh else [r for k, r in cur.items() if k not in self.prev]
        self.crossed = [r for k, r in cur.items() if k in self.prev]      # para o "antes de acabar"
        self.fresh = False
        for r in ended:
            self.gone[r["key"]] = (r, now)
        for k in cur:
            self.gone.pop(k, None)
        self.prev = cur
        self.gone = {k: v for k, v in self.gone.items() if now - v[1] < FLASH_S}
        out = list(rows)
        if flash:                     # (as linhas do chefe em tempo real só somem: `noflash`)
            out += [dict(r, ended=now - when) for r, when in self.gone.values() if not r.get("noflash")]
        return out, ended


def voice(t):
    """(som, tom) de um efeito acompanhado."""
    return t.get("snd") or sndlib.DEFAULT, t.get("tone") or DEFAULT_TONE


def sounds(cfg, trackers, watch, ended, prev_left):
    """Os sons a tocar nesta leitura: [(som, tom)], um por efeito que pediu som e passou do ponto agora (começou,
    acabou, ou cruzou "N s antes de acabar"); None = o bipe de sempre (efeito sem som próprio, padrão da aba).
    `prev_left`: {chave: ms que faltavam na leitura anterior}, que esta função atualiza."""
    by_key = {"%s:%d" % (t["kind"], t["id"]): t for t in trackers}
    out = []
    for r in watch.started:
        t = by_key.get(tracker_key(r))
        if t and sound_of(cfg, t) == "start":
            out.append(voice(t))
    for r in ended:
        t = by_key.get(tracker_key(r))
        if t and sound_of(cfg, t) == "end":
            out.append(voice(t) if t.get("sound") else None)      # o padrão da aba toca o bipe de sempre
    for r in getattr(watch, "crossed", ()) + watch.started:
        t = by_key.get(tracker_key(r))
        # quanto falta: os ms do efeito ou, na linha de quantidade, quantos há na bolsa (o aviso é com N ou menos)
        stock = r.get("count") is not None
        left = r["count"] if stock else r.get("left")
        if t is None or left is None or sound_of(cfg, t) != "before":
            continue
        mark = t["before"] * (1 if stock else 1000)
        before = prev_left.get(r["key"])
        if left <= mark and (before is None and r in watch.started and left > 0 or before is not None and before > mark):
            out.append(voice(t))
    for k in [k for k in prev_left if k not in {r["key"] for r in watch.crossed + watch.started}]:
        del prev_left[k]
    for r in watch.crossed + watch.started:
        prev_left[r["key"]] = r["count"] if r.get("count") is not None else r.get("left")
    return out


def soon(row):
    """A linha está no fim (fica amarela): faltam menos de 3 s ou, na de quantidade, restam `low` ou menos (o
    número do aviso "com N ou menos")."""
    if row.get("warn"):
        return True                    # a linha pede atenção (a precisão necessária do chefe acima da sua)
    if row.get("count") is not None:
        return row["count"] <= row.get("low", 0)
    left = row.get("left")
    return left is not None and left < SOON_MS


def frac(row):
    """Quanto da barra da linha fica cheia, de 0 a 1: o tempo que falta sobre o total ou, na de quantidade, o que
    há na bolsa sobre o máximo que já houve; sem duração conhecida, cheia."""
    if row.get("fill") is not None:                # a linha diz a barra dela (o HP do chefe, a chance de acerto)
        return max(0.0, min(1.0, row["fill"]))
    if row.get("count") is not None:
        return max(0.0, min(1.0, row["count"] / float(row.get("peak") or row["count"] or 1)))
    if row.get("left") is not None and row.get("total"):
        return max(0.0, min(1.0, row["left"] / float(row["total"])))
    return 1.0


def tracker_key(row):
    """A chave ("tipo:id") do efeito acompanhado de uma linha. Quase sempre é a da própria linha; o item que vira
    invocação tem uma linha por invocação viva, todas do mesmo item."""
    return row.get("tk") or row["key"]


def time_text(row):
    """O texto do contador: "12 s", "4,2 s" nos últimos segundos, "1:05"; sem duração, há quanto tempo está ativo."""
    from fmt import dec, full
    if row.get("ended") is not None:
        return _("acabou")
    if row.get("text") is not None:
        return row["text"]                         # a linha diz o texto dela (o chefe em tempo real)
    if row.get("count") is not None:
        return "×%s" % full(row["count"])          # o item sem efeito que dura: quantos há na bolsa
    left = row.get("left")
    if left is None:
        s = int(row["since"] // 1000)
        return _("há %d s") % s if s < 60 else _("há %d:%02d") % divmod(s, 60)
    if left < 10000:
        return dec("%.1f s" % (left / 1000.0))
    s = int(round(left / 1000.0))
    return "%d s" % s if s < 60 else "%d:%02d" % divmod(s, 60)
