# -*- coding: utf-8 -*-
"""Vigia do jogo: percebe quando ele foi atualizado com o programa aberto e manda ler tudo de novo.

O programa lê as listas do jogo (itens, nomes, tabelas dos sprites) uma vez, quando abre, e guarda. Quem deixava o
programa aberto enquanto o jogo baixava um patch (ou abria o programa no meio do patch) continuava com as listas de
antes até fechar e abrir: os visuais novos não apareciam. Aqui, de tempos em tempos, a data e o tamanho do data.grf e
da lista de itens são comparados com os de quando cada coisa foi lida; mudou e já parou de mudar (duas conferências
iguais: o patch acabou de gravar), tudo é lido de novo em segundo plano.
"""

import os

import analysis
import clientdata
import gamecache
import sprites
import xp

EVERY_MS = 15000              # de quanto em quanto tempo conferir (duas leituras de data de arquivo: não pesa)
VERSION = 0                   # sobe a cada atualização do jogo percebida (as abas refazem o que montaram com ela)
_seen = [None]                # os carimbos da conferência anterior


def info_path(grf):
    return os.path.join(os.path.dirname(grf), "System", "iteminfo_new.lub")


def poll():
    """Uma conferência. True se o jogo mudou e a releitura começou."""
    global VERSION
    names = clientdata.NAMES
    grf = names.loaded_from
    if not grf or names._thread is not None or sprites.LOADER.loading or xp.GEAR.loading:
        return False
    info = info_path(grf)
    try:
        now = [gamecache.stamp(grf), gamecache.stamp(info) if os.path.exists(info) else None]
    except OSError:
        return False                               # arquivo sumiu no meio do patch: espera a próxima
    stable, _seen[0] = now == _seen[0], now
    changed = (names.stale() or gamecache.items_stale(info) or sprites.LOADER.stale() or sprites.MONSTERS.stale())
    if not changed or not stable:
        return False
    gamecache.forget(info)
    analysis._VIEWS.clear()
    names.reload()
    xp.GEAR.reload(info)
    sprites.LOADER.reload()
    sprites.MONSTERS.reload()
    VERSION += 1
    return True
