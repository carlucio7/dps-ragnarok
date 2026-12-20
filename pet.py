# -*- coding: utf-8 -*-
"""O mascote de quem joga: a lógica do modo Mascote do widget (o usuário, 2026-12-06: "Imagine um modo tamagochi. O
sprite animado do mascote surgiria na tela do widget e várias informações seriam mostradas sobre ele. Tais quais: Fome,
Lealdade (com o número), um cronômetro para a próxima alimentação, alertas sonoros, o tempo estimado para a próxima
lealdade e o que mais for possível adicionar"). Sem Tk: o desenho fica no ui_pet.

Três partes:

- Tracker: lê os três pacotes do mascote (a ficha 0x01a2, a alimentação 0x01a3 e os avisos 0x01a4) e guarda o estado
  (fome, lealdade, nível), cada ponto de fome que caiu, cada alimentação com o que ela rendeu e cada mudança de
  lealdade com o motivo. Só o dono recebe esses números.
- As regras: o que foi medido no LATAM em 513 gravações e nos testes ao vivo de 2026-12-06 (todos em mascotes
  evoluídos, 9 espécies): a fome cai 1 ponto a cada 60 s, só com o personagem no jogo e o mascote fora do ovo; o
  relógio recomeça a cada carga (entrada no jogo, mapa novo, saída do ovo) e não na alimentação; alimentar enche a fome
  até 100; +1 de lealdade com fome 75 ou menos (a automática dispara na fome 25); alimentar Satisfeito (76 a 90) não
  rende nada; -1 a cada morte do dono. As faixas (Faminto/Fome/Nenhuma/Satisfeito/Cheio e Baixíssima/Baixa/Nenhuma/
  Normal/Alta) são as do cliente. O que muda de espécie para espécie (o intervalo da fome, o ganho por alimentação)
  o próprio programa mede e guarda (learn): quem tem um mascote que ninguém mediu não precisa testar nada.
- Client: as tabelas do próprio jogo (petinfo.lub no data.grf, PetEvolutionCln.lub e a lista de itens): a comida, o
  ovo, os bônus de cada faixa de lealdade (a descrição do ovo), a evolução, quem se alimenta sozinho e as falas.

E, para quem joga com mais de um jogo aberto, Peers: um leitor leve que acompanha o mascote e a bolsa das outras
gravações sendo escritas ao mesmo tempo (o widget segue uma só por inteiro).
"""
import datetime
import os
import re
import struct
import threading
import time

import i18n
import multi
import rrf
from i18n import _

P_INFO = 0x01A2               # ZC_PROPERTY_PET (37 bytes): a ficha
P_FEED = 0x01A3               # ZC_FEED_PET (7): resultado e item da alimentação
P_STATE = 0x01A4              # ZC_CHANGESTATE_PET (11): tipo, número do mascote na tela, valor
PACKETS = rrf.PET_PACKETS
ST_LOAD, ST_LOYALTY, ST_HUNGER = 0, 1, 2
CT_PET = 9                    # o retrato do mascote no cabeçalho das gravações do jogo

TICK_MS = 60000               # a fome cai 1 ponto a cada 60 s (as 9 espécies medidas)
FULL = 100                    # alimentar enche até aqui
FEED_MAX = 75                 # com a fome até aqui a alimentação rende lealdade
AUTO_AT = 25                  # a alimentação automática dispara aqui
SAT_MAX = 90                  # 76 a 90: Satisfeito (alimentar não rende nada); acima: Cheio (perde lealdade)
MAX_LOYALTY = 1000
NEAR_MS = 1500                # os avisos de uma alimentação chegam juntos
DEATH_MS = 2500               # a lealdade que cai junto com a morte do dono
QUIET_MS = 3 * TICK_MS + 20000   # sem um ponto de fome por este tempo: o mascote voltou para o ovo (ou o jogo parou)

# as faixas, do cliente (msgstringtable 667-675): (a partir de, chave)
HUNGER_BANDS = ((91, "full"), (76, "sat"), (26, "ok"), (11, "hungry"), (0, "starving"))
LOYALTY_BANDS = ((910, "high"), (750, "normal"), (250, "none"), (100, "low"), (0, "lowest"))
BAND_NAMES = {
    "pt": {"full": "Cheio", "sat": "Satisfeito", "ok": "Nenhuma", "hungry": "Fome", "starving": "Faminto",
           "high": "Alta", "normal": "Normal", "none": "Nenhuma", "low": "Baixa", "lowest": "Baixíssima"},
    "en": {"full": "Stuffed", "sat": "Satisfied", "ok": "Neutral", "hungry": "Hungry", "starving": "Very Hungry",
           "high": "Loyal", "normal": "Cordial", "none": "Neutral", "low": "Shy", "lowest": "Awkward"},
    "es": {"full": "Lleno", "sat": "Satisfecho", "ok": "Neutral", "hungry": "Hambriento", "starving": "Muy hambriento",
           "high": "Leal", "normal": "Cordial", "none": "Neutral", "low": "Tímido", "lowest": "Incómodo"},
}
# os acontecimentos que podem tocar um som: (chave, rótulo, som padrão). Todos nascem sem som (a regra do usuário,
# 2026-11-28: "Vamos deixar apenas o mínimo necessário com som por default"); o aviso na tela não depende do som
# ...menos a pouca comida na bolsa, que o usuário pediu ligada (2026-12-06: "Acho que podemos por um alerta por padrão
# para menos de 20 comidas no inventário. Um bip bip e um letreiro em vermelho passando")
LOW_FOOD = 20
EVENTS = [("lowfood", "Pouca comida na bolsa (menos de 20)", ("bipe2", "medio")),
          ("ready", "Já dá para alimentar (a fome chegou a 75)", None),
          ("hungry", "Com fome (abaixo de 25: a alimentação automática não veio)", None),
          ("nofood", "A alimentação falhou (sem comida)", None),
          ("fed", "Foi alimentado", None),
          ("tier", "A lealdade mudou de faixa", None),
          ("lost", "Perdeu lealdade", None)]
EVENT_FRESH_S = 15.0          # só toca o que acabou de acontecer (o que a leitura alcança atrasada fica quieto)
HIST_MAX = 400                # pontos guardados da lealdade de cada mascote
PETS_MAX = 40                 # mascotes guardados


def band(value, bands):
    """A chave da faixa de um número (fome ou lealdade), ou None."""
    if value is None:
        return None
    for start, key in bands:
        if value >= start:
            return key
    return bands[-1][1]


