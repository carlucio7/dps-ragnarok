# -*- coding: utf-8 -*-
"""A taxa de drop das sessões antigas (o usuário, 2026-12-07: "Faça essa mudança funcionar de forma retroativa ou vou
demorar muito pra conseguir testar"). As sessões de farm que já estavam no Histórico sem o resumo de drop (salvas
antes de a taxa de drop existir, ou com menos de mil abates no mapa, que não eram guardadas) ganham o delas, lido da
gravação que ainda estiver nas pastas.

Como a leitura da pasta (learnfolder): num processo à parte, sem janela e com prioridade mínima
(`ReplayMaster.exe --drops-antigos PASTA_DA_CONFIG`). O widget escreve a lista de trabalho (JOB: a chave de cada
sessão e o arquivo dela), o processo lê cada gravação, confere que é a mesma sessão e escreve os resumos (RESULT); o
widget junta ao histórico de drops e apaga. Uma gravação dentro de um .zip é lida de dentro dele."""
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import zipfile

import selfrun

ARG = "--drops-antigos"
JOB = "drops_antigos.todo.json"       # [{"key": chave da sessão de farm, "path": o .rrf ou o .zip}]
RESULT = "drops_antigos.json"         # {"records": [resumos de drop], "done": [chaves lidas]}
ALIVE_S = 180                         # a lista de trabalho mexida há menos que isso: o processo ainda está lendo
BATCH = 40                            # gravações por vez
KEEP_DONE = 800                       # chaves já lidas lembradas na configuração
DELAY_MS = int(os.environ.get("RODPS_DROPFILL_DELAY_MS") or 45000)   # depois de abrir, para não pesar na abertura
POLL_MS = 10000


def enabled():
    """Roda sozinho no programa empacotado; no código-fonte (testes, desenvolvimento) só com RODPS_DROP_FILL=1."""
    flag = os.environ.get("RODPS_DROP_FILL")
    if flag is not None:
        return flag == "1"
    return bool(getattr(sys, "frozen", False))


def _path(cfg_dir, name):
    return os.path.join(cfg_dir, name)


def _write(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def alive(cfg_dir, now=None):
    """Um processo de leitura está rodando (a lista de trabalho existe e foi mexida há pouco)?"""
    try:
        return (now or time.time()) - os.path.getmtime(_path(cfg_dir, JOB)) < ALIVE_S
    except OSError:
        return False


def pending(farm, drops, done, places, min_kills=None, limit=BATCH):
    """As sessões de farm sem resumo de drop cuja gravação ainda existe: [dict(key, path)], as mais novas primeiro.
    `farm` e `drops`: os resumos dos dois históricos; `done`: as chaves já lidas (não tenta de novo);
    `places(nome do arquivo)`: os caminhos onde a gravação pode estar."""
    import droprate
    floor = droprate.SAVE_MIN_KILLS if min_kills is None else min_kills
    have = {d.get("rec") for d in drops}
    skip = set(done or ())
    out = []
    for r in farm:
        key, name = r.get("key"), os.path.basename(str(r.get("file") or ""))
        if not key or not name or key in have or key in skip or (r.get("kills") or 0) < floor:
            continue
        path = next((p for p in places(name) if os.path.isfile(p)), None)
        if path is not None:
            out.append(dict(key=key, path=path))
            if len(out) >= limit:
                break
    return out


def start(cfg_dir, todo):
    """Escreve a lista de trabalho e abre o processo filho (sem janela, com prioridade mínima). True se abriu."""
    import subprocess
    try:
        _write(_path(cfg_dir, JOB), todo)
    except OSError:
        return False
    if getattr(sys, "frozen", False):
        args = [sys.executable]
    else:
        args = [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "dpsmeter.py")]
    args += [ARG, cfg_dir]
    flags = 0
    if os.name == "nt":
        flags = 0x00000040 | 0x08000000          # IDLE_PRIORITY_CLASS | CREATE_NO_WINDOW
    try:
        subprocess.Popen(args, close_fds=True, creationflags=flags, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=selfrun.env())
    except OSError:
        return False
    return True


