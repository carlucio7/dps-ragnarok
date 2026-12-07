# -*- coding: utf-8 -*-
"""Relatório completo de uma sessão: o que o medidor leu (dano, XP, abates, drops, mortes, buffs) e, se a sessão
veio da captura de rede, como a captura se saiu (pacotes, o que só a rede trouxe, o que o programa ainda não lê, o
que o jogo enviou).

É um texto para o jogador ler e, se quiser, mandar para quem desenvolve o programa: o programa não envia nada. Com
`names=False` os jogadores aparecem pela classe (o próprio como "Você") e o nome do arquivo não entra. Serve para
qualquer .rrf; num replay gravado pelo jogo só a parte da captura fica de fora.
"""

import collections
import json
import os
import struct

import analysis as an
import meter
import rrf
import xp
from fmt import dec, dur, full, num
from i18n import _

# o que o jogo envia, pelo nome (os que aparecem nas capturas do ROLatam)
CZ_NAMES = {0x007D: "mapa carregado", 0x0090: "falar com NPC", 0x00A7: "usar item", 0x00AB: "tirar equipamento",
            0x00B8: "escolher no menu do NPC", 0x00B9: "avançar a fala do NPC", 0x0118: "parar de atacar",
            0x0146: "fechar a fala do NPC", 0x01A1: "menu do mascote", 0x01A9: "emoção do mascote",
            0x035F: "andar", 0x0360: "acertar o relógio", 0x0361: "virar", 0x0362: "pegar item", 0x0363: "largar item",
            0x0368: "pedir o nome de uma unidade", 0x0369: "pedir o nome pelo personagem", 0x0437: "atacar",
            0x0438: "usar skill num alvo", 0x0366: "usar skill no chão", 0x0AF4: "usar skill no chão",
            0x0447: "soltar a tela", 0x0998: "vestir equipamento", 0x09D0: "resposta ao antitrapaça",
            0x0B1C: "sinal de vida", 0x0B21: "atalho da barra", 0x0436: "entrar no servidor de mapa",
            0x00F3: "falar no chat", 0x0096: "mensagem privada", 0x0108: "falar no grupo", 0x017E: "falar no clã",
            0x00B2: "voltar ao ponto ou à tela de personagens", 0x00BF: "emoção", 0x00F7: "fechar o armazém",
            0x0364: "pôr no armazém", 0x0365: "tirar do armazém", 0x00C5: "comprar ou vender no NPC",
            0x00C8: "comprar do NPC", 0x00C9: "vender ao NPC", 0x018E: "criar item", 0x025B: "criar item (cozinha)",
            0x0112: "subir skill", 0x00BB: "subir atributo", 0x02D8: "configurar a janela de equipamento",
            0x0254: "sentar ou levantar", 0x0292: "ressurreição automática"}
ZC_NAMES = {rrf.P_EXP_GAIN: "XP ganha (exata)", rrf.P_EXP_TOTAL: "barra de XP (exata)",
            rrf.P_NAME_NPC: "nome e título de monstro ou NPC", rrf.P_PARTY_DEAD: "membro do grupo morto ou de volta",
            rrf.P_PARTY_INFO: "classe e nível de membro do grupo", rrf.P_SKILL_SCALE: "área de skill avisada no chão",
            rrf.P_SHOW_SCRIPT: "texto sobre a cabeça", 0x0B1D: "sinal de vida do servidor"}


def census(path):
    """Quantos registros de cada tipo de pacote o arquivo tem: {id: n} (só a 1ª palavra de cada registro é lida)."""
    out = collections.Counter()
    with open(path, "rb") as f:
        buf = f.read()
    h = rrf.Header(buf)
    if not h.stream_offset:
        return out
    k1 = int.from_bytes(h.keys.stream(1), "little")
    pos, n = h.stream_offset, len(buf)
    up = struct.unpack_from
    while pos + 10 <= n:
        ln = up("<H", buf, pos + 8)[0]
        end = pos + 10 + ln
        if end > n:
            break
        if ln >= 4:
            out[(up("<I", buf, pos + 10)[0] ^ k1) & 0xFFFF] += 1
        elif ln >= 2:
            out[up("<H", buf, pos + 10)[0]] += 1
        pos = end
    return out


