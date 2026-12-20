# -*- coding: utf-8 -*-
"""O que a faixa aberta de uma linha do widget mostra (o usuário, 2026-12-19: "cada faixa do widget que o jogador
clicar, iria aparecer alguma coisa ... um breakdown com mais informações"; "tome cuidado para não deixar pesado").

Só contas, sem tela: cada função devolve as linhas prontas, [(texto, tom)], com os tons "fg", "muted", "good" e "bad"
(quem desenha é o ui_rowinfo). Nada aqui roda sem uma faixa aberta. A da habilidade soma os golpes aos poucos
(SkillWatch: cada olhada só percorre os golpes novos); as da XP partem da conta que a aba XP já fez (xp.estimate,
guardada) e são refeitas pelo widget no máximo uma vez por segundo.

As quatro linhas de ritmo mostram coisas diferentes (o usuário, 2026-12-19: "XP por hora e por minuto mostram a mesma
coisa"): a do minuto fala dos minutos (o melhor, os sem XP, a oscilação, quantos abates e quanto vale cada um), a da
hora fala das horas (hora a hora, o histórico do mapa, as pausas), a do próximo nível diz de que ritmo a previsão
depende e onde foi o tempo ("se você manter esse ritmo, falta tanto tempo"; "o seu ritmo tá ruim porque você tá
ficando muito tempo parado, tá matando muito monstro individual") e a dos abates traz o histórico do mapa e um
comentário pelo ritmo ("pode colocar algo jocoso, uma brincadeira mesmo")."""
import bisect
import collections
import time

import meter
import quests
import xp
from fmt import dec, full, num
from i18n import _

USE_MS = 150                  # golpes da mesma habilidade a menos disto um do outro são o mesmo uso (área, vários hits)
RECENT_MIN = 10               # "os últimos 10 min" das faixas da XP e dos abates
CHART_MIN = 30                # os minutos do gráfico da faixa do ritmo
MAX_LINES = 4                 # a faixa aberta tem quatro linhas
FEED_MAX = 60000              # golpes percorridos por olhada, no máximo (a sessão de muitas horas vem aos pedaços)
BLOCK_MIN = 10                # a faixa da XP por hora desenha blocos de 10 min
FIGHT_GAP_MS = 3000           # golpes e habilidades a menos disto um do outro são a mesma luta (cabe uma conjuração)
FIGHT_TAIL_MS = 500           # ...e cada luta ganha isto depois do último golpe
WAVE_MS = 600                 # abates a menos disto um do outro caíram juntos (a mesma área)
SLOW_IDLE, SLOW_WALK, SLOW_DEAD, SLOW_SOLO = 0.20, 0.35, 0.05, 0.50   # a partir daqui cada coisa "segura o ritmo"
SOLO_MIN_KILLS = 20           # ...e o "um monstro por vez" só com este tanto de abates no trecho
JOKE_MIN_KILLS, JOKE_MIN_MS = 30, 180000    # o comentário dos abates só depois de 30 abates e 3 min
JOKE_MIN_HOUR = 100.0                       # e com 100 abates por hora: fora o suporte e quem ainda se prepara
JOKE_TURN_MS = 180000                       # as duas frases do grupo abaixo de 10 por minuto se revezam a cada 3 min
JOKE_SAMPLES = 24                           # "em grupo" = metade destes instantes da visão com o grupo valendo
MIRACLE_JOBS = frozenset((4047, 4048, 4239, 4302))    # as classes do Milagre: a frase do milagre seria ao pé da letra
HIST_MIN_KILLS, HIST_MIN_MS = 30, 300000    # sessões do histórico que entram na comparação: 30 abates e 5 min
ETA_SLOTS = 5                 # a faixa do próximo nível é mais alta: a barra do tempo, a legenda e as linhas
KILLS_SLOTS = 5               # a dos abates também: o comentário tem a linha dele, e as outras quatro seguem
KILLS_LINES = 5
LINE_CAP = 7                  # na aba XP a frase que não cabe desce de linha e a faixa cresce: até tantas linhas
MAX_SLOTS = 6                 # ...e até tantas linhas do widget


def _share(part, whole):
    return "%.0f%%" % (100.0 * part / whole) if whole else "0%"


# ------------------------------------------------------------------ a habilidade (aba Habilidades)

