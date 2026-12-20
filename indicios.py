# -*- coding: utf-8 -*-
"""Indícios de trapaça (beta; o usuário, 2026-12-19: "detectar pessoas usando cheats ... seria um recurso beta").

Cada gravação dá, para cada personagem visto, quantas CHANCES ele teve de mostrar um comportamento e em quantas ele
o mostrou. Um caso só não diz nada ("o programa não vai dar a flag nele imediatamente. Mas aí encontra 10 vezes,
encontra 50 vezes ... vai criando confiança"): as contagens de todas as gravações ficam somadas por personagem (o id
do personagem, num arquivo só deste PC) e viram uma chance, pela razão entre "um trapaceiro faz isto em p_c das
chances" e "um jogador comum, em p_h". Nada aparece antes de `min_n` chances nem abaixo de SHOW.

Os sinais (os limites vêm dos estudos de 2026-12-19: 210 gravações, 86 h, 2.008 personagens no primeiro; 559
gravações e 2.872 personagens no segundo, feito depois das dicas do usuário sobre bots e macros):

- tele   bot que foge ao ser visto: cada visita que acabou é uma chance; caso = sumiu por teleporte em menos de
         TELE_MS depois de aparecer, tenha feito algo ou não (o usuário, 2026-12-19: "muitos teleportam assim que
         você aparece, não necessariamente sem fazer nada"). Na base: o bot de fuga confirmado por ele faz isso em
         60% das visitas (55 de 91), oito Mestres Celestiais de um mapa em 32% a 77%, e todo o resto fica em 24% ou
         menos (quem caça de teleporte cai sem monstro por perto e sai: daí o p_h de 20%).
- hunt   bot de caça, que na tela sai só como "Bot" (o usuário, 2026-12-20: "Mude para apenas Bot e o de teleporte
         mude para "Tela sempre(Bot)""; o "tele" acima é o "Tela sempre (Bot)"). Até a teste9 este sinal saía com o
         nome "macro em loop" (o usuário, 2026-12-20: "você está descrevendo bots como macro em loop. Não é o
         caso"): nas visitas com ação que acabam em teleporte (HUNT_MIN
         ou mais na gravação) e em que ele mirou em algo ou acertou algo, caso = do último golpe ao teleporte passou
         o mesmo tempo das outras vezes (a mediana das OUTRAS visitas dele na gravação, com HUNT_EXIT_MS de folga).
         Quem joga olha a tela, pega o item, espera: o tempo varia. O roteiro antigo (a primeira ação em 0,25 s e a
         mesma sequência de habilidades) deixava passar o bot que anda até o monstro e bate um número variável de
         vezes. Teleporte, Portal e Ganância não contam como golpe (SKIP_ACTS). Na base (587 gravações): os quatro
         bots de caça confirmados saem no relógio em 60% a 92% das visitas; dez personagens comuns com chances
         somam 12% (25 de 216).
- macro  macro em loop (o usuário, 2026-12-20: "pessoas usando macro em loop atacam o vazio, só pegam itens como
         ganância ... aparecem e fazem sempre as mesmas ações mesmo quando não tem nenhum monstro em volta ou nenhum
         item para ser coletado"): a visita ÀS CEGAS que acaba em teleporte é uma chance (com MACRO_MIN visitas de
         ação e teleporte na gravação): ele agiu, mas não mirou em ninguém (nenhum ataque básico, nenhuma habilidade
         com alvo em monstro ou jogador nem no chão, nenhum item pego um a um: o que some junto com a Ganância não
         conta) e não acertou nada. Caso = mesmo sem nada para bater, a saída veio no relógio do roteiro
         (MACRO_EXIT_MS da mediana das outras visitas). O bot lê o jogo: sem monstro ele sai na hora (é o "tele") ou
         nem bate; quem joga de teleporte segurando uma tecla decide a saída a cada vez. A visita em que a área dele
         acertou algo sem ele mirar fica com o bot de caça, a não ser que um terço ou mais das visitas dele na
         gravação sejam às cegas e alguma delas saia no relógio (aí é o roteiro do macro acertando por acaso: não
         conta para nenhum dos dois). Na base: o macro confirmado faz 4 de 4; todos os outros somam 5% (56 de
         1.111), os mais próximos com 2 de 4; os quatro bots de caça, 1 de 17. A régua é esse único macro, visto
         com 4 saídas numa só gravação. O que foi tentado e NÃO separa: o tempo de aparecer até a
         primeira ação (o macro confirmado faz 31% no mesmo instante; jogadores comuns de teleporte, 30% a 82%) e
         os intervalos entre as habilidades (são do jogo: iguais para quem segura a tecla). O limite conhecido: a
         habilidade no chão conta como mirada, então o macro que clica sempre no mesmo lugar sai como bot de caça.
- loot   pega o loot na hora (o usuário: "pega o loot no chão muito rápido"): o item some do chão, pego pelo
         personagem, menos de LOOT_MS depois de cair. Dos 28 personagens com 15 itens pegos, 24 fazem isso em 0% a
         11% dos itens (a mediana deles vai de 0,75 s a 30 s); 4 fazem em 59% a 88%, com mediana de 58 a 209 ms.
- pot    (CONTADO, MAS NÃO APONTA NINGUÉM: ver "O autopot" abaixo) autopot pelo ritmo: uma rajada do mesmo item
         (POT_RUN usos ou mais) com intervalo mediano abaixo de
         POT_FAST_MS e POT_PER_S usos ou mais num segundo. Em 93 rajadas da poção mais usada (25 personagens), o
         intervalo mediano ficou entre 130 e 200 ms e o máximo entre 6 e 8 por segundo; as únicas 2 abaixo de 80 ms,
         com 14 por segundo, são do mesmo personagem. A mediana não se engana com o lag que entrega vários pacotes
         juntos. Cada item é contado à parte (duas teclas de poção ao mesmo tempo dobrariam o ritmo) e o Aloe Vera
         fica de fora: não tem espera nenhuma, e um macro comum de teclado chega a 20 por segundo nele.
- heal   (CONTADO, MAS NÃO APONTA NINGUÉM) autopot pela reação (o usuário: "tomou dano e no mínimo intervalo
         possível depois também estava se
         curando"): o personagem leva um golpe isolado (HEAL_QUIET_MS sem levar outro antes) e começa a usar um
         item (que ele não usava há HEAL_QUIET_MS) em menos de HEAL_MS. Com o golpe isolado, a coincidência é rara:
         de 16 personagens com 5 casos ou mais, 15 fazem isso em 0% a 20% das vezes (mediana de 0,4 a 1,6 s) e um
         em 6 de 6, com mediana de 81 ms. Asas e itens de cura de status ficam de fora.
- cure   autopot de cura (o usuário: "recebeu algum status negativo e já tirou imediatamente com poção verde ou
         panaceia"): um estado negativo (veneno, maldição, silêncio, escuridão) começa e o item de cura vem em
         menos de CURE_MS. Sem nenhum caso na base estudada: o limite é o da reação humana.
- stand  levantar na hora depois de sentar à força pelo Windmill do Shura: abaixo de STAND_MS, o que a reação de uma
         pessoa não alcança. Sem nenhum caso na base estudada (é de PvP): o limite é o da reação humana.
- delay  no-delay, por duas regras. (1) As PAREDES DE ANIMAÇÃO (estudo de 2026-12-20, 561 gravações, 864 personagens;
         o usuário, 2026-12-19: "a pessoa transforma em piano, mas não fica presa em animação, ou então usa Lex
         Eterna muito rápido"). Depois de certas habilidades o cliente segura a próxima até a animação acabar: é
         um tempo fixo,
         que não cai com a ASPD nem com equipamento, e que o servidor não cobra. Quem tira a animação do cliente
         passa abaixo dele. O medido (o menor intervalo que se repete, já com a ida e volta ao servidor):
           - Lex Aeterna e Benedictum repetidos: 0,61 a 0,63 s em 11 e 6 Cardeais, com ASPD de 170 a 193 (o
             Benedictum de um a 193 de ASPD sai a 0,613 s); um Cardeal, caso confirmado, repete os dois a 0,21 e
             0,25 s (a recarga do Benedictum no servidor é 0,25 s) em 8 gravações, e a 0,62 s nas outras;
           - Criar Esfera Marinha repetida: 0,60 a 0,62 s em 6 Cientistas e 0,23 s em outros 2, nas mesmas datas;
           - a cadeia do Inquisidor: do Estigma à próxima (Estigma, Palma Fervorosa, Toque Intercessor, Fogueira
             Espiritual) passam 0,80 a 0,83 s (a animação de 768 ms do stats.FIXED_ANIM_MS mais o ping; 2,6 s
             transformado em Grand Pere). Em 31 gravações com a espera, NENHUM de 1.250 intervalos ficou abaixo de
             0,5 s, dentro ou fora da transformação; em 19 gravações de um mesmo Inquisidor, em dias alternados com
             as outras, 83% a 100% ficam abaixo, com mediana de 0,25 a 0,40 s, e dentro do piano a espera some.
             O QUE CORTA ESSA ESPERA SEM TRAPAÇA (estudo de 2026-12-20 à tarde; o usuário: "acredito que nenhum dos
             inquisidores que você detectou nos mapas de farm estava usando qualquer trapaça"): a Técnica da Mão
             Explosiva usada logo antes do Estigma, que é a rotação de caça. Em seis Inquisidores de mapa de caça,
             50 de 52 cadeias com ela antes saem em 0,24 a 0,42 s; em outros cinco, sem ela, 30 de 30 esperam 0,84 a
             0,91 s; e numa gravação COM a espera o mesmo personagem faz 53 cadeias rápidas com a Técnica antes (a
             0,3 s dela, todas) e nenhuma em 273 sem ela. Até uns 0,85 s antes ela ainda encurta a espera; de 1 s em
             diante, não. Por isso o intervalo só conta quando, dos CHAIN_CUT_MS de antes do Estigma até a próxima
             da cadeia, ele não usou NADA de fora da cadeia (em 969 intervalos assim das gravações com a espera,
             nenhum abaixo de 0,5 s) e, sendo outro jogador, já estava à vista há esse tempo (quem acabou de
             aparecer pode ter usado a Técnica fora da tela: eram assim as 7 cadeias rápidas "sem Técnica" deles).
             O que NÃO explica a cadeia rápida, conferido: levar golpe no meio da animação (quem tem a espera a
             mantém apanhando; quem não tem é rápido sem apanhar), o nível do Estigma e a arma (os dois só
             acompanham quem usa a rotação com a Técnica). O autocast do conjunto Vivatus (Colar Consagrado: Luz
             com a Manopla Vivatus Fides: Fogueira Espiritual nv. 4 uns 20 ms depois da Palma Fervorosa) é visível
             e não entra na conta: a Palma está na cadeia e o intervalo medido é do Estigma até ela.
           Conferido para chamar de espera fixa: a ASPD do pacote do golpe, as datas, a mesma luta gravada por duas
           pessoas, a arma e o escudo, o estilo do corpo e as opções visuais (traje, montaria) e os efeitos ativos:
           nada disso separa quem tem a espera de quem não tem.
         Os intervalos entre usos seguidos são cortados em blocos de DELAY_BLOCK; cada bloco é uma chance e é um caso
         com DELAY_SHARE deles abaixo de DELAY_RATIO da parede (na base, 0,13% dos intervalos de quem respeita a
         parede ficam abaixo disso). O que não fecha um bloco fica no troco da parede, somado entre gravações: quem é
         visto pouco de cada vez também acumula. As paredes são SÓ as medidas e conferidas no estudo (BASE_SEED).
         Aprender a parede sozinho (o ritmo de 8 personagens colados na mediana) foi tentado e NÃO serve: (a) em 12
         habilidades a "parede" era só a recarga do servidor (Chute Meia-Lua 0,70 s, Machado Esmagador 0,70 s:
         ninguém a fura, e equipamento que reduz recarga não é trapaça); (b) na varredura a Clementia virou parede
         de 0,42 s com os 8 primeiros medidos e acusou seis personagens que a repetem a 0,21 s, entre eles o
         Cardeal num dia em que o Benedictum dele estava a 0,62 s: são dois jeitos legítimos de usar; (c) o que
         depende de equipamento (Canhão de Prótons: de 0,22 a 0,62 s em 15 Cientistas) pode parecer consenso com
         poucos medidos. Uma parede nova entra aqui depois de conferida à mão: datas (não é mudança do jogo), ASPD
         e a recarga do servidor (data/rathena.json: "cd"). O ritmo dos últimos WALL_KEEP personagens medidos em
         cada parede só DESLIGA a medida: com WALL_MIN deles e WALL_NEAR abaixo do limite, ela deixa de valer (o jogo
         mudou), e o que ela já contou deixa de valer junto: cada parede guarda as contagens dela à parte
         ("w:<habilidade>", ver fold), então desligar vale também para trás. A regra de antes (o p5 de 25 usos numa gravação abaixo de 60% do piso, o piso só com 5
         personagens e o maior ritmo até 2 vezes o menor) não tinha piso para a Lex Aeterna: o próprio ritmo do
         trapaceiro desfazia o "ritmos parecidos". QUEM GRAVA entra neste sinal (e só nele), sem ir para o
         arquivo: vale para a gravação aberta (um replay recebido de outro jogador mostra o dele).
         O risco conhecido (o usuário, 2026-12-20: "a mudança do KRO pode acabar gerando falsos positivos e penso
         que devemos nos atentar a isso"): o kRO trocou a animação fixa do Estigma pela de ataque em 2022; se a
         LATAM fizer o mesmo, todo Inquisidor passa a 0,3 s. Aí os primeiros medidos depois da mudança contam casos
         só até a parede se desligar sozinha (WALL_MIN medidos, três quartos rápidos), e nessa hora some tudo o que
         a cadeia contou, de todos. Sabendo da mudança, a medida deve sair de BASE_SEED.
         (2) A do usuário:
         "qualquer skill 5 ou mais vezes por segundo deve ser visto com suspeição": uma série de PACE_RUN usos ou
         mais com o ritmo em PACE_PER_S por segundo ou mais e o intervalo mediano em PACE_GAP_MS ou menos. Cada
         habilidade é uma chance só por gravação (a confiança cresce de encontro em encontro), e fica fora desta
         regra a que tem parede (a parede já a julga). Em 1.530
         séries medidas, 1.245 ficam em 3 por segundo, 190 em 4 e só 26 passam de 5; dessas, 14 são de habilidades
         que mandam um pacote por golpe (Chuva de Meteoros, Chuva de Meteoritos, Desperado: todos que as usam
         "passam" de 5) e 5 são de 2 personagens no Florescer, que os outros 11 usam a 3,2 por segundo. Por isso a
         regra só vale para a habilidade que já foi medida em BASE_MIN personagens e em que menos de um terço deles
         chega a esse ritmo. "Uso" é o pedido da habilidade (sem dano, ou no chão) quando ele existe; senão, o golpe.
         O id secundário (o dano de uma área: "Florescer (ataque)") não é uso: são os pulsos da área, e duas áreas no
         chão dobram o ritmo (foi o que fez um Magus parecer usar Florescer a 6 por segundo na primeira rodada).
- target auto-target: o primeiro golpe de alvo único num monstro ou jogador que acabou de aparecer, em menos de
         TARGET_MS. No PvM os comuns fazem isso em até 13% das vezes (magia já a caminho, alvo que entra na área):
         só conta quem faz em muito mais, com muitas chances. Com habilidade, só vale o golpe "novo": o atacante não
         vinha batendo com ela em nada nos TARGET_FRESH_MS de antes (quem já está repetindo a skill ou tem uma área no
         chão acerta na hora o que nascer ali: na primeira rodada dois Mestres Celestiais foram apontados por causa
         das Esferas Marinhas da Torre, que nascem dentro da Alvorada deles; a Esfera e os ids secundários ficam de
         fora). Com o "Contar dano em" só nos MVPs, os golpes nos monstros comuns não ficam guardados e não entram.

A presença (o usuário: "aparece em muitas sessões naquele mapa e por bastante tempo"): o arquivo guarda em quantas
gravações e em quantos dias cada personagem foi visto em cada mapa de caça. Sozinha ela não aponta ninguém (quem caça
sempre no mesmo mapa também aparece sempre); visto em PRES_DAYS dias ou mais no mesmo mapa, os sinais de bot e de
macro de caça (BOOSTED) partem de uma chance PRES_BOOST vezes maior.

O autopot (revisão de 2026-12-19, com os replays antigos do próprio usuário de régua): o macro de teclado dele, que
ele considera automação leve, usa a poção com intervalo mediano de 18 a 26 ms (até 26 por segundo) em 20 gravações,
MAIS rápido que todos os personagens que o ritmo apontava (42 a 57 ms); e a poção dele vem menos de 0,15 s depois do
golpe isolado em 13% das vezes no geral e em 6 de 7 numa luta da Torre (o golpe do chefe é anunciado). Nem o ritmo nem
a reação separam o autopot de quem segura um macro de poção, então "pot" e "heal" seguem contados e guardados mas não
aparecem (quiet) até haver um sinal que separe os dois. O "cure" (o item de cura na hora) segue valendo.

O movimento (estudo de 2026-12-19, a pedido do usuário: "dentro do possível detectar movimentos muito incomuns"): o
ritmo dos passos não separa ninguém, porque quem dita a cadência é o servidor (o bot confirmado que anda tem 61% dos
intervalos numa faixa de 200 ms; jogadores comuns em luta de chefe chegam a 62%); e "nunca andar" é o normal de quem
bate de longe (os bots de Niflheim não andam em 93% a 99% das visitas, mas uma Diva e um Mestre Celestial comuns
também não). O que o movimento tem de incomum no bot aparece no tempo: é o "hunt" acima.

O que não entra: o macro de apertar rápido (rapid fire). O servidor segura os pedidos e responde no ritmo dele,
igual para quem aperta rápido e para o macro (o usuário, 2026-12-19: "o servidor segura e tem buffers").

Só contas: quem desenha é o dpsmeter (a faixa do jogador da aba Dano e a marca na linha dele)."""
import bisect
import collections
import json
import math
import os
import time

