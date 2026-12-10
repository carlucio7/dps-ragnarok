# -*- coding: utf-8 -*-
"""Categoria de um item, para colorir os drops: equipamento, carta, carta de MVP, refino, alquimia/culinária e
itens dos episódios 17 em diante.

Equipamento e carta vêm da descrição do próprio jogo ("Tipo: Carta", "Tipo: Armadura"...), lida junto com os
bônus de XP dos itens (xp.GEAR), então os itens novos da LATAM entram também. Carta de MVP, materiais de refino,
grau e reforma, ingredientes de alquimia e culinária e itens dos episódios vêm de data/item_kind.json
(tools/build_item_kinds.py).
"""

import json
import os
import re
import sys

KINDS = ("mvpcard", "episode", "card", "equip", "refine", "alch")
NAMES = {"equip": "Equipamentos", "card": "Cartas", "mvpcard": "Cartas de MVP",
         "refine": "Refino, grau e reforma", "alch": "Alquimia e culinária",
         "episode": "Episódios 17 em diante"}
DEFAULT_COLORS = {"equip": "#7dd3fc", "card": "#f87171", "mvpcard": "#fbbf24", "refine": "#c084fc",
                  "alch": "#4ade80", "episode": "#fb923c"}
# "Tipo:" que não é equipamento de personagem
NOT_EQUIP = ("visual", "carta", "ovo", "munição", "isca", "acessório de mascote", "essência", "encantamento",
             "roupa", "item de treinamento", "item de domesticação", "neutro")
_TYPE = re.compile(r"(?i)^tipo\s*:\s*(.+)$")
_COLOR = re.compile(r"\^[0-9a-fA-F]{6}")
# item de cura (o "Tá fácil pra ninguém"): "Regenera cerca de 2.750 de HP" (Elixir Dourado), "Recupera cerca de
# 325 a 405 de HP" (Poção Branca), "que restaura cerca de 60 de SP", "Recupera 100% do HP e SP" (Fruto de Yggdrasil)
_HEAL = re.compile(r"(?i)\b(recupera|regenera|restaura)\b(?:[^.]|\.(?=\d)){0,40}?\b(hp|sp)\b")
# item de usar com efeito que dura: "Duração: 30 minutos", "FOR +15 por 30 minutos", "Conjura [Bênção] nv.10"
# (também como o jogo escreve em espanhol e em inglês)
_ANY_TYPE = re.compile(r"(?i)^(tipo|type)\s*:")
_TIMED = re.compile(r"(?i)\b(dura[cç][aã]o|duraci[oó]n|duration)\s*:"
                    r"|\b(por|durante|for)\s+\d+\s*(segundos?|minutos?|horas?|seg\b|min\b|seconds?|minutes?|hours?)"
                    r"|\b(conjura|lanza|casts?)\b[^.\[]{0,24}\[")

_DATA = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "data")
try:
    with open(os.path.join(_DATA, "item_kind.json"), encoding="utf-8") as _f:
        BUNDLED = {k: set(v) for k, v in json.load(_f).items()}
except (OSError, ValueError):
    BUNDLED = {}


def parse_kinds(items):
    """{item: "equip" | "card" | "refine"} pelas descrições do iteminfo (em português)."""
    out = {}
    for item, info in items.items():
        if not isinstance(item, int) or not isinstance(info, dict):
            continue
        desc = info.get("identifiedDescriptionName") or {}
        lines = [_COLOR.sub("", desc[k]).strip() for k in sorted(k for k in desc if isinstance(k, int))
                 if isinstance(desc[k], str)]
        kind = None
        for line in lines:
            m = _TYPE.match(line)
            if m:
                t = m.group(1).strip().lower()
                if t.startswith("carta"):
                    kind = "card"
                elif not t.startswith(NOT_EQUIP):
                    kind = "equip"
                break
        if kind is None and any(line.startswith("Refinarias:") for line in lines):
            kind = "refine"
        if kind:
            out[item] = kind
    return out


