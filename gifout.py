# -*- coding: utf-8 -*-
"""GIF animado em Python puro (o programa não leva o Pillow).

A paleta (até 255 cores, mais uma que quer dizer "igual ao quadro anterior") sai de todos os quadros: as cores
exatas quando cabem, senão o corte mediano das cores reduzidas a 5 bits por canal. De um quadro para o outro só o
retângulo que mudou é gravado, e dentro dele o que não mudou vira transparente. Quase tudo é feito com operações de
bytes inteiros (fatias, translate, zip/map, contas com inteiros grandes); só a compressão LZW do formato anda pixel
a pixel, e por isso recebe o mínimo.
"""

import collections
import struct

TRANSPARENT = 255             # o índice que quer dizer "igual ao quadro anterior" (0xFF: sai de uma conta de bits)
COLORS = 255                  # cores da paleta (a que sobra é a transparente)
MIN_DELAY = 20                # ms: abaixo disso os navegadores trocam o tempo do quadro por 100 ms
_T5 = bytes(v >> 3 for v in range(256))
_CHANGED = bytes([0]) + b"\xff" * 255


def _rgb(bgra):
    return bgra[2::4], bgra[1::4], bgra[0::4]


class _Box:
    """Um grupo de cores do corte mediano: [((r, g, b), quantos pixels)]."""
    __slots__ = ("colors", "count", "axis", "score")

    def __init__(self, colors):
        self.colors = colors
        self.count = sum(n for _c, n in colors)
        spans = [max(c[i] for c, _n in colors) - min(c[i] for c, _n in colors) for i in range(3)]
        self.axis = spans.index(max(spans))
        self.score = max(spans) * self.count ** 0.5 if len(colors) > 1 else 0.0


def median_cut(hist, limit=COLORS):
    """Divide as cores de `hist` ({(r, g, b): pixels}) em até `limit` grupos: sempre o grupo mais espalhado e mais
    usado, cortado ao meio (em pixels) no canal em que ele mais varia."""
    boxes = [_Box(list(hist.items()))] if hist else []
    while boxes and len(boxes) < limit:
        box = max(boxes, key=lambda b: b.score)
        if box.score <= 0:
            break
        axis = box.axis
        cs = sorted(box.colors, key=lambda e: e[0][axis])
        half, acc, cut = box.count / 2.0, 0, 1
        for i, (_c, n) in enumerate(cs):
            acc += n
            if acc >= half:
                cut = i + 1
                break
        cut = max(1, min(len(cs) - 1, cut))
        boxes.remove(box)
        boxes.append(_Box(cs[:cut]))
        boxes.append(_Box(cs[cut:]))
    return boxes


def quantize(frames):
    """([os índices de cada quadro], a paleta: 768 bytes RGB). `frames`: bytes BGRA, todos do mesmo tamanho (o
    alfa é ignorado: o quadro já vem com o fundo)."""
    exact = set()
    for f in frames:
        exact.update(zip(*_rgb(f)))
        if len(exact) > COLORS:
            break
    if len(exact) <= COLORS:
        colors = sorted(exact)
        get = {c: i for i, c in enumerate(colors)}.__getitem__
        out = [bytes(map(get, zip(*_rgb(f)))) for f in frames]
    else:
        hist, small = collections.Counter(), []
        for f in frames:
            ch = tuple(c.translate(_T5) for c in _rgb(f))
            small.append(ch)
            hist.update(zip(*ch))
        colors, lut = [], {}
        for i, box in enumerate(median_cut(hist)):
            n = float(box.count)
            colors.append(tuple(min(255, int(round(sum(c[k] * m for c, m in box.colors) / n * 255.0 / 31.0)))
                                for k in range(3)))
            for c, _m in box.colors:
                lut[c] = i
        get = lut.__getitem__
        out = [bytes(map(get, zip(*ch))) for ch in small]
    pal = bytearray(768)
    for i, c in enumerate(colors):
        pal[i * 3:i * 3 + 3] = bytes(c)
    return out, bytes(pal)


