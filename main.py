import os, sys, sqlite3, uuid, secrets, hashlib, time, json, base64, urllib.parse, subprocess, threading
from datetime import datetime
from fastapi import FastAPI, Request, Header, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse, JSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware

DATA_DIR = os.getenv("DATA_DIR", "/var/lib/king-panel")
os.makedirs(DATA_DIR, exist_ok=True)
SECRET_FILE = os.path.join(DATA_DIR, "secret.txt")
DB_FILE = os.path.join(DATA_DIR, "king.db")
XRAY_JSON = "/tmp/xray.json"
PANEL_DOMAIN_ENV = os.getenv("PANEL_DOMAIN", "").strip()
ADMIN_USER_ENV = os.getenv("ADMIN_USER", "admin")
ADMIN_PASS_ENV = os.getenv("ADMIN_PASS", "admin")
Sessions = {}

def get_secret():
    if os.path.exists(SECRET_FILE):
        s = open(SECRET_FILE, encoding="utf-8").read().strip()
        if len(s) >= 6:
            return s
    s = secrets.token_hex(4)
    open(SECRET_FILE, "w", encoding="utf-8").write(s)
    return s

def db():
    con = sqlite3.connect(DB_FILE)
    con.row_factory = sqlite3.Row
    return con

def phash(p):
    return hashlib.sha256(p.encode("utf-8")).hexdigest()

def init_db():
    con = db()
    cur = con.cursor()
    cur.execute("CREATE TABLE IF NOT EXISTS admins(id INTEGER PRIMARY KEY, username TEXT UNIQUE, passhash TEXT, is_owner INTEGER)")
    cur.execute("CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE, uuid TEXT, sub_token TEXT UNIQUE, limit_bytes INTEGER, expire_at INTEGER, status TEXT, note TEXT, created_at INTEGER)")
    con.commit()
    cnt = cur.execute("SELECT COUNT(*) c FROM admins").fetchone()["c"]
    if cnt == 0:
        cur.execute("INSERT INTO admins(username,passhash,is_owner) VALUES(?,?,1)", (ADMIN_USER_ENV, phash(ADMIN_PASS_ENV)))
        con.commit()
    con.close()

def active_users():
    con = db()
    rows = con.execute("SELECT * FROM users WHERE status='active'").fetchall()
    con.close()
    return [dict(r) for r in rows]

def build_xray():
    secret = get_secret()
    users = active_users()
    vless = [{"id": u["uuid"], "email": u["username"]} for u in users]
    trojan = [{"password": u["uuid"], "email": u["username"]} for u in users]
    vmess = [{"id": u["uuid"], "email": u["username"]} for u in users]
    inbounds = [
        {"tag": "king-pro", "listen": "127.0.0.1", "port": 10001, "protocol": "vless", "settings": {"clients": vless, "decryption": "none"}, "streamSettings": {"network": "ws", "security": "none", "wsSettings": {"path": f"/cdn/{secret}/pro"}}},
        {"tag": "king-flash", "listen": "127.0.0.1", "port": 10002, "protocol": "vless", "settings": {"clients": vless, "decryption": "none"}, "streamSettings": {"network": "ws", "security": "none", "wsSettings": {"path": f"/cdn/{secret}/flash"}}},
        {"tag": "king-fire", "listen": "127.0.0.1", "port": 10003, "protocol": "trojan", "settings": {"clients": trojan}, "streamSettings": {"network": "ws", "security": "none", "wsSettings": {"path": f"/cdn/{secret}/fire"}}},
        {"tag": "king-diamond", "listen": "127.0.0.1", "port": 10004, "protocol": "vmess", "settings": {"clients": vmess}, "streamSettings": {"network": "ws", "security": "none", "wsSettings": {"path": f"/cdn/{secret}/diamond"}}},
        {"tag": "king-night", "listen": "127.0.0.1", "port": 10005, "protocol": "vless", "settings": {"clients": vless, "decryption": "none"}, "streamSettings": {"network": "httpupgrade", "security": "none", "httpupgradeSettings": {"path": f"/cdn/{secret}/night"}}}
    ]
    return {"log": {"loglevel": "warning"}, "inbounds": inbounds, "outbounds": [{"protocol": "freedom", "tag": "direct"}], "routing": {"rules": []}}

def save_xray():
    d = build_xray()
    open(XRAY_JSON, "w", encoding="utf-8").write(json.dumps(d, indent=2))
    return XRAY_JSON

