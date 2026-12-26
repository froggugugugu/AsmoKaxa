#!/usr/bin/env python3
"""AsmoKaxa（家族カレンダー）サーバー (Raspberry Pi 3 + 公式7インチタッチディスプレイ用)

- GoogleカレンダーのiCal非公開URLを定期取得してキャッシュ
- 表示画面 (/)、スマホ用設定画面 (/settings)、設定用QR (/qr.svg) を配信
- 表示画面からの指示でディスプレイのバックライトを点灯/消灯
- 表示画面・設定画面からの指示で本体の電源を切る/再起動する
"""
import datetime as dt
import glob
import hashlib
import io
import json
import os
import re
import socket
import subprocess
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import icalendar
import jpholiday
import recurring_ical_events
import segno

BASE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(BASE, "static")
DATA = os.environ.get("ASMOKAXA_DATA", os.path.join(BASE, "data"))
CONFIG_PATH = os.path.join(DATA, "config.json")
PORT = int(os.environ.get("ASMOKAXA_PORT", "8080"))

DEFAULT_CONFIG = {
    "people": [
        {"name": "パパ", "color": "#4a9eff", "urls": []},
        {"name": "ママ", "color": "#ff6b9d", "urls": []},
        {"name": "こども", "color": "#5fd068", "urls": []},
    ],
    "weekStart": 0,       # 0=日曜はじまり, 1=月曜はじまり
    "showTime": False,    # マス内に開始時刻を出すか
    "showHolidays": True, # 日本の祝日を表示するか
    "theme": "light",     # light / dark
    "refreshMinutes": 10,
    "sleepMinutes": 30,   # さわらないまま何分で画面を消すか（0=消さない）
}

lock = threading.RLock()
config = {}
config_version = 0
# calendars[i] = その人の recurring_ical_events クエリオブジェクトのリスト
calendars = [[], [], []]
status = [{"ok": None, "msg": "未設定", "at": None} for _ in range(3)]
generation = 0            # データが変わるたびに増える（フロントの再描画判定とキャッシュ無効化）
range_cache = {}
wake = threading.Event()  # 設定保存時に即時再取得させる


# ---------- 設定 ----------

def load_config():
    global config
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    config = cfg


def validate_config(raw):
    people = raw.get("people")
    if not isinstance(people, list) or len(people) != 3:
        raise ValueError("people は3人分必要です")
    out_people = []
    for p in people:
        name = str(p.get("name", "")).strip()[:12] or "?"
        color = str(p.get("color", ""))
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            raise ValueError("色の形式が不正です")
        urls = []
        for u in p.get("urls", []):
            u = str(u).strip()
            if not u:
                continue
            if u.startswith("webcal://"):
                u = "https://" + u[len("webcal://"):]
            if not re.match(r"https?://", u):
                raise ValueError("URLは https:// で始まる必要があります")
            urls.append(u)
        out_people.append({"name": name, "color": color, "urls": urls[:5]})
    return {
        "people": out_people,
        "weekStart": 1 if raw.get("weekStart") in (1, "1") else 0,
        "showTime": bool(raw.get("showTime")),
        "showHolidays": bool(raw.get("showHolidays", True)),
        "theme": "dark" if raw.get("theme") == "dark" else "light",
        "refreshMinutes": max(5, min(120, int(raw.get("refreshMinutes", 10)))),
        "sleepMinutes": max(0, min(240, int(raw.get("sleepMinutes", 30)))),
    }


def save_config(new_cfg):
    global config, config_version
    os.makedirs(DATA, exist_ok=True)
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(new_cfg, f, ensure_ascii=False, indent=1)
    os.replace(tmp, CONFIG_PATH)
    os.chmod(CONFIG_PATH, 0o600)  # 非公開URLを含むため
    with lock:
        config = new_cfg
        config_version += 1
    wake.set()


# ---------- カレンダー取得 ----------

def cache_path(url):
    # URLごとのキャッシュ（URLを差し替えたとき古い別カレンダーを出さない）
    return os.path.join(DATA, "cache_%s.ics" % hashlib.sha256(url.encode()).hexdigest()[:16])


