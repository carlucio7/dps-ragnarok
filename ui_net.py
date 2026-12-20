# -*- coding: utf-8 -*-
"""A captura de rede (teste) no widget: ligar e desligar o processo de captura (netrun), seguir a sessão certa
quando há mais de um jogo aberto, a linha de estado do rodapé, o menu e as janelas (relatório, exportar, converter).

O widget não captura nada: ele só abre o processo de captura e segue os .rrf que esse processo escreve, do mesmo
jeito que segue uma gravação do jogo. Com a captura ligada, a sessão da rede tem preferência sobre uma gravação que
o jogo esteja fazendo ao mesmo tempo.
"""

import json
import os
import shutil
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import netcap
import netrun
from i18n import _
from netsession import WHY_RESTART

CHECK_S = 1.0                 # de quanto em quanto tempo o widget lê o estado da captura
START_WAIT_S = 30.0           # depois de mandar ligar: quanto esperar o processo dar sinal (a pergunta do Windows)
STOP_WAIT_S = 8.0             # depois de mandar parar: quanto esperar o processo fechar as sessões e sair
TOGGLE_S = 0.8                # dois cliques seguidos no botão do rodapé (um clique duplo) valem um só
HEAL_MAX = 3                  # vezes que o widget religa sozinho uma captura que parou sem ninguém pedir
GONE_TICKS = 3                # leituras seguidas sem o jogo escolhido na lista de processos para dá-lo como fechado
LOST_S = 20.0                 # o estado da captura sumido por menos que isto, com o processo dela de pé: ela só está
                              # ocupada (ou a leitura caiu na hora em que o arquivo era regravado); não parou
NPCAP_URL = "https://npcap.com/#download"      # a página do Npcap, na parte do instalador
NPCAP_POLL_MS = 1500          # com a janela do Npcap aberta: de quanto em quanto tempo olhar se ele foi instalado
CLEAN = (("padrao", "Compactar depois de 2 dias; apagar depois de 30 dias ou acima de 2 GB"),
         ("compactar", "Só compactar depois de 2 dias (nunca apagar)"), ("nada", "Não mexer"))


def init(app, cfg_dir, auto=True):
    # client: o jogo aberto (processo) que o widget segue, de sessão em sessão; auto: a pessoa escolheu "o mais
    # ativo"; asked: a lista de personagens já foi respondida; stopping: mandou parar e o processo ainda está
    # fechando (até quando esperar); again: ligar de novo assim que ele acabar; clicked: o último clique no botão
    # soft: o jogo escolhido foi só o único aberto (follow): o personagem guardado de outra vez passa na frente dele
    app.net = dict(dir=cfg_dir, st=None, at=0.0, starting=0.0, msg="", choice=None, busy="", client=None, auto=False,
                   asked=False, stopping=0.0, again=False, clicked=0.0, heals=0, soft=False)
    if auto and app.cfg.get("net_on"):
        start(app, ask=False)


def running(app):
    """A captura está rodando (ou acabou de ser ligada e ainda não deu sinal)? Depois de mandar parar, não: o botão
    do rodapé já vira o de ligar, mesmo com o processo ainda fechando as sessões."""
    n = getattr(app, "net", None)
    return bool(n and (n["starting"] or (n["st"] is not None and not n["stopping"])))


def ckey(s):
    """De qual jogo aberto é a sessão `s` (uma linha do estado da captura): o processo do jogo. O widget segue o
    jogo, e não só a sessão: trocar de personagem no mesmo jogo continua nele, sem pular para outro jogo aberto.
    Sem o processo (captura tocada de arquivo, estado de uma versão antiga), cada sessão é um jogo."""
    return s.get("client") or "s:" + os.path.normcase(s.get("path") or "")


def _rate(s):
    return (s.get("rate") or 0, s.get("started") or 0)


def follow(n, want, st, live):
    """Qual sessão o widget mostra: o caminho dela, ou None. `live`: {caminho: linha} das sessões abertas.

    1. Com um jogo escolhido (n["client"]): a sessão aberta dele, a mais nova. Sem nenhuma (o jogo está na tela de
       personagens), fica na que acabou, à espera da próxima dele; só quando o jogo fecha a escolha acaba.
    2. A pessoa escolheu "o mais ativo": o que mais recebe pacotes, sem ficar pulando (só troca quando outro está
       bem mais ativo).
    3. Sem escolha: o personagem guardado de outra vez, se está aberto, ou o único jogo aberto; o jogo dele passa a
       ser o escolhido. Com mais de um e nenhuma escolha, a lista aparece (picker); até lá, o que já estava."""
    held = n.get("client")
    if held is not None and n.get("soft") and want:
        # o jogo foi escolhido só por ser o único aberto (ou o primeiro que a captura reconheceu depois de religar):
        # o personagem guardado de outra vez, quando aparece em outro jogo, passa na frente. Antes o widget ficava
        # preso no primeiro, sem perguntar (a lista não aparece com o personagem guardado aberto)
        saved = next((s for s in live.values() if s.get("name") == want and ckey(s) != held), None)
        if saved is not None:
            held = n["client"] = ckey(saved)
            n["soft"], n["asked"], n["gone"] = False, True, 0
    if held is not None:
        mine = [s for s in live.values() if ckey(s) == held]
        if mine:
            n["gone"] = 0
            return max(mine, key=lambda s: s.get("started") or 0)["path"]
        clients = st.get("clients")
        if isinstance(clients, list):
            # uma leitura sem o jogo não basta (a lista de processos do Windows pode falhar uma vez): sem isso o
            # widget soltaria a escolha e pularia para o personagem de outro jogo
            n["gone"] = 0 if held in clients else (n.get("gone") or 0) + 1
            if n["gone"] < GONE_TICKS:
                return n["choice"]
        n["client"] = None                        # o jogo fechou: quem seguir volta a ser pergunta
        n["asked"] = False
        n["gone"] = 0
        n["soft"] = False
    if not live:
        return n["choice"]
    cur = live.get(os.path.normcase(n["choice"])) if n["choice"] else None
    if n.get("auto"):
        best = max(live.values(), key=_rate)
        pick = cur if cur is not None and ((cur.get("rate") or 0) * 5 >= (best.get("rate") or 0)) else best
        return pick["path"]
    named = next((s for s in live.values() if want and s.get("name") == want), None)
    if named is not None:
        n["asked"] = True                         # a escolha de outra vez vale: não pergunta de novo
        n["soft"] = False
    elif len(live) == 1:
        named = next(iter(live.values()))
        n["soft"] = True                          # provisória: vale até o personagem guardado aparecer
    if named is not None:
        n["client"] = ckey(named)
        return named["path"]
    return (cur or max(live.values(), key=_rate))["path"]


def _lost(n, now):
    """O estado da captura não veio nesta leitura: ela parou mesmo? Sim se ela mesma escreveu que parou, se o
    processo dela acabou, ou se o estado está sumido há LOST_S. Uma leitura só sem o estado não basta (o arquivo é
    regravado a cada segundo e a leitura pode cair bem na troca; a captura pode passar uns segundos ocupada): o
    widget dava as sessões por acabadas e o resumo da sessão aparecia no meio do jogo (o usuário, 2026-12-08, numa
    sessão de produção de 1 h 30)."""
    last = netrun.last_status(n["dir"])
    if last is not None and last.get("stopped"):
        return True
    if now - n.get("ok_at", 0.0) >= LOST_S:
        return True
    return not netrun.pid_alive((n["st"] or {}).get("pid"))


