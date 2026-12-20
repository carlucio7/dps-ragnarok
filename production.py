# -*- coding: utf-8 -*-
"""Sessão de produção: o que quem grava cria com as skills de criação (Preparar Poção, Culinária Avançada,
Farmacologia Avançada e Manipular Poção), minuto a minuto, de onde veio o material, quanto custou e onde foi o
tempo; e as contas da Bancada de Poções (rendimento esperado pelas fórmulas da browiki).

Como uma criação é reconhecida (o mesmo da skill replay-producao, conferido no Potando: 6.570 criações, todas com
"Sucesso"): o menu de criação abre (0x025a ou 0x018d), o material sai da bolsa (0x07fa com motivo 0) e o produto
entra (0x0b41) sem vir do carrinho, do armazém nem da loja.

O que o replay traz e a Bancada usa: os níveis das skills (a lista de skills chega no começo de toda gravação, 0x010f),
o nível de base, os atributos com os bônus (0x0141) e, quando há compra no NPC, o preço de cada item (0x0b77, com o
desconto do Mercador). O nível de classe vem da sessão (o 1019, a conferir); o resto a pessoa informa.
"""

import bisect
import collections
import json
import os
import re
import statistics
import struct
import time

import i18n
import rrf
import sounds
from i18n import _

# skills de criação cobertas (as outras ficam para depois, como o usuário pediu em 2026-11-26)
PHARMACY, COOKING, S_PHARMACY, BIONIC = 228, 2495, 2497, 5336
CRAFT_SKILLS = (PHARMACY, COOKING, S_PHARMACY, BIONIC)
RESEARCH, FCP = 227, 479              # Pesquisa de Poções, Proteção Química Total
SIT_EFST = 622                        # sentado: a macro senta para comprar no NPC sem andar (o usuário, 2026-11-26)
MARIONETTE_EFST = 122                 # Controle de Marionete em quem recebe (121 é o de quem usa)
# classes de alquimia (Alquimista, Criador, Bioquímico, Cientista e os Mini): nelas o Controle de Marionete também abre
# a pergunta da sessão de produção. O usuário: "O gatilho que esperei foi o controle de Marionete" (a criação sozinha,
# sem a Marionete, também vale)
ALCHEMY_JOBS = {18, 4019, 4041, 4071, 4078, 4107, 4259}

MSG_FULL, MSG_NO_MAT, MSG_OK, MSG_FAIL = 1572, 1573, 1574, 1575
REASON_SPENT = 0                      # 0x07fa: 0 = gasto (material), 5 = carrinho, 6 = vendido...
LIST_MS = 30000                       # o menu de criação pode ficar aberto um tempo até a escolha
MAT_MS = 5000                         # material gasto sem produto em até 5 s não é da mesma criação
SAME_MS = 50                          # produtos extras da mesma criação chegam juntos
SHOP_MS = 15000                       # compra: o item entra logo depois da janela da loja
MOVE_MS = 1000                        # a saída do carrinho chega até ~10 ms antes da entrada na bolsa
STOP_MS = 1500                        # intervalo entre criações acima disto é uma parada (a mediana é ~0,25 s)
ZENY = 20                             # 0x00b1 tipo 20: zeny de quem grava
# desempenho e quebras do loop de compras (o usuário, 2026-12-01: "verifique todos os meus replays de produção para
# identificar travamentos do client, quedas bruscas de fps e, se possível, lag spikes... o loop de compras é quebrado
# por algum motivo e precisa ser reiniciado"; depois "Pode adicionar as 4 faixas"). O cliente grava os próprios
# cliques (rrf.P_UI): do clique à resposta do servidor é o tempo de resposta (mediana de 36 a 44 ms nos 10 replays;
# toda resposta acima de 120 ms caiu numa travada do próprio jogo). As quebras começavam num clique da macro que o jogo
# não registrou (o Comprar da janela Comprar/Vender, 2,3% das vezes, nos cliques de 5 ms); a quantidade no chat, o
# zoom e o personagem andando vinham depois (o usuário: "O personagem andar ou dar zoom é resultado, não causa")
UI_CLICKS, UI_BASKET = 0x0384, 0x0385  # rrf.P_UI: os cliques e a quantidade; o item posto na cesta da loja
UI_CRAFT, UI_QTY, UI_DEAL, UI_BUY = 0x5E, 0x0F, 0x19, 0x17   # item escolhido no menu de criação, quantidade,
                                                             # janela Comprar/Vender, Comprar da loja
UI_DEAL_BUY = 225                     # na janela Comprar/Vender: o Comprar (outro valor: fechou sem comprar)
P_DEAL = 0x00C4                       # ZC_SELECT_DEALTYPE: a janela Comprar/Vender do NPC abriu
P_PET_FEED = 0x01A3                   # ZC_FEED_PET: o mascote comeu (resultado, item). A ração sai da bolsa com o
PET_FEED_MS = 500                     # mesmo 0x07fa do material gasto, no mesmo instante, e não é material
RESP_MAX_MS = 5000                    # clique sem resposta em 5 s: não conta
LAG_SPIKE_MS = 300                    # resposta acima disto com o jogo rodando normal: pico de lag
LAG_TYPICAL_N = 200                   # a resposta típica: a mediana das últimas
FREEZE_MS = 300                       # travada do jogo (a mesma medida de stats.FREEZE_MS)
DEAL_CLICK_MS = 1500                  # janela Comprar/Vender sem o Comprar em 1,5 s: o clique não pegou
BUY_CLICK_MS = 3000                   # item na cesta sem o Comprar da loja em 3 s: a compra não foi confirmada
LOOP_ACTIVE_MS = 15000                # só é quebra com a produção rodando: a última criação há menos de 15 s
BREAK_MERGE_MS = 20000                # sinais a menos de 20 s um do outro: a mesma quebra
# andar só é sinal logo depois do fim da criação ("Material não existe"), a hora em que a macro clica no NPC: no
# Manipular Poção andar faz parte da rotina (o proc da bota; o 0191 deu 17 andadas assim)
WALK_AFTER_NOMAT_MS = 6000
# a causa de cada quebra é o primeiro sinal dela. O personagem andar vem de um clique em Comprar que caiu no chão
# porque a janela do NPC não abriu
BREAK_CAUSES = {"deal": "Comprar não pegou", "buy": "Compra não confirmada", "chat": "Quantidade foi para o chat",
                "walk": "A janela do NPC não abriu"}
# no widget, a causa curta (a coluna da direita tem 40% da linha)
BREAK_SHORT = {"deal": "Comprar", "buy": "compra", "chat": "chat", "walk": "NPC"}
RECENT_MS = 60000                     # travada ou pico de lag há menos de 1 min: a linha fica amarela
BREAK_RECENT_MS = 120000              # quebra há menos de 2 min: vermelha
FPS_LOW, FPS_BAD = 60, 30             # FPS de agora abaixo disso: amarelo, vermelho
FPS_NOW_MS = 2000                     # o FPS de agora: a média dos últimos 2 s


def _u16(d, o):
    return struct.unpack_from("<H", d, o)[0]


class Tracker:
    """A produção de quem grava, lida pacote a pacote (ao vivo e no replay aberto). Combat chama feed() com os pacotes
    de rrf.PROD_PACKETS e use() com cada skill de criação usada."""

    def __init__(self, me):
        self.me = me
        self.bag = {}                 # slot -> [item, quantidade]
        self.bag_known = False        # a bolsa veio inteira (do cabeçalho ou de uma lista do servidor)?
        self._inv = None              # a lista da bolsa que o servidor está mandando (rrf.inv_list)
        self.crafts = []              # [t, item, qtd, skill, nível, extra?, receita ((item, qtd), ...)]
        self.fails = []               # (t, item, skill, receita)
        self.no_mat = []              # t de cada "Material não existe"
        self.no_room = []             # t de cada "Libere espaço no inventário"
        self.ok_msgs = 0              # "Sucesso" (0x07e6 1574): na Farmacologia Avançada, um por criação
        self.entries = []             # (t, item, qtd, origem): o que entrou na bolsa sem ser criado
        self.buys = []                # (t, item, qtd, preço por unidade ou None): compras no NPC
        self.prices = {}              # item -> (preço, com desconto), das listas de compra dos NPCs
        self.skill_lv = {}            # skill -> nível (a lista de skills do começo da gravação)
        self.uses = []                # (t, skill, nível) das skills de criação usadas por quem grava
        self.shop_t = []              # t de cada pacote de loja de NPC
        self.move_t = []              # t de cada saída do carrinho ou do armazém para a bolsa
        self.zeny = []                # (t, zeny)
        self.rtt = []                 # (t do clique, ms): do clique que o cliente gravou à resposta do servidor
        self.slow = []                # as respostas de LAG_SPIKE_MS ou mais (os picos, sem percorrer todas)
        self.breaks = []              # [t, causa, t do último sinal]: as quebras do loop de compras (BREAK_CAUSES)
        self.version = 0
        self._want = None             # (t, pacotes que respondem) do último clique ainda sem resposta
        self._deal = None             # t da janela Comprar/Vender aberta, esperando o Comprar
        self._basket = None           # t do último item na cesta (ou quantidade), esperando o Comprar da loja
        self._pend = []               # (t, item, qtd) material gasto ainda sem produto
        self._list_t = None
        self._shop_t = None
        self._use = (None, None, 0)   # (t, skill, nível) do último uso
        self._outs = []               # [t, qtd, origem] saídas do carrinho/armazém ainda sem a entrada na bolsa
        self._pet_fed = None          # (t, item): o mascote comeu e o 0x07fa da ração ainda não veio
        self._cache = {}

    # ------------------------------------------------------------ leitura

    def set_bag(self, bag):
        """A bolsa no começo da gravação: {slot: (item, quantidade)}."""
        self.bag = {k: [v[0], v[1]] for k, v in bag.items()}
        self.bag_known = bool(self.bag)

    def use(self, t, skill, level):
        self._use = (t, skill, level)
        self.uses.append((t, skill, level))
        self.version += 1

    def used(self, slot, item, left):
        """Quem grava usou um item da bolsa (poção, comida, pergaminho): o aviso de uso (0x01c8) traz quantos sobraram
        naquele espaço, e nenhum 0x07fa vem junto. Sem isto a bolsa seguia com a quantidade de antes do uso (medido em
        2026-12-14 em 40 sessões: em 492 de 492 usos a bolsa ficou para trás)."""
        if left > 0:
            self.bag[slot] = [item, left]
        else:
            cell = self.bag.get(slot)
            if cell is not None and cell[0] == item:
                del self.bag[slot]

    def feed(self, t, pid, d):
        if t > 0:                     # o texto digitado (rrf.P_UI 0x0386) vem com tempo 0
            w = self._want
            if w is not None and pid in w[1]:
                ms = t - w[0]
                if 0 <= ms <= RESP_MAX_MS:
                    self.rtt.append((w[0], ms))
                    if ms >= LAG_SPIKE_MS:
                        self.slow.append((w[0], ms))
                self._want = None
            if self._deal is not None and t - self._deal > DEAL_CLICK_MS:
                self._break(self._deal, "deal")
                self._deal = None
            if self._basket is not None and t - self._basket > BUY_CLICK_MS:
                self._break(self._basket, "buy")
                self._basket = None
        if pid in rrf.P_CRAFT_LIST:
            self._list_t = t
        elif pid == rrf.P_ITEM_DEL:
            self._item_del(t, d)
        elif pid in (rrf.P_PICKUP, rrf.P_ITEM_ADD):
            self._item_add(t, d)
        elif pid in rrf.INV_PACKETS:
            # a lista da bolsa de novo (a cada mapa carregado): os índices dela passam a valer
            self._inv, done = rrf.inv_list(self._inv, pid, d)
            if done is not None:
                self.bag = done
                self.bag_known = True
                self.version += 1
        elif pid == rrf.P_ITEM_THROW:
            if len(d) >= 6:
                index, qty = struct.unpack_from("<HH", d, 2)
                cell = self.bag.get(index - 2)
                if cell and qty > 0:
                    cell[1] -= qty
                    if cell[1] <= 0:
                        del self.bag[index - 2]
                    self.version += 1
        elif pid == rrf.P_MSG_SKILL:
            if len(d) >= 8:
                sk, msg = struct.unpack_from("<HI", d, 2)
                if msg == MSG_NO_MAT:
                    self.no_mat.append(t)
                elif msg == MSG_FULL:
                    self.no_room.append(t)
                elif msg == MSG_OK:
                    self.ok_msgs += 1
                elif msg == MSG_FAIL and self._pend:
                    self.fails.append((t, 0, sk, self._recipe()))
                    self._pend = []
                self.version += 1
        elif pid == rrf.P_CRAFT_RESULT:
            if len(d) >= 6:
                res = _u16(d, 2)
                item = struct.unpack_from("<I" if len(d) >= 8 else "<H", d, 4)[0]
                if res in (1, 3) and self._pend:
                    self.fails.append((t, item, self._use[1], self._recipe()))
                    self._pend = []
                    self.version += 1
        elif pid in (rrf.P_CART_OUT, rrf.P_STORE_OUT):
            if len(d) >= 8:
                self._outs.append([t, struct.unpack_from("<I", d, 4)[0],
                                   "cart" if pid == rrf.P_CART_OUT else "storage"])
                self.move_t.append(t)
        elif pid in rrf.SHOP_PACKETS:
            # a loja do NPC abriu: o menu de criação fechou, e o que entra na bolsa daqui em diante é compra (cada
            # criação tem o seu menu logo antes). Sem isto, com o menu de há pouco e um item que saiu da bolsa por
            # outro motivo, a compra dos ingredientes entrava como criação (o usuário, 2026-12-08: 340 Xarope
            # Amarelo "criados" com a ração que o mascote tinha acabado de comer, e o Xarope Branco de extra)
            self._list_t = None
            self._pend = []
            self._shop_t = t
            self.shop_t.append(t)
            if pid == P_DEAL:
                self._deal = t if self._active(t) else None
            if pid == rrf.P_SHOP_LIST:
                for item, price, disc in shop_list(d):
                    self.prices[item] = (price, disc)
        elif pid == P_PET_FEED:
            self._pet_feed(t, d)
        elif pid == rrf.P_LONGPARAM:
            if len(d) >= 8:
                typ, val = struct.unpack_from("<Hi", d, 2)
                if typ == ZENY and (not self.zeny or self.zeny[-1][1] != val):
                    self.zeny.append((t, val))
        elif pid == rrf.P_SKILL_LIST:
            self.skill_lv.update(skill_levels(d))
        elif pid == rrf.P_UI:
            if t > 0:
                self._ui(t, d)
        elif pid == rrf.P_CHAT_SELF:
            msg = d[4:].split(b"\0", 1)[0].split(b" : ", 1)[-1].strip() if len(d) > 4 else b""
            if msg.isdigit():         # a quantidade que a macro digitou caiu no chat
                self._break(t, "chat")
        elif pid == rrf.P_MOVE_SELF:  # a macro de compras não anda: o clique em Comprar caiu no chão
            if self.no_mat and 0 <= t - self.no_mat[-1] <= WALK_AFTER_NOMAT_MS:
                self._break(t, "walk")

    def _ui(self, t, d):
        """Um clique que o cliente gravou: espera a resposta do servidor (o tempo de resposta) e acompanha a compra no
        NPC (as quebras do loop)."""
        if len(d) < 10:
            return
        sub, code = _u16(d, 2), struct.unpack_from("<i", d, 6)[0]
        if sub == UI_BASKET:
            if code == UI_BUY:
                self._basket = t
        elif sub != UI_CLICKS:
            return
        elif code == UI_CRAFT:
            self._want = (t, (rrf.P_MSG_SKILL, rrf.P_CRAFT_RESULT))
        elif code == UI_DEAL:
            if len(d) >= 14 and struct.unpack_from("<i", d, 10)[0] == UI_DEAL_BUY:
                self._want = (t, (rrf.P_SHOP_LIST, 0x00C6))
            self._deal = None
        elif code == UI_BUY:
            self._want = (t, (0x00CA,))
            self._basket = None
        elif code == UI_QTY and self._basket is not None:
            self._basket = t

    def _active(self, t):
        """A produção rodando: a última criação há menos de LOOP_ACTIVE_MS."""
        return bool(self.crafts) and 0 <= t - self.crafts[-1][0] <= LOOP_ACTIVE_MS

    def _break(self, t, cause):
        """Um sinal de quebra do loop de compras: abre uma quebra nova ou soma à de agora (BREAK_MERGE_MS)."""
        if not self._active(t):
            return
        if self.breaks and t - self.breaks[-1][2] <= BREAK_MERGE_MS:
            self.breaks[-1][2] = max(self.breaks[-1][2], t)
            return
        self.breaks.append([t, cause, t])
        self.version += 1

    def _recipe(self):
        m = collections.Counter()
        for _t, i, q in self._pend:
            m[i] += q
        return tuple(sorted(m.items()))

    def _pet_feed(self, t, d):
        """O mascote comeu: a ração que saiu da bolsa não é material de criação (com o menu de criação aberto, ela
        entrava na receita da criação seguinte, ou fazia de "criação" o próximo item que entrasse na bolsa). O aviso
        vem junto do 0x07fa dela, depois ou antes."""
        if len(d) < 7 or not d[2]:
            return
        item = struct.unpack_from("<I", d, 3)[0]
        for k in range(len(self._pend) - 1, -1, -1):
            pt, pi, pq = self._pend[k]
            if t - pt > PET_FEED_MS:
                break
            if pq == 1 and pi in (item, 0):
                del self._pend[k]
                return
        self._pet_fed = (t, item)

    def _item_del(self, t, d):
        if len(d) < 8:
            return
        reason, index, qty = struct.unpack_from("<HHH", d, 2)
        slot = index - 2
        cell = self.bag.get(slot)
        item = cell[0] if cell else 0
        if cell:
            cell[1] -= qty
            if cell[1] <= 0:
                del self.bag[slot]
        if reason == REASON_SPENT:
            fed = self._pet_fed
            if fed is not None and qty == 1 and item in (fed[1], 0) and 0 <= t - fed[0] <= PET_FEED_MS:
                self._pet_fed = None          # a ração do mascote (o aviso da alimentação veio antes)
                return
            if self._pend and t - self._pend[-1][0] > MAT_MS:
                self._pend = []
            self._pend.append((t, item, qty))

    def _moved(self, t, qty):
        """'cart' ou 'storage' se uma saída recente de mesma quantidade explica esta entrada na bolsa."""
        self._outs[:] = [x for x in self._outs if t - x[0] <= MOVE_MS]
        for x in self._outs:
            if x[1] == qty:
                self._outs.remove(x)
                return x[2]
        return None

    def _item_add(self, t, d):
        if len(d) < 10:
            return
        slot, qty, item = struct.unpack_from("<HHI", d, 2)
        if qty <= 0 or (len(d) > 34 and d[34] != 0):
            return
        cell = self.bag.get(slot - 2)
        if cell and cell[0] == item:
            cell[1] += qty
        else:
            self.bag[slot - 2] = [item, qty]
        ut, usk, ulv = self._use
        sk = usk if ut is not None and t - ut <= LIST_MS else None
        origin = self._moved(t, qty)
        if origin:
            self.entries.append((t, item, qty, origin))
        elif (self._pend and self._list_t is not None and self._pend[0][0] - self._list_t <= LIST_MS
              and t - self._pend[-1][0] <= MAT_MS):
            if item in COOKING_JUNK:          # a Culinária Avançada falhou: sai gororoba no lugar do prato
                self.fails.append((t, item, sk or COOKING, self._recipe()))
            else:
                self.crafts.append([t, item, qty, sk, ulv if sk else 0, False, self._recipe()])
            self._pend = []
        elif item in COOKING_JUNK and self.fails and t - self.fails[-1][0] <= SAME_MS:
            pass                              # mais gororoba da mesma falha
        elif self.crafts and not self._pend and t - self.crafts[-1][0] <= SAME_MS:
            last = self.crafts[-1]
            if last[1] == item and not last[5]:
                last[2] += qty              # o mesmo produto em dois pacotes: a mesma criação
            else:
                self.crafts.append([t, item, qty, sk, ulv if sk else 0, True, ()])
        elif self._shop_t is not None and t - self._shop_t <= SHOP_MS:
            self.entries.append((t, item, qty, "shop"))
            p = self.prices.get(item)
            self.buys.append((t, item, qty, p[1] if p else None))
        else:
            self.entries.append((t, item, qty, "other"))
        self.version += 1

    def reset(self):
        """O Zerar: a contagem da produção recomeça daqui (o usuário, 2026-12-06: "O botão zerar no modo produção não
        funciona": o Zerar só apagava o dano). Somem as criações, as falhas, os avisos de material e de espaço, o que
        entrou na bolsa, as compras, os tempos de resposta, os picos e as quebras. Fica o que é estado do jogo e não
        contagem: a bolsa, os preços vistos nas lojas, os níveis das skills, o zeny e o que está no meio do caminho
        (o material já gasto de uma criação ainda sem produto, o clique ainda sem resposta)."""
        self.crafts, self.fails, self.no_mat, self.no_room = [], [], [], []
        self.ok_msgs = 0
        self.entries, self.buys, self.uses = [], [], []
        self.shop_t, self.move_t = [], []
        self.rtt, self.slow, self.breaks = [], [], []
        self._cache = {}
        self.__dict__.pop("_pcache", None)
        self.version += 1

    # ------------------------------------------------------------ consultas

    def bag_count(self, item):
        return sum(q for i, q in self.bag.values() if i == item)

    def active(self):
        return bool(self.crafts)

    def first_t(self):
        return self.crafts[0][0] if self.crafts else None


