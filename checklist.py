# -*- coding: utf-8 -*-
"""Checklist de efeitos (o usuário, 2026-12-19: "o usuário ele iria escolher um monstro, por exemplo, o Betelgeuse,
e depois ele iria escolher um ou vários efeitos ... e cria um cartão. Quando a luta contra o Betel começar, esse
cartão iria aparecer, e conforme os efeitos fossem caindo no chefe, eles seriam ticados ... isso é algo que já dá
para fazer hoje, eu só quero facilitar esse processo"; e no mesmo dia, por escrito: "Permita que o gatilho do
checklist seja também uma skill. Por exemplo: Usou convênio abre checklist de buffs").

Só contas, sem tela (a tela é ui_checklist.py). Em cfg["checklists"]: uma lista por gatilho, com os efeitos (status
do catálogo dos efeitos acompanhados), onde olhar, e os dois sons (ao marcar um efeito e ao completar a lista), que
nascem desligados.

Os dois gatilhos:

- um chefe ("mob"): o cartão aparece quando o chefe da lista está na tela e algo acontece com ele — apareceu há
  pouco (APPEAR_MS), o grupo bate nele (é o chefe da luta de bosslive) ou um dos efeitos da lista está nele. Os
  efeitos são olhados no chefe.
- uma skill ("skill"): o cartão aparece quando quem grava usa a skill e fica pelo tempo escolhido (`secs`) depois do
  último uso; completa, some DONE_KEEP_MS depois. Os efeitos são olhados em quem grava (os buffs) ou, se a pessoa
  escolher, no alvo (o chefe da luta ou, sem chefe, o monstro em que a skill foi usada).

Com os dois valendo ao mesmo tempo, aparece o da skill (foi a pessoa que acabou de pedir). Um efeito fica marcado
enquanto está lá (com o tempo que falta); quando acaba, desmarca (é hora de pôr de novo). Com todos marcados ao mesmo
tempo, a lista está completa.

Peso: a cada passo só o que entrou desde o passo anterior é olhado (os monstros que apareceram, os usos e os golpes
de quem grava), e os status são lidos direto do dicionário do medidor, um por efeito."""
import itertools

import bosslive
import cards
import meter
import sounds as sndlib

MAX_LISTS = 30
MAX_EFFECTS = 10
KINDS = ("mob", "skill")
WHERES = ("target", "me")
WHERE_TEXT = {"target": "no alvo", "me": "em você"}
DEFAULT_WHERE = {"mob": "target", "skill": "me"}
SECS_CHOICES = (10, 20, 30, 60, 120, 300)
DEFAULT_SECS = 30             # o checklist de uma skill fica aberto por isto depois do uso
MAX_SECS = 600
DONE_KEEP_MS = 4000           # ...e, completo, some depois disto
APPEAR_MS = 90000             # o chefe que apareceu há até isto vale como luta começando (sem golpe ainda)
PHASE_GAP_MS = bosslive.PHASE_GAP_MS
SOUND_KEYS = ("tick", "done")  # o som ao marcar um efeito e o som ao completar a lista


def trigger_ok(kind, ident):
    """O gatilho existe? Um monstro com nome, ou uma skill da tabela."""
    if kind == "mob":
        return bool(meter.monster_name(ident))
    return kind == "skill" and bool(meter.SKILLS.get(str(ident))) and bool(meter.skill_name(ident))


def trigger_name(kind, ident):
    return (meter.monster_name(ident) if kind == "mob" else meter.skill_name(ident)) or "%s" % ident


def skill_ids(ident):
    """Os ids que valem como a skill do gatilho: todos os de mesmo nome (a de jogador e a de monstro: a linha da
    skill no catálogo) e os secundários deles (o golpe que sai com outro id)."""
    e = cards.entry("bskill", ident)
    ids = set(e["ids"]) if e else {ident}
    for k, v in meter.SKILLS.items():
        if (v or {}).get("parent") in ids:
            try:
                ids.add(int(k))
            except ValueError:
                pass
    return ids


