"""Testes do decodificador e do agregador (sem janela, sem mexer no jogo).

uso: python tests\\logic_test.py
"""

import bisect
import collections
import json
import os
os.environ.setdefault("RODPS_LANG", "pt")      # os testes conferem os textos em português
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
import rrf  # noqa: E402
import meter  # noqa: E402
import fake_replay as fr  # noqa: E402
from fmt import num, full, dur  # noqa: E402

ME, OTHER, MOB, MOB2 = 1000, 2000, 50001, 50002
BETEL = 20994
failures = 0


def check(cond, msg):
    global failures
    print(("ok   " if cond else "FALHA") + " " + msg)
    if not cond:
        failures += 1


def combat_of(data, gap_ms=10000):
    h = rrf.Header(data)
    s = rrf.Session(h, data)
    c = meter.Combat(s, gap_ms)
    for e in rrf.initial_entities(h, data):
        c.add_entity(e)
        c.at_start.add(e.aid)
    r = rrf.StreamReader(h.keys, rrf.WANTED)
    c.feed(r.feed(data[h.stream_offset:]), r.last_time)
    c.finished = True             # replay terminado: nada "ao vivo"
    return c


# --- chave: valores tirados de um replay real (22/10/2026 23:16:53) -----------
k = rrf.Keys(2026, 10, 22, 23, 16, 53)
check(k.k2 & 0xFFFFFFFF == 0x06A202E0, "k2 derivado da hora")
check(((k.k1 + 1) * k.k2) & 0xFFFFFFFF == 0x4366B800, "primeira palavra da chave")
blob = bytes(range(37))
check(rrf.decrypt(rrf.decrypt(blob, k), k) == blob, "cifra XOR e simetrica (com bytes de sobra)")

# --- formatacao ---------------------------------------------------------------
check(num(92508200) == "92,5M" and num(7993472848) == "7,99B" and num(950) == "950", "num()")
check(full(212804388) == "212.804.388", "full()")
check(dur(61000) == "01:01" and dur(3725000) == "1:02:05", "dur()")

# --- cabecalho, sessao e dano basico -----------------------------------------
events = [
    (0, fr.spawn(OTHER, "pc", 4252, "Outro")),
    (0, fr.spawn(MOB, "mob", 1002, "Poring")),
    (1000, fr.skill_damage(ME, MOB, 1000)),
    (1500, fr.auto_attack(ME, MOB, 300, left=200)),                 # dual wield: 500
    (2000, fr.skill_damage(OTHER, MOB, 4000)),
    (2500, fr.skill_damage(MOB, ME, 999)),                          # monstro batendo: ignora
    (3000, fr.auto_attack(ME, MOB, 0, action=11)),                  # errou
    (3100, fr.auto_attack(ME, MOB, 0, action=2)),                   # sentou: nao e ataque
    (4000, fr.skill_damage(ME, MOB, 0, action=6)),                  # marcador de animacao
]
data, _ = fr.build(ME, events, player="Aria", map_name="tra_fild",
                   entities=[(4404, "mob", 21068, "Dummy - Dragão")])
c = combat_of(data)
check(c.session.player == "Aria" and c.session.aid == ME, "sessao: nome e AID")
check(c.name_of(4404) == "Dummy - Dragão", "entidade inicial (container 15)")
snap = c.snapshot()
check(snap["my_total"] == 1500, "meu dano = 1000 + 300 + 200 (mao esquerda) -> %d" % snap["my_total"])
check([p["name"] for p in snap["players"]] == ["Outro", "Aria"], "ranking do grupo")
check(snap["my_hits"] == 3, "acertos contam o erro, nao sentar nem marcador -> %d" % snap["my_hits"])
check(snap["skills"][0]["name"] == "Explosão Galática", "nome da skill em portugues")
check(snap["target"] == "Poring", "alvo principal")
check(snap["duration_ms"] == 2000, "duracao do encontro 1000..3000 ms -> %d" % snap["duration_ms"])

# --- invocacao e unidade no chao contam para o dono ----------------------------
events = [
    (0, fr.spawn(MOB, "mob", 1002, "Poring")),
    (0, fr.spawn(7001, "bionic", 20848, "Bionico", gid=ME)),
    (0, fr.ground_unit(7002, ME)),
    (0, fr.spawn(7003, "homun", 6001, "Vanilmirth", gid=OTHER)),     # dono aparece depois
    (0, fr.spawn(OTHER, "pc", 4252, "Outro")),
    (1000, fr.skill_damage(7001, MOB, 100)),
    (1100, fr.skill_damage(7002, MOB, 10)),
    (1200, fr.skill_damage(7003, MOB, 7)),
]
c = combat_of(fr.build(ME, events)[0])
snap = c.snapshot()
check(snap["my_total"] == 110, "dano da invocacao + unidade no chao = 110 -> %d" % snap["my_total"])
check(any(k["name"].startswith("Bionico:") for k in snap["skills"]), "skill da invocacao rotulada")
check(any(p["name"] == "Outro" and p["total"] == 7 for p in snap["players"]), "homunculo do outro jogador")

# --- encontros: pausa separa; fases do Betelgeuse nao -------------------------
events = [
    (0, fr.spawn(MOB, "mob", 1002, "Poring")),
    (1000, fr.skill_damage(ME, MOB, 100)),
    (2000, fr.vanish(MOB)),
    (30000, fr.spawn(MOB2, "mob", 1002, "Poring")),
    (31000, fr.skill_damage(ME, MOB2, 50)),                         # 29 s depois: outro encontro
    (50000, fr.spawn(60001, "mob", BETEL, "Betelgeuse", boss=True)),
    (51000, fr.skill_damage(ME, 60001, 1000)),
    (55000, fr.skill_damage(ME, 60001, 1000)),
    (55500, fr.vanish(60001, 0)),                                   # some sem morrer (troca de fase)
    (66000, fr.spawn(60002, "mob", BETEL, "Betelgeuse", boss=True)),
    (67000, fr.skill_damage(ME, 60002, 2000)),                      # 12 s depois: mesma luta
    (71000, fr.skill_damage(ME, 60002, 2000)),
    (71500, fr.vanish(60002, 1)),                                   # morreu
    (90000, fr.spawn(60003, "mob", BETEL, "Betelgeuse", boss=True)),
    (91000, fr.skill_damage(ME, 60003, 5)),                         # outro Betelgeuse: luta nova
]
betel_events = events
c = combat_of(fr.build(ME, events)[0])
encs = c.history + [c.current]
check(len(encs) == 4, "4 encontros (poring, poring, betel com 2 fases, betel novo) -> %d" % len(encs))
betel = c.snapshot(encs[2])
check(betel["my_total"] == 6000 and betel["target"] == "Betelgeuse ★ (2 fases)",
      "fases somadas: %s / %s" % (betel["my_total"], betel["target"]))
check(betel["duration_ms"] == 20000 - 12000, "troca de fase fora do tempo: %d ms" % betel["duration_ms"])
# aba Alvos: MVPs > monstros chefes > comuns, cada grupo pelo dano (o MVP com a aura vermelha toma 1% do dano e ficava
# no fim da lista; Laboratório Central, 2026-11-20)
rank_events = [(0, fr.spawn(70001, "mob", 1127, "Hode")), (0, fr.spawn(70002, "mob", 1791, "Galion", boss=1)),
               (0, fr.spawn(70003, "mob", 1785, "Atroce", boss=True)), (0, fr.spawn(70004, "mob", 1127, "Hode")),
               (1000, fr.skill_damage(ME, 70001, 1000)), (1200, fr.skill_damage(ME, 70002, 500)),
               (1400, fr.skill_damage(ME, 70003, 10)), (1600, fr.skill_damage(ME, 70004, 700))]
rank_snap = combat_of(fr.build(ME, rank_events)[0]).snapshot(session=True)
rank_order = [(g["rank"], g["total"]) for g in sorted(rank_snap["targets"], key=lambda g: (g["rank"], -g["total"]))]
check(rank_order == [(0, 10), (1, 500), (2, 1000), (2, 700)] and meter.rathena_boss(1791) is True
      and meter.rathena_boss(1127) is False and meter.rathena_boss(9999999) is None,
      "aba Alvos: MVP (10) > chefe (500) > comuns pelo dano (1000, 700) -> %s" % rank_order)
sess = c.snapshot(session=True)
check(sess["my_total"] == 6155, "sessao soma tudo -> %d" % sess["my_total"])
check(sess["duration_ms"] == 1000 + 1000 + 8000 + 1000, "sessao usa so tempo em combate -> %d" % sess["duration_ms"])
c.reset()
check(c.snapshot() is None and c.snapshot(session=True) is None, "zerar limpa tudo")
for gap in (15000,):
    # pausa configurada maior que a troca de fase (12 s): ela continua fora do tempo em combate
    cg = combat_of(fr.build(ME, betel_events)[0], gap)
    bg = next(e for e in cg.encounters() if 60001 in e.by_target)
    check(bg.duration_ms() == 8000, "pausa de %d s: troca de fase fora do tempo (%d ms)" % (gap // 1000, bg.duration_ms()))

# --- arquivo crescendo aos pedacos (como o jogo grava) -------------------------
tmp = tempfile.mkdtemp()
try:
    events = [(0, fr.spawn(MOB, "mob", 1002, "Poring"))] + \
             [(1000 + i * 250, fr.skill_damage(ME, MOB, 1000 + i)) for i in range(200)]
    data, stream_at = fr.build(ME, events)
    path = os.path.join(tmp, "teste.rrf")
    w = meter.Watcher(tmp, auto=False)
    seen = []
    with open(path, "wb") as fh:
        fh.write(data[:stream_at - 37])                             # cabecalho incompleto
        fh.flush()
        check(not w.poll(time.time()), "cabecalho pela metade: espera")
        pos = stream_at - 37
        step = 97                                                   # corta registros no meio
        while pos < len(data):
            fh.write(data[pos:pos + step])
            fh.flush()
            pos += step
            w.poll(time.time())
            if w.file and w.file.ready and w.file.combat.current:
                seen.append(w.file.combat.snapshot()["my_total"])
    total = sum(1000 + i for i in range(200))
    final = w.file.combat.snapshot()["my_total"]
    check(final == total, "leitura incremental = total (%d == %d)" % (final, total))
    check(len(set(seen)) > 10 and seen == sorted(seen), "o total cresce enquanto o arquivo cresce")
    check(w.recording(time.time()), "arquivo recente = gravando")
    check(not w.recording(time.time() + 60), "parado ha 60 s = encerrado")

    # inicio da gravacao: o cliente ainda nao preencheu a tabela do cabecalho
    path2 = os.path.join(tmp, "sem_tabela.rrf")
    blank = fr.without_table(data)
    w2 = meter.Watcher(tmp, auto=False)
    with open(path2, "wb") as fh:
        fh.write(blank[:stream_at + 5])                             # containers prontos, 1o registro pela metade
        fh.flush()
        w2.poll(time.time() + 1)
        check(not (w2.file and w2.file.ready), "sem tabela e sem 1o registro: espera")
        fh.write(blank[stream_at + 5:stream_at + 300])
        fh.flush()
        w2.poll(time.time() + 1)
        ok = w2.file is not None and w2.file.ready and w2.file.header.scanned
        check(ok, "sem tabela: acha containers e fluxo sozinho")
        fh.write(blank[stream_at + 300:])
        fh.flush()
        w2.poll(time.time() + 1)
    snap2 = w2.file.combat.snapshot()
    check(snap2["my_total"] == total and w2.file.session.player == "Tester",
          "sem tabela: mesmo jogador e total (%d)" % snap2["my_total"])

    # gravacao comecando a 0 h: chave fraca (metade de cada palavra sem cifra)
    for date in [(2026, 10, 23, 0, 24, 14), (2026, 10, 23, 0, 0, 7), (2026, 1, 1, 0, 0, 0)]:
        weak = fr.without_table(fr.rekey(data, date))
        hw = rrf.Header(weak)
        cw = combat_of(weak)
        check(hw.scanned and hw.stream_offset == stream_at and cw.snapshot()["my_total"] == total,
              "sem tabela e chave fraca (%02d:%02d:%02d)" % date[3:])
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# --- monstros novos (nome em código) e várias instalações do jogo ----------------
import base64  # noqa: E402
import clientdata  # noqa: E402

tmp = tempfile.mkdtemp()
try:
    os.environ["RODPS_CONFIG"] = os.path.join(tmp, "cfg", "config.json")      # o cache não vai para o seu PC
    game = os.path.join(tmp, "Jogo")
    os.makedirs(os.path.join(game, "Replay"))
    b64 = lambda t: base64.b64encode(t.encode("utf-8")).decode()
    csv = "VpIB,,%s,,,,,%s,,%s\noIY2DA,,%s,,,,,%s,,%s\n" % (
        b64("[Bio] Lava Golem"), b64("[Eco] Golem de Lava"), b64("[Eco] Gólem de Lava"),
        b64("A long sentence"), b64("Uma frase"), b64("Una frase"))
    fr.build_grf(os.path.join(game, "data.grf"), {"data\\i18n\\sc\\abc.csv": csv.encode("utf-8"),
                                                 "data\\sprite\\x.spr": b"nada"})
    check(meter.replay_dir_for(game) == os.path.join(game, "Replay"), "escolher a pasta do jogo usa a pasta Replay dela")
    clientdata.NAMES = clientdata.ClientNames()
    rpath = os.path.join(game, "Replay", "bio.rrf")
    with open(rpath, "wb") as fh:
        fh.write(fr.build(ME, [(0, fr.spawn(685, "mob", 21559, "\x1cVpIB\x1c")), (0, fr.spawn(686, "mob", 21999, "")),
                               (1000, fr.skill_damage(ME, 685, 5000)), (1500, fr.skill_damage(ME, 686, 3000))])[0])
    rf = meter.ReplayFile(rpath)
    rf.poll(max_bytes=1 << 30)
    rf.combat.name_of(685)
    clientdata.NAMES.wait(30)
    names = {t["name"] for t in rf.combat.snapshot(session=True)["targets"]}
    check(names == {"[Eco] Golem de Lava", "Monstro 21999"},
          "nome de monstro novo vem das tabelas do jogo; sem nome, mostra o id do monstro: %s" % names)
    check(os.path.isfile(clientdata.cache_path()) and "oIY2DA" not in (clientdata.NAMES.names or {}),
          "cache dos nomes gravado (só chaves curtas)")
    # chave de 6 letras (monstros mais novos, como a Juncea): procurada no jogo quando aparece, e guardada à parte
    jpath = os.path.join(game, "Replay", "juncea.rrf")
    with open(jpath, "wb") as fh:
        fh.write(fr.build(ME, [(0, fr.spawn(687, "mob", 21533, "\x1ccbb7DQ\x1c")),
                               (0, fr.spawn(688, "mob", 21998, "\x1coIY2DA\x1c")),
                               (0, fr.spawn(689, "mob", 21997, "\x1cZZ99zz\x1c")),
                               (1000, fr.skill_damage(ME, 687, 5000)), (1500, fr.vanish(687, 1)),
                               (1600, __import__("struct").pack("<HIIHBHHBBHBH", rrf.P_ITEM_FALL, 1, 607, 3, 1,
                                                                10, 10, 6, 6, 1, 1, 0))])[0])
    csv2 = csv + "cbb7DQ,,%s,,,,,%s,,%s\n" % (b64("Simulation Juncea"), b64("Juncea de Simulação"),
                                             b64("Junca de simulación"))
    fr.build_grf(os.path.join(game, "data.grf"), {"data\\i18n\\sc\\abc.csv": csv2.encode("utf-8"),
                                                 "data\\sprite\\x.spr": b"nada"})
    clientdata.NAMES = clientdata.ClientNames()
    rj = meter.ReplayFile(jpath)
    rj.poll(max_bytes=1 << 30)
    clientdata.NAMES.wait(30)                            # as tabelas curtas
    first = [rj.combat.name_of(a) for a in (687, 688, 689)]
    clientdata.NAMES.wait(30)                            # a busca das chaves longas
    after = [rj.combat.name_of(a) for a in (687, 688, 689)]
    check(first == ["Monstro 21533", "Monstro 21998", "Monstro 21997"]
          and after == ["Juncea de Simulação", "Uma frase", "Monstro 21997"],
          "chave de 6 letras: o nome vem do jogo depois da busca; chave que não existe mostra o id: %s -> %s"
          % (first, after))
    fell = [d for d in rj.combat.drops if d["fell"]]
    check(len(fell) == 1 and rj.combat.drop_mob(fell[0]) == "Juncea de Simulação",
          "o nome de quem deixou o item cair é visto na hora de mostrar: %s (guardado: %s)"
          % (fell and rj.combat.drop_mob(fell[0]), fell and fell[0]["mob"]))
    saved_extra = json.load(open(clientdata.extra_path(), encoding="utf-8"))["extra"]
    again = clientdata.ClientNames()
    again.use_folder(os.path.join(game, "Replay"))
    again.load()
    check(saved_extra.get("cbb7DQ", [None, None])[1] == "Juncea de Simulação" and "ZZ99zz" in saved_extra
          and again.lookup("cbb7DQ") == "Juncea de Simulação" and again._extra_thread is None,
          "chaves longas ficam guardadas: ao reabrir o programa o nome sai na hora, sem procurar de novo")
    # várias instalações: segue a gravação mais nova de qualquer pasta Replay
    other = os.path.join(tmp, "Outro", "Replay")
    os.makedirs(other)
    old, new = os.path.join(game, "Replay", "a.rrf"), os.path.join(other, "b.rrf")
    for path in (old, new):
        with open(path, "wb") as fh:
            fh.write(b"x")
    os.utime(old, (time.time() - 5, time.time() - 5))
    saved = meter.find_replay_dirs
    meter.find_replay_dirs = lambda: [os.path.join(game, "Replay"), other]
    try:
        w = meter.Watcher(None)
        check(w.folders == [os.path.join(game, "Replay"), other] and w.scan(time.time()) == new,
              "várias pastas Replay: segue a gravação mais nova")
    finally:
        meter.find_replay_dirs = saved
finally:
    os.environ.pop("RODPS_CONFIG", None)
    clientdata.NAMES = clientdata.ClientNames()
    shutil.rmtree(tmp, ignore_errors=True)

# inglês e espanhol sem o jogo instalado: nomes da cópia do pacote (data/names.json), descrições do
# rAthena e catálogo para skills de monstro, as classes que o cliente grafa diferente (JT_ARC_MAGE)
# e nomes sem o espaço que o cliente deixa sobrando
probe = ("import meter; print('|'.join([meter.job_name(4255), meter.job_name(4309), meter.skill_name(172), "
         "meter.skill_name(717), meter.skill_name(783), meter.status_name(1339), meter.skill_name(5001), "
         "meter.skill_name(444)]))")
for lang, expected in (("en", "Arch Mage|Sky Emperor|Guided Attack|Max Pain (attack)|Killing Aura|Killing Aura|Dark Claw|"
                              "Solar, Lunar and Stellar Union"),
                       ("es", "Archimago|Emperador Celestial|Ataque Guiado|Dolor Máxima (ataque)|Aura Asesina|"
                              "Aura Asesina|Garra Tenebrosa|Unión Solar, Lunar y Estelar")):
    out = subprocess.run([sys.executable, "-X", "utf8", "-c", probe], cwd=os.path.join(HERE, ".."),
                         env=dict(os.environ, RODPS_LANG=lang), capture_output=True, text=True,
                         encoding="utf-8").stdout.strip()
    check(out == expected, "nomes em %s sem o jogo: %s" % (lang, out))

# --- replays reais (opcional) ------------------------------------------------
# tests/local_replays.json (fica só no seu PC, fora do repositório):
#   {"scan": ["C:/.../a.rrf", ...], "totals": [["C:/.../b.rrf", "Personagem", 123456], ...]}
# "scan": replays reais lidos sem a tabela e com chave fraca; "totals": dano conferido no Ragna Recap.
try:
    with open(os.path.join(HERE, "local_replays.json"), encoding="utf-8") as _f:
        LOCAL = json.load(_f)
except (OSError, ValueError):
    LOCAL = {}
for path in LOCAL.get("scan", []):
    if not os.path.isfile(path):
        print("pula  %s (nao encontrado)" % path)
        continue
    real = open(path, "rb").read()
    ref = rrf.Header(real)
    for date in [None, (2026, 10, 23, 0, 0, 7)]:
        b = fr.without_table(real if date is None else fr.rekey(real, date))
        hb = rrf.Header(b)
        check(hb.scanned and sorted(hb.containers) == sorted(ref.containers),
              "%s sem tabela%s: containers iguais" % (os.path.basename(path), "" if date is None else " (00:00:07)"))

# --- analise (abas da janela completa) ----------------------------------------
import analysis as an  # noqa: E402

events = [
    (0, fr.spawn(OTHER, "pc", 4252, "Outro")),
    (0, fr.spawn(60001, "mob", BETEL, "Betelgeuse", boss=True)),
    (1000, fr.cast(60001, OTHER, 2217, 1000)),
    (1050, fr.cast(60001, OTHER, 2217, 1000)),                      # repetido em 50 ms: ignora
    (2000, fr.skill_damage(60001, OTHER, 5000, skill=2217, hits=1, action=5)),
    (2100, fr.skill_damage(60001, ME, 3000, skill=2217, hits=1, action=5)),
    (2500, fr.skill_use(60001, 60001, 685)),                        # invencibilidade (sem dano)
    (3000, fr.skill_damage(ME, 60001, 0, skill=5469, hits=2, action=8)),   # acerto de dano 0
    (3500, fr.skill_damage(ME, 60001, 1000, skill=5469, hits=2, action=8)),
    (4000, fr.skill_damage(ME, 60001, 4000, skill=5473)),
    (9000, fr.skill_damage(OTHER, 60001, 9000, skill=5470)),
    (9500, fr.vanish(60001, 1)),
]
c = combat_of(fr.build(ME, events)[0])
rng, dur_ms = an.scope_range(c, None)
pl = an.players(c, rng, dur_ms)
check([(p["name"], p["total"], p["hits"], p["kills"]) for p in pl] == [("Outro", 9000, 1, 1), ("Tester", 5000, 3, 0)],
      "jogadores: dano, acertos (com o de dano 0) e golpe fatal")
mob = an.monsters(c, rng)[0]
check(mob["killer"] == "Outro" and mob["ttk"] == 9500 - 3000 and mob["max_hp"] == 500000000,
      "monstro: abatido por, tempo até abate, HP pela dificuldade (morreu com pouco dano: Selado)")
sk = {s["skill"]: s for s in an.monster_skills(c, rng, mob["key"])}
check(sk[2217]["hits"] == 2 and sk[2217]["total"] == 8000 and sk[2217]["targets"] == 2 and sk[2217]["cast"] == 1000,
      "habilidades do monstro: acertos, alvos e conjuracao (sem repetida)")
check(sk[685]["nodmg"] == 1 and sk[685]["hits"] == 0, "habilidade do monstro sem dano")
mine = {s["skill"]: s for s in an.player_skills(c, rng, ME, dur_ms)}
check(mine[5469]["hits"] == 2 and mine[5469]["total"] == 1000 and mine[5469]["avg_multi"] == 2,
      "skills do jogador: acertos e hits medios")
ws = an.window_stats(c, ME, 0, 10000)
check(ws["events"] == 3 and ws["span_ms"] == 1000 and ws["dps"] == 5000 and ws["top_skill"] == "Explosão Galática"
      and ws["longest_gap"] == 500, "janela de DPS: eventos, janela de combate, DPS, maior intervalo")
ts, series = an.timeline(c, rng, 1000)
check(len(ts) == 7 and sum(series[0][2]) == 9000 and series[0][1] == "Outro", "linha do tempo por jogador")

# --- buffs, debuffs, avisos e morte -------------------------------------------
BLESS, DARKCLAW = 10, 730
events = [
    (0, fr.spawn(MOB, "mob", 1002, "Poring")),
    (500, fr.status(ME, BLESS, True, 60000, 60000)),
    (1000, fr.skill_damage(ME, MOB, 100)),
    (2000, fr.status(MOB, DARKCLAW, True, 4000, 4000)),
    (5000, fr.status(ME, BLESS, False)),                            # Bênção acabou no meio da luta
    (6000, fr.status(MOB, DARKCLAW, False)),
    (9000, fr.skill_damage(ME, MOB, 100)),
    (9500, fr.hp(30000)),
    (10000, fr.skill_damage(MOB, ME, 50000, skill=0, action=0)),
    (10100, fr.vanish(ME, 1)),
]
c = combat_of(fr.build(ME, events)[0])
rows, total = an.buff_uptime(c, ME, None)
bless = next(r for r in rows if r["efst"] == BLESS)
check(total == 8000 and abs(bless["uptime"] - 0.5) < 1e-9 and bless["kind"] == "Grupo/suporte",
      "uptime de buff: Bênção 50%% de 8 s (%s)" % bless["uptime"])
drows, span = an.mob_debuffs(c, None, MOB)
claw = next(r for r in drows if r["efst"] == DARKCLAW)
check(span == 8000 and abs(claw["uptime"] - 0.5) < 1e-9 and claw["important"], "debuff no monstro: Garra Sombria 50%")
texts = [a[3] for a in c.alerts]
check("Bênção acabou" in texts, "aviso de buff que acabou na luta: %s" % texts)
dr = an.deaths(c)
check(len(dr) == 1 and dr[0]["hit"] == 50000 and dr[0]["hp_before"] == 30000 and dr[0]["overkill"] == 20000,
      "recap de morte: golpe 50.000 com 30.000 de HP = overkill 20.000")
check(any(t.startswith("Você morreu") and "overkill 20,0K" in t for t in texts), "aviso de morte com overkill")

# --- resumo da morte no widget: 5 s antes, cortados na última cura até 95% da vida ---------------------
COMET, TETRA = 2213, 2217


def death_events(heal, to=98000):
    ev = [(0, fr.spawn(MOB, "mob", 1002, "Poring")),
          (100, fr.hp(100000, rrf.SP_MAXHP)), (110, fr.hp(100000)),
          (500, fr.skill_damage(MOB, ME, 5000, skill=COMET, hits=1)),     # mais de 5 s antes da morte
          (550, fr.hp(95000)),
          (2000, fr.skill_damage(MOB, ME, 60000, skill=COMET, hits=1)),
          (2050, fr.hp(35000))]
    if heal:
        ev.append((3000, fr.hp(to)))                                      # curou até 98% (ou só 90%)
    ev += [(6000, fr.skill_damage(MOB, ME, 120000, skill=TETRA, hits=1)), (6100, fr.vanish(ME, 1))]
    return ev


for heal in (True, False):
    cd = combat_of(fr.build(ME, death_events(heal))[0])
    dt = next(t for t, a in cd.death_log if a == ME)
    card = an.death_card(cd, ME, dt)
    skills = sorted(g["skill"] for g in card["sources"])
    if heal:
        check(skills == ["Tetra Vortex"] and card["healed"] and card["window"] == dt - 3000 and cd.death_alerts,
              "resumo da morte: curou até 98%% depois do Cometa, só o Tetra Vortex conta (%s, %d ms)" % (
                  skills, card["window"]))
    else:
        check(skills == ["Cometa", "Tetra Vortex"] and not card["healed"] and card["window"] == 5000
              and card["sources"][0]["skill"] == "Tetra Vortex" and card["sources"][1]["dmg"] == 60000,
              "resumo da morte: sem cura, os 5 s antes (o Cometa de 5,6 s antes fica de fora): %s" % skills)
cd = combat_of(fr.build(ME, death_events(True, to=90000))[0])
dt = next(t for t, a in cd.death_log if a == ME)
card = an.death_card(cd, ME, dt)
check(sorted(g["skill"] for g in card["sources"]) == ["Cometa", "Tetra Vortex"] and not card["healed"],
      "resumo da morte: curou só até 90% (menos de 95%), o Cometa continua contando")
again = death_events(False) + [(7000, fr.resurrect(ME)), (7100, fr.hp(50000)),
                               (8000, fr.skill_damage(MOB, ME, 90000, skill=TETRA, hits=1)), (8100, fr.vanish(ME, 1))]
cd = combat_of(fr.build(ME, again)[0])
nths = [an.death_card(cd, ME, t)["nth"] for t, a in cd.death_log if a == ME]
check(nths == [1, 2], "resumo da morte: a 2ª morte no mesmo encontro é contada (muda o título): %s" % nths)

# --- União Solar, Lunar e Estelar (Mestre Taekwon) -----------------------------
MAXHP = 100000
events = [(0, fr.spawn(MOB, "mob", 21068, "Dummy - Dragão")), (100, fr.hp(MAXHP, rrf.SP_MAXHP)), (100, fr.hp(MAXHP))]
hpv = MAXHP
for i in range(42):                                                 # cada ataque custa 2% do HP máx.
    t = 1000 + i * 300
    events.append((t, fr.skill_damage(ME, MOB, 1000)))
    hpv -= MAXHP * 2 // 100
    events.append((t + 50, fr.hp(hpv)))
    if hpv <= MAXHP * 20 // 100:
        events.append((t + 100, fr.vanish(ME, 1)))                 # atacou com 20% ou menos: morreu
        break
data = fr.build(ME, events, option=rrf.OPTION_FLYING)[0]
c = combat_of(data)
texts = [a[3] for a in c.alerts]
check(any(x.startswith("HP 28% com a União") for x in texts), "aviso de HP baixo com a União (28%%): %s" % texts[:2])
check(any("pode matar" in x for x in texts), "segundo aviso (22% ou menos)")
d = an.deaths(c)[0]
check(d["fusion"] and d["hp_pct"] == 0.2 and d["no_hit"], "morte atribuída à União (atacou com 20%% de HP): %s" % d["hp_pct"])
check(any(x.startswith("Você morreu: União Solar (atacou com 20% de HP)") for x in texts), "aviso de morte pela União")
c2 = combat_of(fr.build(ME, events)[0])                             # sem a União: não atribui
check(not an.deaths(c2)[0]["fusion"] and not any(a[2] == "fusion" for a in c2.alerts),
      "sem a opção 'voando' nada é atribuído à União")

# --- invocações de jogadores, filtro de MVP e armadilhas do mapa --------------
SPHERE, SOUL, DUMMY = 70001, 70002, 4404
events = [
    (0, fr.spawn(OTHER, "pc", 4259, "Coral")),
    (0, fr.spawn(SPHERE, "mob", 1142, "Coral", gid=OTHER)),           # Esfera Marinha do Coral
    (0, fr.spawn(MOB, "mob", 1002, "Poring")),
    (0, fr.spawn(SOUL, "mob", 20995, "Alma Morta", boss=1)),
    (0, fr.spawn(60001, "mob", BETEL, "Betelgeuse", boss=2)),
    (0, fr.spawn(DUMMY, "mob", 21068, "Dummy - Dragão", boss=1)),
    (1000, fr.skill_damage(ME, SPHERE, 100000)),                     # bater na esfera não é dano em monstro
    (1100, fr.skill_damage(SPHERE, 60001, 777)),                     # a explosão conta para o dono
    (1200, fr.skill_damage(ME, MOB, 10)),
    (1300, fr.skill_damage(ME, SOUL, 20)),
    (1400, fr.skill_damage(ME, 60001, 3000)),
    (1500, fr.skill_damage(ME, DUMMY, 400)),
]
data = fr.build(ME, events)[0]
c = combat_of(data)
pl = {p["name"]: p["total"] for p in an.players(c, None, 1000)}
check(pl == {"Tester": 3430, "Coral": 777}, "invocação de jogador não é alvo; explosão conta para o dono: %s" % pl)
h = rrf.Header(data)
cm = meter.Combat(rrf.Session(h, data), 10000, "mvp")
r = rrf.StreamReader(h.keys, rrf.WANTED)
cm.feed(r.feed(data[h.stream_offset:]), r.last_time)
pl = {p["name"]: p["total"] for p in an.players(cm, None, 1000)}
check(pl == {"Tester": 3400, "Coral": 777}, "só MVPs e bonecos: ignora monstro normal e minion: %s" % pl)
# aviso de "dano em monstros comuns não é contado": só sem luta contada em andamento
check(c.off_notice() is None and cm.off_last == 1300 and cm.off_notice() is None,
      "aviso do filtro: nada com 'todos os monstros', nem com uma luta contada em andamento")


def only_mvp(events, now=None):
    data = fr.build(ME, events)[0]
    h = rrf.Header(data)
    x = meter.Combat(rrf.Session(h, data), 10000, "mvp")
    r = rrf.StreamReader(h.keys, rrf.WANTED)
    x.feed(r.feed(data[h.stream_offset:]), r.last_time if now is None else now)
    return x


poring = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (1200, fr.skill_damage(ME, MOB, 10))]
x = only_mvp(poring)
check(x.off_notice() == "nothing" and not x.encounters(), "aviso do filtro: só bateu em monstro comum = nada contado")
x = only_mvp([(0, fr.spawn(MOB, "mob", 1002, "Poring")), (1200, fr.skill_damage(OTHER, MOB, 10))])
check(x.off_notice() is None, "aviso do filtro: outro jogador batendo em monstro comum não avisa quem grava")
boss_then_poring = [(0, fr.spawn(60001, "mob", BETEL, "Betelgeuse", boss=2)), (0, fr.spawn(MOB, "mob", 1002, "Poring")),
                    (1000, fr.skill_damage(ME, 60001, 3000)), (30000, fr.skill_damage(ME, MOB, 10))]
x = only_mvp(boss_then_poring, now=31000)
check(x.off_notice() == "now", "aviso do filtro: a luta contada acabou e ele bate em monstro comum = avisa")
x = only_mvp(boss_then_poring, now=45000)
check(x.off_notice() is None, "aviso do filtro: parou de bater em monstro comum há mais de 10 s = some")
x = only_mvp(boss_then_poring, now=31000)
x.finished = True
check(x.off_notice() is None, "aviso do filtro: replay encerrado com luta contada não avisa")

MAXHP = 100000
events = [(0, fr.spawn(60001, "mob", BETEL, "Betelgeuse", boss=2)), (100, fr.hp(MAXHP, rrf.SP_MAXHP)), (100, fr.hp(MAXHP)),
          (500, fr.skill_damage(ME, 60001, 1000)),
          (2000, fr.effect(ME, rrf.EF_TRAP)), (2000, fr.hp(40000)),      # armadilha: 60% do HP máx.
          (2500, fr.skill_damage(ME, 60001, 1000)),
          (4000, fr.effect(ME, rrf.EF_TRAP)), (4000, fr.hp(0)), (4000, fr.vanish(ME, 1))]
c = combat_of(fr.build(ME, events)[0])
d = an.deaths(c)[0]
check(d["trap"] and abs(d["trap_pct"] - 0.6) < 1e-9 and d["hit"] == 60000 and d["hp_before"] == 40000
      and d["overkill"] == 20000, "armadilha do mapa: 60%% do HP máx. com 40.000 de HP = overkill 20.000 (%s)"
      % {k: d[k] for k in ("trap", "trap_pct", "hit", "hp_before", "overkill")})
taken = {r["source"]: r["total"] for r in an.damage_taken(c, None, ME)}
check(taken.get("Armadilha do mapa") == 120000, "armadilhas no dano recebido (a letal pela estimativa): %s" % taken)
check(any(a[3].startswith("Você morreu: armadilha do mapa (~60% do HP máx.) · overkill 20,0K") for a in c.alerts),
      "aviso de morte pela armadilha")

# --- testes de build (histórico local) -----------------------------------------
import testes  # noqa: E402

tmp = tempfile.mkdtemp()
try:
    store = testes.Store(os.path.join(tmp, "testes.json"))
    dummy = [(0, fr.spawn(4404, "mob", 21068, "Dummy - Dragão"))]
    run1 = dummy + [(1000 + i * 500, fr.skill_damage(ME, 4404, 1000)) for i in range(20)]
    run2 = dummy + [(1000 + i * 500, fr.skill_damage(ME, 4404, 1500)) for i in range(20)]
    for i, ev in enumerate((run1, run2)):
        path = os.path.join(tmp, "teste%d.rrf" % i)
        with open(path, "wb") as f:
            f.write(fr.build(ME, ev, date=(2026, 10, 23, 1, i, 0))[0])
        rf = meter.ReplayFile(path, 15000)
        rf.poll()
        rf.combat.finished = True
        check(testes.auto_save(store, rf, set()) == 1, "teste %d no boneco salvo sozinho" % (i + 1))
        check(testes.auto_save(store, rf, set()) == 0, "teste %d não é salvo duas vezes" % (i + 1))
    store2 = testes.Store(store.path)
    check(len(store2.records) == 2, "histórico gravado no arquivo")
    cmp = testes.compare(store2.records[0], store2.records[1])
    dps = cmp["summary"][0]
    check(abs(dps["diff"] - 0.5) < 1e-9, "comparação: +50%% de DPS (%s)" % dps["diff"])

    # a luta contra o boneco ainda em andamento quando o widget passa para outra gravação: antes se perdia
    def put(path, data):
        with open(path, "wb") as f:
            f.write(data)

    fight = dummy + [(1000 + i * 500, fr.skill_damage(ME, 4404, 2000)) for i in range(20)]
    day = (2026, 10, 23, 1, 5, 0)
    whole, part = fr.build(ME, fight, date=day)[0], fr.build(ME, fight[:15], date=day)[0]
    path = os.path.join(tmp, "seguida.rrf")
    put(path, part)
    rf = meter.ReplayFile(path, 15000)
    rf.poll()
    seen = set()
    check(testes.auto_save(store, rf, seen) == 0, "luta contra o boneco em andamento: ainda não é salva")
    check(testes.waiting(store, rf, seen) is not None, "e aparece como esperando para ser salva")
    left = testes.Left()
    left.add(rf, 100.0)
    put(path, whole)                                     # o jogo seguiu gravando depois de o widget sair dela
    check(left.step(store, seen, 105.0) == 0 and len(left.items) == 1, "gravação deixada para trás ainda crescendo: espera")
    check(left.step(store, seen, 105.0 + testes.QUIET_S + 1) == 1 and not left.items,
          "gravação deixada para trás parou de crescer: o teste é salvo")
    check(store.records[0]["damage"] == 20 * 2000, "e com a luta inteira (%s)" % store.records[0]["damage"])
    check(testes.waiting(store, rf, seen) is None, "depois de salva, não espera mais")
    # ao fechar o programa: salva a que já parou, larga a que ainda cresce (não guarda luta pela metade)
    day = (2026, 10, 23, 1, 6, 0)
    whole, part = fr.build(ME, fight, date=day)[0], fr.build(ME, fight[:15], date=day)[0]
    path = os.path.join(tmp, "fechando.rrf")
    put(path, part)
    rf = meter.ReplayFile(path, 15000)
    rf.poll()
    left.add(rf, 200.0)
    put(path, whole)
    n_before = len(store.records)
    check(left.step(store, seen, 200.5, closing=True) == 0 and not left.items and len(store.records) == n_before,
          "fechando com a gravação crescendo: não salva pela metade")
    rf = meter.ReplayFile(path, 15000)
    rf.poll()
    left.add(rf, 200.0)
    check(left.step(store, seen, 202.0, closing=True) == 1 and store.records[0]["damage"] == 20 * 2000,
          "fechando com a gravação já parada: o teste é salvo")
    # outro replay gravado por cima, com o mesmo nome: é outra gravação, lida do começo
    sub = os.path.join(tmp, "Replay")
    os.makedirs(sub)
    path = os.path.join(sub, "mesmo nome.rrf")
    put(path, fr.build(ME, fight, date=(2026, 10, 23, 1, 7, 0))[0])
    w3 = meter.Watcher(sub, 15000, auto=False)
    w3.poll(time.time())
    old = w3.file
    check(old is not None and old.ready and old.combat.snapshot()["my_total"] == 20 * 2000, "replay aberto e lido")
    again = dummy + [(1000 + i * 500, fr.skill_damage(ME, 4404, 7)) for i in range(40)]
    put(path, fr.build(ME, again, date=(2026, 10, 23, 1, 8, 0))[0])
    w3.poll(time.time())
    check(old.gone and w3.file is not old, "outro replay gravado por cima, com o mesmo nome: o medidor percebe")
    check(w3.file.ready and w3.file.combat.snapshot()["my_total"] == 40 * 7,
          "e lê o novo do começo (%s)" % (w3.file.ready and w3.file.combat.snapshot()["my_total"]))
    left.add(old, 300.0)
    check(left.step(store, seen, 300.1) == 1 and store.records[0]["replay"] == "mesmo nome.rrf",
          "a luta do replay que foi sobrescrito não se perde")
    put(path, fr.build(ME, fight[:8], date=(2026, 10, 23, 1, 9, 0))[0])     # e agora um menor por cima
    w3.poll(time.time())
    check(w3.file.ready and w3.file.combat.snapshot()["my_total"] == 7 * 2000, "replay menor gravado por cima: também")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# --- Dedo Duro ----------------------------------------------------------------
import dedoduro as dd  # noqa: E402

EXE, CARD, MAG, FORA, BOSS = 2001, 2002, 2003, 3001, 60001
ev = [(0, fr.spawn(EXE, "pc", 4254, "Exec")), (0, fr.spawn(CARD, "pc", 4256, "Card")),
      (0, fr.spawn(MAG, "pc", 4255, "Mago")), (0, fr.spawn(FORA, "pc", 4302, "Fora")),
      (0, fr.spawn(BOSS, "mob", BETEL, "Betelgeuse", boss=2))]
ev += [(100, fr.party_hp(a, 50000, 50000)) for a in (EXE, CARD, MAG)]       # só quem está no grupo
ev += [(500, fr.status(ME, 10, True)), (500, fr.status(EXE, 10, True)), (20000, fr.status(EXE, 10, False)),
       (500, fr.status(ME, 12, True)), (500, fr.status(EXE, 12, True)),   # Agilidade: some na morte do Exec
       (0, fr.status(ME, 90, True)),                                       # arma de fogo (Chamas)
       (9000, fr.status(EXE, 91, True)),                                   # arma de água
       (1000, fr.status(EXE, 341, True, val1=5)),                          # Aplicar Toxina
       (9000, fr.status(MAG, 1152, True, val1=4)),                         # Clímax nv 4
       (2000, fr.skill_use(EXE, BOSS, 5001)), (2000, fr.status(BOSS, 730, True)),
       (22000, fr.status(BOSS, 730, False)),                               # Garra: 20 s, recarga 60 s
       (10000, fr.status(BOSS, 1183, True, val1=100)), (40000, fr.status(BOSS, 1183, False)),
       (30000, fr.status(BOSS, 713, True)), (40000, fr.status(BOSS, 713, False)),   # Dor Máxima
       (30000, fr.status(CARD, 15, False)), (30001, fr.status(CARD, 15, False))]    # Impositio de antes da gravação
ev += [(32000 + i * 1000, fr.skill_damage(BOSS, ME, 500, skill=717, hits=1)) for i in range(2)]   # dano refletido
ev += [(1000 + i * 500, fr.auto_attack(ME, BOSS, 3000000)) for i in range(121)]
ev += [(1000 + i * 1000, fr.auto_attack(EXE, BOSS, 3000000)) for i in range(61) if not 45 <= i <= 47]
ev += [(1000 + i * 1000, fr.auto_attack(FORA, BOSS, 3000000)) for i in range(50)]
ev += [(45000, fr.vanish(EXE)), (48500, fr.resurrect(EXE)), (50500, fr.vanish(FORA)), (54500, fr.resurrect(FORA)),
       (52000, fr.vanish(CARD)), (60000, fr.resurrect(CARD))]                # 8 s morto: provável wipe
c = combat_of(fr.build(ME, sorted(ev, key=lambda e: e[0]), player="Eu")[0], gap_ms=15000)
check(c.party == {EXE, CARD, MAG} and (48500, EXE) in c.res_log and len(c.res_log) == 3, "grupo pelo HP do grupo; ressurreição")
check([s for s in c.statuses(CARD) if s[1] == 15] == [(CARD, 15, 0, 30000)],
      "buff de antes da gravação aparece quando acaba (e o aviso repetido não duplica)")
fights = dd.boss_fights(c)
check(fights and fights[0]["key"] == BOSS and fights[0]["mvp"], "Dedo Duro: chefe MVP primeiro")
r = dd.analyze(c, BOSS)
al = {a["what"]: a for a in r["alerts"]}
o_al = {a["what"]: a for a in r["o_alerts"]}
check(sorted(p["name"] for p in r["party"]) == ["Card", "Eu", "Exec", "Mago"] and
      [p["name"] for p in r["others"]] == ["Fora"], "grupo e fora do grupo separados")
check(all("Fora" not in a["who"] + a["detail"] for a in r["alerts"]) and "Demorou para ressuscitar" in o_al,
      "quem está fora do grupo só aparece na lista de fora: %s" % list(o_al))
check(5000 < r["climax"] < 8000 and r["hp"] == 800000000 and r["hp_table"],
      "clímax depois de 10%% do HP (Nível 1, deduzido do dano): %d ms" % r["climax"])
check("Faltou Bênção" in al and "Exec" in al["Faltou Bênção"]["who"] and "Card" in al["Faltou Bênção"]["detail"],
      "faltou Bênção no Exec (o Cardeal está no grupo)")
check("Demorou para ressuscitar" in al and "3,5 s" in al["Demorou para ressuscitar"]["detail"],
      "mais de 2 s morto até ressuscitar")
check(al.get("Faltou Bênção", {}).get("sev") == 2 and al.get("Sem Aumentar Agilidade depois de morrer", {}).get("sev") == 1,
      "Bênção faltando antes da 1ª morte é grave; Agilidade não renovada depois de morrer é atenção")
rules = {min(r_.ids): r_ for r_ in dd.GROUP_BUFFS}
check(rules[1359].miss_sev() == 1 and rules[1359].absent_sev() == 1 and rules[1227].absent_sev() == 0
      and rules[24].miss_sev() == 2, "alvo único nunca é grave; Manejo Perfeito sim")
check(all(a["phase"] != "Luta" for a in r["alerts"]) and any(a["phase"] == "Luta inteira" for a in r["alerts"]),
      "alertas da luta toda dizem 'Luta inteira' (ou 'Todas as fases'), não 'Luta'")
card_death = next(d for d in r["deaths"] if d["name"] == "Card")
check("Card" not in al["Demorou para ressuscitar"]["who"] and "wipe" in card_death["back"] and not card_death["late"],
      "mais de 7 s morto = provável wipe, fora do relatório")
gap = r["claw"][0] if r["claw"] else {}
check(gap.get("start") == 22000 and gap.get("pain") and "Exec estava em recarga (40 s)" in gap.get("who", ""),
      "Garra Sombria: buraco com Dor Máxima e a recarga do Executor: %s" % gap.get("who"))
check(any(w.startswith("Garra Sombria") and a["sev"] == 2 for w, a in al.items())
      and "Dor Máxima refletiu sem Garra Sombria" in al,
      "Garra Sombria grave contra Dor Máxima")
check("Sem fogo no Florescer" in al and "Água" in al["Sem fogo no Florescer"]["detail"],
      "arma de água durante o Florescer")
mine = next(e for e in r["element"] if e["name"] == "Eu")
check(mine["fire"] == 1.0, "arma de fogo no Florescer: 100%")
check("Potencializar Veneno nunca apareceu no chefe" in al, "veneno na arma sem Potencializar Veneno no chefe")
pol = next((a for w, a in al.items() if w.startswith("Pólen")), {})
check("Mago estava com Clímax" in pol.get("detail", ""), "Pólen curto com o Clímax ativo: %s" % pol.get("detail"))
txt = dd.report_text(c, r)
head, _sep, tail = txt.partition("Fora do grupo:")
check("· Fora —" in tail and "· Fora —" not in head, "relatório separa quem está fora")

# --- Dedo Duro: bater antes da Garra Sombria e Elo Celestial -------------------------
SKY, SKY2, SKY3, EXE2, BOSS2 = 2101, 2102, 2103, 2104, 60002
ev = [(0, fr.spawn(SKY, "pc", 4302, "Ceu")), (0, fr.spawn(SKY2, "pc", 4302, "Nuvem")),
      (0, fr.spawn(SKY3, "pc", 4302, "Estrela")), (0, fr.spawn(EXE2, "pc", 4254, "Garra")),
      (0, fr.spawn(BOSS2, "mob", BETEL, "Betelgeuse", boss=2))]
ev += [(100, fr.party_hp(a, 50000, 50000)) for a in (SKY, SKY2, SKY3, EXE2)]
ev += [(500, fr.skill_use(SKY, SKY, dd.ELO_SKILL)),                       # Elo Celestial: some ao morrer
       (5000, fr.status(SKY3, dd.ELO, False)),                            # o Elo de antes da gravação acabou
       (1000, fr.status(BOSS2, dd.MAX_PAIN, True)), (3000, fr.status(BOSS2, dd.MAX_PAIN, False)),
       (3000, fr.skill_use(EXE2, BOSS2, 5001)), (3000, fr.status(BOSS2, dd.DARK_CLAW, True)),
       (60000, fr.status(BOSS2, dd.DARK_CLAW, False)),
       (1500, fr.skill_damage(SKY, BOSS2, 6000000)), (2500, fr.skill_damage(SKY, BOSS2, 6000000)),
       (2000, fr.skill_damage(SKY2, BOSS2, 1000000)), (10000, fr.skill_damage(SKY2, BOSS2, 15000000)),
       (30000, fr.vanish(SKY)), (40000, fr.resurrect(SKY))]
ev += [(3500 + i * 500, fr.skill_damage(a, BOSS2, 2000000)) for i in range(100) for a in (SKY, SKY2, SKY3)
       if not (a == SKY and 30000 <= 3500 + i * 500 < 40000)]
c2 = combat_of(fr.build(ME, sorted(ev, key=lambda e: e[0]), player="Eu")[0], gap_ms=15000)
r2 = dd.analyze(c2, BOSS2)
al2 = {a["what"]: a for a in r2["alerts"]}
early = al2.get("Atacou antes da Garra Sombria", {})
check(early.get("sev") == 2 and "Ceu 12,0M" in early.get("who", "") and "Nuvem" not in early.get("who", "")
      and "Dor Máxima no chefe desde 00:01,0" in early.get("detail", ""),
      "bateu forte antes da Garra Sombria (contra Dor Máxima): grave: %s · %s" % (early.get("who"), early.get("detail")))
elo = meter.skill_name(dd.ELO_SKILL)
forgot = al2.get("Faltou %s" % elo, {})
check(forgot.get("sev") == 2 and forgot.get("who", "").startswith("Estrela"),
      "%s acabou e não foi renovado: grave (%s)" % (elo, forgot.get("who")))
elo_rows = {b["name"]: b for b in r2["buffs"] if b["buff"] == elo}
check(not any("Ceu" in a["who"] for a in r2["alerts"] + r2["o_alerts"] if elo in a["what"])
      and elo_rows.get("Ceu", {}).get("p1") == "100%" and "1ª morte" in elo_rows.get("Ceu", {}).get("note", ""),
      "%s depois de morrer não é cobrado (sem AP): só conta até a 1ª morte" % elo)
check(not any("Nuvem" in a["who"] for a in r2["alerts"] if elo in a["what"]),
      "sem nenhum sinal do %s: desconhecido, não acusa" % elo)
check(len(elo_rows) == 3, "%s na tabela de buffs da classe" % elo)

# --- Dedo Duro: Animista (Chuva de Mariscos, Balaio de Gato -> Despertar, Bênção da Natureza, Aliança Animal) ---
ANI, SKE2, MAG3, BOSS3 = 2201, 2202, 2203, 60003
ani_ev = [(0, fr.spawn(ANI, "pc", 4308, "Bicho")), (0, fr.spawn(SKE2, "pc", 4302, "Ceu2")),
      (0, fr.spawn(MAG3, "pc", 4255, "Mago2")), (0, fr.spawn(BOSS3, "mob", BETEL, "Betelgeuse", boss=2))]
ani_ev += [(100, fr.party_hp(a, 50000, 50000)) for a in (ANI, SKE2, MAG3)]
ani_ev += [(500, fr.skill_use(ANI, ANI, 5040)), (900, fr.skill_use(ANI, ANI, 5447)), (1000, fr.skill_use(ANI, ANI, 5053))]
ani_ev += [(600, fr.status(a, 920, True, 180000, 180000, 10)) for a in (ANI, SKE2, MAG3)]       # Chuva de Mariscos
ani_ev += [(70000, fr.status(a, 920, False)) for a in (ANI, SKE2, MAG3)]
ani_ev += [(1000, fr.status(a, 953, True, 12000, 12000, 100)) for a in (ANI, SKE2, MAG3)]       # Despertar (Balaio)
ani_ev += [(13000, fr.status(a, 953, False)) for a in (ANI, SKE2, MAG3)]
ani_ev += [(900, fr.status(ANI, 1377, True, 150000, 150000, 15)), (70000, fr.status(ANI, 1377, False))]  # Aliança Animal
# Bênção da Natureza no Mestre Celestial: P.ATQ e S.ATQM +50 por 10 s; depois, 1 min sem poder receber de novo
bless_ev = [(20000, fr.skill_use(ANI, SKE2, 5448)), (20000, fr.status(SKE2, 1378, True, 10000, 10000, 5)),
            (30000, fr.status(SKE2, 1378, False)), (30000, fr.status(SKE2, 1379, True, 60000, 60000, 0)),
            (60000, fr.status(SKE2, 1379, False))]
ani_ev += bless_ev
ani_ev += [(2000 + i * 500, fr.skill_damage(a, BOSS3, 2000000, skill=sk, hits=1)) for i in range(120)
       for a, sk in ((SKE2, 5474), (MAG3, 2218), (ANI, 5437))]
c_ani = combat_of(fr.build(ME, sorted(ani_ev, key=lambda e: e[0]), player="Eu")[0], gap_ms=15000)
r_ani = dd.analyze(c_ani, BOSS3)
shrimp = {b["name"] for b in r_ani["buffs"] if b["buff"] == meter.status_name(920)}
awake = [b for b in r_ani["buffs"] if b["buff"] == meter.status_name(953)]
pact = [b for b in r_ani["buffs"] if b["buff"] == meter.status_name(1377)]
check(meter.job_name(4308) == "Animista" and {"Ceu2", "Mago2"} <= shrimp,
      "Animista: Chuva de Mariscos cobrada de quem bate físico e mágico (ATQ e ATQM +10%%): %s" % sorted(shrimp))
check(len(awake) == 1 and "rajada" in awake[0]["note"] and not any(meter.status_name(953) in a["what"]
                                                                  for a in r_ani["alerts"]),
      "Despertar do Balaio de Gato (12 s a cada 180 s): na tabela da classe, sem alerta de tempo ativo: %s"
      % [(b["name"], b["note"]) for b in awake])
check(len(pact) == 1 and pact[0]["name"] == "Bicho" and pact[0]["p1"] == "100%",
      "Aliança Animal: buff da própria classe do Animista -> %s" % [(b["name"], b["p1"]) for b in pact])
bless, aftermath = meter.status_name(1378), meter.status_name(1379)
bless_rows = {row["name"]: row for row in an.buff_uptime(c_ani, SKE2, None)[0]}
check(bless in bless_rows and not any(bless in a["what"] or aftermath in a["what"] for a in r_ani["alerts"] + r_ani["o_alerts"]),
      "Bênção da Natureza (alvo único, 10 s): na tabela de buffs de quem recebeu (%s), sem alerta" % bless)
# crédito: os buffs do Animista do grupo rendem para ele (estimativa da calculadora); fora do grupo, nada
import contrib  # noqa: E402
crows, _ctot = contrib.credit(c_ani, BOSS3)
ani_via = next((r_["via"] for r_ in crows if r_["aid"] == ANI), {})
frows = {r_["efst"]: r_ for r_ in contrib.fight(c_ani, BOSS3)[0]}
# Bênção: 20 golpes de 2M com Chuva (×1,006) e Bênção (×1,151): o ganho de cada um, dividido pelo log, ~261,6K
check(set(ani_via) == {920, 953, 1378} and abs(ani_via[1378] - 5232000) < 50000 and ani_via[953] > 0
      and ani_via[920] > 0 and frows.get(1378, {}).get("where") == "given" and frows[1378]["hits"] == 20,
      "crédito do Animista do grupo (Chuva, Despertar, Bênção) -> %s" % {k: round(v) for k, v in ani_via.items()})
solo = combat_of(fr.build(ME, sorted([e for e in ani_ev if e != (100, fr.party_hp(ANI, 50000, 50000))],
                                     key=lambda e: e[0]), player="Eu")[0], gap_ms=15000)
srows, _stot = contrib.credit(solo, BOSS3)
check(not any(r_["via"] for r_ in srows) and not {920, 953, 1378} & {r_["efst"] for r_ in contrib.fight(solo, BOSS3)[0]},
      "Animista fora do grupo: os buffs dele não entram no crédito")
# Dedo Duro: Animista do grupo que não usou a Bênção da Natureza em nenhum momento = grave
check(not any(meter.skill_name(5448) in a["what"] for a in r_ani["alerts"]), "usou a Bênção da Natureza: sem alerta")
lazy = combat_of(fr.build(ME, sorted([e for e in ani_ev if e not in bless_ev], key=lambda e: e[0]),
                          player="Eu")[0], gap_ms=15000)
nob = [a for a in dd.analyze(lazy, BOSS3)["alerts"] if a["what"] == "%s não foi usada" % meter.skill_name(5448)]
check(len(nob) == 1 and nob[0]["sev"] == 2 and nob[0]["who"] == "Bicho",
      "Animista sem a Bênção da Natureza na luta: grave -> %s" % [(a["sev"], a["who"]) for a in nob])

# --- HP do chefe pela dificuldade (o replay não diz a dificuldade) ----------------
hp_of = lambda total, killed: an.boss_hp(c2, BOSS2, total, killed)[:2]
check(hp_of(844e6, True) == (800000000, "Nível 1") and hp_of(480e6, True) == (500000000, "Selado")
      and hp_of(300e6, False) == (800000000, "Nível 1") and hp_of(1041e6, False) == (1100000000, "Nível 2")
      and hp_of(805e6, False) == (800000000, "Nível 1"),
      "HP do Betelgeuse: morto, o nível do dano; vivo, o nível de costume ou o mínimo que comporta o dano")
regen = lambda total, killed, secs: an.boss_hp(c2, BOSS2, total, killed, secs * 1000)[1]
check(regen(1058e6, True, 300) == "Nível 1" and regen(924e6, False, 486) == "Nível 1"
      and regen(1041e6, False, 58) == "Nível 2",
      "dedução conta a regeneração do chefe: luta longa pede mais dano para o mesmo nível")
seen = c2.spawned.pop(BOSS2)              # como se a gravação começasse com o chefe já na tela
check(hp_of(580e6, True) == (800000000, "Nível 1") and an.caught_midway(c2, BOSS2),
      "gravação que pegou a luta no meio: o abate só diz o mínimo do HP")
c2.spawned[BOSS2] = seen
an.choose_hp(c2, BOSS2, 3)
check(hp_of(300e6, False) == (1400000000, "Nível 3") and dd.analyze(c2, BOSS2)["hp"] == 1400000000,
      "dificuldade escolhida na análise vale para o Dedo Duro")
an.choose_hp(c2, BOSS2, None)

# --- DPS ativo -------------------------------------------------------------------
check(meter.active_ms([0, 1000, 2000, 10000]) == 4000 and meter.active_ms([]) == 1000,
      "tempo batendo: pausas de mais de 5 s não contam, cada sequência ganha 1 s")
st = meter.Stat()
for t in (0, 1000, 2000, 10000):
    st.add(100, t)
check(st.active_ms() == 4000, "tempo batendo calculado na hora da leitura (%d)" % st.active_ms())
snap2 = c2.snapshot(session=True)
ceu = next(p for p in snap2["players"] if p["name"] == "Ceu")
check(ceu["adps"] > ceu["dps"] and ceu["active_ms"] < snap2["duration_ms"],
      "DPS ativo: sem o tempo morto, maior que o DPS em combate")

# --- linha do tempo ----------------------------------------------------------------
import timeline as tl  # noqa: E402
d2 = tl.build(c2, BOSS2)
lanes = {l["key"]: l for l in d2["lanes"]}
check(lanes["st%d" % dd.MAX_PAIN]["items"] == [(1000, 3000)] and lanes["st%d" % dd.DARK_CLAW]["on"],
      "linha do tempo: Dor Máxima e Garra Sombria como faixas no chefe")
check(d2["starts"] == [(0, None)] and "3,0 s depois do começo da fase" in early.get("detail", ""),
      "a luta começa quando o chefe aparece (não no 1º golpe): %s" % d2["starts"])
kinds = collections.Counter(e["kind"] for e in d2["events"])
check(kinds["death"] == 1 and kinds["res"] == 1 and kinds["claw"] == 1 and kinds["strong"] == 3 and kinds["elo"] == 1,
      "linha do tempo: morte, ressurreição, Garra, golpes fortes e Elo Celestial: %s" % dict(kinds))
status_ev = [e for e in d2["lane_events"] if e["lane"] == "st%d" % dd.DARK_CLAW]
check(status_ev and all(e["who"] == "" and e["what"].startswith("No chefe:") for e in status_ev),
      "linha do tempo: Garra Sombria é status no chefe, não skill do chefe -> %s" % [e["what"] for e in status_ev])
c3 = combat_of(fr.build(ME, sorted(ev + [(1500, fr.skill_use(0, ME, 28)),
                                         (1400, fr.status(ME, 1197, True, 30000, 30000, 1))],
                                   key=lambda e: e[0]), player="Eu")[0], gap_ms=15000)
d3 = tl.build(c3, BOSS2)
heal = [e for e in d3["events"] if e["t"] == 1500 and e["lane"] == "pskills"]
check(len(heal) == 1 and heal[0]["aid"] == ME and heal[0]["what"] == "recebeu cura de um efeito"
      and meter.skill_name(5269) in heal[0]["detail"] and not any(e.get("who") == "#0" for e in d3["events"]),
      "linha do tempo: cura sem autor vira 'recebeu cura' de quem tem o Mediale Votum -> %s" % heal)
marked = [e for e in d3["events"] + d3["lane_events"] if e["aid"] == ME or e.get("target") == ME]
check(not any(e["kind"] in ("boss", "status", "reflect") for e in marked),
      "linha do tempo: 'Jogadores marcados' não traz skills nem status do chefe")
# golpe a golpe: só montados quando alguém liga a faixa (numa luta longa são mais de cem mil eventos)
hev = d2["hit_events"]()
_ph = [h for h in c2.hits if d2["t0"] <= h.t <= d2["t1"] and h.out and h.src in set(d2["players"])]
check({l["key"] for l in d2["lanes"]} >= {"hits"} and not any(e["kind"] in ("hit", "mobhit") for e in d2["events"])
      and d2["hit_events"]() is hev and [e["t"] for e in hev] == sorted(e["t"] for e in hev) and _ph
      and sorted((e["t"], e["aid"], e["value"]) for e in hev if e["kind"] == "hit")
      == sorted((h.t, h.src, h.dmg) for h in _ph)
      and all(e["who"] == c2.name_of(e["aid"]) and "target" in e for e in hev if e["kind"] == "hit"),
      "linha do tempo: golpes de cada jogador montados só quando a faixa liga, uma vez, em ordem -> %d de %d"
      % (sum(1 for e in hev if e["kind"] == "hit"), len(_ph)))
ts2, vals = tl.series([(1000, 500), (1500, 500), (9000, 1000)], 0, 10000, 1000, 1000)
check(vals[1] == 1000.0 and vals[9] == 1000.0 and sum(vals) == 2000.0, "curva: dano por segundo por balde")

# --- fase de verdade: as armadilhas da fase 3 dizem que a fase 2 foi pulada ----
TRAP = 70001


def betel_phases(n_bosses, marker_before):
    """n_bosses fases do Betelgeuse (cada uma um monstro novo, ~11 s depois da anterior); a armadilha da fase 3
    (tipo 20351) reaparece 0,9 s antes do monstro de índice marker_before (None = nenhuma)."""
    ev = [(0, fr.spawn(TRAP, "npc", 20112, "#trap_1_0aa"))]
    for i in range(n_bosses):
        t0, aid = i * 16000, 61000 + i
        if marker_before == i:
            ev.append((t0 - 900, fr.spawn(TRAP, "npc", 20351, "#trap_1_0aa")))
            ev += [(t0 - 900 + k * 150, fr.spawn(TRAP, "npc", 20351, "#trap_1_0aa")) for k in range(1, 5)]
        ev += [(t0, fr.spawn(aid, "mob", BETEL, "Betelgeuse", boss=2)), (t0 + 500, fr.skill_damage(ME, aid, 1000)),
               (t0 + 4000, fr.skill_damage(ME, aid, 1000)), (t0 + 4500, fr.vanish(aid, 0))]
    c = combat_of(fr.build(ME, ev)[0])
    f = next(f for f in dd.boss_fights(c) if c.entities[f["key"]].job == BETEL)
    x = dd.Ctx(c, f["key"], None)
    return [x.phase_name(p) for p in x.phases], c


names, c = betel_phases(2, 1)
check(names == ["Fase 1", "Fase 3"], "fase 2 pulada: o 2º monstro é a fase 3 -> %s" % names)
check(len(c.phase_marks) == 1, "a armadilha andando repete o pacote, mas marca uma vez só -> %d" % len(c.phase_marks))
names, _c = betel_phases(3, 2)
check(names == ["Fase 1", "Fase 2", "Fase 3"], "três fases continuam 1, 2, 3 -> %s" % names)
names, _c = betel_phases(2, None)
check(names == ["Fase 1", "Fase 2"], "sem armadilha da fase 3, a ordem de sempre -> %s" % names)
names, _c = betel_phases(1, 0)
check(names == ["Fase 3"], "gravação que começa na fase 3 -> %s" % names)
# a marca vale só no começo da fase: o chefe menor lutado minutos antes da fase 3 não vira "Fase 3" (testebetel.rrf:
# Quimera e Baronesa saíam assim, 2026-11-25), nem uma tentativa que acabou na fase 1
MINI = 61900
_ev = [(0, fr.spawn(TRAP, "npc", 20112, "#trap_1_0aa")), (0, fr.spawn(MINI, "mob", 21002, "Chimera", boss=1)),
       (500, fr.skill_damage(ME, MINI, 1000)), (2000, fr.skill_damage(ME, MINI, 1000)), (2500, fr.vanish(MINI, 1)),
       (60000, fr.spawn(61000, "mob", BETEL, "Betelgeuse", boss=2)), (60500, fr.skill_damage(ME, 61000, 1000)),
       (64000, fr.skill_damage(ME, 61000, 1000)),
       (300000, fr.spawn(TRAP, "npc", 20351, "#trap_1_0aa"))]
_c = combat_of(fr.build(ME, _ev)[0])
_names = [[x.phase_name(p) for p in x.phases] for x in (dd.Ctx(_c, MINI, None), dd.Ctx(_c, 61000, None))]
check(_names == [["Clímax"], ["Clímax"]],
      "fase de verdade: um disco da fase 3 visto minutos depois não muda o nome de lutas anteriores -> %s" % _names)


def at(packet, x, y):
    """Põe a posição (PosDir) num 0x09fe do fake_replay."""
    p = bytearray(packet)
    p[63:66] = bytes([x >> 2, ((x & 3) << 6) | (y >> 4), (y & 0xF) << 4])
    return bytes(p)


# --- zona de risco: só na fase 3 do Betelgeuse --------------------------------
SAFE, RISKY, CORNER = 2101, 2102, 2103
ev = [(0, fr.spawn(TRAP, "npc", 20112, "#trap_1_0aa")), (0, at(fr.spawn(61000, "mob", BETEL, "Betelgeuse", boss=2), 156, 80)),
      (500, fr.skill_damage(ME, 61000, 1000)), (4500, fr.vanish(61000, 0)),
      (15100, fr.spawn(TRAP, "npc", 20351, "#trap_1_0aa")),
      (16000, at(fr.spawn(61001, "mob", BETEL, "Betelgeuse", boss=2), 156, 80)),
      (15000, at(fr.spawn(SAFE, "pc", 4302, "Segura"), 154, 79)), (15000, at(fr.spawn(RISKY, "pc", 4302, "Colada"), 156, 79)),
      (15000, at(fr.spawn(CORNER, "pc", 4256, "Canto"), 133, 70))]
ev += [(15000, fr.party_hp(a, 50000, 50000)) for a in (SAFE, RISKY, CORNER)]
ev += [(16500 + i * 500, fr.skill_damage(a, 61001, 1000)) for i in range(30) for a in (SAFE, RISKY)]
ev += [(18000, fr.effect(RISKY, rrf.EF_TRAP)), (19000, fr.effect(RISKY, rrf.EF_TRAP)), (18000, fr.effect(SAFE, rrf.EF_TRAP))]
c = combat_of(fr.build(ME, ev)[0])
f = next(f for f in dd.boss_fights(c) if c.entities[f["key"]].job == BETEL)
r = dd.analyze(c, f["key"])
rows = {x["name"]: x for x in r["risk"]}
check(r["risk_phase"] and rows["Colada"]["bad"] and rows["Colada"]["risk_hits"] == 2,
      "zona de risco: colada no Betel dá alerta e conta os 2 golpes -> %s" % rows.get("Colada"))
check(not rows["Segura"]["bad"] and rows["Segura"]["risk_ms"] == 0 and not rows["Canto"]["bad"],
      "zona de risco: 2 ← 1 ↓ e o canto esquerdo são seguros")
alert = [a for a in r["alerts"] if a["what"] == "Ficou na zona de risco das armadilhas"]
check(len(alert) == 1 and alert[0]["sev"] == 1 and alert[0]["phase"] == "Fase 3" and "Colada" in alert[0]["who"]
      and "Segura" not in alert[0]["who"], "zona de risco: alerta amarelo na fase 3 -> %s" % alert)
r1 = dd.analyze(*(lambda cc: (cc, next(f["key"] for f in dd.boss_fights(cc) if cc.entities[f["key"]].job == BETEL)))(
    betel_phases(2, None)[1]))
check(not r1["risk_phase"] and not r1["risk"], "zona de risco: sem a fase 3 não olha nada")

# --- atacou muito antes dos outros DPS ----------------------------------------
DA, DB, DC = 2201, 2202, 2203
ev = [(0, fr.spawn(61000, "mob", BETEL, "Betelgeuse", boss=2)), (0, fr.spawn(DA, "pc", 4302, "Sincronia")),
      (0, fr.spawn(DB, "pc", 4302, "Parceiro")), (0, fr.spawn(DC, "pc", 4302, "Quase"))]
ev += [(100, fr.party_hp(a, 50000, 50000)) for a in (DA, DB, DC)]
ev += [(1000 + i * 1000, fr.skill_damage(DA, 61000, 10000000, hits=1)) for i in range(20)]
ev += [(1100 + i * 1000, fr.skill_damage(DB, 61000, 10000000, hits=1)) for i in range(20)]
ev += [(26000, fr.skill_damage(DA, 61000, 10000000, hits=1)),     # 2,5 s antes da volta do parceiro
       (26300, fr.skill_damage(DA, 61000, 10000000, hits=1)),     # mesmo episódio
       (28500, fr.skill_damage(DB, 61000, 10000000, hits=1)), (28600, fr.skill_damage(DA, 61000, 10000000, hits=1)),
       (33200, fr.skill_damage(DC, 61000, 10000000, hits=1)),     # 0,8 s antes dos outros: só atenção
       (34000, fr.skill_damage(DB, 61000, 10000000, hits=1)), (34050, fr.skill_damage(DA, 61000, 10000000, hits=1)),
       (40000, fr.skill_damage(DB, 61000, 10000000, hits=1))]     # sozinho no fim: ninguém bate depois, não conta
c = combat_of(fr.build(ME, ev)[0])
r = dd.analyze(c, 61000)
alert = {a["sev"]: a for a in r["alerts"] if a["what"] == "Atacou muito antes dos outros DPS"}
check(sorted(alert) == [1, 2] and alert[2]["who"] == "Sincronia 2,5 s antes" and alert[1]["who"] == "Quase 0,8 s antes"
      and sorted((d["aid"], d["hits"]) for d in r["desync"]) == [(DA, 2), (DC, 1)],
      "atacou antes: 2,5 s antes é grave (2 golpes num episódio), 0,8 s é atenção, sozinho no fim não conta -> %s"
      % {k: v["who"] for k, v in alert.items()})

# --- Cinzas Vulcânicas: usadas, mas o status não aparece no chefe -------------
GEN, DIETER = 2301, 7301
ev = [(0, fr.spawn(61000, "mob", BETEL, "Betelgeuse", boss=2)), (0, fr.spawn(GEN, "pc", 4257, "Bioquimica")),
      (0, fr.spawn(DIETER, "homun", 6051, "Dieter", gid=GEN)), (100, fr.party_hp(GEN, 50000, 50000))]
ev += [(1000 + i * 1000, fr.skill_damage(ME, 61000, 10000000, hits=1)) for i in range(15)]
ev += [(3000, fr.cast(DIETER, 61000, 8043, 2000)), (9000, fr.cast(DIETER, 61000, 8043, 2000))]
c = combat_of(fr.build(ME, ev)[0])
r = dd.analyze(c, 61000)
row = next((d for d in r["debuffs"] if d["key"] == "deb|608"), None)
alert = [a for a in r["alerts"] if a["what"] == "Cinzas Vulcânicas não pegaram no chefe"]
check(row is not None and row["who"] == "Dieter (de Bioquimica)" and "2 uso(s)" in row["note"] and len(alert) == 1
      and alert[0]["sev"] == 0, "Cinzas Vulcânicas: linha nos debuffs e aviso de que não pegaram -> %s" % row)


# --- o fim da luta em que o grupo já não lutava (312dasdas, 2026-12-17) ---------------
def idle_fight(strong=0):
    """Fase 1 do Betelgeuse (62000) com o Ceu batendo; a fase seguinte (62001) aparece e só a Lexa (suporte) bate nela,
    13 golpes quase sem dano. strong: golpes sem dano do Ceu (quem dá o dano) na fase seguinte."""
    lx, sk = 2401, 2402
    ev_ = [(0, fr.spawn(TRAP, "npc", 20112, "#trap_1_0aa")), (0, fr.spawn(62000, "mob", BETEL, "Betelgeuse", boss=2)),
           (0, fr.spawn(sk, "pc", 4302, "Ceu")), (100, fr.party_hp(sk, 50000, 50000)),
           (0, fr.spawn(lx, "pc", 4256, "Lexa")), (100, fr.party_hp(lx, 50000, 50000)),
           (1000, fr.skill_use(lx, 62000, 78))]
    ev_ += [(500 + i * 500, fr.skill_damage(sk, 62000, 10000000, hits=1)) for i in range(18)]
    ev_ += [(9500, fr.vanish(62000, 0)), (21000, fr.spawn(62001, "mob", BETEL, "Betelgeuse", boss=2))]
    ev_ += [(21500 + i * 1500, fr.skill_damage(lx, 62001, 50, hits=1)) for i in range(13)]
    ev_ += [(22000 + i * 1000, fr.skill_damage(sk, 62001, 0, hits=1)) for i in range(strong)]
    c_ = combat_of(fr.build(ME, sorted(ev_, key=lambda e: e[0]), player="Eu")[0], gap_ms=15000)
    k_ = next(f["key"] for f in dd.boss_fights(c_) if c_.entities[f["key"]].job == BETEL)
    return c_, k_, dd.analyze(c_, k_)


c_id, k_id, r_id = idle_fight()
r_st = idle_fight(strong=3)[2]
_idle_al = [a for a in r_id["alerts"] if a["what"] == "Fim sem luta"]
check(r_id["idle"] == 1 and len(r_id["phase_names"]) == 1 and r_id["end"] < 21000 and len(_idle_al) == 1
      and _idle_al[0]["sev"] == 0 and "13 golpe(s) (650 de dano)" in _idle_al[0]["detail"]
      and not [a for a in r_id["alerts"] if a["phase"].startswith("Fase")]
      and len(dd.Ctx(c_id, k_id, None).phases) == 2
      and r_st["idle"] == 0 and len(r_st["phase_names"]) == 2,
      "Dedo Duro: a fase seguinte em que só sobraram golpes soltos (o chefe vivo, menos de 0,5%% do HP, quem dá o dano "
      "sem bater) fica fora da cobrança, com um aviso; a Linha do tempo segue com as duas fases; com quem dá o dano "
      "batendo (mesmo sem tirar vida), a fase é julgada -> %s %s %s %s / %s %s" % (
          r_id["idle"], r_id["phase_names"], r_id["end"], [(a["phase"], a["what"]) for a in r_id["alerts"]],
          r_st["idle"], r_st["phase_names"]))


# --- Lex Aeterna no Betelgeuse e o filtro por fase (o usuário, 2026-11-25) ------------
def lex_fight(card=True, stand1=False, lex1=True, lex3=False):
    """Fase 1 (62000) e fase 3 (62001) do Betelgeuse; o Cardeal põe uma Lex na fase 1 (lex1) e/ou na 3 (lex3); o Ceu
    morre 3 s na fase 1. stand1: a fase 1 só entrou na visão (a gravação pegou a luta andando)."""
    lx, sk = 2401, 2402
    ev_ = [(0, fr.spawn(TRAP, "npc", 20112, "#trap_1_0aa")),
           (0, fr.spawn(62000, "mob", BETEL, "Betelgeuse", boss=2, stand=stand1)),
           (0, fr.spawn(sk, "pc", 4302, "Ceu")), (100, fr.party_hp(sk, 50000, 50000))]
    if card:
        ev_ += [(0, fr.spawn(lx, "pc", 4256, "Lexa")), (100, fr.party_hp(lx, 50000, 50000))]
        if lex1:
            ev_ += [(1000, fr.skill_use(lx, 62000, 78))]
    ev_ += [(500 + i * 500, fr.skill_damage(sk, 62000, 10000000, hits=1)) for i in range(18) if not 9 <= i <= 14]
    ev_ += [(5000, fr.vanish(sk)), (8000, fr.resurrect(sk)), (9500, fr.vanish(62000, 0)),
            (20100, fr.spawn(TRAP, "npc", 20351, "#trap_1_0aa")),
            (21000, fr.spawn(62001, "mob", BETEL, "Betelgeuse", boss=2))]
    if card and lex3:
        ev_ += [(21200, fr.skill_use(lx, 62001, 78))]
    ev_ += [(21500 + i * 500, fr.skill_damage(sk, 62001, 10000000, hits=1)) for i in range(28)]
    c_ = combat_of(fr.build(ME, sorted(ev_, key=lambda e: e[0]), player="Eu")[0], gap_ms=15000)
    f_ = next(f for f in dd.boss_fights(c_) if c_.entities[f["key"]].job == BETEL)
    return c_, dd.analyze(c_, f_["key"])


def lex_alerts(r_):
    return [(a["phase"], a["sev"]) for a in r_["alerts"] if a["what"] == "Faltou %s" % lex]


def lex_row(r_):
    return next((d for d in r_["debuffs"] if d["key"] == "deb|lex"), {})


lex = meter.skill_name(78)
r_one = lex_fight()[1]                                 # uma Lex na fase 1 e nenhuma na 3: a luta está certa
c_lx, r_lx = lex_fight(lex1=False)                     # nenhuma na luta: errou
row1, row0 = lex_row(r_one), lex_row(r_lx)
check(r_one["phase_names"] == ["Fase 1", "Fase 3"] and not lex_alerts(r_one)
      and (row1.get("p1"), row1.get("p2"), row1.get("bad")) == ("1×", "0×", False) and "Lexa" in row1.get("who", "")
      and "usadas: 1" in row1.get("note", "")
      and lex_alerts(r_lx) == [("Todas as fases", 2)] and (row0.get("p1"), row0.get("p2"), row0.get("bad")) == (
          "0×", "0×", True),
      "Lex Aeterna no Betelgeuse: uma na luta basta (o ideal é usar sem parar); nenhuma na luta toda é grave; a linha "
      "dos debuffs conta as de cada fase -> %s %s / %s %s" % (lex_alerts(r_one), row1, lex_alerts(r_lx), row0))
r_l3 = lex_fight(lex1=False, lex3=True)[1]
r_nc = lex_fight(card=False, lex1=False)[1]
r_mid = lex_fight(stand1=True, lex1=False)[1]
check(not lex_alerts(r_l3) and not lex_alerts(r_nc) and not any(d["key"] == "deb|lex" for d in r_nc["debuffs"])
      and not lex_alerts(r_mid) and "luta andando" in lex_row(r_mid).get("note", ""),
      "Lex Aeterna: só na fase 3 também conta; sem quem tenha a skill no grupo nada; a gravação que pegou a luta andando "
      "não é cobrada (uma Lex de antes não aparece) -> %s %s %s" % (lex_alerts(r_l3), lex_alerts(r_nc), lex_row(r_mid)))
v1, v3 = dd.phase_view(r_lx, "Fase 1"), dd.phase_view(r_lx, "Fase 3")
whole_n = sum(1 for a in r_lx["alerts"] if a["phase"] == r_lx["whole"])
late1 = [a["phase"] for a in r_lx["alerts"] if a["what"].startswith("Demorou para ressuscitar")]
check(dd.phase_view(r_lx, r_lx["whole"]) is r_lx and dd.phase_view(r_lx, "Fase 2") is r_lx
      and v1["phase_i"] == 0 and v3["phase_i"] == 1 and late1 == ["Fase 1"]
      and all(a["phase"] in ("Fase 1", r_lx["whole"]) for a in v1["alerts"])
      and all(a["phase"] in ("Fase 3", r_lx["whole"]) for a in v3["alerts"])
      and any(a["what"].startswith("Demorou") for a in v1["alerts"])
      and not any(a["what"].startswith("Demorou") for a in v3["alerts"])
      and all(any(a["what"] == "Faltou %s" % lex for a in v["alerts"]) for v in (v1, v3))
      and sum(1 for a in v3["alerts"] if a["phase"] == r_lx["whole"]) == whole_n
      and [d["phase"] for d in v1["deaths"]] == ["Fase 1"] and not v3["deaths"]
      and "Só Fase 3" in dd.report_text(c_lx, v3) and "Só Fase" not in dd.report_text(c_lx, r_lx),
      "Dedo Duro por fase: cada fase mostra os alertas dela e os da luta inteira (a falta de Lex aparece nas duas), as "
      "mortes dela e só a coluna dela; o relatório copiado diz a fase -> %s / %s" % (
          [a["what"] for a in v1["alerts"]], [a["what"] for a in v3["alerts"]]))

# --- drops: caiu do monstro, quem pegou, entrou na bolsa ----------------------
import struct  # noqa: E402

# --- Quebra Aleatória, Remover Equipamento Sombrio e fúria do Betelgeuse na Linha do tempo (2026-11-25) -------
# a Quebra (NPC_RANDOMBREAK) e a Remover Equipamento Sombrio só entram na faixa do chefe quando pegaram (o aviso de
# equipamento quebrado e o status de sem equipamento sombrio chegam para todos); sem efeito, só na lista
QB, QA, QR = 63000, 2501, 2502              # Betel, alvo sem proteção, alvo com Revestir e Proteção Shadow
ev = [(0, fr.spawn(QB, "mob", BETEL, "Betelgeuse", boss=2)), (0, fr.spawn(QA, "pc", 4261, "Sem")),
      (0, fr.spawn(QR, "pc", 4302, "Com")), (100, fr.party_hp(QA, 50000, 50000)), (100, fr.party_hp(QR, 50000, 50000)),
      (200, fr.status(QR, 56, True)), (200, fr.status(QR, 1247, True))]
ev += [(500 + i * 500, fr.skill_damage(ME, QB, 1000000, hits=1)) for i in range(40)]
ev += [(5000, fr.skill_use(QB, QA, 777, 5)), (5000, struct.pack("<HHI", rrf.P_EQUIP_DAMAGED, 0x12, QA)),
       (8000, fr.skill_use(QB, QR, 777, 5)),
       (11000, fr.skill_use(QB, QA, 778, 6)), (11000, fr.status(QA, 1335, True, total=15000, left=15000)),
       (11000, fr.status(QA, 1330, True, total=15000, left=15000)),
       (14000, fr.skill_use(QB, QR, 778, 6)), (17000, fr.broadcast(meter.FURY_KEY)), (17500, fr.broadcast(meter.FURY_KEY))]
cq = combat_of(fr.build(ME, sorted(ev, key=lambda e: e[0]))[0])
dq = tl.build(cq, QB)
bq = [(e["what"], e["detail"], bool(e.get("prio"))) for e in dq["events"] if e["lane"] == "boss"]
mq = [(e["what"], e["detail"]) for e in dq["events"] if e["lane"] == "mobskills"]
check(cq.boss_fury == [17000]
      and bq == [("Quebra Aleatória", "em Sem · quebrou: Armadura, Arma", True),
                 ("Remover Equipamento Sombrio",
                  "em Sem · tirou equipamento sombrio (Arma, Brinco) por %s" % dd._secs(15000), False),
                 ("Remover Equipamento Sombrio", "em Com · nada tirou (com Proteção Shadow)", False),
                 ("Fúria", "saiu de cima da área selada e liberou todo o poder por um breve período", True)]
      and mq == [("usou Quebra Aleatória", "em Sem · quebrou: Armadura, Arma"),
                 ("usou Quebra Aleatória", "em Com · nada quebrou (com Revestir)"),
                 ("usou Remover Equipamento Sombrio",
                  "em Sem · tirou equipamento sombrio (Arma, Brinco) por %s" % dd._secs(15000)),
                 ("usou Remover Equipamento Sombrio", "em Com · nada tirou (com Proteção Shadow)")],
      "linha do tempo: a Quebra que quebrou vai para a faixa do chefe com destaque e a que não quebrou (Revestir) fica "
      "só na lista; a Remover Equipamento Sombrio é skill comum da faixa, com o que tirou ou por que não tirou; a "
      "fúria do Betel com destaque -> %s / %s" % (bq, mq))
cq_all = combat_of(fr.build(ME, [(0, fr.spawn(QB, "mob", BETEL, "Betelgeuse", boss=2)), (0, fr.spawn(QA, "pc", 4261, "Sem")),
                                 (11000, fr.skill_use(QB, QA, 778, 6)),
                                 (11000, fr.status(QA, 1336, True, total=15000, left=15000)),
                                 (12000, fr.skill_damage(ME, QB, 1000, hits=1))])[0])
_korean_left = [e for e in meter.STATUSES if meter._korean(meter.status_name_pt(int(e)))]
check(tl.boss_effect(cq_all, (11000, 0, 0, 0, 778), QA) == (True, "tirou todo o equipamento sombrio por %s"
                                                             % dd._secs(15000))
      and not _korean_left and meter.status_name_pt(1330) == "Remoção Sombria Total"
      and meter.status_name_pt(1688) == "Punição" and meter._pt_has_name(1337),
      "Remover Equipamento Sombrio: o detalhe diz a peça (ou \"todo\" quando são todas), e nenhum efeito fica com o "
      "nome em coreano da base -> %s" % _korean_left)
# a Quebra num outro jogador (ebf.rrf, 2026-12-07): o aviso de equipamento quebrado não veio para um membro do grupo à
# vista; o escudo saiu do visual dele (0x01d7) no mesmo instante. A peça que sai do visual conta como quebrada, e sem
# nada à vista o texto não afirma que nada quebrou (a armadura de outro jogador não aparece)
QV, QN = 2503, 2504
evl = [(0, fr.spawn(QB, "mob", BETEL, "Betelgeuse", boss=2)), (0, fr.spawn(QV, "pc", 4261, "Visto")),
       (0, fr.spawn(QN, "pc", 4261, "Nada")), (100, fr.party_hp(QV, 50000, 50000)), (100, fr.party_hp(QN, 50000, 50000)),
       (150, struct.pack("<HIBii", rrf.P_LOOK, QV, 2, 550046, 28945)),
       (150, struct.pack("<HIBii", rrf.P_LOOK, QN, 2, 550046, 28945))]
evl += [(500 + i * 500, fr.skill_damage(ME, QB, 1000000, hits=1)) for i in range(30)]
evl += [(3000, struct.pack("<HIBii", rrf.P_LOOK, QN, 2, 0, 28945)),      # tirou a arma longe da Quebra: não conta
        (5000, fr.skill_use(QB, QV, 777, 5)), (5000, struct.pack("<HIBii", rrf.P_LOOK, QV, 2, 550046, 0)),
        (9000, fr.skill_use(QB, QN, 777, 5))]
cl = combat_of(fr.build(ME, sorted(evl, key=lambda e: e[0]))[0])
dl = tl.build(cl, QB)
bl = [(e["what"], e["detail"], bool(e.get("prio"))) for e in dl["events"] if e["lane"] == "boss"]
ml = [(e["what"], e["detail"]) for e in dl["events"] if e["lane"] == "mobskills"]
check(cl.look_lost == [(3000, QN, 2), (5000, QV, 32)] and cl.looks[QV]["shield"] == 0
      and cl.looks[QV]["weapon"] == 550046
      and bl == [("Quebra Aleatória", "em Visto · quebrou: Escudo", True)]
      and ml == [("usou Quebra Aleatória", "em Visto · quebrou: Escudo"),
                 ("usou Quebra Aleatória", "em Nada · nada quebrou à vista")],
      "linha do tempo: a Quebra num outro jogador conta a peça que saiu do visual no mesmo instante; sem nada à "
      "vista, não afirma que nada quebrou -> %s / %s / %s" % (cl.look_lost, bl, ml))
import timeline_ui as tlu  # noqa: E402
_li = [dict(what="Ganbantein", prio=True), dict(what="Ganbantein", prio=True), dict(what="Quebra Aleatória", prio=True),
       dict(what="Chuva de Meteoros"), dict(what="Invencibilidade"), dict(what="Dor Máxima")]
_labels = tlu.lane_labels(_li, [100, 102, 130, 140, 400, 800], lambda s: 6 * len(s), 1000, 10)
_li2 = [dict(what="Ganbantein", prio=True), dict(what="Remover Equipamento Sombrio", prio=True),
        dict(what="Fúria", prio=True)]
_labels2 = tlu.lane_labels(_li2, [100, 160, 300], lambda s: 6 * len(s), 1000, 10)
# perto do fim do gráfico: o último recua até caber e empurra o anterior, sem encostar
# janela da troca de fase (o relógio de 2 s do Betel) e as mortes em faixa contínua (2026-11-25)
WB, WA, WC = 65000, 2601, 2602
ev = [(0, fr.broadcast(meter.POINTS_KEY, 675)), (100, fr.spawn(WB, "mob", BETEL, "Betelgeuse", boss=2)),
      (100, fr.spawn(WA, "pc", 4302, "Ana")), (100, fr.spawn(WC, "pc", 4261, "Bia")),
      (150, fr.party_hp(WA, 50000, 50000)), (150, fr.party_hp(WC, 50000, 50000))]
ev += [(t, fr.skill_use(WB, WB, 686)) for t in (1300, 3310)]                 # as batidas vistas da fase 1
ev += [(1000, fr.status(WB, 730, True))]                                       # Garra Sombria sem o "acabou"
ev += [(t, fr.skill_damage(ME, WB, 10000000, hits=1)) for t in (1000, 2000, 3000)]
ev += [(4100, fr.skill_damage(ME, WB, 30000000, hits=1)),                     # vida abaixo de 90%: começa a janela
       (4500, fr.skill_damage(ME, WB, 200000000, hits=1)), (5000, fr.skill_damage(ME, WB, 10000000, hits=1))]
ev += [(16120, fr.spawn(WB + 1, "mob", BETEL, "Betelgeuse", boss=2)),          # fase 2: nasce abaixo de 60%
       (16500, fr.skill_damage(ME, WB + 1, 5000000, hits=1)), (17000, fr.skill_damage(ME, WB + 1, 5000000, hits=1)),
       (28180, fr.spawn(WB + 2, "mob", BETEL, "Betelgeuse", boss=2))]
ev += [(28500 + i * 500, fr.skill_damage(ME, WB + 2, 1000000, hits=1)) for i in range(6)]
ev += [(2000, fr.vanish(WA)), (6000, fr.resurrect(WA)), (4000, fr.vanish(WC)), (9000, fr.resurrect(WC))]
cw = combat_of(fr.build(ME, sorted(ev, key=lambda e: e[0]))[0])
dw = tl.build(cw, next(f["key"] for f in dd.boss_fights(cw) if cw.entities[f["key"]].job == BETEL))
wins = [(w["name"], w["start"], w["end"], w["at"], w["how"], w["kill"]) for w in dw["windows"]]
whp = [w["hp"] for w in dw["windows"]]
dl = next((l for l in dw["lanes"] if l["key"] == "deaths"), {})
check(wins == [("Fase 1", 3310, 5320, 4100, "limite", False), ("Fase 2", 15370, 17380, 16120, "nasceu", False)]
      and whp[0] is not None and 0.8 < whp[0] < 0.9 and whp[1] is not None and 0.4 < whp[1] < 0.6
      and dl.get("kind") == "span" and dl["items"] == [(2000, 4000, "", "Mortos: Ana"), (4000, 6000, "", "Mortos: Ana, Bia"),
                                                       (6000, 9000, "", "Mortos: Bia")]
      and dl.get("bars") == [(2000, 6000, WA), (4000, 9000, WC)]
      and sum(1 for e in dw["events"] if e["lane"] == "deaths") == 4
      and not any(e["lane"] == "deaths" for e in dw["lane_events"])
      and next(l for l in dw["lanes"] if l["key"] == "st730")["items"] == [(1000, 5320)],
      "linha do tempo: a janela da troca de fase é o ciclo inteiro do relógio de 2 s que terminou na conferência que "
      "encerrou a fase, e guarda quando a vida passou do limite (90%% na fase 1) ou quando a fase 2 nasceu abaixo de "
      "60%%; cada morte vira uma "
      "listra na cor do jogador, e o mouse diz quem estava morto (cada morte e volta segue na lista); o debuff no "
      "chefe vai até a batida que encerrou a fase; cada janela sabe a vida no começo -> %s %s / %s" % (
          wins, whp, dl.get("items")))
check([tlu._tenth(t) for t in (217790, 218560, 229290, 230620, 50, 149)] == [217800, 218600, 229300, 230600, 100, 100],
      "linha do tempo: a janela mostra os horários arredondados ao décimo (começo, fim e duração batem)")
_labels3 = tlu.lane_labels(_li2, [600, 800, 985], lambda s: 6 * len(s), 1000, 10)
check(_labels3 == [(600, "Ganbantein", True), (798, "Remover Equipamento Sombrio", True), (970, "Fúria", True)],
      "linha do tempo: perto do fim, os nomes recuam juntos sem um cobrir o outro -> %s" % _labels3)
check(_labels == [(100, "Ganbantein · Quebra Aleatória", True), (400, "Invencibilidade", False),
                  (800, "Dor Máxima", False)]
      and _labels2 == [(100, "Ganbantein · Remover Equipamento Sombrio", True), (350, "Fúria", True)],
      "linha do tempo: os nomes importantes saem sempre (colados viram um só, sem repetir, sem ir emendando os que vêm "
      "depois) e os outros só quando cabem sem encostar neles -> %s %s" % (_labels, _labels2))


def item_fall(map_id, item, x, y, count=1):
    return struct.pack("<HIIHBHHBBHBH", rrf.P_ITEM_FALL, map_id, item, 3, 1, x, y, 6, 6, count, 1, 0)


def pick_action(src, map_id):
    p = bytearray(29)
    struct.pack_into("<HII", p, 0, rrf.P_ACT_LEGACY, src, map_id)
    p[26] = 1                                            # ação 1: pegar item
    return bytes(p)


def pickup_ack(item, count=1):
    p = bytearray(70)
    struct.pack_into("<HHHI", p, 0, rrf.P_PICKUP, 10, count, item)
    return bytes(p)


ev = [(0, fr.spawn(50101, "mob", 1002, "Poring")), (500, fr.skill_damage(ME, 50101, 100)), (900, fr.vanish(50101, 1)),
      (1200, item_fall(900001, 607, 100, 100)), (1200, item_fall(900002, 909, 100, 101, 3)),
      (3000, pick_action(ME, 900001)), (3010, struct.pack("<HI", rrf.P_ITEM_GONE, 900001)), (3050, pickup_ack(607)),
      (4000, pick_action(OTHER, 900002)), (4010, struct.pack("<HI", rrf.P_ITEM_GONE, 900002)),
      (0, fr.spawn(OTHER, "pc", 4252, "Outro"))]
c = combat_of(fr.build(ME, ev)[0])
d1, d2 = c.drops
check(d1["mob"] == "Poring" and d1["mine"] and d1["by"] == ME and d2["by"] == OTHER and not d2["mine"],
      "drops: monstro, pego por você e pego por outro -> %s" % [(d["mob"], d["by"], d["mine"]) for d in c.drops])
summ = {r["item"]: r for r in c.drop_summary()}
check(summ[607]["fell"] == 1 and summ[607]["mine"] == 1 and summ[909]["fell"] == 3 and summ[909]["mine"] == 0,
      "drops: resumo por item -> %s" % list(summ.values()))

# --- quanto cada debuff rendeu (estimativa pela fórmula) ----------------------
import contrib  # noqa: E402
ev = [(0, fr.spawn(61000, "mob", BETEL, "Betelgeuse", boss=2)),
      (100, fr.status(61000, 1142, True, 30000, 30000, 1)), (100, fr.status(61000, 1183, True, 30000, 30000, 100)),
      (1000, fr.skill_damage(ME, 61000, 2500000, skill=2218, hits=1)),          # Tetra Vortex de fogo (mágico)
      (2000, fr.status(61000, 1142, False)), (2000, fr.status(61000, 1183, False)),
      (2500, fr.status(61000, 730, True, 20000, 20000, 150)),                   # Garra Sombria nv 5 (150%)
      (3000, fr.skill_damage(ME, 61000, 1750000, skill=5473, hits=1)),          # corpo a corpo físico
      (4000, fr.skill_damage(ME, 61000, 1000000, skill=2218, hits=1))]          # mágico: a Garra não vale
c = combat_of(fr.build(ME, ev)[0])
rows, total = contrib.fight(c, 61000)
got = {r["efst"]: round(r["contrib"]) for r in rows}
check(total == 5250000 and got.get(1183) == 1000000 and got.get(1142) == 500000 and got.get(730) == 750000,
      "contribuição: Pólen 100/250, Vício 50/250 do golpe de fogo; Garra 75/175 só no corpo a corpo -> %s" % got)
# corpo a corpo x de longe: alcance negativo é o da arma (Firmamento −9, Golpe Fulminante −1) e algumas skills fogem
# da regra (Impacto Brutal, Revoada Sombria e Avanço Sísmico chegam de longe mas contam como corpo a corpo)
near = [s for s in (5474, 5, 42, 271, 5287, 5294, 5296, 5315, 5473, 0) if contrib.melee(s)]
far = [s for s in (46, 2554, 5406, 5437, 2332, 57) if not contrib.melee(s)]
check(len(near) == 10 and len(far) == 6, "corpo a corpo: %s; de longe: %s" % (near, far))
ev = [(0, fr.spawn(61000, "mob", BETEL, "Betelgeuse", boss=2)),
      (500, fr.status(61000, 730, True, 20000, 20000, 150)),                    # Garra Sombria nv 5 (150%)
      (1000, fr.skill_damage(ME, 61000, 1750000, skill=5474, hits=1)),          # Firmamento: corpo a corpo
      (2000, fr.skill_damage(ME, 61000, 1000000, skill=46, hits=1))]            # Rajada Dupla: de longe
c = combat_of(fr.build(ME, ev)[0])
rows, total = contrib.fight(c, 61000)
got = {r["efst"]: round(r["contrib"]) for r in rows}
check(total == 2750000 and got.get(730) == 750000,
      "contribuição: a Garra Sombria vale no Firmamento (75/175) e não na Rajada Dupla -> %s" % got)
# Lex Aeterna em sequência: o jogo liga o status uma vez e só desliga no fim, mas cada uso dobra o próximo golpe
ev = [(0, fr.spawn(61000, "mob", BETEL, "Betelgeuse", boss=2)),
      (1000, fr.skill_use(OTHER, 61000, 78)), (1000, fr.status(61000, 22, True, 600000, 600000, 1)),
      (1100, fr.skill_damage(ME, 61000, 1000, skill=5473, hits=1)),
      (1300, fr.skill_use(OTHER, 61000, 78)), (1350, fr.skill_damage(ME, 61000, 3000, skill=5473, hits=1)),
      (1400, fr.skill_damage(ME, 61000, 5000, skill=5473, hits=1)),               # sem Lex: não dobra
      (1600, fr.skill_use(OTHER, 61000, 78)), (1650, fr.skill_damage(ME, 61000, 2000, skill=5473, hits=1)),
      (1650, fr.status(61000, 22, False)),
      (2000, fr.status(61000, 22, True, 600000, 600000, 1)), (2100, fr.status(61000, 22, False)),   # gasta fora da tela
      (2500, fr.skill_damage(ME, 61000, 7000, skill=5473, hits=1))]
c = combat_of(fr.build(ME, ev)[0])
rows, total = contrib.fight(c, 61000)
lex = next(r for r in rows if r["efst"] == contrib.LEX)
check(lex["hits"] == 3 and round(lex["contrib"]) == 3000 and lex["uptime"] is None,
      "Lex Aeterna: 3 usos seguidos dobram 3 golpes (metade de 1000+3000+2000); a que sumiu sem golpe visto não "
      "dobra o seguinte -> %d golpes, %s" % (lex["hits"], round(lex["contrib"])))
crows, ctotal = contrib.credit(c, 61000)
cred = {r["aid"]: r for r in crows}
check(ctotal == 18000 and round(cred[OTHER]["total"]) == 3000 and round(cred[OTHER]["via"][contrib.LEX]) == 3000
      and round(cred[ME]["own"]) == 15000 and round(sum(r["total"] for r in crows)) == 18000,
      "dano creditado: quem pôs a Lex fica com o ganho dela (3000), quem bateu com o resto; soma 100%% -> %s"
      % {k: round(v["total"]) for k, v in cred.items()})
# Lex Aeterna na linha do tempo: um ponto por Lex posta, com o golpe que ela dobrou ou por que não dobrou nada
import timeline as _tl  # noqa: E402
ev += [(3000, fr.skill_use(OTHER, 61000, 78)), (3300, fr.skill_use(OTHER, 61000, 78)),     # a 1ª não acumula
       (3400, fr.skill_damage(ME, 61000, 4000, skill=5473, hits=1)), (3700, fr.skill_use(OTHER, 61000, 78))]
c = combat_of(fr.build(ME, ev)[0])
_lx = [e for e in _tl.build(c, 61000)["events"] if e["kind"] == "lex"]
_lanes = {l["key"]: l for l in _tl.build(c, 61000)["lanes"]}
check([(e["t"], e["aid"], e["used"], e.get("target")) for e in _lx]
      == [(1000, OTHER, True, ME), (1300, OTHER, True, ME), (1600, OTHER, True, ME), (2000, None, False, None),
          (3000, OTHER, False, None), (3300, OTHER, True, ME), (3700, OTHER, False, None)]
      and "1.000 (a Lex rendeu 500)" in _lx[0]["detail"] and _lx[3]["detail"] == _tl.LEX_END["off"]
      and _lx[4]["detail"] == _tl.LEX_END["replaced"] and _lx[6]["detail"] == _tl.LEX_END["left"]
      and _lanes["lex"]["kind"] == "point" and _lanes["lex"]["on"] and len(_lanes["lex"]["items"]) == 7,
      "linha do tempo: Lex Aeterna com o golpe dobrado, a que só o status mostrou (gasta fora da tela), a que não "
      "acumulou e a que sobrou -> %s" % [(e["t"], e["used"], e["detail"]) for e in _lx])
# força de cada golpe (cor na lista, bolinhas na curva de HP): faixa pelo % do HP do chefe; o % vai nos golpes fortes
# e no golpe a golpe no chefe, e a Lex que dobrou guarda o instante e o % do golpe dobrado
_big = ev + [(4000, fr.skill_use(OTHER, 61000, 78)), (4100, fr.skill_damage(ME, 61000, 48000000, skill=5473, hits=1)),
             (4500, fr.skill_damage(ME, 61000, 4000000, skill=5473, hits=1))]
_d = _tl.build(combat_of(fr.build(ME, _big)[0]), 61000)
_hp = float(_d["hp_max"])
_st = [(e["t"], _tl.strength(e["pct"])) for e in _d["events"] if e["kind"] == "strong"]
_lxu = [e for e in _d["events"] if e["kind"] == "lex" and e["used"]]
check([_tl.strength(p) for p in (0.0049, 0.005, 0.01, 0.0101, 0.05, 0.0501)] == [0, 1, 1, 2, 2, 3]
      and _st == [(4100, 3), (4500, 1)]
      and all(e.get("pct") == e["value"] / _hp for e in _d["hit_events"]() if e["kind"] == "hit")
      and (_lxu[-1]["hit_t"], _tl.strength(_lxu[-1]["hit_pct"])) == (4100, 3)
      and all(e["hit_t"] >= e["t"] and e["hit_pct"] == 2 * e["value"] / _hp for e in _lxu),
      "força do golpe: faixas < 0,5%% | 0,5–1%% | > 1%% | > 5%% do HP; o %% nos golpes e, na Lex, o do golpe dobrado "
      "-> %s, %s" % (_st, [(e["hit_t"], round(e["hit_pct"] * 100, 4)) for e in _lxu]))

# --- visual de quem gravou (sprites do jogo) ------------------------------------
import sprites  # noqa: E402
import types  # noqa: E402


def spr_bytes(w, h, idx, colors):
    """.spr 0x200 (sem compressão) com uma imagem indexada e a paleta {índice: (r, g, b)}."""
    pal = bytearray(1024)
    for k, rgb in colors.items():
        pal[k * 4:k * 4 + 3] = bytes(rgb)
    return b"SP" + bytes((0, 2)) + struct.pack("<HHHH", 1, 0, w, h) + bytes(idx) + bytes(pal)


def act_bytes(layer_xy, anchor, delay=4.0):
    """.act 0x203 com uma ação de um quadro: uma camada (imagem 0) e uma âncora."""
    d = b"AC" + bytes((3, 2)) + struct.pack("<H", 1) + bytes(10)
    d += struct.pack("<I", 1) + bytes(32) + struct.pack("<I", 1)
    d += struct.pack("<iiii", layer_xy[0], layer_xy[1], 0, 0) + bytes((255, 255, 255, 255))
    d += struct.pack("<f", 1.0) + struct.pack("<ii", 0, 0) + struct.pack("<i", -1)
    d += struct.pack("<i", 1) + struct.pack("<iiii", 0, anchor[0], anchor[1], 0)
    return d + struct.pack("<i", 0) + struct.pack("<f", delay)


RED, GREEN, BLUE = (255, 0, 0), (0, 255, 0), (0, 0, 255)
body = sprites.Part("corpo", sprites.Sprite(spr_bytes(2, 2, [1] * 4, {1: RED})),
                    sprites.Act(act_bytes((0, -1), (0, -10))), anchored=False)
head = sprites.Part("cabeça", sprites.Sprite(spr_bytes(2, 2, [1] * 4, {1: GREEN})), sprites.Act(act_bytes((0, 0), (0, 2))))
w_, h_, px, ox, oy = sprites.compose([body, head], body, sprites.IDLE, 0, 0)
check((w_, h_, ox, oy) == (2, 13, 1, 13) and px[0][:3] == GREEN and px[12 * 2][:3] == RED and px[5 * 2][3] == 0,
      "sprite: cabeça presa na âncora do corpo (12 px acima), corpo no pé -> %s" % ((w_, h_, ox, oy),))
check(body.act.delays == [96.0] and body.act.actions[0][0][1] == [(0, -10)],
      "sprite: .act com âncora e tempo do quadro (4 unidades de 24 ms)")
blue_pal = bytes(4) + bytes(BLUE) + bytes(1020 - 3)
body2 = sprites.Part("corpo", body.spr, body.act, blue_pal, anchored=False)
px2 = sprites.compose([body2], body2, sprites.IDLE, 0, 0)[2]
check(px2[0][:3] == BLUE, "sprite: paleta de cor de roupa troca a do arquivo")
with tempfile.TemporaryDirectory() as tmp:
    gp = os.path.join(tmp, "data.grf")
    base = sprites.HUMAN + "몸통\\남\\sky_emperor_남"
    fr.build_grf(gp, {base + ".spr": spr_bytes(2, 2, [1] * 4, {1: RED}), base + ".act": act_bytes((0, -1), (0, -10)),
                      sprites.HUMAN + "머리통\\남\\22_남.spr": spr_bytes(2, 2, [1] * 4, {1: GREEN}),
                      sprites.HUMAN + "머리통\\남\\22_남.act": act_bytes((0, 0), (0, 2))})
    wd = sprites.Wardrobe(gp)
    r = wd.render(dict(job=4302, sex=1, hair=22, top=1677), sprites.WALK, 3)
    check(r is not None and r[:2] == (2, 13) and r[7] == ["top"],
          "sprite: guarda-roupa lê corpo e cabeça do .grf; chapéu sem tabela fica como faltando -> %s" % (r and r[7]))
# a cifra do .grf com tabelas dá o mesmo que a conta bit a bit (blocos ao acaso e casos de borda)
import random as _rnd  # noqa: E402
_rg = _rnd.Random(7)
_blocks = [bytes(8), b"\xff" * 8, bytes(range(8))] + [bytes(_rg.randrange(256) for _ in range(8)) for _ in range(400)]
_same = 0
for _b in _blocks:
    _x, _y = bytearray(_b), bytearray(_b)
    sprites._des_block(_x, 0)
    sprites._des_block_bits(_y, 0)
    _same += _x == _y
check(_same == len(_blocks), "grf: a cifra com tabelas é igual à bit a bit em %d de %d blocos" % (_same, len(_blocks)))
# imagem no lugar como o jogo (metade do tamanho arredondada PARA CIMA): com round() o .5 ia para o par e um quadro
# de tamanho ímpar pulava 1 pixel (o Olho do Necromante, 37 de altura, saltava a cada passo); com a metade para
# baixo, quadros de tamanhos diferentes do mesmo chapéu ficavam 1 pixel fora um do outro (o Elmo de Vesper, medido
# em 2026-12-10 nos 238 chapéus animados do jogo)
check([sprites.put_at(11, y, 53, 37)[1] - y for y in (-65, -64, -63, -62)] == [-19] * 4
      and sprites.put_at(0, 0, 4, 4) == (-2, -2) and sprites.put_at(-3, 5, 5, 3) == (-6, 3),
      "sprites: a imagem fica no mesmo lugar em relação à camada em todo quadro (metade arredondada para cima)")
_E, _A, _B = bytes(4), bytes([1, 2, 3, 255]), bytes([4, 5, 6, 9])
_im = _E + _A + _E + _E + _E + _E + _B + _E + _E * 4            # 4 x 3: um pixel em (1, 0), outro em (2, 1)
check(sprites.alpha_box(4, 3, _im) == (1, 0, 3, 2) and sprites.alpha_box(2, 2, bytes(16)) is None
      and sprites.crop_rgba(4, _im, (1, 0, 3, 2)) == _A + _E + _E + _B,
      "visuais: miniatura do chapéu recortada no que tem pixel")
# chapéus e capas animados (varredura de 2026-11-17: 371 chapéus e 16 capas): parado e sentado, os quadros vêm em 3
# grupos (cabeça de frente, esquerda, direita) que animam no ritmo da parte; andando, a parte com o mesmo número
# de quadros do corpo segue o passo dele, e a de outra quantidade anima no próprio ritmo


class _FakeAct:
    def __init__(self, counts, delay=100.0):
        self.counts, self.delays = counts, [delay] * 104

    def frames(self, act_i):
        return [([], [(0, 0)])] * self.counts.get(act_i // 8, 1)


hat24 = sprites.Part("top", None, _FakeAct({0: 24, 1: 8, 2: 24}))
hat3 = sprites.Part("top", None, _FakeAct({0: 3, 1: 8}))
hat16 = sprites.Part("top", None, _FakeAct({0: 24, 1: 16}, 200.0))
pf = sprites.part_frame
check(pf(hat24, 0, sprites.IDLE, 0, 0, 3, 250) == 2 and pf(hat24, 0, sprites.IDLE, 1, 0, 3, 250) == 10
      and pf(hat24, 0, sprites.IDLE, 2, 0, 3, 820) == 16 and pf(hat3, 0, sprites.IDLE, 1, 0, 3, 999) == 1
      and pf(hat24, 8, sprites.WALK, 0, 5, 8, 999) == 5 and pf(hat16, 8, sprites.WALK, 0, 5, 8, 650) == 3
      and pf(hat24, 16, sprites.SIT, 2, 0, 3, 100) == 17
      and sprites.own_clock(24, sprites.IDLE, 3) and not sprites.own_clock(3, sprites.IDLE, 3)
      and not sprites.own_clock(8, sprites.WALK, 8) and sprites.own_clock(16, sprites.WALK, 8)
      and sprites.own_clock(8, sprites.IDLE, 3),
      "visuais animados: parado, o chapéu de 24 quadros anima dentro do grupo da direção da cabeça (frente 0-7, "
      "esquerda 8-15, direita 16-23); o comum mostra o quadro da direção; andando, segue o passo do corpo, e o de "
      "outra quantidade de quadros anima no próprio ritmo")
check(sprites.extent([body, head], body, sprites.IDLE, 0) == (-ox, -oy, w_ - ox, h_ - oy),
      "visuais: o retângulo de todos os quadros (pés fixos na prévia) bate com o do quadro montado -> %s" % (
          sprites.extent([body, head], body, sprites.IDLE, 0),))
# o personagem montado pelo GDI+: igual ao pixel a pixel no que é opaco; no translúcido sobre o vazio a cor fica
# inteira (o pixel a pixel escurecia: o brilho do Olho do Necromante saía sujo)
import gdip as _gd  # noqa: E402
if _gd.ready():
    fast = sprites.compose_gdi([body, head], body, sprites.IDLE, 0, 0)
    ghost = sprites.Part("fantasma", body.spr, sprites.Act(act_bytes((0, -1), (0, -10))), anchored=False)
    ghost.act.frames(0)[0][0][0].color = (255, 255, 255, 128)
    slow_g = sprites.compose([ghost], ghost, sprites.IDLE, 0, 0)[2][0]
    fast_g = sprites.compose_gdi([ghost], ghost, sprites.IDLE, 0, 0)[2][:4]
    check(fast is not None and fast[:2] == (w_, h_) and fast[3:] == (ox, oy)
          and fast[2] == b"".join(bytes(p) for p in px)
          and slow_g[:3] == (128, 0, 0) and tuple(fast_g) == (255, 0, 0, 128)
          and sprites.shade(bytes([200, 100, 50, 255])) == bytes([40, 20, 10, 141])
          and sprites.whiten(bytes([0, 100, 255, 7])) == bytes([153, 193, 255, 7]),
          "visuais: o quadro do personagem pelo GDI+ é igual ao pixel a pixel no opaco e mantém a cor no translúcido "
          "-> %s %s" % (slow_g, tuple(fast_g)))
# desenho suavizado (GDI+ do Windows): os monstros maiores que a caixa ou montados com peças em escala
import gdip  # noqa: E402
if gdip.ready():
    RD, GN, BL, NO = bytes([0, 0, 255, 255]), bytes([0, 255, 0, 255]), bytes([255, 0, 0, 255]), bytes(4)   # BGRA
    im = gdip.Image(2, 2, RD + GN + BL + NO)
    check(gdip.render(2, 2, [(im, 1.0, 0.0, 0.0, 1.0, 1.0, 1.0, False)]) == RD + GN + BL + NO
          and gdip.render(2, 2, [(im, -1.0, 0.0, 0.0, 1.0, 1.0, 1.0, False)]) == GN + RD + NO + BL
          and gdip.render(2, 2, [(im, 0.0, 1.0, -1.0, 0.0, 1.0, 1.0, False)]) == BL + RD + NO + GN
          and gdip.render(4, 4, [(im, 2.0, 0.0, 0.0, 2.0, 2.0, 2.0, False)])[:16] == RD + RD + GN + GN,
          "GDI+: escala 1 copia pixel a pixel, o espelho troca as colunas, 90 graus gira no sentido do relógio e "
          "o dobro repete os pixels")
    WH, BK = bytes([255] * 4), bytes([0, 0, 0, 255])
    half = gdip.resize(4, 4, ((WH + BK) * 2 + (BK + WH) * 2) * 2, 2, 2)
    check(half is not None and all(60 < half[i] < 200 for i in (0, 4, 8, 12)) and half[3] == 255,
          "GDI+: reduzir à metade mistura os pixels em vez de jogar fora (o xadrez vira cinza) -> %s" % list(half[:8]))
    got = sprites.smooth_frames(body, body.act.frames(sprites.IDLE)[:1])
    want = sprites.compose([body], body, sprites.IDLE, 0, 0)
    check(got is not None and got[:2] == want[:2]
          and list(struct.iter_unpack("4B", gdip.swap_rb(got[2][0]))) == [tuple(p) for p in want[2]],
          "sprite: sem escala nem giro, o quadro montado pelo GDI+ é igual ao montado pixel a pixel -> %s" % (got and got[:2],))
    big = sprites.Part("grande", sprites.Sprite(spr_bytes(4, 4, [1, 0] * 8, {1: RED})), body.act, anchored=False)
    big.act.frames(0)[0][0][0].sx = big.act.frames(0)[0][0][0].sy = 0.5
    got = sprites.smooth_frames(big, big.act.frames(0)[:1])
    big.act.frames(0)[0][0][0].sx = big.act.frames(0)[0][0][0].sy = 1.0
    check(got is not None and got[:2] == (2, 2) and all(40 < got[2][0][i + 3] < 215 for i in (0, 4, 8, 12)),
          "sprite: a peça em escala 0,5 sai do tamanho certo e suavizada (colunas cheias e vazias viram meio "
          "transparentes) -> %s" % ((got and (got[:2], list(got[2][0]))),))
it = rrf.Item
worn = {1024: it(1, 31368), 256: it(2, 400242), 512: it(2, 400242), 2: it(3, 540045), 4: it(4, 480926)}
look = sprites.look_at(dict(job=4302, top=5, mid=7, low=9, robe=260), worn, {31368: 1677, 400242: 2220, 540045: 15})
check((look["top"], look["mid"], look["low"], look["robe"], look["weapon"]) == (1677, 2220, 0, 0, 540045),
      "visual no momento: visual vale mais que o normal, item sem ClassNum some -> %s" % look)
a, b, sh = it(3, 1), it(4, 2), it(5, 3)
fake = types.SimpleNamespace(equip_log=[(0, {2: a}), (5000, {2: b}), (6000, {2: b, 32: sh}), (20000, {2: b, 32: sh})])
check(an.equip_moments(fake) == [(0, []), (6000, ["Arma", "Escudo"])],
      "equipamento: trocas em sequência viram um momento só -> %s" % an.equip_moments(fake))
data, _off = fr.build(ME, [], look=dict(hair=22, top=1677, mid=1792, low=2154, robe=260, cloth_color=3), sex=0)
s_ = rrf.Session(rrf.Header(data), data)
check(s_.look.get("hair") == 22 and s_.look.get("top") == 1677 and s_.look.get("sex") == 0 and s_.look.get("job") == 4302
      and s_.player == "Tester", "sessão: visual e sexo de quem grava -> %s" % s_.look)

# --- XP exata entre gravações (o jogo guarda a XP total no início de cada uma) ---
with tempfile.TemporaryDirectory() as tmp:
    def rec(name, date, exp, gid=7001):
        data, _off = fr.build(ME, [], date=date, xp=(gid, exp, 1000000))
        with open(os.path.join(tmp, name), "wb") as f:
            f.write(data)
        return os.path.join(tmp, name)
    a = rec("a.rrf", (2026, 11, 5, 15, 24, 22), 500000)
    rec("b.rrf", (2026, 11, 5, 15, 24, 49), 500379)
    rec("c.rrf", (2026, 11, 5, 16, 0, 0), 900000)
    rec("outro.rrf", (2026, 11, 5, 15, 24, 30), 1, gid=7002)
    s_a = rrf.read_session(a)
    nxt = meter.xp_after(a, s_a)
    check(nxt and nxt["gain"] == 379 and os.path.basename(nxt["path"]) == "b.rrf" and meter.level_progress(s_a) == 0.5,
          "XP: +379 até a próxima gravação do mesmo personagem; 50%% do nível -> %s" % nxt)

# --- XP estimada dos abates e fator calibrado com a gravação seguinte --------------
import xp as xpmod  # noqa: E402
check(xpmod.penalty(255 - 246) == 135 and xpmod.penalty(44 - 240) == 10 and xpmod.penalty(0) == 100,
      "XP: penalidade de nível (rAthena / Divine Pride)")
with tempfile.TemporaryDirectory() as tmp:
    ev = []
    for i, aid in enumerate((52001, 52002, 52003)):                       # 3 abates em 10 min (trecho que calibra)
        ev += [(i * 300000, fr.spawn(aid, "mob", 1124, "Goblin")), (i * 300000 + 300, fr.skill_damage(ME, aid, 5000)),
               (i * 300000 + 400, fr.vanish(aid, 1))]
    ev += [(620000, fr.spawn(52004, "mob", 1124, "Goblin")), (620100, fr.skill_damage(OTHER, 52004, 5000)),
           (620200, fr.vanish(52004, 1))]                                  # morto por outro: sem XP
    for name, date, exp, events in (("a.rrf", (2026, 11, 5, 19, 35, 0), 1000, ev),
                                    ("b.rrf", (2026, 11, 5, 19, 45, 40), 1000 + 306, [])):
        data, _off = fr.build(ME, events, date=date, xp=(7100, exp, 10 ** 9))
        with open(os.path.join(tmp, name), "wb") as f:
            f.write(data)
    rf = meter.ReplayFile(os.path.join(tmp, "a.rrf"))
    rf.poll(max_bytes=1 << 30)
    cfg = {}
    rows, unknown = xpmod.kills(rf.combat)
    f = xpmod.calibrate(rf.combat, cfg, meter.xp_after)
    est = xpmod.estimate(rf.combat, dict(cfg, xp_mode="medido"))
    check(len(rows) == 3 and unknown == 0 and rows[0]["xp"] == 34 and f == 3.0 and round(est["xp"]) == 306
          and est["source"][0] == "medido" and est["correction"] == 3.0,
          "XP: 3 Goblins a 10%% = 102, +306 na gravação seguinte = lista ×3 medida -> %s %s" % (f, est["source"]))
    check(xpmod.factor(rf.combat, {"xp_mode": "fixo", "xp_fixed": 200})[0] == 3.0, "XP: valor fixo +200% = ×3")
    only_mvp = meter.ReplayFile(os.path.join(tmp, "a.rrf"), 15000, "mvp")
    only_mvp.poll(max_bytes=1 << 30)
    rows_mvp, _unk = xpmod.kills(only_mvp.combat)
    check(not only_mvp.combat.encounters() and not [h for h in only_mvp.combat.hits if h.out]
          and [(r["aid"], r["xp"], r["share"]) for r in rows_mvp] == [(r["aid"], r["xp"], r["share"]) for r in rows],
          "XP: com 'Contar dano em: só MVPs e bonecos' o abate de monstro comum vale XP do mesmo jeito -> %d abates"
          % len(rows_mvp))
    rows, unknown = xpmod.kills(rf.combat)
    eta, left = xpmod.time_to_level(rf.combat, {"xp_mode": "fixo", "xp_fixed": 200}, 1000.0)
    check(left == 10 ** 9 - 1000 - 306 and abs(eta - left / 1000.0 * 60000) < 1,
          "XP: tempo até o próximo nível = XP que falta ÷ XP por minuto -> %s" % xpmod.span_text(eta))
    est = xpmod.estimate(rf.combat, {"xp_bonuses": {"server": {"on": True, "pct": 100}}})
    check(round(est["xp"]) == 204 and est["source"][0] == "auto", "XP: pela lista, evento +100%% = ×2 -> %s" % est["xp"])
    check(abs(est["pct"] - 100.0 * est["xp"] / 10 ** 9) < 1e-9
          and xpmod.estimate(rf.combat, {}, (0, 30000))["kills_per_min"] is None,
          "XP: % do nível ao lado da XP; abates por minuto só com mais de 1 min")
    est = xpmod.estimate(rf.combat, {}, (0, 1200000))
    check(abs(est["kills_per_min"] - 0.15) < 1e-12 and abs(est["per_hour_pct"] - est["per_min_pct"] * 60) < 1e-12,
          "XP: 3 abates em 20 min = 0,15 por minuto; %% por hora = %% por minuto × 60 -> %s" % est["kills_per_min"])
    # gravação curta (30 s) não calibra: 30 s davam um fator 20% errado na sessão real
    short = [(i * 10000 + d, p) for i, aid in enumerate((52011, 52012, 52013)) for d, p in (
        (0, fr.spawn(aid, "mob", 1124, "Goblin")), (300, fr.skill_damage(ME, aid, 5000)), (400, fr.vanish(aid, 1)))]
    for name, date, exp, events in (("c.rrf", (2026, 11, 5, 20, 0, 0), 1000, short),
                                    ("d.rrf", (2026, 11, 5, 20, 0, 40), 1500, [])):
        data, _off = fr.build(ME, events, date=date, xp=(7100, exp, 10 ** 9))
        with open(os.path.join(tmp, name), "wb") as f:
            f.write(data)
    rc = meter.ReplayFile(os.path.join(tmp, "c.rrf"))
    rc.poll(max_bytes=1 << 30)
    check(xpmod.calibrate(rc.combat, cfg, meter.xp_after) is None and len(cfg["xp_corr"]["7100"]["samples"]) == 1,
          "XP: gravação de 30 s não entra na calibração")

    # Zerar no meio da gravação apaga os abates de antes: a XP exata do trecho ficava comparada só com os abates
    # depois do Zerar (numa gravação real, fator 3,31 em vez de 1,55, guardado como medida do mapa)
    def zerado(n_events):
        """a.rrf lido como o widget ao vivo (o arquivo crescendo), com um Zerar depois dos n primeiros eventos."""
        zp = os.path.join(tempfile.mkdtemp(dir=tmp), "a.rrf")
        full, _o = fr.build(ME, ev, date=(2026, 11, 5, 19, 35, 0), xp=(7100, 1000, 10 ** 9))
        part, _o = fr.build(ME, ev[:n_events], date=(2026, 11, 5, 19, 35, 0), xp=(7100, 1000, 10 ** 9))
        with open(zp, "wb") as fh:
            fh.write(part)
        rz = meter.ReplayFile(zp)
        rz.poll(max_bytes=1 << 30)
        xpmod.keep_level(rz.combat, {})
        rz.combat.reset()
        with open(zp, "ab") as fh:
            fh.write(full[len(part):])
        rz.poll(max_bytes=1 << 30)
        rz.combat.path = os.path.join(tmp, "a.rrf")         # a gravação seguinte (b.rrf) está na pasta do teste
        return rz.combat, full.startswith(part)
    zc, prefix = zerado(3)                                  # Zerar depois do 1º abate
    cz = {}
    p_zero, p_full = xpmod.progress(zc, {}), xpmod.progress(rf.combat, {})
    check(prefix and len(xpmod.kills(zc)[0]) == 2 and xpmod.exact_segments(zc, cz, meter.xp_after) == []
          and xpmod.calibrate(zc, cz, meter.xp_after) is None and not cz.get("xp_corr")
          and round(p_zero["xp"]) == round(p_full["xp"]) == 1102,
          "XP: Zerar no meio apaga abates: o trecho não calibra e a posição no nível não volta para trás -> %s / %s"
          % (round(p_zero["xp"]), round(p_full["xp"])))
    z0, prefix = zerado(1)                                  # Zerar antes do 1º abate: nada apagado
    check(prefix and z0.reset_t is None and xpmod.calibrate(z0, {}, meter.xp_after) == 3.0,
          "XP: Zerar sem abate apagado não atrapalha a medida")
    rb = rrf.read_session(os.path.join(tmp, "b.rrf"))
    scan_first = meter.xp_scan(tmp)
    meter._XP_SCANS[os.path.normcase(tmp)].join(10)
    check(meter.xp_scan(tmp) is True and meter.xp_scan("") is True and scan_first in (True, False)
          and meter.xp_after_soon(a, s_a) == meter.xp_after(a, s_a),
          "XP: as outras gravações da pasta são lidas num fio à parte; pronto, a consulta rápida dá o mesmo")
    before = xpmod.recordings_before(os.path.join(tmp, "b.rrf"), rb)
    check([os.path.basename(r["path"]) for r in before] == ["a.rrf"],
          "XP: comparar com a gravação anterior do mesmo personagem -> %s" % before)

# --- Aquila: dificuldade pela redução de dano e a regeneração medida pelo Sentido ------------------------------
AQ = 52400
m = an.BOSS_MODEL[21531]
# tiques de 2 s no relógio do chefe (nascido em 0): 0,18% sempre; na sobrecarga (10 s a 70 s), +0,0405% por tique já
# passado desde que ela ligou (o do instante em que liga não ganha nada a mais), até 20 tiques
w = [(10000, 70000)]
check(abs(an.model_gain(m, w, 0, 10000, 0) - 5 * 0.0018) < 1e-12
      and abs(an.model_gain(m, w, 10000, 20000, 0) - (5 * 0.0018 + 0.000405 * (1 + 2 + 3 + 4 + 5))) < 1e-12
      and abs(an.model_gain(m, w, 60000, 70000, 0) - (5 * 0.0018 + 5 * 20 * 0.000405)) < 1e-12
      and abs(an.model_gain(m, w, 70000, 72000, 0) - 0.0018) < 1e-12 and an.model_gain(m, w, 3000, 3999, 0) == 0,
      "Aquila: tiques de 2 s (0,18%%) e a rampa da sobrecarga até 20 tiques -> %s" % [
          an.model_gain(m, w, a, b, 0) for a, b in ((0, 10000), (10000, 20000), (60000, 70000))])
avg = sum(an.model_gain(m, w, 0, 100000, ph) for ph in range(0, 2000, 10)) / 200.0
check(abs(an.model_gain(m, w, 0, 100000) - avg) < 2e-4,
      "Aquila: sem o nascimento à vista, a média contínua dá o mesmo que os tiques em média -> %.5f x %.5f" % (
          an.model_gain(m, w, 0, 100000), avg))
check([an.boss_scale(m, 21531, hp) for hp in (300000000, 500000000, 600000000, 123)] == [1.0, 1.0, 2.0, 1.0],
      "Aquila: fator da regeneração por dificuldade (Econômica e Executiva como medido, Primeira Classe o dobro)")
# luta vista do nascimento, com os anúncios da sala (chegam mesmo com o chefe fora da tela) e o Sentido: 500M - 100M;
# tiques de 2 a 20 s = 10 × 0,9M + rampa (0+1+...+9) × 0,2025M = 18,1125M -> o Sentido lê 418.112.500. A quebra de
# defesa não tira nada: de 22 a 30 s mais 5 tiques (rampa 10..14) = 4,5M + 12,15M, e o golpe de 1M em 31 s
ev_room = [(0, fr.spawn(AQ, "mob", 21531, "Aquila", boss=True)), (50, fr.status(AQ, 1166, True, 0, 0, 50)),
           (500, fr.monster_info(21531, 500000000, 215)), (1000, fr.skill_damage(ME, AQ, 100000000)),
           (2000, fr.broadcast("ni0XDg")), (21100, fr.monster_info(21531, 418112500, 215)),
           (25000, fr.broadcast("my0XDg")), (25400, fr.broadcast("my0XDg")),        # quebra de defesa (repetido)
           (30000, fr.broadcast("nS0XDg")), (31000, fr.skill_damage(ME, AQ, 1000000))]
cr = combat_of(fr.build(ME, ev_room)[0])
xr = dd.Ctx(cr, AQ, None)
dr = tl.build(cr, AQ)
i_read = bisect.bisect_left([t for t, _f in dr["hp"]], 21100)
check(xr.hp == 500000000 and cr.overloads == [[2000, 30000]] and cr.def_breaks == [25000]
      and an.overload_windows(cr, xr.boss_aids, m, 0, xr.end) == [(2000, 30000)]
      and abs(dr["hp"][i_read - 1][1] - 418112500 / 5e8) < 1e-12 and dr["regen_fit"] is None
      and abs(dr["hp"][-1][1] - (418112500 + 4500000 + 12150000 - 1000000) / 5e8) < 1e-12,
      "Aquila: com o nascimento à vista a curva bate com o Sentido até a unidade, a quebra de defesa não tira vida e "
      "a leitura não muda a regeneração -> %.9f, fim %.9f" % (dr["hp"][i_read - 1][1], dr["hp"][-1][1]))
# sem anúncios (replay antigo), a sobrecarga vem da troca de sprite: a mesma curva
ev_spr = [ev for ev in ev_room if ev[0] not in (2000, 25000, 25400, 30000)] + [
    (2000, struct.pack("<HIBI", rrf.P_SPRITE, AQ, 0, 21588)), (30000, struct.pack("<HIBI", rrf.P_SPRITE, AQ, 0, 21531))]
cs = combat_of(fr.build(ME, sorted(ev_spr, key=lambda e: e[0]))[0])
xs = dd.Ctx(cs, AQ, None)
ds = tl.build(cs, AQ)
check(an.form_windows(cs, xs.boss_aids, 21588, 0, xs.end) == [(2000, 30000)]
      and an.overload_windows(cs, xs.boss_aids, m, 0, xs.end) == [(2000, 30000)]
      and abs(ds["hp"][-1][1] - dr["hp"][-1][1]) < 1e-12,
      "Aquila: sem os anúncios da sala, a sobrecarga pela troca de sprite dá a mesma curva -> %.9f" % ds["hp"][-1][1])
cm = combat_of(fr.build(ME, [(0, fr.spawn(AQ, "mob", 21531, "Aquila", boss=True)), (500, fr.skill_damage(ME, AQ, 1000)),
                             (3000, fr.broadcast("nS0XDg"))])[0])
check(cm.overloads == [[0, 3000]], "Aquila: gravação que começa com a sobrecarga ligada conta desde o começo -> %s"
      % cm.overloads)
# morreu e o modelo já fecha: 500M - 300M + 10 tiques (9M) = 209M antes do golpe de 210M -> fica o modelo
ev_ok = [(0, fr.spawn(AQ, "mob", 21531, "Aquila", boss=True)), (50, fr.status(AQ, 1166, True, 0, 0, 50)),
         (1000, fr.skill_damage(ME, AQ, 300000000)), (20500, fr.skill_damage(ME, AQ, 210000000)), (20500, fr.vanish(AQ, 1))]
dok = tl.build(combat_of(fr.build(ME, ev_ok)[0]), AQ)
before = [f for t, f in dok["hp"] if t < 20500]
check(dok["killed"] and dok["regen_fit"] is None and abs(before[-1] - 0.418) < 1e-12 and dok["hp"][-1] == (20500, 0.0),
      "Aquila morto, o modelo fecha no golpe que matou: sem ajuste -> %s %.4f" % (dok["regen_fit"], before[-1]))
# morreu antes do que o modelo diz: 200M + 16 tiques até 32 s com a rampa 0..15 (14,4M + 24,3M) - 200M - 30M + 4 tiques
# = 12,3M antes do golpe final de 10M. A regeneração da luta cai até a curva fechar no meio dele (5M antes):
# 42,3M - 7,3M = 35M -> fator 0,8274; e a curva não encosta no zero antes
ev_kill = [(0, fr.spawn(AQ, "mob", 21531, "Aquila", boss=True)), (50, fr.status(AQ, 1166, True, 0, 0, 50)),
           (1000, fr.skill_damage(ME, AQ, 300000000)), (2000, fr.broadcast("ni0XDg")), (32000, fr.broadcast("nS0XDg")),
           (33000, fr.skill_damage(ME, AQ, 200000000)), (34000, fr.skill_damage(ME, AQ, 30000000)),
           (40500, fr.skill_damage(ME, AQ, 10000000)), (40500, fr.vanish(AQ, 1))]
dk = tl.build(combat_of(fr.build(ME, ev_kill)[0]), AQ)
before = [f for t, f in dk["hp"] if t < 40500]
check(dk["killed"] and dk["hp"][-1] == (40500, 0.0) and min(before) >= tl.HP_FLOOR
      and abs(dk["regen_fit"] - 35.0 / 42.3) < 1e-4 and abs(before[-1] - 0.01) < 1e-4,
      "Aquila morto antes do modelo: a regeneração da luta é ajustada para a curva fechar (fator %.4f) -> %.2f%% antes "
      "do último golpe" % (dk["regen_fit"], before[-1] * 100))
alive = tl.build(combat_of(fr.build(ME, ev_kill[:5] + [(33000, fr.skill_damage(ME, AQ, 260000000))])[0]), AQ)
check(not alive["killed"] and alive["regen_fit"] is None and min(f for _t, f in alive["hp"]) == tl.HP_FLOOR,
      "Aquila vivo: sem ajuste (a regeneração do modelo), e a curva para no piso em vez de zerar")
# gravação começada no meio da luta: o chefe já estava na foto do começo e "aparece" de novo depois (volta do
# teleporte da quebra de defesa, 0x09fe): não é nascimento. A curva parte da última leitura do Sentido antes do 1º
# golpe, com a média contínua até ali (5 s × 0,09%/s), e não do cheio
ev_mid = [(0, fr.status(AQ, 1166, True, 0, 0, 50)), (1000, fr.monster_info(21531, 159376558, 215)),
          (5000, fr.spawn(AQ, "mob", 21531, "Aquila", boss=True)), (6000, fr.skill_damage(ME, AQ, 10000000))]
cmid = combat_of(fr.build(ME, ev_mid, entities=[(AQ, "mob", 21531, "Aquila")])[0])
dmid = tl.build(cmid, AQ)
start = 159376558 / 5e8 + 0.0045
check(an.caught_midway(cmid, AQ) and AQ not in cmid._born and cmid.spawned.get(AQ) == 5000
      and abs(dmid["hp"][0][1] - start) < 1e-12 and abs(dmid["hp"][-1][1] - (start - 0.02)) < 1e-12,
      "Aquila gravado no meio: a volta à tela não é nascimento, e a curva parte do Sentido -> %s" % dmid["hp"][:3])
# --- Juncea de Simulação: vida conhecida (ou pelo Sentido) e a cura do "Curar" com o valor do pacote -------------
JU = 52450
ev_j = [(0, fr.spawn(JU, "mob", 21533, "Juncea de Simulação", boss=True)),
        (600, fr.skill_use(0, JU, 28, 9999)),                                   # cura sem autor com ela cheia
        (1000, fr.skill_damage(ME, JU, 50000000)), (2000, fr.skill_damage(ME, JU, 50000000)),
        (3000, fr.skill_damage(ME, JU, 50000000)), (4000, fr.skill_use(JU, JU, 28, 150000000)),   # volta ao cheio
        (5000, fr.skill_damage(ME, JU, 80000000)), (6000, fr.skill_damage(ME, JU, 80000000)),
        (7000, fr.skill_damage(ME, JU, 80000000)), (7000, fr.vanish(JU, 1))]
cj = combat_of(fr.build(ME, [(500, fr.monster_info(21533, 225503800, 215))] + ev_j)[0])
xj = dd.Ctx(cj, JU, None)
dj = tl.build(cj, JU)
at4 = [f for t, f in dj["hp"] if t == 4000]
before = [f for t, f in dj["hp"] if t < 7000]
check(xj.hp == 225503800 and xj.hp_how.startswith("pelo Sentido") and cj.mob_heals == [(600, JU, 9999), (4000, JU, 150000000)]
      and at4[-1] == 1.0 and abs(before[-1] - 65503800 / 225503800.0) < 1e-12 and dj["hp"][-1] == (7000, 0.0),
      "Juncea: vida pelo Sentido com ela cheia, e a cura do Curar (valor do pacote) leva a curva de volta ao cheio -> %s"
      % [(t, round(f, 4)) for t, f in dj["hp"]])
xj2 = dd.Ctx(combat_of(fr.build(ME, ev_j)[0]), JU, None)
check(xj2.hp == 225503800 and xj2.hp_how == "da base de dados",
      "Juncea sem Sentido: a vida conhecida (225.503.800), não o dano até morrer -> %s %s" % (xj2.hp, xj2.hp_how))
ba = sorted(cs.boss_alerts.values(), key=lambda b: b["t"])
BAPHO = 52403
ev4 = [(0, fr.spawn(BAPHO, "mob", 1039, "Baphomet", boss=True)), (500, fr.skill_damage(ME, BAPHO, 1000)),
       (2000, struct.pack("<HIBI", rrf.P_SPRITE, BAPHO, 0, 1038))]
bb = sorted(combat_of(fr.build(ME, ev4)[0]).boss_alerts.values(), key=lambda b: b["t"])
check(not [b for b in ba if b["size"]] and [(b["t"], b["size"], b["prev_size"]) for b in bb] == [(2000, "M", "L")],
      "aviso de chefe: Aquila continua grande na sobrecarga (sem aviso); chefe que vira forma média avisa -> %s %s" % (
          ba, bb))
ev2 = [(0, fr.spawn(AQ, "mob", 21531, "Aquila", boss=True)), (500, fr.skill_damage(ME, AQ, 1000)),
       (1000, fr.skill_use(AQ, AQ, 167)), (3000, fr.status(AQ, 1022, True, 30000, 30000)),
       (3500, fr.status(AQ, 1022, True, 30000, 29500))]                     # o mesmo status de novo: um aviso só
cb = combat_of(fr.build(ME, ev2)[0])
ba = sorted(cb.boss_alerts.values(), key=lambda b: b["t"])
best, avoid = an.element_advice("Holy")
check([(b["element"], b["immune"]) for b in ba] == [("Holy", None), (None, "Holy")]
      and [a for a, p in best] == ["Dark", "Undead"] and avoid == [("Holy", 0)]
      and any(a[3] == "Aquila virou Sagrado" for a in cb.alerts),
      "aviso de chefe: virou Sagrado (bata com Sombrio/Maldito 125%%, evite Sagrado 0%%) e ficou imune -> %s %s" % (
          [(b["element"], b["immune"]) for b in ba], best))
PAT, MINI = 52401, 52402
ev3 = [(0, fr.spawn(PAT, "mob", 20639, "2 Zone Patrol#1")), (0, fr.spawn(MINI, "mob", 1002, "Poring", boss=1)),
       (500, fr.skill_damage(ME, PAT, 1000)), (1000, fr.skill_use(PAT, PAT, 168)), (1500, fr.skill_use(MINI, MINI, 167)),
       (2000, fr.status(PAT, 1023, True, 30000, 30000))]
cp = combat_of(fr.build(ME, ev3)[0])
check(not cp.boss_alerts and not any(a[2] == "boss" for a in cp.alerts),
      "aviso de chefe: patrulha da Aeronave (1,9M de HP) e chefe menor trocando de propriedade não avisam -> %s" % (
          cp.boss_alerts,))


def change_lanes(events, boss):
    d = tl.build(combat_of(fr.build(ME, events)[0]), boss)
    return {l["key"]: [(s, e, lab) for s, e, lab in l["items"]] for l in d["lanes"] if l["key"] in ("bossel", "bosssize")}


# simulador de visuais: catálogo pelo texto do jogo, busca sem acento e looks guardados
import visuals as vis  # noqa: E402
vtbl = {5035: {"ClassNum": 120, "identifiedDescriptionName": {1: "Um chapéu.", 2: "^777777Equipa em:^000000 Topo"}},
        2201: {"ClassNum": 12, "identifiedDescriptionName": {1: "Equipa em: Meio e baixo"}},
        20504: {"ClassNum": 14, "identifiedDescriptionName": {1: "Tipo: Visual", 2: "Equipa em: Capa"}},
        1201: {"ClassNum": 1, "identifiedDescriptionName": {1: "Equipa em: Arma"}},
        607: {"identifiedDescriptionName": {1: "Equipa em: Topo"}},
        9001: {"ClassNum": 999, "identifiedDescriptionName": {1: "Posição: Superior Peso: 0"}}}
vslots = vis.slots_of(vtbl)
vnames = {5035: "Chapéu de Poring", 2201: "Óculos Escuros", 20504: "[Visual] Asas de Cupido", 9001: "Sem Sprite"}
vcat = vis.Catalog(vslots, {i: v["ClassNum"] for i, v in vtbl.items() if "ClassNum" in v}, {120: "a", 12: "b"},
                   {14: "c"}, vnames.get)
check(vslots == {5035: "t", 2201: "ml", 20504: "r", 607: "t", 9001: "t"}      # o 607, sem ClassNum, entra na lista
      and vcat.search("top", "chapeu PORING") == [("Chapéu de Poring", 5035, 120)]   # e sai no catálogo (sem desenho)
      and vcat.search("mid") == vcat.search("low") == [("Óculos Escuros", 2201, 12)]
      and vcat.search("robe", "cupido") == [("[Visual] Asas de Cupido", 20504, 14)] and vcat.count("top") == 1
      and vcat.name_of_view("top", 120) == "Chapéu de Poring" and vcat.name_of_view("top", 7) is None,
      "visuais: posição pelo texto do item, só o que tem sprite no jogo, busca sem acento e sem maiúsculas -> %s"
      % vslots)
vlook = vis.clean({"job": 4302, "sex": 0, "hair": 0, "top": 120.0, "low": "x", "lixo": 5, "mid": True})
check(vlook["job"] == 4302 and vlook["sex"] == 0 and vlook["hair"] == 1 and vlook["top"] == 120 and vlook["low"] == 0
      and vlook["mid"] == 0 and "lixo" not in vlook
      and vis.saved_looks({"looks": {"meu": {"job": 7}, "ruim": 5}}) == {"meu": dict(vis.DEFAULT_LOOK, job=7)},
      "visuais: look guardado só com o que o programa conhece -> %s" % vlook)
# efeitos de chapéu (.str): quadro-chave de base mais o de movimento vezes os quadros, texturas e cores
import streffect as sfx  # noqa: E402
key0 = dict(frame=0, type=0, pos=(320.0, 240.0), xy=(-8.0, 8.0, 8.0, -8.0, -8.0, -8.0, 8.0, 8.0), aniframe=0.0,
            anitype=0, delay=0.0, angle=0.0, color=(255.0, 255.0, 255.0, 200.0), src=5, dst=7)
key1 = dict(key0, type=1, pos=(1.0, -2.0), xy=(0.0,) * 8, angle=4.0, color=(0.0, 0.0, 0.0, -10.0), anitype=3,
            delay=0.5)
lay = dict(tex=["a.bmp", "b.bmp", "c.bmp"], keys=[key0, key1, dict(key0, frame=20)])
st5 = sfx.state(lay, 5)
check(st5["pos"] == (325.0, 230.0) and st5["angle"] == 20.0 and st5["color"][3] == 150.0 and st5["tex"] == 2
      and sfx.state(lay, 19)["pos"] == (339.0, 202.0) and sfx.state(lay, 20) is None      # a última chave encerra
      and sfx.state(dict(tex=[], keys=[]), 3) is None
      and sfx._tex(float("nan"), 3) == 0 and sfx._tex(9.0, 3) == 2,
      "efeitos: o estado da camada num quadro (posição, giro, cor e textura andam um tanto por quadro) -> %s"
      % (st5["pos"], ))
tga = bytes([0, 0, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 0, 1, 0, 24, 0x20]) + bytes([10, 20, 30, 40, 50, 60])
rle = bytes([0, 0, 10, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 0, 1, 0, 32, 0x20]) + bytes([0x81, 1, 2, 3, 4])
check(sfx.tga_bgra(tga) == (2, 1, bytes([10, 20, 30, 255, 40, 50, 60, 255]))
      and sfx.tga_bgra(rle) == (2, 1, bytes([1, 2, 3, 4, 1, 2, 3, 4]))
      and sfx.glow(bytes([0, 0, 0, 255, 100, 200, 50, 255])) == bytes([0, 0, 0, 0, 127, 255, 63, 197])
      and sfx.tint(bytes([200, 100, 50, 255]), (128, 255, 255, 64)) == bytes([200, 100, 25, 64]),
      "efeitos: texturas .tga (cruas e comprimidas), o preto das de luz vira transparente e a cor do quadro entra")
wl, wi, wh = dict(vis.DEFAULT_LOOK), {}, {}
ch1 = vis.wear(wl, wi, wh, "mid", ("Andarilho", 900, 77), "tm")
two = (wl["top"], wl["mid"], wi["top"], sorted(wh), wh["mid"])
ch2 = vis.wear(wl, wi, wh, "mid", ("Óculos", 901, 5), "m")          # outro no meio: o de duas posições sai inteiro
after = (wl["top"], wl["mid"], dict(wh))
vis.wear(wl, wi, wh, "low", ("Triplo", 902, 9), "tml")
three = (wl["top"], wl["mid"], wl["low"], sorted(wh))
vis.wear(wl, wi, wh, "top", None)                                    # tirar de uma posição tira de todas
vis.wear(wl, wi, wh, "robe", ("Capa", 903, 4), "r")
check(two == (77, 0, 900, ["mid", "top"], (900, 77, "Andarilho")) and ch1 == {"top", "mid"}
      and after == (0, 5, {}) and "top" in ch2 and three == (9, 0, 0, ["low", "mid", "top"])
      and (wl["top"], wl["mid"], wl["low"], wl["robe"], wh) == (0, 0, 0, 4, {}) and vcat.letters == vslots,
      "visuais: o visual de duas ou três posições ocupa todas e sai de todas junto -> %s %s %s" % (two, after, three))
ON, OFF = (1, 2, 3, 255), (0, 0, 0, 0)
check(vis.tiny_icon(24, 24, [OFF] * 576) and vis.tiny_icon(24, 24, [OFF] * 240 + [ON] * 13 + [OFF] * 323)
      and not vis.tiny_icon(24, 24, [ON] * 576) and not vis.tiny_icon(10, 10, [ON] * 100)
      and vis.tiny_icon(10, 10, [ON] * 80 + [OFF] * 20),
      "visuais: ícone com a parte desenhada de até %d px num dos lados conta como minúsculo" % vis.TINY_ICON)
# Desfazer da aba Visuais: o estado de antes de cada passo vai para a pilha; passo que não muda nada não conta;
# a troca de replay recomeça sem nada para desfazer; no máximo UNDO_MAX passos
hist = vis.History()
hist.reset("a")
hist.record("b")
hist.record("b")                          # nada mudou: não conta
hist.record("c")
u1, u2, u3 = hist.undo(), hist.undo(), hist.undo()
hist.record("d")
after_undo = (hist.now, hist.past)
hist.reset("x")
for k in range(vis.UNDO_MAX + 7):
    hist.record(k)
check((u1, u2, u3) == ("b", "a", None) and after_undo == ("d", ["a"]) and len(hist.past) == vis.UNDO_MAX
      and hist.past[0] == 6 and hist.can_undo() and not vis.History().can_undo(),
      "visuais: Desfazer volta passo a passo, passo sem mudança não conta, guarda até %d -> %s %s"
      % (vis.UNDO_MAX, (u1, u2, u3), after_undo))
vfx = vis.clean({"job": 1, "effects": ["a", 5, "b", "c", "d"]})
check(vfx["effects"] == ["a", "b", "c"] and vis.clean({"effects": "x"})["effects"] == []
      and vis.STONES[25058] == "ljosalfar" and vis.STONES[25138] == vis.SHRINK
      and vis.STONES[25059] == "rl_banishing_buster" and sfx.NUDGE["ljosalfar"] == (5.5, -4.0),
      "visuais: os efeitos do look são nomes (até %d) e as pedras conhecidas apontam para o efeito" % vis.MAX_EFFECTS)
check(vis.fx_key("C_Snow_Powder") == vis.fx_key("HAT_EF_SNOW_POWDER") == "snowpowder"
      and vis.fx_key("C_Romance_Rose_TW") == vis.fx_key("c_romance_rose_tw") and vis.fx_key(None) == ""
      and vis.STONES[25225] == "red_wave" and vis.STONES[25136] == "blue_wave"
      and vis.RESOURCE_FX["C홍염의폭렬파동"] == "red_wave" and set(sfx.EXTRA) == {"red_wave", "blue_wave"},
      "visuais: o nome interno de um visual só de efeito casa com o do efeito; Raios Vermelhos e a Fúria dos Shuras "
      "usam a onda vermelha, Raios Azuis a azul")
check(vis.STONES[1002293] == "c_fh_lostwing", "visuais: a pedra Ventania é o efeito C_FH_Lostwing")
check(vis.STONES[1002585] == "digital_space" and sfx.SPRITES["digital_space"][0] == "digital_space\\digital_space"
      and sfx.SPRITES["digital_space"][2] is True and vis.fx_key("C_Digital_Space") == vis.fx_key("digital_space"),
      "visuais: Espaço Digital (a pedra e o Holograma Futurista) é um sprite de efeito, atrás do personagem")
# visuais novos (2026-12-10): o de ClassNum 0 acha o desenho pelo nome do recurso; o desenho que só existe na tabela
# do outro tipo vai com o número negativo; sem arte no data.grf fica de fora; e a ordem de chegada
_vacc = {120: "_Poring_Hat", 300: "_New_Hat", 310: "_Cape_Hat"}
_vrobe = {14: "Cupid_Wings", 20: "New_Wing", 21: "Bouquet"}
_vsl = {5035: "t", 7001: "t", 7002: "r", 7003: "r", 7004: "l", 7005: "t", 7006: "m", 31922: "t"}
_vart = {7001: "New_Hat", 7002: "new_wing", 7003: "Cape_Hat", 7004: "Bouquet", 7005: "No_Table", 7006: "New_Hat",
         31922: "poring_hat"}
_vcat = vis.Catalog(_vsl, {5035: 120}, _vacc, _vrobe, lambda i: "Item %d" % i, _vart, lambda key, view: key != "mid")
_vrows = {k: sorted((r[2], r[3]) for r in rows) for k, rows in _vcat.rows.items()}
check(_vrows == {"top": [(5035, 120), (7001, 300), (31922, 120)], "mid": [], "low": [(7004, -21)],
                 "robe": [(7002, 20), (7003, -310)]} and _vcat.no_art == [7006]
      and _vcat.items() == {5035, 7001, 7002, 7003, 7004, 31922},
      "visuais: ClassNum 0 acha o desenho pelo nome do recurso, o da tabela do outro tipo vai negativo, sem arte "
      "fica de fora -> %s %s" % (_vrows, _vcat.no_art))
_arr, _ch = vis.arrivals(_vcat.items(), None, "2026-12-17")
_arr2, _ch2 = vis.arrivals(_vcat.items() | {7009}, {"items": {str(k): v for k, v in _arr.items()}}, "2026-12-17")
_arr3, _ch3 = vis.arrivals(_vcat.items(), {"items": {str(k): v for k, v in _arr2.items()}}, "2026-12-24")
_vcat.set_arrived(_arr)
check(_ch and _arr[31922] == "2026-12-10" and _arr[5035] == "" and _ch2 and _arr2[7009] == "2026-12-17"
      and _arr2[5035] == "" and not _ch3 and _arr3 == _arr2 and _vcat.latest == "2026-12-10"
      and _vcat.is_new(31922) and not _vcat.is_new(5035)
      and [i for _n, i, _v in _vcat.search("top", newest=True)] == [31922, 7001, 5035]
      and [i for _n, i, _v in _vcat.search("top")] == [31922, 5035, 7001],
      "visuais: ordem de chegada (a semente na primeira vez, a data do jogo para o que aparece depois, os sem data "
      "do número maior para o menor) e a marca de novo só na última leva")
# visuais só de efeito: o efeito pelo nome interno (o do efeito, o do arquivo, o da pasta ou a lista dos coreanos); o
# que não tem sprite entra na grade com o "desenho" FX_VIEW + item, e o guarda-roupa não procura sprite para ele
_ftab = {"glow_of_new_year": {"file": "efst_Glow_Of_New_Year\\sun.str"}, "gearwheel": {"file": "C_Rotating_Gears\\gearwheel.str"},
         "c_ghost_effect": {"file": "efst_C_Ghost_Effect\\C_Ghost_Effect.str"}, "red_wave": {"file": "red_wave\\x.str"}}
_fart = {1: "새해의빛", 2: "C_Rotating_Gears", 3: "C_Ghost_Effect", 4: "C홍염의폭렬파동", 5: "Sem_Efeito", 6: None,
         7: "gearwheel"}
_flk = vis.fx_links([1, 2, 3, 4, 5, 6, 7], _fart, _ftab)
_fcat = vis.Catalog({1: "m", 2: "r", 3: "t", 5: "t", 5035: "t"}, {3: 300, 5035: 120}, {120: "_Poring_Hat", 300: "_Dummy"},
                    {}, lambda i: "Item %d" % i, _fart, lambda key, view: view != 300, _flk)
with tempfile.TemporaryDirectory() as tmp:
    gp = os.path.join(tmp, "data.grf")
    base = sprites.HUMAN + "몸통\\남\\sky_emperor_남"
    fr.build_grf(gp, {base + ".spr": spr_bytes(2, 2, [1] * 4, {1: RED}), base + ".act": act_bytes((0, -1), (0, -10)),
                      sprites.HUMAN + "머리통\\남\\22_남.spr": spr_bytes(2, 2, [1] * 4, {1: GREEN}),
                      sprites.HUMAN + "머리통\\남\\22_남.act": act_bytes((0, 0), (0, 2))})
    _fmiss = sprites.Wardrobe(gp).parts(dict(job=4302, sex=1, hair=22, mid=vis.FX_VIEW + 1, robe=vis.FX_VIEW + 2,
                                             top=1677), 0)[2]
check(_flk == {1: "glow_of_new_year", 2: "gearwheel", 3: "c_ghost_effect", 4: "red_wave", 7: "gearwheel"}
      and {k: [(r[2], r[3]) for r in rows] for k, rows in _fcat.rows.items()} == {
          "top": [(3, vis.FX_VIEW + 3), (5035, 120)], "mid": [(1, vis.FX_VIEW + 1)], "low": [],
          "robe": [(2, vis.FX_VIEW + 2)]}
      and _fcat.effect_of("mid", vis.FX_VIEW + 1) == "glow_of_new_year" and _fcat.effect_of("top", 120) is None
      and _fcat.effect_of("mid", 0) is None and _fcat.no_art == [] and _fcat.name_of_view("mid", vis.FX_VIEW + 1) == "Item 1"
      and sprites.FX_VIEW == vis.FX_VIEW and _fmiss == ["top"],
      "visuais só de efeito: o efeito pelo nome interno, a grade com o que não tem sprite, e o guarda-roupa sem "
      "procurar desenho para ele -> %s" % (_flk,))
# camadas como o jogo: a prioridade do chapéu (a da direção, a do visual, a da posição) e a capa por cima ou atrás
# pela tabela da classe (herdada), por ação, direção e passo
_wl = sprites.Wardrobe.__new__(sprites.Wardrobe)
_wl.prio = {50: (304, {0: -100, 1: -100, 7: -100}), 51: (401, {}), 52: (None, {2: 53})}
_wl.robe_back = {1: {4252: {0: frozenset((0,)), 1: frozenset((0,)), 7: frozenset((0,)), 10: frozenset((0, 1))}},
                 0: {}}
_wl.inherit = {4255: 4252}
_lm, _lf = dict(job=4255, sex=1), dict(job=4255, sex=0)
check([_wl.hat_priority(50, "top", 0), _wl.hat_priority(50, "top", 4), _wl.hat_priority(51, "mid", 3),
       _wl.hat_priority(52, "low", 2), _wl.hat_priority(52, "low", 0), _wl.hat_priority(99, "mid", 0),
       _wl.hat_priority(99, "robe", 5)] == [-100, 304, 401, 53, 300, 100, 400]
      and [_wl.robe_on_top(_lm, sprites.IDLE, d, 0) for d in range(8)] == [False, False, True, True, True, True,
                                                                           True, False]
      and not _wl.robe_on_top(_lm, sprites.WALK, 2, 1) and _wl.robe_on_top(_lm, sprites.WALK, 2, 3)
      and [_wl.robe_on_top(dict(job=7, sex=1), sprites.IDLE, d, 0) for d in (0, 2, 4)] == [False, True, True]
      and [_wl.robe_on_top(_lf, sprites.IDLE, d, 0) for d in (0, 2, 4)] == [False, False, True]
      and "_c_dullahan_mask" in sprites.HEADLESS,
      "visuais: a camada do chapéu pela tabela do jogo (atrás do corpo quando negativa) e a capa por cima de lado "
      "e de costas, pela tabela da classe; o Capacete de Dullahan esconde a cabeça")
# pegadas: onde cai cada marca de quem anda sem sair do lugar, o retângulo da arte e o PNG de volta
_tr = dict(stride=50.0, gap=2.0, life=500.0)
_fs = sfx.footsteps(_tr, 1600.0, 150.0, 2)
_f0 = sfx.footsteps(_tr, 0.0, 150.0, 0)
_bx = sfx.bounds(dict(layers=[dict(keys=[dict(type=0, pos=(320.0, 240.0), xy=(-30, 30, 30, -30, -40, -40, 40, 40)),
                                         dict(type=1, pos=(900.0, 0.0), xy=(0,) * 8)])]))
check(abs(sfx.stride_ms(_tr, 150.0) - 50 * 150 / 35.0) < 1e-6 and len(_fs) == 2
      and [s for _x, _y, s, _a in _fs] == [0, 1] and abs(_fs[1][0] - 35 * 100 / 150.0) < 0.01 and _fs[0][0] > 70
      and abs(_fs[1][3] - 100.0) < 0.01 and _fs[0][1] > 0 > _fs[1][1]
      and len(_f0) == 3 and all(y <= 0 for _x, y, _s, _a in _f0) and abs(_f0[-1][1]) < 1e-9
      and _bx == (270.0, 190.0, 370.0, 290.0)
      and sfx.unpng(sfx.base64.b64encode(sprites.png_rgba(2, 1, bytes((1, 2, 3, 4, 5, 6, 7, 8))))) == (
          2, 1, bytes((3, 2, 1, 4, 7, 6, 5, 8)))
      and vis.FOOT_STONES[1001907] == "dumpling" and sfx.FOOT_ANCHOR == sfx.ORIGIN,
      "pegadas: a marca nasce debaixo dos pés a cada 50 px andados, fica para trás (um pé de cada lado) e some "
      "quando a animação acaba; a trilha já começa cheia -> %s" % ([tuple(round(v, 1) for v in f) for f in _fs],))
# GIF: ida e volta exata com poucas cores (com zoom e um quadro repetido que só soma tempo), a tabela da compressão
# enchendo, e muitas cores cabendo na paleta
import gifout  # noqa: E402
_rg7 = _rnd.Random(11)


def _gif_frame(w, h, cols, pick):
    px = [bytes((c[2], c[1], c[0], 255)) for c in cols]
    return b"".join(px[pick(x, y)] for y in range(h) for x in range(w))


def _gif_rgb(frame, w, h, zoom):
    out = bytearray()
    for y in range(h):
        row = b"".join(bytes((frame[i + 2], frame[i + 1], frame[i])) * zoom for i in range(y * w * 4, (y + 1) * w * 4, 4))
        out += row * zoom
    return bytes(out)


_gc = [(_rg7.randrange(256), _rg7.randrange(256), _rg7.randrange(256)) for _ in range(40)]
_gf = [_gif_frame(20, 12, _gc, lambda x, y, k=k: (x // 3 + y // 2 + (k if 5 < x < 12 and 3 < y < 9 else 0)) % 40)
       for k in range(4)]
_gf.insert(2, _gf[1])
_gd = gifout.encode(20, 12, _gf, [40, 50, 100, 30, 70], zoom=2)
_gw, _gh, _gq, _gms = gifout.decode(_gd)
_gnc = [(_rg7.randrange(256), _rg7.randrange(256), _rg7.randrange(256)) for _ in range(200)]
_gn = [_gif_frame(96, 96, _gnc, lambda x, y: _rg7.randrange(200)) for _ in range(2)]
_gq2 = gifout.decode(gifout.encode(96, 96, _gn, [50, 50]))[2]
_gm = [_gif_frame(64, 48, [(r * 4, g * 5, (r + g) * 2) for r in range(64) for g in range(48)],
                  lambda x, y, k=k: ((x + k) % 64) * 48 + y) for k in range(2)]
_gi, _gp = gifout.quantize(_gm)
_gerr = sum(abs(_gm[0][i * 4 + 2 - c] - _gp[_gi[0][i] * 3 + c]) for i in range(64 * 48) for c in range(3)) / (64 * 48 * 3.0)
check((_gw, _gh, len(_gq), _gms) == (40, 24, 4, [40, 150, 30, 70])
      and _gq == [_gif_rgb(f, 20, 12, 2) for f in (_gf[0], _gf[1], _gf[3], _gf[4])]
      and _gq2 == [_gif_rgb(f, 96, 96, 1) for f in _gn] and max(_gi[0]) < gifout.COLORS and _gerr < 6
      and gifout.changed_box(bytes(12), bytes(5) + b"\x01" + bytes(6), 4, 3) == (1, 1, 2, 2)
      and gifout.delta(bytes((1, 2, 3, 4)), bytes((1, 9, 3, 7))) == bytes((255, 9, 255, 7)),
      "GIF: ida e volta exata (zoom 2, quadro repetido só soma tempo: %s), a tabela da compressão enchendo, e 3072 "
      "cores na paleta com erro médio de %.1f por canal" % (_gms, _gerr))
# o jogo atualizou com o programa aberto: a data do arquivo muda, e a releitura só começa quando ele para de mudar
import types as _types  # noqa: E402
import gamecache as _gcache  # noqa: E402
import gamewatch as _gwatch  # noqa: E402
with tempfile.TemporaryDirectory() as tmp:
    _gfile = os.path.join(tmp, "data.grf")
    open(_gfile, "wb").write(b"x" * 10)
    _gmark = _gcache.stamp(_gfile)
    _fresh = _gcache.stale(_gfile, _gmark)
    open(_gfile, "ab").write(b"y")
    _old = _gcache.stale(_gfile, _gmark)
    _calls = []

    class _Fake:
        loading = False
        _thread = None
        loaded_from = _gfile
        old = True

        def stale(self):
            return self.old

        def reload(self, *a):
            _calls.append(1)
    _fk = _Fake()
    _keep = (_gwatch.clientdata, _gwatch.sprites, _gwatch.xp, _gwatch._seen[0], _gwatch.VERSION)
    _gwatch.clientdata = _types.SimpleNamespace(NAMES=_fk)
    _gwatch.sprites = _types.SimpleNamespace(LOADER=_fk, MONSTERS=_fk)
    _gwatch.xp = _types.SimpleNamespace(GEAR=_fk)
    _gwatch._seen[0] = None
    try:
        _p1 = _gwatch.poll()                           # primeira vez que vê: ainda não sabe se parou de mudar
        open(_gfile, "ab").write(b"z")
        _p2 = _gwatch.poll()                           # mudou de novo entre as duas: o patch ainda grava
        _p3 = _gwatch.poll()                           # duas conferências iguais: relê tudo
        _v3 = _gwatch.VERSION - _keep[4]
        _fk.old = False
        _p4 = _gwatch.poll()
    finally:
        _gwatch.clientdata, _gwatch.sprites, _gwatch.xp, _gwatch._seen[0], _gwatch.VERSION = _keep
check(not _fresh and _old and not _gcache.stale(_gfile, None) and not _gcache.items_stale("nada.lub")
      and (_p1, _p2, _p3, _p4) == (False, False, True, False) and _v3 == 1 and len(_calls) == 4,
      "jogo atualizado com o programa aberto: o arquivo de outra data conta como mudado, e a releitura (nomes, itens, "
      "sprites e monstros) só começa com duas conferências iguais -> %s" % ((_p1, _p2, _p3, _p4),))
if gdip.ready():
    class _FakeGrf:
        def __init__(self, files):
            self.files = files

        def read(self, name):
            return self.files.get(name)

    hfx = sfx.HatEffects.__new__(sfx.HatEffects)
    hfx.grf = _FakeGrf({"x.spr": spr_bytes(2, 2, [1] * 4, {1: RED}), "x.act": act_bytes((0, -1), (0, -10))})
    built = hfx._build(dict(name="x", sprite="x", ms=120.0, behind=True))
    org = sprites.smooth_frames(body, body.act.frames(sprites.IDLE)[:1], with_origin=True)
    check(built is not None and (built["w"], built["h"], built["cx"], built["cy"]) == (2, 2, 1, 2)
          and len(built["frames"]) == 1 and built["ms"] == 120.0 and built["behind"] is True
          and org is not None and org[3:] == (1, 2)
          and hfx._build(dict(name="y", sprite="y", ms=1.0, behind=False)) is None,
          "efeitos: o efeito de sprite sai com a origem do sprite nos pés do personagem -> %s"
          % (built and (built["w"], built["h"], built["cx"], built["cy"]),))
# chão da prévia: o .gnd do jogo (texturas, superfícies e a de cima de cada quadrado)
import ground as gnd  # noqa: E402
raw_gnd = (b"GRGN" + bytes([1, 7]) + struct.pack("<iifii", 2, 1, 10.0, 2, 8) + b"a.bmp\0\0\0" + b"b.bmp\0\0\0"
           + struct.pack("<iiii", 1, 2, 2, 1) + bytes(16)
           + struct.pack("<i", 1) + struct.pack("<8fhH4B", 0, .5, 0, .5, 0, 0, .5, .5, 1, 0, 255, 255, 255, 255)
           + struct.pack("<4fiii", 0, 0, 0, 0, 0, -1, -1) + struct.pack("<4fiii", 0, 0, 0, 0, -1, -1, -1))
pg = gnd.parse(raw_gnd)
check(pg["w"] == 2 and pg["h"] == 1 and pg["textures"] == ["a.bmp", "b.bmp"] and pg["top"] == [0, -1]
      and pg["tiles"] == [((0.0, 0.5, 0.0, 0.5), (0.0, 0.0, 0.5, 0.5), 1)]
      and vis.STONES[25224] == vis.PALE and vis.STONES[25177] == vis.SHADOW,
      "chão: o terreno do mapa (.gnd) é lido com as texturas, o recorte de cada quadrado e o que fica por cima")
try:
    gnd.parse(raw_gnd[:-5])
    _cut = "leu"
except ValueError:
    _cut = "recusou"
check(_cut == "recusou", "chão: .gnd cortado no meio é recusado (o chão fica de fora em vez de sair torto)")
# índice do .grf: os nomes das pastas pedidas sem diferença de maiúsculas, a pasta que está dentro de outra pedida
# não conta duas vezes, e read() desempacota a entrada guardada em bytes crus
with tempfile.TemporaryDirectory() as tmp:
    gp = os.path.join(tmp, "data.grf")
    fr.build_grf(gp, {"Data\\Texture\\Effect\\Brilho.BMP": b"luz", "data\\texture\\chao.bmp": b"terra",
                      "data\\sprite\\x.spr": b"sprite", "data\\prontera.gnd": b"mapa"})
    _g = sprites.Grf(gp, prefixes=("data\\texture\\effect\\", "data\\texture\\", "data\\prontera.gnd"))
    _gv = sprites.Grf(gp, prefixes=gnd.PREFIXES + sfx.PREFIXES)
    check(sorted(_g.index) == [b"data\\prontera.gnd", b"data\\texture\\chao.bmp", b"data\\texture\\effect\\brilho.bmp"]
          and _g.read("DATA\\texture\\effect\\brilho.bmp") == b"luz" and _g.read("data\\prontera.gnd") == b"mapa"
          and _g.read("data\\sprite\\x.spr") is None and _g.folders == [b"data\\texture\\", b"data\\prontera.gnd"]
          and _g.covers((sfx.EFF, sprites.ITEM_ICON)) and not _g.covers((sprites.HUMAN,))
          and gnd.Ground(gp, _gv).grf is _gv and gnd.Ground(gp, _g).grf is not _g
          and gnd.Ground(gp, _gv).places() == [gnd.PLACES[0]],
          "grf: índice das pastas pedidas (maiúsculas não importam, pasta dentro de outra é coberta); o chão usa um "
          "índice já aberto só se ele cobre todas as pastas dele -> %s" % sorted(_g.index))


def bmp_bytes(w, h, bpp, pixels, palette=(), top_down=False):
    """.bmp de 8 bits (pixels = índices na paleta [(r, g, b)]) ou de 24 bits (pixels = (r, g, b)), listados de cima
    para baixo; o arquivo guarda as linhas de baixo para cima (a não ser top_down), cada uma em múltiplo de 4 bytes."""
    stride = ((w * bpp + 31) // 32) * 4
    rows = []
    for y in range(h):
        row = pixels[y * w:(y + 1) * w]
        line = bytes(row) if bpp == 8 else b"".join(bytes((b, g, r)) for r, g, b in row)
        rows.append(line.ljust(stride, b"\0"))
    if not top_down:
        rows.reverse()
    pal = b"".join(bytes((b, g, r, 0)) for r, g, b in palette)
    off = 54 + len(pal)
    return (b"BM" + struct.pack("<IHHI", off + stride * h, 0, 0, off)
            + struct.pack("<IiiHHIIiiII", 40, w, -h if top_down else h, 1, bpp, 0, stride * h, 0, 0, len(palette), 0)
            + pal + b"".join(rows))


def bmp_reference(data):
    """O BGRA pela leitura pixel a pixel (sprites.bmp_rgba), a conta que a textura do chão usava antes."""
    w, h, px = sprites.bmp_rgba(data)
    return w, h, b"".join(bytes((p[2], p[1], p[0], p[3])) for p in px)


# magenta é transparente: vermelho e azul acima de 240 e verde abaixo de 16 (240 e 16 já não contam)
_pal = [(255, 0, 255), (10, 20, 30), (241, 15, 241), (240, 0, 255), (255, 16, 255)]
_rg2 = _rnd.Random(11)
_bmps = [bmp_bytes(3, 2, 8, [0, 1, 2, 3, 4, 1], _pal), bmp_bytes(3, 2, 8, [4, 3, 2, 1, 0, 0], _pal, top_down=True),
         bmp_bytes(3, 2, 24, _pal + [(1, 2, 3)]), bmp_bytes(5, 3, 24, [tuple(_rg2.choice((0, 15, 16, 240, 241, 255))
                                                                       for _ in range(3)) for _ in range(15)]),
         bmp_bytes(2, 2, 24, _pal[:4], top_down=True)]
_got = [sfx.bmp_bgra(b) for b in _bmps]
check(all(g == bmp_reference(b) for g, b in zip(_got, _bmps)) and _got[0][2][:8] == bytes((255, 0, 255, 0, 30, 20, 10, 255))
      and [_got[2][2][i * 4 + 3] for i in range(6)] == [0, 255, 0, 255, 255, 255],
      "efeitos/chão: textura .bmp de 8 e 24 bits lida em bloco igual à leitura pixel a pixel (magenta transparente, "
      "linhas de baixo para cima ou de cima para baixo, largura ímpar)")
# Betelgeuse: a pontuação da dificuldade anunciada na sala; 925 = HP selado
bet = [(0, fr.broadcast("gQdADQ", 925)), (4000, fr.spawn(60001, "mob", BETEL, "Betelgeuse", boss=2)),
       (5000, fr.skill_damage(ME, 60001, 3000))]
cbp = combat_of(fr.build(ME, bet)[0])
hp925 = an.boss_hp(cbp, 60001, 3000, False)
cb4 = combat_of(fr.build(ME, [(0, fr.broadcast("gQdADQ", 400))] + bet[1:])[0])
check(cbp.boss_points == [(0, 925)] and an.boss_points(cbp, 60001) == 925 and hp925[0] == 500000000
      and hp925[1] == "Selado" and an.boss_points(cb4, 60001) == 400 and an.boss_hp(cb4, 60001, 3000, False)[0] == 800000000,
      "Betelgeuse: 925 pontos anunciados = HP selado (500M); 400 pontos não diz o HP (segue o nível de costume) -> %s"
      % (hp925[:2],))
# 675 = Saúde e Defesa seladas e o resto no máximo, para matar com um golpe só (RagnarokReplay_0116: o Firmamento
# de 1,32B matou em 6 s): o golpe é quase todo sobra e não pode puxar o HP para o Nível 3
cb675 = combat_of(fr.build(ME, [(0, fr.broadcast("gQdADQ", 675))] + bet[1:])[0])
hp675 = an.boss_hp(cb675, 60001, 1318760549, True, 6168)
check(hp675[:2] == (500000000, "Selado") and "675" in hp675[2],
      "Betelgeuse: 675 pontos anunciados = HP selado (500M), mesmo morto com um golpe só de 1,32B -> %s" % (hp675,))
# linha do tempo: faixas "Propriedade" e "Tamanho" do chefe só nas lutas em que ele troca
ev5 = [(0, fr.spawn(AQ, "mob", 21531, "Aquila", boss=True)), (500, fr.skill_damage(ME, AQ, 1000)),
       (2000, struct.pack("<HIBI", rrf.P_SPRITE, AQ, 0, 21588)),                           # sobrecarga
       (6000, fr.skill_use(AQ, AQ, 168)), (6010, struct.pack("<HIBI", rrf.P_SPRITE, AQ, 0, 21531)),
       (9000, fr.skill_damage(ME, AQ, 1000))]
got = change_lanes(ev5, AQ)
check(list(got) == ["bossel"] and [(s, lab) for s, _e, lab in got["bossel"]][1:] == [(2000, "Neutro 1"), (6010, "Sombrio")]
      and got["bossel"][0][2] == "Neutro 3" and got["bossel"][0][1] == 2000,
      "linha do tempo: propriedade do chefe por trecho; a troca junto com a volta da forma vale na forma nova -> %s"
      % got)
got = change_lanes(ev4 + [(4000, fr.skill_damage(ME, BAPHO, 1000))], BAPHO)
check(list(got) == ["bosssize"] and [(s, lab) for s, _e, lab in got["bosssize"]][1:] == [(2000, "médio")]
      and got["bosssize"][0][2] == "grande",
      "linha do tempo: tamanho do chefe por trecho quando a forma nova tem outro tamanho -> %s" % got)
check(change_lanes([(0, fr.spawn(AQ, "mob", 21531, "Aquila", boss=True)), (500, fr.skill_damage(ME, AQ, 1000)),
                    (3000, fr.skill_damage(ME, AQ, 1000))], AQ) == {},
      "linha do tempo: sem troca de propriedade nem de tamanho, nenhuma das duas faixas aparece")

# --- subida de nível no meio da gravação: ponto exato, correção na hora e a XP do nível novo pela tabela ---
check(xpmod.table_need(4302, 244) == 99691521069 and xpmod.table_need(4302, 248) == 220850071960
      and xpmod.table_need(4302, 250) is None and xpmod.table_need(4060, 244) is None,
      "XP: tabela das classes 4 do LATAM (×1,22 por nível; conferida com os replays)")
ev = []
for i, aid in enumerate((52201, 52202, 52203, 52204, 52205)):
    ev += [(i * 60000, fr.spawn(aid, "mob", 1124, "Goblin")), (i * 60000 + 300, fr.skill_damage(ME, aid, 5000)),
           (i * 60000 + 400, fr.vanish(aid, 1))]
    if i == 2:
        ev.append((i * 60000 + 500, fr.hp(241, rrf.SP_BASELEVEL)))      # subiu do 240 para o 241
data, _off = fr.build(ME, ev, xp=(7200, 1000 - 204, 1000))               # faltavam 204 de XP no nível 240
cl = combat_of(data)
cfg_l = {"xp_mode": "medido"}
sc = xpmod.session_correction(cl, cfg_l)
pr = xpmod.progress(cl, cfg_l)
check(cl.level_ups and cl.level_ups[0][1] == 241 and sc and abs(sc[0] - 2.0) < 1e-9 and pr["level"] == 241
      and pr["need"] == xpmod.table_need(4302, 241) and abs(pr["xp"] - 2 * 68) < 1e-6,
      "XP: subida de nível = ponto exato (3 Goblins = 102 pela lista, faltavam 204 -> ×2); depois dela conta do zero "
      "no 241 -> %s %s" % (sc, pr and (pr["level"], round(pr["xp"]))))
# XP do nível: a que o jogo mandou (no começo desta gravação ou de outra da mesma classe) vale mais que a tabela
seen = {"xp_levels": {"4302": {"240": 777, "241": 12345}}}
got = (xpmod.need(cl, seen, 240), xpmod.need(cl, seen, 241), xpmod.need(cl, {}, 241),
       xpmod.need(cl, {"xp_levels": {"4302": {"241": 999999999}}}, 241))
check(got == (1000, 12345, xpmod.table_need(4302, 241), xpmod.table_need(4302, 241)),
      "XP: a XP do nível que o jogo mandou em outra gravação vale mais que a tabela; a desta gravação vale mais que "
      "todas; o 999999999 do nível máximo não conta -> %s" % (got,))
# penalidade do rAthena: monstro 16+ níveis acima rende 40% (Petite: 1.086 × 40% = 434, como nos bancos de dados)
check(xpmod.penalty(16) == 40 and xpmod.penalty(28) == 40 and xpmod.penalty(15) == 115 and xpmod.penalty(10) == 140,
      "XP: monstro 16 ou mais níveis acima rende 40%")
# o jogo reaproveita o AID (depois de trocar de mapa, outro monstro qualquer): o abate é do monstro que tinha o
# número na hora da morte, e o dano conta só naquela vida
er = [(0, fr.spawn(OTHER, "pc", 4252, "Outro")), (0, fr.spawn(52601, "mob", 1127, "Hode")),
      (300, fr.skill_damage(OTHER, 52601, 5000)), (400, fr.skill_damage(ME, 52601, 5000)), (500, fr.vanish(52601, 1)),
      (5000, fr.spawn(52601, "mob", 1155, "Petite")), (5300, fr.skill_damage(ME, 52601, 5000)),
      (5400, fr.vanish(52601, 1))]
cr = combat_of(fr.build(ME, er, xp=(7204, 0, 10 ** 12))[0])
rr = [(r["mob"], round(r["share"], 3), r["name"]) for r in xpmod.kills(cr)[0]]
check(rr == [(1127, 0.525, meter.monster_name(1127) or "Monstro 1127"), (1155, 1.0, cr.name_of(52601))],
      "XP: AID reaproveitado — o 1º abate é do Hode (a parte dele, 50%%, com o bônus de 2 atacantes: ×1,05), o 2º do "
      "Petite (100%%, só a vida dele) "
      "-> %s" % rr)
# só divide a XP quem bateu no monstro há pouco (3 s antes da morte): o monstro que outro jogador acertou e largou
# rende a XP inteira; o que quem grava acertou e largou, e outro matou depois, não rende nada para ele
_stale = [(0, fr.spawn(OTHER, "pc", 4252, "Outro")), (0, fr.spawn(52611, "mob", 1127, "Hode")),
          (0, fr.spawn(52612, "mob", 1127, "Hode")), (0, fr.spawn(52613, "mob", 1127, "Hode")),
          (300, fr.skill_damage(OTHER, 52611, 6000)), (20000, fr.skill_damage(ME, 52611, 4000)),
          (20100, fr.vanish(52611, 1)),
          (21000, fr.skill_damage(ME, 52612, 6000)), (40000, fr.skill_damage(OTHER, 52612, 4000)),
          (40100, fr.vanish(52612, 1)),
          (41000, fr.skill_damage(OTHER, 52613, 6000)), (43500, fr.skill_damage(ME, 52613, 4000)),
          (43600, fr.vanish(52613, 1))]
_ks = [(r["aid"], round(r["share"], 3), r["attackers"]) for r in xpmod.kills(combat_of(fr.build(
    ME, _stale, xp=(7204, 0, 10 ** 12))[0]))[0]]
check(_ks == [(52611, 1.0, 1), (52613, 0.42, 2)],
      "XP: o monstro que outro acertou 20 s antes rende a XP inteira; o que quem grava largou e outro matou, nada; "
      "com os dois batendo nos últimos 3 s, a parte do dano × 1,05 (40%% × 1,05) -> %s" % _ks)
# a entrega que sobe o nível (mesmo instante da subida) é do nível que fechou: não conta de novo no nível novo
eu = []
for i, aid in enumerate((52211, 52212, 52213)):
    eu += [(i * 60000, fr.spawn(aid, "mob", 1124, "Goblin")), (i * 60000 + 300, fr.skill_damage(ME, aid, 5000)),
           (i * 60000 + 400, fr.vanish(aid, 1))]
eu += [(150000, fr.quest_done(3477)), (150000, fr.hp(241, rrf.SP_BASELEVEL)), (170000, fr.quest_done(4244))]
cu = combat_of(fr.build(ME, eu, xp=(7201, 0, 10 ** 6))[0])
pu = xpmod.progress(cu, {})
cfg_u = {"xp_mode": "lista"}
xpmod.learn_quests(cu, cfg_u, [(0, 150000, 10 ** 6, "0")])
cu2 = combat_of(fr.build(ME, eu[:9] + [(150000, fr.quest_done(4245)), (150000, fr.hp(241, rrf.SP_BASELEVEL))],
                         xp=(7201, 0, 10 ** 6))[0])
check(pu["level"] == 241 and pu["xp"] == 0 and xpmod.quests_uncounted(cu, {}) == 1
      and xpmod.quests_uncounted(cu2, {}) == 0 and xpmod.quest_in(cu, 0, 150000) and xpmod.quest_in(cu, 150000, 160000)
      and "xp_quests" not in cfg_u,
      "missões: a entrega que subiu o nível conta no nível que fechou e não no novo (nem avisa nele); os dois trechos "
      "em volta saem da calibração e do aprendizado (a sobra não aparece) -> %s" % (pu and round(pu["xp"]),))
# nível em que um abate vale 10%+ do nível (a sobra do abate que subiu passa sem aparecer): fora da medição, ele e
# o seguinte
el2 = []
for i, aid in enumerate((52221, 52222, 52223, 52224)):
    el2 += [(i * 60000, fr.spawn(aid, "mob", 1124, "Goblin")), (i * 60000 + 300, fr.skill_damage(ME, aid, 5000)),
            (i * 60000 + 400, fr.vanish(aid, 1))]
el2 += [(100000, fr.hp(241, rrf.SP_BASELEVEL)), (200000, fr.hp(242, rrf.SP_BASELEVEL))]
ce = combat_of(fr.build(ME, el2, xp=(7202, 0, 200))[0])         # nível 240 de 200 de XP: um Goblin (34) vale 17%
check(xpmod.level_segments(ce, {}) == [] and len(xpmod.level_segments(cl, {})) == 1,
      "XP: nível em que um abate vale 10% ou mais dele fica fora da medição, e o seguinte também")
# aprender missões entregues juntas (o total dividido, valendo só quando vêm juntas) e num trecho sem abates
eb = [(1000, fr.quest_done(4246)), (2000, fr.quest_done(4247)), (5000, fr.quest_done(4246))]
cb2 = combat_of(fr.build(ME, eb, xp=(7203, 0, 10 ** 12))[0])
cfg_b = {"xp_mode": "lista"}
xpmod.learn_quests(cb2, cfg_b, [(0, 3000, 1000, "0")])
both = json.loads(json.dumps(cfg_b["xp_quests"]))
alone = xpmod.quest_rows(cb2, cfg_b, (4000, 6000))
together = [r["xp"] for r in xpmod.quest_rows(cb2, cfg_b, (0, 3000))]
xpmod.learn_quests(cb2, cfg_b, [(4000, 6000, 640, "fim")])
obs_b = [(o["quest"], o["base"], o.get("with")) for o in cfg_b["xp_learn"]["quests"]]
check(both == {"4246": {"base": 500, "level": 240, "mult": 1.0, "rule": 2, "with": [4247]},
               "4247": {"base": 500, "level": 240, "mult": 1.0, "rule": 2, "with": [4246]}}
      and alone[0]["xp"] is None and together == [500, 500]
      and cfg_b["xp_quests"]["4246"] == {"base": 640, "level": 240, "mult": 1.0, "rule": 2}
      and cfg_b["xp_quests"]["4247"]["with"] == [4246]
      and obs_b == [(4246, 500, [4247]), (4247, 500, [4246]), (4246, 640, None)]
      and all(o["date"] == "2026-10-22" and o["src"].startswith("#") for o in cfg_b["xp_learn"]["quests"]),
      "missões: duas entregues juntas dividem o total e só valem juntas; sozinha num trecho sem abates (gravar, "
      "entregar e gravar de novo) a recompensa sai exata; cada medida fica anotada no registro de aprendizado -> "
      "%s %s" % (both, obs_b))
# a mesma missão entregue mais de uma vez no trecho (a Água Mineral renova a espera): cada entrega rende inteira
ea = [(1000, fr.quest_done(3477)), (2000, fr.quest_done(3477)), (5000, fr.quest_done(4248)),
      (6000, fr.quest_done(4248))]
ca = combat_of(fr.build(ME, ea, xp=(7205, 0, 10 ** 12))[0])
cfg_a = {"xp_mode": "lista"}
xpmod.learn_quests(ca, cfg_a, [(0, 3000, 2 * 148560 * 1.5, "0"), (4000, 7000, 2 * 1000, "1")])
got = {k: (v["base"], v.get("with")) for k, v in cfg_a["xp_quests"].items()}
check(got == {"3477": (222840, None), "4248": (1000, None)} and len(xpmod.quest_rows(ca, cfg_a, (0, 3000))) == 2,
      "missões: a mesma missão entregue duas vezes no trecho conta nas duas (renovada com Água Mineral) -> %s" % got)
# Zerar depois de um nível que fechou com missão entregue: os abates de antes somem e a missão "aprendia" o nível
# inteiro (1.10.0: um jogador via "já subiu" logo depois de cada entrega dela nas gravações seguintes)
ez = []
for i, aid in enumerate(range(52241, 52243)):                    # 2 Goblins: 68 dos 400 do nível
    ez += [(i * 20000, fr.spawn(aid, "mob", 1124, "Goblin")), (i * 20000 + 300, fr.skill_damage(ME, aid, 5000)),
           (i * 20000 + 400, fr.vanish(aid, 1))]
ez += [(100000, fr.quest_done(4249)), (150000, fr.hp(241, rrf.SP_BASELEVEL))]
ez += [(200000 + i * 5000 + d, p) for i, aid in enumerate((52249, 52250)) for d, p in (
    (0, fr.spawn(aid, "mob", 1124, "Goblin")), (300, fr.skill_damage(ME, aid, 5000)), (400, fr.vanish(aid, 1)))]
with tempfile.TemporaryDirectory() as tmpz:
    zp = os.path.join(tmpz, "z.rrf")
    full_z, _o = fr.build(ME, ez, xp=(7206, 0, 400))
    part_z, _o = fr.build(ME, [e for e in ez if e[0] < 180000], xp=(7206, 0, 400))
    with open(zp, "wb") as fh:
        fh.write(part_z)
    rz = meter.ReplayFile(zp)
    rz.poll(max_bytes=1 << 30)
    cfg_z = {"xp_mode": "auto"}
    xpmod.keep_level(rz.combat, cfg_z)
    rz.combat.reset()                                             # Zerar já no nível 241
    with open(zp, "ab") as fh:
        fh.write(full_z[len(part_z):])
    rz.poll(max_bytes=1 << 30)
    xpmod.calibrate(rz.combat, cfg_z, meter.xp_after)
    cn = combat_of(full_z)                                        # a mesma gravação sem o Zerar
    cn.path = zp
    cfg_n = {"xp_mode": "auto"}
    xpmod.calibrate(cn, cfg_n, meter.xp_after)
    learned_n = ((cfg_n.get("xp_quests") or {}).get("4249") or {}).get("base")
check(full_z.startswith(part_z) and "xp_quests" not in cfg_z and learned_n == 332,
      "missões: Zerar depois de um nível fechado com missão não ensina a missão (os abates dele sumiram e ela ficava "
      "valendo o nível inteiro: 'já subiu' a cada entrega) -> sem o Zerar ela vale %s" % learned_n)
# a recompensa que é a XP do nível inteiro (o que a 1.10.0 aprendia depois do Zerar) não vale nem é aprendida
need_240 = xpmod.table_need(4302, 240)
cw2 = combat_of(fr.build(ME, [(100000, fr.quest_done(4249)), (150000, fr.hp(241, rrf.SP_BASELEVEL))],
                         xp=(7207, 0, need_240))[0])
cfg_w = {"xp_mode": "lista"}
xpmod.learn_quests(cw2, cfg_w, [(0, 150000, need_240, "0")])
bad = {"xp_quests": {"3477": {"base": 672904, "level": 94, "mult": 2.0, "rule": 2}}}   # Mestre Ferreiro 94, duas entregas
good = {"xp_quests": {"3477": {"base": 253420, "level": 92, "mult": 2.0, "rule": 2}}}
# ao vivo, na subida de nível, a missão do nível que fechou já é aprendida (sem esperar a gravação seguinte); cada
# nível uma vez, e a calibração depois troca a anotação em vez de repetir
eq = []
for i, aid in enumerate(range(52251, 52253)):                    # 2 Goblins: 68 dos 400 do nível
    eq += [(i * 20000, fr.spawn(aid, "mob", 1124, "Goblin")), (i * 20000 + 300, fr.skill_damage(ME, aid, 5000)),
           (i * 20000 + 400, fr.vanish(aid, 1))]
eq += [(100000, fr.quest_done(4250)), (150000, fr.hp(241, rrf.SP_BASELEVEL))]
cq = combat_of(fr.build(ME, eq, xp=(7208, 0, 400))[0])
cq.path = os.path.join("x", "q.rrf")
cfg_l = {"xp_mode": "auto"}
first_l, again_l = xpmod.learn_levels(cq, cfg_l), xpmod.learn_levels(cq, cfg_l)
learned_l = dict(cfg_l.get("xp_quests") or {})
xpmod.calibrate(cq, cfg_l, None)
check(first_l and not again_l and learned_l.get("4250", {}).get("base") == 332 and cq.quests_learned_upto == 150000
      and cfg_l["xp_quests"]["4250"]["base"] == 332 and [o["src"] for o in cfg_l["xp_learn"]["quests"]] == ["q.rrf#0"],
      "missões: na subida de nível a missão do nível que fechou já é aprendida, uma vez só; a calibração da gravação "
      "depois confere e troca a anotação -> %s" % learned_l)
eb2 = []
for i, aid in enumerate(range(52261, 52269)):                    # nível 240: 8 Goblins (272) e uma missão (128)
    eb2 += [(i * 20000, fr.spawn(aid, "mob", 1124, "Goblin")), (i * 20000 + 300, fr.skill_damage(ME, aid, 5000)),
            (i * 20000 + 400, fr.vanish(aid, 1))]
eb2 += [(100000, fr.quest_done(4251)), (150000, fr.hp(241, rrf.SP_BASELEVEL))]
cblind = combat_of(fr.build(ME, eb2, xp=(7212, 0, 400))[0])
cblind.path = os.path.join("x", "cego.rrf")
cfg_blind = {"xp_mode": "auto"}
xpmod.learn_levels(cblind, cfg_blind)
ec = []
for i, aid in enumerate(range(52271, 52283)):                    # nível 240 sem missão: 12 Goblins = 408, a medida
    ec += [(i * 10000, fr.spawn(aid, "mob", 1124, "Goblin")), (i * 10000 + 300, fr.skill_damage(ME, aid, 5000)),
           (i * 10000 + 400, fr.vanish(aid, 1))]
ec += [(150000, fr.hp(241, rrf.SP_BASELEVEL))]
for i, aid in enumerate(range(52291, 52303)):                    # nível 241: 12 Goblins (408) e uma missão (192)
    ec += [(200000 + i * 10000, fr.spawn(aid, "mob", 1124, "Goblin")),
           (200000 + i * 10000 + 300, fr.skill_damage(ME, aid, 5000)), (200000 + i * 10000 + 400, fr.vanish(aid, 1))]
ec += [(330000, fr.quest_done(4252)), (350000, fr.hp(242, rrf.SP_BASELEVEL))]
cmeas = combat_of(fr.build(ME, ec, xp=(7213, 0, 408))[0])
cmeas.path = os.path.join("x", "medido.rrf")
cfg_meas = {"xp_mode": "auto", "xp_levels": {"4302": {"241": 600}}}
xpmod.learn_levels(cmeas, cfg_meas)
check("xp_quests" not in cfg_blind and (cfg_meas.get("xp_quests") or {}).get("4252", {}).get("base") == 192,
      "missões: sem medida exata dos abates (evento desmarcado, todo nível com missão) a missão que pesa 32%% do nível "
      "não é aprendida (o erro da lista iria para ela); com um nível sem missão medido antes, é -> %s / %s"
      % (cfg_blind.get("xp_quests"), cfg_meas.get("xp_quests")))
check("xp_quests" not in cfg_w and xpmod.quest_base(3477, bad) == 148560 and xpmod.quest_base(3477, good) == 253420,
      "missões: recompensa aprendida que é a XP do nível inteiro (ou metade, com duas entregas) não vale e não é "
      "aprendida: a tabela volta a valer até a próxima medida -> %s / %s" % (xpmod.quest_base(3477, bad),
                                                                         cfg_w.get("xp_quests")))

# o ritmo do "Até o próximo nível" conta só o tempo caçando: uma pausa de 5 min no meio da janela sai da conta; numa
# caça lenta (um abate por minuto), o intervalo normal entre abates não é pausa
ep = []
for i in list(range(0, 25)) + list(range(54, 67)):                        # um abate a cada 10 s, pausa de 5 min
    aid = 53000 + i
    ep += [(i * 10000, fr.spawn(aid, "mob", 1124, "Goblin")), (i * 10000 + 300, fr.skill_damage(ME, aid, 5000)),
           (i * 10000 + 400, fr.vanish(aid, 1))]
cp = combat_of(fr.build(ME, ep, xp=(7209, 0, 10 ** 9))[0])
rp = xpmod.recent_range(cp, {})
pace_p = xpmod.recent_pace(cp, {})
es = []
for i in range(13):                                                       # um abate por minuto, 12 min
    aid = 53100 + i
    es += [(i * 60000, fr.spawn(aid, "mob", 1124, "Goblin")), (i * 60000 + 300, fr.skill_damage(ME, aid, 5000)),
           (i * 60000 + 400, fr.vanish(aid, 1))]
cs = combat_of(fr.build(ME, es, xp=(7210, 0, 10 ** 9))[0])
rs = xpmod.recent_range(cs, {})
check(rp == (60400, 660400) and xpmod.active_ms(cp, rp) == 330000 and abs(pace_p - 32 * 34 * 60000 / 330000.0) < 1e-6
      and rs is not None and xpmod.active_ms(cs, rs) == rs[1] - rs[0],
      "XP: o ritmo até o próximo nível conta só o tempo caçando (pausa de 5 min fora); numa caça lenta nada sai -> "
      "%s/min" % (pace_p and round(pace_p, 1)))
# resumo da sessão: as linhas escolhidas, com as contas do widget (subida de nível, abates, mortes, duração)
import cards  # noqa: E402
import session  # noqa: E402
cards._FX["items"] = dict(cards.ITEM_FX)      # os testes não leem nem gravam o que este PC aprendeu dos consumíveis
cards._save_fx = lambda fx: None
cs_ = combat_of(fr.build(ME, ep + [(670000, fr.hp(241, rrf.SP_BASELEVEL))], xp=(7211, 0, 10 ** 9))[0])
lines_s = [t for t, _col in session.lines(cs_, {"session_fields": ["duration", "levels", "kills", "deaths", "bosses",
                                                                    "favs"]})]
check(lines_s[0].startswith("Gravação de 11:10") and "Subiu de nível: 240 → 241" in lines_s
      and any(t.startswith("Abates: 38") for t in lines_s) and "Mortes: nenhuma" in lines_s
      and not any(t.startswith(("Chefes", "Favoritos")) for t in lines_s)
      and set(session.chosen({})) == set(session.DEFAULT) and len(session.sample_lines({})) == len(session.DEFAULT),
      "resumo da sessão: só as informações escolhidas que têm o que dizer (sem chefe nem favorito, a linha some) -> %s"
      % lines_s)
check(cards.parse_secs("45") == 45 and cards.parse_secs("1:30") == 90 and cards.parse_secs("90 s") == 90
      and cards.parse_secs("2,5") == 2 and cards.parse_secs("x") is None and cards.parse_secs("9999", 1, 600) == 600,
      "cartões: segundos digitados (45, 1:30, 90 s) para o temporizador e o \"segundos antes\"")
# destaques do resumo: o primeiro vira o título (Subiu de nível, com confete); o subtítulo diz onde caçou; os
# desligados na aba Cartões não aparecem; instância pelo nome que o jogo dá a ela
hl_s = session.highlights(cs_, {})
sub_s = session.subtitle(cs_, {"session_fields": ["duration"]})
hl_off = [h["key"] for h in session.highlights(cs_, {"session_hl_off": ["levelup"]})]
check([h["key"] for h in hl_s][:1] == ["levelup"] and hl_s[0]["fx"] == "confetti" and hl_s[0]["chip"].endswith("240 → 241")
      and " caçando em " in sub_s and "levelup" not in hl_off and session.place("0q83@ch_t") == "Constellation Tower"
      and session.place("ve_fild07") == "ve_fild07" and session.subtitle(cs_, {"session_fields": ["xp"]}) == "",
      "resumo da sessão: o destaque vira o título (Subiu de nível, com confete); o subtítulo diz onde caçou; a "
      "instância aparece pelo nome do jogo -> %s / %s" % ([h["key"] for h in hl_s], sub_s))
# nível máximo: chegar ao 250 numa 4ª classe (a gravação de teste é de um Mestre Celestial) vira o "Nível máximo", na
# frente de tudo e sem o "Subiu de nível"; desligado na aba Cartões, volta o "Subiu de nível"
cs_max = combat_of(fr.build(ME, ep + [(670000, fr.hp(250, rrf.SP_BASELEVEL))], xp=(7212, 0, 10 ** 9))[0])
hl_max = session.highlights(cs_max, {})
hl_max_off = [h["key"] for h in session.highlights(cs_max, {"session_hl_off": ["maxlevel"]})]
check([h["key"] for h in hl_max][:1] == ["maxlevel"] and "levelup" not in [h["key"] for h in hl_max]
      and hl_max[0]["rise"]["level"] == 250 and hl_max[0]["rise"]["prev"] == 249 and hl_max[0]["fx"] == "maxlevel"
      and hl_max_off[:1] == ["levelup"] and [h["key"] for h in hl_s][:1] == ["levelup"]
      and xpmod.max_level(4302) == 250 and xpmod.max_level(4054) == 200 and xpmod.max_level(1) == 99
      and xpmod.max_level(99999) is None and "maxlevel" in session.SHORT_OK and session.HL_KEYS[0] == "maxlevel",
      "resumo da sessão: chegar ao nível máximo da classe (250 na 4ª classe) vira o \"Nível máximo\", na frente e sem "
      "o \"Subiu de nível\"; desligado, volta o \"Subiu de nível\" -> %s" % [h["key"] for h in hl_max])
# o nível máximo de cada tipo de classe (conferido nas 257 gravações em 2026-11-20: quem grava e os outros jogadores
# têm sempre o código da classe; montado, só as opções mudam, então os códigos de montaria do cliente não aparecem)
MAX_BY_KIND = {99: [0, 1, 7, 10, 13, 23, 24, 25, 4001, 4008, 4011, 4014, 4023, 4030, 4045, 4046, 4047, 4048, 4049,
                    4222, 4225, 4228],
               200: [4054, 4060, 4064, 4080, 4096, 4190, 4191, 4211, 4212, 4215, 4218, 4220, 4223, 4229, 4239, 4240,
                     4241, 4243],
               250: [4252, 4253, 4258, 4262, 4278, 4302, 4303, 4304, 4305, 4306, 4307, 4308, 4316]}
wrong_max = {j: xpmod.max_level(j) for top, jobs in MAX_BY_KIND.items() for j in jobs if xpmod.max_level(j) != top}
check(not wrong_max, "nível máximo por tipo de classe: 99 (1ª, 2ª, trans, bebê, Super Aprendiz, Justiceiro, Ninja, "
      "Taekwon, Mestre Taekwon, Espiritualista), 200 (3ª, 3ª trans e bebê, expandidas, Doram), 250 (4ª e 4ª expandida)"
      " -> erradas: %s" % wrong_max)
# o exemplo do "Nível máximo" na prévia da aba Cartões: sobe do 249 para o 250 com a XP desse nível, sem "Nível agora"
# e "Próximo nível" (o exemplo comum dizia "Subiu de nível: 96 → 97" e 2,9M embaixo de "Nível 250")
ex_max = [t for t, _c in session.sample_card_for({"session_fields": ["xp", "levels", "level_now", "eta", "kills"]},
                                                  "maxlevel")["lines"]]
ex_up = [t for t, _c in session.sample_card_for({"session_fields": ["levels", "level_now"]}, "levelup")["lines"]]
check(len(ex_max) == 3 and "249 → 250" in ex_max[1] and "170B" in ex_max[0] and ex_max[2].startswith("Abates")
      and len(ex_up) == 2 and "96 → 97" in ex_up[0],
      "prévia do \"Nível máximo\": o exemplo sobe do 249 para o 250 com a XP desse nível, sem o nível agora e o "
      "próximo nível; os outros destaques seguem com o exemplo comum -> %s / %s" % (ex_max, ex_up))
# a prévia de uma informação: o cartão de exemplo com a linha dela acesa (a marcada no lugar dela; a desmarcada entra
# na ordem do cartão, para ver como ficaria); a duração vai no subtítulo
cfg_inf = {"session_fields": ["duration", "xp", "kills", "deaths"]}
in_on, in_off = session.sample_card_info(cfg_inf, "kills"), session.sample_card_info(cfg_inf, "xp_hour")
in_dur = session.sample_card_info({"session_fields": ["xp"]}, "duration")
check(in_on["focus"] == 1 and in_on["lines"][1][0].startswith("Abates") and not in_on["focus_off"]
      and len(in_on["lines"]) == 3 and in_off["focus"] == 1 and in_off["lines"][1][0].startswith("XP por hora")
      and in_off["focus_off"] and len(in_off["lines"]) == 4 and in_dur["focus"] == "sub" and in_dur["focus_off"]
      and "ve_fild07" in in_dur["sub"] and in_on["hl"],
      "prévia de uma informação: o exemplo com a linha dela acesa, marcada ou não (a duração no subtítulo) -> %s / %s"
      % ([t for t, _c in in_on["lines"]], [t for t, _c in in_off["lines"]]))
# recordes: a primeira gravação só marca; outra com um golpe maior bate o recorde; contada de novo, continua batendo
# (compara com o de antes dela)
ep_hit = []
for i in range(0, 25):
    aid = 53400 + i
    ep_hit += [(i * 10000, fr.spawn(aid, "mob", 1124, "Goblin")), (i * 10000 + 300, fr.skill_damage(ME, aid, 9000)),
               (i * 10000 + 400, fr.vanish(aid, 1))]
cfg_rec = {}
c_r1 = combat_of(fr.build(ME, ep, xp=(7212, 0, 10 ** 9))[0])
c_r1.path = os.path.join("x", "r1.rrf")
c_r2 = combat_of(fr.build(ME, ep_hit, xp=(7212, 0, 10 ** 9))[0])
c_r2.path = os.path.join("x", "r2.rrf")
# dias diferentes: o recorde só vale contra o melhor de um dia anterior (teste46: "Na caça também")
c_r1.session.recorded_at, c_r2.session.recorded_at = (2026, 11, 20, 10, 0, 0), (2026, 11, 21, 10, 0, 0)
rec1 = session.update_records(c_r1, cfg_rec)
rec2 = session.update_records(c_r2, cfg_rec)
rec2b = session.update_records(c_r2, cfg_rec)
hl_r = session.highlights(c_r2, {}, records=rec2)
check(rec1 == [] and [r[:3] for r in rec2] == [("hit", 9000.0, 5000.0)] and [r[:3] for r in rec2b] == [("hit", 9000.0, 5000.0)]
      and hl_r and hl_r[0]["key"] == "record" and num(9000) in (hl_r[0]["sub"] or "")
      and session.update_records(c_r1, cfg_rec) == [],
      "resumo da sessão: recorde pessoal (maior golpe do personagem): a primeira gravação só marca; a seguinte com "
      "golpe maior bate; a mesma de novo continua contando -> %s / %s" % (rec2, hl_r and hl_r[0]["sub"]))
# "Chefe derrotado": a cena luta com os golpes de quem grava NO chefe (o Osíris do usuário: o maior 371.759, enquanto
# o maior golpe da sessão, 36M, foi numa Ísis); antes vinham números de mentira (99999)
ev_b = [(0, fr.spawn(53601, "mob", 1029, "Ísis")), (500, fr.skill_damage(ME, 53601, 36000000)),
        (600, fr.vanish(53601, 1)), (1000, fr.spawn(53602, "mob", 1038, "Osíris", boss=True))]
ev_b += [(2000 + i * 3000, fr.skill_damage(ME, 53602, d)) for i, d in enumerate((100000, 150000, 371759, 200000))]
ev_b += [(14000, fr.vanish(53602, 1))]
c_b = combat_of(fr.build(ME, ev_b, xp=(7213, 0, 10 ** 9))[0])
hl_b = [h for h in session.highlights(c_b, {}) if h["key"] == "boss"]
fb = hl_b[0]["fight"] if hl_b else {}
check(hl_b and fb.get("mob") == 1038 and fb.get("hit") == 371759 and abs(fb.get("avg") - 821759 / 4.0) < 1e-6
      and "boss" in session.SHORT_OK and "mvp_card" in session.SHORT_OK and "top_hit" not in session.SHORT_OK,
      "resumo da sessão: \"Chefe derrotado\" luta com os golpes de quem grava no chefe (não com o maior da sessão, "
      "numa Ísis); gravação de menos de 1 min só tem resumo com um acontecimento -> %s" % fb)
# teste48: o "Caçador de chefes" só com golpe de quem grava ou do grupo dele (o MVP que outro grupo matou na tela não
# conta); com um membro do grupo batendo, conta
ev_s = [(0, fr.spawn(53690, "pc", 4252, "Outro")), (1000, fr.spawn(53602, "mob", 1038, "Osíris", boss=True))]
ev_s += [(2000 + i * 3000, fr.skill_damage(53690, 53602, d)) for i, d in enumerate((100000, 150000, 371759, 200000))]
ev_s += [(14000, fr.vanish(53602, 1))]
c_s = combat_of(fr.build(ME, ev_s, xp=(7213, 0, 10 ** 9))[0])
c_sp = combat_of(fr.build(ME, [(500, fr.party_member(53690, "Amigo", "prontera", 4252, 200))] + ev_s,
                          xp=(7213, 0, 10 ** 9))[0])
check(not [h for h in session.highlights(c_s, {}) if h["key"] == "boss"]
      and [h for h in session.highlights(c_sp, {}) if h["key"] == "boss"],
      "Caçador de chefes: o chefe que outro grupo matou na tela não conta; o que o seu grupo matou conta")
# o fim da gravação na hora: o Windows diz quem está com o arquivo aberto (um processo segurando o arquivo aparece;
# depois de fechado, ninguém), sem o programa abrir o arquivo
with tempfile.TemporaryDirectory() as th_:
    fp_ = os.path.join(th_, "g.rrf")
    with open(fp_, "wb") as fh_:
        fh_.write(b"x")
    holder_ = subprocess.Popen([sys.executable, "-c", "import sys, time; f = open(sys.argv[1], 'ab'); "
                                "print('ok', flush=True); time.sleep(30)", fp_], stdout=subprocess.PIPE)
    holder_.stdout.readline()
    held_ = meter.file_holders(fp_)
    holder_.kill()
    holder_.wait()
    time.sleep(0.3)
    free_ = meter.file_holders(fp_)
check(bool(held_) and free_ == set(),
      "fim da gravação: o Restart Manager vê o processo com o arquivo aberto e, fechado, ninguém -> %s / %s"
      % (held_, free_))
# sons da pasta da pessoa: WAV de 8 e 16 bits e de ponto flutuante viram 16 bits, cortados em 10 s; nada de fora da pasta
import sounds as sndmod  # noqa: E402


def _wav(path, tag, ch, rate, bits, frames):
    if tag == 3:
        body = struct.pack("<%df" % (frames * ch), *([0.25] * (frames * ch)))
    elif bits == 8:
        body = bytes([160] * (frames * ch))
    else:
        body = struct.pack("<%dh" % (frames * ch), *([8000] * (frames * ch)))
    fmt_ = struct.pack("<HHIIHH", tag, ch, rate, rate * ch * bits // 8, ch * bits // 8, bits)
    data = b"WAVE" + b"fmt " + struct.pack("<I", len(fmt_)) + fmt_ + b"data" + struct.pack("<I", len(body)) + body
    with open(path, "wb") as fh:
        fh.write(b"RIFF" + struct.pack("<I", len(data)) + data)


with tempfile.TemporaryDirectory() as tsnd:
    _wav(os.path.join(tsnd, "longo.wav"), 1, 2, 8000, 16, 8000 * 12)
    _wav(os.path.join(tsnd, "oito.wav"), 1, 1, 8000, 8, 800)
    _wav(os.path.join(tsnd, "float.wav"), 3, 1, 8000, 32, 800)
    with open(os.path.join(tsnd, "texto.txt"), "w") as fh:
        fh.write("x")
    found_s = sndmod.custom_sounds(tsnd)
    secs_s = {}
    for k, _n in found_s:
        w_ = sndmod.custom_wav(sndmod.custom_path(tsnd, k), 100)
        chn, rate_ = struct.unpack_from("<HI", w_, 22)
        secs_s[k] = round((len(w_) - 44) / float(2 * chn * rate_), 2)
    check([k for k, _n in found_s] == ["file:float.wav", "file:longo.wav", "file:oito.wav"]
          and secs_s == {"file:float.wav": 0.1, "file:longo.wav": 10.0, "file:oito.wav": 0.1}
          and sndmod.custom_path(tsnd, "file:../longo.wav") is None and sndmod.valid("file:x.mp3")
          and not sndmod.valid("nada") and sndmod.label("file:Meu Som.mp3") == "♪ Meu Som"
          and cards.tracked({"trackers": [dict(kind="status", id=730, snd="file:oito.wav")]})[0]["snd"] == "file:oito.wav",
          "sons da pasta: .wav e .mp3 da pasta, WAV de 8/16/32 bits em 16 bits, cortado em 10 s; "
          "o efeito acompanhado guarda o som da pasta -> %s" % secs_s)
    # a pasta de sons exportada do jogo: perto de 3 mil arquivos, parte em subpastas (o usuário, 2026-12-15: "A lista
    # de wavs e mp3 também parece limitada a 200 itens ... não dá pra ver a maioria dos itens")
    import ui_sounds  # noqa: E402
    _few, _few_n = sndmod.short_list(tsnd, ())
    os.makedirs(os.path.join(tsnd, "effect", "a", "b", "c"))
    for _i in range(260):
        with open(os.path.join(tsnd, "s%03d.wav" % _i), "wb") as fh:
            fh.write(b"RIFF")
    for _rel in (("effect", "ef_bash.wav"), ("effect", "a", "b", "fundo.mp3"), ("effect", "a", "b", "c", "longe.wav")):
        with open(os.path.join(tsnd, *_rel), "wb") as fh:
            fh.write(b"RIFF")
    _st0 = sndmod.stamp(tsnd)
    all_s = [k for k, _n in sndmod.custom_sounds(tsnd)]
    _short, _total = sndmod.short_list(tsnd, ("file:effect/ef_bash.wav", "sino", "file:nao_existe.wav"))
    _rows_s = ui_sounds.names(tsnd)
    with open(os.path.join(tsnd, "effect", "novo.wav"), "wb") as fh:
        fh.write(b"RIFF")
    check(len(_few) == 3 and _few_n == 3 and len(all_s) == 265 and all_s[0] == "file:float.wav"
          and all_s[-2:] == ["file:effect/a/b/fundo.mp3", "file:effect/ef_bash.wav"]
          and "file:s259.wav" in all_s and "file:effect/a/b/c/longe.wav" not in all_s
          and _total == 265 and _short == [("file:effect/ef_bash.wav", "♪ effect/ef_bash")]
          and sndmod.custom_path(tsnd, "file:effect/ef_bash.wav") == os.path.join(tsnd, "effect", "ef_bash.wav")
          and sndmod.custom_path(tsnd, "file:effect/../longo.wav") is None
          and sndmod.custom_path(tsnd, "file:C:/x.wav") is None
          and sndmod.custom_path(tsnd, "file:effect/a/b/c/longe.wav") is None
          and _st0[0] == 265 and sndmod.stamp(tsnd) != _st0 and len(sndmod.custom_sounds(tsnd)) == 266
          and [r[0] for r in ui_sounds.match(_rows_s, "BASH")] == ["file:effect/ef_bash.wav"]
          and [r[1] for r in ui_sounds.match(_rows_s, "s 25")][:2] == ["s025", "s125"]
          and len(ui_sounds.match(_rows_s, "")) == 265 and not ui_sounds.match(_rows_s, "xyz"),
          "sons da pasta: sem o limite de 200 e com as subpastas (até 3 níveis); a pasta grande some dos menus e das "
          "caixas (ficam só os sons em uso) e a janela de busca acha pelo pedaço do nome; nada de fora da pasta "
          "-> %d sons, curta %s" % (len(all_s), _short))
# simulador: "e se fosse no mapa X" — os abates da pessoa no mapa dão a mistura; no próprio mapa, a XP é a do recorte
cfg_m = {"xp_mode": "lista"}
lrn_m = xpmod._learn(cfg_m)
cp.path = os.path.join("x", "m.rrf")
xpmod.log_map_mix(lrn_m, cp, "m.rrf", "2026-11-19 01:00")
here = xpmod.map_key(cp.session.map)
sm_here = xpmod.sim_map(cp, cfg_m, None, here)
mix_r, src_r = xpmod.map_mix(cfg_m, "gef_fild08")
sm_far = xpmod.sim_map(cp, cfg_m, None, "gef_fild08")
check(lrn_m["maps"][here]["recs"]["m.rrf"] == {"1124": 38} and sm_here["source"] == "seus"
      and abs(sm_here["xp"] - sm_here["base_xp"]) < 1e-6 and src_r == "jogo" and 1156 in mix_r
      and sm_far is not None and sm_far["kills"] == 38 and xpmod.sim_map(cp, cfg_m, None, "mapa_que_nao_existe") is None,
      "simulador por mapa: no mapa em que caçou dá a mesma XP; outro mapa usa quantos nascem (/navi do jogo); mapa "
      "desconhecido não simula -> %s / %s" % (sm_here and round(sm_here["xp"]), sm_far and round(sm_far["xp"])))
# a lista do simulador: os mapas novos do LATAM (do /navi) e, no topo, os de nível mais perto do de quem gravou
new_maps = {m: xpmod.map_mix({}, m)[1] for m in ("clock_01", "nif_dun01", "nif_dun02", "amicitia1", "amicitia2",
                                                  "niflheim", "jor_ab02", "bl_ice", "abyss_04")}
top250 = xpmod.sim_maps({}, 250)[:5]
top99 = xpmod.sim_maps({}, 99)[:5]
lv_g = xpmod.map_levels(mix_r)
check(set(new_maps.values()) == {"jogo"} and xpmod.map_title("clock_01") == "Clock Tower Unknown Basement"
      and all(abs(r[3][0] - 250) <= 6 for r in top250) and all(abs(r[3][0] - 99) <= 3 for r in top99)
      and lv_g is not None and (lv_g[1], lv_g[2]) == (59, 79) and len(xpmod.sim_maps({})) > 400
      and xpmod.map_mix({}, "lhz_dun_n")[1] == "rathena",
      "simulador por mapa: Torre do Relógio, Niflheim, Amicitia, Biosfera, Jormungandr vêm do /navi do jogo; a lista "
      "põe no topo os mapas de nível mais perto -> %s / %s" % ([r[0] for r in top250], [r[0] for r in top99]))
# a Biosfera no LATAM é outra versão (nível diferente no /navi do jogo): o simulador avisa; num mapa comum, não
sm_bl = xpmod.sim_map(cp, cfg_m, None, "bl_grass")
sm_ok = xpmod.sim_map(cp, cfg_m, None, "jor_ab02")
check(sm_bl is not None and len(sm_bl["latam_other"]) >= 5 and sm_bl["latam_share"] > 0.5 and not sm_bl["measured"]
      and sm_ok is not None and sm_ok["latam_other"] == [] and xpmod.latam_level(21549) == 251,
      "simulador por mapa: os monstros com outro nível no LATAM (Biosfera) são marcados; jor_ab02 não -> %s"
      % (sm_bl and [(m, a, b) for m, a, b in sm_bl["latam_other"]][:3]))
# a medida num mapa de outra versão (a Biosfera rende uns 15% da lista) vale só para ele: não vira o "normal" do
# personagem (senão todo mapa sem medida sairia com a XP da Biosfera) nem entra na média geral
cfg_f = {"xp_corr": {"777": {"samples": [[1.02, 9e9, "2026-11-18 20:00", "a.rrf#0", "jor_ab02", 1500],
                                         [0.15, 4e9, "2026-11-18 22:00", "b.rrf#0", "bl_lava", 900]]}}}
p_new = xpmod.predict(cfg_f, 777, "abyss_04")
p_bio = xpmod.predict(cfg_f, 777, "bl_lava")
p_other = xpmod.predict(cfg_f, 888, "bl_lava")          # outro personagem sem medida: a do mapa, pelos dele
check([xpmod.foreign_map(m) for m in ("bl_grass", "bl_lava", "bl_ice", "bl_death", "clock_01", "jor_ab02", "")]
      == [True, True, True, True, False, False, False]
      and p_new is not None and p_new[1] == "personagem" and abs(p_new[0] - 1.02) < 1e-9
      and p_bio is not None and p_bio[1] == "mapa" and abs(p_bio[0] - 0.15) < 1e-9
      and p_other is not None and p_other[1] == "personagens" and abs(p_other[0] - 0.15 / 1.02) < 1e-6
      and sm_bl["bio_share"] > 0.9 and sm_ok["bio_share"] == 0,
      "XP: a medida na Biosfera (outra versão no LATAM) vale só para ela, não para o normal do personagem -> %s / %s / %s"
      % (p_new, p_bio, p_other))
ev = []
for i, aid in enumerate((52301, 52302, 52303)):                           # 3 abates no 1º minuto de farm
    ev += [(60000 + i * 20000, fr.spawn(aid, "mob", 1124, "Goblin")), (60000 + i * 20000 + 300, fr.skill_damage(ME, aid, 5000)),
           (60000 + i * 20000 + 400, fr.vanish(aid, 1))]
cw = combat_of(fr.build(ME, ev, xp=(7300, 1000, 10 ** 9))[0])
check(xpmod.warming_up(cw, {}) and xpmod.time_to_level(cw, {}) == (None, None) and xpmod.farm_start(cw) == 60400,
      "XP: sem previsão antes de 10 min de farm ou 1% do nível (o começo costuma ser preparação)")

c0 = combat_of(fr.build(ME, [(0, fr.spawn(52100, "mob", 21539, "Rgan")), (300, fr.skill_damage(ME, 52100, 5000)),
                             (400, fr.vanish(52100, 1)), (500, fr.spawn(52101, "mob", 3445, "Esqueleto")),
                             (600, fr.skill_damage(ME, 52101, 5000)), (700, fr.vanish(52101, 1))])[0])
rows0, unknown0 = xpmod.kills(c0)
check(unknown0 == 0 and [r["xp"] for r in rows0] == [729743 * 125 // 100, 0],      # nível 240 x 253: 125%
      "XP: monstro do episódio 19 com XP do Divine Pride; o que não dá XP conta como 0, não como desconhecido -> %s"
      % [r["xp"] for r in rows0])
check([xpmod.span_text(m * 60000) for m in (45, 200, 6000)] == ["45 min", "3 h 20 min", "4 dias 4 h"],
      "XP: tempo em palavras (min, h, dias)")
wins = {"vip": [(0, 100, 0)], "manual": [(0, 100, 0)], "njord": [(50, 100, 60)]}
sets = xpmod.settings({"xp_bonuses": {"server": {"on": True}, "manual": {"pct": 200}}})
check(xpmod.bonus_at(10, wins, sets) == 100 + 20 + 200 and xpmod.bonus_at(60, wins, sets) == 100 + 20 + 200 + 60
      and abs(xpmod.factor_at(10, wins, sets) - (2.2 + 2.0)) < 1e-9
      and abs(xpmod.factor_at(60, wins, sets) - (2.2 * 1.6 + 2.0)) < 1e-9,
      "XP: o manual vale só enquanto ativo e soma por fora; o Njord (% do status) multiplica o grupo do evento")
# fatores medidos abate a abate com a XP exata do jogo (evento 100, VIP 20, Cetro 30, Kafra 50; itens 15, Njord 60,
# Milagre, manual de 100%)
xp_all = {"vip": [(0, 999, 0)], "scepter": [(0, 999, 0)], "kafra": [(0, 999, 0)], "gear": [(100, 999, 15)],
        "njord": [(200, 999, 60)], "miracle": [(300, 999, 0)], "manual": [(400, 999, 100)]}
setm = xpmod.settings({"xp_bonuses": {"server": {"on": True, "pct": 100}}})
xp_got = [round(xpmod.factor_at(t, xp_all, setm), 4) for t in (50, 150, 250, 350, 450)]
xp_got2 = [round(xpmod.factor_at(t, dict(xp_all, njord=[]), setm), 4) for t in (350, 450)]
check(xp_got == [3.0, 3.375, 4.875, 9.75, 11.75] and xp_got2 == [6.75, 8.75],
      "XP: fatores medidos com a XP exata (3,000 · itens 3,375 · Njord 4,875 · Milagre 9,75 · manual 11,75; sem "
      "Njord 6,75 e 8,75) -> %s %s" % (xp_got, xp_got2))


# alvo da Oposição: Solar nos dias pares, Lunar nos ímpares, Estelar nos múltiplos de 5; com Milagre não soma
class _Ses:
    recorded_at = (2026, 11, 11, 0, 31, 56)


class _Marked:
    session = _Ses()
    hate_marks = [(1000, 0, 20179, False), (2000, 1, 20177, False), (3000, 2, 20175, True)]


def _mark_gain(mob, t=5000, w=None):
    w = w or {"vip": [(0, 10 ** 9, 0)]}
    return round(xpmod.factor_at(t, w, setm, mob, xpmod.marks_of(_Marked())) / xpmod.factor_at(t, w, setm), 3)


xp_day11 = [_mark_gain(20179), _mark_gain(20177), _mark_gain(20175), _mark_gain(20177, 1500)]
xp_mir = _mark_gain(20177, 5000, {"vip": [(0, 10 ** 9, 0)], "miracle": [(0, 10 ** 9, 0)]})
_Ses.recorded_at = (2026, 11, 10, 12, 0, 0)
xp_day10 = [_mark_gain(20179), _mark_gain(20177), _mark_gain(20175), _mark_gain(20175, 500)]
_Ses.recorded_at = (2026, 11, 10, 23, 59, 30)
xp_midnight = _mark_gain(20177, 60000)
check(xp_day11 == [1.0, 1.5, 1.0, 1.0] and xp_mir == 1.0 and xp_day10 == [1.5, 1.0, 2.0, 2.0] and xp_midnight == 1.5,
      "XP: alvo da Oposição rende pelo dia do mês (dia 11: só o Lunar ×1,5; dia 10: Solar ×1,5 e Estelar ×2, que já "
      "estava marcado; virou meia-noite: Lunar) e não soma com o Milagre -> %s %s %s %s" % (xp_day11, xp_mir, xp_day10, xp_midnight))
xp_evq = [(0, fr.spawn(52500, "mob", 20177, "Jeniffer")), (1000, fr.skill_damage(ME, 52500, 1000)),
       (2000, struct.pack("<H24sIBB", rrf.P_STARSKILL, b"x", 20177, 1, 10)),
       (2500, struct.pack("<H24sIBB", rrf.P_STARSKILL, b"", 0, 0, 0)),             # Sensação: não é marca
       (3000, struct.pack("<HI", rrf.P_QUEST_DONE, 5964))]
xp_cq = combat_of(fr.build(ME, xp_evq)[0])
check(xp_cq.hate_marks == [(2000, 1, 20177, False)] and xp_cq.quests_done == [(3000, 5964)]
      and xpmod.quest_in(xp_cq, 0, 5000) and not xpmod.quest_in(xp_cq, 3500, 9000),
      "XP: a gravação guarda o alvo da Oposição e a missão entregue; trecho com entrega não calibra -> %s %s" % (
          xp_cq.hate_marks, xp_cq.quests_done))
sets2 = xpmod.settings({"xp_bonuses": {"manual": {"pct": 50}}})
xpmod.BONUSES.append(dict(key="_teste", name="x", pct=100, status=1, on=True, group="consumível"))
sets2 = xpmod.settings({"xp_bonuses": {"manual": {"pct": 50}}})
check(xpmod.bonus_at(10, {"manual": [(0, 100, 0)], "_teste": [(0, 100, 0)], "vip": []}, sets2) == 100,
      "XP: dois consumíveis ativos não somam (vale o maior)")
xpmod.BONUSES.pop()
# Milagre multiplica o total dos outros bônus (replay de 89 min: 14,48% estimado x 14,49% real)
wins = {"vip": [(0, 100, 0)], "kafra": [(0, 100, 0)], "manual": [(0, 100, 0)], "miracle": [(50, 100, 0)]}
sets = xpmod.settings({"xp_bonuses": {"server": {"on": True, "pct": 100}}})
check(abs(xpmod.factor_at(10, wins, sets) - 3.2) < 1e-9 and abs(xpmod.factor_at(60, wins, sets) - 6.4) < 1e-9
      and xpmod.bonus_at(60, wins, sets) == 220,
      "XP: Milagre +100%% dobra o total dos outros (1 + 2,2 = ×3,2 -> ×6,4) -> %s" % xpmod.factor_at(60, wins, sets))
# o manual traz o % no status; sem o valor (já ativo no início da gravação) vale o digitado
wins = {"manual": [(0, 100, 0), (40, 100, 100)]}
sets = xpmod.settings({"xp_bonuses": {"manual": {"pct": 50}}})
check(xpmod.bonus_at(10, wins, sets) == 50 and xpmod.bonus_at(60, wins, sets) == 100,
      "XP: manual com o %% do status do jogo; sem valor, o digitado")

# --- áreas no chão do Mestre Elemental: Vulcão, Insígnia da Terra, Ganbantein, Prisão de Teia ---------
EM, ABOSS, AHIT = 2401, 61000, 1020000


def area_fight(areas=True, em_job=4261):
    """Quem grava bate com fogo (20 golpes, 1 por segundo) num chefe parado em (100, 100), de (100, 95). Com
    `areas`: Vulcão nv 5 (3×3 células) sob quem grava de 0,5 a 9 s, apagado pelo Ganbantein do chefe; Insígnia da
    Terra nv 3 (1 célula, raio 1) sob o chefe de 5,5 a 14,5 s; e uma Prisão de Teia que não pega."""
    ev = [(0, at(fr.spawn(ABOSS, "mob", 1038, "Chefe", boss=2), 100, 100)),      # sem tabela de HP: HP = dano total
          (0, fr.spawn(EM, "pc", em_job, "Elementa")), (100, fr.party_hp(EM, 50000, 50000)), (0, fr.stop(ME, 100, 95))]
    ev += [(1000 + i * 1000, fr.skill_damage(ME, ABOSS, AHIT, skill=2218, hits=1)) for i in range(20)]
    if areas:
        ev += [(500, fr.ground_skill(EM, 285, 5, 100, 95)), (550, fr.ground_skill(EM, 285, 5, 100, 95))]   # repetido
        ev += [(500, fr.ground_area(8000 + i, EM, 99 + i % 3, 94 + i // 3, 0x9A, 5)) for i in range(9)]
        ev += [(600, fr.ground_area(8000, EM, 99, 94, 0x9A, 5))]                                           # repetido
        ev += [(3000, fr.ground_skill(EM, 405, 5, 100, 100))]
        ev += [(5500, fr.ground_skill(EM, 2468, 3, 100, 101)), (5500, fr.ground_area(8100, EM, 100, 101, 0xF4, 3, 1)),
               (14500, fr.ground_gone(8100))]
        ev += [(9000, fr.ground_skill(ABOSS, 483, 65535, 100, 95))] + [(9000, fr.ground_gone(8000 + i)) for i in range(9)]
    ev += [(20500, fr.vanish(ABOSS, 1))]
    return combat_of(fr.build(ME, sorted(ev, key=lambda e: e[0]))[0])


ca = area_fight()
vul, ins = [a for a in ca.areas if a["skill"] == 285], [a for a in ca.areas if a["skill"] == 2468]
check(len(ca.areas) == 2 and len(vul[0]["units"]) == 9 and vul[0]["level"] == 5 and vul[0]["src"] == EM
      and ca.area_spans(vul[0]) == [(500, 9000)] and ca.area_spans(ins[0]) == [(5500, 14500)],
      "áreas no chão: um Vulcão de 9 células e uma Insígnia, com começo e fim -> %s" % [
          (a["skill"], len(a["units"]), ca.area_spans(a)) for a in ca.areas])
check(ca.in_area(vul[0], (101, 96), 8999) and not ca.in_area(vul[0], (101, 96), 9000)
      and not ca.in_area(vul[0], (102, 96), 5000) and ca.in_area(ins[0], (100, 100), 6000)
      and not ca.in_area(ins[0], (100, 99), 6000) and not ca.in_area(ins[0], None, 6000),
      "áreas no chão: dentro só nas células (e no raio) enquanto estão no chão")
check(len([u for u in ca.uses if u[4] == 285]) == 1 and [u[3] for u in ca.uses if u[4] in (285, 2468, 483)] == [0, 0, 0],
      "skill usada numa célula vira uso (sem alvo), sem contar a repetição -> %s" % [u for u in ca.uses if u[3] == 0])
rows, total = contrib.fight(ca, ABOSS)
by = {r["key"]: r for r in rows}
# Vulcão só (golpes 1-5): 20/120; os dois (6-8): 20/170 e 50/170; Insígnia só (9-14): 50/150
check(total == 20 * AHIT and round(by[-285]["contrib"]) == 1210000 and round(by[-2468]["contrib"]) == 2940000
      and by[-285]["where"] == "me" and by[-2468]["where"] == "boss" and by[-285]["hits"] == 8 and by[-2468]["hits"] == 9
      and by[-285]["name"] == "Vulcão" and "+20%" in by[-285]["rule"] and "+50%" in by[-2468]["rule"],
      "áreas no chão: Vulcão +20%% para quem bate de dentro e Insígnia +50%% no chefe em cima dela -> %s" % {
          k: (round(r["contrib"]), r["hits"]) for k, r in by.items() if r["contrib"]})
check(by[contrib.WEB]["contrib"] == 0 and "não apareceu no chefe" in by[contrib.WEB]["rule"] and 129 in meter.MOB_DEBUFFS,
      "Prisão de Teia: usada e sem status no chefe aparece na lista -> %s" % by.get(contrib.WEB))
crows, ctotal = contrib.credit(ca, ABOSS)
cby = {r["aid"]: r for r in crows}
check(ctotal == total and abs(sum(r["total"] for r in crows) - total) < 1 and round(cby[EM]["total"]) == 4150000
      and round(cby[EM]["via"][-285]) == 1210000 and round(cby[EM]["via"][-2468]) == 2940000
      and round(cby[ME]["own"]) == total - 4150000,
      "dano creditado: Vulcão e Insígnia vão para quem pôs a área -> %s" % {a: round(r["total"]) for a, r in cby.items()})
ra = dd.analyze(ca, ABOSS)
arows = {d["key"]: d for d in ra["debuffs"] if d["key"].startswith("area|")}
aal = {a["what"]: a for a in ra["alerts"]}
check(arows["area|285"]["p1"] == "37%" and arows["area|2468"]["p1"] == "47%" and arows["area|285"]["bad"]
      and arows["area|285"]["who"] == "Elementa" and "recarga 60 s" in arows["area|2468"]["note"],
      "Dedo Duro: Vulcão e Insígnia com o %% do dano de fogo coberto -> %s" % {k: v["p1"] for k, v in arows.items()})
check(aal.get("Vulcão durou pouco", {}).get("sev") == 1 and aal["Vulcão durou pouco"]["who"] == "Elementa"
      and "apagada por Ganbantein (Chefe)" in aal["Vulcão durou pouco"]["detail"]
      and aal.get("Insígnia da Terra durou pouco", {}).get("sev") == 1,
      "Dedo Duro: alerta amarelo de Vulcão e Insígnia, com o Ganbantein que apagou -> %s" % aal.get("Vulcão durou pouco"))
da = tl.build(ca, ABOSS)
alanes = {l["key"]: l for l in da["lanes"] if l.get("area")}
aev = [e for e in da["lane_events"] if e["kind"] == "area"]
check(alanes["ar285"]["items"] == [(500, 9000)] and alanes["ar2468"]["items"] == [(5500, 14500)] and alanes["ar285"]["on"]
      and any(e["what"] == "No chão: Vulcão acabou" and "apagada por Ganbantein" in e["detail"] and e["aid"] == EM
              for e in aev) and any(e["kind"] == "boss" and e["what"] == "Ganbantein" for e in da["events"]),
      "linha do tempo: faixas das áreas, quem pôs, o que apagou e o Ganbantein nas skills do chefe -> %s" % [
          (e["t"], e["what"], e["detail"]) for e in aev])
rb = dd.analyze(area_fight(areas=False), ABOSS)
bal = {a["what"]: a for a in rb["alerts"]}
check(bal.get("Vulcão faltou", {}).get("sev") == 1 and bal.get("Insígnia da Terra faltou", {}).get("sev") == 1
      and bal["Vulcão faltou"]["phase"] == "Luta inteira" and bal["Vulcão faltou"]["who"] == "Elementa",
      "Dedo Duro: com Mestre Elemental no grupo e dano de fogo, faltar Vulcão ou Insígnia é alerta amarelo -> %s" % (
          sorted(k for k in bal if "faltou" in k)))
rc = dd.analyze(area_fight(areas=False, em_job=4252), ABOSS)
check(not any(d["key"].startswith("area|") for d in rc["debuffs"])
      and not any("Vulcão" in a["what"] or "Insígnia" in a["what"] for a in rc["alerts"]),
      "Dedo Duro: sem quem ponha a área no grupo, nada é cobrado")
# em cima de quem o Ganbantein caiu (quem grava estava na célula) e o resumo no Dedo Duro
gan = next(e for e in da["events"] if e["kind"] == "boss" and e["what"] == "Ganbantein")
check(gan["detail"] == "em cima de Tester" and gan["target"] == ME
      and any("que caiu em Tester" in e["detail"] for e in aev if e["what"] == "No chão: Vulcão acabou")
      and "que caiu em Tester" in aal["Vulcão durou pouco"]["detail"],
      "Ganbantein: a linha do tempo e o alerta dizem em cima de quem caiu -> %s" % gan["detail"])
glane = next((l for l in da["lanes"] if l["key"] == "ganb"), {})
check(gan["lane"] == "ganb" and glane.get("kind") == "point" and glane.get("nolabels") and glane.get("on")
      and not any(e["what"] == "Ganbantein" for e in next((l for l in da["lanes"] if l["key"] == "boss"), {"items": []})["items"])
      and alanes["ar285"]["cuts"] == [(9000, "apagada por Ganbantein (Chefe), que caiu em Tester")]
      and alanes["ar2468"]["cuts"] == [],
      "linha do tempo: o Ganbantein tem a faixa própria (fora das skills do chefe) e a área que ele apagou ganha um ✕ "
      "no fim (a Insígnia que acabou no tempo, não) -> %s %s" % (gan["lane"], alanes["ar285"].get("cuts")))
gal = aal.get("Ganbantein apagou áreas do grupo", {})
check(gal.get("sev") == 0 and gal.get("who") == "Tester 1×" and "1 vez(es)" in gal.get("detail", "")
      and "Vulcão 1×" in gal["detail"] and "Ganbantein apagou áreas do grupo" not in bal,
      "Dedo Duro: resumo do Ganbantein que apagou áreas, com em cima de quem caiu -> %s" % gal)
# --- 2026-11-30 (RagnarokReplay_0222 e dsads.rrf): o Ganbantein que apaga só um pedaço do Vulcão, a morte logo
# depois do último golpe, o Ataque Surpresa (pelo golpe: o servidor não manda o status) e a Bênção da Natureza


def partial_fight(recast=False):
    """Vulcão 3×3 sob quem grava (99..101, 94..96) e um Ganbantein do chefe em (104, 99): o 9×9 dele leva só as 4
    células de x 100..101, y 95..96 aos 4 s, e as outras 5 ficam até 9 s. Com `recast`, o Elementalista refaz o
    Vulcão aos 9 s no mesmo lugar (a troca não é motivo de faltar)."""
    ev = [(0, at(fr.spawn(ABOSS, "mob", 1038, "Chefe", boss=2), 100, 100)),
          (0, fr.spawn(EM, "pc", 4261, "Elementa")), (100, fr.party_hp(EM, 50000, 50000)), (0, fr.stop(ME, 100, 95))]
    ev += [(1000 + i * 1000, fr.skill_damage(ME, ABOSS, AHIT, skill=2218, hits=1)) for i in range(12)]
    ev += [(500, fr.ground_skill(EM, 285, 5, 100, 95))]
    ev += [(500, fr.ground_area(8000 + i, EM, 99 + i % 3, 94 + i // 3, 0x9A, 5)) for i in range(9)]
    bit = [i for i in range(9) if 99 + i % 3 >= 100 and 94 + i // 3 >= 95]
    ev += [(4000, fr.ground_skill(ABOSS, 483, 65535, 104, 99))] + [(4000, fr.ground_gone(8000 + i)) for i in bit]
    ev += [(9000, fr.ground_gone(8000 + i)) for i in range(9) if i not in bit]
    if recast:
        ev += [(9000, fr.ground_skill(EM, 285, 5, 100, 95))]
        ev += [(9000, fr.ground_area(8100 + i, EM, 99 + i % 3, 94 + i // 3, 0x9A, 5)) for i in range(9)]
    ev += [(13500, fr.vanish(ABOSS, 1))]
    return combat_of(fr.build(ME, sorted(ev, key=lambda e: e[0]))[0])


cp = partial_fight()
dp = tl.build(cp, ABOSS)
vp = next(l for l in dp["lanes"] if l["key"] == "ar285")
pev = [(e["t"], e["what"], e["detail"]) for e in dp["lane_events"] if e["kind"] == "area"]
check(vp["items"] == [(500, 9000)] and vp["cuts"] == [(4000, "perdeu 4 de 9 células · apagadas por Ganbantein (Chefe)")]
      and (4000, "No chão: Vulcão perdeu 4 de 9 células", "apagadas por Ganbantein (Chefe)") in pev
      and [b[:3] for b in an.area_bites(cp, cp.areas[0], 500, 9000)] == [(4000, 4, 9)],
      "linha do tempo: o Ganbantein que leva só um pedaço do Vulcão (o 9×9 dele pega 4 das 9 células) ganha o ✕ no "
      "meio do trecho, com quantas células se foram; o resto segue no chão -> %s / %s" % (vp.get("cuts"), pev))
rp = dd.analyze(partial_fight(recast=True), ABOSS)
check(not any("apagada por Vulcão" in a["detail"] for a in rp["alerts"])
      and any(a["what"] == "Ganbantein apagou áreas do grupo" and "Vulcão 1×" in a["detail"] for a in rp["alerts"]),
      "Dedo Duro: o Vulcão refeito em cima do que sobrou não vira motivo no alerta da área; o Ganbantein que levou um "
      "pedaço segue no resumo dele -> %s" % [(a["what"], a["detail"]) for a in rp["alerts"]])
RB, RA, RK, RN = 66000, 2611, 2612, 2613          # chefe, Cardeal, quem tem Ataque Surpresa, Animista
ev = [(100, fr.spawn(RB, "mob", BETEL, "Betelgeuse", boss=2)), (100, fr.spawn(RA, "pc", 4256, "Card")),
      (100, fr.spawn(RK, "pc", 4260, "Mand")), (100, fr.spawn(RN, "pc", 4308, "Ani"))]
ev += [(150, fr.party_hp(a, 50000, 50000)) for a in (RA, RK, RN)]
ev += [(t, fr.skill_damage(ME, RB, 1000000, hits=1)) for t in (1000, 2000, 3000, 4000, 5000)]
ev += [(2500, fr.skill_damage(RK, RB, 700, skill=214, hits=1))]           # acertou: +15% por 10 s
ev += [(1500, fr.skill_use(RN, RA, 5448))]                                 # só o uso: o status do outro não chega
ev += [(2000, fr.skill_use(RN, ME, 5448)), (2000, fr.status(ME, 1378, True, 10000, 10000, 5)),
       (12000, fr.status(ME, 1378, False))]
ev += [(7400, fr.vanish(RA))]                                               # morreu 2,4 s depois do último golpe
cr = combat_of(fr.build(ME, sorted(ev, key=lambda e: e[0]))[0])
kr = next(f["key"] for f in dd.boss_fights(cr) if cr.entities[f["key"]].job == BETEL)
dr = tl.build(cr, kr)
lr = {l["key"]: l for l in dr["lanes"]}
xr = dd.Ctx(cr, kr, None)
check(lr.get("deaths", {}).get("bars") == [(7400, 8000, RA)]
      and any(e["lane"] == "deaths" and e["t"] == 7400 for e in dr["events"]),
      "linha do tempo: a morte 2,4 s depois do último golpe (na folga do gráfico) tem a listra, como na lista -> %s" % (
          lr.get("deaths", {}).get("bars")))
rr = dd.analyze(cr, kr)
rrow = next((d for d in rr["debuffs"] if d["key"] == "deb|%d" % dd.RAID), {})
check(xr.raid == {RB: [(2500, 12500)]} and lr.get("st395", {}).get("items") == [(2500, 8000, "+15%")]
      and lr["st395"]["on"]
      and any(e["lane"] == "st395" and e["what"] == "No chefe: Ataque Surpresa começou" and e["aid"] == RK
              for e in dr["lane_events"])
      and not any("Ataque Surpresa" in a["what"] for a in rr["alerts"])
      and not rrow.get("bad") and "pelo golpe que acertou" in rrow.get("note", ""),
      "Ataque Surpresa que acertou (o servidor não manda o status): +15%% no chefe por 10 s na Linha do tempo, e no "
      "Dedo Duro só a linha da tabela, sem o \"nunca apareceu no chefe\" nem cobrança -> %s %s %s" % (
          xr.raid, lr.get("st395", {}).get("items"), rrow))
bl = lr.get("bless", {})
check([it[:2] for it in bl.get("items", [])] == [(1500, 7400), (2000, 8000)] and bl.get("player")
      and any(e["lane"] == "bless" and e["aid"] == RA and "pelo uso" in e["detail"] for e in dr["lane_events"])
      and any(e["lane"] == "bless" and e["aid"] == ME and e["detail"] == "de Ani" for e in dr["lane_events"]),
      "Bênção da Natureza: a faixa em quem recebeu, pelo status (quem grava) ou pelo uso (o status de outro jogador "
      "não chega), até a morte -> %s" % bl.get("items"))
# Despertar do Balaio de Gato (RagnarokReplay_0222): de outro jogador só chega o fim. O começo vem do uso da skill
# ou, sem ele, da duração que o jogo mandou (12 s em quem grava), e cada fim vira um trecho; antes, o primeiro ia do
# começo da gravação até o fim (0:00 a 7:54) e os outros sumiam
ev = [(100, fr.spawn(2621, "pc", 4308, "Ani")), (100, fr.spawn(2622, "pc", 4302, "Sky")),
      (5000, fr.status(ME, 953, True, 12000, 12000, 100)), (17000, fr.status(ME, 953, False)),
      (17000, fr.status(2622, 953, False)),                                   # o 1º fim do outro, sem o começo
      (30000, fr.skill_use(2622, 2622, 5053)), (40000, fr.status(2622, 953, False)),    # o uso diz quando começou
      (60000, fr.status(2622, 953, False))]                                  # sem uso: a duração conhecida
cbw = combat_of(fr.build(ME, sorted(ev, key=lambda e: e[0]))[0])
sbw = sorted((s, e) for a, ef, s, e in cbw.statuses(2622) if ef == 953)
check(sbw == [(5000, 17000), (30000, 40000), (48000, 60000)],
      "status de outro jogador que só aparece ao acabar (o Despertar do Balaio de Gato): o começo vem do uso da "
      "skill ou da duração que o jogo mandou, e cada fim vira um trecho -> %s" % sbw)
# rajada do chefe: células diferentes em menos de 200 ms são usos diferentes; a mesma célula repetida, não
ev = [(0, fr.spawn(ABOSS, "mob", 1038, "Chefe", boss=2)), (100, fr.ground_skill(ABOSS, 483, 65535, 10, 10)),
      (150, fr.ground_skill(ABOSS, 483, 65535, 10, 15)), (160, fr.ground_skill(ABOSS, 483, 65535, 10, 15))]
cg = combat_of(fr.build(ME, ev)[0])
check(len(cg.uses) == 2 and sorted(cg.ground_cells.values()) == [(10, 10), (10, 15)],
      "skill numa célula: rajada em células diferentes não é repetição -> %s" % cg.ground_cells)
# teleporte: a célula que volta logo depois nunca saiu do chão; a que não volta acabou ali
ev = [(1000, fr.ground_area(1, EM, 10, 10, 0x9A, 5)), (1000, fr.ground_area(2, EM, 11, 10, 0x9A, 5)),
      (2000, fr.map_move("prt_fild08", 10, 10)), (3000, fr.ground_area(1, EM, 10, 10, 0x9A, 5)), (9000, fr.stop(ME, 10, 10))]
cm = combat_of(fr.build(ME, ev)[0])
check(len(cm.areas) == 1 and cm.area_spans(cm.areas[0]) == [(1000, 9000)] and cm.in_area(cm.areas[0], (10, 10), 5000)
      and not cm.in_area(cm.areas[0], (11, 10), 5000),
      "áreas no chão: teleporte fecha as células, e a que reaparece segue no chão -> %s" % [a["units"] for a in cm.areas])
# as quatro Insígnias no chão ao mesmo tempo, debaixo do chefe: cada uma rende +50% só no elemento que vence o dela
# (Fogo → água, Água → vento, Vento → terra, Terra → fogo) e o crédito das quatro vai para quem as pôs
INSIGNIAS = [(2465, 0xF1), (2466, 0xF2), (2467, 0xF3), (2468, 0xF4)]


def insignia_fight(on=True, skills=(2218, 2219, 2220, 2221)):
    """Quem grava e mais três (2402-2404) batem 1 vez por segundo de 1 a 20 s, cada um com um Tetra Vortex de
    `skills` (fogo, água, vento, terra). Com `on`, as quatro Insígnias do Mestre Elemental ficam sob o chefe de 4,5 a
    15,5 s (11 golpes de cada um), e os golpes desse trecho saem +50%."""
    who = [ME, 2402, 2403, 2404]
    ev = [(0, at(fr.spawn(ABOSS, "mob", 1038, "Chefe", boss=2), 100, 100)), (0, fr.spawn(EM, "pc", 4261, "Elementa")),
          (0, fr.stop(ME, 100, 95))] + [(0, fr.spawn(a, "pc", 4255, "Magus %d" % a)) for a in who[1:]]
    ev += [(100, fr.party_hp(a, 50000, 50000)) for a in [EM] + who]
    if on:
        for i, (skill, kind) in enumerate(INSIGNIAS):
            ev += [(4500, fr.ground_skill(EM, skill, 3, 100, 100)), (15500, fr.ground_gone(8200 + i)),
                   (4500, fr.ground_area(8200 + i, EM, 100, 100, kind, 3, 1))]
    for k in range(20):
        t = 1000 + k * 1000
        ev += [(t, fr.skill_damage(a, ABOSS, AHIT * 3 // 2 if on and 4500 <= t <= 15500 else AHIT, skill=s, hits=1))
               for a, s in zip(who, skills)]
    ev += [(20500, fr.vanish(ABOSS, 1))]
    return combat_of(fr.build(ME, sorted(ev, key=lambda e: e[0]))[0])


c4 = insignia_fight()
rows4, total4 = contrib.fight(c4, ABOSS)
by4 = {r["key"]: r for r in rows4}
crows4, _t4 = contrib.credit(c4, ABOSS)
cb4 = {r["aid"]: r for r in crows4}
check(sorted(a["skill"] for a in c4.areas) == [2465, 2466, 2467, 2468]
      and all(c4.area_spans(a) == [(4500, 15500)] and c4.in_area(a, (100, 100), 10000) for a in c4.areas)
      and all(round(by4[-sk]["contrib"]) == 11 * AHIT // 2 and by4[-sk]["hits"] == 11 and by4[-sk]["where"] == "boss"
              and "+50%% no dano de %s" % dd.ELEMENT_PT[contrib.AREAS[-sk][1]].lower() in by4[-sk]["rule"]
              for sk, _k in INSIGNIAS)
      and [contrib.AREAS[-sk][1] for sk, _k in INSIGNIAS] == ["Water", "Wind", "Earth", "Fire"]
      and round(cb4[EM]["total"]) == 4 * 11 * AHIT // 2 and sorted(cb4[EM]["via"]) == [-2468, -2467, -2466, -2465]
      and all(round(cb4[a]["own"]) == 20 * AHIT and not cb4[a]["via"] for a in (ME, 2402, 2403, 2404))
      and abs(sum(r["total"] for r in crows4) - total4) < 1,
      "as quatro Insígnias ao mesmo tempo: +50%% só no elemento que vence cada uma; crédito das quatro para quem pôs "
      "-> %s" % {contrib.effect_name(k): round(v) for k, v in cb4[EM]["via"].items()})
r4 = dd.analyze(c4, ABOSS)
dd4 = {d["key"]: d for d in r4["debuffs"] if d["key"].startswith("area|")}
l4 = {l["key"]: l for l in tl.build(c4, ABOSS)["lanes"] if l.get("area")}
check(sorted(dd4) == ["area|2465", "area|2466", "area|2467", "area|2468"] and len({d["p1"] for d in dd4.values()}) == 1
      and all(d["who"] == "Elementa" for d in dd4.values())
      and sorted(l4) == ["ar2465", "ar2466", "ar2467", "ar2468"] and all(l["items"] == [(4500, 15500)] for l in l4.values())
      and len({l["color"] for l in l4.values()}) == 4,
      "as quatro Insígnias no Dedo Duro e na linha do tempo, cada uma com a sua cor -> %s" % {
          k: d["p1"] for k, d in dd4.items()})
wal = {a["what"]: a for a in dd.analyze(insignia_fight(on=False, skills=(2219,) * 4), ABOSS)["alerts"]}
check(wal.get("Insígnia do Fogo faltou", {}).get("sev") == 1 and "água" in wal["Insígnia do Fogo faltou"]["detail"]
      and "Insígnia da Terra faltou" not in wal and "Insígnia da Água faltou" not in wal,
      "Dedo Duro: grupo batendo com água sem a Insígnia do Fogo é alerta amarelo (as outras não são cobradas) -> %s" % (
          sorted(k for k in wal if "faltou" in k)))

# a Insígnia que já estava no chão quando a gravação começou (vem na foto do começo, t = 0): o fim dela na lista de
# eventos não diz "durou X", porque X seria só o pedaço gravado (33,7 s de uma Insígnia de 60 s no 0082)
ev = [(0, at(fr.spawn(ABOSS, "mob", 1038, "Chefe", boss=2), 100, 100)), (0, fr.spawn(EM, "pc", 4261, "Elementa")),
      (0, fr.ground_area(8300, EM, 100, 100, 0xF4, 2, 1)), (1000, fr.skill_damage(ME, ABOSS, AHIT, hits=1)),
      (4000, fr.ground_gone(8300)), (4500, fr.ground_skill(EM, 2468, 2, 100, 100)),
      (4500, fr.ground_area(8301, EM, 100, 100, 0xF4, 2, 1)), (6000, fr.skill_damage(ME, ABOSS, AHIT, hits=1)),
      (8000, fr.ground_gone(8301)), (9000, fr.skill_damage(ME, ABOSS, AHIT, hits=1)), (9500, fr.vanish(ABOSS, 1))]
cz = combat_of(fr.build(ME, ev)[0])
zev = sorted((e["t"], e["what"], e["detail"]) for e in tl.build(cz, ABOSS)["lane_events"] if e.get("kind") == "area")
check([d for t, w, d in zev if "acabou" in w] == ["já estava no chão quando a gravação começou", "durou 3,5 s"]
      and [t for t, w, d in zev if "começou" in w] == [4500],
      "área que já estava no chão no começo da gravação: sem 'começou' em 0 e o fim não diz quanto durou -> %s" % zev)

# --- Oposição no Dedo Duro: casa certa pelo tamanho do chefe (quem grava é Mestre Celestial) ----------
def hate_fight(level=None, start=70000):
    """Chefe médio (a casa certa é a Lunar, nível 2) apanhando de quem grava a partir de `start`."""
    ev = [(0, fr.spawn(ABOSS, "mob", 1038, "Chefe", boss=2))]
    if level:
        ev.append((start - 2000, fr.skill_use(ME, ABOSS, meter.HATE_SKILL, level)))
    ev += [(start + i * 1000, fr.skill_damage(ME, ABOSS, 1000000, hits=1)) for i in range(10)]
    ev += [(start + 10500, fr.vanish(ABOSS, 1))]
    cc = combat_of(fr.build(ME, sorted(ev, key=lambda e: e[0]))[0])
    return cc, {a["what"]: a for a in dd.analyze(cc, ABOSS)["alerts"]}


ch, hal = hate_fight()
check(hal.get("Oposição esquecida", {}).get("sev") == 2 and "Oposição Lunar" in hal["Oposição esquecida"]["detail"]
      and "médio" in hal["Oposição esquecida"]["detail"],
      "Oposição: bater no chefe sem marcar é grave -> %s" % hal.get("Oposição esquecida"))
ch, hal = hate_fight(level=3)
check(hal.get("Oposição errada", {}).get("sev") == 2 and "Oposição Estelar" in hal["Oposição errada"]["detail"]
      and "Oposição esquecida" not in hal and ch.hate_uses == [(68000, ME, ABOSS, 3)],
      "Oposição: casa errada para o tamanho é grave, e o uso guarda o nível -> %s" % hal.get("Oposição errada"))
ch, hal = hate_fight(level=2)
check("Oposição errada" not in hal and "Oposição esquecida" not in hal
      and any(e["what"] == "usou Oposição Lunar" for e in tl.build(ch, ABOSS)["events"]),
      "Oposição: a casa certa não dá alerta e a linha do tempo diz qual foi usada")
ch, hal = hate_fight(start=5000)
check(hal.get("Oposição esquecida", {}).get("sev") == 1 and "antes" in hal["Oposição esquecida"]["detail"],
      "Oposição: luta que começa junto com a gravação é só atenção (a marca pode ser de antes)")

# --- avisos de mecânica do chefe e fim da luta ---------------------------------------------------
AQ = 62000
ev = [(0, fr.spawn(ABOSS, "mob", 1038, "Chefe", boss=2)), (0, fr.spawn(AQ, "mob", 21531, "Aquila", boss=2)),
      (1000, fr.status(ABOSS, meter.MAX_PAIN_EFST, True, 10000, 10000, 1)),
      (1500, fr.status(ABOSS, meter.MAX_PAIN_EFST, True, 10000, 10000, 1)),     # renovou: não repete
      (6000, fr.status(ABOSS, meter.MAX_PAIN_EFST, False)),
      (7000, fr.status(AQ, meter.RELIEVE_EFST, True, 0, 0, 50)), (8000, fr.status(AQ, meter.RELIEVE_EFST, False)),
      (8000, fr.status(AQ, meter.RELIEVE_EFST, True, 0, 0, 99)),
      (12000, fr.skill_use(AQ, AQ, 2218)), (12100, fr.skill_use(AQ, AQ, 2220)),     # as duas juntas: um aviso só
      (13000, fr.skill_use(ABOSS, ABOSS, 2218)),                                    # outro chefe: não é quebra
      (14000, fr.skill_damage(ME, AQ, 5000000, hits=1)), (15000, fr.vanish(AQ, 1))]
cmx = combat_of(fr.build(ME, ev)[0])
mech = [(b["t"], b["aid"], b["mech"]) for b in sorted(cmx.boss_alerts.values(), key=lambda b: b["t"]) if b.get("mech")]
check(mech == [(1000, ABOSS, "maxpain_on"), (6000, ABOSS, "maxpain_off"), (8000, AQ, "defense"), (12000, AQ, "def_break")],
      "mecânicas: Dor Máxima liga e acaba, modo defesa (99%%) e defesa caída viram aviso -> %s" % mech)
check(list(cmx.fight_ends.values()) == [(AQ, 15000)] and any(a[2] == "bossdead" for a in cmx.alerts),
      "fim da luta: a morte do chefe fica anotada para o resumo -> %s" % cmx.fight_ends)

# o "Curar" do monstro (NPC_DAMAGE_HEAL 753, nele mesmo): por 30 s o dano físico (1), mágico (2) ou especial (3) vira
# cura. O uso chega em dois pacotes iguais (um aviso só); outro monstro que não é chefe, ou o uso em outro, não avisa
ev = [(0, fr.spawn(ABOSS, "mob", 1785, "Atroce", boss=2)), (0, fr.spawn(MOB, "mob", 1002, "Poring")),
      (1000, fr.skill_use(ABOSS, ABOSS, 753, level=1)), (1000, fr.skill_use(ABOSS, ABOSS, 753, level=1)),
      (40000, fr.skill_use(ABOSS, ABOSS, 753, level=2)), (80000, fr.skill_use(ABOSS, ABOSS, 753, level=3)),
      (90000, fr.skill_use(MOB, MOB, 753, level=1)), (95000, fr.skill_use(ABOSS, ME, 753, level=1)),
      (99000, fr.skill_damage(ME, ABOSS, 1000, hits=1))]
chl = combat_of(fr.build(ME, ev)[0])
heal = [(b["t"], b["mech"], cards.boss_card_key(b)) for b in sorted(chl.boss_alerts.values(), key=lambda b: b["t"])
        if b.get("mech")]
check(heal == [(1000, "heal_phys", "damage_heal"), (40000, "heal_magic", "damage_heal"),
               (80000, "heal_misc", "damage_heal")]
      and any("dano físico vira cura por 30 s" in a[3] for a in chl.alerts),
      "Curar do chefe: dano físico, mágico e especial viram aviso (o pacote repetido, uma vez só) -> %s" % heal)
check(cards.enabled({}, "damage_heal") and not cards.enabled({"cards_off": ["damage_heal"]}, "damage_heal")
      and not cards.enabled({"alert_boss": False}, "damage_heal"),
      "Curar do chefe: o cartão liga e desliga na aba Cartões e com os outros avisos do chefe")
_p114 = r"C:\Gravity\Ragnarok\Replay\RagnarokReplay_0114.rrf"
if os.path.isfile(_p114):
    _rf = meter.ReplayFile(_p114)
    while _rf.poll():
        pass
    _h = [(round(b["t"] / 1000.0, 1), b["mech"]) for b in _rf.combat.boss_alerts.values()
          if (b.get("mech") or "").startswith("heal")]
    check(_h == [(544.5, "heal_phys"), (587.1, "heal_phys"), (621.8, "heal_phys")],
          "RagnarokReplay_0114: o Atroce do Laboratório converteu o dano físico em cura 3 vezes -> %s" % _h)
else:
    print("pula  RagnarokReplay_0114.rrf (nao encontrado)")

# Aliviar do chefe subindo com as Almas (nasce com 30%, +10% por Alma): avisa a partir de 90%, uma vez
ev = [(1000, fr.spawn(ABOSS, "mob", 1038, "Chefe", boss=2))]
for i, val in enumerate((30, 40, 80, 90, 99, 90, 99, 80, 90)):
    ev += [(1000 + i * 1000, fr.status(ABOSS, meter.RELIEVE_EFST, False)),
           (1000 + i * 1000, fr.status(ABOSS, meter.RELIEVE_EFST, True, 0, 0, val))]
crl = combat_of(fr.build(ME, ev)[0])
rel = [(b["t"], b["mech"], b.get("pct"), b.get("souls"), b.get("more")) for b in sorted(crl.boss_alerts.values(),
                                                                                        key=lambda b: b["t"])]
check(rel == [(4000, "relief", 90, 6, False)] and any("Aliviar muito alto, 6 almas ativas" in a[3] for a in crl.alerts),
      "Aliviar muito alto: avisa ao passar de 90%% com o número de Almas, sem repetir a cada oscilação -> %s" % rel)
# nasceu à vista sem Alívio (Defesa selada, Aliviar 0): o primeiro Alívio já é de uma Alma, então 90% = 9 Almas; o
# que só entrou na visão (0x09ff) já com 40% conta a partir dele
_rel = {}
for _stand, _vals in ((False, (10, 20, 30, 40, 50, 60, 70, 80, 90)), (True, (40, 50, 60, 70, 80, 90))):
    ev = [(0, fr.spawn(ABOSS, "mob", 1038, "Chefe", boss=2, stand=_stand))]
    for i, val in enumerate(_vals):
        ev += [(1000 + i * 1000, fr.status(ABOSS, meter.RELIEVE_EFST, False)),
               (1000 + i * 1000, fr.status(ABOSS, meter.RELIEVE_EFST, True, 0, 0, val))]
    _c = combat_of(fr.build(ME, ev)[0])
    _rel[_stand] = [(b["mech"], b.get("pct"), b.get("souls")) for b in _c.boss_alerts.values()]
check(_rel == {False: [("relief", 90, 9)], True: [("relief", 90, 5)]},
      "Aliviar muito alto: chefe nascido à vista sem Alívio (Defesa selada) conta todas as Almas; o que entrou na "
      "visão já com Alívio conta a partir dele -> %s" % _rel)

# --- mortes do Aquila: o golpe que matou, a explosão do Robovac e o golpe de fora da tela -----------
check(rrf.spawn_move(rrf.P_SPAWN_STAND, fr.spawn(MOB, "mob", 1002, "Poring", pos=(153, 155), stand=True))[1] == (153, 155)
      and rrf.spawn_move(rrf.P_SPAWN_IDLE, fr.spawn(MOB, "mob", 1002, "Poring", pos=(146, 161)))[1] == (146, 161)
      and rrf.parse_spawn(rrf.P_SPAWN_STAND, fr.spawn(MOB, "mob", 1002, "Poring", stand=True, boss=2)).boss == 2,
      "posição de quem aparece parado (0x09ff) e de quem nasce (0x09fe)")
REFLECT, CART, ROBO = meter.MAXPAIN_ATK, 153, 63000
base = [(0, fr.spawn(AQ, "mob", 21531, "Aquila", boss=2)), (100, fr.hp(100000, rrf.SP_MAXHP)), (110, fr.hp(100000))]
ev = base + [(5000, fr.skill_damage(ME, AQ, 1350000, hits=1)),
             (5000, fr.skill_damage(AQ, ME, 150000, skill=REFLECT, hits=1)),      # este mata (a vida cai ~1 s depois)
             (5400, fr.skill_damage(AQ, ME, 30000, skill=REFLECT, hits=1)),
             (5700, fr.skill_damage(AQ, ME, 2000, skill=CART, hits=1)),           # o último golpe, pequeno
             (6000, fr.vanish(ME, 1)), (9000, fr.status(AQ, meter.MAX_PAIN_EFST, False))]
ck = combat_of(fr.build(ME, ev)[0])
d = an.deaths(ck)[0]
card = an.death_card(ck, ME, 6000)
killg = next((g for g in card["sources"] if g["killing"]), {})
check(d["hit"] == 150000 and d["skill"] == meter.skill_name(REFLECT) and not d["unclear"] and d["overkill"] == 50000
      and killg.get("skill") == meter.skill_name(REFLECT) and (card["reflected"] or {}).get("dmg") == 1350000,
      "morte: vale o golpe que matou (reflexo de 150.000), não o último pequeno -> %s %s" % (d["skill"], d["hit"]))
mech = [(b["t"], b["mech"]) for b in sorted(ck.boss_alerts.values(), key=lambda b: b["t"]) if b.get("mech")]
check(mech == [(5000, "maxpain_on"), (9000, "maxpain_off")],
      "Dor Máxima usada fora da tela: o aviso sai no primeiro reflexo, uma vez, e fecha no fim -> %s" % mech)
ev = base + [(4990, fr.status(AQ, meter.MAX_PAIN_EFST, True, 10000, 10000, 1)),
             (5000, fr.skill_damage(AQ, ME, 500, skill=REFLECT, hits=1)),
             (5500, fr.skill_damage(AQ, ME, 500, skill=REFLECT, hits=1))]
ck = combat_of(fr.build(ME, ev)[0])
mech = [(b["t"], b["mech"]) for b in ck.boss_alerts.values() if b.get("mech")]
check(mech == [(4990, "maxpain_on")], "Dor Máxima vista pelo status: os reflexos não repetem o aviso -> %s" % mech)
ev = base + [(4500, fr.skill_damage(AQ, ME, 150000, skill=CART, hits=1)), (5800, fr.hp(90000)),   # viva 1,3 s depois
             (5900, fr.skill_damage(AQ, ME, 120000, skill=0, action=0)), (6000, fr.vanish(ME, 1))]
d = an.deaths(combat_of(fr.build(ME, ev)[0]))[0]
check(d["hit"] == 120000 and d["hp_before"] == 90000,
      "morte: golpe grande que não matou (a vítima aparece viva depois) não leva a culpa -> %s" % d["hit"])

robo = [(0, fr.spawn(ROBO, "mob", 20641, "Broken Robovac", pos=(150, 150))),
        (100, fr.hp(118000, rrf.SP_MAXHP)), (110, fr.hp(84646))]
ev = robo + [(0, fr.stop(ME, 153, 152)), (4000, fr.auto_attack(ROBO, ME, 3054)),
             (5000, fr.skill_use(ROBO, ROBO, meter.SELF_DESTRUCT)), (5000, fr.vanish(ROBO, 1)), (5000, fr.vanish(ME, 1))]
cb = combat_of(fr.build(ME, ev)[0])
d = an.deaths(cb)[0]
card = an.death_card(cb, ME, 5000)
killg = next((g for g in card["sources"] if g["killing"]), {})
boom = meter.skill_name(meter.SELF_DESTRUCT)
check(d["special"] == "boom" and d["skill"] == boom and "Broken Robovac" in d["killer"] and not d["no_hit"]
      and not d["unclear"] and d["hp_before"] == 84646 and cb.booms == [(5000, ROBO, (150, 150))]
      and killg.get("skill") == boom and card["sprite_mob"] == 20641
      and any(a[3].startswith("Você morreu: %s" % boom) for a in cb.alerts)
      and "sem número na tela" in tl.death_cause(d),
      "morte: a Autodestruição do Robovac colado vira a causa (não tem pacote de dano) -> %s" % tl.death_cause(d))
ev = robo + [(0, fr.stop(ME, 170, 170)), (5000, fr.skill_use(ROBO, ROBO, meter.SELF_DESTRUCT)), (5000, fr.vanish(ME, 1))]
d = an.deaths(combat_of(fr.build(ME, ev)[0]))[0]
check(d["special"] is None and d["no_hit"], "morte: explosão longe (20 células) não leva a culpa")

aq = [(0, fr.spawn(AQ, "mob", 21531, "Aquila", boss=2)), (100, fr.hp(118000, rrf.SP_MAXHP)), (110, fr.hp(111679)),
      (2000, fr.broadcast("ni0XDg"))]                                   # o éter amarelo acabou: sobrecarga
co = combat_of(fr.build(ME, aq + [(1000, fr.vanish(AQ, 0)), (32600, fr.vanish(ME, 1))])[0])
d = an.deaths(co)[0]
check(d["special"] == "offscreen" and d["overload_ms"] == 29600 and d["killer"].startswith("Aquila") and not d["no_hit"]
      and d["hp_before"] == 111679 and co.overloads == [[2000, None]] and co.in_sight(AQ, 31600) is False
      and "sobrecarga há 30 s" in tl.death_cause(d)
      and any("provável golpe de Aquila fora da tela" in a[3] for a in co.alerts),
      "morte: Aquila em sobrecarga e fora da tela vira a causa provável -> %s" % tl.death_cause(d))
d = an.deaths(combat_of(fr.build(ME, aq + [(32600, fr.vanish(ME, 1))])[0]))[0]
check(d["special"] is None and d["no_hit"], "morte: com o Aquila na tela, a morte sem golpe continua sem causa")
co = combat_of(fr.build(ME, aq + [(1000, fr.vanish(AQ, 0)), (20000, fr.broadcast("nS0XDg")), (32600, fr.vanish(ME, 1))])[0])
check(an.deaths(co)[0]["special"] is None and co.overloads == [[2000, 20000]] and co.overload_at(10000) == 8000
      and co.overload_at(25000) is None,
      "sobrecarga: os anúncios da sala abrem e fecham o período; fora dele o golpe de fora da tela não é palpite")

# --- nomes escondidos na imagem copiada e a imagem no formato da área de transferência ---------------
ev = [(0, fr.spawn(2501, "pc", 4252, "Fulano")), (0, fr.spawn(2502, "pc", 4252, "Beltrano")),
      (0, fr.spawn(2503, "pc", 4256, "Sicrano")), (0, fr.spawn(MOB, "mob", 1002, "Poring"))]
cn = combat_of(fr.build(ME, ev, player="Aria")[0])
meter.HIDE_NAMES = True
masked = [cn.name_of(a) for a in (2501, 2502, 2503, ME, MOB)]
meter.HIDE_NAMES = False
check(masked[0] != masked[1] and masked[0].endswith(" 1") and masked[1].endswith(" 2") and "Fulano" not in masked[0]
      and masked[2] == meter.job_name(4256) and masked[3] == meter.job_name(4302) and masked[4] == "Poring"
      and cn.name_of(2501) == "Fulano" and cn.name_of(ME) == "Aria",
      "copiar imagem sem nomes: cada jogador vira a classe (numerada se repete) -> %s" % masked)
import clipimg  # noqa: E402
px = bytes([1, 2, 3, 0, 4, 5, 6, 0, 7, 8, 9, 0, 10, 11, 12, 0])          # 2×2, de cima para baixo
blob = clipimg.dib(2, 2, px)
check(len(blob) == 40 + 16 and struct.unpack_from("<Iii", blob) == (40, 2, 2)
      and blob[40:] == bytes([7, 8, 9, 255, 10, 11, 12, 255, 1, 2, 3, 255, 4, 5, 6, 255])
      and clipimg.crop(2, 2, px, (1, 0, 2, 2)) == (1, 2, bytes([4, 5, 6, 0, 10, 11, 12, 0])),
      "copiar imagem: recorte e formato da área de transferência (de baixo para cima, opaco)")

# --- XP: missões (progresso da caça, entrega com manual e Kafra) e modo automático ------------------
ev = [(0, fr.status(ME, 250, True, 1800000, 1800000, 100)), (0, fr.status(ME, 1085, True, 600000000, 600000000, 0)),
      (1000, fr.quest_hunt([(5964, 59640, 1000, 640)])), (2000, fr.quest_hunt([(5964, 59640, 1000, 641), (7777, 1, 10, 3)])),
      (65000, fr.quest_done(5964)), (66000, fr.quest_done(4242)), (70000, fr.stop(ME, 1, 1))]
cq = combat_of(fr.build(ME, ev, xp=(7100, 0, 10 ** 12))[0])
hq = xpmod.hunts(cq)
qr = xpmod.quest_rows(cq, {})
eq = xpmod.estimate(cq, {})
check([(h["quest"], h["parts"]) for h in hq] == [(7777, [(3, 10)])] and 5964 not in cq.quest_hunts,
      "missões: o progresso da caça aparece e some quando a missão é entregue -> %s" % hq)
# 2.4.0: a missão de dois monstros manda o progresso de cada objetivo com o MESMO id de caça (o da missão); o que
# muda é a ordem do objetivo. Guardados só pelo id, um apagava o outro e a linha pulava entre as duas contagens
ev = [(1000, fr.quest_hunt([(21353, 21353, 20, 1, 1)])), (2000, fr.quest_hunt([(21353, 21353, 20, 1, 2)])),
      (3000, fr.quest_hunt([(21353, 21353, 20, 2, 1)])), (4000, fr.quest_hunt([(21353, 21353, 20, 3, 1)])),
      (5000, fr.quest_hunt([(21351, 21351, 20, 1, 2)])),      # só o 2º objetivo contou: o 1º existe, sem contagem
      (6000, fr.quest_hunt([(21632, 21632, 30, 30, 1)])),     # o 1º completo, sem a lista: não se afirma "pronta"
      (7000, fr.quest_hunt([])),                               # o pacote vazio do abate que não conta
      (8000, fr.stop(ME, 1, 1))]
ch = combat_of(fr.build(ME, ev)[0])
hs = xpmod.hunts(ch)
check([(h["quest"], h["parts"], xpmod.hunt_text(h), h["count"], h["goal"], h["full"], h["done"]) for h in hs]
      == [(21353, [(3, 20), (1, 20)], "3/20 · 1/20", 4, 40, False, False),
          (21351, [None, (1, 20)], "? · 1/20", 1, 20, False, False),
          (21632, [(30, 30)], "30/30", 30, 30, False, False)]
      and xpmod.hunt_view(ch) == (hs, []) and [xpmod.hunt_frac(h) for h in hs] == [0.1, 0.025, 1.0] and [xpmod.hunt_sum(h) for h in hs] == ["4/40", None, None],
      "missões: cada objetivo da caça com a contagem dele (o mesmo id de caça, ordens 1 e 2), o objetivo que se sabe "
      "que existe sem ter contado vira '?', e sem a lista do jogo a missão não é dada como pronta -> %s"
      % [(h["quest"], xpmod.hunt_text(h), h["done"]) for h in hs])
# com a lista do jogo (ao entrar no mapa) e a missão aceita na gravação: os objetivos inteiros, também o que ainda
# não contou; a missão com tudo completo fica pronta para entregar e sai quando é entregue
ev = [(0, fr.quest_list([(21353, [(1, 1675, 0, 20), (2, 1676, 5, 20)]), (21632, [(1, 1384, 29, 30), (2, 1385, 30, 30)]),
                         (19016, [(1, 10363, 7, 120, "prt_prison")]), (555, []), (8888, [(1, 1002, 3, 9)])])),
      (1000, fr.quest_hunt([(21353, 21353, 20, 1, 1)])),
      (2000, fr.quest_hunt([(21632, 21632, 30, 30, 1)])),
      (3000, fr.quest_hunt([(19016, 19016, 120, 8, 1)])),
      (4000, fr.quest_add(7001, [(1, 1002), (2, 1113)])),
      (4000, fr.quest_goals([(7001, 1002, 10, 0), (7001, 1113, 5, 0)])),
      (5000, fr.quest_hunt([(7001, 7001, 5, 1, 2)])),
      (6000, fr.stop(ME, 1, 1))]
ch = combat_of(fr.build(ME, ev)[0])
hs = xpmod.hunts(ch)
live, ready = xpmod.hunt_view(ch)
check([(h["quest"], xpmod.hunt_text(h), h["count"], h["goal"], h["full"], h["done"]) for h in hs]
      == [(21353, "1/20 · 5/20", 6, 40, True, False), (21632, "30/30 · 30/30", 60, 60, True, True),
          (19016, "8/120", 8, 120, True, False), (7001, "0/10 · 1/5", 1, 15, True, False)]
      and hs[0]["mobs"] == [1675, 1676] and hs[2]["places"] == ["prt_prison"]
      and xpmod.hunt_targets(hs[2]) == [xpmod.map_title("prt_prison") or "prt_prison"]
      and xpmod.hunt_targets(hs[3]) == [meter.monster_name(1002), meter.monster_name(1113)]
      and [h["quest"] for h in live] == [21353, 19016, 7001] and [h["quest"] for h in ready] == [21632]
      and 8888 in ch.quest_goals and 8888 not in ch.quest_hunts,
      "missões: com a lista do jogo os objetivos vêm inteiros (o que não contou aparece 0/20), o alvo de cada um é "
      "conhecido (monstro ou o mapa inteiro), a missão aceita na gravação traz os dela, a completa fica pronta para "
      "entregar e a que não contou nesta gravação não aparece -> %s"
      % [(h["quest"], xpmod.hunt_text(h), h["full"], h["done"]) for h in hs])
ch = combat_of(fr.build(ME, ev[:-1] + [(5500, fr.quest_hunt([(21353, 21353, 20, 20, 1)])),
                                       (5600, fr.quest_done(21632)), (6000, fr.stop(ME, 1, 1))])[0])
hs = xpmod.hunts(ch)
check([(h["quest"], xpmod.hunt_text(h)) for h in hs] == [(21353, "✓ · 5/20"), (19016, "8/120"), (7001, "0/10 · 1/5")]
      and 21632 not in ch.quest_goals and xpmod.hunt_view(ch)[1] == [],
      "missões: o objetivo completo vira ✓ enquanto outro falta, e a missão entregue sai -> %s"
      % [(h["quest"], xpmod.hunt_text(h)) for h in hs])
# a aba mostra as caças deste mapa, sempre na ordem em que começaram (no máximo as que contaram por último); em
# outro mapa sem caça nenhuma, as dos últimos 10 min; a largada em outro mapa sai quando outra conta aqui
ev = [(1000, fr.quest_hunt([(101, 101, 20, 1)])), (2000, fr.quest_hunt([(102, 102, 20, 1)])),
      (3000, fr.quest_hunt([(103, 103, 20, 1)])), (4000, fr.quest_hunt([(104, 104, 20, 1)])),
      (5000, fr.quest_hunt([(101, 101, 20, 2)])), (6000, fr.stop(ME, 1, 1))]
away = ev[:-1] + [(20000, fr.map_move("prontera", 150, 150)), (20500, fr.stop(ME, 150, 150))]
ch = combat_of(fr.build(ME, ev)[0])
here_v = [[h["quest"] for h in xpmod.hunt_view(ch, n)[0]] for n in (6, 3)]
ch = combat_of(fr.build(ME, away + [(500000, fr.stop(ME, 150, 151))])[0])
soon_v = [h["quest"] for h in xpmod.hunt_view(ch)[0]]
ch = combat_of(fr.build(ME, away + [(700000, fr.stop(ME, 150, 151))])[0])
late_v = [h["quest"] for h in xpmod.hunt_view(ch)[0]]
ch = combat_of(fr.build(ME, away + [(30000, fr.quest_hunt([(105, 105, 20, 1)])), (40000, fr.stop(ME, 150, 151))])[0])
other_v = [h["quest"] for h in xpmod.hunt_view(ch)[0]]
check(here_v == [[101, 102, 103, 104], [101, 103, 104]] and soon_v == [101, 102, 103, 104] and late_v == []
      and other_v == [105] and [h["quest"] for h in xpmod.hunts(ch)] == [101, 102, 103, 104, 105]
      and xpmod.HUNT_ROWS == 6,
      "missões: a aba mostra as caças deste mapa na ordem em que começaram (sem lugar para todas, as que contaram por "
      "último); fora do mapa elas ficam 10 min e saem quando outra caça conta no mapa novo -> %s %s %s %s"
      % (here_v, soon_v, late_v, other_v))
check(rrf.parse_quest_list(fr.quest_list([(1, [(1, 1002, 0, 5)])])[:-3]) == []
      and rrf.parse_quest_add(fr.quest_add(4242)) == (4242, [])
      and rrf.parse_quest_add(fr.quest_add(7, [(1, 1002), (2, 10363, "prt_q")]))
      == (7, [(7, 1, 1002, 0, None), (7, 2, 10363, 0, "prt_q")])
      and len(fr.quest_add(7, [(1, 1002)])) == 155,
      "missões: a lista que não fecha na conta é ignorada; a missão aceita traz os objetivos (monstro ou mapa)")
check([q["quest"] for q in qr] == [5964, 4242] and qr[0]["mult"] == 2.5 and qr[0]["xp"] == 1396693600 * 2.5
      and qr[1]["xp"] is None and eq["quest_xp"] == 3491734000 and eq["xp"] == 3491734000 and eq["kill_xp"] == 0
      and eq["quests_unknown"] == 1 and eq["per_min"] == 0 and xpmod.quests_uncounted(cq, {}) == 1,
      "missões: a XP do Jantar do Diabo (tabela) entra na estimativa com manual 100%% e Kafra (×2,5), fora do ritmo "
      "dos abates; a de recompensa desconhecida fica de fora e a tela avisa -> %s"
      % [(q["quest"], q["mult"], q["xp"]) for q in qr])
check(xpmod.quest_base(4242, {"xp_quests": {"4242": {"base": 1000, "rule": 2}}}) == 1000
      and xpmod.quest_base(4242, {}) is None
      and xpmod.quest_base(5964, {"xp_quests": {"5964": {"base": 7, "rule": 2}}}) == 7
      and xpmod.quest_base(5964, {"xp_quests": {"5964": {"base": 7}}}) == 1396693600
      and xpmod.quest_base(4242, {"xp_quests": {"4242": {"base": 1000}}}) is None
      and xpmod._quest_partners({"xp_quests": {"4242": {"base": 1, "with": [4243]}}}, 4242) == set()
      and xpmod._quest_partners({"xp_quests": {"4242": {"base": 1, "with": [4243], "rule": 2}}}, 4242) == {4243},
      "missões: a recompensa aprendida vale no lugar da tabela; a aprendida com a regra de antes (sem a marca da "
      "regra) deixa de valer, e a tabela volta até a próxima medida")
# bônus da missão (2026-12-07): 1 + evento do servidor + VIP + Cetro + Kafra + manual, somados; Njord, itens, Milagre
# e spotlight não entram (medido com a XP exata da rede: recompensa do jogo × 3,0 com evento 100, VIP, Cetro e Kafra;
# o Jantar do Diabo capturado pagou 5.586.774.400 = 1.396.693.600 × 4,0 com o manual de 100 a mais)
on = [(0, 10 ** 9, 0)]
qw = {"vip": on, "scepter": on, "kafra": on, "manual": [(0, 10 ** 9, 100)], "njord": [(0, 10 ** 9, 60)],
      "gear": [(0, 10 ** 9, 65)], "miracle": on, "spot": [(0, 10 ** 9, 20)]}
qs4 = xpmod.settings({"xp_bonuses": {"server": {"on": True, "pct": 100}}})
qw_h = {"vip": on, "scepter": on, "kafra": on, "manual": [(0, 10 ** 9, 50)], "gear": [(0, 10 ** 9, 15)]}
got = (xpmod.quest_mult(1000, qw, qs4), xpmod.quest_mult(1000, qw_h, qs4),
       xpmod.quest_base(3477, {}), xpmod.quest_base(8663, {}), xpmod.quest_base(8665, {}), xpmod.quest_base(5964, {}))
got_off = (xpmod.quest_mult(1000, qw, xpmod.settings({})), xpmod.quest_mult(1000, {"njord": [(0, 10 ** 9, 60)],
                                                                                 "gear": [(0, 10 ** 9, 65)],
                                                                                 "miracle": on}, xpmod.settings({})))
check(got == (4.0, 3.5, 148560.0, 165480.0, 165480.0, 1396693600.0) and round(1396693600 * got[0]) == 5586774400
      and got_off == (3.0, 1.0),
      "missões: bônus de missão = 1 + evento + VIP + Cetro + Kafra + manual, somados (4,0 e 3,5; sem o evento "
      "marcado 3,0); Njord, itens, Milagre e spotlight não entram (1,0); Sociedade de Monstros pela tabela (a 8663 do "
      "LATAM é a 8665 do rAthena) -> %s %s" % (got, got_off))
# o nível do monstro para a penalidade é o que o jogo mandou no pacote de aparecer (o LATAM tem monstros com outro
# nível que a tabela: os Ursinhos da Ilusão, 160 no jogo e 155 no rAthena); sem ele, o da tabela
_pl = bytearray(fr.spawn(52501, "mob", 1124, "Goblin"))
struct.pack_into("<h", _pl, 68, 245)
c_lv = combat_of(fr.build(ME, [(0, bytes(_pl)), (300, fr.skill_damage(ME, 52501, 5000)), (400, fr.vanish(52501, 1))],
                          xp=(7103, 0, 10 ** 12))[0])
c_tb = combat_of(fr.build(ME, [(0, fr.spawn(52502, "mob", 1124, "Goblin")), (300, fr.skill_damage(ME, 52502, 5000)),
                               (400, fr.vanish(52502, 1))], xp=(7104, 0, 10 ** 12))[0])
r_lv, r_tb = xpmod.kills(c_lv)[0][0], xpmod.kills(c_tb)[0][0]
_gob = xpmod.MOB_EXP[1124][0]
check(c_lv.mob_levels == {1124: 245} and r_lv["lv"] == 245 and r_lv["pen"] == xpmod.penalty(5)
      and c_tb.mob_levels == {} and r_tb["lv"] == _gob and r_tb["pen"] == xpmod.penalty(_gob - 240)
      and r_lv["pen"] != r_tb["pen"],
      "XP: a penalidade de nível usa o nível que o jogo mandou no pacote do monstro (245: %s%%), e o da tabela quando "
      "ele não veio (%d: %s%%)" % (r_lv["pen"], _gob, r_tb["pen"]))
check(xpmod.MOB_EXP[20255] == [160, 85458, 72755] and xpmod.MOB_EXP[20257][:2] == [162, 87969]
      and xpmod.MOB_EXP[20259][:2] == [157, 82950] and xpmod.MOB_EXP[20262][:2] == [158, 83897]
      and all(xpmod.latam_level(m) == xpmod.MOB_EXP[m][0] for m in (20255, 20256, 20257, 20258, 20259, 20262))
      and not xpmod.foreign_map("ein_d02_i"),
      "XP: os Ursinhos da Ilusão com o nível do jogo no LATAM e a XP medida (replays de leveling de 2026-12-06: a "
      "lista dava um terço do real); o mapa deixa de ser 'de outra versão'")
# a missão que sobe o nível pode chegar milissegundos ANTES do pacote da subida: a sobra dela está no nível novo, e o
# trecho que começa ali não é limpo (media 2,8 vezes a lista e calibrava o mapa)
e_lo = [(99982, fr.quest_done(4253)), (100000, fr.hp(241, rrf.SP_BASELEVEL)), (200000, fr.hp(242, rrf.SP_BASELEVEL))]
c_lo = combat_of(fr.build(ME, e_lo, xp=(7105, 0, 10 ** 12))[0])
cfg_lo = {"xp_mode": "lista"}
check(xpmod.quest_in(c_lo, 0, 100000) and xpmod.quest_in(c_lo, 100000, 200000)
      and not xpmod.quest_in(c_lo, 100001, 200000)
      and xpmod._at_levelup(100000, 99982) and xpmod._at_levelup(100000, 100023)
      and not xpmod._at_levelup(100000, 99900) and not xpmod._at_levelup(100000, 99982, False)
      and not xpmod.learn_quests(c_lo, cfg_lo, [(100000, 200000, 5000, "1")]) and "xp_quests" not in cfg_lo,
      "missões: a entrega que chega 18 ms antes do pacote da subida conta para os dois níveis em volta dela (a sobra "
      "passa para o novo sem aparecer), e o trecho que começa nela não ensina a missão")
# missão de espera ("[Espera] Refeição do Diabo"): sai da lista sem dar XP, não é entrega nem tira o trecho da calibração
ew = [(0, fr.spawn(52401, "mob", 1124, "Goblin")), (300, fr.skill_damage(ME, 52401, 5000)), (400, fr.vanish(52401, 1)),
      (1000, fr.quest_done(5961))]
cw2 = combat_of(fr.build(ME, ew, xp=(7101, 0, 10 ** 12))[0])
check(xpmod.quest_wait(5961) and xpmod.quest_rows(cw2, {}) == [] and xpmod.quests_uncounted(cw2, {}) == 0
      and not xpmod.quest_in(cw2, 0, 2000) and xpmod.quest_in(cq, 0, 70000),
      "missões: o fim de uma espera não é entrega (não avisa nem tira o trecho da calibração)")
# aprender: real − abates − outras missões; a desconhecida aprende, a conhecida só muda se errar mais de 15%
el = [(0, fr.spawn(52411, "mob", 1124, "Goblin")), (300, fr.skill_damage(ME, 52411, 5000)), (400, fr.vanish(52411, 1)),
      (1000, fr.quest_done(4242)),
      (2000, fr.spawn(52412, "mob", 1124, "Goblin")), (2300, fr.skill_damage(ME, 52412, 5000)), (2400, fr.vanish(52412, 1)),
      (2500, fr.quest_done(3477))]
cl2 = combat_of(fr.build(ME, el, xp=(7102, 0, 10 ** 12))[0])
k1, k2 = xpmod._list_xp(cl2, {}, (0, 1500)), xpmod._list_xp(cl2, {}, (1900, 3000))
cfg_q = {"xp_mode": "lista"}
xpmod.learn_quests(cl2, cfg_q, [(0, 1500, k1 + 900, "0"), (1900, 3000, k2 + 148560 * 1.1, "1")])
learned1 = dict(cfg_q["xp_quests"])
xpmod.learn_quests(cl2, cfg_q, [(1900, 3000, k2 + 148560 * 1.5, "1")])
check(k1 and k2 and learned1 == {"4242": {"base": 900, "level": 240, "mult": 1.0, "rule": 2}}
      and cfg_q["xp_quests"]["3477"]["base"] == round(148560 * 1.5),
      "missões: aprende a recompensa desconhecida (900); a da tabela fica se o medido conferir (+10%%) e é trocada "
      "se errar mais (+50%%) -> %s %s" % (learned1, cfg_q.get("xp_quests")))
mq = xpmod._measure_log(cq, {}, 0, 70000, 1000, 1.0, "m", "x#0", "2026-11-17 10:00")
check(mq["quests"] == [5964, 4242] and mq["quest_at"] == [[5964, {"manual": 100, "kafra": 50}],
                                                          [4242, {"manual": 100, "kafra": 50}]],
      "registro de aprendizado: cada entrega de missão leva os bônus ativos no instante (manual 100%% e Kafra) -> %s"
      % mq.get("quest_at"))
check(xpmod.factor(cq, {})[1][0] == "auto" and xpmod.factor(cq, {"xp_mode": "lista"})[1][0] == "lista",
      "XP: sem nada escolhido o modo é o automático (aproximado até haver medida)")
xpmod.MAX_AGE_S = None                       # nos testes as gravações são antigas
# um teste antes deste aponta o programa para a pasta do jogo (o replay 0114): a lista de itens dele carrega em
# segundo plano e, logo depois de uma atualização do jogo (refaz o cache), ainda não está pronta na hora da
# calibração (que então não mede nada). Espera a lista, como o programa faz ao vivo.
_t0 = time.time()
while not xpmod.gear_ready() and time.time() - _t0 < 60:
    time.sleep(0.05)
# o manual que já estava ativo no começo do replay comum vem sem o valor, só com a duração: 1 hora é a Kafra dos
# Biscoitos (+200%); outra aplicação da mesma duração na mesma gravação diz o valor; o digitado ou o último visto valem
# quando combinam com a duração
def _manual_c(buffs, events=()):
    data = fr.build(ME, list(events) + [(60000, fr.hp(100))], xp=(7100, 1000, 10 ** 9), buffs=buffs)[0]
    hh = rrf.Header(data)
    cm = meter.Combat(rrf.Session(hh, data), 10000)
    cm.start_statuses(rrf.statuses_at_start(hh, data))
    rr = rrf.StreamReader(hh.keys, rrf.WANTED)
    cm.feed(rr.feed(data[hh.stream_offset:]), rr.last_time)
    return cm


_H, _M30 = 3600000, 1800000
_cm1 = _manual_c([(250, 3000000, _H, 3100000)])
_cm2 = _manual_c([(250, 1500000, _M30, 1600000)])
_cm3 = _manual_c([(250, 20000, _H, 30000)], [(20500, fr.status(ME, 250, False)),
                                             (21000, fr.status(ME, 250, True, _H, _H, 100))])
_cm4 = _manual_c([(250, 20000, _M30, 30000)], [(20500, fr.status(ME, 250, False)),
                                               (21000, fr.status(ME, 250, True, _H, _H, 200))])
_mp = lambda cm, cfg, t: xpmod.parts_at(t, xpmod.windows(cm, cfg), xpmod.settings(cfg, cm))["p"]
check(_cm1.status_full.get((250, 0)) == _H and _mp(_cm1, {}, 1000) == 200.0
      and _mp(_cm1, {"xp_manual_last": {"7100": 100}}, 1000) == 100.0
      and _mp(_cm1, {"xp_manual_last": {"7100": 50}}, 1000) == 200.0
      and _mp(_cm1, {"xp_bonuses": {"manual": {"pct": 100}}}, 1000) == 100.0,
      "XP: o manual de 1 hora já ativo no começo do replay vale +200%% (a Kafra dos Biscoitos), ou +100%% se foi o "
      "último visto ou o digitado; o de +50%% não dura 1 hora -> %s" % _mp(_cm1, {}, 1000))
check(_mp(_cm2, {}, 1000) == 50.0 and _mp(_cm2, {"xp_manual_last": {"7100": 200}}, 1000) == 50.0
      and _mp(_cm2, {"xp_manual_last": {"7100": 100}}, 1000) == 100.0,
      "XP: o manual de 30 min já ativo no começo vale +50%%, ou +100%% se foi o último visto; +200%% não cabe em 30 "
      "min -> %s" % _mp(_cm2, {}, 1000))
check(_mp(_cm3, {}, 1000) == 100.0 and _mp(_cm3, {}, 30000) == 100.0
      and _mp(_cm4, {}, 1000) == 50.0 and _mp(_cm4, {}, 30000) == 200.0,
      "XP: outra aplicação da mesma duração na mesma gravação diz o valor do manual do começo (1 hora a +100%%); de "
      "outra duração, não -> %s %s" % (_mp(_cm3, {}, 1000), _mp(_cm4, {}, 1000)))
# o mapa marcado como spotlight durante um Monster Spotlight da lista vale só nas gravações do período dele
_sp_old, xpmod.SPOT_EVENTS = xpmod.SPOT_EVENTS, [(xpmod.datetime.date(2026, 11, 10), xpmod.datetime.date(2026, 12, 8), {1002: 50.0})]
_sp_cfg = {"xp_spot": {"jor_ab02": {"pct": 20.0, "when": "2026-11-15", "auto": False},
                       "gl_cas01_": {"pct": 20.0, "when": "2026-12-14", "auto": False}}}


class _SpC:
    def __init__(self, *day):
        self.session = type("S", (), {"recorded_at": day + (10, 0, 0)})()


check(xpmod.spot_maps(_sp_cfg) == {"jor_ab02": 20.0, "gl_cas01_": 20.0}
      and xpmod.spot_maps(_sp_cfg, _SpC(2026, 12, 8)) == {"jor_ab02": 20.0, "gl_cas01_": 20.0}
      and xpmod.spot_maps(_sp_cfg, _SpC(2026, 12, 9)) == {"gl_cas01_": 20.0}
      and xpmod.spot_maps(_sp_cfg, _SpC(2026, 11, 9)) == {"gl_cas01_": 20.0}
      and xpmod.spot_ended(_sp_cfg, "jor_ab02", xpmod.datetime.date(2026, 12, 14)) == xpmod.datetime.date(2026, 12, 8)
      and xpmod.spot_ended(_sp_cfg, "jor_ab02", xpmod.datetime.date(2026, 12, 1)) is None
      and xpmod.spot_ended(_sp_cfg, "gl_cas01_", xpmod.datetime.date(2027, 6, 1)) is None,
      "XP: o mapa marcado durante um Monster Spotlight da lista vale só no período dele (a marca de novembro não "
      "conta em 09/12); o marcado fora de um evento conhecido vale até desmarcar -> %s"
      % xpmod.spot_maps(_sp_cfg, _SpC(2026, 12, 9)))
xpmod.SPOT_EVENTS = _sp_old
check(any(ev[1] == xpmod.datetime.date(2026, 12, 8) for ev in xpmod.SPOT_EVENTS),
      "XP: o Monster Spotlight de novembro vale até a manutenção de 08/12 (medido: às 14h do dia 8 ainda rendia)")
cfgm = {}
check(xpmod.remember_manual(cq, cfgm) and cfgm["xp_manual_last"] == {"7100": 100}
      and xpmod.settings(cfgm, cq)["manual"]["last"] == 100 and not xpmod.remember_manual(cq, cfgm),
      "XP: o %% do último manual visto fica guardado para o personagem -> %s" % cfgm)
wm = {"manual": [(0, 100, 0)]}
check(xpmod.bonus_at(10, wm, xpmod.settings(cfgm, cq)) == 100 and xpmod.bonus_at(10, wm, xpmod.settings({})) == 50,
      "XP: manual já ativo no começo usa o último %% visto, senão o digitado")


# alvo da Oposição guardado no personagem: o replay só mostra a marca quando a Oposição é usada, mas no jogo ela fica
# até outra entrar na mesma casa. A marca feita numa gravação vale nas seguintes (não nas de antes), até a troca
class _MkS:
    def __init__(self, at, gid):
        self.recorded_at, self.gid = at, gid


class _Mk:
    def __init__(self, at, marks=(), gid=7300):
        self.session, self.hate_marks, self.now = _MkS(at, gid), list(marks), 600000


cfgk = {}
wk = {"vip": [(0, 10 ** 9, 0)]}


def _mk_gain(c, mob, t=5000):
    return round(xpmod.factor_at(t, wk, setm, mob, xpmod.marks_of(c, cfgk)) / xpmod.factor_at(t, wk, setm), 3)


mk1 = _Mk((2026, 11, 25, 19, 58, 15), [(331373, 1, 20177, False)])     # marcou como Lunar aos 5:31 do dia 25
mk2 = _Mk((2026, 11, 25, 20, 15, 52))                                    # a gravação seguinte não mostra a marca
mk0 = _Mk((2026, 11, 25, 19, 44, 27))                                    # gravação de antes da marca
mkx = _Mk((2026, 11, 25, 21, 0, 0), gid=7301)                            # outro personagem
k_before = _mk_gain(mk2, 20177)
k_saved = xpmod.remember_marks(mk1, cfgk)
k_store = cfgk.get("xp_marks")
k_after = [_mk_gain(mk2, 20177), _mk_gain(mk2, 20179), _mk_gain(mk0, 20177), _mk_gain(mkx, 20177),
           _mk_gain(mk1, 20177, 300000), _mk_gain(mk1, 20177, 400000)]
k_again = xpmod.remember_marks(mk1, cfgk) or xpmod.remember_marks(mk2, cfgk)
check(k_before == 1.0 and k_saved and k_store == {"7300": {"1": [20177, int(xpmod._seconds(mk1.session.recorded_at)
                                                                             + 331.373)]}}
      and k_after == [1.5, 1.0, 1.0, 1.0, 1.0, 1.5] and not k_again,
      "XP: o alvo da Oposição marcado numa gravação vale nas seguintes do personagem (Lunar ×1,5 no dia 25), não nas "
      "de antes nem em outro personagem -> %s %s %s %s" % (k_before, k_saved, k_store, k_after))
mk3 = _Mk((2026, 11, 27, 10, 0, 0), [(60000, 1, 20179, False)])         # trocou a marca Lunar à 1:00
k_mid = [_mk_gain(mk3, 20177), _mk_gain(mk3, 20177, 90000), _mk_gain(mk3, 20179), _mk_gain(mk3, 20179, 90000)]
k_new = xpmod.remember_marks(mk3, cfgk)
mk4 = _Mk((2026, 11, 29, 8, 0, 0))
mk5 = _Mk((2026, 12, 1, 8, 0, 0), [(70000, 1, 20179, True)])            # tentou de novo: "já marcado"
k_later = [_mk_gain(mk4, 20179), _mk_gain(mk4, 20177)]
k_keep = (xpmod.remember_marks(mk5, cfgk), cfgk["xp_marks"]["7300"]["1"][0])
mk6 = _Mk((2026, 11, 25, 0, 0, 0), [(107000, 2, 20175, False), (671000, 2, 20175, True)], gid=7302)
k_conf = [round(xpmod.factor_at(t, wk, setm, 20175, xpmod.marks_of(mk6)) / xpmod.factor_at(t, wk, setm), 3)
          for t in (50000, 200000, 700000)]
check(k_mid == [1.5, 1.0, 1.0, 1.5] and k_new and k_later == [1.5, 1.0] and k_keep == (False, 20179)
      and k_conf == [1.0, 2.0, 2.0],
      "XP: a marca guardada vale até a gravação mostrar outra na mesma casa; a nova fica guardada, um \"já marcado\" "
      "depois não muda nada, e o \"já marcado\" que vem depois de marcar na mesma gravação não volta ao começo -> "
      "%s %s %s %s %s" % (k_mid, k_new, k_later, k_keep, k_conf))
with tempfile.TemporaryDirectory() as tmp2:
    # 3 abates de 37 de XP pela lista sem evento (111); a gravação seguinte mostra +333 = ×3: evento de +200%
    ev = []
    for i, aid in enumerate((52001, 52002, 52003)):
        ev += [(i * 300000, fr.spawn(aid, "mob", 1122, "Goblin")), (i * 300000 + 200, fr.skill_damage(ME, aid, 5000)),
               (i * 300000 + 400, fr.vanish(aid, 1))]
    for name, date, exp, events in (("a.rrf", (2026, 11, 5, 19, 35, 0), 1000, ev),
                                    ("b.rrf", (2026, 11, 5, 19, 45, 40), 1000 + 333, [])):
        with open(os.path.join(tmp2, name), "wb") as f:
            f.write(fr.build(ME, events, date=date, xp=(7100, exp, 10 ** 9))[0])
    rfa = meter.ReplayFile(os.path.join(tmp2, "a.rrf"))
    rfa.poll(max_bytes=1 << 30)
    cfga = {}
    corr = xpmod.calibrate(rfa.combat, cfga, meter.xp_after)
    esta = xpmod.estimate(rfa.combat, cfga)
    check(xpmod.settings(cfga, rfa.combat)["server"] == {"on": True, "pct": 200.0}
          and cfga["xp_server_band"] == {"200+": {"on": True, "pct": 200, "auto": True, "since": "2026-11-05 19:35"}}
          and corr == 1.0
          and round(esta["xp"]) == 333 and esta["source"][0] == "medido",
          "XP automática: o evento do servidor (+200%%) sai da XP exata e a lista fecha sozinha -> %s %s" % (
              cfga.get("xp_server_band"), corr))
    cfgl = {"xp_mode": "lista"}
    xpmod.calibrate(rfa.combat, cfgl, meter.xp_after)
    check("xp_bonuses" not in cfgl, "XP: no modo \"pela lista\" o programa não mexe no evento do servidor")
# mapa que rende mais (spotlight): a mesma gravação (111 pela lista), mas a seguinte mostra +133 = lista × 1,20
for tag, gain in (("spot", 133), ("plain", 111)):
    with tempfile.TemporaryDirectory() as tmp3:
        for name, date, exp, events in (("a.rrf", (2026, 11, 5, 19, 35, 0), 1000, ev),
                                        ("b.rrf", (2026, 11, 5, 19, 45, 40), 1000 + gain, [])):
            with open(os.path.join(tmp3, name), "wb") as f:
                f.write(fr.build(ME, events, date=date, xp=(7100, exp, 10 ** 9))[0])
        rfs = meter.ReplayFile(os.path.join(tmp3, "a.rrf"))
        rfs.poll(max_bytes=1 << 30)
        here = xpmod.map_key(rfs.combat.map)
        if tag == "spot":
            cfgs = {}
            corr = xpmod.calibrate(rfs.combat, cfgs, meter.xp_after)
            ests = xpmod.estimate(rfs.combat, cfgs)
            check(not cfgs.get("xp_spot") and "xp_bonuses" not in cfgs and abs(corr - 133 / 111.0) < 0.01
                  and round(ests["xp"]) == 133 and cfgs["xp_corr"]["7100"]["samples"][0][4] == here
                  and xpmod.own_samples(rfs.combat, cfgs) == 1,
                  "XP automática: XP exata = lista × 1,20 vira a correção deste mapa (nenhuma marca de mapa, e o "
                  "evento do servidor fica como está) -> %s %s" % (cfgs.get("xp_spot"), corr))
            lst = xpmod.estimate(rfs.combat, {"xp_mode": "lista", "xp_spot": {here.upper(): {"pct": 20}}})["xp"]
            off = xpmod.estimate(rfs.combat, {"xp_mode": "lista", "xp_spot": {here: {"pct": 20}},
                                              "xp_bonuses": {"spot": {"on": False, "pct": 20}}})["xp"]
            other = xpmod.estimate(rfs.combat, {"xp_mode": "lista", "xp_spot": {"outro_mapa": {"pct": 20}}})["xp"]
            check(abs(lst - 111 * 1.2) < 1e-6 and round(off) == 111 and round(other) == 111,
                  "XP: o spotlight multiplica tudo, só no mapa marcado e só com o bônus ligado -> %s %s %s"
                  % (lst, off, other))
        else:
            cfgu = {"xp_spot": {here: {"pct": 20, "when": "2026-11-01", "auto": True}}}
            xpmod.calibrate(rfs.combat, cfgu, meter.xp_after)
            cfgk = {"xp_spot": {here: {"pct": 20, "when": "2026-11-01", "auto": False}}}
            xpmod.calibrate(rfs.combat, cfgk, meter.xp_after)
            check(not cfgu.get("xp_spot") and here in cfgk["xp_spot"],
                  "XP automática: a marca de spotlight posta pelo programa (versões anteriores) sai; a feita à mão "
                  "fica -> %s %s" % (cfgu.get("xp_spot"), cfgk.get("xp_spot")))
# spotlight de +50% (mapas de nível mais baixo): com o evento do servidor em 50% a lista dá 166,5; +250 = x1,5
with tempfile.TemporaryDirectory() as tmp5:
    for name, date, exp, events in (("a.rrf", (2026, 11, 5, 19, 35, 0), 1000, ev),
                                    ("b.rrf", (2026, 11, 5, 19, 45, 40), 1000 + 250, [])):
        with open(os.path.join(tmp5, name), "wb") as f:
            f.write(fr.build(ME, events, date=date, xp=(7100, exp, 10 ** 9))[0])
    rf5 = meter.ReplayFile(os.path.join(tmp5, "a.rrf"))
    rf5.poll(max_bytes=1 << 30)
    here5 = xpmod.map_key(rf5.combat.map)
    cfg5 = {"xp_bonuses": {"server": {"on": True, "pct": 50}}}
    xpmod.calibrate(rf5.combat, cfg5, meter.xp_after)
    cfg6 = {"xp_bonuses": {"server": {"on": True, "pct": 50}},
            "xp_spot": {here5: {"pct": 20, "when": "2026-11-01", "auto": True}}}
    xpmod.calibrate(rf5.combat, cfg6, meter.xp_after)
    cfg7 = {"xp_bonuses": {"server": {"on": True, "pct": 50}},
            "xp_spot": {here5: {"pct": 20, "when": "2026-11-01", "auto": False}}}
    xpmod.calibrate(rf5.combat, cfg7, meter.xp_after)
    custom = xpmod.estimate(rf5.combat, {"xp_mode": "lista", "xp_spot": {here5: {"pct": 75}}})["xp"]
    c5 = xpmod.stored_correction(rf5.combat, cfg5, here5)
    c6 = xpmod.stored_correction(rf5.combat, cfg6, here5)
    c7 = xpmod.stored_correction(rf5.combat, cfg7, here5)
    check(not cfg5.get("xp_spot") and xpmod.settings(cfg5, rf5.combat)["server"]["pct"] == 50
          and abs(c5[0] - 250 / 166.5) < 1e-3
          and not cfg6.get("xp_spot") and abs(c6[0] - 250 / 166.5) < 1e-3
          and cfg7["xp_spot"][here5]["pct"] == 20 and abs(c7[0] - 250 / (166.5 * 1.2)) < 1e-3
          and abs(custom - 111 * 1.75) < 1e-6 and 20.0 in xpmod.SPOT_CHOICES and 50.0 in xpmod.SPOT_CHOICES,
          "XP automática: mapa que rende +50%% aprende ×1,5 (o evento do servidor fica); a marca automática antiga "
          "sai, a feita à mão fica e a correção é sobre ela; qualquer %% digitado vale -> %s %s %s" % (c5, c6, c7))
# cada abate usa a correção do mapa em que aconteceu; mapa sem medida usa o normal do personagem (o grupo de mapas
# que rendem menos: o spotlight só aumenta a XP)
cfgm = {"xp_mode": "medido", "xp_corr": {"7300": {"samples": [
    [2.0, 100, "2026-11-05 10:00", "x#0", "prt_fild08"], [1.0, 100, "2026-11-05 10:00", "y#0", "outro_mapa"]]}}}
evm2 = []
for i, aid in enumerate((53101, 53102)):
    evm2 += [(i * 60000, fr.spawn(aid, "mob", 1124, "Goblin")), (i * 60000 + 300, fr.skill_damage(ME, aid, 5000)),
             (i * 60000 + 400, fr.vanish(aid, 1))]
evm2.insert(3, (30000, fr.map_move("pay_fild01", 100, 100)))
cmm = combat_of(fr.build(ME, evm2, xp=(7300, 0, 10 ** 9))[0])
rows_m = [r["total"] for r in xpmod.estimate(cmm, cfgm)["rows"]]               # as linhas são as mesmas a cada
lst_m = [r["total"] for r in xpmod.estimate(cmm, dict(cfgm, xp_mode="lista"))["rows"]]   # conta: copiar o total
ratios_m = [round(a / b, 3) for a, b in zip(rows_m, lst_m)]
check(ratios_m == [2.0, 1.0] and xpmod.correction(cmm, cfgm) == (1.0, 2) and xpmod.own_samples(cmm, cfgm) == 0
      and xpmod.map_corrections(cmm, cfgm) == {"prt_fild08": 2.0, "outro_mapa": 1.0}
      and xpmod.correction_kind(cmm, cfgm) == "personagem",
      "XP: cada abate usa a correção do mapa em que aconteceu (prt_fild08 ×2); mapa sem medida usa o normal do "
      "personagem (×1, o mapa que rende menos) -> %s %s" % (ratios_m, xpmod.correction(cmm, cfgm)))
# o mapa medido por outro personagem vale para este: quanto ele rende a mais sobre o normal de quem mediu
cfg_x = {"xp_corr": {
    "1": {"samples": [[1.5, 100, "2026-11-05 10:00", "a#0", "mapa_x", 300], [1.0, 100, "2026-11-05 11:00", "b#0",
                                                                             "mapa_y", 300]]},
    "2": {"samples": [[1.1, 100, "2026-11-05 12:00", "c#0", "mapa_y", 300]]}}}
p_b = xpmod.predict(cfg_x, 2, "mapa_x")
p_c = xpmod.predict(cfg_x, 3, "mapa_x")
p_a = xpmod.predict(cfg_x, 1, "mapa_z")
check(p_b[1] == "personagens" and abs(p_b[0] - 1.65) < 1e-9 and p_c[1] == "personagens" and abs(p_c[0] - 1.5) < 1e-9
      and p_a == (1.0, "personagem", 2) and xpmod.predict(cfg_x, 3, "mapa_z") is None,
      "XP: mapa medido por outro personagem vale para este (o outro rende ×1,5 nele sobre o normal; este, normal "
      "×1,1, fica ×1,65; sem medida nenhuma, ×1,5) -> %s %s %s" % (p_b, p_c, p_a))
# memória longa (30 dias) e mudança no mapa: medida nova que discorda das antigas do mapa apaga as antigas
cfg_k = {"xp_corr": {"1": {"samples": [[1.0, 100, "2026-11-01 10:00", "a#0", "mapa_x", 300],
                                       [1.0, 100, "2026-11-02 10:00", "b#0", "mapa_y", 300]]},
                     "2": {"samples": [[1.02, 100, "2026-11-03 10:00", "c#0", "mapa_x", 300]]}}}
same = xpmod._check_change(cfg_k, 1, [1.05, 100, "2026-11-20 10:00", "d#0", "mapa_x", 300])
moved = xpmod._check_change(cfg_k, 1, [1.25, 100, "2026-11-21 10:00", "e#0", "mapa_x", 300])
left = sorted((g, x[3]) for g, e in cfg_k["xp_corr"].items() for x in e["samples"])
old40 = {"xp_corr": {"1": {"samples": [[2.0, 100, "2026-10-01 10:00", "x#0", "m"],
                                       [1.0, 100, "2026-11-05 10:00", "y#0", "m"]]}}}
check(not same and moved and left == [("1", "b#0")] and cfg_k["xp_learn"]["changes"][-1]["map"] == "mapa_x"
      and xpmod.predict(old40, 1, "m") == (1.0, "mapa", 1),
      "XP: memória de 30 dias; medida nova 25%% acima das antigas do mapa = o mapa mudou: as antigas dele saem (de "
      "todos os personagens) e a mudança vai para o registro -> %s" % left)
# proteções da calibração (estudo de 2026-11-21): a medida que discorda das do mapa sem provar a mudança entra junto
cfg_f = {"xp_corr": {"1": {"samples": [[1.0, 100, "2026-11-01 10:00", "a#0", "mapa_x", 300]]},
                     "2": {"samples": [[1.02, 100, "2026-11-03 10:00", "c#0", "mapa_x", 300]]}}}
kept = xpmod._check_change(cfg_f, 1, [1.25, 100, "2026-11-21 10:00", "e#0", "mapa_x", 300], keep=lambda: True)
left_f = sorted(x[3] for e in cfg_f["xp_corr"].values() for x in e["samples"])
check(not kept and left_f == ["a#0", "c#0"],
      "XP: medida que discorda do mapa sem provar a mudança (frágil, replay aberto à mão) não apaga as dele -> %s"
      % left_f)
with tempfile.TemporaryDirectory() as tmp:
    def guard_rec(name, date, exp, events, gid=7300):
        data, _off = fr.build(ME, events, date=date, xp=(gid, exp, 50000))
        with open(os.path.join(tmp, name), "wb") as f:
            f.write(data)
        rf_ = meter.ReplayFile(os.path.join(tmp, name))
        rf_.poll(max_bytes=1 << 30)
        return rf_.combat

    def goblins(base):
        ev = []
        for i in range(6):                     # um abate por minuto, de 0:30 a 5:30
            t, aid = 30000 + i * 60000, base + i
            ev += [(t - 400, fr.spawn(aid, "mob", 1124, "Goblin")), (t - 100, fr.skill_damage(ME, aid, 5000)),
                   (t, fr.vanish(aid, 1))]
        return ev
    late = guard_rec("tarde.rrf", (2026, 11, 6, 10, 0, 0), 1000,
                     goblins(53001) + [(60000, fr.status(ME, 250, True, 1800000, 1800000, val1=100))])
    early = guard_rec("cedo.rrf", (2026, 11, 6, 12, 0, 0), 1000,
                      goblins(53101) + [(0, fr.status(ME, 250, True, 1800000, 1800000, val1=100))])
    s_late, s_early = xpmod.timing_sensitivity(late, {}, (0, late.now)), xpmod.timing_sensitivity(early, {}, (0, early.now))
    check(abs(s_late + 2 / 11.0) < 1e-9 and s_early == 0.0,
          "XP: manual de +100%% ligando no 1º minuto: com os bônus 2 min depois a lista do trecho cai 2/11 (medida "
          "frágil); manual já ativo no começo: nada muda -> %.4f %.4f" % (s_late, s_early))
    xk, mk = xpmod.kills(late)[0][0]["xp"], xpmod._kill_map(late, 0, late.now)
    guard_rec("tarde2.rrf", (2026, 11, 6, 10, 6, 0), int(1000 + 22 * xk), [])     # 30 s depois: razão 2,0 e 1,83
    guard_rec("cedo2.rrf", (2026, 11, 6, 12, 6, 0), int(1000 + 22 * xk), [])

    def old_samples(mode="medido"):            # medidas antigas do mapa a ×1,0: deste personagem e de outro
        return {"xp_mode": mode, "xp_corr": {"7300": {"samples": [[1.0, 500, "2026-11-05 09:00", "velha#0", mk, 300]]},
                                             "7301": {"samples": [[1.0, 500, "2026-11-05 09:30", "outro#0", mk, 300]]}}}

    def names(cfg):
        return sorted(x[3] for e in cfg["xp_corr"].values() for x in e["samples"])
    cf_late, cf_early = old_samples(), old_samples()
    xpmod._CACHE.clear()
    xpmod.calibrate(late, cf_late, meter.xp_after)
    xpmod._CACHE.clear()
    xpmod.calibrate(early, cf_early, meter.xp_after)
    check(names(cf_late) == ["outro#0", "tarde.rrf#fim", "velha#0"] and names(cf_early) == ["cedo.rrf#fim"],
          "XP: medida frágil (manual ligando no meio) que discorda do mapa entra sem apagar as outras; a firme que "
          "discorda apaga as do mapa (o mapa mudou) -> %s %s" % (names(cf_late), names(cf_early)))
    calls, real_ds = [], xpmod.detect_server
    xpmod.detect_server = lambda *a, **k: calls.append(1)
    try:
        cf_hand, cf_live = old_samples("auto"), old_samples("auto")
        xpmod._CACHE.clear()
        xpmod.calibrate(early, cf_hand, meter.xp_after, live=False)
        n_hand = len(calls)
        xpmod._CACHE.clear()
        xpmod.calibrate(early, cf_live, meter.xp_after)
    finally:
        xpmod.detect_server = real_ds
    check(n_hand == 0 and len(calls) == 1 and names(cf_hand) == ["cedo.rrf#fim", "outro#0", "velha#0"]
          and names(cf_live) == ["cedo.rrf#fim"],
          "XP: replay aberto à mão mede, mas não confere o evento do servidor nem apaga as medidas do mapa (de nenhum "
          "personagem) -> %s" % names(cf_hand))
# abates de monstros sem XP conhecida (a escolta do MVP de Amicitia, 2026-11-21): poucos não tiram a medida do trecho
# (cada um entra pela metade do maior abate do trecho); muitos, ou um chefe sem XP conhecida, deixam o trecho sem
# medida; e um trecho assim não impede mais os outros trechos da gravação de dizerem o evento do servidor
with tempfile.TemporaryDirectory() as tmp:
    def kill_ev(t, aid, job, name="", boss=False):
        return [(t - 400, fr.spawn(aid, "mob", job, name, boss=boss)), (t - 100, fr.skill_damage(ME, aid, 5000)),
                (t, fr.vanish(aid, 1))]

    def unk_rec(name, n_unk, boss=False):
        ev = []
        for i in range(100):                              # 100 Goblins (34 de XP pela lista no 240), um a cada 6 s
            ev += kill_ev(1000 + i * 6000, 56000 + i, 1124, "Goblin")
        for j in range(n_unk):                            # cópia invocada que o programa não conhece
            ev += kill_ev(4000 + j * 6000, 56500 + j, 21999, boss=boss)
        with open(os.path.join(tmp, name), "wb") as f:
            f.write(fr.build(ME, sorted(ev, key=lambda e: e[0]), xp=(7310, 1000, 10 ** 9))[0])
        rf_ = meter.ReplayFile(os.path.join(tmp, name))
        rf_.poll(max_bytes=1 << 30)
        return rf_.combat
    u_recs = [unk_rec("u0.rrf", 0), unk_rec("u1.rrf", 1), unk_rec("u4.rrf", 4), unk_rec("ub.rrf", 1, boss=True)]
    xpmod._CACHE.clear()
    lu0, lu1, lu4, lub = [xpmod._list_xp(c_, {}, (0, c_.now)) for c_ in u_recs]
    check(lu0 and lu1 and abs(lu1 / lu0 - 1.005) < 1e-9 and lu4 is None and lub is None,
          "XP: 1 abate sem XP conhecida entre 100 não tira a medida (entra pela metade do maior abate: lista ×1,005); "
          "4 (4%% da lista) ou um chefe sem XP conhecida deixam o trecho sem medida -> %s %s %s %s"
          % (lu0, lu1, lu4, lub))
    ev_u = []
    for i in range(3):                                    # nível 240: 3 Goblins e 2 sem XP conhecida
        ev_u += kill_ev(1000 + i * 20000, 56600 + i, 1124, "Goblin")
    for j in range(2):
        ev_u += kill_ev(11000 + j * 20000, 56650 + j, 21999)
    ev_u.append((60000, fr.hp(241, rrf.SP_BASELEVEL)))    # subiu (faltavam 204)
    for i in range(30):                                   # nível 241: 30 Goblins = 1020 pela lista, sem evento
        ev_u += kill_ev(61000 + i * 20000, 56700 + i, 1124, "Goblin")
    ev_u.append((661000, fr.hp(242, rrf.SP_BASELEVEL)))   # subiu de novo: o 241 inteiro (3060) = ×3, evento +200%
    with open(os.path.join(tmp, "dois.rrf"), "wb") as f:
        f.write(fr.build(ME, sorted(ev_u, key=lambda e: e[0]), date=(2026, 11, 8, 10, 0, 0),
                         xp=(7320, 1000 - 204, 1000))[0])
    rf_u = meter.ReplayFile(os.path.join(tmp, "dois.rrf"))
    rf_u.poll(max_bytes=1 << 30)
    cfg_u = {"xp_mode": "auto", "xp_levels": {"4302": {"241": 3060}}}
    xpmod._CACHE.clear()
    segs_u = xpmod.exact_segments(rf_u.combat, cfg_u)
    corr_u = xpmod.calibrate(rf_u.combat, cfg_u, meter.xp_after)
    got_u = [x[3] for x in cfg_u.get("xp_corr", {}).get("7320", {}).get("samples", [])]
    check(len(segs_u) == 2 and xpmod.settings(cfg_u, rf_u.combat)["server"] == {"on": True, "pct": 200.0}
          and got_u == ["dois.rrf#1"] and corr_u is not None and abs(corr_u - 1.0) < 1e-9,
          "XP: o nível com abates sem XP conhecida demais fica sem medida, mas o nível seguinte ainda diz o evento "
          "(+200%%) e mede ×1,0 -> %s %s %s" % (cfg_u.get("xp_bonuses"), got_u, corr_u))
check(all(xpmod.MOB_EXP.get(m) and not xpmod.MOB_EXP[m][1] for m in (21048, 21049, 21050, 21051, 20516, 21379, 21589))
      and xpmod.MOB_EXP.get(21533) == [215, 7798710, 5430080],
      "XP: as cópias invocadas (escolta de MVP: Quimeras mutantes, Ferus Esqueleto, Sapo de Lava...) entram como sem "
      "XP, e os monstros do arquivo extra chegam aos dados (Juncea)")
# medida frágil (bônus ligando no meio do trecho) só vale quando o mapa não tem medida firme (2026-11-22, Amicitia)
fr_firm = [0.85, 2.7e9, "2026-11-19 23:25", "up.rrf#fim", "amicitia2", 455, 0]
fr_frag = [0.65, 1.4e9, "2026-11-21 18:26", "aga.rrf#fim", "amicitia2", 344, 1]
p_both = xpmod.predict({"xp_corr": {"1": {"samples": [fr_firm, fr_frag]}}}, 1, "amicitia2")
p_only = xpmod.predict({"xp_corr": {"1": {"samples": [fr_frag]}}}, 1, "amicitia2")
p_old = xpmod.predict({"xp_corr": {"1": {"samples": [fr_firm[:6], fr_frag[:6]]}}}, 1, "amicitia2")
flags = {x[3]: x[6] for e in list(cf_late["xp_corr"].values()) + list(cf_early["xp_corr"].values())
         for x in e["samples"] if len(x) >= 7}
check(p_both == (0.85, "mapa", 1) and p_only == (0.65, "mapa", 1)
      and abs(p_old[0] - (0.85 * 2.7 + 0.65 * 1.4) / 4.1) < 1e-9
      and flags.get("tarde.rrf#fim") == 1 and flags.get("cedo.rrf#fim") == 0,
      "XP: medida frágil fica fora da média do mapa quando há medida firme; sozinha, vale; as guardadas antes (sem a "
      "marca) contam como firmes; a calibração marca a frágil -> %s %s %s %s" % (p_both, p_only, p_old, flags))
# no automático os bônus vistos na gravação contam sempre (o amigo tinha desmarcado o Njord e o Cetro, 2026-11-22);
# a caixa só vale em "Pela lista abaixo"; as medidas são sempre sobre a lista travada
off_b = {"manual": {"on": False, "pct": 50}, "njord": {"on": False, "pct": 60}, "vip": {"on": True, "pct": 25}}
cfg_auto_off, cfg_list_off = {"xp_mode": "auto", "xp_bonuses": off_b}, {"xp_mode": "lista", "xp_bonuses": off_b}
s_auto, s_list = xpmod.settings(cfg_auto_off), xpmod.settings(cfg_list_off)
xpmod._CACHE.clear()
la, l_def = xpmod._list_xp(late, cfg_auto_off, (0, late.now)), xpmod._list_xp(late, {}, (0, late.now))
l_ui = xpmod.estimate(late, dict(cfg_list_off, xp_locked=xpmod.locked(cfg_list_off)), (0, late.now))["kill_xp"]
l_cal = xpmod._list_xp(late, cfg_list_off, (0, late.now))
check(s_auto["manual"]["on"] and s_auto["njord"]["on"] and s_auto["vip"]["pct"] == 20 and not s_list["manual"]["on"]
      and not s_list["njord"]["on"] and s_list["vip"]["pct"] == 25 and la == l_def and l_cal == l_def and l_ui < l_def
      and xpmod.locked({}) and xpmod.locked({"xp_mode": "medido"}) and not xpmod.locked(cfg_list_off)
      and xpmod.overridden(cfg_auto_off) and not xpmod.overridden({"xp_mode": "auto"})
      and not xpmod.overridden(cfg_list_off),
      "XP: no automático os bônus vistos na gravação contam mesmo desmarcados (e com o %% do jogo); em 'Pela lista "
      "abaixo' a caixa vale na tela, mas a medida é sempre sobre a lista travada -> %s %s %s %s" % (la, l_def, l_cal,
                                                                                                   l_ui))
# faixas de nível (2026-11-22): um Ferreiro abaixo do 100 não mexe no evento, nas medidas nem nos mapas de um
# Mestre Celestial 230 (e vice-versa); o evento marcado à mão vale para todas as faixas
import types  # noqa: E402
lo_c = types.SimpleNamespace(session=types.SimpleNamespace(base_level=90, gid=1))
hi_c = types.SimpleNamespace(session=types.SimpleNamespace(base_level=247, gid=2))
cfg_bd = {"xp_bonuses": {"server": {"on": True, "pct": 100}},
          "xp_server_band": {"<200": {"on": True, "pct": 200, "auto": True}},
          "xp_corr": {"1": {"band": "<200", "samples": [[1.5, 100, "2026-11-05 10:00", "a#0", "mapa_x", 300],
                                                         [1.0, 100, "2026-11-05 10:30", "a#1", "mapa_y", 300]]},
                      "2": {"band": "200+", "samples": [[1.0, 100, "2026-11-05 11:00", "b#0", "mapa_y", 300]]},
                      "3": {"band": "200+", "samples": [[1.2, 100, "2026-11-05 11:00", "c#0", "mapa_z", 300],
                                                         [1.0, 100, "2026-11-05 11:30", "c#1", "mapa_y", 300]]}}}
p_lo = xpmod.predict(cfg_bd, 2, "mapa_x")            # só um personagem de outra faixa mediu: não empresta
p_hi = xpmod.predict(cfg_bd, 2, "mapa_z")            # outro da mesma faixa mediu: empresta
moved = xpmod._check_change(cfg_bd, 2, [1.6, 100, "2026-11-06 10:00", "b#9", "mapa_y", 300])
left_bd = sorted(x[3] for e in cfg_bd["xp_corr"].values() for x in e["samples"])
check(xpmod.band_of(199) == "<200" and xpmod.band_of(200) == "200+"
      and xpmod.settings(cfg_bd, lo_c)["server"]["pct"] == 200 and xpmod.settings(cfg_bd, hi_c)["server"]["pct"] == 100
      and xpmod.settings(cfg_bd)["server"]["pct"] == 100 and p_lo == (1.0, "personagem", 1)
      and p_hi[1] == "personagens" and abs(p_hi[0] - 1.2) < 1e-9 and moved and left_bd == ["a#0", "a#1", "c#0"],
      "XP: faixas de nível: o evento deduzido para os abaixo de 200 não vale para o 247; o 247 não usa a medida do "
      "mapa feita só pelo de nível 90, mas usa a de outro 200+; 'o mapa mudou' apaga só as medidas da faixa -> "
      "%s %s %s" % (p_lo, p_hi, left_bd))
with tempfile.TemporaryDirectory() as tmp_b:
    ev_b = []                                         # 3 Goblins (37 cada pela lista sem evento) e +333 na seguinte
    for i, aid in enumerate((57001, 57002, 57003)):
        ev_b += [(i * 300000, fr.spawn(aid, "mob", 1122, "Goblin")), (i * 300000 + 200, fr.skill_damage(ME, aid, 5000)),
                 (i * 300000 + 400, fr.vanish(aid, 1))]
    for name, date, exp, events in (("a.rrf", (2026, 11, 5, 19, 35, 0), 1000, ev_b),
                                    ("b.rrf", (2026, 11, 5, 19, 45, 40), 1000 + 333, [])):
        with open(os.path.join(tmp_b, name), "wb") as f:
            f.write(fr.build(ME, events, date=date, xp=(7110, exp, 10 ** 9))[0])
    rf_b = meter.ReplayFile(os.path.join(tmp_b, "a.rrf"))
    rf_b.poll(max_bytes=1 << 30)
    cfg_ev = {"xp_mode": "auto", "xp_bonuses": {"server": {"on": True, "pct": 100}}}
    xpmod._CACHE.clear()
    xpmod.calibrate(rf_b.combat, cfg_ev, meter.xp_after)   # nível 240: a XP exata pede +200% (faixa 200+)
s_lo, s_hi = xpmod.settings(cfg_ev, lo_c)["server"]["pct"], xpmod.settings(cfg_ev, rf_b.combat)["server"]["pct"]
check(s_hi == 200 and s_lo == 100 and cfg_ev["xp_bonuses"]["server"]["pct"] == 100
      and cfg_ev["xp_corr"]["7110"]["band"] == "200+"
      and (cfg_ev.get("xp_learn") or {}).get("server", [{}])[-1].get("band") == "200+",
      "XP: o evento que a XP exata de um personagem 200+ revela vale para a faixa dele; os abaixo de 200 e o geral "
      "ficam como estavam -> %s %s %s" % (s_hi, s_lo, cfg_ev.get("xp_server_band")))
# o evento do servidor mudou (2026-11-25, o usuário: "Se houver benefício pode fazer isso"): saem TODAS as medidas da
# faixa de antes da gravação que mostrou a troca, não só as do último dia; a outra faixa fica
with tempfile.TemporaryDirectory() as tmp_dd:
    for name, date, exp, events in (("a.rrf", (2026, 11, 5, 19, 35, 0), 1000, ev_b),
                                    ("b.rrf", (2026, 11, 5, 19, 45, 40), 1000 + 333, [])):
        with open(os.path.join(tmp_dd, name), "wb") as f:
            f.write(fr.build(ME, events, date=date, xp=(7120, exp, 10 ** 9))[0])
    rf_dd = meter.ReplayFile(os.path.join(tmp_dd, "a.rrf"))
    rf_dd.poll(max_bytes=1 << 30)
    cfg_dd = {"xp_mode": "auto", "xp_bonuses": {"server": {"on": True, "pct": 100}},
              "xp_corr": {"7120": {"band": "200+", "samples": [[1.15, 500, "2026-10-28 10:00", "v#fim", "mapa_x", 300, 0]]},
                          "7121": {"band": "200+", "samples": [[1.0, 500, "2026-11-01 10:00", "w#fim", "mapa_y", 300, 0],
                                                               [1.5, 500, "2026-11-06 10:00", "w2#fim", "mapa_y", 300, 0]]},
                          "7122": {"band": "<200", "samples": [[1.1, 500, "2026-11-01 10:00", "z#fim", "mapa_y", 300, 0]]}}}
    xpmod._CACHE.clear()
    xpmod.calibrate(rf_dd.combat, cfg_dd, meter.xp_after)
    left_dd = {g: [x[3] for x in e["samples"]] for g, e in cfg_dd["xp_corr"].items()}
    since_dd = cfg_dd["xp_server_band"]["200+"].get("since")
    # replay antigo aberto à mão depois da troca: não é medido com o evento de hoje e a medida dele no registro fica
    cfg_hd = {"xp_mode": "auto", "xp_bonuses": {"server": {"on": True, "pct": 100}},
              "xp_server_band": {"200+": {"on": True, "pct": 200, "auto": True, "since": "2026-11-06 12:00"}},
              "xp_learn": {"measures": [{"src": "a.rrf#fim", "ratio": 0.9, "gain": 333, "date": "2026-11-05 19:35",
                                         "map": "mapa_x", "char": "7120"}]}}
    cfg_hn = {k: (dict(v) if isinstance(v, dict) else v) for k, v in cfg_hd.items()}
    cfg_hn["xp_server_band"] = {"200+": {"on": True, "pct": 200, "auto": True, "since": "2026-11-05 19:35"}}
    cfg_hn["xp_learn"] = {"measures": [dict(cfg_hd["xp_learn"]["measures"][0])]}
    xpmod._CACHE.clear()
    hd = xpmod.calibrate(rf_dd.combat, cfg_hd, meter.xp_after, live=False)
    xpmod._CACHE.clear()
    hn = xpmod.calibrate(rf_dd.combat, cfg_hn, meter.xp_after, live=False)
    hd_log = [m.get("ratio") for m in cfg_hd["xp_learn"]["measures"] if m.get("src") == "a.rrf#fim"]
    hn_log = [m.get("ratio") for m in cfg_hn["xp_learn"]["measures"] if m.get("src") == "a.rrf#fim"]
check(left_dd == {"7120": ["a.rrf#fim"], "7121": ["w2#fim"], "7122": ["z#fim"]} and since_dd == "2026-11-05 19:35"
      and hd is None and not (cfg_hd.get("xp_corr") or {}).get("7120") and hd_log == [0.9]
      and hn == 1.0 and hn_log == [1.0],
      "XP: o evento do servidor mudou: saem as medidas da faixa de antes da gravação (não só as do último dia), as de "
      "depois e as da outra faixa ficam; um replay de antes da troca aberto à mão não é medido e a medida dele no "
      "registro fica -> %s %s %s %s %s %s" % (left_dd, since_dd, hd, hd_log, hn, hn_log))
# configuração de antes do "since": vale o dia da última troca da faixa no registro, se ela levou ao evento de agora
cfg_rt = {"xp_server_band": {"200+": {"on": True, "pct": 50, "auto": True}},
          "xp_learn": {"server": [{"date": "2026-11-25", "old": 100.0, "new": 50, "band": "200+"}]},
          "xp_corr": {"1": {"band": "200+", "samples": [[1.1504, 5000, "2026-11-23 10:15", "x#fim", "jor_ab02", 1342, 0],
                                                         [1.0031, 1800, "2026-11-25 19:58", "y#fim", "jor_ab02", 611, 0]]}}}
p_rt = xpmod.predict(cfg_rt, 1, "jor_ab02")
cfg_rt2 = json.loads(json.dumps(cfg_rt))
cfg_rt2["xp_learn"]["server"][0]["new"] = 100                 # a troca do registro não levou ao evento marcado agora
p_rt2 = xpmod.predict(cfg_rt2, 1, "jor_ab02")
check(xpmod.server_since(cfg_rt, "200+") == "2026-11-25 00:00" and p_rt == (1.0031, "mapa", 1)
      and xpmod.server_since(cfg_rt2, "200+") is None and p_rt2[2] == 2 and xpmod.server_since(cfg_rt, "<200") is None,
      "XP: na configuração de antes desta regra, as medidas de antes da última troca do evento (registro) não contam "
      "-> %s %s %s" % (xpmod.server_since(cfg_rt, "200+"), p_rt, p_rt2))
# a conta guardada (estimate) refaz quando o evento da faixa muda: antes a calibração usava a lista com o evento velho
# logo depois da troca e guardava uma medida errada (×1,55 num jogador)
xpmod._CACHE.clear()
cfg_cache = {"xp_mode": "lista", "xp_bonuses": {"server": {"on": True, "pct": 100}}}
e_100 = xpmod.estimate(rf_b.combat, cfg_cache)["xp"]
cfg_cache["xp_server_band"] = {"200+": {"on": True, "pct": 200}}
e_200 = xpmod.estimate(rf_b.combat, cfg_cache)["xp"]
check(e_100 and abs(e_200 / e_100 - 1.5) < 1e-9,
      "XP: a XP guardada pela lista é refeita quando o evento da faixa muda (+100%% -> +200%%: ×1,5) -> %s %s"
      % (e_100, e_200))
# fora do automático, o aviso quando ele daria um valor muito diferente (AUTO_GAP, 15%)
mk_late = xpmod._kill_map(late, 0, late.now)
corr_cfg = {"xp_corr": {"7300": {"samples": [[1.3, 500, "2026-11-06 09:00", "v#0", mk_late, 300]]}}}
corr_low = {"xp_corr": {"7300": {"samples": [[1.05, 500, "2026-11-06 09:00", "v#0", mk_late, 300]]}}}
xpmod._CACHE.clear()
g_auto = xpmod.auto_gap(late, dict(corr_cfg, xp_mode="auto"))
g_list = xpmod.auto_gap(late, dict(corr_cfg, xp_mode="lista"))
g_low = xpmod.auto_gap(late, dict(corr_low, xp_mode="lista"))
g_off = xpmod.auto_gap(late, cfg_list_off)
g_fix = xpmod.auto_gap(late, {"xp_mode": "fixo", "xp_fixed": 0.0})
check(g_auto is None and g_list and abs(g_list[0] - 0.30) < 1e-6 and g_low is None and g_off and g_off[0] > 0.15
      and g_fix and g_fix[0] > 0.15,
      "XP: fora do automático, aviso quando ele daria 15%% ou mais de diferença (medida ×1,3 do mapa: +30%%; ×1,05: "
      "nada; manual desmarcado na lista: o automático conta) -> %s %s %s %s"
      % (g_list and round(g_list[0], 3), g_low, g_off and round(g_off[0], 3), g_fix and round(g_fix[0], 3)))
# drops no registro: só abates isolados, cada item com a morte dele (o aid volta quando o monstro renasce), separados
# pelos bônus de drop ativos (Chiclete 252 com o %)


def _fall(map_id, item, x=100, y=100, count=1):
    p = bytearray(22)
    struct.pack_into("<HII", p, 0, rrf.P_ITEM_FALL, map_id, item)
    struct.pack_into("<HH", p, 13, x, y)
    struct.pack_into("<H", p, 19, count)
    return bytes(p)


evg = [(0, fr.spawn(54001, "mob", 1124, "Goblin")), (900, fr.skill_damage(ME, 54001, 5000)),
       (1000, fr.vanish(54001, 1)), (1001, _fall(1, 501)),
       (3000, fr.spawn(54001, "mob", 1124, "Goblin")), (4900, fr.skill_damage(ME, 54001, 5000)),
       (5000, fr.vanish(54001, 1)), (5001, _fall(2, 501)),
       (7000, fr.status(ME, 252, True, 1800000, 1800000, 100)),
       (8000, fr.spawn(54002, "mob", 1124, "Goblin")), (8900, fr.skill_damage(ME, 54002, 5000)),
       (9000, fr.vanish(54002, 1)),
       (19000, fr.spawn(54003, "mob", 1124, "Goblin")), (19001, fr.spawn(54004, "mob", 1124, "Goblin")),
       (19900, fr.skill_damage(ME, 54003, 5000)), (19901, fr.skill_damage(ME, 54004, 5000)),
       (20000, fr.vanish(54003, 1)), (20010, fr.vanish(54004, 1)), (20011, _fall(3, 502)),
       (30000, fr.skill_damage(ME, 77, 1))]
cg = combat_of(fr.build(ME, evg)[0])
dl = xpmod.drop_log(cg)
check(dl == {"1124": {"-": [2, {"501": 2}], "252:100": [1, {}]}},
      "registro de drops: cada item conta na morte dele (o monstro que renasce com o mesmo número não soma os itens "
      "das outras vidas), rajada de mortes fica de fora, bônus de drop ativo (Chiclete 100%%) separa -> %s" % dl)
# aviso de calibrar: mapa sem medida depois de 10 min de farm, gravação em andamento, sem subida de nível
evh = []
for i, aid in enumerate(range(54101, 54113)):
    evh += [(i * 60000, fr.spawn(aid, "mob", 1124, "Goblin")), (i * 60000 + 300, fr.skill_damage(ME, aid, 5000)),
            (i * 60000 + 400, fr.vanish(aid, 1))]
ch = combat_of(fr.build(ME, evh, xp=(7400, 100, 10 ** 9))[0])
ch.finished = False
h_new = xpmod.calibration_hint(ch, {})
h_own = xpmod.calibration_hint(ch, {"xp_corr": {"7400": {"samples": [[1.0, 100, "2026-10-22 10:00", "x#0",
                                                                      "prt_fild08", 300]]}}})
h_list = xpmod.calibration_hint(ch, {"xp_mode": "lista"})
ch.finished = True
h_done = xpmod.calibration_hint(ch, {})
ch2 = combat_of(fr.build(ME, evh[:9], xp=(7400, 100, 10 ** 9))[0])
ch2.finished = False
check(h_new == "prt_fild08" and h_own is None and h_list is None and h_done is None
      and xpmod.calibration_hint(ch2, {}) is None,
      "XP: aviso de calibrar só em mapa sem medida, depois de 10 min de farm, com a gravação em andamento e no modo "
      "automático -> %s %s %s %s" % (h_new, h_own, h_list, h_done))
# aviso de medida antiga: nenhuma medida exata na faixa de nível há 2 dias (o evento do servidor pode ter acabado);
# o personagem do replay de teste é nível 240 (faixa 200+)
ch.finished = False


def _stale_cfg(date, band=None, log=None):
    e = {"samples": [[1.0, 100, date, "x#0", "prt_fild08", 300]]}
    if band:
        e["band"] = band
    out = {"xp_corr": {"7400": e}}
    if log:
        out["xp_learn"] = {"measures": log}
    return out


s_fresh = xpmod.stale_hint(ch, _stale_cfg("2026-10-22 10:00"))          # 13 h antes da gravação
s_old = xpmod.stale_hint(ch, _stale_cfg("2026-10-19 10:00"))            # 3,5 dias
s_log = xpmod.stale_hint(ch, _stale_cfg("2026-10-19 10:00", log=[dict(char="7401", level=230, date="2026-10-22 09:00",
                                                                         ratio=1.0, map="pay_fild01", gain=5)]))
s_other = xpmod.stale_hint(ch, dict(_stale_cfg("2026-10-19 10:00"), xp_learn={"measures": [
    dict(char="7401", level=150, date="2026-10-22 09:00", ratio=1.0, map="pay_fild01", gain=5)]}))
s_list = xpmod.stale_hint(ch, dict(_stale_cfg("2026-10-19 10:00"), xp_mode="lista"))
s_none = xpmod.stale_hint(ch, {})
ch.finished = True
s_done = xpmod.stale_hint(ch, _stale_cfg("2026-10-19 10:00"))
ch.finished = False
s_short = xpmod.stale_hint(ch2, _stale_cfg("2026-10-19 10:00"))
check(s_fresh is None and s_old == 3 and s_log is None and s_other == 3 and s_list is None and s_none is None
      and s_done is None and s_short is None,
      "XP: aviso de medida antiga (2 dias sem medida exata na faixa de nível, gravando, 10 min de farm, automático); "
      "uma medida do registro de outro personagem da mesma faixa conta, a de outra faixa não -> %s"
      % [s_fresh, s_old, s_log, s_other, s_list, s_none, s_done, s_short])
# relatório: legível e sem nada pessoal (sem o número do personagem, sem nomes de arquivo)
import xpreport  # noqa: E402
cfg_r = {"xp_levels": {"4302": {"200": 653047446}}, "xp_learn": {
    "measures": [dict(src="gravacao secreta de Fulano.rrf#0", date="2026-11-17 03:26", map="abyss_04", mins=28.9,
                      kills=396, ratio=0.99, char="123456", job=4302, level=200, deaths=1, insured=0, quests=[],
                      bonus={"vip": [100, 20], "manual": [70, 50]}, mobs=[[20617, 24]], shared=33, party=3,
                      spot_list=True)],
    "unknown": {"21533": dict(name="Juncea de Simulação", recs={"gravacao secreta de Fulano.rrf": 1},
                              maps={"jorlab": 1}, last="2026-11-17")},
    "drops": {"gravacao secreta de Fulano.rrf": dict(date="2026-11-17", mobs={"20617": {"983": [10, {"1000322": 1}]}})},
    "changes": [dict(date="2026-11-17", map="abyss_04", old=1.0, new=1.23)], "server": [], "names": {}}}
rep = xpreport.text(cfg_r, "9.9.9")
check("123456" not in rep and "Fulano" not in rep and ".rrf" not in rep and "secreta" not in rep
      and "A: " in rep and "abyss_04" in rep and "1000322" in rep and "21533" in rep and "1,23" in rep,
      "relatório de aprendizado: personagens como A, B, C, sem o número do personagem e sem nomes de arquivo; com os "
      "mapas, as mudanças, os monstros sem XP e os drops")
# bloco de dados do relatório (uma linha "RM|{json}" por registro) e a ferramenta que lê os relatórios mandados
import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location("ler_relatorios", os.path.join(HERE, "..", "tools", "ler_relatorios.py"))
ler = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ler)
rows_r = [json.loads(ln[3:]) for ln in rep.splitlines() if ln.startswith("RM|")]
check(rows_r and rows_r[0]["t"] == "report" and {"m", "d", "u", "c"} <= {r["t"] for r in rows_r}
      and rows_r[1]["char"] == "A" and len(rows_r[1]["date"]) == 10 and "hour" not in rows_r[1]
      and cfg_r["xp_learn"].get("secret"),
      "relatório: bloco de dados no fim, uma linha por registro (medidas, drops, monstros sem XP, mudanças), só o dia "
      "(sem hora), com o sorteio do PC criado se faltava -> %s" % [r["t"] for r in rows_r])
cfg_ru = {"xp_learn": {"measures": [dict(cfg_r["xp_learn"]["measures"][0], unknown=2)], "unknown": {}, "drops": {},
                       "changes": [], "server": [], "names": {}}}
rep_u = xpreport.text(cfg_ru, "9.9.9")
check("396 (33), 2 sem XP conhecida" in rep_u
      and any(json.loads(ln[3:]).get("unknown") == 2 for ln in rep_u.splitlines() if ln.startswith("RM|{\"bonus\"")),
      "relatório: a medida com abates sem XP conhecida diz quantos foram -> %s"
      % [ln for ln in rep_u.splitlines() if "396" in ln][:1])


def _lrn(secret, measures, drops, unknown):
    return {"xp_learn": {"secret": secret, "measures": measures, "drops": drops, "unknown": unknown, "changes": [],
                         "server": [], "names": {}}}


def _meas(src, date, mp, ratio):
    return dict(src=src, date=date, map=mp, mins=30.0, kills=300, ratio=ratio, gain=10 ** 8, char="111", job=4302,
                level=230, deaths=0, insured=0, quests=[], bonus={}, mobs=[[20617, 90]], shared=0, party=1,
                spot_list=False)


m_1 = _meas("x.rrf#0", "2026-11-15 10:00", "abyss_04", 1.0)
m_2 = _meas("y.rrf#0", "2026-11-15 11:00", "prt_fild08", 1.02)
m_3 = _meas("z.rrf#0", "2026-11-16 12:00", "abyss_04", 1.5)
d_1 = {"x.rrf": dict(date="2026-11-15", mobs={"20617": {"-": [100, {"6608": 2}], "252:100": [100, {"6608": 4}]}})}
d_2 = dict(d_1, **{"z.rrf": dict(date="2026-11-16", mobs={"20617": {"-": [50, {"6608": 1}]}})})
u_1 = {"21533": dict(name="Juncea de Simulação", recs={"x.rrf": 3}, maps={"jorlab": 3}, last="2026-11-15")}
with tempfile.TemporaryDirectory() as tmpr:
    rep_1 = xpreport.text(_lrn("s1", [m_1, m_2], d_1, u_1), "9.9.9")
    rep_2 = xpreport.text(_lrn("s1", [m_1, m_2, m_3], d_2, u_1), "9.9.9")       # o mesmo PC, mais tarde
    rep_3 = xpreport.text(_lrn("s2", [m_1], {}, u_1), "9.9.9")                 # outro PC, o mesmo nome de gravação
    cut = next(ln for ln in rep_2.splitlines() if '"t":"m"' in ln)
    rep_2 = rep_2.replace(cut, cut[:70] + "\n" + cut[70:])                      # linha quebrada no e-mail
    for nm, txt in (("a.txt", rep_1), ("b.txt", rep_2), ("c.txt", rep_3)):
        with open(os.path.join(tmpr, nm), "w", encoding="utf-8") as f:
            f.write(txt)
    lr = ler.load([tmpr])
    lr_text = ler.summary(lr)
    lr_item = ler.summary(lr, item="6608", min_kills=10)
check(len(lr.measures) == 4 and lr.repeated == {"m": 2, "d": 1, "q": 0} and len(lr.drops) == 2 and lr.bad == 0
      and len({r["pc"] for r in lr.reports}) == 2
      and "Juncea de Simulação (21533) · 6 abates em 2 gravações, 2 PCs" in lr_text
      and "×1,471" in lr_text and "fora do normal" in lr_text and "x.rrf" not in lr_text,
      "ferramenta dos relatórios: o repetido em relatórios seguidos do mesmo PC conta uma vez, o mesmo nome de "
      "gravação em outro PC é outro registro, linha quebrada no caminho ainda é lida, XP comparada com o normal do "
      "personagem (dia fora do normal marcado) -> %d medidas, repetidos %s, %d drops, %d linhas ruins"
      % (len(lr.measures), lr.repeated, len(lr.drops), lr.bad))
w_lo, w_hi = ler.wilson(5, 100)
mh = ler.mantel_haenszel([(10, 100, 5, 100), (20, 100, 10, 100)])
check(abs(w_lo - 0.0215) < 5e-4 and abs(w_hi - 0.1118) < 5e-4 and ler.fisher(5, 100, 5, 100) > 0.999
      and ler.fisher(10, 100, 1, 100) < 0.05 and abs(mh[0] - 2.0) < 1e-9 and mh[1][0] < 2.0 < mh[1][1]
      and "Efeito de cada bônus de drop" in lr_item and "×2,00" in lr_item and ler.clean("a\x1b[2Jb") == "a[2Jb",
      "ferramenta dos relatórios: intervalo de Wilson, teste de Fisher, bônus de drop juntando monstros e PCs "
      "(Mantel-Haenszel) e texto de outra pessoa sem caracteres de controle -> %.4f %.4f %s" % (w_lo, w_hi, mh))
# o efeito de um bônus é medido com os outros bônus iguais (Goma 100% + 983 contra só 983); duas gravações pequenas
# iguais em tudo no mesmo relatório são duas gravações
be = ler.bonus_effect({"20178": {"983": {"pc": [1000, {"1000322": 15}]},
                                 "252:100+983": {"pc": [500, {"1000322": 15}]}}})
same_d = {"p.rrf": dict(date="2026-11-15", mobs={"21853": {"-": [1, {}]}}),
          "q.rrf": dict(date="2026-11-15", mobs={"21853": {"-": [1, {}]}})}
with tempfile.TemporaryDirectory() as tmpr2:
    with open(os.path.join(tmpr2, "r.txt"), "w", encoding="utf-8") as f:
        f.write(xpreport.text(_lrn("s3", [m_1], same_d, {}), "9.9.9"))
    lr2 = ler.load([tmpr2])
qm = [_meas("a.rrf#0", "2026-11-15 10:00", "abyss_04", 1.0), _meas("b.rrf#0", "2026-11-15 11:00", "prt_fild08", 1.0),
      _meas("c.rrf#0", "2026-11-15 12:00", "abyss_04", 1.0),
      dict(_meas("d.rrf#0", "2026-11-15 13:00", "abyss_04", 1.5), gain=3 * 10 ** 6, quests=[8721],
           quest_at=[[8721, {"server": 100, "manual": 50}]])]
with tempfile.TemporaryDirectory() as tmpr3:
    with open(os.path.join(tmpr3, "q.txt"), "w", encoding="utf-8") as f:
        f.write(xpreport.text(_lrn("s4", qm, {}, {}), "9.9.9"))
    lq = ler.summary(ler.load([tmpr3]))
check("missão 8721" in lq and "1 medida" in lq and "XP ≈ 1.000.000 (33% do trecho)" in lq
      and "bônus na entrega: evento do servidor +100%, manual +50%" in lq and "sem bônus ≈ 400.000" in lq,
      "ferramenta dos relatórios: XP de cada missão (XP real − abates × o normal do personagem) com os bônus ativos "
      "na entrega e a recompensa sem bônus pela regra do programa (×2,5: evento e manual somados)")
# recompensas que o programa mediu vão no relatório (linhas "q"); a ferramenta junta as dos PCs, compara o que o jogo
# pagou com as duas regras de bônus de missão e grava o arquivo para o tools/build_quest_exp.py
full_on = {"server": 100, "vip": 20, "scepter": 30, "kafra": 50, "manual": 50}
qm2 = qm[:3] + [dict(_meas("e.rrf#0", "2026-11-16 10:00", "abyss_04", 1.5), gain=3 * 148560 * 3.5,
                     quests=[3477], quest_at=[[3477, full_on]]),
                dict(_meas("f.rrf#0", "2026-11-16 11:00", "abyss_04", 1.5), gain=3 * 165480 * 3.5,
                     quests=[8663], quest_at=[[8663, full_on]], edge=[8663])]
lrn_q = _lrn("s5", qm2, {}, {})
lrn_q["xp_learn"]["quests"] = [
    dict(src="g.rrf#0", quest=7893, base=15823920, level=190, mult=2.0, date="2026-11-17", rule=2),
    dict(src="h.rrf#1", quest=7895, base=4000000, level=190, mult=2.0, date="2026-11-17", rule=2, **{"with": [7897]}),
    dict(src="i.rrf#0", quest=7899, base=9000000, level=190, mult=1.5, date="2026-11-17")]     # de antes da regra nova
rep_q = xpreport.text(lrn_q, "9.9.9")
rows_q = [json.loads(ln[3:]) for ln in rep_q.splitlines() if ln.startswith("RM|")]
with tempfile.TemporaryDirectory() as tmpr4:
    with open(os.path.join(tmpr4, "q.txt"), "w", encoding="utf-8") as f:
        f.write(rep_q)
    dq = ler.load([tmpr4])
    lq2 = ler.summary(dq)
    build_q = ler.quests_for_build(ler.quest_obs(ler.xp_rows(dq), dq))
check([r["quest"] for r in rows_q if r["t"] == "q"] == [7893, 7895, 7899]
      and [r.get("rule") for r in rows_q if r["t"] == "q"] == [2, 2, None]
      and all(r.get("mid") for r in rows_q if r["t"] == "q")
      and "Recompensas de missão medidas (sem bônus)" in rep_q
      and "pagou ×3,50 · regra do programa ×3,50 (+0%) · regra alternativa ×2,00 (+75%)" in lq2
      and "Erro mediano da regra do programa: 0% em 1 medida" in lq2
      and "Erro mediano da regra alternativa: 75% em 1 medida" in lq2
      and "junto com 7897: o total dividido" in lq2 and "missão 8663" not in lq2.split("Regra do bônus")[0]
      and "pagou 13.500.000 (×1,50 na entrega, pela regra de antes)" in lq2
      and build_q == {"7893": 15823920},
      "relatório e ferramenta: recompensas medidas pelo programa no relatório; a ferramenta compara o que o jogo pagou "
      "com as duas regras, deixa de fora a entrega no instante de uma subida, não aproveita a recompensa sem bônus "
      "medida com a regra de antes e grava só o que é confiável -> %s" % build_q)
# medida da 1.10.0 depois de um Zerar: a missão "pagou" o nível inteiro (Mestre Ferreiro 92 = 1.934.170; 94 com duas
# entregas, a recompensa arredondada) -> descartada; uma medida de verdade da mesma missão passa
check(ler.whole_level(92, 967085 * 2.0, 2.0) and ler.whole_level(94, 672904 * 2.0, 2.0)
      and ler.whole_level(93, 1157020 * 2.0, 2.0) and not ler.whole_level(92, 253420 * 2.0, 2.0)
      and not ler.whole_level(None, 5.0, 1.0),
      "ferramenta dos relatórios: a medida que é a XP do nível inteiro (abates apagados pelo Zerar da 1.10.0) fica de "
      "fora da recompensa e do arquivo para o build")
# a leitura da pasta junta as recompensas medidas (sem repetir) e as aprendidas valem para a previsão
import learnfolder  # noqa: E402
lm = xpmod._learn({})
lm["quests"] = [dict(src="a.rrf#0", quest=3477, base=1, date="2026-11-01")]
learnfolder.merge(lm, {"quests": [dict(src="a.rrf#0", quest=3477, base=2, date="2026-11-01"),
                                  dict(src="b.rrf#0", quest=3477, base=3, date="2026-11-02")]})
_spec_b = importlib.util.spec_from_file_location("build_quest_exp", os.path.join(HERE, "..", "tools",
                                                                                 "build_quest_exp.py"))
build_quest_exp = importlib.util.module_from_spec(_spec_b)
_spec_b.loader.exec_module(build_quest_exp)
with tempfile.TemporaryDirectory() as tmpq:
    pq = os.path.join(tmpq, "r.json")
    with open(pq, "w", encoding="utf-8") as f:
        json.dump({"exp": {"3477": 150000, "x": 5, "8663": -1, "7893": True}}, f)
    rq = build_quest_exp.reports_exp(pq)
check([(x["src"], x["base"]) for x in lm["quests"]] == [("a.rrf#0", 1), ("b.rrf#0", 3)] and rq == {3477: 150000},
      "missões: a leitura da pasta junta as recompensas medidas sem repetir a mesma gravação; o build lê o arquivo da "
      "ferramenta dos relatórios (só números válidos) -> %s %s" % (lm["quests"], rq))
check(len(be) == 1 and be[0][:2] == ("1000322", "252:100") and abs(be[0][2][0] - 2.0) < 1e-9
      and len(lr2.drops) == 2 and lr2.repeated["d"] == 0,
      "ferramenta dos relatórios: efeito de cada bônus de drop com os outros bônus iguais; gravações pequenas iguais "
      "não são tomadas por repetidas -> %s, %d gravações" % ([(r[0], r[1], round(r[2][0], 3)) for r in be],
                                                             len(lr2.drops)))
# leitura única das gravações que já estavam na pasta (processo à parte): em ordem de data, num rascunho, grava só
# o aprendizado; o widget junta (o que ele já tinha fica), marca a pasta como lida e não começa de novo
import learnfolder  # noqa: E402
evf = []
for i, aid in enumerate((52701, 52702, 52703)):
    evf += [(i * 300000, fr.spawn(aid, "mob", 1122, "Goblin")), (i * 300000 + 200, fr.skill_damage(ME, aid, 5000)),
            (i * 300000 + 400, fr.vanish(aid, 1))]
age_before = xpmod.MAX_AGE_S
with tempfile.TemporaryDirectory() as tmpf, tempfile.TemporaryDirectory() as tmpc:
    os.environ["RODPS_CONFIG"] = os.path.join(tmpc, "config.json")      # caches de nomes fora do seu PC
    for name, date, exp, events in (("b.rrf", (2026, 11, 5, 19, 45, 40), 1000 + 111, []),
                                    ("a.rrf", (2026, 11, 5, 19, 35, 0), 1000, evf)):
        with open(os.path.join(tmpf, name), "wb") as f:
            f.write(fr.build(ME, events, date=date, xp=(7100, exp, 10 ** 9))[0])
    with open(os.path.join(tmpc, "config.json"), "w", encoding="utf-8") as f:
        json.dump({"xp_bonuses": {"server": {"on": False, "pct": 100}}, "xp_mode": "lista"}, f)
    recs_f = [os.path.basename(p) for _w, p in learnfolder.recordings([tmpf], busy_s=0)]
    busy_f = learnfolder.recordings([tmpf])                     # acabaram de ser escritas: ficam para o widget
    with open(os.path.join(tmpc, learnfolder.PROGRESS), "w", encoding="utf-8") as f:
        json.dump({"done": 3, "total": 10}, f)
    prog_f = (learnfolder.progress(tmpc), learnfolder.should_start({}, tmpc))   # outro processo lendo: não começa
    res_f = learnfolder.run([tmpf], tmpc, busy_s=0)
    cfg_f = {"xp_learn": {"measures": [dict(src="a.rrf#fim", date="2026-11-05 19:35", map="x", ratio=9.0)]}}
    took = learnfolder.take(cfg_f, tmpc)
    left_f = [n for n in os.listdir(tmpc) if n.startswith("aprendizado_pasta") or n == "erros.log"]
    lf = cfg_f["xp_learn"]
    start_f = (learnfolder.should_start(lf, tmpc), learnfolder.should_start({}, tmpc),
               learnfolder.should_start({"folder_tries": 3}, tmpc))
    os.environ.pop("RODPS_CONFIG", None)
mf = res_f["learn"]["measures"]
check(recs_f == ["a.rrf", "b.rrf"] and busy_f == [] and res_f["files"] == 2 and res_f["errors"] == 0
      and [m["src"] for m in mf] == ["a.rrf#fim"] and abs(mf[0]["ratio"] - 1.0) < 0.01
      and took and left_f == [] and lf["folder_read"]["files"] == 2 and [m["ratio"] for m in lf["measures"]] == [9.0]
      and start_f == (False, True, False) and xpmod.MAX_AGE_S == age_before and prog_f == ((3, 10), False),
      "leitura da pasta: gravações em ordem de data (as que ainda podem estar gravando ficam para o widget), o "
      "rascunho aprende no automático, o widget junta sem trocar o que já tinha, marca a pasta como lida e não "
      "começa de novo -> %s %s %s %s" % (recs_f, [(m["src"], m["ratio"]) for m in mf], left_f, start_f))
# o evento do servidor não muda por causa de um mapa só: XP 50% acima da lista aqui, e os outros mapas fecham
with tempfile.TemporaryDirectory() as tmp9:
    for name, date, exp, events in (("a.rrf", (2026, 11, 5, 19, 35, 0), 1000, ev),
                                    ("b.rrf", (2026, 11, 5, 19, 45, 40), 1000 + 333, [])):
        with open(os.path.join(tmp9, name), "wb") as f:
            f.write(fr.build(ME, events, date=date, xp=(7100, exp, 10 ** 9))[0])
    rf9 = meter.ReplayFile(os.path.join(tmp9, "a.rrf"))
    rf9.poll(max_bytes=1 << 30)
    here9 = xpmod.map_key(rf9.combat.map)
    cfg_o = {"xp_bonuses": {"server": {"on": True, "pct": 100}},
             "xp_corr": {"7100": {"samples": [[1.0, 1000, "2026-11-05 10:00", "z#0", "outro_mapa"]]}}}
    xpmod.calibrate(rf9.combat, cfg_o, meter.xp_after)
    cfg_n = {"xp_bonuses": {"server": {"on": True, "pct": 100}}}
    xpmod.calibrate(rf9.combat, cfg_n, meter.xp_after)
    c_o = xpmod.stored_correction(rf9.combat, cfg_o, here9)
    check(xpmod.settings(cfg_o, rf9.combat)["server"]["pct"] == 100 and abs(c_o[0] - 1.5) < 1e-3
          and xpmod.settings(cfg_n, rf9.combat)["server"]["pct"] == 200,
          "XP automática: XP acima da lista num mapa com os outros mapas fechando é coisa do mapa (a correção dele "
          "aprende ×1,5; o evento do servidor fica em 100%%); sem outros mapas medidos, o evento ainda é deduzido "
          "-> %s %s %s" % (xpmod.settings(cfg_o, rf9.combat)["server"], c_o, xpmod.settings(cfg_n, rf9.combat)["server"]))
# Monster Spotlight por monstro (lista do evento de 10/11 a 07/12/2026): no Lago do Abismo 4 só Ferus Esqueleto
# (20616) e Acidus Esqueleto (20617) rendem +50%; Ferus Roxo (20612) não. O mapa marcado vale só para quem está
# fora da lista, e desligar o bônus desliga os dois
evs = []
for i, (aid, mob, nm) in enumerate(((73001, 20616, "Ferus Esqueleto"), (73002, 20612, "Ferus Roxo"),
                                    (73003, 20617, "Acidus Esqueleto"))):
    evs += [(i * 1000, fr.spawn(aid, "mob", mob, nm)), (i * 1000 + 300, fr.skill_damage(ME, aid, 5000)),
            (i * 1000 + 400, fr.vanish(aid, 1))]
csp = combat_of(fr.build(ME, evs, date=(2026, 11, 17, 3, 26, 41), map_name="abyss_04")[0])
cso = combat_of(fr.build(ME, evs, date=(2026, 12, 9, 3, 26, 41), map_name="abyss_04")[0])


def _spot_ratio(cmb, cfg):
    on = {r["mob"]: r["total"] for r in xpmod.estimate(cmb, dict(cfg, xp_mode="lista"))["rows"]}
    off = {r["mob"]: r["total"] for r in xpmod.estimate(cmb, dict(cfg, xp_mode="lista", xp_bonuses={
        "spot": {"on": False, "pct": 20}}))["rows"]}
    return [round(on[m] / off[m], 3) for m in (20616, 20612, 20617)]


# estimativa guardada: A, depois B (outros bônus), depois A de novo (vem guardada) deixa nas linhas os totais de A
_cfg_a, _cfg_b = {"xp_mode": "lista"}, {"xp_mode": "lista", "xp_bonuses": {"spot": {"on": False, "pct": 20}}}
_ea = xpmod.estimate(csp, _cfg_a)
_ta = [r["total"] for r in _ea["rows"]]
_eb = xpmod.estimate(csp, _cfg_b)
_tb = [r["total"] for r in _eb["rows"]]
_ea2 = xpmod.estimate(csp, _cfg_a)
check(_ta != _tb and [r["total"] for r in _ea2["rows"]] == _ta and _ea2["xp"] == _ea["xp"] and _ea2 is not _ea,
      "XP: a estimativa guardada devolve o mesmo resultado e regrava nas linhas os totais dela -> %s %s" % (_ta, _tb))
sp_plain = _spot_ratio(csp, {})
sp_mark = _spot_ratio(csp, {"xp_spot": {"abyss_04": {"pct": 20}}})
sp_late = _spot_ratio(cso, {})
check(sp_plain == [1.5, 1.0, 1.5] and sp_mark == [1.5, 1.2, 1.5] and sp_late == [1.0, 1.0, 1.0]
      and xpmod.event_spots(csp).get(21542) == 20
      and xpmod.spot_kills(csp) == {50.0: {"Ferus Esqueleto": 1, "Acidus Esqueleto": 1}},
      "XP: Monster Spotlight vale por monstro da lista do evento (+50%% só nos Esqueletos do Lago do Abismo), o mapa "
      "marcado só para os de fora da lista, e só no período do evento -> %s %s %s" % (sp_plain, sp_mark, sp_late))
# manual que vence depois de uma morte: a morte encerra os status no medidor, mas o manual segue; quando o jogo
# avisa que ele acabou (o "desligou" chega depois da morte), a XP para de contar o bônus ali (fdgsrb: 5,8 min,
# e o programa contava até o fim da gravação)
evm = [(1000, fr.status(ME, 250, True, 1800000, 1800000, 50)), (5000, fr.vanish(ME, 1)),
       (20000, fr.status(ME, 250, False, 0, 0, 0)), (30000, fr.skill_damage(ME, 77, 1))]
cm = combat_of(fr.build(ME, evm)[0])
cm2 = combat_of(fr.build(ME, evm[:2] + evm[3:])[0])
man = xpmod.windows(cm, {})["manual"]
man2 = xpmod.windows(cm2, {})["manual"]
check(man == [(1000, 20000, 50)] and man2 == [(1000, 30000, 50)] and cm.lasting(250) == [(1000, 20000)],
      "XP: manual que vence depois de uma morte para de contar quando o jogo avisa (sem o aviso, segue pela duração) "
      "-> %s %s" % (man, man2))
# trecho com morte de quem grava não calibra (a morte tira XP e o replay não diz quanto)
evd2 = []
for i, aid in enumerate((52601, 52602, 52603, 52604)):
    evd2 += [(i * 60000, fr.spawn(aid, "mob", 1124, "Goblin")), (i * 60000 + 300, fr.skill_damage(ME, aid, 5000)),
             (i * 60000 + 400, fr.vanish(aid, 1))]
    if i == 2:
        evd2.append((i * 60000 + 500, fr.hp(241, rrf.SP_BASELEVEL)))
cl_ok = combat_of(fr.build(ME, evd2, xp=(7200, 1000 - 204, 1000))[0])
cl_dead = combat_of(fr.build(ME, sorted(evd2 + [(70000, fr.vanish(ME, 1))], key=lambda x: x[0]),
                             xp=(7200, 1000 - 204, 1000))[0])
cl_ins = combat_of(fr.build(ME, sorted(evd2 + [(70000, fr.vanish(ME, 1)), (70010, struct.pack(
    "<HHIIHB", rrf.P_ITEM_USE, 20, 6413, ME, 43, 1))], key=lambda x: x[0]), xp=(7200, 1000 - 204, 1000))[0])
sc_ok = xpmod.session_correction(cl_ok, {"xp_mode": "medido"})
sc_dead = xpmod.session_correction(cl_dead, {"xp_mode": "medido"})
sc_ins = xpmod.session_correction(cl_ins, {"xp_mode": "medido"})
check(sc_ok and abs(sc_ok[0] - 2.0) < 1e-9 and sc_dead and abs(sc_dead[0] - 254 / 102.0) < 1e-9
      and sc_ins and abs(sc_ins[0] - 2.0) < 1e-9 and xpmod.died_in(cl_dead, 0, 130000)
      and not xpmod.died_in(cl_ok, 0, 130000) and not xpmod.died_in(cl_ins, 0, 130000)
      and xpmod.lost_deaths(cl_dead) == [70000] and xpmod.lost_deaths(cl_ins) == [],
      "XP: morte sem seguro tira 5%% do nível, e a medida da subida de nível soma isso de volta (204 + 50 = 254 em "
      "102 pela lista); com o Seguro Estendido gasto na morte nada muda -> %s %s %s" % (sc_ok, sc_dead, sc_ins))
# a previsão desconta a morte sem seguro (5% do nível, nunca abaixo de 0) e avisa
evd3 = []
for i, aid in enumerate((52701, 52702, 52703)):
    evd3 += [(i * 60000, fr.spawn(aid, "mob", 1124, "Goblin")), (i * 60000 + 300, fr.skill_damage(ME, aid, 5000)),
             (i * 60000 + 400, fr.vanish(aid, 1))]
evd3.append((200000, fr.skill_damage(ME, 77, 1)))
p_ok = xpmod.progress(combat_of(fr.build(ME, evd3, xp=(7200, 500, 1000))[0]), {})
c_dead3 = combat_of(fr.build(ME, sorted(evd3 + [(90000, fr.vanish(ME, 1))], key=lambda x: x[0]),
                             xp=(7200, 500, 1000))[0])
p_dead = xpmod.progress(c_dead3, {})
p_ins = xpmod.progress(combat_of(fr.build(ME, sorted(evd3 + [(90000, fr.vanish(ME, 1)), (90005, struct.pack(
    "<HHIIHB", rrf.P_ITEM_USE, 20, 6413, ME, 9, 1))], key=lambda x: x[0]), xp=(7200, 500, 1000))[0]), {})
p_cap = xpmod.progress(combat_of(fr.build(ME, sorted(evd3 + [(100, fr.vanish(ME, 1))], key=lambda x: x[0]),
                                          xp=(7200, 10, 1000))[0]), {})
check(abs(p_ok["xp"] - p_dead["xp"] - 50) < 1e-6 and abs(p_ins["xp"] - p_ok["xp"]) < 1e-6 and p_dead["deaths"] == 1
      and abs(p_cap["lost"] - 10) < 1e-6 and xpmod.death_note(c_dead3, {}) == (1, 5.0)
      and xpmod.death_text(1, 5.0) == "morte sem seguro −5%",
      "XP: a previsão desconta 5%% do nível por morte sem seguro (nada com o Seguro Estendido; nunca mais do que "
      "havia) e avisa -> %s %s %s %s" % (round(p_ok["xp"]), round(p_dead["xp"]), round(p_ins["xp"]), p_cap["lost"]))
# no período de um Monster Spotlight conhecido o automático não adivinha mapa: a marca automática antiga sai, a
# feita à mão fica
with tempfile.TemporaryDirectory() as tmp8:
    for name, date, exp, events in (("a.rrf", (2026, 11, 17, 19, 35, 0), 1000, ev),
                                    ("b.rrf", (2026, 11, 17, 19, 45, 40), 1000 + 133, [])):
        with open(os.path.join(tmp8, name), "wb") as f:
            f.write(fr.build(ME, events, date=date, xp=(7100, exp, 10 ** 9))[0])
    rf8 = meter.ReplayFile(os.path.join(tmp8, "a.rrf"))
    rf8.poll(max_bytes=1 << 30)
    here8 = xpmod.map_key(rf8.combat.map)
    cfg8 = {"xp_spot": {here8: {"pct": 20, "when": "2026-11-12", "auto": True},
                        "outro": {"pct": 50, "when": "2026-11-12", "auto": False}}}
    xpmod.calibrate(rf8.combat, cfg8, meter.xp_after)
    cfg9 = {}
    xpmod.calibrate(rf8.combat, cfg9, meter.xp_after)
    check(cfg8["xp_spot"] == {"outro": {"pct": 50, "when": "2026-11-12", "auto": False}} and not cfg9.get("xp_spot"),
          "XP automática: no período do Monster Spotlight (lista oficial na conta) nenhum mapa é marcado por palpite e "
          "a marca automática antiga sai; a feita à mão fica -> %s %s" % (cfg8.get("xp_spot"), cfg9.get("xp_spot")))
# nome de disfarce na instância: os MVPs do Laboratório Central chegam todos como "Criatura não identificada"
evd = [(0, fr.spawn(71001, "mob", 1087, "\x1c52Z2Bw\x1c", boss=2)), (0, fr.spawn(71002, "mob", 1980, "Rótulo")),
       (0, fr.spawn(71003, "mob", 2087, "Rótulo")), (0, fr.spawn(71004, "mob", 20641, "Broken Robovac#3")),
       (0, fr.spawn(71005, "mob", 1002, "Nome do jogo")), (0, fr.spawn(71006, "mob", 20581, "#grn_1")),
       (0, fr.spawn(71007, "mob", 20639, "2 Zone Patrol#1")), (0, fr.spawn(71008, "mob", 20641, "2 Zone Patrol#1"))]
cd = combat_of(fr.build(ME, evd)[0])
got = [cd.name_of(a) for a in (71001, 71002, 71003, 71004, 71005, 71006, 71007, 71008)]
check(got[:3] == [meter.monster_name(1087), meter.monster_name(1980), meter.monster_name(2087)] and all(got[:3])
      and got[3] == "Broken Robovac" and got[4] == "Nome do jogo" and got[5] == meter.monster_name(20581) and got[5]
      and got[6] == got[7] == "2 Zone Patrol",
      "nomes: disfarce da instância (chave conhecida ou mesmo nome em monstros diferentes) vira o nome de verdade; "
      "rótulo \"nome#n\" aparece como no jogo, sem o #, mesmo repetido em monstros diferentes; o nome normal "
      "continua -> %s" % got)
# monstros do Lago do Abismo 4 (abyss_04) com XP; sem nenhum monstro de XP conhecida a previsão diz isso
check(all(xpmod.MOB_EXP.get(m) for m in range(20612, 20618)) and xpmod.MOB_EXP[20617][:2] == [207, 249407]
      and xpmod.MOB_EXP[20773][1] == 252562 and xpmod.MOB_EXP[20604][1] == 179251 and xpmod.MOB_EXP[1085][1:] == [0, 0],
      "XP: os monstros do Lago do Abismo 4 têm XP (não ficam em \"calculando\" para sempre)")
# XP de cada nível da 3ª classe (Mestre Estelar 4239), a mesma que o jogo mandou no começo das gravações
check(xpmod.table_need(4239, 163) == 132704283 and xpmod.table_need(4239, 180) == 371309911
      and xpmod.table_need(4239, 200) is None and xpmod.table_need(4302, 240) == 45000661693
      and xpmod.table_need(4302, 248) == 220850071960 and xpmod.table_need(999999, 100) is None,
      "XP: a XP do nível vem da tabela também fora da 4ª classe (o %% e o tempo até o nível seguem depois de upar)")
# 4ª classe do 200 ao 223: o que o jogo mandou no 200 e no 201 (Lago do Abismo) e no 224; do 220 em diante × 1,22
check(xpmod.table_need(4302, 200) == 653047446 and xpmod.table_need(4302, 201) == 655006588
      and xpmod.table_need(4253, 219) == 691293473 and xpmod.table_need(4302, 220) == 691293473 * 122 // 100
      and xpmod.table_need(4302, 224) == 1868364511 and xpmod.table_need(4262, 246) == 148380859958
      and xpmod.table_need(4302, 249) == 269437087791,
      "XP: a XP dos níveis 200 a 223 da 4ª classe é conhecida (o %% e o tempo até o nível seguem ao subir do 200 "
      "para o 201) -> %s" % [xpmod.table_need(4302, lv) for lv in (200, 201, 219, 220, 224)])
# classes 1 e 2 do 79 ao 98: o LATAM não reduziu a XP como o rAthena (um Ferreiro no 96 recebeu 2.098.423 do jogo;
# no 76 as duas tabelas conferem); transcendentais pela mesma tabela antiga; o Superaprendiz (23) tem tabela;
# Doram e 3ª classe continuam a do rAthena
got = [xpmod.table_need(j, lv) for j, lv in ((10, 76), (10, 78), (10, 79), (10, 96), (10, 97), (10, 98), (10, 99),
                                              (4011, 96), (23, 96), (4218, 96), (4239, 175))]
check(got == [149620, 158216, 181403, 2098423, 2465723, 2979788, None, 3567320, 2098423, 890438, 320295193],
      "XP: classes 1 e 2 do 79 ao 98 pela XP do LATAM (o \"já subiu\" antes da hora num Ferreiro 96→97) -> %s" % got)
old_s = {"xp_corr": {"7100": {"samples": [[2.0, 100, "2026-10-01 10:00", "x#0"], [1.0, 100, "2026-11-05 10:00", "y#0"]]}}}
new_s = {"xp_corr": {"7100": {"samples": [[2.0, 100, "2026-10-20 10:00", "x#0"], [1.0, 100, "2026-11-05 10:00", "y#0"]]}}}
check(xpmod.stored_correction(cq, old_s) == (1.0, 1) and xpmod.stored_correction(cq, new_s) == (1.5, 2),
      "XP: a correção guardada usa as medidas de até 30 dias antes da mais nova -> %s %s"
      % (xpmod.stored_correction(cq, old_s), xpmod.stored_correction(cq, new_s)))
xpmod.MAX_AGE_S = 24 * 3600

# --- Milagre Solar, Lunar e Estelar (status 160 de 1 hora, sem ícone) e bônus dos itens ----------------
ev = [(1000, fr.status(ME, 984, True, 2592000, 2592000, 0)),          # VIP
      (5000, fr.status(ME, meter.MIRACLE_EFST, True, 3600000, 3600000, 1)),
      (8000, fr.vanish(ME, 1)),                                            # morreu: VIP e Milagre continuam
      (20000, fr.skill_damage(ME, 77, 1))]
c = combat_of(fr.build(ME, ev)[0])
check(c.miracle_windows() == [(5000, c.now)] and any(a[2] == "miracle" for a in c.alerts)
      and c.lasting(984) == [(1000, c.now)],
      "Milagre: status 160 de 1 h vira o Milagre (com aviso); ele e o VIP não acabam com a morte -> %s" % c.miracle_windows())
def mapmove(name, x=100, y=100):
    return struct.pack("<H16sHH", rrf.P_MAPMOVE, name.encode() + b".gat", x, y)


ev = [(5000, fr.status(ME, meter.MIRACLE_EFST, True, 3600000, 3600000, 1)),
      (20000, fr.status(ME, meter.MIRACLE_EFST, True, 3600000, 3600000, 1)),     # proc de novo: mais 1 hora
      (20300, fr.status(ME, meter.MIRACLE_EFST, True, 3600000, 3600000, 1)),     # o mesmo proc repetido
      (30000, mapmove("prt_fild08")),                                            # teleporte no mesmo mapa
      (40000, mapmove("aldebaran")),                                             # outro mapa: segue, a confirmar
      (50000, fr.skill_damage(ME, 77, 1))]
c = combat_of(fr.build(ME, ev)[0])
check(c.miracle_windows() == [(5000, 50000)] and sum(a[2] == "miracle" for a in c.alerts) == 2
      and c.miracle_left() is not None and c.miracle_uncertain() == 40000,
      "Milagre: proc de novo renova (com aviso); outro mapa não tira, só deixa a confirmar -> %s %s"
      % (c.miracle_windows(), c.miracle_uncertain()))
c = combat_of(fr.build(ME, ev[:5] + [(45000, fr.status(ME, meter.MIRACLE_EFST, False)),
                                     (50000, fr.skill_damage(ME, 77, 1))])[0])
check(c.miracle_windows() == [(5000, 45000)] and c.miracle_left() is None,
      "Milagre: quando o jogo avisa que acabou, acaba -> %s" % c.miracle_windows())
c = combat_of(fr.build(ME, [(5000, fr.status(ME, meter.MIRACLE_EFST, True, 3600000, 3600000, 1)),
                            (8000, fr.vanish(ME, 1)), (9000, fr.status(ME, meter.MIRACLE_EFST, True, 3600000,
                                                                       3600000, 1)),
                            (12000, fr.skill_damage(ME, 77, 1))])[0])
check(c.miracle_uncertain() is None and c.miracle_windows() == [(5000, 12000)],
      "Milagre: depois de morrer fica a confirmar até um novo proc confirmar")
# 1.2.2: o rodapé travava em "1 min" quando a hora acabava (o jogo nunca manda o "acabou")
c = combat_of(fr.build(ME, [(5000, fr.status(ME, meter.MIRACLE_EFST, True, 3600000, 3600000, 1)),
                            (3606000, fr.skill_damage(ME, 77, 1))])[0])
check(c.miracle_left() is None and c.miracle_windows() == [(5000, 3605000)],
      "Milagre: 1 hora depois do último proc ele acaba e sai do rodapé -> %s" % c.miracle_windows())
c = combat_of(fr.build(ME, [(5000, fr.status(ME, meter.MIRACLE_EFST, True, 3600000, 3600000, 1)),
                            (3000000, fr.status(ME, meter.MIRACLE_EFST, True, 3600000, 3600000, 1)),
                            (3700000, fr.skill_damage(ME, 77, 1))])[0])
check(c.miracle_left() == 3000000 + 3600000 - 3700000,
      "Milagre: proc aos 50 min renova a hora (não trava no fim da primeira) -> %s" % c.miracle_left())


# reiniciou a gravação com o Milagre ligado: o que falta de verdade vem logo depois do efeito no registro do início;
# o restante do fim do registro é o do último aviso do servidor (no Milagre, sempre a hora cheia do proc)
def combat_start(data):
    h = rrf.Header(data)
    c = meter.Combat(rrf.Session(h, data), 10000)
    c.start_statuses(rrf.statuses_at_start(h, data))     # como o ReplayFile, antes do fluxo
    r = rrf.StreamReader(h.keys, rrf.WANTED)
    c.feed(r.feed(data[h.stream_offset:]), r.last_time)
    c.finished = True
    return c


data = fr.build(ME, [(5000, fr.skill_damage(ME, 77, 1))],
                buffs=[(meter.MIRACLE_EFST, 611387, 3600000, 3600000), (39, 1395727, 1800000, 1414082),
                       (802, 999999, 9999, 9999), (895, -18355, 0, 0)])[0]
got = rrf.statuses_at_start(rrf.Header(data), data)
c = combat_start(data)
check(got == [(meter.MIRACLE_EFST, 3600000, 611387), (39, 1800000, 1395727), (802, 9999, 9999), (895, 0, 0)]
      and c.status_on[(ME, 39)][2] == 1395727,
      "buffs do início: vale o que faltava quando a gravação começou (o sem tempo fica como estava) -> %s" % got)
check(c.miracle_left() == 611387 - 5000 and c.miracle_windows() == [(0, 5000)]
      and not any(a[2] == "miracle" for a in c.alerts),
      "Milagre já ligado no início: conta o que falta de verdade, não 1 hora (e sem aviso de novo) -> %s"
      % c.miracle_left())
c = combat_start(fr.build(ME, [(700000, fr.skill_damage(ME, 77, 1))],
                          buffs=[(meter.MIRACLE_EFST, 611387, 3600000, 3600000)])[0])
check(c.miracle_left() is None and c.miracle_windows() == [(0, 611387)],
      "Milagre já ligado no início: acaba na hora certa -> %s" % c.miracle_windows())
# buff que passou do tempo que o jogo mandou sem o "acabou" chegar (31 em ~32.600 nas gravações do usuário, como um
# Magnificat): acaba na hora; o aviso do jogo continua valendo quando chega (antes do tempo: perdeu o buff)
c = combat_of(fr.build(ME, [(1000, fr.status(ME, 20, True, 90000, 90000, 1)),           # Magnificat de 90 s
                            (2000, fr.status(ME, 10, True, 240000, 240000, 10)),          # Bênção de 240 s...
                            (30000, fr.status(ME, 10, False)),                             # ...perdida aos 30 s
                            (93000, fr.skill_damage(ME, 77, 1))])[0])
mag_93 = [s for s in c.statuses(ME) if s[1] == 20]
active_93 = c.status_active((ME, 20))
c = combat_of(fr.build(ME, [(1000, fr.status(ME, 20, True, 90000, 90000, 1)), (2000, fr.status(ME, 10, True, 240000, 240000, 10)),
                            (30000, fr.status(ME, 10, False)), (200000, fr.status(ME, 20, True, 90000, 90000, 1)),
                            (250000, fr.skill_damage(ME, 77, 1))])[0])
mag = sorted(s[2:] for s in c.statuses(ME) if s[1] == 20)
bless = [s[2:] for s in c.statuses(ME) if s[1] == 10]
check(mag_93 == [(ME, 20, 1000, 93000)] and active_93 and mag == [(1000, 91000), (200000, 250000)]
      and bless == [(2000, 30000)] and c.status_active((ME, 20)),
      "buffs: o aviso do jogo encerra antes da hora; sem o aviso, passado o tempo (+5 s) acaba na hora certa, e ligar "
      "de novo abre outro trecho -> %s %s" % (mag, bless))

# reiniciou para calibrar: a gravação nova (até 3 min depois, mesmo personagem) segue o ritmo do fim da anterior,
# sem outros 10 min de "calculando…" no "Até o próximo nível"
ea = []
for i in range(73):                                                     # um abate a cada 10 s por 12 min
    aid = 54000 + i
    ea += [(i * 10000, fr.spawn(aid, "mob", 1124, "Goblin")), (i * 10000 + 300, fr.skill_damage(ME, aid, 5000)),
           (i * 10000 + 400, fr.vanish(aid, 1))]
c_a = combat_of(fr.build(ME, ea, date=(2026, 11, 19, 20, 0, 0), xp=(7311, 1000, 10 ** 9))[0])


def restarted(date, gid=7311, n=1):
    ev = []
    for i in range(n):                                                  # o 1º abate 1 min depois de começar
        aid = 54100 + i
        ev += [(60000 + i * 10000, fr.spawn(aid, "mob", 1124, "Goblin")),
               (60300 + i * 10000, fr.skill_damage(ME, aid, 5000)), (60400 + i * 10000, fr.vanish(aid, 1))]
    return combat_of(fr.build(ME, ev, date=date, xp=(gid, 1000 + 73 * 34, 10 ** 9))[0])


c_b = restarted((2026, 11, 19, 20, 12, 30))                              # 30 s depois do fim da anterior
before = (xpmod.warming_up(c_b, {}), xpmod.time_to_level(c_b, {}))
linked = xpmod.carry_from(c_b, c_a, {})
pace_a, pace_b = xpmod.recent_pace(c_a, {}), xpmod.recent_pace(c_b, {})
check(before == (True, (None, None)) and linked and not xpmod.warming_up(c_b, {})
      and xpmod.time_to_level(c_b, {})[0] and pace_a and abs(pace_b - pace_a) < 1e-6,
      "XP: reiniciar a gravação não volta ao \"calculando…\": a nova segue o ritmo do fim da anterior -> %s %s/min"
      % (before, pace_b and round(pace_b, 1)))
far, other, old = (restarted((2026, 11, 19, 20, 16, 0)), restarted((2026, 11, 19, 20, 12, 30), gid=7312),
                   restarted((2026, 11, 19, 19, 0, 0)))
check(not xpmod.carry_from(far, c_a, {}) and not xpmod.carry_from(other, c_a, {})
      and not xpmod.carry_from(old, c_a, {}) and xpmod.warming_up(far, {}) and xpmod.carry(other) is None,
      "XP: só continua a gravação do mesmo personagem que acabou até 3 min antes (nem outra, nem uma velha aberta)")
c_c = restarted((2026, 11, 19, 20, 14, 0))                              # reiniciou de novo, 30 s depois da 2ª
pace_c = xpmod.recent_pace(c_c, {}) if xpmod.carry_from(c_c, c_b, {}) else None
c_d = restarted((2026, 11, 19, 20, 12, 30), n=61)                       # 10 min de farm só dela: não usa a anterior
xpmod.carry_from(c_d, c_a, {})
check(pace_c and abs(pace_c - pace_a) / pace_a < 0.1 and xpmod.recent_parts(c_d, {})[1:] == (0.0, 0.0),
      "XP: reiniciar duas vezes seguidas mantém o ritmo; com 10 min de farm na nova, a anterior sai da conta -> %s"
      % (pace_c and round(pace_c, 1)))

# o Milagre dobra a XP quando liga e quando acaba: o ritmo dos últimos 10 min vê a mudança na hora, não 10 min depois
# (um jogador subiu para o 250 uns 8 min depois do previsto: o Milagre acabou 14 min antes da subida, 2026-11-19)
def farm_miracle(extra=(), date=(2026, 11, 19, 21, 0, 0), first=0):
    ev = list(extra)
    for i in range(73):                                                 # um abate a cada 10 s por 12 min
        aid = 56000 + first + i
        ev += [(i * 10000 + 2000, fr.spawn(aid, "mob", 1124, "Goblin")),
               (i * 10000 + 2300, fr.skill_damage(ME, aid, 5000)), (i * 10000 + 2400, fr.vanish(aid, 1))]
    return combat_of(fr.build(ME, sorted(ev, key=lambda e: e[0]), date=date, xp=(7320, 1000, 10 ** 9))[0])


MIR_ON = fr.status(ME, meter.MIRACLE_EFST, True, 3600000, 3600000, 1)
m_plain = farm_miracle()
m_ended = farm_miracle([(1000, MIR_ON), (480000, fr.status(ME, meter.MIRACLE_EFST, False))])    # acabou aos 8 min
m_began = farm_miracle([(480000, MIR_ON)])                                                    # ligou aos 8 min
p_plain, p_ended, p_began = (xpmod.recent_pace(m_plain, {}), xpmod.recent_pace(m_ended, {}),
                             xpmod.recent_pace(m_began, {}))
check(p_plain and abs(p_ended / p_plain - 1.0) < 1e-6 and abs(p_began / p_plain - 2.0) < 1e-6
      and abs(xpmod.time_to_level(m_ended, {})[0] / xpmod.time_to_level(m_plain, {})[0] - 1.0) < 0.02,
      "XP: o Milagre que acabou (ou ligou) no meio dos últimos 10 min muda o ritmo do \"Até o próximo nível\" na hora "
      "-> %.2f e %.2f do ritmo sem Milagre" % (p_ended / p_plain, p_began / p_plain))
m_a = farm_miracle([(1000, MIR_ON)])                                    # com Milagre até o fim...
m_b = combat_of(fr.build(ME, [(60000, fr.spawn(56900, "mob", 1124, "Goblin")),
                              (60300, fr.skill_damage(ME, 56900, 5000)), (60400, fr.vanish(56900, 1))],
                         date=(2026, 11, 19, 21, 12, 32), xp=(7320, 1000 + 73 * 68, 10 ** 9))[0])   # ...e a nova sem
xpmod.carry_from(m_b, m_a, {})
check(abs(xpmod.recent_pace(m_b, {}) * 2.0 / xpmod.recent_pace(m_a, {}) - 1.0) < 0.05,
      "XP: reiniciou e o Milagre não veio junto: o ritmo que veio da gravação anterior cai para a metade -> %.2f"
      % (xpmod.recent_pace(m_b, {}) / xpmod.recent_pace(m_a, {})))

# o aviso de calibrar voltava depois de reiniciar (relato de um jogador no clock_01, 2026-11-19): a gravação começava
# na cidade e a medida ficava sem mapa; o jogo leva 1,5 a 3 min para parar e começar outra (o limite era 1 min); e o
# aviso aparecia quando gravar de novo nem mediria (missão entregue, monstro sem XP no trecho)
def farm_clock(extra=()):
    ev = [(1000, fr.spawn(55000, "mob", 1124, "Goblin")), (1300, fr.skill_damage(ME, 55000, 5000)),
          (1400, fr.vanish(55000, 1)), (60000, fr.map_move("clock_01", 100, 100))]     # 1 abate na cidade, 33 na torre
    for i in range(33):
        aid = 55001 + i
        ev += [(70000 + i * 20000, fr.spawn(aid, "mob", 1124, "Goblin")),
               (70300 + i * 20000, fr.skill_damage(ME, aid, 5000)), (70400 + i * 20000, fr.vanish(aid, 1))]
    return sorted(ev + list(extra), key=lambda e: e[0])


ck = combat_of(fr.build(ME, farm_clock(), map_name="aldebaran", xp=(7500, 100, 10 ** 9))[0])
ck.finished = False
cq_ = combat_of(fr.build(ME, farm_clock([(500000, fr.quest_done(3477))]), map_name="aldebaran",
                         xp=(7500, 100, 10 ** 9))[0])
cu_ = combat_of(fr.build(ME, farm_clock([(500000, fr.spawn(55100, "mob", 21999, "")),
                                         (500300, fr.skill_damage(ME, 55100, 5000)), (500400, fr.vanish(55100, 1)),
                                         (520000, fr.spawn(55101, "mob", 21999, "")),     # 2 entre 33: 6% da lista
                                         (520300, fr.skill_damage(ME, 55101, 5000)), (520400, fr.vanish(55101, 1))]),
                         map_name="aldebaran", xp=(7500, 100, 10 ** 9))[0])
cq_.finished = cu_.finished = False
log = {"xp_learn": {"measures": [
    dict(src="x.rrf#0", date="2026-10-20 10:00", map="clock_01", mins=12, kills=300, ratio=1.1, gain=5000, char="9999",
         quests=[]),
    dict(src="y.rrf#0", date="2026-10-20 11:00", map="pay_fild01", mins=12, kills=300, ratio=1.0, gain=5000,
         char="9999", quests=[]),
    dict(src="z.rrf#fim", date="2026-10-20 12:00", map="gef_fild06", mins=12, kills=300, ratio=0.5, gain=5000,
         char="9999", quests=[3477])]}}
p_log = xpmod.predict(log, 7500, "clock_01")
check(xpmod._one_map(ck, 0, ck.now) is None and xpmod._kill_map(ck, 0, ck.now) == "clock_01"
      and xpmod.calibration_hint(ck, {}) == "clock_01" and xpmod.calibration_hint(cq_, {}) is None
      and xpmod.calibration_hint(cu_, {}) is None and xpmod.calibration_hint(ck, log) is None
      and p_log is not None and p_log[1] == "registro" and abs(p_log[0] - 1.1) < 1e-9
      and xpmod.predict(log, 7500, "gef_fild06") is None,
      "XP: começou na cidade e farmou no clock_01: a medida é do clock_01; sem aviso quando gravar de novo não mede "
      "(missão, monstro sem XP) ou quando o mapa já foi medido antes (registro, sem as com missão) -> %s" % (p_log,))
with tempfile.TemporaryDirectory() as tmp:
    def pair(gap_s, name, gid):
        data, _off = fr.build(ME, farm_clock(), date=(2026, 11, 19, 10, 0, 0), map_name="aldebaran",
                              xp=(gid, 1000, 10 ** 9))
        pa = os.path.join(tmp, name + "_a.rrf")
        with open(pa, "wb") as f:
            f.write(data)
        end = 10 * 3600 + 70400 // 1000 + 32 * 20 + gap_s           # o último abate fecha a gravação
        when = (2026, 11, 19, end // 3600, end // 60 % 60, end % 60)
        data, _off = fr.build(ME, [], date=when, xp=(gid, 1000 + 34 * 34 * 3, 10 ** 9))
        with open(os.path.join(tmp, name + "_b.rrf"), "wb") as f:
            f.write(data)
        rf = meter.ReplayFile(pa)
        rf.poll(max_bytes=1 << 30)
        cfg_p = {}
        xpmod.calibrate(rf.combat, cfg_p, meter.xp_after)
        return [(x[3].split("#")[1], x[4]) for x in (cfg_p.get("xp_corr") or {}).get(str(gid), {}).get("samples", [])]
    got2, got4 = pair(150, "dois", 7501), pair(240, "quatro", 7502)
check(got2 == [("fim", "clock_01")] and got4 == [],
      "XP: a gravação seguinte 2,5 min depois ainda mede (o jogo demora para parar e começar outra), 4 min não; a "
      "medida é do mapa dos abates -> %s / %s" % (got2, got4))


# resumo da sessão (o usuário, 2026-11-19): o antigo "Sorte grande" (qualquer carta ou favorito) era fácil demais;
# agora a carta de MVP, a mão de 6 cartas ou mais e o item marcado são destaques separados
def loot(items, mob=1039):
    """O Bafomé morre e deixa cair cada item de `items`; quem grava pega todos."""
    ev = [(0, fr.spawn(58000, "mob", mob, "Bafomé", boss=mob == 1039)), (500, fr.skill_damage(ME, 58000, 100)),
          (900, fr.vanish(58000, 1))]
    for i, item in enumerate(items):
        mid = 950000 + i
        ev += [(1000, item_fall(mid, item, 100 + i, 100)), (2000 + i * 300, pick_action(ME, mid)),
               (2010 + i * 300, struct.pack("<HI", rrf.P_ITEM_GONE, mid)), (2050 + i * 300, pickup_ack(item))]
    return combat_of(fr.build(ME, ev)[0])


hl_mvp = session.highlights(loot([4147, 4001]), {})
hl_six = session.highlights(loot([4001, 4001, 4001, 4002, 4004, 4006]), {})
hl_five = session.highlights(loot([4001, 4001, 4002, 4004, 4006]), {})
hl_fav = session.highlights(loot([607], 1002), {}, favs=[607])
hl_ping = session.highlights(loot([607], 1002), {}, marked=[607])
first = hl_mvp[0] if hl_mvp else {}
six = next((h for h in hl_six if h["key"] == "cards"), {})
check(first.get("key") == "mvp_card" and first["deal"]["cards"] == [4147] and first["deal"]["mob"] == 1039
      and first["deal"]["name"] and not any(h["key"] == "cards" for h in hl_mvp)
      and six.get("deal", {}).get("n") == 6 and len(six["deal"]["cards"]) == 6
      and not any(h["key"] == "cards" for h in hl_five)
      and [h["key"] for h in hl_fav] == ["marked"] and [h["key"] for h in hl_ping] == ["marked"]
      and not session.highlights(loot([607], 1002), {})
      and not {"cards", "marked"} & set(session.hl_chosen({"session_hl_off": ["card"]}))
      and "mvp_card" in session.hl_chosen({"session_hl_off": ["card"]}),
      "resumo da sessão: carta de MVP (com quem deixou cair) na frente; mão de cartas só com 6 ou mais; item favorito "
      "ou marcado nos avisos à parte; quem desligou o antigo \"Sorte grande\" fica sem os dois novos -> %s / %s"
      % ([h["key"] for h in hl_mvp], six.get("chip")))
items = {31975: {"identifiedDisplayName": "Visual Batata-doce na Boca", "identifiedDescriptionName": {
            1: "[Durante o Evento]", 2: "EXP obtida por monstros +5%.", 3: "-", 4: "Conjunto",
            5: "[Visual] Chapéu do Festival da Colheita", 6: "Dano físico +10%.",
            7: "EXP obtida por monstros +5% adicional.", 8: "-", 9: "Conjunto", 10: "[Visual] Espetinhos",
            11: "EXP obtida por monstros +5% adicional.", 12: "--------------------------", 13: "Tipo: Visual"}},
         31368: {"identifiedDisplayName": "[Visual] Chapéu do Festival da Colheita"},
         300834: {"identifiedDisplayName": "Carta Baby Shark", "identifiedDescriptionName": {
             1: "EXP adquirida ao derrotar a raça Planta +10%.", 2: "EXP adquirida ao derrotar monstros +15%."}}}
table = xpmod.parse_gear(items)
names = {i: xpmod._norm(v["identifiedDisplayName"]) for i, v in items.items()}
worn = {4096: rrf.Item(1, 31975), 1024: rrf.Item(2, 31368), 4: rrf.Item(3, 480146, cards=(300834,))}
check(xpmod.gear_bonus(worn, True, table, names)[0] == 5 + 5 + 15 and xpmod.gear_bonus(worn, False, table, names)[0] == 15,
      "XP dos itens: +5% da Batata, +5% do conjunto com o chapéu (sem o Espetinhos), +15% da carta; sem evento só a carta")
check(xpmod.gear_bonus(worn, True, table, names, event_off=frozenset({31975}))[0] == 15
      and xpmod.event_off({"xp_event_off": [31975, "x"]}, fam={}) == frozenset({31975, 300834, 300835}),
      "XP dos itens: evento desmarcado só na Batata -> fica só a carta (e as cartas de tubarão, evento acabado)")

# 2.0: as condições do texto do item (o teste triplo do usuário: o Gorro Felino Mágico +14 do Cardeal dava +12% que o
# programa não via) e os itens do mesmo evento (a Carta Família Tubarão contava com a Baby Shark já desligada)
_it2 = {
    400759: {"identifiedDisplayName": "Gorro Felino Mágico", "identifiedDescriptionName": {
        1: "A cada 2 refinos:", 2: "ATQM +15.", 3: "A cada 3 refinos:", 4: "EXP recebida de monstros +3%.",
        5: "--------------------------", 6: "Refino +7 ou mais:", 7: "Conjuração variável -15%."}},
    312406: {"identifiedDisplayName": "Medalha de Experiência", "identifiedDescriptionName": {
        1: "Nv. base 174 ou menos:", 2: "EXP adquirida de monstros +10%.", 3: "Nv. base 175 ou mais:",
        4: "EXP adquirida de monstros +4%.", 5: "--------------------------", 6: "Grau D ou mais:",
        7: "EXP adquirida de monstros +1% adicional.", 8: "Grau C ou mais:", 9: "EXP adquirida de monstros +2% adicional."}},
    24209: {"identifiedDisplayName": "Escudo Sombrio do Perito", "identifiedDescriptionName": {
        1: "A cada 4 refinos:", 2: "EXP adquirida por monstros +1%.", 3: "--------------------------", 4: "Conjunto",
        5: "[Greva Sombria do Perito]", 6: "EXP adquirida por monstros +1% adicional.",
        7: "Soma dos refinos do conjunto 15 ou mais:", 8: "EXP adquirida por monstros +1% adicional."}},
    24210: {"identifiedDisplayName": "Greva Sombria do Perito"},
    28374: {"identifiedDisplayName": "Anel Cauda de Gato", "identifiedDescriptionName": {
        1: "EXP adqurida ao derrotar monstros +5%.", 2: "-------------------------", 3: "Nv. base 51 ou mais:",
        4: "Anula os bônus deste anel."}},
    19999: {"identifiedDisplayName": "Chapéu Esquisito", "identifiedDescriptionName": {
        1: "Quando equipado por Arcebispos:", 2: "EXP ao derrotar monstros +20%."}},
    300834: {"identifiedDisplayName": "Carta Baby Shark", "identifiedDescriptionName": {
        1: "[Durante o Evento]", 2: "EXP adquirida ao derrotar monstros +15%.",
        3: "Dano contra todas as raças de monstro +10%.", 4: "---"}},
    300835: {"identifiedDisplayName": "Carta Família Tubarão", "identifiedDescriptionName": {
        1: "[Durante o Evento]", 2: "EXP adquirida ao derrotar monstros +15%.",
        3: "Dano contra todas as raças de monstros +10%.", 4: "---"}},
    410576: {"identifiedDisplayName": "[Visual] Olho do Necromante", "identifiedDescriptionName": {
        1: "[Durante o Evento]", 2: "Velocidade de ataque +5%.", 3: "EXP adquirida ao derrotar monstros +5%."}},
}
_t2 = xpmod.parse_gear(_it2)
_n2 = {i: xpmod._norm(v["identifiedDisplayName"]) for i, v in _it2.items()}


def _gb2(items, lv=240, off=frozenset()):
    return xpmod.gear_bonus({1 << k: it for k, it in enumerate(items)}, True, _t2, _n2, event_off=off, level=lv)[0]


# --- a bolsa reenviada a cada carga de mapa (com OUTRA numeração) vale para o equipamento (2026-12-14). Até a
# 2.3.0 a peça vestida depois de trocar de mapa era procurada pelo número antigo: saía outra peça, ou nenhuma, e o
# bônus de XP dos itens ficava errado pelo resto da sessão (222% num mapa, 0% noutro)
_SH2, _AC2 = 262144, 8                       # escudo sombrio, acessório
_ev_w2 = ([(100, p) for p in fr.inv_list([(0, 501, 5)], [(3, 31975, False, _SH2, 10), (4, 28374, True, _AC2)])]
          + [(20000, fr.wear(3, _SH2)), (30000, fr.server_move("prt_fild09", 50, 60))]
          + [(40000, p) for p in fr.inv_list([(2, 501, 5)], [(0, 28374, True, _AC2), (1, 31975, True, _SH2, 10),
                                                             (3, 19999, False, 256)])]
          + [(50000, fr.takeoff(1, _SH2)), (60000, fr.wear(3, 256)), (70000, fr.server_move("prt_fild10", 50, 60))]
          + [(80000, p) for p in fr.inv_list([(0, 501, 5)], [(1, 28374, True, _AC2), (2, 19999, True, 256),
                                                             (3, 31975, False, _SH2, 10)])])
_cw2 = combat_of(fr.build(ME, _ev_w2, player="Aria")[0])
check({b: i.item_id for b, i in _cw2.worn_at(0).items()} == {_AC2: 28374}
      and {b: i.item_id for b, i in _cw2.worn_at(25000).items()} == {_AC2: 28374, _SH2: 31975}
      and _cw2.worn_at(25000)[_SH2].refine == 10
      and {b: i.item_id for b, i in _cw2.worn_at(65000).items()} == {_AC2: 28374, 256: 19999}
      and [t for t, _s in _cw2.equip_log] == [0, 20000, 50000, 60000] and _cw2.items_known,
      "equipamento: a lista da bolsa de cada carga de mapa troca a numeração; a peça vestida depois é a do número "
      "novo, a lista igual não vira troca, e na sessão começada com o jogo aberto a primeira lista vale desde o "
      "começo -> %s" % [(t, sorted(i.item_id for i in s.values())) for t, s in _cw2.equip_log])
check([(t, sorted(lb)) for t, lb in an.equip_moments(_cw2)] ==
      [(0, []), (20000, ["Sombrio escudo"]), (50000, ["Sombrio escudo"]), (60000, ["Topo"])],
      "equipamento: os momentos de troca seguem só as trocas de verdade -> %s" % an.equip_moments(_cw2))
# ...e o que saiu da bolsa depois da troca de mapa é o item do número novo
_cw3 = combat_of(fr.build(ME, [(100, p) for p in fr.inv_list([(0, 501, 5), (1, 502, 9)])]
                          + [(300, p) for p in fr.inv_list([(0, 502, 9), (1, 501, 5)])]
                          + [(400, struct.pack("<HHHH", rrf.P_ITEM_DEL, 0, 3, 2))], player="Aria")[0])
check(_cw3.bag_out == [(400, 501, 2)],
      "bolsa: o item que sai depois de a lista vir com outra numeração é o do número novo -> %s" % _cw3.bag_out)
# as condições de nível das peças valem pelo nível de cada momento: o Anel Cauda de Gato (5% até o nível 50) vestido
# no 49 para de contar na subida para o 51, sem troca de equipamento nenhuma
_gt2 = (xpmod.GEAR.table, xpmod.GEAR.names)
xpmod.GEAR.table, xpmod.GEAR.names = _t2, _n2
try:
    _cg2 = combat_of(fr.build(ME, [(100, p) for p in fr.inv_list([], [(0, 28374, True, _AC2)])]
                              + [(9000, fr.hp(100, rrf.SP_HP))], player="Aria")[0])
    _cg2.session.base_level = 49
    _cg2.level_ups = [(1000, 50), (2000, 51), (2000, 52)]
    _gw_a = xpmod.gear_windows(_cg2, True)           # sem trocar de mapa nem de peça: segue valendo
    _cg2.server_moves = [500, 4000]                  # a troca de mapa no 49 mantém; a do 52 acaba com o bônus
    _gw_b = xpmod.gear_windows(_cg2, True)
    _gl_b = (xpmod.gear_levels(_cg2, 3000), xpmod.gear_levels(_cg2, 4000))
    _ring2 = _cg2.equip_log[0][1][_AC2]
    _cg2.server_moves = []                           # tirou e vestiu de novo no 52: o jogo confere ao vestir
    _cg2.equip_log = [_cg2.equip_log[0], (2400, {}), (2500, {_AC2: rrf.Item(0, 28374)}), (2600, {_AC2: _ring2})]
    _gw_c = xpmod.gear_windows(_cg2, True)
finally:
    xpmod.GEAR.table, xpmod.GEAR.names = _gt2
check(_gw_a == [(0, 9000, 5)] and _gw_b == [(0, 4000, 5)] and _gl_b == ({28374: 49}, {28374: 52})
      and _gw_c == [(0, 2400, 5)],
      "XP: a condição de nível de uma peça (Anel Cauda de Gato, 5%% até o 50) vale pelo nível de quando o jogo a "
      "confere: ao vestir e a cada troca de servidor de mapa, não na subida de nível -> %s %s %s %s"
      % (_gw_a, _gw_b, _gl_b, _gw_c))

_fam2 = xpmod.families(_t2)
_cfg2 = {"xp_event_off": []}
_on2 = xpmod.event_toggle(_cfg2, 300835, fam=_fam2)          # religa a Família Tubarão (evento acabado): as duas
_off_after_on = xpmod.event_off(_cfg2, fam=_fam2)
check(_gb2([rrf.Item(1, 400759, refine=14)]) == 12 and _gb2([rrf.Item(1, 400759, refine=2)]) == 0
      and _gb2([rrf.Item(1, 312406, grade=2)], lv=240) == 4 + 1 + 2 and _gb2([rrf.Item(1, 312406)], lv=100) == 10
      and _gb2([rrf.Item(1, 24209, refine=8), rrf.Item(2, 24210, refine=7)]) == 2 + 1 + 1
      and _gb2([rrf.Item(1, 24209, refine=8)]) == 2
      and _gb2([rrf.Item(1, 28374)], lv=30) == 5 and _gb2([rrf.Item(1, 28374)], lv=60) == 0
      and _gb2([rrf.Item(1, 19999)]) == 0,
      "XP dos itens com condição: gorro +14 = 4×3%%, +2 = 0; medalha por nível e grau; conjunto citado entre colchetes e "
      "soma dos refinos; anel que se anula do nível 51; cabeçalho desconhecido não conta -> %s %s" % (
          _gb2([rrf.Item(1, 400759, refine=14)]), _gb2([rrf.Item(1, 24209, refine=8), rrf.Item(2, 24210, refine=7)])))
check(_fam2.get(300834) == frozenset({300834, 300835}) and 410576 not in _fam2.get(300834, ())
      and xpmod.event_off({}, fam=_fam2) == frozenset({300834, 300835})
      and xpmod.event_off({"xp_event_off": [410576]}, fam=_fam2) == frozenset({300834, 300835, 410576})
      and _on2 and not ({300834, 300835} & _off_after_on)
      and not xpmod.event_toggle(_cfg2, 300834, fam=_fam2) and {300834, 300835} <= xpmod.event_off(_cfg2, fam=_fam2)
      and _gb2([rrf.Item(1, 300835)], off=xpmod.event_off({}, fam=_fam2)) == 0,
      "itens do mesmo evento: Baby Shark e Família Tubarão juntas (o Olho do Necromante à parte); as duas desligadas "
      "por padrão (evento acabado), religar uma religa as duas e desligar desliga")

# --- categorias dos itens (cores dos drops) --------------------------------------
import itemkind  # noqa: E402
kinds = itemkind.parse_kinds({
    4001: {"identifiedDescriptionName": {1: "SOR +2.", 2: "^777777Tipo:^000000 Carta"}},
    1201: {"identifiedDescriptionName": {1: "Uma faca.", 2: "Tipo: Adaga"}},
    5912: {"identifiedDescriptionName": {1: "Tipo: Visual"}},
    984: {"identifiedDescriptionName": {1: "Oridecon refinado.", 2: "Refinarias:"}},
    9001: {"identifiedDescriptionName": {1: "Tipo: Ovo de Mascote"}}})
check(kinds == {4001: "card", 1201: "equip", 984: "refine"},
      "drops: carta, arma e refino pela descrição do jogo (visual e ovo não contam) -> %s" % kinds)
saved_kinds, xpmod.GEAR.kinds = xpmod.GEAR.kinds, kinds
check(itemkind.kind(4147) == "mvpcard" and itemkind.kind(4001) == "card" and itemkind.kind(507) == "alch"
      and itemkind.kind(1000813) == "episode" and itemkind.kind(1001037) == "episode" and itemkind.kind(25723) == "episode"
      and itemkind.kind(940) is None and itemkind.kind(7134) == "alch" and itemkind.kind(1000275) == "alch"
      and itemkind.kind(984) == "refine" and itemkind.kind(1) is None and itemkind.kind(9, "Carta Nova") == "card",
      "drops: carta de MVP, carta, alquimia (só as 4 skills), episódios 17+, refino e sem categoria")
xpmod.GEAR.kinds = saved_kinds
rows = [dict(item=i, n=n) for i, n in ((1, 50), (2, 10), (3, 99), (4, 5))]
got = [r["item"] for r in itemkind.favorites_first(rows, [4, 2], lambda r: -r["n"])]
check(got == [4, 2, 3, 1], "drops: favoritos na ordem em que foram marcados, o resto pela quantidade -> %s" % got)
cols = itemkind.colors({"drop_colors": {"card": "#123456", "equip": "", "alch": "azul"}})
check(cols["card"] == "#123456" and cols["equip"] is None and cols["alch"] == itemkind.DEFAULT_COLORS["alch"],
      "drops: cor escolhida, sem cor e cor inválida volta à padrão -> %s" % cols)

# --- aviso de item: busca na lista do jogo, som e os itens marcados que caíram -------------
import itemping  # noqa: E402

cat = [(i, n, itemping.norm(n)) for i, n in ((501, "Poção Vermelha"), (502, "Poção Laranja"), (4001, "Carta Poring"),
                                             (545, "Poção Vermelha Compacta"), (12184, "Kit de Poção Vermelha"))]
check(itemping.search("pocao verm", rows=cat) == [(501, "Poção Vermelha"), (545, "Poção Vermelha Compacta"),
                                                 (12184, "Kit de Poção Vermelha")]
      and itemping.search("4001", rows=cat) == [(4001, "Carta Poring")]
      and itemping.search("PORING carta", rows=cat) == [(4001, "Carta Poring")]
      and itemping.search("  ", rows=cat) == [] and itemping.search("xyz", rows=cat) == [],
      "aviso de item: busca sem acento e sem maiúsculas, por palavras ou pelo número; os que começam com o texto "
      "vêm primeiro -> %s" % itemping.search("pocao verm", rows=cat))
w1, w2 = itemping.wav(40, "grave"), itemping.wav(40, "bem agudo")
check(w1[:4] == b"RIFF" and len(w1) == len(w2) and w1 != w2 and itemping.wav(40, "tom que não existe")
      == itemping.wav(40, itemping.DEFAULT_TONE) and len(w1) < 20000,
      "aviso de item: um toque curto (%d bytes), diferente em cada tom" % len(w1))


def live_combat(events):
    """Combat alimentado aos poucos, como numa gravação em curso: devolve (c, até(t))."""
    data = fr.build(ME, sorted(events, key=lambda e: e[0]))[0]
    h = rrf.Header(data)
    c = meter.Combat(rrf.Session(h, data))
    for e in rrf.initial_entities(h, data):
        c.add_entity(e)
    recs = list(rrf.StreamReader(h.keys, rrf.WANTED).feed(data[h.stream_offset:]))
    at = [0]

    def upto(t):
        batch = []
        while at[0] < len(recs) and recs[at[0]][0] <= t:
            batch.append(recs[at[0]])
            at[0] += 1
        c.feed(batch, t)
    return c, upto


gone = lambda map_id: struct.pack("<HI", rrf.P_ITEM_GONE, map_id)                       # noqa: E731
ev = [(0, fr.spawn(50101, "mob", 1002, "Poring")), (0, fr.spawn(OTHER, "pc", 4252, "Outro")),
      (500, fr.skill_damage(ME, 50101, 100)), (900, fr.vanish(50101, 1)),
      (1200, item_fall(900001, 607, 100, 100)), (1200, item_fall(900002, 909, 100, 101, 3)),
      (1200, item_fall(900003, 4001, 102, 100)), (1250, struct.pack("<HI", rrf.P_MVP_ITEM, 607)),
      (3000, pick_action(ME, 900001)), (3010, gone(900001)), (3050, pickup_ack(607)),
      (4000, pick_action(OTHER, 900003)), (4010, gone(900003)),
      (5000, gone(900002)),                                   # saiu da vista sem ninguém pegar
      (70000, fr.skill_damage(ME, OTHER, 1))]
c, upto = live_combat(ev)
tr = itemping.Tracker()
upto(600)
first = tr.poll(c, {607, 909, 4001})
upto(1300)
fell = tr.poll(c, {607, 909, 4001})
upto(3100)
got = tr.poll(c, {607, 909, 4001})
upto(4100)
taken = tr.poll(c, {607, 909, 4001})
upto(5200)
soon = tr.poll(c, {607, 909, 4001})
upto(6600)
left = tr.poll(c, {607, 909, 4001})
upto(70000)
late = tr.poll(c, {607, 909, 4001})
info = fell[0][1] if fell else {}
check(first == [] and [(k, d["item"]) for k, d in fell] == [("drop", 607), ("drop", 909), ("drop", 4001), ("mvp", 607)]
      and (info.get("map"), info.get("x"), info.get("y"), info.get("mob")) == ("prt_fild08", 100, 100, "Poring")
      and itemping.navi(info) == "/navi prt_fild08 100/100" and itemping.navi(fell[3][1]) is None
      and [(k, d["item"]) for k, d in got] == [("got", 607)] and [(k, d["item"]) for k, d in taken] == [("taken", 4001)]
      and soon == [] and [(k, d["item"], d["count"]) for k, d in left] == [("left", 909, 3)]
      and [(k, d["item"]) for k, d in late] == [("expired", 909)] and tr.watch == [],
      "aviso de item: caiu (com o lugar e o /navi), prêmio de MVP, pego por você, pego por outro, ficou para trás "
      "1,5 s depois de sair da vista e sumiu do chão depois de 1 min -> %s" % [
          [(k, d["item"]) for k, d in x] for x in (fell, got, taken, soon, left, late)])
# telou para outro mapa sem pegar: avisa na hora; item não marcado e replay já encerrado não avisam nada
c, upto = live_combat([(1200, item_fall(900001, 607, 100, 100)), (1200, item_fall(900002, 909, 100, 101)),
                       (2000, fr.map_move("prontera", 150, 150)), (2500, fr.stop(ME, 150, 150))])
tr = itemping.Tracker()
upto(1300)
a = tr.poll(c, {607})
upto(2600)
b = tr.poll(c, {607})
tr2 = itemping.Tracker()
check([(k, d["item"]) for k, d in a] == [("drop", 607)] and [(k, d["item"], d["map"]) for k, d in b]
      == [("left", 607, "prt_fild08")] and tr2.poll(c, {607}, live=False) == [] and tr2.poll(c, set()) == []
      and tr2.n_drops == 2,
      "aviso de item: trocar de mapa sem pegar avisa que ficou para trás (com o mapa de onde caiu); só itens "
      "marcados e só ao vivo -> %s %s" % (a, b))
# 2.4.0: o item do monstro em que outro jogador bateu mais é do outro: cai (avisa), mas não "fica para trás"
c, upto = live_combat([
    (0, fr.spawn(50101, "mob", 1002, "Poring")), (0, fr.spawn(50102, "mob", 1002, "Poring")),
    (0, fr.spawn(50103, "mob", 1002, "Poring")), (0, fr.spawn(50104, "mob", 1002, "Poring")),
    (0, fr.spawn(OTHER, "pc", 4252, "Outro")),
    (500, fr.skill_damage(OTHER, 50101, 500)), (900, fr.vanish(50101, 1)),               # só o outro bateu
    (1000, item_fall(900001, 607, 100, 100)),
    (3000, fr.skill_damage(OTHER, 50102, 500)), (3100, fr.skill_damage(ME, 50102, 100)),  # o outro bateu mais
    (3400, fr.vanish(50102, 1)), (3500, item_fall(900002, 909, 100, 101)),
    (6000, fr.skill_damage(OTHER, 50103, 100)), (6100, fr.skill_damage(ME, 50103, 500)),  # quem grava bateu mais
    (6400, fr.vanish(50103, 1)), (6500, item_fall(900003, 4001, 102, 100)),
    (7000, fr.vanish(50104, 1)), (7100, item_fall(900004, 608, 103, 100)),               # ninguém bateu à vista
    (8000, fr.map_move("prontera", 150, 150)), (8500, fr.stop(ME, 150, 150))])
tr = itemping.Tracker()
upto(600)
tr.poll(c, {607, 909, 4001, 608})          # (o programa já estava aberto: tudo que cair daqui em diante avisa)
upto(7500)
a = tr.poll(c, {607, 909, 4001, 608})
upto(8600)
b = tr.poll(c, {607, 909, 4001, 608})
check([(k, d["item"]) for k, d in a] == [("drop", 607), ("drop", 909), ("drop", 4001), ("drop", 608)]
      and [(k, d["item"]) for k, d in b] == [("left", 4001), ("left", 608)]
      and [itemping.mine(c, d) for d in c.drops] == [False, False, True, None]
      and [d["kill"] for d in c.drops] == [0, 1, 2, 3] and len(tr.watch) == 4,
      "aviso de item: o item do monstro em que outro jogador bateu mais (ou só ele bateu) cai e avisa, mas não vira "
      "\"ficou para trás\"; o de quem grava e o de dono desconhecido viram -> %s %s"
      % ([(k, d["item"]) for k, d in b], [itemping.mine(c, d) for d in c.drops]))
# abrir o programa com a gravação em curso: o que caiu há mais de 5 s não avisa
c, upto = live_combat([(1200, item_fall(900001, 607, 100, 100)), (19000, item_fall(900002, 607, 110, 100)),
                       (20000, fr.skill_damage(ME, OTHER, 1))])
upto(20000)
tr = itemping.Tracker()
old = tr.poll(c, {607})
check([(k, d["x"]) for k, d in old] == [("drop", 110)],
      "aviso de item: ao pegar uma gravação em curso, só avisa do que caiu nos últimos segundos -> %s" % old)

# --- sessões longas: a XP guardada entre desenhos dá o mesmo que a conta feita do zero -------------
import xp as xpl  # noqa: E402

kills_ev = []
for i in range(60):
    aid = 53000 + i % 7                                       # o jogo reaproveita o id do monstro que renasce
    t = 1000 + i * 2000
    kills_ev += [(t, fr.spawn(aid, "mob", 1002 if i % 3 else 1113, "Poring")), (t + 300, fr.skill_damage(ME, aid, 500 + i)),
                 (t + 400, fr.skill_damage(OTHER, aid, 100)), (t + 600, fr.vanish(aid, 1))]
kills_ev += [(30000, fr.status(ME, 984, True, 600000, 600000)), (50000, fr.status(ME, 250, True, 1800000, 1800000, 100)),
             (90000, fr.status(ME, 250, False))]
c, upto = live_combat([(0, fr.spawn(OTHER, "pc", 4252, "Outro"))] + kills_ev)
same = True
for t in range(5000, 125001, 5000):
    upto(t)
    for cfg in ({}, {"xp_mode": "lista", "xp_bonuses": {"server": {"on": True, "pct": 100}}}):
        rows, unknown = xpl.kills(c)
        ref_rows, ref_unknown = xpl._all_kills(c)
        strip = lambda rs: [{k: v for k, v in r.items() if k != "total"} for r in rs]      # noqa: E731
        est = xpl.estimate(c, cfg, None)
        wins, sets, marks = xpl.windows(c, cfg), xpl.settings(cfg, c), xpl.marks_of(c)
        slow = sum(r["xp"] * xpl.factor_at(r["t"], wins, sets, r["mob"], marks) for r in ref_rows if r["xp"] is not None)
        part = xpl.kills(c, (t - 20000, t - 3000))[0]
        same = same and strip(rows) == strip(ref_rows) and unknown == ref_unknown and abs(est["kill_xp"] - slow) < 1e-6 \
            and [r["t"] for r in part] == [r["t"] for r in ref_rows if t - 20000 <= r["t"] <= t - 3000]
check(same and len(xpl.kills(c)[0]) == 60 and xpl.estimate(c, {}, None)["kill_xp"] > 0,
      "sessão longa: os abates somados aos poucos, as janelas guardadas e o fator por trecho dão a mesma XP que a "
      "conta inteira, a cada leitura (%d abates)" % len(xpl.kills(c)[0]))
c.reset()
upto(130000)
check(xpl.kills(c) == ([], 0), "sessão longa: zerar esvazia os abates guardados")

# --- duas gravações ao mesmo tempo (dois clientes): o medidor não pula de uma para a outra ---------
tmp = tempfile.mkdtemp()
try:
    w = meter.Watcher(tmp, auto=False)
    a_path, b_path = os.path.join(tmp, "a.rrf"), os.path.join(tmp, "b.rrf")
    now = time.time()
    with open(a_path, "wb") as fh:
        fh.write(b"x")
    first = w.scan(now)
    w.file = meter.ReplayFile(a_path)
    with open(b_path, "wb") as fh:                            # outra gravação começa: passa a seguir a nova
        fh.write(b"x")
    second = w.scan(now + 0.2)
    w.file = meter.ReplayFile(b_path)
    picks = []
    for i in range(6):                                        # as duas continuam sendo escritas, uma de cada vez
        path = a_path if i % 2 == 0 else b_path
        with open(path, "ab") as fh:
            fh.write(b"y")
        os.utime(path, (now + 1 + i, now + 1 + i))
        picks.append(os.path.basename(w.scan(now + 1 + i)))
    os.utime(b_path, (now - 60, now - 60))                    # a nova parou: volta para a que continua
    os.utime(a_path, (now + 8, now + 8))
    back = w.scan(now + 8.5)
    check(first == a_path and second == b_path and picks == ["b.rrf"] * 6 and back == a_path,
          "duas gravações em curso: segue a que começou por último sem pular entre elas, e volta para a outra "
          "quando ela para -> %s" % picks)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# --- cartão "Gravação nova": com um replay aberto à mão, o jogo começou a gravar outro ------------
tmp = tempfile.mkdtemp()
try:
    old_p, live_p, new_p, new2_p = (os.path.join(tmp, n) for n in ("velho.rrf", "aovivo.rrf", "nova.rrf", "nova2.rrf"))
    now = time.time()
    with open(old_p, "wb") as fh:
        fh.write(b"x")
    os.utime(old_p, (now - 3600, now - 3600))                 # um replay antigo, parado
    with open(live_p, "wb") as fh:                            # uma gravação em curso
        fh.write(b"x")
    w = meter.Watcher(tmp, auto=False)
    w.scan(now)
    w.open(old_p)                                             # a pessoa abre o antigo à mão
    first = w.offer(now + 0.2)                                # a que já gravava não é novidade: ela saiu de lá
    with open(new_p, "wb") as fh:                             # o jogo começa outra gravação
        fh.write(b"x")
    w.poll(now + 0.5)
    offered = w.offered
    w.skip(new_p)                                             # "Ficar neste"
    after_skip = w.offer(now + 0.7)
    with open(new2_p, "wb") as fh:                            # e mais outra: pergunta de novo
        fh.write(b"x")
    again = w.offer(now + 1.0)
    w.follow(again)                                           # "Seguir a nova"
    followed = (w.pinned, w.file.path if w.file else None)
    w.poll(now + 1.2)
    still = w.file.path if w.file else None
    check(first is None and offered == new_p and after_skip is None and again == new2_p
          and followed == (False, new2_p) and still == new2_p and w.offered is None and not w.pin_skip,
          "Gravação nova: com um replay aberto à mão, a gravação que começou depois é oferecida (a que já gravava "
          "não), 'Ficar neste' não pergunta de novo por ela, a próxima pergunta, e 'Seguir a nova' segue esta -> "
          "%s" % [first, offered, after_skip, again, followed, still])
    import cards as cardmod0  # noqa: E402
    check(cardmod0.enabled({}, "follow") and not cardmod0.enabled({"cards_off": ["follow"]}, "follow"),
          "Gravação nova: ligado por padrão e desligável na aba Cartões")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# --- 1.7: atributos, conjuração, recarga, pós-conjuração e itens de quem grava -------------------
import stats as stmod  # noqa: E402
import cards as cardmod  # noqa: E402
SUP = 2401
ev = [(0, fr.spawn(61000, "mob", BETEL, "Betelgeuse", boss=2)), (0, fr.spawn(SUP, "pc", 4256, "Cura"))]
ev += [(100, fr.party_hp(SUP, 50000, 50000))]
# 1 M por golpe até os 11 s; com a Garra Sombria no chefe (dos 11 s em diante), 2 M
ev += [(1000 + i * 500, fr.skill_damage(ME, 61000, 1000000 if 1000 + i * 500 < 11000 else 2000000, skill=5470, hits=1))
       for i in range(40)]
ev += [(500, fr.hp(120, 53)), (10000, fr.hp(100, 53)),                       # ASPD 188 -> 190
       (2000, struct.pack("<HHI", rrf.P_COOLDOWN, 5470, 300)),
       (2500, fr.cast(ME, 61000, 5470, 200)),
       (3000, fr.status(ME, meter.POSTDELAY_EFST, True, 500, 425)),
       (4000, struct.pack("<HHIIHB", rrf.P_ITEM_USE, 3, 501, ME, 9, 1)),
       (4100, struct.pack("<HHIIHB", rrf.P_ITEM_USE, 3, 501, SUP, 9, 1)),
       (5000, struct.pack("<HHiIBB", rrf.P_SKILL_FAIL, 5470, 0, 0, 0, rrf.FAIL_DELAY)),
       (6000, fr.skill_use(SUP, ME, 34)), (6500, fr.skill_use(SUP, ME, 34)),
       (11000, fr.status(61000, 730, True, 0, 20000, 150)),
       (15000, fr.skill_damage(61000, SUP, 30000, skill=83, hits=1))]
ev.sort(key=lambda e: e[0])
c17 = combat_of(fr.build(ME, ev)[0])
vals = stmod.values(c17)
row = next(r for r in stmod.casts(c17) if r["skill"] == 5470)
post = stmod.post_delay(c17)
check(vals["aspd"][1:] == (188.0, 190.0) and 188.0 < vals["aspd"][0] < 190.0 and stmod.stat_text("aspd", 188.04) == "188,0",
      "atributos: a ASPD de quem grava como o jogo mostra, com média, menor e maior -> %s" % (vals.get("aspd"),))
check(row["cooldown"] == 300 and row["cast"] == 200 and (post["base"], post["real"], post["n"]) == (500, 425, 1)
      and abs(post["cut"] - 0.15) < 1e-9,
      "conjuração de cada uso, recarga da skill e pós-conjuração (base e com as reduções) -> %s %s" % (row, post))
check([(r["item"], r["n"]) for r in stmod.items_used(c17)] == [(501, 1)] and stmod.blocked(c17) == 1
      and [(r["item"], r["n"]) for r in stmod.items_used(c17, None, SUP)] == [(501, 1)],
      "itens usados (de cada jogador à vista) e tentativas com a skill em recarga")
# jogadores: quem é do grupo e não deu dano também aparece, com o que usou e o que recebeu
prow = {r["aid"]: r for r in an.players(c17, None, 20000)}
check(SUP in prow and prow[SUP]["total"] == 0 and prow[SUP]["uses"] == 2 and prow[SUP]["items"] == 1
      and prow[SUP]["taken"] == 30000 and prow[ME]["party"] and "Cura" not in an.share_text(c17, None, 20000, "x")
      and [(r["skill"], r["uses"], r["targets"]) for r in an.support_uses(c17, None, SUP)] == [(34, 2, 1)],
      "jogadores: o suporte do grupo sem dano entra na lista (fora do ranking copiado) -> %s" % prow.get(SUP))
rep = an.monster_report(c17, None, 61000)
check(rep["total"] == 30000 and rep["hits"] == 1 and rep["victims"] == 1 and rep["best"]["victim"] == "Cura"
      and rep["top"]["name"] == "Cura" and rep["kills"] == [] and rep["skill_max"] == {83: 30000},
      "monstro: dano causado, maior golpe e quem mais apanhou -> %s" % rep)
# cartões: o contador da Garra Sombria no chefe com o tempo que falta, e as chaves dos cartões do programa
cfg17 = {}
check(cardmod.track(cfg17, "status", 730) and cardmod.is_tracked(cfg17, "status", 730)
      and cardmod.tracked(cfg17) == [dict(kind="status", id=730, where="target", show="counter", sound=None,
                                          before=cardmod.DEFAULT_BEFORE, snd="sino", tone=cardmod.DEFAULT_TONE,
                                          secs=0)]
      and any(r["id"] == 730 and r["group"] == "Debuff no alvo" for r in cardmod.search("garra")),
      "cartões: a busca acha a Garra Sombria e ela entra na lista olhando o alvo -> %s" % cfg17)
live = cardmod.live(c17, cardmod.tracked(cfg17))
check(len(live) == 1 and live[0]["target"] == "Betelgeuse" and live[0]["left"] == 20000 - (c17.now - 11000)
      and cardmod.time_text(dict(left=4200)) == "4,2 s" and cardmod.time_text(dict(left=75000)) == "1:15"
      and cardmod.time_text(dict(left=None, since=42000)) == "há 42 s",
      "cartões: contador com o tempo que falta (o jogo manda a duração do debuff no chefe) -> %s" % live)
cardmod.track(cfg17, "status", 1142)
check(cardmod.track(cfg17, "status", 730, show="card") and [t["id"] for t in cardmod.tracked(cfg17)] == [730, 1142]
      and cardmod.tracked(cfg17)[0]["show"] == "card" and not cardmod.track(cfg17, "status", 730, show="card")
      and live[0]["mob"] == BETEL,
      "cartões: o efeito pode aparecer como cartão (a escolha fica guardada, sem mudar a ordem da lista) e a linha "
      "leva o monstro em que ele está, para o desenho -> %s" % cfg17)
watch = cardmod.Watch()
watch.update(live, 100.0)
shown, ended = watch.update([], 101.0)
check(len(ended) == 1 and shown[0]["ended"] == 0.0 and cardmod.time_text(shown[0]) == "acabou"
      and watch.update([], 105.0) == ([], []), "cartões: quando o efeito acaba o contador pisca e some")
# som de cada efeito e temporizador escolhido
cfg18 = {}
cardmod.track(cfg18, "status", 730, sound="before", before=5, tone="grave", secs=30, snd="sonar")
cardmod.track(cfg18, "status", 1142, sound="start")
cardmod.track(cfg18, "status", 730, show="card")                       # mudar outra coisa não perde o som
t18 = cardmod.tracked(cfg18)
live18 = cardmod.live(c17, t18)
garra = next(r for r in live18 if r["key"] == "status:730")
check(t18[0]["sound"] == "before" and t18[0]["before"] == 5 and t18[0]["tone"] == "grave" and t18[0]["secs"] == 30
      and t18[0]["show"] == "card" and garra["total"] == 30000 and garra["left"] == 30000 - (c17.now - 11000)
      and cardmod.sound_text(cfg18, t18[0]) == "5 s antes de acabar" and cardmod.timer_text(t18[0]) == "30 s"
      and cardmod.timer_text(dict(secs=90)) == "1:30" and cardmod.timer_text(dict(secs=0)) == "do jogo"
      and cardmod.sound_of({"tracker_sound": True}, dict(sound=None)) == "end"
      and cardmod.sound_of({}, dict(sound=None)) == "off",
      "cartões: cada efeito guarda o som e o temporizador; o temporizador vale no lugar da duração do jogo -> %s"
      % t18)
w18, prev18 = cardmod.Watch(), {}
row = lambda left: [dict(key="status:730", left=left)]                 # noqa: E731
w18.update(row(9000), 0.0)
first = cardmod.sounds(cfg18, t18, w18, [], prev18)                     # já estava ativo ao abrir: nada
w18.update(row(6000), 1.0)
above = cardmod.sounds(cfg18, t18, w18, [], prev18)
w18.update(row(4000), 2.0)
cross = cardmod.sounds(cfg18, t18, w18, [], prev18)
w18.update(row(3000), 3.0)
again = cardmod.sounds(cfg18, t18, w18, [], prev18)
_shown, gone = w18.update([dict(key="status:1142", left=None)], 4.0)
start = cardmod.sounds(cfg18, t18, w18, gone, prev18)
import sounds as sndmod  # noqa: E402
waves = [sndmod.wav(k, "agudo", 40) for k in sndmod.KEYS]
check(first == [] and above == [] and cross == [("sonar", "grave")] and again == []
      and start == [("sino", cardmod.DEFAULT_TONE)] and len(sndmod.KEYS) >= 16
      and all(w[:4] == b"RIFF" and len(w) > 2000 for w in waves) and sndmod.wav("nada")[:4] == b"RIFF",
      "cartões: o som toca uma vez ao cruzar \"5 s antes de acabar\", e ao começar no efeito que pediu -> %s"
      % [first, above, cross, again, start])
cfg17 = {"alert_boss": True}
cardmod.set_enabled(cfg17, "maxpain", False)
one = cardmod.enabled(cfg17, "maxpain"), cardmod.enabled(cfg17, "boss_size")
for k in cardmod.BOSS_KEYS:
    cardmod.set_enabled(cfg17, k, False)
off = cfg17["alert_boss"]
cardmod.set_enabled(cfg17, "defense", True)
check(one == (False, True) and off is False and cfg17["alert_boss"] is True and cardmod.enabled(cfg17, "defense")
      and not cardmod.enabled(cfg17, "relief") and cardmod.boss_card_key(dict(mech="maxpain_off")) == "maxpain"
      and cardmod.boss_card_key(dict(size="L")) == "boss_size",
      "cartões: cada aviso do chefe tem a sua chave; todos desligados = avisos do chefe desligados -> %s" % cfg17)
# testes lado a lado: seções, o lado melhor e o que os testes antigos não guardaram
ta = dict(dps=200.0, damage=2000, hits=10, combat_ms=10000, active_ms=5000, crits=5, misses=0,
          stats={"aspd": [190.0, 188.0, 190.0]}, casts=[dict(name="Alvorada", n=5, cast=200, cooldown=300)],
          skills=[dict(name="Alvorada", total=2000, hits=10, share=1.0)], equip=[dict(slot="Arma", item="+12 A")])
tb = dict(dps=100.0, damage=1000, hits=10, combat_ms=10000, skills=[dict(name="Alvorada", total=1000, hits=10, share=1.0)],
          equip=[dict(slot="Arma", item="+11 B")])
side = testes.sides(ta, tb)
named = {r["name"]: r for r in side if r.get("kind") != "head"}
check([r["name"] for r in side if r.get("kind") == "head"][:3] == ["Dano", "Atributos (média na luta)", "Conjuração e recarga"]
      and named["DPS (em combate)"]["better"] == "high" and named["ASPD"]["a_txt"] == "190,0" and named["ASPD"]["b_txt"] is None
      and named["Alvorada · recarga"]["a_txt"] == "300 ms" and named["Erros"]["better"] == "low"
      and testes.equip_diff(ta, tb) == {"Arma"} and testes.sides(ta, None)[1]["b"] is None,
      "testes lado a lado: seções, atributos e recarga, e teste antigo sem esses dados -> %s" % sorted(named))

# --- 1.7: simulador de XP ------------------------------------------------------------------------
ev = []
for i in range(2):
    ev += [(1000 + i * 40000, fr.spawn(53001 + i, "mob", 1124, "Goblin")), (1100 + i * 40000, fr.skill_damage(ME, 53001 + i, 5000)),
           (1200 + i * 40000, fr.vanish(53001 + i, 1))]
ev += [(90000, fr.stop(ME, 1, 1))]
cs = combat_of(fr.build(ME, ev, xp=(7100, 1000, 10 ** 9))[0])
base = sum(r["xp"] for r in xpmod.kills(cs)[0])
none17 = {k: ("off",) for k in xpmod.SIM_KEYS}                    # tudo desligado: só a XP crua dos monstros
sim = lambda **kw: xpmod.simulate(cs, {}, None, dict(none17, **{k: ("on", v) for k, v in kw.items()}))  # noqa: E731
check(base > 0 and sim()["xp"] == base and sim(server=100)["xp"] == 2 * base
      and abs(sim(vip=20, njord=60, manual=100)["xp"] - base * (1.2 * 1.6 + 1.0)) < 1e-6
      and abs(sim(server=100, miracle=100)["factor"] - 4.0) < 1e-9 and sim(server=100)["per_hour"] == 2 * base * 40,
      "simulador de XP: [(1 + evento e conta) × (1 + itens e Njord) + manual] × Milagre, com os mesmos abates -> %s"
      % sim(vip=20, njord=60, manual=100))
# "como foi": sem trocar nada o simulado é a própria estimativa; trocar só o evento muda só o evento
ev = [(0, fr.status(ME, 78, True, 60000, 60000, 60))]                # Njord nos primeiros 60 s (só o 1º abate)
for i in range(2):
    ev += [(1000 + i * 80000, fr.spawn(54001 + i, "mob", 1124, "Goblin")), (1100 + i * 80000, fr.skill_damage(ME, 54001 + i, 5000)),
           (1200 + i * 80000, fr.vanish(54001 + i, 1))]
ev += [(60000, fr.status(ME, 78, False)), (120000, fr.stop(ME, 1, 1))]
cs = combat_of(fr.build(ME, ev, xp=(7100, 1000, 10 ** 9))[0])
cfg17 = {"xp_mode": "lista", "xp_bonuses": {"server": {"on": True, "pct": 100}}}
est17 = xpmod.estimate(cs, cfg17)
real17 = xpmod.sim_real(cs, cfg17)
same = xpmod.simulate(cs, cfg17, None, {})
ev200 = xpmod.simulate(cs, cfg17, None, {"server": ("on", 200)})
each = est17["base"] / 2.0
check(abs(same["xp"] - est17["kill_xp"]) < 1e-6 and abs(est17["kill_xp"] - each * (2 * 1.6 + 2)) < 1e-6
      and abs(ev200["xp"] - each * (3 * 1.6 + 3)) < 1e-6 and real17["server"] == dict(counted=True, cover=None, ms=None, pct=100.0)
      and abs(real17["njord"]["cover"] - 0.5) < 0.01 and real17["njord"]["ms"] == 60000 and real17["njord"]["pct"] == 60.0 and real17["miracle"]["cover"] == 0.0
      and abs(xpmod.simulate(cs, cfg17, None, {"njord": ("off",)})["xp"] - each * 4) < 1e-6
      and abs(xpmod.simulate(cs, cfg17, None, {"njord": ("on", 60)})["xp"] - each * 6.4) < 1e-6,
      "simulador de XP: sem trocar nada é a própria estimativa (Njord só no trecho em que valeu); o evento de 100%% "
      "para 200%% rende +50%% -> %s contra %s" % (ev200["xp"], est17["kill_xp"]))

# --- XP: o Lanche do Diabo (entrega que só abre a espera 5967), a Refeição especial e a 1ª etapa do Mímico ------
import quests  # noqa: E402
ev = [(0, fr.status(ME, 250, True, 1800000, 1800000, 100)),
      (1000, fr.pickup(70, 25509, 100)),                       # 100 Cascas Arredondadas Brilhantes no slot 70
      (5000, fr.item_del(70, 100)), (5000, fr.quest_add(5967)),  # entrega o lanche: sai da bolsa e nasce a espera
      (5200, fr.item_del(71, 1)), (6000, fr.quest_add(5967)),    # outra entrega sem saber o item (slot vazio)
      (9000, fr.quest_done(5967)), (9500, fr.stop(ME, 1, 1))]  # o fim da espera não é entrega
cs = combat_of(fr.build(ME, ev, xp=(7110, 0, 10 ** 12))[0])
rs = xpmod.quest_rows(cs, {})
check([(r["quest"], r.get("handin"), r["item"], r["base"], r["mult"]) for r in rs]
      == [(5967, True, 25509, 347798000.0, 2.0), (5967, True, None, 279337600.0, 2.0)]
      and xpmod.quest_in(cs, 4000, 5500) and not xpmod.quest_in(cs, 6500, 9500)
      and xpmod.estimate(cs, {})["quest_xp"] == (347798000 + 279337600) * 2.0,
      "lanche do Diabo: a espera que nasce na entrega conta como entrega, pelo item que saiu da bolsa (sem o item, "
      "o valor mais comum), com o bônus de missão; o fim da espera não -> %s"
      % [(r["quest"], r["item"], r["base"], r["mult"]) for r in rs])
_titles = quests.NAMES.titles
quests.NAMES.titles = {5967: "[Espera] Lanche do Diabo"}
_t1, _t2 = quests.row_title(rs[0]), quests.row_title(rs[1])
quests.NAMES.titles = _titles
check(_t1.startswith("Lanche do Diabo (") and _t2 == "Lanche do Diabo",
      "lanche do Diabo: o nome na lista é o da espera sem a etiqueta, com o item entregue -> %r, %r" % (_t1, _t2))
check(xpmod.quest_base(5966, {}) == 4364667500.0 and xpmod.quest_base(5962, {}) == 76818148.0
      and xpmod.quest_base(5963, {}) == 272355252.0 and xpmod.quest_base(5964, {}) == 1396693600.0
      and xpmod.quest_base(7601, {}) == 2000000.0 and xpmod.quest_base(16662, {}) == 15597420.0
      and xpmod.quest_base(12561, {}) == 16050000.0
      and xpmod.quest_wait(5969) and not xpmod.quest_wait(5970),
      "Torre do Relógio: as refeições pelo que o LATAM paga (o dobro do iRO Wiki; medido no Jantar e na soma do Café "
      "com a especial) e as recompensas exatas da rede; a 1ª etapa do Mímico não dá XP")

# --- Amdarais: vida por dificuldade, pela fala do Oscar ou pela cura do chefe ------------------------------------
AMD = 61500


def _amd_fight(dead, said=None):
    """11 golpes de 200M a cada 2 s no Amdarais (cada golpe volta 65% 1 s depois, antes do próximo)."""
    ev = [(0, fr.spawn(AMD, "mob", 20573, "Phantom of Amdarais", boss=True))]
    ev += [(1000 + 2000 * i, fr.skill_damage(ME, AMD, 200000000)) for i in range(11)]
    if dead:
        ev.append((21100, fr.vanish(AMD, 1)))
    if said is not None:
        ev.append((60000, fr.npc_say(43520, meter.LEVEL_SAY_KEY, said, "Miragem")))
    ev.append((61000, fr.stop(ME, 1, 1)))
    return combat_of(fr.build(ME, ev)[0])


_ca, _cb, _cc = _amd_fight(True), _amd_fight(False), _amd_fight(True, said=4)
_ha = an.boss_hp(_ca, AMD, 2200000000, True, 20000)
_hb = an.boss_hp(_cb, AMD, 2200000000, False, 20000)
_hc = an.boss_hp(_cc, AMD, 2200000000, True, 20000)
_lost = [round(v / 1e6) for _t, v in an.heal_lost(_ca, AMD, an.BOSS_HEAL[20573])]
check(_lost[:3] == [200, 270, 340] and _lost[-1] == 900 and _ha[:2] == (900000000, "Nível 3")
      and _hb[:2] == (600000000, "Nível 1") and "no mínimo" in _hb[2]
      and _hc[:2] == (1050000000, "Nível 4") and "fala do NPC" in _hc[2] and _cc.said_level == [(60000, 4)],
      "Amdarais: vida pela fala do Oscar no fim; sem ela, pela cura (abate: o nível em que morre no último golpe; "
      "vivo: no mínimo, com a cura alta) -> %s %s %s %s" % (_lost, _ha, _hb, _hc))
_ta = tl.build(_ca, AMD)
_hp_pts = [v for _t, v in _ta["hp"]]
check(_ta["hp_max"] == 900000000 and _hp_pts[-1] == 0.0 and any(b > a for a, b in zip(_hp_pts, _hp_pts[1:]))
      and min(_hp_pts[:-1]) > 0.0,
      "Amdarais: a curva de HP da Linha do tempo sobe com a cura e só zera no abate -> %s"
      % [round(v, 3) for v in _hp_pts])

# --- marca de chefe: o servidor manda; sem marca, o mesmo monstro, o rAthena ou vida de chefe -----------------
GUARD, GUARD0, SWORD, ATRIA, HIDE, ORC0, AMD0, ERZ0 = 70001, 70002, 70003, 70004, 70005, 70006, 70007, 70008
_ev = [(0, fr.spawn(GUARD, "mob", 20542, "Guarda da Rekenber", boss=0)),      # comum de 1,47 mi de vida
       (0, fr.spawn(SWORD, "mob", 20536, "Espadachim Anônima", boss=2)),
       (0, fr.spawn(ATRIA, "mob", 2562, "Atria", boss=1)),
       (0, fr.spawn(HIDE, "mob", 20562, "#bb5m1_1", boss=1)),
       (1000, fr.skill_damage(ME, GUARD, 2000000)), (1100, fr.vanish(GUARD, 1)),
       (2000, fr.skill_damage(ME, SWORD, 435241860)), (2100, fr.vanish(SWORD, 1)),
       (3000, fr.stop(ME, 1, 1))]
# já na tela no começo (sem marca): um Guarda (o outro Guarda tem marca 0), o Orc Herói (MVP no rAthena, 362 mil de
# vida), o Amdarais (fora do rAthena, 2 bi) e a Erzsebet da Torre do Relógio (fora do rAthena, 37,7 mi)
_cm = combat_of(fr.build(ME, _ev, entities=[(GUARD0, "mob", 20542, "Guarda da Rekenber"),
                                            (ORC0, "mob", 1087, "Orc Herói"), (AMD0, "mob", 20573, "Amdarais"),
                                            (ERZ0, "mob", 20176, "Erzsebet")])[0])
_fights = [f["key"] for f in dd.boss_fights(_cm)]
check(not _cm.is_mvp(GUARD) and _cm.is_mvp(SWORD) and not _cm.is_mvp(ATRIA) and not _cm.is_mvp(GUARD0)
      and _cm.is_mvp(ORC0) and _cm.is_mvp(AMD0) and not _cm.is_mvp(ERZ0)
      and _cm.entities[GUARD0].boss is None and _cm.job_marks[20542] == 0
      and SWORD in _fights and GUARD not in _fights and not _cm.boss_like(GUARD),
      "MVP pela marca do servidor: comum de muita vida (Edda, Torre do Relógio) não vira MVP; sem marca, vale a do "
      "mesmo monstro, o rAthena e 50 mi de vida -> lutas %s" % _fights)
_hs = an.boss_hp(_cm, SWORD, 435241860, True, 100)
check(_hs[0] == 75500000 and "golpe que matou" in _hs[2] and _cm.name_of(HIDE) == "Objeto escondido",
      "abate de um golpe só: a vida é a da base (confere com o golpe que matou), não o golpe inteiro; rótulo de "
      "script sem nome no jogo vira objeto escondido -> %s %r" % (_hs, _cm.name_of(HIDE)))
_ev2 = [(0, fr.spawn(SWORD, "mob", 20536, "Espadachim Anônima", boss=2)),
        (1000, fr.skill_damage(ME, SWORD, 80000000)), (1500, fr.skill_damage(ME, SWORD, 10000000)),
        (1600, fr.vanish(SWORD, 1)), (3000, fr.stop(ME, 1, 1))]
_c2 = combat_of(fr.build(ME, _ev2)[0])
_h2 = an.boss_hp(_c2, SWORD, 90000000, True, 600)
check(_h2[:3] == (90000000, "", an._("dano até morrer")),
      "a base que não confere com o abate (já tinha passado da vida antes do último golpe) não vale -> %s" % (_h2,))
check(xpmod.MOB_EXP.get(20536) == [180, 5885540, 4780000] and xpmod.MOB_EXP.get(20562) == [170, 0, 0]
      and all(meter.MOB_SIZE.get(j) == "M" for j in range(20536, 20544)) and dd.boss_element(_cm, SWORD) == ("Fire", 2)
      and dd.boss_element(_cm, GUARD) == ("Neutral", 2),
      "Edda do Biolaboratório: XP, tamanho e propriedade da Espadachim Anônima e dos monstros das salas (Divine Pride)")

# --- arena noturna de Geffen: vida anunciada, saiu vivo no fim do tempo, curva com a vida do servidor ------------
BRUTO, RECH, AJR = 71001, 71002, 71003
_ev = [(0, fr.broadcast_list(meter.ARENA_HP_KEY, 124100000, 5)),
       (8000, fr.spawn(RECH, "mob", 20866, "Rechenier", boss=0)),
       (9000, fr.skill_damage(ME, RECH, 62734656)),
       (9100, fr.spawn(RECH, "mob", 20866, "Rechenier", boss=0, hp=(2000000000, 61365344))),
       (9200, fr.skill_damage(ME, RECH, 62734656)), (9300, fr.vanish(RECH, 1)),
       (20000, fr.broadcast_list(meter.ARENA_HP_KEY, 800000000, 9)),
       (28000, fr.spawn(BRUTO, "mob", 20859, "Bruto", boss=0)),
       (29000, fr.skill_damage(ME, BRUTO, 300000000)),
       (30000, fr.spawn(BRUTO, "mob", 20859, "Bruto", boss=0, hp=(2000000000, 500000000))),
       (31000, fr.spawn(BRUTO, "mob", 20859, "Bruto", boss=0, hp=(2000000000, 700000000))),      # curou 200 mi
       (32000, fr.skill_damage(ME, BRUTO, 100000000)),
       (33000, fr.spawn(AJR, "mob", 2566, "", boss=0, raw_name="알퐁스 쥬니어#0".encode("cp949"))),
       # fora da arena (sem anúncio) a vida mandada não muda nada: morre de dano que a gravação não mostra
       (40000, fr.spawn(ERZ0, "mob", 20176, "Erzsebet", boss=0, hp=(37709580, 22163868))),
       (41000, fr.skill_damage(ME, ERZ0, 1000000)), (42000, fr.vanish(ERZ0, 1)),
       (88000, fr.vanish(BRUTO, 1)),                                                             # o tempo acabou
       (90000, fr.stop(ME, 1, 1))]
_car = combat_of(fr.build(ME, _ev)[0])
_hb = an.boss_hp(_car, BRUTO, 400000000, False, 4000)
_fk = [f["key"] for f in dd.boss_fights(_car)]
check(RECH in _car.deaths and BRUTO not in _car.deaths and _car.left_alive.get(BRUTO) == (88000, 600000000)
      and ERZ0 in _car.deaths and ERZ0 not in _car.left_alive
      and _car.announced_hp == {RECH: (124100000, 5), BRUTO: (800000000, 9)}
      and _hb[0] == 800000000 and "arena" in _hb[2] and RECH in _fk and BRUTO in _fk,
      "arena noturna: a vida vem do anúncio da rodada, o adversário é luta de chefe e quem sumiu 'morto' com vida "
      "sobrando (o tempo acabou) saiu vivo -> %s %s %s" % (_car.left_alive, _car.announced_hp, _hb))
_tlb = tl.build(_car, BRUTO)["hp"]
check(abs(_tlb[-1][1] - 0.75) < 1e-9 and min(v for _t, v in _tlb) > 0 and any(b > a for (_x, a), (_y, b) in
                                                                               zip(_tlb, _tlb[1:])),
      "arena noturna: a curva de HP segue a vida que o servidor manda (sobe com a cura e termina viva) -> %s"
      % [(t, round(v, 3)) for t, v in _tlb])
_arg2 = rrf.broadcast_arglist(fr.broadcast_list("", raw=b"\x1clWJyDQ\x1d\x1cH2JyDQ\x1c\x1dFei\x1c"))
check(_car.name_of(AJR) == "Alfonso Jr." and rrf.decode_name("알퐁스".encode("cp949")) == "알퐁스"
      and rrf.decode_name("AÇÃO".encode("cp1252")) == "AÇÃO" and _arg2 == [("lWJyDQ", ["", "Fei"])]
      and rrf.broadcast_arglist(fr.broadcast_list("lGJyDQ", 4300000, 2)) == [("lGJyDQ", ["4300000", "2"])],
      "nome em coreano (sem tradução) vira o da base; português em cp1252 continua; anúncio com vários argumentos "
      "-> %r %r" % (_car.name_of(AJR), _arg2))

# --- cartões de classe e de papel (roles.py) -----------------------------------
import roles  # noqa: E402
import contrib as contrib_mod  # noqa: E402
ALLY1, ALLY2, ALLY3, ALLY4 = 3001, 3002, 3003, 3004
RBOSS = 60001


def role_combat(extra, job=4258):
    """Uma gravação com quem grava (da classe `job`), três aliados no grupo e o Bafomé (chefe), mais `extra`."""
    ev = [(0, fr.spawn(ALLY1, "pc", 4302, "Aliado1")), (0, fr.spawn(ALLY2, "pc", 4255, "Aliado2")),
          (0, fr.spawn(ALLY3, "pc", 4254, "Aliado3")), (0, fr.spawn(RBOSS, "mob", 1039, "Bafomé", boss=True)),
          (0, fr.party_hp(ALLY1, 100, 100)), (0, fr.party_hp(ALLY2, 100, 100)), (0, fr.party_hp(ALLY3, 100, 100)),
          (0, fr.hp(200000, rrf.SP_MAXHP)), (0, fr.hp(200000))]
    data, _ = fr.build(ME, sorted(ev + extra, key=lambda e: e[0]))
    cc = combat_of(data)
    cc.session.job = job          # o cabeçalho de mentira é sempre de Mestre Celestial
    return cc


# Redenção: o dano dos aliados protegidos chega como um golpe de quem usou nele mesmo (skill 0)
ev = [(3000, fr.skill_use(ME, ALLY1, 255)), (3010, fr.skill_use(ME, ALLY2, 255))]
for i in range(25):
    ev.append((4000 + 300 * i, fr.auto_attack(RBOSS, ALLY1, 90000 + i)))
    ev.append((4001 + 300 * i, fr.auto_attack(ME, ME, 90000 + i)))
ev.append((1200, fr.auto_attack(ME, ME, 50000)))                         # antes da Redenção: não conta
rc = role_combat(ev)
ab = roles.absorbed(rc)
check(ab is not None and ab["hits"] == 25 and ab["total"] == sum(90000 + i for i in range(25)) and ab["allies"] == 2
      and ab["life"] == 200000, "Redenção: 25 golpes que passaram para quem usou, 2 aliados protegidos, a vida dele "
      "-> %r" % (ab and {k: ab[k] for k in ("hits", "total", "allies", "life")}))
f_red = roles.found(rc, {"redeemer"})
check("redeemer" in f_red, "Redentor: %s absorvido = %.1f vidas (limite %d) -> o cartão" % (
    ab and ab["total"], (ab["total"] / 200000.0) if ab else 0, roles.HL_REDEEM_LIVES))
check(roles.absorbed(role_combat([(1000, fr.auto_attack(ME, ME, 9000))])) is None,
      "sem usar a Redenção: nada (o golpe nele mesmo não é dela)")
ev2 = [(500, fr.skill_use(ME, ALLY1, 255))] + [(1000 + 300 * i, fr.auto_attack(ME, ME, 40000)) for i in range(25)]
check("redeemer" not in roles.found(role_combat(ev2), {"redeemer"}), "Redentor: 5 vidas não bastam (limite 10)")

# Lex Aeterna: o pico de 10 s numa luta de chefe
ev = [(1000 + 400 * i, fr.skill_damage(ALLY1, RBOSS, 500000, skill=5473, hits=1)) for i in range(60)]
ev += [(1100 + 330 * i, fr.skill_use(ME, RBOSS, 78)) for i in range(70)]
rc = role_combat(ev, job=4256)
lx = roles.lex_fights(rc)
check(len(lx) == 1 and lx[0]["n"] == 70 and abs(lx[0]["peak"] - 3.1) < 0.11,
      "Lex: 70 usos no chefe, pico de ~3 por segundo -> %r" % ([(x["n"], x["peak"]) for x in lx],))
check("lex" in roles.found(rc, {"lex"}), "Chuva de Lex: pico acima de %s por segundo -> o cartão" % roles.HL_LEX_PER_S)
ev3 = [(1000 + 400 * i, fr.skill_damage(ALLY1, RBOSS, 500000, skill=5473, hits=1)) for i in range(60)]
ev3 += [(1100 + 900 * i, fr.skill_use(ME, RBOSS, 78)) for i in range(25)]
check("lex" not in roles.found(role_combat(ev3, job=4256), {"lex"}), "Chuva de Lex: ~1 por segundo não basta")

# Varredura: 21 monstros derrubados pela mesma skill no mesmo instante
ev = []
for i in range(21):
    aid = 70000 + i
    ev += [(0, fr.spawn(aid, "mob", 1002, "Poring")), (2000, fr.skill_damage(ME, aid, 9999, skill=5473, hits=1)),
           (2100, fr.vanish(aid))]
ev += [(0, fr.spawn(71000, "mob", 1002, "Poring")), (2000, fr.skill_damage(ME, 71000, 50, skill=5473, hits=1)),
       (2050, fr.skill_damage(ALLY1, 71000, 9999, skill=5473, hits=1)), (2100, fr.vanish(71000))]   # este, outro matou
rc = role_combat(ev, job=4302)
mk = roles.multi_kill(rc)
check(mk is not None and mk["n"] == 21 and mk["skill"] == 5473 and mk["mob"] == 1002,
      "Varredura: 21 abates da mesma skill em 1 s (o monstro que outro terminou não conta) -> %r" % (mk,))
check("aoe" in roles.found(rc, {"aoe"}), "Oi, tchau: %d ou mais -> o cartão" % roles.HL_MULTI)

# Anjo da guarda: Ressuscitar seguido da volta do aliado
ev = []
for i, (ally, t) in enumerate(((ALLY1, 2000), (ALLY2, 5000), (ALLY3, 8000), (ALLY1, 11000))):
    ev += [(t - 500, fr.vanish(ally)), (t, fr.skill_use(ME, ally, 54)), (t + 400, fr.resurrect(ally))]
ev += [(14000, fr.skill_use(ME, ALLY2, 54))]                              # sem a volta: não conta
rc = role_combat(ev, job=4256)
check(roles.revived(rc) == (4, 3), "Ressuscitar: 4 voltas confirmadas, 3 aliados -> %r" % (roles.revived(rc),))
check("revive" in roles.found(rc, {"revive"}), "Quero um aumento: %d ou mais -> o cartão" % roles.HL_REVIVE)

# o destaque no resumo: o Redentor (o Escudo do Guardião), com o total na cena e no selo; desligado, some
rc = role_combat([(500, fr.skill_use(ME, ALLY1, 255))] + [(1000 + 300 * i, fr.auto_attack(ME, ME, 90000))
                                                           for i in range(25)])
hl_all = session.highlights(rc, {})
hl_none = session.highlights(rc, {"session_hl_off": ["redeemer"]})
red = [h for h in hl_all if h["key"] == "redeemer"]
check(len(red) == 1 and red[0]["fx"] == "bulwark" and red[0]["scene"]["total"] == 25 * 90000
      and "2,25M" in red[0]["chip"],
      "resumo: o Redentor com o Escudo do Guardião, o total na cena e no selo -> %r" % (
          [(h["key"], h["fx"], h["chip"]) for h in red],))
check(not [h for h in hl_none if h["key"] == "redeemer"], "resumo: desligado na aba Cartões, o Redentor não aparece")
check([session.hl_text(k)[0] for k in ("buffed", "credit", "aoe", "revive", "served", "no_elixir")]
      == ["Podem ir", "Sem mim era Wipe", "Oi, tchau", "Quero um aumento", "Bem servido", "Tá fácil pra ninguém"],
      "os nomes que o usuário deu (2026-11-22) -> %r" % ([session.hl_text(k)[0] for k in session.ROLE_KEYS],))
_name, _when = session.hl_text("buffed")
check("40" in _when and "caçada" in _when and "%" in _when,
      "aba Cartões: o Podem ir diz as duas condições (luta de chefe e caçada) -> %r" % (_when,))
check(all(k in session.HL_KEYS for k in session.ROLE_KEYS)
      and session.HL_KEYS.index("no_elixir") < session.HL_KEYS.index("marked"),
      "os cartões de classe estão na lista de destaques, acima do Item marcado")
check(all(session.FX[k] in session.FX_KINDS for k in session.ROLE_KEYS)
      and [session.FX[k] for k in ("redeemer", "lex", "buffed", "credit", "aoe")]
      == ["bulwark", "lex_double", "buff_wings", "credit_boss", "aoe_blast"],
      "as versões aprovadas: Redentor B, Chuva de Lex B, Podem ir B, Sem mim era Wipe A, Oi tchau A")
for key in session.ROLE_KEYS:
    smp = session.sample_card_for({}, key)
    check(smp["hl"][0]["key"] == key and smp["hl"][0]["scene"] and smp["hl"][0]["fx"] in session.FX_KINDS,
          "prévia de %s: o exemplo com a cena (%s)" % (key, smp["hl"][0]["fx"]))

# Podem ir na caçada: as rodadas de buff lançadas por quem grava (o pacote de conjuração dele logo antes do uso); o
# buff que outro Cardeal pôs no grupo chega como um uso de quem grava nele mesmo, sem a conjuração dele, e não conta
_BUFFS6 = (2041, 2042, 2045, 74, 75, 5281)
ev, ev_other = [], []
for r in range(45):
    _t0 = 1000 + r * 40000
    for j, sk in enumerate(_BUFFS6):
        ev += [(_t0 + j * 300, fr.cast(ME, ME, sk, 0)), (_t0 + j * 300 + 10, fr.skill_use(ME, ME, sk))]
        ev_other += [(_t0 + j * 300, fr.cast(ALLY4, ALLY4, sk, 0)), (_t0 + j * 300 + 10, fr.skill_use(ME, ME, sk))]
rc = role_combat(ev, job=4256)
rr = roles.buff_rounds(rc)
check(rr is not None and rr["n"] == 45 and rr["skills"][0] in _BUFFS6,
      "rodadas de buff: 45 rodadas de 6 buffs lançados por quem grava -> %r" % (rr and rr["n"],))
_got = roles.found(rc, {"buffed"}).get("buffed") or {}
check(_got.get("farm") and _got.get("n") == 45 and _got.get("members") == 3,
      "Podem ir na caçada: %d rodadas ou mais, num grupo -> o cartão -> %r" % (roles.HL_ROUNDS, _got))
_hl_farm = [h for h in session.highlights(rc, {}) if h["key"] == "buffed"]
check(_hl_farm and "45" in _hl_farm[0]["chip"] and _hl_farm[0]["scene"].get("rounds") == 45,
      "resumo: o Podem ir da caçada com as rodadas no selo e na cena -> %r" % ([h["chip"] for h in _hl_farm],))
rc2 = role_combat(ev_other, job=4256)
check(roles.buff_rounds(rc2) is None and "buffed" not in roles.found(rc2, {"buffed"}),
      "os buffs que outro Cardeal pôs no grupo (sem a conjuração de quem grava) não contam")
check(roles.own_cast(rc, ME, 1010, 2041) and not roles.own_cast(rc2, ME, 1010, 2041),
      "own_cast: o uso logo depois da conjuração de quem grava é dele; o de outro, não")

# Bem servido (KS): monstros que um jogador de fora do grupo começou (1 s antes) e em que bateu, e que quem grava matou
_STRANGER = 3100
ev = [(0, fr.spawn(_STRANGER, "pc", 4252, "Outro"))]
ev2 = []
for i in range(22):
    _aid, _t0 = 72000 + i, 2000 + i * 5000
    ev += [(0, fr.spawn(_aid, "mob", 1002, "Poring")),
           (_t0, fr.skill_damage(_STRANGER, _aid, 30000, skill=5473, hits=1)),
           (_t0 + 1500, fr.skill_damage(ME, _aid, 9999, skill=5473, hits=1)), (_t0 + 1600, fr.vanish(_aid))]
    ev2 += [(0, fr.spawn(_aid, "mob", 1002, "Poring")),
            (_t0, fr.skill_damage(ALLY1, _aid, 30000, skill=5473, hits=1)),
            (_t0 + 1500, fr.skill_damage(ME, _aid, 9999, skill=5473, hits=1)), (_t0 + 1600, fr.vanish(_aid))]
rc = role_combat(ev, job=4302)
ks = roles.kill_steals(rc)
check(ks is not None and ks["n"] == 22 and ks["victims"] == [4252] and ks["mob"] == 1002,
      "KS: 22 monstros que outro jogador começou e quem grava matou -> %r" % (ks,))
_got = roles.found(rc, {"served"}).get("served") or {}
check(_got.get("kind") == "ks" and _got.get("n") == 22, "Bem servido: %d KS ou mais -> o cartão" % roles.HL_KS)
_hl_ks = [h for h in session.highlights(rc, {}) if h["key"] == "served"]
check(_hl_ks and _hl_ks[0]["fx"] == "served_ks" and "22 KS" in _hl_ks[0]["chip"]
      and _hl_ks[0]["scene"]["others"] == [4252],
      "resumo: o Bem servido dos KS, com quem foi roubado na cena -> %r" % ([(h["fx"], h["chip"]) for h in _hl_ks],))
check(roles.kill_steals(role_combat(ev2, job=4302)) is None, "o monstro que alguém do grupo começou não é KS")

# Bem servido (MVP): o aviso de MVP com quem grava, num chefe em que os outros já tinham dado 20% do dano antes dele
ev = [(0, fr.spawn(_STRANGER, "pc", 4252, "Outro"))]
ev += [(1000 + 500 * i, fr.skill_damage(_STRANGER, RBOSS, 1000000, skill=5473, hits=1)) for i in range(10)]
ev += [(7000 + 300 * i, fr.skill_damage(ME, RBOSS, 2000000, skill=5473, hits=1)) for i in range(10)]
ev += [(10000, fr.vanish(RBOSS))] + [(10050, fr.mvp(ME))] * 5         # o aviso chega repetido no mesmo instante
rc = role_combat(ev, job=4302)
lm = roles.late_mvp(rc)
check(lm is not None and abs(lm["before"] - 1 / 3.0) < 0.01 and lm["others"] == [4252] and lm["late"] == 6000
      and len(rc.mvp_log) == 1,
      "MVP chegando depois: os outros deram 1/3 do dano antes, 6 s antes dele (o aviso repetido conta uma vez) -> %r" % (
          lm,))
_got = roles.found(rc, {"served"}).get("served") or {}
check(_got.get("kind") == "mvp", "Bem servido: o MVP chegando depois -> o cartão")
_hl_mvp = [h for h in session.highlights(rc, {}) if h["key"] == "served"]
check(_hl_mvp and _hl_mvp[0]["fx"] == "served_mvp" and "33%" in _hl_mvp[0]["sub"],
      "resumo: o Bem servido do MVP, com a parte dos outros na frase -> %r" % ([h["sub"] for h in _hl_mvp],))
ev[-5:] = [(10050, fr.mvp(_STRANGER))]
check(roles.late_mvp(role_combat(ev, job=4302)) is None, "o MVP que ficou com o outro não conta")

# Tá fácil pra ninguém: o item de cura acabou (o uso deixou 0) apanhando, depois de usar com sobra
_hurt = [(1000 + 400 * i, fr.auto_attack(RBOSS, ME, 50000)) for i in range(20)]
ev = _hurt + [(1200 + 1000 * i, fr.item_use(ME, 1100005, 4 - i)) for i in range(5)]      # 4, 3, 2, 1, 0
rc = role_combat(ev, job=4302)
ro = roles.ran_out(rc)
check(ro is not None and ro["item"] == 1100005 and ro["uses"] == 5 and ro["mob"] == 1039 and ro["t"] == 5200,
      "Tá fácil pra ninguém: o Elixir Dourado acabou apanhando do Bafomé -> %r" % (ro,))
_hl_el = [h for h in session.highlights(rc, {}) if h["key"] == "no_elixir"]
check(_hl_el and _hl_el[0]["fx"] == "no_elixir" and _hl_el[0]["scene"]["item"] == 1100005,
      "resumo: o Tá fácil pra ninguém com o item na cena -> %r" % ([h["chip"] for h in _hl_el],))
ev = _hurt + [(1200 + 1000 * i, fr.item_use(ME, 12333, 0)) for i in range(5)]
check(roles.ran_out(role_combat(ev, job=4256)) is None, "a Ancilla (feita e bebida na hora) não conta")
ev = [(1200 + 1000 * i, fr.item_use(ME, 1100005, 4 - i)) for i in range(5)]
check(roles.ran_out(role_combat(ev)) is None, "acabou fora da luta (sem apanhar): não conta")
ev = _hurt + [(1200 + 1000 * i, fr.item_use(3001, 1100005, 4 - i)) for i in range(5)]
check(roles.ran_out(role_combat(ev)) is None, "o item de outro jogador que acabou não conta")

# as cenas de dano com a classe de quem grava, no estilo dela
_GRF = r"C:\\Gravity\\Ragnarok\\data.grf"
if os.path.isfile(_GRF):
    import class_scenes as cs_mod  # noqa: E402
    import sprites as spr_mod  # noqa: E402
    _w = spr_mod.Wardrobe(_GRF)
    _acts = {j: cs_mod.attack_act(_w, cs_mod.look_for(j)) for j in (4252, 4257, 4254, 4260, 4306, 4302, 4256)}
    check(_acts == {4252: 10, 4257: 11, 4254: 11, 4260: 10, 4306: 10, 4302: spr_mod.ATTACK,
                    4256: spr_mod.CAST},
          "cenas: as classes físicas golpeiam com a arma (a ação em que ela aparece), o Mestre Celestial soca e "
          "o Cardeal conjura -> %s" % _acts)
    _parts = {j: [p.name for p in _w.parts(cs_mod.look_for(j), 6)[0]] for j in (4258, 4066)}
    check(all("shield" in v and "weapon" in v for v in _parts.values()),
          "os Guardiões (Imperial e Real) com lança e escudo; o Real não vira Aprendiz -> %s" % _parts)
    _real = dict(job=4258, sex=1, hair=2, weapon=530015, shield=460157)
    check("shield" in [p.name for p in _w.parts(_real, 6)[0]],
          "o escudo comum de um visual de verdade (o Broquel do Guardião Imperial) é achado")
else:
    print("pula  armas e escudos das cenas (sem o data.grf)")
check([session.fight_style(j) for j in (4302, 4256, 4257, 4252, 4038, 4030, 4306, 4255)]
      == ["fist", "magic", "ranged", "melee", "fist", "melee", "ranged", "magic"],
      "o estilo de luta de cada classe nas cenas de dano (o Mini Monge soca, o Mini Cavaleiro não)")
rc.session.look = dict(job=4256, sex=0, hair=17, hair_color=2, weapon=15)
_fo = session.fight_of(rc, hit=1000)
check(_fo["look"] and _fo["look"]["job"] == 4256, "cena de dano: o visual de quem grava, de qualquer classe (o Cardeal)")

# o dano creditado de um efeito sem o uso à vista vai para o único do grupo que tem a skill (o Pólen do Magus)
_c_ev = [(0, fr.spawn(ALLY2, "pc", 4255, "Magus")), (0, fr.party_hp(ALLY2, 100, 100))]
_c_ev += [(1000, fr.status(RBOSS, 1183, True, total=60000, left=60000))]
_c_ev += [(1500 + 300 * i, fr.skill_damage(ALLY1, RBOSS, 1000000, skill=5473, hits=1)) for i in range(40)]
rc = role_combat(_c_ev, job=4302)
_x = dd.Ctx(rc, RBOSS, None)
_ap = contrib_mod.appliers(rc, _x, 1183)
check(_ap and all(w == ALLY2 for _s, _e, w, _v in _ap),
      "Pólen sem o Florescer à vista: vai para o Magus do grupo -> %r" % ([w for _s, _e, w, _v in _ap],))

# replays de verdade do usuário (se existirem): a Lex do Cardeal e os buffs dele, os KS do Mestre Celestial e o
# Elixir Dourado que acabou
for _path, _want in ((r"C:\Gravity\Ragnarok\Replay\RagnarokReplay_0067.rrf", {"lex", "credit"}),
                     (r"C:\Gravity\Ragnarok\Replay\fdfdsf.rrf", {"lex", "buffed"}),
                     (r"C:\Gravity\Ragnarok\Replay\RagnarokReplay_0029.rrf", {"served"}),
                     (r"C:\Gravity\Ragnarok\Replay\afafads.rrf", {"no_elixir"})):
    if not os.path.isfile(_path):
        print("pula  %s (nao encontrado)" % _path)
        continue
    _rf = meter.ReplayFile(_path)
    while _rf.poll():
        pass
    _got = roles.found(_rf.combat, set(session.ROLE_KEYS))
    check(_want <= set(_got), "%s: cartões de classe %s -> %s" % (os.path.basename(_path), sorted(_want),
                                                                   sorted(_got)))

# --- Sentido, Redenção, XP do grupo, começo da gravação e perfil (2026-11-24) ------------------------
SB = 60101
_sp = fr.spawn(SB, "mob", BETEL, "Betelgeuse", boss=2)
# Sentido com o chefe cheio: o nível exato
_c = combat_of(fr.build(ME, [(0, _sp), (500, fr.monster_info(BETEL, 800000000)), (1000, fr.skill_damage(ME, SB, 5000))])[0])
_h1 = an.boss_hp(_c, SB, 5000, False)
# leitura no meio da luta que o Nível 1 só fecharia com 305M fora da tela; o HP selado fecha com o dano visto
_c = combat_of(fr.build(ME, [(0, _sp), (1000, fr.skill_damage(ME, SB, 300000000, hits=1)),
                             (5000, fr.monster_info(BETEL, 195000000))])[0])
_h2 = an.boss_hp(_c, SB, 300000000, False, 4000)
# leitura acima do nível deduzido: no mínimo o nível que cabe nela
_c = combat_of(fr.build(ME, [(0, _sp), (1000, fr.skill_damage(ME, SB, 5000)), (5000, fr.monster_info(BETEL, 1000000000))])[0])
_h3 = an.boss_hp(_c, SB, 5000, False, 4000)
check(_h1[:2] == (800000000, "Nível 1") and "Sentido" in _h1[2] and _h2[:2] == (500000000, "Selado")
      and _h3[:2] == (1100000000, "Nível 2") and "Sentido" in _h3[2],
      "Sentido: HP cheio dá o nível exato; leitura no meio da luta troca para o nível que fecha com o dano visto ou sobe "
      "o mínimo -> %s / %s / %s" % (_h1[:2], _h2[:2], _h3[:2]))

# Redenção: os vínculos e a vaga sobrando com um membro vivo, sem proteção e ao alcance
RG, PA, PB = 2101, 2102, 2103
_ev = [(0, fr.spawn(RG, "pc", 4258, "Guarda", pos=(100, 100))), (0, fr.spawn(PA, "pc", 4302, "Mestre", pos=(101, 100))),
       (0, fr.spawn(PB, "pc", 4252, "Mago", pos=(102, 101))), (0, fr.party_hp(RG, 9000, 9000)),
       (0, fr.party_hp(PA, 9000, 9000)), (0, fr.party_hp(PB, 9000, 9000)), (0, fr.spawn(SB, "mob", BETEL, "Betelgeuse", boss=2)),
       (200, fr.devotion(RG, [PA]))]
_ev += [(1000 + i * 1000, fr.skill_damage(PA, SB, 100000)) for i in range(30)]
_c = combat_of(fr.build(ME, _ev)[0])
_links = _c.devotion_links()
_r = dd.analyze(_c, SB)
_dv = [(a["sev"], a["who"]) for a in _r["alerts"] if a["what"].endswith("com vaga sobrando")]
_rows = {b["aid"]: b["worst"] for b in _r["buffs"] if b["key"].startswith("protecao|devotion")}
check(list(_links.get(RG, {})) == [PA] and _dv == [(0, "Guarda")] and set(_rows) == {ME, PA, PB},
      "Redenção: o vínculo do Guardião, a vaga sobrando com o Mago ao alcance e sem proteção (informação: nada da "
      "Redenção é grave, e sem morte também não é atenção) e a cobertura "
      "de cada membro -> %s %s %s" % (_links, _dv, _rows))
# o mouse na faixa da Redenção mostra quem ela protegia em cada trecho (o usuário: "deve mostrar quem estava redentado")
_ev = [e for e in _ev if e[0] != 200] + [(200, fr.devotion(RG, [PA])), (5000, fr.devotion(RG, [PA, PB])),
                                         (9000, fr.devotion(RG, [PB]))]
_ev.sort(key=lambda e: e[0])
_lane = next((l for l in tl.build(combat_of(fr.build(ME, _ev)[0]), SB)["lanes"] if l["key"] == "dv%d" % RG), None)
_who = [(it[2], it[3]) for it in _lane["items"]] if _lane else None
check(_who == [("1/5", "Protegidos: Mestre"), ("2/5", "Protegidos: Mago, Mestre"), ("1/5", "Protegidos: Mago")],
      "Redenção na Linha do tempo: cada trecho da faixa diz quantos e quem o Guardião protegia -> %s" % _who)

# XP: bônus por atacante (+5% por atacante a mais) e a EXP de MVP exata
_c = combat_of(fr.build(ME, [(0, fr.spawn(OTHER, "pc", 4302, "Outro")), (0, fr.spawn(MOB, "mob", 1002, "Poring")),
                             (100, fr.skill_damage(ME, MOB, 600)), (200, fr.skill_damage(OTHER, MOB, 400)),
                             (300, fr.vanish(MOB, 1)), (400, fr.mvp_exp(4000000)), (500, fr.group_exp(1))])[0])
_k = xpmod.kills(_c)[0]
_est = xpmod.estimate(_c, {"xp_mode": "lista"})
check(len(_k) == 1 and abs(_k[0]["share"] - 0.63) < 1e-9 and _k[0]["attackers"] == 2 and _k[0]["even"] == 1
      and _est["mvps"] == 1 and _est["mvp_xp"] >= 4000000 and _est["xp"] >= _est["kill_xp"] + 4000000,
      "XP: abate dividido com mais um atacante = 60%% × 1,05; com a divisão igual e ninguém do grupo no mapa, a parte "
      "fica a mesma; EXP de MVP "
      "exata na estimativa -> %s %s" % ([(r["share"], r["attackers"], r["even"]) for r in _k], _est.get("mvp_xp")))
# a XP do chefe para quem leva o MVP (medido com a XP exata): o aviso é uma parte da XP do monstro e vem sem o bônus
# dos itens e do Njord; o resto vem como abate, sem a tabela de nível. Sem o aviso (outro levou o MVP), como antes
_boss = lambda extra: combat_of(fr.build(ME, [(0, fr.spawn(MOB, "mob", 1252, "Hatii")),
                                              (10, fr.status(ME, 78, True, 3600000, 3600000, 60)),
                                              (100, fr.skill_damage(ME, MOB, 600)), (300, fr.vanish(MOB, 1))] + extra,
                                        xp=(7204, 0, 10 ** 12))[0])
_cb, _cn = _boss([(310, fr.mvp_exp(227664))]), _boss([])
_kb, _kn = xpmod.kills(_cb)[0], xpmod.kills(_cn)[0]
_eb, _en = xpmod.estimate(_cb, {"xp_mode": "lista"}), xpmod.estimate(_cn, {"xp_mode": "lista"})
_tb = xpmod.MOB_EXP[1252][1]
check(len(_kb) == 1 and _kb[0]["pen"] == 100 and _kb[0].get("mvp") == 227664 and abs(_kb[0]["xp"] - (_tb - 227664)) < 1e-6
      and abs(_eb["kill_xp"] - (_tb - 227664) * 1.6) < 1 and abs(_eb["mvp_xp"] - 227664) < 1
      and _kn[0]["pen"] == 10 and "mvp" not in _kn[0] and abs(_kn[0]["xp"] - _tb * 10 // 100) < 1e-6
      and _en["mvp_xp"] == 0,
      "XP do chefe com o MVP: o abate vale a XP da tabela menos o aviso, sem a tabela de nível e com o Njord (×1,6); "
      "o aviso vem sem o Njord (×1,0); sem o aviso, o chefe segue a tabela de nível -> %s %s · %s %s" % (
          [(r["pen"], r["xp"], r.get("mvp")) for r in _kb], (_eb["kill_xp"], _eb["mvp_xp"]),
          [(r["pen"], r["xp"]) for r in _kn], (_en["kill_xp"], _en["mvp_xp"])))
# seguro: a mensagem do jogo confirma que a morte não tirou XP
_c1 = combat_of(fr.build(ME, [(1000, fr.vanish(ME, 1)), (1500, fr.sys_msg(rrf.MSG_INSURANCE))])[0])
_c2 = combat_of(fr.build(ME, [(1000, fr.vanish(ME, 1))])[0])
check(xpmod.insured(_c1, 1000) and not xpmod.insured(_c2, 1000),
      "XP: \"o Seguro Estendido foi consumido\" (mensagem 1833) confirma a morte sem perda")

# começo da gravação: quem já andava, áreas e status dos outros; a área do começo ganha o nível quando reaparece


class _Snap:
    def __init__(self, chunks):
        self.chunks = chunks

    def container_chunks(self, buf, ct):
        return self.chunks.get(ct, [])


_hs = _Snap({15: [(208, fr.moving0856(2201, "pc", 4302, "Andarilho")),
                 (401, struct.pack("<HIHIIi", 0, 2201, 1149, 9999, 9999, 2) + bytes(8))],
             17: [(205, fr.skill_entry_old(7001, 2201, 150, 80, 0x9A))]})
_mv = rrf.moving_entities(_hs, b"")
_c = combat_of(fr.build(ME, [(0, fr.skill_entry_old(7001, 2201, 150, 80, 0x9A)),
                             (800, fr.ground_area(7001, 2201, 150, 80, 0x9A, 5))])[0])
check([(e.aid, e.job, e.name) for e in _mv] == [(2201, 4302, "Andarilho")]
      and rrf.others_statuses_at_start(_hs, b"") == [(2201, 1149, 9999, 9999, 2)]
      and [p for p, _d in rrf.snapshot_packets(_hs, b"")] == [rrf.P_SKILL_ENTRY_OLD]
      and [(a["t"], a["level"], len(a["units"])) for a in _c.areas] == [(0, 5, 1)],
      "começo da gravação: quem andava (0x0856), status dos outros, a área que já estava no chão (e o nível dela "
      "quando a célula reaparece) -> %s %s" % ([(e.aid, e.name) for e in _mv], [(a["t"], a["level"]) for a in _c.areas]))

# perfil dos outros: nível, clã e visual pelo pacote de aparecer; grupo e mapa pela lista do grupo; nome completo
_p = bytearray(fr.spawn(2301, "pc", 4302, "Fulano", pos=(10, 10)))
struct.pack_into("<IIH", _p, 27, 510051, 460014, 2154)
struct.pack_into("<Ih", _p, 49, 1887, 74)
_p[62] = 1
struct.pack_into("<h", _p, 68, 245)
_x = rrf.spawn_extra(rrf.P_SPAWN_IDLE, bytes(_p))
_c = combat_of(fr.build(ME, [(0, bytes(_p)), (100, fr.party_member(2301, "Fulano", "prt_fild08", 4302, 246, leader=True)),
                             (200, fr.name_all(2301, "Fulano", "Os Bravos", "Clã Teste", "Mestre"))])[0])
_prof = {r["key"]: r["value"] for r in an.player_profile(_c, 2301)}
check(_x["level"] == 245 and _x["guild"] == 1887 and _x["weapon"] == 510051 and _x["sex"] == 1
      and _prof.get("Nível de base") == "246" and _prof.get("Clã") == "Clã Teste" and _prof.get("Grupo") == "Os Bravos"
      and _prof.get("Mapa") == "prt_fild08" and "líder" in _prof.get("No grupo", "") and "Arma" in _prof,
      "perfil: nível, clã e arma do pacote de aparecer; nível, mapa e líder pela lista do grupo; clã e grupo pelo "
      "nome completo -> %s" % _prof)

# --- MVP e saque: quem ganhou e por quê (2026-11-24) -------------------------------------------------
# o Mago tem o maior dano mas morre antes do chefe (não ganha o MVP); o Guarda apanha primeiro do chefe (ataque normal),
# entra primeiro no registro e ganha 30% do dano total na conta do saque, o que o põe à frente do Mestre; com os itens
# do grupo sem dividir, cada item é pego na vez de quem pegou
MB, QA, QB, QC = 2201, 2202, 2203, 2204
_ev = [(0, fr.spawn(MB, "mob", 1039, "Bafomé", boss=2)), (0, fr.spawn(QA, "pc", 4302, "Mestre")),
       (0, fr.spawn(QB, "pc", 4255, "Mago")), (0, fr.spawn(QC, "pc", 4258, "Guarda")),
       (100, struct.pack("<HIBB", rrf.P_GROUP_EXP2, 0, 0, 0)),
       (500, fr.auto_attack(MB, QC, 50000))]
_ev += [(1000 + i * 100, fr.skill_damage(QB, MB, 400000)) for i in range(20)]        # 8.000.000
_ev += [(1050 + i * 100, fr.skill_damage(QA, MB, 300000)) for i in range(20)]        # 6.000.000
_ev += [(1070 + i * 100, fr.skill_damage(ME, MB, 100000)) for i in range(20)]        # 2.000.000
_ev += [(1090 + i * 100, fr.skill_damage(QC, MB, 50000)) for i in range(20)]         # 1.000.000
_ev += [(8000, fr.vanish(QB, 1)), (10000, fr.vanish(MB, 1)), (10000, fr.mvp(QA)),
        (10100, item_fall(910001, 607, 100, 100)), (10100, item_fall(910002, 909, 101, 100)),
        (10600, pick_action(QC, 910001)), (10610, struct.pack("<HI", rrf.P_ITEM_GONE, 910001)),
        (15500, pick_action(ME, 910002)), (15510, struct.pack("<HI", rrf.P_ITEM_GONE, 910002))]
_c = combat_of(fr.build(ME, _ev)[0])
_m = an.mvp_loot(_c, MB)
_st = {r["aid"]: r["state"] for r in _m["rows"]} if _m else {}
check(_m is not None and _m["mvp"] == QA and _m["real"] == QA and _st.get(QB) == "morto"
      and any("estava morto na hora: quem" in x for x in _m["lines"]),
      "MVP: o Mago tinha mais dano mas morreu antes do chefe; o MVP foi do Mestre, como o jogo anunciou -> %s"
      % ((_m and (_m["mvp"], _m["real"], _st)),))
check(_m is not None and _m["first"] == QC and _m["bonus"] == 5100000 and _m["ranked"] == [QC, QA, ME],
      "saque: o Guarda apanhou primeiro do chefe, ganhou 30%% do dano total (5,1 milhões) e ficou em 1º, à frente do "
      "Mestre; o Mago morto fica de fora -> %s" % ((_m and (_m["first"], _m["bonus"], _m["ranked"])),))
_dr = [(d["item"], d["by"], d["ok"], d["turn_txt"]) for d in (_m["drops"] if _m else [])]
check(_dr == [(607, QC, True, "vez do 1º"), (909, ME, True, "vez do 3º")],
      "itens do chefe: o Guarda pega na vez do 1º e quem grava, depois de 5 s, na vez do 3º -> %s" % _dr)
# as duas contas separadas e quem ficou com o quê (o usuário: "segregar e dizer mais claramente pra quem foi o que")
_pl = {r["aid"]: (r["turn_txt"], r["got_txt"]) for r in (_m["rows"] if _m else [])}
_n607, _n909 = meter.item_name(607), meter.item_name(909)
check(_pl.get(QC) == ("1º, logo", _n607) and _pl.get(QA) == ("2º, a partir de 3 s", "nada")
      and _pl.get(ME) == ("3º, a partir de 5 s", _n909) and _pl.get(QB) == ("morto: sem vez", "nada")
      and _m["mvp_lines"][0].startswith("MVP: Mestre") and not any("Vez de pegar" in x for x in _m["mvp_lines"])
      and any(x.startswith("Vez de pegar os itens do chefe: Guarda 1º, logo; Mestre 2º, a partir de 3 s;")
              for x in _m["loot_lines"])
      and any(x == "Quem ficou com o quê: Guarda: %s · %s: %s." % (_n607, _c.name_of(ME), _n909)
              for x in _m["loot_lines"]),
      "MVP e saque separados: a vez de cada um por extenso e o que cada um pegou, também numa frase -> %s / %s"
      % (_pl, _m and _m["loot_lines"]))
_c2 = combat_of(fr.build(ME, [(0, fr.spawn(MB, "mob", 1039, "Bafomé", boss=2)),
                              (1000, fr.skill_damage(ME, MB, 100000))])[0])
check(an.mvp_loot(_c2, MB) is None, "chefe que não morreu: sem conta de MVP e saque")

# --- gargalos da rotação e FPS (2026-11-24) ----------------------------------------------------------
# conjuração de 500 ms com 800 ms de pós-conjuração e golpe 100 ms depois dela; uma skill de recarga de 3 s; uma
# instantânea entre as duas. ASPD de 100 ms entre ataques.
import stats  # noqa: E402
_post = meter.POSTDELAY_EFST
_ev = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (0, fr.hp(100, 53)),
       (1000, fr.cast(ME, MOB, 2001, 500)), (1500, fr.status(ME, _post, True, total=1000, left=800)),
       (1500, fr.skill_damage(ME, MOB, 1000, skill=2001, hits=1)),
       (2400, fr.skill_damage(ME, MOB, 1000, skill=2002, hits=1)), (2400, struct.pack("<HHI", rrf.P_COOLDOWN, 2002, 3000)),
       (3000, fr.skill_damage(ME, MOB, 1000, skill=2003, hits=1)),
       (5500, fr.skill_damage(ME, MOB, 1000, skill=2002, hits=1)), (5500, struct.pack("<HHI", rrf.P_COOLDOWN, 2002, 3000))]
_c = combat_of(fr.build(ME, _ev)[0])
_rot = stats.rotation(_c, (0, 6000))
_got = {k: _rot[k] for k in stats.ROT_PARTS} if _rot else None
check(_got == dict(cast=500, delay=800, cooldown=2400, anim=100, fixed=0, transform=0, ping=0, lag=0, proc=0, early=0,
                  free=700)
      and _rot["main"] == "cooldown" and _rot["n"] == 4 and _rot["order"][0] == "cooldown",
      "gargalos: conjuração, pós-conjuração, a recarga que segurou a 2ª Alvorada, a animação da ASPD e o tempo livre "
      "-> %s" % ((_got, _rot and _rot["main"]),))
# esperas que correm juntas: a pós-conjuração (500 ms) acaba antes da recarga (900 ms); quem segurou foi a recarga,
# que leva o tempo de espera inteiro
_ev = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (0, fr.hp(100, 53))]
for _ta in (1000, 1950, 2900):
    _ev += [(_ta, fr.skill_damage(ME, MOB, 1000, skill=2031, hits=1)),
            (_ta, fr.status(ME, meter.POSTDELAY_EFST, True, total=500, left=500)),
            (_ta, struct.pack("<HHI", rrf.P_COOLDOWN, 2031, 900))]
_c = combat_of(fr.build(ME, _ev)[0])
_rot = stats.rotation(_c, (0, 4000))
check(_rot is not None and (_rot["cooldown"], _rot["delay"], _rot["anim"], _rot["free"]) == (1800, 0, 0, 100),
      "gargalos: a pós-conjuração corre junto com a recarga; a recarga, que acaba por último, leva a espera inteira "
      "-> %s" % ((_rot and {k: _rot[k] for k in stats.ROT_PARTS}),))
# animação da skill: depois de cada skill a espera fica colada no mesmo piso (800 e 400 ms) e leva a espera inteira
# (a da ASPD, 100 ms, acaba antes); os 100 ms que passaram dela uma vez são tempo livre
_ev = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (0, fr.hp(100, 53))]
_t = 1000
for i in range(10):
    _ev += [(_t, fr.skill_damage(ME, MOB, 1000, skill=2011, hits=1))]
    _t += 800 + (100 if i == 5 else 0)                  # 100 de animação + 700 fixos; uma vez, 100 ms a mais
    _ev += [(_t, fr.skill_damage(ME, MOB, 1000, skill=2012, hits=1))]
    _t += 400
_c = combat_of(fr.build(ME, _ev)[0])
_rot = stats.rotation(_c, (0, _t + 1000))
check(_rot is not None and _rot["fixed"] == 10 * 800 + 9 * 400 and _rot["free"] == 100 and _rot["anim"] == 0
      and _rot["main"] == "fixed",
      "gargalos: a animação de cada skill (800 e 400 ms, as esperas coladas no piso) e os 100 ms que passaram dela "
      "uma vez -> %s"
      % ((_rot and {k: _rot[k] for k in stats.ROT_PARTS}),))
# FPS pelo contador de quadros de cada registro; buraco sem pacote com o jogo parado = travada, desenhando = silêncio
_k = rrf.Keys(2026, 10, 22, 23, 16, 53)
_rd = rrf.StreamReader(_k, set())
_recs = [(t // 10, t) for t in range(0, 5000, 50)] + [(497, 5600)] + [(497 + (t - 5600) // 10, t) for t in range(5650, 8000, 50)]
_recs += [(732 + 65, 8600)] + [(797 + (t - 8600) // 10, t) for t in range(8650, 12000, 50)]
_rd.feed(b"".join(struct.pack("<iiH", rid, t, 4) + bytes(4) for rid, t in _recs))
_fs = stats.frame_stats(_rd.frames, _rd.stalls, (0, 12000))
check(_fs is not None and 90 <= _fs["fps"] <= 100 and _fs["freezes"] == 1 and _fs["worst"] == 650
      and _fs["fps_min"] < 50 and _rd.stalls == [(4950, 5600)],
      "FPS: 100 por segundo fora da travada, uma travada de 0,65 s (o jogo parou) e um silêncio de 0,6 s com o jogo desenhando "
      "(não conta) -> %s %s" % (_fs, _rd.stalls))
# travada com pacotes chegando no meio (teste25): um registro a cada 30 ms, mas de 2,0 a 2,7 s o jogo desenha um quadro
# a cada 70 ms (14 FPS). Pela regra antiga (100 ms sem registro) não havia travada nenhuma
_rd = rrf.StreamReader(_k, set())
_recs = [(t // 10, t) for t in range(0, 2000, 30)] + [(200 + (t - 2000) // 70, t) for t in range(2000, 2700, 30)]
_recs += [(210 + (t - 2700) // 10, t) for t in range(2700, 5000, 30)]
_rd.feed(b"".join(struct.pack("<iiH", rid, t, 4) + bytes(4) for rid, t in _recs))
_fs = stats.frame_stats(_rd.frames, _rd.stalls, (0, 5000))
check(_rd.stalls == [(2000, 2700)] and _fs is not None and _fs["freezes"] == 1 and _fs["worst"] == 700,
      "travada com pacotes no meio: 0,7 s a 14 FPS contam como uma travada -> %s %s" % (_rd.stalls, _fs))
# lag e processamento: um golpe que chegou 300 ms depois do normal (o relógio do servidor no pacote diz quando ele
# aconteceu lá); com o jogo desenhando é lag da rede, com o jogo travado é processamento
_ev = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (0, fr.hp(100, 53))]
for _k in range(8):
    _ta = 1000 + 1000 * _k + (300 if _k == 4 else 0)
    _tick = 900000 + 1000 + 1000 * _k - 50
    _ev.append((_ta, struct.pack("<HHIIIiiihhB", rrf.P_SKILL, 2021, ME, MOB, _tick, 0, 0, 1000, 5, 1, 8)))
_c = combat_of(fr.build(ME, _ev)[0])
_lag = stats.rotation(_c, (0, 9000))
_proc = stats.rotation(_c, (0, 9000), stalls=[(5000, 5300)])
_pick = lambda r: r and {k: r[k] for k in ("anim", "fixed", "lag", "proc", "free")}  # noqa: E731
check(_pick(_lag) == dict(anim=700, fixed=0, lag=300, proc=0, free=6000)
      and _pick(_proc) == dict(anim=700, fixed=0, lag=0, proc=300, free=6000) and abs(_lag["rate"] - 1.0) < 1e-9,
      "gargalos: golpe atrasado 300 ms vira lag com o jogo desenhando e processamento com o jogo travado; esperas que "
      "variam não são animação; 7 esperas em 7 s -> %s / %s" % (_pick(_lag), _pick(_proc)))
_side = testes.sides(dict(rot=dict(_rot), frames=_fs), dict(rot=None))
_named = {r["name"]: r for r in _side if r.get("kind") != "head"}
check(any(r.get("kind") == "head" and r["name"].startswith("Gargalos") and r["name"].endswith("A: animação")
          for r in _side)
      and _named["Animação da skill"]["better"] == "low"
      and _named["Travadas do jogo (0,3 s ou mais)"]["a_txt"] == "1",
      "testes lado a lado: a seção de gargalos com o que mais segura -> %s"
      % [r["name"] for r in _side if r.get("kind") == "head"])
# skill sem conjuração que o servidor segurou (a janela de combo do Punho do Dragão): o "começou" chega em 1000 e o
# uso só em 1398. É uma ação só, no uso; a de 2500, com o uso 3 ms depois, é outra
_ev = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (0, fr.hp(100, 53)),
       (1000, fr.cast(ME, MOB, 5250, 0)), (1398, fr.skill_use(ME, MOB, 5250)),
       (1398, fr.skill_damage(ME, MOB, 1000, skill=5250, hits=3)),
       (2500, fr.cast(ME, MOB, 5250, 0)), (2503, fr.skill_use(ME, MOB, 5250)),
       (2503, fr.skill_damage(ME, MOB, 1000, skill=5250, hits=3))]
_c = combat_of(fr.build(ME, _ev)[0])
_acts = stats.actions(_c, 0, 4000)
check([(a, f) for a, f, _s in _acts] == [(1398, 1398), (2500, 2500)],
      "gargalos: skill que o servidor segurou até a janela de combo acabar conta uma vez, no uso -> %s" % (_acts,))
# limpar todos os testes: apaga tudo e devolve as chaves (o salvamento automático não traz de volta)
with tempfile.TemporaryDirectory() as _tmp:
    _st = testes.Store(os.path.join(_tmp, "testes.json"))
    _st.add(dict(id="a", key="r.rrf|1", char="X", saved_at=1))
    _st.add(dict(id="b", key="r.rrf|2", char="X", saved_at=2))
    _keys = _st.clear()
    check(_keys == {"r.rrf|1", "r.rrf|2"} and _st.records == [] and testes.Store(_st.path).records == [],
          "testes: limpar todos apaga do arquivo e devolve as chaves -> %s" % (_keys,))
# combos: 6 voltas Estigma → Toque → Fogueira (0,83 s, 0,44 s, 0,68 s; uma volta 0,5 s mais lenta, com a Fogueira
# recusada por estar fora de ordem) e 4 com o Punho do Dragão no meio; a volta começa no Estigma
_EST, _TOQ, _FOG, _PUN = 5245, 5250, 5252, 2326
_ev = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (0, fr.hp(100, 53))]
_t = 1000
for _i in range(6):
    _late = 500 if _i == 2 else 0
    _ev += [(_t, fr.skill_damage(ME, MOB, 1000, skill=_EST, hits=1)),
            (_t + 830, fr.skill_damage(ME, MOB, 1000, skill=_TOQ, hits=1)),
            (_t + 1270 + _late, fr.skill_damage(ME, MOB, 5000, skill=_FOG, hits=1))]
    if _late:
        _ev.append((_t + 1300, struct.pack("<HHIIBB", rrf.P_SKILL_FAIL, _FOG, 0, 0, 0, rrf.FAIL_TARGET)))
    _t += 1950 + _late
for _i in range(4):
    _ev += [(_t, fr.skill_damage(ME, MOB, 1000, skill=_EST, hits=1)),
            (_t + 830, fr.skill_damage(ME, MOB, 10, skill=_PUN, hits=1)),
            (_t + 1230, fr.skill_damage(ME, MOB, 1000, skill=_TOQ, hits=1)),
            (_t + 1830, fr.skill_damage(ME, MOB, 5000, skill=_FOG, hits=1))]
    _t += 2410
_ev.append((_t, fr.skill_damage(ME, MOB, 1000, skill=_EST, hits=1)))
_c = combat_of(fr.build(ME, _ev)[0])
_g = stats.gargalos(_c, (0, _t + 500))
_k = _g and _g["combos"]
_s0 = _k and _k[0]["steps"]
check(_k and len(_k) == 2 and (_k[0]["rounds"], _k[0]["ms"], _k[0]["wrong"]) == (6, 1950, 1)
      and (_k[1]["rounds"], _k[1]["ms"], len(_k[1]["steps"])) == (4, 2410, 4)
      and [(s["ms"], s["hold"], s["macro"]) for s in _s0][:1] == [(830, "fixed", 860)] and len(_s0) == 3
      and _g["wrong"] == dict(n=1, after_lost=0, lost=500),
      "combos: Estigma → Toque → Fogueira (6 voltas de 1,95 s, uma com a Fogueira fora de ordem) e a variante com o "
      "Punho (4 voltas de 2,41 s); o 1º passo é a animação do Estigma e a macro espera 0,86 s -> %s / %s"
      % ([(x["name"], x["rounds"], x["ms"], x["wrong"]) for x in _k or ()], _g and _g["wrong"]))
# Mestre Celestial: abertura Constelação → Explosão Galáctica e depois Chute Meia-Lua e Alvorada em qualquer ordem
check(stats._squeeze((1, 2, 3, 4, 4, 3, 4, 4, 3, 4)) == (("one", 1), ("one", 2), ("mix", 3, 4))
      and stats._squeeze((5, 6, 7)) == (("one", 5), ("one", 6), ("one", 7))
      and stats._squeeze((5, 5, 6, 7)) == (("rep", 5, 2), ("one", 6), ("one", 7))
      and stats._squeeze((1, 2, 2)) == (("one", 1), ("rep", 2, 2)),
      "combos: o spam de duas skills em qualquer ordem vira um passo só (Chute Meia-Lua ↔ Alvorada)")
_ev = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (0, fr.hp(100, 53))]
_t = 1000
for _i in range(4):
    _seq = [3001, 3002] + [3003, 3004, 3004, 3003, 3004, 3004, 3003, 3004, 3003, 3004, 3004]
    for _s in _seq:                                     # cada golpe com a conjuração dele (72 ms), como no jogo
        _ev += [(_t, fr.cast(ME, MOB, _s, 72)), (_t + 72, fr.skill_damage(ME, MOB, 1000, skill=_s, hits=1))]
        _t += 300
    _t += 200
_ev += [(_t, fr.cast(ME, MOB, 3001, 72)), (_t + 72, fr.skill_damage(ME, MOB, 1000, skill=3001, hits=1))]
_c = combat_of(fr.build(ME, _ev)[0])
_k = stats.gargalos(_c, (0, _t + 500))["combos"]
check(_k and len(_k) == 3 and _k[0]["rounds"] == 4 and _k[0]["name"].count("→") == 2 and "↔" in _k[0]["name"]
      and (_k[1]["rounds"], _k[2]["rounds"]) == (8, 4) and _k[1]["name"].endswith("×2")
      and not _k[2]["name"].endswith("×2"),
      "combos: a volta do Mestre Celestial começa na Constelação, o spam de Chute e Alvorada é um passo e dentro dele "
      "contam as unidades (8 com duas Alvoradas, 4 com uma) -> %s"
      % [(x["name"], x["rounds"]) for x in _k or ()])
# transformado (o piano da Carta Jitterbug): a espera vai para "transformado", o combo deixa essas voltas de fora e a
# conta separa ações e dano por segundo dentro e fora
_tf = next(iter(stats.TRANSFORM_EFST))
_ev = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (0, fr.hp(100, 53))]
_t = 1000
for _i in range(12):
    if _i == 8:
        _ev.append((_t - 100, fr.status(ME, _tf, True, total=9999, left=9999)))
    _ev.append((_t, fr.skill_damage(ME, MOB, 1000, skill=4001 + _i % 2, hits=1)))
    _t += 2600 if _i in (8, 9) else 500
_ev.append((_t - 2000 - 100, fr.status(ME, _tf, False)))
_c = combat_of(fr.build(ME, _ev)[0])
_g = stats.gargalos(_c, (0, _t))
_x = _g and _g["transform"]
check(_g and _g["rot"]["transform"] == 2 * 2600 and _x and _x["n"] == 1 and _x["rate_in"] < _x["rate_out"],
      "transformado: as duas esperas de 2,6 s viram \"transformado\" e a conta separa dentro e fora -> %s / %s"
      % (_g and _g["rot"]["transform"], _x))
_ra = dict(rot=None, combos=[dict(name="Estigma → Toque", rounds=6, ms=1950, best=1900, dps=1e8,
                                  steps=[dict(name="Estigma → Toque", ms=830, best=812, macro=842, hold="fixed")])])
_side = testes.sides(_ra, dict(combos=[]))
_named = {r["name"]: r for r in _side if r.get("kind") != "head"}
check(any(r.get("kind") == "head" and r["name"] == "Combo: Estigma → Toque" for r in _side)
      and any(r["name"] == "Estigma → Toque" and r.get("a_txt") == "0,83 s · animação" for r in _side)
      and _named["Tempo por volta"]["a_txt"] == "1,95 s"
      and any(r.get("kind") == "head" and r["name"].startswith("Espera para a macro") for r in _side),
      "testes lado a lado: cada combo com as voltas, cada passo com o que segurou e a espera para a macro -> %s"
      % [(r["name"], r.get("a_txt")) for r in _side][-8:])
# testes de macro do Inquisidor (2026-11-24): voltas completas, o passo perdido e o dano que custou, a recusa logo
# depois de um golpe perdido, as esperas pela ASPD mais baixa (a ASPD cai de 180 para 176 na 4ª volta), o ping pelo
# Estigma (768 ms de animação + 50) e o aviso de macro mais rápida que o jogo. Toque → Fogueira = 768 x animação de
# ataque / 432 + 50; Fogueira → Estigma = 560. "ET": a Fogueira se perdeu; "E!": o Toque se perdeu e a Fogueira foi
# recusada; a última volta fica aberta (sem o Estigma seguinte) e conta por estar completa
_ev = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (0, fr.hp(200, 53))]
_t = 1000
for _i, _p in enumerate(["ETF"] * 5 + ["ET", "ETF", "E!", "ETF", "ETF"]):
    if _i == 3:
        _ev.append((_t - 300, fr.hp(240, 53)))
    _tt = _t + 818
    _tf = _tt + round(768.0 * (200 if _i < 3 else 240) / 432) + 50
    _ev.append((_t, fr.skill_damage(ME, MOB, 10, skill=_EST, hits=1)))
    if "T" in _p:
        _ev.append((_tt, fr.skill_damage(ME, MOB, 20, skill=_TOQ, hits=1)))
    if "F" in _p:
        _ev.append((_tf, fr.skill_damage(ME, MOB, 400, skill=_FOG, hits=1)))
    if "!" in _p:
        _ev.append((_tt, struct.pack("<HHIIBB", rrf.P_SKILL_FAIL, _FOG, 0, 0, 0, rrf.FAIL_TARGET)))
    _t = (_tf if "F" in _p else _tt) + 560
_c = combat_of(fr.build(ME, _ev)[0])
_g = stats.gargalos(_c, (0, _t))
_m = _g and _g["combos"] and _g["combos"][0]
_mac = _m and [s["macro"] for s in _m["steps"]]
check(_m and _m.get("main") and (_m["complete"], _m["counted"]) == (8, 10)
      and [n for _x, n in _m["missing"]] == [2, 1] and _m["missing"][0][0].startswith("Fogueira")
      and _m["lost"] == 820 and _mac == [848, 507, 590] and _m["floor"] == 818 + 477 + 560
      and _m["tight"] and _m["aspd"] == 176 and _g["ping"] == 50
      and _g["aspd"] == dict(first=180, last=176, low=176, high=180)
      and _g["wrong"] == dict(n=1, after_lost=1, lost=_g["wrong"]["lost"]),
      "combos: 8 de 10 voltas completas (Fogueira ×2, Toque ×1, 820 de dano perdido), esperas para a macro pela ASPD "
      "mais baixa (Toque → Fogueira 0,507 s, não 0,436), ping 50 ms, sem folga com golpes perdidos e a recusa depois "
      "do Toque perdido -> %s / %s / ping %s / %s"
      % (_m and {k: _m.get(k) for k in ("complete", "counted", "missing", "lost", "floor", "slack", "tight", "aspd")},
         _mac, _g and _g["ping"], _g and _g["wrong"]))
_ra = dict(rot=_g["rot"], combos=_g["combos"], wrong=_g["wrong"], ping=_g["ping"], aspd=_g["aspd"])
_rb = dict(rot=_g["rot"], combos=[], wrong=None, ping=48, aspd=dict(first=180, last=180, low=180, high=180))
_side = testes.sides(_ra, _rb)
_named = {r["name"]: r for r in _side if r.get("kind") not in ("head", "note")}
_notes = [r["name"] for r in _side if r.get("kind") == "note"]
_tones = [r.get("tone") for r in _side if r.get("kind") == "note"]
check(len(_notes) == 6 and "(A 176–180, B 180)" in _notes[0] and "(180 → 176)" in _notes[1]
      and _notes[2].startswith("Quanto tempo você perdeu com cada coisa") and _notes[3].startswith("Não atacou/não usou habilidade:")
      and _tones[2:4] == [None, "info"] and _notes[4].startswith("Teste A: golpes perdidos")
      and _notes[5].startswith("Em cada passo, ao lado do tempo")
      and _named["Não atacou/não usou habilidade"]["a_txt"] == "3,3 s perdidos · 19% de 16,8 s"
      and tuple(_named["Como estava o teste"]["a"][0][1:]) == ("176", "180 → 176")
      and [x[0] for x in _named["Como estava o teste"]["a"]] == ["ASPD", "FPS"]
      and _named["Como estava o teste"]["b"][0][1] == "180"
      and _named["Voltas completas"]["a_txt"] == "8 de 10 (80%)"
      and _named["Passos perdidos"]["a_txt"].endswith("×2 · Toque Intercessor ×1")
      and _named["Recusadas depois de um golpe perdido"]["a_txt"] == "1"
      and _named["Recusadas depois de um golpe perdido"]["b_txt"] == "0"
      and _named["Fora de ordem (o jogo recusou)"]["a_txt"] == "0"
      and "Ping estimado" not in _named and _named["Volta com essas esperas"]["a_txt"] == "1,95 s"
      and _named["Folga sobre o mínimo"]["a_txt"] == "+0%",
      "testes lado a lado: avisos de ASPD diferente e que mudou, o que é a porcentagem dos gargalos (com os segundos), "
      "voltas completas, passos perdidos, recusas depois de golpe perdido, ping, a volta com as esperas e os quadros "
      "de ASPD, ping e FPS de cada teste -> %s / %s"
      % (_notes, [(r["name"], r.get("a_txt"), r.get("b_txt")) for r in _side if r.get("kind") is None][-22:]))
# status de serviço (fora do combate) não aparecem entre os buffs do teste, nem nos testes salvos antes da mudança:
# o espaço a mais de memória do Portal e os bônus de drop e de XP (loja, recompensa, exclusivos)
_kinds = {e: meter.status_kind(e) for e in (252, 636, 1012, 1119, 1120)}
_old = dict(buffs=[dict(name=meter.status_name(1012), kind="Classe/outros", uptime=1.0),
                   dict(name=meter.status_name(252), kind="Consumível", uptime=1.0),
                   dict(name="Bênção", kind="Grupo/suporte", uptime=1.0)])
_bl = [r["name"] for r in testes.sides(_old, None) if r.get("kind") is None and r.get("a") == 1.0]
check(set(_kinds.values()) == {"Serviço"} and _bl == ["Bênção"],
      "buffs do teste: Al Warp Addslot, Cash Receiveitem e os bônus de XP/drop são serviço e saem da lista -> %s / %s"
      % (_kinds, _bl))
# teste sem dano: spam de Lex Aeterna no boneco (a animação de 0,62 s segura, com 210 ms de pós-conjuração e três
# tentativas antes da hora). Salvo sozinho quando acaba; enquanto continua, espera; dentro de uma luta com dano, não
_LEX, _DUM = 78, 4393
with tempfile.TemporaryDirectory() as _tmp:
    _st = testes.Store(os.path.join(_tmp, "testes.json"))
    _ev = [(0, fr.spawn(_DUM, "mob", 21077, "Dummy - Neutro")), (0, fr.hp(70, 53))]
    for _i in range(20):
        _ev += [(1000 + _i * 620, fr.skill_use(ME, _DUM, _LEX)),
                (1000 + _i * 620, fr.status(ME, meter.POSTDELAY_EFST, True, total=3000, left=210))]
        if _i % 7 == 3:
            # como nos replays de verdade: a tecla recusada logo depois do Lex (antes de o cliente saber dele)
            _ev.append((1000 + _i * 620 + 40, struct.pack("<HHIIBB", rrf.P_SKILL_FAIL, _LEX, 0, 0, 0, rrf.FAIL_DELAY)))
    _path = os.path.join(_tmp, "lex.rrf")
    with open(_path, "wb") as _f:
        _f.write(fr.build(ME, _ev, date=(2026, 11, 24, 19, 37, 0))[0])
    _rf = meter.ReplayFile(_path, 15000)
    _rf.poll()
    _seen = set()
    _live = (testes.auto_save(_st, _rf, _seen), testes.waiting(_st, _rf, _seen) is not None)
    _rf.combat.finished = True
    _n = testes.auto_save(_st, _rf, _seen)
    _rec = _st.records[0] if _st.records else {}
    _k = (_rec.get("combos") or [{}])[0]
    _rot = _rec.get("rot") or {}
    _side = testes.sides(_rec, dict(_rec, post=dict(_rec.get("post") or {}, real=60)))
    _heads = [r["name"] for r in _side if r.get("kind") == "head"]
    _named = {r["name"]: r for r in _side if r.get("kind") is None}
    check(_live == (0, True) and _n == 1 and _rec.get("kind") == "skills" and testes.title(_rec) == "Lex Aeterna (sem dano)"
          and _rec["damage"] == 0 and _k.get("name") == "Lex Aeterna" and _k.get("rounds") == 19 and not _k.get("main")
          and _k["steps"][0]["macro"] == 650 and _rot.get("fixed", 0) > 0.9 * _rot.get("total", 1)
          and _rec["blocked"] == 3 and "Dano" not in _heads
          and _named["Apertou antes da hora (o jogo recusou)"]["a_txt"] == "3"
          and "Dano por segundo nas voltas" not in _named
          and next(r for r in _side if r.get("name") == "Pós-conjuração")["b_txt"] == "60 ms"
          and next(r for r in _side if r.get("name") == "Lex Aeterna → Lex Aeterna")["a_txt"]
          == "0,62 s · animação · pós 0,21 s · ASPD 0,07 s",
          "teste sem dano: o spam de Lex Aeterna no boneco vira um teste quando acaba, com a animação de 0,62 s, a "
          "espera para a macro de 0,65 s, as tentativas antes da hora e sem a seção de dano -> %s"
          % ((_live, _n, testes.title(_rec) if _rec else None, _k.get("name"), _k.get("rounds"),
              _k.get("steps") and _k["steps"][0]["macro"], _rec.get("blocked"), _heads),))
    # Ressuscitar com 210 ms de pós-conjuração e a macro apertando sem parar: o cliente manda a tecla no meio da espera
    # e o servidor recusa (150 e 195 ms depois). Quem segura é a pós-conjuração, e o piso do passo (285 ms) acaba logo
    # depois dela: a pós fica com os 210 ms e a animação com os 75 que o jogo leva a mais (teste27; antes "apertou
    # cedo", e no teste25 "ida e volta", que a VPN mostrou não ser a rede); uma espera com o jogo a 13 FPS (num teste a
    # ~100) é processamento
    _ev = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (0, fr.hp(70, 53))]
    for _i in range(25):
        _ta = 1000 + _i * 285
        _ev += [(_ta, fr.cast(ME, MOB, 54, 0)), (_ta, fr.skill_damage(ME, MOB, 400, skill=54, hits=1)),
                (_ta, fr.status(ME, meter.POSTDELAY_EFST, True, total=3000, left=210)),
                (_ta + 150, struct.pack("<HHIIBB", rrf.P_SKILL_FAIL, 54, 0, 0, 0, rrf.FAIL_DELAY)),
                (_ta + 195, struct.pack("<HHIIBB", rrf.P_SKILL_FAIL, 54, 0, 0, 0, rrf.FAIL_DELAY))]
    _c = combat_of(fr.build(ME, _ev)[0])
    _rot = stats.rotation(_c, (0, 1000 + 25 * 285 + 500))
    check(_rot and (_rot["delay"], _rot["ping"], _rot["early"], _rot["fixed"], _rot["main"])
          == (24 * 210, 0, 0, 24 * 75, "delay"),
          "Ressuscitar com 210 ms de pós-conjuração e teclas recusadas no meio da espera: a pós-conjuração segura e o que "
          "o jogo leva a mais é a animação -> %s" % (_rot and {k: _rot[k] for k in stats.ROT_PARTS}),)
    # Ressonância (2026-11-26, Diva): instantânea, recarga de 150 ms, pós de 5 ms e a macro apertando sem parar; a
    # tecla chega ao servidor 145 ms depois da anterior e é recusada, e a aceita vem 205 a 245 ms depois. O piso das
    # esperas (205 ms) acaba logo depois da recarga: a recarga fica com os 150 ms, a animação com os 55 a mais, e o que
    # passa do piso é "apertou cedo". Sem Estigma, não há ping (pelas recusas, a VPN mostrou que não é a rede)
    _ev = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (0, fr.hp(90, 53))]
    _ta, _rests = 1000, []
    for _i in range(25):
        _ev += [(_ta, fr.cast(ME, MOB, 2414, 0)), (_ta, fr.skill_damage(ME, MOB, 500, skill=2414, hits=1)),
                (_ta, fr.status(ME, meter.POSTDELAY_EFST, True, total=500, left=5)),
                (_ta, struct.pack("<HHI", rrf.P_COOLDOWN, 2414, 150))]
        if _i < 24:
            _gap = (205, 215, 225, 235, 245)[_i % 5]
            _ev.append((_ta + 145, struct.pack("<HHIIBB", rrf.P_SKILL_FAIL, 2414, 0, 0, 0, rrf.FAIL_DELAY)))
            _rests.append(_gap - 150)
            _ta += _gap
    _c = combat_of(fr.build(ME, _ev)[0])
    _gar = stats.gargalos(_c, (0, _ta + 500)) or {}
    _rot = _gar.get("rot") or {}
    _step = ((_gar.get("combos") or [{}])[0].get("steps") or [{}])[0]
    check(_gar.get("ping") is None and (_rot.get("cooldown"), _rot.get("fixed"), _rot.get("ping"), _rot.get("early"))
          == (24 * 150, 24 * 55, 0, sum(r - 55 for r in _rests))
          and _rot.get("main") == "cooldown" and _step.get("hold") == "cooldown",
          "Ressonância com teclas recusadas em toda espera: a recarga segura, a animação fica com os 55 ms do piso depois "
          "dela, o resto é apertou cedo e não há ping -> ping %s %s passo %s" % (
              _gar.get("ping"), {k: _rot.get(k) for k in ("cooldown", "fixed", "ping", "early", "free")},
              _step.get("hold")))
    # os 4 grupos dos gargalos na comparação: na ordem do usuário, cada um com a soma das partes dele e, logo abaixo,
    # só as partes que não estão zeradas nos dois testes
    _side = testes.sides(dict(rot=dict(_rot)), dict(rot=None))
    _groups = [r for r in _side if r.get("group")]
    _names = [r.get("name") for r in _side]
    _sum = lambda keys: sum(_rot.get(k) or 0 for k in keys) / float(_rot["total"])  # noqa: E731
    _rules = [i for i, r in enumerate(_side) if r.get("kind") == "rule"]
    _total = next((r for r in _side if r.get("name") == "Total da sessão"), {})
    _groups = [g for g in _groups if g is not _total]
    check([g["name"] for g in _groups] == [t for t, _k in stats.ROT_GROUPS]
          and len(_rules) == len(stats.ROT_GROUPS) + 2
          and all(_side[i + 1].get("group") for i in _rules[:-1])
          and abs(sum(g["a"] for g in _groups) - 1.0) < 1e-9
          and _total.get("a_txt") == ("%.1f s" % (_rot["total"] / 1000.0)).replace(".", ",")
          and all((g.get("a_txt") or "").endswith(" de " + _total["a_txt"]) and " perdidos · " in g["a_txt"]
                  for g in _groups)
          and all(abs(g["a"] - _sum(k)) < 1e-9 for g, (_t, k) in zip(_groups, stats.ROT_GROUPS))
          and "Esperando recarga" in _names and "Animação da skill" in _names
          and "Conjurando" not in _names and "Ida e volta ao servidor (ping)" not in _names
          and _names.index("Animação da skill") > _names.index("Recargas e animações (já com a ASPD)")
          > _names.index("Gargalos do computador, rede ou jogo") > _names.index("Gargalos do personagem"),
          "gargalos em 4 grupos (personagem, computador/rede/jogo, recargas e animações, jogador), com as partes não "
          "zeradas embaixo de cada um e uma linha antes de cada grupo e depois do último -> %s"
          % [(r.get("name"), r.get("a_txt")) for r in _side if "a_txt" in r][:12])
    # sem o ping na aba (teste28, o usuário: "Se não há uma [forma] confiável de medir o ping é melhor omitir tudo"):
    # nem a linha, nem a nota, nem o quadro; e a nota dos gargalos diz que os 4 grupos somam o tempo todo
    _side = testes.sides(dict(rot=dict(_rot), ping=None), dict(rot=dict(_rot), ping=62))
    _notes = [r["name"] for r in _side if r.get("kind") == "note"]
    _box = [x[0] for x in testes._conditions(dict(rot=dict(_rot), ping=62), {})]
    check(not any(r.get("name") == "Ping estimado" for r in _side) and not any("ping" in n for n in _notes)
          and _box == ["ASPD", "FPS"] and any("Os 4 grupos somam a sessão inteira (100%)" in n for n in _notes),
          "sem ping na aba Testes (linha, nota e quadro) e a nota das somas dos grupos -> %s / %s" % (_notes, _box))
    # sem Estigma não há ping, nem com recusas de outra skill no meio das esperas (a macro com duas skills)
    _ev = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (0, fr.hp(90, 53))]
    _ta = 1000
    for _i in range(20):
        _ev += [(_ta, fr.cast(ME, MOB, 2414, 0)), (_ta, fr.skill_damage(ME, MOB, 500, skill=2414, hits=1)),
                (_ta, struct.pack("<HHI", rrf.P_COOLDOWN, 2414, 150)),
                (_ta + 145, struct.pack("<HHIIBB", rrf.P_SKILL_FAIL, 2416, 0, 0, 0, rrf.FAIL_DELAY))]
        _ta += 170
    _c = combat_of(fr.build(ME, _ev)[0])
    _gar = stats.gargalos(_c, (0, _ta + 500)) or {}
    check(_gar.get("rot") is not None and _gar.get("ping") is None,
          "ping: recusas de outra skill no meio das esperas não medem a ida e volta -> %s" % _gar.get("ping"))
    # uso sem o "começou a conjurar": a Ressonância a cada 200 ms, uma com conjuração e a outra só com golpe, recarga e
    # pós. Cada recarga é um uso (antes o golpe sem conjuração caía dentro do uso anterior e a volta parecia de 0,4 s);
    # numa travada, a conjuração chega no começo e a recarga 500 ms depois: um uso só
    _ev = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (0, fr.hp(90, 53))]
    _ta = 1000
    for _i in range(12):
        if _i % 2 == 0:
            _ev.append((_ta, fr.cast(ME, MOB, 2414, 0)))
        _ev += [(_ta + 4, fr.skill_damage(ME, MOB, 500, skill=2414, hits=1)),
                (_ta + 4, struct.pack("<HHI", rrf.P_COOLDOWN, 2414, 150))]
        _ta += 200
    _ev += [(_ta, fr.cast(ME, MOB, 2414, 0)), (_ta + 500, fr.skill_damage(ME, MOB, 500, skill=2414, hits=1)),
            (_ta + 500, struct.pack("<HHI", rrf.P_COOLDOWN, 2414, 150))]
    _c = combat_of(fr.build(ME, _ev)[0])
    _acts = stats.actions(_c, 0, _ta + 1000)
    check(len(_acts) == 13 and [a for a, _f, _s in _acts][:3] == [1000, 1204, 1400],
          "cada recarga é um uso, com ou sem o pacote de conjuração, e a da travada fica com a conjuração dela -> %s"
          % [a for a, _f, _s in _acts])
    # pacotes amontoados (ping alto): esperas de 30 ms numa skill de recarga de 150 ms não existem no servidor; o
    # teste avisa
    _ev = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (0, fr.hp(90, 53))]
    _ta = 1000
    for _g in [200, 30, 370, 200, 30, 370, 200, 30, 370, 200, 200, 200]:
        _ev += [(_ta, fr.cast(ME, MOB, 2414, 0)), (_ta + 3, fr.skill_damage(ME, MOB, 500, skill=2414, hits=1)),
                (_ta + 3, struct.pack("<HHI", rrf.P_COOLDOWN, 2414, 150))]
        _ta += _g
    _c = combat_of(fr.build(ME, _ev)[0])
    _gar = stats.gargalos(_c, (0, _ta + 500)) or {}
    _side = testes.sides(dict(rot=_gar.get("rot"), jitter=_gar.get("jitter")), dict(rot=None))
    check(_gar.get("jitter") == 3 and any("pacotes chegaram amontoados" in (r.get("name") or "") for r in _side),
          "pacotes amontoados: 3 esperas de 30 ms com recarga de 150 ms e o aviso -> %s" % _gar.get("jitter"))
    # uma espera com o jogo a 10 FPS (o resto do teste a ~100), sem chegar a congelar: o tempo parado dela é
    # processamento, não "não atacou"
    # (esperas variadas, como à mão: sem animação fixa; a ASPD pede 0,1 s e o resto é parado)
    _gaps = [500, 650, 800, 950, 550, 700, 850, 1000, 600, 750, 900, 1050]
    _ts = [1000]
    for _g in _gaps:
        _ts.append(_ts[-1] + _g)
    _ev = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (0, fr.hp(100, 53))]
    for _ta in _ts:
        _ev += [(_ta, fr.cast(ME, MOB, 6101, 0)), (_ta, fr.skill_damage(ME, MOB, 100, skill=6101))]
    _c = combat_of(fr.build(ME, _ev)[0])
    _fr, _n = [], 0
    for _t in range(0, 11000, 100):
        _fr.append((_t, _n))
        _n += 1 if 4000 <= _t < 4500 else 10      # a espera de 3,90 a 4,45 s a 10 FPS
    _rot = (stats.gargalos(_c, (0, 11000), None, _fr) or {}).get("rot") or {}
    check((_rot.get("proc"), _rot.get("free"), _rot.get("anim")) == (450, 9300 - 1200 - 450, 12 * 100),
          "espera com o jogo a 10 FPS: o tempo parado vai para processamento -> %s"
          % ({k: _rot.get(k) for k in ("anim", "proc", "free")},))
    # animação fixa ou que encurta com a ASPD, pelos dois testes: o Lex (0,622 s com ASPD 191 e 0,618 s com 193) não
    # muda; o Toque → Fogueira (0,473 s com 176 e 0,411 s com 180, ping 50 e 46) encurta; ASPD parecida ou passo que
    # não é a animação: sem resposta
    _la, _lb = dict(hold="fixed", floor=622, aspd=191), dict(hold="fixed", floor=618, aspd=193)
    _ta, _tb = dict(hold="fixed", floor=473, aspd=176), dict(hold="fixed", floor=411, aspd=180)
    check(testes._scaling(_la, _lb, None, None) == "fixed" and testes._scaling(_ta, _tb, 50, 46) == "follows"
          and testes._scaling(_ta, dict(_tb, aspd=176.5), 50, 46) is None
          and testes._scaling(dict(_ta, hold="delay"), _tb, 50, 46) is None,
          "animação fixa (Lex, Estigma) ou que encurta com a ASPD (Toque), comparando dois testes com ASPD diferente")
    # Lex Aeterna dentro de uma luta com dano: já está no teste da luta, não vira outro
    _ev = [(0, fr.spawn(_DUM, "mob", 21077, "Dummy - Neutro"))]
    for _i in range(20):
        _ev += [(1000 + _i * 620, fr.skill_use(ME, _DUM, _LEX)),
                (1300 + _i * 620, fr.skill_damage(ME, _DUM, 1000))]
    _path = os.path.join(_tmp, "lex_luta.rrf")
    with open(_path, "wb") as _f:
        _f.write(fr.build(ME, _ev, date=(2026, 11, 24, 19, 40, 0))[0])
    _rf = meter.ReplayFile(_path, 15000)
    _rf.poll()
    _rf.combat.finished = True
    _n = testes.auto_save(_st, _rf, set())
    check(_n == 1 and _st.records[0].get("kind") is None and _st.records[0]["damage"] == 20 * 1000,
          "Lex Aeterna dentro da luta com dano: só o teste da luta é salvo -> %s" % _n)
# a Fogueira perdida em quase todas as voltas: a volta mais repetida (Estigma → Toque) rende menos da metade da volta
# com a Fogueira, que é a completa (1 de 7); a volta sem ela não vira outro combo
_ev = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (0, fr.hp(200, 53))]
_t = 1000
for _i in range(7):
    _ev += [(_t, fr.skill_damage(ME, MOB, 10, skill=_EST, hits=1)),
            (_t + 818, fr.skill_damage(ME, MOB, 20, skill=_TOQ, hits=1))]
    if _i == 2:
        _ev.append((_t + 818 + 406, fr.skill_damage(ME, MOB, 400, skill=_FOG, hits=1)))
    _t += 818 + (406 + 560 if _i == 2 else 480)
_ev.append((_t, fr.skill_damage(ME, MOB, 10, skill=_EST, hits=1)))
_c = combat_of(fr.build(ME, _ev)[0])
_k = stats.gargalos(_c, (0, _t + 500))["combos"]
check(len(_k) == 1 and _k[0]["name"].count("→") == 2 and (_k[0]["complete"], _k[0]["counted"]) == (1, 7)
      and _k[0]["missing"][0][1] == 6 and _k[0]["lost"] == 6 * 400 and _k[0]["floor"] is None
      and [s["macro"] for s in _k[0]["steps"]] == [848, None, None] and not _k[0]["tight"],
      "combos: com a Fogueira perdida em 6 de 7 voltas, a volta completa é a com ela (1 de 7) e as esperas sem "
      "medidas suficientes ficam sem conta -> %s"
      % [(x["name"], x.get("complete"), x.get("counted"), x.get("missing"), x.get("floor")) for x in _k])
# o passo que falta porque estava em recarga (5 s) não é perda: a volta é outra
_ev = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (0, fr.hp(200, 53))]
_t = 1000
_ready = 0
for _i in range(10):
    _ev += [(_t, fr.skill_damage(ME, MOB, 10, skill=6001, hits=1)),
            (_t + 500, fr.skill_damage(ME, MOB, 10, skill=6002, hits=1))]
    if _t + 1000 >= _ready:
        _ev += [(_t + 1000, fr.skill_damage(ME, MOB, 100, skill=6003, hits=1)),
                (_t + 1000, struct.pack("<HHI", rrf.P_COOLDOWN, 6003, 5000))]
        _ready = _t + 6000
    _t += 1500
_ev.append((_t, fr.skill_damage(ME, MOB, 10, skill=6001, hits=1)))
_c = combat_of(fr.build(ME, _ev)[0])
_k = stats.gargalos(_c, (0, _t + 500))["combos"]
check(_k and _k[0].get("main") and _k[0]["counted"] == _k[0]["complete"] == 3 and _k[0]["missing"] == [],
      "combos: a skill em recarga que ficou de fora da volta não conta como passo perdido -> %s"
      % [(x["name"], x.get("complete"), x.get("counted"), x.get("missing")) for x in _k or ()])

# --- bateria no boneco de 2026-11-26 (Mestre Celestial, Cardeal, Diva) ---------------------------------------------
# a Explosão Galáctica chega num pacote de uso e bate em ondas por 4,2 s (às vezes com 1,2 s entre duas): cada onda
# depois de 0,6 s virava uma ação, e a aba Testes inventava passos. Dois usos 5 s um do outro são duas ações. O Punho
# do Dragão que chega só como golpe (sem pacote), 3 s depois de um com pacote, continua sendo outro uso. O golpe que
# chega 1 ms antes do fim da conjuração (81 ms) é dela, e não mais uma ação
_EXP, _PUNHO, _ALV, _CHU, _CONST = 5473, 2326, 5470, 5469, 5471
_ev = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (0, fr.hp(200, 53))]
for _u in (1000, 6000):
    _ev.append((_u, fr.skill_use(ME, ME, _EXP)))
    for _w in (0, 300, 600, 900, 2100, 2400, 2700, 3000, 3300, 3600, 3900, 4200):
        _ev.append((_u + _w, fr.skill_damage(ME, MOB, 1000, skill=_EXP, hits=1)))
_ev += [(12000, fr.skill_use(ME, MOB, _PUNHO)), (12000, fr.skill_damage(ME, MOB, 500, skill=_PUNHO, hits=1)),
        (15000, fr.skill_damage(ME, MOB, 500, skill=_PUNHO, hits=1)),
        (18000, fr.cast(ME, MOB, _ALV, 81)), (18080, fr.skill_damage(ME, MOB, 700, skill=_ALV, hits=1))]
_c = combat_of(fr.build(ME, _ev)[0])
_acts = [(a, s) for a, _f, s in stats.actions(_c, 0, 20000)]
check(_acts == [(1000, _EXP), (6000, _EXP), (12000, _PUNHO), (15000, _PUNHO), (18000, _ALV)],
      "ações: as ondas da Explosão Galáctica são do mesmo uso, o Punho sem pacote é outro uso e o golpe 1 ms antes do "
      "fim da conjuração é dela -> %s" % _acts)
# 1 Chute Meia-Lua para 2 Alvoradas, com algumas voltas de uma Alvorada só e a Constelação no meio de duas: a volta
# começa no Chute (antes as voltas de uma Alvorada tinham outra forma, a Alvorada cobria mais e a volta virava
# "Alvorada → Chute Meia-Lua", 14 de 26, com Chutes "perdidos"). Cada skill com a conjuração de 81 ms, como no jogo
def _cast_hit(t, sk, dmg):
    return [(t, fr.cast(ME, MOB, sk, 81)), (t + 81, fr.skill_damage(ME, MOB, dmg, skill=sk, hits=1))]


_ev = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (0, fr.hp(200, 53))]
_t = 1000
for _i in range(14):
    _ev += _cast_hit(_t, _CHU, 300) + _cast_hit(_t + 330, _ALV, 200)
    _t += 330
    if _i not in (4, 9):
        _ev += _cast_hit(_t + 420, _ALV, 200)
        _t += 420
    if _i in (6, 12):
        _ev += _cast_hit(_t + 330, _CONST, 50)
        _t += 330
    _t += 330
_ev += _cast_hit(_t, _CHU, 300)
_c = combat_of(fr.build(ME, _ev)[0])
_k = stats.gargalos(_c, (0, _t + 500))["combos"]
check(_k and _k[0]["name"] == "%s → %s ×2" % (meter.skill_name(_CHU), meter.skill_name(_ALV))
      and (_k[0]["complete"], _k[0]["counted"]) == (14, 14),
      "combos: no spam de 1 Chute Meia-Lua para 2 Alvoradas, com voltas de uma Alvorada só, a volta começa no Chute "
      "-> %s" % [(x["name"], x.get("complete"), x.get("counted")) for x in _k or ()])
# pós-conjuração com mais de 100% de redução: o servidor manda -90 ms; lido sem sinal eram 4.294.967.206 ms, e a pós
# segurava 100% do tempo. O teste salvo antes disso mostra "instantânea", e o passo dele não mostra a pós
_NEG = (-90) & 0xFFFFFFFF
_ev = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (0, fr.hp(200, 53))]
for _i in range(6):
    _ev += [(1000 + 230 * _i, fr.skill_damage(ME, MOB, 437, skill=54, hits=1)),
            (1001 + 230 * _i, fr.status(ME, meter.POSTDELAY_EFST, True, total=_NEG, left=_NEG))]
_c = combat_of(fr.build(ME, _ev)[0])
_pd = stats.post_delay(_c, (0, 3000))
_old = dict(post=dict(base=4294967206, real=4294967206, cut=0.0, n=41),
            combos=[dict(name="Ressuscitar", rounds=37, ms=241, total=9265, best=208,
                         steps=[dict(name="Ressuscitar → Ressuscitar", n=37, ms=241, best=208, hold="delay",
                                     post=4294967211, amo=70)])])
_side = testes.sides(dict(post=_pd), _old)
_named = {}
for _r in _side:                       # o passo aparece no combo e de novo na espera para a macro: vale o do combo
    if not _r.get("kind"):
        _named.setdefault(_r["name"], _r)
check(_pd is not None and _pd["real"] == 0 and _pd["cut"] == 1.0
      and _named["Pós-conjuração"]["a_txt"] == _named["Pós-conjuração"]["b_txt"] == "instantânea"
      and _named["Redução da pós-conjuração"]["b_txt"] == "100%"
      and _named["Ressuscitar → Ressuscitar"]["b_txt"] == "0,24 s · pós-conjuração · ASPD 0,07 s",
      "pós-conjuração negativa (mais de 100%% de redução) é zero, também nos testes salvos antes -> %s / %s / %s" % (
          _pd, _named["Pós-conjuração"].get("b_txt"), _named["Ressuscitar → Ressuscitar"].get("b_txt")))
# passos perdidos com a mesma skill em dois passos da volta: uma vez só, somados; dano perdido pequeno não é "0%"
_side = testes.sides(dict(combos=[dict(name="X", rounds=3, ms=1000, total=3000, best=900, complete=1, counted=4,
                                       missing=[["Alvorada", 1], ["Explosão Galáctica", 1], ["Alvorada", 2]],
                                       lost=5531116, lost_share=0.0007, steps=[])]), None)
_named = {r["name"]: r for r in _side if not r.get("kind")}
check(_named["Passos perdidos"]["a_txt"] == "Alvorada ×3 · Explosão Galáctica ×1"
      and _named["Dano perdido"]["a_txt"].endswith("(<1%)"),
      "passos perdidos somados por skill e dano perdido pequeno como <1%% -> %s / %s" % (
          _named["Passos perdidos"]["a_txt"], _named["Dano perdido"]["a_txt"]))
# status sem nome no rAthena: o efeito da Constelação (1404) e da Explosão Galáctica (1406) no Mestre Celestial tem o
# nome da skill; a flecha equipada (CLIENT_ONLY_EQUIP_ARROW, 695) é de sistema e sai dos buffs
check(meter.status_name(1404) == meter.skill_name(_CONST) and meter.status_name(1406) == meter.skill_name(_EXP)
      and meter.status_kind(695) == "Sistema",
      "status 1404/1406 com o nome da skill e a flecha equipada como sistema -> %s / %s / %s" % (
          meter.status_name(1404), meter.status_name(1406), meter.status_kind(695)))
# a explosão do Arranjo Musical: a Fúria Estridente num alvo marcado chega em dois pacotes no mesmo instante, os dois
# com o número da Fúria; o do tipo "em área" é a explosão (a marca sai depois deles). Sem marca, a Fúria vem só do tipo
# "skill". A explosão é do Arranjo Musical e não vira mais uma ação dele
_ev = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (0, fr.hp(200, 53)),
       (1000, fr.skill_use(ME, MOB, meter.BLEND_SKILL)),
       (1000, fr.status(MOB, meter.BLEND_EFST, True, total=10000, left=10000)),
       (1700, fr.skill_use(ME, MOB, meter.FURY_SKILL)),
       (1700, fr.skill_damage(ME, MOB, 2000, skill=meter.FURY_SKILL, hits=1, action=rrf.DMG_SINGLE)),
       (1700, fr.skill_damage(ME, MOB, 2100, skill=meter.FURY_SKILL, hits=1, action=rrf.DMG_SPLASH)),
       (1700, fr.status(MOB, meter.BLEND_EFST, False)),
       (3000, fr.skill_use(ME, MOB, meter.FURY_SKILL)),
       (3000, fr.skill_damage(ME, MOB, 1900, skill=meter.FURY_SKILL, hits=1, action=rrf.DMG_SINGLE))]
_c = combat_of(fr.build(ME, _ev)[0])
_by = collections.defaultdict(list)
for _h in _c.hits:
    if _h.out:
        _by[_h.skill].append(_h.dmg)
_acts = [(a, s) for a, _f, s in stats.actions(_c, 0, 4000)]
check(_by[meter.FURY_SKILL] == [2000, 1900] and _by[meter.BLEND_SKILL] == [2100]
      and _acts == [(1000, meter.BLEND_SKILL), (1700, meter.FURY_SKILL), (3000, meter.FURY_SKILL)],
      "Arranjo Musical: a explosão (o pacote em área da Fúria Estridente com o alvo marcado) é dele e não é uma ação "
      "-> %s / %s" % (dict(_by), _acts))
# testes curtos: a luta de 3,1 s contra o boneco com 13 Ressuscitar é salva (o usuário: "Pode salvar testes curtos se
# tiver um número razoável de ações"); a de 3 s com 4 golpes, não
with tempfile.TemporaryDirectory() as _tmp:
    _st = testes.Store(os.path.join(_tmp, "testes.json"))
    for _name, _n, _gap in (("curto13.rrf", 13, 260), ("curto4.rrf", 4, 1000)):
        _ev = [(0, fr.spawn(MOB, "mob", 21086, "Dummy - Maldito"))]
        for _i in range(_n):
            _ev += [(1000 + _i * _gap, fr.cast(ME, MOB, 54, 0)),
                    (1000 + _i * _gap, fr.skill_damage(ME, MOB, 437, skill=54, hits=1))]
        _path = os.path.join(_tmp, _name)
        with open(_path, "wb") as _f:
            _f.write(fr.build(ME, _ev, date=(2026, 11, 26, 11, 19, 0))[0])
        _rf = meter.ReplayFile(_path, 15000)
        _rf.poll()
        _rf.combat.finished = True
        testes.auto_save(_st, _rf, set())
    check([(r["replay"], r["hits"]) for r in _st.records] == [("curto13.rrf", 13)],
          "teste curto no boneco: salvo com 13 ações em 3,1 s, não com 4 golpes em 3 s -> %s"
          % [(r["replay"], r["hits"], r["combat_ms"]) for r in _st.records])

# --- a Transformação Grand Pere (o "piano" da Carta Jitterbug): nome, 5 s, Linha do tempo, Buffs e efeitos ---
# o jogo manda a transformação (ACTIVE_MONSTER_TRANSFORM, val1 = o monstro: Grand Pere) sem o tempo (9999) e o fim 5 s
# depois; o programa a escondia como status de sistema (sdad.rrf, 2026-11-24)
PB = 61500
_ev = [(0, fr.spawn(PB, "mob", BETEL, "Betelgeuse", boss=2))]
_ev += [(1000 + i * 500, fr.skill_damage(ME, PB, 1000000, skill=5470, hits=1)) for i in range(34)]
_ev += [(6000, fr.skill_damage(ME, PB, 60000000, skill=5474, hits=1)),            # Firmamento com o piano
        (15000, fr.skill_damage(ME, PB, 60000000, skill=5474, hits=1)),           # Firmamento sem
        (5000, fr.status(ME, meter.TRANSFORM_EFST, True, 9999, 9999, meter.PIANO_MOB)),
        (10000, fr.status(ME, meter.TRANSFORM_EFST, False)),
        (16000, fr.status(ME, meter.TRANSFORM_EFST, True, 9999, 9999, meter.PIANO_MOB))]   # ainda ativo no fim
_ev.sort(key=lambda e: e[0])
c_pi = combat_of(fr.build(ME, _ev, player="Aria")[0])
check(meter.status_kind(meter.TRANSFORM_EFST) == "Classe/outros" and meter.status_kind(621) == "Sistema"
      and c_pi.status_len.get((ME, meter.TRANSFORM_EFST, 5000)) == 5000
      and c_pi.status_label(ME, meter.TRANSFORM_EFST, 5000) == "Transformação Grand Pere"
      and meter.transform_name(1002) == "Transformação Poring"
      and meter.transform_tag(meter.PIANO_MOB) == "transformado em Grand Pere"
      and c_pi.transform_spans()[ME][0] == (5000, 10000, meter.PIANO_MOB),
      "Transformação Grand Pere: deixa de ser status de sistema, ganha o nome do monstro e os 5 s que o jogo não "
      "manda -> %s"
      % c_pi.transform_spans())
d_pi = tl.build(c_pi, PB)
lane_pi = next((l for l in d_pi["lanes"] if l["key"] == "tf%d" % ME), None)
tf_ev = [(e["t"], e["what"], e["detail"]) for e in d_pi["lane_events"] if e["kind"] == "transform"]
strong_pi = {e["t"]: e for e in d_pi["events"] if e["kind"] == "strong"}
hits_pi = [e["t"] for e in d_pi["hit_events"]() if e.get("tf")]
check(lane_pi is not None and lane_pi["name"] == "Grand Pere" and lane_pi["on"]
      and lane_pi.get("player")
      and lane_pi["items"][0] == (5000, 10000) and lane_pi["items"][1][0] == 16000
      and tf_ev[:2] == [(5000, "Transformação começou", "Grand Pere"),
                        (10000, "Transformação acabou", "durou 5,0 s")]
      and strong_pi[6000].get("tf") == meter.PIANO_MOB
      and strong_pi[6000]["detail"].endswith("· transformado em Grand Pere")
      and "tf" not in strong_pi[15000] and hits_pi and min(hits_pi) >= 5000
      and all(5000 <= t <= 10000 or t >= 16000 for t in hits_pi),
      "Linha do tempo: faixa \"Grand Pere\" (o nome curto que o usuário pediu) ligada, \"Transformação começou/acabou\" "
      "na lista, e os golpes dados transformado marcados "
      "(o Firmamento dos 6 s sim, o dos 15 s não) -> %s / %s" % (lane_pi and lane_pi["items"], tf_ev))
# a de outro jogador leva o nome dele; a que acaba numa morte diz só que acabou (o usuário: "Não diga que ela morreu")
QP = 61501
_ev = [(0, fr.spawn(PB, "mob", BETEL, "Betelgeuse", boss=2)), (0, fr.spawn(QP, "pc", 4302, "Bia")),
       (0, fr.party_member(QP, "Bia", "prt_fild08", 4302, 246))]
_ev += [(1000 + i * 500, fr.skill_damage(ME, PB, 1000000, skill=5470, hits=1)) for i in range(20)]
_ev += [(1200 + i * 500, fr.skill_damage(QP, PB, 1000000, skill=5470, hits=1)) for i in range(20)]
_ev += [(2000, fr.status(ME, meter.TRANSFORM_EFST, True, 9999, 9999, meter.PIANO_MOB)),
        (4000, fr.vanish(ME, 1)), (4000, fr.status(ME, meter.TRANSFORM_EFST, False)),
        (3000, fr.status(QP, meter.TRANSFORM_EFST, True, 9999, 9999, meter.PIANO_MOB)),
        (8000, fr.status(QP, meter.TRANSFORM_EFST, False))]
_ev.sort(key=lambda e: e[0])
d_pd = tl.build(combat_of(fr.build(ME, _ev, player="Aria")[0]), PB)
names_pd = sorted(l["name"] for l in d_pd["lanes"] if l["key"].startswith("tf"))
end_pd = [(e["t"], e["who"], e["detail"]) for e in d_pd["lane_events"]
          if e["kind"] == "transform" and e["what"] == "Transformação acabou"]
check(names_pd == ["Grand Pere", "Grand Pere de Bia"]
      and end_pd == [(4000, "Aria", "durou 2,0 s"), (8000, "Bia", "durou 5,0 s")],
      "Linha do tempo: a transformação de outro jogador é \"Grand Pere de Bia\"; a que acabou na morte diz só "
      "\"Transformação acabou\", sem \"morreu\" -> %s %s" % (names_pd, end_pd))
_rows_pi, _tot = an.buff_uptime(c_pi, ME, None)
row_pi = next((r for r in _rows_pi if r["efst"] == meter.TRANSFORM_EFST), None)
check(row_pi is not None and row_pi["name"] == "Transformação Grand Pere" and row_pi["count"] == 2
      and row_pi["kind"] == "Classe/outros" and an.buff_desc(row_pi).startswith("ativou 2 vezes · +200%"),
      "Buffs: a Transformação Grand Pere entra na lista com o nome, quantas vezes ativou e o efeito -> %s" % row_pi)
cfg_pi = {}
cardmod.track(cfg_pi, "transform", meter.PIANO_MOB)
t_pi = cardmod.tracked(cfg_pi)
live_pi = cardmod.live(c_pi, t_pi)
_is_pi = lambda r: r["kind"] == "transform" and r["id"] == meter.PIANO_MOB          # noqa: E731
check(any(_is_pi(r) for r in cardmod.search("piano"))
      and any(_is_pi(r) for r in cardmod.search("jitterbug"))
      and any(_is_pi(r) for r in cardmod.search("grand pere"))
      and t_pi[0]["show"] == "card" and t_pi[0]["sound"] == "start" and t_pi[0]["where"] == "me"
      and len(live_pi) == 1 and live_pi[0]["name"] == "Transformação Grand Pere"
      and live_pi[0]["mob"] == meter.PIANO_MOB
      and live_pi[0]["total"] == 5000 and live_pi[0]["left"] == 5000 - (c_pi.now - 16000)
      and cardmod.short_name(live_pi[0]["name"]) == "Transformação Grand Pere",
      "efeitos acompanhados: a busca acha a Transformação Grand Pere (também por \"piano\" e \"jitterbug\"); ela "
      "entra como cartão com som ao começar e conta os 5 s, com o desenho do Grand Pere -> %s / %s" % (t_pi, live_pi))
# cada transformação tem o acompanhamento dela (o usuário, 2026-12-15: "Retire o 'e outras' de Transformação Grand
# Pere ... gere acompanhamentos específicos para cada transformação"): a da Lady Branca não dispara a do Grand Pere
LADY = 1518
cat_tf = [r for r in cardmod.catalog() if r["kind"] == "transform"]
_ev = [(0, fr.spawn(PB, "mob", BETEL, "Betelgeuse", boss=2)), (0, fr.spawn(QP, "pc", 4302, "Bia")),
       (0, fr.party_member(QP, "Bia", "prt_fild08", 4302, 246))]
_ev += [(1000 + i * 500, fr.skill_damage(ME, PB, 1000000, skill=5470, hits=1)) for i in range(12)]
_ev += [(5000, fr.status(ME, meter.TRANSFORM_EFST, True, 3000, 3000, LADY)),
        (5500, fr.status(QP, meter.TRANSFORM_EFST, True, 9999, 9999, meter.PIANO_MOB))]
_ev.sort(key=lambda e: e[0])
c_lb = combat_of(fr.build(ME, _ev, player="Aria")[0])
cfg_lb = {}
cardmod.track(cfg_lb, "transform", 1630)               # outro monstro de nome Lady Branca: é a mesma transformação
t_lb = cardmod.tracked(cfg_lb)
live_lb = cardmod.live(c_lb, t_lb)
live_none = cardmod.live(c_lb, t_pi)                   # a do Grand Pere, só em quem grava: a de Bia não conta
cfg_any = {}
cardmod.track(cfg_any, "transform", meter.PIANO_MOB, where="any")
live_any = cardmod.live(c_lb, cardmod.tracked(cfg_any))
check(len(cat_tf) >= 30 and not any(r["kind"] == "status" and meter.TRANSFORM_EFST in r["ids"]
                                    for r in cardmod.catalog())
      and not any("outras" in r["name"] for r in cat_tf)
      and cardmod.entry("transform", meter.PIANO_MOB)["name"] == "Transformação Grand Pere"
      and any(r["kind"] == "transform" and r["id"] == LADY for r in cardmod.search("lady branca"))
      and any(r["kind"] == "transform" and r["id"] == 3242 for r in cardmod.search("celia alde"))
      and meter.status_name(meter.TRANSFORM_EFST) == "Transformação"
      and meter.transform_name(3242) == "Transformação Celia Alde" and meter.transform_name(1031) == "Transformação Poporing"
      and t_lb[0]["id"] == LADY and t_lb[0]["show"] == "card" and t_lb[0]["sound"] == "start"
      and len(live_lb) == 1 and live_lb[0]["key"] == "transform:%d" % LADY
      and live_lb[0]["name"] == "Transformação Lady Branca" and live_lb[0]["mob"] == LADY and live_lb[0]["total"] == 3000
      and live_none == []
      and len(live_any) == 1 and live_any[0]["key"] == "transform:%d" % meter.PIANO_MOB and live_any[0]["target"] == "Bia"
      and cardmod.where_choices("transform") == ("me", "any") and cardmod.default_where("transform", LADY) == "me"
      and cardmod.name_of(dict(kind="transform", id=LADY)) == "Transformação Lady Branca",
      "efeitos acompanhados: uma entrada por transformação (sem \"e outras\"); a da Lady Branca dispara só a dela, a do "
      "Grand Pere de outro jogador só com \"de qualquer um\" -> %d transformações, %s / %s / %s"
      % (len(cat_tf), live_lb, live_none, live_any))
# quem tinha o acompanhamento antigo (o status 665, "Transformação Grand Pere e outras") fica com o do Grand Pere, do
# jeito que estava (cartão, som), na lista e nos fixados
cfg_old = {"trackers": [dict(kind="status", id=meter.TRANSFORM_EFST, where="target", show="card", sound="start",
                             snd="file:_stun.wav", tone="agudo"), dict(kind="status", id=730)],
           "pins": ["item:501", "fx:status:%d" % meter.TRANSFORM_EFST, "fx:status:730"]}
t_old0 = cardmod.tracked(cfg_old)                      # lida antes da troca: já vale como a do Grand Pere
cardmod.migrate(cfg_old)
t_old = cardmod.tracked(cfg_old)
check(t_old0 == t_old and [(t["kind"], t["id"]) for t in t_old] == [("transform", meter.PIANO_MOB), ("status", 730)]
      and t_old[0]["where"] == "me" and t_old[0]["show"] == "card" and t_old[0]["sound"] == "start"
      and t_old[0]["snd"] == "file:_stun.wav" and t_old[0]["tone"] == "agudo"
      and cfg_old["trackers"][0]["kind"] == "transform"
      and cfg_old["pins"] == ["item:501", "fx:transform:%d" % meter.PIANO_MOB, "fx:status:730"]
      and len(cardmod.live(c_pi, t_old)) == 1,
      "efeitos acompanhados: o acompanhamento antigo das transformações vira o da Transformação Grand Pere, com o som "
      "e o modo que tinha, também nos fixados -> %s %s" % (t_old[:1], cfg_old["pins"]))

# --- produção: criação de itens (aba Produtividade e modo produção do widget) -----------------
import production as prodmod  # noqa: E402


def _ask_c(times=(), now=0):
    return types.SimpleNamespace(prod=types.SimpleNamespace(crafts=[[t, 1, 1, 0, 0, False, ()] for t in times]), now=now)


# a pergunta da sessão de produção: uma vez por gravação; de novo na primeira criação depois de uma pergunta feita só
# pelo Controle de Marionete, e numa leva nova (5 min sem criar)
_qa = _ask_c()
_q = [prodmod.ask(_qa, None), prodmod.ask(_qa, "marionette")]
_qa.prod_q = "marionette"
_q.append(prodmod.ask(_qa, "marionette"))
_qa.prod.crafts.append([1000, 1, 1, 0, 0, False, ()])
_q.append(prodmod.ask(_qa, "craft"))
_qa.prod_q = "craft"
_qa.prod.crafts.append([2000, 1, 1, 0, 0, False, ()])
_q.append(prodmod.ask(_qa, "craft"))
_qa.prod.crafts.append([2000 + prodmod.NEW_RUN_MS - 1, 1, 1, 0, 0, False, ()])
_q.append(prodmod.ask(_qa, "craft"))
_qa.prod.crafts.append([2000 + 2 * prodmod.NEW_RUN_MS, 1, 1, 0, 0, False, ()])
_q.append(prodmod.ask(_qa, "craft"))
_qa.prod_q = "craft"
del _qa.prod.crafts[:]                                  # o Zerar; a criação seguinte vem logo: a mesma leva
_qa.prod.crafts.append([2500 + 2 * prodmod.NEW_RUN_MS, 1, 1, 0, 0, False, ()])
_q.append(prodmod.ask(_qa, "craft"))
check(_q == [False, True, False, True, False, False, True, False],
      "produção: a pergunta vem uma vez por gravação; volta na primeira criação depois da pergunta do Controle de "
      "Marionete e na primeira criação depois de 5 min sem nenhuma (uma leva nova); o Zerar no meio da leva não "
      "traz a pergunta de volta -> %s" % _q)
# o resumo da sessão que parou sai quando a pessoa volta a criar itens (na gravação nova, qualquer criação; na de
# outro jogo que já estava produzindo, nenhuma)
_card = dict(since=1000.0)
_new = _ask_c((500,), now=2000)                         # começou depois do resumo e já tem uma criação
_r_new = prodmod.resumed(_card, _new, 60000, 1010.0)
_card2 = dict(since=1000.0)
_busy = _ask_c((100000, 590000), now=600000)            # gravando há 10 min, em plena produção
_r_busy = [prodmod.resumed(_card2, _busy, 60000, 1010.0)]
_busy.prod.crafts.append([601000, 1, 1, 0, 0, False, ()])
_r_busy.append(prodmod.resumed(_card2, _busy, 60000, 1011.0))
_card3 = dict(since=1000.0)
_old = _ask_c((100000,), now=600000)                    # gravando há 10 min, parada há 8
_r_old = [prodmod.resumed(_card3, _old, 60000, 1010.0)]
_old.prod.crafts.append([601000, 1, 1, 0, 0, False, ()])
_r_old.append(prodmod.resumed(_card3, _old, 60000, 1011.0))
check(_r_new is True and _r_busy == [False, False] and _r_old == [False, True],
      "produção: com o resumo da sessão na tela, a criação na gravação que começou depois dele tira o resumo (e a "
      "pergunta da sessão de produção pode vir); na de outro jogo, só a criação nova, e nenhuma se ele já estava "
      "produzindo -> %s %s %s" % (_r_new, _r_busy, _r_old))


def _skill_list(levels):
    body = b"".join(struct.pack("<HIHHH", sk, 0, lv, 0, 1) + b"X".ljust(24, b"\0") + b"\0" for sk, lv in levels)
    return struct.pack("<HH", rrf.P_SKILL_LIST, 4 + len(body)) + body


def _shop_list(entries):
    body = b"".join(struct.pack("<IIIBHI", item, price, disc, 0, 0, 0) for item, price, disc in entries)
    return struct.pack("<HH", rrf.P_SHOP_LIST, 4 + len(body)) + body


_azul, _vazia, _garrafa, _xarope = 1100004, 713, 1093, 11624
_ev = [(0, _skill_list([(2497, 10), (227, 10), (479, 5), (228, 10)])),
       (1000, struct.pack("<HI", 0x00C4, 7001)),
       (1100, _shop_list([(_vazia, 400, 304), (_xarope, 7000, 5320)])),
       (1500, fr.pickup(10, _vazia, 30)),
       (1501, fr.pickup(12, _xarope, 45)),
       (1502, struct.pack("<HB", 0x00CA, 0)),
       (3000, struct.pack("<HHI", rrf.P_CART_OUT, 3, 15)),
       (3005, fr.pickup(11, _garrafa, 15))]
for _k in range(3):
    _t = 5000 + 250 * _k
    _ev += [(_t, struct.pack("<HHHI", 0x025A, 10, 6, _azul)), (_t, fr.skill_use(ME, ME, 2497, 10)),
            (_t + 100, fr.item_del(10, 10)), (_t + 100, fr.item_del(11, 5)), (_t + 100, fr.item_del(12, 15)),
            (_t + 110, fr.pickup(20, _azul, 12)), (_t + 111, struct.pack("<HHI", rrf.P_MSG_SKILL, 2497, 1574))]
_ev += [(5800, fr.skill_use(ME, ME, 2497, 10)), (5800, struct.pack("<HHI", rrf.P_MSG_SKILL, 2497, 1573)),
        (7000, struct.pack("<HHI", rrf.P_CART_OUT, 4, 100)), (7004, fr.pickup(21, _azul, 100))]
c_pd = combat_of(fr.build(ME, _ev)[0])
_tr = c_pd.prod
_s = prodmod.summarize(c_pd)
_it = _s["items"][0] if _s else {}
check(_s is not None and len(_s["items"]) == 1 and _it["total"] == 36 and _it["crafts"] == 3
      and dict(_it["per_craft"]) == {12: 3} and _it["recipe"] == ((_vazia, 10), (_garrafa, 5), (_xarope, 15))
      and _it["skill"] == 2497 and _it["level"] == 10 and _it["avg_on"] == 36 and _it["minutes_on"] == 1
      and _s["no_mat"] == 1 and _s["ok_msgs"] == 3 and _s["rhythm"] == 250
      and _s["outside"] == [(7004, _azul, 100, "cart")],
      "produção: 3 criações de 12 (menu + material gasto + produto), a receita, a skill e o nível, o \"Material não "
      "existe\", os \"Sucesso\" e os elixires tirados do carrinho fora da conta -> %s" % (
          _s and {k: _s[k] for k in ("no_mat", "ok_msgs", "rhythm", "outside")}, ))
_sup = {x["id"]: x for x in (_s or {}).get("supplies", [])}
check(_sup and _sup[_vazia]["origins"] == {"shop": [1, 30]} and _sup[_garrafa]["origins"] == {"cart": [1, 15]}
      and _sup[_xarope]["paid"] == 45 * 5320 and _sup[_vazia]["paid"] == 30 * 304
      and _s["spent"] == 45 * 5320 + 30 * 304 and _tr.prices[_vazia] == (400, 304)
      and prodmod.discount_seen(_tr) == 24 and _tr.bag_count(_vazia) == 0 and _tr.bag_count(_azul) == 136,
      "produção: material da loja (com o preço da lista do NPC, já com o desconto), do carrinho, o zeny gasto, o "
      "desconto de 24%% e a bolsa depois -> %s" % {k: (v["origins"], v["paid"]) for k, v in _sup.items()})
_ts = prodmod.time_split(_tr, c_pd)
check(_ts and _ts["total"] == 500 and _ts["parts"]["craft"] == 500 and not _ts["stops"],
      "produção: onde foi o tempo (3 criações a cada 0,25 s = 0,5 s criando) -> %s" % _ts)
_val, _src = prodmod.profile({}, c_pd)
_cfg = {}
prodmod.set_profile(_cfg, c_pd, "job", 47)
prodmod.set_profile(_cfg, c_pd, None, 9, skill=2497)
_val2, _src2 = prodmod.profile(_cfg, c_pd)
check(_val["lv"][2497] == 10 and _src["lv"][2497] == "replay" and _val["research"] == 10 and _val["fcp"] == 5
      and _src["research"] == "replay" and _val["discount"] == 24 and _src["discount"] == "replay"
      and _src["job"] == "default" and _val2["job"] == 47 and _src2["job"] == "user" and _val2["lv"][2497] == 9
      and _src2["lv"][2497] == "user",
      "Bancada: os níveis vêm da lista de skills do replay, o desconto da lista do NPC, o nível de classe que o "
      "replay não traz fica no padrão; o que a pessoa informa vale por personagem -> %s %s" % (_src, _src2))
_cfg["prod"]["prices"][str(_vazia)] = 350
check(prodmod.price(_cfg, _vazia, _tr, 24) == (350, "user") and prodmod.price({}, _vazia, _tr, 24) == (304, "replay")
      and prodmod.price({}, _garrafa, _tr, 24) == (5, "npc") and prodmod.price({}, 969, _tr, 24) == (200000, "npc")
      and prodmod.price({}, 7137, _tr, 24) == (None, None),
      "preços: o que a pessoa informou, senão o da lista do NPC no replay, senão o de NPC da Bancada (com o "
      "desconto, menos o Ouro); erva de mercado fica sem preço")
# fórmulas da browiki (a Bancada de Poções): Elixir Azul (taxa 160) com INT 259, DES 172, SOR 300, nível 240, classe
# 50, Pesquisa 10, Proteção Química Total 5, Farmacologia 10: A = 885 + 30~150 + 5×(4~10), B = 580; 12 sai quando
# 30~150 + 5×(4~10) >= 95: 637 de 847 combinações
_st = dict(int=259, dex=172, luk=300, crt=0, base=240, job=50, research=10, fcp=5, lv=10)
_d = prodmod.yield_dist(2497, 160, _st)
_st2 = dict(_st, int=265, dex=178, luk=336)
_bio = prodmod.yield_dist(5336, 50, dict(_st, lv=5))
_lo, _avg, _hi = prodmod.pharmacy_chance(501, dict(int=100, dex=100, luk=100, crt=0, base=200, job=50, research=10,
                                                   fcp=0, lv=10))
check(abs(_d[12] - 637 / 847.0) < 1e-9 and abs(_d[9] - 210 / 847.0) < 1e-9
      and prodmod.yield_dist(2497, 160, _st2) == {12: 1.0} and prodmod.need_points(2497, 160, _st2) <= 0
      and abs(_bio.get(12, 0) - 1.0) < 1e-9 and prodmod.need_points(5336, 50, dict(_st, lv=5)) == 326
      and abs(_lo - 90.1) < 1e-9 and _hi == 100.0 and prodmod.pharmacy_chance(505, dict(
          int=100, dex=100, luk=100, crt=0, base=200, job=50, research=10, fcp=0, lv=10)) == (70.0, 70.0, 70.0),
      "Bancada: Farmacologia Avançada 75,2%% de 12 com SOR 300 e 100%% com SOR 336 (as comidas); Manipular Poção "
      "sempre 12 com esses números (quem não acerta o 15 fica com 12); Preparar Poção 90,1~100%% na Poção "
      "Vermelha e 70%% na Azul -> %s %s %s" % (
          _d, _bio, (_lo, _avg, _hi)))
check(prodmod.rate_line("Dourado", "1.435", 31) == "1.435 Dourados por minuto em produção · 31 min"
      and prodmod.rate_line("Poção X", "12", 3) == "Poção X: 12 por minuto em produção · 3 min"
      and prodmod.short_names(["Elixir Dourado", "Elixir Azul"]) == (["Dourado", "Azul"], "Elixir"),
      "produtividade: \"1.435 Dourados por minuto em produção · 31 min\" (o exemplo do usuário) e os nomes curtos")
# o gatilho da pergunta: uma criação recente (qualquer classe) ou o Controle de Marionete (status 122) em quem grava,
# numa classe de alquimia (o usuário esperava a Marionete; a criação sozinha também vale)
_mar_ev = [(0, fr.status(ME, 122, True, 60000, 60000)), (1000, fr.skill_use(4321, ME, 396, 1))]


def _combat_job(data, job):
    _h = rrf.Header(data)
    _ss = rrf.Session(_h, data)
    _ss.job = job
    _cc = meter.Combat(_ss, 10000)
    _r = rrf.StreamReader(_h.keys, rrf.WANTED)
    _cc.feed(_r.feed(data[_h.stream_offset:]), _r.last_time)
    return _cc


_bio = _combat_job(fr.build(ME, _mar_ev)[0], 4259)
_mc = _combat_job(fr.build(ME, _mar_ev)[0], 4302)
_late = _combat_job(fr.build(ME, _ev + [(70000, fr.status(ME, 10, True, 1000, 1000))])[0], 4302)
check(prodmod.trigger(_bio, 60000) == "marionette" and prodmod.trigger(_mc, 60000) is None
      and prodmod.trigger(c_pd, 60000) == "craft" and prodmod.trigger(_late, 60000) is None,
      "gatilho da sessão de produção: o Controle de Marionete numa Cientista pergunta; num Imperador Estelar não; "
      "uma criação recente pergunta em qualquer classe; criação de mais de 1 min atrás não")
# Culinária Avançada (iRO wiki e browiki; taxa 15 em todos os pratos): Criação = classe/4 + DES/3 + SOR/2 contra
# 30~150 + 15. Com classe 50, DES 172 e SOR 300 (Criação 219) sai sempre 10 a 12; com classe 10, DES 30 e SOR 30
# (Criação 27) a diferença vai de -18 a -138: 5 pratos até -49, falha dali para baixo
_ck = prodmod.cooking_dist(dict(job=50, dex=172, luk=300, lv=2))
_ck_low = prodmod.cooking_dist(dict(job=10, dex=30, luk=30, lv=2))
_ck1 = prodmod.cooking_dist(dict(job=10, dex=30, luk=30, lv=1))
check(_ck == {10: 1 / 3.0, 11: 1 / 3.0, 12: 1 / 3.0} and abs(_ck_low[5] - 32 / 121.0) < 1e-9
      and abs(_ck_low[0] - 89 / 121.0) < 1e-9 and set(_ck1) == {0, 1}
      and prodmod.formula(12430, 2495, dict(job=50, dex=172, luk=300, lv=2))["best_label"] == "bônus"
      and abs(prodmod.formula(12430, 2495, dict(job=50, dex=172, luk=300, lv=2))["best"] - 2 / 3.0) < 1e-9
      and prodmod.formula(12430, 2495, dict(job=50, dex=172, luk=300, lv=1))["best_label"] == "sucesso"
      and prodmod.formula(12430, 2495, dict(job=50, dex=172, luk=300, lv=1))["expected"] == 1.0
      and prodmod.recipe_mats(prodmod.RECIPE_OF[12430][3], 2495, 1) == [(6248, 1), (6252, 3), (6253, 2)]
      and prodmod.recipe_mats(prodmod.RECIPE_OF[12430][3], 2495, 2) == [(6248, 10), (6252, 30), (6253, 20)]
      and prodmod.recipe_mats(prodmod.RECIPE_OF[1000280][3], 5336) == [(7139, 10), (713, 5), (1000275, 1)]
      and prodmod.recipe_mats(prodmod.RECIPE_OF[501][3], 228) == [(1093, 1), (507, 1), (7134, 1)],
      "Culinária Avançada pela fórmula (10 a 12 com os atributos de produção; 5 pratos ou falha com poucos), o "
      "nível 2 gasta 10 conjuntos, e o consumível de cada uso (Béquer, Vasilha de Mistura) -> %s %s" % (_ck, _ck_low))
# a culinária que falha deixa gororoba no lugar do prato: conta como falha
_ev_ck = [(0, struct.pack("<HHHI", 0x025A, 10, 6, 12430)), (0, fr.skill_use(ME, ME, 2495, 2)),
          (10, fr.pickup(30, 6252, 30)), (10, fr.pickup(31, 6253, 20)),
          (1000, struct.pack("<HHHI", 0x025A, 10, 6, 12430)), (1000, fr.skill_use(ME, ME, 2495, 2)),
          (1100, fr.item_del(30, 30)), (1100, fr.item_del(31, 20)), (1110, fr.pickup(40, 12435, 1)),
          (1111, fr.pickup(41, 13265, 1))]
c_ck = combat_of(fr.build(ME, _ev_ck)[0])
check(not c_ck.prod.crafts and len(c_ck.prod.fails) == 1 and c_ck.prod.fails[0][1] == 12435,
      "Culinária Avançada que falhou (saiu Gororoba Preta e Pedaço de Gororoba): uma falha, nenhuma criação -> %s %s"
      % (c_ck.prod.crafts, c_ck.prod.fails))
# as linhas do widget de quem já tinha a configuração do teste31: entram as médias e as falhas, sai o "Material não
# existe"; e as cores pelos limites (acima de 1200 por minuto verde, de 800 a 1200 amarelo, abaixo vermelho, desde o
# teste35; peso verde de 85% a 89%, vermelho a partir de 90%)
_old = {"prod": {"lines": ["alert", "items", "rate", "chance", "stock", "weight", "no_mat", "time"]}}
_ls = prodmod.settings(_old)["lines"]
check(_ls == ["alert", "items", "avg_min", "avg_hour", "rate", "chance", "stock", "weight", "fails",
              "fps", "freezes", "lag", "breaks", "time", "attrs"]
      and prodmod.settings({})["lines"] == prodmod.DEFAULT_LINES
      and [prodmod.rate_level({}, v) for v in (1300, 1200, 1100, 800, 799)] == ["good", "mid", "mid", "mid", "bad"]
      and [prodmod.weight_level(v) for v in (50, 84.9, 85, 89.9, 90, 95)] == [None, None, "good", "good", "bad", "bad"],
      "linhas do widget em produção: a configuração antiga ganha médias e falhas e perde o \"Material não existe\"; "
      "cores da média e do peso pelos limites -> %s" % _ls)
_none = combat_of(fr.build(ME, [(0, fr.skill_use(ME, ME, 2497, 10)), (100, fr.pickup(3, 501, 5))])[0])
check(prodmod.summarize(_none) is None and not _none.prod.crafts and cardmod.enabled({}, "prod")
      and not cardmod.enabled({"prod_ask": False}, "prod"),
      "produção: sem o menu de criação e sem material gasto não há criação; o cartão \"Sessão de produção\" liga e "
      "desliga pela configuração prod_ask")

# a compra de ingredientes não é criação (o usuário, 2026-12-08: com o menu de criação de há pouco e a ração que o
# mascote tinha acabado de comer, os 340 Xarope Amarelo comprados entraram como "criados", com o Xarope Branco da
# mesma compra de produto extra); e a ração do mascote não entra na receita da criação seguinte
_racao, _branco = 537, 11623
_pet_ok = struct.pack("<HBI", 0x01A3, 1, _racao)
_pd0 = [(0, _skill_list([(2497, 10)])), (100, fr.pickup(10, _vazia, 60)), (101, fr.pickup(11, _garrafa, 30)),
        (102, fr.pickup(12, _xarope, 90)), (103, fr.pickup(30, _racao, 5))]


def _pd_craft(t):
    return [(t, struct.pack("<HHHI", 0x025A, 10, 6, _azul)), (t, fr.skill_use(ME, ME, 2497, 10)),
            (t + 100, fr.item_del(10, 10)), (t + 100, fr.item_del(11, 5)), (t + 100, fr.item_del(12, 15)),
            (t + 110, fr.pickup(20, _azul, 12)), (t + 111, struct.pack("<HHI", rrf.P_MSG_SKILL, 2497, 1574))]


def _pd_buy(fed):
    return ([(6000, struct.pack("<HI", 0x00C4, 7001)), (6500, _shop_list([(_xarope, 7000, 5320), (_branco, 6000, 4560)])),
             (7400, fr.item_del(30, 1))] + ([(7400, _pet_ok)] if fed else [])
            + [(8200, fr.pickup(12, _xarope, 340)), (8200, fr.pickup(13, _branco, 340)),
               (8200, struct.pack("<HB", 0x00CA, 0))])


_rec = ((_vazia, 10), (_garrafa, 5), (_xarope, 15))
_pb = [combat_of(fr.build(ME, _pd0 + _pd_craft(5000) + _pd_buy(fed))[0]).prod for fed in (True, False)]
_pb1 = [([(x[1], x[2], x[6]) for x in p.crafts], [(b[1], b[2], b[3]) for b in p.buys]) for p in _pb]
# o mascote comeu com o menu de criação aberto e, em seguida, entrou um item na bolsa (sem loja): não é criação
_pf = combat_of(fr.build(ME, _pd0 + _pd_craft(5000) + [(5300, _pet_ok), (5300, fr.item_del(30, 1)),
                                                     (5900, fr.pickup(40, 501, 3))])[0]).prod
# o mascote comeu logo antes de uma criação: a ração não entra na receita
_pr = combat_of(fr.build(ME, _pd0 + [(4950, fr.item_del(30, 1)), (4950, _pet_ok)] + _pd_craft(5000))[0]).prod
check(_pb1 == [([(_azul, 12, _rec)], [(_xarope, 340, 5320), (_branco, 340, 4560)])] * 2
      and [(x[1], x[2], x[6]) for x in _pf.crafts] == [(_azul, 12, _rec)] and _pf.entries[-1] == (5900, 501, 3, "other")
      and [(x[1], x[2], x[6]) for x in _pr.crafts] == [(_azul, 12, _rec)] and _pr.bag_count(_racao) == 4
      and 0x01A3 in rrf.PROD_PACKETS,
      "produção: a compra no NPC depois do menu de criação é compra, não criação, mesmo com um item saindo da bolsa "
      "logo antes (a ração do mascote ou outro); a ração que o mascote come não vira material nem faz de criação o "
      "item seguinte -> %s" % ((_pb1, [x[6] for x in _pf.crafts], [x[6] for x in _pr.crafts]),))

# teste35: falhas de criação. O usuário: "Em criar poção, farmacologia e culinária qualquer coisa a menos que o
# máximo é falha. Em manipular poção da pra aceitar 12 ou 15 como acerto" (na Culinária nível 2, abaixo de 10: o 11 e
# o 12 são o bônus)
_tf = prodmod.Tracker(1)
_tf.skill_lv = {2497: 10, 5336: 5, 2495: 2, 228: 10}
_tf.crafts = [[0, 1100005, 12, 2497, 10, False, ()], [1, 1100005, 9, 2497, 10, False, ()],
              [2, 1000280, 15, 5336, 5, False, ()], [3, 1000280, 12, 5336, 5, False, ()],
              [4, 1000280, 10, 5336, 5, False, ()], [5, 12430, 10, 2495, 2, False, ()],
              [6, 12430, 12, 2495, 2, False, ()], [7, 12430, 8, 2495, 2, False, ()],
              [8, 501, 1, 228, 10, False, ()], [9, 1100005, 11, 2497, 0, False, ()],
              [10, 505, 2, 228, 10, True, ()]]
_tf.fails = [(11, 12435, 2495, ()), (12, 0, 228, ())]
check(prodmod.failures(_tf) == dict(n=6, tries=12, short=4, outright=2)
      and [prodmod.ok_min(2497, 10), prodmod.ok_min(2497, 9), prodmod.ok_min(5336, 5), prodmod.ok_min(5336, 3),
           prodmod.ok_min(2495, 2), prodmod.ok_min(2495, 1), prodmod.ok_min(228, 10), prodmod.ok_min(999, 1)]
      == [12, 11, 12, 10, 10, 1, 1, None],
      "falhas de criação (teste35): abaixo de 12 na Farmacologia nível 10 (o nível do uso ou o da lista de skills), "
      "abaixo de 12 na Manipular nível 5 (12 e 15 valem), abaixo de 10 na Culinária nível 2, mais os fracassos e a "
      "gororoba -> %s" % prodmod.failures(_tf))
# as cores (teste35): por minuto, vermelho abaixo de 800, amarelo de 800 a 1200, verde acima; por hora, vermelho
# abaixo de 50 mil, amarelo de 50 a 60 mil, verde acima; quem tinha o amarelo de 1000 guardado passa para o de 800
_c35 = {"prod": {"green_min": 1200, "yellow_min": 1000, "lines_v": 2}}
_p35 = prodmod.settings(_c35)
_c35b = {"prod": {"green_min": 1500, "yellow_min": 900, "levels_v": 2, "lines_v": 2}}
check([prodmod.hour_level({}, v) for v in (61000, 60000, 55000, 50000, 49999)] == ["good", "mid", "mid", "mid", "bad"]
      and (_p35["green_min"], _p35["yellow_min"], _p35["levels_v"]) == (1200, 800, 2)
      and (prodmod.settings(_c35b)["green_min"], prodmod.settings(_c35b)["yellow_min"]) == (1500, 900),
      "cores (teste35): por hora 50 mil/60 mil; a configuração antiga passa para o amarelo de 800 uma vez, e o que a "
      "pessoa mudar depois fica -> %s" % _p35)


class _W35:
    stat_log = {"weight": [(0, 50), (10, 95), (20, 80), (30, 91), (40, 92), (50, 85), (60, 90), (70, 95)],
                "maxweight": [(0, 100)]}


check(prodmod.weight_peaks(_W35()) == 3 and prodmod.weight_peaks(_W35(), 25, 65) == 2,
      "Organizador de bagunça: conta as vezes que a bolsa chegou a 90%% de peso (subindo de baixo) -> %d"
      % prodmod.weight_peaks(_W35()))


class _Sess35:
    look, job, player = None, 4259, "Fulana"


class _C35:
    session, me = _Sess35(), 1

    def name_of(self, aid):
        return "Fulana"


_base35 = dict(spent=0, profit=0, priced=False, fails=0, tries=10, heavy=0, span=3600000, craft_share=0.9, food=0,
               potion_x=0, elixir=None)


def _hk(**kw):
    return sorted(session.prod_hls(_C35(), dict(_base35, **kw), set(session.PROD_KEYS), "s"))


_el35 = dict(rate=799, limit=800, minutes=10, names=["Elixir Dourado"])
check(_hk() == [] and _hk(potion_x=500) == [] and _hk(potion_x=501) == ["mad_scientist"]
      and _hk(spent=200000000) == [] and _hk(spent=200000001) == ["capital"] and _hk(spent=500000001) == ["broke"]
      and _hk(profit=200000001) == [] and _hk(profit=200000001, priced=True) == ["das_kapital"]
      and _hk(food=1000) == [] and _hk(food=1001) == ["bandejao"] and _hk(fails=20) == [] and _hk(fails=21) == ["ogh"]
      and _hk(heavy=2) == [] and _hk(heavy=3) == ["mess"] and _hk(craft_share=0.29) == ["thinker"]
      and _hk(craft_share=0.3) == [] and _hk(craft_share=0.29, span=599999) == []
      and _hk(elixir=_el35) == ["potou_fofo"] and _hk(elixir=dict(_el35, rate=800)) == []
      and _hk(elixir=dict(_el35, minutes=9)) == [],
      "cartões da produção (teste35): cada um no limite do usuário (mais de 500 Poções X, de 200M e de 500M gastos, "
      "lucro de mais de 200M com preço, mais de 1000 pratos, mais de 20 falhas, 3 vezes em 90%, menos de 30% "
      "criando em 10 min, menos de 800/min em 10 min)")
_hb = session.prod_hls(_C35(), dict(_base35, food=1320, potion_x=612), set(session.PROD_KEYS), "s")
check(_hb["bandejao"]["title"] == "Bandejão do Fulana" and _hb["mad_scientist"]["fx"] == "mad_lab"
      and _hb["mad_scientist"]["scene"]["mob"] == 20573 and _hb["mad_scientist"]["scene"]["n"] == 612
      and _hb["mad_scientist"]["scene"]["job"] == 4259 and _hb["mad_scientist"]["scene"]["item"] == 100231
      and session.HL_KEYS.index("record") < session.HL_KEYS.index("mad_scientist")
      and session.HL_KEYS.index("potou_fofo") < session.HL_KEYS.index("untouchable"),
      "Bandejão com o nome do personagem; o Cientista louco com a cena do Fantasma de Amdarais e as Poções X; os da "
      "produção logo depois do Recorde pessoal -> %s" % _hb["bandejao"]["title"])
_f35 = prodmod.session_facts(c_pd, {})
check(_f35 and _f35["elixir"]["limit"] == 960 and _f35["elixir"]["minutes"] == 1 and _f35["fails"] == 0
      and _f35["spent"] == 45 * 5320 + 30 * 304 and _f35["potion_x"] == 0 and _f35["food"] == 0
      and not _f35["priced"],
      "os números dos cartões da produção: o limite do Elixir Azul (960: o vermelho dele, 20%% acima do Dourado desde o "
      "teste36), o zeny gasto na loja, nenhuma falha -> %s"
      % _f35)


# o recorde pessoal da produção: a média por minuto e o total de um item, em 10 min de produção ou mais; a primeira
# sessão só marca o valor
def _long_prod(n_min):
    ev = [(0, _skill_list([(2497, 10)]))]
    for m in range(n_min):
        t = 1000 + m * 60000
        ev += [(t, fr.pickup(10, _vazia, 10)), (t, fr.pickup(11, _garrafa, 5)), (t, fr.pickup(12, _xarope, 15)),
               (t + 100, struct.pack("<HHHI", 0x025A, 10, 6, _azul)), (t + 100, fr.skill_use(ME, ME, 2497, 10)),
               (t + 200, fr.item_del(10, 10)), (t + 200, fr.item_del(11, 5)), (t + 200, fr.item_del(12, 15)),
               (t + 210, fr.pickup(20, _azul, 12))]
    return ev


_rc1 = combat_of(fr.build(ME, _long_prod(11))[0])
_rc2 = combat_of(fr.build(ME, _long_prod(12))[0])
_rc3 = combat_of(fr.build(ME, _long_prod(4))[0])
_rc1.path, _rc2.path, _rc3.path = "a.rrf", "b.rrf", "c.rrf"
# dias diferentes (teste45: o recorde da produção só vale contra um recorde de outro dia)
_rc1.session.recorded_at, _rc2.session.recorded_at = (2026, 11, 25, 10, 0, 0), (2026, 11, 26, 10, 0, 0)
_rc3.session.recorded_at = (2026, 11, 26, 18, 0, 0)
_rcfg = {}
_r1 = session.update_records(_rc1, _rcfg)
_r2 = session.update_records(_rc2, _rcfg)
_r3 = session.update_records(_rc3, _rcfg)
_hl35 = {h["key"]: h for h in session.highlights(_rc2, {}, records=_r2)}
check(_r1 == [] and [r[0] for r in _r2] == ["ptotal"] and tuple(_r2[0][1:3]) == (144.0, 132.0) and _r3 == []
      and "record" in _hl35 and "144" in _hl35["record"]["sub"] and "132" in _hl35["record"]["sub"]
      and "potou_fofo" in _hl35 and _hl35["potou_fofo"]["fx"] == "fofo_poring" and "thinker" in _hl35
      and _hl35["record"]["fx"] == "podium" and _hl35["record"]["scene"]["value"] == 144,
      "recorde pessoal da produção: a primeira sessão só marca; a de 12 min bate o total (144 > 132) e não a média "
      "(12 por minuto nas duas); 4 min não contam; e o Potou fofo e o Penso, logo só penso aparecem -> %s %s %s"
      % (_r2, sorted(_hl35), _hl35.get("record", {}).get("sub")))
for key in session.PROD_KEYS:
    smp = session.sample_card_for({}, key)
    name, when = session.hl_text(key)
    check(smp["hl"][0]["key"] == key and smp["hl"][0]["fx"] in session.FX_KINDS and not smp["lines"]
          and "%s" not in when and "%d" not in when and name,
          "prévia de %s: o exemplo da produção (%s), sem as informações de caçada; aba Cartões: %s"
          % (key, smp["hl"][0]["fx"], when))
check("800" in session.hl_text("potou_fofo")[1] and "960" in session.hl_text("potou_fofo")[1]
      and "1.600" in session.hl_text("potou_lindo")[1] and "1.920" in session.hl_text("potou_lindo")[1]
      and session.sample_card_for({}, "mad_scientist")["hl"][0]["scene"]["mob"] == 20573,
      "aba Cartões: o Potou fofo e o Potou lindo dizem os limites dos elixires; a prévia do Cientista louco tem o "
      "Amdarais")

# teste36. As cores do Elixir Azul e do Vermelho ficam 20% mais exigentes (o usuário: "Potar elixir azul e vermelho é
# mais rápido que amarelo"), e 5 min de produção já valem para os cartões e os recordes deles
_c36 = {"prod": {"fast_pct": 50, "lines_v": 2, "levels_v": 2}}
check([prodmod.rate_level({}, v, 1100004) for v in (1441, 1440, 960, 959)] == ["good", "mid", "mid", "bad"]
      and [prodmod.rate_level({}, v, 1100005) for v in (1201, 1200, 800, 799)] == ["good", "mid", "mid", "bad"]
      and [prodmod.hour_level({}, v, 1100003) for v in (72001, 72000, 60000, 59999)] == ["good", "mid", "mid", "bad"]
      and prodmod.rate_level(_c36, 1800, 1100004) == "mid" and prodmod.rate_level(_c36, 1801, 1100004) == "good"
      and (prodmod.fofo_limit({}, 1100005), prodmod.fofo_limit({}, 1100004)) == (800, 960)
      and (prodmod.party_limit({}, 1100005), prodmod.party_limit({}, 1100003)) == (1600, 1920)
      and (prodmod.min_minutes(1100004), prodmod.min_minutes(1100005), prodmod.min_minutes(100231)) == (5, 10, 10),
      "cores por produto (teste36): Azul e Vermelho com os limites 20% mais altos (a porcentagem se muda na aba), o "
      "Potou fofo no vermelho de cada elixir, o Potou lindo acima de 1600 (1920 no Azul e no Vermelho), 5 min neles")


# as abas por produto do widget: os números de cada um (o usuário: "A média por minuto e por hora tem que dividir por
# produto"); 3 min de Azul e depois 2 min de Dourado
def _two_prod():
    ev = [(0, _skill_list([(2497, 10)]))]
    plan = [(_azul, ((_vazia, 10), (_garrafa, 5), (_xarope, 15)))] * 3 + \
        [(1100005, ((_vazia, 10), (_garrafa, 5), (11623, 10), (11622, 10)))] * 2
    for m, (prod, mats) in enumerate(plan):
        t = 1000 + m * 60000
        for slot, (mat, q) in enumerate(mats):
            ev.append((t, fr.pickup(10 + slot, mat, q)))
        ev += [(t + 100, struct.pack("<HHHI", 0x025A, 10, 6, prod)), (t + 100, fr.skill_use(ME, ME, 2497, 10))]
        ev += [(t + 200, fr.item_del(10 + slot, q)) for slot, (mat, q) in enumerate(mats)]
        ev.append((t + 210, fr.pickup(30 if prod == _azul else 31, prod, 12)))
    return ev


_c2p = combat_of(fr.build(ME, _two_prod())[0])
_pa, _pd = prodmod.product_stats(_c2p, _azul), prodmod.product_stats(_c2p, 1100005)
check(prodmod.product_order(_c2p.prod) == [_azul, 1100005] and _pa and _pd
      and (_pa["total"], _pa["crafts"], _pa["current"], _pa["last_min"]) == (36, 3, False, 0)
      and (_pd["total"], _pd["crafts"], _pd["current"]) == (24, 2, True)
      and _pa["minutes_on"] == 3 and _pd["minutes_on"] == 2 and _pa["elapsed"] == 120000
      and abs(_pa["per_h"] - 36 * 3600000.0 / 120000) < 1e-6 and _pd["time"]["total"] == _pd["elapsed"]
      and _pa["time"]["total"] == 120000,
      "abas por produto: o Azul (3 criações, parado agora) e o Dourado (2, o de agora), cada um com a média, a hora e "
      "o tempo só dele -> %s / %s" % ({k: _pa[k] for k in ("total", "current", "elapsed", "per_h")},
                                     {k: _pd[k] for k in ("total", "current", "elapsed")}))
_tf.fails.append((20, 0, 2497, ((713, 10), (1093, 5), (11624, 15))))
check(prodmod.failures(_tf, 12430) == dict(n=2, tries=4, short=1, outright=1)
      and prodmod.failures(_tf, 501) == dict(n=1, tries=2, short=0, outright=1)
      and prodmod.fail_item(_tf, _tf.fails[-1]) == 1100004
      and prodmod.failures(_tf)["outright"] == 3,
      "falhas por produto: a gororoba vai para o prato da criação anterior, o Fracasso da Preparar Poção para a poção "
      "anterior e a falha com os materiais do Elixir Azul para ele")
_tf.fails.pop()
_cfg36 = {"prod": {"prices": {str(_azul): 10000}}}
_pp = prodmod.profit_parts(_cfg36, c_pd)
check(_pp["revenue"] == 360000 and abs(_pp["cost"] - 248595) < 1e-6 and _pp["priced"] == 1
      and abs(_pp["profit"] - 111405) < 1e-6 and prodmod.profit(_cfg36, c_pd, item=_azul)[1]
      and prodmod.invested({}, c_pd) == (248595, 0),
      "lucro em partes (o destaque da aba Sessão): venda 36 × 10.000, material 82.865 por criação; o investido pela "
      "tabela de preços soma o material de qualquer origem -> %s %s" % (_pp, prodmod.invested({}, c_pd)))
_f36 = prodmod.session_facts(c_pd, {})
check(_f36["invested"] == 248595 and _f36["top_mats"][0] == _xarope and _f36["food_items"] == []
      and _f36["elixir"]["top"] == 1920 and _f36["elixir"]["need"] == 5 and _f36["elixir"]["items"] == [_azul],
      "os números dos cartões: o investido, o ingrediente mais caro na frente, o limite da comemoração do Azul (1920) e "
      "os 5 min dele -> %s" % {k: _f36[k] for k in ("invested", "top_mats", "food_items")})
_hl36 = session.prod_hls(_C35(), dict(_base35, invested=500000001, food=1320, fails=21, heavy=3, craft_share=0.2,
                                      profit=300000000, priced=True, potion_x=612, top_items=[_azul],
                                      top_mats=[_xarope], food_items=[12430],
                                      elixir=dict(_el35, rate=1700, top=1600, items=[1100005])),
                         set(session.PROD_KEYS), "s")
check(sorted(_hl36) == sorted(["broke", "potou_lindo", "mad_scientist", "das_kapital", "bandejao", "ogh", "mess",
                               "thinker"])
      and {k: h["fx"] for k, h in _hl36.items()} == dict(
          broke="broke_mountain", potou_lindo="elixir_party", mad_scientist="mad_lab", das_kapital="kapital",
          bandejao="canteen", ogh="ogh_kiss", mess="mess_bag", thinker="thinker")
      and _hl36["broke"]["scene"]["spent"] == 500000001 and _hl36["ogh"]["scene"]["mob"] == 20573
      and _hl36["potou_lindo"]["scene"]["items"] == [1100005] and _hl36["das_kapital"]["scene"]["profit"] == 300000000
      and _hk(invested=200000001) == ["capital"] and _hk(spent=0, invested=0) == []
      and _hk(elixir=dict(_el35, rate=1601, top=1600)) == ["potou_lindo"]
      and _hk(elixir=dict(_el35, rate=1600, top=1600)) == []
      and session.HL_KEYS.index("broke") < session.HL_KEYS.index("record")
      and session.HL_KEYS.index("potou_lindo") < session.HL_KEYS.index("record"),
      "cartões da produção (teste36): cada um com a cena dele; o Capital e o Falido pelo investido em ingredientes; o "
      "Potou lindo acima de 1600 por minuto; o Falido e o Potou lindo na frente do recorde -> %s"
      % {k: h["fx"] for k, h in _hl36.items()})
import class_scenes as csmod  # noqa: E402
_new_fx = ("elixir_party", "broke_mountain", "capital_spin", "kapital", "canteen", "ogh_kiss", "mess_bag", "thinker",
           "fofo_poring", "podium", "friends_foes")
check(all(fx in csmod.CLASS_FX and fx in csmod.STAGE_HS and fx in csmod.KIND_KEY and fx in csmod.SCENE_EMOTES
          and hasattr(csmod.ClassScenes, "cs_" + fx) for fx in _new_fx)
      and csmod.SCENE_EMOTES["ogh_kiss"] == (31, 5) and csmod.EMOTE_CRY == 28
      and all(f in session.FX_KINDS for f in _new_fx),
      "as cenas da produção existem (palco, emotes e desenho); no OGH, o beijinho do Amdarais e a gota na cabeça de quem "
      "grava (o usuário, teste36)")

# teste37: "Para amigos e inimigos" (o usuário: mais de 90 mil elixires numa sessão) e o Organizador de bagunça de
# quem não consegue arrumar a própria bagunça (bravo e, no fim, sentado no meio dela)
_ff = session.prod_hls(_C35(), dict(_base35, elixirs=90001, elixir=dict(_el35, rate=1000, items=[1100005])),
                       set(session.PROD_KEYS), "s")
check(_hk(elixirs=90000) == [] and sorted(_ff) == ["friends_foes"] and _ff["friends_foes"]["fx"] == "friends_foes"
      and _ff["friends_foes"]["scene"]["n"] == 90001 and _ff["friends_foes"]["scene"]["items"] == [1100005]
      and _ff["friends_foes"]["title"] == "Para amigos e inimigos"
      and session.HL_KEYS.index("friends_foes") < session.HL_KEYS.index("record")
      and prodmod.session_facts(c_pd, {})["elixirs"] == 36
      and _hk(invested=500000001) == ["broke"]
      and csmod.SCENE_EMOTES["mess_bag"] == (5, 23, 10)
      and csmod.ClassScenes.cs_ally_jobs({}, "friends_foes") == [4302, 4254, 4252, 4260],
      "Para amigos e inimigos acima de 90 mil elixires (Dourado, Azul e Vermelho somados), com a cena dos amigos e dos "
      "rivais; o Organizador de bagunça termina bravo e sentado (o \"...\")")

# teste38: o Organizador de bagunça do usuário (anda com a mochila enorme, os itens saltam, tropeça com o "!!" e cai com
# a mochila em cima; a frase "Já pensou em usar uma calculadora?"), o cartão de produção ao abrir um replay com criação
# e a linha dos atributos (SOR, DES, INT, CRV, ASPD) no pé do widget em produção
_ms = session.prod_hls(_C35(), dict(_base35, heavy=4), {"mess"}, "s")
check(_ms["mess"]["sub"] == "Peso em 90%, 4 vezes. Já pensou em usar uma calculadora?"
      and _ms["mess"]["fx"] == "mess_bag"
      and session.prod_sample_card("mess")["hl"][0]["sub"] == "Peso em 90%, 5 vezes. Já pensou em usar uma calculadora?"
      and csmod.STAGE_HS["mess_bag"] == 76 and csmod.SCENE_EMOTES["mess_bag"] == (5, 23, 10),
      "Organizador de bagunça: a frase da calculadora e a cena da mochila (palco mais alto, o \"!!\" no tropeço)")


class _NoCraft38:
    prod = type("T", (), {"crafts": []})()


class _Stats38:
    now = 1000
    stat_bonus = {"luk": [(0, 246)]}
    session = type("S", (), {"bonus0": {}})()
    _st = {"int": 130, "dex": 120, "luk": 90, "aspd": 70}

    def stat_at(self, k, t):
        return self._st.get(k)


_v38 = dict(int=1, dex=1, luk=1, crt=100)
_s38 = dict(int="default", dex="default", luk="default", crt="default")
_cf38 = {"prod": {"lines": ["alert", "items"], "lines_v": 2}}
_cf38b = {"prod": {"lines": ["alert"], "lines_v": 3}}
check(prodmod.trigger_replay(c_pd) == "replay" and prodmod.trigger_replay(_NoCraft38()) is None
      and prodmod.attr_values(_Stats38(), _v38, _s38) == [("luk", 336, "replay"), ("dex", 120, "replay"),
                                                         ("int", 130, "replay"), ("crt", 100, "default"),
                                                         ("aspd", 193.0, "replay")]
      and prodmod.DEFAULT_LINES[-2:] == ["attrs", "time"]
      and prodmod.settings(_cf38)["lines"] == ["alert", "items", "fps", "freezes", "lag", "breaks", "attrs"]
      and prodmod.settings(_cf38b)["lines"] == ["alert", "fps", "freezes", "lag", "breaks"],
      "replay aberto com criação pergunta pelo modo produção; atributos: o que o jogo mostra (SOR com o bônus, ASPD "
      "como a janela), a CRV da Bancada quando o replay não diz; a linha entra no fim da lista de quem já tinha uma")

# desempenho no modo produção (o usuário, 2026-12-01: travadas, FPS mínimo e máximo, picos de lag e as quebras do loop
# de compras; "Pode adicionar as 4 faixas"). Quem tinha os atributos no meio da lista (como o usuário, com o "time"
# depois deles) recebe as 4 acima dos dois (o usuário: "Por padrão coloque a faixa de atributos e criando/comprando
# abaixo de todas"); o pé que fecha a lista fica preso embaixo
_cfp = {"prod": {"lines": ["items", "rate", "avg_min", "avg_hour", "chance", "stock", "fails", "weight", "attrs", "time"],
                 "lines_v": 3}}
check(prodmod.settings(_cfp)["lines"][-6:] == ["fps", "freezes", "lag", "breaks", "attrs", "time"]
      and prodmod.settings(_cfp)["lines_v"] == prodmod.LINES_V and set(prodmod.PERF_LINES) <= set(prodmod.LINE_KEYS)
      and prodmod.bottom_lines(["items", "attrs", "time"]) == ["attrs", "time"]
      and prodmod.bottom_lines(["time", "items", "attrs"]) == ["attrs"]
      and prodmod.bottom_lines(["attrs", "items"]) == [],
      "as 4 linhas de desempenho entram na lista de quem já tinha uma -> %s" % prodmod.settings(_cfp)["lines"])
# o cliente grava os próprios cliques (0x08ae): do clique à resposta é o tempo de resposta; a janela Comprar/Vender sem o
# Comprar em 1,5 s é uma quebra, e a quantidade no chat logo depois é a mesma quebra
_uip = lambda code, b=185: struct.pack("<HHHiiiii", 0x08AE, 0x0384, 26, code, b, 0, 0, 0)  # noqa: E731
_tp = prodmod.Tracker(1)
_tp.crafts.append([1000, 1100004, 12, 2497, 10, False, ()])
_tp.feed(1100, rrf.P_UI, _uip(0x5E))
_tp.feed(1137, rrf.P_MSG_SKILL, struct.pack("<HHI", 0x07E6, 2497, 1574))
_tp.feed(2000, 0x00C4, struct.pack("<HI", 0x00C4, 863))
_tp.feed(2860, rrf.P_UI, _uip(0x19, 225))
_tp.feed(2890, rrf.P_SHOP_LIST, struct.pack("<HH", 0x0B77, 4))
_tp.feed(3400, rrf.P_UI, struct.pack("<HHHiiiii", 0x08AE, 0x0385, 26, 0x17, 87, 41, 3, -1))
_tp.feed(0, rrf.P_UI, struct.pack("<HHHiii", 0x08AE, 0x0386, 18, 15, 1, 3) + b"340")   # o texto, com tempo 0
_tp.feed(4500, rrf.P_UI, _uip(0x0F))
_tp.feed(4900, rrf.P_UI, _uip(0x17))
_tp.feed(5300, 0x00CA, struct.pack("<HB", 0x00CA, 0))
_tp.feed(6000, 0x00C4, struct.pack("<HI", 0x00C4, 858))
_tp.feed(7600, rrf.P_CHAT_SELF, struct.pack("<HH", 0x008E, 18) + b"Tester : 340\0")
_tp.feed(40000, rrf.P_MOVE_SELF, bytes(12))
check(_tp.rtt == [(1100, 37), (2860, 30), (4900, 400)] and _tp.slow == [(4900, 400)]
      and _tp.breaks == [[6000, "deal", 7600]],
      "tempo de resposta do clique gravado à resposta; quebra quando o Comprar não pega (a quantidade no chat é a "
      "mesma); andar longe da produção não conta -> %s %s" % (_tp.rtt, _tp.breaks))
_tw = prodmod.Tracker(1)
_tw.crafts.append([1000, 1100004, 12, 2497, 10, False, ()])
_tw.feed(2000, rrf.P_MSG_SKILL, struct.pack("<HHI", 0x07E6, 2497, 1573))
_tw.feed(4500, rrf.P_MOVE_SELF, bytes(12))
_tw.feed(9000, rrf.P_MOVE_SELF, bytes(12))
_tb = prodmod.Tracker(1)
_tb.crafts.append([1000, 1100004, 12, 2497, 10, False, ()])
_tb.feed(2000, rrf.P_UI, struct.pack("<HHHiiiii", 0x08AE, 0x0385, 26, 0x17, 87, 41, 3, -1))
_tb.feed(2500, rrf.P_UI, _uip(0x0F))
_tb.feed(6000, 0x00C4, struct.pack("<HI", 0x00C4, 858))
check([b[:2] for b in _tw.breaks] == [[4500, "walk"]] and [b[:2] for b in _tb.breaks] == [[2500, "buy"]],
      "andar logo depois do fim da criação (o Comprar caiu no chão) e a compra sem o Comprar da loja são quebras; "
      "andar 7 s depois, não -> %s %s" % (_tw.breaks, _tb.breaks))
_fr, _f = [], 0
for _t in range(0, 10001, 250):
    _fr.append((_t, _f))
    _f += 8 if 5000 <= _t < 6000 else 40          # 160 FPS, com um segundo a 32
_fw = prodmod.FrameWatch()
_part = _fr[:15]
_fw.update(_part, 0)
_lo15 = _fw.lo
_part += _fr[15:]                                 # ao vivo a lista cresce: lê só o que chegou
_fw.update(_part, 0)
_tq = prodmod.Tracker(1)
_tq.crafts.append([1000, 1100004, 12, 2497, 10, False, ()])
_tq.slow += [(5100, 400), (9000, 450)]
_tq.rtt += [(4000, 36), (5100, 400), (9000, 450), (9500, 38)]
_ps = prodmod.perf_summary(_tq, _fr, [(5000, 5400), (8000, 8100), (300, 900)], prodmod.FrameWatch())
check(_lo15 == 160 and round(_fw.lo) == 32 and round(_fw.hi) == 160 and round(prodmod.FrameWatch.now(_fr)) == 160
      and _ps["freezes"] == 1 and _ps["worst"] == 400 and _ps["spikes"] == 1 and _ps["spike_t"] == 9450
      and _ps["typical"] == 219.0 and _ps["breaks"] == 0 and round(_ps["fps_min"]) == 32
      and prodmod.perf_summary(prodmod.Tracker(1), _fr, [], prodmod.FrameWatch()) is None
      and [prodmod.ago_text(v) for v in (0, 59999, 60000, 7200000)] == ["0 s", "59 s", "1 min", "2 h"],
      "FPS de agora, o pior e o melhor segundo (lidos aos poucos), travadas de 0,3 s ou mais, picos de lag fora das "
      "travadas -> %s %s %s" % (_fw.lo, _fw.hi, _ps))

# teste39: a frase do cartão em duas linhas quando não cabe numa (na troca de frase; senão, no último espaço que cabe)
_m39 = lambda t: 6 * len(t)  # noqa: E731
_p39 = "Peso em 90%, 10 vezes. Já pensou em usar uma calculadora?"
check(session.phrase_lines(_p39, _m39, 400) == [_p39]
      and session.phrase_lines(_p39, _m39, 240) == ["Peso em 90%, 10 vezes.", "Já pensou em usar uma calculadora?"]
      and session.phrase_lines("um dois três quatro cinco seis", _m39, 100) == ["um dois três", "quatro cinco seis"]
      and session.phrase_lines("34 falhas. Glast Heim estava logo ali, sabia?", _m39, 210)
      == ["34 falhas.", "Glast Heim estava logo ali, sabia?"],
      "frase do cartão: uma linha quando cabe; senão duas, na troca de frase ou no último espaço que cabe")

# teste40: a configuração da produção não se perde mais ao reabrir o programa (a chave "prod" faltava no DEFAULTS e o
# load_config jogava fora o que não estava lá: os preços da Bancada se perdiam); nenhuma outra configuração fica fora
import ast as _ast40  # noqa: E402
import re as _re40  # noqa: E402
_src40 = open(os.path.join(HERE, "..", "dpsmeter.py"), encoding="utf-8").read()
_def40 = next(n for n in _ast40.parse(_src40).body
              if isinstance(n, _ast40.Assign) and getattr(n.targets[0], "id", "") == "DEFAULTS")
_keys40 = {k.value for k in _def40.value.keys if isinstance(k, _ast40.Constant)}
_used40 = set()
for _n40 in os.listdir(os.path.join(HERE, "..")):
    if _n40.endswith(".py"):
        _t40 = open(os.path.join(HERE, "..", _n40), encoding="utf-8").read()
        _used40.update(m.group(1) or m.group(2) or m.group(3) for m in _re40.finditer(
            r'cfg(?:\(\))?(?:\[\s*"([a-z_0-9]+)"\s*\]|\.get\(\s*"([a-z_0-9]+)"|\.setdefault\(\s*"([a-z_0-9]+)")', _t40))
_lost40 = sorted(_used40 - _keys40 - {"xp_learn", "xp_locked"})   # o aprendizado tem arquivo próprio; o outro é cópia
check("prod" in _keys40 and not _lost40,
      "configurações que se perderiam ao reabrir o programa (fora do DEFAULTS): %s" % (_lost40 or "nenhuma"))

# os Palitos de INT, DES e SOR e o Bolinho Divino: um bônus por atributo, vale o primeiro usado, a comida soma (os
# exemplos do usuário: palito + comida20 = 35; palito + bolinho + comida20 = 35; bolinho + palito + comida = 30;
# bolinho + comida = 30); o proc de INT ou SOR fica entre 100 e 225


def _wb40(w, proc=None):
    return dict(prodmod.whatif_report(w, proc)[0])


check(_wb40(["palito_luk", "petite"])["luk"] == 35 and _wb40(["palito_luk", "bolinho", "petite"])["luk"] == 35
      and _wb40(["palito_luk", "bolinho", "petite"])["int"] == 10
      and _wb40(["bolinho", "palito_luk", "petite"])["luk"] == 30 and _wb40(["bolinho", "petite"])["luk"] == 30
      and prodmod.whatif_report(["bolinho", "palito_luk"])[1] == [("luk", "bolinho", ["palito_luk"])]
      and _wb40(["proc"])["luk"] == 200 and _wb40(["proc"], {"stat": "int", "n": 300})["int"] == 225
      and _wb40(["proc"], {"stat": "luk", "n": 50})["luk"] == 100 and _wb40(["proc"], {"stat": "str", "n": 150}) ==
      dict(int=0, dex=0, luk=150, crt=0)
      and prodmod.settings({})["proc"] == {"stat": "luk", "n": 200},
      "palitos e Bolinho Divino: um bônus por atributo, vale o primeiro; a comida soma por fora; proc de 100 a 225")

# a chance de 12 da Manipular Poção é acumulada (o usuário: "Se a chance de 15 for 1% a chance de 12 é 100% e não 99%");
# no teste41, pela regra dele, quem não acerta o 15 fica com 12: o 12 é sempre 100%
_bio41 = prodmod.formula(next(r[0] for r in prodmod.RECIPES if r[1] == prodmod.BIONIC), prodmod.BIONIC,
                         dict(int=50, dex=50, luk=50, crt=0, base=150, job=30, research=0, fcp=0, lv=5))
check(sorted(_bio41["dist"]) == [12] and _bio41["ok"] == 1.0 and _bio41["best"] == 0.0,
      "Manipular Poção: sem acertar o 15, sai 12 (nunca 10, 9 ou 8): 12 %.0f%%, 15 %.0f%%" % (
          100 * _bio41["ok"], 100 * _bio41["best"]))
_it40 = next(r[0] for r in prodmod.RECIPES if r[1] == prodmod.BIONIC)
_st40 = dict(int=99, dex=99, luk=99, crt=0, base=200, job=50, research=10, fcp=5, lv=5)
_st40["crt"] = (400 + prodmod.RECIPE_OF[_it40][2] + prodmod.bio_factor(5)
                - (99 // 3 + 99 // 3 + 200 // 5 + 100 + 10 * 5))           # a Fórmula A sempre 450 ou mais acima
_f40 = prodmod.formula(_it40, prodmod.BIONIC, _st40)
check(_f40["ok_label"] == "12" and _f40["best_label"] == "15" and abs(_f40["ok"] - 1.0) < 1e-9
      and 0.3 < _f40["best"] < 0.4,
      "Manipular Poção: chance de 12 ou mais %.0f%% ao lado da de 15 %.0f%%" % (100 * _f40["ok"], 100 * _f40["best"]))

# o Histórico: o resumo da sessão, guardado no arquivo; a mesma gravação de novo troca o resumo (não duplica)
_dir40 = tempfile.mkdtemp()
_h40 = prodmod.History(os.path.join(_dir40, "producao.json"))
_r40 = prodmod.history_record(c_pd, {}, None, [("mess", "Organizador de bagunça", "5 vezes em 90%")])
_h40.put(_r40)
_h40.put(dict(_r40, id="outro", units=_r40["units"] + 1))
_h40b = prodmod.History(os.path.join(_dir40, "producao.json"))
check(len(_h40b.records) == 1 and _h40b.records[0]["units"] == _r40["units"] + 1
      and _h40b.records[0]["id"] == _r40["id"] and _r40["items"] and _r40["key"] == prodmod.history_key(c_pd)
      and _r40["cards"][0][0] == "mess" and len(json.dumps(_r40)) > 100
      and [a[0] for a in _r40["attrs"]] == list(prodmod.ATTRS),
      "Histórico: o resumo da sessão vai para producao.json; a mesma gravação troca o resumo em vez de duplicar")
_h40b.delete([_r40["id"]])
check(prodmod.History(os.path.join(_dir40, "producao.json")).records == [], "Histórico: excluir apaga do arquivo")

# teste42: o homúnculo Vanilmirth soma 5% flat, só no Preparar Poção (não mexe nos atributos nem nas outras skills)
_pp42 = dict(int=100, dex=100, luk=100, crt=0, base=200, job=50, research=10, fcp=0, lv=10)
_v42 = prodmod.formula_stats(dict(int=100, dex=100, luk=100, crt=0, base=200, job=50, research=10, fcp=0,
                                  lv={prodmod.PHARMACY: 10}), prodmod.PHARMACY, ["vanil"])
check(prodmod.pharmacy_chance(505, dict(_pp42, pp=5)) == (75.0, 75.0, 75.0)
      and prodmod.pharmacy_chance(505, _pp42) == (70.0, 70.0, 70.0)
      and _v42["pp"] == 5 and (_v42["int"], _v42["dex"], _v42["luk"]) == (100, 100, 100)
      and prodmod.pharmacy_chance(501, dict(_pp42, pp=5))[2] == 100.0,
      "Homúnculo Vanilmirth: +5% na chance do Preparar Poção (70% -> 75% na Poção Azul), sem passar de 100%")

# teste43: os avisos de buff do modo produção no modelo dos efeitos acompanhados (ao começar, ao acabar, N s antes)
_cfg43 = {"prod": {"alerts": [122, 246]}}           # a configuração antiga: só "ao acabar"
_r43 = prodmod.alert_rules(_cfg43)
prodmod.set_alert_rule(_cfg43, 245, when="before", before=60)
_r43b = prodmod.alert_rules(_cfg43)
_ru43 = {122: ("end", 30), 245: ("before", 60), 10: ("start", 30), 246: ("off", 30)}
_ev43 = prodmod.alert_events(_ru43, {122: 5000, 245: 61000, 246: 1000}, {245: 59000, 10: 240000})
_ev43b = prodmod.alert_events(_ru43, {245: 59000}, {245: 58000})      # já tinha passado do ponto: não repete


class _B43:
    me = 7
    now = 50000
    status_on = {(7, 122): (10000, 600000, 600000), (7, 245): (0, 0, 9999)}
    status_seen = {}


check(_r43[122] == ("end", 30) and _r43[246] == ("end", 30) and _r43[245] == ("off", 30)
      and _r43b[245] == ("before", 60) and set(_cfg43["prod"]["alerts"]) == {122, 245, 246}
      and sorted(_ev43) == sorted([("end", 122, None), ("before", 245, 59000), ("start", 10, 240000)])
      and _ev43b == [] and prodmod.buff_left(_B43(), 122) == 560000 and prodmod.buff_left(_B43(), 245) == -1
      and prodmod.buff_left(_B43(), 246) is None,
      "avisos de buff em produção: ao acabar, N s antes de acabar e ao começar, como os efeitos acompanhados; a "
      "configuração antiga vira \"ao acabar\"")

# o Histórico refaz o lucro com os preços de agora da Bancada (o usuário: os preços informados depois não apareciam)
_rec43 = prodmod.history_record(c_pd, {}, None, [])
_cfg43p = {"prod": {"prices": {str(it["id"]): 1000 for it in _rec43["items"]}}}
_pp43 = prodmod.history_profit(_cfg43p, _rec43)
_pp43n = prodmod.history_profit({}, _rec43)
check(_rec43["profit"] is None and _pp43n["priced"] == 0 and _pp43 is not None
      and _pp43["priced"] == len([it for it in _rec43["items"] if it["recipe"]])
      and abs(_pp43["revenue"] - sum(1000 * it["total"] for it in _rec43["items"] if it["recipe"])) < 1e-6
      and prodmod.history_profit({}, {"items": []}) is None,
      "Histórico: o lucro de uma sessão salva sem preço aparece quando o preço de venda é informado depois (%s)"
      % (_pp43,))

# teste44: a linha do material não empurra mais as outras (o usuário: "o texto criações de semente.... ficou muito
# grande e empurrou todo o resto muito para a esquerda"): o texto é curto e a coluna da direita tem teto
check(prodmod.stock_right(12) == "criações" and prodmod.stock_right(1) == "criação"
      and prodmod.stock_right(0) == "criações"
      and prodmod.right_width([80, 120], 353, 40) == 120 and prodmod.right_width([20], 353, 40) == 40
      and abs(prodmod.right_width([80, 260], 353, 40) - 0.4 * 353) < 1e-9,
      "widget em produção: \"Material para N criações\" e a coluna da direita até 40%% da linha (%s)"
      % (prodmod.right_width([80, 260], 353, 40),))

# teste44: os sons dos avisos de buff (o usuário: "o barulho dos procs podendo ao começar e ao acabar"): um som ao
# começar e outro ao acabar por buff; quem vem do teste43 fica com o sino nos avisos que tinha
_cfg44 = {"prod": {"alert_sound": True,
                   "alert_rules": {"122": dict(when="end", before=30), "245": dict(when="before", before=60),
                                   "10": dict(when="start", before=30)}}}
_s44 = prodmod.alert_sounds(_cfg44)
_cfg44m = {"prod": {"alert_sound": False, "alert_rules": {"122": dict(when="end", before=30)}}}
_s44m = prodmod.alert_sounds(_cfg44m)
prodmod.set_alert_sound(_cfg44, 122, start="bipe2", end="file:meu som.mp3", tone="grave")
prodmod.set_alert_sound(_cfg44, 10, start="nao existe")
_s44b = prodmod.alert_sounds(_cfg44)
_v44 = prodmod.alert_voices(_s44b, {122: 5000, 245: 61000}, {245: 59000, 10: 240000},
                            prodmod.alert_events(prodmod.alert_rules(_cfg44), {122: 5000, 245: 61000},
                                                 {245: 59000, 10: 240000}))
_v44b = prodmod.alert_voices(_s44b, {}, {122: 600000})
check(_s44[122] == dict(start="", end="sino", tone="agudo") and _s44[245]["end"] == "sino"
      and _s44[10] == dict(start="sino", end="", tone="agudo") and _s44[246] == dict(start="", end="", tone="agudo")
      and _s44m[122] == dict(start="", end="", tone="agudo")
      and _s44b[122] == dict(start="bipe2", end="file:meu som.mp3", tone="grave") and _s44b[10]["start"] == ""
      and sorted(_v44) == sorted([("file:meu som.mp3", "grave"), ("sino", "agudo")])
      and _v44b == [("bipe2", "grave")]
      and prodmod.alert_rules(_cfg44)[122] == ("end", 30),
      "avisos de buff: um som ao começar e outro ao acabar (o de acabar também no \"antes de acabar\"); o sino de "
      "antes continua para quem tinha o som ligado (%s)" % (_v44,))

# teste45: o "Dia comum de trabalho" (o usuário: "Vamos criar um cartão simples para sessão pouco especiais"): a sessão
# de produção sem nenhum outro destaque ganha ele no lugar do resumo genérico; com outro destaque, não
_hl45 = session.highlights(_rc3, {}, records=[])
_hl45b = [h["key"] for h in session.highlights(_rc2, {}, records=_r2)]
_wd45 = _hl45[0] if _hl45 else {}
check([h["key"] for h in _hl45] == ["workday"] and "workday" not in _hl45b and _wd45.get("fx") == "workday"
      and "Bate o ponto" in (_wd45.get("sub") or "") and (_wd45.get("scene") or {}).get("n", 0) > 0
      and session.hl_text("workday")[0] == "Dia comum de trabalho"
      and session.highlights(_rc3, {"session_hl_off": ["workday"]}, records=[]) == []
      and session.sample_card_for({}, "workday")["hl"][1:] == [],
      "Dia comum de trabalho: só na sessão de produção sem nenhum outro destaque (%s; a de 12 min: %s)"
      % (_wd45.get("sub"), _hl45b))

# teste45: o recorde pessoal da produção só contra outro dia (o usuário: "esse cartão só deveria aparecer
# comparativamente a outro dia. Nunca pela primeira vez"): a de 13 min no mesmo dia da de 12 só guarda o número; a de
# 14 min no dia seguinte comemora contra a de 13
_rc4 = combat_of(fr.build(ME, _long_prod(13))[0])
_rc4.path, _rc4.session.recorded_at = "d.rrf", (2026, 11, 26, 20, 0, 0)
_r4 = session.update_records(_rc4, _rcfg)
_rc5 = combat_of(fr.build(ME, _long_prod(14))[0])
_rc5.path, _rc5.session.recorded_at = "e.rrf", (2026, 11, 27, 9, 0, 0)
_r5 = session.update_records(_rc5, _rcfg)
# teste46 ("Na caça também"): o maior golpe numa gravação do mesmo dia só guarda o número; no dia seguinte, um maior
# ainda comemora contra ele
ep_hit2 = []
for i in range(0, 25):
    aid = 53700 + i
    ep_hit2 += [(i * 10000, fr.spawn(aid, "mob", 1124, "Goblin")), (i * 10000 + 300, fr.skill_damage(ME, aid, 12000)),
                (i * 10000 + 400, fr.vanish(aid, 1))]
c46b = combat_of(fr.build(ME, ep_hit, xp=(7212, 0, 10 ** 9))[0])
c46b.path, c46b.session.recorded_at = os.path.join("x", "b46.rrf"), (2026, 11, 20, 18, 0, 0)
c46c = combat_of(fr.build(ME, ep_hit2, xp=(7212, 0, 10 ** 9))[0])
c46c.path, c46c.session.recorded_at = os.path.join("x", "c46.rrf"), (2026, 11, 21, 9, 0, 0)
_cfg46 = {}
_h46 = [session.update_records(x, _cfg46) for x in (c_r1, c46b, c46c)]
check(_h46[0] == [] and _h46[1] == [] and [r[:3] for r in _h46[2]] == [("hit", 12000.0, 9000.0)],
      "recorde de caça: o golpe maior no mesmo dia só guarda o número; no dia seguinte comemora (%s)" % (_h46,))
check(_r4 == [] and [r[0] for r in _r5] == ["ptotal"] and tuple(_r5[0][1:3]) == (168.0, 156.0)
      and session.rec_day((2026, 11, 27, 16, 15, 1)) == "2026-11-27" and session.rec_day("") is None
      and session.rec_day("2026-11-05 10:00") == "2026-11-05",
      "recorde pessoal da produção: no mesmo dia só guarda o número; no dia seguinte comemora (%s / %s)" % (_r4, _r5))

# teste45: o "Erva uma vez" (mais de 5.000 plantas, raízes e ervas: a metade das 10.590 da sessão de Frascos de
# Terrário do usuário) e as cores do Manipular Poção 70% menos exigentes que as do Elixir Dourado
_f45 = dict(potion_x=0, invested=None, spent=0, elixirs=0, profit=0, priced=False, food=0, fails=0, heavy=0,
            craft_share=None, span=0, elixir=None, herbs=5001, herb_items=[6217, 1033])
_h45 = session.prod_hls(_rc3, _f45, set(session.PROD_KEYS), "s")
_h45b = session.prod_hls(_rc3, dict(_f45, herbs=5000), set(session.PROD_KEYS), "s")
check(list(_h45) == ["herbs"] and _h45["herbs"]["fx"] == "herb_tale" and "reputação" in _h45["herbs"]["sub"]
      and _h45["herbs"]["scene"]["items"] == [6217, 1033] and _h45b == {}
      and session.hl_text("herbs")[0] == "Erva uma vez" and "5.000" in session.hl_text("herbs")[1]
      and {6217, 6210, 6211, 1033, 507} <= prodmod.HERBS and not {713, 7137, 607, 921} & prodmod.HERBS,
      "Erva uma vez: mais de 5.000 plantas, raízes e ervas (%s)" % (_h45.get("herbs", {}).get("sub"),))
# teste47: ao fundo da cena, o líder da tribo que vende a maior parte das plantas gastas (browiki, Reputação)
_hg47 = session.prod_hls(_rc3, dict(_f45, herb_tribe="goblin"), {"herbs"}, "s")
check(_h45["herbs"]["scene"]["mob"] == 1190 and _hg47["herbs"]["scene"]["mob"] == 1299
      and "label" not in _h45["herbs"]["scene"]
      and prodmod.herb_tribe({6217: 5000, 6210: 2000, 1033: 1590}) == "orc"
      and prodmod.herb_tribe({509: 3000, 6217: 100}) == "goblin" and prodmod.herb_tribe({6210: 10}) == "orc"
      and 576 in prodmod.HERBS,
      "Erva uma vez: o Senhor dos Orcs (raiz, flor, fruta espinhosa, mandrágora) ou o Líder Goblin (as ervas) ao fundo")
# os preços de NPC da Divine Pride (lojas de sempre; as coreanas do paramk e as tribos ficam de fora)
check(prodmod.price({}, 6248)[0] == 750 and prodmod.price({}, 7453) == (525, "npc") and prodmod.price({}, 969)[0] == 200000
      and prodmod.price({}, 970) == (None, None) and prodmod.price({}, 6217) == (None, None)
      and prodmod.price({}, 501, discount=24)[0] == 7 and prodmod.price({}, 717)[0] == 450
      and prodmod.price({}, prodmod.MIX_BOWL)[0] == 250,
      "Bancada: preços de NPC das lojas de sempre (Divine Pride), com o desconto")
_terr = next(r[0] for r in prodmod.RECIPES if r[1] == prodmod.BIONIC)
check(abs(prodmod.item_factor({}, _terr) - 0.3) < 1e-9 and prodmod.item_factor({}, 1100005) == 1.0
      and [prodmod.rate_level({}, v, _terr) for v in (361, 360, 240, 239)] == ["good", "mid", "mid", "bad"]
      and abs(prodmod.slow_factor({"prod": {"slow_pct": 50}}) - 0.5) < 1e-9
      and abs(prodmod.slow_factor({"prod": {"slow_pct": 100}}) - 0.05) < 1e-9,
      "cores do Manipular Poção: 70%% a menos que o Elixir Dourado (verde acima de 360, vermelho abaixo de 240; %s)"
      % _terr)

# teste50: a divisão igual da EXP do grupo (os replays de farm em grupo: o Guardião bate e o Cardeal, a Diva e a
# Cientista só buffam e pegam a XP): com ela ligada, cada abate do grupo vale a parte do grupo x (1 + 20% por membro
# além do primeiro) / membros no mapa, e quem não bateu também recebe; desligada, só o abate com golpe próprio
def _even50(mode, killer, members):
    ev = [(0, fr.group_exp(mode))]
    for k, m in enumerate(members):
        ev += [(5 + k, fr.spawn(m, "pc", 4256, "Membro%d" % k)),
               (10 + k, fr.party_member(m, "Membro%d" % k, "prt_fild08", 4256, 200)),
               (20 + k, fr.party_hp(m, 1000, 1000))]
    for i in range(6):
        aid = 54100 + i
        ev += [(1000 + i * 3000, fr.spawn(aid, "mob", 1002, "Poring")),
               (1500 + i * 3000, fr.skill_damage(killer, aid, 9000)), (1600 + i * 3000, fr.vanish(aid, 1))]
        ev += [(1700 + i * 3000, fr.party_hp(m, 1000, 1000)) for m in members]
    return combat_of(fr.build(ME, ev, xp=(7213, 0, 10 ** 9))[0])


_m50 = [54201, 54202, 54203]
_s50 = lambda cc: sum(r["xp"] for r in xpmod.kills(cc)[0])   # noqa: E731
_on, _off = _even50(1, ME, _m50), _even50(0, ME, _m50)
_leech, _leech_off = _even50(1, 54201, _m50), _even50(0, 54201, _m50)
_b50 = _s50(_off)                    # os 6 Porings só de quem grava (com a penalidade de nível)
check(_b50 > 0 and abs(_s50(_on) - _b50 * 1.6 / 4) < 1e-6
      and abs(_s50(_leech) - _b50 * 1.6 / 4) < 1e-6 and _s50(_leech_off) == 0
      and xpmod.party_on_map(_on, 5000) == 4 and xpmod.kills(_on)[0][0]["members"] == 4,
      "divisão igual: 4 no mapa, cada um com 40%% da XP do abate (160%% / 4), mesmo sem bater; desligada, só o "
      "próprio abate (%s / %s / %s / %s de %s)" % (_s50(_on), _s50(_off), _s50(_leech), _s50(_leech_off), 6 * _b50))


# teste54: quem está no mapa na divisão igual (o usuário: "Os outros jogadores só precisam estar no mesmo mapa para a
# XP ser dividida"). Sem a lista do grupo, o membro que deu sinal uma vez e ficou parado (o leech) continua contando;
# a lista diz quem saiu do mapa, quem saiu do jogo e quem chegou depois; quem some da lista inteira saiu do grupo; e
# depois que quem grava troca de mapa, só conta quem está no mapa novo
def _map54(extra, t_kill):
    ev = [(0, fr.group_exp(1))]
    for k, m in enumerate((54301, 54302, 54303)):
        ev += [(5 + k, fr.spawn(m, "pc", 4256, "Membro%d" % k)), (20 + k, fr.party_pos(m, 50, 50))]
    ev += extra
    ev += [(t_kill, fr.spawn(54400, "mob", 1002, "Poring")), (t_kill + 500, fr.skill_damage(ME, 54400, 9000)),
           (t_kill + 600, fr.vanish(54400, 1))]
    return combat_of(fr.build(ME, sorted(ev, key=lambda e: e[0]), xp=(7213, 0, 10 ** 9))[0])


_p54 = lambda cc: xpmod.kills(cc)[0][0]["members"]   # noqa: E731
_still = _map54([], 600000)                                          # parados 10 min, sem lista: os 4 contam
_left = _map54([(300000, fr.party_member(54301, "Membro0", "prt_fild09", 4256, 200))], 600000)   # um foi para outro mapa
_off54 = _map54([(300000, fr.party_member(54302, "Membro1", "prt_fild08", 4256, 200, online=False))], 600000)
_late = _map54([(300000, fr.party_member(54304, "Novo", "prt_fild08", 4256, 200)),
                (301000, fr.party_pos(54304, 60, 60))], 600000)       # chegou aos 5 min: 5 no mapa
_early = _map54([(300000, fr.party_member(54304, "Novo", "prt_fild08", 4256, 200)),
                 (301000, fr.party_pos(54304, 60, 60))], 200000)       # o abate antes de ele chegar: 4
_quit = _map54([(300000, fr.party_list([(ME, "Tester", "prt_fild08"), (54301, "Membro0", "prt_fild08"),
                                        (54302, "Membro1", "prt_fild08")]))], 600000)   # o 54303 saiu do grupo
_moved = _map54([(300000, fr.map_move("prt_fild09", 100, 100))], 600000)   # quem grava foi para outro mapa sozinho
check([_p54(cc) for cc in (_still, _left, _off54, _late, _early, _quit, _moved)] == [4, 3, 3, 5, 4, 3, 1],
      "divisão igual: quem está no mesmo mapa (parado 10 min continua; foi para outro mapa, saiu do jogo ou do grupo "
      "sai; quem chegou entra; quem grava mudou de mapa sozinho: 1) %s"
      % [_p54(cc) for cc in (_still, _left, _off54, _late, _early, _quit, _moved)])


# o grupo no cabeçalho da gravação (container 7, bloco 4015): o mapa de cada membro desde o instante 0, sem nenhum
# sinal; o offline e quem está em outro mapa não contam; a posição no mapa novo que o jogo manda logo depois de uma
# troca de mapa não põe o membro de volta
_tmp54 = tempfile.mkdtemp()


def _ros54(extra, party, name):
    """O replay de teste aberto como o programa abre (ReplayFile: o cabeçalho com o grupo entra pelo poll)."""
    ev = [(0, fr.group_exp(1))] + extra
    ev += [(600000, fr.spawn(54400, "mob", 1002, "Poring")), (600500, fr.skill_damage(ME, 54400, 9000)),
           (600600, fr.vanish(54400, 1))]
    path = os.path.join(_tmp54, name)
    with open(path, "wb") as f:
        f.write(fr.build(ME, sorted(ev, key=lambda e: e[0]), xp=(7213, 0, 10 ** 9), party=party)[0])
    rf54 = meter.ReplayFile(path, 15000)
    rf54.poll(max_bytes=1 << 30)
    return rf54.combat


_ros = [(ME, "Tester", "prt_fild08"), (54501, "Parado", "prt_fild08"), (54502, "Longe", "prt_fild08"),
        (54503, "Cidade", "prontera"), (54504, "Dormindo", "")]
_r54 = _ros54([], _ros, "grupo1.rrf")
# teste55: a divisão de EXP do cabeçalho vale desde o instante 0; a volta para individual na saída troca depois dela;
# sem o bloco no cabeçalho, continua o primeiro aviso desde o começo. E a troca de servidor de mapa é troca de mapa
_sh1 = combat_of(fr.build(ME, [(1000, fr.spawn(ME + 1, "pc", 4256, "X"))], party_exp=1)[0])
_sh2 = combat_of(fr.build(ME, [(55300, fr.group_exp(0))], party_exp=1)[0])
_sh3 = combat_of(fr.build(ME, [(55300, fr.group_exp(0))])[0])
_srv = combat_of(fr.build(ME, [(100000, fr.server_move("auction_02", 43, 21)),
                               (200000, fr.map_move("prt_fild08", 100, 100))])[0])
check([_sh1.share_at(0), _sh1.share_at(900000), _sh2.share_at(10000), _sh2.share_at(60000), _sh3.share_at(10000)]
      == [1, 1, 1, 0, 0] and [m for _s, _e, m in _srv.map_spans()] == ["prt_fild08", "auction_02", "prt_fild08"],
      "divisão de EXP do cabeçalho desde o começo (e a volta para individual na saída); troca de servidor de mapa "
      "(0x0ac7) conta como troca de mapa: %s %s" % (
          [_sh1.share_at(0), _sh1.share_at(900000), _sh2.share_at(10000), _sh2.share_at(60000), _sh3.share_at(10000)],
          [m for _s, _e, m in _srv.map_spans()]))


# teste56: a leitura da XP digitada (o % da barra do jogo) é um ponto de XP conhecida. O aviso pede com 5 min de farm
# num mapa sem medida e para quando a medida fica boa; a correção desta gravação usa o trecho do começo até a leitura
# (×2,0 aqui: a XP real é o dobro da lista); o nível mostrado parte dela; o trecho vira medida do mapa; a precisão sai
# das casas digitadas; apagar as leituras volta ao que era
def _read56(need=100000):
    ev = []
    for i in range(12):
        aid = 56100 + i
        ev += [(10000 + i * 60000, fr.spawn(aid, "mob", 1002, "Poring")),
               (10500 + i * 60000, fr.skill_damage(ME, aid, 9000)), (10600 + i * 60000, fr.vanish(aid, 1))]
    c56 = combat_of(fr.build(ME, ev, xp=(7213, 1000, need), map_name="tst_fild56")[0])     # mapa sem medida
    c56.path = os.path.join(tempfile.gettempdir(), "leitura56.rrf")
    c56.finished = False          # gravando agora: o aviso da leitura só aparece ao vivo
    return c56


_c56 = _read56(5000)                  # a barra anda rápido: em 12 min passou de 2,5% (teste65: pede aí)
_cfg56 = {}
_want56 = xpmod.reading_wanted(_c56, _cfg56)
_l56 = xpmod.estimate(_c56, xpmod.calib_list(_cfg56), (0, _c56.now))["kill_xp"]
_pct56 = 100.0 * (1000 + 2 * _l56) / 5000
xpmod.add_reading(_c56, _cfg56, _c56.now, 240, round(_pct56, 4), xpmod.reading_res("%.4f" % _pct56))
_sc56 = xpmod.session_correction(_c56, _cfg56)
_pr56 = xpmod.progress(_c56, _cfg56)
_seg56 = [s for s in xpmod.exact_segments(_c56, _cfg56) if s[3].startswith("leitura")]
_after56 = xpmod.reading_wanted(_c56, _cfg56)
xpmod.drop_readings(_c56, _cfg56)
check(_want56 and not _after56 and _l56 > 0 and _sc56 is not None and abs(_sc56[0] - 2.0) < 0.01
      and _sc56[2] == "leitura" and abs(_pr56["pct"] - _pct56) < 0.001 and len(_seg56) == 1
      and xpmod.session_correction(_c56, _cfg56) is None
      and [xpmod.reading_res(x) for x in ("28,9", "28,93", "28")] == [0.1, 0.01, 1.0],
      "leitura da XP: pede quando a barra andou 2,5%% e para depois; correção ×%s pela leitura; nível %s%% (digitado "
      "%s%%); "
      "%d trecho(s) para o mapa; apagar volta ao que era" % (
          _sc56 and round(_sc56[0], 4), _pr56 and round(_pr56["pct"], 4), round(_pct56, 4), len(_seg56)))
# a incerteza: com uma casa (0,1%), a leitura mede com ±0,05% do nível; num trecho que rendeu ~1% do nível, ~±5%
_c56b = _read56(5000)
_cfg56b = {}
_pct56b = 100.0 * (1000 + 2 * _l56) / 5000
xpmod.add_reading(_c56b, _cfg56b, _c56b.now, 240, round(_pct56b, 1), xpmod.reading_res("%.1f" % _pct56b))
_ch56 = xpmod.reading_chains(_c56b, _cfg56b)
_u56 = 0.05 / 100 * 5000 / _ch56[0][2] if _ch56 else None
check(_ch56 and abs(_ch56[0][3] - _u56) < 1e-9,
      "leitura da XP com uma casa: incerteza = meio décimo de %% do nível ÷ o que o trecho rendeu (%s)"
      % (_ch56 and round(_ch56[0][3], 4)))
# a medida é por mapa de farm: 12 min num mapa (leitura firme no fim), troca para outro mapa e 12 min nele. No mapa
# novo o aviso pede de novo (a medida do primeiro não vale ali); o trecho medido não atravessa a troca; duas leituras
# no mapa novo medem ele sozinho; uma ida à cidade e volta ao mesmo mapa não corta
def _read56m(back=False):
    ev = []
    for i in range(24):
        aid = 56200 + i
        t = 10000 + i * 60000 + (60000 if i >= 12 else 0)
        ev += [(t, fr.spawn(aid, "mob", 1002, "Poring")), (t + 500, fr.skill_damage(ME, aid, 9000)),
               (t + 600, fr.vanish(aid, 1))]
    ev.append((12 * 60000 + 30000, fr.map_move("prontera" if back else "tst_fild57", 100, 100)))
    if back:
        ev.append((12 * 60000 + 50000, fr.map_move("tst_fild56", 100, 100)))
    c = combat_of(fr.build(ME, sorted(ev, key=lambda e: e[0]), xp=(7213, 1000, 100000), map_name="tst_fild56")[0])
    c.path = os.path.join(tempfile.gettempdir(), "leitura56m%d.rrf" % back)
    c.finished = False
    return c


def _xp_at(c, t):
    """O % do nível no instante t com a XP real = 2 × a da lista (duas casas)."""
    lst = xpmod.estimate(c, xpmod.calib_list({}), (0, t))["kill_xp"]
    return round(100.0 * (1000 + 2 * lst) / 100000, 2)


_cm = _read56m()
_cfgm = {}
_ta = 12 * 60000                        # leitura no fim do primeiro mapa
xpmod.add_reading(_cm, _cfgm, _ta, 240, _xp_at(_cm, _ta), 0.01)
_cutm = xpmod._farm_cuts(_cm)
_wantm = xpmod.reading_wanted(_cm, _cfgm)            # no mapa novo, 12 min de farm nele: pede de novo
_tb1, _tb2 = 14 * 60000, _cm.now                     # duas leituras no mapa novo
xpmod.add_reading(_cm, _cfgm, _tb1, 240, _xp_at(_cm, _tb1), 0.01)
xpmod.add_reading(_cm, _cfgm, _tb2, 240, _xp_at(_cm, _tb2), 0.01)
_chm = xpmod.reading_chains(_cm, _cfgm)
_mapsm = [xpmod._kill_map(_cm, a, b) for a, b, _g, _u in _chm]
_scm = xpmod.session_correction(_cm, _cfgm)
_stm = xpmod.reading_state(_cm, _cfgm)
_cb = _read56m(back=True)
check(len(_cutm) == 1 and _wantm and len(_chm) == 2 and _mapsm == ["tst_fild56", "tst_fild57"]
      and _chm[0][1] == _ta and _chm[1][0] == _tb1 and _scm and abs(_scm[0] - 2.0) < 0.01
      and _stm["n"] == 2 and _stm["u"] is not None and abs(_stm["u"] - 10.0 / _chm[1][2]) < 1e-9
      and not xpmod.reading_wanted(_cm, _cfgm) and xpmod._farm_cuts(_cb) == [],
      "leitura da XP por mapa de farm: no mapa novo pede de novo; trechos %s nos mapas %s (o do mapa novo, entre duas "
      "leituras: ±%s); correção ×%s; ida à cidade e volta não corta (%s)" % (
          [(a // 1000, b // 1000) for a, b, _g, _u in _chm], _mapsm, _stm["u"] and round(_stm["u"], 4),
          _scm and round(_scm[0], 3), xpmod._farm_cuts(_cb)))
# teste57/58: num grupo com a divisão igual e outros membros no mapa, os abates dos membros fora da tela não aparecem
# (o cardeal que só buffa sobe de XP com eles). A leitura nesse trecho não entra na correção da gravação, não vira
# medida do mapa (só fica no registro, marcada) e não decide o evento do servidor (a XP o dobro da lista aqui pareceria
# um evento de +100%); sozinho, decide
_ros57 = [(ME, "Tester", "tst_fild57"), (57501, "Cardeal", "tst_fild57"), (57502, "Outro", "tst_fild57")]


def _party57(even):
    ev = [(0, fr.group_exp(1 if even else 0))]
    for i in range(12):
        aid = 57100 + i
        ev += [(10000 + i * 60000, fr.spawn(aid, "mob", 1002, "Poring")),
               (10500 + i * 60000, fr.skill_damage(ME, aid, 9000)), (10600 + i * 60000, fr.vanish(aid, 1))]
    for i in range(40):            # teste65: quem grava parado; o "Outro" anda longe (sai para matar fora da tela)
        ev += [(i * 20000, fr.stop(ME, 30, 30)),
               (i * 20000 + 1, fr.party_pos(57502, 120 + (i * 9) % 60, 140 + (i * 7) % 60))]
    path = os.path.join(_tmp54, "grupo57_%d.rrf" % even)
    with open(path, "wb") as f:
        f.write(fr.build(ME, sorted(ev, key=lambda e: e[0]), xp=(7213, 1000, 100000), party=_ros57,
                         map_name="tst_fild57")[0])
    rf = meter.ReplayFile(path, 15000)
    rf.poll(max_bytes=1 << 30)
    c = rf.combat
    c.finished = False
    cfg = {}
    lst = xpmod.estimate(c, xpmod.calib_list(cfg), (0, c.now))["kill_xp"]
    xpmod.add_reading(c, cfg, c.now, 240, round(100.0 * (1000 + 2 * lst) / 100000, 2), 0.01)
    return c, cfg


_g57, _gcfg57 = _party57(True)
_s57, _scfg57 = _party57(False)
_gsc57 = xpmod.session_correction(_g57, _gcfg57)
_age57, xpmod.MAX_AGE_S = xpmod.MAX_AGE_S, None           # as gravações dos testes são antigas
_gev57 = xpmod.detect_server(_g57, dict(_gcfg57))
_sev57 = xpmod.detect_server(_s57, dict(_scfg57))
xpmod.MAX_AGE_S = _age57
xpmod.calibrate(_g57, _gcfg57, None, live=False)
xpmod.calibrate(_s57, _scfg57, None, live=False)
_gfr57 = [x[6] for x in _gcfg57.get("xp_corr", {}).get(str(_g57.session.gid), {}).get("samples", [])]
_sfr57 = [x[6] for x in _scfg57.get("xp_corr", {}).get(str(_s57.session.gid), {}).get("samples", [])]
_glog57 = [x for x in (_gcfg57.get("xp_learn") or {}).get("measures", []) if x.get("party")]
check(xpmod._even_in(_g57, 0, _g57.now) and not xpmod._even_in(_s57, 0, _s57.now) and _gsc57 is None
      and _gev57 is None and _sev57 == 100 and _gfr57 == [] and _sfr57 == [0] and len(_glog57) == 1
      and not xpmod._log_samples(_gcfg57),
      "leitura num grupo com a divisão igual: fora da correção da gravação (%s), não decide o evento (grupo %s, "
      "sozinho %s), não vira medida do mapa (grupo %s, sozinho %s) e fica no registro marcada, sem entrar nas "
      "previsões (%d)" % (_gsc57, _gev57, _sev57, _gfr57, _sfr57, len(_glog57)))
# teste58: modo passivo (o usuário: "ficar todo mundo na mesma tela não é uma realidade no ragnarok. Os membros do
# grupo saem pra matar longe do Cardeal"). O cardeal não bate e não vê abate nenhum em 30 min: num mapa de caça a
# faixa pede a leitura mesmo assim (na cidade não); três leituras de uma casa (50 XP por minuto) dão o ritmo, a XP do
# trecho, o nível de agora e o tempo até o próximo; o trecho não entra na correção e os avisos de gravar de novo somem
_ros58 = [(ME, "Cardeal", "prt_fild08"), (58501, "Matador", "prt_fild08"), (58502, "Outro", "prt_fild08")]


def _passive58(map_name="prt_fild08", seen=0):
    ros = [(a, n, map_name) for a, n, _m in _ros58]
    ev = [(0, fr.group_exp(1))]
    for i in range(31):                                   # os membros longe: só a posição no minimapa, a cada minuto
        ev.append((i * 60000, fr.party_pos(58501, 300 + (i * 13) % 50, 300 + (i * 11) % 50)))   # anda: mata longe
        ev.append((i * 60000, fr.stop(ME, 30, 30)))
    if seen:                                              # o membro perto aparece na tela
        ev.append((1000, fr.spawn(58502, "pc", 4256, "Outro")))
    for i in range(seen):                                 # abates que a gravação vê (de um membro perto)
        aid = 58100 + i
        t = 30000 + i * 120000
        ev += [(t, fr.spawn(aid, "mob", 1002, "Poring")), (t + 500, fr.skill_damage(58502, aid, 9000)),
               (t + 600, fr.vanish(aid, 1))]
    path = os.path.join(_tmp54, "passivo58_%s_%d.rrf" % (map_name, seen))
    with open(path, "wb") as f:
        f.write(fr.build(ME, sorted(ev, key=lambda e: e[0]), xp=(7213, 1000, 100000), party=ros,
                         map_name=map_name)[0])
    rf = meter.ReplayFile(path, 15000)
    rf.poll(max_bytes=1 << 30)
    c = rf.combat
    c.finished = False
    return c


_READS58 = ((600000, 1.5), (1200000, 2.0), (1800000, 2.5))     # 50 XP por minuto: 0,05% do nível
_p58 = _passive58()
_cfg58 = {}
_want58 = xpmod.reading_wanted(_p58, _cfg58)
_vis58 = xpmod.party_est(_p58, _cfg58, xpmod.estimate(_p58, _cfg58))
for _t58, _v58 in _READS58:
    xpmod.add_reading(_p58, _cfg58, _t58, 240, _v58, 0.1)
_rate58 = xpmod.party_rate(_p58, _cfg58)
_est58 = xpmod.party_est(_p58, _cfg58, xpmod.estimate(_p58, _cfg58))
_pr58 = xpmod.progress(_p58, _cfg58)
_eta58 = xpmod.time_to_level(_p58, _cfg58)[0]
_town58 = _passive58("prontera")
check(_p58.now == 1800000 and xpmod.party_now(_p58) and xpmod._party_in(_p58, 0, _p58.now) and _want58
      and _vis58.get("party") == "vistos" and _rate58 and abs(_rate58["rate"] * 60000 - 50) < 1e-6
      and abs(_rate58["u"] - 0.1) < 1e-9 and _est58.get("party") == "leituras"
      and abs(_est58["xp"] - 1500) < 1e-6 and abs(_est58["per_min"] - 50) < 1e-6
      and abs(_est58["per_hour_pct"] - 3.0) < 1e-6 and abs(_pr58["pct"] - 2.5) < 1e-6
      and _eta58 and abs(_eta58 / 60000.0 - 1950) < 1e-6 and not xpmod.reading_wanted(_p58, _cfg58)
      and xpmod.calibration_hint(_p58, _cfg58) is None and xpmod.session_correction(_p58, _cfg58) is None
      and xpmod.party_now(_town58) and not xpmod.reading_wanted(_town58, {}),
      "modo passivo: sem abate visto a faixa pede no mapa de caça (na cidade não); 3 leituras dão %s XP/min (±%s), "
      "%s XP no trecho, %s%% do nível agora e %s min até o próximo; fora da correção e sem aviso de gravar de novo" % (
          _rate58 and round(_rate58["rate"] * 60000, 3), _rate58 and round(_rate58["u"], 4), _est58.get("xp"),
          _pr58 and round(_pr58["pct"], 3), _eta58 and round(_eta58 / 60000.0, 1)))
# com abates vistos (12 de um membro perto), o trecho em grupo ainda não vira medida do mapa: a XP real é muito maior
# que a dos abates vistos (os longe não aparecem); só fica no registro, marcado
_k58 = _passive58(seen=12)
_kcfg58 = {}
for _t58, _v58 in _READS58:
    xpmod.add_reading(_k58, _kcfg58, _t58, 240, _v58, 0.1)
_kvis58 = xpmod.estimate(_k58, xpmod.calib_list(_kcfg58))["kill_xp"]
xpmod.calibrate(_k58, _kcfg58, None, live=False)
_klog58 = (_kcfg58.get("xp_learn") or {}).get("measures", [])
check(len(xpmod.kills(_k58)[0]) == 12 and 0 < _kvis58 < 1500 and not (_kcfg58.get("xp_corr") or {})
      .get(str(_k58.session.gid), {}).get("samples") and [x.get("party") for x in _klog58] == [1],
      "modo passivo: com %d abates vistos (%s XP pela lista, contra 1500 reais) o trecho não vira medida do mapa e "
      "fica no registro marcado (%s)" % (len(xpmod.kills(_k58)[0]), round(_kvis58), [x.get("party") for x in _klog58]))
# com a medida das leituras boa, o aviso de gravar de novo (calibration_hint) não aparece
_c56h = _read56()
_cfg56h = {}
check(xpmod.calibration_hint(_c56h, _cfg56h) is not None and
      (xpmod.add_reading(_c56h, _cfg56h, _c56h.now, 240, _xp_at(_c56h, _c56h.now), 0.01) or True)
      and xpmod.calibration_hint(_c56h, _cfg56h) is None and xpmod.reading_done(_c56h, _cfg56h),
      "leitura da XP: com a medida boa, o aviso de gravar de novo some (%s)" % xpmod.reading_state(_c56h, _cfg56h))
_r54c = _ros54([(300000, fr.party_leave(54501, "Parado"))], _ros, "grupo3.rrf")      # um saiu do grupo
_r54d = _ros54([(300000, fr.party_leave(ME, "Tester"))], _ros, "grupo4.rrf")         # quem grava saiu do grupo
check(_p54(_r54c) == 2 and _p54(_r54d) == 1,
      "divisão igual: quem sai do grupo (0x0105) deixa de contar; se quem grava sai, fica só ele (%s, %s)"
      % (_p54(_r54c), _p54(_r54d)))
_r54b = _ros54([(300000, fr.party_member(54502, "Longe", "payon", 4256, 200)),
                (301500, fr.party_pos(54502, 43, 21))], _ros, "grupo2.rrf")   # saiu; a posição no mapa novo chega
check(_p54(_r54) == 3 and _p54(_r54b) == 2 and sorted(_r54.party) == [54501, 54502, 54503, 54504]
      and [(m["aid"], m["map"], m["online"]) for m in rrf.party_at_start(rrf.Header(fr.build(ME, [], party=_ros)[0]),
                                                                          fr.build(ME, [], party=_ros)[0])]
      == [(ME, "prt_fild08", True), (54501, "prt_fild08", True), (54502, "prt_fild08", True),
          (54503, "prontera", True), (54504, "", False)],
      "divisão igual: o grupo do cabeçalho (2 no mapa sem nenhum sinal + quem grava = 3; um foi para outro mapa e a "
      "posição dele lá não o traz de volta: 2) %s %s" % (_p54(_r54), _p54(_r54b)))

# teste59: a Caça de MVPs. A leitura: o Espelho Convexo (0x0293: vivo com a posição, ou morto com o tempo para
# renascer), o teleporte de quem grava no mesmo mapa, como o MVP sumiu (3 = teleportou) e o túmulo (NPC 565: onde ele
# morreu e, no clique, a hora: \x1cAw\x1d15\x1d23\x1c, como no testetumulo.rrf)
import hunt as huntmod  # noqa: E402
import history as histmod  # noqa: E402


def _hstep(s, c):
    """A caça lê a gravação aos poucos (até STEP_BUDGET_S por chamada): aqui, até ficar em dia."""
    out = []
    for _i in range(10000):
        out += s.step(c)
        if s.hunt() is not None and s.caught_up():
            break
    return out


def _mirror59(kind, x, y, h1=0, m1=0):
    return struct.pack("<HBii4h51s", rrf.P_BOSS_INFO, kind, x, y, h1, m1, 0, 0, b"\x1cuokB\x1c")


def _say59(npc, text):
    return struct.pack("<HHI", rrf.P_NPC_SAY, 8 + len(text) + 1, npc) + text + b"\x00"


huntmod._MAPS["tst_caca"] = huntmod.MapData("tst_caca", 100, 100, bytes([1]) * 10000)
huntmod._MAPS["tst_caca_t"] = huntmod.MapData("tst_caca_t", 100, 100, bytes([1]) * 10000)
huntmod._BOSSES.update({"tst_caca": [1785], "": []})          # o chefe do mapa inventado no /navi
_ev59 = [(0, fr.stop(ME, 30, 30))] + [(i * 1000, fr.stop(ME, 30, 30)) for i in range(1, 41)]
_ev59 += [(42000, fr.spawn(59001, "mob", 1785, "Atroce", boss=True, pos=(80, 80))), (45000, fr.vanish(59001, 0)),
          (60000, _mirror59(2, 20, 70)), (61000, _mirror59(1, 21, 70)),
          (62000, fr.map_move("tst_caca", 60, 10)), (63000, fr.map_move("tst_caca", 90, 90))]
_c59 = combat_of(fr.build(ME, _ev59, map_name="tst_caca")[0])
check([(k, x, y) for _t, k, x, y, _tm, _n in _c59.boss_info] == [(2, 20, 70), (1, 21, 70)]
      and _c59.teleports == [62000, 63000] and list(_c59.sight_out.values()) == [[(45000, 0)]]
      and rrf.parse_boss_info(_mirror59(3, 0, 0, 1, 5))[:4] == (3, 0, 0, (1, 5, 0, 0)),
      "caça: o Espelho (vivo/morto), os teleportes no mesmo mapa e o sumiço do chefe são lidos")
_cfg59 = {}
_s59 = huntmod.Session(_cfg59)
_s59.step(_c59)
_s59.loaders["tst_caca"]._thread.join()
_e59 = [e for _t, e, _m in _hstep(_s59, _c59)]
_h59 = _s59.hunt()
_now59 = _s59.base + _c59.now / 1000.0
_p59 = _h59.probs(_now59)
_n59 = sum(1 for v in _h59.wf if v)
_z59 = _h59.zones(_p59)
check(_e59 == ["seen", "mirror"] and _h59.targets == {1785} and _h59.status(_now59) == "live"
      and _s59.teleports == 2 and _h59.teleports == 2 and _h59.mirror_uses == 1
      and _p59[_h59.block_of(30, 30)] * _n59 < 0.05 and _p59[_h59.block_of(21, 70)] * _n59 > 50
      and _z59 and max(abs(_z59[0][0] - 21), abs(_z59[0][1] - 70)) <= 2 and _z59[0][2] > 0.9,
      "caça: a tela queima (×%.2f onde quem grava ficou), o Espelho concentra a chance (×%.0f) e a zona sugerida é "
      "ali (%s); acontecimentos %s" % (_p59[_h59.block_of(30, 30)] * _n59, _p59[_h59.block_of(21, 70)] * _n59,
                                       _z59[:1], _e59))
# a Maya teleporta sozinha (o Divine Pride: 5% a cada 5 s); o sumiço "teleportou" sem quem grava ter teleportado é um
# salto (ela pode estar em qualquer lugar); o Espelho diz morto e quando volta; na hora, a caça recomeça
huntmod._BOSSES["tst_caca_t"] = [1147]
_c59t = combat_of(fr.build(ME, _ev59[:41] + [(42000, fr.spawn(59002, "mob", 1147, "Maya", boss=True, pos=(80, 80))),
                                             (44000, fr.vanish(59002, 3)), (70000, _mirror59(3, 0, 0, 0, 30))],
                           map_name="tst_caca_t")[0])
_cfg59t = {}
_s59t = huntmod.Session(_cfg59t)
_s59t.step(_c59t)
_s59t.loaders["tst_caca_t"]._thread.join()
_e59t = [e for _t, e, _m in _hstep(_s59t, _c59t)]
_h59t = _s59t.hunt()
_now59t = _s59t.base + _c59t.now / 1000.0
_dead59 = _h59t.status(_now59t)
_c59t.now += 1000
_h59t.dead["until"] = _now59t                 # a hora de renascer passou
_e59t2 = [e for _t, e, _m in _hstep(_s59t, _c59t)]
check(_h59t.teleporter and "teleporters" not in _cfg59t["hunt"] and _h59t.jumps == 1 and _e59t == ["seen", "dead"]
      and _dead59 == "dead" and _e59t2 == ["respawn"] and _h59t.status(_now59t + 1) == "respawn"
      and all(s is None for s in _h59t.seen),
      "caça: a Maya teleporta sozinha (Divine Pride) e o sumiço dela teleportando é um salto; o Espelho diz morto (%s) "
      "e na hora de renascer a caça recomeça" % _dead59)
# o túmulo: no fluxo (aparecer) e a conversa com a hora; com o tempo para renascer marcado, quando ele volta
_ev59b = [(0, fr.stop(ME, 30, 30)), (1000, fr.spawn(59100, "npc", 565, "Túmulo", pos=(40, 32))),
          (3000, _say59(59100, b"\x1cBQ\x1d\x1cuokB\x1c\x1c")), (3001, _say59(59100, b"\x1cAg\x1c")),
          (3002, _say59(59100, b"\x1cAw\x1d23\x1d11\x1c")), (3003, _say59(59100, b"\x1cBA\x1c")),
          (3004, _say59(59100, b"Fulano")), (20000, fr.stop(ME, 30, 30))]
_c59b = combat_of(fr.build(ME, _ev59b, map_name="tst_caca")[0])
_tb59 = _c59b.tombs.get(59100) or {}
_cfg59b = {"hunt": {"respawn": {"1785": 60}, "target": {}}}
_s59b = huntmod.Session(_cfg59b)
_s59b.step(_c59b)
_s59b.loaders["tst_caca"]._thread.join()
_h59b = None
_e59b = [e for _t, e, _m in _hstep(_s59b, _c59b)]
_h59b = _s59b.hunt()
import datetime as _dt59  # noqa: E402
_died59 = _dt59.datetime.fromtimestamp(_h59b.dead["t"]).strftime("%H:%M") if _h59b and _h59b.dead else None
check(_tb59.get("pos") == (40, 32) and _tb59.get("died") == (23, 11) and _tb59.get("name") == "\x1cuokB\x1c"
      and rrf.tomb_say(_say59(1, b"\x1cAw\x1d15\x1d23\x1c"))[2] == (15, 23)
      and _h59b is not None and _h59b.tomb == (40, 32) and _died59 == "23:11"
      and _h59b.dead["until"] - _h59b.dead["t"] == 3600 and _e59b == ["dead", "tomb"],
      "caça: o túmulo (NPC 565) diz onde o MVP morreu e, no clique, a hora (%s); com 60 min marcados, quando volta"
      % _died59)
# o .gat: 1 e 5 não são andáveis
_gat59 = b"GRAT\x01\x02" + struct.pack("<ii", 3, 2) + b"".join(struct.pack("<ffffI", 0, 0, 0, 0, t)
                                                                 for t in (0, 1, 5, 3, 2, 6))
check(huntmod.parse_gat(_gat59) == (3, 2, bytes([1, 0, 0, 1, 1, 1])),
      "caça: o .gat lido (tipos 1 e 5 não andáveis)")
# os históricos: o resumo do farm (12 abates com XP) e o da caça
_f59 = combat_of(fr.build(ME, [x for i in range(12) for x in (
    (10000 + i * 60000, fr.spawn(59200 + i, "mob", 1002, "Poring")),
    (10500 + i * 60000, fr.skill_damage(ME, 59200 + i, 9000)), (10600 + i * 60000, fr.vanish(59200 + i, 1)))],
    xp=(7213, 1000, 100000), map_name="prt_fild08")[0])
_fr59 = histmod.farm_record(_f59, {})
_few59 = histmod.farm_record(combat_of(fr.build(ME, _ev59[:3], map_name="prt_fild08")[0]), {})
_hrs59 = histmod.hunt_records(_s59, _cfg59)
_hr59 = _hrs59[0] if _hrs59 else None
check(_fr59 is not None and _fr59["kills"] == 12 and _fr59["map"] == "prt_fild08" and _fr59["mobs"][0][1] == 12
      and _fr59["xp"] > 0 and _few59 is None and len(_hrs59) == 1 and _hr59["teleports"] == 2
      and _hr59["mirror"] == 1 and _hr59["found"] and _hr59["map"] == "tst_caca",
      "históricos: o farm guarda abates, mapa, monstros e XP (%s); a caça guarda teleportes, espelhos e se achou"
      % (_fr59 and round(_fr59["xp"])))

# teste62: a caça refeita (o usuário, depois de um teste grande). O sumiço "teleportou" logo depois de quem grava
# teleportar é o teleporte de quem grava (tstedssd: 9 de 9), não um salto do MVP
_c62j = combat_of(fr.build(ME, _ev59[:41] + [(42000, fr.spawn(62003, "mob", 1785, "Atroce", boss=True, pos=(40, 30))),
                                             (45000, fr.map_move("tst_caca", 80, 80)), (45100, fr.vanish(62003, 3))],
                           map_name="tst_caca")[0])
_s62j = huntmod.Session({})
_s62j.step(_c62j)
_s62j.loaders["tst_caca"]._thread.join()
_hstep(_s62j, _c62j)
_h62j = _s62j.hunt()
# o Recomeçar (e o Zerar no modo caça): esquece o que foi olhado e lê de agora em diante (antes relia tudo de novo)
_s62r = huntmod.Session({})
_s62r.step(_c59)
_s62r.loaders["tst_caca"]._thread.join()
_hstep(_s62r, _c59)
_h62r0 = _s62r.hunt()
_before62 = _h62r0.seen_share()
_s62r.reset()
_hstep(_s62r, _c59)
_h62r1 = _s62r.hunt()
check(_h62j.jumps == 0 and _h62j.anchor is not None and _h62r1 is not _h62r0 and _h62r1.seen_share() < _before62
      and _h62r1.teleports == 0,
      "caça: sumir \"teleportando\" junto do teleporte de quem grava não é salto (saltos %d); o Recomeçar esquece o "
      "olhado (%.0f%% -> %.0f%%: quem grava acabou de teleportar, a tela de agora queima daqui a pouco)" % (_h62j.jumps, 100 * _before62, 100 * _h62r1.seen_share()))
# o modelo: quem anda pouco (WALK_D) fica queimado onde a tela passou; quem teleporta sozinho volta em segundos; a
# chance não atravessa parede; a priori do teclado numérico (Bispo Decadente no 3) e os lugares guardados
_md62 = huntmod.MapData("tst_campo62", 200, 200, bytes([1]) * 40000)
_hw62 = huntmod.Hunt(_md62, [1785])
_ht62 = huntmod.Hunt(_md62, [1147], tele=huntmod.SELF_TELEPORT[1147])
for _h62 in (_hw62, _ht62):
    _h62.advance(0.0)
    for _x62 in range(14, 200, 29):
        for _y62 in range(14, 200, 29):
            if not (_x62 > 150 and _y62 > 150):
                _h62.burn(_x62, _y62, 0.0)
    _h62.advance(600.0)
_pw62, _pt62 = _hw62.probs(), _ht62.probs()
_nb62 = sum(1 for v in _hw62.wf if v)
_mid62, _cor62 = _hw62.block_of(100, 100), _hw62.block_of(180, 180)
_zw62 = _hw62.zones(_pw62)
_wall62 = bytes([0 if 48 <= x <= 51 else 1 for y in range(100) for x in range(100)])
_hp62 = huntmod.Hunt(huntmod.MapData("tst_parede62", 100, 100, _wall62), [1785])
_hp62._point(20, 50)
_hp62._diffuse(400.0)
_left62 = sum(p for b, p in enumerate(_hp62.P) if (b % _hp62.gw) * _hp62.k < 48)
_ha62 = huntmod.Hunt(huntmod.MapData("tst_abbey62", 90, 90, bytes([1]) * 8100), [1871], ("3", 0.85))
_in62 = sum(p for b, p in enumerate(_ha62.p0) if (b % _ha62.gw + 0.5) * _ha62.k >= 60 and (b // _ha62.gw + 0.5) * _ha62.k < 30)
_hs62 = huntmod.Hunt(huntmod.MapData("tst_spots62", 90, 90, bytes([1]) * 8100), [1785], spots=[(10, 80)] * 5)
_ns62 = sum(1 for v in _hs62.wf if v)
check(_pw62[_mid62] * _nb62 < 0.3 and _pw62[_cor62] * _nb62 > 8 and _pt62[_mid62] * _nb62 > 0.8
      and _zw62 and _zw62[0][0] > 140 and _zw62[0][1] > 140 and len(_zw62) == 3
      and abs(sum(_hp62.P) - 1.0) < 1e-9 and _left62 > 0.999 and abs(_in62 - 0.85) < 0.02
      and _hs62.p0[_hs62.block_of(10, 80)] * _ns62 > 3,
      "caça: 10 min depois, o meio queimado vale ×%.2f em quem anda pouco e ×%.2f na Maya; a zona 1 fica no canto não "
      "olhado (%s); a parede segura a chance (%.4f do lado de lá); o Bispo no 3: %.0f%%; lugar guardado ×%.1f" % (
          _pw62[_mid62] * _nb62, _pt62[_mid62] * _nb62, _zw62[:1], 1 - _left62, 100 * _in62,
          _hs62.p0[_hs62.block_of(10, 80)] * _ns62))
# a lista do Spawn (o usuário: "Ela recorda os mvps que eu matei ou vi o tumulo e diz quando eles vão nascer novamente.
# Também com o /where para o túmulo"): o túmulo do Senhor das Trevas clicado (morreu 15 min antes de agora), 60 min no
# gl_chyard; a contagem regressiva; o favorito no topo; o aviso 5 min antes toca uma vez
huntmod._MAPS["gl_chyard"] = huntmod.MapData("gl_chyard", 300, 300, bytes([1]) * 90000)
huntmod._BOSSES["gl_chyard"] = [1272]
huntmod._BOSSES["tst_caca62"] = [1785]
_now62 = time.time()
_died62 = time.localtime(_now62 - 900)
_ev62s = [(0, fr.stop(ME, 100, 20)), (1000, fr.spawn(62100, "npc", 565, "Túmulo", pos=(118, 16))),
          (3000, _say59(62100, b"\x1cBQ\x1d\x1cuokB\x1c\x1c")),
          (3002, _say59(62100, b"\x1cAw\x1d%02d\x1d%02d\x1c" % (_died62.tm_hour, _died62.tm_min))),
          (60000, fr.stop(ME, 100, 20))]
_c62s = combat_of(fr.build(ME, _ev62s, map_name="gl_chyard", date=time.localtime(_now62 - 600)[:6])[0])
_cfg62s = {}
_tr62 = huntmod.Tracker(_cfg62s)
_ch62 = _tr62.step(_c62s, now=_now62)
_rows62 = huntmod.spawn_rows(_cfg62s, _now62)
_r62 = _rows62[0] if _rows62 else {}
_cfg62s["hunt"]["deaths"]["tst_caca62|1785"] = dict(map="tst_caca62", mob=1785, seen=_now62 - 60, died=_now62 - 60,
                                                    pos=[5, 5], src="kill", until=None, alive=None)
_order62 = [r["key"] for r in huntmod.spawn_rows(_cfg62s, _now62)]
_fav62 = huntmod.toggle_fav(_cfg62s, "tst_caca62|1785")
_order62b = [r["key"] for r in huntmod.spawn_rows(_cfg62s, _now62)]
huntmod.set_spawn_alert(_cfg62s, "gl_chyard|1272", 5)
_lo62 = _r62.get("lo") or 0
_due62 = [len(huntmod.due_alerts(_cfg62s, x)) for x in (_lo62 - 400, _lo62 - 200, _lo62 - 100)]
check(_ch62 and _r62.get("state") == "wait" and _r62.get("pos") == [118, 16] and _r62.get("src") == "tomb"
      and abs((_r62.get("lo") or 0) - (_now62 - 900) - 3600) < 61 and abs(_r62["hi"] - _r62["lo"] - 600) < 1
      and _order62 == ["gl_chyard|1272", "tst_caca62|1785"] and _fav62 and _order62b[0] == "tst_caca62|1785"
      and _due62 == [0, 1, 0] and huntmod.respawn_min({}, 1272, "gl_chyard") == 60
      and huntmod.respawn_min({"hunt": {"respawn": {"1272": 90}}}, 1272, "gl_chyard") == 90,
      "aba Spawn: o túmulo clicado vira \"renasce entre %s e %s\" (60 min no gl_chyard), o que vem antes no topo %s, "
      "o favorito %s, o aviso de 5 min toca uma vez %s" % (
          time.strftime("%H:%M", time.localtime(_r62.get("lo") or 0)),
          time.strftime("%H:%M", time.localtime(_r62.get("hi") or 0)), _order62, _order62b, _due62))
# o usuário: "Teste que quando você já marcou um tumulo e retornou ao mapa antes do mvp nascer o programa já lembra e
# marca o tumulo no mapa novamente". Outra gravação no gl_chyard, longe do túmulo: morto, com o túmulo no mapa e a hora
# de voltar. Chegando perto: com o túmulo lá, continua morto; sem ele, renasceu
_cfg62m = {"hunt": {"deaths": dict(_cfg62s["hunt"]["deaths"])}}
_cfg62m["hunt"]["deaths"].pop("tst_caca62|1785", None)


def _back62(near, tomb):
    ev = [(0, fr.stop(ME, 250, 250)), (30000, fr.stop(ME, 250, 250))]
    if near:
        ev += [(31000, fr.map_move("gl_chyard", 120, 20)), (40000, fr.stop(ME, 120, 20))]
        if tomb:
            ev.append((31300, fr.spawn(62200, "npc", 565, "Túmulo", pos=(118, 16))))
    c = combat_of(fr.build(ME, sorted(ev, key=lambda e: e[0]), map_name="gl_chyard",
                           date=time.localtime(_now62 - 120)[:6])[0])
    cfg = {"hunt": {"deaths": {k: dict(v) for k, v in _cfg62m["hunt"]["deaths"].items()}}}
    s = huntmod.Session(cfg)
    s.step(c)
    s.loaders["gl_chyard"]._thread.join()
    ev_out = [e for _t, e, _m in _hstep(s, c)]
    return s.hunt(), ev_out, cfg


_hm62, _em62, _ = _back62(False, False)
_hn62, _en62, _ = _back62(True, True)
_hg62, _eg62, _cfgg62 = _back62(True, False)
check(_hm62 is not None and _hm62.dead is not None and _hm62.tomb == (118, 16) and _hm62.dead.get("mem")
      and abs(_hm62.dead["until"] - _r62["lo"]) < 1 and _hn62.dead is not None and _hn62.tomb == (118, 16)
      and _eg62 == ["respawn"] and _hg62.dead is None
      and huntmod.spawn_rows(_cfgg62, _now62)[0]["state"] == "alive",
      "caça: de volta ao mapa antes de ele nascer, o túmulo lembrado aparece no mapa (%s, morto até %s); perto, com o "
      "túmulo lá, continua morto; sem o túmulo, renasceu (%s)" % (
          _hm62 and _hm62.tomb, time.strftime("%H:%M", time.localtime((_hm62.dead or {}).get("until") or 0)), _eg62))
# o Ifrit do 0197: uma unidade de chão de outro jogador teve o mesmo número antes; o dono dela fazia do Ifrit um aliado
# (o dano do usuário nele ia fora). Sumida a unidade (ou só com o Ifrit aparecendo), o número é dele
_ev62g = [(0, fr.stop(ME, 30, 30)), (500, fr.spawn(62500, "pc", 4256, "Outro")), (1000, fr.ground_unit(62600, 62500)),
          (2000, fr.ground_gone(62600)), (5000, fr.spawn(62600, "mob", 1832, "Ifrit", boss=True, pos=(35, 30))),
          (6000, fr.skill_damage(ME, 62600, 5000))]
_c62g = combat_of(fr.build(ME, _ev62g)[0])
_c62g2 = combat_of(fr.build(ME, [e for e in _ev62g if e[0] != 2000])[0])
_tg62 = [g["total"] for g in _c62g.snapshot(session=True)["targets"]]
_tg62b = [g["total"] for g in _c62g2.snapshot(session=True)["targets"]]
# o túmulo que some (quem grava se afastou) e volta: à vista de novo
_c62v = combat_of(fr.build(ME, [(0, fr.stop(ME, 30, 30)), (1000, fr.spawn(62700, "npc", 565, "Túmulo", pos=(40, 32))),
                                (2000, fr.vanish(62700, 0)), (3000, fr.spawn(62700, "npc", 565, "Túmulo",
                                                                             pos=(40, 32)))])[0])
_tv62 = _c62v.tombs.get(62700) or {}
check(not _c62g.is_friendly(62600) and _tg62 and _tg62[0] > 0 and not _c62g2.is_friendly(62600) and _tg62b
      and _tg62b[0] > 0 and _tv62.get("gone") is None and [v for _t, v in _tv62.get("vis", [])] == [True, False, True],
      "o número de uma unidade de chão que sumiu é do monstro que nasce com ele (o Ifrit do 0197 voltou à aba Alvos: "
      "%s); o túmulo que some e volta fica à vista" % _tg62)

# teste60: só o mínimo com som por padrão (o usuário: "Vamos deixar apenas o mínimo necessário com som por default, tal
# como o milagre. Drop de item só se o usuário setou"). O Milagre toca; o som de item, só de item marcado (nenhum por
# padrão); os avisos de buff do modo produção aparecem sem som para quem nunca escolheu um; na caça só o MVP na tela
_dv60 = {k.value: v for k, v in zip(_def40.value.keys, _def40.value.values) if isinstance(k, _ast40.Constant)}
_on60 = sorted(k for k, v in _dv60.items() if k.endswith("_sound") and isinstance(v, _ast40.Constant) and v.value)
_s60 = prodmod.alert_sounds({})
_r60 = prodmod.alert_rules({})
_hv60 = {e: huntmod.voice({}, e) for e, _n, _d in huntmod.EVENTS}
_hc60 = {"hunt": {"sounds": {"dead": ["sino", "medio"], "seen": None}}}
check(_on60 == ["miracle_sound", "ping_sound"] and isinstance(_dv60["ping_items"], _ast40.List)
      and not _dv60["ping_items"].elts
      and all(sd["start"] == "" and sd["end"] == "" for sd in _s60.values())
      and sorted(e for e, (w, _b) in _r60.items() if w != "off") == sorted(prodmod.DEFAULT_ALERTS)
      and _hv60 == {"seen": ("alarme", "agudo"), "tomb": ("sonar", "medio"), "mirror": None, "dead": None,
                    "respawn": None}
      and huntmod.voice(_hc60, "dead") == ("sino", "medio") and huntmod.voice(_hc60, "seen") is None,
      "sons por padrão: %s (o do item só com item marcado, nenhum por padrão); avisos de buff da produção sem som; "
      "na caça só o MVP na tela %s" % (_on60, _hv60))


# o letreiro verde "Estimativa de XP calibrando" (o usuário: "durante os 10 minutos de calibração ... pro usuário ficar
# tranquilo de que está tudo certo"): no mapa sem medida, do primeiro abate até a faixa amarela pedir (5 min), e entre
# uma leitura e a próxima; nunca junto com a amarela, nem antes do primeiro abate, nem num replay que acabou
def _calib60(n, need=100000):
    ev = []
    for i in range(n):
        aid = 60100 + i
        ev += [(10000 + i * 60000, fr.spawn(aid, "mob", 1002, "Poring")),
               (10500 + i * 60000, fr.skill_damage(ME, aid, 9000)), (10600 + i * 60000, fr.vanish(aid, 1))]
    ev.append((10000 + n * 60000, fr.stop(ME, 30, 30)))
    c = combat_of(fr.build(ME, ev, xp=(7213, 1000, need), map_name="tst_fild60")[0])
    c.path = os.path.join(tempfile.gettempdir(), "calibrando60_%d_%d.rrf" % (n, need))
    c.finished = False
    return c


def _cal60(c, cfg):
    w = xpmod.reading_wanted(c, cfg)
    return w, xpmod.calibrating(c, cfg, w)


_c60a = _calib60(3)                                   # 3 min de farm: ainda não é hora de pedir
_a60 = _cal60(_c60a, {})
_c60b = _calib60(7)                                   # 7 min: a barra mal andou e não deu 45 min (teste65)
_b60 = _cal60(_c60b, {})
_c60g = _calib60(7, 3000)                             # 7 min num nível que anda rápido: a barra passou de 2,5%
_g60 = _cal60(_c60g, {})
_c60t = _calib60(46)                                  # 46 min de farm devagar: o limite de 45 min, a amarela pede
_b60t = _cal60(_c60t, {})
_cfg60 = {}
_l60 = xpmod.estimate(_c60t, xpmod.calib_list(_cfg60), (0, _c60t.now))["kill_xp"]
xpmod.add_reading(_c60t, _cfg60, _c60t.now, 240, round(100.0 * (1000 + 2 * _l60) / 100000, 1), 0.1)
_b60r = _cal60(_c60t, _cfg60)                         # logo depois da leitura: verde de novo (a medida ainda larga)
_c60c = _calib60(92)                                  # 46 min depois da 1ª leitura: a amarela pede a 2ª
_cfg60c = {}
xpmod.add_reading(_c60c, _cfg60c, 46 * 60000 + 10000, 240, 1.2, 0.1)
_c60c_w = _cal60(_c60c, _cfg60c)
xpmod.add_reading(_c60c, _cfg60c, _c60c.now, 240, 1.4, 0.1)
_d60 = _cal60(_c60c, _cfg60c)                         # duas leituras: não pede mais, nem o verde
_c60z = _calib60(0)                                   # gravando, nenhum abate ainda
_z60 = _cal60(_c60z, {})
_c60a.finished = True
_f60 = _cal60(_c60a, {})
_p60 = _passive58()                                   # o cardeal no grupo: 30 min sem leitura, a amarela pede
_pw60 = _cal60(_p60, {})
_pcfg60 = {}
xpmod.add_reading(_p60, _pcfg60, 1700000, 240, 2.4, 0.1)
_pr60 = _cal60(_p60, _pcfg60)                         # leitura há 1,7 min: verde (o ritmo ainda largo, ±3,6%)
_pt60 = _cal60(_passive58("prontera"), {})
check(_a60 == (False, True) and _b60 == (False, True) and _g60 == (True, False) and _b60t == (True, False)
      and _b60r == (False, True) and _c60c_w == (True, False) and _d60 == (False, False)
      and _z60 == (False, False) and _f60 == (False, False) and _pw60 == (True, False) and _pr60 == (False, True)
      and _pt60 == (False, False),
      "leitura na hora certa (pede, verde): 3 min %s, 7 min %s, 7 min com a barra andando rápido %s, 46 min %s, "
      "depois da leitura %s, 46 min depois dela %s, com duas %s, sem abate %s, replay que acabou %s; membros matando "
      "longe %s, depois da leitura %s, na cidade %s"
      % (_a60, _b60, _g60, _b60t, _b60r, _c60c_w, _d60, _z60, _f60, _pw60, _pr60, _pt60))

# 2026-12-07 (o replay "up malaka": instalação nova, servidor com +100%, a leitura não foi pedida em 33 min): enquanto
# o evento do servidor da faixa de nível não foi conferido, a 1ª leitura é pedida pela estimativa com o maior evento
# da lista (aqui a barra andou 1,1% pela lista em 12 min: 3,3% com +200%). Com o evento marcado, deduzido ou
# conferido, a regra de sempre (2,5% pela estimativa). Cedo demais para o trecho medir o evento (8 min e menos de 1%),
# ainda não. A conferência da leitura aceita o maior evento. Depois da 1ª leitura a medida corrige a lista. E a XP
# exata que fecha com o evento marcado deixa a faixa conferida, sem trocar nada
def _open12(n, pct):
    c = _calib60(n)
    return _calib60(n, int(round(100.0 * xpmod.estimate(c, {}, (0, c.now))["xp"] / pct)))


_c12 = _open12(12, 1.1)
_band12 = xpmod.band_of(_c12.session.base_level)
_when12 = "%04d-%02d-%02d %02d:%02d" % tuple(_c12.session.recorded_at[:5])
_on12 = {"xp_bonuses": {"server": {"on": True, "pct": 100.0}}}
_ded12 = {"xp_server_band": {_band12: dict(on=False, pct=100, auto=True, since="2026-12-07 12:00")}}
_ok12 = {}
_okn12 = (xpmod.server_confirm(_ok12, when="2026-12-07 12:00"), xpmod.server_confirm(_ok12, when="2026-12-07 12:00"))
_w12 = [_cal60(_c12, _k) for _k in ({}, _on12, _ded12, _ok12)]
_c12s = _open12(8, 0.9)
_w12s = _cal60(_c12s, {})
_x12 = xpmod.estimate(_c12, {}, (0, _c12.now))["xp"]
_nd12 = xpmod.need(_c12, {}, _c12.session.base_level)
_top12 = 100.0 * (1000 + 3.0 * _x12) / _nd12           # o que a barra mostraria com +200% e nenhum bônus de conta
_d12 = (xpmod.reading_doubt(xpmod.reading_expect(_c12, {}), 240, _top12),
        xpmod.reading_doubt(xpmod.reading_expect(_c12, _ok12), 240, _top12))
_cfg12 = {}
xpmod.add_reading(_c12, _cfg12, _c12.now, 240, round(100.0 * (1000 + 2 * _x12) / _nd12, 2), 0.1)
_r12 = (_cal60(_c12, _cfg12), xpmod.server_open(_c12, _cfg12))
_cfg12d = {}
xpmod.add_reading(_c12, _cfg12d, _c12.now, 240, round(100.0 * (1000 + _x12) / _nd12, 2), 0.01)
_age12, xpmod.MAX_AGE_S = xpmod.MAX_AGE_S, None
_dv12 = xpmod.detect_server(_c12, _cfg12d)
xpmod.MAX_AGE_S = _age12
check(_w12 == [(True, False), (False, True), (False, True), (False, True)] and _okn12 == (True, False)
      and sorted(_ok12["xp_server_ok"]) == ["200+", "<200"]
      and xpmod.server_open(_c12, {}) and not xpmod.server_open(_c12, {"xp_mode": "medido"})
      and _w12s == (False, True) and _d12 == (None, "pct") and _r12 == ((False, True), False)
      and _dv12 is None and _cfg12d.get("xp_server_ok") == {_band12: _when12} and "xp_server_band" not in _cfg12d,
      "leitura mais cedo com o evento do servidor sem conferência (pede, verde): evento em aberto %s, marcado %s, "
      "deduzido %s, conferido %s; 8 min e menos de 1%% %s; a leitura do maior evento cabe só em aberto %s; depois da "
      "1ª leitura %s; a XP exata que fecha com o marcado confere a faixa: %s %s"
      % (tuple(_w12) + (_w12s, _d12, _r12, _dv12, _cfg12d.get("xp_server_ok"))))

# 2026-12-07 (o mesmo replay): 3 abates em 20 s num mapa a caminho do mapa de farm. Para as leituras ele é de passagem:
# não corta, o aviso não pede leitura de partida na chegada, e a leitura do fim mede desde o ponto exato do começo da
# gravação, com o mapa de farm como mapa do trecho (96% da XP). O corte geral (a rede mede por mapa) continua igual
def _pass12(n, need=100000):
    ev = []
    for i in range(3):
        t = 5000 + i * 10000
        ev += [(t, fr.spawn(56400 + i, "mob", 1002, "Poring")), (t + 500, fr.skill_damage(ME, 56400 + i, 9000)),
               (t + 600, fr.vanish(56400 + i, 1))]
    ev.append((40000, fr.map_move("tst_fild58", 100, 100)))
    for i in range(n):
        t = 50000 + i * 10000
        ev += [(t, fr.spawn(56500 + i, "mob", 1002, "Poring")), (t + 500, fr.skill_damage(ME, 56500 + i, 9000)),
               (t + 600, fr.vanish(56500 + i, 1))]
    c = combat_of(fr.build(ME, sorted(ev, key=lambda e: e[0]), xp=(7213, 1000, need), map_name="tst_fild56")[0])
    c.path = os.path.join(tempfile.gettempdir(), "passagem12_%d_%d.rrf" % (n, need))
    c.finished = False
    return c


_pa12 = _pass12(6)                                    # 1 min no mapa de farm: a barra andou 0,5% pela lista
_pa12 = _pass12(6, int(round(100.0 * xpmod.estimate(_pa12, {}, (0, _pa12.now))["xp"] / 0.5)))
_pw12 = [xpmod.reading_wanted(_pa12, _k) for _k in ({}, _ok12)]
_pc12 = (xpmod._farm_cuts(_pa12), xpmod._farm_cuts(_pa12, xpmod.READ_PASS_MS))
_pb12 = _pass12(72)                                   # 12 min no mapa de farm
_pcb12 = (xpmod._farm_cuts(_pb12), xpmod._farm_cuts(_pb12, xpmod.READ_PASS_MS))
_pcfg12 = {}
xpmod.add_reading(_pb12, _pcfg12, _pb12.now, 240, _xp_at(_pb12, _pb12.now), 0.01)
_pch12 = xpmod.reading_chains(_pb12, _pcfg12)
_psc12 = xpmod.session_correction(_pb12, _pcfg12)
check(_pw12 == [False, False] and _pc12 == ([40000], []) and _pcb12 == ([40000], [])
      and len(_pch12) == 1 and _pch12[0][0] == 0 and xpmod._kill_map(_pb12, 0, _pb12.now) == "tst_fild58"
      and _psc12 and abs(_psc12[0] - 2.0) < 0.01 and xpmod._farm_cuts(_cm, xpmod.READ_PASS_MS) == _cutm,
      "mapa de passagem nas leituras: na chegada ao mapa de farm não pede leitura de partida %s; cortes (geral, das "
      "leituras) %s e %s; a leitura do fim mede desde o começo da gravação %s, correção ×%s; a troca de mapa de farm "
      "de verdade continua cortando %s"
      % (_pw12, _pc12, _pcb12, [(a // 1000, b // 1000) for a, b, _g, _u in _pch12], _psc12 and round(_psc12[0], 3),
         xpmod._farm_cuts(_cm, xpmod.READ_PASS_MS)))

# 2026-12-07 (o usuário: "apenas o segundo andar da ilusão submarina tem penalidade de xp"): a Ilusão da Tartaruga não
# aplica a tabela de diferença de nível (a XP exata da rede no nível 249 e um replay de leveling no 150); as outras
# medidas aplicam. O mesmo monstro (nível 162, quem grava 240: a tabela dá 10%) nos dois andares e fora dela
_ev13 = []
for _i13, _t13 in enumerate((1000, 31000, 61000)):
    _ev13 += [(_t13, fr.spawn(56700 + _i13, "mob", 3803, "Aquecedor Ominoso")),
              (_t13 + 500, fr.skill_damage(ME, 56700 + _i13, 9000)), (_t13 + 600, fr.vanish(56700 + _i13, 1))]
_ev13 += [(20000, fr.map_move("tur_d03_i", 100, 100)), (50000, fr.map_move("ant_d02_i", 100, 100))]
_c13 = combat_of(fr.build(ME, sorted(_ev13, key=lambda e: e[0]), xp=(7213, 0, 10 ** 12), map_name="tur_d04_i")[0])
_r13 = [(r["pen"], int(r["xp"])) for r in xpmod.kills(_c13)[0]]
_x13 = xpmod.MOB_EXP[3803][1]
_s13 = [xpmod.sim_map(_c13, {}, None, _m) for _m in ("tur_d04_i", "tur_d03_i", "ant_d02_i")]
check(_r13 == [(100, _x13), (100, _x13), (10, _x13 * 10 // 100)]
      and [xpmod.level_mod(_d, "1@tur_d04_i") for _d in (-90, 0, 10, 20)] == [100] * 4
      and [xpmod.level_mod(_d, "ant_d02_i") for _d in (-90, 10)] == [xpmod.penalty(-90), xpmod.penalty(10)]
      and xpmod.level_mod(-90) == 10
      and all(_s and _s["mobs"] for _s in _s13) and all(x["pen"] == 100 for _s in _s13[:2] for x in _s["mobs"])
      and all(x["pen"] == xpmod.penalty(x["lv"] - 240) < 100 for x in _s13[2]["mobs"]),
      "XP: a Ilusão da Tartaruga não aplica a tabela de diferença de nível (2º andar, 1º andar, fora dela): %s; o "
      "simulador por mapa segue a regra do mapa simulado: %s"
      % (_r13, [sorted({x["pen"] for x in _s["mobs"]}) for _s in _s13 if _s]))
check(xpmod.MOB_EXP[20270] == [164, 113759, 85320] and xpmod.MOB_EXP[20271][:2] == [167, 118821]
      and xpmod.MOB_EXP[20272][:2] == [166, 116052] and xpmod.MOB_EXP[20274][:2] == [166, 113432]
      and xpmod.MOB_EXP[20275][:2] == [164, 115004] and xpmod.MOB_EXP[20276][:2] == [167, 118838]
      and xpmod.MOB_EXP[20273][:2] == [169, 4001752]
      # o abate medido: nível 249, 10% da tabela, evento do servidor +100% e os 13/12 daquela sessão = 36.967 de XP
      and abs(xpmod.MOB_EXP[20270][1] * 10 // 100 * 3.25 - 36967) < 3,
      "XP: os monstros comuns da Ilusão de Luanda com a XP medida (1,5 x a do rAthena; o chefe e o MVP sem medida)")
# a lista desses mapas mudou: a medida guardada que foi feita com a lista de antes (sem a marca da revisão) não vale
# mais, nem a do registro; a medida nova guarda a revisão e vale. Mapa sem revisão: a medida fica como sempre foi
_ev14 = []
for _i14 in range(4):                                     # 4 abates em 10 min
    _t14 = 5000 + _i14 * 200000
    _ev14 += [(_t14, fr.spawn(56800 + _i14, "mob", 3803, "Aquecedor Ominoso")),
              (_t14 + 500, fr.skill_damage(ME, 56800 + _i14, 9000)), (_t14 + 600, fr.vanish(56800 + _i14, 1))]
_got14 = {}
for _m14 in ("tur_d04_i", "pay_fild01"):
    with tempfile.TemporaryDirectory() as _tmp14:
        with open(os.path.join(_tmp14, "a.rrf"), "wb") as f:
            f.write(fr.build(ME, _ev14, date=(2026, 12, 8, 19, 35, 0), xp=(7100, 1000, 10 ** 9), map_name=_m14)[0])
        _rf14 = meter.ReplayFile(os.path.join(_tmp14, "a.rrf"))
        _rf14.poll(max_bytes=1 << 30)
        _est14 = xpmod.estimate(_rf14.combat, {})["xp"]
        with open(os.path.join(_tmp14, "b.rrf"), "wb") as f:
            f.write(fr.build(ME, [], date=(2026, 12, 8, 19, 45, 40), xp=(7100, 1000 + int(round(_est14)), 10 ** 9),
                             map_name=_m14)[0])
        _cfg14 = {"xp_server_ok": {"200+": "x", "1-199": "x"}}
        xpmod.calibrate(_rf14.combat, _cfg14, meter.xp_after)
        _got14[_m14] = (_est14, _cfg14)
_s14 = {m: (g[1].get("xp_corr") or {}).get("7100", {}).get("samples") or [[]] for m, g in _got14.items()}
_l14 = {m: [x.get("lrev") for x in (g[1].get("xp_learn") or {}).get("measures") or []] for m, g in _got14.items()}
_old14 = {"xp_corr": {"7100": {"samples": [list(_s14["tur_d04_i"][0][:7])]}}}
_lg14 = {"xp_learn": {"measures": [
    dict(src="x.rrf#0", date="2026-12-01 10:00", map="com_d02_i", mins=12, kills=300, ratio=1.5, gain=5000, char="9999",
         quests=[]),
    dict(src="y.rrf#0", date="2026-12-01 11:00", map="pay_fild01", mins=12, kills=300, ratio=1.0, gain=5000,
         char="9999", quests=[])]}}
_lg14n = {"xp_learn": {"measures": [dict(_lg14["xp_learn"]["measures"][0], lrev=1), _lg14["xp_learn"]["measures"][1]]}}
_p14 = (xpmod.predict(_got14["tur_d04_i"][1], 7100, "tur_d04_i"), xpmod.predict(_old14, 7100, "tur_d04_i"),
        xpmod.predict(_lg14, 7500, "com_d02_i"), xpmod.predict(_lg14n, 7500, "com_d02_i"),
        xpmod.predict(_got14["pay_fild01"][1], 7100, "pay_fild01"))
check(abs(_got14["tur_d04_i"][0] - 4 * xpmod.MOB_EXP[3803][1]) < 1 and len(_s14["tur_d04_i"][0]) == 8
      and _s14["tur_d04_i"][0][4] == "tur_d04_i" and _s14["tur_d04_i"][0][7] == 1 and abs(_s14["tur_d04_i"][0][0] - 1.0) < 0.001
      and _l14["tur_d04_i"] == [1] and len(_s14["pay_fild01"][0]) == 7 and _l14["pay_fild01"] == [None]
      and _p14[0] is not None and _p14[0][1] == "mapa" and _p14[1] is None
      and _p14[2] is None and _p14[3] is not None and _p14[3][1] == "registro" and abs(_p14[3][0] - 1.5) < 1e-9
      and _p14[4] is not None and _p14[4][1] == "mapa",
      "XP: a medida de um mapa cuja lista mudou guarda a revisão da lista %s %s; a feita com a lista de antes não "
      "vale mais (guardada %s, do registro %s) e a nova vale (%s, %s); mapa sem revisão como sempre %s"
      % (_s14["tur_d04_i"][0][4:], _l14, _p14[1], _p14[2], _p14[0] and _p14[0][1], _p14[3] and _p14[3][1],
         _s14["pay_fild01"][0][4:]))
_lg14o = {"xp_learn": {"measures": [dict(_lg14["xp_learn"]["measures"][0], map="clock_01", net=1, odd=1),
                                    _lg14["xp_learn"]["measures"][1]]}}
check(xpmod.predict(_lg14o, 7500, "clock_01") is None
      and xpmod.predict({"xp_learn": {"measures": [dict(_lg14o["xp_learn"]["measures"][0], odd=0),
                                                   _lg14["xp_learn"]["measures"][1]]}}, 7500, "clock_01")[1] == "registro",
      "rede: a medida fora da faixa fica no registro só para o relatório, sem virar a correção do mapa")

# teste61: a conferência da leitura digitada (o usuário: "E o que acontece se informar errado?"). Sem leitura, a faixa
# esperada parte do começo da gravação; a XP real (o dobro da lista) cabe, um número 10 vezes maior não, o nível
# errado também pede para conferir; depois de uma leitura, a faixa parte dela e fica mais estreita (a gravação já
# mediu o fator); no grupo sem ritmo medido só o mínimo vale. E o desfazer: a mais nova sai primeiro
_c61 = _calib60(19)
_cfg61 = {}
_e61 = xpmod.reading_expect(_c61, _cfg61)
_l61 = xpmod.estimate(_c61, xpmod.calib_list(_cfg61), (0, _c61.now))["kill_xp"]
_real61 = 100.0 * (1000 + 2 * _l61) / 100000
_d61 = [xpmod.reading_doubt(_e61, 240, _real61), xpmod.reading_doubt(_e61, 240, _real61 * 10),
        xpmod.reading_doubt(_e61, 241, _real61), xpmod.reading_doubt(None, 240, 50.0)]
_t61 = 9 * 60000 + 10000                           # uma leitura certa aos 9 min (o dobro da lista até ali)
_l61a = xpmod.estimate(_c61, xpmod.calib_list(_cfg61), (0, _t61))["kill_xp"]
xpmod.add_reading(_c61, _cfg61, _t61, 240, 100.0 * (1000 + 2 * _l61a) / 100000, 0.01)
_e61b = xpmod.reading_expect(_c61, _cfg61)
_g61 = 2 * (_l61 - _l61a) * 100.0 / 100000         # o que a barra sobe da leitura até agora
_pe61 = _passive58()
_ep61 = xpmod.reading_expect(_pe61, {})
check(_e61 and _d61 == [None, "pct", "level", None] and _e61b and abs(_e61b["pct"] - _real61) < 0.01
      and _e61b["lo"] < _real61 < _e61b["hi"] and (_e61b["hi"] - _e61b["lo"]) < (_e61["hi"] - _e61["lo"])
      and _e61b["hi"] - _e61b["lo"] < 1.2 * _g61 + 2 * xpmod.READ_DOUBT_SLACK + 0.03
      and _ep61 and _ep61["hi"] == 99.99 and _ep61["lo"] <= 1.0,
      "conferência da leitura: esperado %s%% (%s a %s), a real %s%% cabe, 10× não, nível errado pede; depois da "
      "leitura dos 9 min %s a %s; no grupo sem ritmo %s a %s" % (
          _e61 and round(_e61["pct"], 3), _e61 and round(_e61["lo"], 3), _e61 and round(_e61["hi"], 3),
          round(_real61, 3), _e61b and round(_e61b["lo"], 3), _e61b and round(_e61b["hi"], 3),
          _ep61 and round(_ep61["lo"], 3), _ep61 and _ep61["hi"]))
_cfg61u = {}
xpmod.add_reading(_c61, _cfg61u, 300000, 240, 1.2, 0.1)
xpmod.add_reading(_c61, _cfg61u, 900000, 240, 1.5, 0.01)
_u61 = [xpmod.drop_last_reading(_c61, _cfg61u), [r[0] for r in xpmod.readings(_c61, _cfg61u)],
        xpmod.drop_last_reading(_c61, _cfg61u), xpmod.reading_key(_c61) in _cfg61u.get("xp_readings", {}),
        xpmod.drop_last_reading(_c61, _cfg61u)]
check(_u61[0] == (900000, 240, 1.5, 0.01) and _u61[1] == [300000] and _u61[2] == (300000, 240, 1.2, 0.1)
      and _u61[3] is False and _u61[4] is None
      and [xpmod.reading_digits(x) for x in (1.0, 0.1, 0.01)] == [0, 1, 2]
      and bool(_re40.match(r"^\d\d:\d\d$", xpmod.reading_clock(_c61, 900000) or "")),
      "desfazer a leitura: a mais nova sai primeiro, depois a anterior, e a gravação fica sem leituras (%s); a hora "
      "dela %s" % (_u61, xpmod.reading_clock(_c61, 900000)))

# teste65: o cenário da XP no grupo (o usuário: "Penso que deveriamos estar cenários base para o programa detectar").
# Pelas posições no minimapa e pelos encontros: os membros parados longe são leech (os abates à vista contam, a leitura
# corrige a gravação e mede o mapa, frágil); quem anda longe sai para matar (a XP vai pelas leituras); quem bate perto
# está à vista (grupo junto). E a escolha da pessoa: o cenário e quantos recebem a XP ("O programa detecta 4, ele
# corrige pra 5. Não quero que o programa dependa disso")


def _party65(kind):
    """Quem grava mata 12 Porings em 12 min; os dois membros: "leech" (parados longe), "longe" (um anda longe) ou
    "junto" (um bate nos mesmos monstros, perto)."""
    ev = [(0, fr.group_exp(1))]
    for i in range(12):
        aid = 65100 + i
        ev += [(10000 + i * 60000, fr.spawn(aid, "mob", 1002, "Poring", pos=(32, 31))),
               (10500 + i * 60000, fr.skill_damage(ME, aid, 9000)), (10600 + i * 60000, fr.vanish(aid, 1))]
        if kind == "junto":
            ev.append((10400 + i * 60000, fr.skill_damage(57502, aid, 3000)))
    if kind == "junto":
        ev.append((1000, fr.spawn(57502, "pc", 4256, "Outro", pos=(33, 32))))
    for i in range(40):
        ev.append((i * 20000, fr.stop(ME, 30, 30)))
        if kind == "longe":
            ev.append((i * 20000 + 1, fr.party_pos(57502, 120 + (i * 9) % 60, 140 + (i * 7) % 60)))
        elif kind == "junto":
            ev.append((i * 20000 + 1, fr.party_pos(57502, 33, 32)))
        else:
            ev.append((i * 20000 + 1, fr.party_pos(57502, 150, 150)))
        ev.append((i * 20000 + 2, fr.party_pos(57501, 160, 150)))
    path = os.path.join(_tmp54, "grupo65_%s.rrf" % kind)
    with open(path, "wb") as f:
        f.write(fr.build(ME, sorted(ev, key=lambda e: e[0]), xp=(7213, 1000, 100000), party=_ros57,
                         map_name="tst_fild57")[0])
    rf = meter.ReplayFile(path, 15000)
    rf.poll(max_bytes=1 << 30)
    c = rf.combat
    c.finished = False
    return c


from i18n import _ as _tr65  # noqa: E402
_l65 = _party65("leech")
_lo65 = _party65("longe")
_j65 = _party65("junto")
_sl65 = xpmod.scenario(_l65, {})
_slo65 = xpmod.scenario(_lo65, {})
_sj65 = xpmod.scenario(_j65, {})
_sl65_early = xpmod.scenario(_l65, {}, 120000)
check(_sl65["kind"] == "vistos" and _sl65["label"] == _tr65("Dando leech para %d") % 2 and _sl65["members"] == 3
      and _slo65["kind"] == "longe" and _slo65["label"] == _tr65("Grupo matando longe")
      and _sj65["kind"] == "vistos" and _sj65["label"] == _tr65("Grupo junto (abates à vista)")
      and sorted(p["kind"] for p in _sj65["parts"].values()) == ["parado", "perto"]
      and _sl65_early["kind"] == "vistos" and not xpmod.unseen_now(_l65, {}) and xpmod.unseen_now(_lo65, {}),
      "cenário do grupo: parados longe = %s; um andando longe = %s; um batendo perto = %s (%s); nos primeiros 3 min, "
      "abates à vista" % (_sl65["label"], _slo65["label"], _sj65["label"],
                          sorted(p["kind"] for p in _sj65["parts"].values())))
# dando leech: a leitura (a XP real o dobro da lista) corrige a gravação e vira medida do mapa, frágil; o evento do
# servidor não decide (a divisão do grupo ainda não foi conferida com XP exata)
_lcfg65 = {}
_ll65 = xpmod.estimate(_l65, xpmod.calib_list(_lcfg65), (0, _l65.now))["kill_xp"]
xpmod.add_reading(_l65, _lcfg65, _l65.now, 240, round(100.0 * (1000 + 2 * _ll65) / 100000, 2), 0.01)
_lsc65 = xpmod.session_correction(_l65, _lcfg65)
_age65, xpmod.MAX_AGE_S = xpmod.MAX_AGE_S, None
_lev65 = xpmod.detect_server(_l65, dict(_lcfg65))
xpmod.MAX_AGE_S = _age65
xpmod.calibrate(_l65, _lcfg65, None, live=False)
_lfr65 = [x[6] for x in _lcfg65.get("xp_corr", {}).get(str(_l65.session.gid), {}).get("samples", [])]
check(_lsc65 is not None and _lsc65[2] == "leitura" and 1.9 < _lsc65[0] < 2.1 and _lev65 is None and _lfr65 == [1]
      and xpmod.party_rate(_l65, _lcfg65) is None and xpmod.party_est(_l65, _lcfg65, {"x": 1}) == {"x": 1},
      "dando leech: a leitura corrige a gravação (%s), não decide o evento (%s) e mede o mapa frágil (%s); a XP vai "
      "pelos abates, não pelo ritmo das leituras" % (_lsc65, _lev65, _lfr65))
# a escolha da pessoa: 5 recebendo no lugar dos 3 no mapa (a parte de cada abate cai de 140%/3 para 180%/5) e o cenário
_mcfg65 = {}
_m65a = xpmod.estimate(_l65, _mcfg65)["kill_xp"]
xpmod.set_scen_override(_l65, _mcfg65, members=5)
_m65b = xpmod.estimate(_l65, _mcfg65)["kill_xp"]
_ms65 = xpmod.scenario(_l65, _mcfg65)
xpmod.set_scen_override(_l65, _mcfg65, kind="longe")
_mk65 = xpmod.unseen_now(_l65, _mcfg65)
xpmod.set_scen_override(_l65, _mcfg65, kind=None, members=0)
_m65c = xpmod.estimate(_l65, _mcfg65)["kill_xp"]
check(abs(_m65b / _m65a - (1.8 / 5) / (1.4 / 3)) < 1e-6 and _ms65["members"] == 5 and _ms65["auto_members"] == 3
      and _ms65["over"] == {"members": 5} and _mk65 and abs(_m65c - _m65a) < 1e-6
      and not _mcfg65.get("xp_scen") and not xpmod.unseen_now(_l65, _mcfg65),
      "a escolha da pessoa: 5 recebendo (a XP dos abates x%.3f), o cenário trocado para 'longe' e de volta ao "
      "automático" % (_m65b / _m65a))
# membros matando longe: o ritmo vai da 1ª à 2ª leitura, não do começo da gravação (o grupo se formando)
_rcfg65 = {}
xpmod.add_reading(_lo65, _rcfg65, 4 * 60000, 240, 1.1, 0.1)
xpmod.add_reading(_lo65, _rcfg65, 12 * 60000, 240, 1.9, 0.1)
_rr65 = xpmod.party_rate(_lo65, _rcfg65)
check(_rr65 and _rr65["t0"] == 4 * 60000 and abs(_rr65["rate"] * 60000 - 100) < 1e-6,
      "membros matando longe: o ritmo vai da 1ª à 2ª leitura (%s XP/min, desde %s min)" % (
          _rr65 and round(_rr65["rate"] * 60000, 3), _rr65 and _rr65["t0"] / 60000.0))
# as subidas de nível também medem o ritmo do grupo (sessões de rede do usuário em grupo, 13 e 14/12): sem leitura, a
# subida aos 8 min mede desde o começo exato (a XP atravessa o nível), mas a leitura ainda é pedida (u = 1: o começo
# da gravação e um trecho curto); a entrega de missão no meio corta; com uma leitura só e o começo exato, a 2ª
# continua sendo pedida (antes o ritmo dos primeiros 10 min valia até o fim)
_up65 = _party65("longe")
_ucfg65 = {}
_nd65 = xpmod.need(_up65, _ucfg65, _up65.session.base_level)
_up65.level_ups = [(8 * 60000, _up65.session.base_level + 1)]
_ur65 = xpmod.party_rate(_up65, _ucfg65)
_ue65 = xpmod.party_est(_up65, _ucfg65, xpmod.estimate(_up65, _ucfg65))
_up65.quests_done = [(6 * 60000, 1234)]
xpmod._CACHE.pop("prate", None)
_uq65 = xpmod.party_rate(_up65, _ucfg65)
_up65.quests_done = []
_up65.level_ups = []
xpmod._CACHE.pop("prate", None)
_one65 = {}
xpmod.add_reading(_up65, _one65, 10 * 60000, _up65.session.base_level, 9.0, 0.1)
_uo65 = xpmod.party_rate(_up65, _one65)
check(_ur65 and _ur65["t0"] == 0 and _ur65["t1"] == 8 * 60000 and _ur65["exact"] and _ur65["u"] == 1.0
      and abs(_ur65["rate"] * 60000 * 8 - (_nd65 - 1000)) < 1.0 and _ue65.get("party") == "subidas"
      and _uq65 is None and _uo65 and _uo65["t0"] == 0 and _uo65["u"] == 1.0,
      "o ritmo do grupo pela subida de nível: %s XP/min de 0 a %s min (%s); com uma missão no meio, %s; com uma "
      "leitura só, u = %s (a 2ª ainda é pedida)" % (
          _ur65 and round(_ur65["rate"] * 60000), _ur65 and _ur65["t1"] / 60000.0, _ue65.get("party"), _uq65,
          _uo65 and _uo65["u"]))

# depois da 2.0 (replays de um jogador num grupo de 12 na clock_01, 30/11): 1) no LATAM cada saída de membro passa a
# divisão para "cada um com a sua" e o líder religa depois (de 4 s a 7,5 min); a tela não larga o que as leituras
# mediram nesse meio tempo (caía de ~15% para ~1,6% e voltava) nem quando o grupo acaba; 2) nos primeiros 3 min num
# mapa o cenário ainda não se sabe e, para somar a XP, vale o de logo depois; 3) o espírito do Mestre Elemental manda a
# vida ao grupo como um membro e não conta no mapa, e quem entra no grupo depois não conta desde o começo do trecho


def _longe73(end_ms, blip=None, alone=None):
    """Quem grava mata 1 Poring por minuto; o membro 57502 anda longe (mata fora da tela), o 57501 fica parado. blip =
    (de, até) em ms com a divisão desligada; alone = instante em que quem grava sai do grupo (o grupo acabou)."""
    ev = [(0, fr.group_exp(1))]
    for i in range(int(end_ms // 60000) + 1):
        aid = 73100 + i
        ev += [(10000 + i * 60000, fr.spawn(aid, "mob", 1002, "Poring", pos=(32, 31))),
               (10500 + i * 60000, fr.skill_damage(ME, aid, 9000)), (10600 + i * 60000, fr.vanish(aid, 1))]
    for i in range(int(end_ms // 20000) + 1):
        ev.append((i * 20000, fr.stop(ME, 30, 30)))
        ev.append((i * 20000 + 1, fr.party_pos(57502, 120 + (i * 9) % 60, 140 + (i * 7) % 60)))
        ev.append((i * 20000 + 2, fr.party_pos(57501, 160, 150)))
    if blip:
        ev += [(blip[0], fr.group_exp(0)), (blip[1], fr.group_exp(1))]
    if alone:
        ev += [(alone, fr.group_exp(0)), (alone + 1, fr.party_leave(ME, "Tester"))]
    ev = [e for e in ev if e[0] <= end_ms] + [(end_ms, fr.stop(ME, 30, 30))]
    path = os.path.join(_tmp54, "grupo73_%d_%s_%s.rrf" % (end_ms, blip and blip[0], alone))
    with open(path, "wb") as f:
        f.write(fr.build(ME, sorted(ev, key=lambda e: e[0]), xp=(7213, 1000, 100000), party=_ros57,
                         map_name="tst_fild57")[0])
    rf = meter.ReplayFile(path, 15000)
    rf.poll(max_bytes=1 << 30)
    c = rf.combat
    c.finished = False
    return c


def _reads73(c):
    cfg = {}
    xpmod.add_reading(c, cfg, 10 * 60000, 240, 3.0, 0.1)          # 200 XP por minuto desde o começo (1000 de 100000)
    xpmod.add_reading(c, cfg, 18 * 60000, 240, 4.6, 0.1)
    return cfg


_end73 = 20 * 60000 + 10000
_on73 = _longe73(_end73)
_bl73 = _longe73(_end73, blip=(20 * 60000, 20 * 60000 + 30000))
_on73c, _bl73c = _reads73(_on73), _reads73(_bl73)
_eon73 = xpmod.party_est(_on73, _on73c, xpmod.estimate(_on73, _on73c))
_ebl73 = xpmod.party_est(_bl73, _bl73c, xpmod.estimate(_bl73, _bl73c))
_seen73 = xpmod.estimate(_bl73, _bl73c, (20 * 60000, _end73))["kill_xp"]
_pace73 = xpmod.recent_pace(_bl73, _bl73c)
check(not xpmod.unseen_now(_bl73, _bl73c) and xpmod.unseen_lately(_bl73, _bl73c)
      and _eon73.get("party") == "leituras" and _ebl73.get("party") == "leituras"
      and abs(_eon73["xp"] - (3600 + 200 * (_end73 - 18 * 60000) / 60000.0)) < 1e-6
      and abs(_ebl73["xp"] - (3600 + 400 + _seen73)) < 1e-6 and abs(_ebl73["per_min"] - 200) < 1e-6
      and _pace73 and abs(_pace73 - 200) < 1e-6,
      "a divisão desligada por uma saída de membro: a tela segue nas leituras (%.0f com ela ligada, %.0f desligada há "
      "10 s), o ritmo do grupo segue (%s/min)" % (_eon73["xp"], _ebl73["xp"], _pace73))
_end73b = 25 * 60000
_al73 = _longe73(_end73b, alone=19 * 60000)
_al73c = _reads73(_al73)
_eal73 = xpmod.party_est(_al73, _al73c, xpmod.estimate(_al73, _al73c))
_seen73b = xpmod.estimate(_al73, _al73c, (19 * 60000, _end73b))["kill_xp"]
_pace73b = xpmod.recent_pace(_al73, _al73c)
check(xpmod.party_on_map(_al73, _end73b, raw=True) == 1 and not xpmod.unseen_lately(_al73, _al73c)
      and _eal73.get("party") == "leituras" and abs(_eal73["xp"] - (3600 + 200 + _seen73b)) < 1e-6
      and abs(_eal73["per_min"] - _eal73["xp"] * 60000.0 / _end73b) < 1e-6 and (_pace73b or 0) < 100,
      "o grupo acabou (quem grava saiu aos 19 min): a XP segue a das leituras até ali mais os abates vistos depois "
      "(%.0f), o ritmo por minuto vira a média da gravação e o da previsão vem dos abates (%s/min)" % (
          _eal73["xp"], _pace73b and round(_pace73b, 3)))
_pc73 = xpmod._pieces(_lo65, {}, 0, 5 * 60000)
check([round(a / 60000.0, 2) for a, _b, _u in _pc73] == [0, 1, 2, 3, 4] and all(u for _a, _b, u in _pc73)
      and xpmod.scenario(_lo65, {}, 60000)["kind"] == "vistos",
      "os primeiros 3 min num mapa (a tela ainda diz abates à vista): para somar a XP vale o cenário de logo depois "
      "(%s)" % [u for _a, _b, u in _pc73])


def _elem73():
    """O grupo do cabeçalho (quem grava e dois membros no mapa); o espírito de um Mestre Elemental perto manda a vida ao
    grupo; um jogador manda um sinal ms antes de entrar no grupo aos 5 min."""
    ev = [(0, fr.group_exp(1)), (1000, fr.spawn(73900, "elem", 20816, "Ardor", pos=(31, 31)))]
    for i in range(30):
        ev.append((i * 20000, fr.stop(ME, 30, 30)))
        ev.append((i * 20000 + 1, fr.party_hp(73900, 5000, 9000)))
    ev += [(299990, fr.party_hp(73950, 100, 100)), (300000, fr.party_member(73950, "Novo", "tst_fild57", 4256, 240))]
    path = os.path.join(_tmp54, "grupo73_espirito.rrf")
    with open(path, "wb") as f:
        f.write(fr.build(ME, sorted(ev, key=lambda e: e[0]), xp=(7213, 1000, 100000), party=_ros57,
                         map_name="tst_fild57")[0])
    rf = meter.ReplayFile(path, 15000)
    rf.poll(max_bytes=1 << 30)
    return rf.combat


_el73 = _elem73()
check(73900 in _el73.party and _el73.roster_at_start and xpmod.party_on_map(_el73, 120000) == 3
      and xpmod.party_on_map(_el73, 400000) == 4,
      "o espírito do Mestre Elemental manda a vida ao grupo e não conta no mapa; quem entra aos 5 min conta dali em "
      "diante (%d aos 2 min, %d aos 6 min)" % (xpmod.party_on_map(_el73, 120000), xpmod.party_on_map(_el73, 400000)))



def _trip73(end_ms):
    """O grupo "longe" no prt_fild08 (o 57502 anda longe), duas leituras (12 e 28 min) e uma ida à cidade de 2 min (40
    a 42 min) com a volta ao mesmo mapa."""
    ros = [(ME, "Tester", "prt_fild08"), (57501, "Cardeal", "prt_fild08"), (57502, "Outro", "prt_fild08")]
    ev = [(0, fr.group_exp(1)), (40 * 60000, fr.map_move("prontera", 150, 150)),
          (42 * 60000, fr.map_move("prt_fild08", 30, 30))]
    for i in range(int(end_ms // 60000) + 1):
        if 39 <= i <= 42:
            continue
        aid = 73300 + i
        ev += [(10000 + i * 60000, fr.spawn(aid, "mob", 1002, "Poring", pos=(32, 31))),
               (10500 + i * 60000, fr.skill_damage(ME, aid, 9000)), (10600 + i * 60000, fr.vanish(aid, 1))]
    for i in range(int(end_ms // 20000) + 1):
        ev.append((i * 20000, fr.stop(ME, 30, 30)))
        ev.append((i * 20000 + 1, fr.party_pos(57502, 120 + (i * 9) % 60, 140 + (i * 7) % 60)))
        ev.append((i * 20000 + 2, fr.party_pos(57501, 160, 150)))
    ev = [e for e in ev if e[0] <= end_ms] + [(end_ms, fr.stop(ME, 30, 30))]
    path = os.path.join(_tmp54, "grupo73_cidade_%d.rrf" % end_ms)
    with open(path, "wb") as f:
        f.write(fr.build(ME, sorted(ev, key=lambda e: e[0]), xp=(7213, 1000, 100000), party=ros,
                         map_name="prt_fild08")[0])
    rf = meter.ReplayFile(path, 15000)
    rf.poll(max_bytes=1 << 30)
    c = rf.combat
    c.finished = False
    cfg = {}
    xpmod.add_reading(c, cfg, 12 * 60000, 240, 3.4, 0.1)
    xpmod.add_reading(c, cfg, 28 * 60000, 240, 6.6, 0.1)
    return c, cfg


_tr73, _trc73 = _trip73(55 * 60000)
_tb73, _tbc73 = _trip73(43 * 60000)
check(xpmod._party_since(_tr73) == 0 and xpmod.unseen_now(_tr73, _trc73) and not xpmod.reading_wanted(_tr73, _trc73)
      and not xpmod.unseen_now(_tb73, _tbc73) and xpmod.unseen_lately(_tb73, _tbc73)
      and xpmod.party_est(_tb73, _tbc73, xpmod.estimate(_tb73, _tbc73)).get("party") == "leituras",
      "a ida de 2 min à cidade não recomeça as leituras do mapa (a faixa não pede uma 3ª 13 min depois da volta); no "
      "1º minuto de volta o cenário ainda não se sabe e o do grupo segue valendo")

# teste64: a caça (o usuário, teste63: "Ao sair da Ordem dos desbravadores para Alberta por exemplo ele apitava alguma
# coisa"). 1) A troca de mapa não relê as aparições antigas do MVP (cada uma tocava o som de novo) e um mapa sem MVP no
# /navi só caça um MVP visto nesta visita; 2) o MVP que volta à tela até 30 s depois de sair não toca de novo; 3) o
# túmulo sem o clique: a volta é "até" (a hora vista + o tempo do mapa + a janela), a tela pede a hora e a hora digitada
# vale; o túmulo achado toca; 4) a propriedade, o tamanho e a raça; 5) o minimapa liso ganha as paredes do .gat
huntmod._MAPS["tst_a64"] = huntmod.MapData("tst_a64", 100, 100, bytes([1]) * 10000)
huntmod._MAPS["tst_b64"] = huntmod.MapData("tst_b64", 100, 100, bytes([1]) * 10000)
huntmod._MAPS["tst_c64"] = huntmod.MapData("tst_c64", 100, 100, bytes([1]) * 10000)
huntmod._BOSSES.update({"tst_a64": [1785], "tst_b64": [], "tst_c64": [1785]})


def _parts64(data, cuts):
    """A gravação lida aos poucos, como ao vivo: a mesma Combat recebe o fluxo até cada corte."""
    h = rrf.Header(data)
    c = meter.Combat(rrf.Session(h, data), 10000)
    for e in rrf.initial_entities(h, data):
        c.add_entity(e)
        c.at_start.add(e.aid)
    r = rrf.StreamReader(h.keys, rrf.WANTED)
    pos = h.stream_offset
    for cut in list(cuts) + [len(data)]:
        c.feed(r.feed(data[pos:cut]), r.last_time)
        pos = cut
        yield c


_a64 = [(i * 1000, fr.stop(ME, 30, 30)) for i in range(0, 70)]
_a64 += [(5000, fr.spawn(64001, "mob", 1785, "Atroce", boss=True, pos=(35, 35))), (8000, fr.vanish(64001, 0)),
         (20000, fr.spawn(64001, "mob", 1785, "Atroce", boss=True, pos=(36, 35))), (22000, fr.vanish(64001, 0)),
         (60000, fr.spawn(64001, "mob", 1785, "Atroce", boss=True, pos=(37, 35))), (62000, fr.vanish(64001, 0))]
_a64.sort(key=lambda e: e[0])
_b64 = [(70000, fr.map_move("tst_b64", 50, 50))] + [(70000 + i * 1000, fr.stop(ME, 50, 50)) for i in range(1, 20)]
_d64, _o64 = fr.build(ME, _a64 + _b64, map_name="tst_a64")
_cut64 = len(fr.build(ME, _a64, map_name="tst_a64")[0])
_s64 = huntmod.Session({})
_g64 = _parts64(_d64, [_cut64])
_c64 = next(_g64)
_s64.step(_c64)
_s64.loaders["tst_a64"]._thread.join()
_e64a = [e for _t, e, _m in _hstep(_s64, _c64)]
_c64 = next(_g64)
_s64.step(_c64)
if "tst_b64" in _s64.loaders:
    _s64.loaders["tst_b64"]._thread.join()
_e64b = [e for _t, e, _m in _hstep(_s64, _c64)]
_hb64 = _s64.hunt()
check(_e64a == ["seen", "seen"] and _e64b == [] and _s64.map == "tst_b64" and _hb64 is not None
      and not _hb64.targets and _s64.hunts["tst_a64"].sightings == 3,
      "caça: o MVP que volta à tela 12 s depois não toca, 38 s depois toca (%s); a troca de mapa não relê as aparições "
      "antigas (%s) e o mapa sem MVP no /navi não caça o do mapa anterior (%s)" % (
          _e64a, _e64b, sorted(_hb64.targets) if _hb64 else None))
# o túmulo visto sem o clique: morreu antes de ser visto, volta até a hora vista + 60 min + a janela de 10
_t64 = [(i * 1000, fr.stop(ME, 40, 40)) for i in range(0, 15)] + [
    (2000, fr.spawn(64100, "npc", 565, "Túmulo", pos=(42, 41)))]
_t64.sort(key=lambda e: e[0])
_cfg64 = {"hunt": {"respawn": {"1785": 60}, "target": {}}}
_s64t = huntmod.Session(_cfg64)
_c64t = combat_of(fr.build(ME, _t64, map_name="tst_c64")[0])
_s64t.step(_c64t)
_s64t.loaders["tst_c64"]._thread.join()
_e64t = [e for _t, e, _m in _hstep(_s64t, _c64t)]
_h64t = _s64t.hunt()
_seen64 = _s64t.base + 2.0
_d64t = dict(_h64t.dead) if _h64t and _h64t.dead else {}
_lt64 = time.localtime(_seen64 - 600)
_ok64 = _s64t.set_death_time(_lt64.tm_hour, _lt64.tm_min)
_d64u = dict(_h64t.dead)
check(_e64t == ["dead", "tomb"] and _d64t.get("no_time") and _d64t.get("until") is None
      and abs(_d64t.get("upto", 0) - (_seen64 + 70 * 60)) < 2 and _ok64 and not _d64u.get("no_time")
      and abs(_d64u["until"] - (_d64u["t"] + 3600)) < 1 and _d64u["t"] <= _seen64 - 540
      and _h64t.tomb == (42, 41),
      "caça: túmulo sem o clique: 'dead' e 'tomb' (o som de achar), volta até a hora vista + 70 min, a tela pede a "
      "hora; a hora digitada (10 min antes) dá a volta exata -> %s" % (_e64t,))
# a lista do Spawn já tinha o túmulo sem a hora (o caminho comum ao vivo): a caça lembra e também pede a hora
_cfg64b = {"hunt": {"respawn": {"1785": 60}, "target": {}}}
huntmod.note_death(_cfg64b, "tst_c64", 1785, time.time() - 300, died=None, pos=(42, 41), src="tomb")
_s64r = huntmod.Session(_cfg64b)
_c64r = combat_of(fr.build(ME, [(i * 1000, fr.stop(ME, 10, 10)) for i in range(0, 5)], map_name="tst_c64")[0])
_s64r.step(_c64r)
_s64r.loaders["tst_c64"]._thread.join()
_hstep(_s64r, _c64r)
_h64r = _s64r.hunt()
_mid64 = huntmod.clock_before(0, 10, time.time())
_died64 = huntmod.set_death_time(_cfg64b, "tst_c64", 1785, 23, 50, _mid64 + 600)
_row64 = huntmod.settings(_cfg64b)["deaths"]["tst_c64|1785"]
check(_h64r is not None and _h64r.dead and _h64r.dead.get("no_time") and _h64r.dead.get("mem")
      and _row64["died"] == _died64 and _row64.get("manual")
      and time.localtime(_died64)[3:5] == (23, 50) and _died64 < _mid64,
      "caça: o túmulo sem a hora lembrado pela lista do Spawn também pede a hora; a hora digitada entra na lista "
      "(23:50 antes da meia-noite é do dia anterior)")
check(huntmod.parse_clock("23:45") == (23, 45) and huntmod.parse_clock("23h45") == (23, 45)
      and huntmod.parse_clock("2345") == (23, 45) and huntmod.parse_clock(" 7:05 ") == (7, 5)
      and huntmod.parse_clock("7.05") == (7, 5) and huntmod.parse_clock("24:00") is None
      and huntmod.parse_clock("23:5") is None and huntmod.parse_clock("abc") is None,
      "caça: a hora do túmulo digitada aceita 23:45, 23h45, 2345, 7:05 e 7.05")
import dedoduro as _dd64  # noqa: E402
from i18n import _ as _tr64  # noqa: E402
check(huntmod.props_text(1115) == "/".join([_dd64.ELEMENT_PT["Fire"] + " 1", _tr64("Grande"), _tr64("Bruto")])
      and huntmod.props_text(1038) == "/".join([_dd64.ELEMENT_PT["Undead"] + " 4", _tr64("Médio"),
                                                _tr64("Morto-Vivo")])
      and huntmod.props_text(None) == "" and huntmod.boss_props(99999999) == [],
      "caça: propriedade, tamanho e raça do MVP (Eddga %s, Osíris %s)" % (huntmod.props_text(1115),
                                                                        huntmod.props_text(1038)))
# o minimapa liso (o Osíris): uma cor só no chão e nas colunas; o desenhado não muda
_walk64 = bytearray([1]) * 400
for _x in range(8, 12):
    for _y in range(8, 12):
        _walk64[_y * 20 + _x] = 0
_flat64 = huntmod.MapData("tst_f64", 20, 20, bytes(_walk64), 20, 20, [(66, 66, 66, 255)] * 400)
_tex64 = huntmod.MapData("tst_t64", 20, 20, bytes(_walk64), 20, 20,
                         [((i * 37) % 256, (i * 91) % 256, (i * 13) % 256, 255) for i in range(400)])
check(_flat64.flat_floor() == (66, 66, 66) and _tex64.flat_floor() is None,
      "caça: o minimapa liso que esconde as colunas ganha as paredes do .gat; o desenhado fica como o jogo mostra")
# teste66: o minimapa cinza das cavernas (o usuário: "O mapa do rsx não está marcando"). O jogo desenha o chão quase
# preto (25) e as paredes cinza claro (153): na vista Normal o andável fica claro, o resto escuro, e o olhado escurece
import ui_hunt  # noqa: E402
_cave66 = huntmod.MapData("tst_cave66", 20, 20, bytes(_walk64), 20, 20,
                          [(25, 25, 25, 255) if _w else (153, 153, 153, 255) for _w in _walk64])
_field66 = huntmod.MapData("tst_field66", 20, 20, bytes(_walk64), 20, 20,
                           [(148, 219, 85, 255) if _w else (0, 0, 0, 255) for _w in _walk64])
_img66 = ui_hunt.MapImage(_cave66, 20, "normal")
_img66._thread.join()


def _px66(img, lv, x, y):
    c = img.rows[lv][y][1:-1].split(" ")[x]
    return int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)


_fl66, _wl66 = _px66(_img66, ui_hunt.PLAIN, 2, 2), _px66(_img66, ui_hunt.PLAIN, 10, 10)
_seen66 = _px66(_img66, 0, 2, 2)
check(_cave66.gray_tones() == (25, 153) and _field66.gray_tones() is None and _flat64.gray_tones() is None
      and _tex64.gray_tones() is None and _fl66 == ui_hunt.FLOOR_RGB and _wl66 == ui_hunt.WALL_RGB
      and huntmod.gray_lum(_fl66) - huntmod.gray_lum(_seen66) > 60,
      "caça: o minimapa cinza da caverna (chão escuro, paredes claras) fica com o andável claro %s e o resto escuro "
      "%s; o olhado escurece (%s); o campo colorido e o liso não mudam" % (_fl66, _wl66, _seen66))
# teste67: os desenhos dos MVPs da aba Spawn feitos de antemão, um por vez numa thread (o usuário: "Quando clico na
# faixa do mvp está um pouco lento para abrir, provavelmente por causa do sprite"); o repetido e o pronto não refazem


class _Book67:
    def __init__(self):
        self.calls = []

    def idle(self, mob):
        self.calls.append(mob)
        return (1, 1, [(0, 0, 0, 255)])


_ml67 = sprites.MonsterLoader()
_ml67.prefetch([("mob", 1038)])                     # o bestiário ainda abrindo: nada
_ml67.book = _Book67()
_ml67.prefetch([("mob", 1038), ("mob", 1039), ("mob", 1038), ("trap",), None])
_t67 = time.time()
while (repr(("mob", 1039)) not in _ml67.cache or _ml67._busy) and time.time() - _t67 < 5:
    time.sleep(0.01)
_ml67.prefetch([("mob", 1038), ("mob", 1039)])
time.sleep(0.05)
check(_ml67.book.calls == [1038, 1039] and _ml67.image(("mob", 1038)) == (1, 1, [(0, 0, 0, 255)])
      and not _ml67._busy,
      "caça: os desenhos da aba Spawn ficam prontos de antemão, um de cada (%s)" % _ml67.book.calls)
# teste68: o túmulo sem o clique não mostra número (o usuário: "O problema é só esse número sem sentido. Se o usuário
# não coletou a hora deve aparecer 'Sem coleta'"); com a hora, a contagem continua
_cfg68 = {"hunt": {"respawn": {"1039": 120}, "target": {}}}
_now68 = time.time()
huntmod.note_death(_cfg68, "prt_maze03", 1039, _now68 - 180, died=None, pos=(53, 53), src="tomb")
huntmod.note_death(_cfg68, "pay_fild10", 1115, _now68 - 600, died=_now68 - 600, pos=(10, 10), src="tomb")
_rows68 = {r["key"]: r for r in huntmod.spawn_rows(_cfg68, _now68)}
_app68 = type("A68", (), {"cfg": _cfg68})()
_m68, _k68 = _rows68["prt_maze03|1039"], _rows68["pay_fild10|1115"]
_tm68 = ui_hunt.spawn_texts(_m68, _now68)[0]
_dm68 = ui_hunt.spawn_details(_app68, _m68)
_tk68 = ui_hunt.spawn_texts(_k68, _now68)[0]
_h68 = huntmod.Hunt(huntmod.MapData("tst_68", 10, 10, bytes([1]) * 100), [1039])
_h68.died(_now68 - 180, None, "túmulo")
_h68.dead["no_time"] = True
_h68.dead["upto"] = _now68 + 7000
_st68 = ui_hunt.status_text(_h68, _now68)[0]
check(_m68["state"] == "maybe" and _tm68 == "Sem coleta" and "renasce" not in " ".join(_dm68)
      and "sem coleta" in _dm68[1] and _tk68[0].isdigit() and _st68 == "morto · sem coleta",
      "caça: o túmulo sem a hora coletada diz '%s' na aba Spawn (%s) e '%s' na caça; com a hora, a contagem (%s)" % (
          _tm68, " / ".join(_dm68), _st68, _tk68))

# teste70: o Milagre de quem matou vale para a XP do grupo todo na divisão igual (o usuário: "o Mestre estelar procou
# milagre ... e a xp do grupo todo dobrou"); o Milagre de quem grava não vale nos abates que os outros fizeram
def _mir70(killer, mir_aid, n=6, gap=3000, base=1000):
    ev = [(0, fr.group_exp(1)), (5, fr.spawn(54701, "pc", 4302, "Membro")),
          (10, fr.party_member(54701, "Membro", "prt_fild08", 4302, 200)), (20, fr.party_hp(54701, 1000, 1000))]
    if mir_aid is not None:
        ev.append((7000, fr.status(mir_aid, 160, True, 3600000, 3600000, 1)))
    for i in range(n):
        aid = 54800 + i
        ev += [(base + i * gap, fr.spawn(aid, "mob", 1002, "Poring")),
               (base + 500 + i * gap, fr.skill_damage(killer, aid, 9000)), (base + 600 + i * gap, fr.vanish(aid, 1))]
    return combat_of(fr.build(ME, sorted(ev, key=lambda e: e[0]), xp=(7213, 0, 10 ** 9))[0])


def _mult70(cc):
    return [round(r["total"] / r["xp"], 3) for r in xpmod.estimate(cc, {})["rows"]]


_m70a = _mir70(54701, 54701)                  # o membro mata e liga o Milagre aos 7 s
_m70b = _mir70(54701, ME)                     # o membro mata; o Milagre é de quem grava
_m70c = _mir70(ME, ME)                        # quem grava mata com o Milagre dele
_m70d = _mir70(54701, None)
check(_mult70(_m70a) == [1.0, 1.0, 2.0, 2.0, 2.0, 2.0] and _mult70(_m70b) == [1.0] * 6
      and _mult70(_m70c) == [1.0, 1.0, 2.0, 2.0, 2.0, 2.0] and _mult70(_m70d) == [1.0] * 6
      and xpmod.kills(_m70a)[0][0]["killer"] == 54701 and xpmod.sim_real(_m70a, {})["miracle"]["cover"] > 0,
      "divisão igual: o Milagre de quem matou dobra a XP do grupo (%s); o de quem grava não vale no abate do outro "
      "(%s); no abate dele, vale (%s)" % (_mult70(_m70a), _mult70(_m70b), _mult70(_m70c)))

# teste70: o cartão de abates é dos abates de quem grava (o usuário: "apareceu pra mim um cartão de abates apesar de
# que quem matou foi o mestre celestial"); o recorde de abates por minuto também
_hk70 = session.HL_KILLS
session.HL_KILLS = 3
_kc_other = [h["key"] for h in session.highlights(_m70d, {}, records=[])]
_kc_mine = [h["key"] for h in session.highlights(_mir70(ME, None), {}, records=[])]
session.HL_KILLS = _hk70
_h70o, _h70m = _mir70(54701, None, n=60, gap=11000), _mir70(ME, None, n=60, gap=11000)
_map70 = session.hunt_maps(_h70o)[0][0]
_po70, _pm70 = session._map_pace(_h70o, {}, _map70), session._map_pace(_h70m, {}, _map70)
check("kills" not in _kc_other and "kills" in _kc_mine and session.own_kills(_m70d, {})[0] == 0
      and _po70 is not None and _po70[1] is None and _pm70[1] > 0,
      "cartão de abates: só os de quem grava (o membro matou: %s; quem grava matou: %s); abates por minuto do recorde "
      "também (%s / %s)" % (_kc_other, _kc_mine, _po70, _pm70))

# teste70: o "Dia comum de trabalho" da caçada (o usuário: "criar uma versão do dia comum de trabalho para farms e
# ele apareceria quando nada mais fosse atingido"): 11 min e 60 abates sem nenhum outro destaque; quem não bateu vê os
# abates do grupo e conjura na cena
_wo70 = session.highlights(_h70o, {}, records=[])
_wm70 = session.highlights(_h70m, {}, records=[])
_wo, _wm = (_wo70[0] if _wo70 else {}), (_wm70[0] if _wm70 else {})
check([h["key"] for h in _wo70] == ["workday"] and _wo.get("fx") == "workday_hunt"
      and "do grupo" in _wo.get("chip", "") and (_wo.get("scene") or {}).get("support") is True
      and [h["key"] for h in _wm70] == ["workday"] and "do grupo" not in _wm.get("chip", "")
      and (_wm.get("scene") or {}).get("n") == 60 and (_wm.get("scene") or {}).get("mob") == 1002
      and "Bate o ponto" in (_wm.get("sub") or "")
      and session.highlights(_mir70(ME, None), {}, records=[]) == []
      and session.highlights(_h70m, {"session_hl_off": ["workday"]}, records=[]) == []
      and "workday_hunt" in csmod.CLASS_FX and "workday_hunt" in csmod.STAGE_HS and "workday_hunt" in csmod.KIND_KEY
      and "workday_hunt" in csmod.SCENE_EMOTES and hasattr(csmod.ClassScenes, "cs_workday_hunt")
      and "workday_hunt" in session.FX_KINDS,
      "Dia comum de trabalho da caçada: %s / %s (a gravação curta e o desligado não ganham)" % (
          _wo.get("chip"), _wm.get("sub")))

# teste70: o Podem ir e o Quero um aumento em grupo pequeno (o usuário: "são muito rigorosos e exigem grupos grandes")
# — na caçada, o grupo buffado 30 min seguidos (uma rodada a cada 5 min no máximo) basta; a ressurreição pede uma por
# aliado do grupo (3 aliados: 3)
def _rounds70(n, gap_s):
    ev = []
    for r in range(n):
        _t0 = 1000 + r * gap_s * 1000
        for j, sk in enumerate(_BUFFS6):
            ev += [(_t0 + j * 300, fr.cast(ME, ME, sk, 0)), (_t0 + j * 300 + 10, fr.skill_use(ME, ME, sk))]
    return role_combat(ev, job=4256)


_r70 = [("buffed" in roles.found(_rounds70(n, g), {"buffed"})) for n, g in ((12, 180), (9, 180), (12, 400))]
_rv70 = []
for _n in (3, 2):
    ev = []
    for ally, t in list(((ALLY1, 2000), (ALLY2, 5000), (ALLY3, 8000)))[:_n]:
        ev += [(t - 500, fr.vanish(ally)), (t, fr.skill_use(ME, ally, 54)), (t + 400, fr.resurrect(ally))]
    _rv70.append("revive" in roles.found(role_combat(ev, job=4256), {"revive"}))
check(_r70 == [True, False, False] and _rv70 == [True, False]
      and roles.small_need(role_combat([], job=4256), roles.HL_REVIVE) == 3,
      "Podem ir na caçada: 33 min seguidos de buff dão o cartão, 24 min ou rodadas a cada 6,7 min não (%s); Quero um "
      "aumento num grupo de 3 aliados: 3 ressurreições sim, 2 não (%s)" % (_r70, _rv70))

# teste71: a aba Dano separa o seu grupo dos outros jogadores no mapa (o usuário: "se houver jogadores de diferentes
# grupos no mapa, eles apareçam abaixo dos membros do grupo e com uma cor diferente"), e a aba Alvos junta os alvos por
# monstro (o nome e quantas vezes ele foi derrotado)
_ev71 = [(0, fr.group_exp(1)), (5, fr.spawn(54701, "pc", 4302, "Membro")),
         (10, fr.party_member(54701, "Membro", "prt_fild08", 4302, 200)), (20, fr.party_hp(54701, 1000, 1000)),
         (30, fr.spawn(54990, "pc", 4252, "Outro"))]
for _i in range(3):
    _a71 = 55900 + _i
    _ev71 += [(1000 + _i * 3000, fr.spawn(_a71, "mob", 1002, "Poring")),
              (1300 + _i * 3000, fr.skill_damage(54990, _a71, 5000)),
              (1500 + _i * 3000, fr.skill_damage(ME if _i else 54701, _a71, 9000)),
              (1600 + _i * 3000, fr.vanish(_a71, 1))]
_c71 = combat_of(fr.build(ME, sorted(_ev71, key=lambda e: e[0]), xp=(7213, 0, 10 ** 9))[0])
_sn71 = _c71.snapshot(session=True)
_pp71 = {p["aid"]: p["party"] for p in _sn71["players"]}
_own71 = [r["mob"] for r in xpmod.kills(_c71)[0] if r.get("part", 1) > 0]
check(_pp71.get(ME) is True and _pp71.get(54701) is True and _pp71.get(54990) is False
      and _sn71["targets"] and all(g["mob"] == 1002 for g in _sn71["targets"]) and _own71 == [1002, 1002],
      "aba Dano: quem é do seu grupo (%s); aba Alvos: o monstro de cada alvo e os seus abates (%s, %s)" % (
          _pp71, [g["mob"] for g in _sn71["targets"]], _own71))

# teste72: o AID reaproveitado (o usuário: "Em um replay antigo aparece muita coisa alem dos monstros abatidos"): o
# monstro morto cujo AID virou um NPC da cidade continua sendo o monstro na aba Alvos, com o nome que o jogo mandou; e
# o resumo do farm guarda todos os monstros e itens (antes, só os 6 mais vistos: "A lista de drops no histórico não tá
# completa")
_ids72 = (1002, 1004, 1005, 1007, 1008, 1009, 1010, 1011)
_ev72 = []
for _k in range(16):
    _a72 = 57200 + _k
    _ev72 += [(10000 + _k * 30000, fr.spawn(_a72, "mob", _ids72[_k % 8], "Bicho%d" % (_k % 8))),
              (10500 + _k * 30000, fr.skill_damage(ME, _a72, 9000)), (10600 + _k * 30000, fr.vanish(_a72, 1))]
_ev72.append((999000, fr.spawn(57200, "npc", 86, "Missoes")))        # o AID do primeiro Poring virou um NPC
_c72 = combat_of(fr.build(ME, sorted(_ev72, key=lambda e: e[0]), xp=(7213, 1000, 100000), map_name="prt_fild08")[0])
_t72 = {g["aid"]: g["mob"] for g in _c72.snapshot(session=True)["targets"]}
_fr72 = histmod.farm_record(_c72, {})
check(_t72.get(57200) == 1002 and _c72.job_name(1002) == "Bicho0" and _fr72 is not None
      and len(_fr72["mobs"]) == 8 and _fr72.get("v") == 2,
      "AID reaproveitado: o alvo que virou NPC continua o Poring (%s, %s); o farm guarda os 8 monstros (%s)" % (
          _t72.get(57200), _c72.job_name(1002), _fr72 and len(_fr72["mobs"])))

# Anel dos Nibelungos: o bônus sorteado vem no val2 do status 81 (1 a 11), um para cada membro do grupo; cada novo
# Anel sorteia de novo (o jogo manda o "acabou" e o "começou" juntos). Os efeitos acompanhados têm um por bônus
# ("ring") e o Anel em si mostra o bônus da vez
RING = meter.RING_EFST
_ev_ring = [
    (0, fr.spawn(OTHER, "pc", 4303, "Outro")),
    (1000, fr.status(ME, RING, True, 60000, 60000, 5, 8)),             # Esquiva +50 para quem grava
    (1000, fr.status(OTHER, RING, True, 60000, 60000, 5, 2)),          # dano físico para o outro
    (3000, fr.status2(OTHER, RING, True, 9999, 5, 2)),                  # reenvio quando volta à vista: o mesmo
    (30000, fr.status(ME, RING, False)),
    (30000, fr.status(ME, RING, True, 60000, 60000, 5, 2)),            # novo Anel: agora o dano físico
    (30000, fr.status(OTHER, RING, False)),
    (30000, fr.status(OTHER, RING, True, 60000, 60000, 5, 11)),
    (45000, fr.status(ME, RING, True, 60000, 60000, 5, 6)),            # sorteio novo sem o "acabou" antes
]
import i18n as i18n_mod  # noqa: E402
c_ring = combat_of(fr.build(ME, _ev_ring)[0])
c_ring_a = combat_of(fr.build(ME, [e for e in _ev_ring if e[0] <= 30000])[0])     # o estado aos 40 s
spans_ring = [(s, e, c_ring.ring_val.get((a, s))) for a, ef, s, e in c_ring.statuses(ME) if ef == RING]
on_ring = c_ring.status_on.get((ME, RING))
check(spans_ring == [(1000, 30000, 8), (30000, 45000, 2), (45000, c_ring.now, 6)] and on_ring and on_ring[0] == 45000
      and c_ring.ring_val.get((OTHER, 1000)) == 2
      and c_ring.ring_val.get((OTHER, 30000)) == 11,
      "Anel dos Nibelungos: o bônus de cada Anel vem do val2 (um para cada membro), o reenvio não muda nada e um "
      "sorteio novo sem o \"acabou\" fecha o anterior -> %s" % spans_ring)
cat_ring = [r for r in cardmod.catalog() if r["kind"] == "ring"]
cfg_ring = {}
cardmod.track(cfg_ring, "ring", meter.RING_PHYSICAL)
cardmod.track(cfg_ring, "status", RING)
cardmod.track(cfg_ring, "ring", 11, where="any")
t_ring = cardmod.tracked(cfg_ring)
c_ring.now = 50000
live_ring = {r["key"]: r for r in cardmod.live(c_ring, t_ring)}
check(len(cat_ring) == 11 and cat_ring[1]["name"] == "Anel dos Nibelungos: Dano físico racial +20%"
      and all(r["group"] == "Buff de grupo" for r in cat_ring)
      and any(r["kind"] == "ring" and r["id"] == 2 for r in cardmod.search("anel contra raças"))
      and len(cardmod.search("nibelungen")) == 12 and len(cardmod.search("ring physical")) == 0
      and [t["where"] for t in t_ring] == ["me", "me", "any"]
      and cardmod.where_choices("ring") == ("me", "any") and cardmod.default_where("ring", 2) == "me"
      and set(live_ring) == {"status:81", "ring:11"}
      and live_ring["status:81"]["name"] == "Todos os atributos +15"
      and live_ring["status:81"]["via"] == "Anel dos Nibelungos" and live_ring["status:81"]["left"] == 55000
      and live_ring["ring:11"]["target"] == "Outro" and live_ring["ring:11"]["name"] == "Regen. natural de SP +100%",
      "Anel dos Nibelungos nos efeitos acompanhados: 11 bônus na lista (a busca acha o de dano físico por \"contra "
      "raças\"), o Anel mostra o bônus da vez e cada bônus só aparece quando é ele -> %s" % live_ring)
c_ring_a.now = 40000
live_ring2 = {r["key"]: r for r in cardmod.live(c_ring_a, t_ring)}
check(set(live_ring2) == {"status:81", "ring:2", "ring:11"} and live_ring2["ring:2"]["name"] == "Dano físico racial +20%"
      and live_ring2["status:81"]["name"] == "Dano físico racial +20%"
      and live_ring2["ring:2"]["target"] is None and live_ring2["ring:2"]["left"] == 50000
      and cardmod.tracked({"trackers": [dict(kind="ring", id=12), dict(kind="ring", id=3, where="target")]})
      == [dict(kind="ring", id=3, where="me", show="counter", sound=None, before=cardmod.DEFAULT_BEFORE, snd="sino",
               tone=cardmod.DEFAULT_TONE, secs=0)]
      and all(v in i18n_mod.CATALOG for v in meter.RING_EFFECTS.values()),
      "Anel dos Nibelungos: o de dano físico aparece em quem grava enquanto dura (sem precisar bater em nada); "
      "número fora da lista e \"no alvo\" não valem para o Anel -> %s" % live_ring2)

# --- consumíveis nos efeitos acompanhados (2026-12-10): o item usado e os efeitos que ele ligou ----------------
import itemkind as _ik  # noqa: E402
_ci_tbl = {
    1: {"identifiedDisplayName": "Poção X",
        "identifiedDescriptionName": {1: "Algo.", 2: "^777777Duração:^000000 30 minutos", 3: "Peso: 1"}},
    2: {"identifiedDisplayName": "Palito", "identifiedDescriptionName": {1: "FOR +15 por 30 minutos.", 2: "Peso: 1"}},
    3: {"identifiedDisplayName": "Pergaminho",
        "identifiedDescriptionName": {1: "Conjura [Bênção] nv.10 em todos.", 2: "Peso: 1"}},
    4: {"identifiedDisplayName": "Jellopy", "identifiedDescriptionName": {1: "Um cristal.", 2: "Peso: 1"}},
    5: {"identifiedDisplayName": "Espada",
        "identifiedDescriptionName": {1: "Tipo: ^777777Espada^000000", 2: "Duração: 1 minuto", 3: "Peso: 50"}},
    6: {"identifiedDisplayName": "  ", "identifiedDescriptionName": {1: "Duração: 5 minutos", 2: "Peso: 1"}},
    7: {"identifiedDisplayName": "Poción", "identifiedDescriptionName": {1: "Duración: 5 minutos", 2: "Peso: 1"}},
    8: {"identifiedDisplayName": "Potion", "identifiedDescriptionName": {1: "ATK +5 for 30 seconds.", 2: "Weight: 1"}},
    9: {"identifiedDisplayName": "Caixa de Poção X [10]",
        "identifiedDescriptionName": {1: "Uma caixa contendo 10 Poção X.", 2: "Duração: 30 minutos", 3: "Peso: 1"}},
    10: {"identifiedDisplayName": "Ácido de Teste",
         "identifiedDescriptionName": {1: "Um ácido.", 2: "Tem uso para a habilidade [Atirar Ácido].", 3: "Peso: 1"}},
    11: {"identifiedDisplayName": "Poção Branca",
         "identifiedDescriptionName": {1: "Recupera 400 de HP.", 2: "Peso: 15"}},
    12: {"identifiedDisplayName": "Delírio", "identifiedDescriptionName": {1: "ATQ +5 por 10 segundos."}},
    13: {"identifiedDisplayName": "Módulo de Teste",
         "identifiedDescriptionName": {1: "Modulador que garante o efeito abaixo quando encantado.",
                                       2: "5% de chance de ativar [Eternidade] por 10 segundos.", 3: "Peso: 1"}},
    14: {"identifiedDisplayName": "Asa de Teste", "identifiedDescriptionName": {1: "Uma asa.", 2: "Peso: 5"}},
    15: {"identifiedDisplayName": "Gema de Teste", "identifiedDescriptionName": {1: "Uma pedra.", 2: "Peso: 3"}},
    16: {"identifiedDisplayName": "Caixa do Trovão de Teste",
         "identifiedDescriptionName": {1: "Caixa contendo o poder de um trovão.", 2: "Duração: 20 segundos",
                                       3: "Peso: 10"}},
    17: {"identifiedDisplayName": "Asa de Borboleta de Teste",
         "identifiedDescriptionName": {1: "Teleporta para o ponto de retorno.", 2: "Peso: 5"}},
    18: {"identifiedDisplayName": "Kit de Poção de Teste",
         "identifiedDescriptionName": {1: "Um kit de poções para aventureiros.", 2: "Recupera 100 de HP.", 3: "Peso: 1"}},
}
_ik_usable_old = _ik.USABLE
_ik.USABLE = {"use": frozenset({14}), "spent": frozenset({15})}
try:
    _ci_plain, _ci_timed, _ci_casts = _ik.parse_usable(_ci_tbl)
finally:
    _ik.USABLE = _ik_usable_old
check(_ci_plain == {1, 2, 3, 7, 8, 10, 11, 14, 15, 16, 17} and _ci_timed == {1, 2, 7, 8, 16} and _ci_casts == {3},
      "consumíveis: item de usar de verdade tem nome e peso, não tem a linha \"Tipo:\" e a descrição fala de "
      "duração, de cura, de teleporte ou de uma skill que ele conjura; ou alguém já usou, ou uma skill gasta. Ficam "
      "de fora o material, o encantamento (sem peso), a caixa (pelo que vem dentro ou pelo nome) e o material de "
      "encantamento -> %s %s %s" % (sorted(_ci_plain), sorted(_ci_timed), sorted(_ci_casts)))
check(isinstance(_ik.USABLE.get("use"), (set, frozenset, list, tuple)) and 610 in _ik.USABLE["use"]
      and 1000279 in _ik.USABLE["spent"] and 1000281 in _ik.USABLE["spent"] and 717 in _ik.USABLE["spent"],
      "consumíveis: a lista que vem com o programa (data/usable_items.json) tem os itens já usados nas gravações "
      "(Folha de Yggdrasil) e os que as skills gastam (Ácido Álgido, Frasco de Terrário, Gema Azul) -> %d usados, "
      "%d gastos" % (len(_ik.USABLE.get("use", ())), len(_ik.USABLE.get("spent", ()))))
_cg = xpmod.GEAR
_cg_old = (_cg.display, _cg.plain, _cg.timed, _cg.art, _cg.table)
_cg_casts_old, _cg_heals_old = _cg.casts, _cg.heals
_cfx_old, _csave_old = cardmod._FX["items"], cardmod._save_fx
_ci_saved = []
cardmod._save_fx = lambda fx: _ci_saved.append({i: v for i, v in fx.items() if cardmod.ITEM_FX.get(i) != v})
cardmod._FX["items"] = dict(cardmod.ITEM_FX)
try:
    _cg.table = _cg.table if _cg.table is not None else {}     # (a lista do jogo não é lida no meio do teste)
    _cg.plain = frozenset({23899, 12883, 14616, 77001, 77002, 12684, 601, 14588})
    _cg.timed = frozenset({23899, 12883, 14616, 77002, 12684})
    _cg.casts = frozenset({14588})
    _cg.heals = {77011}
    _cg.art = {12883: "bolinho", 77010: "acido"}
    _cg.display = {23899: "[Evento] Bolinho Divino", 12883: "Bolinho Divino", 14616: "Palitos de FOR",
                   77001: "Tônico de Teste", 77002: "Cx Palitos de FOR[20]", 12684: "Poção de Ouro",
                   601: "Asa de Mosca", 14588: "Pergaminho Bênção em Grupo", 77010: "Ácido de Teste",
                   77011: "Poção de Cura de Teste", 1000281: "Frasco de Terrário"}
    _cg.plain = frozenset(_cg.plain | {77010, 77011, 1000281})
    _ci_rows = {r["name"]: r for r in cardmod.catalog() if r["kind"] == "item"}
    _ci_pal = [r["name"] for r in cardmod.search("palitos de for")]
    _ci_gold = cardmod.search("pocao de ouro")
    _ci_all = cardmod.search("")
    _ci_order = [r["name"] for r in _ci_all if r["kind"] == "item"]
    check(_ci_rows["Bolinho Divino"]["ids"] == [12883, 23899] and _ci_rows["Bolinho Divino"]["id"] == 12883
          and cardmod.entry("item", 23899) is _ci_rows["Bolinho Divino"]
          and all(r["group"] == "Consumível" for r in _ci_rows.values())
          and _ci_pal == ["Palitos de FOR", "Cx Palitos de FOR[20]"]
          and [r["kind"] for r in _ci_gold] == ["item"] and cardmod.entry("status", 647) is not None
          and cardmod.item_base("[Evento] [Promo] Bolinho Divino") == "Bolinho Divino",
          "consumíveis na busca: uma linha por nome (a versão de evento junto), o que começa com o que foi digitado "
          "na frente, e o efeito de mesmo nome fica só como item -> %s %s"
          % (_ci_pal, [(r["kind"], r["name"]) for r in _ci_gold]))
    # (a lista inteira menos as skills que nenhum chefe foi visto usando: essas só vêm na busca pelo nome)
    check(len(_ci_all) == sum(1 for r in cardmod.catalog() if not r.get("rare")) and len(_ci_all) > 200
          and {r["group"] for r in _ci_all} == set(cardmod.GROUPS)
          and _ci_order == sorted(_ci_order, key=lambda n: itemping.norm(n))
          and len(cardmod.search("", "Consumível")) == sum(1 for r in _ci_all if r["group"] == "Consumível")
          and all(r["kind"] in ("item", "status") for r in cardmod.search("", "Consumível"))
          and len(cardmod.search("", limit=50)) == 50,
          "lista de efeitos: sem nada digitado vem a lista inteira, com todos os tipos (os consumíveis e os efeitos "
          "de chão também), e os consumíveis em ordem de nome -> %d linhas, %d consumíveis"
          % (len(_ci_all), len(_ci_order)))
    _ci_cfg = {}
    for _i in (23899, 14616, 77001, 14588, 12684, 77002):
        cardmod.track(_ci_cfg, "item", _i)
    cardmod.track(_ci_cfg, "item", 601, secs=30, sound="before", before=10)
    _ci_t = cardmod.tracked(_ci_cfg)
    check([t["id"] for t in _ci_t] == [12883, 14616, 77001, 14588, 12684, 77002, 601]
          and all(t["where"] == "me" for t in _ci_t) and cardmod.where_choices("item") == ("me",)
          and cardmod.name_of(_ci_t[0]) == "Bolinho Divino" and cardmod.is_tracked(_ci_cfg, "item", 23899)
          and cardmod.tracked({"trackers": [dict(kind="item", id=0), dict(kind="item", id=601, where="target")]})
          == [dict(kind="item", id=601, where="me", show="counter", sound=None, before=cardmod.DEFAULT_BEFORE,
                   snd="sino", tone=cardmod.DEFAULT_TONE, secs=0)]
          and cardmod.sound_text(_ci_cfg, _ci_t[-1]) == "10 s antes de acabar",
          "consumíveis: entram na lista pelo item (a versão de evento vira o consumível), sempre em quem grava, com "
          "som e temporizador como os outros -> %s" % [(t["id"], t["where"]) for t in _ci_t])
    _ci_ev = [
        (1000, fr.item_use(ME, 23899, 5)),                     # Bolinho Divino: FOR e o Bolinho, no mesmo instante
        (1000, fr.status(ME, 271, True, 1800000, 1800000)),
        (1000, fr.status(ME, 685, True, 1800000, 1800000)),
        (1000, fr.status(ME, meter.POSTDELAY_EFST, True, 500, 500)),   # de sistema: não é efeito do item
        (3000, fr.item_use(ME, 14616, 3)),                     # Palitos de FOR: só o ATQ (a FOR do Bolinho segue)
        (3000, fr.status(ME, 150, True, 600000, 600000)),
        (5000, fr.item_use(ME, 77001, 1)),                     # item que ninguém conhecia: aprende o efeito
        (5010, fr.status(ME, 1509, True, 60000, 60000)),
        (7000, fr.item_use(ME, 14588, 1)),                     # pergaminho: a Bênção chega 50 ms depois
        (7050, fr.status(ME, 10, True, 240000, 240000)),
        (9000, fr.item_use(ME, 601, 9)),                       # sem efeito nenhum: só o temporizador escolhido
        (9100, fr.status(ME, 1065, True, 60000, 60000)),       # um buff que caiu logo depois: não é da Asa de Mosca
        (9500, fr.item_use(SUP, 77002, 1)),                    # outro jogador usou: não é de quem grava
        (20000, fr.hp(100)),
    ]
    _ci_c = combat_start(fr.build(ME, _ci_ev, buffs=[(647, 300000, 900000, 300000)])[0])
    _ci_live = {r["key"]: r for r in cardmod.live(_ci_c, _ci_t)}
    _ci_gold_left = _ci_c.status_on[(ME, 647)][2] - _ci_c.now
    check(set(_ci_live) == {"item:12883", "item:14616", "item:77001", "item:14588", "item:12684", "item:601"}
          and (_ci_live["item:12883"]["left"], _ci_live["item:12883"]["total"]) == (1781000, 1800000)
          and _ci_live["item:12883"]["name"] == "Bolinho Divino" and _ci_live["item:12883"]["where"] == "me"
          and _ci_live["item:12883"]["sprite"] == ("item", 12883, "bolinho")
          and (_ci_live["item:14616"]["left"], _ci_live["item:14616"]["total"]) == (583000, 600000)
          and _ci_live["item:77001"]["left"] == 45010 and _ci_live["item:14588"]["left"] == 227050
          and (_ci_live["item:601"]["left"], _ci_live["item:601"]["total"]) == (19000, 30000)
          and _ci_live["item:12684"]["left"] == _ci_gold_left and _ci_gold_left > 0
          and _ci_c._item_fx["pos"] == len(_ci_c.item_uses)
          and _ci_c._item_fx["owner"][271] == (23899, 1000) and meter.POSTDELAY_EFST not in _ci_c._item_fx["owner"]
          and 1065 not in _ci_c._item_fx["owner"] and 601 not in cardmod.item_fx(),
          "consumíveis: o contador de cada item segue os efeitos que ligaram no uso dele (o de sistema não; a FOR do "
          "Bolinho não vira dos Palitos; a Bênção do pergaminho chega logo depois), o item sem efeito conta o "
          "temporizador do uso, e o efeito que já estava ativo no começo é do item que costuma ligá-lo -> %s"
          % {k: (r["left"], r["total"]) for k, r in _ci_live.items()})
    check(_ci_saved and _ci_saved[-1].get(77001) == (1509,) and _ci_saved[-1].get(23899) == (271, 685)
          and _ci_saved[-1].get(14616) == (150,) and 14588 not in _ci_saved[-1]
          and cardmod.item_fx()[77001] == (1509,) and len(_ci_saved) == 1
          and cardmod.live(_ci_c, _ci_t) and len(_ci_saved) == 1,
          "consumíveis: o que os usos mostram fica guardado (uma gravação só, e só o que difere da semente) -> %s"
          % _ci_saved[-1:])
    cardmod.track(_ci_cfg, "item", 77001, secs=10)
    cardmod._FX["items"][601] = (999,)        # (um efeito aprendido por coincidência não atrapalha o temporizador)
    _ci_short = {r["key"] for r in cardmod.live(_ci_c, cardmod.tracked(_ci_cfg))}
    cardmod.track(_ci_cfg, "item", 77001, secs=40)
    _ci_long = {r["key"]: r for r in cardmod.live(_ci_c, cardmod.tracked(_ci_cfg))}
    del cardmod._FX["items"][601]
    check("item:77001" not in _ci_short and "item:601" in _ci_short
          and (_ci_long["item:77001"]["left"], _ci_long["item:77001"]["total"]) == (25010, 40000),
          "consumíveis: o temporizador escolhido conta do uso e, quando acaba, o contador some -> %s"
          % ((_ci_long["item:77001"]["left"], _ci_long["item:77001"]["total"]),))
    # sem o uso à vista: vale o efeito que já vinha correndo (o jogo mandou de novo, com menos tempo que a
    # duração); o que ligou do zero sem o item ter sido usado (a Bênção de outra pessoa, um efeito de equipamento) não
    _ci_c2 = combat_of(fr.build(ME, [(4000, fr.status(ME, 647, True, 900000, 500000)),
                                     (4500, fr.status(ME, 150, True, 600000, 600000)),
                                     (5000, fr.status(ME, 10, True, 240000, 240000)), (9000, fr.hp(100))])[0])
    _ci_c3 = combat_start(fr.build(ME, [(9000, fr.hp(100))], buffs=[(10, 100000, 240000, 100000)])[0])
    _ci_c4 = combat_of(fr.build(ME, [(1000, fr.item_use(ME, 77009, 1)), (1000, fr.status(ME, 1510, True, 60000, 60000)),
                                     (1100, fr.hp(100))])[0])
    # FOR do Bolinho Divino ou dos Palitos de FOR? Sem o uso à vista, de quem tem outro efeito posto junto
    cardmod._FX["items"] = dict(cardmod.ITEM_FX)
    _ci_c5 = combat_start(fr.build(ME, [(9000, fr.hp(100))],
                                   buffs=[(271, 600000, 1800000, 600000), (685, 600000, 1800000, 600000)])[0])
    _ci_c6 = combat_start(fr.build(ME, [(9000, fr.hp(100))],
                                   buffs=[(271, 600500, 1800000, 600500), (685, 600000, 1800000, 600000)])[0])
    _ci_c7 = combat_start(fr.build(ME, [(9000, fr.hp(100))],
                                   buffs=[(271, 1500000, 1800000, 1500000), (150, 300000, 600000, 300000),
                                          (685, 1499500, 1800000, 1499500)])[0])
    _ci_k5, _ci_k6, _ci_k7 = [{r["key"]: r["left"] for r in cardmod.live(_c, _ci_t)}
                              for _c in (_ci_c5, _ci_c6, _ci_c7)]
    check(set(_ci_k5) == {"item:12883"} and set(_ci_k6) == {"item:12883", "item:14616"}
          and (_ci_k6["item:12883"], _ci_k6["item:14616"]) == (591500, 591500)
          and (_ci_k7["item:12883"], _ci_k7["item:14616"]) == (1490500, 1491000),
          "consumíveis: a FOR que já estava ativa no começo é do Bolinho quando veio junto com o efeito dele, dos "
          "Palitos quando veio junto com o ATQ deles, e dos dois na dúvida -> %s %s %s" % (_ci_k5, _ci_k6, _ci_k7))
    _ci_t4 = cardmod.tracked({"trackers": [dict(kind="item", id=77009)]})
    _ci_n = len(_ci_saved)
    _ci_l4 = cardmod.live(_ci_c4, _ci_t4)
    check({r["key"] for r in cardmod.live(_ci_c2, _ci_t)} == {"item:12684"}
          and {r["key"] for r in cardmod.live(_ci_c3, _ci_t)} == {"item:14588"}
          and [r["key"] for r in _ci_l4] == ["item:77009"] and _ci_c4._item_fx["pos"] == 0 and len(_ci_saved) == _ci_n
          and cardmod.live(c17, _ci_t) == [],
          "consumíveis: sem o uso à vista vale só o efeito que já vinha correndo (ativo no começo ou mandado de novo "
          "pelo jogo); o uso que acabou de chegar já mostra o contador e só é guardado depois de assentar -> %s"
          % [r["key"] for r in _ci_l4])
    # --- 2.4.0: o consumível sem efeito que dura mostra a quantidade na bolsa ------------------------------------
    cardmod._FX["items"] = dict(cardmod.ITEM_FX)
    _st_cfg = {}
    cardmod.track(_st_cfg, "item", 77010, sound="before", before=150)     # Ácido de Teste: gasto por skill
    cardmod.track(_st_cfg, "item", 77011)                                  # poção de cura
    cardmod.track(_st_cfg, "item", 14616)                                  # Palitos de FOR: tem efeito que dura
    _st_t = cardmod.tracked(_st_cfg)
    _st_bag = fr.inv_list([(3, 77010, 152), (4, 77011, 8), (5, 14616, 20), (6, 77010, 10)])
    _st_ev = [(500, p) for p in _st_bag] + [
        (1000, fr.item_del(3, 2)),                              # a skill gastou 2 Ácidos
        (2000, fr.item_use(ME, 77011, 7, index=6)),             # bebeu uma poção: sobraram 7 (sem 0x07fa)
        (2000, fr.status(ME, 1511, True, 60000, 60000)),        # um buff de outra pessoa no mesmo instante
        (3000, fr.item_use(ME, 77011, 7, ok=False, index=6)),   # uso recusado: não muda nada
        (4000, fr.item_use(SUP, 77011, 3, index=6)),            # a poção de outro jogador não mexe na bolsa
        (5000, fr.hp(100)),
    ]
    _st_c = combat_of(fr.build(ME, _st_ev)[0])
    _st_live = {r["key"]: r for r in cardmod.live(_st_c, _st_t)}
    _st_a, _st_p = _st_live.get("item:77010") or {}, _st_live.get("item:77011") or {}
    check(set(_st_live) == {"item:77010", "item:77011"}
          and (_st_a.get("count"), _st_a.get("peak"), _st_a.get("low"), _st_a.get("left")) == (160, 160, 150, None)
          and _st_a.get("sprite") == ("item", 77010, "acido") and cardmod.time_text(_st_a) == "×160"
          and (_st_p.get("count"), _st_p.get("peak")) == (7, 7) and _st_c.prod.bag_count(77011) == 7
          and 77011 not in cardmod.item_fx() and 1511 not in _st_c._item_fx["owner"]
          and [cardmod.item_mode(t) for t in _st_t] == ["stock", "stock", "timer"]
          and [cardmod.timer_text(t) for t in _st_t] == ["quantidade", "quantidade", "do jogo"]
          and cardmod.sound_text(_st_cfg, _st_t[0]) == "com 150 ou menos"
          and not cardmod.soon(_st_a) and cardmod.soon(dict(_st_a, count=150)) and cardmod.frac(_st_a) == 1.0
          and cardmod.frac(dict(_st_a, count=40)) == 0.25 and cardmod.tracker_key(_st_a) == "item:77010",
          "quantidade na bolsa: o item sem efeito que dura mostra quantos há (os dois espaços somados, já sem os 2 "
          "que a skill gastou), a poção desce pelo aviso de uso (o recusado e o de outro jogador não contam) e não "
          "fica com o buff que caiu no mesmo instante; o que tem efeito que dura não mostra quantidade -> %s"
          % {k: (r.get("count"), r.get("peak")) for k, r in _st_live.items()})
    # a quantidade desce: o aviso "com 150 ou menos" toca uma vez ao cruzar, e o "acabou" quando zera
    _st_w, _st_prev, _st_snd = cardmod.Watch(), {}, []
    for _n, _t in ((160, 0.0), (152, 1.0), (150, 2.0), (148, 3.0), (0, 4.0)):
        _rows = [dict(_st_a, count=_n)] if _n else []
        _out, _gone = _st_w.update(_rows, _t, True)
        _st_snd.append((len(cardmod.sounds(_st_cfg, _st_t, _st_w, _gone, _st_prev)),
                        [cardmod.time_text(r) for r in _out]))
    cardmod.track(_st_cfg, "item", 77010, sound="end")
    _st_w2 = cardmod.Watch()
    _st_w2.update([dict(_st_a, count=2)], 0.0, True)
    _out, _gone = _st_w2.update([], 1.0, True)
    _st_end = cardmod.sounds(_st_cfg, cardmod.tracked(_st_cfg), _st_w2, _gone, {})
    check([n for n, _x in _st_snd] == [0, 0, 1, 0, 0] and _st_snd[-1][1] == ["acabou"] and _st_snd[1][1] == ["×152"]
          and len(_st_end) == 1,
          "quantidade na bolsa: o som \"com N ou menos\" toca uma vez ao cruzar o número, a linha pisca "
          "\"acabou\" quando zera e o som \"ao acabar\" toca aí -> %s %s" % (_st_snd, _st_end))
    # com um temporizador escolhido o item volta a contar o tempo do uso (como antes), e a bolsa não aparece
    cardmod.track(_st_cfg, "item", 77011, secs=30)
    _st_timer = {r["key"]: r for r in cardmod.live(_st_c, cardmod.tracked(_st_cfg))}
    check(_st_timer["item:77011"].get("count") is None and _st_timer["item:77011"]["left"] == 27000
          and cardmod.item_mode(cardmod.tracked(_st_cfg)[1]) == "timer",
          "quantidade na bolsa: com um temporizador escolhido o item conta o tempo a partir do uso -> %s"
          % {k: (r.get("count"), r.get("left")) for k, r in _st_timer.items()})
    # --- 2.4.0: o Frasco de Terrário mostra o tempo de cada invocação feita com ele ------------------------------
    _sm_cfg = {}
    cardmod.track(_sm_cfg, "item", 1000281)
    _sm_t = cardmod.tracked(_sm_cfg)
    _PLANT, _PLANT2, _TREE, _OTHER = 9100001, 9100002, 9100003, 9100004
    _sm_ev = [
        (500, fr.spawn(_OTHER, "bionic", 20848, "Bárbaro", gid=SUP)),          # o Bárbaro de outro jogador
        (1000, fr.skill_use(ME, ME, 5344, 5)),                                 # Cultivar Bárbaro nv 5: 360 s
        (1010, fr.spawn(_PLANT, "bionic", 20848, "Bárbaro", gid=ME)),
        (3000, fr.spawn(_TREE, "bionic", 20851, "Árvore Infernal", gid=ME)),   # nasce 20 ms antes do aviso do uso
        (3020, fr.skill_use(ME, ME, 5348, 2)),                                 # Cultivar Árvore Infernal nv 2: 90 s
        (11000, fr.hp(100)),
    ]

    def _sm_rows(extra, at):
        _c = combat_of(fr.build(ME, _sm_ev[:-1] + extra + [(at, fr.hp(100))])[0])
        return _c, {r["key"]: r for r in cardmod.live(_c, _sm_t)}
    _sm_c, _sm_live = _sm_rows([], 11000)
    _sm_b, _sm_tr = _sm_live.get("item:1000281:20848") or {}, _sm_live.get("item:1000281:20851") or {}
    check(set(_sm_live) == {"item:1000281:20848", "item:1000281:20851"}
          and (_sm_b.get("left"), _sm_b.get("total")) == (350000, 360000)
          and (_sm_tr.get("left"), _sm_tr.get("total")) == (82020, 90000)
          and _sm_b.get("via") == "Frasco de Terrário" and _sm_b.get("mob") == 20848
          and _sm_b.get("name") in ("Bárbaro", meter.monster_name(20848))
          and cardmod.tracker_key(_sm_b) == "item:1000281" and cardmod.item_mode(_sm_t[0]) == "summon"
          and cardmod.timer_text(_sm_t[0]) == "da invocação"
          and [r["key"] for r in cardmod.live(_sm_c, _sm_t)] == ["item:1000281:20851", "item:1000281:20848"]
          and _sm_c.summons[20848][2] == _PLANT and _sm_c.summons[20851][2] == _TREE,
          "invocações do Frasco de Terrário: uma linha por invocação viva de quem grava, com o tempo da skill no "
          "nível usado (o uso pode chegar um instante depois do nascer); a de outro jogador não entra -> %s"
          % {k: (r.get("left"), r.get("total"), r.get("name")) for k, r in _sm_live.items()})
    _sm_dead = _sm_rows([(9000, fr.vanish(_PLANT, 1))], 9100)[1]
    _sm_out1 = _sm_rows([(9000, fr.vanish(_PLANT, 0))], 10500)[1]
    _sm_out2 = _sm_rows([(9000, fr.vanish(_PLANT, 0))], 11500)[1]
    _sm_back = _sm_rows([(9000, fr.vanish(_PLANT, 0)), (12500, fr.spawn(_PLANT, "bionic", 20848, "Bárbaro", gid=ME))],
                        13000)[1]
    _sm_map1 = _sm_rows([(9000, fr.map_move("prt_fild08", 50, 50))], 16000)[1]
    _sm_map2 = _sm_rows([(9000, fr.map_move("prt_fild08", 50, 50))], 18000)[1]
    _sm_map3 = _sm_rows([(9000, fr.server_move("prontera", 50, 50)),
                         (9400, fr.spawn(_PLANT2, "bionic", 20848, "Bárbaro", gid=ME))], 30000)[1]
    _sm_late = _sm_rows([], 95000)[1]
    check("item:1000281:20848" not in _sm_dead and "item:1000281:20851" in _sm_dead
          and "item:1000281:20848" in _sm_out1 and "item:1000281:20848" not in _sm_out2
          and _sm_back.get("item:1000281:20848", {}).get("left") == 348000
          and "item:1000281:20848" in _sm_map1 and "item:1000281:20848" not in _sm_map2
          and _sm_map3.get("item:1000281:20848", {}).get("left") == 331000
          and set(_sm_late) == {"item:1000281:20848"},
          "invocações: a que morre some na hora; a que sai da tela espera 2 s (e volta com o mesmo tempo se "
          "reaparecer); na troca de mapa espera 8 s e segue quando reaparece (mesmo com outro número); a Árvore "
          "acaba aos 90 s -> %s" % [sorted(d) for d in (_sm_dead, _sm_out1, _sm_out2, _sm_map1, _sm_map2, _sm_late)])
    # a invocação que já estava viva no começo da gravação: sem o uso à vista, mostra há quanto tempo
    _sm_c2 = combat_of(fr.build(ME, [(2000, fr.spawn(_PLANT, "bionic", 20849, "Fada", gid=ME, stand=True)),
                                     (9000, fr.hp(100))])[0])
    _sm_old = {r["key"]: r for r in cardmod.live(_sm_c2, _sm_t)}
    _sm_f = _sm_old.get("item:1000281:20849") or {}
    cardmod.track(_sm_cfg, "item", 1000281, secs=60)
    _sm_secs = [r["key"] for r in cardmod.live(_sm_c, cardmod.tracked(_sm_cfg))]
    check((_sm_f.get("left"), _sm_f.get("since")) == (None, 7000) and cardmod.time_text(_sm_f) == "há 7 s"
          and _sm_secs == [],
          "invocações: a que já estava viva (sem o uso à vista) mostra há quanto tempo; com um temporizador "
          "escolhido o item volta a contar o tempo do uso -> %s %s" % (_sm_f, _sm_secs))
    # --- 2.4.0: sem pacote novo (personagem parado num lugar calmo, um pacote a cada 12 s) o relógio da gravação
    # que está sendo feita anda sozinho, e a contagem desce; quando a gravação para, volta ao último registro
    _ck_c = _sm_rows([], 11000)[0]
    _ck = [(_ck_c.now, _ck_c.last_rec), _ck_c.run_clock(11000), _ck_c.run_clock(18000), _ck_c.run_clock(15000),
           {r["key"]: r["left"] for r in cardmod.live(_ck_c, _sm_t)}]
    # um pacote que ainda estava a caminho entra com a hora dele, e o relógio não volta
    _ck_c.feed([(17500, rrf.P_VANISH, fr.vanish(_PLANT, 1))], 17600)
    _ck.append((_ck_c.now, _ck_c.last_rec, _ck_c.summons[20848][3]))
    _ck.append((_ck_c.stop_clock(), _ck_c.now, _ck_c.stop_clock()))
    check(_ck == [(11000, 11000), False, True, False, {"item:1000281:20851": 75020, "item:1000281:20848": 343000},
                  (18000, 17600, (17500, "died")), (True, 17600, False)],
          "relógio da gravação ao vivo: sem pacote novo ele anda sozinho e a contagem da invocação desce; o pacote "
          "atrasado entra com a hora dele; parada a gravação, o relógio volta ao último registro -> %s" % _ck)
finally:
    _cg.display, _cg.plain, _cg.timed, _cg.art, _cg.table = _cg_old
    _cg.casts, _cg.heals = _cg_casts_old, _cg_heals_old
    cardmod._FX["items"], cardmod._save_fx = _cfx_old, _csave_old

# o aviso "acabou" no rodapé: o Anel sorteado de novo (acabou e começou no mesmo instante) não acabou; o que não volta
# avisa, no instante em que acabou
_ev_end = [
    (0, fr.spawn(MOB, "mob", 1002, "Poring")),
    (500, fr.status(ME, RING, True, 60000, 60000, 5, 8)),
    (1000, fr.skill_damage(ME, MOB, 100)),
    (4000, fr.skill_damage(ME, MOB, 100)),
    (5000, fr.status(ME, RING, False)),
    (5000, fr.status(ME, RING, True, 60000, 60000, 5, 2)),
    (5300, fr.skill_damage(ME, MOB, 100)),
    (8000, fr.skill_damage(ME, MOB, 100)),
    (9000, fr.status(ME, RING, False)),
    (9200, fr.skill_damage(ME, MOB, 100)),
    (9900, fr.skill_damage(ME, MOB, 100)),
]
c_end = combat_of(fr.build(ME, _ev_end)[0])
ends = [(a[1], a[3]) for a in c_end.alerts if a[2] == "buff"]
check(ends == [(9000, "Anel dos Nibelungos acabou")],
      "aviso de buff que acabou: o Anel sorteado de novo não avisa; o que acabou de verdade avisa no instante -> %s"
      % ends)
# (2.4.0) sem nenhum pacote depois (personagem parado), o aviso sai quando o relógio da gravação passa do prazo, e
# não só no pacote seguinte (que podia demorar 12 s)
c_end2 = combat_of(fr.build(ME, _ev_end[:-2])[0])
_ends2 = []
for _t in (None, 9300, 9600):
    if _t is not None:
        c_end2.run_clock(_t)
    _ends2.append([(a[1], a[3]) for a in c_end2.alerts if a[2] == "buff"])
check(_ends2 == [[], [], [(9000, "Anel dos Nibelungos acabou")]],
      "aviso de buff que acabou: sem pacote depois, sai quando o relógio da gravação passa do prazo -> %s" % _ends2)

# --- captura de rede (teste): TCP, corte dos pacotes, sessões, o .rrf escrito e a XP exata ----------------------
import random  # noqa: E402
import struct as _st  # noqa: E402
import netcap  # noqa: E402
import netsession  # noqa: E402
import rrfwrite  # noqa: E402

_tab = netcap.PacketTable()
check(len(_tab.lens) > 1500 and _tab.lens.get(0x00B0) == 8 and _tab.lens.get(0x0983) == 29
      and _tab.lens.get(0x09FD) == -1 and _tab.cz.get(0x00A7) == 8 and _tab.cz_trailer == 1
      and 0x0ACC not in _tab.recorded and 0x00B0 in _tab.recorded and 0x08AE not in _tab.lens,
      "rede: a tabela de tamanhos (fixo, variável, o que só a rede traz, o byte a mais do que o jogo envia)")

# o fluxo TCP na ordem: segmentos fora de ordem, repetidos e sobrepostos
_s = netcap.Stream()
_out = []
for _seq, _d in ((1000, b"abc"), (1006, b"ghi"), (1003, b"def"), (1003, b"def"), (1005, b"fghij"), (1010, b"k")):
    _out += [d for d, _p, _g in _s.push(_seq, _d, netcap.PSH, 0.0)]
check(b"".join(_out) == b"abcdefghijk" and _s.gaps == 0 and _s.dup > 0,
      "rede: segmentos TCP fora de ordem, repetidos e sobrepostos saem na ordem, uma vez só -> %r" % b"".join(_out))
_s = netcap.Stream()
_s.push(1, b"x", 0, 0.0)
_r1 = _s.push(10, b"yz", 0, 0.1)
_r2 = _s.push(12, b"w", 0, 5.0)
check(_r1 == [] and [(d, g) for d, _p, g in _r2] == [(b"yz", True), (b"w", False)] and _s.gaps == 1 and _s.lost == 8,
      "rede: o que falta e não chega em 1,5 s é pulado, com o aviso de buraco -> %s" % _r2)

# o corte em pacotes: pedaços pequenos, id fora da tabela medido pela marca de fim de rajada, o byte a mais do jogo
_pk = [fr.skill_damage(ME, MOB, 100), fr.vanish(MOB), fr.status(ME, 10, True, 60000, 60000, 1),
       fr.spawn(MOB2, "mob", 1002, "Poring")]
_stream = b"".join(_pk)
_got = []
_f = netcap.Framer(_tab, lambda t, pid, d: _got.append(d))
for _i in range(0, len(_stream), 7):
    _f.feed(_stream[_i:_i + 7], _i + 7 >= len(_stream), False, _i)
check(_got == _pk and _f.skipped == 0 and _f.unknown == 0,
      "rede: pacotes fixos e variáveis cortados certo com o fluxo chegando de 7 em 7 bytes -> %d de %d" % (
          len(_got), len(_pk)))
_unk = _st.pack("<H", 0x0FF0) + b"\xff\xfe\xfd\xfc\xfb"
_tab2 = netcap.PacketTable()
_got, _notes = [], []
_f = netcap.Framer(_tab2, lambda t, pid, d: _got.append(d), lambda *a: _notes.append(a))
_f.feed(_pk[0] + _unk + _pk[1], True, False, 0)
check(_got == [_pk[0], _unk, _pk[1]] and _tab2.learned[0].get(0x0FF0) == {7: 1} and _notes and _notes[0][0] == "novo",
      "rede: um id fora da tabela é medido pelo que vem depois dele na rajada, anotado, e nada se perde -> %s"
      % (_tab2.learned[0],))
for _k in range(2):
    _f.feed(_unk + _pk[1], True, False, 1 + _k)
check(_tab2.lens.get(0x0FF0) == 7, "rede: visto 3 vezes com o mesmo tamanho, o id novo entra na tabela -> %s"
      % _tab2.lens.get(0x0FF0))
_cz = [_st.pack("<HHHI", 0x0438, 5, 28, MOB), _st.pack("<HHI", 0x00A7, 3, ME)]
_got = []
_f = netcap.Framer(_tab, lambda t, pid, d: _got.append(d), side=1)
_f.feed(_cz[0] + b"\xaa" + _cz[1] + b"\xbb", True, False, 0)
check(_got == _cz, "rede: o que o jogo envia leva 1 byte a mais por pacote, que fica de fora -> %d pacotes" % len(_got))
_got = []
_f = netcap.Framer(_tab, lambda t, pid, d: _got.append(d))
_f.synced = False                                 # entrou no meio da conexão: o 1º segmento é o resto de um pacote
_f.feed(b"\x13\x37\x00\x01\x02", True, False, 0)
_f.feed(_pk[1] + _pk[0], True, False, 1)
check(_got == [_pk[1], _pk[0]] and _f.skipped == 5,
      "rede: entrando no meio da conexão, o pedaço que não começa num pacote é jogado fora e o corte se acha")


def _frame(src, dst, sport, dport, seq, flags, data, pad=0):
    ip = _st.pack(">BBHHHBBH4s4s", 0x45, 0, 40 + len(data), 0, 0, 64, 6, 0, bytes(src), bytes(dst))
    tcp = _st.pack(">HHIIBBHHH", sport, dport, seq, 0, 5 << 4, flags, 65535, 0, 0)
    return b"\0" * 12 + b"\x08\x00" + ip + tcp + data + b"\0" * pad


_CLI, _SRV = (192, 168, 0, 2), (172, 65, 1, 1)
_fr = _frame(_SRV, _CLI, 10017, 50000, 77, netcap.PSH | netcap.ACK, b"oi", pad=6)
check(netcap.decode_frame(netcap.LINK_ETHERNET, _fr) == (bytes(_SRV), bytes(_CLI), 10017, 50000, 77, 0x18, b"oi")
      and netcap.decode_frame(netcap.DLT_RAW, _fr[14:-6])[6] == b"oi"
      and netcap.decode_frame(netcap.LINK_ETHERNET, _fr[:12] + b"\x08\x06" + _fr[14:]) is None,
      "rede: quadro Ethernet/IP/TCP (com o enchimento do fim de fora), IP puro (túnel de VPN) e o que não é IP")


def n_exp(aid, amount, var=1):
    return _st.pack("<HIqHH", rrf.P_EXP_GAIN, aid, amount, var, 0)


def n_total(var, value):
    return _st.pack("<HHq", rrf.P_EXP_TOTAL, var, value)


def _net_frames(bursts, seed=1):
    """[(t s, lado, [pacotes])] -> quadros TCP: cada rajada do servidor cortada em segmentos de tamanho sorteado
    (PSH no último), alguns trocados de ordem e repetidos; o que o jogo envia, um pacote por segmento com o byte
    a mais."""
    rnd = random.Random(seed)
    seq = [5000, 9000]
    out = []
    first = True
    for t, side, packets in bursts:
        if side:
            for p in packets:
                data = p + b"\x5a"
                out.append((t, _frame(_CLI, _SRV, 50000, 10017, seq[1], netcap.PSH | netcap.ACK, data)))
                seq[1] += len(data)
            continue
        data = b"".join(packets)
        segs = []
        while data:
            n = rnd.randint(1, 40)
            segs.append((seq[0], data[:n]))
            seq[0] += min(n, len(data))
            data = data[n:]
        frames = [_frame(_SRV, _CLI, 10017, 50000, s, (netcap.PSH if k == len(segs) - 1 else 0) | netcap.ACK, d)
                  for k, (s, d) in enumerate(segs)]
        for k in range(len(frames) - 1 if not first else 0):       # a 1ª rajada chega em ordem (é onde se entra)
            r = rnd.random()
            if r < 0.15:
                frames[k], frames[k + 1] = frames[k + 1], frames[k]
            elif r < 0.25:
                frames.insert(k, frames[k])
        out += [(t, f) for f in frames]
        first = False
    return out


def _net_run(bursts, known=None):
    """Passa as rajadas pela captura inteira (TCP -> pacotes -> sessões) e devolve (sessões, pasta)."""
    out = tempfile.mkdtemp(prefix="rmnet_test_")
    sess = netsession.Sessions(out, netcap.PacketTable(), backend="teste", known=known)
    cap = netcap.Capture(sess.table, sess)
    last = 0.0
    for t, frame in _net_frames(bursts):
        cap.frame(t, netcap.LINK_ETHERNET, frame)
        if t - last > 0.2:
            last = t
            sess.tick(t)
            cap.tick(t)
    cap.close_all()
    sess.close()
    return sess.sessions, out


# uma sessão pega no meio do jogo: o personagem se revela pelo item que usa; a XP exata e o nível vêm pelo servidor
_T0 = 1796000000.0
_NEED246 = xpmod.table_need(4302, 246)
_fight = [
    (0.00, 0, [fr.spawn(MOB, "mob", 1002, "Poring"), fr.spawn(MOB2, "mob", 1002, "Poring")]),
    (0.50, 1, [_st.pack("<HHI", 0x00A7, 3, ME)]),                 # usar item: o jogo envia a conta junto
    (0.60, 0, [fr.item_use(ME, 501, 9)]),
    (1.00, 0, [fr.skill_damage(ME, MOB, 700)]),
    (1.50, 0, [fr.skill_damage(ME, MOB, 300), fr.vanish(MOB), n_exp(ME, 5000), n_total(1, 105000), n_exp(ME, 0, 2)]),
    (2.00, 0, [fr.map_move("prt_fild08", 100, 100), fr.party_member(ME, "Aria", "prt_fild08", 4302, 246),
               n_total(22, _NEED246), _st.pack("<H", 0x0B1B)]),
    (3.00, 0, [fr.spawn(MOB2, "mob", 1002, "Poring"), fr.skill_damage(ME, MOB2, 900), fr.vanish(MOB2),
               n_exp(ME, 7000), n_total(1, 112000)]),
    (3.50, 0, [n_exp(ME, 40000), n_total(1, 152000)]),            # ganho sem abate ao lado (o grupo, fora da tela)
]
_sessions, _dir = _net_run([(_T0 + t, side, pk) for t, side, pk in _fight])
check(len(_sessions) == 1 and _sessions[0].state.aid == ME and not _sessions[0].owner_fresh
      and os.path.exists(_sessions[0].path) and os.path.exists(_sessions[0].path[:-4] + meter.NET_LOG_EXT),
      "rede: sessão pega no meio do jogo: o personagem é achado pelo item usado e nasce um .rrf com o diário ao lado")
if _sessions:
    _rf = meter.ReplayFile(_sessions[0].path, 15000)
    _rf.poll(max_bytes=1 << 30)
    _c = _rf.combat
    _s0 = _rf.session
    _mine = sum(h.dmg for h in _c.hits if h.src == ME)
    check(_rf.ready and _c.net and not _rf.reader.has_frames and _rf.reader.frames == [] and _mine == 1900
          and len(_c.death_log) == 2,
          "rede: o medidor lê a sessão (segmentos embaralhados e repetidos no caminho): mesmo dano e abates, sem FPS "
          "-> %s" % _mine)
    check(_s0.player == "Aria" and _s0.job == 4302 and _s0.base_level == 246 and _s0.base_exp == 100000
          and _s0.next_exp == _NEED246 and _c.map == "prt_fild08",
          "rede: nome, classe, nível e mapa chegam pela ficha do grupo ao carregar um mapa; a XP do começo é o 1º "
          "total menos o 1º ganho -> %s %s %s %s" % (_s0.job, _s0.base_level, _s0.base_exp, _s0.next_exp))
    _est = xpmod.estimate(_c, {})
    _pr = xpmod.progress(_c, {})
    check(_est.get("net") and _est["source"] == ("rede", None) and _est["xp"] == 52000 and _est["kill_xp"] == 12000
          and [x for _t, x in _est["extra"]] == [40000] and [r["total"] for r in _est["rows"]] == [5000.0, 7000.0]
          and _pr is not None and _pr["level"] == 246 and round(_pr["xp"]) == 152000
          and xpmod.need(_c, {}, 246) == _NEED246 and not xpmod.reading_wanted(_c, {}),
          "rede: XP exata: o total é a soma dos avisos do servidor, cada abate com o que rendeu, o ganho sem abate "
          "à parte, a barra no último aviso, e nenhuma leitura pedida -> %s %s" % (_est["xp"], _est["kill_xp"]))
    _lst = xpmod.estimate(_c, xpmod.calib_list({}))
    check(not _lst.get("net") and _lst["source"][0] == "lista" and xpmod._net_segments(_c, {})
          and xpmod._net_segments(_c, {})[0][2] == 12000 and xpmod._net_segments(_c, {})[0][3].startswith("rede")
          and meter.net_started_mid(_sessions[0].path) is True and not _c.net_fresh and not xpmod.net_trusted(_c)
          and xpmod.exact_segments(_c, {}) == [],
          "rede: as contas da calibração seguem pela lista; o trecho da rede mede só os abates (sem o ganho de longe) "
          "e a sessão pega no meio do jogo não calibra -> %s" % (xpmod._net_segments(_c, {}),))
    _o = xpmod.estimate(_c, {})["origin"]
    check(_o == dict(own=12000.0, party=0.0, far=40000.0, quest=0.0),
          "rede: de onde a XP veio (o servidor não diz): abates em que quem joga bateu, do grupo à vista, sem abate "
          "à vista e missões -> %s" % _o)
    # antes de o servidor dizer quem é o personagem (lendo só o começo), o nível sai da XP do nível
    _c2 = combat_of(fr.build(ME, [(0, fr.spawn(MOB, "mob", 1002, "Poring"))], player="", map_name="")[0])
    _c2.session.job = _c2.session.base_level = 0
    _c2.session.base_exp = _c2.session.next_exp = None
    _c2.handle(100, rrf.P_EXP_TOTAL, n_total(22, _NEED246))
    check(_c2.session.base_level == 246 and _c2.net,
          "rede: sem grupo, o nível sai da XP do nível inteiro que o servidor manda -> %s" % _c2.session.base_level)
    shutil.rmtree(_dir, ignore_errors=True)


# entrando no jogo com a captura ligada: a rajada inicial vira o cabeçalho (atributos, bolsa, vestidos, efeitos, grupo)
def _inv_normal(rows):
    body = b"".join(_st.pack("<hIBhI4IiB", idx, item, 3, qty, 0, 0, 0, 0, 0, 0, 1) for idx, item, qty in rows)
    return _st.pack("<HHB", 0x0B09, 5 + len(body), 0) + body


def _inv_equip(rows):
    body = b""
    for idx, item, wear, refine, grade, card in rows:
        body += (_st.pack("<hIBII4IiHHB", idx, item, 4, wear, wear, card, 0, 0, 0, 0, 0, 0, 0) + bytes(25)
                 + bytes([refine, grade, 1]))
    return _st.pack("<HHB", 0x0B39, 5 + len(body), 0) + body


_login = [
    (0.00, 0, [_st.pack("<HI", 0x0283, ME), _st.pack("<HI3sBBH", 0x02EB, 1, bytes([25, (1 << 6) | 9, 6 << 4]), 5, 5, 0)]),
    (0.90, 0, [_st.pack("<HHi", rrf.P_PARAM, rrf.SP_BASELEVEL, 250), _st.pack("<HIBii", rrf.P_LOOK, ME, 0, 4302, 0),
               fr.hp(90000, rrf.SP_MAXHP), _st.pack("<HHB", 0x0B08, 5, 0), _inv_normal([(2, 501, 30), (3, 7135, 4)]),
               _inv_equip([(4, 1201, 0x2, 9, 2, 4001), (5, 2301, 0, 0, 0, 0)]), _st.pack("<HH", 0x0B0B, 0),
               _st.pack("<HIHIIiii", 0x0984, ME, 10, 240000, 120000, 5, 0, 0),
               fr.party_list([(ME, "Aria", "prontera"), (OTHER, "Bob", "prontera")]), n_total(22, 999999999999),
               _st.pack("<H", 0x0B1B)]),
    (1.50, 0, [fr.spawn(MOB, "mob", 1002, "Poring"), fr.skill_damage(ME, MOB, 123)]),
    (2.00, 0, [_st.pack("<HB", 0x00B3, 1)]),                       # voltou para a tela de personagens
]
_sessions, _dir = _net_run([(_T0 + t, side, pk) for t, side, pk in _login])
check(len(_sessions) == 1 and _sessions[0].owner_fresh and _sessions[0].ended is not None,
      "rede: entrando no jogo, a sessão espera a rajada inicial acabar (0x0b1b) e fecha ao voltar para a tela de "
      "personagens")
if _sessions:
    _buf = open(_sessions[0].path, "rb").read()
    _h = rrf.Header(_buf)
    _s0 = rrf.Session(_h, _buf)
    _bag, _worn = rrf.items_at_start(_h, _buf)
    _sts = rrf.statuses_at_start(_h, _buf)
    _party = rrf.party_at_start(_h, _buf)
    check(_s0.aid == ME and _s0.player == "Aria" and _s0.job == 4302 and _s0.base_level == 250
          and _s0.base_exp is None and _s0.pos == (101, 150) and _s0.stats.get("maxhp") == 90000
          and sorted((it.item_id, it.slot) for it in _bag.values()) == [(501, 0), (1201, 2), (2301, 3), (7135, 1)]
          and [(it.item_id, it.refine, it.grade, it.cards, it.location) for it in _worn] == [(1201, 9, 2, [4001], 2)]
          and _sts == [(10, 240000, 120000)] and [(m["aid"], m["name"], m["map"]) for m in _party] ==
          [(ME, "Aria", "prontera"), (OTHER, "Bob", "prontera")],
          "rede: o cabeçalho escrito da rajada de entrada: classe, nível, posição, HP, bolsa, o item vestido com "
          "refino, grau e carta, o efeito já ligado e o grupo -> %s %s %s" % (
              _s0.base_level, [(it.item_id, it.location) for it in _worn], _sts))
    check(rrf.Header(fr.without_table(_buf)).scanned and rrf.Header(fr.without_table(_buf)).stream_offset
          == _h.stream_offset and [c[0] for c in sorted(_h.containers, key=lambda c: c[2])] ==
          list(rrfwrite.ORDER) + [rrf.CT_PACKET_STREAM],
          "rede: o arquivo tem os containers na ordem dos que o jogo grava, e a varredura sem a tabela acha todos")
    _kept, _dropped = rrfwrite.export_like_game(_sessions[0].path, os.path.join(_dir, "jogo.rrf"),
                                                netcap.PacketTable().recorded)
    _b2 = open(os.path.join(_dir, "jogo.rrf"), "rb").read()
    _h2 = rrf.Header(_b2)
    _ids = {pid for _t, pid, _d in rrf.StreamReader(_h2.keys, None).feed(_b2[_h2.stream_offset:])}
    _rd = dict(_h2.container_chunks(_b2, rrf.CT_REPLAY_DATA))
    check(_dropped >= 1 and rrf.P_EXP_TOTAL not in _ids and rrf.P_SKILL in _ids and rrf.Session(_h2, _b2).player == "Aria"
          and _st.unpack("<i", _rd[971])[0] == _kept and _st.unpack("<i", _rd[972])[0] == len(_b2),
          "rede: a cópia 'como o jogo grava' sai sem os pacotes que só a rede traz, com a contagem e o tamanho "
          "certos no cabeçalho -> %d mantidos, %d tirados" % (_kept, _dropped))
    _rf2 = meter.ReplayFile(_sessions[0].path, 15000)
    _rf2.poll(max_bytes=1 << 30)
    check(meter.net_started_mid(_sessions[0].path) is False and _rf2.combat.net and _rf2.combat.net_fresh
          and _rf2.combat.net_buffs_at == 0,
          "rede: a sessão que começou com o personagem entrando no jogo é completa (o diário diz), com os efeitos "
          "conhecidos desde o começo")
    shutil.rmtree(_dir, ignore_errors=True)
_RATES = bytes.fromhex("7b094400400d0300a086010038c10100" + "00" * 13 + "03" + "00" * 12 + "01" + "00" * 12
                       + "02a086010000000000983a0000")
check(rrf.parse_rates(_RATES) == (200.0, 100.0, 115.0, {"servidor": (100.0, 0.0, 15.0)}),
      "rede: as taxas que o servidor manda na entrada: EXP 200% (servidor +100), morte 100%, drop 115% (+15)")


# --- a XP pela rede, segunda leva: o evento que o servidor informa, o % dos bônus de conta, quem só recebe XP, as
# missões, os monstros que a tabela não tem e a calibração (só na sessão que começou no login)
def _net_combat(events, fresh=True, **kw):
    """Uma sessão da rede pronta, sem passar pela captura: o cabeçalho e o fluxo de um replay de teste."""
    data = fr.build(ME, events, **kw)[0]
    h = rrf.Header(data)
    c = meter.Combat(rrf.Session(h, data), 10000)
    c.net = True
    sts = rrf.statuses_at_start(h, data)
    c.start_statuses(sts)
    if sts:
        c.net_buffs_at = 0
    r = rrf.StreamReader(h.keys, rrf.WANTED)
    c.feed(r.feed(data[h.stream_offset:]), r.last_time)
    c.finished = True
    c.net_fresh = fresh
    c.path = os.path.join(tempfile.gettempdir(), "Rede_teste_%d.rrf" % len(events))
    return c


def _lv_spawn(aid, job, level):
    p = bytearray(fr.spawn(aid, "mob", job, "Bicho"))
    _st.pack_into("<h", p, 68, level)
    return bytes(p)


def _efst(efst, val, total=3600000):
    return _st.pack("<HIHIIiii", 0x0984, ME, efst, total, total, val, 0, 0)


def _kill(t, aid, job, level, gain, dmg=500):
    return [(t, _lv_spawn(aid, job, level)), (t + 100, fr.skill_damage(ME, aid, dmg)), (t + 200, fr.vanish(aid)),
            (t + 203, n_exp(ME, gain))]


_age, xpmod.MAX_AGE_S = xpmod.MAX_AGE_S, None
_KNOWN = 20920                                   # um monstro da tabela perto do nível 240 do personagem de teste
_klv, _kbase = xpmod.MOB_EXP[_KNOWN][:2]
_krow = _kbase * xpmod.penalty(_klv - 240) // 100

# o evento do servidor: o próprio servidor informa quando o personagem entra no jogo
_ca = _net_combat([(0, _lv_spawn(MOB, _KNOWN, _klv)), (500, _RATES)], xp=(77, 1000, 10 ** 9))
_cfg = {"xp_corr": {"77": {"band": "200+", "samples": [[1.2, 1000, "2026-10-01 10:00", "a#0", "prt_fild08", 10, 0]]}}}
_r = xpmod.net_rates(_ca)
_first = xpmod.net_server(_ca, _cfg)
check(_r is not None and _r["event"] == 100.0 and _r["drop_event"] == 15.0 and _first == 100
      and _cfg["xp_server_band"]["200+"].get("src") == "rede"
      and xpmod.settings(_cfg, _ca)["server"] == dict(on=True, pct=100.0, net=((500, 100.0),))
      and _cfg["xp_corr"]["77"]["samples"] == [] and xpmod.net_server(_ca, _cfg) is None
      and xpmod.server_said(_ca, _cfg) and xpmod.detect_server(_ca, _cfg) is None
      and _cfg["xp_learn"]["server"][-1].get("src") == "rede"
      and rrf.spawn_level(rrf.P_SPAWN_IDLE, _lv_spawn(MOB, _KNOWN, _klv)) == _klv and _ca.mob_levels == {_KNOWN: _klv},
      "rede: o evento do servidor vem das taxas que ele informa (+100%%): marcado na faixa do personagem, as medidas "
      "de antes saem, uma vez por sessão; o nível do monstro vem no pacote dele -> %s %s" % (_first, _ca.mob_levels))
# o evento muda no meio da sessão (+100% -> +110% -> sem evento): o servidor avisa na hora, e cada abate conta com o
# evento do momento dele, qualquer que seja o evento marcado hoje; o aviso novo também acerta o marcado
def _rates(event):
    p = bytearray(_RATES)
    _st.pack_into("<i", p, 4, (100 + event) * 1000)
    _st.pack_into("<i", p, len(p) - 12, event * 1000)
    return bytes(p)


_ev_cfg = {"xp_bonuses": {"server": {"on": True, "pct": 50.0}}}     # o evento marcado hoje é outro
_ce = _net_combat([(0, _rates(100))] + _kill(1000, MOB, _KNOWN, _klv, _krow * 2)
                  + [(5000, _rates(110))] + _kill(6000, MOB + 1, _KNOWN, _klv, _krow * 21 // 10)
                  + [(9000, _rates(0))] + _kill(10000, MOB + 2, _KNOWN, _klv, _krow), xp=(77, 1000, 10 ** 9))
_ev_first = xpmod.net_server(_ce, _ev_cfg)
_ev_sets = xpmod.settings(_ev_cfg, _ce)
_ev_fac = [xpmod.factor_at(t, xpmod.windows(_ce, _ev_cfg), _ev_sets) for t in (1200, 6200, 10200)]
check(xpmod.net_events(_ce) == ((0, 100.0), (5000, 110.0), (9000, 0.0)) and _ev_first == 0
      and _ev_sets["server"]["on"] is False and _ev_sets["server"].get("net") == xpmod.net_events(_ce)
      and [round(f, 3) for f in _ev_fac] == [2.0, 2.1, 1.0],
      "rede: o evento que o servidor informa ao longo da sessão vale abate a abate (+100%%, +110%%, sem evento) -> "
      "%s %s %s" % (_ev_first, _ev_sets["server"], _ev_fac))
check(xpmod.settings({"xp_mode": "lista", "xp_bonuses": {"server": {"on": True, "pct": 50.0}}}, _ce)["server"]
      == dict(on=True, pct=50.0)
      and round(xpmod.factor_at(1200, *xpmod._overridden(_ce, _ev_cfg, {"server": ("on", 200.0)})), 3) == 3.0
      and round(xpmod.factor_at(1200, *xpmod._overridden(_ce, _ev_cfg, {"server": ("off",)})), 3) == 1.0,
      "rede: em 'Pela lista abaixo' vale o evento que a pessoa marcou, e o simulador troca o do recorte inteiro")
# o aviso de depois acerta o marcado de novo (um por aviso); sem aviso novo, nada muda
_ce2 = _net_combat([(0, _rates(100))], xp=(77, 1000, 10 ** 9))
_ev_cfg2 = {}
_ev_a = xpmod.net_server(_ce2, _ev_cfg2)
_ev_b = xpmod.net_server(_ce2, _ev_cfg2)
_ce2.server_rates.append((7000,) + rrf.parse_rates(_rates(110)))
_ev_c = xpmod.net_server(_ce2, _ev_cfg2)
check((_ev_a, _ev_b, _ev_c) == (100, None, 110) and _ev_cfg2["xp_server_band"]["200+"]["pct"] == 110
      and xpmod.net_server(_ce2, _ev_cfg2) is None,
      "rede: cada aviso de taxas do servidor acerta o evento marcado (o da entrada e a troca no meio da sessão) -> "
      "%s %s %s" % (_ev_a, _ev_b, _ev_c))
_ca2 = _net_combat([(500, _RATES)], xp=(77, 1000, 10 ** 9))
_cfg2 = {"xp_bonuses": {"server": {"on": True, "pct": 100.0}}}
check(xpmod.net_server(_ca2, {"xp_mode": "lista"}) is None and xpmod.net_server(_ca2, _cfg2) is None
      and "xp_server_band" not in _cfg2 and xpmod.server_said(_ca2, _cfg2),
      "rede: em 'Pela lista abaixo' o evento informado não mexe na lista; igual ao que já valia, nada muda")
check(_cfg2.get("xp_server_ok") == {"200+": "%04d-%02d-%02d %02d:%02d" % tuple(_ca2.session.recorded_at[:5])}
      and not xpmod.server_open(_ca2, _cfg2) and "200+" in _cfg.get("xp_server_ok", {}),
      "rede: o evento que o servidor informa deixa a faixa conferida, igual ou não ao que valia: %s"
      % _cfg2.get("xp_server_ok"))

# o % dos bônus de conta vem no efeito (milésimos de %); o efeito que já estava ligado ganha o valor quando reenviado
_cb = _net_combat([(100, _efst(984, 10000)), (100, _efst(250, 100)), (200, fr.status(ME, 939, True, 3600000, 3600000, 30)),
                   (5000, n_total(1, 5))],
                  buffs=[(984, 3000000, 3600000, 3000000), (250, 600000, 1800000, 600000)])
_wb = xpmod.windows(_cb, {})
_pb = xpmod.parts_at(1000, _wb, xpmod.settings(xpmod.calib_list({}), _cb))
check(xpmod._sent_pct(20000) == 20.0 and xpmod._sent_pct(50) == 0 and _cb.status_val.get((ME, 984, 0)) == 10000
      and _cb.status_val.get((ME, 250, 0)) == 100 and _cb.net_buffs_at == 0 and _pb["g"] == 40.0 and _pb["p"] == 100.0,
      "rede: o VIP vale o %% que o servidor manda no efeito (10000 = +10%%), o Cetro sem esse valor fica no da lista, e "
      "o manual que já estava ligado ganha o %% quando o servidor reenvia o efeito -> g %s p %s" % (_pb["g"], _pb["p"]))

# quem só recebe XP (o grupo mata fora da tela): total, origem, começo do farm e ritmo saem dos ganhos da rede
_cp = _net_combat([(t, n_exp(ME, 1000)) for t in range(5000, 725000, 5000)], xp=(77, 1000, 10 ** 9))
_ep = xpmod.estimate(_cp, {})
_pace = xpmod.recent_pace(_cp, {})
_eta = xpmod.time_to_level(_cp, {})
check(_ep["xp"] == 144000 and _ep["origin"] == dict(own=0.0, party=0.0, far=144000.0, quest=0.0) and _ep["kills"] == 0
      and xpmod.farm_start(_cp) is not None and not xpmod.no_known_xp(_cp) and _pace is not None
      and abs(_pace / 12000.0 - 1.0) < 0.05 and _eta[0] is not None and xpmod.calibration_hint(_cp, {}) is None,
      "rede: quem só recebe XP do grupo tem total, ritmo (12.000/min, não 10x isso) e tempo até o nível -> %s"
      % (_pace and round(_pace)))

# o chefe de quem leva o MVP, na conta exata: os dois ganhos que vêm depois do aviso (o do MVP e o do abate) são da
# morte dele, mesmo com uma cria sumindo junto (o leitor dava o do MVP à morte mais antiga e o do abate ficava sem
# morte, na XP "sem abate ao lado"); os outros ganhos seguem como antes
_bn = _net_combat([(0, fr.spawn(MOB, "mob", 1252, "Hatii")), (0, fr.spawn(MOB + 1, "mob", 1002, "Poring")),
                   (100, fr.skill_damage(ME, MOB, 600)), (150, fr.skill_damage(ME, MOB + 1, 10)),
                   (300, fr.vanish(MOB + 1, 1)), (300, fr.vanish(MOB, 1)), (300, fr.mvp_exp(227664)),
                   (300, n_exp(ME, 796824)), (300, n_exp(ME, 853739)), (300, n_exp(ME, 55)), (9000, n_exp(ME, 7))],
                  xp=(7204, 0, 10 ** 12))
_stn = xpmod._net_state(_bn)
_ebn = xpmod.estimate(_bn, {})
_rb = [r for r in _ebn["rows"] if r["mob"] == 1252]
check(_stn["by_kill"] == {(300, MOB): 796824 + 853739, (300, MOB + 1): 55} and _stn["other"] == [(9000, 7)]
      and len(_rb) == 1 and _rb[0]["total"] == 796824 + 853739 and _rb[0].get("mvp") == 227664,
      "XP exata do chefe: os dois ganhos depois do aviso de MVP vão para a morte do chefe, não para a cria que sumiu "
      "junto nem para a XP sem abate -> %s %s" % (_stn["by_kill"], _stn["other"]))

# missões: a recompensa exata (as grandes vêm em parcelas), a que confere com a tabela e a que o Milagre não dobra
_QNEW = 990001
_cq = _net_combat([(10000, fr.quest_done(_QNEW)), (10000, n_exp(ME, 300)), (10020, n_exp(ME, 300)), (10020, n_exp(ME, 300)),
                   (10044, fr.quest_done(5970)), (10044, n_exp(ME, 1745867)), (20000, n_total(1, 5))],
                  xp=(77, 1000, 10 ** 9))
_cfgq = {}
_eq = xpmod.estimate(_cq, _cfgq)
_lq = xpmod.net_learn(_cq, _cfgq)
_obs = {q["quest"]: q for q in _cfgq["xp_learn"]["quests"]}
check(sorted((q["quest"], q["xp"]) for q in _eq["quests"]) == [(5970, 1745867.0), (_QNEW, 900.0)] and _lq
      and _cfgq["xp_quests"] == {str(_QNEW): dict(base=900, level=240, mult=1.0, src="rede", rule=2)}
      and _obs[_QNEW].get("paid") == 900 and _obs[5970].get("known") == 1745867 and _obs[5970].get("net") == 1
      and not xpmod.net_learn(_cq, _cfgq),
      "rede: a recompensa exata de cada missão (3 parcelas somadas na entrega dela); a nova é aprendida, a que "
      "confere com a tabela só vai para o registro -> %s" % (_cfgq.get("xp_quests"),))
_cm = _net_combat([(100, fr.status(ME, 160, True, 3600000, 3600000, 1)), (10000, fr.quest_done(5964)),
                   (10000, n_exp(ME, 2 * 698346800)), (10044, fr.quest_done(5970)), (10044, n_exp(ME, 1745867)),
                   (15000, fr.quest_done(5966)), (15000, n_exp(ME, 5000000000)), (20000, n_total(1, 5))],
                  xp=(77, 1000, 10 ** 9))
_cfgm = {"xp_quests": {"5970": dict(base=999, level=240, mult=1.0, src="rede", mir=False)}}   # de antes: sem a marca
_before_m = xpmod.quest_base(5970, _cfgm)
_lm = xpmod.net_learn(_cm, _cfgm)
_obm = {q["quest"]: q for q in _cfgm["xp_learn"]["quests"]}
_rows_m = {q["quest"]: q for q in xpmod.quest_rows(_cm, _cfgm)}
check(_before_m == 1745867.0 and _lm and set(_cfgm["xp_quests"]) == {"5970", "5966"}
      and _cfgm["xp_quests"]["5966"] == dict(base=5000000000, level=240, mult=1.0, src="rede", rule=2)
      and _obm[5964].get("paid") == 2 * 698346800 and _obm[5964].get("known") == 1396693600
      and _obm[5964].get("rule") == 2 and all(o.get("mir") is None and not o.get("doubt") for o in _obm.values())
      and _rows_m[5964]["mult"] == 1.0 and _rows_m[5970]["mult"] == 1.0 and _rows_m[5970]["xp"] == 1745867.0
      and _rows_m[5966]["xp"] == 5000000000.0,
      "rede: o Milagre não entra na missão: com ele ativo na entrega, o Jantar do Diabo e o Mímico pagam a recompensa "
      "da tabela (só o registro) e a que paga outra coisa é aprendida com a marca da regra; a aprendida de antes, sem "
      "a marca, não vale -> %s" % (_cfgm.get("xp_quests"),))
_cmid = _net_combat([(10000, fr.quest_done(_QNEW)), (10000, n_exp(ME, 300)), (20000, n_total(1, 5))], fresh=False,
                    xp=(77, 1000, 10 ** 9))
_cfgmid = {}
check(not xpmod.net_learn(_cmid, _cfgmid) and not _cfgmid.get("xp_quests"),
      "rede: a sessão pega no meio do jogo não ensina missões (os efeitos de antes não aparecem)")

# monstros que a tabela não tem: a XP exata dos abates sozinho, com o nível que veio no pacote dele
_UNK = 29999
_ev = []
for _i in range(6):
    _ev += _kill(1000 + 2000 * _i, 70000 + _i, _UNK, 240, 5000)
_cu = _net_combat(_ev, xp=(77, 1000, 10 ** 9))
_cfgu = {}
_eu = xpmod.estimate(_cu, _cfgu)
_lu = xpmod.net_learn(_cu, _cfgu)
_cu2 = combat_of(fr.build(ME, _kill(1000, 70000, _UNK, 240, 0)[:3], xp=(77, 1000, 10 ** 9))[0])
_row_u = xpmod.kills(_cu2)[0][0]
check(_UNK not in xpmod.MOB_EXP and _eu["no_table"] == 6 and _eu["kill_xp"] == 30000 and _lu
      and _cfgu["xp_mobs"] == {str(_UNK): [240, 5000]} and xpmod.LEARNED_MOBS == {_UNK: [240, 5000]}
      and _cfgu["xp_learn"]["unknown"][str(_UNK)]["net"]["base"] == 5000 and _row_u["xp"] == 5000 and _row_u["learned"],
      "rede: o monstro fora da tabela tem a XP aprendida dos abates sozinho (6 iguais): vai para o registro e para a "
      "tabela deste PC, e a gravação comum passa a estimar -> %s" % (_cfgu.get("xp_mobs"),))
xpmod.use_learned({})
check(xpmod.LEARNED_MOBS == {}, "rede: a tabela aprendida sai junto com a configuração")

# calibração: a sessão desde o login mede real ÷ lista só nos abates; a medida absurda fica só no registro
def _farm(mult, fresh=True):
    ev = [(0, n_total(22, 10 ** 9))]
    for i in range(34):
        ev += _kill(1000 + 20000 * i, 80000 + i, _KNOWN, _klv, int(_krow * mult))
    ev += [(300000, fr.quest_done(5970)), (300000, n_exp(ME, 1745867)), (400000, n_exp(ME, 123456))]
    return _net_combat(ev, fresh=fresh, xp=(77, 1000, 10 ** 9))


_cg = _farm(1.1)
_cfgg = {}
_corr = xpmod.calibrate(_cg, _cfgg, None, live=True)
_smp = (_cfgg.get("xp_corr") or {}).get("77", {}).get("samples") or []
_logm = [m for m in _cfgg["xp_learn"]["measures"] if m.get("net")]
check(len(_smp) == 1 and abs(_smp[0][0] - 1.1) < 0.001 and _smp[0][3].endswith("#rede0") and _smp[0][5] == 34
      and _corr is not None and abs(_corr - 1.1) < 0.001 and len(_logm) == 1 and not _logm[0]["odd"]
      and _logm[0]["mob_ratio"] == [[_KNOWN, 1.1, 34]]
      and abs(xpmod.net_vs_list(_cg, _cfgg)["ratio"] - 1.1) < 0.001
      and abs(sum(r["total"] for r in xpmod.estimate(_cg, _cfgg)["rows"]) - 34 * int(_krow * 1.1)) < 1,
      "rede: a sessão desde o login calibra o mapa com a XP dos abates (a missão e o ganho de longe ficam de fora): "
      "real ÷ lista = 1,10 -> %s" % (_smp and _smp[0][:1],))
_cg2 = _farm(2.0)
_cfgg2 = {}
xpmod.calibrate(_cg2, _cfgg2, None, live=True)
_logm2 = [m for m in _cfgg2["xp_learn"]["measures"] if m.get("net")]
check(not ((_cfgg2.get("xp_corr") or {}).get("77", {}).get("samples")) and len(_logm2) == 1 and _logm2[0]["odd"] == 1,
      "rede: real ÷ lista de 2,0 (um efeito grande que a lista não viu) não vira medida do mapa: só o registro")
_cg3 = _farm(1.1, fresh=False)
_cfgg3 = {}
check(xpmod.calibrate(_cg3, _cfgg3, None, live=True) is None and not _cfgg3.get("xp_corr")
      and xpmod.exact_segments(_cg3, _cfgg3) == [],
      "rede: a sessão pega no meio do jogo não calibra (o equipamento e os efeitos de antes não aparecem)")
_rep_n = xpreport.text(dict(_cfgu, xp_learn=dict(_cfgu["xp_learn"], quests=_cfgm["xp_learn"]["quests"],
                                                 measures=_logm, server=_cfg["xp_learn"]["server"])), "9.9.9")
check("pela rede: nível 240" in _rep_n and "pela rede: o servidor pagou 5.000.000.000" in _rep_n and "(rede)" in _rep_n
      and "informado pelo servidor" in _rep_n and '"net":1' in _rep_n and '"rule":2' in _rep_n
      and "real ÷ lista por monstro" in _rep_n,
      "rede: o relatório de aprendizado mostra o que a rede mediu (monstro novo, missão paga, medida, evento)")
# a sessão pega no meio do jogo, ainda sem nível: o nível que chega depois de XP ganha é uma subida
def _no_level(events):
    data = fr.build(ME, events, xp=(77, 1000, 10 ** 9))[0]
    h = rrf.Header(data)
    c = meter.Combat(rrf.Session(h, data), 10000)
    c.net = True
    c.session.base_level = 0
    r = rrf.StreamReader(h.keys, rrf.WANTED)
    c.feed(r.feed(data[h.stream_offset:]), r.last_time)
    return c


_lvpk = _st.pack("<HHi", rrf.P_PARAM, rrf.SP_BASELEVEL, 247)
_cl1 = _no_level([(1000, n_exp(ME, 5000)), (2000, _lvpk)])
_cl2 = _no_level([(2000, _lvpk), (3000, n_exp(ME, 5000))])
_cs = netsession.CharState()
_cs.aid = ME
_cs.feed(netsession.P_EXP, n_exp(ME, 5000))
_cs.feed(rrf.P_PARAM, _lvpk)
_cs2 = netsession.CharState()
_cs2.aid = ME
_cs2.feed(rrf.P_PARAM, _lvpk)
check(_cl1.session.base_level == 246 and _cl1.level_ups == [(2000, 247)] and _cl2.session.base_level == 247
      and not _cl2.level_ups and (_cs.base_level, _cs.start_level) == (247, 246)
      and (_cs2.base_level, _cs2.start_level) == (247, 247),
      "rede: sessão pega no meio do jogo: o nível que chega depois de XP ganha é uma subida (o do começo era um a "
      "menos); antes de qualquer XP, é o nível mesmo -> %s %s" % (_cl1.session.base_level, _cl1.level_ups))

# o relatório de teste automático: o real ao lado da lista e do que a versão de replay mostraria, sem nada pessoal
import nettest  # noqa: E402
_cfgt = {}
_ct = _farm(1.1)
_rep = nettest.build(_ct, _cfgt, "9.9.9", "teste")
_dump = json.dumps(_rep, ensure_ascii=False)
_x = _rep["xp"]
check(_cfgt == {} and _rep["session"]["trusted"] and _rep["session"]["kills"] == 34 and "Tester" not in _dump
      and "Rede_teste" not in _dump and _x["list"]["n"] == 34 and _x["list"]["ratio"] == 1.1
      and _x["origin"]["far"] == 123456 and _x["origin"]["quest"] == 1745867
      and [(q["quest"], q["paid"], q["parts"]) for q in _x["quests"]] == [(5970, 1745867, 1)]
      and _x["shares"]["sozinho"]["n"] == 34 and len(_x["states"]) == 1 and _x["states"][0]["ratio"] == 1.1
      and _x["mobs"][0]["mob"] == _KNOWN and _x["mobs"][0]["ratio"] == 1.1 and _x["replay"]["comparable"]
      and abs(_x["replay"]["ratio_kills"] - 1 / 1.1) < 0.001 and _x["timeline"] and _ct.net
      and abs(sum(r["total"] for r in xpmod.estimate(_ct, _cfgt)["rows"]) - 34 * int(_krow * 1.1)) < 1,
      "rede: o relatório de teste põe o real ao lado da lista (1,10) e do que a versão de replay mostraria (0,909), "
      "por estado dos bônus, por monstro e por divisão, sem nomes e sem mexer na configuração -> %s"
      % (_x["list"]["ratio"],))
_rep_mid = nettest.build(_farm(1.1, fresh=False), {}, "9.9.9")
_nm = nettest.report_name(os.path.join("x", "Rede_2026-12-02_17-15-06_Aria.rrf"), "segredo")
_td = tempfile.mkdtemp(prefix="rmtest_")
open(os.path.join(_td, "Rede_2026-12-02_17-15-06_Aria.rrf"), "wb").close()
open(os.path.join(_td, "Rede_2026-12-02_18-00-00_Bob.rrf"), "wb").close()
os.makedirs(nettest.out_dir(_td))
open(os.path.join(nettest.out_dir(_td), _nm), "w").close()
_pend = nettest.pending(_td, "segredo")
check(not _rep_mid["xp"]["replay"]["comparable"] and _rep_mid["notes"] and _nm.startswith("teste_2026-12-02_17-15-06_")
      and "Aria" not in _nm and [os.path.basename(p)[:24] for p in _pend] == ["Rede_2026-12-02_18-00-00"]
      and nettest.command(os.path.join(_td, "a.rrf"), True)[-3:] == [nettest.ARG, os.path.join(_td, "a.rrf"), "--viva"],
      "rede: o relatório da sessão pega no meio avisa que a comparação não vale; o nome do arquivo não leva o do "
      "personagem; só a sessão sem relatório fica na fila -> %s" % _nm)
shutil.rmtree(_td, ignore_errors=True)

# a limpeza das sessões antigas: compacta depois de 2 dias, apaga depois de 30 (só com relatório) ou acima do limite
import netclean  # noqa: E402
import zipfile as _zip  # noqa: E402
_td = tempfile.mkdtemp(prefix="rmclean_")
_nowc = 1800000000.0


def _sess(name, days, size=1000):
    p = os.path.join(_td, name + ".rrf")
    for path in (p, p[:-4] + ".rede.jsonl"):
        with open(path, "wb") as f:
            f.write(os.urandom(size))
        os.utime(path, (_nowc - days * 86400, _nowc - days * 86400))
    return p


_new, _old, _busy = _sess("Rede_nova", 0.5), _sess("Rede_velha", 3), _sess("Rede_aberta", 5)
_z40 = netclean.pack(_sess("Rede_40_com", 40))
_z41 = netclean.pack(_sess("Rede_41_sem", 41))
_z70 = netclean.pack(_sess("Rede_70_sem", 70))
_none = netclean.sweep(_td, "nada", [_busy], _nowc)
_ticks = []
_only = netclean.sweep(_td, "compactar", [_busy], _nowc, lambda p: "com" in p, tick=lambda: _ticks.append(1))
_names1 = sorted(os.listdir(_td))
_res = netclean.sweep(_td, "padrao", [_busy], _nowc, lambda p: "com" in p)
_names2 = sorted(os.listdir(_td))
with _zip.ZipFile(os.path.join(_td, "Rede_velha.zip")) as _zf:
    _inside = sorted(_zf.namelist())
_back = netclean.unpack(os.path.join(_td, "Rede_velha.zip"))
check(_none == dict(packed=0, deleted=0, freed=0) and _only["packed"] == 1 and _only["deleted"] == 0 and _ticks == [1]
      and "Rede_velha.zip" in _names1 and "Rede_velha.rrf" not in _names1 and "Rede_40_com.zip" in _names1
      and _res["deleted"] == 2 and _names2 == ["Rede_41_sem.zip", "Rede_aberta.rede.jsonl", "Rede_aberta.rrf",
                                              "Rede_nova.rede.jsonl", "Rede_nova.rrf", "Rede_velha.zip"]
      and _inside == ["Rede_velha.rede.jsonl", "Rede_velha.rrf"] and _back is not None and os.path.getsize(_back) == 1000
      and abs(os.path.getmtime(os.path.join(_td, "Rede_velha.zip")) - (_nowc - 3 * 86400)) < 2,
      "rede: a limpeza compacta a sessão encerrada há mais de 2 dias, apaga o .zip de mais de 30 dias que já tem "
      "relatório (e o de mais de 60 mesmo sem), não mexe na sessão aberta nem na nova -> %s" % (_names2,))
_keep, netclean.KEEP_MB = netclean.KEEP_MB, 0
_res2 = netclean.sweep(_td, "padrao", [_busy], _nowc, lambda p: True)
netclean.KEEP_MB = _keep
check(_res2["deleted"] == 2 and not [n for n in os.listdir(_td) if n.endswith(".zip")]
      and os.path.exists(_new) and os.path.exists(_busy),
      "rede: acima do tamanho da pasta saem os .zip mais antigos; as sessões soltas ficam")
shutil.rmtree(_td, ignore_errors=True)

# a lista de personagens da captura: aparece com mais de um jogo e sem escolha; a escolha vale e fica guardada
import ui_net  # noqa: E402


class _NetApp:
    def __init__(self, rows, follow="", clients=None):
        self.cfg = {"net_follow": follow}
        self.watcher = types.SimpleNamespace(pinned=False, file=None, net_dir=None, net_live=set(), net_closed=set(), net_choice=None,
                                             refresh_folders=lambda: None)
        self.net = dict(dir="x", st=dict(sessions=rows, clients=clients, out="o"), choice=None, client=None,
                        auto=False, asked=False, at=1.0, starting=0.0, stopping=0.0, again=False, clicked=0.0, heals=0,
                        msg="", busy="")
        self.dirty = False

    def save(self):
        pass


_r1 = dict(path=os.path.join("r", "Rede_a.rrf"), name="Aria", job=4302, level=248, map="jor_ab02", started=1.0)
_r2 = dict(path=os.path.join("r", "Rede_b.rrf"), name="", job=4064, level=134, map="prt_mk", started=2.0)
_r3 = dict(path=os.path.join("r", "Rede_c.rrf"), name="Bob", started=0.5, ended=9.0)
_na = _NetApp([_r1, _r2, _r3])
_items0 = ui_net.pick_items(_na)
_ask0 = ui_net.picker(_na)
ui_net.choose(_na, os.path.normcase(_r2["path"]))
_items1 = ui_net.pick_items(_na)
_nb = _NetApp([_r1, _r2], follow="Aria")
check([s["name"] for s in ui_net.sessions(_na)] == ["Aria", ""] and _ask0 and len(_items0) == 3 and _items0[-1][2]
      and _items0[0][1].startswith("Aria · ") and "248" in _items0[0][1] and "jor_ab02" in _items0[0][1]
      and _na.net["client"] == ui_net.ckey(_r2) and _na.net["asked"] and not ui_net.picker(_na)
      and [on for _k, _t, on in _items1] == [False, True, False] and _na.cfg["net_follow"] == ""
      and not ui_net.picker(_nb) and [on for _k, _t, on in ui_net.pick_items(_nb)] == [True, False, False]
      and not ui_net.picker(_NetApp([_r1])),
      "rede: com mais de um jogo aberto e sem escolha, a lista de personagens aparece; o escolhido vale enquanto a "
      "sessão dele durar, e o nome guardado de outra vez dispensa a pergunta -> %s" % ([t for _k, t, _o in _items0],))
ui_net.choose(_na, os.path.normcase(_r1["path"]))
check(_na.cfg["net_follow"] == "Aria" and _na.net["client"] == ui_net.ckey(_r1) and not _na.net["auto"],
      "rede: escolher um personagem com nome guarda o nome para as próximas vezes")
# o único jogo aberto é escolha provisória: o personagem guardado, quando aparece em outro jogo, passa na frente
_fs = dict(path="s", name="Bruna", client="g1", started=1, rate=3)
_fa = dict(path="a", name="Aria", client="g2", started=2, rate=9)
_fn = dict(client=None, choice=None, asked=False, auto=False)
_f1 = _fn["choice"] = ui_net.follow(_fn, "Aria", dict(clients=["g1", "g2"]), {"s": _fs})
_f1soft = _fn.get("soft")
_f2 = _fn["choice"] = ui_net.follow(_fn, "Aria", dict(clients=["g1", "g2"]), {"s": _fs, "a": _fa})
_fm = dict(client=None, choice=None, asked=False, auto=False)
ui_net.follow(_fm, "Caio", dict(clients=["g1", "g2"]), {"s": _fs})
_f3 = ui_net.follow(_fm, "Caio", dict(clients=["g1", "g2"]), {"s": _fs, "a": _fa})
_fh = dict(client="g1", choice="s", asked=True, auto=False, soft=False)          # escolhido à mão: não troca
_f4 = ui_net.follow(_fh, "Aria", dict(clients=["g1", "g2"]), {"s": _fs, "a": _fa})
check((_f1, _f1soft, _f2, _fn["client"], _fn.get("soft"), _fn["asked"]) == ("s", True, "a", "g2", False, True)
      and (_f3, _fm["client"], _fm.get("soft")) == ("s", "g1", True) and (_f4, _fh["client"]) == ("s", "g1"),
      "rede: o jogo que entrou por ser o único aberto dá lugar ao personagem guardado quando ele aparece em outro "
      "jogo (antes o widget ficava preso no primeiro, sem perguntar); sem o guardado aberto, e no escolhido à mão, "
      "nada muda -> %s %s %s / %s %s / %s" % (_f1, _f2, _fn, _f3, _fm, _f4))
ui_net.choose(_na, "")
check(_na.net["auto"] and _na.net["client"] is None and _na.cfg["net_follow"] == ""
      and [on for _k, _t, on in ui_net.pick_items(_na)] == [False, False, True],
      "rede: \"o mais ativo\" é uma escolha: fica marcada e o widget passa a seguir quem mais recebe pacotes")


# as sessões gravadas: as sem atividade (as que nascem ao trocar de personagem, o personagem parado) não tomam o
# lugar das outras no menu, e a janela "Sessões de rede" mostra todas (o usuário, 2026-12-15)
import netrun as _netrun_s  # noqa: E402
import nettest as _nettest_s  # noqa: E402
_tds = tempfile.mkdtemp()
_sdir = _netrun_s.out_dir(_tds)
os.makedirs(_nettest_s.out_dir(_sdir))


def _ses(name, size, rep=None):
    with open(os.path.join(_sdir, name), "wb") as fh:
        fh.write(b"x" * size)
    if rep is not None:
        _rp = os.path.join(_nettest_s.out_dir(_sdir),
                           _nettest_s.report_name(os.path.splitext(name)[0] + ".rrf", "rm"))
        with open(_rp, "w", encoding="utf-8") as fh:
            json.dump(dict(session=dict(rep, finished=True)), fh)


_ses("Rede_2026-12-09_09-00-00_Aria.rrf", 3000, dict(kills=0, mins=0.4, maps=["prontera"], job=4302, level0=250))
_ses("Rede_2026-12-10_10-00-00_Aria.rrf", 90000, dict(kills=0, mins=42.0, maps=["prontera"], job=4302, level0=250))
_ses("Rede_2026-12-11_11-30-00_Aria.rrf", 5000, dict(kills=12, mins=30.5, maps=["prt_fild08", "prontera"], job=4302,
                                                    level0=249, level1=250))
_ses("Rede_2026-12-12_12-00-00_Bruna.zip", 300 * 1024, dict(kills=0, mins=55.0, maps=["alde_alche"], job=4259,
                                                           level0=200))
_ses("Rede_2026-12-12_18-00-00_Bruna.zip", 20 * 1024, dict(kills=0, mins=3.0, maps=["prontera"], job=4259, level0=200))
_ses("Rede_2026-12-13_13-00-00_Caio.rrf", 4000)                                   # sem relatório e pequena
_ses("Rede_2026-12-14_14-00-00_Dora.rrf", 2000)                                   # aberta agora
_ses("anotacoes.txt", 10)
_sa = _NetApp([])
_sa.net["dir"] = _tds
_sa.watcher.net_live = {os.path.join(_sdir, "Rede_2026-12-14_14-00-00_Dora.rrf")}
_all_s = ui_net.session_rows(_sdir, "rm", list(_sa.watcher.net_live))
_rec_s = ui_net.recent(_sa)
_by_s = {r["name"]: r for r in _all_s}
_r11 = _by_s["Rede_2026-12-11_11-30-00_Aria.rrf"]
_cells = ui_net.session_cells(_r11)
check([r["when"] for r in _all_s] == ["14/12 14:00", "13/12 13:00", "12/12 18:00", "12/12 12:00", "11/12 11:30",
                                       "10/12 10:00", "09/12 09:00"]
      and [r["busy"] for r in _all_s] == [True, False, False, True, True, False, False]
      and [r["when"] for r in _rec_s] == ["14/12 14:00", "12/12 12:00", "11/12 11:30"]
      and _rec_s[0]["live"] and _rec_s[1]["packed"] and _rec_s[1]["who"] == "Bruna"
      and ui_net.session_numbers(_r11) == (1830000, 12) and ui_net.session_numbers(_by_s[
          "Rede_2026-12-13_13-00-00_Caio.rrf"]) == (None, None)
      and _cells[0] == "11/12/26 11:30" and _cells[1] == "Aria" and "250" in _cells[2] and _cells[3].endswith(" +1")
      and _cells[5] == "12" and ui_net.session_cells(_r11, hide=True)[1] == "—"
      and [r["when"] for r in ui_net.session_match(_all_s, "", False)] == [r["when"] for r in _rec_s]
      and len(ui_net.session_match(_all_s, "", True)) == 7
      and [r["when"] for r in ui_net.session_match(_all_s, "prt_fild08", True)] == ["11/12 11:30"]
      and [r["when"] for r in ui_net.session_match(_all_s, "bruna", True)] == ["12/12 18:00", "12/12 12:00"]
      and [r["when"] for r in ui_net.session_match(_all_s, "bruna", False)] == ["12/12 12:00"]
      and ui_net.session_match(_all_s, "aria 09/12", True)[0]["when"] == "09/12 09:00",
      "rede: a sessão sem abate e pequena (a de trocar de personagem, a do personagem parado 42 min) sai das "
      "recentes; a com abates, a grande (criação de itens) e a aberta agora ficam; a janela lista todas e a busca "
      "acha por personagem, mapa e data -> %s" % [(r["when"], r["busy"]) for r in _all_s])
# com o resumo no Histórico (abates) a sessão conta, mesmo pequena e sem relatório; sem nenhuma com atividade, o menu
# mostra as últimas como estão
_sa.farm_history = types.SimpleNamespace(records=[dict(file="Rede_2026-12-13_13-00-00_Caio.rrf", kills=7,
                                                         dur=600000, map="gef_fild08")])
_rec_f = ui_net.recent(_sa)
_tdq = tempfile.mkdtemp()
os.makedirs(_netrun_s.out_dir(_tdq))
with open(os.path.join(_netrun_s.out_dir(_tdq), "Rede_2026-12-01_01-00-00_Aria.rrf"), "wb") as fh:
    fh.write(b"x" * 100)
_sq = _NetApp([])
_sq.net["dir"] = _tdq
check([r["when"] for r in _rec_f] == ["14/12 14:00", "13/12 13:00", "12/12 12:00", "11/12 11:30"]
      and ui_net.session_numbers(_rec_f[1]) == (600000, 7)
      and [r["when"] for r in ui_net.recent(_sq)] == ["01/12 01:00"] and not ui_net.recent(_sq)[0]["busy"]
      and ui_net.recent(_NetApp([])) == [],
      "rede: a sessão com abates no Histórico conta; sem nenhuma sessão com atividade, o menu mostra as últimas "
      "-> %s" % [r["when"] for r in _rec_f])
shutil.rmtree(_tds, ignore_errors=True)
shutil.rmtree(_tdq, ignore_errors=True)


# o widget segue o JOGO escolhido (o processo), de sessão em sessão: trocar de personagem nele não pula para outro jogo
def _nrow(name, client, started, rate=1.0, **kw):
    return dict(path=os.path.join("r", "Rede_%s.rrf" % name), name=name, client=client, started=started, rate=rate, **kw)


def _nlive(rows):
    return {os.path.normcase(s["path"]): s for s in rows if not s.get("ended")}


def _nstep(n, rows, clients, want=""):
    n["choice"] = ui_net.follow(n, want, dict(clients=clients), _nlive(rows))
    return os.path.basename(n["choice"])[5:-4] if n["choice"] else None


_card, _sci = _nrow("Cardeal", 100, 1.0, 50.0), _nrow("Cientista", 200, 2.0, 80.0)
_nf = dict(client=None, auto=False, asked=False, choice=None)
_f1 = _nstep(_nf, [_card], [100])                                   # um jogo só: é ele
_f2 = _nstep(_nf, [_card, _sci], [100, 200])                        # abriu outro jogo, mais ativo: fica no Cardeal
_card_out = dict(_card, ended=9.0)
_f3 = _nstep(_nf, [_card_out, _sci], [100, 200])                    # o Cardeal foi para a tela de personagens
_alt = _nrow("Alt", 100, 10.0)
_f4 = _nstep(_nf, [_card_out, _sci, _alt], [100, 200])              # outro personagem no MESMO jogo
_held4 = _nf["client"]
_gone = [_nstep(_nf, [_card_out, _sci, dict(_alt, ended=20.0)], [200]) for _k in range(ui_net.GONE_TICKS)]
_f5 = _gone[-1]                                                     # o jogo fechou: sobra um só, é ele
check((_f1, _f2, _f3, _f4, _f5) == ("Cardeal", "Cardeal", "Cardeal", "Alt", "Cientista") and _held4 == 100
      and _gone[:-1] == ["Alt"] * (ui_net.GONE_TICKS - 1)           # (uma leitura sem o jogo não basta)
      and _nf["client"] == 200 and not _nf["asked"],
      "rede: o widget segue o jogo escolhido: com o personagem na tela de personagens fica na sessão que acabou (não "
      "pula para o personagem do outro jogo), segue o próximo personagem do mesmo jogo, e só quando o jogo fecha passa "
      "para o que sobrou -> %s" % ((_f1, _f2, _f3, _f4, _f5),))
_na2 = dict(client=None, auto=True, asked=True, choice=None)
_a1 = _nstep(_na2, [_card, _sci], [100, 200])
_a2 = _nstep(_na2, [dict(_card, rate=12.0), dict(_sci, rate=3.0)], [100, 200])
_a3 = _nstep(_na2, [dict(_card, rate=200.0), dict(_sci, rate=3.0)], [100, 200])
_nw = dict(client=None, auto=False, asked=False, choice=None)
_w0 = _nstep(_nw, [_card, _sci], [100, 200])
_w0_held = _nw["client"]
_w1 = _nstep(_nw, [_card, _sci], [100, 200], want="Cientista")
check((_a1, _a2, _a3) == ("Cientista", "Cientista", "Cardeal") and _na2["client"] is None
      and _w0 == "Cientista" and _w0_held is None and (_w1, _nw["client"], _nw["asked"]) == ("Cientista", 200, True),
      "rede: \"o mais ativo\" troca só quando outro está bem mais ativo; sem escolha e com dois jogos ninguém é "
      "fixado (a lista pergunta); o nome guardado de outra vez fixa o jogo dele sem perguntar -> %s" % ((_a1, _a2, _a3),))

# o resumo da sessão da rede: só a que teve um acontecimento ou 5 min de jogo de verdade
_cw = _net_combat([(1000, n_exp(ME, 5000)), (400000, n_exp(ME, 5000))], xp=(77, 1000, 10 ** 9))
_cidle = _net_combat([(1000, fr.spawn(MOB, "mob", 1002, "Poring")), (400000, fr.spawn(MOB2, "mob", 1002, "Poring"))],
                     xp=(77, 1000, 10 ** 9))
_cshort = _net_combat([(1000, n_exp(ME, 5000)), (90000, n_exp(ME, 1))], xp=(77, 1000, 10 ** 9))
check(session.net_worth(_cw, dict(hl=[])) and not session.net_worth(_cidle, dict(hl=[]))
      and not session.net_worth(_cidle, dict(hl=[dict(key="long")])) and not session.net_worth(_cshort, dict(hl=[]))
      and session.net_worth(_cshort, dict(hl=[dict(key="boss")])) and session.played(_cw) and not session.played(_cidle),
      "rede: o resumo da sessão sai para a que teve um acontecimento (chefe, carta, subida de nível...) ou 5 min de "
      "jogo (XP, golpes ou criação); a passagem pela cidade e o personagem parado não têm resumo")


# parar e ligar de novo: o widget espera a captura anterior fechar e religa sozinho; o clique duplo vale um
class _FakeRun:
    def __init__(self):
        self.alive, self.stop_file, self.started, self.stopped = True, False, 0, 0

    def status(self, cfg_dir, now=None):
        return dict(sessions=[], out="o") if self.alive else None

    def stopping(self, cfg_dir):
        return self.stop_file

    def stop(self, cfg_dir):
        self.stopped += 1
        self.stop_file = True

    def start(self, cfg_dir, backend="auto"):
        self.started += 1
        self.stop_file = False
        return True

    def last_status(self, cfg_dir):
        return {}

    def pid_alive(self, pid):
        return self.alive

    def needs_admin(self, backend="auto"):
        return False


_real_run, ui_net.netrun = ui_net.netrun, _FakeRun()
_real_state, ui_net.npcap_state = ui_net.npcap_state, lambda: "ok"    # com o Npcap (sem ele nada liga: mais abaixo)
_fk = ui_net.netrun
_ns = _NetApp([])
_ns.cfg["net_on"] = True
ui_net.button(_ns, False)                                           # ■: para
_s1 = (_fk.stopped, bool(_ns.net["stopping"]), ui_net.running(_ns), _ns.cfg["net_on"])
ui_net.button(_ns, True)                                            # o 2º clique de um clique duplo: não vale
_s2 = (_fk.started, _ns.net["again"])
_ns.net["clicked"] = 0.0
ui_net.button(_ns, True)                                            # ▶ com a anterior ainda fechando
_s3 = (_fk.started, _ns.net["again"], ui_net.running(_ns), _ns.cfg["net_on"])
_ns.net["at"] = 0.0
ui_net.tick(_ns, time.time())                                       # o processo ainda não disse que parou: espera
_s4 = (_fk.started, bool(_ns.net["stopping"]))
_fk.alive = False
_ns.net["at"] = 0.0
ui_net.tick(_ns, time.time())                                       # parou: liga a nova na hora
_s5 = (_fk.started, _ns.net["again"], bool(_ns.net["stopping"]), bool(_ns.net["starting"]))
_fk.alive = True
_ns.net["at"] = 0.0
ui_net.tick(_ns, time.time())
_s6 = (ui_net.running(_ns), bool(_ns.net["starting"]))
_fk.alive = False                                                   # o processo caiu sem ninguém pedir
_ns.net["at"] = 0.0
ui_net.tick(_ns, time.time())
_s7 = (_fk.started, _ns.net["heals"])
ui_net.netrun = _real_run
check(_s1 == (1, True, False, False) and _s2 == (0, False) and _s3 == (0, True, True, True) and _s4 == (0, True)
      and _s5 == (1, False, False, True) and _s6 == (True, False) and _s7 == (2, 1),
      "rede: parar e ligar em seguida: o botão vira na hora, o 2º clique de um clique duplo não desfaz o 1º, a captura "
      "nova só abre quando a anterior acabou de fechar, e a que cai sozinha é religada -> %s"
      % ((_s1, _s2, _s3, _s4, _s5, _s6, _s7),))


# uma leitura sem o estado da captura não é a captura parando (o usuário, 2026-12-08: o resumo da sessão apareceu
# sozinho no meio de uma sessão de produção de 1 h 30). Só para quando a captura diz que parou, quando o processo
# dela acaba ou quando o estado some por LOST_S
class _FakeLive(_FakeRun):
    proc, last = True, {}

    def status(self, cfg_dir, now=None):
        return dict(sessions=[dict(_r1)], out="o", pid=4321) if self.alive else None

    def last_status(self, cfg_dir):
        return self.last

    def pid_alive(self, pid):
        return self.proc


ui_net.netrun = _fl = _FakeLive()                 # (o Npcap segue "ok", como no teste acima)
_nl = _NetApp([])
_nl.cfg["net_on"] = True
_nl.net["st"] = None


def _ltick(at, alive=True, proc=True, last=None):
    _fl.alive, _fl.proc, _fl.last = alive, proc, last or {}
    _nl.net["at"] = 0.0
    ui_net.tick(_nl, 1000.0 + at)
    return len(_nl.watcher.net_live), _fl.started, _nl.net["st"] is not None


_l = [_ltick(0), _ltick(1, alive=False), _ltick(5, alive=False), _ltick(6),
      _ltick(6 + ui_net.LOST_S - 0.5, alive=False), _ltick(6 + ui_net.LOST_S + 0.5, alive=False),
      _ltick(100), _ltick(101, alive=False, proc=False),
      _ltick(200), _ltick(201, alive=False, last=dict(stopped=True))]
ui_net.netrun = _real_run
check(_l == [(1, 0, True), (1, 0, True), (1, 0, True), (1, 0, True), (1, 0, True), (0, 1, False),
             (1, 1, True), (0, 2, False), (1, 2, True), (0, 3, False)],
      "rede: uma leitura sem o estado da captura (ou alguns segundos dele parado) com o processo de pé não encerra "
      "as sessões nem religa nada; encerra quando o estado some por LOST_S, quando o processo acaba ou quando a "
      "captura diz que parou -> %s" % (_l,))

# a leitura do estado que cai bem na hora em que o arquivo é regravado: tenta de novo antes de desistir
_tds = tempfile.mkdtemp(prefix="rmstat_")
ui_net.netrun._write(os.path.join(_tds, ui_net.netrun.STATUS), dict(pid=1, sessions=[]))
_deny = [0]


def _open_busy(path, *a, **k):
    if _deny[0] > 0 and str(path).endswith(ui_net.netrun.STATUS):
        _deny[0] -= 1
        raise PermissionError(13, "acesso negado")
    return open(path, *a, **k)


ui_net.netrun.open = _open_busy
_real_wait, ui_net.netrun.READ_RETRY_S = ui_net.netrun.READ_RETRY_S, 0.0
_rd = []
for _k in (0, 1, ui_net.netrun.READ_TRIES - 1, ui_net.netrun.READ_TRIES):
    _deny[0] = _k
    _rd.append(ui_net.netrun.status(_tds) is not None)
_deny[0] = 0
_rd.append(ui_net.netrun.last_status(_tds) == dict(pid=1, sessions=[]))
_rd.append(ui_net.netrun.status(os.path.join(_tds, "nada")) is None)
del ui_net.netrun.open
ui_net.netrun.READ_RETRY_S = _real_wait
shutil.rmtree(_tds, ignore_errors=True)
_o = [types.SimpleNamespace(k=k, ended=None if k in (0, 3, 19) else 5.0) for k in range(20)]
_srows = [s.k for s in ui_net.netrun.status_sessions(_o)]
check(_rd == [True, True, True, False, True, True] and _srows == [0, 3] + list(range(8, 20))
      and [s.k for s in ui_net.netrun.status_sessions(_o[:5])] == [0, 1, 2, 3, 4],
      "rede: a leitura do estado tenta de novo quando o arquivo está sendo regravado; e a sessão aberta há muito "
      "tempo segue no estado mesmo com mais de 12 sessões depois dela -> %s" % ((_rd, _srows),))


# sem o Npcap não há captura (o modo sem ele saiu em 2026-12-07: o firewall do Windows barrava o que o servidor
# manda): o ▶ abre a janela que leva à página dele, e nada é aberto por baixo
class _NpRun(_FakeRun):
    def __init__(self, admin=False):
        _FakeRun.__init__(self)
        self.alive, self.admin = False, admin

    def needs_admin(self, backend="auto"):
        return self.admin


_helped = []
_real_help, ui_net.npcap_help = ui_net.npcap_help, lambda app, go=False: _helped.append(go)
ui_net.netrun = _nr = _NpRun()
ui_net.npcap_state = lambda: "falta"
_np = _NetApp([])
_np.net["st"] = None
_np.cfg["net_seen"] = True
_g1 = (ui_net.start(_np), _nr.started, list(_helped), _np.net["msg"])               # o ▶: a janela, e nada liga
_g2 = (ui_net.start(_np, ask=False), _nr.started, list(_helped), bool(_np.net["msg"]), ui_net.running(_np))
ui_net.npcap_state = lambda: "ok"                                   # instalou com o programa aberto: liga, sem janela
_g3 = (ui_net.start(_np), _nr.started, list(_helped), _np.net["msg"], ui_net.running(_np))
ui_net.netrun, ui_net.npcap_state, ui_net.npcap_help = _real_run, _real_state, _real_help
_tx = [ui_net.npcap_texts(k) for k in ("falta", "restrito", "ok")]
check(_g1 == (False, 0, [True], "") and _g2 == (False, 0, [True], True, False) and _g3 == (True, 1, [True], "", True)
      and len({t for t, _b in _tx}) == 3 and "npcap.com" in _tx[0][1] and "Administrators only" in _tx[1][1]
      and not hasattr(netcap, "RawLive") and not hasattr(ui_net, "BACKENDS"),
      "rede: sem o Npcap o ▶ abre a janela que leva à página dele e nada liga (o programa ligando sozinho só deixa o "
      "recado no rodapé); com ele instalado liga direto -> %s" % ((_g1, _g2, _g3),))

import netrun as _nrun  # noqa: E402
_nc_keep = (netcap.npcap, netcap.npcap_admin_only, netcap.is_admin)


def _adm(lib, only, admin):
    netcap.npcap = lambda fresh=False: lib
    netcap.npcap_admin_only = lambda: only
    netcap.is_admin = lambda: admin
    return _nrun.needs_admin()


_ad = [_adm(None, False, False), _adm(object(), False, False), _adm(object(), True, False), _adm(object(), True, True)]
netcap.npcap, netcap.npcap_admin_only, netcap.is_admin = _nc_keep
_dir_calls = []
_nc_dir, _nc_lib = netcap._npcap_dir, netcap._NPCAP
_empty = tempfile.mkdtemp()
netcap._npcap_dir = lambda: (_dir_calls.append(1), _empty)[1]
netcap._NPCAP = False
_c1 = (netcap.npcap(), len(_dir_calls))                             # o "não tem" guardado: nem olha de novo
_c2 = (netcap.npcap(fresh=True), len(_dir_calls))                   # o widget: olha de novo
_c3 = netcap.npcap_installed()
_c4 = netcap.open_sources(None)
netcap._npcap_dir, netcap._NPCAP = _nc_dir, _nc_lib
shutil.rmtree(_empty, ignore_errors=True)
check(_ad == [False, False, True, False] and _c1 == (None, 0) and _c2[0] is None
      and (os.name != "nt" or _c2[1] >= 1) and _c3 is False and _c4 == ([], "npcap", ["Npcap não instalado"]),
      "rede: o Npcap é a única fonte ao vivo (sem ele não abre nada, e pedir administrador não adianta); administrador "
      "só com o Npcap restrito a administradores; o widget nota o Npcap instalado com o programa aberto -> %s"
      % ((_ad, _c1, _c2, _c3, _c4),))


# religar com o jogo aberto: a conexão que a captura anterior seguia é reconhecida no primeiro pacote
def _npk(sess, flow, t, data, side=0):
    sess.packet(flow, side, t, _st.unpack_from("<H", data)[0], data)


def _restored_sessions(wrong=False, syn=False):
    out = tempfile.mkdtemp(prefix="rmnet_rest_")
    asked = []

    def restore(flow):
        asked.append(flow.pid)
        return dict(aid=ME, gid=777, name="Aria", name_from="personagens", job=4302, sex=1, base_level=246,
                    job_level=50, map="prt_fild08")
    sess = netsession.Sessions(out, netcap.PacketTable(), backend="teste", restore=restore)
    flow = netcap.Flow((bytes(_CLI), 50001, bytes(_SRV), 10017), _T0)
    flow.pid, flow.syn = 4321, syn
    sess.flow_open(flow)
    _npk(sess, flow, _T0 + 0.1, fr.spawn(MOB, "mob", 1002, "Poring"))
    first = len(sess.sessions)
    _npk(sess, flow, _T0 + 0.5, n_exp(OTHER if wrong else ME, 5000))
    _npk(sess, flow, _T0 + 0.6, fr.spawn(MOB2, "mob", 1002, "Poring"))
    return sess, flow, first, asked, out


_sr, _fl, _first, _asked, _dir_r = _restored_sessions()
_s0r = _sr.sessions[0] if _sr.sessions else None
check(_first == 1 and _asked == [4321] and _s0r is not None and _s0r.state.aid == ME and _s0r.state.name == "Aria"
      and _s0r.state.name_from == "personagens" and _s0r.state.map == "prt_fild08" and _s0r.client == 4321
      and _s0r.flow is _fl and not _s0r.owner_fresh and not _fl.user.restored and len(_sr.sessions) == 1,
      "rede: religando a captura com o jogo aberto, a conexão que a anterior seguia é reconhecida e a sessão começa "
      "no primeiro pacote (sem esperar item, skill ou troca de mapa); segue sendo uma sessão parcial")
_sr.close()
shutil.rmtree(_dir_r, ignore_errors=True)
_sr, _fl, _first, _asked, _dir_r = _restored_sessions(wrong=True)
check(_first == 1 and len(_sr.sessions) == 2 and _sr.sessions[0].ended is not None
      and _sr.sessions[0].why == "a conexão era de outro personagem" and _sr.sessions[1].state.aid == OTHER
      and _sr.sessions[1].state.name == "",
      "rede: se a conta que o jogo mostra não é a da lembrança, a sessão aberta com ela acaba e outra começa com a "
      "conta certa")
_sr.close()
shutil.rmtree(_dir_r, ignore_errors=True)
_sr, _fl, _first, _asked, _dir_r = _restored_sessions(syn=True)
check(_asked == [] and _first == 0, "rede: a conexão vista desde o começo não usa a lembrança (o servidor diz quem é)")
_sr.close()
shutil.rmtree(_dir_r, ignore_errors=True)
# --- o cabeçalho da sessão da captura é o COMEÇO dela (2026-12-14). No ROLatam cada mapa é outro servidor de mapa:
# a conexão fecha e outra continua a sessão. Até a 2.3.0 a conexão nova não herdava o começo, e o cabeçalho ficava com
# o mapa, o nível e a XP da última troca: quem abria a sessão depois lia tudo com o nível do fim (do 140 ao 150 = 150)
_N140, _N141, _N142 = (xpmod.table_need(4064, lv) for lv in (140, 141, 142))


def _moving_session():
    out = tempfile.mkdtemp(prefix="rmnet_move_")
    sess = netsession.Sessions(out, netcap.PacketTable(), backend="teste")

    def conn(port, t, burst):
        flow = netcap.Flow((bytes(_CLI), port, bytes(_SRV), 10017), t)
        flow.pid, flow.syn = 4321, True
        sess.flow_open(flow)
        _npk(sess, flow, t, _st.pack("<HI", 0x0283, ME))
        _npk(sess, flow, t, _st.pack("<HI3sBBH", 0x02EB, 1, bytes([25, (1 << 6) | 9, 6 << 4]), 5, 5, 0))
        for p in burst + [_st.pack("<H", 0x0B1B)]:
            _npk(sess, flow, t + 0.3, p)
        return flow

    def leave(flow, t, name):
        _npk(sess, flow, t, fr.server_move(name, 50, 60))
        flow.last = t
        sess.flow_close(flow)

    f1 = conn(50001, _T0, [_st.pack("<HIBii", rrf.P_LOOK, ME, 0, 4064, 0), fr.hp(90000, rrf.SP_MAXHP),
                           fr.party_member(ME, "Aria", "prontera", 4064, 140), n_total(22, _N140)])
    _npk(sess, f1, _T0 + 1.0, fr.spawn(MOB, "mob", 1002, "Poring"))
    _npk(sess, f1, _T0 + 1.5, fr.vanish(MOB))
    _npk(sess, f1, _T0 + 1.5, n_exp(ME, 5000))
    _npk(sess, f1, _T0 + 1.5, n_total(1, 105000))
    _npk(sess, f1, _T0 + 2.0, n_exp(ME, _N140))
    _npk(sess, f1, _T0 + 2.0, _st.pack("<HHi", rrf.P_PARAM, rrf.SP_BASELEVEL, 141))
    _npk(sess, f1, _T0 + 2.0, n_total(22, _N141))
    _npk(sess, f1, _T0 + 2.0, n_total(1, 105000))
    sess.tick(_T0 + 2.5)
    leave(f1, _T0 + 3.0, "prt_fild08")
    f2 = conn(50002, _T0 + 3.2, [fr.hp(95000, rrf.SP_MAXHP), fr.party_member(ME, "Aria", "prt_fild08", 4064, 141),
                                 n_total(22, _N141)])
    _npk(sess, f2, _T0 + 4.0, n_exp(ME, _N141))
    _npk(sess, f2, _T0 + 4.0, _st.pack("<HHi", rrf.P_PARAM, rrf.SP_BASELEVEL, 142))
    _npk(sess, f2, _T0 + 4.0, n_total(22, _N142))
    _npk(sess, f2, _T0 + 4.0, n_total(1, 105000))
    sess.tick(_T0 + 4.5)
    leave(f2, _T0 + 5.0, "izlude")
    f3 = conn(50003, _T0 + 5.2, [fr.hp(97000, rrf.SP_MAXHP), fr.party_member(ME, "Aria", "izlude", 4064, 142),
                                 n_total(22, _N142)])
    _npk(sess, f3, _T0 + 6.0, n_exp(ME, 700))
    _npk(sess, f3, _T0 + 6.0, n_total(1, 105700))
    sess.tick(_T0 + 6.5)
    sess.close()
    return sess, out


_ms, _dir_m = _moving_session()
check(len(_ms.sessions) == 1 and _ms.sessions[0].state.map == "izlude" and _ms.sessions[0].state.base_level == 142
      and _ms.sessions[0].state.start_map == "prontera" and _ms.sessions[0].state.start_level == 140,
      "rede: três conexões (um servidor de mapa por mapa) são uma sessão só, e ela sabe onde e em que nível começou "
      "-> %s" % [(s.state.map, s.state.start_map, s.state.base_level, s.state.start_level) for s in _ms.sessions])
if _ms.sessions:
    _pm = _ms.sessions[0].path
    _bm = open(_pm, "rb").read()
    _hm = rrf.Header(_bm)
    _sm = rrf.Session(_hm, _bm)
    check(_sm.map == "prontera" and _sm.base_level == 140 and _sm.base_exp == 100000 and _sm.next_exp == _N140
          and _sm.stats.get("maxhp") == 90000 and _sm.job == 4064 and (meter.net_first(_pm) or {}).get("comeco") == 1,
          "rede: o cabeçalho do arquivo fica com o COMEÇO da sessão (mapa, nível, XP, XP do nível, HP) depois de duas "
          "trocas de servidor de mapa -> %s %s %s %s %s" % (_sm.map, _sm.base_level, _sm.base_exp, _sm.next_exp,
                                                            _sm.stats.get("maxhp")))
    _rfm = meter.ReplayFile(_pm, 15000)
    _rfm.poll(max_bytes=1 << 30)
    _cm = _rfm.combat
    check([lv for _t, lv in _cm.level_ups] == [141, 142] and [m for _a, _b, m in _cm.map_spans()] ==
          ["prontera", "prt_fild08", "izlude"] and xpmod.level_at(_cm, 1000) == 140 and xpmod.level_at(_cm, 4500) == 142
          and not _cm.net_head_late,
          "rede: lida depois de acabar, a sessão tem as duas subidas de nível e os três mapas na ordem -> %s %s"
          % (_cm.level_ups, [m for _a, _b, m in _cm.map_spans()]))
    # a mesma sessão como as capturas até a 2.3.0 a gravavam: o cabeçalho com o mapa, o nível e a XP do FIM, e o
    # diário sem a marca. O leitor conserta pelo que o fluxo traz
    _old_dir = tempfile.mkdtemp(prefix="rmnet_old_")
    _old = os.path.join(_old_dir, "Rede_antiga.rrf")
    _ev_old = [(1500, n_exp(ME, 5000)), (1500, n_total(1, 105000)), (1600, n_total(22, _N140)),
               (2000, n_exp(ME, _N140)), (2000, _st.pack("<HHi", rrf.P_PARAM, rrf.SP_BASELEVEL, 141)),
               (2000, n_total(22, _N141)), (2000, n_total(1, 105000)),
               (3000, fr.server_move("prt_fild08", 50, 60)),
               (4000, _st.pack("<HHi", rrf.P_PARAM, rrf.SP_BASELEVEL, 142)), (4000, n_total(22, _N142)),
               (5000, fr.server_move("izlude", 50, 60)), (6000, n_exp(ME, 700)), (6000, n_total(1, 105700))]
    with open(_old, "wb") as _fh:
        _fh.write(fr.build(ME, _ev_old, player="Aria", map_name="izlude", xp=(777, 105000, _N142))[0])
    with open(_old[:-4] + meter.NET_LOG_EXT, "w", encoding="utf-8") as _fh:
        _fh.write(json.dumps({"t": 0, "e": "inicio", "versao": 1, "inicio_no_meio": False}) + "\n")
    _rfo = meter.ReplayFile(_old, 15000)
    _rfo.poll(max_bytes=1 << 30)
    _co = _rfo.combat
    check(_rfo.session.base_level == 140 and [lv for _t, lv in _co.level_ups] == [141, 142]
          and _rfo.session.base_exp == 100000 and _rfo.session.next_exp == _N140
          and [m for _a, _b, m in _co.map_spans()] == ["", "prt_fild08", "izlude"],
          "rede: sessão gravada até a 2.3.0 (cabeçalho com o nível 240, o mapa e a XP do fim): o leitor acha o nível "
          "e a XP do começo pelo fluxo, e o mapa de antes da primeira troca fica sem nome em vez de errado -> %s %s %s %s"
          % (_rfo.session.base_level, _co.level_ups, _rfo.session.base_exp, [m for _a, _b, m in _co.map_spans()]))
    # ...e com um teleporte dentro do mapa antes da primeira troca, o mapa do começo é o do teleporte
    with open(_old, "wb") as _fh:
        _fh.write(fr.build(ME, [(500, fr.map_move("moc_fild01", 10, 10))] + _ev_old, player="Aria", map_name="izlude",
                           xp=(777, 105000, _N142))[0])
    _rfo = meter.ReplayFile(_old, 15000)
    _rfo.poll(max_bytes=1 << 30)
    check([m for _a, _b, m in _rfo.combat.map_spans()] == ["moc_fild01", "prt_fild08", "izlude"]
          and len(_rfo.combat.teleports) == 1,
          "rede: sessão antiga: o teleporte antes da primeira troca diz o mapa do começo -> %s"
          % [m for _a, _b, m in _rfo.combat.map_spans()])
    # ...e a cópia SEM o diário (compartilhada): a XP do nível do primeiro aviso diz o nível do começo pela tabela
    # da classe, e o cabeçalho com nível maior mostra que é uma captura antiga (o mapa do começo fica sem nome)
    _N238, _N239 = xpmod.table_need(4302, 238), xpmod.table_need(4302, 239)
    _lone = os.path.join(_old_dir, "Rede_sozinha.rrf")
    with open(_lone, "wb") as _fh:
        _fh.write(fr.build(ME, [(100, n_total(22, _N238)), (1500, n_exp(ME, 5000)), (1500, n_total(1, 105000)),
                                (3000, fr.server_move("prt_fild08", 50, 60)), (3100, n_total(22, _N238)),
                                (4000, _st.pack("<HHi", rrf.P_PARAM, rrf.SP_BASELEVEL, 239)),
                                (4000, n_total(22, _N239)), (5000, fr.server_move("izlude", 50, 60))],
                           player="Aria", map_name="izlude", xp=(777, 105000, _N239))[0])
    _rfl = meter.ReplayFile(_lone, 15000)
    _rfl.poll(max_bytes=1 << 30)
    check(_rfl.session.base_level == 238 and _rfl.combat.level_ups == [(4000, 239)] and _rfl.combat.net_old
          and [m for _a, _b, m in _rfl.combat.map_spans()] == ["", "prt_fild08", "izlude"]
          and _rfl.session.next_exp == _N238 and _rfl.session.base_exp == 100000,
          "rede: cópia sem diário de uma captura antiga: a XP do nível do primeiro aviso acha o nível do começo -> "
          "%s %s %s" % (_rfl.session.base_level, _rfl.combat.level_ups, [m for _a, _b, m in _rfl.combat.map_spans()]))
    # o cabeçalho certo (o nível confere com a XP do nível) não muda, e o aviso de nível igual ao do cabeçalho numa
    # sessão que soube do nível por ele (começada com o jogo aberto) vira a subida de nível
    with open(_lone, "wb") as _fh:
        _fh.write(fr.build(ME, [(1500, n_exp(ME, 5000)), (1500, n_total(1, 105000)),
                                (4000, _st.pack("<HHi", rrf.P_PARAM, rrf.SP_BASELEVEL, 240)),
                                (5000, fr.server_move("izlude", 50, 60))],
                           player="Aria", map_name="prontera", xp=(777, 100000, 5))[0])
    _rfl = meter.ReplayFile(_lone, 15000)
    _rfl.poll(max_bytes=1 << 30)
    check(_rfl.session.base_level == 239 and _rfl.combat.level_ups == [(4000, 240)] and not _rfl.combat.net_old
          and [m for _a, _b, m in _rfl.combat.map_spans()] == ["prontera", "izlude"],
          "rede: o primeiro aviso de nível igual ao do cabeçalho é a subida para ele (o servidor só manda o nível "
          "quando sobe) -> %s %s" % (_rfl.session.base_level, _rfl.combat.level_ups))
    shutil.rmtree(_old_dir, ignore_errors=True)
shutil.rmtree(_dir_m, ignore_errors=True)
# quem grava muda de classe na gravação (a 4ª classe no 200): vale daí em diante; montaria não é troca de classe
_cj = combat_of(fr.build(ME, [(1000, _st.pack("<HIBii", rrf.P_LOOK, ME, 0, 4086, 0)),
                              (2000, _st.pack("<HIBii", rrf.P_LOOK, ME, 0, 4253, 0)),
                              (3000, _st.pack("<HIBii", rrf.P_LOOK, OTHER, 0, 4252, 0))], player="Aria")[0])
_cj0 = _cj.session.job
_cj.session.job = 4064
for _t, _p in ((1000, _st.pack("<HIBii", rrf.P_LOOK, ME, 0, 4086, 0)), (2000, _st.pack("<HIBii", rrf.P_LOOK, ME, 0, 4253, 0)),
               (3000, _st.pack("<HIBii", rrf.P_LOOK, OTHER, 0, 4252, 0))):
    _cj.handle(_t, rrf.P_LOOK, _p)
check(_cj.session.job == 4253 and _cj.job_log == [(2000, 4064, 4253)],
      "classe: a troca de classe de quem grava no meio da gravação vale (3ª -> 4ª); o Madogear e a classe dos outros "
      "não mudam nada -> %s %s" % (_cj.session.job, _cj.job_log))

import netrun as _netrun  # noqa: E402
_dir_r = tempfile.mkdtemp(prefix="rmnet_resume_")
_conn = ["192.168.0.2", 50001, "172.65.1.1", 10017]
with open(os.path.join(_dir_r, _netrun.STATUS), "w", encoding="utf-8") as _fh:
    json.dump(dict(now=1000.0, stopped=True, resume=[dict(conn=_conn, pid=4321, aid=ME, name="Aria", at=1000.0),
                                                     dict(conn=["1.1.1.1", 1, "2.2.2.2", 2], pid=0, aid=7, at=999.0),
                                                     dict(conn=["x"], pid=5, aid=7)]), _fh)
_res_ok = _netrun.load_resume(_dir_r, now=1000.0 + 3600)
_res_old = _netrun.load_resume(_dir_r, now=1000.0 + _netrun.RESUME_S + 1)
check(list(_res_ok) == [("192.168.0.2", 50001, "172.65.1.1", 10017)] and _res_ok[tuple(_conn)]["aid"] == ME
      and _res_old == {} and _netrun.only_one(_dir_r, 0.2) in (True, None),
      "rede: a lembrança das conexões vem do último estado da captura, vale por 12 h e ignora o que veio torto")
shutil.rmtree(_dir_r, ignore_errors=True)
# ...e no processo de captura: só vale para a mesma conexão do mesmo processo do jogo, uma vez; o mapa, só se faz pouco
_rnow = time.time()
_k1, _k2, _k3 = (("192.168.0.2", p, "172.65.1.1", 10017) for p in (50001, 50002, 50003))
_rn = object.__new__(_netrun.Runner)
_rn._resume = {_k1: dict(conn=list(_k1), pid=4321, aid=ME, map="prt_fild08", at=_rnow - 10),
               _k2: dict(conn=list(_k2), pid=4321, aid=OTHER, map="alberta", at=_rnow - 1000),
               _k3: dict(conn=list(_k3), pid=77, aid=5, map="izlude", at=_rnow - 10)}
_rn.replay, _rn.log = False, lambda text: None
_live_flow = netcap.Flow((bytes(_CLI), 50009, bytes(_SRV), 10017), _T0)
_live_flow.pid = 555
_live_st = netsession.CharState()
_live_st.aid, _live_st.gid, _live_st.name, _live_st.map = 31, 32, "Aria", "prt_mk"
_rn.sessions = types.SimpleNamespace(sessions=[
    types.SimpleNamespace(ended=None, flow=_live_flow, state=_live_st),
    types.SimpleNamespace(ended=5.0, flow=_live_flow, state=_live_st)])
_rn.ports = types.SimpleNamespace(conns={(bytes(_CLI), 50001, bytes(_SRV), 10017): 4321,
                                         (bytes(_CLI), 50002, bytes(_SRV), 10017): 4321})
_rrows = _rn.resume_rows(_rnow)


def _rflow(port, pid):
    f = netcap.Flow((bytes(_CLI), port, bytes(_SRV), 10017), _T0)
    f.pid = pid
    return f


_rr = [_rn.restore(_rflow(50001, 0)), _rn.restore(_rflow(50001, 4321)), _rn.restore(_rflow(50001, 4321)),
       _rn.restore(_rflow(50002, 4321)), _rn.restore(_rflow(50004, 4321))]
check(sorted((r["conn"][1], r["pid"], r["aid"]) for r in _rrows) == [(50001, 4321, ME), (50002, 4321, OTHER),
                                                                     (50009, 555, 31)]
      and _k3 not in _rn._resume and _rr[0] is None and _rr[1] is not None and _rr[1]["map"] == "prt_fild08"
      and _rr[2] is None and _rr[3] is not None and _rr[3]["map"] == "" and _rr[3]["aid"] == OTHER and _rr[4] is None,
      "rede: o processo de captura guarda as conexões das sessões abertas e as lembradas que seguem abertas no mesmo "
      "processo do jogo; cada uma é reconhecida uma vez, e o mapa só vale com menos de 5 min")


# a tela de personagens pelo formato: ids fora da tabela, a conta em 4 bytes soltos, a lista em fichas de 175 bytes
def _char_rec(gid, name, job, level, mapname):
    r = bytearray(175)
    _st.pack_into("<I", r, 0, gid)
    _st.pack_into("<h", r, 84, job)
    _st.pack_into("<h", r, 92, level)
    r[108:108 + len(name)] = name.encode("latin-1")
    m = (mapname + ".gat").encode("latin-1")
    r[140:140 + len(m)] = m
    r[174] = 1
    return bytes(r)


_tabc = netcap.PacketTable()
_NEW = [x for x in (0x7F01, 0x7F02, 0x7F03, 0x7F04) if x not in _tabc.lens]
_recs = [_char_rec(9001, "Aria", 4302, 248, "jor_ab02"), _char_rec(9002, "Bob", 4259, 240, "alberta"),
         _char_rec(9003, "Cid", 4064, 134, "prt_mk"), _char_rec(9004, "Dea", 4256, 240, "izlude")]
_page1 = _st.pack("<HH", 0x7F03, 4 + 3 * 175) + b"".join(_recs[:3])
_page2 = _st.pack("<HH", 0x7F03, 4 + 175) + _recs[3]
_enter = _st.pack("<HI16s", 0x7F04, 9002, b"alberta.gat") + bytes([172, 65, 1, 1]) + _st.pack("<H", 10017) + bytes(128)
_char_segs = [_st.pack("<I", ME), _st.pack("<H", 0x7F01) + b"\xee" * 34, _st.pack("<HH", 0x7F02, 4), _page1, _page2,
              _st.pack("<H", 0x08B9) + bytes(10), _enter]
_out_c = tempfile.mkdtemp(prefix="rmnet_char_")
_sc = netsession.Sessions(_out_c, _tabc, backend="teste")
_capc = netcap.Capture(_tabc, _sc)
_tc = _T0
_capc.frame(_tc, netcap.LINK_ETHERNET, _frame(_CLI, _SRV, 50010, 4500, 100, netcap.SYN, b""))
_capc.frame(_tc, netcap.LINK_ETHERNET, _frame(_SRV, _CLI, 4500, 50010, 6999, netcap.SYN | netcap.ACK, b""))
_seq = 7000
_state_at = []
_char_frames = [(_seq + sum(len(x) for x in _char_segs[:k]), s) for k, s in enumerate(_char_segs)]
_char_frames[1], _char_frames[2] = _char_frames[2], _char_frames[1]       # dois segmentos trocados de ordem...
_char_frames.insert(1, _char_frames[0])                                    # ...e um repetido
for _seq, _seg in _char_frames:
    _tc += 0.05
    _capc.frame(_tc, netcap.LINK_ETHERNET, _frame(_SRV, _CLI, 4500, 50010, _seq, netcap.PSH | netcap.ACK, _seg))
    _state_at.append(_capc.flows[(bytes(_CLI), 50010, bytes(_SRV), 4500)].state)
_cflow = _capc.flows[(bytes(_CLI), 50010, bytes(_SRV), 4500)]
_ckey = _sc.client_key(_cflow)
_listed = sorted((i["name"], i["job"], i["base_level"], i["map"]) for i in (_sc.chars.get(_ckey) or {}).values())
# uma conexão do jogo que não é do protocolo (uma resposta HTTP numa porta fora das da web) segue recusada
_capc.frame(_tc, netcap.LINK_ETHERNET, _frame(_CLI, _SRV, 50012, 2052, 100, netcap.SYN, b""))
_capc.frame(_tc, netcap.LINK_ETHERNET, _frame(_SRV, _CLI, 2052, 50012, 2999, netcap.SYN | netcap.ACK, b""))
_hseq = 3000
for _seg in (b"HTTP/1.1 200 OK\r\nServer: x\r\n", b"Content-Length: 4000\r\n\r\n" + b"a" * 600, b"b" * 700, b"c" * 700,
             b"d" * 700, b"e" * 700, b"f" * 700):
    _capc.frame(_tc, netcap.LINK_ETHERNET, _frame(_SRV, _CLI, 2052, 50012, _hseq, netcap.PSH | netcap.ACK, _seg))
    _hseq += len(_seg)
_http = _capc.flows[(bytes(_CLI), 50012, bytes(_SRV), 2052)].state
# ...e o personagem escolhido entra no mapa: a sessão nasce com nome, classe, nível e mapa, mesmo sem grupo
_capc.frame(_tc + 1.0, netcap.LINK_ETHERNET, _frame(_CLI, _SRV, 50011, 10017, 100, netcap.SYN, b""))
_capc.frame(_tc + 1.0, netcap.LINK_ETHERNET, _frame(_SRV, _CLI, 10017, 50011, 8999, netcap.SYN | netcap.ACK, b""))
_mseq = 9000
for _dt, _pks in ((1.1, [_st.pack("<HI", 0x0283, ME), _st.pack("<HI3sBBH", 0x02EB, 1, bytes([25, (1 << 6) | 9, 6 << 4]),
                                                               5, 5, 0)]),
                  (1.9, [n_total(22, 999999999999), _st.pack("<H", 0x0B1B)]),
                  (2.5, [fr.spawn(MOB, "mob", 1002, "Poring")])):
    _seg = b"".join(_pks)
    _capc.frame(_tc + _dt, netcap.LINK_ETHERNET, _frame(_SRV, _CLI, 10017, 50011, _mseq, netcap.PSH | netcap.ACK, _seg))
    _mseq += len(_seg)
    _sc.tick(_tc + _dt)
_capc.close_all()
_sc.close()
_sm = _sc.sessions[0] if _sc.sessions else None
_hm = rrf.read_session(_sm.path) if _sm is not None else None
check(len(_NEW) == 4 and _state_at[:4] == [None] * 4 and _state_at[4] is True and _cflow.lead == 4
      and _cflow.frames[0].skipped == 0
      and _cflow.user.kind == "char" and _listed == [("Aria", 4302, 248, "jor_ab02"), ("Bob", 4259, 240, "alberta"),
                                                     ("Cid", 4064, 134, "prt_mk"), ("Dea", 4256, 240, "izlude")]
      and _sc.entering[_ckey]["gid"] == 9002 and _sc.entering[_ckey]["map"] == "alberta" and _http is False,
      "rede: a tela de personagens é reconhecida pelo formato mesmo com ids que a tabela não conhece (a conta em 4 "
      "bytes soltos, os pacotes fechando cada rajada); a lista e o personagem escolhido saem das fichas, e uma "
      "resposta HTTP do jogo segue recusada -> %s %s" % (_state_at, _listed))
check(_sm is not None and _sm.owner_fresh and _sm.state.name == "Bob" and _sm.state.name_from == "personagens"
      and _hm is not None and (_hm.player, _hm.job, _hm.base_level, _hm.map) == ("Bob", 4259, 240, "alberta"),
      "rede: o personagem sem grupo entra com nome, classe, nível e mapa vindos da tela de personagens -> %s"
      % ((_hm.player, _hm.job, _hm.base_level, _hm.map) if _hm is not None else None,))
shutil.rmtree(_out_c, ignore_errors=True)
xpmod.MAX_AGE_S = _age

# --- o % do nível é cortado, não arredondado, como a barra de XP do jogo -------
import fmt as _fmt  # noqa: E402
check(_fmt.pct_cut(89.96) == 89.9 and _fmt.pct_cut(89.9) == 89.9 and _fmt.pct_cut(99.999) == 99.9
      and _fmt.pct_cut(12.3456, 2) == 12.34 and _fmt.pct_cut(0.04) == 0.0,
      "o %% do nível é cortado, não arredondado (89,96%% aparece 89,9, como na barra do jogo) -> %s" % _fmt.pct_cut(89.96))

import ast  # noqa: E402
# --- 2026-12-05: avisos por gravação, MP3 no volume, cast interrompido, nome e grupo no histórico, a faixa do
# jogador e a taxa de drop -----------------------------------------------------------------------------------
# os avisos (Milagre, cartões de MVP): o último mostrado fica em cada gravação. Antes o widget guardava um número só
# e, depois de uma sessão com 64 avisos, as seguintes não mostravam nada (as sessões de rede do usuário, 04-05/12)
import textwrap as _tw5  # noqa: E402
_src5 = open(os.path.join(HERE, "..", "dpsmeter.py"), encoding="utf-8").read()
_fn5 = next(n for n in ast.walk(ast.parse(_src5)) if isinstance(n, ast.FunctionDef) and n.name == "check_alerts")
_ns5 = dict(MIRACLE_FLASH_S=4.0, ALERT_S=5.0, DEATH_CARD_S=10.0, MECH_SECS={}, BOSS_CARD_S=5.0, SUMMARY_CARD_S=20.0,
            play_chime=lambda *a: None, play_beep=lambda *a: None, ui_multi=__import__("ui_multi"))
exec(_tw5.dedent("\n".join(_src5.splitlines()[_fn5.lineno - 1:_fn5.end_lineno])), _ns5)
_shown5 = []
_app5 = types.SimpleNamespace(
    cfg=dict(death_card=True, alert_boss=True, fight_summary=True, alert_buffs=True, alert_death=True,
             alert_fusion=True, alert_miracle=True, miracle_sound=True, fusion_sound=False, miracle_volume=0,
             fusion_volume=0),
    alert=None, death_card=None, boss_card=None, summary_card=None, summary_due=None, dirty=False, miracle_at=-1e9,
    show_death_card=lambda c, seq, now: None, show_boss_card=lambda c, seq, now: _shown5.append(seq),
    check_summary=lambda c, now: None)


def _file5(alerts, floor=0):
    return types.SimpleNamespace(combat=types.SimpleNamespace(alerts=list(alerts)), alert_floor=floor)


_f5a = _file5([(i, i * 100, "boss", "x") for i in range(1, 9)])
_ns5["check_alerts"](_app5, _f5a, 100.0)
_first5 = list(_shown5)
_f5b = _file5([(1, 100, "boss", "Dor Máxima"), (2, 200, "miracle", "Milagre")])
_ns5["check_alerts"](_app5, _f5b, 200.0)
_second5, _mir5 = _shown5[8:], _app5.miracle_at
_ns5["check_alerts"](_app5, _f5b, 201.0)             # de novo: nada repete
_ns5["check_alerts"](_app5, _f5a, 202.0)             # de volta à primeira: nada dela volta a aparecer
_f5c = _file5([(1, 0, "boss", "antigo"), (2, 0, "boss", "antigo"), (3, 50, "boss", "novo")], floor=2)
_ns5["check_alerts"](_app5, _f5c, 203.0)
check(_first5 == list(range(1, 9)) and _second5 == [1] and _mir5 == 200.0 and _shown5 == list(range(1, 9)) + [1, 3]
      and _f5a.alert_floor == 8 and _f5b.alert_floor == 2 and "alert_seen" not in _src5,
      "avisos: a gravação seguinte mostra os dela desde o nº 1 (cartão do chefe e a festa do Milagre), sem repetir "
      "os já mostrados nem os de antes de abrir o arquivo -> %s, Milagre %s" % (_shown5, _mir5))

# o MP3 escolhido como som: decodificado, levado ao nível dos sons do programa e ao volume pedido (antes tocava pelo
# Windows sempre no mesmo volume, muito alto)
_mp3_5 = base64.b64decode(
    "/+MQxAAIGAMFuUEIAv/yHLvwAfB8Hw+UBAEAwUlAQBBKwfA78EHYPn+co8/yiiIVvC6FX//jEsQGCjCqzAGK0AALkAb7xAJ8GGWwgiO190jI"
    "NFRRKNRqr/////0tLkDXxKEgav///////+MQxAUJyIKAAd14AP//mo1LndXKocYBhUY6lYZJ+YcEFOZEB2pYFQCDRYB6lFPV/94W7P/jEMQE"
    "CDCCUAAH8GzEWeINggAsMBFR7jJ1gIQwA0APQkLvd9+IuQCU5cLc7HWYCMMwtDD/4xDECgmQgkwABn6EF9PUMyKAljAGQBMuQqdr78RccADF"
    "Ef//////+5X/zpJfRR1eAXFM/+MSxAoKoIJIAAZ+aI8MB/VyjPsgKgwCUAXAQAAkWztxIfHABZNn///////U1f/eFu9QtwT/4xDEBwnIglAA"
    "Bn5oJ5hSGAyoCRmiQDoYA2AFoAFjuW/EvIAAxT////////eq//1l8vko/+MQxAYIiIKQAVVgADDEKAGA4DDwIAw7pAO9AUDAwcACEAgAHAEB"
    "8TfVw4HClxQAw6mAYP/jEMQKCbia1AGFwAB+WnEKtDEDhlWN0lBpH//7uWMM9U1M3yoSBr0/0GOJEktkiR00ijn/4xLECgfAflQBxkgA/5OJ"
    "JbMsDAKBEGiYCnQZ4KyUseLPTEFNRTMuMTAwqqqqqqqqqqqqqg==")


def _peak5(w):
    n = (len(w) - 44) // 2
    return max(abs(v) for v in struct.unpack("<%dh" % n, w[44:44 + n * 2]))


with tempfile.TemporaryDirectory() as _t5:
    _p5 = os.path.join(_t5, "mini.mp3")
    with open(_p5, "wb") as fh:
        fh.write(_mp3_5)
    _got5 = sndmod.mp3_pcm16(_mp3_5)
    _pcm5 = sndmod.custom_pcm(_p5)
    _pk5 = {v: _peak5(sndmod.custom_wav(_p5, v)) for v in (0, 20, 40, 80)} if _pcm5 else {}
    check(_got5 is not None and _got5[:2] == (1, 11025) and len(_got5[2]) > 8000 and _pcm5 is not None
          and _pk5[0] == 0 and 0 < _pk5[20] < _pk5[40] < _pk5[80]
          and abs(_pk5[80] / float(_pk5[20]) - 4.0) < 0.05 and abs(_pk5[40] / float(_pk5[20]) - 2.0) < 0.05
          and abs(sndmod.custom_gain(_pcm5[4], _pcm5[5], 100) * _pcm5[4] - sndmod.ref_level()) < 1.0
          and sndmod.custom_gain(_pcm5[4], _pcm5[5], 100) < 1.0,
          "som em MP3: decodificado, no nível dos sons do programa, e o volume escolhido vale (picos %s)" % _pk5)

# a conjuração interrompida na Linha do tempo (o usuário: "mostre se o cast foi interrompido por algum ataque")


def _stop5(aid):
    return struct.pack("<HI", rrf.P_CAST_STOP, aid)


_B5 = 61500
_ev5 = [(0, fr.spawn(_B5, "mob", 20994, "Betelgeuse", boss=True)), (0, fr.spawn(OTHER, "pc", 4063, "Aria")),
        (500, fr.skill_damage(ME, _B5, 100000)),
        # o chefe conjura 3 s e leva um golpe aos 1,2 s: interrompida por esse golpe
        (1000, fr.cast(_B5, ME, 83, 3000)), (2200, fr.skill_damage(ME, _B5, 250000, skill=5473, hits=1)),
        (2210, _stop5(_B5)),
        # o chefe conjura 2 s e a skill sai: a parada no fim só fecha a barra
        (4000, fr.cast(_B5, ME, 85, 2000)), (6000, fr.skill_damage(_B5, ME, 9000, skill=85, hits=1)),
        (6010, _stop5(_B5)),
        # quem grava conjura 4 s, o chefe bate e a parada chega 400 ms depois (o dano entra no fim do golpe)
        (7000, fr.cast(ME, _B5, 5473, 4000)), (8000, fr.auto_attack(_B5, ME, 7777)), (8400, _stop5(ME)),
        # o outro jogador conjura 5 s e para sem ninguém bater nele: cancelada
        (10000, fr.cast(OTHER, _B5, 2217, 5000)), (11500, _stop5(OTHER)),
        # conjuração curtinha (80 ms) com a parada no fim e sem golpe no instante: nada a dizer
        (12900, fr.auto_attack(_B5, ME, 500)), (13000, fr.cast(ME, _B5, 5470, 80)), (13075, _stop5(ME)),
        # conjuração curtinha com o golpe junto da parada: interrompida
        (14000, fr.cast(ME, _B5, 5470, 80)), (14060, fr.auto_attack(_B5, ME, 600)), (14061, _stop5(ME)),
        (15000, _stop5(OTHER)),                    # parada sem conjuração nenhuma
        (16000, fr.skill_damage(ME, _B5, 100000))]
_c5 = combat_of(fr.build(ME, sorted(_ev5, key=lambda e: e[0]))[0])
_cb5 = [(b["t"], b["who"], b["skill"], b["hit"].dmg if b["hit"] is not None else None)
        for b in tl.cast_breaks(_c5, 0, _c5.now)]
_te5 = [(e["t"], e["lane"], e["what"].split(" ")[-1], e.get("target")) for e in tl.build(_c5, _B5)["events"]
        if "conjuração" in e["what"]]
_det5 = {e["t"]: e["detail"] for e in tl.build(_c5, _B5)["events"] if "conjuração" in e["what"]}
check(_cb5 == [(2210, _B5, 83, 250000), (8400, ME, 5473, 7777), (11500, OTHER, 2217, None), (14061, ME, 5470, 600)]
      and _te5 == [(2210, "mobskills", "interrompida", ME), (8400, "pskills", "interrompida", _B5),
                   (11500, "pskills", "cancelada", _B5), (14061, "pskills", "interrompida", _B5)]
      and "250.000" in _det5[2210] and "antes" in _det5[8400] and "sem ataque" in _det5[11500],
      "conjuração interrompida: pelo golpe que chegou junto (ou até 1,5 s antes), cancelada sem golpe, e a parada no "
      "fim de uma conjuração que saiu não conta -> %s" % _cb5)

# o nome e o grupo dos resumos do Histórico (o usuário: "renomear algum histórico e poder adicioná-lo a algum grupo")
with tempfile.TemporaryDirectory() as _t5:
    _hp5 = os.path.join(_t5, "h.json")
    _h5 = prodmod.History(_hp5)
    for _i in range(4):
        _h5.put(dict(id="r%d" % _i, key="k%d" % _i, recorded_at=[2026, 12, 1 + _i, 20, 0, 0], kills=100 + _i))
    _h5.tag(["r0", "r1"], label="Rota A", group="Estratégia 1")
    _h5.tag(["r2"], group="estratégia 2")
    _h5.put(dict(id="novo", key="k0", recorded_at=[2026, 12, 1, 20, 0, 0], kills=999))    # a gravação refeita
    _r0 = _h5.get("r0")
    _disk5 = {r["id"]: (r.get("label"), r.get("group")) for r in prodmod.History(_hp5).records}
    _g5 = [(g, sorted(r["id"] for r in rs)) for g, rs in prodmod.history_groups(_h5.records)]
    _h5.tag(["r1"], label="", group="")
    check(_r0 is not None and _r0["kills"] == 999 and _r0.get("label") == "Rota A" and _r0.get("group") == "Estratégia 1"
          and _disk5 == {"r0": ("Rota A", "Estratégia 1"), "r1": ("Rota A", "Estratégia 1"),
                         "r2": (None, "estratégia 2"), "r3": (None, None)}
          and _g5 == [("Estratégia 1", ["r0", "r1"]), ("estratégia 2", ["r2"]), ("", ["r3"])]
          and "label" not in _h5.get("r1") and "group" not in _h5.get("r1")
          and _h5.groups() == ["Estratégia 1", "estratégia 2"]
          and prodmod.history_groups([_h5.get("r0")]) == [] and _h5.get("nada") is None,
          "histórico: o nome e o grupo ficam no resumo (também quando a gravação é refeita e no arquivo), em branco "
          "tira, e a comparação junta por grupo -> %s" % _g5)

# a faixa do jogador na aba Dano (o usuário: "sprite, nível, nome da guilda, arma e escudo e o nome dos visuais")
_VT5 = next((v for v in range(1, 600) if an.view_item("t", v)), 0)


def _pc5(aid, job, name, weapon, shield, top, sex=1, level=231):
    p = bytearray(fr.spawn(aid, "pc", job, name))
    struct.pack_into("<H", p, 25, 17)
    struct.pack_into("<IIH", p, 27, weapon, shield, 0)
    struct.pack_into("<HHHH", p, 37, top, 0, 5, 3)
    p[62] = sex
    struct.pack_into("<h", p, 68, level)
    return bytes(p)


_x5 = rrf.spawn_extra(struct.unpack_from("<H", _pc5(2301, 4063, "Aria", 1101, 2101, 7))[0],
                      _pc5(2301, 4063, "Aria", 1101, 2101, 7))
_c5 = combat_of(fr.build(ME, [(0, _pc5(2301, 4063, "Aria", 1101, 2101, _VT5)),
                              (0, _pc5(2302, 4252, "Bia", 1151, 1151, 0, sex=0, level=250)),
                              (10, fr.name_all(2301, "Aria", "Grupo Teste", "Ordem do Teste", "Membro")),
                              (500, fr.skill_damage(2301, MOB, 100))])[0])
_k5, _k5b = an.player_card(_c5, 2301), an.player_card(_c5, 2302)
_lk5 = an.player_look(_c5, 2301)
_st5 = bytearray(fr.spawn0857(2303, "pc", 4073, "Caio"))
struct.pack_into("<H", _st5, 21, 9)
struct.pack_into("<H", _st5, 31, 44)
struct.pack_into("<HHHH", _st5, 33, 55, 66, 2, 4)
struct.pack_into("<H", _st5, 43, 3)
struct.pack_into("<Ih", _st5, 45, 777, 1)
_st5[58] = 1
struct.pack_into("<h", _st5, 65, 199)
_il5 = rrf.initial_looks(_Snap({rrf.CT_INITIAL_ENTITIES: [(210, bytes(_st5))]}), b"")
with tempfile.TemporaryDirectory() as _t5:
    _rp5 = os.path.join(_t5, "inicio.rrf")
    with open(_rp5, "wb") as fh:
        fh.write(fr.build(ME, [(500, fr.skill_damage(ME, MOB, 100))], entities=[(2304, "pc", 4063, "Davi")])[0])
    _rf5 = meter.ReplayFile(_rp5)
    _rf5.poll()
    _wired5 = 2304 in _rf5.combat.looks
check(_x5["hair"] == 17 and _x5["hair_color"] == 5 and _x5["cloth_color"] == 3 and _x5["weapon"] == 1101
      and _x5["shield"] == 2101 and _x5["head_top"] == 7 and _x5["level"] == 231 and _x5["sex"] == 1
      and _k5["level"] == 231 and _k5["guild"] == "Ordem do Teste" and _k5["weapon"] == meter.item_name(1101)
      and _k5["shield"] == meter.item_name(2101) and _k5["job"] == meter.job_name(4063)
      and _k5["visuals"] == ([meter.item_name(an.view_item("t", _VT5))] if _VT5 else [])
      and _k5b["weapon"] == meter.item_name(1151) and _k5b["shield"] == "" and _k5b["guild"] == ""
      and _lk5 is not None and _lk5[0]["hair"] == 17 and _lk5[0]["weapon"] == 1101 and _lk5[0]["sex"] == 1
      and _il5 == {2303: dict(level=199, guild=777, emblem=1, sex=1, head_top=55, head_mid=66, head_bottom=44,
                              robe=3, hair=9, hair_color=2, cloth_color=4)} and _wired5,
      "faixa do jogador: nível, clã, arma, escudo (a arma de duas mãos não repete) e visuais pelo nome; o cabelo e "
      "as cores para o desenho; quem já estava na tela no começo também tem visual -> %s" % (_k5,))

# a taxa de drop medida (o usuário: só com mil abates no mapa; o histórico do mesmo mapa; o monstro que mais dropou)
import droprate as drm  # noqa: E402


def _farm5(kills, extra=()):
    """7 Porings para cada 4 Lunáticos; o Poring deixa o Jellopy em 70% das mortes e o Lunático o Trevo em 50%."""
    ev, np_, nl_ = [], 0, 0
    for k in range(kills):
        t, aid, por = 1000 + k * 100, 30000 + k, k % 11 < 7
        ev += [(t, fr.spawn(aid, "mob", 1002 if por else 1063, "Poring" if por else "Lunatico")),
               (t + 20, fr.skill_damage(ME, aid, 500)), (t + 40, fr.vanish(aid, 1))]
        if por:
            np_ += 1
            if np_ % 10 < 7:
                ev.append((t + 50, item_fall(900000 + k, 909, 100, 100)))
        else:
            nl_ += 1
            if nl_ % 2 == 0:
                ev.append((t + 50, item_fall(900000 + k, 705, 100, 100)))
    return combat_of(fr.build(ME, sorted(ev + list(extra), key=lambda e: e[0]))[0])


_big5 = _farm5(1100, [(500, item_fall(800001, 512, 90, 90))])     # uma Maçã no chão sem morte por perto
_small5 = _farm5(620)
_tl5 = drm.tally(_big5)
_m5 = drm.map_key(_big5.map)
_rep5 = drm.report(_big5, 909, tl=_tl5)
_wait5 = drm.report(_small5, 909)
_none5 = drm.report(_big5, 512, tl=_tl5)
_recs5 = drm.records(_big5, "esta", _tl5)
_old5 = [dict(rec="outra", map=_m5, kills=2000, mobs={"1002": 1200, "1063": 800},
              items={"909": {"1002": 720.0}, "705": {"1063": 480.0}}),
         dict(rec="pouca", map=_m5, kills=300, mobs={"1002": 300}, items={"909": {"1002": 300.0}}),
         dict(rec="longe", map="outro_mapa", kills=5000, mobs={"1002": 5000}, items={"909": {"1002": 5000.0}})]
_up5 = drm.report(_big5, 909, _old5 + _recs5, "esta", tl=_tl5)
_down5 = drm.report(_big5, 705, _old5 + _recs5, "esta", tl=_tl5)
_ln5 = drm.lines(_up5, "Poring")
_lv5 = drm.Live()
check(_tl5[_m5]["kills"] == 1100 and _tl5[_m5]["mobs"] == {1002: 700, 1063: 400}
      and _tl5[_m5]["items"][909] == dict(falls=490, loose=0, by={1002: 490.0})
      and _tl5[_m5]["items"][512] == dict(falls=0, loose=1, by={})
      and _rep5["state"] == "ok" and _rep5["mob"] == 1002 and _rep5["mob_kills"] == 700
      and abs(_rep5["mob_rate"] - 0.7) < 1e-9 and abs(_rep5["mob_share"] - 700 / 1100.0) < 1e-9
      and _rep5["kills"] == 1100 and _rep5["falls"] == 490.0 and abs(_rep5["rate"] - 490 / 1100.0) < 1e-9
      and _rep5["past"] is None and _rep5["better"] is None and _rep5["luck"] is False
      and _wait5 == dict(state="wait", map=_m5, kills=620, need=380) and _none5 == dict(state="none")
      and [r["kills"] for r in drm.records(_small5, "x")] == [620] and drm.records(_farm5(40), "y") == []
      and len(_recs5) == 1 and _recs5[0]["kills"] == 1100
      and _recs5[0]["items"]["909"] == {"1002": 490.0} and _recs5[0]["rec"] == "esta",
      "taxa de drop por mapa: quedas do item ÷ todos os abates do mapa; menos de mil abates não mostra número (mas o "
      "histórico guarda a sessão de 620 abates para as somas por grupo); o item sem morte por perto não entra -> %s"
      % drm.pct(_rep5["rate"]))
# o histórico: as outras sessões do mapa com mil abates, com a proporção de monstros desta (aqui 7 Porings para 4
# Lunáticos; lá 12 para 8): Jellopy 0,6 por Poring lá -> 700 × 0,6 ÷ 1100 nesta proporção
_p5 = _up5["past"]
check(_p5["drops"] == 720.0 and _p5["kills"] == 2000 and _p5["sessions"] == 1 and abs(_p5["crude"] - 0.36) < 1e-9
      and abs(_p5["rate"] - 700 * 0.6 / 1100.0) < 1e-9 and _p5["z"] > drm.Z_LUCK and _up5["better"] is True
      and _down5["better"] is False and abs(_down5["rate"] - 200 / 1100.0) < 1e-9
      and abs(_down5["past"]["rate"] - 400 * 0.6 / 1100.0) < 1e-9
      and [tone for _x, tone in _ln5] == ["fg", "good", "muted"] and "▲" in _ln5[1][0] and "Poring" in _ln5[2][0]
      and "490" in _ln5[0][0] and "1100" in _ln5[0][0].replace(".", "").replace(",", "") and "700" in _ln5[2][0]
      and [tone for _x, tone in drm.lines(_down5, "Lunatico")][1] == "bad"
      and [tone for _x, tone in drm.lines(_wait5)] == ["fg", "muted"] and "380" in drm.lines(_wait5)[1][0]
      and drm.lines(None) == [] and drm.pct(0.9049) == "90.49%" and drm.pct(0.0005) == "0.050%"
      and _lv5.get(_big5, wait=True) == _tl5 and _lv5.busy is False,
      "taxa de drop: o histórico são as outras sessões do mapa com mil abates (a de 300 abates, a de outro mapa e a "
      "própria não entram), com a proporção de monstros desta: melhor em verde, pior em vermelho -> %s" % (_ln5,))
# a diferença que cabe na sorte não ganha cor: 49 quedas em 1100 abates contra 85 em 2000 (4,45% e 4,25%)
_st_a5 = dict(kills=1100, mobs={1002: 700, 1063: 400}, items={909: dict(falls=49, loose=0, by={1002: 49.0})})
_st_b5 = dict(kills=2000, mobs={"1002": 1200, "1063": 800}, items={"909": {"1002": 85.0}})
_v5 = drm.versus(_st_a5, _st_b5, 909)
_st_c5 = dict(kills=2000, mobs={"1002": 1200, "1063": 800}, items={"909": {"1002": 30.0}})
_v5c = drm.versus(_st_a5, _st_c5, 909)
_lk5 = dict(_up5, better=None, luck=True)
check(_v5 is not None and abs(_v5["a"] - 49 / 1100.0) < 1e-9 and abs(_v5["b"] - 700 * (85 / 1200.0) / 1100.0) < 1e-9
      and abs(_v5["z"]) < drm.Z_LUCK and drm.verdict(_v5["z"]) is None and _v5["cover"] == 1.0
      and drm.verdict(_v5c["z"]) is True and drm.verdict(-_v5c["z"]) is False and drm.verdict(None) is None
      and drm.versus(_st_a5, dict(kills=10, mobs={"9999": 10}, items={}), 909) is None
      and "≈" in drm.lines(_lk5, "Poring")[1][0] and drm.lines(_lk5, "Poring")[1][1] == "muted"
      and "sorte" in drm.lines(_lk5, "Poring", wide=True)[1][0] and "sorte" not in drm.lines(_lk5, "Poring")[1][0],
      "taxa de drop: a diferença que cabe na sorte fica com ≈ e sem cor; a que não cabe ganha verde ou vermelho -> "
      "z=%.2f e %.2f" % (_v5["z"], _v5c["z"]))
# o monstro que mais dropa é por abate dele, com desconto para poucos abates: o raro com a taxa bem maior passa na
# frente do comum; o raro com duas quedas de sorte, não
_st_r5 = dict(kills=1000, mobs={1: 900, 2: 100}, items={7: dict(by={1: 27.0, 2: 12.0}), 8: dict(by={1: 27.0, 2: 1.0}),
                                                        9: dict(by={1: 40.0, 2: 4.6})})
_bm5 = drm.by_monster(_st_r5, 7)
check(drm.best(_st_r5, 7)["mob"] == 2 and abs(drm.best(_st_r5, 7)["rate"] - 0.12) < 1e-9
      and abs(drm.best(_st_r5, 7)["share"] - 0.1) < 1e-9 and drm.best(_st_r5, 7)["falls"] == 39.0
      and drm.best(_st_r5, 8)["mob"] == 1 and drm.best(_st_r5, 9)["mob"] == 1 and drm.best(_st_r5, 5) is None
      and [r["mob"] for r in _bm5] == [2, 1] and _bm5[1]["kills"] == 900 and abs(_bm5[1]["rate"] - 0.03) < 1e-9
      and drm.wilson_low(0, 100) == 0.0 and 0.0 < drm.wilson_low(2, 20) < drm.wilson_low(30, 600) < 0.05
      and drm.falls_of(_st_r5, 7) == 39.0 and sorted(drm.items_of(_st_r5)) == [7, 8, 9],
      "taxa de drop: o monstro que mais dropa é o de maior taxa por abate dele (12% em 100 abates passa 3% em 900); "
      "com poucas quedas o raro não passa (1 em 100, 4,6 em 100 contra 40 em 900)")
# vários resumos do mesmo mapa somados (os grupos do Histórico) e dois grupos comparados com a mesma proporção
_pl5 = drm.pool([_st_b5, _st_c5, dict(kills=500, mobs={"1002": 500}, items={"705": {"1002": 5.0}})])
_vb5 = drm.versus(_st_b5, _st_c5, 909, mix="both")
check(_pl5["kills"] == 4500 and _pl5["mobs"] == {1002: 2900, 1063: 1600} and _pl5["sessions"] == 3
      and _pl5["items"][909] == {1002: 115.0} and _pl5["items"][705] == {1002: 5.0}
      and drm.falls_of(_pl5, 909) == 115.0 and drm.best(_pl5, 909)["kills"] == 2900
      and abs(_vb5["a"] - 85 / 2000.0) < 1e-9 and abs(_vb5["b"] - 30 / 2000.0) < 1e-9 and _vb5["z"] > drm.Z_LUCK,
      "taxa de drop: resumos do mesmo mapa somados e dois grupos comparados (85 contra 30 em 2000 abates: não é "
      "sorte) -> z=%.2f" % _vb5["z"])
# vários tipos morrendo no mesmo instante: a queda vai para quem deixa o item cair no resto da gravação
_ev5 = []
for _i in range(30):
    _t = 1000 + _i * 300
    if _i < 10 or _i >= 20:                      # um Poring (sozinho nos 10 primeiros, com um Lunático nos 10 últimos)
        _ev5 += [(_t, fr.spawn(40000 + _i, "mob", 1002, "Poring")), (_t + 40, fr.vanish(40000 + _i, 1)),
                 (_t + 50, item_fall(700000 + _i, 512, 100, 100))]
    if _i >= 10:                                 # um Lunático (sozinho de 10 a 19: nunca deixa a Maçã)
        _ev5 += [(_t, fr.spawn(41000 + _i, "mob", 1063, "Lunatico")), (_t + 40, fr.vanish(41000 + _i, 1))]
_mix5 = drm.tally(combat_of(fr.build(ME, sorted(_ev5, key=lambda e: e[0]))[0]))
_by5 = _mix5[drm.map_key("prt_fild08")]["items"][512]
check(_by5["falls"] == 20 and set(_by5["by"]) == {1002} and abs(_by5["by"][1002] - 20.0) < 0.01
      and drm.best(_mix5[drm.map_key("prt_fild08")], 512)["mob"] == 1002,
      "taxa de drop: dois tipos de monstro morrendo juntos, o item fica com o que o deixa cair sozinho -> %s" % _by5)
# --- o Zerar também zera a produção (o usuário, 2026-12-06: "O botão zerar no modo produção não funciona": o Zerar só
# apagava o dano, e os contadores da criação de itens ficavam como estavam)
_cz = combat_of(fr.build(ME, _long_prod(3))[0])
_trz = _cz.prod
_trz.prices[_vazia] = (10, 9)
_bag_z, _lv_z, _ver_z = {k: list(v) for k, v in _trz.bag.items()}, dict(_trz.skill_lv), _trz.version
_sum_z = prodmod.summarize(_cz)
_ps_z = prodmod.product_stats(_cz, _azul)
_cz.reset()
check(_sum_z and _sum_z["total"]["units"] == 36 and _ps_z and _ps_z["crafts"] == 3 and not _trz.crafts
      and not _trz.uses and not _trz.entries and not _trz.buys and prodmod.summarize(_cz) is None
      and prodmod.product_stats(_cz, _azul) is None and prodmod.product_order(_trz) == []
      and prodmod.perf_summary(_trz, None, None, prodmod.FrameWatch()) is None and _trz.version > _ver_z,
      "Zerar: as criações, os usos, as entradas e as compras da produção somem e o resumo fica vazio")
check(_trz.bag == _bag_z and _trz.skill_lv == _lv_z and _trz.prices.get(_vazia) == (10, 9),
      "Zerar: a bolsa, os níveis das skills e os preços vistos ficam (são estado do jogo, não contagem)")


def _feed_z(t, pkt):
    _trz.feed(t, struct.unpack_from("<H", pkt, 0)[0], pkt)


_tz = _cz.now + 5000
for _pk in (fr.pickup(10, _vazia, 10), fr.pickup(11, _garrafa, 5), fr.pickup(12, _xarope, 15)):
    _feed_z(_tz, _pk)
_feed_z(_tz + 100, struct.pack("<HHHI", 0x025A, 10, 6, _azul))
_trz.use(_tz + 100, 2497, 10)
for _pk in (fr.item_del(10, 10), fr.item_del(11, 5), fr.item_del(12, 15)):
    _feed_z(_tz + 200, _pk)
_feed_z(_tz + 210, fr.pickup(20, _azul, 12))
_cz.now = _tz + 1000
_sum_z2 = prodmod.summarize(_cz)
_ps_z2 = prodmod.product_stats(_cz, _azul)
check(len(_trz.crafts) == 1 and _trz.first_t() == _tz + 210 and _sum_z2 and _sum_z2["total"]["units"] == 12
      and _ps_z2 and (_ps_z2["total"], _ps_z2["crafts"], _ps_z2["elapsed"]) == (12, 1, 790),
      "Zerar: a criação seguinte conta do zero, com o tempo desde ela -> %s"
      % ({k: _ps_z2[k] for k in ("total", "crafts", "elapsed")} if _ps_z2 else None))
_src_z = open(os.path.join(HERE, "..", "dpsmeter.py"), encoding="utf-8").read()
_reset_z = _src_z[_src_z.index("    def reset(self):"):_src_z.index("    def toggle_session(self):")]
check(_reset_z.index("self.prod_history_add(cb)") < _reset_z.index("cb.reset()"),
      "Zerar no widget: a produção feita até ali vai para o Histórico antes de sumir")


# --- o resumo da sessão de produção com informações da produção (o usuário, 2026-12-06: "No cartão de produção está
# aparecendo um indicador de mortes que não faz sentido. Seria melhor aparecer outros que fazem sentido para a produção
# como lucro, falhas...")
_cs = combat_of(fr.build(ME, _long_prod(3))[0])
_pn = session.prod_numbers(_cs, {})
_ls = [t for t, _c in session.lines(_cs, {})]
check(_pn and (_pn["units"], _pn["fails"], _pn["tries"], _pn["priced"]) == (36, 0, 3, False)
      and abs(_pn["avg_on"] - 12.0) < 1e-9 and _pn["time"] and abs(sum(_pn["time"]) - 100.0) < 1e-6,
      "resumo da produção: os números (36 unidades em 3 criações, 12 por minuto, sem falha, sem preço) -> %s" % _pn)
check("Itens criados: 36 (12 por minuto)" in _ls and "Falhas de criação: nenhuma" in _ls
      and any(t.startswith("Criando ") for t in _ls) and "Mortes: nenhuma" not in _ls
      and not any(t.startswith("Lucro estimado") for t in _ls),
      "resumo da produção: itens criados, falhas e tempo; sem 'Mortes: nenhuma' (não lutou) e sem lucro (sem preço "
      "de venda) -> %s" % _ls)
_cfg_s = {}
prodmod.settings(_cfg_s)["prices"][str(_azul)] = 100000
_cs.prod.version += 1
_ls2 = [t for t, _c in session.lines(_cs, _cfg_s)]
_gain_s = prodmod.profit(_cfg_s, _cs)[0]
check(any(t.startswith("Lucro estimado: ") for t in _ls2) and _gain_s > 0
      and dict(session.lines(_cs, _cfg_s)).get("Lucro estimado: %s" % num(_gain_s)) == session.GREEN,
      "resumo da produção: com preço de venda na Bancada o lucro estimado entra, verde quando é lucro -> %s"
      % [t for t in _ls2 if t.startswith("Lucro")])
_cs.prod.crafts[1][2] = 6                          # uma criação abaixo do acerto (12): falha
_cs.prod.version += 1
_ls3 = [t for t, _c in session.lines(_cs, {})]
check("Falhas de criação: 1 (33% das tentativas)" in _ls3 and "Itens criados: 30 (10 por minuto)" in _ls3,
      "resumo da produção: a falha com a parte das tentativas -> %s" % _ls3)
check(not session.fought(_cs) and session.prod_numbers(combat_of(fr.build(ME, [(0, _skill_list([(2497, 10)]))])[0]),
                                                       {}) is None,
      "resumo da produção: fought() diz que ele não lutou; sem criação não há números da produção")
# quem lutou e também criou: as mortes continuam no resumo
_ev_s = _long_prod(1) + [(0, fr.spawn(30000, "mob", 1002, "Poring"))] + \
    [(2000 + _i * 500, fr.skill_damage(ME, 30000, 1000)) for _i in range(20)]
_ch = combat_of(fr.build(ME, sorted(_ev_s, key=lambda e: e[0]))[0])
_lh = [t for t, _c in session.lines(_ch, {})]
check(session.fought(_ch) and "Mortes: nenhuma" in _lh and "Itens criados: 12 (12 por minuto)" in _lh,
      "resumo de quem lutou e criou: 'Mortes: nenhuma' continua, ao lado dos itens criados -> %s" % _lh)
check(set(session.PROD_FIELDS) <= set(session.DEFAULT) and set(session.PROD_FIELDS) <= set(session.sample_texts())
      and all(session.sample_texts()[k] for k in session.PROD_FIELDS),
      "as informações da produção nascem ligadas e têm exemplo na aba Cartões")
_src_cfg = open(os.path.join(HERE, "..", "dpsmeter.py"), encoding="utf-8").read()
check("CONFIG_VERSION = 5" in _src_cfg and 'saved.get("v", 1) < 5' in _src_cfg
      and "k in session.PROD_FIELDS" in _src_cfg,
      "configuração v5: quem já tinha escolhido as informações do resumo ganha as da produção uma vez")


# --- o mascote (pet.py): fome, lealdade, alimentações, cronômetros (2026-12-06) -----------
import pet as petmod  # noqa: E402

PET_CLS, PET_FOOD = 1058, 537


def _pet_info(name, level, hunger, loyalty, cls=PET_CLS):
    return struct.pack("<H", 0x01A2) + name.encode("cp1252").ljust(24, b"\0") + struct.pack(
        "<bhhhhh", 1, level, hunger, loyalty, 0, cls)


def _pet_state(kind, value, gid=77001):
    return struct.pack("<HBIi", 0x01A4, kind, gid, value)


def _pet_fed(ok=1, item=PET_FOOD):
    return struct.pack("<HBI", 0x01A3, ok, item)


check(petmod.PACKETS <= rrf.WANTED and petmod.PACKETS == frozenset((0x01A2, 0x01A3, 0x01A4)),
      "mascote: os três pacotes dele entram na leitura")
check([petmod.band(v, petmod.HUNGER_BANDS) for v in (100, 91, 90, 76, 75, 26, 25, 11, 10, 0)]
      == ["full", "full", "sat", "sat", "ok", "ok", "hungry", "hungry", "starving", "starving"],
      "mascote: as faixas da fome (Cheio 91+, Satisfeito 76-90, Nenhuma 26-75, Fome 11-25, Faminto 0-10)")
check([petmod.band(v, petmod.LOYALTY_BANDS) for v in (1000, 910, 909, 750, 749, 250, 249, 100, 99, 0)]
      == ["high", "high", "normal", "normal", "none", "none", "low", "low", "lowest", "lowest"],
      "mascote: as faixas da lealdade (Alta 910+, Normal 750+, Nenhuma 250+, Baixa 100+, Baixíssima)")
check(petmod.next_tier(748) == (750, "normal") and petmod.next_tier(750) == (910, "high")
      and petmod.next_tier(950) is None and petmod.next_tier(None) is None and petmod.next_tier(40) == (100, "low"),
      "mascote: a próxima faixa de lealdade")
check(petmod.hunger_name(80) == "Satisfeito" and petmod.hunger_name(95) == "Cheio" and petmod.hunger_name(5) == "Faminto"
      and petmod.loyalty_name(750) == "Normal" and petmod.loyalty_name(999) == "Alta" and petmod.loyalty_name(10) == "Baixíssima",
      "mascote: os nomes das faixas são os do jogo")
check(all(set(v) == set(petmod.BAND_NAMES["pt"]) for v in petmod.BAND_NAMES.values()) and set(petmod.BAND_NAMES) == {"pt", "en", "es"},
      "mascote: as faixas têm nome nos três idiomas")
check(petmod.parse_info(b"\xa2\x01" + b"x" * 10) is None
      and petmod.parse_info(_pet_info("Bolinha", 87, 59, 748)) == ("Bolinha", True, 87, 59, 748, 0, PET_CLS),
      "mascote: a ficha (0x01a2) lida; pacote curto não quebra")

# uma gravação inteira pelo Combat: carga, pontos de fome, ficha relida, alimentações, morte do dono
_pe = [(200, _pet_info("Bolinha", 87, 59, 748)), (210, _pet_state(0, 0)), (210, _pet_state(6, 0))]
_pt, _ph = 210, 59
for _i in range(9):                                  # 59 -> 50; o 1º ponto cai 57 s depois da carga
    _pt += 57000 if _i == 0 else 60000
    _ph -= 1
    _pe.append((_pt, _pet_state(2, _ph)))
_pe.append((_pt + 15000, _pet_info("Bolinha", 87, 50, 748)))          # o clique em "informações": só a ficha
_pe += [(_pt + 21000, _pet_state(2, 100)), (_pt + 21005, _pet_state(1, 749)), (_pt + 21010, _pet_fed())]
_ph = 100
for _i in range(8):                                  # 100 -> 92
    _pt += 60000
    _ph -= 1
    _pe.append((_pt, _pet_state(2, _ph)))
_pe += [(_pt + 30000, fr.vanish(ME, 1)), (_pt + 30400, _pet_state(1, 748)), (_pt + 36000, fr.resurrect(ME))]
_pe.append((_pt + 40000, _pet_info("Bolinha", 87, 27, 748)))          # um trecho que o teste pula: a ficha diz 27
_ph = 27
for _i in range(2):                                  # 27 -> 25: a automática vem colada no ponto
    _pt += 60000
    _ph -= 1
    _pe.append((_pt, _pet_state(2, _ph)))
_pe += [(_pt + 300, _pet_state(2, 100)), (_pt + 305, _pet_state(1, 749)), (_pt + 310, _pet_fed())]
_ph = 100
for _i in range(20):                                 # 100 -> 80: alimentado Satisfeito (sem aviso de lealdade)
    _pt += 60000
    _ph -= 1
    _pe.append((_pt, _pet_state(2, _ph)))
_pe += [(_pt + 9000, _pet_state(2, 100)), (_pt + 9010, _pet_fed())]
_ph = 100
for _i in range(26):                                 # 100 -> 74: passa pelos 75 ("já dá para alimentar")
    _pt += 60000
    _ph -= 1
    _pe.append((_pt, _pet_state(2, _ph)))
_pe += [(_pt + 5000, _pet_state(2, 100)), (_pt + 5005, _pet_state(1, 750)), (_pt + 5010, _pet_fed())]   # 750: Normal
_pe.append((_pt + 20000, _pet_fed(0)))               # sem comida
_pc = combat_of(fr.build(ME, sorted(_pe, key=lambda e: e[0]))[0])
_ptr = _pc.pet
check(_ptr.known() and (_ptr.name, _ptr.cls, _ptr.level, _ptr.hunger, _ptr.loyalty) == ("Bolinha", PET_CLS, 87, 100, 750),
      "mascote: o estado no fim da gravação -> %s" % ((_ptr.name, _ptr.cls, _ptr.level, _ptr.hunger, _ptr.loyalty),))
check(_ptr.loaded_at == 210 and _ptr.gid == 77001 and _ptr.clock_base() == _pt,
      "mascote: a carga marca o relógio da fome; a ficha relida (informações) não recomeça; depois vale o último ponto")
check([(f["ok"], f["before"], f["after"], f["loyal0"], f["loyal1"], f["auto"]) for f in _ptr.feeds]
      == [(True, 50, 100, 748, 749, False), (True, 25, 100, 748, 749, True), (True, 80, 100, None, None, False),
          (True, 74, 100, 749, 750, False), (False, None, None, None, None, False)],
      "mascote: cada alimentação com a fome de antes, o que rendeu e se foi a automática -> %s"
      % [(f["before"], f["loyal0"], f["loyal1"], f["auto"]) for f in _ptr.feeds])
check([(ch["old"], ch["new"], _ptr.why(ch)) for ch in _ptr.changes]
      == [(748, 749, "fed"), (749, 748, "death"), (748, 749, "fed"), (749, 750, "fed")],
      "mascote: o motivo de cada mudança de lealdade (alimentação, morte do dono)")
check(len(_ptr.owner_deaths) == 1 and _ptr.tick_ms() == 60000 and len(_ptr.ticks) == 65,
      "mascote: a morte do dono anotada; o intervalo medido da fome é 60 s -> %s, %s pontos" % (_ptr.tick_ms(), len(_ptr.ticks)))
_pev = [e[1] for e in _ptr.events]
check(_pev.count("fed") == 4 and _pev.count("nofood") == 1 and _pev.count("lost") == 1 and _pev.count("tier") == 1
      and _pev.count("ready") == 1 and "hungry" not in _pev,
      "mascote: os acontecimentos (alimentado, sem comida, perdeu, faixa nova, já dá para alimentar) -> %s"
      % {k: _pev.count(k) for k in sorted(set(_pev))})

# os cronômetros
_prl = petmod.rules({}, PET_CLS)
check(_prl == dict(tick_ms=60000, gain=1, fill=100, measured=set()), "mascote: as regras padrão (60 s, +1, enche até 100)")
_pk = petmod.Tracker()
_pk.feed(1000, 0x01A2, _pet_info("Bolinha", 87, 79, 748))
_pk.feed(1010, 0x01A4, _pet_state(0, 0))
_pfc = petmod.forecast(_pk, 21010, _prl)
check(_pfc == dict(tick=40000, feed=40000 + 3 * 60000, auto=40000 + 53 * 60000, empty=40000 + 78 * 60000, late=0),
      "mascote: sem ponto de fome ainda, o relógio conta da carga -> %s" % _pfc)
_pk.feed(58010, 0x01A4, _pet_state(2, 78))
_pfc = petmod.forecast(_pk, 78010, _prl)
check(_pfc == dict(tick=40000, feed=40000 + 2 * 60000, auto=40000 + 52 * 60000, empty=40000 + 77 * 60000, late=0),
      "mascote: o próximo ponto, quando alimentar rende, a automática e a fome zerada -> %s" % _pfc)
_peta = petmod.loyalty_eta(_pk, _pfc, _prl, 750)
check(_peta == (160000 + 25 * 60000, 40000 + 52 * 60000 + 75 * 60000),
      "mascote: o tempo até a faixa (2 alimentações): na hora certa 25 min por ponto, só a automática 75 -> %s" % (_peta,))
check(petmod.loyalty_eta(_pk, _pfc, dict(_prl, gain=2), 750)[0] == 160000 and petmod.loyalty_eta(_pk, _pfc, _prl, 700) is None,
      "mascote: com +2 por alimentação basta uma; faixa já alcançada não tem tempo")
_pfl = petmod.forecast(_pk, 58010 + 75000, _prl)
check(_pfl["tick"] == 0 and _pfl["late"] == 15000, "mascote: o ponto atrasado aparece como atrasado -> %s" % _pfl)
_pk.feed(118010, 0x01A4, _pet_state(2, 77))
_pk.feed(178010, 0x01A4, _pet_state(2, 76))
_pk.feed(238010, 0x01A4, _pet_state(2, 75))
check(petmod.forecast(_pk, 240000, _prl)["feed"] == 0 and _pk.events[-1][1] == "ready",
      "mascote: na fome 75 já dá para alimentar (e sai o aviso)")
check(petmod.forecast(_pk, 240000, dict(_prl, tick_ms=120000))["tick"] == 238010 + 120000 - 240000,
      "mascote: o intervalo medido da espécie vale no lugar dos 60 s")
_pk.feed(250000, 0x01A2, _pet_info("Bolinha", 87, 75, 748))            # informações: não recomeça
check(_pk.clock_base() == 238010 and _pk.loaded_at == 1010, "mascote: a ficha sozinha não recomeça o relógio")
_pk.feed(260000, 0x01A4, _pet_state(0, 0, gid=77002))                 # mapa novo: recomeça
check(_pk.clock_base() == 260000 and _pk.tick_at is None and _pk.gid == 77002, "mascote: a carga (mapa novo) recomeça o relógio")
check(_pk.out(260000 + petmod.QUIET_MS) is True and _pk.out(260001 + petmod.QUIET_MS) is False
      and petmod.Tracker().out(5) is None, "mascote: sem sinal por mais de 3 min e pouco = fora de vista (no ovo?)")
# fome que desce dos 25 sem a automática
_ph2 = petmod.Tracker()
_ph2.feed(0, 0x01A2, _pet_info("Bolinha", 87, 26, 500))
for _i, _v in enumerate((25, 24)):
    _ph2.feed(60000 * (_i + 1), 0x01A4, _pet_state(2, _v))
check([e[1] for e in _ph2.events] == ["hungry"], "mascote: abaixo de 25 sem a automática sai o aviso de fome")
_ph2.feed(200000, 0x01A4, _pet_state(2, 150))
_ph2.feed(200000, 0x01A4, _pet_state(1, 5000))
_ph2.feed(200000, 0x01A2, _pet_info("Bolinha", 87, 300, 500))
check((_ph2.hunger, _ph2.loyalty) == (24, 500), "mascote: números fora da faixa são ignorados")
_ph2.feed(300000, 0x01A2, _pet_info("Bolinha", 87, 24, 480))
check(_ph2.loyalty == 480 and _ph2.why(_ph2.changes[-1]) == "unseen", "mascote: lealdade que mudou num trecho não visto")
_ph2.feed(400000, 0x01A2, _pet_info("Outro", 12, 90, 300, cls=1002))
check((_ph2.name, _ph2.cls, _ph2.hunger, _ph2.loyalty) == ("Outro", 1002, 90, 300) and not _ph2.changes and not _ph2.feeds
      and not _ph2.ticks, "mascote: outro mascote fora do ovo começa do zero")

# o conselho
def _pet_adv(h, loy=500):
    _t = petmod.Tracker()
    _t.feed(0, 0x01A2, _pet_info("Bolinha", 87, h, loy))
    return petmod.advice(_t, _prl)


check([_pet_adv(h) for h in (95, 80, 75, 20, 5)]
      == [("full", "Cheio: não alimente"), ("wait", "Satisfeito: espere"), ("feed", "Pode alimentar: +1"),
          ("hungry", "Com fome: alimente"), ("starving", "Faminto: alimente já")]
      and _pet_adv(60, 1000) == ("feed", "Pode alimentar") and petmod.advice(petmod.Tracker(), _prl) == (None, ""),
      "mascote: o conselho de agora (Cheio não alimenta, Satisfeito espera, até 75 rende)")

# o que o programa mede da espécie e o que fica guardado
_pcfg = {}
check(petmod.learn(_pcfg, _ptr) and petmod.settings(_pcfg)["species"][str(PET_CLS)]
      == dict(tick_ms=60000, fill=100, gain=1, sat=0, death=-1, auto=True) and not petmod.learn(_pcfg, _ptr),
      "mascote: o que a gravação mediu da espécie fica guardado -> %s" % petmod.settings(_pcfg)["species"])
check(petmod.rules(_pcfg, PET_CLS)["measured"] == {"tick", "gain"} and petmod.rules(_pcfg, 1002)["measured"] == set(),
      "mascote: as regras dizem o que já foi medido da espécie")
petmod.settings(_pcfg)["species"]["1002"] = dict(tick_ms=120000, gain=2, fill=100)
check(petmod.rules(_pcfg, 1002) == dict(tick_ms=120000, gain=2, fill=100, measured={"tick", "gain"}),
      "mascote: espécie com outro intervalo e outro ganho usa o que foi medido nela")
check([k for k, _n, _d in petmod.EVENTS if petmod.voice({}, k)] == ["lowfood"] and len(petmod.EVENTS) == 7
      and petmod.voice({}, "lowfood") == ("bipe2", "medio") and petmod.LOW_FOOD == 20,
      "mascote: só a pouca comida (menos de 20) nasce com som, o bipe duplo; os outros nascem desligados")
petmod.settings(_pcfg)["sounds"].update(ready=["sino", "medio"], fed=None)
check(petmod.voice(_pcfg, "ready") == ("sino", "medio") and petmod.voice(_pcfg, "fed") is None,
      "mascote: o som escolhido para um acontecimento")
check(petmod.remember(_pcfg, "Aria", _ptr, 1000000) and not petmod.remember(_pcfg, "Aria", _ptr, 1000100)
      and petmod.remember(_pcfg, "Aria", _ptr, 1000700),
      "mascote: o estado é guardado quando muda (o 'visto em' anda de 10 em 10 min)")
_prow = petmod.settings(_pcfg)["pets"][petmod.pet_key("Aria", _ptr)]
check((_prow["loyalty"], _prow["hunger"], _prow["seen"], _prow["hist"]) == (750, 100, 1000700, [[1000000, 750]]),
      "mascote: o registro guardado -> %s" % _prow)
_ptr.loyalty = 752
petmod.remember(_pcfg, "Aria", _ptr, 1003000)
_ptr.loyalty = 751
petmod.remember(_pcfg, "Aria", _ptr, 1004000)
_prow = petmod.settings(_pcfg)["pets"][petmod.pet_key("Aria", _ptr)]
check(petmod.gained(_prow, 0) == (2, 1) and petmod.gained(_prow, 1003500) == (0, 1) and petmod.gained(_prow, 2000000) == (0, 0),
      "mascote: o saldo da lealdade desde uma hora -> %s" % (petmod.gained(_prow, 0),))
_ptr.loyalty = 750
_po = petmod.Tracker()
_po.feed(0, 0x01A2, _pet_info("Pingo", 3, 40, 120, cls=1002))
petmod.remember(_pcfg, "Bruna", _po, 1009000)
check([r["name"] for r in petmod.saved_pets(_pcfg)] == ["Pingo", "Bolinha"]
      and [r["name"] for r in petmod.saved_pets(_pcfg, petmod.pet_key("Bruna", _po))] == ["Bolinha"],
      "mascote: os guardados, o visto por último primeiro")
for _i in range(petmod.PETS_MAX + 5):
    _po.name = "P%d" % _i
    petmod.remember(_pcfg, "Bruna", _po, 2000000 + _i)
check(len(petmod.settings(_pcfg)["pets"]) == petmod.PETS_MAX and "Aria|%d|Bolinha" % PET_CLS not in petmod.settings(_pcfg)["pets"],
      "mascote: no máximo %d guardados (os mais antigos saem)" % petmod.PETS_MAX)

# o retrato do mascote no cabeçalho das gravações do jogo
class _PetHead:
    def __init__(self, chunks):
        self.chunks = chunks

    def container_chunks(self, buf, kind):
        return self.chunks if kind == petmod.CT_PET else []


_pi = lambda v: struct.pack("<i", v)  # noqa: E731
_pst = petmod.at_start(_PetHead([(5301, _pi(77001)), (5303, b"Bolinha\0"), (5305, _pi(PET_CLS)), (5306, _pi(87)),
                                 (5307, _pi(59)), (5308, _pi(748))]), b"")
check(_pst == dict(name="Bolinha", cls=PET_CLS, level=87, hunger=59, loyalty=748)
      and petmod.at_start(_PetHead([(5301, _pi(0)), (5305, _pi(0))]), b"") is None
      and petmod.at_start(_PetHead([]), b"") is None, "mascote: o retrato do começo da gravação (sem mascote: nada)")
_pt0 = petmod.Tracker()
_pt0.start(_pst)
check(_pt0.known() and _pt0.loaded_at == 0 and petmod.forecast(_pt0, 10000, _prl)["tick"] == 50000,
      "mascote: com o retrato do começo os cronômetros já andam")
check(not combat_of(fr.build(ME, [(0, fr.spawn(30000, "mob", 1002, "Poring"))])[0]).pet.known(),
      "mascote: gravação sem mascote não inventa um")

# mascote sem apelido: no lugar do nome o servidor manda um código entre dois bytes 0x1C (o cliente mostra a espécie)
_ptok = "\x1chZEB\x1c"


def _pet_tok(level, hunger, loyalty, cls=PET_CLS):
    return struct.pack("<H", 0x01A2) + _ptok.encode("cp1252").ljust(24, b"\0") + struct.pack(
        "<bhhhhh", 0, level, hunger, loyalty, 0, cls)


check(petmod.nick(_ptok, False) == "" and petmod.nick(_ptok, True) == "" and petmod.nick("Bolinha", False) == ""
      and petmod.nick("Bolinha") == "Bolinha" and petmod.nick("", True) == "",
      "mascote: sem apelido (o código entre bytes 0x1C, ou a ficha dizendo que não foi renomeado) o nome fica vazio")
check(_pt0.nick() == "Bolinha", "mascote: o apelido do retrato do começo da gravação vale")
_pn = petmod.Tracker()
_pn.feed(0, 0x01A2, _pet_tok(99, 60, 900))
check(_pn.nick() == "" and _pn.name == _ptok and not _pn.renamed and _pn.cls == PET_CLS and _ptr.nick() == "Bolinha",
      "mascote: a ficha de um mascote sem apelido (o nome na tela é o da espécie); com apelido, o apelido")
_pcfg2 = {}
check(petmod.remember(_pcfg2, "Aria", _pn, 1000000) and petmod.saved_pets(_pcfg2)[0]["renamed"] is False
      and petmod.nick(petmod.saved_pets(_pcfg2)[0]["name"], petmod.saved_pets(_pcfg2)[0]["renamed"]) == ""
      and petmod.settings(_pcfg)["pets"] and all(r["renamed"] for r in petmod.saved_pets(_pcfg)),
      "mascote: o guardado diz se ele tem apelido")
check(petmod.saved_of(_pcfg2, "Aria")["cls"] == PET_CLS and petmod.saved_of(_pcfg2, "Bruna") is None
      and petmod.saved_of(_pcfg2, "") is None, "mascote: o mascote guardado de um personagem")

# sessão em rede pega com o jogo já aberto: os avisos de fome chegam, a ficha só na carga seguinte
_pm = petmod.Tracker()
_pm.feed(1000, 0x01A4, _pet_state(2, 61))
check(_pm.known() and _pm.cls is None and _pm.loyalty is None and petmod.forecast(_pm, 2000, _prl)["tick"] == 59000
      and not petmod.remember(_pcfg2, "Aria", _pm, 1000500) and not petmod.learn(_pcfg2, _pm),
      "mascote: sem a ficha a fome e os cronômetros já valem (e nada é guardado sem a espécie)")
check(not _pm.adopt(None) and not _pm.adopt({"cls": "x"}) and _pm.adopt(petmod.saved_of(_pcfg2, "Aria"))
      and (_pm.adopted, _pm.cls, _pm.level, _pm.loyalty, _pm.loyalty_saved, _pm.hunger, _pm.nick())
      == (True, PET_CLS, 99, 900, True, 61, "") and not _pm.adopt(petmod.saved_of(_pcfg2, "Aria")),
      "mascote: sem a ficha vale a espécie e a lealdade do que ficou guardado do personagem (a fome é a dos avisos)")
check(not petmod.remember(_pcfg2, "Aria", _pm, 1002000) and petmod.saved_of(_pcfg2, "Aria")["hunger"] == 60,
      "mascote: o que veio do guardado não é guardado de novo por cima")
_pm.feed(5000, 0x01A4, _pet_state(2, 100))
_pm.feed(5000, 0x01A4, _pet_state(1, 903))
_pm.feed(5010, 0x01A3, _pet_fed())
petmod.learn(_pcfg2, _pm)
check(_pm.loyalty == 903 and not _pm.loyalty_saved and not _pm.changes and not [e for e in _pm.events if e[1] == "tier"]
      and (_pm.feeds[-1]["before"], _pm.feeds[-1]["loyal0"], _pm.feeds[-1]["loyal1"]) == (61, None, 903)
      and "gain" not in petmod.settings(_pcfg2)["species"].get(str(PET_CLS), {}),
      "mascote: a lealdade guardada não serve de 'antes': o primeiro aviso só acerta o número (nenhum ganho inventado)")
_pm.feed(9000, 0x01A2, _pet_tok(99, 100, 903))
check(not _pm.adopted and not _pm.changes and len(_pm.feeds) == 1 and petmod.remember(_pcfg2, "Aria", _pm, 1003000)
      and petmod.saved_of(_pcfg2, "Aria")["loyalty"] == 903,
      "mascote: a ficha chegou: o mascote é o mesmo, o que a sessão viu fica e ele volta a ser guardado")
_pm2 = petmod.Tracker()
_pm2.feed(1000, 0x01A4, _pet_state(2, 50))
_pm2.adopt(dict(cls=PET_CLS, name=_ptok, renamed=False, level=99, loyalty=880))
_pm2.feed(2000, 0x01A2, _pet_tok(99, 50, 905))
check(_pm2.loyalty == 905 and not _pm2.changes and not _pm2.adopted and not _pm2.loyalty_saved,
      "mascote: a ficha com outra lealdade que a guardada não vira uma mudança")
check(petmod.food_item(_pm) == PET_FOOD and petmod.food_item(_pm2) == petmod.CLIENT.pet(PET_CLS).get("food")
      and petmod.food_item(petmod.Tracker()) is None,
      "mascote: a comida dele é a da última alimentação (sem nenhuma, a da tabela do jogo)")
_c_bag = combat_of(fr.build(ME, [(0, _pet_info("Bolinha", 87, 60, 500))], player="Aria")[0])
_c_bag.prod.set_bag({7: [PET_FOOD, 19], 9: [501, 300]})
import ui_pet as uipet  # noqa: E402
check(uipet.food_left(_c_bag, _pm) == (PET_FOOD, 19) and uipet.food_left(_c_bag, petmod.Tracker()) is None
      and uipet.food_left(combat_of(fr.build(ME, [(0, _pet_info("Bolinha", 87, 60, 500))])[0]), _pm) is None,
      "mascote: a comida na bolsa (sem a bolsa, de uma sessão pega no meio, não se sabe)")

# --- os mascotes de todos os jogos abertos (2026-12-07): das gravações que o widget não segue, um leitor leve tira só
# o mascote e a bolsa
check(petmod.LIGHT_PACKETS <= rrf.WANTED and petmod.PACKETS < petmod.LIGHT_PACKETS,
      "mascotes de todos os jogos: o leitor leve só pede pacotes que o leitor completo também lê")
_bag_big, _bag_small = prodmod.Tracker(ME), petmod.Bag()
for _n, _p in enumerate([fr.pickup(5, PET_FOOD, 25), fr.pickup(6, 501, 3), fr.item_del(5, 4), fr.pickup(5, PET_FOOD, 2),
                         fr.item_del(6, 3), fr.pickup(6, 502, 1), fr.item_del(9, 1)]):
    _bag_big.feed(1000 + _n, struct.unpack_from("<H", _p)[0], _p)
    _bag_small.feed(struct.unpack_from("<H", _p)[0], _p)
check(_bag_big.bag == _bag_small.bag and _bag_small.bag_count(PET_FOOD) == 23 and _bag_small.bag_count(502) == 1,
      "mascotes de todos os jogos: a bolsa leve faz as contas da bolsa do leitor completo -> %s" % _bag_small.bag)

# --- a lista da bolsa de novo (2026-12-13; o usuário: "O alerta de comida do pet está aparecendo em 100 unidades?").
# O servidor manda a bolsa de novo a cada mapa carregado, com outros índices: a ração que estava no 31 passa para o
# 20 e um item novo cai no 31. Sem ler a lista, a conta da ração ia a zero com 260 na bolsa
_bl_big, _bl_small = prodmod.Tracker(ME), petmod.Bag()
for _b in (_bl_big, _bl_small):
    _b.set_bag({31: (PET_FOOD, 260), 3: (501, 10)})
_bl_seq = (fr.inv_list([(0, 501, 10), (20, PET_FOOD, 260)], [(1, 2301, True), (2, 1201, False)])
           + [fr.pickup(31, 23899, 5), fr.item_del(20, 1)]
           + fr.inv_list([(0, 999, 7)], kind=2)             # a lista do armazém não é a bolsa
           + [fr.item_throw(0, 4)])
for _n, _p in enumerate(_bl_seq):
    _bl_big.feed(1000 + _n, struct.unpack_from("<H", _p)[0], _p)
    _bl_small.feed(struct.unpack_from("<H", _p)[0], _p)
check(_bl_big.bag_count(PET_FOOD) == 259 and _bl_big.bag_count(23899) == 5 and _bl_big.bag_count(501) == 6
      and _bl_big.bag_count(999) == 0 and _bl_big.bag_count(1201) == 1 and _bl_big.bag_count(2301) == 0
      and _bl_big.bag == _bl_small.bag and _bl_big.bag_known and _bl_small.bag_known,
      "bolsa: a lista que o servidor manda de novo vale (índices novos), a do armazém não, o item largado sai e o "
      "equipamento vestido fica de fora -> %s" % _bl_big.bag)
check(rrf.INV_PACKETS <= rrf.WANTED and rrf.INV_PACKETS <= rrf.PROD_PACKETS and rrf.INV_PACKETS <= petmod.LIGHT_PACKETS
      and rrf.P_ITEM_THROW in rrf.PROD_PACKETS and rrf.P_ITEM_THROW in petmod.LIGHT_PACKETS,
      "bolsa: os pacotes da lista chegam ao leitor completo e ao leve")
# a sessão pega no meio do jogo: a bolsa só tem o que entrou desde então (não vale para a comida) até a lista chegar
_c_mid = combat_of(fr.build(ME, [(0, _pet_info("Bolinha", 87, 60, 500)), (100, fr.pickup(4, 501, 3))], player="Aria")[0])
_c_mid2 = combat_of(fr.build(ME, [(0, _pet_info("Bolinha", 87, 60, 500)), (100, fr.pickup(4, 501, 3))]
                             + [(200, _p) for _p in fr.inv_list([(0, 501, 3), (1, PET_FOOD, 120)])]
                             + [(300, fr.item_del(1, 1))], player="Aria")[0])
check(_c_mid.prod.bag and not _c_mid.prod.bag_known and uipet.food_left(_c_mid, _pm) is None
      and _c_mid2.prod.bag_known and uipet.food_left(_c_mid2, _pm) == (PET_FOOD, 119),
      "mascote: na sessão pega no meio do jogo não há conta de comida (nem aviso) até o servidor mandar a bolsa")

# --- as cópias que o programa abre de si mesmo nascem independentes (2026-12-13: o erro ao fechar, "No module named
# 'unicodedata'": a cópia rodava da pasta temporária do programa principal, apagada quando ele fecha)
import selfrun as selfmod  # noqa: E402
_was_frozen = getattr(sys, "frozen", None)
_env_src = selfmod.env()
sys.frozen = True
try:
    _env_exe = selfmod.env()
    with selfmod.inherited():
        _in_env = os.environ.get(selfmod.KEY)
    _after_env = os.environ.get(selfmod.KEY)
finally:
    if _was_frozen is None:
        del sys.frozen
    else:
        sys.frozen = _was_frozen
check(selfmod.KEY not in _env_src and _env_exe.get(selfmod.KEY) == "1" and _in_env == "1" and _after_env is None
      and selfmod.KEY not in os.environ and selfmod.check("x")[0],
      "cópia do programa: no pacote ela nasce com o ambiente zerado (pasta temporária própria); no código-fonte, nada muda")
import inspect as _insp  # noqa: E402
import dropfill as _dfmod, learnfolder as _lfmod, netrun as _nrmod, nettest as _ntmod  # noqa: E402,E401
check(all("env=selfrun.env()" in _insp.getsource(_f) for _f in (_dfmod.start, _lfmod.start, _nrmod.start, _ntmod.spawn))
      and "subprocess.Popen(args, close_fds=True, env=selfrun.env())" in _src5
      and "selfrun.inherited()" in _insp.getsource(_nrmod.start),
      "cópia do programa: toda abertura de outra cópia (captura, relatório, leituras, idioma) pede o ambiente zerado")


from i18n import _ as _tr10  # noqa: E402


def _live_rec(folder, number, events, end_ms, player):
    """Uma gravação inventada que termina agora: (caminho, chaves, hora do começo)."""
    import datetime as _dtm
    start = _dtm.datetime.now() - _dtm.timedelta(milliseconds=end_ms)
    date = (start.year, start.month, start.day, start.hour, start.minute, start.second)
    path = os.path.join(folder, "RagnarokReplay_%d.rrf" % number)
    with open(path, "wb") as fh:
        fh.write(fr.build(ME, sorted(events, key=lambda e: e[0]), player=player, date=date)[0])
    return path, rrf.Keys(*date), _dtm.datetime(*date).timestamp()


def _more(path, keys, events):
    with open(path, "ab") as fh:
        for t, p in events:
            fh.write(fr.record(t, p, keys))


with tempfile.TemporaryDirectory() as _tp:
    _filler = [(1000 + i * 40, fr.skill_damage(ME, 30000, 100 + i)) for i in range(400)]
    _pa, _ka, _ba = _live_rec(_tp, 1, [(100, fr.pickup(5, PET_FOOD, 25)), (200, _pet_info("Bolinha", 87, 59, 748)),
                                      (210, _pet_state(0, 0)), (57200, _pet_state(2, 58))] + _filler, 100000, "Aria")
    # (a bolsa de Bruna vem na lista que o servidor manda: só com o que entrou depois, a comida não é conhecida)
    _pb2, _kb, _bb = _live_rec(_tp, 2, [(100, _p) for _p in fr.inv_list([(7, PET_FOOD, 13)])]
                               + [(200, _pet_tok(99, 81, 913)), (57200, _pet_state(2, 80))], 70000, "Bruna")
    _pc, _kc, _bc = _live_rec(_tp, 3, [(1000, fr.skill_damage(ME, 30000, 500))], 40000, "Caio")
    _pd, _kd, _bd = _live_rec(_tp, 4, [(5000, _pet_state(2, 45)), (65000, _pet_state(2, 44))], 80000, "")
    _ps = petmod.Peers(threaded=False)
    _wall = time.time()
    check(_ps.sync([(_pa, "", False), (_pb2, "", False), (_pc, "", False), (_pd, "", True)]) and len(_ps.peers) == 4
          and not _ps.sync([(_pa, "", False), (_pb2, "", False), (_pc, "", False), (_pd, "", True)]),
          "mascotes de todos os jogos: um leitor por jogo aberto (a mesma lista não muda nada)")
    _ps.drain()
    _qa, _qb, _qc, _qd = (_ps.peers[os.path.normcase(p)] for p in (_pa, _pb2, _pc, _pd))
    check(_qa.ready and _qa.session.player == "Aria" and _qa.pet.cls == PET_CLS and _qa.pet.hunger == 58
          and _qa.pet.loyalty == 748 and _qa.prod.bag_count(PET_FOOD) == 25 and _qa.live(_wall) and _qa.now >= 16960,
          "mascotes de todos os jogos: a ficha, a fome, a lealdade e a bolsa de outro jogo -> %s %s %s"
          % (_qa.pet.hunger, _qa.pet.loyalty, _qa.now))
    check(_qb.pet.nick() == "" and _qb.pet.hunger == 80 and _qb.prod.bag_count(PET_FOOD) == 13
          and not _qc.pet.known() and _qc.live(_wall) and _qd.pet.known() and _qd.pet.cls is None and _qd.pet.hunger == 44,
          "mascotes de todos os jogos: sem apelido, sem mascote, e só com a fome (jogo pego no meio)")
    check(_qd.session.player == "" and _ps.sync([(_pa, "", False), (_pb2, "", False), (_pc, "", False), (_pd, "Dora", True)])
          and _qd.session.player == "Dora", "mascotes de todos os jogos: o nome que só se soube depois entra no jogo dele")
    _t = int((time.time() - _bb) * 1000)
    _more(_pb2, _kb, [(_t - 30, fr.item_del(7, 1)), (_t - 10, _pet_state(2, 100)), (_t - 5, _pet_state(1, 914)),
                      (_t, _pet_fed())])
    check(_ps.pump() and _qb.pet.hunger == 100 and _qb.pet.loyalty == 914 and _qb.prod.bag_count(PET_FOOD) == 12
          and (_qb.pet.feeds[-1]["before"], _qb.pet.feeds[-1]["loyal0"], _qb.pet.feeds[-1]["loyal1"]) == (80, 913, 914)
          and not _ps.pump(), "mascotes de todos os jogos: a alimentação de outro jogo chega (a comida sai da bolsa)")
    # um replay antigo que acabou de ser copiado para a pasta não é um jogo aberto
    _po, _ko, _bo = _live_rec(_tp, 5, [(200, _pet_info("Velho", 50, 30, 100)), (60000, _pet_state(2, 29))],
                              3 * 3600 * 1000, "Elza")
    _ps.sync([(_pa, "", False), (_pb2, "", False), (_pc, "", False), (_pd, "Dora", True), (_po, "", False)])
    _ps.drain()
    _qo = _ps.peers[os.path.normcase(_po)]
    check(_qo.ready and _qo.pet.hunger == 29 and not _qo.live(time.time()),
          "mascotes de todos os jogos: gravação de 3 h atrás não conta como jogo aberto")
    _ps.sync([(_pa, "", False), (_pb2, "", False), (_pc, "", False), (_pd, "Dora", True)])
    check(os.path.normcase(_po) not in _ps.peers and len(_ps.peers) == 4, "mascotes de todos os jogos: o jogo que fechou sai")

    # a lista do modo: o Combat do jogo que o widget segue e os leitores leves dos outros, na ordem em que começaram
    _rf = meter.ReplayFile(_pa)
    _rf.poll()
    _ca = _rf.combat
    _ca.finished = False
    _played, _saves = [], []
    _app = types.SimpleNamespace(watcher=types.SimpleNamespace(pinned=False, file=_rf), pet_view=uipet.View(), cfg={},
                                 pet_peers=_ps, dirty=False, alert=None, save=lambda: _saves.append(1),
                                 play_pet_sound=lambda vc: _played.append(tuple(vc)),
                                 log_error=lambda *a: _played.append(("ERRO", a[1])),
                                 live_paths=lambda: [(_pa, "", False), (_pb2, "", False), (_pc, "", False),
                                                     (_pd, "Dora", True)])
    _gs = uipet.games(_app, _ca, time.time())
    check([uipet.who(g) for g in _gs] == ["Aria", "Dora", "Bruna", "Caio"] and _gs[0] is _ca,
          "mascotes de todos os jogos: os quatro na ordem em que começaram, o seguido com o leitor completo -> %s"
          % [uipet.who(g) for g in _gs])
    _app.pet_view.games = _gs
    check(uipet.panels(_app)[0][0] == "all" and uipet.panels()[0][0] == "now" and len(uipet.panels(_app)) == 4,
          "mascotes de todos os jogos: com mais de um jogo o painel Todos vem na frente")
    petmod.settings(_app.cfg)["panel"] = "all"
    check(uipet.panel_now(_app) == "all", "mascotes de todos os jogos: o painel Todos vale com mais de um jogo")
    _app.pet_view.games = _gs[:1]
    check(uipet.panel_now(_app) == "now" and uipet.panels(_app)[0][0] == "now",
          "mascotes de todos os jogos: com um jogo só o Todos some e o painel é o Agora")
    _app.pet_view.games = _gs
    check(uipet.shown(_app, _ca, _gs) is _ca, "mascotes de todos os jogos: sem escolha, o modo mostra o do jogo seguido")
    _app.draw_soon = lambda: None
    uipet.pick(_app, os.path.normcase(_pb2))
    check(_app.pet_view.focus == os.path.normcase(_pb2) and uipet.shown(_app, _ca, _gs) is _qb
          and petmod.settings(_app.cfg)["panel"] == "now",
          "mascotes de todos os jogos: o clique num cartão escolhe o mascote e abre o Agora")
    _gs2 = [g for g in _gs if g is not _qb]
    check(uipet.shown(_app, _ca, _gs2) is _ca and _app.pet_view.focus == os.path.normcase(_pb2),
          "mascotes de todos os jogos: o escolhido ainda sendo lido não desfaz a escolha")
    _hide = meter.HIDE_NAMES
    meter.HIDE_NAMES = True
    check(uipet.who(_qb) != "Bruna" and uipet.who(_qb), "mascotes de todos os jogos: sem os nomes, o dono vira a classe")
    meter.HIDE_NAMES = _hide
    check(uipet.low_text((PET_FOOD, 12), "Bruna") == _tr10("Pouca comida para o mascote de %s: restam %d (%s)")
          % ("Bruna", 12, petmod.CLIENT.item(PET_FOOD) or _tr10("comida"))
          and uipet.low_text((PET_FOOD, 0), "Bruna") == _tr10("Sem comida para o mascote de %s (%s)")
          % ("Bruna", petmod.CLIENT.item(PET_FOOD) or _tr10("comida"))
          and uipet.low_text((PET_FOOD, 12)) == _tr10("Pouca comida para o mascote: restam %d (%s)")
          % (12, petmod.CLIENT.item(PET_FOOD) or _tr10("comida")),
          "mascotes de todos os jogos: o aviso de pouca comida diz de quem é o mascote")
    # os sons e o que se guarda: o de Bruna (12 comidas) avisa; o do jogo seguido fica com o leitor completo
    petmod.CLIENT.start = lambda grf: None       # (sem ler as tabelas do jogo instalado durante o teste)
    _app.pet_view = None
    uipet.watch_others(_app, _ca, time.time())
    check(_played == [("bipe2", "medio")] and _app.alert is not None and "Bruna" in _app.alert[0]
          and _app.alert[1] == "pet", "mascotes de todos os jogos: a pouca comida de outro jogo toca e vai ao rodapé "
          "com o dono -> %s %s" % (_played, _app.alert))
    _sv = petmod.settings(_app.cfg)["pets"]
    check(sorted(r["char"] for r in _sv.values()) == ["Bruna"] and list(_sv.values())[0]["loyalty"] == 914,
          "mascotes de todos os jogos: o mascote de outro jogo fica guardado (o do seguido é com o leitor completo) -> %s"
          % sorted(r["char"] for r in _sv.values()))
    uipet.watch_others(_app, _ca, time.time())
    check(_played == [("bipe2", "medio")], "mascotes de todos os jogos: sem a comida cair de novo, o som não repete")
    _t = int((time.time() - _bb) * 1000)
    _more(_pb2, _kb, [(_t - 30, fr.item_del(7, 1)), (_t, _pet_state(2, 99))])
    uipet.watch_others(_app, _ca, time.time())
    check(_played == [("bipe2", "medio")] * 2 and _qb.prod.bag_count(PET_FOOD) == 11,
          "mascotes de todos os jogos: a comida de outro jogo caiu para 11: toca de novo")
    # o jogo de Dora (pego no meio) adota o que ficou guardado dela
    petmod.settings(_app.cfg)["pets"]["Dora|%d|x" % PET_CLS] = dict(char="Dora", name="x", renamed=True, cls=PET_CLS,
                                                                    level=50, hunger=70, loyalty=400, seen=1)
    _t = int((time.time() - _bd) * 1000)
    _more(_pd, _kd, [(_t, _pet_state(2, 43))])
    uipet.watch_others(_app, _ca, time.time())
    check(_qd.pet.adopted and _qd.pet.cls == PET_CLS and _qd.pet.loyalty == 400 and _qd.pet.loyalty_saved
          and _qd.pet.hunger == 43, "mascotes de todos os jogos: o jogo pego no meio adota o mascote guardado do dono")
    # um jogo só (o que o widget segue): nenhum leitor
    _app.live_paths = lambda: [(_pa, "", False)]
    uipet.watch_others(_app, _ca, time.time())
    check(not _ps.peers, "mascotes de todos os jogos: com um jogo só não há leitor dos outros")
    _app2 = types.SimpleNamespace(watcher=types.SimpleNamespace(pinned=False, file=_rf), pet_view=None, cfg={},
                                  dirty=False, alert=None, save=lambda: None, play_pet_sound=lambda vc: None,
                                  log_error=lambda *a: _played.append(("ERRO", a[1])),
                                  live_paths=lambda: [(_pa, "", False)])
    uipet.watch_others(_app2, _ca, time.time())
    check("pet_peers" not in _app2.__dict__ and not [p for p in _played if p[0] == "ERRO"],
          "mascotes de todos os jogos: quem joga com um jogo só nem cria o leitor -> %s" % [p for p in _played if p[0] == "ERRO"])
    del petmod.CLIENT.start
    # as gravações sendo escritas agora, para o widget dizer ao modo quais jogos estão abertos
    _wt = meter.Watcher(_tp, auto=False)
    _wt.scan(time.time())
    check(sorted(os.path.basename(p) for p in _wt.writing()) == ["RagnarokReplay_%d.rrf" % n for n in (1, 2, 3, 4, 5)],
          "mascotes de todos os jogos: o Watcher diz as gravações sendo escritas agora -> %s"
          % sorted(os.path.basename(p) for p in _wt.writing()))

# os bônus por faixa de lealdade, da descrição do ovo (os três idiomas e as três formas de cabeçalho do cliente)
_pb = petmod.parse_bonus(["Ovo contendo um mascote.", "--------------------------", "Na Lealdade Baixa ou Baixíssima:",
                          "^0000FFDano mágico +2%.^000000", "--------------------------", "Na Lealdade Nenhuma:",
                          "^0000FFDano mágico +3%.^000000", "--------------------------", "Na Lealdade Normal:",
                          "^0000FFS.ATQM +1.^000000", "^0000FFDano mágico +4%.^000000", "--------------------------",
                          "Na Lealdade Alta:", "^0000FFS.ATQM +2.^000000", "--------------------------",
                          "Tipo: ^777777Ovo de Mascote^000000", "Comida: ^777777Ração para Bichinho^000000"])
check(_pb == dict(low=["Dano mágico +2%."], none=["Dano mágico +3%."], normal=["S.ATQM +1.", "Dano mágico +4%."],
                  high=["S.ATQM +2."]), "mascote: os bônus por faixa da descrição do ovo (pt) -> %s" % _pb)
_pb = petmod.parse_bonus(["Egg containing a pet.", "", "When intimacy is Awkward or Shy:", "^0000FFMATK +2%.^000000",
                          "When intimacy is Neutral:", "^0000FFMATK +3%.^000000", "When intimacy is Cordial:",
                          "^0000FFMATK +4%.^000000", "When intimacy is Loyal:", "^0000FFMATK +5%.^000000", "",
                          "Type: ^777777Monster Egg^000000"])
check(_pb == dict(low=["MATK +2%."], none=["MATK +3%."], normal=["MATK +4%."], high=["MATK +5%."]),
      "mascote: os bônus por faixa (en, 'When intimacy is...') -> %s" % _pb)
_pb = petmod.parse_bonus(["Huevo.", "", "Cuando la intimidad es Tímida o Incómoda:", "^0000FFMATK +2%.^000000",
                          "Cuando la intimidad es Neutral:", "^0000FFMATK +3%.^000000", "Cuando la intimidad es Cordial:",
                          "^0000FFMATK +4%.^000000", "Cuando la intimidad es Leal:", "^0000FFMATK +5%.^000000", "",
                          "Tipo: ^777777Huevo de Mascota^000000"])
check(_pb == dict(low=["MATK +2%."], none=["MATK +3%."], normal=["MATK +4%."], high=["MATK +5%."]),
      "mascote: os bônus por faixa (es: 'intimidad' não é 'Tímida') -> %s" % _pb)
_pb = petmod.parse_bonus(["A pet egg.", "With normal/high loyalty: LUK +2, Poison resistance +10.", "Classes: Pet Egg",
                          "Weight: 0"])
check(_pb == dict(normal=["LUK +2, Poison resistance +10."], high=["LUK +2, Poison resistance +10."]),
      "mascote: o bônus na mesma linha do cabeçalho (en) -> %s" % _pb)
_pb = petmod.parse_bonus(["Huevo.", "--------------------------", "Cuando la lealtad sea Alta:",
                          "^0000FFVelocidad de ataque +1%.^000000", "--------------------------",
                          "Cuando la lealtad sea Muy Alta:", "^0000FFVelocidad de ataque +1%.^000000", "^0000FFEVA +3.^000000",
                          "--------------------------", "Tipo: ^777777Huevo de Monstruo^000000"])
check(_pb == dict(normal=["Velocidad de ataque +1%."], high=["Velocidad de ataque +1%.", "EVA +3."]),
      "mascote: 'Alta' e 'Muy Alta' no mesmo ovo são a Normal e a Alta -> %s" % _pb)
_pb = petmod.parse_bonus(["Ovo.", "--------------------------", "Na Lealdade Normal:", "^0000FFSOR +2.^000000",
                          "--------------------------", "Tipo: ^777777Ovo de Mascote^000000"])
check(_pb == dict(normal=["SOR +2."], high=["SOR +2."]) and petmod.parse_bonus(["Ovo sem bônus.", "Tipo: Ovo"]) == {}
      and petmod.parse_bonus([]) == {}, "mascote: as faixas são pisos (só a Normal descrita vale também na Alta) -> %s" % _pb)
# o modo no widget: abaixo da Caça de MVPs, um modo de cada vez, sons do modo, nada de código de rede
_src_pet = open(os.path.join(HERE, "..", "dpsmeter.py"), encoding="utf-8").read()
_i_hunt = _src_pet.index('label=_("Caça de MVPs (minimapa)")')
_i_pet = _src_pet.index('label=_("Mascote (fome, lealdade e cronômetros)")')
check(0 < _i_pet - _i_hunt < 400, "mascote: o item do menu vem logo abaixo da Caça de MVPs")
check("ui_pet.watch(self, f.combat, now)" in _src_pet and "ui_pet.leave(self)" in _src_pet
      and '"pet": {}' in _src_pet and "def play_pet_sound(self, vc):" in _src_pet,
      "mascote: o widget acompanha o mascote com o modo desligado também, e um modo desliga o outro")
_src_upet = open(os.path.join(HERE, "..", "ui_pet.py"), encoding="utf-8").read() + \
    open(os.path.join(HERE, "..", "pet.py"), encoding="utf-8").read()
check(not any(w in _src_upet for w in ("netcap", "netrun", "netsession", "ui_net", "nettest", "netclean")),
      "mascote: o modo não depende da captura de rede")


# --- comparar dois grupos no Histórico (o usuário, 2026-12-07): as linhas, os testes de sorte e a montagem do farm
import ui_compare as ucm  # noqa: E402

_r6 = ucm.row("XP por hora", 120.0, 100.0, lambda v: "%d" % v, "high", 3.0)
_l6 = ucm.row("Mortes por hora", 1.0, 2.0, lambda v: "%d" % v, "low", 0.5)
_n6 = ucm.row("Sessões", 3, 2, str)
check(_r6["win"] == "a" and _r6["sure"] is True and _r6["diff"].startswith("A +20") and _r6["a"] == "120"
      and _l6["win"] == "a" and _l6["sure"] is False and "50" in _l6["diff"] and _l6["diff"].startswith("A ")
      and _n6["win"] is None and _n6["diff"] == "" and _n6["sure"] is None
      and ucm.row("x", None, 5, str, "high")["a"] == "—" and ucm.row("x", None, 5, str, "high")["win"] is None
      and ucm.row("x", 5, 0, str, "high")["diff"] == "A" and ucm.row("x", 2, 2, str, "high")["win"] is None
      and ucm.row("x", 1, 3, str, "high")["win"] == "b",
      "comparação: cada linha diz quem é melhor (o maior, ou o menor nas mortes), por quanto e se passa da sorte "
      "-> %s / %s" % (_r6["diff"], _l6["diff"]))
check(ucm.welch([1.0], [2.0, 3.0]) is None and ucm.welch([10, 11, 9], [20, 21, 19]) < -ucm.Z
      and abs(ucm.welch([10, 12], [11, 13])) < ucm.Z and ucm.welch([5, 5], [5, 5]) is None
      and ucm.poisson(0, 1, 0, 1) is None and ucm.poisson(100, 1.0, 50, 1.0) > ucm.Z
      and abs(ucm.poisson(10, 1.0, 12, 1.0)) < ucm.Z and ucm.poisson(5, 0, 5, 1) is None
      and ucm.share(9, 10, 1, 10) > ucm.Z and ucm.share(0, 5, 0, 5) is None and abs(ucm.share(3, 10, 4, 10)) < ucm.Z,
      "comparação: a diferença só conta quando passa da variação entre as sessões (médias), da sorte de uma "
      "contagem (itens, mortes) ou de uma proporção (achados)")


def _frec6(k, group, kills, mins, gained, jellopy, day):
    return dict(id=str(k), key="farm|%d" % k, group=group, recorded_at=[2026, 12, day, 20, 0, 0], char="Aria",
                job=4302, map="prt_fild08", maps=[["prt_fild08", kills]], dur=mins * 60000, kills=kills, xp=gained,
                pct=None, deaths=0, mvps=0, picked=jellopy, mobs=[["Poring", kills]], items=[[909, "Jellopy", jellopy]],
                level=100, level_end=100)


_ga6 = [_frec6(1, "A", 3000, 60, 6.0e9, 300, 1), _frec6(2, "A", 3100, 60, 6.2e9, 310, 2)]
_gb6 = [_frec6(3, "B", 3000, 60, 3.0e9, 150, 3), _frec6(4, "B", 2900, 60, 2.9e9, 140, 4)]
_dr6 = [dict(rec="farm|%d" % k, key="farm|%d|m" % k, map="prt_fild08", kills=kl, mobs={"1002": kl},
             items={"909": {"1002": float(n)}}) for k, kl, n in ((1, 3000, 300), (2, 3100, 310), (3, 3000, 150),
                                                                 (4, 2900, 140))]
_app6 = types.SimpleNamespace(cfg={"drop_favs": [909]}, hidden_items=lambda: set(), item_color=lambda i: None,
                              drop_history=types.SimpleNamespace(records=_dr6))
_page6 = types.SimpleNamespace(win=types.SimpleNamespace(app=_app6))
_d6 = ucm.build("farm", _page6, "Com goma", _ga6, "Sem goma", _gb6)
_s6 = {r["label"]: r for r in _d6["sections"][0]["rows"]}
_t6 = ucm.text(_d6)
check(len(_d6["sections"]) == 4 and _d6["a"]["name"] == "Com goma" and "2:00:00" in _d6["a"]["sub"]
      and _s6["XP por hora"]["win"] == "a" and _s6["XP por hora"]["sure"] is True
      and _s6["XP por hora"]["diff"].startswith("A +10")
      and _s6["Abates por minuto"]["sure"] is False and _s6["Mortes por hora"]["win"] is None
      and _d6["sections"][1]["rows"][0]["win"] == "a" and _d6["sections"][1]["rows"][0]["sure"] is True
      and "6100" in _d6["sections"][1]["rows"][0]["a"].replace(".", "").replace(",", "")
      and _d6["sections"][1]["rows"][0]["label"].startswith("★")
      and _d6["sections"][2]["rows"][0]["win"] == "a" and "/h" in _d6["sections"][2]["rows"][0]["a"]
      and _d6["sections"][3]["rows"][0]["win"] is None and "100%" in _d6["sections"][3]["rows"][0]["a"]
      and _d6["chart"] is not None and len(_d6["chart"]["a"]) == 2 and len(_d6["chart"]["b"]) == 2
      and "A = Com goma" in _t6 and "XP por hora: A" in _t6 and "(A +10" in _t6,
      "comparação de farm: o resumo, a taxa de drop por mapa, os itens e os monstros por hora, o gráfico por sessão "
      "e o texto para copiar -> %s" % [s["title"] for s in _d6["sections"]])
# sem mil abates num dos grupos (ou sem os dados de drop) a taxa de drop não entra, com a explicação
_app6.drop_history = types.SimpleNamespace(records=_dr6[:1] + [dict(_dr6[2], kills=400, mobs={"1002": 400})])
_d6b = ucm.build("farm", _page6, "A", _ga6, "B", _gb6)
_app6.drop_history = types.SimpleNamespace(records=[])
_d6c = ucm.build("farm", _page6, "A", _ga6[:1], "B", _gb6[:1])
check(len(_d6b["sections"]) == 3 and any("400" in n for n in _d6b["notes"]) and any("1 de 2" in n.replace("%d", "")
                                                                                   or "1" in n for n in _d6b["notes"])
      and len(_d6c["sections"]) == 3 and _d6c["chart"] is None and len(_d6c["notes"]) == 2
      and {r["label"]: r for r in _d6c["sections"][0]["rows"]}["XP por hora"]["sure"] is True,
      "comparação de farm: menos de mil abates num grupo (ou sem os dados de drop) deixa a taxa de drop de fora e "
      "diz por quê; com uma sessão em cada grupo vale a sorte dos abates -> %s" % (_d6b["notes"],))
_hr6 = [dict(group=g, dur=900000, found=f, found_after=a, teleports=t, mirror=0, sightings=1, dead=None, mvp=["Eddga"])
        for g, f, a, t in (("A", True, 60000, 10), ("A", True, 90000, 12), ("A", True, 80000, 9), ("A", True, 70000, 8),
                           ("B", False, None, 30), ("B", False, None, 40), ("B", True, 600000, 35),
                           ("B", False, None, 31))]
_h6 = ucm.build("hunt", _page6, "A", _hr6[:4], "B", _hr6[4:])
_hs6 = {r["label"]: r for r in _h6["sections"][0]["rows"]}
check(_hs6["Achou o MVP"]["win"] == "a" and _hs6["Achou o MVP"]["sure"] is True and "4 de 4" in _hs6["Achou o MVP"]["a"]
      and _hs6["Tempo médio até achar"]["win"] == "a" and _hs6["Tempo médio até achar"]["sure"] is None
      and _hs6["Tempo de caça por MVP achado"]["win"] == "a" and _hs6["Teleportes por caça"]["win"] is None,
      "comparação de caças: quantas acharam o MVP (com o teste da proporção), o tempo até achar e por achado")

# --- a taxa de drop das sessões antigas (dropfill): a gravação que ainda está na pasta dá o resumo de drop da sessão
import zipfile as _zip6  # noqa: E402
import dropfill as dfm  # noqa: E402

_tmp6 = tempfile.mkdtemp()
_ev6 = []
for _k in range(60):
    _t, _aid = 1000 + _k * 100, 30000 + _k
    _ev6 += [(_t, fr.spawn(_aid, "mob", 1002, "Poring")), (_t + 20, fr.skill_damage(ME, _aid, 500)),
             (_t + 40, fr.vanish(_aid, 1))]
    if _k % 2 == 0:
        _ev6.append((_t + 50, item_fall(900000 + _k, 909, 100, 100)))
_p6 = os.path.join(_tmp6, "antiga.rrf")
with open(_p6, "wb") as _f6:
    _f6.write(fr.build(ME, _ev6)[0])
_rf6 = meter.ReplayFile(_p6)
while _rf6.poll():
    pass
_key6 = histmod.farm_key(_rf6.combat)
_got6 = dfm.read(_key6, _p6)
_z6 = os.path.join(_tmp6, "compactada.zip")
with _zip6.ZipFile(_z6, "w") as _zf6:
    _zf6.write(_p6, "antiga.rrf")
_gz6 = dfm.read(_key6, _z6)
_farm6 = [dict(key=_key6, file="antiga.rrf", kills=60), dict(key="k2", file="sumiu.rrf", kills=500),
          dict(key="k3", file="antiga.rrf", kills=10), dict(key="k4", file="antiga.rrf", kills=60)]


def _places6(name):
    return [os.path.join(_tmp6, "outra", name), os.path.join(_tmp6, name)]


_pend6 = dfm.pending(_farm6, [dict(rec="k4")], [], _places6)
dfm._write(os.path.join(_tmp6, dfm.JOB), _pend6 + [dict(key="k9", path=os.path.join(_tmp6, "nada.rrf"))])
_alive6 = dfm.alive(_tmp6)
_res6 = dfm.run(_tmp6)
_take6 = dfm.take(_tmp6)
check(len(_got6) == 1 and _got6[0]["kills"] == 60 and _got6[0]["rec"] == _key6
      and _got6[0]["items"]["909"] == {"1002": 30.0} and dfm.read("farm|outra", _p6) == []
      and [dict(r, saved_at=0) for r in _gz6] == [dict(r, saved_at=0) for r in _got6]
      and not [n for n in os.listdir(tempfile.gettempdir()) if n.startswith("rm_drops_")
               and time.time() - os.path.getmtime(os.path.join(tempfile.gettempdir(), n)) < 30],
      "drops das sessões antigas: a gravação dá o resumo de drop da sessão dela (não o de outra com o mesmo nome), "
      "também de dentro do .zip")
check(_pend6 == [dict(key=_key6, path=_p6)] and dfm.pending(_farm6, [], [_key6, "k4"], _places6) == []
      and len(dfm.pending(_farm6, [], [], _places6, limit=1)) == 1 and _alive6 is True
      and not os.path.exists(os.path.join(_tmp6, dfm.JOB)) and dfm.alive(_tmp6) is False
      and _res6["done"] == [_key6, "k9"] and _take6 is not None and _take6["done"] == [_key6, "k9"]
      and len(_take6["records"]) == 1 and _take6["records"][0]["rec"] == _key6 and dfm.take(_tmp6) is None,
      "drops das sessões antigas: só as sessões sem resumo, com abates e com a gravação na pasta; a leitura escreve "
      "o resultado, o widget junta e a gravação que sumiu não trava as outras")
# (edição em rede) a sessão que a captura fechou deixa de estar "gravando" na hora, sem esperar os 15 s do arquivo
_w6 = meter.Watcher(_tmp6, auto=False)
_w6.poll(time.time())
_k6 = os.path.normcase(_w6.file.path) if _w6.file is not None else None
_rec6 = [_w6.recording(time.time())]
_w6.net_closed = {_k6}
_rec6.append(_w6.recording(time.time()))
_w6.net_closed, _w6.net_live, _w6.last_change = set(), {_k6}, 0.0
_rec6.append(_w6.recording(time.time()))
check(_rec6 == [True, False, True],
      "rodapé: a sessão da rede que a captura fechou não está mais gravando; a que segue aberta está, mesmo parada "
      "-> %s" % _rec6)
# (2.4.0) o relógio da gravação que o widget segue: anda com o tempo que passou desde a última leitura com dado, no
# máximo 13 s (parado, o jogo manda um pacote a cada 12 s), e volta ao último registro quando ela para
_c6 = _w6.file.combat
_t6 = time.time()
_base6 = _c6.last_rec
_ck6 = [_c6.now == _base6]
_w6.last_change = _t6 - 4.0
_ck6 += [bool(_w6.run_clock(_t6)), _c6.now - _base6]
_w6.last_change = _t6 - 60.0
_ck6 += [bool(_w6.run_clock(_t6)), _c6.now - _base6, bool(_w6.run_clock(_t6))]
_w6.net_live, _w6.net_closed = set(), {_k6}
_ck6 += [bool(_w6.run_clock(_t6)), _c6.now == _base6, bool(_w6.run_clock(_t6))]
check(_ck6 == [True, True, 4000, True, 13000, False, True, True, False],
      "relógio da gravação que o widget segue: anda sozinho até 13 s além do último pacote e volta quando ela para "
      "-> %s" % _ck6)
shutil.rmtree(_tmp6, ignore_errors=True)
# --- Dedo Duro fora do Betelgeuse, o cartão do fim da luta e o crédito dos buffs que somam com os equipamentos
# (o usuário, 2026-12-16) ---------------------------------------------------------------------------------------
import fightcard  # noqa: E402
import gearstats  # noqa: E402
BIJOU16, CARD16, EXE16, INQ16, SOUL16 = 61001, 2301, 2302, 4262, 2303


def _fight16(job, hits, extra=(), me_job=INQ16, party=(), end=None, boss_aid=BIJOU16, **kw):
    """Uma luta de quem grava (classe me_job) contra o chefe `job`: hits = [(t, quem, skill, dano)]."""
    ev16 = [(0, fr.spawn(boss_aid, "mob", job, "Chefe", boss=2))]
    ev16 += [(0, fr.spawn(a, "pc", j, n)) for a, j, n in party]
    ev16 += [(100, fr.party_hp(a, 50000, 50000)) for a, _j, _n in party]
    ev16 += [(t, fr.skill_damage(a, boss_aid, d, skill=sk, hits=1)) for t, a, sk, d in hits]
    if end is not None:
        ev16.append((end, fr.vanish(boss_aid)))
    c16 = combat_of(fr.build(ME, sorted(ev16 + list(extra), key=lambda e: e[0]), player="Eu", **kw)[0], gap_ms=15000)
    c16.session.job = me_job
    return c16


# um golpe só: nada de preparo é cobrado, mesmo com a classe que daria tudo no grupo
one16 = _fight16(3450, [(20000, ME, 5474, 15787396)], end=20000,
                 party=[(CARD16, 4256, "Aria"), (EXE16, 4254, "Bruna"), (SOUL16, 4255, "Caio")],
                 extra=[(20001, fr.mvp(ME)), (20002, fr.mvp_exp(13300))])
r16 = dd.analyze(one16, BIJOU16)
check(r16["quick"] and [(a["sev"], a["what"]) for a in r16["alerts"]] == [(0, "Luta rápida")]
      and "1 golpe" in r16["alerts"][0]["detail"],
      "chefe morto com 1 golpe: o Dedo Duro não cobra buff, debuff nem área -> %s" % [a["what"] for a in r16["alerts"]])
_mob16 = one16.entities[BIJOU16]
one16.mvp_items.append((20100, 985))
one16.drops.append(dict(t=20010, item=984, count=2, fell=True, mine=False, mob="Bijou", mob_ent=_mob16))
one16.drops.append(dict(t=9000, item=999, count=1, fell=True, mine=False, mob="Poring", mob_ent=None))
d16 = fightcard.build(one16, BIJOU16, r16)
t16, l16 = fightcard.lines(d16)
txt16 = [x for x, _c in l16]
check(t16.endswith("derrotado com 1 golpe") and txt16[0].startswith("Golpe: 15,8M") and "MVP: você · EXP de MVP 13,3K" in txt16
      and any(x.startswith("Prêmio de MVP: ") for x in txt16) and any(x.startswith("Caiu: ") and "×2" in x for x in txt16)
      and not any("Dedo Duro" in x or "●" in x for x in txt16),
      "cartão do fim da luta: o golpe, o MVP, o prêmio e o que caiu, sem cobrança -> %s %s" % (t16, txt16))
check(not {1230, 1231, 1259, 1260, 1381, 1382} & set().union(*(r_.ids for r_ in dd.BOSS_DEBUFFS)),
      "Estigma não é debuff do grupo (só libera o combo do Inquisidor) e o que não funciona em chefe não é cobrado")

# Desencantar: o que o chefe tirou não é falta de ninguém até voltar
_hits16 = [(2000 + i * 500, ME, 5474, 60000) for i in range(120)]
_bless16 = [(500, fr.status(ME, 10, True, 240000, 240000, 10)), (500, fr.status(ME, 12, True, 240000, 240000, 10))]
_off16 = [(15000, fr.status(ME, 10, False)), (15000, fr.status(ME, 12, False))]
_pal16 = [(CARD16, 4256, "Aria")]
lost16 = dd.analyze(_fight16(1751, _hits16, _bless16 + _off16, party=_pal16), BIJOU16)
disp16 = dd.analyze(_fight16(1751, _hits16, _bless16 + _off16 + [(15000, fr.skill_use(BIJOU16, BIJOU16, 289))],
                             party=_pal16), BIJOU16)
_b16 = [b for b in disp16["buffs"] if b["buff"] == meter.status_name(10) and b["me"]]
check(any(a["what"].startswith("Faltou") and "Bênção" in a["what"] for a in lost16["alerts"])
      and not any("Bênção" in a["what"] for a in disp16["alerts"])
      and _b16 and "Desencantar em 00:15" in _b16[0]["note"],
      "Bênção tirada pelo Desencantar do chefe não é falta (a tabela diz quando): com %s, sem %s; nota %s" % (
          [a["what"] for a in disp16["alerts"]], [a["what"] for a in lost16["alerts"]], _b16 and _b16[0]["note"]))

# os mantras não ficam juntos: trocar a Força pela Energia no meio da luta não é "sumiu"
_man16 = [(500, fr.status(ME, 1160, True, 300000, 300000, 5)), (30000, fr.status(ME, 1160, False)),
          (30000, fr.status(ME, 1161, True, 300000, 300000, 5))]
for _m16, _want16 in ((_man16, False), (_man16[:2], True)):
    c16 = _fight16(1751, _hits16, _m16)
    x16 = dd.Ctx(c16, BIJOU16, None)
    x16.phases = [dict(x16.phases[0], win=[(8000, 29000)]), dict(x16.phases[0], win=[(31000, 60000)], i=1, n=2)]
    a16 = []
    dd._class_buffs(x16, a16)
    check(any("sumiu" in a["what"] for a in a16) == _want16 and dd.EXCLUSIVE_OF[1160] == {1160, 1161, 1162},
          "Mantra da Força %s: cobrado = %s" % ("sem outro no lugar" if _want16 else "trocado pelo da Energia", _want16))

full16 = [(500, fr.status(ME, 1161, True, 300000, 300000, 5)), (20000, fr.status(ME, 1160, True, 4000, 4000, 5)),
          (24000, fr.status(ME, 1160, False))]
x16 = dd.Ctx(_fight16(1751, _hits16, full16), BIJOU16, None)
check([b["buff"] for b in dd._class_buffs(x16, [])] == [meter.status_name(1161)],
      "quem lutou com o Mantra da Energia não vê o da Força na tabela do que faltou")
check(meter.status_kind(824) == "Sistema", "o contador de cartas do dia não é um buff")

# MVP que só levou um golpe de passagem, e sozinho: nada grave
pass16 = dd.analyze(_fight16(1751, [(2000 + i * 700, ME, 5474, 100) for i in range(40)], party=_pal16), BIJOU16)
check(pass16["quick"] and [a["what"] for a in pass16["alerts"]] == ["Quase não houve luta"],
      "MVP que quase não apanhou e não morreu: sem cobrança -> %s" % [a["what"] for a in pass16["alerts"]])
alone16 = dd.analyze(_fight16(1751, _hits16, [(30000, fr.vanish(ME)), (36000, fr.resurrect(ME))]), BIJOU16)
check(alone16["solo"] and not any(a["sev"] == 2 for a in alone16["alerts"]),
      "sozinho, buff de grupo que faltou e demora para voltar não são graves -> %s" % [
          (a["sev"], a["what"]) for a in alone16["alerts"]])
# debuff de elemento só quando o grupo bate com ele: o Asceta põe Assombração (fortalece Sombrio)
_soul16 = dict(party=[(SOUL16, 4303, "Caio")])
neu16 = dd.analyze(_fight16(1751, _hits16, **_soul16), BIJOU16)
check(not any(meter.status_name(1125) in d["debuff"] for d in neu16["debuffs"])
      and not any(meter.status_name(1125) in a["what"] for a in neu16["alerts"]),
      "Assombração não é citada quando ninguém bate com Sombrio -> %s" % [d["debuff"] for d in neu16["debuffs"]])
# o mesmo erro de várias pessoas numa linha só, e o suporte vê o dano do grupo
_al16 = [dict(sev=2, what="Demorou para ressuscitar", who=w) for w in ("Aria", "Bruna", "Caio", "Dora")]
_al16 += [dict(sev=1, what="Faltou X", who="Aria")]
_rows16 = [dict(dmg=10, share=0.0, me=True, deaths=0), dict(dmg=90000000, share=1.0, me=False, deaths=2)]
t16, l16 = fightcard.lines(fightcard.build(one16, BIJOU16, dict(r16, party=_rows16, others=[], alerts=_al16, quick=False,
                                                                fight_ms=154000, total=90000010)))
txt16 = [x for x, _c in l16]
check(txt16[0].startswith("Dano do grupo: 90,0M") and "● Demorou para ressuscitar · Aria, Bruna e mais 2" in txt16
      and txt16[-1].startswith("mais 1 no Dedo Duro") and "Mortes no grupo: 2" in txt16,
      "cartão em grupo: dano do grupo para quem quase não bateu, o erro repetido junto -> %s" % txt16)
check(fightcard.build(one16, BIJOU16, dict(r16, party=[dict(_rows16[0], dmg=0)], others=_rows16[1:])) is None,
      "MVP morto por outro grupo: sem cartão")

# os bônus de dano dos equipamentos lidos do texto do jogo
check(gearstats.line_bonus("Dano físico contra oponentes de propriedade Neutro +20%.") == [("p", "ele", "Neutral", 20)]
      and gearstats.line_bonus("Dano corpo a corpo +15%.") == [("p", "short", None, 15)]
      and sorted(gearstats.line_bonus("Dano físico e mágico contra chefes +5%")) == [
          ("m", "class", "boss", 5), ("p", "class", "boss", 5)]
      and gearstats.line_bonus("Dano recebido de chefes -5%") == [],
      "texto do item: propriedade, alcance, classe; dano recebido não conta")
_info16 = {1: dict(identifiedDescriptionName={1: "Grau A ou mais:", 2: "A cada 3 refinos:", 3: "Dano físico à distância +2%.",
                                              4: "---", 5: "Conjunto", 6: "[Peça B]", 7: "Dano mágico +10%."}),
           2: dict(identifiedDescriptionName={1: "Nível base 200 ou mais:", 2: "Dano corpo a corpo +8%."})}
_tab16 = gearstats.parse(_info16)
_worn16 = {1: types.SimpleNamespace(item_id=1, refine=11, grade=4, cards=[], options=[(148, 7, 0)]),
           2: types.SimpleNamespace(item_id=2, refine=0, grade=0, cards=[], options=[])}
_sum16 = gearstats.worn_bonus(_worn16, 250, _tab16, {1: "peça a", 2: "peça b"})
_low16 = gearstats.worn_bonus(_worn16, 150, _tab16, {1: "peça a", 2: "peça b"})
check(_sum16[("p", "long", None)] == 6 and _sum16[("p", "short", None)] == 8 and _sum16[("p", "class", "boss")] == 7
      and _low16[("p", "short", None)] == 0,
      "bônus vestidos: a cada 3 refinos no grau A, nível mínimo e opção aleatória -> %s" % dict(_sum16))
# quanto rende cada buff que soma com os equipamentos (contas conferidas com a calculadora, 2026-12-16)
_st16 = dict(patk=210, smatk=125, atk=500, atk2=3000, matk=2000, matk2=3000)
_c16 = types.SimpleNamespace(me=ME, equip_log=[(0, _worn16)], session=types.SimpleNamespace(base_level=250),
                             stat_at=lambda n, t: _st16.get(n), statuses=lambda a: [], status_val={})
_ready16 = gearstats.ready
gearstats.ready = lambda: True
g16 = gearstats.Gauge(_c16, 1751, "Neutral", True)
gearstats.ready = _ready16
g16._sum[0] = collections.Counter({("p", "short", None): 164, ("p", "long", None): 60, ("m", "my", "all"): 50,
                                   ("p", "race", "all"): 60, ("p", "ele", "Neutral"): 100, ("m", "all", None): 80})
_phys16, _mag16 = dict(phys=True, magic=False, short=True, el=None), dict(phys=False, magic=True, short=False, el="Fire")
_f16 = 3000 * 1.6 * 2.0 / (3000 * 1.6 * 2.0 + 1000)
_near16 = lambda a, b: a is not None and abs(a - b) < 0.01
check(_near16(g16.trait(0, _phys16, 10), 100.0 * 10 / 300) and _near16(g16.trait(0, _mag16, 10), 100.0 * 10 / 215)
      and _near16(g16.reach(0, _phys16, 25), 100.0 * 25 / 264) and _near16(g16.reach(0, _mag16, 25), 100.0 * 25 / 150)
      and _near16(g16.element_pct(0, _phys16, 20), 100 * (1 / (1 - _f16 * (1 - 1 / 1.1)) - 1))
      and _near16(g16.ring(0, _mag16, 3), 100.0 * 20 / 180) and g16.ring(0, _mag16, 2) is None
      and g16.ring(0, _phys16, 11) is None and _near16(g16.flat(0, _mag16, 100), 100.0 * 100 / 4900),
      "ganho dos buffs do Asceta, do Anel dos Nibelungos e do Despertar somado aos bônus de quem grava")
# no crédito: o Talismã do Guerreiro só nos golpes de quem gravou; P.ATQ 110 com +10 do talismã = 10/200 = 5%
_tal16 = [(400, fr.hp(110, var=225)), (500, fr.skill_use(SOUL16, ME, 5422))]
_tal16 += [(600, fr.status(a, 1357, True, 300000, 300000, 10)) for a in (ME, CARD16)]
c16 = _fight16(1751, _hits16 + [(2100 + i * 500, CARD16, 5474, 60000) for i in range(100)], _tal16,
               party=[(SOUL16, 4303, "Caio"), (CARD16, 4262, "Aria")])
_row16 = next((r_ for r_ in contrib.fight(c16, BIJOU16)[0] if r_["efst"] == 1357), {})
# (o último golpe cai no instante em que a gravação, e com ela o status, acaba)
check(_row16.get("hits") in (119, 120) and abs(_row16["contrib"] - _row16["hits"] * 60000 * 5 / 105.0) < 10,
      "Talismã do Guerreiro: rende 5%% nos golpes de quem gravou e nada nos dos outros -> %s" % {
          k: _row16.get(k) for k in ("hits", "contrib", "uptime")})
check(next((r_["via"].get(1357, 0) for r_ in contrib.credit(c16, BIJOU16)[0] if r_["aid"] == SOUL16), 0) > 0,
      "o dano do talismã vai para o Asceta que deu")
# os buffs do Cardeal nos golpes de quem gravou: Competentia, Religio e Benedictum (o usuário, 2026-12-16)
_st17 = dict(_st16, crate=40)
_log17 = {"atk": [(0, 440), (1000, 500), (9000, 440)],                              # liga com 12, desliga com 12
          "matk2": [(0, 2940), (1000, 3000), (5000, 2950), (5000, 3010), (9000, 2900)]}   # renovado: 10, depois 12
_spans17 = [(ME, 1228, 1000, 9000), (ME, 1227, 5000, 9000)]
_c17 = types.SimpleNamespace(me=ME, equip_log=[(0, _worn16)], session=types.SimpleNamespace(base_level=250),
                             stat_at=lambda n, t: _st17.get(n), statuses=lambda a: _spans17, stat_log=_log17,
                             status_val={(ME, 1228, 1000): 5, (ME, 1227, 5000): 5})
gearstats.ready = lambda: True
g17 = gearstats.Gauge(_c17, 1751, "Neutral", True)
gearstats.ready = _ready16
g17._sum[0] = g17._sum[2000] = g17._sum[6000] = g16._sum[0]
g17.bonus = lambda t: g16._sum[0]
_mul17 = lambda *p: 100.0 * (__import__("math").prod(1 + x / 100.0 for x in p) - 1)
_fl17 = 1 - _f16
_atk17 = 100.0 * (_fl17 * 60 / 500.0) / (1 - _fl17 * 60 / 500.0)
check(g17.prayer(2000, 1228, 5) == 12 and g17.prayer(6000, 1227, 5) == 12 and g17.prayer(6000, 1228, 5) == 12,
      "Religio e Benedictum: os pontos saem do degrau do ATQM e do ATQ, também quando o buff é renovado -> %s" % [
          g17.prayer(2000, 1228, 5), g17.prayer(6000, 1227, 5)])
_c18 = types.SimpleNamespace(**dict(vars(_c17), stat_log={"atk": [(0, 440), (1000, 565)]}))
g18 = gearstats.Gauge.__new__(gearstats.Gauge)
g18.__dict__.update(g17.__dict__, c=_c18, _pray={})
check(g18.prayer(2000, 1228, 5) == 10 and g18.prayer(6000, 1227, None) == 10 and g18.prayer(6000, 1227, 3) == 6,
      "sem o degrau à vista, ou com um que não pode ser do buff (+25): 2 pontos por nível")
check(_near16(g17.trait(2000, _phys16, 50), 100.0 * 50 / 260) and _near16(g17.trait(2000, _mag16, 50), 100.0 * 50 / 175)
      and _near16(g17.benedictum(2000, _phys16, 5), _mul17(100.0 * 6.4 / 303.6, _atk17))
      and _near16(g17.benedictum(2000, dict(_phys16, crit=True), 5), _mul17(100.0 * 6.4 / 303.6, _atk17, 100.0 * 4 / 176))
      and _near16(g17.benedictum(2000, _mag16, 5), 100.0 * 2.4 / 222.6)
      and g17.religio(6000, _phys16, 5) is None
      and _near16(g17.religio(6000, _mag16, 5), _mul17(100.0 * 4 / 221, 100.0 * 60 / 4940)),
      "ganho de Competentia, Benedictum e Religio pelos atributos de quem grava -> %s" % [
          g17.benedictum(2000, _phys16, 5), g17.benedictum(2000, _mag16, 5), g17.religio(6000, _mag16, 5)])
_comp17 = [(400, fr.hp(150, var=225)), (500, fr.skill_use(SOUL16, SOUL16, 5278))]
_comp17 += [(600, fr.status(a, 1201, True, 300000, 300000, 5)) for a in (ME, CARD16)]
c17 = _fight16(1751, _hits16 + [(2100 + i * 500, CARD16, 5474, 60000) for i in range(100)], _comp17,
               party=[(SOUL16, 4256, "Dora"), (CARD16, 4262, "Aria")])
_row17 = next((r_ for r_ in contrib.fight(c17, BIJOU16)[0] if r_["efst"] == 1201), {})
check(_row17.get("hits") in (119, 120) and abs(_row17["contrib"] - _row17["hits"] * 60000 * 25 / 125.0) < 10
      and next((r_["via"].get(1201, 0) for r_ in contrib.credit(c17, BIJOU16)[0] if r_["aid"] == SOUL16), 0) > 0,
      "Competentia: rende 25%% com P.ATQ 150 só nos golpes de quem gravou, e o crédito é do Cardeal -> %s" % {
          k: _row17.get(k) for k in ("hits", "contrib", "uptime")})

# 2026-12-16 (o +100% de XP acabou; um Asceta 229 num mapa medido viu a previsão 25% acima do real até subir): com o
# evento do servidor conferido só num dia anterior do servidor (vira às 4 h), a 1ª gravação do dia pede uma leitura
# também no mapa medido; conferido hoje, não. Depois da leitura que calibra, não pede a 2ª. Fora do automático, ou com
# o evento em aberto (server_open, a regra de antes), nada muda
_c16 = _calib60(7, 3000)                              # 7 min e a barra passou de 2,5%: a hora de pedir
_c16.session.recorded_at = (2026, 12, 16, 16, 49, 0)
_b16 = xpmod.band_of(_c16.session.base_level)


def _cfg16(ok):
    return {"xp_server_band": {_b16: dict(on=True, pct=100, auto=True, since="2026-12-14 20:00")},
            "xp_server_ok": {_b16: ok},
            "xp_corr": {str(_c16.session.gid): {"band": _b16, "samples": [
                [1.0, 50000, "2026-12-14 20:00", "x#0", xpmod.map_key(_c16.map or _c16.session.map), 50, 0]]}}}


_p16 = xpmod.predict(_cfg16("2026-12-15 21:00"), _c16.session.gid, xpmod.map_key(_c16.map or _c16.session.map), _b16)
_w16 = [(xpmod.event_stale(_c16, _cfg16(_k)) is not None, xpmod.reading_wanted(_c16, _cfg16(_k)))
        for _k in ("2026-12-15 21:00", "2026-12-16 10:00", "2026-12-16 03:00")]
_c16.session.recorded_at = (2026, 12, 16, 3, 30, 0)   # antes das 4 h: ainda o dia 15 do servidor
_n16 = xpmod.event_stale(_c16, _cfg16("2026-12-15 21:00"))
_c16.session.recorded_at = (2026, 12, 16, 16, 49, 0)
_l16 = xpmod.event_stale(_c16, dict(_cfg16("2026-12-15 21:00"), xp_mode="lista"))
_cfg16r = _cfg16("2026-12-15 21:00")
_x16 = xpmod.estimate(_c16, _cfg16r, (0, _c16.now))["xp"]
xpmod.add_reading(_c16, _cfg16r, _c16.now, 240, round(100.0 * (1000 + 0.8 * _x16) / 3000, 1), 0.1)
_r16 = (xpmod.reading_wanted(_c16, _cfg16r), xpmod.reading_state(_c16, _cfg16r)["u"] <= xpmod.READ_MAX_U,
        xpmod.correction_kind(_c16, _cfg16r))
check(_p16 and _p16[1] in xpmod.MEASURED and _w16 == [(True, True), (False, False), (True, True)] and _n16 is None
      and _l16 is None and xpmod.event_stale(_c16, {}) is None and _r16 == (False, True, "leitura")
      and xpmod.day_of(xpmod._when("2026-12-15 21:00")) == "15/12",
      "evento do servidor de outro dia: pede a leitura no mapa medido (mapa %s; conferido 15/12, hoje 10 h, hoje 3 h: "
      "%s); gravação às 3h30 %s; fora do automático %s; depois da leitura %s"
      % (_p16 and _p16[1], _w16, _n16, _l16, _r16))

# --- 2.5.0-teste7: a faixa aberta de cada linha, os presentes sem dano, o melhor mapa do item ----------------
import rowinfo  # noqa: E402
import ui_rowinfo  # noqa: E402
import droprate as _dr7  # noqa: E402

_A7, _B7, _C7 = 3001, 3002, 3003
_ev7 = [(1000, fr.spawn(_A7, "pc", 4252, "Aria")), (2000, fr.spawn(_B7, "pc", 4253, "Bruna")),
        (3000, fr.spawn(MOB, "mob", 1002, "Poring")),
        (4000, fr.skill_damage(_A7, MOB, 500, skill=77, hits=1)),
        (5000, fr.vanish(_B7, 3)),                              # teleportou
        (6000, fr.spawn(_B7, "pc", 4253, "Bruna")),             # voltou a aparecer
        (7000, fr.vanish(_A7, 0)),                              # saiu andando
        (8000, mapmove("aldebaran")),                           # quem grava mudou de mapa: todos saem da vista
        (9000, fr.spawn(_C7, "pc", 4254, "Caio")),
        (9500, fr.skill_damage(ME, MOB, 1, skill=77, hits=1))]
_c7 = combat_of(fr.build(ME, _ev7)[0])
_sp7 = {a: [tuple(s) for s in _c7.pc_spans.get(a, ())] for a in (_A7, _B7, _C7)}
check(_sp7 == {_A7: [(1000, 7000, 0)], _B7: [(2000, 5000, 3), (6000, 8000, None)], _C7: [(9000, None, None)]}
      and sorted(_c7.present(0, 4500)) == [_A7, _B7] and _c7.present(5200, 5800) == [_A7]
      and sorted(_c7.present(7500, 9999)) == [_B7, _C7] and _c7.present(8000, 8500) == [],
      "presença dos jogadores: cada trecho à vista com o jeito de sair (0 andou, 3 teleportou, sem número = quem "
      "grava mudou de mapa) e quem estava à vista num intervalo -> %s" % _sp7)

_ev7 = [(0, fr.spawn(MOB, "mob", 1002, "Poring")), (0, fr.spawn(MOB2, "mob", 1031, "Poporing"))]
for _i7, (_d7, _m7) in enumerate([(100, MOB), (300, MOB), (200, MOB2), (0, MOB), (400, MOB2)]):
    _ev7.append((1000 + 1000 * _i7, fr.cast(ME, _m7, 77, 200)))
    _ev7.append((1200 + 1000 * _i7, fr.skill_damage(ME, _m7, _d7, skill=77, hits=2)))
_ev7.append((1210, fr.skill_damage(ME, MOB2, 100, skill=77, hits=2)))      # o mesmo uso acertou dois alvos
_ev7.append((7000, fr.skill_damage(ME, MOB, 999, skill=78, hits=1)))       # outra habilidade: fica de fora
_c7 = combat_of(fr.build(ME, sorted(_ev7, key=lambda e: e[0]))[0])
_row7 = next(k for k in _c7.snapshot(session=True)["skills"] if k["key"] == ("", 77))
_w7 = rowinfo.SkillWatch(_c7, ("", 77), None)
_part7 = _w7.feed(None, budget=2)
_done7 = _w7.feed(None)
_l7 = rowinfo.skill_lines(_w7, _row7)
_w7b = rowinfo.SkillWatch(_c7, ("", 77), 3000)                              # a visão começa em 3 s: só os golpes de lá
_w7b.feed(None)
check((_part7, _done7) == (False, True)
      and (_w7.n, _w7.total, _w7.best, _w7.low, _w7.miss, _w7.uses, _w7.casts) == (6, 1100, 400, 100, 0, 5, 5)
      and _w7.targets + len(_w7._seen) == 6
      and _w7.top_target()[1] == 700 and (_w7b.n, _w7b.total) == (3, 600) and _w7.same(_c7, ("", 77), None)
      and not _w7.same(_c7, ("", 78), None) and 1 <= len(_l7) <= rowinfo.MAX_LINES
      and _row7["crits"] == 0 and _row7["active_ms"] > 0,
      "faixa da habilidade: soma aos poucos (em pedaços, sem repetir), só a habilidade e a visão pedidas; usos, "
      "erros, maior e menor golpe, alvo com mais dano -> n %d, total %d, usos %d, linhas %s"
      % (_w7.n, _w7.total, _w7.uses, [t for t, _k in _l7]))

_rows7 = [dict(label="r%d" % i, more=("xp", "k%d" % i)) for i in range(10)]
_f7a = ui_rowinfo.fit(_rows7, 8, ("xp", "k1"), 4)
_f7b = ui_rowinfo.fit(_rows7, 8, ("xp", "k9"), 4)
_f7c = ui_rowinfo.fit(_rows7, 8, ("xp", "k9"), 0)
_f7d = ui_rowinfo.fit(_rows7, 8, ("xp", "nao"), 4)
check([r["label"] for r in _f7a] == ["r0", "r1", "r2", "r3", "r4"] and _f7a[1].get("span") == 4
      and [r["label"] for r in _f7b] == ["r5", "r6", "r7", "r8", "r9"] and _f7b[-1].get("span") == 4
      and sum(r.get("span", 1) for r in _f7b) == 8 and _f7c == _rows7[:8] and _f7d == _rows7[:8]
      and "span" not in _rows7[9],
      "faixa aberta: a linha aberta ocupa 4 e fica inteira à vista (a do fim da lista empurra as primeiras para "
      "fora); sem espaço ou sem linha aberta, a lista de sempre -> %s / %s"
      % ([r["label"] for r in _f7a], [r["label"] for r in _f7b]))

_m7 = lambda text: 10 * len(text)                                       # cada letra com 10 de largura
_fl7 = ui_rowinfo.flow([("aaaa · bbbb · cccc", "fg"), ("dddd", "muted")], _m7, lambda i: 120 if i == 0 else 200)
_fl7b = ui_rowinfo.flow([("aaaa · bbbb", "fg"), ("cc", "muted"), ("dd", "muted"), ("ee", "muted")], _m7, lambda i: 60)
_fl7c = ui_rowinfo.flow([("uma frase bem longa que não cabe", "muted")], _m7, lambda i: 100, max_lines=2)
_fl7d = ui_rowinfo.flow([("cabe", "fg"), ("", "muted")], _m7, lambda i: 100)
check(_fl7 == [("aaaa · bbbb", "fg"), ("cccc", "fg"), ("dddd", "muted")]
      and _fl7b == [("aaaa", "fg"), ("cc", "muted"), ("dd", "muted"), ("ee", "muted")]
      and _fl7c == [("uma frase", "muted"), ("bem longa…", "muted")] and _fl7d == [("cabe", "fg")],
      "faixa aberta: o texto que não cabe desce para a linha de baixo (entre dois pedaços; numa frase, entre duas "
      "palavras) enquanto sobra linha; sem sobra, o fim de uma linha sai antes do começo da seguinte -> %s / %s / %s"
      % (_fl7, _fl7b, _fl7c))

_cfg7 = dict(dpsmeter_defaults) if "dpsmeter_defaults" in globals() else {}
_bad7 = []
for _k7 in ("xp_min", "xp_hour", "xp_total", "xp_eta", "kills", "level", "xp_party", "xp_quests", "quests_out",
            "xp_mvp", "quests_ready", "xp_next", "calib", "auto_gap", "quest:1", "outra"):
    _est7 = xpmod.party_est(_c7, _cfg7, xpmod.estimate(_c7, _cfg7, None), None)
    _got7 = rowinfo.xp_lines(_c7, _cfg7, _k7, None, _est7, live=False)
    if not (isinstance(_got7, tuple) and len(_got7) == 2 and len(_got7[0]) <= rowinfo.MAX_LINES
            and all(isinstance(t, str) and k in ("fg", "muted", "good", "bad") for t, k in _got7[0])):
        _bad7.append(_k7)
check(not _bad7, "faixa das linhas da XP: toda chave devolve até %d linhas (texto, tom) e os minutos do gráfico, "
      "mesmo numa gravação quase vazia -> com problema: %s" % (rowinfo.MAX_LINES, _bad7 or "nenhuma"))


def _rec7(key, mp, kills, drops, ms=0):
    return dict(rec=key, map=mp, kills=kills, mobs={"1002": kills}, items={"909": {"1002": drops}}, ms=ms)


_recs7 = [_rec7("a", "mapa_a", 2000, 20, 3600000), _rec7("b", "mapa_a", 2000, 20, 3600000),   # 1% · 20/h
          _rec7("c", "mapa_b", 1500, 30, 7200000),                                            # 2% · 15/h
          _rec7("d", "mapa_c", 900, 90, 600000),                                              # menos de mil abates
          _rec7("e", "mapa_d", 5000, 0, 3600000)]                                             # o item nunca caiu
_rows7, _mode7 = _dr7.by_map(_recs7, 909)
_rows7b, _mode7b = _dr7.by_map(_recs7 + [_rec7("f", "mapa_b", 500, 10)], 909)                 # um resumo sem o tempo
_rows7c, _m7c = _dr7.by_map(_recs7, 909, {"f": dict(dur=1800000, maps=[["mapa_b", 500]])}, "c",
                            ({"mapa_b": dict(kills=1200, mobs={1002: 1200},
                                             items={909: dict(by={1002: 60.0})})}, {"mapa_b": 3600000}))
_line7 = _dr7.best_map_line(_rows7, lambda m: {"mapa_a": "Mapa", "mapa_b": "Mapa"}.get(m))
_all7 = _dr7.maps_line(_rows7, _mode7)
check(_mode7 == "hour" and [(r["map"], r["kills"], round(r["per_hour"])) for r in _rows7]
      == [("mapa_a", 4000, 20), ("mapa_b", 1500, 15)]
      and _mode7b == "kill" and [r["map"] for r in _rows7b] == ["mapa_b", "mapa_a"]
      and [(r["map"], r["here"], round(r["per_hour"])) for r in _rows7c] == [("mapa_b", True, 60), ("mapa_a", False, 20)]
      and _dr7.best_map_line(_rows7c)[1] == "good" and _dr7.best_map_line([]) is None
      and _line7[1] == "fg" and "[mapa_a]" in _line7[0] and "mapa_a" in _all7 and "mapa_b" in _all7
      and _dr7.maps_line([], "hour") == "" and _dr7.pct(0.000996) == "0.10%" and _dr7.pct(0.0005) == "0.050%",
      "melhor mapa do item: só mapas com mil abates e o item; por hora quando todo resumo tem o tempo (senão pela "
      "taxa por abate); a gravação aberta entra com a contagem de agora; mapas de nome igual levam o código -> %s | %s"
      % (_line7[0], _all7))
check(_all7.endswith("mapa_a 20,0 · mapa_b 15,0") and _dr7.maps_line(_rows7b, _mode7b).endswith("mapa_b 2,00% · mapa_a 1,00%"),
      "melhores mapas na análise: por hora, só o número de cada mapa; sem o tempo de algum resumo, a taxa por abate "
      "-> %s" % _dr7.maps_line(_rows7b, _mode7b))

# --- 2.5.0-teste7: indícios de trapaça (beta) ------------------------------------------------------------------
import indicios as _ind  # noqa: E402
import tempfile as _tmp8  # noqa: E402

_A8, _B8, _C8, _D8, _M8a, _M8b = 3101, 3102, 3103, 3104, 50101, 50102
_ev8 = [(100, fr.spawn(_D8, "pc", 4252, "Dora", gid=9004)), (200, fr.spawn(_C8, "pc", 4253, "Caio", gid=9003)),
        (300, fr.spawn(_B8, "pc", 4254, "Bruna", gid=9002))]
# Aria: aparece e some por teleporte em menos de 0,8 s três vezes; na quarta fica 4 s e sai andando
for _t8, _d8, _how8 in ((1000, 300, 3), (3000, 200, 3), (5000, 700, 3), (8000, 4000, 0)):
    _ev8 += [(_t8, fr.spawn(_A8, "pc", 4255, "Aria", gid=9001)), (_t8 + _d8, fr.vanish(_A8, _how8))]
# Bruna: uma rajada de 15 poções a cada 50 ms, outra de 8 a cada 150 ms, e 20 Aloe Vera a cada 30 ms (fica de fora)
_ev8 += [(20000 + 50 * i, fr.item_use(_B8, 501, 99 - i)) for i in range(15)]
_ev8 += [(30000 + 150 * i, fr.item_use(_B8, 501, 80 - i)) for i in range(8)]
_ev8 += [(40000 + 30 * i, fr.item_use(_B8, 606, 50 - i)) for i in range(20)]
# Caio: leva o Windmill da Dora, senta e levanta 50 ms depois; na segunda vez levanta 2 s depois; um sentar por
# conta própria não é chance
_ev8 += [(50000, fr.skill_damage(_D8, _C8, 100, skill=_ind.WINDMILL, hits=1)), (50100, fr.auto_attack(_C8, 0, 0, action=2)),
         (50150, fr.auto_attack(_C8, 0, 0, action=3)),
         (60000, fr.skill_damage(_D8, _C8, 100, skill=_ind.WINDMILL, hits=1)), (60100, fr.auto_attack(_C8, 0, 0, action=2)),
         (62100, fr.auto_attack(_C8, 0, 0, action=3)),
         (70000, fr.auto_attack(_C8, 0, 0, action=2)), (70010, fr.auto_attack(_C8, 0, 0, action=3))]
# Dora: o primeiro golpe num monstro 100 ms depois de ele aparecer, e em outro 2 s depois
_ev8 += [(80000, fr.spawn(_M8a, "mob", 1002, "Poring")), (80100, fr.skill_damage(_D8, _M8a, 10, skill=77, hits=1)),
         (90000, fr.spawn(_M8b, "mob", 1031, "Poporing")), (92000, fr.skill_damage(_D8, _M8b, 10, skill=77, hits=1))]
# a Lex Aeterna 30 vezes seguidas: a Dora a cada 250 ms (bem abaixo da parede de 620 ms), a Bruna a cada 620 ms
_ev8 += [(100000 + 250 * i, fr.skill_use(_D8, _M8b, 78)) for i in range(30)]
_ev8 += [(110000 + 620 * i, fr.skill_use(_B8, _M8b, 78)) for i in range(30)]
_ev8.append((130000, fr.skill_damage(ME, _M8b, 1, skill=77, hits=1)))
_c8 = combat_of(fr.build(ME, sorted(_ev8, key=lambda e: e[0]))[0])
_evd8, _rates8 = _ind.evidence(_c8)
check(_evd8.get(_A8) == {"tele": [4, 3]} and _evd8.get(_B8) == {"pot": [2, 1], "w:78": [3, 0], "w:78+": [5, 0]}
      and _evd8.get(_C8) == {"stand": [2, 1]}
      and _evd8.get(_D8) == {"target": [2, 1], "w:78": [3, 3], "w:78+": [5, 5]}
      and ME not in _evd8 and _rates8 == {(_D8, 78): 250, (_B8, 78): 620},
      "indícios (beta): cada gravação dá as chances e os casos de cada personagem (teleporte em menos de 0,8 s depois "
      "de aparecer; rajada de poções acima do que o jogo deixa, sem o Aloe Vera; levantar na hora depois do Windmill; "
      "a mesma habilidade repetida abaixo da parede de animação, uma chance a cada 8 intervalos e o resto no troco, "
      "contados à parte por parede; o "
      "primeiro golpe num alvo que acabou de aparecer); quem grava fica de fora -> %s / %s" % (_evd8, _rates8))

_p8 = [round(_ind.posterior(n, k, "tele"), 4) for n, k in ((1, 1), (3, 3), (10, 10), (50, 30), (50, 15), (0, 0))]
check(_p8[0] < 0.1 and _p8[1] < 0.5 and _p8[2] >= 0.999 and _p8[3] >= 0.99 and _p8[4] < 0.001 and _p8[5] == 0.0
      and _ind.verdicts({"tele": [3, 3]}) == [] and _ind.verdicts({"tele": [9, 9]}) == []
      and [v[0] for v in _ind.verdicts({"tele": [10, 10], "pot": [6, 6], "heal": [6, 6], "target": [40, 2]})] == ["tele"]
      and _ind.verdicts({"tele": [200, 20]}) == [] and _ind.pct(0.99999) == "99.9%" and _ind.pct(0.954) == "95%"
      and _ind.text(_ind.verdicts({"tele": [10, 10]}), lambda s: s.replace(".", ","))
      == "Tela sempre (Bot) 99,9% (10 de 10)"
      and _ind.text(_ind.verdicts({"tele": [10, 10], "cure": [4, 3]})) == "Tela sempre (Bot) 99.9% · autopot (cura) "
      + _ind.pct(_ind.posterior(4, 3, "cure")),
      "indícios (beta): um caso só não aponta ninguém; a chance cresce com as chances somadas (10 em 10 dão 99,9%%, "
      "30 em 50 também; 15 em 50 não), nada aparece antes do mínimo de chances, e os dois sinais de autopot que um "
      "macro de teclado imita (ritmo e reação) são contados mas não apontam ninguém -> %s" % _p8)

_dir8 = _tmp8.mkdtemp()
_st8 = _ind.Store(os.path.join(_dir8, _ind.FILE))
_who8 = lambda aid: {_A8: (9001, 4255), _B8: (9002, 4254), _C8: (9003, 4253), _D8: (9004, 4252)}.get(aid)
_ok8 = [_st8.absorb("g1", _evd8, _rates8, _who8), _st8.absorb("g1", _evd8, _rates8, _who8)]   # a mesma: troca, não soma
_one8 = dict(_st8.counts(9001))
_st8.absorb("g2", {_A8: {"tele": [4, 4]}}, {}, _who8)
_st8.absorb("g3", {_A8: {"tele": [5, 4]}}, {}, _who8)
_three8 = dict(_st8.counts(9001))
_st8.absorb("g3", {_A8: {"tele": [9, 8]}}, {}, _who8)             # a sessão g3 seguiu: a parte dela é trocada
_grown8 = dict(_st8.counts(9001))
_view8 = _st8.view(9001, "g3", {"tele": [10, 9]})                  # a gravação aberta por cima, sem contar em dobro
_new8 = _st8.view(9001, "g9", {"tele": [1, 1]})
_st8.save()
_st8b = _ind.Store(os.path.join(_dir8, _ind.FILE))
for _i8 in range(_ind.OPEN_MAX + 1):                               # g1 deixa de ser uma das últimas: não soma de novo
    _st8b.absorb("h%d" % _i8, {_B8: {"pot": [1, 0]}}, {}, _who8)
_late8 = _st8b.absorb("g1", _evd8, _rates8, _who8)
_raw8 = open(os.path.join(_dir8, _ind.FILE), encoding="utf-8").read()
check(_ok8 == [True, True] and _one8 == {"tele": [4, 3]} and _three8 == {"tele": [13, 11]}
      and _grown8 == {"tele": [17, 15]} and _view8 == {"tele": [18, 16]} and _new8 == {"tele": [18, 16]}
      and _st8.marked(9001) and _st8.marked(9001)[0][0] == "tele" and not _st8.marked(9002) and not _st8.marked(123)
      and _st8b.counts(9001) == {"tele": [17, 15]} and _late8 is False and _st8b.counts(9002)["pot"] == [11, 1]
      and "Aria" not in _raw8 and "Bruna" not in _raw8 and _st8.base(78) == 620.0 and _st8.base(5282) == 615.0
      and _st8.base(_ind.CHAIN) == 805.0 and _st8.base(77) is None and _st8.base(5473) is None,
      "indícios (beta): o arquivo soma as gravações por personagem (a mesma de novo troca a parte dela; antiga, não "
      "soma mais), a gravação aberta entra por cima sem contar em dobro, e o arquivo não guarda nomes -> %s / %s / %s"
      % (_one8, _grown8, _view8))

# --- 2.5.0-teste8: indícios (beta): bot e macro de caça, a reação do autopot e a regra dos 5 por segundo --------------
_A9, _B9, _C9, _D9, _M9 = 3201, 3202, 3203, 3204, 50201
_opt9 = lambda aid, hs: struct.pack("<HIHHIB", rrf.P_OPTION, aid, 0, hs, 0, 0)                 # noqa: E731
_gone9 = lambda map_id: struct.pack("<HI", rrf.P_ITEM_GONE, map_id)                             # noqa: E731
_ev9 = [(500, fr.spawn(_M9, "mob", 1002, "Poring")), (610, fr.spawn(_C9, "pc", 4253, "Caio", gid=9103)),
        (620, fr.spawn(_D9, "pc", 4252, "Dora", gid=9104))]
# Aria caça em roteiro: aparece, bate (cada vez depois de um tempo diferente) e some sempre 700 ms depois do golpe; na
# sétima vez demora 1,5 s para sair; e numa oitava some 300 ms depois de aparecer, já tendo batido (fuga ao ser vista)
for _i9 in range(7):
    _t9, _f9 = 2000 + 3000 * _i9, 150 + 130 * _i9
    _ev9 += [(_t9, fr.spawn(_A9, "pc", 4255, "Aria", gid=9101)),
             (_t9 + _f9, fr.skill_damage(_A9, _M9, 10, skill=2001 + _i9 % 2, hits=1)),
             (_t9 + _f9 + (1500 if _i9 == 6 else 700), fr.vanish(_A9, 3))]
_ev9 += [(25000, fr.spawn(_A9, "pc", 4255, "Aria", gid=9101)), (25100, fr.skill_damage(_A9, _M9, 10, skill=2001, hits=1)),
         (25300, fr.vanish(_A9, 3))]
# Bruna some por teleporte sem fazer nada (da segunda vez usando só a habilidade Teleporte, que não é "fazer algo")
_ev9 += [(600, fr.spawn(_B9, "pc", 4254, "Bruna", gid=9102)), (900, fr.vanish(_B9, 3)),
         (30000, fr.spawn(_B9, "pc", 4254, "Bruna", gid=9102)), (30100, fr.skill_use(_B9, _B9, 26)),
         (30400, fr.vanish(_B9, 3)), (40000, fr.spawn(_B9, "pc", 4254, "Bruna", gid=9102))]
# Caio pega um item 110 ms depois de cair, e outro 2 s depois
_ev9 += [(50000, item_fall(920001, 909, 100, 100)), (50100, pick_action(_C9, 920001)), (50110, _gone9(920001)),
         (52000, item_fall(920002, 909, 101, 100)), (54000, pick_action(_C9, 920002)), (54010, _gone9(920002))]
# Dora leva um golpe isolado e usa a poção 80 ms depois; outro, 900 ms depois; dois golpes colados não são chance
_ev9 += [(60000, fr.auto_attack(_M9, _D9, 500)), (60080, fr.item_use(_D9, 501, 50)),
         (65000, fr.auto_attack(_M9, _D9, 500)), (65900, fr.item_use(_D9, 501, 49)),
         (70000, fr.auto_attack(_M9, _D9, 500)), (70200, fr.auto_attack(_M9, _D9, 500)),
         (70300, fr.item_use(_D9, 501, 48))]
# Bruna fica envenenada e usa a Poção Verde 100 ms depois; amaldiçoada, a Panaceia vem 1,5 s depois
_ev9 += [(80000, _opt9(_B9, 0x01)), (80100, fr.item_use(_B9, 506, 9)), (80500, _opt9(_B9, 0)),
         (85000, _opt9(_B9, 0x02)), (86500, fr.item_use(_B9, 525, 4))]
# a mesma habilidade 12 vezes seguidas: o Caio a cada 150 ms (6,7 por segundo), a Dora a cada 300 ms; e a Bruna, a
# cada 100 ms, uma habilidade em que a regra dos 5 por segundo ainda não vale
_ev9 += [(90000 + 150 * i, fr.skill_damage(_C9, _M9, 10, skill=5473, hits=1)) for i in range(12)]
_ev9 += [(100000 + 300 * i, fr.skill_damage(_D9, _M9, 10, skill=5473, hits=1)) for i in range(12)]
_ev9 += [(110000 + 100 * i, fr.skill_damage(_B9, _M9, 10, skill=77, hits=1)) for i in range(12)]
# o dano de uma área (id secundário, "Florescer (ataque)") a cada 100 ms não é uso: são os pulsos dela
_ev9 += [(115000 + 100 * i, fr.skill_damage(_D9, _M9, 10, skill=5223, hits=1)) for i in range(12)]
_ev9 += [(117000 + 100 * i, fr.skill_use(_D9, _D9, 5223)) for i in range(12)]       # ...nem quando vem sem dano
_ev9.append((120000, fr.skill_damage(ME, _M9, 1, skill=77, hits=1)))
_c9 = combat_of(fr.build(ME, sorted(_ev9, key=lambda e: e[0]))[0])
_evd9 = _ind.evidence(_c9)[0]
_all9 = _ind.evidence(_c9, None, lambda skill: True)[0]
check(_evd9.get(_A9) == {"tele": [8, 1], "hunt": [8, 6]} and _evd9.get(_B9) == {"tele": [2, 2], "cure": [2, 1]}
      and _evd9.get(_C9) == {"loot": [2, 1], "delay": [1, 1]} and _evd9.get(_D9) == {"heal": [2, 1], "delay": [1, 0]}
      and _all9.get(_B9) == {"tele": [2, 2], "cure": [2, 1], "delay": [1, 1]} and ME not in _evd9
      and _all9.get(_D9) == {"heal": [2, 1], "delay": [1, 0]} and _ind.secondary(5223) and not _ind.secondary(5473)
      and list(_c9.health) == [(80000, _B9, 1), (85000, _B9, 2)],
      "indícios (beta): quem bate e sai teleportando sempre no mesmo tempo depois do último golpe entra no roteiro do "
      "bot de caça (não importa quando nem com que habilidade bateu); sumir por teleporte em menos de 0,8 s depois de "
      "aparecer é fuga, tenha batido ou não; o item pego em menos de 0,3 s; a poção em menos de 0,15 s depois de um "
      "golpe isolado; o item de "
      "cura em menos de 0,2 s depois do estado negativo; e a mesma habilidade a 5 ou mais por segundo, uma chance por "
      "gravação e só na habilidade em que a regra vale (o dano em pulsos de uma área não é uso) -> %s / %s"
      % (_evd9, list(_c9.health)))

_seen9 = _ind.presence(_c9)
_who9 = lambda aid: {_A9: (9101, 4255), _B9: (9102, 4254), _C9: (9103, 4253), _D9: (9104, 4252)}.get(aid)   # noqa: E731
_st9 = _ind.Store(os.path.join(_tmp8.mkdtemp(), _ind.FILE))
for _i9 in range(5):
    _st9.absorb("p%d" % _i9, {}, {}, _who9, seen=_seen9, day="2026-12-%02d" % (_i9 + 1))
_st9.absorb("p4", {}, {}, _who9, seen=_seen9, day="2026-12-05")           # a mesma de novo não conta outra vez
_st9b = _ind.Store(os.path.join(_tmp8.mkdtemp(), _ind.FILE))
for _k9 in ("q1", "q2"):
    _st9b.absorb(_k9, {}, {}, _who9, seen=_seen9, day="2026-12-01")       # duas gravações no mesmo dia: um dia só
_st9b.absorb("q3", {}, {(i, 77): 300 + 10 * i for i in range(1, 6)}, lambda aid: (aid, 4252))
_st9b.absorb("q4", {}, {(i, 83): (100 if i < 3 else 300) for i in range(1, 6)}, lambda aid: (aid, 4252))
check(sorted(_seen9) == [_A9, _B9, _C9, _D9] and _seen9[_A9] == ["prt_fild08"]
      and _st9.maps(9101) == {"prt_fild08": [5, 5, "2026-12-05"]} and _st9.boost(9101) and not _st9.boost(555)
      and _st9b.maps(9101) == {"prt_fild08": [2, 1, "2026-12-01"]} and not _st9b.boost(9101)
      and _ind.verdicts({"tele": [12, 8]}) == [] and [v[0] for v in _ind.verdicts({"tele": [12, 8]}, True)] == ["tele"]
      and _ind.verdicts({"pot": [5, 3]}, True) == _ind.verdicts({"pot": [5, 3]})
      and _st9b.fast_ok(5473) and _st9b.fast_ok(77) and not _st9b.fast_ok(83) and not _st9b.fast_ok(999),
      "indícios (beta): o arquivo conta em quantas gravações e dias cada personagem foi visto em cada mapa de caça; "
      "com 5 dias no mesmo mapa os sinais de bot (e só eles) partem de mais alto, e a presença sozinha não aponta "
      "ninguém; a regra dos 5 por segundo só vale na habilidade já medida em 5 personagens em que menos de um terço "
      "chega a esse ritmo -> %s / %s" % (_seen9, _st9.maps(9101)))

# --- 2.5.0-teste9: o no-delay pelas paredes de animação (Lex Aeterna, Benedictum, a cadeia do Estigma) ----------------
import types as _ty11  # noqa: E402
import ui_indicios as _uind  # noqa: E402

_A11, _B11, _M11 = 3301, 3302, 50301
_ev11 = [(100, fr.spawn(_M11, "mob", 1002, "Poring")), (200, fr.spawn(_A11, "pc", 4262, "Aria", gid=9201)),
         (300, fr.spawn(_B11, "pc", 4262, "Bruna", gid=9202))]
# a cadeia do Inquisidor 25 vezes: da Aria o Toque Intercessor sai 300 ms depois do Estigma; da Bruna, 820 ms depois
for _i11 in range(25):
    _ev11 += [(10000 + 2000 * _i11, fr.skill_damage(_A11, _M11, 10, skill=5245, hits=1)),
              (10300 + 2000 * _i11, fr.skill_damage(_A11, _M11, 10, skill=5250, hits=1)),
              (70000 + 2000 * _i11, fr.skill_damage(_B11, _M11, 10, skill=5245, hits=1)),
              (70820 + 2000 * _i11, fr.skill_damage(_B11, _M11, 10, skill=5250, hits=1))]
# quem grava repete a Lex Aeterna 25 vezes a cada 250 ms
_ev11 += [(130000 + 250 * i, fr.skill_use(ME, _M11, 78)) for i in range(25)]
_ev11.append((140000, fr.skill_damage(ME, _M11, 1, skill=77, hits=1)))
_c11 = combat_of(fr.build(ME, sorted(_ev11, key=lambda e: e[0]))[0])
_why11 = []
_evd11, _rates11 = _ind.evidence(_c11, None, None, _why11)
_own11 = _ind.evidence(_c11, own=True)[0]
_del11 = lambda ev, aid: {k: v for k, v in (ev.get(aid) or {}).items()   # noqa: E731
                          if k == "delay" or k.startswith(_ind.WALL_SIG)}
_w11k = _ind.WALL_SIG + _ind.CHAIN
check(_del11(_evd11, _A11) == {_w11k: [3, 3], _w11k + "+": [1, 1]}
      and _del11(_evd11, _B11) == {_w11k: [3, 0], _w11k + "+": [1, 0]} and ME not in _evd11
      and _rates11.get((_A11, _ind.CHAIN)) == 300 and _rates11.get((_B11, _ind.CHAIN)) == 820
      and _rates11.get((_A11, 5245)) == 2000 and not any(k[0] == ME for k in _rates11)
      and [w[:5] for w in _why11] == [(_A11, _ind.CHAIN, 805.0, 8, 8)] * 3
      and _own11.get(ME) == {"w:78": [3, 3]} and _del11(_own11, _A11) == _del11(_evd11, _A11)
      and [v[0] for v in _ind.verdicts(_own11[ME])] == ["delay"] and _ind.verdicts(_del11(_evd11, _B11)) == [],
      "no-delay pela cadeia do Inquisidor: do Estigma à próxima da cadeia em menos de 60%% da espera fixa é rápido "
      "demais; cada 8 intervalos são uma chance (um caso com 3 deles rápidos) e o que sobra vai no troco; quem grava "
      "só entra quando pedido, e só no no-delay -> %s / %s / %s" % (_evd11, _own11.get(ME), _why11))

_R11 = _ind.WALL_SIG + "78+"
_f11 = [_ind.fold(x) for x in ({"delay": [1, 0], _R11: [17, 16]}, {_R11: [7, 7]}, {"tele": [3, 1]}, None,
                               {_R11: [24, 3]}, {_R11: [5, 5], _ind.WALL_SIG + "233+": [5, 5]},
                               {"w:78": [2, 2], _w11k: [3, 3], "delay": [1, 1]})]
_f11b = _ind.fold({"w:78": [2, 2], _w11k: [3, 3], _w11k + "+": [9, 9], "delay": [1, 1]}, lambda k: k != _ind.CHAIN)
check(_f11[0] == {"delay": [3, 2]} and _f11[1] == {} and _f11[2] == {"tele": [3, 1]} and _f11[3] == {}
      and _f11[4] == {"delay": [3, 0]} and _f11[5] == {} and _f11[6] == {"delay": [6, 6]} and _f11b == {"delay": [3, 3]}
      and [v[0] for v in _ind.verdicts({_R11: [24, 24]})] == ["delay"] and _ind.verdicts({_R11: [24, 3]}) == []
      and _ind.verdicts({_R11: [16, 16]}) == [] and [v[0] for v in _ind.verdicts({_w11k: [3, 3]})] == ["delay"]
      and _ind.verdicts({_w11k: [3, 3]}, ok=lambda k: k != _ind.CHAIN) == []
      and _ind.merge({_R11: [5, 5]}, {_R11: [4, 3], "delay": [1, 1]}) == {_R11: [9, 8], "delay": [1, 1]},
      "no-delay: cada parede conta à parte; o troco de várias gravações soma, e cada 8 intervalos dele viram uma "
      "chance (casos quando 30%% do troco foi rápido demais), sem misturar o troco de duas paredes; com 3 chances o "
      "indício aparece; e o que foi contado por uma parede que deixou de valer não soma -> %s / %s" % (_f11, _f11b))

_w11 = [_ind.wall([], 620.0), _ind.wall([600] * 20), _ind.wall([250] * 8, 620.0),
        _ind.wall([100, 300, 500, 700, 900, 1100, 1300, 1500], 620.0),
        _ind.wall([200, 210, 220, 230, 300, 320, 340, 900], 620.0), _ind.wall([250] * 7, 620.0)]
_st11b = _ind.Store(os.path.join(_tmp8.mkdtemp(), _ind.FILE))
_st11b.absorb("w1", {}, dict([((i, 99999), 600 + 5 * i) for i in range(1, 9)] + [((i, 2041), 418) for i in range(1, 9)]
                             + [((i, 78), 250) for i in range(1, 9)] + [((i, 233), 250) for i in range(1, 8)]),
              lambda aid: (aid, 4252))
check(_w11 == [620.0, None, None, 620.0, None, 620.0]
      and _st11b.base(99999) is None and _st11b.base(2041) is None and _st11b.base(78) is None
      and _st11b.base(233) == 615.0 and _st11b.base(_ind.CHAIN) == 805.0 and _st11b.base(5282) == 615.0,
      "no-delay: só há parede nas habilidades medidas no estudo (a parede não é aprendida sozinha: a Clementia a "
      "0,42 s em 8 personagens não vira parede); a medida deixa de valer quando 8 personagens foram medidos e três "
      "quartos deles passam abaixo do limite -> %s" % _w11)

# a parede olha os últimos 12 medidos e, desmentida, leva junto o que já tinha contado (o jogo mudou: o kRO trocou a
# animação fixa do Estigma pela de ataque)
_st11c = _ind.Store(os.path.join(_tmp8.mkdtemp(), _ind.FILE))
_st11c.absorb("x1", {9: {_w11k: [3, 3], "w:78": [3, 3]}}, {(i, _ind.CHAIN): 820 for i in range(1, 9)},
              lambda aid: (aid, 4262))
_wc11 = [_st11c.base(_ind.CHAIN), [v[:1] + v[2:] for v in _st11c.marked(9)]]
_st11c.absorb("x2", {}, {(i, _ind.CHAIN): 300 for i in range(11, 19)}, lambda aid: (aid, 4262))
_wc11 += [_st11c.base(_ind.CHAIN), [v[:1] + v[2:] for v in _st11c.marked(9)]]
_st11c.absorb("x3", {}, {(19, _ind.CHAIN): 300}, lambda aid: (aid, 4262))
_wc11 += [_st11c.base(_ind.CHAIN), [v[:1] + v[2:] for v in _st11c.marked(9)], len(_st11c.data["wall"][_ind.CHAIN]),
          [v[:1] + v[2:] for v in _st11c.listing()[0][1]], _st11c.base(78)]
check(_wc11 == [805.0, [("delay", 6, 6)], 805.0, [("delay", 6, 6)], None, [("delay", 3, 3)], _ind.WALL_KEEP,
                [("delay", 3, 3)], 620.0],
      "no-delay: a parede vale enquanto menos de três quartos dos últimos 12 medidos passam abaixo do limite (8 lentos "
      "e depois 8 rápidos: ainda vale; com o nono rápido, não); quando deixa de valer, o que ela contou some de todos, "
      "também o de antes, e as outras paredes seguem -> %s" % _wc11)

_st11 = _ind.Store(os.path.join(_tmp8.mkdtemp(), _ind.FILE))
_err11 = []
_app11 = _ty11.SimpleNamespace(cfg={"cheat_beta": True}, _cheat_live=None, cheat_store=lambda: _st11,
                               cheat_seen=set(), log_error=lambda *a: _err11.append(a))
_me11 = _uind.of(_app11, _c11, ME)
_aria11 = _uind.of(_app11, _c11, _A11)
_uind.add(_app11, _c11)
_me11b = _uind.of(_app11, _c11, ME)
_app11.cfg["cheat_beta"] = False
_off11 = _uind.of(_app11, _c11, ME)
check(not _err11 and [v[0] for v in _me11] == ["delay"] and _me11[0][2:] == (3, 3)
      and [v[0] for v in _aria11] == ["delay"] and _uind.of(_app11, _c11, _B11) == [] and _off11 == []
      and [v[0] for v in _me11b] == ["delay"] and _uind.mark(_app11, _c11, ME) == ""
      and sorted(_st11.data["chars"]) == ["9201", "9202"]
      and _st11.counts(9201) == {_w11k: [3, 3], _w11k + "+": [1, 1]}
      and "78" not in _st11.data["base"] and sorted(_st11.data["base"]["5245>"]) == ["9201", "9202"]
      and sorted(x[0] for x in _st11.data["wall"]["5245>"]) == ["9201", "9202"] and "78" not in _st11.data["wall"],
      "no-delay de quem grava: aparece na faixa dele pela gravação aberta, e nada dele vai para o arquivo (nem as "
      "contagens, nem o ritmo) -> %s / %s / %s" % (_me11, sorted(_st11.data["chars"]), _err11))

# --- 2.5.0-teste10: bot de caça x macro em loop, e a cadeia do Estigma sem os falsos positivos ------------------------
_A12, _B12, _C12, _D12, _E12, _F12, _G12, _M12 = 3401, 3402, 3403, 3404, 3405, 3406, 3407, 50401
_ev12 = [(500, fr.spawn(_M12, "mob", 1002, "Poring"))]
# Aria roda um macro em loop: aparece, usa duas habilidades em si mesma e sai 550 ms depois da última, com ou sem
# monstro; numa das vezes usa a Ganância (o item que some junto não foi pego um a um) e na última demora 1,5 s
for _i12 in range(6):
    _t12 = 2000 + 5000 * _i12
    _ev12 += [(_t12, fr.spawn(_A12, "pc", 4257, "Aria", gid=9301)), (_t12 + 400, fr.skill_use(_A12, _A12, 5471)),
              (_t12 + 2200, fr.skill_use(_A12, _A12, 425)), (_t12 + (3700 if _i12 == 5 else 2750), fr.vanish(_A12, 3))]
_ev12 += [(7900, item_fall(930001, 909, 100, 100)), (8000, fr.skill_use(_A12, _A12, 1013)),
          (8050, pick_action(_A12, 930001)), (8060, _gone9(930001))]
# Bruna é bot de caça: aparece, bate de ataque básico num monstro (cada vez depois de um tempo diferente) e sai sempre
# 700 ms depois; numa sétima visita só usa uma habilidade em si mesma (às cegas) e sai no mesmo relógio
for _i12 in range(6):
    _t12 = 40000 + 4000 * _i12
    _ev12 += [(_t12, fr.spawn(_B12, "pc", 4255, "Bruna", gid=9302)),
              (_t12 + 900 + 150 * _i12, fr.auto_attack(_B12, _M12, 50)),
              (_t12 + 1600 + 150 * _i12, fr.vanish(_B12, 3))]
_ev12 += [(70000, fr.spawn(_B12, "pc", 4255, "Bruna", gid=9302)), (71000, fr.skill_use(_B12, _B12, 34)),
          (71700, fr.vanish(_B12, 3))]
# Caio joga de teleporte segurando uma tecla: também age às cegas, mas sai cada vez depois de um tempo diferente
for _i12, _x12 in enumerate((300, 900, 1500, 2400, 4000)):
    _t12 = 80000 + 6000 * _i12
    _ev12 += [(_t12, fr.spawn(_C12, "pc", 4257, "Caio", gid=9303)), (_t12 + 500, fr.skill_use(_C12, _C12, 5473)),
              (_t12 + 500 + _x12, fr.vanish(_C12, 3))]
# Dora sai sempre no mesmo relógio, mas numa das visitas pegou um item um a um (mirou em algo): essa não é do macro, e
# com menos de 6 visitas não há roteiro de bot
for _i12 in range(4):
    _t12 = 120000 + 5000 * _i12
    _ev12 += [(_t12, fr.spawn(_D12, "pc", 4257, "Dora", gid=9304)), (_t12 + 600, fr.skill_use(_D12, _D12, 5473)),
              (_t12 + 1100, fr.vanish(_D12, 3))]
_ev12 += [(120100, item_fall(930002, 909, 101, 100)), (120900, pick_action(_D12, 930002)), (120910, _gone9(930002))]
# três Inquisidores. Elis usa a rotação de caça: a Técnica da Mão Explosiva 250 ms antes de cada Estigma e o Toque
# Intercessor 300 ms depois (a Técnica corta a espera: não é no-delay). Gil vai do Estigma à Palma Fervorosa em 850 ms
# e a Fogueira do conjunto sai sozinha 20 ms depois da Palma: o intervalo medido é até a Palma. Fabi aparece e 100 ms
# depois já usa o Estigma, com o Toque 300 ms depois (a Técnica pode ter sido usada fora da tela)
_ev12 += [(200000, fr.spawn(_E12, "pc", 4262, "Elis", gid=9305)), (200001, fr.spawn(_G12, "pc", 4262, "Gil", gid=9307))]
for _i12 in range(12):
    _t12 = 210000 + 3000 * _i12
    _ev12 += [(_t12, fr.skill_damage(_E12, _M12, 10, skill=5244, hits=1)),
              (_t12 + 250, fr.skill_damage(_E12, _M12, 10, skill=5245, hits=1)),
              (_t12 + 550, fr.skill_damage(_E12, _M12, 10, skill=5250, hits=1)),
              (_t12 + 1000, fr.skill_damage(_G12, _M12, 10, skill=5245, hits=1)),
              (_t12 + 1850, fr.skill_damage(_G12, _M12, 10, skill=5248, hits=1)),
              (_t12 + 1870, fr.skill_damage(_G12, _M12, 10, skill=5252, hits=1))]
for _i12 in range(12):
    _t12 = 260000 + 3000 * _i12
    _ev12 += [(_t12, fr.spawn(_F12, "pc", 4262, "Fabi", gid=9306)),
              (_t12 + 100, fr.skill_damage(_F12, _M12, 10, skill=5245, hits=1)),
              (_t12 + 400, fr.skill_damage(_F12, _M12, 10, skill=5250, hits=1)), (_t12 + 2000, fr.vanish(_F12, 0))]
# Hugo e Iris saem sempre no mesmo relógio e a área deles às vezes acerta um monstro sem mirar. Hugo acerta em 5 de 6
# visitas (é bot de caça: só uma foi às cegas); Iris em 3 de 6 (metade às cegas: é o roteiro do macro acertando por
# acaso, e as visitas com acerto não contam para nenhum dos dois)
_H12, _I12 = 3408, 3409
for _i12 in range(6):
    _t12 = 310000 + 4000 * _i12
    _ev12 += [(_t12, fr.spawn(_H12, "pc", 4257, "Hugo", gid=9308)), (_t12 + 100, fr.spawn(_I12, "pc", 4257, "Iris", gid=9309)),
              (_t12 + 500, fr.skill_damage(_H12, _M12, 10, skill=5473, hits=1) if _i12 else fr.skill_use(_H12, _H12, 5473)),
              (_t12 + 600, fr.skill_damage(_I12, _M12, 10, skill=5473, hits=1) if _i12 % 2 else fr.skill_use(_I12, _I12, 5473)),
              (_t12 + 1100, fr.vanish(_H12, 3)), (_t12 + 1200, fr.vanish(_I12, 3))]
_ev12.append((340000, fr.skill_damage(ME, _M12, 1, skill=77, hits=1)))
_c12 = combat_of(fr.build(ME, sorted(_ev12, key=lambda e: e[0]))[0])
_evd12, _rates12 = _ind.evidence(_c12)
check(_evd12.get(_A12) == {"tele": [6, 0], "macro": [6, 5], "loot": [1, 1]}
      and _evd12.get(_B12) == {"tele": [7, 0], "hunt": [6, 6], "macro": [1, 1]}
      and _evd12.get(_C12) == {"tele": [5, 0], "macro": [5, 0]}
      and _evd12.get(_D12) == {"tele": [4, 0], "macro": [3, 3], "loot": [1, 0]}
      and [v[0] for v in _ind.verdicts(_evd12[_A12])] == ["macro"]
      and _ind.text(_ind.verdicts(_evd12[_A12])).startswith("macro em loop 99") and _ind.label("hunt") == "Bot"
      and _ind.label("tele") == "Tela sempre (Bot)" and _ind.text(_ind.verdicts({"hunt": [12, 12]})) == "Bot 99.9% (12 de 12)"
      and _ind.verdicts(_evd12[_B12]) == [] and _ind.verdicts(_evd12[_C12]) == [] and _ind.verdicts(_evd12[_D12]) == []
      and [v[0] for v in _ind.verdicts({"hunt": [12, 12], "macro": [2, 2]})] == ["hunt"]
      and {k: v for k, v in _evd12.get(_H12).items() if k != "tele"} == {"hunt": [5, 5], "macro": [1, 1]}
      and {k: v for k, v in _evd12.get(_I12).items() if k != "tele"} == {"macro": [3, 3]}
      and "hunt" in _ind.BOOSTED and "macro" in _ind.BOOSTED and "loop" not in _ind.SIG,
      "indícios (beta): macro em loop = a visita às cegas (agiu sem alvo, não acertou nada, item só com a Ganância) "
      "que acaba em teleporte no mesmo instante das outras; quem age às cegas mas sai cada vez num tempo diferente "
      "não é caso; a visita em que ele mirou em algo (ataque básico, item pego um a um) é do bot de caça, que precisa "
      "de 6 visitas na gravação; a visita em que a área acertou algo sem mirar também é do bot, a não ser que um "
      "terço das visitas seja às cegas -> %s" % {k: _evd12.get(k) for k in (_A12, _B12, _C12, _D12, _H12, _I12)})
check(_E12 not in _evd12 and (_E12, _ind.CHAIN) not in _rates12
      and _evd12.get(_G12) == {_w11k: [1, 0], _w11k + "+": [4, 0]} and _rates12.get((_G12, _ind.CHAIN)) == 850
      and _evd12.get(_F12) == {"tele": [12, 0]} and (_F12, _ind.CHAIN) not in _rates12
      and 5248 in _ind.CHAIN_TO,
      "no-delay pela cadeia do Inquisidor: o Estigma com a Técnica da Mão Explosiva (ou outra habilidade de fora da "
      "cadeia) nos 2 s de antes não conta, porque ela corta a espera sem trapaça; nem o de quem acabou de aparecer; "
      "e com a Palma Fervorosa na cadeia a Fogueira que o conjunto solta sozinha não encurta o intervalo -> %s / %s"
      % ({k: _evd12.get(k) for k in (_E12, _F12, _G12)}, {k: v for k, v in _rates12.items() if k[1] == _ind.CHAIN}))

# --- 2.5.0-teste8: as faixas da XP por minuto, por hora, do próximo nível e dos abates --------------------------------
import types as _ty10  # noqa: E402

_fk10 = _ty10.SimpleNamespace(me=1, act_t=[1000, 1500, 2000, 20000, 20100], pos_t={1: [5000, 30000]},
                              pos_ev={1: [(5000, 10, 10, 20, 10), (30000, 20, 10, 20, 10)]}, speed={1: 200},
                              death_log=[(40000, 1), (41000, 2)])
_sp10 = rowinfo.time_split(_fk10, 0, 60000)
_sp10b = rowinfo.time_split(_fk10, 1200, 6000)
check(_sp10 == dict(fight=2100, walk=2000, dead=20000, idle=35900) and _sp10b == dict(fight=1300, walk=1000, dead=0, idle=2500)
      and rowinfo.time_split(_fk10, 5, 5) == dict(fight=0, walk=0, dead=0, idle=0)
      and [b[0] for b in rowinfo.bands(_sp10)] == ["fight", "walk", "idle", "dead"]
      and [b[0] for b in rowinfo.bands(_sp10b)] == ["fight", "walk", "idle"]
      and rowinfo._minus([[0, 10], [20, 30]], [[5, 22], [25, 26]]) == [[0, 5], [22, 25], [26, 30]]
      and rowinfo._merge([[5, 9], [0, 6], [20, 20], [9, 12]]) == [[0, 12]],
      "onde foi o tempo: batendo (ações a menos de 3 s uma da outra, mais 0,5 s), andando sem bater, morto (da morte "
      "até voltar a agir) e o resto parado; as quatro partes somam o trecho e só o trecho pedido entra -> %s / %s"
      % (_sp10, _sp10b))

_solo10 = [i * 3000 for i in range(25)]
_wave10 = [i * 3000 + j * 100 for i in range(10) for j in range(3)]
_why10 = rowinfo.slow(None, dict(fight=30, walk=10, dead=10, idle=50), _solo10)
_why10b = rowinfo.slow(None, dict(fight=90, walk=5, dead=0, idle=5), _wave10)
_why10c = rowinfo.slow(None, dict(fight=50, walk=30, dead=0, idle=10), _wave10)
_jk10 = [rowinfo.kill_joke(v, job=4256, job_name="Cardeal") for v in (1.7, 19.9, 20, 39.9, 40, 59.9, 60, 79.9, 80, 300)]
_jg10 = [rowinfo.kill_joke(v, True, 4256, "Cardeal") for v in (1.7, 9.9, 10, 19.9, 20, 29.9, 30, 49.9, 50, 300)]
check(rowinfo.waves([0, 100, 300, 5000, 9000, 9500]) == (3, 1) and rowinfo.waves([]) == (0, 0)
      and rowinfo.waves(_solo10) == (25, 25) and rowinfo.waves(_wave10) == (10, 0)
      and _why10 == ("O que segura o ritmo: 50% do tempo parado · 10% do tempo morto · 100% dos abates de um monstro "
                     "por vez", "bad")
      and _why10b == ("Ritmo cheio: 90% do tempo batendo", "good") and _why10c is None
      and rowinfo.slow(None, dict(fight=0, walk=0, dead=0, idle=0), []) is None
      and _jk10[0] == _jk10[1] == ("Tá tentando procar milagre de Cardeal LOL?", "bad")
      and _jk10[2] == _jk10[3] and _jk10[4] == _jk10[5] and _jk10[6] == _jk10[7] and _jk10[8] == _jk10[9]
      and [t for t, _k in _jk10[2::2]] == ["Farmando fofo, fofinho.", "Ainda não impressiona, mas aceitável.",
                                           "Corre Forrest, corre.", "Tá, mas e as namoradinhas?"]
      and _jk10[8][1] == "good"
      and [t for t, _k in _jg10[::2]] == ["Vão te chutar do grupo.", "Ritmo de passeio: coitado do seu grupo.",
                                          "Ok. O papo tá bom pelo menos?", "Salvando a XP do grupo.",
                                          "Se você sair o Cardeal chora."]
      and all(_jg10[i] == _jg10[i + 1] for i in range(0, 10, 2))
      and rowinfo.kill_joke(5, True, 4256, "Cardeal", turn=1) == _jk10[0]
      and rowinfo.kill_joke(5, True, 4302, "Mestre Celestial", turn=1) == ("Vão te chutar do grupo.", "bad")
      and rowinfo.kill_joke(5, False, 4302, "Mestre Celestial") == ("Poderia ser pior, só que não.", "bad")
      == rowinfo.kill_joke(19.9, False, 4239, "Mestre Estelar")
      and rowinfo.kill_joke(25, False, 4302, "Mestre Celestial") == _jk10[2]
      and rowinfo.kill_joke(1.6, False, 4256, "Cardeal") is None and rowinfo.kill_joke(1.6, True, 4256, "Cardeal") is None
      and rowinfo.kill_joke(None) is None
      and rowinfo.in_group(_p58, 0, _p58.now) is True and rowinfo.in_group(_p58, 0, 0) is False
      and rowinfo.in_group(type("SemGrupo", (), {})(), 0, 600000) is False,
      "faixas: os abates em levas (os que caem a menos de 0,6 s um do outro), o que segura o ritmo (parado 20%%, "
      "andando 35%%, morto 5%%, metade dos abates um por vez) e o comentário dos abates (os textos do usuário de "
      "2026-12-20): solo em 20, 40, 60 e 80 por minuto, em grupo em 10, 20, 30 e 50; a frase do milagre leva o nome "
      "da classe e, em grupo abaixo de 10, reveza com a do grupo; nas classes do Milagre entra 'Poderia ser pior' "
      "(solo) ou só as do grupo; abaixo de 100 abates por hora, nenhum comentário; em grupo = a divisão igual com outro "
      "membro no mapa em metade da visão -> %s / %s / %s"
      % (_why10, [t for t, _k in _jk10[::2]], [t for t, _k in _jg10[::2]]))

import sprites as _spr12
check(_spr12.cloth_pal(_spr12.DORAM, "summoner", "남", 2) == "data\\palette\\도람족\\body\\묘족_남_2.pal"
      and _spr12.cloth_pal(_spr12.DORAM, "spirit_handler", "여", 3) == "data\\palette\\도람족\\body\\spirit_handler_여_3.pal"
      and _spr12.cloth_pal(_spr12.HUMAN, "초보자", "남", 1) == "data\\palette\\몸\\초보자_남_1.pal"
      and _spr12.hair_pal(_spr12.DORAM, 4, "여", 5) == "data\\palette\\도람족\\머리\\머리4_여_5.pal"
      and _spr12.hair_pal(_spr12.HUMAN, 4, "여", 5) == "data\\palette\\머리\\머리4_여_5.pal",
      "desenho do personagem: as cores de cabelo e de roupa do Doram saem da pasta dele (a de roupa do Invocador com "
      "o nome próprio); as do humano seguem na pasta comum")

# um farm de 75 min, um abate a cada 2 s (30 por minuto), com uma pausa de 4 min no meio
_ev10 = []
for _i10 in range(2250):
    if 900 <= _i10 < 1020:
        continue
    _t10, _a10 = _i10 * 2000, 60000 + _i10
    _ev10 += [(_t10, fr.spawn(_a10, "mob", 1124, "Goblin")), (_t10 + 300, fr.skill_damage(ME, _a10, 5000)),
              (_t10 + 400, fr.vanish(_a10, 1))]
_c10 = combat_of(fr.build(ME, _ev10, xp=(7209, 0, 10 ** 9))[0])
_cfg10 = dict(dpsmeter_defaults) if "dpsmeter_defaults" in globals() else {}
_est10 = xpmod.party_est(_c10, _cfg10, xpmod.estimate(_c10, _cfg10, None), None)
_job10, _map10 = _c10.session.job, xpmod.map_key(_c10.map)
_h10 = [dict(key="a", map=_map10, job=_job10, kills=900, dur=1800000, kills_per_min=20.0, per_hour=1000.0),
        dict(key="b", map=_map10, job=_job10, kills=900, dur=1800000, kills_per_min=40.0, per_hour=3000.0),
        dict(key="c", map=_map10, job=_job10 + 1, kills=900, dur=1800000, kills_per_min=99.0, per_hour=9000.0),
        dict(key="d", map="outro_mapa", job=_job10, kills=900, dur=1800000, kills_per_min=99.0, per_hour=9000.0),
        dict(key="e", map=_map10, job=_job10, kills=5, dur=1800000, kills_per_min=99.0, per_hour=9000.0),
        dict(key="aberta", map=_map10, job=_job10, kills=900, dur=1800000, kills_per_min=99.0, per_hour=9000.0)]
_hr10 = rowinfo.map_history(_c10, _h10, "aberta")
_ho10 = rowinfo.map_history(_c10, [r for r in _h10 if r["key"] == "c"], None)
_lm10, _xm10 = rowinfo.xp_lines(_c10, _cfg10, "xp_min", None, _est10, hist=_h10, skip="aberta")
_lh10, _xh10 = rowinfo.xp_lines(_c10, _cfg10, "xp_hour", None, _est10, hist=_h10, skip="aberta")
_le10, _xe10 = rowinfo.xp_lines(_c10, _cfg10, "xp_eta", None, _est10, live=False, hist=_h10, skip="aberta")
_lk10, _xk10 = rowinfo.xp_lines(_c10, _cfg10, "kills", None, _est10, hist=_h10, skip="aberta")
_lk10b = rowinfo.xp_lines(_c10, _cfg10, "kills", None, _est10, hist=[], skip=None)[0]
_tm10, _th10 = [t for t, _k in _lm10], [t for t, _k in _lh10]
check(len(_c10.act_t) == 2130 and [r["key"] for r in _hr10[0]] == ["a", "b"] and _hr10[1] is True
      and [r["key"] for r in _ho10[0]] == ["c"] and _ho10[1] is False
      and not set(_tm10) & set(_th10) and len(_tm10) >= 3 and len(_th10) >= 3
      and any(t.startswith("Melhor minuto: ") for t in _tm10) and any(t.startswith("A conta: ") for t in _tm10)
      and _th10[0].startswith("Hora a hora: 1ª ") and "2ª " in _th10[0] and "(em 15 min)" in _th10[0]
      and any(t.startswith("Neste mapa com esta classe, 2 sessões: média ") for t in _th10)
      and any(t.startswith("Caçando ") and "pausas" in t for t in _th10)
      and len(_xm10["chart"]) == 30 and _xm10["recent"] == 10 and len(_xh10["chart"]) == 8 and _xh10["recent"] == 1,
      "faixas da XP por minuto e por hora: nenhuma linha em comum; a do minuto fala dos minutos (o melhor, a conta "
      "abates × XP de cada um; o gráfico de 30 min) e a da hora fala das horas (hora a hora, o histórico do mapa só "
      "com as sessões da mesma classe, as pausas; o gráfico em blocos de 10 min) -> %s | %s" % (_tm10, _th10))
_te10, _tk10 = [t for t, _k in _le10], [t for t, _k in _lk10]
_bd10 = _xe10.get("bands") or []
check(_te10[0].startswith("Se você mantiver o ritmo dos últimos 10 min: ") and " até o nível " in _te10[0]
      and _le10[0][1] == "good" and "sobe por volta" not in _te10[0]
      and _te10[1] == "O que segura o ritmo: 100% dos abates de um monstro por vez" and _le10[1][1] == "bad"
      and _te10[2].startswith("Faltam ") and [b[0] for b in _bd10] == ["fight"] and _bd10[0][2] == 600000
      and _lk10[:2] == [("28,4 abates por minuto", "fg"), ("Farmando fofo, fofinho.", "muted")]
      and _tk10[2] == ("Neste mapa com esta classe, 2 sessões: média 30,0/min · melhor 40,0/min · esta: ▼ 5% abaixo "
                       "da média") and _lk10[2][1] == "bad"
      and "Goblin" in _tk10[3] and _tk10[4].startswith("Últimos 10 min: 30,") and _tk10[4].endswith("Melhor minuto: 30 abates")
      and _lk10b[2] == ("Ainda sem outras sessões deste mapa no histórico.", "muted")
      and _xk10 == dict(max_lines=rowinfo.KILLS_LINES) and max(len(t) for t, _k in _jk10) <= 48,
      "faixa do próximo nível: a frase do ritmo de que a previsão depende, a barra de onde foi o tempo dos últimos "
      "10 min e o que segura o ritmo; faixa dos abates: o ritmo, o comentário numa linha só dele (curto: cabe "
      "inteiro), o histórico do mapa (a média e a melhor sessão), por monstro e o melhor minuto -> %s | %s | %s"
      % (_te10, _bd10, _tk10))
_rows10 = [dict(label="r%d" % i, more=("xp", "k%d" % i), **({"slots": 5} if i == 3 else {})) for i in range(10)]
check([r.get("span", 1) for r in ui_rowinfo.fit(_rows10, 8, ("xp", "k3"), 4)] == [1, 1, 1, 5]
      and [r.get("span", 1) for r in ui_rowinfo.fit(_rows10, 8, ("xp", "k1"), 4)] == [1, 4, 1, 1, 1]
      and [r.get("span", 1) for r in ui_rowinfo.fit(_rows10, 4, ("xp", "k3"), 4)] == [4]
      and [r.get("span", 1) for r in ui_rowinfo.fit(_rows10, 8, ("xp", "k3"), 0)] == [1] * 8,
      "faixa aberta: a linha do próximo nível pede uma faixa mais alta (5 linhas) e as outras seguem com 4; sem "
      "espaço para as 5, fica com as que cabem")

# --- 2.5.0-teste8: os avisos dos jogos abertos (venda na loja, Rodex, mensagem particular) ----------------------------
import multi as multimod  # noqa: E402
import sounds as _sndm  # noqa: E402
import ui_multi  # noqa: E402


def _shop_mine(items):
    """0x0b40: a loja aberta de quem grava; items = [(índice no carrinho, quantidade, preço, item)]."""
    body = b"".join(struct.pack("<IhhBI", price, index, amount, 0, item) + bytes(45)
                    for index, amount, price, item in items)
    return struct.pack("<HHI", rrf.P_SHOP_MINE, 8 + len(body), 0) + body


def _shop_sold(index, amount, zeny):
    """0x09e5: um item da loja foi vendido."""
    return struct.pack("<HHHIII", rrf.P_SHOP_SOLD, index, amount, 150001, 1766000000, zeny)


def _mail_unread():
    return struct.pack("<HB", rrf.P_MAIL_UNREAD, 1)


def _whisper(who, text):
    """0x09de: mensagem particular recebida."""
    name, body = who.encode("utf-8"), text.encode("utf-8")
    return struct.pack("<HHI", rrf.P_WHISPER, 33 + len(body), 150002) + name + bytes(24 - len(name)) + b"\0" + body


check(len(_shop_sold(1, 1, 1)) == 18 and (len(_shop_mine([(1, 1, 1, 501)] * 12)) - 8) % 58 == 0
      and rrf.ALERT_PACKETS <= rrf.WANTED and rrf.ALERT_PACKETS <= petmod.LIGHT_PACKETS,
      "avisos dos jogos: os quatro pacotes entram no leitor completo e no leitor leve dos outros jogos")
_mt = multimod.Tracker()
_mt.feed(1000, rrf.P_SHOP_MINE, _shop_mine([(2, 500, 50000, 12434), (17, 807, 40000, 1000281)]))
_mt.feed(2000, rrf.P_SHOP_SOLD, _shop_sold(2, 130, 6500000))
_mt.feed(3000, rrf.P_SHOP_SOLD, _shop_sold(17, 600, 24000000))
_mt.feed(4000, rrf.P_SHOP_SOLD, _shop_sold(5, 3, 999))            # índice que a loja vista não tem
_mt.feed(5000, rrf.P_SHOP_SOLD, _shop_sold(2, 10, 1))             # preço × quantidade não bate: outro item
check([(k, i["item"], i["amount"], i["zeny"]) for _t, k, i in _mt.events]
      == [("sale", 12434, 130, 6500000), ("sale", 1000281, 600, 24000000), ("sale", None, 3, 999), ("sale", None, 10, 1)]
      and _mt.shop[2][1] == 370 and _mt.shop[17][1] == 207 and (_mt.sold, _mt.zeny) == (4, 30501000),
      "avisos dos jogos: a venda diz o item quando preço × quantidade bate com a loja vista, e sem a loja (ou sem "
      "bater) sai sem o nome -> %s" % [(i["item"], i["amount"]) for _t, k, i in _mt.events])
_mm = multimod.Tracker()
for _t in (800, 600800, 1200900):                 # a carta que já estava lá: na entrada e de 10 em 10 min
    _mm.feed(_t, rrf.P_MAIL_UNREAD, _mail_unread())
_quiet = list(_mm.events)
_mm.feed(1500000, rrf.P_MAIL_UNREAD, _mail_unread())              # fora da grade: carta nova
_mm.feed(1800700, rrf.P_MAIL_UNREAD, _mail_unread())              # a repetição da primeira
_mm.feed(2100200, rrf.P_MAIL_UNREAD, _mail_unread())              # a repetição da nova
_one = [e[:2] for e in _mm.events]
_mm.feed(5100200, rrf.P_MAIL_UNREAD, _mail_unread())              # a mesma fase 50 min depois: a série acabou, é outra
check(not _quiet and _one == [(1500000, "mail")] and [e[0] for e in _mm.events] == [1500000, 5100200],
      "avisos dos jogos: o Rodex não avisa das cartas da entrada nem das repetições de 10 em 10 min, só da carta "
      "nova (e de novo quando a série antiga já tinha acabado) -> %s" % [e[0] for e in _mm.events])
_mw = multimod.Tracker()
_mw.feed(7000, rrf.P_WHISPER, _whisper("Bruna", "|00oi, vende por quanto?"))
_mw.feed(8000, rrf.P_WHISPER, _whisper("Caio", "sem prefixo"))
check(_mw.events == [(7000, "whisper", dict(who="Bruna", text="oi, vende por quanto?")),
                     (8000, "whisper", dict(who="Caio", text="sem prefixo"))],
      "avisos dos jogos: a mensagem particular com quem mandou e o texto (sem o prefixo de idioma) -> %s" % _mw.events)
_ml = multimod.Tracker()
for _i in range(multimod.EVENTS_MAX + 5):
    _ml.feed(_i * 10, rrf.P_SHOP_SOLD, _shop_sold(1, 1, _i))
check(len(_ml.events) == multimod.EVENTS_MAX and _ml.count == multimod.EVENTS_MAX + 5
      and [i["zeny"] for _t, _k, i in _ml.since(_ml.count - 2)] == [multimod.EVENTS_MAX + 3, multimod.EVENTS_MAX + 4]
      and not _ml.since(_ml.count) and len(_ml.since(0)) == multimod.EVENTS_MAX,
      "avisos dos jogos: a lista de cada jogo guarda só os mais novos e os novos saem pela contagem")
check([e[0] for e in multimod.fresh([(1000, "mail", {}), (50000, "mail", {})], 1000.0, 1060.0)] == [50000]
      and multimod.fresh([(1000, "mail", {})], None, 1060.0) == [],
      "avisos dos jogos: só o que acabou de acontecer avisa (sessão antiga ou leitura atrasada ficam quietas)")
check(ui_multi.text_of("Aria", "sale", [dict(item=501, amount=3, zeny=1500)]) == "Aria vendeu 3× %s por 1.500 z" % meter.item_name(501)
      and ui_multi.text_of("Aria", "sale", [dict(item=None, amount=1, zeny=999)]) == "Aria vendeu 1 item por 999 z"
      and ui_multi.text_of("Aria", "sale", [dict(item=None, amount=4, zeny=999)]) == "Aria vendeu 4 itens por 999 z"
      and ui_multi.text_of("Aria", "sale", [dict(item=501, amount=130, zeny=6500000), dict(item=None, amount=3, zeny=999)])
      == "Aria vendeu 133 itens em 2 vendas por 6.500.999 z"
      and ui_multi.text_of("Aria", "mail", [{}, {}]) == "Aria: carta não lida no Rodex"
      and ui_multi.text_of("Aria", "whisper", [dict(who="Bruna", text="oi")]) == "Aria recebeu de Bruna: oi"
      and ui_multi.text_of("Aria", "whisper", [dict(who="Bruna", text="oi")], True) == "Aria recebeu uma mensagem particular"
      and ui_multi.text_of("Aria", "whisper", [dict(who="Bruna", text="oi")] * 2, True) == "Aria recebeu 2 mensagens particulares",
      "avisos dos jogos: os textos da venda (com e sem o item, várias juntas), do Rodex e da mensagem particular "
      "(sem quem mandou nem o texto com os nomes escondidos)")
_cfgm = {}
check(ui_multi.shows(_cfgm, "sale") and ui_multi.voice(_cfgm, "sale") is None and ui_multi.voice(_cfgm, "whisper") is None
      and ui_multi.settings(_cfgm)["volume"] == 50 and "multi" in _keys40,
      "avisos dos jogos: nascem aparecendo e sem som (só o Milagre toca por padrão)")
with tempfile.TemporaryDirectory() as _tpm:
    _end = 900000                                 # 15 min de jogo aberto
    # Aria (o jogo seguido): uma mensagem de 10 min atrás e uma de agora
    _pma, _kma, _bma = _live_rec(_tpm, 1, [(1000, fr.skill_damage(ME, 30000, 100)), (300000, _whisper("Caio", "velha")),
                                          (_end - 2000, _whisper("Caio", "|00tem poção?"))], _end, "Aria")
    # Bruna (a mercadora, noutro jogo): a carta da entrada, a loja, uma venda antiga, duas de agora e uma carta nova
    _pmb, _kmb, _bmb = _live_rec(_tpm, 2, [(500, _mail_unread()), (1000, _shop_mine([(2, 500, 50000, 501), (9, 10, 7000, 502)])),
                                          (200000, _shop_sold(9, 1, 7000)), (_end - 3000, _shop_sold(2, 130, 6500000)),
                                          (_end - 2500, _shop_sold(2, 20, 1000000)), (_end - 1000, _mail_unread())],
                                 _end, "Bruna")
    _psm = petmod.Peers(threaded=False)
    _psm.sync([(_pma, "", False), (_pmb, "", False)])
    _psm.drain()
    _rfm = meter.ReplayFile(_pma)
    _rfm.poll()
    _cm = _rfm.combat
    _cm.finished = False
    _sndp, _errm = [], []
    _appm = types.SimpleNamespace(watcher=types.SimpleNamespace(pinned=False, file=_rfm), pet_view=None, cfg={},
                                  pet_peers=_psm, dirty=False, alert=None, save=lambda: None,
                                  play_multi_sound=lambda vc: _sndp.append(tuple(vc)),
                                  log_error=lambda *a: _errm.append(a[1]))
    ui_multi.watch(_appm, _cm, time.time())
    _logm = [(k, t) for _w, k, t in _appm.multi_log]
    check(len(_cm.multi.events) == 2 and _logm == [("whisper", "Aria recebeu de Caio: tem poção?"),
                                                   ("mail", "Bruna: carta não lida no Rodex"),
                                                   ("sale", "Bruna vendeu 150 itens em 2 vendas por 7.500.000 z")]
          and _appm.alert[:2] == ("Bruna vendeu 150 itens em 2 vendas por 7.500.000 z", "sale") and _appm.dirty
          and not _sndp and not _errm,
          "avisos dos jogos: o jogo seguido e o outro jogo avisam do que é de agora (a mensagem e a venda antigas "
          "não), cada aviso uma vez, a venda por último e sem som -> %s %s" % (_logm, _errm))
    ui_multi.watch(_appm, _cm, time.time())
    check(len(_appm.multi_log) == 3, "avisos dos jogos: sem novidade, nada se repete")
    ui_multi.settings(_appm.cfg)["sounds"]["sale"] = [_sndm.KEYS[0], "medio"]
    _t = int((time.time() - _bmb) * 1000)
    _more(_pmb, _kmb, [(_t, _shop_sold(9, 2, 14000))])
    _psm.pump()
    ui_multi.watch(_appm, _cm, time.time())
    check(_appm.alert[0] == "Bruna vendeu 2× %s por 14.000 z" % meter.item_name(502) and _sndp == [(_sndm.KEYS[0], "medio")]
          and len(_appm.multi_log) == 4,
          "avisos dos jogos: a venda nova de outro jogo aparece com o item e toca o som escolhido -> %s %s"
          % (_appm.alert[0], _sndp))
    ui_multi.toggle(_appm, "sale")
    _more(_pmb, _kmb, [(_t + 50, _shop_sold(9, 1, 7000))])
    _psm.pump()
    ui_multi.watch(_appm, _cm, time.time())
    check(not ui_multi.shows(_appm.cfg, "sale") and len(_appm.multi_log) == 4 and len(_sndp) == 1 and not _errm,
          "avisos dos jogos: o tipo desligado não aparece nem toca")
    ui_multi.toggle(_appm, "sale")
    meter.HIDE_NAMES = True
    try:
        _more(_pma, _kma, [(_t + 80, _whisper("Caio", "segredo"))])
        while _rfm.poll():
            pass
        ui_multi.watch(_appm, _cm, time.time())
        _hid = _appm.alert[0]
    finally:
        meter.HIDE_NAMES = False
    check(ui_multi.shows(_appm.cfg, "sale") and "Caio" not in _hid and "segredo" not in _hid and "Aria" not in _hid
          and _appm.alert[1] == "whisper",
          "avisos dos jogos: com os nomes escondidos, a mensagem particular não mostra quem mandou, o texto nem o "
          "personagem -> %s" % _hid)

# --- 2.5.0-teste8: o chefe em tempo real (HP, precisão necessária, crítico e as skills do chefe) ---------------
import bosslive as blive  # noqa: E402

_bst = blive.mob_stats(BETEL)
check(_bst == dict(level=250, agi=211, luk=108, dex=279, hit=661, flee=699) and blive.req_hit(_bst) == 661
      and blive.req_hit(blive.mob_stats(1956)) == 359 and blive.mob_stats(1002) is None
      and len(blive._TABLE["stats"]) >= 270 and all(len(r) == 6 and all(isinstance(v, int) for v in r)
                                                    for r in blive._TABLE["stats"].values()),
      "chefe ao vivo: a tabela dos chefes dá a precisão necessária (200 + nível + AGI): Betelgeuse 661, Naght "
      "Sieger 359; monstro comum fica de fora -> %s" % _bst)
check(blive.req_hit(_bst, True) == 1222 and blive.req_hit(_bst, False, True) == 673
      and blive.req_hit(dict(level=173, agi=137), True) == 920
      and blive.hit_chance(629, 510) == 100 and blive.hit_chance(576, 920) == 5 and blive.hit_chance(600, 661) == 39,
      "chefe ao vivo: o Aumentar Agilidade de monstro dobra a esquiva (Deleter 510 -> 920: com 576 de precisão sobra "
      "o piso de 5%, como medido) e o comum soma 12 de AGI")
check(abs(blive.crit_chance(46, dict(luk=223)) - 1.4) < 1e-6 and abs(blive.crit_chance(119, dict(luk=223)) - 74.4) < 1e-6
      and blive.crit_chance(150, dict(luk=223)) == 100.0 and blive.crit_chance(20, dict(luk=223)) == 0.0,
      "chefe ao vivo: a chance de crítico é o Crítico menos SOR / 5 do monstro (46 contra SOR 223 = 1,4%; medido 0,3% "
      "e 0,7%)")
check(set(blive.boss_skills().get(BETEL, [])) >= {708, 483, 768, 777} and 350 in blive.boss_skills().get(1038, []),
      "chefe ao vivo: a lista das skills que cada chefe foi visto usando (Betelgeuse: Cometa, Ganbantein...)")


def _boss_play(events):
    """Uma gravação inventada lida aos poucos, como o widget lê: (combate, leitor, chaves)."""
    data = fr.build(ME, sorted(events, key=lambda e: e[0]))[0]
    h = rrf.Header(data)
    c = meter.Combat(rrf.Session(h, data), 10000)
    for e in rrf.initial_entities(h, data):
        c.add_entity(e)
    r = rrf.StreamReader(h.keys, rrf.WANTED)
    c.feed(r.feed(data[h.stream_offset:]), r.last_time)
    return c, r, h.keys


def _boss_more(c, r, keys, events):
    c.feed(r.feed(b"".join(fr.record(t, p, keys) for t, p in sorted(events, key=lambda e: e[0]))), r.last_time)


def _boss_rows(c, tr):
    rows = cardmod.live(c, tr)
    assert getattr(c, "_bosslive_err", None) is None, c._bosslive_err
    return [(r.get("tk") or r["key"], cardmod.time_text(r), r.get("via")) for r in rows], rows


_bcfg = {}
check(all(cardmod.track(_bcfg, "boss", i) for i in (1, 2, 3)) and cardmod.track(_bcfg, "bskill", 708)
      and cardmod.track(_bcfg, "bskill", 350)
      # (o Aumentar Agilidade de monstro, 350, e o de jogador, 29, têm o mesmo nome: são uma linha só da lista)
      and [(t["kind"], t["id"], t["where"], t["show"], t["sound"]) for t in cardmod.tracked(_bcfg)] == [
          ("boss", 1, "target", "counter", "off"), ("boss", 2, "target", "counter", "off"),
          ("boss", 3, "target", "counter", "off"), ("bskill", 708, "target", "counter", "off"),
          ("bskill", 29, "target", "counter", "off")]
      and cardmod.is_tracked(_bcfg, "bskill", 350) and {29, 350} <= set(cardmod.entry("bskill", 350)["ids"])
      and cardmod.tracked(dict(trackers=[dict(kind="boss", id=9), dict(kind="bskill", id=99999999),
                                         dict(kind="boss", id=1, where="me")])) == [
          dict(kind="boss", id=1, where="target", show="counter", sound=None, before=cardmod.DEFAULT_BEFORE,
               snd="sino", tone=cardmod.DEFAULT_TONE, secs=0)]
      and cardmod.where_choices("boss") == ("target",) and cardmod.where_choices("bskill") == ("target",),
      "chefe ao vivo: as três linhas e as skills do chefe entram nos efeitos acompanhados olhando o alvo, como "
      "contador e sem som; o que não existe sai da lista -> %s" % [(t["kind"], t["id"]) for t in cardmod.tracked(_bcfg)])
check([(r["kind"], r["id"]) for r in cardmod.search("hp", "Chefe")] == [("boss", 1)]
      and [(r["kind"], r["id"]) for r in cardmod.search("req hit")] == [("boss", 2)]
      and ("bskill", 708) in [(r["kind"], r["id"]) for r in cardmod.search("cometa")]
      and {"Cometa", "Ganbantein", "Julgamento Infernal"} <= {r["name"] for r in cardmod.search("betelgeuse", "Skill do chefe")}
      and all(r["users"] for r in cardmod.search("", "Skill do chefe"))
      and 100 < len(cardmod.search("", "Skill do chefe")) < 400
      and cardmod.name_of(dict(kind="boss", id=2)) == "Precisão necessária do chefe"
      and cardmod.name_of(dict(kind="bskill", id=708)) == "Cometa",
      "chefe ao vivo: a busca acha as linhas do chefe (\"req hit\" também) e as skills pelo nome do chefe que usa; "
      "sem busca, só as que algum chefe foi visto usando (%d)" % len(cardmod.search("", "Skill do chefe")))

_btr = cardmod.tracked(_bcfg)
_BOSS = 61000
_bev = [(0, fr.spawn(_BOSS, "mob", BETEL, "Betelgeuse", boss=2)), (100, fr.hp(600, 49)), (100, fr.hp(60, 52))]
_bev += [(1000 + i * 500, fr.skill_damage(ME, _BOSS, 8000000, skill=5470, hits=1)) for i in range(10)]
_bev += [(6000, fr.skill_use(_BOSS, _BOSS, 350)), (7000, fr.cast(_BOSS, ME, 708, 3000)), (8000, fr.hp(601, 49))]
_bc, _br, _bk = _boss_play(_bev)
_ba, _bra = _boss_rows(_bc, _btr)
check(_ba == [("boss:1", "~91% · 726M", "Nível 1"), ("boss:2", "1222 · acerto 5% · 28 s", "Aumentar Agilidade"),
              ("boss:3", "38%", None), ("bskill:708", "2,0 s", "conjurando"), ("bskill:29", "há 2 s", None)]
      and abs(cardmod.frac(_bra[0]) - 0.907) < 1e-6 and cardmod.frac(_bra[1]) == 0.05
      and [r["name"] for r in _bra[:3]] == ["HP", "Precisão necessária", "Chance de crítico"]
      and all(r["target"] == "Betelgeuse" and r["where"] == "target" for r in _bra)
      and cardmod.soon(_bra[1]) and not cardmod.soon(_bra[0]) and _bra[3]["key"] == "bskill:708:7000",
      "chefe ao vivo: 80M de dano em 800M com a regeneração dá ~91%%; depois do Aumentar Agilidade a precisão "
      "necessária dobra (661 -> 1222, acerto 5%%, em amarelo) por 30 s; o Cometa aparece conjurando -> %s" % _ba)
_bw = cardmod.Watch()
_bw.update(_bra, 8.0)
_boss_more(_bc, _br, _bk, [(10100, fr.skill_damage(_BOSS, ME, 5000, skill=708, hits=1)), (12000, fr.hp(600, 49))])
_bb, _brb = _boss_rows(_bc, _btr)
_bshown, _bended = _bw.update(_brb, 12.0)
check(_bb == [("boss:1", "~91% · 729M", "Nível 1"), ("boss:2", "1222 · acerto 5% · 24 s", "Aumentar Agilidade"),
              ("boss:3", "38%", None), ("bskill:29", "há 6 s", None), ("bskill:708", "há 1 s", None)]
      and _brb[4]["key"] == "bskill:708:7000" and not _bw.started and not _bended,
      "chefe ao vivo: o golpe que fecha a conjuração é o mesmo episódio (a linha não troca nem toca de novo) e o HP "
      "regenera 0,1%% por segundo -> %s" % _bb)
_b20 = [dict(t, secs=20, sound="start") if t["id"] == 708 else t for t in _btr]
_bb20, _brb20 = _boss_rows(_bc, _b20)
check(("bskill:708", "18 s", None) in _bb20 and next(r for r in _brb20 if r["key"].startswith("bskill:708"))["left"] == 18100,
      "chefe ao vivo: com temporizador, a skill do chefe conta o tempo escolhido desde o uso -> %s" % _bb20)
# a mesma gravação lida de uma vez dá o mesmo (os golpes, os usos e as conjurações são listas separadas)
_bc2, _br2, _bk2 = _boss_play(_bev + [(10100, fr.skill_damage(_BOSS, ME, 5000, skill=708, hits=1)),
                                      (12000, fr.hp(600, 49))])
check(_boss_rows(_bc2, _btr)[0] == _bb,
      "chefe ao vivo: lida de uma vez ou aos poucos, a gravação dá as mesmas linhas")
# o som da skill do chefe: uma vez por episódio (a conjuração), nunca de novo no uso
_bc3, _br3, _bk3 = _boss_play(_bev[:-2] + [(6500, fr.hp(601, 49))])
_bw3, _bl3 = cardmod.Watch(), {}
_bs = []
_x, _e = _bw3.update(cardmod.live(_bc3, _b20), 6.5)
_bs += cardmod.sounds({}, _b20, _bw3, _e, _bl3)
_boss_more(_bc3, _br3, _bk3, [(7000, fr.cast(_BOSS, ME, 708, 3000)), (8000, fr.hp(600, 49))])
_x, _e = _bw3.update(cardmod.live(_bc3, _b20), 8.0)
_bs += cardmod.sounds({}, _b20, _bw3, _e, _bl3)
_boss_more(_bc3, _br3, _bk3, [(10100, fr.skill_damage(_BOSS, ME, 5000, skill=708, hits=1)), (12000, fr.hp(601, 49))])
_x, _e = _bw3.update(cardmod.live(_bc3, _b20), 12.0)
_bs += cardmod.sounds({}, _b20, _bw3, _e, _bl3)
check(_bs == [("sino", cardmod.DEFAULT_TONE)],
      "chefe ao vivo: com o som ligado, a skill do chefe toca uma vez quando ele começa a conjurar -> %s" % _bs)
# depois dos 30 s o Aumentar Agilidade acaba; o Aumentar Agilidade comum (status no chefe) soma 12 de AGI
_boss_more(_bc, _br, _bk, [(39000, fr.skill_damage(ME, _BOSS, 8000000, skill=5470, hits=1)), (40000, fr.hp(600, 49))])
_bcc = _boss_rows(_bc, _btr)[0]
_boss_more(_bc, _br, _bk, [(41000, fr.status(_BOSS, 12, True, 240000, 240000, 10)), (42000, fr.hp(601, 49))])
_bdd = _boss_rows(_bc, _btr)[0]
check(_bcc == [("boss:1", "~93% · 743M", "Nível 1"), ("boss:2", "661 · acerto 39%", None), ("boss:3", "38%", None)]
      and _bdd[1] == ("boss:2", "673 · acerto 28%", "Aumentar Agilidade"),
      "chefe ao vivo: passados os 30 s a precisão necessária volta a 661 (acerto 39%% com 600); com o Aumentar "
      "Agilidade comum no chefe, 673 -> %s %s" % (_bcc[1], _bdd[1]))
# a fase que cai: o chefe de várias fases fica na linha por 15 s; depois, sem golpe novo, some (sem piscar "acabou")
_boss_more(_bc, _br, _bk, [(43000, fr.vanish(_BOSS, 1)), (44000, fr.hp(600, 49))])
_bee, _bre = _boss_rows(_bc, _btr)
_bw.update(_bre, 44.0)
_boss_more(_bc, _br, _bk, [(60000, fr.hp(601, 49))])
_bff, _brf = _boss_rows(_bc, _btr)
_bshown, _bended = _bw.update(_brf, 60.0)
check([k for k, _t, _v in _bee] == ["boss:1", "boss:2", "boss:3"] and _bff == [] and _bshown == [] and len(_bended) == 3,
      "chefe ao vivo: a fase do Betelgeuse caiu e as linhas ficam (vem outra fase); 17 s depois sem golpe, somem "
      "sem piscar")
# chefe sem tabela de vida: a vida cheia é a da base; se o dano passa dela e ele segue de pé, só o dano aparece
_bo = [(0, fr.spawn(_BOSS, "mob", 1038, "Osíris", boss=2)), (100, fr.hp(300, 49)), (100, fr.hp(20, 52))]
_bo += [(1000 + i * 500, fr.skill_damage(ME, _BOSS, 200000, skill=5470, hits=1)) for i in range(4)] + [(3000, fr.hp(301, 49))]
_oc, _or, _ok = _boss_play(_bo)
_o1 = _boss_rows(_oc, _btr)[0]
_boss_more(_oc, _or, _ok, [(3500 + i * 500, fr.skill_damage(ME, _BOSS, 200000, skill=5470, hits=1)) for i in range(4)]
           + [(6000, fr.hp(300, 49))])
_o2 = _boss_rows(_oc, _btr)[0]
_boss_more(_oc, _or, _ok, [(6500, fr.vanish(_BOSS, 1)), (7000, fr.hp(301, 49))])
_o3 = _boss_rows(_oc, _btr)[0]
check(_o1 == [("boss:1", "~32% · 376K", None), ("boss:2", "367 · acerto 34%", None), ("boss:3", "6,6%", None)]
      and _o2[0] == ("boss:1", "? · 1,60M de dano", None) and _o3 == [],
      "chefe ao vivo: Osíris (vida da base 1.175.840): 800K de dano = ~32%%; com 1,6M de dano e ele de pé, só o dano; "
      "morto, as linhas somem -> %s %s" % (_o1[0], _o2[0]))
# o ajudante (chefe menor) não toma a linha do MVP; sem MVP na luta, ele é o chefe; monstro comum nunca
_bh = [(0, fr.spawn(_BOSS, "mob", BETEL, "Betelgeuse", boss=2)), (0, fr.spawn(62000, "mob", 1038, "Ajudante", boss=1)),
       (0, fr.spawn(63000, "mob", 1002, "Poring")), (100, fr.hp(600, 49)),
       (1000, fr.skill_damage(ME, _BOSS, 8000000, skill=5470, hits=1)),
       (2000, fr.skill_damage(ME, 62000, 100000, skill=5470, hits=1)),
       (2500, fr.skill_damage(ME, 63000, 50, skill=5470, hits=1)), (2600, fr.skill_use(63000, 63000, 350)),
       (3000, fr.hp(601, 49))]
_hc, _hr, _hk = _boss_play(_bh)
_h1, _hr1 = _boss_rows(_hc, _btr)
_boss_more(_hc, _hr, _hk, [(34000, fr.skill_damage(ME, 62000, 100000, skill=5470, hits=1)), (35000, fr.hp(600, 49))])
_h2, _hr2 = _boss_rows(_hc, _btr)
_pc, _pr, _pk = _boss_play([(0, fr.spawn(63000, "mob", 1002, "Poring")), (100, fr.hp(600, 49)),
                            (1000, fr.skill_damage(ME, 63000, 50, skill=5470, hits=1)),
                            (1500, fr.skill_use(63000, 63000, 350)), (2000, fr.hp(601, 49))])
check(_h1[0] == ("boss:1", "~99% · 794M", "Nível 1") and _hr1[0]["target"] == "Betelgeuse"
      and _h2[0] == ("boss:1", "~83% · 976K", None) and _hr2[0]["target"] == "Ajudante"
      and _boss_rows(_pc, _btr)[0] == [] and not blive.of(_pc).by_boss,
      "chefe ao vivo: o ajudante não toma a linha do MVP; sem o MVP há 30 s, o chefe menor é o da luta; monstro comum "
      "não tem linha nem skill guardada -> %s %s" % (_h1[0], _h2[0]))
# a gravação já fechada não mostra nada (o widget só acompanha ao vivo) e um erro aqui não derruba os outros contadores
_er = cardmod.live(_bc2, _btr + [dict(kind="status", id=730, where="target", show="counter", secs=0)])
_old_of = blive.of
blive.of = lambda c: 1 / 0
try:
    _er2 = cardmod.live(_bc2, _btr)
finally:
    blive.of = _old_of
check(len(_er) == 5 and _er2 == [] and "ZeroDivisionError" in _bc2._bosslive_err,
      "chefe ao vivo: um erro na conta do chefe deixa os outros contadores de pé")

# --- 2.5.0-teste8: o checklist de efeitos (o gatilho é um chefe ou uma skill de quem grava) -------------------
import checklist as chkmod  # noqa: E402
import ui_checklist  # noqa: E402


def _chk(c, cfg):
    st = chkmod.state(c, chkmod.lists(cfg))
    return st and (st["kind"], st["key"], st["name"], st["n"], st["done"], st["left"],
                   [(i["id"], i["on"], i["left"]) for i in st["items"]])


_ccfg = {}
check([chkmod.toggle(_ccfg, "mob", BETEL, i) for i in (1142, 1402, 1183)] == [True, True, True]
      and chkmod.toggle(_ccfg, "mob", BETEL, 99999999) is None and chkmod.toggle(_ccfg, "mob", 987654321, 1142) is None
      and chkmod.toggle(_ccfg, "skill", 987654321, 10) is None and chkmod.toggle(_ccfg, "outro", BETEL, 10) is None
      and chkmod.lists(_ccfg) == [dict(kind="mob", id=BETEL, effects=[1142, 1402, 1183], where="target", secs=30,
                                       keep=False, on=True, tick=None, done=None)]
      and chkmod.lists(dict(checklists=[dict(id=BETEL, effects=[1142, "x", 1142, 99999999]), "lixo",
                                        dict(kind="mob", id=BETEL, effects=[10]), dict(kind="skill", id="a"),
                                        dict(kind="skill", id=5073, effects=[10], where="longe", secs=99999,
                                             tick="nao-existe", done=_sndm.KEYS[0], on=0)])) == [
          dict(kind="mob", id=BETEL, effects=[1142], where="target", secs=30, keep=False, on=True, tick=None,
               done=None),
          dict(kind="skill", id=5073, effects=[10], where="me", secs=chkmod.MAX_SECS, keep=False, on=False, tick=None,
               done=_sndm.KEYS[0])]
      and "checklists" in _keys40,
      "checklist: a lista nasce com o primeiro efeito; chefe, skill ou efeito que não existe não entra; o que está "
      "guardado errado é consertado na leitura (a lista antiga, sem tipo, é de chefe) -> %s" % chkmod.lists(_ccfg))
_ccfg9 = {}
check(all(chkmod.toggle(_ccfg9, "skill", 5073, r["id"]) for r in cardmod.search("", "Buff de grupo")[:chkmod.MAX_EFFECTS])
      and chkmod.toggle(_ccfg9, "skill", 5073, 1142) is None
      and chkmod.toggle(_ccfg9, "skill", 5073, chkmod.lists(_ccfg9)[0]["effects"][0]) is False
      and len(chkmod.lists(_ccfg9)[0]["effects"]) == chkmod.MAX_EFFECTS - 1
      and chkmod.set_field(_ccfg9, "skill", 5073, "where", "target") and chkmod.set_field(_ccfg9, "skill", 5073, "secs", 10)
      and chkmod.set_field(_ccfg9, "skill", 5073, "tick", _sndm.KEYS[0])
      and chkmod.set_field(_ccfg9, "skill", 5073, "on", False) and not chkmod.set_field(_ccfg9, "skill", 5073, "nada", 1)
      and not chkmod.set_field(_ccfg9, "mob", BETEL, "on", False)
      and [(r["where"], r["secs"], r["tick"], r["done"], r["on"]) for r in chkmod.lists(_ccfg9)] == [
          ("target", 10, _sndm.KEYS[0], None, False)]
      and chkmod.toggle(_ccfg9, "mob", BETEL, 1142) and not chkmod.set_field(_ccfg9, "mob", BETEL, "where", "me")
      and chkmod.remove(_ccfg9, "skill", 5073) and not chkmod.remove(_ccfg9, "skill", 5073)
      and [(r["kind"], r["id"]) for r in chkmod.lists(_ccfg9)] == [("mob", BETEL)],
      "checklist: até %d efeitos por lista; onde olhar e o tempo aberto são da lista de skill (a do chefe olha o "
      "chefe); os sons nascem desligados; remover tira a lista" % chkmod.MAX_EFFECTS)
check([r["name"] for r in chkmod.bosses("betel")] == ["Betelgeuse"] and len(chkmod.bosses()) > 200
      and all(r["name"] and r["id"] for r in chkmod.bosses())
      and [(r["id"], r["name"]) for r in chkmod.skills("conven")] == [(5073, "Convenio")] and len(chkmod.skills()) > 1000
      and chkmod.skill_ids(5073) == {5073} and {29, 350} <= chkmod.skill_ids(350)
      and chkmod.trigger_name("mob", BETEL) == "Betelgeuse" and chkmod.trigger_name("skill", 5073) == "Convenio"
      and [chkmod.effect_name(i) for i in (1142, 1402, 1183)] == ["Cometa", "Avanço Sísmico", "Pólen"],
      "checklist: a busca dos chefes e das skills do gatilho; as skills de mesmo nome valem juntas")

# o gatilho é o chefe: aparece quando ele chega, marca e desmarca com os efeitos, some quando ele morre
_CB = 61000
_cc, _cr, _ck = _boss_play([(0, fr.spawn(_CB, "mob", BETEL, "Betelgeuse", boss=2)), (500, fr.hp(600, 49))])
_c0 = _chk(_cc, _ccfg)
_boss_more(_cc, _cr, _ck, [(2000, fr.status(_CB, 1142, True, 30000, 30000)), (2500, fr.hp(601, 49))])
_c1 = _chk(_cc, _ccfg)
_boss_more(_cc, _cr, _ck, [(3000, fr.status(_CB, 1402, True, 20000, 20000)), (4000, fr.status(_CB, 1183, True, 0, 0)),
                           (4500, fr.hp(600, 49))])
_c2 = _chk(_cc, _ccfg)
_boss_more(_cc, _cr, _ck, [(20000, fr.status(_CB, 1402, False)), (20500, fr.hp(601, 49))])
_c3 = _chk(_cc, _ccfg)
check(_c0 == ("mob", ("mob", _CB), "Betelgeuse", 0, False, None, [(1142, False, None), (1402, False, None), (1183, False, None)])
      and _c1 == ("mob", ("mob", _CB), "Betelgeuse", 1, False, None, [(1142, True, 29500), (1402, False, None), (1183, False, None)])
      and _c2 == ("mob", ("mob", _CB), "Betelgeuse", 3, True, None, [(1142, True, 27500), (1402, True, 18500), (1183, True, None)])
      and _c3 == ("mob", ("mob", _CB), "Betelgeuse", 2, False, None, [(1142, True, 11500), (1402, False, None), (1183, True, None)]),
      "checklist do chefe: aparece quando o chefe chega (0/3), marca cada efeito que cai nele com o tempo que falta, "
      "completa com os três e desmarca o que acabou -> %s" % (_c3,))
_boss_more(_cc, _cr, _ck, [(100000, fr.hp(600, 49))])
_c4 = _chk(_cc, _ccfg)
_boss_more(_cc, _cr, _ck, [(101000, fr.status(_CB, 1183, False)), (101500, fr.hp(601, 49))])
_c5 = _chk(_cc, _ccfg)
_boss_more(_cc, _cr, _ck, [(102000, fr.skill_damage(ME, _CB, 1000000, skill=5470, hits=1)), (102500, fr.hp(600, 49))])
_c6 = _chk(_cc, _ccfg)
check(_c4 is not None and _c4[3] == 1 and _c5 is None and _c6 is not None and _c6[3] == 0,
      "checklist do chefe: parado há mais de %d s, o chefe só mantém o cartão com um efeito da lista nele; sem "
      "efeito e sem golpe o cartão sai, e volta no primeiro golpe" % (chkmod.APPEAR_MS // 1000))
_boss_more(_cc, _cr, _ck, [(110000, fr.vanish(_CB, 1)), (112000, fr.hp(601, 49))])
_c7 = _chk(_cc, _ccfg)
_boss_more(_cc, _cr, _ck, [(130000, fr.hp(600, 49))])
_c8 = _chk(_cc, _ccfg)
_boss_more(_cc, _cr, _ck, [(131000, fr.spawn(_CB + 1, "mob", BETEL, "Betelgeuse", boss=2)), (131500, fr.hp(601, 49))])
_c9 = _chk(_cc, _ccfg)
check(_c7 is not None and _c8 is None and _c9 is not None and _c9[1] == ("mob", _CB + 1)
      and chkmod.state(_cc, chkmod.lists(dict(checklists=[dict(r, on=False) for r in chkmod.lists(_ccfg)]))) is None
      and chkmod.state(_cc, []) is None and chkmod.state(None, chkmod.lists(_ccfg)) is None,
      "checklist do chefe: na troca de fase do Betelgeuse o cartão fica; morto de vez, sai; outro Betelgeuse é outra "
      "luta (o cartão fechado volta); a lista desligada não aparece")

# o gatilho é uma skill de quem grava: abre no uso, olha os buffs em quem grava e fecha sozinho
_ccfg2 = {}
[chkmod.toggle(_ccfg2, "skill", 5073, i) for i in (10, 12)]
_cc, _cr, _ck = _boss_play([(0, fr.spawn(2002, "pc", 4063, "Bruna")), (500, fr.hp(600, 49)),
                            (800, fr.skill_use(2002, 2002, 5073))])
_s0 = _chk(_cc, _ccfg2)
_boss_more(_cc, _cr, _ck, [(1000, fr.skill_use(ME, ME, 5073)), (1500, fr.hp(601, 49))])
_s1 = _chk(_cc, _ccfg2)
_boss_more(_cc, _cr, _ck, [(2000, fr.status(ME, 10, True, 240000, 240000)), (2500, fr.hp(600, 49))])
_s2 = _chk(_cc, _ccfg2)
_boss_more(_cc, _cr, _ck, [(3000, fr.status(ME, 12, True, 240000, 240000)), (3500, fr.hp(601, 49))])
_s3 = _chk(_cc, _ccfg2)
_boss_more(_cc, _cr, _ck, [(8000, fr.hp(600, 49))])
_s4 = _chk(_cc, _ccfg2)
_ccfg2k = dict(checklists=[dict(r) for r in chkmod.lists(_ccfg2)])
_keep_ok = chkmod.set_field(_ccfg2k, "skill", 5073, "keep", True)
_s4k = _chk(_cc, _ccfg2k)
check(_s0 is None
      and _s1 == ("skill", ("skill", 5073, 1000), "Convenio", 0, False, 29500, [(10, False, None), (12, False, None)])
      and _s2 == ("skill", ("skill", 5073, 1000), "Convenio", 1, False, 28500, [(10, True, 239500), (12, False, None)])
      and _s3 == ("skill", ("skill", 5073, 1000), "Convenio", 2, True, 4000, [(10, True, 238500), (12, True, 239500)])
      and _s4 is None,
      "checklist de skill: a skill usada por outro jogador não abre; usada por quem grava, abre por 30 s olhando os "
      "buffs em quem grava; completo, fica mais %d s e fecha -> %s" % (chkmod.DONE_KEEP_MS // 1000, _s3))
_boss_more(_cc, _cr, _ck, [(20000, fr.skill_use(ME, ME, 5073)), (20500, fr.hp(601, 49))])
_s5 = _chk(_cc, _ccfg2)
_boss_more(_cc, _cr, _ck, [(26000, fr.status(ME, 12, False)), (26500, fr.hp(600, 49))])
_s6 = _chk(_cc, _ccfg2)
_boss_more(_cc, _cr, _ck, [(51000, fr.hp(601, 49))])
_s7 = _chk(_cc, _ccfg2)
_s7k = _chk(_cc, _ccfg2k)
_ckm = {}
chkmod.toggle(_ckm, "mob", BETEL, 10)
check(_keep_ok and chkmod.lists(_ccfg2k)[0]["keep"] is True and chkmod.lists(_ccfg2)[0]["keep"] is False
      and _s4 is None and _s4k is not None and _s4k[3:6] == (2, True, 23000) and _s7k is None
      and not chkmod.set_field(_ckm, "mob", BETEL, "keep", True) and chkmod.lists(_ckm)[0]["keep"] is False
      and chkmod.lists(dict(checklists=[dict(kind="mob", id=BETEL, effects=[10], keep=True)]))[0]["keep"] is False,
      "checklist de skill com 'Manter aberto depois de completar': completo há mais de 4 s segue na tela com o tempo "
      "que falta da duração escolhida, e some no fim dela; desligada (o padrão) fecha como antes; no de chefe a "
      "opção não existe -> %s" % (_s4k,))
check(_s5 is not None and _s5[1] == ("skill", 5073, 20000) and _s5[4] and _s5[5] == 4000
      and _s6 is not None and _s6[3:6] == (1, False, 23500) and _s7 is None,
      "checklist de skill: cada uso é um cartão novo; um buff perdido dentro do tempo traz o cartão de volta, e "
      "passado o tempo escolhido ele fecha")

# a skill olhando o alvo, e os dois gatilhos valendo: o da skill vai na frente
_ccfg3 = {}
[chkmod.toggle(_ccfg3, "mob", BETEL, i) for i in (1142, 1402)]
chkmod.toggle(_ccfg3, "skill", 5073, 1142)
chkmod.set_field(_ccfg3, "skill", 5073, "where", "target")
chkmod.set_field(_ccfg3, "skill", 5073, "secs", 10)
_cev = [(0, fr.spawn(_CB, "mob", BETEL, "Betelgeuse", boss=2)), (500, fr.hp(600, 49)),
        (1000, fr.skill_damage(ME, _CB, 1000000, skill=5470, hits=1)), (1500, fr.hp(601, 49))]
_cev2 = [(2000, fr.skill_use(ME, ME, 5073)), (2500, fr.hp(600, 49)),
         (3000, fr.status(_CB, 1142, True, 30000, 30000)), (3500, fr.hp(601, 49))]
_cc, _cr, _ck = _boss_play(_cev)
_t0 = _chk(_cc, _ccfg3)
_boss_more(_cc, _cr, _ck, _cev2[:2])
_t1 = _chk(_cc, _ccfg3)
_boss_more(_cc, _cr, _ck, _cev2[2:])
_t2 = _chk(_cc, _ccfg3)
_boss_more(_cc, _cr, _ck, [(8000, fr.hp(600, 49))])
_t3 = _chk(_cc, _ccfg3)
_cc2 = _boss_play(_cev + _cev2)[0]
check(_t0 is not None and _t0[0] == "mob" and _t0[3] == 0
      and _t1 == ("skill", ("skill", 5073, 2000), "Convenio", 0, False, 9500, [(1142, False, None)])
      and _t2 == ("skill", ("skill", 5073, 2000), "Convenio", 1, True, 4000, [(1142, True, 29500)])
      and _t3 == ("mob", ("mob", _CB), "Betelgeuse", 1, False, None, [(1142, True, 25000), (1402, False, None)])
      and _chk(_cc2, _ccfg3) == _t2,
      "checklist: com os dois gatilhos valendo aparece o da skill (olhando o chefe da luta quando é \"no alvo\"); "
      "fechado, volta o do chefe; lida de uma vez ou aos poucos a gravação dá o mesmo -> %s" % (_t3,))

# o widget: a primeira leitura não toca nem anima; cada marca nova anima e toca; fechado, fica calado até outro uso
chkmod.set_field(_ccfg2, "skill", 5073, "tick", _sndm.KEYS[0])
chkmod.set_field(_ccfg2, "skill", 5073, "done", _sndm.KEYS[1])
_csnd, _cerr, _cjobs = [], [], []
_capp = types.SimpleNamespace(cfg=_ccfg2, checklist=None, dirty=False, _chk_job=None,
                              play_fx_sound=lambda v: _csnd.append(v[0]), log_error=lambda *a: _cerr.append(a[1]),
                              root=types.SimpleNamespace(after=lambda ms, fn: _cjobs.append(ms) or "job"))
_cc, _cr, _ck = _boss_play([(500, fr.hp(600, 49)), (900, fr.status(ME, 10, True, 240000, 240000)),
                            (1000, fr.skill_use(ME, ME, 5073)), (1500, fr.hp(601, 49))])
ui_checklist.watch(_capp, _cc, 100.0)
_w0 = (_capp.checklist["n"], dict(_capp.checklist["marks"]), list(_csnd), _capp.dirty, ui_checklist.moving(_capp, 100.0))
_boss_more(_cc, _cr, _ck, [(2000, fr.status(ME, 12, True, 240000, 240000)), (2500, fr.hp(600, 49))])
ui_checklist.watch(_capp, _cc, 101.0)
_w1 = (_capp.checklist["n"], dict(_capp.checklist["marks"]), list(_csnd), _capp.checklist["done_at"],
       ui_checklist.moving(_capp, 101.2), ui_checklist.moving(_capp, 101.0 + ui_checklist.DONE_S + 0.1), list(_cjobs))
check(_w0 == (1, {}, [], True, False)
      and _w1 == (2, {12: ("on", 101.0)}, [_sndm.KEYS[1]], 101.0, True, False, [ui_checklist.FRAME_MS]) and not _cerr,
      "checklist no widget: o efeito que já estava ao abrir não anima nem toca; a marca nova anima, e quando ela "
      "completa a lista toca o som de completar (uma vez) -> %s %s" % (_w0, _w1))
_capp._chk_job = None
_boss_more(_cc, _cr, _ck, [(3000, fr.status(ME, 12, False)), (3100, fr.hp(601, 49))])
ui_checklist.watch(_capp, _cc, 102.0)
_boss_more(_cc, _cr, _ck, [(3200, fr.status(ME, 12, True, 240000, 240000)), (3300, fr.hp(600, 49))])
del _csnd[:]
ui_checklist.watch(_capp, _cc, 103.0)
_w2 = (list(_csnd), _capp.checklist["marks"].get(12))
ui_checklist.close(_capp)
_boss_more(_cc, _cr, _ck, [(3400, fr.status(ME, 12, False)), (3500, fr.status(ME, 10, False)), (3600, fr.hp(601, 49))])
ui_checklist.watch(_capp, _cc, 104.0)
_boss_more(_cc, _cr, _ck, [(3700, fr.status(ME, 12, True, 240000, 240000)), (3800, fr.hp(600, 49))])
del _csnd[:]
ui_checklist.watch(_capp, _cc, 105.0)
_w3 = (list(_csnd), _capp.checklist["closed"], ui_checklist.moving(_capp, 105.0))
_boss_more(_cc, _cr, _ck, [(5000, fr.skill_use(ME, ME, 5073)), (5100, fr.hp(601, 49))])
ui_checklist.watch(_capp, _cc, 106.0)
_w4 = (_capp.checklist["closed"], _capp.checklist["key"])
_cc.finished = True
ui_checklist.watch(_capp, _cc, 107.0)
_w5 = _capp.checklist
_cc.finished = False
_capp.cfg = {}
ui_checklist.watch(_capp, _cc, 108.0)
check(_w2 == ([_sndm.KEYS[1]], ("on", 103.0)) and _w3 == ([], True, False) and _w4 == (False, ("skill", 5073, 5000))
      and _w5 is None and _capp.checklist is None and not _cerr,
      "checklist no widget: perder um efeito e pôr de novo completa (e toca) outra vez; fechado no ✕ fica calado "
      "até o próximo uso; gravação terminada ou sem lista nenhuma, não há cartão -> %s %s %s" % (_w2, _w3, _w4))
_cs0, _cs1, _cs2 = (ui_checklist.sample(["a", "b", "c"], el, 100.0) for el in (0.5, 2.0, 4.0))
_cha = types.SimpleNamespace(s=1.0, cfg=dict(rows=8), tracker_n=0, rows_y0=lambda: 102)
_chb = types.SimpleNamespace(s=1.0, cfg=dict(rows=3), tracker_n=0, rows_y0=lambda: 102)
check((_cs0["n"], _cs0["done"], _cs1["n"], _cs2["n"], _cs2["done"]) == (0, False, 1, 3, True)
      and abs(_cs2["done_at"] - 99.9) < 1e-6 and set(_cs2["marks"]) == {0, 1, 2}
      and ui_checklist.height(_cha, 3) == (1, 3, 72.0) and ui_checklist.height(_cha, 10) == (2, 5, 104.0)
      and ui_checklist.height(_chb, 2) == (1, 2, 56.0) and ui_checklist.height(_chb, 10) == (2, 5, 104.0)
      and ui_checklist.height(_chb, 1) == (1, 1, 40.0),
      "checklist no widget: o exemplo da prévia marca um efeito de cada vez e completa; o cartão usa duas colunas "
      "quando uma não cabe nas linhas -> %s %s" % (ui_checklist.height(_cha, 10), ui_checklist.height(_chb, 10)))

# --- 2.5.0-teste11: skill de deslocamento não é golpe, um Aumentar Agilidade só, o letreiro dos avisos -------------
# a divisão do tempo: o golpe é luta, a skill que só desloca é andar; cada um vale até o instante seguinte
_fk11 = _ty10.SimpleNamespace(me=1, act_t=[1000, 2000, 6000], hop_t=[3000, 4000, 5000, 20000], pos_t={1: []},
                              pos_ev={1: []}, speed={1: 150}, death_log=[])
_fk11b = _ty10.SimpleNamespace(me=1, act_t=[1000], hop_t=[12000], pos_t={1: []}, pos_ev={1: []}, speed={1: 150},
                               death_log=[(10000, 1)])
_sp11, _sp11b = rowinfo.time_split(_fk11, 0, 30000), rowinfo.time_split(_fk11b, 0, 30000)
check(_sp11 == dict(fight=2500, walk=3500, dead=0, idle=24000)
      and _sp11b == dict(fight=500, walk=500, dead=2000, idle=27000)
      and rowinfo.time_split(_fk11, 2500, 5500) == dict(fight=500, walk=2500, dead=0, idle=0),
      "divisão do tempo: a skill de deslocamento entre dois golpes conta como andar (antes era tudo luta) e quem "
      "morreu volta a agir também com ela -> %s %s" % (_sp11, _sp11b))
_ev11 = [(1000, fr.spawn(30000, "mob", 1002, "Poring")),
         (2000, fr.cast(ME, ME, 264, 0)), (2600, fr.skill_damage(ME, 30000, 100)),
         (3400, fr.cast(ME, ME, 264, 0)), (3500, fr.skill_use(ME, ME, 26)), (4200, fr.cast(ME, ME, 2564, 0)),
         (4800, fr.skill_use(ME, 30000, 5244)), (9000, fr.cast(ME, 30000, 5244, 0))]
_c11 = combat_of(fr.build(ME, _ev11)[0])
_sp11c = rowinfo.time_split(_c11, 0, 10000)
check(_c11.hop_t == [2000, 3400, 3500, 4200] and _c11.act_t == [2600, 4800, 9000]
      and _sp11c["fight"] == (3400 - 2600) + 500 + 500 and _sp11c["walk"] == (2600 - 2000) + (4800 - 3400)
      and all(meter.skill_name(i) for i in meter.MOVE_SKILLS) and 5244 not in meter.MOVE_SKILLS
      and meter.skill_name(264) == "Passo Etéreo" and meter.skill_name(426) == "Salto"
      and meter.skill_name(2564) == "Salto Etéreo",
      "medidor: Passo Etéreo, Teleporte e Salto Etéreo (conjurados ou usados) vão para a lista do deslocamento e o "
      "ataque para a dos golpes -> %s %s %s" % (_c11.hop_t, _c11.act_t, _sp11c))
# o catálogo: os dois códigos do "Aumentar Agilidade" (12, do Noviço; 99, o dos monstros) são uma entrada só
_ag11 = [r for r in cardmod.search("aumentar agilidade") if r["kind"] == "status" and r["name"] == "Aumentar Agilidade"]
_nm11 = collections.Counter(r["name"] for r in cardmod.catalog()
                            if r["kind"] == "status" and r["group"] not in ("Debuff no alvo", "Consumível"))
check(len(_ag11) == 1 and {12, 99} <= set(_ag11[0]["ids"]) and _ag11[0]["id"] == 12
      and _ag11[0]["group"] == "Buff de grupo" and cardmod.entry("status", 99) is _ag11[0]
      and not [n for n, k in _nm11.items() if k > 1]
      and chkmod.lists(dict(checklists=[dict(kind="skill", id=5282, effects=[99, 12])]))[0]["effects"] == [12],
      "catálogo: um Aumentar Agilidade só, que vê o do Noviço e o dos monstros; a lista que tinha os dois fica com "
      "um -> %s %s" % ([(r["id"], r["ids"], r["group"]) for r in _ag11], [n for n, k in _nm11.items() if k > 1]))
check(dict(blive.ROWS)[blive.HP] == "HP do chefe (estimado)" and cardmod.entry("boss", blive.HP)["name"] == "HP do chefe (estimado)"
      and blive.SHORT[blive.HP] == "HP",
      "chefe em tempo real: o HP diz na lista que é estimado (na linha do widget segue \"HP\", com o ~)")
# o letreiro dos avisos: opção desligada por padrão; ligado, o aviso fica até o texto passar duas vezes
_cfg11 = {}
_app11 = types.SimpleNamespace(cfg=_cfg11, alert=None, dirty=False, save=lambda: None, H=400, W=300, s=1.0)
_n11 = ui_multi.marquee_need(400, 290, 490, 55.0)
check(not ui_multi.marquee_on(_cfg11) and ui_multi.alert_s(_app11) == ui_multi.ALERT_S
      and ui_multi.draw_marquee(_app11, 370) is False and _app11.multi_marq is None
      and abs(_n11 - (290 + 400 + 490) / 55.0) < 1e-9,
      "letreiro dos avisos: desligado por padrão (o aviso segue só no rodapé, 15 s) -> %s" % _n11)
ui_multi.toggle_marquee(_app11)
_ex11 = _app11.alert
_app11.multi_marq_need = _n11
_long11 = ui_multi.alert_s(_app11)
_app11.multi_marq_need = 500.0
check(ui_multi.marquee_on(_cfg11) and _cfg11["multi"]["marquee"] is True and _ex11[1] == "sale"
      and _ex11[0].startswith("Exemplo") and abs(_long11 - _n11) < 1e-9 and _long11 > ui_multi.ALERT_S
      and ui_multi.alert_s(_app11) == ui_multi.MARQ_MAX_S,
      "letreiro dos avisos: ao ligar passa um exemplo; o aviso dura o tempo de o texto passar duas vezes, no "
      "máximo 45 s -> %.1f s" % _long11)
_app11.alert = ("Bruna vendeu 3 itens", "death", time.time())
check(ui_multi.draw_marquee(_app11, 370) is False,
      "letreiro dos avisos: só os avisos dos jogos abertos passam nele (os outros seguem no rodapé)")
ui_multi.toggle_marquee(_app11)
check(not ui_multi.marquee_on(_cfg11) and ui_multi.alert_s(_app11) == ui_multi.ALERT_S,
      "letreiro dos avisos: desligar volta ao aviso de 15 s no rodapé")

# --- todo texto da interface tem tradução -------------------------------------
import ast  # noqa: E402
import i18n  # noqa: E402
untranslated = ["multi.py: %s" % n for _k, n in multimod.EVENTS if n not in i18n.CATALOG]
untranslated += ["bosslive.py: %s" % n for n in [n for _i, n in blive.ROWS] + list(blive.SHORT.values())
                 if n not in i18n.CATALOG]
untranslated += ["cards.py: %s" % n for n in cardmod.GROUPS if n not in i18n.CATALOG]
untranslated += ["ui_checklist.py: %s" % n for n in list(ui_checklist.FX_HEAD.values()) if n not in i18n.CATALOG]
untranslated += ["ui_checklist.py: %s" % n for n in [t for _k, t in ui_checklist.TRIGGERS] + [ui_checklist.NONE]
                 + list(chkmod.WHERE_TEXT.values()) if n not in i18n.CATALOG]
for name in sorted(os.listdir(os.path.join(HERE, ".."))):
    if name.endswith(".py"):
        tree = ast.parse(open(os.path.join(HERE, "..", name), encoding="utf-8").read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "_" and node.args:
                a = node.args[0]
                if isinstance(a, ast.Constant) and isinstance(a.value, str) and a.value not in i18n.CATALOG:
                    untranslated.append("%s: %s" % (name, a.value[:60]))
untranslated += ["sprites.py: %s" % n for _a, n in sprites.ACTIONS + sprites.HEAD_DIRS if n not in i18n.CATALOG]
untranslated += ["xp.py: %s" % n for n in [b["name"] for b in xpmod.BONUSES] + [m for m, _p in xpmod.MANUALS]
                 if n not in i18n.CATALOG]
check(not untranslated, "textos sem tradução para EN/ES: %s" % (untranslated or "nenhum"))

# --- replays reais do usuario (se existirem) ----------------------------------
for path, who, expected in LOCAL.get("totals", []):
    if not os.path.isfile(path):
        print("pula  %s (nao encontrado)" % path)
        continue
    rf = meter.ReplayFile(path)
    rf.poll(max_bytes=1 << 30)
    snap = rf.combat.snapshot(session=True)
    got = next((p["total"] for p in snap["players"] if p["name"] == who), None)
    check(got == expected, "%s: %s = %s" % (os.path.basename(path), who, full(got or 0)))

print("\n%s" % ("TUDO OK" if not failures else "%d FALHA(S)" % failures))
sys.exit(1 if failures else 0)
