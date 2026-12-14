# -*- coding: utf-8 -*-
"""O widget no modo Mascote (o usuário, 2026-12-06: "criar um modo de visualização do mascote que seria acessível
abaixo do modo de caça de mvps. Imagine um modo tamagochi. O sprite animado do mascote surgiria na tela do widget e
várias informações seriam mostradas sobre ele. Tais quais: Fome, Lealdade (com o número), um cronômetro para a próxima
alimentação, alertas sonoros, o tempo estimado para a próxima lealdade e o que mais for possível adicionar").

No lugar do DPS: o nome do mascote e o que fazer agora (pode alimentar, espere, não alimente). Nas linhas do widget
(o tamanho dele não muda), três painéis:

- Agora: o mascote animado (os quadros dele parado, do data.grf do jogo) e dois blocos iguais, Fome e Lealdade: o
  número, a faixa e a barra, e embaixo as linhas de cada um (quando alimentar rende lealdade, a alimentação automática,
  o próximo ponto de fome, a comida na bolsa; o que falta para a próxima faixa e em quanto tempo de jogo, o saldo de
  hoje, o bônus de agora). Num widget alto o mascote fica num palco em cima e os blocos embaixo, repartindo a altura;
  num baixo, o mascote à esquerda e os blocos à direita, no meio da altura.
- Bônus: o que cada faixa de lealdade dá (a descrição do ovo), a comida, a evolução.
- Diário: cada alimentação com o que rendeu, cada lealdade perdida, e os outros mascotes guardados.

Com mais de um jogo aberto (o usuário, 2026-12-07: "Esse pode ser o nosso primeiro recurso multi-client") aparece um
quarto painel, Todos: um cartão para o mascote de cada jogo (o dono, a fome, a lealdade, quando alimentar rende, a
comida na bolsa). O clique num cartão escolhe o mascote que os outros três painéis mostram; sem escolha, é o do jogo
que o widget segue. Os sons e o aviso de pouca comida valem para todos os jogos abertos (watch_others).

Com menos de 20 comidas na bolsa: um bipe duplo e um letreiro vermelho passando (pedido do usuário; é o único aviso
do mascote que nasce com som).

A leitura e as regras ficam no pet.py; aqui só o desenho, os sons e o que se guarda (watch roda com o modo desligado
também: o estado de cada mascote fica guardado e o que o programa mede de cada espécie se acumula)."""
import os
import random
import sys
import time
import tkinter as tk

import clientdata
import i18n
import meter
import pet
import sounds
import sprites
import ui_hunt
from fmt import dec, dur
from i18n import _

HUNGER_COLORS = {"starving": "#ef4444", "hungry": "#fb923c", "ok": "#4ade80", "sat": "#60a5fa", "full": "#c084fc"}
LOYALTY_COLORS = {"lowest": "#ef4444", "low": "#fb923c", "none": "#9ca3af", "normal": "#60a5fa", "high": "#fbbf24"}
ADVICE_COLORS = {"feed": "#4ade80", "wait": "#60a5fa", "full": "#c084fc", "hungry": "#fb923c", "starving": "#ef4444"}
GOOD, BAD, GOLD = "#4ade80", "#f87171", "#fbbf24"
RED = "#dc2626"               # o letreiro da pouca comida
SPRITE_STEP = 12              # a caixa do desenho anda de 12 em 12 px: arrastar o canto não refaz os quadros a cada passo
SAY_EVERY_S = 35.0            # uma fala solta do mascote de tempos em tempos...
SAY_FOR_S = 10.0              # ...que fica este tempo na tela
LIVE_CAP_S = 90.0             # sem pacote novo, a hora da gravação anda no máximo isto além do último
ROW = 14                      # a altura de uma linha de texto (sem escala)
HEAD_H = 25                   # o cabeçalho de um bloco: rótulo e número (14), a barra (5) e os respiros
GAP = 6                       # entre os dois blocos
STAGE_MIN, STAGE_MAX = 84, 150    # a altura do palco do mascote (widget alto; num muito alto, até 42% da área)
PAD_MAX = 14                  # o respiro entre o palco e os blocos (o que sobrar além dele vai para as pontas)
COL_MAX = 330                 # a largura máxima da coluna do painel Agora (num widget largo ela fica no meio)
MARQ_PX_S = 48.0              # a velocidade do letreiro
MARQ_GAP = 46                 # o espaço entre duas passadas do texto
# o painel Todos: a altura de um cartão com 3, 2 e 1 linhas (a maior que couber para todos) e o espaço entre dois
CARD_H = (54, 40, 24)
CARD_GAP = 5
CARD_SPRITE = (40, 30, 0)     # a largura da caixa do desenho em cada altura de cartão
NAME_MIN = 84                 # o que o nome precisa sobrar na primeira linha do cartão (senão a frase da direita encurta)
_mix, _round = ui_hunt._mix, ui_hunt._round


class View:
    """O que o widget guarda do modo: os quadros do desenho, a fala na tela, a rolagem e o letreiro."""

    def __init__(self):
        self.tick_at = 0.0            # o último segundo desenhado (os cronômetros andam de segundo em segundo)
        self.frames = None            # ([imagens do Tk], ms por quadro) do mascote parado
        self.frames_key = None
        self.anim_job = None
        self.said = None              # (fala, até quando)
        self.say_next = 0.0
        self.counts = None            # (leitor, alimentações, mortes do dono) já vistas, para a fala do momento
        self.scroll = 0               # a primeira linha mostrada nos painéis Bônus e Diário
        self.more = False             # o painel tem mais linhas do que cabem
        self.marq = None              # (o passo do letreiro em px, quanto já andou)
        self.marq_job = None
        self.focus = None             # o jogo do mascote escolhido no painel Todos (o caminho da gravação), ou None
        self.games = []               # os jogos abertos no último desenho


def panels(app=None):
    """Os painéis do modo; com mais de um jogo aberto, o Todos na frente."""
    base = (("now", _("Agora")), ("bonus", _("Bônus")), ("log", _("Diário")))
    v = app.pet_view if app is not None else None
    return ((("all", _("Todos")),) + base) if v is not None and len(v.games) > 1 else base


def panel_now(app):
    """O painel na tela: o escolhido; o Todos só existe com mais de um jogo aberto."""
    cur = pet.settings(app.cfg)["panel"]
    v = app.pet_view
    return "now" if cur == "all" and (v is None or len(v.games) < 2) else cur


def toggle(app):
    """Liga ou desliga o modo Mascote (no menu ⋯, logo abaixo da Caça de MVPs). Um modo de cada vez."""
    if app.pet_view is not None:
        leave(app)
    else:
        if app.hunt_view is not None:
            app.hunt_history_add()
            app.hunt_view = None
        app.prod_mode = None
        app.pet_view = View()
        _loaders()
    app.resize_window()
    app.dirty = True


def leave(app):
    v = app.pet_view
    if v is None:
        return
    for job in (v.anim_job, v.marq_job):
        if job is not None:
            try:
                app.root.after_cancel(job)
            except tk.TclError:
                pass
    app.pet_view = None


def set_panel(app, panel):
    pet.settings(app.cfg)["panel"] = panel
    if app.pet_view is not None:
        app.pet_view.scroll = 0
    app.save()
    app.draw_soon()


def wheel(app, delta):
    """A rodinha rola os painéis Bônus e Diário."""
    v = app.pet_view
    if v is None or panel_now(app) == "now":
        return
    new = max(0, v.scroll + (-1 if delta > 0 else 1))
    if delta < 0 and not v.more:
        new = v.scroll
    if new != v.scroll:
        v.scroll = new
        app.draw_soon()


def _loaders():
    grf = clientdata.NAMES.grf
    if grf:
        pet.CLIENT.start(grf)
        sprites.MONSTERS.start(grf)


