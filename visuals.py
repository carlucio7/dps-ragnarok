# -*- coding: utf-8 -*-
"""Simulador de visuais: o catálogo de chapéus e capas do jogo instalado e as contas do "look".

Tudo vem do próprio jogo de quem usa: a lista de itens (System\\iteminfo_new.lub) diz o nome, o desenho (ClassNum)
e onde cada item equipa; as tabelas do data.grf dizem qual sprite é cada desenho. Visual novo que a Gravity põe no
jogo aparece aqui sozinho, sem atualizar o programa.
"""

import re
import unicodedata

# as quatro posições de visual, na ordem da tela: (chave do look, nome)
SLOTS = (("top", "Topo"), ("mid", "Meio"), ("low", "Baixo"), ("robe", "Capa"))
LETTER = {"top": "t", "mid": "m", "low": "l", "robe": "r"}
LOOK_KEYS = ("job", "sex", "hair", "hair_color", "cloth_color", "top", "mid", "low", "robe", "weapon", "shield",
             "option")
DEFAULT_LOOK = dict(job=0, sex=1, hair=1, hair_color=0, cloth_color=0, top=0, mid=0, low=0, robe=0, weapon=0,
                    shield=0, option=0, effects=[])
MAX_RESULTS = 300             # a lista de cada posição mostra no máximo isto (o resto aparece ao digitar)
MAX_EFFECTS = 3               # efeitos ligados ao mesmo tempo (no jogo é uma pedra por posição)
SHRINK = "miniatura"          # efeito sem arquivo: o personagem fica com metade do tamanho
PALE = "palidez"              # efeito sem arquivo: o personagem fica esbranquiçado
SHADOW = "sombra"             # efeito sem arquivo: uma cópia escura do personagem atrás dele, para cima e à direita
SPECIAL = (SHRINK, PALE, SHADOW)
# Pedras Gráficas: o jogo não diz qual efeito cada pedra liga (isso fica no servidor). Esta ligação veio do
# simulador do LATAM Tools (github.com/adsonpleal/latamvisuais, licença MIT): item da pedra -> efeito de chapéu
# (o nome do arquivo .str) ou SHRINK. As pedras que não estão aqui ainda não têm efeito conhecido.
# Fantasmas é o efeito do Banishing Buster e Dragão Alado o mesmo dragão do Kung Fu Panda em azul (dito por quem
# joga, 2026-11-15; os dois conferem com os GIFs do jogo). Ventania é o efeito C_FH_Lostwing (dito por quem joga,
# 2026-12-10).
STONES = {25058: "ljosalfar", 25059: "rl_banishing_buster", 25138: SHRINK, 25205: SHRINK, 25226: "waterfield2",
          25224: PALE, 25177: SHADOW, 25225: "red_wave", 25136: "blue_wave",
          1000319: "blessing_of_angels", 1000345: "time_accessory", 1000365: "magical_feather",
          1000875: "valhalla_idol", 1001069: "flowersmoke", 1001175: "c_romance_rose_tw", 1001252: "resonatetaego",
          1002193: "ros_bluespirit", 1002194: "ros_redspirit", 1002293: "c_fh_lostwing",
          1002585: "digital_space"}
# Pedras de Pegada (vão na capa): item da pedra -> pegada da tabela do jogo (streffect.Footprints). As seis
# primeiras vêm do simulador do LATAM Tools (github.com/adsonpleal/latamvisuais, licença MIT); ROStars e Estrela Azul
# foram ligadas aqui pelo nome dos arquivos do jogo (victory2025 e bluestar), sem conferir com o jogo.
FOOT_STONES = {1001907: "dumpling", 1001908: "panda_basic", 1001909: "panda_color", 1002239: "dragon_face_2d",
               1002240: "dragon_face_3d", 1002642: "phoenix", 1002286: "victory2025", 1002623: "bluestar"}
# A ordem de chegada dos visuais. O jogo não guarda quando cada item entrou (a lista vem em ordem de número), então
# o programa anota o dia em que viu cada visual pela primeira vez (ARRIVALS_FILE, ao lado da configuração). Para
# quem instala agora, a semente: o que entrou na lista do jogo do LATAM em cada data conhecida.
ARRIVALS_FILE = "visuais_vistos.json"
ARRIVED = {"2026-12-10": (
    5914, 19178, 19688, 20040, 20198, 20439, 20607, 20613, 20616, 31088, 31305, 31388, 31407, 31618, 31669,
    31720, 31922, 400103, 400167, 400182, 400259, 400377, 400379, 400381, 401295, 401303, 410312, 410795, 410796,
    420034, 420035, 420151, 420320, 440006, 440009, 480450, 480487,)}
