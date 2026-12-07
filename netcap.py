# -*- coding: utf-8 -*-
"""Captura de rede (teste): os pacotes que o servidor manda para o jogo, lidos da placa de rede em vez do .rrf.

O jogo fala com o servidor em TCP sem cifra (medido em 2026-11 com capturas do Wireshark: os pacotes da rede são os
mesmos do replay, byte a byte, e a rede ainda traz o que o replay não guarda, como a XP exata de cada abate). Aqui
fica só o encanamento, sem nada do jogo:

  quadro da placa -> IP -> TCP -> fluxo na ordem (Stream) -> pacotes do Ragnarok (Framer) -> quem pediu (sink)

Só se LÊ a rede: nada é enviado, alterado ou injetado, e o processo do jogo não é aberto nem tocado (a lista de
conexões por processo vem do Windows). Duas fontes de quadros:

  PcapFile   um arquivo .pcap/.pcapng (Wireshark): testes e conversão de capturas antigas
  NpcapLive  o driver Npcap (o do Wireshark): a única fonte ao vivo; não precisa de administrador

(Houve uma terceira, o soquete cru do Windows (SIO_RCVALL), para quem não tinha o Npcap. Saiu em 2026-12-07: no
primeiro teste com o jogo ele abriu como administrador e o firewall do Windows só deixou chegar o que o jogo envia,
sem perguntar nada. Sem o Npcap o widget mostra onde baixá-lo: ui_net.npcap_help.)

Cada pacote do Ragnarok é: id u16, e o resto. O tamanho vem de uma tabela (data/packet_len.json): fixo por id, ou
-1 = variável (o u16 seguinte é o tamanho total). A tabela junta a do Hercules 2022 (GPL) com o que as gravações do
ROLatam mostraram: 211 tipos em 22 milhões de registros, todos iguais aos do Hercules. Um id fora da tabela não
derruba a leitura: o Framer usa o fim de cada rajada do servidor (o TCP marca com PSH) para se achar de novo e
anota o que viu, para a tabela crescer.
"""

import collections
import json
import os
import struct
import threading
import time

M32 = 0xFFFFFFFF
FIN, SYN, RST, PSH, ACK = 1, 2, 4, 8, 16

LINK_NULL, LINK_ETHERNET, LINK_RAW, LINK_IPV4, LINK_IPV6 = 0, 1, 101, 228, 229
DLT_RAW = 12                  # IP puro como o Npcap chama ao vivo (nos arquivos é 101): túneis de VPN

HERE = os.path.dirname(os.path.abspath(__file__))
TABLE_PATH = os.path.join(HERE, "data", "packet_len.json")


# --- tabela de tamanhos ----------------------------------------------------

class PacketTable:
    """Tamanho de cada pacote pelo id: `lens[id]` = bytes, ou -1 se o tamanho vem no próprio pacote.

    Os dois sentidos usam a mesma tabela, com duas diferenças no que o jogo ENVIA (medidas nas capturas do ROLatam):
    alguns ids têm outro tamanho (`cz`) e cada pacote leva `cz_trailer` byte(s) a mais no fim (uma conferência do
    cliente, que a captura só pula). `side`: 0 = servidor -> jogo, 1 = jogo -> servidor.

    `learned[side]`: o que a captura descobriu sozinha sobre ids fora da tabela ({id: {tamanho: vezes}}); um id só
    entra na tabela depois de LEARN_MIN vezes com a mesma resposta. `save_learned` guarda isso para a próxima
    sessão (e para o relatório: é assim que a tabela do programa cresce). `recorded`: os ids que o gravador do jogo
    escreve no .rrf (os outros só existem na rede)."""

    LEARN_MIN = 3

    def __init__(self, path=TABLE_PATH, learned_path=None):
        self.lens = {}
        self.cz = {}
        self.cz_trailer = 0
        self.recorded = set()
        self.source = ""
        self.learned = ({}, {})       # por sentido: id -> {tamanho (ou -1): vezes}
        self.learned_path = learned_path
        self.dirty = False
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.lens = {int(k, 16): int(v) for k, v in data.get("len", {}).items()}
            self.cz = dict(self.lens)
            self.cz.update({int(k, 16): int(v) for k, v in data.get("cz", {}).items()})
            self.cz_trailer = int(data.get("cz_trailer", 0))
            self.recorded = {int(k, 16) for k in data.get("recorded", [])}
            self.source = data.get("source", "")
        except (OSError, ValueError):
            pass
        self.base = len(self.lens)
        if learned_path:
            try:
                with open(learned_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                for side, name in ((0, "zc"), (1, "cz")):
                    for k, seen in data.get(name, {}).items():
                        self.learned[side][int(k, 16)] = {int(a): int(b) for a, b in seen.items()}
                        self._promote(side, int(k, 16))
            except (OSError, ValueError, AttributeError):
                pass

    def of(self, side):
        return self.cz if side else self.lens

    def _promote(self, side, pid):
        seen = self.learned[side].get(pid) or {}
        lens = self.of(side)
        if pid in lens or not seen:
            return
        best, n = max(seen.items(), key=lambda kv: kv[1])
        if n >= self.LEARN_MIN and n >= 0.8 * sum(seen.values()):
            lens[pid] = best

    def learn(self, side, pid, size):
        """Uma observação de um id desconhecido: `size` bytes, ou -1 se o u16 do pacote dizia o tamanho certo."""
        seen = self.learned[side].setdefault(pid, {})
        seen[size] = seen.get(size, 0) + 1
        self.dirty = True
        self._promote(side, pid)

    def save_learned(self):
        if not self.learned_path or not self.dirty:
            return
        data = {name: {"%04x" % pid: {str(a): b for a, b in sorted(seen.items())}
                       for pid, seen in sorted(self.learned[side].items())}
                for side, name in ((0, "zc"), (1, "cz"))}
        try:
            tmp = self.learned_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=1)
            os.replace(tmp, self.learned_path)
            self.dirty = False
        except OSError:
            pass


# --- quadros: Ethernet/IP/TCP ----------------------------------------------

