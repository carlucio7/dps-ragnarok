# -*- coding: utf-8 -*-
"""Resumo da sessão: o cartão que o widget mostra quando a gravação para, com as informações que a pessoa escolheu
na aba Cartões. As contas são as mesmas do widget e da análise (a XP da aba XP, o seu dano do ranking, os itens da aba
Drops), então o cartão bate com o que a pessoa viu durante a sessão.

A gravação parou quando o jogo solta o arquivo dela (o widget pergunta ao Windows quem está com o arquivo aberto),
quando o jogo é fechado ou quando começa outra gravação. Visto ao vivo (2026-11-19): o jogo segura o arquivo do replay
o tempo todo enquanto grava e solta quando a gravação para; então, com o jogo segurando, o arquivo parado não é fim
(personagem parado: o arquivo só cresce com o relógio, que o jogo pede ao servidor a cada 12 s; jogo travado: em 227
gravações, duas ficaram mais de 15 s sem nada, 15,6 s e 11 min 51 s, e o que o servidor mandou entrou de uma vez
depois). Só quando não dá para saber quem está com o arquivo vale a espera de SESSION_END_S sem crescer.
"""

import collections

from i18n import _

# (chave, nome na lista da aba Cartões), na ordem em que aparecem no cartão
FIELDS = [
    ("duration", "Duração e mapa"),
    ("xp", "XP ganha"),
    ("xp_hour", "XP por hora"),
    ("levels", "Níveis que subiu"),
    ("level_now", "Nível agora"),
    ("eta", "Tempo até o próximo nível"),
    ("kills", "Abates"),
    ("quests", "Missões entregues"),
    ("damage", "Seu dano e DPS"),
    ("max_hit", "Maior golpe"),
    ("bosses", "Chefes derrotados"),
    ("deaths", "Mortes"),
    ("crafted", "Itens criados"),
    ("profit", "Lucro estimado"),
    ("craft_fails", "Falhas de criação"),
    ("craft_time", "Tempo criando, comprando e parado"),
    ("picked", "Itens pegos"),
    ("favs", "Favoritos que caíram"),
    ("marked", "Itens marcados que caíram"),
    ("miracle", "Milagre"),
    ("used", "Itens usados"),
]
KEYS = [k for k, _n in FIELDS]
# as da produção (o usuário, 2026-12-06: no cartão da produção, "outros que fazem sentido para a produção como lucro,
# falhas..."): só têm o que dizer numa gravação com criação de itens, e nascem ligadas
PROD_FIELDS = ("crafted", "profit", "craft_fails", "craft_time")
DEFAULT = ["duration", "xp", "levels", "kills", "deaths", "crafted", "profit", "craft_fails", "craft_time", "favs",
           "bosses"]
MIN_MS = 60000                # gravação de menos de 1 min só tem resumo se teve um destes acontecimentos:
SHORT_OK = ("maxlevel", "mvp_card", "cards", "marked", "one_shot", "levelup", "boss",
            "redeemer", "lex", "buffed", "credit", "aoe", "revive", "served",
            "no_elixir")          # ...ou um cartão de classe (uma luta de chefe curta do Cardeal com a Lex a 3 por segundo)
SESSION_END_S = 15.0          # o arquivo parado há isso: a gravação acabou (o mesmo tempo do "Gravando" do rodapé)
NET_MIN_MS = 5 * 60000        # sessão da captura de rede sem acontecimento: só tem resumo com pelo menos isto de jogo
GREEN, RED, WHITE, DIM, GOLD = "#4ade80", "#f87171", "#ffffff", "#a3a8b5", "#fbbf24"
PURPLE, TEAL, BLUE, PINK = "#c084fc", "#2dd4bf", "#60a5fa", "#f472b6"
SKY = "#7dd3fc"               # o "Nível máximo": o azul-claro da aura de nível máximo do jogo
AMBER, FUCHSIA, ORANGE = "#fcd34d", "#f0abfc", "#fb923c"   # Redentor, Chuva de Lex, "Oi, tchau"

# Destaques: o que a sessão teve de especial. O primeiro vira o título do cartão, com o emblema e uma animação curta
# dele (confete, moedinhas, estrelas, brilho, chuva); os outros viram selos embaixo. Cada um pode ser desligado na aba
# Cartões. Os limites saíram de 78 gravações de 10 min ou mais daqui: destaque é o que não acontece toda vez.
# A ordem da lista é a prioridade: com vários na mesma sessão, o primeiro da lista é o título.
# (chave, nome na aba Cartões, quando aparece)
HIGHLIGHTS = [
    ("maxlevel", "Nível máximo", "Chegou ao nível máximo da classe"),
    ("mvp_card", "Carta de MVP", "Caiu uma carta de MVP e você pegou"),
    ("one_shot", "One shot", "Derrubou um chefe com um golpe só"),
    ("cards", "Mão de cartas", "Pegou %d cartas ou mais na gravação"),
    ("levelup", "Subiu de nível", "Subiu um ou mais níveis na gravação"),
    # logo depois do "Subiu de nível": abaixo dele, o "Item marcado" (os itens dos avisos caem em toda gravação de
    # quem caça por eles) ficava sempre com o título, e o "Quase lá" de 91% e 94% era só um selo (2026-11-22)
    ("close", "Quase lá", "Passou de %d%% do nível: falta pouco para subir"),
    # os cartões de classe e de papel (roles.py), com os nomes que o usuário deu (2026-11-22); acima do "Item marcado"
    # (que cai em toda caçada de quem caça por ele): são raros, como o "Oi, tchau"
    ("redeemer", "Redentor", "Absorveu com a Redenção %d vezes a sua vida em dano dos aliados"),
    ("lex", "Chuva de Lex", "Passou de %s Lex Aeterna por segundo numa luta de chefe (no pico de 10 s)"),
    # teste70, em grupo pequeno (o usuário: "O Podem ir e o Quero um aumento são muito rigorosos e exigem grupos
    # grandes"): na luta, todos os aliados de um grupo menor; na caçada, o tempo com o grupo buffado (roles.py)
    ("buffed", "Podem ir", "Numa luta de chefe, %d ou mais aliados (num grupo menor, todos, a partir de %d) com os seus "
                           "buffs em %d%% da luta, em média; ou, numa caçada em grupo, o grupo buffado por %d min "
                           "seguidos (uma rodada de %d buffs diferentes a cada %d min) ou %d rodadas de buff ao todo"),
    ("credit", "Sem mim era Wipe", "Os seus efeitos no chefe (Lex, Pólen, Garra Sombria, Avanço Sísmico, áreas...) "
                                   "renderam boa parte do dano do grupo numa luta"),
    ("aoe", "Oi, tchau", "Derrubou %d monstros ou mais com a mesma skill em 1 s"),
    ("revive", "Quero um aumento", "Trouxe aliados de volta com Ressuscitar %d vezes ou mais (num grupo menor, uma "
                                   "por aliado, a partir de %d)"),
    ("served", "Bem servido", "Ficou com um MVP chegando depois (os outros já tinham dado %d%% do dano), ou deu %d KS "
                              "ou mais: matou monstros que outro jogador começou"),
    ("no_elixir", "Tá fácil pra ninguém", "Acabou um item de cura (elixir, poção...) no meio da luta"),
    ("marked", "Item marcado", "Caiu um item favorito ou marcado nos avisos, e você pegou"),
    # os dois da produção mais especiais (o usuário, teste36) ficam na frente do recorde: o "Falido até amanhã"
    # (investir 500 milhões é raro) e a comemoração de mais de 1600 elixires por minuto
    ("broke", "Falido até amanhã", "Investiu mais de %s de zeny em ingredientes, pelos preços da Bancada (e você no "
                                   "alto de uma montanha de criações)"),
    # o usuário, teste37: "mais de 90 mil Elixires em uma única sessão. Nome: Para amigos e inimigos"
    ("friends_foes", "Para amigos e inimigos", "Criou mais de %s elixires (Dourado, Azul e Vermelho somados) numa "
                                               "sessão"),
    ("potou_lindo", "Potou lindo, potou lindíssimo", "Mais de %s por minuto no Elixir Dourado e de %s no Azul e no "
                                                     "Vermelho (com mais de um, a média dos limites), em %d min de "
                                                     "produção ou mais (%d no Azul e no Vermelho)"),
    ("record", "Recorde pessoal", "Bateu um recorde seu: o maior golpe do personagem, a XP por hora ou os abates por "
                                  "minuto num mapa, ou a média por minuto ou o total de um item na produção"),
    # os da produção (o usuário, teste35: "Quero tudo bem humorado"; os nomes são os dele), do mais raro ao mais comum
    ("mad_scientist", "Cientista louco", "Criou mais de %s Poções X numa sessão (e o Amdarais chora)"),
    ("das_kapital", "Das Kapital", "Lucro estimado de mais de %s de zeny (com os preços de venda da Bancada)"),
    ("bandejao", "Bandejão do personagem", "Criou mais de %s pratos com a Culinária Avançada"),
    # o usuário, teste45: "um outro cartão para quando os ingredientes são uma grande quantidade de plantas, raízes e
    # ervas. O nome pode ser Erva uma vez"
    ("herbs", "Erva uma vez", "Usou mais de %s plantas, raízes e ervas numa sessão de produção (ervas, mudas e "
                              "sementes de planta, raízes, folhas e flores)"),
    ("capital", "Capital Girando", "Investiu mais de %s de zeny em ingredientes, pelos preços da Bancada (acima de %s, "
                                   "vira o Falido até amanhã)"),
    ("ogh", "Era melhor fazer OGH", "Mais de %d falhas de criação numa sessão (o que sai abaixo do máximo conta)"),
    ("mess", "Organizador de bagunça", "A bolsa chegou a %d%% de peso %d vezes ou mais na produção"),
    ("thinker", "Penso, logo só penso mesmo", "Menos de %d%% do tempo de produção criando (em %d min ou mais)"),
    ("potou_fofo", "Potou fofo, potou fofíssimo", "A média por minuto do elixir no vermelho: abaixo de %s no Elixir "
                                                  "Dourado e de %s no Azul e no Vermelho (com mais de um, a média dos "
                                                  "limites), em %d min de produção ou mais (%d no Azul e no "
                                                  "Vermelho)"),
    # o usuário, teste44: "Vamos criar um cartão simples para sessão pouco especiais" / "Dia Comum de trabalho": a
    # sessão de produção sem nenhum outro destaque (antes ficava o resumo genérico, com "Mortes: nenhuma")
    # teste70: e a caçada também (o usuário: "criar uma versão do dia comum de trabalho para farms e ele apareceria
    # quando nada mais fosse atingido")
    ("workday", "Dia comum de trabalho", "Uma sessão de produção ou de caçada que não ganhou nenhum outro cartão: o que "
                                         "você criou ou caçou, e em quanto tempo"),
    ("untouchable", "Intocável", "Levou %d%% da vida em 10 s sem morrer, ou %d vezes a vida numa gravação sem "
                                 "nenhuma morte"),
    ("top_damage", "Maior DPS do grupo", "O seu DPS foi o maior do seu grupo (o mesmo DPS do widget)"),
    ("miracle", "Escravo do Milagre", "O Milagre veio %d vezes ou mais"),
    ("boss", "Caçador de chefes", "Derrotou um ou mais chefes"),
    ("top_hit", "Maior golpe do grupo", "O maior golpe da gravação no seu grupo foi seu"),
    ("kills", "Máquina de abates", "%d abates ou mais"),
    ("picked", "Bolsa cheia", "Pegou %d itens ou mais"),
    ("used", "Gastou bonito", "Usou %d itens ou mais"),
    ("long", "Maratona", "Gravação de %d h ou mais"),
    ("tough", "Sessão difícil", "%d mortes ou mais: um incentivo para a próxima"),
]
HL_KEYS = [k for k, _n, _w in HIGHLIGHTS]
HL_CARDS = 6                  # cartas pegas para "Mão de cartas" (o usuário: "mais de 5 na sessão")
HL_MIRACLES = 2               # Milagres para "Escravo do Milagre" (2 das 78 gravações)
HL_CLOSE_PCT = 85             # "Quase lá": passou disto do nível
HL_KILLS = 1000               # abates para "Máquina de abates"
HL_PICKED = 500               # itens pegos para "Bolsa cheia" (~15% das gravações)
HL_USED = 200                 # itens usados para "Gastou bonito" (~10%)
HL_LONG_H = 2                 # "Maratona" (horas)
HL_TOUGH = 5                  # mortes para o incentivo da "Sessão difícil"
# "Intocável": dano sofrido sem morrer, só em momentos bem incomuns (113 gravações de 5 min ou mais daqui: o pico em
# 10 s passou de 487% da vida em 5% delas; numa gravação inteira sem morte, 120 vidas ou mais em 4 de 67)
HL_TANK_BURST = 500           # % da vida máxima levado em HL_TANK_WINDOW_S, sem morrer nem logo depois
HL_TANK_WINDOW_S = 10
HL_TANK_LIVES = 120           # vezes a vida máxima, numa gravação sem nenhuma morte
HL_ARGS = {"cards": HL_CARDS, "miracle": HL_MIRACLES, "close": HL_CLOSE_PCT, "kills": HL_KILLS, "picked": HL_PICKED,
           "used": HL_USED,
           "long": HL_LONG_H, "tough": HL_TOUGH, "untouchable": (HL_TANK_BURST, HL_TANK_LIVES)}
