# Replay Master — detalhes técnicos

Como o programa chega aos números. Para usar o programa, veja o [README](../README.md).

## Análise completa, aba por aba

Janela separada, atualizada ao vivo, com as mesmas contas do Ragna Recap
(conferidas contra o site com o mesmo replay). O recorte pode ser a sessão
inteira, o último encontro (acompanha a luta) ou um encontro anterior. Cada
jogador tem uma cor fixa em todas as tabelas e gráficos. Ctrl + roda muda o
tamanho de tudo; os cartões se reorganizam conforme a largura. **Copiar
ranking** copia o ranking do recorte em texto (para colar no Discord/WhatsApp).

- **Resumo:** o seu dano e % do grupo, DPS em combate, DPS ativo e do 1º ao último golpe,
  acertos/erros, maior golpe (skill e alvo), skill mais usada, abates, dano
  recebido, mortes, conjuração, pós-conjuração, tentativas com a skill em
  recarga, itens usados, XP e drops, os chefes do recorte, seus maiores golpes
  e de onde veio o dano que você levou.
- **Jogadores:** dano, DPS, DPS ativo, %, acertos, erros, críticos, maior golpe,
  dano recebido, mortes e abates (golpe fatal). Para o jogador escolhido:
  habilidades (acertos, dano total e médio, hits médios, cast médio), monstros
  atingidos, suporte e itens usados, dano recebido, buffs e a linha do tempo
  de todos.
- **Equipamento:** tudo o que quem gravou vestia (refino, cartas, opções, grau,
  visuais e sombrios), cada item com o ícone do jogo instalado, e o personagem
  desenhado com os sprites do jogo instalado
  (classe, cabelo e cores, roupa, chapéus, capa, arma e escudo), animado: gire e
  escolha a ação (andando, parado, sentado, atacando...).
