"""Leitor de replays do Ragnarok Online (.rrf, versao 0.05).

Formato (conferido com os replays do ROLatam e com o projeto rrfparser, MIT,
https://github.com/adsonpleal/rrfparser):

  0x00  texto "<< Ragnarok Replay File Version 0.05 >>" (100 bytes)
  0x64  versao u8 (=5), assinatura "GAR"
  0x68  data/hora da gravacao: ano i16, mes u8, dia u8, (pad) u8, hora u8, min u8, seg u8
  0x70  tabela de containers: tipo u16, tamanho i32, offset i32 (10 bytes cada)

Cada container generico e uma lista de chunks (id i16, tamanho i32, dados). O
container tipo 1 e o fluxo de pacotes: fica no fim do arquivo, tem tamanho 0
na tabela e cresce enquanto a gravacao acontece. Cada registro do fluxo:

  id i32, tempo i32 (ms desde o inicio), tamanho u16, dados (pacote servidor->cliente)

Tudo e ofuscado com XOR por palavra de 32 bits: chave(i) = (k1 + i + 1) * k2,
com k1/k2 derivados da data/hora do cabecalho. Bytes que sobram depois da
ultima palavra inteira ficam em claro.
"""

import re
import struct

MAGIC = b"<< Ragnarok Replay File Version"
TABLE_OFFSET = 0x70
DESC_SIZE = 10
REC_HEADER = 10
M32 = 0xFFFFFFFF

CT_PACKET_STREAM = 1
CT_REPLAY_DATA = 2
CT_SESSION = 3
CT_INITIAL_ENTITIES = 15


def _s32(v):
    v &= M32
    return v - (1 << 32) if v & 0x80000000 else v