# os cartões de classe e de papel (roles.found): das versões que o usuário testou (1.14.0-teste2), ficaram as que ele
# aprovou, com os nomes que deu (2026-11-22): Redentor (o Escudo do Guardião), Chuva de Lex (os golpes em dobro, com
# a cruz da Lex caindo na cabeça do chefe), Podem ir (as asas da Competentia), Sem mim era Wipe (o efeito no chefe),
# Oi, tchau (a explosão) e Quero um aumento; e os dois que ele pediu depois: Bem servido e Tá fácil pra ninguém
ROLE_KEYS = ("redeemer", "lex", "buffed", "credit", "aoe", "revive", "served", "no_elixir")
# os cartões da produção (production.session_facts; o usuário, teste35)
PROD_KEYS = ("broke", "friends_foes", "potou_lindo", "mad_scientist", "das_kapital", "bandejao", "capital", "ogh", "mess",
             "thinker", "potou_fofo", "herbs", "workday")
LIME, VIOLET = "#a3e635", "#a78bfa"   # o "Cientista louco" (a Poção X) e o "Era melhor fazer OGH" (Glast Heim)
WOOD = "#d4a373"                      # o "Dia comum de trabalho": a madeira do caixote da cena
HERB = "#6ee7b7"                      # o "Erva uma vez": o verde das folhas
MAD_MOB = 20573                       # o Fantasma de Amdarais (o da Glast Heim Infernal); sem ele, o Amdarais (2476)
RECORD_MIN = 10               # recordes de XP por hora e abates por minuto: com pelo menos isto de caça no mapa (min)
RECORD_KILLS = 50             # ...e pelo menos estes abates lá
MAIN_SHARE = 0.8              # o mapa da caça: com pelo menos isto dos abates (senão, só "e mais N mapas")
SALMON, ICE = "#ff8f7a", "#a5f3fc"   # golpes e dano; o "Intocável"
# o símbolo de cada destaque: no círculo à esquerda do título e no começo do selo
EMBLEMS = {"maxlevel": "⇑", "mvp_card": "♔", "cards": "♠", "marked": "✦", "one_shot": "✊", "levelup": "▲",
           "record": "✪",
           "untouchable": "◆", "top_damage": "♛",
           "miracle": "★", "boss": "♚", "close": "➚", "top_hit": "✸", "kills": "⚔", "picked": "⛁", "used": "⚗",
           "long": "⌛", "tough": "☁",
           "redeemer": "⛨", "lex": "✠", "buffed": "✚", "credit": "⇈", "aoe": "☄", "revive": "☥", "served": "♨",
           "no_elixir": "⚠",
           "mad_scientist": "☣", "broke": "☹", "das_kapital": "$", "bandejao": "☕", "capital": "↻", "ogh": "☠",
           "mess": "⚖", "thinker": "∴", "potou_fofo": "♥", "potou_lindo": "✺", "friends_foes": "☯",
           "workday": "☼", "herbs": "☘"}
# os títulos de cada destaque: um deles, sempre o mesmo para a mesma gravação
TITLES = {
    "maxlevel": ("Nível máximo!", "Chegou ao topo!", "Nível %d!"),
    "mvp_card": ("Carta de MVP!", "Lendária!", "A carta do chefe!"),
    "cards": ("Mão de cartas!", "Baralho cheio!", "Coleção de cartas!"),
    "marked": ("Olha o drop!", "Sorte grande!", "Caiu o que você queria!"),
    "one_shot": ("ONE SHOT!", "Um golpe só!"),
    "levelup": ("Subiu de nível!", "Mais um nível!", "Level up!"),
    "levelups": ("Subiu %d níveis!", "%d níveis de uma vez!"),
    "record": ("Recorde pessoal!", "Novo recorde!"),
    "untouchable": ("Intocável!", "Inquebrável!", "Inabalável!"),
    "top_damage": ("Maior DPS do grupo!", "Carregou o grupo!", "Ninguém bateu mais!"),
    "miracle": ("Escravo do Milagre",),
    "boss": ("Chefe derrotado!", "Chefe no chão!"),
    "bosses": ("Caçador de chefes!", "Chefes no chão!"),
    "close": ("Quase lá!", "Falta pouco!", "Na reta final!"),
    "top_hit": ("Maior golpe do grupo!", "Golpe mais forte do grupo!"),
    "kills": ("Máquina de abates!", "Exterminador!"),
    "picked": ("Bolsa cheia!", "Chuva de itens!"),
    "used": ("Gastou bonito!", "Sem economia!"),
    "long": ("Maratona!", "Que fôlego!"),
    "tough": ("Sessão difícil", "Dia puxado"),
    "redeemer": ("Redentor!", "Escudo do grupo!", "Ninguém passa!"),
    "lex": ("Chuva de Lex!", "Lex Aeterna!", "Dano em dobro!"),
    # os que o usuário batizou têm o nome dele só (2026-11-22)
    "buffed": ("Podem ir!",),
    "credit": ("Sem mim era Wipe!",),
    "aoe": ("Oi, tchau!",),
    "revive": ("Quero um aumento!",),
    "served": ("Bem servido!",),
    "no_elixir": ("Tá fácil pra ninguém",),
    # os da produção, com os nomes que o usuário deu (teste35)
    "mad_scientist": ("Cientista louco",),
    "broke": ("Falido até amanhã",),
    "das_kapital": ("Das Kapital",),
    "bandejao": ("Bandejão do %s",),
    "capital": ("Capital Girando",),
    "ogh": ("Era melhor fazer OGH",),
    "mess": ("Organizador de bagunça",),
    "thinker": ("Penso, logo só penso mesmo",),
    "potou_fofo": ("Potou fofo, potou fofíssimo",),
    "potou_lindo": ("Potou lindo, potou lindíssimo",),
    "friends_foes": ("Para amigos e inimigos",),
    "workday": ("Dia comum de trabalho",),
    "herbs": ("Erva uma vez",),
}
# a animação de cada um. Golpes e dano: a luva de boxe dando vários socos ("jabs") ou, num one shot, um soco só, muito
# forte ("one_punch"); "chase": Porings, Drops, Poporings e Marins fugindo de um jogador; "diamonds": o cartão
# translúcido do "Intocável"; moedinhas: ganhou (pegou muito) caem e se empilham, gastou (usou muito) caem do emblema
# "deck" (Mão de cartas): o Coringa do jogo embaralha e distribui as cartas da sessão (as ilustrações delas) num leque;
# "mvp_card" (Carta de MVP): o cartão escurece, o MVP que deixou a carta cai num facho de luz, a carta sobe girando e
# se revela por cima de tudo, depois desce para o palco com raios dourados, brilho holográfico e fogos
# "maxlevel" (Nível máximo): o cartão escurece, quem grava (o personagem dele, de qualquer classe) aparece num pilar de
# luz, o anjo da subida de nível do jogo sobe dele, o nível rola até o máximo e a aura (os anéis azuis do nível máximo
# do jogo) começa a subir dos pés; depois ele desce para o palco com a aura, as estrelinhas e o anjo de tempos em tempos
FX = {"maxlevel": "maxlevel", "mvp_card": "mvp_card", "cards": "deck", "marked": "lucky", "one_shot": "asura",
      "levelup": "confetti",
      "record": "confetti", "untouchable": "diamonds", "top_damage": "combo", "miracle": "stars", "boss": "boss_down",
      "close": "glow", "top_hit": "heavy", "kills": "chase", "picked": "coins_stack", "used": "coins_down",
      "long": "glow", "tough": "rain",
      "redeemer": "bulwark", "lex": "lex_double", "buffed": "buff_wings", "credit": "credit_boss", "aoe": "aoe_blast",
      "revive": "revive", "served": "served_ks", "no_elixir": "no_elixir",
      # produção: coraçõezinhos no "Potou fofo"; o Amdarais chorando no "Cientista louco" (cena com os desenhos do jogo)
      "mad_scientist": "mad_lab", "broke": "broke_mountain", "das_kapital": "kapital", "bandejao": "canteen",
      "capital": "capital_spin", "ogh": "ogh_kiss", "mess": "mess_bag", "thinker": "thinker",
      "potou_fofo": "fofo_poring",
      # teste36: os elixires sobem como rojões e estouram em fogos; quem grava numa montanha de criações
      "potou_lindo": "elixir_party",
      # teste37: os elixires para os amigos e para os rivais
      "friends_foes": "friends_foes",
      # teste44: o cartão simples da sessão sem outro destaque (o sol atravessa o palco enquanto quem grava cria)
      "workday": "workday",
      # teste45: as plantas brotam do chão e voam para quem grava; a reputação sobe
      "herbs": "herb_tale"}
FX_KINDS = ("confetti", "coins_stack", "coins_down", "stars", "sparkle", "glow", "lucky", "flash", "rain", "jabs",
            "one_punch", "chase", "diamonds", "combo", "heavy", "asura", "boss_down", "deck", "mvp_card", "maxlevel",
            "bulwark", "lex_double", "buff_wings", "credit_boss", "aoe_blast", "revive", "served_ks", "served_mvp",
            "no_elixir", "hearts", "mad_lab", "elixir_party", "broke_mountain", "capital_spin", "kapital", "canteen",
            "ogh_kiss", "mess_bag", "thinker", "fofo_poring", "podium", "friends_foes", "workday", "herb_tale",
            "workday_hunt")
# os cartões de dano são cenas de luta com os desenhos do jogo: "combo" (Maior DPS: uma sequência rápida de golpes, um
# monte de números), "heavy" (Maior golpe: um golpe carregado só, um número grande, o monstro cambaleia) e "asura" (one
# shot: carrega, acerta, o monstro cai e a tela racha). "boss_down" (Chefe derrotado): a luta com o chefe da sessão,
# que cai no golpe final, e o confete. Quem luta é o personagem de quem grava, de qualquer classe (o usuário,
# 2026-11-22), no estilo dela (fight_style): as de punho socam (e o Asura avança com as esferas), as de corpo a corpo
# batem com a arma, as de longe atiram (flechas, balas) e as de magia conjuram (a esfera de magia vai até o monstro).
# Sem o visual (a prévia sem replay aberto), um Mestre (Champion) com soqueira.
FIST_JOBS = {15, 4016, 4038, 4070, 4077, 4106, 4046, 4047, 4048, 4225, 4226, 4238, 4239, 4241, 4243, 4244,
             4262, 4302, 4316}           # e as 4ªs: Inquisidor, Mestre Celestial (e a variante dele)
# de magia: Mago, Bruxo, Sábio, Noviço e Sacerdote (e as trans, baby, 3ªs e 4ªs: Arquimago, Cardeal, Elementalista),
# Espiritualista e Ceifador de Almas, Invocador (Doram), Shiranui e o Senhor das Trevas
MAGIC_JOBS = {2, 4, 8, 9, 16, 4003, 4005, 4009, 4010, 4017, 4025, 4027, 4031, 4032, 4039, 4049, 4052, 4055, 4057,
              4061, 4063, 4067, 4074, 4097, 4099, 4103, 4218, 4220, 4227, 4240, 4242, 4255, 4256, 4261, 4303, 4305,
              4308}
# de longe: Arqueiro, Caçador, Bardo, Odalisca, Justiceiro (e as trans, baby, 3ªs e 4ªs) e a Sentinela Noturna
RANGED_JOBS = {3, 11, 19, 20, 24, 4004, 4012, 4020, 4021, 4026, 4034, 4042, 4043, 4056, 4062, 4068, 4069, 4075,
               4076, 4084, 4085, 4098, 4104, 4105, 4111, 4215, 4228, 4229, 4257, 4263, 4264, 4278, 4306}


def fight_style(job):
    """Como a classe luta na cena de dano: "fist", "magic", "ranged" ou "melee"."""
    if job in FIST_JOBS:
        return "fist"
    if job in MAGIC_JOBS:
        return "magic"
    if job in RANGED_JOBS:
        return "ranged"
    return "melee"


# cartões de classe: (a classe do personagem da prévia, as classes cujo personagem a prévia usa)
ROLE_JOBS = {
    "redeemer": (4258, {14, 4015, 4022, 4037, 4066, 4073, 4082, 4083, 4102, 4110, 4258, 4281}),
    "lex": (4256, {8, 4009, 4031, 4057, 4063, 4099, 4256}),
    "buffed": (4256, {8, 4009, 4031, 4057, 4063, 4099, 4256, 4263, 4264, 4068, 4069, 4075, 4076, 4308}),
    "credit": (4255, {4255, 4254, 4260, 4253, 4261, 4256, 4067, 4074, 4065, 4072, 4058, 4064}),
    "aoe": (4255, None),                  # qualquer classe: o "Oi, tchau" é de quem grava
    "revive": (4256, {8, 4009, 4031, 4057, 4063, 4099, 4256}),
    "served": (4302, None),               # qualquer classe
    "no_elixir": (4302, None),
    "mad_scientist": (4259, None),        # a cena do "Cientista louco": quem grava; sem o visual, uma Cientista
    "potou_lindo": (4259, None),          # a comemoração dos 1600 por minuto
    "broke": (4259, None),                # o "Falido até amanhã" no alto da montanha de criações
    "capital": (4259, None), "das_kapital": (4259, None), "bandejao": (4259, None), "ogh": (4259, None),
    "mess": (4259, None), "thinker": (4259, None), "potou_fofo": (4259, None), "record": (4259, None),
    "friends_foes": (4259, None),
    "workday": (4259, None),
    "herbs": (4259, None),
}