def decode_frame(linktype, frame):
    """(ip de origem, ip de destino, porta de origem, porta de destino, seq, flags, dados) de um quadro com TCP;
    None para o resto. Os IPs são bytes (4 no IPv4, 16 no IPv6). Não confere checksum: na própria máquina a placa
    calcula depois da captura, e o que sai vem com o campo errado."""
    n = len(frame)
    if linktype == LINK_ETHERNET:
        if n < 34:
            return None
        et = (frame[12] << 8) | frame[13]
        off = 14
        while et in (0x8100, 0x88A8) and n >= off + 4:        # VLAN
            et = (frame[off + 2] << 8) | frame[off + 3]
            off += 4
        if et == 0x0800:
            v6 = False
        elif et == 0x86DD:
            v6 = True
        else:
            return None
    elif linktype in (LINK_RAW, DLT_RAW, LINK_IPV4, LINK_IPV6):
        if not n:
            return None
        off, v6 = 0, (frame[0] >> 4) == 6
    elif linktype == LINK_NULL:
        if n < 24:
            return None
        fam = struct.unpack_from("<I", frame)[0]
        off, v6 = 4, fam in (10, 23, 24, 28, 30)
        if not v6 and fam != 2:
            return None
    else:
        return None
    if not v6:
        if n < off + 20 or (frame[off] >> 4) != 4 or frame[off + 9] != 6:
            return None
        ihl = (frame[off] & 15) * 4
        total = (frame[off + 2] << 8) | frame[off + 3]
        if (((frame[off + 6] << 8) | frame[off + 7]) & 0x3FFF) != 0:      # fragmento de IP: o TCP não faz
            return None
        src, dst = bytes(frame[off + 12:off + 16]), bytes(frame[off + 16:off + 20])
        tcp = off + ihl
        # com a placa montando os segmentos (TSO/LRO), o tamanho do IP pode vir 0: vale o do quadro
        end = off + total if ihl <= total <= n - off else n
    else:
        if n < off + 40 or frame[off + 6] != 6:               # sem cabeçalhos de extensão: o TCP vem direto
            return None
        plen = (frame[off + 4] << 8) | frame[off + 5]
        src, dst = bytes(frame[off + 8:off + 24]), bytes(frame[off + 24:off + 40])
        tcp = off + 40
        end = tcp + plen if 0 < plen <= n - tcp else n
    if end < tcp + 20:
        return None
    sport, dport, seq = struct.unpack_from(">HHI", frame, tcp)
    doff = (frame[tcp + 12] >> 4) * 4
    if doff < 20 or tcp + doff > end:
        return None
    return src, dst, sport, dport, seq, frame[tcp + 13], bytes(frame[tcp + doff:end])


def ip_text(addr):
    if len(addr) == 4:
        return "%d.%d.%d.%d" % tuple(addr)
    return ":".join("%x" % ((addr[i] << 8) | addr[i + 1]) for i in range(0, 16, 2))


def is_private(addr):
    """Endereço de rede local (a máquina de quem joga), para saber o lado do cliente num arquivo de captura."""
    if len(addr) == 4:
        a, b = addr[0], addr[1]
        return a == 10 or a == 127 or (a == 192 and b == 168) or (a == 172 and 16 <= b <= 31) or \
            (a == 169 and b == 254) or (a == 100 and 64 <= b <= 127)
    return addr[0] in (0xFC, 0xFD) or (addr[0] == 0xFE and (addr[1] & 0xC0) == 0x80) or addr == b"\0" * 15 + b"\x01"


# --- um sentido de uma conexão TCP, na ordem -------------------------------

class Stream:
    """Junta os segmentos de um sentido da conexão na ordem do fluxo. `push(seq, dados, flags, agora)` devolve
    [(dados, fim de rajada?, veio depois de um buraco?)].

    Retransmissão e sobreposição são descartadas; segmento adiantado espera o que falta. Se o que falta não chega
    em GAP_S (a captura perdeu um quadro: o jogo recebeu, então o servidor não manda de novo), o fluxo pula o
    buraco e avisa: o Framer se acha de novo na próxima rajada."""

    GAP_S = 1.5
    MAX_HELD = 4 << 20

    __slots__ = ("next", "held", "held_bytes", "gap_at", "total", "gaps", "lost", "joined", "dup")

    def __init__(self):
        self.next = None              # próximo número de sequência esperado
        self.held = {}                # seq -> (dados, flags) adiantados
        self.held_bytes = 0
        self.gap_at = None
        self.total = 0                # bytes entregues
        self.gaps = 0                 # buracos pulados
        self.lost = 0                 # bytes que ficaram nos buracos
        self.dup = 0                  # bytes repetidos (retransmissão)
        self.joined = False           # começou no meio da conexão (sem ver o SYN)

    def push(self, seq, data, flags, now):
        out = []
        if flags & SYN:
            self.next = (seq + 1) & M32
            self.held.clear()
            self.held_bytes = 0
            self.gap_at = None
            if not data:
                return out
            seq = self.next
        if not data:
            if self.held and self.gap_at is not None and now - self.gap_at > self.GAP_S:
                self._skip(out)
            return out
        if self.next is None:
            self.next = seq
            self.joined = True
        diff = (seq - self.next) & M32
        if diff >= 0x80000000:
            diff -= 1 << 32
        if diff > 0:
            if seq not in self.held or len(self.held[seq][0]) < len(data):
                self.held_bytes += len(data) - (len(self.held[seq][0]) if seq in self.held else 0)
                self.held[seq] = (data, flags)
            if self.gap_at is None:
                self.gap_at = now
            if now - self.gap_at > self.GAP_S or self.held_bytes > self.MAX_HELD:
                self._skip(out)
            return out
        if diff < 0:
            if -diff >= len(data):
                self.dup += len(data)
                return out                        # tudo repetido
            self.dup += -diff
            data = data[-diff:]
        self._deliver(out, data, flags, False)
        self._drain(out)
        return out

    def _deliver(self, out, data, flags, gap):
        self.next = (self.next + len(data)) & M32
        self.total += len(data)
        out.append((data, bool(flags & PSH), gap))

    def _drain(self, out):
        """Entrega os adiantados que agora encaixam."""
        held = self.held
        while held:
            data = None
            if self.next in held:
                data, flags = held.pop(self.next)
                self.held_bytes -= len(data)
            else:
                for seq in list(held):
                    d = (seq - self.next) & M32
                    if d >= 0x80000000:                       # ficou para trás: sobra só o pedaço novo
                        old, flags = held.pop(seq)
                        self.held_bytes -= len(old)
                        cut = (1 << 32) - d
                        if cut < len(old):
                            data = old[cut:]
                            break
                        self.dup += len(old)
                if data is None:
                    break
            self._deliver(out, data, flags, False)
        if not held:
            self.gap_at = None

    def _skip(self, out):
        """Desiste do que falta: segue do adiantado mais próximo."""
        first = min(self.held, key=lambda s: (s - self.next) & M32)
        self.lost += (first - self.next) & M32
        self.gaps += 1
        data, flags = self.held.pop(first)
        self.held_bytes -= len(data)
        self.next = first
        self.gap_at = None
        self._deliver(out, data, flags, True)
        self._drain(out)
        if self.held:
            self.gap_at = time.time() if self.gap_at is None else self.gap_at


# --- do fluxo de bytes para os pacotes do Ragnarok --------------------------

