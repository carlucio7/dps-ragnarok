# -*- coding: utf-8 -*-
"""O chefe em tempo real (o usuário, 2026-12-19: "eu quero poder acompanhar alguns efeitos no chefe que a gente está
lutando. Por exemplo, quanto de HP que ele tem naquele momento ... quanto que tá o req hit dele ... quais skills do
chefe que quer acompanhar ou não ... colocar isso em uma faixa, um cartão, ficar tudo ali em tempo real"; e por
escrito: "basta saber a req.hit do monstro e se ele está com agi up ou não para calcular o acerto. Chance de acerto
crítico também deve ser fácil calcular").

Só contas, sem tela. Quem mostra são os efeitos acompanhados (cards.py): três linhas do tipo "boss" (o HP, a precisão
necessária e o crítico) e as skills do chefe que a pessoa escolher ("bskill"). É opcional: sem nada disto na lista
dos efeitos acompanhados, este módulo não é chamado.

O chefe da luta: o MVP ou o chefe menor (a marca do servidor ou a tabela dos chefes) em que o grupo bateu por último,
até BOSS_IDLE_MS atrás. Monstro comum não entra (não há atributos dele, e a vida dele dura dois golpes).

O HP: o jogo não manda a vida dos monstros (a LATAM não tem a barra de vida de monstro, o pacote 0x0977: nenhum nas
gravações conferidas em 2026-12-19). É a conta que a Linha do tempo já faz, de forma leve: vida cheia (analysis.boss_hp: a dificuldade deduzida, o Sentido, a base) menos
o dano visto, mais a regeneração e as curas conhecidas (analysis.BOSS_REGEN, BOSS_MODEL, BOSS_HEAL, as curas do
pacote), acertada a cada leitura do servidor (Sentido, vida mandada). É uma estimativa: aparece com "~", e com "até"
quando a gravação pegou a luta em andamento (o dano de antes não se vê). Conferido em 2026-12-19 contra a curva da
Linha do tempo, tocando duas gravações do Betelgeuse aos poucos: diferença média de 0,06% e 0,94% da vida (pior
1,8%). Sem tabela de dificuldade a vida cheia é a da base do jogo: se o dano visto passa dela e o chefe segue de pé
(instância com vida maior), a linha mostra só o dano.

A precisão necessária (o "req hit"): 200 + nível + AGI do monstro, a precisão com que nenhum golpe erra. A chance de
acerto é 100 − (necessária − a de quem grava), entre 5% e 100%. Conferido em 2026-12-19 nas gravações: Deleter
(nível 173, AGI 137: 510) não erra com 576 a 629 de precisão (1,5% de erro em 723 golpes). O "Aumentar Agilidade" de
monstro (skill 350) não manda status nenhum: só o uso da skill. Depois dele, os mesmos golpes erraram 95% por 30 s
(2.178 golpes; depois dos 30 s, nenhum erro): a esquiva dobra (a regra do rAthena; a medida só diz que passa do
piso de 5%). O "Aumentar Agilidade" comum (status 12) soma 12 de AGI. A esquiva perfeita do monstro não apareceu
nos dados (nenhum erro em 333 ataques básicos com precisão de sobra contra o Coringa Extra, de SOR 223): não entra
na conta.

O crítico: o Crítico da janela de atributos menos SOR / 5 do monstro. Conferido em 2026-12-19 no ataque básico contra
o Coringa Extra (SOR 223, desconto de 44,6): com Crítico 46, 0,3% e 0,7% (a conta dá 1,4%); com 119, 77,8% (74,4%);
com 139, 90,3% (94,4%); com 146 e 149, 100%.

Os atributos dos monstros (nível, AGI, SOR, DES) vêm de data/monster_stats.json (os chefes do simulador Latam
Tools). Monstro fora da tabela não tem estas duas linhas.

Peso: a cada passo do widget só o que entrou desde o passo anterior é olhado (golpes, skills, conjurações); a vida
cheia é conferida a cada MAX_REFRESH_MS e a curva só é refeita quando ela muda."""
import analysis as an
import meter

