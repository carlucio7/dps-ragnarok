# -*- coding: utf-8 -*-
"""Escreve um .rrf (o formato de replay do jogo, versão 0.05) a partir de pacotes que vieram de outro lugar: a
captura de rede (netsession.py) ou uma captura do Wireshark convertida.

O arquivo sai com a mesma estrutura dos que o jogo grava, conferida em 430 gravações do ROLatam (2026-12): os 100
bytes de texto, a data (que dá a chave da ofuscação), a tabela de 26 containers, os 20 containers na mesma ordem
(24, 3, 4, 6, 7, 8, 9, 10, 12, 13, 22, 18, 15, 16, 17, 23, 20, 19, 21, 2) com a mesma lista de chunks, e por fim o
fluxo de pacotes, que cresce. O que se sabe do personagem entra nos campos certos; o que a rede não conta (atalhos,
missões, amigos, janelas...) fica vazio ou com o valor que o jogo usa quando não há nada.

Lido por: o próprio Replay Master (rrf.py), o rrfparser (o leitor do Ragna Recap) e o jogo (o usuário testou em
2026-12: a cópia "como o jogo grava" abre). O formato dos campos que ficam vazios foi deduzido, não documentado.

Cada registro do fluxo leva o contador de quadros do jogo (FPS). A rede não tem isso: vai 0 em todos, e quem lê
sabe que não há FPS (rrf.StreamReader.has_frames).
"""

import os
import struct
import time

import rrf

HEAD = (b"<< Ragnarok Replay File Version 0.05 >>\r" + b"\n \xa1\xd8 Do not modify file! " + b"\0" * 30 +
        b"\r\n\0\0\0" + b"\x05GAR")
assert len(HEAD) == 0x68
SLOTS = 26
FIRST = rrf.FIRST_CONTAINER           # 0x174: onde começa o primeiro container
ORDER = (24, 3, 4, 6, 7, 8, 9, 10, 12, 13, 22, 18, 15, 16, 17, 23, 20, 19, 21, 2)
ITEM_RECORD = 221
STD_SLOTS = (0x1, 0x2, 0x4, 0x8, 0x10, 0x20, 0x40, 0x80, 0x100, 0x200)
VIS_SLOTS = (0x1000, 0x20000, 0x2000, 0x100000, 0x10000, 0x40000, 0x80000, 0x200000, 0x400, 0x800)

# os pacotes que o jogo escreve no começo de toda gravação (tempo 0): propriedades do mapa e as listas de skills
# (do personagem, do homúnculo e do mercenário). Vazios quando a captura não viu
START_PACKETS = (0x099B, 0x01D6, 0x010F, 0x0235, 0x029D)


def _i(v):
    return struct.pack("<I", int(v) & 0xFFFFFFFF)          # os mesmos 4 bytes, com ou sem sinal


def _q(v):
    return struct.pack("<q", int(v))


def _chunk(cid, data=b""):
    return struct.pack("<hi", cid, len(data)) + data


def _text(s, size=None, encoding="cp1252"):
    """Texto como o jogo guarda (cp1252 no ROLatam), com o tamanho fixo quando há."""
    if isinstance(s, bytes):
        raw = s
    else:
        try:
            raw = (s or "").encode(encoding)
        except UnicodeEncodeError:
            raw = (s or "").encode("utf-8", "replace")
    if size is None:
        return raw
    return raw[:size - 1].ljust(size, b"\0")


def item_record(index=0, item_id=0, qty=0, kind=0, location=0, wear=0, refine=0, grade=0, cards=(), options=(),
                view=0, identified=1):
    """Um item no formato do container 8 (221 bytes): a cadeia de campos marca u16 | tamanho u32 | valor.
    `index` é a posição na bolsa como o servidor numera (a do pacote, que começa em 2)."""
    cards = (list(cards) + [0, 0, 0, 0])[:4]
    opts = b"".join(struct.pack("<HhB", o[0], o[1], o[2] if len(o) > 2 else 0) for o in list(options)[:5])
    f = lambda tag, data: struct.pack("<HI", tag, len(data)) + data  # noqa: E731
    out = (f(0x119, b"") + f(0x11B, _i(kind)) + f(0x11D, _i(index)) + f(0x11C, _i(location)) + f(0x11E, _i(wear)) +
           f(0x11F, _i(qty)) + f(0x120, _i(0)) + f(0x121, _i(0)) + f(0x122, b"".join(_i(x) for x in cards)) +
           f(0x123, _i(item_id)) + f(0x124, b"") + f(0x125, bytes([1 if identified else 0])) + f(0x126, b"\0") +
           f(0x127, _i(refine)) + f(0x128, b"\0\0") + f(0x129, _i(0)) + f(0x12A, _i(view)) +
           f(0x12B, struct.pack("<H", int(grade) & 0xFFFF)) + f(0x12C, _i(len(list(options)[:5]))) +
           f(0x12D, opts.ljust(25, b"\0")) + f(0x11A, b""))
    assert len(out) == ITEM_RECORD
    return out


