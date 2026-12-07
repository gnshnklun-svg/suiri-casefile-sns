# 小田切の一言のストーリーズ画像（1080×1920）
# 使い方：python3 make_story.py <出力.jpg> "<一言>" "<日付の小見出し>"
import sys, html
from playwright.sync_api import sync_playwright
from PIL import Image
out, line, date = sys.argv[1:4]
fs = 'file:///home/claude/wakaba-police-files/komorebi/node_modules/@fontsource'
e = html.escape
parts = [s for s in line.split('。')]
body = '。</span><br><span>'.join(e(s) for s in parts if s) + ('。' if line.endswith('。') else '')
body = '<span>「' + body + '」</span>'
h = f'''<!doctype html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="{fs}/zen-old-mincho/600.css"><link rel="stylesheet" href="{fs}/biz-udpgothic/400.css">
<style>html,body{{margin:0;background:#2a1e1a}}
.card{{position:absolute;left:70px;right:70px;top:300px;bottom:360px;background:#fffdf8;border:2px solid #e3d9c8;box-sizing:border-box;padding:80px 72px;color:#2a1e1a;
 border-left:2px solid #e3d9c8;box-shadow:inset 46px 0 0 #fffdf8, inset 48px 0 0 #d9a39b}}
.lab{{font:400 32px 'BIZ UDPGothic';color:#8a3a2e;letter-spacing:.06em;background:#fffdf8;display:inline-block}}
.date{{font:400 30px 'BIZ UDPGothic';color:#7a6e64;margin-top:18px;display:inline-block}}
.line{{position:absolute;left:72px;right:72px;top:50%;transform:translateY(-50%);font:600 52px/1.75 'Zen Old Mincho';letter-spacing:.03em;text-wrap:balance;line-break:strict}}
.line span{{display:inline-block;text-wrap:balance}}
.sig{{position:absolute;right:72px;bottom:70px;font:600 40px 'Zen Old Mincho';color:#3d322c;background:#fffdf8}}
.foot{{position:absolute;left:0;right:0;bottom:200px;text-align:center;font:400 30px 'BIZ UDPGothic';color:#d8cbb9;letter-spacing:.08em}}
</style></head><body><div class="card">
<div class="lab">若葉署 刑事課 ― 小田切の手帳より</div><br><div class="date">{e(date)}</div>
<div class="line">{body}</div>
<div class="sig">——小田切</div></div>
<div class="foot">事件ファイル制作室　@suiri_casefile</div></body></html>'''
open('/tmp/story.html', 'w').write(h)
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome')
    pg = b.new_page(viewport={'width': 1080, 'height': 1920}); pg.goto('file:///tmp/story.html'); pg.wait_for_timeout(800)
    pg.screenshot(path='/tmp/story.png'); b.close()
Image.open('/tmp/story.png').convert('RGB').save(out, quality=90)
