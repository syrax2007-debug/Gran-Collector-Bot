import html
import sozlama as S
import yordamchi
import random
import re
import time
from pymongo import ReturnDocument
from telegram import Update
from telegram.ext import CommandHandler, ContextTypes

# ---------- Sozlamalar ----------
# MAX nimani sanaydi: "soz" - xabarlardagi so'zlar, "xabar" - har bir xabar 1 ta
SANASH = "soz"
# Event faol paytda chiqadigan personajlarning necha foizi Collector bo'ladi
EVENT_FOIZ = 20  # standart; haqiqiy qiymat /panel dan (sozlama.py)
MAX_KALIT = "max"
COLLECTOR_KALIT = "special"

_baza = None
_admin_id = 0
_rasmiy = ""  # asosiy guruh username'i (kichik harflarda, @ siz)
_yulduz = None  # yulduz_matni funksiyasi (main.py dan)
_faol = None  # xotirada: MAX sanash yoqilganmi (None - hali o'qilmagan)


def _variant(kalit):
    # Bazada "max", "Max" yoki "MAX" bo'lishi mumkin
    return [kalit, kalit.capitalize(), kalit.upper()]


def _birlik():
    return "so'z" if SANASH == "soz" else "xabar"


async def _event_ruxsat(update):
    # Admin yoki "event" ruxsati berilgan yordamchi (shaxsiy chatda)
    u = update.effective_user
    if not u or update.effective_chat.type != "private":
        return False
    return u.id == _admin_id or await yordamchi.ruxsat_bor(u.id, "event")


def _admin_shaxsiy(update):
    u = update.effective_user
    return bool(u) and u.id == _admin_id and update.effective_chat.type == "private"


