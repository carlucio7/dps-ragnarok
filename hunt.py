# -*- coding: utf-8 -*-
"""Caça de MVPs (o usuário, 2026-11-28): "O programa abriria um modo de caça de mvps com o minimapa. A cada warp o
jogador queimaria uma parte do minimapa até, por exclusão, conseguir deduzir os locais mais prováveis onde está o mvp."

O que a gravação dá (medido nos replays do usuário): quem grava vê as unidades a até 14 células (VIEW) em x e em y, com
ou sem zoom no jogo (o alcance é do servidor: 0198 e tstedssd, 2026-11-28, nunca mais que 14-15); o MVP que não apareceu
nesse quadrado não estava lá naquele instante, e o pedaço "queima".

O modelo (teste62) é uma grade de chances que anda no tempo (um filtro de Bayes):
- a priori: o andável, mais peso onde o MVP costuma nascer (PREFER, o que o usuário sabe) e onde ele já foi visto (os
  lugares guardados: visto na tela, no Espelho, morto, o túmulo);
- fora da tela o MVP anda pouco (o usuário: "A maioria dos mvps se movem muito pouco"): a chance se espalha devagar pelo
  andável, de bloco em bloco (difusão, WALK_D), mais rápido logo depois de ele sair da tela (ACTIVE_D por ACTIVE_S). O
  que queimou volta a valer pelas beiradas, não de uma vez. O que ninguém vê (morto por outro e renascido, teleporte
  quando atacado de longe) volta aos poucos para a priori (MIX_TAU_S);
- só os que teleportam sozinhos (SELF_TELEPORT, do Divine Pride; o usuário: "Teleporte de mvp só se o divine pride
  falar que o mvp tem a skill teleporte") voltam à priori em segundos;
- a tela de quem grava sem o MVP zera o que ela cobre; o MVP na tela ou no Espelho concentra a chance ali; o MVP que
  some teleportando (sem quem grava ter teleportado) está em qualquer lugar de novo;
- as zonas sugeridas são os quadrados do tamanho da tela com mais chance (onde ficar para ter mais chance de vê-lo).

A lista do Spawn (Tracker): os MVPs mortos que a gravação mostrou (na tela, o túmulo, o Espelho), e quando cada um
renasce pelo tempo do mapa (RESPAWN).

Sem Tk aqui: o desenho fica no widget (dpsmeter, ui_hunt). Os tempos da caça são em segundos do relógio (a hora em que a
gravação começou mais o tempo dela): uma gravação nova no mesmo mapa continua a mesma caça."""
import bisect
import datetime
import math
import threading
import time

VIEW = 14                     # células de cada lado que a gravação vê (entradas até 14, saídas em 15)
GRID_MAX = 80                 # lado máximo da grade de chances (em blocos): a conta que anda no tempo cabe no laço
SAMPLE_MS = 500               # de quanto em quanto tempo a posição de quem grava queima a tela
STEP_BUDGET_S = 0.05          # tempo máximo de leitura por passo do widget (uma gravação longa é lida aos poucos)
SETTLE_MS = 300               # depois de teleportar ou chegar ao mapa: os monstros da tela nova ainda estão chegando
TOMB_SETTLE_MS = 1500         # ...e para dizer que o túmulo lembrado não está mais lá, um pouco mais de folga
MOTION_S = 10.0               # de quanto em quanto tempo (do jogo) a conta faz o MVP andar
WALK_D = 0.1                  # células²/s: fora da tela ele quase não anda (σ ~11 células em 10 min)
ACTIVE_D = 2.0                # ...logo depois de sair da tela (ainda acordado): σ ~11 células em 30 s
ACTIVE_S = 30.0
MIX_TAU_S = 3600.0            # o que a tela não explica volta à priori devagar (metade em ~40 min)
MASK_KEEP_S = 120.0           # as células vistas de um bloco somam por até isto (o que teleporta sozinho: τ/4)
SIGMA0 = 2.0                  # σ (células) da posição vista
LIVE_S = 2.5                  # a posição da tela ou do Espelho vale "agora" por isto
ANCHOR_TAU_S = 900.0          # "sumiu há…" por até isto; depois, "procurando"
TELE_NEAR_MS = 2000           # sumiço "teleportou" a menos disto de um teleporte (ou troca de mapa) de quem grava: é o
                              # teleporte de quem grava (os monstros da tela somem assim, tstedssd: 9 de 9), não o dele
CARRY_S = 300                 # gravação nova no mesmo mapa até 5 min depois continua a caça
DEAD_KEEP_S = 3 * 3600        # morto sem hora de renascer: "morto" por até isto
SPOTS_MAX = 40                # lugares guardados por MVP e mapa
SPOT_SIGMA = 15.0             # células: o alcance de cada lugar guardado na chance a priori
SPOT_W_MAX = 0.8              # quanto os lugares guardados pesam na priori, no máximo (n / (n + 4) até aqui)
LEARNED_MAX = 400             # as marcas do que já foi aprendido (a mesma gravação lida de novo não conta duas vezes)
ZONE_N = 3
NAVI_MOB = "data\\luafiles514\\lua files\\navigation\\navi_mob_br.lub"
MINIMAP = "data\\texture\\유저인터페이스\\map\\"
NAVI_BOSS = 301               # tipo do monstro no /navi: 300 comum, 301 chefe
MIRROR_EFST = 253             # o Espelho Convexo em quem grava (Cash Boss Alarm, 10 min)

# Os MVPs que teleportam sozinhos: no Divine Pride (2026-11-28, as páginas dos 63 MVPs do /navi), a skill Teleporte sem
# condição, parado ou andando: (chance a cada segundo, recarga em s). Os outros 54 com a skill só a usam "se não
# alcançar quem bateu nele": enquanto se procura ninguém bate nele, então eles andam pouco. A Maya era a do usuário: "tem
# 5% chance de usar teleporte aparentemente a qualquer momento e com recarga de apenas 5 segundos"
SELF_TELEPORT = {1059: (0.50, 5), 1147: (0.05, 5), 2087: (0.05, 5), 2165: (0.05, 5), 1630: (0.10, 30),
                 1688: (0.10, 30)}

# Onde o MVP costuma nascer (o usuário, 2026-11-28: "O Bispo decadente é um dos mvps com spawn semi-aleatório. Ele quase
# sempre está em algum lugar do ponto 3 do mapa (teclado numérico). O General Tartaruga e o Drake também tendem a
# aparecer no centro do mapa"): (região do teclado numérico, parte da chance a priori nela)
PREFER = {("abbey02", 1871): ("3", 0.85), ("tur_dun04", 1312): ("5", 0.7), ("treasure02", 1112): ("5", 0.7)}

# O tempo para renascer (min) de cada MVP em cada mapa: o browiki (bRO, de onde veio o LATAM) e o iRO wiki, lidos em
# 2026-11-28; onde discordam vale o do bRO (Atroce em ve_fild01 3 h no bRO, 5 h no iRO; Cavaleiro da Tempestade 67 min,
# Lady Branca 116). Os do fim (Muspellskoll em diante) vieram de um resumo do browiki, menos certos. Depois do tempo, o
# servidor sorteia mais 0 a 10 min (RESPAWN_WINDOW_MIN). O que a pessoa marca no menu vale mais
RESPAWN = {
    ("prt_maze03", 1039): 120, ("gld_dun03", 1039): 480, ("moc_pryd04", 1038): 60, ("gl_chyard", 1272): 60,
    ("gl_chyard_", 1272): 60, ("gld_dun04", 1272): 480, ("gld_dun04_2", 1272): 480, ("tur_dun04", 1312): 60,
    ("treasure02", 1112): 120, ("abbey02", 1871): 120, ("thor_v03", 1832): 660, ("abbey03", 1874): 720,
    ("ra_fild03", 1785): 180, ("ra_fild04", 1785): 300, ("ve_fild02", 1785): 360, ("ve_fild01", 1785): 180,
    ("ra_fild02", 1785): 240, ("gld_dun03_2", 1785): 480, ("abyss_03", 1719): 180, ("ice_dun03", 1779): 120,
    ("kh_dun02", 1734): 120, ("jupe_core", 1685): 120, ("ein_dun02", 1623): 125, ("odin_tem03", 1751): 480,
    ("ra_san05", 1768): 300, ("ayo_dun02", 1688): 420, ("beach_dun", 1583): 300, ("niflheim", 1373): 133,
    ("gef_dun01", 1389): 60, ("gef_dun02", 1046): 120, ("gld_dun02", 1046): 480, ("gld_dun04", 1046): 480,
    ("prt_sewb4", 1086): 60, ("pay_dun04", 1150): 60, ("gld_dun01", 1150): 480, ("pay_fild10", 1115): 120,
    ("gld_dun01", 1115): 480, ("gld_dun01_2", 1115): 480, ("anthell02", 1147): 120, ("gld_dun03", 1147): 480,
    ("gld_dun02_2", 1147): 480, ("mjolnir_04", 1059): 120, ("gld_dun02", 1059): 480, ("gef_fild03", 1087): 60,
    ("gef_fild14", 1087): 60, ("gef_fild02", 1087): 1440, ("gef_fild10", 1190): 120, ("moc_fild17", 1159): 120,
    ("moc_fild15", 1159): 120, ("in_sphinx5", 1157): 60, ("xmas_dun02", 1251): 67, ("xmas_fild01", 1252): 120,
    ("gon_dun03", 1418): 94, ("lou_dun03", 1630): 116, ("moc_pryd06", 1511): 60, ("bra_dun02", 2068): 120,
    ("mosk_dun03", 1885): 120, ("moc_fild22", 1917): 720, ("dew_dun01", 2156): 120, ("ama_dun03", 1492): 91,
    ("lhz_dun02", 1658): 120, ("dic_dun02", 2087): 120, ("dic_dun03", 2165): 120, ("lasa_dun01", 3505): 60,
    ("teg_dun02", 2442): 180, ("teg_dun01", 2441): 180, ("slabw01", 3633): 60, ("iz_dun05", 2202): 140,
    ("c_tower3_", 3074): 120, ("sp_rudus2", 20381): 60, ("moc_prydn2", 2362): 60, ("ba_lost", 20648): 360,
    ("gld2_gef", 2255): 480, ("gld2_ald", 2251): 480, ("gld2_prt", 2249): 480, ("gld2_pay", 2253): 480,
    ("mag_dun03", 20419): 120, ("gl_cas01_", 20422): 60, ("gl_cas01_", 20421): 120, ("ein_dun03", 20601): 120,
    ("sp_rudus4", 20934): 180, ("amicitia2", 20928): 180, ("nif_dun02", 20943): 180, ("oz_dun02", 21301): 360,
    # do meurag.com (2026-11-28; ele também cita o browiki, e bate com tudo acima): os que faltavam
    ("gl_cas02_", 2483): 120, ("abyss_04", 20618): 180, ("clock_01", 20118): 1200,
    ("abbey03", 1873): 720,       # no /navi o chefe do abbey03 é a Mosca Belzebu, a primeira forma do Belzebu
    ("jor_back3", 21537): 360,    # do resumo do browiki, menos certo
}
RESPAWN_WINDOW_MIN = 10       # o servidor sorteia o renascimento nos 10 min seguintes ao tempo fixo
RESPAWN_CHOICES = (60, 90, 120, 180, 240, 300, 480, 720)