def tick(app, now):
    """Lê o estado que o processo de captura escreveu e diz ao Watcher o que seguir."""
    n = app.net
    if now - n["at"] < CHECK_S:
        return
    n["at"] = now
    st = netrun.status(n["dir"], now)
    asked = bool(n["stopping"])                   # mandaram parar: aí o estado sumir é a parada mesmo
    if n["stopping"]:
        # mandou parar: até o processo dizer que parou, o widget não mexe em nada (os últimos pacotes ainda entram
        # nos arquivos). Se pediram para ligar de novo nesse meio, liga assim que ele acabar
        if st is not None and now < n["stopping"]:
            return
        n["stopping"] = 0.0
        if st is None and n["again"]:
            n["again"] = False
            _launch(app)
            st = None
        n["again"] = False
        app.dirty = True
    if st is not None:
        n["ok_at"] = now
    elif n["st"] is not None and not asked and not _lost(n, now):
        return                                    # uma leitura sem o estado não é a captura parando
    was, n["st"] = n["st"], st
    w = app.watcher
    if st is None:
        if w.net_dir is not None or w.net_live or w.net_choice:
            w.net_closed |= w.net_live              # a captura parou: as sessões dela acabaram
            w.net_dir, w.net_live, w.net_choice = None, set(), None
            w.refresh_folders()
        if n["starting"] and now > n["starting"]:
            n["starting"] = 0.0
            last = netrun.last_status(n["dir"]) or {}
            n["msg"] = "; ".join(last.get("errors") or []) or _("a captura não começou (o Windows não liberou?)")
            app.dirty = True
        if was is not None:
            n["choice"] = None
            app.dirty = True
            if app.cfg.get("net_on") and not n["starting"]:
                # parou sem ninguém pedir (o processo caiu, ou era de um widget que já fechou): liga de novo,
                # desde que isso não faça o Windows perguntar nada
                if n["heals"] < HEAL_MAX and not netrun.needs_admin():
                    n["heals"] += 1
                    _launch(app)
                else:
                    n["msg"] = _("a captura parou sozinha: ligue de novo no botão")
        return
    if n["starting"]:
        n["starting"], n["msg"] = 0.0, ""
        app.dirty = True
    if w.net_dir != st.get("out"):
        w.net_dir = st.get("out")
        w.refresh_folders()
    live = {os.path.normcase(s["path"]): s for s in st.get("sessions") or () if s.get("path") and not s.get("ended")}
    w.net_closed = (w.net_closed | w.net_live) - set(live)
    w.net_live = set(live)
    if len(live) != n.get("seen_live"):           # entrou ou saiu um jogo: a lista (se à mostra) muda
        n["seen_live"] = len(live)
        app.dirty = True
    choice = follow(n, app.cfg.get("net_follow") or "", st, live)
    if choice != n["choice"] or (st.get("errors") or []) != ((was or {}).get("errors") or []):
        app.dirty = True
    n["choice"] = choice
    w.net_choice = choice


def button(app, on):
    """O botão do rodapé: ▶ liga, ■ para. O segundo clique de um clique duplo cairia no botão já trocado e
    desfaria o primeiro (nos registros de 2026-12-02 a captura ligou e parou 2 s depois): não vale."""
    n = app.net
    now = time.time()
    if now - n["clicked"] < TOGGLE_S:
        return
    n["clicked"] = now
    if on:
        start(app)
    else:
        stop(app)


def start(app, ask=True):
    n = app.net
    if n["stopping"] or (netrun.status(n["dir"]) is not None and netrun.stopping(n["dir"])):
        # a captura anterior ainda está fechando (parar e ligar em seguida, ou fechar o programa e abrir de novo):
        # liga assim que ela acabar, em vez de achar que já está ligada
        n["stopping"] = n["stopping"] or time.time() + STOP_WAIT_S
        n["again"] = True
        n["starting"] = time.time() + START_WAIT_S
        n["msg"] = ""
        n["at"] = 0.0
        app.cfg["net_on"] = True
        app.save()
        app.dirty = True
        return True
    if netrun.status(n["dir"]) is not None:
        if not app.cfg.get("net_on"):
            app.cfg["net_on"] = True
            app.save()
        return True
    if ask and not app.cfg.get("net_seen"):
        ok = messagebox.askokcancel(
            _("Captura de rede (teste)"),
            _("Com a captura de rede o Replay Master lê o que o servidor manda para o jogo direto da rede, sem "
              "precisar gravar replay.\n\n"
              "• Só lê: não envia nada e não mexe no jogo nem na memória dele.\n"
              "• Precisa do Npcap, um driver gratuito. Se ele faltar, o programa mostra onde baixar.\n"
              "• É um teste: o jogo tem antitrapaça e as regras do servidor não falam de programas assim. O uso é "
              "por sua conta.\n\nLigar agora?"), parent=app.root)
        if not ok:
            return False
        app.cfg["net_seen"] = True
        app.save()
    if ask and npcap_state() == "falta":
        # sem o Npcap não há captura: a janela que explica, leva à página dele e nota a instalação (o programa
        # ligando sozinho, ao abrir, só deixa o recado no rodapé: _launch)
        npcap_help(app, go=True)
        return False
    n["heals"] = 0
    return _launch(app)


def _launch(app):
    """Abre o processo de captura. Quem o widget seguia (o jogo escolhido) continua valendo: a captura nova reconhece
    as conexões que a anterior seguia, e a sessão do mesmo personagem volta em seguida."""
    n = app.net
    if npcap_state() == "falta":                  # sem o Npcap não há o que abrir
        n["starting"] = 0.0
        n["msg"] = _("falta o Npcap (clique em ▶)")
        app.dirty = True
        return False
    if not netrun.start(n["dir"]):
        n["starting"] = 0.0
        n["msg"] = _("o Windows não liberou a captura como administrador")
        app.dirty = True
        return False
    n["starting"] = time.time() + START_WAIT_S
    n["msg"] = ""
    n["at"] = 0.0
    if not app.cfg.get("net_on"):
        app.cfg["net_on"] = True
        app.save()
    app.dirty = True
    return True


def stop(app):
    n = app.net
    alive = netrun.status(n["dir"]) is not None
    netrun.stop(n["dir"])
    n["starting"] = 0.0
    n["again"] = False
    n["msg"] = ""
    # o processo leva um instante para fechar as sessões: até ele dizer que parou, o widget espera (tick)
    n["stopping"] = time.time() + STOP_WAIT_S if alive else 0.0
    n["at"] = 0.0
    app.cfg["net_on"] = False
    app.save()
    app.dirty = True


def toggle(app):
    if running(app):
        stop(app)
    else:
        start(app)


def close(app):
    """O widget está fechando: a captura para junto (ela também para sozinha quando o widget some)."""
    n = getattr(app, "net", None)
    if n and (n["st"] is not None or n["starting"]):
        netrun.stop(n["dir"])


def current(app):
    """A sessão da rede que o widget está mostrando agora (a linha do estado dela), ou None."""
    n = getattr(app, "net", None)
    f = app.watcher.file
    if not n or n["st"] is None or f is None:
        return None
    key = os.path.normcase(f.path)
    return next((s for s in n["st"].get("sessions") or () if s.get("path") and os.path.normcase(s["path"]) == key), None)


def sessions(app):
    """As sessões que a captura está lendo agora, uma por jogo aberto com personagem (na ordem em que começaram)."""
    n = getattr(app, "net", None)
    st = n["st"] if n and not n.get("stopping") else None
    if not st:
        return []
    return sorted((s for s in st.get("sessions") or () if s.get("path") and not s.get("ended")),
                  key=lambda s: s.get("started") or 0)


def label(s):
    """Como um personagem aparece na lista: nome (se o jogo já disse), classe, nível e mapa."""
    import meter
    parts = [s.get("name") or _("(sem nome ainda)")]
    job = meter.job_name(s["job"]) if s.get("job") else None
    if job:
        parts.append(job + ((" %d" % s["level"]) if s.get("level") else ""))
    if s.get("map"):
        parts.append(s["map"])
    return " · ".join(parts)


