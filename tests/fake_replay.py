"""Monta arquivos .rrf sinteticos (mesma cifra e layout do cliente) para os testes."""

import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import rrf  # noqa: E402

DATE = (2026, 10, 22, 23, 16, 53)


def container(chunks, keys):
    body = b"".join(struct.pack("<hi", cid, len(d)) + d for cid, d in chunks)
    return rrf.decrypt(body, keys)          # XOR: cifrar = decifrar


def header(aid, player="Tester", map_name="prt_fild08", date=DATE, entities=(), option=0, look=None, sex=None,
           xp=None, buffs=(), party=(), party_exp=None):
    """Cabecalho + containers. O fluxo (tipo 1) comeca logo depois.
    look: {"hair": 22, "top": 1677, ...} (visual de quem grava, como em rrf.LOOK_CHUNKS); sex: 1/0.
    xp: (id do personagem, XP de base no início, XP do nível) -> chunks 1011, 1015 e 1018.
    buffs: [(efst, restante agora, duração total, restante do último aviso do servidor)] -> container 18."""
    keys = rrf.Keys(*date)
    # cada container abre com o marcador do cliente (id proprio, tamanho 0)
    replay_data = [(950, b""), (951, b""), (960, b""), (961, b""), (970, player.encode("utf-8") + b"\0"),
                   (971, map_name.encode() + b"\0")]
    session = [(1000, b""), (1010, struct.pack("<I", aid)), (1014, struct.pack("<I", 4302)),
               (1016, struct.pack("<I", 240)), (1070, struct.pack("<I", option))]
    chunk = dict(rrf.LOOK_CHUNKS)
    session += [(chunk[k], struct.pack("<i", v)) for k, v in (look or {}).items()]
    if sex is not None:
        replay_data.append((rrf.RD_SEX, struct.pack("<i", sex)))
    if xp is not None:
        session += [(1011, struct.pack("<I", xp[0])), (1015, struct.pack("<q", xp[1])), (1018, struct.pack("<q", xp[2]))]
    if party_exp is not None:                 # a divisão de EXP do grupo no começo (1 = igual)
        session.append((1094, struct.pack("<i", party_exp)))
    init = [(10000, b"")] + [(210, spawn0857(*e)) for e in entities] + [(10001, b"")]
    # mesma ordem do cliente: ReplayData por ultimo, logo antes do fluxo
    blobs = [(rrf.CT_SESSION, container(session, keys)),
             (rrf.CT_INITIAL_ENTITIES, container(init, keys))]
    if buffs:
        efst = [(19000, b"")] + [(19011, struct.pack("<Ii3iii", ef, now, 0, 0, 0, total, left))
                                 for ef, now, total, left in buffs] + [(19001, b"")]
        blobs.append((rrf.CT_EFST_LIST, container(efst, keys)))
    if party:                                 # [(aid, nome, mapa ou "" offline)]: o bloco 4015 do container 7
        def field(tag, val):
            return struct.pack("<Hi", tag, len(val)) + val
        recs = b""
        for k, (paid, pname, pmap) in enumerate(party):
            recs += (field(0xFB, b"") + field(0xFD, struct.pack("<I", 1)) + field(0xFE, struct.pack("<I", paid))
                     + field(0xFF, struct.pack("<I", 900 + k)) + field(0x102, struct.pack("<I", 1 if k else 0))
                     + field(0x103, struct.pack("<I", 0 if pmap else 1)) + field(0x104, bytes(4))
                     + field(0x100, pname.encode()) + field(0x101, (pmap + ".rsw").encode() if pmap else b"")
                     + field(0xFC, b""))
        blobs.append((rrf.CT_PARTY, container([(4000, b""), (4014, b"Grupo"), (rrf.PARTY_MEMBERS, recs),
                                                (4001, b"")], keys)))
    blobs.append((rrf.CT_REPLAY_DATA, container(replay_data, keys)))
    head = bytearray(b"<< Ragnarok Replay File Version 0.05 >>\r\n".ljust(0x64, b"\0"))
    head += bytes([5]) + b"GAR" + struct.pack("<hBBBBBB", date[0], date[1], date[2], 0, *date[3:])
    table_len = rrf.FIRST_CONTAINER - rrf.TABLE_OFFSET
    off = len(head) + table_len
    table = b""
    data = b""
    for ctype, blob in blobs:
        table += struct.pack("<Hii", ctype, len(blob), off + len(data))
        data += blob
    table += struct.pack("<Hii", rrf.CT_PACKET_STREAM, 0, off + len(data))
    table = table.ljust(table_len, b"\0")
    return bytes(head) + table + data, keys


