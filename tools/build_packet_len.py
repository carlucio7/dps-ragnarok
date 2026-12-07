# -*- coding: utf-8 -*-
"""Gera data/packet_len.json: o tamanho de cada pacote do jogo pelo id (para a captura de rede, netcap.py).

  python tools/build_packet_len.py --hercules packets2022_len_main.h [--replays PASTA] [--extra extra.json]

Fontes, da mais fraca para a mais forte:

  1. Hercules, src/common/packets/packets2022_len_main.h (GPL-3.0, a mesma licença deste programa): a tabela dos
     clientes de 2022, a última publicada. De cada pacote vale a linha mais nova.
  2. As gravações (.rrf) da pasta: cada registro do fluxo traz o tamanho do pacote, então dá para medir. Um id com
     um tamanho só é fixo; com vários, e o u16 do próprio pacote dizendo o tamanho todas as vezes, é variável.
     Em 2026-12 (430 gravações, 22 milhões de registros, 211 tipos de pacote) tudo bateu com o Hercules; só o
     0x0bc9 é mais novo que a tabela dele.
  3. `--extra`: {"0acb": 12, ...} com o que as capturas de rede mostraram e o replay não guarda.

O 0x08ae fica de fora: é o diário de cliques que o próprio cliente escreve no replay, não vem da rede.

O que o jogo ENVIA usa a mesma tabela com duas diferenças medidas nas capturas do ROLatam (2026-11, cinco capturas
do Wireshark, 74 mil pacotes enviados): cada pacote leva 1 byte a mais no fim (`cz_trailer`, uma conferência do
cliente que a captura só pula) e o 0x00a7 (usar item) tem 8 bytes, não 9 (`cz`).

`recorded`: os ids que o gravador do jogo escreve no .rrf. Na exportação "como o jogo grava" só eles ficam.
"""

import argparse
import collections
import glob
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import rrf  # noqa: E402

CLIENT_ONLY = {0x08AE}
CZ = {0x00A7: 8}              # jogo -> servidor: ids com tamanho diferente do da tabela
CZ_TRAILER = 1                # ...e bytes a mais no fim de cada pacote enviado


def hercules(path):
    out = {}
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    for block in text.split("// Packet:")[1:]:
        m = re.search(r"packetLen\((0x[0-9a-fA-F]+),\s*(-?\d+)\)", block)
        if m:
            out[int(m.group(1), 16)] = int(m.group(2))
    return out


def replays(folder):
    """{id: (tamanho ou -1, registros)} medido nas gravações da pasta."""
    lens = collections.defaultdict(collections.Counter)
    var_ok = collections.Counter()
    recorded = set()
    up = struct.unpack_from
    files = sorted(glob.glob(os.path.join(folder, "*.rrf")))
    for path in files:
        try:
            with open(path, "rb") as f:
                buf = f.read()
            h = rrf.Header(buf)
        except (OSError, ValueError):
            continue
        if not h.stream_offset:
            continue
        k1 = int.from_bytes(h.keys.stream(1), "little")
        pos, n = h.stream_offset, len(buf)
        while pos + 10 <= n:
            ln = up("<H", buf, pos + 8)[0]
            end = pos + 10 + ln
            if end > n:
                break
            if ln >= 4:
                w = up("<I", buf, pos + 10)[0] ^ k1
                pid = w & 0xFFFF
                if (w >> 16) == ln:
                    var_ok[pid] += 1
                lens[pid][ln] += 1
            elif ln >= 2:
                lens[up("<H", buf, pos + 10)[0]][ln] += 1
            pos = end
    out = {}
    for pid, seen in lens.items():
        n = sum(seen.values())
        recorded.add(pid)
        if len(seen) > 1:
            if var_ok[pid] == n:
                out[pid] = (-1, n)
            # tamanhos diferentes sem o u16 bater: não é pacote de rede (0x08ae); fica de fora
        elif var_ok[pid] == n and next(iter(seen)) >= 4:
            out[pid] = (None, n)                  # um tamanho só e o u16 bate: fixo ou variável, não dá para dizer
        else:
            out[pid] = (next(iter(seen)), n)
    return out, len(files), recorded


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hercules", required=True)
    ap.add_argument("--replays")
    ap.add_argument("--extra")
    ap.add_argument("--out", default=os.path.join(HERE, "data", "packet_len.json"))
    a = ap.parse_args()
    table = hercules(a.hercules)
    base = len(table)
    recorded = set()
    notes = ["Hercules packets2022_len_main.h: %d" % base]
    if a.replays:
        seen, nfiles, recorded = replays(a.replays)
        added = changed = 0
        for pid, (size, _n) in sorted(seen.items()):
            if pid in CLIENT_ONLY:
                continue
            if size is None:
                if pid not in table:
                    print("  %04x: um tamanho só e o u16 bate; fora do Hercules, fica como variável" % pid)
                    table[pid] = -1
                    added += 1
                continue
            if pid not in table:
                added += 1
                print("  %04x: novo, %d" % (pid, size))
            elif table[pid] != size:
                changed += 1
                print("  %04x: Hercules %d, gravações %d" % (pid, table[pid], size))
            table[pid] = size
        notes.append("gravações: %d arquivos, %d tipos (%d novos, %d diferentes)" % (nfiles, len(seen), added, changed))
    if a.extra:
        with open(a.extra, "r", encoding="utf-8") as f:
            extra = json.load(f)
        for k, v in extra.items():
            pid = int(k, 16)
            if table.get(pid) != int(v):
                print("  %04x: extra %d (antes %s)" % (pid, int(v), table.get(pid)))
            table[pid] = int(v)
        notes.append("capturas de rede: %d" % len(extra))
    for pid in CLIENT_ONLY:
        table.pop(pid, None)
    data = {"version": 1, "source": "; ".join(notes),
            "cz_trailer": CZ_TRAILER, "cz": {"%04x" % pid: CZ[pid] for pid in sorted(CZ)},
            "recorded": ["%04x" % pid for pid in sorted(recorded)],
            "len": {"%04x" % pid: table[pid] for pid in sorted(table)}}
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=0, separators=(",", ":"))
    print("%s: %d pacotes (%s)" % (a.out, len(table), "; ".join(notes)))


if __name__ == "__main__":
    main()