# ---------- MAX: asosiy guruh xabarlarini sanash ----------
async def sana(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # main.py har bir guruh xabarida chaqiradi
    global _faol
    if _faol is False:  # tez yo'l: o'chiq bo'lsa hech narsa qilmaymiz
        return
    chat = update.effective_chat
    if (chat.username or "").lower() != _rasmiy:
        return
    sozlama = _baza["sozlamalar"]
    if _faol is None:
        d = await sozlama.find_one({"_id": "max"})
        _faol = bool(d and d.get("faol"))
        if not _faol:
            return
    xabar = update.effective_message
    matn = ((xabar.text or xabar.caption or "") if xabar else "")
    n = len(matn.split()) if SANASH == "soz" else 1
    if n <= 0:
        return
    d = await sozlama.find_one_and_update(
        {"_id": "max", "faol": True},
        {"$inc": {"sanalgan": n}},
        return_document=ReturnDocument.AFTER,
    )
    if not d:
        _faol = False
        return
    if d.get("sanalgan", 0) < d.get("maqsad", 0):
        return
    # Maqsadga yetdi: faqat bitta jarayon MAX ni chiqaradi
    r = await sozlama.update_one(
        {"_id": "max", "faol": True, "sanalgan": {"$gte": d["maqsad"]}},
        {"$set": {"faol": False}},
    )
    if r.modified_count == 0:
        return
    _faol = False
    await _max_chiqar(context, chat.id)


async def _max_chiqar(context, chat_id):
    shart = {"rarity": {"$in": _variant(MAX_KALIT)}}
    soni = await _baza["characters"].count_documents(shart)
    if not soni:
        try:
            await context.bot.send_message(
                _admin_id,
                "⚠️ MAX chiqish vaqti keldi, lekin MAX waifu topilmadi.\n"
                "Yuklang va /max son yuboring.",
            )
        except Exception:
            pass
        return
    p = await _baza["characters"].find_one(
        shart, skip=random.randrange(soni)
    )
    await _baza["spawns"].update_one(
        {"_id": chat_id}, {"$set": {"char_id": p["_id"]}}, upsert=True
    )
    await context.bot.send_photo(
        chat_id, p["file_id"],
        caption=(
            "✨━ ━━━━━━━━━ ━✨\n"
            " 👑 MAX PERSONAJ CHIQDI!\n"
            f"{_yulduz(p, True)}\n\n"
            "🐾   <code>/topish ism</code> 🇺🇿"
        ),
        parse_mode="HTML",
    )


async def max_kutilyapti(chat_id):
    # Guruhda MAX personaj hali topilmagan bo'lsa True
    s = await _baza["spawns"].find_one({"_id": chat_id})
    if not s:
        return False
    p = await _baza["characters"].find_one({"_id": s["char_id"]}, {"rarity": 1})
    return bool(p) and str(p.get("rarity", "")).lower() == MAX_KALIT


async def max_buyruq(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global _faol
    if not _admin_shaxsiy(update):
        return
    xabar = update.message
    sozlama = _baza["sozlamalar"]
    soni = await _baza["characters"].count_documents(
        {"rarity": {"$in": _variant(MAX_KALIT)}}
    )
    d = await sozlama.find_one({"_id": "max"}) or {}

    if not context.args:
        if d.get("faol"):
            holat = (
                f"✅ Yoqilgan : {d.get('sanalgan', 0)} / {d.get('maqsad', 0)} "
                f"{_birlik()}"
            )
        else:
            holat = "⏸ O'chiq (MAX chiqmaydi)"
        await xabar.reply_text(
            "👑 MAX\n\n"
            f"{holat}\n"
            f"🎴 MAX waifular : {soni} ta\n\n"
            f"Asosiy guruhda nechta {_birlik()}dan keyin chiqsin:\n"
            "<code>/max 500</code>\n"
            "To'xtatish : <code>/max 0</code>",
            parse_mode="HTML",
        )
        return

    arg = context.args[0].lower()
    if arg in ("0", "stop", "bekor"):
        await sozlama.update_one(
            {"_id": "max"}, {"$set": {"faol": False}}, upsert=True
        )
        _faol = False
        await xabar.reply_text("🛑 MAX sanash to'xtatildi")
        return
    if not arg.isdigit() or int(arg) < 1:
        await xabar.reply_text("❌ Son yozing : /max 500")
        return
    if soni == 0:
        await xabar.reply_text(
            "⚠️ Avval MAX waifu yuklang:\n"
            "<code>/yuklash Ism | Manba | Max</code>",
            parse_mode="HTML",
        )
        return
    n = int(arg)
    await sozlama.update_one(
        {"_id": "max"},
        {"$set": {"faol": True, "maqsad": n, "sanalgan": 0}},
        upsert=True,
    )
    _faol = True
    await xabar.reply_text(
        "✅ MAX yoqildi !\n\n"
        f"👑 Asosiy guruhda {n} {_birlik()}dan keyin MAX chiqadi.\n"
        "Chiqqandan keyin o'zi o'chadi, qayta /max yuboring."
    )


# ---------- EVENT (bitta tanlangan waifu, bir martalik) ----------
# /event 4821 300  -> asosiy guruhda 300 ta xabardan keyin shu waifu chiqadi
# /event 4821 30m  -> 30 daqiqadan keyin (m = daqiqa, s = soat) birinchi xabarda chiqadi
# Chiqqandan keyin event o'zi tugaydi. Boshqa guruhlarga chiqmaydi.
# Hisob bazada saqlanadi (sozlamalar/event.hisob): bot qayta ishga tushsa ham yo'qolmaydi


def _muddat(matn):
    # "300" -> ("xabar", 300), "30m" -> ("vaqt", 1800), "2s" -> ("vaqt", 7200)
    m = re.fullmatch(r"(\d{1,7})\s*([msMS]?)", matn.strip())
    if not m or int(m.group(1)) <= 0:
        return None
    n = int(m.group(1))
    b = m.group(2).lower()
    if not b:
        return ("xabar", n)
    return ("vaqt", n * (60 if b == "m" else 3600))


def _qolgan_matn(d):
    if d.get("vaqt"):
        q = max(0, round(d["vaqt"] - time.time()))
        return f"{q // 3600} soat {q % 3600 // 60} daqiqadan keyin"
    return f"{max(0, (d.get('xabar') or 0) - (d.get('hisob') or 0))} ta xabardan keyin"


async def event_buyruq(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await _event_ruxsat(update):
        return
    xabar = update.message
    col = _baza["sozlamalar"]
    d = await col.find_one({"_id": "event"}) or {}
    if not context.args:
        p = await _baza["characters"].find_one({"raqam": d["raqam"]}) if d.get("raqam") else None
        if p:
            await xabar.reply_text(
                f"⛩️ Event : {p['name']} (№ {p['raqam']})\n"
                f"🎲 {_qolgan_matn(d)} asosiy guruhda chiqadi"
            )
        else:
            await xabar.reply_text(
                "⛩️ Event yo'q.\n\n"
                "<code>/event 4821 300</code> — 300 ta xabardan keyin\n"
                "<code>/event 4821 30m</code> — 30 daqiqadan keyin\n"
                "<code>/event 4821 2s</code> — 2 soatdan keyin\n"
                "Bekor : <code>/event 0</code>",
                parse_mode="HTML",
            )
        return
    if context.args[0] == "0":
        await col.update_one({"_id": "event"}, {"$set": {"raqam": None}}, upsert=True)
        await xabar.reply_text("🛑 Event bekor qilindi")
        return
    if len(context.args) != 2 or not context.args[0].isdigit() or not _muddat(context.args[1]):
        await xabar.reply_text("⛩️ Yozing : /event 4821 300  (yoki 30m, 2s)")
        return
    p = await _baza["characters"].find_one({"raqam": int(context.args[0])})
    if not p:
        await xabar.reply_text("🔍 Bunday waifu topilmadi")
        return
    tur, n = _muddat(context.args[1])
    yangi = {"raqam": p["raqam"], "xabar": None, "vaqt": None, "hisob": 0}
    if tur == "xabar":
        yangi["xabar"] = n
    else:
        yangi["vaqt"] = time.time() + n
    await col.update_one({"_id": "event"}, {"$set": yangi}, upsert=True)
    await xabar.reply_text(
        f"✅ Event : {p['name']} (№ {p['raqam']})\n"
        f"🎲 {_qolgan_matn(yangi)} asosiy guruhda chiqadi"
    )


async def event_sana(update, context):
    # Faqat asosiy guruhda hisoblaydi; vaqti kelganda tanlangan waifu chiqadi va event tugaydi
    chat = update.effective_chat
    if (chat.username or "").lower() != _rasmiy:
        return
    # Xabarni bazada atomik sanaymiz (qayta ishga tushish yoki ikki nusxa ishlasa ham to'g'ri)
    d = await _baza["sozlamalar"].find_one_and_update(
        {"_id": "event", "raqam": {"$nin": [None, 0]}},
        {"$inc": {"hisob": 1}},
        return_document=ReturnDocument.AFTER,
    )
    if not d or not d.get("raqam"):
        return
    if d.get("vaqt"):
        if time.time() < d["vaqt"]:
            return
    elif (d.get("hisob") or 0) < (d.get("xabar") or 1):
        return
    if await max_kutilyapti(chat.id):  # MAX hali topilmagan bo'lsa, tegmaymiz
        return
    p = await _baza["characters"].find_one({"raqam": d["raqam"]})
    await _baza["sozlamalar"].update_one({"_id": "event"}, {"$set": {"raqam": None, "hisob": 0}})
    if not p:
        return
    await _baza["spawns"].update_one(
        {"_id": chat.id}, {"$set": {"char_id": p["_id"]}}, upsert=True
    )
    await context.bot.send_photo(
        chat.id, p["file_id"],
        caption=(
            "✨━ ━━━━━━━━━ ━✨\n"
            " ⛩️ EVENT WAIFU CHIQDI!\n"
            f"{_yulduz(p, True)}\n\n"
            "🐾   <code>/topish ism</code> 🇺🇿"
        ),
        parse_mode="HTML",
    )


# ---------- main.py ga ulash ----------
def ulash(ilova, baza, admin_id, rasmiy_guruh, yulduz_matni):
    global _baza, _admin_id, _rasmiy, _yulduz
    _baza = baza
    _admin_id = admin_id
    _rasmiy = rasmiy_guruh.lower()
    _yulduz = yulduz_matni
    ilova.add_handler(CommandHandler("max", max_buyruq))
    ilova.add_handler(CommandHandler("event", event_buyruq))
