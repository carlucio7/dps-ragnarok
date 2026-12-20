# -*- coding: utf-8 -*-
"""Sons curtos gerados na hora (WAV 16 bits mono), para os avisos dos efeitos acompanhados.

Cada som tem um desenho próprio (um toque, dois, três, subindo, descendo, varrendo...), para dar para reconhecer
de ouvido qual efeito avisou mesmo com vários na lista; o tom (grave, médio, agudo, bem agudo) muda a altura de
qualquer um deles. Nada é lido do disco: o som sai das contas abaixo e fica guardado depois da primeira vez.
"""

import array
import math
import os
import random
import struct
import sys
import threading
import time

RATE = 22050
BASE_HZ = 990.0               # o tom "médio"; os outros tons multiplicam isto (os mesmos do aviso de item)
TONE_MULT = {"grave": 660.0 / BASE_HZ, "medio": 1.0, "agudo": 1480.0 / BASE_HZ, "bem agudo": 2090.0 / BASE_HZ}
DEFAULT = "sino"

# (chave, nome, notas). Nota: (fator da frequência, início s, duração s, timbre[, fator final]); o timbre "sino"
# soa e some aos poucos, "bipe" é reto, "varre" desliza até o fator final, "tambor" é grave com um pouco de ruído,
# "estalo" é um clique curto.
SOUNDS = [
    ("sino", "Sino", [(1.0, 0.0, 0.34, "sino")]),
    ("bipe", "Bipe", [(1.0, 0.0, 0.13, "bipe")]),
    ("bipe2", "Bipe duplo", [(1.0, 0.0, 0.09, "bipe"), (1.0, 0.14, 0.09, "bipe")]),
    ("bipe3", "Bipe triplo", [(1.0, 0.0, 0.07, "bipe"), (1.0, 0.11, 0.07, "bipe"), (1.0, 0.22, 0.07, "bipe")]),
    ("dingdong", "Ding-dong", [(1.26, 0.0, 0.32, "sino"), (1.0, 0.22, 0.42, "sino")]),
    ("sobe", "Subindo", [(1.0, 0.0, 0.12, "bipe"), (1.26, 0.11, 0.12, "bipe"), (1.5, 0.22, 0.18, "bipe")]),
    ("desce", "Descendo", [(1.5, 0.0, 0.12, "bipe"), (1.26, 0.11, 0.12, "bipe"), (1.0, 0.22, 0.18, "bipe")]),
    ("moeda", "Moeda", [(1.0, 0.0, 0.07, "bipe"), (1.335, 0.07, 0.3, "sino")]),
    ("harpa", "Harpa", [(1.0, 0.0, 0.3, "sino"), (1.26, 0.05, 0.3, "sino"), (1.5, 0.10, 0.3, "sino"),
                        (2.0, 0.15, 0.4, "sino")]),
    ("gota", "Gota", [(1.6, 0.0, 0.16, "varre", 0.7)]),
    ("pulo", "Pulo", [(0.7, 0.0, 0.16, "varre", 1.7)]),
    ("sirene", "Sirene", [(0.8, 0.0, 0.25, "varre", 1.3), (1.3, 0.25, 0.25, "varre", 0.8)]),
    ("alarme", "Alarme", [(1.0, 0.0, 0.11, "bipe"), (0.75, 0.12, 0.11, "bipe"), (1.0, 0.24, 0.11, "bipe"),
                          (0.75, 0.36, 0.11, "bipe")]),
    ("trinado", "Trinado", [(1.0 if i % 2 == 0 else 1.12, i * 0.045, 0.045, "bipe") for i in range(9)]),
    ("sonar", "Sonar", [(1.0, 0.0, 0.6, "sino"), (1.0, 0.32, 0.4, "eco")]),
    ("tambor", "Tambor", [(0.16, 0.0, 0.22, "tambor"), (0.16, 0.16, 0.22, "tambor")]),
    ("estalo", "Estalo", [(2.0, 0.0, 0.03, "estalo"), (2.0, 0.09, 0.03, "estalo")]),
]
KEYS = [k for k, _n, _s in SOUNDS]
NAMES = {k: n for k, n, _s in SOUNDS}
_NOTES = {k: s for k, _n, s in SOUNDS}
_WAV = {}