def settings(cfg):
    """cfg["hunt"]: view ("normal" | "walk"), panel ("map" | "spawn"), sounds {evento: [som, tom] ou None}, volume,
    spots {"mapa|monstro": [[x, y]]}, target {mapa: monstro}, respawn {monstro: min}, deaths {"mapa|monstro": morte},
    learned [marca]."""
    h = cfg.setdefault("hunt", {})
    if not isinstance(h, dict):
        h = cfg["hunt"] = {}
    h.setdefault("view", "normal")
    h.setdefault("panel", "map")
    h.setdefault("sounds", {})
    h.setdefault("volume", 50)
    h.setdefault("spots", {})
    h.setdefault("target", {})
    h.setdefault("respawn", {})       # {monstro: minutos} o tempo para renascer que a pessoa marcou (a janela: +10)
    h.setdefault("deaths", {})        # a lista do Spawn (Tracker)
    h.setdefault("learned", [])
    h.setdefault("favs", [])          # os MVPs favoritos da aba Spawn ("mapa|monstro"): ficam no topo
    h.setdefault("spawn_alerts", {})  # {"mapa|monstro": {"min", "snd", "tone"}}: o som N min antes de renascer
    # até o teste61 a caça "aprendia" quem teleporta vendo o MVP sumir assim; era o teleporte de quem grava (o usuário:
    # "Teleporte de mvp só se o divine pride falar que o mvp tem a skill teleporte. Não precisa presumir")
    h.pop("teleporters", None)
    return h


def respawn_min(cfg, mob, map_name=None):
    """Os minutos para o MVP renascer: o que a pessoa marcou no menu da caça, senão o do mapa (RESPAWN), ou None."""
    v = settings(cfg)["respawn"].get(str(mob))
    if isinstance(v, (int, float)) and v > 0:
        return int(v)
    if map_name is not None and mob is not None:
        return RESPAWN.get((map_key(map_name), int(mob)))
    return None


def tele_tau(tele):
    """Em quanto tempo (s) o que teleporta sozinho costuma ter teleportado: a recarga mais a espera pela chance."""
    chance, delay = tele
    return delay + 1.0 / max(0.01, chance)


# sons de cada acontecimento da caça: (chave, nome, som padrão ou None). Por padrão só o MVP na tela e o túmulo achado
# tocam (o usuário, teste60: "Vamos deixar apenas o mínimo necessário com som por default, tal como o milagre"; teste63:
# "falta aparecer um alerta pra quando você acha um corpo"); os outros a pessoa liga em "Sons da caça"
EVENTS = [("seen", "O MVP apareceu na tela", ("alarme", "agudo")),
          ("tomb", "Achou o túmulo do MVP", ("sonar", "medio")),
          ("mirror", "O Espelho achou o MVP", None),
          ("dead", "O MVP morreu", None),
          ("respawn", "Hora de o MVP renascer", None)]
SEEN_QUIET_MS = 30000    # o MVP que volta à tela até 30 s depois de sair não toca de novo (o Kraken entrava e saía da
                         # beirada: 4 alarmes numa luta, dois a 1 s um do outro)
EVENT_FRESH_S = 15.0     # só toca o que acabou de acontecer: o que a leitura alcança atrasada (a caça ligada no meio da
                         # gravação, a volta a um mapa) fica quieto


def voice(cfg, event):
    """O som do acontecimento (som, tom), ou None (a pessoa desligou, ou ele não tem som por padrão)."""
    snd = settings(cfg)["sounds"].get(event, "default")
    if snd == "default":
        return next((d for k, _n, d in EVENTS if k == event), None)
    return tuple(snd) if snd else None


# ------------------------------------------------------------------ os chefes de cada mapa (o /navi do cliente)

_BOSSES = {}


def bosses():
    """{mapa: [monstro]} dos chefes (tipo 301) do /navi do cliente do LATAM, lido uma vez (com o jogo achado)."""
    if _BOSSES:
        return _BOSSES
    try:
        import clientdata
        import lub
        grf = clientdata.NAMES.grf
        if not grf:
            return {}
        raw = clientdata.grf_files(grf, [NAVI_MOB]).get(NAVI_MOB.lower())
        if not raw:
            return {}
        out = {}
        for row in (lub.run(raw).get("Navi_Mob") or {}).values():
            mp, kind, packed = str(row.get(1) or "").lower(), row.get(3), int(row.get(4) or 0)
            mob = packed & 0xFFFF
            if kind == NAVI_BOSS and mob and mp and mp != "null" and "@" not in mp:
                lst = out.setdefault(mp, [])
                if mob not in lst:
                    lst.append(mob)
        _BOSSES.update(out)
        _BOSSES.setdefault("", [])          # já lido (mesmo sem chefe nenhum)
    except Exception:  # noqa: BLE001 - sem o /navi a caça segue sem saber o MVP do mapa
        return {}
    return _BOSSES


def map_key(name):
    return (name or "").split("@")[-1].strip().lower()


def map_bosses(name):
    """Os chefes do mapa, os MVPs primeiro (pela base do rAthena)."""
    import meter
    found = bosses().get(map_key(name)) or []
    return sorted(found, key=lambda m: (meter.rathena_mvp(m) is not True, m))


def boss_name(mob):
    import meter
    return meter.monster_name(mob) or "?"


# a raça (data/mob_race.json: a de todos os monstros, tools/build_mob_info.py) com os nomes do jogo: os bonecos de
# treino da LATAM se chamam "Dummy - Bruto", "Dummy - Morto-Vivo"... (a propriedade Undead é "Maldito", a raça é
# "Morto-Vivo"). Os monstros novos da LATAM que o rAthena não tem trazem a propriedade e o tamanho de
# data/mob_latam.json ([propriedade, nível ou 0, tamanho], do calculador da LATAM)
RACE_PT = {"Formless": "Amorfo", "Undead": "Morto-Vivo", "Brute": "Bruto", "Plant": "Planta", "Insect": "Inseto",
           "Fish": "Peixe", "Demon": "Demônio", "DemiHuman": "Humanoide", "Demihuman": "Humanoide",   # (as duas grafias
           "Angel": "Anjo", "Dragon": "Dragão"}                                              # estão na base)
SIZE_PT = {"S": "Pequeno", "M": "Médio", "L": "Grande"}
_RACES = {}
_LATAM = {}


def boss_props(mob):
    """A propriedade (com o nível), o tamanho e a raça do monstro: [(texto)] na ordem do usuário (teste63: "Ex Eddga
    Fogo1/Grande/Bruto"), só o que se sabe."""
    import dedoduro
    import meter
    from i18n import _
    if mob is None:
        return []
    out = []
    if not _LATAM:
        _LATAM.update({int(k): v for k, v in meter._load("mob_latam.json").items()})
        _LATAM.setdefault(-1, None)
    latam = _LATAM.get(int(mob))
    el = dedoduro.BOSS_ELEMENTS.get(mob) or dedoduro.MOB_ELEMENTS.get(mob)
    if el is None:
        m = dedoduro.MOB_DB.get(str(mob))
        el = (m.get("e"), m.get("l")) if m else ((latam[0], latam[1]) if latam else None)
    if el and el[0]:
        name = dedoduro.ELEMENT_PT.get(el[0], el[0])
        lv = int(el[1] or 0) if latam and el[0] == latam[0] and el[1] == latam[1] else int(el[1] or 1)
        out.append("%s %d" % (name, lv) if lv else name)        # da LATAM sem o nível: a busca não traz
    size = meter.MOB_SIZE.get(int(mob)) or (latam[2] if latam else None)
    if size in SIZE_PT:
        out.append(_(SIZE_PT[size]))
    if not _RACES:
        _RACES.update({int(k): v for k, v in meter._load("mob_race.json").items()})
        _RACES.setdefault(-1, None)
    race = _RACES.get(int(mob))
    if race in RACE_PT:
        out.append(_(RACE_PT[race]))
    return out


def props_text(mob):
    """"Fogo 1/Grande/Bruto" (ou o que se sabe), "" sem nada."""
    return "/".join(boss_props(mob))


# ------------------------------------------------------------------ o mapa: o .gat e o minimapa

# minimapa liso (MapData.flat_floor): moc_pryd04, prt_sewb4, slabw01, prt_maze03, pay_dun04, as pirâmides, gef_dun01/02,
# anthell02 e treasure02 têm de 30% a 83% das paredes na cor do chão; os desenhados ficam abaixo de 25%
FLAT_SHARE = 0.5
FLAT_HIDDEN = 0.25
# minimapa cinza (MapData.gray_tones): o jogo desenha 57 dos mapas de MVP (o ein_dun02 do RSX-0806, as cavernas, os
# castelos) com o chão escuro (25, 51 ou 66 de cinza) e as paredes cinza claro (153, 170); o escurecer do olhado não
# aparecia nesse chão (o usuário, teste65: "O mapa do rsx não está marcando")
GRAY_SPREAD = 8            # um cinza: os três canais diferem até isto
GRAY_FLOOR_MAX = 110       # o cinza do chão mais escuro que isto...
GRAY_GAP = 40              # ...com as paredes ao menos isto mais claras


def gray_lum(rgb):
    """O cinza de uma cor (o mesmo peso do tom do olhado)."""
    return (rgb[0] * 30 + rgb[1] * 59 + rgb[2] * 11) // 100


