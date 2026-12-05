# AISEI

c0mpiled-15（提出 20:30 JST: 90 秒の自分撮りデモ動画 + GitHub URL）。実装の詳細は `SPEC.md` を正とする（まだリポジトリに無い場合は共有ドキュメント）。このファイルは今日の実装向けの約束事。

## プロジェクト

AISEI（AI + Sensei、「I say」と同じ発音）は、学習者向けの先生アプリを作る Software Factory。審査員に見せる主役はアプリではなく工場（工程 01〜08）である。アプリは固定の土台テンプレートで、工場が差し替えるのは `items.json`・お手本音声・設定だけ。診断は工場の必須の入り口ではなく、今日の適用例の一つであり、生産されたアプリが行う。今回の実装例は日本語（東京式）の高低アクセント。全言語対応とは主張しない。他言語は後からスキルを足せる設計、という位置づけに留める。

## リポジトリ構成と担当

現状の GitHub（https://github.com/MakotoTY/AISEI、`main`）にあるのは `README.md` だけ。以下はこれから作る構成（SPEC §1）。フロントは Vue でも React でもよい（`npm create vue@latest` または `npm create vite@latest`）。

```
<repo>/
├── README.md  SPEC.md  CLAUDE.md  pyproject.toml  .gitattributes
├── .claude/skills/ja-pitch-accent -> ../../skills/ja-pitch-accent
├── skills/ja-pitch-accent/   # SKILL.md, scripts/, data/
├── senseicore/               # audio, f0, align, voicevox, radar, contract
├── factory/                  # run.py, stages/, runs/<run_id>/
├── server/main.py            # FastAPI
└── app/                      # 土台テンプレート + public/generated/
```

| 担当 | 環境 | 持つもの |
|---|---|---|
| 雄大さん（GitHub: silloi） | Mac、工場側 | `factory/`、`skills/`、アプリの `/factory` 画面 |
| Shin（GitHub: MakotoTY） | Windows、アプリ側 | `senseicore/`、`server/`、`app/`（`/factory` 画面を除く） |

相手のフォルダは断りなく編集しない。下の共有契約を変えるときは先に合意する。

## 共有契約（SPEC の形をそのまま使う）

`items.json`（`app/public/generated/items.json`）は Item の配列。03 が書く。追加フィールドを足すなら先に合意する。

Item（§4.0）:

```json
{"id": "hashi-2", "surface": "橋", "reading": "ハシ", "accent": 2, "moras": ["ハ","シ"], "type": "尾高"}
```

`judge` の結果（§4.5）:

```json
{"ok": true, "pass": true,
 "expected_accent": 2, "estimated_accent": 2,
 "expected_hl": "LHL", "estimated_hl": "LHL",
 "drops_st": [-4.1, 6.3],
 "moras": [{"kana":"ハ","start":0.21,"end":0.33,"f0_hz":148.0,"st":-2.1}],
 "alignment": "pydomino",
 "message_ja": "下がり目は 2 拍目の後ろ（お手本どおり）"}
```

判定できないとき: `{"ok": true, "pass": false, "estimated_accent": null, "reason": "unvoiced", "message_ja": "…"}`

レーダー（§4.6、`diagnose` の出力。01 の入力）:

```json
{"ok": true, "skill": "ja-pitch-accent",
 "axes": [{"id":"pitch.heiban","label":"平板","score":0.9,"n":10},
          {"id":"pitch.atamadaka","label":"頭高","score":0.8,"n":10},
          {"id":"pitch.nakadaka","label":"中高","score":0.5,"n":6},
          {"id":"pitch.odaka","label":"尾高","score":0.3,"n":6}],
 "weakest": {"id":"pitch.odaka", "confusions":[{"expected":2,"estimated":0,"count":4}]}}
```

`run.json`（§5、`factory/runs/<run_id>/`。`/factory` 画面が読む）:

```json
{"run_id":"2026-12-05-1830","learner":"shin","stages":[
  {"id":"01","name":"仕様","status":"done","started":"…","ended":"…","summary":"最弱: 尾高 0.3","artifacts":["spec.json"]},
  {"id":"04","name":"テスト","status":"failed","summary":"負例の見分け 7/10","artifacts":["test_report.json"]},
  {"id":"05","name":"レビュー","status":"display_only"}],
 "iterations":[{"n":1,"stage":"04","result":"fail","fix":"drop_threshold_st 5.0→2.0"},{"n":2,"stage":"04","result":"pass"}]}
```

`status` は `pending` / `running` / `done` / `failed` / `skipped` / `display_only`。

API（§7.2、`server/main.py`）:

- `GET /api/health`
- `GET /api/items` → `items.json` と同じ内容
- `POST /api/judge`（multipart: `item_id`, `audio`）→ §4.5 の JSON。録音は保存せず、一時ファイルを消す。外部に送らない
- `POST /api/attempts`（余力）、`GET /api/radar`（余力）
- `GET /api/factory/run` → 最新の `run.json`
- `POST /api/factory/start`（余力）
- `app/dist` を静的配信

