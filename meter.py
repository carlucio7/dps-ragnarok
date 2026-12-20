"""Agregacao de dano (encontros, ranking, skills) e leitura ao vivo da pasta Replay."""

import array
import bisect
import collections
import json
import os
import re
import struct
import sys
import threading
import time

import clientdata
import i18n
import multi
import pet
import production
import rrf
from i18n import _
from fmt import num as _num

RES_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))

SUMMON_KINDS = {"homun", "merc", "elem", "abr", "bionic", "mob", "unknown", "pet"}
# MVPs que lutam em fases, cada fase com um AID novo e o mesmo id de monstro.
# Lista fechada (como no ragreplaystats): ajudantes com flag de chefe que nascem
# um apos o outro (Alma Morta, Espinho...) nao podem virar uma luta so.
PHASED_BOSSES = {20994}       # Betelgeuse: 3 fases, ~11 s entre elas
MAX_PHASE_GAP_MS = 60000
# Unidades que dizem qual é a fase de verdade de um chefe. As armadilhas da Torre da Constelação são as mesmas 26
# unidades a instância toda e reaparecem com outro tipo a cada fase: com o tipo 20351 só na fase 3 do Betelgeuse.
# Quando a fase 1 morre por excesso de dano, a fase 2 é pulada e o 2º monstro já é a fase 3.
PHASE_MARKERS = {20351: 3}
MARKER_JOBS = {20112, 20351}
MARK_EARLY_MS = 3000
# A marca vale só no começo da fase: na última, até 10 s depois de ela aparecer. Sem esse limite, um disco visto
# minutos depois (a fase 3 de outra tentativa) virava "Fase 3" de uma luta anterior que nem chegou lá, e os chefes
# menores da Torre (Quimera, Baronesa) saíam como "Fase 3" (testebetel.rrf, 2026-11-25)
MARK_LATE_MS = 10000
# Milagre Solar, Lunar e Estelar (Mestre Taekwon/Imperador Celeste): o servidor liga o status 160 por 1 hora,
# sem ícone no cliente; enquanto dura, todo monstro é alvo estelar (+XP com a Bênção Estelar)
MIRACLE_EFST = 160
MIRACLE_MIN_MS = 3000000
MIRACLE_SAME_PROC_MS = 5000           # dois "ligou" em menos de 5 s são o mesmo proc
# Transformação em monstro de uma carta ou item ao atacar (ACTIVE_MONSTER_TRANSFORM; val1 = o monstro). A do
# Grand Pere é o "piano" da Carta Jitterbug (com as Cartas Pere Cantante e Pere Dançante): +200% de dano físico e
# mágico contra Neutro e 2.000 de HP. O jogo manda o começo sem o tempo (9999) e o fim 5 s depois em todas as
# gravações (sdad.rrf e as dos outros clientes da mesma luta, 2026-11-24), embora a carta diga 6 s
TRANSFORM_EFST = 665
PIANO_MOB = 3073
TRANSFORM_MS = {PIANO_MOB: 5000}      # duração medida por monstro, para o contador e o fim sem o aviso
_TF = {}                      # as transformações do jogo (data/transforms.json), lidas na primeira consulta
# Anel dos Nibelungos (dueto de Bardo e Odalisca): cada membro do grupo ganha um bônus sorteado, e o ícone do jogo só
# diz "bônus aleatório". O servidor manda o sorteio no val2 do status (1 a 11), na ordem da lista das descrições da
# skill em inglês e espanhol do próprio jogo. Conferido no replay da torre de 2026-12-01 com os atributos de quem
# grava: 1 mexeu na velocidade de ataque, 4 no HP máx., 5 no SP máx., 6 em todos os atributos (+15), 8 na esquiva
# (+50), 9 baixou o SP gasto por skill (49 em vez de 68) e 3 recalculou o ATQM. Cada novo Anel sorteia de novo
RING_EFST = 81
RING_PHYSICAL = 2                     # o de dano físico racial +20%
RING_MS = 60000                       # quanto o Anel dura (o jogo manda 60 s em cada um)
BUFF_BACK_MS = 500                    # buff que acabou e voltou em até isso não acabou (o aviso "acabou" não sai)
RING_EFFECTS = {1: "Velocidade de ataque +20%", 2: "Dano físico racial +20%", 3: "Dano mágico +20%",
                4: "HP máx. +30%", 5: "SP máx. +30%", 6: "Todos os atributos +15", 7: "Precisão +50",
                8: "Esquiva +50", 9: "Custo de SP das habilidades -30%", 10: "Regen. natural de HP +100%",
                11: "Regen. natural de SP +100%"}
# O jogo avisa o fim de um buff quando ele acaba, também antes da hora (em 80 gravações, 13.482 avisos assim);
# 31 de ~32.600 passaram do tempo sem o aviso (Magnificat, Proteção Lunar...): passado STATUS_GRACE_MS do fim
# pelo tempo que o jogo mandou, ele acaba ali (antes ficava "ativo" até o fim da gravação)
STATUS_GRACE_MS = 5000
PARTY_SEEN_MS = 20000                    # os sinais de um membro do grupo no mapa: um a cada 20 s (divisão igual)
NO_TIMER_MS = (9999, 999999)         # "falta 9999 ms" / "999999": o jogo não diz quanto falta
LOOT_KILL_MS = 2000           # o item cai até isso depois de o monstro morrer
LOOT_MATCH_MS = 1500          # sumiu do chão e entrou na bolsa de quem grava com essa diferença: foi ele que pegou          # a unidade marcadora aparece até isso antes do monstro da fase (Betelgeuse: ~0,9 s)
DUMMY_MIN, DUMMY_MAX = 21060, 21099   # bonecos de treino
# (traduzidos na hora do aviso: os nomes do jogo só carregam depois do import)
FUSION_WARNINGS = [(0.28, "HP %d%% com a União: abaixo de 20%% o próximo ataque mata"),
                   (0.22, "HP %d%% com a União: o próximo ataque pode matar!")]
FUSION_REARM = 0.32
DEDUP_MS = 200
FRIENDLY_KINDS = {"pc", "homun", "merc", "elem", "abr", "bionic", "pet"}
NOW_WINDOW_MS = 5000          # janela do "DPS agora"
ACTIVE_GAP_MS = 5000          # DPS ativo: pausa maior que isso sem bater não conta (morto, esperando, correndo)
ACTIVE_TAIL_MS = 1000         # cada sequência de golpes ganha 1 s (o último golpe também levou tempo)


def active_ms(times):
    """Tempo em que alguém estava de fato batendo, com os tempos dos golpes em ordem."""
    total, run0, run1 = 0, None, None
    for t in times:
        if run1 is None or t - run1 > ACTIVE_GAP_MS:
            if run1 is not None:
                total += run1 - run0 + ACTIVE_TAIL_MS
            run0 = t
        run1 = max(run1, t) if run1 is not None else t
    if run1 is not None:
        total += run1 - run0 + ACTIVE_TAIL_MS
    return max(1000, total)