def party_record(aid, name, map_name="", gid=0, leader=False, online=True, color=0):
    """Um membro do grupo no formato do container 7 (bloco 4015)."""
    f = lambda tag, data: struct.pack("<Hi", tag, len(data)) + data  # noqa: E731
    where = _text(map_name)
    if where and not where.lower().endswith((b".rsw", b".gat")):
        where += b".rsw"
    return (f(0xFB, b"") + f(0xFD, _i(1)) + f(0xFE, struct.pack("<I", aid)) + f(0xFF, struct.pack("<I", gid)) +
            f(0x102, _i(0 if leader else 1)) + f(0x103, _i(0 if online else 1)) + f(0x104, struct.pack("<I", color)) +
            f(0x100, _text(name)) + f(0x101, where) + f(0xFC, b""))


# os campos da sessão (container 3): id -> tamanho, quando não é 4
_SESSION_SIZES = {1015: 8, 1018: 8, 1061: 8, 1081: 24, 1082: 1, 1085: 1, 1097: 0, 1098: 1}
# o que o jogo põe quando não há nada (igual nas 430 gravações) ou o valor mais comum
_SESSION_DEFAULTS = {1013: 1088570928, 1052: 150, 1083: -1, 1084: -1, 1087: 100, 1098: 1}
_SESSION_FIELDS = {"aid": 1010, "gid": 1011, "job": 1014, "base_exp": 1015, "base_level": 1016, "next_exp": 1018,
                   "job_level": 1019, "option": 1070, "party_exp": 1094, "party_item": 1095}
_SESSION_FIELDS.update({k: v for k, v in rrf.LOOK_CHUNKS})
_SESSION_FIELDS.update(rrf.SESSION_STATS)
_SESSION_NEED = {"str": 1030, "agi": 1031, "vit": 1032, "int": 1033, "dex": 1034, "luk": 1035}

_COMPANION_SIZES = {5102: 32, 5119: 8, 5120: 8, 5202: 32, 5303: 32}
_COMPANION_DEFAULTS = {5111: -1, 5112: 1, 5114: 999999, 5116: 999999, 5117: 100, 5120: 999999, 5121: 100, 5122: 100,
                       5212: 999999, 5213: -1, 5214: 1, 5216: 999999, 5305: -1, 5309: -1, 5401: -1}


def _fields(first, last, sizes=None, defaults=None, values=None):
    """Os chunks de `first` a `last`, cada um com o seu tamanho e valor."""
    sizes, defaults, values = sizes or {}, defaults or {}, values or {}
    out = []
    for cid in range(first, last + 1):
        size = sizes.get(cid, 4)
        v = values.get(cid, defaults.get(cid, 0))
        if isinstance(v, (bytes, bytearray)):
            data = bytes(v) if size == 0 else bytes(v)[:size].ljust(size, b"\0")
        elif size == 8:
            data = _q(v)
        elif size == 4:
            data = struct.pack("<I", int(v) & 0xFFFFFFFF)
        elif size == 1:
            data = bytes([int(v) & 0xFF])
        else:
            data = b"\0" * size
        out.append(_chunk(cid, data))
    return b"".join(out)


