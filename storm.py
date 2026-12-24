import asyncio
import ast
import json
import operator
import os
import random
import re
import socket
import sys
import time
import urllib.parse
import urllib.request

import slixmpp
from slixmpp.xmlstream import ET

# =========================================================
# إعدادات الاتصال والمالك (بدون بادئة ! افتراضياً)
# =========================================================
BOT_JID = os.getenv("STORM_JID", "storm-bot@jabber.hot-chilli.net")
BOT_PASSWORD = os.getenv("STORM_PASSWORD", "Storm!099!##")
ROOM = os.getenv("STORM_ROOM", "roomlove@conference.jabber.ru")
NICK = os.getenv("STORM_NICK", "StormBot")
PREFIX = os.getenv("STORM_PREFIX", "")

BOT_OWNER_JID = "prince.tartous2027@jabber.hot-chilli.net"
OWNER_ACCESS_LEVEL = 999

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "bot_data")
LOG_DIR = os.path.join(DATA_DIR, "logs")

ACCESS_FILE = os.path.join(DATA_DIR, "access.json")
POKES_FILE = os.path.join(DATA_DIR, "pokes.json")
GREETZ_FILE = os.path.join(DATA_DIR, "greetz.json")
GREETEX_FILE = os.path.join(DATA_DIR, "greetex.json")
TLDS_FILE = os.path.join(DATA_DIR, "tlds.json")
MACROS_FILE = os.path.join(DATA_DIR, "macros.json")
LOCALDB_FILE = os.path.join(DATA_DIR, "localdb.json")
VOTES_FILE = os.path.join(DATA_DIR, "votes.json")
TESTIQ_FILE = os.path.join(DATA_DIR, "testiq.json")

BOT_START_TIME = time.time()