def parse_heals(items):
    """Os itens que recuperam HP ou SP (poções, elixires, frutos...), pela descrição do jogo em português; fica de
    fora o que só regenera aos poucos ("a cada") ou num efeito de equipamento ("Ao ...")."""
    out = set()
    for item, info in items.items():
        if not isinstance(item, int) or not isinstance(info, dict):
            continue
        desc = info.get("identifiedDescriptionName") or {}
        for k in sorted(k for k in desc if isinstance(k, int)):
            line = _COLOR.sub("", desc[k]).strip() if isinstance(desc[k], str) else ""
            low = line.lower()
            if low.startswith("ao ") or "a cada" in low:
                continue
            if _HEAL.search(line):
                out.add(item)
                break
    return out


def parse_usable(items):
    """(os itens de usar, os que entre eles têm efeito que dura), pelas descrições do jogo. De usar é o que tem nome
    e não tem a linha "Tipo:" (equipamento, carta, visual, munição e ovo têm): poções, comidas, pergaminhos, caixas
    e também materiais. Com efeito que dura é o que fala de uma duração ou conjura uma skill: os consumíveis que
    vale acompanhar (cards.py)."""
    plain, timed = set(), set()
    for item, info in items.items():
        if not isinstance(item, int) or not isinstance(info, dict):
            continue
        name = info.get("identifiedDisplayName")
        if not isinstance(name, str) or not name.strip():
            continue
        desc = info.get("identifiedDescriptionName") or {}
        lines = [_COLOR.sub("", desc[k]).strip() for k in sorted(k for k in desc if isinstance(k, int))
                 if isinstance(desc[k], str)]
        if any(_ANY_TYPE.match(line) for line in lines):
            continue
        plain.add(item)
        if any(_TIMED.search(line) for line in lines):
            timed.add(item)
    return plain, timed


def kind(item, name=None):
    """Categoria do item ou None. name: nome em português, para quando o jogo não está instalado."""
    for key in ("mvpcard", "episode"):
        if item in BUNDLED.get(key, ()):
            return key
    try:
        import xp
        from_game = xp.GEAR.kinds.get(item)
    except ImportError:
        from_game = None
    if from_game in ("card", "equip"):
        return from_game
    for key in ("refine", "alch"):
        if item in BUNDLED.get(key, ()):
            return key
    if from_game:
        return from_game
    if name and name.startswith("Carta "):
        return "card"
    return None


def favorites_first(rows, favs, rest=None):
    """Linhas de drops com os favoritos no topo, na ordem em que foram marcados (o primeiro marcado primeiro);
    o resto na ordem de `rest` (chave de ordenação) ou na ordem que veio."""
    order = {item: i for i, item in enumerate(favs or [])}
    tail = len(order)
    if rest is None:
        return sorted(rows, key=lambda r: order.get(r["item"], tail))
    return sorted(rows, key=lambda r: (order.get(r["item"], tail), rest(r)))


def colors(cfg):
    """{categoria: cor ou None (sem cor)} com as escolhas da pessoa por cima das cores padrão."""
    saved = cfg.get("drop_colors") or {}
    out = {}
    for k in KINDS:
        v = saved.get(k, DEFAULT_COLORS[k])
        if v == "":                       # a pessoa escolheu "sem cor"
            out[k] = None
        else:
            out[k] = v if isinstance(v, str) and re.match(r"^#[0-9a-fA-F]{6}$", v) else DEFAULT_COLORS[k]
    return out


def color_of(item, cfg, name=None):
    k = kind(item, name)
    return colors(cfg).get(k) if k else None


def start():
    """Começa a ler as descrições do jogo (numa thread; xp.GEAR guarda as categorias)."""
    try:
        import xp
        xp.GEAR.start(xp._iteminfo_path())
    except ImportError:
        pass


def loading():
    try:
        import xp
        return xp.GEAR.loading
    except ImportError:
        return False
