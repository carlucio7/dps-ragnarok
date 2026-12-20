# -*- coding: utf-8 -*-
"""Os avisos dos jogos abertos na tela (venda na loja, carta no Rodex, mensagem particular): a faixa no rodapé do
widget (a da venda, verde), o som que a pessoa escolher e a lista dos últimos avisos no menu. O que cada jogo avisa
vem do multi.Tracker dele (o do jogo seguido e os dos outros jogos abertos, que o leitor leve do mascote já lê).

Como todo aviso novo, nasce sem som (o usuário: só o Milagre toca por padrão); a faixa aparece por padrão e cada tipo
pode ser desligado. Só avisa do que acabou de acontecer (multi.fresh): uma sessão antiga aberta, ou a leitura
alcançando um jogo que já estava aberto, não dispara nada. Com "sem os nomes" ligado, o aviso da mensagem particular
não mostra quem mandou nem o texto.

O letreiro (opção do menu, desligada por padrão; o usuário, 2026-12-20: "quero ter uma opção de letreiro para rodex,
dms e vendas em outras contas"): com ela, o aviso também passa numa faixa colorida de lado a lado, logo acima do
rodapé, entrando pela direita na hora em que chega; o texto inteiro dá para ler mesmo no widget estreito (no rodapé
ele é cortado) e o aviso fica até passar MARQ_PASSES vezes. Só as letras andam (um trabalho do Tk move os itens), sem
redesenhar o widget.

Peso: uma olhada por jogo aberto a cada passo do widget (comparar dois números); nada mais sem acontecimento novo."""
import sys
import time
import tkinter as tk

import meter
import multi
import pet
import sounds
import ui_pet
from fmt import full
from i18n import _

KINDS = frozenset(k for k, _n in multi.EVENTS)      # os tipos de aviso do rodapé que são daqui
ALERT_S = 15.0                # estes ficam mais tempo no rodapé: quem está em outra janela precisa de tempo para ver
SALE_COLOR = "#22c55e"        # "pode ser uma faixa verde"
ORDER = ("mail", "whisper", "sale")     # com mais de um ao mesmo tempo, o último fica no rodapé: a venda
MARQ_TAG = "multimarq"        # os itens das letras do letreiro
MARQ_MS = 33                  # um passo das letras a cada tanto
MARQ_PX_S = 55.0              # a velocidade delas, em pixels por segundo no tamanho médio
MARQ_GAP = 90                 # o espaço entre uma passagem do texto e a seguinte
MARQ_H = 20                   # a altura da faixa
MARQ_PASSES = 2               # o aviso fica até o texto passar isto de vezes (e no mínimo ALERT_S)...
MARQ_MAX_S = 45.0             # ...sem passar disto
MARQ_COPIES = 24              # no máximo estas cópias do texto, uma atrás da outra
MARQ_MIN_H = 110              # widget mais baixo que isto (no tamanho médio): sem a faixa, o aviso segue só no rodapé
SALE_INK = "#052e16"          # as letras em cima do verde da venda


def settings(cfg):
    """cfg["multi"]: show {tipo: False} para os avisos desligados, sounds {tipo: [som, tom]}, volume, marquee (o
    letreiro ligado)."""
    m = cfg.setdefault("multi", {})
    if not isinstance(m, dict):
        m = cfg["multi"] = {}
    for key, kind in (("show", dict), ("sounds", dict)):
        if not isinstance(m.get(key), kind):
            m[key] = kind()
    m.setdefault("volume", 50)
    return m


def shows(cfg, kind):
    return settings(cfg)["show"].get(kind, True) is not False


def voice(cfg, kind):
    """O som do aviso (som, tom), ou None (sem som: o padrão)."""
    snd = settings(cfg)["sounds"].get(kind)
    return tuple(snd) if snd else None


def marquee_on(cfg):
    return bool(settings(cfg).get("marquee"))


def alert_s(app):
    """Quanto tempo um aviso destes fica à vista: ALERT_S ou, com o letreiro, o tempo de o texto passar MARQ_PASSES
    vezes (o desenho da faixa é quem sabe o tamanho do texto)."""
    if not marquee_on(app.cfg):
        return ALERT_S
    return min(MARQ_MAX_S, max(ALERT_S, app.__dict__.get("multi_marq_need") or 0.0))


def marquee_need(width, span, period, speed):
    """Os segundos para um texto de `width` px passar MARQ_PASSES vezes por uma faixa de `span` px."""
    return (span + width + (MARQ_PASSES - 1) * period) / float(speed)


