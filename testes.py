"""Testes de build guardados no PC (histórico local, nada é enviado para lugar nenhum).

Cada teste guarda: personagem, alvo, tempo em combate, dano e DPS, as skills, os
buffs (com % do tempo ativo) e o equipamento vestido no começo da luta. Desde a 1.7 (v = 2) também os atributos de
quem gravou durante a luta (ASPD, ATQ, precisão...), conjuração e recarga por skill, a pós-conjuração e os itens
usados; desde a 1.15 (v = 3) os gargalos: para onde foi o tempo da rotação e o FPS (stats.rotation e
stats.frame_stats); v = 4: a animação da skill como espera própria, os combos (as sequências que se repetem, com cada
passo e a espera para a macro), as tentativas fora de ordem e o tempo transformado (stats.gargalos); v = 5: as voltas
completas do combo principal (o passo perdido e o dano que custou), o mínimo do jogo por volta e a folga sobre ele,
as esperas para a macro pela ASPD mais baixa do teste, as recusas logo depois de um golpe perdido, o ping estimado e
a ASPD do começo ao fim. Também são salvos os trechos de skill sem dano usada no boneco (kind = "skills", com as skills
em skill_names): o spam de Lex Aeterna, que testa animação, ASPD e pós-conjuração sem golpe nenhum. Os testes antigos
continuam abrindo, com "—" no que não foi guardado.
"""

import bisect
import collections
import json
import math
import os
import time

import analysis as an
import i18n
import meter
import stats
from fmt import dec, dur, full, num
from i18n import _

DUMMY_IDS = set(range(21060, 21100))      # bonecos de treino (Dummy - Dragão, Bruto, Amorfo...)
MIN_COMBAT_MS = 5000                      # testes mais curtos que isso não são salvos sozinhos, a não ser que...
SHORT_MIN_ACTIONS = 10                    # ...quem grava tenha feito pelo menos isso de ações (o usuário, 2026-11-26:
                                          # "Pode salvar testes curtos se tiver um número razoável de ações"; 13
                                          # Ressuscitar em 3,4 s não tinham sido salvos)
SKILL_MIN_USES = 5                        # teste sem dano: pelo menos isso de skills usadas no boneco
MAX_TESTS = 1000


def is_dummy(c, aid):
    e = c.entities.get(aid)
    return e is not None and (e.job in DUMMY_IDS or (e.name or "").lower().startswith("dummy"))


def actions_in(c, t0, t1):
    """Quantas ações quem grava fez entre t0 e t1: as skills (stats.actions) e os ataques básicos."""
    basic = 0
    for h in c.hits[bisect.bisect_left(c.hits, t0, key=lambda h: h.t):]:
        if h.t > t1:
            break
        if h.out and h.raw == c.me and not h.skill:
            basic += 1
    return len(stats.actions(c, t0, t1)) + basic


def long_enough(c, enc):
    """A luta vale um teste: MIN_COMBAT_MS ou mais, ou mais curta com SHORT_MIN_ACTIONS ações de quem grava."""
    return enc.duration_ms() >= MIN_COMBAT_MS or actions_in(c, enc.start, enc.last) >= SHORT_MIN_ACTIONS


def main_target(enc):
    return max(enc.by_target.items(), key=lambda kv: kv[1])[0] if enc.by_target else None


def skill_sessions(c):
    """Os trechos em que quem grava usou skills num boneco de treino sem dar dano (o spam de Lex Aeterna, por
    exemplo), fora das lutas com dano: [meter.Encounter] com o começo no primeiro uso, o fim no último, o boneco em
    by_target (com quantos usos) e `skills` (Counter: skill -> usos). Um trecho acaba quando passa c.gap_ms sem uso,
    como uma luta; os curtos (MIN_COMBAT_MS) ou com poucos usos (SKILL_MIN_USES) ficam de fora."""
    me = c.me
    fights = [(e.start - an.EDGE_MS, e.last + an.EDGE_MS) for e in c.encounters()]
    out, cur = [], None
    for t, _src, raw, dst, sk in sorted(c.uses):
        if raw != me or not sk or not is_dummy(c, dst) or any(a <= t <= b for a, b in fights):
            continue                          # de outra pessoa, fora do boneco, ou dentro de uma luta com dano
        if cur is not None and t - cur.last > c.gap_ms:
            out.append(cur)
            cur = None
        if cur is None:
            cur = meter.Encounter(t)
            cur.skills = collections.Counter()
        cur.last = t
        cur.by_target[dst] += 1
        cur.skills[sk] += 1
    if cur is not None:
        out.append(cur)
    return [e for e in out if sum(e.skills.values()) >= SKILL_MIN_USES
            and (e.last - e.start >= MIN_COMBAT_MS or sum(e.skills.values()) >= SHORT_MIN_ACTIONS)]


def title(rec):
    """O nome do teste na lista e no cabeçalho: o rótulo, ou o alvo; no teste sem dano, as skills usadas."""
    if rec.get("label"):
        return rec["label"]
    if rec.get("kind") == "skills" and rec.get("skill_names"):
        return _("%s (sem dano)") % " + ".join(rec["skill_names"])
    return rec.get("target") or "?"


def _skill_live(c, enc):
    """O trecho sem dano ainda pode crescer (a gravação continua e o último uso foi há pouco)?"""
    return not c.finished and c.now - enc.last <= c.gap_ms


def build(rf, enc, label=""):
    """Registro de um teste a partir de um encontro (ou da sessão, se enc for None). Um trecho sem dano
    (skill_sessions) vira um teste kind="skills", com as skills usadas em skill_names."""
    rec = _build(rf, enc, label)
    used = getattr(enc, "skills", None)
    if used:
        c = rf.combat
        rec["kind"] = "skills"
        rec["skill_names"] = [meter.skill_name(s, meter.pretty_aegis(c.skill_aegis.get(s)))
                              for s, _n in used.most_common(3)]
    return rec