def record(t, packet, keys):
    return struct.pack("<iiH", 0, t, len(packet)) + rrf.decrypt(packet, keys)


def skill_damage(src, dst, dmg, skill=5473, hits=3, action=8):
    return struct.pack("<HHIIIiiihhB", rrf.P_SKILL, skill, src, dst, 0, 0, 0, dmg, 5, hits, action)


def auto_attack(src, dst, dmg, action=0, left=0):
    return struct.pack("<HIIIiiiBhBi", rrf.P_ACT3_NEW, src, dst, 0, 0, 0, dmg, 0, 1, action, left)


def spawn(aid, kind, job, name, gid=0, boss=False, pos=None, stand=False, hp=None, raw_name=None):
    """0x09fe com os campos que o medidor le nas posicoes certas; com stand=True, o 0x09ff (aparecer parado), que
    tem 1 byte a mais antes do nivel. pos = (x, y) da unidade. hp = (vida máx., vida atual), como os adversários
    da arena noturna mandam (sem ele, -1 como a LATAM); raw_name = os bytes do nome (ex.: coreano em cp949)."""
    kinds = {v: k for k, v in rrf.OBJ_KIND.items()}
    extra = 1 if stand else 0
    p = bytearray(83 + extra)
    struct.pack_into("<HHBII", p, 0, rrf.P_SPAWN_STAND if stand else rrf.P_SPAWN_IDLE, 0, kinds[kind], aid, gid)
    struct.pack_into("<h", p, 23, job)
    if pos is not None:
        x, y = pos
        p[63:66] = bytes([x >> 2, ((x & 3) << 6) | (y >> 4), (y & 0x0F) << 4])
    level = (2 if boss else 0) if isinstance(boss, bool) else boss   # 0 normal, 1 chefe menor, 2 MVP
    max_hp, cur_hp = hp if hp is not None else (-1, -1)              # a LATAM manda -1 no HP
    struct.pack_into("<iiB", p, 72 + extra, max_hp, cur_hp, level)
    p += raw_name if raw_name is not None else name.encode("utf-8")
    struct.pack_into("<H", p, 2, len(p))
    return bytes(p)


def spawn0857(aid, kind, job, name):
    kinds = {v: k for k, v in rrf.OBJ_KIND.items()}
    p = bytearray(69)
    struct.pack_into("<HHBI", p, 0, rrf.P_INITIAL_SPAWN, 0, kinds[kind], aid)
    struct.pack_into("<h", p, 19, job)
    p += name.encode("utf-8")
    struct.pack_into("<H", p, 2, len(p))
    return bytes(p)


def vanish(aid, kind=1):
    return struct.pack("<HIB", rrf.P_VANISH, aid, kind)


def ground_unit(unit, caster):
    return struct.pack("<HHIIhhBBB", rrf.P_GROUND_UNIT, 19, unit, caster, 10, 10, 0x7e, 1, 1)


def ground_area(unit, caster, x, y, kind, level, radius=0):
    """0x09ca no formato atual (23 bytes): uma célula de área no chão (kind 0x9a = Vulcão, 0xf4 = Insígnia da Terra)."""
    return struct.pack("<HHIIhhIbBB", rrf.P_GROUND_UNIT, 23, unit, caster, x, y, kind, radius, 1, level)


