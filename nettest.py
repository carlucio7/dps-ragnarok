# -*- coding: utf-8 -*-
"""Relatório de teste de uma sessão da captura de rede (para quem desenvolve conferir as contas de XP).

A rede traz a XP exata que o servidor avisa. Nos replays a XP é estimada (tabela do
monstro x penalidade x bônus x a parte do dano). Este relatório põe as duas lado a lado na mesma sessão, para se ver
onde a estimativa erra e por quê: por estado dos bônus, por monstro, por tipo de divisão do grupo, por missão.

Um arquivo JSON por sessão, em <pasta das sessões>\\testes\\, sem nada pessoal: sem nomes de personagem, de conta ou
de arquivo (o personagem e a sessão aparecem como marcas sorteadas neste PC). O processo de captura gera sozinho,
num processo à parte e em baixa prioridade (`ReplayMaster.exe --rede-teste SESSAO.rrf`): quando a sessão acaba, a
cada meia hora enquanto ela dura, e para as sessões que ficaram sem relatório. `tools/ler_testes_rede.py` junta todos.

A comparação com "o que a versão de replay mostraria" só vale na sessão que começou com o personagem entrando no jogo
(`trusted`): só nela o programa sabe o equipamento vestido e os efeitos desde o começo, como num replay.
"""

import bisect
import copy
import hashlib
import json
import os
import sys
import time

import selfrun

ARG = "--rede-teste"
DIR = "testes"                # subpasta das sessões com os relatórios
VERSION = 1
SNAP_S = 30 * 60              # a sessão que segue aberta ganha um relatório novo a cada tanto
BUCKET_MS = 10 * 60000        # a linha do tempo do relatório: real e lista a cada 10 min
TOP_VALUES = 4                # os valores de XP mais vistos de cada monstro (um por estado dos bônus)


def out_dir(net_dir):
    return os.path.join(net_dir, DIR)


def secret_of(cfg_dir):
    """O sorteio deste PC (o mesmo do relatório de aprendizado): as marcas não deixam descobrir nomes."""
    try:
        with open(os.path.join(cfg_dir, "aprendizado.json"), encoding="utf-8") as f:
            data = json.load(f)
        for d in (data, data.get("xp_learn") if isinstance(data, dict) else None):
            if isinstance(d, dict) and isinstance(d.get("secret"), str) and d["secret"]:
                return d["secret"]
    except (OSError, ValueError):
        pass
    return "rm"


def _mark(secret, text):
    return hashlib.sha1(("%s|%s" % (secret, text)).encode("utf-8")).hexdigest()[:10]


def report_name(session_path, secret):
    """O nome do relatório de uma sessão: a data e a hora do nome dela e uma marca (o nome do personagem, que o
    arquivo da sessão leva, não aparece)."""
    base = os.path.basename(session_path)
    parts = base.split("_")
    when = "_".join(parts[1:3]) if len(parts) >= 3 and parts[0].lower() == "rede" else "sessao"
    return "teste_%s_%s.json" % (when, _mark(secret, base.lower()))


def report_path(session_path, secret):
    return os.path.join(out_dir(os.path.dirname(session_path)), report_name(session_path, secret))


def _ratio(a, b):
    return round(a / b, 4) if b else None


def _replay_view(c, cfg):
    """O que a versão de replay mostraria desta mesma sessão: as contas com a rede desligada (como se o arquivo
    fosse um replay do jogo). Devolve (estimativa, posição no nível)."""
    import xp
    was = c.net
    c.net = False
    c.version += 1                               # as contas guardadas eram da sessão com a rede
    xp._CACHE.pop("sc", None)
    try:
        est = xp.estimate(c, cfg)
        est = dict(est, rows=None)               # só os números: as linhas são regravadas pela próxima conta
        try:
            pr = xp.progress(c, cfg)
        except Exception:  # noqa: BLE001 - sem ponto exato no começo (sessão pega no meio) não há posição
            pr = None
    finally:
        c.net = was
        c.version += 1
        xp._CACHE.pop("sc", None)
    return est, pr