def pick_items(app):
    """A lista de escolha: [(chave, texto, é o escolhido?)], um por personagem e, no fim, "o mais ativo"."""
    n = app.net
    live = sessions(app)
    want = app.cfg.get("net_follow") or ""
    held = n.get("client")
    if held is not None:                          # o jogo escolhido: o personagem que está nele agora (se há)
        mine = [s for s in live if ckey(s) == held]
        chosen = os.path.normcase(max(mine, key=lambda s: s.get("started") or 0)["path"]) if mine else "-"
    elif n.get("auto"):
        chosen = ""
    else:
        chosen = next((os.path.normcase(s["path"]) for s in live if want and s.get("name") == want), "")
    out = [(os.path.normcase(s["path"]), label(s), os.path.normcase(s["path"]) == chosen) for s in live]
    return out + [("", _("O mais ativo (automático)"), not chosen)]


def picker(app):
    """A lista de personagens deve aparecer no widget? Com a captura lendo mais de um jogo e sem escolha feita: nem
    agora, nem guardada de outra vez para um personagem que está aberto."""
    n = getattr(app, "net", None)
    if not n or n["st"] is None or n.get("asked") or app.watcher.pinned:
        return False
    live = sessions(app)
    if len(live) < 2:
        return False
    want = app.cfg.get("net_follow") or ""
    return not (want and any(s.get("name") == want for s in live))


def choose(app, key):
    """Escolhe o personagem a acompanhar: `key` é o caminho da sessão dele ("" = o mais ativo, automático). A escolha
    é o jogo em que ele está: trocando de personagem ali, o widget segue o novo. O nome, quando o jogo já disse,
    fica guardado para as próximas vezes."""
    n = app.net
    s = next((x for x in sessions(app) if os.path.normcase(x["path"]) == key), None) if key else None
    n["client"] = ckey(s) if s is not None else None
    n["soft"] = False
    n["auto"] = s is None
    if s is not None:
        n["choice"] = s["path"]
    n["asked"] = True
    n["at"] = 0.0
    app.cfg["net_follow"] = (s.get("name") or "") if s is not None else ""
    app.save()
    app.dirty = True


def pick_menu(app, parent=None):
    """O menu do rodapé: os personagens que a captura está lendo (para trocar) e parar a captura."""
    m = app.new_menu(parent)
    items = pick_items(app)
    var = app.keep(tk.StringVar(app.root, next((k for k, _t, on in items if on), "-")))
    for key, text, _on in items:
        m.add_radiobutton(label=text, variable=var, value=key, command=lambda k=key: choose(app, k))
    cur = current(app)
    if cur is not None and not cur.get("fresh"):
        m.add_separator()
        m.add_command(label=_("Sessão parcial: a captura começou com o jogo já aberto."), state="disabled")
        m.add_command(label=_("Para a XP ser conferida, entre de novo com o personagem."), state="disabled")
    # o widget segue um personagem; os avisos (venda, Rodex, mensagem particular) vêm de todos os jogos abertos (o
    # usuário, 2026-12-19: "naquela opção ali onde que você pode travar em um personagem ... uma opção para multi-client")
    import ui_multi                   # (aqui dentro: o ui_multi também olha a captura)
    m.add_separator()
    m.add_cascade(label=_("Avisos dos jogos abertos"), menu=ui_multi.menu(app, m))
    m.add_separator()
    m.add_command(label=_("Parar a leitura pela rede"), command=lambda: stop(app))
    return m


def who_hint(app):
    """O texto do rodapé com o mouse em cima dele: quem a captura está mostrando e que o clique troca."""
    cur = current(app)
    if cur is None:
        return _("Rede: clique para escolher o personagem") if sessions(app) else None
    name = cur.get("name") or _("(sem nome ainda)")
    if not cur.get("fresh"):
        return _("Rede · %s (sessão parcial) · clique para trocar") % name
    return _("Rede · %s · clique para trocar de personagem") % name


def status_line(app, now):
    """A linha do rodapé quando a captura manda: (texto, cor, ao vivo?) ou None para a linha de sempre."""
    n = getattr(app, "net", None)
    if not n:
        return None
    t = app.t
    w = app.watcher
    if n["starting"]:
        return _("Rede: ligando a captura…"), t["muted"], False
    if n["stopping"]:
        return _("Rede: parando a captura…"), t["muted"], False
    if n["st"] is None:
        if n["msg"] and app.cfg.get("net_on"):
            return _("Rede: %s") % n["msg"], t["live"], False
        return None
    if w.pinned:
        return None
    st = n["st"]
    s = current(app)
    f = w.file
    # a sessão que acabou de nascer aparece na pasta antes de o estado da captura (escrito a cada segundo) falar dela
    fresh = (s is None and f is not None and w.net_dir and w.recording(now)
             and os.path.normcase(os.path.dirname(f.path)) == os.path.normcase(w.net_dir))
    if (s is not None and not s.get("ended")) or fresh:
        name = (s or {}).get("name") or (f.session.player if f is not None and f.ready else "") \
            or os.path.basename(f.path)
        if s is not None and s.get("moving"):
            return _("Rede · %s · trocando de servidor…") % name, t["live"], True
        return _("Rede · %s") % name, t["live"], True
    if not st.get("sources"):
        return _("Rede: %s") % ("; ".join(st.get("errors") or []) or _("nenhuma placa de rede aberta")), t["live"], False
    if not st.get("game"):
        return _("Rede ligada · abra o jogo"), t["muted"], False
    if st.get("waiting"):
        return _("Rede: use um item ou uma skill (ou troque de mapa) para o programa achar o personagem"), \
            t["live"], True
    if s is not None:
        if s.get("why") == WHY_RESTART:           # o jogo que o widget segue está escolhendo outro personagem
            return _("Rede · %s · na tela de personagens") % (s.get("name") or _("(sem nome ainda)")), t["muted"], False
        return _("Rede · sessão encerrada"), t["muted"], False
    return _("Rede ligada · entre com um personagem"), t["muted"], False


def menu(app, parent):
    m = app.new_menu(parent)
    n = app.net
    st = n["st"]
    on = app.keep(tk.BooleanVar(app.root, running(app)))
    m.add_checkbutton(label=_("Ler o jogo pela rede, sem gravar replay"), variable=on, command=lambda: toggle(app))
    if st is not None:
        live = [s for s in st.get("sessions") or () if not s.get("ended")]
        m.add_command(label="  " + _("Ligada · %d jogo(s) · %d sessão(ões)") % (st.get("game") or 0, len(live)),
                      state="disabled")
        for e in (st.get("errors") or [])[-2:]:
            m.add_command(label="  " + str(e)[:90], state="disabled")
        if st.get("dropped"):
            m.add_command(label="  " + _("%d pacotes perdidos pela placa") % st["dropped"], state="disabled")
        if live:
            m.add_cascade(label=_("Personagem"), menu=pick_menu(app, m))
    elif n["starting"]:
        m.add_command(label="  " + _("Ligando…"), state="disabled")
    elif n["msg"]:
        m.add_command(label="  " + str(n["msg"])[:90], state="disabled")
    elif netrun.needs_admin():
        m.add_command(label="  " + _("O Windows vai pedir permissão de administrador"), state="disabled")
    state = npcap_state()
    if state == "falta":                          # sem o Npcap não há captura: a janela que leva à página dele
        m.add_command(label=_("Instalar o Npcap…"), command=lambda: npcap_help(app))
    elif state == "restrito" and netrun.needs_admin():
        m.add_command(label=_("Tirar o pedido de administrador…"), command=lambda: npcap_help(app))
    m.add_separator()
    m.add_command(label=_("Relatório completo desta sessão…"), command=lambda: report(app))
    m.add_command(label=_("Salvar cópia para compartilhar…"), command=lambda: export(app, False))
    m.add_command(label=_("Salvar cópia para assistir no jogo…"), command=lambda: export(app, True))
    m.add_command(label=_("Converter captura do Wireshark (.pcapng)…"), command=lambda: convert(app))
    m.add_separator()
    m.add_command(label=_("Relatório de teste (XP) desta sessão agora"), command=lambda: test_now(app))
    m.add_command(label=_("Abrir a pasta dos relatórios de teste"), command=lambda: open_tests(app))
    m.add_separator()
    m.add_command(label=_("Abrir sessão de rede…"), command=lambda: sessions_window(app))
    m.add_cascade(label=_("Sessões gravadas"), menu=recent_menu(app, m))
    cm = app.new_menu(m)
    cvar = app.keep(tk.StringVar(app.root, app.cfg.get("net_clean") or "padrao"))
    for key, text in CLEAN:
        cm.add_radiobutton(label=_(text), variable=cvar, value=key, command=lambda k=key: set_clean(app, k))
    m.add_cascade(label=_("Sessões antigas"), menu=cm)
    return m