def ground_gone(unit):
    """0x0120: a célula saiu do chão."""
    return struct.pack("<HI", rrf.P_GROUND_GONE, unit)


def ground_skill(src, skill, level, x, y):
    """0x0117: skill usada numa célula (monstros mandam nível 65535)."""
    return struct.pack("<HHIHhhI", rrf.P_GROUND_SKILL, skill, src, level, x, y, 0)


def stop(aid, x, y):
    """0x0088: a unidade parou em (x, y)."""
    return struct.pack("<HIhh", rrf.P_STOP, aid, x, y)


def server_move(name, x, y):
    """0x0ac7: quem grava foi para um mapa de outro servidor de mapa (mapa, x, y, IP, porta, domínio)."""
    return struct.pack("<H16shh", rrf.P_SERVERMOVE, name.encode() + b".gat", x, y) + bytes(134)


def map_move(name, x, y):
    """0x0091: quem grava trocou de mapa ou teleportou."""
    return struct.pack("<H16shh", rrf.P_MAPMOVE, name.encode() + b".gat", x, y)


def monster_info(cls, hp, level=250, size=2):
    """0x018c: resultado do Sentido (classe, nível, tamanho, HP atual, DEF, raça, DEFM, propriedade + 9 taxas)."""
    return struct.pack("<HHHHIHHHH", rrf.P_MONSTER_INFO, cls, level, size, hp, 346, 9, 102, 40) + bytes(9)


def devotion(src, targets, dist=11):
    """0x01cf: a lista inteira da Redenção de um Guardião Real (até 5)."""
    t = list(targets) + [0] * (5 - len(targets))
    return struct.pack("<HI5IH", rrf.P_DEVOTION, src, *t, dist)


def group_exp(mode):
    return struct.pack("<HI", rrf.P_GROUP_EXP, mode)


def mvp_exp(value):
    return struct.pack("<HI", rrf.P_MVP_EXP, value)


def sys_msg(msg):
    return struct.pack("<HH", rrf.P_MSG, msg)


def name_all(aid, name, party="", guild="", position="", title=0):
    f = lambda s: s.encode("utf-8").ljust(24, b"\0")  # noqa: E731
    return struct.pack("<HI", rrf.P_NAME_ALL, aid) + f(name) + f(party) + f(guild) + f(position) + struct.pack("<I", title)


def party_member(aid, name, map_name, job, level, online=True, leader=False, party="Grupo"):
    """0x0ae4: um membro do grupo (o jogo manda 0 no campo de líder para o líder)."""
    p = struct.pack("<HIIIhhhhB", rrf.P_PARTY_MEMBER, aid, 0, 0 if leader else 1, job, level, 0, 0, 0 if online else 1)
    return (p + party.encode().ljust(24, b"\0") + name.encode().ljust(24, b"\0")
            + (map_name + ".gat").encode().ljust(16, b"\0") + b"\0\0")


def moving0856(aid, kind, job, name):
    """0x0856 (quem já andava na tela quando a gravação começou): sem GID, classe no byte 19, nome no 75."""
    kinds = {v: k for k, v in rrf.OBJ_KIND.items()}
    p = bytearray(75)
    struct.pack_into("<HHBI", p, 0, rrf.P_INITIAL_WALK, 0, kinds[kind], aid)
    struct.pack_into("<h", p, 19, job)
    p += name.encode()
    struct.pack_into("<H", p, 2, len(p))
    return bytes(p)


def skill_entry_old(unit, caster, x, y, kind):
    """0x011f: unidade de skill no chão no formato antigo (a que já estava lá no começo da gravação)."""
    return struct.pack("<HIIhhBB", rrf.P_SKILL_ENTRY_OLD, unit, caster, x, y, kind, 1)


def build(aid, events, **kw):
    """events: lista de (t_ms, pacote). Devolve (bytes do arquivo, offset do fluxo)."""
    head, keys = header(aid, **kw)
    return head + b"".join(record(t, p, keys) for t, p in events), len(head)