def export_like_game(src, dst, recorded):
    """Copia o .rrf `src` para `dst` deixando no fluxo só os tipos de pacote que o gravador do jogo escreve
    (`recorded`): sai o que só a rede traz (XP, nomes pedidos, avisos). O cabeçalho vai igual, com a duração, o
    número de registros e o tamanho do arquivo acertados. Devolve (registros mantidos, tirados)."""
    with open(src, "rb") as f:
        buf = f.read()
    h = rrf.Header(buf)
    if not h.stream_offset:
        raise ValueError("replay sem fluxo de pacotes")
    k1 = int.from_bytes(h.keys.stream(1), "little")
    out = bytearray(buf[:h.stream_offset])
    pos, n = h.stream_offset, len(buf)
    kept = dropped = last_t = 0
    up = struct.unpack_from
    while pos + 10 <= n:
        _rid, t, ln = up("<iiH", buf, pos)
        end = pos + 10 + ln
        if end > n:
            break
        pid = ((up("<I", buf, pos + 10)[0] ^ k1) & 0xFFFF) if ln >= 4 else (up("<H", buf, pos + 10)[0] if ln >= 2 else -1)
        if pid in recorded:
            out += buf[pos:end]
            kept += 1
            last_t = t
        else:
            dropped += 1
        pos = end
    for ctype, ln, off in h.containers:
        if ctype != rrf.CT_REPLAY_DATA or ln <= 0:
            continue
        body = bytearray(rrf.decrypt(bytes(out[off:off + ln]), h.keys))
        p = 0
        while p + 6 <= ln:
            cid, clen = struct.unpack_from("<hi", body, p)
            if clen < 0 or p + 6 + clen > ln:
                break
            if clen == 4 and cid in (970, 971, 972):
                struct.pack_into("<i", body, p + 6, {970: last_t, 971: kept, 972: len(out)}[cid])
            p += 6 + clen
        out[off:off + ln] = rrf.decrypt(bytes(body), h.keys)
    with open(dst, "wb") as f:
        f.write(out)
    return kept, dropped