_POS = re.compile(r"(?i)^\s*(?:Equipa em|Equipado em|Posição)\s*:\s*(.+)$")
_COLOR = re.compile(r"\^[0-9a-fA-F]{6}")
_WORDS = (("t", ("topo", "superior")), ("m", ("meio",)), ("l", ("baixo",)), ("r", ("capa",)))


# Visuais só de efeito cujo nome interno não diz o efeito (vem em coreano): nome interno do item -> efeito.
# "[Visual] Fúria dos Shuras" usa o mesmo efeito da pedra Raios Vermelhos (dito por quem joga, 2026-11-15).
# Os outros (2026-12-10): pelo nome oficial do item no servidor, que é o do efeito (Borboletas Douradas =
# C_Flutter_Butterfly, Brilho do Sol = C_Glow_Of_New_Year...). Os três últimos são por semelhança: o nome oficial
# (C_Music_Decoration, C_Maple_Which_Falls, C_Teaparty_Wonderland) não bate letra por letra com o do efeito.
RESOURCE_FX = {"C홍염의폭렬파동": "red_wave", "C나비의날갯짓": "flutter_butterfly",
               "C흩날리는천사의날개": "angel_fluttering", "달과별의장식": "c_moonstar_accessory",
               "마력의별": "magic_star_tw", "눈의선물": "gift_of_snow", "시간의장식": "c_time_accessory",
               "흩날리는벚꽃": "blossom_fluttering", "새해의빛": "glow_of_new_year",
               "C흩날리는깃털": "feather_fluttering", "C꽃의왈츠": "floral_waltz", "C골드샤워": "gold_shower",
               "음계의오오라": "decoration_of_music", "흩날리는낙엽": "maple_falls",
               "Teaparty_Wonderland": "alice_tea"}
# O "desenho" de um visual só de efeito que não tem sprite: FX_VIEW + número do item (o mesmo de sprites.FX_VIEW).
FX_VIEW = 10000000


def fx_key(text):
    """Nome interno de um item ou de um efeito reduzido ao que os dois têm em comum ("C_Snow_Powder" e
    "HAT_EF_SNOW_POWDER" -> "snowpowder")."""
    text = re.sub(r"[^a-z0-9]", "", (text or "").lower())
    for cut in ("hatef", "effect"):
        text = text.replace(cut, "")
    return text[1:] if text.startswith("c") and len(text) > 5 else text


def fx_links(items, art, table):
    """O efeito de cada visual "só de efeito" (`items`, a lista do jogo): {item: nome do efeito}. `art`: o nome
    interno de cada item; `table`: a tabela de efeitos ({nome: {"file": arquivo}}). O nome interno casa com o nome
    do efeito, com o do arquivo dele ou, por último, com o da pasta dele ("C_Rotating_Gears\\gearwheel.str"); os que
    vêm em coreano, por RESOURCE_FX."""
    keys = {}
    for name, entry in table.items():
        parts = (entry.get("file") or "").split("\\")
        folder = parts[0] if len(parts) > 1 else ""
        if folder.lower().startswith("efst_"):
            folder = folder[5:]
        if fx_key(folder):
            keys.setdefault("pasta:" + fx_key(folder), name)
        keys[fx_key(name)] = name
    for name, entry in table.items():
        base = fx_key((entry.get("file") or "").rsplit("\\", 1)[-1].rsplit(".", 1)[0])
        if base:
            keys[base] = name
    out = {}
    for item in items:
        res = art.get(item)
        key = fx_key(res)
        name = RESOURCE_FX.get(res) or (keys.get(key) or keys.get("pasta:" + key) if key else None)
        if name in table:
            out[item] = name
    return out


def slots_of(tbl):
    """{item: letras das posições} dos itens do jogo que equipam na cabeça ou nas costas: t topo, m meio, l baixo,
    r capa ("Equipa em: Topo e Meio" -> "tm"). `tbl`: a tabela do iteminfo. Entram também os de ClassNum 0: muitos
    visuais novos vêm assim e o desenho deles sai do nome do recurso (Catalog); os que não têm desenho nenhum
    (uma capa comum) ficam de fora lá."""
    out = {}
    for item, info in tbl.items():
        if not isinstance(item, int) or not isinstance(info, dict):
            continue
        desc = info.get("identifiedDescriptionName") or {}
        where = None
        for k in sorted(k for k in desc if isinstance(k, int)):
            if isinstance(desc[k], str):
                m = _POS.match(_COLOR.sub("", desc[k]).strip())
                if m:
                    where = m.group(1).lower()
                    break
        if not where:
            continue
        letters = "".join(letter for letter, words in _WORDS if any(w in where for w in words))
        if letters:
            out[item] = letters
    return out


def fold(text):
    """Texto para comparar na busca: minúsculas e sem acento ("Chapéu" acha "chapeu")."""
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in text if not unicodedata.combining(ch)).casefold()