def _note(buf, freq, start, length, kind, end=None):
    i0 = int(start * RATE)
    i1 = min(len(buf), i0 + int(length * RATE))
    fade = max(1, int(RATE * 0.012))
    noise = random.Random(int(freq * 100 + start * 1000))
    phase = 0.0
    for i in range(i0, i1):
        x = (i - i0) / float(RATE)
        k = (i - i0) / float(max(1, i1 - i0))
        f = freq + (freq * end - freq) * k if end else freq                   # "varre": desliza até o fim
        phase += 2 * math.pi * f / RATE
        edge = min(1.0, (i - i0) / float(fade), (i1 - i) / float(fade))      # sem estalo no começo e no fim
        if kind == "sino":
            v = (math.exp(-x * 8.0) * math.sin(phase) + 0.35 * math.exp(-x * 12.0) * math.sin(2 * phase)
                 + 0.12 * math.exp(-x * 17.0) * math.sin(3 * phase))
        elif kind == "eco":
            v = 0.35 * math.exp(-x * 7.0) * math.sin(phase)
        elif kind == "tambor":
            v = math.exp(-x * 18.0) * (math.sin(phase) + 0.25 * (noise.random() * 2 - 1) * math.exp(-x * 60.0))
        elif kind == "estalo":
            v = math.exp(-x * 120.0) * (noise.random() * 2 - 1 + 0.5 * math.sin(phase))
        else:                                                                 # bipe e varre: reto
            v = 0.8 * (math.sin(phase) + 0.25 * math.sin(2 * phase))
        buf[i] += edge * v


def wav(key=DEFAULT, tone="medio", volume=40):
    """O som `key` no tom escolhido, como WAV pronto para tocar. volume: 0–100."""
    key = key if key in _NOTES else DEFAULT
    mult = TONE_MULT.get(tone, 1.0)
    volume = max(0, min(100, int(volume)))
    ck = (key, mult, volume)
    if ck in _WAV:
        return _WAV[ck]
    notes = _NOTES[key]
    length = max(s + d for _f, s, d, *_r in notes) + 0.02
    buf = [0.0] * int(RATE * length)
    for f, start, dur, kind, *rest in notes:
        _note(buf, BASE_HZ * mult * f, start, dur, kind, rest[0] if rest else None)
    peak = max(abs(v) for v in buf) or 1.0
    data = b"".join(struct.pack("<h", int(32767 * 0.5 * volume / 100.0 * v / peak)) for v in buf)
    head = (b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, RATE,
                                                                                         RATE * 2, 2, 16)
            + b"data" + struct.pack("<I", len(data)))
    _WAV[ck] = head + data
    return _WAV[ck]


# ------------------------------------------------------------------ sons da pasta da pessoa
#
# A pessoa escolhe uma pasta; os .wav e .mp3 que estão nela e nas subpastas dela (até CUSTOM_DEPTH níveis: a pasta de
# sons exportada do jogo tem a effect\) viram sons para os efeitos acompanhados e para os itens marcados. A pasta
# pode ser grande (a do jogo tem perto de 3 mil sons): com mais de SHORT_LIST, os menus e as caixas mostram só os
# que estão em uso e a janela de busca (ui_sounds) mostra todos. Limites: até CUSTOM_MAX_BYTES por arquivo e no máximo CUSTOM_MAX_S tocando
# (um aviso comprido atropela o próximo); o volume do programa vale para eles, o tom não (é o som da pessoa). O WAV é
# lido aqui (PCM de 8, 16, 24 ou 32 bits, ou ponto flutuante de 32) e o MP3 é decodificado pelo codec do próprio
# Windows (ACM); os dois tocam da memória, como os sons gerados, com o volume aplicado nas amostras e levados ao nível
# do som padrão do programa (ref_level): um arquivo gravado alto não sai mais alto que os outros avisos. Só se o
# Windows não tiver o codec o MP3 toca pelo MCI (aí o volume é o que o Windows obedecer). Arquivo que sumiu ou não dá
# para ler: toca o som padrão no lugar.