class Framer:
    """Corta o fluxo em pacotes: `feed(dados, fim de rajada, buraco, t)` chama `emit(t, id, pacote)` para cada um.

    Quem manda junta os pacotes em rajadas e cada rajada acaba num pacote inteiro (o TCP marca o último segmento
    com PSH). Essas marcas são a rede de segurança: depois de um buraco, ao entrar no meio de uma conexão ou diante
    de um id fora da tabela, o corte recomeça numa marca. Um id desconhecido é medido pelo que vem depois dele até
    a marca (`_unknown`) e vai para `table.learn`; `note` recebe cada caso, para o diário da captura.

    `side` 1 (o que o jogo envia): cada pacote tem `trailer` byte(s) a mais no fim, que não entram no pacote
    entregue. `bad`: bytes sem corte nos últimos tempos, para quem usa desistir de uma conexão que não é do jogo."""

    MAX_PACKET = 0x8000
    CHAIN = 3                         # pacotes conhecidos em sequência que confirmam um corte

    def __init__(self, table, emit, note=None, side=0):
        self.table = table
        self.side = side
        self.lens = table.of(side)
        self.trailer = table.cz_trailer if side else 0
        self.emit = emit
        self.note = note              # função (tipo, id, detalhe) para o diário da captura
        self.buf = bytearray()
        self.base = 0                 # posição no fluxo do primeiro byte de buf
        self.marks = collections.deque()      # posições no fluxo onde uma rajada terminou
        self.times = collections.deque()      # (posição final do pedaço, t)
        self.synced = True
        self.skip = 0                 # bytes soltos no começo do fluxo, antes do primeiro pacote
        self.packets = 0
        self.unknown = 0              # pacotes de id fora da tabela (medidos pelas marcas)
        self.skipped = 0              # bytes jogados fora (sem conseguir cortar)
        self.resyncs = 0

    def lost_sync(self):
        """O fluxo pulou um buraco ou começou no meio: o que está guardado não serve; espera a próxima marca."""
        self.skipped += len(self.buf)
        self.base += len(self.buf)
        del self.buf[:]
        self.marks.clear()
        self.times.clear()
        self.synced = False
        self.resyncs += 1

    def feed(self, data, push, gap, t):
        if self.skip:
            n = min(self.skip, len(data))
            self.skip -= n
            self.base += n
            data = data[n:]
            if not data:
                return
        if gap:
            self.lost_sync()
        if not self.synced:
            # o pedaço começa onde o segmento começou: quase sempre o começo de um pacote. Confere antes de aceitar
            if self._chain(data, 0, len(data) if push else None) is False:
                self.skipped += len(data)
                self.base += len(data)
                return
            self.synced = True
        self.buf += data
        end = self.base + len(self.buf)
        self.times.append((end, t))
        if push:
            self.marks.append(end)
        self._parse()

    def _time_at(self, pos):
        """Quando chegou o byte que fechou o pacote que acaba em `pos` (posição no fluxo)."""
        times = self.times
        while len(times) > 1 and times[0][0] < pos:
            times.popleft()
        return times[0][1]

    def _parse(self):
        buf, lens, tr = self.buf, self.lens, self.trailer
        base, emit = self.base, self.emit
        p, n = 0, len(buf)
        while n - p >= 2:
            pid = buf[p] | (buf[p + 1] << 8)
            size = lens.get(pid)
            if size is None:
                size = self._unknown(p)
                if size == 0:
                    break                                 # ainda não dá para saber: espera mais dados
                if size < 0:                              # não deu: pula até a marca
                    self.skipped += -size
                    p -= size
                    continue
                self.unknown += 1
            elif size == -1:
                if n - p < 4:
                    break
                size = buf[p + 2] | (buf[p + 3] << 8)
                if size < 4:
                    # tamanho impossível: o corte está errado (dado corrompido); recomeça na próxima marca
                    skip = self._to_mark(p)
                    if skip == 0:
                        break
                    if self.note:
                        self.note("corte", pid, "tamanho %d num pacote variável; %d bytes pulados" % (size, skip))
                    self.skipped += skip
                    self.resyncs += 1
                    p += skip
                    continue
            if n - p < size + tr:
                break
            emit(self._time_at(base + p + size + tr), pid, bytes(buf[p:p + size]))
            self.packets += 1
            p += size + tr
        if p:
            del buf[:p]
            self.base = base + p
            marks = self.marks
            while marks and marks[0] <= self.base:
                marks.popleft()

    def _to_mark(self, p):
        """Bytes de `p` até a próxima marca (0 = ainda não chegou nenhuma)."""
        pos = self.base + p
        for m in self.marks:
            if m > pos:
                return m - pos
        return 0

    def _chain(self, buf, q, stop):
        """A partir de `q`, os pacotes se encaixam? True = sim (CHAIN conhecidos em sequência, ou chegou exatamente
        em `stop` com pelo menos um); False = não; None = faltam dados para dizer."""
        lens, tr = self.lens, self.trailer
        n = len(buf)
        count = 0
        while True:
            if stop is not None and q == stop:
                return True if count else None
            if count >= self.CHAIN:
                return True
            if stop is not None and q > stop:
                return False
            if n - q < 2:
                return None
            pid = buf[q] | (buf[q + 1] << 8)
            size = lens.get(pid)
            if size is None:
                return False
            if size == -1:
                if n - q < 4:
                    return None
                size = buf[q + 2] | (buf[q + 3] << 8)
                if size < 4 or size > self.MAX_PACKET:
                    return False
            q += size + tr
            count += 1

    def _unknown(self, p):
        """Um id fora da tabela em `p`. Devolve o tamanho do pacote (> 0), 0 para esperar mais dados, ou menos o
        número de bytes a pular quando não dá para medir."""
        buf, tr = self.buf, self.trailer
        pid = buf[p] | (buf[p + 1] << 8)
        to_mark = self._to_mark(p)
        if not to_mark:
            return 0                              # a rajada ainda não acabou
        stop = p + to_mark
        room = to_mark - tr                       # o maior tamanho que cabe até a marca
        how = None
        size = 0
        # 1) o u16 seguinte é o tamanho? (pacote variável: é o caso de quase todos os pacotes novos)
        if room >= 4:
            v = buf[p + 2] | (buf[p + 3] << 8)
            if 4 <= v <= room and (v == room or self._chain(buf, p + v + tr, stop)):
                size, how = v, -1
        # 2) um tamanho que este id já mostrou antes
        if not size:
            seen = self.table.learned[self.side].get(pid) or {}
            for cand, _n in sorted(seen.items(), key=lambda kv: -kv[1]):
                if 2 <= cand <= room and (cand == room or self._chain(buf, p + cand + tr, stop)):
                    size, how = cand, cand
                    break
        # 3) o menor tamanho com que o resto da rajada se encaixa em pacotes conhecidos
        if not size:
            for cand in range(2, room):
                if self._chain(buf, p + cand + tr, stop):
                    size, how = cand, cand
                    break
        # 4) a rajada inteira
        if not size and room >= 2:
            size, how = room, room
        if not size or size > self.MAX_PACKET:
            if self.note:
                self.note("pulo", pid, "%d bytes sem corte" % to_mark)
            self.resyncs += 1
            return -to_mark
        self.table.learn(self.side, pid, how)
        if self.note:
            # do que o JOGO envia só o tamanho: um pacote desconhecido dali pode levar o que não é para guardar
            self.note("novo", pid, "%d bytes%s%s" % (size, " (variável)" if how == -1 else "",
                                                     "" if self.side else ": " + bytes(buf[p:p + min(size, 48)]).hex()))
        return size