def band_name(key):
    return BAND_NAMES.get(i18n.LANG, BAND_NAMES["pt"]).get(key, "") if key else ""


def hunger_name(value):
    return band_name(band(value, HUNGER_BANDS))


def loyalty_name(value):
    return band_name(band(value, LOYALTY_BANDS))


def next_tier(loyalty):
    """(a partir de, chave) da faixa de lealdade seguinte, ou None na mais alta."""
    if loyalty is None:
        return None
    up = [(start, key) for start, key in LOYALTY_BANDS if start > loyalty]
    return up[-1] if up else None


def nick(name, renamed=True):
    """O apelido que o dono deu ao mascote; "" sem apelido. Sem apelido o servidor manda no lugar do nome um código
    entre dois bytes 0x1C (1C h Z E B 1C), que o cliente troca pelo nome da espécie (o usuário, 2026-12-06: "aqueles
    códigos indicam que o pet não tem apelido... O nome do pet padrão. Seria Cavaleiro do Abismo e Cavaleiro Branco")."""
    if not renamed or not name or "\x1c" in name:
        return ""
    return name


def parse_info(d):
    """0x01a2: (nome, já renomeado, nível, fome, lealdade, acessório, classe) ou None."""
    if len(d) < 37:
        return None
    renamed, level, hunger, loyalty, acc, cls = struct.unpack_from("<bhhhhh", d, 26)
    return rrf.decode_name(d[2:26]), bool(renamed), level, hunger, loyalty, acc, cls


def at_start(header, buf):
    """O mascote no começo de uma gravação do jogo (o retrato do cabeçalho): dict(name, cls, level, hunger, loyalty)
    ou None sem mascote fora do ovo."""
    try:
        ch = dict(header.container_chunks(buf, CT_PET))
    except Exception:  # noqa: BLE001 - cabeçalho estranho: fica sem o retrato
        return None

    def num(cid):
        raw = ch.get(cid, b"")
        return struct.unpack_from("<i", raw)[0] if len(raw) >= 4 else None
    cls = num(5305)
    if not num(5301) or cls is None or cls <= 0:
        return None
    hunger, loyalty = num(5307), num(5308)
    if hunger is None or loyalty is None or not (0 <= hunger <= FULL and 0 <= loyalty <= MAX_LOYALTY):
        return None
    return dict(name=rrf.decode_name(ch.get(5303, b"")), cls=cls, level=num(5306), hunger=hunger, loyalty=loyalty)