def without_table(data):
    """Como o arquivo fica nos primeiros ~9 s da gravacao: tabela do cabecalho vazia."""
    z = bytearray(data)
    z[rrf.TABLE_OFFSET:rrf.FIRST_CONTAINER] = bytes(rrf.FIRST_CONTAINER - rrf.TABLE_OFFSET)
    return bytes(z)


def skill_use(src, dst, skill, level=1):
    return struct.pack("<HHiIIB", rrf.P_SKILL_NODMG, skill, level, dst, src, 1)


def quest_hunt(entries):
    """0x0afe: progresso de caça; entries = [(missão, id da caça, meta, contagem[, ordem do objetivo (1)])]."""
    body = b"".join(struct.pack("<IIIHH", e[0], e[1], e[4] if len(e) > 4 else 1, e[2], e[3]) for e in entries)
    return struct.pack("<HHH", rrf.P_QUEST_HUNT, 6 + len(body), len(entries)) + body


def _quest_target(mob, place=None):
    """O campo do nome do alvo: o código do monstro entre dois 0x1c ou, no objetivo do mapa inteiro, o mapa."""
    raw = place.encode("ascii") if place else b"\x1c" + (b"%04x" % (mob & 0xFFFF)) + b"\x1c"
    return raw.ljust(24, b"\0")


def quest_list(quests_):
    """0x0aff: as missões em andamento; quests_ = [(missão, [(ordem, monstro, contagem, meta[, mapa])])]."""
    body = b""
    for quest, objs in quests_:
        body += struct.pack("<IBIIH", quest, 0, 0, 0, len(objs))
        for o in objs:
            body += struct.pack("<IIIIHHHH", quest, o[0], 0, o[1], 0, 0, o[2], o[3])
            body += _quest_target(o[1], o[4] if len(o) > 4 else None)
    return struct.pack("<HHI", rrf.P_QUEST_LIST, 8 + len(body), len(quests_)) + body


def quest_goals(entries):
    """0x08fe: as metas da missão recém-aceita; entries = [(missão, monstro, meta, contagem)]."""
    body = b"".join(struct.pack("<IIHH", *e) for e in entries)
    return struct.pack("<HH", rrf.P_QUEST_GOALS, 4 + len(body)) + body


def quest_done(quest):
    """0x02b4: a missão saiu da lista (concluída ou entregue)."""
    return struct.pack("<HI", rrf.P_QUEST_DONE, quest)


def quest_add(quest, objs=()):
    """0x0b0c: missão recebida (a espera do Lanche do Diabo nasce na entrega do lanche). objs: os objetivos de
    caça, até 3: [(ordem, monstro[, mapa])] (a meta de cada um vem em quest_goals)."""
    body = b""
    for o in objs[:3]:
        body += struct.pack("<IIIIHHH", quest, o[0], 0, o[1], 0, 0, 0) + _quest_target(o[1], o[2] if len(o) > 2 else None)
    return struct.pack("<HIBIIH", rrf.P_QUEST_ADD, quest, 1, 0, 0, len(objs[:3])) + body.ljust(138, b"\0")


def item_del(slot, count):
    """0x07fa: o item do slot (da bolsa, como em items_at_start) saiu da bolsa de quem grava."""
    return struct.pack("<HHHH", rrf.P_ITEM_DEL, 0, slot + 2, count)


def inv_list(items, equips=(), kind=0):
    """A lista da bolsa que o servidor manda a cada mapa carregado: [começo, itens, equipamentos, fim]. items:
    [(slot, item, quantidade)]; equips: [(slot, item, vestido?[, posição (bits, 2 = arma)[, refino]])]; kind 0 = a
    bolsa (2 e 3: armazém...)."""
    normal = b"".join(struct.pack("<hIBhI", slot + 2, item, 3, qty, 0) + bytes(21) for slot, item, qty in items)
    worn = b""
    for e in equips:
        loc = e[3] if len(e) > 3 else 2
        worn += (struct.pack("<hIBII", e[0] + 2, e[1], 4, loc, loc if e[2] else 0) + bytes(50)
                 + bytes([e[4] if len(e) > 4 else 0, 0, 0]))
    return [struct.pack("<HHB", rrf.P_INV_START, 5, kind),
            struct.pack("<HHB", rrf.P_INV_NORMAL, 5 + len(normal), kind) + normal,
            struct.pack("<HHB", rrf.P_INV_EQUIP, 5 + len(worn), kind) + worn,
            struct.pack("<HBB", rrf.P_INV_END, kind, 0)]