def set_clean(app, policy):
    """A regra das sessões antigas (netclean): o processo de captura lê na próxima limpeza (uma por hora)."""
    app.cfg["net_clean"] = policy
    app.save()


def test_now(app):
    """Grava agora o relatório de teste (nettest) da sessão da rede que o widget está mostrando e abre a pasta."""
    import nettest
    from version import VERSION
    f = app.watcher.file
    if f is None or not f.ready or not getattr(f.combat, "net", False):
        messagebox.showinfo(_("Relatório de teste"), _("Abra uma sessão da captura de rede primeiro."),
                            parent=app.root)
        return
    try:
        nettest.write(f.combat, app.cfg, os.path.dirname(f.path), VERSION, secret=nettest.secret_of(app.net["dir"]))
        app.dirty = True
        os.startfile(nettest.out_dir(os.path.dirname(f.path)))
    except Exception:  # noqa: BLE001
        import sys
        app.log_error(*sys.exc_info())


def open_tests(app):
    import nettest
    folder = nettest.out_dir(netrun.out_dir(app.net["dir"]))
    try:
        os.makedirs(folder, exist_ok=True)
        os.startfile(folder)
    except OSError:
        pass


def open_packed(app):
    """Abre de novo uma sessão que a limpeza compactou: extrai para a subpasta "abertas" e mostra no widget."""
    import netclean
    path = filedialog.askopenfilename(parent=app.root, title=_("Abrir sessão compactada (.zip)…"),
                                      initialdir=netrun.out_dir(app.net["dir"]),
                                      filetypes=[(_("Sessão compactada"), "*.zip")])
    if not path:
        return
    rrf_path = netclean.unpack(path)
    if rrf_path is None:
        messagebox.showerror(_("Abrir sessão compactada (.zip)…"), _("Não consegui abrir esse arquivo."),
                             parent=app.root)
        return
    app.watcher.open(rrf_path)
    app.dirty = True


def find_session(app, name, check=None):
    """O arquivo de uma sessão da captura pelo nome dela, esteja solta na pasta das sessões, já aberta de novo (a
    subpasta "abertas"), convertida de uma captura, ou compactada pela limpeza (o .zip: extrai para "abertas").
    `check(caminho)`: é a mesma gravação? None se não achou."""
    import netclean
    folder = netrun.out_dir(app.net["dir"])
    for d in (folder, os.path.join(folder, netclean.OPEN_DIR), os.path.join(folder, "convertidas")):
        p = os.path.join(d, name)
        if os.path.isfile(p) and (check is None or check(p)):
            return p
    packed = os.path.join(folder, os.path.splitext(name)[0] + ".zip")
    if os.path.isfile(packed):
        p = netclean.unpack(packed)
        if p is not None and (check is None or check(p)):
            return p
    return None


def session_places(app, name):
    """Onde o arquivo de uma sessão da captura pode estar, sem abrir nada: solta na pasta das sessões, nas
    subpastas, ou no .zip dela (quem lê tira de dentro)."""
    import netclean
    folder = netrun.out_dir(app.net["dir"])
    return [os.path.join(folder, name), os.path.join(folder, netclean.OPEN_DIR, name),
            os.path.join(folder, "convertidas", name), os.path.join(folder, os.path.splitext(name)[0] + ".zip")]


RECENT = 15                   # sessões listadas no menu "Sessões gravadas"
# A sessão "sem atividade": nenhum abate e menos que isto de gravação. É a que nasce ao trocar de personagem e a do
# personagem parado (o usuário, 2026-12-15: elas "tomam o espaço de sessões onde de fato ocorreu alguma coisa").
# Medido na pasta dele nesse dia: de 659 sessões, 527 não tinham abate, e 476 dessas tinham menos de 300 KB; com
# abate a mediana é 1 MB; as 17 sem abate com 1 MB ou mais eram sessões de criação de 15 a 100 min (essas contam).
QUIET_BYTES = 1024 * 1024
ZIP_RATIO = 4.5               # a sessão compactada pela limpeza fica 4 a 5 vezes menor (netclean)
REPORT_AGAIN_S = 60.0         # o relatório que ainda não existe (ou é de sessão aberta) é procurado de novo depois disso
_REPORTS = {}                 # caminho do relatório de teste -> (o bloco "session" dele ou None, quando olhar de novo)
_SECRET = {}                  # pasta da configuração -> (o sorteio das marcas dos relatórios, quando foi lido)


def _report(path, now=None):
    """O bloco "session" do relatório de teste de uma sessão (nettest: minutos, abates, mapas, classe, níveis), ou
    None se ela ainda não tem relatório. Fica guardado: o de uma sessão encerrada não muda mais."""
    now = time.time() if now is None else now
    hit = _REPORTS.get(path)
    if hit is not None and (hit[1] is None or now < hit[1]):
        return hit[0]
    ses = None
    try:
        with open(path, encoding="utf-8") as f:
            ses = json.load(f).get("session")
    except (OSError, ValueError, AttributeError):
        pass
    ses = ses if isinstance(ses, dict) else None
    _REPORTS[path] = (ses, None if ses is not None and ses.get("finished") else now + REPORT_AGAIN_S)
    return ses


def _secret(cfg_dir):
    import nettest
    hit = _SECRET.get(cfg_dir)
    if hit is None or time.time() - hit[1] > 300:
        hit = _SECRET[cfg_dir] = (nettest.secret_of(cfg_dir), time.time())
    return hit[0]


def session_busy(r):
    """Aconteceu alguma coisa nesta sessão? A que segue aberta conta; a que teve abate (pelo resumo do Histórico ou
    pelo relatório de teste) conta; sem abate, só a que tem QUIET_BYTES ou mais de gravação (criação de itens, uma
    instância como suporte)."""
    if r["live"] or ((r["farm"] or {}).get("kills") or 0) > 0 or ((r["rep"] or {}).get("kills") or 0) > 0:
        return True
    return r["size"] >= QUIET_BYTES