class RrfWriter:
    """Um .rrf sendo escrito. `info` (tudo opcional, fora o aid):

      aid, gid, name, map, x, y, sex, job, base_level, job_level, base_exp, next_exp, option, party_exp,
      party_item, map_type, hair, weapon, shield, cloth_color, hair_color, low, top, mid, robe,
      stats {str.. luk, aspd, atk...}, need {str..luk}, bonus {str..luk}, hp, maxhp, sp, maxsp, server,
      party_name, party [dict(aid, name, map, gid, leader, online)], items [item_record...] (a bolsa),
      worn [item_record...], statuses [(efst, total ms, restante ms)], start_packets {id: bytes}

    `packet(t_ms, dados)` acrescenta um pacote ao fluxo; `flush()` passa para o disco; `update(**info)` reescreve
    os dois blocos de tamanho fixo (sessão e dados da gravação) quando se descobre mais; `close()` fecha a conta
    (duração, número de registros e tamanho do arquivo, como o jogo faz ao parar de gravar)."""

    def __init__(self, path, when=None, **info):
        self.path = path
        when = when or time.localtime()
        self.when = tuple(when[:6])
        self.keys = rrf.Keys(*self.when)
        self.info = dict(info)
        self.records = 0
        self.last_t = 0
        self._pending = []
        self._offsets = {}            # tipo do container -> (offset, tamanho)
        body = self._build()
        self.f = open(path, "w+b")
        self.f.write(body)
        self.stream_offset = len(body)
        self.size = len(body)
        for pid in START_PACKETS:
            self.packet(0, (self.info.get("start_packets") or {}).get(pid) or self._empty_start(pid))
        self.flush()

    # --- o cabeçalho ---------------------------------------------------------

    @staticmethod
    def _empty_start(pid):
        if pid == 0x099B:
            return struct.pack("<HHI", pid, 0, 0)
        if pid == 0x01D6:
            return struct.pack("<HH", pid, 0)
        return struct.pack("<HH", pid, 4)                 # lista vazia

    def _enc(self, body):
        return rrf.decrypt(body, self.keys)               # XOR: cifrar e decifrar são a mesma conta

    def _session(self):
        info = self.info
        vals = {}
        for key, cid in _SESSION_FIELDS.items():
            if info.get(key) is not None:
                vals[cid] = info[key]
        for key in ("base_exp", "next_exp"):      # ainda não se sabe: -1, que o leitor entende como "sem valor"
            if info.get(key) is None:
                vals[_SESSION_FIELDS[key]] = -1
        for key, cid in rrf.SESSION_STATS.items():
            if (info.get("stats") or {}).get(key) is not None:
                vals[cid] = info["stats"][key]
        for key, cid in _SESSION_NEED.items():
            if (info.get("need") or {}).get(key) is not None:
                vals[cid] = info["need"][key]
        if info.get("guild"):
            vals[1081] = _text(info["guild"], 24)
        return _chunk(1000) + _fields(1010, 1099, _SESSION_SIZES, _SESSION_DEFAULTS, vals) + _chunk(1001)

    def _session2(self):
        info = self.info
        vals = {}
        for key, cid in rrf.SESSION2_BONUS.items():
            if (info.get("bonus") or {}).get(key) is not None:
                vals[cid] = info["bonus"][key]
        for key, cid in (("hp", 2029), ("maxhp", 2030), ("sp", 2031), ("maxsp", 2032)):
            if info.get(key) is not None:
                vals[cid] = info[key]
        sizes = {2024: 48, 2025: 48, 2026: 48, 2027: 48, 2028: 48}
        return (_chunk(2000) + _fields(2010, 2037, sizes, {2016: 1}, vals) + _chunk(2038, _text(info.get("server") or "")) +
                _chunk(2052, _i(0)) + _chunk(2001))

    def _replay_data(self):
        info = self.info
        size = getattr(self, "size", 0)
        return (_chunk(950) + _chunk(961, _i(12)) + _chunk(962, _i(0)) + _chunk(963, _i(1 if info.get("sex", 1) else 0)) +
                _chunk(964, _text(info.get("name") or "", 64)) + _chunk(965, _text(info.get("map") or "", 20)) +
                _chunk(966, _i(info.get("map_type") or 0)) + _chunk(967, _i(info.get("x") or 0)) +
                _chunk(968, _i(info.get("y") or 0)) + _chunk(969, _i(0)) + _chunk(970, _i(self.last_t)) +
                _chunk(971, _i(self.records)) + _chunk(972, _i(size)) + _chunk(973, b"\x01" * 30) +
                _chunk(960, b"\x05GAR") + _chunk(951))

    def _container(self, ctype):
        info = self.info
        if ctype == 24:
            vals = {8009: -1, 8010: -1, 8020: -1}
            body = _chunk(8000)
            for cid in (8002, 8003, 8004, 8005, 8009, 8010, 8011, 8013, 8014, 8016, 8017, 8018, 8019, 8020, 8023, 8012):
                one = cid in (8002, 8003, 8004, 8011, 8017, 8019, 8023)
                v = vals.get(cid, 0)
                body += _chunk(cid, bytes([v & 0xFF]) if one else struct.pack("<I", v & 0xFFFFFFFF))
            return body + _chunk(8001)
        if ctype == 3:
            return self._session()
        if ctype == 4:
            return self._session2()
        if ctype == 6:
            return _chunk(3500) + _chunk(3502, _i(51)) + _chunk(3510, _i(0)) + _chunk(3501)
        if ctype == 7:
            members = b"".join(party_record(**m) for m in info.get("party") or ())
            return (_chunk(4000) + _chunk(4010, b"\0") + _chunk(4011, _i(0)) + _chunk(4012, _i(1 if members else 0)) +
                    _chunk(4013, _text(info.get("party_name") or "")) + _chunk(4014) + _chunk(4015, members) +
                    _chunk(4016) + _chunk(4001))
        if ctype == 8:
            # 4510: a bolsa (só o que não está vestido). 4601: as dez casas do equipamento, na ordem dos bits da
            # posição; 4603: visual e sombrio; 4602 e 4604: o segundo conjunto (troca rápida); 4605 e 4606: outros.
            # Um item de duas mãos aparece nas duas casas. `worn`: {máscara de onde está vestido: registro}
            bag = b"".join(info.get("items") or ())
            worn = info.get("worn") or {}
            empty = item_record(identified=0)
            sets = []
            for order in (STD_SLOTS, (), VIS_SLOTS, (), (), ()):
                sets.append(b"".join(next((rec for mask, rec in worn.items() if mask & bit), empty)
                                     for bit in order) if order else empty * 10)
            body = _chunk(4500) + _chunk(4701, _i(0)) + _chunk(4702, _i(0)) + _chunk(4510, bag)
            for cid in range(4511, 4523):
                body += _chunk(cid)
            for k, part in enumerate(sets):
                body += _chunk(4601 + k, part)
            return body + _chunk(4501)
        if ctype == 9:
            return (_chunk(5000) + _fields(5101, 5134, _COMPANION_SIZES, _COMPANION_DEFAULTS) +
                    _fields(5201, 5229, _COMPANION_SIZES, _COMPANION_DEFAULTS) +
                    _fields(5301, 5310, _COMPANION_SIZES, _COMPANION_DEFAULTS) +
                    _fields(5401, 5405, None, _COMPANION_DEFAULTS) + _chunk(5001))
        if ctype == 10:
            return (_chunk(5500) + _fields(5510, 5514) + _chunk(5515) + _fields(5516, 5518) + _chunk(5501))
        if ctype == 12:
            return _chunk(6500) + _chunk(6512, b"\0") + _chunk(6501)
        if ctype == 13:
            return _chunk(7000) + _chunk(7100, b"\0" * 252) + _chunk(7101, b"\0" * 14) + _chunk(7001)
        if ctype == 22:
            return _chunk(13000) + _chunk(13003, _i(0)) + _chunk(13004, _i(0)) + _chunk(13005, _i(0)) + _chunk(13001)
        if ctype == 18:
            body = _chunk(19000)
            for efst, total, left in info.get("statuses") or ():
                body += _chunk(19011, _i(efst) + _i(left) + b"\0" * 12 + _i(total) + _i(left))
            return body + _chunk(19001)
        if ctype == 15:
            body = _chunk(10000)
            for d in info.get("entities") or ():          # pacotes 0x0857 já prontos
                body += _chunk(210, d)
            return body + _chunk(10001)
        if ctype == 16:
            return _chunk(15000) + _chunk(15001)
        if ctype == 17:
            return _chunk(17000) + _chunk(17001)
        if ctype == 23:
            return _chunk(14000) + _chunk(14011, _i(0)) + _chunk(14001)
        if ctype == 20:
            return _chunk(25000) + _chunk(25010, _i(1)) + _chunk(25001)
        if ctype == 19:
            return _chunk(20000) + _chunk(20407) + _chunk(20001)
        if ctype == 21:
            return _chunk(26000) + _chunk(26001)
        if ctype == 2:
            return self._replay_data()
        raise ValueError(ctype)

    def _build(self):
        y, mo, d, h, mi, s = self.when
        head = HEAD + struct.pack("<hBBBBBB", y, mo, d, 0, h, mi, s)
        bodies = []
        pos = FIRST
        for ctype in ORDER:
            body = self._container(ctype)
            self._offsets[ctype] = (pos, len(body))
            bodies.append(self._enc(body))
            pos += len(body)
        table = bytearray(SLOTS * rrf.DESC_SIZE)
        for ctype, (off, ln) in self._offsets.items():
            struct.pack_into("<Hii", table, ctype * rrf.DESC_SIZE, ctype, ln, off)
        struct.pack_into("<Hii", table, rrf.CT_PACKET_STREAM * rrf.DESC_SIZE, rrf.CT_PACKET_STREAM, 0, pos)
        struct.pack_into("<Hii", table, 25 * rrf.DESC_SIZE, 111, 0, 0)
        out = head + bytes(table) + b"".join(bodies)
        assert len(head) + len(table) == FIRST and len(out) == pos
        return out

    # --- o fluxo -------------------------------------------------------------

    def packet(self, t, data, frame=0):
        """Um pacote (os bytes como vieram do servidor) no instante `t` (ms desde o começo)."""
        t = max(int(t), self.last_t)
        self.last_t = t
        self._pending.append(struct.pack("<iiH", frame, t, len(data)) + self._enc(data))
        self.records += 1

    def flush(self):
        if self._pending and self.f is not None:
            data = b"".join(self._pending)
            self._pending = []
            self.f.seek(0, os.SEEK_END)
            self.f.write(data)
            self.f.flush()
            self.size += len(data)

    def update(self, **info):
        """Mais informação sobre o personagem chegou: reescreve a sessão e os dados da gravação no lugar (os dois
        têm tamanho fixo). O que tem tamanho livre (bolsa, grupo) só entra na criação do arquivo."""
        self.info.update(info)
        self._rewrite()

    def _rewrite(self):
        if self.f is None:
            return
        self.flush()
        for ctype in (rrf.CT_SESSION, rrf.CT_SESSION2, rrf.CT_REPLAY_DATA):
            off, ln = self._offsets[ctype]
            body = self._container(ctype)
            if len(body) != ln:
                continue                                  # mudou de tamanho (nome do servidor): fica como estava
            self.f.seek(off)
            self.f.write(self._enc(body))
        self.f.flush()

    def close(self):
        if self.f is None:
            return
        self._rewrite()
        self.f.close()
        self.f = None