# --- conexões ---------------------------------------------------------------

class Flow:
    """Uma conexão TCP entre o jogo (cliente) e um servidor. `key` = (ip cliente, porta, ip servidor, porta)."""

    def __init__(self, key, t):
        self.key = key
        self.client, self.cport, self.server, self.sport = key
        self.started = t
        self.last = t
        self.s2c = Stream()           # servidor -> cliente
        self.c2s = Stream()           # cliente -> servidor
        self.state = None             # None = ainda não se sabe se é do jogo; True = é; False = não é
        self.pending = []             # segmentos guardados enquanto não se sabe
        self.pending_bytes = 0
        self.closed = False
        self.syn = False              # a conexão foi vista desde o começo
        self.pid = 0                  # processo dono (ao vivo)
        self.owned = None             # o Windows disse que é de um processo do jogo (ao vivo)
        self.frames = [None, None]    # Framer de cada sentido (0 = servidor->cliente), criados ao aceitar
        self.fin = None
        self.lead = 0                 # bytes soltos antes do primeiro pacote do servidor (4 no de personagens)
        self.user = None              # de quem usa (a sessão do jogo)

    def name(self):
        return "%s:%d > %s:%d" % (ip_text(self.client), self.cport, ip_text(self.server), self.sport)


class Capture:
    """Recebe quadros, separa as conexões e entrega os pacotes do jogo a `sink`:

      sink.flow_open(flow)                      a conexão passou a ser seguida
      sink.packet(flow, sentido, t, id, dados)  sentido 0 = servidor -> jogo, 1 = jogo -> servidor
      sink.flow_note(flow, tipo, id, detalhe)   diário (id novo, pulo...)
      sink.flow_close(flow)

    Uma conexão só é seguida se (1) `owner(flow)` disser que é de um processo do jogo, quando há `owner` (ao vivo:
    a lista de conexões do Windows; num arquivo não há), e (2) o que o servidor manda cortar em pacotes conhecidos
    (`looks_like_game`): o jogo também abre conexões HTTPS, que não interessam e nunca são lidas. `local`: os IPs
    desta máquina, para saber quem é o cliente quando a conexão já estava aberta; sem isso vale o SYN e, na falta
    dele, o endereço de rede local."""

    PENDING_MAX = 256 << 10           # bytes guardados de uma conexão ainda sem resposta
    PENDING_S = 6.0                   # ...e por quanto tempo, sem saber de quem é
    OWNED_S = 120.0                   # conexão do jogo ainda sem dados do servidor (parada): espera mais
    IDLE_S = 900.0
    GONE_S = 20.0                     # depois de fechada, o que ainda chegar da mesma conexão é resto
    WEB_PORTS = (80, 443, 8080, 8443)

    def __init__(self, table, sink, owner=None, local=None):
        self.table = table
        self.sink = sink
        self.owner = owner
        self.local = set(local or ())
        self.flows = {}
        self.gone = {}                # conexão fechada -> quando
        self.frames = 0
        self.tcp = 0
        self.ignored = 0
        self.followed = 0
        self.refused = []             # conexões do jogo que não eram do protocolo: (porta, bytes, tamanhos, 2 bytes)
        self._refused_seen = set()
        self._sweep = 0.0

    # um quadro da placa
    def frame(self, t, linktype, data):
        self.frames += 1
        seg = decode_frame(linktype, data)
        if seg is None:
            return
        self.tcp += 1
        self.segment(t, *seg)

    def segment(self, t, src, dst, sport, dport, seq, flags, data):
        flows = self.flows
        key = (src, sport, dst, dport)
        flow = flows.get(key)
        if flow is not None:
            side = 1                              # cliente -> servidor
        else:
            key = (dst, dport, src, sport)
            flow = flows.get(key)
            side = 0
            if flow is None:
                # conexão nova: quem é o cliente?
                if flags & SYN:
                    client_first = not flags & ACK            # SYN puro sai do cliente
                elif self.local:
                    if src not in self.local and dst not in self.local:
                        self.ignored += 1
                        return
                    client_first = src in self.local and (dst not in self.local or sport > dport)
                else:
                    ps, pd = is_private(src), is_private(dst)
                    client_first = ps if ps != pd else sport > dport
                key = (src, sport, dst, dport) if client_first else (dst, dport, src, sport)
                side = 1 if client_first else 0
                gone = self.gone.get(key)
                if gone is not None:
                    if not flags & SYN and t - gone < self.GONE_S:
                        return                    # resto de uma conexão que já fechou
                    del self.gone[key]
                if flags & (FIN | RST) and not data:
                    return
                flow = flows[key] = Flow(key, t)
                flow.syn = bool(flags & SYN)
        flow.last = t
        if flow.state is False:
            if flags & (FIN | RST):
                self._forget(flow, t)
            return
        if flow.state is None:
            flow.pending.append((t, side, seq, flags, data))
            flow.pending_bytes += len(data)
            verdict = self._verdict(flow)
            if verdict is None:
                limit = self.OWNED_S if flow.owned else self.PENDING_S
                if flags & (FIN | RST) or flow.pending_bytes > self.PENDING_MAX or t - flow.started > limit:
                    verdict = False
                else:
                    return
            if not verdict:
                if flow.owned and flow.sport not in self.WEB_PORTS:
                    got = [d for _t, sd, _s, _f, d in flow.pending if sd == 0 and d]
                    key = (flow.sport, got[0][:2].hex() if got else "")
                    if got and key not in self._refused_seen and len(self._refused_seen) < 64:
                        self._refused_seen.add(key)
                        self.refused.append((flow.sport, sum(len(d) for d in got), [len(d) for d in got[:6]], key[1]))
                flow.state = False
                flow.pending = []
                if flags & (FIN | RST):
                    self._forget(flow, t)
                return
            self._accept(flow)
            return
        self._data(flow, t, side, seq, flags, data)
        if t - self._sweep > 30:
            self._sweep = t
            for f in [f for f in flows.values() if t - f.last > self.IDLE_S]:
                self._close(f, t)
            for k in [k for k, when in self.gone.items() if t - when > self.GONE_S]:
                del self.gone[k]

    def _verdict(self, flow):
        if flow.sport in self.WEB_PORTS:
            return False
        if self.owner is not None and flow.owned is None:
            flow.owned = self.owner(flow)
        if flow.owned is False:
            return False
        if self.owner is not None and flow.owned is None:
            return None
        return self.looks_like_game(flow)

    def looks_like_game(self, flow):
        """O que o servidor mandou até agora corta em pacotes conhecidos? Um site (TLS, HTTP) cai no primeiro
        byte; o jogo passa com folga. Numa conexão pega no meio, basta um segmento que comece num pacote."""
        segs = [d for _t, side, _seq, f, d in flow.pending if side == 0 and d]
        if not segs:
            return None
        first = segs[0]
        if len(first) >= 3 and 0x14 <= first[0] <= 0x17 and first[1] == 3 and first[2] <= 4:
            return False                          # TLS
        probe = Framer(self.table, None)
        if flow.syn:
            segs = self._in_order(flow)
            if not segs:
                return None
            old = self._by_table(flow, probe, b"".join(segs))
            if old:
                return True
            new = self._by_shape(flow, segs)
            if new:
                return True
            return None if old is None or new is None else False
        # pega no meio: os segmentos na ordem do fluxo (podem ter chegado trocados); basta um que comece num pacote
        # e do qual o resto se encaixe
        rows = sorted({seq: d for _t, side, seq, _f, d in flow.pending if side == 0 and d}.items())
        joined, starts = b"", []
        nxt = None
        for seq, d in rows:
            if nxt is not None and seq != nxt:
                break                             # buraco: o que vem depois ainda não dá para emendar
            starts.append(len(joined))
            joined += d
            nxt = (seq + len(d)) & M32
        for at in starts:
            if probe._chain(joined, at, None) or probe._chain(joined, at, len(joined)):
                return True
        return False if len(segs) >= 12 and len(joined) >= 256 else None

    @staticmethod
    def _in_order(flow):
        """O que o servidor mandou numa conexão vista desde o começo, na ordem do fluxo: sem os segmentos repetidos e
        só até o primeiro buraco (um segmento que chegou antes do anterior espera por ele)."""
        rows, first = {}, None
        for _t, side, seq, flags, d in flow.pending:
            if side:
                continue
            if flags & SYN:
                first = (seq + 1) & M32
                if d:
                    seq = first
            if d and len(d) > len(rows.get(seq, b"")):
                rows[seq] = d
        out, nxt = [], first
        for seq, d in sorted(rows.items()):
            if nxt is not None and seq != nxt:
                if out or first is not None:
                    break                         # falta um pedaço antes deste
            out.append(d)
            nxt = (seq + len(d)) & M32
        return out

    def _by_table(self, flow, probe, got):
        """Conexão vista desde o começo: o que o servidor mandou corta em pacotes da tabela? True, False, ou None
        enquanto faltam dados."""
        ok = probe._chain(got, 0, None)
        if ok is None and len(got) >= 2:
            # poucos dados ainda: o primeiro id precisa pelo menos existir
            if (got[0] | (got[1] << 8)) in self.table.lens:
                return None
            ok = False
        if ok is False and len(got) >= 8:
            # o servidor de personagens manda a conta em 4 bytes soltos antes do primeiro pacote
            ok = probe._chain(got, 4, None)
            if ok:
                flow.lead = 4
            elif ok is None and (got[4] | (got[5] << 8)) in self.table.lens and len(got) < 64:
                return None
        elif ok is False and len(got) < 8:
            return None
        return bool(ok) if ok is not None else None

    def _by_shape(self, flow, segs):
        """A conferência pelo formato, para a conexão vista desde o começo que traz ids fora da tabela (a tela de
        personagens do ROLatam: em 2026-12-02 ela era recusada inteira, com segmentos de 4, 36, 4, 529, 529 e 529
        bytes). Cada rajada do servidor (um segmento) acaba junto com um pacote, e o pacote de tamanho variável diz
        o próprio tamanho. Passa com 3 pacotes encaixados e, entre eles, 2 da tabela; ou, quando o servidor começa
        pelos 4 bytes soltos da conta (só o de personagens faz isso), 2 que dizem o próprio tamanho e fecham a
        rajada. True, False, ou None enquanto faltam dados."""
        lens = self.table.lens
        ends, total = [], 0
        for d in segs:
            total += len(d)
            ends.append(total)
        got = b"".join(segs)
        n = len(got)
        maybe = False
        for lead in ((4,) if len(segs[0]) == 4 else (0, 4)):
            known = sized = count = 0
            q, ok = lead, True
            while n - q >= 2:
                pid = got[q] | (got[q + 1] << 8)
                size = lens.get(pid)
                if size is None or size == -1:
                    if n - q < 4:
                        break
                    v = got[q + 2] | (got[q + 3] << 8)
                    if size == -1:
                        if v < 4 or v > Framer.MAX_PACKET:
                            ok = False
                            break
                        if q + v > n:
                            break                     # o resto do pacote ainda não chegou
                        size = v
                        known += 1
                        sized += (q + v) in ends
                    elif v >= 4 and (q + v) in ends:
                        size = v                      # id novo que diz o próprio tamanho e fecha a rajada
                        sized += 1
                    else:
                        size = min(e for e in ends if e > q) - q      # id novo: vai até o fim da rajada
                        if size < 2:
                            ok = False
                            break
                elif q + size > n:
                    break
                else:
                    known += 1
                q += size
                count += 1
            if ok and count >= 3 and q in ends and (known >= 2 or (lead == 4 and sized >= 2)):
                flow.lead = lead                      # (o último pacote fechou uma rajada: o corte bate com o fluxo)
                return True
            if ok and count < 6:
                maybe = True
        return None if maybe else False

    def _accept(self, flow):
        flow.state = True
        self.followed += 1
        flow.frames = [Framer(self.table, self._emitter(flow, 0), self._noter(flow, 0), 0),
                       Framer(self.table, self._emitter(flow, 1), self._noter(flow, 1), 1)]
        flow.frames[0].skip = flow.lead
        self.sink.flow_open(flow)
        pending, flow.pending = flow.pending, []
        for t, side, seq, flags, data in pending:
            self._data(flow, t, side, seq, flags, data)

    def _emitter(self, flow, side):
        packet = self.sink.packet
        return lambda t, pid, data: packet(flow, side, t, pid, data)

    def _noter(self, flow, side):
        note = self.sink.flow_note
        return lambda kind, pid, detail: note(flow, side, kind, pid, detail)

    def _data(self, flow, t, side, seq, flags, data):
        stream = flow.c2s if side else flow.s2c
        framer = flow.frames[side]
        first = stream.next is None
        for chunk, push, gap in stream.push(seq, data, flags, t):
            if first and stream.joined:
                framer.synced = False             # entrou no meio: o primeiro pedaço precisa provar que é um começo
                first = False
            framer.feed(chunk, push, gap, t)
        if side == 0 and framer.skipped > 8192 and framer.skipped > flow.s2c.total // 2:
            # mais lixo que pacote: não é o protocolo do jogo (ou a tabela não serve para este servidor)
            self.sink.flow_note(flow, 0, "desistiu", 0, "%d de %d bytes sem corte" % (framer.skipped, flow.s2c.total))
            self._close(flow, t)
            flow.state = False
            self.flows[flow.key] = flow
            return
        if flags & (FIN | RST) and not flow.closed:
            # o outro sentido ainda pode ter dados a caminho; fecha quando os dois acabarem ou no RST
            if flags & RST or flow.fin not in (None, side):
                self._close(flow, t)
            else:
                flow.fin = side

    def _forget(self, flow, t):
        self.flows.pop(flow.key, None)
        self.gone[flow.key] = t

    def _close(self, flow, t=None):
        if flow.closed:
            return
        flow.closed = True
        self._forget(flow, flow.last if t is None else t)
        if flow.state:
            self.sink.flow_close(flow)

    def close_all(self):
        for flow in list(self.flows.values()):
            self._close(flow)

    def tick(self, now):
        """Sem quadros chegando: fecha buracos vencidos (o que falta não vem mais)."""
        for flow in list(self.flows.values()):
            if flow.state:
                for side, stream in ((0, flow.s2c), (1, flow.c2s)):
                    if stream.held and stream.gap_at is not None and now - stream.gap_at > stream.GAP_S:
                        for chunk, push, gap in stream.push(stream.next, b"", 0, now):
                            flow.frames[side].feed(chunk, push, gap, now)


