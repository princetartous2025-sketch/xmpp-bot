import asyncio
from datetime import datetime
import os
import slixmpp


class RoomBot(slixmpp.ClientXMPP):

  def __init__(self, jid, password, room, nick, admin_jid=""):
    super().__init__(jid, password)

    self.room = room
    self.nick = nick
    self.admin_jid = admin_jid.strip()
    self.seen_nicks = set()

    self.register_plugin("xep_0030")
    self.register_plugin("xep_0045")
    self.register_plugin("xep_0199")

    self.add_event_handler("session_start", self.start)
    self.add_event_handler("muc::%s::got_online" % self.room, self.on_join)
    self.add_event_handler(
        "muc::%s::got_offline" % self.room, self.on_leave
    )
    self.add_event_handler("groupchat_message", self.on_group_message)

  async def start(self, event):
    self.get_roster()
    self.send_presence()
    await self.plugin["xep_0045"].join_muc_async(self.room, self.nick)
    print(f"Connected as {self.boundjid} and joined {self.room}")

  def on_join(self, presence):
    nick = presence["muc"]["nick"]
    if nick == self.nick:
      return
    if nick not in self.seen_nicks:
      self.seen_nicks.add(nick)
      self.send_message(
          mto=self.room,
          mbody=f"أهلاً وسهلاً بك يا {nick} في الغرفة!",
          mtype="groupchat",
      )

  def on_leave(self, presence):
    nick = presence["muc"]["nick"]
    self.seen_nicks.discard(nick)

  def on_group_message(self, msg):
    if msg["mucnick"] == self.nick:
      return
    if msg["delay"]["stamp"]:
      return

    body = msg["body"].strip()
    sender_nick = msg["mucnick"]

    if body == "!ping":
      self.send_message(
          mto=self.room,
          mbody=f"بونغ! البوت شغال تمام يا {sender_nick}.",
          mtype="groupchat",
      )
    elif body == "!help":
      self.send_message(
          mto=self.room,
          mbody=(
              "الأوامر المتاحة:\n"
              "!ping — فحص أن البوت شغال\n"
              "!time — عرض الوقت الحالي\n"
              "!say نص — جعل البوت يكرر النص"
          ),
          mtype="groupchat",
      )
    elif body == "!time":
      now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
      self.send_message(
          mto=self.room,
          mbody=f"الوقت الحالي: {now_str}",
          mtype="groupchat",
      )
    elif body.startswith("!say "):
      text = body[5:].strip()
      if text:
        self.send_message(
            mto=self.room,
            mbody=text,
            mtype="groupchat",
        )


def main():
  jid = os.environ.get("XMPP_JID", "").strip()
  password = os.environ.get("XMPP_PASSWORD", "").strip()
  room = os.environ.get("XMPP_ROOM", "").strip()
  nick = os.environ.get("XMPP_NICK", "StormBot").strip()
  admin_jid = os.environ.get("XMPP_ADMIN", "").strip()

  if not jid or not password or not room:
    raise ValueError(
        "يرجى ضبط متغيرات البيئة: XMPP_JID و XMPP_PASSWORD و XMPP_ROOM"
    )

  xmpp = RoomBot(jid, password, room, nick, admin_jid)
  xmpp.connect()
  xmpp.process(forever=True)


if __name__ == "__main__":
  main()