def _build(rf, enc, label=""):
    c, s = rf.combat, rf.session
    rng, dur_ms = an.scope_range(c, enc)
    sm = an.summary(c, rng, dur_ms)
    target = main_target(enc if enc is not None else c.total) if (enc or c.total) else None
    start = enc.start if enc is not None else (c.total.start if c.total else 0)
    buffs, _total = an.buff_uptime(c, c.me, rng)
    span = stats.span(c, rng) if enc is not None else (start, c.now)
    cast_rows = {r["skill"]: r for r in stats.casts(c, span)}
    reader = getattr(rf, "reader", None)
    gar = stats.gargalos(c, span, getattr(reader, "stalls", None), getattr(reader, "frames", None)) or {}
    return dict(
        v=5, rot=gar.get("rot"), combos=gar.get("combos") or [], wrong=gar.get("wrong"),
        transform=gar.get("transform"), ping=gar.get("ping"), aspd=gar.get("aspd"), jitter=gar.get("jitter") or 0,
        frames=stats.frame_stats(getattr(reader, "frames", None), getattr(reader, "stalls", None), span),
        adps=sm["active_dps"], active_ms=sm["active_ms"], crits=sm["crits"], misses=sm["misses"],
        taken=sm["taken"], deaths=sm["deaths"],
        stats={k: list(v) for k, v in stats.values(c, span).items()},
        casts=[dict(name=r["name"], n=r["n"], cast=r["cast"], cooldown=r["cooldown"])
               for r in list(cast_rows.values())[:14]],
        post=stats.post_delay(c, span), blocked=stats.blocked(c, span), stopped=stats.stopped(c, span),
        items=[dict(name=r["name"], item=r["item"], n=r["n"]) for r in stats.items_used(c, span)[:12]],
        id="%d-%s" % (int(time.time() * 1000), os.urandom(2).hex()),
        key="%s|%d" % (os.path.basename(rf.path), start),
        saved_at=time.time(), replay=os.path.basename(rf.path), recorded_at=list(s.recorded_at),
        char=s.player, job=meter.job_name(s.job), level=s.base_level, map=c.map or s.map,
        target=c.target_name(target) if target is not None else "", dummy=bool(target and is_dummy(c, target)),
        start=start, combat_ms=dur_ms, damage=sm["dealt"], dps=sm["dps"], eff_dps=sm["effective_dps"],
        hits=sm["hits"], max_hit=sm["best"]["dmg"] if sm["best"] else 0,
        skills=[dict(name=k["name"], total=k["total"], hits=k["hits"], share=k["share"], avg=k["avg"],
                     max_hit=k["max_hit"], cast=k["cast"],
                     cooldown=(cast_rows.get(k["skill"]) or {}).get("cooldown"))
                for k in an.player_skills(c, rng, c.me, dur_ms)],
        buffs=[dict(name=b["name"], kind=b["kind"], uptime=b["uptime"]) for b in buffs
               if b["kind"] != "Serviço" and (b["uptime"] or 0) > 0],
        equip=an.equipment(c, start), label=label,
    )


class Store:
    def __init__(self, path):
        self.path = path
        self.records = []
        self.mtime = None
        self.load()

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            self.records = [r for r in data if isinstance(r, dict) and r.get("id")] if isinstance(data, list) else []
            self.mtime = os.path.getmtime(self.path)
        except (OSError, ValueError):
            self.records = []

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.records[:MAX_TESTS], f, ensure_ascii=False)
            os.replace(tmp, self.path)
            self.mtime = os.path.getmtime(self.path)
        except OSError:
            pass

    def keys(self):
        return {r.get("key") for r in self.records}

    def add(self, rec):
        if rec.get("key") in self.keys():
            return False
        self.records.insert(0, rec)
        self.save()
        return True

    def delete(self, ids):
        ids = set(ids)
        self.records = [r for r in self.records if r["id"] not in ids]
        self.save()

    def clear(self):
        """Apaga todos os testes. Devolve as chaves deles (para o salvamento automático não trazê-los de volta)."""
        keys = self.keys()
        self.records = []
        self.save()
        return keys

    def rename(self, rid, label):
        for r in self.records:
            if r["id"] == rid:
                r["label"] = label
        self.save()

    def get(self, rid):
        return next((r for r in self.records if r["id"] == rid), None)

    def previous(self, rec):
        """O teste anterior do mesmo personagem (para comparar quando só um está escolhido)."""
        older = [r for r in self.records if r["char"] == rec["char"] and r["saved_at"] < rec["saved_at"]
                 and r["id"] != rec["id"]]
        return max(older, key=lambda r: (r.get("recorded_at"), r.get("start", 0)), default=None)


def auto_save(store, rf, already):
    """Salva os encontros encerrados contra bonecos de treino. `already` guarda o que já
    foi visto nesta sessão, para não refazer a conta a cada leitura."""
    c = rf.combat
    if c is None:
        return 0
    saved = 0
    keys = store.keys()
    for enc in c.encounters():
        if c.is_live(enc):
            continue
        key = "%s|%d" % (os.path.basename(rf.path), enc.start)
        if key in already or key in keys:
            continue
        already.add(key)
        target = main_target(enc)
        if target is None or not is_dummy(c, target) or not long_enough(c, enc):
            continue
        if store.add(build(rf, enc)):
            saved += 1
    # e os trechos de skill sem dano no boneco (Lex Aeterna), quando acabam
    for enc in skill_sessions(c):
        key = "%s|%d" % (os.path.basename(rf.path), enc.start)
        if key in already or key in keys or _skill_live(c, enc):
            continue
        already.add(key)
        if store.add(build(rf, enc)):
            saved += 1
    return saved