from i18n import _

FILE = "indicios.json"
PRIOR = 0.02                  # de saída, 1 em 50 seria trapaceiro: o que os dados têm de vencer
SHOW = 0.90                   # a chance a partir da qual o indício aparece
TOP = 0.999                   # o teto que a tela escreve ("99,9%")
TELE_MS = 800                 # sumir por teleporte em menos disso depois de aparecer
POT_GAP_MS = 400              # usos do mesmo item com menos disso entre um e outro são a mesma rajada
POT_RUN = 6                   # uma rajada que conta tem pelo menos tantos usos
POT_FAST_MS = 90              # ...e é suspeita com o intervalo mediano abaixo disso (o comum é de 130 a 200 ms)
POT_PER_S = 12                # ...e tantos usos em 1 s (o comum é de 6 a 8)
POT_SKIP = frozenset((606,))  # Aloe Vera: sem espera nenhuma, o macro de teclado chega a 20 por segundo
WINDMILL = 2337               # SR_WINDMILL: quem é acertado senta
SIT_AFTER_MS = (-150, 600)    # o sentar forçado chega nesta janela em torno do golpe
STAND_MS = 150                # levantar em menos disso depois de sentar à força
USE_MS = 60                   # golpes da mesma habilidade com menos disso entre si são um uso só
DELAY_GAPS = 10               # repetições de uma habilidade numa gravação para medir o ritmo do personagem (o p10)
DELAY_GAP_MAX = 5000          # depois disso não é repetição: o intervalo não conta
DELAY_RATIO = 0.6             # o intervalo abaixo desta fração da parede da habilidade é rápido demais
DELAY_BLOCK = 8               # cada tantos intervalos seguidos de uma habilidade com parede são uma chance
DELAY_SHARE = 0.3             # ...e um caso com esta parte deles rápida demais (3 de 8)
WALL_SIG = "w:"               # as contagens de cada parede, à parte: "w:78" = [blocos, casos]; "w:78+" = o troco,
#                               [intervalos, rápidos demais] que não fecharam um bloco (ver fold)
BASE_MIN = 5                  # personagens medidos para a regra dos 5 por segundo valer numa habilidade
WALL_MIN = 8                  # com tantos personagens medidos numa habilidade com parede...
WALL_NEAR = 0.75              # ...e esta parte deles abaixo do limite, a parede deixa de valer (o jogo mudou)
WALL_KEEP = 12                # os últimos personagens medidos em cada parede: são eles que dizem se ela ainda vale
CHAIN = "5245>"               # a cadeia do Inquisidor: do Estigma à próxima habilidade da cadeia
CHAIN_FROM = 5245
CHAIN_TO = frozenset((5245, 5248, 5250, 5252))  # Estigma, Palma Fervorosa, Toque Intercessor, Fogueira Espiritual
CHAIN_CUT_MS = 2000           # o Estigma só conta sem nada de fora da cadeia neste tanto antes (a Técnica da Mão
#                               Explosiva corta a espera) e, de outro jogador, com ele à vista há este tanto
# as paredes medidas no estudo de 2026-12-20, em ms (o menor intervalo que se repete, com a ida e volta ao servidor):
# Lex Aeterna, Benedictum, Criar Esfera Marinha e a cadeia do Estigma
BASE_SEED = {78: 620.0, 5282: 615.0, 233: 615.0, CHAIN: 805.0}
PACE_RUN = 8                  # a regra dos 5 por segundo: uma série tem pelo menos tantos usos seguidos
PACE_GAP_MAX = 400            # ...com menos disso entre um uso e o seguinte
PACE_PER_S = 5.0              # ...e é suspeita com tantos usos por segundo ou mais, do primeiro ao último
PACE_GAP_MS = 200             # ...e o intervalo mediano neste tanto ou menos (o lag que junta pacotes não engana)
PACE_SEED = frozenset((5473,))        # medida no estudo: Explosão Galática (50 personagens, nenhuma série a 5 por segundo)
SKIP_ACTS = frozenset((26, 27, 1013))  # Teleporte, Portal e Ganância não contam como "fez algo" numa visita
GREED = 1013                  # Ganância: o item que some junto com ela não foi pego um a um
GREED_MS = (150, 600)         # ...some de tanto antes a tanto depois do uso dela
HUNT_MIN = 6                  # visitas com ação e saída por teleporte numa gravação para o roteiro do bot existir
HUNT_EXIT_MS = 150            # no roteiro, do último golpe ao teleporte passa sempre o mesmo tempo, com esta folga
MACRO_MIN = 4                 # visitas com ação e saída por teleporte numa gravação para o macro em loop ser medido
MACRO_EXIT_MS = 60            # a saída às cegas no relógio do macro: a esta distância da mediana das outras
MACRO_SHARE = 3               # com 1 em cada tantas visitas às cegas (e uma delas no relógio), a gravação é de macro:
#                               a visita em que a área dele acertou algo sem mirar não conta para o bot de caça
LOOT_MS = 300                 # o item pego em menos disso depois de cair
HEAL_QUIET_MS = 1500          # o golpe isolado e o começo de uma série de item: nada igual neste tanto antes
HEAL_MAX_MS = 2000            # depois disso o item não é resposta ao golpe: não conta como chance
HEAL_MS = 150                 # o item em menos disso depois do golpe
HEAL_SKIP = frozenset((606, 601, 602, 12323, 12324, 12508, 14583, 14584, 23288, 23338, 506, 525, 526))
CURE_ITEMS = frozenset((506, 525, 526))   # Poção Verde, Panaceia, Geleia Real
CURE_MAX_MS = 3000            # o item de cura até isto depois do estado começar é uma chance
CURE_MS = 200                 # ...e um caso em menos disso
PRES_DAYS = 5                 # visto em tantos dias no mesmo mapa de caça: os sinais de bot partem de mais alto
PRES_BOOST = 3.0              # ...tantas vezes a chance de saída
PRES_MAPS = 6                 # mapas guardados por personagem (os em que foi mais visto)
BOOSTED = frozenset(("tele", "hunt", "macro", "loot"))
TARGET_MS = 150               # o primeiro golpe em menos disso depois do alvo aparecer
TARGET_FRESH_MS = 1500        # ...com uma habilidade que o atacante não vinha usando (em ninguém) neste tanto antes
TARGET_SKIP_MOBS = frozenset((1142,))   # Esfera Marinha: nasce dentro das áreas de quem já está batendo
VERSION = 4                   # o arquivo de antes (teste7 a teste9) contava de outro jeito: recomeça do zero
TARGET_MAX_MS = 5000          # depois disso não é reação ao aparecimento: não conta como chance
SEEN_BEFORE_MS = 1000         # o atacante já estava à vista este tanto antes do alvo aparecer
SEEN_MAX = 3000               # gravações lembradas (para não somar a mesma duas vezes)
OPEN_MAX = 8                  # as últimas gravações guardam a parte delas: somadas de novo, trocam pela conta nova
KEEP_DAYS = 90                # o personagem sem nenhum caso e sem ser visto há este tanto sai do arquivo

