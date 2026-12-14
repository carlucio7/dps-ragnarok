# -*- coding: utf-8 -*-
"""Captura de rede (teste): o processo que fica lendo a rede enquanto a pessoa joga, e o que o widget usa para
ligá-lo, desligá-lo e saber como ele está.

  ReplayMaster.exe --rede PASTA_DA_CONFIG [--fonte auto|arquivo:CAPTURA] [--pai PID]

Roda sem janela, à parte do widget, por dois motivos: só ele precisa de administrador (e só quando o Npcap foi
instalado com "só administradores"), e um erro na captura não derruba o widget. Ele escreve:

  PASTA_DA_CONFIG\\rede\\Rede_<data>_<hora>_<personagem>.rrf   a sessão, crescendo (o widget segue como um replay)
  ...\\Rede_....rede.jsonl                                    o diário da sessão (o que o jogo enviou, avisos)
  PASTA_DA_CONFIG\\rede_estado.json                           o estado, uma vez por segundo
  PASTA_DA_CONFIG\\rede_pacotes.json                          tamanhos de pacote que aprendeu sozinho
  PASTA_DA_CONFIG\\rede_personagens.json                      nome, classe e nível dos personagens já vistos

Para quando o arquivo PASTA_DA_CONFIG\\rede_parar aparece, quando o widget que o abriu fecha, ou com Ctrl+C.

Também converte capturas do Wireshark: `convert(arquivo.pcapng, pasta)` (o mesmo caminho da captura ao vivo).
"""

import json
import os
import queue
import sys
import threading
import time

import netcap
import netclean
import netsession
import nettest
import selfrun

ARG = "--rede"
OUT = "rede"                          # subpasta da configuração com as sessões
STATUS = "rede_estado.json"
STOP = "rede_parar"
LEARNED = "rede_pacotes.json"
CHARS = "rede_personagens.json"
LOG = "rede.log"
ALIVE_S = 5.0                         # estado mexido há menos que isso: o processo está rodando
READ_TRIES, READ_RETRY_S = 3, 0.02    # o estado é regravado a cada segundo: a leitura que cai bem na troca falha (o
                                      # Windows nega o acesso por um instante), então tenta de novo
STATUS_ROWS = 12                      # sessões encerradas que seguem no estado (as abertas vão todas)
SOURCES_S = 5.0                       # de quanto em quanto tempo confere as placas (VPN ligada ou desligada)
RECENT_DAYS = 45
TEST_MIN_PACKETS = 200                # sessão menor que isto não vale um relatório de teste
TEST_STUCK_S = 900.0                  # o processo do relatório que passa disto é dado por travado
CLEAN_FIRST_S, CLEAN_EVERY_S = 90.0, 3600.0     # a limpeza das sessões antigas: logo depois de ligar e de hora em hora
RESUME_S = 12 * 3600.0                # a lembrança de quem é cada conexão do jogo vale por isto
MAP_KEEP_S = 300.0                    # ...e o mapa dela só se faz pouco tempo (parado, o personagem pode ter mudado)


def out_dir(cfg_dir):
    return os.path.join(cfg_dir, OUT)