def fetch_all(use_network=True):
    """全員分のICSを取得（失敗時はディスクキャッシュを使う）"""
    global generation
    with lock:
        people = json.loads(json.dumps(config["people"]))
    new_cals, new_status = [], []
    for i, p in enumerate(people):
        cals, errors = [], []
        for url in p["urls"]:
            data = None
            if use_network:
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": "asmokaxa"})
                    with urllib.request.urlopen(req, timeout=30) as r:
                        data = r.read()
                    icalendar.Calendar.from_ical(data)  # 壊れたデータをキャッシュしない
                    with open(cache_path(url), "wb") as f:
                        f.write(data)
                except Exception as e:  # noqa: BLE001 ネットワーク断でも落とさない
                    errors.append(type(e).__name__)
                    data = None
            if data is None:
                try:
                    with open(cache_path(url), "rb") as f:
                        data = f.read()
                except OSError:
                    continue
            try:
                cals.append(recurring_ical_events.of(icalendar.Calendar.from_ical(data)))
            except Exception as e:  # noqa: BLE001
                errors.append(type(e).__name__)
        new_cals.append(cals)
        if not p["urls"]:
            st = {"ok": None, "msg": "未設定"}
        elif errors:
            st = {"ok": False, "msg": "取得失敗 (%s)" % errors[0]}
        else:
            st = {"ok": True, "msg": "OK"}
        st["at"] = dt.datetime.now().strftime("%m/%d %H:%M")
        new_status.append(st)
    with lock:
        calendars[:] = new_cals
        status[:] = new_status
        generation += 1
        range_cache.clear()


def fetch_loop():
    fetch_all(use_network=False)  # 起動直後はキャッシュで即表示
    while True:
        try:
            fetch_all()
        except Exception as e:  # noqa: BLE001
            print("fetch error:", e)
        with lock:
            minutes = config.get("refreshMinutes", 10)
        wake.wait(minutes * 60)
        wake.clear()


def to_local(d):
    if d.tzinfo is None:
        return d
    return d.astimezone().replace(tzinfo=None)


def events_in_range(start, days):
    """start(date) から days 日分。{ "YYYY-MM-DD": [[人1の予定], [人2], [人3]] }"""
    with lock:
        key = (start, days, generation)
        if key in range_cache:
            return range_cache[key]
        end = start + dt.timedelta(days=days)
        out = {}
        for i, cals in enumerate(calendars):
            for q in cals:
                try:
                    evs = q.between(start, end)
                except Exception as e:  # noqa: BLE001
                    print("expand error:", e)
                    continue
                for ev in evs:
                    if str(ev.get("STATUS", "")).upper() == "CANCELLED":
                        continue
                    s = ev["DTSTART"].dt
                    e = ev["DTEND"].dt if ev.get("DTEND") else s
                    allday = not isinstance(s, dt.datetime)
                    if allday:
                        d0 = s
                        d1 = max(s, e - dt.timedelta(days=1))  # DTENDは排他的
                        st = et = ""
                    else:
                        s, e = to_local(s), to_local(e)
                        d0 = s.date()
                        d1 = (e - dt.timedelta(microseconds=1)).date() if e > s else d0
                        st, et = s.strftime("%H:%M"), e.strftime("%H:%M")
                    title = str(ev.get("SUMMARY", "")).strip() or "(無題)"
                    loc = str(ev.get("LOCATION", "")).strip()
                    d = max(d0, start)
                    while d <= d1 and d < end:
                        item = {
                            "t": title,
                            "a": allday,
                            "s": st if d == d0 else "",
                            "e": et if d == d1 else "",
                            "l": loc,
                        }
                        out.setdefault(d.isoformat(), [[], [], []])[i].append(item)
                        d += dt.timedelta(days=1)
        for day in out.values():
            for lst in day:
                # 終日 → 前日からの続き → 時刻順
                lst.sort(key=lambda x: (not x["a"], x["s"], x["t"]))
        range_cache[key] = out
        return out


def holidays_in_range(start, days):
    """日本の祝日（振替休日・国民の休日を含む）。{ "YYYY-MM-DD": "名前" }"""
    out = {}
    for n in range(days):
        d = start + dt.timedelta(days=n)
        name = jpholiday.is_holiday_name(d)
        if name:
            out[d.isoformat()] = name
    return out


# ---------- 画面のバックライト ----------

def set_backlight(on):
    """バックライトを点灯/消灯し、操作できた数を返す（Macなどバックライトのない環境では0）。
    明るさ(brightness)には触らないので、消す前の明るさのまま戻る。"""
    n = 0
    for path in glob.glob("/sys/class/backlight/*/bl_power"):
        try:
            with open(path, "w") as f:
                f.write("0" if on else "4")  # 0=点灯, 4=消灯
            n += 1
        except OSError as e:
            print("asmokaxa: バックライトを操作できません: %s" % e, flush=True)
    return n