# --- arquivos .pcap / .pcapng ----------------------------------------------

class PcapFile:
    """Lê um arquivo de captura do Wireshark (.pcapng ou .pcap): iterar dá (t em segundos, tipo de enlace, quadro)."""

    def __init__(self, path):
        self.path = path

    def __iter__(self):
        with open(self.path, "rb") as f:
            head = f.read(4)
            f.seek(0)
            if head == b"\x0a\x0d\x0d\x0a":
                yield from self._pcapng(f)
            else:
                yield from self._pcap(f)

    @staticmethod
    def _pcap(f):
        head = f.read(24)
        if len(head) < 24:
            return
        magic = struct.unpack("<I", head[:4])[0]
        if magic in (0xA1B2C3D4, 0xA1B23C4D):
            e = "<"
        elif magic in (0xD4C3B2A1, 0x4D3CB2A1):
            e = ">"
            magic = struct.unpack(">I", head[:4])[0]
        else:
            raise ValueError("não é um arquivo de captura")
        frac = 1e-9 if magic == 0xA1B23C4D else 1e-6
        link = struct.unpack(e + "I", head[20:24])[0]
        while True:
            h = f.read(16)
            if len(h) < 16:
                return
            sec, sub, cap, _orig = struct.unpack(e + "IIII", h)
            data = f.read(cap)
            if len(data) < cap:
                return
            yield sec + sub * frac, link, data

    @staticmethod
    def _pcapng(f):
        e = "<"
        ifaces = []                               # (tipo de enlace, unidade de tempo em s)
        while True:
            h = f.read(8)
            if len(h) < 8:
                return
            btype, blen = struct.unpack(e + "II", h)
            if btype == 0x0A0D0D0A:
                magic = f.read(4)
                e = "<" if magic == b"\x4d\x3c\x2b\x1a" else ">"
                blen = struct.unpack(e + "I", h[4:])[0]
                body = magic + f.read(blen - 12)
                ifaces = []
            else:
                if blen < 12:
                    return
                body = f.read(blen - 8)
            if len(body) < blen - 8 and btype != 0x0A0D0D0A:
                return
            body = body[:-4] if btype != 0x0A0D0D0A else body[:-4]
            if btype == 1:                        # interface
                link = struct.unpack_from(e + "H", body)[0]
                unit = 1e-6
                p = 8
                while p + 4 <= len(body):
                    code, ln = struct.unpack_from(e + "HH", body, p)
                    if code == 0:
                        break
                    if code == 9 and ln >= 1:     # if_tsresol
                        r = body[p + 4]
                        unit = 2.0 ** -(r & 0x7F) if r & 0x80 else 10.0 ** -r
                    p += 4 + ((ln + 3) & ~3)
                ifaces.append((link, unit))
            elif btype == 6 and len(body) >= 20:  # pacote
                iface, hi, lo, cap, _orig = struct.unpack_from(e + "IIIII", body)
                link, unit = ifaces[iface] if iface < len(ifaces) else (LINK_ETHERNET, 1e-6)
                yield ((hi << 32) | lo) * unit, link, body[20:20 + cap]
            elif btype == 3 and len(body) >= 4:   # pacote simples (sem tempo)
                link = ifaces[0][0] if ifaces else LINK_ETHERNET
                yield 0.0, link, body[4:]


