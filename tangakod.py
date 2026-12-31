"""Tanga beruvchi promo kodlar (bayram, aksiya).

Foydalanuvchi:
  /promo KOD               - kodni kiritib tanga olish (har kod bir odamga bir marta)

Admin (shaxsiy chatda):
  /tangakod KOD TANGA [LIMIT] [KUN]   - kod yaratish
        LIMIT : necha kishi ishlata oladi (0 yoki yozilmasa - cheksiz)
        KUN   : necha kundan keyin tugaydi (yozilmasa - tugamaydi)
  /tangakodlar                        - hamma kodlar (ishlatilgan / limit)
  /tangakod_ochir KOD                 - kodni o'chirish
"""
import html
import re
import time
from datetime import datetime, timedelta, timezone

from telegram.ext import CommandHandler, ContextTypes

TOSHKENT = timezone(timedelta(hours=5))
KOD_FORMAT = re.compile(r"^[A-Z0-9_]{3,20}$")
XATO_LIMIT = 5        # shuncha noto'g'ri urinishdan keyin
XATO_OYNA = 600       # 10 daqiqa ichida
XATO_BLOK = 600       # 10 daqiqa kutish


def ulash(ilova, baza, ADMIN_ID):
    kodlar = baza["tangakod"]
    foydalanuvchilar = baza["users"]
    urinish = {}  # user_id -> [vaqtlar]

    def admin_shaxsiy(update):
        u, c = update.effective_user, update.effective_chat
        return bool(u and u.id == ADMIN_ID and c and c.type == "private")

    def tozala(matn):
        return (matn or "").strip().upper()

    async def promo(update, context: ContextTypes.DEFAULT_TYPE):
        f = update.effective_user
        m = update.effective_message
        if not f or f.is_bot or not m:
            return
        kod = tozala(" ".join(context.args))
        if not kod:
            await m.reply_text("🎁 Promo kod yozing : <code>/promo KOD</code>", parse_mode="HTML")
            return
        hozir = time.time()
        vaqtlar = [t for t in urinish.get(f.id, []) if hozir - t < XATO_OYNA]
        if len(vaqtlar) >= XATO_LIMIT and hozir - vaqtlar[-1] < XATO_BLOK:
            await m.reply_text("⏳ Juda ko'p noto'g'ri urinish. 10 daqiqadan keyin qayta urinib ko'ring.")
            return
        d = await kodlar.find_one({"_id": kod})
        if not d:
            vaqtlar.append(hozir)
            urinish[f.id] = vaqtlar
            await m.reply_text("❌ Bunday promo kod yo'q")
            return
        if d.get("tugaydi") and d["tugaydi"] <= hozir:
            await m.reply_text("⌛ Bu promo kodning muddati tugagan")
            return
        if f.id in d.get("ishlatdi", []):
            await m.reply_text("🎁 Bu kodni allaqachon ishlatgansiz")
            return
        limit = d.get("limit", 0)
        if limit and len(d.get("ishlatdi", [])) >= limit:
            await m.reply_text("😔 Bu promo kodning limiti tugagan")
            return
        shart = {
            "_id": kod,
            "ishlatdi": {"$ne": f.id},
            "$or": [{"tugaydi": None}, {"tugaydi": {"$gt": hozir}}],
        }
        if limit:
            shart["$expr"] = {"$lt": [{"$size": "$ishlatdi"}, "$limit"]}
        r = await kodlar.update_one(shart, {"$push": {"ishlatdi": f.id}})
        if r.modified_count == 0:
            await m.reply_text("😔 Kod endi ishlamaydi (limit tugadi yoki allaqachon ishlatilgan)")
            return
        await foydalanuvchilar.update_one(
            {"_id": f.id},
            {"$set": {"name": f.first_name}, "$inc": {"coins": d["tanga"]}},
            upsert=True,
        )
        u = await foydalanuvchilar.find_one({"_id": f.id}) or {}
        await m.reply_text(
            f"🎉 Promo kod qabul qilindi !\n"
            f"💰 Tanga : +{d['tanga']}\n"
            f"👛 Jami : {u.get('coins', 0)}"
        )

    async def tangakod(update, context: ContextTypes.DEFAULT_TYPE):
        if not admin_shaxsiy(update):
            return
        m = update.message
        a = context.args
        if len(a) < 2:
            await m.reply_text(
                "🎁 <b>Tanga promo kod yaratish</b>\n\n"
                "<code>/tangakod KOD TANGA [LIMIT] [KUN]</code>\n"
                "• KOD : 3-20 ta harf/raqam (masalan YANGIYIL2027)\n"
                "• TANGA : 5 yoki 0 bilan tugasin (masalan 5000)\n"
                "• LIMIT : necha kishi olishi mumkin (0 = cheksiz)\n"
                "• KUN : necha kundan keyin tugaydi (yozilmasa tugamaydi)\n\n"
                "Misol : <code>/tangakod YANGIYIL2027 5000 0 4</code>\n"
                "/tangakodlar — ro'yxat\n"
                "<code>/tangakod_ochir KOD</code> — o'chirish",
                parse_mode="HTML",
            )
            return
        kod = tozala(a[0])
        if not KOD_FORMAT.match(kod):
            await m.reply_text("❌ Kod 3-20 ta lotin harf, raqam yoki _ bo'lsin")
            return
        try:
            tanga = int(a[1])
            limit = int(a[2]) if len(a) > 2 else 0
            kun = float(a[3]) if len(a) > 3 else 0
        except ValueError:
            await m.reply_text("❌ TANGA, LIMIT va KUN raqam bo'lsin")
            return
        if tanga <= 0 or tanga % 5 != 0:
            await m.reply_text("❌ Tanga musbat va 5 yoki 0 bilan tugaydigan bo'lsin (masalan 5000)")
            return
        if limit < 0 or kun < 0:
            await m.reply_text("❌ LIMIT va KUN manfiy bo'lmasin")
            return
        tugaydi = time.time() + kun * 86400 if kun else None
        hujjat = {
            "tanga": tanga, "limit": limit, "ishlatdi": [],
            "tugaydi": tugaydi, "yaratildi": time.time(),
        }
        mavjud = await kodlar.find_one({"_id": kod})
        if mavjud:
            await m.reply_text(
                f"❌ <b>{html.escape(kod)}</b> allaqachon bor. Avval /tangakod_ochir {html.escape(kod)}",
                parse_mode="HTML",
            )
            return
        await kodlar.insert_one({"_id": kod, **hujjat})
        tugash = (
            datetime.fromtimestamp(tugaydi, TOSHKENT).strftime("%d.%m.%Y %H:%M")
            if tugaydi else "tugamaydi"
        )
        await m.reply_text(
            f"✅ Kod yaratildi : <code>{html.escape(kod)}</code>\n"
            f"💰 Tanga : {tanga}\n"
            f"👥 Limit : {limit if limit else 'cheksiz'}\n"
            f"⌛ Muddat : {tugash}\n\n"
            f"Foydalanuvchilar : <code>/promo {html.escape(kod)}</code>",
            parse_mode="HTML",
        )

    async def tangakodlar(update, context):
        if not admin_shaxsiy(update):
            return
        satr = []
        hozir = time.time()
        async for d in kodlar.find({}).sort("yaratildi", -1):
            holat = "⌛" if d.get("tugaydi") and d["tugaydi"] <= hozir else "✅"
            limit = d.get("limit", 0)
            satr.append(
                f"{holat} <code>{html.escape(str(d['_id']))}</code> — {d['tanga']} tanga, "
                f"{len(d.get('ishlatdi', []))}/{limit if limit else '∞'}"
            )
        await update.message.reply_text(
            "🎁 <b>Promo kodlar</b>\n\n" + "\n".join(satr[:50]) if satr else "📭 Hali kod yo'q",
            parse_mode="HTML",
        )

    async def tangakod_ochir(update, context):
        if not admin_shaxsiy(update):
            return
        kod = tozala(" ".join(context.args))
        if not kod:
            await update.message.reply_text("Kodni yozing: /tangakod_ochir KOD")
            return
        r = await kodlar.delete_one({"_id": kod})
        await update.message.reply_text(
            "🗑 O'chirildi" if r.deleted_count else "❌ Bunday kod yo'q"
        )

    ilova.add_handler(CommandHandler("promo", promo))
    ilova.add_handler(CommandHandler("tangakod", tangakod))
    ilova.add_handler(CommandHandler("tangakodlar", tangakodlar))
    ilova.add_handler(CommandHandler("tangakod_ochir", tangakod_ochir))