def _write(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def _read_status(path, max_age=None, now=None):
    """O arquivo de estado (um dict), ou None: não existe, não deu para ler, ou (com `max_age`) está parado há mais
    que isso. Uma leitura que falha é tentada de novo (READ_TRIES): o processo de captura regrava o arquivo a cada
    segundo, e quem lê bem na hora da troca recebe "acesso negado"."""
    for k in range(READ_TRIES):
        try:
            if max_age is not None and (now or time.time()) - os.path.getmtime(path) > max_age:
                return None
            with open(path, encoding="utf-8") as f:
                st = json.load(f)
            return st if isinstance(st, dict) else None
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            if k + 1 < READ_TRIES:
                time.sleep(READ_RETRY_S)
    return None


def status(cfg_dir, now=None):
    """O estado que o processo de captura escreveu, ou None se não há um rodando."""
    st = _read_status(os.path.join(cfg_dir, STATUS), ALIVE_S, now)
    return st if st is not None and not st.get("stopped") else None


def last_status(cfg_dir):
    """O último estado escrito, mesmo de um processo que já parou (para dizer por que parou)."""
    return _read_status(os.path.join(cfg_dir, STATUS))


def status_sessions(sessions, keep=STATUS_ROWS):
    """As sessões que vão no estado, na ordem em que começaram: as `keep` mais novas e, das mais antigas, todas as
    que seguem abertas. O widget dá por acabada a sessão que não está no estado: com um jogo aberto há horas e os
    outros trocando de personagem, a mais antiga saía da lista ainda aberta."""
    return [s for s in sessions[:-keep] if s.ended is None] + list(sessions[-keep:])


def stopping(cfg_dir):
    """Já foi pedido para o processo de captura parar (e ele ainda não limpou o pedido)?"""
    return os.path.exists(os.path.join(cfg_dir, STOP))


def load_resume(cfg_dir, now=None):
    """As conexões do jogo que a captura anterior seguia quando parou (ou quando foi vista pela última vez):
    {(ip do jogo, porta, ip do servidor, porta): dict(pid, aid, gid, name, job..., at)}. Quem religa a captura com
    o jogo aberto não espera cada personagem ser descoberto de novo: a conexão é a mesma, então o personagem é o
    mesmo."""
    st = last_status(cfg_dir) or {}
    now = time.time() if now is None else now
    out = {}
    for row in st.get("resume") or ():
        try:
            c = row["conn"]
            key = (str(c[0]), int(c[1]), str(c[2]), int(c[3]))
            at = float(row.get("at") or st.get("now") or 0)
            if row.get("aid") and row.get("pid") and 0 <= now - at <= RESUME_S:
                out[key] = dict(row, at=at)
        except (KeyError, IndexError, TypeError, ValueError):
            continue
    return out


def needs_admin(backend="auto"):
    """A captura precisa ser aberta como administrador? Só quando o Npcap foi instalado com "só administradores"
    (sem o Npcap não há captura nenhuma: pedir administrador não adiantaria)."""
    if backend.startswith("arquivo:"):
        return False
    if netcap.npcap(fresh=True) is None or not netcap.npcap_admin_only():
        return False
    return not netcap.is_admin()


def start(cfg_dir, backend="auto", elevate=None):
    """Abre o processo de captura (sem janela). Com `elevate` (ou quando a fonte precisa), pede administrador ao
    Windows: aparece a pergunta de sempre (UAC). True se o pedido foi feito."""
    if getattr(sys, "frozen", False):
        exe, args = sys.executable, []
    else:
        exe = sys.executable
        if os.path.basename(exe).lower() == "python.exe":
            alt = os.path.join(os.path.dirname(exe), "pythonw.exe")
            exe = alt if os.path.exists(alt) else exe
        args = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "dpsmeter.py")]
    args += [ARG, cfg_dir, "--fonte", backend, "--pai", str(os.getpid())]
    try:
        os.remove(os.path.join(cfg_dir, STOP))
    except OSError:
        pass
    if elevate is None:
        elevate = needs_admin(backend)
    if elevate and os.name == "nt":
        import ctypes
        import subprocess
        with selfrun.inherited():
            rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, subprocess.list2cmdline(args), None, 0)
        return rc > 32
    import subprocess
    flags = 0x08000000 if os.name == "nt" else 0          # CREATE_NO_WINDOW
    try:
        subprocess.Popen([exe] + args, close_fds=True, creationflags=flags, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=selfrun.env())
    except OSError:
        return False
    return True


def stop(cfg_dir):
    """Pede para o processo de captura parar (ele fecha as sessões e sai)."""
    try:
        with open(os.path.join(cfg_dir, STOP), "w") as f:
            f.write("1")
    except OSError:
        pass


_ONE = []                             # o identificador do "um por vez" (fica aberto até o processo acabar)


