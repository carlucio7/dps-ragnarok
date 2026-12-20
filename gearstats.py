# -*- coding: utf-8 -*-
"""Os bônus de dano dos equipamentos de quem grava e quanto rende um buff que soma com eles.

Vários buffs não multiplicam o dano: somam na mesma parcela de um bônus dos equipamentos (o Talismã dos Elementos na de
"dano contra a propriedade X", a Reencarnação das Almas na de corpo a corpo, à distância ou mágico por propriedade, o
Anel dos Nibelungos na de raça ou na de "dano mágico"). Quem já tem +160% corpo a corpo ganha 285/260 com +25%, não
+25%. Só quem grava mostra os equipamentos e os atributos, então a conta só existe para ele.

Conferido em 2026-12-16 com a calculadora do LATAM Tools (Mestre Celestial, Firmamento no Betelgeuse): Reencarnação
+8,65% (aqui 314/289 = +8,65%), P.ATQ +10 = +3,0%, propriedade +20 = +11,3%, raça +20 = +8,8%, ATQ +100 = +4,65%.
"""

import bisect
import collections
import os
import re
import threading

import xp

FILE, VERSION = "dano_dos_itens.json", 1

ELEMENTS = {"neutro": "Neutral", "água": "Water", "terra": "Earth", "fogo": "Fire", "vento": "Wind", "veneno": "Poison",
            "sagrado": "Holy", "sombrio": "Dark", "fantasma": "Ghost", "maldito": "Undead", "morto-vivo": "Undead"}
RACES = {"amorfo": "Formless", "morto-vivo": "Undead", "bruto": "Brute", "planta": "Plant", "inseto": "Insect",
         "peixe": "Fish", "demônio": "Demon", "humanoide": "DemiHuman", "anjo": "Angel", "dragão": "Dragon",
         "humano": "Human", "doram": "Doram"}
SIZES = {"pequeno": "S", "médio": "M", "grande": "L"}
CLASSES = {"normais": "normal", "chefes": "boss"}

# "Dano físico e mágico contra oponentes de propriedade Sagrado e Sombrio +10% adicional."
LINE = re.compile(r"(?i)^dano (f[íi]s(?:i)?co e m[áa]gico|f[íi]s(?:i)?co|m[áa]gico|(?=corpo a corpo|[àa] dist))(.*?)"
                  r"(?: em)?\s*([+-]?)\s*(\d+)\s*%( adicional)?\.?$")
_LIST = re.compile(r"\s*,\s*|\s+e\s+")


def _targets(text, names):
    got = [names.get(w.strip().lower()) for w in _LIST.split(text.strip())]
    return got if got and all(got) else None


def _where(text):
    """Em que parcela entra um bônus, pelo meio da frase: [(parcela, alvo)] ou None se não der para entender."""
    s = " ".join(text.lower().split())
    if not s:
        return [("all", None)]
    if s in ("à distância", "a distância"):
        return [("long", None)]
    if s == "corpo a corpo":
        return [("short", None)]
    if s in ("à distância e corpo a corpo", "corpo a corpo e à distância"):
        return [("short", None), ("long", None)]
    if s == "de todas as propriedades":
        return [("my", "all")]
    m = re.match(r"(?:de|das) propriedades? (.+)$", s)
    if m:
        got = _targets(m.group(1), ELEMENTS)
        return [("my", e) for e in got] if got else None
    s = re.sub(r"^causado a inimigos de ", "contra oponentes de ", s)
    m = re.match(r"contra (?:oponentes (?:de |das? |dos? )?)?(.+)$", s)
    if not m:
        return None
    s = m.group(1)
    if re.match(r"todas as raças(?: de monstros)?$", s):
        return [("race", "all")]
    if re.match(r"todas as propriedades$", s):
        return [("ele", "all")]
    if re.match(r"todos os tamanhos$", s):
        return [("size", "all")]
    for word, dim, names in (("raças?", "race", RACES), ("propriedades?", "ele", ELEMENTS), ("tamanhos?", "size", SIZES)):
        m = re.match(r"(?:[ao]s? )?%s (.+)$" % word, s)
        if m:
            got = _targets(m.group(1), names)
            return [(dim, g) for g in got] if got else None
    m = re.match(r"(?:os )?(?:monstros )?(normais e chefes|chefes|normais)$", s)
    if m:
        return [("class", g) for g in _targets(m.group(1), CLASSES)]
    return None