録音形式: SPEC はサーバーで ffmpeg により WAV へ変換。Shin さんの環境に ffmpeg が無ければ、フロントが最初から WAV を送る（要決定。なければ WAV 直送でよい）。

## 共通設定

次はプレースホルダ。決まったらこの節を更新する。

- Python バージョン: **要決定**（SPEC は `>=3.11`。`pydomino-prebuilt` は 3.11–3.14）
- VOICEVOX `speaker` ID: **要決定**（`GET http://localhost:50021/speakers` で確認）
- サーバーポート: **要決定**（SPEC 案: `8000`。起動例 `uvicorn server.main:app --port 8000`）
- ブランチ運用: **要決定**（案: 各自ブランチを切る、小さいコミット、こまめに `main` へ。`feat/factory-pipeline` は既にあるが、中身はまだ `main` と同じ）

VOICEVOX ENGINE は `http://localhost:50021`。Windows / Mac のアプリ版でよい。Docker は不要。

## クロスプラットフォーム（Mac / Windows）

- テキストは必ず `encoding="utf-8"` で開く・書く（Windows の Python 既定は UTF-8 ではない）。
- パスは `pathlib` を使う。`/` や `\` を直書きしない。
- `.gitattributes` を置き、改行は LF に揃える:

```
* text=auto eol=lf
```

- スクリプトに OS 固有のシェルコマンドを書かない。
- 既存の `README.md` は UTF-16 LE + CRLF。クレジットを足すときに UTF-8 / LF に直す。

## スキル規約

`skills/<name>/` は `SKILL.md` + `scripts/` + `data/`。スクリプト名は固定: `lookup` / `display` / `perturb` / `render` / `judge` / `diagnose`。

入出力（§2.3）:

- 呼び出し: リポジトリルートで `python skills/<skill>/scripts/<name>.py < in.json > out.json`
- stdin に JSON 1 個、stdout に JSON 1 個、ログは stderr
- 成功: `{"ok": true, ...}`、終了コード 0
- 失敗: `{"ok": false, "error": {"code": "...", "message": "..."}}`、終了コード 1
- 非対応: `{"ok": false, "error": {"code": "not_supported"}}`
- 共通ラッパは `senseicore/contract.py` の `run(main_fn)`。各スクリプトは `def main(inp: dict) -> dict` だけ書く
- アクセント番号は自分の知識で書かない。必ず `lookup.py`（Kanjium）の結果を使う

Claude Code は `.claude/skills/ja-pitch-accent` のシンボリックリンク経由で読む。**要確認:** Windows のシンボリックリンクは開発者モードが必要なことがある。使えなければフォルダをコピーする（フォールバック）。

## QA

04 のテストは決定的なコードで行う。LLM に「問題ない」と判断させてはいけない。デモ必須: 生成物に間違ったアクセントを 1 件混ぜ、テストがそれを検出し、直して再テストが緑、まで見せる。

修正ループでソースを触ってよいのは `skills/ja-pitch-accent/data/judge_params.json` だけ（それ以外のソース差分は工場が戻す）。デモの仕込みの修正対象は生成データであり、この制限の外。

## 優先順位

1. 04 が動く（検出 → 修正 → 再テストを含む）
2. `/factory` 画面
3. 01〜06 の通し
4. アプリの録音・採点
5. それ以外

待ち合いを避ける:

- 雄大さん: `judge` を固定結果のスタブにして工場の 01〜06 を先に通す。本物ができたら差し替える
- Shin: 工場の出力を待たず、手書きのサンプル `items.json` で画面を作る

## クレジット（README と About に必ず入れる。消さない・上書きして消さない）

- Kanjium（CC BY-SA 4.0）: "The pitch accent notation, verb particle data, phonetics, homonyms and other additions or modifications to EDICT, KANJIDIC or KRADFILE were provided by Uros O. through his free database." ＋ https://github.com/mifunetoshiro/kanjium へのリンクとライセンス名。大部分の元データは EDRDG（EDICT / KANJIDIC / KRADFILE）。EDRDG の出典文言は要確認（https://www.edrdg.org/edrdg/licence.html）。
- VOICEVOX: 使うキャラクターごとに「VOICEVOX:ずんだもん」のように表記（「VOICEVOX:キャラクター名」が規約で必須）。README、About、デモ動画にも出す。
- pydomino（MIT）、parselmouth / Praat、FastAPI、フロントの枠組みは README に一覧。
- 学習者の録音は保存しない、外部に送らない、と About に書く。

## エージェントへの注意

- メタな注意書き（「調べて確認できた事実だけを書く」等）を文書や README に足さない。
- スキルスクリプトの入出力規約を壊さない。
- 学習者の録音を外部ネットワークに送るコードを書かない。
- 画面の文言は日本語。コードコメントは短く。
- 迷ったら動くものを優先。余力の機能は後回し。