def chosen(cfg):
    """As informações escolhidas, na ordem do cartão."""
    want = cfg.get("session_fields")
    if not isinstance(want, list):
        want = DEFAULT
    return [k for k in KEYS if k in want]


def _names(rows, limit=3):
    """"Carta Stapo ×1, Jubileu ×13" (os primeiros `limit`; o resto vira "+N")."""
    parts = ["%s ×%d" % (name, n) for name, n in rows[:limit]]
    if len(rows) > limit:
        parts.append("+%d" % (len(rows) - limit))
    return ", ".join(parts)


def lines(c, cfg, favs=(), marked=(), skip=()):
    """[(texto, cor)] do resumo da gravação `c`: uma linha por informação escolhida que tem o que dizer (sem chefe
    derrotado, sem favorito que caiu... a linha não aparece). `favs` e `marked`: os itens favoritos e os marcados;
    `skip`: informações que o cartão mostra em outro lugar (a duração vai no subtítulo)."""
    import analysis as an
    import stats
    import xp
    from fmt import dec, dur, full, num, pct_cut
    keys = [k for k in chosen(cfg) if k not in skip]
    est = xp.estimate(c, cfg) if any(k in keys for k in ("xp", "xp_hour", "kills", "quests")) else None
    if est is not None:
        est = xp.party_est(c, cfg, est)          # no grupo com a divisão igual: pelas leituras (teste58)
    me = extra = None
    if any(k in keys for k in ("damage", "max_hit", "deaths")):
        rng, dur_ms = an.scope_range(c, None)
        me = next((p for p in an.players(c, rng, dur_ms) if p["me"]), None)
        extra = an.players_extra(c, rng).get(c.me) or {}
    drops = c.drop_summary() if any(k in keys for k in ("picked", "favs", "marked")) else []
    prod = prod_numbers(c, cfg) if any(k in keys for k in PROD_FIELDS + ("deaths",)) else None
    out = []
    for k in keys:
        if k == "duration":
            where = c.map or c.session.map
            out.append(((_("Gravação de %s em %s") % (dur(c.now), where)) if where else
                        _("Gravação de %s") % dur(c.now), WHITE))
        elif k == "xp" and est and est["xp"]:
            out.append(((_("XP: +%s do nível (%s)") % (dec("%.2f%%" % est["pct"]), num(est["xp"])))
                        if est["pct"] is not None else _("XP: +%s") % num(est["xp"]), WHITE))
        elif k == "xp_hour" and est and est["per_hour"]:
            out.append(((_("XP por hora: %s (%s)") % (dec("%.1f%%" % est["per_hour_pct"]), num(est["per_hour"])))
                        if est["per_hour_pct"] is not None else _("XP por hora: %s") % num(est["per_hour"]), DIM))
        elif k == "levels" and getattr(c, "level_ups", None):
            first, last = c.session.base_level, c.level_ups[-1][1]
            n = len(c.level_ups)
            out.append(((_("Subiu %d níveis: %d → %d") % (n, first, last)) if n > 1 else
                        _("Subiu de nível: %d → %d") % (first, last), GREEN))
        elif k == "level_now":
            pr = xp.progress(c, cfg)
            if pr and pr["pct"] is not None:
                out.append((_("Nível %d · %s") % (pr["level"], dec("%.1f%%" % min(99.9, pct_cut(pr["pct"])))), DIM))
        elif k == "eta":
            eta, _left = xp.time_to_level(c, cfg)
            if eta:
                out.append((_("Próximo nível: %s no ritmo da sessão") % xp.span_text(eta), DIM))
        elif k == "kills" and est and est["kills"]:
            per = est["kills_per_min"]
            out.append(((_("Abates: %d (%s por minuto)") % (est["kills"], dec("%.1f" % per))) if per is not None
                        else _("Abates: %d") % est["kills"], WHITE))
        elif k == "quests" and est and est["quests"]:
            out.append((_("Missões entregues: %d") % len(est["quests"]), DIM))
        elif k == "damage" and me and me["total"]:
            out.append((_("Seu dano: %s · DPS %s") % (num(me["total"]), num(me["dps"])), WHITE))
        elif k == "max_hit" and me and me["max_hit"]:
            out.append((_("Maior golpe: %s") % num(me["max_hit"]), DIM))
        elif k == "bosses":
            ends = getattr(c, "fight_ends", None) or {}
            seen = collections.Counter(c.name_of(key) for key, _t in ends.values())
            if seen:
                out.append((_("Chefes: %s") % _names(seen.most_common()), GOLD))
        elif k == "deaths":
            n = (extra or {}).get("deaths", 0)
            # "Mortes: nenhuma" não diz nada numa sessão de produção sem luta (o usuário, 2026-12-06: "um indicador de
            # mortes que não faz sentido"): lá a linha só sai se ele morreu
            if n or prod is None or fought(c):
                out.append((_("Mortes: %d") % n if n else _("Mortes: nenhuma"), RED if n else GREEN))
        elif k == "crafted" and prod:
            out.append((_("Itens criados: %s (%s por minuto)") % (full(prod["units"]), full(round(prod["avg_on"]))),
                        WHITE))
        elif k == "profit" and prod and prod["priced"]:
            out.append((_("Lucro estimado: %s") % num(prod["profit"]), GREEN if prod["profit"] >= 0 else RED))
        elif k == "craft_fails" and prod:
            nf, tries = prod["fails"], prod["tries"]
            if nf:
                share = "%.0f%%" % (100.0 * nf / tries) if nf * 100 >= tries else "<1%"
                out.append((_("Falhas de criação: %s (%s das tentativas)") % (full(nf), share), DIM))
            else:
                out.append((_("Falhas de criação: nenhuma"), GREEN))
        elif k == "craft_time" and prod and prod["time"]:
            out.append((_("Criando %.0f%% · Comprando %.0f%% · Parado %.0f%%") % prod["time"], DIM))
        elif k == "picked":
            got = [(r["name"], r["mine"]) for r in drops if r["mine"]]
            total = sum(n for _i, n in got)
            if len(got) > 1:
                out.append((_("Itens pegos: %d (%d diferentes)") % (total, len(got)), DIM))
            elif got:
                out.append((_("Itens pegos: %s") % _names(got), DIM))
        elif k == "favs":
            fav = set(favs)
            got = [(r["name"], r["mine"]) for r in drops if r["item"] in fav and r["mine"]]
            if got:
                out.append((_("Favoritos: %s") % _names(got), GOLD))
        elif k == "marked":
            mark = set(marked)
            got = [(r["name"], r["fell"] + r["mvp"]) for r in drops if r["item"] in mark and (r["fell"] or r["mvp"])]
            if got:
                out.append((_("Marcados que caíram: %s") % _names(got), GOLD))
        elif k == "miracle":
            n = len(getattr(c, "miracles", ()) or ())
            if n:
                out.append(((_("Milagre: %d vezes") % n) if n > 1 else _("Milagre: 1 vez"), GOLD))
        elif k == "used":
            used = stats.items_used(c)
            if used:
                out.append((_("Itens usados: %d (%s ×%d)") % (sum(u["n"] for u in used), used[0]["name"],
                                                               used[0]["n"]), DIM))
    return out


def fought(c):
    """Quem grava lutou nesta gravação: bateu em alguma coisa ou apanhou?"""
    me = c.me
    return any((h.src if h.out else h.dst) == me for h in c.hits)


def prod_numbers(c, cfg):
    """Os números da produção para as linhas do resumo (PROD_FIELDS), ou None sem criação: dict(units, avg_on (por
    minuto em produção), profit, priced (tem preço de venda na Bancada?), fails, tries, time ((criando, comprando,
    parado) em %, como a linha do widget; None sem tempo medido))."""
    tr = getattr(c, "prod", None)
    if tr is None or not tr.crafts:
        return None
    import production
    try:
        d = production.summarize(c)
        if not d:
            return None
        f = production.failures(tr)
        gain, priced = production.profit(cfg, c, d)
        ts = d.get("time")
        split = None
        if ts and ts["total"]:
            tot = float(ts["total"])
            craft, buy = ts["parts"]["craft"] / tot, ts["parts"]["buy"] / tot
            split = (100 * craft, 100 * buy, 100 * max(0.0, 1.0 - craft - buy))
        return dict(units=d["total"]["units"], avg_on=d["total"]["avg_on"], profit=gain, priced=priced, fails=f["n"],
                    tries=f["tries"], time=split)
    except Exception:  # noqa: BLE001 - um erro nas contas da produção não leva o resumo junto
        import sys
        import traceback
        traceback.print_exception(*sys.exc_info())
        return None


def hunt_maps(c):
    """[(mapa, abates lá)] da gravação, do mapa com mais abates para o com menos."""
    import bisect
    import xp
    spans = sorted(c.map_spans())
    starts = [st for st, _e, _m in spans]
    per = collections.Counter()
    for r in xp.kills(c)[0]:
        i = bisect.bisect_right(starts, r["t"]) - 1
        m = xp.map_key(spans[i][2]) if i >= 0 else xp.map_key(c.session.map)
        if m:
            per[m] += 1
    return per.most_common()


def place(mapname):
    """O mapa para o resumo: o código, como no /navi (ve_fild07); numa instância ou num mapa sem monstros na lista do
    jogo, o nome dele (Constellation Tower), se o jogo tiver."""
    import xp
    key = xp.map_key(mapname)
    if "@" in (mapname or "") or key not in xp.spawn_table():
        return xp.map_title(key) or key or mapname
    return key


def subtitle(c, cfg):
    """"1:12:40 caçando em ve_fild07" (a duração e o mapa da caça, o com mais abates; sem abates, o último), ou "" se
    a pessoa não escolheu essa informação."""
    from fmt import dur
    if "duration" not in chosen(cfg):
        return ""
    maps = [(m, n) for m, n in hunt_maps(c) if n >= 10]
    if maps:
        text = _("%s caçando em %s") % (dur(c.now), place(maps[0][0]))
        if len(maps) > 1:
            text += _(" e mais %d mapas") % (len(maps) - 1) if len(maps) > 2 else _(" e mais 1 mapa")
        return text
    where = place(c.map or c.session.map)
    return "%s · %s" % (dur(c.now), where) if where else dur(c.now)


def played(c):
    """O personagem jogou nesta sessão: ganhou XP, bateu em alguma coisa ou criou itens?"""
    if any(g[1] > 0 for g in getattr(c, "xp_gains", ()) or ()):
        return True
    prod = getattr(c, "prod", None)
    if prod is not None and prod.crafts:
        return True
    me = c.me
    return any(h.out and h.src == me for h in c.hits)


def net_worth(c, d):
    """A sessão da captura de rede `c` merece o resumo `d` (o que session.card montou)? A gravação do jogo a pessoa
    liga e desliga porque quer; a sessão da rede começa e acaba sozinha a cada entrada e saída de personagem, e
    passar pela cidade, olhar o armazém ou deixar a loja aberta não é sessão para resumir (o usuário, 2026-12-02: o
    resumo "fica o tempo todo aparecendo quando muda de personagem ou para eventos insignificantes"). Vale a que teve
    um acontecimento (os mesmos da gravação curta: chefe, carta, subida de nível, item marcado...), ou a de pelo
    menos NET_MIN_MS em que o personagem jogou (ganhou XP, bateu ou criou)."""
    if any(h.get("key") in SHORT_OK for h in d.get("hl") or ()):
        return True
    return c.now >= NET_MIN_MS and played(c)


def card(c, cfg, favs=(), marked=(), records=None):
    """Tudo o que o cartão mostra: dict(lines, hl (os destaques), sub (a duração e o mapa)). `records`: os recordes
    batidos nesta gravação (update_records; só o widget, no fim da gravação, guarda recordes)."""
    return dict(lines=lines(c, cfg, favs, marked, skip=("duration",)), hl=highlights(c, cfg, favs, records, marked),
                sub=subtitle(c, cfg))


def sample_card(cfg):
    """O cartão de mentira da prévia da aba Cartões (sem gravação aberta)."""
    keys = chosen(cfg)
    return dict(lines=[ln for k, ln in zip(keys, sample_lines(cfg)) if k != "duration"],
                hl=sample_highlights(cfg),
                sub=(_("%s caçando em %s") % ("1:12:40", "ve_fild07")) if "duration" in keys else "")