def changed_box(prev, cur, w, h):
    """O retângulo (x0, y0, x1, y1) do que mudou entre dois quadros de índices, ou None se são iguais."""
    if prev == cur:
        return None
    y0, y1, x0, x1 = 0, h, 0, w
    while prev[y0 * w:(y0 + 1) * w] == cur[y0 * w:(y0 + 1) * w]:
        y0 += 1
    while prev[(y1 - 1) * w:y1 * w] == cur[(y1 - 1) * w:y1 * w]:
        y1 -= 1
    while prev[x0::w] == cur[x0::w]:
        x0 += 1
    while prev[x1 - 1::w] == cur[x1 - 1::w]:
        x1 -= 1
    return x0, y0, x1, y1


def delta(prev, cur):
    """`cur` com o índice transparente em cada pixel igual ao de `prev` (uma conta com inteiros grandes)."""
    n = len(cur)
    c = int.from_bytes(cur, "big")
    m = int.from_bytes((int.from_bytes(prev, "big") ^ c).to_bytes(n, "big").translate(_CHANGED), "big")
    return ((c & m) | (int.from_bytes(b"\xff" * n, "big") ^ m)).to_bytes(n, "big")


def crop(data, w, box):
    x0, y0, x1, y1 = box
    return b"".join(data[y * w + x0:y * w + x1] for y in range(y0, y1))


def enlarge(data, w, h, zoom):
    """Cada pixel vira um quadrado zoom x zoom."""
    if zoom <= 1:
        return data
    rows = []
    for y in range(h):
        row = data[y * w:(y + 1) * w]
        wide = bytearray(w * zoom)
        for k in range(zoom):
            wide[k::zoom] = row
        rows.append(bytes(wide) * zoom)
    return b"".join(rows)


def lzw(data):
    """A compressão do GIF para índices de 8 bits: os bytes do fluxo de códigos (sem a divisão em blocos)."""
    clear, end = 256, 257
    table = {}
    get = table.get
    size, nxt = 9, 258
    acc, bits = clear, 9
    out = bytearray()
    push = out.append
    it = iter(data)
    try:
        prefix = next(it)
    except StopIteration:
        prefix = None
    if prefix is not None:
        for b in it:
            key = (prefix << 8) | b
            code = get(key)
            if code is not None:
                prefix = code
                continue
            acc |= prefix << bits
            bits += size
            while bits >= 8:
                push(acc & 255)
                acc >>= 8
                bits -= 8
            if nxt < 4096:
                table[key] = nxt
                if nxt == 1 << size:
                    size += 1
                nxt += 1
            else:                                  # a tabela encheu: recomeça
                acc |= clear << bits
                bits += size
                while bits >= 8:
                    push(acc & 255)
                    acc >>= 8
                    bits -= 8
                table.clear()
                size, nxt = 9, 258
            prefix = b
        acc |= prefix << bits
        bits += size
        if nxt < 4096 and nxt == 1 << size:        # quem lê cria mais um código aqui e passa a ler mais largo
            size += 1
    acc |= end << bits
    bits += size
    while bits > 0:
        push(acc & 255)
        acc >>= 8
        bits -= 8
    return bytes(out)


def _blocks(stream):
    out = bytearray()
    for i in range(0, len(stream), 255):
        part = stream[i:i + 255]
        out.append(len(part))
        out += part
    out.append(0)
    return bytes(out)


