# -*- coding: utf-8 -*-
"""Tabelas do jogo já digeridas, guardadas em disco ao lado da configuração.

Ler a lista de itens do jogo (iteminfo, 18 mil itens rodados numa mini-VM de Lua) leva mais de 1 s de
processamento, e as tabelas de nomes dos sprites mais uns décimos. Essas leituras rodam em segundo plano, mas em
Python uma thread ocupada segura a janela: abrir uma aba com ícones ou desenhos ficava lento por segundos. Aqui o
resultado é guardado num arquivo e só é refeito quando o arquivo do jogo muda (tamanho ou data); nas outras vezes
abre em centésimos de segundo.
"""

import json
import os
import threading

import i18n

VERSION = 1
ITEMS_FILE = "itens_do_jogo.json"
_LOCK = threading.Lock()
_ITEMS = {}                   # caminho do iteminfo -> o resumo dele já pronto (nesta execução)
_MARKS = {}                   # caminho do iteminfo -> o carimbo do arquivo quando esse resumo foi lido
VIS_V = 2                     # 2 (2026-12-10): `slots` traz também os visuais com ClassNum 0 (o desenho sai do nome)
USE_V = 2                     # 2 (2.4.0): `plain` são só os consumíveis de verdade, e `casts` os que conjuram uma skill


def _path(name):
    return os.path.join(os.path.dirname(i18n.config_path()), name)


def stamp(file):
    """O que identifica a versão de um arquivo do jogo: caminho, tamanho e data."""
    st = os.stat(file)
    return [os.path.normcase(os.path.abspath(file)), st.st_size, int(st.st_mtime)]


def stale(file, mark):
    """O arquivo do jogo mudou desde o carimbo `mark`? (False se não der para ver, ou sem carimbo.)"""
    try:
        return mark is not None and stamp(file) != mark
    except OSError:
        return False


def items_stale(info_path):
    """A lista de itens mudou depois que esta execução leu o resumo dela (o jogo atualizou com o programa aberto)?"""
    return stale(info_path, _MARKS.get(info_path))


def forget(info_path):
    """Esquece o resumo desta execução: o próximo pedido confere o arquivo do jogo de novo."""
    with _LOCK:
        _ITEMS.pop(info_path, None)
        _MARKS.pop(info_path, None)


def read_json(name):
    """Um arquivo .json do programa ao lado da configuração (None se não houver ou não abrir)."""
    try:
        with open(_path(name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def write_json(name, data):
    try:
        path = _path(name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = "%s.%d.tmp" % (path, threading.get_ident())
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, path)
    except OSError:
        pass


def load(name, mark):
    """O que foi guardado em `name` para a versão `mark` do arquivo do jogo, ou None."""
    try:
        with open(_path(name), encoding="utf-8") as f:
            d = json.load(f)
        return d["data"] if d.get("v") == VERSION and d.get("stamp") == mark else None
    except (OSError, ValueError, KeyError, AttributeError):
        return None


def save(name, mark, data):
    try:
        path = _path(name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = "%s.%d.tmp" % (path, threading.get_ident())
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"v": VERSION, "stamp": mark, "data": data}, f, ensure_ascii=False)
        os.replace(tmp, path)
    except OSError:
        pass


def items(info_path):
    """O resumo da lista de itens do jogo (System\\iteminfo_new.lub): dict(names, display, art, table, kinds,
    classnum, slots, heals (os itens de cura), plain (os consumíveis), timed (os com efeito que dura), casts (os que
    conjuram uma skill)), tudo por id do item. Lido uma vez só por execução (quem pedir ao mesmo tempo espera), e do disco
    enquanto o arquivo do jogo não mudar. Levanta OSError / ValueError se o arquivo não der para ler."""
    with _LOCK:
        got = _ITEMS.get(info_path)
        if got is not None:
            return got
        mark = stamp(info_path)
        raw = load(ITEMS_FILE, mark)
        if (raw is None or "heals" not in raw or raw.get("gear_v") != 3      # resumo de uma versão antiga: refaz
                or raw.get("vis_v") != VIS_V or raw.get("use_v") != USE_V):
            import itemkind
            import lub
            import visuals
            import xp
            with open(info_path, "rb") as f:
                tbl = lub.run(f.read()).get("tbl") or {}
            rows = [(i, v) for i, v in tbl.items() if isinstance(i, int) and isinstance(v, dict)]
            plain, timed, casts = itemkind.parse_usable(tbl)
            raw = dict(
                names={str(i): xp._norm(v.get("identifiedDisplayName")) for i, v in rows},
                display={str(i): " ".join(v["identifiedDisplayName"].split()) for i, v in rows
                         if isinstance(v.get("identifiedDisplayName"), str) and v["identifiedDisplayName"].strip()},
                art={str(i): v["identifiedResourceName"] for i, v in rows
                     if isinstance(v.get("identifiedResourceName"), str) and v["identifiedResourceName"]},
                table={str(i): [[pct, list(group) if group else None, event or False, [list(c) for c in cond]]
                                for pct, group, event, cond in entries]
                       for i, entries in xp.parse_gear(tbl).items()},
                gear_v=3,                     # 3 (2.0): as condições (refino, nível, grau) e a assinatura do evento
                kinds={str(i): k for i, k in itemkind.parse_kinds(tbl).items()},
                classnum={str(i): v["ClassNum"] for i, v in rows
                          if isinstance(v.get("ClassNum"), int) and v["ClassNum"] > 0},
                slots={str(i): s for i, s in visuals.slots_of(tbl).items()},
                vis_v=VIS_V,
                use_v=USE_V, plain=sorted(plain), timed=sorted(timed), casts=sorted(casts),
                heals=sorted(itemkind.parse_heals(tbl)))
            # o arquivo mudou enquanto era lido (o patch do jogo ainda gravava): vale para agora, mas não é guardado
            # (o carimbo de antes fica anotado e a vigia do jogo, gamewatch, manda ler de novo)
            if not stale(info_path, mark):
                save(ITEMS_FILE, mark, raw)
        _MARKS[info_path] = mark
        got = _ITEMS[info_path] = dict(
            names={int(i): v for i, v in raw["names"].items()},
            display={int(i): v for i, v in raw["display"].items()},
            art={int(i): v for i, v in raw["art"].items()},
            table={int(i): [(pct, tuple(group) if group else None, event or False, tuple(tuple(c) for c in cond))
                            for pct, group, event, cond in entries]
                   for i, entries in raw["table"].items()},
            kinds={int(i): k for i, k in raw["kinds"].items()},
            classnum={int(i): v for i, v in raw["classnum"].items()},
            slots={int(i): v for i, v in raw["slots"].items()},
            plain=frozenset(raw["plain"]), timed=frozenset(raw["timed"]), casts=frozenset(raw["casts"]),
            heals=set(raw["heals"]))
        return got
