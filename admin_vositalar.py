import io
import re
import html
from datetime import datetime, timedelta, timezone
from bson import ObjectId, json_util
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    ApplicationHandlerStop, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler,
    filters,
)
from royxat import DARAJA_EMOJI, manba_kalit

TOSHKENT = timezone(timedelta(hours=5))
ZAXIRA_JADVALLAR = ["users", "characters", "collection", "allowed_chats"]

_baza = None
_admin_id = 0
_kalit = None
_nodirlik = {}


def admin_mi(update):
    u = update.effective_user
    return bool(u) and u.id == _admin_id


def shaxsiy_mi(update):
    return update.effective_chat.type == "private"


async def personaj_top(s):
    # Raqam, #kod yoki to'liq ism bo'yicha topadi
    s = str(s).strip().lstrip("#")
    p = _baza["characters"]
    if s.isdigit():
        d = await p.find_one({"raqam": int(s)})
        if d:
            return d
    async for d in p.find({}):
        if str(d["_id"])[-4:].lower() == s.lower():
            return d
    return await p.find_one(
        {"name": {"$regex": f"^{re.escape(s)}$", "$options": "i"}}
    )


async def yangila(q, matn):
    # Rasmli yoki oddiy xabarni yangilaydi (tugmalar olib tashlanadi)
    if q.message.photo:
        await q.edit_message_caption(caption=matn)
    else:
        await q.edit_message_text(matn)


# ---------- /admin (tugmali menyu) ----------
ADMIN_BOLIMLAR = {
    "y": ("📤 Yuklash",
          "📤 <b>Waifu yuklash</b>\n\n"
          "🔘 <b>Tugmali:</b> /yuklash yozing, rasm yuboring, ism yozing, "
          "keyin anime, daraja (va emoji, event) tugmalardan tanlanadi. "
          "Bekor: /yuklash_bekor\n\n"
          "✍️ <b>Tez usul:</b> rasm yuboring, izohga yozing:\n"
          "<code>/yuklash Ism | Manba | Daraja</code>\n"
          "Daraja: Elita, Super, Mega, Ultra, Extra, Collector yoki Max\n\n"
          "⛩️ Collector uchun event nomi ham kerak:\n"
          "<code>/yuklash Ism | Manba | Collector | Event nomi</code>\n"
          "(masalan: Qish 2026, Yoz, Halloween)"),
    "w": ("📚 Waifular",
          "📚 <b>Waifularni boshqarish</b>\n\n"
          "/royxat — hamma waifular\n"
          "<code>/royxat mega</code>  yoki  <code>/royxat re:zero</code>\n"
          "<code>/ochirish 4821</code> — o'chirish\n"
          "<code>/tahrirlash 4821 | Ism | Manba | Nodirlik</code>\n"
          "(o'zgarmasin desangiz - yozing)\n"
          "<code>/tahrirlash 4821</code> — ism, manba, daraja, event nomini <b>tugmalar</b> bilan o'zgartirish\n"
          "<code>/eventlar</code> — event va kategoriyalar ro'yxati, ichidagi waifular, butun nomini o'zgartirish\n"
          "<code>/nomlar</code> — manba, event va kategoriya nomlarini bosh harf bo'yicha tanlab, butun nomini o'zgartirish (<code>/manbalar</code> — to'g'ridan-to'g'ri manbalar)\n"
          "<code>/spawn 4821</code> — guruhda waifu chiqarish\n"
          "<code>/eventochir Eski | Yangi</code>"),
    "o": ("👤 Odamlar",
          "👤 <b>Odamlar</b> (odam xabariga <b>reply</b> yoki ID bilan)\n\n"
          "<code>/tangaber 100</code> — tanga berish (minus bilan olish)\n"
          "<code>/waifuber 4821</code> — waifu berish\n"
          "<code>/waifuol 4821</code> — waifuni olib qo'yish\n"
          "<code>/jarima 25</code> — foydalanuvchi waifularining 25% ini (ELITA–ULTRA) tasodifiy olib tashlash\n"
          "<code>/foydalanuvchi</code> — odam haqida ma'lumot\n"
          "<code>/ban sabab</code>, <code>/unban</code> — taqiqlash\n"
          "<code>/kanaltozala</code> — kanal/guruh nomi bilan ochilgan hisoblarni o'chirish\n"
          "<code>/xabar matn</code> — hammaga xabar"),
    "s": ("⚙️ Sozlama",
          "⚙️ <b>Sozlama va hisobot</b>\n\n"
          "/panel — sozlamalarni tugmalar bilan o'zgartirish\n"
          "/sozlamalar — hamma sozlama bir joyda\n"
          "/iqtisod — daromad va narx hisoboti\n"
          "/statistika — hisobot\n"
          "<code>/oraliq 75</code> — chiqish oralig'i"),
    "p": ("👑 MAX / Promo",
          "👑 <b>MAX waifu</b>\n\n"
          "<b>Promo kod bilan:</b>\n"
          "<code>/maxkod</code> — tasodifiy MAX waifu uchun 5 belgili 1 martalik kod\n"
          "<code>/maxkod 4821</code> — aniq MAX waifu uchun\n"
          "/maxkodlar — ishlatilmagan kodlar\n"
          "<code>/maxkod_ochir KOD</code> — kodni bekor qilish\n"
          "Bot bergan kodni <code>*AB7K2*</code> ko'rinishida asosiy guruhdagi "
          "xabaringizga yashiring. Birinchi topgan odam MAX waifuni oladi.\n\n"
          "<b>Xabar soni bilan:</b>\n"
          "<code>/max 500</code> — asosiy guruhda 500 so'zdan keyin MAX chiqadi\n"
          "<code>/max 0</code> — to'xtatish, /max — holat\n\n"
          "MAX va event faqat asosiy guruhda chiqadi."),
    "e": ("⛩️ Event",
          "⛩️ <b>Event</b> (bitta waifu, bir martalik)\n\n"
          "<code>/event 4821 300</code> — 300 ta xabardan keyin chiqadi\n"
          "<code>/event 4821 30m</code> — 30 daqiqadan keyin\n"
          "<code>/event 4821 2s</code> — 2 soatdan keyin\n"
          "/event — holat, <code>/event 0</code> — bekor\n\n"
          "Faqat asosiy guruhda chiqadi, chiqqach event o'zi tugaydi."),
    "u": ("👥 Yordamchi",
          "👥 <b>Yordamchi (waifu yuklovchi)</b>\n\n"
          "<b>/yordamchi</b> — tugmali panel: yordamchi qo'shish, har biriga ruxsat "
          "berish yoki olib tashlash, olib tashlash.\n"
          "/kutilmoqda — tasdiq kutayotgan waifular\n\n"
          "Standart: yordamchi faqat ELITA..ULTRA yuklaydi, yuklagani sizning "
          "<b>✅ Tasdiqlash / 🏷 Daraja / ❌ Rad etish</b> tugmalaringizdan o'tadi.\n"
          "Ruxsatlar: ⛩️ COLLECTOR, 👑 MAX, 🎪 Event buyruqlari, ⚡ Tasdiqsiz yuklash."),
    "t": ("🧩 Topishmoq",
          "🧩 <b>Topishmoq (asosiy guruh)</b>\n\n"
          "Aralashtirilgan waifu ismi har 10 xabardan keyin chiqadi, 8 daqiqa turadi. "
          "Birinchi topgan tanga oladi. Topilsa 3, topilmasa 2 daqiqa kutiladi.\n"
          "/topishmoq — asosiy guruhda hoziroq ochish\n\n"
          "Hamma son /panel ➡️ 🧩 Topishmoq dan o'zgaradi: xabar soni, vaqt, mukofot, "
          "kutish, ketma-ket yozganlarni o'tkazish, yoqish/o'chirish."),
    "z": ("💾 Zaxira",
          "💾 <b>Zaxira</b>\n\n"
          "/zaxira — bazaning nusxasi\n"
          "/tiklash — zaxira faylini yuborib, izohga yozing"),
}


