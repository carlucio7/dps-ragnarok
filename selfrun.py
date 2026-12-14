# -*- coding: utf-8 -*-
"""Como o programa abre outra cópia de si mesmo: a captura de rede, os relatórios de teste, as leituras em segundo
plano (learnfolder, dropfill) e a troca de idioma.

No pacote de um arquivo só, a cópia que herda o ambiente não extrai nada: o lançador vê as variáveis _PYI_* do pai e
roda da pasta temporária dele (sys._MEIPASS). Quando o pai fecha, o lançador dele apaga essa pasta (medido
2026-12-13: de 961 arquivos sobram os ~14 que algum processo tem abertos, em menos de um segundo) e a cópia fica sem
ela. A que ainda estava abrindo morria com a janela "Failed to execute script 'dpsmeter' ... No module named
'unicodedata'" (relato de um usuário: o erro aparecia ao fechar o programa); a que seguia trabalhando perdia as
tabelas de data\\ e tudo o que ainda não tinha carregado.

Com PYINSTALLER_RESET_ENVIRONMENT=1 o lançador trata a cópia como um programa novo: ela extrai a pasta dela e apaga
ao acabar (o lançador limpa a variável, então ela não passa adiante sozinha: cada abertura pede de novo)."""

import contextlib
import os
import sys

KEY = "PYINSTALLER_RESET_ENVIRONMENT"
ARG = "--eco-copia"                     # a cópia de teste: escreve a pasta de onde roda e sai (autoteste do pacote)


def frozen():
    return bool(getattr(sys, "frozen", False))


def env():
    """O ambiente para a cópia nascer independente (no código-fonte, o de sempre)."""
    e = dict(os.environ)
    if frozen():
        e[KEY] = "1"
    return e


@contextlib.contextmanager
def inherited():
    """Para quem não passa ambiente (ShellExecute "runas", o pedido de administrador): a variável fica no ambiente
    deste processo só durante a chamada."""
    if not frozen():
        yield
        return
    old = os.environ.get(KEY)
    os.environ[KEY] = "1"
    try:
        yield
    finally:
        if old is None:
            os.environ.pop(KEY, None)
        else:
            os.environ[KEY] = old


def home():
    """A pasta de onde este processo roda (a temporária do pacote; no código-fonte, a do programa)."""
    return os.path.normcase(os.path.abspath(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))))


def child(argv):
    """`--eco-copia ARQUIVO`: escreve a pasta de onde esta cópia roda e acaba."""
    i = argv.index(ARG)
    try:
        with open(argv[i + 1], "w", encoding="utf-8") as f:
            f.write(home())
    except (OSError, IndexError):
        return 1
    return 0


def check(path, timeout=90):
    """O autoteste do pacote: abre uma cópia como o programa abre as dele e diz se ela roda de uma pasta própria.
    Devolve (ok, texto)."""
    import subprocess
    if not frozen():
        return True, "código-fonte (sem pasta temporária)"
    try:
        os.remove(path)
    except OSError:
        pass
    try:
        code = subprocess.call([sys.executable, ARG, path], env=env(), close_fds=True, timeout=timeout,
                               creationflags=0x08000000, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
        with open(path, encoding="utf-8") as f:
            theirs = f.read().strip()
    except (OSError, subprocess.SubprocessError) as e:
        return False, "não abriu (%s)" % type(e).__name__
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    if code != 0 or not theirs:
        return False, "saiu com código %s" % code
    if theirs == home():
        return False, "usa a pasta temporária deste processo"
    return True, "pasta própria"
