# -*- coding: utf-8 -*-
"""Captura de rede (teste): das conexões do jogo para arquivos .rrf, um por sessão de jogo.

O netcap entrega os pacotes de cada conexão. Aqui se decide o que é uma conexão com o servidor de mapa (a única que
interessa), de qual personagem ela é, e se escreve um .rrf que cresce enquanto a pessoa joga: o widget segue esse
arquivo como segue uma gravação do jogo. Ao lado de cada .rrf fica um diário (.rede.jsonl) com o que o replay não
tem: o que o jogo ENVIOU (cliques, skills pedidas), as conexões, e o que a captura não entendeu.

Uma sessão começa:
  - quando o personagem entra no jogo com a captura ligada: o servidor manda a conta (0x0283) e, em 1 a 4 s, tudo
    sobre o personagem (atributos, skills, bolsa, grupo, efeitos). A sessão espera essa rajada acabar (0x0b1b) e
    cria o arquivo já com tudo no cabeçalho;
  - ou no meio do jogo, quando dá para saber quem é o personagem (a conta não vem em pacote nenhum que o servidor
    mande à toa): pelo item usado (o jogo envia a conta junto), pela XP ganha, ou casando a skill pedida com a
    skill que o servidor anuncia. Até lá os pacotes ficam guardados e entram no arquivo com o tempo certo.

Troca de servidor de mapa (instâncias) continua a mesma sessão, como no replay do jogo. Sair para a tela de
personagens ou cair encerra.

Privacidade: só a conexão de mapa é lida. Do que o jogo envia, o diário guarda o conteúdo só dos pacotes de uma
lista (andar, atacar, usar skill ou item, conversar com NPC...); do resto, só o tipo e o tamanho: nada de senha,
ficha de sessão ou conversa digitada.
"""

import collections
import json
import os
import re
import struct
import time

import rrf
import rrfwrite

VERSION = 1

# servidor -> jogo: o começo de uma conexão de mapa
P_AID = 0x0283
P_ENTER = (0x02EB, 0x0A18, 0x0073)
P_ACTOR_INIT = 0x0B1B          # o servidor acabou de mandar tudo do personagem
P_EXP = 0x0ACC                 # XP ganha: conta, quanto (int64), base/classe, origem
P_LONGLONG = 0x0ACB            # XP total e a do próximo nível (int64)
P_INV_START, P_INV_NORMAL, P_INV_EQUIP, P_INV_END = 0x0B08, 0x0B09, 0x0B39, 0x0B0B
P_EFST_ENTER = 0x0984          # efeito que já estava ligado quando a unidade entrou na tela (o próprio, ao entrar)
P_GAMEGUARD = 0x09CF           # pergunta do antitrapaça: não vai para o .rrf
P_RESTART = 0x00B3             # voltou para a tela de personagens
# jogo -> servidor
C_ENTER = 0x0436
C_USE_ITEM = 0x00A7            # índice u16, conta u32
C_USE_SKILL = 0x0438           # nível u16, skill u16, alvo u32
C_ACT = 0x0437                 # alvo u32, ação u8
C_LOAD_END = 0x007D
C_EMOTION = 0x00BF             # emoção: qual (u8)
# o que o jogo envia e pode ir inteiro para o diário (não leva texto digitado nem ficha de sessão)
CZ_OPEN = {0x007D, 0x0090, 0x00A7, 0x00AB, 0x00B8, 0x00B9, 0x0118, 0x0146, 0x01A1, 0x01A9, 0x0254, 0x0292, 0x02D8,
           0x035F, 0x0360, 0x0361, 0x0362, 0x0363, 0x0364, 0x0365, 0x0366, 0x0367, 0x0368, 0x0369, 0x0437, 0x0438,
           0x0447, 0x0998, 0x0B1C, 0x0B21, 0x00F7, 0x00BF, 0x00BB, 0x0112, 0x018E, 0x025B, 0x00C5, 0x00C8, 0x00C9,
           0x09D4, 0x09D6, 0x09D8, 0x0AF4, 0x083C, 0x0A68, 0x00B2}
SKIP_ZC = {P_GAMEGUARD}
CHAR_IDS = {0x006B, 0x006C, 0x006D, 0x006E, 0x006F, 0x0070, 0x0071, 0x082D, 0x08B9, 0x099D, 0x09A0, 0x0AC5, 0x0B72,
            0x0840, 0x08BB, 0x08B8, 0x09C2}
LOGIN_IDS = {0x0069, 0x006A, 0x0AC4, 0x0AE3, 0x01DC, 0x0276, 0x0B02, 0x0B60}
NET_ONLY = {0x0ACB, 0x0ACC, 0x0ADF, 0x0AB2, 0x0ABD, 0x0A41, 0x08B3, 0x09CF, 0x0B1D, 0x0935, 0x0936, 0x0937}

WHY_RESTART = "voltou para a tela de personagens"
WHY_STOP = "a captura parou"
CHAR_SIZE = 175                # bytes de cada personagem na lista da tela de personagens
PRE_S = 300.0                  # quanto do que veio antes de saber quem é o personagem entra no arquivo
PRE_MAX = 200000               # ...e no máximo quantos pacotes
SETTLE_S = 6.0                 # entrou no jogo e o 0x0b1b não veio: cria o arquivo assim mesmo
MOVE_S = 90.0                  # troca de servidor de mapa: quanto esperar a conexão nova
VOTES = 2                      # vezes que a mesma conta precisa aparecer casando pedido e resposta