# Oddiy foydalanuvchi buyruqlari (qolganlari adminniki deb ko'rsatiladi)
ODDIY_BUYRUQLAR = {
    "start", "id", "balans", "bonus", "kunlik", "ruletka", "slot", "topish",
    "guess", "kolleksiya", "harem", "sovga", "gift", "narx", "claim", "profil",
    "profile", "trade", "haftalik", "hafta", "dokon", "sotish", "elonlarim",
    "top", "ega", "waifu", "coin", "holat", "craft", "sandiq", "quti",
}
_ilova = None


def _hamma_buyruqlar():
    # Botga ulangan hamma buyruqlar ichidan oddiylarini olib tashlab, avtomatik ro'yxat
    nomlar = set()
    for guruh in _ilova.handlers.values():
        for h in guruh:
            for k in getattr(h, "commands", ()):
                nomlar.add(k)
    adminniki = sorted(n for n in nomlar if n not in ODDIY_BUYRUQLAR)
    return (
        "📋 <b>Barcha admin buyruqlari</b> (avtomatik)\n\n"
        + "  ".join(f"/{n}" for n in adminniki)
        + "\n\nBatafsil: bo'limlarni ochib ko'ring."
    )


def _admin_menyu():
    royxat = list(ADMIN_BOLIMLAR.items()) + [("h", ("📋 Hammasi", ""))]
    qatorlar, juft = [], []
    for k, (nom, _) in royxat:
        juft.append(InlineKeyboardButton(nom, callback_data=f"ad:{k}"))
        if len(juft) == 2:
            qatorlar.append(juft); juft = []
    if juft:
        qatorlar.append(juft)
    matn = (
        "🛠 <b>Admin menyusi</b>\n\n"
        "Bo'limni tanlang. Tez buyruqlar:\n"
        "/statistika • /royxat • /panel • /iqtisod • /zaxira"
    )
    return matn, InlineKeyboardMarkup(qatorlar)