def lists(cfg):
    """As listas válidas: [dict(kind "mob"/"skill", id, effects [ids de status], where, secs, keep (a de skill segue
    aberta depois de completa), tick, done (nome do som ou None), on)]."""
    out, seen = [], set()
    for row in cfg.get("checklists") or []:
        if not isinstance(row, dict):
            continue
        kind = row.get("kind") or "mob"
        try:
            ident = int(row.get("id"))
        except (TypeError, ValueError):
            continue
        if kind not in KINDS or (kind, ident) in seen or not trigger_ok(kind, ident):
            continue
        seen.add((kind, ident))
        fx = []
        for i in row.get("effects") or []:
            try:
                i = int(i)
            except (TypeError, ValueError):
                continue
            e = cards.entry("status", i)
            if e is not None and e["id"] not in fx:
                fx.append(e["id"])
        where = row.get("where") if kind == "skill" and row.get("where") in WHERES else DEFAULT_WHERE[kind]
        try:
            secs = max(1, min(MAX_SECS, int(row.get("secs") or DEFAULT_SECS)))
        except (TypeError, ValueError):
            secs = DEFAULT_SECS
        item = dict(kind=kind, id=ident, effects=fx[:MAX_EFFECTS], where=where, secs=secs,
                    keep=kind == "skill" and bool(row.get("keep")), on=bool(row.get("on", True)))
        for k in SOUND_KEYS:
            item[k] = row.get(k) if sndlib.valid(row.get(k)) else None
        out.append(item)
    return out[:MAX_LISTS]


def find(cfg, kind, ident):
    return next((r for r in lists(cfg) if r["kind"] == kind and r["id"] == ident), None)


def toggle(cfg, kind, ident, efst):
    """Põe ou tira um efeito da lista do gatilho (a lista nasce com o primeiro efeito). Devolve True se ficou nela,
    False se saiu, None se não coube ou não existe."""
    e = cards.entry("status", efst)
    if e is None or kind not in KINDS or not trigger_ok(kind, ident):
        return None
    rows = lists(cfg)
    row = next((r for r in rows if r["kind"] == kind and r["id"] == ident), None)
    if row is None:
        if len(rows) >= MAX_LISTS:
            return None
        row = dict(kind=kind, id=ident, effects=[], where=DEFAULT_WHERE[kind], secs=DEFAULT_SECS, on=True,
                   tick=None, done=None)
        rows.append(row)
    if e["id"] in row["effects"]:
        row["effects"].remove(e["id"])
        cfg["checklists"] = rows
        return False
    if len(row["effects"]) >= MAX_EFFECTS:
        return None
    row["effects"].append(e["id"])
    cfg["checklists"] = rows
    return True


def remove(cfg, kind, ident):
    rows = lists(cfg)
    keep = [r for r in rows if not (r["kind"] == kind and r["id"] == ident)]
    cfg["checklists"] = keep
    return len(keep) != len(rows)


def set_field(cfg, kind, ident, key, value):
    """Troca um som ("tick"/"done": nome do som ou None), liga/desliga ("on"), onde olhar ("where", só na lista de
    skill), por quanto tempo fica aberto ("secs") ou se segue aberto depois de completo ("keep", só na de skill) da
    lista do gatilho."""
    rows = lists(cfg)
    row = next((r for r in rows if r["kind"] == kind and r["id"] == ident), None)
    if row is None:
        return False
    if key == "on":
        row[key] = bool(value)
    elif key in SOUND_KEYS:
        row[key] = value if sndlib.valid(value) else None
    elif key == "where" and kind == "skill" and value in WHERES:
        row[key] = value
    elif key == "keep" and kind == "skill":
        row[key] = bool(value)
    elif key == "secs":
        try:
            row[key] = max(1, min(MAX_SECS, int(value)))
        except (TypeError, ValueError):
            return False
    else:
        return False
    cfg["checklists"] = rows
    return True


def effect_name(efst):
    return cards.short_name(cards.name_of(dict(kind="status", id=efst)))


def bosses(query=""):
    """Os chefes para escolher: [dict(id, name, level, norm)] dos que têm nome no jogo (a tabela dos chefes, os de
    vida por dificuldade e os vistos usando skills), pelo nome; `query` filtra (sem acento, qualquer ordem). Vários
    chefes têm cópias de mesmo nome em instâncias: o nível vai junto para separar."""
    import analysis as an
    import itemping
    ids = set(an.BOSS_LEVELS) | set(bosslive.boss_skills())
    for k in (bosslive._TABLE.get("stats") or {}):
        try:
            ids.add(int(k))
        except ValueError:
            pass
    words = itemping.norm(query).split()
    rows = []
    for mob in ids:
        name = meter.monster_name(mob)
        if not name:
            continue
        norm = itemping.norm(name)
        if not all(w in norm for w in words):
            continue
        st = bosslive.mob_stats(mob) or {}
        level = st.get("level") or (meter.MONSTERS.get(str(mob)) or {}).get("level") or 0
        rows.append(dict(id=mob, name=name, level=level, norm=norm))
    rows.sort(key=lambda r: (r["norm"], r["level"], r["id"]))
    return rows