def now_ms(c, wall):
    """A hora da gravação agora (ms): a do último pacote mais o tempo que passou desde que ele chegou (ao vivo; num
    replay terminado, a do fim). O mascote fora do ovo manda um ponto de fome por minuto, então ela nunca fica longe."""
    tr = c.pet
    seen = tr.__dict__.get("_seen")
    if seen is None or seen[0] != c.now:
        seen = tr._seen = (c.now, wall)
    if c.finished:
        return c.now
    return c.now + int(min(LIVE_CAP_S, max(0.0, wall - seen[1])) * 1000)


def is_mine(app, c):
    """A gravação é de quem usa o programa (um replay aberto à mão pode ser de outro jogador). Os outros jogos abertos
    (pet.Peer) são sempre."""
    if getattr(c, "peer", False):
        return True
    return not app.watcher.pinned and not getattr(c, "by_hand", False)


def gkey(c):
    """A chave de um jogo aberto: o caminho da gravação dele."""
    return os.path.normcase(getattr(c, "path", None) or "")


def games(app, c, wall):
    """Os jogos abertos agora, cada um com o que o modo usa de uma gravação: o Combat do que o widget segue (se é de
    quem usa o programa e está sendo escrito) e um pet.Peer para cada um dos outros, na ordem em que começaram."""
    out = []
    mine = None
    if c is not None and not c.finished and is_mine(app, c):
        out.append(c)
        mine = gkey(c)
    ps = app.__dict__.get("pet_peers")
    if ps is not None:
        out += [p for k, p in ps.peers.items() if k != mine and p.live(wall)]
    out.sort(key=lambda g: (pet.wall_base(g.session) or 0, gkey(g)))
    return out


def shown(app, c, gs):
    """A gravação que o modo mostra: a do mascote escolhido no painel Todos, enquanto o jogo dele seguir aberto; sem
    escolha, a que o widget segue. A escolha não muda sozinha quando o widget passa a seguir outro jogo (com "o mais
    ativo" ele troca sem ninguém pedir, e o usuário já reclamou da tela mudando sozinha)."""
    v = app.pet_view
    if v is None or not v.focus:
        return c
    g = next((g for g in gs if gkey(g) == v.focus), None)
    if g is not None:
        return g
    ps = app.__dict__.get("pet_peers")
    if ps is None or v.focus not in ps.peers:
        v.focus = None                         # o jogo fechou: volta ao que o widget segue
    return c


def pick(app, key):
    """O clique num cartão do painel Todos: os outros painéis passam a mostrar esse mascote (e abre o Agora)."""
    v = app.pet_view
    if v is None:
        return
    v.focus = key or None
    v.said = None
    set_panel(app, "now")


def who(c):
    """O dono na tela: o nome do personagem; na imagem copiada "sem os nomes" (ou antes de o jogo dizer o nome), a
    classe dele. `pet_owner`: o nome que quem listou os jogos já sabia e a gravação seguida ainda não (watch_others)."""
    s = c.session
    name = s.player or getattr(c, "pet_owner", "")
    if name and not meter.HIDE_NAMES:
        return name
    job = meter.job_name(s.job) if getattr(s, "job", None) else None
    return job or _("Personagem")


def food_left(c, tr):
    """(item, quantos na bolsa) da comida do mascote; None sem saber qual é a comida ou sem a bolsa (sessão pega com o
    jogo já aberto: a lista da bolsa só vem na entrada)."""
    item = pet.food_item(tr)
    bag = getattr(c.prod, "bag", None)
    # bag_known: na sessão pega no meio do jogo a bolsa só tem o que entrou desde então, até o servidor mandar a
    # lista de novo (no próximo mapa); contar por ela dava "sem comida" com a bolsa cheia
    if not item or not bag or not getattr(c.prod, "bag_known", True):
        return None
    return item, c.prod.bag_count(item)


def low_food(app, c, tr):
    """A comida do mascote quando está acabando (menos de pet.LOW_FOOD na bolsa), numa gravação ao vivo de quem usa o
    programa: (item, quantos). Senão None."""
    if c.finished or not is_mine(app, c) or not tr.known():
        return None
    food = food_left(c, tr)
    return food if food is not None and food[1] < pet.LOW_FOOD else None


def low_text(food, owner=None):
    """O texto do aviso de pouca comida; com mais de um jogo aberto, diz de quem é o mascote."""
    item, n = food
    name = pet.CLIENT.item(item) or _("comida")
    if owner:
        if n <= 0:
            return _("Sem comida para o mascote de %s (%s)") % (owner, name)
        return _("Pouca comida para o mascote de %s: restam %d (%s)") % (owner, n, name)
    if n <= 0:
        return _("Sem comida para o mascote (%s)") % name
    return _("Pouca comida para o mascote: restam %d (%s)") % (n, name)


def _food_alert(app, c, tr):
    """Menos de 20 comidas na bolsa (o usuário, 2026-12-06: "Um bip bip e um letreiro em vermelho passando"): o som
    toca quando o programa vê a comida baixa pela primeira vez e de novo a cada vez que ela cai (cada alimentação),
    não a cada troca de personagem. Com o modo Mascote desligado, o aviso vai para o rodapé, em vermelho."""
    food = food_left(c, tr)
    if food is None:
        return
    seen = app.__dict__.setdefault("pet_food_seen", {})
    key = "%s|%d" % (pet.pet_key(c.session.player, tr), food[0])
    if food[1] >= pet.LOW_FOOD:
        seen.pop(key, None)
        return
    if key in seen and food[1] >= seen[key]:
        return
    seen[key] = food[1]
    vc = pet.voice(app.cfg, "lowfood")
    if vc:
        app.play_pet_sound(vc)
    if app.pet_view is None:
        ps = app.__dict__.get("pet_peers")
        many = ps is not None and len(ps.peers) > 1
        app.alert = (low_text(food, who(c) if many else None), "pet", time.time())
        app.dirty = True


def watch(app, c, wall, quiet=False):
    """No laço do widget, com o modo ligado ou não: toca o som de cada acontecimento novo do mascote (os que a pessoa
    escolheu; só o da pouca comida nasce ligado), guarda o estado dele e o que a gravação mediu da espécie. `quiet`:
    só acompanha, sem som e sem guardar (o leitor leve do jogo que o widget já segue por inteiro)."""
    try:
        tr = c.pet
        now_ms(c, wall)
        st = tr.__dict__.get("_ui")
        if st is None:
            st = tr._ui = dict(rev=-1, ev=0, tables=None)
        tables = pet.CLIENT.pets is not None
        if st["rev"] == tr.rev and st["tables"] == tables:
            return
        base = pet.wall_base(c.session)
        mine = is_mine(app, c)
        who = c.session.player
        if tr.known() and not tables and clientdata.NAMES.grf:
            pet.CLIENT.start(clientdata.NAMES.grf)         # a comida de cada espécie (para o aviso da bolsa)
        if mine and who and tr.cls is None and tr.hunger is not None:
            tr.adopt(pet.saved_of(app.cfg, who))           # sessão pega no meio: a espécie do que ficou guardado
        st["rev"], st["tables"] = tr.rev, tables
        if quiet:
            st["ev"] = len(tr.events)
            return
        played = set()
        for t, ev, _extra in tr.events[st["ev"]:]:
            vc = pet.voice(app.cfg, ev)
            # só o que acabou de acontecer na gravação (o que a leitura alcança atrasada fica quieto, como na Caça de
            # MVPs: o jogo grava com alguns segundos de atraso), um som de cada tipo
            if vc and mine and not c.finished and ev not in played and t >= c.now - pet.EVENT_FRESH_S * 1000:
                played.add(ev)
                app.play_pet_sound(vc)
        st["ev"] = len(tr.events)
        changed = pet.learn(app.cfg, tr)
        # um replay aberto à mão pode ser de outro jogador: não é guardado (nem antes de saber quem joga)
        if mine and base is not None and who:
            changed = pet.remember(app.cfg, who, tr, base + c.now / 1000.0) or changed
        if mine and who and not c.finished and tr.known():
            _food_alert(app, c, tr)
        if changed:
            app.save()
        if app.pet_view is not None:
            app.dirty = True
    except Exception:  # noqa: BLE001 - o mascote é um extra: um erro nele não derruba o widget
        app.log_error(*sys.exc_info())


