import logging
import random
from datetime import datetime, timedelta, timezone
import sandiq
import sozlama as S
import vip

# KASKAD : 8 ustun (chapdan o'ngga) x 10 qator (tepadan pastga).
# 5 va undan ko'p bir xil belgi yonma-yon (tepa/past/chap/o'ng) tursa yo'qoladi,
# tepadagilari pastga tushadi, yangi belgilar tepadan to'ldiradi. Har keyingi kaskad ko'paytmasi oshadi.
TOSHKENT = timezone(timedelta(hours=5))
STAVKALAR = (50, 100, 250, 500, 1000)
QATOR, USTUN, MIN = 10, 8, 5
# (nom, emoji, og'irlik, asosiy to'lov koeffitsienti)
BELGI = (("SAKURA", "🌸", 22, 0.10), ("DANGO", "🍡", 20, 0.12), ("HANAFUDA", "🎴", 18, 0.15),
         ("ELITA", "💠", 14, 0.25), ("SUPER", "🌟", 11, 0.40), ("MEGA", "💎", 8, 0.70),
         ("ULTRA", "🔥", 5, 1.20), ("EXTRA", "🔮", 2, 3.00))
QUTI = 8            # 🎁 bonus qutisi : klaster hosil qilmaydi, yo'qolmaydi
QUTI_KERAK = 5      # shuncha quti bo'lsa bonus o'yin
# Bonus o'yin : faqat waifu belgilari (nom, og'irlik, daraja, sozlama kaliti)
BONUS_BELGI = (("ELITA", 32, "common", "kaskad_t_elita"), ("SUPER", 26, "rare", "kaskad_t_super"),
               ("MEGA", 20, "epic", "kaskad_t_mega"), ("ULTRA", 12, "legendary", "kaskad_t_ultra"),
               ("EXTRA", 6, "extra", "kaskad_t_extra"), ("COLLECTOR", 2.5, "special", "kaskad_t_collector"))
BONUS_AYLANISH = 5
BVAZN = [b[1] for b in BONUS_BELGI]
KASKAD_X = (1, 2, 3, 5)
MAXQADAM = 15
MAXYUTUQ = 500   # stavkaning shuncha barobaridan oshmaydi
JAMI = sum(b[2] for b in BELGI)
VAZN = [b[2] for b in BELGI]


def olcham(n):
    return 15 if n >= 15 else 6 if n >= 10 else 2.5 if n >= 7 else 1


def bugun():
    return datetime.now(TOSHKENT).strftime("%Y-%m-%d")


def klasterlar(g, bonus=False):
    kor, chiq = set(), []
    for r in range(QATOR):
        for c in range(USTUN):
            if (r, c) in kor or (not bonus and g[r][c] == QUTI):
                continue
            s = g[r][c]
            st, kat = [(r, c)], []
            kor.add((r, c))
            while st:
                y, x = st.pop()
                kat.append([y, x])
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    yy, xx = y + dy, x + dx
                    if 0 <= yy < QATOR and 0 <= xx < USTUN and (yy, xx) not in kor and g[yy][xx] == s:
                        kor.add((yy, xx))
                        st.append((yy, xx))
            if len(kat) >= MIN:
                chiq.append({"s": s, "kataklar": kat})
    return chiq


def aylan(stavka, koef, rng):
    # Natija: boshlang'ich setka, qadamlar, jami yutuq. Hammasi serverda hisoblanadi.
    vz = VAZN + [S.ol("kaskad_quti") / 10.0]
    yangi = lambda: rng.choices(range(len(BELGI) + 1), weights=vz)[0]
    g = [[yangi() for _ in range(USTUN)] for _ in range(QATOR)]
    bosh = [r[:] for r in g]
    qadamlar, jami = [], 0
    for i in range(MAXQADAM):
        kl = klasterlar(g)
        if not kl:
            break
        x = KASKAD_X[min(i, len(KASKAD_X) - 1)]
        y = 0.0
        for q in kl:
            y += stavka * BELGI[q["s"]][3] * olcham(len(q["kataklar"])) * koef * x
        y = int(round(y / 5.0)) * 5
        yoq = {(a, b) for q in kl for a, b in q["kataklar"]}
        tolaA = []
        for c in range(USTUN):
            qol = [g[r][c] for r in range(QATOR) if (r, c) not in yoq]
            yangilar = [yangi() for _ in range(QATOR - len(qol))]
            tolaA.append(yangilar)
            for r, v in enumerate(yangilar + qol):
                g[r][c] = v
        jami += y
        qadamlar.append({"klasterlar": kl, "yutuq": y, "x": x, "yangi": tolaA})
        if jami >= stavka * MAXYUTUQ:
            jami = stavka * MAXYUTUQ
            break
    qutilar = sum(1 for r in g for v in r if v == QUTI)
    return bosh, qadamlar, jami, qutilar