# --- o Windows: processos do jogo e as conexões de cada um -------------------

GAME_EXES = ("ragexe.exe",)


def game_pids(names=GAME_EXES):
    """{pid} dos processos do jogo abertos agora (só a lista de processos do Windows: nenhum é aberto)."""
    if os.name != "nt":
        return set()
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]
    out = set()
    try:
        k32 = ctypes.windll.kernel32
        k32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
        k32.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        k32.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        snap = k32.CreateToolhelp32Snapshot(2, 0)
        if not snap or snap == ctypes.c_void_p(-1).value:
            return out
        try:
            e = Entry()
            e.dwSize = ctypes.sizeof(Entry)
            ok = k32.Process32FirstW(snap, ctypes.byref(e))
            while ok:
                if e.szExeFile.lower() in names:
                    out.add(e.th32ProcessID)
                ok = k32.Process32NextW(snap, ctypes.byref(e))
        finally:
            k32.CloseHandle(snap)
    except Exception:  # noqa: BLE001
        pass
    return out


def tcp_table():
    """As conexões TCP (IPv4) abertas no Windows: [(pid, ip local, porta local, ip remoto, porta remota)], com os
    IPs em bytes. É a mesma lista do `netstat -o`; não precisa de administrador."""
    if os.name != "nt":
        return []
    import ctypes
    from ctypes import wintypes
    out = []
    try:
        iph = ctypes.windll.iphlpapi
        size = wintypes.DWORD(0)
        iph.GetExtendedTcpTable(None, ctypes.byref(size), False, 2, 4, 0)       # AF_INET, OWNER_PID_CONNECTIONS
        for _try in range(3):
            buf = ctypes.create_string_buffer(size.value + 1024)
            size = wintypes.DWORD(len(buf))
            if iph.GetExtendedTcpTable(buf, ctypes.byref(size), False, 2, 4, 0) == 0:
                break
        else:
            return out
        raw = buf.raw
        n = struct.unpack_from("<I", raw)[0]
        for i in range(n):
            o = 4 + i * 24
            if o + 24 > len(raw):
                break
            _state, laddr, lport, raddr, rport, pid = struct.unpack_from("<I4sI4sII", raw, o)
            out.append((pid, laddr, ((lport & 0xFF) << 8) | ((lport >> 8) & 0xFF),
                        raddr, ((rport & 0xFF) << 8) | ((rport >> 8) & 0xFF)))
    except Exception:  # noqa: BLE001
        pass
    return out


