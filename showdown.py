import logging
import random
from datetime import datetime, timedelta, timezone
import sandiq
import sozlama as S
import vip

# SHOWDOWN : 6 baraban (3-4-5-5-4-3), "ways" yutuq, kaskad (ko'paytma har kaskadda 2 baravar),
# oltin ramka -> wild, 🎁 scatter (3 ta = waifu bonusi). Natijaning hammasi serverda hisoblanadi.
TOSHKENT = timezone(timedelta(hours=5))
STAVKA_MIN = 100
STAVKA_MAX = 50000
STAVKALAR = (500, 1000, 2000)     # tez tugmalar (Mini App'da)
BAL = (3, 4, 5, 5, 4, 3)
USTUN = 6
QUTI, WILD = 8, 9
OLTIN = (0, 0, 1, 1, 0, 0)          # oltin ramka tushishi mumkin bo'lgan barabanlar
OLTIN_EHT = 0.12
BELGI_VAZN = (22, 20, 18, 14, 11, 8, 5, 2)
BELGI_TOLOV = (0.02, 0.025, 0.03, 0.05, 0.08, 0.14, 0.25, 0.6)
UZUNLIK_X = (1, 3, 8, 20)           # 3, 4, 5, 6 baraban
KOEF_MAX = 16                       # kaskad ko'paytmasi chegarasi
MAXQADAM = 25
MAXYUTUQ = 500
# Bonus : faqat waifu belgilari (nom, og'irlik, daraja, hisoblagich sozlamasi)
BONUS_BELGI = (("ELITA", 32, "common", "showdown_t_elita"), ("SUPER", 26, "rare", "showdown_t_super"),
               ("MEGA", 20, "epic", "showdown_t_mega"), ("ULTRA", 12, "legendary", "showdown_t_ultra"),
               ("EXTRA", 6, "extra", "showdown_t_extra"), ("COLLECTOR", 2.5, "special", "showdown_t_collector"))
BVAZN = [b[1] for b in BONUS_BELGI]
BONUS_AYLANISH = 5
BONUS_MAX_AYLANISH = 10
BONUS_MAX_WAIFU = 15                # xavfsizlik chegarasi


def bugun():
    return datetime.now(TOSHKENT).strftime("%Y-%m-%d")


def ochiq(c, bonus):
    return (not bonus) or 0 < c < USTUN - 1


class Mator:
    def __init__(self, rng, quti_vazn):
        self.rng = rng
        self.vz = list(BELGI_VAZN) + [quti_vazn]

    def hujayra(self, c, bonus):
        if bonus:
            s = self.rng.choices(range(len(BONUS_BELGI)), weights=BVAZN)[0]
            return {"s": s, "gf": False}
        s = self.rng.choices(range(9), weights=self.vz)[0]
        return {"s": s, "gf": bool(OLTIN[c]) and self.rng.random() < OLTIN_EHT}

    def setka(self, bonus):
        return [[self.hujayra(c, bonus) if ochiq(c, bonus) else {"s": -1, "gf": False} for _ in range(BAL[c])]
                for c in range(USTUN)]


def nusxa(g):
    return [[dict(x) for x in col] for col in g]


def yutuqlar(g, bonus):
    n = 6 if bonus else 8
    chiq = []
    for s in range(n):
        uz, yol, kat = 0, 1, []
        for c in range(USTUN):
            if not ochiq(c, bonus):
                continue
            q = [[c, r] for r, x in enumerate(g[c]) if x["s"] == s or (not bonus and x["s"] == WILD)]
            if not q:
                break
            uz += 1
            yol *= len(q)
            kat += q
        if uz >= 3:
            chiq.append({"s": s, "L": uz, "ways": yol, "cells": kat})
    return chiq


def qollash(g, ws, bonus, m):
    # Yutgan kataklar yo'qoladi (oltin ramkali yutganlar WILD bo'lib qoladi), qolganlari tushadi.
    yoq, qol = set(), set()
    for w in ws:
        for c, r in w["cells"]:
            x = g[c][r]
            if not bonus and x["gf"] and x["s"] != WILD:
                qol.add((c, r))
            else:
                yoq.add((c, r))
    yangi = []
    for c in range(USTUN):
        if not ochiq(c, bonus):
            yangi.append([])
            continue
        col = []
        for r in range(len(g[c]) - 1, -1, -1):
            if (c, r) in yoq:
                continue
            x = {"s": WILD, "gf": False} if (c, r) in qol else g[c][r]
            col.insert(0, x)
        nn = len(g[c]) - len(col)
        nw = [m.hujayra(c, bonus) for _ in range(nn)]
        g[c] = nw + col
        yangi.append([dict(x) for x in nw])
    return yangi


def quti_soni(g):
    return sum(1 for col in g for x in col if x["s"] == QUTI)