- **Monstros:** dano recebido, acertos, atacantes, HP máx., tempo até abate e
  quem abateu. O monstro escolhido aparece animado (parado, andando ou
  atacando), com o que o grupo fez nele e o que ele fez (dano causado,
  jogadores mortos, maior golpe e quem mais apanhou). Os quadros são montados
  pelo GDI+ do Windows (`gdip.py`), com suavização, a partir do `.spr` e do
  `.act` do jogo instalado. Para o monstro escolhido:
  - dano por jogador (barras);
  - linha do tempo, uma linha por jogador, com as trocas de fase marcadas;
  - habilidades usadas contra ele (por jogador e classe);
  - habilidades do próprio monstro: com dano, de suporte/debuff ("usos sem
    dano"), alvos e tempo de conjuração, com filtro por alvo.
- **Drops:** um quadro para cada destino: o que você pegou, o que outros
  jogadores pegaram e o que ficou no chão, mais o resumo por item.
- **XP:** o replay não grava a XP ganha, só a XP total no início de cada
  gravação. A aba mostra o nível e o % do nível, a XP exata até a próxima
  gravação do mesmo personagem e uma estimativa dos abates (XP de cada monstro
  pelo rAthena e Divine Pride, penalidade de nível e a sua parte do dano) vezes
  os bônus: evento do servidor, VIP, Cetro do Coração Lunar, Kafra Buff,
  manuais (o maior vale), Banquete de Njord, Milagre e o texto dos equipamentos,
  visuais e cartas. Os que aparecem no replay são detectados sozinhos. Também
  dá para usar o fator medido entre duas gravações seguidas ou um valor fixo.
  XP por minuto em % do nível, XP por hora, XP por monstro e gráfico no tempo.
  O **simulador** refaz a conta do recorte trocando um bônus de cada vez: cada
  bônus começa "como foi" (valendo só no tempo em que esteve ativo na gravação)
  e pode passar a valer o tempo todo, com o % escolhido, ou ficar desligado. Os
  abates são os mesmos; só o fator de cada um muda.
- **Linha do tempo:** uma luta contra chefe no tempo, com gráficos e marcações
  sobrepostos (`timeline.py` e `timeline_ui.py`). Em cima, as curvas: DPS do
  grupo, DPS de cada jogador escolhido, HP estimado do chefe (pelo dano visto) e
  dano recebido pelo grupo. Embaixo, uma faixa por marcação, cada uma ligável:
  status no chefe (Garra Sombria, Pólen, Avanço Sísmico, Dor Máxima, Cometa e os
  outros debuffs que apareceram), mortes e ressurreições (na cor do jogador),
  skills do chefe, dano devolvido pela Dor Máxima (por onda, com o total),
  usos da Garra Sombria, golpes fortes (≥ 0,5% do HP) e Elo Celestial; linhas
  tracejadas marcam as fases e o clímax. Arrastar no gráfico ou girar a roda
  aproxima (a média encolhe junto, para ver o que acontece em menos de 1 s);
  duplo clique volta. Passar o mouse mostra quanto tempo depois do começo da
  fase (e da luta) foi, os valores, os status ativos e os eventos daquele
  instante. A fase começa quando o monstro dela aparece (o pacote de
  aparecimento, até 15 s antes do primeiro golpe; o chefe já pode agir antes de
  apanhar). A lista embaixo traz cada evento com décimo de segundo e o tempo
  desde o começo da fase; clicar num evento marca o instante no gráfico, e
  clicar no gráfico leva a lista até ali.
  - **Alívio do chefe:** o Betelgeuse usa o Alívio assim que cada fase aparece
    (nível 3 em quase todos os replays) e o refaz um nível acima a cada Alma
    invocada (e um abaixo a cada Alma morta). O status no chefe (1166) traz a
    redução de dano: 10% por nível, até 99%. A faixa "Alívio (redução de dano)"
    mostra cada trecho com a redução. O nível inicial é a opção Defesa da
    dificuldade, que é separada da Saúde (HP), por isso não serve para deduzir
    o HP.
  - **HP do chefe no replay:** o servidor esconde o HP dos monstros (manda -1 no
    pacote de aparecimento e nunca a barra de HP, 0x0977), e o Betelgeuse não
    usa nenhuma skill de cura nos replays. Por isso o HP vem da dificuldade e o
    que ele perde vem do dano visto.
- **Buffs e Debuffs:** ranking de quanto dano cada efeito rendeu (Garra Sombria,
  Pólen, Avanço Sísmico, Cometa, Lex Aeterna...), por fase da luta, com os buffs
  em ordem (dano, suporte do grupo, classe, consumíveis, serviços) e o efeito
  de cada um com o texto do próprio jogo. Mais:
- **Buffs:** seus buffs com o % do tempo em combate (vivo) em que estiveram
  ativos, quantas vezes foram aplicados, se já estavam no início e quanto falta
  para acabar (ao vivo). Buffs de grupo (a lista do simulador da LATAM Tools) e
  consumíveis com menos de 80% aparecem em vermelho. Embaixo, os debuffs no
  monstro escolhido com o % do tempo em que ele estava apanhando, com os nomes
  do simulador (Cometa, Pólen, Gravitação, Geladinho, Empalamento, Infecção,
  Intoxicação, Oratio, Ataque Surpresa...) e o nome do cliente entre parênteses.
  O Impacto Explosivo não aparece: o jogo não manda um status para ele. Status
  de sistema (pós-conjuração, recarga de item) ficam de fora.
- **Mortes:** cada morte de jogador com a causa, o golpe fatal, o HP antes e o
  **overkill** (quanto o golpe passou do HP que restava). O recap mostra os 10 s
  antes da morte: golpes recebidos, HP e efeitos ativos. HP só é conhecido para
  você e para o seu grupo. Mortes pela **União Solar, Lunar e Estelar** (Mestre
  Taekwon: cada ataque custa 2% do HP máx. e atacar com 20% ou menos mata) são
  reconhecidas pela opção "voando" que o servidor manda, com o HP no ataque e o
  HP gasto pela União. **Armadilhas do mapa** (Torre da Constelação: dano em %
  do HP máx., irredutível, de 8% a 80% conforme a dificuldade e o HP do chefe)
  não mandam pacote de dano, só um efeito (537) e a queda de HP no mesmo
  instante; o recap mostra a % e estima o overkill da armadilha que matou a
  partir das que não mataram. Outras quedas de HP sem golpe aparecem como "HP
  perdido (efeitos no momento: N)" — os efeitos de outros encontros (ex.: OGH)
  ganham nome em `rrf.MAP_DAMAGE_EFFECTS` quando forem identificados. Quando
  não há explicação no replay, o recap diz isso em vez de inventar uma causa.
- **Testes:** histórico de testes de build guardado no PC
  (`%APPDATA%\RODpsMeter\testes.json`). Encontros contra os bonecos de treino
  são salvos sozinhos; qualquer recorte pode ser salvo com um rótulo. Cada teste
  guarda DPS, skills, buffs, atributos, conjuração, pós-conjuração, recarga,
  itens usados e o equipamento vestido (refino, cartas, encantamentos, grau e
  opções). Escolha o teste A e o teste B: ficam lado a lado, cada um com o
  equipamento (slots diferentes em destaque) e os números, com a diferença em %.
- **Cartões** (`cards.py`, `ui_cards.py`): cada cartão do widget tem um
  interruptor, com a prévia desenhada pelas mesmas funções do widget. Os
  **efeitos acompanhados** são status (em quem grava, no alvo ou em qualquer
  um) e áreas no chão; cada um aparece como contador no fim da lista, na faixa
  fixa ou em um cartão. O tempo que falta vem do próprio pacote de status
  (Garra Sombria 20 s, Cometa 20 s, Pólen 30 s); quando o jogo não manda a
  duração, aparece o tempo ativo. Só valem durante a gravação. Um
  **consumível** é acompanhado pelo item, com o nome que a pessoa conhece: o
  aviso de uso (`0x01C8`) chega no mesmo instante que os status que o item
  liga em quem usou (cerca de 50 ms depois nos pergaminhos que conjuram uma
  skill), e o contador segue esses status. O que cada item liga fica guardado
  em `efeitos_dos_itens.json`, para reconhecer o efeito que já estava ativo
  quando a gravação começa.
- **O que o replay traz sobre conjuração** (`stats.py`): o tempo total de cada
  conjuração (sem separar fixa e variável), a recarga de cada skill de quem
  grava, a pós-conjuração de base e a reduzida, a ASPD e os números da janela
  de status de quem grava, os itens usados por quem está à vista e as
  tentativas de usar uma skill ainda em recarga.

- **Cores dos drops** (`itemkind.py`): equipamento e carta vêm da linha "Tipo:" da
  descrição do próprio jogo (`System\iteminfo_new.lub`), então itens novos entram
  sozinhos; visuais, ovos e munição não contam como equipamento. Carta de MVP,
  materiais de refino, grau e reforma e ingredientes de alquimia e culinária vêm de
  `data/item_kind.json`, gerado do rAthena por `tools/build_item_kinds.py`. O verde é só para os
  ingredientes de Preparar Poção, Farmacologia Avançada, Culinária Avançada e Manipular Poção (as receitas
  do produce_db dessas quatro skills, iguais às do browiki). O laranja (episódios 17 em diante) é uma lista
  à mão no mesmo script: recompensas das quests diárias (Núcleo COR, Vale Varmida, Fragmento de Ametista,
  Pétala de Flor Invernal...), os Globos de Flor Invernal e os materiais das Armas Vis Invernais.
- **Curas sem autor na Linha do tempo:** o servidor manda algumas curas com a fonte 0
  (o efeito aparece só no curado): o Mediale Votum a cada 2 s e o Talismã de Proteção
  a cada 3 s (rAthena: `clif_skill_nodamage(nullptr, ...)`). A lista mostra "recebeu
  cura de um efeito", com a fonte provável pelo status ativo no curado.
- **Lex Aeterna:** cada uso da skill no chefe (ou o status ligando sem uso visto) dobra o próximo golpe com dano nele; o status desligando sem golpe visto descarta a Lex. Não dá para contar pelo status: com várias Lex por segundo, o jogo liga o status uma vez e só desliga no fim da sequência (`contrib.lex_consumed`).
- **Dano creditado a cada jogador** (`contrib.credit`): cada golpe vira dano próprio (o golpe sem nenhum efeito estimado) mais o ganho, que é dividido entre os efeitos pelo log do multiplicador de cada um (os de elemento dividem o log da parcela deles pelo bônus de cada um), então nada conta duas vezes e tudo soma 100%. O ganho de um efeito no chefe vai para quem usou a skill que o põe até 4 s antes de ele aparecer; a Lex, para quem usou a última Lex antes do golpe que a gastou. Por isso a Lex creditada pode ser menor que o "Rendeu" dela, que é quanto o dano cairia só sem ela.
- **Comparar XP:** a outra gravação é a mesma pasta e o mesmo personagem (o id do
  personagem no cabeçalho), lida inteira numa thread; as duas usam a mesma lista de
  bônus.

## Dedo Duro: as regras

- **Dedo Duro:** o que faltou e o que deu errado em cada luta contra chefe. MVPs e
  chefes de instância vêm primeiro e em destaque (depois os bonecos de treino).
  Quem está no grupo e quem está fora ficam em listas separadas: buffs de quem
  está fora do grupo não chegam no replay, então ali só aparecem dano, mortes,
  Garra Sombria e elemento das skills. Tudo é olhado só no **clímax** (depois
  que o chefe perdeu os primeiros 10% do HP — as 3 fases do Betelgeuse são uma
  barra só; enquanto ele não morre, a conta usa o dano feito até agora),
  separado por fase e só com quem está vivo. **Copiar relatório** copia o texto
  para colar no Discord/WhatsApp.
  - **HP do chefe e dificuldade:** o replay não diz a dificuldade. Para chefes
    com tabela (`analysis.BOSS_LEVELS`; Betelgeuse: Selado 500M, Nível 1 800M,
    2 1,1B, 3 1,4B, 4 1,7B, 5 2B, da calculadora da LATAM Tools), o medidor
    deduz pelo dano: morto, o nível cujo HP mais a regeneração na luta mais se
    aproxima do dano feito; vivo, o nível de costume (Nível 1) ou o menor que
    comporta o dano visto (com a regeneração). Nos replays, todo Betelgeuse
    morto levou de 826M a 887M (Nível 1), e o dano além dos 800M cresce com a
    duração da luta: ~18M de overkill mais ~0,8M por segundo, a regeneração
    (`analysis.BOSS_REGEN`, ~6% do HP por minuto). A curva de HP da Linha do
    tempo também regenera quando ninguém está batendo. Se o pacote de
    aparecimento do chefe não está no replay, a gravação começou com a luta em
    andamento (`analysis.caught_midway`): aí mesmo um abate só diz o mínimo do
    HP. O dano em invocações de jogadores (ex.: bater na Esfera Marinha para ela
    explodir) não conta, por isso o total pode ficar abaixo do Ragna Recap, que
    soma esse dano. O seletor **Dificuldade** (no Dedo Duro e na Linha do tempo)
    fixa o nível quando a dedução não bate. O HP vale para o clímax (10%), os
    golpes antes da Garra (0,5%), a curva de HP e a coluna HP máx. de Monstros.
    Sem tabela, vale o HP que o servidor manda, o dano total se o chefe morreu,
    ou a base de dados.
  - **Buffs de grupo** que faltaram em quem bate (físico ou mágico, pelo tipo de
    dano), só quando a classe que dá o buff está no grupo (ex.: Manejo Perfeito
    e Avanço Sísmico só com Engenheiro). Os alertas juntam os buffs que
    faltaram nas mesmas pessoas e dizem quem dá; se a recarga (ou o AP) ainda
    não tinha voltado no começo da fase, diz quando voltaria. Bênção e Aumentar
    Agilidade contam também quando vêm da Clementia e do Canto Candidus.
    - **Grave (vermelho):** Manejo Perfeito (com Engenheiro) tem que ficar o
      tempo todo: abaixo de 90% já é grave. Os outros buffs principais,
      abaixo de 50%. Bênção, Aumentar Agilidade e Grito de Guerra (saem ao
      morrer) são graves quando faltaram antes da primeira morte; não renovar
      depois de ressuscitar é atenção.
    - **Atenção (amarelo):** buffs e debuffs de recarga alta ou que gastam AP
      (ex.: Avanço Sísmico: o que foi usado numa fase pode não voltar na
      seguinte; Reencarnação das Almas: nem todo Asceta tem) e buffs de 60 s
      ou menos (Impositio Manus, Lauda Agnus, Lauda Ramus).
    - **Alvo único nunca é vermelho** (Talismã dos Elementos, Encanto de
      Órion e os do Cardeal: Benedictum, Religio, Presens Acies, Argutus Telum
      e Argutus Vita): quem gravou talvez não precise. O Talismã dos Elementos
      é cobrado o tempo todo em quem recebe, mas como atenção. Benedictum e
      Argutus Telum só são cobrados de quem bate físico; Religio e Argutus
      Vita, de quem bate mágico.
    - **Competentia** sai ao morrer e custa AP demais: só é cobrada até a
      primeira morte de cada um.
    - Força Violenta ficou de fora (quase não muda o dano).
    - **Elo Celestial** (buff do próprio Mestre Celestial, até 15 min, sai ao
      morrer, 120 AP): faltar antes da primeira morte é grave (começou a luta
      sem ele, ou acabou e não renovou). Depois de morrer não é cobrado: o
      Mestre Celestial volta sem AP para usar de novo. Dos outros jogadores o
      jogo só manda o fim do status, mas o uso da skill todo mundo vê, então o
      Elo conta a partir de cada uso até a morte seguinte. Sem uso nem fim à
      vista, o estado fica "?" (pode ter sido usado antes de gravar).
  - **Debuffs no chefe** que faltaram ou duraram pouco. Cada fase é um monstro
    novo e chega sem nada. O **Pólen (Florescer)** tem que ficar o tempo todo:
    o alerta diz se o Magus estava com Clímax (dava para usar o Florescer:
    grave) ou se morreu e perdeu o Clímax (o Pólen fica no chefe até acabar,
    mas o Clímax sai na morte e o Magus volta sem AP para usar de novo: só
    atenção).
  - **Garra Sombria:** se o chefe usa Dor Máxima (reflete dano), ela tem que
    ficar o tempo todo. Cada buraco sem Garra mostra, para cada Executor, se a
    dele estava em recarga (e quanto faltava), disponível ou se ele estava
    morto, e quantos golpes foram refletidos ali. A recarga sai dos usos da
    skill que aparecem no replay (60 s).
  - **Atacou antes da Garra Sombria:** quem fez 0,5% ou mais do HP do chefe
    numa fase antes de a Garra chegar (somando os golpes: vários golpes médios
    contam tanto quanto um forte). Cada fase é um monstro novo, que chega sem
    a Garra. Grave quando o chefe usa Dor Máxima (esse dano volta para o grupo
    inteiro), atenção nos outros chefes. Só vale com Executor na luta.
  - **Mortes:** de 2 a 7 s morto até ressuscitar, e os buffs de recarga longa
    ou AP alto que não voltaram depois de ressuscitar. Mais de 7 s morto é
    tratado como provável wipe (o grupo vai se reagrupar ou desistir) e fica
    fora do relatório, assim como quem morreu no fim e não voltou; essas
    mortes continuam na tabela de mortes.
  - **Elemento:** fogo durante o Florescer (pelos conversores e encantamentos
    visíveis; o elemento próprio da arma não aparece no replay) e ataques com
    desvantagem contra o elemento do chefe (Betelgeuse: Neutro 2, do Divine
    Pride; os outros vêm do rAthena).
  - **Veneno:** arma com veneno × chefe com Potencializar Veneno.
  - Na coluna Fase, "Todas as fases" (ou "Luta inteira", com chefe de uma
    fase só) é a luta toda, não a fase 1.
  - De quem gravou, todos os buffs aparecem, inclusive os que já estavam
    ativos quando a gravação começou. Dos outros membros do grupo, a maioria
    dos buffs aparece quando começa e quando acaba. "Ninguém do grupo
    recebeu" diz se isso foi verificado na luta toda ou se o começo da
    gravação ficou sem dar para saber. O Avanço Sísmico (Investida) só
    aparece no próprio Engenheiro, então não é cobrado como buff de grupo.
  - Alguns buffs o jogo **não mostra nos outros jogadores**: o início nunca
    chega e o fim só chega quando acaba sozinho (na morte, nem isso).
    Competentia, Benedictum, Presens Acies, Argutus Vita e Telum, Lauda Agnus
    e Ramus, Reencarnação das Almas e Talismã do Guerreiro e do Mago só são
    cobrados de quem gravou; nos outros aparecem como "?".
  - Buffs que os outros já tinham quando a gravação começou só aparecem no
    replay quando acabam. Até lá o estado é "?" e não vira acusação; se a
    gravação passa de 6 min sem nenhum aviso de um buff, ele não estava
    ativo. Para o Dedo Duro ver tudo, comece a gravar antes de buffar.

O widget também avisa no rodapé quando um buff importante acaba no meio da luta,
quando você morre (com a causa e o overkill) e, com a União Solar ativa, quando o
HP chega a 28% e a 22% (abaixo de 20% o próximo ataque mata). Os avisos e o
salvamento automático podem ser desligados no botão direito.

## Limites

- Só aparece o dano que o seu cliente recebe: jogadores fora da tela não são
  contados.
- Com vários clientes gravando ao mesmo tempo, o medidor segue a gravação
  mais nova. Para escolher outra, abra o arquivo manualmente.
- XP: o replay não grava a XP ganha nem o % de cada bônus. A estimativa
  depende da XP de cada monstro (monstros novos que o rAthena ainda não tem
  aparecem como "XP desconhecida"), não divide XP de grupo e não sabe qual é o
  alvo do ódio do Mestre Taekwon.
- Crítico: o servidor da LATAM quase nunca marca o acerto como crítico, então
  a contagem de críticos não é confiável.
- Nomes em inglês e espanhol vêm do jogo instalado. Sem o jogo, o medidor usa a
  cópia do pacote (`data/names.json`), que pode estar desatualizada. Skills de
  monstro que o cliente não nomeia usam a descrição do rAthena (inglês) ou o
  catálogo do `i18n.py` (espanhol); o que faltar aparece em português.

## Como funciona (resumo do formato `.rrf`)

- Cabeçalho com a data da gravação. A chave do XOR vem dessa data:
  palavra *i* = `(k1 + i + 1) * k2`.
- O cliente escreve cada pacote no arquivo na hora (atraso < 1 s), mas só
  preenche a tabela do cabeçalho ~9 s depois de começar a gravar. Até lá o
  medidor acha os containers e o início do fluxo percorrendo o arquivo: cada
  container abre com um chunk marcador (id próprio, tamanho 0), o que funciona
  mesmo quando a gravação começa à 0 h e a chave XOR fica fraca.
- Containers com o estado inicial: personagem (AID), nome, mapa, entidades
  visíveis e a lista de skills.
- No fim do arquivo fica o fluxo de pacotes servidor→cliente. Cada registro é
  `id, tempo_ms, tamanho, pacote`, e o fluxo cresce durante a gravação.
- Pacotes usados:
  - dano: `0x008a`, `0x02e1`, `0x08c8`, `0x01de`
  - spawns: `0x09fe`, `0x09ff`, `0x0915`, `0x09fd`, `0x0857`
  - skill de chão: `0x09ca`
  - buffs/debuffs: `0x0196`, `0x043f`, `0x0983` (com o nível/força do efeito),
    e o container 18 (o que já estava ativo no início); HP: `0x00b0` (você) e
    `0x080e` (grupo — é também como o medidor sabe quem está no grupo)
  - ressurreição: `0x0148`
  - equipamento: container 8 (itens no início, registros tag/tamanho/valor) e
    `0x0999`/`0x099a`/`0x0a37` (trocas e itens novos)
  - skill sem dano: `0x011a`, `0x09cb`; conjuração: `0x013e`, `0x07fb`
    (repetições em até 200 ms são ignoradas, como no rrfparser)
  - morte: `0x0080`

O formato foi entendido com a ajuda do projeto
[rrfparser](https://github.com/adsonpleal/rrfparser) / [ragreplaystats](https://github.com/adsonpleal/ragreplaystats)
(MIT, Adson Leal). Os nomes em `data/` (skills, classes, monstros, status, itens, opções) vêm desse
projeto, que os extraiu do cliente do jogo (© Gravity). `data/efst.json` (ids de
status e as skills que aplicam cada um) é gerado do [rAthena](https://github.com/rathena/rathena)
(GPL-3.0) por `tools/build_efst.py`, e `data/rathena.json` (skills de cada classe,
recarga, custo de AP, elemento das skills e dos monstros, tabela elemental) por
`tools/build_rathena.py`; os nomes de buffs/debuffs da lista do
[simulador da LATAM Tools](https://simulador.latam-tools.com.br/) foram ligados a esses ids pela skill.

## Captura de rede (teste)

Além de ler o `.rrf` que o jogo grava, o programa pode ler os mesmos pacotes direto da
rede, sem replay ligado. É um teste: fica no menu ⋯ › Captura de rede (teste).

**Como funciona.** O widget abre um segundo processo (`ReplayMaster.exe --rede ...`,
`netrun.py`) que só lê a placa de rede: nada é enviado, alterado ou injetado, e o
processo do jogo não é aberto nem tocado. O caminho de cada pacote:

    quadro da placa -> IP -> TCP na ordem (netcap.Stream) -> pacotes do jogo (netcap.Framer)
    -> sessão de um personagem (netsession.py) -> um .rrf que cresce (rrfwrite.py)

O widget segue esse `.rrf` como segue uma gravação do jogo, então tudo o que existe
(widget, análise, cartões, histórico) funciona igual. As sessões ficam em
`%APPDATA%\RODpsMeter\rede\`, cada uma com um diário ao lado (`.rede.jsonl`).

**Fonte.** O `Npcap` (o driver do Wireshark), e só ele: não pede administrador. Sem o
Npcap o widget mostra uma janela que leva ao npcap.com e nota a instalação
(`ui_net.npcap_help`). Até 2026-12-07 havia também um soquete cru do Windows
(`SIO_RCVALL`) para quem não tinha o Npcap; saiu porque, no primeiro teste com o jogo, o
firewall do Windows só deixou chegar o que o jogo envia, e o Windows não pergunta nada
nesse caso. Só as conexões dos processos do jogo são seguidas (a lista
de conexões por processo é do próprio Windows), e delas só a do servidor de mapa.

**Tamanho dos pacotes.** Cada pacote é `id u16` + dados; o tamanho vem de
`data/packet_len.json` (`tools/build_packet_len.py`): a tabela do Hercules 2022 mais o
que as gravações do ROLatam mostram (430 gravações, 22 milhões de registros, 211 tipos,
todos iguais aos do Hercules). Do jogo para o servidor cada pacote leva 1 byte a mais
no fim, que a captura só pula. Um id fora da tabela não derruba a leitura: o corte se
acha pelo fim de cada rajada (PSH do TCP), anota o que viu e aprende o tamanho.
Conferido com cinco capturas do Wireshark feitas junto com replays: 479 mil pacotes do
servidor, nenhum sem corte, e o `.rrf` criado tem os mesmos pacotes do replay do jogo,
na mesma ordem.

**Quem é o personagem.** Entrando no jogo com a captura ligada, o servidor manda a
conta e, em 1 a 4 s, tudo do personagem (atributos, bolsa, equipamento, efeitos, grupo):
a sessão espera essa rajada e escreve o cabeçalho completo. No meio do jogo a conta não
vem à toa: o programa a descobre pelo item usado (o jogo envia a conta junto), pela XP
ganha, casando a skill pedida com a anunciada, ou no próximo mapa carregado. Nome,
classe e nível chegam pela ficha do grupo a cada mapa carregado; sem grupo, o nível sai
da XP do nível inteiro, e o nome só aparece quando o personagem fala ou entra de novo.

**O que a rede traz e o replay não.**

| Pacote | O que é | Uso |
|---|---|---|
| `0x0acc` | XP ganha (base e classe) a cada abate ou entrega | XP exata: total, ritmo, por monstro, missões |
| `0x0acb` | barra de XP: total no nível a cada ganho; XP do nível a cada mapa | nível e % exatos, sem leituras |
| `0x097b` | taxas do servidor ao entrar: EXP, drop, perda ao morrer | o evento do servidor, marcado sozinho |
| `0x0984` | efeitos de quem joga, com o valor (na entrada e a cada mapa) | o % do VIP, do Cetro e do manual |
| `0x0ab2` | membro do grupo morreu ou voltou, mesmo fora da tela | guardado |
| `0x0abd` | classe e nível de um membro do grupo | guardado |
| `0x0adf` | nome e título de monstro/NPC (na Torre, o andar) | guardado |
| `0x0a41` | área de skill de monstro avisada no chão (skill, nível, x, y, ms) | guardado |
| `0x08b3` | texto sobre a cabeça de uma unidade | não lido |
| o que o jogo envia | andar, atacar, usar skill/item, falar com NPC | no diário da sessão |

Numa sessão da rede a tela da XP deixa de estimar: usa o que o servidor avisou
(`xp.net_exact`). O arquivo não tem o contador de quadros do jogo, então FPS e travadas
ficam sem dado.

**A XP pela rede.** O aviso de XP não diz de onde ela veio (o campo de origem vem
sempre 0, até nas missões). Quem separa é o programa (`xp._net_estimate`, `origin`):
o ganho que chega até 60 ms depois de uma morte vista é daquele monstro (e os golpes
dizem se quem joga bateu nele ou só o grupo); o que chega junto de uma entrega é a
recompensa da missão (as grandes vêm em parcelas: o Jantar do Diabo paga em 20); o
resto é XP sem abate à vista (o grupo matando fora da tela). Para quem só recebe XP,
o começo do farm, o ritmo e o tempo até o nível saem desses ganhos.

O que só vale na sessão que começou com o personagem entrando no jogo
(`xp.net_trusted`: o diário diz, `inicio_no_meio`), porque só nela o programa conhece
o equipamento vestido e os efeitos desde o primeiro instante:

- a conferência da lista de bônus com o servidor (`xp.net_vs_list`), abate a abate;
- a calibração dos mapas (`xp.calibrate`, trechos `rede0`, `rede1`...): real ÷ lista só
  dos abates, sem missões nem XP de longe. Fora de 0,6 a 1,6 a medida fica só no
  registro; se os terços do trecho discordam mais de 15%, ela entra como frágil;
- a recompensa exata das missões (`xp.net_learn_quests`), incluindo as que o Milagre
  não dobra (nas capturas de 2026-11-11 ele dobrou o Jantar do Diabo e não o Mímico,
  entregue 44 ms depois): ficam marcadas (`mir: false` em `xp_quests`);
- a XP dos monstros que a tabela não tem (`xp.net_learn_mobs`): XP do abate sozinho ÷
  fator da lista ÷ penalidade de nível, com o nível que vem no pacote de aparecer do
  monstro (conferido em 14 mil aparições: igual ao da tabela). Com 5 abates a 1% uns
  dos outros entra na tabela aprendida deste PC (`xp_mobs`) e no relatório.

O evento do servidor vem das taxas que ele informa na entrada (`xp.net_server`): no
automático passa a valer para a faixa de nível do personagem, no lugar da dedução pela
XP exata. Na sessão pega no meio do jogo nada disso acontece: ela só mostra a XP exata
(a lista sem o equipamento e sem os efeitos de antes erraria de 12% a 270% nas capturas
de teste).

**O arquivo criado.** `rrfwrite.py` escreve a mesma estrutura dos replays do jogo
(os 20 containers na mesma ordem, com os mesmos chunks); o que a rede não conta
(atalhos, missões, amigos) fica vazio. "Salvar cópia como o jogo grava" tira os pacotes
que só a rede traz. Abrir no jogo é uma tentativa, ainda não confirmada.

**Privacidade.** Só a conexão de mapa é lida. Do que o jogo envia, o diário guarda o
conteúdo só de uma lista de pacotes (andar, atacar, usar skill ou item, NPC); do resto,
tipo e tamanho. Senha, fichas de sessão e texto digitado não são guardados. A pergunta
do antitrapaça ao cliente fica fora do arquivo.

**Opcional e desligada.** A captura de rede faz parte do programa desde a 2.2.0 e vem
desligada: quem não liga continua só com os replays. Ler a rede pede o Npcap (npcap.com;
a licença gratuita dele não deixa distribuir o instalador junto). De 2026-12-02 a 2026-12-07 ela viveu numa edição
de teste à parte, e por isso os trechos abaixo falam em rede2, rede3...

**Relatório de teste automático.** `nettest.py` grava um JSON por sessão em
`rede\testes\`: a XP real ao lado da lista de bônus e do que a versão de replay mostraria
da mesma sessão (as contas com `Combat.net` desligado), por estado dos bônus, por monstro,
por tipo de divisão e por missão, mais as perdas ao morrer e as taxas do servidor. Sem
nomes: personagem e sessão viram marcas do sorteio deste PC. Quem gera é o processo de
captura, num processo à parte e em baixa prioridade (`--rede-teste SESSAO.rrf`): ao fim
da sessão, a cada 30 min enquanto dura e para as que ficaram sem. A comparação com a
versão de replay só vale nas sessões do login (`replay.comparable`).
`tools/ler_testes_rede.py` junta tudo num resumo.

**Sessões antigas.** `netclean.py`, chamado pelo processo de captura de hora em hora:
a sessão encerrada há mais de 2 dias vira `.zip` (4 a 5 vezes menor), o `.zip` com mais
de 30 dias sai, e os mais antigos saem antes se a pasta passar de 2 GB. Só sai o que já
tem relatório de teste (ou depois de 60 dias). A regra fica em `net_clean`.

**Vários jogos abertos.** Cada jogo com personagem é uma sessão. O widget mostra a
lista num cartão (não numa janela, para não tirar o foco do jogo) quando há mais de uma
e nenhuma escolha; o clique no rodapé abre a mesma lista, e o nome do personagem fica
guardado (`net_follow`). A escolha é o **jogo** (o processo: `client` em cada sessão do
estado da captura, `ui_net.follow`), e não a sessão: outro personagem no mesmo jogo é
seguido; com o jogo na tela de personagens o widget fica na sessão que acabou
(`Watcher.net_choice` vale mesmo encerrada); só quando o processo some de `clients` a
escolha acaba. "O mais ativo" é uma escolha à parte (`auto`), que só troca quando outro
recebe 5 vezes mais pacotes. Antes do rede3 a escolha valia por sessão e, quando ela
acabava, o widget caía no mais ativo, que podia ser o personagem de outro jogo.

**Resumo da sessão da rede.** A sessão da rede começa e acaba sozinha a cada entrada e
saída de personagem, então a regra é mais estreita que a da gravação: o resumo só sai
quando a sessão acompanhada deixa de estar aberta no estado da captura
(`dpsmeter.check_session`, pelo `net_live`, e não pelo arquivo parado) e
`session.net_worth` aprova: um destaque de `SHORT_OK`, ou `NET_MIN_MS` (5 min) com jogo
(`session.played`: XP ganha, golpe de quem joga ou criação). Trocar de uma sessão aberta
para outra não é fim (`leave_live`: guarda os históricos, sem cartão).

**Parar e ligar de novo.** A captura é um processo novo a cada vez. Para não redescobrir
cada personagem (em 2026-12-02 isso levou 8 min num deles), o estado traz `resume`: de
cada sessão aberta, a conexão (endereços e portas), o processo do jogo e quem é o
personagem. O processo seguinte (`netrun.load_resume`, `Runner.restore`) reconhece a
mesma conexão do mesmo processo e a sessão começa no primeiro pacote
(`Sessions._restore`), ainda parcial. Se a conta que o jogo mostra depois (XP ganha,
item usado) é outra, a sessão acaba e recomeça certa (`_wrong`). A lembrança vale 12 h;
o mapa, 5 min. No widget (`ui_net`): depois de mandar parar ele espera o processo dizer
que parou; ligar nesse meio fica marcado (`again`) e abre a captura nova quando a
anterior acaba; o segundo clique de um clique duplo não vale (`TOGGLE_S`); a captura que
cai sozinha é religada até 3 vezes quando isso não faz o Windows perguntar nada. Só um
processo de captura por pasta de configuração (`netrun.only_one`, um mutex).

**Tela de personagens.** A conexão com o servidor de personagens do ROLatam traz ids que
a tabela não conhece, e era recusada inteira (personagem sem grupo entrava sem nome,
classe, nível e mapa). Agora a conexão vista desde o começo também passa pelo formato
(`Capture._by_shape`): os 4 bytes soltos da conta, e pacotes que dizem o próprio tamanho
e fecham cada rajada. A lista é qualquer pacote que termina em fichas de 175 bytes com
cara de personagem (`parse_char_list`); a entrada no mapa é o personagem (u32) seguido
do nome do mapa com `.gat` (`parse_enter`). Feito pelos tamanhos que o registro mostrou
(4, 36, 4, 529, 529, 529): nenhuma captura gravada tem essa conexão, então falta a
confirmação ao vivo; o `rede.log` anota tipo e tamanho de cada pacote dela.

**Testes.** `tests/logic_test.py` (seção "rede"); o processo de captura aceita
`--fonte arquivo:CAMINHO.pcapng*VELOCIDADE` para tocar uma captura do Wireshark como se
fosse ao vivo; `netrun.convert` converte uma captura em sessões.

## Desenvolvimento

```
python tests\logic_test.py                    # decodificador e agregador (sem janela)
python tests\visual_test.py SAIDA [replay]    # prints de todas as telas (janela fica atrás)
python tests\sizes_test.py SAIDA [replay]     # prints do widget em vários tamanhos, larguras e linhas
python tools\summary.py replay.rrf --all      # resumo no terminal
python tools\tail_test.py                     # mede o atraso de escrita numa gravação nova
python make_icon.py                           # gera dpsmeter.ico
python tools\build_efst.py PASTA_RATHENA      # gera data\efst.json (status.hpp, status.yml, skill_db.yml)
python tools\build_rathena.py PASTA_RATHENA   # gera data\rathena.json (classes, skills, monstros, elementos)
python tools\build_mob_exp.py MOB_DB.yml       # gera data\mob_exp.json (XP dos monstros + data\mob_exp_extra.json)
python tools\build_names.py [PASTA_DO_JOGO]   # gera data\names.json (nomes em inglês e espanhol do cliente)
python tools\build_bootloader.py              # uma vez: .venv-build com o lançador do PyInstaller compilado aqui
python tools\build_release.py                 # pacote para compartilhar: release\ReplayMaster-VERSÃO-win.zip + SHA-256
python tools\demo_shots.py SAIDA              # prints de divulgação (nomes fictícios) em pt, en e es
```

Idiomas: os textos ficam em português no código, dentro de `_()`, e as traduções
para inglês e espanhol ficam em `i18n.py`. Texto novo na tela precisa de `_()` e de
uma linha no catálogo. Os testes rodam em português (`RODPS_LANG=pt`); para ver
outro idioma, rode com `RODPS_LANG=en` ou `es`. A versão fica em `version.py` e as
mudanças de cada versão no [CHANGELOG.md](../CHANGELOG.md).

Nomes do jogo em inglês e espanhol: `clientdata.py` lê do `data.grf` as tabelas do
cliente (`skillinfolist`, `stateiconinfo`, `pcjobnamegender`,
`addrandomoptionnametable`, `iteminfo_new` e `data/i18n/sc/*.csv`), que são Lua
compilado; `lub.py` executa esse bytecode só o bastante para montar as tabelas.

O `python` aqui é o Python 32 bits que já tem PyInstaller.

O `.exe` de release sai do `.venv-build`, não do PyInstaller instalado no Python: o
lançador de janela padrão do PyInstaller importa `LoadIconMetric` da comctl32 (ordinal
380), que só existe quando o Windows aplica o manifesto do `.exe`. Em PCs onde isso
não acontece, o programa nem abria ("Não foi possível localizar o número ordinal
380"). O `tools\build_bootloader.py` baixa o código do PyInstaller, troca essa chamada
por `LoadIconW` e compila o lançador com o gcc MinGW 32 bits (o do Strawberry Perl
serve). O `build_release.py` usa o `.venv-build` sozinho e recusa um `.exe` que ainda
importe a comctl32.