def skills(query=""):
    """As skills para escolher como gatilho: [dict(id, name, norm)], uma por nome (a tabela de skills do jogo), pelo
    nome; `query` filtra. As de mesmo nome valem juntas (skill_ids)."""
    import itemping
    words = itemping.norm(query).split()
    return [dict(id=r["id"], name=r["name"], norm=itemping.norm(r["name"]))
            for r in sorted((r for r in cards.catalog() if r["kind"] == "bskill"), key=lambda r: itemping.norm(r["name"]))
            if all(w in itemping.norm(r["name"]) for w in words)]


class _Scan:
    """O que os gatilhos precisam desta gravação, olhando só o que entrou desde a última vez: os chefes das listas
    que apareceram (classe -> (AID do último, quando)) e o último uso de cada skill de gatilho por quem grava
    (id da lista -> (quando, alvo))."""

    def __init__(self):
        self.n = self.i_use = self.i_hit = self.i_cast = 0
        self.seen = {}
        self.used = {}
        self.sig = None
        self.by_skill = {}

    def update(self, c, mobs, skills_):
        spawned = c.spawned
        if len(spawned) < self.n or len(c.uses) < self.i_use or len(c.hits) < self.i_hit or len(c.casts) < self.i_cast:
            self.__init__()
        if mobs and len(spawned) != self.n:
            for aid, t in itertools.islice(spawned.items(), self.n, None):
                e = c.entities.get(aid)
                if e is not None and e.kind == "mob" and e.job in mobs:
                    self.seen[e.job] = (aid, t)
        self.n = len(spawned)
        if not skills_:
            self.i_use, self.i_hit, self.i_cast = len(c.uses), len(c.hits), len(c.casts)
            return
        sig = tuple(sorted(skills_))
        if sig != self.sig:               # as listas mudaram: o mapa de ids é refeito (os usos de antes não voltam)
            self.sig = sig
            self.by_skill = {i: ident for ident in skills_ for i in skill_ids(ident)}
        by, me = self.by_skill, c.me
        uses, hits = c.uses, c.hits
        for i in range(self.i_use, len(uses)):
            u = uses[i]
            if u[2] == me and u[4] in by:
                self._take(by[u[4]], u[0], u[3])
        self.i_use = len(uses)
        for i in range(self.i_hit, len(hits)):
            h = hits[i]
            if h.out and h.raw == me and h.skill in by:
                self._take(by[h.skill], h.t, h.dst_raw)
        self.i_hit = len(hits)
        self.i_cast = len(c.casts)

    def _take(self, ident, t, dst):
        old = self.used.get(ident)
        if old is None or t >= old[0]:
            self.used[ident] = (t, dst)


def _on(c, aids, ids, seen_at):
    """(ms que faltam ou None sem duração, total, há quanto tempo) do efeito (qualquer um dos ids) em algum dos
    `aids`; None se não está."""
    best = None
    for aid in aids:
        for efst in ids:
            st = c.status_on.get((aid, efst))
            if st is None:
                continue
            start, total, left = st
            rem = None
            if left and left not in cards.NO_TIMER:
                rem = left - (c.now - seen_at.get((aid, efst), start))
                if rem < -cards.OVERDUE_MS:
                    continue                   # o fim não chegou (o alvo saiu da tela): não conta como marcado
                rem = max(0, rem)
            got = (rem, left if rem is not None else None, c.now - start)
            if best is None or (got[0] if got[0] is not None else 10 ** 9) > (best[0] if best[0] is not None else 10 ** 9):
                best = got
    return best


def _items(c, row, aids):
    seen_at = getattr(c, "status_seen", {})
    items = []
    for efst in row["effects"]:
        e = cards.entry("status", efst)
        got = _on(c, aids, e["ids"] if e else [efst], seen_at) if aids else None
        items.append(dict(id=efst, name=effect_name(efst), on=got is not None, left=got[0] if got else None,
                          total=got[1] if got else None, since=got[2] if got else None))
    return items