def restart_xray_bg():
    try:
        subprocess.run(["pkill", "-f", "xray -c /tmp/xray.json"], check=False, timeout=5)
        time.sleep(1)
    except Exception:
        pass
    save_xray()
    try:
        subprocess.Popen(["/usr/local/bin/xray", "-c", XRAY_JSON], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        try:
            subprocess.Popen(["xray", "-c", XRAY_JSON], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass

def get_domain(req: Request):
    if PANEL_DOMAIN_ENV:
        return PANEL_DOMAIN_ENV.replace("https://", "").replace("http://", "").strip("/")
    h = req.headers.get("host", "") or req.headers.get("x-forwarded-host", "")
    if h:
        return h.split(",")[0].strip()
    return req.url.hostname or "localhost"

def build_links(user, domain, secret):
    uu = user["uuid"]
    def enc(s):
        return urllib.parse.quote(s, safe="")
    p_pro = f"/cdn/{secret}/pro"
    p_flash = f"/cdn/{secret}/flash"
    p_fire = f"/cdn/{secret}/fire"
    p_diamond = f"/cdn/{secret}/diamond"
    p_night = f"/cdn/{secret}/night"
    links = []
    links.append(f'vless://{uu}@{domain}:443?encryption=none&security=tls&sni={domain}&fp=chrome&alpn=http%2F1.1&type=ws&host={domain}&path={enc(p_pro)}&ed=2560#{enc("👑 KING-Pro")}')
    links.append(f'vless://{uu}@{domain}:443?encryption=none&security=tls&sni={domain}&fp=firefox&type=ws&host={domain}&path={enc(p_flash)}&ed=2560#{enc("⚡ KING-Flash")}')
    links.append(f'trojan://{uu}@{domain}:443?security=tls&sni={domain}&fp=safari&alpn=http%2F1.1&type=ws&host={domain}&path={enc(p_fire)}#{enc("🔥 KING-Fire")}')
    vm = {"v": "2", "ps": "💎 KING-Diamond", "add": domain, "port": "443", "id": uu, "aid": "0", "scy": "auto", "net": "ws", "type": "none", "host": domain, "path": p_diamond, "tls": "tls", "sni": domain, "fp": "chrome", "alpn": "http/1.1"}
    links.append("vmess://" + base64.b64encode(json.dumps(vm).encode()).decode())
    links.append(f'vless://{uu}@{domain}:443?encryption=none&security=tls&sni={domain}&fp=ios&type=httpupgrade&host={domain}&path={enc(p_night)}&ed=2560#{enc("🌙 KING-Night")}')
    return links

app = FastAPI(title="KING-PANEL")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

def need_auth(authorization: str = Header(default="")):
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "login required")
    tok = authorization[7:]
    if tok not in Sessions:
        raise HTTPException(401, "invalid token")
    return Sessions[tok]

@app.on_event("startup")
def on_start():
    init_db()
    get_secret()
    save_xray()
    def loop():
        while True:
            try:
                time.sleep(60)
                now = int(time.time())
                con = db()
                rows = con.execute("SELECT * FROM users WHERE status='active' AND expire_at>0 AND expire_at<?", (now,)).fetchall()
                if rows:
                    con.execute("UPDATE users SET status='expired' WHERE status='active' AND expire_at>0 AND expire_at<?", (now,))
                    con.commit()
                    con.close()
                    restart_xray_bg()
                else:
                    con.close()
            except Exception:
                time.sleep(5)
    threading.Thread(target=loop, daemon=True).start()

@app.get("/", response_class=HTMLResponse)
def home():
    return """<html dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>KING-PANEL</title>
<style>body{background:#0a0a12;color:#f5d76e;font-family:tahoma;text-align:center;padding:60px} a{background:#f5d76e;color:#000;padding:12px 22px;border-radius:12px;text-decoration:none;margin:6px;display:inline-block;font-weight:bold}</style></head>
<body><h1>👑 KING-PANEL</h1><p>پنل + هسته Xray + انجینکس روی Railway</p><a href="/dashboard">ورود به داشبورد</a><a href="/king-status">وضعیت سرور</a></body></html>"""

@app.get("/king-status")
def status():
    con = db()
    try:
        total = con.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]
        act = con.execute("SELECT COUNT(*) c FROM users WHERE status='active'").fetchone()["c"]
    except Exception:
        total = 0; act = 0
    con.close()
    xray_ok = os.path.exists(XRAY_JSON)
    return {"status": "online", "panel": "KING-PANEL", "xray_config": xray_ok, "users_total": total, "users_active": act, "time": int(time.time())}

