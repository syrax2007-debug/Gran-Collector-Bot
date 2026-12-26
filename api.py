import os
import gzip
import asyncio
import logging
import hmac
import json
import time
import random
import hashlib
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl
from aiohttp import web, ClientSession
from bson import ObjectId
from pymongo import AsyncMongoClient
from main import ilova as telegram_bot
import haftalik
import sandiq
import vip
import bozor
import bildirish
import slot5
import showdown
import sevimli
import karta6
import sozlama as S

BOT_TOKEN = os.environ["BOT_TOKEN"]
MONGO_URI = os.environ["MONGO_URI"]
# Mini App sahifasi turgan manzil (faqat shu sayt API'dan foydalana oladi)
RUXSAT_ETILGAN = os.environ.get(
    "ALLOWED_ORIGIN", "https://syrax2007-debug.github.io"
)
TOSHKENT = timezone(timedelta(hours=5))

# ---------- O'yin sozlamalari ----------
# Narxlar /panel dan o'zgartiriladi, sovrin foizlari sozlama.py (OYIN_FOIZLAR) da:
# 8 ta tanga kartasi (shundan bittasi "2x") + 1 ta waifu (S.OYIN_DARAJA) kartasi
oyin_narx = S.oyin_narx
oyin_sovrinlar = S.oyin_sovrinlar


# ---------- Slot sozlamalari ----------
# Faqat 3 ta bir xil belgi tushsa sovrin beriladi. Ehtimol va sovrinlar /panel da
# w/m/s/e = ULTRA/MEGA/SUPER/ELITA waifu, j/a/b/c = tanga, "n" = belgilar mos kelmadi
SLOT_BELGILAR = ["w", "m", "j", "s", "a", "e", "b", "c"]
SLOT_DARAJA = {"w": "legendary", "m": "epic", "s": "rare", "e": "common"}


def bugun():
    return datetime.now(TOSHKENT).strftime("%Y-%m-%d")


def bot_nomi():
    try:
        return telegram_bot.bot.username
    except Exception:
        return os.environ.get("BOT_USERNAME", "")


