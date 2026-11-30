"""Gera data/mob_race.json (id do monstro -> raça, a chave em inglês do rAthena) para os chefes e MVPs: a raça que a
caça de MVPs mostra ao lado da propriedade e do tamanho (o usuário, teste63: "o nome do MVP ... Propriedade/tamanho/
raça. Ex Eddga     Fogo1/Grande/Bruto").

Fonte: o calculador da LATAM (latam-tools), busca de monstros chefes por raça, em 2026-11-29. Só os chefes: os
monstros comuns não aparecem na caça. Os nomes em português ficam em hunt.RACE_PT (o do jogo: o boneco de treino da
raça Undead se chama "Dummy - Morto-Vivo").

uso: python tools/build_mob_race.py
"""

import json
import os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")

RACES = {
    "Brute": [1115, 1159, 2068, 1885, 1252, 1779, 21069, 3426, 3428, 1418, 1312, 3633, 1785, 3621, 1685, 3796, 3804,
              20381, 21301, 20934, 21350, 21343, 21935, 21571, 22143, 22147],
    "Formless": [2408, 2413, 3810, 1251, 21078, 21067, 21085, 21080, 21066, 21086, 21065, 21077, 21064, 21083, 21084,
                 21079, 21082, 21081, 2410, 1623, 20340, 1734, 1681, 20620, 1768, 2255, 2251, 1832, 2411, 3741, 20260,
                 20621, 21531, 21533, 20891, 20928, 21356, 21943, 22145],
    "Undead": [1038, 1112, 21076, 3427, 3450, 1870, 2470, 2471, 2472, 2474, 2473, 2476, 3029, 2996, 3473, 3484, 3150,
               20422, 20618, 21981, 20893, 21332, 22141, 22151],
    "Plant": [3505, 1688, 21074, 20659, 20667, 20648, 20668, 22152, 22155],
    "Insect": [1147, 1086, 1059, 21071, 2165, 2087, 2529, 21395, 20601, 21329, 21330, 21555, 22142, 22153],
    "Fish": [2194, 2188, 2187, 21072, 2202, 2189, 2190, 20811, 21537, 22140, 22150],
    "Demon": [1389, 1046, 1150, 1039, 1957, 2156, 1373, 1272, 1929, 1708, 1956, 21073, 3658, 3430, 1583, 2317, 3758,
              1871, 3757, 3073, 3124, 1874, 2475, 2942, 1917, 2483, 1647, 2232, 2239, 1646, 2238, 3659, 3254, 20273,
              3074, 3097, 20520, 3229, 3230, 3208, 3213, 3151, 20419, 20573, 20421, 20843, 20785, 21360, 21353, 21349,
              20996, 21354, 21579],
    "DemiHuman": [1087, 1190, 1511, 1157, 1980, 1630, 2441, 2442, 21070, 1492, 3000, 3429, 3628, 20346, 20642, 1658,
                  2249, 2253, 2362, 1651, 1650, 2234, 2241, 2229, 2236, 2564, 2240, 2233, 2231, 1648, 2228, 2235, 2230,
                  2237, 3190, 1649, 20277, 20387, 3231, 3227, 3232, 3212, 3210, 3209, 3228, 3226, 3211, 20536, 3241,
                  3246, 3245, 3224, 3221, 3223, 3242, 3240, 3244, 3243, 3225, 3222, 3220, 20892, 21342, 21348, 21351,
                  21352, 20943, 20118, 22144],
    "Angel": [21075, 1751, 20572, 20611, 20610, 21361, 21982, 21996, 21357, 21927, 22146, 22148, 22154, 22149],
    "Dragon": [21068, 2022, 3181, 1719, 2131, 2319, 2322, 20994, 21563],
}


def main():
    out = {}
    for race, ids in RACES.items():
        for i in ids:
            out[str(i)] = race
    with open(os.path.join(ROOT, "data", "mob_race.json"), "w", encoding="utf-8") as f:
        json.dump(dict(sorted(out.items(), key=lambda kv: int(kv[0]))), f, separators=(",", ":"))
    print("%d chefes com raça" % len(out))


if __name__ == "__main__":
    main()
