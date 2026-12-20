# -*- coding: utf-8 -*-
"""A janela de busca dos sons da pasta da pessoa.

Uma pasta pequena cabe inteira nos menus e nas caixas de escolha. A pasta de sons exportada do jogo tem perto de
3 mil arquivos (o usuário, 2026-12-15: "não dá pra ver a maioria dos itens"): aí os menus e as caixas mostram só os
sons em uso e uma entrada que abre esta janela, com a busca por nome, a lista inteira e o botão de ouvir.
"""

import sys
import tkinter as tk

import itemping
import sounds
from fmt import full
from i18n import _

ROWS = 16                     # linhas da lista à vista
WIDTH = 46                    # largura da lista, em letras


def names(folder):
    """[(chave, nome sem o "♪", nome para a busca)] dos sons da pasta."""
    return [(k, n[2:] if n.startswith("♪ ") else n, itemping.norm(n)) for k, n in sounds.custom_sounds(folder)]


def match(rows, text):
    """As linhas de `names` que têm todas as palavras digitadas (sem acento nem maiúscula), na ordem da pasta."""
    words = itemping.norm(text or "").split()
    return [r for r in rows if all(w in r[2] for w in words)] if words else list(rows)


def pick(app, current, apply, parent=None, tone=None, volume=None):
    """Abre a janela (uma por vez; não trava o widget). `current`: a chave do som em uso, que nasce escolhida;
    `apply(chave)` recebe o som que a pessoa escolheu; `tone` e `volume`: como o botão de ouvir toca. Devolve as
    partes da janela (para os testes)."""
    old = getattr(app, "sound_win", None)
    if old is not None:
        try:
            old.destroy()
        except tk.TclError:
            pass
    folder = app.cfg.get("sound_folder")
    rows = names(folder)
    th, s = app.theme(), app.s
    f_text, f_small = app.fonts["text"], app.fonts["small"]
    win = app.sound_win = tk.Toplevel(parent or app.root)
    win.title(_("Sons da pasta"))
    win.configure(bg=th["bg"])
    win.resizable(False, False)
    try:
        if parent is not None:
            win.transient(parent)
        win.attributes("-topmost", True)
    except tk.TclError:
        pass
    box = tk.Frame(win, bg=th["bg"], padx=int(14 * s), pady=int(12 * s))
    box.pack(fill="both", expand=True)
    tk.Label(box, text=_("Digite um pedaço do nome do som:"), bg=th["bg"], fg=th["fg"], font=f_text,
             anchor="w").pack(fill="x")
    var = tk.StringVar(win, "")
    ent = tk.Entry(box, textvariable=var, font=f_text, bg=th["btn"], fg=th["fg"], relief="flat",
                   insertbackground=th["fg"])
    ent.pack(fill="x", pady=(int(6 * s), int(6 * s)), ipady=int(3 * s))
    mid = tk.Frame(box, bg=th["bg"])
    mid.pack(fill="both", expand=True)
    bar = tk.Scrollbar(mid, orient="vertical")
    lst = tk.Listbox(mid, height=ROWS, width=WIDTH, font=f_text, bg=th["btn"], fg=th["fg"], relief="flat",
                     highlightthickness=0, activestyle="none", exportselection=False,
                     selectbackground=th["accent"], selectforeground=th["bg"], yscrollcommand=bar.set)
    bar.configure(command=lst.yview)
    lst.pack(side="left", fill="both", expand=True)
    bar.pack(side="left", fill="y")
    info = tk.Label(box, text="", bg=th["bg"], fg=th["muted"], font=f_small, anchor="w", justify="left",
                    wraplength=int(360 * s))
    info.pack(fill="x", pady=(int(6 * s), 0))
    btns = tk.Frame(box, bg=th["bg"])
    btns.pack(fill="x", pady=(int(8 * s), 0))
    p = dict(win=win, var=var, list=lst, info=info, shown=[], rows=rows)

    def close(_e=None):
        if getattr(app, "sound_win", None) is win:
            app.sound_win = None
        try:
            win.destroy()
        except tk.TclError:
            pass

    def chosen():
        sel = lst.curselection()
        return p["shown"][sel[0]][0] if sel and sel[0] < len(p["shown"]) else None

    def fill(*_a):
        keep = chosen() or current
        p["shown"] = match(rows, var.get())
        lst.delete(0, "end")
        if p["shown"]:
            lst.insert("end", *[r[1] for r in p["shown"]])
        at = next((i for i, r in enumerate(p["shown"]) if r[0] == keep), 0 if var.get().strip() else None)
        if at is not None and p["shown"]:
            lst.selection_set(at)
            lst.see(at)
        if not rows:
            info.configure(text=_("A pasta de sons não tem nenhum .wav ou .mp3 de até 10 MB."))
        else:
            info.configure(text=_("%s de %s sons · duplo clique escolhe · espaço toca") % (full(len(p["shown"])),
                                                                                         full(len(rows))))

    def listen(_e=None):
        key = chosen()
        if key:
            # o módulo que está rodando (no exe é o __main__; um "import dpsmeter" carregaria outra cópia do programa)
            mod = sys.modules[type(app).__module__]
            mod.play_sound((key, tone or "medio"), app.cfg.get("tracker_volume", 40) if volume is None else volume)
        return "break"

    def use(_e=None):
        key = chosen()
        if key:
            close()
            apply(key)
        return "break"

    def to_list(_e=None):
        if p["shown"]:
            if not lst.curselection():
                lst.selection_set(0)
            lst.focus_set()
        return "break"

    for text, cmd, accent, side in (("▶ " + _("Ouvir"), listen, False, "left"), (_("Usar"), use, True, "right"),
                                    (_("Cancelar"), close, False, "right")):
        tk.Button(btns, text=text, command=cmd, font=f_small, relief="flat", cursor="hand2", padx=int(12 * s),
                  bg=th["accent"] if accent else th["btn"], fg=th["bg"] if accent else th["fg"],
                  activebackground=th["accent"] if accent else th["btn"]).pack(
                      side=side, padx=(0, int(6 * s)) if side == "left" else (int(6 * s), 0))
    var.trace_add("write", fill)
    lst.bind("<Double-Button-1>", use)
    lst.bind("<space>", listen)
    ent.bind("<Down>", to_list)
    win.bind("<Return>", use)
    win.bind("<Escape>", close)
    win.protocol("WM_DELETE_WINDOW", close)
    fill()
    win.update_idletasks()
    if parent is not None:                     # sobre a janela que a abriu (a análise)
        x = parent.winfo_rootx() + max(0, (parent.winfo_width() - win.winfo_width()) // 2)
        y = parent.winfo_rooty() + max(0, (parent.winfo_height() - win.winfo_height()) // 3)
    else:                                      # ao lado do widget (do lado que couber na tela)
        x = app.root.winfo_x() + app.root.winfo_width() + 8
        if x + win.winfo_width() > app.root.winfo_screenwidth():
            x = max(0, app.root.winfo_x() - win.winfo_width() - 8)
        y = app.root.winfo_y()
    win.geometry("+%d+%d" % (max(0, x), max(0, y)))
    try:
        ent.focus_force()
    except tk.TclError:
        pass
    p.update(close=close, use=use, listen=listen, fill=fill, chosen=chosen)
    app.sound_parts = p
    return p