DASH_HTML = open(os.path.join(os.path.dirname(__file__), "dash_fallback.html"), encoding="utf-8").read() if os.path.exists(os.path.join(os.path.dirname(__file__), "dash_fallback.html")) else ""

DASH_PAGE = """<!DOCTYPE html><html dir="rtl" lang="fa"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>KING-PANEL Dashboard</title><style>
body{background:#0b0b14;color:#eee;font-family:tahoma;margin:0}header{background:linear-gradient(90deg,#f5d76e,#b8860b);color:#000;padding:16px;font-weight:bold;font-size:20px;text-align:center}
.wrap{max-width:900px;margin:auto;padding:16px}.card{background:#161624;border:1px solid #333;border-radius:14px;padding:14px;margin:12px 0}
input,select{width:100%;padding:10px;margin:6px 0;border-radius:10px;border:1px solid #444;background:#0e0e1a;color:#fff}
button{background:#f5d76e;border:none;padding:10px 16px;border-radius:10px;font-weight:bold;cursor:pointer;margin:4px}button.ghost{background:#222;color:#f5d76e;border:1px solid #f5d76e}
table{width:100%;border-collapse:collapse;font-size:14px}td,th{border-bottom:1px solid #333;padding:8px;text-align:center}.linkbox{direction:ltr;background:#000;color:#8f8;padding:8px;border-radius:8px;overflow:auto;font-size:12px}
</style></head><body><header>👑 KING-PANEL | داشبورد مدیریت</header><div class="wrap">
<div class="card" id="loginCard"><h3>ورود مدیر</h3><input id="u" placeholder="یوزر (پیش‌فرض admin)"><input id="p" type="password" placeholder="پسورد (پیش‌فرض admin)"><button onclick="login()">ورود</button></div>
<div class="card" style="display:none" id="mainCard"><h3>ساخت کاربر جدید</h3><input id="nu" placeholder="نام کاربر مثلا ali1"><input id="vol" type="number" value="30" placeholder="حجم گیگ"><input id="days" type="number" value="30" placeholder="روز اعتبار"><button onclick="createUser()">ساخت + دریافت لینک</button>
<button class="ghost" onclick="logout()">خروج</button> <button class="ghost" onclick="loadUsers()">رفرش لیست</button>
<h3>کاربرها</h3><div id="list"></div></div></div>
<script>
let TOK=localStorage.getItem('king_tok')||'';
if(TOK){showMain();loadUsers();}
async function login(){let r=await fetch('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:document.getElementById('u').value,password:document.getElementById('p').value})});let j=await r.json();if(j.token){TOK=j.token;localStorage.setItem('king_tok',TOK);showMain();loadUsers();}else alert('خطا: '+(j.detail||'ورود ناموفق'));}
function showMain(){document.getElementById('loginCard').style.display='none';document.getElementById('mainCard').style.display='block';}
function logout(){localStorage.removeItem('king_tok');location.reload();}
async function loadUsers(){let r=await fetch('/api/users',{headers:{'Authorization':'Bearer '+TOK}});let j=await r.json();let h='<table><tr><th>نام</th><th>وضعیت</th><th>انقضا</th><th>عملیات</th></tr>';j.forEach(u=>{let d=u.expire_at?new Date(u.expire_at*1000).toLocaleDateString('fa-IR'):'نامحدود';h+=`<tr><td>${u.username}</td><td>${u.status}</td><td>${d}</td><td><button onclick="showSub('${u.sub_token}')">لینک ساب</button><button class="ghost" onclick="delUser(${u.id})">حذف</button></td></tr>`});h+='</table>';document.getElementById('list').innerHTML=h;}
async function createUser(){let r=await fetch('/api/users',{method:'POST',headers:{'Content-Type':'application/json','Authorization':'Bearer '+TOK},body:JSON.stringify({username:document.getElementById('nu').value,volume_gb:parseFloat(document.getElementById('vol').value||'30'),days:parseInt(document.getElementById('days').value||'30')})});let j=await r.json();if(j.sub_token){alert('ساخته شد!');showSub(j.sub_token);loadUsers();}else alert(JSON.stringify(j));}
async function showSub(tok){let url=location.origin+'/sub/'+tok;let pass=location.origin+'/pass/'+tok;prompt('لینک ساب (کپی کن):',url+'\\nصفحه KING-PASS:'+pass);window.open(pass,'_blank');}
async function delUser(id){if(!confirm('حذف شود؟'))return;await fetch('/api/users/'+id,{method:'DELETE',headers:{'Authorization':'Bearer '+TOK}});loadUsers();}
</script></body></html>"""