def watch_others(app, c, wall):
    """No laço do widget, com o modo ligado ou não: os mascotes dos outros jogos abertos. `app.live_paths()` diz quais
    gravações estão sendo escritas agora; com mais de uma, um leitor leve (pet.Peers) acompanha o mascote e a bolsa de
    cada uma, e cada mascote ganha os mesmos sons, o mesmo aviso de pouca comida e fica guardado como o do jogo que o
    widget segue. Com um jogo só, nada disto existe."""
    try:
        srcs = list(app.live_paths())
        f = app.watcher.file
        mine = os.path.normcase(f.path) if f is not None and not app.watcher.pinned else None
        if len(srcs) == 1 and os.path.normcase(srcs[0][0]) == mine:
            srcs = []                              # só o jogo que o widget já segue
        ps = app.__dict__.get("pet_peers")
        if ps is None:
            if not srcs:
                return
            ps = app.pet_peers = pet.Peers()
        changed = ps.sync(srcs)
        changed = ps.pump() or changed
        full = mine if c is not None and not c.finished and is_mine(app, c) else None
        if full is not None and not c.session.player:
            p = ps.peers.get(full)                 # o nome que a lista dos jogos sabe e esta gravação ainda não
            if p is not None and p.session is not None and p.session.player:
                c.pet_owner = p.session.player
        for key, p in ps.peers.items():
            if p.live(wall):
                watch(app, p, wall, quiet=key == full)
        if changed and app.pet_view is not None:
            app.dirty = True
    except Exception:  # noqa: BLE001 - o mascote é um extra: um erro nele não derruba o widget
        app.log_error(*sys.exc_info())


def tick(app, c, wall):
    """No laço do widget com o modo ligado: os cronômetros andam a cada segundo e o mascote fala de vez em quando.
    True se a tela precisa redesenhar."""
    v = app.pet_view
    if v is None:
        return False
    _loaders()
    c = shown(app, c, games(app, c, wall))
    dirty = False
    if wall - v.tick_at >= 1.0:
        v.tick_at = wall
        dirty = True
    tr = c.pet if c is not None else None
    if tr is not None and tr.known():
        try:
            if _talk(v, c, tr, wall):
                dirty = True
        except Exception:  # noqa: BLE001
            app.log_error(*sys.exc_info())
    return dirty


def _talk(v, c, tr, wall):
    """A fala do mascote (do arquivo de falas do jogo): a de quando come, a de quando o dono morre e, ao vivo, uma
    solta de tempos em tempos. True se mudou."""
    n_f, n_d = len(tr.feeds), len(tr.owner_deaths)
    if v.counts is None or v.counts[0] is not tr:
        v.counts = (tr, n_f, n_d)
        v.say_next = wall + 3.0
        said, v.said = v.said, None            # outra gravação: a fala era do mascote de antes
        return said is not None
    moment = None
    if n_f > v.counts[1] and tr.feeds[-1]["ok"]:
        moment = "feeding"
    elif n_d > v.counts[2]:
        moment = "dead"
    elif not c.finished and wall >= v.say_next:
        moment = "stand"
    v.counts = (tr, n_f, n_d)
    if moment is None:
        if v.said is not None and wall > v.said[1]:
            v.said = None
            return True
        return False
    v.say_next = wall + SAY_EVERY_S
    lines = pet.CLIENT.talk(tr.cls, tr.hunger, moment)
    if not lines:
        return False
    v.said = (random.choice(lines), wall + SAY_FOR_S)
    return True


# ------------------------------------------------------------------ desenho

def span(ms):
    """Um tempo longo, curto de ler: 25 min, 4,5 h, 39 h."""
    m = ms / 60000.0
    if m < 90:
        return _("%d min") % max(1, int(round(m)))
    h = m / 60.0
    return _("%s h") % (dec("%.1f" % h) if h < 10 else "%d" % round(h))


def clock(c, t):
    """A hora do relógio (HH:MM) de um instante da gravação; sem a data dela, o tempo de gravação."""
    base = pet.wall_base(c.session)
    if base is None:
        return dur(t)
    return time.strftime("%H:%M", time.localtime(base + t / 1000.0))


def shown_name(tr):
    """(o nome na tela, a espécie): o apelido que o dono deu; sem apelido (ou sem nomes, na imagem copiada "sem os
    nomes"), a espécie, que é o nome padrão do mascote no jogo."""
    species = pet.CLIENT.species(tr.cls) or _("Mascote")
    nick = "" if meter.HIDE_NAMES else tr.nick()
    return (nick or species), species


def draw_top(app, c):
    """No lugar do DPS: o nome do mascote, o que fazer agora numa pílula da cor da fome, e embaixo a espécie, o nível
    e a comida."""
    cv, s, t, W = app.canvas, app.s, app.t, app.W
    y1, y2 = 41 * s, 62 * s
    f = app.fonts["small"]
    wall = time.time()
    gs = app.pet_view.games = games(app, c, wall)
    c = shown(app, c, gs)
    owner = [who(c)] if len(gs) > 1 and any(g is c for g in gs) else []
    tr = c.pet if c is not None else None
    if tr is None or not tr.known():
        cv.create_text(12 * s, y1, anchor="w", text=_("Mascote"), font=app.fonts["title"], fill=t["fg"])
        msg = _("Comece a gravar no jogo") if c is None else _("Nenhum mascote fora do ovo nesta gravação")
        lid = cv.create_text(12 * s, y2, anchor="w", text=msg, font=f, fill=t["muted"])
        app.clip_text(lid, msg, W - 12 * s)
        return
    now = now_ms(c, wall)
    rl = pet.rules(app.cfg, tr.cls)
    name, species = shown_name(tr)
    kind, text = pet.advice(tr, rl)
    color = ADVICE_COLORS.get(kind)
    if tr.out(now) is False:
        text, color = _("sem sinal: no ovo?"), None
    x1 = W - 12 * s
    pw = f.measure(text) + 16 * s
    col = color or t["muted"]
    cv.create_polygon(_round(x1 - pw, y1 - 9 * s, x1, y1 + 9 * s, 9 * s), smooth=True,
                      fill=_mix(t["bg"], col, 0.22), outline="")
    cv.create_text(x1 - pw / 2, y1, text=text, font=f, fill=app.readable(col) if color else t["fg"])
    nid = cv.create_text(12 * s, y1, anchor="w", text=name, font=app.fonts["title"], fill=t["fg"])
    app.clip_text(nid, name, x1 - pw - 8 * s)
    if tr.cls is None:
        line = " · ".join(owner + [_("Abra as informações do mascote no jogo para ele aparecer aqui")])
    else:
        bits = owner + ([species] if species != name else [])
        if tr.level:
            bits.append(_("nível %d") % tr.level)
        food = pet.CLIENT.item(pet.CLIENT.pet(tr.cls).get("food"))
        if food:
            bits.append(_("come %s") % food)
        if c.finished:
            bits.append(_("no fim da gravação"))
        line = " · ".join(bits)
    lid = cv.create_text(12 * s, y2, anchor="w", text=line, font=f, fill=t["muted"])
    app.clip_text(lid, line, W - 12 * s)


def draw_chips(app):
    """Na linha das abas: os painéis (com mais de um jogo aberto, o Todos na frente) e Sair."""
    s = app.s
    cur = panel_now(app)
    f = app.fonts["tab"]
    tabs = [(("btn", "pet_" + key), label, cur == key) for key, label in panels(app)]
    room = app.W - 20 * s - 4 * s * len(tabs)
    for label in (_("Sair do Mascote"), _("Sair"), "✕"):       # encolhe como o da caça
        texts = [f.measure(text) for _k, text, _a in tabs] + [f.measure(label)]
        pad = 16 * s
        if sum(texts) + pad * len(texts) > room:
            pad = max(6 * s, (room - sum(texts)) / float(len(texts)))
        if sum(texts) + pad * len(texts) <= room:
            break
    x = 10 * s
    for key, text, active in tabs:
        x = app.chip(key, x, text, active, pad=pad) + 4 * s
    w = f.measure(label) + pad
    app.chip(("btn", "pet_off"), max(x, app.W - 10 * s - w), label, False, outline=True, pad=pad)