class SkillWatch:
    """Os números de uma habilidade de quem grava na visão (desde `lo`, ms; None = a gravação inteira), somados aos
    poucos: a primeira olhada percorre os golpes uma vez e as seguintes só os novos. `key` = (rótulo da invocação ou
    "", número da habilidade), a mesma chave das linhas da aba (meter.snapshot)."""

    def __init__(self, c, key, lo):
        self.c, self.key, self.lo = c, key, lo
        self.hits = c.hits
        self.pos = self.cpos = 0
        self.n = self.total = self.crits = self.miss = self.multi = 0
        self.uses = self.targets = 0
        self.best = 0
        self.low = None
        self.by = collections.Counter()       # monstro (tipo) -> dano
        self.casts = self.cast_ms = 0
        self._t = None                        # o último golpe (para juntar os de um mesmo uso)
        self._seen = set()                    # os alvos do uso em andamento
        self._kind = {}                       # alvo -> tipo de monstro (ou o nome dele)

    def same(self, c, key, lo):
        return self.c is c and self.key == key and self.lo == lo and self.hits is c.hits and self.pos <= len(c.hits)

    def feed(self, hi=None, budget=FEED_MAX):
        """Soma os golpes novos (até `hi`, ms; None = todos), no máximo `budget` por olhada. True quando chegou ao
        fim (False: ainda falta, a próxima olhada continua de onde esta parou)."""
        c = self.c
        label, sid = self.key
        me, lo = c.me, self.lo
        hits = self.hits
        i, n = self.pos, len(hits)
        done = n - i <= budget
        if not done:
            n = i + budget
        kind = self._kind
        while i < n:
            h = hits[i]
            if hi is not None and h.t > hi:
                break
            i += 1
            if not h.out or h.src != me or h.skill != sid or (lo is not None and h.t < lo):
                continue
            if (h.raw == me) != (not label) or (label and c.name_of(h.raw) != label):
                continue
            if self._t is None or h.t - self._t > USE_MS:
                self.uses += 1
                self.targets += len(self._seen)
                self._seen = set()
            self._t = h.t
            self._seen.add(h.dst_raw)
            self.n += 1
            self.multi += h.hits or 1
            if h.miss:
                self.miss += 1
            if h.crit:
                self.crits += 1
            d = h.dmg
            if d > 0:
                self.total += d
                if d > self.best:
                    self.best = d
                if self.low is None or d < self.low:
                    self.low = d
                k = kind.get(h.dst)
                if k is None:
                    k = kind[h.dst] = c.target_mob(h.dst) or c.name_of(h.dst)
                self.by[k] += d
        self.pos = i
        casts = c.casts
        j, m = self.cpos, len(casts)
        while j < m:
            t, src, _raw, _dst, skill, ms = casts[j]
            if hi is not None and t > hi:
                break
            j += 1
            if src == me and skill == sid and not label and (lo is None or t >= lo):
                self.casts += 1
                self.cast_ms += ms
        self.cpos = j
        return done

    def top_target(self):
        """(nome, dano) do monstro que mais levou dano desta habilidade, ou None."""
        if not self.by:
            return None
        k, v = max(self.by.items(), key=lambda kv: kv[1])
        return (self.c.job_name(k) if isinstance(k, int) else k) or "?", v


def skill_lines(w, row):
    """As linhas da faixa de uma habilidade: `w` = SkillWatch já alimentado, `row` = a linha dela no snapshot."""
    if not w.n:
        return [(_("Ainda sem golpes desta habilidade nesta visão."), "muted")]
    if w.total:
        landed = max(1, w.n - w.miss)
        first = _("Média %s · maior %s") % (num(w.total / float(landed)), num(w.best))
        if w.low is not None and w.low < w.best:
            first += " · " + _("menor %s") % num(w.low)
    else:
        first = _("Nenhum golpe com dano até agora.")
    out = [(first, "fg")]
    act = row.get("active_ms") or 0
    bits = [_("1 uso") if w.uses == 1 else _("%s usos") % full(w.uses)]
    if w.uses > 1 and act > 0:
        bits.append(_("1 a cada %s s") % dec("%.2f" % (act / 1000.0 / w.uses)))
    per = (w.targets + len(w._seen)) / float(w.uses or 1)
    if per >= 1.15:
        bits.append(_("%s alvos por uso") % dec("%.1f" % per))
    out.append((" · ".join(bits), "muted"))
    bits = []
    if w.crits:
        bits.append(_("críticos %s") % _share(w.crits, w.n))
    if w.miss:
        bits.append(_("erros %s (%s)") % (full(w.miss), _share(w.miss, w.n)))
    if w.multi > 1.05 * w.n:
        bits.append(_("%s hits por golpe") % dec("%.1f" % (w.multi / float(w.n))))
    if w.casts and w.cast_ms >= 50 * w.casts:
        bits.append(_("conjuração %s s") % dec("%.2f" % (w.cast_ms / 1000.0 / w.casts)))
    if bits:
        text = " · ".join(bits)
        out.append((text[:1].upper() + text[1:], "muted"))
    top = w.top_target()
    last = []
    if top is not None and w.total:
        last.append(_("Mais dano em %s (%s)") % (top[0], _share(top[1], w.total)))
    if act > 0 and w.total:
        last.append(_("%s/s enquanto usa") % num(w.total * 1000.0 / act))
    if last:
        out.append((" · ".join(last), "muted"))
    return out[:MAX_LINES]


# ------------------------------------------------------------------ a aba XP

def _rate(c, per_hour):
    """Um ritmo de XP por hora como a aba mostra: em % do nível quando o jogo disse quanto falta, senão o número."""
    nxt = c.session.next_exp
    if nxt:
        return dec("%.2f%%/h" % (100.0 * per_hour / nxt))
    return _("%s/h") % num(per_hour)


def _minutes(c, cfg, rng, est):
    """A XP de cada minuto da visão, na mesma escala do total da aba (no grupo com a divisão igual o total vem das
    leituras ou das subidas, e os abates vistos dão só a forma)."""
    rows, _est = xp.timeline(c, cfg, rng)
    vals = [v for _t, v, _acc in rows]
    seen = sum(vals)
    if seen > 0 and est.get("xp"):
        k = est["xp"] / seen
        if abs(k - 1.0) > 1e-9:
            vals = [v * k for v in vals]
    return vals


def _per_min(c, v):
    """Um ritmo de XP por minuto: em % do nível quando o jogo disse quanto falta, senão o número."""
    nxt = c.session.next_exp
    if nxt:
        return dec("%.3f%%/min" % (100.0 * v / nxt))
    return _("%s/min") % num(v)