class FrameWatch:
    """O FPS do jogo pelo contador de quadros que o leitor do replay guarda a cada 250 ms (rrf.StreamReader.frames,
    (t, quadro)): o pior e o melhor segundo desde t0 (lo, hi), lidos só do que chegou desde a última vez (ao vivo a
    lista cresce), e o de agora (now)."""

    def __init__(self):
        self.src, self.t0, self.i, self.j, self.lo, self.hi = None, None, 0, 0, None, None

    def update(self, frames, t0):
        if frames is not self.src or t0 != self.t0:
            self.src, self.t0, self.lo, self.hi = frames, t0, None, None
            i = 0
            while i < len(frames) and frames[i][0] < t0:
                i += 1
            self.i = self.j = i
        i, j, n = self.i, self.j, len(frames)
        while i < n:
            ti, fi = frames[i]
            j = max(j, i + 1)
            while j < n and frames[j][0] - ti < 1000:
                j += 1
            if j >= n:
                break                 # o segundo que começa em i ainda não fechou
            tj, fj = frames[j]
            if fj >= fi and tj > ti:
                v = (fj - fi) * 1000.0 / (tj - ti)
                self.lo = v if self.lo is None else min(self.lo, v)
                self.hi = v if self.hi is None else max(self.hi, v)
            i += 1
        self.i, self.j = i, j

    @staticmethod
    def now(frames):
        """O FPS dos últimos FPS_NOW_MS (None sem pontos bastantes)."""
        if len(frames) < 2:
            return None
        tl, fl = frames[-1]
        k = len(frames) - 2
        while k > 0 and tl - frames[k][0] < FPS_NOW_MS:
            k -= 1
        tk, fk = frames[k]
        return (fl - fk) * 1000.0 / (tl - tk) if tl > tk and fl >= fk else None


def perf_summary(tr, frames, stalls, fw):
    """As linhas de desempenho do modo produção, desde a primeira criação: dict(fps (agora), fps_min, fps_max (o
    pior e o melhor segundo), freezes (travadas de FREEZE_MS ou mais), worst (a maior, ms), freeze_t (fim da última),
    spikes (respostas de LAG_SPIKE_MS ou mais fora das travadas), spike_t, typical (a mediana das últimas respostas,
    ms), breaks (quebras do loop), brk ([t, causa, t do último sinal] da última)) ou None antes da primeira criação.
    `frames`/`stalls`: do leitor do replay (None sem ele); `fw`: a FrameWatch de quem desenha."""
    t0 = tr.first_t()
    if t0 is None:
        return None
    out = dict(fps=None, fps_min=None, fps_max=None, freezes=0, worst=0, freeze_t=None, spikes=0, spike_t=None,
               typical=None, breaks=len(tr.breaks), brk=tr.breaks[-1] if tr.breaks else None)
    if frames:
        fw.update(frames, t0)
        out["fps"], out["fps_min"], out["fps_max"] = fw.now(frames), fw.lo, fw.hi
    st = [(a, b) for a, b in stalls or () if b >= t0]
    for a, b in st:
        if b - a >= FREEZE_MS and a >= t0:
            out["freezes"] += 1
            out["worst"] = max(out["worst"], b - a)
            out["freeze_t"] = b
    for t, ms in tr.slow:
        if t >= t0 and not any(a < t + ms and b > t for a, b in st):
            out["spikes"] += 1
            out["spike_t"] = t + ms
    last = [ms for _t, ms in tr.rtt[-LAG_TYPICAL_N:]]
    if last:
        out["typical"] = statistics.median(last)
    return out