def wear(slot, location):
    """0x0999: quem grava vestiu o item do slot na posição (bits)."""
    return struct.pack("<HHIHB", rrf.P_WEAR, slot + 2, location, 0, 0)


def takeoff(slot, location):
    """0x099a: quem grava tirou o item do slot."""
    return struct.pack("<HHIB", rrf.P_TAKEOFF, slot + 2, location, 0)


def item_throw(slot, count):
    """0x00af: o item do slot foi largado no chão por quem grava."""
    return struct.pack("<HHH", rrf.P_ITEM_THROW, slot + 2, count)


def pickup(slot, item, count):
    """0x0b41: item entrou na bolsa de quem grava no slot."""
    return struct.pack("<HHHI", rrf.P_PICKUP, slot + 2, count, item) + bytes(60)


def npc_say(npc, key, *args):
    """0x00b4: fala de NPC como chave, com os argumentos depois de bytes 0x1d (como a do Oscar no fim da Glast
    Heim Infernal)."""
    body = bytes([0x1C]) + key.encode("ascii") + b"".join(bytes([0x1D]) + str(a).encode("utf-8") for a in args)
    body += bytes([0x1C, 0])
    return struct.pack("<HHI", rrf.P_NPC_SAY, 8 + len(body), npc) + body


def cast(src, dst, skill, ms):
    return struct.pack("<HIIhhHIIB", rrf.P_CAST2, src, dst, 0, 0, skill, 0, ms, 0)


def mvp(aid):
    """0x010c: `aid` ganhou o MVP."""
    return struct.pack("<HI", rrf.P_MVP, aid)


def item_use(aid, item, left, ok=True, index=2):
    """0x01c8: `aid` usou `item` e sobraram `left`."""
    return struct.pack("<HHIIHB", rrf.P_ITEM_USE, index, item, aid, left, 1 if ok else 0)


def rekey(data, date):
    """O mesmo replay cifrado como se tivesse sido gravado em `date` (ex.: 0 h, chave fraca)."""
    h = rrf.Header(data)
    new = rrf.Keys(*date)
    out = bytearray(data)
    struct.pack_into("<hBBBBBB", out, 0x68, date[0], date[1], date[2], 0, *date[3:])
    for t, ln, off in h.containers:
        if t != rrf.CT_PACKET_STREAM and ln > 0:
            plain = rrf.decrypt(data[off:off + ln], h.keys)
            out[off:off + ln] = rrf.decrypt(plain, new)
    p = h.stream_offset
    while p + rrf.REC_HEADER <= len(data):
        ln = struct.unpack_from("<H", data, p + 8)[0]
        a, b = p + rrf.REC_HEADER, p + rrf.REC_HEADER + ln
        if b > len(data):
            break
        out[a:b] = rrf.decrypt(rrf.decrypt(data[a:b], h.keys), new)
        p = b
    return bytes(out)


def status(aid, efst, on, total=0, left=0, val1=0, val2=0):
    """0x0983: buff/debuff ligou ou desligou (val1 = nível ou força do efeito; val2 = o bônus sorteado do Anel dos
    Nibelungos)."""
    return struct.pack("<HHIBIIiii", rrf.P_STATUS3, efst, aid, 1 if on else 0, total, left, val1, val2, 0)


def status2(aid, efst, on, left=0, val1=0, val2=0):
    """0x043f: o mesmo com só o tempo que falta (o jogo reenvia assim quando alguém volta à vista)."""
    return struct.pack("<HHIBIiii", rrf.P_STATUS2, efst, aid, 1 if on else 0, left, val1, val2, 0)