class Tracker:
    """O mascote de uma gravação. Tempos em ms da gravação."""

    def __init__(self):
        self.rev = 0                  # muda a cada novidade (a tela e o que se guarda acompanham)
        self.name = ""
        self.renamed = False
        self.cls = None               # a espécie (id do monstro)
        self.level = None
        self.hunger = None
        self.loyalty = None
        self.acc = 0
        self.adopted = False          # a espécie veio do que estava guardado (sessão pega no meio, sem a ficha)
        self.loyalty_saved = False    # a lealdade também (até o primeiro aviso ou a ficha: não serve de "antes")
        self.gid = None               # o número dele na tela (muda a cada carga)
        self.info_at = None           # a última ficha
        self.loaded_at = None         # a última carga: o relógio da fome recomeça nela
        self.tick_at = None           # o último ponto de fome que caiu
        self.signal_at = None         # o último sinal de que ele está fora do ovo
        self.ticks = []               # o instante de cada ponto de fome que caiu
        self.feeds = []               # dict(t, ok, item, before, after, loyal0, loyal1, auto)
        self.changes = []             # dict(t, old, new, fed): a lealdade mudou
        self.owner_deaths = []
        self.events = []              # (t, chave do acontecimento, extra) para os sons e o diário
        self._up = None               # (t, fome antes, fome depois) da última subida da fome
        self._notice = None           # (t, lealdade antes, depois) do último aviso de lealdade

    # --- leitura -----------------------------------------------------------

    def start(self, st):
        """O retrato do começo da gravação (pet.at_start)."""
        if not st:
            return
        self.name, self.cls, self.level = st["name"], st["cls"], st["level"]
        self.renamed = True                    # o retrato não diz; sem apelido o nome é o código (nick() resolve)
        self.hunger, self.loyalty = st["hunger"], st["loyalty"]
        self.info_at = self.loaded_at = self.signal_at = 0
        self.rev += 1

    def adopt(self, row):
        """Sessão pega com o jogo já aberto: os avisos de fome chegam, mas a ficha (a espécie, o nível, a lealdade) só
        vem na carga seguinte ou quando o dono abre as informações do mascote. Até lá vale o que ficou guardado do
        mascote deste personagem (a fome não, que é a dos avisos)."""
        if self.cls is not None or not isinstance(row, dict) or not isinstance(row.get("cls"), int):
            return False
        self.cls, self.name, self.level = row["cls"], row.get("name") or "", row.get("level")
        self.renamed = bool(row.get("renamed", True))
        if self.loyalty is None and isinstance(row.get("loyalty"), int):
            self.loyalty, self.loyalty_saved = row["loyalty"], True
        self.adopted = True
        self.rev += 1
        return True

    def nick(self):
        return nick(self.name, self.renamed)

    def owner_died(self, t):
        self.owner_deaths.append(t)
        self.rev += 1

    def feed(self, t, pid, d):
        if pid == P_STATE:
            if len(d) < 11:
                return
            kind, gid, value = struct.unpack_from("<BIi", d, 2)
            if kind == ST_HUNGER:
                self._hunger(t, value)
            elif kind == ST_LOYALTY:
                self._loyalty(t, value)
            elif kind == ST_LOAD:
                # apareceu: entrada no jogo, mapa novo ou saída do ovo. O minuto da fome recomeça (o primeiro ponto
                # cai 57 a 60 s depois; medido em 2026-12-06)
                self.gid = gid
                self.loaded_at = self.signal_at = t
                self.tick_at = None
                self.rev += 1
        elif pid == P_INFO:
            got = parse_info(d)
            if got is None:
                return
            name, renamed, level, hunger, loyalty, acc, cls = got
            if not (0 <= hunger <= FULL and 0 <= loyalty <= MAX_LOYALTY) or cls <= 0:
                return
            if self.cls is not None and (cls != self.cls or (self.name and name != self.name)):
                self._other_pet()
            if self.loyalty is not None and loyalty != self.loyalty and cls == self.cls and not self.loyalty_saved:
                # mudou sem aviso (a ficha lida depois de um trecho que a gravação não viu)
                self.changes.append(dict(t=t, old=self.loyalty, new=loyalty, fed=False, seen=False))
            self.name, self.renamed, self.level, self.acc, self.cls = name, renamed, level, acc, cls
            self.adopted = self.loyalty_saved = False
            self.hunger, self.loyalty = hunger, loyalty
            self.info_at = self.signal_at = t
            if self.loaded_at is None:
                self.loaded_at = t
            self.rev += 1
        elif pid == P_FEED:
            if len(d) < 7:
                return
            ok, item = bool(d[2]), struct.unpack_from("<I", d, 3)[0]
            f = dict(t=t, ok=ok, item=item, before=None, after=None, loyal0=None, loyal1=None, auto=False)
            if ok:
                if self._up is not None and t - self._up[0] <= NEAR_MS:
                    self._take_up(f)
                if self._notice is not None and t - self._notice[0] <= NEAR_MS:
                    self._take_notice(f)
            self.feeds.append(f)
            self.signal_at = t
            self.events.append((t, "fed" if ok else "nofood", item))
            self.rev += 1

    def _other_pet(self):
        """Outro mascote saiu do ovo: o que era do anterior fica para trás."""
        self.ticks, self.feeds, self.changes = [], [], []
        self.hunger = self.loyalty = self.level = None
        self.loyalty_saved = False
        self.tick_at = self.loaded_at = None
        self._up = self._notice = None

    def _open_feed(self, t):
        """A alimentação a que um aviso deste instante pertence, ou None."""
        f = self.feeds[-1] if self.feeds else None
        return f if f is not None and f["ok"] and 0 <= t - f["t"] <= NEAR_MS else None

    def _take_up(self, f):
        _t, before, after = self._up
        f["before"], f["after"] = before, after
        # a automática: colada no ponto de fome que chegou a 25
        f["auto"] = before == AUTO_AT and self.tick_at is not None and 0 <= f["t"] - self.tick_at <= NEAR_MS
        self._up = None

    def _take_notice(self, f):
        _t, old, new = self._notice
        f["loyal0"], f["loyal1"] = old, new
        if self.changes and self.changes[-1]["t"] == _t:
            self.changes[-1]["fed"] = True
        self._notice = None

    def _hunger(self, t, value):
        old = self.hunger
        if not 0 <= value <= FULL:
            return
        self.hunger = value
        self.signal_at = t
        if old is not None and value > old:
            self._up = (t, old, value)
            f = self._open_feed(t)
            if f is not None and f["before"] is None:
                self._take_up(f)
        elif old is None and value == FULL:
            pass                               # o primeiro número da gravação: uma alimentação, não um ponto que caiu
        elif old is None or value < old:
            self.tick_at = t
            self.ticks.append(t)
            if len(self.ticks) > 600:
                del self.ticks[:200]
            if old is not None:
                if old > FEED_MAX >= value:
                    self.events.append((t, "ready", value))
                if old >= AUTO_AT > value:
                    self.events.append((t, "hungry", value))
        self.rev += 1

    def _loyalty(self, t, value):
        if not 0 <= value <= MAX_LOYALTY:
            return
        # a lealdade que veio do que estava guardado não é um "antes" medido: o primeiro aviso só acerta o número
        old = None if self.loyalty_saved else self.loyalty
        self.loyalty_saved = False
        self.loyalty = value
        self.signal_at = t
        self._notice = (t, old, value)
        if old is not None and value != old:
            self.changes.append(dict(t=t, old=old, new=value, fed=False, seen=True))
            if band(old, LOYALTY_BANDS) != band(value, LOYALTY_BANDS):
                self.events.append((t, "tier", value))
            if value < old:
                self.events.append((t, "lost", value))
        f = self._open_feed(t)
        if f is not None and f["loyal1"] is None:
            self._take_notice(f)
        self.rev += 1

    # --- o que se sabe -----------------------------------------------------

    def known(self):
        """Há um mascote fora do ovo com a fome conhecida (a espécie pode faltar: sessão pega no meio)."""
        return self.hunger is not None

    def why(self, ch):
        """O motivo de uma mudança de lealdade: "fed", "death", "unseen" (mudou num trecho que a gravação não viu) ou
        "other"."""
        if ch.get("fed"):
            return "fed"
        if not ch.get("seen", True):
            return "unseen"
        if any(abs(ch["t"] - td) <= DEATH_MS for td in self.owner_deaths):
            return "death"
        return "other"

    def clock_base(self):
        """De quando o minuto da fome está contando: o último ponto que caiu, ou a última carga."""
        got = [x for x in (self.tick_at, self.loaded_at) if x is not None]
        return max(got) if got else None

    def out(self, now):
        """Fora do ovo agora? True, False (sem sinal há tempo demais) ou None (nunca visto)."""
        if self.signal_at is None:
            return None
        last = max(x for x in (self.signal_at, self.tick_at, self.loaded_at) if x is not None)
        return now - last <= QUIET_MS

    def tick_ms(self):
        """O intervalo medido entre dois pontos de fome seguidos nesta gravação (a mediana), ou None com menos de
        três."""
        gaps = sorted(b - a for a, b in zip(self.ticks, self.ticks[1:]) if 20000 <= b - a <= 400000)
        return gaps[len(gaps) // 2] if len(gaps) >= 3 else None


# ------------------------------------------------------------------ as regras e a previsão

def settings(cfg):
    """cfg["pet"]: panel ("now" | "bonus" | "log"), sounds {acontecimento: [som, tom] ou None}, volume, pets
    {chave: o último estado de cada mascote visto}, species {classe: o que o programa mediu dela}."""
    p = cfg.setdefault("pet", {})
    if not isinstance(p, dict):
        p = cfg["pet"] = {}
    p.setdefault("panel", "now")
    p.setdefault("sounds", {})
    p.setdefault("volume", 50)
    p.setdefault("pets", {})
    p.setdefault("species", {})
    return p


def voice(cfg, event):
    """O som do acontecimento (som, tom), ou None."""
    snd = settings(cfg)["sounds"].get(event, "default")
    if snd == "default":
        return next((d for k, _n, d in EVENTS if k == event), None)
    return tuple(snd) if snd else None


def rules(cfg, cls):
    """As regras da espécie: dict(tick_ms, gain, fill, measured). Os padrões são os medidos nos mascotes evoluídos do
    LATAM; o que o programa já mediu nesta espécie (learn) entra por cima, e `measured` diz o quê."""
    sp = settings(cfg)["species"].get(str(cls)) or {}
    out = dict(tick_ms=TICK_MS, gain=1, fill=FULL, measured=set())
    if isinstance(sp.get("tick_ms"), (int, float)) and 20000 <= sp["tick_ms"] <= 400000:
        out["tick_ms"] = int(sp["tick_ms"])
        out["measured"].add("tick")
    if isinstance(sp.get("gain"), int) and sp["gain"] > 0:
        out["gain"] = sp["gain"]
        out["measured"].add("gain")
    if isinstance(sp.get("fill"), int) and 0 < sp["fill"] <= FULL:
        out["fill"] = sp["fill"]
    return out


def learn(cfg, tr):
    """Guarda o que esta gravação mediu da espécie: o intervalo da fome, o ganho de lealdade por alimentação (com
    fome até 75), até onde a alimentação enche, o que rendeu alimentar Satisfeito e Cheio, e a perda por morte.
    True se algo mudou."""
    if tr.cls is None:
        return False
    sp = settings(cfg)["species"].setdefault(str(tr.cls), {})
    before = dict(sp)
    tm = tr.tick_ms()
    if tm is not None:
        sp["tick_ms"] = int(round(tm / 1000.0)) * 1000
    for f in tr.feeds:
        if not f["ok"] or f["before"] is None:
            continue
        if f["after"] is not None:
            sp["fill"] = f["after"]
        if f["before"] <= FEED_MAX:
            # no teto (1000 -> 1000) o aviso vem sem ganho: não ensina nada
            if f["loyal0"] is not None and f["loyal1"] is not None and f["loyal1"] > f["loyal0"]:
                sp["gain"] = f["loyal1"] - f["loyal0"]
        else:
            key = "sat" if f["before"] <= SAT_MAX else "full"
            if f["loyal0"] is not None and f["loyal1"] is not None:
                sp[key] = f["loyal1"] - f["loyal0"]
            elif f["loyal1"] is None:
                sp.setdefault(key, 0)          # sem aviso de lealdade: nada mudou
    for ch in tr.changes:
        if tr.why(ch) == "death":
            sp["death"] = ch["new"] - ch["old"]
    if any(f["auto"] for f in tr.feeds):
        sp["auto"] = True
    return sp != before


def forecast(tr, now, rl):
    """Os cronômetros (ms a partir de `now`, ou None sem dado):
    tick = até o próximo ponto de fome; feed = até dar para alimentar com ganho (0 = já dá); auto = até a
    alimentação automática; empty = até a fome zerar; late = o ponto de fome já devia ter caído (ms de atraso)."""
    if tr.hunger is None:
        return dict(tick=None, feed=None, auto=None, empty=None, late=0)
    base = tr.clock_base()
    step = rl["tick_ms"]
    if base is None:
        to_tick, late = None, 0
    else:
        to_tick = base + step - now
        late = max(0, -to_tick)
        to_tick = max(0, to_tick)

    def until(level):
        n = tr.hunger - level
        if n <= 0:
            return 0
        return None if to_tick is None else to_tick + (n - 1) * step
    return dict(tick=to_tick, feed=until(FEED_MAX), auto=until(AUTO_AT), empty=until(0), late=late)


def loyalty_eta(tr, fc, rl, target):
    """Quanto tempo de jogo (ms, com o mascote fora do ovo) até a lealdade chegar a `target`: (alimentando na hora
    certa, com a fome em 75; só com a alimentação automática, na fome 25). None sem dado."""
    if tr.loyalty is None or tr.hunger is None or target <= tr.loyalty:
        return None
    feeds = -(-(target - tr.loyalty) // max(1, rl["gain"]))
    step = rl["tick_ms"]

    def total(first, cycle):
        return None if first is None else first + (feeds - 1) * cycle * step
    return total(fc["feed"], rl["fill"] - FEED_MAX), total(fc["auto"], rl["fill"] - AUTO_AT)


def advice(tr, rl):
    """O que fazer agora: (chave, texto curto). "feed" já dá para alimentar com ganho; "wait" Satisfeito (não rende
    nada); "full" Cheio (perde lealdade); "hungry" e "starving" com fome; None sem dado."""
    h = tr.hunger
    if h is None:
        return None, ""
    if h > SAT_MAX:
        return "full", _("Cheio: não alimente")
    if h > FEED_MAX:
        return "wait", _("Satisfeito: espere")
    if h <= 10:
        return "starving", _("Faminto: alimente já")
    if h < AUTO_AT:
        return "hungry", _("Com fome: alimente")
    if tr.loyalty is not None and tr.loyalty >= MAX_LOYALTY:
        return "feed", _("Pode alimentar")
    return "feed", _("Pode alimentar: +%d") % rl["gain"]


# ------------------------------------------------------------------ o que fica guardado de cada mascote

def pet_key(char, tr):
    return "%s|%s|%s" % (char or "", tr.cls, tr.name or "")


def wall_base(session):
    """A hora (s) em que a gravação começou, ou None."""
    try:
        return datetime.datetime(*session.recorded_at[:6]).timestamp()
    except (TypeError, ValueError, AttributeError, OverflowError, OSError):
        return None


def remember(cfg, char, tr, wall):
    """Guarda o estado do mascote (a fome não cai com o personagem fora do jogo, então o que ficou guardado vale na
    volta) e um ponto da lealdade a cada mudança. True se algo mudou."""
    if not tr.known() or tr.loyalty is None or tr.cls is None or tr.adopted:
        return False
    pets = settings(cfg)["pets"]
    key = pet_key(char, tr)
    row = pets.get(key)
    new = dict(char=char or "", name=tr.name, renamed=bool(nick(tr.name, tr.renamed)), cls=tr.cls, level=tr.level,
               hunger=tr.hunger, loyalty=tr.loyalty)
    if (isinstance(row, dict) and all(row.get(k) == v for k, v in new.items())
            and wall - row.get("seen", 0) < 600):
        return False                                       # nada mudou (o "visto em" anda de 10 em 10 min)
    hist = list(row.get("hist") or []) if isinstance(row, dict) else []
    if not hist or hist[-1][1] != tr.loyalty:
        hist.append([int(wall), tr.loyalty])
    new["hist"] = hist[-HIST_MAX:]
    new["seen"] = int(wall)
    pets[key] = new
    if len(pets) > PETS_MAX:                               # os mais antigos saem
        for k in sorted(pets, key=lambda k: pets[k].get("seen", 0))[:len(pets) - PETS_MAX]:
            pets.pop(k, None)
    return True


def saved_of(cfg, char):
    """O mascote guardado deste personagem visto por último, ou None."""
    rows = [r for r in saved_pets(cfg) if char and r.get("char") == char]
    return rows[0] if rows else None


def food_item(tr):
    """O item que o mascote come: o da última alimentação desta gravação, senão o da tabela do jogo."""
    for f in reversed(tr.feeds):
        if f["ok"] and f["item"]:
            return f["item"]
    return CLIENT.pet(tr.cls).get("food")


def saved_pets(cfg, skip=None):
    """Os mascotes guardados, o visto por último primeiro (sem o de chave `skip`)."""
    rows = [dict(v, key=k) for k, v in settings(cfg)["pets"].items() if isinstance(v, dict) and k != skip]
    return sorted(rows, key=lambda r: -r.get("seen", 0))


def gained(row, since):
    """Quanto a lealdade guardada mudou desde a hora `since` (s): (ganho, perda)."""
    hist = [h for h in (row.get("hist") or []) if isinstance(h, list) and len(h) == 2]
    up = down = 0
    prev = None
    for when, value in hist:
        if prev is not None and when >= since:
            if value > prev:
                up += value - prev
            else:
                down += prev - value
        prev = value
    return up, down


# ------------------------------------------------------------------ os outros jogos abertos

# Quem joga com mais de um jogo aberto tem um mascote em cada um (o usuário, 2026-12-07: "Esse pode ser o nosso primeiro
# recurso multi-client"). O widget segue uma gravação por inteiro (a luta, a XP, os drops); das outras que estão sendo
# escritas ao mesmo tempo ele lê só o mascote e a bolsa.
LIGHT_PACKETS = (PACKETS | rrf.INV_PACKETS | frozenset((rrf.P_ITEM_DEL, rrf.P_PICKUP, rrf.P_ITEM_ADD, rrf.P_ITEM_THROW))
                 | rrf.ALERT_PACKETS)   # e os avisos de cada jogo: venda, Rodex, mensagem particular (multi.py)
PEER_CHUNK = 1 << 20          # quanto o leitor lê de um arquivo por vez
PEER_IDLE_S = 0.5             # com tudo em dia: de quanto em quanto tempo ele olha os arquivos
PEER_BUSY_S = 0.01            # alcançando um arquivo: o respiro entre dois pedaços (a tela não espera por ele)
PEER_RETRY_S = 2.0            # arquivo que não deu para ler (o jogo ainda escrevendo o cabeçalho): de novo depois disto
PEER_LIVE_S = 300.0           # o último pacote de uma gravação "em curso" não pode ser mais velho que isto


class Bag:
    """A bolsa de um jogo que o widget não segue: só a conta dos itens, com as regras do production.Tracker (que
    também separa o que foi criado, comprado e movido, e é pesado demais para acompanhar cada jogo aberto)."""

    def __init__(self):
        self.bag = {}                 # slot -> [item, quantidade]
        self.bag_known = False        # a bolsa veio inteira (do cabeçalho ou de uma lista do servidor)?
        self._inv = None              # a lista da bolsa que o servidor está mandando (rrf.inv_list)

    def set_bag(self, bag):
        self.bag = {k: [v[0], v[1]] for k, v in bag.items()}
        self.bag_known = bool(self.bag)

    def feed(self, pid, d):
        if pid in rrf.INV_PACKETS:
            self._inv, done = rrf.inv_list(self._inv, pid, d)
            if done is not None:
                self.bag = done
                self.bag_known = True
        elif pid in (rrf.P_ITEM_DEL, rrf.P_ITEM_THROW):
            if len(d) < (8 if pid == rrf.P_ITEM_DEL else 6):
                return
            index, qty = struct.unpack_from("<HH", d, 4 if pid == rrf.P_ITEM_DEL else 2)
            cell = self.bag.get(index - 2)
            if cell and qty > 0:
                cell[1] -= qty
                if cell[1] <= 0:
                    del self.bag[index - 2]
        elif pid in (rrf.P_PICKUP, rrf.P_ITEM_ADD):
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

    def bag_count(self, item):
        return sum(q for i, q in self.bag.values() if i == item)


class Peer:
    """Outro jogo aberto, além do que o widget segue: o mascote dele (Tracker) e a bolsa (para a comida). Tem do Combat
    só o que o modo Mascote usa (pet, prod, session, now, finished, path), então o desenho, os sons e o que fica
    guardado são os mesmos. Fica de fora o que só o leitor completo sabe: a morte do dono (a lealdade que cai com ela
    aparece no diário sem o motivo)."""

    peer = True
    finished = False

    def __init__(self, path, name="", sure=False, gen=0):
        self.path, self.hint, self.sure, self.gen = path, name, sure, gen
        self.reset()

    def reset(self):
        self.pet = Tracker()
        self.prod = Bag()
        self.multi = multi.Tracker()
        self.session = None
        self.now = 0                  # ms da gravação do último registro lido
        self.ready = False            # a leitura já alcançou o fim do arquivo

    def take(self, msg):
        """O que o leitor separou do arquivo (o dict de _File.read)."""
        if msg.get("gone"):
            self.reset()              # outra gravação por cima, com o mesmo nome: começa de novo
            return
        st = msg.get("start")
        if st is not None:
            self.reset()
            self.session = st["session"]
            if self.hint and not self.session.player:
                self.session.player = self.hint
            self.prod.set_bag(st["bag"])
            self.pet.start(st["pet"])
        for t, pid, d in msg.get("records") or ():
            if pid in PACKETS:
                self.pet.feed(t, pid, d)
            elif pid in rrf.ALERT_PACKETS:
                self.multi.feed(t, pid, d)
            else:
                self.prod.feed(pid, d)
        if msg.get("now", 0) > self.now:
            self.now = msg["now"]
        if msg.get("caught"):
            self.ready = True

    def name(self, hint):
        """O nome do personagem que só se soube depois (sessão pega com o jogo já aberto). True se mudou."""
        self.hint = hint or self.hint
        if hint and self.session is not None and not self.session.player:
            self.session.player = hint
            return True
        return False

    def live(self, wall):
        """Lido até o fim e de agora? Um arquivo "mexido há pouco" pode ser um replay antigo que acabou de ser copiado
        para a pasta: o último pacote dele não é de agora. `sure`: quem listou sabe que o jogo está aberto."""
        if not self.ready or self.session is None:
            return False
        if self.sure:
            return True
        base = wall_base(self.session)
        return base is not None and base + self.now / 1000.0 >= wall - PEER_LIVE_S


class _File:
    """Um .rrf crescendo, do lado do leitor: o cabeçalho uma vez e depois só o que entrou, e disso só os pacotes do
    mascote e da bolsa (do resto basta o número do pacote, sem decifrar)."""

    def __init__(self, path, gen):
        self.path, self.gen = path, gen
        self.reader = None
        self.pos = self.size = 0
        self.stamp = b""
        self.behind = True            # ainda há o que ler
        self.retry_at = 0.0

    def read(self, max_bytes, wall=0.0):
        """O que há de novo: dict(start=dict(session, bag, pet), records=[(t, pacote, dados)], now=ms, caught=bool) ou
        dict(gone=True); None sem novidade."""
        if wall < self.retry_at:
            return None
        import meter
        import production
        out = {}
        try:
            with open(self.path, "rb") as fh:
                size = os.fstat(fh.fileno()).st_size
                if self.reader is None:
                    buf = fh.read()
                    h = rrf.Header(buf)
                    if not h.stream_offset or h.stream_offset > len(buf):
                        self.retry_at = wall + PEER_IDLE_S     # o jogo ainda não escreveu a tabela do cabeçalho
                        return None
                    self.stamp = bytes(buf[meter.STAMP_AT:meter.STAMP_AT + meter.STAMP_LEN])
                    out["start"] = dict(session=rrf.Session(h, buf), bag=production.bag_at_start(h, buf),
                                        pet=at_start(h, buf))
                    self.reader = rrf.StreamReader(h.keys, LIGHT_PACKETS)
                    self.pos = h.stream_offset
                elif size != self.size:
                    fh.seek(meter.STAMP_AT)
                    if fh.read(meter.STAMP_LEN) != self.stamp:
                        self.reader = None
                        self.behind = True
                        return dict(gone=True)
                if size > self.pos:
                    fh.seek(self.pos)
                    data = fh.read(min(size - self.pos, max_bytes))
                    self.pos += len(data)
                    r = self.reader
                    out["records"] = r.feed(data)
                    out["now"] = r.last_time
                    # as amostras do contador de quadros (FPS) não servem aqui e só cresceriam
                    for name in ("frames", "_early"):
                        kept = getattr(r, name, None)
                        if kept:
                            del kept[:]
                self.size = size
                was = self.behind
                self.behind = self.pos < size
                if out or (was and not self.behind):
                    out["caught"] = not self.behind
        except (OSError, ValueError, struct.error, IndexError, KeyError):
            self.retry_at = wall + PEER_RETRY_S
            return None
        return out or None


class Peers:
    """Os outros jogos abertos. Um leitor à parte (uma thread) lê o que cada arquivo ganhou e separa só os pacotes do
    mascote e da bolsa (17 MB/s medidos em 2026-12-07, contra 8 MB/s do leitor completo, que ainda monta a luta
    inteira); o widget aplica o que chegou (pump) no laço dele, sem esperar por arquivo nenhum. Só existe leitor
    quando há mais de um jogo aberto."""

    def __init__(self, threaded=True):
        self.peers = {}               # caminho normalizado -> Peer
        self.threaded = threaded
        self.error = None
        self._want = {}               # caminho normalizado -> (caminho, geração): o que ler (trocado inteiro)
        self._files = {}              # do leitor: caminho normalizado -> _File
        self._queue = []              # (caminho normalizado, geração, o que _File.read devolveu)
        self._lock = threading.Lock()
        self._thread = None
        self._gen = 0

    def sync(self, sources):
        """`sources`: [(caminho, nome do personagem ou "", é certo que o jogo está aberto?)], um por outro jogo
        aberto. True se a lista (ou um nome) mudou."""
        want, changed = {}, False
        for path, name, sure in sources:
            key = os.path.normcase(path)
            p = self.peers.get(key)
            if p is None:
                self._gen += 1
                p = self.peers[key] = Peer(path, name, sure, self._gen)
                changed = True
            p.sure = sure
            changed = p.name(name) or changed
            want[key] = (path, p.gen)
        for key in [k for k in self.peers if k not in want]:
            del self.peers[key]
            changed = True
        self._want = want
        if want and self.threaded and self._thread is None:
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()
        return changed

    def pump(self):
        """Aplica o que o leitor separou desde a última vez. True se algo chegou."""
        if not self.threaded:
            self._pass()
        with self._lock:
            got, self._queue = self._queue, []
        changed = False
        for key, gen, msg in got:
            p = self.peers.get(key)
            if p is not None and p.gen == gen:
                p.take(msg)
                changed = True
        return changed

    def drain(self):
        """Lê tudo o que há agora, sem a thread (os testes)."""
        while self._pass():
            pass
        return self.pump()

    def _pass(self, wall=None):
        """Uma passada do leitor por todos os arquivos. True se algum ainda tem o que ler."""
        wall = time.time() if wall is None else wall
        want, files = self._want, self._files
        for key in [k for k in files if k not in want or files[k].gen != want[k][1]]:
            del files[key]
        behind = False
        for key, (path, gen) in list(want.items()):
            f = files.get(key)
            if f is None:
                f = files[key] = _File(path, gen)
            msg = f.read(PEER_CHUNK, wall)
            if msg:
                with self._lock:
                    self._queue.append((key, gen, msg))
            behind = behind or (f.behind and f.reader is not None)
        return behind

    def _run(self):
        while True:
            try:
                busy = self._pass()
            except Exception as e:  # noqa: BLE001 - o leitor nunca derruba o widget: tenta de novo logo mais
                self.error = "%s: %s" % (e.__class__.__name__, e)
                busy = False
            time.sleep(PEER_BUSY_S if busy else PEER_IDLE_S)


# ------------------------------------------------------------------ as tabelas do jogo

CLIENT_FILE = "mascotes_do_jogo.json"
LUA = "data\\luafiles514\\lua files\\datainfo\\"
TALK_FILES = {"pt": "data\\pettalktable_ptbr.xml", "en": "data\\pettalktable_enus.xml",
              "es": "data\\pettalktable_eses.xml"}
TALK_STATE = {"starving": "hungry", "hungry": "bit_hungry", "ok": "noting", "sat": "full", "full": "so_full"}
_COLOR = re.compile(r"\^[0-9a-fA-F]{6}")
_DASH = re.compile(r"^[-_=\s]*$")
_TIER_WORD = re.compile(r"(?i)leal|loyal|intim")
# as faixas nos cabeçalhos das descrições dos ovos, nos três idiomas do cliente (o inglês e o espanhol variam)
_TIER_RE = (("low", re.compile(r"(?i)\blow\b|awkward|\bshy\b|\bbaja\b|\bt[ií]mid|inc[oó]mod|\bbaixa\b")),
            ("none", re.compile(r"(?i)\bno loyalty\b|\bneutral\b|ningun|\bnula\b|\bnenhuma\b")),
            ("normal", re.compile(r"(?i)\bnormal\b|\bcordial\b")),
            ("high", re.compile(r"(?i)\bhigh\b|\bloyal\b|\balta\b|\bleal\b")))
# alguns ovos falam em "Alta" e "Muy Alta": a "Alta" deles é a Normal (750 a 909) e a "Muy Alta" é a Alta
_TIER_VERY = re.compile(r"(?i)\bmuy alta\b|\bvery high\b|\bmuito alta\b")
_EGG_NAME = re.compile(r"(?i)^(ovo d[eoa]s? |huevo de(l)? )|( egg)$")
TIER_OF = {"lowest": "low", "low": "low", "none": "none", "normal": "normal", "high": "high"}


def _tier_header(ln):
    """(faixas, o resto da linha, fala em "muito alta") se a linha é um cabeçalho de faixa de lealdade; senão None.
    Três formas no cliente: "Na Lealdade Normal:" (o bônus nas linhas de baixo), "With normal/high loyalty: LUK +2."
    (o bônus na mesma linha) e, em poucos ovos, o cabeçalho sem os dois-pontos."""
    head, sep, rest = ln.partition(":")
    if not sep and (len(ln) > 60 or re.search(r"\d", ln)):
        return None
    if len(head) > 60 or not _TIER_WORD.search(head):
        return None
    keys = [k for k, rx in _TIER_RE if rx.search(head)]
    return (keys, rest.strip(), bool(_TIER_VERY.search(head))) if keys else None


def parse_bonus(lines):
    """Os bônus de cada faixa de lealdade tirados da descrição do ovo: {"low" | "none" | "normal" | "high": [linhas]}.
    Valem as linhas depois do cabeçalho da faixa até o próximo cabeçalho, traço ou linha vazia. As faixas são pisos
    (o próprio cliente diz "With normal/high loyalty" nos ovos que em português só falam da Normal): sem uma linha
    para a Alta, vale nela o bônus da Normal."""
    clean = [_COLOR.sub("", raw if isinstance(raw, str) else "").strip() for raw in lines]
    heads = [_tier_header(ln) if ln and not _DASH.match(ln) else None for ln in clean]
    very = any(h and h[2] for h in heads)
    out = {}
    cur = None
    for ln, h in zip(clean, heads):
        if not ln or _DASH.match(ln):
            cur = None
            continue
        if h:
            keys, rest, is_very = h
            if very and keys == ["high"] and not is_very:
                keys = ["normal"]
            cur = keys
            for k in cur:
                out.setdefault(k, [])
                if rest:
                    out[k].append(rest)
            continue
        if cur:
            if re.match(r"^[^\s:]{2,14}:\s", ln):          # "Tipo: ...", "Comida: ..."
                cur = None
                continue
            for k in cur:
                out[k].append(ln)
    out = {k: v for k, v in out.items() if v}
    if out.get("normal") and "high" not in out:
        out["high"] = list(out["normal"])
    return out


def _calls(f, lub):
    """As chamadas de função com argumentos constantes dentro de uma função compilada (Lua 5.1): [(nome, [args])]."""
    k = [(lub._key(c) if not isinstance(c, bytes) else lub._text(c, "cp949")) for c in f["k"]]
    reg, out = {}, []
    for ins in f["code"]:
        op, a = ins & 0x3F, (ins >> 6) & 0xFF
        b = (ins >> 23) & 0x1FF
        bx = (ins >> 14) & 0x3FFFF
        if op == 1:                                        # LOADK
            reg[a] = k[bx]
        elif op == 5:                                      # GETGLOBAL
            reg[a] = ("G", k[bx])
        elif op == 0:                                      # MOVE
            reg[a] = reg.get(b)
        elif op == 28:                                     # CALL
            fn = reg.get(a)
            out.append((fn[1] if isinstance(fn, tuple) else fn, [reg.get(r) for r in range(a + 1, a + b)]))
    return out


def read_client(grf, lang):
    """As tabelas de mascote do jogo instalado: dict(pets={classe: dict(food, eggs, auto, spr, name, bonus, evo_to,
    evo_from)}, items={id: nome}). Lê o petinfo.lub e o npcidentity.lub do data.grf, o System\\PetEvolutionCln.lub e
    a lista de itens do idioma. Levanta OSError / ValueError se o jogo não der para ler."""
    import clientdata
    import lub
    game = os.path.dirname(grf)
    got = clientdata.grf_files(grf, [LUA + "petinfo.lub", LUA + "npcidentity.lub", LUA + "jobname.lub"])
    info = lub.run(got.get((LUA + "petinfo.lub").lower(), b""), "cp949")
    ident = lub.run(got.get((LUA + "npcidentity.lub").lower(), b""), "cp949").get("jobtbl") or {}
    try:
        jobname = lub.run(got.get((LUA + "jobname.lub").lower(), b""), "cp949").get("JobNameTable") or {}
    except (ValueError, struct.error, IndexError, KeyError):
        jobname = {}

    def jid(sym):
        return ident.get(sym[1]) if isinstance(sym, tuple) and len(sym) == 2 else None
    pets = {}
    for sym, food in (info.get("PetFoodTable") or {}).items():
        if jid(sym) and isinstance(food, int):
            pets.setdefault(jid(sym), {})["food"] = food
    for sym, name in (info.get("PetNameTable") or {}).items():
        if jid(sym) and isinstance(name, str):
            pets.setdefault(jid(sym), {})["talk"] = name
    for egg, sym in (info.get("PetEggItemID_PetJobID") or {}).items():
        if jid(sym) and isinstance(egg, int):
            pets.setdefault(jid(sym), {}).setdefault("eggs", []).append(egg)
    for sym, name in jobname.items():
        if jid(sym) in pets and isinstance(name, str):
            pets[jid(sym)]["spr"] = name
    egg_of = {e: cls for cls, p in pets.items() for e in p.get("eggs", [])}
    # a evolução e quem se alimenta sozinho: chamadas dentro de uma função do arquivo
    recipes, auto = {}, set()
    try:
        with open(os.path.join(game, "System", "PetEvolutionCln.lub"), "rb") as fh:
            top = lub._Reader(fh.read()).function()
        for proto in [top] + list(top.get("protos") or []):
            for fn, args in _calls(proto, lub):
                if not isinstance(fn, str) or not all(isinstance(a, int) for a in args):
                    continue
                if "EvolutionRecipe" in fn and len(args) == 4:
                    recipes.setdefault((args[0], args[1]), []).append([args[2], args[3]])
                elif "AutoFeeding" in fn and len(args) == 1:
                    auto.add(args[0])
    except Exception:  # noqa: BLE001 - sem o arquivo (ou num formato novo): fica sem a evolução
        recipes, auto = {}, set()
    for (src, dst), mats in recipes.items():
        a, b = egg_of.get(src), egg_of.get(dst)
        if a in pets and b in pets:
            pets[a].setdefault("evo_to", []).append([b, mats])
            pets[b]["evo_from"] = a
    for cls, p in pets.items():
        p["auto"] = any(e in auto for e in p.get("eggs", []))
    # os nomes e as descrições dos ovos (os bônus por lealdade), no idioma do programa (sem ele, em português)
    items = {}
    path = os.path.join(game, clientdata.ITEM_FILES.get(lang) or clientdata.ITEM_FILES["pt"])
    if not os.path.exists(path):
        path = os.path.join(game, clientdata.ITEM_FILES["pt"])
    try:
        with open(path, "rb") as fh:
            tbl = lub.run(fh.read()).get("tbl") or {}
    except (OSError, ValueError, struct.error, IndexError, KeyError):
        tbl = {}

    def item_name(i):
        it = tbl.get(i)
        nm = it.get("identifiedDisplayName") if isinstance(it, dict) else None
        return " ".join(nm.split()) if isinstance(nm, str) and nm.strip() else None
    for cls, p in pets.items():
        for i in [p.get("food")] + [m for _dst, mats in p.get("evo_to", []) for m, _q in mats]:
            if i and i not in items and item_name(i):
                items[i] = item_name(i)
        for e in p.get("eggs", []):
            it = tbl.get(e)
            if not isinstance(it, dict):
                continue
            nm = item_name(e)
            if nm and "name" not in p:
                p["name"] = _EGG_NAME.sub("", nm).strip()
            desc = it.get("identifiedDescriptionName") or {}
            lines = [desc[k] for k in sorted(desc)] if isinstance(desc, dict) else [str(desc)]
            bonus = parse_bonus(lines)
            if bonus and "bonus" not in p:
                p["bonus"] = bonus
    return dict(pets={str(k): v for k, v in pets.items()}, items={str(k): v for k, v in items.items()})


class Client:
    """As tabelas de mascote do jogo, lidas numa thread e guardadas em disco (gamecache) até o jogo mudar."""

    def __init__(self):
        self.pets = None              # {classe: dados}; None enquanto não leu
        self.items = {}
        self.error = None
        self.grf = None
        self.lang = None
        self._thread = None
        self._talk = {}               # idioma -> o texto do arquivo de falas (ou "")
        self._lines = {}              # (idioma, espécie) -> {estado: {momento: [falas]}}

    def start(self, grf):
        if not grf or (self.grf == grf and self.lang == i18n.LANG and (self.pets is not None or self._thread)):
            return
        self.grf, self.lang, self.pets, self.error = grf, i18n.LANG, None, None
        lang = self.lang

        def run():
            import clientdata
            import gamecache
            try:
                mark = [gamecache.stamp(grf), lang, 2]
                for rel in ("System\\PetEvolutionCln.lub", clientdata.ITEM_FILES.get(lang, "")):
                    p = os.path.join(os.path.dirname(grf), rel)
                    if rel and os.path.exists(p):
                        mark.append(gamecache.stamp(p))
                data = gamecache.load(CLIENT_FILE, mark)
                if data is None:
                    data = read_client(grf, lang)
                    if data["pets"]:
                        gamecache.save(CLIENT_FILE, mark, data)
                if self.grf == grf and self.lang == lang:
                    self.items = {int(k): v for k, v in data["items"].items()}
                    self.pets = {int(k): v for k, v in data["pets"].items()}
            except Exception as e:  # noqa: BLE001 - jogo que não dá para ler: o modo funciona sem as tabelas
                self.error = str(e) or e.__class__.__name__
                self.pets = {}
            finally:
                self._thread = None
        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()

    def loading(self):
        return self._thread is not None

    def pet(self, cls):
        return (self.pets or {}).get(cls) or {}

    def item(self, item_id):
        if not item_id:
            return ""
        if item_id in self.items:
            return self.items[item_id]
        try:
            import meter
            return meter.item_name(item_id) or ""
        except Exception:  # noqa: BLE001
            return ""

    def species(self, cls):
        """O nome da espécie: o da tabela de monstros do programa, senão o do ovo."""
        if cls is None:
            return ""
        try:
            import meter
            name = meter.monster_name(cls)
        except Exception:  # noqa: BLE001
            name = None
        return name or self.pet(cls).get("name") or ""

    def talk(self, cls, hunger, moment):
        """As falas do mascote (o arquivo de falas do jogo) para a fome e o momento ("stand", "feeding", "dead",
        "connect", "levelup"...): [falas], vazio sem o arquivo ou sem a espécie."""
        p = self.pet(cls)
        lang = self.lang or "pt"
        state = TALK_STATE.get(band(hunger, HUNGER_BANDS))
        for name in (p.get("talk"), p.get("spr")):
            if not name or not state:
                continue
            key = (lang, name.lower())
            if key not in self._lines:
                self._lines[key] = self._talk_of(lang, name)
            got = (self._lines[key].get(state) or {}).get(moment)
            if got:
                return got
        return []

    def _talk_of(self, lang, name):
        text = self._talk.get(lang)
        if text is None:
            text = ""
            try:
                import clientdata
                rel = TALK_FILES.get(lang) or TALK_FILES["pt"]
                raw = clientdata.grf_files(self.grf, [rel]).get(rel.lower(), b"")
                text = raw.decode("cp1252", "replace")
            except Exception:  # noqa: BLE001 - sem as falas o modo funciona do mesmo jeito
                text = ""
            self._talk[lang] = text
        m = re.search(r"(?is)<%s>(.*?)</%s>" % (re.escape(name), re.escape(name)), text) if text else None
        out = {}
        if m is None:
            return out
        for st in re.finditer(r"(?is)<(hungry|bit_hungry|noting|full|so_full)>(.*?)</\1>", m.group(1)):
            rows = out.setdefault(st.group(1).lower(), {})
            for ln in re.finditer(r"(?is)<([a-z_0-9]+)>(.*?)</\1>", st.group(2)):
                said = " ".join(_unxml(ln.group(2)).split())
                if said:
                    rows.setdefault(ln.group(1).lower(), []).append(said)
        return out


def _unxml(text):
    return (text.replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&apos;", "'")
            .replace("&amp;", "&"))


CLIENT = Client()