def encode(w, h, frames, delays, zoom=1, progress=None):
    """O GIF pronto (bytes), tocando sem parar. frames: bytes BGRA w x h de cada quadro; delays: quantos ms cada um
    fica na tela; zoom: inteiro, cada pixel vira um quadrado zoom x zoom; progress(feitos, total): chamado a cada
    quadro comprimido."""
    if not frames or w <= 0 or h <= 0 or len(frames) != len(delays):
        raise ValueError("nada para gravar")
    indices, pal = quantize(frames)
    # quadros iguais ao anterior só somam tempo
    kept, times = [indices[0]], [float(delays[0])]
    for idx, ms in zip(indices[1:], delays[1:]):
        if idx == kept[-1]:
            times[-1] += ms
        else:
            kept.append(idx)
            times.append(float(ms))
    out = bytearray(b"GIF89a" + struct.pack("<HHBBB", w * zoom, h * zoom, 0xF7, 0, 0) + pal)
    if len(kept) > 1:
        out += b"\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00"
    owed = 0.0                                     # o tempo é gravado em centésimos: o que sobra passa adiante
    prev = None
    for n, (idx, ms) in enumerate(zip(kept, times)):
        want = max(MIN_DELAY, ms) + owed
        cs = max(MIN_DELAY // 10, int(round(want / 10.0)))
        owed = want - cs * 10
        if prev is None:
            box, body, flags = (0, 0, w, h), idx, 0x04
        else:
            box = changed_box(prev, idx, w, h)
            body, flags = delta(crop(prev, w, box), crop(idx, w, box)), 0x05
        bw, bh = box[2] - box[0], box[3] - box[1]
        out += b"\x21\xf9\x04" + struct.pack("<BHBB", flags, min(65535, cs), TRANSPARENT, 0)
        out += b"\x2c" + struct.pack("<HHHHB", box[0] * zoom, box[1] * zoom, bw * zoom, bh * zoom, 0)
        out += b"\x08" + _blocks(lzw(enlarge(body, bw, bh, zoom)))
        prev = idx
        if progress is not None:
            progress(n + 1, len(kept))
    out += b"\x3b"
    return bytes(out)


def decode(data):
    """Lê um GIF feito aqui (para os testes): (w, h, [quadros RGB já montados], [ms de cada um])."""
    if data[:6] != b"GIF89a":
        raise ValueError("não é GIF")
    w, h, packed = struct.unpack_from("<HHB", data, 6)
    p = 13
    pal = data[p:p + 768] if packed & 0x80 else bytes(768)
    p += 768 if packed & 0x80 else 0
    canvas = bytearray(w * h * 3)
    frames, times, transparent, ms = [], [], None, 0
    while p < len(data):
        kind = data[p]
        p += 1
        if kind == 0x3B:
            break
        if kind == 0x21:
            label = data[p]
            p += 1
            if label == 0xF9:
                flags, cs, ti = struct.unpack_from("<BHB", data, p + 1)
                transparent, ms = (ti if flags & 1 else None), cs * 10
            while data[p]:
                p += data[p] + 1
            p += 1
            continue
        if kind != 0x2C:
            raise ValueError("bloco desconhecido")
        x0, y0, bw, bh, _f = struct.unpack_from("<HHHHB", data, p)
        p += 9
        min_size = data[p]
        p += 1
        stream = bytearray()
        while data[p]:
            stream += data[p + 1:p + 1 + data[p]]
            p += data[p] + 1
        p += 1
        pix = _unlzw(bytes(stream), min_size)
        if len(pix) < bw * bh:
            raise ValueError("quadro cortado")
        for y in range(bh):
            row = pix[y * bw:(y + 1) * bw]
            base = ((y0 + y) * w + x0) * 3
            for x, i in enumerate(row):
                if i != transparent:
                    canvas[base + x * 3:base + x * 3 + 3] = pal[i * 3:i * 3 + 3]
        frames.append(bytes(canvas))
        times.append(ms)
    return w, h, frames, times


def _unlzw(stream, min_size):
    clear, end = 1 << min_size, (1 << min_size) + 1
    table = {i: bytes([i]) for i in range(clear)}
    size, nxt = min_size + 1, end + 1
    acc = bits = 0
    out = bytearray()
    prev = None
    for byte in stream:
        acc |= byte << bits
        bits += 8
        while bits >= size:
            code = acc & ((1 << size) - 1)
            acc >>= size
            bits -= size
            if code == clear:
                table = {i: bytes([i]) for i in range(clear)}
                size, nxt, prev = min_size + 1, end + 1, None
                continue
            if code == end:
                return bytes(out)
            if prev is None:
                entry = table[code]
            else:
                entry = table[code] if code in table else prev + prev[:1]
                if nxt < 4096:
                    table[nxt] = prev + entry[:1]
                    nxt += 1
                    if nxt == 1 << size and size < 12:
                        size += 1
            out += entry
            prev = entry
    return bytes(out)