@app.get("/dashboard", response_class=HTMLResponse)
def dashboard():
    return HTMLResponse(DASH_PAGE)

@app.post("/api/login")
def login(d: dict):
    u = d.get("username", "").strip()
    p = d.get("password", "")
    con = db()
    row = con.execute("SELECT * FROM admins WHERE username=?", (u,)).fetchone()
    con.close()
    if not row or row["passhash"] != phash(p):
        raise HTTPException(401, "نام کاربری یا رمز اشتباه است")
    tok = secrets.token_urlsafe(24)
    Sessions[tok] = u
    return {"token": tok, "username": u}

@app.get("/api/users")
def list_users(user=need_auth):
    con = db()
    rows = con.execute("SELECT id,username,uuid,sub_token,limit_bytes,expire_at,status,created_at FROM users ORDER BY id DESC").fetchall()
    con.close()
    return [dict(r) for r in rows]

@app.post("/api/users")
def make_user(d: dict, req: Request, user=need_auth):
    name = (d.get("username") or "").strip()
    if not name:
        raise HTTPException(400, "نام خالی است")
    vol = float(d.get("volume_gb") or 30)
    days = int(d.get("days") or 30)
    nuuid = str(uuid.uuid4())
    stok = secrets.token_urlsafe(16)
    exp = int(time.time()) + days * 86400 if days > 0 else 0
    lim = int(vol * 1024 * 1024 * 1024)
    con = db()
    try:
        con.execute("INSERT INTO users(username,uuid,sub_token,limit_bytes,expire_at,status,created_at) VALUES(?,?,?,?,?,'active',?)", (name, nuuid, stok, lim, exp, int(time.time())))
        con.commit()
    except sqlite3.IntegrityError:
        con.close()
        raise HTTPException(400, "این نام تکراری است")
    con.close()
    threading.Thread(target=restart_xray_bg, daemon=True).start()
    return {"username": name, "uuid": nuuid, "sub_token": stok, "sub_url": f"{get_domain(req)}/sub/{stok}"}

@app.delete("/api/users/{uid}")
def del_user(uid: int, user=need_auth):
    con = db()
    con.execute("DELETE FROM users WHERE id=?", (uid,))
    con.commit()
    con.close()
    threading.Thread(target=restart_xray_bg, daemon=True).start()
    return {"ok": True}

@app.get("/api/userinfo/{token}")
def userinfo(token: str):
    con = db()
    r = con.execute("SELECT username,limit_bytes,expire_at,status FROM users WHERE sub_token=?", (token,)).fetchone()
    con.close()
    if not r:
        raise HTTPException(404, "not found")
    now = int(time.time())
    left = max(0, (r["expire_at"] - now) // 86400) if r["expire_at"] else 999
    return {"username": r["username"], "limit_gb": round(r["limit_bytes"] / 1024 / 1024 / 1024, 2), "expire_at": r["expire_at"], "days_left": left, "status": r["status"]}

@app.get("/sub/{token}", response_class=PlainTextResponse)
def sub(token: str, req: Request):
    con = db()
    r = con.execute("SELECT * FROM users WHERE sub_token=?", (token,)).fetchone()
    con.close()
    if not r:
        raise HTTPException(404, "لینک نامعتبر است")
    d = dict(r)
    if d["status"] != "active":
        raise HTTPException(403, "کاربر غیرفعال است")
    if d["expire_at"] and d["expire_at"] < int(time.time()):
        raise HTTPException(403, "اشتراک تمام شده")
    domain = get_domain(req)
    secret = get_secret()
    links = build_links(d, domain, secret)
    return "\n".join(links) + "\n"

@app.get("/pass/{token}", response_class=HTMLResponse)
def pas(token: str):
    p = os.path.join(os.path.dirname(__file__), "sub.html")
    if os.path.exists(p):
        return FileResponse(p, media_type="text/html")
    return HTMLResponse(f"<h1>KING-PASS {token}</h1><a href='/sub/{token}'>Subscription</a>")

if "--gen-xray" in sys.argv:
    init_db()
    get_secret()
    save_xray()
    print("[KING-PANEL] xray.json generated")
    sys.exit(0)