def waiting(store, rf, already):
    """A luta contra o boneco que ainda vai ser salva sozinha (está em andamento, ou esperando a gravação parar).
    None se não há."""
    c = rf.combat if rf is not None and rf.ready else None
    if c is None:
        return None
    keys = store.keys()
    enc = c.current
    if enc is not None and long_enough(c, enc):
        key = "%s|%d" % (os.path.basename(rf.path), enc.start)
        target = main_target(enc)
        if key not in already and target is not None and is_dummy(c, target) and key not in keys:
            return enc
    # o trecho de skill sem dano no boneco (Lex Aeterna) ainda em andamento
    for enc in skill_sessions(c)[-1:]:
        key = "%s|%d" % (os.path.basename(rf.path), enc.start)
        if key not in already and key not in keys and _skill_live(c, enc):
            return enc
    return None


QUIET_S = 15.0                # sem crescer há esse tempo, a gravação parou (o mesmo prazo do Watcher)
CLOSING_QUIET_S = 1.0         # ao fechar o programa: gravando, o arquivo cresce várias vezes por segundo


class Left:
    """Gravações que o widget deixou de seguir (outra começou, a pessoa abriu um replay, o programa está fechando)
    antes de a luta contra o boneco ser salva: ela se perdia. Cada uma segue sendo lida até parar de crescer, e
    então os testes dela são salvos."""

    def __init__(self):
        self.items = []               # [ReplayFile, quando cresceu pela última vez]

    def add(self, rf, grew_at):
        if rf is not None and rf.ready and all(x[0] is not rf for x in self.items):
            self.items.append([rf, grew_at])

    def step(self, store, already, now, closing=False):
        """Lê o que há de novo em cada gravação e salva os testes das que pararam. closing=True (o programa está
        fechando) decide na hora: salva as que estão paradas e larga as que ainda crescem, para não guardar uma luta
        pela metade. Devolve quantos testes salvou."""
        items, self.items = self.items, []
        saved, error = 0, None
        for item in items:
            rf = item[0]
            try:
                if not rf.combat.finished and rf.poll():
                    item[1] = now
                if rf.combat.finished or rf.gone or now - item[1] > (CLOSING_QUIET_S if closing else QUIET_S):
                    rf.combat.finished = True
                    saved += auto_save(store, rf, already)
                elif not closing:
                    self.items.append(item)
            except Exception as e:  # noqa: BLE001 - uma gravação estranha não segura as outras
                error = error or e
        if error is not None:
            raise error
        return saved


SIDE_SKILLS = 8               # skills, buffs e itens mostrados na comparação lado a lado
COMBO_SIDE = 4                # combos mostrados: os da volta e as unidades do spam, na ordem do teste A
COMBO_DETAIL = 2              # combos com cada passo e a espera para a macro
SIDE_BUFFS = 14
SIDE_ITEMS = 8
WRAPPED = 1 << 31             # pós-conjuração negativa lida sem sinal (testes salvos até 2026-11-26): é zero


def _post(rec):
    """A pós-conjuração guardada no teste; a negativa (mais de 100% de redução) que foi lida sem sinal vira zero."""
    p = dict(rec.get("post") or {})
    if p and (p.get("real") or 0) >= WRAPPED:
        p.update(real=0, cut=1.0)
    return p


def _ms(v):
    return "%d ms" % round(v) if v else _("instantânea")


def _aspd_txt(v):
    return "%d" % v if v == int(v) else dec("%.1f" % v)


def _aspd_of(rec):
    """A ASPD do teste: dict(low, high, first, last) (first e last None nos testes de antes da v = 5, que só guardavam
    a média, a mais baixa e a mais alta) ou None."""
    if rec.get("aspd"):
        return rec["aspd"]
    got = (rec.get("stats") or {}).get("aspd")
    return dict(low=got[1], high=got[2], first=None, last=None) if got and len(got) >= 3 else None


SCALE_MIN = math.log(1.1)       # a animação de ataque dos dois testes tem de diferir pelo menos 10% para comparar
SCALE_FIXED = 0.15              # o passo mudou até isso da mudança da animação de ataque: animação fixa
SCALE_FOLLOWS = 0.5             # ...e pelo menos isso: a animação encurta com a ASPD


def _scaling(pa, pb, ping_a, ping_b):
    """A animação da skill desse passo muda com a ASPD? Pelos dois testes com ASPD diferente: "fixed" (o mínimo do
    passo não mudou: Estigma, Lex Aeterna), "follows" (mudou junto com a animação de ataque: Toque Intercessor) ou
    None (ASPD parecida, o passo não é segurado pela animação, ou o resultado ficou no meio). O ping sai das duas
    contas quando os dois testes o têm."""
    if not pa or not pb or pa.get("hold") != "fixed" or pb.get("hold") != "fixed":
        return None
    fa, fb, sa, sb = pa.get("floor"), pb.get("floor"), pa.get("aspd"), pb.get("aspd")
    if not fa or not fb or sa is None or sb is None:
        return None
    ma, mb = 2000.0 - 10 * sa, 2000.0 - 10 * sb       # a animação de ataque (ms) de cada teste
    if ma <= 0 or mb <= 0 or abs(math.log(ma / mb)) < SCALE_MIN:
        return None
    ping = (ping_a, ping_b) if ping_a is not None and ping_b is not None else (0, 0)
    xa, xb = fa - ping[0], fb - ping[1]
    if xa <= 0 or xb <= 0:
        return None
    s = math.log(xa / xb) / math.log(ma / mb)
    return "fixed" if abs(s) <= SCALE_FIXED else ("follows" if s >= SCALE_FOLLOWS else None)