def journal(path):
    """O diário da captura ao lado do .rrf (ou None): dict(start, end, cz {id: n}, notes [linhas], events [linhas])."""
    side = path[:-4] + meter.NET_LOG_EXT
    if not os.path.exists(side):
        return None
    out = dict(start=None, end=None, cz=collections.Counter(), notes=[], events=[], zc=collections.Counter())
    try:
        with open(side, encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                e = row.get("e")
                if e == "cz":
                    out["cz"][row.get("id")] += 1
                elif e == "zc":
                    out["zc"][row.get("id")] += 1
                elif e == "inicio":
                    out["start"] = row
                elif e == "fim":
                    out["end"] = row
                elif e == "nota":
                    out["notes"].append(row)
                else:
                    out["events"].append(row)
    except OSError:
        return None
    return out


def T(text):
    """Texto da parte técnica do relatório: só em português (é para quem desenvolve o programa)."""
    return text


def _pct(v):
    return dec("%.2f" % v) + "%"


def _table(rows, heads, aligns=None):
    """Tabela de texto com as colunas alinhadas."""
    rows = [[str(x) for x in r] for r in rows]
    widths = [max(len(h), *(len(r[i]) for r in rows)) if rows else len(h) for i, h in enumerate(heads)]
    aligns = aligns or ["<"] + [">"] * (len(heads) - 1)
    fmt = "  ".join("{:%s%d}" % (a, w) for a, w in zip(aligns, widths))
    lines = ["  " + fmt.format(*heads).rstrip(), "  " + "  ".join("-" * w for w in widths)]
    lines += ["  " + fmt.format(*r).rstrip() for r in rows]
    return lines


def text(c, cfg, version, path=None, names=False, reader=None):
    """O relatório da sessão `c` (meter.Combat) em texto. `path`: o .rrf (para o censo dos pacotes e o diário)."""
    hide, meter.HIDE_NAMES = meter.HIDE_NAMES, (not names) or meter.HIDE_NAMES
    try:
        return _text(c, cfg, version, path, names, reader)
    finally:
        meter.HIDE_NAMES = hide


def _text(c, cfg, version, path, names, reader):
    s = c.session
    L = []
    add = L.append
    net = bool(getattr(c, "net", False))
    add(_("RELATÓRIO DA SESSÃO") + " - Replay Master %s" % version)
    add(_("Origem: %s") % (_("captura de rede (teste)") if net else _("replay gravado pelo jogo")))
    if names and path:
        add(_("Arquivo: %s") % os.path.basename(path))
    add(_("Começou em %04d-%02d-%02d %02d:%02d:%02d · duração %s") % (tuple(s.recorded_at[:6]) + (dur(c.now),)))
    who = (s.player if names else "") or _("Você")
    lv = xp.level_at(c, c.now) if s.base_level else None
    add(_("Personagem: %s · %s · nível %s") % (who, meter.job_name(s.job) or _("classe ainda não vista"),
                                              lv if lv else _("ainda não visto")))
    spans = collections.OrderedDict()
    for a, b, m in c.map_spans():
        spans[m or "?"] = spans.get(m or "?", 0) + (b - a)
    add(_("Mapas: %s") % (", ".join("%s (%s)" % (m, dur(ms)) for m, ms in sorted(spans.items(), key=lambda kv: -kv[1])[:8])
                          or "?"))
    add("")

    # --- XP
    add("== " + _("XP"))
    est = xp.estimate(c, cfg)
    # a XP de cada abate, somada por monstro já: as linhas dos abates são as mesmas em toda conta, e a conta pela
    # lista (logo abaixo) regrava nelas o total dela
    by_mob = {}
    for r in est["rows"]:
        m = by_mob.setdefault(r["mob"], dict(name=r["name"], n=0, total=0.0, base=0.0, lv=r.get("lv")))
        m["n"] += 1
        m["total"] += r.get("total") or 0.0
        m["base"] += r["xp"] or 0.0
    if est.get("net"):
        add(_("XP de base ganha: %s (exata: o que o servidor avisou)") % full(est["xp"]))
        if est["pct"] is not None:
            add(_("  %s do nível · por hora: %s") % (_pct(est["pct"]),
                                                     full(est["per_hour"]) if est["per_hour"] else "-"))
        # de onde ela veio: o servidor não diz (o campo de origem do aviso vem sempre 0); o programa separa pela morte
        # vista ao lado de cada ganho, por quem bateu no monstro e pela entrega de missão ao lado
        o = est["origin"]
        add(_("  dos abates em que você bateu: %s · de abates do grupo à vista: %s · sem abate à vista (o grupo fora "
              "da tela): %s · de missões entregues: %s") % (full(o["own"]), full(o["party"]), full(o["far"]),
                                                         full(o["quest"])))
        if est["base"]:
            add(_("  fator real sobre a tabela de monstros: ×%s") % dec("%.3f" % est["factor"]))
        v = xp.net_vs_list(c, cfg)
        if v:
            add(_("  pela lista de bônus do programa os mesmos %d abates dariam %s: real ÷ lista = %s") % (
                v["n"], full(v["lista"]), dec("%.4f" % v["ratio"])))
            if not xp.net_trusted(c):
                add(_("  (a captura começou com o jogo já aberto: a lista não conhece o equipamento vestido nem os "
                      "efeitos de antes, então essa conferência só vale nas sessões que começam no login)"))
    else:
        add(_("XP de base estimada: %s (o replay não guarda a XP; fator ×%s)") % (full(est["xp"]),
                                                                              dec("%.2f" % est["factor"])))
    an_pts = xp.anchors(c)
    if an_pts:
        a0, a1 = an_pts[0], an_pts[-1]
        n0, n1 = xp.need(c, cfg, a0[1]), xp.need(c, cfg, a1[1])
        if n0 and n1:
            add(_("Barra de XP: nível %d %s  ->  nível %d %s") % (a0[1], _pct(100.0 * a0[2] / n0), a1[1],
                                                                  _pct(100.0 * a1[2] / n1)))
    for _t, exp, death, drop, parts in getattr(c, "server_rates", ())[-1:]:
        add(_("Taxas que o servidor mandou: EXP %s · drop %s · perda de XP ao morrer %s%s") % (
            _pct(exp), _pct(drop), _pct(death),
            (" (" + ", ".join("%s: EXP %+g, drop %+g" % (k, v[0], v[2]) for k, v in sorted(parts.items())) + ")")
            if parts else ""))
    rates = xp.net_rates(c)
    if rates is not None:
        add(_("  evento do servidor: %s de XP e %s de drop%s") % (
            "%+g%%" % rates["event"], "%+g%%" % rates["drop_event"],
            (" · " + _("é o que a lista de bônus está usando")) if xp.server_said(c, cfg) else ""))
    for t, new in getattr(c, "level_ups", ()):
        add(_("  subiu para o nível %d aos %s") % (new, dur(t)))
    for q in est["quests"]:
        add(_("  missão %s entregue aos %s: %s") % (q["quest"], dur(q["t"]), full(q["xp"]) if q["xp"] else "?"))
    if by_mob:
        add("")
        add(_("XP por monstro (abates em que você bateu):"))
        rows = []
        for mob, m in sorted(by_mob.items(), key=lambda kv: -kv[1]["total"])[:25]:
            rows.append([m["name"] or mob, mob, m["lv"] or (getattr(c, "mob_levels", None) or {}).get(mob) or "?",
                         m["n"], full(m["total"] / m["n"]),
                         full(m["base"] / m["n"]) if m["base"] else "?",
                         dec("%.3f" % (m["total"] / m["base"])) if m["base"] else "?", full(m["total"])])
        L.extend(_table(rows, [_("monstro"), "id", _("nível"), _("abates"), _("XP por abate"), _("na tabela"),
                               _("fator"), _("XP total")]))
    add("")

    # --- dano
    snap = c.snapshot(session=True) or {}       # sessão sem nenhum combate: não há retrato
    span = snap.get("duration_ms") or c.now
    sm = an.summary(c, None, span)
    add("== " + _("Dano"))
    add(_("Meu dano: %s (%s) · DPS no tempo de combate: %s · golpes: %d · críticos: %d · erros: %d") % (
        full(sm["dealt"]), num(sm["dealt"]), num(sm["dps"]), sm["hits"], sm["crits"], sm["misses"]))
    if sm["best"]:
        add(_("Maior golpe: %s de %s em %s aos %s") % (full(sm["best"]["dmg"]), sm["best"]["skill"],
                                                       sm["best"]["target"], dur(sm["best"]["t"])))
    add(_("Dano recebido: %s em %d golpes · mortes: %d") % (full(sm["taken"]), sm["taken_hits"], sm["deaths"]))
    skills = an.player_skills(c, None, c.me, span)
    if skills:
        add("")
        add(_("Por skill:"))
        L.extend(_table([[r["name"], full(r["total"]), _pct(100.0 * r["share"]), r["hits"], full(r["max_hit"] or 0)]
                         for r in skills[:15]], [_("skill"), _("dano"), "%", _("golpes"), _("maior")]))
    mobs = {}
    for r in an.monsters(c, None):                # cada monstro é uma linha: junta os de mesmo nome
        m = mobs.setdefault(r["name"], [0, 0, 0])
        m[0] += 1
        m[1] += r["total"]
        m[2] += r["hits"]
    if mobs:
        add("")
        add(_("Por alvo (dano de todos os jogadores à vista):"))
        L.extend(_table([[name, m[0], full(m[1]), m[2]]
                         for name, m in sorted(mobs.items(), key=lambda kv: -kv[1][1])[:20]],
                        [_("alvo"), _("quantos"), _("dano"), _("golpes")]))
    players = an.players(c, None, span)
    if len(players) > 1:
        add("")
        add(_("Jogadores à vista:"))
        L.extend(_table([[r["name"], full(r["total"]), _pct(100.0 * r["share"]), num(r["dps"]), r["kills"], r["deaths"]]
                         for r in players[:15]], [_("jogador"), _("dano"), "%", "DPS", _("abates"), _("mortes")]))
    add("")

    # --- abates e drops
    add("== " + _("Abates e itens"))
    kills = len(est["rows"])
    add(_("Abates em que você bateu: %d%s") % (kills, (" (%s %s)" % (dec("%.1f" % est["kills_per_min"]), _("por minuto")))
                                             if est["kills_per_min"] else ""))
    got = collections.Counter()
    for p in c.pickups:
        got[p["item"]] += p["count"]
    add(_("Itens que caíram à vista: %d · que entraram na sua bolsa: %d") % (len(c.drops), sum(got.values())))
    if got:
        L.extend(_table([[meter.item_name(i) or i, i, n] for i, n in got.most_common(25)],
                        [_("item"), "id", _("quantos")]))
    add("")

    # --- buffs
    try:
        buffs = an.buff_uptime(c, c.me, None)[0]
    except Exception:  # noqa: BLE001
        buffs = []
    if buffs:
        add("== " + _("Efeitos no personagem (tempo ligado no combate)"))
        L.extend(_table([[b["name"], b["kind"], _pct(100.0 * b["uptime"]), b["count"]] for b in buffs[:30]],
                        [_("efeito"), _("tipo"), _("ligado"), _("vezes")], ["<", "<", ">", ">"]))
        add("")

    # --- o que só a rede trouxe
    if net:
        add("== " + _("O que só a rede trouxe"))
        add(_("Ganhos de XP avisados: %d · mortes de membros do grupo (mesmo fora da tela): %d · monstros com título: "
              "%d · áreas de skill avisadas no chão: %d") % (
            sum(1 for g in c.xp_gains if g[2] == 1), sum(1 for _t, _a, dead in c.party_dead if dead),
            len(c.mob_titles), len(c.skill_scales)))
        add("")

    # --- a captura (para quem desenvolve)
    if path and os.path.exists(path):
        add("== " + T("Pacotes (para quem desenvolve o programa)"))
        try:
            cen = census(path)
        except (OSError, ValueError):
            cen = {}
        total = sum(cen.values())
        used = sum(n for pid, n in cen.items() if pid in rrf.WANTED)
        add(T("Registros: %d · tipos: %d · lidos pelo programa: %s dos registros") % (
            total, len(cen), _pct(100.0 * used / total) if total else "-"))
        if reader is not None and not getattr(reader, "has_frames", True):
            add(T("Sem contador de quadros (FPS): a rede não traz."))
        try:
            import netcap
            recorded = netcap.PacketTable().recorded
        except Exception:  # noqa: BLE001
            recorded = set()
        only = sorted(((pid, n) for pid, n in cen.items() if recorded and pid not in recorded), key=lambda kv: -kv[1])
        if only:
            add(T("Tipos que o gravador do jogo não escreve (só a rede):"))
            L.extend(_table([["%04x" % pid, n, ZC_NAMES.get(pid, "?"), T("sim") if pid in rrf.WANTED else T("não")]
                             for pid, n in only[:40]], ["id", T("quantos"), T("o que é"), T("o programa lê")],
                            ["<", ">", "<", "<"]))
        skip = sorted(((pid, n) for pid, n in cen.items() if pid not in rrf.WANTED and pid in recorded),
                      key=lambda kv: -kv[1])
        if skip:
            add(T("Tipos gravados que o programa ainda não lê (os 25 mais comuns): %s") % ", ".join(
                "%04x x%d" % kv for kv in skip[:25]))
        j = journal(path)
        if j is not None:
            st, en = j["start"] or {}, j["end"] or {}
            add("")
            add(T("Captura: fonte %s · começou no meio do jogo: %s · nome veio de: %s") % (
                st.get("fonte") or "?", T("sim") if st.get("inicio_no_meio") else T("não"), st.get("nome_de") or "-"))
            add(T("Tabela de tamanhos: %s") % (st.get("tabela") or "?"))
            if en:
                add(T("Pacotes do servidor gravados: %s · enviados pelo jogo: %s · fim: %s") % (
                    en.get("pacotes"), en.get("enviados"), en.get("motivo") or "?"))
            if j["zc"]:
                add(T("Pacotes do servidor deixados de fora do arquivo: %s") % ", ".join(
                    "%s x%d" % kv for kv in j["zc"].most_common(10)))
            for row in j["events"][:20]:
                add("  %s %s" % (dur(row.get("t", 0)), json.dumps({k: v for k, v in row.items() if k not in ("t",)},
                                                                   ensure_ascii=False)))
            if j["cz"]:
                add(T("O que o jogo enviou (por tipo):"))
                L.extend(_table([[k, n, CZ_NAMES.get(int(k, 16), "?")] for k, n in j["cz"].most_common(40)],
                                ["id", T("quantos"), T("o que é")], ["<", ">", "<"]))
            if j["notes"]:
                add(T("Avisos da captura: %d") % len(j["notes"]))
                kinds = collections.Counter((r.get("lado"), r.get("tipo"), r.get("id")) for r in j["notes"])
                for (side, kind, pid), n in kinds.most_common(30):
                    sample = next((r.get("d") for r in j["notes"] if r.get("id") == pid and r.get("tipo") == kind), "")
                    add("  %s %s %s x%d: %s" % (side, kind, pid, n, str(sample)[:120]))
            else:
                add(T("Avisos da captura: nenhum (todos os pacotes foram cortados pela tabela)."))
    return "\n".join(L) + "\n"
