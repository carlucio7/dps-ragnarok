"""Gera data/mob_race.json (id do monstro -> raça, a chave em inglês do rAthena) para todos os monstros e
data/mob_latam.json (os monstros da LATAM que o rAthena não tem: [propriedade, nível da propriedade ou 0, tamanho]),
para a faixa aberta da aba Alvos do widget (o usuário, teste71: "raça, tamanho, propriedade, xp base(sem
multiplicadores) e nível do monstro") e o cabeçalho da caça de MVPs.

Fontes:
- o db/re/mob_db.yml do rAthena (https://github.com/rathena/rathena), baixado em 2026-11-29 com o OK do usuário: a
  raça dos 2.675 monstros dele (a propriedade e o tamanho já vinham dele: data/rathena.json e data/mob_size.json);
- o calculador da LATAM (latam-tools), busca de monstros por raça, em 2026-11-29: os monstros novos da LATAM (o
  conteúdo de nível 200 em diante, o clock_01, o jor_ab02...), que o rAthena não tem. A busca não traz o nível da
  propriedade; os do clock_01 e o Rgan Intermediário Descartado vieram da ficha de cada um (LATAM_LEVELS).
- os chefes de build_mob_race.py (RACES), conferidos no mesmo calculador.

uso: python tools/build_mob_info.py CAMINHO/mob_db.yml
"""

import json
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_mob_race import RACES  # noqa: E402

ELEMENTS = {"N": "Neutral", "W": "Water", "E": "Earth", "F": "Fire", "A": "Wind", "P": "Poison", "H": "Holy",
            "D": "Dark", "G": "Ghost", "U": "Undead"}
# os monstros novos da LATAM no calculador: "id:propriedade:tamanho" por raça (só os de id 20000 em diante)
LATAM = {
    "Formless": """21078:W:M 21067:N:M 21085:G:M 21080:F:M 21066:N:L 21086:U:M 21065:N:M 21077:N:M 21064:N:S 21083:H:M
        21084:D:M 21079:E:M 21082:P:M 21081:A:M 20340:N:L 20620:F:M 20259:W:S 20262:N:S 20256:A:S 20258:N:S 20260:H:L
        20255:F:S 20263:E:S 20257:P:S 21391:N:S 20272:N:L 20271:N:L 20377:D:M 20527:A:S 20525:D:S 20378:N:L 20370:E:M
        21297:F:S 20621:D:M 21299:F:S 20592:G:M 20593:P:M 20594:N:L 20595:N:L 20596:N:L 20597:N:L 20694:G:M 20693:G:M
        20609:G:S 20608:H:S 20779:N:M 20780:U:S 20613:N:L 21531:N:L 21526:P:M 21527:E:M 20929:N:L 21528:N:M 20935:N:M
        21529:W:M 21533:P:L 20891:N:L 20927:W:S 21538:P:M 21600:E:M 20920:F:S 20928:N:L 21356:F:L 21601:P:M 21564:W:L
        21558:F:M 21565:W:S 21568:W:L 21539:A:M 21559:F:L 21566:W:L 21941:F:S 21939:G:M 21940:N:M 21923:D:S 21570:W:M
        21943:G:L 22145:E:M""",
    "Undead": """21076:N:M 20576:D:M 20574:D:L 20422:U:L 20777:G:M 20616:U:L 20617:U:L 20618:U:L 20939:U:S 20938:U:S
        21981:P:L 20893:U:M 21332:U:M 21573:U:S 21574:U:M 21572:U:M 21575:U:L 21942:G:L 22141:U:M 22151:U:M""",
    "Brute": """21069:N:M 21393:D:S 20376:N:S 20362:P:M 20381:N:L 20526:P:M 21295:F:M 20603:N:L 21300:F:M 21298:N:M
        21301:F:L 20933:P:M 20934:D:L 20924:E:M 20926:F:M 20921:W:M 21350:D:L 21331:N:L 21326:E:M 21343:G:L 21556:F:S
        21554:A:M 21552:E:L 21560:F:L 21936:G:L 21928:P:M 21929:P:M 21930:P:M 21548:H:M 21931:P:S 21926:A:L 21935:P:L
        21571:W:L 22143:F:M 22147:F:M""",
    "Insect": """21071:N:M 21388:E:S 20270:E:S 21386:E:S 21389:E:S 21390:E:S 21387:E:M 21394:P:S 20528:E:M 21395:N:L
        20530:E:M 20602:E:S 20598:N:M 20601:N:L 21525:W:S 20890:A:M 20889:D:M 20888:P:L 21543:W:S 21329:A:L 21328:F:L
        21330:E:L 21327:E:M 21567:P:M 21542:W:M 21551:E:M 20179:E:S 21925:A:S 21550:A:S 21934:E:M 21555:A:S 22142:A:M
        22153:P:M""",
    "Plant": """21074:N:M 20659:F:S 20667:D:L 20649:F:S 20650:A:S 20651:W:S 20652:P:S 20274:F:M 20653:E:S 20648:F:S
        20532:A:M 20531:P:M 21296:E:M 20668:D:L 21522:W:M 20887:P:M 21524:N:M 20886:D:L 21540:W:M 20922:A:M 21325:W:S
        21549:E:M 21553:E:L 21933:P:M 22152:P:M 22155:E:M""",
    "Fish": """20808:W:L 20811:W:L 20810:W:L 21523:W:S 21521:W:M 21520:W:L 21541:W:M 21537:W:L 21544:D:M 21545:E:M
        21932:W:S 20177:D:M 22140:W:M 22150:W:M""",
    "Demon": """20776:P:S 20778:G:L 20775:F:L 20783:N:M 20843:D:L 20782:A:M 20785:N:M 21360:G:M 21353:D:L 21359:G:L
        21355:D:M 21345:D:M 21349:D:M 21347:G:M 20996:G:L 21354:U:L 21576:G:S 20941:E:L 21938:G:S 21937:G:S 21577:D:M
        20936:U:M 20176:D:M 20175:A:L 20940:W:L 20942:D:M 21579:D:L""",
    "DemiHuman": """20781:D:M 20856:N:M 20859:N:M 20863:G:M 20869:G:M 20857:N:M 20870:G:M 20861:N:M 20872:G:M
        20858:N:M 21599:N:M 20865:N:M 20864:N:M 20866:N:M 20867:N:M 20862:N:M 20860:N:M 20937:N:L 20932:D:M 20930:P:M
        20925:A:M 20892:N:M 20923:E:M 21342:E:L 21348:F:M 21351:E:L 21352:E:L 20943:D:M 20178:D:L 21578:D:L 20118:A:M
        22144:A:S""",
    "Angel": """20773:G:M 20606:H:M 20845:H:M 20774:A:S 20607:H:M 20844:G:M 20611:W:M 20610:F:M 21361:H:M 21982:W:L
        21996:H:L 21346:H:M 21344:H:M 21357:H:L 21921:H:M 21922:H:S 21920:H:S 21569:H:S 21924:H:M 21927:H:L 22146:G:M
        22148:H:M 22154:G:M 22149:H:M""",
    "Dragon": """20612:P:L 20614:D:L 20615:G:L 20931:N:L 20994:N:L 21557:F:M 21562:D:L 21561:D:L 21563:D:L""",
}
# o nível da propriedade, da ficha de cada um no calculador (a busca não traz)
LATAM_LEVELS = {21539: 3, 20175: 4, 20176: 1, 20177: 1, 20178: 2, 20179: 2}