_SERVICE = {}


def _service_names():
    """Os nomes (no idioma da tela) dos status que não são de combate: serviço e sistema."""
    got = _SERVICE.get(i18n.LANG)
    if got is None:
        got = _SERVICE[i18n.LANG] = {meter.status_name(int(k)) for k in meter.EFST
                                     if meter.status_kind(int(k)) in ("Serviço", "Sistema")}
    return got


def _conditions(rec, combo):
    """Como estava o teste, para o quadro da espera para a macro: [(rótulo, valor, detalhe)] da ASPD (a mais baixa,
    que as esperas usam, e de quanto para quanto ela foi se mudou), do ping estimado e do FPS (a média e o pior
    segundo). "—" no que o teste não guardou."""
    p = _aspd_of(rec)
    low = combo.get("aspd")
    if low is None and p:
        low = p["low"]
    moved = ""
    if p and abs(p["high"] - p["low"]) >= 0.5:
        moved = ("%s → %s" % (_aspd_txt(p["first"]), _aspd_txt(p["last"]))
                 if p.get("first") is not None and abs(p["first"] - p["last"]) >= 0.5
                 else "%s–%s" % (_aspd_txt(p["low"]), _aspd_txt(p["high"])))
    fr = rec.get("frames") or {}
    # sem ping (2026-11-26): o que o replay dava não era o ping (com a VPN, 380 a 400 ms, as contas davam os mesmos 50
    # ms), e o endereço do jogo é da Cloudflare, que responde do ponto dela mais perto (2 ms para quem está a 1000 km de
    # São Paulo): um ping até ele não chega ao servidor. O usuário: "é melhor omitir tudo"; "Tire"
    return [(_("ASPD"), _aspd_txt(low) if low is not None else "—", moved),
            (_("FPS"), "%d" % round(fr["fps"]) if fr.get("fps") else "—",
             (_("pior: %d") % round(fr["fps_min"])) if fr.get("fps_min") is not None else "")]


def _aspd_notes(a, b):
    """Os avisos de ASPD para a comparação: a dos dois testes é diferente, ou mudou durante um deles (um buff que
    acabou, como Bênção e Aumentar Agilidade no meio do teste). Linhas kind="note"."""
    out = []
    pa, pb = _aspd_of(a), (_aspd_of(b) if b else None)
    rng = lambda p: (_aspd_txt(p["low"]) if abs(p["high"] - p["low"]) < 0.5  # noqa: E731
                     else "%s–%s" % (_aspd_txt(p["low"]), _aspd_txt(p["high"])))
    if pa and pb and (abs(pa["low"] - pb["low"]) >= 0.5 or abs(pa["high"] - pb["high"]) >= 0.5):
        # (às vezes é de propósito: o teste é justamente o da ASPD)
        out.append(dict(kind="note", tone="warn", name=_(
            "A ASPD dos dois testes é diferente (A %s, B %s). Se não era isso que você queria testar, tempos, "
            "esperas e dano não são comparáveis.") % (rng(pa), rng(pb))))
    for side, p in (("A", pa), ("B", pb)):
        if p and p.get("first") is not None and abs(p["high"] - p["low"]) >= 0.5:
            way = ("%s → %s" % (_aspd_txt(p["first"]), _aspd_txt(p["last"])) if abs(p["first"] - p["last"]) >= 0.5
                   else rng(p))
            out.append(dict(kind="note", tone="warn", name=_(
                "A ASPD mudou durante o teste %s (%s): compare com cuidado; as esperas para a macro usam a mais "
                "baixa.") % (side, way)))
    return out


