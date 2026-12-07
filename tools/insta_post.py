"""推理事件簿（@suiri_casefile）の Instagram 自動投稿。

ClubDex（kyudo-results の tools/insta_post.py）と同じ方式：
GitHub Actions が画像を public/ig/ に置いて GitHub（公開リポジトリの raw）で公開 → Instagram 公式 API（Instagram ログイン方式）で投稿。

■ 投稿の置き方
  posts/<日付>-<時刻>-<名前>/
      1.jpg（2.jpg …と複数あればカルーセル。最大10枚。png も可・自動で jpg にする）
      caption.txt（投稿文。2200字まで、ハッシュタグ30個まで）
  例：posts/2026-12-10-1907-intro/  → 2026-12-10 19:07（日本時間）以降の最初の実行で投稿
  ストーリーズ：フォルダ名を「-story」で終える（例 posts/2026-12-08-2107-odagiri-story/）。
      画像1枚（縦長 1080×1920 推奨）だけ。caption.txt は不要（ストーリーズに本文はつかない）
  時刻を過ぎて24時間以上たったものは投稿しない（止まっていた分が急にまとめて出ないように）

■ 秘密の値（GitHub の Secrets。Claude は見ない）
  IG_ACCESS_TOKEN（EAA… か IG… のトークン）。数字の ID は config.json の ig_user_id（Secrets の IG_USER_ID があればそちら）

■ 取り違え防止
  投稿の前に必ずトークンのアカウント名を確かめ、config.json の username（suiri_casefile）と
  違えば 1件も投稿せずに止まる（ClubDex の @clubdexjp のトークンが入っていても投稿されない）

使い方：
  python3 tools/insta_post.py check               つながるか・アカウント名が合っているかだけ確かめる
  python3 tools/insta_post.py prepare [--id 名前] 時刻が来た投稿の画像を public/ig/ に用意し due.json に書く
  python3 tools/insta_post.py post [--dry-run]    due.json の分を投稿し、posted.json に記録する
  python3 tools/insta_post.py refresh             トークンの期限を延ばす（月1回）
  python3 tools/insta_post.py lint                posts/ の中身を確かめる（画像の形・投稿文の長さ）
"""
from pathlib import Path
import datetime
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = Path(__file__).resolve().parent.parent
CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8"))
POSTS = BASE / "posts"
PUBLIC = BASE / "public" / "ig"
DUE = BASE / "due.json"
POSTED = BASE / "posted.json"
JST = datetime.timezone(datetime.timedelta(hours=9))
API = "https://graph.instagram.com/v23.0"
API_FB = "https://graph.facebook.com/v23.0"
NAME_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})-(\d{2})(\d{2})-[A-Za-z0-9_-]+$")
LATE_LIMIT = datetime.timedelta(hours=24)
DEADLINE = 27 * 60  # ワークフローの上限（30分）より少し前に終える


# ---------- API ----------
def creds():
    user = (os.environ.get("IG_USER_ID") or CONFIG.get("ig_user_id") or "").strip()  # ID は秘密ではないので config.json に置ける
    token = "".join((os.environ.get("IG_ACCESS_TOKEN") or "").split())  # 貼り付けで入りがちな空白・改行を除く
    if not user and token.startswith("IG"):  # Instagram ログインのトークンなら ID は省略できる（自分のアカウント＝me）
        user = "me"
    return user, token