def draw_body(app, c):
    x0, y0, w, h = ui_hunt.body_box(app)
    v, s = app.pet_view, app.s
    app.hits.append((("petbody", None), (x0, y0, x0 + w, y0 + h)))
    wall = time.time()
    gs = v.games = games(app, c, wall)
    c = shown(app, c, gs)
    many = len(gs) > 1
    tr = c.pet if c is not None else None
    # a pouca comida de qualquer jogo aberto: o letreiro vermelho no pé, em qualquer painel
    lows = [(g, lf) for g in gs for lf in (low_food(app, g, g.pet),) if lf is not None]
    if lows:
        mh = (ROW + 6) * s
        text = "     •     ".join(low_text(lf, who(g) if many else None) for g, lf in lows)
        draw_marquee(app, x0, y0 + h - mh, w, mh, text)
        h -= mh + 3 * s
    box = (x0, y0, w, h)
    panel = panel_now(app)
    if panel == "all":
        draw_all(app, gs, c, box, wall)
    elif tr is None or not tr.known():
        draw_saved(app, c, box)
    elif panel == "bonus":
        draw_bonus(app, c, tr, box)
    elif panel == "log":
        draw_log(app, c, tr, box)
    else:
        draw_now(app, c, tr, box, bool(lows))


def status(tr, now, rl, fc):
    """O que fazer com o mascote, numa frase para o cartão do painel Todos: (a frase, a versão curta, cor ou None).
    Esperando (Satisfeito ou Cheio), a frase é o cronômetro: é o que diz quando voltar a este jogo."""
    if tr.out(now) is False:
        text = _("sem sinal: no ovo?")
        return text, text.split(": ")[-1], None
    kind, text = pet.advice(tr, rl)
    color = ADVICE_COLORS.get(kind)
    if kind in ("wait", "full") and fc["feed"] is not None:
        left = dur(fc["feed"])
        return _("Rende lealdade em %s") % left, left, color
    return text, text.split(":")[0], color


def draw_all(app, gs, cur, box, wall):
    """O painel Todos: um cartão para o mascote de cada jogo aberto, na ordem em que os jogos começaram. Os cartões
    têm 3, 2 ou 1 linha: a maior altura que deixa todos na tela (com jogos demais até para 1 linha, a rodinha rola).
    O clique escolhe o mascote dos outros painéis; o escolhido (ou, sem escolha, o do jogo que o widget segue) fica
    marcado."""
    v, cv, s, t = app.pet_view, app.canvas, app.s, app.t
    x0, y0, w, h = box
    fs = app.fonts["small"]
    R, gap = ROW * s, CARD_GAP * s
    n = len(gs)

    def height(g, level):
        return CARD_H[level if g.pet.known() else 2] * s

    def total(level):
        return sum(height(g, level) for g in gs) + gap * (n - 1)

    level = next((lv for lv in (0, 1, 2) if total(lv) <= h), 2)
    over = total(level) > h
    first = max(0, min(v.scroll, n - 1)) if over else 0
    v.scroll = first
    bottom = y0 + h - (R if over else 0)
    y = y0
    drawn = 0
    for g in gs[first:]:
        ch = height(g, level)
        if y + ch > bottom + 1 and drawn:
            break
        _card(app, g, g is cur, x0, y, w, ch, level, wall)
        y += ch + gap
        drawn += 1
    v.more = first + drawn < n
    tip = ""
    if v.more or first:
        tip = _("%d de %d · a rodinha rola") % (first + drawn, n)
    elif y0 + h - y >= R:
        tip = _("Clique num mascote para ver os detalhes dele")
    if tip:
        tid = cv.create_text(x0 + 2 * s, y0 + h - R / 2.0, anchor="w", text=tip, font=fs, fill=t["muted"])
        app.clip_text(tid, tip, x0 + w)


def _meter(app, xa, xb, cy, label, value, color, frac, vcol):
    """Um número com a barra dele numa linha de cartão: o rótulo, a barra e o valor."""
    cv, s, t = app.canvas, app.s, app.t
    lid = cv.create_text(xa, cy, anchor="w", text=label, font=app.fonts["small"], fill=t["muted"])
    vid = cv.create_text(xb, cy, anchor="e", text=value, font=app.fonts["num"], fill=vcol)
    bx0, bx1 = cv.bbox(lid)[2] + 6 * s, cv.bbox(vid)[0] - 6 * s
    if bx1 - bx0 >= 14 * s:
        _bar(app, bx0, cy - 2 * s, bx1, 4 * s, frac, app.readable(color) if color else t["muted"], ())


def _card(app, g, sel, x0, y, w, ch, level, wall):
    """Um cartão do painel Todos. Linha 1: o dono, o nome do mascote e, à direita, o que fazer agora. Linha 2 (cartão
    de 2 ou 3 linhas): a fome e a lealdade, cada uma com a barra. Linha 3: quando vem a alimentação automática e a
    comida na bolsa. No cartão de 1 linha, a fome vai ao lado da frase. Jogo sem mascote fora do ovo: uma linha só."""
    cv, s, t = app.canvas, app.s, app.t
    fs, fn, fh = app.fonts["small"], app.fonts["num"], app.fonts["tab"]
    tr = g.pet
    known = tr.known()
    key = ("petcard", gkey(g))
    if sel:
        fill = _mix(t["bg"], t["accent"], 0.16)
    else:
        fill = _mix(t["bg"], t["fg"], 0.09 if known and app.hover == key else 0.05)
    cv.create_polygon(_round(x0, y, x0 + w, y + ch, 7 * s), smooth=True, fill=fill, outline="")
    if sel:
        cv.create_rectangle(x0, y + 5 * s, x0 + 3 * s, y + ch - 5 * s, fill=t["accent"], outline="")
    owner = who(g)
    xa, xb = x0 + 9 * s, x0 + w - 8 * s
    if not known:
        cy = y + ch / 2.0
        rid = cv.create_text(xb, cy, anchor="e", text=_("nenhum mascote fora do ovo"), font=fs, fill=t["muted"])
        nid = cv.create_text(xa, cy, anchor="w", text=owner, font=fh, fill=t["muted"])
        app.clip_text(nid, owner, cv.bbox(rid)[0] - 8 * s)
        return
    app.hits.append((key, (x0, y, x0 + w, y + ch)))
    R = ROW * s
    now = now_ms(g, wall)
    rl = pet.rules(app.cfg, tr.cls)
    fc = pet.forecast(tr, now, rl)
    sw = CARD_SPRITE[level] * s
    if sw:
        if tr.cls is not None:
            photo = app.sprite_photo(("mob", tr.cls), int(ch - 8 * s), int(sw))
            if photo is not None:
                cv.create_image(xa + sw / 2.0, y + ch / 2.0, image=photo)
        xa += sw + 7 * s
    lines = 3 - level
    cy = y + (ch - lines * R) / 2.0 + R / 2.0
    hb = pet.band(tr.hunger, pet.HUNGER_BANDS)
    # linha 1
    text, short, color = status(tr, now, rl, fc)
    if fs.measure(text) > xb - xa - NAME_MIN * s:
        text = short
    sid = cv.create_text(xb, cy, anchor="e", text=text, font=fs, fill=app.readable(color) if color else t["muted"])
    edge = cv.bbox(sid)[0] - 8 * s
    if level == 2:                             # uma linha só: a fome ao lado da frase
        hid = cv.create_text(edge, cy, anchor="e", text="%d" % tr.hunger, font=fn,
                             fill=app.readable(HUNGER_COLORS[hb]))
        edge = cv.bbox(hid)[0] - 8 * s
    oid = cv.create_text(xa, cy, anchor="w", text=owner, font=fh, fill=t["fg"])
    app.clip_text(oid, owner, edge)
    ox = cv.bbox(oid)[2] + 7 * s
    name = shown_name(tr)[0]
    if edge - ox >= 30 * s:
        nid = cv.create_text(ox, cy, anchor="w", text=name, font=fs, fill=t["muted"])
        app.clip_text(nid, name, edge)
    if level == 2:
        return
    # linha 2: a fome e a lealdade
    cy += R
    mid = (xa + xb) / 2.0
    _meter(app, xa, mid - 7 * s, cy, _("Fome"), "%d" % tr.hunger, HUNGER_COLORS[hb], tr.hunger / float(pet.FULL),
           t["fg"])
    if tr.loyalty is None:
        _meter(app, mid + 7 * s, xb, cy, _("Lealdade"), "?", None, 0.0, t["muted"])
    else:
        lb = pet.band(tr.loyalty, pet.LOYALTY_BANDS)
        # a lealdade guardada (sessão pega no meio, sem a ficha) fica apagada até o jogo dizer o número
        _meter(app, mid + 7 * s, xb, cy, _("Lealdade"), "%d" % tr.loyalty, LOYALTY_COLORS[lb],
               tr.loyalty / float(pet.MAX_LOYALTY), t["muted"] if tr.loyalty_saved else t["fg"])
    if level == 1:
        return
    # linha 3: a alimentação automática (ou a fome zerando) e a comida na bolsa
    cy += R
    edge = xb
    food = food_left(g, tr)
    if food is not None:
        low = food[1] < pet.LOW_FOOD
        vid = cv.create_text(xb, cy, anchor="e", text="%d" % food[1], font=fn, fill=app.readable(BAD) if low else t["fg"])
        lid = cv.create_text(cv.bbox(vid)[0] - 5 * s, cy, anchor="e", text=_("Comida"), font=fs, fill=t["muted"])
        edge = cv.bbox(lid)[0] - 10 * s
    if tr.out(now) is not False:
        if tr.hunger > pet.AUTO_AT:
            auto = pet.CLIENT.pet(tr.cls).get("auto", True)
            label, left, vcol = (_("Automática em") if auto else _("Com fome em")), fc["auto"], t["fg"]
        else:
            label, left, vcol = _("Fome zerada em"), fc["empty"], app.readable(BAD)
        value = dur(left) if left is not None else "—"
        lid = cv.create_text(xa, cy, anchor="w", text=label, font=fs, fill=t["muted"])
        app.clip_text(lid, label, edge - fn.measure(value) - 5 * s)
        cv.create_text(cv.bbox(lid)[2] + 5 * s, cy, anchor="w", text=value, font=fn, fill=vcol)