def session_rows(folder, secret, live=(), farm=None, limit=None, quiet=True):
    """As sessões que a captura gravou na pasta, a mais nova primeiro: [dict(name (o .rrf), stem, when ("07/12 00:26"),
    day ("07/12/26"), who (o personagem, do nome do arquivo), packed, live, size (bytes de gravação; o da compactada é
    estimado), farm (o resumo dela no Histórico, se houver), rep (o bloco "session" do relatório de teste, ou None),
    busy)]. `quiet=False` deixa de fora as sem atividade (session_busy); `limit` para ao juntar tantas. Lê só o nome
    e o tamanho dos arquivos e os relatórios de teste (pequenos, guardados na memória)."""
    import nettest
    try:
        with os.scandir(folder) as it:
            found = [(e.name, e.stat().st_size) for e in it if e.name.startswith("Rede_") and e.is_file()]
    except OSError:
        return []
    live = {os.path.normcase(os.path.basename(p)) for p in live}
    farm = farm or {}
    tests = nettest.out_dir(folder)
    seen, rows = set(), []
    for n, size in sorted(found, reverse=True):
        stem, ext = os.path.splitext(n)
        ext = ext.lower()
        parts = stem.split("_", 3)
        if ext not in (".rrf", ".zip") or len(parts) < 4 or stem in seen:
            continue
        day, clock = parts[1].split("-"), parts[2].split("-")
        if len(day) != 3 or len(clock) != 3:
            continue
        seen.add(stem)
        name = stem + ".rrf"
        r = dict(name=name, stem=stem, when="%s/%s %s:%s" % (day[2], day[1], clock[0], clock[1]),
                 day="%s/%s/%s" % (day[2], day[1], day[0][-2:]), who=parts[3], packed=ext == ".zip",
                 live=os.path.normcase(name) in live, size=int(size * ZIP_RATIO) if ext == ".zip" else size,
                 farm=farm.get(name), rep=None)
        if not (r["live"] or ((r["farm"] or {}).get("kills") or 0) > 0) or quiet:
            # (a sessão que já conta pelo Histórico não precisa do relatório para entrar no menu das recentes)
            r["rep"] = _report(os.path.join(tests, nettest.report_name(name, secret)))
        r["busy"] = session_busy(r)
        if not quiet and not r["busy"]:
            continue
        rows.append(r)
        if limit and len(rows) >= limit:
            break
    return rows


def _session_args(app):
    """O que session_rows precisa do programa: (pasta das sessões, sorteio das marcas, sessões abertas, resumos do
    Histórico por arquivo)."""
    store = getattr(app, "farm_history", None)
    farm = {r.get("file"): r for r in (store.records if store is not None else []) if r.get("file")}
    return netrun.out_dir(app.net["dir"]), _secret(app.net["dir"]), list(app.watcher.net_live), farm


def recent(app, limit=RECENT):
    """As últimas sessões da captura em que aconteceu alguma coisa, a mais nova primeiro (o usuário, 2026-12-07:
    "Quando eu esqueço de salvar uma sessão de rede em replay como eu a vejo novamente?"; 2026-12-15: as curtas, de
    trocar de personagem, não tomam o lugar das outras). Se nenhuma teve atividade, as últimas como estão."""
    folder, secret, live, farm = _session_args(app)
    return (session_rows(folder, secret, live, farm, limit, quiet=False)
            or session_rows(folder, secret, live, farm, limit))


def session_numbers(r):
    """(duração em ms, abates) de uma sessão, do resumo do Histórico ou do relatório de teste; (None, None) sem
    nenhum dos dois."""
    f, rep = r["farm"], r["rep"]
    if f:
        return f.get("dur") or 0, f.get("kills") or 0
    if rep:
        return int((rep.get("mins") or 0) * 60000), rep.get("kills") or 0
    return None, None


def open_session(app, name):
    path = find_session(app, name)
    if path is None:
        messagebox.showerror(_("Sessões gravadas"), _("Não consegui abrir esse arquivo."), parent=app.root)
        return False
    app.open_recording(path)
    return True


def recent_menu(app, parent):
    """O menu das sessões gravadas: um clique abre a sessão no widget (a compactada é extraída sozinha). Só as que
    tiveram atividade; as outras ficam na janela de todas as sessões."""
    import meter
    from fmt import dur, full
    m = app.new_menu(parent)
    rows = recent(app)
    for r in rows:
        text = r["when"] if meter.HIDE_NAMES else "%s · %s" % (r["when"], r["who"])
        ms, kills = session_numbers(r)
        if ms is not None:
            text += " · %s · %s" % (dur(ms), _("%s abates") % full(kills))
        if r["live"]:
            text += " · " + _("aberta agora")
        elif r["packed"]:
            text += " · " + _("compactada")
        m.add_command(label=text, command=lambda n=r["name"]: open_session(app, n))
    if not rows:
        m.add_command(label=_("Nenhuma sessão gravada ainda."), state="disabled")
    m.add_separator()
    m.add_command(label=_("Todas as sessões…"), command=lambda: sessions_window(app))
    m.add_command(label=_("Abrir a pasta das sessões"), command=lambda: open_folder(app))
    m.add_command(label=_("Abrir sessão compactada (.zip)…"), command=lambda: open_packed(app))
    return m


# ------------------------------------------------------------------ a janela "Sessões de rede"

WIN_ROWS = 18                 # linhas da lista à vista
# as colunas: (título, largura em letras "0" da fonte)
WIN_COLS = (("Quando", 15), ("Personagem", 19), ("Classe", 28), ("Mapa", 24), ("Duração", 9), ("Abates", 8), ("", 13))


def session_cells(r, hide=False):
    """O texto de cada coluna da janela para uma sessão: quando, personagem (ou "—" com os nomes escondidos), classe e
    nível, mapa, duração, abates e o estado ("aberta agora", "compactada")."""
    import meter
    import xp
    from fmt import dur, full
    rep = r["rep"] or {}
    job = meter.job_name(rep["job"]) if rep.get("job") else ""
    lvl = rep.get("level1") or rep.get("level0")
    maps = [str(m) for m in (rep.get("maps") or []) if m] or ([str(r["farm"]["map"])] if (r["farm"] or {}).get("map")
                                                              else [])
    place = (xp.map_title(maps[0]) or maps[0]) if maps else ""
    if len(maps) > 1:
        place += " +%d" % (len(maps) - 1)
    ms, kills = session_numbers(r)
    return ["%s %s" % (r["day"], r["when"][-5:]), "—" if hide else r["who"],
            ("%s %s" % (job, _("nv %d") % lvl) if lvl else job).strip(), place,
            dur(ms) if ms is not None else "", full(kills) if kills is not None else "",
            _("aberta agora") if r["live"] else (_("compactada") if r["packed"] else "")]


def session_match(rows, text, quiet, hide=False):
    """As sessões da janela que passam pelo filtro: todas as palavras digitadas em alguma coluna (sem acento nem
    maiúscula; também o nome técnico do mapa), e só as com atividade quando `quiet` está desligado."""
    import itemping
    words = itemping.norm(text or "").split()
    out = []
    for r in rows:
        if not quiet and not r["busy"]:
            continue
        if words:
            hay = r.get("hay")
            if hay is None:
                hay = r["hay"] = itemping.norm(" ".join(session_cells(r, hide) + [
                    str(m) for m in ((r["rep"] or {}).get("maps") or [])]))
            if not all(w in hay for w in words):
                continue
        out.append(r)
    return out