def call(method, path, token, **params):
    params["access_token"] = token
    data = urllib.parse.urlencode(params).encode()
    url = f"{API if token.startswith('IG') else API_FB}/{path}"
    if method == "GET":
        req = urllib.request.Request(url + "?" + data.decode())
    else:
        req = urllib.request.Request(url, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace").replace(token or "~", "***")  # トークンをログに出さない
        raise RuntimeError(f"{e.code} {body}") from None


def verify_account(user, token):
    """トークンのアカウント名が suiri_casefile か確かめる。違えば止める"""
    me = call("GET", user, token, fields="username")
    name = me.get("username", "")
    if name != CONFIG["username"]:
        raise SystemExit(f"アカウント名が {name!r} です（{CONFIG['username']!r} のはず）。取り違え防止のため投稿しません。"
                         " Secrets の IG_USER_ID / IG_ACCESS_TOKEN が推理事件簿のものか確かめてください")
    print("アカウント確認 OK:", name)


# ---------- 投稿の一覧 ----------
def load_json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def post_time(name):
    m = NAME_RE.match(name)
    if not m:
        return None
    y, mo, d, h, mi = map(int, m.groups())
    return datetime.datetime(y, mo, d, h, mi, tzinfo=JST)


def is_story(name):
    return name.endswith("-story")


def images_of(folder):
    files = [p for p in folder.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png")]
    return sorted(files, key=lambda p: (len(p.stem), p.stem))


def lint_one(folder):
    """問題があればその説明の一覧を返す"""
    errs = []
    if post_time(folder.name) is None:
        errs.append("フォルダ名は「YYYY-MM-DD-HHMM-名前（英数字）」にしてください")
    imgs = images_of(folder)
    if not imgs:
        errs.append("画像（1.jpg など）がありません")
    if len(imgs) > 10:
        errs.append("画像は10枚までです")
    if is_story(folder.name):
        if len(imgs) != 1:
            errs.append("ストーリーズの画像は1枚だけにしてください")
        return errs
    cap = folder / "caption.txt"
    if not cap.exists():
        errs.append("caption.txt がありません")
    else:
        text = cap.read_text(encoding="utf-8").strip()
        if len(text) > 2200:
            errs.append(f"投稿文が長すぎます（{len(text)}字、2200字まで）")
        if len(re.findall(r"#\S+", text)) > 30:
            errs.append("ハッシュタグは30個までです")
        if "clubdex" in text.lower() or "クラブデックス" in text:
            errs.append("ClubDex の文が混ざっています（推理事件簿のアカウントです）")
    return errs


def lint():
    bad = 0
    for folder in sorted(p for p in POSTS.iterdir() if p.is_dir()):
        errs = lint_one(folder)
        print(("NG " if errs else "OK ") + folder.name, *(f"\n   - {e}" for e in errs))
        bad += bool(errs)
    if bad:
        sys.exit(1)


# ---------- 画像の用意 ----------
def to_public_jpeg(src, dst, story=False):
    """Instagram が受け付ける形（JPEG・縦横比 4:5〜1.91:1・幅1080）にして保存する"""
    from PIL import Image
    im = Image.open(src)
    im = im.convert("RGB")
    w, h = im.size
    ratio = w / h
    lo, hi = (9 / 16, 1.91) if story else (4 / 5, 1.91)
    if ratio < lo or ratio > hi:  # はみ出す分は切らずに、白で余白をつける
        if ratio < lo:
            nw, nh = round(h * lo), h
        else:
            nw, nh = w, round(w / hi)
        canvas = Image.new("RGB", (nw, nh), (255, 255, 255))
        canvas.paste(im, ((nw - w) // 2, (nh - h) // 2))
        im = canvas
        print(f"  縦横比を合わせるため余白をつけました: {src.name}")
    if story and im.width > 1080:
        im = im.resize((1080, round(im.height * 1080 / im.width)), Image.LANCZOS)
    if im.width > 1440:
        im = im.resize((1440, round(im.height * 1440 / im.width)), Image.LANCZOS)
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.save(dst, "JPEG", quality=92)


def prepare(only=None):
    now = datetime.datetime.now(JST)
    posted = load_json(POSTED, {})
    due = []
    for folder in sorted(p for p in POSTS.iterdir() if p.is_dir()):
        name = folder.name
        if name in posted:
            continue
        if only:
            if name != only:
                continue
        else:
            t = post_time(name)
            if t is None or t > now:
                continue
            if now - t > LATE_LIMIT:
                print("時刻を24時間以上過ぎているので投稿しません（出すときは手動で --id 指定）:", name)
                continue
        errs = lint_one(folder)
        if errs:
            print("中身に問題があるので投稿しません:", name, errs)
            continue
        urls = []
        for i, img in enumerate(images_of(folder), 1):
            dst = PUBLIC / f"{name}-{i}.jpg"
            to_public_jpeg(img, dst, story=is_story(name))
            urls.append(f"{CONFIG['public_base'].rstrip('/')}/ig/{dst.name}")
        story = is_story(name)
        due.append({"name": name, "images": urls, "story": story,
                    "caption": "" if story else (folder / "caption.txt").read_text(encoding="utf-8").strip()})
    if only and not due:
        raise SystemExit(f"{only} は見つからないか、投稿済みです")
    DUE.write_text(json.dumps(due, ensure_ascii=False, indent=1), encoding="utf-8")
    print("投稿するもの:", [d["name"] for d in due] or "なし")
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"count={len(due)}\n")


# ---------- 投稿 ----------
def wait_public(url, limit=600):
    """画像が公開されるまで待つ"""
    start, last = time.time(), ""
    while time.time() - start < limit:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; suiri-casefile-bot/1.0)",
                                                       "Range": "bytes=0-1023"})
            with urllib.request.urlopen(req, timeout=20) as r:
                last = f"{r.status} {r.headers.get('Content-Type', '')}"
                if r.status in (200, 206) and r.headers.get("Content-Type", "").startswith("image/"):
                    return True
        except urllib.error.HTTPError as e:
            last = str(e.code)
        except Exception as e:
            last = type(e).__name__
        time.sleep(20)
    print("画像が公開されたか確かめられませんでした（最後の応答:", last, "）")
    return False


