"""VIP : admin bergan muddat davomida cheksiz tanga va cheksiz 5x3 slot.
Cheklovlar : do'kondan waifu sotib ola olmaydi, sandiq 3 kunda 1 marta, tanga sovg'a qila olmaydi.
Muddat tugagach tanga VIP berilgan paytdagi miqdorga qaytadi."""
import html
import logging
import re
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from telegram import Update
from telegram.ext import CommandHandler, ContextTypes, TypeHandler

TOSHKENT = ZoneInfo("Asia/Tashkent")
VIP_TANGA = 9999999
SANDIQ_ORALIQ = 3 * 86400  # sandiq : 3 kunda 1 marta

_baza = None
_admin_id = None
_VIP = set()          # faol VIP odamlar (xotirada: har xabarda bazaga bormaslik uchun)
_yuklandi = False


def faol(u):
    """users hujjati bo'yicha : VIP hozir amalda mi"""
    return bool(u) and (u.get("vip_gacha") or 0) > time.time()


async def _yukla(baza):
    global _yuklandi
    if _yuklandi:
        return
    _yuklandi = True
    async for u in baza["users"].find({"vip_gacha": {"$exists": True}}, {"_id": 1}):
        _VIP.add(u["_id"])


async def yangila(baza, uid):
    """VIP odamda tangani 9999999 ga to'ldiradi; muddat tugagan bo'lsa eski miqdorga qaytaradi.
    Qaytadi : VIP hozir faolmi"""
    await _yukla(baza)
    if uid not in _VIP:
        return False
    users = baza["users"]
    u = await users.find_one({"_id": uid}) or {}
    if not u.get("vip_gacha"):
        _VIP.discard(uid)
        return False
    if faol(u):
        if (u.get("coins") or 0) < VIP_TANGA:
            await users.update_one({"_id": uid}, {"$set": {"coins": VIP_TANGA}})
        return True
    # muddat tugadi
    await users.update_one(
        {"_id": uid, "vip_gacha": u["vip_gacha"]},
        {"$set": {"coins": u.get("vip_eski", 0) or 0},
         "$unset": {"vip_gacha": "", "vip_eski": "", "vip_sandiq": ""}},
    )
    _VIP.discard(uid)
    return False


async def vip_mi(baza, uid):
    """Tez tekshiruv (xotira) + bazadagi muddat. Cheklovlar uchun"""
    await _yukla(baza)
    if uid not in _VIP:
        return False
    return await yangila(baza, uid)


# ---------- Sandiq : 3 kunda 1 marta (sandiq.sotib_ol ni o'rab olamiz) ----------
def sandiqni_ol(sandiq_modul):
    asl = getattr(sandiq_modul, "sotib_ol", None)
    if asl is None or getattr(asl, "_vip", False):
        return

    async def sotib_ol(baza, uid, *a, **k):
        if await vip_mi(baza, uid):
            u = await baza["users"].find_one({"_id": uid}) or {}
            oxirgi = u.get("vip_sandiq") or 0
            if time.time() - oxirgi < SANDIQ_ORALIQ:
                return "limit", {"vip_qolgan": int(oxirgi + SANDIQ_ORALIQ - time.time())}
            kod, d = await asl(baza, uid, *a, **k)
            if kod == "ok":
                await baza["users"].update_one({"_id": uid}, {"$set": {"vip_sandiq": time.time()}})
            return kod, d
        return await asl(baza, uid, *a, **k)

    sotib_ol._vip = True
    sandiq_modul.sotib_ol = sotib_ol


# ---------- Bot : har bir yangilanishda VIP tangasini yangilash ----------
async def _oldindan(update: Update, context: ContextTypes.DEFAULT_TYPE):
    f = update.effective_user
    try:
        await _yukla(_baza)
        if f and f.id in _VIP:
            await yangila(_baza, f.id)
    except Exception as xato:
        logging.warning("VIP yangilanmadi: %s", xato)


# ---------- Admin buyruqlari ----------
def _admin(update):
    return update.effective_user and update.effective_user.id == _admin_id


def _muddat(matn):
    """'7k' (kun), '12s' (soat), '2026-12-31' (sana) -> tugash vaqti (epoch) yoki None"""
    m = (matn or "").strip().lower()
    t = re.fullmatch(r"(\d{1,4})\s*(k|kun|d|s|soat|h)", m)
    if t:
        n = int(t.group(1))
        return time.time() + n * (86400 if t.group(2) in ("k", "kun", "d") else 3600)
    t = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", m)
    if t:
        try:
            kun = datetime(int(t.group(1)), int(t.group(2)), int(t.group(3)), 23, 59, tzinfo=TOSHKENT)
        except ValueError:
            return None
        return kun.timestamp()
    return None


def _sana(ts):
    return datetime.fromtimestamp(ts, TOSHKENT).strftime("%d.%m.%Y %H:%M")