def _unzip(path, dest):
    """O .rrf de dentro do .zip, extraído em `dest` (None se não há)."""
    with zipfile.ZipFile(path) as z:
        name = next((n for n in z.namelist() if os.path.basename(n) == n and n.lower().endswith(".rrf")), None)
        if name is None:
            return None
        z.extract(name, dest)
        return os.path.join(dest, name)


def read(key, path):
    """Os resumos de drop da gravação `path` (um por mapa), se ela for a sessão `key`; senão []."""
    import droprate
    import history
    import meter
    tmp = None
    try:
        if path.lower().endswith(".zip"):
            tmp = tempfile.mkdtemp(prefix="rm_drops_")
            path = _unzip(path, tmp)
            if path is None:
                return []
        rf = meter.ReplayFile(path)
        while rf.poll():
            pass
        c = rf.combat
        if c is None or history.farm_key(c) != key:
            return []                             # outra gravação com o mesmo nome
        return droprate.records(c, key)
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)


def run(cfg_dir):
    """Lê as gravações da lista de trabalho e grava o resultado. Devolve o resultado."""
    job, out = _path(cfg_dir, JOB), _path(cfg_dir, RESULT)
    try:
        with open(job, encoding="utf-8") as f:
            todo = json.load(f)
    except (OSError, ValueError):
        todo = []
    stop = threading.Event()

    def beat():                                   # gravação enorme demora: a lista segue "viva" (ALIVE_S)
        while not stop.wait(30.0):
            try:
                os.utime(job, None)
            except OSError:
                pass
    threading.Thread(target=beat, daemon=True).start()
    records, done, errors = [], [], []
    try:
        for e in todo if isinstance(todo, list) else []:
            if not isinstance(e, dict) or not e.get("key") or not e.get("path"):
                continue
            try:
                records += read(e["key"], e["path"])
            except Exception as exc:  # noqa: BLE001 - uma gravação estranha não para a leitura das outras
                errors.append("%s: %s" % (type(exc).__name__, exc))
            done.append(e["key"])
    finally:
        stop.set()
    result = dict(records=records, done=done)
    _write(out, result)
    try:
        os.remove(job)
    except OSError:
        pass
    if errors:
        try:
            with open(_path(cfg_dir, "erros.log"), "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + "drops das sessões antigas: %d gravações com erro, a "
                        "primeira: %s\n" % (len(errors), errors[0]))
        except OSError:
            pass
    return result


def child(argv):
    """Entrada do processo filho: `--drops-antigos PASTA_DA_CONFIG`."""
    i = argv.index(ARG)
    if i + 1 >= len(argv):
        return
    if os.name == "nt":
        try:
            import ctypes
            k = ctypes.windll.kernel32
            k.SetPriorityClass(k.GetCurrentProcess(), 0x00100000)     # PROCESS_MODE_BACKGROUND_BEGIN
        except (OSError, AttributeError):
            pass
    try:
        run(argv[i + 1])
    except Exception:  # noqa: BLE001 - sem resultado: o widget tenta de novo na próxima abertura
        import traceback
        try:
            os.remove(_path(argv[i + 1], JOB))
        except OSError:
            pass
        try:
            with open(_path(argv[i + 1], "erros.log"), "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + "drops das sessões antigas:\n"
                        + traceback.format_exc() + "\n")
        except OSError:
            pass


def take(cfg_dir):
    """O resultado de uma leitura que terminou (e apaga o arquivo): dict(records, done), ou None."""
    path = _path(cfg_dir, RESULT)
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            got = json.load(f)
    except (OSError, ValueError):
        got = None
    try:
        os.remove(path)
    except OSError:
        pass
    if not isinstance(got, dict):
        return None
    recs = [r for r in got.get("records") or [] if isinstance(r, dict) and r.get("key") and r.get("rec")]
    return dict(records=recs, done=[k for k in got.get("done") or [] if isinstance(k, str)])
