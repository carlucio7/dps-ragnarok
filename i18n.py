# -*- coding: utf-8 -*-
"""Idiomas: português (padrão), inglês e espanhol.

`_("texto em português")` devolve o texto no idioma escolhido. O idioma vem da variável
RODPS_LANG, da configuração do medidor ("lang") ou do idioma do Windows, e vale a partir
da abertura do programa (trocar no menu reabre o medidor).

Nomes do jogo (skills, monstros, itens, buffs) vêm dos arquivos do cliente da LATAM em
português e não são traduzidos aqui.
"""

import json
import os

LANGS = [("pt", "Português"), ("en", "English"), ("es", "Español")]


def config_path():
    return os.environ.get("RODPS_CONFIG") or os.path.join(
        os.environ.get("APPDATA") or os.path.expanduser("~"), "RODpsMeter", "config.json")


def _from_config():
    try:
        with open(config_path(), encoding="utf-8") as f:
            v = json.load(f).get("lang")
        return v if v in dict(LANGS) else None
    except (OSError, ValueError, AttributeError):
        return None


def _from_windows():
    try:
        import ctypes
        primary = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
    except (AttributeError, OSError):
        return "pt"
    return {0x16: "pt", 0x0A: "es"}.get(primary, "en")


def detect():
    env = os.environ.get("RODPS_LANG")
    if env in dict(LANGS):
        return env
    return _from_config() or _from_windows()


LANG = detect()
TERM_HOOK = None        # o meter instala: troca nomes do jogo citados no texto pelos do idioma escolhido


def _(text):
    if LANG == "pt":
        return text
    t = CATALOG.get(text)
    t = text if t is None else (t[0] if LANG == "en" else t[1])
    return TERM_HOOK(t) if TERM_HOOK else t


# português -> (inglês, espanhol)
CATALOG = {
    # --- widget ---------------------------------------------------------------
    "Grafite": ("Graphite", "Grafito"),
    "Meia-noite": ("Midnight", "Medianoche"),
    "Roxo": ("Purple", "Morado"),
    "Floresta": ("Forest", "Bosque"),
    "Oceano": ("Ocean", "Océano"),
    "Vinho": ("Wine", "Vino"),
    "Âmbar": ("Amber", "Ámbar"),
    "Neon": ("Neon", "Neón"),
    "Claro": ("Light", "Claro"),
    "Pequeno": ("Small", "Pequeño"),
    "Médio": ("Medium", "Mediano"),
    "Grande": ("Large", "Grande"),
    "Muito grande": ("Extra large", "Muy grande"),
    "estreita": ("narrow", "estrecho"),
    "normal": ("normal", "normal"),
    "larga": ("wide", "ancho"),
    "muito larga": ("extra wide", "muy ancho"),
    "5 segundos sem dano": ("5 seconds without damage", "5 segundos sin daño"),
    "10 segundos sem dano": ("10 seconds without damage", "10 segundos sin daño"),
    "15 segundos sem dano": ("15 seconds without damage", "15 segundos sin daño"),
    "30 segundos sem dano": ("30 seconds without damage", "30 segundos sin daño"),
    "1 minuto sem dano": ("1 minute without damage", "1 minuto sin daño"),
    "Todos os monstros": ("All monsters", "Todos los monstruos"),
    "Só MVPs e bonecos de treino": ("MVPs and training dummies only", "Solo MVPs y muñecos de entrenamiento"),
    "Fixar sempre por cima das outras janelas": ("Keep on top of other windows", "Mantener sobre las demás ventanas"),
    "Análise completa (abre outra janela)": ("Full analysis (opens another window)",
                                             "Análisis completo (abre otra ventana)"),
    "Opções": ("Options", "Opciones"),
    "Minimizar": ("Minimize", "Minimizar"),
    "Fechar o medidor": ("Close the meter", "Cerrar el medidor"),
    "Zerar: começa a contar de novo": ("Reset: start counting again", "Reiniciar: empieza a contar de nuevo"),
    "Escolher o que mostrar: tudo ou uma luta": ("Choose what to show: everything or one fight",
                                                 "Elegir qué mostrar: todo o una pelea"),
    "Luta anterior": ("Previous fight", "Pelea anterior"),
    "Próxima luta": ("Next fight", "Pelea siguiente"),
    "Dano de cada jogador": ("Damage by player", "Daño de cada jugador"),
    "O seu dano por skill": ("Your damage by skill", "Tu daño por skill"),
    "Em quem você bateu": ("Who you hit", "A quién le pegaste"),
    "Arraste para mudar a largura e o número de linhas": ("Drag to change the width and number of rows",
                                                          "Arrastra para cambiar el ancho y el número de filas"),
    "Grupo": ("Party", "Grupo"),
    "Skills": ("Skills", "Skills"),
    "Alvos": ("Targets", "Objetivos"),
    "Replay Master": ("Replay Master", "Replay Master"),
    "Zerar": ("Reset", "Reiniciar"),
    "Tudo": ("All", "Todo"),
    "Luta atual": ("Current fight", "Pelea actual"),
    "Luta %d de %d": ("Fight %d of %d", "Pelea %d de %d"),
    "Pasta Replay não encontrada (botão direito › Pasta)": ("Replay folder not found (right-click › Folder)",
                                                            "Carpeta Replay no encontrada (clic derecho › Carpeta)"),
    "Aguardando gravação de replay…": ("Waiting for a replay recording…", "Esperando una grabación de replay…"),
    "Abrindo %s…": ("Opening %s…", "Abriendo %s…"),
    "Gravação começou · aguardando o jogo (~10 s)": ("Recording started · waiting for the game (~10 s)",
                                                     "La grabación empezó · esperando al juego (~10 s)"),
    "Gravando · %s": ("Recording · %s", "Grabando · %s"),
    "Gravação encerrada · %s": ("Recording ended · %s", "Grabación terminada · %s"),
    "Personagem": ("Character", "Personaje"),
    "Medidor de DPS": ("DPS meter", "Medidor de DPS"),
    "agora %s/s": ("now %s/s", "ahora %s/s"),
    "total %s": ("total %s", "total %s"),
    "em combate": ("in combat", "en combate"),
    "ao vivo": ("live", "en vivo"),
    "duração": ("duration", "duración"),
    "Luta %d/%d · %s": ("Fight %d/%d · %s", "Pelea %d/%d · %s"),
    "Zerado.": ("Reset.", "Reiniciado."),
    "O próximo dano começa um encontro novo.": ("The next hit starts a new encounter.",
                                                "El próximo golpe empieza un encuentro nuevo."),
    "Nenhum dano ainda.": ("No damage yet.", "Todavía no hay daño."),
    "Dano em monstros comuns não é contado.": ("Damage on regular monsters is not counted.",
                                               "El daño a monstruos comunes no se cuenta."),
    "Para contar: Opções ⋯ › Contar dano em": ("To count it: Options ⋯ › Count damage on",
                                               "Para contarlo: Opciones ⋯ › Contar daño en"),
    "Monstros comuns: dano não contado (Opções ⋯)": ("Regular monsters: damage not counted (Options ⋯)",
                                                     "Monstruos comunes: daño no contado (Opciones ⋯)"),
    "Ataque algo enquanto grava o replay.": ("Attack something while recording the replay.",
                                             "Ataca algo mientras grabas el replay."),
    "No jogo, comece a gravar um replay.": ("In the game, start recording a replay.",
                                            "En el juego, empieza a grabar un replay."),
    "O medidor acha o arquivo sozinho.": ("The meter finds the file by itself.",
                                          "El medidor encuentra el archivo solo."),
    "Nenhum dano neste encontro.": ("No damage in this encounter.", "No hay daño en este encuentro."),
    "%.0f%% · %d acertos": ("%.0f%% · %d hits", "%.0f%% · %d golpes"),
    "Você não causou dano aqui.": ("You dealt no damage here.", "No hiciste daño aquí."),
    "Tudo (desde o início ou desde Zerar)": ("Everything (since the start or since Reset)",
                                             "Todo (desde el inicio o desde Reiniciar)"),
    "Luta atual (a mais recente)": ("Current fight (the latest)", "Pelea actual (la más reciente)"),
    "Lutas anteriores:": ("Previous fights:", "Peleas anteriores:"),
    "Luta %d · %s · %s": ("Fight %d · %s · %s", "Pelea %d · %s · %s"),
    "Uma luta termina após": ("A fight ends after", "Una pelea termina tras"),
    "Contar dano em": ("Count damage on", "Contar daño en"),
    "As fases de um MVP contam como uma luta só": ("An MVP's phases count as a single fight",
                                                   "Las fases de un MVP cuentan como una sola pelea"),
    "Invocações de jogadores (ex.: Esfera Marinha) nunca contam": (
        "Player summons (e.g. Esfera Marinha) never count",
        "Las invocaciones de jugadores (ej.: Esfera Marinha) nunca cuentan"),
    "Abrir replay": ("Open replay", "Abrir replay"),
    "Replay do Ragnarok": ("Ragnarok replay", "Replay de Ragnarok"),
    "Todos": ("All", "Todos"),
    "Pasta Replay do Ragnarok": ("Ragnarok Replay folder", "Carpeta Replay de Ragnarok"),
    "Fixar sempre no topo": ("Always on top", "Siempre encima"),
    "Mostrar": ("Show", "Mostrar"),
    "Grupo: mostrar % em vez de DPS": ("Party: show % instead of DPS", "Grupo: mostrar % en vez de DPS"),
    "Análise completa…": ("Full analysis…", "Análisis completo…"),
    "Avisar quando um buff acabar na luta": ("Warn when a buff ends during a fight",
                                             "Avisar cuando un buff termine en la pelea"),
    "Avisar quando eu morrer (com overkill)": ("Warn when I die (with overkill)",
                                               "Avisar cuando muera (con overkill)"),
    "Avisar HP baixo com a União Solar (Mestre Taekwon)": ("Warn on low HP with União Solar (Mestre Taekwon)",
                                                           "Avisar HP bajo con União Solar (Mestre Taekwon)"),
    "Salvar testes no boneco sozinho": ("Save dummy tests automatically",
                                        "Guardar pruebas en el muñeco automáticamente"),
    "Abrir replay salvo…": ("Open saved replay…", "Abrir replay guardado…"),
    "Voltar a seguir a gravação": ("Go back to following the recording", "Volver a seguir la grabación"),
    "Pasta dos replays…": ("Replay folder…", "Carpeta de replays…"),
    "(não encontrada)": ("(not found)", "(no encontrada)"),
    "Cor": ("Color", "Color"),
    "Largura: %s": ("Width: %s", "Ancho: %s"),
    "Arraste o canto: largura e linhas": ("Drag the corner: width and rows", "Arrastra la esquina: ancho y filas"),
    "Ctrl + roda (ou Shift + arrastar): zoom": ("Ctrl + wheel (or Shift + drag): zoom",
                                                "Ctrl + rueda (o Shift + arrastrar): zoom"),
    "Tamanho": ("Size", "Tamaño"),
    "%d linhas": ("%d rows", "%d filas"),
    "Linhas": ("Rows", "Filas"),
    "Opacidade": ("Opacity", "Opacidad"),
    "Fechar": ("Close", "Cerrar"),
    "Idioma": ("Language", "Idioma"),
    "Sobre": ("About", "Acerca de"),
    "Medidor de DPS para Ragnarok Online (ROLatam) · versão %s": (
        "DPS meter for Ragnarok Online (ROLatam) · version %s",
        "Medidor de DPS para Ragnarok Online (ROLatam) · versión %s"),
    "Só lê o arquivo de replay que o jogo grava. Não lê a memória do jogo, não mexe na rede e não "
    "manda nada para a internet.": (
        "It only reads the replay file the game records. It doesn't read game memory, touch the network "
        "or send anything to the internet.",
        "Solo lee el archivo de replay que graba el juego. No lee la memoria del juego, no toca la red y no "
        "envía nada a internet."),
    # --- avisos do widget e nomes gerais (meter.py) ----------------------------
    "HP %d%% com a União: abaixo de 20%% o próximo ataque mata": (
        "HP %d%% with União: below 20%% the next attack kills you",
        "HP %d%% con la União: por debajo del 20%% el próximo ataque te mata"),
    "HP %d%% com a União: o próximo ataque pode matar!": ("HP %d%% with União: the next attack may kill you!",
                                                          "HP %d%% con la União: ¡el próximo ataque puede matarte!"),
    "Ataque básico": ("Basic attack", "Ataque básico"),
    "Monstro %d": ("Monster %d", "Monstruo %d"),
    "Objeto escondido": ("Hidden object", "Objeto oculto"),
    # complementos dos nomes de skill da base do medidor ("Dor Máxima (ataque)") e rótulos próprios
    "ataque": ("attack", "ataque"),
    "água": ("water", "agua"),
    "fogo": ("fire", "fuego"),
    "vento": ("wind", "viento"),
    "terra": ("earth", "tierra"),
    "explosão": ("explosion", "explosión"),
    "bônus": ("bonus", "bono"),
    "ativar": ("on", "activar"),
    "desativar": ("off", "desactivar"),
    "Alívio": ("Relieve", "Alivio"),
    "Quebra Aleatória": ("Random Break", "Ruptura Aleatoria"),
    "Redução de dano do chefe": ("Boss damage reduction", "Reducción de daño del jefe"),
    # skills de monstro que o cliente não nomeia (em inglês o resto vem da descrição do rAthena)
    "Ataque Guiado": ("Guided Attack", "Ataque Guiado"),
    "Ataque de Fogo": ("Fire Attack", "Ataque de Fuego"),
    "Golpe Sombrio": ("Dark Strike", "Golpe Oscuro"),
    "Aumentar Poder": ("Power Up", "Aumentar Poder"),
    "Encantar Arma": ("Weapon Enchantment", "Encantar Arma"),
    "Invencibilidade": ("Invincible", "Invencibilidad"),
    "Mover para Coordenada": ("Move Coordinate", "Mover a Coordenada"),
    "Sangramento": ("Bleeding", "Sangrado"),
    "Remover Equipamento Sombrio": ("Remove Shadow Equipment", "Quitar Equipo de Sombra"),
    "Aura Assassina": ("Killing Aura", "Aura Asesina"),
    "Barreira": ("Barrier", "Barrera"),
    # skills das invocações do Cientista (o cliente não dá nome; invocações como em "Criar ..." do cliente)
    "Arremesso de Pedra (Bárbaro)": ("Throw Rock (Wooden Warrior)", "Lanzar Roca (Guerrero de Madera)"),
    "Ataque de Madeira (Bárbaro)": ("Wooden Attack (Wooden Warrior)", "Ataque de Madera (Guerrero de Madera)"),
    "Uivo Infernal (Árvore Infernal)": ("Hell Howling (Hell Tree)", "Aullido Infernal (Árbol Infernal)"),
    "Poeira Infernal (Árvore Infernal)": ("Hell Dust (Hell Tree)", "Polvo Infernal (Árbol Infernal)"),
    "Em Fúria!": ("Berserk Potion", "¡En Furia!"),
    "Comida de Precisão": ("Accuracy food", "Comida de precisión"),
    "Comida de Crítico": ("Critical food", "Comida de crítico"),
    "Pasta Replay não encontrada": ("Replay folder not found", "Carpeta Replay no encontrada"),
    "Não achei a pasta Replay do jogo.": ("I couldn't find the game's Replay folder.",
                                          "No encontré la carpeta Replay del juego."),
    "Clique aqui e escolha a pasta do Ragnarok.": ("Click here and pick the Ragnarok folder.",
                                                   "Haz clic aquí y elige la carpeta de Ragnarok."),
    "%d pastas Replay": ("%d Replay folders", "%d carpetas Replay"),
    "Olhando em %s": ("Watching %s", "Mirando en %s"),
    "Escolha a pasta do Ragnarok (ou a pasta Replay dentro dela)": (
        "Pick the Ragnarok folder (or the Replay folder inside it)",
        "Elige la carpeta de Ragnarok (o la carpeta Replay dentro de ella)"),
    "Você": ("You", "Tú"),
    "%s acabou": ("%s ended", "%s terminó"),
    "Você morreu": ("You died", "Moriste"),
    "VOCÊ MORREU": ("YOU DIED", "MORISTE"),
    "MORREU DE NOVO": ("DEAD AGAIN", "MORISTE OTRA VEZ"),
    "DE NOVO?!": ("AGAIN?!", "¿¡OTRA VEZ!?"),
    "MELHORE": ("GIT GUD", "MEJORA"),
    "JÁ É HÁBITO": ("IT'S A HABIT NOW", "YA ES COSTUMBRE"),
    "O CHÃO TE CONHECE": ("THE FLOOR KNOWS YOU", "EL SUELO TE CONOCE"),
    "SALVOU NA KAFRA?": ("SAVED AT KAFRA?", "¿GUARDASTE EN KAFRA?"),
    "MODO TAPETE ATIVADO": ("RUG MODE: ON", "MODO ALFOMBRA: ON"),
    "%d MORTES. RESPEITO.": ("%d DEATHS. RESPECT.", "%d MUERTES. RESPETO."),
    "várias": ("mixed", "varias"),
    "HP perdido": ("HP lost", "HP perdido"),
    "custo de HP dos ataques": ("HP cost of attacking", "costo de HP de los ataques"),
    "União Solar": ("Solar Union", "Unión Solar"),
    "Clique: fechar · botão direito: desligar o resumo da morte": (
        "Click: close · right-click: turn off the death summary",
        "Clic: cerrar · clic derecho: desactivar el resumen de la muerte"),
    "%s em %d golpes nos últimos %s": ("%s in %d hits in the last %s", "%s en %d golpes en los últimos %s"),
    "%s em %d golpe nos últimos %s": ("%s in %d hit in the last %s", "%s en %d golpe en los últimos %s"),
    "overkill %s": ("overkill %s", "overkill %s"),
    "Fechar este resumo": ("Close this summary", "Cerrar este resumen"),
    "Não mostrar mais o resumo da morte": ("Stop showing the death summary", "No mostrar más el resumen de la muerte"),
    "Ver todas as mortes na análise…": ("See every death in the analysis…", "Ver todas las muertes en el análisis…"),
    "Mostrar o que me matou por 10 s (resumo da morte)": ("Show what killed me for 10 s (death summary)",
                                                          "Mostrar qué me mató por 10 s (resumen de la muerte)"),
    "União Solar: atacou com %s de HP": ("Solar Union: attacked with %s HP", "Unión Solar: atacó con %s de HP"),
    "Golpe final: %s": ("Final blow: %s", "Golpe final: %s"),
    "Último golpe visível: %s": ("Last visible hit: %s", "Último golpe visible: %s"),
    "agora (estimado)": ("now (estimated)", "ahora (estimado)"),
    "calculando…": ("calculating…", "calculando…"),
    "nenhum abate com XP conhecida": ("no kill with known XP", "ningún abate con XP conocida"),
    "nenhum abate com XP conhecida: os monstros deste mapa ainda não têm XP no programa": (
        "no kill with known XP: this map's monsters have no XP in the program yet",
        "ningún abate con XP conocida: los monstruos de este mapa aún no tienen XP en el programa"),
    "10 min de farm ou 1%": ("10 min of farming or 1%", "10 min de farmeo o 1%"),
    "depois de 10 min de farm ou 1% do nível": ("after 10 min of farming or 1% of the level",
                                                "después de 10 min de farmeo o 1% del nivel"),
    "%s agora (estimado)": ("%s now (estimated)", "%s ahora (estimado)"),
    "lista × %s, da subida de nível desta gravação": ("list × %s, from this recording's level-up",
                                                      "lista × %s, de la subida de nivel de esta grabación"),
    "lista × %s, de %d medidas": ("list × %s, from %d measurements", "lista × %s, de %d medidas"),
    "lista × %s (subida de nível nesta gravação)": ("list × %s (level-up in this recording)",
                                                    "lista × %s (subida de nivel en esta grabación)"),
    "lista × %s (%d medidas de 10 min ou mais)": ("list × %s (%d measurements of 10 min or more)",
                                                  "lista × %s (%d medidas de 10 min o más)"),
    "ainda sem subida de nível ou duas gravações seguidas de 10 min ou mais": (
        "no level-up or two back-to-back recordings of 10 min or more yet",
        "todavía sin subida de nivel ni dos grabaciones seguidas de 10 min o más"),
    "↩ refletiu %s · %s · %s": ("↩ reflected %s · %s · %s", "↩ reflejó %s · %s · %s"),
    "você": ("you", "tú"),
    "%s virou %s": ("%s turned %s", "%s se volvió %s"),
    "%s: imune a %s": ("%s: immune to %s", "%s: inmune a %s"),
    "%s ficou pequeno": ("%s turned small", "%s quedó pequeño"),
    "%s ficou grande": ("%s turned large", "%s quedó grande"),
    "%s ficou médio": ("%s turned medium", "%s quedó mediano"),
    "pequeno": ("small", "pequeño"),
    "original": ("original", "original"),
    "Skills do chefe": ("Boss skills", "Habilidades del jefe"),
    "pela dificuldade anunciada (%d pontos)": ("from the announced difficulty (%d points)",
                                               "por la dificultad anunciada (%d puntos)"),
    "pela fala do NPC depois do abate (dificuldade %d)": ("from the NPC's line after the kill (difficulty %d)",
                                                          "por lo que dice el NPC después de matarlo (dificultad %d)"),
    "deduzido pela cura do chefe: morreu com %s de vida perdida": (
        "inferred from the boss's healing: died with %s of HP lost",
        "deducido por la curación del jefe: murió con %s de vida perdida"),
    "deduzido pela cura do chefe: morreu com %s de vida perdida (pode ser de %s a %s)": (
        "inferred from the boss's healing: died with %s of HP lost (could be %s to %s)",
        "deducido por la curación del jefe: murió con %s de vida perdida (puede ser de %s a %s)"),
    "deduzido pela cura do chefe: %s, perdeu no máximo %s (no mínimo este nível)": (
        "inferred from the boss's healing: %s, lost at most %s (at least this level)",
        "deducido por la curación del jefe: %s, perdió como máximo %s (como mínimo este nivel)"),
    "Visuais": ("Costumes", "Visuales"),
    "Personagem do replay": ("Character from the replay", "Personaje de la repetición"),
    "Look:": ("Look:", "Look:"),
    "Salvar look…": ("Save look…", "Guardar look…"),
    "↶ Desfazer": ("↶ Undo", "↶ Deshacer"),
    "Original do replay": ("Replay's original", "Original de la repetición"),
    "Salvar look": ("Save look", "Guardar look"),
    "Nome do look:": ("Name of the look:", "Nombre del look:"),
    "Classe:": ("Class:", "Clase:"),
    "Sexo:": ("Gender:", "Sexo:"),
    "Feminino": ("Female", "Femenino"),
    "Masculino": ("Male", "Masculino"),
    "Cabelo:": ("Hair:", "Cabello:"),
    "Cor do cabelo:": ("Hair color:", "Color del cabello:"),
    "Cor da roupa:": ("Outfit color:", "Color de la ropa:"),
    "Tirar": ("Remove", "Quitar"),
    "Chão:": ("Ground:", "Suelo:"),
    "Nenhum": ("None", "Ninguno"),
    "Grade de células": ("Cell grid", "Cuadrícula de celdas"),
    "Efeitos:": ("Effects:", "Efectos:"),
    "Pedras e efeitos": ("Stones and effects", "Piedras y efectos"),
    "Miniatura (personagem pela metade)": ("Miniature (character at half size)",
                                           "Miniatura (personaje a la mitad)"),
    "%d efeitos (as pedras primeiro; até %d ligados)": ("%d effects (stones first; up to %d on)",
                                                        "%d efectos (primero las piedras; hasta %d activos)"),
    "%d visuais": ("%d costumes", "%d visuales"),
    "Cabelo %d": ("Hair %d", "Cabello %d"),
    "%d cabelos": ("%d hairstyles", "%d peinados"),
    "Cor %d": ("Color %d", "Color %d"),
    "%d cores": ("%d colors", "%d colores"),
    "Cabelo": ("Hair", "Cabello"),
    "Cor do cabelo": ("Hair color", "Color del cabello"),
    "Cor da roupa": ("Outfit color", "Color de la ropa"),
    "nada": ("nothing", "nada"),
    "visual %d": ("costume %d", "visual %d"),
    "%d itens, mostrando %d: digite para procurar": ("%d items, showing %d: type to search",
                                                     "%d objetos, mostrando %d: escribe para buscar"),
    "%d itens": ("%d items", "%d objetos"),
    "Spotlight do mapa (multiplica tudo)": ("Map spotlight (multiplies everything)",
                                            "Spotlight del mapa (multiplica todo)"),
    "Monster Spotlight (lista do evento ou mapa marcado)": ("Monster Spotlight (event list or marked map)",
                                                            "Monster Spotlight (lista del evento o mapa marcado)"),
    "%s (lista do evento)": ("%s (event list)", "%s (lista del evento)"),
    "Lendo as gravações que já estavam na pasta (só desta vez): %d de %d. Pode continuar jogando; o relatório se completa sozinho.": ("Reading the recordings that were already in the folder (just this once): %d of %d. You can keep playing; the report fills in by itself.",
        "Leyendo las grabaciones que ya estaban en la carpeta (solo esta vez): %d de %d. Puedes seguir jugando; el informe se completa solo."),
    "Inclui as %d gravações que já estavam na pasta, lidas uma vez em %s.": ("Includes the %d recordings that were already in the folder, read once on %s.",
        "Incluye las %d grabaciones que ya estaban en la carpeta, leídas una vez el %s."),
    "Dados (o mesmo conteúdo acima, para a ferramenta de quem desenvolve)": ("Data (the same content as above, for the developer's tool)",
        "Datos (el mismo contenido de arriba, para la herramienta de quien desarrolla)"),
    "Uma linha por registro. As marcas (id, pc, cid) são sorteadas neste PC: só servem para não contar duas vezes o que vier repetido em relatórios seguidos e não revelam nomes de arquivo nem de personagem.": ("One line per record. The marks (id, pc, cid) are drawn at random on this PC: they only keep what comes repeated in later reports from being counted twice and reveal no file or character names.",
        "Una línea por registro. Las marcas (id, pc, cid) se sortean en este PC: solo sirven para no contar dos veces lo que venga repetido en informes seguidos y no revelan nombres de archivo ni de personaje."),
    "Calibrar: grave de novo": ("Calibrate: record again",
        "Calibrar: graba de nuevo"),
    "Gravações de %s a %s. Cada linha: os bônus de drop ativos no abate, os abates e quantos de cada item caíram (por abate).": ("Recordings from %s to %s. Each line: the drop bonuses active at the kill, the kills and how many of each item dropped (per kill).",
        "Grabaciones del %s al %s. Cada línea: los bonos de drop activos en la muerte, las muertes y cuántos de cada objeto cayeron (por muerte)."),
    "Calibrar este mapa": ("Calibrate this map",
        "Calibrar este mapa"),
    "pare e grave de novo (até 1 min)": ("stop and record again (within 1 min)",
        "detén y graba de nuevo (en 1 min)"),
    "Relatório de aprendizado…": ("Learning report…",
        "Informe de aprendizaje…"),
    "Relatório de aprendizado": ("Learning report",
        "Informe de aprendizaje"),
    "⟳ %s ainda não tem medida de XP exata. Para a previsão valer neste mapa: pare a gravação no jogo e comece outra em até 3 minutos (as duas seguidas dão a XP exata).": ("⟳ %s has no exact XP measurement yet. For the forecast to hold on this map: stop the recording in the game and start another within 3 minutes (the two in a row give the exact XP).",
        "⟳ %s todavía no tiene medida de XP exacta. Para que la previsión valga en este mapa: detén la grabación en el juego y comienza otra en menos de 3 minutos (las dos seguidas dan la XP exacta)."),
    "o que o programa aprendeu sobre XP e drops; você lê e manda se quiser": ("what the program learned about XP and drops; you read it and send it if you want",
        "lo que el programa aprendió sobre XP y drops; lo lees y lo envías si quieres"),
    "lista × %s, deste mapa medido por outros personagens (%d medidas)": ("list × %s, from this map measured by other characters (%d measurements)",
        "lista × %s, de este mapa medido por otros personajes (%d medidas)"),
    "lista × %s (este mapa medido por outros personagens: %d medidas)": ("list × %s (this map measured by other characters: %d measurements)",
        "lista × %s (este mapa medido por otros personajes: %d medidas)"),
    "lista × %s, deste mapa medido em gravações anteriores (%d medidas)": ("list × %s, from this map measured in earlier recordings (%d measurements)",
        "lista × %s, de este mapa medido en grabaciones anteriores (%d medidas)"),
    "lista × %s (este mapa medido em gravações anteriores: %d medidas)": ("list × %s (this map measured in earlier recordings: %d measurements)",
        "lista × %s (este mapa medido en grabaciones anteriores: %d medidas)"),
    "O que o Replay Master aprendeu sobre XP e drops nas suas gravações. Nada é enviado: se quiser ajudar a melhorar o programa, copie ou salve e mande para quem desenvolve (ou para quem você quiser). Não há nada pessoal no texto.": ("What Replay Master learned about XP and drops from your recordings. Nothing is sent: if you want to help improve the program, copy or save it and send it to the developer (or to anyone you like). There is nothing personal in the text.",
        "Lo que Replay Master aprendió sobre XP y drops en tus grabaciones. No se envía nada: si quieres ayudar a mejorar el programa, copia o guarda y envíalo a quien lo desarrolla (o a quien quieras). No hay nada personal en el texto."),
    "Salvar relatório": ("Save report",
        "Guardar informe"),
    "Texto": ("Text",
        "Texto"),
    "Salvo.": ("Saved.",
        "Guardado."),
    "Salvar como…": ("Save as…",
        "Guardar como…"),
    "Copiar tudo": ("Copy all",
        "Copiar todo"),
    "evento do servidor": ("server event",
        "evento del servidor"),
    "Cetro": ("Scepter",
        "Cetro"),
    "manual": ("manual",
        "manual"),
    "itens": ("items",
        "objetos"),
    "nenhum bônus de drop visível": ("no visible drop bonus",
        "ningún bono de drop visible"),
    "%d%% do trecho": ("%d%% of the stretch",
        "%d%% del tramo"),
    "Replay Master %s · relatório de aprendizado": ("Replay Master %s · learning report",
        "Replay Master %s · informe de aprendizaje"),
    "Gerado em %s. O programa não enviou nada: este texto só sai do seu PC se você mandar.": ("Generated on %s. The program sent nothing: this text only leaves your PC if you send it.",
        "Generado el %s. El programa no envió nada: este texto solo sale de tu PC si lo envías."),
    "Sem nada pessoal: sem nomes de personagem, conta, grupo ou guilda e sem nomes de arquivo. Os personagens aparecem como A, B, C.": ("Nothing personal: no character, account, party or guild names and no file names. Characters appear as A, B, C.",
        "Nada personal: sin nombres de personaje, cuenta, grupo o gremio y sin nombres de archivo. Los personajes aparecen como A, B, C."),
    "Personagens": ("Characters",
        "Personajes"),
    "níveis %d a %d": ("levels %d to %d",
        "niveles %d a %d"),
    "XP por mapa (XP real ÷ XP estimada pela lista de bônus)": ("XP per map (real XP ÷ XP estimated by the bonus list)",
        "XP por mapa (XP real ÷ XP estimada por la lista de bonos)"),
    "%s · %s · %d medidas, %s min · ×%s (de ×%s a ×%s) · personagens %s · monstros: %s": ("%s · %s · %d measurements, %s min · ×%s (from ×%s to ×%s) · characters %s · monsters: %s",
        "%s · %s · %d medidas, %s min · ×%s (de ×%s a ×%s) · personajes %s · monstruos: %s"),
    "%s: ×%s → ×%s (o mapa mudou: evento começou ou acabou?)": ("%s: ×%s → ×%s (the map changed: event started or ended?)",
        "%s: ×%s → ×%s (el mapa cambió: ¿empezó o terminó un evento?)"),
    "evento do servidor: +%d%% → +%d%% (deduzido pela XP exata)": ("server event: +%d%% → +%d%% (deduced from exact XP)",
        "evento del servidor: +%d%% → +%d%% (deducido por la XP exacta)"),
    "Mudanças detectadas": ("Detected changes",
        "Cambios detectados"),
    "Medidas de XP exata (uma por linha)": ("Exact XP measurements (one per line)",
        "Medidas de XP exacta (una por línea)"),
    "data · mapa · minutos · abates (divididos) · real÷estimado · personagem e nível · mortes · missões · bônus · monstros": ("date · map · minutes · kills (shared) · real÷estimated · character and level · deaths · quests · bonuses · monsters",
        "fecha · mapa · minutos · muertes (compartidas) · real÷estimado · personaje y nivel · muertes del personaje · misiones · bonos · monstruos"),
    "%d sem seguro": ("%d without insurance",
        "%d sin seguro"),
    "%d com seguro": ("%d with insurance",
        "%d con seguro"),
    "sem mortes": ("no deaths",
        "sin muertes"),
    "missões %s": ("quests %s",
        "misiones %s"),
    "sem missões": ("no quests",
        "sin misiones"),
    "Monstros que o programa ainda não conhece a XP": ("Monsters whose XP the program does not know yet",
        "Monstruos cuya XP el programa aún no conoce"),
    "%s (%s) · mapas %s · %d abates em %d gravações · visto por último em %s": ("%s (%s) · maps %s · %d kills in %d recordings · last seen on %s",
        "%s (%s) · mapas %s · %d muertes en %d grabaciones · visto por última vez el %s"),
    "Recompensas de missão medidas (sem bônus)": ("Measured quest rewards (without bonuses)",
        "Recompensas de misión medidas (sin bonos)"),
    "missão %s (%s)": ("quest %s (%s)", "misión %s (%s)"),
    "na entrega": ("at the turn-in", "en la entrega"),
    "nível %s": ("level %s", "nivel %s"),
    "o programa já esperava %s": ("the program already expected %s", "el programa ya esperaba %s"),
    "entregue junto com %s: o total dividido entre elas": ("turned in together with %s: the total split among them",
        "entregada junto con %s: el total dividido entre ellas"),
    "XP de nível diferente da tabela do programa": ("Level XP different from the program's table",
        "XP de nivel distinta de la tabla del programa"),
    "%s nível %s: o jogo mandou %s, a tabela do programa diz %s": ("%s level %s: the game sent %s, the program's table says %s",
        "%s nivel %s: el juego envió %s, la tabla del programa dice %s"),
    "Drops (monstros que você matou dando a maior parte do dano)": ("Drops (monsters you killed doing most of the damage)",
        "Drops (monstruos que mataste haciendo la mayor parte del daño)"),
    "Gravações de %s a %s. Só abates isolados (nenhum outro monstro morreu até 0,35 s antes ou depois), para saber de quem caiu cada item. Cada linha: os bônus de drop ativos no abate, os abates e quantos de cada item caíram (por abate).": ("Recordings from %s to %s. Only isolated kills (no other monster died within 0.35 s before or after), so we know who dropped each item. Each line: the drop bonuses active at the kill, the kills and how many of each item dropped (per kill).",
        "Grabaciones del %s al %s. Solo muertes aisladas (ningún otro monstruo murió hasta 0,35 s antes o después), para saber de quién cayó cada objeto. Cada línea: los bonos de drop activos en la muerte, las muertes y cuántos de cada objeto cayeron (por muerte)."),
    "abates": ("kills",
        "muertes"),
    "nada caiu": ("nothing dropped",
        "no cayó nada"),
    "Ainda não há nada aprendido: grave o farm (com uma subida de nível ou duas gravações seguidas) e volte aqui.": ("Nothing learned yet: record your farming (with a level-up or two recordings in a row) and come back here.",
        "Todavía no hay nada aprendido: graba el farmeo (con una subida de nivel o dos grabaciones seguidas) y vuelve aquí."),
    "Para ajudar a melhorar o Replay Master: copie este texto e mande para quem desenvolve o programa (ou para quem você quiser).": ("To help improve Replay Master: copy this text and send it to the developer (or to anyone you like).",
        "Para ayudar a mejorar Replay Master: copia este texto y envíalo a quien desarrolla el programa (o a quien quieras)."),
    "lista × %s, de %d medidas neste mapa": ("list × %s, from %d measurements on this map",
                                             "lista × %s, de %d medidas en este mapa"),
    "lista × %s, de %d medidas de outros mapas": ("list × %s, from %d measurements on other maps",
                                                  "lista × %s, de %d medidas de otros mapas"),
    "lista × %s (%d medidas neste mapa)": ("list × %s (%d measurements on this map)",
                                           "lista × %s (%d medidas en este mapa)"),
    "lista × %s (%d medidas de outros mapas; este mapa ainda sem medida)": (
        "list × %s (%d measurements on other maps; none on this map yet)",
        "lista × %s (%d medidas de otros mapas; este mapa aún sin medida)"),
    "Cada mapa aprende sozinho quanto rende, com a XP exata; marcar aqui fixa um percentual.": (
        "Each map learns by itself how much it pays, from the exact XP; marking it here sets a fixed percentage.",
        "Cada mapa aprende solo cuánto rinde, con la XP exacta; marcarlo aquí fija un porcentaje."),
    "Monster Spotlight até %s: os %d monstros da lista do evento já contam sozinhos.": (
        "Monster Spotlight until %s: the %d monsters on the event list already count by themselves.",
        "Monster Spotlight hasta %s: los %d monstruos de la lista del evento ya cuentan solos."),
    "morte sem seguro −%s": ("death without insurance −%s", "muerte sin seguro −%s"),
    "%d mortes sem seguro −%s": ("%d deaths without insurance −%s", "%d muertes sin seguro −%s"),
    "O mapa marcado vale só para os monstros fora da lista.": (
        "A marked map only counts for monsters that are not on the list.",
        "El mapa marcado solo vale para los monstruos fuera de la lista."),
    "Mapas ▾": ("Maps ▾", "Mapas ▾"),
    "%s: +%g%% em %s da gravação": ("%s: +%g%% for %s of the recording", "%s: +%g%% en %s de la grabación"),
    "%s não está marcado como spotlight (botão Mapas)": ("%s is not marked as spotlight (Maps button)",
                                                         "%s no está marcado como spotlight (botón Mapas)"),
    "%s em spotlight (+%g%%)": ("%s in spotlight (+%g%%)", "%s en spotlight (+%g%%)"),
    "%s: o spotlight de +%g%% acabou em %s": ("%s: the +%g%% spotlight ended on %s",
                                              "%s: el spotlight de +%g%% terminó el %s"),
    "sem spotlight": ("no spotlight", "sin spotlight"),
    "Outro %…": ("Other %…", "Otro %…"),
    "Spotlight": ("Spotlight", "Spotlight"),
    "Quanto o spotlight de %s rende a mais (%%)?": ("How much extra does the spotlight on %s give (%%)?",
                                                    "¿Cuánto rinde de más el spotlight de %s (%%)?"),
    "O programa marca o mapa sozinho quando a XP exata fecha com o spotlight.": (
        "The program marks the map by itself when the exact XP matches the spotlight.",
        "El programa marca el mapa solo cuando la XP exacta cierra con el spotlight."),
    "médio": ("medium", "mediano"),
    "grande": ("large", "grande"),
    "Tamanho: %s (era %s)": ("Size: %s (was %s)", "Tamaño: %s (era %s)"),
    "Golpes de %s não tiram dano": ("%s hits deal no damage", "Los golpes de %s no hacen daño"),
    "Propriedade: %s %d": ("Element: %s %d", "Propiedad: %s %d"),
    "Bata com: %s": ("Hit with: %s", "Golpea con: %s"),
    "Evite: %s": ("Avoid: %s", "Evita: %s"),
    "Seu ataque: %s → %d%%": ("Your attack: %s → %d%%", "Tu ataque: %s → %d%%"),
    "Fechar este aviso": ("Close this warning", "Cerrar este aviso"),
    "Não mostrar mais o aviso do chefe": ("Stop showing the boss warning", "No mostrar más el aviso del jefe"),
    "Clique: fechar · botão direito: desligar o aviso do chefe": (
        "Click: close · right-click: turn off the boss warning", "Clic: cerrar · clic derecho: desactivar el aviso del jefe"),
    "Avisar quando o chefe trocar de propriedade ou tamanho (5 s)": (
        "Warn when the boss changes element or size (5 s)", "Avisar cuando el jefe cambie de propiedad o tamaño (5 s)"),
    "Econômica": ("Economy", "Económica"),
    "Executiva": ("Business", "Ejecutiva"),
    "Primeira Classe": ("First Class", "Primera Clase"),
    "pela redução de dano do chefe (%d%%)": ("from the boss's damage reduction (%d%%)",
                                             "por la reducción de daño del jefe (%d%%)"),
    "Sem golpe visível: a vida caiu sem um ataque no replay": (
        "No visible hit: HP dropped with no attack in the replay", "Sin golpe visible: la vida bajó sin un ataque en el replay"),
    "Causa incerta: o último golpe visível não bastava": ("Unclear cause: the last visible hit wasn't enough",
                                                         "Causa incierta: el último golpe visible no bastaba"),
    ": armadilha do mapa": (": map trap", ": trampa del mapa"),
    ": União Solar (atacou com %s de HP)": (": União Solar (attacked at %s HP)", ": União Solar (atacó con %s de HP)"),
    "pouco": ("low", "poco"),
    "Topo": ("Upper headgear", "Casco superior"),
    "Meio": ("Middle headgear", "Casco medio"),
    "Baixo": ("Lower headgear", "Casco inferior"),
    "Armadura": ("Armor", "Armadura"),
    "Arma": ("Weapon", "Arma"),
    "Escudo": ("Shield", "Escudo"),
    "Capa": ("Garment", "Capa"),
    "Sapato": ("Shoes", "Zapatos"),
    "Acessório esq.": ("Accessory L", "Accesorio izq."),
    "Acessório dir.": ("Accessory R", "Accesorio der."),
    "Munição": ("Ammo", "Munición"),
    "Visual topo": ("Costume upper", "Visual superior"),
    "Visual meio": ("Costume middle", "Visual medio"),
    "Visual baixo": ("Costume lower", "Visual inferior"),
    "Visual capa": ("Costume garment", "Visual capa"),
    "Sombrio armadura": ("Shadow armor", "Sombrío armadura"),
    "Sombrio arma": ("Shadow weapon", "Sombrío arma"),
    "Sombrio escudo": ("Shadow shield", "Sombrío escudo"),
    "Sombrio sapato": ("Shadow shoes", "Sombrío zapatos"),
    "Sombrio acess. dir.": ("Shadow acc. R", "Sombrío acc. der."),
    "Sombrio acess. esq.": ("Shadow acc. L", "Sombrío acc. izq."),
    " · grau %s": (" · grade %s", " · grado %s"),
    # tipos de status (chaves internas em português; só a tela traduz)
    "Sistema": ("System", "Sistema"),
    "Grupo/suporte": ("Party/support", "Grupo/soporte"),
    "Consumível": ("Consumable", "Consumible"),
    "Serviço": ("Service", "Servicio"),
    "saiu %s": ("rolled %s", "salió %s"),
    "Outro": ("Other", "Otro"),
    "Classe/outros": ("Class/other", "Clase/otros"),
    # --- análise (analysis.py) ---------------------------------------------------
    "Homúnculo": ("Homunculus", "Homúnculo"),
    "Mercenário": ("Mercenary", "Mercenario"),
    "Elemental": ("Elemental", "Elemental"),
    "Planta": ("Plant", "Planta"),
    "Invocação": ("Summon", "Invocación"),
    " (%d fases)": (" (%d phases)", " (%d fases)"),
    " ★ (%d fases)": (" ★ (%d phases)", " ★ (%d fases)"),
    "%s — %s em combate": ("%s — %s in combat", "%s — %s en combate"),
    "Armadilha do mapa": ("Map trap", "Trampa del mapa"),
    "Armadilha": ("Trap", "Trampa"),
    " (errou)": (" (missed)", " (falló)"),
    "HP atualizado": ("HP updated", "HP actualizado"),
    " (%d%% do HP máx.)": (" (%d%% of max HP)", " (%d%% del HP máx.)"),
    " (~%d%% do HP máx.)": (" (~%d%% of max HP)", " (~%d%% del HP máx.)"),
    "Sem golpe visível": ("No visible hit", "Sin golpe visible"),
    "HP perdido (efeitos no momento: %s)": ("HP lost (effects at that moment: %s)",
                                            "HP perdido (efectos en ese momento: %s)"),
    # --- testes ------------------------------------------------------------------
    "DPS (em combate)": ("DPS (in combat)", "DPS (en combate)"),
    "DPS do 1º ao último golpe": ("DPS from first to last hit", "DPS del 1.º al último golpe"),
    "Dano": ("Damage", "Daño"),
    "Tempo em combate": ("Time in combat", "Tiempo en combate"),
    "Acertos": ("Hits", "Golpes"),
    "Maior golpe": ("Biggest hit", "Golpe más grande"),
    # --- janela de análise ------------------------------------------------------
    "Sessão inteira": ("Whole session", "Sesión completa"),
    "Último encontro (acompanha)": ("Latest encounter (follows)", "Último encuentro (sigue)"),
    "Sem eventos de dano para exibir.": ("No damage events to show.", "No hay eventos de daño para mostrar."),
    "Nenhum dano neste recorte.": ("No damage in this range.", "No hay daño en este rango."),
    "Análise — Replay Master   (Ctrl + roda do mouse: tamanho)": (
        "Analysis — Replay Master   (Ctrl + mouse wheel: size)", "Análisis — Replay Master   (Ctrl + rueda: tamaño)"),
    "Análise": ("Analysis", "Análisis"),
    "Copiar ranking": ("Copy ranking", "Copiar ranking"),
    "Recorte:": ("Range:", "Rango:"),
    "Agrupar fases dos MVPs": ("Group MVP phases", "Agrupar fases de los MVPs"),
    "Dano do grupo": ("Party damage", "Daño del grupo"),
    "DPS do grupo": ("Party DPS", "DPS del grupo"),
    "Em combate": ("In combat", "En combate"),
    "Jogadores": ("Players", "Jugadores"),
    "Eventos de dano": ("Damage events", "Eventos de daño"),
    "Gravação": ("Recording", "Grabación"),
    "Resumo": ("Summary", "Resumen"),
    "Seu dano": ("Your damage", "Tu daño"),
    "Seu DPS (em combate)": ("Your DPS (in combat)", "Tu DPS (en combate)"),
    "Skill mais usada": ("Most used skill", "Skill más usada"),
    "Abates (golpe fatal)": ("Kills (killing blow)", "Muertes causadas (golpe final)"),
    "Dano recebido": ("Damage taken", "Daño recibido"),
    "Mortes": ("Deaths", "Muertes"),
    "Seus maiores golpes": ("Your biggest hits", "Tus golpes más grandes"),
    "Tempo": ("Time", "Tiempo"),
    "Habilidade": ("Skill", "Habilidad"),
    "Alvo": ("Target", "Objetivo"),
    "Hits": ("Hits", "Hits"),
    "Fonte": ("Source", "Fuente"),
    "De onde veio o dano que você levou": ("Where the damage you took came from",
                                           "De dónde vino el daño que recibiste"),
    "Jogadores — dano de invocações e skills de chão conta para o dono": (
        "Players — damage from summons and ground skills counts for the owner",
        "Jugadores — el daño de invocaciones y skills de suelo cuenta para el dueño"),
    "Jogador": ("Player", "Jugador"),
    "Classe": ("Class", "Clase"),
    "Erros": ("Misses", "Fallos"),
    "Monstros": ("Monsters", "Monstruos"),
    "Abates": ("Kills", "Muertes causadas"),
    "Habilidades": ("Skills", "Habilidades"),
    "Dano total": ("Total damage", "Daño total"),
    "Dano médio": ("Average damage", "Daño medio"),
    "Hits médios": ("Average hits", "Hits medios"),
    "Cast médio": ("Average cast", "Cast medio"),
    "Monstros atingidos": ("Monsters hit", "Monstruos golpeados"),
    "Monstro": ("Monster", "Monstruo"),
    "Dano ao longo do tempo (todos)": ("Damage over time (everyone)", "Daño a lo largo del tiempo (todos)"),
    "Dano a cada": ("Damage every", "Daño cada"),
    "Monstros atacados — clique para ver o confronto": ("Monsters attacked — click to see the fight",
                                                        "Monstruos atacados — haz clic para ver el combate"),
    "ID do mob": ("Mob ID", "ID del mob"),
    "Atacantes": ("Attackers", "Atacantes"),
    "HP máx.": ("Max HP", "HP máx."),
    "Tempo até abate": ("Time to kill", "Tiempo hasta matarlo"),
    "Abatido por": ("Killed by", "Matado por"),
    "Dano por jogador": ("Damage by player", "Daño por jugador"),
    "Linha do tempo": ("Timeline", "Línea de tiempo"),
    "uma linha por jogador · tracejado = troca de fase": ("one line per player · dashed = phase change",
                                                          "una línea por jugador · discontinua = cambio de fase"),
    "Habilidades usadas contra ele": ("Skills used against it", "Habilidades usadas contra él"),
    "Habilidades do monstro": ("Monster skills", "Habilidades del monstruo"),
    "Com dano e de suporte/debuff.   Filtrar por alvo:": ("With damage and support/debuff.   Filter by target:",
                                                          "Con daño y de soporte/debuff.   Filtrar por objetivo:"),
    "Todos os alvos": ("All targets", "Todos los objetivos"),
    "ID": ("ID", "ID"),
    "Usos sem dano": ("Uses without damage", "Usos sin daño"),
    "Análise de DPS": ("DPS analysis", "Análisis de DPS"),
    "Jogador:": ("Player:", "Jugador:"),
    "  Barras a cada": ("  Bars every", "  Barras cada"),
    "Limpar seleção": ("Clear selection", "Borrar selección"),
    "Estatísticas da janela": ("Window stats", "Estadísticas del tramo"),
    "Janela": ("Window", "Tramo"),
    "DPS médio": ("Average DPS", "DPS medio"),
    "Intervalo médio": ("Average interval", "Intervalo medio"),
    "Dano por golpe": ("Damage per hit", "Daño por golpe"),
    "Maior intervalo": ("Longest interval", "Intervalo más largo"),
    "Skills distintas": ("Distinct skills", "Skills distintas"),
    "Skill com mais dano": ("Top damage skill", "Skill con más daño"),
    "Habilidades no trecho": ("Skills in the window", "Habilidades en el tramo"),
    "Encontro %d · %s–%s · %s": ("Encounter %d · %s–%s · %s", "Encuentro %d · %s–%s · %s"),
    "sem replay aberto — comece a gravar no jogo ou abra um replay salvo": (
        "no replay open — start recording in the game or open a saved replay",
        "sin replay abierto — empieza a grabar en el juego o abre un replay guardado"),
    "● ao vivo": ("● live", "● en vivo"),
    "gravando": ("recording", "grabando"),
    "replay encerrado": ("replay ended", "replay terminado"),
    "%s · gravado %02d/%02d às %02d:%02d": ("%s · recorded %02d/%02d at %02d:%02d",
                                            "%s · grabado %02d/%02d a las %02d:%02d"),
    "%s · %s · nível %d": ("%s · %s · level %d", "%s · %s · nivel %d"),
    "%s do grupo": ("%s of the party", "%s del grupo"),
    "tempo em combate %s": ("time in combat %s", "tiempo en combate %s"),
    "como no Ragna Recap": ("same as Ragna Recap", "igual que en Ragna Recap"),
    "%d erros · %d críticos": ("%d misses · %d crits", "%d fallos · %d críticos"),
    "%d usos": ("%d uses", "%d usos"),
    "%d chefes": ("%d bosses", "%d jefes"),
    "%d acertos": ("%d hits", "%d golpes"),
    "dano %s": ("damage %s", "daño %s"),
    "Fase %d": ("Phase %d", "Fase %d"),
    "Nenhum monstro atacado neste recorte.": ("No monsters attacked in this range.",
                                              "Ningún monstruo atacado en este rango."),
    "HP máx. %s": ("Max HP %s", "HP máx. %s"),
    "abatido em %s por %s": ("killed in %s by %s", "matado en %s por %s"),
    "%s (você)": ("%s (you)", "%s (tú)"),
    "DPS móvel (5 s)": ("Rolling DPS (5 s)", "DPS móvil (5 s)"),
    "média da janela: %s": ("window average: %s", "promedio del tramo: %s"),
    "Nenhum dano deste jogador no recorte.": ("No damage from this player in the range.",
                                              "Ningún daño de este jugador en el rango."),
    "Estatísticas da janela — %s": ("Window stats — %s", "Estadísticas del tramo — %s"),
    "recorte inteiro (arraste no gráfico para escolher)": ("whole range (drag on the chart to pick)",
                                                           "rango completo (arrastra en el gráfico para elegir)"),
    "do 1º ao último golpe": ("from first to last hit", "del 1.º al último golpe"),
    "tudo": ("all", "todo"),
    "Buffs": ("Buffs", "Buffs"),
    "Seus buffs": ("Your buffs", "Tus buffs"),
    "Buff": ("Buff", "Buff"),
    "Tipo": ("Type", "Tipo"),
    "Tempo ativo em combate": ("Uptime in combat", "Tiempo activo en combate"),
    "Aplicações": ("Applications", "Aplicaciones"),
    "Já estava no início": ("Already on at start", "Ya estaba al inicio"),
    "Agora": ("Now", "Ahora"),
    "Debuffs no monstro": ("Debuffs on the monster", "Debuffs en el monstruo"),
    "Debuff": ("Debuff", "Debuff"),
    "Tempo ativo enquanto apanhava": ("Uptime while being hit", "Tiempo activo mientras recibía golpes"),
    "Importante": ("Important", "Importante"),
    "sim": ("yes", "sí"),
    "ativo · %s": ("active · %s", "activo · %s"),
    "ativo": ("active", "activo"),
    "Seus buffs — %% do tempo em combate, vivo (%s). Em vermelho: buff de grupo ou consumível ativo em "
    "menos de 80%% desse tempo.": (
        "Your buffs — %% of the time in combat, alive (%s). In red: party buff or consumable active for "
        "less than 80%% of that time.",
        "Tus buffs — %% del tiempo en combate, vivo (%s). En rojo: buff de grupo o consumible activo menos "
        "del 80%% de ese tiempo."),
    "apanhou durante %s": ("was hit for %s", "recibió golpes durante %s"),
    "Mortes de jogadores — HP só é conhecido para você e para quem está no seu grupo": (
        "Player deaths — HP is only known for you and your party",
        "Muertes de jugadores — el HP solo se conoce para ti y para tu grupo"),
    "Causa": ("Cause", "Causa"),
    "Golpe": ("Hit", "Golpe"),
    "HP antes": ("HP before", "HP antes"),
    "Overkill": ("Overkill", "Overkill"),
    "Dano em 5 s": ("Damage in 5 s", "Daño en 5 s"),
    "Antes da morte": ("Before death", "Antes de morir"),
    "Habilidade / evento": ("Skill / event", "Habilidad / evento"),
    "HP": ("HP", "HP"),
    "União Solar, Lunar e Estelar (atacou com %s de HP)": ("União Solar, Lunar e Estelar (attacked at %s HP)",
                                                           "União Solar, Lunar e Estelar (atacó con %s de HP)"),
    "20% ou menos": ("20% or less", "20% o menos"),
    "sem golpe visível (efeito, debuff ou algo fora da tela)": (
        "no visible hit (effect, debuff or something off screen)",
        "sin golpe visible (efecto, debuff o algo fuera de pantalla)"),
    "%s · %s (dano fixo, sem número na tela)": ("%s · %s (fixed damage, no number on screen)",
                                                "%s · %s (daño fijo, sin número en pantalla)"),
    " — %s de %s (dano fixo, sem número na tela)": (" — %s from %s (fixed damage, no number on screen)",
                                                    " — %s de %s (daño fijo, sin número en pantalla)"),
    " (sem número na tela)": (" (no number on screen)", " (sin número en pantalla)"),
    "golpe fora da tela": ("off-screen hit", "golpe fuera de pantalla"),
    "provável golpe de %s fora da tela (sobrecarga há %d s)": (
        "probably a hit from %s off screen (overload for %d s)",
        "probable golpe de %s fuera de pantalla (sobrecarga hace %d s)"),
    " — provável golpe de %s fora da tela": (" — probably a hit from %s off screen",
                                             " — probable golpe de %s fuera de pantalla"),
    ": provável golpe de %s fora da tela": (": probably a hit from %s off screen",
                                            ": probable golpe de %s fuera de pantalla"),
    "Provável golpe de %s fora da tela · sobrecarga há %d s": (
        "Probably a hit from %s off screen · overload for %d s",
        "Probable golpe de %s fuera de pantalla · sobrecarga hace %d s"),
    "a explosão não manda pacote de dano: tira um valor fixo de HP de quem está perto "
    "(no Aquila, 120.000 na %s e 300.000 na %s)": (
        "the explosion sends no damage packet: it takes a fixed amount of HP from anyone nearby "
        "(on Aquila, 120,000 at %s and 300,000 at %s)",
        "la explosión no envía paquete de daño: quita un valor fijo de HP a quien está cerca "
        "(en Aquila, 120.000 en %s y 300.000 en %s)"),
    "o chefe estava fora da tela e em sobrecarga há %d s: o golpe dele cresce a cada segundo "
    "de sobrecarga e, de fora da tela, não chega ao replay nem aparece no jogo": (
        "the boss was off screen and in overload for %d s: its hits grow every second of overload and, "
        "from off screen, they reach neither the replay nor the game screen",
        "el jefe estaba fuera de pantalla y en sobrecarga hace %d s: su golpe crece a cada segundo "
        "de sobrecarga y, desde fuera de pantalla, no llega al replay ni aparece en el juego"),
    "último golpe: %s · %s (não bastava sozinho)": ("last hit: %s · %s (not enough on its own)",
                                                    "último golpe: %s · %s (no bastaba solo)"),
    "Nenhuma morte de jogador neste recorte.": ("No player deaths in this range.",
                                                "Ninguna muerte de jugador en este rango."),
    "%s morreu em %s": ("%s died at %s", "%s murió en %s"),
    " — armadilha do mapa": (" — map trap", " — trampa del mapa"),
    " · overkill ~%s": (" · overkill ~%s", " · overkill ~%s"),
    " — União Solar, Lunar e Estelar": (" — União Solar, Lunar e Estelar", " — União Solar, Lunar e Estelar"),
    " — %s de %s: %s": (" — %s from %s: %s", " — %s de %s: %s"),
    " · overkill %s": (" · overkill %s", " · overkill %s"),
    " (o golpe foi %.1f× o HP que restava)": (" (the hit was %.1f× the HP left)",
                                              " (el golpe fue %.1f× el HP que quedaba)"),
    "as armadilhas da Torre da Constelação tiram uma %% fixa do HP máx. (irredutível), que sobe com a "
    "dificuldade e conforme o chefe perde vida; a %% vem das armadilhas que não mataram%s": (
        "the Constellation Tower traps take a fixed %% of max HP (irreducible), which grows with the difficulty "
        "and as the boss loses HP; the %% comes from the traps that didn't kill%s",
        "las trampas de la Torre de la Constelación quitan un %% fijo del HP máx. (irreducible), que sube con la "
        "dificultad y a medida que el jefe pierde vida; el %% viene de las trampas que no mataron%s"),
    " — HP antes: %s": (" — HP before: %s", " — HP antes: %s"),
    "a armadilha estimada era menor que o último HP conhecido: o HP do grupo chega com atraso, então algum "
    "golpe pode ter vindo antes": (
        "the estimated trap was smaller than the last known HP: party HP arrives late, so some hit may have "
        "come first",
        "la trampa estimada era menor que el último HP conocido: el HP del grupo llega con retraso, así que "
        "algún golpe pudo llegar antes"),
    "com a União, cada ataque físico custa 2%% do HP máx. e atacar com 20%% de HP ou menos mata na hora. HP no "
    "último registro: %s%s": (
        "with União, each physical attack costs 2%% of max HP and attacking at 20%% HP or less kills instantly. "
        "HP at last record: %s%s",
        "con la União, cada ataque físico cuesta el 2%% del HP máx. y atacar con 20%% de HP o menos mata al "
        "instante. HP en el último registro: %s%s"),
    " (%d%% de %s)": (" (%d%% of %s)", " (%d%% de %s)"),
    "HP gasto pela União nos 10 s antes: %s": ("HP spent by União in the 10 s before: %s",
                                               "HP gastado por la União en los 10 s anteriores: %s"),
    "HP antes do último golpe: %s%s": ("HP before the last hit: %s%s", "HP antes del último golpe: %s%s"),
    " de %s": (" of %s", " de %s"),
    "perdeu %s de HP sem golpe visível": ("lost %s HP with no visible hit", "perdió %s de HP sin golpe visible"),
    "o último golpe visível (%s) era menor que o HP: a causa real não apareceu no replay": (
        "the last visible hit (%s) was smaller than the HP: the real cause isn't in the replay",
        "el último golpe visible (%s) era menor que el HP: la causa real no aparece en el replay"),
    "dano recebido nos últimos 5 s: %s em %d golpes": ("damage taken in the last 5 s: %s in %d hits",
                                                       "daño recibido en los últimos 5 s: %s en %d golpes"),
    "efeitos ativos: ": ("active effects: ", "efectos activos: "),
    "Testes": ("Tests", "Pruebas"),
    "Salvar recorte atual": ("Save current range", "Guardar rango actual"),
    "Renomear": ("Rename", "Renombrar"),
    "Excluir": ("Delete", "Borrar"),
    "Gravado em": ("Recorded", "Grabado el"),
    "Rótulo": ("Label", "Etiqueta"),
    "Métrica": ("Metric", "Métrica"),
    "Skill": ("Skill", "Skill"),
    "A dano": ("A damage", "A daño"),
    "B dano": ("B damage", "B daño"),
    "Equipamento": ("Equipment", "Equipo"),
    "Slot": ("Slot", "Slot"),
    "A tempo ativo": ("A uptime", "A tiempo activo"),
    "B tempo ativo": ("B uptime", "B tiempo activo"),
    "%d teste(s). Os encontros contra bonecos de treino são salvos sozinhos. Ctrl + clique escolhe dois para "
    "comparar.": (
        "%d test(s). Fights against training dummies are saved automatically. Ctrl + click picks two to compare.",
        "%d prueba(s). Las peleas contra muñecos de entrenamiento se guardan solas. Ctrl + clic elige dos para "
        "comparar."),
    "Escolha um teste (compara com o anterior do mesmo personagem) ou dois.": (
        "Pick a test (compares with the previous one of the same character) or two.",
        "Elige una prueba (compara con la anterior del mismo personaje) o dos."),
    "A: %s     B: %s": ("A: %s     B: %s", "A: %s     B: %s"),
    "Salvar teste": ("Save test", "Guardar prueba"),
    "Rótulo (ex.: com Coroa +12, sem Impositio):": ("Label (e.g. with +12 Crown, no Impositio):",
                                                    "Etiqueta (ej.: con Corona +12, sin Impositio):"),
    "Renomear teste": ("Rename test", "Renombrar prueba"),
    "Rótulo:": ("Label:", "Etiqueta:"),
    "Copiado!": ("Copied!", "¡Copiado!"),
    "Encontro": ("Encounter", "Encuentro"),
    # --- Dedo Duro (aba) -----------------------------------------------------------
    "Dedo Duro": ("Snitch", "Soplón"),
    "Chefe:": ("Boss:", "Jefe:"),
    "Copiar relatório": ("Copy report", "Copiar informe"),
    "Fora do grupo": ("Outside the party", "Fuera del grupo"),
    "Gravidade": ("Severity", "Gravedad"),
    "Fase": ("Phase", "Fase"),
    "O quê": ("What", "Qué"),
    "Quem": ("Who", "Quién"),
    "Detalhe": ("Detail", "Detalle"),
    "Fase 1": ("Phase 1", "Fase 1"),
    "Fase 2": ("Phase 2", "Fase 2"),
    "Fase 3": ("Phase 3", "Fase 3"),
    "Buffs no clímax": ("Buffs at the climax", "Buffs en el clímax"),
    "Recarga / AP": ("Cooldown / AP", "Recarga / AP"),
    "Debuffs no chefe": ("Debuffs on the boss", "Debuffs en el jefe"),
    "Quem aplica": ("Who applies", "Quién aplica"),
    "Observação": ("Note", "Nota"),
    "Início": ("Start", "Inicio"),
    "Sem Garra": ("No Garra Sombria", "Sin Garra Sombria"),
    "Dor Máxima": ("Dor Máxima", "Dor Máxima"),
    "Refletidos": ("Reflected", "Reflejados"),
    "Executores": ("Executor", "Executor"),
    "Morreu": ("Died", "Murió"),
    "Tempo morto": ("Time dead", "Tiempo muerto"),
    "Volta": ("Back", "Vuelta"),
    "Buffs que não voltaram em 15 s": ("Buffs not back within 15 s", "Buffs que no volvieron en 15 s"),
    "Elemento": ("Element", "Elemento"),
    "Dano no Florescer": ("Damage during Florescer", "Daño durante Florescer"),
    "Com fogo": ("With fire", "Con fuego"),
    "Sem conversor": ("No converter", "Sin conversor"),
    "Não visível": ("Not visible", "No visible"),
    "Situação": ("Status", "Situación"),
    "Papel": ("Role", "Rol"),
    "Dano no chefe": ("Damage on the boss", "Daño al jefe"),
    "% do dano": ("% of damage", "% del daño"),
    "Maior tempo morto": ("Longest time dead", "Mayor tiempo muerto"),
    "Veneno": ("Poison", "Veneno"),
    "Arma com veneno": ("Poisoned weapon", "Arma con veneno"),
    "Chefe c/ Potencializar Veneno": ("Boss with Potencializar Veneno", "Jefe con Potencializar Veneno"),
    "Os dois juntos": ("Both together", "Los dos juntos"),
    "Só o que faltou (abaixo de 50% em alguma fase)": ("Only what was missing (below 50% in some phase)",
                                                       "Solo lo que faltó (debajo del 50% en alguna fase)"),
    "Nenhuma luta contra chefe neste recorte": ("No boss fights in this range", "Ninguna pelea contra jefes en este rango"),
    "O Dedo Duro olha as lutas contra MVPs, chefes de instância e bonecos de treino.": (
        "The Snitch looks at fights against MVPs, instance bosses and training dummies.",
        "El Soplón mira las peleas contra MVPs, jefes de instancia y muñecos de entrenamiento."),
    "MVP": ("MVP", "MVP"),
    "boneco de treino": ("training dummy", "muñeco de entrenamiento"),
    "chefe": ("boss", "jefe"),
    "não morreu": ("not killed", "no murió"),
    "morto em %s": ("killed in %s", "muerto en %s"),
    "elemento %s %d%s": ("element %s %d%s", "elemento %s %d%s"),
    " (vantagem: %s)": (" (advantage: %s)", " (ventaja: %s)"),
    " (nenhum elemento tem vantagem; só o Florescer muda isso)": (
        " (no element has an advantage; only Florescer changes that)",
        " (ningún elemento tiene ventaja; solo Florescer cambia eso)"),
    "elemento do chefe desconhecido: só a regra do Florescer vale": (
        "boss element unknown: only the Florescer rule applies",
        "elemento del jefe desconocido: solo vale la regla de Florescer"),
    "usa Dor Máxima (reflete dano)": ("uses Dor Máxima (reflects damage)", "usa Dor Máxima (refleja daño)"),
    "grupo: ● %d grave%s   ◐ %d atenção": ("party: ● %d serious%.0s   ◐ %d warning", "grupo: ● %d grave%s   ◐ %d atención"),
    "Grupo (%d)": ("Party (%d)", "Grupo (%d)"),
    "Fora do grupo (%d)": ("Outside the party (%d)", "Fuera del grupo (%d)"),
    "O que faltou e o que deu errado — %d grave(s), %d de atenção, %d informativo(s)": (
        "What was missing and what went wrong — %d serious, %d warning(s), %d info",
        "Qué faltó y qué salió mal — %d grave(s), %d de atención, %d informativo(s)"),
    "Só no clímax, por fase e com quem está vivo; só é cobrado o que alguma classe do grupo dá. De quem gravou, "
    "todos os buffs aparecem. Dos outros, buff dado antes de começar a gravar só aparece quando acaba (? = não dá "
    "para saber; grave antes de buffar). Competentia, Benedictum, Presens Acies, Argutus, Lauda, Reencarnação das "
    "Almas e Talismã do Guerreiro/Mago o jogo não mostra nos outros jogadores: desses, só se cobra de quem gravou.": (
        "Climax only, per phase and only while alive; something is only flagged if a class in the party provides "
        "it. All of the recorder's buffs are visible. For others, a buff given before recording started only shows "
        "up when it ends (? = can't tell; record before buffing). Competentia, Benedictum, Presens Acies, Argutus, "
        "Lauda, Reencarnação das Almas, Talismã do Guerreiro and Talismã do Mago are not shown on other players by "
        "the game: "
        "those are only checked on the recorder.",
        "Solo en el clímax, por fase y con quien está vivo; solo se exige lo que alguna clase del grupo da. De "
        "quien grabó, todos los buffs aparecen. De los demás, un buff dado antes de empezar a grabar solo aparece "
        "cuando termina (? = no se puede saber; graba antes de buffear). Competentia, Benedictum, Presens Acies, "
        "Argutus, Lauda, Reencarnação das Almas, Talismã do Guerreiro y Talismã do Mago el juego no los muestra en los demás "
        "jugadores: de esos solo se exige a quien grabó."),
    "Jogadores fora do grupo — %d grave(s), %d de atenção": ("Players outside the party — %d serious, %d warning(s)",
                                                             "Jugadores fuera del grupo — %d grave(s), %d de atención"),
    "Ninguém de fora do grupo bateu neste chefe": ("Nobody outside the party hit this boss",
                                                   "Nadie de fuera del grupo golpeó a este jefe"),
    "Buffs e debuffs de quem está fora do grupo não chegam no replay: aqui só aparecem dano, mortes, a Garra "
    "Sombria e o elemento das skills de elemento fixo.": (
        "Buffs and debuffs of players outside the party don't reach the replay: only damage, deaths, Garra "
        "Sombria and fixed-element skills show up here.",
        "Los buffs y debuffs de quien está fuera del grupo no llegan al replay: aquí solo aparecen daño, muertes, "
        "la Garra Sombria y el elemento de las skills de elemento fijo."),
    "Garra Sombria": ("Garra Sombria", "Garra Sombria"),
    " (sem Executor)": (" (no Executor)", " (sin Executor)"),
    "Mortes (%d)": ("Deaths (%d)", "Muertes (%d)"),
    "Elemento e veneno": ("Element and poison", "Elemento y veneno"),
    # --- Dedo Duro (regras) -----------------------------------------------------------
    "● grave": ("● serious", "● grave"),
    "◐ atenção": ("◐ warning", "◐ atención"),
    "○ info": ("○ info", "○ info"),
    "Neutro": ("Neutral", "Neutro"),
    "Água": ("Water", "Agua"),
    "Terra": ("Earth", "Tierra"),
    "Fogo": ("Fire", "Fuego"),
    "Vento": ("Wind", "Viento"),
    "Sagrado": ("Holy", "Sagrado"),
    "Sombrio": ("Shadow", "Sombra"),
    "Fantasma": ("Ghost", "Fantasma"),
    "Maldito": ("Undead", "Maldito"),
    "dos outros jogadores o jogo não mostra esse buff: só dá para ver em quem gravou": (
        "the game doesn't show this buff on other players: it can only be seen on the recorder",
        "el juego no muestra este buff en los demás jugadores: solo se ve en quien grabó"),
    "recarga %d s": ("cooldown %d s", "recarga %d s"),
    "%d AP": ("%d AP", "%d AP"),
    "precisa do Clímax (%s)": ("needs Clímax (%s)", "necesita el Clímax (%s)"),
    "Pólen (Florescer)": ("Pólen (Florescer)", "Pólen (Florescer)"),
    "MVP ": ("MVP ", "MVP "),
    "boneco": ("dummy", "muñeco"),
    "Todas as fases": ("All phases", "Todas las fases"),
    "Luta inteira": ("Whole fight", "Pelea completa"),
    "Clímax": ("Climax", "Clímax"),
    "Antes do clímax": ("Before the climax", "Antes del clímax"),
    "troca de fase": ("phase change", "cambio de fase"),
    "%s: recarga de %d s, usado em %s, só voltaria em %s": ("%s: %d s cooldown, used at %s, only back at %s",
                                                            "%s: recarga de %d s, usado en %s, solo volvería en %s"),
    " (depois do fim da fase)": (" (after the phase ended)", " (después del final de la fase)"),
    "sai ao morrer e custa AP demais: só conta até a 1ª morte (%s)": (
        "lost on death and costs too much AP: only counts until the 1st death (%s)",
        "se pierde al morir y cuesta demasiado AP: solo cuenta hasta la 1.ª muerte (%s)"),
    "tem que ficar o tempo todo": ("must be up all the time", "tiene que estar todo el tiempo"),
    "%s é de alvo único: quem gravou talvez não precise%s": (
        "%s is single-target: the recorder may not need it%s",
        "%s es de objetivo único: quizás quien grabó no lo necesite%s"),
    " (em quem recebe, tem que ficar o tempo todo)": (" (on whoever gets it, it must be up all the time)",
                                                      " (en quien lo recibe, tiene que estar todo el tiempo)"),
    "%s tem que ficar o tempo todo": ("%s must be up all the time", "%s tiene que estar todo el tiempo"),
    "%s dura 60 s ou menos": ("%s lasts 60 s or less", "%s dura 60 s o menos"),
    "nenhum membro do grupo recebeu em nenhuma fase (os buffs de quem está no grupo aparecem no replay, não só os "
    "de quem gravou)": (
        "no party member got it in any phase (party members' buffs show up in the replay, not only the "
        "recorder's)",
        "ningún miembro del grupo lo recibió en ninguna fase (los buffs de quien está en el grupo aparecen en el "
        "replay, no solo los de quien grabó)"),
    "não apareceu em ninguém do grupo; no começo da gravação não dá para saber (buff dado antes de gravar só "
    "aparece quando acaba)": (
        "it didn't show up on anyone in the party; at the start of the recording it can't be told (a buff given "
        "before recording only shows up when it ends)",
        "no apareció en nadie del grupo; al inicio de la grabación no se puede saber (un buff dado antes de grabar "
        "solo aparece cuando termina)"),
    "Ninguém do grupo recebeu ": ("Nobody in the party got ", "Nadie del grupo recibió "),
    "a classe que dá está no grupo, mas ": ("the class that gives it is in the party, but ",
                                            "la clase que lo da está en el grupo, pero "),
    "Sem %s depois de morrer": ("No %s after dying", "Sin %s después de morir"),
    "Faltou %s": ("Missing %s", "Faltó %s"),
    "quem dá: %s": ("given by: %s", "lo da: %s"),
    " · estava com o buff antes da 1ª morte, mas não recebeu de novo depois de ressuscitar": (
        " · had the buff before the 1st death, but didn't get it again after being resurrected",
        " · tenía el buff antes de la 1.ª muerte, pero no lo recibió de nuevo después de resucitar"),
    "da classe": ("class", "de clase"),
    "%s sumiu": ("%s vanished", "%s desapareció"),
    "estava em %s de outra fase · %s": ("was up %s of another phase · %s", "estuvo %s de otra fase · %s"),
    "%s fora do clímax": ("%s outside the climax", "%s fuera del clímax"),
    "usou na luta, mas ficou ativo em no máximo %s do clímax · %s": (
        "used in the fight, but active for at most %s of the climax · %s",
        "lo usó en la pelea, pero estuvo activo como máximo %s del clímax · %s"),
    "a fase é um monstro novo e chega sem Pólen: não foi aplicado de novo": (
        "the phase is a new monster and arrives without Pólen: it wasn't applied again",
        "la fase es un monstruo nuevo y llega sin Pólen: no se aplicó de nuevo"),
    "a fase é um monstro novo e chega sem Pólen: só foi aplicado em %s (a fase começou em %s)": (
        "the phase is a new monster and arrives without Pólen: it was only applied at %s (the phase started at %s)",
        "la fase es un monstruo nuevo y llega sin Pólen: solo se aplicó en %s (la fase empezó en %s)"),
    "%s estava com Clímax em %s do clímax da fase: dava para usar o Florescer (recarga 6 s)": (
        "%s had Clímax for %s of the phase climax: Florescer could have been used (6 s cooldown)",
        "%s tenía Clímax en %s del clímax de la fase: se podía usar Florescer (recarga 6 s)"),
    "%s morreu em %s e perdeu o Clímax — sem AP para usar de novo depois de ressuscitar": (
        "%s died at %s and lost Clímax — no AP to use it again after being resurrected",
        "%s murió en %s y perdió el Clímax — sin AP para usarlo de nuevo después de resucitar"),
    "Clímax de %s em recarga até %s": ("%s's Clímax on cooldown until %s", "Clímax de %s en recarga hasta %s"),
    "%s sem Clímax nesta fase (o Pólen só tira 100%% da resistência a fogo com Clímax nv 4)": (
        "%s without Clímax in this phase (Pólen only removes 100%% of fire resistance with Clímax lv 4)",
        "%s sin Clímax en esta fase (el Pólen solo quita el 100%% de la resistencia al fuego con Clímax nv 4)"),
    "o chefe usa Dor Máxima: tem que ficar o tempo todo": ("the boss uses Dor Máxima: it must be up all the time",
                                                           "el jefe usa Dor Máxima: tiene que estar todo el tiempo"),
    "tem que ficar o tempo todo; cada fase chega sem Pólen; o Pólen fica se o Magus morre, o Clímax não": (
        "must be up all the time; each phase arrives without Pólen; Pólen stays if the Magus dies, Clímax doesn't",
        "tiene que estar todo el tiempo; cada fase llega sin Pólen; el Pólen se queda si el Magus muere, el Clímax "
        "no"),
    "ninguém com veneno na arma": ("nobody with a poisoned weapon", "nadie con veneno en el arma"),
    "com veneno na arma: ": ("with a poisoned weapon: ", "con veneno en el arma: "),
    "Garra Sombria nunca apareceu no chefe": ("Garra Sombria never showed up on the boss",
                                              "Garra Sombria nunca apareció en el jefe"),
    "o chefe usa Dor Máxima: %d golpes refletidos (%s de dano)": (
        "the boss uses Dor Máxima: %d hits reflected (%s damage)",
        "el jefe usa Dor Máxima: %d golpes reflejados (%s de daño)"),
    "Potencializar Veneno nunca apareceu no chefe": ("Potencializar Veneno never showed up on the boss",
                                                     "Potencializar Veneno nunca apareció en el jefe"),
    "bateram com veneno na arma: %s": ("hit with a poisoned weapon: %s", "golpearon con veneno en el arma: %s"),
    "%s nunca apareceu no chefe": ("%s never showed up on the boss", "%s nunca apareció en el jefe"),
    "pode ser imunidade do chefe ou a skill não foi usada": ("the boss may be immune or the skill wasn't used",
                                                             "puede ser inmunidad del jefe o no se usó la skill"),
    "o chefe usa Dor Máxima e a Garra Sombria ficou só %s do clímax · %s": (
        "the boss uses Dor Máxima and Garra Sombria was up only %s of the climax · %s",
        "el jefe usa Dor Máxima y la Garra Sombria estuvo solo %s del clímax · %s"),
    " · no maior buraco (%s, %s): %s": (" · in the biggest gap (%s, %s): %s", " · en el hueco más grande (%s, %s): %s"),
    "no chefe só %s do clímax · quem aplica: %s": ("on the boss only %s of the climax · applied by: %s",
                                                   "en el jefe solo %s del clímax · lo aplica: %s"),
    "faltou": ("missing", "faltó"),
    "durou pouco": ("too short", "duró poco"),
    "%s %s": ("%s %s", "%s %s"),
    "Dor Máxima refletiu sem Garra Sombria": ("Dor Máxima reflected without Garra Sombria",
                                              "Dor Máxima reflejó sin Garra Sombria"),
    "%d golpes refletidos (%s de dano) com a Garra Sombria desligada": (
        "%d hits reflected (%s damage) with Garra Sombria off",
        "%d golpes reflejados (%s de daño) con la Garra Sombria apagada"),
    "em recarga (%d s)": ("on cooldown (%d s)", "en recarga (%d s)"),
    ", depois disponível por %s": (", then available for %s", ", luego disponible por %s"),
    "disponível (usou em %s)": ("available (used at %s)", "disponible (la usó en %s)"),
    "disponível? (nenhum uso visto desde o começo da gravação)": (
        "available? (no use seen since the recording started)",
        "¿disponible? (ningún uso visto desde el inicio de la grabación)"),
    "disponível (ainda não tinha usado na luta)": ("available (not used yet in the fight)",
                                                   "disponible (todavía no la había usado en la pelea)"),
    "disponível": ("available", "disponible"),
    " e ": (" and ", " y "),
    "de %s %s": ("%s's %s", "de %s %s"),
    "estava disponível": ("was available", "estaba disponible"),
    "estavam disponíveis": ("were available", "estaban disponibles"),
    "estava morto": ("was dead", "estaba muerto"),
    "estavam mortos": ("were dead", "estaban muertos"),
    "de %s %s %s": ("%s's %s %s", "de %s %s %s"),
    "estava": ("was", "estaba"),
    "estavam": ("were", "estaban"),
    "Garra Sombria ": ("Garra Sombria ", "Garra Sombria "),
    "de ": ("of ", "de "),
    "com Dor Máxima no chefe": ("with Dor Máxima on the boss", "con Dor Máxima en el jefe"),
    "no clímax": ("in the climax", "en el clímax"),
    "Garra Sombria pronta e sem usar": ("Garra Sombria ready and unused", "Garra Sombria lista y sin usar"),
    "ficou %s disponível enquanto o chefe estava sem Garra (%s); usou %d× na luta": (
        "was available for %s while the boss had no Garra (%s); used it %d× in the fight",
        "estuvo %s disponible mientras el jefe no tenía Garra (%s); la usó %d× en la pelea"),
    "não voltou": ("didn't come back", "no volvió"),
    "voltou (sem aviso de ressurreição)": ("came back (no resurrection packet)", "volvió (sin aviso de resurrección)"),
    "na hora": ("instantly", "al instante"),
    "ressuscitado": ("resurrected", "resucitado"),
    " · provável wipe": (" · likely wipe", " · probable wipe"),
    "Morreu e não voltou": ("Died and didn't come back", "Murió y no volvió"),
    "morreu em %s e ficou %s morto até o fim da luta": ("died at %s and stayed dead %s until the fight ended",
                                                        "murió en %s y estuvo %s muerto hasta el final de la pelea"),
    "Demorou para ressuscitar": ("Slow to be resurrected", "Tardó en resucitar"),
    " (%d×)": (" (%d×)", " (%d×)"),
    "ficou ": ("was ", "estuvo "),
    "%s%s morto em %s": ("%s%s dead at %s", "%s%s muerto en %s"),
    "Perdeu buffs ao morrer": ("Lost buffs on death", "Perdió buffs al morir"),
    "não voltaram em %d s: %s": ("not back within %d s: %s", "no volvieron en %d s: %s"),
    "arma de %s no Florescer": ("%s weapon during Florescer", "arma de %s durante Florescer"),
    "Sem fogo no Florescer": ("No fire during Florescer", "Sin fuego durante Florescer"),
    "%s do dano no Florescer saiu com arma de %s; o chefe estava sem resistência a fogo": (
        "%s of the damage during Florescer came from a %s weapon; the boss had no fire resistance",
        "%s del daño durante Florescer salió con arma de %s; el jefe no tenía resistencia al fuego"),
    "sem fogo visível na arma": ("no visible fire on the weapon", "sin fuego visible en el arma"),
    "Sem fogo no Florescer?": ("No fire during Florescer?", "¿Sin fuego durante Florescer?"),
    "nenhum conversor ou encantamento de fogo durante o Florescer (%s do dano dele ali usava o elemento da arma). "
    "Se a arma já é de fogo, ignore": (
        "no fire converter or endow during Florescer (%s of their damage there used the weapon element). "
        "If the weapon is already fire, ignore this",
        "ningún conversor o encantamiento de fuego durante Florescer (%s de su daño ahí usaba el elemento del "
        "arma). Si el arma ya es de fuego, ignóralo"),
    "fogo em %s do dano no Florescer": ("fire on %s of the damage during Florescer",
                                        "fuego en %s del daño durante Florescer"),
    "elemento da arma não visível em %s": ("weapon element not visible for %s", "elemento del arma no visible en %s"),
    "%s com skill de elemento fixo": ("%s with fixed-element skills", "%s con skills de elemento fijo"),
    "desvantagem: %s": ("disadvantage: %s", "desventaja: %s"),
    "Atacou com desvantagem elemental": ("Attacked at an elemental disadvantage", "Atacó con desventaja elemental"),
    "%s do dano com %s contra %s %d (%d%% do dano)": ("%s of the damage with %s against %s %d (%d%% damage)",
                                                      "%s del daño con %s contra %s %d (%d%% del daño)"),
    "arma com veneno, chefe sem Potencializar Veneno": ("poisoned weapon, boss without Potencializar Veneno",
                                                        "arma con veneno, jefe sin Potencializar Veneno"),
    "Veneno sem Potencializar Veneno": ("Poison without Potencializar Veneno", "Veneno sin Potencializar Veneno"),
    "arma com veneno em %s do clímax, mas o chefe teve Potencializar Veneno só %s · quem aplica: %s": (
        "poisoned weapon for %s of the climax, but the boss had Potencializar Veneno only %s · applied by: %s",
        "arma con veneno en %s del clímax, pero el jefe tuvo Potencializar Veneno solo %s · lo aplica: %s"),
    "chefe com Potencializar Veneno, arma sem veneno": ("boss with Potencializar Veneno, weapon without poison",
                                                        "jefe con Potencializar Veneno, arma sin veneno"),
    "Arma sem veneno": ("Weapon without poison", "Arma sin veneno"),
    "o chefe estava com Potencializar Veneno em %s do clímax e a arma com veneno só %s": (
        "the boss had Potencializar Veneno for %s of the climax and the weapon was poisoned only %s",
        "el jefe tuvo Potencializar Veneno en %s del clímax y el arma con veneno solo %s"),
    "os dois juntos em %s do clímax": ("both together for %s of the climax", "los dos juntos en %s del clímax"),
    "Florescer fraco": ("Weak Florescer", "Florescer débil"),
    "o chefe perdeu só %d%% de resistência a fogo (com Clímax nv 4 seriam 100%%)": (
        "the boss lost only %d%% fire resistance (with Clímax lv 4 it would be 100%%)",
        "el jefe perdió solo %d%% de resistencia al fuego (con Clímax nv 4 sería 100%%)"),
    "proteção": ("defense", "protección"),
    "grupo": ("party", "grupo"),
    "físico": ("physical", "físico"),
    "mágico": ("magic", "mágico"),
    "suporte": ("support", "soporte"),
    "o chefe morreu: HP = dano total": ("the boss died: HP = total damage", "el jefe murió: HP = daño total"),
    "estimado: o chefe não morreu, conta o dano feito até agora": (
        "estimated: the boss didn't die, counting the damage done so far",
        "estimado: el jefe no murió, cuenta el daño hecho hasta ahora"),
    "Clímax a partir de %s, depois dos primeiros %d%% do HP (%s)": (
        "Climax from %s, after the first %d%% of HP (%s)", "Clímax desde %s, después del primer %d%% del HP (%s)"),
    "clímax a partir de %s, depois dos primeiros %d%% do HP (%s)": (
        "climax from %s, after the first %d%% of HP (%s)", "clímax desde %s, después del primer %d%% del HP (%s)"),
    "Dedo Duro — %s · %s–%s%s": ("Snitch — %s · %s–%s%s", "Soplón — %s · %s–%s%s"),
    " · morto": (" · killed", " · muerto"),
    "Grupo:": ("Party:", "Grupo:"),
    "Grupo: nada para apontar.": ("Party: nothing to point out.", "Grupo: nada que señalar."),
    "Fora do grupo:": ("Outside the party:", "Fuera del grupo:"),
    # 1.1: Dedo Duro (Garra Sombria antes de bater, Elo Celestial)
    "Atacou antes da Garra Sombria": ("Attacked before Garra Sombria", "Atacó antes de la Garra Sombria"),
    "dano no chefe antes da Garra Sombria (limite: %s do HP, %s)": (
        "damage on the boss before Garra Sombria (limit: %s of HP, %s)",
        "daño al jefe antes de la Garra Sombria (límite: %s del HP, %s)"),
    "a Garra só chegou em %s, %s depois do começo da fase": (
        "Garra Sombria only landed at %s, %s after the phase started",
        "la Garra Sombria solo llegó en %s, %s después del inicio de la fase"),
    "Dor Máxima no chefe desde %s: esse dano volta para o grupo": (
        "Dor Máxima on the boss since %s: that damage comes back to the party",
        "Dor Máxima en el jefe desde %s: ese daño vuelve al grupo"),
    "maior golpe de %s: %s %s em %s": ("%s's biggest hit: %s %s at %s", "golpe más fuerte de %s: %s %s en %s"),
    "sai ao morrer e custa 120 AP: só conta até a 1ª morte (%s)": (
        "lost on death and costs 120 AP: only counts until the 1st death (%s)",
        "se pierde al morir y cuesta 120 AP: solo cuenta hasta la 1.ª muerte (%s)"),
    "buff do próprio Mestre Celestial: tem que ficar o tempo todo até a 1ª morte (dura até 15 min; depois de "
    "morrer não tem AP para usar de novo)": (
        "the Mestre Celestial's own buff: must be up all the time until the 1st death (lasts up to 15 min; after "
        "dying there's no AP to use it again)",
        "buff del propio Mestre Celestial: tiene que estar todo el tiempo hasta la 1.ª muerte (dura hasta 15 min; "
        "después de morir no hay AP para usarlo de nuevo)"),
    "buff do próprio Mestre Celestial: dura até 15 min, sai ao morrer e custa 120 AP": (
        "the Mestre Celestial's own buff: lasts up to 15 min, lost on death, costs 120 AP",
        "buff del propio Mestre Celestial: dura hasta 15 min, se pierde al morir y cuesta 120 AP"),
    # 1.1: DPS ativo
    "Seu DPS ativo": ("Your active DPS", "Tu DPS activo"),
    "DPS ativo": ("Active DPS", "DPS activo"),
    "só o tempo batendo: %s": ("only the time attacking: %s", "solo el tiempo atacando: %s"),
    "DPS": ("DPS", "DPS"),
    "Em combate (dano ÷ tempo da luta)": ("In combat (damage ÷ fight time)", "En combate (daño ÷ tiempo de la pelea)"),
    "Ativo (dano ÷ tempo em que cada um estava batendo)": (
        "Active (damage ÷ time each player was attacking)", "Activo (daño ÷ tiempo en que cada uno estaba atacando)"),
    "Ativo: pausas de mais de 5 s sem bater não contam (morto, esperando, correndo)": (
        "Active: pauses of more than 5 s without attacking don't count (dead, waiting, running)",
        "Activo: las pausas de más de 5 s sin atacar no cuentan (muerto, esperando, corriendo)"),
    "batendo %s": ("attacking %s", "atacando %s"),
    # 1.1: Linha do tempo
    "morreu": ("died", "murió"),
    "ressuscitou": ("resurrected", "resucitó"),
    "Dano refletido": ("Reflected damage", "Daño reflejado"),
    "Golpes fortes (≥ 0,5% do HP)": ("Strong hits (≥ 0.5% of HP)", "Golpes fuertes (≥ 0,5% del HP)"),
    "Usos da %s": ("%s uses", "Usos de %s"),
    "usou %s": ("used %s", "usó %s"),
    "dobrou %s de %s: %s (a Lex rendeu %s)": ("doubled %s from %s: %s (the Lex added %s)",
                                             "duplicó %s de %s: %s (la Lex aportó %s)"),
    "%s no chefe (sem o uso à vista)": ("%s on the boss (cast not seen)", "%s en el jefe (sin el uso a la vista)"),
    "não dobrou nada: outra Lex foi posta antes do próximo golpe": (
        "doubled nothing: another Lex was cast before the next hit",
        "no duplicó nada: otra Lex fue puesta antes del siguiente golpe"),
    "gasta sem golpe à vista (fora da tela)": ("used up with no hit in view (off screen)",
                                               "gastada sin golpe a la vista (fuera de la pantalla)"),
    "não foi gasta": ("never used up", "no fue gastada"),
    "Dor Máxima devolveu %s": ("Dor Máxima returned %s", "Dor Máxima devolvió %s"),
    "%d jogadores atingidos, maior: %s": ("%d players hit, biggest: %s", "%d jugadores alcanzados, mayor: %s"),
    "%s começou": ("%s started", "%s empezó"),
    "durou %s": ("lasted %s", "duró %s"),
    "já estava no chão quando a gravação começou": ("was already on the ground when the recording started",
                                                    "ya estaba en el suelo cuando empezó la grabación"),
    "sem média": ("no average", "sin promedio"),
    "média de 1 s": ("1 s average", "promedio de 1 s"),
    "média de 3 s": ("3 s average", "promedio de 3 s"),
    "média de 5 s": ("5 s average", "promedio de 5 s"),
    "HP do chefe (estimado)": ("Boss HP (estimated)", "HP del jefe (estimado)"),
    "Dano recebido pelo grupo": ("Damage taken by the party", "Daño recibido por el grupo"),
    "Eventos (só os das marcações ligadas)": ("Events (only from the markers turned on)",
                                              "Eventos (solo los de las marcas activadas)"),
    "Curvas": ("Curves", "Curvas"),
    "DPS de cada jogador": ("Each player's DPS", "DPS de cada jugador"),
    "Marcações de fase": ("Phase markers", "Marcas de fase"),
    "Fases e clímax": ("Phases and climax", "Fases y clímax"),
    " (fora do grupo)": (" (outside the party)", " (fuera del grupo)"),
    "No chefe": ("On the boss", "En el jefe"),
    "Eventos": ("Events", "Eventos"),
    "Escolha uma luta contra chefe.": ("Pick a boss fight.", "Elige una pelea contra un jefe."),
    "Luta:": ("Fight:", "Pelea:"),
    "Arraste no gráfico ou gire a roda do mouse para aproximar; duplo clique volta. Passe o mouse para ver o que "
    "acontecia em cada instante.": (
        "Drag on the chart or turn the mouse wheel to zoom in; double-click goes back. Hover to see what was "
        "happening at each moment.",
        "Arrastra en el gráfico o gira la rueda del ratón para acercar; doble clic vuelve. Pasa el ratón para ver qué "
        "pasaba en cada momento."),
    "Ver a luta toda": ("See the whole fight", "Ver toda la pelea"),
    # 1.1: HP do chefe pela dificuldade
    "Selado": ("Sealed", "Sellado"),
    "Nível 1": ("Level 1", "Nivel 1"),
    "Nível 2": ("Level 2", "Nivel 2"),
    "Nível 3": ("Level 3", "Nivel 3"),
    "Nível 4": ("Level 4", "Nivel 4"),
    "Nível 5": ("Level 5", "Nivel 5"),
    "Dificuldade:": ("Difficulty:", "Dificultad:"),
    "deduzir pelo dano": ("infer from damage", "deducir por el daño"),
    "escolhido": ("picked", "elegido"),
    "deduzido: morreu com %s de dano em %s de luta": ("inferred: died after %s damage in %s of fighting",
                                                      "deducido: murió con %s de daño en %s de pelea"),
    "deduzido: %s, %s de dano visto em %s de luta (o nível mais comum)": (
        "inferred: %s, %s damage seen in %s of fighting (the most common level)",
        "deducido: %s, %s de daño visto en %s de pelea (el nivel más común)"),
    "deduzido: %s, %s de dano visto em %s de luta (no mínimo este nível)": (
        "inferred: %s, %s damage seen in %s of fighting (at least this level)",
        "deducido: %s, %s de daño visto en %s de pelea (como mínimo este nivel)"),
    "não morreu": ("didn't die", "no murió"),
    "a gravação começou com a luta em andamento": ("the recording started with the fight underway",
                                                   "la grabación empezó con la pelea en curso"),
    "no mínimo o dano visto (a gravação começou com a luta em andamento)": (
        "at least the damage seen (the recording started with the fight underway)",
        "como mínimo el daño visto (la grabación empezó con la pelea en curso)"),
    "Alívio (redução de dano)": ("Relieve (damage reduction)", "Alivio (reducción de daño)"),
    "informado pelo servidor": ("sent by the server", "informado por el servidor"),
    "dano até morrer": ("damage until death", "daño hasta morir"),
    "da base de dados": ("from the database", "de la base de datos"),
    "da base de dados (confere com o golpe que matou)": ("from the database (matches the killing blow)",
                                                         "de la base de datos (coincide con el golpe que lo mató)"),
    "anunciada pela arena (Barreira de Aura de %d estrelas)": ("announced by the arena (Aura Barrier, %d stars)",
                                                               "anunciada por la arena (Barrera de Aura de %d "
                                                               "estrellas)"),
    "no mínimo o dano visto": ("at least the damage seen", "como mínimo el daño visto"),
    "HP %s, %s — %s": ("HP %s, %s — %s", "HP %s, %s — %s"),
    "HP do chefe (%s)": ("Boss HP (%s)", "HP del jefe (%s)"),
    "%s depois do começo da %s (%s de luta)": ("%s after %s started (%s into the fight)",
                                               "%s después del inicio de la %s (%s de pelea)"),
    "%s depois do começo da %s": ("%s after %s started", "%s después del inicio de la %s"),
    "%s antes do começo da luta": ("%s before the fight started", "%s antes del inicio de la pelea"),
    "%s de luta": ("%s into the fight", "%s de pelea"),
    "Desde o começo": ("Since start", "Desde el inicio"),
    # zona de risco (fase 3 do Betelgeuse)
    "em cima do Betel": ("on top of Betel", "encima de Betel"),
    "Ficou na zona de risco das armadilhas": ("Stood in the trap danger zone", "Se quedó en la zona de riesgo de las trampas"),
    "de 1 s antes a 16 s depois de o Betel aparecer; segura é a coluna 2 ← abaixo do Betel (2 ← 1 ↓ a 2 ← 6 ↓), "
    "1 → 1 ↓ de 7,5 a 14,5 s ou fora do alcance das armadilhas (canto esquerdo da arena)": (
        "from 1 s before to 16 s after Betel appears; safe is the column 2 ← below Betel (2 ← 1 ↓ to 2 ← 6 ↓), "
        "1 → 1 ↓ from 7.5 to 14.5 s, or out of the traps' reach (left corner of the arena)",
        "de 1 s antes a 16 s después de que aparece Betel; seguro es la columna 2 ← debajo de Betel (2 ← 1 ↓ a "
        "2 ← 6 ↓), 1 → 1 ↓ de 7,5 a 14,5 s o fuera del alcance de las trampas (esquina izquierda de la arena)"),
    "%s %s (%d golpe(s))": ("%s %s (%d hit(s))", "%s %s (%d golpe(s))"),
    "Zona de risco": ("Danger zone", "Zona de riesgo"),
    "Zona de risco (sem fase 3)": ("Danger zone (no phase 3)", "Zona de riesgo (sin fase 3)"),
    "Só na fase 3 do Betelgeuse, de 1 s antes a 16 s depois de ele aparecer. Zona segura: a coluna 2 ← abaixo do "
    "Betel (de 2 ← 1 ↓ a 2 ← 6 ↓), 1 → 1 ↓ de 7,5 a 14,5 s e tudo fora do alcance das armadilhas (o canto esquerdo "
    "da arena). Atenção para quem passou 40% do tempo ou mais (e 2 s ou mais) fora dela.": (
        "Only in Betelgeuse's phase 3, from 1 s before to 16 s after it appears. Safe zone: the column 2 ← below "
        "Betel (2 ← 1 ↓ to 2 ← 6 ↓), 1 → 1 ↓ from 7.5 to 14.5 s, and anything out of the traps' reach (the left "
        "corner of the arena). Warning for whoever spent 40% of the time or more (and 2 s or more) outside it.",
        "Solo en la fase 3 de Betelgeuse, de 1 s antes a 16 s después de que aparece. Zona segura: la columna 2 ← "
        "debajo de Betel (de 2 ← 1 ↓ a 2 ← 6 ↓), 1 → 1 ↓ de 7,5 a 14,5 s y todo lo que está fuera del alcance de "
        "las trampas (la esquina izquierda de la arena). Atención para quien pasó 40% del tiempo o más (y 2 s o "
        "más) fuera de ella."),
    "Tempo olhado": ("Time checked", "Tiempo revisado"),
    "Na zona de risco": ("In the danger zone", "En la zona de riesgo"),
    "% em risco": ("% at risk", "% en riesgo"),
    "Golpes de armadilha": ("Trap hits", "Golpes de trampa"),
    "Golpes na zona de risco": ("Hits in the danger zone", "Golpes en la zona de riesgo"),
    "Onde mais ficou": ("Where they stood most", "Dónde estuvo más"),
    # assincronia entre os DPS
    "Golpes fortes fora da rajada dos outros DPS": ("Strong hits outside the other DPS's burst",
                                                    "Golpes fuertes fuera de la ráfaga de los otros DPS"),
    "golpe de %s ou mais (%s do HP) mais de %s longe de qualquer golpe forte dos outros DPS vivos": (
        "hit of %s or more (%s of HP) more than %s away from any strong hit by the other living DPS",
        "golpe de %s o más (%s del HP) a más de %s de cualquier golpe fuerte de los otros DPS vivos"),
    "%s %d×": ("%s %d×", "%s %d×"),
    "%s: %s": ("%s: %s", "%s: %s"),
    "%s (sozinho)": ("%s (alone)", "%s (solo)"),
    "%s (%s do mais perto)": ("%s (%s from the nearest)", "%s (%s del más cercano)"),
    # Cinzas Vulcânicas
    "%s (de %s)": ("%s (%s's)", "%s (de %s)"),
    "fogo dá 150%% do dano no chefe com as cinzas · %d uso(s)": (
        "fire deals 150%% damage to the boss in the ash · %d use(s)",
        "el fuego hace 150%% de daño al jefe con las cenizas · %d uso(s)"),
    "o status nunca apareceu no chefe em %d uso(s): chefe imune": (
        "the status never showed on the boss in %d use(s): boss is immune",
        "el estado nunca apareció en el jefe en %d uso(s): jefe inmune"),
    "Cinzas Vulcânicas não pegaram no chefe": ("Volcanic Ash didn't stick to the boss",
                                               "Cenizas Volcánicas no afectaron al jefe"),
    "a nuvem foi usada %d vez(es), mas o status das cinzas nunca apareceu no chefe (Garra Sombria, Pólen e Vício "
    "Mágico aparecem); chefes costumam ser imunes: o turno do homúnculo pode ir para outra skill": (
        "the cloud was used %d time(s), but the ash status never showed on the boss (Dark Claw, Pollen and Magic "
        "Poison do); bosses are usually immune: the homunculus's turn can go to another skill",
        "la nube se usó %d vez(es), pero el estado de cenizas nunca apareció en el jefe (Garra Sombría, Polen y "
        "Vicio Mágico sí aparecen); los jefes suelen ser inmunes: el turno del homúnculo puede ir a otra habilidad"),
    # linha do tempo: eventos individuais e filtros
    "ataque básico": ("basic attack", "ataque básico"),
    "Golpes dos jogadores": ("Players' hits", "Golpes de los jugadores"),
    "Skills dos jogadores": ("Players' skills", "Habilidades de los jugadores"),
    "Golpes dos monstros": ("Monsters' hits", "Golpes de los monstruos"),
    "Skills dos monstros": ("Monsters' skills", "Habilidades de los monstruos"),
    "errou %s": ("missed %s", "falló a %s"),
    "conjurou %s (%s)": ("cast %s (%s)", "conjuró %s (%s)"),
    "%s em %s": ("%s on %s", "%s a %s"),
    " (crítico)": (" (critical)", " (crítico)"),
    " em %s": (" on %s", " a %s"),
    "em %s": ("on %s", "a %s"),
    "Só na lista de eventos": ("Event list only", "Solo en la lista de eventos"),
    "Quem:": ("Who:", "Quién:"),
    "Chefe e monstros": ("Boss and monsters", "Jefe y monstruos"),
    "Só o trecho visível do gráfico": ("Only the visible part of the chart", "Solo el tramo visible del gráfico"),
    "Eventos — %d no trecho visível": ("Events — %d in the visible part", "Eventos — %d en el tramo visible"),
    "Eventos — %d": ("Events — %d", "Eventos — %d"),
    "golpe forte": ("strong hit", "golpe fuerte"),
    # dano por fase
    "Dano por fase": ("Damage per phase", "Daño por fase"),
    "Dano por fase — %s": ("Damage per phase — %s", "Daño por fase — %s"),
    "nenhuma luta contra chefe no recorte": ("no boss fight in the range", "ninguna pelea contra jefe en el recorte"),
    "clique em outra luta na lista acima para ver a dela": ("click another fight in the list above to see its own",
                                                            "haz clic en otra pelea de la lista de arriba para ver la suya"),
    "%s: %s em %s (%s/s), %d jogador(es)": ("%s: %s in %s (%s/s), %d player(s)", "%s: %s en %s (%s/s), %d jugador(es)"),
    "% da luta": ("% of fight", "% de la pelea"),
    "Por fase (lutas contra chefe no recorte)": ("Per phase (boss fights in the selection)",
                                                 "Por fase (peleas contra jefes en la selección)"),
    "Por fase: nenhuma luta contra chefe no recorte": ("Per phase: no boss fight in the selection",
                                                       "Por fase: ninguna pelea contra jefe en la selección"),
    "Luta": ("Fight", "Pelea"),
    "Dano do grupo": ("Group damage", "Daño del grupo"),
    "DPS do grupo": ("Group DPS", "DPS del grupo"),
    "Dano do jogador": ("Player damage", "Daño del jugador"),
    "% do jogador": ("Player %", "% del jugador"),
    "DPS do jogador": ("Player DPS", "DPS del jugador"),
    "Total": ("Total", "Total"),
    # /where no widget
    "Onde quem grava está (mapa e coordenadas). Clique para copiar o /navi": (
        "Where the recorder is (map and coordinates). Click to copy the /navi",
        "Dónde está quien graba (mapa y coordenadas). Haz clic para copiar el /navi"),
    "Copiado: %s": ("Copied: %s", "Copiado: %s"),
    # salvar qualquer luta como teste
    "Salvar luta como teste…": ("Save fight as test…", "Guardar pelea como prueba…"),
    "Salvar luta como teste": ("Save fight as test", "Guardar pelea como prueba"),
    "Gravado por %s · o equipamento salvo é o dessa pessoa": ("Recorded by %s · the saved equipment is theirs",
                                                            "Grabado por %s · el equipo guardado es el de esa persona"),
    "Rótulo:": ("Label:", "Etiqueta:"),
    "ex.: com Coroa +12, sem Impositio": ("e.g. with +12 Crown, no Impositio", "ej.: con Corona +12, sin Impositio"),
    "Cancelar": ("Cancel", "Cancelar"),
    "Salvar": ("Save", "Guardar"),
    "%d teste(s). Os encontros contra bonecos de treino são salvos sozinhos; qualquer outra luta (inclusive de replays "
    "de outras pessoas) dá para salvar no botão. Ctrl + clique escolhe dois para comparar.": (
        "%d test(s). Fights against training dummies are saved on their own; any other fight (including from other "
        "people's replays) can be saved with the button. Ctrl + click picks two to compare.",
        "%d prueba(s). Las peleas contra muñecos de entrenamiento se guardan solas; cualquier otra pelea (incluso de "
        "replays de otras personas) se puede guardar con el botón. Ctrl + clic elige dos para comparar."),
    # drops
    "Drops": ("Drops", "Drops"),
    "Itens que caíram": ("Items dropped", "Objetos que cayeron"),
    "Pegos por você": ("Picked by you", "Recogidos por ti"),
    "Pegos por outros": ("Picked by others", "Recogidos por otros"),
    "Prêmios de MVP": ("MVP rewards", "Premios de MVP"),
    "Itens diferentes": ("Different items", "Objetos distintos"),
    "Itens que caíram de monstros no recorte. \"Pego por\" vem da ação de pegar do jogo; quando ela não aparece, "
    "vale o item que entrou na bolsa de quem grava logo depois de sumir do chão. A experiência ganha não fica gravada "
    "no replay (só o total no começo da gravação), então não dá para mostrar XP.": (
        "Items monsters dropped in the selection. \"Picked by\" comes from the game's pick-up action; when it isn't "
        "there, an item that entered the recorder's bag right after leaving the ground counts. Experience gained isn't "
        "saved in the replay (only the total when recording starts), so XP can't be shown.",
        "Objetos que soltaron los monstruos en la selección. \"Recogido por\" viene de la acción de recoger del juego; "
        "cuando no aparece, cuenta el objeto que entró en la bolsa de quien graba justo después de salir del suelo. La "
        "experiencia ganada no queda grabada en el replay (solo el total al comenzar la grabación), así que no se "
        "puede mostrar la XP."),
    "Por item": ("By item", "Por objeto"),
    "Item": ("Item", "Objeto"),
    "Caíram": ("Dropped", "Cayeron"),
    "Você pegou": ("You picked", "Recogiste"),
    "MVP": ("MVP", "MVP"),
    "Cada drop": ("Each drop", "Cada drop"),
    "Qtd.": ("Qty.", "Cant."),
    "Monstro": ("Monster", "Monstruo"),
    "Onde": ("Where", "Dónde"),
    "Destino": ("Outcome", "Destino"),
    "pego por você": ("picked by you", "recogido por ti"),
    "pego por %s": ("picked by %s", "recogido por %s"),
    "sumiu %s depois": ("gone %s later", "desapareció %s después"),
    "ainda no chão": ("still on the ground", "todavía en el suelo"),
    "prêmio de MVP": ("MVP reward", "premio de MVP"),
    "na sua bolsa": ("in your bag", "en tu bolsa"),
    "Itens que caíram e quantos você pegou": ("Items dropped and how many you picked",
                                             "Objetos que cayeron y cuántos recogiste"),
    "você pegou %d": ("you picked %d", "recogiste %d"),
    "ninguém pegou ainda": ("nobody picked yet", "nadie lo recogió aún"),
    "Nenhum drop neste recorte.": ("No drops in this selection.", "Ningún drop en esta selección."),
    "Os itens que caírem de monstros aparecem aqui.": ("Items dropped by monsters show up here.",
                                                       "Los objetos que suelten los monstruos aparecen aquí."),
    # buffs e debuffs: quanto cada efeito rendeu
    "Buffs e Debuffs": ("Buffs and Debuffs", "Buffs y Debuffs"),
    "Rendeu = quanto o dano cairia sem o efeito, pela fórmula de cada um (rAthena e textos do jogo), golpe a golpe e "
    "só onde ele vale (fogo, físico, corpo a corpo...). É estimativa. Os talismãs e a Reencarnação do Asceta das Almas, "
    "Competentia, Religio, Benedictum e o Anel dos Nibelungos usam os atributos e os equipamentos de quem gravou, então "
    "só contam nos golpes dele. Presens Acies, Argutus, Bênção e Agilidade aparecem só com o tempo ativo.": (
        "Gain = how much damage would drop without the effect, by each one's formula (rAthena and the game's texts), "
        "hit by hit and only where it applies (fire, physical, melee...). It's an estimate. The Asceta's "
        "talismans and Reencarnação das Almas, Competentia, Religio, Benedictum and the Ring of Nibelungen use the "
        "recorder's own stats and gear, so they only count on the recorder's hits. Presens Acies, Argutus, Blessing and "
        "Agility only show their active time.",
        "Rindió = cuánto bajaría el daño sin el efecto, según la fórmula de cada uno (rAthena y textos del juego), "
        "golpe a golpe y solo donde aplica (fuego, físico, cuerpo a cuerpo...). Es una estimación. Los talismanes y la "
        "Reencarnação das Almas del Asceta, Competentia, Religio, Benedictum y el Anillo de los Nibelungos "
        "usan los atributos y el equipo de quien grabó, así que solo cuentan en sus golpes. Presens Acies, Argutus, "
        "Bendición y Agilidad solo muestran el tiempo activo."),
    "Rendeu": ("Gain", "Rindió"),
    "Ativo": ("Active", "Activo"),
    "Como conta": ("How it counts", "Cómo cuenta"),
    "Debuffs no chefe — escolha uma luta contra chefe": ("Debuffs on the boss — pick a boss fight",
                                                         "Debuffs en el jefe — elige una pelea contra jefe"),
    "Debuffs no chefe — %s de dano olhado": ("Debuffs on the boss — %s of damage checked",
                                             "Debuffs en el jefe — %s de daño revisado"),
    "Buffs de %s — %% do tempo em combate, vivo (%s)": ("%s's buffs — %% of time in combat, alive (%s)",
                                                       "Buffs de %s — %% del tiempo en combate, vivo (%s)"),
    "Nenhum efeito com dano estimado nesta luta (ou nenhuma luta contra chefe no recorte).": (
        "No effect with estimated damage in this fight (or no boss fight in the selection).",
        "Ningún efecto con daño estimado en esta pelea (o ninguna pelea contra jefe en la selección)."),
    "%s do dano · %s · ativo %s": ("%s of damage · %s · active %s", "%s del daño · %s · activo %s"),
    "sem estimativa de dano": ("no damage estimate", "sin estimación de daño"),
    "+50% em todo o dano (todas as propriedades)": ("+50% to all damage (every element)",
                                                   "+50% a todo el daño (todas las propiedades)"),
    "+100% no dano de fogo (resistência a fogo −100%)": ("+100% fire damage (fire resistance −100%)",
                                                        "+100% al daño de fuego (resistencia a fuego −100%)"),
    "+100% no dano de terra": ("+100% earth damage", "+100% al daño de tierra"),
    "+50% no dano de fogo (iRO Wiki); chefes costumam ser imunes": (
        "+50% fire damage (iRO Wiki); bosses are usually immune",
        "+50% al daño de fuego (iRO Wiki); los jefes suelen ser inmunes"),
    "+30% por nível no dano físico corpo a corpo (metade em chefe)": (
        "+30% per level to physical melee damage (half on bosses)",
        "+30% por nivel al daño físico cuerpo a cuerpo (la mitad en jefes)"),
    "+50% no dano físico": ("+50% physical damage", "+50% al daño físico"),
    "+5% no dano físico de longe em chefe (+10% nos outros)": (
        "+5% ranged physical damage on bosses (+10% on others)",
        "+5% al daño físico a distancia en jefes (+10% en los demás)"),
    "+5% por nível no dano físico": ("+5% per level to physical damage", "+5% por nivel al daño físico"),
    "dobra o 1º golpe depois de aplicada": ("doubles the 1st hit after it's applied",
                                            "duplica el 1er golpe después de aplicarla"),
    "usada, mas o status nunca apareceu no chefe: imune": ("used, but the status never showed on the boss: immune",
                                                           "usada, pero el estado nunca apareció en el jefe: inmune"),
    # aba Equipamento: lista do que quem gravou vestia e o visual montado com os sprites do jogo
    "Momento:": ("Moment:", "Momento:"),
    "Início da gravação": ("Start of the recording", "Inicio de la grabación"),
    "%s · trocou %s": ("%s · changed %s", "%s · cambió %s"),
    "Equipamento de %s": ("%s's equipment", "Equipo de %s"),
    "quem gravou": ("the recorder", "quien grabó"),
    "Equipamento — o replay não trouxe a lista de itens de quem gravou": (
        "Equipment — the replay didn't include the recorder's item list",
        "Equipo — el replay no trajo la lista de ítems de quien grabó"),
    "Cabeça:": ("Head:", "Cabeza:"),
    "Parado": ("Standing", "Quieto"),
    "Andando": ("Walking", "Caminando"),
    "Andando (rápido)": ("Walking (fast)", "Caminando (rápido)"),
    "Sentado": ("Sitting", "Sentado"),
    "Em guarda": ("Ready", "En guardia"),
    "Atacando": ("Attacking", "Atacando"),
    "Conjurando": ("Casting", "Conjurando"),
    "Levando dano": ("Taking damage", "Recibiendo daño"),
    "Caído": ("Down", "Caído"),
    "Frente": ("Front", "Frente"),
    "Esquerda": ("Left", "Izquierda"),
    "Direita": ("Right", "Derecha"),
    "Carregando os sprites do jogo…": ("Loading the game's sprites…", "Cargando los sprites del juego…"),
    "Não deu para ler o data.grf do jogo (%s).": ("Couldn't read the game's data.grf (%s).",
                                                  "No se pudo leer el data.grf del juego (%s)."),
    "Jogo não encontrado: o visual é montado com os sprites do data.grf da instalação.": (
        "Game not found: the look is built from the installation's data.grf sprites.",
        "Juego no encontrado: el aspecto se arma con los sprites del data.grf de la instalación."),
    "Sem sprite para esta classe.": ("No sprite for this class.", "Sin sprite para esta clase."),
    "cabelo %d, cor %d · roupa cor %d": ("hair %d, color %d · outfit color %d", "pelo %d, color %d · ropa color %d"),
    "direção %s": ("facing %s", "dirección %s"),
    "sem sprite no jogo: %s": ("no sprite in the game: %s", "sin sprite en el juego: %s"),
    "corpo": ("body", "cuerpo"),
    "cabeça": ("head", "cabeza"),
    "chapéu de baixo": ("lower headgear", "casco inferior"),
    "chapéu do meio": ("middle headgear", "casco medio"),
    "chapéu de cima": ("upper headgear", "casco superior"),
    "capa": ("garment", "capa"),
    # XP: nível no início da gravação e XP exata até a próxima gravação
    "Drops e XP": ("Drops and XP", "Drops y XP"),
    "Nível no início": ("Level at start", "Nivel al inicio"),
    "XP até a próxima gravação": ("XP until the next recording", "XP hasta la próxima grabación"),
    "sem gravação depois desta": ("no recording after this one", "sin grabación después de esta"),
    "lendo as outras gravações": ("reading the other recordings", "leyendo las otras grabaciones"),
    "até %02d/%02d %02d:%02d": ("until %02d/%02d %02d:%02d", "hasta %02d/%02d %02d:%02d"),
    "+%d níveis": ("+%d levels", "+%d niveles"),
    "Nível %d": ("Level %d", "Nivel %d"),
    "+%s XP até a próx. gravação": ("+%s XP until next recording", "+%s XP hasta la próx. grabación"),
    "XP no início": ("XP at start", "XP al inicio"),
    "Itens que caíram de monstros no recorte. \"Pego por\" vem da ação de pegar do jogo; quando ela não aparece, vale "
    "o item que entrou na bolsa de quem grava logo depois de sumir do chão. A XP ganha não fica no replay: o jogo "
    "guarda só a XP total no início de cada gravação. Por isso a XP exata vai do início desta gravação ao início da "
    "próxima do mesmo personagem (na mesma pasta), incluindo o que você fez entre as duas.": (
        "Items that dropped from monsters in the selection. \"Picked by\" comes from the game's pick-up action; when "
        "it's missing, it's the item that entered the recorder's bag right after leaving the ground. XP gained isn't "
        "in the replay: the game only stores the total XP at the start of each recording. So the exact XP goes from "
        "the start of this recording to the start of the same character's next one (same folder), including whatever "
        "you did in between.",
        "Ítems que cayeron de monstruos en la selección. \"Recogido por\" viene de la acción de recoger del juego; "
        "cuando no aparece, vale el ítem que entró en la bolsa de quien graba justo después de salir del suelo. La XP "
        "ganada no queda en el replay: el juego guarda solo la XP total al inicio de cada grabación. Por eso la XP "
        "exacta va del inicio de esta grabación al inicio de la próxima del mismo personaje (misma carpeta), "
        "incluyendo lo que hiciste entre las dos."),
    "Efeito": ("Effect", "Efecto"),
    # drops separados por destino e XP estimada (widget e análise)
    "XP": ("XP", "XP"),
    "Itens que você pegou": ("Items you picked up", "Ítems que recogiste"),
    "XP estimada dos seus abates e seu nível": ("Estimated XP from your kills and your level",
                                                "XP estimada de tus muertes y tu nivel"),
    "Você não pegou nenhum item aqui.": ("You didn't pick up any item here.", "No recogiste ningún ítem aquí."),
    "O que caiu no chão e o que outros pegaram fica na análise (aba Drops).": (
        "What stayed on the ground or others picked up is in the analysis (Drops tab).",
        "Lo que quedó en el suelo o recogieron otros está en el análisis (pestaña Drops)."),
    "×%s calibrado": ("×%s calibrated", "×%s calibrado"),
    "×%s (bônus +%d%%)": ("×%s (bonus +%d%%)", "×%s (bono +%d%%)"),
    "sem bônus (calibre na análise)": ("no bonus (calibrate in the analysis)", "sin bono (calibra en el análisis)"),
    "sem bônus": ("no bonus", "sin bono"),
    "XP estimada": ("Estimated XP", "XP estimada"),
    "XP por hora": ("XP per hour", "XP por hora"),
    "no início da gravação": ("at the start of the recording", "al inicio de la grabación"),
    "XP real até a próxima gravação": ("Real XP until the next recording", "XP real hasta la próxima grabación"),
    "%d sem XP conhecida": ("%d with unknown XP", "%d sin XP conocida"),
    "(frágil)": ("(fragile)", "(frágil)"),
    "⚠ No automático a XP estimada seria %s maior: %s em vez de %s.": (
        "⚠ In automatic mode the estimated XP would be %s higher: %s instead of %s.",
        "⚠ En automático la XP estimada sería %s mayor: %s en lugar de %s."),
    "⚠ No automático a XP estimada seria %s menor: %s em vez de %s.": (
        "⚠ In automatic mode the estimated XP would be %s lower: %s instead of %s.",
        "⚠ En automático la XP estimada sería %s menor: %s en lugar de %s."),
    "Ele corrige a lista pela XP exata medida nas suas gravações e conta todos os bônus que aparecem nelas. Para usar, "
    "marque “Automático (recomendado)”.": (
        "It corrects the list with the exact XP measured in your recordings and counts every bonus that shows up in "
        "them. To use it, pick “Automatic (recommended)”.",
        "Corrige la lista con la XP exacta medida en tus grabaciones y cuenta todos los bonos que aparecen en ellas. "
        "Para usarlo, marca “Automático (recomendado)”."),
    "No automático: %s": ("In automatic: %s", "En automático: %s"),
    "personagens de nível %d+": ("characters at level %d+", "personajes de nivel %d+"),
    "personagens abaixo do nível %d": ("characters below level %d", "personajes por debajo del nivel %d"),
    "⟳ A última medida de XP exata (%s) é de %d dias atrás. Se o evento do servidor mudou ou acabou, a previsão só "
    "acerta depois de uma medida nova: pare a gravação no jogo e comece outra em até 3 minutos (as duas seguidas dão "
    "a XP exata).": (
        "⟳ The last exact XP measurement (%s) is %d days old. If the server event changed or ended, the forecast is "
        "only right again after a new measurement: stop the recording in the game and start another within 3 minutes "
        "(the two in a row give the exact XP).",
        "⟳ La última medida de XP exacta (%s) es de hace %d días. Si el evento del servidor cambió o terminó, la "
        "previsión solo acierta después de una medida nueva: detén la grabación en el juego y empieza otra en hasta 3 "
        "minutos (las dos seguidas dan la XP exacta)."),
    # o cartão "Gravação nova" (com um replay aberto à mão, o jogo começou a gravar outro)
    "Gravação nova": ("New recording", "Grabación nueva"),
    "Aberto agora: %s": ("Open now: %s", "Abierto ahora: %s"),
    "Seguir a nova": ("Follow it", "Seguir la nueva"),
    "Ficar neste": ("Stay here", "Quedarme aquí"),
    "Seguir a gravação nova": ("Follow the new recording", "Seguir la grabación nueva"),
    "Ficar neste replay": ("Stay on this replay", "Quedarme en este replay"),
    "Não perguntar mais": ("Don't ask again", "No preguntar más"),
    "até você escolher": ("until you choose", "hasta que elijas"),
    "Gravação nova com um replay aberto": ("New recording while a replay is open",
                                           "Grabación nueva con un replay abierto"),
    "Com um replay aberto à mão, quando o jogo começa a gravar outro: seguir a gravação nova ou ficar no aberto": (
        "With a replay opened by hand, when the game starts recording another one: follow the new recording or stay "
        "on the open one",
        "Con un replay abierto a mano, cuando el juego empieza a grabar otro: seguir la grabación nueva o quedarse en "
        "el abierto"),
    "No automático, os bônus que aparecem na gravação sempre contam. Para ver a XP sem algum deles, use o simulador; "
    "para escolher à mão, use “Pela lista abaixo”.": (
        "In automatic mode, the bonuses that show up in the recording always count. To see the XP without one of "
        "them, use the simulator; to choose by hand, use “From the list below”.",
        "En automático, los bonos que aparecen en la grabación siempre cuentan. Para ver la XP sin alguno de ellos, "
        "usa el simulador; para elegir a mano, usa “Según la lista de abajo”."),
    "Pegos por outros jogadores": ("Picked up by other players", "Recogidos por otros jugadores"),
    "Pegos por outros jogadores — %d": ("Picked up by other players — %d", "Recogidos por otros jugadores — %d"),
    "Ficaram no chão": ("Left on the ground", "Quedaron en el suelo"),
    "Ficaram no chão — %d": ("Left on the ground — %d", "Quedaron en el suelo — %d"),
    "Você pegou — %d": ("You picked up — %d", "Recogiste — %d"),
    "De onde": ("From", "De dónde"),
    "Quem pegou": ("Picked up by", "Quién recogió"),
    "Por monstro": ("Per monster", "Por monstruo"),
    "XP estimada no recorte": ("Estimated XP in selection", "XP estimada en la selección"),
    "Fator de bônus": ("Bonus factor", "Factor de bono"),
    "Bônus de XP somado (%):": ("Total XP bonus (%):", "Bono de XP sumado (%):"),
    "Usar": ("Use", "Usar"),
    "Esquecer calibração": ("Forget calibration", "Olvidar calibración"),
    "calibrado com %s": ("calibrated with %s", "calibrado con %s"),
    "calibrado em %s": ("calibrated on %s", "calibrado el %s"),
    "bônus informado: +%g%%": ("bonus entered: +%g%%", "bono informado: +%g%%"),
    "desconhecida": ("unknown", "desconocida"),
    "Nível": ("Level", "Nivel"),
    "Penalidade": ("Penalty", "Penalización"),
    "Por abate": ("Per kill", "Por muerte"),
    "Itens que caíram de monstros no recorte. \"Pego por\" vem da ação de pegar do jogo; quando ela não aparece, vale "
    "o item que entrou na bolsa de quem grava logo depois de sumir do chão.": (
        "Items that dropped from monsters in the selection. \"Picked up by\" comes from the game's pick-up action; "
        "when it's missing, it's the item that entered the recorder's bag right after leaving the ground.",
        "Ítems que cayeron de monstruos en la selección. \"Recogido por\" viene de la acción de recoger del juego; "
        "cuando no aparece, vale el ítem que entró en la bolsa de quien graba justo después de salir del suelo."),
    "O replay não grava a XP ganha: só a XP total no início de cada gravação. A estimativa soma a XP de cada monstro "
    "que você ajudou a matar (rAthena e Divine Pride), com a penalidade de nível e a sua parte do dano, vezes o fator "
    "de bônus (servidor, VIP, manuais, equipamentos...). O replay só mostra que um bônus está ativo, não quanto ele "
    "dá: o fator é calibrado sozinho quando uma gravação começa logo depois de outra do mesmo personagem (a XP exata "
    "entre as duas ÷ a XP estimada). Sem calibração, vale o bônus que você informar (os bônus de XP somam: 100% do "
    "servidor + 20% do VIP + 50% do manual = 170%).": (
        "The replay doesn't store XP gained: only the total XP at the start of each recording. The estimate adds up "
        "the XP of each monster you helped kill (rAthena and Divine Pride), with the level penalty and your share of "
        "the damage, times the bonus factor (server, VIP, manuals, equipment...). The replay only shows that a bonus "
        "is active, not how much it gives: the factor calibrates itself when a recording starts right after another "
        "one of the same character (the exact XP between them ÷ the estimated XP). Without calibration, the bonus you "
        "enter is used (XP bonuses add up: 100% server + 20% VIP + 50% manual = 170%).",
        "El replay no graba la XP ganada: solo la XP total al inicio de cada grabación. La estimación suma la XP de "
        "cada monstruo que ayudaste a matar (rAthena y Divine Pride), con la penalización de nivel y tu parte del "
        "daño, por el factor de bono (servidor, VIP, manuales, equipos...). El replay solo muestra que un bono está "
        "activo, no cuánto da: el factor se calibra solo cuando una grabación empieza justo después de otra del mismo "
        "personaje (la XP exacta entre las dos ÷ la XP estimada). Sin calibración, vale el bono que informes (los "
        "bonos de XP se suman: 100% del servidor + 20% del VIP + 50% del manual = 170%)."),
    # XP: lista de bônus, XP por minuto e gráfico
    "Bônus de XP": ("XP bonuses", "Bonos de XP"),
    "XP ao longo do tempo": ("XP over time", "XP a lo largo del tiempo"),
    "Pela lista abaixo": ("From the list below", "Según la lista de abajo"),
    "Medido nas gravações": ("Measured from recordings", "Medido en las grabaciones"),
    "Valor fixo (%):": ("Fixed value (%):", "Valor fijo (%):"),
    "recorte curto demais": ("selection too short", "selección demasiado corta"),
    "medido em %s": ("measured on %s", "medido el %s"),
    "pela lista de bônus": ("from the bonus list", "según la lista de bonos"),
    "marque se valia": ("tick it if it applied",
                        "márcalo si aplicaba"),
    "Pela lista: ×%s": ("From the list: ×%s", "Según la lista: ×%s"),
    "/min": ("/min", "/min"),
    "total": ("total", "total"),
    "XP por minuto": ("XP per minute", "XP por minuto"),
    "Manual usado:": ("Manual used:", "Manual usado:"),
    "valor fixo: +%g%%": ("fixed value: +%g%%", "valor fijo: +%g%%"),
    "não apareceu nesta gravação": ("didn't show in this recording", "no apareció en esta grabación"),
    "ainda sem duas gravações seguidas": ("no back-to-back recordings yet", "todavía sin dos grabaciones seguidas"),
    "medido: ×%s (%s%% da lista)": ("measured: ×%s (%s%% vs. the list)", "medido: ×%s (%s%% respecto a la lista)"),
    "Nenhum abate com XP conhecida no recorte.": ("No kill with known XP in the selection.",
                                                  "Ninguna muerte con XP conocida en la selección."),
    "do nível · %s/min": ("of the level · %s/min", "del nivel · %s/min"),
    "detectado (%s da gravação)": ("detected (%s of the recording)", "detectado (%s de la grabación)"),
    "×%s (%s)": ("×%s (%s)", "×%s (%s)"),
    "Esquecer": ("Forget", "Olvidar"),
    "×%s pela lista": ("×%s from list", "×%s según lista"),
    "×%s medido": ("×%s measured", "×%s medido"),
    "×%s fixo": ("×%s fixed", "×%s fijo"),
    "%s/h": ("%s/h", "%s/h"),
    "Evento do servidor": ("Server event", "Evento del servidor"),
    "VIP (Bônus de EXP II, 30 dias)": ("VIP (EXP Bonus II, 30 days)", "VIP (Bono de EXP II, 30 días)"),
    "Cetro do Coração Lunar (Bônus de EXP, 24 h)": ("Lunar Heart Scepter (EXP Bonus, 24 h)",
                                                    "Cetro del Corazón Lunar (Bono de EXP, 24 h)"),
    "Kafra Buff / Manual Kafra (7 dias)": ("Kafra Buff / Kafra Manual (7 days)", "Kafra Buff / Manual Kafra (7 días)"),
    "Manual de combate (consumível)": ("Battle manual (consumable)", "Manual de combate (consumible)"),
    "Banquete de Njord": ("Njord's Feast", "Banquete de Njord"),
    "Milagre Solar, Lunar e Estelar (multiplica os outros bônus)": (
        "Miracle of the Sun, Moon and Stars (multiplies the other bonuses)",
        "Milagro Solar, Lunar y Estelar (multiplica los otros bonos)"),
    "%s no replay": ("%s in the replay", "%s en el replay"),
    "Outros (equipamentos, cartas, alvos do ódio...)": ("Others (equipment, cards, hatred targets...)",
                                                        "Otros (equipos, cartas, objetivos del odio...)"),
    "Manual de Combate": ("Field Manual", "Manual de Combate"),
    "Manual de Combate com Chiclete": ("Field x Gum Manual", "Manual de Combate con Chicle"),
    "Manual de Campo Avançado": ("Advanced Field Manual", "Manual de Campo Avanzado"),
    "Enciclopédia de Combate": ("Battle Tome", "Enciclopedia de Combate"),
    "Manual de Combate HE": ("HE Battle Manual", "Manual de Combate HE"),
    "Manual de Combate x3": ("Battle Manual X3", "Manual de Combate x3"),
    "O replay não grava a XP ganha: só a XP total no início de cada gravação. A estimativa soma a XP de cada monstro "
    "que você ajudou a matar (rAthena e Divine Pride), com a penalidade de nível e a sua parte do dano, vezes os "
    "bônus. Evento do servidor, VIP e Cetro somam entre si; os bônus dos itens e o Banquete de Njord multiplicam "
    "esse grupo; manual e Kafra Buff somam por fora; e o Milagre dobra tudo (conta medida com a XP exata do jogo). "
    "Os manuais competem entre si (vale o maior). O replay mostra quando VIP, Cetro, Kafra Buff, manual, Banquete de "
    "Njord e Milagre estão ativos, mas não o evento do servidor: marque-o. \"Medido\" corrige a lista com a XP "
    "exata: cada subida de nível (a XP de cada nível é conhecida) e duas gravações seguidas do mesmo personagem; "
    "trechos com menos de 10 min não contam.": (
        "The replay doesn't store XP gained: only the total XP at the start of each recording. The estimate adds up "
        "the XP of each monster you helped kill (rAthena and Divine Pride), with the level penalty and your share of "
        "the damage, times the bonuses. The server event, VIP and Scepter add up; item bonuses and Njord's Feast "
        "multiply that group; manuals and the Kafra Buff are added on top; and the Miracle doubles everything "
        "(measured against the game's exact XP). Manuals compete (the highest one counts). The replay shows when "
        "VIP, Scepter, Kafra "
        "Buff, a manual, Njord's Feast and the Miracle are active, but not the server event: tick it. \"Measured\" "
        "corrects the list with exact XP: every level-up (each level's XP is known) and two back-to-back recordings "
        "of the same character; stretches shorter than 10 min don't count.",
        "El replay no graba la XP ganada: solo la XP total al inicio de cada grabación. La estimación suma la XP de "
        "cada monstruo que ayudaste a matar (rAthena y Divine Pride), con la penalización de nivel y tu parte del "
        "daño, por los bonos. El evento del servidor, VIP y Cetro se suman; los bonos de los ítems y el Banquete "
        "de Njord multiplican ese grupo; el manual y el Kafra Buff se suman aparte; y el Milagro lo duplica todo "
        "(medido con la XP exacta del juego). Los manuales compiten entre sí (vale el mayor). El replay muestra "
        "cuándo están activos "
        "VIP, Cetro, Kafra Buff, un manual, el Banquete de Njord y el Milagro, pero no el evento del servidor: "
        "márcalo. \"Medido\" corrige la lista con la XP exacta: cada subida de nivel (la XP de cada nivel se "
        "conoce) y dos grabaciones seguidas del mismo personaje; los tramos de menos de 10 min no cuentan."),
    # Milagre Solar, Lunar e Estelar e bônus de XP dos itens
    "auto": ("auto", "auto"),
    "lendo os itens do jogo…": ("reading the game's items…", "leyendo los ítems del juego…"),
    "nenhum item vestido dá XP": ("no worn item gives XP", "ningún ítem equipado da XP"),
    "+%d%%: %s": ("+%d%%: %s", "+%d%%: %s"),
    "★ MILAGRE ★": ("★ MIRACLE ★", "★ MILAGRO ★"),
    "todos os monstros são alvos estelares por 1 hora": ("every monster is a star target for 1 hour",
                                                         "todos los monstruos son objetivos estelares por 1 hora"),
    "Festejar o Milagre Solar, Lunar e Estelar (Mestre Taekwon)": (
        "Celebrate the Miracle of the Sun, Moon and Stars (Star Gladiator)",
        "Festejar el Milagro Solar, Lunar y Estelar (Maestro Taekwon)"),
    "★ Milagre · %d min": ("★ Miracle · %d min", "★ Milagro · %d min"),
    "Milagre Solar, Lunar e Estelar": ("Miracle of the Sun, Moon and Stars", "Milagro Solar, Lunar y Estelar"),
    "Todos os monstros viram alvos estelares por 1 hora (+XP com a Bênção Estelar)": (
        "Every monster becomes a star target for 1 hour (+XP with Blessing of the Stars)",
        "Todos los monstruos se vuelven objetivos estelares por 1 hora (+XP con la Bendición Estelar)"),
    "★ MILAGRE! Todos os monstros viraram alvos estelares por 1 hora": (
        "★ MIRACLE! Every monster is now a star target for 1 hour",
        "★ ¡MILAGRO! Todos los monstruos son objetivos estelares por 1 hora"),
    "Equipamentos, visuais e cartas (texto dos itens)": ("Equipment, costumes and cards (item texts)",
                                                         "Equipos, visuales y cartas (texto de los ítems)"),
    "Tocar um som no Milagre": ("Play a sound on the Miracle", "Tocar un sonido en el Milagro"),
    "Fase:": ("Phase:", "Fase:"),
    "Jogadores marcados": ("Ticked players", "Jugadores marcados"),
    "Volume do som do Milagre": ("Miracle sound volume", "Volumen del sonido del Milagro"),
    "Tocar o som agora": ("Play the sound now", "Tocar el sonido ahora"),
    "★ MILAGRE de novo! Mais 1 hora de alvos estelares": ("★ MIRACLE again! One more hour of star targets",
                                                           "★ ¡MILAGRO otra vez! Una hora más de objetivos estelares"),
    "Bônus de evento dos itens ([Durante o Evento])": ("Item event bonuses ([Durante o Evento])",
                                                       "Bonos de evento de los ítems ([Durante o Evento])"),
    "+%d%% se o evento dos itens ainda vale: %s": ("+%d%% if the items' event still runs: %s",
                                                  "+%d%% si el evento de los ítems sigue: %s"),
    "nenhum item vestido tem bônus de evento": ("no worn item has an event bonus", "ningún ítem equipado tiene bono de evento"),
    "XP nesta luta": ("XP in this fight", "XP en esta pelea"),
    "★ Milagre? · %d min (a confirmar)": ("★ Miracle? · %d min (unconfirmed)", "★ ¿Milagro? · %d min (por confirmar)"),
    "detectado (%s); a confirmar depois de morte ou troca de mapa": (
        "detected (%s); unconfirmed after a death or map change",
        "detectado (%s); por confirmar después de morir o cambiar de mapa"),
    "Contar · Bônus": ("Count · Bonus", "Contar · Bono"),
    "Nesta gravação": ("In this recording", "En esta grabación"),
    "ativo em %s da gravação": ("active for %s of the recording", "activo en %s de la grabación"),
    "não estava ativo": ("wasn't active", "no estaba activo"),
    "Até o próximo nível": ("Time to next level", "Hasta el próximo nivel"),
    "a qualquer momento": ("any moment now", "en cualquier momento"),
    "faltam %s XP": ("%s XP to go", "faltan %s XP"),
    "sem ritmo de XP no recorte": ("no XP pace in the selection", "sin ritmo de XP en la selección"),
    "pela XP estimada": ("by the estimated XP", "según la XP estimada"),
    "%d min": ("%d min", "%d min"),
    "%d h %02d min": ("%d h %02d min", "%d h %02d min"),
    "%d dias %d h": ("%d days %d h", "%d días %d h"),
    # --- 1.3.0: drops ocultos e coloridos, faixa fixa, comparar XP, som da União, linha do tempo -----------
    "minuto %d: %s · total %s": ("minute %d: %s · total %s", "minuto %d: %s · total %s"),
    "Escolher cor…": ("Pick a color…", "Elegir color…"),
    "Sem cor": ("No color", "Sin color"),
    "Cor padrão": ("Default color", "Color predeterminado"),
    "Cores padrão": ("Default colors", "Colores predeterminados"),
    "Ocultar até fechar o programa": ("Hide until the program closes", "Ocultar hasta cerrar el programa"),
    "Ocultar sempre": ("Always hide", "Ocultar siempre"),
    "Comparar com outra gravação": ("Compare with another recording", "Comparar con otra grabación"),
    "%s por minuto": ("%s per minute", "%s por minuto"),
    "Marque os itens cujo evento ainda está valendo.": ("Tick the items whose event is still running.",
                                                        "Marca los objetos cuyo evento sigue activo."),
    "Duração": ("Duration", "Duración"),
    "Abates por minuto": ("Kills per minute", "Muertes por minuto"),
    "XP acumulada": ("Total XP", "XP acumulada"),
    "Itens que caíram de monstros no recorte. \"Pego por\" vem da ação de pegar do jogo; quando ela não aparece, "
    "vale o item que entrou na bolsa de quem grava logo depois de sumir do chão. Botão direito num item: favoritar, "
    "fixar no widget, ocultar ou avisar quando cair (um som curto e o lugar do item no widget).": (
        "Items that dropped from monsters in the range. \"Picked by\" comes from the game's pick-up action; when it "
        "is missing, the item that entered the recorder's bag right after leaving the ground counts. Right-click an "
        "item: favorite, pin to the widget, hide or get an alert when it drops (a short sound and the item's place "
        "on the widget).",
        "Objetos que soltaron los monstruos en el recorte. \"Recogido por\" viene de la acción de recoger del "
        "juego; cuando no aparece, cuenta el objeto que entró en la bolsa de quien graba justo después de "
        "desaparecer del suelo. Clic derecho en un objeto: favorito, fijar en el widget, ocultar o avisar cuando "
        "caiga (un sonido corto y el lugar del objeto en el widget)."),
    "Cores (clique para trocar):": ("Colors (click to change):", "Colores (clic para cambiar):"),
    "Tirar dos favoritos": ("Remove from favorites", "Quitar de favoritos"),
    "Favoritar (fica no topo)": ("Favorite (stays on top)", "Favorito (queda arriba)"),
    "Desafixar do widget": ("Unpin from the widget", "Desfijar del widget"),
    "Fixar no widget": ("Pin to the widget", "Fijar en el widget"),
    "Itens ocultos": ("Hidden items", "Objetos ocultos"),
    "Nenhum item oculto": ("No hidden items", "Ningún objeto oculto"),
    "Itens ocultos (%d) ▾": ("Hidden items (%d) ▾", "Objetos ocultos (%d) ▾"),
    # aviso de item (item ping)
    "Caiu: %s": ("Dropped: %s", "Cayó: %s"),
    "Prêmio de MVP: %s": ("MVP reward: %s", "Premio de MVP: %s"),
    "Ficou para trás: %s": ("Left behind: %s", "Quedó atrás: %s"),
    "Copiar o /navi do item": ("Copy the item's /navi", "Copiar el /navi del objeto"),
    "Parar de avisar deste item": ("Stop alerting for this item", "Dejar de avisar de este objeto"),
    "Foi direto para a sua bolsa": ("It went straight to your bag", "Fue directo a tu bolsa"),
    "Clique: copia o /navi para colar no jogo": ("Click: copies the /navi to paste in the game",
                                                 "Clic: copia el /navi para pegar en el juego"),
    "Some do chão quando o tempo acabar": ("It leaves the ground when the time runs out",
                                           "Desaparece del suelo cuando se acabe el tiempo"),
    "Parar de avisar quando cair": ("Stop alerting when it drops", "Dejar de avisar cuando caiga"),
    "Avisar quando cair (som e lugar)": ("Alert when it drops (sound and place)", "Avisar cuando caiga (sonido y lugar)"),
    "Tocar um som quando cair um item marcado": ("Play a sound when a marked item drops",
                                                 "Tocar un sonido cuando caiga un objeto marcado"),
    "Volume do aviso de item": ("Item alert volume", "Volumen del aviso de objeto"),
    "Tom do aviso de item": ("Item alert tone", "Tono del aviso de objeto"),
    "Grave": ("Low", "Grave"),
    "Médio": ("Medium", "Medio"),
    "Agudo": ("High", "Agudo"),
    "Bem agudo": ("Very high", "Muy agudo"),
    "Avisos de item (%d)…": ("Item alerts (%d)…", "Avisos de objeto (%d)…"),
    "Avisos de item…": ("Item alerts…", "Avisos de objeto…"),
    "Avisos de item": ("Item alerts", "Avisos de objeto"),
    "Quando um item marcado cair, o widget toca um som curto e mostra onde ele caiu: um clique no cartão copia o "
    "/navi para colar no jogo. Se você sair de perto sem pegar, o cartão volta até o item sumir do chão.": (
        "When a marked item drops, the widget plays a short sound and shows where it fell: one click on the card "
        "copies the /navi to paste in the game. If you leave without picking it up, the card comes back until the "
        "item leaves the ground.",
        "Cuando caiga un objeto marcado, el widget toca un sonido corto y muestra dónde cayó: un clic en la tarjeta "
        "copia el /navi para pegar en el juego. Si te alejas sin recogerlo, la tarjeta vuelve hasta que el objeto "
        "desaparezca del suelo."),
    "Buscar item do jogo:": ("Search the game's items:", "Buscar objeto del juego:"),
    "Avisar quando este item cair": ("Alert when this item drops", "Avisar cuando caiga este objeto"),
    "Parar de avisar": ("Stop alerting", "Dejar de avisar"),
    "Itens com aviso (%d):": ("Items with an alert (%d):", "Objetos con aviso (%d):"),
    "Nenhum item com aviso ainda.": ("No items with an alert yet.", "Ningún objeto con aviso todavía."),
    "Digite parte do nome (sem precisar de acentos) ou o número do item.": (
        "Type part of the name (accents not needed) or the item number.",
        "Escribe parte del nombre (sin necesidad de acentos) o el número del objeto."),
    "%d itens": ("%d items", "%d objetos"),
    "os primeiros 300: digite mais": ("the first 300: type more", "los primeros 300: escribe más"),
    "Tocar som": ("Play sound", "Tocar sonido"),
    "Volume:": ("Volume:", "Volumen:"),
    "Tom:": ("Tone:", "Tono:"),
    "Ouvir": ("Listen", "Escuchar"),
    "Gravação:": ("Recording:", "Grabación:"),
    "Esta gravação": ("This recording", "Esta grabación"),
    "A outra": ("The other", "La otra"),
    "Diferença": ("Difference", "Diferencia"),
    "As duas usam a mesma lista de bônus. A outra gravação é sempre inteira.": (
        "Both use the same bonus list. The other recording is always whole.",
        "Las dos usan la misma lista de bonos. La otra grabación siempre es completa."),
    "do nível · %s XP": ("of the level · %s XP", "del nivel · %s XP"),
    "nenhuma gravação anterior deste personagem na pasta": ("no earlier recording of this character in the folder",
                                                            "ninguna grabación anterior de este personaje en la carpeta"),
    "lendo a gravação…": ("reading the recording…", "leyendo la grabación…"),
    "não consegui ler essa gravação": ("couldn't read that recording", "no pude leer esa grabación"),
    "nível %s · %s": ("level %s · %s", "nivel %s · %s"),
    "Itens ▾": ("Items ▾", "Objetos ▾"),
    "do nível · %s/h": ("of the level · %s/h", "del nivel · %s/h"),
    "nenhum item de evento marcado (botão Itens)": ("no event item ticked (Items button)",
                                                    "ningún objeto de evento marcado (botón Objetos)"),
    "+%d%% se o evento ainda vale: %s": ("+%d%% if the event still runs: %s", "+%d%% si el evento sigue: %s"),
    "(%d de %d itens)": ("(%d of %d items)", "(%d de %d objetos)"),
    "Informação fixada · botão direito para desafixar": ("Pinned info · right-click to unpin",
                                                         "Información fijada · clic derecho para desfijar"),
    "Botão direito: fixar no widget, ocultar...": ("Right-click: pin to the widget, hide...",
                                                   "Clic derecho: fijar en el widget, ocultar..."),
    "XP/min": ("XP/min", "XP/min"),
    "XP/h": ("XP/h", "XP/h"),
    "Próx. nível": ("Next level", "Próx. nivel"),
    "Clique: favorito · botão direito: fixar ou ocultar": ("Click: favorite · right-click: pin or hide",
                                                           "Clic: favorito · clic derecho: fijar u ocultar"),
    "%s/min": ("%s/min", "%s/min"),
    "sempre": ("always", "siempre"),
    "até fechar o programa": ("until the program closes", "hasta cerrar el programa"),
    "Mostrar todos os itens ocultos": ("Show all hidden items", "Mostrar todos los objetos ocultos"),
    "Volume do Milagre": ("Miracle volume", "Volumen del Milagro"),
    "Tocar um som com HP baixo na União": ("Play a sound on low HP with União", "Tocar un sonido con HP bajo en União"),
    "Volume da União": ("União volume", "Volumen de União"),
    "Os sons só tocam com o aviso do Milagre ou da União ligado.": (
        "Sounds only play with the Miracle or União alert on.",
        "Los sonidos solo suenan con el aviso del Milagro o de União activado."),
    "Todas as opções": ("All options", "Todas las opciones"),
    "Sons": ("Sounds", "Sonidos"),
    "Faixa fixa": ("Pinned bar", "Barra fija"),
    "%d sem XP": ("%d without XP", "%d sin XP"),
    "Até %d. Também dá para fixar com o botão direito numa linha das abas XP e Drops.": (
        "Up to %d. You can also pin with a right-click on a row of the XP and Drops tabs.",
        "Hasta %d. También se puede fijar con clic derecho en una fila de las pestañas XP y Drops."),
    "Desafixar tudo": ("Unpin all", "Desfijar todo"),
    "Desafixar": ("Unpin", "Desfijar"),
    "Drops ocultos": ("Hidden drops", "Drops ocultos"),
    "Mostrar de novo: %s (%s)": ("Show again: %s (%s)", "Mostrar de nuevo: %s (%s)"),
    "Drop: %s": ("Drop: %s", "Drop: %s"),
    "faltam %s": ("%s to go", "faltan %s"),
    "%d itens ocultos: botão direito › Itens ocultos": ("%d hidden items: right-click › Hidden items",
                                                        "%d objetos ocultos: clic derecho › Objetos ocultos"),
    "Dano dos jogadores, golpe a golpe": ("Players' damage, hit by hit", "Daño de los jugadores, golpe a golpe"),
    "Outras skills dos jogadores": ("Players' other skills", "Otras habilidades de los jugadores"),
    "Dano dos monstros, golpe a golpe": ("Monsters' damage, hit by hit", "Daño de los monstruos, golpe a golpe"),
    "Outras skills dos monstros": ("Monsters' other skills", "Otras habilidades de los monstruos"),
    "recebeu cura de um efeito": ("healed by an effect", "curado por un efecto"),
    "recebeu %s de um efeito": ("got %s from an effect", "recibió %s de un efecto"),
    "No chefe: %s começou": ("On the boss: %s started", "En el jefe: %s empezó"),
    "No chefe: %s acabou": ("On the boss: %s ended", "En el jefe: %s terminó"),
    "No chefe: %s %s": ("On the boss: %s %s", "En el jefe: %s %s"),
    # áreas no chão do Mestre Elemental (Vulcão, Insígnias, Proteger Terreno, Prisão de Teia)
    "Áreas no chão": ("Ground areas", "Áreas en el suelo"),
    "Área no chão": ("Ground area", "Área en el suelo"),
    "%s (área no chão)": ("%s (ground area)", "%s (área en el suelo)"),
    "No chão: %s começou": ("On the ground: %s started", "En el suelo: %s empezó"),
    "No chão: %s acabou": ("On the ground: %s ended", "En el suelo: %s terminó"),
    "No chão: %s perdeu %d de %d células": ("On the ground: %s lost %d of %d cells",
                                             "En el suelo: %s perdió %d de %d celdas"),
    "perdeu %d de %d células": ("lost %d of %d cells", "perdió %d de %d celdas"),
    "apagadas por %s (%s)": ("erased by %s (%s)", "borradas por %s (%s)"),
    "pelo golpe que acertou: o jogo não manda esse status": (
        "from the hit that landed: the game does not send this status",
        "por el golpe que acertó: el juego no envía este estado"),
    "pelo uso: o jogo não manda esse status de outro jogador": (
        "from the use: the game does not send this status for another player",
        "por el uso: el juego no envía este estado de otro jugador"),
    "No chefe: %s renovado": ("On the boss: %s renewed", "En el jefe: %s renovado"),
    "+%d%% de dano recebido por %s, pelo golpe que acertou (o jogo não manda esse status)": (
        "+%d%% damage taken for %s, from the hit that landed (the game does not send this status)",
        "+%d%% de daño recibido por %s, por el golpe que acertó (el juego no envía este estado)"),
    "nível %d": ("level %d", "nivel %d"),
    "apagada por %s (%s)": ("erased by %s (%s)", "borrada por %s (%s)"),
    "+%d%% no dano de %s de quem bate de dentro da área (rAthena)": (
        "+%d%% %s damage for whoever attacks from inside the area (rAthena)",
        "+%d%% de daño de %s para quien ataca desde dentro del área (rAthena)"),
    "+%d%% no dano de %s no alvo que está em cima dela (rAthena)": (
        "+%d%% %s damage on the target standing on it (rAthena)",
        "+%d%% de daño de %s en el objetivo que está encima (rAthena)"),
    "o próximo golpe de fogo sai dobrado e a teia some (rAthena)": (
        "the next fire hit is doubled and the web is gone (rAthena)",
        "el próximo golpe de fuego sale doblado y la telaraña desaparece (rAthena)"),
    "usada %d vez(es), mas o status não apareceu no chefe": (
        "used %d time(s), but the status didn't show on the boss",
        "usada %d vez (veces), pero el estado no apareció en el jefe"),
    "%% do dano de %s que acertou o chefe em cima dela": (
        "%% of the %s damage that hit the boss while it stood on it",
        "%% del daño de %s que alcanzó al jefe encima de ella"),
    "%% do dano de %s que saiu de dentro da área": (
        "%% of the %s damage dealt from inside the area", "%% del daño de %s hecho desde dentro del área"),
    "o grupo bateu com %s em %s do dano do clímax": (
        "the party dealt %s in %s of the climax damage", "el grupo pegó con %s en %s del daño del clímax"),
    "ninguém pôs %s no chão nesta luta · %s": (
        "nobody put %s on the ground in this fight · %s", "nadie puso %s en el suelo en esta pelea · %s"),
    "só %s do dano de %s acertou o chefe em cima dela · %s": (
        "only %s of the %s damage hit the boss while it stood on it · %s",
        "solo %s del daño de %s alcanzó al jefe encima de ella · %s"),
    "só %s do dano de %s saiu de dentro da área · %s": (
        "only %s of the %s damage came from inside the area · %s",
        "solo %s del daño de %s salió desde dentro del área · %s"),
    "recarga de %d s, usada em %s": ("%d s cooldown, used at %s", "recarga de %d s, usada en %s"),
    "o chefe não estava em cima dela quando o grupo bateu · %s": (
        "the boss wasn't standing on it when the party hit · %s",
        "el jefe no estaba encima de ella cuando el grupo pegó · %s"),
    "ninguém bateu de dentro da área · %s": (
        "nobody attacked from inside the area · %s", "nadie atacó desde dentro del área · %s"),
    # 1.5.0: XP automática e missões
    "Automático (recomendado)": ("Automatic (recommended)", "Automático (recomendado)"),
    "a lista, corrigida pela XP exata; confere o evento do servidor sozinho": (
        "the list, corrected by the exact XP; checks the server event by itself",
        "la lista, corregida por la XP exacta; comprueba solo el evento del servidor"),
    "pela lista, aproximado: ainda sem XP exata para conferir": (
        "from the list, approximate: no exact XP to check against yet",
        "por la lista, aproximado: aún sin XP exacta para comprobar"),
    "×%s aproximado": ("×%s approximate", "×%s aproximado"),
    "XP: evento do servidor de +%d%% detectado e marcado": (
        "XP: +%d%% server event detected and ticked", "XP: evento del servidor de +%d%% detectado y marcado"),
    "XP: sem evento do servidor agora (desmarcado pela XP exata)": (
        "XP: no server event now (unticked from the exact XP)",
        "XP: sin evento del servidor ahora (desmarcado por la XP exacta)"),
    "Missões": ("Quests", "Misiones"),
    "Missão": ("Quest", "Misión"),
    "Missão %d": ("Quest %d", "Misión %d"),
    "Missão: %s": ("Quest: %s", "Misión: %s"),
    "Quando": ("When", "Cuándo"),
    "XP de missões": ("Quest XP", "XP de misiones"),
    "%d entregue(s)": ("%d turned in", "%d entregada(s)"),
    "entregue ou sem progresso": ("turned in or no progress", "entregada o sin progreso"),
    "em andamento": ("in progress", "en curso"),
    "caça: %s feito": ("hunt: %s done", "caza: %s hecho"),
    "com %d missão(ões)": ("with %d quest(s)", "con %d misión(es)"),
    "%d missão(ões) sem XP conhecida": ("%d quest(s) with unknown XP", "%d misión(es) sin XP conocida"),
    "recompensa %s, sem bônus": ("reward %s, no bonus", "recompensa %s, sin bonos"),
    "recompensa %s × %s (manual, Kafra, Njord e Milagre)": (
        "reward %s × %s (manual, Kafra, Njord and Miracle)",
        "recompensa %s × %s (manual, Kafra, Njord y Milagro)"),
    "recompensa desconhecida: aprendida quando ela fechar um nível": (
        "unknown reward: learned when it completes a level",
        "recompensa desconocida: se aprende cuando complete un nivel"),
    "fora da conta": ("not counted", "fuera de la cuenta"),
    "Missões entregues": ("Quests turned in", "Misiones entregadas"),
    "XP fora da conta: estimativa abaixo do real": ("XP not counted: the estimate is below the real one",
                                                    "XP fuera de la cuenta: la estimación queda por debajo"),
    "pode ser menos: missões fora da conta": ("may be less: quests are not counted",
                                              "puede ser menos: las misiones no cuentan"),
    "pode ser menos: falta a XP de %d missão(ões) entregue(s)": (
        "may be less: the XP of %d quest(s) turned in is missing",
        "puede ser menos: falta la XP de %d misión(es) entregada(s)"),
    "agora (sem as missões)": ("now (without the quests)", "ahora (sin las misiones)"),
    "%s agora (sem a XP das missões)": ("%s now (without the quest XP)", "%s ahora (sin la XP de las misiones)"),
    "sem a XP de %d missão(ões)": ("without the XP of %d quest(s)", "sin la XP de %d misión(es)"),
    "O replay mostra a entrega e o progresso das caças, mas não quanto cada missão rende. A recompensa vem do que "
    "o programa aprendeu quando uma missão fechou um nível, ou de uma tabela (o próprio jogo e o rAthena), e entra "
    "no nível atual e no tempo até o próximo, com o bônus de missão (manual, Kafra, Njord e Milagre). Missão de "
    "recompensa desconhecida fica fora da conta até ser aprendida.": (
        "The replay shows the turn-in and the hunt progress, but not how much each quest gives. The reward comes "
        "from what the program learned when a quest completed a level, or from a table (the game itself and "
        "rAthena), and it counts toward the current level and the time to the next one, with the quest bonus "
        "(manual, Kafra, Njord and Miracle). A quest with an unknown reward stays out until it is learned.",
        "El replay muestra la entrega y el progreso de las cazas, pero no cuánto rinde cada misión. La recompensa "
        "viene de lo que el programa aprendió cuando una misión completó un nivel, o de una tabla (el propio juego "
        "y rAthena), y entra en el nivel actual y en el tiempo hasta el próximo, con el bono de misión (manual, "
        "Kafra, Njord y Milagro). Una misión de recompensa desconocida queda fuera hasta ser aprendida."),
    # 1.5.0: copiar imagem
    "Copiar imagem": ("Copy image", "Copiar imagen"),
    "Imagem copiada!": ("Image copied!", "¡Imagen copiada!"),
    "Não deu para copiar": ("Couldn't copy", "No se pudo copiar"),
    "sem nomes": ("no names", "sin nombres"),
    "Ctrl+Shift+C: só o gráfico sob o mouse": ("Ctrl+Shift+C: only the chart under the mouse",
                                               "Ctrl+Shift+C: solo el gráfico bajo el ratón"),
    "Copiar a imagem do widget": ("Copy the widget image", "Copiar la imagen del widget"),
    "Copiar a imagem do widget (cole com Ctrl+V)": ("Copy the widget image (paste with Ctrl+V)",
                                                    "Copiar la imagen del widget (pega con Ctrl+V)"),
    "Copiar imagem sem os nomes dos jogadores": ("Copy image without player names",
                                                 "Copiar imagen sin los nombres de los jugadores"),
    "Imagem copiada: cole com Ctrl+V": ("Image copied: paste with Ctrl+V", "Imagen copiada: pega con Ctrl+V"),
    "Não deu para copiar a imagem": ("Couldn't copy the image", "No se pudo copiar la imagen"),
    # 1.5.0: resumo no fim da luta, lembrete de gravação e avisos de mecânica
    "Resumo no fim da luta contra chefe (Dedo Duro)": ("Summary at the end of a boss fight (Snitch)",
                                                       "Resumen al final de la pelea contra jefe (Soplón)"),
    "Clique: abrir o Dedo Duro · botão direito: desligar o resumo da luta": (
        "Click: open the Snitch · right-click: turn the fight summary off",
        "Clic: abrir el Soplón · clic derecho: desactivar el resumen de la pelea"),
    "Abrir o Dedo Duro desta luta…": ("Open the Snitch for this fight…", "Abrir el Soplón de esta pelea…"),
    "Não mostrar mais o resumo da luta": ("Don't show the fight summary anymore",
                                          "No mostrar más el resumen de la pelea"),
    "%s: derrotado em %s": ("%s: defeated in %s", "%s: derrotado en %s"),
    "%s: não morreu": ("%s: not killed", "%s: no murió"),
    "%s: derrotado com 1 golpe": ("%s: defeated with 1 hit", "%s: derrotado con 1 golpe"),
    "Você: %s · %s do dano · %dº de %d": ("You: %s · %s of the damage · #%d of %d",
                                          "Tú: %s · %s del daño · %dº de %d"),
    "Seu dano: %s": ("Your damage: %s", "Tu daño: %s"),
    "Dano do grupo: %s": ("Party damage: %s", "Daño del grupo: %s"),
    "Golpe: %s · %s": ("Hit: %s · %s", "Golpe: %s · %s"),
    "Maior golpe: %s · %s": ("Biggest hit: %s · %s", "Golpe más alto: %s · %s"),
    "MVP: você": ("MVP: you", "MVP: tú"),
    "MVP: %s": ("MVP: %s", "MVP: %s"),
    "EXP de MVP %s": ("MVP EXP %s", "EXP de MVP %s"),
    "Prêmio de MVP: %s": ("MVP prize: %s", "Premio de MVP: %s"),
    "Você morreu %d×": ("You died %d×", "Moriste %d×"),
    "Mortes no grupo: %d": ("Deaths in the party: %d", "Muertes en el grupo: %d"),
    " · você %d×": (" · you %d×", " · tú %d×"),
    " e mais %d": (" and %d more", " y %d más"),
    "Dedo Duro: %d de atenção (clique para abrir)": ("Snitch: %d to watch (click to open)",
                                                     "Soplón: %d de atención (clic para abrir)"),
    # o Dedo Duro fora do Betelgeuse (2026-12-16)
    "Luta rápida": ("Quick fight", "Pelea rápida"),
    "Quase não houve luta": ("Barely a fight", "Casi no hubo pelea"),
    "Fim sem luta": ("No fight at the end", "Final sin pelea"),
    "depois de %s o chefe só levou %d golpe(s) (%s de dano) nos %s seguintes: o grupo já não lutava, e esse trecho não é cobrado": (
        "after %s the boss only took %d hit(s) (%s damage) in the next %s: the party was no longer fighting, and "
        "this stretch is not charged",
        "después de %s el jefe solo recibió %d golpe(s) (%s de daño) en los %s siguientes: el grupo ya no peleaba, y "
        "este tramo no se cobra"),
    "o chefe não morreu e quase não apanhou: buffs, debuffs e áreas não são cobrados": (
        "the boss did not die and barely took damage: buffs, debuffs and areas are not charged",
        "el jefe no murió y casi no recibió daño: no se cobran buffs, debuffs ni áreas"),
    "o chefe morreu com 1 golpe: buffs, debuffs e áreas não são cobrados": (
        "the boss died to 1 hit: buffs, debuffs and areas are not charged",
        "el jefe murió con 1 golpe: no se cobran buffs, debuffs ni áreas"),
    "o chefe morreu em %s: buffs, debuffs e áreas não são cobrados": (
        "the boss died in %s: buffs, debuffs and areas are not charged",
        "el jefe murió en %s: no se cobran buffs, debuffs ni áreas"),
    "o chefe tirou com Desencantar em %s": ("the boss removed it with Dispell at %s",
                                            "el jefe lo quitó con Desencantar en %s"),
    "Não apareceram no chefe: %s": ("Not seen on the boss: %s", "No aparecieron en el jefe: %s"),
    "Sem %s": ("Without %s", "Sin %s"),
    "a própria classe tem a skill, mas o buff não apareceu na luta": (
        "your own class has the skill, but the buff did not show up in the fight",
        "tu propia clase tiene la skill, pero el buff no apareció en la pelea"),
    "Nada grave nem de atenção no Dedo Duro": ("Nothing serious or to watch in the Snitch",
                                               "Nada grave ni de atención en el Soplón"),
    "mais %d no Dedo Duro (clique para abrir)": ("%d more in the Snitch (click to open)",
                                                 "%d más en el Soplón (clic para abrir)"),
    "Lembrar quando o jogo está aberto sem gravar": ("Remind me when the game is open and not recording",
                                                     "Recordar cuando el juego está abierto sin grabar"),
    "Gravação desligada: ligue o replay no jogo": ("Recording is off: turn the replay on in the game",
                                                   "Grabación apagada: activa el replay en el juego"),
    "Tocar um som quando a gravação estiver desligada": ("Play a sound when the recording is off",
                                                         "Reproducir un sonido cuando la grabación esté apagada"),
    "Avisos do chefe: propriedade, tamanho e mecânicas (5 s)": (
        "Boss alerts: property, size and mechanics (5 s)", "Avisos del jefe: propiedad, tamaño y mecánicas (5 s)"),
    "%s: Dor Máxima ativa, segure os golpes grandes": ("%s: Dor Máxima is on, hold the big hits",
                                                       "%s: Dor Máxima activa, guarda los golpes grandes"),
    "%s: Dor Máxima acabou": ("%s: Dor Máxima ended", "%s: Dor Máxima terminó"),
    "%s: modo defesa, o dano quase não entra": ("%s: defense mode, damage barely goes in",
                                               "%s: modo defensa, el daño casi no entra"),
    "%s: a defesa caiu, 5 s de dano total": ("%s: defense is down, 5 s of full damage",
                                            "%s: la defensa cayó, 5 s de daño total"),
    "%s: Aliviar muito alto, %d almas ativas": ("%s: Relieve is very high, %d souls alive",
                                               "%s: Aliviar muy alto, %d almas activas"),
    "Aliviar muito alto": ("Relieve is very high", "Aliviar muy alto"),
    "%d almas ativas": ("%d souls alive", "%d almas activas"),
    "%d almas ativas ou mais": ("%d souls alive or more", "%d almas activas o más"),
    "O chefe está levando %d%% a menos de dano": ("The boss is taking %d%% less damage",
                                                  "El jefe está recibiendo %d%% menos de daño"),
    "Dor Máxima ativa": ("Dor Máxima is on", "Dor Máxima activa"),
    "Dor Máxima acabou": ("Dor Máxima ended", "Dor Máxima terminó"),
    "modo defesa": ("defense mode", "modo defensa"),
    "a defesa caiu": ("defense is down", "la defensa cayó"),
    "Segure os golpes grandes": ("Hold the big hits", "Guarda los golpes grandes"),
    "Ela devolve parte de cada golpe": ("It sends part of every hit back", "Devuelve parte de cada golpe"),
    "Pode soltar os golpes grandes": ("Big hits are safe again", "Ya puedes soltar los golpes grandes"),
    "O dano quase não entra (99%)": ("Damage barely goes in (99%)", "El daño casi no entra (99%)"),
    "5 s de dano total: solte tudo": ("5 s of full damage: unload everything", "5 s de daño total: suelta todo"),
    "Golpe acima de %s te mata agora": ("A hit above %s kills you right now",
                                        "Un golpe por encima de %s te mata ahora"),
    "Falta éter verde para a defesa cair": ("Green ether is needed for the defense to drop",
                                            "Falta éter verde para que caiga la defensa"),
    # 1.5.0: Oposição no Dedo Duro
    "Oposição Solar": ("Solar Opposition", "Oposición Solar"),
    "Oposição Lunar": ("Lunar Opposition", "Oposición Lunar"),
    "Oposição Estelar": ("Stellar Opposition", "Oposición Estelar"),
    "Oposição errada": ("Wrong Opposition", "Oposición equivocada"),
    "Oposição esquecida": ("Opposition forgotten", "Oposición olvidada"),
    "usou %s no chefe, que é %s: a certa é a %s": ("used %s on the boss, which is %s: the right one is %s",
                                                  "usó %s en el jefe, que es %s: la correcta es %s"),
    "bateu no chefe (%s) sem marcar com a %s": ("hit the boss (%s) without marking it with %s",
                                               "pegó al jefe (%s) sin marcarlo con %s"),
    "a última dele foi em %s": ("their last one went on %s", "la última fue en %s"),
    "a gravação começou em cima da luta: a marca pode ter sido feita antes": (
        "the recording started right at the fight: the mark may have been set before",
        "la grabación empezó encima de la pelea: la marca pudo hacerse antes"),
    ", que caiu em %s": (", which landed on %s", ", que cayó sobre %s"),
    "em cima de %s": ("on top of %s", "encima de %s"),
    "%s apagou áreas do grupo": ("%s erased the party's ground areas", "%s borró áreas del grupo"),
    "%d vez(es) · levou %s · em \"Quem\", em cima de quem caiu": (
        "%d time(s) · took %s · \"Who\" shows on whom it landed",
        "%d vez (veces) · se llevó %s · en \"Quién\", encima de quién cayó"),
    "de %s": ("from %s", "de %s"),
    "provavelmente de %s": ("probably from %s", "probablemente de %s"),
    "Dano: cada golpe, que acertou ou errou. Outras skills: o que foi usado sem causar dano (buffs, curas, debuffs) "
    "e as conjurações.": (
        "Damage: every hit, landed or missed. Other skills: what was used without dealing damage (buffs, heals, "
        "debuffs) and the casts.",
        "Daño: cada golpe, acertado o fallado. Otras habilidades: lo que se usó sin causar daño (buffs, curas, "
        "debuffs) y los lanzamientos."),
    "Equipamentos": ("Equipment", "Equipos"),
    "Cartas": ("Cards", "Cartas"),
    "Cartas de MVP": ("MVP cards", "Cartas de MVP"),
    "Refino, grau e reforma": ("Refine, grade and reform", "Refinamiento, grado y reforma"),
    "Alquimia e culinária": ("Alchemy and cooking", "Alquimia y cocina"),
    "Episódios 17 em diante": ("Episode 17 onward", "Episodios 17 en adelante"),
    " (sem dano)": (" (no damage)", " (sin daño)"),
    "Buffs de %s na luta — %% do tempo em combate, vivo (%s)": (
        "%s's buffs in the fight — %% of combat time alive (%s)",
        "Buffs de %s en la pelea — %% del tiempo en combate, vivo (%s)"),
    "Gráfico:": ("Chart:", "Gráfico:"),
    "Quanto cada efeito rendeu": ("How much each effect added", "Cuánto aportó cada efecto"),
    "Dano creditado a cada jogador": ("Damage credited to each player", "Daño atribuido a cada jugador"),
    "Creditado = a parte do dano que é do próprio jogador (os golpes dele sem os efeitos dos outros) mais o que os "
    "efeitos que ele pôs renderam nos golpes de todos: Cometa, Pólen, Garra Sombria, Avanço Sísmico, Lex Aeterna... "
    "Quando vários efeitos valem no mesmo golpe, o ganho é dividido entre eles, então tudo soma 100%. Os talismãs e a "
    "Reencarnação do Asceta das Almas, Competentia, Religio, Benedictum e o Anel dos Nibelungos só contam nos golpes de "
    "quem gravou: dos outros o jogo não mostra atributos nem equipamentos. Presens Acies, Argutus, Bênção e Agilidade "
    "ficam de fora. É estimativa, e só conta o que aparece no replay.": (
        "Credited = the player's own share of the damage (their hits without the others' effects) plus what the "
        "effects they applied added to everyone's hits: Comet, Pólen, Garra Sombria, Avanço Sísmico, Lex Aeterna... "
        "When several effects count on the same hit, the gain is split between them, so everything adds up to 100%. "
        "The Asceta's talismans and Reencarnação das Almas, Competentia, Religio, Benedictum and the Ring of "
        "Nibelungen only count on the recorder's hits: the game doesn't show the others' stats or gear. Presens Acies, "
        "Argutus, Blessing and Agility are left out. It's an estimate, and only what shows up in the replay counts.",
        "Atribuido = la parte del daño que es del propio jugador (sus golpes sin los efectos de los demás) más lo que "
        "los efectos que puso rindieron en los golpes de todos: Cometa, Pólen, Garra Sombria, Avanço Sísmico, Lex "
        "Aeterna... Cuando varios efectos valen en el mismo golpe, la ganancia se reparte entre ellos, así que todo "
        "suma 100%. Los talismanes y la Reencarnação das Almas del Asceta, Competentia, Religio, Benedictum y "
        "el Anillo de los Nibelungos solo cuentan en los golpes de quien grabó: de los demás el juego no muestra "
        "atributos ni equipo. Presens Acies, Argutus, Bendición y Agilidad quedan fuera. Es una estimación, y solo "
        "cuenta lo que aparece en el replay."),
    "P.ATQ e S.ATQM +10 por nível, pelo P.ATQ ou S.ATQM na hora do golpe (só nos golpes de quem gravou)": (
        "P.ATK and S.MATK +10 per level, from P.ATK or S.MATK at the moment of the hit (recorder's hits only)",
        "P.ATQ y S.ATQM +10 por nivel, según el P.ATQ o S.ATQM en el momento del golpe (solo en los golpes de quien "
        "grabó)"),
    "FEI +2 por nível, ou mais com o C.Mais do Cardeal: ATQM e S.ATQM no dano mágico (só nos golpes de quem gravou; sem "
    "contar o que o FEI soma na fórmula da habilidade)": (
        "SPL +2 per level, or more with the Cardinal's H.Plus: MATK and S.MATK on magic damage (recorder's hits only; "
        "what SPL adds inside the skill's own formula is not counted)",
        "SPL +2 por nivel, o más con el H.Plus del Cardenal: ATQM y S.ATQM en el daño mágico (solo en los golpes de "
        "quien grabó; sin contar lo que el SPL suma en la fórmula de la habilidad)"),
    "POD, CRV e CON +2 por nível, ou mais com o C.Mais do Cardeal: ATQ, P.ATQ e T.CRIT, e S.ATQM no dano mágico (só nos "
    "golpes de quem gravou; sem contar o que o POD soma na fórmula da habilidade)": (
        "POW, CRT and CON +2 per level, or more with the Cardinal's H.Plus: ATK, P.ATK and C.Rate, and S.MATK on magic "
        "damage (recorder's hits only; what POW adds inside the skill's own formula is not counted)",
        "POW, CRT y CON +2 por nivel, o más con el H.Plus del Cardenal: ATQ, P.ATQ y C.Rate, y S.ATQM en el daño mágico "
        "(solo en los golpes de quien grabó; sin contar lo que el POW suma en la fórmula de la habilidad)"),
    "Nenhuma luta contra chefe no recorte.": ("No boss fight in the range.", "Ninguna pelea contra jefe en el recorte."),
    "(quem pôs não aparece)": ("(applier not in the replay)", "(quien lo puso no aparece)"),
    "próprio %s": ("own %s", "propio %s"),
    "cor do jogador = dano próprio": ("player color = own damage", "color del jugador = daño propio"),
    "%s do dano · %s · %s": ("%s of damage · %s · %s", "%s del daño · %s · %s"),
    "ativo %s": ("active %s", "activo %s"),
    "golpes dobrados: %d": ("hits doubled: %d", "golpes duplicados: %d"),
    "dobra o próximo golpe depois de cada uso (golpes dobrados: %d)": (
        "doubles the next hit after each use (hits doubled: %d)",
        "duplica el próximo golpe después de cada uso (golpes duplicados: %d)"),
}

# --- 1.7: gerenciador de cartões, testes lado a lado, monstros, impacto no DPS, simulador de XP, resumo
CATALOG.update({
    "Jogadores — o grupo inteiro (quem não deu dano também); dano de invocações e skills de chão conta para o dono": (
        "Players — the whole party (those who dealt no damage too); damage from summons and ground skills counts for the owner",
        "Jugadores — el grupo entero (también quien no hizo daño); el daño de invocaciones y skills de suelo cuenta para el dueño"),
    "ⓘ como é avaliado": (
        "ⓘ how it is judged",
        "ⓘ cómo se evalúa"),
    "Suporte e itens": (
        "Support and items",
        "Soporte y objetos"),
    "Simulador": (
        "Simulator",
        "Simulador"),
    "Crít.": (
        "Crit.",
        "Crít."),
    "Recebido": (
        "Taken",
        "Recibido"),
    "Suporte": (
        "Support",
        "Soporte"),
    "Itens": (
        "Items",
        "Objetos"),
    "Skill sem dano (buff, cura, debuff)": (
        "Skill with no damage (buff, heal, debuff)",
        "Skill sin daño (buff, cura, debuff)"),
    "Usos": (
        "Uses",
        "Usos"),
    "Item usado": (
        "Item used",
        "Objeto usado"),
    "Vezes": (
        "Times",
        "Veces"),
    "O replay não trouxe a lista de itens de quem gravou": (
        "The replay did not bring the recorder's item list",
        "El replay no trajo la lista de objetos de quien grabó"),
    "Os itens marcados valem:": (
        "Marked items apply:",
        "Los objetos marcados valen:"),
    "do grupo": (
        "in the party",
        "del grupo"),
    "fora do grupo": (
        "outside the party",
        "fuera del grupo"),
    "Propriedade": (
        "Property",
        "Propiedad"),
    "%d morte(s)": (
        "%d death(s)",
        "%d muerte(s)"),
    "Itens com aviso de %s (%d):": (
        "Items with an alert for %s (%d):",
        "Objetos con aviso de %s (%d):"),
    "Nenhum item com aviso para %s ainda.": (
        "No item with an alert for %s yet.",
        "Ningún objeto con aviso para %s todavía."),
    "acabou": (
        "ended",
        "terminó"),
    "em mim": (
        "on me",
        "en mí"),
    "no alvo": (
        "on the target",
        "en el objetivo"),
    "de qualquer um": (
        "from anyone",
        "de cualquiera"),
    "há %d s": (
        "for %d s",
        "hace %d s"),
    "há %d:%02d": (
        "for %d:%02d",
        "hace %d:%02d"),
    "Atacou muito antes dos outros DPS": (
        "Attacked well before the other DPS",
        "Atacó mucho antes que los otros DPS"),
    "golpe de %s ou mais (%s do HP) mais de %s antes do golpe forte seguinte dos outros DPS vivos; até %s antes é atenção, mais que isso é grave": (
        "hit of %s or more (%s of HP) more than %s before the next strong hit from the other living DPS; up to %s before is a warning, more than that is serious",
        "golpe de %s o más (%s del HP) más de %s antes del siguiente golpe fuerte de los otros DPS vivos; hasta %s antes es atención, más que eso es grave"),
    "%s %s antes": (
        "%s %s early",
        "%s %s antes"),
    "%s (%s antes)": (
        "%s (%s early)",
        "%s (%s antes)"),
    "Efeito acompanhado · botão direito: parar de acompanhar": (
        "Tracked effect · right-click: stop tracking",
        "Efecto seguido · clic derecho: dejar de seguir"),
    "Cartões e efeitos acompanhados…": (
        "Cards and tracked effects…",
        "Tarjetas y efectos seguidos…"),
    "Parar de acompanhar %s": (
        "Stop tracking %s",
        "Dejar de seguir %s"),
    "conjuração de %s %d → %d ms": (
        "cast of %s %d → %d ms",
        "conjuración de %s %d → %d ms"),
    "ASPD %s → %s": (
        "ASPD %s → %s",
        "ASPD %s → %s"),
    "ganhou %s": (
        "gained %s",
        "ganó %s"),
    "perdeu %s": (
        "lost %s",
        "perdió %s"),
    "instantânea": (
        "instant",
        "instantánea"),
    "Golpes por segundo": (
        "Hits per second",
        "Golpes por segundo"),
    "Críticos": (
        "Crits",
        "Críticos"),
    "Atributos (média na luta)": (
        "Stats (fight average)",
        "Atributos (promedio en la pelea)"),
    "Conjuração e recarga": (
        "Cast and cooldown",
        "Conjuración y recarga"),
    "Skills (dano)": (
        "Skills (damage)",
        "Skills (daño)"),
    "Buffs (tempo ativo)": (
        "Buffs (uptime)",
        "Buffs (tiempo activo)"),
    "Itens usados": (
        "Items used",
        "Objetos usados"),
    "Pós-conjuração": (
        "After-cast delay",
        "Post-conjuración"),
    "Redução da pós-conjuração": (
        "After-cast delay reduction",
        "Reducción de la post-conjuración"),
    "Tentativas com a skill em recarga": (
        "Attempts while the skill was on cooldown",
        "Intentos con la skill en recarga"),
    "%s · conjuração": (
        "%s · cast",
        "%s · conjuración"),
    "%s · recarga": (
        "%s · cooldown",
        "%s · recarga"),
    "Cartões do programa": (
        "Built-in cards",
        "Tarjetas del programa"),
    "O que o widget já mostra sozinho. Tudo vem ligado; desmarque o que não quiser ver. Passe o mouse num cartão para ver a prévia.": (
        "What the widget already shows by itself. Everything starts on; untick what you don't want to see. Hover a card to see its preview.",
        "Lo que el widget ya muestra solo. Todo viene activado; desmarca lo que no quieras ver. Pasa el ratón por una tarjeta para ver la vista previa."),
    "Gravando": (
        "Recording",
        "Grabando"),
    "Prévia: %s": (
        "Preview: %s",
        "Vista previa: %s"),
    "Prévia: %s (desmarcada)": (
        "Preview: %s (unticked)",
        "Vista previa: %s (desmarcada)"),
    "Prévia: contadores (exemplo)": (
        "Preview: timers (example)",
        "Vista previa: contadores (ejemplo)"),
    "Prévia: contadores dos efeitos acompanhados": (
        "Preview: timers of the tracked effects",
        "Vista previa: contadores de los efectos seguidos"),
    "Efeitos acompanhados no widget": (
        "Effects tracked on the widget",
        "Efectos seguidos en el widget"),
    "Enquanto um efeito da lista está ativo, o widget mostra um contador no pé das linhas: o tempo que falta quando o jogo manda a duração (os debuffs no chefe vêm com ela) ou há quanto tempo está ativo. Só durante a gravação.": (
        "While an effect on the list is active, the widget shows a timer at the bottom of the rows: the time left when the game sends the duration (debuffs on the boss come with it) or how long it has been active. Only while recording.",
        "Mientras un efecto de la lista está activo, el widget muestra un contador al pie de las líneas: el tiempo que falta cuando el juego envía la duración (los debuffs en el jefe vienen con ella) o hace cuánto está activo. Solo durante la grabación."),
    "Cartões": (
        "Cards",
        "Tarjetas"),
    "Enquanto um efeito da lista está ativo, o widget mostra um contador no pé das linhas: o tempo que falta quando o jogo manda a duração (os debuffs no chefe vêm com ela) ou há quanto tempo está ativo. Só durante a gravação. Cada efeito aparece como você escolher em \"Aparece como\": contador (um cartão o cobre enquanto aparece), faixa fixa (até 2; com um cartão aberto vai para a direita do DPS) ou cartão (fica enquanto o efeito durar).": (
        "While an effect on the list is active, the widget shows a timer at the bottom of the rows: the time left when the game sends the duration (debuffs on the boss come with it) or how long it has been active. Only while recording. Each effect shows the way you pick in \"Shows as\": timer (a card covers it while it shows), pinned strip (up to 2; with a card open it moves to the right of the DPS) or card (stays while the effect lasts).",
        "Mientras un efecto de la lista está activo, el widget muestra un contador al pie de las líneas: el tiempo que falta cuando el juego envía la duración (los debuffs en el jefe vienen con ella) o hace cuánto está activo. Solo durante la grabación. Cada efecto aparece como elijas en \"Aparece como\": contador (una tarjeta lo cubre mientras aparece), franja fija (hasta 2; con una tarjeta abierta pasa a la derecha del DPS) o tarjeta (queda mientras dure el efecto)."),
    "Aparece como:": (
        "Shows as:",
        "Aparece como:"),
    "cartão": (
        "card",
        "tarjeta"),
    "Prévia: os efeitos acompanhados": (
        "Preview: the tracked effects",
        "Vista previa: los efectos seguidos"),
    "Contador no pé das linhas": (
        "Timer at the bottom of the rows",
        "Contador al pie de las líneas"),
    "Fixado na faixa fixa (à vista com um cartão aberto)": (
        "Pinned to the pinned strip (visible with a card open)",
        "Fijado en la franja fija (a la vista con una tarjeta abierta)"),
    "Cartão enquanto durar": (
        "Card while it lasts",
        "Tarjeta mientras dure"),
    "Mostrar %s como": (
        "Show %s as",
        "Mostrar %s como"),
    "Efeito acompanhado · botão direito: como mostrar ou parar de acompanhar": (
        "Tracked effect · right-click: how to show it or stop tracking",
        "Efecto seguido · clic derecho: cómo mostrarlo o dejar de seguir"),
    "Clique: fechar até o efeito acabar · botão direito: como mostrar": (
        "Click: close until the effect ends · right-click: how to show it",
        "Clic: cerrar hasta que el efecto termine · clic derecho: cómo mostrarlo"),
    "Fixar / desafixar": (
        "Pin / unpin",
        "Fijar / desfijar"),
    "Onde aparece": (
        "Where it shows",
        "Dónde aparece"),
    "faixa fixa": (
        "pinned strip",
        "franja fija"),
    "contador": (
        "timer",
        "contador"),
    "Fixar na faixa fixa (fica à vista com um cartão aberto)": (
        "Pin to the pinned strip (stays visible with a card open)",
        "Fijar en la franja fija (queda a la vista con una tarjeta abierta)"),
    "Efeito: %s": (
        "Effect: %s",
        "Efecto: %s"),
    "Piscar \"acabou\"": (
        "Flash \"ended\"",
        "Parpadear \"terminó\""),
    "Som quando acabar": (
        "Sound when it ends",
        "Sonido cuando termine"),
    "Qual som: %s": ("Which sound: %s", "Qué sonido: %s"),
    "Enquanto um efeito da lista está ativo, o widget mostra o tempo que falta (ou há quanto tempo está ativo), só durante a gravação. Escolha um efeito em Acompanhando para mudar como ele aparece, o temporizador e o som.": (
        "While an effect on the list is active, the widget shows the time left (or how long it has been active), only while recording. Pick an effect under Tracking to change how it shows, its timer and its sound.",
        "Mientras un efecto de la lista está activo, el widget muestra el tiempo que falta (o hace cuánto está activo), solo durante la grabación. Elige un efecto en Siguiendo para cambiar cómo aparece, el temporizador y el sonido."),
    "Onde olhar:": ("Where to look:", "Dónde mirar:"),
    "Tocar som:": ("Play sound:", "Tocar sonido:"),
    "Segundos antes:": ("Seconds before:", "Segundos antes:"),
    "Escolha um efeito na lista acima para mudar as opções dele.": (
        "Pick an effect in the list above to change its options.",
        "Elige un efecto en la lista de arriba para cambiar sus opciones."),
    "Opções de %s": ("Options for %s", "Opciones de %s"),
    "Ouvir": ("Listen", "Escuchar"),
    "Sino": ("Bell", "Campana"),
    "Bipe": ("Beep", "Bip"),
    "Bipe duplo": ("Double beep", "Bip doble"),
    "Bipe triplo": ("Triple beep", "Bip triple"),
    "Ding-dong": ("Ding-dong", "Din-don"),
    "Subindo": ("Rising", "Subiendo"),
    "Descendo": ("Falling", "Bajando"),
    "Moeda": ("Coin", "Moneda"),
    "Harpa": ("Harp", "Arpa"),
    "Gota": ("Drop", "Gota"),
    "Pulo": ("Jump", "Salto"),
    "Sirene": ("Siren", "Sirena"),
    "Alarme": ("Alarm", "Alarma"),
    "Trinado": ("Trill", "Trino"),
    "Sonar": ("Sonar", "Sonar"),
    "Tambor": ("Drum", "Tambor"),
    "Estalo": ("Click", "Chasquido"),
    "Som quando acabar (padrão)": (
        "Sound when it ends (default)",
        "Sonido al terminar (por defecto)"),
    "sem som": ("no sound", "sin sonido"),
    "ao começar": ("when it starts", "al empezar"),
    "ao acabar": ("when it ends", "al terminar"),
    "antes de acabar": ("before it ends", "antes de terminar"),
    "%d s antes de acabar": ("%d s before it ends", "%d s antes de terminar"),
    "do jogo": ("from the game", "del juego"),
    "padrão da aba": ("tab default", "predeterminado"),
    "Temporizador": ("Timer", "Temporizador"),
    "Temporizador:": ("Timer:", "Temporizador:"),
    "Som": ("Sound", "Sonido"),
    "Som:": ("Sound:", "Sonido:"),
    "Som: %s": ("Sound: %s", "Sonido: %s"),
    "Temporizador: %s": ("Timer: %s", "Temporizador: %s"),
    "Padrão da aba Cartões (%s)": ("Cards tab default (%s)", "Predeterminado de la pestaña Tarjetas (%s)"),
    "Quantos segundos antes": ("How many seconds before", "Cuántos segundos antes"),
    "Tom": ("Tone", "Tono"),
    "A duração que o jogo manda": ("The duration the game sends", "La duración que envía el juego"),
    "Outro…": ("Other…", "Otro…"),
    "Quantos segundos o contador de %s conta?": ("How many seconds should the %s timer count?",
                                                 "¿Cuántos segundos cuenta el contador de %s?"),
    "Sugestões:": (
        "Suggestions:",
        "Sugerencias:"),
    "Buscar:": (
        "Search:",
        "Buscar:"),
    "Onde olhar": (
        "Where to look",
        "Dónde mirar"),
    "Mostrar até": (
        "Show up to",
        "Mostrar hasta"),
    "contadores": (
        "timers",
        "contadores"),
    "Acompanhando: nada ainda (escolha acima)": (
        "Tracking: nothing yet (pick above)",
        "Siguiendo: nada todavía (elige arriba)"),
    "Acompanhar": (
        "Track",
        "Seguir"),
    "Remover": (
        "Remove",
        "Quitar"),
    "Trocar onde olhar": (
        "Change where to look",
        "Cambiar dónde mirar"),
    "Acompanhando (%d)": (
        "Tracking (%d)",
        "Siguiendo (%d)"),
    "DPS do jogador com o efeito ativo e sem ele, só no tempo em que estava batendo e só dentro da mesma luta. É o que foi medido, não a prova da causa: um buff que entra junto com outro leva a fama dos dois. \"Pela fórmula\" é a estimativa da aba Buffs e Debuffs, quando existe.": (
        "The player's DPS with the effect active and without it, only while attacking and only within the same fight. It is what was measured, not proof of the cause: a buff that comes in together with another takes the credit for both. \"By formula\" is the estimate from the Buffs and Debuffs tab, when there is one.",
        "DPS del jugador con el efecto activo y sin él, solo en el tiempo en que estaba pegando y solo dentro de la misma pelea. Es lo que se midió, no la prueba de la causa: un buff que entra junto con otro se lleva la fama de los dos. \"Por la fórmula\" es la estimación de la pestaña Buffs y Debuffs, cuando existe."),
    "Impacto dos efeitos": (
        "Impact of the effects",
        "Impacto de los efectos"),
    "Momentos": (
        "Moments",
        "Momentos"),
    "Cada vez que um efeito entrou ou saiu, ou que a ASPD ou a conjuração mudou, com o DPS dos %d s antes e dos %d s depois. Verde: o DPS subiu %d%% ou mais; vermelho: caiu %d%% ou mais.": (
        "Each time an effect came in or went out, or the ASPD or the cast time changed, with the DPS of the %d s before and the %d s after. Green: DPS went up %d%% or more; red: it dropped %d%% or more.",
        "Cada vez que un efecto entró o salió, o que la ASPD o la conjuración cambió, con el DPS de los %d s antes y de los %d s después. Verde: el DPS subió %d%% o más; rojo: cayó %d%% o más."),
    "Trecho e fases": (
        "Stretch and phases",
        "Tramo y fases"),
    "DPS com": (
        "DPS with",
        "DPS con"),
    "DPS sem": (
        "DPS without",
        "DPS sin"),
    "Pela fórmula": (
        "By formula",
        "Por la fórmula"),
    "Entrou / saiu": (
        "In / out",
        "Entró / salió"),
    "O que mudou": (
        "What changed",
        "Qué cambió"),
    "DPS antes": (
        "DPS before",
        "DPS antes"),
    "DPS depois": (
        "DPS after",
        "DPS después"),
    "ASPD %s–%s": (
        "ASPD %s–%s",
        "ASPD %s–%s"),
    "ASPD %s": (
        "ASPD %s",
        "ASPD %s"),
    "sempre ativo": (
        "always active",
        "siempre activo"),
    "Monstros atacados": (
        "Monsters attacked",
        "Monstruos atacados"),
    "Habilidades que ele usou": (
        "Skills it used",
        "Habilidades que usó"),
    "não morreu no recorte": (
        "did not die in the range",
        "no murió en el recorte"),
    "golpe final": (
        "killing blow",
        "golpe final"),
    "não acertou ninguém": (
        "hit nobody",
        "no acertó a nadie"),
    "Abate": (
        "Kill",
        "Baja"),
    "Tempo até o abate": (
        "Time to kill",
        "Tiempo hasta la baja"),
    "Dano causado": (
        "Damage dealt",
        "Daño causado"),
    "Jogadores mortos": (
        "Players killed",
        "Jugadores muertos"),
    "Quem mais apanhou": (
        "Who took the most",
        "Quién recibió más"),
    "Com dano e de suporte/debuff.   Em quem:": (
        "With damage and support/debuff.   On whom:",
        "Con daño y de soporte/debuff.   En quién:"),
    "%d golpes em %d jogadores": (
        "%d hits on %d players",
        "%d golpes en %d jugadores"),
    "%s · mais de %s": (
        "%s · mostly from %s",
        "%s · sobre todo de %s"),
    "O que o grupo fez nele": (
        "What the party did to it",
        "Lo que el grupo le hizo"),
    "O que ele fez": (
        "What it did",
        "Lo que hizo"),
    "Sem itens neste grupo.": (
        "No items in this group.",
        "Sin objetos en este grupo."),
    "carregando…": (
        "loading…",
        "cargando…"),
    "Nada a apontar aqui.": (
        "Nothing to point out here.",
        "Nada que señalar aquí."),
    "%d opções": (
        "%d options",
        "%d opciones"),
    "Cartas e encantamentos": (
        "Cards and enchants",
        "Cartas y encantamientos"),
    "sem desenho": (
        "no sprite",
        "sin dibujo"),
    "Sobrevivência e ritmo": (
        "Survival and pace",
        "Supervivencia y ritmo"),
    "XP e drops": (
        "XP and drops",
        "XP y drops"),
    "Chefes do recorte": (
        "Bosses in the range",
        "Jefes del recorte"),
    "no tempo batendo": (
        "while attacking",
        "en el tiempo pegando"),
    "mapa %s": (
        "map %s",
        "mapa %s"),
    "%s gravados": (
        "%s recorded",
        "%s grabados"),
    "%s em combate": (
        "%s in combat",
        "%s en combate"),
    "%d jogadores": (
        "%d players",
        "%d jugadores"),
    "%s críticos": (
        "%s crits",
        "%s críticos"),
    "a última: %s": (
        "the last one: %s",
        "la última: %s"),
    "nenhum à vista": (
        "none in sight",
        "ninguno a la vista"),
    "nenhuma skill com pós-conjuração": (
        "no skill with after-cast delay",
        "ninguna skill con post-conjuración"),
    "tentativas antes de a skill voltar": (
        "attempts before the skill was back",
        "intentos antes de que la skill volviera"),
    "nenhum no recorte": (
        "none in the range",
        "ninguno en el recorte"),
    "Conjuração": (
        "Cast time",
        "Conjuración"),
    "Skill em recarga": (
        "Skill on cooldown",
        "Skill en recarga"),
    "Abates do grupo": (
        "Party kills",
        "Bajas del grupo"),
    "Itens pegos": (
        "Items picked up",
        "Objetos recogidos"),
    "Chefe": (
        "Boss",
        "Jefe"),
    "Resultado": (
        "Result",
        "Resultado"),
    "Sua parte": (
        "Your share",
        "Tu parte"),
    "Seu DPS": (
        "Your DPS",
        "Tu DPS"),
    "Mortes do grupo": (
        "Party deaths",
        "Muertes del grupo"),
    "%d luta(s) contra chefe": (
        "%d boss fight(s)",
        "%d pelea(s) contra jefe"),
    "armadilha do mapa": (
        "map trap",
        "trampa del mapa"),
    "de %s a %s no recorte": (
        "from %s to %s in the range",
        "de %s a %s en el recorte"),
    "média no recorte": (
        "average in the range",
        "promedio en el recorte"),
    "o replay não trouxe": (
        "not in the replay",
        "el replay no lo trajo"),
    "%s · %d usos": (
        "%s · %d uses",
        "%s · %d usos"),
    "%d ms de base · -%d%%": (
        "%d ms base · -%d%%",
        "%d ms de base · -%d%%"),
    "do nível · %s": (
        "of the level · %s",
        "del nivel · %s"),
    "%d itens diferentes · %s": (
        "%d different items · %s",
        "%d objetos distintos · %s"),
    "Chefes do recorte: nenhuma luta contra chefe": (
        "Bosses in the range: no boss fight",
        "Jefes del recorte: ninguna pelea contra jefe"),
    "sem golpe visível": (
        "no visible hit",
        "sin golpe visible"),
    "%d interrompidas": (
        "%d interrupted",
        "%d interrumpidas"),
    "%d erros": (
        "%d misses",
        "%d fallos"),
    "Teste A": (
        "Test A",
        "Prueba A"),
    "Teste B": (
        "Test B",
        "Prueba B"),
    "%d teste(s). As lutas contra bonecos de treino são salvas sozinhas; qualquer outra (inclusive de replays de outras pessoas) dá para salvar no botão. Escolha um teste de cada lado para comparar.": (
        "%d test(s). Fights against training dummies are saved by themselves; any other (including from other people's replays) can be saved with the button. Pick one test on each side to compare.",
        "%d prueba(s). Las peleas contra muñecos de entrenamiento se guardan solas; cualquier otra (incluso de replays de otras personas) se puede guardar con el botón. Elige una prueba de cada lado para comparar."),
    "%d teste(s). Há uma luta contra o boneco esperando para ser salva: o teste aparece sozinho quando ela termina (%d s sem golpes, ou 15 s depois de a gravação parar).": (
        "%d test(s). A fight against the dummy is waiting to be saved: the test shows up by itself when it ends (%d s without hits, or 15 s after the recording stops).",
        "%d prueba(s). Hay una pelea contra el muñeco esperando para guardarse: la prueba aparece sola cuando termina (%d s sin golpes, o 15 s después de parar la grabación)."),
    "Teste": (
        "Test",
        "Prueba"),
    "Nenhum teste escolhido": (
        "No test picked",
        "Ninguna prueba elegida"),
    "Salve ou escolha um teste para comparar": (
        "Save or pick a test to compare",
        "Guarda o elige una prueba para comparar"),
    "Como teria sido a XP deste recorte mudando algum bônus. Tudo começa em \"Como foi\": cada bônus vale como valeu na gravação, e o simulado é igual ao que foi. Mude só o que quiser testar; os abates são os mesmos.": (
        "What the XP of this range would have been with a bonus changed. Everything starts at \"As it was\": each bonus counts the way it did in the recording, and the simulated result equals the real one. Change only what you want to test; the kills are the same.",
        "Cómo habría sido la XP de este recorte cambiando algún bono. Todo empieza en \"Como fue\": cada bono vale como valió en la grabación, y lo simulado es igual a lo que fue. Cambia solo lo que quieras probar; las bajas son las mismas."),
    "Bônus": (
        "Bonus",
        "Bono"),
    "Como foi neste recorte": (
        "How it was in this range",
        "Cómo fue en este recorte"),
    "No simulador": (
        "In the simulator",
        "En el simulador"),
    "O tempo todo": (
        "The whole time",
        "Todo el tiempo"),
    "Desligado": (
        "Off",
        "Apagado"),
    "Milagre": (
        "Miracle",
        "Milagro"),
    "Resetar simulador": (
        "Reset simulator",
        "Reiniciar simulador"),
    "fora da conta (desmarcado na lista de bônus)": (
        "not counted (unticked in the bonus list)",
        "fuera de la cuenta (desmarcado en la lista de bonos)"),
    "marcado: +%g%%": (
        "ticked: +%g%%",
        "marcado: +%g%%"),
    "não esteve ativo": (
        "was not active",
        "no estuvo activo"),
    "ativo por %s (%s do recorte)": (
        "active for %s (%s of the range)",
        "activo por %s (%s del recorte)"),
    "Tudo como foi. Mude algum bônus acima para simular.": (
        "Everything as it was. Change a bonus above to simulate.",
        "Todo como fue. Cambia algún bono arriba para simular."),
    "Com estes bônus a XP seria a mesma.": (
        "With these bonuses the XP would be the same.",
        "Con estos bonos la XP sería la misma."),
    "Com estes bônus: %s de XP (%s a mais no recorte).": (
        "With these bonuses: %s XP (%s more in the range).",
        "Con estos bonos: %s de XP (%s más en el recorte)."),
    "Como foi": (
        "As it was",
        "Como fue"),
    "Simulado": (
        "Simulated",
        "Simulado"),
    "XP no recorte": (
        "XP in the range",
        "XP en el recorte"),
    "Um nível inteiro no ritmo do recorte": (
        "A whole level at this range's pace",
        "Un nivel entero al ritmo del recorte"),
    "Até o próximo nível (ritmo dos últimos 10 min)": (
        "To the next level (pace of the last 10 min)",
        "Hasta el próximo nivel (ritmo de los últimos 10 min)"),
    "Sem abates com XP conhecida neste recorte.": (
        "No kills with known XP in this range.",
        "Sin bajas con XP conocida en este recorte."),
    "Com estes bônus: %s de XP (%s a menos no recorte).": (
        "With these bonuses: %s XP (%s less in the range).",
        "Con estos bonos: %s de XP (%s menos en el recorte)."),
    "Resumo da morte": (
        "Death recap",
        "Resumen de la muerte"),
    "Chefe trocou de propriedade ou ficou imune": (
        "Boss changed property or became immune",
        "El jefe cambió de propiedad o se volvió inmune"),
    "Chefe mudou de tamanho": (
        "Boss changed size",
        "El jefe cambió de tamaño"),
    "Dor Máxima ligou ou acabou": (
        "Max Pain turned on or ended",
        "Dolor Máximo se activó o terminó"),
    "Modo defesa (Aquila)": (
        "Defense mode (Aquila)",
        "Modo defensa (Aquila)"),
    "Aliviar muito alto (Betelgeuse)": (
        "Relieve very high (Betelgeuse)",
        "Aliviar muy alto (Betelgeuse)"),
    "A defesa caiu (Aquila)": (
        "The defense dropped (Aquila)",
        "La defensa cayó (Aquila)"),
    "Resumo da luta contra chefe": (
        "Boss fight summary",
        "Resumen de la pelea contra jefe"),
    "Item marcado caiu": (
        "Marked item dropped",
        "Cayó un objeto marcado"),
    "Buff importante acabou": (
        "Important buff ended",
        "Terminó un buff importante"),
    "Morte com overkill": (
        "Death with overkill",
        "Muerte con overkill"),
    "HP baixo com a União": (
        "Low HP with the Union",
        "HP bajo con la Unión"),
    "Jogo aberto sem gravar": (
        "Game open and not recording",
        "Juego abierto sin grabar"),
    "Quando você morre: o golpe que matou e o que veio antes, por 10 s": (
        "When you die: the hit that killed you and what came before, for 10 s",
        "Cuando mueres: el golpe que te mató y lo que vino antes, por 10 s"),
    "Com o que bater e o que evitar, por 5 s": (
        "What to hit with and what to avoid, for 5 s",
        "Con qué pegar y qué evitar, por 5 s"),
    "O tamanho novo e o de antes, por 5 s": (
        "The new size and the previous one, for 5 s",
        "El tamaño nuevo y el de antes, por 5 s"),
    "Segurar os golpes grandes enquanto ela devolve dano": (
        "Hold the big hits while it returns damage",
        "Guardar los golpes grandes mientras devuelve daño"),
    "O dano quase não entra até a defesa cair": (
        "Almost no damage gets in until the defense drops",
        "El daño casi no entra hasta que la defensa cae"),
    "Almas ativas e a redução de dano do chefe": (
        "Active souls and the boss's damage reduction",
        "Almas activas y la reducción de daño del jefe"),
    "5 s de dano total": (
        "5 s of full damage",
        "5 s de daño total"),
    "No fim da luta: seu dano, o maior golpe, o MVP, o que caiu, as mortes e os erros graves": (
        "At the end of the fight: your damage, the biggest hit, the MVP, what dropped, the deaths and the serious "
        "mistakes",
        "Al final de la pelea: tu daño, el golpe más alto, el MVP, lo que cayó, las muertes y los errores graves"),
    "O cartão com o mapa e as coordenadas (o som é à parte)": (
        "The card with the map and coordinates (the sound is separate)",
        "La tarjeta con el mapa y las coordenadas (el sonido va aparte)"),
    "A faixa dourada quando o Milagre ativa": (
        "The golden band when the Miracle triggers",
        "La franja dorada cuando se activa el Milagro"),
    "Aviso no rodapé, no meio da luta": (
        "Footer alert, in the middle of the fight",
        "Aviso en el pie, en medio de la pelea"),
    "Aviso no rodapé": (
        "Footer alert",
        "Aviso en el pie"),
    "Aviso no rodapé (Mestre Taekwon)": (
        "Footer alert (Taekwon Master)",
        "Aviso en el pie (Maestro Taekwon)"),
    "Lembrete no rodapé": (
        "Footer reminder",
        "Recordatorio en el pie"),
    "Debuff no alvo": (
        "Debuff on the target",
        "Debuff en el objetivo"),
    "Buff de grupo": (
        "Party buff",
        "Buff de grupo"),
    "Buff de classe e outros": (
        "Class buff and others",
        "Buff de clase y otros"),
    "Efeito de chão": (
        "Ground effect",
        "Efecto de suelo"),
    "ASPD": (
        "ASPD",
        "ASPD"),
    "ATQ": (
        "ATK",
        "ATQ"),
    "ATQM": (
        "MATK",
        "ATQM"),
    "P.ATQ": (
        "P.ATK",
        "P.ATQ"),
    "S.ATQM": (
        "S.MATK",
        "S.ATQM"),
    "Precisão": (
        "HIT",
        "Precisión"),
    "Crítico": (
        "CRIT",
        "Crítico"),
    "T.CRIT": (
        "C.Rate",
        "C.Rate"),
    "Esquiva": (
        "FLEE",
        "Esquiva"),
    "DEF": (
        "DEF",
        "DEF"),
    "DEFM": (
        "MDEF",
        "DEFM"),
    "TEN": (
        "RES",
        "RES"),
    "TENM": (
        "MRES",
        "RESM"),
    "C.Mais": (
        "H.Plus",
        "H.Plus"),
    "SP máx.": (
        "Max SP",
        "SP máx."),
    "FOR": (
        "STR",
        "FUE"),
    "AGI": (
        "AGI",
        "AGI"),
    "VIT": (
        "VIT",
        "VIT"),
    "INT": (
        "INT",
        "INT"),
    "DES": (
        "DEX",
        "DES"),
    "SOR": (
        "LUK",
        "SUE"),
    "POD": (
        "POW",
        "POW"),
    "STA": (
        "STA",
        "STA"),
    "SAB": (
        "WIS",
        "WIS"),
    "FEI": (
        "SPL",
        "SPL"),
    "CON": (
        "CON",
        "CON"),
    "CRV": (
        "CRT",
        "CRT"),
    "Visual": (
        "Costume",
        "Visual"),
    "VIP": (
        "VIP",
        "VIP"),
    "Cetro do Coração Lunar": (
        "Lunar Heart Scepter",
        "Cetro del Corazón Lunar"),
    "Kafra Buff / Manual Kafra": (
        "Kafra Buff / Kafra Manual",
        "Kafra Buff / Manual Kafra"),
    "Manual de combate": (
        "Battle manual",
        "Manual de combate"),
    "Itens de XP": (
        "XP items",
        "Objetos de XP"),
    "em todos os personagens": (
        "on every character",
        "en todos los personajes"),
    "só neste personagem": (
        "only on this character",
        "solo en este personaje"),
    "só até fechar o programa": (
        "only until the program closes",
        "solo hasta cerrar el programa"),
    "Todos os tipos": (
        "All types",
        "Todos los tipos"),
    "GRAVE": (
        "SERIOUS",
        "GRAVE"),
    "ATENÇÃO": (
        "WARNING",
        "ATENCIÓN"),
    "INFO": (
        "INFO",
        "INFO"),
    "Debuff no chefe": (
        "Debuff on the boss",
        "Debuff en el jefe"),
})

# Linha do tempo: cor pela força do golpe na lista; golpes acima de 5% e Lex que dobrou golpe forte na curva de HP
CATALOG.update({
    "%s do HP": ("%s of HP", "%s del HP"),
    "Força do golpe (% do HP do chefe):": ("Hit strength (% of the boss's HP):", "Fuerza del golpe (% del HP del jefe):"),
    "Golpes acima de %s do HP": ("Hits above %s of HP", "Golpes de más de %s del HP"),
    "%s que dobrou golpe forte": ("%s that doubled a strong hit", "%s que duplicó un golpe fuerte"),
})

# Dedo Duro: buff da classe de rajada (dura bem menos que a recarga, ex.: Despertar do Balaio de Gato)
CATALOG.update({
    "de rajada: dura %s e tem recarga de %d s, não fica ativo o tempo todo": (
        "burst buff: lasts %s with a %d s cooldown, it can't stay up all the time",
        "de ráfaga: dura %s y tiene %d s de recarga, no queda activo todo el tiempo"),
})

# Animista: crédito dos buffs que ele dá (estimativa da calculadora) e o alerta da Bênção da Natureza
CATALOG.update({
    "≈ +0,6% no dano (ATQ e ATQM +10%; estimativa da calculadora com uma build de Mestre Celestial)": (
        "≈ +0.6% damage (ATK and MATK +10%; calculator estimate with a Mestre Celestial build)",
        "≈ +0,6% de daño (ATQ y ATQM +10%; estimación de la calculadora con una build de Mestre Celestial)"),
    "ATQ e ATQM +100: para quem gravou, pelos atributos e equipamentos dele; para os outros, ≈ +4,6% (calculadora, "
    "build de Mestre Celestial)": (
        "ATK and MATK +100: for the recorder, from their stats and gear; for the others, ≈ +4.6% (calculator, Mestre "
        "Celestial build)",
        "ATQ y ATQM +100: para quien grabó, según sus atributos y equipo; para los demás, ≈ +4,6% (calculadora, build "
        "de Mestre Celestial)"),
    "P.ATQ +2 por nível, pelo P.ATQ na hora do golpe (só nos golpes de quem gravou)": (
        "P.ATK +2 per level, from the P.ATK at the moment of the hit (only on the recorder's hits)",
        "P.ATQ +2 por nivel, según el P.ATQ en el momento del golpe (solo en los golpes de quien grabó)"),
    "S.ATQM +2 por nível, pelo S.ATQM na hora do golpe (só nos golpes de quem gravou)": (
        "S.MATK +2 per level, from the S.MATK at the moment of the hit (only on the recorder's hits)",
        "S.ATQM +2 por nivel, según el S.ATQM en el momento del golpe (solo en los golpes de quien grabó)"),
    "+4% por nível contra Água, Vento, Terra, Fogo e Neutro, somado aos bônus dos equipamentos contra a propriedade (só "
    "nos golpes de quem gravou)": (
        "+4% per level against Water, Wind, Earth, Fire and Neutral, added to the gear's bonuses against the property "
        "(only on the recorder's hits)",
        "+4% por nivel contra Agua, Viento, Tierra, Fuego y Neutral, sumado a los bonus del equipo contra la propiedad "
        "(solo en los golpes de quien grabó)"),
    "até +25% no dano corpo a corpo, à distância e mágico, somado aos mesmos bônus dos equipamentos (só nos golpes de "
    "quem gravou)": (
        "up to +25% melee, ranged and magic damage, added to the same gear bonuses (only on the recorder's hits)",
        "hasta +25% de daño cuerpo a cuerpo, a distancia y mágico, sumado a los mismos bonus del equipo (solo en los "
        "golpes de quien grabó)"),
    "dano físico racial ou dano mágico +20%, quando o Anel sorteia um deles, somado aos bônus dos equipamentos (só nos "
    "golpes de quem gravou)": (
        "racial physical damage or magic damage +20%, when the Ring rolls one of them, added to the gear's bonuses "
        "(only on the recorder's hits)",
        "daño físico racial o daño mágico +20%, cuando el Anillo sortea uno de ellos, sumado a los bonus del equipo "
        "(solo en los golpes de quien grabó)"),
    "P.ATQ e S.ATQM +10 por nível: para quem gravou, pelo P.ATQ ou S.ATQM dele na hora; para os outros, ≈ +15% no nível "
    "5 (calculadora, build de Mestre Celestial)": (
        "P.ATK and S.MATK +10 per level: for the recorder, from their P.ATK or S.MATK at the moment; for the others, "
        "≈ +15% at level 5 (calculator, Mestre Celestial build)",
        "P.ATQ y S.ATQM +10 por nivel: para quien grabó, según su P.ATQ o S.ATQM en el momento; para los demás, "
        "≈ +15% en el nivel 5 (calculadora, build de Mestre Celestial)"),
    "%s não foi usada": ("%s was not used", "%s no se usó"),
    "não usou %s em nenhum momento da luta (P.ATQ e S.ATQM +50 por 10 s num aliado do grupo)": (
        "never used %s during the fight (P.ATK and S.MATK +50 for 10 s on a party member)",
        "no usó %s en ningún momento de la pelea (P.ATQ y S.ATQM +50 por 10 s en un aliado del grupo)"),
})

# Próxima versão: resumo da sessão, prévia ao vivo dos cartões, sons da pessoa, som por item, análise em janela
# baixa, "a qualquer momento" e o simulador por mapa
CATALOG.update({
    "Como a XP é estimada ▾": ("How XP is estimated ▾", "Cómo se estima la XP ▾"),
    "Como a XP é estimada ▸": ("How XP is estimated ▸", "Cómo se estima la XP ▸"),
    "nível máximo": ("max level", "nivel máximo"),
    "máximo": ("max", "máximo"),
    "Aviso quando cair: %s": ("Alert when it drops: %s", "Aviso cuando caiga: %s"),
    "som padrão": ("default sound", "sonido predeterminado"),
    "Clique: abrir a análise · botão direito: fechar, escolher o que mostrar ou desligar": (
        "Click: open the analysis · right-click: close, choose what to show or turn off",
        "Clic: abrir el análisis · botón derecho: cerrar, elegir qué mostrar o desactivar"),
    "Segundos antes": ("Seconds before", "Segundos antes"),
    "Resumo da sessão": ("Session summary", "Resumen de la sesión"),
    "Pasta com os seus sons…": ("Folder with your sounds…", "Carpeta con tus sonidos…"),
    "Pasta com os seus sons (.wav ou .mp3)": ("Folder with your sounds (.wav or .mp3)",
                                              "Carpeta con tus sonidos (.wav o .mp3)"),
    "Pasta de sons: nenhum .wav ou .mp3 de até 10 MB nela": (
        "Sound folder: no .wav or .mp3 of up to 10 MB in it", "Carpeta de sonidos: no hay .wav ni .mp3 de hasta 10 MB"),
    "Não avisar": ("Don't alert", "No avisar"),
    "Avisar com o som padrão do aviso de item": ("Alert with the default item-alert sound",
                                                 "Avisar con el sonido predeterminado del aviso de ítem"),
    "Abrir a análise": ("Open the analysis", "Abrir el análisis"),
    "Escolher o que o resumo mostra…": ("Choose what the summary shows…", "Elegir qué muestra el resumen…"),
    "Não mostrar mais o resumo da sessão": ("Don't show the session summary anymore",
                                            "No mostrar más el resumen de la sesión"),
    "Quantos segundos antes de %s acabar o som toca?": ("How many seconds before %s ends should the sound play?",
                                                        "¿Cuántos segundos antes de que %s termine suena el sonido?"),
    "Pasta de sons: %d som(ns) .wav ou .mp3": ("Sound folder: %d .wav or .mp3 sound(s)",
                                               "Carpeta de sonidos: %d sonido(s) .wav o .mp3"),
    "Pasta com os seus sons: %s (%d)…": ("Folder with your sounds: %s (%d)…", "Carpeta con tus sonidos: %s (%d)…"),
    "mais %d na análise (clique)": ("%d more in the analysis (click)", "%d más en el análisis (clic)"),
    "Mortes: nenhuma": ("Deaths: none", "Muertes: ninguna"),
    "Mortes: %d": ("Deaths: %d", "Muertes: %d"),
    "Gravação de %s em %s": ("%s recording on %s", "Grabación de %s en %s"),
    "Gravação de %s": ("%s recording", "Grabación de %s"),
    "XP: +%s do nível (%s)": ("XP: +%s of the level (%s)", "XP: +%s del nivel (%s)"),
    "XP: +%s": ("XP: +%s", "XP: +%s"),
    "XP por hora: %s (%s)": ("XP per hour: %s (%s)", "XP por hora: %s (%s)"),
    "XP por hora: %s": ("XP per hour: %s", "XP por hora: %s"),
    "Subiu de nível: %d → %d": ("Leveled up: %d → %d", "Subió de nivel: %d → %d"),
    "Subiu %d níveis: %d → %d": ("Gained %d levels: %d → %d", "Subió %d niveles: %d → %d"),
    "Nível %d · %s": ("Level %d · %s", "Nivel %d · %s"),
    "Próximo nível: %s no ritmo da sessão": ("Next level: %s at this session's pace",
                                             "Próximo nivel: %s al ritmo de la sesión"),
    "Abates: %d (%s por minuto)": ("Kills: %d (%s per minute)", "Muertes causadas: %d (%s por minuto)"),
    "Abates: %d": ("Kills: %d", "Muertes causadas: %d"),
    "Missões entregues: %d": ("Quests turned in: %d", "Misiones entregadas: %d"),
    "Seu dano: %s · DPS %s": ("Your damage: %s · DPS %s", "Tu daño: %s · DPS %s"),
    "Maior golpe: %s": ("Biggest hit: %s", "Golpe más alto: %s"),
    "Chefes: %s": ("Bosses: %s", "Jefes: %s"),
    "Itens pegos: %d (%d diferentes)": ("Items picked up: %d (%d different)", "Ítems recogidos: %d (%d distintos)"),
    "Itens pegos: %s": ("Items picked up: %s", "Ítems recogidos: %s"),
    "Favoritos: %s": ("Favorites: %s", "Favoritos: %s"),
    "Marcados que caíram: %s": ("Marked items that dropped: %s", "Marcados que cayeron: %s"),
    "Milagre: %d vezes": ("Miracle: %d times", "Milagro: %d veces"),
    "Milagre: 1 vez": ("Miracle: once", "Milagro: 1 vez"),
    "Itens usados: %d (%s ×%d)": ("Items used: %d (%s ×%d)", "Ítems usados: %d (%s ×%d)"),
    "Do tamanho do seu widget agora (largura, linhas, zoom e tema); o tempo corre como no jogo.": (
        "The size of your widget right now (width, rows, zoom and theme); time runs as in the game.",
        "Del tamaño de tu widget ahora (ancho, filas, zoom y tema); el tiempo corre como en el juego."),
    "O que o widget já mostra sozinho. Tudo vem ligado; desmarque o que não quiser ver. Passe o mouse num cartão para "
    "ver a prévia ao lado.": (
        "What the widget shows on its own. Everything starts on; untick what you don't want to see. Hover a card to "
        "see the preview on the side.",
        "Lo que el widget ya muestra solo. Todo viene activado; desmarca lo que no quieras ver. Pasa el mouse sobre "
        "una tarjeta para ver la vista previa al lado."),
    "O cartão aparece quando o jogo para de gravar (o replay fica 30 s sem crescer, ou começa outra gravação), com as "
    "informações marcadas abaixo, nesta ordem. As contas são as do widget e da análise. Clique nele para abrir a "
    "análise; ele some sozinho quando você volta a lutar.": (
        "The card shows up when the game stops recording (the replay doesn't grow for 30 s, or another recording "
        "starts), with the information ticked below, in this order. The numbers are the widget's and the analysis'. "
        "Click it to open the analysis; it goes away by itself when you fight again.",
        "La tarjeta aparece cuando el juego deja de grabar (el replay pasa 30 s sin crecer o empieza otra grabación), "
        "con la información marcada abajo, en este orden. Las cuentas son las del widget y del análisis. Haz clic "
        "en ella para abrir el análisis; desaparece sola cuando vuelves a pelear."),
    "Efeitos acompanhados": ("Tracked effects", "Efectos seguidos"),
    "Marcar o padrão": ("Tick the default", "Marcar lo predeterminado"),
    "Marcar tudo": ("Tick all", "Marcar todo"),
    "Desmarcar tudo": ("Untick all", "Desmarcar todo"),
    "Escolha um efeito para trocar o modo dele.": ("Pick an effect to change its mode.",
                                                   "Elige un efecto para cambiar su modo."),
    "Escolher o que ele mostra ›": ("Choose what it shows ›", "Elegir qué muestra ›"),
    "Sons seus: escolha uma pasta com .wav ou .mp3 (até 10 MB cada; toca no máximo 10 s). Eles aparecem em \"Som\" e "
    "no botão direito dos itens.": (
        "Your sounds: pick a folder with .wav or .mp3 files (up to 10 MB each; plays at most 10 s). They show up "
        "in \"Sound\" and in the items' right-click menu.",
        "Tus sonidos: elige una carpeta con .wav o .mp3 (hasta 10 MB cada uno; suena como máximo 10 s). Aparecen en "
        "\"Sonido\" y en el botón derecho de los ítems."),
    "Mostrar o resumo quando a gravação parar": ("Show the summary when the recording stops",
                                                 "Mostrar el resumen cuando la grabación se detenga"),
    "No seu widget agora cabem %d linhas no cartão (com %d linhas no widget); o que passar disso vira \"mais N\". "
    "Para caber mais, aumente o widget pelo canto.": (
        "Your widget fits %d lines on the card right now (with %d widget rows); anything past that becomes \"N more\". "
        "To fit more, make the widget bigger from its corner.",
        "En tu widget caben ahora %d líneas en la tarjeta (con %d filas en el widget); lo que pase de eso se vuelve "
        "\"N más\". Para que quepan más, agranda el widget por la esquina."),
    "No seu widget agora cabem %d linhas no cartão: tudo o que está marcado aparece.": (
        "Your widget fits %d lines on the card right now: everything ticked shows up.",
        "En tu widget caben ahora %d líneas en la tarjeta: todo lo marcado aparece."),
    "%s: %d som(ns). WAV ou MP3, até 10 MB cada; toca no máximo 10 s; o volume vale, o tom não.": (
        "%s: %d sound(s). WAV or MP3, up to 10 MB each; plays at most 10 s; volume applies, tone doesn't.",
        "%s: %d sonido(s). WAV o MP3, hasta 10 MB cada uno; suena como máximo 10 s; el volumen vale, el tono no."),
    "Mantidas as mesmas quantidades de abates por minuto (%s por minuto), em %s a XP do recorte teria sido %s": (
        "Keeping the same kills per minute (%s per minute), on %s the selection's XP would have been %s",
        "Con las mismas muertes por minuto (%s por minuto), en %s la XP del recorte habría sido %s"),
    "Mistura do mapa: os seus abates lá.": ("Map mix: your own kills there.", "Mezcla del mapa: tus propias muertes allí."),
    "Mistura do mapa: quantos nascem de cada monstro (rAthena).": (
        "Map mix: how many of each monster spawn (rAthena).", "Mezcla del mapa: cuántos nacen de cada monstruo (rAthena)."),
    "Num mapa de monstros mais fortes os abates por minuto costumam cair: o simulador mantém os seus. A penalidade de "
    "nível e o spotlight são os de cada monstro; a correção, a medida no mapa (se houver).": (
        "On a map of stronger monsters the kills per minute usually drop: the simulator keeps yours. The level "
        "penalty and spotlight are each monster's own; the correction is the one measured on that map (if any).",
        "En un mapa de monstruos más fuertes las muertes por minuto suelen bajar: el simulador mantiene las tuyas. "
        "La penalización de nivel y el spotlight son los de cada monstruo; la corrección, la medida en el mapa (si "
        "la hay)."),
    " (%s do que foi)": (" (%s vs. what it was)", " (%s respecto a lo que fue)"),
    "E se fosse em outro mapa?": ("What if it were on another map?", "¿Y si fuera en otro mapa?"),
    "Da mistura": ("Of the mix", "De la mezcla"),
    "XP por abate": ("XP per kill", "XP por muerte"),
    "Escolha um mapa (ou digite parte do nome): o simulador mantém os seus abates por minuto e troca cada um por um "
    "monstro do mapa.": (
        "Pick a map (or type part of its name): the simulator keeps your kills per minute and swaps each one for a "
        "monster of that map.",
        "Elige un mapa (o escribe parte del nombre): el simulador mantiene tus muertes por minuto y cambia cada una "
        "por un monstruo del mapa."),
    "Por hora: %s.": ("Per hour: %s.", "Por hora: %s."),
    "%s dos monstros dele não têm XP no programa (ficaram de fora).": (
        "%s of its monsters have no XP in the program (left out).",
        "%s de sus monstruos no tienen XP en el programa (quedaron fuera)."),
    "Ainda não sei os monstros de %s: o /navi do jogo não tem esse mapa e você ainda não caçou nele com o programa "
    "aberto.": (
        "I don't know the monsters of %s yet: the game's /navi doesn't have that map and you haven't hunted there "
        "with the program open.",
        "Todavía no sé los monstruos de %s: el /navi del juego no tiene ese mapa y aún no cazaste ahí con el "
        "programa abierto."),
    "seus abates lá: %d": ("your kills there: %d", "tus muertes allí: %d"),
    "nv %d": ("lv %d", "nv %d"),
    "nv %d–%d": ("lv %d–%d", "nv %d–%d"),
    "Monstros de %s (%s)": ("Monsters of %s (%s)", "Monstruos de %s (%s)"),
    "Mistura do mapa: quantos nascem de cada monstro (a lista do /navi do jogo).": (
        "Map mix: how many of each monster spawn (the game's /navi list).",
        "Mezcla del mapa: cuántos nacen de cada monstruo (la lista del /navi del juego)."),
    "Duração e mapa": ("Duration and map", "Duración y mapa"),
    "XP ganha": ("XP gained", "XP ganada"),
    "Níveis que subiu": ("Levels gained", "Niveles subidos"),
    "Nível agora": ("Level now", "Nivel ahora"),
    "Tempo até o próximo nível": ("Time to next level", "Tiempo hasta el próximo nivel"),
    "Seu dano e DPS": ("Your damage and DPS", "Tu daño y DPS"),
    "Chefes derrotados": ("Bosses defeated", "Jefes derrotados"),
    "Favoritos que caíram": ("Favorites that dropped", "Favoritos que cayeron"),
    "Itens marcados que caíram": ("Marked items that dropped", "Ítems marcados que cayeron"),
    "Quando a gravação para: as informações que você escolher": (
        "When the recording stops: the information you choose", "Cuando la grabación se detiene: la información que elijas"),
    "Contador: uma linha no pé do widget, embaixo das outras, só enquanto o efeito está ativo, com o tempo e a barra "
    "esvaziando. Quando acaba, pisca \"acabou\" e some.": (
        "Counter: a line at the bottom of the widget, under the others, only while the effect is active, with the "
        "time and an emptying bar. When it ends, it flashes \"over\" and goes away.",
        "Contador: una línea al pie del widget, debajo de las otras, solo mientras el efecto está activo, con el "
        "tiempo y la barra vaciándose. Cuando termina, parpadea \"terminó\" y desaparece."),
    "Faixa fixa: fica sempre à vista na faixa abaixo das abas (junto com o que mais estiver fixado, até 2), com o tempo "
    "quando está ativo e \"—\" quando não está. Com um cartão aberto, vai para o lado do DPS.": (
        "Pinned strip: always in view on the strip below the tabs (with whatever else is pinned, up to 2), showing "
        "the time when active and \"—\" when not. With a card open, it moves next to the DPS.",
        "Franja fija: siempre a la vista en la franja debajo de las pestañas (junto con lo demás fijado, hasta 2), "
        "con el tiempo cuando está activo y \"—\" cuando no. Con una tarjeta abierta, pasa al lado del DPS."),
    "Cartão: cobre as linhas do widget enquanto o efeito dura, com o alvo, o tempo que falta e a barra; fica amarelo "
    "no fim e vermelho quando acaba. Outros cartões (morte, chefe, item) passam na frente.": (
        "Card: covers the widget's rows while the effect lasts, with the target, the time left and the bar; turns "
        "yellow near the end and red when it's over. Other cards (death, boss, item) go in front.",
        "Tarjeta: cubre las filas del widget mientras dura el efecto, con el objetivo, el tiempo que falta y la "
        "barra; se pone amarilla al final y roja cuando termina. Otras tarjetas (muerte, jefe, ítem) pasan delante."),
})
CATALOG.update({
    "Monstros de %s": ("Monsters of %s", "Monstruos de %s"),
    ", com os bônus trocados acima": (", with the bonuses changed above", ", con los bonos cambiados arriba"),
})
CATALOG.update({
    # resumo da sessão: destaques, recordes e o mapa da caça
    "Resumo da última sessão": ("Last session summary", "Resumen de la última sesión"),
    "%s caçando em %s": ("%s hunting on %s", "%s cazando en %s"),
    " e mais 1 mapa": (" and 1 more map", " y 1 mapa más"),
    " e mais %d mapas": (" and %d more maps", " y %d mapas más"),
    "nenhuma morte": ("no deaths", "ninguna muerte"),
    "recorde de XP/h": ("XP/h record", "récord de XP/h"),
    "recorde de golpe": ("hit record", "récord de golpe"),
    "recorde de abates/min": ("kills/min record", "récord de muertes/min"),
    "%d Milagres": ("%d Miracles", "%d Milagros"),
    "%d mortes": ("%d deaths", "%d muertes"),
    "%s itens pegos": ("%s items picked up", "%s ítems recogidos"),
    "%s itens usados": ("%s items used", "%s ítems usados"),
    "%s abates": ("%s kills", "%s muertes"),
    "1º no dano entre %d": ("1st in damage of %d", "1º en daño entre %d"),
    "maior golpe: %s": ("biggest hit: %s", "mayor golpe: %s"),
    "Do nível %d ao %d em %s": ("From level %d to %d in %s", "Del nivel %d al %d en %s"),
    "Seu maior golpe com este personagem: %s (antes, %s)": (
        "Your biggest hit with this character: %s (before, %s)", "Tu mayor golpe con este personaje: %s (antes, %s)"),
    "Sua melhor XP por hora em %s: %s (antes, %s)": (
        "Your best XP per hour on %s: %s (before, %s)", "Tu mejor XP por hora en %s: %s (antes, %s)"),
    "Seus abates por minuto em %s: %s (antes, %s)": (
        "Your kills per minute on %s: %s (before, %s)", "Tus muertes por minuto en %s: %s (antes, %s)"),
    "O Milagre veio %d vezes nesta gravação": (
        "The Miracle came %d times in this recording", "El Milagro llegó %d veces en esta grabación"),
    "Faltam só %s para o nível %d: uns %s no ritmo de hoje": (
        "Only %s to level %d: about %s at today's pace", "Solo faltan %s para el nivel %d: unos %s al ritmo de hoy"),
    "Faltam só %s para o nível %d": ("Only %s to level %d", "Solo faltan %s para el nivel %d"),
    "%s sem cair nenhuma vez": ("%s without falling once", "%s sin caer ni una vez"),
    "%s gravando": ("%s recording", "%s grabando"),
    "%d mortes, mas você seguiu até o fim. Na próxima vai!": (
        "%d deaths, but you kept going to the end. Next time!",
        "%d muertes, pero seguiste hasta el final. ¡La próxima sale!"),
    "Caiu e você pegou: %s": ("Dropped and you picked it up: %s", "Cayó y lo recogiste: %s"),
    "Mais pegos: %s": ("Most picked up: %s", "Más recogidos: %s"),
    "Mais usados: %s": ("Most used: %s", "Más usados: %s"),
    "%s do dano do grupo de %d": ("%s of the damage of a party of %d", "%s del daño del grupo de %d"),
    "%s: ninguém do grupo bateu mais forte": ("%s: nobody in the party hit harder",
                                               "%s: nadie del grupo golpeó más fuerte"),
    "%s por minuto, em média": ("%s per minute on average", "%s por minuto en promedio"),
    # os destaques na aba Cartões: nome e quando aparece
    "Sorte grande": ("Lucky drop", "Gran suerte"),
    "Nível máximo": ("Max level", "Nivel máximo"),
    "Chegou ao nível máximo da classe": ("Reached the class's max level", "Llegó al nivel máximo de la clase"),
    "Chegou ao nível %d, o máximo da classe": ("Reached level %d, the class's max", "Llegó al nivel %d, el máximo de "
                                                                                  "la clase"),
    "NÍVEL MÁXIMO": ("MAX LEVEL", "NIVEL MÁXIMO"),
    "Carta de MVP": ("MVP card", "Carta de MVP"),
    "Caiu uma carta de MVP e você pegou": ("An MVP card dropped and you picked it up",
        "Cayó una carta de MVP y la recogiste"),
    "Mão de cartas": ("Hand of cards", "Mano de cartas"),
    "Pegou %d cartas ou mais na gravação": ("Picked up %d cards or more in the recording",
        "Recogiste %d cartas o más en la grabación"),
    "Item marcado": ("Marked item", "Ítem marcado"),
    "Caiu um item favorito ou marcado nos avisos, e você pegou": (
        "A favorite item or one marked in the item alerts dropped, and you picked it up",
        "Cayó un ítem favorito o marcado en los avisos, y lo recogiste"),
    "Caiu uma carta (ou um item favorito) e você pegou": (
        "A card (or a favorite item) dropped and you picked it up",
        "Cayó una carta (o un ítem favorito) y la recogiste"),
    "Subiu de nível": ("Level up", "Subió de nivel"),
    "Subiu um ou mais níveis na gravação": (
        "Gained one or more levels in the recording", "Subiste uno o más niveles en la grabación"),
    "Recorde pessoal": ("Personal best", "Récord personal"),
    "Bateu um recorde seu: o maior golpe do personagem, ou a XP por hora ou os abates por minuto num mapa": (
        "Beat one of your records: the character's biggest hit, or XP per hour or kills per minute on a map",
        "Superaste un récord tuyo: el mayor golpe del personaje, o la XP por hora o las muertes por minuto en un mapa"),
    "Maior dano do grupo": ("Top damage in the party", "Mayor daño del grupo"),
    "Você deu mais dano que todos do seu grupo": (
        "You dealt more damage than everyone in your party", "Hiciste más daño que todos en tu grupo"),
    "Escravo do Milagre": ("Slave to the Miracle", "Esclavo del Milagro"),
    "O Milagre veio %d vezes ou mais": ("The Miracle came %d times or more", "El Milagro llegó %d veces o más"),
    "Caçador de chefes": ("Boss hunter", "Cazador de jefes"),
    "Derrotou um ou mais chefes": ("Defeated one or more bosses", "Derrotaste uno o más jefes"),
    "Quase lá": ("Almost there", "Casi"),
    "Passou de %d%% do nível: falta pouco para subir": (
        "Past %d%% of the level: almost leveling up", "Pasaste el %d%% del nivel: falta poco para subir"),
    "Maior golpe do grupo": ("Biggest hit in the party", "Mayor golpe del grupo"),
    "O maior golpe da gravação no seu grupo foi seu": (
        "The biggest hit of the recording in your party was yours", "El mayor golpe de la grabación en tu grupo fue tuyo"),
    "Máquina de abates": ("Killing machine", "Máquina de matar"),
    "%d abates ou mais": ("%d kills or more", "%d muertes o más"),
    "Bolsa cheia": ("Full bag", "Bolsa llena"),
    "Pegou %d itens ou mais": ("Picked up %d items or more", "Recogiste %d ítems o más"),
    "Gastou bonito": ("Big spender", "Gastaste en grande"),
    "Usou %d itens ou mais": ("Used %d items or more", "Usaste %d ítems o más"),
    "Sem mortes": ("No deaths", "Sin muertes"),
    "Nenhuma morte numa gravação de %d min ou mais": (
        "No deaths in a recording of %d min or more", "Ninguna muerte en una grabación de %d min o más"),
    "Maratona": ("Marathon", "Maratón"),
    "Gravação de %d h ou mais": ("Recording of %d h or more", "Grabación de %d h o más"),
    "Sessão difícil": ("Tough session", "Sesión difícil"),
    "%d mortes ou mais: um incentivo para a próxima": (
        "%d deaths or more: a nudge for next time", "%d muertes o más: un empujón para la próxima"),
    # os títulos (um deles por gravação)
    "Sorte grande!": ("Lucky drop!", "¡Gran suerte!"),
    "Nível máximo!": ("Max level!", "¡Nivel máximo!"),
    "Chegou ao topo!": ("Top of the world!", "¡En la cima!"),
    "Nível %d!": ("Level %d!", "¡Nivel %d!"),
    "Carta de MVP!": ("MVP card!", "¡Carta de MVP!"),
    "Lendária!": ("Legendary!", "¡Legendaria!"),
    "A carta do chefe!": ("The boss's card!", "¡La carta del jefe!"),
    "Mão de cartas!": ("Hand of cards!", "¡Mano de cartas!"),
    "Baralho cheio!": ("Full deck!", "¡Baraja llena!"),
    "Coleção de cartas!": ("Card collection!", "¡Colección de cartas!"),
    "Olha o drop!": ("Look at that drop!", "¡Mira ese drop!"),
    "Caiu o que você queria!": ("The drop you wanted!", "¡Cayó lo que querías!"),
    "%d cartas": ("%d cards", "%d cartas"),
    "Mais vieram: %s": ("Most dropped: %s", "Las que más cayeron: %s"),
    "Que sorte!": ("So lucky!", "¡Qué suerte!"),
    "Olha a carta!": ("Look, a card!", "¡Mira la carta!"),
    "Caiu um favorito!": ("A favorite dropped!", "¡Cayó un favorito!"),
    "Subiu de nível!": ("Level up!", "¡Subiste de nivel!"),
    "Mais um nível!": ("One more level!", "¡Un nivel más!"),
    "Level up!": ("Level up!", "¡Level up!"),
    "Subiu %d níveis!": ("Up %d levels!", "¡Subiste %d niveles!"),
    "%d níveis de uma vez!": ("%d levels in one go!", "¡%d niveles de una vez!"),
    "Recorde pessoal!": ("Personal best!", "¡Récord personal!"),
    "Novo recorde!": ("New record!", "¡Nuevo récord!"),
    "Maior dano do grupo!": ("Top damage in the party!", "¡Mayor daño del grupo!"),
    "Carregou o grupo!": ("Carried the party!", "¡Cargaste al grupo!"),
    "Ninguém bateu mais!": ("Nobody hit harder!", "¡Nadie pegó más!"),
    "Chefe derrotado!": ("Boss down!", "¡Jefe derrotado!"),
    "Chefe no chão!": ("Boss on the floor!", "¡Jefe al suelo!"),
    "Caçador de chefes!": ("Boss hunter!", "¡Cazador de jefes!"),
    "Chefes no chão!": ("Bosses down!", "¡Jefes al suelo!"),
    "Quase lá!": ("Almost there!", "¡Casi!"),
    "Falta pouco!": ("So close!", "¡Falta poco!"),
    "Na reta final!": ("Home stretch!", "¡En la recta final!"),
    "Maior golpe do grupo!": ("Biggest hit in the party!", "¡Mayor golpe del grupo!"),
    "Golpe mais forte do grupo!": ("Strongest hit in the party!", "¡El golpe más fuerte del grupo!"),
    "Máquina de abates!": ("Killing machine!", "¡Máquina de matar!"),
    "Exterminador!": ("Exterminator!", "¡Exterminador!"),
    "Bolsa cheia!": ("Full bag!", "¡Bolsa llena!"),
    "Chuva de itens!": ("Raining items!", "¡Lluvia de ítems!"),
    "Gastou bonito!": ("Big spender!", "¡Gastaste en grande!"),
    "Sem economia!": ("No holding back!", "¡Sin ahorrar!"),
    "Sessão sem mortes!": ("No-death session!", "¡Sesión sin muertes!"),
    "Intocável!": ("Untouchable!", "¡Intocable!"),
    "Nem um arranhão!": ("Not a scratch!", "¡Ni un rasguño!"),
    "Maratona!": ("Marathon!", "¡Maratón!"),
    "Que fôlego!": ("What stamina!", "¡Qué aguante!"),
    "Dia puxado": ("Rough day", "Día pesado"),
    # a aba Cartões: as páginas Cartões do programa e Resumo da sessão
    "O que o widget já mostra sozinho. Tudo vem ligado: clique no ✓ (ou dê dois cliques) para desligar ou ligar. "
    "Escolha um cartão para ver a prévia ao lado e as opções dele embaixo.": (
        "What the widget already shows on its own. Everything starts on: click the ✓ (or double-click) to turn it "
        "off or on. Pick a card to see the preview on the side and its options below.",
        "Lo que el widget ya muestra solo. Todo viene activado: haz clic en el ✓ (o doble clic) para desactivar o "
        "activar. Elige una tarjeta para ver la vista previa al lado y sus opciones abajo."),
    "Ligado": ("On", "Activado"),
    "O cartão aparece assim que a gravação para: quando o jogo solta o arquivo do replay, é fechado ou começa outra "
    "gravação (ou, de reserva, com o replay 15 s sem crescer). O título é o destaque da sessão, com uma animação "
    "curta; embaixo vêm os outros destaques e as informações marcadas. Clique nele para abrir a análise; ele some "
    "quando você volta a lutar. Para ver de novo: menu do widget › Resumo da última sessão.": (
        "The card shows as soon as the recording stops: when the game lets go of the replay file, is closed or "
        "starts another recording (or, as a fallback, when the replay hasn't grown for 15 s). The title is the "
        "session's highlight, with a short animation; below come the other highlights and the checked information. "
        "Click it to open the analysis; it goes away when you fight again. To see it again: widget menu › Last "
        "session summary.",
        "La tarjeta aparece en cuanto la grabación se detiene: cuando el juego suelta el archivo del replay, se "
        "cierra o empieza otra grabación (o, de reserva, con el replay 15 s sin crecer). El título es lo destacado "
        "de la sesión, con una animación corta; debajo vienen los otros destacados y la información marcada. Haz "
        "clic para abrir el análisis; desaparece cuando vuelves a pelear. Para verla de nuevo: menú del widget › "
        "Resumen de la última sesión."),
    "Informações": ("Information", "Información"),
    "Destaques": ("Highlights", "Destacados"),
    "Ligar todos": ("Turn all on", "Activar todos"),
    "Desligar todos": ("Turn all off", "Desactivar todos"),
    "Padrão": ("Default", "Predeterminado"),
    "Nada": ("None", "Nada"),
    "Todos:": ("All:", "Todos:"),
    "Tocar um som": ("Play a sound", "Reproducir un sonido"),
    "Cartão": ("Card", "Tarjeta"),
    "Quando aparece": ("When it shows", "Cuándo aparece"),
    "Quanto fica": ("How long it stays", "Cuánto dura"),
    "Animar o destaque (confete, moedinhas, estrelas, chuva...)": (
        "Animate the highlight (confetti, coins, stars, rain...)",
        "Animar el destacado (confeti, monedas, estrellas, lluvia...)"),
    "Informação": ("Information", "Información"),
    "Exemplo": ("Example", "Ejemplo"),
    "Destaque": ("Highlight", "Destacado"),
    "Escolha um cartão na lista acima para ver as opções dele.": (
        "Pick a card in the list above to see its options.",
        "Elige una tarjeta en la lista de arriba para ver sus opciones."),
    "com som": ("with sound", "con sonido"),
    "até fechar (10 min no máximo)": ("until closed (10 min at most)", "hasta cerrarla (10 min como máximo)"),
    "enquanto o HP estiver baixo": ("while HP is low", "mientras el HP esté bajo"),
    "até voltar a gravar": ("until recording again", "hasta volver a grabar"),
    "Informações (%d de %d)": ("Information (%d of %d)", "Información (%d de %d)"),
    "Destaques (%d de %d)": ("Highlights (%d of %d)", "Destacados (%d de %d)"),
    "No seu widget agora cabem %d linhas de informações no cartão (com %d linhas no widget); o que passar disso vira "
    "\"mais N\". Para caber mais, aumente o widget pelo canto.": (
        "Your widget fits %d lines of information on the card right now (with %d rows in the widget); anything "
        "beyond that becomes \"N more\". To fit more, enlarge the widget from its corner.",
        "Tu widget ahora tiene espacio para %d líneas de información en la tarjeta (con %d filas en el widget); lo "
        "que pase de eso se vuelve \"N más\". Para que quepa más, agranda el widget desde la esquina."),
    "No seu widget agora cabem %d linhas de informações no cartão: tudo o que está marcado aparece.": (
        "Your widget fits %d lines of information on the card right now: everything checked shows.",
        "Tu widget ahora tiene espacio para %d líneas de información en la tarjeta: todo lo marcado aparece."),
})
CATALOG.update({
    # resumo da sessão: one shot, golpes e dano (luva de boxe) e o "Intocável" (dano sofrido sem morrer)
    "One shot": ("One shot", "One shot"),
    "Derrubou um chefe com um golpe só": ("Took down a boss with a single hit", "Derribaste a un jefe de un solo golpe"),
    "ONE SHOT!": ("ONE SHOT!", "¡ONE SHOT!"),
    "Um golpe só!": ("Just one hit!", "¡Un solo golpe!"),
    "%s com um golpe": ("%s in one hit", "%s de un golpe"),
    "%s caiu com um golpe só: %s": ("%s went down with a single hit: %s", "%s cayó de un solo golpe: %s"),
    "%s de um golpe só: %s nem viu": ("%s in a single hit: %s never saw it coming", "%s de un solo golpe: %s ni lo vio"),
    "Intocável": ("Untouchable", "Intocable"),
    "Levou %d%% da vida em 10 s sem morrer, ou %d vezes a vida numa gravação sem nenhuma morte": (
        "Took %d%% of your HP in 10 s without dying, or %d times your HP in a recording with no deaths",
        "Recibiste el %d%% de tu vida en 10 s sin morir, o %d veces tu vida en una grabación sin ninguna muerte"),
    "Inquebrável!": ("Unbreakable!", "¡Irrompible!"),
    "Inabalável!": ("Unshakable!", "¡Inquebrantable!"),
    "Levou %s da sua vida em %d s e não caiu": (
        "Took %s of your HP in %d s and didn't fall", "Recibiste el %s de tu vida en %d s y no caíste"),
    "%s da vida em %d s": ("%s of HP in %d s", "%s de vida en %d s"),
    "Levou %s vezes a sua vida nesta gravação e não morreu nenhuma vez": (
        "Took %s times your HP in this recording and never died", "Recibiste %s veces tu vida en esta grabación y no "
                                                                  "moriste ni una vez"),
    "%s vidas sem morrer": ("%s lives' worth without dying", "%s vidas sin morir"),
})
CATALOG.update({
    # resumo da sessão: o primeiro cartão de dano é o maior DPS do grupo (o mesmo DPS do widget)
    "Maior DPS do grupo": ("Top DPS in the party", "Mayor DPS del grupo"),
    "O seu DPS foi o maior do seu grupo (o mesmo DPS do widget)": (
        "Your DPS was the highest in your party (the same DPS the widget shows)",
        "Tu DPS fue el mayor de tu grupo (el mismo DPS del widget)"),
    "Maior DPS do grupo!": ("Top DPS in the party!", "¡Mayor DPS del grupo!"),
    "1º no DPS entre %d": ("1st in DPS of %d", "1º en DPS entre %d"),
    "DPS %s · %s do dano do grupo de %d": ("DPS %s · %s of the damage of a party of %d",
                                          "DPS %s · %s del daño del grupo de %d"),
})
CATALOG.update({
    # simulador por mapa: os monstros que no LATAM são de outra versão (nível diferente no /navi do jogo)
    "Atenção: no LATAM estes monstros são de outra versão, e a XP deles aqui pode estar bem longe da real.": (
        "Careful: in LATAM these monsters are a different version, and their XP here may be far from the real one.",
        "Atención: en LATAM estos monstruos son de otra versión, y su XP aquí puede estar muy lejos de la real."),
    "No LATAM, %d monstros deste mapa têm outro nível (%s no jogo, %s na nossa tabela de XP, que vem da versão "
    "coreana): lá eles são de outra versão, e a XP deles pode não bater. Uma caçada sua lá, com o programa aberto, faz o "
    "simulador usar a sua medida.": (
        "In LATAM, %d monsters of this map have another level (%s in the game, %s in our XP table, which comes from the "
        "Korean version): there they are a different version, and their XP may not match. One hunt of yours there, "
        "with the program open, makes the simulator use your measurement.",
        "En LATAM, %d monstruos de este mapa tienen otro nivel (%s en el juego, %s en nuestra tabla de XP, que viene de "
        "la versión coreana): allí son de otra versión, y su XP puede no coincidir. Una cacería tuya allí, con el "
        "programa abierto, hace que el simulador use tu medida."),
})
CATALOG.update({
    # simulador por mapa: a Biosfera do LATAM é a versão de antes da reforma coreana de 2022 (xp.BIO_LATAM)
    "Atenção: esta conta usa a XP da Biosfera coreana, que não é a do LATAM. Numa gravação real no bl_lava, a XP foi "
    "só uns %s a %s disso": (
        "Careful: this uses the Korean Biosphere XP, which is not LATAM's. In a real recording on bl_lava, the XP was "
        "only about %s to %s of that",
        "Atención: esta cuenta usa la XP de la Biosfera coreana, que no es la del LATAM. En una grabación real en "
        "bl_lava, la XP fue solo de un %s a un %s de eso"),
    ": por hora, algo entre %s e %s.": (": per hour, somewhere between %s and %s.", ": por hora, algo entre %s y %s."),
    "Biosfera: esta conta usa a XP medida no LATAM nas suas caçadas (a nossa tabela é a coreana, de outra versão, que "
    "rende bem mais).": (
        "Biosphere: this uses the XP measured in LATAM on your hunts (our table is the Korean one, a different version "
        "that gives much more).",
        "Biosfera: esta cuenta usa la XP medida en LATAM en tus cacerías (nuestra tabla es la coreana, de otra versión, "
        "que da mucho más)."),
    "Por que a Biosfera é diferente: no LATAM ela é a versão de antes da reforma coreana de agosto de 2022 (%d monstros "
    "deste mapa têm outro nível lá: %s no jogo, %s na nossa tabela; e uns 3 milhões de HP, contra 21 a 31 milhões na "
    "coreana). A nossa tabela de XP é a de depois da reforma, que aumentou muito a XP. A faixa de %s a %s vem de uma "
    "gravação de 1 minuto no bl_lava (17 abates) e varia com o evento do servidor daquele dia, que o replay não mostra. "
    "Para medir de verdade: cace 10 minutos ou mais num mapa da Biosfera com o programa aberto e, ao parar, comece outra "
    "gravação logo em seguida (as duas juntas dão a XP exata). Daí em diante o simulador usa a sua medida, que vale só "
    "para aquele mapa: a previsão dos outros mapas não muda.": (
        "Why the Biosphere is different: in LATAM it is the version from before the Korean rework of August 2022 (%d "
        "monsters of this map have another level there: %s in the game, %s in our table; and about 3 million HP, "
        "against 21 to 31 million in the Korean one). Our XP table is the post-rework one, which raised the XP a lot. "
        "The %s to %s range comes from a 1-minute recording on bl_lava (17 kills) and varies with that day's server "
        "event, which the replay doesn't show. To measure it for real: hunt 10 minutes or more on a Biosphere map with "
        "the program open and, when you stop, start another recording right away (the two together give the exact "
        "XP). From then on the simulator uses your measurement, which applies only to that map: the forecast for other "
        "maps doesn't change.",
        "Por qué la Biosfera es diferente: en LATAM es la versión de antes de la reforma coreana de agosto de 2022 (%d "
        "monstruos de este mapa tienen otro nivel allí: %s en el juego, %s en nuestra tabla; y unos 3 millones de HP, "
        "contra 21 a 31 millones en la coreana). Nuestra tabla de XP es la de después de la reforma, que aumentó mucho "
        "la XP. El rango de %s a %s viene de una grabación de 1 minuto en bl_lava (17 muertes) y varía con el evento "
        "del servidor de ese día, que el replay no muestra. Para medirla de verdad: caza 10 minutos o más en un mapa de "
        "la Biosfera con el programa abierto y, al parar, empieza otra grabación enseguida (las dos juntas dan la XP "
        "exacta). Desde entonces el simulador usa tu medida, que vale solo para ese mapa: la previsión de los demás "
        "mapas no cambia."),
})


# cartões de classe e de papel do resumo da sessão (roles.py, class_scenes.py), com os nomes que o usuário deu
CATALOG.update({
    "Redentor": ("Redeemer", "Redentor"),
    "Absorveu com a Redenção %d vezes a sua vida em dano dos aliados": (
        "Took %d times your HP in allies' damage with Sacrifice",
        "Absorbió con Devoción %d veces tu vida en daño de los aliados"),
    "Chuva de Lex": ("Lex rain", "Lluvia de Lex"),
    "Passou de %s Lex Aeterna por segundo numa luta de chefe (no pico de 10 s)": (
        "Went over %s Lex Aeterna per second in a boss fight (10 s peak)",
        "Superó %s Lex Aeterna por segundo en una pelea de jefe (pico de 10 s)"),
    "Podem ir": ("Good to go", "Ya pueden ir"),
    "Numa luta de chefe, %d ou mais aliados (num grupo menor, todos, a partir de %d) com os seus buffs em %d%% da "
    "luta, em média; ou, numa caçada em grupo, o grupo buffado por %d min seguidos (uma rodada de %d buffs diferentes "
    "a cada %d min) ou %d rodadas de buff ao todo": (
        "In a boss fight, %d or more allies (in a smaller party, all of them, from %d) with your buffs for %d%% of the "
        "fight, on average; or, hunting in a party, the party kept buffed for %d min in a row (a round of %d "
        "different buffs every %d min) or %d buff rounds in all",
        "En una pelea de jefe, %d o más aliados (en un grupo menor, todos, desde %d) con tus buffs en el %d%% de la "
        "pelea, en promedio; o, cazando en grupo, el grupo con buffs durante %d min seguidos (una ronda de %d buffs "
        "distintos cada %d min) o %d rondas de buffs en total"),
    "Sem mim era Wipe": ("Without me it's a wipe", "Sin mí era wipe"),
    "Os seus efeitos no chefe (Lex, Pólen, Garra Sombria, Avanço Sísmico, áreas...) renderam boa parte do dano do "
    "grupo numa luta": (
        "Your effects on the boss (Lex, All Bloom, Dark Claw, Rush Quake, ground areas...) made up a big part of the "
        "group's damage in a fight",
        "Tus efectos en el jefe (Lex, Polen, Garra Tenebrosa, Avance Sísmico, áreas...) rindieron buena parte del daño "
        "del grupo en una pelea"),
    "Oi, tchau": ("Hi, bye", "Hola, chau"),
    "Derrubou %d monstros ou mais com a mesma skill em 1 s": (
        "Took down %d or more monsters with the same skill within 1 s",
        "Derribó %d monstruos o más con la misma habilidad en 1 s"),
    "Quero um aumento": ("I want a raise", "Quiero un aumento"),
    "Trouxe aliados de volta com Ressuscitar %d vezes ou mais (num grupo menor, uma por aliado, a partir de %d)": (
        "Brought allies back with Resurrection %d times or more (in a smaller party, once per ally, from %d)",
        "Trajo aliados de vuelta con Resurrección %d veces o más (en un grupo menor, una por aliado, desde %d)"),
    "Bem servido": ("Don't mind if I do", "Bien servido"),
    "Ficou com um MVP chegando depois (os outros já tinham dado %d%% do dano), ou deu %d KS ou mais: matou monstros "
    "que outro jogador começou": (
        "Got an MVP after arriving late (the others had already dealt %d%% of the damage), or made %d KS or more: "
        "killed monsters another player had started",
        "Se quedó con un MVP llegando tarde (los otros ya habían hecho el %d%% del daño), o hizo %d KS o más: mató "
        "monstruos que otro jugador empezó"),
    "Tá fácil pra ninguém": ("It's not easy for anyone", "No está fácil para nadie"),
    "Acabou um item de cura (elixir, poção...) no meio da luta": (
        "Ran out of a healing item (elixir, potion...) mid-fight",
        "Se acabó un ítem de curación (elixir, poción...) en medio de la pelea"),
    "Redentor!": ("Redeemer!", "¡Redentor!"),
    "Escudo do grupo!": ("The group's shield!", "¡Escudo del grupo!"),
    "Ninguém passa!": ("None shall pass!", "¡Nadie pasa!"),
    "Chuva de Lex!": ("Lex rain!", "¡Lluvia de Lex!"),
    "Lex Aeterna!": ("Lex Aeterna!", "¡Lex Aeterna!"),
    "Dano em dobro!": ("Double damage!", "¡Daño doble!"),
    "Podem ir!": ("Good to go!", "¡Ya pueden ir!"),
    "Sem mim era Wipe!": ("Without me it's a wipe!", "¡Sin mí era wipe!"),
    "Oi, tchau!": ("Hi, bye!", "¡Hola, chau!"),
    "Quero um aumento!": ("I want a raise!", "¡Quiero un aumento!"),
    "Bem servido!": ("Don't mind if I do!", "¡Bien servido!"),
    "%s absorvido": ("%s absorbed", "%s absorbido"),
    "Absorveu %s de dano dos aliados: %s vezes a sua vida": (
        "Took %s of the allies' damage: %s times your HP", "Absorbió %s de daño de los aliados: %s veces tu vida"),
    "%d Lex em %s contra %s; no pico, %s por segundo": (
        "%d Lex in %s against %s; at the peak, %s per second", "%d Lex en %s contra %s; en el pico, %s por segundo"),
    " · renderam %s": (" · they added %s", " · rindieron %s"),
    "%s Lex/s": ("%s Lex/s", "%s Lex/s"),
    "%s da luta": ("%s of the fight", "%s de la pelea"),
    "%d aliados com %d buffs seus em %s da luta contra %s": (
        "%d allies with %d of your buffs for %s of the fight against %s",
        "%d aliados con %d buffs tuyos en el %s de la pelea contra %s"),
    "%d rodadas de buff": ("%d buff rounds", "%d rondas de buffs"),
    "Buffou o grupo todo %d vezes nesta caçada (%d buffs diferentes ou mais de cada vez)": (
        "Buffed the whole group %d times this hunt (%d different buffs or more each time)",
        "Bufeó a todo el grupo %d veces en esta caza (%d buffs distintos o más cada vez)"),
    "+%s ao grupo": ("+%s to the group", "+%s al grupo"),
    "%s rendeu %s: %s do dano do grupo contra %s": (
        "%s added %s: %s of the group's damage against %s", "%s rindió %s: %s del daño del grupo contra %s"),
    "golpe comum": ("normal attack", "golpe común"),
    "%d de uma vez": ("%d at once", "%d de una vez"),
    "%d monstros de uma vez com %s": ("%d monsters at once with %s", "%d monstruos de una vez con %s"),
    "%d ressuscitados": ("%d revived", "%d resucitados"),
    "Trouxe %d aliados de volta à luta (%d vezes)": (
        "Brought %d allies back into the fight (%d times)", "Trajo %d aliados de vuelta a la pelea (%d veces)"),
    "MVP de %s": ("%s MVP", "MVP de %s"),
    "Chegou depois e ficou com o MVP: os outros já tinham dado %s do dano": (
        "Arrived late and still got the MVP: the others had already dealt %s of the damage",
        "Llegó tarde y se quedó con el MVP: los otros ya habían hecho el %s del daño"),
    "%d KS": ("%d KS", "%d KS"),
    "%d monstros que outro jogador começou e você terminou (mais em %s)": (
        "%d monsters another player started and you finished (mostly %s)",
        "%d monstruos que otro jugador empezó y tú terminaste (más en %s)"),
    "%d monstros que outro jogador começou e você terminou": (
        "%d monsters another player started and you finished",
        "%d monstruos que otro jugador empezó y tú terminaste"),
    "sem %s": ("out of %s", "sin %s"),
    "%s acabou no meio da luta contra %s, depois de %d usos": (
        "%s ran out mid-fight against %s, after %d uses",
        "%s se acabó en medio de la pelea contra %s, después de %d usos"),
    "%s acabou no meio da luta, depois de %d usos": (
        "%s ran out mid-fight, after %d uses", "%s se acabó en medio de la pelea, después de %d usos"),
    "abates": ("kills", "muertes"),
})


# o cartão da cura por dano (o "Curar" do monstro, meter.DAMAGE_HEAL)
CATALOG.update({
    "%s: dano físico vira cura por 30 s": ("%s: physical damage turns into healing for 30 s",
                                           "%s: el daño físico se vuelve curación por 30 s"),
    "%s: dano mágico vira cura por 30 s": ("%s: magic damage turns into healing for 30 s",
                                           "%s: el daño mágico se vuelve curación por 30 s"),
    "%s: dano especial vira cura por 30 s": ("%s: special damage turns into healing for 30 s",
                                             "%s: el daño especial se vuelve curación por 30 s"),
    "dano físico vira cura": ("physical damage heals", "el daño físico cura"),
    "dano mágico vira cura": ("magic damage heals", "el daño mágico cura"),
    "dano especial vira cura": ("special damage heals", "el daño especial cura"),
    "Golpes físicos curam o chefe por 30 s": ("Physical hits heal the boss for 30 s",
                                              "Los golpes físicos curan al jefe por 30 s"),
    "Bata com magia ou espere acabar": ("Use magic or wait it out", "Usa magia o espera que termine"),
    "Golpes mágicos curam o chefe por 30 s": ("Magic hits heal the boss for 30 s",
                                              "Los golpes mágicos curan al jefe por 30 s"),
    "Bata com golpes físicos ou espere acabar": ("Use physical hits or wait it out",
                                                 "Usa golpes físicos o espera que termine"),
    "O dano especial cura o chefe por 30 s": ("Special damage heals the boss for 30 s",
                                              "El daño especial cura al jefe por 30 s"),
    "Armadilhas e outros danos fixos": ("Traps and other fixed damage", "Trampas y otros daños fijos"),
    "Chefe se cura com o dano": ("Boss heals from damage", "El jefe se cura con el daño"),
    "Por 30 s o dano físico, mágico ou especial vira cura no chefe (o Atroce do Laboratório)": (
        "For 30 s physical, magic or special damage heals the boss (Atroce in the Laboratory)",
        "Por 30 s el daño físico, mágico o especial cura al jefe (el Atroce del Laboratorio)"),
    "%d s (o efeito todo)": ("%d s (the whole effect)", "%d s (todo el efecto)"),
})

# Sentido, Redenção, perfil dos jogadores e XP de MVP (2026-11-24)
CATALOG.update({
    'online': ('online', 'en línea'),
    'offline': ('offline', 'desconectado'),
    'masculino': ('male', 'masculino'),
    'feminino': ('female', 'femenino'),
    'líder do grupo': ('party leader', 'líder del grupo'),
    'protegeu %d jogador(es) na gravação': ('protected %d player(s) in the recording', 'protegió a %d jugador(es) en la grabación'),
    'Protegido pela %s': ('Protected by %s', 'Protegido por %s'),
    'clã nº %d': ('guild #%d', 'clan n.º %d'),
    'desenho %d': ('sprite %d', 'dibujo %d'),
    'no mínimo o HP que o Sentido mostrou': ('at least the HP that Sense showed', 'como mínimo el HP que mostró Sentido'),
    'no mínimo este nível: o Sentido mostrou %s de HP': ('at least this level: Sense showed %s HP', 'como mínimo este nivel: Sentido mostró %s de HP'),
    'pelo Sentido: %s de HP com %s de dano visto': ('by Sense: %s HP with %s damage seen', 'por Sentido: %s de HP con %s de daño visto'),
    'pelo Sentido: o jogo mostrou %s de HP com o chefe cheio': ('by Sense: the game showed %s HP with the boss at full', 'por Sentido: el juego mostró %s de HP con el jefe lleno'),
    'Perfil': ('Profile', 'Perfil'),
    'Nv.': ('Lv.', 'Nv.'),
    'Valor': ('Value', 'Valor'),
    '; mais tempo de fora: %s': ('; longest left out: %s', '; más tiempo fuera: %s'),
    '; morreu sem proteção com vaga livre: %s': ('; died unprotected while a slot was free: %s', '; murió sin protección con un lugar libre: %s'),
    '%s com vaga sobrando': ('%s with a free slot', '%s con lugar libre'),
    '%s: mais membros que vagas': ('%s: more members than slots', '%s: más miembros que lugares'),
    '%d membros podiam ser protegidos e cada Guardião Real protege até 5 (%d vagas): quem ficou de fora com as vagas cheias não é erro': ('%d members could be protected and each Royal Guard protects up to 5 (%d slots): being left out while the slots are full is not a mistake', '%d miembros podían ser protegidos y cada Guardia Real protege hasta 5 (%d lugares): quedar fuera con los lugares llenos no es un error'),
    'nenhum vínculo da %s durante a luta (protege até 5 membros do grupo)': ('no %s link during the fight (it protects up to 5 party members)', 'ningún vínculo de %s durante la pelea (protege hasta 5 miembros del grupo)'),
    'tempo vivo com a %s de algum Guardião Real (até 5 por Guardião)': ("time alive under some Royal Guard's %s (up to 5 per Guard)", 'tiempo vivo con %s de algún Guardia Real (hasta 5 por Guardia)'),
    '%s de luta (%s) com vaga livre e membro vivo, sem proteção e ao alcance; em média %s vaga(s) vazia(s) nesse tempo': ('%s of the fight (%s) with a free slot and a living member unprotected and in range; on average %s empty slot(s) in that time', '%s de pelea (%s) con lugar libre y un miembro vivo, sin protección y al alcance; en promedio %s lugar(es) vacío(s) en ese tiempo'),
    'XP de MVP': ('MVP XP', 'XP de MVP'),
    '%d MVP(s)': ('%d MVP(s)', '%d MVP(s)'),
    'acabou ou foi refeito': ('ended or was recast', 'terminó o se volvió a lanzar'),
    'o Guardião Real morreu': ('the Royal Guard died', 'el Guardia Real murió'),
    'troca de mapa': ('map change', 'cambio de mapa'),
    'ficou longe demais (mais de %d células)': ('too far away (more than %d cells)', 'se alejó demasiado (más de %d celdas)'),
    '%s de %s': ('%s of %s', '%s de %s'),
    '%s: protegido por %s': ('%s: protected by %s', '%s: protegido por %s'),
    '%s: saiu': ('%s: ended', '%s: terminó'),
    'Nível de base': ('Base level', 'Nivel base'),
    'Sexo': ('Sex', 'Sexo'),
    'Clã': ('Guild', 'Clan'),
    'Cargo no clã': ('Guild position', 'Cargo en el clan'),
    'No grupo': ('In the party', 'En el grupo'),
    'Mapa': ('Map', 'Mapa'),
    'Chapéu de cima': ('Upper headgear', 'Sombrero superior'),
    'Chapéu do meio': ('Middle headgear', 'Sombrero del medio'),
    'Chapéu de baixo': ('Lower headgear', 'Sombrero inferior'),
})

CATALOG.update({
    '1º': ('1st', '1.º'),
    '2º': ('2nd', '2.º'),
    '3º': ('3rd', '3.º'),
    'qualquer um': ('anyone', 'cualquiera'),
    'vez do %s': ("%s's turn", 'turno del %s'),
    'vez de qualquer um': ("anyone's turn", 'turno de cualquiera'),
    'vez do %s, se o grupo divide os itens': ("%s's turn, if the party shares items",
                                              'turno del %s, si el grupo reparte los objetos'),
    'pegou antes da vez': ('picked up before their turn', 'lo recogió antes de su turno'),
    'ninguém à vista': ('no one in sight', 'nadie a la vista'),
    'ficou no chão': ('left on the ground', 'quedó en el suelo'),
    'morto': ('dead', 'muerto'),
    'vivo': ('alive', 'vivo'),
    'MVP e saque': ('MVP and loot', 'MVP y botín'),
    'MVP e saque — %s': ('MVP and loot — %s', 'MVP y botín — %s'),
    'Conta do MVP': ('MVP score', 'Cuenta del MVP'),
    'Na hora': ('At the kill', 'En el momento'),
    'Bônus do 1º': ('First-hit bonus', 'Bono del 1.º'),
    'Conta do saque': ('Loot score', 'Cuenta del botín'),
    'Saque': ('Loot', 'Botín'),
    'Item do chefe': ('Boss item', 'Objeto del jefe'),
    'Depois de': ('After', 'Después de'),
    'De quem era a vez': ('Whose turn it was', 'De quién era el turno'),
    'o chefe da luta escolhida não morreu no recorte': ('the boss of the chosen fight did not die in the range',
                                                        'el jefe de la pelea elegida no murió en el recorte'),
    'MVP: %s, com a maior conta de dano causado + dano recebido dos ataques normais do chefe (%s) entre quem estava '
    'vivo quando ele morreu.': (
        "MVP: %s, with the highest damage dealt + damage taken from the boss's normal attacks (%s) among those alive "
        "when it died.",
        'MVP: %s, con la mayor cuenta de daño causado + daño recibido de los ataques normales del jefe (%s) entre '
        'quienes estaban vivos cuando murió.'),
    '%s tinha a maior conta (%s), mas estava morto na hora: quem está morto não ganha MVP.': (
        '%s had the highest score (%s) but was dead at the kill: the dead do not get MVP.',
        '%s tenía la mayor cuenta (%s), pero estaba muerto en el momento: quien está muerto no gana el MVP.'),
    'A conta que deu o MVP foi a do homúnculo ou do mascote de %s (eles têm conta própria).': (
        "The score that won MVP was %s's homunculus or pet (they have their own score).",
        'La cuenta que dio el MVP fue la del homúnculo o la mascota de %s (tienen cuenta propia).'),
    'O anúncio de MVP não veio no replay.': ('The MVP announcement is not in the replay.',
                                             'El anuncio de MVP no vino en el replay.'),
    'O jogo confirmou: o anúncio de MVP foi para %s.': ('The game confirmed it: the MVP announcement went to %s.',
                                                        'El juego lo confirmó: el anuncio de MVP fue para %s.'),
    'O jogo anunciou %s como MVP: a conta daqui não bate (dano fora da tela, ou alguém que saiu do mapa ou estava '
    'morto sem o replay mostrar).': (
        'The game announced %s as MVP: the count here does not match (damage off screen, or someone who left the map '
        'or was dead without the replay showing it).',
        'El juego anunció a %s como MVP: la cuenta de aquí no coincide (daño fuera de la pantalla, o alguien que salió '
        'del mapa o estaba muerto sin que el replay lo muestre).'),
    'Prêmio de MVP direto na sua bolsa: %s.': ('MVP prize straight into your bag: %s.',
                                               'Premio de MVP directo a tu bolsa: %s.'),
    '%s não é MVP: não há prêmio de MVP, só a vez de pegar os itens.': (
        '%s is not an MVP: there is no MVP prize, only the turns to pick up the items.',
        '%s no es MVP: no hay premio de MVP, solo los turnos para recoger los objetos.'),
    'Conta só o dano na forma que morreu: o jogo decide pelo registro do monstro que morreu, e cada fase é um monstro '
    'novo.': (
        'Only damage on the form that died counts: the game decides by the log of the monster that died, and each '
        'phase is a new monster.',
        'Solo cuenta el daño en la forma que murió: el juego decide por el registro del monstruo que murió, y cada fase '
        'es un monstruo nuevo.'),
    '%s foi o primeiro a bater ou a apanhar do chefe: ganhou 30%% do dano total (+%s) na conta do saque (não na do '
    'MVP).': (
        '%s was the first to hit or be hit by the boss: got 30%% of the total damage (+%s) in the loot score (not in '
        'the MVP one).',
        '%s fue el primero en golpear o recibir golpes del jefe: ganó el 30%% del daño total (+%s) en la cuenta del '
        'botín (no en la del MVP).'),
    'Quem começou foi %s, mas estava morto na hora: o bônus passou para o próximo da lista.': (
        '%s started the fight but was dead at the kill: the bonus went to the next one in the list.',
        'Quien empezó fue %s, pero estaba muerto en el momento: el bono pasó al siguiente de la lista.'),
    'O grupo divide os itens: quem é do grupo de um dos três pega na vez dele.': (
        "The party shares items: anyone in the party of one of the three picks up on that player's turn.",
        'El grupo reparte los objetos: quien es del grupo de uno de los tres recoge en su turno.'),
    'O replay não trouxe se o grupo divide os itens: quem pegou cedo só podia se dividisse (quem é do grupo de um dos '
    'três pega na vez dele).': (
        "The replay did not say whether the party shares items: whoever picked up early could only do so if it did "
        "(anyone in the party of one of the three picks up on that player's turn).",
        'El replay no trajo si el grupo reparte los objetos: quien recogió temprano solo podía si lo hacía (quien es '
        'del grupo de uno de los tres recoge en su turno).'),
    'Algum item foi pego antes da vez de quem pegou: o dano de alguém pode ter ficado fora da tela.': (
        "An item was picked up before the picker's turn: someone's damage may have been off screen.",
        'Algún objeto se recogió antes del turno de quien lo recogió: el daño de alguien puede haber quedado fuera de '
        'la pantalla.'),
})

CATALOG.update({
    'Gargalos': ('Bottlenecks', 'Cuellos de botella'),
    'o que mais segura': ('what holds back the most', 'lo que más frena'),
    'A: %s': ('A: %s', 'A: %s'),
    'B: %s': ('B: %s', 'B: %s'),
    'Esperando recarga': ('Waiting for cooldown', 'Esperando la recarga'),
    'Animação (ASPD)': ('Animation (ASPD)', 'Animación (ASPD)'),
    'Intervalo fixo (animação ou macro)': ('Fixed gap (animation or macro)', 'Intervalo fijo (animación o macro)'),
    'Acima do seu melhor (você ou a macro)': ('Above your best (you or the macro)',
                                              'Por encima de tu mejor (tú o la macro)'),
    'Lag (rede)': ('Lag (network)', 'Lag (red)'),
    'Processamento (FPS e travadas)': ('Processing (FPS and freezes)', 'Procesamiento (FPS y congelamientos)'),
    'Ações por segundo (o servidor aceita até 7)': ('Actions per second (the server accepts up to 7)',
                                                    'Acciones por segundo (el servidor acepta hasta 7)'),
    '%s · acima do seu melhor': ('%s · above your best', '%s · por encima de tu mejor'),
    'FPS (média)': ('FPS (average)', 'FPS (promedio)'),
    'FPS no pior segundo': ('FPS in the worst second', 'FPS en el peor segundo'),
    'Travadas do jogo (0,3 s ou mais)': ('Game freezes (0.3 s or more)', 'Congelamientos del juego (0,3 s o más)'),
    'Maior travada': ('Longest freeze', 'Mayor congelamiento'),
})

CATALOG.update({
    'Limpar todos': ('Clear all', 'Borrar todas'),
    'Limpar todos os testes': ('Clear all tests', 'Borrar todas las pruebas'),
    'Apagar os %d testes salvos? Não dá para desfazer.': ('Delete the %d saved tests? This cannot be undone.',
                                                          '¿Borrar las %d pruebas guardadas? No se puede deshacer.'),
})

CATALOG.update({
    'Animação de ataque (ASPD)': ('Attack animation (ASPD)', 'Animación de ataque (ASPD)'),
    'Animação da skill (não depende da ASPD)': ('Skill animation (ASPD does not change it)',
                                                'Animación de la habilidad (no depende del ASPD)'),
    'Transformado (Jitterbug e outras)': ('Transformed (Jitterbug and others)', 'Transformado (Jitterbug y otras)'),
    'pós-conjuração': ('after-cast delay', 'retraso posterior'),
    'recarga': ('cooldown', 'recarga'),
    'ASPD': ('ASPD', 'ASPD'),
    'animação': ('animation', 'animación'),
    'transformado': ('transformed', 'transformado'),
    'lag': ('lag', 'lag'),
    'processamento': ('processing', 'procesamiento'),
    'você': ('you', 'tú'),
    '%s (repetida)': ('%s (repeated)', '%s (repetida)'),
    'Tentativas fora de ordem (o jogo recusou)': ('Out-of-order attempts (refused by the game)',
                                                  'Intentos fuera de orden (el juego los rechazó)'),
    'Tempo perdido com combo fora de ordem': ('Time lost to out-of-order combos',
                                              'Tiempo perdido por combos fuera de orden'),
    'Tempo transformado (Jitterbug e outras)': ('Time transformed (Jitterbug and others)',
                                                'Tiempo transformado (Jitterbug y otras)'),
    '%s (fora: %s)': ('%s (outside: %s)', '%s (fuera: %s)'),
    'Ações por segundo transformado': ('Actions per second while transformed',
                                       'Acciones por segundo transformado'),
    'Dano por segundo transformado': ('Damage per second while transformed', 'Daño por segundo transformado'),
    'Combo: %s': ('Combo: %s', 'Combo: %s'),
    'Voltas': ('Rounds', 'Vueltas'),
    'Tempo por volta': ('Time per round', 'Tiempo por vuelta'),
    'Melhor volta': ('Best round', 'Mejor vuelta'),
    'Dano por segundo nas voltas': ('Damage per second in the rounds', 'Daño por segundo en las vueltas'),
    'Espera para a macro (o mais rápido que o jogo aceitou + 0,03 s)': (
        'Macro wait (the fastest the game accepted + 0.03 s)',
        'Espera para la macro (lo más rápido que el juego aceptó + 0,03 s)'),
})

CATALOG.update({
    'Fora de ordem (o jogo recusou)': ('Out of order (refused by the game)', 'Fuera de orden (el juego lo rechazó)'),
    'Tempo perdido fora de ordem': ('Time lost out of order', 'Tiempo perdido fuera de orden'),
    'Tempo transformado': ('Time transformed', 'Tiempo transformado'),
    'conjuração': ('casting', 'lanzamiento'),
})

# aba Testes: voltas completas, recusas depois de golpe perdido, esperas pela ASPD mais baixa, ping, ASPD (teste8)
CATALOG.update({
    'Animação da skill': ('Skill animation', 'Animación de la habilidad'),
    'Voltas completas': ('Complete rounds', 'Vueltas completas'),
    '%d de %d (%s)': ('%d of %d (%s)', '%d de %d (%s)'),
    'Passos perdidos': ('Lost steps', 'Pasos perdidos'),
    'Dano perdido': ('Damage lost', 'Daño perdido'),
    'Mínimo do jogo por volta': ('Game minimum per round', 'Mínimo del juego por vuelta'),
    'Folga sobre o mínimo': ('Margin over the minimum', 'Margen sobre el mínimo'),
    'Espera para a macro (o mínimo do jogo com a ASPD mais baixa do teste + 0,03 s)': (
        "Macro wait (the game's minimum at the test's lowest ASPD + 0.03 s)",
        'Espera para la macro (el mínimo del juego con la ASPD más baja de la prueba + 0,03 s)'),
    'Volta com essas esperas': ('Round with these waits', 'Vuelta con estas esperas'),
    'ASPD usada (a mais baixa do teste)': ("ASPD used (the test's lowest)", 'ASPD usada (la más baja de la prueba)'),
    'Ping estimado': ('Estimated ping', 'Ping estimado'),
    'Recusadas depois de um golpe perdido': ('Refused after a lost command', 'Rechazadas tras un golpe perdido'),
    'A ASPD dos dois testes é diferente (A %s, B %s): tempos, esperas e dano não são comparáveis.': (
        'The two tests have different ASPD (A %s, B %s): times, waits and damage are not comparable.',
        'La ASPD de las dos pruebas es distinta (A %s, B %s): tiempos, esperas y daño no son comparables.'),
    'A ASPD mudou durante o teste %s (%s): compare com cuidado; as esperas para a macro usam a mais baixa.': (
        'ASPD changed during test %s (%s): compare with care; the macro waits use the lowest.',
        'La ASPD cambió durante la prueba %s (%s): compara con cuidado; las esperas para la macro usan la más baja.'),
    'Teste %s: golpes perdidos com as voltas no mínimo do jogo. A macro está mais rápida que o jogo e os comandos se '
    'acumulam; use as esperas para a macro abaixo.': (
        'Test %s: hits lost with the rounds at the game minimum. The macro runs faster than the game and the commands '
        'pile up; use the macro waits below.',
        'Prueba %s: golpes perdidos con las vueltas en el mínimo del juego. La macro va más rápido que el juego y los '
        'comandos se acumulan; usa las esperas para la macro de abajo.'),
    'Teste %s: houve passos perdidos. Uma skill apertada antes do fim da espera fica na fila do cliente e pode se '
    'perder quando a macro repete; use as esperas para a macro abaixo.': (
        'Test %s: some steps were lost. A skill pressed before the wait ends waits in the client queue and can be lost '
        'when the macro repeats; use the macro waits below.',
        'Prueba %s: hubo pasos perdidos. Una habilidad pulsada antes del fin de la espera queda en la cola del cliente '
        'y puede perderse cuando la macro repite; usa las esperas para la macro de abajo.'),
    'Não atacou/não usou habilidade': ('Did not attack/did not use a skill', 'No atacó/no usó habilidad'),
    'Para onde foi o tempo entre uma skill e a próxima (a soma dá 100%).': (
        'Where the time between one skill and the next went (it adds up to 100%).',
        'A dónde fue el tiempo entre una habilidad y la siguiente (suma 100%).'),
    'Não atacou/não usou habilidade: o jogo já deixava agir, mas você ou a macro ainda não tinha apertado a '
    'próxima.': (
        'Did not attack/did not use a skill: the game already allowed the next action, but you or the macro had not '
        'pressed it yet.',
        'No atacó/no usó habilidad: el juego ya permitía actuar, pero tú o la macro aún no habían pulsado la '
        'siguiente.'),
    'Como estava o teste': ('Test conditions', 'Cómo estaba la prueba'),
    '%s (sem dano)': ('%s (no damage)', '%s (sin daño)'),
    'animação fixa': ('fixed animation', 'animación fija'),
    'Apertou cedo e o jogo recusou': ('Pressed too early, refused by the game', 'Pulsó antes y el juego lo rechazó'),
    'apertou cedo': ('pressed too early', 'pulsó antes'),
    '%d em %s': ('%d in %s', '%d en %s'),
    'animação que encurta com a ASPD': ('animation that shortens with ASPD', 'animación que se acorta con la ASPD'),
    'pós %s': ('after-cast %s', 'post-conj. %s'),
    'ASPD %s': ('ASPD %s', 'ASPD %s'),
    'Em cada passo, ao lado do tempo, quanto a pós-conjuração e a ASPD pediam. Quando a animação da skill pede mais '
    'que elas, reduzir a pós-conjuração ou subir a ASPD não acelera o passo.': (
        'Next to each step\'s time: how long the after-cast delay and the ASPD asked for. When the skill animation '
        'asks for more, cutting the after-cast delay or raising the ASPD does not speed up the step.',
        'En cada paso, junto al tiempo, cuánto pedían la post-conjuración y la ASPD. Cuando la animación de la '
        'habilidad pide más, reducir la post-conjuración o subir la ASPD no acelera el paso.'),
    'Animação fixa: o passo não mudou com a ASPD diferente dos dois testes. Animação que encurta com a ASPD: ficou '
    'mais rápida com mais ASPD.': (
        'Fixed animation: the step did not change with the different ASPD of the two tests. Animation that shortens '
        'with ASPD: it got faster with more ASPD.',
        'Animación fija: el paso no cambió con la ASPD distinta de las dos pruebas. Animación que se acorta con la '
        'ASPD: fue más rápida con más ASPD.'),
    'Apertou antes da hora (o jogo recusou)': ('Pressed too early (refused by the game)',
                                               'Pulsó antes de tiempo (el juego lo rechazó)'),
    'A ASPD dos dois testes é diferente (A %s, B %s). Se não era isso que você queria testar, tempos, esperas e '
    'dano não são comparáveis.': (
        'The two tests have different ASPD (A %s, B %s). If that is not what you meant to test, times, waits and '
        'damage are not comparable.',
        'La ASPD de las dos pruebas es distinta (A %s, B %s). Si no era eso lo que querías probar, tiempos, esperas y '
        'daño no son comparables.'),
    'sem dano': ('no damage', 'sin daño'),
    'Ping': ('Ping', 'Ping'),
    'FPS': ('FPS', 'FPS'),
    'estimado': ('estimated', 'estimado'),
    'pior: %d': ('worst: %d', 'peor: %d'),
})

# a Transformação Grand Pere da Carta Jitterbug (o "piano") e as outras transformações de carta: nome, efeito, Linha
# do tempo e Buffs
CATALOG.update({
    'Grand Pere': ('Grand Pere', 'Gran Pere'),       # o nome do monstro no jogo em cada idioma
    'Transformação %s': ('%s Transformation', 'Transformación %s'),
    'transformado em %s': ('transformed into %s', 'transformado en %s'),
    # os bônus sorteados do Anel dos Nibelungos (meter.RING_EFFECTS)
    'Velocidade de ataque +20%': ('Attack speed +20%', 'Velocidad de ataque +20%'),
    'Dano físico racial +20%': ('Physical damage vs. all races +20%', 'Daño físico contra todas las razas +20%'),
    'Dano mágico +20%': ('Magic damage +20%', 'Daño mágico +20%'),
    'HP máx. +30%': ('Max HP +30%', 'HP máx. +30%'),
    'SP máx. +30%': ('Max SP +30%', 'SP máx. +30%'),
    'Todos os atributos +15': ('All stats +15', 'Todos los atributos +15'),
    'Precisão +50': ('HIT +50', 'PREC +50'),
    'Esquiva +50': ('FLEE +50', 'EVA +50'),
    'Custo de SP das habilidades -30%': ('Skill SP cost -30%', 'Costo de SP de las habilidades -30%'),
    'Regen. natural de HP +100%': ('Natural HP recovery +100%', 'Recuperación natural de HP +100%'),
    'Regen. natural de SP +100%': ('Natural SP recovery +100%', 'Recuperación natural de SP +100%'),
    '+200% de dano físico e mágico contra Neutro e cura de 2.000 HP ao começar; dura 5 s (a carta diz 6). Vem da '
    'Carta Jitterbug com as Cartas Pere Cantante e Pere Dançante': (
        '+200% physical and magic damage against Neutral and a 2,000 HP heal when it starts; lasts 5 s (the card '
        'says 6). It comes from the Jitterbug Card with the Singing Pere and Playing Pere Cards',
        '+200% de daño físico y mágico contra Neutro y cura 2.000 de HP al empezar; dura 5 s (la carta dice 6). Viene '
        'de la Carta Jitterbug con las Cartas Pere Cantante y Pere Bailarín'),
    'Transformação de uma carta ou item ao atacar: o efeito é o do item': (
        "Transformation from a card or item when attacking: the effect is the item's",
        'Transformación de una carta u objeto al atacar: el efecto es el del objeto'),
    'Transformação de uma carta ou item ao atacar (a Transformação Grand Pere, da Carta Jitterbug: +200% de dano '
    'contra Neutro por 5 s)': (
        'Transformation from a card or item when attacking (the Grand Pere Transformation, from the Jitterbug Card: '
        '+200% damage against Neutral for 5 s)',
        'Transformación de una carta u objeto al atacar (la Transformación Gran Pere, de la Carta Jitterbug: +200% '
        'de daño contra Neutro por 5 s)'),
    'ativou 1 vez': ('triggered once', 'se activó 1 vez'),
    'ativou %d vezes': ('triggered %d times', 'se activó %d veces'),
    'Golpe dado transformado': ('Hit while transformed', 'Golpe dado transformado'),
    'Nos jogadores': ('On players', 'En los jugadores'),
})

# teste14: nomes curtos na Linha do tempo, quem a Redenção protegia e o saque separado do MVP (2026-11-25)
CATALOG.update({
    'Transformação': ('Transformation', 'Transformación'),
    'Transformação começou': ('Transformation started', 'Transformación empezó'),
    'Transformação acabou': ('Transformation ended', 'Transformación terminó'),
    'Protegidos: %s': ('Protected: %s', 'Protegidos: %s'),
    'logo': ('right away', 'de inmediato'),
    'a partir de %d s': ('from %d s', 'desde %d s'),
    'pelo grupo': ('through the party', 'por el grupo'),
    'prêmio na bolsa: %s': ('prize in the bag: %s', 'premio en la bolsa: %s'),
    'morto: sem vez': ('dead: no turn', 'muerto: sin turno'),
    'Ficou com': ('Got', 'Se quedó con'),
    'Vez de pegar': ('Turn to pick up', 'Turno para recoger'),
    'O MVP não tira nada do saque: os itens do chefe seguem a conta do saque, abaixo.': (
        "The MVP takes nothing from the loot: the boss's items follow the loot score, below.",
        'El MVP no quita nada del botín: los objetos del jefe siguen la cuenta del botín, abajo.'),
    'Vez de pegar os itens do chefe: %s; depois de 7 s, qualquer um.': (
        "Turn to pick up the boss's items: %s; after 7 s, anyone.",
        'Turno para recoger los objetos del jefe: %s; después de 7 s, cualquiera.'),
    'ninguém pegou: %s': ('no one picked up: %s', 'nadie recogió: %s'),
    'Quem ficou com o quê: %s.': ('Who got what: %s.', 'Quién se quedó con qué: %s.'),
    'Nenhum item do chefe caiu no chão à vista nesta gravação.': (
        'No boss item dropped on the ground in sight in this recording.',
        'Ningún objeto del jefe cayó al suelo a la vista en esta grabación.'),
})

# Dedo Duro: filtro por fase e Lex Aeterna no Betelgeuse (2026-11-25)
CATALOG.update({
    'Só o que faltou (abaixo de 50% nesta fase)': ('Only what was missing (below 50% in this phase)',
                                                   'Solo lo que faltó (por debajo del 50% en esta fase)'),
    'Só %s (e o que vale para a luta inteira).': ('Only %s (and what applies to the whole fight).',
                                                  'Solo %s (y lo que vale para la pelea completa).'),
    'o ideal é usar sem parar; nenhuma na luta toda é erro': (
        'ideally used nonstop; none in the whole fight is a mistake',
        'lo ideal es usarla sin parar; ninguna en toda la pelea es un error'),
    'a gravação começou com a luta andando: uma Lex de antes não aparece': (
        'the recording started with the fight under way: a Lex from before does not show',
        'la grabación empezó con la pelea en curso: una Lex de antes no aparece'),
    'usadas: %d · golpes dobrados: %d': ('used: %d · hits doubled: %d', 'usadas: %d · golpes duplicados: %d'),
    'ninguém pôs %s no chefe nesta luta; pelo menos uma tem que ser usada (o ideal é usar sem parar)': (
        'no one put %s on the boss in this fight; at least one has to be used (ideally nonstop)',
        'nadie puso %s en el jefe en esta pelea; hay que usar al menos una (lo ideal es sin parar)'),
})

# Linha do tempo: o Ganbantein e a fúria sempre com nome; a Quebra Aleatória e a Remover Equipamento Sombrio na
# faixa do chefe só quando pegaram (2026-11-25)
CATALOG.update({
    'quebrou: %s': ('broke: %s', 'rompió: %s'),
    'nada quebrou (com Revestir)': ('nothing broke (chemical protection on)', 'nada se rompió (con protección química)'),
    'nada quebrou': ('nothing broke', 'nada se rompió'),
    'tirou equipamento sombrio por %s': ('removed shadow gear for %s', 'quitó equipo sombrío por %s'),
    'nada tirou (com Proteção Shadow)': ('nothing removed (shadow protection on)',
                                         'no quitó nada (con protección sombría)'),
    'nada tirou': ('nothing removed', 'no quitó nada'),
    'Fúria': ('Fury', 'Furia'),
    'saiu de cima da área selada e liberou todo o poder por um breve período': (
        'left the sealed area and unleashed all its power for a short time',
        'salió del área sellada y liberó todo su poder por un breve período'),
})

# Linha do tempo: janela da troca de fase do Betelgeuse e mortes em faixa (2026-11-25)
CATALOG.update({
    'Janela de dano': ('Damage window', 'Ventana de daño'),
    'de %s a %s (entre duas conferências do servidor, a cada 2 s)': (
        'from %s to %s (between two server checks, every 2 s)',
        'de %s a %s (entre dos verificaciones del servidor, cada 2 s)'),
    'vida %s': ('HP %s', 'vida %s'),
    'limite %d%%': ('limit %d%%', 'límite %d%%'),
    'limite passado às %s, %s antes da conferência': ('limit passed at %s, %s before the check',
                                                       'límite superado a las %s, %s antes de la verificación'),
    'nasceu às %s, %s antes da conferência': ('born at %s, %s before the check',
                                               'nació a las %s, %s antes de la verificación'),
    'o limite de %d%% foi passado nesse intervalo': ('the %d%% limit was passed in this interval',
                                                     'el límite del %d%% se superó en este intervalo'),
    'chefe morto às %s': ('boss killed at %s', 'jefe muerto a las %s'),
    'Mortos: %s': ('Dead: %s', 'Muertos: %s'),
})

CATALOG.update({
    # aba Testes, teste25: a ida e volta da tecla e os 4 grupos dos gargalos
    'Ida e volta ao servidor (ping)': ('Round trip to the server (ping)', 'Ida y vuelta al servidor (ping)'),
    'ida e volta': ('round trip', 'ida y vuelta'),
    'Gargalos do personagem': ('Character bottlenecks', 'Límites del personaje'),
    'Gargalos do computador, rede ou jogo': ('Computer, network or game', 'Computadora, red o juego'),
    'Recargas e animações (já com a ASPD)': ('Cooldowns and animations (with ASPD)',
                                             'Recargas y animaciones (con la ASPD)'),
    'Demora do jogador': ('Player delay', 'Demora del jugador'),
    'Total dos 4 grupos': ('Total of the 4 groups', 'Total de los 4 grupos'),
    'Total da sessão': ('Session total', 'Total de la sesión'),
    '%s perdidos · %s de %s': ('%s lost · %s of %s', '%s perdidos · %s de %s'),
    'Quanto tempo você perdeu com cada coisa entre uma skill e a próxima, e quanto isso é da sessão. Os 4 grupos somam '
    'a sessão inteira (100%), e cada grupo é a soma das linhas logo abaixo dele.': (
        'How much time you lost to each thing between one skill and the next, and how much of the session that is. The '
        '4 groups add up to the whole session (100%), and each group is the sum of the lines right below it.',
        'Cuánto tiempo perdiste con cada cosa entre una habilidad y la siguiente, y cuánto es eso de la sesión. Los 4 '
        'grupos suman la sesión entera (100%), y cada grupo es la suma de las líneas justo debajo de él.'),
    'Quanto tempo da luta cada coisa segurou, de uma skill até a próxima. Os 4 grupos somam o tempo todo, e cada grupo '
    'é a soma das linhas logo abaixo dele.': (
        'How much of the fight each thing held back, from one skill to the next. The 4 groups add up to the whole time, '
        'and each group is the sum of the lines right below it.',
        'Cuánto tiempo de la pelea retuvo cada cosa, de una habilidad a la siguiente. Los 4 grupos suman todo el '
        'tiempo, y cada grupo es la suma de las líneas justo debajo de él.'),
    'No teste %s os pacotes chegaram amontoados (%d esperas mais curtas que a recarga da skill, o que não existe no '
    'servidor): ping alto ou rede instável. O tempo de cada espera fica distorcido e a divisão abaixo não é '
    'confiável; o total de ações por segundo vale.': (
        'In test %s the packets arrived bunched up (%d waits shorter than the skill cooldown, which cannot happen on '
        'the server): high ping or an unstable network. Each wait\'s time is distorted and the split below is not '
        'reliable; the total actions per second still holds.',
        'En la prueba %s los paquetes llegaron amontonados (%d esperas más cortas que la recarga de la habilidad, lo '
        'que no existe en el servidor): ping alto o red inestable. El tiempo de cada espera queda distorsionado y la '
        'división de abajo no es confiable; el total de acciones por segundo vale.'),
    'Para onde foi o tempo entre uma skill e a próxima, com os segundos na luta toda. Os 4 grupos somam 100%, e cada '
    'grupo é a soma das linhas logo abaixo dele.': (
        'Where the time between one skill and the next went, with the seconds over the whole fight. The 4 groups add '
        'up to 100%, and each group is the sum of the lines right below it.',
        'A dónde fue el tiempo entre una habilidad y la siguiente, con los segundos de toda la pelea. Los 4 grupos '
        'suman 100%, y cada grupo es la suma de las líneas justo debajo de él.'),
})

# aba Produtividade e modo produção (teste31)
CATALOG.update({
    '%s: %s por minuto em produção · %d min': ('%s: %s per minute of production · %d min',
                                               '%s: %s por minuto en producción · %d min'),
    '1 criação': ('1 craft', '1 creación'),
    '%s criações': ('%s crafts', '%s creaciones'),
    'A aba conta o que você cria com Preparar Poção, Culinária Avançada, Farmacologia Avançada e Manipular Poção: '
    'cada item por minuto, de onde veio o material, quanto custou e onde foi o tempo. Ao vivo, a primeira criação '
    'pergunta no widget se você quer começar a sessão de produção. Antes de produzir, confira a Bancada de Poções ao '
    'lado.': (
        'This tab counts what you craft with the four crafting skills (potions, elixirs and cooking): each item per '
        'minute, where the materials came from, what they cost and where the time went. Live, the first craft asks in '
        'the widget whether you want to start the production session. Before crafting, check the Potion Bench next to '
        'it.',
        'La pestaña cuenta lo que creas con las cuatro habilidades de creación (pociones, elixires y cocina): cada '
        'ítem por minuto, de dónde vino el material, cuánto costó y a dónde fue el tiempo. En vivo, la primera '
        'creación pregunta en el widget si quieres empezar la sesión de producción. Antes de producir, revisa la Mesa '
        'de Pociones al lado.'),
    'Produtividade ao longo da sessão': ('Productivity over the session', 'Productividad a lo largo de la sesión'),
    'Rendimento por criação': ('Yield per craft', 'Rendimiento por creación'),
    'Custo e lucro': ('Cost and profit', 'Costo y ganancia'),
    'Material': ('Materials', 'Material'),
    'Os números marcados "do replay" vêm da gravação (níveis das skills, nível de base e atributos com os buffs da '
    'última criação; o desconto, da lista de compra do NPC). Troque o que estiver errado: fica guardado para este '
    'personagem.': (
        'The numbers marked "from replay" come from the recording (skill levels, base level and stats with the buffs '
        'of the last craft; the discount, from the NPC\'s buy list). Change anything that is wrong: it is saved for '
        'this character.',
        'Los números marcados "de la repetición" vienen de la grabación (niveles de las habilidades, nivel base y '
        'atributos con los buffs de la última creación; el descuento, de la lista de compra del NPC). Cambia lo que '
        'esté mal: queda guardado para este personaje.'),
    'Ao vivo, a primeira criação com Preparar Poção, Culinária Avançada, Farmacologia Avançada ou Manipular Poção abre '
    'no widget o cartão "Deseja iniciar sessão de produção?". Em produção, o widget mostra só o que importa para a '
    'criação, nas linhas que você escolher aqui, na ordem daqui. O ✕ do cartão recusa só aquela gravação.': (
        'Live, the first craft with one of the four crafting skills opens the card "Start a production session?" in '
        'the widget. In production, the widget shows only what matters for crafting, in the lines you pick here, in '
        'this order. The card\'s ✕ declines only that recording.',
        'En vivo, la primera creación con una de las cuatro habilidades de creación abre en el widget la tarjeta '
        '"¿Iniciar sesión de producción?". En producción, el widget muestra solo lo que importa para la creación, en '
        'las líneas que elijas aquí, en este orden. La ✕ de la tarjeta rechaza solo esa grabación.'),
    'Produtividade': ('Productivity', 'Productividad'),
    'Sessão': ('Session', 'Sesión'),
    'Nenhuma criação neste replay.': ('No crafting in this replay.', 'Ninguna creación en esta repetición.'),
    'Sem replay aberto.': ('No replay open.', 'Sin repetición abierta.'),
    'Sessão de produção': ('Production session', 'Sesión de producción'),
    'por minuto': ('per minute', 'por minuto'),
    'Onde foi o tempo (da primeira criação à última)': ('Where the time went (from the first craft to the last)',
                                                        'A dónde fue el tiempo (de la primera creación a la última)'),
    '%d por criação em %s de %s (%s)': ('%d per craft in %s of %s (%s)', '%d por creación en %s de %s (%s)'),
    'Material não existe: %s': ('No materials: %s', 'Sin material: %s'),
    'Fracassos: %s': ('Failures: %s', 'Fracasos: %s'),
    'Minuto %d · %s–%s': ('Minute %d · %s–%s', 'Minuto %d · %s–%s'),
    'Bancada de Poções': ('Potion Bench', 'Mesa de Pociones'),
    'Confira o nível de classe: ele vem de um campo do replay que ainda não foi conferido com o jogo.': (
        'Check the job level: it comes from a replay field that has not been checked against the game yet.',
        'Revisa el nivel de clase: viene de un campo de la repetición que aún no se comprobó con el juego.'),
    'custo %s z por criação · %s z por unidade': ('cost %s z per craft · %s z per unit',
                                                 'costo %s z por creación · %s z por unidad'),
    'Materiais': ('Materials', 'Materiales'),
    'Produtos (preço de venda)': ('Products (selling price)', 'Productos (precio de venta)'),
    'minuto da gravação (início às %s)': ('minute of the recording (started at %s)',
                                          'minuto de la grabación (inicio a las %s)'),
    '%s · média %s': ('%s · average %s', '%s · promedio %s'),
    'fórmula: %s em média · chance de %d: %s': ('formula: %s on average · chance of %d: %s',
                                                'fórmula: %s en promedio · probabilidad de %d: %s'),
    'sem fórmula conhecida para este item': ('no known formula for this item', 'sin fórmula conocida para este ítem'),
    'mensagens "Sucesso": %s': ('"Success" messages: %s', 'mensajes "Éxito": %s'),
    'Fora da conta: %s %s tirados do %s aos %s (não foram criados aqui)': (
        'Not counted: %s %s taken from the %s at %s (not crafted here)',
        'Fuera de la cuenta: %s %s sacados del %s a los %s (no se crearon aquí)'),
    'Gasto na loja (preços da lista do NPC no replay): %s z': ('Spent at the shop (NPC list prices in the replay): %s z',
                                                              'Gastado en la tienda (precios de la lista del NPC en la '
                                                              'repetición): %s z'),
    'Lucro estimado da sessão: %s z': ('Estimated session profit: %s z', 'Ganancia estimada de la sesión: %s z'),
    'E se eu usar:': ('What if I use:', 'Y si uso:'),
    'sem replay aberto: os números ficam guardados como padrão': ('no replay open: the numbers are saved as the default',
                                                                  'sin repetición abierta: los números quedan '
                                                                  'guardados como predeterminados'),
    'Farmacologia Avançada: A = %d + 30~150%s · B = taxa + %d · máximo %d      Manipular Poção: A = %d + 50~200 · B = '
    'taxa + %d · máximo %d': (
        'Farmacologia Avançada: A = %d + 30~150%s · B = rate + %d · max %d      Manipular Poção: A = %d + 50~200 · B '
        '= rate + %d · max %d',
        'Farmacologia Avançada: A = %d + 30~150%s · B = tasa + %d · máximo %d      Manipular Poção: A = %d + 50~200 '
        '· B = tasa + %d · máximo %d'),
    'esperado %s por criação': ('%s expected per craft', 'esperado %s por creación'),
    ' · %d sem preço': (' · %d without price', ' · %d sin precio'),
    '%s: %s de sucesso': ('%s: %s success', '%s: %s de éxito'),
    'Conta do rAthena: 3% por nível da skill, 0,5% por nível de Pesquisa de Poções, 0,2% por nível de classe, 0,1% '
    'por DES e por SOR, 0,05% por INT, e o bônus de cada poção.': (
        'rAthena formula: 3% per skill level, 0.5% per level of Potion Research, 0.2% per job level, 0.1% per DEX and '
        'per LUK, 0.05% per INT, plus each potion\'s bonus.',
        'Cuenta de rAthena: 3% por nivel de la habilidad, 0,5% por nivel de Investigación de Pociones, 0,2% por nivel '
        'de clase, 0,1% por DES y por SUE, 0,05% por INT, y el bono de cada poción.'),
    'A fórmula da browiki tem lacunas e a dificuldade de cada prato não é conhecida: a aba Sessão mostra quanto saiu '
    'por criação nas suas gravações.': (
        'The wiki formula has gaps and each dish\'s difficulty is unknown: the Session tab shows how many came out per '
        'craft in your recordings.',
        'La fórmula de la wiki tiene vacíos y la dificultad de cada plato no se conoce: la pestaña Sesión muestra '
        'cuántos salieron por creación en tus grabaciones.'),
    'Preços (zeny por unidade)': ('Prices (zeny per unit)', 'Precios (zeny por unidad)'),
    'Vazio usa o preço do replay (a lista do NPC, já com o desconto) ou o de NPC da Bancada. Os produtos precisam do '
    'seu preço de venda para o lucro.': (
        'Empty uses the replay price (the NPC list, discount included) or the Bench\'s NPC price. Products need your '
        'selling price for the profit.',
        'Vacío usa el precio de la repetición (la lista del NPC, ya con el descuento) o el de NPC de la Mesa. Los '
        'productos necesitan tu precio de venta para la ganancia.'),
    'Modo produção do widget': ('Widget production mode', 'Modo producción del widget'),
    'Linhas do widget em produção (as de cima primeiro; cabem tantas quantas linhas o widget tiver)': (
        'Widget lines in production (top ones first; as many fit as the widget has lines)',
        'Líneas del widget en producción (las de arriba primero; caben tantas como líneas tenga el widget)'),
    'Avisar quando acabar (em produção)': ('Warn when it ends (in production)', 'Avisar cuando termine (en producción)'),
    '%s nível %d': ('%s level %d', '%s nivel %d'),
    'minuto %d': ('minute %d', 'minuto %d'),
    'minutos %d a %d': ('minutes %d to %d', 'minutos %d a %d'),
    'em 1 minuto': ('in 1 minute', 'en 1 minuto'),
    '%s %s por minuto em produção, somando os %d · %d min': ('%s %s per minute of production, all %d together · %d '
                                                              'min',
                                                              '%s %s por minuto en producción, sumando los %d · %d '
                                                              'min'),
    'min %d': ('min %d', 'min %d'),
    'Ritmo: uma criação a cada %s s (mediana). Sentado conta como compra: a macro senta para comprar no NPC sem sair '
    'do lugar.': (
        'Rhythm: one craft every %s s (median). Sitting counts as buying: the macro sits to buy from the NPC without '
        'moving.',
        'Ritmo: una creación cada %s s (mediana). Sentado cuenta como compra: la macro se sienta para comprar en el '
        'NPC sin moverse.'),
    'fórmula: chance de sucesso %s': ('formula: success chance %s', 'fórmula: probabilidad de éxito %s'),
    'defina o preço de venda na Bancada': ('set the selling price on the Bench', 'define el precio de venta en la Mesa'),
    '%s %d vezes (%s un.)': ('%s %d times (%s units)', '%s %d veces (%s u.)'),
    'lote %s': ('batch %s', 'lote %s'),
    '%s criações por compra': ('%s crafts per purchase', '%s creaciones por compra'),
    'NPC %s z (com desconto %s z)': ('NPC %s z (with discount %s z)', 'NPC %s z (con descuento %s z)'),
    'Voltar aos números do replay': ('Back to the replay numbers', 'Volver a los números de la repetición'),
    '%s · %s nível %s': ('%s · %s level %s', '%s · %s nivel %s'),
    'de %d: %s': ('of %d: %s', 'de %d: %s'),
    'faltam %d pontos na Fórmula A para garantir': ('%d points short in Formula A to guarantee it',
                                                    'faltan %d puntos en la Fórmula A para garantizarlo'),
    'informe o preço de venda': ('enter the selling price', 'ingresa el precio de venta'),
    'Perguntar ao criar (o cartão "Deseja iniciar sessão de produção?")': (
        'Ask when crafting (the card "Start a production session?")',
        'Preguntar al crear (la tarjeta "¿Iniciar sesión de producción?")'),
    'Tocar um som junto com o aviso': ('Play a sound with the warning', 'Reproducir un sonido con el aviso'),
    'em %d minutos': ('in %d minutes', 'en %d minutos'),
    '1 parada': ('1 stop', '1 parada'),
    'venda %s z · lucro %s z': ('sale %s z · profit %s z', 'venta %s z · ganancia %s z'),
    'gasto %s': ('used %s', 'gastado %s'),
    'nenhuma criação': ('no crafts', 'ninguna creación'),
    'Chance de %d por criação: %s': ('Chance of %d per craft: %s', 'Probabilidad de %d por creación: %s'),
    'no replay: %s z (com desconto)': ('in the replay: %s z (with discount)', 'en la repetición: %s z (con descuento)'),
    'mercado: informe o preço': ('market: enter the price', 'mercado: ingresa el precio'),
    '%d paradas': ('%d stops', '%d paradas'),
    ' (%d sem preço)': (' (%d without price)', ' (%d sin precio)'),
    'já estava na bolsa': ('was already in the bag', 'ya estaba en la bolsa'),
    '%s: %s (%s)': ('%s: %s (%s)', '%s: %s (%s)'),
    'total: %s': ('total: %s', 'total: %s'),
    'Material não existe: %d': ('No materials: %d', 'Sin material: %d'),
    'só %d s gravados': ('only %d s recorded', 'solo %d s grabados'),
    '%s · taxa %d': ('%s · rate %d', '%s · tasa %d'),
    ' · feito neste replay': (' · made in this replay', ' · hecho en esta repetición'),
    'sem preço': ('no price', 'sin precio'),
    '%s · %s de %s': ('%s · %s of %s', '%s · %s de %s'),
    'média em produção (%s): %s/min': ('average in production (%s): %s/min', 'promedio en producción (%s): %s/min'),
    'NPC: %s z (com %d%% de desconto)': ('NPC: %s z (with %d%% discount)', 'NPC: %s z (con %d%% de descuento)'),
    'NPC: %s z (sem desconto)': ('NPC: %s z (no discount)', 'NPC: %s z (sin descuento)'),
    'Sair da produção': ('Leave production', 'Salir de producción'),
    'Produção': ('Production', 'Producción'),
    'Iniciar a sessão de produção': ('Start the production session', 'Iniciar la sesión de producción'),
    'Configurar na aba Produtividade': ('Set up in the Productivity tab', 'Configurar en la pestaña Productividad'),
    'Agora não': ('Not now', 'Ahora no'),
    'Deseja iniciar sessão de produção?': ('Start a production session?', '¿Iniciar sesión de producción?'),
    'Iniciar': ('Start', 'Iniciar'),
    'Modo produção (só a criação de itens)': ('Production mode (crafting only)', 'Modo producción (solo la creación)'),
    'Acabou: %s': ('Ended: %s', 'Terminó: %s'),
    'Primeira vez? Configure antes na aba Produtividade.': ('First time? Set up first in the Productivity tab.',
                                                            '¿Primera vez? Configura antes en la pestaña '
                                                            'Productividad.'),
    'Configurar': ('Set up', 'Configurar'),
    'Nenhuma linha escolhida (aba Produtividade › Cartões).': ('No lines chosen (Productivity tab › Cards).',
                                                               'Ninguna línea elegida (pestaña Productividad › '
                                                               'Tarjetas).'),
    'média %s/min': ('average %s/min', 'promedio %s/min'),
    'produção %s': ('production %s', 'producción %s'),
    '%s com %s': ('%s with %s', '%s con %s'),
    'Último minuto': ('Last minute', 'Último minuto'),
    '%s/min · %s×': ('%s/min · %s×', '%s/min · %s×'),
    'Chance de %d': ('Chance of %d', 'Probabilidad de %d'),
    'Chance de sucesso': ('Success chance', 'Probabilidad de éxito'),
    'Material para': ('Materials for', 'Material para'),
    'esperado %.1f': ('expected %.1f', 'esperado %.1f'),
    'criações · %s': ('crafts · %s', 'creaciones · %s'),
    'Peso': ('Weight', 'Peso'),
    'Material não existe': ('No materials', 'Sin material'),
    'SP %d%%': ('SP %d%%', 'SP %d%%'),
    'Criando': ('Crafting', 'Creando'),
    'comprando %.0f%% · parado %.0f%%': ('buying %.0f%% · stopped %.0f%%', 'comprando %.0f%% · parado %.0f%%'),
    'Gasto na loja': ('Spent at the shop', 'Gastado en la tienda'),
    'Lucro estimado': ('Estimated profit', 'Ganancia estimada'),
    'Aviso de buff que acabou': ('Warning of a buff that ended', 'Aviso de buff que terminó'),
    'Itens criados': ('Items crafted', 'Ítems creados'),
    'Ritmo agora': ('Rhythm now', 'Ritmo ahora'),
    'Chance de máximo': ('Chance of the maximum', 'Probabilidad del máximo'),
    'Material na bolsa': ('Materials in the bag', 'Material en la bolsa'),
    'Peso e SP': ('Weight and SP', 'Peso y SP'),
    'Onde foi o tempo': ('Where the time went', 'A dónde fue el tiempo'),
    'Fica em cima, em vermelho, por 20 s': ('Stays on top, in red, for 20 s', 'Queda arriba, en rojo, por 20 s'),
    'Uma linha por item: o total, por minuto e quantas criações': ('One line per item: the total, per minute and how '
                                                                   'many crafts',
                                                                   'Una línea por ítem: el total, por minuto y '
                                                                   'cuántas creaciones'),
    'O que saiu no último minuto e a média em produção': ('What came out in the last minute and the average in '
                                                          'production',
                                                          'Lo que salió en el último minuto y el promedio en '
                                                          'producción'),
    'Pela fórmula, com os seus atributos de agora e os níveis da Bancada': ('By the formula, with your current stats '
                                                                            'and the Bench levels',
                                                                            'Por la fórmula, con tus atributos de '
                                                                            'ahora y los niveles de la Mesa'),
    'Para quantas criações ainda dá, e qual material acaba primeiro': ('How many crafts are still possible, and which '
                                                                       'material runs out first',
                                                                       'Para cuántas creaciones alcanza todavía, y '
                                                                       'qué material se acaba primero'),
    'O peso da bolsa e o SP, em %': ('The bag weight and the SP, in %', 'El peso de la bolsa y el SP, en %'),
    'Quantas vezes a skill saiu sem material': ('How many times the skill went off without materials',
                                                'Cuántas veces la habilidad salió sin material'),
    'Criando, comprando (loja ou sentado), carrinho e parado': ('Crafting, buying (shop or sitting), cart and stopped',
                                                                'Creando, comprando (tienda o sentado), carrito y '
                                                                'parado'),
    'O zeny gasto nas compras do NPC': ('The zeny spent buying from the NPC', 'El zeny gastado en las compras del NPC'),
    'Com os preços de venda da Bancada': ('With the Bench selling prices', 'Con los precios de venta de la Mesa'),
    'Comprando (loja ou sentado)': ('Buying (shop or sitting)', 'Comprando (tienda o sentado)'),
    'Carrinho ou armazém': ('Cart or storage', 'Carrito o almacén'),
    'loja': ('shop', 'tienda'),
    'carrinho': ('cart', 'carrito'),
    'armazém': ('storage', 'almacén'),
    'outro': ('other', 'otro'),
    'do replay': ('from replay', 'de la repetición'),
    'padrão': ('default', 'predeterminado'),
    'NPC': ('NPC', 'NPC'),
    'Nível de classe': ('Job level', 'Nivel de clase'),
    'Desconto (%)': ('Discount (%)', 'Descuento (%)'),
    'Ao criar com Preparar Poção, Culinária Avançada, Farmacologia Avançada ou Manipular Poção: perguntar se quer o '
    'modo produção do widget (configure na aba Produtividade)': (
        'When crafting with one of the four crafting skills: ask whether you want the widget production mode (set it '
        'up in the Productivity tab)',
        'Al crear con una de las cuatro habilidades de creación: preguntar si quieres el modo producción del widget '
        '(configúralo en la pestaña Productividad)'),
    'Jogo durante a produção: %d FPS em média (o pior segundo: %d) · %d travadas de %s s ou mais · %s s travado no '
    'total': ('Game during production: %d FPS on average (the worst second: %d) · %d freezes of %s s or more · %s s '
              'frozen in total',
              'Juego durante la producción: %d FPS en promedio (el peor segundo: %d) · %d congelamientos de %s s o más '
              '· %s s congelado en total'),
    ' (a maior: %s s)': (' (the longest: %s s)', ' (el mayor: %s s)'),
    '%s em você': ('%s on you', '%s en ti'),
    'Esperando a primeira criação': ('Waiting for the first craft', 'Esperando la primera creación'),
    'SP': ('SP', 'SP'),
    'Produto': ('Product', 'Producto'),
    'Taxa': ('Rate', 'Tasa'),
    'Chance': ('Chance', 'Probabilidad'),
    'Por uso': ('Per use', 'Por uso'),
    'Custo por uso': ('Cost per use', 'Costo por uso'),
    'Custo por unidade': ('Cost per unit', 'Costo por unidad'),
    'Lucro por unidade': ('Profit per unit', 'Ganancia por unidad'),
    'Buscar item:': ('Find item:', 'Buscar ítem:'),
    'Cores das médias e do último minuto': ('Colors of the averages and the last minute',
                                            'Colores de los promedios y del último minuto'),
    'verde a partir de': ('green from', 'verde desde'),
    'por minuto · amarelo a partir de': ('per minute · yellow from', 'por minuto · amarillo desde'),
    '· abaixo disso, vermelho. A média por hora usa os mesmos limites (por minuto). O peso fica verde de 85% a 89% e '
    'vermelho a partir de 90%, quando as skills travam.': (
        '· below that, red. The hourly average uses the same limits (per minute). The weight is green from 85% to 89% '
        'and red from 90%, when skills lock.',
        '· debajo de eso, rojo. El promedio por hora usa los mismos límites (por minuto). El peso queda verde de 85% a '
        '89% y rojo desde 90%, cuando las habilidades se bloquean.'),
    'fórmula: %s em média · chance de %s: %s': ('formula: %s on average · chance of %s: %s',
                                                'fórmula: %s en promedio · probabilidad de %s: %s'),
    'Culinária Avançada: Criação = %d · Dificuldade = 30~150 + 15': (
        'Culinária Avançada: Creation = %d · Difficulty = 30~150 + 15',
        'Culinária Avançada: Creación = %d · Dificultad = 30~150 + 15'),
    'sem preço de venda': ('no selling price', 'sin precio de venta'),
    'nenhum item com esse nome': ('no item with that name', 'ningún ítem con ese nombre'),
    ' · consome 1 %s por uso': (' · uses up 1 %s per use', ' · gasta 1 %s por uso'),
    'Média por minuto': ('Average per minute', 'Promedio por minuto'),
    'em %d min de produção': ('in %d min of production', 'en %d min de producción'),
    'Média por hora': ('Average per hour', 'Promedio por hora'),
    'Falhas de criação': ('Crafting failures', 'Fallos de creación'),
    'Chance de %s': ('Chance of %s', 'Probabilidad de %s'),
    'criações de %s': ('crafts of %s', 'creaciones de %s'),
    '%s das tentativas': ('%s of the attempts', '%s de los intentos'),
    'Criando %.0f%% · Comprando %.0f%% · Parado %.0f%%': ('Crafting %.0f%% · Buying %.0f%% · Stopped %.0f%%',
                                                          'Creando %.0f%% · Comprando %.0f%% · Parado %.0f%%'),
    'Por minuto em produção, na cor dos limites abaixo': ('Per minute of production, in the color of the limits below',
                                                          'Por minuto en producción, en el color de los límites de '
                                                          'abajo'),
    'O total dividido pelo tempo desde a primeira criação, com as paradas': (
        'The total divided by the time since the first craft, stops included',
        'El total dividido por el tiempo desde la primera creación, con las paradas'),
    'O que saiu no último minuto, na cor dos limites abaixo': ('What came out in the last minute, in the color of the '
                                                               'limits below',
                                                               'Lo que salió en el último minuto, en el color de los '
                                                               'límites de abajo'),
    'Para quantas criações do item ainda dá o material da bolsa': ('How many crafts of the item the bag materials '
                                                                   'still allow',
                                                                   'Para cuántas creaciones del ítem alcanza el '
                                                                   'material de la bolsa'),
    'O peso da bolsa (verde de 85% a 89%, vermelho a partir de 90%) e o SP': (
        'The bag weight (green from 85% to 89%, red from 90%) and the SP',
        'El peso de la bolsa (verde de 85% a 89%, rojo desde 90%) y el SP'),
    'Quantas criações falharam e quanto isso é das tentativas': ('How many crafts failed and how much of the attempts '
                                                                 'that is',
                                                                 'Cuántas creaciones fallaron y cuánto es eso de los '
                                                                 'intentos'),
    'bônus': ('bonus', 'bono'),
    'sucesso': ('success', 'éxito'),
    ' (média %s)': (' (average %s)', ' (promedio %s)'),
    'Criando, comprando (loja ou sentado) e parado, numa faixa só': ('Crafting, buying (shop or sitting) and stopped, '
                                                                     'in one bar',
                                                                     'Creando, comprando (tienda o sentado) y parado, '
                                                                     'en una sola franja'),
})

# teste35: falhas de criação abaixo do máximo, cores da média por hora e os cartões bem-humorados de fim de sessão da
# produção (os nomes são os do usuário; em inglês e espanhol, a mesma piada, curta para caber numa linha do cartão)
CATALOG.update({
    'quando a criação falha': ('when the craft fails', 'cuando la creación falla'),
    'abaixo de %d por criação': ('below %d per craft', 'por debajo de %d por creación'),
    'Cientista louco': ('Mad Scientist', 'Científico loco'),
    'Falido até amanhã': ('Broke Until Tomorrow', 'En quiebra hasta mañana'),
    'Das Kapital': ('Das Kapital', 'Das Kapital'),
    'Capital Girando': ('Capital in Motion', 'Capital girando'),
    'Era melhor fazer OGH': ('Should Have Done OGH', 'Mejor hubiera hecho OGH'),
    'Organizador de bagunça': ('Mess Organizer', 'Organizador del desorden'),
    'Penso, logo só penso mesmo': ('I Think, Therefore I Just Think', 'Pienso, luego solo pienso'),
    'Potou fofo, potou fofíssimo': ('Cute Potting, Super Cute Potting', 'Poteó tierno, poteó tiernísimo'),
    'Bandejão do %s': ("%s's Canteen", 'Comedor de %s'),
    'Bandejão do personagem': ("The character's Canteen", 'Comedor del personaje'),
    '%s Poções X': ('%s Golden X', '%s Pociones X'),
    '%s em ingredientes': ('%s on ingredients', '%s en ingredientes'),
    '+%s de lucro': ('+%s profit', '+%s de ganancia'),
    '%s pratos': ('%s dishes', '%s platos'),
    '%s falhas': ('%s failures', '%s fallos'),
    '%d vezes em %d%%': ('%d times at %d%%', '%d veces al %d%%'),
    '%s criando': ('%s crafting', '%s creando'),
    '%s Poções X. O Amdarais já está chorando.': ('%s Golden X. Amdarais is already crying.',
                                                 '%s Pociones X. Amdarais ya está llorando.'),
    '%s no NPC. Hoje a janta é miojo.': ('%s to the NPC. Instant noodles for dinner.',
                                         '%s al NPC. Hoy se cena fideos instantáneos.'),
    'Lucro de %s. Marx faria um livro sobre você.': ('%s profit. Marx would write a book about you.',
                                                    '%s de ganancia. Marx escribiría un libro sobre ti.'),
    '%s pratos. Hoje o bandejão é por sua conta.': ('%s dishes. Lunch is on you today.',
                                                    '%s platos. Hoy el almuerzo corre por tu cuenta.'),
    '%s girando no NPC. A economia agradece.': ('%s spinning through the NPC. The economy thanks you.',
                                                '%s girando en el NPC. La economía agradece.'),
    '%s falhas. Glast Heim estava logo ali, sabia?': ('%s failures. Glast Heim was right there, you know?',
                                                      '%s fallos. Glast Heim estaba ahí nomás, ¿sabías?'),
    'Peso em %d%%, %d vezes. Marie Kondo manda lembranças.': ('Weight at %d%%, %d times. Marie Kondo says hi.',
                                                              'Peso al %d%%, %d veces. Marie Kondo manda saludos.'),
    'Só %s do tempo criando. O resto foi filosofia.': ('Only %s of the time crafting. The rest was philosophy.',
                                                       'Solo %s del tiempo creando. El resto fue filosofía.'),
    '%s/min, cada um feito com carinho (meta: %s)': ('%s/min, each one made with love (goal: %s)',
                                                     '%s/min, cada una hecha con cariño (meta: %s)'),
    'recorde de produção': ('production record', 'récord de producción'),
    'recorde: %s/min': ('record: %s/min', 'récord: %s/min'),
    '%s/min (antes, %s). Chamem o Guinness!': ('%s/min (before, %s). Call Guinness!',
                                               '%s/min (antes, %s). ¡Llamen a Guinness!'),
    '%s/min de %s (antes, %s)': ('%s/min of %s (before, %s)', '%s/min de %s (antes, %s)'),
    'Total %s (antes, %s). A macro quer aumento.': ('Total %s (before, %s). The macro wants a raise.',
                                                    'Total %s (antes, %s). El macro quiere aumento.'),
    '%s de %s (antes, %s)': ('%s of %s (before, %s)', '%s de %s (antes, %s)'),
    'criação': ('craft', 'creación'),
    'criações': ('crafts', 'creaciones'),
    'A média por minuto e o último minuto usam os limites por minuto; a média por hora, os por hora. O peso fica '
    'verde de 85% a 89% e vermelho a partir de 90%, quando as skills travam.': (
        'The average per minute and the last minute use the per-minute limits; the average per hour, the per-hour '
        'ones. The weight is green from 85% to 89% and red from 90%, when skills lock.',
        'El promedio por minuto y el último minuto usan los límites por minuto; el promedio por hora, los por hora. '
        'El peso queda verde de 85% a 89% y rojo desde 90%, cuando las habilidades se bloquean.'),
    'Falhas de criação: %s de %s (%s)': ('Crafting failures: %s of %s (%s)', 'Fallos de creación: %s de %s (%s)'),
    'conta como falha: %s': ('counts as a failure: %s', 'cuenta como fallo: %s'),
    'Por minuto: verde a partir de': ('Per minute: green from', 'Por minuto: verde desde'),
    'Por hora: verde a partir de': ('Per hour: green from', 'Por hora: verde desde'),
    '· amarelo a partir de': ('· yellow from', '· amarillo desde'),
    '· abaixo disso, vermelho': ('· below that, red', '· debajo de eso, rojo'),
    'Bateu um recorde seu: o maior golpe do personagem, a XP por hora ou os abates por minuto num mapa, ou a média '
    'por minuto ou o total de um item na produção': (
        'Beat one of your records: the character\'s biggest hit, the XP per hour or kills per minute on a map, or the '
        'average per minute or the total of an item in production',
        'Batió un récord tuyo: el mayor golpe del personaje, la XP por hora o las muertes por minuto en un mapa, o el '
        'promedio por minuto o el total de un ítem en la producción'),
    'Criou mais de %s Poções X numa sessão (e o Amdarais chora)': (
        'Made more than %s Golden X in one session (and Amdarais cries)',
        'Creó más de %s Pociones X en una sesión (y Amdarais llora)'),
    'Gastou mais de %s de zeny em ingredientes no NPC': ('Spent more than %s zeny on ingredients at the NPC',
                                                         'Gastó más de %s de zeny en ingredientes en el NPC'),
    'Lucro estimado de mais de %s de zeny (com os preços de venda da Bancada)': (
        'Estimated profit of more than %s zeny (with the selling prices from the Potion Bench)',
        'Ganancia estimada de más de %s de zeny (con los precios de venta de la Mesa de Pociones)'),
    'Criou mais de %s pratos com a Culinária Avançada': ('Made more than %s dishes with Mixed Cooking',
                                                         'Creó más de %s platos con Cocina Mixta'),
    'Gastou mais de %s de zeny em ingredientes no NPC (acima de %s, vira o Falido até amanhã)': (
        'Spent more than %s zeny on ingredients at the NPC (above %s, it becomes Broke Until Tomorrow)',
        'Gastó más de %s de zeny en ingredientes en el NPC (por encima de %s, pasa a En quiebra hasta mañana)'),
    'Mais de %d falhas de criação numa sessão (o que sai abaixo do máximo conta)': (
        'More than %d crafting failures in one session (what comes out below the maximum counts)',
        'Más de %d fallos de creación en una sesión (lo que sale por debajo del máximo cuenta)'),
    'A bolsa chegou a %d%% de peso %d vezes ou mais na produção': (
        'The bag reached %d%% weight %d times or more during production',
        'La bolsa llegó al %d%% de peso %d veces o más en la producción'),
    'Menos de %d%% do tempo de produção criando (em %d min ou mais)': (
        'Less than %d%% of the production time crafting (in %d min or more)',
        'Menos del %d%% del tiempo de producción creando (en %d min o más)'),
    'Menos de %s por minuto no Elixir Dourado, %s no Azul ou %s no Vermelho (com mais de um, a média dos limites), '
    'em %d min ou mais': (
        'Less than %s per minute of Concentrated Golden Syrup Potion, %s of Blue or %s of Red (with more than one, '
        'the average of the limits), in %d min or more',
        'Menos de %s por minuto de Poción de Jarabe Dorado, %s del Azul o %s del Rojo (con más de una, el promedio '
        'de los límites), en %d min o más'),
})

# teste36: uma aba por produto no widget em produção, as cores do Azul e do Vermelho, o lucro em destaque e os quadros
# da aba Sessão, o cartão de mais de 1600 por minuto e as cenas dos cartões da produção
CATALOG.update({
    'Potou lindo, potou lindíssimo': ('Gorgeous Potting, Super Gorgeous Potting', 'Poteó lindo, poteó lindísimo'),
    '%s investidos. Hoje a janta é miojo.': ('%s invested. Instant noodles for dinner.',
                                             '%s invertidos. Hoy se cena fideos instantáneos.'),
    '%s girando na produção. A economia agradece.': ('%s spinning in production. The economy thanks you.',
                                                     '%s girando en la producción. La economía agradece.'),
    '%s/min. Os NPCs já pedem autógrafo.': ('%s/min. The NPCs are asking for autographs.',
                                            '%s/min. Los NPC ya piden autógrafos.'),
    'Sair da produção (volta ao DPS)': ('Leave production (back to DPS)', 'Salir de la producción (vuelve al DPS)'),
    'Clique: os números deste produto · a rodinha do mouse troca de produto': (
        'Click: this product\'s numbers · the mouse wheel switches products',
        'Clic: los números de este producto · la rueda del mouse cambia de producto'),
    'Sair': ('Leave', 'Salir'),
    'parado': ('stopped', 'parado'),
    'da primeira criação à última': ('from the first craft to the last', 'de la primera creación a la última'),
    'Sentado conta como compra: a macro senta para comprar no NPC sem sair do lugar.': (
        'Sitting counts as buying: the macro sits to buy from the NPC without moving.',
        'Sentado cuenta como compra: la macro se sienta para comprar al NPC sin moverse.'),
    'verde: o máximo; amarelo: abaixo dele; vermelho: falha': ('green: the maximum; yellow: below it; red: failure',
                                                               'verde: el máximo; amarillo: por debajo; rojo: fallo'),
    'por unidade: cinza o material, verde o lucro': ('per unit: gray the materials, green the profit',
                                                     'por unidad: gris el material, verde la ganancia'),
    'o que foi gasto e de onde veio': ('what was used and where it came from', 'lo que se gastó y de dónde vino'),
    'Ao vivo, a primeira criação com Preparar Poção, Culinária Avançada, Farmacologia Avançada ou Manipular Poção abre '
    'no widget o cartão "Deseja iniciar sessão de produção?". Em produção, o widget mostra só o que importa para a '
    'criação, com uma aba por produto (o clique ou a rodinha do mouse troca de produto), nas linhas que você escolher '
    'aqui, na ordem daqui. O ✕ do cartão recusa só aquela gravação.': (
        'Live, the first craft with Prepare Potion, Mixed Cooking, Special Pharmacy or Bionic Pharmacy opens the card '
        '"Start a production session?" in the widget. In production, the widget shows only what matters for crafting, '
        'with one tab per product (a click or the mouse wheel switches products), in the lines you choose here, in this '
        'order. The card\'s ✕ declines only that recording.',
        'En vivo, la primera creación con Preparación de Pociones, Cocina Mixta, Farmacia Especial o Manipular Poción '
        'abre en el widget la tarjeta "¿Iniciar sesión de producción?". En producción, el widget muestra solo lo que '
        'importa para la creación, con una pestaña por producto (el clic o la rueda del mouse cambia de producto), en '
        'las líneas que elijas aquí, en este orden. La ✕ de la tarjeta rechaza solo esa grabación.'),
    'Cada produto tem a sua aba no widget, com as cores dele: a média por minuto e o último minuto usam os limites por '
    'minuto; a média por hora, os por hora; no Elixir Azul e no Vermelho, os dois sobem pela porcentagem acima, e nos '
    'produtos do Manipular Poção, que esperam o proc da bota, descem. O cartão "Potou fofo" do fim da sessão vale '
    'quando a média por minuto do elixir fica no vermelho. O peso fica verde de 85% a 89% e vermelho a partir de 90%, '
    'quando as skills travam.': (
        'Each product has its own tab in the widget, with its own colors: the average per minute and the last minute '
        'use the per-minute limits; the average per hour, the per-hour ones; for the Blue and Red potions, both go up by '
        'the percentage above, and for the Manipular Poção products, which wait for the boots proc, they go down. The '
        'end-of-session card "Cute Potting" shows when the potion\'s average per minute is in the red. The weight is '
        'green from 85% to 89% and red from 90%, when skills lock.',
        'Cada producto tiene su pestaña en el widget, con sus colores: el promedio por minuto y el último minuto usan '
        'los límites por minuto; el promedio por hora, los por hora; en la Poción Azul y la Roja, los dos suben por el '
        'porcentaje de arriba, y en los productos de Manipular Poção, que esperan el proc de las botas, bajan. La '
        'tarjeta "Poteó tierno" del fin de la sesión vale cuando el promedio por minuto de la poción queda en rojo. El '
        'peso queda verde de 85% a 89% y rojo desde 90%, cuando las habilidades se bloquean.'),
    'Manipular Poção (Frasco de Terrário e os outros):': ('Manipular Poção (Terrarium Bottle and the others):',
                                                          'Manipular Poção (Frasco de Terrario y los otros):'),
    '% a menos': ('% less', '% menos'),
    'Erva uma vez': ('Once upon a thyme', 'Érase una hierba'),
    'Usou mais de %s plantas, raízes e ervas numa sessão de produção (ervas, mudas e sementes de planta, raízes, '
    'folhas e flores)': (
        'Used more than %s plants, roots and herbs in a production session (herbs, plant seedlings and seeds, roots, '
        'leaves and flowers)',
        'Usó más de %s plantas, raíces y hierbas en una sesión de producción (hierbas, plántulas y semillas de planta, '
        'raíces, hojas y flores)'),
    '%s plantas': ('%s plants', '%s plantas'),
    '%s plantas, raízes e ervas. Espero que tenha upado reputação.': (
        '%s plants, roots and herbs. Hope you leveled up your reputation.',
        '%s plantas, raíces y hierbas. Espero que hayas subido la reputación.'),
    'Reputação': ('Reputation', 'Reputación'),
    'Informe os preços de venda na Bancada de Poções para ver o lucro': (
        'Enter the selling prices in the Potion Bench to see the profit',
        'Ingresa los precios de venta en la Mesa de Pociones para ver la ganancia'),
    'o material custou mais que a venda': ('the materials cost more than the sale', 'el material costó más que la venta'),
    'Por produto': ('Per product', 'Por producto'),
    'criações tentadas sem o material na bolsa': ('crafts attempted without the materials in the bag',
                                                  'creaciones intentadas sin el material en la bolsa'),
    'Lucro estimado da sessão': ('Estimated session profit', 'Ganancia estimada de la sesión'),
    'Venda': ('Sale', 'Venta'),
    'material %s da venda · lucro %s': ('materials %s of the sale · profit %s', 'material %s de la venta · ganancia %s'),
    'Ritmo': ('Pace', 'Ritmo'),
    'a mediana entre uma criação e a outra': ('the median between one craft and the next',
                                              'la mediana entre una creación y la otra'),
    'FPS do jogo': ('Game FPS', 'FPS del juego'),
    'Travadas': ('Freezes', 'Congelamientos'),
    # linhas de desempenho do modo produção (2026-12-01)
    'O FPS de agora (amarelo abaixo de 60, vermelho abaixo de 30) e, ao lado, o pior e o melhor segundo desde a '
    'primeira criação': (
        'The FPS right now (yellow below 60, red below 30) and, beside it, the worst and the best second since the '
        'first craft',
        'El FPS de ahora (amarillo por debajo de 60, rojo por debajo de 30) y, al lado, el peor y el mejor segundo '
        'desde la primera creación'),
    'Travadas do jogo': ('Game freezes', 'Congelamientos del juego'),
    'Quantas vezes o jogo travou por 0,3 s ou mais desde a primeira criação e a maior delas; amarela por 1 min '
    'depois de uma': (
        'How many times the game froze for 0.3 s or more since the first craft, and the longest; yellow for 1 min '
        'after one',
        'Cuántas veces el juego se congeló 0,3 s o más desde la primera creación y el mayor; amarilla durante 1 min '
        'después de uno'),
    'Picos de lag': ('Lag spikes', 'Picos de lag'),
    'Respostas do servidor acima de 0,3 s com o jogo rodando normal (do seu clique à resposta) e, ao lado, a '
    'resposta típica; amarela por 1 min depois de um pico': (
        'Server responses above 0.3 s while the game was running normally (from your click to the response) and, '
        'beside it, the typical response; yellow for 1 min after a spike',
        'Respuestas del servidor de más de 0,3 s con el juego funcionando normal (de tu clic a la respuesta) y, al '
        'lado, la respuesta típica; amarilla durante 1 min después de un pico'),
    'Quebras do loop': ('Loop breaks', 'Cortes del bucle'),
    'Quando um clique da macro de compras não pegou no jogo e a rodada saiu do ritmo: quantas vezes, a causa da '
    'última e há quanto tempo; vermelha por 2 min': (
        'When a click of the buying macro did not register in the game and the round lost its rhythm: how many '
        'times, the cause of the last one and how long ago; red for 2 min',
        'Cuando un clic de la macro de compras no se registró en el juego y la ronda perdió el ritmo: cuántas veces, '
        'la causa de la última y hace cuánto; roja durante 2 min'),
    'mín %d · máx %d': ('min %d · max %d', 'mín %d · máx %d'),
    'maior %.1f s': ('longest %.1f s', 'mayor %.1f s'),
    'resposta %d ms': ('response %d ms', 'respuesta %d ms'),
    '%s · há %s': ('%s · %s ago', '%s · hace %s'),
    'Comprar': ('Buy', 'Comprar'),
    'compra': ('purchase', 'compra'),
    'chat': ('chat', 'chat'),
    '%s de %s (%s)': ('%s of %s (%s)', '%s de %s (%s)'),
    'Mensagens "Sucesso"': ('"Success" messages', 'Mensajes "Éxito"'),
    'o jogo diz uma por criação': ('the game says one per craft', 'el juego dice uno por creación'),
    'preços da lista do NPC no replay': ('prices from the NPC list in the replay',
                                         'precios de la lista del NPC en el replay'),
    'Elixir Azul e Vermelho: limites': ('Blue and Red potions: limits', 'Poción Azul y Roja: límites'),
    '% mais altos (são mais rápidos de criar)': ('% higher (they are faster to craft)',
                                                 '% más altos (son más rápidas de crear)'),
    'Lucro por hora': ('Profit per hour', 'Ganancia por hora'),
    '1 item sem preço de venda': ('1 item without a selling price', '1 ítem sin precio de venta'),
    'criando %s · comprando %s · em %s': ('crafting %s · buying %s · in %s', 'creando %s · comprando %s · en %s'),
    '%s s por criação': ('%s s per craft', '%s s por creación'),
    '%d em média': ('%d on average', '%d en promedio'),
    'o pior segundo: %d': ('the worst second: %d', 'el peor segundo: %d'),
    '%d de %s s ou mais': ('%d of %s s or more', '%d de %s s o más'),
    'falhou: %s': ('failed: %s', 'falló: %s'),
    '%d itens sem preço de venda': ('%d items without a selling price', '%d ítems sin precio de venta'),
    '%s s travado no total': ('%s s frozen in total', '%s s congelado en total'),
    'Investiu mais de %s de zeny em ingredientes, pelos preços da Bancada (e você no alto de uma montanha de '
    'criações)': (
        'Invested more than %s zeny in ingredients, by the Potion Bench prices (and you on top of a mountain of crafts)',
        'Invirtió más de %s de zeny en ingredientes, por los precios de la Mesa de Pociones (y tú en la cima de una '
        'montaña de creaciones)'),
    'Mais de %s por minuto no Elixir Dourado e de %s no Azul e no Vermelho (com mais de um, a média dos limites), em '
    '%d min de produção ou mais (%d no Azul e no Vermelho)': (
        'More than %s per minute of Golden potion and %s of Blue and Red (with more than one, the average of the '
        'limits), in %d min of production or more (%d for Blue and Red)',
        'Más de %s por minuto de Poción Dorada y de %s de la Azul y la Roja (con más de una, el promedio de los '
        'límites), en %d min de producción o más (%d en la Azul y la Roja)'),
    'Investiu mais de %s de zeny em ingredientes, pelos preços da Bancada (acima de %s, vira o Falido até amanhã)': (
        'Invested more than %s zeny in ingredients, by the Potion Bench prices (above %s, it becomes Broke Until '
        'Tomorrow)',
        'Invirtió más de %s de zeny en ingredientes, por los precios de la Mesa de Pociones (por encima de %s, pasa a '
        'En quiebra hasta mañana)'),
    'A média por minuto do elixir no vermelho: abaixo de %s no Elixir Dourado e de %s no Azul e no Vermelho (com mais '
    'de um, a média dos limites), em %d min de produção ou mais (%d no Azul e no Vermelho)': (
        'The potion average per minute in the red: below %s for Golden and %s for Blue and Red (with more than one, the '
        'average of the limits), in %d min of production or more (%d for Blue and Red)',
        'El promedio por minuto de la poción en rojo: por debajo de %s en la Dorada y de %s en la Azul y la Roja (con '
        'más de una, el promedio de los límites), en %d min de producción o más (%d en la Azul y la Roja)'),
    'Item criado': ('Crafted item', 'Ítem creado'),
    'O produto da aba: o total, por minuto e quantas criações': ('The tab\'s product: the total, per minute and how '
                                                                 'many crafts',
                                                                 'El producto de la pestaña: el total, por minuto y '
                                                                 'cuántas creaciones'),
    'Do produto da aba, por minuto em produção, na cor dos limites abaixo': (
        'Of the tab\'s product, per minute of production, in the color of the limits below',
        'Del producto de la pestaña, por minuto en producción, en el color de los límites de abajo'),
    'Do produto da aba: o total pelo tempo desde a primeira criação dele, com as paradas': (
        'Of the tab\'s product: the total over the time since its first craft, stops included',
        'Del producto de la pestaña: el total por el tiempo desde su primera creación, con las paradas'),
    'Do produto da aba: o que saiu no último minuto, na cor dos limites abaixo': (
        'Of the tab\'s product: what came out in the last minute, in the color of the limits below',
        'Del producto de la pestaña: lo que salió en el último minuto, en el color de los límites de abajo'),
    'Para quantas criações do produto da aba ainda dá o material da bolsa': (
        'How many crafts of the tab\'s product the bag materials still allow',
        'Para cuántas creaciones del producto de la pestaña alcanza el material de la bolsa'),
    'Do produto da aba: quantas criações falharam e quanto isso é das tentativas': (
        'Of the tab\'s product: how many crafts failed and how much of the attempts that is',
        'Del producto de la pestaña: cuántas creaciones fallaron y cuánto es eso de los intentos'),
    'Do produto da aba: criando, comprando (loja ou sentado) e parado, numa faixa só; no fim da lista, fica sempre '
    'embaixo': (
        'Of the tab\'s product: crafting, buying (shop or sitting) and stopped, in one bar; at the end of the list, '
        'it always stays at the bottom',
        'Del producto de la pestaña: creando, comprando (tienda o sentado) y parado, en una sola franja; al final '
        'de la lista, queda siempre abajo'),
    'O zeny gasto nas compras do NPC na sessão': ('The zeny spent buying from the NPC in the session',
                                                  'El zeny gastado en las compras del NPC en la sesión'),
    'Do produto da aba, com os preços de venda da Bancada': ('Of the tab\'s product, with the Potion Bench selling '
                                                             'prices',
                                                             'Del producto de la pestaña, con los precios de venta de '
                                                             'la Mesa de Pociones'),
})

# teste37: o cartão "Para amigos e inimigos" (mais de 90 mil elixires numa sessão; o nome é do usuário)
CATALOG.update({
    'Para amigos e inimigos': ('For Friends and Foes', 'Para amigos y enemigos'),
    '%s elixires': ('%s potions', '%s pociones'),
    '%s elixires: dá para a guilda e para a rival.': ('%s potions: enough for your guild and the rivals.',
                                                      '%s pociones: alcanza para tu guild y la rival.'),
    'Criou mais de %s elixires (Dourado, Azul e Vermelho somados) numa sessão': (
        'Made more than %s potions (Golden, Blue and Red together) in one session',
        'Creó más de %s pociones (Dorada, Azul y Roja juntas) en una sesión'),
})

# teste38: a frase do Organizador de bagunça (do usuário), o cartão de produção ao abrir um replay com criações e a
# linha dos atributos no pé do widget em produção
CATALOG.update({
    'Peso em %d%%, %d vezes. Já pensou em usar uma calculadora?': (
        'Weight at %d%%, %d times. Ever thought of using a calculator?',
        'Peso al %d%%, %d veces. ¿Ya pensaste en usar una calculadora?'),
    'Mudar para o modo produção?': ('Switch to production mode?', '¿Cambiar al modo producción?'),
    'Replay de produção': ('Production replay', 'Replay de producción'),
    'Mudar': ('Switch', 'Cambiar'),
    'Ao criar com Preparar Poção, Culinária Avançada, Farmacologia Avançada ou Manipular Poção, e ao abrir um replay '
    'com essas criações: perguntar se quer o modo produção do widget (configure na aba Produtividade)': (
        'When crafting with one of the four crafting skills, and when opening a replay with those crafts: ask whether '
        'you want the widget production mode (set it up in the Productivity tab)',
        'Al crear con una de las cuatro habilidades de creación, y al abrir un replay con esas creaciones: preguntar '
        'si quieres el modo producción del widget (configúralo en la pestaña Productividad)'),
    'Perguntar ao criar e ao abrir um replay com criações (o cartão "Sessão de produção")': (
        'Ask when crafting and when opening a replay with crafts (the "Production session" card)',
        'Preguntar al crear y al abrir un replay con creaciones (la tarjeta "Sesión de producción")'),
    'Atributos': ('Stats', 'Atributos'),
    'SOR, DES, INT, CRV e ASPD de agora, cada um num retângulo de uma cor, sempre na última linha do widget': (
        'LUK, DEX, INT, CRT and ASPD right now, each in a box of its own color, always on the widget\'s last row',
        'SUE, DES, INT, CRT y ASPD de ahora, cada uno en un recuadro de un color, siempre en la última fila del widget'),
    'CRV': ('CRT', 'CRT'),
})

# teste40: a Bancada (os palitos e o bolinho, o proc de INT ou SOR) e a sub-aba Histórico da aba Produtividade
CATALOG.update({
    'Palitos e Bolinho Divino: só um bônus por atributo, e vale o primeiro que você usar. O palito dá +15 e o bolinho '
    '+10: use o palito antes do bolinho, porque com o bolinho primeiro você perde os +5 do palito. A comida soma por '
    'fora. Marque na ordem em que você usa.': (
        'Sticks and Bolinho Divino: only one bonus per stat, and the first one you use counts. A stick gives +15 and '
        'the bolinho +10: use the stick before the bolinho, because with the bolinho first you lose the extra +5 of '
        'the stick. Food adds on top. Tick them in the order you use them.',
        'Palitos y Bolinho Divino: solo un bono por atributo, y vale el primero que uses. El palito da +15 y el bolinho '
        '+10: usa el palito antes del bolinho, porque con el bolinho primero pierdes los +5 del palito. La comida suma '
        'aparte. Márcalos en el orden en que los usas.'),
    'Somando: %s.': ('Adding up: %s.', 'Sumando: %s.'),
    'Em %s vale %s; %s não soma (veio depois).': ('For %s, %s counts; %s does not add up (it came later).',
                                                  'En %s vale %s; %s no suma (vino después).'),
    'Com o palito antes do bolinho, seriam +5 de %s.': ('With the stick before the bolinho, it would be +5 %s.',
                                                         'Con el palito antes del bolinho, serían +5 de %s.'),
    '(de %d a %d)': ('(%d to %d)', '(de %d a %d)'),
    'Proc': ('Proc', 'Proc'),
    'Histórico': ('History', 'Historial'),
    'Cada sessão de produção é salva aqui sozinha quando a gravação acaba, e também quando você abre um replay com '
    'criações. Clique numa para ver o resumo.': (
        'Each production session is saved here on its own when the recording ends, and also when you open a replay '
        'with crafts. Click one to see its summary.',
        'Cada sesión de producción se guarda aquí sola cuando termina la grabación, y también cuando abres un replay '
        'con creaciones. Haz clic en una para ver el resumen.'),
    'Escolha uma sessão na lista.': ('Pick a session in the list.', 'Elige una sesión de la lista.'),
    'Nenhuma sessão de produção salva ainda.': ('No production session saved yet.',
                                                'Todavía no hay sesiones de producción guardadas.'),
    'Criados': ('Made', 'Creados'),
    'Por minuto em produção': ('Per minute in production', 'Por minuto en producción'),
    'Produtos': ('Products', 'Productos'),
    'Criações': ('Crafts', 'Creaciones'),
    'Por minuto': ('Per minute', 'Por minuto'),
    'Por hora': ('Per hour', 'Por hora'),
    'Falhas': ('Failures', 'Fallos'),
    'Minutos': ('Minutes', 'Minutos'),
    'Lucro': ('Profit', 'Ganancia'),
    'Limpar o histórico': ('Clear the history', 'Borrar el historial'),
    'Apagar as %d sessões salvas? Não dá para desfazer.': ('Delete the %d saved sessions? This cannot be undone.',
                                                           '¿Borrar las %d sesiones guardadas? No se puede deshacer.'),
    'Comprando': ('Buying', 'Comprando'),
    'Material gasto': ('Materials used', 'Material gastado'),
    'Atributos no fim da sessão': ('Stats at the end of the session', 'Atributos al final de la sesión'),
    'Cartões da sessão': ('Session cards', 'Tarjetas de la sesión'),
})

# teste42: o homúnculo Vanilmirth no "E se eu usar" da Bancada (+5% só no Preparar Poção)
CATALOG.update({
    'Homúnculo Vanilmirth': ('Vanilmirth homunculus', 'Homúnculo Vanilmirth'),
    '+%d%% em %s': ('+%d%% on %s', '+%d%% en %s'),
    'Vanilmirth: %s': ('Vanilmirth: %s', 'Vanilmirth: %s'),
})

# teste43: os avisos de buff do modo produção no modelo dos efeitos acompanhados
CATALOG.update({
    'Sem aviso': ('No alert', 'Sin aviso'),
    'Ao começar': ('When it starts', 'Al empezar'),
    'Ao acabar': ('When it ends', 'Al terminar'),
    'Antes de acabar': ('Before it ends', 'Antes de terminar'),
    'Começou: %s': ('Started: %s', 'Empezó: %s'),
    '%s acaba em %d s': ('%s ends in %d s', '%s termina en %d s'),
    'Aviso de buff': ('Buff alert', 'Aviso de buff'),
    'Fica em cima por 20 s, no momento que você escolheu nos avisos abaixo': (
        'Stays on top for 20 s, at the moment you chose in the alerts below',
        'Queda arriba por 20 s, en el momento que elegiste en los avisos de abajo'),
    'Avisos de buff em produção': ('Buff alerts in production', 'Avisos de buff en producción'),
    'Elixir Dourado e os outros produtos:': ('Golden Potion and the other products:', 'Poción Dorada y los otros '
                                                                                       'productos:'),
    'Verde acima de': ('Green above', 'Verde arriba de'),
    'Amarelo entre': ('Yellow between', 'Amarillo entre'),
    'e %s': ('and %s', 'y %s'),
    'Vermelho abaixo de %s': ('Red below %s', 'Rojo debajo de %s'),
    'Elixir Azul e Vermelho:': ('Blue and Red Potions:', 'Pociones Azul y Roja:'),
    '% a mais': ('% more', '% más'),
    'Verde acima de %s': ('Green above %s', 'Verde arriba de %s'),
    'Amarelo entre %s e %s': ('Yellow between %s and %s', 'Amarillo entre %s y %s'),
    'Aparece por 20 s nesta posição, no momento que você escolheu nos avisos abaixo': (
        'Shows for 20 s in this position, at the moment you chose in the alerts below',
        'Aparece por 20 s en esta posición, en el momento que elegiste en los avisos de abajo'),
    'SOR, DES, INT, CRV e ASPD de agora, cada um num retângulo de uma cor; no fim da lista, fica sempre embaixo': (
        'LUK, DEX, INT, CRT and ASPD right now, each in a box of its own color; at the end of the list, it always '
        'stays at the bottom',
        'SUE, DES, INT, CRT y ASPD de ahora, cada uno en un recuadro de un color; al final de la lista, queda '
        'siempre abajo'),
    'Linhas do widget em produção (as de cima primeiro; as setas sobem e descem cada linha; cabem tantas quantas '
    'linhas o widget tiver)': (
        'Widget lines in production (top ones first; the arrows move each line up and down; as many fit as the widget '
        'has rows)',
        'Filas del widget en producción (las de arriba primero; las flechas suben y bajan cada fila; caben tantas como '
        'filas tenga el widget)'),
    'Como os efeitos acompanhados da aba Cartões: cada buff pode avisar no widget ao começar, ao acabar ou alguns '
    'segundos antes de acabar (por 20 s, na linha "Aviso de buff", na posição dela na lista acima: vermelho quando '
    'acaba, amarelo antes, verde quando começa) e tocar um som ao começar e outro ao acabar, da mesma lista de sons '
    'dos efeitos acompanhados, com os da sua pasta de sons. O aviso de antes de acabar toca o som de acabar. Escolher '
    'um som toca ele uma vez.': (
        'Like the tracked effects in the Cards tab: each buff can alert on the widget when it starts, when it ends or '
        'a few seconds before it ends (for 20 s, on the "Buff alert" row, in its position in the list above: red when '
        'it ends, yellow before, green when it starts) and play one sound when it starts and another when it ends, '
        'from the same sound list as the tracked effects, with the ones in your sound folder. The before-the-end '
        'alert plays the end sound. Picking a sound plays it once.',
        'Como los efectos seguidos de la pestaña Tarjetas: cada buff puede avisar en el widget al empezar, al '
        'terminar o unos segundos antes de terminar (por 20 s, en la fila "Aviso de buff", en su posición en la lista '
        'de arriba: rojo cuando termina, amarillo antes, verde cuando empieza) y tocar un sonido al empezar y otro al '
        'terminar, de la misma lista de sonidos de los efectos seguidos, con los de tu carpeta de sonidos. El aviso '
        'de antes de terminar toca el sonido de terminar. Elegir un sonido lo toca una vez.'),
    'Sem som': ('No sound', 'Sin sonido'),
    'Ajude a calibrar': ('Help calibrate', 'Ayuda a calibrar'),
    'Estimativa de XP calibrando': ('XP estimate calibrating', 'Estimación de XP calibrando'),
    'O mapa aparece quando o jogo começar a gravar. A aba Spawn funciona sem gravação.': ('The map shows up when the game starts recording. The Spawn tab works without a recording.', 'El mapa aparece cuando el juego empiece a grabar. La pestaña Spawn funciona sin grabación.'),
    'Clique numa faixa: mais informações': ('Click a row: more information', 'Haz clic en una fila: más información'),
    'Clique: mais informações · botão direito: favorito, aviso, tempo': ('Click: more information · right-click: favorite, alert, time', 'Clic: más información · clic derecho: favorito, aviso, tiempo'),
    'Copiar /navi': ('Copy /navi', 'Copiar /navi'),
    'aviso %d min antes': ('alert %d min before', 'aviso %d min antes'),
    'pode estar vivo': ('may be alive', 'puede estar vivo'),
    'tempo de renascer desconhecido': ('respawn time unknown', 'tiempo de renacer desconocido'),
    '★ Tirar dos favoritos': ('★ Remove from favorites', '★ Quitar de favoritos'),
    '☆ Favoritar': ('☆ Favorite', '☆ Marcar favorito'),
    '♪ Aviso…': ('♪ Alert…', '♪ Aviso…'),
    '%d de %d · a rodinha rola': ('%d of %d · scroll with the wheel', '%d de %d · la rueda desplaza'),
    '%d min antes': ('%d min before', '%d min antes'),
    '%s pode ter renascido (%s)': ('%s may have respawned (%s)', '%s puede haber renacido (%s)'),
    '%s renasce em %s (%s)': ('%s respawns in %s (%s)', '%s renace en %s (%s)'),
    'Ande ou teleporte: o que você vê sem ele escurece': ('Walk or teleport: what you see without it goes dark', 'Camina o teletranspórtate: lo que ves sin él se oscurece'),
    'Avisar antes de renascer': ('Alert before it respawns', 'Avisar antes de que renazca'),
    'Aviso: %d min antes de renascer': ('Alert: %d min before it respawns', 'Aviso: %d min antes de que renazca'),
    'Caça recomeçada neste mapa: o que você olhou foi esquecido': ('Hunt restarted on this map: what you looked at was forgotten', 'Caza reiniciada en este mapa: lo que miraste se olvidó'),
    'Clique: copiar o /navi até o túmulo': ('Click: copy the /navi to the tomb', 'Clic: copiar el /navi hasta la tumba'),
    'Clique: copiar o /navi até o túmulo · botão direito: favorito, aviso, tempo': ('Click: copy the /navi to the tomb · right-click: favorite, alert, time', 'Clic: copiar el /navi hasta la tumba · clic derecho: favorito, aviso, tiempo'),
    'Copiar o /navi até o túmulo': ('Copy the /navi to the tomb', 'Copiar el /navi hasta la tumba'),
    'Ele anda pouco: o que você olhou volta a valer devagar, pelas beiradas': ('It barely moves: what you looked at comes back slowly, from the edges', 'Se mueve poco: lo que miraste vuelve a valer despacio, por los bordes'),
    'Espelho': ('Mirror', 'Espejo'),
    'Esquecer este MVP': ('Forget this MVP', 'Olvidar este MVP'),
    'Este MVP teleporta sozinho: o que você olhou volta a valer em segundos': ('This MVP teleports on its own: what you looked at comes back in seconds', 'Este MVP se teletransporta solo: lo que miraste vuelve a valer en segundos'),
    'Favorito: fica no topo': ('Favorite: stays on top', 'Favorito: queda arriba'),
    'Nenhum MVP morto à vista ainda': ('No dead MVP seen yet', 'Ningún MVP muerto a la vista todavía'),
    'O do mapa: %d a %d min': ("The map's: %d to %d min", 'El del mapa: %d a %d min'),
    'Os MVPs mortos e quando cada um renasce': ('The dead MVPs and when each one respawns', 'Los MVPs muertos y cuándo renace cada uno'),
    'Os mortos na tela, os túmulos e o Espelho entram aqui. Clique no túmulo no jogo para pegar a hora.': ('Deaths on screen, tombs and the Mirror show up here. Click the tomb in the game to get the time.', 'Las muertes en pantalla, las tumbas y el Espejo aparecen aquí. Haz clic en la tumba en el juego para tomar la hora.'),
    'Recomeçar a caça neste mapa (o mesmo que Zerar)': ('Restart the hunt on this map (same as Reset)', 'Reiniciar la caza en este mapa (lo mismo que Reiniciar)'),
    'Sem o lugar do túmulo deste MVP': ('No tomb location for this MVP', 'Sin el lugar de la tumba de este MVP'),
    'Som do aviso: %s': ('Alert sound: %s', 'Sonido del aviso: %s'),
    'Spawn': ('Spawn', 'Spawn'),
    'Zonas: onde ficar para ter mais chance de vê-lo': ('Zones: where to stand for the best chance to see it', 'Zonas: dónde quedarte para tener más chance de verlo'),
    'botão direito: o tempo dele': ('right-click: its time', 'clic derecho: su tiempo'),
    'em até %s': ('within %s', 'en hasta %s'),
    'já renasceu': ('already respawned', 'ya renació'),
    'morreu %s (%s)': ('died %s (%s)', 'murió %s (%s)'),
    'morto · volta em até %s': ('dead · back within %s', 'muerto · vuelve en hasta %s'),
    'na tela': ('on screen', 'en pantalla'),
    'renasce %s–%s': ('respawns %s–%s', 'renace %s–%s'),
    'renasce até %s': ('respawns by %s', 'renace hasta %s'),
    'teleporta sozinho': ('teleports on its own', 'se teletransporta solo'),
    'tempo desconhecido': ('unknown time', 'tiempo desconocido'),
    'túmulo': ('tomb', 'tumba'),
    'túmulo visto %s, sem a hora': ('tomb seen %s, no time', 'tumba vista %s, sin la hora'),
    'vivo às %s': ('alive at %s', 'vivo a las %s'),
    'às %s': ('at %s', 'a las %s'),
    'Usar mesmo assim': ('Use anyway', 'Usar de todos modos'),
    'A gravação está no nível %d. Confira e clique em “Usar mesmo assim” para guardar.': ('The recording is at level %d. Check it and click “Use anyway” to save.', 'La grabación está en el nivel %d. Revísalo y haz clic en “Usar de todos modos” para guardar.'),
    'Esperado perto de %s (entre %s e %s). Confira se é a barra do nível de base, não a de classe, e clique em “Usar mesmo assim” para guardar.': ('Expected around %s (between %s and %s). Check that it is the base level bar, not the job one, and click “Use anyway” to save.', 'Se esperaba cerca de %s (entre %s y %s). Revisa que sea la barra del nivel base, no la de clase, y haz clic en “Usar de todos modos” para guardar.'),
    'Esperado pelo menos %s. Confira se é a barra do nível de base, não a de classe, e clique em “Usar mesmo assim” para guardar.': ('Expected at least %s. Check that it is the base level bar, not the job one, and click “Use anyway” to save.', 'Se esperaba al menos %s. Revisa que sea la barra del nivel base, no la de clase, y haz clic en “Usar de todos modos” para guardar.'),
    'Desfazer a última leitura (%s às %s)': ('Undo the last reading (%s at %s)', 'Deshacer la última lectura (%s a las %s)'),
    'Desfazer a última leitura (%s)': ('Undo the last reading (%s)', 'Deshacer la última lectura (%s)'),
    'Leitura desfeita: %s': ('Reading undone: %s', 'Lectura deshecha: %s'),
# teste59: Caça de MVPs, o menu ⋯ refeito e os históricos de farm e de caça
    'Caça de MVPs: o minimapa com onde o MVP pode estar': ('MVP hunt: the minimap with where the MVP may be', 'Caza de MVPs: el minimapa con dónde puede estar el MVP'),
    'Ver o minimapa do jogo': ('Show the game\'s minimap', 'Ver el minimapa del juego'),
    'Ver só onde dá para andar': ('Show only where you can walk', 'Ver solo dónde se puede caminar'),
    'Sair da caça (volta ao DPS)': ('Leave the hunt (back to DPS)', 'Salir de la caza (vuelve al DPS)'),
    'Copiar o /navi até onde o MVP foi visto': ('Copy the /navi to where the MVP was seen', 'Copiar el /navi hasta donde se vio al MVP'),
    'Clique: copiar o /navi deste ponto · botão direito: opções da caça': ('Click: copy this spot\'s /navi · right-click: hunt options', 'Clic: copiar el /navi de este punto · clic derecho: opciones de la caza'),
    'Caça de MVPs (minimapa)': ('MVP hunt (minimap)', 'Caza de MVPs (minimapa)'),
    'Histórico de sessões…': ('Session history…', 'Historial de sesiones…'),
    'Dano e DPS': ('Damage and DPS', 'Daño y DPS'),
    'Avisos': ('Alerts', 'Avisos'),
    'Imagem do widget': ('Widget image', 'Imagen del widget'),
    'Replays': ('Replays', 'Replays'),
    'Aparência': ('Appearance', 'Apariencia'),
    'Minimapa do jogo': ('Game\'s minimap', 'Minimapa del juego'),
    'Só onde dá para andar': ('Only where you can walk', 'Solo dónde se puede caminar'),
    'Recomeçar a caça (esquecer o que queimou)': ('Restart the hunt (forget what burned)', 'Reiniciar la caza (olvidar lo quemado)'),
    'Sons da caça': ('Hunt sounds', 'Sonidos de la caza'),
    'Sair da caça': ('Leave the hunt', 'Salir de la caza'),
    'Volume': ('Volume', 'Volumen'),
    'Não sei': ('I don\'t know', 'No lo sé'),
    'Tempo para renascer: %s': ('Respawn time: %s', 'Tiempo para reaparecer: %s'),
    'Padrão (%s)': ('Default (%s)', 'Predeterminado (%s)'),
    'Caçar: %s': ('Hunt: %s', 'Cazar: %s'),
    '%d a %d min': ('%d to %d min', '%d a %d min'),
    'Nenhum MVP conhecido neste mapa': ('No known MVP on this map', 'Ningún MVP conocido en este mapa'),
    'Só andável': ('Walkable only', 'Solo caminable'),
    'O que queimou volta a valer com o tempo: ele anda': ('What burned counts again over time: it walks', 'Lo quemado vuelve a contar con el tiempo: camina'),
    'Este MVP teleporta: o que queimou volta a valer em segundos': ('This MVP teleports: what burned counts again in seconds', 'Este MVP se teletransporta: lo quemado vuelve a contar en segundos'),
    'pode ter renascido': ('may have respawned', 'puede haber reaparecido'),
    'caçando %s': ('hunting %s', 'cazando %s'),
    '%d%% visto': ('%d%% seen', '%d%% visto'),
    'teleporta': ('teleports', 'se teletransporta'),
    'Normal': ('Normal', 'Normal'),
    'agora': ('now', 'ahora'),
    'No Espelho': ('In the Mirror', 'En el Espejo'),
    'Na tela': ('On screen', 'En pantalla'),
    '%s %s em %d/%d · copiar /navi': ('%s %s at %d/%d · copy /navi', '%s %s en %d/%d · copiar /navi'),
    'A caça recomeça sozinha quando ele voltar': ('The hunt restarts on its own when it comes back', 'La caza se reinicia sola cuando vuelva'),
    'Botão direito no mapa: marque o tempo para ele renascer': ('Right-click the map: set its respawn time', 'Clic derecho en el mapa: marca su tiempo de reaparición'),
    'Clique: copiar /navi %d/%d': ('Click: copy /navi %d/%d', 'Clic: copiar /navi %d/%d'),
    'Copiado: %s (Ctrl+V no chat do jogo)': ('Copied: %s (Ctrl+V in the game chat)', 'Copiado: %s (Ctrl+V en el chat del juego)'),
    'na tela!': ('on screen!', '¡en pantalla!'),
    'no Espelho': ('in the Mirror', 'en el Espejo'),
    'sumiu há %s': ('gone %s ago', 'desapareció hace %s'),
    'morto há %s': ('dead %s ago', 'muerto hace %s'),
    'Comece a gravar no jogo': ('Start recording in the game', 'Empieza a grabar en el juego'),
    'Sem o mapa %s no jogo': ('Map %s not found in the game', 'Sin el mapa %s en el juego'),
    'Carregando o mapa %s…': ('Loading map %s…', 'Cargando el mapa %s…'),
    '%d teleporte': ('%d teleport', '%d teletransporte'),
    '%d teleportes': ('%d teleports', '%d teletransportes'),
    'Desenhando o mapa…': ('Drawing the map…', 'Dibujando el mapa…'),
    'há %s': ('%s ago', 'hace %s'),
    'O Espelho disse quando ele volta: a caça recomeça sozinha': ('The Mirror told when it comes back: the hunt restarts on its own', 'El Espejo dijo cuándo vuelve: la caza se reinicia sola'),
    'Ande ou teleporte: o que você vê sem ele queima': ('Walk or teleport: what you see without it burns', 'Camina o teletranspórtate: lo que ves sin él se quema'),
    'morto · volta em %s': ('dead · back in %s', 'muerto · vuelve en %s'),
    'Carregando o mapa…': ('Loading the map…', 'Cargando el mapa…'),
    'às %02d:%02d': ('at %02d:%02d', 'a las %02d:%02d'),
    'Mais provável: %s · clique no mapa para o /navi': ('Most likely: %s · click the map for the /navi', 'Más probable: %s · clic en el mapa para el /navi'),
    'Morreu %s · volta entre %s e %s': ('Died %s · back between %s and %s', 'Murió %s · vuelve entre %s y %s'),
    'Morreu %s (túmulo em %d/%d)': ('Died %s (tomb at %d/%d)', 'Murió %s (tumba en %d/%d)'),
    'Morreu %s na tela': ('Died %s on screen', 'Murió %s en pantalla'),
    'morto às %02d:%02d': ('dead at %02d:%02d', 'muerto a las %02d:%02d'),
    'O MVP apareceu na tela': ('The MVP showed up on screen', 'El MVP apareció en pantalla'),
    'O Espelho achou o MVP': ('The Mirror found the MVP', 'El Espejo encontró al MVP'),
    'O MVP morreu': ('The MVP died', 'El MVP murió'),
    'Hora de o MVP renascer': ('Time for the MVP to respawn', 'Hora de que el MVP reaparezca'),
    'procurando': ('searching', 'buscando'),
    'não': ('no', 'no'),
    'Farm': ('Farm', 'Farm'),
    'Cada gravação de farm (10 abates ou mais com XP) é salva aqui sozinha quando acaba, e também quando você abre um replay de farm. Clique numa para ver o resumo.': ('Each farm recording (10 or more kills with XP) is saved here on its own when it ends, and also when you open a farm replay. Click one to see the summary.', 'Cada grabación de farm (10 muertes o más con XP) se guarda aquí sola cuando termina, y también cuando abres un replay de farm. Haz clic en una para ver el resumen.'),
    'Nenhuma sessão de farm salva ainda.': ('No farm session saved yet.', 'Ninguna sesión de farm guardada aún.'),
    'Caça de MVPs': ('MVP hunt', 'Caza de MVPs'),
    'Cada caça (do ligar ao desligar o modo Caça de MVPs no widget) é salva aqui. Clique numa para ver o resumo.': ('Each hunt (from turning MVP hunt mode on to off in the widget) is saved here. Click one to see the summary.', 'Cada caza (de encender a apagar el modo Caza de MVPs en el widget) se guarda aquí. Haz clic en una para ver el resumen.'),
    'Nenhuma caça salva ainda: ligue a Caça de MVPs no ícone do mapa do widget.': ('No hunt saved yet: turn on MVP hunt with the widget\'s map icon.', 'Ninguna caza guardada aún: enciende la Caza de MVPs con el icono del mapa del widget.'),
    'Mapas': ('Maps', 'Mapas'),
    'MVPs': ('MVPs', 'MVPs'),
    'em grupo com a divisão igual (até %d no mapa)': ('in a party with Even Share (up to %d on the map)', 'en grupo con el reparto equitativo (hasta %d en el mapa)'),
    '%d missão(ões) entregue(s)': ('%d quest(s) turned in', '%d misión(es) entregada(s)'),
    'à vista': ('in sight', 'a la vista'),
    'sumiu': ('gone', 'desapareció'),
    'renasceu?': ('respawned?', '¿reapareció?'),
    'Tempo de caça': ('Hunt time', 'Tiempo de caza'),
    'Achou em': ('Found after', 'Encontrado en'),
    'Teleportes': ('Teleports', 'Teletransportes'),
    'Espelhos Convexos': ('Convex Mirrors', 'Espejos Convexos'),
    'Vezes na tela': ('Times on screen', 'Veces en pantalla'),
    'Mapa visto': ('Map seen', 'Mapa visto'),
    'Fim': ('End', 'Final'),
    'Sessão de farm': ('Farm session', 'Sesión de farm'),
    'Volta entre %s e %s': ('Back between %s and %s', 'Vuelve entre %s y %s'),
    'Mapas: %s': ('Maps: %s', 'Mapas: %s'),
    'achou': ('found', 'encontrado'),
    'não achou': ('not found', 'no encontrado'),
    'Achou': ('Found', 'Encontrado'),
    'medida': ('measured', 'medida'),
    'pela sua leitura': ('from your reading', 'por tu lectura'),
    'aproximada': ('approximate', 'aproximada'),
    'pela lista': ('from the list', 'por la lista'),
    'valor fixo': ('fixed value', 'valor fijo'),
    'Em grupo com "Dividido igualmente", os abates dos membros longe de você não aparecem na gravação. Aí a XP por hora, o nível e o tempo até o próximo vêm das suas leituras da barra e das suas subidas de nível: a faixa "Ajude a calibrar" pede também para quem não vê abate nenhum (o cardeal que só buffa). O ritmo muda muito de um grupo para outro, por isso ele é medido em cada grupo. Esses trechos não medem o mapa: a XP a mais pode ser de quem matou longe.': ('In a party with "Even Share", the kills of members far from you don\'t show up in the recording. Then XP per hour, the level and the time to the next one come from your readings of the bar and from your level-ups: the "Help calibrate" band also asks someone who sees no kill at all (the Cardinal who only buffs). The pace changes a lot from one party to another, so it is measured in each party. These stretches don\'t measure the map: the extra XP may come from whoever killed far away.', 'En grupo con "Compartir de manera equitativa", las muertes de los miembros lejos de ti no aparecen en la grabación. Entonces la XP por hora, el nivel y el tiempo hasta el siguiente vienen de tus lecturas de la barra y de tus subidas de nivel: la franja "Ayuda a calibrar" también le pide a quien no ve ninguna muerte (el cardenal que solo da buffs). El ritmo cambia mucho de un grupo a otro, por eso se mide en cada grupo. Esos tramos no miden el mapa: la XP de más puede ser de quien mató lejos.'),
    'pelas leituras': ('from your readings', 'por tus lecturas'),
    'só abates vistos': ('seen kills only', 'solo muertes vistas'),
    'pelas suas leituras': ('from your readings', 'por tus lecturas'),
    'pelas subidas de nível': ('from your level-ups', 'por tus subidas de nivel'),
    'pelas suas subidas de nível': ('from your level-ups', 'por tus subidas de nivel'),
    'só os abates vistos': ('seen kills only', 'solo las muertes vistas'),
    '⟳ Em grupo com “Dividido igualmente”, os abates dos membros longe de você não aparecem na gravação: a XP pelos abates vistos fica abaixo da real. A XP por hora, o nível e o tempo até o próximo passam a vir das suas leituras da barra de XP do jogo.': ("⟳ In a party with “Even Share”, the kills of members far from you don't show up in the recording: the XP from the kills seen is below the real one. XP per hour, the level and the time to the next one come from your readings of the game's XP bar.", '⟳ En grupo con “Compartir de manera equitativa”, las muertes de los miembros lejos de ti no aparecen en la grabación: la XP por las muertes vistas queda por debajo de la real. La XP por hora, el nivel y el tiempo hasta el siguiente pasan a venir de tus lecturas de la barra de XP del juego.'),
    'Clique em “Informar a XP agora…” (acima) quando a faixa “Ajude a calibrar” pedir.': ('Click “Enter the XP now…” (above) when the “Help calibrate” band asks.', 'Haz clic en “Informar la XP ahora…” (arriba) cuando la franja “Ayuda a calibrar” lo pida.'),
    'Clique e informe sua XP': ('Click and enter your XP', 'Haz clic e informa tu XP'),
    '%s agora (pela sua leitura)': ('%s now (from your reading)', '%s ahora (por tu lectura)'),
    'Mais rápido: clique em “Informar a XP agora…” (acima) e digite o % que a barra de XP do jogo mostra; duas ou três leituras, uma a cada 10 minutos, deixam a medida firme.': ("Quicker: click “Enter the XP now…” (above) and type the % the game's XP bar shows; two or three readings, one every 10 minutes, make the measurement firm.", 'Más rápido: haz clic en “Informar la XP ahora…” (arriba) y escribe el % que muestra la barra de XP del juego; dos o tres lecturas, una cada 10 minutos, dejan la medida firme.'),
    'agora (pela sua leitura)': ('now (from your reading)', 'ahora (por tu lectura)'),
    'Sua XP agora': ('Your XP now', 'Tu XP ahora'),
    'Olhe a barra de XP do jogo e digite o que ela mostra agora.': ("Look at the game's XP bar and type what it shows now.", 'Mira la barra de XP del juego y escribe lo que muestra ahora.'),
    'O evento de XP do servidor foi conferido pela última vez em %s. Esta leitura confere o de hoje.': ("The server's XP event was last checked on %s. This reading checks today's.", 'El evento de XP del servidor se comprobó por última vez el %s. Esta lectura comprueba el de hoy.'),
    'XP no nível': ('XP in the level', 'XP en el nivel'),
    'Digite como a barra mostra (por exemplo, 39,8). Vale o instante em que você abriu esta janela.': ('Type it as the bar shows (for example, 39.8). It counts for the moment you opened this window.', 'Escríbelo como lo muestra la barra (por ejemplo, 39,8). Vale el instante en que abriste esta ventana.'),
    'Digite só o número, como 28,9': ('Type just the number, like 28.9', 'Escribe solo el número, como 28,9'),
    'O % do nível vai de 0 a 99,99': ('The level % goes from 0 to 99.99', 'El % del nivel va de 0 a 99,99'),
    'O nível não bate com o da gravação (%d)': ("The level doesn't match the recording's (%d)", 'El nivel no coincide con el de la grabación (%d)'),
    'lista × %s, da sua leitura da XP nesta gravação': ('list × %s, from your XP reading in this recording', 'lista × %s, de tu lectura de la XP en esta grabación'),
    'lista × %s (pela sua leitura da XP nesta gravação)': ('list × %s (from your XP reading in this recording)', 'lista × %s (por tu lectura de la XP en esta grabación)'),
    'Informar a XP agora…': ('Enter the XP now…', 'Informar la XP ahora…'),
    'O jeito mais rápido: quando a faixa amarela "Ajude a calibrar" pedir (ou clicando na linha do nível), olhe a barra de XP do jogo e digite o % como ela mostra. Cada leitura vira um ponto de XP conhecida e calibra na hora, sem parar a gravação. Duas ou três leituras, uma a cada 10 minutos, deixam a medida firme.': ('The quickest way: when the yellow "Help calibrate" band asks (or by clicking the level row), look at the game\'s XP bar and type the % as it shows. Each reading becomes a known XP point and calibrates right away, without stopping the recording. Two or three readings, one every 10 minutes, make the measurement firm.', 'La forma más rápida: cuando la franja amarilla "Ayuda a calibrar" lo pida (o haciendo clic en la línea del nivel), mira la barra de XP del juego y escribe el % como lo muestra. Cada lectura se vuelve un punto de XP conocido y calibra en el momento, sin detener la grabación. Dos o tres lecturas, una cada 10 minutos, dejan la medida firme.'),
    'a XP é dividida entre os membros que estão no mesmo mapa, mesmo quem não bateu nem se mexeu': ("the XP is split among the members on the same map, even those who didn't hit or move", 'la XP se reparte entre los miembros que están en el mismo mapa, incluso quien no golpeó ni se movió'),
    'Quem está no grupo e em que mapa cada membro está: a gravação traz a lista do grupo de quando ela começou, com o mapa de cada membro e quem está offline, e o jogo manda a lista de novo a cada troca de mapa, entrada ou saída do jogo. O membro conta mesmo parado: quem só acompanha o grupo, sem bater, entra na divisão.': ("Who is in the party and which map each member is on: the recording carries the party list from when it started, with each member's map and who is offline, and the game sends the list again at every map change, login or logout. A member counts even standing still: someone who only follows the party, without hitting, is in the split.", 'Quién está en el grupo y en qué mapa está cada miembro: la grabación trae la lista del grupo de cuando empezó, con el mapa de cada miembro y quién está desconectado, y el juego manda la lista de nuevo en cada cambio de mapa, entrada o salida del juego. El miembro cuenta aunque esté quieto: quien solo acompaña al grupo, sin golpear, entra en el reparto.'),
    'A divisão igual do grupo (+20% por membro no mapa): a regra da browiki, ainda não conferida com a XP exata do LATAM.': ("The party's Even Share (+20% per member on the map): browiki's rule, not yet checked against LATAM's exact XP.", 'El reparto equitativo del grupo (+20% por miembro en el mapa): la regla de browiki, aún no comprobada con la XP exacta de LATAM.'),
    'A saída de alguém do grupo: nas gravações de farm em grupo ninguém saiu, então o aviso que o jogo manda nessa hora ainda não foi visto. O programa tira quem saiu da conta e segue a volta para individual que o jogo faz.': ("Someone leaving the party: nobody left in the group farm recordings, so the notice the game sends at that moment hasn't been seen yet. The program removes whoever left from the count and follows the game's switch back to Each Take.", 'La salida de alguien del grupo: en las grabaciones de farmeo en grupo nadie salió, así que el aviso que el juego manda en ese momento aún no se ha visto. El programa quita de la cuenta a quien salió y sigue el regreso a Cada toma que hace el juego.'),
    'O jogo avisa qual das duas o grupo escolheu na "Divisão da EXP", e o programa segue a escolha a cada abate. Na divisão igual contam todos os membros do grupo que estão no mesmo mapa que você, mesmo parados: a gravação traz a lista do grupo com o mapa de cada um.': ('The game tells which of the two the party chose in "How to share EXP", and the program follows the choice at each kill. With Even Share, every party member on the same map as you counts, even standing still: the recording carries the party list with each one\'s map.', 'El juego avisa cuál de las dos eligió el grupo en "Cómo compartir EXP", y el programa sigue la elección en cada muerte. Con el reparto equitativo cuentan todos los miembros del grupo que están en el mismo mapa que tú, aunque estén quietos: la grabación trae la lista del grupo con el mapa de cada uno.'),
    'outro · 40%': ('other · 40%', 'otro · 40%'),
    'Fator de bônus deste exemplo': ('Bonus factor in this example', 'Factor de bono de este ejemplo'),
    'Quando VIP, Cetro do Coração Lunar, Kafra Buff, manuais, Banquete de Njord e Milagre estão ativos, e o bônus de XP do texto dos itens que você veste: o replay mostra.': ("When VIP, Lunar Heart Scepter, Kafra Buff, manuals, Njord's Feast and Miracle are active, and the XP bonus in the text of the items you wear: the replay shows it.", 'Cuándo VIP, Cetro del Corazón Lunar, Kafra Buff, manuales, Banquete de Njord y Milagro están activos, y el bono de XP del texto de los ítems que llevas: el replay lo muestra.'),
    'Os monstros do Monster Spotlight: a lista oficial do evento, no período que o programa traz.': ("The Monster Spotlight monsters: the event's official list, for the period the program includes.", 'Los monstruos del Monster Spotlight: la lista oficial del evento, en el período que trae el programa.'),
    'Os alvos da Oposição: o replay mostra a marca quando você a faz, e o programa a guarda para as próximas gravações.': ('Opposition targets: the replay shows the mark when you make it, and the program keeps it for the next recordings.', 'Los objetivos de la Oposición: el replay muestra la marca cuando la haces, y el programa la guarda para las próximas grabaciones.'),
    'Quando você morre e se estava protegido contra perder XP (Seguro Estendido gasto na morte, Seguro de Vida ou a proteção da conta): o replay mostra. Sem proteção, cada morte tira 5% da XP do nível, e o programa desconta.': ("When you die and whether you were protected against losing XP (Extended Insurance used at death, Life Insurance or the account's protection): the replay shows it. Without protection, each death takes 5% of the level's XP, and the program subtracts it.", 'Cuándo mueres y si estabas protegido contra perder XP (Seguro Extendido gastado al morir, Seguro de Vida o la protección de la cuenta): el replay lo muestra. Sin protección, cada muerte quita el 5% de la XP del nivel, y el programa lo descuenta.'),
    'A ordem do quadro dos bônus: medida com a XP exata do jogo, mas nem toda combinação de bônus foi vista.': ("The order in the bonus chart: measured with the game's exact XP, but not every bonus combination has been seen.", 'El orden del cuadro de bonos: medido con la XP exacta del juego, pero no se ha visto toda combinación de bonos.'),
    'Bônus de atacantes: +5% para cada jogador a mais que bateu no monstro.': (
        'Attacker bonus: +5% for each extra player who hit the monster.',
        'Bono de atacantes: +5% por cada jugador más que le pegó al monstruo.'),
    'Exemplo: um monstro de %s XP; você deu 60%% do dano e outro jogador, 40%%. Você ganha %s × 60%% × 1,05 = %s; o outro, %s.': (
        'Example: a monster worth %s XP; you dealt 60%% of the damage and another player 40%%. You get %s × 60%% × 1.05 = %s; the other, %s.',
        'Ejemplo: un monstruo de %s XP; hiciste el 60%% del daño y otro jugador, el 40%%. Ganas %s × 60%% × 1,05 = %s; el otro, %s.'),
    'Só divide quem bateu nos últimos segundos antes de o monstro morrer: o monstro que outro jogador acertou e largou rende a XP inteira para quem mata.': (
        'Only those who hit in the last seconds before the monster dies share it: a monster another player hit and left gives the full XP to whoever kills it.',
        'Solo reparte quien pegó en los últimos segundos antes de que el monstruo muera: el monstruo que otro jugador golpeó y dejó da la XP entera a quien lo mata.'),
    'A divisão com outro atacante (a parte do dano, +5% por jogador a mais, só entre quem bateu nos últimos segundos): medida com a XP exata do jogo.': (
        "The split with another attacker (the damage share, +5% per extra player, only among those who hit in the last seconds): measured with the game's exact XP.",
        'El reparto con otro atacante (la parte del daño, +5% por jugador más, solo entre quienes pegaron en los últimos segundos): medido con la XP exacta del juego.'),
    'A EXP de MVP: o jogo manda o valor exato. Ela é uma parte da XP do chefe e vem sem o bônus dos itens; o resto vem como abate, sem a penalidade de nível.': (
        "MVP EXP: the game sends the exact value. It is a part of the boss's XP and comes without the item bonus; the rest comes as the kill, without the level penalty.",
        'La EXP de MVP: el juego manda el valor exacto. Es una parte de la XP del jefe y viene sin el bono de los objetos; el resto viene como la muerte, sin la penalidad de nivel.'),
    'O bônus de atacantes (+25% por jogador a mais que bateu): a regra do rAthena.': ("The attacker bonus (+25% per extra player who hit): rAthena's rule.", 'El bono de atacantes (+25% por cada jugador más que golpeó): la regla de rAthena.'),
    'A divisão igual do grupo (+20% por membro no mapa): a regra da browiki, ainda não conferida com a XP exata do LATAM. Um membro que o jogo não mostrou por perto fica fora da divisão.': ("The party's Even Share (+20% per member on the map): browiki's rule, not yet checked against LATAM's exact XP. A member the game didn't show nearby is left out of the split.", 'El reparto equitativo del grupo (+20% por miembro en el mapa): la regla de browiki, aún no comprobada con la XP exacta de LATAM. Un miembro que el juego no mostró cerca queda fuera del reparto.'),
    'O Monster Spotlight fora do período da lista que o programa traz e os eventos que ele não conhece (sazonais, bônus "[Durante o Evento]" dos itens): valem o que você marcar ou a medida do mapa.': ('Monster Spotlight outside the period of the list the program includes, and events it doesn\'t know (seasonal ones, the items\' "[Durante o Evento]" bonuses): what you mark or the map\'s measurement counts.', 'El Monster Spotlight fuera del período de la lista que trae el programa y los eventos que no conoce (de temporada, bonos "[Durante o Evento]" de los ítems): vale lo que marques o la medida del mapa.'),
    'O jogo não grava no replay a XP que você ganha, só a XP total no começo de cada gravação e a cada subida de nível. Entre esses pontos, o programa soma a XP de cada monstro que você ajudou a matar, pela conta abaixo. As missões e a EXP de MVP entram por fora.': ("The game doesn't record in the replay the XP you gain, only the total XP at the start of each recording and at each level-up. Between those points, the program adds up the XP of each monster you helped kill, using the calculation below. Quests and MVP EXP are added on top.", 'El juego no graba en el replay la XP que ganas, solo la XP total al inicio de cada grabación y en cada subida de nivel. Entre esos puntos, el programa suma la XP de cada monstruo que ayudaste a matar, con la cuenta de abajo. Las misiones y la EXP de MVP se suman aparte.'),
    'A conta de cada abate': ('The calculation for each kill', 'La cuenta de cada muerte'),
    'Como os bônus se combinam': ('How the bonuses combine', 'Cómo se combinan los bonos'),
    'No exemplo: evento do servidor +100%, VIP +20%, Cetro +30%, Banquete de Njord +60%, itens +15%, manual +50%, Kafra Buff +50%, Milagre e um monstro do Monster Spotlight com +20%. Essa ordem foi medida com a XP exata do jogo (os fatores 3,375, 4,875, 6,75, 9,75 e 11,75 bateram). As missões têm outra conta: (1 + manual + Kafra Buff) × Banquete de Njord × Milagre.': ("In the example: server event +100%, VIP +20%, Scepter +30%, Njord's Feast +60%, items +15%, manual +50%, Kafra Buff +50%, Miracle and a Monster Spotlight monster at +20%. This order was measured with the game's exact XP (the factors 3.375, 4.875, 6.75, 9.75 and 11.75 matched). Quests use another calculation: (1 + manual + Kafra Buff) × Njord's Feast × Miracle.", 'En el ejemplo: evento del servidor +100%, VIP +20%, Cetro +30%, Banquete de Njord +60%, ítems +15%, manual +50%, Kafra Buff +50%, Milagro y un monstruo del Monster Spotlight con +20%. Este orden se midió con la XP exacta del juego (los factores 3,375, 4,875, 6,75, 9,75 y 11,75 coincidieron). Las misiones tienen otra cuenta: (1 + manual + Kafra Buff) × Banquete de Njord × Milagro.'),
    'A sua parte em grupo': ('Your share in a party', 'Tu parte en grupo'),
    'O jogo avisa qual das duas o grupo escolheu na "Divisão da EXP", e o programa segue a escolha a cada abate. Quem está no mapa ele deduz da vida e da posição dos membros, que o jogo só manda de quem está no mesmo mapa.': ('The game tells which of the two the party chose in "How to share EXP", and the program follows the choice at each kill. Who is on the map it works out from the members\' HP and position, which the game only sends for those on the same map.', 'El juego avisa cuál de las dos eligió el grupo en "Cómo compartir EXP", y el programa sigue la elección en cada muerte. Quién está en el mapa lo deduce de la vida y la posición de los miembros, que el juego solo manda de quien está en el mismo mapa.'),
    'Quando a estimativa é mais e menos precisa': ('When the estimate is more and less accurate', 'Cuándo la estimación es más y menos precisa'),
    'XP do monstro': ('Monster XP', 'XP del monstruo'),
    'da tabela do rAthena e da Divine Pride': ('from the rAthena and Divine Pride tables', 'de la tabla de rAthena y de Divine Pride'),
    'Penalidade de nível': ('Level penalty', 'Penalización de nivel'),
    'de 10% a 140%, pela diferença entre o nível do monstro e o seu': ("from 10% to 140%, by the difference between the monster's level and yours", 'del 10% al 140%, por la diferencia entre el nivel del monstruo y el tuyo'),
    'A sua parte': ('Your share', 'Tu parte'),
    'pelo seu dano ou pela divisão do grupo (veja abaixo)': ("by your damage or by the party's split (see below)", 'por tu daño o por el reparto del grupo (mira abajo)'),
    'os bônus, como no quadro abaixo': ('the bonuses, as in the chart below', 'los bonos, como en el cuadro de abajo'),
    '1 + Evento do servidor + VIP + Cetro do Coração Lunar': ('1 + Server event + VIP + Lunar Heart Scepter', '1 + Evento del servidor + VIP + Cetro del Corazón Lunar'),
    'somam entre si': ('add up together', 'se suman entre sí'),
    '1 + Banquete de Njord + equipamentos, visuais e cartas': ("1 + Njord's Feast + equipment, costumes and cards", '1 + Banquete de Njord + equipos, visuales y cartas'),
    'somam entre si e multiplicam o grupo de cima': ('add up together and multiply the group above', 'se suman entre sí y multiplican el grupo de arriba'),
    'Manual de combate + Kafra Buff': ('Battle manual + Kafra Buff', 'Manual de combate + Kafra Buff'),
    'somam por fora; entre os manuais, vale o maior': ('added on the outside; among manuals, the highest counts', 'se suman aparte; entre los manuales, vale el mayor'),
    'dobra tudo; sem ele, o alvo da Oposição rende ×1,5 ou ×2 nos dias dele': ('doubles everything; without it, the Opposition target gives ×1.5 or ×2 on its days', 'duplica todo; sin él, el objetivo de la Oposición rinde ×1,5 o ×2 en sus días'),
    'Monster Spotlight': ('Monster Spotlight', 'Monster Spotlight'),
    '×1,5 ou ×1,2, só nos monstros da lista do evento': ('×1.5 or ×1.2, only on the monsters in the event list', '×1,5 o ×1,2, solo en los monstruos de la lista del evento'),
    'exemplo': ('example', 'ejemplo'),
    'cada abate rende a XP do monstro × a penalidade × a sua parte × %s': ('each kill gives the monster XP × the penalty × your share × %s', 'cada muerte rinde la XP del monstruo × la penalización × tu parte × %s'),
    'Mais precisa': ('More accurate', 'Más precisa'),
    'Menos precisa': ('Less accurate', 'Menos precisa'),
    'Dividido individualmente': ('Each Take', 'Cada toma'),
    'quem bateu ganha pela parte do dano que deu': ('whoever hit gets XP by their share of the damage', 'quien golpeó gana según la parte del daño que hizo'),
    'Dividido igualmente': ('Even Share', 'Compartir de manera equitativa'),
    'a XP é dividida entre os membros que estão no mapa, mesmo quem não bateu': ("the XP is split among the members on the map, even those who didn't hit", 'la XP se reparte entre los miembros que están en el mapa, incluso quien no golpeó'),
    'Num mapa já medido: com duas gravações seguidas de 10 minutos ou uma subida de nível inteira na gravação. Nas gravações de teste, o erro ficou perto de 1% nos trechos com 300 abates ou mais e de 3% nos de menos de 50.': ('On a map already measured: with two back-to-back 10-minute recordings or a whole level-up inside the recording. In the test recordings, the error was about 1% in stretches with 300 kills or more and 3% in those under 50.', 'En un mapa ya medido: con dos grabaciones seguidas de 10 minutos o una subida de nivel entera en la grabación. En las grabaciones de prueba, el error fue de cerca del 1% en los tramos con 300 muertes o más y del 3% en los de menos de 50.'),
    'Caçando sozinho ou em grupo com "Dividido individualmente".': ('Hunting alone or in a party with "Each Take".', 'Cazando solo o en grupo con "Cada toma".'),
    'Em mapas comuns, com monstros que a tabela conhece.': ('On regular maps, with monsters the table knows.', 'En mapas comunes, con monstruos que la tabla conoce.'),
    'Com o evento do servidor marcado certo e os bônus que o replay mostra.': ('With the server event marked correctly and the bonuses the replay shows.', 'Con el evento del servidor marcado correctamente y los bonos que muestra el replay.'),
    'Em sessões longas, com muitos abates no mesmo mapa.': ('In long sessions, with many kills on the same map.', 'En sesiones largas, con muchas muertes en el mismo mapa.'),
    'Num mapa ainda sem medida, ou logo depois de o evento do servidor mudar: vale só a lista de bônus.': ('On a map not yet measured, or right after the server event changes: only the bonus list counts.', 'En un mapa aún sin medida, o justo después de que cambie el evento del servidor: vale solo la lista de bonos.'),
    'Em grupo com "Dividido igualmente": a regra ainda não foi conferida com a XP exata do LATAM.': ('In a party with "Even Share": the rule hasn\'t been checked against LATAM\'s exact XP yet.', 'En grupo con "Compartir de manera equitativa": la regla aún no se comprobó con la XP exacta de LATAM.'),
    'Com monstros que a tabela não conhece (instâncias novas) ou missões que o programa ainda não aprendeu.': ("With monsters the table doesn't know (new instances) or quests the program hasn't learned yet.", 'Con monstruos que la tabla no conoce (instancias nuevas) o misiones que el programa aún no aprendió.'),
    'Com muitos golpes de fora da tela ou de invocações.': ('With many hits from off screen or from summons.', 'Con muchos golpes desde fuera de la pantalla o de invocaciones.'),
    'Em gravações curtas, com poucos abates.': ('In short recordings, with few kills.', 'En grabaciones cortas, con pocas muertes.'),
    'Com bônus que o replay não mostra: eventos sazonais, bônus "[Durante o Evento]" dos itens e o Monster Spotlight fora da lista que o programa traz.': ('With bonuses the replay doesn\'t show: seasonal events, the items\' "[Durante o Evento]" bonuses and Monster Spotlight outside the list the program includes.', 'Con bonos que el replay no muestra: eventos de temporada, bonos "[Durante o Evento]" de los ítems y el Monster Spotlight fuera de la lista que trae el programa.'),
    'Bônus de atacantes: +25% para cada jogador a mais que bateu no monstro (até 12).': ('Attacker bonus: +25% for each extra player who hit the monster (up to 12).', 'Bono de atacantes: +25% por cada jugador más que golpeó al monstruo (hasta 12).'),
    'Bônus do grupo: +20% para cada membro no mapa além do primeiro (até 12).': ('Party bonus: +20% for each member on the map beyond the first (up to 12).', 'Bono del grupo: +20% por cada miembro en el mapa además del primero (hasta 12).'),
    'Se alguém de fora do grupo também bateu, só a parte do dano que o grupo deu é dividida.': ("If someone outside the party also hit, only the party's share of the damage is split.", 'Si alguien de fuera del grupo también golpeó, solo se reparte la parte del daño que hizo el grupo.'),
    'você · 60%': ('you · 60%', 'tú · 60%'),
    'outro jogador · 40%': ('another player · 40%', 'otro jugador · 40%'),
    'Exemplo: um monstro de %s XP; você deu 60%% do dano e outro jogador, 40%%. Você ganha %s × 60%% × 1,25 = %s; o outro, %s.': ('Example: a monster worth %s XP; you did 60%% of the damage and another player 40%%. You get %s × 60%% × 1.25 = %s; the other, %s.', 'Ejemplo: un monstruo de %s XP; hiciste el 60%% del daño y otro jugador, el 40%%. Ganas %s × 60%% × 1,25 = %s; el otro, %s.'),
    'Exemplo: um membro mata sozinho um monstro de %s XP, com 4 membros no mapa. A XP vira %s × 1,6 = %s, e cada um dos 4 ganha %s.': ('Example: one member kills a monster worth %s XP alone, with 4 members on the map. The XP becomes %s × 1.6 = %s, and each of the 4 gets %s.', 'Ejemplo: un miembro mata solo a un monstruo de %s XP, con 4 miembros en el mapa. La XP pasa a %s × 1,6 = %s, y cada uno de los 4 gana %s.'),
    'A "Divisão da EXP" do grupo (Dividido individualmente ou Dividido igualmente): o jogo avisa.': ('The party\'s "How to share EXP" (Each Take or Even Share): the game tells.', 'El "Cómo compartir EXP" del grupo (Cada toma o Compartir de manera equitativa): el juego avisa.'),
    'A ferramenta de replay não grava a XP ganha: só a total no início de cada gravação.': ("The replay tool doesn't record the XP you gain: only the total at the start of each recording.", 'La herramienta de replay no graba la XP ganada: solo la total al inicio de cada grabación.'),
    'O programa tenta inferir a XP de cada monstro que você ': ('The program tries to infer the XP of each monster you ', 'El programa intenta inferir la XP de cada monstruo que '),
    'ajudou a matar': ('helped kill', 'ayudaste a matar'),
    ' com base em variáveis que, em alguns casos, são conhecidas e, em outros, presumidas.': (' from variables that, in some cases, are known and, in others, presumed.', ' con base en variables que, en algunos casos, son conocidas y, en otros, presumidas.'),
    'Para ver a lista completa do que sabemos e do que presumimos, ': ('To see the full list of what we know and what we presume, ', 'Para ver la lista completa de lo que sabemos y de lo que presumimos, '),
    'clique aqui': ('click here', 'haz clic aquí'),
    'Calibrar: grave 10 min e comece outra': ('Calibrate: record 10 min and start another', 'Calibrar: graba 10 min y empieza otra'),
    'Como a XP é estimada: o que sabemos e o que presumimos ›': ('How XP is estimated: what we know and what we presume ›', 'Cómo se estima la XP: lo que sabemos y lo que presumimos ›'),
    'Como funciona': ('How it works', 'Cómo funciona'),
    'Como a XP é estimada: o que sabemos e o que presumimos': ('How XP is estimated: what we know and what we presume', 'Cómo se estima la XP: lo que sabemos y lo que presumimos'),
    'O jogo não grava no replay a XP que você ganha, só a XP total no começo de cada gravação e a cada subida de nível. Entre esses pontos, o programa soma a XP de cada monstro que você ajudou a matar: a XP de base dele, com a penalidade de nível, vezes a sua parte (a do seu dano, ou a da divisão igual do grupo), vezes os bônus. As missões e a EXP de MVP entram por fora.': ("The game doesn't record in the replay the XP you gain, only the total XP at the start of each recording and at each level-up. Between those points, the program adds up the XP of each monster you helped kill: its base XP, with the level penalty, times your share (that of your damage, or of the party's even share), times the bonuses. Quests and MVP EXP are added on top.", 'El juego no graba en el replay la XP que ganas, solo la XP total al inicio de cada grabación y en cada subida de nivel. Entre esos puntos, el programa suma la XP de cada monstruo que ayudaste a matar: su XP base, con la penalización de nivel, por tu parte (la de tu daño, o la del reparto igual del grupo), por los bonos. Las misiones y la EXP de MVP se suman aparte.'),
    'O que sabemos (vem do jogo ou de tabelas conferidas)': ('What we know (from the game or from checked tables)', 'Lo que sabemos (viene del juego o de tablas comprobadas)'),
    'A XP total no começo de cada gravação e em cada subida de nível: exatas, do próprio jogo.': ('The total XP at the start of each recording and at each level-up: exact, from the game itself.', 'La XP total al inicio de cada grabación y en cada subida de nivel: exactas, del propio juego.'),
    'Quais monstros morreram e quem deu dano em cada um: o replay grava os golpes.': ('Which monsters died and who damaged each one: the replay records the hits.', 'Qué monstruos murieron y quién dañó a cada uno: el replay graba los golpes.'),
    'O nível e a XP de base de cada monstro: as tabelas do rAthena e da Divine Pride.': ("Each monster's level and base XP: the rAthena and Divine Pride tables.", 'El nivel y la XP base de cada monstruo: las tablas de rAthena y de Divine Pride.'),
    'A penalidade pela diferença entre o seu nível e o do monstro: a regra do jogo.': ("The penalty for the gap between your level and the monster's: the game rule.", 'La penalización por la diferencia entre tu nivel y el del monstruo: la regla del juego.'),
    'A XP de cada nível: a tabela do jogo, com as diferenças do LATAM conferidas.': ('The XP of each level: the game table, with the LATAM differences checked.', 'La XP de cada nivel: la tabla del juego, con las diferencias de LATAM comprobadas.'),
    'Quando VIP, Cetro do Coração Lunar, Kafra Buff, manuais, Banquete de Njord e Milagre estão ativos: o replay mostra.': ('When VIP, Cetro do Coração Lunar, Kafra Buff, manuals, Banquete de Njord and Milagre are active: the replay shows it.', 'Cuándo VIP, Cetro do Coração Lunar, Kafra Buff, manuales, Banquete de Njord y Milagre están activos: el replay lo muestra.'),
    'Se o grupo divide a EXP igual ou se cada um fica com a sua: o jogo avisa.': ('Whether the party shares EXP evenly or each keeps their own: the game says so.', 'Si el grupo reparte la EXP igual o si cada uno se queda con la suya: el juego lo avisa.'),
    'A EXP de MVP: o jogo manda o valor exato.': ('MVP EXP: the game sends the exact value.', 'La EXP de MVP: el juego manda el valor exacto.'),
    'O que presumimos (pode errar)': ('What we presume (may be wrong)', 'Lo que presumimos (puede fallar)'),
    'O evento do servidor: o replay não mostra. Vale o que você marcar, ou o que o modo Automático deduz da XP exata.': ("The server event: the replay doesn't show it. What counts is what you mark, or what Automatic mode deduces from the exact XP.", 'El evento del servidor: el replay no lo muestra. Vale lo que marques, o lo que el modo Automático deduce de la XP exacta.'),
    'Como os bônus se combinam: evento, VIP e Cetro somam entre si; os bônus dos itens e o Banquete de Njord multiplicam esse grupo; manual e Kafra Buff somam por fora; o Milagre dobra tudo. Medido com a XP exata do jogo, mas nem todas as combinações foram vistas.': ("How the bonuses combine: event, VIP and Cetro add up together; item bonuses and Banquete de Njord multiply that group; manual and Kafra Buff add on top; Milagre doubles everything. Measured with the game's exact XP, but not every combination has been seen.", 'Cómo se combinan los bonos: evento, VIP y Cetro se suman entre sí; los bonos de los objetos y el Banquete de Njord multiplican ese grupo; manual y Kafra Buff se suman aparte; el Milagre duplica todo. Medido con la XP exacta del juego, pero no se vieron todas las combinaciones.'),
    'O bônus de atacantes: +25% na XP do monstro por jogador a mais que bateu nele (a regra do rAthena).': ("The attackers bonus: +25% to the monster's XP for each extra player who hit it (the rAthena rule).", 'El bono de atacantes: +25% en la XP del monstruo por cada jugador más que le pegó (la regla de rAthena).'),
    'A divisão igual do grupo: +20% por membro além do primeiro, dividido entre os membros no mapa (browiki). Quem está no mapa sai dos sinais de vida e de posição que o jogo manda; um membro sem sinal fica de fora.': ("The party's even share: +20% per member beyond the first, divided among the members on the map (browiki). Who is on the map comes from the HP and position signals the game sends; a member with no signal is left out.", 'El reparto igual del grupo: +20% por miembro además del primero, dividido entre los miembros en el mapa (browiki). Quién está en el mapa sale de las señales de vida y de posición que manda el juego; un miembro sin señal queda fuera.'),
    'A sua parte do dano: golpes que o replay não mostra (de fora da tela, de algumas invocações) mudam a parte.': ("Your share of the damage: hits the replay doesn't show (off screen, from some summons) change the share.", 'Tu parte del daño: los golpes que el replay no muestra (fuera de la pantalla, de algunas invocaciones) cambian la parte.'),
    'Monstros novos ou de instância que a tabela não conhece: a XP deles fica de fora (aparece como desconhecida).': ("New or instance monsters the table doesn't know: their XP is left out (it shows as unknown).", 'Monstruos nuevos o de instancia que la tabla no conoce: su XP queda fuera (aparece como desconocida).'),
    'A XP das missões: só a das missões que o programa conhece ou já aprendeu.': ('Quest XP: only from the quests the program knows or has already learned.', 'La XP de las misiones: solo la de las misiones que el programa conoce o ya aprendió.'),
    'Eventos que o programa não conhece, como o destaque de monstros e os eventos sazonais.': ("Events the program doesn't know, such as monster spotlights and seasonal events.", 'Eventos que el programa no conoce, como el destaque de monstruos y los eventos de temporada.'),
    'A XP perdida quando você morre.': ('The XP lost when you die.', 'La XP perdida cuando mueres.'),
    'Como calibrar (o que deixa a estimativa exata)': ('How to calibrate (what makes the estimate exact)', 'Cómo calibrar (lo que deja la estimación exacta)'),
    'A melhor forma: grave sessões de 10 minutos e, ao parar uma, comece outra imediatamente (o programa aceita até 3 minutos entre as duas). Cada gravação seguida dá a XP exata do trecho anterior, e o modo Automático passa a corrigir a estimativa daquele mapa com essa medida. Trechos de menos de 10 min não contam.': ("The best way: record 10-minute sessions and, when you stop one, start another right away (the program accepts up to 3 minutes between them). Each back-to-back recording gives the exact XP of the previous stretch, and Automatic mode then corrects that map's estimate with the measurement. Stretches under 10 min don't count.", 'La mejor forma: graba sesiones de 10 minutos y, al detener una, empieza otra de inmediato (el programa acepta hasta 3 minutos entre las dos). Cada grabación seguida da la XP exacta del tramo anterior, y el modo Automático pasa a corregir la estimación de ese mapa con esa medida. Los tramos de menos de 10 min no cuentan.'),
    'Uma subida de nível inteira dentro da gravação também é uma medida exata.': ('A whole level-up inside the recording is also an exact measurement.', 'Una subida de nivel entera dentro de la grabación también es una medida exacta.'),
    'Durante a medida, farme no mesmo mapa e com os mesmos bônus, e repita algumas vezes para ela ficar firme.': ('While measuring, farm on the same map with the same bonuses, and repeat a few times so it holds.', 'Durante la medida, farmea en el mismo mapa y con los mismos bonos, y repite algunas veces para que quede firme.'),
    'Marque os bônus certos na lista "Bônus de XP", principalmente o evento do servidor; quando o evento mudar, meça de novo.': ('Mark the right bonuses in the "XP bonuses" list, mainly the server event; when the event changes, measure again.', 'Marca los bonos correctos en la lista "Bonos de XP", sobre todo el evento del servidor; cuando el evento cambie, vuelve a medir.'),
    '⟳ %s ainda não tem medida de XP exata: a previsão aqui é só a da lista de bônus. A melhor forma de calibrar: farme 10 minutos neste mapa, pare a gravação no jogo e comece outra imediatamente (o programa aceita até 3 minutos entre as duas), sem trocar de mapa nem de bônus. Cada gravação seguida dá a XP exata do trecho anterior, e o modo Automático passa a usar essa medida neste mapa. Repita algumas vezes para a medida ficar firme.': ('⟳ %s has no exact XP measurement yet: the forecast here comes only from the bonus list. The best way to calibrate: farm 10 minutes on this map, stop the recording in the game and start another right away (the program accepts up to 3 minutes between them), without changing map or bonuses. Each back-to-back recording gives the exact XP of the previous stretch, and Automatic mode then uses that measurement on this map. Repeat a few times so it holds.', '⟳ %s todavía no tiene medida de XP exacta: la previsión aquí sale solo de la lista de bonos. La mejor forma de calibrar: farmea 10 minutos en este mapa, detén la grabación en el juego y empieza otra de inmediato (el programa acepta hasta 3 minutos entre las dos), sin cambiar de mapa ni de bonos. Cada grabación seguida da la XP exacta del tramo anterior, y el modo Automático pasa a usar esa medida en este mapa. Repite algunas veces para que la medida quede firme.'),
    '⟳ A última medida de XP exata (%s) é de %d dias atrás. Se o evento do servidor mudou ou acabou, a previsão só acerta depois de uma medida nova. A melhor forma de calibrar: farme 10 minutos, pare a gravação no jogo e comece outra imediatamente (o programa aceita até 3 minutos entre as duas). Cada gravação seguida dá a XP exata do trecho anterior.': ('⟳ The last exact XP measurement (%s) is %d days old. If the server event changed or ended, the forecast is only right after a new measurement. The best way to calibrate: farm 10 minutes, stop the recording in the game and start another right away (the program accepts up to 3 minutes between them). Each back-to-back recording gives the exact XP of the previous stretch.', '⟳ La última medida de XP exacta (%s) es de hace %d días. Si el evento del servidor cambió o terminó, la previsión solo acierta después de una medida nueva. La mejor forma de calibrar: farmea 10 minutos, detén la grabación en el juego y empieza otra de inmediato (el programa acepta hasta 3 minutos entre las dos). Cada grabación seguida da la XP exacta del tramo anterior.'),
    'A XP é uma estimativa': ('XP is an estimate', 'La XP es una estimación'),
    'O replay não grava a XP ganha. O programa estima pelos monstros e pelos seus bônus.': (
        "The replay doesn't record the XP you gain. The program estimates it from the monsters and your bonuses.",
        'El replay no graba la XP ganada. El programa la estima por los monstruos y tus bonos.'),
    'Para chegar perto, marque os bônus e grave uma subida de nível.': (
        'To get closer, mark your bonuses and record a level-up.',
        'Para acercarte, marca los bonos y graba una subida de nivel.'),
    'Entendi': ('Got it', 'Entendido'),
    'Como calibrar': ('How to calibrate', 'Cómo calibrar'),
    'A XP desta aba é uma estimativa': ('The XP on this tab is an estimate', 'La XP de esta pestaña es una estimación'),
    'O jogo não grava no replay a XP que você ganha, só a XP total no começo de cada gravação. Por isso o programa '
    'estima: soma a XP de cada monstro que você ajudou a matar (pela tabela do rAthena e da Divine Pride), com a '
    'penalidade de nível, a sua parte do dano (ou a divisão igual do grupo) e os seus bônus.': (
        "The game doesn't record in the replay the XP you gain, only the total XP at the start of each recording. So "
        "the program estimates it: it adds up the XP of each monster you helped kill (from the rAthena and Divine Pride "
        "tables), with the level penalty, your share of the damage (or the party's even share) and your bonuses.",
        'El juego no graba en el replay la XP que ganas, solo la XP total al inicio de cada grabación. Por eso el '
        'programa la estima: suma la XP de cada monstruo que ayudaste a matar (por la tabla de rAthena y de Divine '
        'Pride), con la penalización de nivel, tu parte del daño (o el reparto igual del grupo) y tus bonos.'),
    'A estimativa pode errar quando o evento do servidor não está marcado (o replay não mostra o evento); quando os '
    'monstros são novos ou de instância e a tabela não os conhece (eles aparecem como XP desconhecida); quando há '
    'missões cuja XP o programa não sabe; quando você morre e perde XP; e no grupo, quando os outros membros não dão '
    'sinal de que estão no mapa. No replay de outra pessoa, os bônus dela não estão marcados.': (
        "The estimate can be off when the server event isn't marked (the replay doesn't show the event); when the "
        "monsters are new or from an instance and the table doesn't know them (they show as unknown XP); when there "
        "are quests whose XP the program doesn't know; when you die and lose XP; and in a party, when the other "
        "members give no sign they are on the map. In someone else's replay, their bonuses aren't marked.",
        'La estimación puede fallar cuando el evento del servidor no está marcado (el replay no muestra el evento); '
        'cuando los monstruos son nuevos o de instancia y la tabla no los conoce (aparecen como XP desconocida); '
        'cuando hay misiones cuya XP el programa no sabe; cuando mueres y pierdes XP; y en grupo, cuando los otros '
        'miembros no dan señal de que están en el mapa. En el replay de otra persona, sus bonos no están marcados.'),
    'Para chegar perto: marque os bônus certos na lista "Bônus de XP" abaixo (manual, VIP, evento do servidor...). E '
    'grave uma subida de nível inteira, ou sessões seguidas do mesmo personagem: com a XP exata do começo de cada '
    'gravação, o programa mede quanto você ganhou de verdade e, no modo Automático, corrige a estimativa com essa '
    'medida (e descobre o evento do servidor). Trechos de menos de 10 min não contam.': (
        'To get closer: mark the right bonuses in the "XP bonuses" list below (manual, VIP, server event...). And record '
        'a whole level-up, or back-to-back sessions of the same character: with the exact XP at the start of each '
        'recording, the program measures how much you really gained and, in Automatic mode, corrects the estimate with '
        'that measurement (and finds the server event). Stretches under 10 min don\'t count.',
        'Para acercarte: marca los bonos correctos en la lista "Bonos de XP" de abajo (manual, VIP, evento del '
        'servidor...). Y graba una subida de nivel entera, o sesiones seguidas del mismo personaje: con la XP exacta '
        'del inicio de cada grabación, el programa mide cuánto ganaste de verdad y, en el modo Automático, corrige la '
        'estimación con esa medida (y descubre el evento del servidor). Los tramos de menos de 10 min no cuentan.'),
    'Dia comum de trabalho': ('An ordinary workday', 'Un día común de trabajo'),
    'Uma sessão de produção ou de caçada que não ganhou nenhum outro cartão: o que você criou ou caçou, e em quanto '
    'tempo': (
        'A production or hunting session that got no other card: what you made or hunted, and how long it took',
        'Una sesión de producción o de caza que no ganó ninguna otra tarjeta: lo que creaste o cazaste, y en cuánto '
        'tiempo'),
    # teste70: o "Dia comum de trabalho" da caçada
    '%s abates do grupo': ('%s party kills', '%s muertes del grupo'),
    '%s e +%s do nível em %s de caça. Bate o ponto e até amanhã.': (
        '%s and +%s of the level in %s of hunting. Clock out and see you tomorrow.',
        '%s y +%s del nivel en %s de caza. Marca la salida y hasta mañana.'),
    '%s em %s de caça. Bate o ponto e até amanhã.': (
        '%s in %s of hunting. Clock out and see you tomorrow.',
        '%s en %s de caza. Marca la salida y hasta mañana.'),
    '%s em %s de produção. Bate o ponto e até amanhã.': (
        '%s in %s of production. Clock out and see you tomorrow.',
        '%s en %s de producción. Marca la salida y hasta mañana.'),
    '%s itens de %d produtos em %s de produção. Bate o ponto e até amanhã.': (
        '%s items of %d products in %s of production. Clock out and see you tomorrow.',
        '%s objetos de %d productos en %s de producción. Marca la salida y hasta mañana.'),
    '%s itens': ('%s items', '%s objetos'),
    'Buff': ('Buff', 'Buff'),
    'Aviso no widget': ('Widget alert', 'Aviso en el widget'),
    'Segundos antes': ('Seconds before', 'Segundos antes'),
    'Som ao começar': ('Sound at start', 'Sonido al empezar'),
    'Som ao acabar': ('Sound at end', 'Sonido al terminar'),
    'Tom': ('Tone', 'Tono'),
})

# teste64: a caça (o túmulo sem a hora, o som do túmulo, a propriedade, o tamanho e a raça do MVP)
CATALOG.update({
    'Achou o túmulo do MVP': ("Found the MVP's tomb", 'Encontraste la tumba del MVP'),
    '⚠ Clique no túmulo para registrar a hora, ou informe aqui': (
        '⚠ Click the tomb to record the time, or enter it here',
        '⚠ Haz clic en la tumba para registrar la hora, o escríbela aquí'),
    'Volta até %s (túmulo visto às %s, sem a hora da morte)': (
        'Back by %s (tomb seen at %s, no time of death)',
        'Vuelve hasta las %s (tumba vista a las %s, sin la hora de la muerte)'),
    '⌚ Informar a hora': ('⌚ Enter the time', '⌚ Escribir la hora'),
    'Digitar a hora que o túmulo mostra (se não deu para clicar nele)': (
        "Type the time the tomb shows (if you couldn't click it)",
        'Escribir la hora que muestra la tumba (si no pudiste hacer clic)'),
    'A hora que aparece ao clicar no túmulo de %s (ex.: 23:45):': (
        "The time shown when you click %s's tomb (e.g. 23:45):",
        'La hora que aparece al hacer clic en la tumba de %s (ej.: 23:45):'),
    'Hora no túmulo': ('Time on the tomb', 'Hora en la tumba'),
    '"%s" não é uma hora. Digite como o túmulo mostra, por exemplo 23:45:': (
        '"%s" is not a time. Type it as the tomb shows, e.g. 23:45:',
        '"%s" no es una hora. Escríbela como la muestra la tumba, por ejemplo 23:45:'),
    'Informar a hora do túmulo…': ("Enter the tomb's time…", 'Escribir la hora de la tumba…'),
    'Amorfo': ('Formless', 'Amorfo'),
    'Morto-Vivo': ('Undead', 'No muerto'),
    'Bruto': ('Brute', 'Bestia'),
    'Planta': ('Plant', 'Planta'),
    'Inseto': ('Insect', 'Insecto'),
    'Peixe': ('Fish', 'Pez'),
    'Demônio': ('Demon', 'Demonio'),
    'Humanoide': ('Demi-Human', 'Semihumano'),
    'Anjo': ('Angel', 'Ángel'),
    'Dragão': ('Dragon', 'Dragón'),
})

# teste65: o cenário da XP no grupo (reconhecer, mostrar e trocar; quantos recebem a XP)
CATALOG.update({
    'Grupo matando longe': ('Party killing far away', 'Grupo matando lejos'),
    'Dando leech para %d': ('Giving leech to %d', 'Dando leech a %d'),
    'Com %d acompanhando': ('With %d following', 'Con %d acompañando'),
    'Grupo junto (abates à vista)': ('Party together (kills in view)', 'Grupo junto (muertes a la vista)'),
    'Clique para trocar o cenário ou quantos recebem a XP': (
        'Click to change the scenario or how many get the XP',
        'Haz clic para cambiar el escenario o cuántos reciben la XP'),
    'recebendo': ('getting XP', 'recibiendo'),
    'escolhido por você': ('chosen by you', 'elegido por ti'),
    'Automático (agora: %s)': ('Automatic (now: %s)', 'Automático (ahora: %s)'),
    'sozinho': ('solo', 'solo'),
    'Abates à vista (leech, slaves, grupo junto)': ('Kills in view (leech, slaves, party together)',
                                                     'Muertes a la vista (leech, slaves, grupo junto)'),
    'Membros matando longe (XP pelas leituras)': ('Members killing far away (XP from your readings)',
                                                   'Miembros matando lejos (XP por tus lecturas)'),
    'Automático (%d no mapa)': ('Automatic (%d on the map)', 'Automático (%d en el mapa)'),
    'Recebendo a XP: %d': ('Getting the XP: %d', 'Reciben la XP: %d'),
    'Vale para esta gravação, neste mapa': ('Applies to this recording, on this map',
                                            'Vale para esta grabación, en este mapa'),
})

# teste68: sem a hora da morte, "Sem coleta" no lugar do número (o usuário: "O problema é só esse número sem sentido")
CATALOG.update({
    'Sem coleta': ('Not collected', 'Sin registro'),
    'túmulo visto %s': ('tomb seen %s', 'tumba vista %s'),
    'sem coleta: clique no túmulo no jogo': ('not collected: click the tomb in the game',
                                             'sin registro: haz clic en la tumba en el juego'),
    'morto · sem coleta': ('dead · not collected', 'muerto · sin registro'),
    'Túmulo visto às %s, sem coleta da hora da morte': ('Tomb seen at %s, time of death not collected',
                                                         'Tumba vista a las %s, sin registro de la hora de la muerte'),
    # teste69: a janelinha da hora do túmulo (como a da XP)
    '"%s" não é uma hora. Digite como o túmulo mostra, por exemplo 23:45': (
        '"%s" is not a time. Type it as the tomb shows, e.g. 23:45',
        '"%s" no es una hora. Escríbela como la muestra la tumba, por ejemplo 23:45'),
    'Digite a hora como o túmulo mostra, por exemplo 23:45': ('Type the time as the tomb shows, e.g. 23:45',
                                                              'Escribe la hora como la muestra la tumba, por ejemplo 23:45'),
})

# teste71: a aba Dano (os outros grupos), a aba Alvos por monstro e a soma das sessões do Histórico
CATALOG.update({
    'seu grupo': ('your party', 'tu grupo'),
    'outros grupos': ('other parties', 'otros grupos'),
    'XP base %s': ('Base XP %s', 'EXP base %s'),
    'Seu dano: %s': ('Your damage: %s', 'Tu daño: %s'),
    'Fechar as informações': ('Close the details', 'Cerrar la información'),
    'Mais informações': ('More details', 'Más información'),
    'Monstro: %s': ('Monster: %s', 'Monstruo: %s'),
    'Até %d. Também dá para fixar com o botão direito numa linha das abas XP, Drops e Alvos.': (
        'Up to %d. You can also pin with a right click on a row of the XP, Drops and Targets tabs.',
        'Hasta %d. También puedes fijar con clic derecho en una línea de las pestañas XP, Drops y Objetivos.'),
    'Cada gravação de farm (10 abates ou mais com XP) é salva aqui sozinha quando acaba, e também quando você abre um '
    'replay de farm. Clique numa para ver o resumo; com Ctrl ou Shift, escolha várias para ver a soma.': (
        'Each farm recording (10 or more kills with XP) is saved here by itself when it ends, and also when you open a '
        'farm replay. Click one to see the summary; with Ctrl or Shift, pick several to see them added up.',
        'Cada grabación de farm (10 muertes o más con XP) se guarda aquí sola cuando termina, y también cuando abres un '
        'replay de farm. Haz clic en una para ver el resumen; con Ctrl o Shift, elige varias para ver la suma.'),
    'Cada caça (do ligar ao desligar o modo Caça de MVPs no widget) é salva aqui. Clique numa para ver o resumo; com '
    'Ctrl ou Shift, escolha várias para ver a soma.': (
        'Each hunt (from turning MVP Hunt on to turning it off in the widget) is saved here. Click one to see the '
        'summary; with Ctrl or Shift, pick several to see them added up.',
        'Cada cacería (de encender a apagar el modo Caza de MVPs en el widget) se guarda aquí. Haz clic en una para ver '
        'el resumen; con Ctrl o Shift, elige varias para ver la suma.'),
    'Cada sessão de produção é salva aqui sozinha quando a gravação acaba, e também quando você abre um replay com '
    'criações. Clique numa para ver o resumo; com Ctrl ou Shift, escolha várias para ver a soma.': (
        'Each production session is saved here by itself when the recording ends, and also when you open a replay '
        'with crafting. Click one to see the summary; with Ctrl or Shift, pick several to see them added up.',
        'Cada sesión de producción se guarda aquí sola cuando la grabación termina, y también cuando abres un replay '
        'con creaciones. Haz clic en una para ver el resumen; con Ctrl o Shift, elige varias para ver la suma.'),
    'Os monstros e os itens somam os mais vistos de cada sessão (até 6 de cada uma).': (
        'Monsters and items add up the most seen of each session (up to 6 from each).',
        'Los monstruos y los objetos suman los más vistos de cada sesión (hasta 6 de cada una).'),
    'Sessões': ('Sessions', 'Sesiones'),
    'Tempo de farm': ('Farm time', 'Tiempo de farm'),
    'Caças': ('Hunts', 'Cacerías'),
    'Tempo médio até achar': ('Average time to find', 'Tiempo medio hasta encontrar'),
    'MVP morto': ('MVP killed', 'MVP muerto'),
    '%d sessões de farm somadas': ('%d farm sessions added up', '%d sesiones de farm sumadas'),
    '%d de %d': ('%d of %d', '%d de %d'),
    '%d caças · achou %d · %s': ('%d hunts · found %d · %s', '%d cacerías · encontró %d · %s'),
    '%s abates em %d sessões': ('%s kills in %d sessions', '%s muertes en %d sesiones'),
    '%s abates em 1 sessão': ('%s kills in 1 session', '%s muertes en 1 sesión'),
    '%d caças somadas': ('%d hunts added up', '%d cacerías sumadas'),
    '×%s em %d sessões': ('×%s in %d sessions', '×%s en %d sesiones'),
    '×%s em 1 sessão': ('×%s in 1 session', '×%s en 1 sesión'),
    'O lucro soma as %d sessões com preço de venda; as outras ficam de fora.': (
        'The profit adds up the %d sessions with a selling price; the others are left out.',
        'La ganancia suma las %d sesiones con precio de venta; las otras quedan fuera.'),
    '%d sessões de produção somadas': ('%d production sessions added up', '%d sesiones de producción sumadas'),
    # teste72: a lista de itens do Histórico completa
    '%d itens ocultos no widget ficam de fora (botão direito no widget › Itens ocultos).': (
        '%d items hidden in the widget are left out (right click on the widget › Hidden items).',
        '%d objetos ocultos en el widget quedan fuera (clic derecho en el widget › Objetos ocultos).'),
    'Salva por uma versão anterior: só os 6 itens e os 6 monstros mais vistos. Abra o replay de novo para ver tudo.': (
        'Saved by an earlier version: only the 6 most seen items and monsters. Open the replay again to see them all.',
        'Guardada por una versión anterior: solo los 6 objetos y los 6 monstruos más vistos. Abre el replay de nuevo '
        'para verlo todo.'),
    'Algumas sessões foram salvas por uma versão anterior, só com os 6 itens e os 6 monstros mais vistos: abra os '
    'replays de novo para ver tudo.': (
        'Some sessions were saved by an earlier version, with only the 6 most seen items and monsters: open the '
        'replays again to see them all.',
        'Algunas sesiones se guardaron con una versión anterior, solo con los 6 objetos y los 6 monstruos más vistos: '
        'abre los replays de nuevo para verlo todo.'),
})

# a captura de rede (teste): o menu, o rodapé, o relatório da sessão
CATALOG.update({
    'Relatório completo desta sessão…': ('Full report of this session…', 'Informe completo de esta sesión…'),
    'Captura de rede (teste)': ('Network capture (test)', 'Captura de red (prueba)'),
    'RELATÓRIO DA SESSÃO': ('SESSION REPORT', 'INFORME DE LA SESIÓN'),
    'Origem: %s': ('Source: %s', 'Origen: %s'),
    'Começou em %04d-%02d-%02d %02d:%02d:%02d · duração %s': (
        'Started on %04d-%02d-%02d %02d:%02d:%02d · length %s',
        'Empezó el %04d-%02d-%02d %02d:%02d:%02d · duración %s'),
    'Personagem: %s · %s · nível %s': ('Character: %s · %s · level %s', 'Personaje: %s · %s · nivel %s'),
    'XP por monstro (abates em que você bateu):': ('XP per monster (kills you hit):',
                                                   'XP por monstruo (muertes en las que golpeaste):'),
    'Meu dano: %s (%s) · DPS no tempo de combate: %s · golpes: %d · críticos: %d · erros: %d': (
        'My damage: %s (%s) · DPS over combat time: %s · hits: %d · crits: %d · misses: %d',
        'Mi daño: %s (%s) · DPS en el tiempo de combate: %s · golpes: %d · críticos: %d · fallos: %d'),
    'Dano recebido: %s em %d golpes · mortes: %d': ('Damage taken: %s in %d hits · deaths: %d',
                                                    'Daño recibido: %s en %d golpes · muertes: %d'),
    'Por skill:': ('By skill:', 'Por skill:'),
    'Por alvo (dano de todos os jogadores à vista):': ('By target (damage from every player in sight):',
                                                       'Por objetivo (daño de todos los jugadores a la vista):'),
    'Jogadores à vista:': ('Players in sight:', 'Jugadores a la vista:'),
    'Abates e itens': ('Kills and items', 'Muertes causadas y objetos'),
    'Abates em que você bateu: %d%s': ('Kills you hit: %d%s', 'Muertes en las que golpeaste: %d%s'),
    'Itens que caíram à vista: %d · que entraram na sua bolsa: %d': (
        'Items dropped in sight: %d · that went into your inventory: %d',
        'Objetos que cayeron a la vista: %d · que entraron en tu inventario: %d'),
    'captura de rede (teste)': ('network capture (test)', 'captura de red (prueba)'),
    'replay gravado pelo jogo': ('replay recorded by the game', 'replay grabado por el juego'),
    'Arquivo: %s': ('File: %s', 'Archivo: %s'),
    'XP de base ganha: %s (exata: o que o servidor avisou)': (
        'Base XP gained: %s (exact: what the server reported)',
        'XP de base ganada: %s (exacta: lo que avisó el servidor)'),
    '  dos abates em que você bateu: %s · de missões entregues: %s · do grupo, fora da tela: %s': (
        '  from kills you hit: %s · from quests turned in: %s · from the party, off screen: %s',
        '  de muertes en las que golpeaste: %s · de misiones entregadas: %s · del grupo, fuera de pantalla: %s'),
    '  fator real sobre a tabela de monstros: ×%s': ('  real factor over the monster table: ×%s',
                                                     '  factor real sobre la tabla de monstruos: ×%s'),
    'XP de base estimada: %s (o replay não guarda a XP; fator ×%s)': (
        'Estimated base XP: %s (the replay does not store XP; factor ×%s)',
        'XP de base estimada: %s (el replay no guarda la XP; factor ×%s)'),
    '  subiu para o nível %d aos %s': ('  reached level %d at %s', '  subió al nivel %d a los %s'),
    '  missão %s entregue aos %s: %s': ('  quest %s turned in at %s: %s', '  misión %s entregada a los %s: %s'),
    'Maior golpe: %s de %s em %s aos %s': ('Biggest hit: %s by %s on %s at %s',
                                           'Golpe más grande: %s de %s en %s a los %s'),
    'Efeitos no personagem (tempo ligado no combate)': ('Effects on the character (time on during combat)',
                                                        'Efectos en el personaje (tiempo activo en combate)'),
    'O que só a rede trouxe': ('What only the network brought', 'Lo que solo trajo la red'),
    'Ganhos de XP avisados: %d · mortes de membros do grupo (mesmo fora da tela): %d · monstros com título: %d · '
    'áreas de skill avisadas no chão: %d': (
        'XP gains reported: %d · party member deaths (even off screen): %d · monsters with a title: %d · skill areas '
        'warned on the ground: %d',
        'Ganancias de XP avisadas: %d · muertes de miembros del grupo (incluso fuera de pantalla): %d · monstruos '
        'con título: %d · áreas de skill avisadas en el suelo: %d'),
    'classe ainda não vista': ('class not seen yet', 'clase aún no vista'),
    'ainda não visto': ('not seen yet', 'aún no visto'),
    '  %s do nível · por hora: %s': ('  %s of the level · per hour: %s', '  %s del nivel · por hora: %s'),
    '  pela lista de bônus do programa os abates dariam %s: real ÷ lista = %s': (
        "  by the program's bonus list the kills would give %s: real ÷ list = %s",
        '  por la lista de bonos del programa las muertes darían %s: real ÷ lista = %s'),
    'Barra de XP: nível %d %s  ->  nível %d %s': ('XP bar: level %d %s  ->  level %d %s',
                                                  'Barra de XP: nivel %d %s  ->  nivel %d %s'),
    'monstro': ('monster', 'monstruo'),
    'nível': ('level', 'nivel'),
    'na tabela': ('in the table', 'en la tabla'),
    'fator': ('factor', 'factor'),
    'XP total': ('total XP', 'XP total'),
    'skill': ('skill', 'skill'),
    'dano': ('damage', 'daño'),
    'golpes': ('hits', 'golpes'),
    'maior': ('biggest', 'mayor'),
    'alvo': ('target', 'objetivo'),
    'quantos': ('count', 'cuántos'),
    'jogador': ('player', 'jugador'),
    'mortes': ('deaths', 'muertes'),
    'item': ('item', 'objeto'),
    'efeito': ('effect', 'efecto'),
    'tipo': ('type', 'tipo'),
    'ligado': ('on', 'activo'),
    'vezes': ('times', 'veces'),
    'o Windows não liberou a captura como administrador': ('Windows did not allow the capture as administrator',
                                                           'Windows no permitió la captura como administrador'),
    'Rede ligada · entre com um personagem': ('Network on · log in a character', 'Red activa · entra con un personaje'),
    'Relatório da sessão': ('Session report', 'Informe de la sesión'),
    'Convertendo %s…': ('Converting %s…', 'Convirtiendo %s…'),
    'Com a captura de rede o Replay Master lê o que o servidor manda para o jogo direto da rede, sem precisar gravar '
    'replay.\n\n• Só lê: não envia nada e não mexe no jogo nem na memória dele.\n• Precisa do Npcap, um driver '
    'gratuito. Se ele faltar, o programa mostra onde baixar.\n• É um teste: o jogo tem antitrapaça e as regras do '
    'servidor não falam de programas assim. O uso é por sua conta.\n\nLigar agora?': (
        'With the network capture Replay Master reads what the server sends to the game straight from the network, '
        'with no need to record a replay.\n\n• It only reads: it sends nothing and does not touch the game or its '
        'memory.\n• It needs Npcap, a free driver. If it is missing, the program shows where to download it.\n• It '
        'is a test: the game has anti-cheat and the server rules do not mention programs like this. Use it at your '
        'own risk.\n\nTurn it on now?',
        'Con la captura de red Replay Master lee lo que el servidor manda al juego directamente de la red, sin '
        'necesidad de grabar un replay.\n\n• Solo lee: no envía nada y no toca el juego ni su memoria.\n• Necesita '
        'Npcap, un driver gratuito. Si falta, el programa muestra dónde descargarlo.\n• Es una prueba: el juego '
        'tiene antitrampas y las reglas del servidor no hablan de programas así. El uso corre por tu cuenta.'
        '\n\n¿Activar ahora?'),
    'Rede ligada · abra o jogo': ('Network on · open the game', 'Red activa · abre el juego'),
    'Rede: use um item ou uma skill (ou troque de mapa) para o programa achar o personagem': (
        'Network: use an item or a skill (or change maps) so the program can find the character',
        'Red: usa un objeto o una skill (o cambia de mapa) para que el programa encuentre al personaje'),
    'Rede · sessão encerrada': ('Network · session ended', 'Red · sesión terminada'),
    'Ler o jogo pela rede, sem gravar replay': ('Read the game from the network, no replay recording',
                                                'Leer el juego por la red, sin grabar replay'),
    'Salvar cópia para compartilhar…': ('Save a copy to share…', 'Guardar copia para compartir…'),
    'Salvar cópia para assistir no jogo…': ('Save a copy to watch in the game…',
                                            'Guardar copia para ver en el juego…'),
    'Converter captura do Wireshark (.pcapng)…': ('Convert a Wireshark capture (.pcapng)…',
                                                  'Convertir una captura de Wireshark (.pcapng)…'),
    'Abrir a pasta das sessões': ('Open the sessions folder', 'Abrir la carpeta de las sesiones'),
    'Nenhuma sessão aberta ainda.': ('No session open yet.', 'Ninguna sesión abierta todavía.'),
    'Salvar cópia': ('Save copy', 'Guardar copia'),
    'Captura do Wireshark': ('Wireshark capture', 'Captura de Wireshark'),
    'a captura não começou (o Windows não liberou?)': ('the capture did not start (did Windows deny it?)',
                                                       'la captura no empezó (¿Windows no la permitió?)'),
    'Rede: ligando a captura…': ('Network: starting the capture…', 'Red: activando la captura…'),
    'Rede · %s': ('Network · %s', 'Red · %s'),
    'Rede: %s': ('Network: %s', 'Red: %s'),
    'Rede · %s · trocando de servidor…': ('Network · %s · changing servers…', 'Red · %s · cambiando de servidor…'),
    'nenhuma placa de rede aberta': ('no network adapter open', 'ningún adaptador de red abierto'),
    'Npcap': ('Npcap', 'Npcap'),
    'O mais ativo': ('The most active', 'El más activo'),
    'Seguir': ('Follow', 'Seguir'),
    'Tudo o que o programa leu desta sessão. Nada é enviado: copie ou salve e mande para quem quiser. Sem a caixa '
    'marcada, os jogadores aparecem pela classe.': (
        'Everything the program read from this session. Nothing is sent: copy or save it and send it to whoever '
        'you want. With the box unticked, players are shown by class.',
        'Todo lo que el programa leyó de esta sesión. No se envía nada: copia o guarda y mándalo a quien quieras. '
        'Sin la casilla marcada, los jugadores aparecen por la clase.'),
    'Mostrar os nomes dos jogadores': ('Show player names', 'Mostrar los nombres de los jugadores'),
    'Atualizar': ('Refresh', 'Actualizar'),
    'Cópia salva com %d pacotes; %d que só a rede traz ficaram de fora.\n\nPara assistir no jogo, ponha o arquivo '
    'na pasta Replay do jogo.': (
        'Copy saved with %d packets; %d that only the network brings were left out.\n\nTo watch it in the game, put '
        "the file in the game's Replay folder.",
        'Copia guardada con %d paquetes; %d que solo trae la red quedaron fuera.\n\nPara verla en el juego, pon el '
        'archivo en la carpeta Replay del juego.'),
    'Captura de rede': ('Network capture', 'Captura de red'),
    'Nenhuma sessão de jogo encontrada nessa captura.': ('No game session found in that capture.',
                                                         'Ninguna sesión de juego encontrada en esa captura.'),
    '%d sessões criadas em %s. A maior foi aberta.': ('%d sessions created in %s. The largest one was opened.',
                                                      '%d sesiones creadas en %s. Se abrió la mayor.'),
    'Ligando…': ('Starting…', 'Activando…'),
    '%d pacotes perdidos pela placa': ('%d packets dropped by the adapter', '%d paquetes perdidos por el adaptador'),
    'O Windows vai pedir permissão de administrador': ('Windows will ask for administrator permission',
                                                       'Windows pedirá permiso de administrador'),
    'Automática': ('Automatic', 'Automática'),
    'XP ganha': ('XP gained', 'XP ganada'),
    'Taxas que o servidor mandou: EXP %s · drop %s · perda de XP ao morrer %s%s': (
        'Rates the server sent: EXP %s · drop %s · XP loss on death %s%s',
        'Tasas que mandó el servidor: EXP %s · drop %s · pérdida de XP al morir %s%s'),
    'agora (exato)': ('now (exact)', 'ahora (exacto)'),
    '%s agora (exato)': ('%s now (exact)', '%s ahora (exacto)'),
    '×%s exato (rede)': ('×%s exact (network)', '×%s exacto (red)'),
    'XP exata: o que o servidor avisou (captura de rede)': ('exact XP: what the server reported (network capture)',
                                                           'XP exacta: lo que avisó el servidor (captura de red)'),
})

# a XP pela captura de rede: o evento que o servidor informa, a origem da XP, a lista ao lado do servidor, o aprendizado
CATALOG.update({
    'XP: o servidor informou evento de +%d%% (marcado)': ('XP: the server reported a +%d%% event (set)',
                                                          'XP: el servidor informó un evento de +%d%% (marcado)'),
    'XP: o servidor informou que não há evento agora (desmarcado)': (
        'XP: the server reported no event right now (cleared)',
        'XP: el servidor informó que no hay evento ahora (desmarcado)'),
    'exato (rede)': ('exact (network)', 'exacto (red)'),
    'XP vinda do grupo': ('XP from the party', 'XP venida del grupo'),
    'XP sem abate à vista': ('XP with no kill on screen', 'XP sin muerte a la vista'),
    'outras fontes': ('other sources', 'otras fuentes'),
    'à vista %s · longe %s': ('on screen %s · away %s', 'a la vista %s · lejos %s'),
    'informado pelo servidor nesta sessão': ('reported by the server in this session',
                                             'informado por el servidor en esta sesión'),
    'XP exata do servidor nesta sessão': ('exact XP from the server in this session',
                                          'XP exacta del servidor en esta sesión'),
    'XP ganha no recorte': ('XP gained in the selection', 'XP ganada en el recorte'),
    'XP exata nesta sessão': ('Exact XP in this session', 'XP exacta en esta sesión'),
    'o que o servidor avisou': ('what the server reported', 'lo que avisó el servidor'),
    'não dá para saber: a captura começou com o jogo já aberto': (
        'cannot be known: the capture started with the game already open',
        'no se puede saber: la captura empezó con el juego ya abierto'),
    'valor exato que o servidor pagou': ('exact amount the server paid', 'valor exacto que pagó el servidor'),
    'recompensa %s × %s': ('reward %s × %s', 'recompensa %s × %s'),
    'Pela lista: ×%s · servidor: ×%s (%s%% da lista, em %d abates)': (
        'By the list: ×%s · server: ×%s (%s%% of the list, over %d kills)',
        'Por la lista: ×%s · servidor: ×%s (%s%% de la lista, en %d muertes)'),
    'Servidor: ×%s. A lista de bônus não é conferida nesta sessão: a captura começou com o jogo já aberto, e o '
    'equipamento vestido e os efeitos de antes não aparecem.': (
        'Server: ×%s. The bonus list is not checked in this session: the capture started with the game already open, '
        'so the equipment worn and the effects from before do not show.',
        'Servidor: ×%s. La lista de bonos no se comprueba en esta sesión: la captura empezó con el juego ya abierto, '
        'y el equipo puesto y los efectos de antes no aparecen.'),
    'abates em que você bateu %s': ('kills you hit %s', 'muertes en las que pegaste %s'),
    'abates do grupo à vista %s': ('party kills on screen %s', 'muertes del grupo a la vista %s'),
    'do grupo fora da tela %s': ('from the party off screen %s', 'del grupo fuera de la pantalla %s'),
    'sem abate à vista %s': ('with no kill on screen %s', 'sin muerte a la vista %s'),
    'Origem da XP: %s': ('Where the XP came from: %s', 'Origen de la XP: %s'),
    '  dos abates em que você bateu: %s · de abates do grupo à vista: %s · sem abate à vista (o grupo fora da tela): '
    '%s · de missões entregues: %s': (
        '  from kills you hit: %s · from party kills on screen: %s · with no kill on screen (the party off screen): '
        '%s · from quests turned in: %s',
        '  de las muertes en las que pegaste: %s · de muertes del grupo a la vista: %s · sin muerte a la vista (el '
        'grupo fuera de la pantalla): %s · de misiones entregadas: %s'),
    '  pela lista de bônus do programa os mesmos %d abates dariam %s: real ÷ lista = %s': (
        '  by the program\'s bonus list the same %d kills would give %s: real ÷ list = %s',
        '  por la lista de bonos del programa las mismas %d muertes darían %s: real ÷ lista = %s'),
    '  (a captura começou com o jogo já aberto: a lista não conhece o equipamento vestido nem os efeitos de antes, '
    'então essa conferência só vale nas sessões que começam no login)': (
        '  (the capture started with the game already open: the list does not know the equipment worn nor the effects '
        'from before, so this check only holds in sessions that start at login)',
        '  (la captura empezó con el juego ya abierto: la lista no conoce el equipo puesto ni los efectos de antes, '
        'así que esta comprobación solo vale en las sesiones que empiezan en el login)'),
    '  evento do servidor: %s de XP e %s de drop%s': ('  server event: %s XP and %s drop%s',
                                                     '  evento del servidor: %s de XP y %s de drop%s'),
    'é o que a lista de bônus está usando': ('it is what the bonus list is using',
                                            'es lo que está usando la lista de bonos'),
    'evento do servidor: +%d%% → +%d%% (informado pelo servidor, na captura de rede)': (
        'server event: +%d%% → +%d%% (reported by the server, in the network capture)',
        'evento del servidor: +%d%% → +%d%% (informado por el servidor, en la captura de red)'),
    '(rede; fora da faixa, não usada)': ('(network; out of range, not used)', '(red; fuera de rango, no usada)'),
    '(rede)': ('(network)', '(red)'),
    'pela rede: nível %s, XP %s sem bônus (%d abates, variação %s; personagem no nível %s em %s)': (
        'by the network: level %s, XP %s without bonuses (%d kills, spread %s; character at level %s on %s)',
        'por la red: nivel %s, XP %s sin bonos (%d muertes, variación %s; personaje en el nivel %s el %s)'),
    'pela rede: o servidor pagou %s': ('by the network: the server paid %s', 'por la red: el servidor pagó %s'),
    'real ÷ lista por monstro: %s': ('real ÷ list per monster: %s', 'real ÷ lista por monstruo: %s'),
    'o Milagre dobrou': ('the Miracle doubled it', 'el Milagro la duplicó'),
    'o Milagre não dobrou esta': ('the Miracle did not double this one', 'el Milagro no duplicó esta'),
    'com Milagre na entrega: não dá para separar a recompensa do bônus': (
        'Miracle on at turn-in: the reward cannot be told apart from the bonus',
        'con Milagro en la entrega: no se puede separar la recompensa del bono'),
})

# a captura de rede: iniciar e parar no rodapé, a lista de personagens, as sessões antigas e o relatório de teste
CATALOG.update({
    'Iniciar a leitura do jogo pela rede': ('Start reading the game from the network',
                                            'Empezar a leer el juego por la red'),
    'Parar a leitura pela rede': ('Stop reading from the network', 'Parar la lectura por la red'),
    'Rede: clique para escolher o personagem': ('Network: click to choose the character',
                                                'Red: haz clic para elegir el personaje'),
    'Fechar: seguir o mais ativo': ('Close: follow the most active one', 'Cerrar: seguir al más activo'),
    'Rede: qual personagem acompanhar?': ('Network: which character to follow?', 'Red: ¿qué personaje seguir?'),
    'Lendo o jogo pela rede.': ('Reading the game from the network.', 'Leyendo el juego por la red.'),
    'Clique em ▶ para ler o jogo pela rede': ('Click ▶ to read the game from the network',
                                              'Haz clic en ▶ para leer el juego por la red'),
    'ou comece a gravar um replay no jogo.': ('or start recording a replay in the game.',
                                              'o empieza a grabar un replay en el juego.'),
    'Compactar depois de 2 dias; apagar depois de 30 dias ou acima de 2 GB': (
        'Compress after 2 days; delete after 30 days or above 2 GB',
        'Comprimir después de 2 días; borrar después de 30 días o por encima de 2 GB'),
    'Só compactar depois de 2 dias (nunca apagar)': ('Only compress after 2 days (never delete)',
                                                     'Solo comprimir después de 2 días (nunca borrar)'),
    'Não mexer': ('Leave them alone', 'No tocar'),
    '(sem nome ainda)': ('(no name yet)', '(sin nombre todavía)'),
    'O mais ativo (automático)': ('The most active one (automatic)', 'El más activo (automático)'),
    'Sessão parcial: a captura começou com o jogo já aberto.': (
        'Partial session: the capture started with the game already open.',
        'Sesión parcial: la captura empezó con el juego ya abierto.'),
    'Para a XP ser conferida, entre de novo com o personagem.': (
        'For the XP to be checked, enter again with the character.',
        'Para que la XP se compruebe, entra de nuevo con el personaje.'),
    'Rede · %s (sessão parcial) · clique para trocar': ('Network · %s (partial session) · click to switch',
                                                        'Red · %s (sesión parcial) · clic para cambiar'),
    'Rede · %s · clique para trocar de personagem': ('Network · %s · click to switch character',
                                                     'Red · %s · clic para cambiar de personaje'),
    'Personagem': ('Character', 'Personaje'),
    'Relatório de teste (XP) desta sessão agora': ('Test report (XP) of this session now',
                                                   'Informe de prueba (XP) de esta sesión ahora'),
    'Abrir a pasta dos relatórios de teste': ('Open the test reports folder',
                                              'Abrir la carpeta de los informes de prueba'),
    'Abrir sessão compactada (.zip)…': ('Open compressed session (.zip)…', 'Abrir sesión comprimida (.zip)…'),
    'Sessões antigas': ('Old sessions', 'Sesiones antiguas'),
    'Relatório de teste': ('Test report', 'Informe de prueba'),
    'Abra uma sessão da captura de rede primeiro.': ('Open a network capture session first.',
                                                     'Abre primero una sesión de la captura de red.'),
    'Sessão compactada': ('Compressed session', 'Sesión comprimida'),
    'Não consegui abrir esse arquivo.': ('I could not open that file.', 'No pude abrir ese archivo.'),
})
# 2.2.0-rede3 (edição de rede): seguir o jogo escolhido, parar e ligar de novo
CATALOG.update({
    'Rede: parando a captura…': ('Network: stopping the capture…', 'Red: deteniendo la captura…'),
    'Rede · %s · na tela de personagens': ('Network · %s · at the character screen',
                                          'Red · %s · en la pantalla de personajes'),
    'a captura parou sozinha: ligue de novo no botão': ('the capture stopped by itself: turn it on again with the button',
                                                        'la captura se detuvo sola: enciéndela de nuevo con el botón'),
})

# conjuração interrompida na Linha do tempo (2026-12-05)
CATALOG.update({
    'conjuração de %s interrompida': ('casting of %s interrupted', 'conjuración de %s interrumpida'),
    'conjuração de %s cancelada': ('casting of %s cancelled', 'conjuración de %s cancelada'),
    'por %s de %s (%s)': ('by %s from %s (%s)', 'por %s de %s (%s)'),
    'golpe %s antes': ('hit %s earlier', 'golpe %s antes'),
    'sem ataque à vista': ('no attack in sight', 'sin ataque a la vista'),
    'aos %s de %s': ('at %s of %s', 'a los %s de %s'),
})

# nome e grupo das sessões do Histórico (2026-12-05)
CATALOG.update({
    'Grupo (do histórico)': ('Group', 'Grupo'),
    'Nome': ('Name', 'Nombre'),
    '1 sessão': ('1 session', '1 sesión'),
    '%d sessões': ('%d sessions', '%d sesiones'),
    'grupo %s': ('group %s', 'grupo %s'),
    'Mostrar: %s': ('Show: %s', 'Mostrar: %s'),
    'todos': ('all', 'todos'),
    'sem grupo': ('no group', 'sin grupo'),
    'Sem grupo': ('No group', 'Sin grupo'),
    'Renomear sessão': ('Rename session', 'Renombrar sesión'),
    'Renomear %d sessões': ('Rename %d sessions', 'Renombrar %d sesiones'),
    'Nome (em branco tira o nome):': ('Name (leave blank to remove it):', 'Nombre (en blanco lo quita):'),
    'Novo grupo…': ('New group…', 'Nuevo grupo…'),
    'Novo grupo': ('New group', 'Nuevo grupo'),
    'Nome do grupo:': ('Group name:', 'Nombre del grupo:'),
    'Tirar do grupo': ('Remove from group', 'Quitar del grupo'),
    'Renomear…': ('Rename…', 'Renombrar…'),
    'Por grupo': ('By group', 'Por grupo'),
    '%s por minuto em produção': ('%s per minute while producing', '%s por minuto en producción'),
    'lucro por hora %s': ('profit per hour %s', 'ganancia por hora %s'),
    'XP por hora %s': ('XP per hour %s', 'XP por hora %s'),
    '%s abates por minuto': ('%s kills per minute', '%s muertes por minuto'),
    '1 caça': ('1 hunt', '1 cacería'),
    '%d caças': ('%d hunts', '%d cacerías'),
    'achou %d': ('found %d', 'encontró %d'),
    'até achar %s': ('%s to find', '%s hasta encontrar'),
})

# a faixa do jogador na aba Dano do widget (2026-12-05)
CATALOG.update({
    'Ver na análise': ('See in the analysis', 'Ver en el análisis'),
})

# a taxa de drop na aba Drops (2026-12-05)
CATALOG.update({
    'Ainda sem informações': ('No information yet', 'Aún sin información'),
    'Faltam %s abates neste mapa (%s de %s)': ('%s more kills needed on this map (%s of %s)',
                                               'Faltan %s bajas en este mapa (%s de %s)'),
    'Este item não caiu de um monstro à vista.': ("This item didn't drop from a monster in sight.",
                                                  'Este objeto no cayó de un monstruo a la vista.'),
    'Taxa de drop %s · %s em %s abates': ('Drop rate %s · %s in %s kills', 'Tasa de drop %s · %s en %s bajas'),
    'Histórico: nenhuma outra sessão neste mapa': ('History: no other session on this map',
                                                   'Historial: ninguna otra sesión en este mapa'),
    'Histórico %s · %s': ('History %s · %s', 'Historial %s · %s'),
    'Monstro que mais dropou: %s': ('Top dropper: %s', 'Monstruo que más soltó: %s'),
    'Clique num item: a taxa de drop, o histórico do mapa e o monstro que mais dropou.': (
        'Click an item: its drop rate, the history on this map and the top dropper.',
        'Haz clic en un objeto: la tasa de drop, el historial del mapa y el monstruo que más soltó.'),
    'Por item — taxa de drop: faltam %s abates no mapa': ('By item — drop rate: %s more kills needed on the map',
                                                          'Por objeto — tasa de drop: faltan %s bajas en el mapa'),
})

# as informações da produção no resumo da sessão (2026-12-06)
CATALOG.update({
    'Tempo criando, comprando e parado': ('Time crafting, buying and stopped', 'Tiempo creando, comprando y parado'),
    'Itens criados: %s (%s por minuto)': ('Items crafted: %s (%s per minute)', 'Ítems creados: %s (%s por minuto)'),
    'Lucro estimado: %s': ('Estimated profit: %s', 'Ganancia estimada: %s'),
    'Falhas de criação: %s (%s das tentativas)': ('Crafting failures: %s (%s of the attempts)',
                                                  'Fallos de creación: %s (%s de los intentos)'),
    'Falhas de criação: nenhuma': ('Crafting failures: none', 'Fallos de creación: ninguno'),
})
# o modo Mascote (2026-12-06)
CATALOG.update({
    'Mascote (fome, lealdade e cronômetros)': ('Pet (hunger, loyalty and timers)',
                                               'Mascota (hambre, lealtad y cronómetros)'),
    'Mascote': ('Pet', 'Mascota'),
    'Sair do Mascote': ('Leave Pet mode', 'Salir de Mascota'),
    'Sair do modo Mascote': ('Leave Pet mode', 'Salir del modo Mascota'),
    'Diário': ('Log', 'Diario'),
    'Fome': ('Hunger', 'Hambre'),
    'Lealdade': ('Loyalty', 'Lealtad'),
    'Lealdade 1000': ('Loyalty 1000', 'Lealtad 1000'),
    'Lealdade no máximo': ('Loyalty at the maximum', 'Lealtad al máximo'),
    'Cheio: não alimente': ('Stuffed: do not feed', 'Lleno: no lo alimentes'),
    'Satisfeito: espere': ('Satisfied: wait', 'Satisfecho: espera'),
    'Faminto: alimente já': ('Very hungry: feed now', 'Muy hambriento: aliméntalo ya'),
    'Com fome: alimente': ('Hungry: feed it', 'Hambriento: aliméntalo'),
    'Pode alimentar': ('You can feed it', 'Puedes alimentarlo'),
    'Pode alimentar: +%d': ('You can feed it: +%d', 'Puedes alimentarlo: +%d'),
    'sem sinal: no ovo?': ('no signal: in the egg?', 'sin señal: ¿en el huevo?'),
    'no fim da gravação': ('at the end of the recording', 'al final de la grabación'),
    'come %s': ('eats %s', 'come %s'),
    '%s h': ('%s h', '%s h'),
    '≈ %s de jogo': ('≈ %s of play', '≈ %s de juego'),
    '%s: faltam %d': ('%s: %d to go', '%s: faltan %d'),
    '…só com a automática': ('…with automatic feeding only', '…solo con la automática'),
    'abra a ficha do mascote': ("open the pet's window", 'abre la ficha de la mascota'),
    'Alimentar com ganho em': ('Feeding gives loyalty in', 'Alimentar con ganancia en'),
    'Alimentar com ganho': ('Feeding gives loyalty', 'Alimentar con ganancia'),
    'Automática (fome 25) em': ('Automatic feeding (hunger 25) in', 'Automática (hambre 25) en'),
    'Com fome (25) em': ('Hungry (25) in', 'Con hambre (25) en'),
    'Fome zerada em': ('Hunger at zero in', 'Hambre en cero en'),
    'Próximo ponto de fome': ('Next hunger point', 'Próximo punto de hambre'),
    'Nenhum mascote fora do ovo nesta gravação': ('No pet out of the egg in this recording',
                                                  'Ninguna mascota fuera del huevo en esta grabación'),
    'O mascote aparece aqui quando estiver fora do ovo: ao entrar no jogo, ao trocar de mapa ou ao abrir a ficha dele.': (
        'The pet shows up here when it is out of the egg: when you enter the game, change maps or open its window.',
        'La mascota aparece aquí cuando está fuera del huevo: al entrar al juego, al cambiar de mapa o al abrir su '
        'ficha.'),
    'Mascotes guardados (da última vez que foram vistos)': ('Saved pets (as last seen)',
                                                            'Mascotas guardadas (como se vieron por última vez)'),
    'Outros mascotes guardados': ('Other saved pets', 'Otras mascotas guardadas'),
    '%s: lealdade %s (%s) · fome %s · visto em %s': ('%s: loyalty %s (%s) · hunger %s · seen on %s',
                                                     '%s: lealtad %s (%s) · hambre %s · visto el %s'),
    'Hoje: +%d de lealdade': ('Today: +%d loyalty', 'Hoy: +%d de lealtad'),
    'Lealdade hoje': ('Loyalty today', 'Lealtad hoy'),
    'Nada aconteceu com ele nesta gravação ainda.': ('Nothing happened to it in this recording yet.',
                                                     'Todavía no le pasó nada en esta grabación.'),
    'Alimentado': ('Fed', 'Alimentado'),
    'Alimentado com fome %d': ('Fed at hunger %d', 'Alimentado con hambre %d'),
    'Alimentação automática (fome %d)': ('Automatic feeding (hunger %d)', 'Alimentación automática (hambre %d)'),
    'A alimentação falhou (sem comida?)': ('Feeding failed (no food?)', 'La alimentación falló (¿sin comida?)'),
    'sem ganho': ('no gain', 'sin ganancia'),
    'lealdade no máximo': ('loyalty at the maximum', 'lealtad al máximo'),
    '+%d de lealdade (%d)': ('+%d loyalty (%d)', '+%d de lealtad (%d)'),
    '%d de lealdade (%d)': ('%d loyalty (%d)', '%d de lealtad (%d)'),
    'Você morreu: %d de lealdade (%d)': ('You died: %d loyalty (%d)', 'Moriste: %d de lealtad (%d)'),
    'A lealdade mudou fora da gravação: %d → %d': ('Loyalty changed outside the recording: %d → %d',
                                                   'La lealtad cambió fuera de la grabación: %d → %d'),
    'Lealdade %+d (%d)': ('Loyalty %+d (%d)', 'Lealtad %+d (%d)'),
    'A lealdade agora é %s': ('Loyalty is now %s', 'La lealtad ahora es %s'),
    'Lendo as tabelas do jogo…': ("Reading the game's tables…", 'Leyendo las tablas del juego…'),
    'O jogo não descreve bônus para este mascote.': ('The game describes no bonus for this pet.',
                                                    'El juego no describe bonos para esta mascota.'),
    'Os bônus valem com o mascote fora do ovo': ('The bonuses apply while the pet is out of the egg',
                                                 'Los bonos valen con la mascota fuera del huevo'),
    'Comida: %s': ('Food: %s', 'Comida: %s'),
    'Alimentação automática: esta espécie tem': ('Automatic feeding: this species has it',
                                                 'Alimentación automática: esta especie la tiene'),
    'Alimentação automática: esta espécie não tem': ('Automatic feeding: this species does not have it',
                                                     'Alimentación automática: esta especie no la tiene'),
    'Evolui para %s: %s': ('Evolves into %s: %s', 'Evoluciona a %s: %s'),
    'Evoluiu de %s': ('Evolved from %s', 'Evolucionó de %s'),
    'Sons do mascote': ('Pet sounds', 'Sonidos de la mascota'),
    'Já dá para alimentar (a fome chegou a 75)': ('Feeding gives loyalty again (hunger reached 75)',
                                                  'Ya se puede alimentar (el hambre llegó a 75)'),
    'Com fome (abaixo de 25: a alimentação automática não veio)': (
        'Hungry (below 25: the automatic feeding did not come)',
        'Con hambre (debajo de 25: la alimentación automática no llegó)'),
    'A alimentação falhou (sem comida)': ('Feeding failed (no food)', 'La alimentación falló (sin comida)'),
    'Foi alimentado': ('It was fed', 'Fue alimentada'),
    'A lealdade mudou de faixa': ('Loyalty changed tier', 'La lealtad cambió de nivel'),
    'Perdeu lealdade': ('It lost loyalty', 'Perdió lealtad'),
})
# o modo Mascote: os blocos do painel Agora e a pouca comida (2026-12-06)
CATALOG.update({
    'Pouca comida na bolsa (menos de 20)': ('Low food in the bag (fewer than 20)',
                                            'Poca comida en el inventario (menos de 20)'),
    'Pouca comida para o mascote: restam %d (%s)': ('Low pet food: %d left (%s)',
                                                    'Poca comida para la mascota: quedan %d (%s)'),
    'Sem comida para o mascote (%s)': ('No food for the pet (%s)', 'Sin comida para la mascota (%s)'),
    'comida': ('food', 'comida'),
    'Alimentar rende lealdade em': ('Feeding gives loyalty in', 'Alimentar da lealtad en'),
    'Alimentar rende lealdade': ('Feeding gives loyalty', 'Alimentar da lealtad'),
    'Alimentação automática em': ('Automatic feeding in', 'Alimentación automática en'),
    'Fica com fome (25) em': ('Gets hungry (25) in', 'Tendrá hambre (25) en'),
    'Próximo ponto de fome em': ('Next hunger point in', 'Próximo punto de hambre en'),
    'Comida na bolsa': ('Food in the bag', 'Comida en el inventario'),
    'Aparece ao abrir as informações dele no jogo': ('Shows when you open its information in the game',
                                                     'Aparece al abrir su información en el juego'),
    'Para %s (%d)': ('To %s (%d)', 'Para %s (%d)'),
    'Para o máximo (1000)': ('To the maximum (1000)', 'Para el máximo (1000)'),
    'faltam %d': ('%d to go', 'faltan %d'),
    'Alimentando na fome 75': ('Feeding at hunger 75', 'Alimentando con hambre 75'),
    'Só com a automática': ('Automatic feeding only', 'Solo con la automática'),
    'Hoje': ('Today', 'Hoy'),
    'Bônus agora': ('Bonus now', 'Bono ahora'),
    '%s (guardada)': ('%s (saved)', '%s (guardada)'),
    'Abra as informações do mascote no jogo para ele aparecer aqui': (
        "Open the pet's information in the game for it to show here",
        'Abre la información de la mascota en el juego para que aparezca aquí'),
})
# o modo Mascote: os mascotes de todos os jogos abertos, o painel Todos (2026-12-07)
CATALOG.update({
    'Todos': ('All', 'Todos'),
    'Rende lealdade em %s': ('Gives loyalty in %s', 'Da lealtad en %s'),
    'nenhum mascote fora do ovo': ('no pet out of the egg', 'ninguna mascota fuera del huevo'),
    'Clique num mascote para ver os detalhes dele': ('Click a pet to see its details',
                                                     'Haz clic en una mascota para ver sus detalles'),
    'Automática em': ('Automatic in', 'Automática en'),
    'Com fome em': ('Hungry in', 'Con hambre en'),
    'Comida': ('Food', 'Comida'),
    'Pouca comida para o mascote de %s: restam %d (%s)': ("Low on food for %s's pet: %d left (%s)",
                                                          'Poca comida para la mascota de %s: quedan %d (%s)'),
    'Sem comida para o mascote de %s (%s)': ("No food for %s's pet (%s)", 'Sin comida para la mascota de %s (%s)'),
})

# a taxa de drop por mapa (2026-12-07)
CATALOG.update({
    '(diferença dentro da sorte)': ('(difference within luck)', '(diferencia dentro de la suerte)'),
    'Mais dropou (%s · %s em %s): %s': ('Top dropper (%s · %s in %s): %s', 'Más soltó (%s · %s en %s): %s'),
    'Por monstro: %s': ('By monster: %s', 'Por monstruo: %s'),
    '%s em %s': ('%s in %s', '%s en %s'),
})

# o Desfazer do Zerar (2026-12-07)
CATALOG.update({
    'Desfazer': ('Undo', 'Deshacer'),
    'Desfazer o Zerar: os números de antes voltam': ('Undo the reset: the earlier numbers come back',
                                                     'Deshacer el reinicio: los números de antes vuelven'),
})

# comparar dois grupos no Histórico e abrir a gravação de uma sessão (2026-12-07)
CATALOG.update({
    'Comparar grupos': ('Compare groups', 'Comparar grupos'),
    'Abrir gravação': ('Open recording', 'Abrir grabación'),
    'A gravação desta sessão (%s) não está mais nas pastas: só o resumo ficou guardado.':
        ('The recording of this session (%s) is no longer in the folders: only the summary was kept.',
         'La grabación de esta sesión (%s) ya no está en las carpetas: solo quedó guardado el resumen.'),
    'Este resumo não guardou o nome da gravação.': ('This summary did not keep the recording name.',
                                                    'Este resumen no guardó el nombre de la grabación.'),
    'Para comparar, dê um grupo às sessões: escolha as sessões na lista (Ctrl ou Shift para várias) e use o botão %s. '
    'Com dois grupos, este botão mostra os dois lado a lado.':
        ('To compare, put the sessions in groups: pick the sessions in the list (Ctrl or Shift for several) and use '
         'the %s button. With two groups, this button shows both side by side.',
         'Para comparar, pon las sesiones en grupos: elige las sesiones en la lista (Ctrl o Shift para varias) y usa '
         'el botón %s. Con dos grupos, este botón muestra los dos lado a lado.'),
    'Comparar': ('Compare', 'Comparar'),
    'com': ('with', 'con'),
    'Trocar': ('Swap', 'Cambiar'),
    'Copiar': ('Copy', 'Copiar'),
    'Copiado ✓': ('Copied ✓', 'Copiado ✓'),
    'Fechar comparação': ('Close comparison', 'Cerrar comparación'),
    'A lista mostra só as sessões dos dois grupos.': ('The list shows only the sessions of the two groups.',
                                                      'La lista muestra solo las sesiones de los dos grupos.'),
    'Comparar %s com': ('Compare %s with', 'Comparar %s con'),
    'Um dos grupos não tem mais sessões: escolha outro na barra da comparação.':
        ('One of the groups has no sessions left: pick another in the comparison bar.',
         'Uno de los grupos ya no tiene sesiones: elige otro en la barra de la comparación.'),
    'Cada gravação de farm (10 abates ou mais com XP) é salva aqui sozinha quando acaba, e também quando você abre um '
    'replay de farm. Clique numa para ver o resumo; com Ctrl ou Shift, escolha várias para ver a soma; clique duplo '
    'abre a gravação.':
        ('Every farming recording (10 or more kills with XP) is saved here by itself when it ends, and also when you '
         'open a farming replay. Click one to see the summary; with Ctrl or Shift, pick several to see the total; '
         'double-click opens the recording.',
         'Cada grabación de farmeo (10 bajas o más con XP) se guarda aquí sola cuando termina, y también cuando abres '
         'un replay de farmeo. Haz clic en una para ver el resumen; con Ctrl o Shift, elige varias para ver la suma; '
         'doble clic abre la grabación.'),
    'A e B são os dois grupos. Verde: o melhor dos dois, quando a diferença passa da sorte. ≈: a diferença cabe na '
    'sorte.':
        ('A and B are the two groups. Green: the better of the two, when the difference is beyond luck. ≈: the '
         'difference is within luck.',
         'A y B son los dos grupos. Verde: el mejor de los dos, cuando la diferencia supera la suerte. ≈: la '
         'diferencia cabe en la suerte.'),
    'Com uma sessão só num grupo, a XP e os abates são comparados só pela sorte dos abates; com duas ou mais sessões '
    'em cada grupo entra a variação entre as sessões.':
        ('With a single session in a group, XP and kills are compared only by the luck of the kills; with two or '
         'more sessions in each group the variation between sessions comes in.',
         'Con una sola sesión en un grupo, la XP y las bajas se comparan solo por la suerte de las bajas; con dos o '
         'más sesiones en cada grupo entra la variación entre las sesiones.'),
    'Com uma sessão só num grupo não dá para separar a diferença da variação entre as sessões: os números aparecem '
    'sem o verde.':
        ('With a single session in a group the difference cannot be told apart from the variation between sessions: '
         'the numbers show without the green.',
         'Con una sola sesión en un grupo no se puede separar la diferencia de la variación entre las sesiones: los '
         'números aparecen sin el verde.'),
    'XP por hora (% do nível)': ('XP per hour (% of the level)', 'XP por hora (% del nivel)'),
    'Itens pegos por hora': ('Items picked up per hour', 'Objetos recogidos por hora'),
    'Mortes por hora': ('Deaths per hour', 'Muertes por hora'),
    'Taxa de drop em %s: ainda sem informações (A com %s abates e B com %s; a comparação começa com %s em cada '
    'grupo).':
        ('Drop rate in %s: no information yet (A with %s kills and B with %s; the comparison starts at %s in each '
         'group).',
         'Tasa de drop en %s: aún sin información (A con %s bajas y B con %s; la comparación empieza con %s en cada '
         'grupo).'),
    'Taxa de drop em %s': ('Drop rate in %s', 'Tasa de drop en %s'),
    'Itens caídos ÷ abates no mapa, com a mesma proporção de monstros nos dois grupos.':
        ('Items dropped ÷ kills in the map, with the same monster mix in both groups.',
         'Objetos caídos ÷ bajas en el mapa, con la misma proporción de monstruos en los dos grupos.'),
    'Taxa de drop: A com os dados de %d de %d sessões e B com %d de %d (das outras a gravação não está mais na '
    'pasta).':
        ('Drop rate: A with the data of %d of %d sessions and B with %d of %d (for the others the recording is no '
         'longer in the folder).',
         'Tasa de drop: A con los datos de %d de %d sesiones y B con %d de %d (de las otras la grabación ya no está '
         'en la carpeta).'),
    'Taxa de drop: nenhuma destas sessões tem os dados de drop guardados (a gravação não está mais na pasta).':
        ('Drop rate: none of these sessions has the drop data saved (the recording is no longer in the folder).',
         'Tasa de drop: ninguna de estas sesiones tiene los datos de drop guardados (la grabación ya no está en la '
         'carpeta).'),
    'Abates, por hora e a parte de cada monstro nos abates do grupo.':
        ("Kills, per hour and each monster's share of the group's kills.",
         'Bajas, por hora y la parte de cada monstruo en las bajas del grupo.'),
    'XP por hora de cada sessão': ('XP per hour of each session', 'XP por hora de cada sesión'),
    'Comparação de farm': ('Farming comparison', 'Comparación de farmeo'),
    'Comparação de caças': ('Hunt comparison', 'Comparación de cazas'),
    'Comparação de produção': ('Production comparison', 'Comparación de producción'),
    'Achou o MVP': ('Found the MVP', 'Encontró el MVP'),
    'Tempo de caça por MVP achado': ('Hunting time per MVP found', 'Tiempo de caza por MVP encontrado'),
    'Teleportes por caça': ('Teleports per hunt', 'Teletransportes por caza'),
    'Espelhos Convexos por caça': ('Convex Mirrors per hunt', 'Espejos Convexos por caza'),
    'Vezes na tela por caça': ('Times on screen per hunt', 'Veces en pantalla por caza'),
    'média %s': ('average %s', 'media %s'),
    'de %s a %s': ('from %s to %s', 'de %s a %s'),
})

# as sessões gravadas pela captura no menu (2026-12-07)
CATALOG.update({
    'Sessões gravadas': ('Recorded sessions', 'Sesiones grabadas'),
    'Sessões gravadas pela rede': ('Sessions recorded from the network', 'Sesiones grabadas por la red'),
    'aberta agora': ('open now', 'abierta ahora'),
    'compactada': ('compressed', 'comprimida'),
    'Nenhuma sessão gravada ainda.': ('No recorded session yet.', 'Ninguna sesión grabada aún.'),
})

CATALOG.update({
    'nível %s': ('level %s', 'nivel %s'),
})

CATALOG.update({
    '%d caças · achou %d': ('%d hunts · found %d', '%d cazas · encontró %d'),
})

CATALOG.update({
    "O replay mostra a entrega e o progresso das caças, mas não quanto cada missão rende. A recompensa vem do que "
    "o programa aprendeu quando uma missão fechou um nível, ou de uma tabela (o próprio jogo e o rAthena), e entra "
    "no nível atual e no tempo até o próximo, com o bônus de missão (evento do servidor, VIP, Cetro, Kafra e manual, "
    "somados). Missão de recompensa desconhecida fica fora da conta até ser aprendida.": (
        "The replay shows the turn-in and the hunt progress, but not how much each quest gives. The reward comes "
        "from what the program learned when a quest completed a level, or from a table (the game itself and "
        "rAthena), and it counts toward the current level and the time to the next one, with the quest bonus "
        "(server event, VIP, Scepter, Kafra and manual, added together). A quest with an unknown reward stays out "
        "until it is learned.",
        "El replay muestra la entrega y el progreso de las cazas, pero no cuánto rinde cada misión. La recompensa "
        "viene de lo que el programa aprendió cuando una misión completó un nivel, o de una tabla (el propio juego "
        "y rAthena), y entra en el nivel actual y en el tiempo hasta el próximo, con el bono de misión (evento del "
        "servidor, VIP, Cetro, Kafra y manual, sumados). Una misión de recompensa desconocida queda fuera hasta ser "
        "aprendida."),
    "recompensa %s × %s (evento, VIP, Cetro, Kafra e manual)": (
        "reward %s × %s (event, VIP, Scepter, Kafra and manual)",
        "recompensa %s × %s (evento, VIP, Cetro, Kafra y manual)"),
    "No exemplo: evento do servidor +100%, VIP +20%, Cetro +30%, Banquete de Njord +60%, itens +15%, manual "
    "+50%, Kafra Buff +50%, Milagre e um monstro do Monster Spotlight com +20%. Essa ordem foi medida com a XP "
    "exata do jogo (os fatores 3,375, 4,875, 6,75, 9,75 e 11,75 bateram). As missões têm outra conta: 1 + "
    "evento do servidor + VIP + Cetro + Kafra Buff + manual, tudo somado; Banquete de Njord, itens e Milagre "
    "não entram.": (
        "In the example: server event +100%, VIP +20%, Scepter +30%, Njord's Feast +60%, items +15%, manual +50%, "
        "Kafra Buff +50%, Miracle and a Monster Spotlight monster at +20%. This order was measured with the game's "
        "exact XP (the factors 3.375, 4.875, 6.75, 9.75 and 11.75 matched). Quests use another calculation: 1 + "
        "server event + VIP + Scepter + Kafra Buff + manual, all added together; Njord's Feast, items and Miracle "
        "do not count.",
        "En el ejemplo: evento del servidor +100%, VIP +20%, Cetro +30%, Banquete de Njord +60%, ítems +15%, manual "
        "+50%, Kafra Buff +50%, Milagro y un monstruo del Monster Spotlight con +20%. Este orden se midió con la XP "
        "exacta del juego (los factores 3,375, 4,875, 6,75, 9,75 y 11,75 coincidieron). Las misiones tienen otra "
        "cuenta: 1 + evento del servidor + VIP + Cetro + Kafra Buff + manual, todo sumado; Banquete de Njord, ítems "
        "y Milagro no entran."),
})

# 2.2.0: a captura de rede entra na versão oficial (o Sobre diz o que o programa lê; o widget vazio de quem nunca
# ligou a captura fala primeiro do replay)
CATALOG.update({
    "Só lê: o arquivo de replay que o jogo grava e, se você ligar a captura de rede, o que o servidor manda para o "
    "jogo. Não lê a memória do jogo, não envia nem altera nada na rede e não manda nada para a internet.": (
        "Read-only: the replay file the game records and, if you turn on the network capture, what the server sends "
        "to the game. It does not read the game's memory, does not send or change anything on the network and sends "
        "nothing to the internet.",
        "Solo lee: el archivo de replay que el juego graba y, si activas la captura de red, lo que el servidor envía "
        "al juego. No lee la memoria del juego, no envía ni altera nada en la red y no manda nada a internet."),
})

# 2.2.0: o Npcap passa a ser exigido pela captura de rede (o modo sem ele saiu); a janela que leva à página dele
CATALOG.update({
    "A captura de rede precisa do Npcap": ("The network capture needs Npcap", "La captura de red necesita Npcap"),
    "O Npcap está restrito a administradores": ("Npcap is restricted to administrators",
                                                "Npcap está restringido a administradores"),
    "Ele foi instalado com a opção “Restrict Npcap driver's access to Administrators only” marcada. Por isso o "
    "Windows pede permissão de administrador toda vez que a captura liga.\n\nPara ela ligar sem perguntar nada, "
    "instale o Npcap de novo sem marcar essa opção.": (
        "It was installed with the option “Restrict Npcap driver's access to Administrators only” checked. That is "
        "why Windows asks for administrator permission every time the capture turns on.\n\nFor it to turn on without "
        "asking anything, install Npcap again without checking that option.",
        "Se instaló con la opción “Restrict Npcap driver's access to Administrators only” marcada. Por eso Windows "
        "pide permiso de administrador cada vez que la captura se activa.\n\nPara que se active sin preguntar nada, "
        "instala Npcap de nuevo sin marcar esa opción."),
    "Npcap instalado": ("Npcap installed", "Npcap instalado"),
    "Pronto: a captura de rede já pode ser ligada.": ("Done: the network capture can be turned on now.",
                                                      "Listo: ya se puede activar la captura de red."),
    "Abrir npcap.com": ("Open npcap.com", "Abrir npcap.com"),
    "Ligar a captura": ("Turn on the capture", "Activar la captura"),
    "Esperando a instalação…": ("Waiting for the installation…", "Esperando la instalación…"),
    "Não consegui abrir o navegador. O endereço é npcap.com": ("Could not open the browser. The address is npcap.com",
                                                               "No pude abrir el navegador. La dirección es npcap.com"),
    "falta o Npcap (clique em ▶)": ("Npcap is missing (click ▶)", "falta Npcap (haz clic en ▶)"),
    "Instalar o Npcap…": ("Install Npcap…", "Instalar Npcap…"),
    "Tirar o pedido de administrador…": ("Remove the administrator prompt…", "Quitar el pedido de administrador…"),
    "Ligada · %d jogo(s) · %d sessão(ões)": ("On · %d game(s) · %d session(s)", "Activa · %d juego(s) · %d sesión(es)"),
})

# 2.2.0: a janela do Npcap diz como instalar e que o replay funciona sem instalar nada (o usuário, 2026-12-07)
CATALOG.update({
    "O Npcap é um driver gratuito que deixa o programa ler a rede. Não precisa do Wireshark.\n\nComo instalar: em "
    "npcap.com, baixe o instalador do Npcap (o primeiro da lista) e avance com as opções que já vêm marcadas. Esta "
    "janela avisa quando ele estiver instalado.\n\nSem instalar nada, o Replay Master continua funcionando com os "
    "replays do jogo. A rede só acrescenta conveniência (não precisa gravar replay) e uma medição de XP mais "
    "precisa.": (
        "Npcap is a free driver that lets the program read the network. You do not need Wireshark.\n\nHow to "
        "install: at npcap.com, download the Npcap installer (the first one on the list) and click through with the "
        "options that are already checked. This window tells you when it is installed.\n\nWith nothing installed, "
        "Replay Master keeps working with the game's replays. The network only adds convenience (no need to record "
        "a replay) and a more precise XP measurement.",
        "Npcap es un driver gratuito que permite al programa leer la red. No hace falta Wireshark.\n\nCómo "
        "instalarlo: en npcap.com, descarga el instalador de Npcap (el primero de la lista) y avanza con las "
        "opciones que ya vienen marcadas. Esta ventana avisa cuando esté instalado.\n\nSin instalar nada, Replay "
        "Master sigue funcionando con los replays del juego. La red solo añade comodidad (no hace falta grabar un "
        "replay) y una medición de XP más precisa."),
})
CATALOG.update({
    'nada quebrou à vista': ('nothing visibly broke', 'nada se rompió a la vista'),
})
CATALOG.update({
    'A–Z': ('A–Z', 'A–Z'),
    'Mais recentes': ('Newest first', 'Más recientes'),
    'De costas': ('From behind', 'De espaldas'),
    'novo': ('new', 'nuevo'),
    '%d novos em %s': ('%d new on %s', '%d nuevos el %s'),
    'Pegada: %s': ('Footprint: %s', 'Huella: %s'),
    'pegadas: escolha a pose Andando': ('footprints: pick the Walking pose', 'huellas: elige la pose Caminando'),
    'Salvar GIF…': ('Save GIF…', 'Guardar GIF…'),
    'Salvar GIF': ('Save GIF', 'Guardar GIF'),
    'Salvando GIF… %d%%': ('Saving GIF… %d%%', 'Guardando GIF… %d%%'),
    'GIF salvo: %s': ('GIF saved: %s', 'GIF guardado: %s'),
    'Não deu para salvar o GIF (%s).': ('Could not save the GIF (%s).', 'No se pudo guardar el GIF (%s).'),
})

# 2.3.0: consumíveis nos efeitos acompanhados
CATALOG.update({
    'Enquanto um efeito da lista está ativo, o widget mostra o tempo que falta, só durante a gravação. O consumível sem efeito com duração mostra quantos há na bolsa.': (
        'While an effect on the list is active, the widget shows the time left, only while recording. A consumable '
        'with no timed effect shows how many are in your bag.',
        'Mientras un efecto de la lista está activo, el widget muestra el tiempo que falta, solo durante la '
        'grabación. El consumible sin efecto con duración muestra cuántos hay en la bolsa.'),
})
CATALOG.update({
    'tirou equipamento sombrio (%s) por %s': ('removed shadow gear (%s) for %s', 'quitó equipo sombrío (%s) por %s'),
    'tirou todo o equipamento sombrio por %s': ('removed all shadow gear for %s',
                                                'quitó todo el equipo sombrío por %s'),
    'Colar': ('Pendant', 'Colgante'),
    'Brinco': ('Earring', 'Pendiente'),
})

# 2.4.0: o consumível sem efeito que dura mostra a quantidade na bolsa; o Frasco de Terrário, o tempo da invocação
CATALOG.update({
    'com %d ou menos': ('at %d or fewer', 'con %d o menos'),
    'quantidade': ('quantity', 'cantidad'),
    'da invocação': ('of the summon', 'de la invocación'),
    '%s na bolsa': ('%s in the bag', '%s en la bolsa'),
    'Com quantos na bolsa': ('At how many in the bag', 'Con cuántos en la bolsa'),
    'A quantidade na bolsa': ('The quantity in the bag', 'La cantidad en la bolsa'),
    'O tempo de cada invocação': ('The time of each summon', 'El tiempo de cada invocación'),
    'Com quantos %s na bolsa o som toca?': ('At how many %s in the bag should the sound play?',
                                            '¿Con cuántos %s en la bolsa suena el sonido?'),
    'Quantidade': ('Quantity', 'Cantidad'),
    'Com quantos:': ('At how many:', 'Con cuántos:'),
})


# 2.4.0: as caças das missões (os objetivos inteiros, as prontas para entregar)
CATALOG.update({
    "entregar": ("turn in", "entregar"),
    "Missões para entregar": ("Quests to turn in", "Misiones para entregar"),
    "para entregar": ("to turn in", "para entregar"),
})


# depois da 2.4.0: a janela de busca dos sons da pasta, a janela das sessões de rede, uma transformação por monstro
CATALOG.update({
    "Sons da pasta": ("Sounds in the folder", "Sonidos de la carpeta"),
    "Digite um pedaço do nome do som:": ("Type part of the sound's name:", "Escribe parte del nombre del sonido:"),
    "A pasta de sons não tem nenhum .wav ou .mp3 de até 10 MB.": (
        "The sounds folder has no .wav or .mp3 of up to 10 MB.",
        "La carpeta de sonidos no tiene ningún .wav o .mp3 de hasta 10 MB."),
    "%s de %s sons · duplo clique escolhe · espaço toca": ("%s of %s sounds · double-click picks · space plays",
                                                         "%s de %s sonidos · doble clic elige · espacio reproduce"),
    "Escolher um som da pasta (%s)…": ("Pick a sound from the folder (%s)…", "Elegir un sonido de la carpeta (%s)…"),
    "Escolher da pasta (%s)…": ("Pick from the folder (%s)…", "Elegir de la carpeta (%s)…"),
    "Todas as sessões…": ("All sessions…", "Todas las sesiones…"),
    "Sessões de rede": ("Network sessions", "Sesiones de red"),
    "Abrir sessão de rede…": ("Open network session…", "Abrir sesión de red…"),
    "As sessões que a captura de rede gravou. Duplo clique abre a sessão no widget.": (
        "The sessions the network capture recorded. Double-click opens the session in the widget.",
        "Las sesiones que grabó la captura de red. Doble clic abre la sesión en el widget."),
    "Mostrar também as sessões sem atividade": ("Also show the sessions with no activity",
                                                "Mostrar también las sesiones sin actividad"),
    "Mostrar também as sessões sem atividade (%d)": ("Also show the sessions with no activity (%d)",
                                                     "Mostrar también las sesiones sin actividad (%d)"),
    "Lendo as sessões…": ("Reading the sessions…", "Leyendo las sesiones…"),
    "Nenhuma sessão gravada ainda. Elas aparecem aqui quando a captura de rede grava o jogo.": (
        "No recorded session yet. They show up here when the network capture records the game.",
        "Ninguna sesión grabada aún. Aparecen aquí cuando la captura de red graba el juego."),
    "%d de %d sessões": ("%d of %d sessions", "%d de %d sesiones"),
    "Abrir no widget": ("Open in the widget", "Abrir en el widget"),
    "Transformação de uma carta ou item ao atacar: o efeito é o do item. Vem de: %s": (
        "Transformation from a card or item when attacking: the effect is the item's. Comes from: %s",
        "Transformación de una carta u objeto al atacar: el efecto es el del objeto. Viene de: %s"),
})

# 2.5.0-teste7: a faixa aberta de cada linha das abas Habilidades e XP, os presentes da aba Dano, o melhor mapa do item
CATALOG.update({
    "Ainda sem golpes desta habilidade nesta visão.": ("No hits of this skill in this view yet.",
                                                       "Aún sin golpes de esta habilidad en esta vista."),
    "Nenhum golpe com dano até agora.": ("No damaging hit so far.", "Ningún golpe con daño hasta ahora."),
    "Média %s · maior %s": ("Average %s · highest %s", "Media %s · mayor %s"),
    "menor %s": ("lowest %s", "menor %s"),
    "1 uso": ("1 use", "1 uso"),
    "%s usos": ("%s uses", "%s usos"),
    "1 a cada %s s": ("1 every %s s", "1 cada %s s"),
    "%s alvos por uso": ("%s targets per use", "%s objetivos por uso"),
    "críticos %s": ("crits %s", "críticos %s"),
    "erros %s (%s)": ("misses %s (%s)", "fallos %s (%s)"),
    "%s hits por golpe": ("%s hits per strike", "%s hits por golpe"),
    "conjuração %s s": ("casting %s s", "lanzamiento %s s"),
    "Mais dano em %s (%s)": ("Most damage on %s (%s)", "Más daño en %s (%s)"),
    "%s/s enquanto usa": ("%s/s while using it", "%s/s mientras la usa"),
    "Somando os golpes…": ("Adding up the hits…", "Sumando los golpes…"),
    "O ritmo aparece depois de 1 minuto de gravação.": ("The pace shows up after 1 minute of recording.",
                                                        "El ritmo aparece tras 1 minuto de grabación."),
    "Últimos %d min: %s": ("Last %d min: %s", "Últimos %d min: %s"),
    "▲ %s acima da média": ("▲ %s above the average", "▲ %s por encima de la media"),
    "▼ %s abaixo da média": ("▼ %s below the average", "▼ %s por debajo de la media"),
    "≈ na média": ("≈ on the average", "≈ en la media"),
    "Melhor trecho de %d min: %s": ("Best %d-min stretch: %s", "Mejor tramo de %d min: %s"),
    "Caçando %s de %s · pausas: %s": ("Hunting %s out of %s · breaks: %s", "Cazando %s de %s · pausas: %s"),
    "Caçando o tempo todo (%s)": ("Hunting the whole time (%s)", "Cazando todo el tiempo (%s)"),
    "Neste ritmo: um nível a cada %s": ("At this pace: a level every %s", "A este ritmo: un nivel cada %s"),
    "Ainda sem XP nesta visão.": ("No XP in this view yet.", "Aún sin XP en esta vista."),
    "missões": ("quests", "misiones"),
    "De onde veio: %s": ("Where it came from: %s", "De dónde vino: %s"),
    "Mais XP: %s": ("Most XP: %s", "Más XP: %s"),
    "Média por abate: %s · %s abates com XP": ("Average per kill: %s · %s kills with XP",
                                              "Media por muerte: %s · %s muertes con XP"),
    "O nível %d pede %s de XP": ("Level %d takes %s XP", "El nivel %d pide %s de XP"),
    "A previsão aparece com 10 min de farm ou 1% do nível.": (
        "The forecast shows up with 10 min of farming or 1% of the level.",
        "La previsión aparece con 10 min de farmeo o el 1% del nivel."),
    "Faltam %s de XP (%s do nível)": ("%s XP to go (%s of the level)", "Faltan %s de XP (%s del nivel)"),
    "Sem abates com XP nos últimos 10 min: sem previsão agora.": (
        "No kills with XP in the last 10 min: no forecast right now.",
        "Sin muertes con XP en los últimos 10 min: sin previsión ahora."),
    "Sobe por volta das %s": ("Levels up around %s", "Sube hacia las %s"),
    "Pelo ritmo da sessão inteira: %s · a previsão usa os últimos 10 min": (
        "At the whole session's pace: %s · the forecast uses the last 10 min",
        "Al ritmo de la sesión entera: %s · la previsión usa los últimos 10 min"),
    "Cerca de %s abates como os de agora": ("About %s kills like the current ones",
                                            "Unas %s muertes como las de ahora"),
    "1 morte sem seguro já descontada": ("1 death without insurance already deducted",
                                         "1 muerte sin seguro ya descontada"),
    "%d mortes sem seguro já descontadas": ("%d deaths without insurance already deducted",
                                            "%d muertes sin seguro ya descontadas"),
    "Nenhum abate seu nesta visão.": ("No kill of yours in this view.", "Ninguna muerte tuya en esta vista."),
    "outros %s": ("others %s", "otros %s"),
    "Últimos %d min: %s/min · média %s/min": ("Last %d min: %s/min · average %s/min",
                                             "Últimos %d min: %s/min · media %s/min"),
    "Melhor minuto: %d abates · %d tipos de monstro": ("Best minute: %d kills · %d monster types",
                                                      "Mejor minuto: %d muertes · %d tipos de monstruo"),
    "%s sem XP conhecida: %s": ("%s with no known XP: %s", "%s sin XP conocida: %s"),
    "%s de %s de XP neste nível": ("%s of %s XP in this level", "%s de %s de XP en este nivel"),
    "Subiu 1 nível nesta gravação: %d → %d": ("Went up 1 level in this recording: %d → %d",
                                              "Subió 1 nivel en esta grabación: %d → %d"),
    "Subiu %d níveis nesta gravação: %d → %d": ("Went up %d levels in this recording: %d → %d",
                                                "Subió %d niveles en esta grabación: %d → %d"),
    "Nenhuma subida de nível nesta gravação.": ("No level-up in this recording.",
                                                "Ninguna subida de nivel en esta grabación."),
    "Nível máximo da classe: %d": ("Class's maximum level: %d", "Nivel máximo de la clase: %d"),
    "Dos seus abates: %s (%s)": ("From your kills: %s (%s)", "De tus muertes: %s (%s)"),
    "Do grupo à vista: %s · longe da tela: %s": ("From the party in sight: %s · off screen: %s",
                                                "Del grupo a la vista: %s · lejos de la pantalla: %s"),
    "Membros do grupo neste mapa agora: %d": ("Party members on this map now: %d",
                                              "Miembros del grupo en este mapa ahora: %d"),
    "Sem abate à vista: %s · prêmios de NPC e outras fontes": (
        "With no kill in sight: %s · NPC rewards and other sources",
        "Sin muerte a la vista: %s · premios de NPC y otras fuentes"),
    "%s: XP ainda não conhecida": ("%s: XP not known yet", "%s: XP aún no conocida"),
    "%d entregas · as últimas:": ("%d turn-ins · the latest:", "%d entregas · las últimas:"),
    "Bônus de MVP aos %s: %s de XP": ("MVP bonus at %s: %s XP", "Bono de MVP a los %s: %s de XP"),
    "%d s": ("%d s", "%d s"),
    "O valor é o do jogo, antes dos bônus da conta.": ("The value is the game's, before the account's bonuses.",
                                                       "El valor es el del juego, antes de los bonos de la cuenta."),
    "Missão entregue ou sem progresso nesta gravação.": ("Quest turned in or with no progress in this recording.",
                                                         "Misión entregada o sin progreso en esta grabación."),
    "Objetivo %d": ("Objective %d", "Objetivo %d"),
    "Pronta: é só entregar.": ("Ready: just turn it in.", "Lista: solo falta entregarla."),
    "Os objetivos conhecidos estão completos.": ("The known objectives are complete.",
                                                 "Los objetivos conocidos están completos."),
    "No ritmo dos últimos %d min: cerca de %s": ("At the pace of the last %d min: about %s",
                                                "Al ritmo de los últimos %d min: unos %s"),
    "Sem abates dela nos últimos %d min para prever.": ("No kills for it in the last %d min to forecast.",
                                                        "Sin muertes de ella en los últimos %d min para prever."),
    "Recompensa sem bônus: %s de XP": ("Reward without bonuses: %s XP", "Recompensa sin bonos: %s de XP"),
    "Recompensa de XP ainda não conhecida.": ("XP reward not known yet.", "Recompensa de XP aún no conocida."),
    "A XP destas missões fica fora da estimativa.": ("The XP of these quests stays out of the estimate.",
                                                     "La XP de estas misiones queda fuera de la estimación."),
    "A XP exata entre esta gravação e a seguinte.": ("The exact XP between this recording and the next one.",
                                                     "La XP exacta entre esta grabación y la siguiente."),
    "O jogo diz quanto falta para o nível no começo de cada gravação: a diferença entre duas seguidas é a XP real "
    "do período.": (
        "The game tells how much is left for the level at the start of each recording: the difference between two "
        "in a row is the real XP of the period.",
        "El juego dice cuánto falta para el nivel al empezar cada grabación: la diferencia entre dos seguidas es "
        "la XP real del período."),
    "Este mapa ainda não tem a XP medida.": ("This map has no measured XP yet.",
                                             "Este mapa aún no tiene la XP medida."),
    "Pare a gravação depois de 10 min de farm e comece outra em seguida: duas gravações seguidas dão a XP exata e "
    "acertam a previsão.": (
        "Stop the recording after 10 min of farming and start another right away: two recordings in a row give "
        "the exact XP and fix the forecast.",
        "Para la grabación tras 10 min de farmeo y empieza otra enseguida: dos grabaciones seguidas dan la XP "
        "exacta y ajustan la previsión."),
    "O modo escolhido na aba XP não é o automático.": ("The mode picked in the XP tab is not the automatic one.",
                                                       "El modo elegido en la pestaña XP no es el automático."),
    "O automático daria %s; o modo escolhido dá %s.": ("The automatic one would give %s; the picked mode gives %s.",
                                                       "El automático daría %s; el modo elegido da %s."),
    "Para trocar: análise › aba XP › Modo.": ("To change it: analysis › XP tab › Mode.",
                                              "Para cambiarlo: análisis › pestaña XP › Modo."),
    "Melhor mapa: %s": ("Best map: %s", "Mejor mapa: %s"),
    "Melhor mapa: só este tem mil abates no seu histórico": (
        "Best map: only this one has a thousand kills in your history",
        "Mejor mapa: solo este tiene mil muertes en tu historial"),
    "Este é o seu melhor mapa · 2º: %s": ("This is your best map · 2nd: %s", "Este es tu mejor mapa · 2.º: %s"),
    "Melhores mapas no seu histórico (itens por hora): %s": ("Best maps in your history (items per hour): %s",
                                                            "Mejores mapas en tu historial (objetos por hora): %s"),
    "Melhores mapas no seu histórico (taxa por abate): %s": ("Best maps in your history (rate per kill): %s",
                                                            "Mejores mapas en tu historial (tasa por muerte): %s"),
    "Aba Dano: listar quem está presente sem causar dano": (
        "Damage tab: list who is present without dealing damage",
        "Pestaña Daño: listar a quien está presente sin causar daño"),
    "presente": ("present", "presente"),
})

# 2.5.0-teste7: indícios de trapaça (beta) na faixa do jogador da aba Dano
CATALOG.update({
    "Indícios de trapaça (beta)": ("Signs of cheating (beta)", "Indicios de trampa (beta)"),
    "Tela sempre (Bot)": ("Always teleports (Bot)", "Siempre se teletransporta (Bot)"),
    "Bot": ("Bot", "Bot"),
    "Indícios (beta)": ("Signs (beta)", "Indicios (beta)"),
    "autopot": ("autopot", "autopot"),
    "macro em loop": ("looping macro", "macro en bucle"),
    "loot na hora": ("instant loot", "loot al instante"),
    "autopot (reação)": ("autopot (reaction)", "autopot (reacción)"),
    "autopot (cura)": ("autopot (cure)", "autopot (cura)"),
    # as faixas da XP por minuto, por hora, do próximo nível e dos abates (teste8)
    "Melhor minuto: %s (aos %d min)": ("Best minute: %s (at %d min)", "Mejor minuto: %s (a los %d min)"),
    "minutos sem XP: %d de %d": ("minutes with no XP: %d of %d", "minutos sin XP: %d de %d"),
    "Metade dos minutos: de %s a %s": ("Half of the minutes: from %s to %s",
                                       "La mitad de los minutos: de %s a %s"),
    "A conta: %s abates/min × %s por abate": ("The math: %s kills/min × %s per kill",
                                              "La cuenta: %s muertes/min × %s por muerte"),
    "Neste mapa com esta classe, 1 sessão": ("On this map with this class, 1 session",
                                             "En este mapa con esta clase, 1 sesión"),
    "Neste mapa com esta classe, %d sessões": ("On this map with this class, %d sessions",
                                               "En este mapa con esta clase, %d sesiones"),
    "Neste mapa, 1 sessão de outra classe": ("On this map, 1 session of another class",
                                             "En este mapa, 1 sesión de otra clase"),
    "Neste mapa, %d sessões de outras classes": ("On this map, %d sessions of other classes",
                                                 "En este mapa, %d sesiones de otras clases"),
    "média %s · melhor %s": ("average %s · best %s", "media %s · mejor %s"),
    "esta é a melhor": ("this one is the best", "esta es la mejor"),
    "esta: ▲ %s acima da média": ("this one: ▲ %s above the average", "esta: ▲ %s por encima de la media"),
    "esta: ▼ %s abaixo da média": ("this one: ▼ %s below the average", "esta: ▼ %s por debajo de la media"),
    "%dª %s": ("hour %d %s", "%dª %s"),
    "(em %d min)": ("(in %d min)", "(en %d min)"),
    "Hora a hora: %s": ("Hour by hour: %s", "Hora a hora: %s"),
    "De 10 em 10 min: %s": ("Every 10 min: %s", "Cada 10 min: %s"),
    "%s do tempo parado": ("%s of the time standing still", "%s del tiempo quieto"),
    "%s do tempo andando": ("%s of the time walking", "%s del tiempo caminando"),
    "%s do tempo morto": ("%s of the time dead", "%s del tiempo muerto"),
    "%s dos abates de um monstro por vez": ("%s of the kills one monster at a time",
                                            "%s de las muertes de un monstruo a la vez"),
    "O que segura o ritmo: %s": ("What holds the pace back: %s", "Lo que frena el ritmo: %s"),
    "Ritmo cheio: %s do tempo batendo": ("Full pace: %s of the time fighting", "Ritmo pleno: %s del tiempo golpeando"),
    "Batendo": ("Fighting", "Golpeando"),
    "Morto": ("Dead", "Muerto"),
    "Se você mantiver o ritmo dos últimos %d min: %s até o nível %d": (
        "If you keep the pace of the last %d min: %s to level %d",
        "Si mantienes el ritmo de los últimos %d min: %s hasta el nivel %d"),
    "sobe por volta das %s": ("levels up around %s", "sube hacia las %s"),
    "Pelo ritmo da sessão inteira: %s": ("At the whole session's pace: %s", "Al ritmo de toda la sesión: %s"),
    "Tá tentando procar milagre de %s LOL?": ("Trying to trigger a %s miracle, LOL?",
                                                "¿Intentando provocar un milagro de %s, LOL?"),
    "Poderia ser pior, só que não.": ("It could be worse. Except it couldn't.", "Podría ser peor, solo que no."),
    "Vão te chutar do grupo.": ("They're going to kick you from the party.", "Te van a echar del grupo."),
    "Ritmo de passeio: coitado do seu grupo.": ("A stroll: your poor party.", "Ritmo de paseo: pobre de tu grupo."),
    "Ok. O papo tá bom pelo menos?": ("OK. Is the chat good, at least?", "Ok. ¿Al menos la charla está buena?"),
    "Salvando a XP do grupo.": ("Saving the party's XP.", "Salvando la XP del grupo."),
    "Se você sair o Cardeal chora.": ("If you leave, the Cardinal cries.", "Si te vas, el Cardenal llora."),
    "Farmando fofo, fofinho.": ("Farming softly, oh so softly.", "Farmeando suave, suavecito."),
    "Ainda não impressiona, mas aceitável.": ("Not impressive yet, but acceptable.",
                                              "Todavía no impresiona, pero aceptable."),
    "Corre Forrest, corre.": ("Run, Forrest, run.", "Corre, Forrest, corre."),
    "Tá, mas e as namoradinhas?": ("OK, but what about the girlfriends?", "Vale, ¿y las noviecitas?"),
    "Ainda sem outras sessões deste mapa no histórico.": ("No other sessions of this map in the history yet.",
                                                          "Aún sin otras sesiones de este mapa en el historial."),
    "Melhor minuto: %d abates": ("Best minute: %d kills", "Mejor minuto: %d muertes"),
    "Últimos %d min: %s/min": ("Last %d min: %s/min", "Últimos %d min: %s/min"),
    "levanta na hora": ("stands up instantly", "se levanta al instante"),
    "no-delay": ("no-delay", "no-delay"),
    "auto-target": ("auto-target", "auto-target"),
    "Apagar os indícios guardados…": ("Clear the stored signs…", "Borrar los indicios guardados…"),
    "Apagar os indícios guardados de %d personagens? A contagem recomeça do zero.": (
        "Clear the stored signs of %d characters? The count starts over from zero.",
        "¿Borrar los indicios guardados de %d personajes? El conteo empieza de cero."),
})

# 2.5.0-teste8: os avisos dos jogos abertos (venda na loja, Rodex, mensagem particular)
CATALOG.update({
    "Avisos dos jogos abertos": ("Alerts from the open games", "Avisos de los juegos abiertos"),
    "Venda na loja": ("Sale in the shop", "Venta en la tienda"),
    "Carta não lida no Rodex": ("Unread mail in Rodex", "Carta sin leer en el Rodex"),
    "Mensagem particular": ("Private message", "Mensaje privado"),
    "%s (só com a leitura pela rede)": ("%s (network reading only)", "%s (solo con la lectura por la red)"),
    "1 item": ("1 item", "1 objeto"),
    "%s vendeu %s por %s z": ("%s sold %s for %s z", "%s vendió %s por %s z"),
    "%s vendeu %d itens em %d vendas por %s z": ("%s sold %d items in %d sales for %s z",
                                                 "%s vendió %d objetos en %d ventas por %s z"),
    "%s: carta não lida no Rodex": ("%s: unread mail in Rodex", "%s: carta sin leer en el Rodex"),
    "%s recebeu uma mensagem particular": ("%s got a private message", "%s recibió un mensaje privado"),
    "%s recebeu %d mensagens particulares": ("%s got %d private messages", "%s recibió %d mensajes privados"),
    "%s recebeu de %s: %s": ("%s got from %s: %s", "%s recibió de %s: %s"),
    "Últimos avisos": ("Latest alerts", "Últimos avisos"),
    "Nenhum aviso ainda": ("No alerts yet", "Ningún aviso todavía"),
    "Os avisos vêm de todos os jogos abertos, não só do personagem seguido": (
        "Alerts come from every open game, not only the followed character",
        "Los avisos vienen de todos los juegos abiertos, no solo del personaje seguido"),
})

# 2.5.0-teste8: o chefe em tempo real nos efeitos acompanhados
CATALOG.update({
    "Chefe": ("Boss", "Jefe"),
    "Skill do chefe": ("Boss skill", "Habilidad del jefe"),
    "HP do chefe": ("Boss HP", "HP del jefe"),
    "Precisão necessária do chefe": ("Hit needed against the boss", "Precisión necesaria contra el jefe"),
    "Chance de crítico no chefe": ("Critical chance on the boss", "Probabilidad de crítico en el jefe"),
    "conjurando": ("casting", "conjurando"),
    "Precisão necessária": ("Hit needed", "Precisión necesaria"),
    "Chance de crítico": ("Critical chance", "Prob. de crítico"),
    "até %s": ("up to %s", "hasta %s"),
    "? · %s de dano": ("? · %s damage", "? · %s de daño"),
    "%d · acerto %d%%": ("%d · hit chance %d%%", "%d · acierto %d%%"),
})

# 2.5.0-teste8: o checklist de efeitos num chefe
CATALOG.update({
    "Checklist": ("Checklist", "Checklist"),
    "Completo!": ("Complete!", "¡Completo!"),
    "Sem som": ("No sound", "Sin sonido"),
    "À esquerda fica o gatilho: o chefe, ou a skill sua, que abre o checklist. À direita ficam os efeitos que o "
    "checklist cobra. Escolha primeiro o gatilho e depois os efeitos dele. Quando a luta contra o chefe começa, ou "
    "quando você usa a skill, o cartão aparece no widget e cada efeito fica marcado enquanto está ativo.": (
        "On the left is the trigger: the boss, or the skill of yours, that opens the checklist. On the right are the "
        "effects the checklist asks for. Pick the trigger first and then its effects. When the fight against the "
        "boss starts, or when you use the skill, the card shows up on the widget and each effect stays ticked while "
        "it is active.",
        "A la izquierda está el disparador: el jefe, o la skill tuya, que abre el checklist. A la derecha están los "
        "efectos que el checklist exige. Elige primero el disparador y después sus efectos. Cuando empieza la pelea "
        "contra el jefe, o cuando usas la skill, la tarjeta aparece en el widget y cada efecto queda marcado "
        "mientras está activo."),
    "Tipo de gatilho:": ("Trigger type:", "Tipo de disparador:"),
    "1. Gatilho (o que abre o checklist)": ("1. Trigger (what opens the checklist)",
                                            "1. Disparador (lo que abre el checklist)"),
    "2. Efeitos cobrados (escolha o gatilho primeiro)": ("2. Effects asked for (pick the trigger first)",
                                                         "2. Efectos exigidos (elige primero el disparador)"),
    "2. Efeitos que o checklist cobra": ("2. Effects the checklist asks for", "2. Efectos que el checklist exige"),
    "Gatilho": ("Trigger", "Disparador"),
    "Skill usada por você": ("Skill used by you", "Skill usada por ti"),
    "Fica aberto por:": ("Stays open for:", "Queda abierto por:"),
    "Manter aberto depois de completar": ("Keep open after it is complete", "Mantener abierto después de completar"),
    "em você": ("on you", "en ti"),
    "Skill: %s": ("Skill: %s", "Skill: %s"),
    "Comece pelo gatilho: escolha uma skill na lista da esquerda.": (
        "Start with the trigger: pick a skill in the list on the left.",
        "Empieza por el disparador: elige una skill en la lista de la izquierda."),
    "Ao usar %s: %s": ("On using %s: %s", "Al usar %s: %s"),
    "Efeito:": ("Effect:", "Efecto:"),
    "Som ao marcar:": ("Sound on tick:", "Sonido al marcar:"),
    "Som ao completar:": ("Sound when complete:", "Sonido al completar:"),
    "Mostrar este checklist": ("Show this checklist", "Mostrar este checklist"),
    "Remover checklist": ("Remove checklist", "Quitar checklist"),
    "Pôr no checklist": ("Add to the checklist", "Poner en el checklist"),
    "Tirar do checklist": ("Take off the checklist", "Quitar del checklist"),
    "Efeitos": ("Effects", "Efectos"),
    "desligado": ("off", "apagado"),
    "Seus checklists (%d)": ("Your checklists (%d)", "Tus checklists (%d)"),
    "Comece pelo gatilho: escolha um chefe na lista da esquerda.": (
        "Start with the trigger: pick a boss in the list on the left.",
        "Empieza por el disparador: elige un jefe en la lista de la izquierda."),
    "Checklist de %s: %s": ("Checklist for %s: %s", "Checklist de %s: %s"),
    "%s ainda não tem efeitos: escolha na lista da direita.": (
        "%s has no effects yet: pick them in the list on the right.",
        "%s todavía no tiene efectos: elígelos en la lista de la derecha."),
    "Prévia: checklist (exemplo)": ("Preview: checklist (example)", "Vista previa: checklist (ejemplo)"),
    "Checklist do chefe: cada efeito fica marcado enquanto está nele · botão direito: editar": (
        "Boss checklist: each effect stays ticked while it is on the boss · right-click: edit",
        "Checklist del jefe: cada efecto queda marcado mientras está en él · clic derecho: editar"),
    "Fechar o checklist até a próxima luta": ("Close the checklist until the next fight",
                                              "Cerrar el checklist hasta la próxima pelea"),
    "Editar os checklists…": ("Edit the checklists…", "Editar los checklists…"),
    "Fechar até a próxima luta": ("Close until the next fight", "Cerrar hasta la próxima pelea"),
})

# 2.5.0-teste11: o letreiro dos avisos dos jogos abertos e o HP do chefe que diz ser estimativa
CATALOG.update({
    "Letreiro: o aviso passa numa faixa acima do rodapé": ("Marquee: the alert scrolls on a band above the footer",
                                                          "Letrero: el aviso pasa en una franja sobre el pie"),
    "Exemplo: é assim que o aviso passa com o letreiro ligado": (
        "Example: this is how the alert scrolls with the marquee on",
        "Ejemplo: así pasa el aviso con el letrero activado"),
    "é uma estimativa: o jogo não informa o HP dos monstros": (
        "it is an estimate: the game does not report monster HP",
        "es una estimación: el juego no informa el HP de los monstruos"),
})