def draw_marquee(app, x0, y0, w, hh, text):
    """Um letreiro vermelho passando da direita para a esquerda. O texto anda sozinho (um trabalho do Tk move os
    itens), sem redesenhar o widget; a posição sai do relógio, então um redesenho no meio não dá tranco."""
    v, cv, s, t = app.pet_view, app.canvas, app.s, app.t
    f = app.fonts["tab"]
    cv.create_polygon(_round(x0, y0, x0 + w, y0 + hh, 6 * s), smooth=True, fill=RED, outline="")
    period = f.measure(text) + MARQ_GAP * s
    off = (time.time() * MARQ_PX_S * s) % period
    v.marq = (period, off)
    x = x0 - off
    while x < x0 + w + period:
        cv.create_text(x, y0 + hh / 2.0, anchor="w", text=text, font=f, fill="#ffffff", tags=("petmarq",))
        x += period
    # o que passa das pontas da faixa fica coberto (o canvas não corta um texto)
    for xa, xb in ((1.5 * s, x0), (x0 + w, app.W - 1.5 * s)):
        cv.create_rectangle(xa, y0, xb, y0 + hh, fill=t["bg"], outline="")
    if v.marq_job is None:
        v.marq_job = app.root.after(33, lambda: _marquee_step(app))


def _marquee_step(app):
    v = app.pet_view
    if v is None:
        return
    v.marq_job = None
    try:
        cv = app.canvas
        if v.marq is None or not cv.find_withtag("petmarq"):
            return                             # o letreiro saiu da tela: o próximo desenho religa
        period, cur = v.marq
        new = (time.time() * MARQ_PX_S * app.s) % period
        cv.move("petmarq", cur - new, 0)
        v.marq = (period, new)
        v.marq_job = app.root.after(33, lambda: _marquee_step(app))
    except tk.TclError:
        pass


