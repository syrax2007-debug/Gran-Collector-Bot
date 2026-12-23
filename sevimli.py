# Sevimli (♥) waifular: chegara va ortiqchasini kesish
import logging

import sozlama as S

log = logging.getLogger(__name__)

# Daraja tartibi (kattasi yuqori): ELITA < SUPER < MEGA < ULTRA < EXTRA < MAX < COLLECTOR
RANG = {"common": 1, "rare": 2, "epic": 3, "legendary": 4, "extra": 5, "max": 6, "special": 7}


def rang(p):
    return RANG.get(str(p.get("rarity", "common")).lower(), 1)


async def kes(baza, uid, yur, limit):
    # Ortiqcha bo'lsa, eng katta darajali `limit` tasi qoladi. Qolgan ro'yxatni qaytaradi.
    yur = list(yur or [])
    if len(yur) <= limit:
        return yur
    chars = {
        p["_id"]: p
        async for p in baza["characters"].find({"_id": {"$in": yur}}, {"rarity": 1, "raqam": 1})
    }
    bor = [c for c in yur if c in chars]
    bor.sort(key=lambda c: (-rang(chars[c]), chars[c].get("raqam") or 10**9))
    qoldi = bor[:limit]
    await baza["users"].update_one({"_id": uid}, {"$set": {"yuraklar": qoldi}})
    return qoldi


async def hammasini_kes(baza):
    # Ishga tushganda bir marta: limitdan ko'p sevimlisi borlarni kesadi
    try:
        await S.yangila(baza)
        limit = S.ol("sevimli_limit")
        soni = 0
        async for u in baza["users"].find({f"yuraklar.{limit}": {"$exists": True}}, {"yuraklar": 1}):
            await kes(baza, u["_id"], u.get("yuraklar"), limit)
            soni += 1
        if soni:
            log.info("Sevimli limit: %s ta foydalanuvchi %s tagacha qisqartirildi", soni, limit)
    except Exception:
        log.exception("Sevimli limitni qo'llashda xato (bot ishlashda davom etadi)")