def line_bonus(line):
    """[(tipo "p"|"m", parcela, alvo, %)] de uma linha do texto do item; [] se não for um bônus de dano."""
    m = LINE.match(line)
    if not m:
        return []
    where = _where(m.group(2))
    if not where:
        return []
    kind, pct = m.group(1).lower(), int(m.group(4)) * (-1 if m.group(3) == "-" else 1)
    kinds = ["p", "m"] if " e " in kind else (["m"] if kind.startswith("m") else ["p"])
    out = []
    for k in kinds:
        for dim, target in where:
            if (k == "m" and dim in ("short", "long")) or (k == "p" and dim == "my"):
                continue
            out.append((k, dim, target, pct))
    return out


HEADS = xp.COND_HEADS + (
    ("lvmin", re.compile(r"(?i)^n[íi]vel (?:de )?base (\d+) ou mais:$")),
    ("setsum", re.compile(r"(?i)^soma dos refinos (\d+) ou mais:$")),
)
GRADE = re.compile(r"(?i)^grau ([a-d]) ou mais(:?)$")


def _cond(line):
    for kind, pat in HEADS:
        m = pat.match(line)
        if m and kind != "grade":
            num = next((g for g in m.groups() if g), None)
            return kind, int(num) if num else 1
    return ("?", 0) if line.endswith(":") else None


def parse(items):
    """{item: [(tipo, parcela, alvo, %, nomes do conjunto ou None, condições)]} das descrições (iteminfo em português).
    O que depende de algo que o programa não vê (chance ao atacar, atributo base, pet...) fica de fora."""
    out = {}
    for item, info in items.items():
        if not isinstance(item, int) or not isinstance(info, dict):
            continue
        desc = info.get("identifiedDescriptionName") or {}
        lines = [re.sub(r"\^[0-9a-fA-F]{6}", "", desc[k]).strip() for k in sorted(k for k in desc if isinstance(k, int))
                 if isinstance(desc[k], str)]
        if not any(line[:5].lower() == "dano " for line in lines):
            continue
        group, collecting, cond, grade, entries, fresh = None, False, (), None, [], False
        for line in lines:
            if line.startswith("---") or line == "-":
                group, collecting, cond, grade, fresh = None, False, (), None, False
                continue
            if line.lower() in ("conjunto", "conjunto:"):
                group, collecting, cond, grade, fresh = [], True, (), None, False
                continue
            g = GRADE.match(line)
            if g:                                 # "Grau D ou mais" sem os dois-pontos abre um bloco com "A cada N..."
                collecting = False
                grade = ("grade", xp.GRADES[g.group(1).lower()])
                cond, fresh = (grade,), True
                if g.group(2):
                    grade = None
                continue
            head = _cond(line)
            if head is not None:                  # um cabeçalho logo depois do outro ("Grau A ou mais:" e "A cada 3
                collecting = False                # refinos:") vale junto com ele
                cond = (cond if fresh else ((grade,) if grade else ())) + (head,)
                fresh = True
                continue
            fresh = False
            if collecting and "%" not in line and "+" not in line and not line.endswith("."):
                group.append(line)
                continue
            collecting = False
            if any(k == "?" for k, _v in cond):
                continue
            for kind, dim, target, pct in line_bonus(line):
                entries.append((kind, dim, target, pct, tuple(group) if group else None, cond))
        if entries:
            out[item] = entries
    return out