CUSTOM_EXT = (".wav", ".mp3")
CUSTOM_MAX_BYTES = 10 * 1024 * 1024
CUSTOM_MAX_S = 10.0
CUSTOM_MAX_FILES = 20000      # só uma trava (até a 2.4.0 eram 200, e a pasta de sons do jogo ficava cortada no "a")
CUSTOM_DEPTH = 3              # níveis de subpasta lidos
CUSTOM_MAX_DIRS = 200
SHORT_LIST = 40               # até tantos sons a pasta cabe inteira num menu ou numa caixa de escolha
CUSTOM_PREFIX = "file:"
_FILES = {}                   # pasta -> (marca das pastas, [(chave, nome)], [subpastas lidas])
_CUSTOM_WAV = {}              # (caminho, tamanho, data, volume) -> WAV pronto
_CUSTOM_PCM = {}              # (caminho, tamanho, data) -> (canais, taxa, amostras, cortado, nível, pico) ou False
LEVEL_BLOCK_S, LEVEL_BLOCKS = 0.05, 6     # o nível de um som: o trecho de 0,3 s mais forte dele
PEAK_MAX = 32000              # o som levado ao nível do programa nunca passa disto (sem estourar)
_REF = []


def is_custom(key):
    """A chave é de um som da pasta da pessoa ("file:nome.wav")?"""
    return isinstance(key, str) and key.startswith(CUSTOM_PREFIX) and len(key) > len(CUSTOM_PREFIX)


def valid(key):
    """Chave de som aceitável na configuração: um dos sons do programa ou um da pasta."""
    return key in _NOTES or is_custom(key)


def label(key):
    """O nome do som para a tela: o do programa, ou o nome do arquivo (sem a extensão) com ♪ na frente."""
    if is_custom(key):
        return "♪ " + os.path.splitext(key[len(CUSTOM_PREFIX):])[0]
    return NAMES.get(key, NAMES[DEFAULT])


def _mark(folder, subs):
    """A marca da pasta e das subpastas lidas (a data de cada uma): muda quando entra ou sai um arquivo."""
    try:
        mark = [os.stat(folder).st_mtime_ns]
    except OSError:
        return None
    for rel in subs:
        try:
            mark.append(os.stat(os.path.join(folder, rel)).st_mtime_ns)
        except OSError:
            mark.append(0)
    return tuple(mark)


def custom_sounds(folder):
    """[(chave, nome)] dos sons da pasta e das subpastas dela (a chave leva o caminho dentro da pasta, com "/":
    "file:effect/ef_bash.wav"), os da pasta primeiro, cada grupo em ordem alfabética. Arquivos grandes demais ficam
    de fora. A lista é refeita só quando a pasta (ou uma subpasta) muda."""
    if not folder:
        return []
    hit = _FILES.get(folder)
    if hit:
        mark = _mark(folder, hit[2])
        if mark is None:
            return []
        if hit[0] == mark:
            return hit[1]
    names, subs, todo = [], [], [("", 0)]
    while todo and len(names) < CUSTOM_MAX_FILES:
        rel, depth = todo.pop(0)
        try:
            with os.scandir(os.path.join(folder, rel) if rel else folder) as it:
                entries = list(it)
        except OSError:
            if not rel:
                return []
            continue
        for e in entries:
            try:
                if e.is_dir():
                    if depth < CUSTOM_DEPTH and len(subs) < CUSTOM_MAX_DIRS and not e.name.startswith("."):
                        subs.append(rel + e.name)
                        todo.append((rel + e.name + "/", depth + 1))
                elif e.name.lower().endswith(CUSTOM_EXT) and e.stat().st_size <= CUSTOM_MAX_BYTES:
                    names.append(rel + e.name)
            except OSError:
                continue
    names.sort(key=lambda n: ("/" in n, n.lower()))
    out = []
    for name in names[:CUSTOM_MAX_FILES]:
        key = CUSTOM_PREFIX + name
        out.append((key, label(key)))
    _FILES[folder] = (_mark(folder, subs), out, subs)
    return out


def stamp(folder):
    """Uma marca barata da lista de sons da pasta (para as telas saberem quando refazer as caixas de escolha)."""
    n = len(custom_sounds(folder))
    hit = _FILES.get(folder) if folder else None
    return (n, hit[0] if hit else None)