def ago_text(ms):
    """Há quanto tempo, curto: "40 s", "3 min", "2 h"."""
    s = max(0, int(ms // 1000))
    return "%d s" % s if s < 60 else "%d min" % (s // 60) if s < 3600 else "%d h" % (s // 3600)


def shop_list(d):
    """0x0b77 (lista de compra do NPC): [(item, preço, preço com desconto)], registros de 19 bytes: item u32, preço
    u32, com desconto u32, tipo u8, visual u16, posição u32 (conferido no Potando: Xarope Vermelho 800 -> 608 com
    24% de desconto)."""
    out = []
    try:
        end = min(_u16(d, 2), len(d))
        for p in range(4, end - 18, 19):
            item, price, disc = struct.unpack_from("<III", d, p)
            if 0 < item < 10000000 and 0 <= disc <= price < 2 ** 31:
                out.append((item, price, disc))
    except struct.error:
        pass
    return out


def skill_levels(d):
    """0x010f (ZC_SKILLINFO_LIST, registros de 37 bytes): {skill: nível}."""
    out = {}
    try:
        end = min(_u16(d, 2), len(d))
        for p in range(4, end - 36, 37):
            out[_u16(d, p)] = _u16(d, p + 6)
    except struct.error:
        pass
    return out


def bag_at_start(header, buf):
    """{slot: (item, quantidade)} da bolsa no começo da gravação."""
    out = {}
    for cid, d in header.container_chunks(buf, rrf.CT_ITEMS):
        if rrf.ITEM_CHUNKS.get(cid) != "bag":
            continue
        size = rrf._record_size(d)
        for base in range(0, len(d) - size + 1, size) if size else ():
            try:
                pos, item, qty = rrf._read_item(d, base, size)[:3]
            except struct.error:
                continue
            if item > 0 and qty > 0 and pos >= 2:
                out.setdefault(pos - 2, (item, qty))
    return out


# ------------------------------------------------------------ Bancada de Poções (fórmulas da browiki)

FAR_MAX = (7, 8, 8, 9, 9, 10, 10, 11, 11, 12)


def far_factor(lv):
    return 620 - 20 * lv


def bio_max(lv):
    return 10 + lv


def bio_factor(lv):
    return 700 - 100 * lv


# receitas: (produto, skill, taxa, ((material, qtd), ...)), com a taxa ("item rate") da browiki; a Culinária Avançada
# tem 15 em todos os pratos (iRO wiki; o usuário, 2026-11-26) e a Preparar Poção não tem taxa (o bônus de cada poção
# fica em PHARMACY_BONUS). Ids pelos nomes do jogo (itens_do_jogo.json). O consumível de cada uso fica em PER_USE.
BEAKER, MIX_BOWL, MELANGE_POT = 1000275, 7134, 6248
COOKING_RATE = 15
RECIPES = [
    # Farmacologia Avançada
    (1100003, S_PHARMACY, 80, ((713, 10), (1093, 5), (11621, 15))),              # Elixir Vermelho
    (1100004, S_PHARMACY, 160, ((713, 10), (1093, 5), (11624, 15))),             # Elixir Azul
    (1100005, S_PHARMACY, 160, ((713, 10), (1093, 5), (11623, 10), (11622, 10))),  # Elixir Dourado
    (100231, S_PHARMACY, 160, ((1092, 10), (607, 10), (969, 5))),                # Poção X
    (100232, S_PHARMACY, 120, ((1092, 10), (507, 45), (608, 5))),                # Energético Físico
    (100233, S_PHARMACY, 120, ((1092, 10), (510, 15), (608, 5))),                # Energético Mágico
    (12428, S_PHARMACY, 10, ((1092, 10), (504, 20), (509, 10), (970, 1))),       # Poção Branca Especial
    (12436, S_PHARMACY, 20, ((1092, 10), (514, 10), (518, 10), (510, 10))),      # Poção Vitata 500
    (12437, S_PHARMACY, 30, ((1092, 10), (7455, 5), (656, 5), (645, 5))),        # Suco Celular Enriquecido
    (12475, S_PHARMACY, 40, ((1092, 10), (610, 1), (511, 20), (522, 1), (525, 5))),  # Poção de Recuperação
    (6210, S_PHARMACY, 30, ((576, 10),)),                                        # Semente de Planta Selvagem
    (6211, S_PHARMACY, 30, ((1033, 10),)),                                       # Semente de Planta Sanguessuga
    (6212, S_PHARMACY, 15, ((921, 10), (7033, 5), (6244, 2))),                   # Esporo de Cogumelo Explosivo
    (12422, S_PHARMACY, 10, ((713, 10), (509, 10), (7455, 1), (528, 5))),        # Poção Pequena de HP
    (12423, S_PHARMACY, 20, ((713, 10), (509, 10), (508, 10), (7455, 1))),       # Poção Média de HP
    (12424, S_PHARMACY, 40, ((713, 10), (509, 15), (522, 3), (523, 1), (7455, 1))),  # Poção Grande de HP
    (12425, S_PHARMACY, 10, ((713, 10), (568, 10), (514, 10), (7453, 1))),       # Poção Pequena de SP
    (12426, S_PHARMACY, 15, ((713, 10), (518, 10), (510, 10), (7453, 1))),       # Poção Média de SP
    (12427, S_PHARMACY, 20, ((713, 10), (526, 10), (510, 15), (7453, 1))),       # Poção Grande de SP
    # Manipular Poção (+ 1 Béquer por uso)
    (1000280, BIONIC, 50, ((7139, 10), (713, 5))),                               # Ampola de Revestimento
    (1000281, BIONIC, 50, ((7137, 10), (6217, 5), (6210, 2), (6211, 2))),        # Frasco de Terrário
    (1000276, BIONIC, 30, ((7135, 1), (7136, 1), (6360, 2))),                    # Ácido Inflamável
    (1000277, BIONIC, 30, ((7135, 1), (7136, 1), (6363, 2))),                    # Ácido Sólido
    (1000278, BIONIC, 30, ((7135, 1), (7136, 1), (6362, 2))),                    # Ácido Gasoso
    (1000279, BIONIC, 30, ((7135, 1), (7136, 1), (6361, 2))),                    # Ácido Álgido
    (100516, BIONIC, 100, ((713, 10), (523, 5), (509, 3), (511, 3))),            # Limpador de Olhos
    (100517, BIONIC, 100, ((713, 10), (523, 5), (510, 2), (511, 3))),            # Limpador de Ouvido
    (100518, BIONIC, 100, ((713, 10), (523, 5), (607, 2), (526, 3))),            # Biotônico
    (100519, BIONIC, 100, ((713, 10), (523, 5), (991, 5), (998, 3))),            # Extintor
    (100520, BIONIC, 100, ((713, 10), (523, 5), (705, 10), (511, 3))),           # Banho de Ervas
    (100521, BIONIC, 100, ((713, 10), (523, 5), (678, 2), (511, 10))),           # Frasco de Antídoto
    (100522, BIONIC, 100, ((713, 10), (7182, 3), (608, 5), (526, 3))),           # Brigadeiro
    (100523, BIONIC, 100, ((713, 10), (523, 10), (526, 3))),                     # Óleo Sagrado
    # Preparar Poção (+ 1 Vasilha de Mistura por uso)
    (501, PHARMACY, 0, ((1093, 1), (507, 1))),                                   # Poção Vermelha
    (503, PHARMACY, 0, ((1093, 1), (508, 1))),                                   # Poção Amarela
    (504, PHARMACY, 0, ((1093, 1), (509, 1))),                                   # Poção Branca
    (505, PHARMACY, 0, ((1093, 1), (510, 1), (911, 1))),                         # Poção Azul
    (545, PHARMACY, 0, ((1092, 1), (501, 1), (952, 1))),                         # Poção Vermelha Compacta
    (546, PHARMACY, 0, ((1092, 1), (503, 1), (1017, 1))),                        # Poção Amarela Compacta
    (547, PHARMACY, 0, ((1092, 1), (504, 1), (1061, 1))),                        # Poção Branca Compacta
    (605, PHARMACY, 0, ((713, 1), (970, 1), (708, 1))),                          # Analgésico
    (606, PHARMACY, 0, ((713, 1), (518, 1), (704, 1))),                          # Aloe Vera
    (970, PHARMACY, 0, ((1092, 1), (713, 1), (905, 5), (7033, 5))),              # Álcool
    (7135, PHARMACY, 0, ((713, 1), (1059, 1), (970, 1))),                        # Frasco de Fogo Grego
    (7136, PHARMACY, 0, ((713, 1), (929, 1))),                                   # Frasco de Ácido
    (7137, PHARMACY, 0, ((713, 1), (1032, 2))),                                  # Frasco de Planta
    (7138, PHARMACY, 0, ((713, 1), (1050, 1), (1051, 1))),                       # Frasco de Esfera Marinha
    (7139, PHARMACY, 0, ((713, 1), (950, 1), (1044, 1), (970, 1))),              # Frasco de Revestimento
    (7142, PHARMACY, 0, ((7141, 1), (7140, 1), (7143, 1))),                      # Embrião
    (100371, PHARMACY, 0, ((508, 1), (7140, 1), (713, 1))),                      # Suplemento Alimentar
    (12118, PHARMACY, 0, ((1093, 1), (716, 1), (1012, 2))),                      # Poção Antifogo
    (12119, PHARMACY, 0, ((1093, 1), (717, 1), (950, 3))),                       # Poção Antiágua
    (12120, PHARMACY, 0, ((1093, 1), (715, 1), (7126, 2))),                      # Poção Antiterra
    (12121, PHARMACY, 0, ((1093, 1), (717, 1), (1057, 3))),                      # Poção Antivento
    # Culinária Avançada (iRO wiki: a Vasilha Melange vem em cada receita; no nível 2 são 10 conjuntos)
    (12429, COOKING, COOKING_RATE, ((6248, 1), (6249, 1), (6250, 1), (6251, 1))),  # Churrasco de Selvagem
    (12430, COOKING, COOKING_RATE, ((6248, 1), (6252, 3), (6253, 2))),           # Coquetel Uivante
    (12431, COOKING, COOKING_RATE, ((6248, 1), (6254, 2), (6255, 1))),           # Carne ao Vinho
    (12432, COOKING, COOKING_RATE, ((6248, 1), (6256, 3), (6257, 2), (6258, 1))),  # Chá Gelado de Siroma
    (12433, COOKING, COOKING_RATE, ((6248, 1), (6259, 3), (507, 3), (509, 3), (510, 3), (6255, 1))),  # Cozido de Drosera
    (12434, COOKING, COOKING_RATE, ((6248, 1), (6260, 2), (6261, 1), (6262, 1))),  # Macarrão com Petite
]
RECIPE_OF = {r[0]: r for r in RECIPES}
PER_USE = {BIONIC: (BEAKER, 1), PHARMACY: (MIX_BOWL, 1)}     # gasto a cada uso, além da receita
# a culinária que falha deixa um destes no lugar do prato (iRO wiki): conta como falha, não como criação
COOKING_JUNK = {12435, 13265, 13266, 13267, 13268}
# preço de NPC padrão (a Bancada de Poções): o replay troca pelo preço da lista do NPC quando houve compra
NPC_PRICES = {1092: 2, 713: 400, 1093: 7, 11624: 7000, 11623: 1500, 11622: 1200, 11621: 800, 969: 200000,
              BEAKER: 1000}
# os da Divine Pride (2026-11-27; o usuário: "Tem vários itens na bancada que tem preço de npc. Dê uma pesquisada no
# divine pride"): só os das lojas de sempre, que bateram com o LATAM onde dava para comparar (Garrafa Vazia 400, Tubo de
# Ensaio 2, Garrafa de Poção 7): o Comerciante de Ferramentas, a loja de materiais da guilda dos alquimistas de Al De
# Baran, os ajudantes de cozinheiro, a frutaria de Hugel, o vendedor de frutas tropicais de Comodo, o açougueiro e o
# colecionador de itens de Morroc. Os que lá só aparecem nas lojas coreanas do paramk ficaram de fora (o Ouro custa
# 1.000.000 lá e 200.000 no LATAM); as plantas das tribos dos orcs e dos goblins dependem do nível de reputação
NPC_PRICES.update({501: 10, 503: 180, 504: 1200, 522: 8500, 528: 60, 610: 12000, 645: 1200, 656: 2200, 717: 450,
                   911: 120, 6248: 750, 6250: 375, 6251: 375, 6255: 625, 6258: 1000, 6261: 625, 6262: 500, 6360: 100,
                   6361: 100, 6362: 100, 6363: 100, 7140: 60000, 7141: 20000, 7143: 5000, 7453: 525, 7455: 525,
                   MIX_BOWL: 250})
# conferidos no LATAM pelo passeio do usuário pelos mercadores (replay 0193, 2026-11-27: 15 lojas em Payon e na sede
# do Grupo Éden): todos os acima batem, menos a Gema Azul (450 no LATAM, 1.500 na Divine Pride) e a Vasilha de
# Mistura (250, que lá não tinha loja); Scell, Fruta de Comodo e os Fragmentos ficaram sem conferir


def recipe_mats(recipe, skill, lv=None):
    """Os materiais de uma criação, com o consumível de cada uso; a Culinária Avançada no nível 2 gasta 10 conjuntos."""
    mats = list(recipe)
    if skill == COOKING and (lv or 2) >= 2:
        mats = [(m, q * 10) for m, q in mats]
    extra = PER_USE.get(skill)
    if extra and not any(m == extra[0] for m, _q in mats):
        mats.append(extra)
    return mats
NO_DISCOUNT = {969}                   # o Ouro custa sempre 200.000z
# Preparar Poção: o termo aleatório de cada poção (rAthena; em centésimos de %): (menor, maior)
PHARMACY_BONUS = {501: (2010, 3000), 503: (2010, 3000), 504: (2010, 3000), 970: (1010, 2000),
                  7135: (10, 1000), 7136: (10, 1000), 7137: (10, 1000), 7138: (10, 1000),
                  546: (-500, -10), 547: (-1000, -10), 7139: (-1000, -10)}
# "E se eu usar...": consumíveis, procs e buffs da Bancada de Poções (somam aos atributos). Um nome que é número é o
# item do jogo. O proc tem o atributo e o valor escolhidos na Bancada (o usuário, teste40: "permita um proc de int ou
# sor que vai de 100 a 225"); o {"luk": 200} é o padrão
WHATIF = [("proc", "Proc", {"luk": 200}),
          ("palito_int", 14619, {"int": 15}), ("palito_dex", 14620, {"dex": 15}), ("palito_luk", 14621, {"luk": 15}),
          ("bolinho", "Bolinho Divino", {"int": 10, "dex": 10, "luk": 10}),
          ("petite", "Macarrão com Petite", {"luk": 20}), ("coquetel", "Coquetel Uivante", {"int": 20}),
          ("siroma", "Chá Gelado de Siroma", {"dex": 20}), ("clementia", "Clementia", {"int": 15, "dex": 15}),
          ("estimulante", "Estimulante", {"crt": 5}), ("benedictum", "Benedictum", {"crt": 10}),
          ("gloria", "Glória", {"luk": 30}),
          # o homúnculo Vanilmirth com a Mudança de Planos: +5% de chance, só no Preparar Poção ("pp": pontos de %
          # somados à chance dele; o usuário, teste42: "Ele da +5% de chance flat. Só para o criar poção", "A skill se
          # chama mudança de planos e só afeta o preparar poção, skill do alquimista. Não tem qualquer efeito nas
          # demais"; no rAthena, 1% por nível, 5 no máximo)
          ("vanil", "Homúnculo Vanilmirth", {"pp": 5})]
HVAN_INSTRUCT = 8015                  # Mudança de Planos, a skill do Vanilmirth (o nome vem do jogo)
# os Palitos de INT, DES e SOR e o Bolinho Divino são consumíveis de bônus de atributo: só um bônus por atributo, e vale
# o primeiro usado (as descrições do jogo: "A INT não acumula com consumíveis de bônus de INT"; o usuário, teste40:
# "Palito + bolinho + comida20 = +35; Bolinho + palito + comida = +30", "É só um bonus por atributo e a comida soma por
# fora, sim, mas se usar o bolinho primeiro perde-se a chance de ganhar +5 do palito"). A ordem em que se marca na
# Bancada é a ordem de uso
STAT_SLOT = ("palito_int", "palito_dex", "palito_luk", "bolinho")
PROC_STATS = ("luk", "int")
PROC_MIN, PROC_MAX = 100, 225


def clamp(v, a, b):
    try:
        v = int(v)
    except (TypeError, ValueError):
        v = a
    return max(a, min(b, v))


def yield_dist(skill, taxa, st):
    """{rendimento: chance} de uma criação (Farmacologia Avançada ou Manipular Poção), com os números aleatórios
    uniformes e inclusivos. st: int, dex, luk, crt, base, job, research, fcp, lv (o nível da skill)."""
    dist = collections.Counter()
    if skill == S_PHARMACY:
        lv = clamp(st.get("lv"), 1, 10)
        mx, b = FAR_MAX[lv - 1], taxa + far_factor(lv)
        base = (st["int"] + st["dex"] // 2 + st["luk"] + st["job"] + (st["base"] - 100) + st["research"] * 5)
        fcp = clamp(st.get("fcp"), 0, 5)
        r2 = range(4, 11) if fcp else (0,)
        for r1 in range(30, 151):
            for x in r2:
                d = base + r1 + fcp * x - b
                y = mx if d >= 400 else mx - 3 if d >= 300 else mx - 4 if d >= 100 else mx - 5 if d >= 1 else mx - 6
                dist[max(y, 1)] += 1
    elif skill == BIONIC:
        lv = clamp(st.get("lv"), 1, 5)
        mx, b = bio_max(lv), taxa + bio_factor(lv)
        base = st["int"] // 3 + st["crt"] + st["luk"] // 3 + st["base"] // 5 + (st["base"] - 100) + st["research"] * 5
        for r in range(50, 201):
            # o 15 sai com a Fórmula A 550 ou mais acima da B; quem não acerta fica com 12, sempre (o usuário, teste40:
            # "Se ele não acerta a chance de 15 ela cai pra 12 com 100% de acerto. A chance é de acerto não de vir 12
            # ou 15"; a browiki tinha faixas de 10, 9 e 8 abaixo de 450, que o jogo não dá)
            dist[mx if base + r - b >= 550 else mx - 3] += 1
    n = float(sum(dist.values()) or 1)          # contagens inteiras: 100% sai exato
    return {y: k / n for y, k in dist.items()}


def cooking_dist(st):
    """Culinária Avançada: {pratos: chance}, 0 = falha. Criação = classe/4 + DES/3 + SOR/2; Dificuldade = 30~150 + 15
    (a taxa de todos os pratos). Pela browiki e pela iRO wiki: 30 ou mais acima, 10 a 12 pratos; 10 acima, 10; igual,
    8; abaixo, 5; 50 ou mais abaixo, falha (as faixas que as páginas não citam ficam com a de cima). O usuário
    (2026-11-26): o nível 1 faz um prato por vez, sem os dois extras; o nível 2 faz 10 pratos, com chance de bônus,
    e gasta 10 Vasilhas Melange (são 10 pratos)."""
    lv = clamp(st.get("lv"), 1, 2)
    create = st["job"] // 4 + st["dex"] // 3 + st["luk"] // 2
    dist = collections.Counter()
    for r in range(30, 151):
        d = create - (r + COOKING_RATE)
        if d >= 30:
            for q in (10, 11, 12):
                dist[q] += 1
        elif d >= 10:
            dist[10] += 3
        elif d >= 0:
            dist[8] += 3
        elif d > -50:
            dist[5] += 3
        else:
            dist[0] += 3
    if lv < 2:
        ok = sum(k for q, k in dist.items() if q)
        dist = collections.Counter({1: ok, 0: dist.get(0, 0)})
    n = float(sum(dist.values()) or 1)
    return {q: k / n for q, k in dist.items() if k}


def max_yield(skill, lv):
    if skill == S_PHARMACY:
        return FAR_MAX[clamp(lv, 1, 10) - 1]
    if skill == BIONIC:
        return bio_max(clamp(lv, 1, 5))
    if skill == COOKING:
        return 12 if clamp(lv, 1, 2) >= 2 else 1
    return None


def formula(item, skill, st):
    """O que a fórmula espera de uma criação: dict(expected (por uso), best (chance do melhor resultado), best_label
    ("12", "10 a 12" ou "sucesso"), fail (chance de falhar)) ou None quando não há fórmula para o item."""
    rec = RECIPE_OF.get(item)
    if skill in (S_PHARMACY, BIONIC) and rec is not None:
        dist = yield_dist(skill, rec[2], st)
        mx = max_yield(skill, st["lv"])
        # a chance do que não é falha, acumulada (Manipular: 12 ou 15 valem). O usuário, teste40: "Se a chance de 15
        # for 1% a chance de 12 é 100% e não 99%"
        okm = ok_min(skill, st["lv"]) or mx
        return dict(expected=expected(dist), best=dist.get(mx, 0.0), best_label="%d" % mx, fail=0.0, dist=dist,
                    ok=sum(p for y, p in dist.items() if y >= okm), ok_label="%d" % okm)
    if skill == COOKING:
        dist = cooking_dist(st)
        if clamp(st.get("lv"), 1, 2) >= 2:            # 10 pratos; a chance que importa é a do bônus (11 ou 12)
            best = sum(p for q, p in dist.items() if q > 10)
            return dict(expected=expected(dist), best=best, best_label="bônus", fail=dist.get(0, 0.0), dist=dist)
        return dict(expected=expected(dist), best=dist.get(1, 0.0), best_label="sucesso", fail=dist.get(0, 0.0),
                    dist=dist)
    if skill == PHARMACY:
        lo, avg, hi = pharmacy_chance(item, st)
        return dict(expected=avg / 100.0, best=avg / 100.0, best_label="sucesso", fail=1 - avg / 100.0,
                    lo=lo / 100.0, hi=hi / 100.0, dist=None)
    return None


def need_points(skill, taxa, st):
    """Quantos pontos faltam na Fórmula A para o máximo sair sempre (<= 0: já sai sempre)."""
    if skill == S_PHARMACY:
        lv = clamp(st.get("lv"), 1, 10)
        base = st["int"] + st["dex"] // 2 + st["luk"] + st["job"] + (st["base"] - 100) + st["research"] * 5
        fcp = clamp(st.get("fcp"), 0, 5)
        return taxa + far_factor(lv) + 400 - (base + 30 + fcp * (4 if fcp else 0))
    if skill == BIONIC:
        lv = clamp(st.get("lv"), 1, 5)
        base = st["int"] // 3 + st["crt"] + st["luk"] // 3 + st["base"] // 5 + (st["base"] - 100) + st["research"] * 5
        return taxa + bio_factor(lv) + 550 - (base + 50)
    return None


def pharmacy_chance(item, st):
    """Preparar Poção: (menor, média, maior) chance de sucesso em %, pela conta do rAthena (a browiki dá os mesmos
    pesos: 3% por nível da skill, 0,2% por nível de classe, 0,1% por DES e por SOR, 0,05% por INT)."""
    base = (st["research"] * 50 + clamp(st.get("lv"), 1, 10) * 300 + st["job"] * 20 + (st["int"] // 2) * 10
            + st["dex"] * 10 + st["luk"] * 10 + st.get("pp", 0) * 100)     # pp: o Vanilmirth, +5% flat
    lo, hi = PHARMACY_BONUS.get(item, (0, 0))
    step = 10 if hi != lo else 1
    vals = [min(10000, max(0, base + r)) / 100.0 for r in range(lo, hi + 1, step)] or [min(10000, max(0, base)) / 100.0]
    return min(vals), sum(vals) / len(vals), max(vals)


def expected(dist):
    return sum(y * p for y, p in dist.items())


# ------------------------------------------------------------ atributos e níveis do replay

STATS = ("int", "dex", "luk", "crt")


def stats_at(c, t):
    """Atributos totais (base + bônus) de quem grava no instante t, como o jogo mostra na janela de atributos."""
    out = {}
    start = getattr(c.session, "bonus0", None) or {}
    for k in STATS:
        base = c.stat_at(k, t)
        log = c.stat_bonus.get(k) or []
        i = bisect.bisect_right(log, (t, float("inf"))) - 1
        bonus = log[i][1] if i >= 0 else start.get(k, 0)    # antes do primeiro 0x0141: o bônus do começo
        out[k] = (base or 0) + (bonus or 0)
    return out


def replay_levels(c):
    """Os níveis que o replay traz: {base, job, research, fcp, lv: {skill: nível}}; None no que ele não diz."""
    s = c.session
    ups = getattr(c, "level_ups", None) or []
    tr = c.prod
    return dict(base=(ups[-1][1] if ups else None) or s.base_level or None, job=getattr(s, "job_level", None),
                research=tr.skill_lv.get(RESEARCH), fcp=tr.skill_lv.get(FCP),
                lv={k: tr.skill_lv.get(k) for k in CRAFT_SKILLS})


def discount_seen(tr):
    """O desconto (%) que as listas de compra dos NPCs mostraram, ou None."""
    pcts = collections.Counter()
    for item, (price, disc) in tr.prices.items():
        if price >= 100 and item not in NO_DISCOUNT:
            pcts[int(round(100.0 * (price - disc) / price))] += 1
    return pcts.most_common(1)[0][0] if pcts else None


NEW_RUN_MS = 5 * 60000                # criação de novo depois de 5 min sem nenhuma: outra leva de produção


def ask(c, why):
    """A pergunta da sessão de produção deve aparecer agora nesta gravação? `why`: o motivo de trigger (ou de
    trigger_replay). O que já foi perguntado fica na própria gravação (c.prod_q: o motivo da última pergunta, ou
    "craft" depois de entrar no modo produção). Pergunta de novo: na primeira criação depois de uma pergunta feita só
    pelo Controle de Marionete (quem disse "Agora não" antes de começar a criar não ficava sem a pergunta na hora
    de criar), e numa leva nova, a primeira criação depois de NEW_RUN_MS sem nenhuma (a sessão da captura de rede
    dura o tempo todo em que o personagem está no jogo: uma resposta dada horas antes valia para sempre). Antes a
    memória era o id() da gravação num conjunto do widget."""
    if not why:
        return False
    tr = c.prod
    k = len(tr.crafts)
    seen = getattr(c, "prod_seen", None)              # (criações já vistas, a hora da última delas)
    if seen is not None and k < seen[0]:
        seen = (0, seen[1])                           # o Zerar apagou a lista
    new_run = (seen is not None and seen[1] is not None and k > seen[0]
               and tr.crafts[seen[0]][0] - seen[1] >= NEW_RUN_MS)
    c.prod_seen = (k, tr.crafts[-1][0] if k else (seen[1] if seen is not None else None))
    q = getattr(c, "prod_q", None)
    return q is None or (why == "craft" and (q == "marionette" or new_run))


def resumed(card, c, fresh_ms, now):
    """Com o resumo de outra gravação na tela (`card`, o dicionário dele; "since": quando apareceu): a pessoa voltou a
    criar itens nesta (`c`)? Na gravação que começou depois do resumo (a pessoa parou e voltou a gravar), qualquer
    criação. Na que já vinha sendo gravada (outro jogo aberto), só as criações de depois que o widget chegou nela, e
    nenhuma se ela estava em plena produção (uma criação nos últimos `fresh_ms`): é outro jogo produzindo, e as
    criações dele não tiram o resumo que a pessoa pediu para ver. `now`: a hora do relógio."""
    k = len(c.prod.crafts)
    base = card.get("craft0")
    if base is None or base[0] is not c:
        if now - c.now / 1000.0 >= card.get("since", now) - 5.0:
            base = (c, 0, False)
        else:
            base = (c, k, bool(k) and c.now - c.prod.crafts[-1][0] <= fresh_ms)
        card["craft0"] = base
    elif k < base[1]:
        base = card["craft0"] = (c, k, base[2])       # o Zerar
    return not base[2] and k > base[1]


def trigger(c, fresh_ms):
    """Por que perguntar agora pela sessão de produção: "craft" (uma criação nos últimos `fresh_ms` da gravação),
    "marionette" (o Controle de Marionete está em quem grava, de uma classe de alquimia) ou None."""
    tr = c.prod
    if tr.crafts and c.now - tr.crafts[-1][0] <= fresh_ms:
        return "craft"
    if c.session.job in ALCHEMY_JOBS and (c.me, MARIONETTE_EFST) in c.status_on:
        return "marionette"
    return None


# ------------------------------------------------------------ resumo da sessão

def short_names(names):
    """Nomes sem as palavras do começo que todos têm ("Elixir Dourado", "Elixir Azul" -> "Dourado", "Azul") e essas
    palavras ("Elixir")."""
    if len(names) < 2:
        return list(names), ""
    ws = [n.split() for n in names]
    k = 0
    while all(len(w) > k + 1 for w in ws) and len({w[k] for w in ws}) == 1:
        k += 1
    return [" ".join(w[k:]) for w in ws], " ".join(ws[0][:k])


def plural_pt(w):
    lw = w.lower()
    if lw.endswith("ão"):
        return w[:-2] + "ões"
    if lw.endswith(("al", "el", "ol", "ul")):
        return w[:-1] + "is"
    if lw.endswith("m"):
        return w[:-1] + "ns"
    if lw.endswith(("r", "z")):
        return w + "es"
    if lw.endswith("s"):
        return w
    return w + "s"


def rate_line(short, avg_txt, minutes):
    """"1.435 Dourados por minuto em produção · 31 min" (o exemplo do usuário); em inglês e espanhol, e com nomes de
    mais de uma palavra, "Nome: N por minuto em produção · M min"."""
    if i18n.LANG == "pt" and len(short.split()) == 1:
        return "%s %s por minuto em produção · %d min" % (avg_txt, plural_pt(short), minutes)
    return _("%s: %s por minuto em produção · %d min") % (short, avg_txt, minutes)


# cores pelo nome do item (as da dataviz, que a skill replay-producao validou): (claro, escuro)
COLORS = {"azul": ("#2a78d6", "#3987e5"), "laranja": ("#eb6834", "#d95926"), "agua": ("#1baf7a", "#199e70"),
          "amarelo": ("#eda100", "#c98500"), "magenta": ("#e87ba4", "#d55181"), "verde": ("#008300", "#0ca30c"),
          "violeta": ("#6250d6", "#9085e9"), "vermelho": ("#e34948", "#cf4a4a")}
COLOR_ORDER = ["azul", "laranja", "agua", "amarelo", "magenta", "verde", "violeta", "vermelho"]
HINTS = [("azul", ("azu",), ("blue",)), ("vermelho", ("vermelh", "rubi"), ("red", "rojo", "roja")),
         ("amarelo", ("dourad", "amarel", "amarill", "dorad"), ("ouro", "oro", "gold", "golden", "yellow")),
         ("verde", ("verde",), ("green",)), ("violeta", ("roxo", "roxa", "violet", "púrpur", "purpur", "lilá"),
                                             ("purple",)),
         ("laranja", ("laranj", "naranj"), ("orange",)), ("magenta", ("rosa",), ("pink",))]


def _hue(name):
    words = re.findall(r"\w+", (name or "").lower())
    for hue, prefixes, whole in HINTS:
        if any(w.startswith(p) for w in words for p in prefixes) or any(w in whole for w in words):
            return hue
    return None


def pick_colors(items, dark):
    """{item: cor} pelo nome (azul, dourado, vermelho...), o resto na ordem da paleta."""
    used, out = set(), {}
    for it in items:
        h = _hue(it["name"])
        if h and h not in used:
            out[it["id"]] = h
            used.add(h)
    free = [h for h in COLOR_ORDER if h not in used]
    for it in items:
        if it["id"] not in out:
            out[it["id"]] = free.pop(0) if free else "azul"
    return {i: COLORS[h][1 if dark else 0] for i, h in out.items()}


def _overlap(spans, a, b):
    return sum(max(0, min(e, b) - max(s, a)) for s, e in spans)


def time_split(tr, c, t_end=None, item=None):
    """Onde foi o tempo da primeira criação até a última (ou até agora, ao vivo): {criando, comprando (loja ou
    sentado: a macro senta para comprar no NPC), carrinho (carrinho ou armazém), parado}, em ms, e as paradas."""
    times = [x[0] for x in tr.crafts if not x[5] and (item is None or x[1] == item)]
    if not times:
        return None
    end = max(times[-1], t_end or 0)
    sit = sorted((st, e) for _a, ef, st, e in c.statuses(c.me) if ef == SIT_EFST)
    shop, move = tr.shop_t, tr.move_t
    out = collections.Counter()
    stops = collections.Counter()
    seq = times + ([end] if end - times[-1] > STOP_MS else [])
    for a, b in zip(seq, seq[1:]):
        d = b - a
        if d <= STOP_MS:
            out["craft"] += d
            continue
        i = bisect.bisect_left(shop, a)
        j = bisect.bisect_left(move, a)
        if _overlap(sit, a, b) > 0.5 * d or (i < len(shop) and shop[i] <= b):
            k = "buy"
        elif j < len(move) and move[j] <= b:
            k = "cart"
        else:
            k = "stop"
        out[k] += d
        stops[k] += 1
    total = end - times[0]
    return dict(total=total, parts={k: out[k] for k in ("craft", "buy", "cart", "stop")}, stops=dict(stops))


def summarize(c, t_end=None, dark=False):
    """O resumo da sessão de produção (o quadro aprovado): itens com as séries por minuto, produtividade em produção,
    receitas, material e de onde veio, falhas, ritmo e onde foi o tempo. None sem criação."""
    tr = c.prod
    if not tr.crafts:
        return None
    t_end = max(t_end if t_end is not None else c.now, tr.crafts[-1][0])
    key = (tr.version, t_end // 1000, dark)
    if tr._cache.get("key") == key:
        return tr._cache["val"]
    import meter
    n_min = int(t_end // 60000) + 1
    by_item = collections.OrderedDict()
    for x in tr.crafts:
        by_item.setdefault(x[1], []).append(x)
    names = {i: meter.item_name(i) for i in by_item}
    shorts, common = short_names([names[i] for i in by_item])
    items = []
    for (i, cs), short in zip(by_item.items(), shorts):
        u, n = [0] * n_min, [0] * n_min
        for x in cs:
            k = min(n_min - 1, int(x[0] // 60000))
            u[k] += x[2]
            n[k] += 0 if x[5] else 1
        on = [k for k in range(n_min) if u[k]]
        base = [x for x in cs if not x[5]]
        recipes = collections.Counter(x[6] for x in base if x[6])
        sk = collections.Counter((x[3], x[4]) for x in base if x[3]).most_common(1)
        total = sum(u)
        items.append(dict(id=i, name=names[i], short=short, total=total, crafts=len(base),
                          per_craft=collections.Counter(x[2] for x in base), recipe=recipes.most_common(1)[0][0]
                          if recipes else (), skill=sk[0][0][0] if sk else None, level=sk[0][0][1] if sk else 0,
                          u=u, n=n, first=on[0], last=on[-1], minutes_on=len(on),
                          avg_on=total / float(len(on)), first_t=cs[0][0], last_t=cs[-1][0]))
    colors = pick_colors(items, dark)
    for it in items:
        it["color"] = colors[it["id"]]
    minutes = []
    nm = collections.Counter(int(t // 60000) for t in tr.no_mat)
    for k in range(n_min):
        minutes.append(dict(total=sum(it["u"][k] for it in items), crafts=sum(it["n"][k] for it in items),
                            secs=min(60.0, (t_end - k * 60000) / 1000.0), no_mat=nm.get(k, 0)))
    on_total = [m for m in minutes if m["total"]]
    units = sum(it["total"] for it in items)
    base_times = [x[0] for x in tr.crafts if not x[5]]
    gaps = [b - a for a, b in zip(base_times, base_times[1:])]
    # material gasto e de onde veio
    used = collections.Counter()
    for x in tr.crafts:
        if not x[5]:
            for m, q in x[6]:
                used[m] += q
    supplies = []
    for m in sorted(used, key=lambda m: -used[m]):
        ev = [(t, q, o) for t, i, q, o in tr.entries if i == m]
        origins = collections.defaultdict(lambda: [0, 0])
        for _t, q, o in ev:
            origins[o][0] += 1
            origins[o][1] += q
        uses = sum(1 for x in tr.crafts if not x[5] and any(mm == m for mm, _q in x[6]))
        buys = origins["shop"][0] if "shop" in origins else 0
        paid = [(q, p) for _t, i, q, p in tr.buys if i == m and p is not None]
        supplies.append(dict(id=m, name=meter.item_name(m), used=used[m], origins=dict(origins),
                             batch=collections.Counter(q for _t, q, _o in ev).most_common(1)[0][0] if ev else None,
                             crafts_using=uses, crafts_per_buy=uses / float(buys) if buys else None,
                             price=tr.prices.get(m), paid=sum(q * p for q, p in paid),
                             bought=sum(q for q, _p in paid)))
    products = set(by_item)
    outside = [(t, i, q, o) for t, i, q, o in tr.entries if i in products]
    val = dict(items=items, minutes=minutes, unit=common, n_min=n_min, t_end=t_end,
               total=dict(units=units, crafts=len(base_times), minutes_on=len(on_total),
                          avg_on=units / float(len(on_total)) if on_total else 0.0),
               no_mat=len(tr.no_mat), no_room=len(tr.no_room), ok_msgs=tr.ok_msgs, fails=list(tr.fails),
               rhythm=int(statistics.median(gaps)) if gaps else None, supplies=supplies, outside=outside,
               time=time_split(tr, c, t_end if not c.finished else None), spent=sum(s["paid"] for s in supplies))
    tr._cache = dict(key=key, val=val)
    return val


def craft_stats(c, t):
    """Os atributos e níveis no instante de uma criação, para a fórmula (sem o que a pessoa informou)."""
    st = stats_at(c, t)
    lv = replay_levels(c)
    st.update(base=lv["base"] or 0, job=lv["job"] or 0, research=lv["research"] or 0, fcp=lv["fcp"] or 0)
    return st


def yield_check(c, item_info, prof):
    """O que saiu x o que a fórmula esperava, para Farmacologia Avançada e Manipular Poção: dict(expected, max,
    chance_max, observed) com os atributos do replay no instante de cada criação e os níveis do perfil `prof`
    (nível de classe e skills que a pessoa informou; o que ela não informou vem do replay)."""
    skill = item_info["skill"]
    if skill not in CRAFT_SKILLS or (skill != COOKING and RECIPE_OF.get(item_info["id"]) is None):
        return None
    cache = {}
    exp_sum = p_max = 0.0
    n = 0
    label = None
    for x in c.prod.crafts:
        if x[1] != item_info["id"] or x[5]:
            continue
        st = craft_stats(c, x[0])
        st.update({k: v for k, v in prof.items() if k in ("job", "research", "fcp", "base") and v is not None})
        st["lv"] = prof.get("lv", {}).get(skill) or x[4] or c.prod.skill_lv.get(skill) or 1
        key = tuple(sorted((k, v) for k, v in st.items() if not isinstance(v, dict)))
        if key not in cache:
            f = formula(item_info["id"], skill, st)
            cache[key] = (f["expected"], f["best"], f["best_label"]) if f else None
        if cache[key] is None:
            return None
        e, pm, label = cache[key]
        exp_sum += e
        p_max += pm
        n += 1
    if not n:
        return None
    return dict(expected=exp_sum / n, chance_max=p_max / n, max=label, observed=item_info["total"] / float(n))


# ------------------------------------------------------------ configuração (aba Produtividade e widget)

# linhas do widget no modo produção, na ordem padrão (a pessoa liga, desliga e reordena na aba Produtividade)
LINES = [("alert", "Aviso de buff", "Aparece por 20 s nesta posição, no momento que você escolheu nos avisos abaixo"),
         ("items", "Item criado", "O produto da aba: o total, por minuto e quantas criações"),
         ("avg_min", "Média por minuto", "Do produto da aba, por minuto em produção, na cor dos limites abaixo"),
         ("avg_hour", "Média por hora", "Do produto da aba: o total pelo tempo desde a primeira criação dele, com as "
                                        "paradas"),
         ("rate", "Ritmo agora", "Do produto da aba: o que saiu no último minuto, na cor dos limites abaixo"),
         ("chance", "Chance de máximo", "Pela fórmula, com os seus atributos de agora e os níveis da Bancada"),
         ("stock", "Material na bolsa", "Para quantas criações do produto da aba ainda dá o material da bolsa"),
         ("weight", "Peso e SP", "O peso da bolsa (verde de 85% a 89%, vermelho a partir de 90%) e o SP"),
         ("fails", "Falhas de criação", "Do produto da aba: quantas criações falharam e quanto isso é das tentativas"),
         ("time", "Onde foi o tempo", "Do produto da aba: criando, comprando (loja ou sentado) e parado, numa faixa "
                                      "só; no fim da lista, fica sempre embaixo"),
         ("spent", "Gasto na loja", "O zeny gasto nas compras do NPC na sessão"),
         ("profit", "Lucro estimado", "Do produto da aba, com os preços de venda da Bancada"),
         ("fps", "FPS do jogo", "O FPS de agora (amarelo abaixo de 60, vermelho abaixo de 30) e, ao lado, o pior e "
                                "o melhor segundo desde a primeira criação"),
         ("freezes", "Travadas do jogo", "Quantas vezes o jogo travou por 0,3 s ou mais desde a primeira criação e a "
                                         "maior delas; amarela por 1 min depois de uma"),
         ("lag", "Picos de lag", "Respostas do servidor acima de 0,3 s com o jogo rodando normal (do seu clique à "
                                 "resposta) e, ao lado, a resposta típica; amarela por 1 min depois de um pico"),
         ("breaks", "Quebras do loop", "Quando um clique da macro de compras não pegou no jogo e a rodada saiu do "
                                       "ritmo: quantas vezes, a causa da última e há quanto tempo; vermelha por 2 min"),
         ("attrs", "Atributos", "SOR, DES, INT, CRV e ASPD de agora, cada um num retângulo de uma cor; no fim da "
                                "lista, fica sempre embaixo")]
LINE_KEYS = [k for k, _n, _d in LINES]
PERF_LINES = ("fps", "freezes", "lag", "breaks")
# os atributos e o Criando · Comprando · Parado ficam no pé, abaixo de todas (o usuário, 2026-12-01: "Por padrão
# coloque a faixa de atributos e criando/comprando abaixo de todas"); no fim da lista, os dois ficam presos embaixo
# mesmo quando o widget não tem linhas para todas (até aqui só os atributos, e só sendo a última)
BOTTOM_LINES = ("attrs", "time")
DEFAULT_LINES = ["alert", "items", "avg_min", "avg_hour", "rate", "chance", "stock", "weight", "fails",
                 "fps", "freezes", "lag", "breaks", "attrs", "time"]
LINES_V = 4                          # versão da lista: as linhas novas entram na configuração de quem já tinha uma
# a linha dos atributos (o usuário, teste38: "SOR, DEX, INT, CRV, ASPD e o número ao lado ou abaixo de cada um deles.
# Cada retângulo de uma cor diferente"), nessa ordem
ATTRS = ("luk", "dex", "int", "crt", "aspd")
ATTR_COLORS = {"luk": "#fbbf24", "dex": "#4ade80", "int": "#38bdf8", "crt": "#f472b6", "aspd": "#a78bfa"}
# a coluna da direita das linhas vai até 40% da linha (teste44): até o teste43 não tinha teto, e o "Criações de
# Semente de Planta Sanguessuga" da linha do material empurrou os números e os nomes de todas as linhas para a esquerda
# (o usuário: "ficou muito grande e empurrou todo o resto muito para a esquerda")
RIGHT_MAX = 0.4
GREEN_PER_MIN, YELLOW_PER_MIN = 1200, 800      # o usuário (teste35): acima de 1200 por minuto verde, de 800 a 1200
                                               # amarelo, abaixo de 800 vermelho (até o teste34 o amarelo era de 1000)
GREEN_PER_HOUR, YELLOW_PER_HOUR = 60000, 50000  # a média por hora (teste35): acima de 60 mil verde, de 50 a 60 mil amarelo
LEVELS_V = 2                         # versão dos limites: quem tinha o amarelo de 1000 guardado passa para o de 800
# o Elixir Azul e o Vermelho são mais rápidos de criar que o Dourado (o usuário, teste36: "Potar elixir azul e vermelho
# é mais rápido que amarelo. Pode deixar as cores 20% mais exigentes"); as sessões deles também são mais curtas e com
# menos itens ("O craft tem uma duração menor e os criadores tendem a produzir uma quantidade menor também"): 5 min de
# produção já valem para os cartões e os recordes deles, no lugar de 10
FAST_ITEMS = (1100004, 1100003)
FAST_PCT = 20
FAST_MIN = 5
# os produtos do Manipular Poção (o Frasco de Terrário e os outros): as cores 70% menos exigentes que as do Elixir
# Dourado (o usuário, teste45: "pode ser 50% menor que elixir dourado, isso porque exigem um proc da bota que demora",
# depois "Na verdade pode por 70% menor")
BIONIC_PCT = 70
WEIGHT_GREEN, WEIGHT_RED = 85, 90    # peso: 89% é ótimo (a bolsa cheia sem passar de 90%, que trava as skills)
# buffs que o modo produção pode avisar quando acabam (quem grava é o alvo do Controle de Marionete: 122)
# o Benedictum (CRV), o Bolinho Divino e o Estimulante entraram no teste44 (o usuário: "Benedictum também está sem
# alerta"; os outros dois são os buffs da Bancada que também têm ícone no jogo)
ALERT_EFSTS = [122, 245, 244, 246, 685, 10, 21, 1228, 1509, 12, 429, 77]
DEFAULT_ALERTS = [122, 245, 244, 246]
# os avisos seguem o modelo dos efeitos acompanhados da aba Cartões (o usuário, teste43: "A parte de avisos também pode
# seguir o modelo de avisos geral, em que o usuário escolher receber antes de acabar, depois de acabar..."): para cada
# buff, sem aviso, ao começar, ao acabar ou N s antes de acabar
ALERT_WHEN = ("off", "start", "end", "before")
ALERT_BEFORE = 30                    # "antes de acabar": o padrão, em segundos
ALERT_BEFORE_MAX = 600               # o mesmo limite do modelo geral (cards.MAX_BEFORE_S)
# os sons dos avisos (o usuário, teste44: "Nos avisos de buff adicione o barulho dos procs podendo ao começar e ao
# acabar"): cada buff toca um som ao começar e outro ao acabar, da lista dos efeitos acompanhados da aba Cartões (os do
# programa e os da pasta de sons da pessoa), com o tom do buff; o aviso de antes de acabar toca o som de acabar
ALERT_TONES = ("grave", "medio", "agudo", "bem agudo")      # os de sounds.TONE_MULT
ALERT_TONE = "agudo"                 # o tom do sino que todo aviso tocava até o teste43
STAT_DEFAULTS = dict(int=120, dex=60, luk=100, crt=100)     # os da Bancada de Poções, sem replay aberto
LEVEL_DEFAULTS = dict(base=200, job=50, research=10, fcp=5)
SKILL_DEFAULTS = {S_PHARMACY: 10, BIONIC: 5, PHARMACY: 10, COOKING: 2}


def settings(cfg):
    p = cfg.get("prod")
    if not isinstance(p, dict):
        p = cfg["prod"] = {}
    p.setdefault("lines", list(DEFAULT_LINES))
    p.setdefault("alerts", list(DEFAULT_ALERTS))
    # sem som por padrão (o usuário, teste60: "Vamos deixar apenas o mínimo necessário com som por default, tal como
    # o milagre"): os avisos de buff de quem nunca escolheu um som aparecem só na linha do aviso; quem vem do teste43
    # tem o True gravado e fica com o sino
    p.setdefault("alert_sound", False)
    p.setdefault("prices", {})
    p.setdefault("chars", {})
    p.setdefault("whatif", [])
    p.setdefault("proc", dict(stat="luk", n=200))
    p.setdefault("seen", False)
    p.setdefault("green_min", GREEN_PER_MIN)
    p.setdefault("yellow_min", YELLOW_PER_MIN)
    p.setdefault("hour_green", GREEN_PER_HOUR)
    p.setdefault("hour_yellow", YELLOW_PER_HOUR)
    p.setdefault("fast_pct", FAST_PCT)
    if p.get("levels_v", 1) < LEVELS_V:   # teste35: o usuário pediu vermelho abaixo de 800 e verde acima de 1200
        p["green_min"], p["yellow_min"] = GREEN_PER_MIN, YELLOW_PER_MIN
    p["levels_v"] = LEVELS_V
    if p.get("lines_v", 1) < 2:           # teste33: médias por minuto e por hora, falhas; sai o "Material não existe"
        ls = [k for k in p["lines"] if k != "no_mat"]
        at = ls.index("items") + 1 if "items" in ls else (1 if ls[:1] == ["alert"] else 0)
        for k in ("avg_min", "avg_hour"):
            if k not in ls:
                ls.insert(at, k)
                at += 1
        if "fails" not in ls:
            ls.insert(ls.index("time") if "time" in ls else len(ls), "fails")
        p["lines"] = ls
    if p.get("lines_v", 1) < 3 and "attrs" not in p["lines"]:   # teste38: os atributos, no pé do widget
        p["lines"].append("attrs")
    if p.get("lines_v", 1) < 4:           # 2026-12-01: as 4 linhas de desempenho, acima dos atributos e do
        ls = p["lines"]                   # Criando · Comprando quando eles são o fim da lista; senão no fim
        at = len(ls) - len(bottom_lines(ls))
        for k in PERF_LINES:
            if k not in ls:
                ls.insert(at, k)
                at += 1
    p["lines_v"] = LINES_V
    p["lines"] = [k for k in p["lines"] if k in LINE_KEYS]
    return p


def bottom_lines(lines):
    """As linhas do pé (BOTTOM_LINES) que fecham a lista, na ordem dela: ficam presas embaixo no widget."""
    out = []
    for k in reversed(lines):
        if k not in BOTTOM_LINES or k in out:
            break
        out.insert(0, k)
    return out


def alert_rules(cfg):
    """{efst: (quando, segundos antes)} de cada buff que o modo produção pode avisar (ALERT_EFSTS). Quem tinha a lista
    antiga (só "ao acabar") fica com ela: cada buff dela vira "ao acabar"."""
    p = settings(cfg)
    raw = p.get("alert_rules")
    if not isinstance(raw, dict):
        raw = p["alert_rules"] = {str(e): dict(when="end", before=ALERT_BEFORE) for e in p.get("alerts") or []}
    out = {}
    for e in ALERT_EFSTS:
        r = raw.get(str(e)) if isinstance(raw.get(str(e)), dict) else {}
        when = r.get("when") if r.get("when") in ALERT_WHEN else "off"
        try:
            before = max(1, min(ALERT_BEFORE_MAX, int(r.get("before", ALERT_BEFORE))))
        except (TypeError, ValueError):
            before = ALERT_BEFORE
        out[e] = (when, before)
    return out


def set_alert_rule(cfg, efst, when=None, before=None):
    """Troca quando o buff `efst` avisa e/ou quantos segundos antes; a lista antiga ("alerts") acompanha."""
    alert_rules(cfg)
    p = settings(cfg)
    r = p["alert_rules"].setdefault(str(efst), dict(when="off", before=ALERT_BEFORE))
    if when is not None:
        r["when"] = when if when in ALERT_WHEN else "off"
    if before is not None:
        r["before"] = max(1, min(ALERT_BEFORE_MAX, int(before)))
    p["alerts"] = [e for e in ALERT_EFSTS if (p["alert_rules"].get(str(e)) or {}).get("when", "off") != "off"]


def alert_sounds(cfg):
    """{efst: dict(start=som ou "", end=som ou "", tone=tom)} dos buffs do modo produção ("" = sem som). Quem vem do
    teste43, quando havia só "Tocar um som junto com o aviso" (ligado por padrão), fica com o sino no momento do aviso
    que tinha: ao começar, ou ao acabar (que no aviso de antes de acabar toca antes)."""
    rules = alert_rules(cfg)
    p = settings(cfg)
    raw = p["alert_rules"]
    ring = bool(p.get("alert_sound"))
    out = {}
    for e in ALERT_EFSTS:
        r = raw.get(str(e))
        if not isinstance(r, dict):
            r = raw[str(e)] = dict(when=rules[e][0], before=rules[e][1])
        if "snd_start" not in r or "snd_end" not in r:          # a configuração do teste43
            when = rules[e][0]
            r.setdefault("snd_start", sounds.DEFAULT if ring and when == "start" else "")
            r.setdefault("snd_end", sounds.DEFAULT if ring and when in ("end", "before") else "")
        out[e] = dict(start=r["snd_start"] if sounds.valid(r["snd_start"]) else "",
                      end=r["snd_end"] if sounds.valid(r["snd_end"]) else "",
                      tone=r.get("tone") if r.get("tone") in ALERT_TONES else ALERT_TONE)
    return out


def set_alert_sound(cfg, efst, start=None, end=None, tone=None):
    """Troca o som de começar, o de acabar e/ou o tom do buff `efst` ("" = sem som; um som que não existe vira "")."""
    alert_sounds(cfg)
    r = settings(cfg)["alert_rules"][str(efst)]
    if start is not None:
        r["snd_start"] = start if sounds.valid(start) else ""
    if end is not None:
        r["snd_end"] = end if sounds.valid(end) else ""
    if tone in ALERT_TONES:
        r["tone"] = tone


def alert_voices(snds, prev, now_left, events=()):
    """Os sons desta leitura: [(som, tom)] dos buffs que começaram ou acabaram agora e têm som para isso (`snds` de
    alert_sounds; prev e now_left como em alert_events), mais o som de acabar de quem avisou "antes de acabar" agora
    (`events`, de alert_events)."""
    out = []
    for e, sd in snds.items():
        if sd["start"] and e in now_left and e not in prev:
            out.append((sd["start"], sd["tone"]))
        elif sd["end"] and e in prev and e not in now_left:
            out.append((sd["end"], sd["tone"]))
    for when, e, _left in events:
        sd = snds.get(e)
        if when == "before" and sd and sd["end"]:
            out.append((sd["end"], sd["tone"]))
    return out


def buff_left(c, efst):
    """Quantos ms faltam do buff `efst` em quem grava (a conta dos efeitos acompanhados): -1 ativo sem a duração (o
    jogo não disse), None sem ele."""
    got = c.status_on.get((c.me, efst))
    if not got:
        return None
    start, _total, left = got
    if not left or left == 9999:          # 9999: o jogo não diz quanto falta (cards.NO_TIMER)
        return -1
    seen = getattr(c, "status_seen", {}).get((c.me, efst), start)
    return max(0, left - (c.now - seen))


def alert_events(rules, prev, now_left):
    """Os avisos desta leitura: [(quando, efst, ms que faltam)] dos buffs que começaram, acabaram ou cruzaram "N s
    antes de acabar" agora. prev e now_left: {efst: ms que faltam (-1 sem duração)} da leitura anterior e desta. Um
    buff que já começa com menos que os N s avisa na hora (como no modelo geral)."""
    out = []
    for e, (when, before) in rules.items():
        if when == "end" and e in prev and e not in now_left:
            out.append(("end", e, None))
        elif when == "start" and e in now_left and e not in prev:
            out.append(("start", e, now_left[e]))
        elif when == "before" and e in now_left:
            left, was, mark = now_left[e], prev.get(e), before * 1000
            if left is not None and 0 <= left <= mark and (
                    (e not in prev and left > 0) or (was is not None and was > mark)):
                out.append(("before", e, left))
    return out


def herb_tribe(used):
    """A tribo que vende a maior parte das plantas gastas (`used`: {item: quantidade}): "orc" ou "goblin"; sem nenhuma
    das duas, "orc"."""
    orc = sum(n for i, n in used.items() if i in ORC_HERBS)
    goblin = sum(n for i, n in used.items() if i in GOBLIN_HERBS)
    return "goblin" if goblin > orc else "orc"


def item_factor(cfg, item):
    """Quanto os limites de cor de um item sobem: no Elixir Azul e no Vermelho, a porcentagem da aba Produtividade ›
    Cartões (20%, o usuário no teste36); nos produtos do Manipular Poção, descem (slow_factor); nos outros, nada."""
    if item in FAST_ITEMS:
        try:
            pct = float(settings(cfg).get("fast_pct", FAST_PCT))
        except (TypeError, ValueError):
            pct = FAST_PCT
        return round(1.0 + max(0.0, pct) / 100.0, 6)
    if RECIPE_OF.get(item, (0, None))[1] == BIONIC:
        return slow_factor(cfg)
    return 1.0


def slow_factor(cfg):
    """Quanto sobra dos limites de cor nos produtos do Manipular Poção: 70% a menos que no Elixir Dourado (o usuário,
    teste45, "porque exigem um proc da bota que demora"), pela porcentagem da aba Produtividade › Cartões (até 95%)."""
    try:
        pct = float(settings(cfg).get("slow_pct", BIONIC_PCT))
    except (TypeError, ValueError):
        pct = BIONIC_PCT
    return round(1.0 - max(0.0, min(95.0, pct)) / 100.0, 6)     # 0,3 e não 0,30000000000000004 (240 fica no amarelo)


def rate_level(cfg, per_min, item=None):
    """"good", "mid" ou "bad" para uma média por minuto, pelos limites da aba Produtividade › Cartões (os do item:
    mais altos no Elixir Azul e no Vermelho)."""
    p = settings(cfg)
    f = item_factor(cfg, item)
    if per_min > p["green_min"] * f:          # o usuário (teste43): "Verde - Acima de 1200", "Amarelo - Entre 800 e 1200"
        return "good"
    if per_min >= p["yellow_min"] * f:
        return "mid"
    return "bad"


def hour_level(cfg, per_h, item=None):
    """"good", "mid" ou "bad" para a média por hora (o usuário, teste35: verde acima de 60 mil, amarelo de 50 a 60 mil,
    vermelho abaixo de 50 mil; no Elixir Azul e no Vermelho, mais altos), pelos limites da aba Produtividade › Cartões."""
    p = settings(cfg)
    f = item_factor(cfg, item)
    if per_h > p["hour_green"] * f:           # verde acima (60 mil exato é amarelo), como por minuto
        return "good"
    if per_h >= p["hour_yellow"] * f:
        return "mid"
    return "bad"


def fofo_limit(cfg, item):
    """O "Potou fofo, potou fofíssimo" de um elixir: a média por minuto no vermelho (abaixo do amarelo dele)."""
    return settings(cfg)["yellow_min"] * item_factor(cfg, item)


def party_limit(cfg, item):
    """A comemoração de um elixir: mais de 1600 por minuto no Dourado; no Azul e no Vermelho, mais alto pela mesma
    porcentagem das cores."""
    return PARTY_PER_MIN * item_factor(cfg, item)


def min_minutes(item):
    """Minutos de produção de um item para os cartões e os recordes valerem: 5 no Elixir Azul e no Vermelho (sessões
    curtas), 10 nos outros."""
    return FAST_MIN if item in FAST_ITEMS else FOFO_MIN


def weight_level(pct):
    """"good" de 85% a 89% (a bolsa cheia sem travar), "bad" a partir de 90% (as skills travam), senão None."""
    if pct >= WEIGHT_RED:
        return "bad"
    if pct >= WEIGHT_GREEN:
        return "good"
    return None


def char_key(c):
    s = getattr(c, "session", None)
    return str((s.gid or s.aid) if s is not None else 0)


def trigger_replay(c):
    """Um replay aberto à mão com criação das skills cobertas: o cartão pergunta se a pessoa quer o modo produção (o
    usuário, teste38: "Quando eu carrego um replay de produção o cartão de produção reaparece e pergunta se eu quero
    mudar para produção"); None sem criação."""
    return "replay" if c.prod.crafts else None


def attr_values(c, val, src):
    """A linha dos atributos do widget em produção: [(chave, valor ou None, origem)] na ordem de ATTRS. Origem
    "replay": o que a janela de atributos do jogo mostra agora; sem isso no replay (a CRV só chega quando muda), o
    número da Bancada (`val`, `src` de profile: "user" ou "default"). A ASPD só vem do replay, como o jogo mostra
    ((2000 - intervalo) / 10, o mesmo de stats.aspd_shown)."""
    now = stats_at(c, c.now)
    out = []
    for k in ATTRS:
        if k == "aspd":
            v = c.stat_at("aspd", c.now)
            out.append((k, (2000.0 - v) / 10.0 if v is not None else None, "replay"))
        elif now.get(k):
            out.append((k, now[k], "replay"))
        else:
            out.append((k, val.get(k), src.get(k, "default")))
    return out


def right_width(widths, row_w, floor):
    """A largura da coluna da direita das linhas do widget em produção: a do texto mais largo, no mínimo `floor` e no
    máximo RIGHT_MAX da linha (o que passar disso o widget corta com reticências)."""
    return min(RIGHT_MAX * row_w, max(list(widths) + [floor]))


def stock_right(n):
    """O fim da linha do material: "Material para 12 criações". O produto já está na aba de cima do widget (até o
    teste43 era "Criações de <produto>", comprido demais com nomes como "Semente de Planta Sanguessuga")."""
    return _("criação") if n == 1 else _("criações")


HISTORY_MAX = 500            # sessões guardadas no Histórico (as mais velhas saem)


class History:
    """O Histórico da aba Produtividade (o usuário, teste40: "Resumos das sessões de produção vão sendo salvos
    automaticamente e podem ser visto lá. Como na aba testes"): um resumo por gravação com criação, a mais nova
    primeiro, em producao.json ao lado da configuração. `version` muda a cada mudança (a aba se refaz)."""

    KEEP = ("label", "group")     # o que o usuário escreveu no resumo: o nome e o grupo (2026-12-05)

    def __init__(self, path):
        self.path = path
        self.records = []
        self.version = 0
        self.load()

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            self.records = [r for r in data if isinstance(r, dict) and r.get("id")] if isinstance(data, list) else []
        except (OSError, ValueError):
            self.records = []
        self.version += 1

    def save(self):
        self.version += 1
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.records[:HISTORY_MAX], f, ensure_ascii=False, separators=(",", ":"))
            os.replace(tmp, self.path)
        except OSError:
            pass

    def put(self, rec):
        """Guarda; a mesma gravação (a mesma chave) troca o resumo antigo pelo novo, com o mesmo id. A lista fica na
        ordem das gravações, a mais nova primeiro (um replay velho aberto agora entra no lugar dele)."""
        for i, r in enumerate(self.records):
            if r.get("key") == rec.get("key"):
                rec["id"] = r["id"]
                for k in self.KEEP:             # o nome e o grupo que o usuário deu seguem com o resumo refeito
                    if r.get(k) and not rec.get(k):
                        rec[k] = r[k]
                self.records[i] = rec
                break
        else:
            self.records.insert(0, rec)
        self.records.sort(key=lambda r: r.get("recorded_at") or [], reverse=True)
        self.save()

    def delete(self, ids):
        ids = set(ids)
        self.records = [r for r in self.records if r["id"] not in ids]
        self.save()

    def clear(self):
        self.records = []
        self.save()

    def get(self, rid):
        return next((r for r in self.records if r["id"] == rid), None)

    def tag(self, ids, **fields):
        """Dá o nome (label) e/ou o grupo (group) a estes resumos; em branco tira."""
        ids = set(ids)
        for r in self.records:
            if r["id"] in ids:
                for k, v in fields.items():
                    if k not in self.KEEP:
                        continue
                    if v:
                        r[k] = v
                    else:
                        r.pop(k, None)
        self.save()

    def groups(self):
        """Os grupos em uso, em ordem alfabética."""
        return sorted({r["group"] for r in self.records if r.get("group")}, key=lambda g: g.lower())


def history_groups(recs):
    """[(grupo, [resumos])] dos resumos escolhidos, em ordem alfabética e os sem grupo ("") por último; vazio quando
    são todos do mesmo grupo (nada a comparar)."""
    per = {}
    for r in recs:
        per.setdefault(r.get("group") or "", []).append(r)
    if len(per) < 2:
        return []
    return sorted(per.items(), key=lambda kv: (kv[0] == "", kv[0].lower()))


def history_key(c):
    """A mesma gravação dá sempre a mesma chave: o personagem, a hora em que ela começou e a primeira criação."""
    when = "-".join(str(v) for v in (getattr(c.session, "recorded_at", None) or ()))
    return "%s|%s|%d" % (char_key(c), when, c.prod.crafts[0][0] if c.prod.crafts else 0)


def history_record(c, cfg, facts=None, cards=()):
    """O resumo de uma sessão de produção para o Histórico: só números e nomes, para ficar de pé sem o replay. None
    sem criação. `cards`: [(chave, título, selo)] dos cartões de fim de sessão que ela ganhou."""
    tr = c.prod
    d = summarize(c)
    if not d:
        return None
    facts = facts or session_facts(c, cfg) or {}
    s = c.session
    val, src = profile(cfg, c)
    pp = profit_parts(cfg, c, d)
    ts = d.get("time")
    parts = (ts or {}).get("parts") or {}
    tot = float((ts or {}).get("total") or 0) or 1.0
    items = []
    for it in d["items"]:
        ps = product_stats(c, it["id"]) or {}
        items.append(dict(id=it["id"], name=it["name"], short=it["short"], total=it["total"], crafts=it["crafts"],
                          avg_on=round(it["avg_on"], 1), minutes_on=it["minutes_on"],
                          per_h=round(ps["per_h"]) if ps.get("per_h") is not None else None,
                          fails=ps.get("fails", 0), tries=ps.get("tries", 0), skill=it["skill"], level=it["level"],
                          u=list(it["u"]), recipe=[list(x) for x in (it["recipe"] or ())]))
    hours = (tr.crafts[-1][0] - tr.crafts[0][0]) / 3600000.0
    sup = sorted(d["supplies"], key=lambda sp: -sp["used"])[:12]
    # os preços da lista do NPC vistos no replay, de tudo o que as receitas gastam: com eles o Histórico refaz o lucro
    # com os preços de agora da Bancada (history_profit)
    used = {m for it in d["items"] for m, _q in (it["recipe"] or ())}
    used.update(PER_USE[sk][0] for sk in {it["skill"] for it in d["items"]} if sk in PER_USE)
    npc = {str(m): list(tr.prices[m]) for m in used if m in tr.prices}
    return dict(id="%d" % int(time.time() * 1000), key=history_key(c), saved_at=time.time(),
                recorded_at=list(getattr(s, "recorded_at", None) or ()) or None, char=getattr(s, "player", "") or "",
                job=getattr(s, "job", 0), map=getattr(c, "map", "") or getattr(s, "map", ""), dur=int(c.now),
                file=os.path.basename(getattr(c, "path", "") or ""), items=items, units=d["total"]["units"],
                crafts=d["total"]["crafts"], avg_on=round(d["total"]["avg_on"], 1),
                minutes_on=d["total"]["minutes_on"],
                time=dict((k, parts.get(k, 0) / tot) for k in ("craft", "buy", "cart", "stop")) if ts else None,
                spent=d.get("spent") or 0, invested=facts.get("invested"), revenue=pp["revenue"], cost=pp["cost"],
                profit=pp["profit"] if pp["priced"] else None, unpriced=pp["unpriced"],
                per_hour=(pp["profit"] / hours) if pp["priced"] and hours > 0 else None,
                fails=facts.get("fails", 0), tries=facts.get("tries", 0), heavy=facts.get("heavy", 0),
                craft_share=facts.get("craft_share"), attrs=[[k, v, w] for k, v, w in attr_values(c, val, src)],
                supplies=[[sp["id"], sp["used"]] for sp in sup], cards=[list(x) for x in cards],
                npc=npc, disc=val["discount"], span_h=hours)


class _SeenPrices:
    """O que price() lê do Tracker: só a lista de compra do NPC vista no replay (guardada no resumo do Histórico)."""

    def __init__(self, prices):
        self.prices = {}
        for k, v in (prices or {}).items():
            try:
                self.prices[int(k)] = tuple(v)
            except (TypeError, ValueError):
                continue


def history_profit(cfg, rec):
    """O lucro de um resumo do Histórico com os preços de AGORA da Bancada (o usuário, teste43: "Notei que após
    informar os preços de venda isso não foi refletido no histórico"): venda de cada produto pelo preço informado, e o
    material de cada criação pelo preço informado, senão pelo do NPC visto no replay, senão pelo padrão (como em
    profit_parts). dict(revenue, cost, profit, priced, unpriced, per_hour), ou None num resumo antigo (sem as
    receitas): fica o lucro guardado nele."""
    if "npc" not in rec:
        return None
    seen = _SeenPrices(rec.get("npc"))
    disc = rec.get("disc")
    out = dict(revenue=0.0, cost=0.0, profit=0.0, priced=0, unpriced=0, per_hour=None)
    for it in rec.get("items") or []:
        sale, _src = price(cfg, it["id"])
        recipe = tuple((m, q) for m, q in (it.get("recipe") or ()))
        if not sale or not recipe:
            out["unpriced"] += 1
            continue
        cost, _miss = recipe_cost(cfg, recipe, seen, disc, it.get("skill"), observed=True)
        out["revenue"] += sale * it["total"]
        out["cost"] += cost * it["crafts"]
        out["priced"] += 1
    out["profit"] = out["revenue"] - out["cost"]
    if out["priced"] and rec.get("span_h"):
        out["per_hour"] = out["profit"] / rec["span_h"]
    return out


def last_t(c):
    tr = c.prod
    return tr.crafts[-1][0] if tr.crafts else c.now


def profile(cfg, c):
    """Os números da Bancada para o personagem do replay `c` (ou sem replay): ({chave: valor}, {chave: origem}),
    origem "user" (a pessoa informou), "replay" ou "default". Chaves: base, job, research, fcp, int, dex, luk, crt,
    discount e lv {skill: nível}."""
    p = settings(cfg)
    mine = p["chars"].get(char_key(c), {}) if c is not None else p["chars"].get("0", {})
    rep = replay_levels(c) if c is not None else dict(base=None, job=None, research=None, fcp=None, lv={})
    now = stats_at(c, last_t(c)) if c is not None else {}
    disc = discount_seen(c.prod) if c is not None else None
    val, src = {}, {}

    def pick(k, replay, default):
        if mine.get(k) is not None:
            val[k], src[k] = mine[k], "user"
        elif replay is not None:
            val[k], src[k] = replay, "replay"
        else:
            val[k], src[k] = default, "default"
    for k, d in LEVEL_DEFAULTS.items():
        pick(k, rep.get(k), d)
    for k, d in STAT_DEFAULTS.items():
        r = now.get(k)
        pick(k, r if (r or k != "crt") and c is not None else None, d)
    pick("discount", disc, 24)
    val["lv"], src["lv"] = {}, {}
    for sk, d in SKILL_DEFAULTS.items():
        u = (mine.get("lv") or {}).get(str(sk))
        r = rep["lv"].get(sk) if rep.get("lv") else None
        if u is not None:
            val["lv"][sk], src["lv"][sk] = u, "user"
        elif r:
            val["lv"][sk], src["lv"][sk] = r, "replay"
        else:
            val["lv"][sk], src["lv"][sk] = d, "default"
    return val, src


def set_profile(cfg, c, key, value, skill=None):
    """Guarda (ou apaga, com value None) um número que a pessoa informou na Bancada, por personagem."""
    p = settings(cfg)
    mine = p["chars"].setdefault(char_key(c) if c is not None else "0", {})
    if skill is not None:
        lv = mine.setdefault("lv", {})
        if value is None:
            lv.pop(str(skill), None)
        else:
            lv[str(skill)] = value
    elif value is None:
        mine.pop(key, None)
    else:
        mine[key] = value


def proc_value(proc):
    """(atributo, valor) do proc da Bancada: SOR ou INT, de 100 a 225 (o padrão: SOR 200)."""
    proc = proc if isinstance(proc, dict) else {}
    stat = proc.get("stat") if proc.get("stat") in PROC_STATS else "luk"
    try:
        n = int(proc.get("n", 200))
    except (TypeError, ValueError):
        n = 200
    return stat, max(PROC_MIN, min(PROC_MAX, n))


def whatif_report(whatif, proc=None):
    """({atributo: bônus} dos "E se eu usar..." marcados, [(atributo, o que valeu, [o que não somou])]). A lista vem na
    ordem em que foram marcados, que é a ordem de uso: nos palitos e no bolinho vale o primeiro em cada atributo; o
    resto (comida, buffs, o proc) soma."""
    fx_of = {k: fx for k, _n, fx in WHATIF}
    bonus = collections.OrderedDict((s, 0) for s in ("int", "dex", "luk", "crt"))
    first, lost = {}, collections.OrderedDict()
    for key in whatif:
        fx = fx_of.get(key)
        if fx is None:
            continue
        if key == "proc":
            stat, n = proc_value(proc)
            fx = {stat: n}
        for s, n in fx.items():
            if key in STAT_SLOT:
                if s in first:
                    lost.setdefault(s, []).append(key)
                    continue
                first[s] = key
            bonus[s] = bonus.get(s, 0) + n
    return bonus, [(s, first[s], keys) for s, keys in lost.items()]


def formula_stats(val, skill, whatif=(), proc=None):
    """Os números de val (profile) prontos para yield_dist/pharmacy_chance, com os "E se eu usar..." somados (os
    palitos e o bolinho pela regra de whatif_report)."""
    st = dict(int=val["int"], dex=val["dex"], luk=val["luk"], crt=val["crt"], base=val["base"], job=val["job"],
              research=val["research"], fcp=val["fcp"], lv=val["lv"].get(skill, 1), pp=0)
    for k, v in whatif_report(whatif, proc)[0].items():
        st[k] += v
    return st


def price(cfg, item, tr=None, discount=None):
    """(preço por unidade, origem): o que a pessoa informou ("user"), o da lista do NPC no replay ("replay", já com o
    desconto), o de NPC padrão da Bancada ("npc", com o desconto) ou (None, None)."""
    p = settings(cfg)["prices"].get(str(item))
    if p:
        return p, "user"
    if tr is not None and item in tr.prices:
        return tr.prices[item][1], "replay"
    if item in NPC_PRICES:
        base = NPC_PRICES[item]
        if discount and item not in NO_DISCOUNT:
            base = base * (100 - discount) // 100
        return base, "npc"
    return None, None


def recipe_cost(cfg, recipe, tr=None, discount=None, skill=None, observed=False, lv=None):
    """(custo de uma criação, materiais sem preço). O consumível de cada uso (Béquer, Vasilha de Mistura) entra como
    material; `observed`: a receita veio do replay (o que saiu da bolsa), já com tudo o que foi gasto."""
    mats = list(recipe) if observed else recipe_mats(recipe, skill, lv)
    if observed:
        extra = PER_USE.get(skill)
        if extra and not any(m == extra[0] for m, _q in mats):
            mats.append(extra)
    total, missing = 0, 0
    for m, q in mats:
        pr, _src = price(cfg, m, tr, discount)
        if pr is None:
            missing += 1
        else:
            total += pr * q
    return total, missing


# ------------------------------------------------------------ falhas de criação

def ok_min(skill, lv):
    """O menor rendimento que conta como acerto. O usuário (teste35): "Em criar poção, farmacologia e culinária
    qualquer coisa a menos que o máximo é falha. Em manipular poção da pra aceitar 12 ou 15 como acerto" (o máximo e a
    faixa de baixo, máximo - 3, em qualquer nível). Na Culinária Avançada nível 2, o máximo que os atributos garantem é
    10: o 11 e o 12 são o bônus, que sai por sorte (10, 11 e 12 com a mesma chance), então falha é abaixo de 10 (e a
    gororoba). None para uma skill sem regra (só a falha de vez conta)."""
    if skill == S_PHARMACY:
        return FAR_MAX[clamp(lv, 1, 10) - 1]
    if skill == BIONIC:
        return bio_max(clamp(lv, 1, 5)) - 3
    if skill == COOKING:
        return 10 if clamp(lv, 1, 2) >= 2 else 1
    if skill == PHARMACY:
        return 1
    return None


def craft_level(tr, x):
    """O nível da skill numa criação: o do uso, senão o da lista de skills do começo, senão o padrão da Bancada."""
    return x[4] or tr.skill_lv.get(x[3]) or SKILL_DEFAULTS.get(x[3]) or 1


def failures(tr, item=None):
    """As falhas de criação (de um produto só, com `item`): dict(n (todas), tries (as tentativas), short (saiu abaixo
    do acerto, ok_min), outright (falhou de vez: o "Fracasso" do jogo, a gororoba da Culinária Avançada))."""
    short = base = 0
    for x in tr.crafts:
        if x[5] or (item is not None and x[1] != item):
            continue
        base += 1
        need = ok_min(x[3], craft_level(tr, x))
        if need is not None and x[2] < need:
            short += 1
    out = len(tr.fails) if item is None else sum(1 for f in tr.fails if fail_item(tr, f) == item)
    return dict(n=short + out, tries=base + out, short=short, outright=out)


def fail_item(tr, f):
    """O produto de uma falha de vez: o do pacote do resultado, senão o da receita gasta (os mesmos materiais), senão
    o da criação anterior com a mesma skill. None sem saber."""
    t, item, skill, recipe = f
    if item in RECIPE_OF:
        return item
    mats = {m for m, _q in recipe}
    per_use = {e[0] for e in PER_USE.values()}
    if mats:
        for prod, sk, _taxa, rmats in RECIPES:
            want = {m for m, _q in rmats}
            if skill in (None, sk) and want <= mats <= want | per_use:
                return prod
    prev = [x[1] for x in tr.crafts if x[0] <= t and not x[5] and (skill is None or x[3] in (None, skill))]
    return prev[-1] if prev else None


def product_order(tr):
    """Os produtos da sessão na ordem em que apareceram (as abas do widget no modo produção)."""
    seen = []
    for x in tr.crafts:
        if not x[5] and x[1] not in seen:
            seen.append(x[1])
    return seen


def product_stats(c, item, now=None):
    """Os números de um produto para a aba dele no widget (o usuário, teste36: "A média por minuto e por hora tem que
    dividir por produto"): dict(total, crafts, avg_on (por minuto em produção, nos minutos com criação dele),
    minutes_on, per_h (do total pelo tempo desde a primeira criação dele até a última, ou até agora se ele é o que está
    sendo criado), elapsed, last_min (o último minuto, em ritmo de minuto; 0 se ele não é o de agora), current, fails,
    tries, time (onde foi o tempo, só com as criações dele), item (o do resumo)), ou None sem criação dele. Guardado
    por segundo."""
    tr = c.prod
    now = c.now if now is None else now
    cache = tr.__dict__.setdefault("_pcache", {})
    key = (tr.version, item, int(now // 1000))
    if key in cache:
        return cache[key]
    d = summarize(c)
    it = next((x for x in (d or {}).get("items", []) if x["id"] == item), None)
    if it is None:
        return None
    last_any = next((x[0] for x in reversed(tr.crafts) if not x[5]), it["last_t"])
    current = it["last_t"] >= last_any
    end = max(now, it["last_t"]) if current else it["last_t"]
    elapsed = max(0, end - it["first_t"])
    recent = sum(x[2] for x in tr.crafts if x[1] == item and x[0] > now - 60000) if current else 0
    window = min(60000, max(1000, now - it["first_t"]))
    f = failures(tr, item)
    out = dict(total=it["total"], crafts=it["crafts"], avg_on=it["avg_on"], minutes_on=it["minutes_on"],
               per_h=it["total"] * 3600000.0 / max(60000, elapsed), elapsed=elapsed,
               last_min=recent * 60000.0 / window, current=current, fails=f["n"], tries=f["tries"],
               time=time_split(tr, c, now if current and not c.finished else None, item), item=it)
    if len(cache) > 32:
        cache.clear()
    cache[key] = out
    return out


def fail_rule(skill, lv):
    """O que conta como falha numa skill, para a aba Sessão ("abaixo de 12 por criação"), ou None."""
    need = ok_min(skill, lv)
    if need is None:
        return None
    if need <= 1:
        return _("quando a criação falha")
    return _("abaixo de %d por criação") % need


def profit_parts(cfg, c, d=None, item=None):
    """O lucro estimado em partes, da sessão ou só de `item`: dict(revenue (a venda, pelos preços da Bancada), cost (o
    material dessas unidades: o que saiu da bolsa, com os preços de lá), profit, priced (itens com preço de venda),
    unpriced (sem))."""
    d = d or summarize(c)
    out = dict(revenue=0.0, cost=0.0, profit=0.0, priced=0, unpriced=0)
    if not d:
        return out
    disc = profile(cfg, c)[0]["discount"]
    for it in d["items"]:
        if item is not None and it["id"] != item:
            continue
        sale, _src = price(cfg, it["id"])
        if not sale or not it["recipe"]:
            out["unpriced"] += 1
            continue
        cost, _miss = recipe_cost(cfg, it["recipe"], c.prod, disc, it["skill"], observed=True)
        per = it["total"] / float(max(1, it["crafts"]))
        out["revenue"] += sale * it["total"]
        out["cost"] += cost / per * it["total"]
        out["priced"] += 1
    out["profit"] = out["revenue"] - out["cost"]
    return out


def profit(cfg, c, d=None, item=None):
    """(lucro estimado da sessão ou de `item`, tem preço de venda?): (venda - custo por unidade) x quantidade (o mesmo
    da aba Sessão)."""
    pp = profit_parts(cfg, c, d, item)
    return pp["profit"], pp["priced"] > 0


def invested(cfg, c, d=None):
    """O que a sessão investiu em ingredientes (o usuário, teste36: "Não necessariamente no NPC. O usuário vai
    preencher a tabela de custos. Use-a"): o material que saiu da bolsa nas criações vezes o preço dele (o da Bancada;
    senão o da lista do NPC no replay; senão o de NPC padrão), venha ele da loja, do carrinho ou do armazém. (zeny,
    quantos materiais ficaram sem preço)."""
    d = d or summarize(c)
    if not d:
        return 0, 0
    disc = profile(cfg, c)[0]["discount"]
    total, missing = 0, 0
    for sp in d["supplies"]:
        p, _src = price(cfg, sp["id"], c.prod, disc)
        if p is None:
            missing += 1
        else:
            total += p * sp["used"]
    return total, missing


def weight_peaks(c, t0=None, t1=None, pct=WEIGHT_RED):
    """Quantas vezes o peso da bolsa de quem grava chegou a `pct`% (subiu de baixo para `pct` ou mais) entre t0 e t1."""
    wl = c.stat_log.get("weight") or []
    ml = c.stat_log.get("maxweight") or []
    n, above = 0, False
    for t, w in wl:
        if t1 is not None and t > t1:
            break
        i = bisect.bisect_right(ml, (t, float("inf"))) - 1
        mw = ml[i][1] if i >= 0 else None
        if not mw:
            continue
        hi = 100.0 * w / mw >= pct
        if hi and not above and (t0 is None or t >= t0):
            n += 1
        above = hi
    return n


# ------------------------------------------------------------ cartões de fim de sessão (session.prod_hls)

# o usuário (teste35): "Comece a trabalhar em alguns cartões de fim de sessão. Quero tudo bem humorado", com os nomes
# e os limites dele. "Potou fofo, potou fofíssimo": menos de 800 Elixires Dourados por minuto; o Azul e o Vermelho na
# proporção do Potando (Dourado 1.435, Azul 1.528 e Vermelho 1.938 por minuto: o Vermelho compra 60 criações de cada
# vez, o Dourado 34), 850 e 1.080; numa sessão com mais de um, a média dos limites ("Média dos 3 se sessão completa")
POTION_X = 100231
ELIXIRS = (1100005, 1100004, 1100003)  # Dourado, Azul e Vermelho: o limite de cada um é o vermelho dele (fofo_limit)
PARTY_PER_MIN = 1600                  # "Potou lindo, potou lindíssimo" (o usuário, teste36: "mais de 1600 elixires por
                                      # minuto"); no Azul e no Vermelho, mais alto como as cores (party_limit)
FOFO_MIN = 10                         # minutos de produção de elixir para valer (o começo e o fim são minutos pela metade)
CARD_SPENT, CARD_BROKE = 200000000, 500000000    # "Capital Girando" e "Falido até amanhã": zeny gasto no NPC
CARD_PROFIT = 200000000                          # "Das Kapital": lucro estimado
CARD_POTION_X = 500                              # "Cientista louco": mais de 500 Poções X
CARD_ELIXIRS = 90000                             # "Para amigos e inimigos": mais de 90 mil elixires numa sessão
CARD_FOOD = 1000                                 # "Bandejão": mais de 1000 pratos da Culinária Avançada
# "Erva uma vez" (o usuário, teste45): as plantas, raízes e ervas das receitas (as ervas, as folhas, o aloés, o trevo, a
# menta, o caule, a flor e a raiz de planta carnívora, as sementes de planta e de Yggdrasil e a muda de mandrágora;
# frutas, cogumelos e esporos não). O limite é a metade do que ele gastou na última sessão que usou plantas (os Frascos
# de Terrário de 2026-11-27: 10.590, com 5.000 mudas de mandrágora, 2.000 sementes de planta selvagem, 2.000 de planta
# sanguessuga e 1.590 raízes de planta carnívora), arredondada: "A quantidade pode ser metade do número que utilizei
# nas últimas sessões"
HERBS = frozenset((507, 508, 509, 510, 511, 576, 608, 610, 704, 705, 708, 905, 1032, 1033, 6210, 6211, 6217))
CARD_HERBS = 5000
# quem vende essas plantas (browiki, Reputação; o usuário, teste47: "Tem dois grupos no jogo, dos orcs e dos goblins,
# que vendem essas ervas e plantas. Quanto maior a sua reputação com eles mais barato fica"): o comerciante da tribo dos
# orcs vende a raiz e a flor de planta carnívora, a fruta espinhosa (que entrou nas plantas no teste47) e a muda de
# mandrágora; o dos goblins, as ervas vermelha, amarela, branca e azul. Na cena do cartão, ao fundo, o líder da tribo
# que vendeu a maior parte: o Senhor dos Orcs ou o Líder Goblin (os monstros do jogo)
ORC_HERBS = frozenset((1033, 1032, 576, 6217))
GOBLIN_HERBS = frozenset((507, 508, 509, 510))
ORC_LORD, GOBLIN_LEADER = 1190, 1299
CARD_FAILS = 20                                  # "Era melhor fazer OGH": mais de 20 falhas
CARD_HEAVY_N = 3                                 # "Organizador de bagunça": a bolsa em 90% de peso 3 vezes ou mais
CARD_THINK, CARD_SPAN_MS = 0.30, 600000          # "Penso, logo só penso mesmo": menos de 30% criando, em 10 min ou mais


def session_facts(c, cfg):
    """Os números dos cartões de fim de sessão da produção, ou None sem criação. Contas feitas uma vez, quando a
    gravação acaba (os cartões só são montados se acontecerem)."""
    tr = c.prod
    if not tr.crafts:
        return None
    d = summarize(c)
    if not d:
        return None
    f = failures(tr)
    gain, priced = profit(cfg, c, d)
    ts = d["time"]
    t0, t1 = tr.crafts[0][0], tr.crafts[-1][0]
    out = dict(spent=d["spent"] or 0, profit=gain, priced=priced, fails=f["n"], tries=f["tries"],
               heavy=weight_peaks(c, t0 - 60000, t1 + 60000), span=ts["total"] if ts else 0,
               craft_share=(ts["parts"]["craft"] / float(ts["total"])) if ts and ts["total"] else None,
               food=sum(x[2] for x in tr.crafts if x[3] == COOKING or RECIPE_OF.get(x[1], (0, None))[1] == COOKING),
               potion_x=sum(x[2] for x in tr.crafts if x[1] == POTION_X), elixir=None, products=len(d["items"]),
               top_items=[it["id"] for it in sorted(d["items"], key=lambda it: -it["total"])][:3],
               units=d["total"]["units"])
    out["invested"], out["invested_missing"] = invested(cfg, c, d)
    out["elixirs"] = sum(it["total"] for it in d["items"] if it["id"] in ELIXIRS)   # Dourado, Azul e Vermelho somados
    disc = profile(cfg, c)[0]["discount"]
    worth = sorted(d["supplies"], key=lambda sp: -(price(cfg, sp["id"], tr, disc)[0] or 0) * sp["used"])
    out["top_mats"] = [sp["id"] for sp in worth][:3]          # os ingredientes que mais pesaram no bolso
    out["food_items"] = [it["id"] for it in sorted(d["items"], key=lambda it: -it["total"])
                         if it["skill"] == COOKING or RECIPE_OF.get(it["id"], (0, None))[1] == COOKING][:3]
    herbs = sorted(((sp["id"], sp["used"]) for sp in d["supplies"] if sp["id"] in HERBS and sp["used"] > 0),
                   key=lambda x: -x[1])
    out["herbs"] = sum(n for _i, n in herbs)                  # o "Erva uma vez"
    out["herb_items"] = [i for i, _n in herbs][:3]
    out["herb_tribe"] = herb_tribe(dict(herbs))
    el = [it for it in d["items"] if it["id"] in ELIXIRS]
    if el:
        minutes = set()
        for it in el:
            minutes.update(k for k, u in enumerate(it["u"]) if u)
        out["elixir"] = dict(rate=sum(it["total"] for it in el) / float(max(1, len(minutes))), minutes=len(minutes),
                             limit=sum(fofo_limit(cfg, it["id"]) for it in el) / float(len(el)),
                             top=sum(party_limit(cfg, it["id"]) for it in el) / float(len(el)),
                             items=[it["id"] for it in el],
                             need=min(min_minutes(it["id"]) for it in el), names=[it["name"] for it in el])
    return out