_BAD_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_MAP = re.compile(rb"^[A-Za-z0-9_@\-]{1,11}\.gat$")


def posdir(b):
    return (b[0] << 2) | (b[1] >> 6), ((b[1] & 0x3F) << 4) | (b[2] >> 4)


class CharState:
    """O que se sabe do personagem de uma conexão, atualizado a cada pacote que o servidor manda. `rev` sobe quando
    muda algo do cabeçalho (nome, classe, nível, mapa)."""

    HEAD = ("name", "job", "base_level", "job_level", "map", "sex", "gid")

    def __init__(self):
        self.aid = 0
        self.gid = 0
        self.name = ""
        self.name_from = ""           # de onde veio o nome ("personagens", "grupo", "chat", "gravações")
        self.job = None
        self.sex = None
        self.base_level = None
        self.job_level = None
        self.base_exp = None          # a XP de base de agora (a barra)
        self.next_exp = None
        # o cabeçalho do .rrf guarda o COMEÇO da sessão: a XP de antes do primeiro ganho, o nível de então
        self.start_exp = None
        self.start_next = None
        self.start_level = None
        self.start_map = None         # o mapa de antes da primeira troca; None = ainda não houve troca (é o de agora)
        self.kept = {}                # o primeiro valor que se soube de cada dado do cabeçalho (note)
        self._gain = None             # o último ganho de XP de base avisado (o 0x0acb com o total vem logo depois)
        self.option = None
        self.map = ""
        self.pos = None
        self.map_type = 0
        self.look = {}
        self.stats = {}
        self.need = {}
        self.bonus = {}
        self.vital = {}               # hp, maxhp, sp, maxsp
        self.party_name = ""
        self.party = []
        self.party_exp = None
        self.party_item = None
        self.items = {}               # índice -> dict
        self.statuses = {}            # efst -> (total, restante)
        self.start_packets = {}
        self.guild = ""
        self.rev = 0

    def _set(self, key, value):
        if value is not None and value != "" and getattr(self, key) != value:
            setattr(self, key, value)
            if key in self.HEAD:
                self.rev += 1

    def set_name(self, name, source):
        order = ("", "gravações", "chat", "grupo", "personagens")
        if name and (not self.name or order.index(source) > order.index(self.name_from)) and name != self.name:
            self.name, self.name_from = name, source
            self.rev += 1
        elif name and name == self.name and order.index(source) > order.index(self.name_from):
            self.name_from = source

    def feed(self, pid, d):
        """Um pacote do servidor. Erros de formato não derrubam a captura."""
        try:
            self._feed(pid, d)
        except (struct.error, IndexError, ValueError):
            pass

    def _feed(self, pid, d):
        up = struct.unpack_from
        me = self.aid
        if pid == P_AID:
            self.aid = up("<I", d, 2)[0]
        elif pid in P_ENTER:
            if len(d) >= 9:
                self.pos = posdir(d[6:9])
            if pid == 0x0A18 and len(d) >= 14:
                self._set("sex", d[13] & 1)
        elif pid == rrf.P_PARAM:
            var, val = up("<Hi", d, 2)
            if var == rrf.SP_BASELEVEL:
                self._set("base_level", val)
                if self.start_level is None:
                    # o servidor só manda o nível quando ele muda (nunca na entrada nem ao carregar um mapa: conferido
                    # nas capturas). Chegando numa sessão que já ganhou XP e ainda não sabia o nível, é uma subida: o
                    # nível do começo da sessão era um a menos
                    mid = (self.start_exp is not None or getattr(self, "_gain", None)) and val > 1
                    self.start_level = val - 1 if mid else val
                    self.rev += 1
            elif var == 55:
                self._set("job_level", val)
            elif var in (5, 6, 7, 8):
                self.vital[{5: "hp", 6: "maxhp", 7: "sp", 8: "maxsp"}[var]] = val
            name = rrf.STAT_PARAMS.get(var)
            if name:
                self.stats[name] = val
        elif pid in (rrf.P_LONGPARAM, P_LONGLONG):
            var = up("<H", d, 2)[0]
            val = up("<q", d, 4)[0] if pid == P_LONGLONG else up("<i", d, 4)[0]
            if var == 1:
                if self.start_exp is None:
                    # o total chega logo depois do ganho que o mudou: o começo da sessão é o total menos esse ganho
                    self.start_exp = max(0, val - (self._gain or 0))
                    self.rev += 1
                self.base_exp = val
                self._gain = None
            elif var == 22:
                if self.start_next is None and 0 < val:
                    self.start_next = val
                    self.rev += 1
                self.next_exp = val
        elif pid == P_EXP:
            aid, amount, var = up("<IqH", d, 2)
            if var == 1 and (not me or aid == me):
                self._gain = amount
        elif pid == rrf.P_STATS:
            st = rrf.parse_stats(d)
            if st:
                self.stats.update(st)
                self.need.update(zip(("str", "agi", "vit", "int", "dex", "luk"), up("<12B", d, 4)[1::2]))
        elif pid == rrf.P_STAT_PAIR:
            got = rrf.parse_stat_pair(d)
            if got:
                self.stats[got[0]] = got[1]
                self.bonus[got[0]] = got[2]
        elif pid == rrf.P_LOOK:
            aid, kind = up("<IB", d, 2)
            if me and aid == me:
                val, val2 = up("<II", d, 7) if len(d) >= 15 else (up("<H", d, 7)[0], up("<H", d, 9)[0])
                if kind == 0:
                    self._set("job", val)
                else:
                    key = {1: "hair", 2: "weapon", 3: "low", 4: "top", 5: "mid", 6: "hair_color", 7: "cloth_color",
                           8: "shield", 12: "robe"}.get(kind)
                    if key:
                        self.look[key] = val
                        if kind == 2:
                            self.look["shield"] = val2
        elif pid == rrf.P_OPTION:
            aid = up("<I", d, 2)[0]
            if me and aid == me and len(d) >= 14:
                self.option = up("<I", d, 10)[0]
        elif pid in (rrf.P_MAPMOVE, rrf.P_SERVERMOVE, rrf.P_SERVERMOVE_OLD):
            name = rrf._gat(d[2:18])
            if self.start_map is None and name.lower() != (self.map or "").lower():
                # a primeira troca de mapa: o cabeçalho fica com o mapa de antes. Sem saber qual era (sessão pega no
                # meio do jogo), o 0x0091 o diz quase sempre (98% deles são teleportes dentro do mesmo mapa, medido em
                # 10 mil); a troca de servidor de mapa não diz
                self.note()
                self.start_map = self.map or (name if pid == rrf.P_MAPMOVE else "")
                self.rev += 1
            self._set("map", name)
            self.pos = up("<HH", d, 18)
        elif pid == rrf.P_PARTY_LIST:
            got = rrf.parse_party_list(d)
            if got:
                self.party_name, self.party = got
                for m in self.party:
                    if me and m["aid"] == me:
                        self._adopt_member(m)
        elif pid == rrf.P_PARTY_MEMBER:
            m = rrf.parse_party_member(d)
            if m and me and m["aid"] == me:
                self._adopt_member(m)
        elif pid == rrf.P_GROUP_EXP:
            got = rrf.parse_group_exp(d)
            if got is not None:
                self.party_exp = int(got)
        elif pid == rrf.P_CHAT_SELF:
            text = rrf.decode_name(d[4:])
            if " : " in text:
                self.set_name(text.split(" : ", 1)[0].strip(), "chat")
        elif pid == 0x099B and len(d) >= 4:
            self.map_type = up("<H", d, 2)[0]
            self.start_packets[pid] = bytes(d)
        elif pid in (0x01D6, 0x010F, 0x0235, 0x029D):
            self.start_packets[pid] = bytes(d)
        elif pid == P_INV_START:
            if len(d) >= 5 and d[4] == 0:
                self.items = {}
        elif pid == P_INV_NORMAL:
            if d[4] == 0:
                for o in range(5, len(d) - 33, 34):
                    idx, itid, kind, count, wear = up("<hIBhI", d, o)
                    self.items[idx] = dict(index=idx, item_id=itid, kind=kind, qty=count, wear=0, location=0,
                                           cards=up("<4I", d, o + 13), identified=d[o + 33] & 1)
        elif pid == P_INV_EQUIP:
            if d[4] == 0:
                for o in range(5, len(d) - 67, 68):
                    idx, itid, kind, loc, wear = up("<hIBII", d, o)
                    # as cinco casas de opção: o servidor do ROLatam manda as opções com o contador (d[o + 39])
                    # em 0, e até a 2.3.0 o cabeçalho da sessão saía sem as opções aleatórias das peças
                    opts = [up("<HhB", d, o + 40 + k * 5) for k in range(5)]
                    self.items[idx] = dict(index=idx, item_id=itid, kind=kind, qty=1, wear=wear, location=loc,
                                           cards=up("<4I", d, o + 15), view=up("<H", d, o + 37)[0],
                                           options=[x for x in opts if x[0]], refine=d[o + 65], grade=d[o + 66],
                                           identified=d[o + 67] & 1)
        elif pid == P_EFST_ENTER:
            aid, efst, total, left = up("<IHII", d, 2)
            if me and aid == me:
                self.statuses[efst] = (total, left)

    def _adopt_member(self, m):
        self.set_name(m.get("name") or "", "grupo")
        if m.get("gid"):
            self._set("gid", m["gid"])
        if m.get("job") and self.job is None:
            self._set("job", m["job"])
        if m.get("level") and self.base_level is None:
            self._set("base_level", m["level"])
            if self.start_level is None:
                self.start_level = m["level"]
        if m.get("map") and not self.map:
            self._set("map", m["map"])

    def note(self):
        """Guarda o primeiro valor que se soube de cada dado do cabeçalho (a cada volta da captura): o cabeçalho é o
        COMEÇO da sessão, e o servidor reenvia quase tudo (atributos, skills, visual) a cada mapa carregado."""
        keep = self.kept
        for key in ("sex", "job", "job_level", "option", "party_exp", "party_item"):
            if key not in keep and getattr(self, key) is not None:
                keep[key] = getattr(self, key)
        for key in ("map_type", "guild", "party_name"):
            if key not in keep and getattr(self, key):
                keep[key] = getattr(self, key)
        if "pos" not in keep and self.pos and self.start_map is None:
            keep["pos"] = tuple(self.pos)          # só a posição no mapa do começo
        for key in ("stats", "need", "bonus", "start_packets", "vital", "look"):
            cur, had = getattr(self, key), keep.setdefault(key, {})
            if len(cur) != len(had) or any(k not in had for k in cur):
                for k, v in cur.items():
                    had.setdefault(k, v)

    def inherit(self, old):
        """Esta conexão continua a sessão de `old`: o jogo trocou de servidor de mapa (no ROLatam, a cada mapa). O
        começo da sessão é o que `old` sabia; o que esta conexão já viu só preenche o que faltava. Sem isto o
        cabeçalho ficava com o mapa, o nível e a XP da ÚLTIMA troca (até a 2.3.0), e quem abria a sessão depois lia
        tudo com o nível do fim."""
        for key in ("start_exp", "start_next", "start_level", "start_map"):
            if getattr(old, key) is not None:
                setattr(self, key, getattr(old, key))
        self.kept = old.kept
        self.rev += 1

    def header(self):
        """O que vai para o cabeçalho do .rrf: o COMEÇO da sessão (só o nome pode melhorar depois)."""
        self.note()
        keep = self.kept
        sex = keep.get("sex")
        info = dict(aid=self.aid, gid=self.gid, name=self.name,
                    map=self.map if self.start_map is None else self.start_map, sex=1 if sex is None else sex,
                    job=keep.get("job") or 0, base_level=self.start_level or self.base_level or 0,
                    job_level=keep.get("job_level"), base_exp=self.start_exp, next_exp=self.start_next,
                    option=keep.get("option") or 0,
                    party_exp=keep.get("party_exp"), party_item=keep.get("party_item"),
                    map_type=keep.get("map_type") or 0,
                    stats=dict(keep["stats"]), need=dict(keep["need"]), bonus=dict(keep["bonus"]),
                    guild=keep.get("guild") or "", party_name=keep.get("party_name") or "",
                    start_packets=dict(keep["start_packets"]))
        if keep.get("pos"):
            info["x"], info["y"] = keep["pos"]
        info.update(keep["vital"])
        info.update(keep["look"])
        return info

    def containers(self):
        """O que só entra na criação do arquivo: grupo, bolsa, equipamento e efeitos já ligados."""
        bag, worn = [], {}
        for it in sorted(self.items.values(), key=lambda x: x["index"]):
            rec = rrfwrite.item_record(**it)
            if it.get("wear"):
                worn[it["wear"]] = rec
            else:
                bag.append(rec)
        party = [dict(aid=m["aid"], name=m["name"], map_name=m.get("map") or "", leader=m.get("leader"),
                      online=m.get("online", True)) for m in self.party]
        return dict(items=bag, worn=worn, party=party,
                    statuses=[(efst, total, left) for efst, (total, left) in sorted(self.statuses.items())])