def draw_marquee(app, y1):
    """O letreiro do aviso que está no rodapé (se for um destes e a opção estiver ligada): a faixa termina em `y1`.
    A primeira cópia do texto entra pela borda direita na hora do aviso e as outras vêm atrás; o lugar sai do
    relógio, então o redesenho do widget no meio não dá tranco."""
    st = app.__dict__
    alert = app.alert
    if (not alert or alert[1] not in KINDS or not marquee_on(app.cfg) or app.H < MARQ_MIN_H * app.s):
        st["multi_marq"] = None
        return False
    text, kind, wall = alert[0], alert[1], alert[2]
    cv, s, t = app.canvas, app.s, app.t
    font = app.fonts["text"]
    band, ink = (SALE_COLOR, SALE_INK) if kind == "sale" else (t["accent"], t["bg"])
    x0, x1, y0 = 5 * s, app.W - 5 * s, y1 - MARQ_H * s
    cv.create_polygon(ui_pet._round(x0, y0, x1, y1, 6 * s), smooth=True, fill=band, outline="")
    width = font.measure(text)
    period, speed = width + MARQ_GAP * s, MARQ_PX_S * s
    need = min(MARQ_MAX_S, max(ALERT_S, marquee_need(width, x1 - x0, period, speed)))
    st["multi_marq_need"] = need
    off = max(0.0, time.time() - wall) * speed
    for k in range(min(MARQ_COPIES, int((need * speed + x1 - x0) / period) + 2)):
        cv.create_text(x1 + k * period - off, (y0 + y1) / 2.0, anchor="w", text=text, font=font, fill=ink,
                       tags=(MARQ_TAG,))
    # o que passa das pontas da faixa fica coberto (o canvas não corta um texto)
    for xa, xb in ((1.5 * s, x0), (x1, app.W - 1.5 * s)):
        cv.create_rectangle(xa, y0, xb, y1, fill=t["bg"], outline="")
    st["multi_marq"] = [speed, wall, off]
    if st.get("multi_marq_job") is None:
        st["multi_marq_job"] = app.root.after(MARQ_MS, lambda: _marquee_step(app))
    return True


def _marquee_step(app):
    st = app.__dict__
    st["multi_marq_job"] = None
    m = st.get("multi_marq")
    try:
        if not m or not app.canvas.find_withtag(MARQ_TAG):
            return                             # o letreiro saiu da tela: o próximo aviso religa
        new = max(0.0, time.time() - m[1]) * m[0]
        app.canvas.move(MARQ_TAG, m[2] - new, 0)
        m[2] = new
        st["multi_marq_job"] = app.root.after(MARQ_MS, lambda: _marquee_step(app))
    except tk.TclError:
        pass


def toggle_marquee(app):
    """Liga ou desliga o letreiro; ao ligar, um aviso de exemplo passa para a pessoa ver como fica."""
    s = settings(app.cfg)
    s["marquee"] = not marquee_on(app.cfg)
    app.save()
    if s["marquee"]:
        app.alert = (_("Exemplo: é assim que o aviso passa com o letreiro ligado"), "sale", time.time())
    app.dirty = True


def text_of(who, kind, infos, hide=False):
    """O texto do aviso de um jogo (`who` = o personagem dele) para os acontecimentos `infos` de um tipo."""
    if kind == "sale":
        zeny = sum(i["zeny"] for i in infos)
        if len(infos) == 1:
            i = infos[0]
            what = ("%d× %s" % (i["amount"], meter.item_name(i["item"])) if i.get("item")
                    else (_("1 item") if i["amount"] == 1 else _("%d itens") % i["amount"]))
            return _("%s vendeu %s por %s z") % (who, what, full(zeny))
        return _("%s vendeu %d itens em %d vendas por %s z") % (who, sum(i["amount"] for i in infos), len(infos),
                                                               full(zeny))
    if kind == "mail":
        return _("%s: carta não lida no Rodex") % who
    last = infos[-1]
    if hide or not last.get("who"):
        return (_("%s recebeu uma mensagem particular") % who if len(infos) == 1 else
                _("%s recebeu %d mensagens particulares") % (who, len(infos)))
    return _("%s recebeu de %s: %s") % (who, last["who"], last.get("text") or "")


def announce(app, game, events, wall):
    """Mostra e toca os avisos novos de um jogo; cada um entra na lista dos últimos avisos."""
    who = ui_pet.who(game)
    by = {}
    for _t, kind, info in events:
        by.setdefault(kind, []).append(info)
    log = app.__dict__.setdefault("multi_log", [])
    for kind in ORDER:
        if kind not in by or not shows(app.cfg, kind):
            continue
        text = text_of(who, kind, by[kind], meter.HIDE_NAMES)
        app.alert = (text, kind, wall)
        log.append((wall, kind, text))
        vc = voice(app.cfg, kind)
        if vc:
            app.play_multi_sound(vc)
        app.dirty = True
    del log[:max(0, len(log) - multi.LOG_MAX)]