async def admin_yordam(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not admin_mi(update):
        return
    matn, t = _admin_menyu()
    await update.message.reply_text(matn, parse_mode="HTML", reply_markup=t)


async def admin_tugma(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not q.from_user or q.from_user.id != _admin_id:
        await q.answer("Bu faqat admin uchun", show_alert=True)
        return
    k = q.data.split(":")[1]
    if k == "m" or (k not in ADMIN_BOLIMLAR and k != "h"):
        matn, t = _admin_menyu()
    else:
        matn = _hamma_buyruqlar() if k == "h" else ADMIN_BOLIMLAR[k][1]
        t = InlineKeyboardMarkup(
            [[InlineKeyboardButton("⬅️ Orqaga", callback_data="ad:m")]]
        )
    try:
        await q.edit_message_text(matn, parse_mode="HTML", reply_markup=t)
    except Exception:
        pass
    await q.answer()


# ---------- /royxat ----------
async def royxat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not admin_mi(update) or not shaxsiy_mi(update):
        return
    xabar = update.message
    suz = " ".join(context.args).strip()
    hammasi = [d async for d in _baza["characters"].find({})]
    if suz:
        kalit = _kalit(suz)
        if kalit:
            hammasi = [
                d for d in hammasi
                if str(d.get("rarity", "")).lower() == kalit
            ]
        else:
            s = suz.casefold()
            hammasi = [
                d for d in hammasi
                if s in str(d.get("anime", "")).casefold()
                or s in str(d.get("name", "")).casefold()
            ]
    if not hammasi:
        await xabar.reply_text("🔍 Hech narsa topilmadi")
        return
    hammasi.sort(
        key=lambda d: (manba_kalit(d.get("anime", "")), d.get("raqam", 0))
    )
    qatorlar = []
    joriy_manba = None
    for d in hammasi:
        m = " ".join(str(d.get("anime", "")).split())
        if manba_kalit(m) != joriy_manba:
            joriy_manba = manba_kalit(m)
            qatorlar.append(f"\n➤ {html.escape(m)}")
        belgi = DARAJA_EMOJI.get(str(d.get("rarity", "")).lower(), "🔸")
        qatorlar.append(
            f"{d.get('raqam', '?')} {belgi} {html.escape(str(d['name']))}"
        )
    qismlar, joriy = [], ""
    for q in qatorlar:
        if len(joriy) + len(q) + 1 > 3500:
            qismlar.append(joriy)
            joriy = ""
        joriy += q + "\n"
    if joriy:
        qismlar.append(joriy)
    await xabar.reply_text(f"📋 Waifular : {len(hammasi)} ta")
    for q in qismlar:
        await xabar.reply_text(q, parse_mode="HTML")


# ---------- /statistika ----------
async def statistika(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not admin_mi(update) or not shaxsiy_mi(update):
        return
    p = _baza["characters"]
    jami = await p.count_documents({})
    satrlar = []
    for kalit, (nom, _) in _nodirlik.items():
        n = await p.count_documents(
            {"rarity": {"$in": [kalit, kalit.capitalize()]}}
        )
        satrlar.append(f"{nom} : {n}")
    manbalar = {
        manba_kalit(d.get("anime", ""))
        async for d in p.find({}, {"anime": 1})
    }
    foyd = await _baza["users"].count_documents({})
    kol = await _baza["collection"].count_documents({})
    guruh = await _baza["allowed_chats"].count_documents({})
    tanga = 0
    async for u in _baza["users"].find({}, {"coins": 1}):
        tanga += u.get("coins", 0)
    await update.message.reply_text(
        "📊 Statistika\n\n"
        f"🎴 Waifular : {jami}\n"
        + "\n".join(satrlar)
        + f"\n\n🔖 Manbalar : {len(manbalar)}\n"
        f"👥 Foydalanuvchilar : {foyd}\n"
        f"🗂 Kolleksiyadagi waifular : {kol}\n"
        f"💬 Tasdiqlangan guruhlar : {guruh}\n"
        f"💰 Jami tanga : {tanga}"
    )


# ---------- /ochirish ----------
async def ochirish(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not admin_mi(update) or not shaxsiy_mi(update):
        return
    xabar = update.message
    if not context.args:
        await xabar.reply_text(
            "🗑 O'chirish : <code>/ochirish 4821</code>", parse_mode="HTML"
        )
        return
    p = await personaj_top(" ".join(context.args))
    if not p:
        await xabar.reply_text("🔍 Bunday waifu topilmadi")
        return
    n = await _baza["collection"].count_documents({"char_id": p["_id"]})
    matn = (
        "🗑 O'chirilsinmi ?\n\n"
        f"🔢 Raqam : {p.get('raqam', '?')}\n"
        f"🗽 Ismi : {html.escape(str(p['name']))}\n"
        f"👀 Manba : {html.escape(str(p['anime']))}\n"
        f"👥 Kolleksiyalarda : {n} ta"
    )
    tugma = InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ Ha", callback_data=f"oc:ha:{p['_id']}"),
        InlineKeyboardButton("❌ Yo'q", callback_data="oc:yoq"),
    ]])
    await xabar.reply_photo(
        p["file_id"], caption=matn, parse_mode="HTML", reply_markup=tugma
    )


async def ochirish_tugma(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if q.from_user.id != _admin_id:
        await q.answer("Faqat admin", show_alert=True)
        return
    qism = q.data.split(":")
    if qism[1] == "yoq":
        await yangila(q, "❌ Bekor qilindi")
        await q.answer()
        return
    pid = ObjectId(qism[2])
    p = await _baza["characters"].find_one({"_id": pid})
    if not p:
        await yangila(q, "❌ Waifu topilmadi (allaqachon o'chirilgan)")
        await q.answer()
        return
    k = await _baza["collection"].delete_many({"char_id": pid})
    await _baza["spawns"].delete_many({"char_id": pid})
    await _baza["characters"].delete_one({"_id": pid})
    await yangila(
        q,
        f"🗑 O'chirildi : {p.get('raqam', '?')} {p['name']}\n"
        f"👥 Kolleksiyalardan olib tashlandi : {k.deleted_count} ta",
    )
    await q.answer("🗑")


# ---------- /tahrirlash ----------
def _tahrir_matni(p):
    k = str(p["rarity"]).lower()
    belgi = "🎪 <b>Event</b>" if k == "special" else "🏷️ <b>Kategoriya</b>"
    return (
        "✏️ <b>Tahrirlash</b> (tugmani bosing)\n\n"
        f"🔢 <b>Raqam</b> : {p.get('raqam', '?')}\n"
        f"🗽 <b>Ismi</b> : {html.escape(str(p['name']))}\n"
        f"👀 <b>Manba</b> : {html.escape(str(p['anime']))}\n"
        f"💎 <b>Hozirgi daraja</b> : {_nodirlik.get(k, (k,))[0]}"
        + (
            f"\n{belgi} : {html.escape(str(p['event']))}"
            if p.get("event") and k in ("special", "extra") else ""
        )
    )


def _daraja_tugmalari(p):
    joriy = str(p["rarity"]).lower()
    qatorlar = [[
        InlineKeyboardButton("✏️ Ismi", callback_data=f"tahr:{p['_id']}:ism"),
        InlineKeyboardButton("👀 Manba", callback_data=f"tahr:{p['_id']}:manba"),
    ]]
    if joriy in ("special", "extra"):
        nom = "Kategoriya" if joriy == "extra" else "Event"
        qatorlar.append([InlineKeyboardButton(
            f"🎪 {nom}" if joriy == "special" else f"🏷️ {nom}",
            callback_data=f"tahr:{p['_id']}:event",
        )])
    qator = []
    for k, (nom, _) in _nodirlik.items():
        belgi = "✅ " if k == joriy else ""
        qator.append(InlineKeyboardButton(
            belgi + nom, callback_data=f"tahr:{p['_id']}:{k}"
        ))
        if len(qator) == 2:
            qatorlar.append(qator)
            qator = []
    if qator:
        qatorlar.append(qator)
    qatorlar.append([InlineKeyboardButton("❌ Yopish", callback_data="tahr:x")])
    return InlineKeyboardMarkup(qatorlar)


_MAYDON_NOMI = {
    "ism": "yangi ISM",
    "manba": "yangi MANBA",
    "event": "yangi EVENT yoki CATEGORY nomi",
    "colevent": "EVENT nomi (Collector bo'ladi)",
}
SAHIFA_HAJMI = 8


def _harf(nom):
    # Nomning bosh harfi (raqam bilan boshlansa #)
    for belgi in str(nom).strip():
        if belgi.isalnum():
            return "#" if belgi.isdigit() else belgi.upper()
    return "#"


def _harf_tugmalari(nomlar, prefiks, holat):
    """Bosh harflar tugmalari (5 tadan qator) : [(matn, callback_data)]"""
    sanoq = {}
    for nom in nomlar:
        h = _harf(nom)
        sanoq[h] = sanoq.get(h, 0) + 1
    holat["harflar"] = sorted(sanoq)
    qatorlar, qator = [], []
    for k, h in enumerate(holat["harflar"]):
        qator.append(InlineKeyboardButton(f"{h} {sanoq[h]}", callback_data=f"{prefiks}:h:{k}"))
        if len(qator) == 5:
            qatorlar.append(qator)
            qator = []
    if qator:
        qatorlar.append(qator)
    return qatorlar


def _manba_tugmalari(holat, sahifa):
    """Manba tanlash : /yuklash ustasidagi kabi (harflar 6 tadan, keyin har qatorda bitta manba)"""
    el = holat["items"]
    harf = holat.get("harf")
    qatorlar = []
    if harf is None:
        harflar = sorted({n[0].upper() for n in el})
        holat["harflar"] = harflar
        tug = [InlineKeyboardButton(h, callback_data=f"tahl:h:{k}") for k, h in enumerate(harflar)]
        qatorlar += [tug[i:i + 6] for i in range(0, len(tug), 6)]
        qatorlar.append([InlineKeyboardButton("✍️ Yangi manba", callback_data="tahl:y")])
    else:
        idx = [i for i, nom in enumerate(el) if nom[0].upper() == harf]
        jami = max((len(idx) + SAHIFA_HAJMI - 1) // SAHIFA_HAJMI, 1)
        sahifa = min(max(sahifa, 0), jami - 1)
        for i in idx[sahifa * SAHIFA_HAJMI:(sahifa + 1) * SAHIFA_HAJMI]:
            qatorlar.append([InlineKeyboardButton(el[i][:40], callback_data=f"tahl:s:{i}")])
        if jami > 1:
            qatorlar.append([
                InlineKeyboardButton("⬅️", callback_data=f"tahl:p:{max(sahifa - 1, 0)}"),
                InlineKeyboardButton(f"{sahifa + 1}/{jami}", callback_data="tahl:n"),
                InlineKeyboardButton("➡️", callback_data=f"tahl:p:{min(sahifa + 1, jami - 1)}"),
            ])
        qatorlar.append([
            InlineKeyboardButton("⬅️ Harflar", callback_data="tahl:h:-1"),
            InlineKeyboardButton("✍️ Yangi", callback_data="tahl:y"),
        ])
    qatorlar.append([InlineKeyboardButton("↩️ Orqaga", callback_data="tahl:o")])
    return InlineKeyboardMarkup(qatorlar)


def _manba_sarlavha(holat):
    harf = holat.get("harf")
    if harf is None:
        return "👀 <b>Manbaning bosh harfini tanlang</b> yoki yangisini yozing:"
    return f"👀 <b>{html.escape(harf)}</b> harfidagi manbalar:"


def _tanlov_tugmalari(holat, sahifa):
    """Mavjud manba / event nomlari : 8 tadan ko'p bo'lsa avval bosh harf, keyin sahifalab"""
    if holat["tur"] == "manba":
        return _manba_tugmalari(holat, sahifa)
    # Event / kategoriya : /yuklash ustasidagi kabi (2 tadan qatorda, hammasi bir ekranda)
    el = holat["items"]
    tug = [InlineKeyboardButton(str(n)[:28], callback_data=f"tahl:s:{i}") for i, n in enumerate(el)]
    qatorlar = [tug[i:i + 2] for i in range(0, len(tug), 2)]
    kat = holat.get("kat")
    qatorlar.append([InlineKeyboardButton(
        "✍️ Yangi kategoriya" if kat else "✍️ Yangi event", callback_data="tahl:y")])
    if kat and holat["tur"] == "event":
        qatorlar.append([InlineKeyboardButton("➖ Kategoriyasiz", callback_data="tahl:k")])
    qatorlar.append([InlineKeyboardButton("↩️ Orqaga", callback_data="tahl:o")])
    return InlineKeyboardMarkup(qatorlar)


async def _tanlov_korsat(q, context, p, tur):
    """tur: manba | event | colevent"""
    ch = _baza["characters"]
    if tur == "manba":
        qiymatlar = await ch.distinct("anime")
        sarlavha = "👀 <b>Manbani tanlang</b> yoki yangisini yozing:"
    else:
        daraja = "special" if tur == "colevent" or str(p["rarity"]).lower() == "special" else "extra"
        qiymatlar = await ch.distinct("event", {"rarity": daraja})
        sarlavha = (
            "🎪 <b>Eventni tanlang</b> yoki yangisini yozing:" if daraja == "special"
            else "🏷️ <b>Kategoriyani tanlang</b> yoki yangisini yozing:"
        )
    if tur == "manba":
        # Bo'sh joy va harf farqi bo'yicha bir xillari birlashtiriladi (yuklash ustasidagi kabi)
        d = {}
        for x in qiymatlar:
            nom = " ".join(str(x or "").split())
            if nom:
                d.setdefault(manba_kalit(nom), nom)
        items = sorted(d.values(), key=lambda x: x.lower())
        sarlavha = _manba_sarlavha({"harf": None})
    else:
        items = sorted({str(x) for x in qiymatlar if x}, key=lambda x: x.lower())
    holat = {"pid": p["_id"], "tur": tur, "items": items, "harf": None,
             "kat": tur != "manba" and daraja == "extra",
             "chat": q.message.chat_id, "msg": q.message.message_id}
    context.application.bot_data.setdefault("tr_list", {})[q.from_user.id] = holat
    await q.edit_message_caption(
        caption=sarlavha, parse_mode="HTML",
        reply_markup=_tanlov_tugmalari(holat, 0),
    )


async def daraja_tugma(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if q.from_user.id != _admin_id:
        await q.answer("Faqat admin", show_alert=True)
        return
    kutish = context.application.bot_data.setdefault("tahrir", {})
    qism = q.data.split(":")
    if qism[1] in ("x", "c"):
        kutish.pop(q.from_user.id, None)
        await q.message.delete()
        await q.answer("Bekor qilindi" if qism[1] == "c" else None)
        return
    kutish.pop(q.from_user.id, None)
    p = await _baza["characters"].find_one({"_id": ObjectId(qism[1])})
    amal = qism[2]
    if not p or (amal not in _nodirlik and amal not in ("ism", "manba", "event", "ort")):
        await q.answer("Waifu topilmadi", show_alert=True)
        return
    joriy = str(p["rarity"]).lower()
    if amal == "ort":
        await q.edit_message_caption(
            caption=_tahrir_matni(p), parse_mode="HTML", reply_markup=_daraja_tugmalari(p),
        )
        await q.answer()
        return
    if amal == "manba":
        await _tanlov_korsat(q, context, p, "manba")
        await q.answer()
        return
    if amal == "event":
        await _tanlov_korsat(q, context, p, "event")
        await q.answer()
        return
    if amal == "special" and joriy != "special" and not p.get("event"):
        # Collector bo'lish uchun event kerak : mavjud eventlardan tanlanadi
        await _tanlov_korsat(q, context, p, "colevent")
        await q.answer()
        return
    if amal == "ism":
        kutish[q.from_user.id] = {
            "pid": p["_id"], "maydon": amal,
            "chat": q.message.chat_id, "msg": q.message.message_id,
        }
        await q.message.reply_text(
            f"✍️ {_MAYDON_NOMI[amal]} ni yozing:",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("↩️ Bekor", callback_data="tahr:c")]]
            ),
        )
        await q.answer()
        return
    # Daraja o'zgartirish
    yangi = {"rarity": amal}
    ochir = {}
    if joriy == "special" and amal != "special":
        ochir["event"] = ""  # Collector emas : event nomi qolmasin
    ish = {"$set": yangi}
    if ochir:
        ish["$unset"] = ochir
    await _baza["characters"].update_one({"_id": p["_id"]}, ish)
    p["rarity"] = amal
    for kalit in ochir:
        p.pop(kalit, None)
    await q.edit_message_caption(
        caption=_tahrir_matni(p), parse_mode="HTML",
        reply_markup=_daraja_tugmalari(p),
    )
    await q.answer("✅ " + _nodirlik[amal][0])


async def tanlov_tugma(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Mavjud manba/event ro'yxatidan tanlash (tahl: tugmalari)
    q = update.callback_query
    if q.from_user.id != _admin_id:
        await q.answer("Faqat admin", show_alert=True)
        return
    holat = context.application.bot_data.setdefault("tr_list", {}).get(q.from_user.id)
    qism = q.data.split(":")
    if not holat:
        await q.answer("Eskirgan, /tahrirlash ni qaytadan yozing", show_alert=True)
        return
    ch = _baza["characters"]
    p = await ch.find_one({"_id": holat["pid"]})
    if not p:
        await q.answer("Waifu topilmadi", show_alert=True)
        return
    amal = qism[1]
    if amal == "n":
        await q.answer()
        return
    if amal == "p":
        await q.edit_message_reply_markup(_tanlov_tugmalari(holat, int(qism[2])))
        await q.answer()
        return
    if amal == "h":
        # Bosh harf tanlandi (-1 : harflar ro'yxatiga qaytish)
        k = int(qism[2])
        if k < 0 or k >= len(holat.get("harflar", [])):
            holat["harf"] = None
        else:
            holat["harf"] = holat["harflar"][k]
        if holat["tur"] == "manba":
            await q.edit_message_caption(
                caption=_manba_sarlavha(holat), parse_mode="HTML",
                reply_markup=_tanlov_tugmalari(holat, 0),
            )
        else:
            await q.edit_message_reply_markup(_tanlov_tugmalari(holat, 0))
        await q.answer()
        return
    if amal == "k":
        await ch.update_one({"_id": p["_id"]}, {"$unset": {"event": ""}})
        p = await ch.find_one({"_id": p["_id"]})
        context.application.bot_data["tr_list"].pop(q.from_user.id, None)
        await q.edit_message_caption(
            caption=_tahrir_matni(p), parse_mode="HTML", reply_markup=_daraja_tugmalari(p),
        )
        await q.answer("✅ Kategoriyasiz")
        return
    if amal == "o":
        context.application.bot_data["tr_list"].pop(q.from_user.id, None)
        await q.edit_message_caption(
            caption=_tahrir_matni(p), parse_mode="HTML", reply_markup=_daraja_tugmalari(p),
        )
        await q.answer()
        return
    if amal == "y":
        # Yangi nom yozish
        maydon = {"manba": "manba", "event": "event", "colevent": "colevent"}[holat["tur"]]
        context.application.bot_data.setdefault("tahrir", {})[q.from_user.id] = {
            "pid": p["_id"], "maydon": maydon, "chat": holat["chat"], "msg": holat["msg"],
        }
        context.application.bot_data["tr_list"].pop(q.from_user.id, None)
        await q.message.reply_text(
            f"✍️ {_MAYDON_NOMI[maydon]} ni yozing:",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("↩️ Bekor", callback_data="tahr:c")]]
            ),
        )
        await q.answer()
        return
    # amal == "s": ro'yxatdan tanlandi
    try:
        nom = holat["items"][int(qism[2])]
    except (ValueError, IndexError):
        await q.answer("Ro'yxat eskirgan", show_alert=True)
        return
    ish = {"manba": {"anime": nom}, "event": {"event": nom},
           "colevent": {"event": nom, "rarity": "special"}}[holat["tur"]]
    await ch.update_one({"_id": p["_id"]}, {"$set": ish})
    p = await ch.find_one({"_id": p["_id"]})
    context.application.bot_data["tr_list"].pop(q.from_user.id, None)
    await q.edit_message_caption(
        caption=_tahrir_matni(p), parse_mode="HTML", reply_markup=_daraja_tugmalari(p),
    )
    await q.answer("✅ Saqlandi")