def _load(name):
    try:
        with open(os.path.join(RES_DIR, "data", name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


SKILLS = _load("skill.json")
JOBS = _load("job.json")
MONSTERS = _load("monster.json")
# Nomes em inglês e espanhol tirados do cliente da LATAM (tools/build_names.py), para quando o jogo
# não está instalado no PC. Com o jogo instalado, valem os da instalação (clientdata), mais novos.
BUNDLED_NAMES = _load("names.json").get(i18n.LANG, {}) if i18n.LANG != "pt" else {}
clientdata.NAMES.pt_monsters = {int(k): v["name"] for k, v in MONSTERS.items() if v.get("name")}


def game_name(kind, ident, pt=None):
    """Nome do jogo no idioma escolhido: o português da base do medidor, ou o do cliente (instalação
    do jogador, depois a cópia do pacote) em inglês e espanhol. Em português, o cliente só completa
    o que a base não tem (conteúdo novo). Itens são a exceção: o jogo renomeia itens (a base dizia "Espada
    Básica do Glaciar Sombrio [1]" onde o jogo mostra "Espada Vil Invernal [1]"), então o nome do jogo
    instalado vem primeiro e a base fica para quando o jogo não está instalado."""
    if i18n.LANG == "pt" and pt and kind != "item":
        return pt
    return clientdata.NAMES.game_name(kind, ident) or BUNDLED_NAMES.get(kind, {}).get(str(ident)) or pt


# Nomes do jogo citados nos textos da tela (em português no catálogo do i18n): em inglês e espanhol
# viram o nome que o jogador vê no jogo dele. (texto em português, tipo, id)
TERMS = [("União Solar, Lunar e Estelar", "skill", 444), ("União Solar", "skill", 444), ("União", "skill", 444),
         ("Mestre Taekwon", "job", 4047), ("Mestre Celestial", "job", 4302), ("Executor", "job", 4254),
         ("Engenheiro", "job", 4253),
         ("Magus", "job", 4255), ("Cardeal", "job", 4256), ("Asceta", "job", 4303),
         ("Garra Sombria", "skill", 5001), ("Dor Máxima", "skill", 716), ("Florescer", "skill", 5222),
         ("Pólen", "status", 1183), ("Clímax", "skill", 5232), ("Potencializar Veneno", "skill", 2021),
         ("Manejo Perfeito", "skill", 112), ("Grito de Guerra", "skill", 155), ("Bênção", "skill", 34),
         ("Aumentar Agilidade", "skill", 29), ("Impositio Manus", "skill", 66), ("Avanço Sísmico", "skill", 5296),
         ("Talismã dos Elementos", "skill", 5423), ("Talismã do Guerreiro", "skill", 5419),
         ("Talismã do Mago", "skill", 5420), ("Reencarnação das Almas", "skill", 5432),
         ("Competentia", "skill", 5278), ("Benedictum", "skill", 5282), ("Religio", "skill", 5281),
         ("Presens Acies", "skill", 5275), ("Argutus Telum", "skill", 5272), ("Argutus Vita", "skill", 5271),
         ("Lauda Agnus", "skill", 2047), ("Lauda Ramus", "skill", 2048), ("Encanto de Órion", "skill", 2451),
         ("Clementia", "skill", 2041), ("Canto Candidus", "skill", 2042), ("Esfera Marinha", "monster", 1142)]
_terms = [None, None]


def localize_terms(text):
    """Troca os nomes do jogo em português que aparecem num texto pelos do idioma escolhido."""
    if clientdata.NAMES.version != _terms[0]:
        pairs = {}
        for pt, kind, ident in TERMS:
            if pt == "Clímax" and i18n.LANG != "en":
                continue            # em espanhol "Clímax" também é o momento da luta
            name = game_name(kind, ident)
            if name and name != pt:
                pairs[pt] = name
        order = sorted(pairs, key=len, reverse=True)
        pattern = re.compile("|".join(r"(?<!\w)%s(?!\w)" % re.escape(p) for p in order)) if order else None
        _terms[:] = [clientdata.NAMES.version, (pattern, pairs)]
    pattern, pairs = _terms[1]
    return pattern.sub(lambda m: pairs[m.group(0)], text) if pattern else text


if i18n.LANG != "pt":
    i18n.TERM_HOOK = localize_terms


_pt_index = {}


def translate_pt(name):
    """Nome em português que o cliente não tem pelo id (ex.: "Dor Máxima (ataque)", skill de item,
    comida): procura o mesmo nome entre skills, monstros e itens, ou traduz base + complemento."""
    if not name or i18n.LANG == "pt":
        return None
    if not _pt_index:
        for kind, table in (("skill", SKILLS), ("monster", MONSTERS), ("item", ITEMS)):
            idx = _pt_index[kind] = collections.defaultdict(list)
            for k, v in table.items():
                if isinstance(v, dict) and v.get("name"):
                    idx[v["name"].strip().lower()].append(k)
    key = name.strip().lower()
    for kind in ("skill", "monster", "item"):
        for ident in _pt_index[kind].get(key, ()):
            loc = clientdata.NAMES.game_name(kind, ident) or BUNDLED_NAMES.get(kind, {}).get(str(ident))
            if loc:
                return loc
    m = re.match(r"^(.*\S) \((.+)\)$", name)
    if m:
        base = translate_pt(m.group(1)) or (_(m.group(1)) if _(m.group(1)) != m.group(1) else None)
        if base:
            return "%s (%s)" % (base, translate_pt(m.group(2)) or _(m.group(2)))
    t = _(name)                                        # rótulos do próprio medidor
    return t if t != name else None


_SKILL_NAMES = {}


def skill_name(sid, fallback=None):
    """Nome da skill para mostrar (guardado até os nomes do jogo mudarem: a Linha do tempo pedia ~130 mil)."""
    key = (sid, fallback, i18n.LANG)
    hit = _SKILL_NAMES.get(key)
    version = clientdata.NAMES.version
    if hit is not None and hit[0] == version:
        return hit[1]
    name = _skill_name(sid, fallback)
    _SKILL_NAMES[key] = (version, name)
    return name


def _skill_name(sid, fallback=None):
    if sid == 0:
        return _("Ataque básico")
    e = SKILLS.get(str(sid))
    pt = e.get("name") if e else None
    name = game_name("skill", sid, pt)
    if name == pt and pt:
        name = translate_pt(pt) or _aegis_name(sid) or pt
    return name or fallback or "Skill %d" % sid


_aegis = {}


def _aegis_name(sid):
    """Em inglês, para skill que o cliente não nomeia (skills de monstro, invocações): a descrição do
    rAthena ("Guided Attack") ou o nome interno legível."""
    if i18n.LANG != "en":
        return None
    if not _aegis:
        _aegis.update({k: (v.get("d") if v.get("d") and not v["d"].isupper() else None) or pretty_aegis(v.get("n"))
                       for k, v in (_load("rathena.json").get("skills") or {}).items()})
    return _aegis.get(str(sid))


# Nomes de disfarce que instâncias dão a monstros (a chave do texto do jogo): o programa mostra o nome de verdade.
# 52Z2Bw = "Criatura não identificada", os MVPs do Laboratório Central.
DISGUISE_KEYS = {"\x1c52Z2Bw\x1c"}


def monster_name(mob_id):
    m = MONSTERS.get(str(mob_id))
    return game_name("monster", mob_id, m.get("name") if m else None)


_rathena_mvp = {}


def rathena_mvp(mob_id):
    """MVP pela base do rAthena (True/False), ou None quando o monstro não está lá (os novos da LATAM)."""
    if not _rathena_mvp:
        _rathena_mvp.update({int(k): bool(v.get("mvp")) for k, v in (_load("rathena.json").get("mobs") or {}).items()})
        _rathena_mvp.setdefault(-1, False)          # já carregado, mesmo sem monstros
    return _rathena_mvp.get(mob_id)


_rathena_boss = {}


def rathena_boss(mob_id):
    """Monstro da classe chefe pela base do rAthena (True/False; os MVPs também são), ou None quando o monstro não
    está lá."""
    if not _rathena_boss:
        _rathena_boss.update({int(k): v.get("c") == "Boss"
                              for k, v in (_load("rathena.json").get("mobs") or {}).items()})
        _rathena_boss.setdefault(-1, False)
    return _rathena_boss.get(mob_id)


STATUSES = _load("status.json")
EFST = _load("efst.json")             # id -> nome interno e skills que aplicam (gerado do rAthena)
# status da LATAM que o rAthena não tem: o efeito de uma skill em quem a usou, nomeado pela skill. Nos replays
# (2026-11-26) ligam no mesmo instante do uso e duram ~4,5 s: 1404 Constelação e 1406 Explosão Galáctica (Mestre
# Celestial); antes apareciam como "Status 1404" e "Status 1406"
for _k, _v in {"1404": {"c": "LATAM_SKILL_5471", "s": [5471]}, "1406": {"c": "LATAM_SKILL_5473", "s": [5473]}}.items():
    EFST.setdefault(_k, _v)
ITEMS = _load("item.json")
RANDOM_OPTIONS = _load("randomopt.json")


def _norm(text):
    import unicodedata
    text = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return "".join(ch for ch in text if ch.isalnum() or ch == " ").strip()


def _ids_by_name(names):
    by = collections.defaultdict(list)
    for k, v in STATUSES.items():
        by[_norm(v.get("name", ""))].append(int(k))
    return {i for n in names for i in by.get(_norm(n), [])}


# Buffs de grupo/suporte que contam para DPS (lista do simulador da LATAM Tools)
PARTY_BUFFS = _ids_by_name([
    "Aumentar Agilidade", "Bênção", "Impositio Manus", "Expiatio", "Competentia", "Religio", "Benedictum",
    "Reencarnação das Almas", "Talismã do Protetor", "Talismã do Guerreiro", "Talismã do Mágico",
    "Talismã dos Elementos", "Argutus Vita", "Argutus Telum", "Presens Acies", "Grito de Guerra", "Lauda Agnus",
    "Lauda Ramus", "Adrenalina Pura", "Força Violenta", "Manejo Perfeito", "Espírito da Fada",
    "Espírito das Sombras", "Espírito do Falcão", "Espírito do Golem", "Poder de Odin", "Chuva de Mariscos",
    "Serenata ao Luar", "Encanto de Órion", "Aegis Domini", "Poema de Bragi", "Ritmo Contagiante", "Enfeitiçar",
    "Marcha de Prontera", "Serenata de Jawaii", "Assovio", "Crepúsculo Sangrento", "Maçãs de Idun", "Sibilo",
    "Beijo da Sorte", "Dança Cigana", "Rufar dos Tambores", "Anel dos Nibelungos", "Ode a Siegfried",
    "Sinfonia dos Ventos", "Canção de Balder", "Balada Sinfônica", "Canção de Frigga", "Orvalho de Idun",
    "Dança com Lobos", "Murmúrio Perene", "Interlúdio", "Angelus", "Magnificat", "Kyrie Eleison", "Assumptio"])
# Debuffs que importam no monstro (mesma lista, mais os que aparecem nos replays)
MOB_DEBUFFS = _ids_by_name([
    "Garra Sombria", "Esporo Explosivo", "Rapsódia do Minerador", "Recital de Geffenia", "Assombração",
    "Oleum Sanctum", "Lex Aeterna", "Vício Mágico", "Estigma", "Estigma do Julgamento", "Quake", "Florescer",
    "Vazio das Sombras"])
# Os que o simulador chama por outro nome (ou que o cliente não nomeia), ligados pela skill que
# aplica o status (simulador -> skill -> status do rAthena -> id do ícone). O nome mostrado é o do
# simulador, com o nome do cliente entre parênteses quando é diferente.
SIM_BUFFS = {112: "Terreno Mágico", 113: "Amplificação Mística", 567: "Insígnia do Fogo", 568: "Insígnia da Água",
             569: "Insígnia do Vento", 570: "Insígnia da Terra", 1358: "Talismã do Mago"}
SIM_DEBUFFS = {1142: "Cometa", 395: "Ataque Surpresa", 330: "Oratio", 1318: "Infecção", 328: "Potencializar Veneno",
               1214: "Intoxicação", 1381: "Geladinho", 1183: "Pólen", 1182: "Empalamento", 1382: "Gravitação",
               1402: "Avanço Sísmico", 1403: "Avanço Sísmico", 1166: "Redução de dano do chefe"}
SIM_ONLY = {1214}                     # o cliente chama a Intoxicação de "Leitura Intensiva"
PARTY_BUFFS |= set(SIM_BUFFS)
MOB_DEBUFFS |= set(SIM_DEBUFFS) - {1166}
MOB_DEBUFFS.add(129)                  # Prisão de Teia: a base não nomeia o status (o nome vem da skill)
# Status de sistema que não são buff de verdade (tempo de pós-conjuração, recarga de item...)
SYSTEM_EFST = ("POSTDELAY", "REUSE_", "PLAYTIME", "HEAD_EQUIPMENT", "SPECIALZONE", "WEIGHTOVER", "_PLACE",
               "ACTIONDELAY", "ENSEMBLEFATIGUE", "ASSISTANT_VENDING", "MONSTER_TRANSFORM", "USE_SKILL_SP_SPA",
               "GET_CNT_UNREAD", "STAR_MONSTER", "DAILYSENDMAILCNT",      # (cartas mandadas no dia)
               "CLIENT_ONLY")                    # CLIENT_ONLY_EQUIP_ARROW: a flecha equipada
# status de serviço, fora do combate: bônus de XP e de drop (de período, da loja, de recompensa, exclusivos) e o
# espaço a mais de memória do Portal (o usuário viu "Al Warp Addslot" e "Cash Receiveitem" entre os buffs do teste)
SERVICE_EFST = ("AID_PERIOD_", "PERIOD_PLUSEXP", "PERIOD_RECEIVEITEM", "CASH_PLUS", "RECEIVEITEM", "PLUSEXP",
                "PLUSONLYJOBEXP", "WARP_ADDSLOT")
# o ícone da pós-conjuração: o jogo manda a duração de base e quanto falta já com as reduções
POSTDELAY_EFST = next((int(k) for k, v in EFST.items() if v.get("c") == "POSTDELAY"), 46)
# Arranjo Musical (Trovador e Musa): marca o alvo, e a Fúria Estridente num alvo marcado faz a marca explodir. O jogo
# manda a explosão num segundo pacote, no mesmo instante e com o número da Fúria, do tipo "em área" (5); a Fúria sem
# marca vem só do tipo "skill" (6). No jogo são dois números, também no registro de batalha, e a explosão é do Arranjo
# Musical (a do fim do tempo da marca já vem com o número dele). Visto em 2026-11-26: RagnarokReplay_0172 (13 Fúrias,
# cada uma com os dois pacotes; a marca sai logo depois deles) e 0009 (Fúrias sem marca, só do tipo 6)
FURY_SKILL, BLEND_SKILL = 5356, 5357
BLEND_EFST = next((int(k) for k, v in EFST.items() if v.get("c") == "SOUNDBLEND"), 1258)
BLEND_POP_MS = 100            # a marca que saiu até isso antes do pacote ainda conta (a ordem pode variar)
# códigos (rAthena) de status que vêm de item: poções, comidas, sucos, pergaminhos...
ITEM_EFST = ("POTION", "FOOD", "STEW", "NOODLE", "JUICE", "BLOOD", "SCROLL", "CANDY", "DRINK", "COCKTAIL", "ELIXIR",
             "PLUSATTACKPOWER", "PLUSMAGICPOWER", "ABYSS_", "C_BUFF", "GM_BATTLE", "EXTRACT_", "ATKER_", "MATKER_",
             "MOVHASTE", "ATTHASTE", "CASH_", "BOX_OF", "COOKIE", "PUDDING", "MILK", "TEA_", "_BERRY", "SALAD",
             "SOUP", "CAKE", "BREAD", "MYSTICPOWDER", "LIFEPOTION", "SPEEDUP", "INCSTR", "INCAGI", "INCVIT",
             "INCINT", "INCDEX", "INCLUK", "INCHIT", "INCFLEE", "INCATK", "INCMATK", "ENERGY_DRINK")
CONSUMABLE_WORDS = ("pocao", "elixir", "comida", "bolinho", "pilula", "suco", "churrasco", "estimulante",
                    "abrasivo", "manual de mascar", "salada", "sopa", "torta", "bolo", "biscoito", "cha ",
                    "cerveja", "vinho", "drink", "pao", "racao", "doce")
SERVICE_WORDS = ("bonus de exp", "bonus de drop", "armazem", "premium", "vip")


def status_name(efst):
    """Nome do buff/debuff na tela (no idioma escolhido)."""
    if efst == MIRACLE_EFST:
        return _("Milagre Solar, Lunar e Estelar")
    if efst == TRANSFORM_EFST:                     # o jogo não dá nome a este ícone; o de cada vez é transform_name
        return _("Transformação")
    if i18n.LANG != "pt":
        name = clientdata.NAMES.game_name("status", efst) or BUNDLED_NAMES.get("status", {}).get(str(efst))
        if name and name.isupper():
            # alguns ícones têm nome interno em maiúsculas ("DARK CROW"): o da skill é o que o jogador conhece
            skill = next((game_name("skill", sid) for sid in (EFST.get(str(efst)) or {}).get("s", [])
                          if game_name("skill", sid)), None)
            name = skill or name.title()
        if name and "%" not in name:
            return name
        pt = status_name_pt(efst)
        name = translate_pt(pt) or (translate_pt(re.sub(r" \(.*\)$", "", pt)) if "(" in pt else None)
        if name:
            return name
        for sid in (EFST.get(str(efst)) or {}).get("s", []):     # nome da skill que aplica o status
            name = game_name("skill", sid) or _aegis_name(sid)
            if name:
                return name
    elif not _pt_has_name(efst):
        # a base não tem nome em português (só o código interno): usa o do jogo instalado
        name = clientdata.NAMES.game_name("status", efst)
        if name and "%" not in name and not name.isupper():
            return name
        for sid in (EFST.get(str(efst)) or {}).get("s", []):
            name = clientdata.NAMES.game_name("skill", sid)
            if name:
                return name
        desc = status_desc(efst)
        if desc and len(desc) <= 32:      # ícones sem nome no jogo ("%s"): a descrição curta diz o que é
            return desc
    return status_name_pt(efst)


def _pt_has_name(efst):
    name = _base_name(efst)
    const = (EFST.get(str(efst)) or {}).get("c", "")
    if SIM_BUFFS.get(efst) or SIM_DEBUFFS.get(efst):
        return True
    if name and _norm(name).replace(" ", "") != _norm(const).replace("_", ""):
        return True                   # (a base às vezes só repete o código interno: "Plusattackpower")
    return any((SKILLS.get(str(sid)) or {}).get("name") for sid in (EFST.get(str(efst)) or {}).get("s", []))


# Efeitos que a base traz com o nome em coreano (o jogo não tinha tradução quando ela foi montada): o nome que o
# jogo mostra hoje em português.
STATUS_PT_FIX = {1330: "Remoção Sombria Total", 1331: "Remoção Sombria Total", 1332: "Remoção Sombria Total",
                 1333: "Remoção Sombria Total", 1334: "Remoção Sombria Total", 1335: "Remoção Sombria Total",
                 1336: "Remoção Sombria Total", 1337: "Maldição Vermelha", 1338: "Maldição Azul",
                 1524: "Que sabor!", 1525: "Fresquinho!", 1688: "Punição"}


def _korean(text):
    return any("\u1100" <= ch <= "\u11ff" or "\u3130" <= ch <= "\u318f" or "\uac00" <= ch <= "\ud7a3" for ch in text)


def _base_name(efst):
    """O nome do efeito na base em português, ou "" quando ela não tem um nome de verdade."""
    name = (STATUSES.get(str(efst)) or {}).get("name") or ""
    if _korean(name):
        name = STATUS_PT_FIX.get(efst, "")
    return "" if name == "?" or "%" in name else name


def status_name_pt(efst):
    """Nome em português (com os nomes do simulador): é o que a lógica usa para classificar."""
    name = _base_name(efst)
    sim = SIM_BUFFS.get(efst) or SIM_DEBUFFS.get(efst)
    if sim:
        if not name or _norm(name) == _norm(sim) or efst in SIM_ONLY:
            return sim
        return "%s (%s)" % (sim, name)
    if name:
        return name
    info = EFST.get(str(efst)) or {}
    for sid in info.get("s", []):                    # nome da skill que aplica o status
        sk = SKILLS.get(str(sid))
        if sk and sk.get("name"):
            return sk["name"]
    if info.get("c"):
        return info["c"].replace("_", " ").title()
    return "Status %d" % efst


def transforms():
    """As transformações de carta ou item que o jogo tem (tools/build_transforms.py): [dict(id (o monstro que o
    servidor manda), ids (ele e os outros monstros de mesmo nome), name (como a descrição do item chama: "Celia
    Alde"), items (os itens que dão), secs (o que as descrições dizem que dura))]. Cada uma tem o acompanhamento dela
    nos efeitos acompanhados (o usuário, 2026-12-15)."""
    if not _TF:
        rows = [r for r in (_load("transforms.json").get("list") or []) if r.get("id") and r.get("name")]
        _TF.update(rows=rows, by={i: r for r in rows for i in r.get("ids") or [r["id"]]})
    return _TF["rows"]


def transform_row(mob):
    """A transformação (linha de `transforms`) de um monstro que o servidor mandou, ou None se não é das conhecidas."""
    transforms()
    return _TF["by"].get(mob)


def transform_mob_name(mob):
    """O monstro de uma transformação ("Grand Pere"), ou None. As conhecidas levam o nome que a descrição do item usa
    ("Celia Alde", e não "Feiticeira Celia", o nome do monstro); em inglês e espanhol, o nome do monstro no jogo."""
    row = transform_row(mob) if mob else None
    if row:
        return game_name("monster", row["id"], row["name"])
    name = monster_name(mob) if mob else None
    return name or (_("Grand Pere") if mob == PIANO_MOB else None)


def transform_name(mob):
    """O nome de uma transformação pelo monstro: "Transformação Grand Pere" (a da Carta Jitterbug, que os jogadores
    chamam de piano; o usuário preferiu o nome formal), "Transformação Celia Alde"..."""
    name = transform_mob_name(mob)
    return _("Transformação %s") % name if name else status_name(TRANSFORM_EFST)


def transform_tag(mob):
    """Para o detalhe de um golpe dado transformado: "transformado em Grand Pere"."""
    name = transform_mob_name(mob)
    return _("transformado em %s") % name if name else _("transformado")


def ring_effect(n):
    """O bônus sorteado do Anel dos Nibelungos pelo número que o servidor mandou ("Dano físico racial +20%"), ou
    None se o número não veio (o Anel já estava ativo quando a gravação começou)."""
    text = RING_EFFECTS.get(n)
    return _(text) if text else None


def ring_name(n):
    """"Anel dos Nibelungos: Dano físico racial +20%": o nome do status com o bônus sorteado."""
    effect = ring_effect(n)
    return "%s: %s" % (status_name(RING_EFST), effect) if effect else status_name(RING_EFST)


def transform_desc(mob):
    """O que a transformação faz (a do Grand Pere, pelo texto da carta e pelo tempo medido; as outras, pelo item)."""
    if mob == PIANO_MOB:
        return _("+200% de dano físico e mágico contra Neutro e cura de 2.000 HP ao começar; dura 5 s (a carta diz 6). "
                 "Vem da Carta Jitterbug com as Cartas Pere Cantante e Pere Dançante")
    row = transform_row(mob)
    names = [n for n in (item_name(i) for i in (row["items"] if row else [])[:3]) if n]
    if names:
        return _("Transformação de uma carta ou item ao atacar: o efeito é o do item. Vem de: %s") % ", ".join(names)
    return _("Transformação de uma carta ou item ao atacar: o efeito é o do item")


def status_kind(efst):
    const = (EFST.get(str(efst)) or {}).get("c", "")
    if efst == TRANSFORM_EFST:
        return "Classe/outros"        # a Transformação Grand Pere e as outras de carta são buffs de verdade
    if any(p in const for p in SYSTEM_EFST):
        return "Sistema"
    if efst in PARTY_BUFFS:
        return "Grupo/suporte"
    n = _norm(status_name_pt(efst))
    if any(w in n for w in SERVICE_WORDS) or any(p in const for p in SERVICE_EFST):
        return "Serviço"
    if any(w in n for w in CONSUMABLE_WORDS):
        return "Consumível"
    if n.startswith("status ") or not const:
        return "Outro"
    if not (EFST.get(str(efst)) or {}).get("s") and any(p in const for p in ITEM_EFST):
        return "Consumível"           # nenhuma skill aplica e o código é de item (comida, poção, pergaminho...)
    return "Classe/outros"


def status_desc(efst):
    """O que o status faz, com o texto do próprio jogo (descrição do ícone) no idioma escolhido."""
    if efst == MIRACLE_EFST:
        return _("Todos os monstros viram alvos estelares por 1 hora (+XP com a Bênção Estelar)")
    if efst == TRANSFORM_EFST:
        return _("Transformação de uma carta ou item ao atacar (a Transformação Grand Pere, da Carta Jitterbug: +200% "
                 "de dano contra Neutro por 5 s)")
    return clientdata.NAMES.game_name("status_desc", efst) or ""


def status_alert(efst, total_ms):
    """Avisar quando este buff acabar no meio da luta?"""
    kind = status_kind(efst)
    return kind in ("Grupo/suporte", "Consumível") or (kind == "Classe/outros" and total_ms >= 60000)


# Slots de equipamento (máscara de posição do rAthena), na ordem de exibição
EQUIP_SLOTS = [(256, "Topo"), (512, "Meio"), (1, "Baixo"), (16, "Armadura"), (2, "Arma"), (32, "Escudo"),
               (4, "Capa"), (64, "Sapato"), (8, "Acessório esq."), (128, "Acessório dir."), (32768, "Munição"),
               (1024, "Visual topo"), (2048, "Visual meio"), (4096, "Visual baixo"), (8192, "Visual capa"),
               (65536, "Sombrio armadura"), (131072, "Sombrio arma"), (262144, "Sombrio escudo"),
               (524288, "Sombrio sapato"), (1048576, "Sombrio acess. dir."), (2097152, "Sombrio acess. esq.")]
GRADES = {1: "D", 2: "C", 3: "B", 4: "A"}
# parte do visual (rrf.LOOK_TYPES) -> bit da posição em EQUIP_SLOTS: o que se vê do equipamento de outro jogador
LOOK_SLOTS = {"weapon": 2, "shield": 32, "head_top": 256, "head_mid": 512, "head_bottom": 1}


def item_name(item_id):
    e = ITEMS.get(str(item_id))
    return game_name("item", item_id, e.get("name") if e else None) or "Item %d" % item_id


def item_text(it):
    """"+12 Coroa de Belzebu [1] (Carta X) · grau A · ATQ +5%"""
    name = item_name(it.item_id)
    text = ("+%d " % it.refine if it.refine else "") + name
    cards = [item_name(c) for c in it.cards if c > 0 and str(c) in ITEMS]
    if cards:
        text += " (%s)" % ", ".join(cards)
    if it.grade in GRADES:
        text += _(" · grau %s") % GRADES[it.grade]
    opts = []
    for oid, val, _param in it.options:
        fmt_ = game_name("option", oid, RANDOM_OPTIONS.get(str(oid)))
        if fmt_:
            try:
                opts.append(fmt_ % val if "%d" in fmt_ else fmt_.replace("%%", "%"))
            except (TypeError, ValueError):
                opts.append(fmt_.replace("%%", "%"))
    if opts:
        text += " · " + ", ".join(opts)
    return text


def job_name(jid):
    return game_name("job", jid, JOBS.get(str(jid))) or ""


class Stat:
    __slots__ = ("total", "hits", "max_hit", "crits", "first", "last", "active", "run0", "run1")

    def __init__(self):
        self.total = self.hits = self.max_hit = self.crits = 0
        self.first = self.last = None
        self.active = 0                   # tempo batendo das sequências já fechadas (ver active_ms)
        self.run0 = self.run1 = None

    def add(self, dmg, t, crit=False):
        self.total += dmg
        self.hits += 1
        if dmg > self.max_hit:
            self.max_hit = dmg
        if crit:
            self.crits += 1
        if self.first is None:
            self.first = t
        self.last = t
        if self.run1 is None or t - self.run1 > ACTIVE_GAP_MS:
            if self.run1 is not None:
                self.active += self.run1 - self.run0 + ACTIVE_TAIL_MS
            self.run0 = t
        if self.run1 is None or t > self.run1:
            self.run1 = t

    def active_ms(self):
        open_run = self.run1 - self.run0 + ACTIVE_TAIL_MS if self.run1 is not None else 0
        return max(1000, self.active + open_run)


# chefe que muda: Mudar Propriedade (skill -> elemento novo) e Imunidade a uma propriedade (status -> elemento)
POINTS_KEY = "gQdADQ"         # "A dificuldade atual de Betelgeuse é de {0} pontos."
FURY_KEY = "mAdADQ"           # "Betelgeuse sai de cima da área selada e libera todo o seu poder por um breve período."
LEVEL_SAY_KEY = "qJbNDA"      # Oscar no fim da Glast Heim Infernal: "vocês derrotaram a {1} na dificuldade {0}"
PROP_SKILLS = {162: "Water", 163: "Earth", 164: "Fire", 165: "Wind", 166: "Poison", 167: "Holy", 168: "Dark",
               169: "Ghost"}
IMMUNE_EFST = {1016: "Neutral", 1017: "Water", 1018: "Earth", 1019: "Fire", 1020: "Wind", 1021: "Poison",
               1022: "Holy", 1023: "Dark", 1024: "Ghost", 1025: "Undead"}
MOB_SIZE = {int(k): v for k, v in _load("mob_size.json").items()}   # "S" pequeno, "M" médio, "L" grande
# Áreas de suporte no chão (tipo da unidade -> skill). O efeito vale para quem está em cima e o replay não traz
# status nenhum: só as células da área (quando aparecem e quando somem) e a posição de cada um.
AREA_SKILLS = {0x9A: 285, 0x9B: 286, 0x9C: 287, 0x9D: 288, 0xB7: 405, 0xF1: 2465, 0xF2: 2466, 0xF3: 2467, 0xF4: 2468}
AREA_JOIN_MS = 500            # as células de um mesmo lançamento chegam juntas
AREA_BACK_MS = 5000           # célula que some num teleporte e volta até isso depois nunca saiu do chão
# mecânicas do chefe que viram aviso no widget (cartão de 5 s, o mesmo da troca de propriedade)
MAX_PAIN_EFST = 713           # Dor Máxima no chefe: devolve parte de cada golpe em quem bate
RELIEVE_EFST = 1166           # Alívio (redução de dano do chefe): val = %
DEFENSE_PCT = 99              # Alívio de 99% = modo defesa (Aquila sem éter verde)
RELIEF_HIGH = 90              # nos outros chefes (Betelgeuse) o Alívio sobe 10% por Alma viva: avisa a partir disto
RELIEF_REPEAT_MS = 15000      # o Alívio oscila (uma Alma morre, outra nasce): o aviso não repete antes disso
RELIEVE_BIRTH_MS = 30         # o Alívio do começo chega junto com o nascimento do chefe (até 18 ms nos replays);
                              # nascido à vista sem ele = Aliviar 0 (Defesa selada)
DEF_BREAK_SKILLS = {2218, 2219, 2220, 2221}   # Tetra Vortex que o Aquila usa em si mesmo quando a defesa cai
DEF_BREAK_BOSSES = {21531, 21588}
MECH_REPEAT_MS = 3000         # o mesmo aviso do mesmo chefe não repete antes disso
MAXPAIN_ATK = 717             # o reflexo da Dor Máxima; sem o status no chefe, ele a usou fora da tela
MAXPAIN_GUESS_MS = 12000      # a Dor Máxima dura 10 s: reflexo depois disso já é outro uso
SELF_DESTRUCT = 173           # Autodestruição (os Robovacs do Aquila tiram HP fixo, sem pacote de dano)
# "Curar" do monstro (NPC_DAMAGE_HEAL), usado nele mesmo: por 30 s o dano físico (nível 1), mágico (2) ou especial
# (3) vira cura; os golpes chegam com dano 0 (o Atroce do Laboratório Central, a cada 35–43 s). O status não chega
# para quem vê, só o uso (que vem duas vezes, 1 s uma da outra)
DAMAGE_HEAL = 753
DAMAGE_HEAL_MECH = {1: "heal_phys", 2: "heal_magic", 3: "heal_misc"}
# Curar num monstro: o pacote traz, no lugar do nível, quanto ele curou de verdade (a Juncea de Simulação se cura até
# o cheio: 123.643.560 = o que faltava, na RagnarokReplay_0138; o Drenar Sangue dela chega como Curar sem quem lançou)
HEAL_SKILL = 28
DAMAGE_HEAL_S = 30
# anúncios da sala do Aquila (chave do texto, igual em todo idioma): o éter amarelo acabou / foi fornecido, e a
# recarga do éter verde terminou (a defesa do núcleo some por 5 s: a quebra de defesa)
ROOM_KEYS = {"ni0XDg": ("overload", True), "nS0XDg": ("overload", False), "my0XDg": ("defbreak", True)}
DEF_BREAK_SAME_MS = 2000      # o mesmo anúncio repetido em menos que isso é a mesma quebra
# Arena noturna de Geffen (torneio de magia noturno): antes de cada rodada a sala anuncia a vida do adversário e as
# estrelas da Barreira de Aura (cada estrela = 10% de redução de dano, o Alívio dele); o adversário aparece ~8 s
# depois. O servidor manda 2 bilhões como vida máxima deles (a da base), mas a vida atual é a de verdade.
ARENA_HP_KEY = "lGJyDQ"       # "HP! {0}, Barreira de Aura de {1} estrelas!"
ARENA_NEXT_MS = 30000
SURVIVED_FRAC = 0.5           # sumiu "morto" tendo levado menos que metade da última vida mandada: saiu vivo
HATE_SKILL = 434              # Oposição Solar, Lunar e Estelar: o nível do uso diz a casa (1, 2, 3)
# As plantas que o Biólogo invoca gastando Frasco de Terrário: skill -> (monstro invocado, item gasto, duração em s
# por nível, da descrição da skill no jogo). A planta nasce no instante do uso (0 a 28 ms depois, em 22 usos medidos
# em 2026-12-14) com o AID do dono no campo GID, anda atrás dele (num teleporte reaparece 0,4 s depois, com o mesmo
# número) e, quando o tempo acaba, some com o aviso de "saiu da tela" (a Árvore Infernal nv 5 durou 180,0 s).
SUMMON_SKILLS = {
    5344: (20848, 1000281, (120, 180, 240, 300, 360)),      # Cultivar Bárbaro
    5345: (20849, 1000281, (120, 180, 240, 300, 360)),      # Cultivar Fada
    5346: (20850, 1000281, (120, 180, 240, 300, 360)),      # Cultivar Vinha
    5348: (20851, 1000281, (60, 90, 120, 150, 180)),        # Cultivar Árvore Infernal
}
SUMMON_JOBS = {v[0]: k for k, v in SUMMON_SKILLS.items()}
SUMMON_ITEMS = frozenset(v[1] for v in SUMMON_SKILLS.values())
SUMMON_LINK_MS = 1000         # o uso da skill e o nascer da planta chegam juntos (em qualquer ordem)
HIDE_NAMES = False            # ligado só enquanto se copia uma imagem sem nomes: cada jogador aparece como a classe
BOSS_ALERT_HP = 50000000      # sem marca de MVP, só avisa de chefe com pelo menos isto de HP na tabela
MVP_REPEAT_MS = 2000          # o aviso de MVP (0x010c) chega repetido, até 70 vezes em 8 ms: um só por MVP
DEVOTION_MAX = 5              # o Sacrifício protege até 5 jogadores por Guardião Real
HEALTH_MAX = 5000             # estados negativos guardados (para os indícios)
POSES_MAX = 5000
ACTS_MAX = 120000               # instantes de ação de quem grava lembrados (act_t)
ACT_STEP_MS = 100               # ...um a cada tanto, no máximo
# as skills que só deslocam quem usa (não batem em nada nem ajudam ninguém): na divisão do tempo da faixa "Até o
# próximo nível" contam como andar, e não como bater (o usuário, 2026-12-20: o Passo Etéreo contava como "batendo").
# Teleporte, Portal, Recuar, Passo Etéreo, Corrida, Salto (Taekwon), Salto das Sombras, Propulsão Traseira e
# Dianteira, Salto Etéreo (o do Rebelde e do Night Watch) e Pulo do Gato
MOVE_SKILLS = frozenset((26, 27, 150, 264, 411, 426, 529, 2264, 2265, 2564, 5023))
PVP_HITS_MAX = 20000            # golpes de jogador em jogador lembrados (os indícios beta medem a reação)               # sentar/levantar guardados (o que passar disso sai do começo)
PC_SPANS_MAX = 100            # trechos à vista guardados por jogador (a aba Dano lista quem esteve presente)


def _setting_at(log, t):
    """Valor de uma opção do grupo em t, de [(quando mudou, valor)]. O jogo só manda ao entrar num mapa ou quando
    muda: o primeiro valor vale desde o começo da gravação. None se não veio."""
    if not log:
        return None
    v = log[0][1]
    for when, val in log:
        if when > t:
            break
        v = val
    return v


class Hit:
    """Um evento de dano guardado para a analise."""
    __slots__ = ("t", "src", "raw", "dst", "dst_raw", "skill", "dmg", "hits", "crit", "miss", "out")

    def __init__(self, x, src, dst, dst_raw, out):
        self.t = x.time
        self.src = src            # aliado: dono (invocacao/unidade resolvida); monstro: 1a fase
        self.raw = x.src          # quem bateu de fato
        self.dst = dst            # monstro: 1a fase; aliado: dono
        self.dst_raw = dst_raw
        self.skill = x.skill
        self.dmg = x.damage
        self.hits = x.hits
        self.crit = x.crit
        self.miss = x.miss
        self.out = out            # True = aliado batendo; False = monstro batendo


class Encounter:
    def __init__(self, t):
        self.start = t
        self.last = t
        self.paused = 0                                    # trocas de fase (fora do tempo de DPS)
        self.pauses = []                                   # (de, até) de cada troca de fase
        self.by_source = collections.defaultdict(Stat)     # dono (AID) -> Stat
        self.by_skill = collections.defaultdict(Stat)      # (fonte, skill) do jogador -> Stat
        self.by_target = collections.defaultdict(int)      # alvo -> dano (todos os jogadores)
        self.my_targets = collections.defaultdict(int)     # alvo -> dano (so o jogador)

    def duration_ms(self, now=None):
        end = self.last if now is None else max(self.last, now)
        return max(1000, end - self.start - self.paused)


class Combat:
    """Recebe os pacotes do replay e mantem o encontro atual + historico."""

    def __init__(self, session, gap_ms=10000, targets="all"):
        self.session = session
        self.path = None              # .rrf de onde veio (ReplayFile preenche)
        self.targets = targets        # "all" = todos os monstros; "mvp" = só MVPs e bonecos de treino
        self.trap_log = []            # (t, aid) de cada armadilha do mapa que atingiu um aliado
        self.effect_log = collections.defaultdict(list)   # aid aliado -> [(t, id do efeito)]
        self.party = set()            # membros do grupo (quem recebe 0x080e) — você entra à parte
        self.res_log = []             # (t, aid) de cada ressurreição
        self.spawned = {}             # AID -> quando apareceu pela primeira vez (começo de cada fase de um MVP)
        self.at_start = set()         # AIDs que já estavam na tela quando a gravação começou (a foto do começo)
        self.job_marks = {}           # monstro (id) -> marca de chefe do último pacote de aparecer (0, 1, 2)
        self.announced_hp = {}        # AID -> (vida anunciada, estrelas da Barreira de Aura): adversário da arena
        self._arena_next = None       # (t, vida, estrelas) anunciados para o próximo adversário que aparecer
        self.hp_seen = {}             # AID -> [(t, vida atual)] dos pacotes de aparecer que trazem a vida
        self.left_alive = {}          # AID -> (t, vida que sobrou): o servidor o tirou como "morto", mas estava vivo
        self.phase_marks = []         # (t, fase de verdade) quando aparece uma unidade de PHASE_MARKERS
        self._marker_job = {}         # AID da unidade marcadora -> tipo com que apareceu por último
        self.status_val = {}          # (aid, efst, início) -> val1 (nível/força do efeito)
        self.ring_val = {}            # (aid, início) -> o bônus sorteado do Anel dos Nibelungos (RING_EFFECTS)
        self.status_first = {}        # (aid, efst) -> (t, ligou) do primeiro aviso visto na gravação
        self.status_total = {}        # efst -> maior duração (ms) que o servidor mandou
        self.status_full = {}         # (efst, início) -> duração inteira (ms) da aplicação, só de quem grava
        self.me = session.aid
        self.gap_ms = gap_ms
        self.entities = {}
        self._ent_rev = 0             # muda a cada entidade nova ou trocada (o cache de nomes vale enquanto não mudar)
        self._names = {}              # aid -> (marca, nome para mostrar): name_of era chamado ~260 mil vezes na Linha
        self.name_jobs = {}           # nome que o jogo mandou -> ids de monstro que o usam (disfarces)
        self.owner = {}               # unidade/invocacao -> dono
        # as unidades de chão com dono (0x09ca): o número volta a ser usado por outra coisa quando ela some (o Ifrit
        # do 0197 nasceu com o de uma magia de chão de outro jogador, e o dono dela fazia dele um aliado)
        self.ground_ids = set()
        self.skill_aegis = {}         # nomes da lista de skills do proprio jogador
        self.current = None
        self.history = []             # encontros encerrados (mais recente no fim)
        self.total = None             # tudo desde o inicio (ou desde o ultimo "zerar")
        self.closed_ms = 0            # tempo em combate dos encontros ja encerrados
        self.recent = collections.deque()   # (t, dano) do jogador, para o "DPS agora"
        self.now = 0
        # o tempo do último registro lido. `now` é o relógio da gravação: igual a ele num arquivo já gravado; numa
        # gravação que está sendo feita, anda sozinho entre um pacote e outro (run_clock)
        self.last_rec = 0
        self.map = session.map
        self.map_log = [(0, session.map)]     # (t, mapa) a cada troca de mapa
        # posições (jogadores, chefes e quem grava): aid -> [(t, x de, y de, x para, y para)], tempos à parte
        self.pos_ev = collections.defaultdict(list)
        self.pos_t = collections.defaultdict(list)
        self.speed = {}               # aid -> ms por célula
        self.finished = False         # a gravacao parou (nada mais esta "ao vivo")
        self.dead = set()             # AIDs que morreram (ZC_NOTIFY_VANISH tipo 1)
        self.alias = {}               # fase seguinte de um MVP -> AID da primeira fase
        self.chains = {}              # id do monstro -> [AID da 1a fase, AID da fase atual, ultimo evento]
        self.phases = collections.Counter()   # AID da 1a fase -> numero de fases
        self.phase_starts = collections.defaultdict(list)   # AID da 1a fase -> inicio de cada fase seguinte
        self.phase_hit = {}           # AID da 1a fase -> AID (fase) do ultimo golpe aliado
        # registro completo, para a janela de analise
        self.hits = []                # Hit: aliados -> inimigos e inimigos -> aliados
        self.uses = []                # (t, fonte, fonte_original, alvo, skill) de skills sem dano
        self.casts = []               # (t, fonte, fonte_original, alvo, skill, ms de conjuracao)
        self.deaths = {}              # AID -> quando morreu (a ultima vez)
        self.death_log = []           # (t, AID) de todas as mortes
        # quando quem grava bateu, usou ou conjurou algo, em qualquer alvo (mesmo fora do filtro do dano): a faixa
        # "Até o próximo nível" mostra com isto onde foi o tempo (rowinfo.time_split)
        self.act_t = []
        self.hop_t = []               # ...e quando usou uma skill que só desloca (MOVE_SKILLS): conta como andar
        # o jogo reaproveita o AID: o mesmo monstro ao renascer e, depois de trocar de mapa, outro monstro qualquer.
        # Na hora de cada morte fica anotado quem era: (t, AID) -> (tipo, id do monstro)
        self.death_who = {}
        # o monstro da última vida de cada AID que morreu: o jogo reaproveita os AIDs depois de trocar de mapa (os do
        # farm viram NPCs da cidade), e o dano do alvo fica com o monstro em que ele foi dado (teste72)
        self.last_mob = {}
        self.mob_raw = {}             # monstro -> o nome que o jogo mandou num monstro desse tipo (os novos da LATAM)
        self.off_dmg = {}             # AID -> [dano de quem grava, dano de todos] nos monstros fora do filtro de dano
        self.off_life = {}            # (t, AID) -> o off_dmg da vida que acabou nessa morte
        self.off_last = None          # quando quem grava bateu por último num monstro fora do filtro (ms do replay)
        self.boss_points = []         # (t, pontos) da dificuldade anunciada na sala do chefe (Betelgeuse)
        self.boss_fury = []           # quando a sala anunciou que o Betelgeuse saiu da área selada (fúria)
        self.said_level = []          # (t, dificuldade) dita por um NPC depois do abate (Oscar, Glast Heim Infernal)
        # drops: itens que caíram ou estavam no chão, o que entrou na bolsa de quem grava e prêmios de MVP
        self.ground = {}              # id do item no chão -> drop (enquanto está no chão)
        self.drop_ids = {}            # id do item no chão -> drop (todos, para saber quem pegou)
        self.drops = []               # dict(t, item, count, x, y, fell, gone, mine, mob)
        self.pickups = []             # dict(t, item, count, used): entrou na bolsa de quem grava
        self._pending_pickups = []    # pickups ainda sem item do chão (só os recentes)
        self._gone_by_item = {}       # item -> drops que sumiram do chão, na ordem em que sumiram
        self.mvp_items = []           # (t, item)
        self.mvp_log = []             # (t, AID) de quem ganhou cada MVP à vista (0x010c, um por MVP)
        self.version = 0             # muda a cada evento novo (para a interface saber se redesenha)
        if session.pos:
            self.add_pos(session.aid, 0, session.pos, session.pos)
        self._last_seen = {}
        self.status_on = {}           # (aid, efst) -> [início, duração total, restante] dos ativos
        self.status_seen = {}         # (aid, efst) -> quando chegou o último "ligou" (o restante conta a partir dali)
        self.status_due = {}          # (aid, efst) -> quando acaba pelo tempo do último "ligou" que trouxe tempo
        self.status_log = []          # (aid, efst, início, fim) dos que já acabaram
        self._blend_off = {}          # monstro -> quando a marca do Arranjo Musical saiu dele
        self.hp_log = collections.defaultdict(list)   # aid -> [(t, hp, hp máx.)]
        self.alerts = collections.deque(maxlen=50)    # (nº, t, tipo, texto) para o widget mostrar
        self.miracle_starts = set()   # inícios do Milagre em quem grava
        self.miracles = []            # [início, fim previsto, último proc, "a confirmar" desde (ou None)]
        self._miracle = None          # o que está valendo agora
        self.status_len = {}          # (aid, efst, início) -> duração prevista (ms)
        # status encerrados por uma morte e o "acabou" que o jogo mandou depois (manual, VIP... seguem depois da
        # morte, e o aviso de que venceram chega mais tarde): (aid, efst, início) -> quando acabou de verdade
        self.status_after = {}
        self._died_with = {}          # (aid, efst) -> início do status que a morte encerrou
        self.alert_seq = 0
        self.death_alerts = {}        # nº do aviso de morte -> (aid, t), para o resumo da morte no widget
        self.boss_alerts = {}         # nº do aviso -> o que mudou no chefe (propriedade, imunidade, tamanho)
        self.level_ups = []           # (t, nível novo) de quem grava
        self.hate_marks = []          # (t, casa 0 Solar / 1 Lunar / 2 Estelar, id do monstro, já estava marcado?)
        self.quests_done = []         # (t, id da missão) concluída ou entregue por quem grava
        self.quests_added = []        # (t, id da missão) recebida por quem grava (a espera do lanche nasce na entrega)
        self.bag_out = []             # (t, item, quantidade) que saiu da bolsa de quem grava (entregue a NPC, gasto)
        # áreas de suporte no chão (Vulcão, Insígnias, Proteger Terreno, Prisão de Teia): dict(t, seen, src, skill,
        # level, units=[[início, fim ou None, x, y, raio]]), uma por lançamento
        self.areas = []
        self._area_units = {}         # id da unidade no chão -> (área, célula)
        self._area_cut = None         # instante do último teleporte/troca de mapa (fechou as células abertas)
        self.ground_cells = {}        # (t, quem usou, skill) -> (x, y) das skills usadas numa célula (estão em uses)
        self.hate_uses = []           # (t, quem usou, alvo, nível 1 Solar / 2 Lunar / 3 Estelar) da Oposição
        # missão com progresso nesta gravação -> {(id da caça, ordem do objetivo): (contagem, meta, t)}
        self.quest_hunts = {}
        # missão -> {(id da caça, ordem): [contagem, meta, monstro, mapa ou None]}: os objetivos que o jogo listou (ao
        # entrar no servidor de mapa e ao aceitar a missão). Sem isso só se conhece o objetivo que já contou
        self.quest_goals = {}
        self.quest_prog = {}          # missão -> [t do primeiro progresso nesta gravação, mapa do último]
        self._mech_seen = {}          # (chefe, mecânica) -> t do último aviso
        self._maxpain_guess = {}      # chefe -> quando um reflexo denunciou a Dor Máxima sem o status ter chegado
        self._last_xy = {}            # monstro à vista -> último pacote de posição: (pid, bytes) ou (None, (x, y))
        self.booms = []               # (t, monstro, (x, y) ou None) de cada Autodestruição
        self.overloads = []           # [começo, fim ou None] da sobrecarga do Aquila, pelos anúncios da sala
        self.def_breaks = []          # instantes das quebras de defesa do Aquila, pelos anúncios da sala
        self.sight = collections.defaultdict(list)   # chefe -> [(t, à vista?)]: o golpe de fora da tela não chega
        self.sight_out = collections.defaultdict(list)   # chefe -> [(t, tipo)]: como sumiu (0 visão, 1 morto, 3 tele)
        self.boss_info = []           # [(t, tipo, x, y, tempos, nome)] do Espelho Convexo (0x0293, rrf.parse_boss_info)
        self.teleports = []           # instantes em que quem grava teleportou no mesmo mapa (Asa de Mosca, Teleporte)
        self.tombs = {}               # túmulo de MVP (NPC 565) -> dict(t, pos, mapa, name, died (h, m), gone (t, tipo))
        self._relieve_base = {}       # chefe -> Alívio (%) com que apareceu (o nível sem nenhuma Alma)
        self._relieve_last = {}       # chefe -> último Alívio (%) visto
        self._relieve_off = {}        # chefe -> quando o Alívio desligou pela última vez
        self._born = {}               # chefe -> quando nasceu à vista (0x09fe; os outros só dizem que entrou na visão)
        self.sense = []               # (t, classe, HP atual, nível): Sentido usado por alguém do grupo (0x018c)
        self.mob_heals = []           # (t, monstro, quanto curou): Curar num monstro, com o valor do pacote
        self.devotion = {}            # Guardião Real -> [(t, (protegidos...), distância)], a lista a cada mudança
        # (t, 0/1): divisão de EXP do grupo (1 = dividida igual entre os do mapa), desde o instante 0 pelo cabeçalho
        self.exp_share = [(0, int(session.party_exp))] if getattr(session, "party_exp", None) is not None else []
        self.item_share = []          # (t, 0/1): itens do grupo (1 = o que um pega é dividido no grupo; só o 0x07d8)
        self.party_info = {}          # aid -> dict(name, job, level, map, online, leader): o que o jogo diz do grupo
        self.party_maps = collections.defaultdict(list)   # aid -> [(t, mapa ou "" se offline)]
        self.roster_at_start = False  # o cabeçalho trouxe o retrato do grupo (quem não está nele entrou depois)
        self.party_name = ""
        self.party_pos = collections.defaultdict(list)    # aid -> [(t, x, y)]: membro do grupo no minimapa
        # aid -> [t]: o membro do grupo deu sinal no mapa de quem grava (a vida e a posição no minimapa, que o jogo só
        # manda de quem está no mesmo mapa), um a cada PARTY_SEEN_MS: os membros no mapa na divisão igual da XP
        self.party_seen = collections.defaultdict(list)
        self.mvp_exp = []             # (t, EXP): bônus de MVP de quem grava (0x010b)
        self.sys_msgs = []            # (t, número da mensagem, valor): mensagens do sistema (tabela do jogo)
        self.name_info = {}           # aid -> (grupo, clã, cargo no clã, título): o nome completo (0x0a30)
        self.looks = {}               # aid -> dict(level, guild, sex, weapon, shield, head_*, robe) dos jogadores
        # os jogadores à vista: aid -> [[entrou, saiu ou None, como saiu], ...] (o usuário, 2026-12-19: a aba Dano
        # mostra também quem esteve presente no mapa e não causou dano). Como saiu: o tipo do aviso do jogo (0 andou
        # para fora da tela, 1 morreu, 2 saiu do jogo, 3 teleportou) ou None (quem grava é que trocou de mapa ou
        # teleportou). Cada um guarda os PC_SPANS_MAX trechos mais novos
        self.pc_spans = {}
        self.hp_pct = collections.defaultdict(list)       # aid -> [(t, %)]: barra de HP dos monstros comuns
        self.broken = []              # (t, aid, posição): equipamento quebrado
        self.look_lost = []           # (t, aid, bit da posição): arma, escudo ou chapéu que saiu do visual de alguém
        self._mask = {}               # aid -> (nº de entidades, nome sem identificar) para HIDE_NAMES
        self.fight_ends = {}          # nº do aviso -> (chave do chefe, t da morte), para o resumo da luta no widget
        self._alerted = {}
        self._end_pending = {}        # efst -> quando acabou: buff importante que vira aviso se não voltar logo
        self.bag = {}                 # slot da bolsa -> Item
        self.prod = production.Tracker(session.aid)       # criação de itens (aba Produtividade)
        self.pet = pet.Tracker()      # o mascote de quem grava: fome, lealdade, alimentações (modo Mascote)
        self.multi = multi.Tracker()  # os avisos deste jogo: venda na loja, carta no Rodex, mensagem particular
        self.worn = {}                # bit do slot -> Item
        self.equip_log = [(0, {})]    # (t, {bit: Item}) a cada troca
        self.items_known = False      # a bolsa e o vestido já vieram (do cabeçalho ou da lista de uma carga de mapa)
        self._inv = None              # a lista da bolsa em montagem (rrf.inv_items)
        self._wear_seen = False       # já houve troca de equipamento na gravação
        self.options = collections.defaultdict(list)   # aid -> [(t, opções)] (União = OPTION_FLYING)
        self.sprite_log = collections.defaultdict(list)  # aid -> [(t, forma nova)] (monstros que mudam de forma)
        self.max_hp_seen = {}
        self._fusion_armed = [True, True]
        # atributos de quem grava ao longo da gravação: nome -> [(t, valor)], só quando muda (ASPD, ATQ, precisão...)
        self.stat_log = {k: [(0, v)] for k, v in (getattr(session, "stats", None) or {}).items()}
        self.stat_bonus = {}          # atributo (FOR, AGI...) -> [(t, bônus)]
        self.cooldowns = []           # (t, skill, ms) de cada recarga que o jogo mandou para quem grava
        self.post_delays = []         # (t, pós-conjuração de base em ms, depois das reduções em ms) de quem grava
        self.item_uses = []           # (t, quem usou, item) de cada item usado por alguém à vista
        self.health = []              # (t, quem, estados negativos que começaram): veneno, maldição, silêncio...
        self._health = {}             # quem -> o healthState atual
        self.poses = []               # (t, quem, 2 = sentou ou 3 = levantou) de quem está à vista
        self.pvp_hits = []            # (t, quem bateu, em quem, habilidade) de jogador em jogador: fora do dano
        self.item_left = []           # (t, item, quantos sobraram) de cada item que quem grava usou
        # as invocações de quem grava (SUMMON_SKILLS): monstro -> [começo, nível do uso (0 = não visto), aid ou None,
        # sumiu (t, "died" | "out" | "map") ou None]. Uma de cada por vez (a skill invoca "1 único")
        self.summons = {}
        # golpes de um aliado nele mesmo: (t, aid, dano, skill). O dano que a Redenção passa para quem a usou chega
        # assim (skill 0), um pacote por golpe que o aliado protegido levou (o cartão "Redentor")
        self.self_hits = []
        self.cast_stops = []          # (t, quem) de cada conjuração interrompida
        self.skill_fails = []         # (t, skill, causa) de cada vez que a skill de quem grava não saiu
        # chegada de cada golpe de quem grava x relógio do servidor no pacote: a diferença só muda com o atraso
        # (rede ou o jogo travado). tick_late = (chegada - relógio do servidor) menos a do primeiro golpe, em ms
        self.tick_t = array.array("i")
        self.tick_late = array.array("i")
        self._tick0 = None
        # a captura de rede (o arquivo não veio do gravador do jogo): sem FPS, mas com o que o replay não guarda
        self.net = False
        # (t, XP, 1 base / 2 classe, origem, (t, AID) do abate que rendeu ou None): cada ganho de XP que o servidor
        # avisou. O aviso chega no mesmo instante da morte do monstro (0 a 5 ms depois, medido em 1.233 abates): o
        # ganho sem morte ao lado é entrega de missão, ou abate de um membro do grupo fora da tela
        self.xp_gains = []
        self._died = collections.deque(maxlen=24)     # as últimas mortes, ainda sem XP casada
        self.xp_marks = []            # (t, XP de base no nível): a barra de XP exata, a cada ganho
        self.xp_needs = []            # (t, XP do nível inteiro): o servidor manda a cada mapa carregado
        self.job_marks_xp = []        # (t, XP de classe no nível)
        self.party_dead = []          # (t, membro do grupo, morreu?): chega mesmo com ele fora da tela
        self.mob_titles = {}          # unidade -> título que o servidor mandou (na Torre da Constelação, o andar)
        self.skill_scales = []        # (t, quem, skill, nível, x, y, ms): área de skill de monstro avisada no chão
        self.identity_at = None       # quando o nome ou a classe de quem joga chegou pelo grupo (sessão pega no meio)
        # (t, EXP %, perda ao morrer %, drop %, {origem: (EXP, morte, drop)}): as taxas que o servidor manda ao
        # entrar no jogo (o evento do servidor vem aqui: "servidor": +100 de EXP)
        self.server_rates = []
        self.mob_levels = {}          # monstro (id) -> nível que veio no pacote de aparecer
        # a sessão da rede começou com o personagem entrando no jogo (o cabeçalho trouxe bolsa, vestidos e efeitos)?
        # Numa sessão pega no meio, o equipamento não se sabe, e os efeitos só a partir do 1º mapa carregado
        self.net_fresh = False
        self.net_old = False          # sessão da captura até a 2.3.0: o cabeçalho ficava com o estado da ÚLTIMA troca
        self.net_head_late = False    # ...e o mapa do começo ainda não foi achado (o primeiro aviso de mapa decide)
        self.map_moves = 0            # avisos de mapa (troca ou teleporte) já lidos
        self.server_moves = []        # quando quem grava trocou de servidor de mapa (o jogo confere os itens de novo)
        self.job_log = []             # (t, classe de antes, classe nova): quem grava mudou de classe na gravação
        self.net_buffs_at = None      # desde quando os efeitos de quem joga são conhecidos (0 = desde o começo)
        if session.option:
            self.options[self.me].append((0, session.option))

    # --- nomes ---------------------------------------------------------

    def summon_used(self, t, skill, level):
        """Quem grava usou uma skill de invocação: o tempo da planta conta daqui (a que nascer em seguida é dela;
        a que nasceu um instante antes, também)."""
        job = SUMMON_SKILLS[skill][0]
        old = self.summons.get(job)
        aid = old[2] if old is not None and old[3] is None and t - old[0] <= SUMMON_LINK_MS else None
        self.summons[job] = [t, level, aid, None]
        self.version += 1

    def summon_seen(self, t, e):
        """Uma invocação de quem grava apareceu: nasceu agora, voltou à tela ou já estava lá no começo da gravação."""
        rec = self.summons.get(e.job)
        if rec is not None:
            if rec[2] == e.aid and rec[3] is None:
                return                            # a mesma, andando (o pacote se repete a cada passo)
            if (rec[2] in (None, e.aid)                              # a que o uso anunciou, ou a mesma de volta
                    or (rec[3] is not None and rec[3][1] == "map")   # depois de uma troca de mapa (o número pode mudar)
                    or t - rec[0] <= SUMMON_LINK_MS):                # a nova do uso de agora (a antiga ainda andava)
                rec[2], rec[3] = e.aid, None
                self.version += 1
                return
        self.summons[e.job] = [t, 0, e.aid, None]         # sem o uso à vista: não se sabe o nível, nem quanto falta
        self.version += 1

    def add_entity(self, e):
        if e.job in SUMMON_JOBS and e.gid == self.me and e.kind != "pc":
            self.summon_seen(self.now, e)
        if e.aid in self.ground_ids:              # o número de uma unidade de chão que sumiu sem aviso: agora é isto
            self.ground_ids.discard(e.aid)
            self.owner.pop(e.aid, None)
        old = self.entities.get(e.aid)
        if old and not e.name and old.name:
            e.name = old.name
        self.entities[e.aid] = e
        self._ent_rev += 1
        if e.kind == "mob" and e.name and e.job:
            self.mob_raw.setdefault(e.job, e.name)
        if e.kind == "mob" and e.name and "#" not in e.name:
            # o mesmo nome em monstros diferentes: é um rótulo da instância, não o nome deles (os rótulos "nome#n"
            # ficam de fora: o jogo mostra o rótulo, "2 Zone Patrol", e é por ele que o jogador conhece o monstro)
            self.name_jobs.setdefault(e.name, set()).add(e.job)

    def disguised(self, e):
        """O nome que o jogo mandou para este monstro é um disfarce (e o nome de verdade é o do id dele)? Um
        disfarce conhecido, o mesmo nome em monstros diferentes, ou um rótulo de script sem nada antes do "#"."""
        name = e.name or ""
        return (name in DISGUISE_KEYS or len(self.name_jobs.get(name, ())) > 1
                or (name.startswith("#") and not name.startswith("\x1c"))
                or any("가" <= ch <= "힣" for ch in name))     # em coreano: o servidor não traduziu

    def mob_name(self, e):
        """Nome para mostrar de um monstro: o que o jogo mostra (o nome mandado, sem o "#..." dos rótulos de script)
        ou, se for disfarce, o de verdade pelo id; sem nenhum dos dois, "Monstro 1234"."""
        if e.name and self.disguised(e):
            real = monster_name(e.job)
            if real:
                return real
        name = clientdata.NAMES.resolve(e.name) if e.name else None
        if name and "#" in name:
            name = name.split("#", 1)[0].strip()             # o jogo esconde o que vem depois do "#"
        name = name or monster_name(e.job)
        if not name and (e.name or "").startswith("#"):
            # só um rótulo de script ("#bb5m1_1"): objeto escondido da instância, sem nome no jogo (HIDDEN_MOB8 no
            # Edda do Biolaboratório, que leva golpes de 1 de dano e some quando a etapa termina)
            return _("Objeto escondido")
        return name or _("Monstro %d") % e.job

    def owner_of(self, aid):
        o = self.owner.get(aid)
        if o is not None:
            return o
        # invocacoes trazem o AID do dono no campo GID do spawn; o dono pode
        # aparecer depois da invocacao, entao isso e conferido na hora do dano
        e = self.entities.get(aid)
        if e is not None and e.kind in SUMMON_KINDS and e.gid and e.gid != aid:
            g = self.entities.get(e.gid)
            if e.gid == self.me or (g is not None and g.kind == "pc"):
                self.owner[aid] = e.gid
                return e.gid
        return None

    def resolve(self, aid):
        for _ in range(4):
            o = self.owner_of(aid)
            if o is None or o == aid:
                break
            aid = o
        return aid

    def masked_name(self, aid):
        """Nome para imagem compartilhada sem nomes: a classe do jogador, numerada quando há mais de um dela.
        None para o que não é jogador."""
        hit = self._mask.get(aid)
        if hit is not None and hit[0] == len(self.entities):
            return hit[1]
        e = self.entities.get(aid)
        if aid == self.me:
            job = self.session.job
        elif e is not None and e.kind == "pc":
            job = e.job
        else:
            return None
        name = job_name(job) or _("Jogador")
        same = sorted({a for a, x in self.entities.items() if x.kind == "pc" and x.job == job}
                      | ({self.me} if self.session.job == job else set()))
        if len(same) > 1:
            name = "%s %d" % (name, same.index(aid) + 1)
        self._mask[aid] = (len(self.entities), name)
        return name

    def names_stamp(self):
        """O que muda os nomes para mostrar (as contas guardadas que levam nomes se refazem quando isto muda)."""
        return (self._ent_rev, clientdata.NAMES.version, HIDE_NAMES, self.session.player, i18n.LANG)

    def name_of(self, aid):
        """Nome para mostrar (guardado enquanto nenhuma entidade mudar, os nomes do jogo não terminarem de carregar
        e a opção "sem nomes" não trocar)."""
        stamp = (self._ent_rev, clientdata.NAMES.version, HIDE_NAMES, self.session.player, i18n.LANG)
        hit = self._names.get(aid)
        if hit is not None and hit[0] == stamp:
            return hit[1]
        name = self._name_of(aid)
        self._names[aid] = (stamp, name)
        return name

    def _name_of(self, aid):
        if HIDE_NAMES:
            masked = self.masked_name(aid)
            if masked:
                return masked
        if aid == self.me:
            return self.session.player or _("Você")
        e = self.entities.get(aid)
        if e:
            if e.kind == "mob":
                return self.mob_name(e)
            name = clientdata.NAMES.resolve(e.name) if e.name else None
            if name:
                return name
        p = self.party_info.get(aid)
        if p and p.get("name") and not HIDE_NAMES:
            return p["name"]                    # do grupo, nunca apareceu na tela
        return "#%d" % aid

    def is_mvp(self, aid):
        """MVP: marca 2 no pacote de aparecer, chefe em fases ou boneco de treino. A marca do servidor manda: um
        monstro marcado como comum (0) ou chefe menor (1) não é MVP, por mais vida que tenha (os comuns de hoje
        passam de 1 milhão: Torre do Relógio, Edda do Biolaboratório, Torneio de Magia). Sem marca (já estava na
        tela quando a gravação começou): a marca do mesmo monstro em outro pacote, a base do rAthena ou vida de
        chefe na tabela."""
        aid = self.alias.get(aid, aid)
        e = self.entities.get(aid)
        if e is None:
            return False
        if e.boss == 2 or e.job in PHASED_BOSSES or DUMMY_MIN <= e.job <= DUMMY_MAX:
            return True
        if e.boss is not None:
            return False
        mark = self.job_marks.get(e.job)
        if mark is not None:
            return mark == 2
        known = rathena_mvp(e.job)
        if known is not None:
            return known
        m = MONSTERS.get(str(e.job)) or {}
        return (m.get("hp") or 0) >= BOSS_ALERT_HP

    def survived(self, aid):
        """Vida que sobrou (ou None) de um monstro que o servidor tirou como "morto": quando ele mandou a vida atual
        (pacote de aparecer, como os adversários da arena noturna) e o dano visto depois disso não chega à metade
        dela, ele não morreu; o tempo da rodada acabou. Na arena o Bruto saiu com ~356 mi depois de 1 minuto.
        Só vale para os adversários anunciados pela arena: em outros mapas muitos monstros mandam a vida e morrem de
        dano que a gravação não mostra (outros jogadores, a autodestruição dos Robovacs, scripts), varrido em 2026-11-18
        nos replays da pasta."""
        seen = self.hp_seen.get(aid)
        if not seen or aid not in self.announced_hp:
            return None
        t0, hp = seen[-1]
        dmg = 0
        for h in reversed(self.hits):
            if h.t < t0:
                break
            if h.out and h.dst_raw == aid:
                dmg += h.dmg
        return hp - dmg if dmg < hp * SURVIVED_FRAC else None

    def counts_target(self, aid):
        return self.targets != "mvp" or self.is_mvp(aid)

    def target_mob(self, aid):
        """O monstro (id) de um alvo: o que tem o AID agora, ou, se agora ele é de outra coisa (o jogo reaproveita os
        AIDs depois de trocar de mapa: os monstros do farm viram NPCs da cidade), o da última vida dele que morreu.
        None sem saber."""
        aid = self.alias.get(aid, aid)
        e = self.entities.get(aid)
        if e is not None and e.kind == "mob" and e.job:
            return e.job
        return self.last_mob.get(aid)

    def job_name(self, job):
        """O nome de um tipo de monstro: o que o jogo mandou num monstro desse tipo na gravação (sem o "#..." dos
        rótulos), senão o da base do programa (os monstros novos da LATAM só têm o do jogo)."""
        raw = self.mob_raw.get(job)
        name = clientdata.NAMES.resolve(raw) if raw else None
        if name and "#" in name:
            name = name.split("#", 1)[0].strip()
        return name or monster_name(job)

    def target_rank(self, aid):
        """A ordem da aba Alvos (o usuário, 2026-11-20: "MVPs > Monstros chefes > Monstros normais", como um
        favorito automático): 0 MVP (e boneco de treino, is_mvp), 1 monstro chefe (marca 1 no pacote de aparecer;
        sem marca, a do mesmo monstro em outro pacote ou a classe dele no rAthena), 2 o resto. Num mapa de muita vida
        os MVPs com a aura vermelha tomam 1% do dano e iam para o fim da lista, fora da tela (Laboratório Central)."""
        if self.is_mvp(aid):
            return 0
        e = self.entities.get(self.alias.get(aid, aid))
        if e is None or e.kind != "mob":
            return 2
        mark = e.boss if e.boss is not None else self.job_marks.get(e.job)
        if mark is None:
            mark = 1 if rathena_boss(e.job) else 0
        return 1 if mark else 2

    def target_name(self, aid):
        n = self.phases.get(aid, 0)
        return self.name_of(aid) + (_(" ★ (%d fases)") % n if n > 1 else "")

    def is_friendly(self, aid):
        # invocações de jogadores (ex.: Esfera Marinha) são aliadas, mesmo sendo "monstros"
        if aid == self.me or aid in self.owner or self.owner_of(aid) is not None:
            return True
        e = self.entities.get(aid)
        return e is not None and e.kind in FRIENDLY_KINDS

    # --- pacotes -------------------------------------------------------

    def feed(self, records, last_time=None):
        for t, pid, d in records:
            self.handle(t, pid, d)
        if last_time is not None:
            if last_time > self.last_rec:
                self.last_rec = last_time
            if last_time > self.now:
                self.now = last_time
        if self._end_pending:
            self._flush_ends(self.last_rec)

    def run_clock(self, t):
        """A gravação está sendo feita e não chegou pacote: o relógio dela anda até `t` (ms), o tempo que passou de
        verdade desde o último registro lido. Com o personagem parado num lugar calmo o jogo só manda um pacote a
        cada 12 s (o acerto do relógio), e até ele chegar nada andava: os contadores dos efeitos acompanhados
        ficavam parados e pulavam, a luta não acabava, o resumo e o "acabou" de um buff esperavam o pacote seguinte.
        True se o relógio andou."""
        if t <= self.now:
            return False
        self.now = t
        if self._end_pending:
            self._flush_ends(t)
        return True

    def stop_clock(self):
        """A gravação parou (ou o widget passou para outra): o relógio volta para o último registro lido, e a
        gravação fica do tamanho que tem. True se voltou."""
        if self.now == self.last_rec:
            return False
        self.now = self.last_rec
        return True

    def handle(self, t, pid, d):
        if t > self.now:
            self.now = self.last_rec = t
        elif t > self.last_rec:
            self.last_rec = t
        if self._end_pending:
            self._flush_ends(t)
        if pid in rrf.PROD_PACKETS:
            self.prod.feed(t, pid, d)
        if pid in rrf.PET_PACKETS:
            self.pet.feed(t, pid, d)
        if pid in rrf.ALERT_PACKETS:
            self.multi.feed(t, pid, d)
            return
        if pid in rrf.DAMAGE_PACKETS:
            x = rrf.parse_damage(t, pid, d)
            if x is not None:
                if x.skill == FURY_SKILL and x.action == rrf.DMG_SPLASH and self._blend_popped(t):
                    x.skill = BLEND_SKILL             # a explosão da marca do Arranjo Musical
                self.on_damage(x)
                if x.src == self.me:
                    self.note_tick(t, rrf.server_tick(pid, d))
            elif pid in rrf.ACT_OFFSET:
                r = rrf.parse_pickup_action(pid, d)
                drop = self.drop_ids.get(r[1]) if r is not None else None
                if drop is not None and drop["by"] is None:
                    drop["by"] = r[0]                 # quem pegou (qualquer jogador visível)
                    if r[0] == self.me:
                        drop["mine"] = True
                        self.note_act(t)              # pegar o item também é estar ocupado
                    self.version += 1
                if r is None:
                    pose = rrf.parse_pose(pid, d)     # sentar e levantar (a detecção beta mede a reação)
                    if pose is not None:
                        self.poses.append((t, pose[0], pose[1]))
                        if len(self.poses) > POSES_MAX:
                            del self.poses[:len(self.poses) - POSES_MAX]
        elif pid in rrf.SPAWN_PACKETS:
            e = rrf.parse_spawn(pid, d)
            if e is not None:
                first = e.aid not in self.spawned
                self.spawned.setdefault(e.aid, t)
                if pid == rrf.P_SPAWN_IDLE and e.boss and first and e.aid not in self.at_start:
                    # 0x09fe como 1º pacote dele: nasceu agora (o chefe de cada fase nasce assim). O mesmo pacote vem
                    # quando o Aquila volta de um teleporte: aí ele já existia e não conta
                    self._born.setdefault(e.aid, t)
                if e.kind == "mob":
                    if first and self._arena_next is not None and not self.is_friendly(e.aid):
                        at, hp, stars = self._arena_next
                        if t - at <= ARENA_NEXT_MS:
                            self.announced_hp[e.aid] = (hp, stars)
                        self._arena_next = None
                    if e.hp > 0 and e.max_hp > 0:
                        self.hp_seen.setdefault(e.aid, []).append((t, e.hp))
                if e.job in MARKER_JOBS and self._marker_job.get(e.aid) != e.job:
                    self._marker_job[e.aid] = e.job          # cada passo dela repete o pacote: conta só a troca
                    if e.job in PHASE_MARKERS:
                        self.phase_marks.append((t, PHASE_MARKERS[e.job]))
                if e.job == rrf.TOMB_JOB and e.kind == "npc":
                    mv = rrf.spawn_move(pid, d)
                    self.tomb_seen(e.aid, t, mv[1] if mv else None)
                if e.kind == "pc" or e.boss:          # chefes menores e bonecos também: as áreas no chão valem pela posição
                    mv = rrf.spawn_move(pid, d)
                    if mv is not None:
                        self.speed[e.aid] = mv[2]
                        self.add_pos(e.aid, t, mv[0], mv[1])
                if e.kind == "mob":
                    self._last_xy[e.aid] = (pid, d)
                    self.job_marks[e.job] = e.boss
                    if e.job not in self.mob_levels:
                        lv = rrf.spawn_level(pid, d)
                        if lv and 0 < lv < 1000:
                            self.mob_levels[e.job] = lv
                    if e.boss:
                        self.see(e.aid, t, True)
                self.add_entity(e)
                if e.kind == "pc":
                    self.pc_in(e.aid, t)
                    self.set_option(e.aid, t, e.option)
                    # nível, clã e visual: na primeira vez e a cada entrada na tela (o andar repete o pacote a
                    # cada passo; as trocas de visual vêm pelo 0x01d7)
                    if first or pid != rrf.P_SPAWN_NEW:
                        extra = rrf.spawn_extra(pid, d)
                        if extra is not None:
                            self.looks[e.aid] = dict(self.looks.get(e.aid) or {}, **extra)
        elif pid == rrf.P_MOVE_SELF:
            if len(d) >= 12:
                a, b = rrf.movedata(d[6:12])
                self.add_pos(self.me, t, a, b)
        elif pid == rrf.P_STOP or pid in rrf.P_SLIDE:
            if len(d) >= 10:
                aid, x, y = struct.unpack_from("<Ihh", d, 2)
                if aid == self.me or aid in self.pos_ev:
                    self.add_pos(aid, t, (x, y), (x, y))
                if aid in self._last_xy:
                    self._last_xy[aid] = (None, (x, y))
        elif pid == rrf.P_EFFECT:
            r = rrf.parse_effect(d)
            if r is not None and self.is_friendly(r[0]):
                log = self.effect_log[r[0]]
                log.append((t, r[1]))
                if len(log) > 3000:
                    del log[:1000]
                if r[1] in rrf.MAP_DAMAGE_EFFECTS:
                    self.trap_log.append((t, r[0]))
                    self.version += 1
        elif pid == rrf.P_STARSKILL:
            if len(d) >= 32:
                mob, slot, res = struct.unpack_from("<IBB", d, 26)
                if slot < 3 and res in (10, 11) and mob:       # 10 = marcou agora, 11 = já estava marcado
                    self.hate_marks.append((t, slot, mob, res == 11))
                    self.version += 1
        elif pid == rrf.P_QUEST_DONE:
            if len(d) >= 6:
                quest = struct.unpack_from("<I", d, 2)[0]
                self.quests_done.append((t, quest))
                self.quest_hunts.pop(quest, None)
                self.quest_goals.pop(quest, None)
                self.quest_prog.pop(quest, None)
                self.version += 1
        elif pid == rrf.P_QUEST_HUNT:
            for quest, ident, order, goal, count in rrf.parse_quest_hunt(d):
                key = (ident, order)
                self.quest_hunts.setdefault(quest, {})[key] = (count, goal, t)
                listed = self.quest_goals.get(quest)
                if listed is not None and key in listed:
                    listed[key][0], listed[key][1] = count, goal
                prog = self.quest_prog.get(quest)
                if prog is None:
                    self.quest_prog[quest] = [t, self.map]
                else:
                    prog[1] = self.map
                self.version += 1
        elif pid == rrf.P_QUEST_LIST:
            for quest, objs in rrf.parse_quest_list(d):
                self.quest_goals[quest] = {(ident, order): [count, goal, mob, place]
                                           for ident, order, mob, count, goal, place in objs}
                self.version += 1
        elif pid == rrf.P_QUEST_GOALS:
            for quest, mob, goal, count in rrf.parse_quest_goals(d):
                for obj in (self.quest_goals.get(quest) or {}).values():
                    if obj[2] == mob and not obj[1]:           # a meta do objetivo que veio sem ela em 0x0b0c
                        obj[0], obj[1] = count, goal
                        self.version += 1
                        break
        elif pid == rrf.P_SPRITE:
            if len(d) >= 11:
                aid, _kind, cls = struct.unpack_from("<IBI", d, 2)
                log = self.sprite_log[aid]
                e = self.entities.get(aid)
                before = log[-1][1] if log else (e.job if e is not None else 0)
                log.append((t, cls))
                self.version += 1
                old, new = MOB_SIZE.get(before), MOB_SIZE.get(cls)
                if old and new and old != new and self.boss_like(aid):
                    self.boss_change(t, aid, size=new, prev_size=old, form=cls)
        elif pid == rrf.P_OPTION:
            r = rrf.parse_option(d)
            if r is not None:
                self.set_option(r[0], t, r[1])
                hs = rrf.parse_health(d)
                old = self._health.get(r[0], 0)
                if hs is not None and hs != old:
                    # um estado negativo que começou (para os indícios: a cura que vem na hora)
                    self._health[r[0]] = hs
                    if hs & ~old & rrf.HEALTH_BAD:
                        self.health.append((t, r[0], hs & ~old & rrf.HEALTH_BAD))
                        if len(self.health) > HEALTH_MAX:
                            del self.health[:HEALTH_MAX // 4]
        elif pid == rrf.P_GROUND_UNIT:
            r = rrf.parse_ground_unit(d)
            if r and r[0] != r[1]:
                self.owner[r[0]] = r[1]
                self.ground_ids.add(r[0])
            if r and r[4] in AREA_SKILLS:
                self.area_unit(t, *r)
        elif pid == rrf.P_GROUND_GONE:
            if len(d) >= 6:
                gid = struct.unpack_from("<I", d, 2)[0]
                if gid in self.ground_ids:            # a unidade sumiu: o número dela fica livre
                    self.ground_ids.discard(gid)
                    self.owner.pop(gid, None)
                hit = self._area_units.get(gid)
                if hit is not None and hit[1][1] is None:
                    hit[1][1] = t
                    self.version += 1
        elif pid == rrf.P_GROUND_SKILL:
            # skill usada numa célula: não vem como "uso" comum. Vale para jogadores (Vulcão, Insígnia, Florescer)
            # e para monstros (Chuva de Meteoros, Ganbantein, que apaga as áreas do chão)
            r = rrf.parse_ground_skill(d)
            if r is not None:
                # repetição = mesma célula em até 200 ms (uma rajada do chefe muda de célula a cada ~200 ms)
                key, cell = ("g", r[0], r[1]), (r[3], r[4])
                prev = self._last_seen.get(key)
                self._last_seen[key] = (t, cell)
                if prev is None or prev[1] != cell or t - prev[0] > DEDUP_MS:
                    self.uses.append((t, self.actor(r[0], t), r[0], 0, r[1]))
                    if self.uses[-1][1] == self.me:
                        self.note_act(t, r[1])
                    self.ground_cells[(t, r[0], r[1])] = cell
                    self.version += 1
        elif pid in (rrf.P_MAPMOVE, rrf.P_SERVERMOVE, rrf.P_SERVERMOVE_OLD):
            # a troca de servidor de mapa também é troca de mapa (o mesmo começo: mapa, x, y); antes o programa só via
            # o 0x0091 e seguia no mapa antigo (ida ao salão de leilões, a Al de Baran, à entrada de uma instância)
            name = rrf.decode_name(d[2:18])
            name = name[:-4] if name.lower().endswith(".gat") else name
            self.map_moves += 1
            if pid != rrf.P_MAPMOVE:
                self.server_moves.append(t)
            if self.net_head_late and self.map_moves == 1:
                # (captura até a 2.3.0) o mapa do cabeçalho é o do FIM da sessão. O de antes deste primeiro aviso é o
                # próprio mapa do aviso quando ele é um 0x0091 (teleporte dentro do mapa: 98% deles); antes de uma
                # troca de servidor de mapa não se sabe
                first = name if pid == rrf.P_MAPMOVE else ""
                self.map = self.session.map = first
                self.map_log[0] = (0, first)
            self.on_map(t, name)
            self.close_areas(t)
            self.pc_out_all(t)                        # a tela é outra: quem continua por perto aparece de novo
            for rec in self.summons.values():         # a invocação vem atrás e reaparece (ou ficou para trás)
                if rec[3] is None:
                    rec[3] = (t, "map")
            for gid in self.ground_ids:               # as unidades de chão da tela de antes ficaram para trás
                self.owner.pop(gid, None)
            self.ground_ids.clear()
            if pid == rrf.P_MAPMOVE and name.lower() == (self.map or "").lower():
                self.teleports.append(t)       # o mesmo mapa: teleporte (a Caça de MVPs conta)
            if name.lower() != (self.map or "").lower():
                self.on_room(t, "overload", False)
                self.map_log.append((t, name))
            self.map = name
            if len(d) >= 22:
                x, y = struct.unpack_from("<HH", d, 18)
                self.add_pos(self.me, t, (x, y), (x, y))
            self.version += 1
        elif pid == rrf.P_VANISH:
            if len(d) >= 7:
                aid = struct.unpack_from("<I", d, 2)[0]
                e = self.entities.get(aid)
                self._last_xy.pop(aid, None)
                if aid in self.pc_spans:
                    self.pc_out(aid, t, d[6])
                if self.summons:
                    for rec in self.summons.values():
                        if rec[2] == aid and rec[3] is None:
                            rec[3] = (t, "died" if d[6] == 1 else "out")
                            self.version += 1
                if aid in self.sight:
                    self.see(aid, t, False)
                    self.sight_out[aid].append((t, d[6]))
                if aid in self.tombs and self.tombs[aid].get("gone") is None:
                    self.tombs[aid]["gone"] = (t, d[6])
                    self.tombs[aid].setdefault("vis", []).append((t, False))
                    self.version += 1
                if d[6] == 1 or (e is not None and e.kind == "mob"):
                    self.end_statuses(aid, t)          # monstro morto/sumido perde os debuffs
                left = self.survived(aid) if d[6] == 1 and e is not None and e.kind == "mob" else None
                if left is not None:
                    # o tempo da rodada da arena acabou: o servidor tira o adversário como "morto", mas ele saiu vivo
                    self.left_alive[aid] = (t, left)
                    self.version += 1
                elif d[6] == 1:
                    self.dead.add(aid)
                    self.deaths[aid] = t
                    self.death_log.append((t, aid))
                    self._died.append((t, aid))        # para casar com a XP que o servidor avisa em seguida (rede)
                    if e is not None:
                        self.death_who[(t, aid)] = (e.kind, e.job)
                        if e.kind == "mob" and e.job:
                            self.last_mob[aid] = e.job
                    if aid in self.off_dmg:        # a próxima vida desse AID começa do zero
                        self.off_life[(t, aid)] = self.off_dmg.pop(aid)
                    self.version += 1
                    if aid == self.me:
                        self.on_my_death(t)
                    elif self.boss_like(aid) and self.is_mvp(aid):
                        # chefe morto: o widget mostra o resumo da luta (as conclusões do Dedo Duro)
                        self.alert(t, "bossdead", self.name_of(aid))
                        self.fight_ends[self.alert_seq] = (self.alias.get(aid, aid), t)
        elif pid in rrf.STATUS_PACKETS:
            r = rrf.parse_status(pid, d)
            if r is not None:
                self.on_status(t, *r)
        elif pid == rrf.P_BOSS_INFO:
            r = rrf.parse_boss_info(d)
            if r is not None:
                kind, x, y, times, raw = r
                self.boss_info.append((t, kind, x, y, times, raw))
                self.version += 1
        elif pid == rrf.P_BROADCAST:
            for key in rrf.broadcast_keys(d):
                if key in ROOM_KEYS:
                    self.on_room(t, *ROOM_KEYS[key])
                elif key == FURY_KEY and (not self.boss_fury or t - self.boss_fury[-1] > 2000):
                    self.boss_fury.append(t)
                    self.version += 1
            for key, args in rrf.broadcast_arglist(d):
                if key == ARENA_HP_KEY and len(args) >= 2 and args[0].isdigit() and args[1].isdigit():
                    self._arena_next = (t, int(args[0]), int(args[1]))
            for key, value in rrf.broadcast_args(d):
                if key == POINTS_KEY and value.isdigit():
                    self.boss_points.append((t, int(value)))
                    self.version += 1
        elif pid in (rrf.P_ITEM_FALL, rrf.P_ITEM_ENTRY):
            r = rrf.parse_ground_item(pid, d)
            if r is not None and r[0] not in self.ground:
                map_id, item, count, x, y = r
                fell = pid == rrf.P_ITEM_FALL
                kill = self.recent_death(t) if fell else None
                who = self.death_log[kill][1] if kill is not None else None
                drop = dict(t=t, item=item, count=count, x=x, y=y, fell=fell, gone=None, mine=False, by=None,
                            mob=self.name_of(who) if who is not None else None, mob_ent=self.entities.get(who),
                            kill=kill)
                self.ground[map_id] = drop
                self.drop_ids[map_id] = drop
                self.drops.append(drop)
                self.version += 1
        elif pid == rrf.P_ITEM_GONE:
            if len(d) >= 6:
                drop = self.ground.pop(struct.unpack_from("<I", d, 2)[0], None)
                if drop is not None:
                    drop["gone"] = t
                    self._gone_by_item.setdefault(drop["item"], []).append(drop)
                    self.match_loot(t)
        elif pid == rrf.P_PICKUP:
            r = rrf.parse_pickup(d)
            if r is not None:
                self.add_pickup(t, r[0], r[1])
                slot = struct.unpack_from("<H", d, 2)[0] - 2
                old = self.bag.get(slot)
                if old is None or old.item_id != r[0]:     # a bolsa segue certa para saber o que sai dela depois
                    self.bag[slot] = rrf.Item(slot, r[0], r[2])
                self.version += 1
        elif pid == rrf.P_ITEM_DEL:
            r = rrf.parse_item_del(d)
            if r is not None:
                it = self.bag.get(r[0])
                self.bag_out.append((t, it.item_id if it is not None else 0, r[1]))
        elif pid == rrf.P_QUEST_ADD:
            if len(d) >= 6:
                self.quests_added.append((t, struct.unpack_from("<I", d, 2)[0]))
                r = rrf.parse_quest_add(d)
                if r is not None and r[1]:         # os objetivos de caça da missão aceita (a meta vem em 0x08fe)
                    self.quest_goals[r[0]] = {(ident, order): [count, 0, mob, place]
                                              for ident, order, mob, count, place in r[1]}
                self.version += 1
        elif pid == rrf.P_NPC_SAY:
            ts = rrf.tomb_say(d)
            if ts is not None and ts[0] in self.tombs:
                tomb = self.tombs[ts[0]]
                if ts[1]:
                    tomb["name"] = ts[1]
                if ts[2]:
                    tomb["died"] = ts[2]
                    tomb["said"] = t
                self.version += 1
            for key, args in rrf.npc_say_args(d):
                if key == LEVEL_SAY_KEY and args and args[0].isdigit():
                    self.said_level.append((t, int(args[0])))
                    self.version += 1
        elif pid == rrf.P_MONSTER_INFO:
            r = rrf.parse_monster_info(d)
            if r is not None:
                self.sense.append((t, r[0], r[3], r[1]))
                self.version += 1
        elif pid == rrf.P_DEVOTION:
            r = rrf.parse_devotion(d)
            if r is not None:
                log = self.devotion.setdefault(r[0], [])
                if not log or log[-1][1] != r[1]:
                    log.append((t, r[1], r[2]))
                    self.version += 1
        elif pid in (rrf.P_GROUP_EXP, rrf.P_GROUP_EXP2):
            v = rrf.parse_group_exp(d)
            if v is not None and (not self.exp_share or self.exp_share[-1][1] != v):
                self.exp_share.append((t, v))
                self.version += 1
            if pid == rrf.P_GROUP_EXP2 and len(d) >= 7 and (not self.item_share or self.item_share[-1][1] != d[6]):
                self.item_share.append((t, d[6]))
                self.version += 1
        elif pid == rrf.P_PARTY_MEMBER:
            m = rrf.parse_party_member(d)
            if m is not None:
                self.on_party_member(t, m)
        elif pid == rrf.P_PARTY_LIST:
            r = rrf.parse_party_list(d)
            if r is not None:
                self.party_name = r[0] or self.party_name
                for m in r[1]:
                    self.on_party_member(t, m)
                # a lista é o grupo inteiro: quem não está nela saiu do grupo (não divide mais a XP do mapa)
                listed = {m["aid"] for m in r[1]}
                if listed:
                    for aid in self.party - listed - {self.me}:
                        log = self.party_maps[aid]
                        if not log or log[-1][1] != "":
                            log.append((t, ""))
                            self.version += 1
        elif pid == rrf.P_PARTY_LEAVE:
            # um membro saiu do grupo (ou foi expulso): não divide mais a XP. Se quem saiu foi quem grava, ninguém
            # mais é do grupo dele. O jogo também passa a divisão de EXP para individual (vem pelo 0x0101)
            if len(d) >= 6:
                aid = struct.unpack_from("<I", d, 2)[0]
                for gone in (set(self.party) if aid == self.me else {aid} if aid else set()):
                    log = self.party_maps[gone]
                    if not log or log[-1][1] != "":
                        log.append((t, ""))
                        self.version += 1
        elif pid == rrf.P_PARTY_POS:
            r = rrf.parse_party_pos(d)
            if r is not None and r[0] != self.me:
                self.party.add(r[0])
                self.see_party(t, r[0])
                log = self.party_pos[r[0]]
                log.append((t, r[1], r[2]))
                if len(log) > 4000:
                    del log[:1000]
        elif pid == rrf.P_MVP_EXP:
            if len(d) >= 6:
                self.mvp_exp.append((t, struct.unpack_from("<I", d, 2)[0]))
                self.version += 1
        elif pid == rrf.P_MSG:
            if len(d) >= 4:
                self.sys_msgs.append((t, struct.unpack_from("<H", d, 2)[0], None))
        elif pid == rrf.P_MSG_VALUE:
            if len(d) >= 8:
                msg, value = struct.unpack_from("<Hi", d, 2)
                self.sys_msgs.append((t, msg, value))
        elif pid == rrf.P_NAME_ALL:
            r = rrf.parse_name_all(d)
            if r is not None:
                self.name_info[r[0]] = r[2:]
        elif pid == rrf.P_LOOK:
            r = rrf.parse_look(d)
            key = rrf.LOOK_TYPES.get(r[1]) if r is not None else None
            if r is not None and r[1] == 0 and r[0] == self.me and r[2] > 0 and self.session.job \
                    and r[2] != self.session.job:
                self.on_job(t, r[2])
            if key:
                # o tipo "arma" traz a arma e, no 2º valor, o escudo. Uma parte que estava no visual e saiu fica
                # guardada: é o que se vê, na gravação de outro jogador, do que a Quebra Aleatória tirou
                look = self.looks.setdefault(r[0], {})
                new = {key: r[2]}
                if key == "weapon":
                    new["shield"] = r[3]
                for k, v in new.items():
                    if k in LOOK_SLOTS and look.get(k) and not v:
                        self.look_lost.append((t, r[0], LOOK_SLOTS[k]))
                        self.version += 1
                    look[k] = v
        elif pid == rrf.P_HP_PCT:
            if len(d) >= 7:
                log = self.hp_pct[struct.unpack_from("<I", d, 2)[0]]
                if not log or log[-1][1] != d[6]:
                    log.append((t, d[6]))
        elif pid == rrf.P_SKILL_ENTRY_OLD:
            r = rrf.parse_ground_unit_old(d)          # só no começo da gravação (o que já estava no chão)
            if r and r[0] != r[1]:
                self.owner[r[0]] = r[1]
                self.ground_ids.add(r[0])
            if r and r[4] in AREA_SKILLS:
                self.area_unit(t, *r)
        elif pid == rrf.P_EQUIP_DAMAGED:
            if len(d) >= 8:
                pos, aid = struct.unpack_from("<HI", d, 2)
                self.broken.append((t, aid, pos))
                self.version += 1
        elif pid == rrf.P_MVP_ITEM:
            if len(d) >= 6:
                self.mvp_items.append((t, struct.unpack_from("<I", d, 2)[0]))
                self.version += 1
        elif pid == rrf.P_MVP:
            if len(d) >= 6:
                aid = struct.unpack_from("<I", d, 2)[0]
                last = self.mvp_log[-1] if self.mvp_log else None
                if last is None or last[1] != aid or t - last[0] > MVP_REPEAT_MS:
                    self.mvp_log.append((t, aid))
                    self.version += 1
        elif pid == rrf.P_PARAM:
            r = rrf.parse_param(d)
            if r is not None and r[0] in rrf.STAT_PARAMS:
                self.on_stat(t, rrf.STAT_PARAMS[r[0]], r[1])
            if r is not None and r[0] in (rrf.SP_HP, rrf.SP_MAXHP):
                self.on_hp(t, self.me, r[1] if r[0] == rrf.SP_HP else None, r[1] if r[0] == rrf.SP_MAXHP else None)
            elif r is not None and r[0] == rrf.SP_BASELEVEL:
                # subiu de nível: a XP volta a ser exata (o jogo não grava a XP, mas a de cada nível é conhecida)
                last = self.level_ups[-1][1] if self.level_ups else self.session.base_level
                if last and r[1] > last:
                    self.level_ups.append((t, r[1]))
                    self.version += 1
                elif last and self.net and not self.level_ups and 1 < r[1] <= last:
                    # (captura até a 2.3.0) o cabeçalho ficava com o nível da última troca de mapa, e as subidas de
                    # antes eram ignoradas: a sessão que foi do 140 ao 150 era lida inteira no 150, com a tabela de
                    # bônus por nível deslocada. O servidor só manda o nível quando ele sobe (conferido em 194
                    # sessões): o do começo era um a menos que o primeiro que chega
                    self.session.base_level = r[1] - 1
                    if not self.xp_needs:
                        self.session.next_exp = None      # a do cabeçalho era a de um nível mais alto
                    self.level_ups.append((t, r[1]))
                    self.version += 1
                elif not last and r[1] > 1 and any(g[2] == rrf.EXP_BASE for g in self.xp_gains):
                    # sessão da rede pega no meio do jogo, ainda sem nível: o servidor só manda o nível quando ele
                    # muda (nunca ao carregar um mapa: conferido nas capturas), e já havia XP ganha: é uma subida, e o
                    # nível de antes era um a menos. Sem isto a sessão inteira ficava com o nível novo, e a barra que
                    # volta ao zero parecia uma perda de 80% do nível
                    self.adopt_identity(t, level=r[1] - 1)
                    self.level_ups.append((t, r[1]))
                    self.version += 1
                elif not last and r[1] > 0:
                    self.adopt_identity(t, level=r[1])    # sessão da rede pega no meio: o nível chegou agora
        elif pid == rrf.P_PARTY_HP:
            r = rrf.parse_party_hp(d)
            if r is not None:
                self.party.add(r[0])
                self.on_hp(t, r[0], r[1], r[2])
                if r[0] != self.me:
                    self.see_party(t, r[0])
        elif pid == rrf.P_RESURRECT:
            aid = rrf.parse_resurrect(d)
            if aid is not None:
                self.res_log.append((t, aid))
                self.version += 1
        elif pid in (rrf.P_WEAR, rrf.P_TAKEOFF):
            r = rrf.parse_wear(pid, d)
            if r is not None and r[3]:
                self.on_wear(t, *r[:3])
        elif pid in rrf.INV_PACKETS:
            self._inv, done = rrf.inv_items(self._inv, pid, d)
            if done is not None:
                self.on_items(t, done)
        elif pid == rrf.P_ITEM_ADD:
            it = rrf.parse_item_add(d)
            if it is not None:
                self.bag[it.slot] = it
                r = rrf.parse_pickup(d)
                if r is not None:
                    self.add_pickup(t, r[0], r[1])
        elif pid in rrf.SKILL_USE_PACKETS:
            r = rrf.parse_skill_use(pid, d)
            if r is not None and self.fresh(("u",) + r, t):
                src = self.actor(r[0], t)
                self.uses.append((t, src, r[0], self.alias.get(r[1], r[1]), r[2]))
                if src == self.me:
                    self.note_act(t, r[2])
                self.version += 1
                if r[0] == self.me and r[2] in production.CRAFT_SKILLS:
                    self.prod.use(t, r[2], rrf.skill_use_level(pid, d))
                if r[0] == self.me and r[2] in SUMMON_SKILLS:
                    self.summon_used(t, r[2], rrf.skill_use_level(pid, d))
                if r[2] == SELF_DESTRUCT and not self.is_friendly(r[0]):
                    self.booms.append((t, r[0], self.mob_xy(r[0])))
                if r[2] in PROP_SKILLS and self.boss_like(r[0]):
                    self.boss_change(t, r[0], element=PROP_SKILLS[r[2]])
                elif r[2] == HATE_SKILL:
                    self.hate_uses.append((t, r[0], self.alias.get(r[1], r[1]), rrf.skill_use_level(pid, d)))
                elif r[2] in DEF_BREAK_SKILLS and r[0] == r[1] and self.boss_like(r[0]):
                    e = self.entities.get(r[0])
                    if e is not None and e.job in DEF_BREAK_BOSSES:
                        self.mech(t, r[0], "def_break")
                elif r[2] == DAMAGE_HEAL and r[0] == r[1] and self.boss_like(r[0]):
                    self.mech(t, r[0], DAMAGE_HEAL_MECH.get(rrf.skill_use_level(pid, d), "heal_phys"))
                elif r[2] == HEAL_SKILL:
                    dst = self.alias.get(r[1], r[1])
                    e = self.entities.get(dst)
                    amount = rrf.skill_use_level(pid, d)
                    if amount > 0 and e is not None and e.kind == "mob" and not self.is_friendly(dst):
                        self.mob_heals.append((t, dst, amount))
        elif pid in rrf.CAST_PACKETS:
            r = rrf.parse_cast(d)
            if r is not None and self.fresh(("c",) + r[:3], t):
                src = self.actor(r[0], t)
                self.casts.append((t, src, r[0], self.alias.get(r[1], r[1]), r[2], r[3]))
                if src == self.me:
                    self.note_act(t, r[2])
                self.version += 1
        elif pid == 0x010F:
            self.skill_aegis.update(skill_list_names(d))
        elif pid == rrf.P_COOLDOWN:
            r = rrf.parse_cooldown(d)
            if r is not None:
                self.cooldowns.append((t, r[0], r[1]))
        elif pid == rrf.P_ITEM_USE:
            r = rrf.parse_item_use(d)
            if r is not None and r[3]:
                self.item_uses.append((t, r[0], r[1]))
                if r[0] == self.me:
                    self.item_left.append((t, r[1], r[2]))
                    self.prod.used(struct.unpack_from("<H", d, 2)[0] - 2, r[1], r[2])
        elif pid == rrf.P_CAST_STOP:
            if len(d) >= 6:
                self.cast_stops.append((t, struct.unpack_from("<I", d, 2)[0]))
        elif pid == rrf.P_SKILL_FAIL:
            r = rrf.parse_skill_fail(d)
            if r is not None:
                self.skill_fails.append((t, r[0], r[1]))
        elif pid == rrf.P_STATS:
            for name, value in (rrf.parse_stats(d) or {}).items():
                self.on_stat(t, name, value)
        elif pid == rrf.P_STAT_PAIR:
            r = rrf.parse_stat_pair(d)
            if r is not None:
                self.on_stat(t, r[0], r[1])
                log = self.stat_bonus.setdefault(r[0], [])
                if not log or log[-1][1] != r[2]:
                    log.append((t, r[2]))
        elif pid in rrf.NET_PACKETS:
            self.on_net(t, pid, d)

    def on_net(self, t, pid, d):
        """Os pacotes que só a rede traz (rrf.NET_PACKETS): nunca aparecem num replay gravado pelo jogo."""
        if pid == rrf.P_EXP_GAIN:
            r = rrf.parse_exp_gain(d)
            if r is not None and r[0] == self.me:
                self.net = True
                kill = None
                if r[2] == rrf.EXP_BASE:
                    died = self._died
                    while died and t - died[0][0] > KILL_XP_MS:
                        died.popleft()
                    if died:
                        kill = died.popleft()
                self.xp_gains.append((t, r[1], r[2], r[3], kill))
                self.version += 1
        elif pid == rrf.P_EXP_TOTAL:
            r = rrf.parse_exp_total(d)
            if r is None:
                return
            self.net = True
            if r[0] == rrf.EXP_BASE:
                if not self.xp_marks and not self.level_ups:
                    # a XP do começo da sessão é o primeiro total menos o que se ganhou até ele (o cabeçalho das
                    # capturas até a 2.3.0 ficava com a da última troca de mapa)
                    start = r[1] - sum(g[1] for g in self.xp_gains if g[2] == rrf.EXP_BASE)
                    if start >= 0:
                        self.session.base_exp = start
                self.xp_marks.append((t, r[1]))
            elif r[0] == rrf.EXP_NEXT_BASE:
                if not self.xp_needs and not self.level_ups and r[1] > 0:
                    self.session.next_exp = r[1]          # idem: a XP do nível do começo
                    head = self.session.base_level
                    if head and r[1] != 999999999:
                        # ...e ela diz o nível do começo pela tabela da classe: menor que o do cabeçalho = captura
                        # até a 2.3.0 (a cópia sem o diário, que não dizia isso), com o mapa do começo ainda por achar
                        try:
                            import xp
                            lv = xp.level_of_need(r[1], self.session.job or None)
                        except Exception:  # noqa: BLE001 - sem a tabela, fica o que o cabeçalho diz
                            lv = None
                        if lv and lv < head:
                            self.session.base_level = lv
                            if not self.net_old:
                                self.net_old = True
                                self.net_head_late = self.map_moves == 0
                if not self.xp_needs or self.xp_needs[-1][1] != r[1]:
                    self.xp_needs.append((t, r[1]))
                if not self.session.base_level and not self.level_ups:
                    # sessão pega no meio do jogo, sem grupo: o servidor não manda o nível, mas manda a XP do nível
                    # inteiro, e cada nível tem a sua (xp.level_of_need)
                    try:
                        import xp
                        self.adopt_identity(t, level=xp.level_of_need(r[1], self.session.job or None))
                    except Exception:  # noqa: BLE001 - sem a tabela, o nível fica para quando o jogo disser
                        pass
            elif r[0] == rrf.EXP_JOB:
                self.job_marks_xp.append((t, r[1]))
            self.version += 1
        elif pid == rrf.P_PARTY_DEAD:
            r = rrf.parse_party_dead(d)
            if r is not None:
                self.party_dead.append((t, r[0], r[1]))
                self.version += 1
        elif pid == rrf.P_PARTY_INFO:
            r = rrf.parse_party_info(d)
            if r is not None and r[0]:
                self.on_party_member(t, dict(self.party_info.get(r[0]) or dict(aid=r[0], map="", online=True),
                                             aid=r[0], job=r[1], level=r[2]))
        elif pid == rrf.P_NAME_NPC:
            r = rrf.parse_name_npc(d)
            if r is not None and r[2]:
                self.mob_titles[r[0]] = r[2]
        elif pid == rrf.P_SKILL_SCALE:
            r = rrf.parse_skill_scale(d)
            if r is not None:
                self.skill_scales.append((t,) + r)
        elif pid == rrf.P_RATES:
            r = rrf.parse_rates(d)
            if r is not None:
                self.net = True
                self.server_rates.append((t,) + r)
                self.version += 1
        elif pid == rrf.P_EFST_ENTER and self.net:
            # os efeitos de quem joga, reenviados a cada mapa carregado: numa sessão pega no meio do jogo é assim
            # que os buffs que já estavam ligados aparecem (o replay do jogo traz isso no cabeçalho)
            r = rrf.parse_efst_enter(d)
            if r is not None and r[0] == self.me:
                if self.net_buffs_at is None:
                    self.net_buffs_at = t
                cur = self.status_on.get((r[0], r[1]))
                if cur is None:
                    self.on_status(t, r[0], r[1], True, r[2], r[3], r[4])
                elif r[4] and not self.status_val.get((r[0], r[1], cur[0])):
                    # já ligado pelo cabeçalho, que não traz o valor (o % do manual, do VIP...): o pacote traz
                    self.status_val[(r[0], r[1], cur[0])] = r[4]
                    self.version += 1

    def on_job(self, t, job):
        """O visual de base de quem grava mudou. Só vale como troca de classe quando a classe nova vai mais longe na
        tabela de níveis (a 3ª classe ao chegar ao 99, a 4ª ao chegar ao 200): montar no Peco, no dragão ou no
        Madogear também muda o visual de base, e a classe continua a mesma."""
        try:
            import xp
            was, now = xp.max_level(self.session.job), xp.max_level(job)
        except Exception:  # noqa: BLE001 - sem a tabela, a classe fica como estava
            return
        if was and now and now > was:
            self.job_log.append((t, self.session.job, job))
            self.session.job = job
            self.session.look["job"] = job
            self._ent_rev += 1
            self.version += 1

    def adopt_identity(self, t, name=None, job=None, level=None, where=None, gid=None):
        """Numa sessão da captura de rede pega no meio do jogo, o cabeçalho pode vir sem nome, classe, nível ou
        mapa: o jogo não repete isso à toa. O que chegar depois (o próprio personagem na lista do grupo, a cada mapa
        carregado) preenche o que falta; o que o cabeçalho já tinha não muda."""
        s = self.session
        got = False
        if name and not s.player:
            s.player = name
            got = True
        if job and not s.job:
            s.job = job
            s.look["job"] = job
            got = True
        if level and not s.base_level:
            s.base_level = level
            got = True
        if gid and not s.gid:
            s.gid = gid
            got = True
        if where and not self.map:
            self.map = where                              # já estava nele: não é uma troca de mapa
            if self.map_log and not self.map_log[0][1]:
                self.map_log[0] = (0, where)
            got = True
        if got:
            self.identity_at = t
            self._ent_rev += 1
            self.version += 1

    def on_stat(self, t, name, value):
        """Um atributo de quem grava mudou (ou chegou pela primeira vez)."""
        log = self.stat_log.setdefault(name, [])
        if not log or log[-1][1] != value:
            log.append((t, value))

    def stat_at(self, name, t, log=None):
        """O atributo no instante t (None se o replay ainda não o tinha dito)."""
        log = self.stat_log.get(name) if log is None else log
        if not log:
            return None
        i = bisect.bisect_right(log, (t, float("inf"))) - 1
        return log[i][1] if i >= 0 else None

    def stat_span(self, name, t0, t1):
        """(média no tempo, menor, maior) do atributo entre t0 e t1; None sem valor conhecido no trecho."""
        log = self.stat_log.get(name)
        if not log or t1 <= t0:
            return None
        i = max(0, bisect.bisect_right(log, (t0, float("inf"))) - 1)
        total = 0.0
        seen = 0
        lo = hi = None
        while i < len(log) and log[i][0] < t1:
            start = max(t0, log[i][0])
            end = min(t1, log[i + 1][0]) if i + 1 < len(log) else t1
            if end > start:
                v = log[i][1]
                total += v * (end - start)
                seen += end - start
                lo = v if lo is None else min(lo, v)
                hi = v if hi is None else max(hi, v)
            i += 1
        return (total / seen, lo, hi) if seen else None

    # --- buffs, HP, equipamento -----------------------------------------

    def start_statuses(self, items):
        """Buffs que já estavam no personagem no início da gravação."""
        for efst, total, left in items:
            self.on_status(0, self.me, efst, True, total, left)

    def boss_like(self, aid):
        """Chefe de verdade: marca de MVP, chefe em fases ou vida de chefe na tabela (os avisos de troca de
        propriedade e de tamanho são só para eles). As patrulhas da Destruição da Aeronave têm 1-2M de HP e trocam
        de propriedade o tempo todo; não contam."""
        aid = self.alias.get(aid, aid)
        e = self.entities.get(aid)
        if e is None or e.kind != "mob" or self.is_friendly(aid) or DUMMY_MIN <= e.job <= DUMMY_MAX:
            return False
        if e.boss == 0 and e.job not in PHASED_BOSSES:      # o servidor diz que é um monstro comum
            return False
        m = MONSTERS.get(str(e.job)) or {}
        return e.boss == 2 or e.job in PHASED_BOSSES or (m.get("hp") or 0) >= BOSS_ALERT_HP

    def boss_change(self, t, aid, element=None, immune=None, size=None, prev_size=None, form=None):
        """Avisa que o chefe mudou: virou outra propriedade, ficou imune a uma ou trocou de tamanho."""
        import analysis     # evita import circular
        name = self.name_of(aid)
        if immune:
            text = _("%s: imune a %s") % (name, analysis.element_name(immune))
        elif element:
            text = _("%s virou %s") % (name, analysis.element_name(element))
        else:
            text = (_("%s ficou pequeno") if size == "S" else _("%s ficou grande") if size == "L"
                    else _("%s ficou médio")) % name
        self.alert(t, "boss", text)
        self.boss_alerts[self.alert_seq] = dict(t=t, aid=aid, element=element, immune=immune, size=size,
                                                prev_size=prev_size, form=form)

    # --- áreas no chão ------------------------------------------------------

    def area_unit(self, t, uid, src, x, y, kind, radius, level):
        """Uma célula de área de suporte apareceu. As de um lançamento chegam juntas; a mesma célula volta a
        aparecer (mesmo id) quando quem grava se afasta e retorna."""
        skill = AREA_SKILLS[kind]
        old = self._area_units.get(uid)
        area = None
        if old is not None and old[0]["src"] == src and old[0]["skill"] == skill and old[1][2:4] == [x, y]:
            if old[1][1] is None:
                if level and not old[0]["level"]:
                    old[0]["level"] = level      # a do começo da gravação não dizia o nível
                return                            # ainda no chão: o servidor só repetiu o pacote
            if old[1][1] == self._area_cut and t - old[1][1] <= AREA_BACK_MS:
                old[1][1] = None                  # só sumiu da tela num teleporte e voltou logo: seguiu no chão
                self.version += 1
                return
            area = old[0]
        if area is None:
            for a in reversed(self.areas[-8:]):
                if a["src"] == src and a["skill"] == skill and a["level"] == level and t - a["seen"] <= AREA_JOIN_MS:
                    area = a
                    break
        if area is None:
            area = dict(t=t, seen=t, src=src, skill=skill, level=level, units=[])
            self.areas.append(area)
        unit = [t, None, x, y, radius]
        area["units"].append(unit)
        area["seen"] = t
        self._area_units[uid] = (area, unit)
        self.version += 1

    def close_areas(self, t):
        """Trocou de mapa ou teleportou: o que estava no chão saiu da tela (o jogo não avisa o fim de cada célula).
        Se a mesma célula reaparecer logo depois, area_unit a reabre."""
        for _area, unit in self._area_units.values():
            if unit[1] is None:
                unit[1] = t
        self._area_cut = t

    def area_spans(self, area):
        """[(início, fim)] em que a área tinha alguma célula no chão."""
        out = []
        for s, e, _x, _y, _r in sorted((u[0], u[1] if u[1] is not None else self.now, 0, 0, 0) for u in area["units"]):
            if out and s <= out[-1][1]:
                out[-1][1] = max(out[-1][1], e)
            else:
                out.append([s, e])
        return [(s, e) for s, e in out if e > s]

    def in_area(self, area, pos, t):
        """`pos` (x, y) estava em cima da área no instante t?"""
        if pos is None:
            return False
        for s, e, x, y, r in area["units"]:
            if s <= t and (e is None or t < e) and abs(pos[0] - x) <= r and abs(pos[1] - y) <= r:
                return True
        return False

    def areas_of(self, skill, t0, t1):
        """Áreas de `skill` que estiveram no chão em algum momento entre t0 e t1."""
        out = []
        for a in self.areas:
            if a["skill"] == skill and a["t"] <= t1:
                if any(u[1] is None or u[1] >= t0 for u in a["units"]):
                    out.append(a)
        return out

    def inside_spans(self, areas, aid, t0, t1, step=200):
        """[(início, fim)] entre t0 e t1 em que `aid` estava em cima de alguma das áreas (pela posição)."""
        out = []
        for a in areas:
            for s, e in self.area_spans(a):
                s, e = max(s, t0), min(e, t1)
                t, since = s, None
                while t < e:
                    if self.in_area(a, self.pos_at(aid, t), t):
                        since = t if since is None else since
                    elif since is not None:
                        out.append((since, t))
                        since = None
                    t += step
                if since is not None:
                    out.append((since, e))
        return out

    def see(self, aid, t, on):
        log = self.sight[aid]
        if not log or log[-1][1] != on:
            log.append((t, on))

    def in_sight(self, aid, t):
        """O chefe `aid` estava na tela em t? None se ele nunca apareceu."""
        on = None
        for when, value in self.sight.get(aid, ()):
            if when > t:
                break
            on = value
        return on

    def mob_xy(self, aid):
        """Última posição conhecida de um monstro à vista (destino do último passo), ou None."""
        hit = self._last_xy.get(aid)
        if hit is None:
            return None
        if hit[0] is None:
            return hit[1]
        mv = rrf.spawn_move(*hit)
        return mv[1] if mv is not None else None

    def on_room(self, t, kind, on):
        """Anúncio da sala do Aquila: a sobrecarga começou (éter amarelo acabou) ou terminou, ou a defesa do núcleo
        caiu. Chega a qualquer distância, ao contrário da troca de forma do chefe e das skills dele."""
        if kind == "defbreak":
            if not self.def_breaks or t - self.def_breaks[-1] > DEF_BREAK_SAME_MS:
                self.def_breaks.append(t)
                self.version += 1
            return
        if kind != "overload":
            return
        last = self.overloads[-1] if self.overloads else None
        if on and (last is None or last[1] is not None):
            self.overloads.append([t, None])
            self.version += 1
        elif not on and last is not None and last[1] is None:
            last[1] = t
            self.version += 1
        elif not on and last is None:
            # a gravação começou com a sobrecarga já ligada: ela vale desde o começo
            self.overloads.append([0, t])
            self.version += 1

    def overload_at(self, t):
        """Há quantos ms a sobrecarga durava em t; None fora dela."""
        for start, end in reversed(self.overloads):
            if start <= t:
                return (t - start) if end is None or t <= end else None
        return None

    def maxpain_reflect(self, t, aid):
        """Chegou um reflexo da Dor Máxima sem o status no chefe (ele usou fora da tela ou teleportado, e o jogo
        não reenvia o status quando ele volta): avisa agora, uma vez por uso."""
        if not self.boss_like(aid) or self.status_on.get((aid, MAX_PAIN_EFST)):
            return
        if t - self._maxpain_guess.get(aid, -10 ** 9) <= MAXPAIN_GUESS_MS:
            return
        self._maxpain_guess[aid] = t
        self.mech(t, aid, "maxpain_on")

    def mech(self, t, aid, kind, **extra):
        """Mecânica do chefe que vira aviso no widget: Dor Máxima ligou/acabou, modo defesa (Aquila), defesa caiu,
        Aliviar muito alto (as Almas do Betelgeuse), dano que vira cura (o Atroce)."""
        key = (self.alias.get(aid, aid), kind)
        if t - self._mech_seen.get(key, -10 ** 9) < (RELIEF_REPEAT_MS if kind == "relief" else MECH_REPEAT_MS):
            return
        self._mech_seen[key] = t
        if kind == "relief":
            text = _("%s: Aliviar muito alto, %d almas ativas") % (self.name_of(aid), extra.get("souls", 0))
        else:
            text = {"maxpain_on": _("%s: Dor Máxima ativa, segure os golpes grandes"),
                    "maxpain_off": _("%s: Dor Máxima acabou"),
                    "defense": _("%s: modo defesa, o dano quase não entra"),
                    "def_break": _("%s: a defesa caiu, 5 s de dano total"),
                    "heal_phys": _("%s: dano físico vira cura por 30 s"),
                    "heal_magic": _("%s: dano mágico vira cura por 30 s"),
                    "heal_misc": _("%s: dano especial vira cura por 30 s")}[kind] % self.name_of(aid)
        self.alert(t, "boss", text)
        self.boss_alerts[self.alert_seq] = dict(extra, t=t, aid=aid, mech=kind, element=None, immune=None,
                                                size=None, prev_size=None, form=None)

    def on_relieve(self, t, aid, val):
        """Alívio (redução de dano do chefe) ligou com `val`%. No Aquila, 99% é o modo defesa. Nos outros chefes ele
        sobe 10% por Alma viva a partir do valor com que o chefe aparece: avisa quando passa de 90%, com o número
        de Almas (nível de agora − nível do começo; em 99% podem ser mais)."""
        e = self.entities.get(aid)
        if aid not in self._relieve_base:
            # o Alívio do começo chega junto com o nascimento: chefe que nasceu à vista sem ele veio com Aliviar 0
            # (Defesa selada) e este já é de uma Alma. Se ele só entrou na visão, o primeiro visto vale como começo.
            born = self._born.get(aid)
            self._relieve_base[aid] = 0 if born is not None and t - born > RELIEVE_BIRTH_MS else val
        base = self._relieve_base[aid]
        last, self._relieve_last[aid] = self._relieve_last.get(aid, 0), val
        if t - self._relieve_off.get(aid, t) > 1000:
            last = 0                              # ficou um tempo sem Alívio (defesa caída): começa de novo
        if e is not None and e.job in DEF_BREAK_BOSSES:
            if val >= DEFENSE_PCT > last:
                self.mech(t, aid, "defense")
        elif val >= RELIEF_HIGH > last:
            level = 10 if val >= DEFENSE_PCT else val // 10
            self.mech(t, aid, "relief", pct=val, souls=max(0, level - base // 10), more=val >= DEFENSE_PCT)

    def _blend_popped(self, t):
        """A marca do Arranjo Musical está num alvo agora (ela só sai depois dos pacotes da explosão) ou acabou de
        sair?"""
        return (any(k[1] == BLEND_EFST for k in self.status_on)
                or any(0 <= t - off <= BLEND_POP_MS for off in self._blend_off.values()))

    def on_status(self, t, aid, efst, on, total=0, left=0, val1=0, val2=0):
        if efst == BLEND_EFST and not on:
            self._blend_off[aid] = t
        if on and efst in IMMUNE_EFST and self.boss_like(aid) and not self.status_on.get((aid, efst)):
            self.boss_change(t, aid, immune=IMMUNE_EFST[efst])
        if efst in (MAX_PAIN_EFST, RELIEVE_EFST) and self.boss_like(aid):
            cur = self.status_on.get((aid, efst))
            if efst == MAX_PAIN_EFST:
                # um reflexo pode ter avisado antes (o chefe usou fora da tela): não repete o "ativa" e fecha no fim
                guessed = t - self._maxpain_guess.get(aid, -10 ** 9) <= MAXPAIN_GUESS_MS
                if bool(on) != (bool(cur) or guessed):
                    self.mech(t, aid, "maxpain_on" if on else "maxpain_off")
                if not on:
                    self._maxpain_guess.pop(aid, None)
            elif efst == RELIEVE_EFST and on and val1:
                self.on_relieve(t, aid, val1)
            elif efst == RELIEVE_EFST and not on:
                self._relieve_off[aid] = t
        if efst == MIRACLE_EFST and aid == self.me:
            if on and max(total or 0, left or 0) >= MIRACLE_MIN_MS:
                self.on_miracle(t, left or total)
            elif not on:
                self.miracle_off(t)
        if efst == POSTDELAY_EFST and aid == self.me and on and total:
            # com mais de 100% de redução o servidor manda o tempo negativo (-90 ms na pós de 3 s do Ressuscitar com
            # 103%, 2026-11-26): não há pós-conjuração. Lido sem sinal virava 4.294.967.206 ms e segurava tudo
            self.post_delays.append((t, rrf._s32(total), max(0, rrf._s32(left or total))))
        if efst == TRANSFORM_EFST and on and val1 in TRANSFORM_MS and (not (left or total) or (left or total) in NO_TIMER_MS):
            total = left = TRANSFORM_MS[val1]        # a do Grand Pere vem sem tempo: vale o medido (contador e fim)
        key = (aid, efst)
        first = key not in self.status_first
        if first:
            self.status_first[key] = (t, bool(on))
        cur = self.status_on.get(key)
        due = self.status_due.get(key)
        if cur is not None and due is not None and t > due + STATUS_GRACE_MS:
            # passou do tempo sem o "acabou": acabou na hora (o que chegou agora é outro, ou o fim atrasado)
            del self.status_on[key]
            self.status_due.pop(key, None)
            self.status_log.append((aid, efst, cur[0], max(cur[0], due)))
            cur = None
            if not on:
                return
        ring = val2 if efst == RING_EFST and val2 in RING_EFFECTS else None
        if on and ring and cur is not None and self.ring_val.get((aid, cur[0]), ring) != ring:
            # outro sorteio sem o "acabou" do anterior: o bônus de antes acaba aqui e começa o novo
            del self.status_on[key]
            self.status_due.pop(key, None)
            self.status_log.append((aid, efst, cur[0], t))
            cur = None
        if on:
            self._died_with.pop(key, None)
            self.status_seen[key] = t
            if aid == self.me and efst in self._end_pending and t - self._end_pending[efst] <= BUFF_BACK_MS:
                del self._end_pending[efst]          # voltou na hora: não acabou (o aviso não sai)
            if ring:
                self.ring_val.setdefault((aid, cur[0] if cur is not None else t), ring)
            dur = left or total
            if dur and dur not in NO_TIMER_MS:
                self.status_due[key] = t + dur
            elif cur is None:
                self.status_due.pop(key, None)
            if total and total > self.status_total.get(efst, 0):
                self.status_total[efst] = total
            if total and aid == self.me:
                self.status_full[(efst, cur[0] if cur is not None else t)] = total
            if cur is None:
                self.status_on[key] = [t, total, left]
                self.status_val[(aid, efst, t)] = val1
                self.status_len[(aid, efst, t)] = left or total     # quanto o status ia durar a partir de t
            else:
                cur[1], cur[2] = total or cur[1], left or cur[2]     # renovou
                if val1:
                    self.status_val[(aid, efst, cur[0])] = val1
            return
        if cur is None:
            start = self._died_with.pop(key, None)
            if start is not None:
                # a morte já tinha encerrado: este é o fim de verdade (o manual venceu depois da morte)
                self.status_after[(aid, efst, start)] = t
                return
            # acabou sem o início ter aparecido: o jogador já estava com ele quando a gravação começou
            # (só os seus buffs vêm prontos no início; os dos outros só aparecem quando acabam). Em vários buffs o
            # "começou" de outro jogador nunca chega, só o fim (o Despertar do Balaio de Gato): cada fim é um efeito
            # que durou no máximo o tempo que o jogo mandou para ele nesta gravação
            e = self.entities.get(aid)
            if t > 0 and (aid == self.me or (e is not None and e.kind == "pc")):
                if first:
                    self.status_log.append((aid, efst, self._unseen_start(aid, efst, t), t))
                elif key not in self.status_seen and self.status_total.get(efst):
                    self.status_log.append((aid, efst, self._unseen_start(aid, efst, t), t))
            return
        del self.status_on[key]
        self.status_due.pop(key, None)
        self.status_log.append((aid, efst, cur[0], t))
        if aid == self.me and self.active() and status_alert(efst, cur[1]) and t - cur[0] >= 2000:
            # um buff importante acabou no meio da luta: o aviso sai se ele não voltar logo (o Anel dos Nibelungos
            # sorteado de novo manda o "acabou" e o "começou" no mesmo instante, e o rodapé dizia "acabou" a cada Anel)
            self._end_pending[efst] = t

    def _flush_ends(self, now):
        """Os buffs importantes que acabaram e não voltaram em BUFF_BACK_MS viram o aviso "acabou" (no instante em
        que acabaram)."""
        for efst, t in list(self._end_pending.items()):
            if now - t > BUFF_BACK_MS:
                del self._end_pending[efst]
                if t - self._alerted.get(efst, -10 ** 9) > 10000:
                    self._alerted[efst] = t
                    self.alert(t, "buff", _("%s acabou") % status_name(efst))

    def _unseen_start(self, aid, efst, t):
        """Começo de um status que só apareceu ao acabar, em t. Sem saber a duração: o começo da gravação (ele já estava
        ativo). Com a maior duração que o jogo mandou para esse efeito nesta gravação (de quem grava ou de outro), ele
        não pode ter começado antes de t menos ela; o uso da skill que o põe, por ele ou nele, visto nesse intervalo,
        diz quando começou (no RagnarokReplay_0222 o Despertar de 12 s do Mestre Celestial aparecia de 0:00 a 7:54)."""
        longest = self.status_total.get(efst)
        if not longest or longest >= t:
            return 0
        lo = t - longest - STATUS_GRACE_MS
        skills = set((EFST.get(str(efst)) or {}).get("s") or ())
        used = [u[0] for u in self.uses if lo <= u[0] <= t and u[4] in skills and aid in (u[1], u[2], u[3])]
        return max(used) if used else t - longest

    def lasting(self, efst, sts=None):
        """[(início, fim)] de um status de quem grava que não acaba com a morte (VIP, manuais, Milagre...):
        vale pela duração que o jogo mandou, não até a morte (o medidor encerra tudo quando alguém morre).
        `sts`: os status de quem grava, se quem chama já os tem à mão."""
        out = []
        for a, ef, st, e in (self.statuses(self.me) if sts is None else sts):
            if ef != efst:
                continue
            out.append((st, self.lasting_end(a, ef, st, e)))
        merged = []
        for st, e in sorted(out):
            if merged and st <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e))
            else:
                merged.append((st, e))
        return merged

    def lasting_end(self, aid, efst, st, e):
        """Fim de um status que não acaba com a morte: o "acabou" que o jogo mandou depois da morte, senão a
        duração que ele mandou (contada do início), senão agora."""
        after = self.status_after.get((aid, efst, st))
        if after is not None:
            return min(self.now, after)
        ln = self.status_len.get((aid, efst, st))
        return min(self.now, max(e, st + ln)) if ln else self.now

    def on_miracle(self, t, left):
        """Milagre ligou. Um novo proc no meio do efeito volta a contar 1 hora (e confirma que ele estava ativo).
        O jogo não reenvia o buff depois de morrer ou trocar de mapa: aí ele segue valendo, "a confirmar" (veja
        on_map e miracle_uncertain), até o jogo mandar o "acabou" (miracle_off) ou passar 1 hora do último proc."""
        cur = self._miracle
        if cur is not None and t < cur[1]:
            renewed = t - cur[2] > MIRACLE_SAME_PROC_MS
            cur[1], cur[2], cur[3] = t + left, t, None
            if renewed and t > 0:
                self.alert(t, "miracle", _("★ MILAGRE de novo! Mais 1 hora de alvos estelares"))
            return
        self._miracle = [t, t + left, t, None]
        self.miracles.append(self._miracle)
        self.miracle_starts.add(t)
        if t > 0:
            self.alert(t, "miracle", _("★ MILAGRE! Todos os monstros viraram alvos estelares por 1 hora"))
        self.version += 1

    def on_map(self, t, name):
        """Trocou de mapa (teleporte no mesmo mapa não conta). Nem toda troca tira o Milagre (ex.: da Torre do
        Relógio para Al de Baran ele fica) e o jogo não reenvia o buff: ele segue valendo, a confirmar."""
        if name.lower() != (self.map or "").lower():
            self.miracle_doubt(t)

    def miracle_doubt(self, t):
        cur = self._miracle
        if cur is not None and t < cur[1] and cur[3] is None:
            cur[3] = t
            self.version += 1

    def miracle_off(self, t):
        """O jogo avisou que o Milagre acabou."""
        cur = self._miracle
        if cur is not None and t < cur[1]:
            cur[1] = t
            self._miracle = None
            self.version += 1

    def miracle_uncertain(self):
        """Desde quando (ms) o Milagre ativo está "a confirmar" (depois de morrer ou trocar de mapa), ou None."""
        cur = self._miracle
        return cur[3] if cur is not None and self.now < cur[1] else None

    def miracle_windows(self):
        """[(início, fim)] em que o Milagre esteve ativo em quem grava."""
        return [(m[0], min(m[1], self.now)) for m in self.miracles if m[0] <= self.now]

    def miracle_left(self):
        """ms que faltam do Milagre ativo agora (None se não está ativo)."""
        cur = self._miracle
        if cur is None or self.now >= cur[1]:
            return None
        return cur[1] - self.now

    def end_statuses(self, aid, t):
        for key in [k for k in self.status_on if k[0] == aid]:
            start = self.status_on.pop(key)[0]
            self.status_due.pop(key, None)
            self.status_log.append((aid, key[1], start, max(start, t)))
            self._died_with[key] = start

    def in_party(self, aid):
        return aid == self.me or aid in self.party

    # --- quem esteve à vista (a aba Dano lista também os presentes sem dano) ---

    def pc_in(self, aid, t):
        """Um jogador apareceu na tela. O andar repete o pacote a cada passo: só abre um trecho novo se ele não
        estava à vista."""
        spans = self.pc_spans.get(aid)
        if spans is None:
            self.pc_spans[aid] = [[t, None, None]]
        elif spans[-1][1] is not None:
            spans.append([t, None, None])
            if len(spans) > PC_SPANS_MAX:
                del spans[:len(spans) - PC_SPANS_MAX]

    def pc_out(self, aid, t, how=None):
        """O jogador saiu da tela; `how`: o tipo do aviso do jogo (0 andou para longe, 1 morreu, 2 saiu do jogo,
        3 teleportou)."""
        spans = self.pc_spans.get(aid)
        if spans and spans[-1][1] is None:
            spans[-1][1] = max(t, spans[-1][0])
            spans[-1][2] = how

    def pc_out_all(self, t):
        """Quem grava trocou de mapa ou teleportou: ninguém da tela de antes continua à vista."""
        for spans in self.pc_spans.values():
            if spans[-1][1] is None:
                spans[-1][1] = max(t, spans[-1][0])

    def present(self, lo, hi):
        """Os jogadores que estiveram à vista em algum momento depois de `lo` e até `hi` (ms), fora quem grava. Quem
        saiu da tela exatamente em `lo` (a troca de mapa) não conta."""
        out = []
        for aid, spans in self.pc_spans.items():
            for a, b, _how in reversed(spans):
                if a > hi:
                    continue
                if b is None or b > lo:
                    out.append(aid)
                break                          # os trechos de antes acabaram mais cedo ainda
        return out

    def statuses(self, aid=None):
        """Intervalos (aid, efst, início, fim); os ainda ativos terminam em `now`."""
        out = [s for s in self.status_log if aid is None or s[0] == aid]
        out += [(a, e, v[0], self.active_end((a, e), v[0])) for (a, e), v in self.status_on.items()
                if aid is None or a == aid]
        return out

    def active_end(self, key, start):
        """Até quando um status ativo vale: agora; ou, passado STATUS_GRACE_MS do fim pelo tempo que o jogo mandou sem
        o "acabou" chegar, aquele fim."""
        due = self.status_due.get(key)
        if due is not None and self.now > due + STATUS_GRACE_MS:
            return max(start, due)
        return self.now

    def status_label(self, aid, efst, start):
        """O nome de um trecho de status: o da transformação pelo monstro dela (Grand Pere), os outros pelo status."""
        if efst == TRANSFORM_EFST:
            return transform_name(self.status_val.get((aid, efst, start)))
        return status_name(efst)

    def transform_spans(self, aid=None):
        """{jogador: [(início, fim, monstro)]} das transformações de carta ou item (Grand Pere), em ordem."""
        out = collections.defaultdict(list)
        for a, ef, s, e in self.statuses(aid):
            if ef == TRANSFORM_EFST:
                out[a].append((s, e, self.status_val.get((a, ef, s)) or 0))
        for spans in out.values():
            spans.sort()
        return dict(out)

    def status_active(self, key):
        """Se o status (aid, efst) está ativo agora (ligado e, se o jogo mandou o tempo, ainda dentro dele)."""
        return key in self.status_on and self.active_end(key, 0) >= self.now

    def on_party_member(self, t, m):
        """Um membro do grupo (lista do grupo ou atualização dele): classe, nível, mapa e se está online."""
        aid = m["aid"]
        if not aid:
            return
        old = self.party_info.get(aid) or {}
        self.party_info[aid] = dict(old, **{k: v for k, v in m.items() if k != "party"})
        if m.get("party"):
            self.party_name = m["party"]
        if aid != self.me:
            self.party.add(aid)
        elif not (self.session.player and self.session.job and self.session.base_level and self.map
                  and self.session.gid):
            self.adopt_identity(t, m.get("name"), m.get("job"), m.get("level"),
                                m.get("map") if m.get("online") else None, m.get("gid"))
        where = m["map"] if m.get("online") else ""
        log = self.party_maps[aid]
        if not log or log[-1][1] != where:
            log.append((t, where))
        self.version += 1

    def share_at(self, t):
        """Divisão de EXP do grupo em t: 1 = igual entre os do mapa, 0 = cada um com a sua, None = não se sabe. O
        cabeçalho traz a do começo da gravação (Session.party_exp); depois o jogo manda quando muda e ao entrar num
        servidor de mapa. Sem o cabeçalho, o primeiro valor vale desde o começo da gravação."""
        return _setting_at(self.exp_share, t)

    def note_tick(self, t, tick):
        """Guarda o atraso de chegada de um golpe de quem grava (o relógio do servidor dá a volta em 49 dias)."""
        if not tick:
            return                                        # 0 = sem relógio (o servidor nunca manda 0)
        diff = (t - tick) & 0xFFFFFFFF
        if self._tick0 is None:
            self._tick0 = diff
        rel = ((diff - self._tick0 + 0x80000000) & 0xFFFFFFFF) - 0x80000000
        if -10 ** 9 < rel < 10 ** 9:
            self.tick_t.append(t)
            self.tick_late.append(rel)

    def item_share_at(self, t):
        """Itens do grupo em t: 1 = o que um pega é dividido no grupo (quem é do grupo de quem tem a vez também
        pega na vez dele), 0 = cada um fica com o que pega, None = não se sabe."""
        return _setting_at(self.item_share, t)

    def devotion_links(self, t0=0, t1=None):
        """{Guardião Real: {protegido: [(início, fim)]}} do Sacrifício entre t0 e t1. Cada pacote traz a lista
        inteira; o vínculo acaba quando some da lista, quando o Guardião ou o protegido morre ou na troca de mapa."""
        t1 = self.now if t1 is None else t1
        deaths = collections.defaultdict(list)
        for td, a in self.death_log:
            deaths[a].append(td)
        cuts = [tm for tm, _m in self.map_log]
        out = {}
        for src, log in self.devotion.items():
            links = collections.defaultdict(list)
            for i, (t, targets, _dist) in enumerate(log):
                end = log[i + 1][0] if i + 1 < len(log) else t1
                for a in targets:
                    if links[a] and links[a][-1][1] >= t:
                        continue                  # segue o vínculo que já estava aberto
                    stop = end
                    for j in range(i + 1, len(log)):
                        if a not in log[j][1]:
                            stop = log[j][0]
                            break
                    else:
                        stop = t1
                    cut = [x for x in list(deaths.get(a, ())) + list(deaths.get(src, ())) + cuts if t < x < stop]
                    if cut:
                        stop = min(cut)
                    if stop > t0 and t < t1:
                        links[a].append((max(t, t0), min(stop, t1)))
            if links:
                out[src] = {a: sp for a, sp in links.items() if sp}
        return out

    def sense_reads(self, job, t0=0, t1=None):
        """[(t, HP atual)] do Sentido usado em monstros da classe `job` entre t0 e t1."""
        t1 = self.now if t1 is None else t1
        return [(t, hp) for t, cls, hp, _lv in self.sense if cls == job and t0 <= t <= t1]

    def insured_msg(self, t, window=3000):
        """O jogo avisou que o Seguro Estendido foi consumido logo depois de t (a morte de quem grava em t)."""
        return any(msg == rrf.MSG_INSURANCE and t - 200 <= tm <= t + window for tm, msg, _v in self.sys_msgs)

    def see_party(self, t, aid):
        """Um sinal de que o membro do grupo está no mapa de quem grava; guarda um a cada PARTY_SEEN_MS, e sempre o
        primeiro depois de cada troca de mapa de quem grava (cada trecho de mapa conta à parte: xp.member_on_map)."""
        log = self.party_seen[aid]
        if not log or t - log[-1] >= PARTY_SEEN_MS or log[-1] < self.map_log[-1][0]:
            log.append(t)

    def on_hp(self, t, aid, hp, max_hp):
        log = self.hp_log[aid]
        last = log[-1] if log else (0, None, None)
        log.append((t, hp if hp is not None else last[1], max_hp if max_hp is not None else last[2]))
        if len(log) > 4000:
            del log[:1000]
        self.max_hp_seen[aid] = max(self.max_hp_seen.get(aid, 0), hp or 0, max_hp or 0)
        if aid == self.me and hp is not None:
            self.check_fusion_hp(t, hp)

    # --- União Solar, Lunar e Estelar (Mestre Taekwon) ---------------------
    # Cada ataque físico contra monstro custa 2% do HP máximo, e atacar com 20% de HP
    # ou menos mata na hora. O servidor marca a União com a opção "voando".

    def set_option(self, aid, t, option):
        log = self.options[aid]
        if not log or log[-1][1] != option:
            log.append((t, option))

    def fused_at(self, aid, t):
        opt = 0
        for when, o in self.options.get(aid, ()):
            if when > t:
                break
            opt = o
        return bool(opt & rrf.OPTION_FLYING)

    def check_fusion_hp(self, t, hp):
        mx = self.max_hp_seen.get(self.me)
        if not mx or not self.fused_at(self.me, t):
            return
        pct = hp / mx
        if pct >= FUSION_REARM:
            self._fusion_armed = [True, True]
            return
        for level, (limit, text) in enumerate(FUSION_WARNINGS):
            if pct <= limit and self._fusion_armed[level]:
                self._fusion_armed[level] = False
                if level == 0:
                    self._fusion_armed[1] = pct > FUSION_WARNINGS[1][0]
                self.alert(t, "fusion", _(text) % round(pct * 100))
                break

    def on_my_death(self, t):
        self.pet.owner_died(t)    # o mascote perde lealdade quando o dono morre
        self.miracle_doubt(t)     # morrer não tira o Milagre, mas voltar para o ponto de retorno pode tirar
        import analysis   # evita import circular
        rec = analysis.death_recap(self, self.me, t)
        text = _("Você morreu")
        if rec["trap"]:
            text += _(": armadilha do mapa")
            if rec["trap_pct"]:
                text += _(" (~%d%% do HP máx.)") % round(rec["trap_pct"] * 100)
            if rec["overkill"]:
                text += _(" · overkill %s") % _num(rec["overkill"])
        elif rec["fusion"]:
            text += _(": União Solar (atacou com %s de HP)") % (
                "%d%%" % round(rec["hp_pct"] * 100) if rec["hp_pct"] is not None else _("pouco"))
        elif rec["special"] == "offscreen":
            text += _(": provável golpe de %s fora da tela") % rec["killer"]
        elif rec["killer"] and not rec["unclear"]:
            text += ": %s (%s)" % (rec["skill"], rec["killer"])
        if rec["overkill"] and not rec["fusion"] and not rec["trap"]:
            text += _(" · overkill %s") % _num(rec["overkill"])
        self.alert(t, "death", text)
        self.death_alerts[self.alert_seq] = (self.me, t)     # o widget monta o resumo da morte com isso

    def alert(self, t, kind, text):
        self.alert_seq += 1
        self.alerts.append((self.alert_seq, t, kind, text))

    def set_items(self, bag, worn):
        self.bag = dict(bag)
        for it in worn:
            for bit, _label in EQUIP_SLOTS:
                if it.location & bit:
                    self.worn[bit] = it
        self.equip_log = [(0, dict(self.worn))]
        self.items_known = bool(self.bag or self.worn)

    def on_items(self, t, items):
        """A lista da bolsa que o servidor reenvia a cada carga de mapa. No ROLatam cada mapa é outro servidor de
        mapa e a bolsa volta com OUTRA numeração: sem trocar a bolsa aqui, a peça vestida depois de trocar de mapa era
        procurada pelo número antigo (outra peça, ou nenhuma), e o bônus de XP dos itens saía errado. A lista também
        diz o que está vestido: confere o que as trocas deixaram e, na sessão começada com o jogo já aberto (sem a
        bolsa no cabeçalho), é a primeira notícia do equipamento, que vale desde o começo se não houve troca antes."""
        def same(a, b):
            # o cabeçalho das sessões da captura até a 2.3.0 não trazia as opções aleatórias: a peça é a mesma
            return (a is not None and b is not None and a.item_id == b.item_id and a.refine == b.refine
                    and a.grade == b.grade and a.cards == b.cards and (a.options == b.options or not a.options))

        worn = {}
        for it in items.values():
            if not it.location:
                continue
            for bit, _label in EQUIP_SLOTS:
                if it.location & bit:
                    old = self.worn.get(bit)
                    if same(old, it):                # a mesma peça segue o mesmo objeto (equip_moments, desde quando)
                        if it.options and not old.options:
                            old.options = it.options
                        it = old
                    worn[bit] = it
        self.bag = items
        changed = set(worn) != set(self.worn) or any(worn[b] is not self.worn[b] for b in worn)
        first = not self.items_known
        self.items_known = True
        self.worn = worn
        if first and not self._wear_seen and len(self.equip_log) == 1 and not self.equip_log[0][1]:
            self.equip_log = [(0, dict(worn))]
        elif changed:
            self.equip_log.append((t, dict(worn)))
        if changed or first:
            self.version += 1

    def on_wear(self, t, slot, location, equipped):
        self._wear_seen = True
        if equipped:
            it = self.bag.get(slot)
            if it is None:
                return
            for bit, _label in EQUIP_SLOTS:
                if location & bit:
                    self.worn[bit] = it
        else:
            for bit, _label in EQUIP_SLOTS:
                if location & bit:
                    self.worn.pop(bit, None)
        self.equip_log.append((t, dict(self.worn)))

    def worn_at(self, t):
        """{bit do slot: Item} vestido no instante t."""
        worn = {}
        for when, state in self.equip_log:
            if when > t:
                break
            worn = state
        return worn

    def equipment_at(self, t):
        """Equipamento vestido no instante t: [(rótulo do slot, Item)]."""
        worn = self.worn_at(t)
        return [(label, worn[bit]) for bit, label in EQUIP_SLOTS if bit in worn]

    def fresh(self, key, t):
        """O servidor costuma mandar o mesmo uso/conjuracao duas vezes seguidas;
        repeticoes em ate 200 ms (mesma fonte, alvo e skill) sao ignoradas."""
        prev = self._last_seen.get(key)
        if prev is not None and t - prev <= DEDUP_MS:
            return False
        self._last_seen[key] = t
        return True

    def actor(self, aid, t):
        """Quem responde por uma acao: o dono (invocacao/unidade) ou a 1a fase do MVP."""
        src = self.resolve(aid)
        if not self.is_friendly(src) and self.entities.get(aid) is not None:
            src = self.phase_root(aid, t)
        return src

    def phase_root(self, aid, t):
        """AID da primeira fase quando `aid` e uma fase seguinte de um MVP em fases."""
        root = self.alias.get(aid)
        if root is not None:
            self.chains[self.entities[aid].job][2] = t
            return root
        e = self.entities.get(aid)
        if e is None or e.kind != "mob" or e.job not in PHASED_BOSSES:
            return aid
        chain = self.chains.get(e.job)
        if chain is not None and chain[1] == aid:
            chain[2] = t
            return chain[0]
        if chain is not None and chain[1] not in self.dead and 0 <= t - chain[2] <= MAX_PHASE_GAP_MS:
            # fase nova: o chefe anterior sumiu sem morrer e outro igual apareceu logo depois
            self.alias[aid] = chain[0]
            self.phases[chain[0]] += 1
            self.phase_starts[chain[0]].append(t)
            self.end_statuses(chain[1], chain[2])  # a fase anterior sumiu sem aviso depois do último evento
            chain[1], chain[2] = aid, t
            return chain[0]
        self.chains[e.job] = [aid, aid, t]
        self.phases[aid] = 1
        return aid

    def note_act(self, t, skill=None):
        """Quem grava fez algo em t (golpe, habilidade, conjuração): um instante a cada ACT_STEP_MS, em ordem. A
        skill que só desloca (MOVE_SKILLS) vai para a lista do deslocamento."""
        a = self.hop_t if skill in MOVE_SKILLS else self.act_t
        if not a or t - a[-1] >= ACT_STEP_MS:
            a.append(t)
            if len(a) > ACTS_MAX:
                del a[:ACTS_MAX // 4]

    def on_damage(self, x):
        # golpes de dano 0 (ex.: chefe invencivel) contam como acerto, como no Ragna Recap
        src = self.resolve(x.src)
        if src == self.me:
            self.note_act(x.time)
        if not self.is_friendly(src):
            if self.is_friendly(x.dst) and (src in self.alias or src in self.entities):
                # monstro batendo (ou uma unidade no chao dele): entra na analise e mantem a fase "viva"
                root = self.phase_root(src, x.time)
                self.hits.append(Hit(x, root, self.resolve(x.dst), x.dst, False))
                self.version += 1
                if x.skill == MAXPAIN_ATK and x.damage > 0:
                    self.maxpain_reflect(x.time, x.src)
            return
        if self.is_friendly(x.dst):
            if x.src == x.dst and x.damage > 0:
                self.self_hits.append((x.time, x.dst, x.damage, x.skill))
            elif x.src != x.dst and x.damage > 0:
                # jogador em jogador: fica fora do dano; os indícios (beta) medem a reação de quem bate e de quem senta
                self.pvp_hits.append((x.time, x.src, x.dst, x.skill))
                if len(self.pvp_hits) > PVP_HITS_MAX:
                    del self.pvp_hits[:PVP_HITS_MAX // 4]
            return
        if not self.counts_target(x.dst):
            if x.damage > 0:                  # fora do filtro de dano, mas o abate continua valendo XP
                off = self.off_dmg.setdefault(x.dst, [0, 0])
                off[1] += x.damage
                if src == self.me:
                    off[0] += x.damage
                    self.off_last = x.time
            return
        dst = self.phase_root(x.dst, x.time)
        self.hits.append(Hit(x, src, dst, x.dst, True))
        self.version += 1
        enc = self.current
        gap = x.time - enc.last if enc is not None else 0
        # troca de fase: o chefe some e volta com outro AID; ninguem consegue bater nesse
        # meio-tempo, entao ele fica fora do tempo em combate (qualquer que seja a pausa
        # configurada) e nao divide o encontro
        phase_change = False
        if dst in self.phases:
            prev = self.phase_hit.get(dst)
            phase_change = prev is not None and prev != x.dst
            self.phase_hit[dst] = x.dst
        if enc is not None and dst in enc.by_target and dst in self.phases and gap <= MAX_PHASE_GAP_MS \
                and (gap > self.gap_ms or phase_change):
            enc.paused += gap
            enc.pauses.append((enc.last, x.time))
            if self.total is not None:
                self.total.paused += gap
        elif enc is None or gap > self.gap_ms:
            if enc is not None:
                self.closed_ms += enc.duration_ms()
                self.history.append(enc)
                del self.history[:-20]
            enc = self.current = Encounter(x.time)
        if self.total is None:
            self.total = Encounter(x.time)
        label = "" if x.src == self.me else self.name_of(x.src)
        for e in (enc, self.total):
            e.last = max(e.last, x.time)
            e.by_source[src].add(x.damage, x.time, x.crit)
            e.by_target[dst] += x.damage
            if src == self.me:
                e.by_skill[(label, x.skill)].add(x.damage, x.time, x.crit)
                e.my_targets[dst] += x.damage
        if src == self.me:
            self.recent.append((x.time, x.damage))

    def reset(self):
        if self.death_log:
            # os abates (e mortes) de antes somem: a XP exata de um trecho que começou antes daqui não se compara
            # mais com os abates dele (xp.level_segments)
            self.reset_t = self.now
        self.current = self.total = None
        self.history = []
        self.closed_ms = 0
        self.recent.clear()
        self.hits, self.uses, self.casts = [], [], []
        self.self_hits = []
        self.ground_cells = {}
        self.deaths = {}
        self.death_log = []
        self.death_who = {}
        self.last_mob = {}
        self.off_dmg, self.off_last, self.off_life = {}, None, {}
        self.drops, self.pickups, self.mvp_items, self.drop_ids = [], [], [], {}
        self.mvp_log, self.item_left = [], []
        self._pending_pickups, self._gone_by_item = [], {}
        self.prod.reset()                   # a criação de itens também recomeça (o modo produção e a Produtividade)
        self.was_reset = True
        self.version += 1

    # --- drops -------------------------------------------------------------

    def recent_death(self, t):
        """O monstro que morreu por último até 2 s antes (quem provavelmente deixou o item cair): a posição da morte
        dele em death_log, ou None."""
        log = self.death_log
        for j in range(len(log) - 1, -1, -1):
            when, aid = log[j]
            if when < t - LOOT_KILL_MS:
                break
            if when <= t and not self.is_friendly(aid):
                e = self.entities.get(aid)
                if e is not None and e.kind == "mob":
                    return j
        return None

    def recent_kill(self, t):
        """O AID do monstro que morreu por último até 2 s antes, ou None."""
        j = self.recent_death(t)
        return self.death_log[j][1] if j is not None else None

    def drop_mob(self, d):
        """Nome de quem deixou o item cair, visto na hora de mostrar: um nome que o jogo ainda estava traduzindo
        quando o item caiu ("Monstro 21533") aparece certo depois."""
        e = d.get("mob_ent")
        if e is None:
            return d["mob"]
        return self.mob_name(e) if (e.name or monster_name(e.job)) else d["mob"]

    def add_pickup(self, t, item, count):
        p = dict(t=t, item=item, count=count, used=False)
        self.pickups.append(p)
        self._pending_pickups.append(p)
        self.match_loot(t)

    def match_loot(self, t):
        """Item que sumiu do chão perto da hora em que o mesmo item entrou na bolsa de quem grava: pego por ele.
        Só olha os pickups recentes e os drops do mesmo item que sumiram perto daquela hora (antes varria todos os
        drops da sessão a cada item e deixava replays grandes lentos para abrir)."""
        pending = [p for p in self._pending_pickups if not p["used"] and t - p["t"] <= 2 * LOOT_MATCH_MS]
        self._pending_pickups = pending
        for p in pending:
            if abs(p["t"] - t) > LOOT_MATCH_MS:
                continue
            gone = self._gone_by_item.get(p["item"]) or ()
            for i in range(len(gone) - 1, -1, -1):
                dr = gone[i]
                if dr["gone"] < p["t"] - LOOT_MATCH_MS:
                    break                              # os de antes sumiram cedo demais
                if dr["mine"] or dr["by"] not in (None, self.me) or abs(dr["gone"] - p["t"]) > LOOT_MATCH_MS:
                    continue
                dr["mine"] = True
                p["used"] = True
                break

    def drop_summary(self, rng=None):
        """Itens por nome no recorte: quantos caíram e quantos você pegou (mais os prêmios de MVP)."""
        rows = {}
        for dr in self.drops:
            if not dr["fell"] or (rng and not rng[0] <= dr["t"] <= rng[1]):
                continue
            r = rows.setdefault(dr["item"], dict(item=dr["item"], name=item_name(dr["item"]), fell=0, mine=0, mvp=0))
            r["fell"] += dr["count"]
            if dr["mine"]:
                r["mine"] += dr["count"]
        for t, item in self.mvp_items:
            if rng and not rng[0] <= t <= rng[1]:
                continue
            r = rows.setdefault(item, dict(item=item, name=item_name(item), fell=0, mine=0, mvp=0))
            r["mvp"] += 1
            r["mine"] += 1
        return sorted(rows.values(), key=lambda r: (-r["mvp"], -r["mine"], -r["fell"], r["name"]))

    # --- posições ---------------------------------------------------------

    def tomb_seen(self, aid, t, pos):
        """O túmulo de um MVP à vista (no cabeçalho ou no fluxo): onde ele morreu e em que mapa."""
        tomb = self.tombs.get(aid)
        if tomb is None:
            self.tombs[aid] = dict(t=t, pos=pos, map=self.map or self.session.map, name=None, died=None, gone=None,
                                   vis=[(t, True)])
            self.version += 1
            return
        if pos is not None and tomb.get("pos") is None:
            tomb["pos"] = pos
        if tomb.get("gone") is not None:              # voltou à vista (quem grava se afastou e voltou): ainda está lá
            tomb["gone"] = None
            tomb.setdefault("vis", []).append((t, True))
            self.version += 1

    def add_pos(self, aid, t, a, b):
        ev, ts = self.pos_ev[aid], self.pos_t[aid]
        ev.append((t, a[0], a[1], b[0], b[1]))
        ts.append(t)
        if len(ev) > 40000:                   # sessões muito longas: guarda só o mais recente
            del ev[:10000], ts[:10000]
        if aid == self.me:
            self.version += 1

    def pos_at(self, aid, t):
        """(x, y) de `aid` no instante t, andando em linha reta entre os pontos; None se nunca foi visto."""
        ts = self.pos_t.get(aid)
        if not ts:
            return None
        i = bisect.bisect_right(ts, t) - 1
        if i < 0:
            return None
        t0, x0, y0, x1, y1 = self.pos_ev[aid][i]
        cells = max(abs(x1 - x0), abs(y1 - y0))
        if not cells:
            return x0, y0
        frac = min(1.0, (t - t0) / float(cells * self.speed.get(aid, 150)))
        return int(round(x0 + (x1 - x0) * frac)), int(round(y0 + (y1 - y0) * frac))

    def where(self):
        """(mapa, x, y) de quem grava agora; x/y None se ainda não deu para saber."""
        p = self.pos_at(self.me, self.now)
        return self.map, (p[0] if p else None), (p[1] if p else None)

    def phase_numbers(self, starts):
        """Número de verdade de cada fase de um chefe, dados os começos de cada fase em ordem. Uma unidade marcadora
        (PHASE_MARKERS) vista no começo da fase diz o número dela; as outras seguem a ordem. Ex.: fase 2 pulada ->
        [1, 3]; gravação que começou já na fase 3 -> [3]."""
        out = []
        for i, s in enumerate(starts):
            e = starts[i + 1] - MARK_EARLY_MS if i + 1 < len(starts) else s + MARK_LATE_MS
            marks = [n for t, n in self.phase_marks if s - MARK_EARLY_MS <= t < e]
            prev = out[-1] if out else 0
            out.append(max(max(marks) if marks else 0, prev + 1))
        return out

    def phase_marked(self, start, end=None):
        """Se alguma unidade marcadora apareceu no começo dessa fase (o número dela é conhecido); sem `end` (a última
        fase), até MARK_LATE_MS depois do começo."""
        end = start + MARK_LATE_MS if end is None else end
        return any(start - MARK_EARLY_MS <= t < end for t, _n in self.phase_marks)

    def encounters(self):
        """Encontros do mais antigo ao mais novo."""
        return self.history + ([self.current] if self.current else [])

    def is_live(self, enc):
        return enc is self.current and self.active()

    was_reset = False
    reset_t = None          # instante do último Zerar que apagou abates

    # --- leitura para a interface ------------------------------------

    def active(self):
        return (not self.finished and self.current is not None
                and self.now - self.current.last <= self.gap_ms)

    def map_spans(self):
        """[(início, fim, mapa)] de cada trecho da gravação num mapa."""
        log = self.map_log
        return [(t, log[i + 1][0] if i + 1 < len(log) else max(self.now, t), name) for i, (t, name) in enumerate(log)]

    def off_notice(self, within_ms=10000):
        """Quem grava bate em monstros fora do filtro "Contar dano em" e o dano não aparece: "nothing" = nada foi
        contado nesta gravação; "now" = já houve luta contada, ela acabou e ele bateu neles nos últimos segundos
        (os lacaios de um chefe durante a luta não avisam); None = não é o caso."""
        if self.off_last is None:
            return None
        if self.current is None and not self.history:
            return "nothing"
        if not self.finished and not self.active() and self.now - self.off_last <= within_ms:
            return "now"
        return None

    def dps_now(self):
        lim = self.now - NOW_WINDOW_MS
        while self.recent and self.recent[0][0] < lim:
            self.recent.popleft()
        return sum(d for _, d in self.recent) * 1000.0 / NOW_WINDOW_MS

    def encounter(self, index=0):
        """0 = atual (ou o ultimo), 1 = anterior..."""
        encs = self.history + ([self.current] if self.current else [])
        if not encs or index >= len(encs):
            return None
        return encs[-1 - index]

    def snapshot(self, enc=None, session=False):
        """Numeros prontos para a tela. session=True soma todos os encontros e usa
        o tempo em combate (sem as pausas) como divisor do DPS."""
        if session:
            enc = self.total
        else:
            enc = enc or self.encounter()
        if enc is None:
            return None
        live = self.active() and (session or enc is self.current)
        if session:
            cur = self.current.duration_ms(self.now if self.active() else None) if self.current else 0
            dur = max(1000, self.closed_ms + cur)
        else:
            dur = enc.duration_ms(self.now if live else None)
        rows = sorted(enc.by_source.items(), key=lambda kv: -kv[1].total)
        group_total = sum(s.total for _, s in rows) or 1
        players = [dict(aid=a, name=self.name_of(a), me=a == self.me, party=self.in_party(a), total=s.total,
                        dps=s.total * 1000.0 / dur, share=s.total / group_total,
                        adps=s.total * 1000.0 / s.active_ms(), active_ms=s.active_ms(),
                        hits=s.hits, max_hit=s.max_hit) for a, s in rows]
        mine = enc.by_source.get(self.me)
        my_total = mine.total if mine else 0
        my_active = mine.active_ms() if mine else 0
        skills = sorted(enc.by_skill.items(), key=lambda kv: -kv[1].total)
        skill_rows = []
        for (label, sid), s in skills:
            name = skill_name(sid, pretty_aegis(self.skill_aegis.get(sid)))
            if label:
                name = "%s: %s" % (label, name)
            skill_rows.append(dict(name=name, total=s.total, hits=s.hits, max_hit=s.max_hit,
                                   share=s.total / (my_total or 1), dps=s.total * 1000.0 / dur,
                                   key=(label, sid), crits=s.crits, active_ms=s.active_ms()))
        targets = sorted(enc.my_targets.items(), key=lambda kv: -kv[1])
        main_target = max(enc.by_target.items(), key=lambda kv: kv[1])[0] if enc.by_target else None
        return dict(
            live=live, duration_ms=dur, start=enc.start,
            my_total=my_total, my_dps=my_total * 1000.0 / dur,
            my_active_ms=my_active, my_adps=my_total * 1000.0 / my_active if my_active else 0.0,
            my_hits=mine.hits if mine else 0, my_max=mine.max_hit if mine else 0,
            my_crits=mine.crits if mine else 0,
            dps_now=self.dps_now() if live else 0.0,
            group_total=group_total if rows else 0,
            players=players, skills=skill_rows,
            targets=[dict(name=self.target_name(a), total=v, rank=self.target_rank(a), aid=a, mob=self.target_mob(a))
                     for a, v in targets],
            target=self.target_name(main_target) if main_target else "",
        )


def skill_list_names(d):
    out = {}
    try:
        end = min(struct.unpack_from("<H", d, 2)[0], len(d))
        for p in range(4, end - 36, 37):
            sid = struct.unpack_from("<H", d, p)[0]
            out[sid] = rrf.decode_name(d[p + 12:p + 36])
    except struct.error:
        pass
    return out


def pretty_aegis(name):
    if not name:
        return None
    parts = name.split("_", 1)
    return (parts[1] if len(parts) == 2 else name).replace("_", " ").title()


# --- leitura ao vivo -------------------------------------------------------

DEFAULT_DIRS = [r"C:\Gravity\Ragnarok\Replay", r"C:\Gravity\Ragnarok Online\Replay",
                r"C:\Program Files (x86)\Gravity\Ragnarok\Replay"]
# pastas de instalação comuns, procuradas em todos os discos fixos
GAME_SUBDIRS = [r"Gravity\Ragnarok", r"Gravity\Ragnarok Online", r"Gravity\ROLatam",
                r"Program Files (x86)\Gravity\Ragnarok", r"Program Files\Gravity\Ragnarok", "Ragnarok",
                "Ragnarok Online", "ROLatam", r"Games\Ragnarok", r"Jogos\Ragnarok", r"Juegos\Ragnarok"]
UNINSTALL_KEYS = [r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
                  r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"]


def _registry_game_dirs():
    """Onde o instalador do jogo disse que instalou (só leitura do registro do Windows)."""
    try:
        import winreg
    except ImportError:
        return []
    out = []
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for path in UNINSTALL_KEYS:
            try:
                key = winreg.OpenKey(root, path)
            except OSError:
                continue
            for i in range(winreg.QueryInfoKey(key)[0]):
                try:
                    sub = winreg.OpenKey(key, winreg.EnumKey(key, i))
                    name = str(winreg.QueryValueEx(sub, "DisplayName")[0])
                except OSError:
                    continue
                if "ragnarok" not in name.lower():
                    continue
                for field in ("InstallLocation", "DisplayIcon"):
                    try:
                        v = str(winreg.QueryValueEx(sub, field)[0]).strip().strip('"').split(",")[0]
                    except OSError:
                        continue
                    if v:
                        out.append(os.path.dirname(v) if field == "DisplayIcon" else v)
    return out


def _fixed_drives():
    if os.name != "nt":
        return []
    try:
        import ctypes
        mask = ctypes.windll.kernel32.GetLogicalDrives()
        drives = [chr(65 + i) + ":\\" for i in range(26) if mask >> i & 1]
        return [d for d in drives if ctypes.windll.kernel32.GetDriveTypeW(d) == 3]      # 3 = disco fixo
    except (AttributeError, OSError):
        return ["C:\\"]


def game_dirs():
    out = []
    for d in _registry_game_dirs() + [os.path.join(drive, rel) for drive in _fixed_drives() for rel in GAME_SUBDIRS]:
        d = os.path.normpath(d)
        if d.lower() not in (x.lower() for x in out):
            out.append(d)
    return out


def is_game_dir(d):
    return any(os.path.exists(os.path.join(d, x)) for x in ("data.grf", "Ragexe.exe", "Ragnarok.exe", "Replay"))


def replay_dir_for(path):
    """Pasta escolhida pelo usuário: aceita a pasta Replay ou a pasta do jogo."""
    path = os.path.normpath(path)
    if os.path.basename(path).lower() != "replay" and is_game_dir(path):
        return os.path.join(path, "Replay")
    return path


GAME_EXES = ("ragexe.exe",)   # o executável do jogo (o Ragnarok.exe é só o atualizador)


def game_running():
    """O jogo está aberto? Olha só o nome dos processos do Windows (para o lembrete de gravação desligada);
    False se não der para saber."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        class Entry(ctypes.Structure):
            _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                        ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                        ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                        ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                        ("szExeFile", ctypes.c_wchar * 260)]
        k32 = ctypes.windll.kernel32
        k32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
        k32.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        k32.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        snap = k32.CreateToolhelp32Snapshot(2, 0)             # TH32CS_SNAPPROCESS
        if not snap or snap == ctypes.c_void_p(-1).value:
            return False
        try:
            e = Entry()
            e.dwSize = ctypes.sizeof(Entry)
            ok = k32.Process32FirstW(snap, ctypes.byref(e))
            while ok:
                if e.szExeFile.lower() in GAME_EXES:
                    return True
                ok = k32.Process32NextW(snap, ctypes.byref(e))
        finally:
            k32.CloseHandle(snap)
    except Exception:  # noqa: BLE001 - o lembrete é um extra
        return False
    return False


_RM = None


def file_holders(path):
    """Os programas (nome do .exe, em minúsculas) com o arquivo aberto agora, fora este; None se não deu para saber.
    Vem do Restart Manager do Windows, que só consulta a lista de arquivos abertos de cada processo: o arquivo não é
    aberto, então não atrapalha o jogo que está gravando. Uns 10 ms."""
    global _RM
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes as wt
        if _RM is None:
            class Unique(ctypes.Structure):
                _fields_ = [("pid", wt.DWORD), ("started", wt.FILETIME)]

            class Info(ctypes.Structure):
                _fields_ = [("proc", Unique), ("app", ctypes.c_wchar * 256), ("service", ctypes.c_wchar * 64),
                            ("kind", ctypes.c_int), ("status", ctypes.c_ulong), ("session", wt.DWORD),
                            ("restartable", wt.BOOL)]
            _RM = (ctypes.WinDLL("rstrtmgr"), Info)
        rm, Info = _RM
        handle = wt.DWORD()
        key = ctypes.create_unicode_buffer(64)
        if rm.RmStartSession(ctypes.byref(handle), 0, key) != 0:
            return None
        try:
            files = (ctypes.c_wchar_p * 1)(os.path.abspath(path))
            if rm.RmRegisterResources(handle, 1, files, 0, None, 0, None) != 0:
                return None
            need, n, why = ctypes.c_uint(0), ctypes.c_uint(16), wt.DWORD()
            info = (Info * 16)()
            if rm.RmGetList(handle, ctypes.byref(need), ctypes.byref(n), info, ctypes.byref(why)) not in (0, 234):
                return None
            me = os.getpid()
            names = set()
            for i in range(min(n.value, 16)):
                if info[i].proc.pid != me:
                    names.add((info[i].app or "?").lower())
            if need.value > 16:                      # mais de 16 programas com o arquivo: alguém está com ele
                names.add("?")
            return names
        finally:
            rm.RmEndSession(handle)
    except Exception:  # noqa: BLE001 - quem não tiver o Restart Manager fica com a espera de 15 s
        return None


def find_replay_dirs():
    """Todas as pastas Replay que dá para achar (há quem tenha várias instalações do jogo).
    A pasta de uma instalação sem gravações ainda não existe: o jogo cria na primeira."""
    out = []
    for d in [x for x in DEFAULT_DIRS if os.path.isdir(x)] + \
            [os.path.join(g, "Replay") for g in game_dirs() if is_game_dir(g)]:
        d = os.path.normpath(d)
        if d.lower() not in (x.lower() for x in out):
            out.append(d)
    return out


def find_replay_dir():
    dirs = find_replay_dirs()
    return dirs[0] if dirs else None


_XP_INFO = {}


def _xp_info(path):
    """(personagem, quando gravou, nível, XP de base no início) de um .rrf; guardado por arquivo. A gravação que
    acabou de começar ainda não tem isso: enquanto não der para ler, tenta de novo quando o arquivo cresce."""
    try:
        size = os.path.getsize(path)
    except OSError:
        return None
    hit = _XP_INFO.get(path)
    if hit is not None and (hit[1] is not None or hit[0] == size):
        return hit[1]
    try:
        s = rrf.read_session(path)
    except (OSError, ValueError, struct.error):
        return None
    info = (s.gid, s.recorded_at, s.base_level, s.base_exp) if s.gid and s.base_exp is not None else None
    _XP_INFO[path] = (size, info)
    return info


_XP_SCANS = {}


def xp_scan(folder):
    """True quando as gravações da pasta já foram lidas (_xp_info de cada uma). Na primeira vez começa a ler num
    fio à parte e devolve False: são centenas de arquivos, e ler no fio da tela prendia a janela."""
    if not folder:
        return True
    key = os.path.normcase(folder)
    t = _XP_SCANS.get(key)
    if t is None:
        def work():
            try:
                names = os.listdir(folder)
            except OSError:
                return
            for name in names:
                if name.lower().endswith(".rrf"):
                    _xp_info(os.path.join(folder, name))
        t = _XP_SCANS[key] = threading.Thread(target=work, daemon=True)
        t.start()
    return not t.is_alive()


def xp_after_soon(path, session):
    """xp_after para o fio da tela: None enquanto a pasta ainda está sendo lida (xp_scan)."""
    return xp_after(path, session) if path and xp_scan(os.path.dirname(path)) else None


def xp_after(path, session):
    """XP exata do início desta gravação até o início da próxima gravação do mesmo personagem (mesma pasta).
    {"path", "when", "gain" (None se subiu mais de um nível), "levels"} ou None."""
    if not path or not session.gid or session.base_exp is None:
        return None
    folder = os.path.dirname(path)
    try:
        names = os.listdir(folder)
    except OSError:
        return None
    best = None
    for name in names:
        p = os.path.join(folder, name)
        if not name.lower().endswith(".rrf") or os.path.normcase(p) == os.path.normcase(path):
            continue
        info = _xp_info(p)
        if info and info[0] == session.gid and info[1] > session.recorded_at and (best is None or info[1] < best[1]):
            best = info + (p,)
    if best is None:
        return None
    _gid, when, level, exp, p = best
    gain = None
    if level == session.base_level:
        gain = exp - session.base_exp
    elif level == session.base_level + 1 and session.next_exp:
        gain = session.next_exp - session.base_exp + exp
    return dict(path=p, when=when, gain=gain, levels=level - session.base_level, level=level, exp=exp)


def level_progress(session):
    """Fração do nível atual no início da gravação (None se o jogo não mandou)."""
    if session.base_exp is None or not session.next_exp or session.next_exp <= 0:
        return None
    return max(0.0, min(1.0, session.base_exp / float(session.next_exp)))


STAMP_AT, STAMP_LEN = 0x68, 8     # data e hora do começo da gravação, no cabeçalho: dizem qual gravação é
NET_LOG_EXT = ".rede.jsonl"       # o diário que a captura de rede escreve ao lado de cada sessão (netsession.py)


def net_first(path):
    """A primeira linha do diário da sessão da captura de rede em `path` (o "inicio": como ela começou), ou None sem
    diário."""
    try:
        with open(path[:-4] + NET_LOG_EXT, encoding="utf-8") as f:
            first = json.loads(f.readline() or "{}")
    except (OSError, ValueError):
        return None
    return first if isinstance(first, dict) else None


def net_started_mid(path):
    """A sessão da captura de rede em `path` começou com o jogo já aberto (True) ou com o personagem entrando (False)?
    É a primeira linha do diário dela; None sem diário ou sem a resposta."""
    mid = (net_first(path) or {}).get("inicio_no_meio")
    return mid if isinstance(mid, bool) else None
KILL_XP_MS = 60                   # o aviso de XP chega até isto depois da morte do monstro que a rendeu


class ReplayFile:
    """Um .rrf sendo lido de forma incremental. O arquivo e aberto e fechado a cada
    leitura, para nunca atrapalhar o jogo quando ele quiser escrever ou fechar."""

    def __init__(self, path, gap_ms=10000, targets="all"):
        self.path = path
        clientdata.NAMES.use_folder(os.path.dirname(path))
        self.gap_ms = gap_ms
        self.targets = targets
        self.header = self.session = self.reader = self.combat = None
        self.pos = 0
        self.size = 0
        self.error = None
        self.alert_floor = 0
        self.stamp = b""              # data e hora da gravação, como estão no cabeçalho
        self.gone = False             # o jogo gravou outro replay por cima deste, com o mesmo nome

    @property
    def ready(self):
        return self.combat is not None

    def poll(self, max_bytes=8 << 20):
        """Le o que ha de novo. Devolve True se algo mudou."""
        if self.gone:
            return False
        try:
            with open(self.path, "rb") as fh:
                size = os.fstat(fh.fileno()).st_size
                if self.header is None:
                    buf = fh.read()
                    try:
                        h = rrf.Header(buf)
                    except ValueError as e:
                        self.error = str(e)
                        return False
                    if not h.stream_offset or h.stream_offset > len(buf):
                        return False
                    self.header = h
                    self.stamp = bytes(buf[STAMP_AT:STAMP_AT + STAMP_LEN])
                    self.session = rrf.Session(h, buf)
                    self.reader = rrf.StreamReader(h.keys, rrf.WANTED)
                    self.combat = Combat(self.session, self.gap_ms, self.targets)
                    self.combat.path = self.path
                    # sessão da captura de rede: tem o diário ao lado (ou, sem ele, nenhum registro com o contador
                    # de quadros do jogo, conferido logo abaixo)
                    self.combat.net = os.path.exists(self.path[:-4] + NET_LOG_EXT)
                    # o grupo quando a gravação começou: o mapa de cada membro desde o primeiro instante (a lista do
                    # fluxo só chega quando alguém troca de mapa ou sai do jogo)
                    for m in rrf.party_at_start(h, buf):
                        self.combat.on_party_member(0, m)
                        self.combat.roster_at_start = True
                    first_pos = rrf.initial_positions(h, buf)
                    for e in rrf.initial_entities(h, buf) + rrf.moving_entities(h, buf):
                        self.combat.add_entity(e)
                        self.combat.at_start.add(e.aid)
                        if e.kind == "pc":
                            self.combat.pc_in(e.aid, 0)
                        if e.job == rrf.TOMB_JOB and e.kind == "npc":     # o túmulo já à vista (testetumulo.rrf)
                            self.combat.tomb_seen(e.aid, 0, first_pos.get(e.aid))
                    # o nível e o visual de quem já estava na tela (o pacote de aparecer dele pode nunca vir)
                    for aid0, extra0 in rrf.initial_looks(h, buf).items():
                        self.combat.looks.setdefault(aid0, {}).update(extra0)
                    for pid0, d0 in rrf.snapshot_packets(h, buf):
                        if pid0 in (rrf.P_ITEM_ENTRY, rrf.P_SKILL_ENTRY_OLD):
                            self.combat.handle(0, pid0, d0)
                    for aid0, efst0, total0, left0, val0 in rrf.others_statuses_at_start(h, buf):
                        if aid0 != self.combat.me:
                            self.combat.on_status(0, aid0, efst0, True, total0, left0, val0)
                    sts0 = rrf.statuses_at_start(h, buf)
                    self.combat.start_statuses(sts0)
                    self.combat.set_items(*rrf.items_at_start(h, buf))
                    # a sessão da rede começou com o personagem entrando no jogo? O diário diz; sem ele (cópia
                    # compartilhada), vale o cabeçalho ter trazido efeitos e itens
                    first = net_first(self.path) if self.combat.net else None
                    mid = (first or {}).get("inicio_no_meio")
                    mid = mid if isinstance(mid, bool) else None
                    self.combat.net_fresh = (not mid) if mid is not None else (
                        bool(sts0) and bool(self.combat.bag or self.combat.worn))
                    self.combat.net_old = first is not None and not first.get("comeco")
                    if self.combat.net_old:
                        # captura até a 2.3.0: o mapa do cabeçalho é o da última troca de mapa. O do começo é o de
                        # quem grava no retrato do grupo (esse só entra na criação do arquivo); sem grupo, o primeiro
                        # aviso de mapa decide (Combat.handle)
                        mine = next((m.get("map") for m in rrf.party_at_start(h, buf)
                                     if m.get("aid") == self.session.aid and m.get("map")), None)
                        if mine:
                            self.combat.map = self.session.map = mine
                            self.combat.map_log[0] = (0, mine)
                        else:
                            self.combat.net_head_late = True
                    if sts0:
                        self.combat.net_buffs_at = 0
                    self.combat.prod.set_bag(production.bag_at_start(h, buf))
                    self.combat.pet.start(pet.at_start(h, buf))      # o mascote já fora do ovo
                    self.pos = h.stream_offset
                    catching_up = True
                    self.error = None
                else:
                    catching_up = False
                    if size != self.size:
                        # o jogo pode gravar outro replay por cima deste, com o mesmo nome: o que vem a seguir não é
                        # a continuação do que já foi lido (nem se decifra com a mesma chave)
                        fh.seek(STAMP_AT)
                        if fh.read(STAMP_LEN) != self.stamp:
                            self.gone = True
                            return False
                changed = False
                while size > self.pos:
                    fh.seek(self.pos)
                    data = fh.read(min(size - self.pos, max_bytes))
                    if not data:
                        break
                    self.pos += len(data)
                    self.combat.feed(self.reader.feed(data), self.reader.last_time)
                    changed = True
                if (changed and not self.combat.net and not self.reader.has_frames and self.reader.records > 12
                        and self.reader.last_time > 1000):
                    self.combat.net = True
                if catching_up:
                    # avisos do que já tinha acontecido antes de abrir o arquivo não aparecem
                    self.alert_floor = self.combat.alert_seq
                self.size = size
                return changed
        except OSError as e:
            self.error = str(e)
            return False


class Watcher:
    """Segue a gravacao mais recente entre as pastas Replay (a escolhida e todas as que achar)."""

    ACTIVE_S = 15.0     # arquivo modificado ha menos que isso = gravando
    # até quanto o relógio da gravação anda sozinho depois do último pacote (run_clock): parado, o jogo manda um a
    # cada 12 s; mais silêncio que isso é o jogo fechado, desconectado ou a gravação parada
    CLOCK_AHEAD_S = 13.0
    FIND_S = 30.0       # de quanto em quanto tempo procura instalações novas
    FULL_SCAN_S = 2.0   # de quanto em quanto tempo confere todos os .rrf (não só o aberto e os que apareceram)

    def __init__(self, folder=None, gap_ms=10000, targets="all", auto=True):
        self.targets = targets
        self.extra = replay_dir_for(folder) if folder else None     # escolhida pelo usuário
        self.auto = auto
        self.folders = []
        # a captura de rede (ui_net preenche enquanto ela está ligada): a pasta das sessões, as que estão abertas
        # (seguem "gravando" mesmo com o personagem parado e nenhum pacote chegando) e a que o widget segue
        self.net_dir = None
        self.net_live = set()
        self.net_closed = set()       # as sessões da rede que já estiveram abertas e a captura fechou
        self.net_choice = None
        self._next_find = 0.0
        self.refresh_folders()
        self.gap_ms = gap_ms
        self.file = None
        self.pinned = False           # True quando o usuario abriu um arquivo manualmente
        # com um replay aberto à mão: as gravações que o cartão "Gravação nova" não oferece (as que já estavam sendo
        # escritas quando ele foi aberto, e as que a pessoa recusou); offered: a que ele oferece agora
        self.pin_skip = set()
        self.offered = None
        self.known = {}
        self.last_change = 0.0
        self._seen = {}               # pasta -> nomes de .rrf já conferidos
        self._active = set()          # arquivos que estavam sendo escritos na última varredura
        self._active_m = {}           # ...e quando cada um mudou: caminho normalizado -> (modificado em, caminho)
        self._next_full = 0.0

    def run_clock(self, now):
        """O relógio da gravação aberta (Combat.run_clock): enquanto ela está sendo feita, anda com o tempo que
        passou desde a última leitura que trouxe dado; quando para, volta para o último registro. True se mudou."""
        f = self.file
        c = f.combat if f is not None and f.ready else None
        if c is None:
            return False
        if not self.recording(now):
            return c.stop_clock()
        ahead = min(now - self.last_change, self.CLOCK_AHEAD_S)
        return ahead > 0 and c.run_clock(c.last_rec + int(ahead * 1000))

    def _leave(self):
        """O widget vai sair da gravação aberta: o relógio dela para no último registro."""
        f = self.file
        if f is not None and f.combat is not None:
            f.combat.stop_clock()

    def open(self, path):
        self._leave()
        self.file = ReplayFile(path, self.gap_ms, self.targets)
        self.pinned = True
        # o que já estava gravando quando a pessoa abriu este replay não é novidade: ela escolheu sair de lá
        self.scan(time.time())
        self.pin_skip = set(self._active)
        self.offered = None
        self.file.poll(max_bytes=64 << 20)
        if self.file.ready:
            self.file.combat.finished = True
        return self.file

    def follow(self, path=None):
        """Volta a seguir a gravação mais recente; `path`: já esta (a que o cartão "Gravação nova" ofereceu)."""
        self.pinned = False
        self.pin_skip = set()
        self.offered = None
        self._leave()
        self.file = ReplayFile(path, self.gap_ms, self.targets) if path else None

    def skip(self, path):
        """A pessoa preferiu ficar no replay aberto: esta gravação não é oferecida de novo."""
        self.pin_skip.add(os.path.normcase(path))
        if self.offered and os.path.normcase(self.offered) == os.path.normcase(path):
            self.offered = None

    def offer(self, now):
        """Com um replay aberto à mão: a gravação que o jogo começou a escrever depois (a mais recente, que não é a
        aberta nem uma recusada), para o cartão "Gravação nova"; None se não há. Antes, quem consultava um replay e
        começava a gravar outro precisava achar o "Voltar a seguir a gravação" no menu, e até lá o widget não
        acompanhava a gravação nova (nem os avisos dela)."""
        self.scan(now)
        mine = os.path.normcase(self.file.path) if self.file is not None else None
        live = [v for k, v in self._active_m.items() if k != mine and k not in self.pin_skip]
        return max(live)[1] if live else None

    def writing(self):
        """As gravações que estavam sendo escritas na última varredura (com dois jogos abertos gravando ao mesmo
        tempo, as duas): [caminho]."""
        return [p for _m, p in self._active_m.values()]

    @property
    def folder(self):
        """A pasta principal (a escolhida, ou a primeira que achou)."""
        return self.folders[0] if self.folders else None

    def refresh_folders(self):
        found = find_replay_dirs() if self.auto else []
        out = []
        for d in ([self.extra] if self.extra else []) + found + ([self.net_dir] if self.net_dir else []):
            if d.lower() not in (x.lower() for x in out):
                out.append(d)
        self.folders = out
        for d in out:
            clientdata.NAMES.use_folder(d)

    def set_folder(self, folder):
        self.extra = replay_dir_for(folder) if folder else None
        self.refresh_folders()
        self.follow()

    def scan(self, now):
        """A gravação a seguir: a que começou a ser escrita por último. Com duas gravações ao mesmo tempo (dois
        clientes abertos), fica na que já está aberta até outra começar: antes o medidor pulava de uma para a outra
        a cada leitura e relia o arquivo inteiro toda vez, cada vez mais devagar. Quem tem centenas de replays na
        pasta também pagava caro: agora só o arquivo aberto e os que apareceram são conferidos a cada leitura, e
        todos a cada FULL_SCAN_S."""
        full = now >= self._next_full or now < self._next_full - self.FULL_SCAN_S
        if full:
            self._next_full = now + self.FULL_SCAN_S
        cur = os.path.normcase(self.file.path) if self.file is not None and not self.pinned else None
        active = {}                                   # caminho -> (modificado em, caminho) dos que estão em curso
        for folder in self.folders:
            try:
                files = os.listdir(folder)
            except OSError:
                continue                              # pasta que o jogo ainda não criou
            seen = self._seen.setdefault(folder, set())
            for f in files:
                if not f.lower().endswith(".rrf"):
                    continue
                p = os.path.join(folder, f)
                key = os.path.normcase(p)
                if not full and f in seen and key != cur and key not in self._active:
                    continue                          # já conferido e parado: de novo só na varredura completa
                seen.add(f)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                if now - st.st_mtime <= self.ACTIVE_S or key in self.net_live:
                    active[key] = (st.st_mtime, p)
        started = [v for k, v in active.items() if k not in self._active]
        self._active = set(active)
        self._active_m = active
        if self.net_choice:
            # a captura de rede ligada: a sessão que ela escolheu, mesmo já encerrada (o jogo que o widget segue está
            # na tela de personagens: fica nela até o próximo personagem dele, sem pular para outro jogo aberto)
            key = os.path.normcase(self.net_choice)
            if key in active:
                return active[key][1]
            if os.path.exists(self.net_choice):
                return self.net_choice
        if started:
            return max(started)[1]                    # uma gravação começou agora
        if cur in active:
            return active[cur][1]                     # segue na que já está aberta
        return max(active.values())[1] if active else None

    def poll(self, now):
        """Devolve True se houve dado novo."""
        if now >= self._next_find:
            self._next_find = now + self.FIND_S      # instalação nova, disco novo, pasta criada
            self.refresh_folders()
        if not self.pinned:
            path = self.scan(now)
            if path and (self.file is None or os.path.normcase(path) != os.path.normcase(self.file.path)):
                self._leave()
                self.file = ReplayFile(path, self.gap_ms, self.targets)
        else:
            self.offered = self.offer(now)
        if self.file is None:
            return False
        changed = self.file.poll()
        if self.file.gone:
            # outro replay foi gravado por cima, com o mesmo nome: lê de novo, do começo (antes o medidor ficava
            # parado no replay antigo)
            self.file = ReplayFile(self.file.path, self.gap_ms, self.targets)
            changed = self.file.poll()
        if changed:
            self.last_change = now
        return changed

    def recording(self, now):
        f = self.file
        if f is None or self.pinned or not f.ready:
            return False
        key = os.path.normcase(f.path)
        if key in self.net_live:
            return True
        if key in self.net_closed:
            return False              # sessão da rede que a captura já fechou (ou a captura parou): acabou
        return now - self.last_change <= self.ACTIVE_S

    # Medido em 22/10/2026: o cliente escreve cada pacote no arquivo na hora (atraso
    # < 1 s), mas a entrada do fluxo na tabela do cabecalho so aparece ~9 s depois
    # do inicio da gravacao. Ate la `ReplayFile.poll` tenta de novo a cada leitura.