class Keys:
    __slots__ = ("k1", "k2", "_cache")

    def __init__(self, year, month, day, hour, minute, second):
        self.k1 = _s32((year & 0xFFFF) | (month << 16) | (day << 24)) >> 5
        self.k2 = _s32((hour << 8) | (minute << 16) | (second << 24)) >> 3
        self._cache = b""

    def stream(self, nwords):
        """Bytes da chave para as primeiras `nwords` palavras (com cache)."""
        need = nwords * 4
        if len(self._cache) < need:
            n = max(nwords, 64, len(self._cache) // 2)
            k1, k2 = self.k1, self.k2
            self._cache = struct.pack("<%dI" % n, *[((k1 + i + 1) * k2) & M32 for i in range(n)])
        return self._cache[:need]


def decrypt(data, keys):
    n = len(data) // 4
    if not n:
        return bytes(data)
    body = int.from_bytes(data[:n * 4], "little") ^ int.from_bytes(keys.stream(n), "little")
    return body.to_bytes(n * 4, "little") + bytes(data[n * 4:])


def decrypt_head(data, keys):
    """So os 2 primeiros bytes (id do pacote), sem decifrar o resto."""
    if len(data) < 4:
        return data[0] | (data[1] << 8) if len(data) >= 2 else -1
    w = int.from_bytes(data[:4], "little") ^ int.from_bytes(keys.stream(1), "little")
    return w & 0xFFFF


FIRST_CONTAINER = 0x174
# Todo container abre com um chunk marcador de tamanho 0 e id proprio; esses ids
# nunca aparecem no meio de um container (conferido em 19 replays).
CONTAINER_MARKERS = {8000: 24, 1000: 3, 2000: 4, 3500: 6, 4000: 7, 4500: 8, 5000: 9, 5500: 10,
                     6500: 12, 7000: 13, 13000: 22, 19000: 18, 10000: 15, 15000: 16, 17000: 17,
                     14000: 23, 25000: 20, 20000: 19, 26000: 21, 950: 2}


def _stream_start_ok(buf, pos):
    """O fluxo sempre comeca com um registro id=0, tempo=0 (cabecalho em claro)."""
    if pos + REC_HEADER + 2 > len(buf):
        return False
    rid, t, ln = struct.unpack_from("<iiH", buf, pos)
    return rid == 0 and t == 0 and 2 <= ln < 4096


def _marker_at(buf, pos, keys):
    """Tipo do container que comeca em `pos`, ou None.

    O marcador e decifrado com a chave recomecando em `pos`. Testa tambem o caso
    de o container acabar dentro dele (bytes depois da 1a palavra em claro).
    """
    raw = buf[pos:pos + 8]
    if len(raw) < 6:
        return None
    dec = decrypt(raw, keys)
    for hdr in (dec[:6], dec[:4] + raw[4:6]):
        cid, clen = struct.unpack_from("<hi", hdr)
        if clen == 0 and cid in CONTAINER_MARKERS:
            return CONTAINER_MARKERS[cid]
    return None


def _boundary(buf, pos, keys):
    return _stream_start_ok(buf, pos) or _marker_at(buf, pos, keys) is not None


def _container_size(buf, start, keys):
    """Tamanho do container que comeca em `start` (None se ainda nao der para saber).

    A cifra recomeca em cada container, e os 1-3 bytes depois da ultima palavra
    inteira ficam em claro. O fim e onde comeca o proximo marcador (ou o fluxo).
    Nao da para confiar so em "o cabecalho parece valido": com a gravacao
    comecando a 0 h a chave fica fraca (metade de cada palavra sem cifra).
    """
    dec = decrypt(buf[start:], keys)
    room = len(buf) - start
    q = 6                                       # pula o marcador (tamanho 0)
    while q + 6 <= room:
        if _boundary(buf, start + q, keys):
            return q
        # o fim (em claro) caiu dentro deste cabecalho?
        for b in range(((q + 3) // 4) * 4, q + 7, 4):
            if b <= q:
                continue
            hdr = bytearray(buf[start + q:start + q + 6])
            hdr[:b - q] = dec[q:b]
            _cid, clen = struct.unpack_from("<hi", bytes(hdr))
            end = q + 6 + clen
            if 0 <= clen <= room - q - 6 and end % 4 and end - end % 4 == b and _boundary(buf, start + end, keys):
                return end
        _cid, clen = struct.unpack_from("<hi", dec, q)
        if not 0 <= clen <= room - q - 6:
            return None
        q += 6 + clen
    return None


def scan_containers(buf, keys, max_containers=40):
    """Acha os containers e o inicio do fluxo sem a tabela do cabecalho.
    Devolve ([(tipo, tamanho, offset)...], offset_do_fluxo) ou None."""
    found = []
    pos = FIRST_CONTAINER
    while not (found and _stream_start_ok(buf, pos)):
        ctype = _marker_at(buf, pos, keys)
        size = _container_size(buf, pos, keys) if ctype is not None else None
        if not size or len(found) >= max_containers:
            return None
        found.append((ctype, size, pos))
        pos += size
    if not any(t == CT_SESSION for t, _l, _o in found):
        return None
    return found + [(CT_PACKET_STREAM, 0, pos)], pos


def _chunks(body, ln):
    out, p = [], 0
    while p + 6 <= ln:
        cid, clen = struct.unpack_from("<hi", body, p)
        if clen < 0 or p + 6 + clen > len(body):
            break
        out.append((cid, body[p + 6:p + 6 + clen]))
        p += 6 + clen
    return out


class Header:
    def __init__(self, buf):
        if len(buf) < TABLE_OFFSET or not buf.startswith(MAGIC):
            raise ValueError("nao e um replay do Ragnarok")
        self.version = buf[0x64]
        if self.version != 5:
            raise ValueError("versao de replay nao suportada: %d" % self.version)
        year, month, day, _pad, hour, minute, second = struct.unpack_from("<hBBBBBB", buf, 0x68)
        self.recorded_at = (year, month, day, hour, minute, second)
        self.keys = Keys(year, month, day, hour, minute, second)
        self.containers = []          # (tipo, tamanho_declarado, offset)
        for pos in range(TABLE_OFFSET, FIRST_CONTAINER - DESC_SIZE + 1, DESC_SIZE):
            ctype, ln, off = struct.unpack_from("<Hii", buf, pos)
            if ctype and ln >= 0 and FIRST_CONTAINER <= off <= len(buf):
                self.containers.append((ctype, ln, off))
        stream = [c for c in self.containers if c[0] == CT_PACKET_STREAM]
        self.stream_offset = stream[0][2] if stream else None
        self.scanned = False
        if self.stream_offset is None:
            # O cliente so preenche esta tabela ~9 s depois de comecar a gravar.
            # Ate la os containers ja estao no arquivo, um atras do outro.
            found = scan_containers(buf, self.keys)
            if found is not None:
                self.containers, self.stream_offset = found
                self.scanned = True

    def container_chunks(self, buf, ctype):
        """Chunks (id, dados) do primeiro container generico do tipo pedido."""
        for t, ln, off in self.containers:
            if t != ctype or ln <= 0 or off + ln > len(buf):
                continue
            return _chunks(decrypt(buf[off:off + ln], self.keys), ln)
        return []


def _korean(text):
    """Só sílabas do coreano (pelo menos duas), espaços, dígitos e pontuação: nome em coreano que o servidor não
    traduziu. Nome em português sempre tem letra latina, então nunca passa por aqui."""
    hangul = sum(1 for ch in text if "가" <= ch <= "힣")
    return hangul >= 2 and all("가" <= ch <= "힣" or (ch < "\x80" and not ch.isalpha()) for ch in text)


def decode_name(raw):
    raw = raw.split(b"\0", 1)[0]
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        pass
    try:                       # coreano (cp949) sem tradução: "알퐁스 쥬니어#0" (Alfonso Jr. na arena de Geffen)
        text = raw.decode("cp949")
        if _korean(text):
            return text
    except UnicodeDecodeError:
        pass
    try:
        return raw.decode("cp1252")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def entity_name(raw):
    i = 0
    while i < len(raw) and raw[i] in (0, 0xFF):
        i += 1
    # "\x1cpY4B\x1c" = chave das tabelas de nomes do cliente (monstros novos); clientdata traduz
    return decode_name(raw[i:])


# o visual de quem grava (sessão): mesmos valores que os outros veem no pacote de entrada (0x09fe)
LOOK_CHUNKS = (("hair", 1060), ("weapon", 1061), ("shield", 1062), ("cloth_color", 1063), ("hair_color", 1064),
               ("low", 1065), ("top", 1066), ("mid", 1067), ("robe", 1071))
RD_SEX = 963                  # REPLAY_DATA: 1 = masculino, 0 = feminino
# atributos de quem grava no começo da gravação (sessão): os mesmos números da janela de atributos do jogo
SESSION_STATS = {"str": 1024, "agi": 1025, "vit": 1026, "int": 1027, "dex": 1028, "luk": 1029, "aspd": 1036,
                 "atk": 1037, "mdef": 1038, "def": 1040, "def2": 1041, "atk2": 1042, "matk": 1043, "matk2": 1044,
                 "mdef2": 1045, "hit": 1046, "flee": 1047, "crit": 1048, "flee2": 1049, "speed": 1052}
CT_SESSION2 = 4               # segunda parte da sessão: HP e SP (os atributos de 4ª classe chegam pelo 0x0141)
SESSION2_STATS = {"maxhp": 2030, "maxsp": 2032}
# o bônus de cada atributo no começo da gravação (o mesmo do 0x0141 que vem depois: SOR 90 + 246 no Potando)
SESSION2_BONUS = {"str": 2010, "agi": 2011, "vit": 2012, "int": 2013, "dex": 2014, "luk": 2015}


class Session:
    """Quem esta gravando: AID e nome do personagem, mapa inicial."""

    def __init__(self, header, buf):
        self.aid = 0
        self.job = 0
        self.base_level = 0
        self.player = ""
        self.map = ""
        self.pos = None               # (x, y) de quem grava quando a gravação começou
        self.option = 0
        self.recorded_at = header.recorded_at
        sess = dict(header.container_chunks(buf, CT_SESSION))
        if len(sess.get(1010, b"")) >= 4:
            self.aid = struct.unpack_from("<I", sess[1010])[0]
        if len(sess.get(1014, b"")) >= 4:
            self.job = struct.unpack_from("<I", sess[1014])[0]
        if len(sess.get(1016, b"")) >= 4:
            self.base_level = struct.unpack_from("<I", sess[1016])[0]
        # nível de classe: o 1019 (50 na Bio do Potando, nível de classe máximo da 4ª classe); a Bancada mostra
        # como lido do replay e deixa trocar
        self.job_level = None
        if len(sess.get(1019, b"")) >= 4 and 1 <= struct.unpack_from("<i", sess[1019])[0] <= 70:
            self.job_level = struct.unpack_from("<i", sess[1019])[0]
        if len(sess.get(1070, b"")) >= 4:
            self.option = struct.unpack_from("<I", sess[1070])[0]
        # XP: o jogo guarda só a XP de base no início da gravação (1015) e quanto falta no nível (1018)
        self.gid = struct.unpack_from("<I", sess[1011])[0] if len(sess.get(1011, b"")) >= 4 else 0
        self.base_exp = struct.unpack_from("<q", sess[1015])[0] if len(sess.get(1015, b"")) >= 8 else None
        self.next_exp = struct.unpack_from("<q", sess[1018])[0] if len(sess.get(1018, b"")) >= 8 else None
        # a sessão da captura de rede pega no meio do jogo ainda não sabe a XP do começo: grava -1 (rrfwrite.py)
        if self.base_exp is not None and self.base_exp < 0:
            self.base_exp = None
        if self.next_exp is not None and self.next_exp <= 0:
            self.next_exp = None
        # o grupo quando a gravação começou (o usuário, 2026-11-28: a ferramenta de replay do jogo mostra a divisão
        # desde o começo): 1094 = divisão de EXP (1 = "Dividido igualmente"), 1095 = coleta de itens (a mesma do 0x07d8,
        # vista num replay só). O 1094 bateu com o primeiro aviso de divisão do fluxo nos 8 replays de grupo
        self.party_exp = struct.unpack_from("<i", sess[1094])[0] if len(sess.get(1094, b"")) >= 4 else None
        self.party_item = struct.unpack_from("<i", sess[1095])[0] if len(sess.get(1095, b"")) >= 4 else None
        rd = header.container_chunks(buf, CT_REPLAY_DATA)
        if len(rd) > 5:
            self.player = decode_name(rd[4][1])
            self.map = decode_name(rd[5][1])
        if len(rd) > 8 and len(rd[7][1]) >= 4 and len(rd[8][1]) >= 4:
            x, y = struct.unpack_from("<i", rd[7][1])[0], struct.unpack_from("<i", rd[8][1])[0]
            if 0 < x < 1024 and 0 < y < 1024:
                self.pos = (x, y)
        # visual no início: classe, sexo, cabelo e cores, chapéus (baixo, topo, meio), capa, arma e escudo
        self.look = dict(job=self.job, option=self.option, sex=1)
        for key, cid in LOOK_CHUNKS:
            if len(sess.get(cid, b"")) >= 4:
                self.look[key] = struct.unpack_from("<i", sess[cid])[0]
        sex = dict(rd).get(RD_SEX, b"")
        if len(sex) >= 4:
            self.look["sex"] = 1 if struct.unpack_from("<i", sex)[0] else 0
        self.stats = {}               # atributo -> valor no começo da gravação (ASPD, ATQ, precisão...)
        sess2 = dict(header.container_chunks(buf, CT_SESSION2))
        for chunks, table in ((sess, SESSION_STATS), (sess2, SESSION2_STATS)):
            for key, cid in table.items():
                if len(chunks.get(cid, b"")) >= 4:
                    self.stats[key] = struct.unpack_from("<i", chunks[cid])[0]
        self.bonus0 = {k: struct.unpack_from("<i", sess2[cid])[0] for k, cid in SESSION2_BONUS.items()
                       if len(sess2.get(cid, b"")) >= 4}


def read_session(path, limit=1 << 16):
    """Session de um .rrf lendo só o começo do arquivo (os containers da sessão vêm antes do fluxo)."""
    with open(path, "rb") as f:
        buf = f.read(limit)
    return Session(Header(buf), buf)


FRAME_SAMPLE_MS = 250         # o contador de quadros do jogo (o id de cada registro) guardado a cada 250 ms (FPS)
SLOW_FRAME_MS = 50            # quadro que levou isso ou mais (menos de 20 por segundo): o jogo travou ou se arrastou
STALL_MS = 100                # quadros lentos seguidos por isso ou mais: uma travada


class StreamReader:
    """Le o fluxo de pacotes de forma incremental (o arquivo pode estar crescendo).

    `feed(bytes)` recebe o que foi lido a partir de `stream_offset`; registros
    incompletos ficam guardados ate o resto chegar.

    O id de cada registro é o contador de quadros do cliente (sobe a cada quadro desenhado): `frames` guarda
    (t, quadro) a cada FRAME_SAMPLE_MS e `stalls` cada trecho de quadros lentos seguidos (SLOW_FRAME_MS ou mais cada,
    medidos entre os registros em que o contador mudou) com STALL_MS ou mais: o jogo travou ou se arrastou. Um trecho
    sem registro com quadros sendo desenhados não fica guardado: é só silêncio (nada aconteceu) ou a rede.
    Antes só contava um buraco de 100 ms sem registro com menos de 10 quadros por segundo; com pacotes chegando no
    meio da travada (o jogo segue lendo a rede e desenha um quadro de vez em quando) não via nada: 2026-11-26, Diva
    com Ressonância, 0175 e 0182 tiveram 5 e 9 trechos de 0,35 a 0,9 s a 2-20 FPS e só 2 contados em cada; no vídeo
    do 0177, cada trecho assim ficou com a imagem parada em 52 a 86% do tempo.
    """

    def __init__(self, keys, wanted=None):
        self.keys = keys
        self.wanted = wanted          # set de ids de pacote a decifrar (None = todos)
        self._pending = b""
        self.consumed = 0             # bytes do fluxo ja processados
        self.last_time = 0            # tempo (ms) do ultimo registro, de qualquer tipo
        self.records = 0
        self.frames = []              # (t, quadro): o contador de quadros do cliente ao longo da gravação
        self.stalls = []              # (de, até): trechos com o jogo travado
        # o arquivo feito pela captura de rede (rrfwrite.py) não tem o contador de quadros: vai 0 em todos os
        # registros, e quem mostra FPS e travadas confere isto antes
        self.has_frames = False
        self._early = []              # as amostras de antes de o contador andar pela primeira vez
        self._next_frame = 0
        self._frame = None            # (t, quadro) do primeiro registro do quadro atual
        self._slow = None             # [de, até, índice em stalls ou None]: os quadros lentos seguidos até agora

    def feed(self, data):
        buf = self._pending + data if self._pending else data
        out = []
        p, n = 0, len(buf)
        wanted, keys = self.wanted, self.keys
        t = self.last_time
        frames, stalls, nxt = self.frames, self.stalls, self._next_frame
        fr_t, fr_rid = self._frame if self._frame is not None else (None, None)
        slow = self._slow
        has, early = self.has_frames, self._early
        while p + REC_HEADER <= n:
            rid, t, ln = struct.unpack_from("<iiH", buf, p)
            end = p + REC_HEADER + ln
            if end > n:
                break
            if t >= nxt:
                (frames if has else early).append((t, rid))
                nxt = t + FRAME_SAMPLE_MS
            if fr_t is None:
                fr_t, fr_rid = t, rid
            elif rid != fr_rid:
                if not has:
                    has = self.has_frames = True
                    frames[:0] = early
                    del early[:]
                # do primeiro registro do quadro anterior até este: rid - fr_rid quadros em t - fr_t ms
                if rid > fr_rid and t - fr_t >= SLOW_FRAME_MS * (rid - fr_rid):
                    if slow is not None and slow[1] == fr_t:
                        slow[1] = t
                    else:
                        slow = [fr_t, t, None]
                    if slow[1] - slow[0] >= STALL_MS:
                        if slow[2] is None:
                            slow[2] = len(stalls)
                            stalls.append((slow[0], slow[1]))
                        else:
                            stalls[slow[2]] = (slow[0], slow[1])
                else:
                    slow = None
                fr_t, fr_rid = t, rid
            raw = buf[p + REC_HEADER:end]
            pid = decrypt_head(raw, keys)
            if wanted is None or pid in wanted:
                out.append((t, pid, decrypt(raw, keys)))
            self.records += 1
            p = end
        self._next_frame = nxt
        self._frame = (fr_t, fr_rid) if fr_t is not None else None
        self._slow = slow
        if p:
            self.last_time = t
        self._pending = buf[p:]
        self.consumed += p
        return out


# --- pacotes --------------------------------------------------------------

P_ACT_LEGACY = 0x008A    # ZC_NOTIFY_ACT
P_ACT3 = 0x02E1          # ZC_NOTIFY_ACT3
P_ACT3_NEW = 0x08C8      # ZC_NOTIFY_ACT3 (com isSPDamage)
P_SKILL = 0x01DE         # ZC_NOTIFY_SKILL
P_VANISH = 0x0080        # ZC_NOTIFY_VANISH (tipo 1 = morreu)
P_MAPMOVE = 0x0091       # ZC_NPCACK_MAPMOVE
P_BOSS_INFO = 0x0293     # ZC_BOSS_INFO: o Espelho Convexo (tipo, x, y, 4 tempos, nome 51)
# troca de mapa para outro servidor de mapa (mapa, x, y e o endereço do servidor): também é uma troca de mapa. Vem ao ir
# para o salão de leilões, para Al de Baran e para outras cidades, e ao entrar em algumas instâncias
P_SERVERMOVE = 0x0AC7    # ZC_NPCACK_SERVERMOVE (com domínio, 156 bytes)
P_SERVERMOVE_OLD = 0x0092  # ZC_NPCACK_SERVERMOVE antigo (mesmo começo: mapa, x, y)
P_GROUND_UNIT = 0x09CA   # ZC_SKILL_ENTRY5 (unidade de skill no chao)
P_GROUND_GONE = 0x0120   # ZC_SKILL_DISAPPEAR: a unidade saiu do chão (acabou, foi apagada ou saiu da visão)
P_GROUND_SKILL = 0x0117  # ZC_NOTIFY_GROUNDSKILL: skill usada numa célula (Vulcão, Insígnia, Chuva de Meteoros...)
P_HP_INFO = 0x0977       # ZC_HP_INFO
P_SPAWN_IDLE = 0x09FE
P_SPAWN_STAND = 0x09FF
P_SPAWN_WALK = 0x0915
P_SPAWN_NEW = 0x09FD

P_SKILL_NODMG_OLD = 0x011A  # skill sem dano (cura, buff, debuff)
P_SKILL_NODMG = 0x09CB
P_CAST = 0x013E            # comecou a conjurar
P_CAST2 = 0x07FB

DAMAGE_PACKETS = {P_ACT_LEGACY, P_ACT3, P_ACT3_NEW, P_SKILL}
SPAWN_PACKETS = {P_SPAWN_IDLE, P_SPAWN_STAND, P_SPAWN_WALK, P_SPAWN_NEW}
SKILL_USE_PACKETS = {P_SKILL_NODMG_OLD, P_SKILL_NODMG}
CAST_PACKETS = {P_CAST, P_CAST2}
P_STATUS = 0x0196          # buff/debuff ligou/desligou (sem tempo)
P_STATUS2 = 0x043F         # ... com tempo restante
P_STATUS3 = 0x0983         # ... com duração total e tempo restante
P_PARAM = 0x00B0           # atributo do próprio jogador (5 = HP, 6 = HP máx.)
P_PARTY_HP = 0x080E        # HP de um membro do grupo
P_WEAR = 0x0999            # equipou
P_TAKEOFF = 0x099A         # desequipou
P_ITEM_ADD = 0x0A37        # item entrou na bolsa
P_OPTION = 0x0229          # opções visuais de uma unidade (montaria, falcão, "voando" da União...)
P_STARSKILL = 0x020E       # ZC_STARSKILL: alvo da Oposição (monstro no byte 26, casa 0-2 no 30, resultado no 31)
P_QUEST_DONE = 0x02B4      # ZC_DEL_QUEST: missão concluída ou entregue (id no byte 2)
P_QUEST_HUNT = 0x0AFE      # ZC_UPDATE_MISSION_HUNT: progresso de caça das missões (a cada abate que conta)
P_QUEST_ADD = 0x0B0C       # missão recebida (id no byte 2); a espera do Lanche do Diabo nasce na entrega do lanche
P_QUEST_LIST = 0x0AFF      # ZC_ALL_QUEST_LIST: as missões em andamento com os objetivos de caça (ao entrar no mapa)
P_QUEST_GOALS = 0x08FE     # ZC_HUNTING_QUEST_INFO: a meta de cada objetivo da missão recém-aceita (junto com 0x0b0c)
P_ITEM_DEL = 0x07FA        # ZC_DELETE_ITEM_FROM_BODY: item saiu da bolsa (entregue a um NPC, gasto): tipo, índice, qtd.
P_ITEM_THROW = 0x00AF      # ZC_ITEM_THROW_ACK: item saiu da bolsa por ter sido largado no chão: índice, quantidade
# A lista da bolsa. O servidor manda de novo a cada mapa carregado (começo, itens, equipamentos, fim; o carrinho e o
# armazém usam os mesmos pacotes com outro tipo) e os índices mudam de uma lista para a outra: quem conta a bolsa só
# pelo que entra e sai desde o começo da gravação se perde (2026-12-13: a ração do mascote "sumia" com 260 na bolsa)
P_INV_START, P_INV_NORMAL, P_INV_EQUIP, P_INV_END = 0x0B08, 0x0B09, 0x0B39, 0x0B0B
INV_PACKETS = frozenset((P_INV_START, P_INV_NORMAL, P_INV_EQUIP, P_INV_END))
P_NPC_SAY = 0x00B4         # ZC_SAY_DIALOG: fala de NPC (nas instâncias vem como chave, \x1cCHAVE\x1dARG\x1c)
P_SPRITE = 0x01B0          # ZC_SPRITE_CHANGE: monstro trocou de forma (ex.: Aquila em sobrecarga = 21588)
P_EFFECT = 0x01F3          # efeito especial numa unidade
P_RESURRECT = 0x0148       # jogador ressuscitou
# Efeitos de mapa que tiram HP sem pacote de dano (o replay só traz o efeito e a queda de HP).
# Outros encontros têm os seus: efeitos desconhecidos que coincidem com queda de HP sem golpe
# aparecem no recap como "efeito N" até ganharem nome aqui.
MAP_DAMAGE_EFFECTS = {537: "Armadilha da Torre da Constelação"}
EF_TRAP = 537
OPTION_FLYING = 0x8000     # Mestre Taekwon com a União Solar, Lunar e Estelar ativa

P_BROADCAST = 0x01C3       # ZC_BROADCAST2: anúncio do mapa; nas instâncias o texto vem como chave (\x1cCHAVE\x1c)
P_ITEM_FALL = 0x0ADD       # ZC_ITEM_FALL_ENTRY: item caiu no chão (drop de monstro, com efeito)
P_ITEM_ENTRY = 0x009D      # ZC_ITEM_ENTRY: item que já estava no chão entrou na visão
P_ITEM_GONE = 0x00A1       # ZC_ITEM_DISAPPEAR: item saiu do chão (pegaram ou acabou o tempo)
P_PICKUP = 0x0B41          # ZC_ITEM_PICKUP_ACK (novo): item entrou na bolsa de quem grava
P_MVP_ITEM = 0x010A        # ZC_MVP_GETTING_ITEM: prêmio de MVP para quem grava
P_MVP = 0x010C            # ZC_MVP: quem ganhou o MVP (o AID); chega repetido no mesmo instante
ITEM_PACKETS = {P_ITEM_FALL, P_ITEM_ENTRY, P_ITEM_GONE, P_PICKUP, P_MVP_ITEM, P_MVP}
# a experiência ganha não fica no replay: só o total no começo da gravação (sessão, chunks 1015/1018)

P_MOVE_SELF = 0x0087       # ZC_NOTIFY_PLAYERMOVE: tempo, MoveData[6] (só quem grava)
P_STOP = 0x0088            # ZC_STOPMOVE: aid, x, y
P_SLIDE = {0x01FF, 0x08D2}  # ZC_HIGHJUMP / ZC_FASTMOVE: aid, x, y (empurrão, salto)
POSITION_PACKETS = {P_MOVE_SELF, P_STOP} | P_SLIDE
# no LATAM o andar dos outros chega como 0x09fd (aparecer andando) a cada passo, com MoveData de-para

P_COOLDOWN = 0x043D        # ZC_SKILL_POSTDELAY: recarga de uma skill de quem grava (skill, ms)
P_ITEM_USE = 0x01C8        # ZC_USE_ITEM_ACK2: alguém à vista usou um item (poção, comida, pergaminho)
P_CAST_STOP = 0x01B9       # ZC_DISPEL: a conjuração de alguém foi interrompida
P_SKILL_FAIL = 0x0110      # ZC_ACK_TOUSESKILL: a skill de quem grava não saiu (causa 4 = ainda em recarga)
P_STATS = 0x00BD           # ZC_STATUS: a janela de atributos inteira de quem grava
P_STAT_PAIR = 0x0141       # ZC_COUPLESTATUS: um atributo de quem grava (base, bônus)
FAIL_DELAY = 4             # causa do 0x0110: a skill ainda não pode ser usada (recarga ou pós-conjuração)
FAIL_TARGET = 11          # causa do 0x0110: a skill não vale agora para o alvo (combo fora de ordem: faltou a
                          # skill de antes, como a Fogueira Espiritual sem o Toque Intercessor)
# atributos de quem grava que chegam pelo 0x00b0 quando mudam (os nomes são os de Combat.stat_log)
STAT_PARAMS = {0: "speed", 6: "maxhp", 8: "maxsp", 41: "atk", 42: "atk2", 43: "matk", 44: "matk2", 45: "def",
               46: "def2", 47: "mdef", 48: "mdef2", 49: "hit", 50: "flee", 51: "flee2", 52: "crit", 53: "aspd",
               225: "patk", 226: "smatk", 227: "res", 228: "mres", 229: "hplus", 230: "crate",
               7: "sp", 232: "ap", 233: "maxap", 24: "weight", 25: "maxweight"}
STAT_PAIRS = {13: "str", 14: "agi", 15: "vit", 16: "int", 17: "dex", 18: "luk",
              219: "pow", 220: "sta", 221: "wis", 222: "spl", 223: "con", 224: "crt"}
STAT_PACKETS = {P_COOLDOWN, P_ITEM_USE, P_CAST_STOP, P_SKILL_FAIL, P_STATS, P_STAT_PAIR}

STATUS_PACKETS = {P_STATUS, P_STATUS2, P_STATUS3}
P_MONSTER_INFO = 0x018C    # ZC_MONSTER_INFO: resultado do Sentido, para o grupo todo (classe, nível, HP ATUAL...)
P_DEVOTION = 0x01CF        # ZC_DEVOTIONLIST: Sacrifício de um Guardião Real, a lista inteira (até 5 protegidos)
P_GROUP_EXP = 0x0101       # ZC_GROUPINFO_CHANGE: divisão de EXP do grupo (0 = cada um com a sua, 1 = igual)
P_GROUP_EXP2 = 0x07D8      # ZC_REQ_GROUPINFO_CHANGE_V2: a mesma divisão, com a dos itens
P_PARTY_MEMBER = 0x0AE4    # ZC_ADD_MEMBER_TO_GROUP: um membro do grupo (classe, nível, mapa, online)
P_PARTY_LIST = 0x0AE5      # ZC_GROUP_LIST: o grupo inteiro
P_PARTY_POS = 0x0107       # ZC_NOTIFY_POSITION_TO_GROUPM: membro do grupo no minimapa (só os do mesmo mapa)
P_PARTY_LEAVE = 0x0105     # ZC_DELETE_MEMBER_FROM_GROUP: um membro saiu do grupo ou foi expulso (AID, nome, motivo)
P_MVP_EXP = 0x010B         # ZC_MVP_GETTING_SPECIAL_EXP: EXP bônus de MVP de quem grava
P_MSG = 0x0291             # ZC_MSG: mensagem do sistema pelo número (msgstringtable do jogo)
P_MSG_VALUE = 0x07E2       # ZC_MSG_VALUE: mensagem com um número
P_NAME_ALL = 0x0A30        # ZC_ACK_REQNAMEALL2: nome com grupo, clã, cargo no clã e título
P_LOOK = 0x01D7            # ZC_SPRITE_CHANGE2: o visual de uma unidade trocou (arma, escudo, chapéus, capa)
P_HP_PCT = 0x0A36          # ZC_HP_INFO_TINY: barra de HP em % (monstros comuns, chefes menores; MVP nunca)
P_SKILL_ENTRY_OLD = 0x011F # ZC_SKILL_ENTRY: unidade de skill no chão (formato antigo: o do começo da gravação)
P_EQUIP_DAMAGED = 0x02BB   # ZC_EQUIPITEM_DAMAGED: equipamento quebrou (posição, de quem)
MSG_INSURANCE = 1833       # "O 'Seguro Estendido' foi consumido automaticamente, pois você morreu."
MSG_ITEM_REUSE = 1862      # "É possível usar %d segundos mais tarde" (item ainda em recarga)
# tipo do 0x01d7 -> parte do visual
LOOK_TYPES = {1: "hair", 2: "weapon", 3: "head_bottom", 4: "head_top", 5: "head_mid", 6: "hair_color",
              7: "cloth_color", 8: "shield", 12: "robe"}
# criação de itens (aba Produtividade, production.py)
P_SKILL_LIST = 0x010F      # ZC_SKILLINFO_LIST: as skills de quem grava com o nível (chega no começo da gravação)
P_CRAFT_LIST = {0x025A, 0x018D}   # ZC_MAKINGITEM_LIST / ZC_MAKABLEITEMLIST: o menu de criação abriu
P_CRAFT_RESULT = 0x018F    # ZC_ACK_REQMAKINGITEM: 0/2 deu certo, 1/3 falhou (forja, Farmacologia antiga)
P_MSG_SKILL = 0x07E6       # ZC_MSG_SKILL: skill u16 + mensagem u32 (1573 "Material não existe", 1574 "Sucesso")
P_CART_OUT = 0x0125        # ZC_DELETE_ITEM_FROM_CART: posição u16, qtd u32 (o item entra na bolsa logo depois)
P_STORE_OUT = 0x00F6       # ZC_DELETE_ITEM_FROM_STORE: idem, do armazém
P_SHOP_LIST = 0x0B77       # lista de compra do NPC: item, preço e preço com desconto
SHOP_PACKETS = {0x00C4, 0x00C6, 0x00CA, P_SHOP_LIST, 0x09D5, 0x09D7}   # comprar/vender no NPC, mercado
P_LONGPARAM = 0x00B1       # ZC_LONGPAR_CHANGE: zeny (20) de quem grava
# eventos de interface que o próprio cliente grava (não vêm do servidor; achado em 2026-12-01): tipo u16 no byte 2,
# tamanho u16 no 4, campos i32 do 6. Tipo 0x0384: o item escolhido no menu de criação (0x5e), a quantidade confirmada
# (0x0f; quantidade no byte 18), a janela Comprar/Vender (0x19; 225 no byte 10 = Comprar) e o Comprar da loja (0x17).
# 0x0385 código 0x17: um item posto na cesta da loja, com o preço e o preço com desconto. 0x0386: o texto digitado
# na quantidade, gravado com tempo 0. Do clique à resposta do servidor é o tempo de resposta
P_UI = 0x08AE
P_CHAT_SELF = 0x008E       # ZC_NOTIFY_PLAYERCHAT: o que quem grava falou no chat ("Nome : texto")
CRAFT_PACKETS = P_CRAFT_LIST | SHOP_PACKETS | {P_CRAFT_RESULT, P_MSG_SKILL, P_CART_OUT, P_STORE_OUT, P_LONGPARAM}
# (0x01A3, o mascote comeu: a ração que saiu da bolsa não é material de criação)
PROD_PACKETS = (CRAFT_PACKETS | INV_PACKETS |
                {P_SKILL_LIST, 0x07FA, 0x0B41, 0x0A37, P_UI, P_CHAT_SELF, P_MOVE_SELF, 0x01A3, P_ITEM_THROW})  # o que
                                                                                                    # production.Tracker lê
# --- o que só a rede traz (a captura de rede, netsession.py): o gravador do jogo não escreve estes pacotes no .rrf.
# Medidos em 2026-11/12 nas capturas do Wireshark e ao vivo
P_EXP_GAIN = 0x0ACC        # ZC_NOTIFY_EXP2: XP que quem joga ganhou (abate, missão): conta, quanto (int64), base/classe
P_EXP_TOTAL = 0x0ACB       # ZC_LONGLONGPAR_CHANGE: 1 = XP de base no nível, 2 = de classe, 22 e 23 = a do próximo nível
P_PARTY_DEAD = 0x0AB2      # ZC_GROUP_ISALIVE: um membro do grupo morreu (1) ou voltou (0), mesmo fora da tela
P_PARTY_INFO = 0x0ABD      # ZC_NOTIFY_MEMBERINFO_TO_GROUPM: classe e nível de um membro (quando ele sobe de nível)
P_NAME_NPC = 0x0ADF        # ZC_ACK_REQNAME_TITLE: nome e título de monstro, NPC ou mascote (na Torre, o título é o andar)
P_SKILL_SCALE = 0x0A41     # ZC_SKILL_SCALE: a área avisada no chão de uma skill de monstro (skill, nível, x, y, ms)
P_SHOW_SCRIPT = 0x08B3     # ZC_SHOWSCRIPT: texto sobre a cabeça de uma unidade (chave das tabelas do jogo)
P_EFST_ENTER = 0x0984      # efeito já ligado numa unidade que entrou na tela (os de quem joga, a cada mapa carregado)
P_RATES = 0x097B           # ZC_PERSONAL_INFOMATION: as taxas de EXP, morte e drop de quem joga, ao entrar no jogo
EXP_BASE, EXP_JOB, EXP_NEXT_BASE, EXP_NEXT_JOB = 1, 2, 22, 23
RATE_KINDS = {0: "lan house", 1: "premium", 2: "servidor", 3: "tplus"}
NET_PACKETS = {P_EXP_GAIN, P_EXP_TOTAL, P_PARTY_DEAD, P_PARTY_INFO, P_NAME_NPC, P_SKILL_SCALE, P_EFST_ENTER, P_RATES}


def parse_rates(d):
    """0x097b: (EXP %, perda ao morrer %, drop %, {origem: (EXP, morte, drop) em pontos de %}). Os totais vêm em
    milésimos de % (200000 = 200%); as partes, o que cada origem soma (o evento do servidor: +100 de EXP)."""
    try:
        exp, death, drop = struct.unpack_from("<iii", d, 4)
        parts = {}
        for o in range(16, len(d) - 12, 13):
            kind, e, de, dr = struct.unpack_from("<Biii", d, o)
            if e or de or dr:
                parts[RATE_KINDS.get(kind, str(kind))] = (e / 1000.0, de / 1000.0, dr / 1000.0)
        return exp / 1000.0, death / 1000.0, drop / 1000.0, parts
    except struct.error:
        return None


def parse_exp_gain(d):
    """0x0acc: (conta, XP ganha, 1 base / 2 classe, origem)."""
    try:
        return struct.unpack_from("<IqHH", d, 2)
    except struct.error:
        return None


def parse_exp_total(d):
    """0x0acb: (variável, valor): EXP_BASE, EXP_JOB, EXP_NEXT_BASE, EXP_NEXT_JOB."""
    try:
        return struct.unpack_from("<Hq", d, 2)
    except struct.error:
        return None


def parse_party_dead(d):
    """0x0ab2: (conta, morreu?)."""
    try:
        aid, dead = struct.unpack_from("<IB", d, 2)
        return aid, bool(dead)
    except struct.error:
        return None


def parse_party_info(d):
    """0x0abd: (conta, classe, nível)."""
    try:
        return struct.unpack_from("<IHH", d, 2)
    except struct.error:
        return None


def parse_name_npc(d):
    """0x0adf: (unidade, nome, título). O título vem como chave das tabelas do jogo, com o número depois do ."""
    try:
        aid = struct.unpack_from("<I", d, 2)[0]
        return aid, decode_name(d[10:34]), decode_name(d[34:58])
    except struct.error:
        return None


def parse_skill_scale(d):
    """0x0a41: (quem, skill, nível, x, y, ms até cair)."""
    try:
        return struct.unpack_from("<IHHHHI", d, 2)
    except struct.error:
        return None


def parse_efst_enter(d):
    """0x0984: (unidade, efeito, duração total ms, restante ms, val1)."""
    try:
        return struct.unpack_from("<IHIIi", d, 2)
    except struct.error:
        return None


PET_PACKETS = frozenset((0x01A2, 0x01A3, 0x01A4))   # o mascote de quem grava: a ficha, a alimentação e os avisos (pet.py)
# os avisos dos jogos abertos (multi.py): a venda na loja de quem grava e a loja aberta (só na captura de rede), o
# aviso de carta não lida no Rodex e a mensagem particular recebida
P_SHOP_SOLD = 0x09E5       # um item da loja foi vendido: índice no carrinho, quantidade, comprador, data, zeny
P_SHOP_MINE = 0x0B40       # a loja aberta: 8 bytes e 58 por item (preço, índice, quantidade, tipo, item...)
P_MAIL_UNREAD = 0x09E7     # Rodex: há carta não lida (na entrada e a cada 10 min enquanto houver)
P_WHISPER = 0x09DE         # mensagem particular recebida: tamanho, id, nome (24 bytes) e o texto
ALERT_PACKETS = frozenset((P_SHOP_SOLD, P_SHOP_MINE, P_MAIL_UNREAD, P_WHISPER))

WANTED = NET_PACKETS | STAT_PACKETS | DAMAGE_PACKETS | SPAWN_PACKETS | SKILL_USE_PACKETS | CAST_PACKETS | STATUS_PACKETS | POSITION_PACKETS | ITEM_PACKETS | {
    P_VANISH, P_MAPMOVE, P_SERVERMOVE, P_SERVERMOVE_OLD, P_GROUND_UNIT, P_HP_INFO, 0x010F, P_PARAM, P_PARTY_HP, P_WEAR, P_TAKEOFF, P_ITEM_ADD,
    P_OPTION, P_EFFECT, P_RESURRECT, P_SPRITE, P_STARSKILL, P_QUEST_DONE, P_QUEST_HUNT, P_GROUND_GONE,
    P_GROUND_SKILL, P_BROADCAST, P_QUEST_ADD, P_ITEM_DEL, P_NPC_SAY, P_MONSTER_INFO, P_DEVOTION, P_GROUP_EXP,
    P_GROUP_EXP2, P_PARTY_MEMBER, P_PARTY_LIST, P_PARTY_POS, P_PARTY_LEAVE, P_MVP_EXP, P_MSG, P_MSG_VALUE, P_NAME_ALL, P_LOOK,
    P_HP_PCT, P_EQUIP_DAMAGED, P_SKILL_ENTRY_OLD, P_BOSS_INFO, P_UI, P_CHAT_SELF, P_ITEM_THROW, P_QUEST_LIST,
    P_QUEST_GOALS} | CRAFT_PACKETS | PET_PACKETS | INV_PACKETS | ALERT_PACKETS


def parse_boss_info(d):
    """0x0293 ZC_BOSS_INFO (70 bytes), do Espelho Convexo: (tipo, x, y, (h1, m1, h2, m2), chave do nome) ou None.
    Tipo (rAthena e_bossmap_info): 1 vivo, 2 vivo com aviso (o primeiro, ao usar), 3 morto (h1:m1 até renascer), 0 sem
    chefe. Enquanto o efeito dura (10 min) o servidor manda a posição de novo a cada segundo."""
    if len(d) < 70:
        return None
    kind = d[2]
    x, y = struct.unpack_from("<ii", d, 3)
    times = struct.unpack_from("<hhhh", d, 11)
    return kind, x, y, times, decode_name(d[19:70])


def posdir(b):
    """PosDir de 3 bytes -> (x, y)."""
    return (b[0] << 2) | (b[1] >> 6), ((b[1] & 0x3F) << 4) | (b[2] >> 4)


def movedata(b):
    """MoveData de 6 bytes -> ((x de, y de), (x para, y para))."""
    x0 = (b[0] << 2) | (b[1] >> 6)
    y0 = ((b[1] & 0x3F) << 4) | (b[2] >> 4)
    x1 = ((b[2] & 0x0F) << 6) | (b[3] >> 2)
    y1 = ((b[3] & 0x03) << 8) | b[4]
    return (x0, y0), (x1, y1)


def spawn_move(pid, d):
    """(de, para, ms por célula) de um pacote de aparecer; parado: de == para."""
    try:
        tail = 69 if pid == P_SPAWN_STAND else (75 if pid in (P_SPAWN_WALK, P_SPAWN_NEW) else 68)
        speed = struct.unpack_from("<h", d, 13)[0] or 150
        if pid in (P_SPAWN_WALK, P_SPAWN_NEW):
            a, b = movedata(d[tail - 8:tail - 2])
        else:
            a = b = posdir(d[63:66])           # o mesmo lugar nos dois: o 0x09ff só tem 1 byte a mais depois (estado)
        return a, b, speed
    except (struct.error, IndexError):
        return None


_BROADCAST_KEY = re.compile(rb"\x1c([A-Za-z0-9+/]{2,8})\x1c")


def broadcast_keys(d):
    """Chaves de texto de um anúncio (0x01c3): os avisos das instâncias vêm como \x1cCHAVE\x1c, a mesma em
    qualquer idioma (o cliente troca pelo texto da tabela dele)."""
    return [k.decode("ascii") for k in _BROADCAST_KEY.findall(d[4:])]


_BROADCAST_ARG = re.compile(rb"\x1c([A-Za-z0-9+/]{2,8})\x1d([^\x1c\x1d]{0,24})\x1c")


def broadcast_args(d):
    """[(chave, valor)] dos anúncios que levam um número ou texto dentro (\x1cCHAVE\x1dVALOR\x1c), como "A
    dificuldade atual de Betelgeuse é de {0} pontos."."""
    return [(k.decode("ascii"), v.decode("ascii", "replace")) for k, v in _BROADCAST_ARG.findall(d[4:])]


_NESTED_KEY = re.compile(rb"\x1c[A-Za-z0-9+/]{2,8}\x1c")
_ARG_LIST = re.compile(rb"\x1c([A-Za-z0-9+/]{2,8})\x1d([^\x1c]*)\x1c")


def broadcast_arglist(d):
    """[(chave, [argumentos])] dos anúncios com um ou mais argumentos (\x1cCHAVE\x1dA\x1dB\x1c), como o da arena
    noturna de Geffen: "HP! {0}, Barreira de Aura de {1} estrelas!". Uma chave dentro de um argumento (o título em
    "{0}! {1}!!!!") vira um argumento vazio."""
    body = _NESTED_KEY.sub(b"", d[4:])
    return [(k.decode("ascii"), [a.decode("utf-8", "replace") for a in v.split(b"\x1d")])
            for k, v in _ARG_LIST.findall(body)]


SP_HP, SP_MAXHP = 5, 6
SP_BASELEVEL = 11          # 0x00b0: nível de base (chega quando quem grava sobe de nível)

OBJ_KIND = {0: "pc", 5: "mob", 6: "npc", 7: "pet", 8: "homun", 9: "merc", 10: "elem",
            0xD: "abr", 0xE: "bionic"}

# acao (e_damage_type do rAthena)
DMG_SPLASH, DMG_SINGLE, DMG_REPEAT = 5, 6, 7
DMG_MULTI_HIT, DMG_MULTI_HIT_ENDURE = 8, 9
DMG_CRITICAL, DMG_LUCY_DODGE, DMG_MULTI_HIT_CRITICAL = 10, 11, 13
NON_DAMAGE_ACTIONS = {1, 2, 3}   # pegar item, sentar, levantar (mesmo pacote do ataque)


class Damage:
    __slots__ = ("time", "src", "dst", "skill", "level", "damage", "hits", "action", "crit", "miss")

    def __init__(self, time, src, dst, skill, level, damage, hits, action):
        self.time = time
        self.src = src
        self.dst = dst
        self.skill = skill
        self.level = level
        self.action = action
        self.hits = max(1, hits)
        self.crit = action in (DMG_CRITICAL, DMG_MULTI_HIT_CRITICAL)
        self.miss = action == DMG_LUCY_DODGE or (
            damage <= 0 and action in (0, DMG_SPLASH, DMG_SINGLE, DMG_REPEAT))
        self.damage = 0 if self.miss else max(0, damage)

    def __repr__(self):
        return "Damage(t=%d %d->%d skill=%d dmg=%d x%d act=%d)" % (
            self.time, self.src, self.dst, self.skill, self.damage, self.hits, self.action)


def parse_damage(t, pid, d):
    try:
        if pid == P_SKILL:
            skill, src, dst = struct.unpack_from("<HII", d, 2)
            dmg, lvl, hits, act = struct.unpack_from("<ihhB", d, 24)
            if dmg == 0 and act == DMG_SINGLE:
                return None   # marcador de animacao antes do dano em area
            return Damage(t, src, dst, skill, lvl, dmg, hits, act)
        src, dst = struct.unpack_from("<II", d, 2)
        # dano da mao esquerda (dual wield) vem separado no fim do pacote
        if pid == P_ACT3_NEW:
            dmg, _sp, hits, act, left = struct.unpack_from("<iBhBi", d, 22)
        elif pid == P_ACT3:
            dmg, hits, act, left = struct.unpack_from("<ihBi", d, 22)
        else:
            dmg, hits, act, left = struct.unpack_from("<hhBh", d, 22)
        if act in NON_DAMAGE_ACTIONS:
            return None
        if dmg > 0 and left > 0:
            dmg += left
        return Damage(t, src, dst, 0, 0, dmg, hits, act)
    except struct.error:
        return None


class Entity:
    __slots__ = ("aid", "gid", "kind", "job", "name", "max_hp", "hp", "boss", "option")

    def __init__(self, aid, gid, kind, job, name, max_hp=0, hp=0, boss=None, option=0):
        # boss: a marca do pacote de aparecer (0 comum, 1 chefe, 2 MVP); None = não se sabe (o 0x0857 das entidades
        # já na tela no começo da gravação não traz a marca)
        self.aid, self.gid, self.kind, self.job = aid, gid, kind, job
        self.name, self.max_hp, self.hp, self.boss = name, max_hp, hp, boss
        self.option = option


P_INITIAL_SPAWN = 0x0857


CT_GROUND_ITEMS = 16          # itens que já estavam no chão quando a gravação começou (pacotes 0x009d)
CT_GROUND_UNITS = 17          # unidades de skill que já estavam no chão (pacotes 0x011f)
SNAP_MOVING = 208             # chunk do container 15: quem já estava andando (0x0856, sem GID, nome no byte 75)
SNAP_STATUS = 401             # chunk do container 15: status visíveis dos outros (aid, efst, total, restante, val1)
P_INITIAL_WALK = 0x0856


def snapshot_packets(header, buf):
    """Pacotes guardados no começo da gravação que o fluxo não repete: itens no chão (0x009d) e unidades de skill no
    chão (0x011f). [(id do pacote, dados)], para tratar como se tivessem chegado no tempo 0."""
    out = []
    for ct in (CT_GROUND_ITEMS, CT_GROUND_UNITS):
        for _cid, d in header.container_chunks(buf, ct):
            if len(d) >= 6:
                out.append((struct.unpack_from("<H", d)[0], d))
    return out


def initial_positions(header, buf):
    """{aid: (x, y)} das unidades já na tela quando a gravação começou (0x0857): o PosDir no byte 59 (no LATAM; o
    rAthena tem 4 bytes a menos antes dele). Conferido no testetumulo.rrf: o túmulo a 5 células de quem grava e outro
    jogador no mesmo lugar em que reaparece depois."""
    out = {}
    for _cid, d in header.container_chunks(buf, CT_INITIAL_ENTITIES):
        if len(d) < 69 or struct.unpack_from("<H", d)[0] != P_INITIAL_SPAWN:
            continue
        aid = struct.unpack_from("<I", d, 5)[0]
        b0, b1, b2 = d[59], d[60], d[61]
        out[aid] = ((b0 << 2) | (b1 >> 6), ((b1 & 0x3F) << 4) | (b2 >> 4))
    return out


TOMB_JOB = 565                # o túmulo do MVP (NPC "Túmulo"), onde ele morreu, até renascer
_TOMB_NAME = re.compile(rb"\x1d(\x1c[A-Za-z0-9+/]{2,8}\x1c)")
_TOMB_TIME = re.compile(rb"\x1c[A-Za-z0-9+/]{2,8}\x1d(\d{1,2})\x1d(\d{1,2})\x1c")


def tomb_say(d):
    """Uma linha da conversa do túmulo (0x00b4): (aid do NPC, chave do nome do MVP ou None, (hora, minuto) ou None)."""
    if len(d) < 9:
        return None
    aid = struct.unpack_from("<I", d, 4)[0]
    text = d[8:].split(b"\x00")[0]
    m = _TOMB_NAME.search(text)
    tm = _TOMB_TIME.search(text)
    return (aid, m.group(1).decode("ascii") if m else None,
            (int(tm.group(1)), int(tm.group(2))) if tm and int(tm.group(1)) < 24 and int(tm.group(2)) < 60 else None)


def moving_entities(header, buf):
    """Quem já estava andando na tela quando a gravação começou (0x0856 no container 15)."""
    out = []
    for cid, d in header.container_chunks(buf, CT_INITIAL_ENTITIES):
        if cid != SNAP_MOVING or len(d) < 76 or struct.unpack_from("<H", d)[0] != P_INITIAL_WALK:
            continue
        plen = struct.unpack_from("<H", d, 2)[0]
        aid = struct.unpack_from("<I", d, 5)[0]
        job = struct.unpack_from("<h", d, 19)[0]
        out.append(Entity(aid, 0, OBJ_KIND.get(d[4], "unknown"), job, entity_name(d[75:plen])))
    return out


def initial_looks(header, buf):
    """{aid: dict(level, guild, emblem, sex, head_top, head_mid, head_bottom, robe, hair, hair_color, cloth_color)}
    dos jogadores que já estavam na tela quando a gravação começou (0x0857 parado, 0x0856 andando): os mesmos campos
    do pacote de aparecer, 4 bytes antes (estes não trazem o GID). Sem a arma e o escudo, que aqui vêm em outro
    formato. Medido em 30 replays (2026-12-05), 43 jogadores que depois mandaram o pacote de aparecer: nível, sexo,
    cores, chapéus, capa e clã iguais em 43 de 43, cabelo em 41; e 70 de 113 nunca mandaram o pacote (sem isto,
    ficavam sem nível e sem desenho)."""
    out = {}
    for cid, d in header.container_chunks(buf, CT_INITIAL_ENTITIES):
        if len(d) < 69 or d[4] != 0:
            continue
        pid = struct.unpack_from("<H", d)[0]
        walk = pid == P_INITIAL_WALK and cid == SNAP_MOVING and len(d) >= 76
        if pid != P_INITIAL_SPAWN and not walk:
            continue
        try:
            top, mid, hair_color, cloth_color = struct.unpack_from("<HHHH", d, 37 if walk else 33)
            guild, emblem = struct.unpack_from("<Ih", d, 49 if walk else 45)
            out[struct.unpack_from("<I", d, 5)[0]] = dict(
                level=struct.unpack_from("<h", d, 71 if walk else 65)[0], guild=guild, emblem=emblem,
                sex=d[62 if walk else 58], head_top=top, head_mid=mid,
                head_bottom=struct.unpack_from("<H", d, 31)[0], robe=struct.unpack_from("<H", d, 47 if walk else 43)[0],
                hair=struct.unpack_from("<H", d, 21)[0], hair_color=hair_color, cloth_color=cloth_color)
        except (struct.error, IndexError):
            continue
    return out


CT_PARTY = 7                  # o grupo e os amigos quando a gravação começou
PARTY_MEMBERS = 4015          # bloco do container 7: um registro por membro do grupo (4016 = a lista de amigos)


def _tlv_records(d):
    """Os registros de um bloco de campos (marca de 2 bytes, tamanho de 4, valor), cada um entre as marcas 0xFB e
    0xFC: [{marca: valor}]."""
    p, recs, cur = 0, [], None
    while p + 6 <= len(d):
        tag, ln = struct.unpack_from("<Hi", d, p)
        if ln < 0 or p + 6 + ln > len(d):
            break
        val = bytes(d[p + 6:p + 6 + ln])
        p += 6 + ln
        if tag == 0xFB:
            cur = {}
        elif tag == 0xFC:
            if cur is not None:
                recs.append(cur)
            cur = None
        elif cur is not None:
            cur[tag] = val
    return recs


def party_at_start(header, buf):
    """[dict(aid, name, map, online, leader)]: o grupo inteiro quando a gravação começou (container 7, bloco 4015), com
    o mapa de cada membro e quem está offline. Campos de cada registro: 0xFE conta (AID), 0xFF personagem, 0x102 = 0
    no líder, 0x103 = 1 offline, 0x104 cor no minimapa, 0x100 nome, 0x101 mapa (.rsw; o offline pode trazer o último
    mapa). Visto nas 7 gravações de farm em grupo de 2026-11 (os mesmos mapas que a lista do grupo deu depois)."""
    out = []
    for cid, d in header.container_chunks(buf, CT_PARTY):
        if cid != PARTY_MEMBERS:
            continue
        for rec in _tlv_records(d):
            if len(rec.get(0xFE, b"")) != 4:
                continue
            num = lambda tag: struct.unpack("<I", rec[tag])[0] if len(rec.get(tag, b"")) == 4 else 0  # noqa: E731
            offline = bool(num(0x103))
            where = decode_name(rec.get(0x101, b""))
            where = where[:-4] if where.lower().endswith((".rsw", ".gat")) else where
            out.append(dict(aid=num(0xFE), name=decode_name(rec.get(0x100, b"")), map="" if offline else where,
                            online=not offline, leader=0x102 in rec and num(0x102) == 0))
    return out


def others_statuses_at_start(header, buf):
    """Status visíveis dos outros no começo da gravação: [(aid, efst, duração total ms, restante ms, val1)]."""
    out = []
    for cid, d in header.container_chunks(buf, CT_INITIAL_ENTITIES):
        if cid == SNAP_STATUS and len(d) >= 20:
            out.append(struct.unpack_from("<IHIIi", d, 2))
    return out


def initial_entities(header, buf):
    """Entidades ja visiveis quando a gravacao comecou (pacotes 0x0857, sem GID)."""
    out = []
    for _cid, d in header.container_chunks(buf, CT_INITIAL_ENTITIES):
        if len(d) < 69 or struct.unpack_from("<H", d)[0] != P_INITIAL_SPAWN:
            continue
        plen = struct.unpack_from("<H", d, 2)[0]
        aid = struct.unpack_from("<I", d, 5)[0]
        job = struct.unpack_from("<h", d, 19)[0]
        out.append(Entity(aid, 0, OBJ_KIND.get(d[4], "unknown"), job, entity_name(d[69:plen])))
    return out


def parse_skill_use(pid, d):
    """0x011a / 0x09cb: (fonte, alvo, skill) de uma skill que nao causou dano."""
    try:
        if pid == P_SKILL_NODMG:
            skill, _lvl, dst, src = struct.unpack_from("<HiII", d, 2)
        else:
            skill, _lvl, dst, src = struct.unpack_from("<HHII", d, 2)
        return src, dst, skill
    except struct.error:
        return None


def skill_use_level(pid, d):
    """Nível com que a skill sem dano foi usada (0x011a / 0x09cb). Na Oposição é o que diz a casa: 1 Solar,
    2 Lunar, 3 Estelar."""
    try:
        return struct.unpack_from("<i" if pid == P_SKILL_NODMG else "<H", d, 4)[0]
    except struct.error:
        return 0


def parse_quest_hunt(d):
    """0x0afe: progresso de caça -> [(missão, id da caça, ordem do objetivo, meta, contagem)]. Cada entrada tem 16
    bytes. No LATAM o id da caça é o da missão e o 3º campo é a ordem do objetivo dentro dela (1, 2, 3): a missão
    de dois monstros manda um pacote para cada um, com o mesmo id (medido em 2026-12: guardadas só pelo id, uma
    contagem apagava a outra e a linha da missão pulava entre as duas). O pacote vem vazio no abate que não conta."""
    try:
        n = struct.unpack_from("<H", d, 4)[0]
        out = []
        for i in range(n):
            if 6 + 16 * i + 16 <= len(d):
                quest, ident, order, goal, count = struct.unpack_from("<IIIHH", d, 6 + 16 * i)
                out.append((quest, ident, order, goal, count))
        return out
    except struct.error:
        return []


def _quest_place(raw):
    """O campo do nome do alvo (24 bytes) nos pacotes de missão: o servidor manda o monstro como um código entre
    dois 0x1c (o cliente troca pelo nome no idioma dele; o id vem ao lado) ou, no objetivo que vale qualquer monstro
    de um mapa, o nome do mapa. Devolve o mapa ou None."""
    raw = raw.split(b"\0")[0]
    if not raw or raw[:1] == b"\x1c":
        return None
    try:
        return raw.decode("ascii")
    except UnicodeDecodeError:
        return None


def parse_quest_list(d):
    """0x0aff: as missões em andamento -> [(missão, [(id da caça, ordem, monstro, contagem, meta, mapa ou None)])],
    só as que têm objetivo de caça. Cada missão tem 15 bytes (id, ativa, início, fim, nº de objetivos) e cada objetivo
    48 (id da caça, ordem, tipo, monstro, nível mínimo e máximo, contagem, meta, nome com 24). Vem em páginas de 51
    missões a cada entrada no servidor de mapa. Pacote que não fecha na conta (outro formato): []."""
    try:
        total = struct.unpack_from("<I", d, 4)[0]
        at, out = 8, []
        for _i in range(total):
            quest, _active, _t0, _t1, n = struct.unpack_from("<IBIIH", d, at)
            at += 15
            objs = []
            for _k in range(n):
                ident, order, _kind, mob, _lo, _hi, count, goal = struct.unpack_from("<IIIIHHHH", d, at)
                objs.append((ident, order, mob, count, goal, _quest_place(d[at + 24:at + 48])))
                at += 48
            if objs:
                out.append((quest, objs))
        return out if at == len(d) else []
    except struct.error:
        return []


def parse_quest_add(d):
    """0x0b0c: missão recebida -> (missão, [(id da caça, ordem, monstro, contagem, mapa ou None)]). O pacote tem
    tamanho fixo (155) com lugar para 3 objetivos de 46 bytes: os de 0x0aff sem a meta, que vem em 0x08fe."""
    try:
        quest, _active, _t0, _t1, n = struct.unpack_from("<IBIIH", d, 2)
        objs = []
        for k in range(min(n, 3)):
            at = 17 + 46 * k
            ident, order, _kind, mob, _lo, _hi, count = struct.unpack_from("<IIIIHHH", d, at)
            objs.append((ident, order, mob, count, _quest_place(d[at + 22:at + 46])))
        return quest, objs
    except struct.error:
        return None


def parse_quest_goals(d):
    """0x08fe: as metas dos objetivos da missão recém-aceita -> [(missão, monstro, meta, contagem)] (12 bytes cada)."""
    out = []
    try:
        for at in range(4, len(d) - 11, 12):
            out.append(struct.unpack_from("<IIHH", d, at))
    except struct.error:
        pass
    return out


TICK_AT = {P_ACT_LEGACY: 10, P_ACT3: 10, P_ACT3_NEW: 10, P_SKILL: 12}    # relógio do servidor nos pacotes de dano


def server_tick(pid, d):
    """O relógio do servidor (ms) num pacote de dano: quando o golpe aconteceu lá. None se não tem."""
    at = TICK_AT.get(pid)
    if at is None or len(d) < at + 4:
        return None
    return struct.unpack_from("<I", d, at)[0]


def parse_cast(d):
    """0x013e / 0x07fb: (fonte, alvo, skill, tempo de conjuracao em ms)."""
    try:
        src, dst = struct.unpack_from("<II", d, 2)
        skill, _elem, cast_ms = struct.unpack_from("<HII", d, 14)
        return src, dst, skill, cast_ms
    except struct.error:
        return None


def parse_status(pid, d):
    """(aid, efst, ligou, duração total ms, restante ms, val1, val2). val1 é o nível ou a força do
    efeito (ex.: Clímax 4, Florescer 100 = -100% de resistência a fogo, conversor = elemento); val2 só importa em
    poucos (o Anel dos Nibelungos manda nele o bônus sorteado, 1 a 11)."""
    try:
        efst, aid, on = struct.unpack_from("<HIB", d, 2)
        total = left = val1 = val2 = 0
        if pid == P_STATUS3:
            total, left, val1 = struct.unpack_from("<IIi", d, 9)
            if len(d) >= 25:
                val2 = struct.unpack_from("<i", d, 21)[0]
        elif pid == P_STATUS2:
            left, val1 = struct.unpack_from("<Ii", d, 9)
            if len(d) >= 21:
                val2 = struct.unpack_from("<i", d, 17)[0]
        return aid, efst, on != 0, total, left, val1, val2
    except struct.error:
        return None


def parse_param(d):
    """0x00b0: (variável, valor)."""
    try:
        return struct.unpack_from("<Hi", d, 2)
    except struct.error:
        return None


def parse_cooldown(d):
    """0x043d: (skill, recarga em ms)."""
    try:
        return struct.unpack_from("<HI", d, 2)
    except struct.error:
        return None


def parse_item_use(d):
    """0x01c8: (quem usou, item, quantos sobraram, deu certo)."""
    try:
        _index, item, aid, left, ok = struct.unpack_from("<HIIHB", d, 2)
        return aid, item, left, bool(ok)
    except struct.error:
        return None


def parse_skill_fail(d):
    """0x0110: (skill, causa)."""
    try:
        skill, _btype, _item, _flag, cause = struct.unpack_from("<HiIBB", d, 2)
        return skill, cause
    except struct.error:
        return None


def parse_stats(d):
    """0x00bd: {atributo: valor} da janela de atributos de quem grava. Chance de crítico e esquiva perfeita vêm
    aqui em outra escala: ficam com o que o 0x00b0 e a sessão dizem."""
    try:
        v = struct.unpack_from("<12B11H", d, 4)
        aspd = struct.unpack_from("<H", d, 40)[0]
    except struct.error:
        return None
    out = dict(zip(("str", "agi", "vit", "int", "dex", "luk"), v[0:12:2]))
    out.update(zip(("atk", "atk2", "matk", "matk2", "def", "def2", "mdef", "mdef2", "hit", "flee"), v[12:22]))
    out["aspd"] = aspd
    return out


def parse_stat_pair(d):
    """0x0141: (atributo, base, bônus) ou None se não for um dos que interessam."""
    try:
        kind, base, plus = struct.unpack_from("<Iii", d, 2)
    except struct.error:
        return None
    name = STAT_PAIRS.get(kind)
    return (name, base, plus) if name else None


def parse_monster_info(d):
    """0x018c (Sentido): (classe, nível, tamanho, HP atual, DEF, raça, DEFM, propriedade). Não diz qual unidade: só a
    classe, então a leitura vale para o monstro dessa classe à vista."""
    try:
        return struct.unpack_from("<HHHIHHHH", d, 2)
    except struct.error:
        return None


def parse_devotion(d):
    """0x01cf: (Guardião Real, (protegidos...), distância máxima). Cada pacote é a lista inteira dele (até 5)."""
    try:
        src = struct.unpack_from("<I", d, 2)[0]
        targets = tuple(a for a in struct.unpack_from("<5I", d, 6) if a)
        return src, targets, struct.unpack_from("<H", d, 26)[0]
    except struct.error:
        return None


def parse_group_exp(d):
    """0x0101 / 0x07d8: divisão de EXP do grupo (0 = cada um fica com a sua parte, 1 = dividida igual)."""
    try:
        return struct.unpack_from("<I", d, 2)[0]
    except struct.error:
        return None


def _gat(raw):
    name = decode_name(raw)
    return name[:-4] if name.lower().endswith(".gat") else name


def parse_party_member(d):
    """0x0ae4: dict(aid, job, level, map, online, leader, name, party) de um membro do grupo. O jogo manda 0 no
    campo de líder para o líder."""
    try:
        aid, gid, leader, job, level, _x, _y, offline = struct.unpack_from("<IIIhhhhB", d, 2)
        return dict(aid=aid, gid=gid, job=job, level=level, online=not offline, leader=leader == 0,
                    party=decode_name(d[23:47]), name=decode_name(d[47:71]), map=_gat(d[71:87]) if not offline else "")
    except struct.error:
        return None


def parse_party_list(d):
    """0x0ae5: (nome do grupo, [dict(aid, name, map, leader, online, job, level)]), 54 bytes por membro."""
    try:
        plen = min(struct.unpack_from("<H", d, 2)[0], len(d))
        out = []
        for o in range(28, plen - 53, 54):
            aid = struct.unpack_from("<I", d, o)[0]
            not_leader, offline = d[o + 48], d[o + 49]
            job, level = struct.unpack_from("<hh", d, o + 50)
            out.append(dict(aid=aid, name=decode_name(d[o + 8:o + 32]), map=_gat(d[o + 32:o + 48]) if not offline else "",
                            leader=not not_leader, online=not offline, job=job, level=level))
        return decode_name(d[4:28]), out
    except (struct.error, IndexError):
        return None


def parse_party_pos(d):
    """0x0107: (aid, x, y) de um membro do grupo no minimapa."""
    try:
        return struct.unpack_from("<Ihh", d, 2)
    except struct.error:
        return None


def parse_name_all(d):
    """0x0a30: (aid, nome, grupo, clã, cargo no clã, id do título)."""
    try:
        aid = struct.unpack_from("<I", d, 2)[0]
        title = struct.unpack_from("<I", d, 102)[0] if len(d) >= 106 else 0
        return (aid, decode_name(d[6:30]), decode_name(d[30:54]), decode_name(d[54:78]), decode_name(d[78:102]),
                title)
    except struct.error:
        return None


def parse_look(d):
    """0x01d7: (aid, tipo, valor, valor 2). Os tipos que interessam estão em LOOK_TYPES."""
    try:
        return struct.unpack_from("<IBii", d, 2)
    except struct.error:
        return None


def parse_ground_unit_old(d):
    """0x011f (formato antigo, o das unidades já no chão no começo da gravação): (id da unidade, quem lançou, x, y,
    tipo, raio, nível). Não traz raio nem nível."""
    try:
        unit, caster, x, y = struct.unpack_from("<IIhh", d, 2)
        return unit, caster, x, y, d[14], 0, 0
    except (struct.error, IndexError):
        return None


def spawn_extra(pid, d):
    """O resto do pacote de aparecer de um jogador: dict(level, guild, emblem, sex, weapon, shield, head_top,
    head_mid, head_bottom, robe, hair, hair_color, cloth_color). No andando (0x09fd) o tempo do passo entra depois
    do chapéu de baixo. O cabelo e as cores (2026-12-05, para desenhar o personagem na aba Dano): cabelo no byte 25,
    as paletas do cabelo e da roupa depois do chapéu do meio (8 replays, 53 jogadores: cabelos 1 a 42, cores 0 a 8,
    e o mesmo valor no pacote parado e no andando em 852 de 852)."""
    try:
        walk = pid in (P_SPAWN_WALK, P_SPAWN_NEW)
        tail = 69 if pid == P_SPAWN_STAND else (75 if walk else 68)
        weapon, shield, bottom = struct.unpack_from("<IIH", d, 27)
        top, mid, hair_color, cloth_color = struct.unpack_from("<HHHH", d, 41 if walk else 37)
        robe = struct.unpack_from("<H", d, 51 if walk else 47)[0]
        guild, emblem = struct.unpack_from("<Ih", d, 53 if walk else 49)
        return dict(level=struct.unpack_from("<h", d, tail)[0], guild=guild, emblem=emblem, sex=d[66 if walk else 62],
                    weapon=weapon, shield=shield, head_top=top, head_mid=mid, head_bottom=bottom, robe=robe,
                    hair=struct.unpack_from("<H", d, 25)[0], hair_color=hair_color, cloth_color=cloth_color)
    except (struct.error, IndexError):
        return None


def spawn_level(pid, d):
    """O nível da unidade no pacote de aparecer (o mesmo campo dos jogadores; conferido em 14 mil aparições de
    monstros com XP na tabela: sempre igual ao nível dela), ou None."""
    try:
        tail = 69 if pid == P_SPAWN_STAND else (75 if pid in (P_SPAWN_WALK, P_SPAWN_NEW) else 68)
        return struct.unpack_from("<h", d, tail)[0]
    except struct.error:
        return None


def parse_party_hp(d):
    """0x080e: (aid, hp, hp máx.)."""
    try:
        return struct.unpack_from("<Iii", d, 2)
    except struct.error:
        return None


CT_EFST_LIST = 18


def statuses_at_start(header, buf):
    """Buffs que já estavam no personagem quando a gravação começou:
    [(efst, duração total ms, restante ms)]. Registros de 28 bytes no container 18.
    O restante no fim do registro é o que o servidor mandou da última vez (ao ligar ou ao entrar no mapa): fica
    velho, e no Milagre é sempre 1 hora (o servidor nunca reenvia). O que falta na hora em que a gravação começa
    vem logo depois do efeito (o cliente desconta o tempo que passou); 999999 com 9999 no fim é "sem tempo"."""
    out = []
    for _cid, d in header.container_chunks(buf, CT_EFST_LIST):
        if len(d) >= 28:
            efst, now_left = struct.unpack_from("<Ii", d)
            total, left = struct.unpack_from("<ii", d, 20)
            if 0 < now_left <= left:
                left = now_left
            out.append((efst, max(0, total), max(0, left)))
    return out


# --- equipamento ----------------------------------------------------------

CT_ITEMS = 8
ITEM_CHUNKS = {4510: "bag", 4601: "worn", 4603: "worn"}   # bolsa, equipado, visual/sombrio
_ITEM_RECORD_SIZES = (221, 172)
_TAG_POS, _TAG_WEAR, _TAG_QTY, _TAG_CARDS, _TAG_ID, _TAG_REFINE, _TAG_GRADE, _TAG_OPTIONS = (
    285, 286, 287, 290, 291, 295, 299, 301)


class Item:
    __slots__ = ("slot", "item_id", "refine", "grade", "cards", "options", "location")

    def __init__(self, slot, item_id, refine=0, grade=0, cards=(), options=(), location=0):
        self.slot, self.item_id, self.refine, self.grade = slot, item_id, refine, grade
        self.cards = [c for c in cards if c]
        self.options = list(options)       # (id, valor, param)
        self.location = location


def _record_size(d):
    for size in _ITEM_RECORD_SIZES:
        if len(d) < size or len(d) % size:
            continue
        ids = [struct.unpack_from("<i", d, r * size + 104)[0] for r in range(len(d) // size)]
        if any(i > 0 for i in ids) and all(0 <= i < 5000000 for i in ids):
            return size
    return 0


def _read_item(d, base, size):
    """Um registro de item: cadeia tag u16 | tamanho u32 | valor (como no rrfparser)."""
    fields = {}
    o = 0
    while o + 6 <= size:
        tag, ln = struct.unpack_from("<HI", d, base + o)
        if o + 6 + ln > size:
            fields = None
            break
        fields[tag] = (base + o + 6, ln)
        o += 6 + ln
    if fields is None or o != size:
        # layout desconhecido: posições fixas
        pos = struct.unpack_from("<h", d, base + 22)[0]
        cards = struct.unpack_from("<4i", d, base + 82)
        return (pos, struct.unpack_from("<i", d, base + 104)[0], struct.unpack_from("<h", d, base + 52)[0],
                struct.unpack_from("<i", d, base + 42)[0], d[base + 134], 0, cards, [])

    def num(tag):
        f = fields.get(tag)
        if not f:
            return 0
        off, ln = f
        return {1: lambda: d[off], 2: lambda: struct.unpack_from("<H", d, off)[0],
                4: lambda: struct.unpack_from("<i", d, off)[0]}.get(ln, lambda: 0)()

    cards = (0, 0, 0, 0)
    f = fields.get(_TAG_CARDS)
    if f and f[1] == 16:
        cards = struct.unpack_from("<4i", d, f[0])
    options = []
    f = fields.get(_TAG_OPTIONS)
    if f and f[1] == 25:
        for i in range(5):
            oid, val, param = struct.unpack_from("<HhB", d, f[0] + i * 5)
            if oid:
                options.append((oid, val, param))
    return (num(_TAG_POS), num(_TAG_ID), num(_TAG_QTY), num(_TAG_WEAR), num(_TAG_REFINE), num(_TAG_GRADE),
            cards, options)


def items_at_start(header, buf):
    """(bolsa {slot: Item}, equipado [Item]) no início da gravação."""
    bag, worn = {}, []
    for cid, d in header.container_chunks(buf, CT_ITEMS):
        kind = ITEM_CHUNKS.get(cid)
        size = _record_size(d) if kind else 0
        if not size:
            continue
        seen = set()
        for base in range(0, len(d) - size + 1, size):
            try:
                pos, item_id, qty, wear, refine, grade, cards, options = _read_item(d, base, size)
            except struct.error:
                continue
            slot = pos - 2
            if item_id <= 0 or qty <= 0 or slot < 0 or slot in seen:
                continue
            seen.add(slot)
            it = Item(slot, item_id, refine, grade, cards, options, wear)
            if kind == "worn" and wear:
                worn.append(it)
            bag.setdefault(slot, it)
    return bag, worn


def parse_wear(pid, d):
    """0x0999/0x099a: (slot, máscara de posição, equipou?, sucesso?)."""
    try:
        slot, loc = struct.unpack_from("<HI", d, 2)
        result = d[10] if pid == P_WEAR else d[8]
        return slot - 2, loc, pid == P_WEAR, result == 0
    except (struct.error, IndexError):
        return None


def parse_item_add(d):
    """0x0a37: Item que entrou na bolsa (slot, id, refino, cartas)."""
    try:
        slot, amount, item_id = struct.unpack_from("<HHI", d, 2)
        refine = d[12]
        cards = struct.unpack_from("<4i", d, 13)
        loc = struct.unpack_from("<I", d, 29)[0]
        return Item(slot - 2, item_id, refine, 0, cards, (), loc) if amount > 0 else None
    except (struct.error, IndexError):
        return None


def parse_ground_item(pid, d):
    """0x0add / 0x009d: (id no chão, item, quantidade, x, y)."""
    try:
        map_id, item = struct.unpack_from("<II", d, 2)
        if pid == P_ITEM_FALL:
            x, y = struct.unpack_from("<HH", d, 13)
            count = struct.unpack_from("<H", d, 19)[0]
        else:
            x, y, count = struct.unpack_from("<HHH", d, 11)
        return map_id, item, count, x, y
    except struct.error:
        return None


ACT_OFFSET = {P_ACT_LEGACY: 26, P_ACT3: 28, P_ACT3_NEW: 29}   # onde fica o tipo de ação em cada versão


def parse_pickup_action(pid, d):
    """Ação de pegar item do chão (o mesmo pacote do ataque, ação 1): (quem pegou, id do item no chão)."""
    try:
        if d[ACT_OFFSET[pid]] != 1:
            return None
        return struct.unpack_from("<II", d, 2)
    except (KeyError, IndexError, struct.error):
        return None


def parse_pose(pid, d):
    """Sentar (ação 2) ou levantar (3), no mesmo pacote do ataque: (quem, ação) ou None."""
    try:
        act = d[ACT_OFFSET[pid]]
        if act not in (2, 3):
            return None
        return struct.unpack_from("<I", d, 2)[0], act
    except (KeyError, IndexError, struct.error):
        return None


def inv_list(cur, pid, d):
    """A lista da bolsa que chega no meio da gravação (INV_PACKETS), pacote a pacote: `cur` é a lista em montagem
    ({slot: [item, quantidade]}) ou None; devolve (lista em montagem, lista pronta ou None). Só a do tipo 0 (a bolsa);
    o equipamento vestido fica de fora, como no cabeçalho da gravação (production.bag_at_start)."""
    if pid == P_INV_START:
        return ({} if len(d) >= 5 and d[4] == 0 else None), None
    if cur is None:
        return None, None
    if pid == P_INV_NORMAL:
        if len(d) > 5 and d[4] == 0:
            for o in range(5, len(d) - 33, 34):
                idx, item, _kind, qty = struct.unpack_from("<hIBh", d, o)
                if item > 0 and qty > 0 and idx >= 2:
                    cur[idx - 2] = [item, qty]
    elif pid == P_INV_EQUIP:
        if len(d) > 5 and d[4] == 0:
            for o in range(5, len(d) - 67, 68):
                idx, item, _kind, _loc, wear = struct.unpack_from("<hIBII", d, o)
                if item > 0 and idx >= 2 and not wear:
                    cur[idx - 2] = [item, 1]
    elif pid == P_INV_END and len(d) >= 3 and d[2] == 0:
        return None, cur
    return cur, None


def inv_items(cur, pid, d):
    """A mesma lista (INV_PACKETS) com cada item inteiro: `cur` é a lista em montagem ({slot: Item}) ou None; devolve
    (lista em montagem, lista pronta ou None). O equipamento vestido entra, com `location` = onde está vestido (0 = na
    bolsa); refino, grau, cartas e opções vêm como no cabeçalho da gravação (items_at_start)."""
    if pid == P_INV_START:
        return ({} if len(d) >= 5 and d[4] == 0 else None), None
    if cur is None:
        return None, None
    try:
        if pid == P_INV_NORMAL:
            if len(d) > 5 and d[4] == 0:
                for o in range(5, len(d) - 33, 34):
                    idx, item, _kind, qty, wear = struct.unpack_from("<hIBhI", d, o)
                    if item > 0 and qty > 0 and idx >= 2:
                        cur[idx - 2] = Item(idx - 2, item, 0, 0, struct.unpack_from("<4i", d, o + 13), (), wear)
        elif pid == P_INV_EQUIP:
            if len(d) > 5 and d[4] == 0:
                for o in range(5, len(d) - 67, 68):
                    idx, item, _kind, _loc, wear = struct.unpack_from("<hIBII", d, o)
                    if item <= 0 or idx < 2:
                        continue
                    options = []
                    for i in range(5):
                        oid, val, param = struct.unpack_from("<HhB", d, o + 40 + i * 5)
                        if oid:
                            options.append((oid, val, param))
                    cur[idx - 2] = Item(idx - 2, item, d[o + 65], d[o + 66], struct.unpack_from("<4i", d, o + 15),
                                        options, wear)
        elif pid == P_INV_END and len(d) >= 3 and d[2] == 0:
            return None, cur
    except struct.error:
        pass
    return cur, None


def parse_item_del(d):
    """0x07fa: (slot da bolsa, quantidade) do item que saiu da bolsa de quem grava (entregue a um NPC, gasto)."""
    try:
        _kind, index, count = struct.unpack_from("<HHH", d, 2)
        return index - 2, count
    except struct.error:
        return None


def npc_say_args(d):
    """[(chave, [argumentos])] das falas de NPC que vêm como chave com argumentos (\x1cCHAVE\x1dA\x1dB\x1c), como
    a do Oscar no fim da Glast Heim Infernal: "vocês derrotaram a {1} na dificuldade {0}"."""
    out = []
    for m in _SAY_ARGS.finditer(d[8:]):
        out.append((m.group(1).decode("ascii"), [a.decode("utf-8", "replace") for a in m.group(2).split(b"\x1d")]))
    return out


_SAY_ARGS = re.compile(rb"\x1c([A-Za-z0-9+/]{2,8})\x1d([^\x1c]*)")


def parse_pickup(d):
    """0x0b41 (e 0x0a37): (item, quantidade, refino) do que entrou na bolsa; None se falhou."""
    try:
        _slot, count, item = struct.unpack_from("<HHI", d, 2)
        if count <= 0 or (len(d) > 34 and d[34] != 0):
            return None
        return item, count, d[12]
    except (struct.error, IndexError):
        return None


def parse_effect(d):
    """0x01f3: (aid, id do efeito)."""
    try:
        return struct.unpack_from("<Ii", d, 2)
    except struct.error:
        return None


def parse_resurrect(d):
    try:
        return struct.unpack_from("<I", d, 2)[0]
    except struct.error:
        return None


def parse_option(d):
    """0x0229: (aid, opções)."""
    try:
        aid = struct.unpack_from("<I", d, 2)[0]
        return aid, struct.unpack_from("<I", d, 10)[0]
    except struct.error:
        return None


HEALTH_BAD = 0x0097           # healthState: veneno 0x01, maldição 0x02, silêncio 0x04, escuridão 0x10, veneno mortal 0x80


def parse_health(d):
    """0x0229: o healthState da unidade (os estados negativos que todos veem), ou None."""
    try:
        return struct.unpack_from("<H", d, 8)[0]
    except struct.error:
        return None


def parse_ground_unit(d):
    """0x09ca: unidade de skill no chão -> (id da unidade, quem lançou, x, y, tipo, raio, nível).
    O tipo é o da unidade (0x9a = Vulcão, 0xf4 = Insígnia da Terra...); o raio conta células para cada lado."""
    try:
        unit, caster, x, y = struct.unpack_from("<IIhh", d, 4)
        if len(d) >= 23:
            kind, radius, _visible, level = struct.unpack_from("<IbBB", d, 16)
        else:                                     # formato antigo: tipo em 1 byte
            kind, radius, level = d[16], 0, d[-1]
        return unit, caster, x, y, kind, max(0, radius), level
    except (struct.error, IndexError):
        return None


def parse_ground_skill(d):
    """0x0117: skill usada numa célula -> (quem usou, skill, nível, x, y). Monstros mandam nível 65535."""
    try:
        skill, src, level, x, y = struct.unpack_from("<HIHhh", d, 2)
        return src, skill, level, x, y
    except struct.error:
        return None


def parse_spawn(pid, d):
    try:
        plen = struct.unpack_from("<H", d, 2)[0]
        objtype = d[4]
        aid, gid = struct.unpack_from("<II", d, 5)
        job = struct.unpack_from("<h", d, 23)[0]
        tail = 68                                 # level (0x09fe)
        if pid == P_SPAWN_STAND:
            tail = 69
        elif pid in (P_SPAWN_WALK, P_SPAWN_NEW):
            tail = 75
        max_hp, hp, boss = struct.unpack_from("<iiB", d, tail + 4)
        name = entity_name(d[tail + 15:plen])
        option = struct.unpack_from("<I", d, 19)[0]
        # boss: 0 = normal, 1 = chefe menor/minion (e bonecos de treino), 2 = MVP
        return Entity(aid, gid, OBJ_KIND.get(objtype, "unknown"), job, name, max_hp, hp, boss, option)
    except (struct.error, IndexError):
        return None