# --- a tabela, guardada em disco como a lista de itens (gamecache) -------------------------------------------------

class _Table:
    def __init__(self):
        self.data, self.path, self.mark, self._thread = None, None, None, None

    def start(self, path):
        """Lê a tabela numa thread. Sem jogo instalado não há tabela (data fica None)."""
        if not path or self._thread is not None:
            return
        import gamecache
        if self.data is not None and self.path == path and not gamecache.stale(path, self.mark):
            return
        if self.path == path and self.data is None and self.mark == "erro":
            return

        def run():
            try:
                self.data, self.mark = load(path)
            except (OSError, ValueError, IndexError, KeyError, TypeError):
                self.mark = "erro"
            finally:
                self.path = path
                self._thread = None
        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()

    @property
    def loading(self):
        return self._thread is not None

    def wait(self, secs=20):
        t = self._thread
        if t is not None:
            t.join(secs)


def load(path):
    """(a tabela de bônus de dano, o carimbo do arquivo do jogo): do disco, ou lida do iteminfo quando ele mudou."""
    import gamecache
    import lub
    mark = gamecache.stamp(path)
    raw = gamecache.load(FILE, [VERSION, mark])
    if raw is None:
        with open(path, "rb") as f:
            got = parse(lub.run(f.read()).get("tbl") or {})
        raw = {str(i): [[k, d, g, p, list(names) if names else None, [list(c) for c in cond]]
                        for k, d, g, p, names, cond in rows] for i, rows in got.items()}
        if not gamecache.stale(path, mark):
            gamecache.save(FILE, [VERSION, mark], raw)
    return {int(i): [(k, d, g, p, tuple(names) if names else None, tuple(tuple(c) for c in cond))
                     for k, d, g, p, names, cond in rows] for i, rows in raw.items()}, mark


TABLE = _Table()


def start():
    path = xp._iteminfo_path()
    if path and not os.path.isfile(path):
        path = None
    xp.GEAR.start(path)                           # os nomes dos itens (os conjuntos são ditos por nome)
    TABLE.start(path)


def loading():
    return TABLE.loading or xp.GEAR.loading


def ready():
    return TABLE.data is not None and xp.GEAR.table is not None


# opções aleatórias (data/randomopt.json): id -> (tipo, parcela, alvo)
OPTIONS = {14: ("m", "all", None), 147: ("p", "class", "normal"), 148: ("p", "class", "boss"),
           151: ("m", "class", "normal"), 152: ("m", "class", "boss"), 166: ("p", "long", None),
           204: ("p", "long", None), 219: ("p", "short", None), 231: ("m", "my", "all"),
           208: ("p", "race", "Human"), 209: ("p", "race", "Doram"), 210: ("m", "race", "Human"),
           211: ("m", "race", "Doram")}
for _i, _e in enumerate(("Neutral", "Water", "Earth", "Fire", "Wind", "Poison", "Holy", "Dark", "Ghost", "Undead")):
    OPTIONS[37 + 2 * _i] = ("p", "ele", _e)
    OPTIONS[57 + 2 * _i] = ("m", "ele", _e)
    OPTIONS[221 + _i] = ("m", "my", _e)
for _i, _r in enumerate(("Formless", "Undead", "Brute", "Plant", "Insect", "Fish", "Demon", "DemiHuman", "Angel",
                         "Dragon")):
    OPTIONS[97 + _i] = ("p", "race", _r)
    OPTIONS[107 + _i] = ("m", "race", _r)
for _i, _s in enumerate("SML"):
    OPTIONS[157 + _i] = ("p", "size", _s)
    OPTIONS[187 + _i] = ("m", "size", _s)