HP, HIT, CRIT = 1, 2, 3
# (o HP leva "estimado" no nome da lista: o usuário, 2026-12-20, "ao setar aviso de hp do chefe avisar que é uma
# estimativa"; o jogo não manda a vida dos monstros)
ROWS = ((HP, "HP do chefe (estimado)"), (HIT, "Precisão necessária do chefe"), (CRIT, "Chance de crítico no chefe"))
SHORT = {HP: "HP", HIT: "Precisão necessária", CRIT: "Chance de crítico"}   # na linha do widget (o chefe vem ao lado)
WARN_HIT = 95                 # a linha da precisão fica amarela com a chance de acerto abaixo disto
BOSS_IDLE_MS = 30000          # o chefe sem apanhar há mais que isto deixa de ser "o chefe da luta"
PHASE_GAP_MS = 15000          # o chefe de várias fases fica na linha por este tempo depois que uma fase cai (~11 s entre elas)
MAX_REFRESH_MS = 5000         # de quanto em quanto a vida cheia do chefe é conferida (a dificuldade deduzida muda)
AGIUP = 350                   # "Aumentar Agilidade" de monstro: a esquiva dobra
AGIUP_MS = 30000              # ...por este tempo (medido)
INC_AGI_EFST = 12             # "Aumentar Agilidade" comum (o status aparece no monstro)
INC_AGI = 12                  # ...+12 de AGI (nível 10)
SKILL_SHOW_MS = 8000          # a skill do chefe fica à vista por este tempo depois de usada (sem temporizador)
CAST_SLACK_MS = 1500          # o uso até isto depois do fim da conjuração é o da própria conjuração
MIN_HIT, MAX_HIT = 5, 100     # a chance de acerto nunca sai disto
FIELDS = ("level", "agi", "luk", "dex", "hit", "flee")
_TABLE = meter._load("monster_stats.json")
_USED = meter._load("boss_skills.json")       # as skills que cada chefe foi visto usando (gravações de 2026-12-19)


def boss_skills():
    """{classe do chefe: [skills que ele foi visto usando]} (data/boss_skills.json)."""
    out = {}
    for k, ids in (_USED.get("skills") or {}).items():
        try:
            out[int(k)] = list(ids)
        except ValueError:
            pass
    return out


def mob_stats(mob_id):
    """dict(level, agi, luk, dex...) do monstro, ou None fora da tabela."""
    row = (_TABLE.get("stats") or {}).get(str(mob_id))
    if not row:
        return None
    return dict(zip(_TABLE.get("fields") or FIELDS, row))


def req_hit(st, agi_up=False, inc_agi=False):
    """A precisão com que nenhum golpe erra o monstro de atributos `st`: 100 + a esquiva dele (100 + nível + AGI),
    que dobra com o Aumentar Agilidade de monstro."""
    flee = 100 + st["level"] + st["agi"] + (INC_AGI if inc_agi else 0)
    if agi_up:
        flee *= 2
    return flee + 100


def hit_chance(hit, req):
    """A chance (%) de um golpe acertar com a precisão `hit` contra a necessária `req`."""
    return max(MIN_HIT, min(MAX_HIT, 100 - (req - hit)))


def crit_chance(crit, st):
    """A chance (%) de crítico com o Crítico `crit` da janela de atributos contra o monstro `st`."""
    return max(0.0, min(100.0, crit - st["luk"] / 5.0))


