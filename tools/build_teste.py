# -*- coding: utf-8 -*-
"""Exe de TESTE (não é uma versão publicada): monta a partir de uma cópia do código, com o rótulo no Sobre. Mesmo
PyInstaller do pacote de verdade (.venv-build desta pasta; lançador sem a comctl32) e as mesmas opções de
tools/build_release.py. Se existir docs/LEIA-ME-teste.txt, vai junto.
uso: python tools\\build_teste.py RÓTULO      saída: release\\ReplayMaster-RÓTULO\\"""
import glob
import hashlib
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
LABEL = sys.argv[1] if len(sys.argv) > 1 else "2.2.0-teste0"
WORK = os.path.join(REPO, "build", "teste_" + LABEL.replace(".", "_"))
SRC = os.path.join(WORK, "src")
VENV_PY = next((p for p in (os.path.join(REPO, ".venv-build", "Scripts", "python.exe"),
                            os.path.join(os.path.dirname(REPO), "ro-dps-meter", ".venv-build", "Scripts", "python.exe"))
                if os.path.exists(p)), None)
if VENV_PY is None:
    sys.exit("não achei o .venv-build (nem aqui, nem na pasta da versão pública ao lado)")

if os.path.isdir(WORK):
    shutil.rmtree(WORK)
os.makedirs(SRC)
for path in glob.glob(os.path.join(REPO, "*.py")):
    shutil.copy2(path, SRC)
shutil.copy2(os.path.join(REPO, "dpsmeter.ico"), SRC)
shutil.copytree(os.path.join(REPO, "data"), os.path.join(SRC, "data"))
with open(os.path.join(SRC, "version.py"), "w", encoding="utf-8") as f:
    f.write('"""Versão do medidor (cópia de teste)."""\n\nVERSION = "%s"\n' % LABEL)
vfile = os.path.join(WORK, "version_info.txt")
a, b, c = LABEL.split("-")[0].split(".")
with open(vfile, "w", encoding="utf-8") as f:
    f.write("""VSVersionInfo(
  ffi=FixedFileInfo(filevers=(%(a)s, %(b)s, %(c)s, 0), prodvers=(%(a)s, %(b)s, %(c)s, 0), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1,
                    subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('FileDescription', 'Replay Master - DPS meter and replay analysis for Ragnarok Online (reads replay files)'),
      StringStruct('FileVersion', '%(v)s'),
      StringStruct('InternalName', 'ReplayMaster'),
      StringStruct('OriginalFilename', 'ReplayMaster.exe'),
      StringStruct('ProductName', 'Replay Master'),
      StringStruct('ProductVersion', '%(v)s')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
""" % dict(v=LABEL, a=a, b=b, c=c))
dist = os.path.join(WORK, "dist")
subprocess.check_call([VENV_PY, "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed", "--noupx",
                       "--name", "ReplayMaster", "--icon", "dpsmeter.ico", "--version-file", vfile,
                       "--add-data", "dpsmeter.ico;.", "--add-data", "data;data",
                       "--distpath", dist, "--workpath", os.path.join(WORK, "work"), "dpsmeter.py"], cwd=SRC)
exe = os.path.join(dist, "ReplayMaster.exe")
check = ("import sys; sys.path.insert(0, r'%s'); from build_bootloader import ordinal_imports; "
         "print(sorted(ordinal_imports(r'%s')))" % (os.path.join(REPO, "tools"), exe))
imports = subprocess.check_output([VENV_PY, "-c", check], text=True).strip()
print("importa por ordinal:", imports)
if "comctl32" in imports.lower():
    sys.exit("o exe importa a comctl32: lançador errado")
toc = open(glob.glob(os.path.join(WORK, "work", "ReplayMaster", "PYZ-00.toc"))[0], encoding="utf-8").read()
new = ["netcap", "netrun", "netsession", "rrfwrite", "netreport", "ui_net", "nettest", "netclean", "xp", "meter",
       "rrf", "analysis_ui", "ui_summary", "i18n"]
missing = [m for m in new if "'%s'" % m not in toc]
print("módulos no pacote:", "todos" if not missing else "FALTAM %s" % missing)
pkg = "".join(open(p, encoding="utf-8").read() for p in glob.glob(os.path.join(WORK, "work", "ReplayMaster", "*.toc")))
has_table = "packet_len.json" in pkg
print("data/packet_len.json no pacote:", "sim" if has_table else "NÃO")
if missing or not has_table:
    sys.exit(1)
out = os.path.join(REPO, "release", "ReplayMaster-%s" % LABEL)
if os.path.isdir(out):
    shutil.rmtree(out)
os.makedirs(out)
final = os.path.join(out, "ReplayMaster.exe")
shutil.copy2(exe, final)
readme = os.path.join(REPO, "docs", "LEIA-ME-teste.txt")
if os.path.exists(readme):
    with open(readme, encoding="utf-8") as f:
        text = f.read().replace("{VERSION}", LABEL)
    with open(os.path.join(out, "LEIA-ME - teste.txt"), "w", encoding="utf-8-sig", newline="\r\n") as f:
        f.write(text)
h = hashlib.sha256(open(final, "rb").read()).hexdigest().upper()
print("exe  %s  %s  (%.1f MB)" % (h, final, os.path.getsize(final) / 1e6))