def sessions_window(app):
    """A janela "Sessões de rede" (o usuário, 2026-12-15: "Não é nada óbvio como abrir uma sessão de rede antiga no
    programa. Deixe abrir sessão de rede separado de abrir replay."): todas as sessões que a captura gravou, a mais
    nova primeiro, com quando, personagem, classe, mapa, duração e abates; as sem atividade ficam escondidas até
    marcar a caixa; a busca filtra; duplo clique abre a sessão no widget. Não trava o widget. Devolve as partes da
    janela (para os testes)."""
    import tkinter.font as tkfont
    import meter
    old = app.net.get("sessions_win")
    if old is not None:
        old["close"]()
    th, s = app.theme(), app.s
    f_text, f_small = app.fonts["text"], app.fonts["small"]
    font = tkfont.Font(font=f_text)
    unit = font.measure("0")
    win = tk.Toplevel(app.root)
    win.title(_("Sessões de rede"))
    win.configure(bg=th["bg"])
    win.resizable(False, True)
    try:
        win.attributes("-topmost", True)
    except tk.TclError:
        pass
    box = tk.Frame(win, bg=th["bg"], padx=int(14 * s), pady=int(12 * s))
    box.pack(fill="both", expand=True)
    tk.Label(box, text=_("As sessões que a captura de rede gravou. Duplo clique abre a sessão no widget."),
             bg=th["bg"], fg=th["fg"], font=f_text, anchor="w", justify="left").pack(fill="x")
    top = tk.Frame(box, bg=th["bg"])
    top.pack(fill="x", pady=(int(8 * s), int(6 * s)))
    tk.Label(top, text=_("Buscar:"), bg=th["bg"], fg=th["muted"], font=f_small).pack(side="left")
    var = tk.StringVar(win, "")
    ent = tk.Entry(top, textvariable=var, width=28, font=f_text, bg=th["btn"], fg=th["fg"], relief="flat",
                   insertbackground=th["fg"])
    ent.pack(side="left", padx=(int(6 * s), int(14 * s)), ipady=int(2 * s))
    quiet = tk.BooleanVar(win, False)
    chk = tk.Checkbutton(top, text=_("Mostrar também as sessões sem atividade"), variable=quiet, bg=th["bg"],
                         fg=th["fg"], selectcolor=th["btn"], activebackground=th["bg"], activeforeground=th["fg"],
                         font=f_small, highlightthickness=0, bd=0)
    chk.pack(side="left")
    stops, x = [], 0
    for _title, chars in WIN_COLS[:-1]:
        x += chars * unit
        stops.append(x)
    width = x + WIN_COLS[-1][1] * unit
    head = tk.Text(box, height=1, wrap="none", font=f_small, bg=th["bg"], fg=th["muted"], relief="flat",
                   highlightthickness=0, cursor="arrow", tabs=stops, padx=int(6 * s), takefocus=0)
    head.insert("1.0", "\t".join(_(t) if t else "" for t, _c in WIN_COLS))
    head.configure(state="disabled")
    head.pack(fill="x")
    mid = tk.Frame(box, bg=th["bg"])
    mid.pack(fill="both", expand=True)
    bar = tk.Scrollbar(mid, orient="vertical")
    txt = tk.Text(mid, height=WIN_ROWS, wrap="none", font=f_text, bg=th["btn"], fg=th["fg"], relief="flat",
                  highlightthickness=0, cursor="arrow", tabs=stops, padx=int(6 * s), pady=int(4 * s),
                  spacing1=int(2 * s), spacing3=int(2 * s), yscrollcommand=bar.set, takefocus=0,
                  insertwidth=0, exportselection=False)
    bar.configure(command=txt.yview)
    txt.pack(side="left", fill="both", expand=True)
    bar.pack(side="left", fill="y")
    txt.tag_configure("quiet", foreground=th["muted"])
    # (a marca própria, e não a "sel" do Tk: essa só aparece com o foco no texto)
    txt.tag_configure("pick", background=th["accent"], foreground=th["bg"])
    txt.tag_raise("pick")
    # a largura da janela é a das colunas (o Text mede em letras da própria fonte)
    txt.configure(width=max(40, width // max(1, unit) + 2))
    info = tk.Label(box, text=_("Lendo as sessões…"), bg=th["bg"], fg=th["muted"], font=f_small, anchor="w",
                    justify="left")
    info.pack(fill="x", pady=(int(6 * s), 0))
    btns = tk.Frame(box, bg=th["bg"])
    btns.pack(fill="x", pady=(int(8 * s), 0))
    p = app.net["sessions_win"] = dict(win=win, var=var, quiet=quiet, text=txt, info=info, rows=None, shown=[],
                                       sel=None, loaded=None, hide=bool(meter.HIDE_NAMES))

    def close(_e=None):
        if app.net.get("sessions_win") is p:
            app.net["sessions_win"] = None
        try:
            win.destroy()
        except tk.TclError:
            pass

    def clip(text, chars):
        """O texto cortado para caber na coluna (as letras têm larguras diferentes: mede de verdade)."""
        room = (chars - 1) * unit
        if font.measure(text) <= room:
            return text
        while text and font.measure(text + "…") > room:
            text = text[:-1]
        return text + "…"

    def select(i, see=True):
        txt.tag_remove("pick", "1.0", "end")
        p["sel"] = i if p["shown"] and i is not None and 0 <= i < len(p["shown"]) else None
        if p["sel"] is not None:
            txt.tag_add("pick", "%d.0" % (p["sel"] + 1), "%d.0" % (p["sel"] + 2))
            if see:
                txt.see("%d.0" % (p["sel"] + 1))

    def fill(*_a):
        rows = p["rows"]
        if rows is None:
            return
        keep = p["shown"][p["sel"]]["name"] if p["sel"] is not None else None
        p["shown"] = session_match(rows, var.get(), quiet.get(), p["hide"])
        txt.configure(state="normal")
        txt.delete("1.0", "end")
        for r in p["shown"]:
            cells = session_cells(r, p["hide"])
            line = "\t".join(clip(c, WIN_COLS[i][1]) for i, c in enumerate(cells)) + "\n"
            txt.insert("end", line, () if r["busy"] else ("quiet",))
        txt.configure(state="disabled")
        select(next((i for i, r in enumerate(p["shown"]) if r["name"] == keep), None), see=keep is not None)
        hidden = sum(1 for r in rows if not r["busy"])
        chk.configure(text=_("Mostrar também as sessões sem atividade (%d)") % hidden)
        if not rows:
            info.configure(text=_("Nenhuma sessão gravada ainda. Elas aparecem aqui quando a captura de rede grava o jogo."))
        else:
            info.configure(text=_("%d de %d sessões") % (len(p["shown"]), len(rows)))

    def row_at(event):
        if not p["shown"]:
            return None
        i = int(txt.index("@%d,%d" % (event.x, event.y)).split(".")[0]) - 1
        return i if 0 <= i < len(p["shown"]) else None

    def click(event):
        select(row_at(event), see=False)
        return "break"

    def open_sel(_e=None):
        if p["sel"] is not None:
            open_session(app, p["shown"][p["sel"]]["name"])
        return "break"

    def double(event):
        select(row_at(event), see=False)
        return open_sel()

    def move(step):
        if p["shown"]:
            select(max(0, min(len(p["shown"]) - 1, (p["sel"] if p["sel"] is not None else -1) + step)))
        return "break"

    def load():
        try:
            folder, secret, live, farm = args
            p["loaded"] = session_rows(folder, secret, live, farm)
        except Exception:  # noqa: BLE001 - a lista é um extra: sem ela a janela diz que não há sessões
            p["loaded"] = []

    def poll():
        if app.net.get("sessions_win") is not p:
            return
        if p["loaded"] is None:
            win.after(60, poll)
            return
        p["rows"], p["loaded"] = p["loaded"], None
        fill()

    def reload(_e=None):
        """Lê a pasta de novo (os relatórios já lidos ficam na memória: é rápido)."""
        nonlocal args
        args = _session_args(app)
        info.configure(text=_("Lendo as sessões…"))
        threading.Thread(target=load, daemon=True).start()
        win.after(60, poll)

    for text, cmd, accent, side in ((_("Abrir no widget"), open_sel, True, "right"), (_("Fechar"), close, False, "right"),
                                    (_("Abrir a pasta das sessões"), lambda: open_folder(app), False, "left"),
                                    (_("Atualizar"), reload, False, "left")):
        tk.Button(btns, text=text, command=cmd, font=f_small, relief="flat", cursor="hand2", padx=int(12 * s),
                  bg=th["accent"] if accent else th["btn"], fg=th["bg"] if accent else th["fg"],
                  activebackground=th["accent"] if accent else th["btn"]).pack(
                      side=side, padx=(0, int(6 * s)) if side == "left" else (int(6 * s), 0))
    var.trace_add("write", fill)
    quiet.trace_add("write", fill)
    txt.bind("<Button-1>", click)
    txt.bind("<Double-Button-1>", double)
    win.bind("<Down>", lambda e: move(1))
    win.bind("<Up>", lambda e: move(-1))
    win.bind("<Next>", lambda e: move(WIN_ROWS - 1))
    win.bind("<Prior>", lambda e: move(-(WIN_ROWS - 1)))
    win.bind("<Return>", open_sel)
    win.bind("<Escape>", close)
    win.protocol("WM_DELETE_WINDOW", close)
    args = None
    p.update(close=close, fill=fill, select=select, open=open_sel, reload=reload, poll=poll, load=load)
    reload()
    win.update_idletasks()
    # ao lado do widget (do lado que couber na tela)
    x = app.root.winfo_x() + app.root.winfo_width() + 8
    if x + win.winfo_width() > app.root.winfo_screenwidth():
        x = max(0, app.root.winfo_x() - win.winfo_width() - 8)
    y = min(app.root.winfo_y(), max(0, app.root.winfo_screenheight() - win.winfo_height() - 60))
    win.geometry("+%d+%d" % (max(0, x), max(0, y)))
    try:
        ent.focus_force()
    except tk.TclError:
        pass
    return p


def npcap_state():
    """Como está o Npcap neste computador: "ok", "restrito" (instalado com "só administradores": a captura liga, mas
    o Windows pergunta toda vez) ou "falta" (sem ele não há captura). Só olha os arquivos e o registro."""
    if not netcap.npcap_installed():
        return "falta"
    return "restrito" if netcap.npcap_admin_only() else "ok"


def npcap_texts(state):
    """O que a janela do Npcap diz em cada estado: (título, texto)."""
    if state == "ok":
        return _("Npcap instalado"), _("Pronto: a captura de rede já pode ser ligada.")
    if state == "restrito":
        return (_("O Npcap está restrito a administradores"),
                _("Ele foi instalado com a opção “Restrict Npcap driver's access to Administrators only” marcada. "
                  "Por isso o Windows pede permissão de administrador toda vez que a captura liga.\n\n"
                  "Para ela ligar sem perguntar nada, instale o Npcap de novo sem marcar essa opção."))
    return (_("A captura de rede precisa do Npcap"),
            _("O Npcap é um driver gratuito que deixa o programa ler a rede. Não precisa do Wireshark.\n\n"
              "Como instalar: em npcap.com, baixe o instalador do Npcap (o primeiro da lista) e avance com as "
              "opções que já vêm marcadas. Esta janela avisa quando ele estiver instalado.\n\n"
              "Sem instalar nada, o Replay Master continua funcionando com os replays do jogo. A rede só "
              "acrescenta conveniência (não precisa gravar replay) e uma medição de XP mais precisa."))


def open_page(url):
    """Abre uma página no navegador da pessoa (o programa em si não acessa a internet). True se o Windows aceitou."""
    try:
        os.startfile(url)
        return True
    except (AttributeError, OSError):
        return False


def npcap_help(app, go=False):
    """A janela do Npcap: diz que ele falta (ou que está restrito a administradores), abre a página dele e nota
    sozinha quando a instalação acaba. `go`: a pessoa mandou ligar a captura, e a janela liga assim que der.
    Devolve as partes da janela (para os testes)."""
    n = app.net
    old = n.get("npcap")
    if old is not None:
        go = go or old["go"]
        old["close"]()
    th, s = app.t, app.s
    win = tk.Toplevel(app.root)
    win.title("Npcap")
    win.configure(bg=th["bg"])
    win.resizable(False, False)
    try:
        win.attributes("-topmost", True)
    except tk.TclError:
        pass
    wrap = int(340 * s)
    box = tk.Frame(win, bg=th["bg"], padx=int(16 * s), pady=int(12 * s))
    box.pack(fill="both", expand=True)
    head = tk.Label(box, bg=th["bg"], fg=th["fg"], font=app.fonts["title"], justify="left", wraplength=wrap)
    head.pack(anchor="w")
    body = tk.Label(box, bg=th["bg"], fg=th["fg"], font=app.fonts["text"], justify="left", wraplength=wrap)
    body.pack(anchor="w", pady=(int(8 * s), 0))
    note = tk.Label(box, bg=th["bg"], fg=th["muted"], font=app.fonts["small"], justify="left", wraplength=wrap)
    btns = tk.Frame(box, bg=th["bg"])
    btns.pack(fill="x", pady=(int(12 * s), 0))
    p = n["npcap"] = dict(win=win, go=go, state=None, seen=None, head=head, body=body, note=note, buttons={})

    def close(_e=None):
        if n.get("npcap") is p:
            n["npcap"] = None
        try:
            win.destroy()
        except tk.TclError:
            pass

    def page():
        ok = open_page(NPCAP_URL)
        note.configure(text=_("Esperando a instalação…") if ok
                       else _("Não consegui abrir o navegador. O endereço é npcap.com"))
        note.pack(anchor="w", before=btns, pady=(int(8 * s), 0))

    def launch():
        close()
        if netrun.status(n["dir"]) is None:       # (se já ligaram por outro caminho, não há o que fazer)
            n["heals"] = 0
            _launch(app)

    def show(state):
        p["state"] = state
        title, text = npcap_texts(state)
        head.configure(text=title, fg=app.readable("#22c55e") if state == "ok" else th["fg"])
        body.configure(text=text)
        for b in p["buttons"].values():
            b.destroy()
        p["buttons"].clear()
        spec = []
        if state != "ok":
            spec.append(("page", _("Abrir npcap.com"), page))
        else:
            note.pack_forget()
            if n["msg"] == _("falta o Npcap (clique em ▶)"):    # o recado do rodapé já não vale
                n["msg"] = ""
                app.dirty = True
        if p["go"] and state != "falta":
            spec.append(("go", _("Ligar a captura"), launch))
        spec.append(("close", _("Cancelar") if p["go"] and state == "falta" else _("Fechar"), close))
        for i, (key, label, cmd) in enumerate(spec):   # o primeiro é o principal: fica na ponta direita, na cor do tema
            b = tk.Button(btns, text=label, command=cmd, font=app.fonts["small"], relief="flat", cursor="hand2",
                          padx=int(12 * s), bg=th["btn"] if i else th["accent"], fg=th["fg"] if i else th["bg"],
                          activebackground=th["btn"] if i else th["accent"])
            b.pack(side="right", padx=(int(6 * s), 0))
            p["buttons"][key] = b

    def poll():
        if n.get("npcap") is not p:
            return
        state = npcap_state()
        # a instalação escreve os arquivos e depois o driver: só vale o estado que se repetiu em duas leituras
        if state != p["state"] and state == p["seen"]:
            show(state)
            try:
                win.lift()
            except tk.TclError:
                pass
        p["seen"] = state
        win.after(NPCAP_POLL_MS, poll)

    p.update(close=close, page=page, launch=launch, show=show, poll=poll)
    show(npcap_state())
    p["seen"] = p["state"]
    win.bind("<Escape>", close)
    win.protocol("WM_DELETE_WINDOW", close)
    win.update_idletasks()
    # ao lado do widget (do lado que couber na tela)
    x = app.root.winfo_x() + app.root.winfo_width() + 8
    if x + win.winfo_width() > app.root.winfo_screenwidth():
        x = max(0, app.root.winfo_x() - win.winfo_width() - 8)
    win.geometry("+%d+%d" % (x, max(0, app.root.winfo_y())))
    win.after(NPCAP_POLL_MS, poll)
    return p


def open_folder(app):
    folder = netrun.out_dir(app.net["dir"])
    try:
        os.makedirs(folder, exist_ok=True)
        os.startfile(folder)
    except OSError:
        pass


def _colors(app):
    t = app.t
    return dict(panel=t["bg"], tile=t["track"], fg=t["fg"], muted=t["muted"])


def report(app):
    """Janela com o relatório completo da sessão que o widget está mostrando (netreport), para ler, copiar ou
    salvar. Serve para qualquer replay; com a captura de rede traz também a parte da captura."""
    import netreport
    from version import VERSION
    f = app.watcher.file
    if f is None or not f.ready:
        messagebox.showinfo(_("Relatório da sessão"), _("Nenhuma sessão aberta ainda."), parent=app.root)
        return
    c = _colors(app)
    win = tk.Toplevel(app.root)
    win.title(_("Relatório da sessão"))
    win.configure(bg=c["panel"])
    win.geometry("1000x680")
    win.minsize(560, 320)
    top = tk.Frame(win, bg=c["panel"], padx=12, pady=10)
    top.pack(fill="x")
    tk.Label(top, text=_("Tudo o que o programa leu desta sessão. Nada é enviado: copie ou salve e mande para quem "
                         "quiser. Sem a caixa marcada, os jogadores aparecem pela classe."),
             bg=c["panel"], fg=c["muted"], justify="left", anchor="w", wraplength=960,
             font=app.fonts["small"]).pack(fill="x")
    names = tk.BooleanVar(win, False)
    box = tk.Frame(win, bg=c["panel"], padx=12)
    box.pack(fill="both", expand=True)
    txt = tk.Text(box, wrap="none", bg=c["tile"], fg=c["fg"], insertbackground=c["fg"], relief="flat",
                  font=("Consolas", 10), padx=8, pady=6)
    ys = ttk.Scrollbar(box, orient="vertical", command=txt.yview)
    xs = ttk.Scrollbar(box, orient="horizontal", command=txt.xview)
    txt.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
    txt.grid(row=0, column=0, sticky="nsew")
    ys.grid(row=0, column=1, sticky="ns")
    xs.grid(row=1, column=0, sticky="ew")
    box.rowconfigure(0, weight=1)
    box.columnconfigure(0, weight=1)
    bar = tk.Frame(win, bg=c["panel"], padx=12, pady=10)
    bar.pack(fill="x")
    status = tk.Label(bar, text="", bg=c["panel"], fg=c["muted"], font=app.fonts["small"])

    def fill():
        try:
            body = netreport.text(f.combat, app.cfg, VERSION, f.path, names=names.get(), reader=f.reader)
        except Exception as exc:  # noqa: BLE001 - o relatório é um extra: o erro aparece nele mesmo
            app.log_error(*__import__("sys").exc_info())
            body = "%s: %s" % (type(exc).__name__, exc)
        txt.configure(state="normal")
        txt.delete("1.0", "end")
        txt.insert("1.0", body)
        txt.configure(state="disabled")

    def copy():
        win.clipboard_clear()
        win.clipboard_append(txt.get("1.0", "end-1c"))
        status.configure(text=_("Copiado!"))
        win.after(2000, lambda: status.configure(text=""))

    def save():
        path = filedialog.asksaveasfilename(
            parent=win, title=_("Salvar relatório"), defaultextension=".txt",
            initialfile="replay-master-sessao-%s.txt" % time.strftime("%Y-%m-%d-%Hh%M"),
            filetypes=[(_("Texto"), "*.txt")])
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(txt.get("1.0", "end-1c") + "\n")
            status.configure(text=_("Salvo."))
            win.after(2000, lambda: status.configure(text=""))
    tk.Checkbutton(bar, text=_("Mostrar os nomes dos jogadores"), variable=names, command=fill, bg=c["panel"],
                   fg=c["fg"], selectcolor=c["tile"], activebackground=c["panel"], activeforeground=c["fg"],
                   font=app.fonts["small"]).pack(side="left")
    status.pack(side="left", padx=10)
    ttk.Button(bar, text=_("Fechar"), command=win.destroy).pack(side="right")
    ttk.Button(bar, text=_("Salvar como…"), command=save).pack(side="right", padx=6)
    ttk.Button(bar, text=_("Copiar tudo"), command=copy).pack(side="right")
    ttk.Button(bar, text=_("Atualizar"), command=fill).pack(side="right", padx=6)
    fill()
    return win


def export(app, like_game):
    """Salva uma cópia da sessão aberta. `like_game`: só com os pacotes que o gravador do jogo escreve (sem os que
    só a rede traz), para assistir no jogo (o usuário testou: o jogo abre); senão, a cópia inteira (Replay Master,
    Ragna Recap)."""
    import rrfwrite
    f = app.watcher.file
    if f is None or not f.ready:
        messagebox.showinfo(_("Salvar cópia"), _("Nenhuma sessão aberta ainda."), parent=app.root)
        return
    base = os.path.splitext(os.path.basename(f.path))[0] + ("_jogo" if like_game else "")
    path = filedialog.asksaveasfilename(parent=app.root, title=_("Salvar cópia"), defaultextension=".rrf",
                                        initialfile=base + ".rrf",
                                        filetypes=[(_("Replay do Ragnarok"), "*.rrf")])
    if not path or os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(f.path)):
        return
    try:
        if like_game:
            import netcap
            kept, dropped = rrfwrite.export_like_game(f.path, path, netcap.PacketTable().recorded)
            messagebox.showinfo(_("Salvar cópia"), _("Cópia salva com %d pacotes; %d que só a rede traz ficaram de "
                                                     "fora.\n\nPara assistir no jogo, ponha o arquivo na pasta "
                                                     "Replay do jogo.") % (kept, dropped),
                                parent=app.root)
        else:
            shutil.copyfile(f.path, path)
    except (OSError, ValueError) as exc:
        messagebox.showerror(_("Salvar cópia"), str(exc), parent=app.root)


def convert(app):
    """Converte uma captura do Wireshark (.pcapng/.pcap) nas sessões que ela tem e abre a primeira."""
    src = filedialog.askopenfilename(parent=app.root, title=_("Captura do Wireshark"),
                                     filetypes=[(_("Captura de rede"), "*.pcapng *.pcap"), (_("Todos"), "*.*")])
    if not src:
        return
    out = os.path.join(netrun.out_dir(app.net["dir"]), "convertidas")
    n = app.net
    n["busy"] = _("Convertendo %s…") % os.path.basename(src)
    done = {}

    def work():
        try:
            done["sessions"] = [s.path for s in netrun.convert(src, out) if s.path]
        except Exception as exc:  # noqa: BLE001
            done["error"] = "%s: %s" % (type(exc).__name__, exc)

    def poll():
        if th.is_alive():
            app.root.after(300, poll)
            return
        n["busy"] = ""
        if done.get("error") or not done.get("sessions"):
            messagebox.showinfo(_("Captura do Wireshark"),
                                done.get("error") or _("Nenhuma sessão de jogo encontrada nessa captura."),
                                parent=app.root)
            return
        paths = done["sessions"]
        best = max(paths, key=lambda p: os.path.getsize(p) if os.path.exists(p) else 0)
        app.watcher.gap_ms = app.gap_ms()
        app.watcher.open(best)
        app.follow_offer = None
        app.enc_back = 0
        app.dirty = True
        if len(paths) > 1:
            messagebox.showinfo(_("Captura do Wireshark"),
                                _("%d sessões criadas em %s. A maior foi aberta.") % (len(paths), out),
                                parent=app.root)
    th = threading.Thread(target=work, daemon=True)
    th.start()
    app.root.after(300, poll)