# ---------- 本体の電源 ----------

POWER_ACTIONS = ("poweroff", "reboot")


def power(action):
    """本体の電源を切る/再起動する。受け付けたら None、できなければ理由の文字列を返す。
    install.sh が、この2つのコマンドだけパスワードなしで実行できるようにしている。"""
    cmd = ["sudo", "-n", "/usr/bin/systemctl", action]
    try:
        # 実行できるかだけ先に確かめる（-l は実行せずに許可の有無を返す）
        ok = subprocess.run(["sudo", "-n", "-l"] + cmd[2:], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        ok = False
    if not ok:
        return "この機械では電源を操作できません（install.sh を実行し直してください）"
    # 返事を画面に届けてから実行する
    threading.Timer(1.5, lambda: subprocess.run(cmd)).start()
    return None


# ---------- HTTP ----------

def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))  # 実際には送信されない。経路上の自IPを知るだけ
        return s.getsockname()[0]
    except OSError:
        return socket.gethostname() + ".local"
    finally:
        s.close()


def settings_url():
    return "http://%s:%d/settings" % (local_ip(), PORT)


PAGES = {"/": "index.html", "/settings": "settings.html"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json; charset=utf-8"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path in PAGES:
            with open(os.path.join(STATIC, PAGES[u.path]), "rb") as f:
                return self.send(200, f.read(), "text/html; charset=utf-8")
        if u.path == "/api/config":
            with lock:
                return self.send(200, {"config": config, "status": status})
        if u.path == "/api/state":
            with lock:
                return self.send(200, {
                    "v": "%d-%d" % (config_version, generation),
                    "status": status,
                    "settingsUrl": settings_url(),
                })
        if u.path == "/api/events":
            q = parse_qs(u.query)
            try:
                start = dt.date.fromisoformat(q["start"][0])
                days = max(1, min(62, int(q["days"][0])))
            except (KeyError, ValueError):
                return self.send(400, {"error": "bad request"})
            return self.send(200, {"ev": events_in_range(start, days), "hol": holidays_in_range(start, days)})
        if u.path == "/qr.svg":
            buf = io.BytesIO()
            segno.make(settings_url(), error="m").save(buf, kind="svg", scale=8, border=2)
            return self.send(200, buf.getvalue(), "image/svg+xml")
        self.send(404, {"error": "not found"})

    def do_POST(self):
        if urlparse(self.path).path == "/api/screen":
            # 本体の表示画面からだけ受け付ける（家の中の他の端末から画面を消されないように）
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return self.send(403, {"error": "forbidden"})
            try:
                n = int(self.headers.get("Content-Length", "0"))
                on = bool(json.loads(self.rfile.read(min(n, 256)))["on"])
            except (ValueError, TypeError, KeyError):
                return self.send(400, {"error": "bad request"})
            return self.send(200, {"ok": True, "backlight": set_backlight(on)})
        if urlparse(self.path).path == "/api/power":
            try:
                n = int(self.headers.get("Content-Length", "0"))
                action = json.loads(self.rfile.read(min(n, 256)))["action"]
            except (ValueError, TypeError, KeyError):
                return self.send(400, {"error": "bad request"})
            if action not in POWER_ACTIONS:
                return self.send(400, {"error": "bad request"})
            err = power(action)
            return self.send(500, {"error": err}) if err else self.send(200, {"ok": True})
        if urlparse(self.path).path == "/api/refresh":
            wake.set()  # 取得ループを起こして今すぐ再取得
            return self.send(200, {"ok": True})
        if urlparse(self.path).path != "/api/config":
            return self.send(404, {"error": "not found"})
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if n > 65536:
                raise ValueError("too large")
            new_cfg = validate_config(json.loads(self.rfile.read(n)))
        except (ValueError, TypeError, AttributeError) as e:
            return self.send(400, {"error": str(e)})
        save_config(new_cfg)
        self.send(200, {"ok": True})


def main():
    os.makedirs(DATA, exist_ok=True)
    load_config()
    threading.Thread(target=fetch_loop, daemon=True).start()
    print("asmokaxa: http://0.0.0.0:%d  (設定: %s)" % (PORT, settings_url()))
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
