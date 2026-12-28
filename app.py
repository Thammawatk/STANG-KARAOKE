
import os, re, json, time, secrets, sqlite3, threading
from functools import wraps
from urllib.parse import urlparse, parse_qs
from flask import Flask, request, jsonify, render_template, make_response, abort, Response, stream_with_context
from werkzeug.security import generate_password_hash, check_password_hash

# Shared variables for real-time queue
listeners = {}
lock = threading.Lock()

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("DATABASE_PATH", os.path.join(APP_DIR, "karaoke.db"))
PUBLIC_URL = os.environ.get("PUBLIC_URL", "").rstrip("/")
PORT = int(os.environ.get("PORT", "8080"))

app = Flask(
    __name__,
    template_folder=".",
    static_folder=".",
    static_url_path="/static"
)

app.secret_key = os.environ.get(
    "SECRET_KEY",
    "change-this-secret-before-production-" + secrets.token_hex(16)
)

def db():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS rooms (
          id TEXT PRIMARY KEY, title TEXT NOT NULL, password_hash TEXT NOT NULL,
          guest_pin TEXT NOT NULL, is_open INTEGER NOT NULL DEFAULT 1,
          created_at REAL NOT NULL, current_song TEXT, current_started REAL
        );
        CREATE TABLE IF NOT EXISTS songs (
          id TEXT PRIMARY KEY, room_id TEXT NOT NULL, video_id TEXT NOT NULL,
          title TEXT NOT NULL, requester TEXT NOT NULL, created_at REAL NOT NULL,
          status TEXT NOT NULL DEFAULT 'queued'
        );
        """)

init_db()

def room_data(room_id):

    with db() as c:
        room = c.execute("SELECT * FROM rooms WHERE id=?", (room_id,)).fetchone()
        if not room: return None
        songs = c.execute("SELECT id,video_id,title,requester,created_at,status FROM songs WHERE room_id=? AND status='queued' ORDER BY created_at", (room_id,)).fetchall()
        current = None
        if room["current_song"]:
            current = c.execute("SELECT id,video_id,title,requester FROM songs WHERE id=?", (room["current_song"],)).fetchone()
        return {"id":room["id"],"title":room["title"],"is_open":bool(room["is_open"]),
                "guest_pin":room["guest_pin"],"current":dict(current) if current else None,
                "current_started":room["current_started"],"queue":[dict(x) for x in songs]}

def notify(room_id):
    data = json.dumps(room_data(room_id), ensure_ascii=False)
    with lock:
        for q in listeners.get(room_id, []):
            try: q.append(data)
            except Exception: pass

def get_room(room_id):
    with db() as c: return c.execute("SELECT * FROM rooms WHERE id=?", (room_id,)).fetchone()

def get_role(room_id):
    token = request.cookies.get("karaoke_token")
    if not token: return None
    # Tokens are intentionally short-lived session identifiers for this event app.
    role = request.cookies.get("karaoke_role")
    bound = request.cookies.get("karaoke_room")
    if bound != room_id: return None
    if role == "host" and token == request.cookies.get("karaoke_host_token"): return "host"
    if role == "guest" and token: return "guest"
    return None

def require_room(fn):
    @wraps(fn)
    def wrapper(room_id, *a, **kw):
        room = get_room(room_id)
        if not room: return jsonify(error="ไม่พบห้องนี้"), 404
        if not room["is_open"]: return jsonify(error="ห้องนี้ปิดแล้ว"), 410
        return fn(room_id, *a, **kw)
    return wrapper

def require_host(fn):
    @wraps(fn)
    def wrapper(room_id, *a, **kw):
        if get_role(room_id) != "host": return jsonify(error="ต้องเป็นผู้ดูแลห้อง"), 403
        return fn(room_id, *a, **kw)
    return wrapper

def parse_video_id(url):
    try:
        u = urlparse(url.strip())
        host = (u.hostname or "").lower()
        if host in ("youtu.be", "www.youtu.be"):
            vid = u.path.strip("/").split("/")[0]
        elif host.endswith("youtube.com") or host.endswith("youtube-nocookie.com"):
            if u.path == "/watch": vid = parse_qs(u.query).get("v", [""])[0]
            elif u.path.startswith(("/embed/","/shorts/","/live/")): vid = u.path.split("/")[2]
            else: return None
        else: return None
        return vid if re.fullmatch(r"[A-Za-z0-9_-]{11}", vid or "") else None
    except Exception: return None

@app.get("/")
def home():
    return render_template("index.html")

@app.get("/host/<room_id>")
def host_page(room_id):
    return render_template("host.html", room_id=room_id)

@app.get("/r/<room_id>")
def guest_page(room_id):
    return render_template("guest.html", room_id=room_id)

@app.post("/api/rooms")
def create_room():
    data = request.get_json(force=True)
    title = str(data.get("title","")).strip()[:50]
    password = str(data.get("password",""))
    if not title or len(password) < 4: return jsonify(error="กรอกชื่อห้องและรหัสผ่านอย่างน้อย 4 ตัว"), 400
    slug = re.sub(r"[^a-zA-Z0-9ก-๙_-]+", "-", title).strip("-")[:28] or "party"
    room_id = slug + "-" + secrets.token_hex(2)
    pin = f"{secrets.randbelow(1000000):06d}"
    with db() as c:
        c.execute("INSERT INTO rooms(id,title,password_hash,guest_pin,created_at) VALUES(?,?,?,?,?)",
                  (room_id,title,generate_password_hash(password),pin,time.time()))
    resp = make_response(jsonify(room_id=room_id, pin=pin))
    token = secrets.token_urlsafe(32)
    resp.set_cookie("karaoke_token", token, httponly=True, samesite="Lax", secure=request.is_secure, max_age=86400)
    resp.set_cookie("karaoke_host_token", token, httponly=True, samesite="Lax", secure=request.is_secure, max_age=86400)
    resp.set_cookie("karaoke_role","host", httponly=True, samesite="Lax", secure=request.is_secure, max_age=86400)
    resp.set_cookie("karaoke_room",room_id, httponly=True, samesite="Lax", secure=request.is_secure, max_age=86400)
    return resp

@app.post("/api/rooms/<room_id>/join")
@require_room
def join_room(room_id):
    data=request.get_json(force=True)
    nickname=str(data.get("nickname","")).strip()[:24]
    pin=str(data.get("pin","")).strip()
    room=get_room(room_id)
    if not nickname: return jsonify(error="กรุณาใส่ชื่อเล่น"),400
    if not secrets.compare_digest(pin, room["guest_pin"]): return jsonify(error="รหัสเข้าห้องไม่ถูกต้อง"),403
    token=secrets.token_urlsafe(32)
    resp=make_response(jsonify(ok=True, room=room_data(room_id)))
    resp.set_cookie("karaoke_token",token,httponly=True,samesite="Lax",secure=request.is_secure,max_age=86400)
    resp.set_cookie("karaoke_role","guest",httponly=True,samesite="Lax",secure=request.is_secure,max_age=86400)
    resp.set_cookie("karaoke_room",room_id,httponly=True,samesite="Lax",secure=request.is_secure,max_age=86400)
    resp.set_cookie("karaoke_nickname",nickname,httponly=True,samesite="Lax",secure=request.is_secure,max_age=86400)
    return resp

@app.get("/api/rooms/<room_id>")
@require_room
def state(room_id):
    role=get_role(room_id)
    if not role: return jsonify(error="กรุณาเข้าห้องก่อน"),401
    return jsonify(room_data(room_id))

@app.post("/api/rooms/<room_id>/songs")
@require_room
def add_song(room_id):
    if get_role(room_id) not in ("guest","host"): return jsonify(error="กรุณาเข้าห้องก่อน"),401
    data=request.get_json(force=True)
    vid=parse_video_id(str(data.get("url","")))
    if not vid: return jsonify(error="ลิงก์ YouTube ไม่ถูกต้อง"),400
    nick=request.cookies.get("karaoke_nickname","เจ้าภาพ")[:24]
    if get_role(room_id)=="host": nick="เจ้าภาพ"
    title=str(data.get("title","YouTube video")).strip()[:120] or "YouTube video"
    song_id=secrets.token_urlsafe(9)
    with db() as c:
        count=c.execute("SELECT COUNT(*) n FROM songs WHERE room_id=? AND status='queued'",(room_id,)).fetchone()["n"]
        if count>=100: return jsonify(error="คิวเต็มแล้ว (สูงสุด 100 เพลง)"),409
        c.execute("INSERT INTO songs(id,room_id,video_id,title,requester,created_at) VALUES(?,?,?,?,?,?)",
                  (song_id,room_id,vid,title,nick,time.time()+secrets.randbelow(1000)/1000000))
        # Start the first submitted song automatically when the room is idle.
        active = c.execute("SELECT current_song FROM rooms WHERE id=?", (room_id,)).fetchone()
        if active and not active["current_song"]:
            c.execute("UPDATE songs SET status='playing' WHERE id=?", (song_id,))
            c.execute("UPDATE rooms SET current_song=?,current_started=? WHERE id=?", (song_id,time.time(),room_id))
    notify(room_id)
    return jsonify(ok=True)

@app.post("/api/rooms/<room_id>/control")
@require_room
@require_host
def control(room_id):
    data=request.get_json(force=True); action=data.get("action")
    with db() as c:
        if action=="next":
            if (r:=c.execute("SELECT current_song FROM rooms WHERE id=?",(room_id,)).fetchone()) and r["current_song"]:
                c.execute("UPDATE songs SET status='played' WHERE id=?",(r["current_song"],))
            nxt=c.execute("SELECT id FROM songs WHERE room_id=? AND status='queued' ORDER BY created_at LIMIT 1",(room_id,)).fetchone()
            c.execute("UPDATE rooms SET current_song=?,current_started=? WHERE id=?",(nxt["id"] if nxt else None,time.time() if nxt else None,room_id))
        elif action=="clear":
            c.execute("DELETE FROM songs WHERE room_id=?",(room_id,))
            c.execute("UPDATE rooms SET current_song=NULL,current_started=NULL WHERE id=?",(room_id,))
        elif action=="close":
            c.execute("UPDATE rooms SET is_open=0,current_song=NULL WHERE id=?",(room_id,))
        elif action=="remove":
            sid=str(data.get("song_id",""))
            c.execute("DELETE FROM songs WHERE id=? AND room_id=? AND status='queued'",(sid,room_id))
        elif action=="play":
            sid=str(data.get("song_id",""))
            c.execute("UPDATE songs SET status='played' WHERE room_id=? AND status='playing'",(room_id,))
            c.execute("UPDATE songs SET status='playing' WHERE id=? AND room_id=? AND status='queued'",(sid,room_id))
            c.execute("UPDATE rooms SET current_song=?,current_started=? WHERE id=?",(sid,time.time(),room_id))
        else: return jsonify(error="คำสั่งไม่รองรับ"),400
    notify(room_id)
    return jsonify(ok=True)

@app.get("/api/rooms/<room_id>/events")
@require_room
def events(room_id):
    if not get_role(room_id): return jsonify(error="กรุณาเข้าห้องก่อน"),401
    q=[]
    with lock: listeners.setdefault(room_id,[]).append(q)
    @stream_with_context
    def gen():
        try:
            yield "data: "+json.dumps(room_data(room_id),ensure_ascii=False)+"\n\n"
            while True:
                if q:
                    payload=q.pop(0)
                    yield "data: "+payload+"\n\n"
                else:
                    yield ": keepalive\n\n"
                time.sleep(1)
        finally:
            with lock:
                if q in listeners.get(room_id,[]): listeners[room_id].remove(q)
    return Response(gen(),mimetype="text/event-stream",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

@app.get("/api/rooms/<room_id>/qr")
def qr(room_id):
    # QR encodes the guest page. SVG is generated locally without a third-party API.
    from io import BytesIO
    import qrcode
    from qrcode.image.svg import SvgPathImage
    url=(PUBLIC_URL or request.url_root.rstrip("/"))+"/r/"+room_id
    img=qrcode.make(url,image_factory=SvgPathImage,box_size=8,border=2)
    b=BytesIO(); img.save(b)
    return Response(b.getvalue(),mimetype="image/svg+xml")

@app.post("/api/rooms/<room_id>/host-login")
def host_login(room_id):
    room=get_room(room_id)
    if not room: return jsonify(error="ไม่พบห้อง"),404
    password=str(request.get_json(force=True).get("password",""))
    if not check_password_hash(room["password_hash"],password): return jsonify(error="รหัสผ่านไม่ถูกต้อง"),403
    token=secrets.token_urlsafe(32)
    resp=make_response(jsonify(ok=True))
    for k,v in [("karaoke_token",token),("karaoke_host_token",token),("karaoke_role","host"),("karaoke_room",room_id)]:
        resp.set_cookie(k,v,httponly=True,samesite="Lax",secure=request.is_secure,max_age=86400)
    return resp

@app.get("/health")
def health(): return {"ok":True}

if __name__ == "__main__":
    app.run(host="0.0.0.0",port=PORT,threaded=True)