SIG = collections.OrderedDict([
    ("tele", dict(p_h=0.20, p_c=0.60, min_n=10)),
    ("hunt", dict(p_h=0.12, p_c=0.60, min_n=12)),
    ("macro", dict(p_h=0.08, p_c=0.60, min_n=4)),
    ("loot", dict(p_h=0.08, p_c=0.60, min_n=15)),
    ("pot", dict(p_h=0.05, p_c=0.50, min_n=4, quiet=True)),
    ("heal", dict(p_h=0.10, p_c=0.70, min_n=5, quiet=True)),
    ("cure", dict(p_h=0.05, p_c=0.70, min_n=4)),
    ("stand", dict(p_h=0.05, p_c=0.80, min_n=5)),
    ("delay", dict(p_h=0.03, p_c=0.70, min_n=3)),
    ("target", dict(p_h=0.15, p_c=0.70, min_n=20)),
])


def label(sig):
    return {"tele": _("Tela sempre (Bot)"), "hunt": _("Bot"), "macro": _("macro em loop"),
            "loot": _("loot na hora"),
            "pot": _("autopot"), "heal": _("autopot (reação)"), "cure": _("autopot (cura)"),
            "stand": _("levanta na hora"), "delay": _("no-delay"), "target": _("auto-target")}.get(sig, sig)


