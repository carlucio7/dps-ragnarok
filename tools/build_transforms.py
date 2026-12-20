"""Gera data/transforms.json: as transformações em monstro que uma carta ou um item dá ao atacar ou apanhar (o
status ACTIVE_MONSTER_TRANSFORM, que o jogo manda com o monstro), uma entrada por monstro, para cada uma ter o
acompanhamento dela nos efeitos acompanhados (cards.py; o usuário, 2026-12-15: "gere acompanhamentos específicos
para cada transformação").

De onde vem cada coisa:
  - quais transformações existem no jogo, de que item e por quantos segundos: das descrições dos itens do jogo
    instalado ("3% de chance de se transformar em Celia Alde por 6 segundos");
  - o monstro que o servidor manda em cada uma: da base pública do rAthena (db/re/item_db_*.yml e item_combos.yml,
    bonus_script "active_transform"), copiada em MOB abaixo pelo nome que a descrição usa. A descrição diz "Celia
    Alde" e o monstro é o 3242 (Feiticeira Celia), por isso o nome sozinho não basta;
  - sem o monstro na tabela, valem os monstros da base do programa com o mesmo nome (Nove Caudas, Bongun...).

Só ids e nomes do jogo saem daqui. A duração fica só como informação (a do contador é a que o jogo manda, ou a
medida em meter.TRANSFORM_MS).

uso: python tools/build_transforms.py PASTA_DO_JOGO
"""

import collections
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import itemping    # noqa: E402
import lub         # noqa: E402

OUT = os.path.join(ROOT, "data", "transforms.json")
_COLOR = re.compile(r"\^[0-9a-fA-F]{6}")
# "de chance de se transformar em Celia Alde por 6 segundos", "Se transforma em Deus Morroc por 5 segundos",
# "pequena chance de se transformar na Sombra da Guardiã por 3 segundos"
_INTO = re.compile(r"(?i)\bse transforma[r]?\s+(?:em|n[ao])\s+(?:um[a]?\s+)?([^.,;|]{2,40}?)\s+por\s+(\d+)\s+segundos?")

# nome da descrição -> o monstro que o servidor manda (rAthena, active_transform)
MOB = {
    "Celia Alde": 3242, "Chen Liu": 3243, "Alphoccio Basil": 3245, "Eremes Guile": 3220, "Margaretha Sorin": 3221,
    "Cecil Damon": 3222, "Howard Alt-Eisen": 3223, "Kathryne Keyron": 3224, "Seyren Windsor": 3225,
    "Randel Lawrence": 3240, "Howard Flamel Emul": 3241, "Gertie Wie": 3244, "Trentini": 3246,
    "Lady Branca": 1518, "Eddga": 1115, "Verme com Rosto": 2528, "Rainha Verme": 2529, "Piamette": 1930,
    "Chung E": 1519, "Fumacento": 1056, "Lunático": 1063, "Antonio": 1247, "Flor do Luar": 1150, "Grand Pere": 3073,
    "Sara Irine": 3190, "Golem": 1040, "Deus Morroc": 3097, "Ceifador Ankou": 3029, "Carniçal": 1036,
    "Monarca Lich": 3658, "Nasarin": 2449, "Naga": 1993,
    # o Chapéu de Dragão não está no rAthena: o monstro da base com o nome mais perto ("Sombra do Guardião")
    "Sombra da Guardiã": 3710,
}


def game_items(game):
    """{item: (nome, texto da descrição)} do iteminfo do jogo instalado."""
    path = next((os.path.join(game, "System", n) for n in ("iteminfo_new.lub", "itemInfo_new.lub", "iteminfo.lub")
                 if os.path.exists(os.path.join(game, "System", n))), None)
    if path is None:
        raise SystemExit("não achei o iteminfo em %s\\System" % game)
    with open(path, "rb") as fh:
        tbl = lub.run(fh.read()).get("tbl") or {}
    out = {}
    for item, info in tbl.items():
        if not isinstance(item, int) or not isinstance(info, dict):
            continue
        desc = info.get("identifiedDescriptionName") or {}
        lines = [_COLOR.sub("", desc[k]).strip() for k in sorted(k for k in desc if isinstance(k, int))
                 if isinstance(desc[k], str)]
        out[item] = (str(info.get("identifiedDisplayName") or ""), " ".join(lines))
    return out


def main(argv):
    if len(argv) < 2:
        raise SystemExit(__doc__)
    items = game_items(argv[1])
    with open(os.path.join(ROOT, "data", "monster.json"), encoding="utf-8") as fh:
        monsters = json.load(fh)
    by_name = collections.defaultdict(list)
    for k, m in monsters.items():
        if m.get("name"):
            by_name[itemping.norm(m["name"])].append(int(k))
    hint = {itemping.norm(n): mob for n, mob in MOB.items()}
    found = {}                   # nome normalizado -> dict(name, items, secs)
    for item, (_name, text) in sorted(items.items()):
        for m in _INTO.finditer(text):
            name = m.group(1).strip(" '\"[]")
            row = found.setdefault(itemping.norm(name), dict(name=name, items=[], secs=[]))
            if item not in row["items"]:
                row["items"].append(item)
            if int(m.group(2)) not in row["secs"]:
                row["secs"].append(int(m.group(2)))
    rows, taken, lost = [], {}, []
    # primeiro as que têm o monstro na tabela (o id delas é certo); depois as achadas só pelo nome
    for norm, row in sorted(found.items(), key=lambda kv: (kv[0] not in hint, kv[0])):
        same = sorted(by_name.get(norm, []))
        mob = hint.get(norm) or (same[0] if same else None)
        if mob is None:
            lost.append(row["name"])
            continue
        ids = [mob] + [i for i in same if i != mob and i not in taken]
        if mob in taken:
            print("  ! %s usa o monstro %d, que já é de %s: fica de fora" % (row["name"], mob, taken[mob]))
            continue
        for i in ids:
            taken[i] = row["name"]
        rows.append(dict(id=mob, ids=ids, name=row["name"], items=sorted(row["items"]), secs=sorted(row["secs"])))
    rows.sort(key=lambda r: itemping.norm(r["name"]))
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(dict(about="Transformações de carta ou item (ACTIVE_MONSTER_TRANSFORM): tools/build_transforms.py",
                       list=rows), fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    print("%d transformações em %s" % (len(rows), OUT))
    for r in rows:
        print("  %-22s monstro %-5d %-22s %s s  itens %s" % (r["name"], r["id"], r["ids"][1:] or "", r["secs"],
                                                           r["items"]))
    if lost:
        print("sem monstro conhecido (ficam de fora):", ", ".join(sorted(lost)))


if __name__ == "__main__":
    main(sys.argv)