def wait_container(cid, token):
    for _ in range(20):
        st = call("GET", cid, token, fields="status_code").get("status_code")
        if st in ("FINISHED", None):
            return
        if st == "ERROR":
            raise RuntimeError("画像の取り込みに失敗しました")
        time.sleep(6)


def is_fetch_error(e):
    m = str(e)
    return "9004" in m or "2207052" in m


def post_one(user, token, it):
    imgs = it["images"]
    if it.get("story"):
        c = call("POST", f"{user}/media", token, image_url=imgs[0], media_type="STORIES")
    elif len(imgs) == 1:
        c = call("POST", f"{user}/media", token, image_url=imgs[0], caption=it["caption"])
    else:  # カルーセル
        kids = []
        for url in imgs:
            k = call("POST", f"{user}/media", token, image_url=url, is_carousel_item="true")
            wait_container(k["id"], token)
            kids.append(k["id"])
        c = call("POST", f"{user}/media", token, media_type="CAROUSEL", children=",".join(kids), caption=it["caption"])
    wait_container(c["id"], token)
    p = call("POST", f"{user}/media_publish", token, creation_id=c["id"])
    try:
        link = call("GET", p["id"], token, fields="permalink").get("permalink", "")
    except Exception:
        link = ""  # ストーリーズは permalink が取れないことがある
    print("投稿しました:", it["name"], link)
    return link


def post(dry=False):
    items = load_json(DUE, [])
    if not items:
        print("投稿するものはありません")
        return
    posted = load_json(POSTED, {})
    if dry:
        for it in items:
            print("[試し] 投稿するはず:", it["name"], it["images"], it["caption"][:40].replace("\n", " "), "…")
        return
    user, token = creds()
    if not (user and token):
        raise SystemExit("Secrets の IG_ACCESS_TOKEN がないので投稿できません")
    verify_account(user, token)
    start, failed = time.time(), 0
    for it in items:
        for url in it["images"]:
            wait_public(url, limit=max(60, min(600, DEADLINE - (time.time() - start) - 300)))
        tries = 0
        while True:
            try:
                link = post_one(user, token, it)
                posted[it["name"]] = {"at": datetime.datetime.now(JST).isoformat(timespec="minutes"), "url": link}
                POSTED.write_text(json.dumps(posted, ensure_ascii=False, indent=1), encoding="utf-8")
                break
            except Exception as e:
                tries += 1
                # 公開直後に Instagram が古い 404 を読むことがあるので、少し待ってやり直す
                if is_fetch_error(e) and tries < 3 and DEADLINE - (time.time() - start) > 400:
                    print("画像を読めなかったので、少し待ってやり直します:", it["name"])
                    time.sleep(150)
                    continue
                print("投稿できませんでした:", it["name"], e)
                failed += 1
                break
    DUE.write_text("[]\n", encoding="utf-8")
    if failed:
        sys.exit(1)


def check():
    user, token = creds()
    if not (user and token):
        raise SystemExit("Secrets の IG_ACCESS_TOKEN が入っていません")
    print("トークンの種類:", "Instagram ログイン（IG…）" if token.startswith("IG") else
          ("統合ログイン（EAA…）" if token.startswith("EAA") else f"不明（長さ {len(token)}）"))
    verify_account(user, token)
    print("投稿の上限:", call("GET", f"{user}/content_publishing_limit", token, fields="quota_usage,config"))


def refresh():
    """Instagram ログインのトークンは60日で切れる。月1回延ばす（新しい値はログに出さない）"""
    user, token = creds()
    if not token.startswith("IG"):
        print("IG… のトークンではないので延長はしません")
        return
    try:
        r = urllib.request.urlopen(f"{API.rsplit('/', 1)[0]}/refresh_access_token?grant_type=ig_refresh_token&access_token={token}", timeout=60)
        res = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise SystemExit("延長できませんでした: " + e.read().decode(errors="replace").replace(token, "***")) from None
    days = int(res.get("expires_in", 0)) // 86400
    print(f"トークンの期限を延ばしました（あと約{days}日）")
    if res.get("access_token") and res["access_token"] != token:
        print("::warning::トークンの値が変わりました。Meta の開発者画面で作り直して Secrets の IG_ACCESS_TOKEN を入れ替えてください")


def main():
    args = sys.argv[1:]
    cmd = args[0] if args else "check"
    if cmd == "check":
        check()
    elif cmd == "lint":
        lint()
    elif cmd == "prepare":
        prepare(args[args.index("--id") + 1] if "--id" in args else None)
    elif cmd == "post":
        post(dry="--dry-run" in args)
    elif cmd == "refresh":
        refresh()
    else:
        print(__doc__)
        sys.exit(2)


if __name__ == "__main__":
    main()