def sides(a, b):
    """A comparação lado a lado de dois testes (b pode ser None): linhas para ui_parts.Butterfly, em seções.
    Cada linha diz qual lado é melhor quando mais alto ("high") ou mais baixo ("low")."""
    b = b or {}
    out = []

    def head(name):
        out.append(dict(kind="head", name=name))

    def row(name, va, vb, fmt, better="high", bar=True):
        out.append(dict(name=name, a=va, b=vb, a_txt=fmt(va) if va is not None else None,
                        b_txt=fmt(vb) if vb is not None else None, better=better, bar=bar))

    def get(rec, key):
        v = rec.get(key)
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None

    whole = lambda v: full(round(v))
    pct = lambda v: dec("%.1f%%" % (v * 100))
    out.extend(_aspd_notes(a, b))
    # testes sem dano dos dois lados (spam de Lex Aeterna): a seção de dano seria só zeros
    no_damage = a.get("kind") == "skills" and (not b or b.get("kind") == "skills")
    if not no_damage:
        head(_("Dano"))
        row(_("DPS (em combate)"), get(a, "dps"), get(b, "dps"), whole)
        row(_("DPS ativo"), get(a, "adps"), get(b, "adps"), whole)
        row(_("DPS do 1º ao último golpe"), get(a, "eff_dps"), get(b, "eff_dps"), whole)
        row(_("Dano"), get(a, "damage"), get(b, "damage"), whole)
        row(_("Tempo em combate"), get(a, "combat_ms"), get(b, "combat_ms"), dur, better=None, bar=False)
        row(_("Acertos"), get(a, "hits"), get(b, "hits"), whole, better=None)

        def rate(rec):                              # golpes por segundo no tempo em que estava batendo
            ms = rec.get("active_ms") or rec.get("combat_ms")
            return (rec["hits"] * 1000.0 / ms) if ms and rec.get("hits") else None

        def per_hit(rec):
            return (rec["damage"] / float(rec["hits"])) if rec.get("hits") and rec.get("damage") else None

        def share(rec, key):
            return (rec[key] / float(rec["hits"])) if rec.get("hits") and rec.get(key) is not None else None
        row(_("Golpes por segundo"), rate(a), rate(b), lambda v: dec("%.2f" % v))
        row(_("Dano por golpe"), per_hit(a), per_hit(b), whole)
        row(_("Maior golpe"), get(a, "max_hit"), get(b, "max_hit"), whole)
        row(_("Críticos"), share(a, "crits"), share(b, "crits"), pct, bar=False)
        row(_("Erros"), share(a, "misses"), share(b, "misses"), pct, better="low", bar=False)
    sa, sb = a.get("stats") or {}, b.get("stats") or {}
    if sa or sb:
        head(_("Atributos (média na luta)"))
        for key, name, better in stats.SHOWN:
            va, vb = (sa.get(key) or [None])[0], (sb.get(key) or [None])[0]
            if va is None and vb is None:
                continue
            row(_(name), va, vb, lambda v, k=key: stats.stat_text(k, v), better=better, bar=False)
    # conjuração, recarga e pós-conjuração
    ca = {r["name"]: r for r in a.get("casts") or []}
    cb = {r["name"]: r for r in b.get("casts") or []}
    names = sorted(set(ca) | set(cb), key=lambda n: -max((ca.get(n) or {}).get("n", 0), (cb.get(n) or {}).get("n", 0)))
    timing = []
    for n in names[:SIDE_SKILLS]:
        ra, rb = ca.get(n) or {}, cb.get(n) or {}
        if ra.get("cast") or rb.get("cast"):
            timing.append((_("%s · conjuração") % n, ra.get("cast"), rb.get("cast")))
        if ra.get("cooldown") or rb.get("cooldown"):
            timing.append((_("%s · recarga") % n, ra.get("cooldown"), rb.get("cooldown")))
    pa, pb = _post(a), _post(b)
    if timing or pa or pb or a.get("blocked") is not None or b.get("blocked") is not None:
        head(_("Conjuração e recarga"))
        for name, va, vb in timing:
            row(name, va, vb, _ms, better="low", bar=False)
        if pa or pb:
            row(_("Pós-conjuração"), pa.get("real"), pb.get("real"), _ms, better="low", bar=False)
            row(_("Redução da pós-conjuração"), pa.get("cut"), pb.get("cut"), lambda v: dec("%.0f%%" % (v * 100)),
                bar=False)
        if a.get("blocked") is not None or b.get("blocked") is not None:
            # o jogo recusou porque ainda não dava (recarga, pós-conjuração ou a animação da skill anterior)
            row(_("Apertou antes da hora (o jogo recusou)"), get(a, "blocked"), get(b, "blocked"), whole, better=None,
                bar=False)
    # gargalos: para onde foi o tempo da rotação (as esperas que o jogo impõe e o que sobra), as tentativas fora de
    # ordem, o tempo transformado e o FPS
    ra, rb = a.get("rot") or {}, b.get("rot") or {}
    fa, fb = a.get("frames") or {}, b.get("frames") or {}
    wa, wb = a.get("wrong") or {}, b.get("wrong") or {}
    xa, xb = a.get("transform") or {}, b.get("transform") or {}
    secs = lambda v: dec("%.2f s" % (v / 1000.0))  # noqa: E731

    def part(rec, key):
        return (rec[key] / float(rec["total"])) if rec.get("total") and rec.get(key) is not None else None
    if ra or rb or fa or fb or wa or wb or xa or xb:
        short = dict(stats.HOLD_NAMES, cast="conjuração")         # no título, o nome curto do que mais segura
        verdict = [x for x in ((_("A: %s") % _(short[ra["main"]])) if ra.get("main") else "",
                               (_("B: %s") % _(short[rb["main"]])) if rb.get("main") else "") if x]
        head(_("Gargalos") + ((" — " + _("o que mais segura") + " · " + " · ".join(verdict)) if verdict else ""))
        if ra or rb:
            row(_("Ações por segundo (o servidor aceita até 7)"), ra.get("rate"), rb.get("rate"),
                lambda v: dec("%.2f" % v), bar=False)
            # da parte que mais pesou para a que menos (no teste A; sem ele, no B): a parte do tempo e os segundos, com
            # o que é a porcentagem (sem isso, 9,9% parecia dano) e, em outro parágrafo e em destaque, o que é o tempo
            # parado
            out.append(dict(kind="note", name=_(
                "Quanto tempo você perdeu com cada coisa entre uma skill e a próxima, e quanto isso é da sessão. Os 4 "
                "grupos somam a sessão inteira (100%), e cada grupo é a soma das linhas logo abaixo dele.")))
            for side, rec in (("A", a), ("B", b)):
                if rec.get("jitter"):
                    # esperas mais curtas que a recarga: no servidor isso não existe, os pacotes chegaram amontoados
                    out.append(dict(kind="note", tone="warn", name=_(
                        "No teste %s os pacotes chegaram amontoados (%d esperas mais curtas que a recarga da skill, o "
                        "que não existe no servidor): ping alto ou rede instável. O tempo de cada espera fica "
                        "distorcido e a divisão abaixo não é confiável; o total de ações por segundo vale.")
                        % (side, rec["jitter"])))
            out.append(dict(kind="note", tone="info", name=_(
                "Não atacou/não usou habilidade: o jogo já deixava agir, mas você ou a macro ainda não tinha apertado "
                "a próxima.")))
            main = ra if ra.get("total") else rb

            # o tempo perdido com cada coisa e a parte dele na sessão, com o total escrito ("9,0 s perdidos · 46% de 19,6 s";
            # o usuário, 2026-11-26: "Deveria aparecer: 10s perdidos. 50% de 20s (Total da sessão)"). A barra e a
            # comparação continuam pela parte do tempo: testes de durações diferentes se comparam
            sec1 = lambda ms: dec("%.1f s" % (ms / 1000.0))  # noqa: E731

            def lost_txt(rec, ms):
                v = ms / float(rec["total"])
                share = "<1%" if 0 < v < 0.01 else dec("%.0f%%" % (v * 100))
                return _("%s perdidos · %s de %s") % (sec1(ms), share, sec1(rec["total"]))

            def share_txt(rec, key):
                return lost_txt(rec, rec[key]) if part(rec, key) is not None else None

            def group_of(rec, keys):
                """A soma das partes do grupo: (parte do tempo, texto), ou (None, None) num teste sem gargalos."""
                if not rec.get("total"):
                    return None, None
                ms = sum(rec.get(k) or 0 for k in keys)
                return ms / float(rec["total"]), lost_txt(rec, ms)
            # os 4 grupos (stats.ROT_GROUPS), cada um com a soma e, logo abaixo, as partes dele da que mais pesou para
            # a que menos (zeradas nos dois testes, ou de antes de a parte existir, não aparecem). Uma linha divide os
            # grupos (o usuário: "Quero uma divisão visual clara"), e outra fecha o último
            for title, keys in stats.ROT_GROUPS:
                ga, ta = group_of(ra, keys)
                gb, tb = group_of(rb, keys)
                out.append(dict(kind="rule", name=""))
                out.append(dict(name=_(title), a=ga, b=gb, a_txt=ta, b_txt=tb, better="low", bar=True, group=True,
                                plain=True))
                for key in sorted(keys, key=lambda k: -(main.get(k) or 0)):
                    if not (ra.get(key) or rb.get(key)):
                        continue
                    out.append(dict(name=_(stats.ROT_NAMES[key]), a=part(ra, key), b=part(rb, key),
                                    a_txt=share_txt(ra, key), b_txt=share_txt(rb, key),
                                    better=None if key == "cast" else "low", bar=True, plain=True))
            # o total: os 4 grupos somam 100% (o usuário: "Eu quero que a soma de todos os grupos chegue a 100%"; as
            # linhas de baixo repetem o grupo em partes, e somar as duas passava de 100%)
            out.append(dict(kind="rule", name=""))
            tot = lambda rec: sec1(rec["total"])  # noqa: E731
            out.append(dict(name=_("Total da sessão"), a=1.0 if ra.get("total") else None,
                            b=1.0 if rb.get("total") else None, a_txt=tot(ra) if ra.get("total") else None,
                            b_txt=tot(rb) if rb.get("total") else None, better=None, bar=False, group=True,
                            plain=True))
            out.append(dict(kind="rule", name=""))
        if wa or wb:
            # sem recusa nenhuma, o teste com gargalos guardou None: é zero
            def refused(rec, w, key):
                if not w:
                    return 0 if rec.get("rot") else None
                if key == "after_lost":
                    return w.get("after_lost")
                return w["n"] - (w.get("after_lost") or 0)
            row(_("Fora de ordem (o jogo recusou)"), refused(a, wa, "n"), refused(b, wb, "n"), lambda v: "%d" % v,
                better="low", bar=False)
            if wa.get("after_lost") is not None or wb.get("after_lost") is not None:
                # a skill de antes se perdeu no cliente, e a seguinte ficou fora de ordem
                row(_("Recusadas depois de um golpe perdido"), refused(a, wa, "after_lost"),
                    refused(b, wb, "after_lost"), lambda v: "%d" % v, better="low", bar=False)
            if wa.get("lost") is not None or wb.get("lost") is not None:
                row(_("Tempo perdido fora de ordem"), wa.get("lost"), wb.get("lost"), secs, better="low",
                    bar=False)
        if xa or xb:
            row(_("Tempo transformado"), xa.get("ms"), xb.get("ms"), secs, better=None,
                bar=False)

            def inout(rec, key, fmt_):
                return (_("%s (fora: %s)") % (fmt_(rec[key + "_in"]), fmt_(rec[key + "_out"]))) if rec else None
            for name, key, fmt_ in ((_("Ações por segundo transformado"), "rate", lambda v: dec("%.2f" % v)),
                                    (_("Dano por segundo transformado"), "dps", num)):
                out.append(dict(name=name, a=xa.get(key + "_in"), b=xb.get(key + "_in"), a_txt=inout(xa, key, fmt_),
                                b_txt=inout(xb, key, fmt_), better=None, bar=False))
        if fa or fb:
            row(_("FPS (média)"), fa.get("fps"), fb.get("fps"), lambda v: "%d" % round(v), bar=False)
            row(_("FPS no pior segundo"), fa.get("fps_min"), fb.get("fps_min"), lambda v: "%d" % round(v), bar=False)
            row(_("Travadas do jogo (0,3 s ou mais)"), fa.get("freezes"), fb.get("freezes"), lambda v: "%d" % v,
                better="low", bar=False)
            row(_("Maior travada"), fa.get("worst"), fb.get("worst"), lambda v: "%d ms" % v, better="low", bar=False)
    # combos: as sequências que se repetem; nos principais, cada passo (com o que mais segurou) e a espera para a macro
    ka = {x["name"]: x for x in a.get("combos") or []}
    kb = {x["name"]: x for x in b.get("combos") or []}
    names = [x["name"] for x in a.get("combos") or []]
    names += [x["name"] for x in b.get("combos") or [] if x["name"] not in ka]

    def step_txt(st, scale=None):
        """O tempo do passo, o que segurou e quanto a pós-conjuração e a ASPD pediam (quando pediam algo)."""
        if not st:
            return None
        hold = {"fixed": _("animação fixa"), "follows": _("animação que encurta com a ASPD")}.get(scale) \
            or _(stats.HOLD_NAMES.get(st.get("hold"), "você"))
        bits = [secs(st["ms"]), hold]
        if 5 <= (st.get("post") or 0) < WRAPPED:            # menos que isso apareceria "pós 0,00 s" (sem pós)
            bits.append(_("pós %s") % secs(st["post"]))
        if st.get("amo"):
            bits.append(_("ASPD %s") % secs(st["amo"]))
        return " · ".join(bits)
    def complete(rec):
        return rec["complete"] / float(rec["counted"]) if rec.get("counted") else None

    def complete_txt(rec):
        return (_("%d de %d (%s)") % (rec["complete"], rec["counted"], dec("%.0f%%" % (complete(rec) * 100)))
                if rec.get("counted") else None)

    def missing(rec):
        return sum(m for _n, m in rec.get("missing") or ()) if rec.get("counted") else None

    def missing_txt(rec):
        if not rec.get("counted"):
            return None
        merged = collections.OrderedDict()                  # a mesma skill em dois passos da volta: uma só vez
        for n, m in rec["missing"]:
            merged[n] = merged.get(n, 0) + m
        return " · ".join("%s ×%d" % (n, m) for n, m in merged.items()) or "0"

    def lost_txt(rec):
        if rec.get("lost") is None:
            return None
        if not rec["lost"]:
            return "0"
        share = rec.get("lost_share") or 0
        return "%s (%s)" % (num(rec["lost"]), dec("%.0f%%" % (share * 100)) if share >= 0.005 else "<1%")
    for k, n in enumerate(names[:COMBO_SIDE]):
        ca, cb = ka.get(n) or {}, kb.get(n) or {}
        head(_("Combo: %s") % n)
        if ca.get("counted") or cb.get("counted"):
            # o combo principal: as voltas completas, o passo que se perdeu e o dano que isso custou
            out.append(dict(name=_("Voltas completas"), a=complete(ca), b=complete(cb), a_txt=complete_txt(ca),
                            b_txt=complete_txt(cb), better="high", bar=False))
            out.append(dict(name=_("Passos perdidos"), a=missing(ca), b=missing(cb), a_txt=missing_txt(ca),
                            b_txt=missing_txt(cb), better="low", bar=False))
            out.append(dict(name=_("Dano perdido"), a=ca.get("lost"), b=cb.get("lost"), a_txt=lost_txt(ca),
                            b_txt=lost_txt(cb), better="low", bar=False))
        else:
            # com o tempo nessas voltas: um teste mais longo tem mais voltas (59 em 16,8 s × 34 em 8,5 s)
            def rounds_txt(rec):
                if not rec.get("rounds"):
                    return None
                if not rec.get("total"):
                    return "%d" % rec["rounds"]
                return _("%d em %s") % (rec["rounds"], dec("%.1f s" % (rec["total"] / 1000.0)))
            out.append(dict(name=_("Voltas"), a=ca.get("rounds"), b=cb.get("rounds"), a_txt=rounds_txt(ca),
                            b_txt=rounds_txt(cb), better=None, bar=False))
        row(_("Tempo por volta"), ca.get("ms"), cb.get("ms"), secs, better="low")
        row(_("Melhor volta"), ca.get("best"), cb.get("best"), secs, better="low", bar=False)
        if ca.get("floor") or cb.get("floor"):
            # o mínimo que o jogo deixa (a soma dos mínimos dos passos, com a ASPD mais baixa) e quanto a volta passou
            row(_("Mínimo do jogo por volta"), ca.get("floor"), cb.get("floor"), secs, better=None, bar=False)
            row(_("Folga sobre o mínimo"), ca.get("slack"), cb.get("slack"), lambda v: dec("%+.0f%%" % (v * 100)),
                better=None, bar=False)
        if ca.get("dps") or cb.get("dps"):                    # um combo sem dano (Lex Aeterna) não tem essa linha
            row(_("Dano por segundo nas voltas"), ca.get("dps"), cb.get("dps"), whole)
        for side, rec in (("A", ca), ("B", cb)):
            if rec.get("tight"):
                out.append(dict(kind="note", tone="warn", name=_(
                    "Teste %s: golpes perdidos com as voltas no mínimo do jogo. A macro está mais rápida que o jogo e "
                    "os comandos se acumulam; use as esperas para a macro abaixo.") % side))
            elif rec.get("counted") and rec["counted"] > rec["complete"]:
                out.append(dict(kind="note", tone="warn", name=_(
                    "Teste %s: houve passos perdidos. Uma skill apertada antes do fim da espera fica na fila do "
                    "cliente e pode se perder quando a macro repete; use as esperas para a macro abaixo.") % side))
        if k >= COMBO_DETAIL:
            continue
        sa_ = {s["name"]: s for s in ca.get("steps") or []}
        sb_ = {s["name"]: s for s in cb.get("steps") or []}
        steps = [s["name"] for s in ca.get("steps") or []]
        steps += [s["name"] for s in cb.get("steps") or [] if s["name"] not in sa_]
        # cada passo: o tempo, o que segurou e quanto a pós-conjuração e a ASPD pediam; com a ASPD diferente nos dois
        # testes, se a animação daquele passo é fixa ou encurta com a ASPD
        if any(s.get("post") or s.get("amo") for s in list(sa_.values()) + list(sb_.values())):
            out.append(dict(kind="note", name=_(
                "Em cada passo, ao lado do tempo, quanto a pós-conjuração e a ASPD pediam. Quando a animação da skill "
                "pede mais que elas, reduzir a pós-conjuração ou subir a ASPD não acelera o passo.")))
        scaled = False
        for sn in steps:
            pa, pb = sa_.get(sn), sb_.get(sn)
            scale = _scaling(pa, pb, a.get("ping"), b.get("ping"))
            scaled = scaled or scale is not None
            out.append(dict(name=sn, a=pa and pa["ms"], b=pb and pb["ms"], a_txt=step_txt(pa, scale),
                            b_txt=step_txt(pb, scale), better="low", bar=False))
        if scaled:
            out.append(dict(kind="note", name=_(
                "Animação fixa: o passo não mudou com a ASPD diferente dos dois testes. Animação que encurta com a "
                "ASPD: ficou mais rápida com mais ASPD.")))
        # de uma tecla à seguinte: o mínimo do jogo (com o ping e a ASPD mais baixa do teste) e 0,03 s depois dele,
        # porque a skill apertada antes do fim da espera fica na fila do cliente e se perde quando a macro repete
        head(_("Espera para a macro (o mínimo do jogo com a ASPD mais baixa do teste + 0,03 s)"))
        # como estava cada teste (a ASPD das esperas, o ping e o FPS): um quadro de cada lado
        out.append(dict(kind="boxes", name=_("Como estava o teste"), a=_conditions(a, ca),
                        b=_conditions(b, cb) if b else None))
        for sn in steps:
            pa, pb = sa_.get(sn), sb_.get(sn)
            row(sn, pa and pa.get("macro"), pb and pb.get("macro"), secs, better=None, bar=False)

        def cycle(rec):
            got = [s.get("macro") for s in rec.get("steps") or ()]
            return sum(got) if got and None not in got and rec.get("floor") is not None else None
        if cycle(ca) is not None or cycle(cb) is not None:
            row(_("Volta com essas esperas"), cycle(ca), cycle(cb), secs, better=None, bar=False)
    # skills: o dano de cada uma (as que mais renderam nos dois)
    ka = {k["name"]: k for k in a.get("skills") or []}
    kb = {k["name"]: k for k in b.get("skills") or []}
    names = sorted(set(ka) | set(kb), key=lambda n: -max((ka.get(n) or {}).get("total", 0), (kb.get(n) or {}).get("total", 0)))
    if names:
        head(_("Skills (dano)"))
        for n in names[:SIDE_SKILLS]:
            ra, rb = ka.get(n) or {}, kb.get(n) or {}
            row(n, ra.get("total"), rb.get("total"), whole)
    # fora os status de serviço (bônus de XP e de drop, Portal): os testes salvos antes de eles virarem serviço ainda
    # os têm guardados
    svc = _service_names()
    ba = {x["name"]: x for x in a.get("buffs") or [] if x["name"] not in svc}
    bb = {x["name"]: x for x in b.get("buffs") or [] if x["name"] not in svc}
    names = sorted(set(ba) | set(bb), key=lambda n: (-max((ba.get(n) or {}).get("uptime") or 0,
                                                          (bb.get(n) or {}).get("uptime") or 0), n))
    if names:
        head(_("Buffs (tempo ativo)"))
        for n in names[:SIDE_BUFFS]:
            row(n, (ba.get(n) or {}).get("uptime"), (bb.get(n) or {}).get("uptime"), lambda v: dec("%.0f%%" % (v * 100)))
    ia = {x["name"]: x["n"] for x in a.get("items") or []}
    ib = {x["name"]: x["n"] for x in b.get("items") or []}
    names = sorted(set(ia) | set(ib), key=lambda n: -max(ia.get(n, 0), ib.get(n, 0)))
    if names:
        head(_("Itens usados"))
        for n in names[:SIDE_ITEMS]:
            row(n, ia.get(n), ib.get(n), whole, better=None)
    return out