def _hedef(update, args):
    """(odam id, qolgan argumentlar) : reply yoki birinchi argument ID"""
    r = update.message.reply_to_message
    if r and r.from_user:
        return r.from_user.id, args
    if args and args[0].lstrip("-").isdigit():
        return int(args[0]), args[1:]
    return None, args


async def vip_buyruq(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _admin(update):
        return
    xabar = update.message
    uid, qolgan = _hedef(update, context.args or [])
    gacha = _muddat(" ".join(qolgan)) if qolgan else None
    if uid is None or gacha is None:
        await xabar.reply_text(
            "👑 <b>VIP berish</b>\n\n"
            "<code>/vip ID 30k</code> — 30 kun\n"
            "<code>/vip ID 12s</code> — 12 soat\n"
            "<code>/vip ID 2026-12-31</code> — shu sanagacha\n"
            "Odam xabariga <b>reply</b> qilib ham bo'ladi : <code>/vip 30k</code>\n\n"
            "Olib tashlash : <code>/vipochir ID</code>\n"
            "Ro'yxat : <code>/viplar</code>",
            parse_mode="HTML",
        )
        return
    if gacha <= time.time():
        await xabar.reply_text("⚠️ Sana o'tib ketgan")
        return
    users = _baza["users"]
    u = await users.find_one({"_id": uid})
    if u is None:
        await xabar.reply_text("🔍 Bu odam botdan hali foydalanmagan")
        return
    await _yukla(_baza)
    yangi_vip = not faol(u)
    tuz = {"vip_gacha": gacha, "coins": VIP_TANGA}
    if yangi_vip:
        tuz["vip_eski"] = u.get("coins", 0) or 0   # VIP tugagach shu miqdorga qaytadi
    await users.update_one({"_id": uid}, {"$set": tuz})
    _VIP.add(uid)
    try:
        await context.bot.send_message(
            uid,
            "👑 <b>Sizga VIP berildi !</b>\n\n"
            f"⏳ Muddat : <b>{_sana(gacha)}</b> gacha\n"
            f"💰 Tanga : {VIP_TANGA:,}".replace(",", " ") + "\n"
            "🎰 Slot 5x3 : kunlik limitsiz\n\n"
            "ℹ️ VIP vaqtida do'kondan waifu sotib bo'lmaydi, "
            "sandiq 3 kunda 1 marta, tanga sovg'a qilib bo'lmaydi.",
            parse_mode="HTML",
        )
        xabar_holati = "✅ Odamga xabar yuborildi"
    except Exception:
        xabar_holati = "⚠️ Odamga xabar yuborib bo'lmadi (bot bloklangan bo'lishi mumkin)"
    await xabar.reply_text(
        f"👑 VIP {'berildi' if yangi_vip else 'muddati yangilandi'}\n"
        f"🆔 {uid}\n⏳ {_sana(gacha)} gacha\n{xabar_holati}"
    )


async def vipochir(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _admin(update):
        return
    uid, _ = _hedef(update, context.args or [])
    if uid is None:
        await update.message.reply_text("Ishlatish : /vipochir ID  (yoki odam xabariga reply)")
        return
    users = _baza["users"]
    u = await users.find_one({"_id": uid}) or {}
    if not u.get("vip_gacha"):
        await update.message.reply_text("🔍 Bu odamda VIP yo'q")
        return
    await users.update_one(
        {"_id": uid},
        {"$set": {"coins": u.get("vip_eski", 0) or 0},
         "$unset": {"vip_gacha": "", "vip_eski": "", "vip_sandiq": ""}},
    )
    _VIP.discard(uid)
    await update.message.reply_text(
        f"✅ VIP olib tashlandi\n💰 Tanga qaytdi : {u.get('vip_eski', 0) or 0}"
    )


async def viplar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _admin(update):
        return
    qator = []
    async for u in _baza["users"].find({"vip_gacha": {"$gt": 0}}).sort("vip_gacha", 1):
        holat = "✅" if faol(u) else "⌛ tugagan"
        qator.append(
            f"• <code>{u['_id']}</code> {html.escape(str(u.get('name', '')))[:20]} — "
            f"{_sana(u['vip_gacha'])} {holat}"
        )
    await update.message.reply_text(
        "👑 <b>VIP ro'yxati</b>\n\n" + ("\n".join(qator) if qator else "Hozircha yo'q"),
        parse_mode="HTML",
    )


def ulash(ilova, baza, admin_id):
    global _baza, _admin_id
    _baza, _admin_id = baza, admin_id
    ilova.add_handler(TypeHandler(Update, _oldindan), group=-9)
    ilova.add_handler(CommandHandler("vip", vip_buyruq))
    ilova.add_handler(CommandHandler("vipochir", vipochir))
    ilova.add_handler(CommandHandler("viplar", viplar))
    try:
        import sandiq
        sandiqni_ol(sandiq)
    except Exception as xato:
        logging.warning("Sandiqqa VIP chegarasi ulanmadi: %s", xato)