def aylan(stavka, koef, m):
    g = m.setka(False)
    bosh = nusxa(g)
    qad, jami = [], 0
    for i in range(MAXQADAM):
        ws = yutuqlar(g, False)
        if not ws:
            break
        x = min(2 ** i, KOEF_MAX)
        y = sum(stavka * BELGI_TOLOV[w["s"]] * UZUNLIK_X[min(w["L"], 6) - 3] * w["ways"] * x * koef for w in ws)
        y = int(round(y / 5.0)) * 5
        if jami + y > stavka * MAXYUTUQ:
            y = max(stavka * MAXYUTUQ - jami, 0)
        jami += y
        yangi = qollash(g, ws, False, m)
        qad.append({"wins": ws, "mul": x, "y": y, "yangi": yangi})
        if jami >= stavka * MAXYUTUQ:
            break
    return bosh, qad, jami, quti_soni(g)


def bonus_aylan(m, soni, targetlar):
    # Tutashda yo'qolgan belgilar hisoblagichga yig'iladi. To'lsa waifu beriladi, hisoblagich qaytadan yig'iladi.
    sanoq = [0] * len(BONUS_BELGI)
    olindi, spinlar = [], []
    for _ in range(soni):
        g = m.setka(True)
        bosh = nusxa(g)
        qad = []
        for _i in range(MAXQADAM):
            ws = yutuqlar(g, True)
            if not ws:
                break
            for w in ws:
                sanoq[w["s"]] += len(w["cells"])
            yangi = qollash(g, ws, True, m)
            qad.append({"wins": ws, "yangi": yangi})
            for j in range(len(BONUS_BELGI)):
                while sanoq[j] >= targetlar[j] and len(olindi) < BONUS_MAX_WAIFU:
                    sanoq[j] -= targetlar[j]
                    olindi.append(j)
        spinlar.append({"g": bosh, "qadamlar": qad})
    return spinlar, olindi


async def oyna(baza, uid, stavka, rng=None):
    # (kod, malumot). kod: ok, yopiq, stavka, tanga_yetmaydi, limit, xato
    if not S.ol("showdown_yoq"):
        return "yopiq", {}
    if not (isinstance(stavka, int) and not isinstance(stavka, bool)
            and STAVKA_MIN <= stavka <= STAVKA_MAX and stavka % 5 == 0):
        return "stavka", {}
    rng = rng or random.SystemRandom()
    users = baza["users"]
    b = bugun()
    lim = 0 if await vip.vip_mi(baza, uid) else S.ol("showdown_kunlik")
    await users.update_one({"_id": uid, "sd_sana": {"$ne": b}}, {"$set": {"sd_sana": b, "sd_soni": 0}})
    r = await users.update_one(
        {"_id": uid, "coins": {"$gte": stavka}, "sd_sana": b,
         "sd_soni": {"$lt": lim if lim > 0 else 10 ** 9}},
        {"$inc": {"coins": -stavka, "sd_soni": 1}},
    )
    if r.modified_count == 0:
        u = await users.find_one({"_id": uid}) or {}
        if lim > 0 and u.get("sd_soni", 0) >= lim:
            return "limit", {"limit": lim}
        if u.get("coins", 0) < stavka:
            return "tanga_yetmaydi", {"coins": u.get("coins", 0)}
        return "xato", {}
    try:
        m = Mator(rng, S.ol("showdown_quti") / 10.0)
        bosh, qad, jami, qutilar = aylan(stavka, S.ol("showdown_koef") / 100.0, m)
        bonus = None
        if qutilar >= 3:
            targetlar = [S.ol(x[3]) for x in BONUS_BELGI]
            soni = min(BONUS_AYLANISH + qutilar - 3, BONUS_MAX_AYLANISH)
            spinlar, olindi = bonus_aylan(m, soni, targetlar)
            ruxsat = stavka >= S.ol("showdown_waifu_min")
            waifular = []
            for j in olindi:
                daraja = BONUS_BELGI[j][2]
                n = await baza["characters"].count_documents(sandiq.shart(daraja))
                if not ruxsat or n == 0:
                    # Waifu berilmaydi yoki bu darajada yo'q : narxiga teng tanga
                    q = S.ol("narx_" + daraja)
                    if not ruxsat:
                        # Past stavka : waifu o'rniga narxning stavkaga mutanosib qismi
                        q = int(round(q * stavka / max(S.ol("showdown_waifu_min"), 1) / 5.0)) * 5
                    jami += q
                    waifular.append({"j": j, "p": None, "tanga": q})
                    continue
                p = await baza["characters"].find_one(sandiq.shart(daraja), skip=rng.randrange(n))
                await baza["collection"].insert_one({"user_id": uid, "char_id": p["_id"]})
                waifular.append({"j": j, "p": p, "tanga": 0})
            bonus = {"n": soni, "spinlar": spinlar, "waifular": waifular, "targetlar": targetlar, "ruxsat": ruxsat}
        if jami:
            await users.update_one({"_id": uid}, {"$inc": {"coins": jami}})
    except Exception as xato:
        logging.warning("Showdown xatosi, stavka qaytarildi: %s", xato)
        await users.update_one({"_id": uid}, {"$inc": {"coins": stavka, "sd_soni": -1}})
        return "xato", {}
    u = await users.find_one({"_id": uid}) or {}
    return "ok", {"g": bosh, "qadamlar": qad, "tanga": jami, "coins": u.get("coins", 0),
                  "scat": qutilar, "bonus": bonus}