def sample_card_info(cfg, key):
    """O cartão de exemplo de uma informação, para a prévia da aba Cartões (a pessoa vê como ela fica para escolher se
    quer): as informações escolhidas e mais esta, mesmo desmarcada, com o texto de exemplo. "focus": a posição da
    linha dela em "lines" ("sub" para a duração e o mapa, que vão no subtítulo), que a prévia acende; "focus_off":
    ela está desmarcada (não sai no cartão de verdade)."""
    keys = chosen(cfg)
    demo = _demo()
    card = sample_card(cfg)
    lines, focus = [], None
    for k in KEYS:
        if k == "duration" or (k not in keys and k != key):
            continue
        if k == key:
            focus = len(lines)
        lines.append(demo[k])
    card["lines"] = lines
    if key == "duration":
        card["sub"] = _("%s caçando em %s") % ("1:12:40", "ve_fild07")
        focus = "sub"
    card.update(focus=focus, focus_off=key not in keys)
    return card


def _demo():
    """{informação: (texto, cor)} de mentira, para a prévia e para a coluna Exemplo da aba Cartões."""
    from fmt import full, num
    return {
        "duration": (_("Gravação de %s em %s") % ("1:12:40", "ve_fild07"), WHITE),
        "xp": (_("XP: +%s do nível (%s)") % ("63,12%", "2,9M"), WHITE),
        "xp_hour": (_("XP por hora: %s (%s)") % ("52,1%", "2,4M"), DIM),
        "levels": (_("Subiu de nível: %d → %d") % (96, 97), GREEN),
        "level_now": (_("Nível %d · %s") % (97, "18,4%"), DIM),
        "eta": (_("Próximo nível: %s no ritmo da sessão") % "1 h 34 min", DIM),
        "kills": (_("Abates: %d (%s por minuto)") % (1180, "16,2"), WHITE),
        "quests": (_("Missões entregues: %d") % 4, DIM),
        "damage": (_("Seu dano: %s · DPS %s") % ("38,2M", "9,4K"), WHITE),
        "max_hit": (_("Maior golpe: %s") % "21,3K", DIM),
        "bosses": (_("Chefes: %s") % "Pharaoh ×1", GOLD),
        "deaths": (_("Mortes: nenhuma"), GREEN),
        "crafted": (_("Itens criados: %s (%s por minuto)") % (full(106044), full(1494)), WHITE),
        "profit": (_("Lucro estimado: %s") % num(312e6), GREEN),
        "craft_fails": (_("Falhas de criação: %s (%s das tentativas)") % (full(12), "<1%"), DIM),
        "craft_time": (_("Criando %.0f%% · Comprando %.0f%% · Parado %.0f%%") % (82, 15, 3), DIM),
        "picked": (_("Itens pegos: %d (%d diferentes)") % (412, 17), DIM),
        "favs": (_("Favoritos: %s") % "Carta Stapo ×1, Jubileu ×38", GOLD),
        "marked": (_("Marcados que caíram: %s") % "Carta Stapo ×1", GOLD),
        "miracle": (_("Milagre: %d vezes") % 2, GOLD),
        "used": (_("Itens usados: %d (%s ×%d)") % (803, "Asas de Mosquito", 760), DIM),
    }


def _max_demo():
    """As informações de exemplo do "Nível máximo": a subida do 249 para o 250, com a XP do nível 249 de uma 4ª classe
    (269B; o exemplo comum dizia "Subiu de nível: 96 → 97" e 2,9M embaixo de "Nível 250"), e sem "Nível agora" e
    "Próximo nível", que o cartão de verdade não mostra no nível máximo."""
    demo = _demo()
    demo.update(xp=(_("XP: +%s do nível (%s)") % ("63,12%", "170B"), WHITE),
                xp_hour=(_("XP por hora: %s (%s)") % ("52,1%", "140B"), DIM),
                levels=(_("Subiu de nível: %d → %d") % (249, 250), GREEN))
    for k in ("level_now", "eta"):
        demo.pop(k)
    return demo


def sample_lines(cfg):
    """O resumo de mentira para a prévia da aba Cartões (sem replay aberto), com as informações escolhidas."""
    demo = _demo()
    return [demo[k] for k in chosen(cfg)]


def sample_texts():
    """{informação: texto de exemplo} (a duração mostra como fica no subtítulo)."""
    out = {k: text for k, (text, _c) in _demo().items()}
    out["duration"] = _("%s caçando em %s") % ("1:12:40", "ve_fild07")
    return out


def hl_chosen(cfg):
    """Os destaques ligados (todos, se a pessoa não mexeu)."""
    off = cfg.get("session_hl_off")
    off = set(off) if isinstance(off, list) else set()
    if "card" in off:                       # o antigo "Sorte grande" (carta ou favorito) virou dois
        off |= {"cards", "marked"}
    return [k for k in HL_KEYS if k not in off]


def hl_text(key):
    """(nome, quando aparece) de um destaque, no idioma da pessoa e com o limite dele."""
    for k, name, when in HIGHLIGHTS:
        if k == key:
            when = _(when)
            if k in ROLE_KEYS:
                return _(name), (when % role_args(k)) if "%" in when else when
            if k in PROD_KEYS:
                return _(name), when % prod_args(k)
            return _(name), (when % HL_ARGS[k]) if k in HL_ARGS else when
    return key, ""


