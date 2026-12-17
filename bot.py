import asyncio
import logging
import os
import slixmpp

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")


class StormBot(slixmpp.ClientXMPP):

    def __init__(self, jid, password, room, nick):
        super().__init__(jid, password)
        self.room = room
        self.nick = nick

        self.use_ipv6 = False
        self.enable_plaintext = True

        self.add_event_handler("session_start", self.session_start)
        self.add_event_handler("groupchat_message", self.groupchat_message)

        self.register_plugin("xep_0030")  # Service Discovery
        self.register_plugin("xep_0045")  # Multi-User Chat (MUC)
        self.register_plugin("xep_0199")  # XMPP Ping

    async def session_start(self, event):
        logging.info("Connected and authenticated as %s", self.boundjid.full)
        self.send_presence()
        await self.get_roster()
        self.plugin["xep_0045"].join_muc(
            self.room,
            self.nick,
            wait=True,
        )
        logging.info("Joined room %s as %s", self.room, self.nick)

    def groupchat_message(self, msg):
        if msg["mucnick"] == self.nick:
            return

        body = (msg["body"] or "").strip()
        sender = msg["mucnick"]

        if body == "!ping":
            self.send_message(
                mto=msg["from"].bare,
                mbody=f"بونغ {sender}! البوت شغال تمام.",
                mtype="groupchat",
            )
        elif body == "!help":
            self.send_message(
                mto=msg["from"].bare,
                mbody="الأوامر المتاحة: !ping لفحص الاتصال، !help لعرض المساعدة.",
                mtype="groupchat",
            )


def main():
    jid = os.environ.get("XMPP_JID", "").strip()
    password = os.environ.get("XMPP_PASSWORD", "").strip()
    room = os.environ.get("XMPP_ROOM", "").strip()
    nick = os.environ.get("XMPP_NICK", "StormBot").strip() or "StormBot"

    if not jid or not password or not room:
        raise ValueError("Missing required environment variables: XMPP_JID, XMPP_PASSWORD, XMPP_ROOM")

    xmpp = StormBot(jid, password, room, nick)
    xmpp.credentials["password"] = password
    xmpp.connect()
    asyncio.get_event_loop().run_forever()


if __name__ == "__main__":
    main()