def posterior(n, k, sig, boost=False):
    """A chance de trapaça depois de `k` casos em `n` chances do sinal `sig`. `boost`: o personagem é figura
    constante no mesmo mapa de caça (os sinais de BOOSTED partem de PRES_BOOST vezes a chance de saída)."""
    s = SIG[sig]
    if n <= 0:
        return 0.0
    k = max(0, min(n, k))
    prior = min(0.5, PRIOR * PRES_BOOST) if boost and sig in BOOSTED else PRIOR
    ll = k * math.log(s["p_c"] / s["p_h"]) + (n - k) * math.log((1.0 - s["p_c"]) / (1.0 - s["p_h"]))
    odds = prior / (1.0 - prior) * math.exp(max(-60.0, min(60.0, ll)))
    return odds / (1.0 + odds)


def merge(*counts):
    """Soma contagens {sinal: [chances, casos]}."""
    out = {}
    for c in counts:
        for sig, (n, k) in (c or {}).items():
            cur = out.setdefault(sig, [0, 0])
            cur[0] += n
            cur[1] += k
    return out


def verdicts(counts, boost=False, ok=None):
    """Os indícios que já dá para mostrar, [(sinal, chance, chances, casos)], o mais forte primeiro. `ok(habilidade)`
    = a parede dela ainda vale? (ver fold)"""
    out = []
    for sig, (n, k) in fold(counts, ok).items():
        if sig in SIG and n >= SIG[sig]["min_n"] and k > 0 and not SIG[sig].get("quiet"):
            p = posterior(n, k, sig, boost)
            if p >= SHOW:
                out.append((sig, p, n, k))
    out.sort(key=lambda v: (-v[1], list(SIG).index(v[0])))
    return out


def pct(p):
    v = 100.0 * min(p, TOP)
    return ("%.1f%%" % v) if v >= 99.0 else ("%.0f%%" % v)


def text(vs, dec=lambda s: s):
    """A lista para a faixa do jogador: "Tela sempre (Bot) 99,9% (25 de 28)" com um indício só (os casos e as
    chances ao lado); com vários, "Tela sempre (Bot) 99,9% · autopot 97%" (a faixa tem pouco lugar)."""
    if len(vs) == 1:
        sig, p, n, k = vs[0]
        return "%s %s (%s)" % (label(sig), dec(pct(p)), _("%d de %d") % (k, n))
    return " · ".join("%s %s" % (label(sig), dec(pct(p))) for sig, p, _n, _k in vs)