def arrivals(items, saved, day):
    """O registro de chegada posto em dia: ({item: "AAAA-MM-DD" ou "" (já estava antes do registro)}, mudou?).
    `items`: os visuais que o catálogo mostra agora; `saved`: o que estava no arquivo (ou None, na primeira vez:
    aí vale a semente ARRIVED); `day`: a data do arquivo do jogo, que os visuais vistos pela primeira vez ganham."""
    known, first = {}, True
    if isinstance(saved, dict) and isinstance(saved.get("items"), dict):
        first = False
        for k, v in saved["items"].items():
            try:
                known[int(k)] = str(v)
            except (TypeError, ValueError):
                pass
    seed = {i: d for d, ids in ARRIVED.items() for i in ids}
    changed = first
    for i in items:
        if i not in known:
            known[i] = seed.get(i, "") if first else (seed.get(i) or day)
            changed = True
    return known, changed


class Catalog:
    """Os itens de cada posição: {chave: [(nome para busca, nome, item, desenho)]} em ordem de nome.

    O desenho de um item é o ClassNum dele quando a tabela da posição o conhece; senão, o que tiver o nome do recurso
    do item (`art`): os visuais novos vêm com ClassNum 0 e só o nome liga o item ao sprite (o ragassets do LATAM
    Tools, licença MIT, recupera 232 assim). Quando o nome só existe na tabela do OUTRO tipo (uma "Capa" desenhada
    como chapéu, um "Baixo" desenhado como capa), o desenho vai com o número negativo e o guarda-roupa lê da outra
    tabela. `has(chave, desenho)`: a arte existe no data.grf? Sem ela o item fica de fora (o jogo às vezes nomeia
    o visual um patch antes de trazer o sprite) e entra na conta de `no_art`.

    `fx` ({item: efeito}, de fx_links): os visuais só de efeito. O que não tem desenho entra com o "desenho"
    FX_VIEW + item (nada a desenhar: a célula mostra o ícone), e `effect_of` diz o efeito de quem está vestido."""

    def __init__(self, slots, classnum, acc, robe, name_of, art=None, has=None, fx=None):
        self.letters = dict(slots)    # item -> letras das posições que ele ocupa ("tm" = topo e meio)
        self.rows = {key: [] for key, _n in SLOTS}
        self.arrived, self.latest = {}, ""      # item -> dia em que chegou; o dia da última leva
        self.no_art = []              # itens com nome e posição cujo desenho ainda não veio no data.grf
        self.fx = {}                  # (posição, desenho) -> efeito do visual só de efeito que usa esse desenho
        art, fx = art or {}, fx or {}
        acc_by = {name.lstrip("_").lower(): view for view, name in sorted(acc.items(), reverse=True)}
        robe_by = {name.lower(): view for view, name in sorted(robe.items(), reverse=True)}
        for item, letters in slots.items():
            num = classnum.get(item)
            res = (art.get(item) or "").lower()
            # o nome do recurso só existe numa das tabelas: é nela que o desenho mora, diga o que disser a posição
            other = "hat" if res in acc_by and res not in robe_by else "robe" if res in robe_by and res not in acc_by else None
            name, lacks = None, False
            for key, _n in SLOTS:
                if LETTER[key] not in letters:
                    continue
                kind = "robe" if key == "robe" else "hat"
                if other and other != kind:
                    view = -(acc_by[res] if other == "hat" else robe_by[res])
                elif kind == "robe":
                    view = num if num in robe else robe_by.get(res)
                else:
                    view = num if num in acc else acc_by.get(res)
                if not view or (has is not None and not has(key, view)):
                    if item in fx:                 # só de efeito, sem sprite: o efeito é o visual inteiro
                        view = FX_VIEW + item
                    else:
                        lacks = lacks or bool(view)
                        continue
                if item in fx:
                    self.fx[(key, view)] = fx[item]
                name = name or name_of(item)
                self.rows[key].append((fold(name), name, item, view))
            if lacks and name is None:
                self.no_art.append(item)
        for rows in self.rows.values():
            rows.sort()

    def items(self):
        """Todos os itens que o catálogo mostra."""
        return {r[2] for rows in self.rows.values() for r in rows}

    def set_arrived(self, arrived):
        """Recebe o registro de chegada ({item: dia}); `latest` fica com o dia da leva mais nova que está à vista."""
        mine = self.items()
        self.arrived = {i: d for i, d in arrived.items() if i in mine}
        self.latest = max(self.arrived.values(), default="")

    def is_new(self, item):
        """O item chegou na leva mais recente?"""
        return bool(self.latest) and self.arrived.get(item) == self.latest

    def effect_of(self, key, view):
        """O efeito que o visual desta posição mostra (ele é só de efeito), ou None."""
        return self.fx.get((key, view)) if view else None

    def search(self, key, text="", limit=MAX_RESULTS, newest=False):
        """Itens da posição cujo nome tem todas as palavras de `text` (sem ligar para acento e maiúsculas), em ordem
        de nome ou, com `newest`, dos que chegaram por último para os mais antigos (os sem data, que já estavam
        antes do registro, vão do número de item maior para o menor)."""
        words = fold(text).split()
        rows = self.rows.get(key, ())
        if words:
            rows = [r for r in rows if all(w in r[0] for w in words)]
        if newest:
            rows = sorted(rows, key=lambda r: (self.arrived.get(r[2], ""), r[2]), reverse=True)
        return [(name, item, view) for _f, name, item, view in rows[:limit]]

    def count(self, key, text=""):
        words = fold(text).split()
        rows = self.rows.get(key, ())
        return sum(1 for r in rows if all(w in r[0] for w in words)) if words else len(rows)

    def name_of_view(self, key, view, item=None):
        """Nome para mostrar do que está na posição: o do item escolhido ou o primeiro item com esse desenho."""
        if not view:
            return None
        rows = self.rows.get(key, ())
        hit = next((r for r in rows if r[2] == item and r[3] == view), None) if item else None
        hit = hit or next((r for r in rows if r[3] == view), None)
        return hit[1] if hit else None


