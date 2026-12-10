# -*- coding: utf-8 -*-
"""Limpeza das sessões da captura de rede: a pasta não cresce para sempre.

Com a captura ligada, cada personagem rende perto de 10 MB por hora de jogo (o .rrf e o diário). A regra padrão:

  1. a sessão encerrada há mais de PACK_DAYS dias vira um .zip (o .rrf e o diário juntos: fica 4 a 5 vezes menor);
  2. o .zip com mais de KEEP_DAYS dias é apagado;
  3. se a pasta ainda passar de KEEP_MB, saem os .zip mais antigos até caber.

Os relatórios de teste (subpasta testes) são pequenos e nunca saem. Um .zip só é apagado depois que a sessão dele tem
relatório de teste (ou depois de ORPHAN_DAYS dias, para uma sessão que nunca rendeu relatório não segurar a pasta).
Nada é apagado nas outras regras: "compactar" só compacta, "nada" não mexe.
"""

import os
import time
import zipfile

PACK_DAYS = 2
KEEP_DAYS = 30
KEEP_MB = 2048
ORPHAN_DAYS = 60
POLICIES = ("padrao", "compactar", "nada")
OPEN_DIR = "abertas"          # onde uma sessão compactada é aberta de novo
JOURNAL = ".rede.jsonl"


def _mtime(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


def _size(path):
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def pack(path):
    """Junta a sessão `path` (.rrf) e o diário dela num .zip ao lado e tira os dois originais. Devolve o caminho do
    .zip, ou None se não deu (aí nada é tirado)."""
    side = path[:-4] + JOURNAL
    target = path[:-4] + ".zip"
    tmp = target + ".tmp"
    last = max(_mtime(path), _mtime(side))
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            z.write(path, os.path.basename(path))
            if os.path.exists(side):
                z.write(side, os.path.basename(side))
        with zipfile.ZipFile(tmp) as z:
            if z.testzip() is not None:
                raise OSError("zip estragado")
        os.replace(tmp, target)
        os.utime(target, (last, last))            # a idade do .zip é a da sessão
    except (OSError, zipfile.BadZipFile):
        try:
            os.remove(tmp)
        except OSError:
            pass
        return None
    for p in (path, side):
        try:
            os.remove(p)
        except OSError:
            pass
    return target


def unpack(zip_path, dest=None):
    """Abre de novo uma sessão compactada: extrai para a subpasta `abertas` e devolve o caminho do .rrf (ou None)."""
    dest = dest or os.path.join(os.path.dirname(zip_path), OPEN_DIR)
    try:
        os.makedirs(dest, exist_ok=True)
        with zipfile.ZipFile(zip_path) as z:
            names = [n for n in z.namelist() if os.path.basename(n) == n and n.lower().endswith((".rrf", JOURNAL))]
            for n in names:
                z.extract(n, dest)
        rrf = next((n for n in names if n.lower().endswith(".rrf")), None)
        return os.path.join(dest, rrf) if rrf else None
    except (OSError, zipfile.BadZipFile):
        return None


def folder_size(folder):
    """Bytes dos arquivos soltos da pasta das sessões (sem as subpastas)."""
    total = 0
    try:
        for name in os.listdir(folder):
            p = os.path.join(folder, name)
            if os.path.isfile(p):
                total += _size(p)
    except OSError:
        pass
    return total


def sweep(folder, policy="padrao", busy=(), now=None, has_report=None, log=None, tick=None):
    """Uma passada da limpeza na pasta das sessões. `busy`: sessões que estão sendo escritas ou mostradas (não se
    mexe nelas). `has_report(caminho da sessão)`: a sessão já tem relatório de teste? `tick()`: chamado depois de
    cada sessão compactada (quem chama segue dando sinal de vida no meio de uma limpeza longa). Devolve dict(packed,
    deleted, freed [bytes])."""
    res = dict(packed=0, deleted=0, freed=0)
    if policy not in POLICIES or policy == "nada" or not os.path.isdir(folder):
        return res
    now = now or time.time()
    log = log or (lambda text: None)
    busy = {os.path.normcase(p) for p in busy}
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return res
    # 1) compactar as sessões encerradas há mais de PACK_DAYS dias
    for name in names:
        if not name.lower().endswith(".rrf"):
            continue
        path = os.path.join(folder, name)
        if os.path.normcase(path) in busy:
            continue
        side = path[:-4] + JOURNAL
        if now - max(_mtime(path), _mtime(side)) < PACK_DAYS * 86400:
            continue
        before = _size(path) + _size(side)
        z = pack(path)
        if z:
            res["packed"] += 1
            res["freed"] += max(0, before - _size(z))
        if tick is not None:
            tick()
    # as sessões abertas de novo (abertas\): cópias, saem depois de um dia
    again = os.path.join(folder, OPEN_DIR)
    try:
        for name in os.listdir(again):
            p = os.path.join(again, name)
            if os.path.isfile(p) and os.path.normcase(p) not in busy and now - _mtime(p) > 86400:
                os.remove(p)
    except OSError:
        pass
    if policy != "padrao":
        if res["packed"]:
            log("limpeza: %d sessão(ões) compactada(s), %.1f MB a menos" % (res["packed"], res["freed"] / 1e6))
        return res
    # 2) apagar os .zip velhos; 3) e os mais antigos, até a pasta caber em KEEP_MB
    zips = sorted((_mtime(os.path.join(folder, n)), os.path.join(folder, n))
                  for n in os.listdir(folder) if n.lower().endswith(".zip"))

    def reported(zpath, age):
        return has_report is None or age > ORPHAN_DAYS * 86400 or has_report(zpath[:-4] + ".rrf")

    def drop(zpath):
        size = _size(zpath)
        try:
            os.remove(zpath)
        except OSError:
            return False
        res["deleted"] += 1
        res["freed"] += size
        return True
    left = []
    for mt, zpath in zips:
        age = now - mt
        if age > KEEP_DAYS * 86400 and reported(zpath, age) and drop(zpath):
            continue
        left.append((mt, zpath))
    total = folder_size(folder)
    for mt, zpath in left:
        if total <= KEEP_MB * (1 << 20):
            break
        size = _size(zpath)
        if reported(zpath, now - mt) and drop(zpath):
            total -= size
    if res["packed"] or res["deleted"]:
        log("limpeza: %d compactada(s), %d apagada(s), %.1f MB a menos" % (res["packed"], res["deleted"],
                                                                         res["freed"] / 1e6))
    return res