def local_ipv4():
    """Os endereços IPv4 desta máquina que podem ter o jogo conectado (os de onde saem conexões agora, mais os do
    nome da máquina), em bytes; sem o de loopback."""
    import socket
    found = []
    for _pid, laddr, _lp, _raddr, _rp in tcp_table():
        if laddr[0] != 127 and laddr != b"\0\0\0\0" and laddr not in found:
            found.append(laddr)
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            b = socket.inet_aton(ip)
            if b[0] != 127 and b not in found:
                found.append(b)
    except OSError:
        pass
    return found


class GamePorts:
    """De quem é cada conexão: consulta a lista do Windows (no máximo a cada REFRESH_S) e responde se a conexão
    (ip local, porta local, ip remoto, porta remota) é de um processo do jogo. True, False, ou None quando a
    conexão ainda não apareceu na lista (acabou de abrir)."""

    REFRESH_S = 0.4

    def __init__(self, names=GAME_EXES):
        self.names = names
        self.pids = set()
        self.conns = {}               # (ip local, porta local, ip remoto, porta remota) -> pid
        self._at = 0.0
        self._pids_at = 0.0

    def refresh(self, now=None, force=False):
        now = time.time() if now is None else now
        if not force and now - self._at < self.REFRESH_S:
            return
        self._at = now
        if force or now - self._pids_at > 2.0:
            self._pids_at = now
            self.pids = game_pids(self.names)
        self.conns = {(la, lp, ra, rp): pid for pid, la, lp, ra, rp in tcp_table()}

    def owner(self, key):
        return self.conns.get(key)

    def servers(self, web=(80, 443, 8080, 8443)):
        """Os IPs com que os processos do jogo estão falando agora (fora os da web)."""
        return frozenset(ra for (_la, _lp, ra, rp), pid in self.conns.items() if pid in self.pids and rp not in web)

    def judge(self, flow):
        key = flow.key
        pid = self.conns.get(key)
        if pid is None:
            self.refresh()
            pid = self.conns.get(key)
            if pid is None:
                return None
        flow.pid = pid
        return pid in self.pids


# --- fontes ao vivo -----------------------------------------------------------

class Source(threading.Thread):
    """Uma fonte de quadros ao vivo: uma thread que põe (t, tipo de enlace, quadro) em `queue`."""

    kind = "?"

    def __init__(self, queue, label=""):
        super().__init__(daemon=True)
        self.queue = queue
        self.label = label
        self.error = None
        self.stopping = False
        self.received = 0
        self.dropped = 0              # quadros que o driver disse ter perdido
        # os IPs dos servidores do jogo (4 bytes cada): só o que vai ou vem deles entra na fila. None = tudo (sem
        # saber ainda); vazio = nada (o jogo não está aberto). Quem usa troca o conjunto inteiro de uma vez
        self.allow = None
        self.passed = 0

    def stop(self):
        self.stopping = True

    def stats(self):
        return self.received, self.dropped


_NPCAP = None
NPCAP_KEY = r"SYSTEM\CurrentControlSet\Services\npcap\Parameters"      # onde a instalação do Npcap se registra


def _npcap_dir():
    return os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "System32", "Npcap")


def npcap_installed():
    """O Npcap está instalado por inteiro? Os dois arquivos dele e o driver registrado no Windows (a instalação
    escreve os arquivos primeiro e o driver depois). Só olha, não carrega nada: é assim que o widget nota, na hora,
    que a pessoa acabou de instalar o Npcap."""
    if os.name != "nt":
        return False
    folder = _npcap_dir()
    if not (os.path.exists(os.path.join(folder, "wpcap.dll")) and os.path.exists(os.path.join(folder, "Packet.dll"))):
        return False
    try:
        import winreg
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, NPCAP_KEY))
    except (ImportError, OSError):
        return False
    return True


def npcap(fresh=False):
    """A biblioteca do Npcap (wpcap.dll), ou None se a pessoa não tem o Npcap instalado. O "não tem" fica guardado
    enquanto o processo durar; com `fresh` olha de novo (o widget: quem instala o Npcap com o programa aberto passa
    a usá-lo no clique seguinte, sem fechar nada)."""
    global _NPCAP
    if _NPCAP is not None and not (fresh and _NPCAP is False):
        return _NPCAP or None
    _NPCAP = False
    if os.name != "nt":
        return None
    import ctypes
    folder = _npcap_dir()
    try:
        if not os.path.exists(os.path.join(folder, "wpcap.dll")):
            return None
        ctypes.WinDLL(os.path.join(folder, "Packet.dll"))
        lib = ctypes.CDLL(os.path.join(folder, "wpcap.dll"))
    except OSError:
        return None
    vp, cp, ci = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int
    lib.pcap_findalldevs.argtypes = [ctypes.POINTER(vp), cp]
    lib.pcap_freealldevs.argtypes = [vp]
    lib.pcap_freealldevs.restype = None
    lib.pcap_create.restype = vp
    lib.pcap_create.argtypes = [cp, cp]
    for name in ("pcap_set_snaplen", "pcap_set_promisc", "pcap_set_timeout", "pcap_set_immediate_mode",
                 "pcap_set_buffer_size"):
        getattr(lib, name).argtypes = [vp, ci]
    lib.pcap_activate.argtypes = [vp]
    lib.pcap_datalink.argtypes = [vp]
    lib.pcap_close.argtypes = [vp]
    lib.pcap_close.restype = None
    lib.pcap_geterr.argtypes = [vp]
    lib.pcap_geterr.restype = cp
    lib.pcap_compile.argtypes = [vp, vp, cp, ci, ctypes.c_uint]
    lib.pcap_setfilter.argtypes = [vp, vp]
    lib.pcap_freecode.argtypes = [vp]
    lib.pcap_freecode.restype = None
    lib.pcap_next_ex.argtypes = [vp, ctypes.POINTER(vp), ctypes.POINTER(vp)]
    lib.pcap_stats.argtypes = [vp, vp]
    _NPCAP = lib
    return lib