async def tahrir_matn(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Admin tugma bosgach yozgan yangi qiymatni qabul qiladi (boshqa xabarlarga tegmaydi)
    f = update.effective_user
    kutish = context.application.bot_data.get("tahrir", {})
    holat = kutish.get(f.id) if f else None
    if not holat or update.effective_chat.type != "private":
        return
    qiymat = " ".join((update.message.text or "").split())
    if not qiymat or len(qiymat) > 80:
        await update.message.reply_text("❌ 1-80 belgi yozing")
        raise ApplicationHandlerStop
    kutish.pop(f.id, None)
    maydon = holat["maydon"]
    ch = _baza["characters"]
    if maydon == "evqayta":
        # /eventlar : butun event/kategoriya nomini o'zgartirish (faqat shu daraja va shu nom)
        r = await ch.update_many(
            {"event": holat["eski"], "rarity": holat["daraja"]}, {"$set": {"event": qiymat}}
        )
        if holat["daraja"] == "special":
            d = await _baza["sozlamalar"].find_one({"_id": "event"})
            if d and (d.get("nom") or "").casefold() == holat["eski"].casefold():
                await _baza["sozlamalar"].update_one({"_id": "event"}, {"$set": {"nom": qiymat}})
        await update.message.reply_text(
            f"✅ <b>{html.escape(holat['eski'])}</b> ➡️ <b>{html.escape(qiymat)}</b>\n"
            f"{getattr(r, 'modified_count', 0)} ta waifuda o'zgardi",
            parse_mode="HTML",
        )
        try:
            await context.bot.delete_message(holat["chat"], holat["msg"])
        except Exception:
            pass
        await eventlar(update, context)
        raise ApplicationHandlerStop
    elif maydon == "nmqayta":
        # /nomlar : butun manba / event / kategoriya nomini o'zgartirish
        tur, eski = holat["tur"], holat["eski"]
        if qiymat == eski:
            await update.message.reply_text("ℹ️ Nom o'zgarmadi")
        else:
            if tur == "b":
                r = await ch.update_many({"anime": eski}, {"$set": {"anime": qiymat}})
            else:
                daraja = "special" if tur == "s" else "extra"
                r = await ch.update_many(
                    {"event": eski, "rarity": daraja}, {"$set": {"event": qiymat}}
                )
                if daraja == "special":
                    d = await _baza["sozlamalar"].find_one({"_id": "event"})
                    if d and (d.get("nom") or "").casefold() == eski.casefold():
                        await _baza["sozlamalar"].update_one({"_id": "event"}, {"$set": {"nom": qiymat}})
            await update.message.reply_text(
                f"✅ <b>{html.escape(eski)}</b> ➡️ <b>{html.escape(qiymat)}</b>\n"
                f"{getattr(r, 'modified_count', 0)} ta waifuda o'zgardi",
                parse_mode="HTML",
            )
        try:
            await context.bot.delete_message(holat["chat"], holat["msg"])
        except Exception:
            pass
        await _nm_yubor(context, update.effective_chat.id, f.id, tur)
        raise ApplicationHandlerStop
    else:
        yangi = {
            "ism": {"name": qiymat}, "manba": {"anime": qiymat},
            "event": {"event": qiymat},
            "colevent": {"event": qiymat, "rarity": "special"},
        }[maydon]
        await ch.update_one({"_id": holat["pid"]}, {"$set": yangi})
        await update.message.reply_text("✅ Saqlandi")
    p = await ch.find_one({"_id": holat["pid"]})
    try:
        await context.bot.edit_message_caption(
            chat_id=holat["chat"], message_id=holat["msg"],
            caption=_tahrir_matni(p), parse_mode="HTML",
            reply_markup=_daraja_tugmalari(p),
        )
    except Exception:
        pass
    raise ApplicationHandlerStop


async def tahrirlash(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not admin_mi(update) or not shaxsiy_mi(update):
        return
    xabar = update.message
    matn = re.sub(r"^/\w+(@\w+)?", "", xabar.text or "").strip()
    qismlar = [q.strip() for q in matn.split("|")]
    if len(qismlar) == 1 and qismlar[0]:
        # Faqat raqam/ism : tugmali tahrirlash
        p = await personaj_top(qismlar[0])
        if not p:
            await xabar.reply_text("🔍 Bunday waifu topilmadi")
            return
        await xabar.reply_photo(
            p["file_id"], caption=_tahrir_matni(p), parse_mode="HTML",
            reply_markup=_daraja_tugmalari(p),
        )
        return
    if len(qismlar) != 4:
        await xabar.reply_text(
            "✏️ Tahrirlash :\n"
            "<code>/tahrirlash 4821</code> — tugmalar bilan (ism, manba, daraja, event/kategoriya)\n\n"
            "Yoki bir qatorda:\n"
            "<code>/tahrirlash 4821 | Ism | Manba | Daraja</code>\n"
            "O'zgarmasin desangiz - yozing, masalan:\n"
            "<code>/tahrirlash 4821 | - | - | Mega</code>",
            parse_mode="HTML",
        )
        return
    kim, ism, manba, nodirlik = qismlar
    p = await personaj_top(kim)
    if not p:
        await xabar.reply_text("🔍 Bunday waifu topilmadi")
        return
    yangi = {}
    if ism and ism != "-":
        yangi["name"] = ism
    if manba and manba != "-":
        yangi["anime"] = manba
    if nodirlik and nodirlik != "-":
        k = _kalit(nodirlik)
        if not k:
            await xabar.reply_text(
                "❌ Daraja : Elita, Super, Mega, Ultra, Extra, Collector yoki Max"
            )
            return
        yangi["rarity"] = k
    if not yangi:
        await xabar.reply_text("ℹ️ Hech narsa o'zgartirilmadi")
        return
    ish = {"$set": yangi}
    if str(p["rarity"]).lower() == "special" and yangi.get("rarity", "special") != "special":
        ish["$unset"] = {"event": ""}  # Collector emas : event nomi qolmasin
    await _baza["characters"].update_one({"_id": p["_id"]}, ish)
    p = await _baza["characters"].find_one({"_id": p["_id"]})
    await xabar.reply_text(
        "✅ Yangilandi\n\n" + _tahrir_matni(p).split("\n\n", 1)[1],
        parse_mode="HTML",
    )


# ---------- /eventlar : event va kategoriyalar ro'yxati va nomini o'zgartirish ----------
EV_SAHIFA = 8
EV_WAIFU_SAHIFA = 15


async def _ev_yigish():
    """[(daraja, nom, soni)] : eventlar (Collector) va kategoriyalar (Extra)"""
    qator = []
    for daraja in ("special", "extra"):
        kursor = await _baza["characters"].aggregate([
            {"$match": {"rarity": daraja, "event": {"$nin": [None, ""]}}},
            {"$group": {"_id": "$event", "n": {"$sum": 1}}},
        ])
        elementlar = [(d["_id"], d["n"]) async for d in kursor]
        for nom, n in sorted(elementlar, key=lambda x: str(x[0]).lower()):
            qator.append((daraja, str(nom), n))
    return qator


def _ev_belgi(daraja):
    return "🎪" if daraja == "special" else "🏷️"


async def _ev_royxat_matni(context, uid, sahifa):
    items = await _ev_yigish()
    context.application.bot_data.setdefault("ev_list", {})[uid] = items
    if not items:
        return "📭 Hali event yoki kategoriya yo'q", None
    jami = max((len(items) + EV_SAHIFA - 1) // EV_SAHIFA, 1)
    sahifa = min(max(sahifa, 0), jami - 1)
    qism = items[sahifa * EV_SAHIFA:(sahifa + 1) * EV_SAHIFA]
    matn = ["🗂 <b>Event va kategoriyalar</b>\n"]
    for daraja, sarlavha in (("special", "🎪 <b>Eventlar</b> (Collector)"), ("extra", "🏷️ <b>Kategoriyalar</b> (Extra)")):
        qatorlar = [
            f"• {html.escape(nom)} — {n} ta" for d, nom, n in items if d == daraja
        ]
        if qatorlar:
            matn.append(sarlavha + "\n" + "\n".join(qatorlar) + "\n")
    matn.append("Tanlang : ichidagi waifular ko'rinadi va nomini o'zgartirish mumkin.")
    qatorlar, juft = [], []
    for i, (daraja, nom, n) in enumerate(items):
        if not (sahifa * EV_SAHIFA <= i < (sahifa + 1) * EV_SAHIFA):
            continue
        juft.append(InlineKeyboardButton(
            f"{_ev_belgi(daraja)} {nom[:22]}", callback_data=f"evl:o:{i}:0"
        ))
        if len(juft) == 2:
            qatorlar.append(juft); juft = []
    if juft:
        qatorlar.append(juft)
    if jami > 1:
        qatorlar.append([
            InlineKeyboardButton("⬅️", callback_data=f"evl:l:{max(sahifa - 1, 0)}"),
            InlineKeyboardButton(f"{sahifa + 1}/{jami}", callback_data="evl:n"),
            InlineKeyboardButton("➡️", callback_data=f"evl:l:{min(sahifa + 1, jami - 1)}"),
        ])
    qatorlar.append([InlineKeyboardButton("❌ Yopish", callback_data="evl:x")])
    return "\n".join(matn), InlineKeyboardMarkup(qatorlar)


async def _ev_batafsil(context, uid, i, sahifa):
    items = context.application.bot_data.get("ev_list", {}).get(uid)
    if not items or i >= len(items):
        return None, None
    daraja, nom, n = items[i]
    waifular = [
        d async for d in _baza["characters"].find({"rarity": daraja, "event": nom}).sort("raqam", 1)
    ]
    jami = max((len(waifular) + EV_WAIFU_SAHIFA - 1) // EV_WAIFU_SAHIFA, 1)
    sahifa = min(max(sahifa, 0), jami - 1)
    qism = waifular[sahifa * EV_WAIFU_SAHIFA:(sahifa + 1) * EV_WAIFU_SAHIFA]
    tur = "Event" if daraja == "special" else "Kategoriya"
    matn = (
        f"{_ev_belgi(daraja)} <b>{tur}</b> : {html.escape(nom)}\n"
        f"👥 Waifular : {len(waifular)} ta"
        + (f" • sahifa {sahifa + 1}/{jami}" if jami > 1 else "")
        + "\n\n"
        + "\n".join(
            f"• {html.escape(str(d['name']))} — <code>{d.get('raqam', '?')}</code>"
            for d in qism
        )
    )
    qatorlar = [[InlineKeyboardButton(f"✏️ {tur} nomini o'zgartirish", callback_data=f"evl:r:{i}")]]
    if jami > 1:
        qatorlar.append([
            InlineKeyboardButton("⬅️", callback_data=f"evl:o:{i}:{max(sahifa - 1, 0)}"),
            InlineKeyboardButton(f"{sahifa + 1}/{jami}", callback_data="evl:n"),
            InlineKeyboardButton("➡️", callback_data=f"evl:o:{i}:{min(sahifa + 1, jami - 1)}"),
        ])
    qatorlar.append([InlineKeyboardButton("↩️ Ro'yxatga", callback_data="evl:l:0")])
    return matn, InlineKeyboardMarkup(qatorlar)


async def eventlar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not admin_mi(update) or not shaxsiy_mi(update):
        return
    matn, tugma = await _ev_royxat_matni(context, update.effective_user.id, 0)
    await context.bot.send_message(
        update.effective_chat.id, matn, parse_mode="HTML", reply_markup=tugma
    )


async def eventlar_tugma(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if q.from_user.id != _admin_id:
        await q.answer("Faqat admin", show_alert=True)
        return
    qism = q.data.split(":")
    amal = qism[1]
    uid = q.from_user.id
    if amal == "n":
        await q.answer()
        return
    if amal == "x":
        await q.message.delete()
        await q.answer()
        return
    if amal == "l":
        matn, tugma = await _ev_royxat_matni(context, uid, int(qism[2]))
        await q.edit_message_text(matn, parse_mode="HTML", reply_markup=tugma)
        await q.answer()
        return
    items = context.application.bot_data.get("ev_list", {}).get(uid)
    try:
        i = int(qism[2])
        daraja, nom, _ = items[i]
    except (TypeError, ValueError, IndexError):
        await q.answer("Ro'yxat eskirgan, /eventlar ni qaytadan yozing", show_alert=True)
        return
    if amal == "o":
        matn, tugma = await _ev_batafsil(context, uid, i, int(qism[3]))
        await q.edit_message_text(matn, parse_mode="HTML", reply_markup=tugma)
        await q.answer()
        return
    if amal == "r":
        context.application.bot_data.setdefault("tahrir", {})[uid] = {
            "maydon": "evqayta", "daraja": daraja, "eski": nom,
            "chat": q.message.chat_id, "msg": q.message.message_id,
        }
        tur = "EVENT" if daraja == "special" else "KATEGORIYA"
        await q.message.reply_text(
            f"✍️ <b>{html.escape(nom)}</b> uchun yangi {tur} nomini yozing.\n"
            "Faqat shu nomli waifular o'zgaradi, boshqa event/kategoriyalarga tegmaydi.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("↩️ Bekor", callback_data="tahr:c")]]
            ),
        )
        await q.answer()



# ---------- /nomlar : manba, event, kategoriya nomlarini boshqarish ----------
NM_TUR = {
    "b": ("👀", "Manbalar", "MANBA"),
    "s": ("🎪", "Eventlar", "EVENT"),
    "x": ("🏷️", "Kategoriyalar", "KATEGORIYA"),
}
NM_WAIFU_SAHIFA = 15


def _nm_filtr(tur, nom):
    if tur == "b":
        return {"anime": nom}
    return {"rarity": "special" if tur == "s" else "extra", "event": nom}


async def _nm_yigish(tur):
    """[(nom, waifular soni)] harf tartibida"""
    if tur == "b":
        shart, maydon = {"anime": {"$nin": [None, ""]}}, "$anime"
    else:
        shart = {"rarity": "special" if tur == "s" else "extra", "event": {"$nin": [None, ""]}}
        maydon = "$event"
    kursor = await _baza["characters"].aggregate([
        {"$match": shart}, {"$group": {"_id": maydon, "n": {"$sum": 1}}},
    ])
    items = [(str(d["_id"]), d["n"]) async for d in kursor]
    return sorted(items, key=lambda x: x[0].lower())


def _nm_menyu():
    return (
        "🗂 <b>Nomlarni boshqarish</b>\n\nQaysi birini tahrirlaysiz ?",
        InlineKeyboardMarkup([
            [InlineKeyboardButton("👀 Manbalar", callback_data="nm:m:b")],
            [InlineKeyboardButton("🎪 Eventlar", callback_data="nm:m:s"),
             InlineKeyboardButton("🏷️ Kategoriyalar", callback_data="nm:m:x")],
            [InlineKeyboardButton("❌ Yopish", callback_data="nm:x")],
        ]),
    )


def _nm_royxat(h):
    belgi, jam, tek = NM_TUR[h["tur"]]
    items = h["items"]
    nomlar = [nom for nom, _ in items]
    orqaga = [InlineKeyboardButton("↩️ Orqaga", callback_data="nm:t"),
              InlineKeyboardButton("❌ Yopish", callback_data="nm:x")]
    if not items:
        return f"📭 {jam} yo'q", InlineKeyboardMarkup([orqaga])
    harf = h.get("harf")
    qatorlar = []
    if harf is None and len(items) > SAHIFA_HAJMI:
        matn = f"{belgi} <b>{jam}</b> : {len(items)} ta\n\n🔤 Bosh harfni tanlang :"
        qatorlar += _harf_tugmalari(nomlar, "nm", h)
    else:
        idx = [i for i, nom in enumerate(nomlar) if harf is None or _harf(nom) == harf]
        jami = max((len(idx) + SAHIFA_HAJMI - 1) // SAHIFA_HAJMI, 1)
        sahifa = min(max(h.get("sahifa", 0), 0), jami - 1)
        h["sahifa"] = sahifa
        matn = (
            f"{belgi} <b>{jam}</b>"
            + (f" • <b>{html.escape(harf)}</b>" if harf else "")
            + f" : {len(idx)} ta"
            + (f" • sahifa {sahifa + 1}/{jami}" if jami > 1 else "")
            + "\n\nTanlang : ichidagi waifular ko'rinadi va nomini o'zgartirish mumkin."
        )
        qator = []
        for i in idx[sahifa * SAHIFA_HAJMI:(sahifa + 1) * SAHIFA_HAJMI]:
            qator.append(InlineKeyboardButton(
                f"{items[i][0][:20]} ({items[i][1]})", callback_data=f"nm:o:{i}:0"))
            if len(qator) == 2:
                qatorlar.append(qator)
                qator = []
        if qator:
            qatorlar.append(qator)
        if jami > 1:
            qatorlar.append([
                InlineKeyboardButton("⬅️", callback_data=f"nm:p:{max(sahifa - 1, 0)}"),
                InlineKeyboardButton(f"{sahifa + 1}/{jami}", callback_data="nm:n"),
                InlineKeyboardButton("➡️", callback_data=f"nm:p:{min(sahifa + 1, jami - 1)}"),
            ])
        if harf is not None:
            qatorlar.append([InlineKeyboardButton("🔤 Harflar", callback_data="nm:h:-1")])
    qatorlar.append(orqaga)
    return matn, InlineKeyboardMarkup(qatorlar)


async def _nm_batafsil(h, i, wp):
    nom, _ = h["items"][i]
    belgi, jam, tek = NM_TUR[h["tur"]]
    waifular = [d async for d in _baza["characters"].find(_nm_filtr(h["tur"], nom)).sort("raqam", 1)]
    jami = max((len(waifular) + NM_WAIFU_SAHIFA - 1) // NM_WAIFU_SAHIFA, 1)
    wp = min(max(wp, 0), jami - 1)
    qism = waifular[wp * NM_WAIFU_SAHIFA:(wp + 1) * NM_WAIFU_SAHIFA]
    matn = (
        f"{belgi} <b>{tek.capitalize()}</b> : {html.escape(nom)}\n"
        f"👥 Waifular : {len(waifular)} ta"
        + (f" • sahifa {wp + 1}/{jami}" if jami > 1 else "")
        + "\n\n"
        + "\n".join(
            f"• {html.escape(str(d['name']))} — <code>{d.get('raqam', '?')}</code>" for d in qism
        )
    )
    qatorlar = [[InlineKeyboardButton(f"✏️ {tek.capitalize()} nomini o'zgartirish", callback_data=f"nm:r:{i}")]]
    if jami > 1:
        qatorlar.append([
            InlineKeyboardButton("⬅️", callback_data=f"nm:o:{i}:{max(wp - 1, 0)}"),
            InlineKeyboardButton(f"{wp + 1}/{jami}", callback_data="nm:n"),
            InlineKeyboardButton("➡️", callback_data=f"nm:o:{i}:{min(wp + 1, jami - 1)}"),
        ])
    qatorlar.append([InlineKeyboardButton("↩️ Ro'yxatga", callback_data=f"nm:p:{h.get('sahifa', 0)}")])
    return matn, InlineKeyboardMarkup(qatorlar)


async def _nm_yubor(context, chat_id, uid, tur):
    h = {"tur": tur, "items": await _nm_yigish(tur), "harf": None, "sahifa": 0}
    context.application.bot_data.setdefault("nm", {})[uid] = h
    matn, tugma = _nm_royxat(h)
    await context.bot.send_message(chat_id, matn, parse_mode="HTML", reply_markup=tugma)


async def nomlar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not admin_mi(update) or not shaxsiy_mi(update):
        return
    matn, tugma = _nm_menyu()
    await update.message.reply_text(matn, parse_mode="HTML", reply_markup=tugma)


async def manbalar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not admin_mi(update) or not shaxsiy_mi(update):
        return
    await _nm_yubor(context, update.effective_chat.id, update.effective_user.id, "b")


async def nomlar_tugma(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if q.from_user.id != _admin_id:
        await q.answer("Faqat admin", show_alert=True)
        return
    uid = q.from_user.id
    qism = q.data.split(":")
    amal = qism[1]
    if amal == "n":
        await q.answer()
        return
    if amal == "x":
        await q.message.delete()
        await q.answer()
        return
    if amal == "t":
        matn, tugma = _nm_menyu()
        await q.edit_message_text(matn, parse_mode="HTML", reply_markup=tugma)
        await q.answer()
        return
    if amal == "m":
        tur = qism[2]
        if tur not in NM_TUR:
            await q.answer()
            return
        h = {"tur": tur, "items": await _nm_yigish(tur), "harf": None, "sahifa": 0}
        context.application.bot_data.setdefault("nm", {})[uid] = h
        matn, tugma = _nm_royxat(h)
        await q.edit_message_text(matn, parse_mode="HTML", reply_markup=tugma)
        await q.answer()
        return
    h = context.application.bot_data.get("nm", {}).get(uid)
    if not h:
        await q.answer("Eskirgan, /nomlar ni qaytadan yozing", show_alert=True)
        return
    if amal == "h":
        k = int(qism[2])
        h["harf"] = h["harflar"][k] if 0 <= k < len(h.get("harflar", [])) else None
        h["sahifa"] = 0
    elif amal == "p":
        h["sahifa"] = int(qism[2])
    if amal in ("h", "p"):
        matn, tugma = _nm_royxat(h)
        await q.edit_message_text(matn, parse_mode="HTML", reply_markup=tugma)
        await q.answer()
        return
    try:
        i = int(qism[2])
        nom, _ = h["items"][i]
    except (ValueError, IndexError):
        await q.answer("Ro'yxat eskirgan, /nomlar ni qaytadan yozing", show_alert=True)
        return
    if amal == "o":
        matn, tugma = await _nm_batafsil(h, i, int(qism[3]))
        await q.edit_message_text(matn, parse_mode="HTML", reply_markup=tugma)
        await q.answer()
        return
    if amal == "r":
        tek = NM_TUR[h["tur"]][2]
        context.application.bot_data.setdefault("tahrir", {})[uid] = {
            "maydon": "nmqayta", "tur": h["tur"], "eski": nom,
            "chat": q.message.chat_id, "msg": q.message.message_id,
        }
        await q.message.reply_text(
            f"✍️ <b>{html.escape(nom)}</b> uchun yangi {tek} nomini yozing.\n"
            "Faqat shu nomli waifular o'zgaradi. Mavjud boshqa nomni yozsangiz, ular birlashadi.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("↩️ Bekor", callback_data="tahr:c")]]
            ),
        )
        await q.answer()


# ---------- Zaxira va tiklash ----------
async def zaxira_baytlar(baza):
    malumot = {}
    for nom in ZAXIRA_JADVALLAR:
        malumot[nom] = [d async for d in baza[nom].find({})]
    sana = datetime.now(TOSHKENT)
    paket = {
        "versiya": 1,
        "sana": sana.isoformat(),
        "jadvallar": malumot,
    }
    baytlar = json_util.dumps(paket, ensure_ascii=False).encode("utf-8")
    hisob = {n: len(v) for n, v in malumot.items()}
    return baytlar, hisob, sana


async def zaxira(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not admin_mi(update) or not shaxsiy_mi(update):
        return
    baytlar, hisob, sana = await zaxira_baytlar(_baza)
    await update.message.reply_document(
        document=io.BytesIO(baytlar),
        filename=f"zaxira_{sana:%Y-%m-%d_%H%M}.json",
        caption=(
            "💾 Zaxira nusxa\n"
            f"🎴 Waifu : {hisob['characters']}\n"
            f"👥 Foydalanuvchi : {hisob['users']}\n"
            f"🗂 Kolleksiya : {hisob['collection']}"
        ),
    )


async def tiklash(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not admin_mi(update) or not shaxsiy_mi(update):
        return
    xabar = update.message
    hujjat = xabar.document
    if not hujjat and xabar.reply_to_message:
        hujjat = xabar.reply_to_message.document
    if not hujjat:
        await xabar.reply_text(
            "♻️ Tiklash : zaxira faylini yuboring va izohga /tiklash yozing "
            "(yoki faylga javob berib /tiklash yozing)"
        )
        return
    if hujjat.file_size and hujjat.file_size > 15 * 1024 * 1024:
        await xabar.reply_text("❌ Fayl juda katta")
        return
    fayl = await hujjat.get_file()
    baytlar = bytes(await fayl.download_as_bytearray())
    try:
        paket = json_util.loads(baytlar.decode("utf-8"))
        jadvallar = paket["jadvallar"]
        for nom in ZAXIRA_JADVALLAR:
            if nom not in jadvallar:
                raise ValueError(nom)
    except Exception:
        await xabar.reply_text("❌ Bu zaxira fayli emas yoki buzilgan")
        return
    context.bot_data["tiklash"] = jadvallar
    tugma = InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ Tiklansin", callback_data="tz:ha"),
        InlineKeyboardButton("❌ Bekor", callback_data="tz:yoq"),
    ]])
    await xabar.reply_text(
        "♻️ Zaxira fayli o'qildi\n\n"
        f"🎴 Waifu : {len(jadvallar['characters'])}\n"
        f"👥 Foydalanuvchi : {len(jadvallar['users'])}\n"
        f"🗂 Kolleksiya : {len(jadvallar['collection'])}\n"
        f"📅 Sana : {paket.get('sana', '?')[:16]}\n\n"
        "⚠️ Hozirgi ma'lumot o'chib, shu fayl bilan almashtiriladi.\n"
        "Oldin hozirgi holatning zaxirasi sizga yuboriladi.",
        reply_markup=tugma,
    )


async def tiklash_tugma(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if q.from_user.id != _admin_id:
        await q.answer("Faqat admin", show_alert=True)
        return
    if q.data == "tz:yoq":
        context.bot_data.pop("tiklash", None)
        await q.edit_message_text("❌ Tiklash bekor qilindi")
        await q.answer()
        return
    jadvallar = context.bot_data.pop("tiklash", None)
    if not jadvallar:
        await q.edit_message_text(
            "❌ Fayl topilmadi (bot qayta ishga tushgan bo'lishi mumkin). "
            "Faylni qayta yuboring"
        )
        await q.answer()
        return
    # Xavfsizlik uchun hozirgi holatni oldin yuboramiz
    baytlar, hisob, sana = await zaxira_baytlar(_baza)
    await context.bot.send_document(
        q.message.chat_id,
        document=io.BytesIO(baytlar),
        filename=f"oldingi_holat_{sana:%Y-%m-%d_%H%M}.json",
        caption="💾 Tiklashdan oldingi holat (xavfsizlik uchun)",
    )
    for nom in ZAXIRA_JADVALLAR:
        await _baza[nom].delete_many({})
        if jadvallar[nom]:
            await _baza[nom].insert_many(jadvallar[nom], ordered=False)
    await q.edit_message_text(
        "✅ Tiklandi\n\n"
        f"🎴 Waifu : {len(jadvallar['characters'])}\n"
        f"👥 Foydalanuvchi : {len(jadvallar['users'])}\n"
        f"🗂 Kolleksiya : {len(jadvallar['collection'])}"
    )
    await q.answer("✅")


# ---------- main.py ga ulash ----------
def ulash(ilova, baza, admin_id, nodirlik_kaliti, nodirlik):
    global _baza, _admin_id, _kalit, _nodirlik, _ilova
    _ilova = ilova
    _baza = baza
    _admin_id = admin_id
    _kalit = nodirlik_kaliti
    _nodirlik = nodirlik
    ilova.add_handler(CommandHandler("admin", admin_yordam))
    ilova.add_handler(CallbackQueryHandler(admin_tugma, pattern=r"^ad:"))
    ilova.add_handler(CommandHandler("royxat", royxat))
    ilova.add_handler(CommandHandler("statistika", statistika))
    ilova.add_handler(CommandHandler("ochirish", ochirish))
    ilova.add_handler(CommandHandler("tahrirlash", tahrirlash))
    ilova.add_handler(CommandHandler("eventlar", eventlar))
    ilova.add_handler(CommandHandler("nomlar", nomlar))
    ilova.add_handler(CommandHandler("manbalar", manbalar))
    ilova.add_handler(CallbackQueryHandler(nomlar_tugma, pattern=r"^nm:"))
    ilova.add_handler(CallbackQueryHandler(eventlar_tugma, pattern=r"^evl:"))
    ilova.add_handler(CommandHandler("zaxira", zaxira))
    ilova.add_handler(CommandHandler("tiklash", tiklash))
    ilova.add_handler(
        MessageHandler(
            filters.Document.ALL & filters.CaptionRegex(r"^/tiklash"), tiklash
        )
    )
    ilova.add_handler(CallbackQueryHandler(ochirish_tugma, pattern=r"^oc:"))
    ilova.add_handler(CallbackQueryHandler(daraja_tugma, pattern=r"^tahr:"))
    ilova.add_handler(CallbackQueryHandler(tanlov_tugma, pattern=r"^tahl:"))
    ilova.add_handler(
        MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, tahrir_matn),
        group=-11,
    )
    ilova.add_handler(CallbackQueryHandler(tiklash_tugma, pattern=r"^tz:"))