def worn_bonus(worn, level=None, table=None, names=None):
    """{(tipo, parcela, alvo): %} somado dos itens vestidos ({bit do slot: Item}): textos, cartas, encantamentos e
    opções aleatórias. O bônus de um conjunto conta uma vez só (o texto se repete em cada peça)."""
    table = TABLE.data if table is None else table
    names = xp.GEAR.names if names is None else names
    out = collections.Counter()
    if not worn or table is None:
        return out
    pieces, by_name, all_names = [], collections.Counter(), set()
    for it in worn.values():
        refine, grade = getattr(it, "refine", 0) or 0, getattr(it, "grade", 0) or 0
        by_name[names.get(it.item_id)] += refine
        for i in [it.item_id] + [c for c in it.cards if c]:
            pieces.append((i, refine, grade))
            all_names.add(names.get(i))
        for oid, val, _param in getattr(it, "options", None) or ():
            if oid in OPTIONS and val:
                out[OPTIONS[oid]] += val
    sets = set()
    for i, refine, grade in pieces:
        for kind, dim, target, pct, group, cond in table.get(i, ()):
            parts = None
            if group:
                wanted = [xp._norm(n) if xp._norm(n) in all_names else xp._set_name(n) for n in group]
                if not all(n in all_names for n in wanted):
                    continue
                parts = frozenset(wanted) | {names.get(i)}
            times, ok = 1, True
            for what, val in cond:
                if what == "each":
                    times = refine // max(1, val)
                elif what == "refine":
                    ok = ok and refine >= val
                elif what == "lvmin":
                    ok = ok and (level is None or level >= val)
                elif what == "lvmax":
                    ok = ok and (level is None or level <= val)
                elif what == "grade":
                    ok = ok and grade >= val
                elif what == "setsum":
                    ok = ok and sum(by_name.get(n, 0) for n in parts or {names.get(i)}) >= val
                else:
                    ok = False
            if not ok or not times:
                continue
            if parts:
                sig = (parts, kind, dim, target, pct, cond)
                if sig in sets:
                    continue
                sets.add(sig)
            out[(kind, dim, target)] += pct * times
    return out


# --- a conta de um golpe de quem grava ----------------------------------------------------------------------------

_RACE, _LATAM = {}, {}


def mob_race(job):
    import meter
    if not _RACE:
        _RACE.update({int(k): v for k, v in meter._load("mob_race.json").items()})
        _RACE.setdefault(-1, None)
    race = _RACE.get(job)
    return {"Demihuman": "DemiHuman"}.get(race, race)


def mob_size(job):
    import meter
    if not _LATAM:
        _LATAM.update({int(k): v for k, v in meter._load("mob_latam.json").items()})
        _LATAM.setdefault(-1, None)
    return meter.MOB_SIZE.get(job) or (_LATAM[job][2] if _LATAM.get(job) else None)


# Religio e Benedictum: o atributo que sobe 5 por ponto de FEI ou de POD e que o jogo mostra só a quem grava
PRAYERS = {1227: "matk2", 1228: "atk"}
PRAYER_EXTRA = 8                                           # pontos além de 2 por nível, com folga (o C.Mais)
FIVE = ("Neutral", "Water", "Earth", "Fire", "Wind")      # as propriedades do Talismã dos Elementos
PIANO_PCT = 200                                            # Transformação Grand Pere: +200% contra Neutro


def _both(*parts):
    """Junta os ganhos (%) que multiplicam o mesmo golpe; None quando nenhum deles se sabe."""
    parts = [p for p in parts if p]
    out = 1.0
    for p in parts:
        out *= 1 + p / 100.0
    return 100.0 * (out - 1) if parts else None