def build(c, cfg, version="", source=None):
    """O relatório de teste (dict) da sessão `c`. Nada daqui mexe na configuração: as contas rodam numa cópia."""
    import xp
    cfg = copy.deepcopy(cfg or {})
    s = c.session
    lrn = cfg.get("xp_learn") if isinstance(cfg.get("xp_learn"), dict) else {}
    secret = lrn.get("secret") or "rm"
    maps = {}
    for a, b, m in c.map_spans():
        k = xp.map_key(m) or "?"
        maps[k] = maps.get(k, 0) + (b - a)
    trusted = xp.net_trusted(c)
    est = xp.estimate(c, cfg)
    has_level = bool(s.base_level)
    out = dict(
        v=VERSION, kind="rede-teste", program=version, made=time.strftime("%Y-%m-%d %H:%M"),
        session=dict(start="%04d-%02d-%02d %02d:%02d" % tuple(s.recorded_at[:5]) if s.recorded_at else None,
                     id=_mark(secret, os.path.basename(getattr(c, "path", "") or "").lower()),
                     mins=round(c.now / 60000.0, 1), finished=bool(getattr(c, "finished", False)),
                     fresh=bool(getattr(c, "net_fresh", False)), trusted=trusted, source=source,
                     char=_mark(secret, "char|%s" % s.gid) if s.gid else None, job=s.job or None,
                     level0=xp.level_at(c, 0) if has_level else None,
                     level1=xp.level_at(c, c.now) if has_level else None,
                     maps=[[m, round(ms / 60000.0, 1)] for m, ms in sorted(maps.items(), key=lambda kv: -kv[1])[:6]],
                     party=len(c.party), kills=est["kills"], my_deaths=sum(1 for _t, a in c.death_log if a == c.me)),
        notes=[])
    if not getattr(c, "net_fresh", False):
        out["notes"].append("sessão pega no meio do jogo: a lista não conhece o equipamento vestido nem os efeitos de "
                            "antes; a comparação com a versão de replay não vale")
    rates = xp.net_rates(c)
    out["rates"] = (dict(exp=rates["exp"], drop=rates["drop"], death=rates["death"], event=rates["event"],
                         drop_event=rates["drop_event"], used=xp.server_said(c, cfg)) if rates else None)
    if not est.get("net"):
        out["xp"] = None
        out["notes"].append("sem XP exata (nenhum ganho avisado pelo servidor nesta sessão)")
        return out

    # --- o real (servidor) e a lista de bônus, abate a abate
    real_total, real_kills, real_quests = est["xp"], est["kill_xp"], est["quest_xp"]
    origin = {k: round(v) for k, v in est["origin"].items()}
    quests_net = [dict(q) for q in est["quests"]]
    per_hour = est["per_hour"]
    lc = xp.calib_list(cfg)
    by = xp._net_state(c)["by_kill"]
    lst = xp.estimate(c, lc)                         # os totais das linhas passam a ser os da lista
    wins, sets, marks, spots = xp.windows(c, lc), xp.settings(lc, c), xp.marks_of(c, lc), xp.event_spots(c)
    parts = xp._parts(c, lc, wins, sets)
    pm = xp.party_miracles(c)
    spot_on = (sets.get("spot") or {}).get("on", True)
    states, shares, mobs, unknown, buckets = {}, {}, {}, {}, {}
    bosses = []
    real = lista = base = missed = 0.0
    n = 0
    for r in lst["rows"]:
        g = by.get((r["t"], r["aid"]))
        b = buckets.setdefault(int(r["t"] // BUCKET_MS), [0.0, 0.0])
        if r.get("mvp"):
            # o chefe de quem levou o MVP: a XP exata dele são dois ganhos (o do MVP, sem o bônus dos itens, e o do
            # abate, sem a tabela de nível). Fica à parte, com a conta da lista ao lado, para conferir a regra
            a = parts.at(r["t"])
            bonus = r["mvp"] * xp.factor_at(r["t"], wins, sets, None, marks, a, spots) * xp.mvp_part(a)
            bosses.append(dict(mob=r["mob"], lv=r["lv"], min=round(r["t"] / 60000.0, 1), notice=int(r["mvp"]),
                               table=(xp.MOB_EXP.get(r["mob"]) or [None, None])[1], real=round(g or 0),
                               est=round(r["total"] + bonus) if r.get("total") is not None else None,
                               attackers=r.get("attackers"), share=round(r["share"], 4), g=a["g"], k=a["k"], p=a["p"]))
            if g:
                b[0] += g
            continue
        if r["xp"] is None:                          # monstro fora da tabela: só o que o servidor deu
            if g:
                u = unknown.setdefault(r["mob"], dict(n=0, real=0.0, vals={}))
                u["n"] += 1
                u["real"] += g
                u["vals"][g] = u["vals"].get(g, 0) + 1
                b[0] += g
            continue
        if not r.get("total") or r.get("learned"):
            continue
        if not g:
            missed += r["total"]                     # a lista contou e o servidor não deu nada
            continue
        n += 1
        real += g
        lista += r["total"]
        base += r["xp"]
        b[0] += g
        b[1] += r["total"]
        a = parts.at(r["t"])
        kf = xp.kill_first(c, r, sets, pm)
        first = (a["first"] or xp.mark_pct(marks, r["t"], r["mob"])) if kf is None else kf
        spot = spots[r["mob"]] if spots and r["mob"] in spots and spot_on else a.get("spot", 0.0)
        sig = (a["g"], a["k"], a["p"], first, spot)
        e = states.setdefault(sig, [0, 0.0, 0.0, 0.0, r["t"], r["t"]])
        e[0] += 1
        e[1] += g
        e[2] += r["total"]
        e[3] += r["xp"]
        e[5] = r["t"]
        if r.get("even"):
            kind = "igual%d" % (r.get("members") or 1)
        elif r.get("attackers", 1) > 1 or abs(r["share"] - 1.0) > 1e-9:
            kind = "dividido"
        else:
            kind = "sozinho"
        sh = shares.setdefault(kind, [0, 0.0, 0.0])
        sh[0] += 1
        sh[1] += g
        sh[2] += r["total"]
        m = mobs.setdefault(r["mob"], dict(n=0, real=0.0, lista=0.0, lv=r["lv"], vals={}))
        m["n"] += 1
        m["real"] += g
        m["lista"] += r["total"]
        m["vals"][g] = m["vals"].get(g, 0) + 1
    levels = getattr(c, "mob_levels", None) or {}

    def top(vals):
        return [[int(v), k] for v, k in sorted(vals.items(), key=lambda kv: -kv[1])[:TOP_VALUES]]
    xp_out = dict(
        real=round(real_total), real_kills=round(real_kills), real_quests=round(real_quests), origin=origin,
        per_hour=round(per_hour) if per_hour else None,
        list=dict(n=n, real=round(real), est=round(lista), ratio=_ratio(real, lista), missed=round(missed),
                  factor_list=_ratio(lista, base), factor_real=_ratio(real, base)),
        states=[dict(g=sig[0], k=sig[1], p=sig[2], first=sig[3], spot=sig[4], n=e[0], real=round(e[1]),
                     est=round(e[2]), ratio=_ratio(e[1], e[2]), factor_list=_ratio(e[2], e[3]),
                     factor_real=_ratio(e[1], e[3]), mins=[round(e[4] / 60000.0, 1), round(e[5] / 60000.0, 1)])
                for sig, e in sorted(states.items(), key=lambda kv: -kv[1][0])[:24]],
        shares={k: dict(n=v[0], real=round(v[1]), est=round(v[2]), ratio=_ratio(v[1], v[2]))
                for k, v in sorted(shares.items())},
        mobs=[dict(mob=mob, lv=m["lv"], n=m["n"], table=(xp.MOB_EXP.get(mob) or [None, None])[1],
                   real=round(m["real"]), est=round(m["lista"]), ratio=_ratio(m["real"], m["lista"]),
                   values=top(m["vals"]))
              for mob, m in sorted(mobs.items(), key=lambda kv: -kv[1]["n"])[:30]],
        unknown=[dict(mob=mob, lv=levels.get(mob), n=u["n"], real=round(u["real"]), values=top(u["vals"]))
                 for mob, u in sorted(unknown.items(), key=lambda kv: -kv[1]["n"])[:30]],
        bosses=bosses[:40],
        timeline=[[k * BUCKET_MS // 60000, round(v[0]), round(v[1])] for k, v in sorted(buckets.items())],
    )

    # --- missões: quanto o servidor pagou em cada entrega, ao lado da conta da lista
    gains, _rest = xp.net_other(c)
    times = sorted({t for t, _q in xp._deliveries(c)})
    chunks = {}
    for t, _x in gains:
        i = bisect.bisect_right(times, t) - 1
        if i >= 0 and t - times[i] <= xp.QUEST_GAIN_MS:
            chunks[times[i]] = chunks.get(times[i], 0) + 1
    qlist = {(q["t"], q["quest"]): q for q in xp.quest_rows(c, lc, None, wins, sets)}
    xp_out["quests"] = []
    for q in quests_net:
        ql = qlist.get((q["t"], q["quest"])) or {}
        with_m, no_m = xp.quest_mult(q["t"], wins, sets), xp.quest_mult(q["t"], wins, sets, False)
        xp_out["quests"].append(dict(
            quest=q["quest"], min=round(q["t"] / 60000.0, 1), paid=round(q["xp"] or 0), parts=chunks.get(q["t"], 0),
            base=round(ql["base"]) if ql.get("base") else None, mult=round(with_m, 3), mult_no_miracle=round(no_m, 3),
            handin=bool(q.get("handin")), level=xp.level_at(c, q["t"]) if has_level else None))

    # --- a barra: subidas de nível e o que as mortes tiraram (a barra que o servidor manda cai)
    ups = [t for t, _lv in getattr(c, "level_ups", ())]
    xp_out["level_ups"] = [[round(t / 60000.0, 1), lv] for t, lv in getattr(c, "level_ups", ())]
    losses = []
    mk = getattr(c, "xp_marks", None) or []
    for (t0, x0), (t1, x1) in zip(mk, mk[1:]):
        if x1 < x0 and not any(t0 - 500 <= u <= t1 + 500 for u in ups):
            nd = xp.need(c, cfg, xp.level_at(c, t1)) if has_level else None
            losses.append([round(t1 / 60000.0, 1), int(x0 - x1), round(100.0 * (x0 - x1) / nd, 3) if nd else None])
    xp_out["losses"] = losses[:20]
    pr_real = xp.progress(c, cfg) if has_level else None
    xp_out["level_end"] = (dict(level=pr_real["level"], pct=round(pr_real["pct"], 3))
                           if pr_real and pr_real.get("pct") is not None else None)

    # --- o que a versão de replay mostraria desta sessão (com a configuração de agora: modo, bônus, medidas)
    rep, pr_rep = _replay_view(c, cfg)
    xp_out["replay"] = dict(
        comparable=trusted, mode=cfg.get("xp_mode") if cfg.get("xp_mode") in xp.MODES else "auto",
        source=[str(x) for x in rep["source"]], correction=round(rep["correction"], 4) if rep["correction"] else None,
        est=round(rep["xp"]), est_kills=round(rep["kill_xp"]), est_quests=round(rep["quest_xp"]),
        quests_unknown=rep["quests_unknown"], unknown_kills=rep["unknown"],
        ratio_kills=_ratio(rep["kill_xp"], real_kills), ratio_total=_ratio(rep["xp"], real_total),
        per_hour=round(rep["per_hour"]) if rep.get("per_hour") else None,
        level_end=(dict(level=pr_rep["level"], pct=round(pr_rep["pct"], 3))
                   if pr_rep and pr_rep.get("pct") is not None else None))
    xp.estimate(c, cfg)                              # as linhas dos abates voltam a ter os totais da conta da tela
    out["xp"] = xp_out

    # --- os bônus como a lista os viu (quanto da sessão cada um valeu, e o %)
    bon = {}
    for k, v in xp.sim_real(c, lc).items():
        if v.get("cover") is None:
            if v.get("counted"):
                bon[k] = [100, v["pct"]]
        elif v["cover"] > 0.005:
            bon[k] = [round(100 * v["cover"]), v["pct"]]
    out["bonus"] = bon
    return out


def write(c, cfg, net_dir, version="", source=None, secret=None):
    """Monta e grava o relatório de teste da sessão; devolve o caminho."""
    rep = build(c, cfg, version, source)
    if secret is None:
        lrn = (cfg or {}).get("xp_learn")
        secret = (lrn.get("secret") if isinstance(lrn, dict) else None) or "rm"
    folder = out_dir(net_dir)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, report_name(getattr(c, "path", "") or "sessao", secret))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    return path


def pending(net_dir, secret, busy=(), limit=8):
    """As sessões da pasta que ainda não têm relatório (as mais novas primeiro, até `limit`), fora as de `busy`."""
    busy = {os.path.normcase(p) for p in busy}
    try:
        names = [n for n in os.listdir(net_dir) if n.lower().endswith(".rrf")]
    except OSError:
        return []
    out = []
    for name in sorted(names, reverse=True):
        path = os.path.join(net_dir, name)
        if os.path.normcase(path) in busy or os.path.exists(report_path(path, secret)):
            continue
        out.append(path)
        if len(out) >= limit:
            break
    return out


def command(session_path, live=False):
    """A linha de comando do processo que gera o relatório de uma sessão."""
    if getattr(sys, "frozen", False):
        args = [sys.executable]
    else:
        exe = sys.executable
        if os.path.basename(exe).lower() == "python.exe":
            alt = os.path.join(os.path.dirname(exe), "pythonw.exe")
            exe = alt if os.path.exists(alt) else exe
        args = [exe, os.path.join(os.path.dirname(os.path.abspath(__file__)), "dpsmeter.py")]
    return args + [ARG, session_path] + (["--viva"] if live else [])


def spawn(session_path, live=False):
    """Abre o processo do relatório (sem janela, em baixa prioridade). Devolve o Popen ou None."""
    import subprocess
    flags = (0x08000000 | 0x00000040) if os.name == "nt" else 0       # CREATE_NO_WINDOW | IDLE_PRIORITY_CLASS
    try:
        return subprocess.Popen(command(session_path, live), close_fds=True, creationflags=flags,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                env=selfrun.env())
    except OSError:
        return None


def child(argv, load_config, version=""):
    """`--rede-teste SESSAO.rrf [--viva]`: lê a sessão inteira e grava o relatório de teste dela. Só lê a
    configuração (para saber os bônus e as medidas); não grava nada nela."""
    import meter
    import xp
    i = argv.index(ARG)
    path = argv[i + 1] if i + 1 < len(argv) else ""
    if not path or not os.path.isfile(path):
        return 2
    cfg = load_config()
    # a sessão fica na pasta da configuração, longe do jogo: sem dizer onde ele está, a lista de itens não carregava e
    # gear_ready() dava pronto sem ela, e o relatório contava a lista sem o bônus de XP do que está vestido (o
    # engenheiro do usuário, 13 e 14/12: Manopla e Escudo Sombrios de EXP, Medalha de Experiência e Balões da Família
    # Poring = +55%; a XP real saía 1,2 a 1,37 × a lista em todo mapa, sozinho também)
    import clientdata
    for d in ([cfg.get("folder")] if cfg.get("folder") else []) + meter.find_replay_dirs():
        clientdata.NAMES.use_folder(d)
    t0 = time.time()
    while not xp.gear_ready() and time.time() - t0 < 120:
        time.sleep(0.3)
    rf = meter.ReplayFile(path)
    while rf.poll():
        pass
    if not rf.ready:
        return 3
    c = rf.combat
    c.finished = "--viva" not in argv
    source = None
    try:
        with open(path[:-4] + meter.NET_LOG_EXT, encoding="utf-8") as f:
            first = json.loads(f.readline() or "{}")
        source = first.get("fonte") if isinstance(first, dict) else None
    except (OSError, ValueError):
        pass
    try:
        write(c, cfg, os.path.dirname(path), version, source, secret_of(os.path.dirname(os.path.dirname(path))))
    except Exception:  # noqa: BLE001 - o motivo fica ao lado, para quem desenvolve
        import traceback
        try:
            os.makedirs(out_dir(os.path.dirname(path)), exist_ok=True)
            with open(os.path.join(out_dir(os.path.dirname(path)), "erros.log"), "a", encoding="utf-8") as f:
                f.write("%s %s\n%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), os.path.basename(path)[:24],
                                         traceback.format_exc()))
        except OSError:
            pass
        return 1
    return 0