def short_list(folder, used=()):
    """Os sons da pasta que cabem num menu ou numa caixa de escolha, e quantos a pasta tem: ([(chave, nome)], total).
    Até SHORT_LIST vão todos; com mais, só os que estão em uso (`used`: chaves), e quem chama põe a entrada que abre
    a janela de busca com todos (ui_sounds)."""
    mine = custom_sounds(folder)
    if len(mine) <= SHORT_LIST:
        return mine, len(mine)
    want = {k for k in used if is_custom(k)}
    return [(k, n) for k, n in mine if k in want], len(mine)


def custom_path(folder, key):
    """O caminho do arquivo de um som da pasta, ou None se ele não está mais lá (ou é grande demais)."""
    if not folder or not is_custom(key):
        return None
    parts = key[len(CUSTOM_PREFIX):].split("/")
    # só arquivos de dentro da pasta escolhida: cada parte é um nome simples (sem "..", sem barra, sem unidade)
    if len(parts) > CUSTOM_DEPTH + 1 or any(p in ("", ".", "..") or os.path.basename(p) != p or ":" in p
                                            for p in parts):
        return None
    path = os.path.join(folder, *parts)
    try:
        if os.path.isfile(path) and os.path.getsize(path) <= CUSTOM_MAX_BYTES:
            return path
    except OSError:
        pass
    return None


def _wav_chunks(data):
    """{id: bytes} dos pedaços de um arquivo RIFF/WAVE, ou None se não for um."""
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return None
    out, pos = {}, 12
    while pos + 8 <= len(data):
        cid, size = data[pos:pos + 4], struct.unpack_from("<I", data, pos + 4)[0]
        out.setdefault(cid, data[pos + 8:pos + 8 + size])
        pos += 8 + size + (size & 1)
    return out