class Session:
    """Uma sessão de jogo de um personagem: um .rrf e o seu diário."""

    def __init__(self, owner, state, t0):
        self.owner = owner
        self.state = state
        self.t0 = t0                  # relógio da captura (s) do instante 0 do arquivo
        self.writer = None
        self.path = None
        self.log = None
        self.packets = 0
        self.sent = 0
        self.last = t0
        self.rev = -1
        self.ended = None
        self.waiting_move = None      # trocando de servidor de mapa desde quando
        self.flows = []
        self.client = None            # o processo do jogo (ao vivo): o widget segue o jogo, e não só a sessão
        self.flow = None              # a conexão por onde ela chega agora (netcap.Flow)
        self.why = ""                 # por que acabou
        self.notes = collections.Counter()
        self.net_only = collections.Counter()
        self.xp = 0

    def ms(self, t):
        return max(0, int(round((t - self.t0) * 1000.0)))

    def open(self, pre):
        st = self.state
        when = time.localtime(self.t0)
        base = "Rede_%s_%s" % (time.strftime("%Y-%m-%d_%H-%M-%S", when), _BAD_NAME.sub("_", st.name) or "sem-nome")
        path = os.path.join(self.owner.out_dir, base + ".rrf")
        n = 1
        while os.path.exists(path):
            n += 1
            path = os.path.join(self.owner.out_dir, "%s_%d.rrf" % (base, n))
        self.path = path
        info = st.header()
        info.update(st.containers())
        self.writer = rrfwrite.RrfWriter(path, when, **info)
        self.rev = st.rev
        try:
            self.log = open(path[:-4] + ".rede.jsonl", "w", encoding="utf-8")
            # comeco=1: o cabeçalho deste arquivo guarda o começo da sessão (até a 2.3.0 ficava com o da última
            # troca de mapa, e o leitor conserta o que dá: meter.net_first)
            self.event(0, "inicio", versao=VERSION, quando=time.strftime("%Y-%m-%d %H:%M:%S", when),
                       fonte=self.owner.backend, tabela=self.owner.table.source, inicio_no_meio=not self.owner_fresh,
                       nome_de=st.name_from, comeco=1)
        except OSError:
            self.log = None
        for t, side, pid, data in pre:
            self.add(t, side, pid, data)

    owner_fresh = False

    def event(self, ms, kind, **extra):
        if self.log is not None:
            row = {"t": ms, "e": kind}
            row.update(extra)
            self.log.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")

    def add(self, t, side, pid, data):
        ms = self.ms(t)
        self.last = t
        if side:
            self.sent += 1
            if pid in CZ_OPEN:
                self.event(ms, "cz", id="%04x" % pid, d=data[2:].hex())
            else:
                self.event(ms, "cz", id="%04x" % pid, n=len(data))
            return
        if pid in SKIP_ZC or (len(data) == 2 and pid not in self.owner.table.recorded):
            # a pergunta do antitrapaça e os avisos vazios que só a rede traz (sinal de vida e parecidos): ficam
            # contados no diário, fora do arquivo
            self.event(ms, "zc", id="%04x" % pid, n=len(data))
            return
        if pid in NET_ONLY or pid not in self.owner.table.recorded:
            self.net_only[pid] += 1
        self.writer.packet(ms, data)
        self.packets += 1

    def flush(self):
        if self.writer is None:
            return
        self.writer.flush()
        self.state.note()
        if self.state.rev != self.rev:
            self.rev = self.state.rev
            self.writer.update(**self.state.header())
            self.event(self.ms(self.last), "personagem", nome_de=self.state.name_from, mapa=self.state.map,
                       classe=self.state.job, nivel=self.state.base_level)
        if self.log is not None:
            self.log.flush()

    def close(self, t, why=""):
        if self.writer is None or self.ended is not None:
            return
        self.ended = t
        self.why = why
        self.event(self.ms(t), "fim", motivo=why, pacotes=self.packets, enviados=self.sent,
                   so_na_rede={"%04x" % k: v for k, v in sorted(self.net_only.items())},
                   notas={"%s" % k: v for k, v in self.notes.items()})
        self.writer.update(**self.state.header())
        self.writer.close()
        if self.log is not None:
            self.log.close()
            self.log = None