def equip_diff(a, b):
    """Slots cujo item mudou entre os dois testes."""
    if not b:
        return set()
    ea = {e["slot"]: e["item"] for e in a.get("equip") or []}
    eb = {e["slot"]: e["item"] for e in b.get("equip") or []}
    return {s for s in set(ea) | set(eb) if ea.get(s) != eb.get(s)}


def compare(a, b):
    """Linhas de comparação entre dois testes (a = mais novo/escolhido, b = referência)."""
    def pct(x, y):
        return ((x - y) / y) if y else None

    summary = []
    for key, label in (("dps", _("DPS (em combate)")), ("eff_dps", _("DPS do 1º ao último golpe")), ("damage", _("Dano")),
                       ("combat_ms", _("Tempo em combate")), ("hits", _("Acertos")), ("max_hit", _("Maior golpe"))):
        va, vb = a.get(key) or 0, (b or {}).get(key) or 0
        summary.append(dict(name=label, key=key, a=va, b=vb if b else None, diff=pct(va, vb) if b else None))
    skills = {}
    for side, rec in (("a", a), ("b", b)):
        for k in (rec or {}).get("skills", []):
            row = skills.setdefault(k["name"], dict(name=k["name"], a=0, a_share=0, b=0, b_share=0))
            row[side] = k["total"]
            row[side + "_share"] = k["share"]
    for row in skills.values():
        row["diff"] = pct(row["a"], row["b"]) if b else None
    equip = {}
    order = []
    for side, rec in (("a", a), ("b", b)):
        for e in (rec or {}).get("equip", []):
            if e["slot"] not in equip:
                order.append(e["slot"])
            equip.setdefault(e["slot"], dict(slot=e["slot"], a="", b=""))[side] = e["item"]
    equip_rows = [dict(equip[s], changed=bool(b) and equip[s]["a"] != equip[s]["b"]) for s in order]
    buffs = {}
    for side, rec in (("a", a), ("b", b)):
        for x in (rec or {}).get("buffs", []):
            buffs.setdefault(x["name"], dict(name=x["name"], kind=x.get("kind", ""), a=None, b=None))[side] = x["uptime"]
    return dict(summary=summary, skills=sorted(skills.values(), key=lambda r: -(r["a"] or r["b"])),
                equip=equip_rows, buffs=sorted(buffs.values(), key=lambda r: (r["kind"], r["name"])))