def role_args(key):
    """Os limites de um cartão de classe, para o texto da aba Cartões."""
    import roles
    from fmt import dec
    if key == "redeemer":
        return roles.HL_REDEEM_LIVES
    if key == "lex":
        return dec("%g" % roles.HL_LEX_PER_S)
    if key == "buffed":
        return (roles.HL_BUFF_MEMBERS, roles.HL_SMALL_MIN, int(round(100 * roles.HL_BUFF_COVER)),
                roles.HL_ROUND_STREAK_MS // 60000, roles.ROUND_KINDS, roles.HL_ROUND_GAP_MS // 60000, roles.HL_ROUNDS)
    if key == "aoe":
        return roles.HL_MULTI
    if key == "revive":
        return roles.HL_REVIVE, roles.HL_SMALL_MIN
    if key == "served":
        return int(round(100 * roles.HL_LATE_SHARE)), roles.HL_KS
    return ()


def phrase_lines(text, measure, width):
    """A frase do cartão de fim de sessão em até duas linhas que caibam em `width` (`measure`: a largura de um texto
    na fonte dela): numa linha se couber; senão, na troca de frase (". ", "? ", "! ") quando as duas partes cabem
    (o Organizador de bagunça: "Peso em 90%, 10 vezes." / "Já pensou em usar uma calculadora?"); senão, no último
    espaço que cabe."""
    if measure(text) <= width:
        return [text]
    for i, ch in enumerate(text[:-1]):
        if ch in ".?!" and text[i + 1] == " ":
            a, b = text[:i + 1], text[i + 2:]
            if measure(a) <= width and measure(b) <= width:
                return [a, b]
    words = text.split(" ")
    line = ""
    for i, w in enumerate(words):
        trial = (line + " " + w).strip()
        if line and measure(trial) > width:
            return [line, " ".join(words[i:])]
        line = trial
    return [text]


def prod_args(key):
    """Os limites de um cartão da produção, para o texto da aba Cartões."""
    import production as pr
    from fmt import full, num
    return {"mad_scientist": full(pr.CARD_POTION_X), "broke": num(pr.CARD_BROKE), "das_kapital": num(pr.CARD_PROFIT),
            "bandejao": full(pr.CARD_FOOD), "capital": (num(pr.CARD_SPENT), num(pr.CARD_BROKE)),
            "ogh": pr.CARD_FAILS, "mess": (pr.WEIGHT_RED, pr.CARD_HEAVY_N),
            "thinker": (int(round(100 * pr.CARD_THINK)), pr.CARD_SPAN_MS // 60000),
            "potou_fofo": (full(round(pr.fofo_limit({}, 1100005))), full(round(pr.fofo_limit({}, 1100004))),
                           pr.FOFO_MIN, pr.FAST_MIN),
            "potou_lindo": (full(round(pr.party_limit({}, 1100005))), full(round(pr.party_limit({}, 1100004))),
                            pr.FOFO_MIN, pr.FAST_MIN),
            "friends_foes": full(pr.CARD_ELIXIRS), "herbs": full(pr.CARD_HERBS), "workday": ()}[key]


def _seed(c):
    """A mesma semente para a mesma gravação: o título sorteado não muda se o resumo aparecer de novo."""
    import os
    return "%s|%s|%s" % (os.path.basename(getattr(c, "path", None) or ""), c.session.gid,
                         getattr(c.session, "recorded_at", ""))


def _title(seed, key, n=None):
    import random
    text = _(random.Random("%s|%s" % (seed, key)).choice(TITLES[key]))
    return text % n if n is not None and "%" in text else text


def _hl(key, title, chip, color, sub=None, bar=None, fx=None, tag=None, fight=None, deal=None, rise=None,
        scene=None):
    """Um destaque. tag: o número que flutua ao lado do emblema na animação ("+1.412" itens pegos, "−268" usados).
    glass: o cartão fica translúcido (o "Intocável"). fight: a cena de luta dos cartões de dano (fight_of). deal: as
    cartas das cenas de carta (deal_of). rise: a cena do "Nível máximo" (rise_of). scene: a cena dos cartões de
    classe (class_scenes)."""
    return dict(key=key, title=title, chip=EMBLEMS.get(key, "✦") + " " + chip, color=color, emblem=EMBLEMS.get(key),
                fx=FX.get(key) if fx is None else fx, sub=sub, bar=bar, tag=tag, glass=key == "untouchable",
                fight=fight, deal=deal, rise=rise, scene=scene)


def rise_of(look, level):
    """A cena do "Nível máximo": dict(look (o visual de quem grava, de qualquer classe; None = o Mestre), level (o
    nível máximo), prev (o nível de onde o contador rola))."""
    return dict(look=dict(look) if look else None, level=level, prev=level - 1)


def deal_of(cards, n, mob=None, name=None):
    """As cartas de uma cena de carta: dict(cards (ids, as que mais vieram primeiro), n (quantas ao todo), mob (o
    monstro que deixou cair a carta de MVP, para ele aparecer caindo; None sem saber), name (o nome da carta de MVP,
    embaixo dela na revelação))."""
    return dict(cards=list(cards), n=n, mob=mob, name=name)


def one_shots(c):
    """Os abates de um golpe só de quem grava: [(dano, nome, chefe?, golpe)]. O monstro só levou aquele golpe, e o
    golpe foi do tamanho da vida dele na tabela (sem a vida na tabela, vale): assim o oponente do torneio, que some
    "morto" no fim do tempo com a vida de mentira de 2 bilhões, não conta."""
    import meter
    hits_on = collections.defaultdict(list)
    for h in c.hits:
        if h.out and h.dmg > 0:
            hits_on[h.dst_raw].append(h)
    alias = getattr(c, "alias", None) or {}
    bosses = {key for key, _t in (getattr(c, "fight_ends", None) or {}).values()}
    out = []
    for aid, t in c.deaths.items():
        hs = [h for h in hits_on.get(aid, ()) if h.t <= t]
        if len(hs) != 1 or hs[0].src != c.me:
            continue
        e = c.entities.get(aid)
        job = e.job if e is not None else None
        hp = (meter.MONSTERS.get(str(job)) or {}).get("hp") if job else None
        if hp and hs[0].dmg < hp:
            continue
        out.append((hs[0].dmg, c.name_of(aid), alias.get(aid, aid) in bosses, hs[0]))
    return out


def top_target(c):
    """O monstro (id) em que quem grava deu mais dano na gravação, ou None."""
    per = collections.Counter()
    for h in c.hits:
        if h.out and h.src == c.me and h.dmg > 0:
            e = c.entities.get(h.dst_raw)
            if e is not None and e.kind == "mob" and e.job:
                per[e.job] += h.dmg
    return per.most_common(1)[0][0] if per else None


def fight_of(c, hit=None, avg=None, mob=None):
    """O que a cena de luta de um cartão de dano mostra: dict(look (o visual de quem grava, de qualquer classe; None
    = o Mestre), mob (o monstro: o dado, ou o em que quem grava mais bateu), hit (o maior golpe), avg (o golpe
    médio))."""
    sess = c.session
    look = dict(sess.look) if getattr(sess, "look", None) else None
    if look is not None and not look.get("job"):
        look["job"] = getattr(sess, "job", None) or 0
    return dict(look=look, mob=mob if mob is not None else top_target(c), hit=hit, avg=avg)


def _mob_of(c, h):
    e = c.entities.get(h.dst_raw) if h is not None else None
    return e.job if e is not None and e.kind == "mob" else None


def tank(c, window_s=HL_TANK_WINDOW_S):
    """O dano que quem grava levou: (o maior em `window_s` segundos sem morrer nem 5 s depois, em % da vida máxima;
    o total, em vidas; as mortes), ou None sem saber a vida máxima."""
    import statistics
    maxes = [m for _t, _h, m in (getattr(c, "hp_log", None) or {}).get(c.me, []) if m]
    life = statistics.median(maxes) if maxes else (getattr(c, "max_hp_seen", None) or {}).get(c.me)
    if not life:
        return None
    hits = sorted((h.t, h.dmg) for h in c.hits if not h.out and h.dst == c.me and h.dmg > 0)
    deaths = sorted(t for t, aid in c.death_log if aid == c.me)
    best = acc = 0
    j = 0
    win = window_s * 1000
    for t, d in hits:
        acc += d
        while hits[j][0] < t - win:
            acc -= hits[j][1]
            j += 1
        if not any(hits[j][0] <= dt <= t + 5000 for dt in deaths):
            best = max(best, acc)
    return 100.0 * best / life, sum(d for _t, d in hits) / float(life), len(deaths)


def _map_pace(c, cfg, mapname):
    """(XP por hora, abates por minuto de quem grava ou None) dos abates no mapa, pelo tempo de caça lá (as pausas
    longas ficam de fora), ou None com menos de RECORD_MIN de caça ou RECORD_KILLS abates. Os abates por minuto são os
    de quem grava: os do grupo na divisão igual dão XP, mas não são dele (teste70)."""
    import xp
    rows = xp.estimate(c, cfg)["rows"]
    total = active = 0.0
    n = mine = 0
    spans = sorted(c.map_spans())
    for i, (st, en, m) in enumerate(spans):
        if xp.map_key(m) != mapname:
            continue
        en = min(en if en else c.now, spans[i + 1][0] if i + 1 < len(spans) else c.now, c.now)
        here = [r for r in rows if st <= r["t"] <= en]
        if not here or en - st < 60000:
            continue
        total += sum(r.get("total") or 0.0 for r in here)
        n += len(here)
        mine += sum(1 for r in here if r.get("part", 1) > 0)
        active += xp.active_ms(c, (st, en))
    if n < RECORD_KILLS or active < RECORD_MIN * 60000:
        return None
    return total * 3600000.0 / active, (mine * 60000.0 / active) if mine >= RECORD_KILLS else None


def update_records(c, cfg):
    """Compara a gravação com os recordes do personagem e guarda os novos em cfg["session_records"]. Devolve os
    batidos: [(tipo "hit" | "xph" | "kpm" | "prate" | "ptotal", valor, o recorde de antes, mapa ou item)]. A primeira
    gravação de um personagem (ou de um mapa, ou de um item) só marca o valor, sem festa, e só conta como recorde
    passar o melhor de um dia anterior (o usuário, teste45/46: bater uma gravação do mesmo dia só guarda o número). A
    mesma gravação contada de novo compara com o recorde de antes dela."""
    import analysis as an
    import os
    recs = cfg.setdefault("session_records", {})
    mine = recs.setdefault(str(c.session.gid or 0), {})
    me = os.path.basename(getattr(c, "path", None) or "") + "|%s" % (getattr(c.session, "recorded_at", ""),)
    found = []
    rng, dur_ms = an.scope_range(c, None)
    row = next((p for p in an.players(c, rng, dur_ms) if p["me"]), None)
    values = []
    if row and row["max_hit"]:
        values.append(("hit", "hit", float(row["max_hit"]), None))
    maps = hunt_maps(c)
    total = sum(n for _m, n in maps)
    if maps and total and maps[0][1] >= MAIN_SHARE * total:
        pace = _map_pace(c, cfg, maps[0][0])
        if pace:
            values.append(("xph", "xph:" + maps[0][0], pace[0], maps[0][0]))
            if pace[1] is not None:
                values.append(("kpm", "kpm:" + maps[0][0], pace[1], maps[0][0]))
    prod = getattr(c, "prod", None)
    if prod is not None and prod.crafts:        # a produção: a média por minuto e o total de cada item (teste35)
        import production
        for it in (production.summarize(c) or {}).get("items", []):
            if it["minutes_on"] >= production.min_minutes(it["id"]):   # 10 min (5 no Azul e no Vermelho): um teste
                values += [("prate", "prate:%d" % it["id"], float(it["avg_on"]), it["name"]),
                           ("ptotal", "ptotal:%d" % it["id"], float(it["total"]), it["name"])]
    import time
    day = rec_day(getattr(c.session, "recorded_at", "")) or time.strftime("%Y-%m-%d")
    for kind, key, value, where in values:
        old = mine.get(key)
        if not isinstance(old, dict):
            mine[key] = dict(v=value, by=me, prev=None, day=day, prev_day=None)
            continue
        same = old.get("by") == me
        base = old.get("prev") if same else old.get("v")
        # o dia do recorde de antes: guardado junto (desde o teste45) ou tirado do "by" dele (que traz o recorded_at)
        base_day = old.get("prev_day") if same else (old.get("day") or rec_day((old.get("by") or "").rsplit("|", 1)[-1]))
        if same:
            old["v"] = max(value, old.get("v") or 0)
        elif value > (old.get("v") or 0):
            mine[key] = dict(v=value, by=me, prev=old.get("v"), day=day, prev_day=base_day)
        # só comemora contra um recorde de outro dia (o usuário, teste45, na produção: "esse cartão só deveria aparecer
        # comparativamente a outro dia. Nunca pela primeira vez"; teste46, "Na caça também"): bater uma gravação do
        # mesmo dia só guarda o número
        if base_day is None or base_day >= day:
            continue
        if base is not None and value > base * 1.0001:
            found.append((kind, value, base, where))
    return found


def rec_day(stamp):
    """O dia (aaaa-mm-dd) de uma gravação pelo recorded_at dela ((2026, 11, 27, 16, 15, 1), "2026-11-27 16:15"...);
    None se não der para saber."""
    import re
    m = re.search(r"(\d{4})\D{1,3}(\d{1,2})\D{1,3}(\d{1,2})", "%s" % (stamp,))
    return "%s-%02d-%02d" % (m.group(1), int(m.group(2)), int(m.group(3))) if m else None


def highlights(c, cfg, favs=(), records=None, marked=()):
    """Os destaques da gravação `c`, do mais importante para o menos: [dict(key, title, chip, color, emblem, fx, sub,
    bar)]. title: o título do cartão quando é o primeiro; chip: o texto curto do selo; fx: a animação; sub: a frase
    dele; bar: o % do nível (a barra do "Quase lá"). `records`: os recordes batidos (update_records). `favs` e
    `marked`: os itens favoritos e os marcados nos avisos (o "Item marcado"). Só os ligados na aba Cartões."""
    import analysis as an
    import itemkind
    import stats
    import xp
    from fmt import dec, dur, full, num
    want = set(hl_chosen(cfg))
    seed = _seed(c)
    got = {}
    drops = c.drop_summary() if want & {"mvp_card", "cards", "marked", "picked"} else []
    mine = [r for r in drops if r["mine"]]
    kinds = {r["item"]: itemkind.kind(r["item"], r["name"]) for r in mine}
    mvp_cards = [r for r in mine if kinds[r["item"]] == "mvpcard"]
    cards = sorted((r for r in mine if kinds[r["item"]] in ("card", "mvpcard")), key=lambda r: -r["mine"])
    if "mvp_card" in want and mvp_cards:
        first = mvp_cards[0]
        n = sum(r["mine"] for r in mvp_cards)
        # quem deixou a carta cair (o MVP), para a cena: o monstro do drop que você pegou
        mob = next((d["mob_ent"].job for d in c.drops if d["item"] == first["item"] and d["mine"]
                    and d.get("mob_ent") is not None), None)
        got["mvp_card"] = _hl("mvp_card", _title(seed, "mvp_card"), first["name"] + ((" +%d" % (n - 1)) if n > 1 else ""),
                              GOLD, sub=_("Caiu e você pegou: %s") % _names([(r["name"], r["mine"]) for r in mvp_cards], 2),
                              deal=deal_of([r["item"] for r in mvp_cards], n, mob, first["name"]))
    n_cards = sum(r["mine"] for r in cards)
    if "cards" in want and n_cards >= HL_CARDS:
        got["cards"] = _hl("cards", _title(seed, "cards"), _("%d cartas") % n_cards, PURPLE,
                           sub=_("Mais vieram: %s") % _names([(r["name"], r["mine"]) for r in cards], 2),
                           deal=deal_of([r["item"] for r in cards for _i in range(min(r["mine"], 3))], n_cards))
    wanted = set(favs) | set(marked)
    marked_got = [r for r in mine if r["item"] in wanted]
    if "marked" in want and marked_got:
        n = sum(r["mine"] for r in marked_got)
        got["marked"] = _hl("marked", _title(seed, "marked"), marked_got[0]["name"] + ((" +%d" % (n - 1)) if n > 1 else ""),
                            TEAL, sub=_("Caiu e você pegou: %s") % _names([(r["name"], r["mine"]) for r in marked_got], 2))
    shots = one_shots(c) if want & {"one_shot", "top_hit", "record"} else []
    boss_shots = sorted((x for x in shots if x[2]), key=lambda x: -x[0])
    if "one_shot" in want and boss_shots:
        dmg, name, _b, h1 = boss_shots[0]
        got["one_shot"] = _hl("one_shot", _title(seed, "one_shot"), _("%s com um golpe") % name, SALMON,
                              sub=_("%s caiu com um golpe só: %s") % (name, num(dmg)),
                              fight=fight_of(c, hit=dmg, mob=_mob_of(c, h1)))
    ups = getattr(c, "level_ups", None) or []
    top = xp.max_level(getattr(c.session, "job", None)) if ups else None
    peak = next((lv for _t, lv in ups if top and lv >= top), None)
    if "maxlevel" in want and peak:
        got["maxlevel"] = _hl("maxlevel", _title(seed, "maxlevel", peak), _("Nível %d") % peak, SKY,
                              sub=_("Chegou ao nível %d, o máximo da classe") % peak,
                              rise=rise_of(getattr(c.session, "look", None), peak))
    if "levelup" in want and ups and "maxlevel" not in got:      # o "Nível máximo" já diz que subiu
        first, last = c.session.base_level, ups[-1][1]
        got["levelup"] = _hl("levelup", _title(seed, "levelup") if len(ups) == 1 else _title(seed, "levelups", len(ups)),
                             "%d → %d" % (first, last), GREEN,
                             sub=_("Do nível %d ao %d em %s") % (first, last, dur(c.now)))
    if "record" in want and records:
        kind, value, before, where = records[0]
        if kind == "hit":
            chip, sub = _("recorde de golpe"), _("Seu maior golpe com este personagem: %s (antes, %s)") % (
                num(value), num(before))
        elif kind == "xph":
            chip, sub = _("recorde de XP/h"), _("Sua melhor XP por hora em %s: %s (antes, %s)") % (
                where, num(value), num(before))
        elif kind in ("prate", "ptotal"):           # a produção: com um item só, cabe a piada
            one = len({x[1] for x in c.prod.crafts if not x[5]}) == 1
            if kind == "prate":
                chip = _("recorde: %s/min") % full(round(value))
                sub = (_("%s/min (antes, %s). Chamem o Guinness!") % (full(round(value)), full(round(before)))
                       if one else _("%s/min de %s (antes, %s)") % (full(round(value)), where, full(round(before))))
            else:
                chip = _("recorde de produção")
                sub = (_("Total %s (antes, %s). A macro quer aumento.") % (full(value), full(before)) if one
                       else _("%s de %s (antes, %s)") % (full(value), where, full(before)))
        else:
            chip, sub = _("recorde de abates/min"), _("Seus abates por minuto em %s: %s (antes, %s)") % (
                where, dec("%.1f" % value), dec("%.1f" % before))
        if len(records) > 1:
            chip += " +%d" % (len(records) - 1)
        if kind in ("prate", "ptotal"):          # a produção: o pódio com o troféu (o padrão das cenas da produção)
            got["record"] = _hl("record", _title(seed, "record"), chip, GOLD, sub=sub, fx="podium",
                                scene=prod_scene(c, "record", value=int(round(value))))
        elif kind == "hit":                     # recorde de golpe: salmão e o golpe carregado (Asura se foi um one shot)
            one = next((x for x in shots if x[0] >= value), None)
            got["record"] = _hl("record", _title(seed, "record"), chip, SALMON, sub=sub,
                                fx="asura" if one else "heavy",
                                fight=fight_of(c, hit=value, mob=_mob_of(c, one[3]) if one else None))
        else:
            got["record"] = _hl("record", _title(seed, "record"), chip, GOLD, sub=sub)
    # os da produção (production.session_facts: contas feitas uma vez, quando a gravação acaba)
    facts = None
    asked_prod = want.intersection(PROD_KEYS)
    if asked_prod and getattr(c, "prod", None) is not None and c.prod.crafts:
        import production
        try:
            facts = production.session_facts(c, cfg)
        except Exception:  # noqa: BLE001 - um erro nos cartões da produção não leva o resumo junto
            import sys
            import traceback
            traceback.print_exception(*sys.exc_info())
            facts = None
        if facts:
            got.update(prod_hls(c, facts, asked_prod, seed))
    # os cartões de classe e de papel (roles.py)
    asked = want.intersection(ROLE_KEYS)
    if asked:
        import roles
        try:
            found = roles.found(c, asked)
        except Exception:  # noqa: BLE001 - um erro nos cartões de classe não leva o resumo junto
            import sys
            import traceback
            traceback.print_exception(*sys.exc_info())
            found = {}
        for key, data in found.items():
            got[key] = role_hl(c, key, data, seed)
    if "untouchable" in want:
        tk_ = tank(c)
        if tk_ and (tk_[0] >= HL_TANK_BURST or (tk_[2] == 0 and tk_[1] >= HL_TANK_LIVES)):
            burst, lives, _deaths = tk_
            if burst >= HL_TANK_BURST:
                sub = _("Levou %s da sua vida em %d s e não caiu") % (dec("%.0f%%" % burst), HL_TANK_WINDOW_S)
                chip = _("%s da vida em %d s") % (dec("%.0f%%" % burst), HL_TANK_WINDOW_S)
            else:
                sub = _("Levou %s vezes a sua vida nesta gravação e não morreu nenhuma vez") % dec("%.0f" % lives)
                chip = _("%s vidas sem morrer") % dec("%.0f" % lives)
            got["untouchable"] = _hl("untouchable", _title(seed, "untouchable"), chip, ICE, sub=sub)
    if want & {"top_damage", "top_hit"}:
        rng, dur_ms = an.scope_range(c, None)
        grp = [r for r in an.players(c, rng, dur_ms) if (r["me"] or r["party"]) and r["total"] > 0]
        me = next((r for r in grp if r["me"]), None)
        if me is not None and len(grp) >= 2:
            others = [r for r in grp if not r["me"]]
            rate = "adps" if cfg.get("rate") == "active" else "dps"     # o mesmo DPS que o widget mostra
            if "top_damage" in want and me[rate] > max(r[rate] for r in others):
                landed = max(1, (me["hits"] or 0) - (me["misses"] or 0))
                got["top_damage"] = _hl("top_damage", _title(seed, "top_damage"), _("1º no DPS entre %d") % len(grp),
                                        SALMON, sub=_("DPS %s · %s do dano do grupo de %d") % (
                                            num(me[rate]),
                                            dec("%.0f%%" % (100 * me["total"] / float(sum(r["total"] for r in grp)))),
                                            len(grp)),
                                        fight=fight_of(c, hit=me["max_hit"], avg=me["total"] / float(landed)))
            if "top_hit" in want and me["max_hit"] > max(r["max_hit"] for r in others):
                one = next((x for x in shots if x[0] >= me["max_hit"]), None)
                got["top_hit"] = _hl("top_hit", _title(seed, "top_hit"), _("maior golpe: %s") % num(me["max_hit"]),
                                     SALMON, fx="asura" if one else "heavy",
                                     fight=fight_of(c, hit=me["max_hit"], mob=_mob_of(c, one[3]) if one else None),
                                     sub=(_("%s de um golpe só: %s nem viu") % (num(me["max_hit"]), one[1])) if one
                                     else _("%s: ninguém do grupo bateu mais forte") % num(me["max_hit"]))
    n = len(getattr(c, "miracles", ()) or ())
    if "miracle" in want and n >= HL_MIRACLES:
        got["miracle"] = _hl("miracle", _title(seed, "miracle"), _("%d Milagres") % n, PURPLE,
                             sub=_("O Milagre veio %d vezes nesta gravação") % n)
    if "boss" in want:
        ends = getattr(c, "fight_ends", None) or {}
        keys = {key for key, _t in ends.values()}
        if keys:
            # só os chefes em que quem grava, o grupo dele ou as invocações dele bateram: o MVP que outro grupo matou
            # na tela não foi "derrotado" por quem grava (a revisão dos cartões, teste48)
            gid = getattr(c.session, "gid", None)
            ours = set()
            for h in c.hits:
                if h.out and h.dmg > 0 and (h.dst in keys or h.dst_raw in keys) and h.dst not in ours                         and (c.in_party(h.src) or (gid and c.owner_of(h.src) == gid)):
                    ours.update((h.dst, h.dst_raw))
            ends = {k: v for k, v in ends.items() if v[0] in ours}
        seen = collections.Counter(c.name_of(key) for key, _t in ends.values())
        if seen:
            total = sum(seen.values())
            last = max(ends.values(), key=lambda kt: kt[1])[0]          # a cena usa o último chefe derrotado
            e = c.entities.get(last)
            # os números da cena: o maior golpe e o golpe médio de quem grava nesse chefe (sem golpe dele, os do grupo)
            on = [h for h in c.hits if h.out and h.dmg > 0 and last in (h.dst, h.dst_raw)]
            dmg = [h.dmg for h in on if h.src == c.me] or [h.dmg for h in on]
            got["boss"] = _hl("boss", _title(seed, "bosses" if total > 1 else "boss"),
                              (_("%d chefes") % total) if total > 1 else seen.most_common(1)[0][0], GOLD,
                              sub=_names(seen.most_common()) if total > 1 else None,
                              fight=fight_of(c, hit=max(dmg) if dmg else None,
                                             avg=sum(dmg) / float(len(dmg)) if dmg else None,
                                             mob=e.job if e is not None else None))
    if "close" in want:
        pr = xp.progress(c, cfg)
        if pr and pr["pct"] is not None and HL_CLOSE_PCT <= pr["pct"] < 100:
            left = 100.0 - pr["pct"]
            eta, _rest = xp.time_to_level(c, cfg)
            sub = (_("Faltam só %s para o nível %d: uns %s no ritmo de hoje") % (dec("%.1f%%" % left), pr["level"] + 1,
                                                                               xp.span_text(eta))) if eta else \
                _("Faltam só %s para o nível %d") % (dec("%.1f%%" % left), pr["level"] + 1)
            got["close"] = _hl("close", _title(seed, "close"), _("faltam %s") % dec("%.1f%%" % left), TEAL, sub=sub,
                               bar=pr["pct"])
    if "kills" in want:
        # só os abates de quem grava: na divisão igual do grupo os dos outros também dão XP, mas não são dele (o
        # usuário, teste70: o cartão de abates apareceu para o Cardeal que só buffava, "quem matou foi o mestre
        # celestial")
        n_own, per = own_kills(c, cfg)
        if n_own >= HL_KILLS:
            got["kills"] = _hl("kills", _title(seed, "kills"), _("%s abates") % full(n_own), BLUE,
                               sub=(_("%s por minuto, em média") % dec("%.1f" % per)) if per else None)
    if "picked" in want:
        picked = [(r["name"], r["mine"]) for r in drops if r["mine"]]
        total = sum(k for _n, k in picked)
        if total >= HL_PICKED:
            picked.sort(key=lambda x: -x[1])
            got["picked"] = _hl("picked", _title(seed, "picked"), _("%s itens pegos") % full(total), GOLD,
                                sub=_("Mais pegos: %s") % _names(picked, 2), tag="+" + full(total))
    if "used" in want:
        used = stats.items_used(c)
        total = sum(u["n"] for u in used)
        if total >= HL_USED:
            got["used"] = _hl("used", _title(seed, "used"), _("%s itens usados") % full(total), GOLD,
                              sub=_("Mais usados: %s") % _names([(u["name"], u["n"]) for u in used], 2),
                              tag="−" + full(total))
    deaths = None
    if "tough" in want:
        rng, _d = an.scope_range(c, None)
        deaths = (an.players_extra(c, rng).get(c.me) or {}).get("deaths", 0)
    if "long" in want and c.now >= HL_LONG_H * 3600000:
        got["long"] = _hl("long", _title(seed, "long"), dur(c.now), BLUE, sub=_("%s gravando") % dur(c.now))
    if "tough" in want and deaths is not None and deaths >= HL_TOUGH:
        got["tough"] = _hl("tough", _title(seed, "tough"), _("%d mortes") % deaths, BLUE,
                           sub=_("%d mortes, mas você seguiu até o fim. Na próxima vai!") % deaths)
    # o "Dia comum de trabalho" (o usuário, teste44: "Vamos criar um cartão simples para sessão pouco especiais"): a
    # sessão de produção sem nenhum outro destaque ganha um cartão dela, no lugar do resumo genérico
    if "workday" in want and not got and facts:
        got["workday"] = workday_hl(c, facts, seed)
    elif "workday" in want and not got:
        hw = hunt_workday_hl(c, cfg, seed)      # a caçada sem nenhum outro destaque (teste70)
        if hw is not None:
            got["workday"] = hw
    return [got[k] for k in HL_KEYS if k in got]


def _pct(v):
    from fmt import dec
    return dec("%.0f%%" % (100.0 * v))


def mad_scene(c, n):
    """A cena do "Cientista louco": quem grava (o personagem dele), as Poções X e o Fantasma de Amdarais chorando."""
    import production
    look = dict(c.session.look) if getattr(c.session, "look", None) else None
    job = getattr(c.session, "job", None) or ROLE_JOBS["mad_scientist"][0]
    if look is not None and not look.get("job"):
        look["job"] = job
    return dict(look=look, job=job, mob=MAD_MOB, item=production.POTION_X, n=n)


def prod_scene(c, key, **extra):
    """A cena de um cartão da produção com quem grava (o personagem dele; sem o visual, uma Cientista)."""
    look = dict(c.session.look) if getattr(c.session, "look", None) else None
    job = getattr(c.session, "job", None) or ROLE_JOBS[key][0]
    if look is not None and not look.get("job"):
        look["job"] = job
    return dict(look=look, job=job, **extra)


def prod_hls(c, f, want, seed):
    """Os destaques da produção com os números de production.session_facts `f` (só os de `want`), bem-humorados (o
    usuário, teste35). As frases são curtas para caber numa linha do cartão (a piada vem no fim)."""
    import production as pr
    from fmt import full, num
    out = {}
    n = f["potion_x"]
    if "mad_scientist" in want and n > pr.CARD_POTION_X:
        out["mad_scientist"] = _hl("mad_scientist", _title(seed, "mad_scientist"), _("%s Poções X") % full(n), LIME,
                                   sub=_("%s Poções X. O Amdarais já está chorando.") % full(n), scene=mad_scene(c, n))
    # o investido em ingredientes pela tabela de preços (a Bancada), venha o material de onde vier; sem a conta, o
    # gasto na loja
    money = f["invested"] if f.get("invested") is not None else f["spent"]
    if "broke" in want and money > pr.CARD_BROKE:     # quem grava no alto da montanha do que criou
        out["broke"] = _hl("broke", _title(seed, "broke"), _("%s em ingredientes") % num(money), RED,
                           sub=_("%s investidos. Hoje a janta é miojo.") % num(money),
                           scene=prod_scene(c, "broke", items=list(f.get("top_items") or []), spent=money))
    n_el = f.get("elixirs") or 0
    if "friends_foes" in want and n_el > pr.CARD_ELIXIRS:   # elixir para a guilda e para a rival
        out["friends_foes"] = _hl("friends_foes", _title(seed, "friends_foes"), _("%s elixires") % full(n_el), SKY,
                                  sub=_("%s elixires: dá para a guilda e para a rival.") % full(n_el),
                                  scene=prod_scene(c, "friends_foes",
                                                   items=list((f.get("elixir") or {}).get("items") or []), n=n_el))
    if "capital" in want and "broke" not in out and money > pr.CARD_SPENT:   # as moedas girando em volta de quem grava
        out["capital"] = _hl("capital", _title(seed, "capital"), _("%s em ingredientes") % num(money), AMBER,
                             sub=_("%s girando na produção. A economia agradece.") % num(money),
                             scene=prod_scene(c, "capital", items=list(f.get("top_mats") or []), label=num(money)))
    gain = f["profit"]
    if "das_kapital" in want and f["priced"] and gain > pr.CARD_PROFIT:
        out["das_kapital"] = _hl("das_kapital", _title(seed, "das_kapital"), _("+%s de lucro") % num(gain), GREEN,
                                 sub=_("Lucro de %s. Marx faria um livro sobre você.") % num(gain),
                                 scene=prod_scene(c, "das_kapital", profit=gain))
    if "bandejao" in want and f["food"] > pr.CARD_FOOD:   # o balcão cheio de pratos e a fila de famintos
        out["bandejao"] = _hl("bandejao", _title(seed, "bandejao", c.name_of(c.me)), _("%s pratos") % full(f["food"]),
                              ORANGE, sub=_("%s pratos. Hoje o bandejão é por sua conta.") % full(f["food"]),
                              scene=prod_scene(c, "bandejao", items=list(f.get("food_items") or []),
                                               n=full(f["food"])))
    n_hb = f.get("herbs") or 0
    if "herbs" in want and n_hb > pr.CARD_HERBS:        # as plantas brotando e a reputação subindo
        out["herbs"] = _hl("herbs", _title(seed, "herbs"), _("%s plantas") % full(n_hb), HERB,
                           sub=_("%s plantas, raízes e ervas. Espero que tenha upado reputação.") % full(n_hb),
                           # ao fundo, o líder da tribo que vende essas plantas, com o sorrisinho maroto (teste47)
                           scene=prod_scene(c, "herbs", items=list(f.get("herb_items") or []), n=n_hb,
                                            mob=pr.GOBLIN_LEADER if f.get("herb_tribe") == "goblin" else pr.ORC_LORD))
    if "ogh" in want and f["fails"] > pr.CARD_FAILS:     # o Amdarais mandando beijinho
        out["ogh"] = _hl("ogh", _title(seed, "ogh"), _("%s falhas") % full(f["fails"]), VIOLET,
                         sub=_("%s falhas. Glast Heim estava logo ali, sabia?") % full(f["fails"]),
                         scene=prod_scene(c, "ogh", mob=MAD_MOB))
    if "mess" in want and f["heavy"] >= pr.CARD_HEAVY_N:   # a bolsa transbordando
        out["mess"] = _hl("mess", _title(seed, "mess"), _("%d vezes em %d%%") % (f["heavy"], pr.WEIGHT_RED), TEAL,
                          # a frase do usuário (teste38), com a regra na frente (teste39: "não aparecendo a regra
                          # dele. Por exemplo Peso em 90% 10 vezes")
                          sub=_("Peso em %d%%, %d vezes. Já pensou em usar uma calculadora?")
                          % (pr.WEIGHT_RED, f["heavy"]),
                          scene=prod_scene(c, "mess", items=list((f.get("top_items") or [])[:2])
                                           + list((f.get("top_mats") or [])[:1])))
    share = f["craft_share"]
    if "thinker" in want and share is not None and f["span"] >= pr.CARD_SPAN_MS and share < pr.CARD_THINK:
        out["thinker"] = _hl("thinker", _title(seed, "thinker"), _("%s criando") % _pct(share), BLUE,
                             sub=_("Só %s do tempo criando. O resto foi filosofia.") % _pct(share),
                             scene=prod_scene(c, "thinker", items=list((f.get("top_items") or [])[:1]), share=share,
                                              label=_("%s criando") % _pct(share)))
    el = f.get("elixir")
    if ("potou_lindo" in want and el and el.get("top") and el["minutes"] >= el.get("need", pr.FOFO_MIN)
            and el["rate"] > el["top"]):            # a comemoração: os elixires viram fogos de artifício
        rate = full(round(el["rate"]))
        out["potou_lindo"] = _hl("potou_lindo", _title(seed, "potou_lindo"), _("%s/min") % rate, GOLD,
                                 sub=_("%s/min. Os NPCs já pedem autógrafo.") % rate,
                                 scene=prod_scene(c, "potou_lindo", items=list(el.get("items") or []), rate=rate))
    if "potou_fofo" in want and el and el["minutes"] >= el.get("need", pr.FOFO_MIN) and el["rate"] < el["limit"]:
        rate = full(round(el["rate"]))
        out["potou_fofo"] = _hl("potou_fofo", _title(seed, "potou_fofo"), _("%s/min") % rate, PINK,
                                sub=_("%s/min, cada um feito com carinho (meta: %s)") % (rate, full(round(el["limit"]))),
                                scene=prod_scene(c, "potou_fofo", mob=1002, items=list(el.get("items") or []),
                                                 rate=rate))
    return out


def own_kills(c, cfg, rng=None):
    """(abates de quem grava, por minuto ou None): os abates com golpe dele (ou do homúnculo dele). Na divisão igual
    do grupo os abates dos outros membros também dão XP (a aba XP e a linha "Abates" contam todos), mas não são dele
    (o usuário, teste70: o Cardeal que só buffou ganhou o cartão de abates pelos do Mestre Celestial)."""
    import xp
    est = xp.estimate(c, cfg, rng)
    n = sum(1 for r in est["rows"] if r.get("part", 1) > 0)
    span = est.get("span")
    return n, (n * 60000.0 / span if span and span > 60000 else None)


WORK_MIN_MS = 10 * 60000      # o "Dia comum de trabalho" da caçada: gravação de pelo menos 10 min...
WORK_MIN_KILLS = 50           # ...com pelo menos estes abates com XP (os do grupo, na divisão igual, contam)


def hunt_workday_hl(c, cfg, seed):
    """O "Dia comum de trabalho" da caçada (o usuário, teste70: "criar uma versão do dia comum de trabalho para farms e
    ele apareceria quando nada mais fosse atingido"): os abates, a XP e o tempo, com quem grava caçando enquanto o sol
    atravessa o palco. Quem quase não bateu (buffou, curou o grupo) vê os abates do grupo. None se não foi caçada."""
    import xp
    from fmt import dec, dur, full
    if c.now < WORK_MIN_MS:
        return None
    est = xp.party_est(c, cfg, xp.estimate(c, cfg))
    n = est["kills"]
    if n < WORK_MIN_KILLS:
        return None
    mine, _per = own_kills(c, cfg)
    group = mine * 2 < n                  # a maior parte dos abates foi do grupo
    kills = (_("%s abates do grupo") if group else _("%s abates")) % full(n)
    if (est.get("pct") or 0) >= 0.01:
        sub = _("%s e +%s do nível em %s de caça. Bate o ponto e até amanhã.") % (
            kills, dec("%.2f%%" % est["pct"]), dur(c.now))
    else:
        sub = _("%s em %s de caça. Bate o ponto e até amanhã.") % (kills, dur(c.now))
    top = collections.Counter(r["mob"] for r in est["rows"] if r.get("mob")).most_common(1)
    return _hl("workday", _title(seed, "workday"), kills, WOOD, sub=sub, fx="workday_hunt",
               scene=prod_scene(c, "workday", mob=top[0][0] if top else None, n=n, support=group))


def workday_hl(c, f, seed):
    """O "Dia comum de trabalho" (o usuário, teste44: "Vamos criar um cartão simples para sessão pouco especiais",
    "Dia Comum de trabalho"): o que a sessão criou e em quanto tempo de produção, com quem grava criando enquanto o
    sol atravessa o palco. `f`: production.session_facts."""
    import meter
    from fmt import dur, full
    units, top = f.get("units") or 0, list(f.get("top_items") or [])
    span = dur(f.get("span") or 0)
    if f.get("products") == 1 and top:
        sub = _("%s em %s de produção. Bate o ponto e até amanhã.") % (
            "%s ×%s" % (meter.item_name(top[0]), full(units)), span)
    else:
        sub = _("%s itens de %d produtos em %s de produção. Bate o ponto e até amanhã.") % (
            full(units), f.get("products") or 0, span)
    return _hl("workday", _title(seed, "workday"), _("%s itens") % full(units), WOOD, sub=sub,
               scene=prod_scene(c, "workday", items=top, n=units))


def _boss_mob(c):
    """O monstro do chefe de mais dano da gravação (para a cena), ou o em que quem grava mais bateu."""
    import roles
    fights = roles.boss_fights(c, 1)
    return fights[0]["mob"] if fights and fights[0]["mob"] else top_target(c)


def _effect_name(top):
    import contrib
    return contrib.effect_name(top) if top != 22 else "Lex Aeterna"


def _role_texts(key, d, boss=None, item_name=None):
    """(selo, frase, chave da cena) de um cartão de classe com os números `d` (de roles.found, ou de exemplo). boss: o
    nome do chefe da luta; item_name: o nome do item de cura que acabou."""
    import roles
    from fmt import dec, dur, num, pct_cut
    if key == "redeemer":
        lives = d["total"] / float(d["life"]) if d.get("life") else d.get("lives", 0)
        return (_("%s absorvido") % num(d["total"]),
                _("Absorveu %s de dano dos aliados: %s vezes a sua vida") % (num(d["total"]), dec("%.0f" % lives)),
                "bulwark")
    if key == "lex":
        sub = _("%d Lex em %s contra %s; no pico, %s por segundo") % (d["n"], dur(d["secs"] * 1000), boss,
                                                                     dec("%.1f" % d["peak"]))
        if d.get("credit"):
            sub += _(" · renderam %s") % num(d["credit"])
        return _("%s Lex/s") % dec("%.1f" % d["peak"]), sub, "lex_double"
    if key == "buffed":
        if d.get("farm"):                           # na caçada: as rodadas de buff
            return (_("%d rodadas de buff") % d["n"],
                    _("Buffou o grupo todo %d vezes nesta caçada (%d buffs diferentes ou mais de cada vez)") % (
                        d["n"], roles.ROUND_KINDS), "buff_wings")
        return (_("%s da luta") % _pct(d["cover"]),
                _("%d aliados com %d buffs seus em %s da luta contra %s") % (
                    d["members"], len(d["buffs"]), _pct(d["cover"]), boss), "buff_wings")
    if key == "credit":
        return (_("+%s ao grupo") % num(d["via"]),
                _("%s rendeu %s: %s do dano do grupo contra %s") % (
                    _effect_name(d["effect"] if "effect" in d else d["top"]), num(d["via"]), _pct(d["share"]), boss),
                "credit_boss")
    if key == "aoe":
        skill = roles.skill_name(d["skill"]) or _("golpe comum")
        return _("%d de uma vez") % d["n"], _("%d monstros de uma vez com %s") % (d["n"], skill), "aoe_blast"
    if key == "revive":
        back = d["allies"] if "allies" in d else d["back"]
        return (_("%d ressuscitados") % d["n"], _("Trouxe %d aliados de volta à luta (%d vezes)") % (back, d["n"]),
                "revive")
    if key == "served":
        if d.get("kind") == "mvp":                  # o MVP que ficou com quem chegou depois
            return (_("MVP de %s") % (d.get("name") or boss),
                    _("Chegou depois e ficou com o MVP: os outros já tinham dado %s do dano") % _pct(d["before"]),
                    "served_mvp")
        import meter
        mob = meter.monster_name(d.get("mob")) if d.get("mob") else None
        sub = (_("%d monstros que outro jogador começou e você terminou (mais em %s)") % (d["n"], mob)) if mob else \
            _("%d monstros que outro jogador começou e você terminou") % d["n"]
        return _("%d KS") % d["n"], sub, "served_ks"
    # no_elixir: o item de cura que acabou
    sub = (_("%s acabou no meio da luta contra %s, depois de %d usos") % (item_name, d["fight"], d["uses"])) \
        if d.get("fight") else _("%s acabou no meio da luta, depois de %d usos") % (item_name, d["uses"])
    return _("sem %s") % item_name, sub, "no_elixir"


def role_hl(c, key, d, seed):
    """O destaque de um cartão de classe (roles.found): os textos e a cena (class_scenes): quem grava, as classes do
    grupo e os números do feito."""
    import meter
    import roles
    look = dict(c.session.look) if getattr(c.session, "look", None) else None
    scene = dict(look=look, job=getattr(c.session, "job", None), allies=roles.party_jobs(c))
    f = d.get("fight") or {}
    boss = f.get("name")
    item_name = meter.item_name(d["item"]) if key == "no_elixir" else None
    chip, sub, fx = _role_texts(key, d, boss, item_name)
    if key == "redeemer":
        scene.update(total=d["total"], hits=d["hits"], peak=d["peak"], mob=_boss_mob(c))
    elif key == "lex":
        scene.update(mob=f["mob"], peak=d["peak"], n=d["n"], credit=d.get("credit"))
    elif key == "buffed":
        if d.get("farm"):
            scene.update(rounds=d["n"], skills=list(d["skills"]), members=d["members"])
        else:
            mine = collections.Counter(u[4] for u in c.uses if u[2] == c.me and f["first"] <= u[0] <= f["last"])
            scene.update(mob=f["mob"], cover=d["cover"], members=d["members"], buffs=list(d["buffs"]),
                         skills=[sk for sk, _n in mine.most_common(8)])
    elif key == "credit":
        scene.update(mob=f["mob"], effect=d["top"], via=d["via"], own=d["own"], share=d["share"], total=d["total"])
    elif key == "aoe":
        scene.update(mob=d["mob"], n=d["n"], skill=d["skill"])
    elif key == "revive":
        scene.update(n=d["n"], back=d["allies"])
    elif key == "served":
        if d.get("kind") == "mvp":
            scene.update(mob=d["mob"], others=list(d["others"]), before=d["before"])
        else:
            scene.update(mob=d["mob"], others=list(d["victims"]), n=d["n"])
    else:
        scene.update(item=d["item"], uses=d["uses"], mob=d.get("mob"))
    n = d.get("n") if key == "aoe" else None
    return _hl(key, _title(seed, key, n), chip, COLORS[key], sub=sub, fx=fx, scene=scene)


# os exemplos dos cartões de classe na prévia da aba Cartões (números de gravações de verdade daqui)
ROLE_SAMPLES = {
    "redeemer": dict(total=36100000, lives=62, mob=1039),
    "lex": dict(n=116, secs=64, peak=3.4, credit=266000000, mob=1039),
    "buffed": dict(members=5, buffs=[10, 12, 15, 19, 20, 336], cover=0.98, mob=1039,
                   skills=[5282, 5281, 5275, 5272, 2041, 2042]),
    "credit": dict(effect=1183, via=380000000, own=3000000, share=0.43, total=878000000, mob=1039),
    "aoe": dict(n=23, mob=1002),
    "revive": dict(n=9, back=3),
    "served": dict(kind="ks", n=27, mob=20927, others=[4252, 4260]),
    "no_elixir": dict(item=1100005, uses=71, fight=None, mob=20994),
}


def role_sample(key, look=None):
    """O destaque de exemplo de um cartão de classe, para a prévia da aba Cartões. look: o visual de quem grava,
    quando a classe dele serve para o cartão (ROLE_JOBS); senão, um personagem da classe do cartão."""
    import meter
    d = dict(ROLE_SAMPLES[key])
    job = (look or {}).get("job") if look else ROLE_JOBS[key][0]
    boss = meter.monster_name(d.get("mob")) or "Baphomet"
    if key == "no_elixir":
        d["fight"] = boss
    if key == "aoe":
        d["skill"] = 5473 if job in (4302, 4316) else 5216   # a Explosão Galáctica do Mestre Celestial, senão a Cascata
    scene = dict(look=look, job=job, allies=[4302, 4255, 4254, 4262], **d)
    item_name = (meter.item_name(d["item"]) or "Elixir Dourado") if key == "no_elixir" else None
    chip, sub, fx = _role_texts(key, d, boss, item_name)
    return _hl(key, _(TITLES[key][0]), chip, COLORS[key], sub=sub, fx=fx, scene=scene)


# a prévia de cada destaque na aba Cartões: a cena (monstro, maior golpe, golpe médio) dos que têm luta
SAMPLE_SCENES = {"one_shot": (1087, 86341920, 0), "top_damage": (1583, 11500000, 1250000),
                 "boss": (1312, 10200000, 900000), "top_hit": (1039, 86341920, 0)}
COLORS = {"maxlevel": SKY, "mvp_card": GOLD, "cards": PURPLE, "marked": TEAL, "one_shot": SALMON, "levelup": GREEN,
          "record": GOLD,
          "untouchable": ICE, "top_damage": SALMON, "miracle": PURPLE, "boss": GOLD, "close": TEAL, "top_hit": SALMON,
          "kills": BLUE, "picked": GOLD, "used": GOLD, "long": BLUE, "tough": BLUE,
          "redeemer": AMBER, "lex": FUCHSIA, "buffed": GREEN, "credit": TEAL, "aoe": ORANGE, "revive": SKY,
          "served": PINK, "no_elixir": BLUE,
          "mad_scientist": LIME, "broke": RED, "das_kapital": GREEN, "bandejao": ORANGE, "capital": AMBER, "ogh": VIOLET,
          "mess": TEAL, "thinker": BLUE, "potou_fofo": PINK, "potou_lindo": GOLD, "friends_foes": SKY,
          "workday": WOOD, "herbs": HERB}
# as cartas das prévias: a do Bafomé (que ele mesmo deixa cair) e uma mão de 9 cartas de monstros comuns
SAMPLE_DEALS = {"mvp_card": ([4147], 1, 1039),
                "cards": ([4001, 4001, 4002, 4004, 4006, 4011, 4033, 4045, 4065], 9, None)}


def _sample_texts(key):
    """(título, selo, frase) de exemplo de um destaque, com as mesmas frases (traduzidas) do cartão de verdade; os
    monstros com o nome do jogo no idioma da pessoa (o Herói Orc da cena do one shot, o General Tartaruga)."""
    import meter
    orc = meter.monster_name(SAMPLE_SCENES["one_shot"][0]) or "Orc Hero"
    turtle = meter.monster_name(SAMPLE_SCENES["boss"][0]) or "General Tartaruga"
    import meter as _m
    baph = _m.item_name(4147) or "Carta Bafomé"
    return {
        "maxlevel": (_("Nível máximo!"), _("Nível %d") % 250, _("Chegou ao nível %d, o máximo da classe") % 250),
        "mvp_card": (_("Carta de MVP!"), baph, _("Caiu e você pegou: %s") % (baph + " ×1")),
        "cards": (_("Mão de cartas!"), _("%d cartas") % 9,
                  _("Mais vieram: %s") % ("%s ×2, %s ×1, +5" % (_m.item_name(4001) or "Carta Poring",
                                                                 _m.item_name(4002) or "Carta Fabre"))),
        "marked": (_("Olha o drop!"), "Oridecon +2", _("Caiu e você pegou: %s") % "Oridecon ×3"),
        "one_shot": (_("ONE SHOT!"), _("%s com um golpe") % orc,
                     _("%s caiu com um golpe só: %s") % (orc, "86,3M")),
        "levelup": (_("Subiu de nível!"), "96 → 97", _("Do nível %d ao %d em %s") % (96, 97, "1:12:40")),
        "record": (_("Recorde pessoal!"), _("recorde de XP/h"),
                   _("Sua melhor XP por hora em %s: %s (antes, %s)") % ("ve_fild07", "2,41M", "2,02M")),
        "untouchable": (_("Intocável!"), _("%s da vida em %d s") % ("540%", HL_TANK_WINDOW_S),
                        _("Levou %s da sua vida em %d s e não caiu") % ("540%", HL_TANK_WINDOW_S)),
        "top_damage": (_("Maior DPS do grupo!"), _("1º no DPS entre %d") % 5,
                       _("DPS %s · %s do dano do grupo de %d") % ("1,01M", "38%", 5)),
        "miracle": (_("Escravo do Milagre"), _("%d Milagres") % 3, _("O Milagre veio %d vezes nesta gravação") % 3),
        "boss": (_("Chefe derrotado!"), turtle, None),
        "close": (_("Quase lá!"), _("faltam %s") % "7,4%",
                  _("Faltam só %s para o nível %d: uns %s no ritmo de hoje") % ("7,4%", 98, "12 min")),
        "top_hit": (_("Maior golpe do grupo!"), _("maior golpe: %s") % "86,3M",
                    _("%s: ninguém do grupo bateu mais forte") % "86,3M"),
        "kills": (_("Máquina de abates!"), _("%s abates") % "2.647", _("%s por minuto, em média") % "43,7"),
        "picked": (_("Bolsa cheia!"), _("%s itens pegos") % "2.728", _("Mais pegos: %s") % "Jubileu ×412, Carvão ×120"),
        "used": (_("Gastou bonito!"), _("%s itens usados") % "268",
                 _("Mais usados: %s") % "Poção Branca ×200, Asas de Mosquito ×60"),
        "long": (_("Que fôlego!"), "2:36:27", _("%s gravando") % "2:36:27"),
        "tough": (_("Sessão difícil"), _("%d mortes") % 7,
                  _("%d mortes, mas você seguiu até o fim. Na próxima vai!") % 7),
    }[key]


def sample_card_for(cfg, key, look=None):
    """O cartão de exemplo com o destaque `key` como título, para ver a animação dele na prévia da aba Cartões.
    look: o visual de quem grava (a gravação aberta), para a cena de luta usar o personagem dele."""
    if key in ROLE_KEYS:
        main = role_sample(key, look)
        card = sample_card(cfg)
        card["hl"] = [main] + [h for h in card["hl"] if h["key"] != key][:2]
        return card
    if key in PROD_KEYS:
        return prod_sample_card(key, look)
    title, chip, sub = _sample_texts(key)
    scene = SAMPLE_SCENES.get(key)
    tag = {"picked": "+2.728", "used": "−268"}.get(key)
    fight = dict(look=look, mob=scene[0], hit=scene[1], avg=scene[2] or None) if scene else None
    deal = deal_of(*SAMPLE_DEALS[key], name=chip if key == "mvp_card" else None) if key in SAMPLE_DEALS else None
    main = _hl(key, title, chip, COLORS[key], sub=sub, tag=tag, fight=fight, bar=92.6 if key == "close" else None,
               deal=deal, rise=rise_of(look, 250) if key == "maxlevel" else None)
    card = sample_card(cfg)
    if key == "maxlevel":
        demo = _max_demo()
        card["lines"] = [demo[k] for k in chosen(cfg) if k != "duration" and k in demo]
    skip = {key, "levelup"} if key == "maxlevel" else {key}   # o "Nível máximo" já diz que subiu (como no de verdade)
    card["hl"] = [main] + [h for h in card["hl"] if h["key"] not in skip][:2]
    return card


def _prod_samples():
    """{destaque: (título, selo, frase)} de exemplo dos cartões da produção (números de mentira, de uma sessão boa;
    o nome do "Bandejão" é de mentira também)."""
    import meter
    import production as pr
    from fmt import full, num
    return {
        "mad_scientist": (_("Cientista louco"), _("%s Poções X") % full(612),
                          _("%s Poções X. O Amdarais já está chorando.") % full(612)),
        "broke": (_("Falido até amanhã"), _("%s em ingredientes") % num(612e6),
                  _("%s investidos. Hoje a janta é miojo.") % num(612e6)),
        "das_kapital": (_("Das Kapital"), _("+%s de lucro") % num(215e6),
                        _("Lucro de %s. Marx faria um livro sobre você.") % num(215e6)),
        "bandejao": (_("Bandejão do %s") % "Poring", _("%s pratos") % full(1320),
                     _("%s pratos. Hoje o bandejão é por sua conta.") % full(1320)),
        "capital": (_("Capital Girando"), _("%s em ingredientes") % num(312e6),
                    _("%s girando na produção. A economia agradece.") % num(312e6)),
        "ogh": (_("Era melhor fazer OGH"), _("%s falhas") % full(34),
                _("%s falhas. Glast Heim estava logo ali, sabia?") % full(34)),
        "mess": (_("Organizador de bagunça"), _("%d vezes em %d%%") % (5, pr.WEIGHT_RED),
                 _("Peso em %d%%, %d vezes. Já pensou em usar uma calculadora?") % (pr.WEIGHT_RED, 5)),
        "thinker": (_("Penso, logo só penso mesmo"), _("%s criando") % _pct(0.24),
                    _("Só %s do tempo criando. O resto foi filosofia.") % _pct(0.24)),
        "potou_fofo": (_("Potou fofo, potou fofíssimo"), _("%s/min") % full(712),
                       _("%s/min, cada um feito com carinho (meta: %s)") % (full(712), full(800))),
        "potou_lindo": (_("Potou lindo, potou lindíssimo"), _("%s/min") % full(1712),
                        _("%s/min. Os NPCs já pedem autógrafo.") % full(1712)),
        "friends_foes": (_("Para amigos e inimigos"), _("%s elixires") % full(91240),
                         _("%s elixires: dá para a guilda e para a rival.") % full(91240)),
        # a sessão de Frascos de Terrário do usuário (2026-11-27)
        "herbs": (_("Erva uma vez"), _("%s plantas") % full(10590),
                  _("%s plantas, raízes e ervas. Espero que tenha upado reputação.") % full(10590)),
        # um dia comum: 52 mil Dourados em 45 min (1.154 por minuto, no amarelo: nenhum outro cartão)
        "workday": (_("Dia comum de trabalho"), _("%s itens") % full(52140),
                    _("%s em %s de produção. Bate o ponto e até amanhã.") % (
                        "%s ×%s" % (meter.item_name(1100005) or "Elixir Dourado", full(52140)), "45:10")),
    }


def prod_sample_card(key, look=None):
    """O cartão de exemplo de um destaque da produção: ele no título e dois outros da produção nos selos, sem as
    informações de caçada (a sessão de produção não tem XP nem abates)."""
    import production as pr
    from fmt import full, num
    smp = _prod_samples()
    title, chip, sub = smp[key]
    tag = None
    job = (look or {}).get("job") or ROLE_JOBS["mad_scientist"][0]
    extra = {"mad_scientist": dict(mob=MAD_MOB, item=pr.POTION_X, n=612),
             "potou_lindo": dict(items=list(pr.ELIXIRS), rate=full(1712)),
             "broke": dict(items=list(pr.ELIXIRS), spent=612e6),
             "capital": dict(items=[11623, 11622, 713], label=num(312e6)),
             "das_kapital": dict(profit=215e6),
             "bandejao": dict(items=[12429, 12430, 12431], n=full(1320)),
             "ogh": dict(mob=MAD_MOB),
             "mess": dict(items=[1100005, 11623, 713]),
             "thinker": dict(items=[1100005], share=0.24, label=smp["thinker"][1]),
             "potou_fofo": dict(mob=1002, items=[1100005], rate=full(712)),
             "friends_foes": dict(items=list(pr.ELIXIRS), n=91240),
             "workday": dict(items=[1100005], n=52140),
             "herbs": dict(items=[6217, 6210, 1033], n=10590, mob=pr.ORC_LORD)}.get(key)
    scene = dict(look=look, job=job, **extra) if extra is not None else None
    main = _hl(key, title, chip, COLORS[key], sub=sub, tag=tag, scene=scene)
    # o "Dia comum de trabalho" só aparece sem nenhum outro destaque: a prévia dele fica sem selos
    others = [] if key == "workday" else [_hl(k, smp[k][0], smp[k][1], COLORS[k])
                                          for k in ("capital", "thinker", "potou_fofo") if k != key][:2]
    return dict(lines=[], hl=[main] + others, sub="1:02:40 · prontera")


def sample_highlights(cfg):
    """Os destaques de mentira da prévia: Subiu de nível, Milagre, Recorde e Bolsa cheia (só os ligados)."""
    demo = {
        "levelup": _hl("levelup", _("Subiu de nível!"), "96 → 97", GREEN, sub=_("Do nível %d ao %d em %s") % (
            96, 97, "1:12:40")),
        "miracle": _hl("miracle", _("Escravo do Milagre"), _("%d Milagres") % 3, PURPLE,
                       sub=_("O Milagre veio %d vezes nesta gravação") % 3),
        "record": _hl("record", _("Recorde pessoal!"), _("recorde de XP/h"), GOLD),
        "picked": _hl("picked", _("Bolsa cheia!"), _("%s itens pegos") % "1.412", GOLD, tag="+1.412"),
        "untouchable": _hl("untouchable", _("Intocável!"), _("%s da vida em %d s") % ("540%", HL_TANK_WINDOW_S), ICE),
    }
    return [demo[k] for k in hl_chosen(cfg) if k in demo]
