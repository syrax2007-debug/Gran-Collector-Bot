import random

# 6x6 karta o'yini (Mini App). Taxta : 36 karta.
#   4 ta waifu (ELITA, SUPER, MEGA, ULTRA) 1 tadan
#   COLLECTOR : har foydalanuvchiga 3 kunda bir marta taxtaga tushadi (1 karta, bomba o'rniga)
#   2 ta katta tanga (standart 5000 va 2500)
#   qolganlari : bomba (0 tanga) va garovning 100% dan past tangalar
# Hamma tanga summalari 5 yoki 0 bilan tugaydi.
DARAJALAR = ("common", "rare", "epic", "legendary")
KARTA_SONI = 36
# Kichik tangalar garovning foizida (hammasi 100% dan past)
FOIZ = (10, 10, 10, 10, 20, 20, 20, 20, 30, 30, 30, 40, 40, 40, 50, 50, 60, 70)


def r5(x):
    return max(5, int(round(x / 5.0)) * 5)


def kichiklar(narx, soni):
    res = []
    for i in range(soni):
        v = r5(narx * FOIZ[i % len(FOIZ)] / 100.0)
        res.append(min(v, max(narx - 5, 5)))
    return res


def tuz(narx, bomba, katta1, katta2, collector, rng=None):
    rng = rng or random.SystemRandom()
    kartalar = [{"tur": "personaj", "daraja": d} for d in DARAJALAR]
    if collector:
        kartalar.append({"tur": "personaj", "daraja": "special"})
    kartalar += [
        {"tur": "tanga", "miqdor": katta1, "katta": True},
        {"tur": "tanga", "miqdor": katta2, "katta": True},
    ]
    qolgan = KARTA_SONI - len(kartalar)
    bomba_n = min(max(bomba - (1 if collector else 0), 0), qolgan)
    kartalar += [{"tur": "tanga", "miqdor": v} for v in kichiklar(narx, qolgan - bomba_n)]
    kartalar += [{"tur": "bomba"} for _ in range(bomba_n)]
    rng.shuffle(kartalar)
    return kartalar


def qaytim(narx, bomba, katta1, katta2, daraja_narx, collector_narx=0):
    # Bir tanlovning o'rtacha qiymati (COLLECTOR taxtada bo'lmagan holat va bor holat)
    asos = sum(daraja_narx[d] for d in DARAJALAR) + katta1 + katta2
    kichik = sum(kichiklar(narx, KARTA_SONI - 6 - bomba))
    ev0 = (asos + kichik) / KARTA_SONI
    ev1 = (asos + collector_narx + sum(kichiklar(narx, KARTA_SONI - 7 - max(bomba - 1, 0))))
    ev1 = ev1 / KARTA_SONI
    return ev0, ev1