class FlowUser:
    """O que a captura sabe de uma conexão: o tipo (mapa, personagens, login, outra) e a sessão."""

    def __init__(self, flow):
        self.flow = flow
        self.kind = None
        self.fresh = False            # vista desde o 0x0283
        self.state = CharState()
        self.session = None
        self.pre = collections.deque()        # (t, sentido, id, dados) antes de a sessão começar
        self.seen = 0
        self.entered = None           # quando o 0x0283 chegou
        self.ready = False            # a rajada de entrada acabou
        self.votes = collections.Counter()
        self.asked = collections.deque(maxlen=8)   # (t, "skill"/"act", skill, alvo) pedidos pelo jogo
        self.moving = None            # o servidor mandou trocar de servidor de mapa (quando)
        self.restart = False
        self.logged = set()           # (id, tamanho) dos pacotes da tela de personagens já anotados no registro
        self.loading = None           # entre a troca de mapa (0x0091) e o fim da carga (0x0b1b): desde quando
        self.load_aids = set()        # as contas dos visuais reenviados nesse meio (é o do próprio personagem)
        self.restored = False         # quem é veio da lembrança da captura anterior (ainda sem conferir)
        self.listed = False           # tela de personagens: a lista desta entrada já começou a chegar


class Sessions:
    """O destino dos pacotes do netcap.Capture: cria e alimenta as sessões. `out_dir`: onde ficam os .rrf.
    `known(aid, gid)`: função que devolve dict(name, job...) de um personagem já visto (gravações antigas), ou None.
    `restore(flow)`: função que devolve dict(aid, gid, name...) quando a captura anterior já seguia esta conexão."""

    def __init__(self, out_dir, table, backend="", known=None, on_event=None, restore=None):
        self.out_dir = out_dir
        self.table = table
        self.backend = backend
        self.known = known
        self.restore = restore
        self.on_event = on_event or (lambda *a: None)
        self.sessions = []            # todas, na ordem em que começaram
        self.errors = {}              # erro ao tratar um pacote -> quantas vezes (o primeiro de cada vai para o registro)
        self.users = []
        self.chars = {}               # chave do cliente -> dict(gid -> dict(name, job, level...)) da tela de personagens
        self.entering = {}            # chave do cliente -> dict(gid, map, t) do personagem escolhido
        self.map_ids = set(table.recorded) | NET_ONLY | {P_AID} | set(P_ENTER)
        self.debug_dir = os.environ.get("RODPS_NET_DEBUG") or None
        os.makedirs(out_dir, exist_ok=True)

    # --- netcap.Capture ------------------------------------------------------

    @staticmethod
    def client_key(flow):
        return flow.pid or flow.client

    def flow_open(self, flow):
        fu = flow.user = FlowUser(flow)
        self.users.append(fu)
        if self.restore is not None and not flow.syn:
            self._restore(fu)

    def _restore(self, fu):
        """A conexão já estava aberta quando a captura ligou. Se a captura anterior seguia esta mesma conexão (o
        mesmo processo do jogo, os mesmos endereços e portas), o personagem é o mesmo: a sessão nova começa no
        primeiro pacote, sem esperar um item, uma skill ou uma troca de mapa para descobrir de quem é."""
        try:
            info = self.restore(fu.flow)
        except Exception:  # noqa: BLE001 - sem a lembrança, a conexão é descoberta do jeito de sempre
            info = None
        if not info or not info.get("aid"):
            return
        st = fu.state
        try:
            st.aid, st.gid = int(info["aid"]), int(info.get("gid") or 0)
        except (TypeError, ValueError):
            st.aid = st.gid = 0
            return
        if info.get("name"):
            source = info.get("name_from")
            st.name = str(info["name"])
            st.name_from = source if source in ("gravações", "chat", "grupo", "personagens") else "gravações"
        for key in ("job", "sex", "base_level", "job_level"):
            if isinstance(info.get(key), int):
                setattr(st, key, info[key])
        if info.get("map"):
            st.map = str(info["map"])
        fu.kind, fu.restored = "map", True

    def _wrong(self, fu, t, aid):
        """A lembrança da captura anterior não valia para esta conexão (a conta que o jogo mostra é outra): a
        sessão aberta com ela acaba, e a conexão recomeça com a conta certa."""
        s = fu.session
        if s is not None and s.ended is None:
            s.close(t, "a conexão era de outro personagem")
            self.on_event("fim", s)
        fu.session, fu.restored = None, False
        fu.state = CharState()
        fu.pre = collections.deque()
        fu.votes = collections.Counter()
        self._vote(fu, aid, VOTES)

    def flow_note(self, flow, side, kind, pid, detail):
        fu = flow.user
        if fu is None or fu.session is None:
            return
        fu.session.notes[kind] += 1
        fu.session.event(fu.session.ms(flow.last), "nota", lado="cz" if side else "zc", tipo=kind, id="%04x" % pid,
                         d=detail)

    def flow_close(self, flow):
        fu = flow.user
        if fu is None:
            return
        s = fu.session
        if s is not None and s.ended is None:
            if fu.moving is not None and not fu.restart:
                s.waiting_move = flow.last
                s.event(s.ms(flow.last), "conexao", o="fechou para trocar de servidor")
            else:
                s.close(flow.last, WHY_RESTART if fu.restart else "a conexão fechou")
                self.on_event("fim", s)
            if s.flow is flow:
                s.flow = None
        if fu in self.users:
            self.users.remove(fu)

    def packet(self, flow, side, t, pid, data):
        fu = flow.user
        try:
            if fu.kind is None:
                self._classify(fu, side, pid)
            if fu.kind == "map":
                self._map_packet(fu, side, t, pid, data)
            elif fu.kind == "char" and side == 0:
                self._char_packet(fu, t, pid, data)
        except Exception as exc:  # noqa: BLE001 - um pacote estranho não pode parar a captura
            import traceback
            key = "%s: %s" % (type(exc).__name__, exc)
            self.errors[key] = self.errors.get(key, 0) + 1
            if self.errors[key] == 1:
                self.on_event("erro", "pacote %04x (%d bytes): %s\n%s" % (pid, len(data), key, traceback.format_exc()))

    # --- que conexão é esta? --------------------------------------------------

    def _classify(self, fu, side, pid):
        if side:
            return
        fu.seen += 1
        if getattr(fu.flow, "lead", 0) == 4:
            fu.kind = "char"                      # só o servidor de personagens manda a conta em 4 bytes soltos antes
        elif pid == P_AID or pid in P_ENTER:
            fu.kind, fu.fresh = "map", True
        elif pid in CHAR_IDS:
            fu.kind = "char"
        elif pid in LOGIN_IDS:
            fu.kind = "login"
        elif pid in self.map_ids:
            fu.kind = "map"
        elif fu.seen > 12:
            fu.kind = "other"

    def _char_packet(self, fu, t, pid, d):
        """A tela de personagens: guarda nome, classe e nível de cada um, e qual foi escolhido (com o mapa). Nada
        disso é segredo; fichas e senha não passam por aqui (são de pacotes que o jogo ENVIA).

        Os dois pacotes valem pelo formato, e não pelo id: o servidor do ROLatam manda ids que a tabela não conhece
        (em 2026-12-02 a conexão inteira era recusada, e personagem sem grupo entrava sem nome, classe, nível e
        mapa). A lista é qualquer pacote que termina em fichas de 175 bytes com cara de personagem; a entrada é o
        personagem (u32) seguido do nome do mapa com ".gat"."""
        key = self.client_key(fu.flow)
        found = None
        try:
            rows = parse_char_list(d) if len(d) >= 4 + CHAR_SIZE else []
            enter = None if rows else parse_enter(d)
            if rows:
                if not fu.listed:
                    fu.listed = True
                    self.chars[key] = {}          # outra entrada na tela (pode ser outra conta): a lista recomeça
                for info in rows:
                    self.chars.setdefault(key, {})[info["gid"]] = info
                found = "%d personagens" % len(rows)
            elif enter:
                self.entering[key] = dict(gid=enter[0], map=enter[1], t=t)
                found = "entrando"
        except (struct.error, IndexError, ValueError):
            found = "formato inesperado"
        # para o registro da captura: o tipo e o tamanho de cada pacote da tela de personagens (nunca o conteúdo)
        if (pid, len(d)) not in fu.logged and len(fu.logged) < 40:
            fu.logged.add((pid, len(d)))
            self.on_event("info", "tela de personagens: pacote %04x, %d bytes%s" % (pid, len(d),
                                                                                   " (%s)" % found if found else ""))
        if self.debug_dir:                        # só no desenvolvimento (RODPS_NET_DEBUG): o pacote inteiro
            try:
                with open(os.path.join(self.debug_dir, "personagens.bin"), "ab") as f:
                    f.write(struct.pack("<dHH", t, pid, len(d)) + d)
            except OSError:
                pass

    # --- a conexão de mapa ---------------------------------------------------

    def _map_packet(self, fu, side, t, pid, d):
        if fu.restored and ((side == 0 and pid == P_EXP and len(d) >= 6)
                            or (side and pid == C_USE_ITEM and len(d) >= 8)):
            # a XP ganha e o item usado trazem a conta de quem joga: confere a lembrança da captura anterior
            aid = struct.unpack_from("<I", d, 4 if side else 2)[0]
            if aid == fu.state.aid:
                fu.restored = False
            elif aid:
                self._wrong(fu, t, aid)
        st = fu.state
        if side == 0:
            if pid == P_AID:
                fu.entered = t
                fu.fresh = True
            st.feed(pid, d)
            if not st.aid:
                self._loading(fu, t, pid, d)
            if pid == P_ACTOR_INIT:
                fu.ready = True
            elif pid in (rrf.P_SERVERMOVE, rrf.P_SERVERMOVE_OLD):
                fu.moving = t
            elif pid == P_RESTART:
                fu.restart = True
            elif pid == P_EXP and not st.aid:
                self._vote(fu, struct.unpack_from("<I", d, 2)[0], VOTES)
            elif not st.aid and fu.asked:
                self._match(fu, t, pid, d)
        else:
            if pid == C_USE_ITEM and len(d) >= 8 and not st.aid:
                self._vote(fu, struct.unpack_from("<I", d, 4)[0], VOTES)
            elif pid == C_USE_SKILL and len(d) >= 10 and not st.aid:
                _lv, skill, target = struct.unpack_from("<HHI", d, 2)
                fu.asked.append((t, "skill", skill, target))
            elif pid == C_ACT and len(d) >= 7 and not st.aid:
                fu.asked.append((t, "act", 0, struct.unpack_from("<I", d, 2)[0]))
            elif pid == C_EMOTION and len(d) >= 3 and not st.aid:
                fu.asked.append((t, "emo", d[2], 0))
        s = fu.session
        if s is None:
            fu.pre.append((t, side, pid, d))
            while fu.pre and (t - fu.pre[0][0] > PRE_S or len(fu.pre) > PRE_MAX):
                fu.pre.popleft()
            if st.aid and (not fu.fresh or fu.ready or (fu.entered is not None and t - fu.entered > SETTLE_S)):
                self._start(fu, t)
            return
        s.add(t, side, pid, d)

    def _loading(self, fu, t, pid, d):
        """Sem saber ainda quem é o personagem: ao carregar um mapa (teleporte, portal), o servidor reenvia ao jogo
        o visual do PRÓPRIO personagem (0x01d7) e, no grupo, a ficha dele (0x0ae4), antes de avisar que a carga
        acabou (0x0b1b). Medido em 105 trocas de mapa: todos os 0x01d7 desse meio eram de quem joga, e o 0x0ae4
        dele chegou 15 a 29 ms depois da troca. Vale quando todos apontam a mesma conta."""
        if pid == rrf.P_MAPMOVE:
            fu.loading, fu.load_aids = t, set()
        elif fu.loading is not None:
            if pid == P_ACTOR_INIT or t - fu.loading > 5.0:
                aids, fu.loading, fu.load_aids = fu.load_aids, None, set()
                if pid == P_ACTOR_INIT and len(aids) == 1:
                    self._vote(fu, aids.pop(), VOTES)
            elif pid == rrf.P_LOOK and len(d) >= 6:
                fu.load_aids.add(struct.unpack_from("<I", d, 2)[0])
            elif pid == rrf.P_PARTY_MEMBER and len(d) >= 6 and t - fu.loading <= 0.1:
                fu.load_aids.add(struct.unpack_from("<I", d, 2)[0])

    def _vote(self, fu, aid, weight=1):
        if not aid:
            return
        fu.votes[aid] += weight
        if fu.votes[aid] >= VOTES:
            fu.state.aid = aid
            # o que já passou e dependia de saber quem é (visual, opções, grupo) é lido de novo
            st = fu.state
            for _t, side, pid, d in fu.pre:
                if side == 0 and pid in (rrf.P_LOOK, rrf.P_OPTION, rrf.P_PARTY_LIST, rrf.P_PARTY_MEMBER, P_EFST_ENTER,
                                         P_EXP):
                    st.feed(pid, d)

    def _match(self, fu, t, pid, d):
        """O servidor anunciou uma skill ou um golpe: é a resposta a um pedido que o jogo acabou de enviar? Quem
        aparece como origem é o personagem."""
        try:
            if pid == 0x07FB:                             # começou a usar: origem, alvo, x, y, skill
                src, dst = struct.unpack_from("<II", d, 2)
                skill = struct.unpack_from("<H", d, 14)[0]
                kind = "skill"
            elif pid == rrf.P_SKILL:                      # dano de skill: skill, origem, alvo
                skill, src, dst = struct.unpack_from("<HII", d, 2)
                kind = "skill"
            elif pid == rrf.P_SKILL_NODMG:                # skill sem dano: skill, nível, alvo, origem
                skill, _lv, dst, src = struct.unpack_from("<HiII", d, 2)
                kind = "skill"
            elif pid in (0x08C8, 0x02E1, 0x008A):         # golpe: origem, alvo
                src, dst = struct.unpack_from("<II", d, 2)
                skill, kind = 0, "act"
            elif pid == 0x00C0 and len(d) >= 7:           # emoção: quem, qual
                src, dst, skill, kind = struct.unpack_from("<I", d, 2)[0], 0, d[6], "emo"
            else:
                return
        except struct.error:
            return
        for at, k, sk, target in fu.asked:
            if k == kind and t - at <= 1.5 and sk == skill and (target == dst or (kind == "skill" and target == src)):
                self._vote(fu, src)
                return

    def _start(self, fu, t):
        st = fu.state
        key = self.client_key(fu.flow)
        # continuação de uma sessão que estava trocando de servidor de mapa?
        for s in self.sessions:
            if s.ended is None and s.waiting_move is not None and s.state.aid == st.aid:
                old = s.state
                for k in ("name", "name_from", "gid", "job", "sex", "base_level", "job_level"):
                    if not getattr(st, k) and getattr(old, k):
                        setattr(st, k, getattr(old, k))
                st.inherit(old)
                s.state = st
                s.waiting_move = None
                s.flows.append(fu.flow.name())
                s.flow = fu.flow
                s.client = s.client or getattr(fu.flow, "pid", 0) or None
                fu.session = s
                s.event(s.ms(t), "conexao", o="servidor de mapa novo", servidor=fu.flow.name().split(" > ")[1])
                pre, fu.pre = list(fu.pre), collections.deque()
                for row in pre:
                    s.add(*row)
                return
        # quem é: a tela de personagens (se foi vista), depois o que já se soube antes
        enter = self.entering.get(key)
        listed = self.chars.get(key) or {}
        info = None
        if fu.fresh and enter and t - enter["t"] < 120:
            st.gid = enter["gid"]
            if not st.map:
                st.map = enter["map"]
            info = listed.get(st.gid)
        elif fu.fresh and not st.gid and len(listed) == 1:
            # a entrada não foi vista, mas a conta só tem um personagem na lista: é ele
            info = next(iter(listed.values()))
            st.gid = info["gid"]
        if info:
            st.set_name(info["name"], "personagens")
            for k in ("job", "sex", "base_level"):
                if getattr(st, k) is None and info.get(k) is not None:
                    setattr(st, k, info[k])
            for k in ("hair", "hair_color", "cloth_color"):
                if info.get(k) is not None:
                    st.look.setdefault(k, info[k])
            if not st.map and info.get("map"):
                st.map = info["map"]
        if self.known and (not st.name or st.job is None):
            try:
                info = self.known(st.aid, st.gid) or {}
            except Exception:  # noqa: BLE001
                info = {}
            if info.get("name"):
                st.set_name(info["name"], "gravações")
            for k in ("job", "sex", "gid"):
                if not getattr(st, k) and info.get(k) is not None:
                    setattr(st, k, info[k])
        pre = list(fu.pre)
        fu.pre = collections.deque()
        t0 = fu.entered if fu.fresh and fu.entered is not None else (pre[0][0] if pre else t)
        s = Session(self, st, t0)
        s.owner_fresh = fu.fresh
        s.flows.append(fu.flow.name())
        s.flow = fu.flow
        s.client = getattr(fu.flow, "pid", 0) or None
        self.sessions.append(s)
        fu.session = s
        s.open(pre)
        self.on_event("inicio", s)

    # --- de tempos em tempos ---------------------------------------------------

    def tick(self, now):
        for fu in self.users:
            if fu.session is None and fu.kind == "map" and fu.state.aid and fu.fresh and not fu.ready \
                    and fu.entered is not None and now - fu.entered > SETTLE_S:
                self._start(fu, now)
        for s in self.sessions:
            if s.ended is not None:
                continue
            if s.waiting_move is not None and now - s.waiting_move > MOVE_S:
                s.close(s.waiting_move, "a conexão com o servidor novo não veio")
                self.on_event("fim", s)
                continue
            s.flush()

    def close(self, now=None):
        for s in self.sessions:
            if s.ended is None:
                s.close(s.last if now is None else now, WHY_STOP)
                self.on_event("fim", s)


