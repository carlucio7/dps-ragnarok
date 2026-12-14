# -*- coding: utf-8 -*-
"""Junta os relatórios de teste da captura de rede (nettest, um JSON por sessão) num resumo para quem desenvolve.

    python tools\\ler_testes_rede.py [PASTA] [--desde AAAA-MM-DD] [--mapa NOME] [--tudo]

Sem pasta, lê %APPDATA%\\RODpsMeter\\rede\\testes. O que sai, nesta ordem:

  1. as sessões (quantas servem para comparar: as que começaram no login);
  2. a previsão da versão de replay contra o real, por mapa (só sessões comparáveis);
  3. a lista de bônus contra o real por estado dos bônus (onde a fórmula erra);
  4. por monstro (a XP da tabela confere?) e os monstros fora da tabela;
  5. a divisão do grupo (sozinho, dividido, divisão igual);
  6. as missões (quanto o servidor pagou; o Milagre dobrou?);
  7. as perdas ao morrer e as taxas do servidor.

Com --tudo, as sessões pegas no meio do jogo entram nas contas 3 a 5 (nelas a lista não conhece o equipamento nem os
efeitos de antes, então real ÷ lista sai alto: serve para ver padrões, não para medir).
"""

import glob
import json
import os
import sys


def load(folder, since=None, only_map=None):
    out = []
    for path in sorted(glob.glob(os.path.join(folder, "teste_*.json"))):
        try:
            with open(path, encoding="utf-8") as f:
                r = json.load(f)
        except (OSError, ValueError):
            continue
        s = r.get("session") or {}
        if r.get("kind") != "rede-teste" or not s:
            continue
        if since and (s.get("start") or "") < since:
            continue
        maps = [m for m, _mins in s.get("maps") or []]
        if only_map and only_map not in maps:
            continue
        r["_file"] = os.path.basename(path)
        r["_map"] = maps[0] if maps else "?"
        out.append(r)
    return out


def x3(v):
    return "×%.3f" % v if v is not None else "×?"


def big(v):
    return "{:,}".format(int(v)).replace(",", ".") if v is not None else "?"


def wratio(rows):
    """real ÷ estimado somando os dois lados de cada linha (pesa pela XP)."""
    real = sum(r["real"] for r in rows)
    est = sum(r["est"] for r in rows)
    return real / est if est else None