def _boss_aids(c, aid):
    key = c.alias.get(aid, aid)
    aids = {aid, key}
    e = c.entities.get(aid)
    if e is not None and e.job in meter.PHASED_BOSSES:
        aids |= {a for a, k in c.alias.items() if k == key}
    return key, aids


def _out(row, key, name, sprite, items, aid=None, left=None):
    n = sum(1 for i in items if i["on"])
    return dict(kind=row["kind"], id=row["id"], aid=aid, key=key, name=name, sprite=sprite, items=items, n=n,
                done=bool(items) and n == len(items), tick=row["tick"], done_snd=row["done"], left=left)


def state(c, rows):
    """O checklist a mostrar agora, ou None: dict(kind, id (o gatilho), key (muda a cada luta ou uso), name (o chefe
    ou a skill), sprite (monstro a desenhar ou None), items [dict(id, name, on, left, total, since)], n (marcados),
    done (todos), tick, done_snd, left (ms até fechar, no de skill))."""
    if c is None:
        return None
    mobs = {r["id"]: r for r in rows if r["on"] and r["effects"] and r["kind"] == "mob"}
    by_skill = {r["id"]: r for r in rows if r["on"] and r["effects"] and r["kind"] == "skill"}
    if not mobs and not by_skill:
        return None
    scan = getattr(c, "_checklist", None)
    if scan is None:
        scan = c._checklist = _Scan()
    scan.update(c, mobs, by_skill)
    now = c.now
    live = bosslive.of(c)
    tgt = live.target(c)
    # o de uma skill: o uso mais novo ainda dentro do tempo escolhido
    best = None
    for ident, (t, dst) in scan.used.items():
        row = by_skill.get(ident)
        if row is not None and now - t <= row["secs"] * 1000 and (best is None or t > best[1]):
            best = (row, t, dst)
    if best is not None:
        row, t, dst = best
        if row["where"] == "me":
            aids = {c.me}
        elif tgt is not None:
            aids = _boss_aids(c, tgt[1])[1]
        else:
            e = c.entities.get(dst)
            aids = {dst} if e is not None and e.kind == "mob" else set()
        st = _out(row, ("skill", row["id"], t), meter.skill_name(row["id"]), None, _items(c, row, aids),
                  left=row["secs"] * 1000 - (now - t))
        if row["keep"]:
            # (o usuário, 2026-12-20: "manter aberto mesmo após finalizar. Nesse caso ele ainda sumiria após a
            # duração mas não imediatamente após completar")
            return st
        # completo: fica mais um pouco e some (o tempo conta de quando completou, guardado na gravação)
        done_at = getattr(c, "_checklist_done", None)
        if st["done"]:
            if done_at is None or done_at[0] != st["key"]:
                done_at = c._checklist_done = (st["key"], now)
            if now - done_at[1] <= DONE_KEEP_MS:
                st["left"] = min(st["left"], DONE_KEEP_MS - (now - done_at[1]))
                return st
        else:
            if done_at is not None and done_at[0] == st["key"]:
                c._checklist_done = None
            return st
    # o de um chefe
    if not mobs:
        return None
    pick = fight = None
    if tgt is not None:
        e = c.entities.get(tgt[1])
        if e is not None and e.job in mobs:
            pick, fight = (e.job, tgt[1]), True
    if pick is None:
        for mob, (aid, t) in scan.seen.items():
            if mob not in mobs:
                continue
            died = c.deaths.get(aid)
            if died is not None and now - died > (PHASE_GAP_MS if mob in meter.PHASED_BOSSES else 0):
                continue
            if pick is None or t > scan.seen[pick[0]][1]:
                pick = (mob, aid)
    if pick is None:
        return None
    mob, aid = pick
    row = mobs[mob]
    key, aids = _boss_aids(c, aid)
    items = _items(c, row, aids)
    recent = mob in scan.seen and scan.seen[mob][0] == aid and now - scan.seen[mob][1] <= APPEAR_MS
    if not (fight or recent or any(i["on"] for i in items)):
        return None
    log = c.sprite_log.get(aid)
    return _out(row, ("mob", key), c.name_of(aid) or meter.monster_name(mob), log[-1][1] if log else mob, items,
                aid=aid)