def npcap_admin_only():
    """O Npcap foi instalado com "só administradores podem capturar"? (Aí a captura por ele também precisa ser
    aberta como administrador.) False quando não dá para saber."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, NPCAP_KEY) as k:
            return bool(winreg.QueryValueEx(k, "AdminOnly")[0])
    except (ImportError, OSError):
        return False


def npcap_devices():
    """As placas que o Npcap vê: [(nome para abrir, descrição, [IPv4 em bytes])]."""
    lib = npcap()
    if lib is None:
        return []
    import ctypes
    out = []
    err = ctypes.create_string_buffer(256)
    head = ctypes.c_void_p()
    if lib.pcap_findalldevs(ctypes.byref(head), err) != 0:
        return out
    ptr = ctypes.sizeof(ctypes.c_void_p)
    try:
        dev = head.value
        while dev:
            nxt, name, desc, addrs = struct.unpack("PPPP", ctypes.string_at(dev, 4 * ptr))
            ips = []
            a = addrs
            while a:
                anxt, sa = struct.unpack("PP", ctypes.string_at(a, 2 * ptr))
                if sa:
                    fam = struct.unpack("<H", ctypes.string_at(sa, 2))[0]
                    if fam == 2:
                        ips.append(ctypes.string_at(sa + 4, 4))
                a = anxt
            out.append((ctypes.string_at(name) if name else b"",
                        ctypes.string_at(desc).decode("mbcs", "replace") if desc else "", ips))
            dev = nxt
    finally:
        lib.pcap_freealldevs(head)
    return out


class NpcapLive(Source):
    """Uma placa aberta pelo Npcap, com o filtro no próprio driver (só TCP chega aqui). Sem modo promíscuo: só o
    tráfego desta máquina."""

    kind = "npcap"
    FILTER = b"tcp and not port 443 and not port 80"      # o jogo não usa as portas da web para o mapa

    def __init__(self, queue, device, label="", bpf=None):
        import ctypes
        super().__init__(queue, label)
        lib = npcap()
        if lib is None:
            raise OSError("Npcap não instalado")
        self.lib = lib
        err = ctypes.create_string_buffer(256)
        h = lib.pcap_create(device, err)
        if not h:
            raise OSError("Npcap: %s" % err.value.decode("mbcs", "replace"))
        self.handle = h
        lib.pcap_set_snaplen(h, 65535)
        lib.pcap_set_promisc(h, 0)
        lib.pcap_set_timeout(h, 100)
        lib.pcap_set_immediate_mode(h, 1)
        lib.pcap_set_buffer_size(h, 16 << 20)
        rc = lib.pcap_activate(h)
        if rc < 0:
            msg = (lib.pcap_geterr(h) or b"").decode("mbcs", "replace")
            lib.pcap_close(h)
            raise OSError("Npcap não abriu a placa (%d): %s" % (rc, msg))
        self.link = lib.pcap_datalink(h)
        prog = ctypes.create_string_buffer(16)
        if lib.pcap_compile(h, prog, bpf or self.FILTER, 1, 0xFFFFFFFF) == 0:
            lib.pcap_setfilter(h, prog)
            lib.pcap_freecode(prog)

    def run(self):
        import ctypes
        lib, h, put, link = self.lib, self.handle, self.queue.put, self.link
        hdr, data = ctypes.c_void_p(), ctypes.c_void_p()
        string_at = ctypes.string_at
        # onde ficam os IPs no quadro: depois do cabeçalho Ethernet (14) ou direto (IP puro, nos túneis de VPN)
        ip_at = {LINK_ETHERNET: 14, LINK_RAW: 0, DLT_RAW: 0, LINK_IPV4: 0, LINK_NULL: 4}.get(link)
        try:
            while not self.stopping:
                rc = lib.pcap_next_ex(h, ctypes.byref(hdr), ctypes.byref(data))
                if rc == 1:
                    sec, usec, cap, _ln = struct.unpack("<llII", string_at(hdr.value, 16))
                    self.received += 1
                    frame = string_at(data.value, cap)
                    allow = self.allow
                    if allow is not None and ip_at is not None and cap >= ip_at + 20 and frame[ip_at] >> 4 == 4 \
                            and (ip_at != 14 or frame[12:14] == b"\x08\x00") \
                            and frame[ip_at + 12:ip_at + 16] not in allow and frame[ip_at + 16:ip_at + 20] not in allow:
                        continue
                    self.passed += 1
                    put((sec + usec * 1e-6, link, frame))
                elif rc == 0:
                    continue
                else:
                    if not self.stopping:
                        self.error = (lib.pcap_geterr(h) or b"").decode("mbcs", "replace") or "fim"
                    break
        finally:
            st = ctypes.create_string_buffer(24)
            if lib.pcap_stats(h, st) == 0:
                _recv, drop, ifdrop = struct.unpack_from("<III", st.raw)
                self.dropped = drop + ifdrop
            self.handle = None
            lib.pcap_close(h)

    def stats(self):
        """(recebidos, perdidos pelo driver) agora."""
        import ctypes
        h = self.handle
        st = ctypes.create_string_buffer(24)
        if h and self.is_alive() and self.lib.pcap_stats(h, st) == 0:
            _recv, drop, ifdrop = struct.unpack_from("<III", st.raw)
            self.dropped = drop + ifdrop
        return self.received, self.dropped


class PcapReplay(Source):
    """Toca um arquivo de captura no ritmo em que foi gravado (vezes `speed`), com o relógio de agora: para testar
    o programa inteiro (processo de captura, widget) sem depender do jogo aberto."""

    kind = "arquivo"

    def __init__(self, queue, path, speed=1.0):
        super().__init__(queue, os.path.basename(path))
        self.path = path
        self.speed = max(0.01, float(speed))

    def run(self):
        start = time.time()
        first = None
        try:
            for t, link, frame in PcapFile(self.path):
                if self.stopping:
                    break
                if first is None:
                    first = t
                due = start + (t - first) / self.speed
                wait = due - time.time()
                if wait > 0:
                    time.sleep(min(wait, 5.0))
                self.received += 1
                self.queue.put((due, link, frame))
        except (OSError, ValueError) as e:
            self.error = str(e)


def is_admin():
    if os.name != "nt":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # noqa: BLE001
        return False


def open_sources(queue, backend="npcap", ips=None, have=()):
    """Abre as fontes ao vivo que faltam, pelo Npcap (a única fonte ao vivo; `backend` fica só pela assinatura). Uma
    fonte por placa com IPv4 (`ips`: só as placas com um destes); `have`: os rótulos das que já estão abertas.
    Devolve (fontes novas, ainda não iniciadas; "npcap"; erros)."""
    if npcap() is None:
        return [], "npcap", ["Npcap não instalado"]
    errors = []
    sources = []
    found = 0
    for name, desc, dev_ips in npcap_devices():
        # sem o loopback e sem as placas desligadas (169.254: sem rede)
        mine = [ip for ip in dev_ips if ip[0] != 127 and tuple(ip[:2]) != (169, 254) and (not ips or ip in ips)]
        if not mine:
            continue
        found += 1
        label = "%s (%s)" % (desc, ", ".join(ip_text(i) for i in mine))
        if label in have:
            continue
        try:
            sources.append(NpcapLive(queue, name, label))
        except OSError as e:
            errors.append(str(e))
    return sources, "npcap", errors or ([] if found else ["nenhuma placa com IPv4"])