class Hp:
    """A vida estimada de um chefe (a chave dele = a 1ª fase), alimentada golpe a golpe."""

    def __init__(self, key):
        self.key = key
        self.max = 0                  # a vida cheia (0 = ainda não se sabe)
        self.label = ""               # a dificuldade ("Nível 1"), quando há
        self.dmg = 0                  # o dano visto
        self.first = None             # o 1º golpe
        self.last_hit = None
        self.next = -1                # quando conferir a vida cheia de novo (ms da gravação)
        self.rate = 0.0               # a regeneração: fração da vida por segundo, ou o fator do modelo
        self.model = self.wins = self.born = None
        self.heal = 0.0               # a parte de cada golpe que volta como cura (Amdarais)
        self.midway = False           # a gravação pegou a luta em andamento
        self.table = False            # o chefe tem tabela de vida por dificuldade (sem ela, a vida cheia é a da base)
        self.aids = {key}
        self.jobs = ()
        self._clear()

    def _clear(self):
        self.frac = 1.0               # a vida depois do último acontecimento
        self.last = None              # ...e quando ele foi
        self.read = None              # (t, vida) da última leitura do servidor
        self.n_heal = self.n_sense = 0
        self.seen = {}                # fase -> quantas vidas mandadas já entraram

    def _gain(self, a, b):
        if b <= a or not self.rate:
            return 0.0
        if self.model:
            return self.rate * an.model_gain(self.model, self.wins, a, b, self.born)
        return self.rate * (b - a) / 1000.0

    def _to(self, t):
        if self.last is None:
            self.last = t
        elif t > self.last:
            self.frac = min(1.0, self.frac + self._gain(self.last, t))
            self.last = t

    def _apply(self, t, kind, v):
        self._to(t)
        if kind == 0:                 # golpe
            self.frac = max(0.0, self.frac - v * (1.0 - self.heal) / self.max)
        elif kind == 1:               # cura que o pacote mostrou
            self.frac = min(1.0, self.frac + v / float(self.max))
        else:                         # leitura do servidor: vale o valor dele
            self.frac = min(1.0, v / float(self.max))
            self.read = (t, v)

    def hit(self, t, dmg):
        self.dmg += dmg
        if self.first is None:
            self.first = t
        self.last_hit = t
        if self.max:
            self._apply(t, 0, dmg)

    def _others(self, c):
        """As curas e as leituras que entraram desde a última olhada: [(t, tipo, valor)]."""
        out = []
        heals = getattr(c, "mob_heals", ())
        for t, a, v in heals[self.n_heal:]:
            if a in self.aids:
                out.append((t, 1, v))
        self.n_heal = len(heals)
        sense = getattr(c, "sense", ())
        for row in sense[self.n_sense:]:
            if row[1] in self.jobs and row[2] > 0:
                out.append((row[0], 2, row[2]))
        self.n_sense = len(sense)
        seen = getattr(c, "hp_seen", {})
        for a in self.aids:
            log = seen.get(a)
            if log and len(log) > self.seen.get(a, 0):
                out += [(t, 2, hp) for t, hp in log[self.seen.get(a, 0):]]
                self.seen[a] = len(log)
        return out

    def settle(self, c):
        """Confere a vida cheia (de tempos em tempos) e põe na conta as curas e as leituras novas."""
        if c.now >= self.next or not self.max:
            self.next = c.now + MAX_REFRESH_MS
            e = c.entities.get(self.key)
            mob = e.job if e is not None else 0
            self.aids = an._boss_aids(c, self.key)
            self.jobs = {c.entities[a].job for a in self.aids if a in c.entities}
            dur = c.now - self.first if self.first is not None else 0
            hp, label, _how = an.boss_hp(c, self.key, self.dmg, False, dur)
            table = self.table = bool(an.BOSS_LEVELS.get(mob))
            model = an.BOSS_MODEL.get(mob) if table else None
            self.midway = an.caught_midway(c, self.key)
            self.model, self.label = model, label
            self.rate = (an.boss_scale(model, mob, hp) if model else an.BOSS_REGEN.get(mob, 0)) if table else 0
            self.heal = (an.BOSS_HEAL.get(mob) or {}).get("frac", 0.0) if table else 0.0
            if model:
                self.wins = an.overload_windows(c, self.aids, model, 0, c.now + MAX_REFRESH_MS)
                self.born = getattr(c, "_born", {}).get(self.key) if not self.midway else None
            if hp and hp != self.max:
                self.max = hp
                self._rebuild(c)
                return
        self.feed(c)

    def feed(self, c):
        """As curas e as leituras novas entram na conta (antes dos golpes do mesmo passo)."""
        if self.max:
            for t, kind, v in sorted(self._others(c)):
                self._apply(max(t, self.last or t), kind, v)

    def _rebuild(self, c):
        """A vida cheia mudou (a dificuldade deduzida subiu, o Sentido leu): a curva é refeita do começo."""
        self._clear()
        ev = [(h.t, 0, h.dmg) for h in c.hits if h.out and h.dst == self.key and h.dmg > 0]
        for t, kind, v in sorted(ev + self._others(c)):
            self._apply(t, kind, v)

    def value(self, c):
        """dict(frac, hp, max, label, exact, upto, over, dmg) de agora, ou None sem a vida cheia. `over`: a conta
        zerou e o chefe segue de pé (sem tabela, a vida cheia é a da base do jogo, e a de uma instância pode ser
        maior): a vida não se sabe, só o dano visto (`dmg`)."""
        if not self.max:
            return None
        f = self.frac if self.last is None else min(1.0, self.frac + self._gain(self.last, c.now))
        exact = self.read is not None and (self.last_hit is None or self.read[0] >= self.last_hit)
        return dict(frac=f, hp=f * self.max, max=self.max, label=self.label, exact=exact,
                    upto=self.midway and self.read is None, over=not self.table and f <= 0.0 and not exact,
                    dmg=self.dmg)