def bonus_aylan(rng, targetlar):
    # 5 ta tekin aylanish : faqat waifu belgilari. Tutashda yo'qolgan belgilar yig'iladi,
    # hisoblagich to'lsa o'sha belgining waifusi yutiladi (har biri 1 marta).
    yangi = lambda: rng.choices(range(len(BONUS_BELGI)), weights=BVAZN)[0]
    sanoq = [0] * len(BONUS_BELGI)
    olindi = []
    spinlar = []
    for _ in range(BONUS_AYLANISH):
        g = [[yangi() for _ in range(USTUN)] for _ in range(QATOR)]
        bosh = [r[:] for r in g]
        qad = []
        for _i in range(MAXQADAM):
            kl = klasterlar(g, True)
            if not kl:
                break
            yoq = {(a, b) for q in kl for a, b in q["kataklar"]}
            for q in kl:
                sanoq[q["s"]] += len(q["kataklar"])
            tolaA = []
            for c in range(USTUN):
                qol = [g[r][c] for r in range(QATOR) if (r, c) not in yoq]
                yn = [yangi() for _ in range(QATOR - len(qol))]
                tolaA.append(yn)
                for r, v in enumerate(yn + qol):
                    g[r][c] = v
            qad.append({"klasterlar": kl, "yangi": tolaA})
            for j in range(len(BONUS_BELGI)):
                if j not in olindi and sanoq[j] >= targetlar[j]:
                    olindi.append(j)
        spinlar.append({"g": bosh, "qadamlar": qad})
    return spinlar, olindi


async def oyna(baza, uid, stavka, rng=None):
    # (kod, malumot). kod: ok, yopiq, stavka, tanga_yetmaydi, limit, xato
    if not S.ol("kaskad_yoq"):
        return "yopiq", {}
    if stavka not in STAVKALAR:
        return "stavka", {}
    rng = rng or random.SystemRandom()
    users = baza["users"]
    b = bugun()
    lim = 0 if await vip.vip_mi(baza, uid) else S.ol("kaskad_kunlik")
    await users.update_one({"_id": uid, "k_sana": {"$ne": b}}, {"$set": {"k_sana": b, "k_soni": 0}})
    r = await users.update_one(
        {"_id": uid, "coins": {"$gte": stavka}, "k_sana": b,
         "k_soni": {"$lt": lim if lim > 0 else 10 ** 9}},
        {"$inc": {"coins": -stavka, "k_soni": 1}},
    )
    if r.modified_count == 0:
        u = await users.find_one({"_id": uid}) or {}
        if lim > 0 and u.get("k_soni", 0) >= lim:
            return "limit", {"limit": lim}
        if u.get("coins", 0) < stavka:
            return "tanga_yetmaydi", {"coins": u.get("coins", 0)}
        return "xato", {}
    try:
        bosh, qadamlar, jami, qutilar = aylan(stavka, S.ol("kaskad_koef") / 100.0, rng)
        bonus = None
        if qutilar >= QUTI_KERAK:
            targetlar = [S.ol(b[3]) for b in BONUS_BELGI]
            spinlar, olindi = bonus_aylan(rng, targetlar)
            ruxsat = stavka >= S.ol("kaskad_waifu_min")
            waifular = []
            for j in olindi:
                daraja = BONUS_BELGI[j][2]
                soni = await baza["characters"].count_documents(sandiq.shart(daraja))
                if not ruxsat or soni == 0:
                    # Waifu berilmaydi yoki bu darajada yo'q : narxiga teng tanga
                    q = S.ol("narx_" + daraja)
                    jami += q
                    waifular.append({"j": j, "p": None, "tanga": q})
                    continue
                p = await baza["characters"].find_one(sandiq.shart(daraja), skip=rng.randrange(soni))
                await baza["collection"].insert_one({"user_id": uid, "char_id": p["_id"]})
                waifular.append({"j": j, "p": p, "tanga": 0})
            bonus = {"spinlar": spinlar, "waifular": waifular, "targetlar": targetlar,
                     "nomlar": [b[0] for b in BONUS_BELGI], "ruxsat": ruxsat}
        if jami:
            await users.update_one({"_id": uid}, {"$inc": {"coins": jami}})
    except Exception as xato:
        logging.warning("Kaskad xatosi, stavka qaytarildi: %s", xato)
        await users.update_one({"_id": uid}, {"$inc": {"coins": stavka, "k_soni": -1}})
        return "xato", {}
    u = await users.find_one({"_id": uid}) or {}
    return "ok", {"g": bosh, "qadamlar": qadamlar, "tanga": jami, "coins": u.get("coins", 0),
                  "qutilar": qutilar, "bonus": bonus}
