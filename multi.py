# -*- coding: utf-8 -*-
"""Avisos dos jogos abertos: venda na loja, carta no Rodex e mensagem particular (o usuário, 2026-12-19: "se eu estou
ali com 3 clientes abertos, eu estou jogando com um, os outros estão com mercadores vendendo. Se eu vender alguma
coisa nos outros, aparecer uma faixa ... pode ser uma faixa verde, um alerta sonoro, o que o jogador configurar"; e
por escrito: "o monitoramento de vendas nos outros clients, recebimento de rodex ou mensagens diretas").

Só contas, sem tela (quem mostra e toca é o ui_multi). Um Tracker por jogo aberto: o do jogo que o widget segue é
alimentado pelo medidor (meter.Combat.handle) e os dos outros pelo leitor leve (pet.Peer), que já existia para os
mascotes. Peso: quatro pacotes raros a mais na lista do leitor leve e nada por quadro.

Os pacotes (conferidos em 2026-12-19 nas sessões de rede do usuário):
- a venda (0x09E5, 18 bytes): índice do item no carrinho, quantidade, comprador, data, zeny. Só existe na captura de
  rede (o replay do jogo não grava a própria loja);
- a loja aberta (0x0B40): 8 bytes e depois 58 por item, com o preço, o índice, a quantidade, o tipo e o item. A venda
  só diz o índice: o nome do item sai daqui, e só quando preço × quantidade bate com o zeny da venda (10 de 10 nas
  sessões com a loja vista; 5 vendas vieram sem a loja, de uma sessão pega com ela já aberta: o aviso sai sem o nome);
- o Rodex (0x09E7, 3 bytes, o terceiro = 1 com carta não lida): o servidor manda na entrada do jogo e repete a cada
  600 s enquanto houver carta não lida (17 intervalos de 600 s medidos). Carta nova = um aviso fora dessa grade; o
  Tracker guarda a fase de cada série de repetições e só avisa do que não é repetição. Na dúvida, avisa (um aviso a
  mais é melhor que uma carta perdida);
- a mensagem particular (0x09DE): tamanho, id, o nome de quem mandou (24 bytes a partir do 8) e o texto a partir do
  33 (4 exemplos nos replays do jogo, nenhum nas sessões de rede)."""
import struct

import rrf

PACKETS = rrf.ALERT_PACKETS
# (chave, o nome no menu): a ordem do menu
EVENTS = [("sale", "Venda na loja"), ("mail", "Carta não lida no Rodex"), ("whisper", "Mensagem particular")]
NET_ONLY = frozenset(("sale", "mail"))      # estes só chegam pela captura de rede
MAIL_PERIOD_MS = 600000       # o servidor repete o aviso de carta não lida a cada 10 min
MAIL_SLACK_MS = 10000         # ...com esta folga para ser "a repetição"
MAIL_QUIET_MS = 15000         # os avisos da entrada no jogo (cartas que já estavam lá) não são novidade
MAIL_KEEP = 2                 # uma série que falhou este tanto de repetições acabou (a carta foi lida)
EVENTS_MAX = 300              # acontecimentos lembrados por jogo
FRESH_S = 30.0                # só avisa do que acabou de acontecer (o que a leitura alcança atrasada fica quieto)
LOG_MAX = 20                  # os últimos avisos que o menu mostra


def parse_shop(d):
    """A loja aberta: {índice no carrinho: [preço, quantidade, item]}."""
    out = {}
    for off in range(8, len(d) - 57, 58):
        price, index, amount, _kind, item = struct.unpack_from("<IhhBI", d, off)
        out[index] = [price, amount, item]
    return out


def parse_sold(d):
    """Uma venda: (índice no carrinho, quantidade, zeny) ou None."""
    if len(d) < 18:
        return None
    index, amount, _buyer, _date, zeny = struct.unpack_from("<HHIII", d, 2)
    return index, amount, zeny


def parse_whisper(d):
    """Uma mensagem particular recebida: (quem mandou, texto) ou None. O texto pode vir com o prefixo de idioma do
    cliente ("|00"), que não é parte da mensagem."""
    if len(d) < 33:
        return None
    text = rrf.decode_name(d[33:])
    if len(text) >= 3 and text[0] == "|" and text[1:3].isdigit():
        text = text[3:]
    return rrf.decode_name(d[8:32]), text


class Tracker:
    """Os avisos de um jogo aberto. `events` = [(t em ms da gravação, tipo, dados)], os tipos de EVENTS:
    "sale" dict(item ou None, amount, zeny), "mail" {} e "whisper" dict(who, text). `count` = quantos já houve (a
    lista guarda só os EVENTS_MAX mais novos)."""

    def __init__(self):
        self.shop = {}                # a loja aberta: índice -> [preço, quantidade que resta, item]
        self.events = []
        self.count = 0
        self.sold = 0                 # vendas desta sessão
        self.zeny = 0                 # ...e quanto renderam
        self._mail = [[0, 0]]         # as séries do aviso do Rodex: [fase (t mod período), a última vez]

    def _add(self, t, kind, info):
        self.events.append((t, kind, info))
        self.count += 1
        if len(self.events) > EVENTS_MAX:
            del self.events[:len(self.events) - EVENTS_MAX]

    def since(self, seen):
        """Os acontecimentos depois dos `seen` primeiros (os que ainda estão guardados)."""
        n = self.count - seen
        return self.events[-n:] if n > 0 else []

    def _mail_notice(self, t):
        phase = t % MAIL_PERIOD_MS
        for row in self._mail:
            off = abs(phase - row[0])
            if min(off, MAIL_PERIOD_MS - off) <= MAIL_SLACK_MS and t - row[1] <= MAIL_KEEP * MAIL_PERIOD_MS + MAIL_SLACK_MS:
                row[0], row[1] = phase, t          # a repetição de uma série conhecida
                return
        self._mail = [r for r in self._mail if t - r[1] <= MAIL_KEEP * MAIL_PERIOD_MS + MAIL_SLACK_MS]
        self._mail.append([phase, t])
        if t >= MAIL_QUIET_MS:
            self._add(t, "mail", {})

    def feed(self, t, pid, d):
        if pid == rrf.P_SHOP_MINE:
            self.shop = parse_shop(d)
        elif pid == rrf.P_SHOP_SOLD:
            r = parse_sold(d)
            if r is None:
                return
            index, amount, zeny = r
            row = self.shop.get(index)
            item = None
            if row is not None and row[0] * amount == zeny:
                item = row[2]
                row[1] = max(0, row[1] - amount)
            self.sold += 1
            self.zeny += zeny
            self._add(t, "sale", dict(item=item, amount=amount, zeny=zeny))
        elif pid == rrf.P_MAIL_UNREAD:
            if len(d) > 2 and d[2] == 1:
                self._mail_notice(t)
        elif pid == rrf.P_WHISPER:
            r = parse_whisper(d)
            if r is not None:
                self._add(t, "whisper", dict(who=r[0], text=r[1]))


def fresh(events, base, wall):
    """Dos acontecimentos, os que acabaram de acontecer: `base` = a hora (s) em que a gravação começou (None = não
    se sabe: nenhum), `wall` = agora."""
    if base is None:
        return []
    return [e for e in events if base + e[0] / 1000.0 >= wall - FRESH_S]