def _frames(app, v, cls, bw, bh):
    """Os quadros do mascote parado, de frente, do tamanho da caixa: ([imagens], ms por quadro), ou None sem o desenho
    (ou enquanto o jogo carrega: o próximo desenho tenta de novo)."""
    key = (cls, int(bw) // SPRITE_STEP, int(bh) // SPRITE_STEP, round(app.s, 3))
    if v.frames_key == key:
        return v.frames
    if getattr(app, "resize", None) and v.frames is not None and v.frames_key[0] == cls:
        return v.frames                        # arrastando o canto: os de antes, os novos saem quando ele parar
    if sprites.MONSTERS.book is None:
        return None
    s = app.s
    made = app.mob_acts(cls, (sprites.MOB_IDLE,), key[1] * SPRITE_STEP / s, key[2] * SPRITE_STEP / s, 0)
    v.frames_key = key
    v.frames = made.get(sprites.MOB_IDLE)
    return v.frames


def _animate(app):
    """Troca o quadro do mascote no canvas no ritmo do .act dele (sem redesenhar o widget)."""
    v = app.pet_view
    if v is None:
        return
    v.anim_job = None
    fr = v.frames
    if not fr or len(fr[0]) < 2:
        return
    photos, ms = fr
    try:
        if app.canvas.find_withtag("petsprite"):
            app.canvas.itemconfigure("petsprite", image=photos[int(time.time() * 1000 / ms) % len(photos)])
        v.anim_job = app.root.after(int(max(40, ms)), lambda: _animate(app))
    except tk.TclError:
        pass


def _bar(app, x0, y, x1, h, frac, color, marks):
    """Uma barra com as divisas das faixas."""
    cv, t = app.canvas, app.t
    cv.create_rectangle(x0, y, x1, y + h, fill=t["track"], outline="")
    if frac > 0:
        cv.create_rectangle(x0, y, x0 + max(1, (x1 - x0) * min(1.0, frac)), y + h, fill=color, outline="")
    for m in marks:
        x = x0 + (x1 - x0) * m
        cv.create_line(x, y - 1, x, y + h + 1, fill=_mix(t["bg"], t["fg"], 0.55))


def draw_sprite(app, tr, cx, base_y, bw, bh):
    """O mascote animado, com a sombra nos pés; sem os quadros, o desenho parado; sem o jogo (ou sem saber a espécie),
    nada."""
    v, cv, s, t = app.pet_view, app.canvas, app.s, app.t
    if tr.cls is None:
        return
    cv.create_oval(cx - bw * 0.30, base_y - 5 * s, cx + bw * 0.30, base_y + 3 * s,
                   fill=_mix(t["track"], "#000000", 0.25), outline="")
    fr = None
    try:
        fr = _frames(app, v, tr.cls, bw, bh)
    except Exception:  # noqa: BLE001 - sem o desenho o modo funciona do mesmo jeito
        app.log_error(*sys.exc_info())
    if fr and fr[0]:
        photos, ms = fr
        cv.create_image(cx, base_y, anchor="s", image=photos[int(time.time() * 1000 / ms) % len(photos)],
                        tags=("petsprite",))
        if len(photos) > 1 and v.anim_job is None:
            v.anim_job = app.root.after(int(max(40, ms)), lambda: _animate(app))
        return
    photo = app.sprite_photo(("mob", tr.cls), int(bh), int(bw))
    if photo is not None:
        cv.create_image(cx, base_y, anchor="s", image=photo)


def foot_text(app, c, tr, wall, talk=True):
    """A linha de baixo do painel Agora: (texto, cor). A fala do mascote enquanto dura (quando ela não está no
    palco); senão o último acontecimento."""
    v, t = app.pet_view, app.t
    if talk and v.said is not None and wall <= v.said[1]:
        return "“%s”" % v.said[0], t["accent"]
    rows = diary(app, c, tr)
    if rows:
        when, text, color = rows[0]
        return "%s  %s" % (clock(c, when), text), color or t["muted"]
    return "", t["muted"]


def now_rows(app, c, tr, now, rl, fc, food):
    """As linhas dos dois blocos do painel Agora: (as da fome, as da lealdade). Cada uma: (importância, rótulo, valor,
    cor do valor ou None); a importância menor fica quando a altura não dá para todas."""
    hun, loy = [], []
    gone = tr.out(now) is False
    maxed = tr.loyalty is not None and tr.loyalty >= pet.MAX_LOYALTY

    def left(ms):
        return dur(ms) if ms is not None else "—"
    if not gone:
        if tr.hunger > pet.FEED_MAX:
            hun.append((1, _("Alimentar rende lealdade em"), left(fc["feed"]), None))
        elif not maxed:
            hun.append((1, _("Alimentar rende lealdade"), _("agora"), GOOD))
        if tr.hunger > pet.AUTO_AT:
            auto = pet.CLIENT.pet(tr.cls).get("auto", True)
            hun.append((2, _("Alimentação automática em") if auto else _("Fica com fome (25) em"), left(fc["auto"]),
                        None))
        else:
            hun.append((2, _("Fome zerada em"), left(fc["empty"]), BAD))
        if fc["tick"] is not None:
            hun.append((7, _("Próximo ponto de fome em"), dur(fc["tick"]) if not fc["late"] else _("agora"), None))
    if food is not None:
        low = food[1] < pet.LOW_FOOD
        hun.append((1 if low else 5, _("Comida na bolsa"), "%d" % food[1], BAD if low else None))
    if tr.loyalty is None:
        loy.append((3, _("Aparece ao abrir as informações dele no jogo"), "", None))
        return hun, loy
    nt = pet.next_tier(tr.loyalty)
    target = nt[0] if nt else (None if maxed else pet.MAX_LOYALTY)
    if target is None:
        loy.append((3, _("Lealdade no máximo"), "%d" % pet.MAX_LOYALTY, GOLD))
    else:
        label = (_("Para %s (%d)") % (pet.band_name(nt[1]), nt[0])) if nt else _("Para o máximo (1000)")
        loy.append((3, label, _("faltam %d") % (target - tr.loyalty), None))
        eta = pet.loyalty_eta(tr, fc, rl, target)
        if eta and eta[0] is not None:
            loy.append((4, _("Alimentando na fome 75"), _("≈ %s de jogo") % span(eta[0]), None))
        if eta and eta[1] is not None:
            loy.append((8, _("Só com a automática"), _("≈ %s de jogo") % span(eta[1]), None))
    got = today(app, c, tr)
    if got is not None and (got[0] or got[1]):
        loy.append((6, _("Hoje"), "%+d" % got[0] + (" · −%d" % got[1] if got[1] else ""), GOOD if got[0] else BAD))
    return hun, loy


def _fit(hun, loy, n):
    """As n linhas mais importantes dos dois blocos, na ordem de cada um."""
    if n >= len(hun) + len(loy):
        return hun, loy
    keep = set(id(r) for r in sorted(hun + loy, key=lambda r: r[0])[:max(0, n)])
    return [r for r in hun if id(r) in keep], [r for r in loy if id(r) in keep]


def draw_now(app, c, tr, box, low=False):
    """O painel Agora: o mascote e dois blocos do mesmo desenho, Fome e Lealdade (o usuário, 2026-12-06: "achei que a
    centralização não ficou boa. Os textos estão todos empilhados em cima e não seguem um padrão"). Cada bloco: o
    rótulo, o número e a faixa, a barra, e as linhas dele (rótulo à esquerda, valor à direita, a mesma letra em
    todas). Num widget alto o mascote fica num palco em cima e o que sobra da altura é repartido por igual em volta
    do palco e dos blocos; num baixo, o mascote à esquerda e os blocos à direita, no meio da altura. Sem saber a
    espécie (sessão pega no meio, sem nada guardado) não há mascote para desenhar: só os blocos, no meio."""
    v, cv, s, t = app.pet_view, app.canvas, app.s, app.t
    x0, y0, w, h = box
    fs, fn, fh = app.fonts["small"], app.fonts["num"], app.fonts["tab"]
    wall = time.time()
    now = now_ms(c, wall)
    rl = pet.rules(app.cfg, tr.cls)
    fc = pet.forecast(tr, now, rl)
    hun, loy = now_rows(app, c, tr, now, rl, fc, food_left(c, tr))
    bonus = bonus_now(tr)
    bonus_text = " · ".join(bonus)
    label_b = _("Bônus agora")
    R, HD, G = ROW * s, HEAD_H * s, GAP * s
    foot = (ROW + 3) * s if h >= 110 * s and not low else 0
    bh = h - foot
    cw = min(w, COL_MAX * s)

    def bonus_rows(width):
        if not bonus:
            return 0
        return 1 if fs.measure(bonus_text) <= width - fs.measure(label_b) - 20 * s else 2

    full = 2 * HD + G + (len(hun) + len(loy) + bonus_rows(cw)) * R
    free = bh - full
    stacked = tr.cls is not None and free >= (STAGE_MIN + 12) * s
    if stacked:
        xa = x0 + (w - cw) / 2.0
        xb = xa + cw
        pad = min(PAD_MAX * s, max(3 * s, (free - STAGE_MAX * s) / 4.0))
        sh = min(max(STAGE_MAX * s, 0.42 * bh), free - 4 * pad)
        out = (free - sh - 4 * pad) / 2.0      # o que ainda sobra: por igual em cima e embaixo
        sy = y0 + out + pad
        cv.create_polygon(_round(xa, sy, xb, sy + sh, 8 * s), smooth=True, fill=_mix(t["bg"], t["fg"], 0.05),
                          outline="")
        if v.said is not None and wall <= v.said[1]:
            text = "“%s”" % v.said[0]
            tid = cv.create_text(xa + 8 * s, sy + 4 * s + R / 2.0, anchor="w", text=text, font=fs, fill=t["accent"])
            app.clip_text(tid, text, xb - 8 * s)
        draw_sprite(app, tr, (xa + xb) / 2.0, sy + sh - 7 * s, min(cw - 20 * s, 190 * s), sh - (ROW + 14) * s)
        y = sy + sh + pad
        gap = G + pad
    else:
        if tr.cls is None:                     # sem a espécie: os blocos numa coluna no meio
            xa = x0 + (w - cw) / 2.0
            xb = xa + cw
        else:
            bw = max(54 * s, min(96 * s, w * 0.30))
            xa, xb = x0 + bw + 8 * s, x0 + w
        n = int(max(0.0, bh - 2 * HD - G) // R)
        hun, loy = _fit(hun, loy, n)
        used = len(hun) + len(loy)
        if used + bonus_rows(xb - xa) > n:
            bonus = []
        block = 2 * HD + G + (used + bonus_rows(xb - xa)) * R
        gap = G + (min(PAD_MAX * s, max(0.0, (bh - block) / 3.0)) if tr.cls is None else 0)
        y = y0 + max(0.0, (bh - block - (gap - G)) / 2.0)
        if tr.cls is not None:
            sh = max(40 * s, min(bh - 6 * s, bw * 1.35))
            base = min(y0 + bh - 3 * s, max(y0 + sh, y + block / 2.0 + sh / 2.0))
            draw_sprite(app, tr, x0 + bw / 2.0, base, bw - 4 * s, sh - 8 * s)

    def head(label, value, state, color, frac, marks, y):
        cy = y + R / 2.0
        col = app.readable(color) if color else t["muted"]
        nx = xb
        if state:
            sid = cv.create_text(xb, cy, anchor="e", text=state, font=fs, fill=col)
            nx = cv.bbox(sid)[0] - 5 * s
        cv.create_text(nx, cy, anchor="e", text=value, font=fn, fill=t["fg"])
        cv.create_text(xa, cy, anchor="w", text=label, font=fh, fill=t["fg"])
        _bar(app, xa, y + R + 2 * s, xb, 5 * s, frac, col, marks)
        return y + HD

    def row(r, y):
        _p, label, value, color = r
        cy = y + R / 2.0
        edge = xb
        if value:
            vid = cv.create_text(xb, cy, anchor="e", text=value, font=fn,
                                 fill=app.readable(color) if color else t["fg"])
            edge = cv.bbox(vid)[0] - 6 * s
        lid = cv.create_text(xa + 8 * s, cy, anchor="w", text=label, font=fs, fill=t["muted"])
        app.clip_text(lid, label, edge)
        return y + R

    hb = pet.band(tr.hunger, pet.HUNGER_BANDS)
    y = head(_("Fome"), "%d" % tr.hunger, pet.band_name(hb), HUNGER_COLORS[hb], tr.hunger / float(pet.FULL),
             (pet.AUTO_AT / 100.0, pet.FEED_MAX / 100.0, pet.SAT_MAX / 100.0), y)
    for r in hun:
        y = row(r, y)
    y += gap
    if tr.loyalty is None:
        y = head(_("Lealdade"), "?", "", None, 0.0, (0.10, 0.25, 0.75, 0.91), y)
    else:
        lb = pet.band(tr.loyalty, pet.LOYALTY_BANDS)
        state = pet.band_name(lb)
        if tr.loyalty_saved:                   # sessão pega no meio: o número é o da última vez que ele foi visto
            state = _("%s (guardada)") % state
        y = head(_("Lealdade"), "%d" % tr.loyalty, state, LOYALTY_COLORS[lb],
                 tr.loyalty / float(pet.MAX_LOYALTY), (0.10, 0.25, 0.75, 0.91), y)
    for r in loy:
        y = row(r, y)
    if bonus and y + R <= y0 + bh + 1:
        # o bônus da faixa de agora: o texto à direita, quebrando em duas linhas se precisar
        lid = cv.create_text(xa + 8 * s, y + R / 2.0, anchor="w", text=label_b, font=fs, fill=t["muted"])
        lx = cv.bbox(lid)[2] + 10 * s
        bid = cv.create_text(xb, y + 1 * s, anchor="ne", text=bonus_text, font=fs, fill=t["fg"],
                             width=max(60 * s, xb - lx), justify="right")
        if cv.bbox(bid)[3] > y0 + bh + 1:               # não cabe em duas: uma só, cortada
            cv.delete(bid)
            bid = cv.create_text(lx, y + R / 2.0, anchor="w", text=bonus_text, font=fs, fill=t["fg"])
            app.clip_text(bid, bonus_text, xb)
    if foot:
        text, color = foot_text(app, c, tr, wall, talk=not stacked)
        if text:
            fx = xa if stacked else x0 + 2 * s
            fid = cv.create_text(fx, y0 + h - (ROW + 1) * s / 2.0, anchor="w", text=text, font=fs, fill=color)
            app.clip_text(fid, text, xb if stacked else x0 + w)


def today(app, c, tr):
    """Quanto a lealdade do mascote mudou hoje (o que ficou guardado dele): (ganho, perda), ou None sem registro."""
    row = pet.settings(app.cfg)["pets"].get(pet.pet_key(c.session.player, tr))
    if not isinstance(row, dict):
        return None
    day = time.localtime()
    return pet.gained(row, time.mktime((day.tm_year, day.tm_mon, day.tm_mday, 0, 0, 0, 0, 0, -1)))


def bonus_now(tr):
    """As linhas do bônus da faixa de lealdade de agora (a descrição do ovo no jogo), sem o ponto final."""
    tier = pet.TIER_OF.get(pet.band(tr.loyalty, pet.LOYALTY_BANDS))
    return [ln.rstrip(". ") for ln in (pet.CLIENT.pet(tr.cls).get("bonus") or {}).get(tier) or []]


def diary(app, c, tr):
    """O que aconteceu com o mascote nesta gravação, o mais novo primeiro: [(t, texto, cor ou None)]."""
    out = []
    for f in tr.feeds:
        if not f["ok"]:
            out.append((f["t"], _("A alimentação falhou (sem comida?)"), BAD))
            continue
        b = f["before"]
        gain = f["loyal1"] - f["loyal0"] if f["loyal0"] is not None and f["loyal1"] is not None else None
        if b is None:
            text = _("Alimentado")
        elif f["auto"]:
            text = _("Alimentação automática (fome %d)") % b
        else:
            text = _("Alimentado com fome %d") % b
        color = None
        if gain is None:
            tail = _("sem ganho") if b is not None and b > pet.FEED_MAX else ""
        elif gain > 0:
            tail, color = _("+%d de lealdade (%d)") % (gain, f["loyal1"]), GOOD
        elif gain < 0:
            tail, color = _("%d de lealdade (%d)") % (gain, f["loyal1"]), BAD
        else:
            tail = _("lealdade no máximo") if f["loyal1"] >= pet.MAX_LOYALTY else _("sem ganho")
        out.append((f["t"], text + (": " + tail if tail else ""), color))
    for ch in tr.changes:
        why = tr.why(ch)
        if why == "fed":
            continue
        d = ch["new"] - ch["old"]
        if why == "death":
            out.append((ch["t"], _("Você morreu: %d de lealdade (%d)") % (d, ch["new"]), BAD))
        elif why == "unseen":
            out.append((ch["t"], _("A lealdade mudou fora da gravação: %d → %d") % (ch["old"], ch["new"]), None))
        else:
            out.append((ch["t"], _("Lealdade %+d (%d)") % (d, ch["new"]), GOOD if d > 0 else BAD))
    for when, ev, extra in tr.events:
        if ev == "tier":
            out.append((when, _("A lealdade agora é %s") % pet.loyalty_name(extra), GOLD))
    out.sort(key=lambda r: -r[0])
    return out


def _lines(app, x0, y0, w, h, rows, first, hint=""):
    """Desenha linhas de texto que quebram na largura, a partir da de número `first`, até onde couber; embaixo, a
    dica (ou "a rodinha rola" quando há mais). `rows`: [(texto, cor, recuo, fonte)]. Guarda em v.more se sobrou."""
    v, cv, s, t = app.pet_view, app.canvas, app.s, app.t
    fs = app.fonts["small"]
    bottom = y0 + h - ROW * s
    first = max(0, min(first, max(0, len(rows) - 1)))
    v.scroll = first
    y = y0
    shown = 0
    for text, color, indent, font in rows[first:]:
        tid = cv.create_text(x0 + indent, y, anchor="nw", text=text, font=font or fs, fill=color or t["fg"],
                             width=max(40, w - indent))
        y1 = cv.bbox(tid)[3]
        if y1 > bottom and shown:
            cv.delete(tid)
            break
        y = y1 + 2 * s
        shown += 1
    v.more = first + shown < len(rows)
    tip = _("%d de %d · a rodinha rola") % (first + shown, len(rows)) if (v.more or first) else hint
    if tip:
        tid = cv.create_text(x0 + 2 * s, y0 + h - ROW * s / 2, anchor="w", text=tip, font=fs, fill=t["muted"])
        app.clip_text(tid, tip, x0 + w)


def draw_bonus(app, c, tr, box):
    """O painel Bônus: o que cada faixa de lealdade dá (a descrição do ovo no jogo), a de agora em destaque; depois a
    comida, a alimentação automática e a evolução."""
    v, s, t = app.pet_view, app.s, app.t
    x0, y0, w, h = box
    cl = pet.CLIENT
    p = cl.pet(tr.cls)
    if cl.pets is None:
        app.canvas.create_text(x0 + w / 2, y0 + h / 2, text=_("Lendo as tabelas do jogo…"), font=app.fonts["small"],
                               fill=t["muted"])
        return
    names = pet.BAND_NAMES.get(i18n.LANG, pet.BAND_NAMES["pt"])
    cur = pet.TIER_OF.get(pet.band(tr.loyalty, pet.LOYALTY_BANDS))
    tiers = (("low", "%s / %s (0–249)" % (names["lowest"], names["low"]), LOYALTY_COLORS["low"]),
             ("none", "%s (250–749)" % names["none"], LOYALTY_COLORS["none"]),
             ("normal", "%s (750–909)" % names["normal"], LOYALTY_COLORS["normal"]),
             ("high", "%s (910–1000)" % names["high"], LOYALTY_COLORS["high"]))
    rows = []
    bonus = p.get("bonus") or {}
    semi = app.fonts["tab"]
    for key, label, color in tiers:
        if key not in bonus:                   # só as faixas que o jogo descreve
            continue
        here = key == cur
        rows.append((("▶ " if here else "") + label, app.readable(color) if here else t["muted"], 0, semi))
        rows.append((" · ".join(ln.rstrip(". ") for ln in bonus.get(key) or ["—"]), t["fg"] if here else t["muted"],
                     10 * s, None))
    if not bonus:
        rows = [(_("O jogo não descreve bônus para este mascote."), t["muted"], 0, None)]
    food = cl.item(p.get("food"))
    if food:
        rows.append((_("Comida: %s") % food, t["fg"], 0, None))
    if p:
        rows.append((_("Alimentação automática: esta espécie tem") if p.get("auto")
                     else _("Alimentação automática: esta espécie não tem"), t["fg"], 0, None))
    for dst, mats in p.get("evo_to") or []:
        rows.append((_("Evolui para %s: %s") % (cl.species(dst) or "?", ", ".join(
            "%d %s" % (q, cl.item(i) or "#%d" % i) for i, q in mats)), t["fg"], 0, None))
    if p.get("evo_from"):
        rows.append((_("Evoluiu de %s") % (cl.species(p["evo_from"]) or "?"), t["muted"], 0, None))
    _lines(app, x0 + 2 * s, y0, w - 4 * s, h, rows, v.scroll, _("Os bônus valem com o mascote fora do ovo"))


def saved_rows(app, skip=None):
    """As linhas dos mascotes guardados: [(texto, cor, recuo, fonte)]. Com apelido: "apelido (espécie)"; sem: a
    espécie."""
    t = app.t
    rows = []
    for r in pet.saved_pets(app.cfg, skip):
        species = pet.CLIENT.species(r.get("cls")) or _("Mascote")
        nick = "" if meter.HIDE_NAMES else pet.nick(r.get("name"), r.get("renamed", True))
        name = "%s (%s)" % (nick, species) if nick else species
        when = time.strftime("%d/%m %H:%M", time.localtime(r.get("seen", 0)))
        rows.append((_("%s: lealdade %s (%s) · fome %s · visto em %s")
                     % (name, r.get("loyalty"), pet.loyalty_name(r.get("loyalty")), r.get("hunger"), when),
                     t["muted"], 0, None))
    return rows


def draw_log(app, c, tr, box):
    """O painel Diário: o saldo de hoje, cada alimentação e cada perda desta gravação, e os outros mascotes."""
    v, s, t = app.pet_view, app.s, app.t
    x0, y0, w, h = box
    rows = []
    key = pet.pet_key(c.session.player, tr)
    got = today(app, c, tr)
    if got is not None:
        up, down = got
        text = _("Hoje: +%d de lealdade") % up
        if down:
            text += " · −%d" % down
        rows.append((text, t["fg"], 0, app.fonts["tab"]))
    for when, text, color in diary(app, c, tr):
        rows.append(("%s  %s" % (clock(c, when), text), app.readable(color) if color else t["fg"], 0, None))
    if len(rows) <= 1:
        rows.append((_("Nada aconteceu com ele nesta gravação ainda."), t["muted"], 0, None))
    others = saved_rows(app, key)
    if others:
        rows.append((_("Outros mascotes guardados"), t["muted"], 0, app.fonts["tab"]))
        rows += others
    _lines(app, x0 + 2 * s, y0, w - 4 * s, h, rows, v.scroll)


def draw_saved(app, c, box):
    """Sem mascote à vista nesta gravação: os guardados (a fome não cai com o personagem fora do jogo nem com o
    mascote no ovo, então o que ficou guardado vale na volta)."""
    v, cv, s, t = app.pet_view, app.canvas, app.s, app.t
    x0, y0, w, h = box
    rows = saved_rows(app)
    if not rows:
        cv.create_text(x0 + w / 2, y0 + h / 2, font=app.fonts["small"], fill=t["muted"], width=w - 16 * s,
                       justify="center",
                       text=_("O mascote aparece aqui quando estiver fora do ovo: ao entrar no jogo, ao trocar de "
                              "mapa ou ao abrir a ficha dele."))
        return
    rows.insert(0, (_("Mascotes guardados (da última vez que foram vistos)"), t["fg"], 0, app.fonts["tab"]))
    _lines(app, x0 + 2 * s, y0, w - 4 * s, h, rows, v.scroll)


# ------------------------------------------------------------------ menus

def menu(app):
    """Botão direito no modo Mascote: o painel, os sons e sair."""
    m = app.new_menu()
    var = app.keep(tk.StringVar(app.root, panel_now(app)))
    for key, label in panels(app):
        m.add_radiobutton(label=label, variable=var, value=key, command=lambda k=key: set_panel(app, k))
    m.add_separator()
    m.add_cascade(label=_("Sons do mascote"), menu=sound_menu(app, m))
    m.add_separator()
    m.add_command(label=_("Sair do modo Mascote"), command=lambda: toggle(app))
    return m


def set_sound(app, event, value):
    pet.settings(app.cfg)["sounds"][event] = value
    app.save()
    vc = pet.voice(app.cfg, event)
    if vc:
        app.play_pet_sound(vc)


def set_volume(app, value):
    pet.settings(app.cfg)["volume"] = int(value)
    app.save()
    vc = next((pet.voice(app.cfg, k) for k, _n, _d in pet.EVENTS if pet.voice(app.cfg, k)), None)
    app.play_pet_sound(vc or (sounds.KEYS[0], "medio"))


def sound_menu(app, parent):
    """Um som para cada acontecimento do mascote (o usuário pediu "alertas sonoros"), da mesma lista dos efeitos
    acompanhados, e o volume. Só o da pouca comida nasce com som; os outros, em "Sem som"."""
    sm = app.new_menu(parent)
    ps = pet.settings(app.cfg)
    for key, label, default in pet.EVENTS:
        sub = app.new_menu(sm)
        cur = ps["sounds"].get(key, "default")
        if cur == "default" and default is None:
            cur = None
        var = app.keep(tk.StringVar(app.root, "default" if cur == "default" else (cur[0] if cur else "-")))
        if default is not None:
            sub.add_radiobutton(label=_("Padrão (%s)") % sounds.label(default[0]), variable=var, value="default",
                                command=lambda k=key: set_sound(app, k, "default"))
        sub.add_radiobutton(label=_("Sem som"), variable=var, value="-", command=lambda k=key: set_sound(app, k, None))
        sub.add_separator()
        for snd in sounds.KEYS:
            sub.add_radiobutton(label=sounds.label(snd), variable=var, value=snd,
                                command=lambda k=key, sd=snd: set_sound(app, k, [sd, "medio"]))
        sm.add_cascade(label=_(label), menu=sub)
    vol = app.new_menu(sm)
    vv = app.keep(tk.IntVar(app.root, ps["volume"]))
    for value in (20, 35, 50, 65, 80, 100):
        vol.add_radiobutton(label="%d%%" % value, variable=vv, value=value, command=lambda x=value: set_volume(app, x))
    sm.add_cascade(label=_("Volume"), menu=vol)
    return sm