def party_hp(aid, value, max_hp):
    """0x080e: HP de um membro do grupo (só quem está no grupo recebe)."""
    return struct.pack("<HIii", rrf.P_PARTY_HP, aid, value, max_hp)


def party_leave(aid, name, reason=0):
    """0x0105: um membro saiu do grupo (0 = saiu, 1 = expulso), no formato do rAthena."""
    return struct.pack("<HI24sB", rrf.P_PARTY_LEAVE, aid, name.encode(), reason)


def party_pos(aid, x, y):
    """0x0107: um membro do grupo no minimapa (o jogo só manda dos que estão no mesmo mapa)."""
    return struct.pack("<HIhh", rrf.P_PARTY_POS, aid, x, y)


def party_list(members, party="Grupo"):
    """0x0ae5: o grupo inteiro; members = [(aid, nome, mapa ou "" se offline)], 54 bytes cada."""
    body = b"".join(struct.pack("<II24s16sBBhh", aid, 0, name.encode(), ((m + ".gat") if m else "").encode(), 1,
                                0 if m else 1, 4256, 200) for aid, name, m in members)
    return struct.pack("<HH", rrf.P_PARTY_LIST, 28 + len(body)) + party.encode().ljust(24, b"\0") + body


def resurrect(aid):
    """0x0148: o jogador ressuscitou."""
    return struct.pack("<HIH", rrf.P_RESURRECT, aid, 0)


def hp(value, var=rrf.SP_HP):
    """0x00b0: HP (ou HP máx.) do próprio jogador."""
    return struct.pack("<HHi", rrf.P_PARAM, var, value)


def build_grf(path, files):
    """data.grf mínimo no formato 0x300 ("Event Horizon"), com os arquivos {nome: bytes} compactados."""
    import zlib
    body = b""
    table = b""
    for name, data in files.items():
        packed = zlib.compress(data)
        table += name.encode("cp949") + b"\0" + struct.pack("<IIIBQ", len(packed), len(packed), len(data), 1, len(body))
        body += packed
    ztable = zlib.compress(table)
    head = b"Event Horizon\x00c\x00" + bytes(14) + struct.pack("<QII", len(body), len(files), 0x300)
    with open(path, "wb") as f:
        f.write(head + body + struct.pack("<III", 0, len(ztable), len(table)) + ztable)


def broadcast(key, value=None):
    """0x01c3: anúncio do mapa com o texto como chave entre bytes 0x1c, como nas instâncias (`value`: o número ou
    texto que entra no anúncio, depois de um byte 0x1d)."""
    arg = b"" if value is None else bytes([0x1D]) + str(value).encode("ascii")
    body = bytes([0x1C]) + key.encode("ascii") + arg + bytes([0x1C, 0])
    return struct.pack("<HH", rrf.P_BROADCAST, 16 + len(body)) + bytes.fromhex("ffff000090010c0000000000") + body


def broadcast_list(key, *args, raw=None):
    """0x01c3 com vários argumentos (\x1cCHAVE\x1dA\x1dB\x1c), como o da arena noturna: "HP! {0}, Barreira de Aura de
    {1} estrelas!". raw = o corpo inteiro em bytes (ex.: uma chave dentro de um argumento)."""
    body = raw if raw is not None else (bytes([0x1C]) + key.encode("ascii")
                                        + b"".join(bytes([0x1D]) + str(a).encode("utf-8") for a in args) + bytes([0x1C]))
    body += b"\0"
    return struct.pack("<HH", rrf.P_BROADCAST, 16 + len(body)) + bytes.fromhex("ffff000090010c0000000000") + body


def effect(aid, effect_id):
    """0x01f3: efeito especial numa unidade (ex.: 537 = armadilha da Torre da Constelação)."""
    return struct.pack("<HIi", rrf.P_EFFECT, aid, effect_id)