class StormBot(slixmpp.ClientXMPP):
    def __init__(self, jid, password, room, nick):
        super().__init__(jid, password)
        self.room = room
        self.nick = nick
        self.joined = False
        self.disabled_commands = {}
        self.owner_jids = {BOT_OWNER_JID.strip().lower()}
        self.room_nicks = {}
        self._reconnect_task = None

        os.makedirs(DATA_DIR, exist_ok=True)
        os.makedirs(LOG_DIR, exist_ok=True)

        self.register_plugin("xep_0030")  # Service Discovery
        self.register_plugin("xep_0045")  # Multi-User Chat
        self.register_plugin("xep_0199")  # XMPP Ping

        self.add_event_handler("session_start", self.on_session_start)
        self.add_event_handler("disconnected", self.on_disconnected)
        self.add_event_handler("groupchat_message", self.on_group_message)
        self.add_event_handler("message", self.on_private_message)
        self.add_event_handler(f"muc::{self.room}::got_online", self.on_room_join)

        self._init_access_system()
        self.commands = self._build_commands()

    # -----------------------------------------------------
    # أدوات الملفات والصلاحيات
    # -----------------------------------------------------
    def _load_json(self, path, default):
        if not os.path.exists(path):
            return default
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default

    def _save_json(self, path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def _append_log(self, channel, sender, body):
        try:
            day = time.strftime("%Y-%m-%d")
            path = os.path.join(LOG_DIR, f"{channel}_{day}.log")
            stamp = time.strftime("%H:%M:%S")
            with open(path, "a", encoding="utf-8") as f:
                f.write(f"[{stamp}] {sender}: {body}\n")
        except Exception:
            pass

    def _init_access_system(self):
        if not os.path.exists(ACCESS_FILE):
            self._save_json(
                ACCESS_FILE,
                {
                    "global": {BOT_OWNER_JID.lower(): OWNER_ACCESS_LEVEL},
                    "local": {},
                },
            )
        self.command_access = {
            # عام / معلومات / ألعاب
            "اختبار": 0, "وخز": 0, "قائمة-وخز": 0, "نطاق": 0, "بحث": 0,
            "برج": 0, "مدة-خادم": 0, "مدة-البوت": 0, "المتواجدون": 0,
            "فحص-خادم": 0, "احسب": 0, "معلومة": 0, "معلومة-عشوائية": 0,
            "بحث-معلومة": 0, "عدد-المعلومات": 0, "اقتباس": 0, "طرد-بريدي": 0,
            "روليت": 0, "طقس": 0, "إصدار": 0, "بطاقة": 0, "حالة-مستخدم": 0,
            "ترجمة": 0, "قلب": 0, "صوت": 0, "نتائج-التصويت": 0,
            "فحص-صلاحية": 0, "مساعدة": 0,
            # أعضاء / غرف
            "إضافة-وخز": 10, "احفظ-معلومة": 10, "تصويت-جديد": 10,
            "خيار-تصويت": 10, "بدء-تصويت": 10, "الأوامر": 10,
            # مشرفو الغرفة / إداريو البوت
            "ديسكو": 20, "ميزات": 20, "دي-إن-إس": 20, "ترحيب": 20,
            "ترحيب-رتبة": 20, "إضافة-ماكرو": 20, "حذف-ماكرو": 20,
            "الماكروات": 20, "تغيير-الحالة": 20, "اختبار-ذكاء": 20,
            "دعوة": 40, "طرد": 40, "حظر": 40, "فك-حظر": 40,
            "إعادة-دخول": 40, "صلاحيات-تفصيل": 40,
            # سوبر أدمن / مالك
            "تعطيل-عام": 100, "تفعيل-عام": 100, "جهات-الاتصال": 100,
            "إضافة-جهة": 100, "حذف-جهة": 100, "تحديث-البوت": 100,
            "منح-صلاحية": 100, "حظر-مستخدم": 100,
        }

    def _is_owner(self, sender):
        jid = (sender or "").split("/")[0].strip().lower()
        return jid in self.owner_jids

    def _is_bot_admin(self, sender, is_group):
        if self._is_owner(sender):
            return True
        return self._get_user_level(sender, is_group) >= 40

    def _get_user_level(self, sender, is_group):
        if self._is_owner(sender):
            return OWNER_ACCESS_LEVEL

        jid = (sender or "").split("/")[0].strip().lower()
        acc = self._load_json(ACCESS_FILE, {"global": {}, "local": {}})

        if jid in acc.get("global", {}):
            return int(acc["global"][jid])

        local_map = acc.get("local", {}).get(self.room.lower(), {})
        if jid in local_map:
            return int(local_map[jid])

        return 0

    def _set_user_level(self, jid, level, scope="global"):
        jid_clean = (jid or "").strip().lower()
        if jid_clean in self.owner_jids:
            return False
        acc = self._load_json(ACCESS_FILE, {"global": {}, "local": {}})
        if scope == "local":
            room_map = acc.setdefault("local", {}).setdefault(self.room.lower(), {})
            room_map[jid_clean] = int(level)
        else:
            acc.setdefault("global", {})[jid_clean] = int(level)
        self._save_json(ACCESS_FILE, acc)
        return True

    def _build_commands(self):
        return {
            # الصلاحيات والمساعدة
            "مساعدة": self.cmd_help,
            "منح-صلاحية": self.cmd_set_access,
            "حظر-مستخدم": self.cmd_ban_user_bot,
            "فحص-صلاحية": self.cmd_check_access,
            # الدفعة 2
            "اختبار": self.cmd_test,
            "وخز": self.cmd_poke,
            "إضافة-وخز": self.cmd_poke_add,
            "قائمة-وخز": self.cmd_poke_list,
            "ديسكو": self.cmd_disco,
            "ميزات": self.cmd_features,
            "دي-إن-إس": self.cmd_dns,
            "نطاق": self.cmd_tld,
            "صلاحيات-تفصيل": self.cmd_access_ext,
            "بحث": self.cmd_google,
            "ترحيب": self.cmd_greet,
            "ترحيب-رتبة": self.cmd_greetex,
            "الأوامر": self.cmd_commands_list,
            # الدفعة 3
            "برج": self.cmd_horoscope,
            "مدة-خادم": self.cmd_uptime,
            "مدة-البوت": self.cmd_botup,
            "المتواجدون": self.cmd_here,
            "دعوة": self.cmd_invite,
            "طرد": self.cmd_kick,
            "حظر": self.cmd_ban,
            "فك-حظر": self.cmd_unban,
            "إضافة-ماكرو": self.cmd_macro_add,
            "حذف-ماكرو": self.cmd_macro_del,
            "الماكروات": self.cmd_macro_list,
            "فحص-خادم": self.cmd_xmpp_ping,
            # الدفعة 4
            "تعطيل-عام": self.cmd_commout,
            "تفعيل-عام": self.cmd_commadd,
            "احسب": self.cmd_calc,
            "معلومة": self.cmd_q_get,
            "احفظ-معلومة": self.cmd_q_set,
            "معلومة-عشوائية": self.cmd_q_rand,
            "بحث-معلومة": self.cmd_q_search,
            "عدد-المعلومات": self.cmd_q_count,
            "اقتباس": self.cmd_quote,
            "طرد-بريدي": self.cmd_post,
            "إعادة-دخول": self.cmd_rejoin,
            "تغيير-الحالة": self.cmd_setstatus,
            "جهات-الاتصال": self.cmd_roster_show,
            "إضافة-جهة": self.cmd_roster_add,
            "حذف-جهة": self.cmd_roster_del,
            "روليت": self.cmd_roulette,
            # الدفعة 5
            "طقس": self.cmd_weather,
            "تصويت-جديد": self.cmd_poll_new,
            "خيار-تصويت": self.cmd_poll_add,
            "بدء-تصويت": self.cmd_poll_start,
            "صوت": self.cmd_poll_vote,
            "نتائج-التصويت": self.cmd_poll_result,
            "إصدار": self.cmd_version,
            "بطاقة": self.cmd_vcard,
            "حالة-مستخدم": self.cmd_status,
            "تحديث-البوت": self.cmd_botupd,
            "ترجمة": self.cmd_trans,
            "قلب": self.cmd_turn,
            "اختبار-ذكاء": self.cmd_testiq,
        }

    # -----------------------------------------------------
    # أحداث XMPP والغرفة
    # -----------------------------------------------------
    async def on_session_start(self, event):
        try:
            self.send_presence()
            self.get_roster()
            await self.join_room()
        except Exception as e:
            print("session_start error:", e)

    async def on_disconnected(self, event):
        self.joined = False
        if self._reconnect_task is None or self._reconnect_task.done():
            self._reconnect_task = asyncio.create_task(self._reconnect_loop())

    async def _reconnect_loop(self):
        await asyncio.sleep(5)
        try:
            self.connect()
        except Exception:
            pass

    async def join_room(self):
        try:
            self["xep_0045"].join_muc(self.room, self.nick)
            self.joined = True
        except Exception as e:
            print("join_room error:", e)

    def leave_room(self, reason="إعادة دخول"):
        try:
            self["xep_0045"].leave_muc(self.room, self.nick, msg=reason)
        except Exception:
            pass
        self.joined = False

    def send_room(self, body):
        try:
            self.send_message(mto=self.room, mbody=str(body)[:1500], mtype="groupchat")
        except Exception as e:
            print("send_room error:", e)

    def send_private(self, jid, body):
        try:
            if not jid or "@" not in str(jid):
                return False
            self.send_message(mto=str(jid), mbody=str(body)[:1500], mtype="chat")
            return True
        except Exception as e:
            print("send_private error:", e)
            return False

    async def reply(self, target, body, is_group):
        if is_group:
            self.send_room(body)
        else:
            self.send_private(target, body)

    def _resolve_room_jid(self, nick):
        if nick in self.room_nicks:
            return self.room_nicks[nick]
        try:
            roster = self["xep_0045"].get_roster(self.room) or []
            for occ in roster:
                if occ == nick:
                    jid = self["xep_0045"].get_jid_property(self.room, occ, "jid")
                    if jid:
                        clean = str(jid).split("/")[0].strip().lower()
                        self.room_nicks[nick] = clean
                        return clean
        except Exception:
            pass
        return ""

    def on_room_join(self, presence):
        try:
            muc = presence["muc"]
            nick = muc["nick"]
            if nick == self.nick:
                return
            real_jid = str(muc.get("jid") or "").split("/")[0].strip().lower()
            if real_jid and "@" in real_jid:
                self.room_nicks[nick] = real_jid

            lookup_jid = real_jid or str(presence["from"]).split("/")[0].lower()
            greetz = self._load_json(GREETZ_FILE, {}).get(self.room.lower(), {})
            if lookup_jid in greetz:
                self.send_room(f"{nick}: {greetz[lookup_jid]}")
                return
            role = muc.get("role", "none")
            greetex = self._load_json(GREETEX_FILE, {}).get(self.room.lower(), {})
            phrases = greetex.get(role, [])
            if phrases:
                self.send_room(f"{nick}: {random.choice(phrases)}")
        except Exception as e:
            print("on_room_join error:", e)

    async def on_group_message(self, msg):
        try:
            nick = msg["mucnick"]
            if nick == self.nick:
                return
            body = (msg["body"] or "").strip()
            if not body:
                return

            real_jid = ""
            if "muc" in msg:
                real_jid = str(msg["muc"].get("jid") or "").split("/")[0].strip().lower()
            if not real_jid:
                real_jid = self._resolve_room_jid(nick)

            sender_id = real_jid or str(msg["from"])
            self._append_log("room", nick, body)

            if PREFIX:
                if body.startswith(PREFIX):
                    await self.dispatch_command(sender_id, body[len(PREFIX):], self.room, True)
            else:
                await self.dispatch_command(sender_id, body, self.room, True)
        except Exception as e:
            print("on_group_message error:", e)

    async def on_private_message(self, msg):
        try:
            if msg["type"] not in ("chat", "normal"):
                return
            if str(msg["from"]).split("/")[0].lower() == self.room.lower():
                return
            body = (msg["body"] or "").strip()
            if not body:
                return
            sender_jid = str(msg["from"]).split("/")[0]
            self._append_log("private", sender_jid, body)
            cmd_text = body[len(PREFIX):] if (PREFIX and body.startswith(PREFIX)) else body
            await self.dispatch_command(sender_jid, cmd_text, sender_jid, False)
        except Exception as e:
            print("on_private_message error:", e)

    async def dispatch_command(self, sender, raw_text, target, is_group):
        parts = raw_text.strip().split(None, 1)
        if not parts:
            return
        cmd = parts[0].strip().lower()
        args = parts[1] if len(parts) > 1 else ""

        handler = self.commands.get(cmd) or self.disabled_commands.get(cmd)
        if not handler:
            return

        if not self._is_owner(sender):
            level = self._get_user_level(sender, is_group)
            if level < 0:
                return
            if cmd in self.disabled_commands:
                await self.reply(target, f"الأمر '{cmd}' معطل حالياً.", is_group)
                return
            required = self.command_access.get(cmd, 0)
            if level < required:
                await self.reply(
                    target,
                    f"صلاحيتك ({level}) لا تكفي لتنفيذ '{cmd}' (المطلوب: {required}).",
                    is_group,
                )
                return

        try:
            await handler(sender, args, target, is_group)
        except Exception as e:
            await self.reply(target, f"حدث خطأ أثناء تنفيذ '{cmd}': {e}", is_group)

    # -----------------------------------------------------
    # أوامر الصلاحيات والمساعدة
    # -----------------------------------------------------
    async def cmd_help(self, sender, args, target, is_group):
        lvl = self._get_user_level(sender, is_group)
        role_label = "مالك البوت (Owner)" if self._is_owner(sender) else f"مستوى {lvl}"
        allowed = sorted(
            k for k, req in self.command_access.items()
            if lvl >= req and k not in self.disabled_commands
        )
        text = f"صلاحيتك: {role_label}\nالأوامر المتاحة ({len(allowed)}):\n" + "، ".join(allowed)

        sent_pm = False
        room_domain = self.room.lower().split("@")[-1] if "@" in self.room else ""
        if not is_group or ("@" in sender and not sender.lower().endswith(room_domain)):
            sent_pm = self.send_private(sender, text[:900])

        if not sent_pm:
            chunk = 14
            for i in range(0, len(allowed), chunk):
                part = "، ".join(allowed[i:i + chunk])
                self.send_room(f"الأوامر ({i + 1}-{min(i + chunk, len(allowed))}/{len(allowed)}): {part}")

    async def cmd_set_access(self, sender, args, target, is_group):
        if self._get_user_level(sender, is_group) < 100:
            await self.reply(target, "هذا الأمر مخصص للإدارة العليا.", is_group)
            return
        parts = args.strip().split()
        if len(parts) < 2:
            await self.reply(target, "الاستخدام: منح-صلاحية <jid> <المستوى: -1..100> [local|global]", is_group)
            return
        jid = parts[0]
        try:
            level = int(parts[1])
        except ValueError:
            await self.reply(target, "المستوى يجب أن يكون رقماً.", is_group)
            return
        scope = parts[2].lower() if len(parts) > 2 and parts[2].lower() in ("local", "global") else "global"
        if not self._set_user_level(jid, level, scope=scope):
            await self.reply(target, "لا يمكن تعديل صلاحيات مالك البوت (Owner).", is_group)
            return
        await self.reply(target, f"تم ضبط صلاحية {jid} إلى {level} ({scope}).", is_group)

    async def cmd_ban_user_bot(self, sender, args, target, is_group):
        if self._get_user_level(sender, is_group) < 100:
            await self.reply(target, "هذا الأمر مخصص للإدارة العليا.", is_group)
            return
        jid = args.strip()
        if "@" not in jid:
            await self.reply(target, "الاستخدام: حظر-مستخدم <حساب@خادم>", is_group)
            return
        if not self._set_user_level(jid, -1, scope="global"):
            await self.reply(target, "لا يمكن حظر مالك البوت (Owner).", is_group)
            return
        await self.reply(target, f"تم حظر {jid} من استخدام أوامر البوت.", is_group)

    async def cmd_check_access(self, sender, args, target, is_group):
        who = args.strip() or sender
        if self._is_owner(who):
            await self.reply(target, f"{who} هو مالك البوت (Owner - صلاحيات مطلقة).", is_group)
            return
        lvl = self._get_user_level(who, is_group)
        await self.reply(target, f"صلاحية {who}: {lvl}", is_group)

    # -----------------------------------------------------
    # الدفعة 2
    # -----------------------------------------------------
    async def cmd_test(self, sender, args, target, is_group):
        await self.reply(target, "نجح الاختبار!", is_group)

    async def cmd_poke(self, sender, args, target, is_group):
        if not is_group:
            await self.reply(target, "هذا الأمر يعمل داخل الغرفة فقط.", is_group)
            return
        nick = args.strip()
        if not nick:
            await self.reply(target, "الاستخدام: وخز <اللقب>", is_group)
            return
        data = self._load_json(POKES_FILE, {})
        phrases = data.get(self.room.lower(), [
            "يوكز %s بلطف",
            "ينبه %s إلى وجوده",
            "يرسل تحية سريعة إلى %s",
        ])
        phrase = random.choice(phrases)
        msg_text = phrase % nick if "%s" in phrase else f"{phrase} {nick}"
        self.send_room(f"/me {msg_text}")

    async def cmd_poke_add(self, sender, args, target, is_group):
        if "%s" not in args:
            await self.reply(target, "يجب أن تحتوي العبارة على %s مكان اللقب.", is_group)
            return
        data = self._load_json(POKES_FILE, {})
        room_list = data.setdefault(self.room.lower(), [])
        if len(room_list) >= 20:
            await self.reply(target, "تم الوصول للحد الأقصى (20 عبارة).", is_group)
            return
        room_list.append(args.strip())
        self._save_json(POKES_FILE, data)
        await self.reply(target, "تمت إضافة عبارة الوخز.", is_group)

    async def cmd_poke_list(self, sender, args, target, is_group):
        data = self._load_json(POKES_FILE, {})
        room_list = data.get(self.room.lower(), [])
        if not room_list:
            await self.reply(target, "لا توجد عبارات مخصصة.", is_group)
            return
        await self.reply(target, "\n".join(f"{i+1}. {p}" for i, p in enumerate(room_list)), is_group)

    async def cmd_disco(self, sender, args, target, is_group):
        server = args.strip().split()[0] if args.strip() else ""
        if not server:
            await self.reply(target, "الاستخدام: ديسكو <خادم>", is_group)
            return
        try:
            info = await self["xep_0030"].get_items(jid=server)
            items = info["disco_items"]["items"]
            if not items:
                await self.reply(target, "لا توجد عناصر.", is_group)
                return
            lines = [f"{i+1}. {it[1] or it[0]} ({it[0]})" for i, it in enumerate(items[:15])]
            await self.reply(target, "عناصر الخادم:\n" + "\n".join(lines), is_group)
        except Exception as e:
            await self.reply(target, f"تعذر جلب العناصر: {e}", is_group)

    async def cmd_features(self, sender, args, target, is_group):
        jid = args.strip() or sender
        try:
            info = await self["xep_0030"].get_info(jid=jid)
            feats = sorted(info["disco_info"]["features"])
            if not feats:
                await self.reply(target, "لم يتم العثور على ميزات.", is_group)
                return
            lines = "\n".join(f"- {f}" for f in feats[:25])
            if not self.send_private(sender, f"ميزات {jid}:\n{lines}"):
                self.send_room(f"ميزات {jid}: " + "، ".join(feats[:10]))
        except Exception as e:
            await self.reply(target, f"تعذر جلب الميزات: {e}", is_group)

    async def cmd_dns(self, sender, args, target, is_group):
        query = args.strip()
        if not query:
            await self.reply(target, "الاستخدام: دي-إن-إس <نطاق أو IP>", is_group)
            return
        try:
            addrs = await asyncio.to_thread(socket.gethostbyname_ex, query)
            await self.reply(target, f"{query}: " + ", ".join(addrs[2]), is_group)
        except Exception:
            await self.reply(target, "لم يتم العثور على نتيجة.", is_group)

    async def cmd_tld(self, sender, args, target, is_group):
        code = args.strip().lower().lstrip(".")
        if not code:
            await self.reply(target, "الاستخدام: نطاق <رمز مثل sy أو iq>", is_group)
            return
        tlds = self._load_json(TLDS_FILE, {
            "sy": "سوريا", "iq": "العراق", "eg": "مصر", "sa": "السعودية",
            "jo": "الأردن", "lb": "لبنان", "ru": "روسيا", "de": "ألمانيا",
        })
        res = tlds.get(code, "غير موجود في القائمة المحلية.")
        await self.reply(target, f"{code}: {res}", is_group)

    async def cmd_access_ext(self, sender, args, target, is_group):
        acc = self._load_json(ACCESS_FILE, {"global": {}, "local": {}})
        glob_admins = [k for k, v in acc.get("global", {}).items() if v >= 40]
        glob_ign = [k for k, v in acc.get("global", {}).items() if v < 0]
        local_map = acc.get("local", {}).get(self.room.lower(), {})
        loc_admins = [k for k, v in local_map.items() if v >= 40]
        loc_ign = [k for k, v in local_map.items() if v < 0]
        text = (
            f"مالك البوت: {BOT_OWNER_JID}\n"
            "إداريو العموم: " + (", ".join(glob_admins) or "لا يوجد") + "\n"
            "محظورو العموم: " + (", ".join(glob_ign) or "لا يوجد") + "\n"
            "إداريو الغرفة: " + (", ".join(loc_admins) or "لا يوجد") + "\n"
            "محظورو الغرفة: " + (", ".join(loc_ign) or "لا يوجد")
        )
        if not self.send_private(sender, text):
            self.send_room(text)

    async def cmd_google(self, sender, args, target, is_group):
        q = args.strip()
        if not q:
            await self.reply(target, "الاستخدام: بحث <كلمة أو عبارة>", is_group)
            return

        def _search():
            url = "https://api.duckduckgo.com/?q=" + urllib.parse.quote(q) + "&format=json&no_html=1"
            req = urllib.request.Request(url, headers={"User-Agent": "StormBot/1.0"})
            with urllib.request.urlopen(req, timeout=8) as r:
                return json.loads(r.read().decode("utf-8", errors="ignore"))

        try:
            data = await asyncio.to_thread(_search)
            abstract = data.get("AbstractText") or data.get("Heading")
            link = data.get("AbstractURL") or ""
            if abstract:
                await self.reply(target, f"{abstract}\n{link}".strip(), is_group)
            else:
                await self.reply(target, "لم يتم العثور على نتيجة مباشرة.", is_group)
        except Exception as e:
            await self.reply(target, f"تعذر إتمام البحث: {e}", is_group)

    async def cmd_greet(self, sender, args, target, is_group):
        if "=" not in args:
            await self.reply(target, "الاستخدام: ترحيب <حساب>=<نص> أو <حساب>=", is_group)
            return
        who, text = [x.strip() for x in args.split("=", 1)]
        data = self._load_json(GREETZ_FILE, {})
        room_map = data.setdefault(self.room.lower(), {})
        if not text:
            room_map.pop(who.lower(), None)
            self._save_json(GREETZ_FILE, data)
            await self.reply(target, f"تم حذف ترحيب {who}.", is_group)
            return
        room_map[who.lower()] = text
        self._save_json(GREETZ_FILE, data)
        await self.reply(target, f"تم حفظ ترحيب {who}.", is_group)

    async def cmd_greetex(self, sender, args, target, is_group):
        if "=" not in args:
            await self.reply(target, "الاستخدام: ترحيب-رتبة <owner|admin|member|none>=<نص>", is_group)
            return
        role, text = [x.strip().lower() for x in args.split("=", 1)]
        if role not in ("owner", "admin", "member", "none"):
            await self.reply(target, "الرتب المتاحة: owner, admin, member, none", is_group)
            return
        data = self._load_json(GREETEX_FILE, {})
        room_map = data.setdefault(self.room.lower(), {})
        if not text:
            room_map.pop(role, None)
            self._save_json(GREETEX_FILE, data)
            await self.reply(target, f"تم حذف ترحيب رتبة {role}.", is_group)
            return
        room_map.setdefault(role, []).append(args.split("=", 1)[1].strip())
        self._save_json(GREETEX_FILE, data)
        await self.reply(target, f"تمت إضافة ترحيب لرتبة {role}.", is_group)

    async def cmd_commands_list(self, sender, args, target, is_group):
        names = sorted(self.commands.keys())
        text = f"عدد الأوامر ({len(names)}):\n" + "، ".join(names)
        if not self.send_private(sender, text[:900]):
            self.send_room(f"عدد الأوامر ({len(names)}): " + "، ".join(names[:20]))

    # -----------------------------------------------------
    # الدفعة 3
    # -----------------------------------------------------
    def _format_elapsed(self, seconds):
        seconds = max(0, int(seconds))
        days, rem = divmod(seconds, 86400)
        hours, rem = divmod(rem, 3600)
        mins, secs = divmod(rem, 60)
        parts = []
        if days:
            parts.append(f"{days}ي")
        if hours:
            parts.append(f"{hours}س")
        if mins:
            parts.append(f"{mins}د")
        parts.append(f"{secs}ث")
        return " ".join(parts)

    async def cmd_horoscope(self, sender, args, target, is_group):
        signs = [
            "الحمل", "الثور", "الجوزاء", "السرطان", "الأسد", "العذراء",
            "الميزان", "العقرب", "القوس", "الجدي", "الدلو", "الحوت",
        ]
        key = args.strip()
        if not key or key == "الأبراج":
            await self.reply(target, "الأبراج: " + "، ".join(signs), is_group)
            return
        if key not in signs:
            await self.reply(target, "برج غير معروف. اكتب: برج الأبراج", is_group)
            return
        await self.reply(target, f"برج {key}: خدمة الأبراج الخارجية القديمة متوقفة حالياً.", is_group)

    async def cmd_uptime(self, sender, args, target, is_group):
        server = args.strip() or self.boundjid.host
        try:
            info = await self["xep_0030"].get_info(jid=server)
            await self.reply(target, f"الخادم {server} يستجيب (ميزات: {len(info['disco_info']['features'])}).", is_group)
        except Exception as e:
            await self.reply(target, f"تعذر فحص {server}: {e}", is_group)

    async def cmd_botup(self, sender, args, target, is_group):
        elapsed = self._format_elapsed(time.time() - BOT_START_TIME)
        await self.reply(target, f"مدة تشغيل ستورم: {elapsed}", is_group)

    async def cmd_here(self, sender, args, target, is_group):
        if not is_group:
            await self.reply(target, "هذا الأمر للغرف فقط.", is_group)
            return
        try:
            occupants = self["xep_0045"].get_roster(self.room) or []
            await self.reply(target, f"المتواجدون ({len(occupants)}): " + "، ".join(occupants), is_group)
        except Exception:
            await self.reply(target, f"الغرفة: {self.room} | الحالة: {'داخل' if self.joined else 'خارج'}", is_group)

    async def cmd_invite(self, sender, args, target, is_group):
        parts = args.strip().split(" ", 1)
        if not parts or "@" not in parts[0]:
            await self.reply(target, "الاستخدام: دعوة <حساب@خادم> [السبب]", is_group)
            return
        jid = parts[0].strip()
        reason = parts[1].strip() if len(parts) > 1 else f"دعوة من {sender}"
        self["xep_0045"].invite(self.room, jid, reason=reason)
        await self.reply(target, f"تم إرسال دعوة إلى {jid}.", is_group)

    async def _muc_set_role_or_aff(self, target_attr, target_val, role_or_aff, val, reason):
        query = ET.Element("{http://jabber.org/protocol/muc#admin}query")
        item = ET.SubElement(query, "item", {target_attr: target_val, role_or_aff: val})
        if reason:
            r_el = ET.SubElement(item, "reason")
            r_el.text = reason
        iq = self.Iq()
        iq["type"] = "set"
        iq["to"] = self.room
        iq.append(query)
        await iq.send()

    async def cmd_kick(self, sender, args, target, is_group):
        parts = args.strip().split(" ", 1)
        if not parts or not parts[0]:
            await self.reply(target, "الاستخدام: طرد <اللقب> [السبب]", is_group)
            return
        nick = parts[0].strip()
        reason = parts[1].strip() if len(parts) > 1 else f"بواسطة {sender}"
        await self._muc_set_role_or_aff("nick", nick, "role", "none", reason)
        await self.reply(target, f"تم طرد {nick}.", is_group)

    async def cmd_ban(self, sender, args, target, is_group):
        parts = args.strip().split(" ", 1)
        if not parts or "@" not in parts[0]:
            await self.reply(target, "الاستخدام: حظر <حساب@خادم> [السبب]", is_group)
            return
        jid = parts[0].strip()
        reason = parts[1].strip() if len(parts) > 1 else f"بواسطة {sender}"
        await self._muc_set_role_or_aff("jid", jid, "affiliation", "outcast", reason)
        await self.reply(target, f"تم حظر {jid}.", is_group)

    async def cmd_unban(self, sender, args, target, is_group):
        jid = args.strip()
        if "@" not in jid:
            await self.reply(target, "الاستخدام: فك-حظر <حساب@خادم>", is_group)
            return
        await self._muc_set_role_or_aff("jid", jid, "affiliation", "none", "فك الحظر")
        await self.reply(target, f"تم فك الحظر عن {jid}.", is_group)

    async def cmd_macro_add(self, sender, args, target, is_group):
        parts = args.strip().split(" ", 1)
        if len(parts) < 2:
            await self.reply(target, "الاستخدام: إضافة-ماكرو <الاسم> <الأمر>", is_group)
            return
        macros = self._load_json(MACROS_FILE, {})
        macros[parts[0].strip().lower()] = parts[1].strip()
        self._save_json(MACROS_FILE, macros)
        await self.reply(target, f"تم حفظ الماكرو {parts[0].strip()}.", is_group)

    async def cmd_macro_del(self, sender, args, target, is_group):
        key = args.strip().lower()
        macros = self._load_json(MACROS_FILE, {})
        if key in macros:
            del macros[key]
            self._save_json(MACROS_FILE, macros)
            await self.reply(target, f"تم حذف الماكرو {key}.", is_group)
        else:
            await self.reply(target, "الماكرو غير موجود.", is_group)

    async def cmd_macro_list(self, sender, args, target, is_group):
        macros = self._load_json(MACROS_FILE, {})
        if not macros:
            await self.reply(target, "لا توجد ماكروات محفوظة.", is_group)
            return
        await self.reply(target, "\n".join(f"- {k} -> {v}" for k, v in macros.items()), is_group)

    async def cmd_xmpp_ping(self, sender, args, target, is_group):
        jid = args.strip() or self.boundjid.host
        t0 = time.time()
        try:
            rtt = await self["xep_0199"].ping(jid, timeout=10)
            elapsed = rtt if isinstance(rtt, (int, float)) else (time.time() - t0)
            await self.reply(target, f"رد من {jid} خلال {elapsed:.3f} ثانية.", is_group)
        except Exception as e:
            await self.reply(target, f"تعذر قياس زمن الاستجابة لـ {jid}: {e}", is_group)

    # -----------------------------------------------------
    # الدفعة 4
    # -----------------------------------------------------
    def _safe_calc(self, expr):
        ops = {
            ast.Add: operator.add, ast.Sub: operator.sub,
            ast.Mult: operator.mul, ast.Div: operator.truediv,
            ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
            ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos,
        }
        node = ast.parse(expr, mode="eval").body

        def _eval(n):
            if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
                return n.value
            if isinstance(n, ast.BinOp) and type(n.op) in ops:
                return ops[type(n.op)](_eval(n.left), _eval(n.right))
            if isinstance(n, ast.UnaryOp) and type(n.op) in ops:
                return ops[type(n.op)](_eval(n.operand))
            raise ValueError("تعبير غير مسموح")

        return _eval(node)

    async def cmd_commout(self, sender, args, target, is_group):
        name = args.strip().lower()
        if not name:
            disabled = sorted(self.disabled_commands.keys())
            await self.reply(target, "الأوامر المعطلة: " + ("، ".join(disabled) if disabled else "لا يوجد"), is_group)
            return
        if name in self.commands and name not in ("تفعيل-عام", "تعطيل-عام", "مساعدة", "منح-صلاحية"):
            self.disabled_commands[name] = self.commands.pop(name)
            await self.reply(target, f"تم تعطيل الأمر '{name}' مؤقتاً.", is_group)
        else:
            await self.reply(target, "الأمر غير موجود أو محمي.", is_group)

    async def cmd_commadd(self, sender, args, target, is_group):
        name = args.strip().lower()
        if name in self.disabled_commands:
            self.commands[name] = self.disabled_commands.pop(name)
            await self.reply(target, f"تم إعادة تفعيل الأمر '{name}'.", is_group)
        else:
            await self.reply(target, "الأمر ليس ضمن المعطلين.", is_group)

    async def cmd_calc(self, sender, args, target, is_group):
        expr = args.strip().replace("^", "**")
        if not expr:
            await self.reply(target, "الاستخدام: احسب <عملية حسابية>", is_group)
            return
        try:
            await self.reply(target, f"النتيجة: {self._safe_calc(expr)}", is_group)
        except Exception:
            await self.reply(target, "تعذر حساب التعبير.", is_group)

    async def cmd_q_get(self, sender, args, target, is_group):
        key = args.strip().lower()
        if not key:
            await self.reply(target, "الاستخدام: معلومة <الكلمة>", is_group)
            return
        db = self._load_json(LOCALDB_FILE, {})
        await self.reply(target, f"{key}: {db[key]}" if key in db else f"لا أملك معلومة عن '{key}'.", is_group)

    async def cmd_q_set(self, sender, args, target, is_group):
        if "=" not in args:
            await self.reply(target, "الاستخدام: احفظ-معلومة <الكلمة>=<النص>", is_group)
            return
        key, val = [x.strip() for x in args.split("=", 1)]
        key_l = key.lower()
        db = self._load_json(LOCALDB_FILE, {})
        if not val:
            db.pop(key_l, None)
            self._save_json(LOCALDB_FILE, db)
            await self.reply(target, f"تم حذف '{key}'.", is_group)
            return
        db[key_l] = f"{val} (بواسطة {sender})"
        self._save_json(LOCALDB_FILE, db)
        await self.reply(target, f"تم حفظ المعلومة '{key}'.", is_group)

    async def cmd_q_rand(self, sender, args, target, is_group):
        db = self._load_json(LOCALDB_FILE, {})
        if not db:
            await self.reply(target, "قاعدة المعلومات فارغة.", is_group)
            return
        key = random.choice(list(db.keys()))
        await self.reply(target, f"{key}: {db[key]}", is_group)

    async def cmd_q_search(self, sender, args, target, is_group):
        q = args.strip().lower()
        if not q:
            await self.reply(target, "الاستخدام: بحث-معلومة <نص>", is_group)
            return
        db = self._load_json(LOCALDB_FILE, {})
        matches = [k for k in db if q in k]
        await self.reply(target, "المطابقات: " + "، ".join(matches[:30]) if matches else "لا توجد مطابقات.", is_group)

    async def cmd_q_count(self, sender, args, target, is_group):
        db = self._load_json(LOCALDB_FILE, {})
        await self.reply(target, f"عدد المعلومات المحفوظة: {len(db)}", is_group)

    async def cmd_quote(self, sender, args, target, is_group):
        await self.reply(target, "مصدر الاقتباسات القديم (bash.org.ru) غير متاح حالياً.", is_group)

    async def cmd_post(self, sender, args, target, is_group):
        if not args.strip():
            await self.reply(target, "الاستخدام: طرد-بريدي <رقم التتبع>", is_group)
            return
        await self.reply(target, "خدمة تتبع البريد الروسية القديمة غير متاحة حالياً.", is_group)

    async def cmd_rejoin(self, sender, args, target, is_group):
        self.leave_room()
        await asyncio.sleep(2)
        await self.join_room()

    async def cmd_setstatus(self, sender, args, target, is_group):
        parts = args.strip().split(" ", 1)
        show_map = {"متصل": None, "دردشة": "chat", "غائب": "away", "مشغول": "dnd", "بعيد": "xa"}
        show = show_map.get(parts[0], None) if parts and parts[0] else None
        status_text = parts[1] if (show is not None and len(parts) > 1) else args.strip()
        self.send_presence(pshow=show, pstatus=status_text or "متصل")
        await self.reply(target, "تم تحديث حالة البوت.", is_group)

    async def cmd_roster_show(self, sender, args, target, is_group):
        items = list(self.client_roster.keys())
        if not items:
            await self.reply(target, "قائمة جهات الاتصال فارغة.", is_group)
            return
        await self.reply(target, "\n".join(f"{i+1}. {j}" for i, j in enumerate(items[:30])), is_group)

    async def cmd_roster_add(self, sender, args, target, is_group):
        jid = args.strip()
        if "@" not in jid:
            await self.reply(target, "الاستخدام: إضافة-جهة <حساب@خادم>", is_group)
            return
        self.send_presence_subscription(pto=jid, ptype="subscribe")
        await self.reply(target, f"تم إرسال طلب اشتراك إلى {jid}.", is_group)

    async def cmd_roster_del(self, sender, args, target, is_group):
        jid = args.strip()
        if "@" not in jid:
            await self.reply(target, "الاستخدام: حذف-جهة <حساب@خادم>", is_group)
            return
        self.send_presence_subscription(pto=jid, ptype="unsubscribe")
        await self.reply(target, f"تم إلغاء الاشتراك مع {jid}.", is_group)

    async def cmd_roulette(self, sender, args, target, is_group):
        if not is_group:
            await self.reply(target, "هذه اللعبة تعمل داخل الغرفة فقط.", is_group)
            return
        if self._is_bot_admin(sender, is_group):
            await self.reply(target, "لا أجرؤ على إطلاق النار على الإدارة.", is_group)
            return
        if random.randrange(0, 2) == 0:
            self.send_room(f"/me أطلق النار على {sender}!")
            try:
                await self._muc_set_role_or_aff("nick", sender, "role", "none", "روليت روسية")
            except Exception:
                pass
        else:
            await self.reply(target, "نقرة فارغة... نجوت هذه المرة!", is_group)

    # -----------------------------------------------------
    # الدفعة 5
    # -----------------------------------------------------
    async def cmd_weather(self, sender, args, target, is_group):
        code = args.strip().upper()
        if not code:
            await self.reply(target, "الاستخدام: طقس <رمز المحطة مثل OSLK أو EGLL>", is_group)
            return
        await self.reply(target, f"مكتبة pymetar القديمة غير مفعلة؛ يمكن ربط '{code}' بواجهة Open-Meteo.", is_group)

    async def cmd_poll_new(self, sender, args, target, is_group):
        q = args.strip()
        if not q:
            await self.reply(target, "الاستخدام: تصويت-جديد <السؤال>", is_group)
            return
        votes = self._load_json(VOTES_FILE, {})
        votes[self.room.lower()] = {"question": q, "creator": sender, "active": False, "options": {}, "voters": []}
        self._save_json(VOTES_FILE, votes)
        await self.reply(target, f"تم إنشاء التصويت: {q}\nأضف خيارات عبر: خيار-تصويت <النص>", is_group)

    async def cmd_poll_add(self, sender, args, target, is_group):
        opt = args.strip()
        votes = self._load_json(VOTES_FILE, {})
        poll = votes.get(self.room.lower())
        if not poll:
            await self.reply(target, "لا يوجد تصويت حالي.", is_group)
            return
        key = str(len(poll["options"]) + 1)
        poll["options"][key] = {"text": opt, "count": 0}
        self._save_json(VOTES_FILE, votes)
        await self.reply(target, f"تمت إضافة الخيار ({key}): {opt}", is_group)

    async def cmd_poll_start(self, sender, args, target, is_group):
        votes = self._load_json(VOTES_FILE, {})
        poll = votes.get(self.room.lower())
        if not poll or not poll["options"]:
            await self.reply(target, "أضف خيارات أولاً قبل بدء التصويت.", is_group)
            return
        poll["active"] = True
        self._save_json(VOTES_FILE, votes)
        lines = (
            [f"بدأ التصويت: {poll['question']}"]
            + [f"{k}. {v['text']}" for k, v in poll["options"].items()]
            + ["للتصويت اكتب: صوت <رقم الخيار>"]
        )
        self.send_room("\n".join(lines))

    async def cmd_poll_vote(self, sender, args, target, is_group):
        key = args.strip()
        votes = self._load_json(VOTES_FILE, {})
        poll = votes.get(self.room.lower())
        if not poll or not poll.get("active"):
            await self.reply(target, "لا يوجد تصويت نشط حالياً.", is_group)
            return
        if sender in poll["voters"]:
            await self.reply(target, "لقد صوتّ مسبقاً.", is_group)
            return
        if key not in poll["options"]:
            await self.reply(target, "رقم خيار غير صحيح.", is_group)
            return
        poll["options"][key]["count"] += 1
        poll["voters"].append(sender)
        self._save_json(VOTES_FILE, votes)
        await self.reply(target, "تم تسجيل صوتك.", is_group)

    async def cmd_poll_result(self, sender, args, target, is_group):
        votes = self._load_json(VOTES_FILE, {})
        poll = votes.get(self.room.lower())
        if not poll:
            await self.reply(target, "لا يوجد تصويت.", is_group)
            return
        poll["active"] = False
        self._save_json(VOTES_FILE, votes)
        lines = (
            [f"نتائج التصويت: {poll['question']}"]
            + [f"{k}. {v['text']} — {v['count']} صوت" for k, v in poll["options"].items()]
        )
        await self.reply(target, "\n".join(lines), is_group)

    async def cmd_version(self, sender, args, target, is_group):
        jid = args.strip() or self.boundjid.host
        try:
            info = await self["xep_0030"].get_info(jid=jid)
            identities = info["disco_info"].get("identities", [])
            desc = ", ".join(f"{i[0]}/{i[1]} ({i[2]})" for i in identities) if identities else "بدون هوية معلنة"
            await self.reply(target, f"معلومات {jid}: {desc}", is_group)
        except Exception as e:
            await self.reply(target, f"تعذر جلب إصدار {jid}: {e}", is_group)

    async def cmd_vcard(self, sender, args, target, is_group):
        jid = args.strip() or sender
        iq = self.Iq()
        iq["type"] = "get"
        iq["to"] = jid
        iq.append(ET.Element("{vcard-temp}vCard"))
        try:
            res = await iq.send(timeout=8)
            vc = res.xml.find("{vcard-temp}vCard")
            if vc is None:
                await self.reply(target, "لا توجد بطاقة vCard متاحة.", is_group)
                return
            fields = []
            for tag, label in (("FN", "الاسم"), ("NICKNAME", "اللقب"), ("EMAIL", "البريد"), ("URL", "الموقع")):
                el = vc.find(f"{{vcard-temp}}{tag}")
                if el is not None and el.text:
                    fields.append(f"{label}: {el.text}")
            await self.reply(target, "\n".join(fields) or "بطاقة vCard فارغة.", is_group)
        except Exception as e:
            await self.reply(target, f"تعذر قراءة vCard: {e}", is_group)

    async def cmd_status(self, sender, args, target, is_group):
        nick = args.strip() or sender
        await self.reply(target, f"المستخدم: {nick} | الغرفة: {self.room}", is_group)

    async def cmd_botupd(self, sender, args, target, is_group):
        await self.reply(target, "مستودع StormBot القديم على Google Code متوقف؛ التحديثات تتم يدوياً.", is_group)

    async def cmd_trans(self, sender, args, target, is_group):
        parts = args.strip().split(None, 2)
        if len(parts) < 3:
            await self.reply(target, "الاستخدام: ترجمة <من> <إلى> <النص>", is_group)
            return
        await self.reply(target, "محرك الترجمة القديم غير متاح؛ اربط هذا الأمر بـ API ترجمة حديث.", is_group)

    async def cmd_turn(self, sender, args, target, is_group):
        text = args.strip()
        if not text:
            await self.reply(target, "الاستخدام: قلب <نص>", is_group)
            return
        en_to_ar = str.maketrans("qwertyuiop[]asdfghjkl;'zxcvbnm,./", "ضصثقفغعهخحجدشسيبلاتنمكطئءؤرلاىةوزظ")
        ar_to_en = str.maketrans("ضصثقفغعهخحجدشسيبلاتنمكطئءؤرلاىةوزظ", "qwertyuiop[]asdfghjkl;'zxcvbnm,./")
        converted = text.translate(ar_to_en) if re.search(r"[ا-ي]", text) else text.translate(en_to_ar)
        await self.reply(target, converted, is_group)

    async def cmd_testiq(self, sender, args, target, is_group):
        mode = args.strip().lower()
        cfg = self._load_json(TESTIQ_FILE, {})
        room_cfg = cfg.setdefault(self.room.lower(), {"enabled": False, "trials": 3})
        if mode in ("تشغيل", "on"):
            room_cfg["enabled"] = True
            self._save_json(TESTIQ_FILE, cfg)
            await self.reply(target, "تم تفعيل إعداد اختبار IQ للغرفة.", is_group)
        elif mode in ("إيقاف", "off"):
            room_cfg["enabled"] = False
            self._save_json(TESTIQ_FILE, cfg)
            await self.reply(target, "تم إيقاف إعداد اختبار IQ للغرفة.", is_group)
        else:
            state = "مفعّل" if room_cfg.get("enabled") else "متوقف"
            await self.reply(target, f"حالة اختبار IQ: {state}", is_group)


async def _run_bot():
    bot = StormBot(BOT_JID, BOT_PASSWORD, ROOM, NICK)
    bot.connect()
    try:
        while True:
            await asyncio.sleep(3600)
    except (KeyboardInterrupt, asyncio.CancelledError):
        bot.disconnect()


def main():
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    asyncio.run(_run_bot())


if __name__ == "__main__":
    main()