class Live:
    """O que se acompanha dos chefes de uma gravação. `update` olha só o que entrou desde a última vez."""

    def __init__(self):
        self.i_hit = self.i_use = self.i_cast = 0
        self.last = {}                # 2 (MVP) e 1 (chefe menor) -> (chave do último em que o grupo bateu, a fase
                                      # dele que apanhou, quando)
        self.hp = {}                  # chave do chefe -> Hp
        self.by_boss = {}             # skill -> (t, ms de conjuração ou 0, o chefe que usou, t do começo do episódio)
        self._k = self._is = None

    def _is_boss(self, c, aid):
        """2 = MVP (meter.is_mvp), 1 = chefe menor (a marca do servidor ou a tabela dos chefes), 0 = monstro comum."""
        if aid != self._k:
            rank = 2 if c.is_mvp(aid) else 0
            if not rank:
                e = c.entities.get(aid)
                rank = int(e is not None and e.kind == "mob" and (e.boss == 1 or mob_stats(e.job) is not None))
            self._k, self._is = aid, rank
        return self._is

    def _skill(self, c, t, raw, skill, ms):
        e = c.entities.get(raw)
        if e is None or e.kind != "mob" or not skill:
            return
        key = c.alias.get(raw, raw)
        if not self._is_boss(c, key):
            return
        old = self.by_boss.get(skill)
        ep = t
        if old is not None and old[2] == key:
            if t < old[0]:
                # chegou fora de ordem (os golpes, os usos e as conjurações são lidos uma lista de cada vez): só
                # interessa a conjuração do uso já anotado, que é o começo do mesmo episódio
                if ms and old[0] <= t + ms + CAST_SLACK_MS:
                    self.by_boss[skill] = (old[0], old[1], key, min(old[3], t))
                return
            # o uso que fecha uma conjuração é o mesmo episódio dela (a linha do widget não troca nem toca de novo)
            if old[1] and t <= old[0] + old[1] + CAST_SLACK_MS:
                ep = old[3]
        self.by_boss[skill] = (t, ms, key, ep)

    def update(self, c):
        hits, uses, casts = c.hits, c.uses, c.casts
        if len(hits) < self.i_hit or len(uses) < self.i_use or len(casts) < self.i_cast:
            self.__init__()           # outra gravação no mesmo objeto
        for hp in self.hp.values():
            hp.feed(c)
        n = len(hits)
        for i in range(self.i_hit, n):
            h = hits[i]
            if h.out:
                key = h.dst
                rank = self._is_boss(c, key)
                if rank:
                    self.last[rank] = (key, h.dst_raw, h.t)
                    if h.dmg > 0:
                        hp = self.hp.get(key)
                        if hp is None:
                            hp = self.hp[key] = Hp(key)
                        hp.hit(h.t, h.dmg)
            elif h.skill:
                self._skill(c, h.t, h.raw, h.skill, 0)
        self.i_hit = n
        n = len(uses)
        for i in range(self.i_use, n):
            u = uses[i]
            self._skill(c, u[0], u[2], u[4], 0)
        self.i_use = n
        n = len(casts)
        for i in range(self.i_cast, n):
            u = casts[i]
            self._skill(c, u[0], u[2], u[4], u[5])
        self.i_cast = n

    def target(self, c):
        """(chave do chefe, a fase dele na tela, quando apanhou por último) do chefe da luta agora: aquele em que o
        grupo bateu por último, até BOSS_IDLE_MS atrás e ainda de pé (o de várias fases fica por PHASE_GAP_MS depois
        que uma fase cai). O MVP vale antes do chefe menor (os ajudantes dele não tomam a linha). None sem luta
        contra chefe."""
        now = c.now
        for rank in (2, 1):
            got = self.last.get(rank)
            if got is None or now - got[2] > BOSS_IDLE_MS:
                continue
            key, raw, t = got
            e = c.entities.get(raw)
            died = c.deaths.get(raw)
            dead = died is not None and died >= t - 2000
            phased = e is not None and e.job in meter.PHASED_BOSSES
            if not dead or (phased and now - died <= PHASE_GAP_MS):
                return got
        return None

    def hp_of(self, c, tgt):
        """dict(frac, hp, max, label, exact, upto, over, dmg) do chefe, ou None sem saber a vida dele."""
        st = self.hp.get(tgt[0])
        if st is None:
            st = self.hp[tgt[0]] = Hp(tgt[0])
        st.settle(c)
        return st.value(c)

    def agi_up(self, c, tgt):
        """Quantos ms faltam do Aumentar Agilidade de monstro no chefe da luta (0 = não está)."""
        got = self.by_boss.get(AGIUP)
        if got is None or got[2] != tgt[0]:
            return 0
        return max(0, AGIUP_MS - (c.now - got[0] - got[1]))

    def skill(self, skill):
        """(quando, ms de conjuração, quem usou, começo do episódio) do último uso da skill por um chefe (o da luta
        ou outro à vista); None sem uso."""
        return self.by_boss.get(skill)


def of(c):
    """O acompanhamento dos chefes desta gravação (criado na primeira vez e em dia a cada chamada)."""
    live = getattr(c, "_bosslive", None)
    if live is None:
        live = c._bosslive = Live()
    live.update(c)
    return live