def only_one(cfg_dir, wait_s=10.0):
    """Só um processo de captura por vez para esta pasta de configuração (dois escreveriam as mesmas sessões em
    dobro). Espera o anterior acabar de fechar (parar e ligar em seguida) por até `wait_s`. True = este pode rodar;
    False = há outro rodando; None = não deu para saber (vale a conferência pelo arquivo de estado)."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        import hashlib
        where = os.path.normcase(os.path.abspath(cfg_dir)).encode("utf-8", "replace")
        k = ctypes.windll.kernel32
        k.CreateMutexW.restype = ctypes.c_void_p
        h = k.CreateMutexW(None, False, "Local\\ReplayMasterRede_" + hashlib.md5(where).hexdigest()[:16])
        if not h:
            return None
        got = k.WaitForSingleObject(ctypes.c_void_p(h), int(wait_s * 1000))
        if got in (0, 0x80):                              # livre, ou largado por um processo que caiu
            _ONE.append(h)
            return True
        k.CloseHandle(ctypes.c_void_p(h))
        return False
    except Exception:  # noqa: BLE001
        return None


def _pid_alive(pid):
    if not pid or os.name != "nt":
        return True
    try:
        import ctypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.restype = ctypes.c_void_p
        h = k.OpenProcess(0x1000, False, int(pid))        # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ctypes.get_last_error() == 5           # acesso negado: existe (roda como administrador)
        code = ctypes.c_ulong(0)
        ok = k.GetExitCodeProcess(ctypes.c_void_p(h), ctypes.byref(code))
        k.CloseHandle(ctypes.c_void_p(h))
        return bool(ok) and code.value == 259             # STILL_ACTIVE
    except Exception:  # noqa: BLE001
        return True


def pid_alive(pid):
    """O processo `pid` segue rodando? (o widget pergunta pelo processo de captura que escreveu o estado.) Sem dar
    para saber, True."""
    return _pid_alive(pid)


class KnownChars:
    """Nome, classe e nível dos personagens já vistos: os das gravações do jogo (o cabeçalho de cada .rrf traz conta,
    personagem, nome, classe e nível) e os que a própria captura viu. Serve para dar nome a uma sessão que começa no
    meio do jogo, quando o servidor ainda não disse quem é o personagem.

    Por conta só dá para adivinhar quando ela teve um personagem só nas gravações recentes; com dois, fica sem nome
    até o jogo dizer (lista do grupo, o que o personagem fala, ou a tela de personagens na próxima entrada)."""

    def __init__(self, cfg_dir, folders=()):
        self.path = os.path.join(cfg_dir, CHARS)
        self.by_gid = {}              # gid -> dict(aid, gid, name, job, sex, base_level, when)
        self.lock = threading.Lock()
        self.dirty = False
        try:
            with open(self.path, encoding="utf-8") as f:
                for row in json.load(f).get("chars", []):
                    if row.get("gid") and row.get("name"):
                        self.by_gid[int(row["gid"])] = row
        except (OSError, ValueError, AttributeError):
            pass
        if folders:
            threading.Thread(target=self._scan, args=(list(folders),), daemon=True).start()

    def _scan(self, folders):
        import rrf
        for folder in folders:
            try:
                names = [n for n in os.listdir(folder) if n.lower().endswith(".rrf")]
            except OSError:
                continue
            for name in names:
                path = os.path.join(folder, name)
                try:
                    when = os.path.getmtime(path)
                    s = rrf.read_session(path)
                except Exception:  # noqa: BLE001 - arquivo cortado ou de outra coisa
                    continue
                if s.aid and s.gid and s.player:
                    self.note(s.aid, s.gid, s.player, s.job, s.look.get("sex"), s.base_level, when, save=False)
                time.sleep(0.002)

    def note(self, aid, gid, name, job=None, sex=None, level=None, when=None, save=True):
        if not gid or not name:
            return
        when = when or time.time()
        with self.lock:
            old = self.by_gid.get(gid)
            if old and old.get("when", 0) > when:
                return
            row = dict(aid=aid, gid=gid, name=name, job=job or (old or {}).get("job"),
                       sex=sex if sex is not None else (old or {}).get("sex"),
                       base_level=level or (old or {}).get("base_level"), when=when)
            if old != row:
                self.by_gid[gid] = row
                self.dirty = self.dirty or save

    def find(self, aid, gid=0):
        with self.lock:
            if gid and gid in self.by_gid:
                return dict(self.by_gid[gid])
            floor = time.time() - RECENT_DAYS * 86400
            mine = [r for r in self.by_gid.values() if r.get("aid") == aid and r.get("when", 0) >= floor]
            if len(mine) == 1:
                return dict(mine[0])
        return None

    def save(self):
        with self.lock:
            if not self.dirty:
                return
            rows = sorted(self.by_gid.values(), key=lambda r: -r.get("when", 0))[:400]
            self.dirty = False
        try:
            _write(self.path, dict(chars=rows))
        except OSError:
            pass


class Runner:
    """A captura ao vivo: fontes -> netcap.Capture -> netsession.Sessions -> arquivos."""

    def __init__(self, cfg_dir, backend="auto", parent=0, replay_dirs=(), log=None):
        self.cfg_dir = cfg_dir
        self.want = backend
        self.parent = parent
        self.log = log or (lambda text: None)
        self.started = time.time()
        self.queue = queue.Queue()
        self.table = netcap.PacketTable(learned_path=os.path.join(cfg_dir, LEARNED))
        self.ports = netcap.GamePorts()
        self.known = KnownChars(cfg_dir, replay_dirs)
        self.backend = ""
        self.sources = []
        self.errors = []
        self._resume = load_resume(cfg_dir)       # quem era cada conexão na captura anterior
        self.sessions = netsession.Sessions(out_dir(cfg_dir), self.table, backend, known=self.known.find,
                                            on_event=self._event, restore=self.restore)
        # "arquivo:CAMINHO[:velocidade]": uma captura do Wireshark tocada como se fosse ao vivo (testes); sem a
        # lista de conexões do Windows, as do jogo se reconhecem pelo conteúdo
        self.replay = backend.split(":", 1)[1] if backend.startswith("arquivo:") else None
        self.capture = netcap.Capture(self.table, self.sessions, owner=None if self.replay else self.ports.judge)
        self.stopping = False
        self.servers = {}             # IP de servidor do jogo -> quando foi visto pela última vez
        self._allow = None
        self._next_sources = 0.0
        self._next_status = 0.0
        self._next_save = 0.0
        self._rates = {}
        # os relatórios de teste (nettest): um processo por vez; a fila tem (sessão, ainda aberta?)
        self.secret = nettest.secret_of(cfg_dir)
        self._tests = []
        self._test_proc = None
        self._test_at = 0.0
        self._snaps = {}              # sessão aberta -> quando sai o próximo relatório dela
        self._caught_up = False
        self._next_tests = 0.0
        self._next_clean = self.started + CLEAN_FIRST_S

    def _event(self, kind, s):
        if kind == "erro":
            self.log("ERRO " + str(s))
            self.errors.append(str(s).split("\n", 1)[0][:160])
            return
        if kind == "info":
            self.log(str(s))
            return
        st = s.state
        self.log("%s: %s (%d pacotes)" % (kind, os.path.basename(s.path or "?"), s.packets))
        if kind == "fim" and s.path and s.packets >= TEST_MIN_PACKETS:
            self._tests.append((s.path, False))   # a sessão acabou: o relatório de teste dela entra na fila
        if st.name and st.gid and st.name_from in ("personagens", "grupo", "chat"):
            self.known.note(st.aid, st.gid, st.name, st.job, st.sex, st.base_level)

    def restore(self, flow):
        """Para o netsession: esta conexão, que já estava aberta quando a captura ligou, é uma das que a captura
        anterior seguia? Só vale com o mesmo processo do jogo, os mesmos endereços e as mesmas portas."""
        if not self._resume or not flow.pid:
            return None
        key = (netcap.ip_text(flow.client), flow.cport, netcap.ip_text(flow.server), flow.sport)
        row = self._resume.pop(key, None)
        if row is None or row.get("pid") != flow.pid:
            return None
        if time.time() - row["at"] > MAP_KEEP_S:
            row = dict(row, map="")
        self.log("conexão reconhecida da captura anterior: %s" % flow.name())
        return row

    def resume_rows(self, now):
        """O que a captura seguinte precisa para reconhecer as conexões de agora: as das sessões abertas e as que
        vieram da captura anterior e ainda não mandaram nada (o jogo segue com elas abertas)."""
        out = []
        for s in self.sessions.sessions:
            f, st = s.flow, s.state
            if s.ended is None and f is not None and getattr(f, "pid", 0) and st.aid:
                out.append(dict(conn=[netcap.ip_text(f.client), f.cport, netcap.ip_text(f.server), f.sport],
                                pid=f.pid, aid=st.aid, gid=st.gid, name=st.name, name_from=st.name_from, job=st.job,
                                sex=st.sex, base_level=st.base_level, job_level=st.job_level, map=st.map, at=now))
        if self._resume and not self.replay:
            import socket
            for key, row in list(self._resume.items()):
                try:
                    conn = (socket.inet_aton(key[0]), key[1], socket.inet_aton(key[2]), key[3])
                except OSError:
                    conn = None
                if conn is None or now - row["at"] > RESUME_S:
                    del self._resume[key]
                elif self.ports.conns and self.ports.conns.get(conn) != row.get("pid"):
                    del self._resume[key]         # a conexão fechou (ou é de outro processo): a lembrança acabou
                else:
                    out.append(row)               # (lista de conexões vazia = a leitura falhou: não apaga nada)
        return out

    def check_sources(self, now):
        """Abre as placas que faltam (a VPN ligou, o cabo voltou) e solta as que morreram."""
        self._next_sources = now + SOURCES_S
        if self.replay:
            if not self.sources and not self.backend:
                path, _sep, speed = self.replay.rpartition("*")
                src = netcap.PcapReplay(self.queue, path or speed, float(speed) if path else 1.0)
                src.start()
                self.sources.append(src)
                self.backend = self.sessions.backend = "arquivo"
                self.log("tocando %s" % src.label)
            return
        alive = []
        for s in self.sources:
            if s.is_alive():
                alive.append(s)
            elif s.error:
                self.errors.append("%s: %s" % (s.label, s.error))
        self.sources = alive
        ips = netcap.local_ipv4()
        self.capture.local = set(ips)
        have = {s.label for s in self.sources}
        opened, used, errors = netcap.open_sources(self.queue, self.want, None, have)
        for s in opened:
            s.allow = self._allow
            s.start()
            self.sources.append(s)
            self.log("fonte aberta: %s (%s)" % (s.label, s.kind))
        if used:
            self.backend = used
            self.sessions.backend = used
        for e in errors:
            if e not in self.errors:
                self.errors.append(e)
                self.log("erro de fonte: %s" % e)
        del self.errors[:-8]

    def write_status(self, now, stopped=False, resume=None):
        self._next_status = now + 1.0
        rows = []
        for s in status_sessions(self.sessions.sessions):
            st = s.state
            prev = self._rates.get(id(s), (now, s.packets))
            rate = (s.packets - prev[1]) / max(0.5, now - prev[0]) if now > prev[0] else 0.0
            if now - prev[0] >= 5.0:
                self._rates[id(s)] = (now, s.packets)
            elif id(s) not in self._rates:
                self._rates[id(s)] = prev
            rows.append(dict(path=s.path, name=st.name, name_from=st.name_from, job=st.job, level=st.base_level,
                             map=st.map, packets=s.packets, sent=s.sent, started=s.t0, last=s.last,
                             ended=s.ended, fresh=s.owner_fresh, rate=round(rate, 1),
                             moving=s.waiting_move is not None, client=s.client, why=s.why))
        waiting = sum(1 for fu in self.sessions.users if fu.kind == "map" and fu.session is None)
        recv = drop = 0
        for s in self.sources:
            r, d = s.stats()
            recv += r
            drop += d
        st = dict(v=netsession.VERSION, pid=os.getpid(), started=self.started, now=now, backend=self.backend,
                  admin=netcap.is_admin(), sources=[s.label for s in self.sources], errors=list(self.errors),
                  game=len(self.ports.pids) if not self.replay else 1,
                  followed=len([f for f in self.capture.flows.values() if f.state]),
                  waiting=waiting, frames=self.capture.frames, received=recv, dropped=drop, sessions=rows,
                  servers=len(self._allow or ()),
                  clients=None if self.replay else sorted(self.ports.pids), parent=self.parent,
                  resume=self.resume_rows(now) if resume is None else resume,
                  out=out_dir(self.cfg_dir), stopped=stopped,
                  learned=sum(len(x) for x in self.table.learned))
        try:
            _write(os.path.join(self.cfg_dir, STATUS), st)
        except OSError:
            pass

    def tests_step(self, now):
        """Os relatórios de teste: as sessões que acabaram, as que ficaram sem relatório de outras vezes e, a cada
        meia hora, as que seguem abertas. Um processo de cada vez, à parte e em baixa prioridade."""
        self._next_tests = now + 2.0
        p = self._test_proc
        if p is not None:
            if p.poll() is None:
                if now - self._test_at < TEST_STUCK_S:
                    return
                try:
                    p.kill()
                except OSError:
                    pass
            self._test_proc = None
        live = [s for s in self.sessions.sessions if s.ended is None and s.path]
        if not self._caught_up and now - self.started > 30.0 and not self.replay:
            self._caught_up = True
            queued = {p for p, _l in self._tests}
            self._tests += [(p, False) for p in nettest.pending(out_dir(self.cfg_dir), self.secret,
                                                                [s.path for s in live]) if p not in queued]
        for s in live:
            due = self._snaps.get(s.path)
            if due is None:
                self._snaps[s.path] = now + nettest.SNAP_S
            elif now >= due and s.packets >= TEST_MIN_PACKETS:
                self._snaps[s.path] = now + nettest.SNAP_S
                self._tests.append((s.path, True))
        while self._tests:
            path, alive = self._tests.pop(0)
            if not os.path.exists(path):
                continue
            self._test_proc = nettest.spawn(path, alive)
            self._test_at = now
            if self._test_proc is None:
                self.log("relatório de teste: não consegui abrir o processo")
            return

    def clean_step(self, now):
        """A limpeza das sessões antigas (netclean), pela regra que está na configuração."""
        self._next_clean = now + CLEAN_EVERY_S
        policy = "padrao"
        try:
            with open(os.path.join(self.cfg_dir, "config.json"), encoding="utf-8") as f:
                policy = json.load(f).get("net_clean") or "padrao"
        except (OSError, ValueError, AttributeError):
            pass
        busy = [s.path for s in self.sessions.sessions if s.ended is None and s.path] + [p for p, _l in self._tests]
        try:
            # (o estado segue sendo escrito entre uma sessão compactada e outra: com muitas para compactar, o
            # widget via o estado parado e dava a captura por parada)
            netclean.sweep(out_dir(self.cfg_dir), policy, busy, now,
                           lambda p: os.path.exists(nettest.report_path(p, self.secret)), self.log,
                           tick=lambda: self.write_status(time.time()))
        except Exception as exc:  # noqa: BLE001 - a limpeza nunca derruba a captura
            self.log("limpeza: %s" % exc)

    def step(self, timeout=0.1):
        """Um passo do laço: processa o que chegou (ou espera até `timeout`) e faz a manutenção."""
        frame = self.capture.frame
        try:
            item = self.queue.get(timeout=timeout)
            frame(*item)
            for _k in range(2000):                        # o que mais já estiver na fila
                frame(*self.queue.get_nowait())
        except queue.Empty:
            pass
        now = time.time()
        if not self.replay:
            self.ports.refresh(now)
            # as fontes só deixam passar o que vai ou vem dos servidores do jogo; os já vistos seguem valendo por um
            # tempo (o jogo fecha uma conexão e abre outra ao trocar de servidor)
            for ip in self.ports.servers():
                self.servers[ip] = now
            allow = frozenset(ip for ip, seen in self.servers.items() if now - seen < 600.0)
            if allow != self._allow:
                self._allow = allow
                for s in self.sources:
                    s.allow = allow
        self.capture.tick(now)
        self.sessions.tick(now)
        if now >= self._next_sources:
            self.check_sources(now)
        if now >= self._next_status:
            self.write_status(now)
            while self.capture.refused:           # conexões do jogo que não eram do protocolo dele (para o registro)
                port, size, sizes, head = self.capture.refused.pop(0)
                self.log("conexão do jogo fora do protocolo: porta %d, %d bytes do servidor, segmentos %s, começo %s"
                         % (port, size, sizes, head))
        if now >= self._next_tests:
            self.tests_step(now)
        if now >= self._next_clean and not self.replay:
            self.clean_step(now)
        if now >= self._next_save:
            self._next_save = now + 20.0
            self.table.save_learned()
            self.known.save()
            if os.path.exists(os.path.join(self.cfg_dir, STOP)) or not _pid_alive(self.parent):
                self.stopping = True

    def run(self):
        self.check_sources(time.time())
        try:
            while not self.stopping:
                self.step()
                if os.path.exists(os.path.join(self.cfg_dir, STOP)):
                    self.stopping = True
        finally:
            self.close()

    def close(self):
        for s in self.sources:
            s.stop()
        now = time.time()
        try:
            resume = self.resume_rows(now)        # antes de fechar: quem é cada conexão, para a captura seguinte
        except Exception:  # noqa: BLE001
            resume = []
        try:
            self.sessions.close(now)              # antes das conexões: o motivo no diário é "a captura parou"
            self.capture.close_all()
        finally:
            self.table.save_learned()
            self.known.save()
            try:
                # antes de dizer que parou: o widget liga a captura seguinte assim que lê isso, e um pedido de parar
                # feito depois é para ela (apagado aqui no fim, ela nunca o veria)
                os.remove(os.path.join(self.cfg_dir, STOP))
            except OSError:
                pass
            self.write_status(now, stopped=True, resume=resume)
            # as sessões que acabaram de fechar: até dois relatórios saem já (cada um é um processo à parte, que
            # segue depois que este acaba); o resto fica para a próxima vez que a captura ligar
            for path, _alive in self._tests[:2]:
                if os.path.exists(path):
                    nettest.spawn(path, False)


def child(argv):
    """`--rede PASTA_DA_CONFIG [--fonte X] [--pai PID]`: o processo de captura."""
    i = argv.index(ARG)
    cfg_dir = argv[i + 1] if i + 1 < len(argv) else ""
    if not cfg_dir:
        return 2
    backend = argv[argv.index("--fonte") + 1] if "--fonte" in argv else "auto"
    parent = int(argv[argv.index("--pai") + 1]) if "--pai" in argv else 0
    os.makedirs(cfg_dir, exist_ok=True)
    one = only_one(cfg_dir)
    if one is False or (one is None and status(cfg_dir) is not None):
        return 0                                          # já há um rodando
    log_path = os.path.join(cfg_dir, LOG)
    try:
        if os.path.getsize(log_path) > 512 << 10:
            os.replace(log_path, log_path + ".1")
    except OSError:
        pass

    def log(text):
        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), text))
        except OSError:
            pass
    folders = []
    try:
        import meter
        folders = meter.find_replay_dirs()
    except Exception:  # noqa: BLE001 - sem as gravações, só não adivinha nomes
        pass
    log("começou (fonte pedida: %s, administrador: %s, npcap: %s)" % (backend, netcap.is_admin(),
                                                                    netcap.npcap() is not None))
    runner = Runner(cfg_dir, backend, parent, folders, log)
    try:
        runner.run()
    except KeyboardInterrupt:
        pass
    except Exception as exc:  # noqa: BLE001
        import traceback
        log("ERRO: %s\n%s" % (exc, traceback.format_exc()))
        return 1
    log("parou")
    return 0


def convert(path, out, known=None, on_event=None):
    """Uma captura do Wireshark (.pcap/.pcapng) pelas mesmas etapas da captura ao vivo. Devolve as sessões
    (netsession.Session) criadas em `out`."""
    table = netcap.PacketTable()
    sess = netsession.Sessions(out, table, backend="arquivo", known=known, on_event=on_event)
    cap = netcap.Capture(table, sess)
    last = 0.0
    for t, link, frame in netcap.PcapFile(path):
        cap.frame(t, link, frame)
        if t - last > 0.25:
            last = t
            sess.tick(t)
            cap.tick(t)
    cap.close_all()
    sess.close()
    return sess.sessions


if __name__ == "__main__":
    if ARG in sys.argv:
        sys.exit(child(sys.argv))
    if len(sys.argv) >= 3:
        for s in convert(sys.argv[1], sys.argv[2]):
            print(s.path, s.packets, "pacotes")