def digest(reps, everything=False):
    lines = []
    add = lines.append
    with_xp = [r for r in reps if r.get("xp")]
    good = [r for r in with_xp if (r["session"].get("trusted") or r["xp"]["replay"].get("comparable"))]
    used = with_xp if everything else good
    add("== Sessões ==")
    add("%d relatórios; %d com XP; %d comparáveis (começaram no login); %.1f h de jogo com XP" % (
        len(reps), len(with_xp), len(good), sum(r["session"].get("mins") or 0 for r in with_xp) / 60.0))
    for r in with_xp[-40:]:
        s, x = r["session"], r["xp"]
        add("  %s · %s · %s min · classe %s nível %s→%s · %s abates · XP %s · %s%s" % (
            s.get("start"), r["_map"], s.get("mins"), s.get("job"), s.get("level0"), s.get("level1"), s.get("kills"),
            big(x["real"]), "login" if s.get("trusted") else "meio do jogo", "" if s.get("finished") else " (aberta)"))
    add("")

    add("== Previsão da versão de replay × real (só sessões do login) ==")
    add("mapa · sessões · abates · replay ÷ real nos abates (o que a pessoa veria) · lista pura: real ÷ lista")
    by = {}
    for r in good:
        by.setdefault(r["_map"], []).append(r)
    for mp, rs in sorted(by.items(), key=lambda kv: -sum(r["xp"]["list"]["n"] for r in kv[1])):
        est = sum(r["xp"]["replay"]["est_kills"] for r in rs)
        real = sum(r["xp"]["real_kills"] for r in rs)
        each = [r["xp"]["replay"]["ratio_kills"] for r in rs if r["xp"]["replay"]["ratio_kills"]]
        lst = wratio([r["xp"]["list"] for r in rs])
        add("  %s · %d · %d · %s (de %s a %s) · %s" % (
            mp, len(rs), sum(r["xp"]["list"]["n"] for r in rs), x3(est / real if real else None),
            x3(min(each)) if each else "?", x3(max(each)) if each else "?", x3(lst)))
    if not good:
        add("  nenhuma ainda: entre no jogo com a captura já ligada e farme")
    add("")

    add("== Lista × real por estado dos bônus%s ==" % (" (todas as sessões)" if everything else ""))
    add("evento/VIP/Cetro (g) · itens/Njord (k) · manual/Kafra (p) · Milagre ou Oposição · spotlight · abates · "
        "fator real · fator da lista · real ÷ lista")
    states = {}
    for r in used:
        for st in r["xp"]["states"]:
            k = (st["g"], st["k"], st["p"], st["first"], st["spot"])
            e = states.setdefault(k, dict(n=0, real=0.0, est=0.0, fr=0.0))
            e["n"] += st["n"]
            e["real"] += st["real"]
            e["est"] += st["est"]
            if st.get("factor_real"):
                e["fr"] += st["factor_real"] * st["n"]
    for k, e in sorted(states.items(), key=lambda kv: -kv[1]["n"])[:30]:
        ratio = e["real"] / e["est"] if e["est"] else None
        fr = e["fr"] / e["n"] if e["n"] else None
        flag = "  <<<" if ratio is not None and abs(ratio - 1.0) > 0.02 else ""
        add("  g%g k%g p%g f%g s%g · %d · %s · %s · %s%s" % (
            k + (e["n"], x3(fr), x3(fr / ratio if fr and ratio else None), x3(ratio), flag)))
    add("")

    add("== Por monstro (real ÷ lista; o que foge dos outros tem a XP da tabela diferente) ==")
    mobs = {}
    for r in used:
        base = r["xp"]["list"]["ratio"] or 1.0
        for m in r["xp"]["mobs"]:
            e = mobs.setdefault(m["mob"], dict(n=0, real=0.0, est=0.0, lv=m.get("lv"), table=m.get("table"), rel=0.0))
            e["n"] += m["n"]
            e["real"] += m["real"]
            e["est"] += m["est"]
            if m.get("ratio"):
                e["rel"] += (m["ratio"] / base) * m["n"]         # contra a média da própria sessão
    for mob, e in sorted(mobs.items(), key=lambda kv: -kv[1]["n"])[:40]:
        rel = e["rel"] / e["n"] if e["n"] else None
        flag = "  <<<" if rel is not None and abs(rel - 1.0) > 0.004 else ""
        add("  %s nível %s · tabela %s · %d abates · %s · contra a média da sessão %s%s" % (
            mob, e["lv"], big(e["table"]), e["n"], x3(e["real"] / e["est"] if e["est"] else None), x3(rel), flag))
    unknown = {}
    for r in with_xp:
        for u in r["xp"]["unknown"]:
            e = unknown.setdefault(u["mob"], dict(n=0, lv=u.get("lv"), vals={}))
            e["n"] += u["n"]
            for v, k in u.get("values") or []:
                e["vals"][v] = e["vals"].get(v, 0) + k
    if unknown:
        add("fora da tabela (XP por abate como o servidor deu, com os bônus da hora):")
        for mob, e in sorted(unknown.items(), key=lambda kv: -kv[1]["n"]):
            top = sorted(e["vals"].items(), key=lambda kv: -kv[1])[:4]
            add("  %s nível %s · %d abates · %s" % (mob, e["lv"], e["n"], ", ".join("%s (%d)" % (big(v), k)
                                                                                 for v, k in top)))
    add("")

    add("== Divisão (real ÷ lista) ==")
    shares = {}
    for r in used:
        for kind, v in (r["xp"].get("shares") or {}).items():
            e = shares.setdefault(kind, dict(n=0, real=0.0, est=0.0))
            e["n"] += v["n"]
            e["real"] += v["real"]
            e["est"] += v["est"]
    for kind, e in sorted(shares.items()):
        add("  %s · %d abates · %s" % (kind, e["n"], x3(e["real"] / e["est"] if e["est"] else None)))
    origin = {}
    for r in with_xp:
        for k, v in r["xp"]["origin"].items():
            origin[k] = origin.get(k, 0) + v
    tot = sum(origin.values()) or 1
    add("  origem da XP: " + " · ".join("%s %.1f%%" % (k, 100.0 * v / tot) for k, v in sorted(origin.items())))
    add("")

    add("== Missões (o que o servidor pagou) ==")
    quests = {}
    for r in with_xp:
        for q in r["xp"]["quests"]:
            quests.setdefault(q["quest"], []).append((q, r["session"].get("trusted")))
    for qid, rows in sorted(quests.items()):
        for q, trusted in rows[-6:]:
            base = q.get("base")
            rel = (q["paid"] / base) if base else None
            verdict = ""
            if rel and q.get("mult") and q.get("mult_no_miracle"):
                if abs(rel / q["mult"] - 1) < 0.01 and q["mult"] != q["mult_no_miracle"]:
                    verdict = " · o Milagre dobrou"
                elif abs(rel / q["mult_no_miracle"] - 1) < 0.01 and q["mult"] != q["mult_no_miracle"]:
                    verdict = " · o Milagre NÃO dobrou"
                elif abs(rel / q["mult"] - 1) >= 0.01:
                    verdict = " · não fecha com a lista (×%.3f esperado)" % q["mult"]
            add("  %s · pagou %s em %d parcela(s) · tabela %s · pago ÷ tabela %s%s%s" % (
                qid, big(q["paid"]), q.get("parts") or 0, big(base), x3(rel), verdict,
                "" if trusted else " · (sessão do meio do jogo)"))
    if not quests:
        add("  nenhuma entrega ainda")
    add("")

    add("== Mortes e taxas ==")
    for r in with_xp:
        for at, lost, pct in r["xp"].get("losses") or []:
            add("  %s · aos %s min · perdeu %s (%s%% do nível)" % (r["session"].get("start"), at, big(lost), pct))
    rates = {}
    for r in reps:
        if r.get("rates"):
            k = (r["rates"]["exp"], r["rates"]["drop"], r["rates"]["death"])
            rates.setdefault(k, []).append(r["session"].get("start") or "")
    for (exp, drop, death), days in sorted(rates.items(), key=lambda kv: min(kv[1])):
        add("  taxas: EXP %g%% · drop %g%% · perda ao morrer %g%% · de %s a %s (%d sessões)" % (
            exp, drop, death, min(days)[:10], max(days)[:10], len(days)))
    return "\n".join(lines)


def main(argv):
    rest, opts = list(argv[1:]), {}
    for name in ("--desde", "--mapa"):         # a opção e o valor dela saem antes de procurar a pasta (o valor de
        if name in rest:                       # --desde era tomado como a pasta)
            at = rest.index(name)
            opts[name] = rest[at + 1] if at + 1 < len(rest) else None
            del rest[at:at + 2]
    args = [a for a in rest if not a.startswith("--")]
    folder = args[0] if args else os.path.join(os.environ.get("APPDATA", ""), "RODpsMeter", "rede", "testes")
    since, only_map = opts.get("--desde"), opts.get("--mapa")
    reps = load(folder, since, only_map)
    if not reps:
        print("nenhum relatório de teste em %s" % folder)
        return 1
    print(digest(reps, "--tudo" in argv))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
