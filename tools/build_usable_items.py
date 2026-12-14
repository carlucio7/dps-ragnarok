"""Gera data/usable_items.json: os itens de usar que a descrição do jogo não deixa reconhecer (para a lista de
consumíveis dos efeitos acompanhados, cards.py; o resto vem da própria descrição, em itemkind.parse_usable).

  use:   itens que alguém à vista usou (o aviso 0x01c8) nas gravações das pastas dadas: o que o servidor aceita
         como item de usar, mesmo quando a descrição não fala de efeito nenhum (a Aloe Vera). Soma com o que já
         estava no arquivo (cada pasta de gravações acrescenta). As caixas que entram aqui saem em itemkind.
  spent: itens que uma skill gasta, pelas descrições das skills do jogo ("Consome 2 Ácido Álgido.",
         "Consome 1 Gema Azul."), com o nome achado na lista de itens do jogo em português.

Só ids de itens saem daqui: nada das gravações (nomes, mapas, personagens) vai para o arquivo.

uso: python tools/build_usable_items.py PASTA_DO_JOGO [PASTA_DE_GRAVAÇÕES ...]
"""

import collections
import json
import os
import re
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import clientdata  # noqa: E402
import itemping    # noqa: E402
import lub         # noqa: E402
import rrf         # noqa: E402

OUT = os.path.join(ROOT, "data", "usable_items.json")
_COLOR = re.compile(r"\^[0-9a-fA-F]{6}")
_TAGS = re.compile(r"^(?:\s*\[[^\]]*\]\s*)+")
# "Consome 2 Ácido Álgido.", "Consome 1 Frasco de Fogo Grego e 1 Frasco de Ácido."
_SPENDS = re.compile(r"(?i)\b(?:consome|requer|gasta)\s+((?:\d+x?\s+)[^.]{2,80})\.")
_PART = re.compile(r"(?i)(\d+)x?\s+(?:unidades? de\s+)?(.+)$")


def recordings(folders):
    """(itens que alguém usou, quantas gravações lidas)."""
    want = {rrf.P_ITEM_USE}
    used = set()
    files = []
    for folder in folders:
        for root, _dirs, names in os.walk(folder):
            files += [os.path.join(root, n) for n in names if n.lower().endswith(".rrf")]
    read = 0
    for path in files:
        try:
            with open(path, "rb") as fh:
                buf = fh.read()
            h = rrf.Header(buf)
            if not h.stream_offset or h.stream_offset > len(buf):
                continue
            for _t, _pid, d in rrf.StreamReader(h.keys, want).feed(buf[h.stream_offset:]):
                r = rrf.parse_item_use(d)
                if r is not None and r[3] and 0 < r[1] < 5000000:
                    used.add(r[1])
            read += 1
        except (OSError, ValueError, struct.error, IndexError):
            continue
    return used, read


def _singular(norm):
    """"armadilhas especiais" -> "armadilha especial" (o bastante para os nomes das descrições das skills)."""
    words = []
    for w in norm.split():
        if w.endswith("ais") and len(w) > 4:
            w = w[:-3] + "al"
        elif w.endswith("s") and len(w) > 3:
            w = w[:-1]
        words.append(w)
    return " ".join(words)


def spent(game):
    """Os itens que alguma skill gasta, pelas descrições das skills do jogo instalado em `game`."""
    grf = os.path.join(game, "data.grf")
    path = clientdata.LUA + "skillinfoz\\skilldescript.lub"
    raw = clientdata.grf_files(grf, [path]).get(path.lower())
    if not raw:
        return set()
    with open(os.path.join(game, clientdata.ITEM_FILES["pt"]), "rb") as f:
        tbl = lub.run(f.read()).get("tbl") or {}
    by_name = collections.defaultdict(set)
    for item, info in tbl.items():
        name = info.get("identifiedDisplayName") if isinstance(info, dict) else None
        if isinstance(item, int) and isinstance(name, str) and name.strip():
            by_name[itemping.norm(_TAGS.sub("", name))].add(item)
    out = set()
    for text in (lub.run(raw).get("SKILL_DESCRIPT") or {}).values():
        if not isinstance(text, dict):
            continue
        whole = " ".join(_COLOR.sub("", x).strip() for x in text.values() if isinstance(x, str))
        for m in _SPENDS.finditer(whole):
            for part in re.split(r"\s+(?:e|ou)\s+|,\s*", m.group(1)):
                mm = _PART.match(part.strip())
                if not mm:
                    continue
                norm = itemping.norm(mm.group(2))
                out |= by_name.get(norm) or by_name.get(_singular(norm)) or set()
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    try:
        with open(OUT, encoding="utf-8") as f:
            old = json.load(f)
    except (OSError, ValueError):
        old = {}
    use, read = recordings(sys.argv[2:])
    use |= set(old.get("use") or ())
    gone = spent(sys.argv[1]) or set(old.get("spent") or ())
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"use": sorted(use), "spent": sorted(gone)}, f, separators=(",", ":"))
        f.write("\n")
    print("%d gravações lidas · %d itens usados · %d itens gastos por skill -> %s" % (read, len(use), len(gone), OUT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