def _amount(c, v):
    """Uma quantidade de XP: em % do nível quando o jogo disse quanto falta, senão o número."""
    nxt = c.session.next_exp
    return dec("%.2f%%" % (100.0 * v / nxt)) if nxt else num(v)


def _vs_avg(text, last, whole):
    """`text` com a comparação do trecho recente com a média: (texto, tom)."""
    diff = (last / whole - 1.0) if whole > 0 else 0.0
    if abs(diff) >= 0.05:
        text += " · " + ((_("▲ %s acima da média") if diff > 0 else _("▼ %s abaixo da média"))
                         % ("%.0f%%" % (100 * abs(diff))))
        return text, "good" if diff > 0 else "bad"
    return text + " · " + _("≈ na média"), "fg"


def per_min(c, cfg, rng, est):
    """A faixa de "XP por minuto": os minutos (o ritmo de agora, o melhor, os sem XP, a oscilação e a conta abates ×
    XP de cada um). (linhas, extra com os minutos do gráfico)."""
    if est.get("per_min") is None:
        return [(_("O ritmo aparece depois de 1 minuto de gravação."), "muted")], {}
    vals = _minutes(c, cfg, rng, est)
    out = []
    avg = est["per_min"]
    if len(vals) > RECENT_MIN:
        last = sum(vals[-RECENT_MIN:]) / float(RECENT_MIN)
        out.append(_vs_avg(_("Últimos %d min: %s") % (RECENT_MIN, _per_min(c, last)), last, avg))
    done = vals[:-1] if len(vals) > 1 else vals          # o último minuto ainda está correndo
    if len(done) >= 3:
        best = max(range(len(done)), key=done.__getitem__)
        text = _("Melhor minuto: %s (aos %d min)") % (_per_min(c, done[best]), best + 1)
        empty = sum(1 for v in done if v <= 0)
        if empty:
            text += " · " + _("minutos sem XP: %d de %d") % (empty, len(done))
        out.append((text, "muted"))
    live_min = sorted(v for v in done if v > 0)
    if len(live_min) >= 8:
        lo, hi = live_min[len(live_min) // 4], live_min[(3 * len(live_min)) // 4]
        out.append((_("Metade dos minutos: de %s a %s") % (_per_min(c, lo), _per_min(c, hi)), "muted"))
    kpm = est.get("kills_per_min")
    if kpm and avg > 0:
        out.append((_("A conta: %s abates/min × %s por abate") % (dec("%.1f" % kpm), _amount_small(c, avg / kpm)),
                    "muted"))
    return out[:MAX_LINES], dict(chart=vals[-CHART_MIN:], recent=RECENT_MIN)


def _amount_small(c, v):
    """A XP de um abate: em % do nível com as casas que mostram algo, senão o número."""
    nxt = c.session.next_exp
    if not nxt:
        return num(v)
    p = 100.0 * v / nxt
    return dec(("%.4f%%" if p < 0.01 else "%.3f%%") % p)


def map_history(c, hist, skip=None):
    """As sessões de farm do histórico (history.farm_record) no mapa de agora: (sessões, True se são só as da classe
    de quem grava). Entram as de HIST_MIN_KILLS abates e HIST_MIN_MS; a gravação aberta (chave `skip`) fica de fora.
    Havendo sessões da mesma classe, só elas (o ritmo de um mapa muda muito de classe para classe)."""
    here = xp.map_key(c.map or c.session.map or "")
    rows = [r for r in (hist or ()) if r.get("map") == here and r.get("key") != skip
            and (r.get("kills") or 0) >= HIST_MIN_KILLS and (r.get("dur") or 0) >= HIST_MIN_MS]
    same = [r for r in rows if r.get("job") == c.session.job]
    return (same, True) if same else (rows, False)


def _history_line(rows, same, field, fmt, mine=None):
    """A linha do histórico do mapa para `field` (kills_per_min ou per_hour): (texto, tom) ou None."""
    vals = [r[field] for r in rows if r.get(field)]
    if not vals:
        return None
    head = ((_("Neste mapa com esta classe, 1 sessão") if len(vals) == 1 else
             _("Neste mapa com esta classe, %d sessões") % len(vals)) if same else
            (_("Neste mapa, 1 sessão de outra classe") if len(vals) == 1 else
             _("Neste mapa, %d sessões de outras classes") % len(vals)))
    avg = sum(vals) / float(len(vals))
    if len(vals) == 1:
        text = "%s: %s" % (head, fmt(vals[0]))
    else:
        text = "%s: %s" % (head, _("média %s · melhor %s") % (fmt(avg), fmt(max(vals))))
    tone = "muted"
    if mine:
        if mine > max(vals):
            text += " · " + _("esta é a melhor")
            tone = "good"
        elif len(vals) > 1 and abs(mine / avg - 1.0) >= 0.05:
            text += " · " + ((_("esta: ▲ %s acima da média") if mine > avg else _("esta: ▼ %s abaixo da média"))
                             % ("%.0f%%" % (100 * abs(mine / avg - 1.0))))
            tone = "good" if mine > avg else "bad"
    return text, tone


def per_hour(c, cfg, rng, est, hist=None, skip=None):
    """A faixa de "XP por hora": as horas (hora a hora, ou de 10 em 10 min na primeira), o histórico do mapa, as pausas
    e de quanto em quanto tempo sobe um nível. (linhas, extra com os blocos de 10 min do gráfico)."""
    if est.get("per_min") is None:
        return [(_("O ritmo aparece depois de 1 minuto de gravação."), "muted")], {}
    vals = _minutes(c, cfg, rng, est)
    out = []
    n = len(vals)
    if n > 60:
        hours = [(sum(vals[i:i + 60]), min(60, n - i)) for i in range(0, n, 60)]
        shown = hours[-4:]
        first = len(hours) - len(shown)
        parts = []
        for k, (v, mins) in enumerate(shown, first + 1):
            text = _("%dª %s") % (k, _amount(c, v))
            if mins < 60:
                text += " " + _("(em %d min)") % mins
            parts.append(text)
        out.append((_("Hora a hora: %s") % " · ".join(parts), "fg"))
    elif n > BLOCK_MIN:
        blocks = [(sum(vals[i:i + BLOCK_MIN]), min(BLOCK_MIN, n - i)) for i in range(0, n, BLOCK_MIN)]
        parts = [_amount(c, v) + ((" " + _("(em %d min)") % mins) if mins < BLOCK_MIN else "") for v, mins in blocks]
        out.append((_("De 10 em 10 min: %s") % " · ".join(parts), "fg"))
    rows, same = map_history(c, hist, skip)
    line = _history_line(rows, same, "per_hour", lambda v: _("%s/h") % num(v), est["per_min"] * 60.0)
    if line:
        out.append(line)
    span = est.get("span") or 0
    if span > 0:
        act = xp.active_ms(c, rng if rng is not None else (0, c.now))
        if span - act >= 60000:
            out.append((_("Caçando %s de %s · pausas: %s") % (xp.span_text(act), xp.span_text(span),
                                                             xp.span_text(span - act)), "muted"))
        else:
            out.append((_("Caçando o tempo todo (%s)") % xp.span_text(span), "muted"))
    pr = xp.progress(c, cfg)
    if pr is not None and pr.get("need") and est["per_min"] > 0:
        out.append((_("Neste ritmo: um nível a cada %s") % xp.span_text(pr["need"] / est["per_min"] * 60000.0),
                    "muted"))
    blocks = [sum(vals[i:i + BLOCK_MIN]) for i in range(0, n, BLOCK_MIN)][-CHART_MIN:]
    return out[:MAX_LINES], dict(chart=blocks, recent=1)


# --- onde foi o tempo (a faixa do próximo nível)

def _merge(spans):
    """Trechos [a, b] unidos e em ordem."""
    out = []
    for a, b in sorted(spans):
        if b <= a:
            continue
        if out and a <= out[-1][1]:
            if b > out[-1][1]:
                out[-1][1] = b
        else:
            out.append([a, b])
    return out


def _minus(spans, cut):
    """`spans` sem o que está em `cut` (as duas listas já unidas e em ordem)."""
    out, j = [], 0
    for a, b in spans:
        while j < len(cut) and cut[j][1] <= a:
            j += 1
        k = j
        while k < len(cut) and cut[k][0] < b:
            if cut[k][0] > a:
                out.append([a, cut[k][0]])
            a = max(a, cut[k][1])
            k += 1
        if a < b:
            out.append([a, b])
    return out


def _total(spans):
    return sum(b - a for a, b in spans)


def time_split(c, t0, t1):
    """Onde foi o tempo de quem grava entre t0 e t1 (ms): {"fight": batendo (golpes, habilidades, conjurações e itens
    pegos a menos de FIGHT_GAP_MS um do outro), "walk": andando sem bater ou se deslocando com skill, "dead": da morte
    até voltar a agir, "idle": o resto}. Os quatro somam t1 - t0. Usa o registro leve do medidor (act_t e hop_t), que
    vale mesmo com o dano contado só nos MVPs; percorre só o trecho pedido.

    Cada instante vale até o seguinte (se ele vem a menos de FIGHT_GAP_MS) ou por FIGHT_TAIL_MS: o do golpe é luta, o
    da skill que só desloca (meter.MOVE_SKILLS: Passo Etéreo, Teleporte, Salto...) é andar. Antes essas skills
    entravam como golpe e quem caça pulando de monstro em monstro via "Batendo 98%" (o usuário, 2026-12-20)."""
    span = max(0, t1 - t0)
    out = dict(fight=0, walk=0, dead=0, idle=span)
    if span <= 0:
        return out
    clip = lambda a, b: [max(a, t0), min(b, t1)]         # noqa: E731
    acts = getattr(c, "act_t", None) or []
    hops = getattr(c, "hop_t", None) or []
    fight, hop = [], []
    i, i1 = bisect.bisect_left(acts, t0 - FIGHT_GAP_MS), bisect.bisect_right(acts, t1)
    j, j1 = bisect.bisect_left(hops, t0 - FIGHT_GAP_MS), bisect.bisect_right(hops, t1)
    cur = None                                           # [lista do trecho aberto, começo dele, último instante]
    while i < i1 or j < j1:
        if j >= j1 or (i < i1 and acts[i] <= hops[j]):
            t, into = acts[i], fight
            i += 1
        else:
            t, into = hops[j], hop
            j += 1
        if cur is not None:
            if t - cur[2] <= FIGHT_GAP_MS:
                if cur[0] is into:
                    cur[2] = t
                    continue
                cur[0].append(clip(cur[1], t))           # mudou de bater para deslocar (ou o contrário): fecha aqui
            else:
                cur[0].append(clip(cur[1], cur[2] + FIGHT_TAIL_MS))
        cur = [into, t, t]
    if cur is not None:
        cur[0].append(clip(cur[1], cur[2] + FIGHT_TAIL_MS))
    me = c.me
    ts, ev = c.pos_t.get(me) or [], c.pos_ev.get(me) or []
    step = c.speed.get(me) or 150
    walk = []
    for k in range(max(0, bisect.bisect_left(ts, t0) - 1), min(len(ev), bisect.bisect_right(ts, t1))):
        t, x0, y0, x1, y1 = ev[k]
        cells = max(abs(x1 - x0), abs(y1 - y0))
        if cells:
            end = t + cells * step
            if k + 1 < len(ev):
                end = min(end, ev[k + 1][0])
            walk.append(clip(t, end))
    dead = []
    for t, aid in c.death_log:
        if aid != me or t >= t1:
            continue
        i, j, k = bisect.bisect_right(acts, t), bisect.bisect_right(ts, t), bisect.bisect_right(hops, t)
        back = min(acts[i] if i < len(acts) else t1, ts[j] if j < len(ts) else t1, hops[k] if k < len(hops) else t1)
        if back > t0:
            dead.append(clip(t, back))
    dead = _merge(dead)
    fight = _minus(_merge(fight), dead)
    walk = _minus(_minus(_merge(walk + hop), dead), fight)
    out.update(fight=_total(fight), walk=_total(walk), dead=_total(dead))
    out["idle"] = max(0, span - out["fight"] - out["walk"] - out["dead"])
    return out


def waves(times):
    """Os abates em levas (os que caíram a menos de WAVE_MS um do outro): (levas, abates que caíram sozinhos)."""
    n = solo = size = 0
    last = None
    for t in times:
        if last is not None and t - last <= WAVE_MS:
            size += 1
        else:
            if size == 1:
                solo += 1
            n += 1
            size = 1
        last = t
    if size == 1:
        solo += 1
    return n, solo


def slow(c, split, times):
    """A linha "o que segura o ritmo" de um trecho (time_split e os instantes dos abates dele): (texto, tom) ou None."""
    span = float(sum(split.values()))
    if span <= 0:
        return None
    why = []
    if split["idle"] / span >= SLOW_IDLE:
        why.append(_("%s do tempo parado") % _share(split["idle"], span))
    if split["walk"] / span >= SLOW_WALK:
        why.append(_("%s do tempo andando") % _share(split["walk"], span))
    if split["dead"] / span >= SLOW_DEAD:
        why.append(_("%s do tempo morto") % _share(split["dead"], span))
    if len(times) >= SOLO_MIN_KILLS:
        _n, solo = waves(times)
        if solo / float(len(times)) >= SLOW_SOLO:
            why.append(_("%s dos abates de um monstro por vez") % _share(solo, len(times)))
    if why:
        return _("O que segura o ritmo: %s") % " · ".join(why), "bad"
    if split["fight"] / span >= 0.6:
        return _("Ritmo cheio: %s do tempo batendo") % _share(split["fight"], span), "good"
    return None


def bands(split):
    """As partes do tempo para a barra colorida: [(chave, rótulo, ms)], só as que existem."""
    return [(k, label, split[k]) for k, label in (("fight", _("Batendo")), ("walk", _("Andando")),
                                                 ("idle", _("Parado")), ("dead", _("Morto"))) if split.get(k, 0) > 0]


def total(c, cfg, rng, est):
    """A faixa de "XP estimada" (ou "XP ganha", "XP nesta luta"): de onde ela veio."""
    tot = est.get("xp") or 0.0
    if tot <= 0:
        return [(_("Ainda sem XP nesta visão."), "muted")]
    parts = [(_("abates"), est.get("kill_xp") or 0.0), (_("missões"), est.get("quest_xp") or 0.0),
             (_("MVP"), est.get("mvp_xp") or 0.0)]
    rest = tot - sum(v for _n, v in parts)
    if rest > 0.005 * tot:
        parts.append((_("grupo") if c.party else _("outras fontes"), rest))
    out = [(_("De onde veio: %s") % " · ".join("%s %s" % (n, _share(v, tot)) for n, v in parts if v > 0), "fg")]
    by = collections.Counter()
    known = 0
    for r in est.get("rows") or ():
        if r.get("total"):
            by[r["mob"]] += r["total"]
            known += 1
    seen = float(sum(by.values()))
    if seen > 0:
        top = by.most_common(2)
        out.append((_("Mais XP: %s") % " · ".join("%s %s" % (c.job_name(m) or "?", _share(v, seen)) for m, v in top),
                    "muted"))
        out.append((_("Média por abate: %s · %s abates com XP") % (num(seen / known), full(known)), "muted"))
    pr = xp.progress(c, cfg)
    if pr is not None and pr.get("need"):
        out.append((_("O nível %d pede %s de XP") % (pr["level"], full(pr["need"])), "muted"))
    return out[:MAX_LINES]


def eta(c, cfg, rng, est, live=False):
    """A faixa de "Até o próximo nível": de que ritmo a previsão depende, onde foi o tempo desse trecho (a barra
    colorida, como o "Onde foi o tempo" da produção) e o que segura o ritmo; depois quanto falta e a conta com o
    ritmo da sessão inteira. (linhas, extra com as partes da barra)."""
    pr = xp.progress(c, cfg)
    ms, left = xp.time_to_level(c, cfg)
    if pr is None or not pr.get("need"):
        return [(_("A previsão aparece com 10 min de farm ou 1% do nível."), "muted")], {}
    if ms is None:
        left = max(0.0, pr["need"] - pr["xp"])
    out, extra = [], {}
    if ms:
        text = _("Se você mantiver o ritmo dos últimos %d min: %s até o nível %d") % (
            RECENT_MIN, xp.span_text(ms), pr["level"] + 1)
        if live:
            when = time.localtime(time.time() + ms / 1000.0)
            text += " · " + _("sobe por volta das %s") % time.strftime("%H:%M", when)
        out.append((text, "good"))
    elif ms is None:
        out.append((_("A previsão aparece com 10 min de farm ou 1% do nível.") if xp.warming_up(c, cfg)
                    else _("Sem abates com XP nos últimos 10 min: sem previsão agora."), "muted"))
    win = xp.recent_range(c, cfg)              # o trecho que dá o ritmo da previsão
    if win and win[1] - win[0] >= 60000:
        split = time_split(c, win[0], win[1])
        extra["bands"] = bands(split)
        times = sorted(r["t"] for r in (est.get("rows") or ()) if win[0] <= r["t"] <= win[1])
        why = slow(c, split, times)
        if why:
            out.append(why)
    out.append((_("Faltam %s de XP (%s do nível)") % (full(left), dec("%.1f%%" % (100.0 * left / pr["need"]))), "fg"))
    if est.get("per_min") and left > 0:
        out.append((_("Pelo ritmo da sessão inteira: %s") % xp.span_text(left / est["per_min"] * 60000.0), "muted"))
    rows = [r for r in (est.get("rows") or ()) if r.get("total")]
    if rows and left > 0:
        recent = rows[-200:]
        avg = sum(r["total"] for r in recent) / float(len(recent))
        if avg > 0:
            out.append((_("Cerca de %s abates como os de agora") % full(max(1, int(round(left / avg)))), "muted"))
    lost = pr.get("deaths") or 0
    if lost:
        out.append((_deaths(lost), "muted"))
    return out[:MAX_LINES], extra


def kill_joke(kpm, group=False, job=None, job_name=None, turn=0):
    """O comentário dos abates pelo ritmo, com os textos do usuário (2026-12-20): (texto, tom), ou None abaixo de 100
    abates por hora ("Isso exclui personagens de suporte e em preparação"). O grupo tem degraus mais baixos ("Em grupo
    os jogadores param mais para esperar buffs"): 10, 20, 30 e 50 por minuto; solo, 20, 40, 60 e 80. Em grupo abaixo
    de 10 a frase do grupo se reveza com a do milagre (`turn` par ou ímpar). A do milagre leva o nome da classe; nas
    classes que têm o Milagre de verdade (Mestre Estelar, Mestre Celestial e o Mestre Taekwon) ela seria ao pé da
    letra: solo entra "Poderia ser pior, só que não." e em grupo ficam só as frases do grupo. "Procar" é de
    propósito (o usuário: "Deixe procar o milagre mesmo. É como os brasileiros falam"): não corrigir."""
    if kpm is None or kpm * 60.0 < JOKE_MIN_HOUR:
        return None
    literal = job in MIRACLE_JOBS
    miracle = ((_("Poderia ser pior, só que não."), "bad") if literal or not job_name
               else (_("Tá tentando procar milagre de %s LOL?") % job_name, "bad"))
    if group:
        if kpm < 10:
            return miracle if turn % 2 and not literal else (_("Vão te chutar do grupo."), "bad")
        if kpm < 20:
            return _("Ritmo de passeio: coitado do seu grupo."), "muted"
        if kpm < 30:
            return _("Ok. O papo tá bom pelo menos?"), "fg"
        if kpm < 50:
            return _("Salvando a XP do grupo."), "good"
        return _("Se você sair o Cardeal chora."), "good"
    if kpm < 20:
        return miracle
    if kpm < 40:
        return _("Farmando fofo, fofinho."), "muted"
    if kpm < 60:
        return _("Ainda não impressiona, mas aceitável."), "fg"
    if kpm < 80:
        return _("Corre Forrest, corre."), "good"
    return _("Tá, mas e as namoradinhas?"), "good"


def in_group(c, t0, t1):
    """A visão foi em "grupo normal" (o usuário, 2026-12-20: a divisão igual ligada e outro membro no mesmo mapa,
    `xp.party_now`)? Vale quando metade dos instantes olhados (JOKE_SAMPLES, espalhados pela visão) estava assim."""
    if getattr(c, "share_at", None) is None or t1 <= t0:
        return False
    step = (t1 - t0) / float(JOKE_SAMPLES)
    hits = sum(1 for i in range(JOKE_SAMPLES) if xp.party_now(c, int(t0 + (i + 0.5) * step)))
    return hits * 2 >= JOKE_SAMPLES


def kills(c, cfg, rng, est, hist=None, skip=None):
    """A faixa de "Abates": o ritmo, o comentário por ele (numa linha só dele: ao lado do atalho "Ver na análise" a
    frase saía cortada), o histórico do mapa (a média e a melhor sessão), por monstro, e o ritmo de agora com o
    melhor minuto (ou o aviso dos abates sem XP conhecida)."""
    rows = est.get("rows") or ()
    if not rows:
        return [(_("Nenhum abate seu nesta visão."), "muted")]
    out = []
    n = len(rows)
    t0 = rng[0] if rng else 0
    t1 = rng[1] if rng else c.now
    kpm = est.get("kills_per_min")
    if kpm is not None and n >= JOKE_MIN_KILLS and t1 - t0 >= JOKE_MIN_MS:
        out.append((_("%s abates por minuto") % dec("%.1f" % kpm), "fg"))
        job = getattr(c.session, "job", None)
        # (c.job_name é o nome de um tipo de monstro; o da classe de quem grava é o meter.job_name)
        joke = kill_joke(kpm, in_group(c, t0, t1), job, meter.job_name(job) if job is not None else None,
                         int(t1 // JOKE_TURN_MS))
        if joke:
            out.append(joke)
    hrows, same = map_history(c, hist, skip)
    line = _history_line(hrows, same, "kills_per_min", lambda v: _("%s/min") % dec("%.1f" % v), kpm)
    if line:
        out.append(line)
    elif hist is not None:
        out.append((_("Ainda sem outras sessões deste mapa no histórico."), "muted"))
    by = collections.Counter(r["mob"] for r in rows)
    top = by.most_common(2)
    text = " · ".join("%s %s (%s)" % (c.job_name(m) or "?", full(k), _share(k, n)) for m, k in top)
    rest = n - sum(k for _m, k in top)
    if rest > 0:
        text += " · " + _("outros %s") % _share(rest, n)
    out.append((text, "fg"))
    unknown = collections.Counter(r["mob"] for r in rows if r["xp"] is None)
    if unknown:
        names = ", ".join((c.job_name(m) or "?") for m, _k in unknown.most_common(2))
        out.append((_("%s sem XP conhecida: %s") % (full(sum(unknown.values())), names), "bad"))
    per = collections.Counter(int((r["t"] - t0) // 60000) for r in rows)
    text = _("Melhor minuto: %d abates") % max(per.values())
    if t1 - t0 > RECENT_MIN * 60000 and kpm is not None:
        last = sum(1 for r in rows if r["t"] >= t1 - RECENT_MIN * 60000) / float(RECENT_MIN)
        text = _("Últimos %d min: %s/min") % (RECENT_MIN, dec("%.1f" % last)) + " · " + text
    out.append((text, "muted"))
    return out[:KILLS_LINES]


def _deaths(n):
    return (_("1 morte sem seguro já descontada") if n == 1 else _("%d mortes sem seguro já descontadas") % n)


def level(c, cfg):
    """A faixa de "Nível N" (num replay que já acabou: gravando, o clique abre a leitura da barra)."""
    pr = xp.progress(c, cfg)
    out = []
    if pr is not None and pr.get("need"):
        out.append((_("%s de %s de XP neste nível") % (num(min(pr["xp"], pr["need"])), num(pr["need"])), "fg"))
    ups = list(getattr(c, "level_ups", ()) or ())
    if ups:
        out.append(((_("Subiu 1 nível nesta gravação: %d → %d") % (c.session.base_level or 0, ups[-1][1]))
                    if len(ups) == 1 else
                    (_("Subiu %d níveis nesta gravação: %d → %d") % (len(ups), c.session.base_level or 0, ups[-1][1])),
                    "good"))
    else:
        out.append((_("Nenhuma subida de nível nesta gravação."), "muted"))
    if pr is not None and pr.get("deaths"):
        out.append((_deaths(pr["deaths"]), "muted"))
    top = xp.max_level(c.session.job)
    if top:
        out.append((_("Nível máximo da classe: %d") % top, "muted"))
    return out[:MAX_LINES]


def party(c, cfg, rng, est):
    """A faixa de "XP vinda do grupo" (ou "XP sem abate à vista")."""
    o = est.get("origin") or {}
    tot = float(sum(o.values()))
    if tot <= 0:
        return []
    mine = tot - o.get("party", 0) - o.get("far", 0)
    out = [(_("Dos seus abates: %s (%s)") % (num(mine), _share(mine, tot)), "fg")]
    if c.party or o.get("party"):
        out.append((_("Do grupo à vista: %s · longe da tela: %s") % (num(o.get("party", 0)), num(o.get("far", 0))),
                    "muted"))
        out.append((_("Membros do grupo neste mapa agora: %d") % xp.party_on_map(c, c.now), "muted"))
    else:
        out.append((_("Sem abate à vista: %s · prêmios de NPC e outras fontes") % num(o.get("far", 0)), "muted"))
    return out[:MAX_LINES]


def quest_list(c, cfg, rng, est):
    """A faixa de "XP de missões" e de "Missões entregues": cada entrega do recorte."""
    out = []
    qs = est.get("quests") or ()
    for q in qs[-MAX_LINES:] if len(qs) <= MAX_LINES else qs[-(MAX_LINES - 1):]:
        name = quests.title(q["quest"])
        out.append((("%s: +%s" % (name, num(q["xp"]))) if q.get("xp") else _("%s: XP ainda não conhecida") % name,
                    "fg" if q.get("xp") else "muted"))
    if len(qs) > MAX_LINES:
        out.insert(0, (_("%d entregas · as últimas:") % len(qs), "muted"))
    return out[:MAX_LINES]


def mvp(c, cfg, rng, est):
    """A faixa de "XP de MVP": cada bônus de MVP do recorte, como o jogo mandou (sem os bônus da conta)."""
    got = [(t, v) for t, v in getattr(c, "mvp_exp", ()) if v > 0 and (rng is None or rng[0] <= t <= rng[1])]
    out = [(_("Bônus de MVP aos %s: %s de XP") % (xp.span_text(t) if t >= 60000 else _("%d s") % (t // 1000), full(v)),
            "fg") for t, v in got[-(MAX_LINES - 1):]]
    out.append((_("O valor é o do jogo, antes dos bônus da conta."), "muted"))
    return out[:MAX_LINES]


def hunt(c, cfg, est, quest):
    """A faixa de uma caça de missão: cada objetivo, quanto falta no ritmo de agora e a recompensa."""
    h = next((x for x in xp.hunts(c) if x["quest"] == quest), None)
    if h is None:
        return [(_("Missão entregue ou sem progresso nesta gravação."), "muted")]
    names = xp.hunt_targets(h)
    bits = []
    for k, (p, name) in enumerate(zip(h["parts"], names), 1):
        name = name or _("Objetivo %d") % k
        if p is None:
            bits.append("%s ?" % name)
        elif p[1] <= 0:
            bits.append("%s %d/?" % (name, p[0]))
        else:
            bits.append("%s %d/%d" % (name, p[0], p[1]))
    out = [(" · ".join(bits), "fg")]
    rows = est.get("rows") or ()
    t1 = c.now
    recent = [r for r in rows if r["t"] >= t1 - RECENT_MIN * 60000]
    mins = min(RECENT_MIN, max(1.0, t1 / 60000.0))
    left_ms, known, open_ = 0.0, True, False
    for p, mob, place in zip(h["parts"], h["mobs"], h["places"]):
        if p is None or p[1] <= 0:
            known, open_ = False, True
            continue
        need = p[1] - p[0]
        if need <= 0:
            continue
        open_ = True
        k = sum(1 for r in recent if place or (mob and r["mob"] == mob))
        if not k:
            known = False
            continue
        left_ms += need / (k / mins) * 60000.0
    if h["done"]:
        out.append((_("Pronta: é só entregar."), "good"))
    elif not open_:
        out.append((_("Os objetivos conhecidos estão completos."), "good"))
    elif known and left_ms > 0:
        out.append((_("No ritmo dos últimos %d min: cerca de %s") % (RECENT_MIN, xp.span_text(left_ms)), "muted"))
    else:
        out.append((_("Sem abates dela nos últimos %d min para prever.") % RECENT_MIN, "muted"))
    base = xp.quest_base(quest, cfg)
    if base:
        pr = xp.progress(c, cfg)
        text = _("Recompensa sem bônus: %s de XP") % num(base)
        if pr is not None and pr.get("need"):
            text += " (%s)" % dec("%.2f%%" % (100.0 * base / pr["need"]))
        out.append((text, "muted"))
    else:
        out.append((_("Recompensa de XP ainda não conhecida."), "muted"))
    return out[:MAX_LINES]


def ready(c):
    """A faixa de "Missões para entregar": os nomes delas."""
    return [(quests.title(h["quest"]), "fg") for h in xp.hunt_view(c)[1][:MAX_LINES]]


def xp_lines(c, cfg, key, rng, est, live=False, hist=None, skip=None):
    """As linhas e o que vai além delas (extra: "chart" = os valores do gráfico e "recent" = quantos do fim ficam
    destacados; "bands" = as partes da barra do tempo) da faixa aberta de uma linha da aba XP; `key` = a chave da
    linha (a de fixar, ou a própria das que não se fixam). `hist` = os resumos do histórico de farm (para o
    histórico do mapa) e `skip` = a chave da gravação aberta nele."""
    extra = {}
    if key == "xp_min":
        lines, extra = per_min(c, cfg, rng, est)
    elif key == "xp_hour":
        lines, extra = per_hour(c, cfg, rng, est, hist, skip)
    elif key == "xp_total":
        lines = total(c, cfg, rng, est)
    elif key == "xp_eta":
        lines, extra = eta(c, cfg, rng, est, live)
    elif key == "kills":
        lines = kills(c, cfg, rng, est, hist, skip)
        extra = dict(max_lines=KILLS_LINES)
    elif key == "level":
        lines = level(c, cfg)
    elif key == "xp_party":
        lines = party(c, cfg, rng, est)
    elif key in ("xp_quests", "quests_out"):
        lines = quest_list(c, cfg, rng, est)
        if key == "quests_out":
            lines = (lines + [(_("A XP destas missões fica fora da estimativa."), "muted")])[:MAX_LINES]
    elif key == "xp_mvp":
        lines = mvp(c, cfg, rng, est)
    elif key == "quests_ready":
        lines = ready(c)
    elif key == "xp_next":
        # (as explicações são uma frase só: a faixa quebra as linhas na largura que tiver)
        lines = [(_("A XP exata entre esta gravação e a seguinte."), "fg"),
                 (_("O jogo diz quanto falta para o nível no começo de cada gravação: a diferença entre duas "
                    "seguidas é a XP real do período."), "muted")]
    elif key == "calib":
        lines = [(_("Este mapa ainda não tem a XP medida."), "fg"),
                 (_("Pare a gravação depois de 10 min de farm e comece outra em seguida: duas gravações seguidas "
                    "dão a XP exata e acertam a previsão."), "muted")]
    elif key == "auto_gap":
        gap = xp.auto_gap(c, cfg, rng)
        lines = [(_("O modo escolhido na aba XP não é o automático."), "fg")]
        if gap:
            lines.append((_("O automático daria %s; o modo escolhido dá %s.") % (num(gap[1]), num(gap[2])), "muted"))
        lines.append((_("Para trocar: análise › aba XP › Modo."), "muted"))
    elif isinstance(key, str) and key.startswith("quest:"):
        lines = hunt(c, cfg, est, int(key[6:]))
    else:
        lines = []
    return lines, extra