def parse_char_list(d):
    """Os personagens de uma lista da tela de personagens: [dict(gid, name, job, base_level, sex, hair...)].
    O registro tem 175 bytes no cliente de 2022 (rAthena, struct CHARACTER_INFO); como o cabeçalho da lista muda de
    um pacote para outro, os registros são achados pelo fim do pacote. Só passa o que tem cara de personagem."""
    size = CHAR_SIZE
    out = []
    n = (len(d) - 4) // size
    if n <= 0:
        return out
    start = len(d) - n * size
    for k in range(n):
        o = start + k * size
        gid = struct.unpack_from("<I", d, o)[0]
        job, = struct.unpack_from("<h", d, o + 84)
        level, = struct.unpack_from("<h", d, o + 92)
        raw = d[o + 108:o + 132].split(b"\0", 1)[0]
        name = rrf.decode_name(raw)
        if not gid or not name or not 1 <= level <= 400 or not 0 <= job < 5000 or any(ord(c) < 32 for c in name):
            continue
        where = bytes(d[o + 140:o + 156]).split(b"\0", 1)[0]
        out.append(dict(gid=gid, name=name, job=job, base_level=level, sex=d[o + 174] & 1,
                        hair=struct.unpack_from("<h", d, o + 86)[0], hair_color=struct.unpack_from("<h", d, o + 104)[0],
                        cloth_color=struct.unpack_from("<h", d, o + 106)[0],
                        map=rrf._gat(d[o + 140:o + 156]) if _MAP.match(where) else ""))
    return out


def parse_enter(d):
    """O aviso de entrada no servidor de mapa, na tela de personagens (0x0ac5; o antigo é o 0x0071): (personagem,
    mapa), ou None. Vale pelo formato: o personagem (u32) e, logo depois, os 16 bytes do nome do mapa com ".gat"."""
    if len(d) < 28:
        return None
    if not _MAP.match(bytes(d[6:22]).split(b"\0", 1)[0]):
        return None
    gid = struct.unpack_from("<I", d, 2)[0]
    return (gid, rrf._gat(d[6:22])) if gid else None
