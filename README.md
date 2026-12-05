# 推理事件簿 SNS（@suiri_casefile の Instagram 自動投稿）

GitHub Actions ＋ Instagram 公式 API（Meta のアプリ「ClubDex Poster」の統合ログインで作ったトークン。Instagram ログイン方式は新しいアプリでは使えないと表示された）＋ 画像は GitHub で公開（このリポジトリは public なので raw.githubusercontent.com の URL を Instagram に渡す。Cloudflare は使わない）。
**public なので、posts/ に置いた画像・投稿文は投稿の前から誰でも見られる**（見せたくないものは投稿の直前に置く）。
**ClubDex（@clubdexjp）とは別のリポジトリ・別のトークン。** 投稿の前に必ずアカウント名が `suiri_casefile` か確かめ、違えば1件も投稿しない。
推理用の X は Buffer で投稿する（このリポジトリは Instagram だけ）。

## 投稿の置き方
```
posts/2026-12-10-1907-intro/
    1.jpg          ← 2.jpg, 3.jpg… と増やすとカルーセル（最大10枚）。png も可
    caption.txt    ← 投稿文（2200字・ハッシュタグ30個まで）
```
- フォルダ名の日付・時刻（日本時間）を過ぎた最初の実行（毎時7分、8:07〜23:07）で投稿される
- 時刻を24時間以上過ぎたものは自動では出さない（出すなら手動で id 指定）
- 画像は自動で JPEG・縦横比 4:5〜1.91:1 にそろえる（はみ出すときは白い余白）
- 投稿の前に `python3 tools/insta_post.py lint` で中身を確かめる
- 投稿したものは posted.json に記録（URL つき）
- 文面はユーザーの OK をもらってから posts/ に置く

## 手で動かす
Actions →「Instagram 投稿（推理事件簿）」→ Run workflow
- `check`：投稿せず、つながるか・アカウント名が合っているかだけ確かめる
- 投稿フォルダ名：時刻に関係なくすぐ投稿
- 空欄：時刻が来たものを投稿

## 最初の設定（1回だけ）
1. **Instagram のトークン**（Meta の開発者画面。ClubDex のアプリとは別にするか、同じアプリに suiri_casefile を追加）
   - 「Instagram API with Instagram login」で suiri_casefile をテスターに追加 → 承認（instagram.com/accounts/manage_access/）→ トークンを生成
2. **Secrets**（Settings → Secrets and variables → Actions。ユーザーが自分で入れる）
   - `IG_ACCESS_TOKEN`：統合ログインの「トークンを生成」で作ったトークン（EAA… で始まる。suiri_casefile の行のもの）
   - 数字の ID（17841442491478905）は config.json の ig_user_id に書いてあるので Secrets は不要
3. Actions で `check` を実行 → 「アカウント確認 OK: suiri_casefile」が出れば完了

## トークンの期限
Instagram ログインのトークンは60日。「Instagram トークンの延長」ワークフローが毎月1日に延ばす。
値が変わったと警告が出たら、作り直して Secrets を入れ替える。
