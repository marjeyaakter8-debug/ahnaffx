# MX BD EDITZ - Telegram Bot Host
import os, json, time, threading, requests
from http.server import HTTPServer, BaseHTTPRequestHandler

TOKEN = os.environ["BOT_TOKEN"]
ADMIN = int(os.environ["ADMIN_ID"])
os.makedirs("files", exist_ok=True)
try:
    bots = json.load(open("bots.json"))
except (OSError, ValueError):
    bots = {}
draft = {}

def api(token, method, files=None, **data):
    r = requests.post(f"https://api.telegram.org/bot{token}/{method}", data=data, files=files, timeout=60).json()
    if not r["ok"]:
        raise RuntimeError(r["description"])
    return r["result"]

def say(chat, text):
    api(TOKEN, "sendMessage", chat_id=chat, text=text)

def save():
    with open("bots.json", "w") as f:
        json.dump(bots, f)

def serve(user):
    cfg, offset = bots[user], 0
    while bots.get(user) is cfg:
        try:
            for u in api(cfg["token"], "getUpdates", offset=offset, timeout=25):
                offset = u["update_id"] + 1
                m = u.get("message", {})
                if bots.get(user) is not cfg or not m.get("text", "").startswith("/start"):
                    continue
                chat, text = m["chat"]["id"], f"Welcome to {cfg['name']}!"
                if cfg["pic"]:
                    api(cfg["token"], "sendPhoto", chat_id=chat, photo=cfg["pic"], caption=text)
                else:
                    api(cfg["token"], "sendMessage", chat_id=chat, text=text)
                for name, path in cfg["files"]:
                    with open(path, "rb") as f:
                        api(cfg["token"], "sendDocument", files={"document": (name, f)}, chat_id=chat)
        except Exception as e:
            print(user, type(e).__name__)
            time.sleep(5)

def run(user):
    threading.Thread(target=serve, args=(user,), daemon=True).start()

def handle(m):
    chat = m["chat"]["id"]
    if m.get("from", {}).get("id") != ADMIN:
        return say(chat, "Private bot.")
    text, d = m.get("text", "").strip(), draft.get(chat)
    if text == "/newbot":
        draft[chat] = {"step": "name", "files": []}
        return say(chat, "1/4 Send the bot name.")
    if text == "/list":
        return say(chat, "\n".join(f"@{u} - {c['name']}" for u, c in bots.items()) or "No bots yet.")
    if text.startswith("/stop "):
        found = bots.pop(text[6:].strip().lstrip("@"), None)
        save()
        return say(chat, "Stopped." if found else "Bot not found.")
    if not d:
        return say(chat, "MX BD EDITZ Hosting\n/newbot\n/list\n/stop @username")
    if d["step"] == "name" and text:
        d.update(name=text[:64], step="pic")
        say(chat, "2/4 Send a picture link, or /skip.")
    elif d["step"] == "pic" and (text == "/skip" or text.startswith("http")):
        d.update(pic="" if text == "/skip" else text, step="token")
        say(chat, "3/4 Send the bot token from @BotFather.")
    elif d["step"] == "token" and text:
        api(TOKEN, "deleteMessage", chat_id=chat, message_id=m["message_id"])
        if text == TOKEN:
            return say(chat, "Use a different bot's token.")
        user = api(text, "getMe")["username"]
        d.update(token=text, user=user, step="files")
        say(chat, f"@{user} found.\n4/4 Send files (max 20 MB each), then /done.")
    elif d["step"] == "files" and "document" in m:
        doc = m["document"]
        info = api(TOKEN, "getFile", file_id=doc["file_id"])
        data = requests.get(f"https://api.telegram.org/file/bot{TOKEN}/{info['file_path']}", timeout=60).content
        path = f"files/{doc['file_unique_id']}"
        with open(path, "wb") as f:
            f.write(data)
        d["files"].append([doc.get("file_name", "file"), path])
        say(chat, "File added. Send more or /done.")
    elif d["step"] == "files" and text == "/done":
        api(d["token"], "setMyName", name=d["name"])
        bots[d["user"]] = {k: d[k] for k in ("name", "pic", "token", "files")}
        save()
        run(d["user"])
        del draft[chat]
        say(chat, f"@{d['user']} is now hosted. Send it /start.")
    else:
        say(chat, "Please follow the current step, or /newbot to restart.")

class Ping(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")

port = int(os.environ.get("PORT", 10000))
threading.Thread(target=HTTPServer(("0.0.0.0", port), Ping).serve_forever, daemon=True).start()
for user in list(bots):
    run(user)

offset = 0
while True:
    try:
        for u in api(TOKEN, "getUpdates", offset=offset, timeout=30):
            offset = u["update_id"] + 1
            if "message" in u:
                try:
                    handle(u["message"])
                except Exception as e:
                    say(u["message"]["chat"]["id"], f"Failed ({type(e).__name__}). Try again.")
    except Exception as e:
        print(type(e).__name__)
        time.sleep(5)