def _p10(gaps):
    """O ritmo de um personagem numa habilidade: o intervalo que só 10% das repetições ficam abaixo (ms), ou None
    com poucas."""
    return sorted(gaps)[len(gaps) // 10] if len(gaps) >= DELAY_GAPS else None


def wall(values, seed=None):
    """A parede de uma habilidade: o menor intervalo entre dois usos que a animação do jogo deixa (ms), ou None.
    É a medida no estudo (`seed`); sem medida não há parede (ela não é aprendida sozinha: ver "delay" no começo do
    arquivo). `values` = o ritmo (p10) dos últimos personagens medidos neste PC: com WALL_MIN deles e WALL_NEAR abaixo
    do limite, a medida deixa de valer (o jogo mudou)."""
    if not seed:
        return None
    v = [x for x in values if x > 0]
    if len(v) >= WALL_MIN and sum(1 for x in v if x < DELAY_RATIO * seed) >= WALL_NEAR * len(v):
        return None
    return seed


def fold(counts, ok=None):
    """As contagens com as paredes do no-delay já somadas no sinal "delay". Cada parede guarda as dela à parte:
    "w:<habilidade>" = [blocos, casos] e "w:<habilidade>+" = o troco, [intervalos, rápidos demais], em que cada
    DELAY_BLOCK intervalos somados entre gravações são uma chance (casos quando DELAY_SHARE do troco foi rápido
    demais). `ok(habilidade)` = essa parede ainda vale? A que foi desmentida (o jogo mudou) não soma nada, nem o que
    contou antes."""
    if not counts:
        return {}
    walls = [k for k in counts if k.startswith(WALL_SIG)]
    if not walls:
        return counts
    out = {k: v for k, v in counts.items() if k not in walls}
    cur = list(out.get("delay") or (0, 0))
    for k in walls:
        n, hits = counts[k]
        rest = k.endswith("+")
        key = k[len(WALL_SIG):-1] if rest else k[len(WALL_SIG):]
        if ok is not None and not ok(int(key) if key.isdigit() else key):
            continue
        if rest:
            blocks = n // DELAY_BLOCK
            cur[0] += blocks
            cur[1] += blocks if hits >= DELAY_SHARE * n else 0
        else:
            cur[0] += n
            cur[1] += hits
    if cur[0]:
        out["delay"] = cur
    return out


def _fast_run(run):
    """Uma rajada de usos do mesmo item (os instantes, em ordem) está acima do que o jogo deixa?"""
    gaps = sorted(b - a for a, b in zip(run, run[1:]))
    if gaps[len(gaps) // 2] >= POT_FAST_MS:
        return False
    best, j = 0, 0
    for i in range(len(run)):
        while run[i] - run[j] > 1000:
            j += 1
        best = max(best, i - j + 1)
    return best >= POT_PER_S


_SECONDARY = {}


def secondary(skill):
    """O id é o do dano de uma área ou do efeito de outra habilidade (data/skill.json: "parent")? Esse dano vem em
    pulsos da área (duas áreas no chão dobram o ritmo), não é um uso a cada pacote."""
    got = _SECONDARY.get(skill)
    if got is None:
        import meter
        got = _SECONDARY[skill] = bool((meter.SKILLS.get(str(skill)) or {}).get("parent"))
    return got


def _others_median(s, j):
    """A mediana de `s` (ordenada, dois itens ou mais) sem o item de índice j."""
    n = len(s) - 1
    at = lambda k: s[k if k < j else k + 1]    # noqa: E731 - o k-ésimo do resto
    return at(n // 2) if n % 2 else (at(n // 2 - 1) + at(n // 2)) / 2.0


def _fast_pace(run):
    """Uma série de usos da mesma habilidade (os instantes, em ordem) passa dos 5 por segundo do começo ao fim?"""
    span = run[-1] - run[0]
    if span <= 0 or (len(run) - 1) * 1000.0 / span < PACE_PER_S:
        return False
    gaps = sorted(b - a for a, b in zip(run, run[1:]))
    return gaps[len(gaps) // 2] <= PACE_GAP_MS


def _minus(a, b):
    """Contagens `a` menos as `b` (nunca abaixo de zero)."""
    out = {}
    for sig, (n, k) in (a or {}).items():
        dn, dk = (b or {}).get(sig, (0, 0))
        if n - dn > 0:
            out[sig] = [n - dn, max(0, min(n - dn, k - dk))]
    return out


def evidence(c, base=None, fast_ok=None, why=None, own=False):
    """O que uma gravação mostra de cada personagem: ({aid: {sinal: [chances, casos]}}, {(aid, habilidade): ritmo}).
    `base(habilidade)` = a parede da habilidade (ms; ou da cadeia do Estigma, CHAIN) ou None quando não há;
    `fast_ok(habilidade)` = a regra dos 5 por segundo vale para ela? (sem isso, só as medidas no estudo). Quem grava
    fica de fora, a não ser com `own`: aí ele entra no no-delay, e só nele. O no-delay das paredes vem à parte, por
    parede ("w:<habilidade>" e o troco "w:<habilidade>+": ver fold). `why` (uma lista, para estudo) recebe de cada caso de
    no-delay (aid, habilidade ou CHAIN, parede ou None, intervalos, rápidos demais, a série mais rápida em usos por
    segundo)."""
    me = c.me
    ents = c.entities
    out = collections.defaultdict(dict)

    def add(aid, sig, hit):
        cur = out[aid].setdefault(sig, [0, 0])
        cur[0] += 1
        cur[1] += 1 if hit else 0

    pcs = {}

    def is_pc(aid):
        got = pcs.get(aid)
        if got is None:
            e = ents.get(aid)
            got = pcs[aid] = e is not None and e.kind == "pc" and aid != me
        return got

    # um passo só pelos golpes (nos monstros, e os de jogador em jogador, que o medidor guarda à parte): os usos de
    # cada habilidade, o primeiro golpe em cada alvo, quem levou o Windmill, o que cada um fez e quando levou dano
    struck = collections.defaultdict(list)     # (aid, habilidade) -> instantes dos golpes (fora os ids secundários)
    cmds = collections.defaultdict(list)       # (aid, habilidade) -> instantes dos usos sem dano e dos usos no chão
    last = {}                                  # (aid, habilidade) -> o último golpe com ela, em qualquer alvo
    did = collections.defaultdict(list)        # aid -> [(t, 2 mirou / 1 acertou sem mirar / 0 às cegas)]: as visitas
    greed = collections.defaultdict(list)      # aid -> instantes em que usou a Ganância
    taken = collections.defaultdict(list)      # aid -> instantes em que levou dano
    first = {}
    wind = collections.defaultdict(list)
    many = {}
    hits = []
    put = hits.append
    for h in list(c.hits):
        if h.out:
            put((h.t, h.raw, h.dst_raw, h.skill))
        elif h.dmg > 0 and not h.miss:
            dst = h.dst_raw if is_pc(h.dst_raw) else h.dst
            if is_pc(dst):
                taken[dst].append(h.t)
    pvp = list(getattr(c, "pvp_hits", ()))
    if pvp:
        hits = sorted(hits + pvp)
        for t, _src, dst, _skill in pvp:
            if is_pc(dst):
                taken[dst].append(t)
        for ts in taken.values():
            ts.sort()
    # o laço mais pesado da conta (um passo por golpe): as consultas vão direto nos dicionários, sem chamar função
    sec = {0: False}                           # habilidade -> é id secundário? (o ataque básico não é)
    mine, mine_skill = None, 0                 # os golpes de quem grava com a habilidade da vez (só com `own`)
    for t, src, _dst, _skill in hits:
        if pcs.get(src) or (src not in pcs and is_pc(src)):
            k = (src, t // 80)
            many[k] = many.get(k, 0) + 1
    for t, src, dst, skill in hits:
        if skill == WINDMILL:
            wind[dst].append(t)
        if not pcs[src] if src in pcs else not is_pc(src):
            if own and skill and src == me:    # quem grava: só os usos, para o no-delay
                if skill != mine_skill:
                    area = sec.get(skill)
                    if area is None:
                        area = sec[skill] = secondary(skill)
                    if area:
                        continue
                    mine_skill, mine = skill, struck[(src, skill)]
                mine.append(t)
            continue
        did[src].append((t, 1 if skill else 2))     # o ataque básico tem alvo; o golpe de habilidade pode ser de área
        area = sec.get(skill)
        if area is None:
            area = sec[skill] = secondary(skill)
        if skill and not area:
            struck[(src, skill)].append(t)
        key = (src, dst)
        if key not in first:
            # "novo": com o ataque básico sempre; com habilidade, só se ele não vinha batendo com ela (quem já está
            # usando uma área ou repetindo a skill acerta na hora o que nascer ali, sem mirar em nada)
            fresh = not area and (not skill or t - last.get((src, skill), -TARGET_FRESH_MS) >= TARGET_FRESH_MS)
            b = t // 80
            first[key] = (t, many.get((src, b), 0) + many.get((src, b - 1), 0) + many.get((src, b + 1), 0), fresh)
        if skill:
            last[(src, skill)] = t
    def aim(target, src):
        """2 = a habilidade teve alvo em outro (monstro ou jogador) ou num lugar do chão; 0 = em si mesmo, em nada."""
        if not target:
            return 2
        if target == src:
            return 0
        e = ents.get(target)
        return 2 if e is not None and e.kind in ("mob", "pc") else 0

    for u in list(c.uses):                     # (t, dono, quem usou, alvo, habilidade): os usos sem dano e no chão
        src, skill = u[2], u[4]
        if skill and is_pc(src):
            if skill not in SKIP_ACTS:
                did[src].append((u[0], aim(u[3], src)))
            elif skill == GREED:
                greed[src].append(u[0])
            if not secondary(skill):           # o pulso de uma área também chega como "uso sem dano": não é pedido
                cmds[(src, skill)].append(u[0])
        elif skill and own and src == me and not secondary(skill):
            cmds[(src, skill)].append(u[0])
    for u in list(c.casts):                    # a conjuração também é ação (mas não um uso a mais)
        src, skill = u[2], u[4]
        if skill and skill not in SKIP_ACTS and is_pc(src):
            did[src].append((u[0], aim(u[3], src) if u[3] else 0))
    # os usos de cada habilidade: os pedidos (sem dano, ou no chão) quando existem, que são um por uso; senão os
    # golpes dela (um id secundário, de pulso de área, não entra)
    uses = {}
    for src_of in (struck, cmds):
        for key, raw in src_of.items():
            if src_of is cmds:
                raw.sort()
            ts = [raw[0]]
            for t in raw[1:]:
                if t - ts[-1] > USE_MS:
                    ts.append(t)
            uses[key] = ts

    # o loot: cada item pego por alguém, com a queda vista, é uma chance; e o item pego um a um (o que some junto com
    # a Ganância não conta) diz que naquela visita ele mirou em algo
    picked = collections.defaultdict(list)     # aid -> instantes em que pegou um item um a um
    for gs in greed.values():
        gs.sort()
    for dr in list(c.drops):
        by, gone = dr.get("by"), dr.get("gone")
        if by is None or gone is None or not is_pc(by):
            continue
        if dr.get("fell"):
            add(by, "loot", gone - dr["t"] < LOOT_MS)
        gs = greed.get(by)
        if gs:
            i = bisect.bisect_left(gs, gone - GREED_MS[1])
            if i < len(gs) and gs[i] <= gone + GREED_MS[0]:
                continue
        picked[by].append(gone)

    # as visitas: fugir ao ser visto (sumir por teleporte logo depois de aparecer, tenha feito algo ou não) e a saída
    # no relógio (do último golpe ao teleporte, sempre o mesmo tempo): do bot de caça nas visitas em que ele mirou ou
    # acertou algo, do macro em loop nas visitas às cegas (agiu sem alvo e não acertou nada)
    for aid, spans in list(c.pc_spans.items()):
        if not is_pc(aid):
            continue
        acts = did.get(aid)
        if acts:
            acts.sort()
        ts = [a[0] for a in acts] if acts else ()
        pk = picked.get(aid)
        if pk:
            pk.sort()
        rows = []                              # (do último golpe ao teleporte, 2 mirou / 1 acertou sem mirar / 0 às cegas)
        for a, b, how in list(spans):
            if b is None:
                continue
            if how == 3 and ts:
                i = bisect.bisect_right(ts, b) - 1
                if i >= 0 and ts[i] >= a:
                    top = max(k for _t, k in acts[bisect.bisect_left(ts, a):i + 1])
                    if top < 2 and pk:
                        j = bisect.bisect_left(pk, a)
                        if j < len(pk) and pk[j] <= b:
                            top = 2
                    rows.append((b - ts[i], top))
            if how is None and b - a < TELE_MS:
                continue                       # quem grava cortou cedo: não dá para saber
            add(aid, "tele", how == 3 and b - a < TELE_MS)
        if len(rows) >= MACRO_MIN:
            rows.sort()
            ranked = [r[0] for r in rows]      # cada saída contra a mediana das OUTRAS: sem viés de escolher a faixa
            off = [abs(e - _others_median(ranked, j)) for j, e in enumerate(ranked)]
            blind = (MACRO_SHARE * sum(1 for r in rows if r[1] == 0) >= len(rows)
                     and any(r[1] == 0 and d <= MACRO_EXIT_MS for r, d in zip(rows, off)))
            hunt = len(rows) >= HUNT_MIN
            for (_e, top), d in zip(rows, off):
                if top == 2 or (top == 1 and not blind):
                    if hunt:
                        add(aid, "hunt", d <= HUNT_EXIT_MS)
                elif top == 0:
                    add(aid, "macro", d <= MACRO_EXIT_MS)

    # os itens usados: a rajada do mesmo item (autopot pelo ritmo), o item logo depois de um golpe isolado (pela
    # reação) e o item de cura logo depois de um estado negativo
    by_item = collections.defaultdict(list)
    for t, aid, item in list(c.item_uses):
        if item not in POT_SKIP and is_pc(aid):
            by_item[(aid, item)].append(t)
    bad = collections.defaultdict(list)
    for t, aid, _bits in list(getattr(c, "health", ())):
        if is_pc(aid):
            bad[aid].append(t)
    for (aid, item), ts in by_item.items():
        ts.sort()
        if len(ts) >= POT_RUN:
            run = [ts[0]]
            for t in ts[1:] + [None]:
                if t is not None and t - run[-1] < POT_GAP_MS:
                    run.append(t)
                    continue
                if len(run) >= POT_RUN:
                    add(aid, "pot", _fast_run(run))
                run = [t]
        if item in CURE_ITEMS:
            st = bad.get(aid)
            for t in ts if st else ():
                i = bisect.bisect_right(st, t) - 1
                if i >= 0 and t - st[i] <= CURE_MAX_MS:
                    add(aid, "cure", t - st[i] < CURE_MS)
                    del st[:i + 1]             # cada estado é respondido uma vez só
        if item in HEAL_SKIP:
            continue
        tk = taken.get(aid)
        if not tk:
            continue
        prev = None
        for t in ts:
            fresh = prev is None or t - prev >= HEAL_QUIET_MS
            prev = t
            if not fresh:
                continue
            i = bisect.bisect_right(tk, t) - 1
            if i < 0 or t - tk[i] > HEAL_MAX_MS or (i > 0 and tk[i] - tk[i - 1] < HEAL_QUIET_MS):
                continue
            add(aid, "heal", t - tk[i] < HEAL_MS)

    # no-delay. (1) As paredes de animação: os intervalos entre usos seguidos de uma habilidade com parede (e, na
    # cadeia do Inquisidor, do Estigma à próxima da cadeia) cortados em blocos de DELAY_BLOCK; cada bloco é uma chance
    # e é um caso com DELAY_SHARE deles abaixo de DELAY_RATIO da parede. O que sobra vai no troco da parede, que o
    # arquivo soma entre gravações. (2) A regra dos 5 por segundo: uma série longa numa habilidade em que ela vale
    # (e que não tem parede) é uma chance por gravação, e um caso quando passa do ritmo
    rates = {}
    wall_of = base if base is not None else BASE_SEED.get
    series = []
    chain = collections.defaultdict(list)
    for (aid, skill), ts in uses.items():
        if skill in SKIP_ACTS:
            continue
        if len(ts) > 1:
            series.append((aid, skill, [b - a for a, b in zip(ts, ts[1:])]))
        if skill in CHAIN_TO:
            chain[aid].extend((t, skill) for t in ts)
    if chain:
        other = collections.defaultdict(list)  # o que cada um deles usou de fora da cadeia
        for (aid, skill), ts in uses.items():
            if aid in chain and skill not in CHAIN_TO:
                other[aid].extend(ts)
        for aid, line in chain.items():
            line.sort()
            oth = sorted(other[aid]) if aid in other else ()
            seen = sorted(s[0] for s in c.pc_spans.get(aid, ())) if aid != me else None
            gaps = []
            for a, b in zip(line, line[1:]):
                if a[1] != CHAIN_FROM:
                    continue
                t = a[0]
                if oth:
                    i = bisect.bisect_left(oth, t - CHAIN_CUT_MS)
                    if i < len(oth) and oth[i] < b[0]:
                        continue               # outra habilidade por perto: a Técnica da Mão Explosiva corta a espera
                if seen is not None:
                    i = bisect.bisect_right(seen, t) - 1
                    if i < 0 or t - seen[i] < CHAIN_CUT_MS:
                        continue               # acabou de aparecer: não dá para saber o que ele usou antes
                gaps.append(b[0] - t)
            series.append((aid, CHAIN, gaps))
    walled = set()
    for aid, key, gaps in series:
        gaps = [g for g in gaps if g < DELAY_GAP_MAX]
        if not gaps:
            continue
        if len(gaps) >= DELAY_GAPS:
            rates[(aid, key)] = _p10(gaps)
        top = wall_of(key)
        if not top:
            continue
        walled.add((aid, key))
        sig = WALL_SIG + str(key)              # cada parede conta à parte: desmentida depois, some com o que contou
        lim = DELAY_RATIO * top
        full = len(gaps) - len(gaps) % DELAY_BLOCK
        for i in range(0, full, DELAY_BLOCK):
            fast = sum(1 for g in gaps[i:i + DELAY_BLOCK] if g < lim)
            hit = fast >= DELAY_SHARE * DELAY_BLOCK
            add(aid, sig, hit)
            if hit and why is not None:
                why.append((aid, key, top, DELAY_BLOCK, fast, 0.0))
        if full < len(gaps):
            cur = out[aid].setdefault(sig + "+", [0, 0])
            cur[0] += len(gaps) - full
            cur[1] += sum(1 for g in gaps[full:] if g < lim)
    for (aid, skill), ts in uses.items():
        if len(ts) < PACE_RUN or skill in SKIP_ACTS or (aid, skill) in walled:
            continue
        if not (fast_ok(skill) if fast_ok is not None else skill in PACE_SEED):
            continue
        hit, runs, top = False, 0, 0.0
        run = [ts[0]]
        for t in ts[1:] + [None]:
            if t is not None and t - run[-1] < PACE_GAP_MAX:
                run.append(t)
                continue
            if len(run) >= PACE_RUN:
                runs += 1
                if _fast_pace(run):
                    hit = True
                    top = max(top, (len(run) - 1) * 1000.0 / (run[-1] - run[0]))
            run = [t]
        if runs:
            add(aid, "delay", hit)
            if hit and why is not None:
                why.append((aid, skill, None, len(ts), 0, top))

    # auto-target: o primeiro golpe de alvo único num alvo que apareceu com o atacante já à vista
    spawned = c.spawned
    for (src, dst), (t, around, fresh) in first.items():
        if around > 1 or not fresh or dst in c.at_start:
            continue
        e = ents.get(dst)
        if e is None or e.kind not in ("mob", "pc") or (e.kind == "mob" and e.job in TARGET_SKIP_MOBS):
            continue
        if e.kind == "pc":
            spans = c.pc_spans.get(dst)
            born = next((a for a, _b, _h in reversed(spans) if a <= t), None) if spans else None
        else:
            born = spawned.get(dst)
        seen = spawned.get(src)
        if not born or seen is None or seen > born - SEEN_BEFORE_MS:
            continue
        d = t - born
        if 0 <= d <= TARGET_MAX_MS:
            add(src, "target", d < TARGET_MS)

    # levantar na hora: cada sentar forçado pelo Windmill é uma chance
    if wind:
        sat = {}
        for t, aid, act in list(c.poses):
            if act == 2:
                if is_pc(aid) and any(SIT_AFTER_MS[0] <= t - w <= SIT_AFTER_MS[1] for w in wind.get(aid, ())):
                    sat[aid] = t
            elif aid in sat:
                add(aid, "stand", t - sat.pop(aid) < STAND_MS)
    return dict(out), rates


def presence(c):
    """{aid: [mapas]}: em que mapas de caça cada personagem foi visto nesta gravação. Mapa de caça = aquele em que
    alguém bateu em monstro enquanto quem grava esteve lá; cidades e instâncias (nome com "@") ficam de fora."""
    spans = c.map_spans()
    if not spans:
        return {}
    ht = [h.t for h in list(c.hits) if h.out]
    hunt = []
    for a, b, name in spans:
        i = bisect.bisect_left(ht, a)
        hunt.append("@" not in (name or "") and i < len(ht) and ht[i] < b)
    if not any(hunt):
        return {}
    starts = [s[0] for s in spans]
    ents, me = c.entities, c.me
    out = {}
    for aid, sp in list(c.pc_spans.items()):
        e = ents.get(aid)
        if e is None or e.kind != "pc" or aid == me:
            continue
        for a, _b, _how in list(sp):
            i = bisect.bisect_right(starts, a) - 1
            if i >= 0 and hunt[i]:
                out.setdefault(aid, set()).add((spans[i][2] or "").strip().lower())
    return {aid: sorted(m) for aid, m in out.items()}


class Store:
    """As contagens somadas de todas as gravações, por personagem (o id do personagem, sem o nome), num arquivo só
    deste PC: {"chars": {gid: {job, last, sig: {sinal: [chances, casos]}}}, "seen": [gravações já somadas],
    "open": {gravação: {gid: contagens}} (a parte das últimas OPEN_MAX: a mesma gravação somada de novo, uma sessão
    que seguiu depois de deixada para trás, troca a parte velha pela nova), "base": {habilidade: {gid: ritmo}},
    "wall": {habilidade com parede: [[gid, ritmo], ...]} (os últimos WALL_KEEP medidos, o mais novo no fim)}."""

    def __init__(self, path):
        self.path = path
        self.data = self._empty()
        try:
            with open(path, encoding="utf-8") as f:
                got = json.load(f)
            if isinstance(got, dict) and isinstance(got.get("chars"), dict) and got.get("v") == VERSION:
                self.data.update(got)
        except (OSError, ValueError):
            pass
        for k, kind in (("chars", dict), ("seen", list), ("open", dict), ("base", dict), ("pres", dict),
                        ("wall", dict)):
            if not isinstance(self.data.get(k), kind):
                self.data[k] = kind()
        self._seen = set(self.data["seen"])
        self._floor = {}
        self._fast = {}
        self._verdict = {}
        self.dirty = False

    @staticmethod
    def _empty():
        return dict(v=VERSION, chars={}, seen=[], open={}, base={}, pres={}, wall={})

    def has(self, rec_key):
        return rec_key in self._seen

    def counts(self, gid):
        e = self.data["chars"].get(str(gid)) if gid else None
        return e.get("sig") if e else None

    def view(self, gid, rec_key=None, live=None):
        """As contagens de um personagem com a gravação aberta por cima: o guardado (menos a parte velha desta mesma
        gravação) mais o que ela mostra agora. Uma gravação antiga, já somada e sem a parte guardada, não soma de
        novo."""
        tot = self.counts(gid) or {}
        if not rec_key or not live:
            return tot
        old = self.data["open"].get(rec_key)
        if old is not None:
            return merge(_minus(tot, old.get(str(gid))), live)
        if rec_key in self._seen:
            return tot
        return merge(tot, live)

    def marked(self, gid):
        """Os indícios guardados de um personagem (para a marca na lista): a conta fica guardada até o arquivo mudar."""
        got = self._verdict.get(gid)
        if got is None:
            got = self._verdict[gid] = verdicts(self.counts(gid), self.boost(gid), self.wall_ok)
        return got

    def maps(self, gid):
        """{mapa: [gravações, dias, último dia]}: onde o personagem foi visto."""
        e = self.data["chars"].get(str(gid)) if gid else None
        return (e.get("maps") or {}) if e else {}

    def boost(self, gid):
        """Figura constante num mapa de caça: visto em PRES_DAYS dias ou mais no mesmo mapa."""
        return any(v[1] >= PRES_DAYS for v in self.maps(gid).values())

    def fast_ok(self, skill):
        """A regra dos 5 usos por segundo vale para esta habilidade? Só para a que já foi medida em BASE_MIN
        personagens e em que menos de um terço deles chega a esse ritmo (as que mandam um pacote por golpe "passam"
        de 5 por segundo com todo mundo), ou para as medidas no estudo."""
        got = self._fast.get(skill)
        if got is None:
            v = list((self.data["base"].get(str(skill)) or {}).values())
            got = self._fast[skill] = skill in PACE_SEED or (
                len(v) >= BASE_MIN and 3 * sum(1 for x in v if x <= PACE_GAP_MS) < len(v))
        return got

    def base(self, skill):
        """A parede de uma habilidade (ou da cadeia do Estigma, CHAIN): a medida no estudo, enquanto os últimos
        personagens medidos aqui não a desmentem; senão None (ver wall)."""
        if skill in self._floor:
            return self._floor[skill]
        got = self._floor[skill] = wall([x[1] for x in self.data["wall"].get(str(skill)) or ()], BASE_SEED.get(skill))
        return got

    def wall_ok(self, skill):
        """A parede desta habilidade ainda vale? O que foi contado por uma parede desmentida deixa de valer (fold)."""
        return self.base(skill) is not None

    def absorb(self, rec_key, ev, rates, who, now=None, seen=None, day=""):
        """Soma uma gravação. A mesma de novo troca a parte dela pela conta nova (enquanto for uma das últimas
        OPEN_MAX; depois disso ela não soma mais). `who(aid)` = (id do personagem, classe) ou None. `seen` =
        {aid: [mapas de caça em que foi visto]} (presence) e `day` = o dia da gravação ("2026-12-19")."""
        if not rec_key:
            return False
        chars = self.data["chars"]
        old = self.data["open"].pop(rec_key, None)
        if old is None and rec_key in self._seen:
            return False
        for gid, counts in (old or {}).items():
            e = chars.get(gid)
            if e is not None:
                e["sig"] = _minus(e.get("sig"), counts)
        now = int(now or time.time())
        part = {}
        for aid, counts in ev.items():
            w = who(aid)
            if not w or not w[0]:
                continue
            gid = str(w[0])
            part[gid] = merge(part.get(gid), counts)
            e = chars.setdefault(gid, dict(job=w[1], last=now, sig={}))
            e["job"], e["last"] = w[1] or e.get("job"), now
            e["sig"] = merge(e.get("sig"), counts)
        self.data["open"][rec_key] = part
        while len(self.data["open"]) > OPEN_MAX:
            del self.data["open"][next(iter(self.data["open"]))]
        # a presença: cada mapa conta uma vez por gravação (a parte guardada diz o que desta gravação já contou)
        was = self.data["pres"].get(rec_key) or {}
        for aid, maps in (seen or {}).items():
            w = who(aid)
            if not w or not w[0]:
                continue
            gid = str(w[0])
            had = was.setdefault(gid, [])
            e = chars.setdefault(gid, dict(job=w[1], last=now, sig={}))
            e["last"] = now
            mine = e.setdefault("maps", {})
            for m in maps:
                if m in had:
                    continue
                had.append(m)
                cur = mine.setdefault(m, [0, 0, ""])
                cur[0] += 1
                if day != cur[2] or not cur[1]:
                    cur[1] += 1
                    cur[2] = day
            if len(mine) > PRES_MAPS:
                for m in sorted(mine, key=lambda k: (mine[k][0], mine[k][1]))[:len(mine) - PRES_MAPS]:
                    del mine[m]
        if was:
            self.data["pres"][rec_key] = was
        for key in [k for k in self.data["pres"] if k not in self.data["open"]]:
            del self.data["pres"][key]
        self._verdict = {}
        self.dirty = True
        for (aid, skill), rate in rates.items():
            w = who(aid)
            if w and w[0]:
                d = self.data["base"].setdefault(str(skill), {})
                d[str(w[0])] = min(rate, d.get(str(w[0]), rate))
                if skill in BASE_SEED:         # os últimos medidos em cada parede: o mais novo no fim
                    rec = self.data["wall"].setdefault(str(skill), [])
                    rec[:] = [x for x in rec if x[0] != str(w[0])] + [[str(w[0]), rate]]
                    del rec[:-WALL_KEEP]
        self._floor = {}
        self._fast = {}
        if rec_key not in self._seen:
            self._seen.add(rec_key)
            self.data["seen"].append(rec_key)
            if len(self.data["seen"]) > SEEN_MAX:
                self.data["seen"] = self.data["seen"][-SEEN_MAX:]
                self._seen = set(self.data["seen"])
        return True

    def save(self, now=None):
        if not self.dirty:
            return
        self.dirty = False
        now = now or time.time()
        old = now - KEEP_DAYS * 86400
        chars = self.data["chars"]
        for gid in [g for g, e in chars.items()
                    if e.get("last", 0) < old and not any(k for _n, k in (e.get("sig") or {}).values())
                    and not any(v[1] >= PRES_DAYS for v in (e.get("maps") or {}).values())]:
            del chars[gid]
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, separators=(",", ":"))
            os.replace(tmp, self.path)
        except OSError:
            pass

    def clear(self):
        self.data = self._empty()
        self._seen, self._floor, self._fast, self._verdict = set(), {}, {}, {}
        self.dirty = True
        self.save()

    def listing(self, extra=None):
        """Os personagens com algum indício à mostra, [(classe, [(sinal, chance, chances, casos)], visto por
        último, id)], o mais forte primeiro. `extra` = {id: contagens} da gravação aberta, ainda não somada."""
        out = []
        gids = set(self.data["chars"]) | {str(g) for g in (extra or {})}
        for gid in gids:
            e = self.data["chars"].get(gid) or {}
            vs = verdicts(merge(e.get("sig"), (extra or {}).get(int(gid)) if gid.isdigit() else None),
                          self.boost(gid), self.wall_ok)
            if vs:
                out.append((e.get("job") or 0, vs, e.get("last") or 0, gid))
        out.sort(key=lambda r: (-r[1][0][1], -r[1][0][3], r[3]))
        return out

    def watched(self):
        return len(self.data["chars"])
