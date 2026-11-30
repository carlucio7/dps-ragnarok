# -*- coding: utf-8 -*-
"""Os históricos de farm e de caça de MVPs (o usuário, 2026-11-28: "eu gostei bastante da aba histórico para o
produção e gostaria que ela existisse também para sessões de farm e de caça de mvps. Mesmo modelo, alimentação
diferente").

O mesmo guardador do Histórico da produção (production.History: uma lista de resumos em JSON ao lado da configuração, o
mais novo primeiro, a mesma gravação troca o resumo antigo): historico_farm.json e historico_caca.json. Cada resumo é
só números e nomes, para ficar de pé sem o replay.

Farm: uma gravação com pelo menos FARM_MIN_KILLS abates com XP e sem criação de itens (essa vai para a produção).
Caça de MVPs: cada vez que o modo foi ligado (hunt.Session), do ligar ao desligar (atravessa gravações no mesmo mapa)."""
import os
import time

import production

FARM_FILE = "historico_farm.json"
HUNT_FILE = "historico_caca.json"
FARM_MIN_KILLS = 10


def store(cfg_dir, name):
    return production.History(os.path.join(cfg_dir, name))


def _char_key(c):
    s = c.session
    return "%s|%s" % (getattr(s, "gid", "") or "", getattr(s, "player", "") or "")


def farm_key(c):
    when = "-".join(str(v) for v in (getattr(c.session, "recorded_at", None) or ()))
    return "farm|%s|%s" % (_char_key(c), when)


def farm_record(c, cfg):
    """O resumo de uma gravação de farm, ou None (poucos abates, ou produção)."""
    import meter
    import xp
    if c is None or (getattr(c, "prod", None) is not None and c.prod.crafts):
        return None
    rows = xp.kills(c)[0]
    known = [r for r in rows if r["xp"]]
    if len(known) < FARM_MIN_KILLS:
        return None
    s = c.session
    est = xp.party_est(c, cfg, xp.estimate(c, cfg))
    kind, info = est["source"]
    src = est.get("party") or ("leitura" if info == "leitura" else kind)
    # os mapas pelos abates
    spans = sorted(c.map_spans())
    maps = {}
    for r in rows:
        m = None
        for st, _e, mp in spans:
            if st <= r["t"]:
                m = mp
            else:
                break
        m = xp.map_key(m or c.map or s.map)
        maps[m] = maps.get(m, 0) + 1
    mobs = sorted(xp.by_monster(rows), key=lambda m: -m["kills"]) if hasattr(xp, "by_monster") else []
    picked = [r for r in c.drop_summary() if r.get("mine")]
    picked.sort(key=lambda r: -r["mine"])
    deaths = [t for t, aid in c.death_log if aid == c.me]
    ups = list(getattr(c, "level_ups", ()) or ())
    pr = xp.progress(c, cfg)
    return dict(id="%d" % int(time.time() * 1000), key=farm_key(c), saved_at=time.time(),
                recorded_at=list(getattr(s, "recorded_at", None) or ()) or None, char=getattr(s, "player", "") or "",
                job=getattr(s, "job", 0), map=max(maps.items(), key=lambda kv: kv[1])[0] if maps else (c.map or ""),
                maps=sorted(([m, n] for m, n in maps.items()), key=lambda x: -x[1])[:5], dur=int(c.now),
                file=os.path.basename(getattr(c, "path", "") or ""), kills=len(rows), known=len(known),
                kills_per_min=est.get("kills_per_min"), xp=est["xp"], pct=est.get("pct"), per_hour=est.get("per_hour"),
                per_hour_pct=est.get("per_hour_pct"), src=src, factor=est.get("factor"),
                level=getattr(s, "base_level", None), level_end=ups[-1][1] if ups else getattr(s, "base_level", None),
                level_pct=pr["pct"] if pr and pr.get("pct") is not None else None, ups=len(ups), deaths=len(deaths),
                mvps=len([v for _t, v in getattr(c, "mvp_exp", ()) if v > 0]),
                quests=len(getattr(c, "quests_done", ()) or ()),
                party=max([r.get("members", 1) for r in rows if r.get("even")] or [1]),
                mobs=[[m.get("name") or meter.monster_name(m.get("key")), m["kills"]] for m in mobs],
                items=[[r["item"], r.get("name") or meter.item_name(r["item"]), r["mine"]] for r in picked],
                picked=sum(r["mine"] for r in picked), v=2)    # v2 (teste72): todos os itens e monstros, não só 6


def hunt_records(sess, cfg):
    """Os resumos de uma caça (hunt.Session), um por mapa em que ela passou (o usuário, teste62, viu o tempo e os
    teleportes somarem de um mapa para o outro): cada um com o tempo de caça nele, os teleportes, os Espelhos, se
    achou e como acabou. Mapa em que quase nada aconteceu (menos de 30 s, sem teleporte, sem achar) fica de fora."""
    import hunt
    c = sess.combat
    if c is None:
        return []
    s = c.session
    out = []
    for sm in sess.summaries():
        if sm["time_on"] < 30 and not sm["teleports"] and sm["first_seen"] is None and not sm["dead"]:
            continue
        started = sm["started"] or sess.started
        targets = sm["targets"]
        dead = sm["dead"]
        if dead and dead.get("until"):
            dead["back"] = [dead["until"], dead["until"] + hunt.RESPAWN_WINDOW_MIN * 60]
        found = sm["first_seen"]
        out.append(dict(id="%d-%s" % (int(started * 1000), sm["map"]),
                        key="caça|%s|%s|%d" % (_char_key(c), sm["map"], int(started)),
                        saved_at=time.time(), started=started, ended=started + sm["time_on"],
                        recorded_at=list(time.localtime(started)[:6]), char=getattr(s, "player", "") or "",
                        job=getattr(s, "job", 0), map=sm["map"], maps=[sm["map"]],
                        mvp=[hunt.boss_name(m) for m in targets][:1], mvp_id=targets[0] if targets else None,
                        dur=int(sm["time_on"] * 1000), teleports=sm["teleports"], mirror=sm["mirror"],
                        sightings=sm["sightings"], seen=round(sm["seen"], 3),
                        found_after=int((found - started) * 1000) if found and found >= started else None,
                        found=found is not None, status=sm["status"], dead=dead))
    return out