def tekshir(init_data):
    # Telegram yuborgan ma'lumot haqiqiyligini tekshiradi
    juftlar = dict(parse_qsl(init_data, keep_blank_values=True))
    olingan = juftlar.pop("hash", None)
    if not olingan or "user" not in juftlar:
        return None
    matn = "\n".join(f"{k}={v}" for k, v in sorted(juftlar.items()))
    kalit = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    hisob = hmac.new(kalit, matn.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(hisob, olingan):
        return None
    if time.time() - int(juftlar.get("auth_date", "0")) > 86400:
        return None
    return json.loads(juftlar["user"])


@web.middleware
async def cors(request, handler):
    if request.method == "OPTIONS":
        javob = web.Response(status=204)
    else:
        try:
            javob = await handler(request)
        except web.HTTPException as xato:
            javob = xato
    javob.headers["Access-Control-Allow-Origin"] = RUXSAT_ETILGAN
    javob.headers["Access-Control-Allow-Headers"] = "X-Init-Data, Content-Type"
    javob.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return javob


# ---------- Trafik o'lchagich va JSON siqish ----------
# Har yo'l bo'yicha yuborilgan baytni sanaydi (/trafik buyrug'i, faqat admin).
# Xato bo'lsa jim o'tkazib yuboradi, so'rovni hech qachon buzmaydi.
_trafik = {}          # {sana: {yo'l: [soni, bayt]}}
_trafik_yozilgan = {}  # bazaga allaqachon yozilganlari


def _trafik_qosh(yol, bayt):
    try:
        k = yol.replace(".", "_")
        t = _trafik.setdefault(bugun(), {})
        x = t.setdefault(k, [0, 0])
        x[0] += 1
        x[1] += bayt
    except Exception:
        pass


@web.middleware
async def olchagich(request, handler):
    javob = await handler(request)
    try:
        if isinstance(javob, web.Response) and not isinstance(javob, web.HTTPException):
            body = javob.body
            if isinstance(body, (bytes, bytearray)):
                ct = javob.content_type or ""
                # JSON javoblar siqiladi (rasmlar allaqachon siqilgan, tegilmaydi)
                if (
                    ct == "application/json"
                    and len(body) > 800
                    and "gzip" in request.headers.get("Accept-Encoding", "")
                    and "Content-Encoding" not in javob.headers
                ):
                    body = gzip.compress(bytes(body), 5)
                    javob.body = body
                    javob.headers["Content-Encoding"] = "gzip"
                    javob.headers["Vary"] = "Accept-Encoding"
                res = request.match_info.route.resource
                yol = res.canonical if res is not None else request.path
                _trafik_qosh(yol, len(body))
    except Exception:
        pass
    return javob


@web.middleware
async def veb_qulf(request, handler):
    # /veb off bo'lsa, API 503 "texnik ishlar" qaytaradi (admin va bosh sahifa istisno)
    try:
        if request.path.startswith("/api/") and request.method != "OPTIONS":
            await S.yangila(request.app["baza"])
            if S.ol("web_yoq") == 0:
                import main as _m
                f = tekshir(request.headers.get("X-Init-Data", ""))
                if not (f and f.get("id") == _m.ADMIN_ID):
                    return web.json_response(
                        {"texnik": True, "xabar": "Texnik ishlar. Tez orada qaytamiz!"},
                        status=503, headers={"Retry-After": "600"},
                    )
    except Exception:
        pass
    return await handler(request)


async def veb_buyruq(update, context):
    import main as _m
    if not update.effective_user or update.effective_user.id != _m.ADMIN_ID:
        return
    baza = _m.baza
    arg = (context.args[0].lower() if context.args else "").replace("'", "").replace("`", "")
    if arg in ("off", "0", "och", "ochir"):
        await S.saqla(baza, "web_yoq", 0)
    elif arg in ("on", "1", "yoqish", "ishga"):
        await S.saqla(baza, "web_yoq", 1)
    await S.yangila(baza, majbur=True)
    holat = "🟢 YOQIQ" if S.ol("web_yoq") else "🔴 O'CHIQ (texnik ishlar)"
    await update.message.reply_text(
        f"🌐 Mini App va API: {holat}\n\n"
        "/veb off : o'chirish\n/veb on : yoqish\n"
        "Admin (siz) o'chiq paytda ham kira olasiz."
    )


async def trafik_yoz(baza):
    # Xotiradagi hisobni bazaga qo'shib boradi (qayta ishga tushsa yo'qolmasin)
    try:
        for sana, yollar in list(_trafik.items()):
            oldingi = _trafik_yozilgan.setdefault(sana, {})
            inc = {}
            for yol, (n, b) in list(yollar.items()):
                on, ob = oldingi.get(yol, (0, 0))
                if n - on or b - ob:
                    inc[f"r.{yol}.n"] = n - on
                    inc[f"r.{yol}.b"] = b - ob
                    oldingi[yol] = (n, b)
            if inc:
                await baza["trafik"].update_one({"_id": sana}, {"$inc": inc}, upsert=True)
    except Exception:
        logging.exception("Trafik yozishda xato")


async def trafik_fon(baza):
    while True:
        await asyncio.sleep(600)
        await trafik_yoz(baza)


def _mb(b):
    return f"{b / 1048576:.1f}"


async def trafik_buyruq(update, context):
    import main as _m
    if not update.effective_user or update.effective_user.id != _m.ADMIN_ID:
        return
    baza = _m.baza
    await trafik_yoz(baza)
    qatorlar = []
    for sana in (bugun(), (datetime.now(TOSHKENT) - timedelta(days=1)).strftime("%Y-%m-%d")):
        d = await baza["trafik"].find_one({"_id": sana})
        if not d or not d.get("r"):
            qatorlar.append(f"📅 {sana}: ma'lumot yo'q")
            continue
        jami = sum(v.get("b", 0) for v in d["r"].values())
        son = sum(v.get("n", 0) for v in d["r"].values())
        qatorlar.append(f"📅 {sana}: {_mb(jami)} MB, {son} ta so'rov")
        for yol, v in sorted(d["r"].items(), key=lambda x: -x[1].get("b", 0))[:8]:
            foiz = 100 * v.get("b", 0) / jami if jami else 0
            qatorlar.append(f"  {yol}: {_mb(v.get('b', 0))} MB ({foiz:.0f}%), {v.get('n', 0)} ta")
        qatorlar.append("")
    qatorlar.append("Eslatma: faqat Mini App (HTTP) javoblari. Render'dagi Service-Initiated bu yerda yo'q.")
    await update.message.reply_text("\n".join(qatorlar))


def kartochka_json(p):
    return {
        "id": str(p["_id"]),
        "name": p["name"],
        "anime": p["anime"],
        "rarity": p["rarity"],
        "raqam": p.get("raqam"),
        "event": p.get("event") or "",
        "image": f"/api/photo/{p['_id']}",
    }


def slot_holat(u, tolangan):
    # bepul: kuniga 1 ta; bonus: har bir to'langan referal uchun 1 ta, kuniga ko'pi bilan 1 ta
    b = bugun()
    bepul = u.get("slot_sana") != b
    jami = u.get("slot_bonus_jami", 0)
    if u.get("slot_bonus_sana") == b:
        bonus = "ishlatildi"
    elif tolangan > jami:
        bonus = "bor"
    else:
        bonus = "qulf"
    pullik = "ishlatildi" if u.get("slot_pullik_sana") == b else "bor"
    return {"free": bepul, "bonus": bonus, "pullik": pullik, "narx": S.ol("slot_narx")}


async def tolangan_soni(baza, uid):
    return await baza["users"].count_documents(
        {"referrer": uid, "ref_tolangan": True}
    )


async def foydalanuvchi_ol(baza, f):
    # Yangi foydalanuvchi cheklovi (24 soat) uchun birinchi kirgan vaqtni yozib qo'yamiz
    await S.belgila(baza, f["id"])
    await baza["users"].update_one(
        {"_id": f["id"]},
        {"$set": {"name": f.get("first_name", "")}},
        upsert=True,
    )
    await vip.yangila(baza, f["id"])   # VIP : tanga 9999999 ga to'ldiriladi / muddat tugagan bo'lsa qaytariladi
    return await baza["users"].find_one({"_id": f["id"]})


async def bosh(request):
    return web.Response(text="OK")


async def kolleksiya_api(request):
    f = tekshir(request.headers.get("X-Init-Data", ""))
    if not f:
        raise web.HTTPUnauthorized(text="Ruxsat yo'q")
    baza = request.app["baza"]
    sanash = {}
    async for d in baza["collection"].find({"user_id": f["id"]}):
        sanash[d["char_id"]] = sanash.get(d["char_id"], 0) + 1
    royxat = []
    u = await baza["users"].find_one({"_id": f["id"]}) or {}
    yur = set(u.get("yuraklar") or [])
    if "yuraklar" not in u:
        # eski sevimli waifu birinchi yurak bo'ladi (bir martalik)
        yur = {u["sevimli"]} if u.get("sevimli") else set()
        await baza["users"].update_one(
            {"_id": f["id"]}, {"$set": {"yuraklar": list(yur)}}
        )
    async for p in baza["characters"].find({"_id": {"$in": list(sanash)}}):
        x = kartochka_json(p)
        x["count"] = sanash[p["_id"]]
        x["heart"] = p["_id"] in yur
        royxat.append(x)
    return web.json_response(royxat)


# ---- Rasm keshi: Telegram'dan bir marta yuklanadi, keyin tayyori beriladi ----
RASM_DISK = os.path.join(os.environ.get("TMPDIR", "/tmp"), "grab_rasm")
RASM_XOTIRA_MAX = 40 * 1024 * 1024      # 40 MB operativ xotirada
RASM_DISK_MAX = 400 * 1024 * 1024       # 400 MB diskda
_rasm_xotira = OrderedDict()
_rasm_hajm = 0
_rasm_diskhajm = None
_rasm_qulf = {}


def _rasm_diskdan(kalit):
    try:
        with open(os.path.join(RASM_DISK, kalit), "rb") as fl:
            return fl.read()
    except Exception:
        return None


def _rasm_diskka(kalit, baytlar):
    global _rasm_diskhajm
    try:
        os.makedirs(RASM_DISK, exist_ok=True)
        if _rasm_diskhajm is None:
            _rasm_diskhajm = sum(
                os.path.getsize(os.path.join(RASM_DISK, x)) for x in os.listdir(RASM_DISK)
            )
        if _rasm_diskhajm + len(baytlar) > RASM_DISK_MAX:
            return
        yol = os.path.join(RASM_DISK, kalit)
        with open(yol + ".tmp", "wb") as fl:
            fl.write(baytlar)
        os.replace(yol + ".tmp", yol)
        _rasm_diskhajm += len(baytlar)
    except Exception:
        pass


def _rasm_xotiraga(kalit, baytlar):
    global _rasm_hajm
    if kalit in _rasm_xotira:
        return
    _rasm_xotira[kalit] = baytlar
    _rasm_hajm += len(baytlar)
    while _rasm_hajm > RASM_XOTIRA_MAX and _rasm_xotira:
        _, eski = _rasm_xotira.popitem(last=False)
        _rasm_hajm -= len(eski)


async def rasm(request):
    try:
        oid = ObjectId(request.match_info["pid"])
    except Exception:
        raise web.HTTPNotFound()
    p = await request.app["baza"]["characters"].find_one({"_id": oid}, {"file_id": 1})
    if not p or not p.get("file_id"):
        raise web.HTTPNotFound()
    kalit = hashlib.md5(p["file_id"].encode()).hexdigest()
    sarlavha = {"Cache-Control": "public, max-age=604800", "ETag": '"' + kalit + '"'}
    # Brauzerda bor rasm: 304, hech narsa yuborilmaydi
    if request.headers.get("If-None-Match") == sarlavha["ETag"]:
        return web.Response(status=304, headers=sarlavha)
    baytlar = _rasm_xotira.get(kalit)
    if baytlar is not None:
        _rasm_xotira.move_to_end(kalit)
    else:
        qulf = _rasm_qulf.setdefault(kalit, asyncio.Lock())
        try:
            async with qulf:
                baytlar = _rasm_xotira.get(kalit)
                if baytlar is None:
                    baytlar = _rasm_diskdan(kalit)
                if baytlar is None:
                    sess = request.app["sess"]
                    async with sess.get(
                        f"https://api.telegram.org/bot{BOT_TOKEN}/getFile",
                        params={"file_id": p["file_id"]},
                    ) as r:
                        data = await r.json()
                    if not data.get("ok"):
                        raise web.HTTPNotFound()
                    yol = data["result"]["file_path"]
                    async with sess.get(
                        f"https://api.telegram.org/file/bot{BOT_TOKEN}/{yol}"
                    ) as r:
                        baytlar = await r.read()
                    _rasm_diskka(kalit, baytlar)
                _rasm_xotiraga(kalit, baytlar)
        finally:
            _rasm_qulf.pop(kalit, None)
    return web.Response(body=baytlar, content_type="image/jpeg", headers=sarlavha)


async def me_api(request):
    f = tekshir(request.headers.get("X-Init-Data", ""))
    if not f:
        raise web.HTTPUnauthorized(text="Ruxsat yo'q")
    baza = request.app["baza"]
    await S.yangila(baza)
    u = await foydalanuvchi_ol(baza, f)
    ishlatilgan = u.get("g6_soni", 0) if u.get("g6_sana") == bugun() else 0

    sevimli = None
    if u.get("sevimli"):
        bor = await baza["collection"].find_one(
            {"user_id": f["id"], "char_id": u["sevimli"]}
        )
        p = (
            await baza["characters"].find_one({"_id": u["sevimli"]})
            if bor else None
        )
        if p:
            sevimli = kartochka_json(p)
        else:
            await baza["users"].update_one(
                {"_id": f["id"]}, {"$unset": {"sevimli": ""}}
            )

    users = baza["users"]
    tolangan = await users.count_documents(
        {"referrer": f["id"], "ref_tolangan": True}
    )
    kutilmoqda = await users.count_documents(
        {"referrer": f["id"], "ref_tolangan": {"$ne": True}, "ref_bekor": {"$ne": True}}
    )
    nom = bot_nomi()
    return web.json_response({
        "coins": u.get("coins", 0),
        "free": False,
        "qolgan": max(S.ol("g6_kunlik") - ishlatilgan, 0),
        "limit": S.ol("g6_kunlik"),
        "replay_cost": S.ol("g6_narx"),
        "g6_faol": g6_faol_json(u),
        "g6_ochish": S.ol("g6_ochish"),
        "g6_katta": [S.ol("g6_katta1"), S.ol("g6_katta2")],
        "sevimli": sevimli,
        "ref_link": f"https://t.me/{nom}?start=ref_{f['id']}" if nom else "",
        "ref_tolangan": tolangan,
        "veb_tayyor": bildirish.veb_tayyor(u),
        "slot5_min": S.ol("slot5_waifu_min"),
        "slot5_jp": {n: slot5.jekpot_summa(d, 100) for n, d, _ in slot5.TB_JEKPOT},
        "ref_kutilmoqda": kutilmoqda,
        "ref_tanga": S.ol("referal_tanga"),
        "narxlar": {k: S.ol("narx_" + k) for k in ("common", "rare", "epic", "legendary", "extra", "special", "max")},
        "oyin_narxlari": [S.ol("g6_narx")] * S.ol("g6_kunlik"),
        "oyin_daraja": S.OYIN_DARAJA,
        "slot": slot_holat(u, tolangan),
    })


async def yurak_api(request):
    f = tekshir(request.headers.get("X-Init-Data", ""))
    if not f:
        raise web.HTTPUnauthorized(text="Ruxsat yo'q")
    try:
        data = await request.json()
        oid = ObjectId(data.get("id"))
    except Exception:
        raise web.HTTPBadRequest(text="id xato")
    baza = request.app["baza"]
    await foydalanuvchi_ol(baza, f)
    if not await baza["collection"].find_one({"user_id": f["id"], "char_id": oid}):
        raise web.HTTPForbidden(text="Bu waifu sizda yo'q")
    on = bool(data.get("on"))
    if on:
        await S.yangila(baza)
        limit = S.ol("sevimli_limit")
        u = await baza["users"].find_one({"_id": f["id"]}, {"yuraklar": 1}) or {}
        yur = u.get("yuraklar") or []
        if oid not in yur and len(yur) >= limit:
            return web.json_response({"ok": False, "limit": limit}, status=409)
    amal = "$addToSet" if on else "$pull"
    await baza["users"].update_one({"_id": f["id"]}, {amal: {"yuraklar": oid}})
    return web.json_response({"ok": True, "on": on})


async def sevimli_api(request):
    f = tekshir(request.headers.get("X-Init-Data", ""))
    if not f:
        raise web.HTTPUnauthorized(text="Ruxsat yo'q")
    try:
        data = await request.json()
    except Exception:
        raise web.HTTPBadRequest(text="JSON kerak")
    baza = request.app["baza"]
    await foydalanuvchi_ol(baza, f)
    pid = data.get("id")
    if not pid:
        await baza["users"].update_one(
            {"_id": f["id"]}, {"$unset": {"sevimli": ""}}
        )
        return web.json_response({"sevimli": None})
    try:
        oid = ObjectId(pid)
    except Exception:
        raise web.HTTPBadRequest(text="id xato")
    bor = await baza["collection"].find_one(
        {"user_id": f["id"], "char_id": oid}
    )
    if not bor:
        raise web.HTTPForbidden(text="Bu waifu sizda yo'q")
    p = await baza["characters"].find_one({"_id": oid})
    if not p:
        raise web.HTTPNotFound(text="Topilmadi")
    await baza["users"].update_one(
        {"_id": f["id"]}, {"$set": {"sevimli": oid}}
    )
    return web.json_response({"sevimli": kartochka_json(p)})


def g6_hafta_kaliti(d):
    y, h, _ = d.isocalendar()
    return f"{y}-W{h:02d}"


def g6_col_qaror(u, rng=random):
    """COLLECTOR haftada N marta (standart 2), tasodifiy o'yinlarda tushadi.
    Hafta oxirigacha qolgan kunlarga nisbatan ehtimol oshib boradi, shuning uchun
    har kuni o'ynagan odam haftada aniq N marta ko'radi. Kuniga ko'pi bilan 1 marta."""
    n = S.ol("g6_col_hafta")
    if n <= 0:
        return False
    bugun_d = datetime.now(slot5.TOSHKENT).date()
    hafta = g6_hafta_kaliti(bugun_d)
    berilgan = u.get("g6_col_n", 0) if u.get("g6_col_h") == hafta else 0
    if berilgan >= n or u.get("g6_col") == bugun_d.strftime("%Y-%m-%d"):
        return False
    qolgan_kun = 7 - bugun_d.weekday()  # bugun ham hisobda (dushanba = 7, yakshanba = 1)
    kerak = n - berilgan
    if qolgan_kun <= kerak:
        return True
    return rng.random() < kerak / qolgan_kun


def _karta_json(c):
    return {"tur": c["tur"], "daraja": c.get("daraja"), "miqdor": c.get("miqdor"), "katta": bool(c.get("katta"))}


def g6_faol_json(u):
    # Boshlangan, tugamagan o'yin : ochilgan kartalar
    o = u.get("g6_oyin")
    if not o:
        return None
    return {
        "ochilgan": [dict(_karta_json(o["taxta"][i]), i=i) for i in o["ochilgan"]],
        "jami": o["jami"],
    }


async def oyin_api(request):
    # 6x6 karta : garov bir marta to'lanadi, o'yinda g6_ochish ta karta ochiladi,
    # oxirgi kartadan keyin butun taxta ko'rsatiladi
    f = tekshir(request.headers.get("X-Init-Data", ""))
    if not f:
        raise web.HTTPUnauthorized(text="Ruxsat yo'q")
    try:
        tanlov = int((await request.json()).get("pick"))
    except Exception:
        raise web.HTTPBadRequest(text="pick kerak")
    if not 0 <= tanlov < karta6.KARTA_SONI:
        raise web.HTTPBadRequest(text="pick xato")

    baza = request.app["baza"]
    await S.yangila(baza)
    users = baza["users"]
    uid = f["id"]
    u = await foydalanuvchi_ol(baza, f)
    b = bugun()
    lim = S.ol("g6_kunlik")
    o = u.get("g6_oyin")
    boshlandi = False
    onceki_col = {k: u[k] for k in ("g6_col", "g6_col_h", "g6_col_n") if k in u}
    col_bor = False

    async def bekor():
        # Yangi o'yin boshlanmay xato bo'lsa : garov, hisoblagich va COLLECTOR sanasi qaytadi
        await users.update_one(
            {"_id": uid},
            {"$inc": {"coins": o["narx"], "g6_soni": -1}, "$unset": {"g6_oyin": ""}},
        )
        if col_bor:
            # COLLECTOR hisobi avvalgi holatiga qaytadi
            ish = {"$unset": {k: "" for k in ("g6_col", "g6_col_h", "g6_col_n") if k not in onceki_col}}
            if onceki_col:
                ish["$set"] = onceki_col
            if not ish["$unset"]:
                del ish["$unset"]
            await users.update_one({"_id": uid}, ish)

    if not o:
        narx = S.ol("g6_narx")
        await users.update_one(
            {"_id": uid, "g6_sana": {"$ne": b}}, {"$set": {"g6_sana": b, "g6_soni": 0}}
        )
        r = await users.update_one(
            {"_id": uid, "coins": {"$gte": narx}, "g6_sana": b, "g6_soni": {"$lt": lim}},
            {"$inc": {"coins": -narx, "g6_soni": 1}},
        )
        if r.modified_count == 0:
            u2 = await users.find_one({"_id": uid}) or {}
            if u2.get("g6_sana") == b and u2.get("g6_soni", 0) >= lim:
                return web.json_response({"error": "limit"}, status=429)
            return web.json_response({"error": "tanga_yetmaydi", "replay_cost": narx}, status=402)
        o = {"narx": narx, "jami": S.ol("g6_ochish"), "ochilgan": [], "soni": 0, "yutuq": 0, "taxta": []}
        try:
            # COLLECTOR : haftada N marta, tasodifiy o'yinlarda, faqat shu darajada waifu bo'lsa
            if (
                await baza["characters"].count_documents(sandiq.shart("special"))
                and g6_col_qaror(u)
            ):
                hafta = g6_hafta_kaliti(datetime.now(slot5.TOSHKENT).date())
                n = S.ol("g6_col_hafta")
                # Bir vaqtda ikki marta berilmasligi uchun shartli yangilash
                r2 = await users.update_one(
                    {"_id": uid, "g6_col": {"$ne": b}, "g6_col_h": hafta, "g6_col_n": {"$lt": n}},
                    {"$inc": {"g6_col_n": 1}, "$set": {"g6_col": b}},
                )
                if r2.modified_count == 0:
                    r2 = await users.update_one(
                        {"_id": uid, "g6_col": {"$ne": b}, "g6_col_h": {"$ne": hafta}},
                        {"$set": {"g6_col_h": hafta, "g6_col_n": 1, "g6_col": b}},
                    )
                col_bor = r2.modified_count == 1
            taxta = karta6.tuz(narx, S.ol("g6_bomba"), S.ol("g6_katta1"), S.ol("g6_katta2"), col_bor)
            # Waifusi yo'q darajadagi karta : o'sha daraja narxiga teng tanga
            for i, c in enumerate(taxta):
                if c["tur"] == "personaj" and not await baza["characters"].count_documents(sandiq.shart(c["daraja"])):
                    taxta[i] = {"tur": "tanga", "miqdor": S.ol("narx_" + c["daraja"]), "katta": True}
            o["taxta"] = taxta
            await users.update_one({"_id": uid}, {"$set": {"g6_oyin": o}})
        except Exception as xato:
            logging.warning("6x6 karta boshlanmadi, garov qaytarildi: %s", xato)
            await bekor()
            return web.json_response({"error": "xato"}, status=500)
        boshlandi = True
        try:
            await haftalik.qosh(baza, uid, "coin", -narx)
        except Exception as xato:
            logging.warning("Haftalik hisobga yozilmadi: %s", xato)

    narx = o["narx"]
    taxta = o["taxta"]
    if tanlov in o["ochilgan"]:
        return web.json_response({"error": "ochilgan"}, status=409)
    # Poyga himoyasi : bir vaqtda ikki marta bosilsa faqat bittasi o'tadi
    r = await users.update_one(
        {"_id": uid, "g6_oyin.ochilgan": {"$ne": tanlov}, "g6_oyin.soni": len(o["ochilgan"])},
        {"$push": {"g6_oyin.ochilgan": tanlov}, "$inc": {"g6_oyin.soni": 1}},
    )
    if r.modified_count == 0:
        return web.json_response({"error": "band"}, status=409)

    karta = taxta[tanlov]
    yutuq = 0
    try:
        if karta["tur"] == "personaj":
            shart = sandiq.shart(karta["daraja"])
            soni = await baza["characters"].count_documents(shart)
            p = await baza["characters"].find_one(shart, skip=random.randrange(soni))
            await baza["collection"].insert_one({"user_id": uid, "char_id": p["_id"]})
            natija = dict(kartochka_json(p), tur="personaj", daraja=karta["daraja"])
        elif karta["tur"] == "tanga":
            yutuq = karta["miqdor"]
            await users.update_one({"_id": uid}, {"$inc": {"coins": yutuq}})
            natija = {"tur": "tanga", "miqdor": yutuq, "katta": bool(karta.get("katta"))}
        else:
            natija = {"tur": "bomba"}
        if yutuq:
            await users.update_one({"_id": uid}, {"$inc": {"g6_oyin.yutuq": yutuq}})
    except Exception as xato:
        logging.warning("6x6 karta ochilmadi: %s", xato)
        await users.update_one(
            {"_id": uid}, {"$pull": {"g6_oyin.ochilgan": tanlov}, "$inc": {"g6_oyin.soni": -1}}
        )
        if boshlandi:
            await bekor()
        return web.json_response({"error": "xato"}, status=500)

    if yutuq:
        try:
            await haftalik.qosh(baza, uid, "coin", yutuq)
        except Exception as xato:
            logging.warning("Haftalik hisobga yozilmadi: %s", xato)
    ochilgan = o["ochilgan"] + [tanlov]
    jami_yutuq = o.get("yutuq", 0) + yutuq
    bitdi = len(ochilgan) >= o["jami"]
    if bitdi:
        await users.update_one({"_id": uid}, {"$unset": {"g6_oyin": ""}})
    u = await users.find_one({"_id": uid}) or {}
    ishl = u.get("g6_soni", 0) if u.get("g6_sana") == b else 0
    jav = {
        "natija": natija,
        "bitdi": bitdi,
        "ochilgan": [dict(_karta_json(taxta[i]), i=i) for i in ochilgan],
        "qolgan_karta": max(o["jami"] - len(ochilgan), 0),
        "yutuq_jami": jami_yutuq,
        "pullik": True,
        "narx": narx,
        "coins": u.get("coins", 0),
        "qolgan": max(lim - ishl, 0),
        "free": False,
        "replay_cost": S.ol("g6_narx"),
    }
    if bitdi:
        jav["taxta"] = [_karta_json(c) for c in taxta]
    return web.json_response(jav)


async def slot_api(request):
    f = tekshir(request.headers.get("X-Init-Data", ""))
    if not f:
        raise web.HTTPUnauthorized(text="Ruxsat yo'q")
    baza = request.app["baza"]
    await S.yangila(baza)
    users = baza["users"]
    uid = f["id"]
    u = await foydalanuvchi_ol(baza, f)
    b = bugun()
    tolangan = await tolangan_soni(baza, uid)

    try:
        pullik_xohish = bool((await request.json()).get("pullik"))
    except Exception:
        pullik_xohish = False

    # Urinishni atomik band qilamiz: avval bepul, keyin referal bonusi, oxirida pullik
    narx = 0
    r = await users.update_one(
        {"_id": uid, "slot_sana": {"$ne": b}}, {"$set": {"slot_sana": b}}
    )
    if r.modified_count == 0:
        holat = slot_holat(u, tolangan)
        band = False
        if holat["bonus"] == "bor":
            r = await users.update_one(
                {
                    "_id": uid,
                    "slot_bonus_sana": u.get("slot_bonus_sana"),
                    "slot_bonus_jami": u.get("slot_bonus_jami"),
                },
                {"$set": {"slot_bonus_sana": b}, "$inc": {"slot_bonus_jami": 1}},
            )
            band = r.modified_count > 0
        if not band:
            if holat["pullik"] != "bor":
                return web.json_response({"error": "limit"}, status=429)
            if not pullik_xohish:
                return web.json_response({"error": "pullik_kerak"}, status=402)
            r = await users.update_one(
                {
                    "_id": uid,
                    "coins": {"$gte": S.ol("slot_narx")},
                    "slot_pullik_sana": {"$ne": b},
                },
                {"$inc": {"coins": -S.ol("slot_narx")}, "$set": {"slot_pullik_sana": b}},
            )
            if r.modified_count == 0:
                u2 = await users.find_one({"_id": uid})
                if u2.get("slot_pullik_sana") == b:
                    return web.json_response({"error": "limit"}, status=429)
                return web.json_response(
                    {"error": "tanga_yetmaydi", "narx": S.ol("slot_narx")}, status=402
                )
            narx = S.ol("slot_narx")

    # Natijani server tanlaydi. Waifu belgisi faqat shu darajada waifu bo'lsa chiqadi
    soni = {}
    for belgi, daraja in SLOT_DARAJA.items():
        soni[belgi] = await baza["characters"].count_documents(sandiq.shart(daraja))
    variantlar = [v for v in S.slot_natijalar() if v[0] not in SLOT_DARAJA or soni[v[0]]]
    rng = random.SystemRandom()
    tanlov = rng.choices(variantlar, weights=[v[1] for v in variantlar])[0]
    kalit, _, miqdor = tanlov

    if kalit == "n":
        # Uchala belgi bir xil bo'lmasligi shart
        while True:
            g = [rng.choice(SLOT_BELGILAR) for _ in range(3)]
            if len(set(g)) > 1:
                break
    else:
        g = [kalit] * 3

    if kalit in SLOT_DARAJA:
        p = await baza["characters"].find_one(
            sandiq.shart(SLOT_DARAJA[kalit]), skip=random.randrange(soni[kalit])
        )
        await baza["collection"].insert_one(
            {"user_id": uid, "char_id": p["_id"]}
        )
        natija = dict(kartochka_json(p), tur="personaj")
    elif kalit == "n":
        natija = {"tur": "yoq"}
    else:
        natija = {"tur": "tanga", "miqdor": miqdor}
        await users.update_one({"_id": uid}, {"$inc": {"coins": miqdor}})

    await haftalik.qosh(baza, uid, "coin", miqdor - narx)
    u = await users.find_one({"_id": uid})
    return web.json_response({
        "k": kalit,
        "g": g,
        "narx": narx,
        "natija": natija,
        "coins": u.get("coins", 0),
        "slot": slot_holat(u, tolangan),
    })


# ---------- Sandiq ----------
async def sandiq_api(request):
    f = tekshir(request.headers.get("X-Init-Data", ""))
    if not f:
        raise web.HTTPUnauthorized(text="Ruxsat yo'q")
    baza = request.app["baza"]
    await S.yangila(baza)
    await foydalanuvchi_ol(baza, f)
    tanga, qutilar = await sandiq.holat(baza, f["id"])
    return web.json_response({"coins": tanga, "qutilar": qutilar})


async def sandiq_sotib_api(request):
    f = tekshir(request.headers.get("X-Init-Data", ""))
    if not f:
        raise web.HTTPUnauthorized(text="Ruxsat yo'q")
    try:
        quti = str((await request.json()).get("quti"))
    except Exception:
        raise web.HTTPBadRequest(text="quti kerak")
    baza = request.app["baza"]
    await S.yangila(baza)
    await foydalanuvchi_ol(baza, f)
    kod, d = await sandiq.sotib_ol(baza, f["id"], quti)
    holat_kodi = {
        "nomalum": 400, "yopiq": 403, "limit": 429,
        "tanga_yetmaydi": 402, "waifu_yoq": 404, "xato": 500,
    }
    if kod != "ok":
        return web.json_response(dict({"error": kod}, **{
            k: v for k, v in d.items() if k in ("narx", "coins", "vip_qolgan")
        }), status=holat_kodi.get(kod, 500))
    tanga, qutilar = await sandiq.holat(baza, f["id"])
    return web.json_response({
        "natija": dict(kartochka_json(d["p"]), tur="personaj"),
        "narx": d["narx"],
        "coins": tanga,
        "qutilar": qutilar,
    })


# ---------- Do'kon (o'yinchilar savdosi) ----------
BOZOR_STATUS = {
    "yangi": 403, "yopiq": 403, "taqiq": 403, "limit": 429, "past": 400, "vip": 403,
    "baland": 400, "topilmadi": 404, "yoq": 404, "oz": 400,
    "tanga_yetmaydi": 402, "xato": 500,
}


async def slot5_api(request):
    f = tekshir(request.headers.get("X-Init-Data", ""))
    if not f:
        raise web.HTTPUnauthorized(text="Ruxsat yo'q")
    baza = request.app["baza"]
    await S.yangila(baza)
    await foydalanuvchi_ol(baza, f)
    try:
        stavka = int((await request.json()).get("stavka", 0))
    except Exception:
        stavka = 0
    kod, d = await slot5.oyna(baza, f["id"], stavka)
    if kod != "ok":
        holat = {"stavka": 400, "tanga_yetmaydi": 402, "limit": 429}.get(kod, 500)
        return web.json_response(dict(d, error=kod), status=holat)
    bonus = None
    if d["bonus"]:
        bd = d["bonus"]
        bonus = {
            "soni": bd["soni"], "scatter": bd["scatter"], "ruxsat": bd["ruxsat"],
            "spinlar": [{
                "g": sp["g"], "kataklar": sp["kataklar"],
                "waifular": [dict(belgi=w["belgi"], nom=slot5.NOM[w["belgi"]], tanga=w["tanga"],
                                  natija=kartochka_json(w["p"]) if w["p"] else None)
                             for w in sp["waifular"]],
            } for sp in bd["spinlar"]],
        }
    return web.json_response({
        "g": d["g"], "tanga": d["tanga"], "coins": d["coins"],
        "base": d["chiziq_tanga"], "tb": d["tb"],
        "kataklar": d["res"]["kataklar"], "chiziq": d["res"]["chiziq"], "bonus": bonus,
    })


async def showdown_api(request):
    f = tekshir(request.headers.get("X-Init-Data", ""))
    if not f:
        raise web.HTTPUnauthorized(text="Ruxsat yo'q")
    baza = request.app["baza"]
    await S.yangila(baza)
    await foydalanuvchi_ol(baza, f)
    try:
        stavka = int((await request.json()).get("stavka", 0))
    except Exception:
        stavka = 0
    kod, d = await showdown.oyna(baza, f["id"], stavka)
    if kod != "ok":
        holat = {"stavka": 400, "tanga_yetmaydi": 402, "limit": 429, "yopiq": 403}.get(kod, 500)
        return web.json_response(dict(d, error=kod), status=holat)
    b = d.get("bonus")
    if b:
        b = dict(b, waifular=[{"j": w["j"], "tanga": w["tanga"],
                               "natija": kartochka_json(w["p"]) if w["p"] else None} for w in b["waifular"]])
        d = dict(d, bonus=b)
    return web.json_response(d)


async def veb_waifu_api(request):
    f = tekshir(request.headers.get("X-Init-Data", ""))
    if not f:
        raise web.HTTPUnauthorized(text="Ruxsat yo'q")
    baza = request.app["baza"]
    await foydalanuvchi_ol(baza, f)
    kod, p = await bildirish.veb_claim(baza, f["id"])
    if kod != "ok":
        return web.json_response({"error": kod}, status=400)
    await haftalik.qosh(baza, f["id"], "waifu", 1)
    return web.json_response({"natija": kartochka_json(p)})


async def bildirish_api(request):
    f = tekshir(request.headers.get("X-Init-Data", ""))
    if not f:
        raise web.HTTPUnauthorized(text="Ruxsat yo'q")
    baza = request.app["baza"]
    await S.yangila(baza)
    u = await foydalanuvchi_ol(baza, f)
    tolangan = await tolangan_soni(baza, f["id"])
    kutilmoqda = await baza["users"].count_documents(
        {"referrer": f["id"], "ref_tolangan": {"$ne": True}, "ref_bekor": {"$ne": True}}
    )
    slot = slot_holat(u, tolangan)
    return web.json_response({
        "royxat": await bildirish.royxat(baza, u, slot, tolangan, kutilmoqda),
        "veb_tayyor": bildirish.veb_tayyor(u),
    })


def bozor_xato(kod, d):
    ochiq = {k: v for k, v in d.items() if k in ("min", "max", "limit", "narx", "coins")}
    if "qolgan" in d:
        ochiq["qolgan"] = int(d["qolgan"])
    return web.json_response(dict({"error": kod}, **ochiq), status=BOZOR_STATUS.get(kod, 500))


async def json_ol(request):
    try:
        return await request.json()
    except Exception:
        raise web.HTTPBadRequest(text="JSON kerak")


async def bozor_api(request):
    f = tekshir(request.headers.get("X-Init-Data", ""))
    if not f:
        raise web.HTTPUnauthorized(text="Ruxsat yo'q")
    baza = request.app["baza"]
    await S.yangila(baza)
    u = await foydalanuvchi_ol(baza, f)
    soz = (request.query.get("q") or "").strip()[:40]
    royxat = await bozor.elonlar(baza, None, None, soz or None)
    natija = []
    for d, p in royxat[:200]:
        x = kartochka_json(p)
        x.update({
            "elon": d["_id"], "narx": d["narx"], "sotuvchi": d.get("ism", ""),
            "oz": d["u"] == f["id"],
        })
        natija.append(x)
    return web.json_response({
        "coins": u.get("coins", 0),
        "elonlar": natija,
        "oraliq": bozor.narx_oraliqlari(),
        "limit": S.ol("bozor_limit"),
        "qulf": int(await S.yangi_qulf(baza, f["id"])),
    })


async def bozor_sot_api(request):
    f = tekshir(request.headers.get("X-Init-Data", ""))
    if not f:
        raise web.HTTPUnauthorized(text="Ruxsat yo'q")
    data = await json_ol(request)
    try:
        oid = ObjectId(data.get("id"))
        narx = int(data.get("narx"))
    except Exception:
        raise web.HTTPBadRequest(text="id va narx kerak")
    baza = request.app["baza"]
    await S.yangila(baza)
    await foydalanuvchi_ol(baza, f)
    p = await baza["characters"].find_one({"_id": oid})
    if not p:
        raise web.HTTPNotFound(text="Topilmadi")
    kod, d = await bozor.elon_qil(baza, f["id"], p, narx)
    if kod != "ok":
        return bozor_xato(kod, d)
    return web.json_response({"ok": True, "elon": d["id"], "narx": narx})


async def bozor_bekor_api(request):
    f = tekshir(request.headers.get("X-Init-Data", ""))
    if not f:
        raise web.HTTPUnauthorized(text="Ruxsat yo'q")
    data = await json_ol(request)
    baza = request.app["baza"]
    kod, d = await bozor.bekor(baza, f["id"], str(data.get("elon")))
    if kod != "ok":
        return bozor_xato(kod, d)
    return web.json_response({"ok": True})


async def bozor_sotib_api(request):
    f = tekshir(request.headers.get("X-Init-Data", ""))
    if not f:
        raise web.HTTPUnauthorized(text="Ruxsat yo'q")
    data = await json_ol(request)
    baza = request.app["baza"]
    await S.yangila(baza)
    await foydalanuvchi_ol(baza, f)
    kod, d = await bozor.sotib_ol(baza, f["id"], str(data.get("elon")))
    if kod != "ok":
        return bozor_xato(kod, d)
    # Sotuvchiga xabar (Mini App'dan sotib olinganda ham)
    try:
        await telegram_bot.bot.send_message(
            d["sotuvchi"],
            f"💰 Waifuingiz sotildi !\n\n🗽 {d['p']['name']} • № {d['p'].get('raqam', '?')}\n"
            f"🪙 +{d['narx']}",
        )
    except Exception:
        pass
    return web.json_response({
        "natija": dict(kartochka_json(d["p"]), tur="personaj"),
        "narx": d["narx"],
        "coins": d["coins"],
    })


async def ishga_tushish(app):
    app["mijoz"] = AsyncMongoClient(MONGO_URI)
    app["baza"] = app["mijoz"]["waifu"]
    app["sess"] = ClientSession()
    await sevimli.hammasini_kes(app["baza"])
    try:
        from telegram.ext import CommandHandler
        telegram_bot.add_handler(CommandHandler("trafik", trafik_buyruq))
        telegram_bot.add_handler(CommandHandler("veb", veb_buyruq))
        app["trafik_fon"] = asyncio.create_task(trafik_fon(app["baza"]))
    except Exception:
        logging.exception("Trafik o'lchagichni yoqishda xato (bot ishlashda davom etadi)")


async def tozalash(app):
    try:
        if app.get("trafik_fon"):
            app["trafik_fon"].cancel()
        await trafik_yoz(app["baza"])
    except Exception:
        pass
    await app["sess"].close()
    await app["mijoz"].close()


async def bot_yoqish(app):
    await telegram_bot.initialize()
    await telegram_bot.start()
    await telegram_bot.updater.start_polling()
    haftalik.fon_boshlash(telegram_bot.bot)


async def bot_ochirish(app):
    await telegram_bot.updater.stop()
    await telegram_bot.stop()
    await telegram_bot.shutdown()


app = web.Application(middlewares=[cors, olchagich, veb_qulf])
app.on_startup.append(ishga_tushish)
app.on_cleanup.append(tozalash)
app.on_startup.append(bot_yoqish)
app.on_cleanup.append(bot_ochirish)
app.router.add_get("/", bosh)
app.router.add_get("/api/collection", kolleksiya_api)
app.router.add_get("/api/photo/{pid}", rasm)
app.router.add_get("/api/me", me_api)
app.router.add_post("/api/veb-waifu", veb_waifu_api)
app.router.add_post("/api/slot5/play", slot5_api)
app.router.add_post("/api/showdown/play", showdown_api)
app.router.add_get("/api/bildirish", bildirish_api)
app.router.add_post("/api/favorite", sevimli_api)
app.router.add_post("/api/heart", yurak_api)
app.router.add_post("/api/game/play", oyin_api)
app.router.add_post("/api/slot/play", slot_api)
app.router.add_get("/api/sandiq", sandiq_api)
app.router.add_post("/api/sandiq/buy", sandiq_sotib_api)
app.router.add_get("/api/bozor", bozor_api)
app.router.add_post("/api/bozor/sot", bozor_sot_api)
app.router.add_post("/api/bozor/bekor", bozor_bekor_api)
app.router.add_post("/api/bozor/sotib", bozor_sotib_api)

if __name__ == "__main__":
    web.run_app(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))