class MapData:
    """O mapa: tamanho em células, o que é andável (bytes 1/0 linha a linha, y = 0 embaixo, como no jogo) e o
    minimapa do jogo (RGBA, a linha de cima primeiro; None se o jogo não tem)."""

    def __init__(self, name, w, h, walk, bw=0, bh=0, px=None):
        self.name, self.w, self.h, self.walk = name, w, h, walk
        self.bw, self.bh, self.px = bw, bh, px
        self._flat = None
        self._gray = None
        self._colors = None

    def flat_floor(self):
        """A cor do chão de um minimapa liso que não desenha as paredes do .gat, ou None. O do Osíris (moc_pryd04) é um
        quadrado cinza sem as colunas (o usuário, teste63: "o mapa do Osíris não renderizou direito no normal"); com
        essa cor a vista Normal pinta por cima as paredes do .gat que caíram nela. Liso: uma cor cobre FLAT_SHARE do
        chão andável e FLAT_HIDDEN das células não andáveis têm essa mesma cor (os mapas desenhados, como o pay_fild10,
        ficam como o jogo os mostra)."""
        if self._flat is None:
            self._flat = self._find_flat() or False
        return self._flat or None

    def gray_tones(self):
        """(cinza do chão, cinza das paredes) de um minimapa desenhado em dois cinzas com o chão escuro (as cavernas),
        ou None. As duas cores mais comuns do minimapa são cinzas; a escura cobre mais do andável que das paredes e a
        clara é bem mais clara. A vista Normal pinta esses mapas ao contrário: o andável claro, o resto escuro."""
        if self._gray is None:
            self._gray = self._find_gray() or False
        return self._gray or None

    def _find_gray(self):
        hist = self._color_hist()
        if hist is None:
            return None
        floor, walls = hist
        total = dict(floor)
        for col, n in walls.items():
            total[col] = total.get(col, 0) + n
        top = sorted(total.items(), key=lambda kv: -kv[1])[:2]
        if len(top) < 2 or any(max(c) - min(c) > GRAY_SPREAD for c, _n in top):
            return None
        dark, light = sorted((top[0][0], top[1][0]), key=gray_lum)
        nf, nw = sum(floor.values()) or 1, sum(walls.values()) or 1
        if floor.get(dark, 0) / float(nf) <= walls.get(dark, 0) / float(nw):
            return None                   # o cinza escuro não é o do chão
        fl, wl = gray_lum(dark), gray_lum(light)
        if fl >= GRAY_FLOOR_MAX or wl < fl + GRAY_GAP:
            return None
        return fl, wl

    def _color_hist(self):
        """As cores do minimapa (sem as transparentes) nas células andáveis e nas outras, uma célula a cada duas."""
        if self._colors is None:
            if not self.px or self.bw <= 0 or self.bh <= 0:
                self._colors = False
                return None
            floor, walls = {}, {}
            for y in range(0, self.h, 2):
                py = ((self.h - 1 - y) * self.bh) // self.h
                row = self.walk[y * self.w:(y + 1) * self.w]
                for x in range(0, self.w, 2):
                    p = self.px[py * self.bw + (x * self.bw) // self.w]
                    if not p[3]:
                        continue
                    d = floor if row[x] else walls
                    col = tuple(p[:3])
                    d[col] = d.get(col, 0) + 1
            self._colors = (floor, walls)
        return self._colors or None

    def _find_flat(self):
        hist = self._color_hist()
        if hist is None:
            return None
        floor, walls = hist
        total, n_walls = sum(floor.values()), sum(walls.values())
        if not total or not n_walls:
            return None
        col, n = max(floor.items(), key=lambda kv: kv[1])
        if n >= FLAT_SHARE * total and walls.get(col, 0) >= FLAT_HIDDEN * n_walls:
            return col
        return None

    def walkable(self, x, y):
        return 0 <= x < self.w and 0 <= y < self.h and self.walk[y * self.w + x] == 1

    def nearest_walk(self, x, y, reach=VIEW):
        """A célula andável mais perto de (x, y) (até `reach`), ou (x, y)."""
        x, y = min(self.w - 1, max(0, int(x))), min(self.h - 1, max(0, int(y)))
        if self.walkable(x, y):
            return x, y
        for r in range(1, reach + 1):
            for dy in range(-r, r + 1):
                for dx in ((-r, r) if abs(dy) != r else range(-r, r + 1)):
                    if self.walkable(x + dx, y + dy):
                        return x + dx, y + dy
        return x, y


def parse_gat(data):
    """(largura, altura, andável) de um .gat: GRAT, versão, largura, altura e 20 bytes por célula (4 alturas e o
    tipo). Andável: tipos 0, 2, 3 (água), 4 e 6; 1 e 5 (vão) não (rAthena map_gat2cell)."""
    if not data or data[:4] != b"GRAT":
        return None
    import struct
    w, h = struct.unpack_from("<ii", data, 6)
    if w <= 0 or h <= 0 or len(data) < 14 + 20 * w * h:
        return None
    types = data[30:30 + 20 * w * h:20]
    return w, h, bytes(0 if t in (1, 5) else 1 for t in types)


_MAPS = {}
_MAP_LOCK = threading.Lock()


def read_map(name, grf=None):
    """MapData do mapa, lido do data.grf (guardado); None sem o jogo ou sem o .gat."""
    key = map_key(name)
    with _MAP_LOCK:
        if key in _MAPS:
            return _MAPS[key]
    import clientdata
    import sprites
    grf = grf or clientdata.NAMES.grf
    if not grf or not key:
        return None
    g = sprites.Grf(grf, prefixes=["data\\%s.gat" % key, MINIMAP])
    parsed = parse_gat(g.read("data\\%s.gat" % key))
    if parsed is None:
        return None
    w, h, walk = parsed
    bw = bh = 0
    px = None
    bmp = g.read(MINIMAP + "%s.bmp" % key)
    if bmp:
        try:
            bw, bh, px = sprites.bmp_rgba(bmp)
        except (ValueError, Exception):  # noqa: BLE001 - sem minimapa vale o desenho do que é andável
            bw = bh = 0
            px = None
    md = MapData(key, w, h, walk, bw, bh, px)
    with _MAP_LOCK:
        _MAPS[key] = md
    return md


class Loader:
    """Lê o mapa num fio à parte (o .gat de um mapa grande tem uns 3 MB e o minimapa 512×512): o widget não trava."""

    def __init__(self, name):
        self.name = map_key(name)
        self.result = None
        self.done = False
        self.error = None
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        try:
            self.result = read_map(self.name)
        except Exception as exc:  # noqa: BLE001 - o widget mostra que o mapa não carregou
            self.error = exc
        self.done = True


# ------------------------------------------------------------------ a chance de o MVP estar em cada lugar

def epoch(c):
    """A hora (segundos) em que a gravação começou."""
    try:
        return datetime.datetime(*c.session.recorded_at[:6]).timestamp()
    except (TypeError, ValueError, OverflowError, AttributeError):
        return None


_RECTS = {}


def _rect(k, x0, x1, y0, y1):
    """As células (bits dy·k + dx) do retângulo x0..x1, y0..y1 dentro de um bloco k×k."""
    key = (k, x0, x1, y0, y1)
    m = _RECTS.get(key)
    if m is None:
        row = ((1 << (x1 - x0 + 1)) - 1) << x0
        m = 0
        for dy in range(y0, y1 + 1):
            m |= row << (dy * k)
        _RECTS[key] = m
    return m


def build_prior(md, k, gw, gh, wf, region=None, spots=()):
    """A chance a priori de cada bloco (soma 1): o andável; com `region` (dígito do teclado numérico, parte), essa parte
    da chance fica na região; com os lugares guardados (spots: [(x, y)]), uma mistura com eles (que pesa mais quanto
    mais lugares houver, até SPOT_W_MAX)."""
    n = gw * gh
    base = list(wf)
    if region:
        digit, share = region
        col, row = (int(digit) - 1) % 3, (int(digit) - 1) // 3      # 1 2 3 embaixo, 7 8 9 em cima
        x0, x1 = col * md.w / 3.0, (col + 1) * md.w / 3.0
        y0, y1 = row * md.h / 3.0, (row + 1) * md.h / 3.0
        inside = [x0 <= (b % gw + 0.5) * k < x1 and y0 <= (b // gw + 0.5) * k < y1 for b in range(n)]
        tin = sum(w for w, i in zip(wf, inside) if i)
        tout = sum(w for w, i in zip(wf, inside) if not i)
        if tin > 0 and tout > 0:
            base = [w * (share / tin if i else (1.0 - share) / tout) for w, i in zip(wf, inside)]
    tot = sum(base) or 1.0
    base = [v / tot for v in base]
    spots = [(x, y) for x, y in spots if 0 <= x < md.w and 0 <= y < md.h]
    if spots:
        kde = [0.0] * n
        s = max(0.5, SPOT_SIGMA / k)
        s2 = 2.0 * s * s
        reach = int(3 * s) + 1
        for x, y in spots:
            cx, cy = x / k, y / k
            for by in range(max(0, int(cy) - reach), min(gh, int(cy) + reach + 1)):
                for bx in range(max(0, int(cx) - reach), min(gw, int(cx) + reach + 1)):
                    b = by * gw + bx
                    if wf[b]:
                        kde[b] += wf[b] * math.exp(-((bx + 0.5 - cx) ** 2 + (by + 0.5 - cy) ** 2) / s2)
        kt = sum(kde)
        if kt > 0:
            w = min(SPOT_W_MAX, len(spots) / (len(spots) + 4.0))
            base = [(1.0 - w) * a + w * v / kt for a, v in zip(base, kde)]
    return base


class Hunt:
    """A caça num mapa: a grade de chances que anda no tempo e o que se sabe do MVP (onde foi visto, se morreu).
    `P` é a chance de cada bloco (k×k células); `seen` o último instante em que a tela cobriu o bloco sem o MVP (o
    desenho do que já foi olhado)."""

    def __init__(self, md, targets, region=None, spots=(), tele=None):
        self.md = md
        self.targets = set(targets)
        self.tele = tele                                   # (chance, recarga) do que teleporta sozinho, ou None
        self.k = k = max(1, -(-max(md.w, md.h) // GRID_MAX))
        self.gw, self.gh = gw, gh = -(-md.w // k), -(-md.h // k)
        n = gw * gh
        # as células andáveis de cada bloco (bit dy·k + dx): a tela marca célula a célula o que já viu dentro do bloco,
        # e duas telas que juntas cobrem o bloco zeram a chance dele (por fração, sobrava chance nas emendas das telas)
        wm = [0] * n
        walk, w = md.walk, md.w
        for y in range(md.h):
            by, dy = divmod(y, k)
            row = walk[y * w:(y + 1) * w]
            base = by * gw
            x = row.find(1)
            while x >= 0:
                bx, dx = divmod(x, k)
                wm[base + bx] |= 1 << (dy * k + dx)
                x = row.find(1, x + 1)
        self.walk_mask = wm
        self.wcount = [bin(m).count("1") for m in wm]
        self.cells = [min(k, md.w - (b % gw) * k) * min(k, md.h - (b // gw) * k) for b in range(n)]
        self.wf = [a / float(c) if c else 0.0 for a, c in zip(self.wcount, self.cells)]   # fração andável do bloco
        self.masks = {}                                    # bloco -> [células vistas, desde, chance antes delas]
        self.mask_keep = MASK_KEEP_S if tele is None else min(MASK_KEEP_S, tele_tau(tele) / 4.0)
        self.walk_total = sum(self.wf) or 1.0
        wf = self.wf
        # os vizinhos andáveis (a chance só passa de um bloco andável para outro: as paredes seguram)
        self.pairs_x = [(b, b + 1) for b in range(n) if b % gw < gw - 1 and wf[b] and wf[b + 1]]
        self.pairs_y = [(b, b + gw) for b in range(n - gw) if wf[b] and wf[b + gw]]
        self.region = region
        self.p0 = build_prior(md, k, gw, gh, wf, region, spots)
        self.P = list(self.p0)
        self.t_model = None                                # até quando a conta já fez o MVP andar
        self.active_until = None                           # ele saiu da tela agora há pouco: anda mais até aqui
        self.seen = [None] * n
        self.ever = bytearray(n)                           # o bloco já foi visto alguma vez
        self.anchor = None                                 # (t, x, y, "tela" | "espelho"): a última posição conhecida
        self.live = None                                   # (t, x, y, origem): a mais recente (vale agora por LIVE_S)
        self.dead = None                                   # dict(t, until, src): morto (until = renasce a partir de)
        self.first_seen = None                             # quando foi achado pela primeira vez nesta caça
        self.respawned = None                              # quando a hora de renascer passou
        self.tomb = None                                   # (x, y) do túmulo à vista (onde ele morreu)
        self.mirror_until = None                           # até quando o Espelho Convexo de quem grava vale
        self.sightings = 0                                 # vezes que apareceu na tela
        self.mirror_alive = 0                              # avisos de vivo do Espelho (a primeira posição de cada uso)
        self.mirror_uses = 0
        self.jumps = 0                                     # vezes que ele sumiu teleportando
        self.teleports = 0                                 # teleportes de quem grava neste mapa
        self.time_on = 0.0                                 # segundos de caça neste mapa
        self.started = None                                # quando a caça neste mapa começou (hora)

    @property
    def teleporter(self):
        return self.tele is not None

    def block_of(self, x, y):
        return (y // self.k) * self.gw + (x // self.k)

    # o tempo: o MVP anda
    def _normalize(self):
        tot = sum(self.P)
        if tot <= 1e-12:
            self.P = list(self.p0)          # nada sobrou onde a tela não cobriu: a conta recomeça pela priori
        elif abs(tot - 1.0) > 1e-9:
            inv = 1.0 / tot
            self.P = [v * inv for v in self.P]

    def advance(self, t):
        """Faz o MVP andar até o instante t (em passos de MOTION_S): a difusão pelo andável (mais rápida logo depois de
        ele sair da tela), a volta lenta à priori; no que teleporta sozinho, a volta à priori em segundos."""
        if self.t_model is None:
            self.t_model = t
            return
        dt = t - self.t_model
        if dt < MOTION_S:
            return
        t0, self.t_model = self.t_model, t
        self._normalize()
        if self.dead is not None or self.mirror_on(t):
            return
        if self.tele is not None:
            b = 1.0 - math.exp(-dt / tele_tau(self.tele))
            self.P = [(1.0 - b) * p + b * q for p, q in zip(self.P, self.p0)]
            self._rebase(t)
            return
        act = 0.0
        if self.active_until is not None and self.active_until > t0:
            act = min(t, self.active_until) - t0
        self._diffuse(2.0 * (ACTIVE_D * act + WALK_D * (dt - act)) / (self.k * self.k))
        g = 1.0 - math.exp(-dt / MIX_TAU_S)
        self.P = [(1.0 - g) * p + g * q for p, q in zip(self.P, self.p0)]
        self._rebase(t)

    def _rebase(self, t):
        """Depois de o MVP andar na conta: as células vistas de cada bloco valem por mask_keep; a chance "antes delas"
        passa a ser a de agora (o que entrou andando conta)."""
        P, wc = self.P, self.wcount
        for b, m in list(self.masks.items()):
            if t - m[1] > self.mask_keep:
                del self.masks[b]
                continue
            frac = bin(m[0]).count("1") / float(wc[b])
            m[2] = P[b] / (1.0 - frac) if frac < 0.999 else P[b]

    def _diffuse(self, var):
        """Espalha a chance pelos vizinhos andáveis com variância `var` (blocos²) em cada eixo: passos [a, 1-2a, a]
        (variância 2a cada, a até 0,25 para nada ficar negativo). Não cria nem perde chance."""
        if var <= 0:
            return
        npass = max(1, int(math.ceil(var / 0.5)))
        a = var / (2.0 * npass)
        P = self.P
        for _i in range(npass):
            for pairs in (self.pairs_x, self.pairs_y):
                Q = P[:]
                for b, r in pairs:
                    f = a * (Q[b] - Q[r])
                    P[b] -= f
                    P[r] += f
        self.P = P

    # o que a gravação mostra
    def burn(self, x, y, t):
        """A tela de quem grava em (x, y) no instante t sem o MVP: as células andáveis que ela cobre deixam de valer
        (cada bloco guarda quais das dele já foram vistas: a chance dele cai na proporção delas)."""
        k, md, gw = self.k, self.md, self.gw
        x0, x1 = max(0, x - VIEW), min(md.w - 1, x + VIEW)
        y0, y1 = max(0, y - VIEW), min(md.h - 1, y + VIEW)
        P, seen, ever, masks = self.P, self.seen, self.ever, self.masks
        wm, wc, keep = self.walk_mask, self.wcount, self.mask_keep
        for by in range(y0 // k, y1 // k + 1):
            ry0, ry1 = max(y0, by * k) - by * k, min(y1, by * k + k - 1) - by * k
            base = by * gw
            for bx in range(x0 // k, x1 // k + 1):
                b = base + bx
                n = wc[b]
                if not n:
                    continue
                rect = _rect(k, max(x0, bx * k) - bx * k, min(x1, bx * k + k - 1) - bx * k, ry0, ry1)
                m = masks.get(b)
                if m is None or t - m[1] > keep:
                    m = masks[b] = [0, t, P[b]]
                m[0] |= rect & wm[b]
                got = bin(m[0]).count("1")
                P[b] = m[2] * (1.0 - got / float(n)) if got < n else 0.0
                if 2 * got >= n:
                    seen[b] = t
                    ever[b] = 1

    def found(self, t, x, y, src):
        """O MVP em (x, y) no instante t (na tela ou pelo Espelho): a chance toda ali."""
        if self.dead is not None and t > self.dead["t"]:
            self.dead = None                               # renasceu (ou o Espelho foi usado depois)
        self.live = (t, x, y, src)
        self.anchor = (t, x, y, src)
        self.active_until = None
        if self.first_seen is None:
            self.first_seen = t
        self._point(x, y)
        self.t_model = t

    def _point(self, x, y, sigma=SIGMA0):
        k, gw, gh, wf = self.k, self.gw, self.gh, self.wf
        P = [0.0] * (gw * gh)
        s = max(0.5, sigma / k)
        s2 = 2.0 * s * s
        cx, cy = x / k, y / k
        reach = int(3 * s) + 1
        for by in range(max(0, int(cy) - reach), min(gh, int(cy) + reach + 1)):
            for bx in range(max(0, int(cx) - reach), min(gw, int(cx) + reach + 1)):
                b = by * gw + bx
                if wf[b]:
                    P[b] = wf[b] * math.exp(-((bx + 0.5 - cx) ** 2 + (by + 0.5 - cy) ** 2) / s2)
        tot = sum(P)
        if tot <= 0:
            P[self.block_of(min(self.md.w - 1, max(0, int(x))), min(self.md.h - 1, max(0, int(y))))] = 1.0
        else:
            P = [v / tot for v in P]
        self.P = P
        self.masks = {}

    def set_tele(self, tele):
        """O MVP caçado ficou conhecido depois (o primeiro visto num mapa sem /navi): se ele teleporta sozinho."""
        self.tele = tele
        self.mask_keep = MASK_KEEP_S if tele is None else min(MASK_KEEP_S, tele_tau(tele) / 4.0)

    def left(self, t):
        """O MVP saiu da tela andando: ainda acordado, anda mais por ACTIVE_S."""
        self.active_until = t + ACTIVE_S

    def jumped(self, t):
        """O MVP sumiu teleportando (quem grava não teleportou): ele pode estar em qualquer lugar do mapa."""
        self.jumps += 1
        self.live = self.anchor = None
        self.active_until = None
        self.P = list(self.p0)
        self.masks = {}
        self.t_model = t

    def died(self, t, until=None, src="tela"):
        self.dead = dict(t=t, until=until, src=src)
        self.live = None

    def respawn(self, t):
        """A hora de renascer passou: ele está vivo em algum lugar de novo, e o que foi queimado antes não vale mais."""
        self.dead = self.anchor = self.live = None
        self.seen = [None] * len(self.wf)
        self.ever = bytearray(len(self.wf))
        self.P = list(self.p0)
        self.masks = {}
        self.t_model = t
        self.respawned = t

    def status(self, now):
        """"dead", "live" (na tela ou no Espelho agora), "lost" (sumiu há pouco), "respawn" ou "search"."""
        if self.dead is not None:
            if self.dead.get("until") is None and now - self.dead["t"] > DEAD_KEEP_S:
                return "search"
            return "dead"
        if self.respawned is not None and now - self.respawned <= 120 and self.anchor is None:
            return "respawn"
        if self.live is not None and now - self.live[0] <= LIVE_S:
            return "live"
        if self.mirror_on(now):
            return "live"                                  # o Espelho ativo: sem aviso novo, ele não saiu do lugar
        if self.anchor is not None and now - self.anchor[0] <= ANCHOR_TAU_S:
            return "lost"
        return "search"

    def mirror_on(self, now):
        """O Espelho Convexo de quem grava ainda vale e a última posição conhecida veio dele."""
        return (self.anchor is not None and self.anchor[3] == "espelho" and self.mirror_until is not None
                and self.anchor[0] <= now <= self.mirror_until)

    def probs(self, now=None):
        """A chance de o MVP estar em cada bloco agora (soma 1), ou None (morto, ou não há onde)."""
        if self.dead is not None:
            return None
        tot = sum(self.P)
        if tot <= 0:
            return None
        inv = 1.0 / tot
        return [v * inv for v in self.P]

    def seen_share(self):
        """Quanto do andável a tela já cobriu nesta caça (0..1)."""
        wf = self.wf
        return sum(wf[b] for b in range(len(wf)) if self.ever[b]) / self.walk_total

    def zones(self, probs, n=ZONE_N):
        """Onde ficar para ter mais chance de vê-lo: [(x, y, chance)] dos quadrados do tamanho da tela com mais chance,
        sem se sobrepor (x, y: uma célula andável perto do meio da chance do quadrado)."""
        if not probs:
            return []
        k, gw, gh = self.k, self.gw, self.gh
        wb = max(1, int(round((2 * VIEW + 1) / float(k))))
        S = [[0.0] * (gw + 1) for _i in range(gh + 1)]
        for by in range(gh):
            row, prev, acc, base = S[by + 1], S[by], 0.0, by * gw
            for bx in range(gw):
                acc += probs[base + bx]
                row[bx + 1] = prev[bx + 1] + acc
        cand = []
        for by in range(max(1, gh - wb + 1)):
            y1 = min(gh, by + wb)
            top, bot = S[y1], S[by]
            for bx in range(max(1, gw - wb + 1)):
                x1 = min(gw, bx + wb)
                m = top[x1] - bot[x1] - top[bx] + bot[bx]
                if m > 1e-9:
                    cand.append((m, bx, by))
        cand.sort(reverse=True)
        out, taken = [], []
        for m, bx, by in cand:
            if len(out) >= n:
                break
            if any(abs(bx - ox) < wb and abs(by - oy) < wb for ox, oy in taken):
                continue
            taken.append((bx, by))
            x, y = self._window_cell(probs, bx, by, wb)
            out.append((x, y, m))
        return out

    def _window_cell(self, probs, bx0, by0, wb):
        k, gw, gh = self.k, self.gw, self.gh
        sx = sy = sw = 0.0
        for by in range(by0, min(gh, by0 + wb)):
            for bx in range(bx0, min(gw, bx0 + wb)):
                p = probs[by * gw + bx]
                if p:
                    sx += p * (bx + 0.5)
                    sy += p * (by + 0.5)
                    sw += p
        cx, cy = (sx / sw, sy / sw) if sw else (bx0 + wb / 2.0, by0 + wb / 2.0)
        return self.md.nearest_walk(int(cx * k), int(cy * k))


# ------------------------------------------------------------------ a caça ligada: atravessa gravações e mapas

def map_at(c, t):
    """O mapa (chave) em que quem grava estava no instante t da gravação."""
    m = None
    for s, _e, mp in c.map_spans():
        if s <= t:
            m = mp
        else:
            break
    return map_key(m or getattr(c, "map", None) or c.session.map)


def moved_near(c, t, ms=TELE_NEAR_MS):
    """Quem grava teleportou ou trocou de mapa a menos de `ms` de t?"""
    if any(abs(t - x) <= ms for x in getattr(c, "teleports", ())):
        return True
    return any(abs(t - s) <= ms for s, _e, _m in c.map_spans())


class Session:
    """A caça ligada no widget. Lê a gravação de agora aos poucos (step): a cada SAMPLE_MS a posição de quem grava
    queima a tela, os chefes caçados vistos na tela e os avisos do Espelho Convexo acertam onde o MVP está.
    Uma gravação nova no mesmo mapa (até CARRY_S depois) continua a caça; outro mapa começa outra (a do mapa anterior
    fica guardada, se ele voltar). `events`: [(t, evento, monstro)] novos desde a última leitura (sons, histórico)."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.started = time.time()
        self.hunts = {}               # mapa -> Hunt
        self.loaders = {}             # mapa -> Loader (lendo o .gat e o minimapa)
        self.failed = set()           # mapas que não carregaram (sem o jogo, sem o .gat)
        self.map = None               # o mapa da caça de agora
        self.combat = None            # a gravação sendo lida
        self.base = None              # a hora (s) em que ela começou
        self.t_done = None            # até onde (ms) ela já foi lida
        self.info_i = 0               # quantos avisos do Espelho dela já lidos
        self.tele_i = 0               # quantos teleportes dela já contados
        self.teleports = 0            # teleportes de quem grava nesta caça (todos os mapas)
        self.mirror_uses = 0          # usos do Espelho (avisos "vivo com mensagem" ou "morto")
        self.events = []
        self.last_end = None          # (mapa, hora em que a gravação anterior parou de ser lida)
        self.sights = {}              # aid -> quantos registros de tela já lidos
        self.outs = {}                # aid -> quantos registros de sumiço já lidos
        self.maps_seen = []           # mapas em que a caça passou
        self.tombs_done = {}          # túmulo -> o que já foi lido dele (hora da morte, se sumiu)
        self.moved_t = None           # a última vez (ms) que quem grava teleportou ou chegou ao mapa
        self.visit_start = 0          # a chegada (ms) ao mapa de agora: o que veio antes não é relido

    # o mapa
    def hunt(self):
        return self.hunts.get(self.map) if self.map else None

    def loading(self):
        return self.map is not None and self.map in self.loaders and self.map not in self.hunts

    def _target_for(self, name):
        hs = settings(self.cfg)
        chosen = hs["target"].get(name)
        found = map_bosses(name)
        if chosen and chosen in found:
            return [chosen] + [m for m in found if m != chosen]
        return found

    def _start_map(self, name):
        if name in self.hunts or name in self.failed:
            return
        ld = self.loaders.get(name)
        if ld is None:
            self.loaders[name] = Loader(name)
            return
        if not ld.done:
            return
        md = ld.result
        if md is None:
            self.failed.add(name)
            return
        self.hunts[name] = self._new_hunt(name, md)
        if name not in self.maps_seen:
            self.maps_seen.append(name)

    def _new_hunt(self, name, md):
        targets = self._target_for(name)
        hs = settings(self.cfg)
        mob = targets[0] if targets else None
        spots = [tuple(p) for p in hs["spots"].get("%s|%d" % (name, mob), [])] if mob is not None else []
        h = Hunt(md, targets, PREFER.get((name, mob)), spots, SELF_TELEPORT.get(mob))
        self._remember(h, name, mob)
        return h

    def _remember(self, h, name, mob):
        """Morto pelo que a lista do Spawn já sabe (o usuário, teste62: "quando você já marcou um tumulo e retornou ao
        mapa antes do mvp nascer o programa já lembra e marca o tumulo no mapa novamente"): o túmulo (ou onde ele
        morreu) volta ao mapa, com a hora de renascer; sem a hora da morte, "volta até…"."""
        if mob is None:
            return
        row = next((r for r in spawn_rows(self.cfg, time.time()) if r["map"] == name and r["mob"] == mob), None)
        if row is None or row["state"] not in ("wait", "maybe", "window"):
            return
        src = {"tomb": "túmulo", "kill": "tela", "mirror": "espelho"}.get(row["src"], "túmulo")
        h.died(row["died"] if row["died"] is not None else row["seen"], row["lo"], src)
        h.dead["mem"] = True
        if row["state"] == "maybe":
            h.dead["upto"] = row["hi"]
        if row["died"] is None and src == "túmulo":
            h.dead["no_time"] = True              # o túmulo visto sem o clique: a tela pede a hora (teste63)
        if row.get("pos"):
            h.tomb = tuple(row["pos"])

    def retarget(self, mob):
        """A pessoa escolheu outro chefe do mapa para caçar: a caça do mapa recomeça com ele."""
        if not self.map:
            return
        settings(self.cfg)["target"][self.map] = mob
        self.reset()

    def reset(self):
        """Recomeçar (o "Zerar" no modo caça e o menu do mapa): o mapa de agora esquece o que foi queimado e onde o MVP
        foi visto, e a leitura recomeça de agora (antes ela relia a gravação desde a chegada ao mapa e queimava tudo
        de novo: o usuário, teste62, "O resetar tá meio estranho. Parece que não funciona"). Os lugares guardados e a
        lista do Spawn ficam."""
        if not self.map:
            return
        old = self.hunts.pop(self.map, None)
        c = self.combat
        self._start_map(self.map)
        if c is not None:
            self.t_done = c.now
            self.sights = {aid: len(log) for aid, log in c.sight.items()}
            self.outs = {aid: len(log) for aid, log in c.sight_out.items()}
            self.info_i = len(c.boss_info)
            self.tele_i = len(c.teleports)
            self.tombs_done = {aid: (tb.get("died"), tb.get("gone"), tb.get("pos"))
                               for aid, tb in getattr(c, "tombs", {}).items()}
        h = self.hunt()
        if h is not None and self.base is not None and c is not None:
            h.started = self.base + c.now / 1000.0
            if old is not None and old.dead is not None:
                h.dead, h.tomb = old.dead, old.tomb          # o morto continua morto

    # a leitura
    def step(self, c):
        """Lê a gravação `c` até agora (até STEP_BUDGET_S por chamada). Devolve os acontecimentos novos."""
        self.events = []
        if c is None:
            return []
        name = map_key(getattr(c, "map", None) or c.session.map)
        if c is not self.combat:
            base = epoch(c)
            if self.combat is not None and self.base is not None:
                self.last_end = (self.map, self.base + self.combat.now / 1000.0)
            carry = (self.last_end is not None and self.last_end[0] == name and base is not None
                     and -60 <= base - self.last_end[1] <= CARRY_S)
            if self.combat is not None and not carry and name in self.hunts:
                del self.hunts[name]                       # outra caça no mesmo mapa (passou muito tempo)
            self.combat, self.base = c, base
            self.t_done, self.info_i, self.tele_i = None, 0, 0
            self.sights, self.outs = {}, {}
            self.moved_t = None
        if self.base is None:
            return []
        if name != self.map:
            self._finish_visit(c)
            self.map = name
            self.t_done = None
            self.sights, self.outs = {}, {}
        self._start_map(name)
        h = self.hunt()
        if h is None:
            return []
        now_ms = c.now
        start = self._map_start(c, name) if self.t_done is None else self.t_done
        if self.t_done is None:
            self._skip_before(c, start)
        base = self.base
        if h.started is None:
            h.started = base + start / 1000.0
        spans = c.map_spans()
        moves = sorted(set(c.teleports) | {s for s, _e, _m in spans})
        starts = [s for s, _e, _m in spans]
        keys = [map_key(m) for _s, _e, m in spans]
        aids = self._targets_seen(c, h)

        def here(t):
            i = bisect.bisect_right(starts, t) - 1
            return (keys[i] if i >= 0 else map_key(getattr(c, "map", None) or c.session.map)) == name
        t = start
        clock = time.perf_counter()
        # em ordem de tempo: o que aconteceu até cada amostra (aparecer, sair, morrer, o Espelho), depois a tela dela
        while t <= now_ms:
            self._read_marks(c, h, t, aids)
            if here(t):
                ta = base + t / 1000.0
                h.advance(ta)
                h.time_on += SAMPLE_MS / 1000.0
                i = bisect.bisect_right(moves, t) - 1
                settled = i < 0 or t - moves[i] >= SETTLE_MS
                if settled and not self._mvp_here(c, h, t, aids):
                    p = c.pos_at(c.me, t)
                    if p is not None:
                        h.burn(p[0], p[1], ta)
                        if self._tomb_missing(c, h, p, t, i < 0 or t - moves[i] >= TOMB_SETTLE_MS):
                            h.respawn(ta)                  # o túmulo lembrado não está mais lá: ele renasceu
                            h.tomb = None
                            mob = next(iter(sorted(h.targets)), None)
                            self.events.append((ta, "respawn", mob))
                            if mob is not None:
                                note_alive(self.cfg, name, mob, ta)
            t += SAMPLE_MS
            if time.perf_counter() - clock > STEP_BUDGET_S:
                break
        self.t_done = t
        if t > now_ms:                                     # em dia: o que veio até agora e onde ele está agora
            self._read_marks(c, h, now_ms, aids)
            self._mvp_now(c, h, now_ms, aids)
        now_abs = base + min(now_ms, t) / 1000.0
        mir = getattr(c, "status_on", {}).get((c.me, MIRROR_EFST))
        h.mirror_until = base + (mir[0] + max(mir[1] or 0, mir[2] or 0)) / 1000.0 if mir else None
        back = (h.dead.get("until") or h.dead.get("upto")) if h.dead is not None else None
        if back is not None and now_abs >= back and not self._tomb_here(c, h):
            h.respawn(now_abs)
            self.events.append((now_abs, "respawn", next(iter(sorted(h.targets)), None)))
        while self.tele_i < len(c.teleports):
            if self._on_map(c, c.teleports[self.tele_i], name):
                self.teleports += 1
                h.teleports += 1
            self.tele_i += 1
        return self.events

    def caught_up(self):
        c = self.combat
        return c is None or self.t_done is None or self.t_done > c.now

    def _map_start(self, c, name):
        """Onde começar a ler: a chegada a este mapa na gravação (o último trecho nele)."""
        start = 0
        for s, _e, m in c.map_spans():
            if map_key(m) == name:
                start = s
        return start

    def _finish_visit(self, c):
        """Antes de passar para o mapa novo: o que faltava ler da visita ao mapa anterior (o túmulo, o MVP na tela, a
        morte), até a saída dele. A leitura que chega de uma vez com a troca de mapa junto (o jogo gravou um pedaço
        grande) não perde o fim da visita: o morto fica morto naquele mapa (e na volta a ele)."""
        h = self.hunt()
        if h is None or self.t_done is None or self.combat is not c:
            return
        end = None
        for s, e, m in c.map_spans():
            if map_key(m) == self.map and s <= self.t_done:
                end = e
        if end is not None and end > self.t_done:
            self._read_marks(c, h, end, self._targets_seen(c, h))

    def _skip_before(self, c, start):
        """A leitura deste mapa começa na chegada: o que a gravação viu antes (em outro mapa, ou numa visita anterior a
        este, já lida naquela hora) não é relido. Relido, cada aparição antiga do MVP tocava o som de novo a cada troca
        de mapa (o usuário, teste63: "Ao sair da Ordem dos desbravadores para Alberta por exemplo ele apitava alguma
        coisa. Aconteceu no primeiro replay ao entrar na Base militar também")."""
        self.visit_start = start
        for aid, log in c.sight.items():
            self.sights[aid] = bisect.bisect_left(log, (start,))
        for aid, log in c.sight_out.items():
            self.outs[aid] = bisect.bisect_left(log, (start,))

    def _on_map(self, c, t, name):
        return map_at(c, t) == name

    def _targets_seen(self, c, h):
        """Os AIDs dos chefes caçados vistos na gravação. Num mapa sem MVP no /navi, o primeiro MVP visto NESTA visita
        vira o caçado (antes valia qualquer um da gravação: a Maya do anthell02 virava a caçada de Alberta, e o Senhor
        das Trevas do gl_chyard a da Base Militar)."""
        if not h.targets:
            t0 = getattr(self, "visit_start", 0) or 0
            for aid, log in c.sight.items():
                e = c.entities.get(aid)
                if e is not None and c.is_mvp(aid) and any(on and t >= t0 for t, on in log):
                    h.targets.add(e.job)
                    h.set_tele(SELF_TELEPORT.get(e.job, h.tele))
                    break
        return [aid for aid in c.sight if c.entities.get(aid) is not None and c.entities[aid].job in h.targets]

    def _mvp_here(self, c, h, t, aids):
        """O MVP caçado estava na tela em t? (então a tela não queima: ele está ali)."""
        for aid in aids:
            on = None
            for when, value in c.sight.get(aid, ()):
                if when > t:
                    break
                on = value
            if on:
                return True
        return False

    def _mvp_now(self, c, h, now_ms, aids):
        """Na tela agora: a posição de agora (o MVP anda)."""
        for aid in aids:
            log = c.sight.get(aid) or []
            if log and log[-1][1]:
                p = c.pos_at(aid, now_ms)
                if p is not None:
                    h.found(self.base + now_ms / 1000.0, p[0], p[1], "tela")

    def _read_marks(self, c, h, upto, aids):
        """O que mexe na posição do MVP até o instante `upto` (ms): a tela (aparecer, sair, sumir teleportando,
        morrer), o túmulo e o Espelho. `aids`: os do MVP caçado na gravação (_targets_seen)."""
        base = self.base
        for aid in aids:
            job = c.entities[aid].job
            log = c.sight.get(aid) or []
            outs = c.sight_out.get(aid) or []
            i = self.sights.get(aid, 0)
            while i < len(log) and log[i][0] <= upto:
                t, on = log[i]
                if on:
                    p = c.pos_at(aid, t)
                    if p is not None:
                        h.found(base + t / 1000.0, p[0], p[1], "tela")
                        h.sightings += 1
                        if i == 0 or log[i - 1][1] or t - log[i - 1][0] >= SEEN_QUIET_MS:
                            self.events.append((base + t / 1000.0, "seen", job))
                elif not any(abs(t - x) <= 50 and k == 1 for x, k in outs):
                    h.left(base + t / 1000.0)              # saiu da tela andando (ou quem grava saiu de perto)
                i += 1
            self.sights[aid] = i
            j = self.outs.get(aid, 0)
            while j < len(outs) and outs[j][0] <= upto:
                t, kind = outs[j]
                if kind == 1:
                    h.died(base + t / 1000.0, None, "tela")
                    self.events.append((base + t / 1000.0, "dead", job))
                elif kind == 3 and not moved_near(c, t):
                    h.jumped(base + t / 1000.0)            # ele teleportou (quem grava ficou onde estava)
                j += 1
            self.outs[aid] = j
        mob = next(iter(sorted(h.targets)), None)
        self._read_tombs(c, h, mob, upto)
        while self.info_i < len(c.boss_info) and c.boss_info[self.info_i][0] <= upto:
            t, kind, x, y, times, _raw = c.boss_info[self.info_i]
            self.info_i += 1
            ta = base + t / 1000.0
            if kind in (1, 2):
                was = h.live is not None and ta - h.live[0] <= LIVE_S and h.live[3] == "espelho"
                h.found(ta, x, y, "espelho")
                if kind == 2 or not was:
                    if kind == 2:
                        self.mirror_uses += 1
                        h.mirror_uses += 1
                    h.mirror_alive += 1
                    self.events.append((ta, "mirror", mob))
            elif kind == 3:
                left = max(0, times[0]) * 60 + max(0, times[1])
                h.died(ta, ta + left * 60 if left else None, "espelho")
                self.mirror_uses += 1
                h.mirror_uses += 1
                self.events.append((ta, "dead", mob))

    def _tomb_here(self, c, h):
        """O túmulo do MVP ainda à vista (apareceu e não sumiu): ele não renasceu, por mais que o tempo marcado tenha
        passado (o servidor tira o túmulo quando o MVP renasce)."""
        return any(map_key(tb.get("map")) == h.md.name and tb.get("gone") is None
                   for tb in getattr(c, "tombs", {}).values())

    def _tomb_missing(self, c, h, me, t, settled):
        """O túmulo lembrado (de antes desta gravação ou desta ida ao mapa) devia estar à vista e não está? Quem grava
        parado (TOMB_SETTLE_MS depois de chegar) com o lugar dele bem dentro da tela, e nenhum túmulo à vista ali."""
        if not settled or h.dead is None or not h.dead.get("mem") or h.tomb is None:
            return False
        tx, ty = h.tomb
        if max(abs(me[0] - tx), abs(me[1] - ty)) > VIEW - 2:
            return False
        for tb in getattr(c, "tombs", {}).values():
            pos = tb.get("pos")
            if map_key(tb.get("map")) != h.md.name or pos is None or max(abs(pos[0] - tx), abs(pos[1] - ty)) > 3:
                continue
            on = False
            for when, value in tb.get("vis") or [(tb.get("t", 0), True)]:
                if when > t:
                    break
                on = value
            if on:
                h.dead.pop("mem", None)                    # está lá: daqui em diante vale o túmulo à vista
                return False
        return True

    def _read_tombs(self, c, h, mob, upto):
        """O túmulo do MVP à vista (testetumulo.rrf): ele está morto, morreu ali, e o clique no túmulo diz a hora. Com
        o tempo para renascer (o do mapa, ou o marcado no menu), a hora em que ele volta. O túmulo que some com quem
        grava perto e parado: ele renasceu."""
        base = self.base
        for aid, tb in list(getattr(c, "tombs", {}).items()):
            if map_key(tb.get("map")) != h.md.name or tb.get("t", 0) > upto:
                continue
            sig = (tb.get("died"), tb.get("gone"), tb.get("pos"))
            if self.tombs_done.get(aid) == sig:
                continue
            first = aid not in self.tombs_done
            self.tombs_done[aid] = sig
            gone = tb.get("gone")
            if gone is not None:
                if tomb_respawned(c, tb):
                    h.respawn(base + gone[0] / 1000.0)
                    h.tomb = None
                    self.events.append((base + gone[0] / 1000.0, "respawn", mob))
                continue
            seen = base + tb["t"] / 1000.0
            died = tomb_time(c, tb)
            mins = respawn_min(self.cfg, mob, h.md.name) if mob is not None else None
            was_dead = h.dead is not None
            if h.dead is not None and h.dead.get("src") == "espelho":
                pass                                       # o Espelho disse a hora exata de voltar
            elif died is None and h.dead is not None and h.dead["t"] <= seen:
                h.dead.pop("mem", None)                    # o túmulo lembrado está lá: a hora de antes vale
            elif died is not None:
                h.died(died, died + mins * 60 if mins else None, "túmulo")
            else:
                # sem o clique no túmulo a hora da morte não se sabe: ele morreu antes de o túmulo ser visto e volta
                # até a hora vista + o tempo do mapa + a janela (antes contava como morto na hora em que o túmulo foi
                # visto, e a volta saía cedo demais; o usuário, teste63: "Quando o usuário vê um corpo mas não clica
                # nele acontece um erro"). A tela pede o clique ou a hora digitada (no_time).
                h.died(seen, None, "túmulo")
                h.dead["no_time"] = True
                if mins:
                    h.dead["upto"] = seen + (mins + RESPAWN_WINDOW_MIN) * 60
            if tb.get("died"):
                h.dead["tomb_time"] = tb.get("died")
            h.tomb = tb.get("pos")
            if first:
                self.events.append((seen, "dead", mob))
                if not was_dead:                           # achou o corpo de um MVP que não se sabia morto
                    self.events.append((seen, "tomb", mob))

    def set_death_time(self, hh, mm):
        """A hora digitada do túmulo do MVP caçado no mapa de agora: o morto passa a ter a hora de voltar. True se
        mudou."""
        h = self.hunt()
        if h is None or h.dead is None or not h.targets:
            return False
        mob = next(iter(sorted(h.targets)))
        seen = h.dead.get("seen_at") or h.dead["t"]
        died = set_death_time(self.cfg, self.map, mob, hh, mm, seen)
        mins = respawn_min(self.cfg, mob, self.map)
        tomb = h.tomb
        h.died(died, died + mins * 60 if mins else None, "túmulo")
        h.dead["tomb_time"] = [hh, mm]
        h.tomb = tomb
        return True

    def summaries(self, now=None):
        """Os números de cada mapa desta caça (para o histórico): [dict]."""
        out = []
        for name, h in self.hunts.items():
            t_now = now if now is not None else (self.base + self.combat.now / 1000.0 if self.combat is not None
                                                 and self.base is not None else time.time())
            out.append(dict(map=name, targets=sorted(h.targets), status=h.status(t_now), seen=h.seen_share(),
                            teleports=h.teleports, mirror=h.mirror_uses, sightings=h.sightings,
                            first_seen=h.first_seen, started=h.started, time_on=h.time_on,
                            dead=dict(h.dead) if h.dead else None, jumps=h.jumps))
        return out


def tomb_respawned(c, tb):
    """O túmulo sumiu porque o MVP renasceu? O servidor tira o túmulo quando ele renasce, e some do mesmo jeito quando
    quem grava se afasta: vale se quem grava estava perto (dentro da tela, longe da beirada) e não tinha acabado de
    teleportar ou trocar de mapa (0198: o túmulo da Flor do Luar sumiu na janela de renascer dela)."""
    gone, pos = tb.get("gone"), tb.get("pos")
    if not gone or not pos:
        return False
    me = c.pos_at(c.me, gone[0])
    return (me is not None and max(abs(me[0] - pos[0]), abs(me[1] - pos[1])) <= VIEW - 2
            and not moved_near(c, gone[0]))


def tomb_time(c, tb):
    """A hora (s) da morte que o túmulo disse (hora e minuto, no dia da gravação; se passar da hora em que ele disse,
    foi no dia anterior), ou None."""
    hm = tb.get("died")
    if not hm:
        return None
    try:
        day = datetime.datetime(*c.session.recorded_at[:3])
    except (TypeError, ValueError, AttributeError):
        return None
    when = (day + datetime.timedelta(hours=hm[0], minutes=hm[1])).timestamp()
    said = (epoch(c) or when) + (tb.get("said") or tb.get("t") or 0) / 1000.0
    if when > said + 60:
        when -= 86400
    return when


def tomb_mob(tb, map_name):
    """Qual MVP o túmulo é: o nome que a conversa dele disse (\x1cBQ: a chave do nome), entre os chefes do mapa; sem a
    conversa, o MVP do mapa (quase todo mapa tem um só)."""
    found = map_bosses(map_name)
    key = tb.get("name")
    if key and len(found) > 1:
        try:
            import clientdata
            text = clientdata.NAMES.resolve(key)
        except Exception:  # noqa: BLE001 - sem o nome, o MVP do mapa
            text = None
        if text:
            for mob in found:
                if boss_name(mob) == text:
                    return mob
    return found[0] if found else None


def navi(map_name, x, y):
    """O comando do jogo que aponta o caminho até (x, y)."""
    return "/navi %s %d/%d" % (map_key(map_name), x, y)


# ------------------------------------------------------------------ o que se aprende: lugares e a lista do Spawn

def learn_spot(cfg, map_name, mob, x, y, mark=None):
    """Guarda onde o MVP foi achado (visto na tela, no Espelho, morto, o túmulo): as áreas preferidas dele pesam na
    chance a priori das próximas caças. `mark`: a mesma marca não conta duas vezes (o mesmo replay lido de novo)."""
    hs = settings(cfg)
    if mark is not None:
        if mark in hs["learned"]:
            return False
        hs["learned"].append(mark)
        del hs["learned"][:-LEARNED_MAX]
    lst = hs["spots"].setdefault("%s|%d" % (map_key(map_name), int(mob)), [])
    lst.append([int(x), int(y)])
    del lst[:-SPOTS_MAX]
    return True


def window(cfg, d):
    """(a partir de, até) quando o MVP morto `d` (da lista do Spawn) renasce, em segundos; None onde não se sabe."""
    until, died, seen = d.get("until"), d.get("died"), d.get("seen")
    mins = respawn_min(cfg, d.get("mob"), d.get("map"))
    if until is not None:
        return until, until + 60
    if died is not None and mins:
        return died + mins * 60, died + (mins + RESPAWN_WINDOW_MIN) * 60
    if seen is not None and mins:
        return None, seen + (mins + RESPAWN_WINDOW_MIN) * 60       # morreu antes de o túmulo ser visto
    return None, None


SRC_RANK = {"mirror": 3, "kill": 2, "tomb": 1}


def note_death(cfg, map_name, mob, seen, died=None, pos=None, src="tomb", until=None, now=None):
    """Um MVP morto visto (na tela, o túmulo, o Espelho): entra na lista do Spawn ou completa o que ela já tinha da
    mesma morte (a hora, o lugar, a hora de renascer). Uma morte que já renasceu há mais de 2 h (um replay velho
    aberto à mão) não entra. True se a lista mudou."""
    hs = settings(cfg)
    deaths = hs["deaths"]
    mp, mob = map_key(map_name), int(mob)
    key = "%s|%d" % (mp, mob)
    new = dict(map=mp, mob=mob, seen=seen, died=died, pos=list(pos) if pos else None, src=src, until=until, alive=None)
    now = time.time() if now is None else now
    hi = window(cfg, new)[1]
    if hi is not None and now - hi > 2 * 3600:
        return False
    old = deaths.get(key)
    if old is not None and old.get("alive") is None:
        ref = died if died is not None else seen
        old_ref = old.get("died") if old.get("died") is not None else old.get("seen")
        mins = respawn_min(cfg, mob, mp) or 180
        if old_ref is not None and abs(ref - old_ref) < mins * 60 and (died is None or old.get("died") is None
                                                                      or abs(died - old["died"]) < 120):
            changed = False
            for f, v in (("died", died), ("pos", new["pos"]), ("until", until)):
                if v is not None and old.get(f) is None:
                    old[f] = v
                    changed = True
            if seen < (old.get("seen") or seen):
                old["seen"] = seen
            if SRC_RANK.get(src, 0) > SRC_RANK.get(old.get("src"), 0):
                old["src"] = src
                changed = True
            return changed
    deaths[key] = new
    return True


def parse_clock(text):
    """(hora, minuto) de "23:45", "23h45", "2345", "23.45" ou "23 45"; None se não for uma hora."""
    import re
    m = re.match(r"^\s*(\d{1,2})\s*[:h.,\s]\s*(\d{2})\s*$", text or "") or re.match(r"^\s*(\d{2})(\d{2})\s*$", text or "")
    if not m:
        return None
    hh, mm = int(m.group(1)), int(m.group(2))
    return (hh, mm) if 0 <= hh <= 23 and 0 <= mm <= 59 else None


def clock_before(hh, mm, ref):
    """A hora (s) de hh:mm no dia de `ref` (s); se passar de `ref`, foi no dia anterior (como tomb_time)."""
    lt = time.localtime(ref)
    t = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, hh, mm, 0, 0, 0, -1))
    return t - 86400 if t > ref + 60 else t


def set_death_time(cfg, map_name, mob, hh, mm, seen):
    """A hora da morte que a pessoa leu no túmulo e digitou (o usuário, teste63: "Clique no túmulo para registrar ou
    informe manualmente"): entra na lista do Spawn no lugar do "sem a hora". `seen`: quando o túmulo foi visto (a hora
    digitada é dele ou do dia anterior). Devolve a hora da morte (s)."""
    died = clock_before(hh, mm, seen)
    key = "%s|%d" % (map_key(map_name), int(mob))
    d = settings(cfg)["deaths"].get(key)
    if d is not None and d.get("alive") is None:
        d["died"], d["manual"] = died, True
        if d.get("seen") is None or d["seen"] < died:
            d["seen"] = died
    else:
        note_death(cfg, map_name, mob, max(seen, died), died=died, src="tomb")
    return died


def note_alive(cfg, map_name, mob, t):
    """O MVP visto vivo (na tela, no Espelho) ou o túmulo dele sumiu perto: se a lista do Spawn o tinha morto antes,
    ele renasceu. True se a lista mudou."""
    d = settings(cfg)["deaths"].get("%s|%d" % (map_key(map_name), int(mob)))
    if d is None or d.get("alive") is not None:
        return False
    ref = d.get("died") if d.get("died") is not None else d.get("seen")
    if ref is None or t <= ref + 60:
        return False
    d["alive"] = t
    return True


def forget_death(cfg, key):
    return settings(cfg)["deaths"].pop(key, None) is not None


def expire_deaths(cfg, now):
    """Tira da lista o que já renasceu há tempo (visto vivo há 30 min, a janela fechou há 2 h, sem tempo há 6 h)."""
    deaths = settings(cfg)["deaths"]
    gone = []
    for key, d in deaths.items():
        lo, hi = window(cfg, d)
        ref = d.get("died") if d.get("died") is not None else d.get("seen") or 0
        if ((d.get("alive") is not None and now - d["alive"] > 1800) or (hi is not None and now - hi > 2 * 3600)
                or (hi is None and now - ref > 6 * 3600)):
            gone.append(key)
    for key in gone:
        del deaths[key]
    return bool(gone)


def spawn_rows(cfg, now):
    """As linhas da aba Spawn: [dict(key, map, mob, died, seen, lo, hi, state, alive, pos, src)], a próxima a renascer
    primeiro. state: "window" (pode ter renascido: dentro da janela), "wait" (renasce em…), "maybe" (sem a hora da
    morte: renasce até…), "unknown" (sem o tempo do mapa), "up" (a janela fechou: já renasceu), "alive" (visto vivo)."""
    out = []
    favs = set(settings(cfg)["favs"])
    for key, d in settings(cfg)["deaths"].items():
        lo, hi = window(cfg, d)
        if d.get("alive") is not None:
            state = "alive"
        elif hi is not None and now > hi:
            state = "up"
        elif lo is not None and now >= lo:
            state = "window"
        elif lo is not None:
            state = "wait"
        elif hi is not None:
            state = "maybe"
        else:
            state = "unknown"
        out.append(dict(key=key, map=d.get("map"), mob=d.get("mob"), died=d.get("died"), seen=d.get("seen"), lo=lo,
                        hi=hi, state=state, alive=d.get("alive"), pos=d.get("pos"), src=d.get("src"),
                        fav=key in favs))
    # os que vêm logo no topo (o usuário, teste62: "uma lista de mvps com contagem regressiva. Os que virão em breve no
    # topo"): os já na janela, depois pela hora de renascer; os sem tempo, os que já renasceram e os vistos vivos no fim
    def order(r):
        st = r["state"]
        if st in ("window", "wait"):
            return 0, r["lo"]
        if st == "maybe":
            return 0, r["hi"]
        if st == "unknown":
            return 1, -(r["died"] or r["seen"] or 0)
        if st == "up":
            return 2, -(r["hi"] or 0)
        return 3, -(r["alive"] or 0)
    out.sort(key=lambda r: (0 if r["fav"] else 1,) + order(r))       # os favoritos antes (como nos Drops)
    return out


# Favoritos e avisos da aba Spawn (o usuário, teste62: "Ainda na spawn permita marcar um mvp como favorito e adicionar
# um som quando tiver próximo. Mesmo padrão de tantos outros sistemas do programa"): a estrela, como nos Drops; o som N
# minutos antes de a janela de renascer abrir, como o "antes de acabar" dos efeitos acompanhados
SPAWN_ALERT_CHOICES = (1, 2, 5, 10, 15)


def toggle_fav(cfg, key):
    """Marca ou desmarca o MVP ("mapa|monstro") como favorito. True se ficou favorito."""
    favs = settings(cfg)["favs"]
    if key in favs:
        favs.remove(key)
        return False
    favs.append(key)
    return True


def spawn_alert(cfg, key):
    """O aviso do MVP: dict(min, snd, tone), ou None (sem aviso)."""
    a = settings(cfg)["spawn_alerts"].get(key)
    if not isinstance(a, dict):
        return None
    try:
        mins = int(a.get("min") or 0)
    except (TypeError, ValueError):
        mins = 0
    if mins <= 0:
        return None
    import sounds
    snd = a.get("snd") if sounds.valid(a.get("snd")) else sounds.DEFAULT
    return dict(min=mins, snd=snd, tone=a.get("tone") or "medio")


def set_spawn_alert(cfg, key, mins=None, snd=None):
    """Liga (N min antes), desliga (0) ou troca o som do aviso do MVP."""
    al = settings(cfg)["spawn_alerts"]
    a = dict(al.get(key)) if isinstance(al.get(key), dict) else {}
    if mins is not None and mins <= 0:
        al.pop(key, None)
        return
    if mins is not None:
        a["min"] = int(mins)
    if snd is not None:
        a["snd"] = snd
    a.setdefault("min", 5)
    al[key] = a


def due_alerts(cfg, now):
    """Os avisos que tocam agora: [(linha do Spawn, aviso)] dos MVPs com aviso cuja janela de renascer abre em até N
    min (ou já abriu e não fechou). Cada morte avisa uma vez (fica marcado nela)."""
    out = []
    deaths = settings(cfg)["deaths"]
    for r in spawn_rows(cfg, now):
        if r["lo"] is None or r["state"] not in ("wait", "window"):
            continue
        a = spawn_alert(cfg, r["key"])
        d = deaths.get(r["key"])
        if a is None or d is None or d.get("alerted") == r["lo"]:
            continue
        if r["lo"] - a["min"] * 60 <= now <= (r["hi"] or r["lo"]):
            d["alerted"] = r["lo"]
            out.append((r, a))
    return out


def recording_mark(c):
    """A gravação nas marcas do que já foi aprendido: o arquivo e a hora em que ela começou."""
    import os
    s = c.session
    return "%s|%s" % (os.path.basename(getattr(c, "path", None) or "?"),
                      "-".join(str(v) for v in (getattr(s, "recorded_at", None) or ())[:6]))


class Tracker:
    """Lê, de toda gravação (com ou sem o modo caça), os MVPs mortos e os vivos (o usuário, teste62: "Tem que ter uma
    aba spawn ao lado de só andando. Ela recorda os mvps que eu matei ou vi o tumulo e diz quando eles vão nascer
    novamente. Também com o /where para o túmulo"): a morte na tela, o túmulo (com a hora, se a pessoa clicou nele), o
    Espelho (morto e quanto falta); o MVP visto vivo e o túmulo que some perto (renasceu). Guarda também onde cada MVP
    foi achado (os lugares da chance a priori da caça)."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.c = None
        self.base = None
        self.sight_i, self.out_i, self.tombs, self.seen_aids = {}, {}, {}, set()
        self.info_i = 0
        self.expired_at = 0.0

    def step(self, c, now=None):
        """Lê o que há de novo na gravação `c`. True se a lista do Spawn (ou os lugares) mudou."""
        if c is None:
            return False
        if c is not self.c:
            self.c, self.base = c, epoch(c)
            self.sight_i, self.out_i, self.tombs, self.seen_aids = {}, {}, {}, set()
            self.info_i = 0
        if self.base is None:
            return False
        now = time.time() if now is None else now
        base, cfg, changed = self.base, self.cfg, False
        mark = recording_mark(c)
        for aid, log in c.sight.items():
            e = c.entities.get(aid)
            if e is None or e.kind != "mob" or not c.is_mvp(aid):
                continue
            i = self.sight_i.get(aid, 0)
            while i < len(log):
                t, on = log[i]
                i += 1
                if on:
                    mp = map_at(c, t)
                    changed |= note_alive(cfg, mp, e.job, base + t / 1000.0)
                    if aid not in self.seen_aids:
                        self.seen_aids.add(aid)
                        p = c.pos_at(aid, t)
                        if p is not None:
                            changed |= learn_spot(cfg, mp, e.job, p[0], p[1], "%s|%d|v" % (mark, aid))
            self.sight_i[aid] = i
            outs = c.sight_out.get(aid) or []
            j = self.out_i.get(aid, 0)
            while j < len(outs):
                t, kind = outs[j]
                j += 1
                if kind == 1:
                    mp, ta = map_at(c, t), base + t / 1000.0
                    p = c.pos_at(aid, t)
                    changed |= note_death(cfg, mp, e.job, ta, died=ta, pos=p, src="kill", now=now)
            self.out_i[aid] = j
        for aid, tb in list(getattr(c, "tombs", {}).items()):
            sig = (tb.get("died"), tb.get("gone"), tb.get("pos"), tb.get("name"))
            if self.tombs.get(aid) == sig:
                continue
            self.tombs[aid] = sig
            mp = map_key(tb.get("map"))
            mob = tomb_mob(tb, mp)
            if mob is None:
                continue
            gone = tb.get("gone")
            if gone is not None:
                if tomb_respawned(c, tb):
                    changed |= note_alive(cfg, mp, mob, base + gone[0] / 1000.0)
                continue
            changed |= note_death(cfg, mp, mob, base + tb["t"] / 1000.0, died=tomb_time(c, tb), pos=tb.get("pos"),
                                  src="tomb", now=now)
            if tb.get("pos"):
                changed |= learn_spot(cfg, mp, mob, tb["pos"][0], tb["pos"][1], "%s|%d|t" % (mark, aid))
        while self.info_i < len(c.boss_info):
            t, kind, x, y, times, _raw = c.boss_info[self.info_i]
            self.info_i += 1
            mp, ta = map_at(c, t), base + t / 1000.0
            found = map_bosses(mp)
            if not found:
                continue
            mob = found[0]
            if kind == 3:
                left = max(0, times[0]) * 60 + max(0, times[1])
                changed |= note_death(cfg, mp, mob, ta, until=ta + left * 60 if left else None, src="mirror", now=now)
            elif kind in (1, 2):
                changed |= note_alive(cfg, mp, mob, ta)
                if kind == 2:
                    changed |= learn_spot(cfg, mp, mob, x, y, "%s|%d|e" % (mark, int(t)))
        if now - self.expired_at > 60:
            self.expired_at = now
            changed |= expire_deaths(cfg, now)
        return changed