def parse(path):
    """{id: raça} do mob_db.yml do rAthena (sem a linha Race, o padrão dele: Formless)."""
    out, cur = {}, None
    for raw in open(path, encoding="utf-8", errors="replace"):
        line = raw.rstrip("\r\n")
        if line.lstrip().startswith("#"):
            continue
        m = re.match(r"^\s*- Id:\s*(\d+)", line)
        if m:
            cur = int(m.group(1))
            out[cur] = "Formless"
            continue
        m = re.match(r"^\s+Race:\s*(\w+)", line)
        if m and cur is not None:
            out[cur] = m.group(1)
    return out


def main():
    races = parse(sys.argv[1])
    known = set(races)
    latam = {}
    for race, text in LATAM.items():
        for part in text.split():
            mob, el, size = part.split(":")
            mob = int(mob)
            if mob not in known:
                races[mob] = race
                latam[mob] = [ELEMENTS[el], LATAM_LEVELS.get(mob, 0), size]
    for race, ids in RACES.items():          # os chefes conferidos no calculador
        for mob in ids:
            races[mob] = race
    with open(os.path.join(ROOT, "data", "mob_race.json"), "w", encoding="utf-8") as f:
        json.dump({str(k): v for k, v in sorted(races.items())}, f, separators=(",", ":"))
    with open(os.path.join(ROOT, "data", "mob_latam.json"), "w", encoding="utf-8") as f:
        json.dump({str(k): v for k, v in sorted(latam.items())}, f, separators=(",", ":"))
    print("raças: %d monstros (%d do rAthena) · da LATAM fora do rAthena: %d" % (len(races), len(known), len(latam)))


if __name__ == "__main__":
    main()