class Gauge:
    """Quanto rende um buff num golpe de quem grava contra um alvo: usa os atributos que o jogo mostra a ele
    (P.ATQ, S.ATQM, ATQ, ATQM) e os bônus dos equipamentos vestidos naquele momento."""

    def __init__(self, c, job, element, boss):
        self.c, self.element, self.boss = c, element, boss
        self.race, self.size = mob_race(job), mob_size(job)
        self.level = getattr(getattr(c, "session", None), "base_level", None)
        log = getattr(c, "equip_log", None) or [(0, {})]
        self._when, self._worn, self._sum = [t for t, _w in log], [w for _t, w in log], {}
        self.gear = ready() and any(self._worn)            # sem a lista de itens do jogo: só os atributos contam
        self.piano = []
        self._pray = {}
        import meter
        for a, ef, s, e in c.statuses(c.me):
            if ef == meter.TRANSFORM_EFST and c.status_val.get((a, ef, s)) == meter.PIANO_MOB:
                self.piano.append((s, e))

    def bonus(self, t):
        i = max(0, bisect.bisect_right(self._when, t) - 1)
        if i not in self._sum:
            self._sum[i] = worn_bonus(self._worn[i], self.level)
        return self._sum[i]

    def parcel(self, t, kind, dim):
        """% dos equipamentos numa parcela, contra este alvo ("ele" conta a Transformação Grand Pere)."""
        b = self.bonus(t)
        if dim in ("all", "short", "long"):
            return b[(kind, dim, None)]
        target = {"ele": self.element, "race": self.race, "size": self.size,
                  "class": "boss" if self.boss else "normal"}[dim]
        got = b[(kind, dim, "all")] + (b[(kind, dim, target)] if target else 0)
        if dim == "ele" and self.element == "Neutral" and any(s <= t < e for s, e in self.piano):
            got += PIANO_PCT
        return got

    def weapon_part(self, t):
        """Fração do dano físico que passa pelos bônus de raça, propriedade, tamanho e classe: o ATQ da arma e dos
        equipamentos (atk2). O ATQ dos atributos (atk, que conta em dobro) não passa por eles."""
        status, weapon = self.c.stat_at("atk", t), self.c.stat_at("atk2", t)
        if not weapon or weapon <= 0:
            return None
        cards = 1.0
        for dim in ("race", "ele", "size", "class"):
            cards *= max(0.1, 1 + self.parcel(t, "p", dim) / 100.0)
        return weapon * cards / (weapon * cards + 2.0 * (status or 0))

    def _part(self, t, ratio):
        """Ganho (%) no golpe quando só a parte da arma fica `ratio` vezes maior."""
        f = self.weapon_part(t)
        return None if f is None else 100.0 * (1.0 / (1.0 - f * (1.0 - 1.0 / ratio)) - 1.0)

    def trait(self, t, info, plus):
        """P.ATQ (físico) ou S.ATQM (mágico) +`plus`: o atributo do momento já traz o buff."""
        now = self.c.stat_at("patk" if info["phys"] else "smatk", t)
        if not plus or now is None or now < plus:
            return None
        return 100.0 * plus / (100.0 + now - plus)

    def element_pct(self, t, info, plus):
        """+`plus`% contra a propriedade do alvo (Talismã dos Elementos)."""
        if self.element not in FIVE or not self.gear:
            return None
        ratio = 1 + plus / (100.0 + self.parcel(t, "m" if info["magic"] else "p", "ele"))
        return 100.0 * (ratio - 1) if info["magic"] else self._part(t, ratio)

    def reach(self, t, info, plus):
        """+`plus`% corpo a corpo, à distância e mágico de toda propriedade (Reencarnação das Almas)."""
        if not self.gear:
            return None
        if info["magic"]:
            b = self.bonus(t)
            have = b[("m", "my", "all")] + (b[("m", "my", info["el"])] if info["el"] else 0)
        else:
            have = self.parcel(t, "p", "short" if info["short"] else "long")
        return 100.0 * plus / max(10.0, 100.0 + have)

    def ring(self, t, info, bonus):
        """O bônus sorteado do Anel dos Nibelungos: 2 = dano físico racial +20%, 3 = dano mágico +20%."""
        if not self.gear:
            return None
        if bonus == 2 and info["phys"]:
            return self._part(t, 1 + 20.0 / max(10.0, 100.0 + self.parcel(t, "p", "race")))
        if bonus == 3 and info["magic"]:
            return 100.0 * 20 / max(10.0, 100.0 + self.parcel(t, "m", "all"))
        return None

    def prayer(self, t, efst, level):
        """Pontos que Religio (FEI, SAB, STA) ou Benedictum (POD, CRV, CON) dá em t: o nível 5 dá 10, e mais quando o
        Cardeal tem muito C.Mais (o usuário; nas gravações, 10 e 12). O degrau do ATQM ou do ATQ quando o buff liga ou
        desliga diz quantos foram (renovado, o jogo tira o antigo e põe o novo: 1073, 1023, 1083); sem ele à vista, 2
        por nível, como no texto da skill."""
        if efst not in self._pray:
            seen, log = [], self.c.stat_log.get(PRAYERS[efst]) or []
            times = [at for at, _v in log]
            for a, ef, s, e in self.c.statuses(self.c.me):
                if ef != efst:
                    continue
                low = 2 * (self.c.status_val.get((a, ef, s)) or 5)
                for at, sign in ((s, 1), (e, -1)):
                    i, j = bisect.bisect_left(times, at - 30), bisect.bisect_right(times, at + 30)
                    for k in range(max(1, i), j):
                        step = sign * (log[k][1] - log[k - 1][1])
                        if 5 * low <= step <= 5 * (low + PRAYER_EXTRA) and step % 10 == 0:
                            seen.append((at, sign, step // 5))
            self._pray[efst] = sorted(seen)
        seen = self._pray[efst]
        started = [p for at, sign, p in seen if sign > 0 and at <= t]
        ended = [p for at, sign, p in seen if sign < 0 and at > t]
        return started[-1] if started else ended[0] if ended else 2 * (level or 5)

    def religio(self, t, info, level):
        """FEI: S.ATQM +1 a cada 3 pontos e ATQM +5 por ponto. Só o dano mágico sente."""
        if not info["magic"]:
            return None
        n = self.prayer(t, 1227, level)
        return _both(self.trait(t, info, n / 3.0), self.flat(t, info, 5 * n))

    def benedictum(self, t, info, level):
        """POD e CON: P.ATQ +1 a cada 3 de POD e a cada 5 de CON (que dá S.ATQM também) e ATQ +5 por ponto de POD;
        CRV: T.CRIT +1 a cada 3 pontos, que soma nos 140% do golpe crítico."""
        n = self.prayer(t, 1228, level)
        if info["magic"]:
            return self.trait(t, info, n / 5.0)
        crit, rate = None, self.c.stat_at("crate", t)
        if info.get("crit") and rate is not None and rate >= n / 3.0:
            crit = 100.0 * (n / 3.0) / (140.0 + rate - n / 3.0)
        return _both(self.trait(t, info, n / 3.0 + n / 5.0), self.status_atk(t, 5 * n), crit)

    def status_atk(self, t, plus):
        """ATQ dos atributos +`plus`: conta em dobro e não passa pelos bônus de raça, propriedade, tamanho e classe."""
        f, status = self.weapon_part(t), self.c.stat_at("atk", t)
        if f is None or f >= 1 or not self.gear or not status or status < plus:
            return None
        part = (1 - f) * plus / float(status)
        return 100.0 * part / (1 - part)

    def flat(self, t, info, plus):
        """ATQ e ATQM +`plus` (Despertar), já somados no atributo do momento."""
        if info["magic"]:
            total = (self.c.stat_at("matk", t) or 0) + (self.c.stat_at("matk2", t) or 0)
            return 100.0 * plus / (total - plus) if total > 2 * plus else None
        weapon = self.c.stat_at("atk2", t)
        if not weapon or weapon < 2 * plus or not self.gear:
            return None
        return self._part(t, weapon / float(weapon - plus))