def watch(app, c, wall):
    """No laço do widget: os avisos novos de cada jogo aberto (o que o widget segue e os outros)."""
    try:
        for g in ui_pet.games(app, c, wall):
            tr = getattr(g, "multi", None)
            if tr is None:
                continue
            seen = tr.__dict__.get("_ui", 0)
            if seen == tr.count:
                continue
            new = tr.since(seen)
            tr._ui = tr.count
            new = multi.fresh(new, pet.wall_base(g.session), wall)
            if new:
                announce(app, g, new, wall)
    except Exception:  # noqa: BLE001 - os avisos são um extra: um erro neles não derruba o widget
        app.log_error(*sys.exc_info())


# ------------------------------------------------------------------ o menu

def toggle(app, kind):
    s = settings(app.cfg)
    if shows(app.cfg, kind):
        s["show"][kind] = False
    else:
        s["show"].pop(kind, None)
    app.save()


def set_sound(app, kind, value):
    s = settings(app.cfg)
    if value:
        s["sounds"][kind] = value
        app.play_multi_sound(value)
    else:
        s["sounds"].pop(kind, None)
    app.save()


def set_volume(app, value):
    settings(app.cfg)["volume"] = int(value)
    app.save()
    vc = next((voice(app.cfg, k) for k, _n in multi.EVENTS if voice(app.cfg, k)), None)
    app.play_multi_sound(vc or (sounds.KEYS[0], "medio"))


def menu(app, parent):
    """Avisos dos jogos abertos: liga e desliga cada tipo, o som de cada um (nenhum por padrão), o volume e os
    últimos avisos. A venda e o Rodex só existem na leitura pela rede (o replay do jogo não os grava): sem ela, o
    nome diz isso, e a escolha continua valendo para quando ela estiver ligada."""
    import ui_net                     # (aqui dentro: o ui_net também abre este menu)
    m = app.new_menu(parent)
    net = ui_net.running(app)
    for kind, label in multi.EVENTS:
        var = app.keep(tk.BooleanVar(app.root, shows(app.cfg, kind)))
        text = _(label) if net or kind not in multi.NET_ONLY else _("%s (só com a leitura pela rede)") % _(label)
        m.add_checkbutton(label=text, variable=var, command=lambda k=kind: toggle(app, k))
    m.add_separator()
    mv = app.keep(tk.BooleanVar(app.root, marquee_on(app.cfg)))
    m.add_checkbutton(label=_("Letreiro: o aviso passa numa faixa acima do rodapé"), variable=mv,
                      command=lambda: toggle_marquee(app))
    sm = app.new_menu(m)
    for kind, label in multi.EVENTS:
        sub = app.new_menu(sm)
        cur = voice(app.cfg, kind)
        var = app.keep(tk.StringVar(app.root, cur[0] if cur else "-"))
        sub.add_radiobutton(label=_("Sem som"), variable=var, value="-", command=lambda k=kind: set_sound(app, k, None))
        sub.add_separator()
        for snd in sounds.KEYS:
            sub.add_radiobutton(label=sounds.label(snd), variable=var, value=snd,
                                command=lambda k=kind, sd=snd: set_sound(app, k, [sd, "medio"]))
        sm.add_cascade(label=_(label), menu=sub)
    vol = app.new_menu(sm)
    vv = app.keep(tk.IntVar(app.root, settings(app.cfg)["volume"]))
    for value in (20, 35, 50, 65, 80, 100):
        vol.add_radiobutton(label="%d%%" % value, variable=vv, value=value, command=lambda x=value: set_volume(app, x))
    sm.add_cascade(label=_("Volume"), menu=vol)
    m.add_cascade(label=_("Sons"), menu=sm)
    lm = app.new_menu(m)
    log = app.__dict__.get("multi_log") or []
    for wall, _kind, text in reversed(log):
        lm.add_command(label="%s  %s" % (time.strftime("%H:%M", time.localtime(wall)), text[:90]), state="disabled")
    if not log:
        lm.add_command(label=_("Nenhum aviso ainda"), state="disabled")
    m.add_cascade(label=_("Últimos avisos"), menu=lm)
    m.add_separator()
    m.add_command(label=_("Os avisos vêm de todos os jogos abertos, não só do personagem seguido"), state="disabled")
    return m