def wear(look, items, held, key, row, letters=""):
    """Veste (ou tira, com row None) um item na posição `key`. row = (nome, item, desenho); `letters` = as posições
    que o item ocupa. Um visual de duas ou três posições (Topo e Meio...) ocupa todas: o desenho fica na primeira e
    as outras ficam presas a ele (held[posição] = (item, desenho, nome)); pôr outra coisa numa delas, ou tirar,
    solta o visual inteiro. Mexe em look, items e held; devolve as posições que mudaram."""
    changed = set()

    def release(k):
        hit = held.get(k)
        for k2 in ([s for s, h in held.items() if h[0] == hit[0]] if hit else [k]):
            look[k2] = 0
            items[k2] = None
            held.pop(k2, None)
            changed.add(k2)

    release(key)
    if row:
        name, item, view = row
        keys = [k for k, _n in SLOTS if k != "robe" and LETTER[k] in (letters or "")]
        if key == "robe" or key not in keys:
            keys = [key]
        for k in keys:
            release(k)
        look[keys[0]] = view
        items[keys[0]] = item
        if len(keys) > 1:
            for k in keys:
                held[k] = (item, view, name)
    return changed


TINY_ICON = 8                 # ícone cuja parte desenhada tem até isto num dos lados mal dá para reconhecer


def tiny_icon(w, h, px):
    """O ícone é minúsculo (ou vazio)? px = [(r, g, b, a)] de um ícone w x h."""
    xs = [i % w for i, p in enumerate(px) if p[3]]
    if not xs:
        return True
    ys = [i // w for i, p in enumerate(px) if p[3]]
    return max(xs) - min(xs) + 1 <= TINY_ICON or max(ys) - min(ys) + 1 <= TINY_ICON


def clean(look):
    """Um look só com as chaves conhecidas e números inteiros (o que vem da configuração pode ter qualquer coisa)."""
    out = dict(DEFAULT_LOOK)
    for k in LOOK_KEYS:
        v = (look or {}).get(k)
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            continue
        out[k] = int(v)
    out["hair"] = max(1, out["hair"])
    effects = (look or {}).get("effects")
    out["effects"] = [str(e) for e in effects if isinstance(e, str)][:MAX_EFFECTS] if isinstance(effects, list) else []
    return out


UNDO_MAX = 50                 # passos que o Desfazer guarda


class History:
    """O Desfazer da aba Visuais: o estado do look depois de cada passo; num passo novo, o de antes vai para a
    pilha (até UNDO_MAX). Os estados são guardados como vieram (quem chama passa cópias)."""

    def __init__(self):
        self.past, self.now = [], None

    def reset(self, state):
        """O look mudou sozinho (outro replay aberto): recomeça daqui, sem nada para desfazer."""
        self.past, self.now = [], state

    def record(self, state):
        """Depois de um passo: o estado anterior vai para a pilha (se algo mudou de fato)."""
        if self.now is not None and state != self.now:
            self.past = (self.past + [self.now])[-UNDO_MAX:]
        self.now = state

    def undo(self):
        """O estado anterior (que passa a ser o atual), ou None se não há o que desfazer."""
        if not self.past:
            return None
        self.now = self.past.pop()
        return self.now

    def can_undo(self):
        return bool(self.past)


def saved_looks(cfg):
    """{nome: look} dos looks guardados (cfg "looks"), já limpos."""
    return {str(name): clean(look) for name, look in ((cfg or {}).get("looks") or {}).items()
            if isinstance(look, dict)}