def wav_pcm16(data):
    """(canais, taxa, amostras de 16 bits como bytes) de um WAV de PCM (8, 16, 24 ou 32 bits) ou de ponto flutuante
    de 32 bits, ou None se o formato não é um desses."""
    ch = _wav_chunks(data)
    if not ch or b"fmt " not in ch or b"data" not in ch:
        return None
    fmt = ch[b"fmt "]
    if len(fmt) < 16:
        return None
    tag, chans, rate, _bps, _align, bits = struct.unpack_from("<HHIIHH", fmt, 0)
    if tag == 0xFFFE and len(fmt) >= 26:              # WAVE_FORMAT_EXTENSIBLE: o formato de verdade vem no GUID
        tag = struct.unpack_from("<H", fmt, 24)[0]
    raw = ch[b"data"]
    if not chans or not rate:
        return None
    if tag == 1 and bits == 16:
        pcm = raw[:len(raw) // 2 * 2]
    elif tag == 1 and bits == 8:
        pcm = struct.pack("<%dh" % len(raw), *((b - 128) << 8 for b in raw))
    elif tag == 1 and bits in (24, 32):
        w = bits // 8
        pcm = b"".join(raw[i * w + w - 2:i * w + w] for i in range(len(raw) // w))   # os 2 bytes mais altos
    elif tag == 3 and bits == 32:
        n = len(raw) // 4
        vals = struct.unpack("<%df" % n, raw[:n * 4])
        pcm = struct.pack("<%dh" % n, *(max(-32768, min(32767, int(v * 32767))) for v in vals))
    else:
        return None
    return chans, rate, pcm


_MP3_RATES = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}
_MP3_KBPS = {True: (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320),
             False: (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)}


def _mp3_head(data, pos):
    """(versão, taxa, canais, kbps, tamanho do quadro) do cabeçalho de quadro MPEG Layer III em pos, ou None."""
    if pos < 0 or pos + 4 > len(data) or data[pos] != 0xFF or (data[pos + 1] & 0xE0) != 0xE0:
        return None
    b1, b2, b3 = data[pos + 1], data[pos + 2], data[pos + 3]
    ver, layer, bri, sri = (b1 >> 3) & 3, (b1 >> 1) & 3, b2 >> 4, (b2 >> 2) & 3
    if ver == 1 or layer != 1 or bri in (0, 15) or sri == 3:
        return None
    rate, kbps = _MP3_RATES[ver][sri], _MP3_KBPS[ver == 3][bri]
    size = (144000 if ver == 3 else 72000) * kbps // rate + ((b2 >> 1) & 1)
    return ver, rate, (1 if (b3 >> 6) == 3 else 2), kbps, size


def mp3_start(data):
    """(posição do primeiro quadro, taxa, canais, kbps, tamanho do quadro) de um MP3, ou None. Pula a etiqueta ID3 e
    só aceita um quadro seguido de outro igual (bytes soltos parecidos com um cabeçalho não enganam)."""
    pos = 0
    if data[:3] == b"ID3" and len(data) > 10:
        pos = 10 + ((data[6] & 0x7F) << 21 | (data[7] & 0x7F) << 14 | (data[8] & 0x7F) << 7 | (data[9] & 0x7F))
        if data[5] & 0x10:
            pos += 10
    end = min(len(data) - 4, pos + (1 << 20))
    while 0 <= pos < end:
        pos = data.find(b"\xff", pos, end)
        if pos < 0:
            return None
        h = _mp3_head(data, pos)
        if h is not None:
            nxt = _mp3_head(data, pos + h[4])
            if (nxt is not None and nxt[:3] == h[:3]) or pos + h[4] >= len(data) - 4:
                return (pos,) + h[1:]
        pos += 1
    return None


def mp3_pcm16(data, max_s=CUSTOM_MAX_S):
    """(canais, taxa, amostras de 16 bits como bytes) de um MP3, decodificado pelo codec MP3 do próprio Windows (ACM),
    só o começo (um pouco mais que max_s, se o arquivo for mais comprido). None se não é um MP3 ou se o Windows não
    tem o codec."""
    info = mp3_start(data)
    if info is None:
        return None
    pos, rate, chans, kbps, frame = info
    try:
        import ctypes
        acm = ctypes.windll.msacm32
    except (ImportError, AttributeError, OSError):
        return None
    ptr = ctypes.c_void_p

    class WFX(ctypes.Structure):
        _pack_ = 1
        _fields_ = [("tag", ctypes.c_ushort), ("chans", ctypes.c_ushort), ("rate", ctypes.c_uint),
                    ("bytes_s", ctypes.c_uint), ("align", ctypes.c_ushort), ("bits", ctypes.c_ushort),
                    ("extra", ctypes.c_ushort)]

    class MP3(ctypes.Structure):
        _pack_ = 1
        _fields_ = [("wfx", WFX), ("id", ctypes.c_ushort), ("flags", ctypes.c_uint), ("block", ctypes.c_ushort),
                    ("frames", ctypes.c_ushort), ("delay", ctypes.c_ushort)]

    class HDR(ctypes.Structure):
        _pack_ = 1
        _fields_ = [("size", ctypes.c_uint), ("status", ctypes.c_uint), ("user", ctypes.c_size_t),
                    ("src", ptr), ("src_len", ctypes.c_uint), ("src_used", ctypes.c_uint),
                    ("src_user", ctypes.c_size_t), ("dst", ptr), ("dst_len", ctypes.c_uint),
                    ("dst_used", ctypes.c_uint), ("dst_user", ctypes.c_size_t),
                    ("reserved", ctypes.c_uint * (15 if ctypes.sizeof(ptr) == 8 else 10))]

    src = MP3(WFX(0x55, chans, rate, kbps * 125, 1, 0, 12), 1, 2, max(1, frame), 1, 1393)
    dst = WFX(1, chans, rate, rate * chans * 2, chans * 2, 16, 0)
    has = ptr()
    acm.acmStreamOpen.argtypes = [ctypes.POINTER(ptr), ptr, ptr, ptr, ptr, ctypes.c_size_t, ctypes.c_size_t,
                                  ctypes.c_uint]
    acm.acmStreamSize.argtypes = [ptr, ctypes.c_uint, ctypes.POINTER(ctypes.c_uint), ctypes.c_uint]
    for fn in (acm.acmStreamPrepareHeader, acm.acmStreamConvert, acm.acmStreamUnprepareHeader):
        fn.argtypes = [ptr, ptr, ctypes.c_uint]
    acm.acmStreamClose.argtypes = [ptr, ctypes.c_uint]
    if acm.acmStreamOpen(ctypes.byref(has), None, ctypes.byref(src), ctypes.byref(dst), None, 0, 0, 0) != 0:
        return None
    out = []
    try:
        chunk = 32768
        need = ctypes.c_uint(0)
        if acm.acmStreamSize(has, chunk, ctypes.byref(need), 0) != 0 or not need.value:
            return None
        sbuf = ctypes.create_string_buffer(chunk)
        dbuf = ctypes.create_string_buffer(need.value)
        hdr = HDR()
        hdr.size = ctypes.sizeof(HDR)
        hdr.src, hdr.src_len = ctypes.cast(sbuf, ptr), chunk
        hdr.dst, hdr.dst_len = ctypes.cast(dbuf, ptr), need.value
        if acm.acmStreamPrepareHeader(has, ctypes.byref(hdr), 0) != 0:
            return None
        try:
            want = int(rate * max_s) * chans * 2
            got, first = 0, True
            while pos < len(data) and got <= want:
                part = data[pos:pos + chunk]
                ctypes.memmove(sbuf, part, len(part))
                hdr.src_len, hdr.src_used, hdr.dst_used = len(part), 0, 0
                last = pos + len(part) >= len(data)
                flags = (0x10 if first else 0) | (0x20 if last else 0x04)      # START, END ou BLOCKALIGN
                if acm.acmStreamConvert(has, ctypes.byref(hdr), flags) != 0:
                    break
                first = False
                if hdr.dst_used:
                    out.append(dbuf.raw[:hdr.dst_used])
                    got += hdr.dst_used
                if last:
                    break
                pos += hdr.src_used or len(part)      # nada consumido: lixo no meio do arquivo, segue adiante
        finally:
            hdr.src_len, hdr.dst_len = chunk, need.value
            acm.acmStreamUnprepareHeader(has, ctypes.byref(hdr), 0)
    finally:
        acm.acmStreamClose(has, 0)
    pcm = b"".join(out)
    pcm = pcm[:len(pcm) // (2 * chans) * (2 * chans)]
    return (chans, rate, pcm) if pcm else None


def _samples(pcm):
    a = array.array("h")
    a.frombytes(pcm[:len(pcm) // 2 * 2])
    if sys.byteorder == "big":
        a.byteswap()
    return a


def loud_level(samples, chans, rate):
    """(nível, pico) de um som em amostras de 16 bits: o nível é a média quadrática do trecho de 0,3 s mais forte (o
    silêncio do começo ou do fim de um arquivo não muda o nível dele)."""
    block = max(1, int(rate * LEVEL_BLOCK_S)) * max(1, chans)
    sums = [sum(v * v for v in samples[i:i + block]) for i in range(0, len(samples), block)]
    if not sums:
        return 0.0, 0
    k = min(LEVEL_BLOCKS, len(sums))
    best = max(sum(sums[i:i + k]) for i in range(len(sums) - k + 1))
    return (best / float(min(len(samples), block * k))) ** 0.5, max(max(samples), -min(samples))


def ref_level():
    """O nível do som padrão do programa no volume 100: os sons da pessoa são levados a ele, para o mesmo volume soar
    parecido num som do programa e num arquivo dela."""
    if not _REF:
        chans, rate, pcm = wav_pcm16(wav(DEFAULT, "medio", 100))
        _REF.append(loud_level(_samples(pcm), chans, rate)[0] or 1.0)
    return _REF[0]


def custom_pcm(path):
    """(canais, taxa, amostras, cortado?, nível, pico) do som da pessoa (.wav ou .mp3), só os primeiros CUSTOM_MAX_S;
    None se não deu para ler (formato estranho, ou MP3 num Windows sem o codec)."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    ck = (path, st.st_size, st.st_mtime_ns)
    if ck in _CUSTOM_PCM:
        return _CUSTOM_PCM[ck] or None
    try:
        with open(path, "rb") as f:
            data = f.read(CUSTOM_MAX_BYTES + 1)
    except OSError:
        return None
    got = None
    if len(data) <= CUSTOM_MAX_BYTES:
        try:
            got = mp3_pcm16(data) if path.lower().endswith(".mp3") else wav_pcm16(data)
        except Exception:  # noqa: BLE001 - arquivo estranho: toca o som padrão (ou o MP3 pelo Windows)
            got = None
    out = False
    if got is not None:
        chans, rate, pcm = got
        frames = len(pcm) // (2 * chans)
        keep = min(frames, int(rate * CUSTOM_MAX_S))
        a = _samples(pcm[:keep * chans * 2])
        if len(a):
            out = (chans, rate, a, keep < frames) + loud_level(a, chans, rate)
    if len(_CUSTOM_PCM) > 6:
        _CUSTOM_PCM.clear()
    _CUSTOM_PCM[ck] = out
    return out or None


def custom_gain(level, peak, volume):
    """Por quanto multiplicar as amostras de um som da pessoa: o volume pedido (0–100) vezes o que o leva ao nível do
    som padrão do programa, sem deixar o pico estourar."""
    gain = max(0, min(100, int(volume))) / 100.0 * (ref_level() / level if level > 0 else 1.0)
    return min(gain, PEAK_MAX / float(peak)) if peak > 0 else gain


def custom_wav(path, volume=40):
    """O som da pessoa (.wav ou .mp3) pronto para tocar da memória: em 16 bits, cortado em CUSTOM_MAX_S (com um fim
    suave), no nível dos sons do programa e no volume pedido (0–100). None se não deu para ler."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    volume = max(0, min(100, int(volume)))
    ck = (path, st.st_size, st.st_mtime_ns, volume)
    if ck in _CUSTOM_WAV:
        return _CUSTOM_WAV[ck]
    got = custom_pcm(path)
    if got is None:
        return None
    chans, rate, a, cut, level, peak = got
    gain = custom_gain(level, peak, volume)
    out = array.array("h", [int(v * gain) for v in a])
    n = len(out)
    fade = int(rate * 0.012) * chans if cut else 0                  # cortado: some aos poucos, sem estalo
    for i in range(max(0, n - fade), n):
        out[i] = int(out[i] * (n - i) / float(fade))
    if sys.byteorder == "big":
        out.byteswap()
    body = out.tobytes()
    head = (b"RIFF" + struct.pack("<I", 36 + len(body)) + b"WAVEfmt "
            + struct.pack("<IHHIIHH", 16, 1, chans, rate, rate * 2 * chans, 2 * chans, 16)
            + b"data" + struct.pack("<I", len(body)))
    if len(_CUSTOM_WAV) > 24:
        _CUSTOM_WAV.clear()
    _CUSTOM_WAV[ck] = head + body
    return _CUSTOM_WAV[ck]


_MCI_LOCK = threading.Lock()
_MCI_N = [0]


def play_mp3(path, volume=40):
    """Toca um MP3 pelo MCI do Windows: só para quando o codec não está lá e o MP3 não pôde virar amostras
    (custom_wav). Bloqueia até acabar ou até CUSTOM_MAX_S (chame numa thread). False se o Windows não conseguiu abrir
    o arquivo."""
    try:
        import ctypes
        mci = ctypes.windll.winmm.mciSendStringW
    except (ImportError, AttributeError, OSError):
        return False
    buf = ctypes.create_unicode_buffer(64)
    with _MCI_LOCK:
        _MCI_N[0] += 1
        alias = "rmsom%d" % _MCI_N[0]
    if mci('open "%s" type mpegvideo alias %s' % (path, alias), None, 0, None) != 0:
        return False
    try:
        mci("setaudio %s volume to %d" % (alias, max(0, min(1000, int(volume) * 10))), None, 0, None)
        if mci("play %s" % alias, None, 0, None) != 0:
            return False
        end = time.monotonic() + CUSTOM_MAX_S
        time.sleep(0.15)
        while time.monotonic() < end:
            if mci("status %s mode" % alias, buf, 64, None) != 0 or buf.value != "playing":
                break
            time.sleep(0.1)
        return True
    finally:
        mci("stop %s" % alias, None, 0, None)
        mci("close %s" % alias, None, 0, None)
