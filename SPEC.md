# AISEI 実装仕様（c0mpiled-15）

AISEI（AI + Sensei、「I say」と同じ発音）。コンセプト名は「AI Sensei Factory」＝学習者のデータから「あなたならではの先生」を作る Software Factory。
この文書は Claude Code にそのまま渡す実装仕様。Shin さんにも共有する。2026-12-05 作成、提出 20:30 JST（90 秒デモ動画 + GitHub URL）。企画メモ: https://docs.google.com/document/d/1GRt28gtpavnyiq16WCQD9XyKBYuEJE9ZWmS14CdErM4/edit

---

## 0. ひとことで

工場は「学習者に何が必要か」を書いた仕様を受け取り、その人向けの先生アプリを作る。診断は工場の必須の入り口ではなく、適用例の一つである。今日のデモでは高低アクセントを取り上げ、生産されたアプリが学習者の録音を診断してレーダーチャートを出し、その結果を仕様にして工場が弱点専用の発音トレーナー（Web アプリ）を生成（または更新）する。今回の実装例は日本語（東京式アクセント）であり、全言語に対応しているとは主張しない。他の言語は Global / Specific の構成で、後からスキルを足せるという位置づけである。工場は「コードが動くか」ではなく「発音の判定が正しいか」を、お手本音声（VOICEVOX）と音声解析（pydomino + parselmouth）でテストしてから公開する。判定の知識は Agent Skill（`skills/ja-pitch-accent/`）として差し込む。

テーマ（Luma）との対応: 「AI エージェントで Software Factory を作る」＝ `factory/`、「YC RFS に沿ったプロダクト」＝ 生成される AISEI アプリ（AI 教師・自分のデータを自分で持つ・専門知識つき）。

### 図（2 層の知識構造）との対応

| 図 | 実装 |
|---|---|
| 谷（03〜05 が専門知識の層を通る） | 04 テストが Skill のスクリプトで判定する |
| 言語 specific 層（日本語） | `skills/ja-pitch-accent/`（東京式アクセントの規則・Kanjium・`[ ]` 表記・採点基準） |
| 言語 global 層 | `senseicore/`（F0 抽出、音素アラインメント、レーダーチャート、拍分割の枠組みなど言語を問わない処理） |
| 診断レーダーチャート → 01 → … → 08 → 09 診断 → 01 のループ | 今日の適用例では、アプリの診断レーダーが 01 の入力になり、08 のあとアプリが再診断（09）して 01 に戻る。01 はその結果（または別の仕様）から要件を書く。再診断はアプリ側（今日は簡易版のみ） |
| 教師の経験・カン・判断 | `SKILL.md` に書く判断基準 + `judge_params.json` の閾値。雄大さん（日本語教師）が書く／直す |

---

## 1. 全体構成とリポジトリ構成

```
<repo>/                         # Shin さんが作った GitHub リポジトリ
├── README.md                   # 提出用。概要・起動手順・クレジット（§8）
├── SPEC.md                     # この文書
├── CLAUDE.md                   # Claude Code 向けの短い注意（§9 の「やってはいけないこと」を転記）
├── pyproject.toml              # uv / Python >=3.11。senseicore を editable install
├── .claude/skills/
│   └── ja-pitch-accent -> ../../skills/ja-pitch-accent   # シンボリックリンク（要確認: §10）
├── skills/                     # 言語 specific 層。1 フォルダ = 1 スキル（§2）
│   ├── _template/              # 新スキルの雛形（SKILL.md とスクリプトの空実装）
│   └── ja-pitch-accent/
│       ├── SKILL.md
│       ├── scripts/{lookup,display,diagnose,perturb,render,judge}.py
│       ├── data/
│       │   ├── accents.txt             # Kanjium 生データ（無改変）
│       │   ├── LICENSE-kanjium.txt     # CC BY-SA 4.0
│       │   ├── ATTRIBUTION.md          # 表示すべき文言（§8）
│       │   ├── pairs_seed.json         # 手で選んだ最小対（§4.1）
│       │   ├── diagnostic_set.json     # アプリの診断画面用の語リスト（今日の適用例。§5 の 01 の入力になる）
│       │   └── judge_params.json       # 判定の閾値（修正エージェントが触ってよい唯一のファイル）
│       └── tests/test_contract.py      # スクリプトの入出力が規約どおりか
├── senseicore/                 # 言語 global 層（Python パッケージ）
│   ├── contract.py             # JSON stdin/stdout の共通ラッパ
│   ├── audio.py                # wav 読み込み（16kHz mono）
│   ├── f0.py                   # parselmouth で F0
│   ├── align.py                # pydomino で音素アラインメント（+ フォールバック）
│   ├── mora.py                 # カナ → 拍分割、拍 → 音素（日本語用。他言語は別モジュール）
│   ├── voicevox.py             # VOICEVOX ENGINE の HTTP クライアント
│   └── radar.py                # レーダーチャート用 JSON の組み立て
├── factory/                    # ソフトウェアファクトリー本体（§5）
│   ├── run.py                  # `python -m factory.run --learner shin` で 01→06 を順に実行
│   ├── registry.py             # skills/*/SKILL.md の frontmatter を読んでスキル一覧を作る
│   ├── llm.py                  # Claude 呼び出し（§5 冒頭）。--no-llm で固定出力に切替
│   ├── stages/s01_spec.py … s08_maintain.py
│   ├── fixtures/               # Shin さんの診断録音のサンプルと、--no-llm 用の固定出力
│   └── runs/<run_id>/          # run.json（工程ログ）, spec.json, plan.json, test_report.json
├── server/main.py              # FastAPI（§7.2）
└── app/                        # 生成されるアプリ（Vue 3 + TypeScript + Vite）
    ├── template/               # 固定の土台（手で作る）
    ├── public/generated/       # 03 が出力: items.json, audio/*.wav
    └── src/…                   # §7
```

方針:
- 土台（`app/template`, `server/`, `senseicore/`）は手で作る。工場（03）が毎回作り直すのは `app/public/generated/` と設定だけ。
- 実行環境は Python（`uv`）+ Node。VOICEVOX ENGINE は別プロセス（§4.4）。
- LLM 呼び出しは `claude-agent-sdk`（PyPI で存在確認、v0.2.190、`query()` と `ClaudeAgentOptions` を提供）か、`claude -p` のサブプロセス。どちらでも動くよう `factory/llm.py` に閉じ込める。API キーまたは Claude Code のログインが必要（要確認）。`--no-llm` では `factory/fixtures/` の固定出力で全工程が通ること（デモ当日の保険）。

---

## 2. スキルの共通規約

### 2.1 フォルダ構成（どのスキルも同じ）

```
skills/<lang>-<domain>/        # 例: ja-pitch-accent, ja-grammar, ja-kanji, en-stress
├── SKILL.md                   # frontmatter + 本文（LLM が読む）
├── scripts/                   # 固定名・固定入出力（工場のコードが直接叩く）
│   ├── lookup.py   display.py   diagnose.py   perturb.py   render.py   judge.py
├── data/                      # 辞書・パラメータ・ライセンス
└── tests/
```

### 2.2 SKILL.md の frontmatter

Claude Code のスキル形式（Agent Skills 標準）に従う。`name` はフォルダ名と一致させる。

```markdown
---
name: ja-pitch-accent
description: 日本語（東京式）の高低アクセントの規則と採点基準。単語のアクセント核の数字・[ ]表記・最小対の作成・お手本音声の生成・学習者音声のアクセント判定を行うときに使う。
metadata:
  language: ja
  domain: pitch-accent
  layer: specific
  contract: aisei-skill/v1
---
```

- `description` に「何ができるか」と「いつ使うか」を入れる（LLM が選ぶ手がかり）。
- `metadata` の独自キーは `factory/registry.py` が読む。標準でどう扱われるかは要確認だが、読み込めなくても registry は frontmatter を自分でパースするので動作に影響しない。
- 本文は 500 行以内を目安にする。詳しい表は `data/` に出す。

### 2.3 スクリプトの共通入出力

- 呼び出し: `python skills/<skill>/scripts/<name>.py < in.json > out.json`（作業ディレクトリはリポジトリルート）。
- 入力は stdin に JSON 1 個。出力は stdout に JSON 1 個。ログは stderr。
- 成功: `{"ok": true, ...}`、終了コード 0。
- 失敗: `{"ok": false, "error": {"code": "...", "message": "..."}}`、終了コード 1。
- 対応しない機能（例: grammar の `render`）は `{"ok": false, "error": {"code": "not_supported"}}` を返す。
- 共通ラッパ: `senseicore/contract.py` の `run(main_fn)` が上記を処理する。各スクリプトは `def main(inp: dict) -> dict` だけ書く。
- 6 つの意味:

| script | 役割 | 呼ぶ人 |
|---|---|---|
| `lookup` | 正解データを引く（辞書・最小対） | 02, 03, 04, LLM |
| `display` | 学習者に見せる表記（`[ ]`、H/L、VOICEVOX 記法） | 03, app |
| `diagnose` | 録音・記録から点数を出す（レーダーチャートの 1 軸） | アプリ（01 はその結果を使う）、08/09 |
| `perturb` | わざと間違えた例の仕様を作る | 04 |
| `render` | お手本（正例・負例）の音声を作る | 03, 04 |
| `judge` | 学習者音声を採点する | 04, app |

### 2.4 LLM とスクリプトの両立方針

- LLM（01 で仕様を文章化する、02 設計、修正エージェント）は `SKILL.md` を読んで知識を使う。スキルを使うかは LLM の判断でよい。
- 04 テストは毎回同じ手順で回したいので、工場のコードがスクリプトを直接呼ぶ。LLM は介在させない。
- アクセント番号は LLM に思い出させない。必ず `lookup.py` で Kanjium から引く。LLM が書いた文章に含まれるアクセント番号は、05 で辞書と照合する（余力）。

### 2.5 将来の拡張（同じ規約で足す。今日は未実装で、対応済みとは言わない）

| スキル | lookup | judge | 備考 |
|---|---|---|---|
| `ja-grammar` | 文法項目のルール表 | LLM + 採点基準で判定 | `perturb` は「は/が」の誤用文を作る |
| `ja-kanji` | 漢字の読み・部首 | 読みの一致 | 辞書は別ライセンスを確認 |
| `en-stress` | 英語の強勢辞書 | F0・強さ・長さで判定 | `senseicore` の f0 / align はそのまま使う（アラインメントの音素セットは英語用が別途必要） |

新スキルは `skills/_template/` をコピー → `SKILL.md` を書く → スクリプトを実装 → `factory/registry.py` が自動で拾う。工場側のコード変更は不要にする。

---

## 3. `ja-pitch-accent/SKILL.md` 本文の下書き

`skills/ja-pitch-accent/SKILL.md` の frontmatter（§2.2）に続けて以下を入れる。

`````markdown
# 日本語（東京式）の高低アクセント

## 前提
- 対象は東京式（共通語）の単語レベルのアクセントだけ。京阪式（関西）は別の段として将来足す。今日は扱わない。
- 文・複合語・句の途中のアクセント変化は扱わない。

## 拍（モーラ）
- 拍はかな 1 つ分の長さ。「きゃ」は 1 拍、「っ」「ん」「ー」はそれぞれ 1 拍。
- 例: あめ = 2 拍、がっこう = 4 拍（が・っ・こ・う）、とうきょう = 4 拍。

## 規則
1. 1 拍目と 2 拍目の高さは違う（1 拍語を除く）。
2. 一度下がったら、同じ語の中では上がらない。
3. 語の中で高い部分は 1 つのまとまりだけ。

## アクセント核の数字
- 数字 n = 「n 拍目の直後で下がる」。0 = 下がらない。
- 型の名前: 0 = 平板、1 = 頭高、2 以上で語の最終拍より前 = 中高、n = 語の拍数 = 尾高。
- 例: あめ(雨) = 1（`ア]メ`）、あめ(飴) = 0、はし(箸) = 1、はし(橋) = 2（尾高）、はし(端) = 0、かき(柿) = 0、かき(牡蠣) = 1。（Kanjium の値）
- 平板と尾高は、語だけでは同じに聞こえる。助詞（「が」）を付けて、助詞が下がるかで区別する。学習者に言ってもらうときは必ず「〇〇が」で言わせる。

## 表記（学習者に見せる）
- `]` = 下がり目（その直前の拍が最後の高）、`[` = 上がり目。
- 規則: 1 拍目の後ろに `[`（核が 1 のときは付けない）。核 n ≥ 1 のときは n 拍目の後ろに `]`。助詞を付けた形で書く。
- 例（助詞「ガ」付き）: 雨 = `ア]メガ`、飴 = `ア[メガ`、箸 = `ハ]シガ`、橋 = `ハ[シ]ガ`、端 = `ハ[シガ`。
- 内部ではカナ + 数字（`アメ, 1`）で持つ。`[ ]`、H/L（`HLL`）、VOICEVOX の `'` 記法は全部この数字から機械的に作る（`display.py`）。人が `'` を書かない。

## 判定の考え方
- 見るのは F0（声の高さ）の下がり目の位置だけ。母音の音色（フォルマント）は見ない。
- 上がり目は採点に使わない。1 拍目が重い音節だと上がり目がはっきりしないことがあるため。下がり目の位置が合っているかで合否を決める。
- 判定は「下がり目が n 拍目の後ろにあるか（0 は下がり目がない）」の一致。部分点・段階評価はしない。
- 話者の声の高さの違いは、発話全体の中央値からの相対（半音単位）にして吸収する。
- 辞書にない語は「不明」と返す。LLM がアクセントを推測して答えない。

## 使うスクリプト
`scripts/` の 6 つ（入出力は repo の SPEC.md §4）。04 テストでは工場のコードが直接呼ぶ。

## 限界
単語単位・東京式のみ。助詞「が」を付けた発話前提。複数アクセントを持つ語（Kanjium で `0,2` のように複数ある語）は最小対に使わない。録音環境が悪い（雑音・F0 が取れない）場合は判定できず `unvoiced` を返す。
`````

---

## 4. スクリプトの入出力と実装方針（`ja-pitch-accent`）

共通ルールは §2.3。以下は `skills/ja-pitch-accent/scripts/` の各スクリプト。

### 4.0 データ形式と共通型

- 語 `Item`: `{"id": "hashi-2", "surface": "橋", "reading": "ハシ", "accent": 2, "moras": ["ハ","シ"], "type": "尾高"}`
- `reading` はカタカナ（Kanjium はひらがななので変換）。`accent` は整数 0〜拍数。
- 拍分割（`senseicore/mora.py`）: 正規表現で `[ァ-ヴ][ァィゥェォャュョ]?|ッ|ン|ー` を拍に分ける。「ー」「ッ」「ン」は 1 拍。未知の並びはエラーにする。

### 4.1 `lookup.py` と Kanjium

**Kanjium（確認できた事実）**
- リポジトリ: https://github.com/mifunetoshiro/kanjium 。アクセントの生データは `data/source_files/raw/accents.txt`。ローカルで取得して確認済み（124,137 行、約 3.2 MB、README の「124,137 語」と一致）。
- 形式: UTF-8、タブ区切り 3 列、`表記<TAB>読み(ひらがな)<TAB>アクセント`。例: `雨	あめ	1`、`飴	あめ	0`、`柿	かき	0`、`牡蠣	かき	1`。
- アクセントは数字（アクセント核の位置、0 = 平板）。複数ある語はカンマ区切り（例: `１	ひと	0,2`、`台	うてな	0,1`）。約 17,200 行にカンマあり。
- 例外が混ざる: 品詞付き（`２つ	ふたつ	(副)0,(名)3`）、読みが空の行（`かさかさ		(副)1,(形動)0`）。パーサーは `(?:\((.*?)\))?(\d+)` で数字を取り、読みが空の行は読み込まない。
- 表記が全角数字・記号の行もある（`１０月` など）。

**ライセンス（確認済み）**
- README より: パッケージ内のものはクリエイティブ・コモンズ 表示-継承 4.0 国際（CC BY-SA 4.0）。商用・非商用ともに利用・改変は自由。LICENSE.txt は同梱されている。
- 表示義務あり。README が求める文言（アプリの About 画面等に表示）: "The pitch accent notation, verb particle data, phonetics, homonyms and other additions or modifications to EDICT, KANJIDIC or KRADFILE were provided by Uros O. through his free database."
- 大部分の元データは EDRDG（EDICT / KANJIDIC / KRADFILE）。EDRDG のライセンスに従って使用されていると README に書かれている。安全側で EDRDG の出典も `ATTRIBUTION.md` に書く（要確認: 必要な文言。https://www.edrdg.org/edrdg/licence.html）。
- 継承（SA）: `data/` の Kanjium 由来ファイルは CC BY-SA 4.0 のまま、無改変で同梱し、`data/LICENSE-kanjium.txt` を置く。コードのライセンスと分けて README に書く。派生物（`pairs_seed.json` など）の扱いは要確認（安全側で CC BY-SA 4.0 とする）。

**入出力**

```jsonc
// 語を引く
{"mode": "entry", "surface": "橋"}
// → {"ok": true, "entries": [
//      {"surface":"橋","reading":"キョウ","accent":[1], ...},
//      {"surface":"橋","reading":"ハシ","accent":[2],"moras":["ハ","シ"],"type":"尾高"}]}

// 最小対（手で選んだ種）
{"mode": "minimal_pairs", "seed": true}
// → {"ok": true, "groups": [
//      {"reading":"ハシ","items":[{"surface":"箸","accent":1},{"surface":"橋","accent":2},{"surface":"端","accent":0}]}, ...]}

// 最小対（自動抽出。候補。必ず人が確認する）
{"mode": "minimal_pairs", "auto": true, "max": 30}
```

**最小対の自動抽出（実装方針）**
1. `accents.txt` を読み、表記が漢字 1〜2 文字、読みがひらがな 2〜4 文字の行だけにする。品詞付きの数字は外す。
2. アクセントが複数ある行（`0,2` など）は除外する。
3. 読みでグループ化し、グループ内にアクセント番号が 2 種類以上あるものを最小対の候補にする。
4. 頻度で絞る（任意）: 同リポジトリの `data/source_files/raw/wikipedia_freq.txt`（行形式 `語<TAB>回数`、先頭が `#source:` のコメント行）。表記が頻度表の上位にあるものだけ残す。
5. 注意: 確認のため緩い条件（頻度なし）で数えたら、候補の読みが約 4,900 個あった。そのまま出すと珍しい語が混ざるので、今日の出題は `pairs_seed.json`（下）を使い、自動抽出は「他の語にも広げられる」ことを見せる用。

**今日使う種（Kanjium で値を確認済み）**

| 読み | 語（アクセント） |
|---|---|
| あめ | 雨(1)、飴(0) |
| はし | 箸(1)、橋(2)、端(0) |
| かき | 柿(0)、牡蠣(1) |
| はな | 鼻(0)、花(2)、端(1) |
| かみ | 神(1)、紙(2)（髪も 2 で紙と同じなので外す） |
| あき | 秋(1)、空き(0) |
| いま | 今(1)、居間(2) |
| さけ | 酒(0)、鮭(1) |

`pairs_seed.json` は上の表を `{"reading":"ハシ","items":[{"surface":"箸","accent":1}, …]}` の配列にしたもの。起動時に `accents.txt` と突き合わせ、ずれがあればエラーにする（これが `test_contract.py` の 1 つ目）。
注意: 辞書の値は東京式の一般的なアクセントだが、話者や辞書によって揺れる語がある（秋・空きなどは要確認。日本語教師の雄大さんの感覚で外してよい）。

### 4.2 `display.py`

```jsonc
// in
{"reading": "ハシ", "accent": 2, "carrier": "ガ"}
// out
{"ok": true,
 "bracket": "ハ[シ]ガ",          // 学習者に見せる
 "hl": "LHL",                    // 拍ごとの高低（H/L）
 "hl_by_mora": [{"kana":"ハ","h":false},{"kana":"シ","h":true},{"kana":"ガ","h":false}],
 "aquestalk": "ハシ'ガ",         // VOICEVOX 用。人は書かない
 "type": "尾高"}
```

規則（word の拍数 n、助詞 1 拍を付けた全体 N = n + 1、核 a）:
- H/L: 1 拍目は a == 1 のとき H、それ以外は L。2 拍目以降は、a == 0 なら全部 H、a ≥ 1 なら a 拍目まで H、それより後は L。
  - 例: 雨(1)+ガ = `HLL`、飴(0)+ガ = `LHH`、橋(2)+ガ = `LHL`、箸(1)+ガ = `HLL`。
- `bracket`: 核が 1 でなければ 1 拍目の後ろに `[`。核 a ≥ 1 なら a 拍目の後ろに `]`。
- `aquestalk`: a ≥ 1 なら a 拍目の後ろに `'`。a == 0 なら全体の最後の拍（助詞）の後ろに `'`（VOICEVOX は 1 つのアクセント句に `'` がちょうど 1 つ必要で、位置は 1 拍目の後ろ以降。下記 4.4）。
  - 例: 雨 = `ア'メガ`、飴 = `アメガ'`、橋 = `ハシ'ガ`。
- 1 拍語（例: 「ひ」）は a=1 で `ヒ]ガ`、a=0 で `ヒ[ガ`。
- 英語話者向けのアポストロフィ表記（`a'me`）は表示の選択肢として足してもよい（余力）。

### 4.3 `perturb.py`

```jsonc
// in
{"reading": "ハシ", "accent": 2, "max": 2}
// out: 正解以外の「間違いの候補」。最小対の相手を優先する
{"ok": true, "variants": [{"accent": 1, "reason": "minimal_pair:箸"}, {"accent": 0, "reason": "minimal_pair:端"}]}
```

- 候補は `0..拍数` のうち正解以外。最小対の相手（同じ読みで別のアクセント）を先に、足りなければ核を 1 拍ずらしたものを入れる。
- 出力は VOICEVOX に渡す `accent` の値の一覧だけ。音声は作らない（`render.py` が作る）。

### 4.4 `render.py` と VOICEVOX ENGINE

**VOICEVOX ENGINE（確認できた事実、README と engine のソースより）**
- 起動（Docker）: `docker pull voicevox/voicevox_engine:cpu-latest`、`docker run --rm -p '127.0.0.1:50021:50021' voicevox/voicevox_engine:cpu-latest`。API ドキュメントは起動後 http://127.0.0.1:50021/docs 。README には、エディタを起動した状態でも同じ URL でエンジンが使える旨がある（Docker の代わりに VOICEVOX アプリを起動するだけでもよい）。要確認: Apple Silicon の Mac で `cpu-latest` が動くか（エミュレーションの可能性）。動かなければ VOICEVOX アプリを使う。
- 調査に使った Linux 環境には Docker がなく、エンジンの実機検証は未実施。以下は README とエンジンのソース（`tts_pipeline/model.py`, `kana_converter.py`）で確認した仕様。
- AquesTalk 風記法のルール: カナは全部カタカナ。アクセント句は `/` または `、` で区切る（`、` のときだけ無音が入る）。カナの手前の `_` で無声化。アクセント位置は `'`、全てのアクセント句に 1 つ必要。句末の全角 `？` で疑問。
- ソースの検証: `'` が句頭にあるとエラー（「句頭にアクセントは置けません」）、1 句に 2 つあるとエラー、無いとエラー。`AccentPhrase.accent` は整数で `ge=1`（1 以上）かつ拍数以下。つまり平板は「アクセント = 句の最後の拍」で表す。
- 注意: `accent` が最後の拍のとき、単語を単独で読ませると平板と尾高が同じ音になる。だから助詞「ガ」を同じアクセント句に入れて読ませる（`アメガ'` と `ア'メガ`）。
- 手順（README のサンプルと同じ流れ）:
  1. `POST /audio_query?speaker={id}` （text は何でもよい。例: 読みのカナ） → クエリ JSON（`accent_phrases` を含む）
  2. `POST /accent_phrases?speaker={id}&is_kana=true`（text = 例 `ハシ'ガ`）→ アクセント句の配列
  3. 1 の `accent_phrases` を 2 の結果で置き換え
  4. `POST /synthesis?speaker={id}`（body = クエリ JSON）→ wav（バイナリ）
- `speaker` はスタイル ID。`GET /speakers` で確認できる。要確認: 使うキャラクターの ID（README の例は `speaker=1`）。
- 各拍の `consonant` / `vowel` が `/accent_phrases` の応答に入る。`senseicore/mora.py` の「拍 → 音素」表をこの応答と突き合わせるテストを作る（4.6 の整合テスト）。
- ライセンス: 音声は選んだキャラクターの利用規約に従う。ずんだもん・四国めたんなど「VOICEVOX:キャラクター名」のクレジット表記が必須で、アプリの紹介画面など探せば分かる場所に書く（https://zunko.jp/con_ongen_kiyaku.html で確認）。ENGINE 本体のライセンス（GitHub 表示は "Other"）は HTTP 経由で使うだけなので今日は問題にしないが、再配布するなら要確認。

**入出力**

```jsonc
// in
{"reading": "ハシ", "accent": 2, "carrier": "ガ", "speaker": 3,
 "out": "app/public/generated/audio/hashi-2.wav", "engine": "http://127.0.0.1:50021"}
// out
{"ok": true, "path": "app/public/generated/audio/hashi-2.wav", "aquestalk": "ハシ'ガ",
 "phonemes": ["pau","h","a","sh","i","g","a","pau"], "sample_rate": 24000}
```

- `engine` に繋がらないとき: `{"ok": false, "error": {"code": "engine_unreachable"}}`。
- 全語の音声は 03 で一度だけ作って `app/public/generated/audio/` に置く。アプリの実行時には VOICEVOX は要らない（デモ当日にエンジンが動かなくても再生できる）。
- 出力サンプルレートは VOICEVOX の既定値（24kHz と思われる。要確認）。`audio.py` が 16kHz に変換する。

### 4.5 `judge.py`（pydomino + parselmouth）

**pydomino（確認できた事実）**
- リポジトリ: https://github.com/DwangoMediaVillage/pydomino （ドワンゴ、MIT ライセンス）。日本語音声の音素アラインメント。GPU 不要。本家の導入は CMake・サブモジュールが必要で重い（`git clone --recursive` → `pip install ./`）。
- 代替（推奨）: `pip install pydomino-prebuilt`（PyPI、派生パッケージ。リポジトリ https://github.com/tsukumijima/pydomino-prebuilt ）。Windows / macOS（x64・arm64）/ Linux の wheel あり、Python 3.11〜3.14 対応（パッケージ説明より）、ONNX モデル同梱、`import pydomino` で本家と同じように使える。
- 調査用の Linux 環境（Python 3.13）で `pip install pydomino-prebuilt` が通り、ダミー音声で `Aligner().align()` が動くことを確認した。macOS arm64 は未検証（要確認）。実際の発話での精度も未検証（要確認）。
- API:
  ```python
  import pydomino
  aligner = pydomino.Aligner()                      # prebuilt はモデル同梱で引数不要（本家は onnx のパスが必要）
  # y: float32, 16kHz, モノラル, 値は -1〜1
  result = aligner.align(y, "pau h a sh i g a pau", 3)   # → [(開始秒, 終了秒, 音素), ...]
  ```
  音素列は半角スペース区切りで、先頭と末尾は `pau` 必須。第 3 引数は各音素に最低限割り当てるフレーム数（1 フレーム 10 ms、3 で 30 ms 以上）。使える音素: `pau ry r my m ny n j z by b dy d gy g ky k ch ts sh s hy h v f py p t y w N a i u e o I U cl`（`I` `U` は無声化した母音、`cl` は促音）。
- 注意: ブログ等では、定義されていない音素の遷移で `RuntimeError: Transition from X to Y is not defined` が出る例が報告されている。必ず try/except し、失敗したらフォールバック（下）に切り替える。

**parselmouth（確認できた事実）**
- `pip install praat-parselmouth`（調査用の Linux 環境で 0.4.7 が入ることを確認）。Praat を Python から使える。
- 音声の読み込み・変換: `sound = parselmouth.Sound(path).convert_to_mono().resample(16000)`、波形は `sound.values[0].astype(np.float32)`（この手順で pydomino の入力にできることを確認）。librosa は不要。
- F0: `pitch = sound.to_pitch(time_step=0.01, pitch_floor=75, pitch_ceiling=600)`、`pitch.selected_array['frequency']`（有声でないフレームは 0）。テスト用の合成音（200Hz → 120Hz）で期待どおりの値が取れることを確認した。

**入出力**

```jsonc
// in
{"audio": "path/to/learner.wav",          // 16kHz でなくてよい。audio.py が変換
 "reading": "ハシ", "expected_accent": 2, "carrier": "ガ",
 "params": null}                           // null なら data/judge_params.json
// out
{"ok": true, "pass": true,
 "expected_accent": 2, "estimated_accent": 2,
 "expected_hl": "LHL", "estimated_hl": "LHL",
 "drops_st": [-4.1, 6.3],                   // 拍 k と k+1 の間の下がり幅（半音）k=1..n。2 拍語なら 2 個（2 個目は 2 拍目→助詞）
 "moras": [{"kana":"ハ","start":0.21,"end":0.33,"f0_hz":148.0,"st":-2.1}, ...],
 "alignment": "pydomino",                   // 失敗時は "uniform"
 "message_ja": "下がり目は 2 拍目の後ろ（お手本どおり）"}
// 判定できないとき
{"ok": true, "pass": false, "estimated_accent": null, "reason": "unvoiced", "message_ja": "声の高さが取れませんでした。もう少し大きな声で…"}
```

**アルゴリズム（`senseicore` の f0 / align を使う）**
1. 音声を 16kHz モノラルに（`audio.py`）。
2. 拍 → 音素列（`mora.py`、語 + 助詞）→ `pau` で挟んで pydomino に渡し、音素ごとの区間を得る。拍の区間は「その拍の子音 + 母音」の合計。「ー」は直前の母音をもう 1 つ入れる。「ン」は `N`、「ッ」は `cl`。
3. F0 を取り、拍ごとに母音区間の中央付近（区間の中 60%）の有声フレームの中央値を求める。有声フレームがなければその拍は欠損とする。
4. 発話全体の F0 中央値を基準に半音（`12 * log2(f0 / 基準)`）にする。
5. 下がり幅 `drop(k) = st[k] - st[k+1]`（k = 1..n、n は語の拍数）。欠損は隣の拍で補う。
6. 推定アクセント = `drop(k)` が最大の k。ただし最大値が閾値（`drop_threshold_st`）未満なら 0（平板）。
7. `pass = (estimated == expected)`。上がり目は見ない。
8. pydomino が例外を出したら、F0 の有声区間の開始〜終了を拍の数（助詞を含む）で等分して拍区間とする（`alignment: "uniform"`）。粗いが動く。`--no-align` オプションでも切り替えられる。

**`data/judge_params.json`（修正エージェントが直してよい唯一のファイル）**
```json
{"drop_threshold_st": 2.0, "pitch_floor_hz": 75, "pitch_ceiling_hz": 600,
 "core_window_ratio": 0.6, "min_voiced_moras_ratio": 0.7}
```
初期値は仮。実測で調整する（要確認）。デモでは「04 が 1 回落ちて直る」流れを必須とする。生成物（`items.json` かお手本音声）に、Kanjium と一致しないアクセント番号またはお手本をわざと 1 件混ぜ、決定的なテストがそれを検出し、修正して再テストが通るところまで見せる。LLM に「問題ない」と判断させるだけでは不可。

**マイク録音の変換**: ブラウザの MediaRecorder は webm（opus）で返ることが多い。サーバー側で `ffmpeg -i in.webm -ar 16000 -ac 1 out.wav` で変換する（調査用の Linux 環境には ffmpeg があった。Mac では `brew install ffmpeg`。要確認）。ffmpeg が使えないなら、フロントで WAV にエンコードして送る。

### 4.6 `diagnose.py`

```jsonc
// in: 診断用の語の試行結果（app か fixtures から）
{"attempts": [{"item_id":"hashi-2","expected":2,"estimated":1,"pass":false}, …]}
// out: レーダーチャートの軸ごとの点数（0〜1）
{"ok": true, "skill": "ja-pitch-accent",
 "axes": [{"id":"pitch.heiban","label":"平板","score":0.9,"n":10},
          {"id":"pitch.atamadaka","label":"頭高","score":0.8,"n":10},
          {"id":"pitch.nakadaka","label":"中高","score":0.5,"n":6},
          {"id":"pitch.odaka","label":"尾高","score":0.3,"n":6}],
 "weakest": {"id":"pitch.odaka", "confusions":[{"expected":2,"estimated":0,"count":4}]}}
```

- 軸は「型」ごと（平板・頭高・中高・尾高）の正答率。拍数の少ない語の型は偏るので `n` も返す。
- 診断用の語は `data/diagnostic_set.json`（約 12 語、型が偏らないように。例: 平板・頭高・中高・尾高が 3 語ずつ）。
- 診断はアプリが行う。今日の適用例では、Shin さんが診断画面で読み上げた録音（または、画面を使わずに置く wav を `factory/fixtures/shin/` に置く）をアプリが `judge.py` にかけてレーダーを作る。その結果を工場の 01 が仕様の入力として受け取る。会話の録音から自動で語を拾う（音声認識）のは今日はやらない（余力以下）。この点は企画メモの「会話から診断」より狭い。

### 4.7 テスト（`tests/test_contract.py`）

- 全スクリプトが規約どおり `{"ok": ...}` を返す。
- `pairs_seed.json` の値が `accents.txt` と一致する。
- `display` の出力が §3 の例と一致する（雨・飴・橋・箸・端）。
- `mora.py` の拍 → 音素が、VOICEVOX の `/accent_phrases` 応答の `consonant`/`vowel` と一致する（エンジンが動いているときだけ。動いていなければスキップ）。

---

## 5. 工場の工程（SDLC 01〜08）

実行: `python -m factory.run --learner shin [--no-llm] [--from 03]`。各工程は `factory/stages/sNN_*.py` の関数で、`runs/<run_id>/run.json` に状態を書く（§7.3 の画面が読む）。

```jsonc
// run.json
{"run_id":"2026-12-05-1830","learner":"shin","stages":[
  {"id":"01","name":"仕様","status":"done","started":"…","ended":"…","summary":"最弱: 尾高 0.3","artifacts":["spec.json"]},
  {"id":"04","name":"テスト","status":"failed","summary":"負例の見分け 7/10", "artifacts":["test_report.json"]},
  {"id":"05","name":"レビュー","status":"display_only"}],
 "iterations":[{"n":1,"stage":"04","result":"fail","fix":"drop_threshold_st 5.0→2.0"},{"n":2,"stage":"04","result":"pass"}]}
```
`status` は `pending / running / done / failed / skipped / display_only`。

| 工程 | 今日 | 実装 |
|---|---|---|
| 01 仕様・要件 | **今日やる** | ① 「学習者に何が必要か」の仕様を受け取る。今日の適用例では、生産されたアプリ（初回は土台テンプレートの診断画面でもよい）が出した診断結果（レーダー JSON、スキルごとの `diagnose` 出力）を入力にする。② 最弱の軸を選び、LLM が `spec.json` を書く（対象の型、練習に使う最小対の方針、合格条件）。合格条件の既定値は下の「04 テスト・QA の詳細」の表。LLM なし（`--no-llm`）なら固定のテンプレート。 |
| 02 設計 | **今日やる** | LLM（計画）が `SKILL.md` の description 一覧を読み、使うスキルを選ぶ。出題語は `lookup.py minimal_pairs` の候補から、`spec.json` の最弱の型を含む組を選んで `plan.json` にする（`items`, `carrier`, `speaker`, `thresholds`）。ガード: LLM が返した語・読み・アクセントは `lookup.py entry` と照合し、一致しないものは捨てる。 |
| 03 コード生成 | **今日やる** | 決定的なスクリプト。`plan.json` の各語について `display.py` → `render.py`（正例の音声）を実行し、`app/public/generated/items.json` と `audio/*.wav` を出力。設定（学習者名、クレジット文言）も出力。LLM は使わない（任意: 各組の「聞き分けのコツ」の短い文を LLM に書かせる。出力にアクセント番号が出たら辞書と照合して違えば捨てる）。 |
| 04 テスト・QA | **今日やる（ここが売り）** | 下記。 |
| 修正 → 再テスト | **今日やる（デモ必須）** | 04 が失敗したら、修正エージェント（Claude）に `test_report.json` を渡す。閾値の調整で触ってよいのは `skills/ja-pitch-accent/data/judge_params.json` だけ（それ以外のソースの差分は工場が元に戻す）。デモでは、生成物にわざと間違ったアクセントを 1 件混ぜ、04 がそれを検出 → 該当項目の番号やお手本音声を直して再テストが通る、まで見せる。この仕込みの修正対象は生成データであり、`judge_params.json` に限らない。最大 3 回。毎回 `iterations` に記録。 |
| 05 レビュー・セキュリティ | **表示のみ**（余力で最小の実チェック） | 画面に工程として出す。余力があれば決定的なチェックを 3 つ: `ATTRIBUTION.md` の文言が `app/` のクレジット画面に出ている／VOICEVOX のクレジット文字列がある／録音を外部に送る通信がない（コードに外部 URL の fetch が無い）。 |
| 06 デプロイ | **今日やる** | `npm run build`（`app/`）→ FastAPI が `app/dist` を配信（`uvicorn server.main:app --port 8000`）。URL を `run.json` に書く。外部公開が必要なら Cloudflare Tunnel 等を使う（要確認。公開しなくても、同じネットワークの端末や PC 画面でデモは可能）。静的ファイルだけの置き場（GitHub Pages 等）では採点 API が動かないので不可。 |
| 07 運用・監視 | **表示のみ**（余力で記録） | app が試行結果を `server/data/attempts/<learner>.jsonl` に保存（学習者の手元に置く、外に送らない）。画面は工程として表示。 |
| 08 保守・移行 / 09 診断 | **表示のみ**（余力: 再診断） | 画面に出す。余力があれば、アプリが `attempts.jsonl` から `diagnose.py` を再実行してレーダーを更新し、その結果を工場の 01 に戻す。スキルを更新したら全アプリに 04 を回し直す、は説明のみ。 |

### 04 テスト・QA の詳細

対象: `plan.json` の全語（約 10〜15 語）。すべて `skills/ja-pitch-accent/scripts/` を直接呼ぶ（LLM は使わない）。

1. 正例: 各語 `(reading, accent)` を `render.py` → `judge.py`（`expected_accent = accent`）。`pass == true` が期待。
2. 負例: 各語 `perturb.py` で別のアクセントを最大 2 つ → `render.py` → `judge.py`（`expected_accent` は正解のまま）。`pass == false` が期待（見分けられた）。
3. お手本のずれ検出: 03 で作った実際のお手本の wav 自体を `judge.py` にかけ、`estimated_accent` が Kanjium の値と一致するか確認。一致しない語は `mismatches` に入れる（VOICEVOX の読みが辞書とずれている、または判定側の閾値が合っていない）。
4. 生成物のスキーマ／整合チェック: `items.json` の各語が Kanjium に存在する、アクセント番号が辞書と一致する、同じ読みでアクセントが違う最小対の相手がいる、必須フィールドが欠けていない。1 件でも欠けたら失敗。

デモ必須: 上記 3 または 4 が落ちるよう、生成物に間違ったアクセントを 1 件混ぜる。`/factory` 画面で検出 → 修正 → 再テストが緑、まで見せる。

合格条件の例（`spec.json` に書く。環境次第で調整、要確認）:

| 指標 | 条件 |
|---|---|
| 正例の合格率 | 90% 以上 |
| 負例の拒否率（見分け） | 90% 以上 |
| お手本と Kanjium の一致 | 100%（外れた語は出題から外す、でもよい） |
| `judge` が `unvoiced`/例外になった数 | 0 |

`test_report.json` の例:
```json
{"pass": false, "positive": {"n": 12, "ok": 11}, "negative": {"n": 22, "rejected": 17},
 "model_vs_kanjium": {"n": 12, "match": 11, "mismatches": [{"item_id":"hashi-0","expected":0,"estimated":2}]},
 "errors": [], "failed_cases": [{"kind":"negative","item_id":"kaki-0","variant":1,"estimated":0}]}
```

---

## 6. 作業の順序（依存関係）

1. `senseicore` と `skills/ja-pitch-accent/scripts/` の `lookup` / `display` / `render` / `judge`（これが 04 の土台）。
2. 04 を単体で動かす（`python -m factory.stages.s04_test`）。ここを最優先で動かす。
3. 01 → 03 → 06 の流れと `/factory` 画面（各工程の入力と成果物・テスト結果が見えること。デモ必須）。
4. 02 と修正ループ、LLM の接続。デモ用の「04 が一度落ちて直る」仕込み。
5. アプリ画面、05/07/08 の表示。

---

## 7. 生成するアプリ: アクセント最小対トレーナー（AISEI）

Shin さん向け。静的な Web アプリ + FastAPI（採点用）。フロントは Vue または React（Shin さんが慣れている方。`npm create vue@latest` または `npm create vite@latest` で雛形を作る）。Oxlint や Vitest は入れても入れなくてもよい（今日は動くことを優先）。

### 7.1 画面

- 練習画面（`/`）: 最小対のカード（`雨 / 飴`、`箸 / 橋 / 端`、`柿 / 牡蠣` …）。
  1. 語を選ぶと `bracket` 表記（`ハ[シ]ガ`）と、その語のお手本の波形/ピッチ曲線が出る。
  2. お手本の再生ボタン（`generated/audio/*.wav`）。
  3. 録音ボタン（`getUserMedia` + `MediaRecorder`）。「〇〇が」と言う。
  4. 採点: `POST /api/judge` → 結果（合否、`message_ja`、検出したアクセントと期待）。
  5. ピッチ曲線: お手本と自分の F0 を重ねて表示（拍ごとの `st`。SVG か `<canvas>`）。
  6. 「聞き分けクイズ」: お手本をランダムに 1 つ再生して、どの語かを選ぶ（任意。余力）。
- 診断画面（`/diagnose`）: 今日の適用例では、ここで学習者を診断する。診断用の語を順に録音 → `diagnose` → レーダーチャート（SVG の多角形）。この結果が工場の 01 の入力になる。軸は平板・頭高・中高・尾高の 4 つは実測。文法・語彙・漢字などは「未登録（スキルを足すと増える）」と薄く表示（図の 6 軸との対応）。
- 工場の画面（`/factory`）: デモ必須。01〜08 を順に並べ、各工程が何を受け取って何を出したか（成果物、テスト結果）を表示する。`run.json` を数秒おきに読んで `status` を表示（実行中・完了・失敗・表示のみ）。04 の指標、`iterations`（失敗 → 修正 → 再テスト）が見える。審査員に見せる主役はアプリではなくこの画面。
- このアプリについて（About）: クレジット（§8）。

### 7.2 サーバー（`server/main.py`、FastAPI）

- `GET /api/health`
- `GET /api/items` → `app/public/generated/items.json` と同じ内容
- `POST /api/judge`（multipart: `item_id`, `audio`）→ `ffmpeg` で wav に変換 → `judge.py` と同じ関数を呼ぶ → JSON（§4.5 の出力）。録音ファイルは保存せず、一時ファイルを消す（外部に送らない）。
- `POST /api/attempts`（余力）、`GET /api/radar`（余力、`diagnose.py`）
- `GET /api/factory/run` → 最新の `run.json`
- `POST /api/factory/start`（余力）→ 工場をサブプロセスで起動
- `app/dist` を静的配信
- 依存: `fastapi`、`uvicorn`、`python-multipart`、`numpy`、`praat-parselmouth`、`pydomino-prebuilt`（`requests` か `httpx`）

### 7.3 フロント構成

```
app/src/
├── main.ts   App.vue   router.ts
├── views/{Practice,Diagnose,Factory,About}.vue
├── components/{ItemCard,RecorderButton,PitchCurve,RadarChart,StageTimeline}.vue
├── api.ts          # fetch ラッパと型（items, judge result, run.json）
└── types.ts        # Item, JudgeResult, RunLog …（§4, §5 の JSON と同じ形）
```

---

## 8. クレジット・ライセンス（README と About 画面に必ず入れる）

- Kanjium（CC BY-SA 4.0）: "The pitch accent notation, verb particle data, phonetics, homonyms and other additions or modifications to EDICT, KANJIDIC or KRADFILE were provided by Uros O. through his free database." ＋ https://github.com/mifunetoshiro/kanjium へのリンク、ライセンス名。EDRDG の出典（文言は要確認）。
- VOICEVOX: 使うキャラクターごとに「VOICEVOX:ずんだもん」のように表記（キャラクターの規約で必須）。アプリのこのクレジット画面と README、デモ動画にも出す。
- pydomino（MIT）、parselmouth / Praat、FastAPI、Vue などは README に一覧。
- 学習者の録音: サーバーに保存しない、外部に送らないことを About に書く。

---

## 9. Claude Code への注意（`CLAUDE.md` に転記）

- アクセントの数字を自分の知識で書かない。必ず `lookup.py` の結果を使う。
- `skills/*/scripts/` の入出力は §2.3 の規約を壊さない。
- 修正ループで触ってよいのは `judge_params.json` だけ。
- 外部ネットワークに録音を送るコードを書かない。
- 日本語のテキスト（画面・メッセージ）は日本語で。コードのコメントは短く。
- 迷ったら動くものを優先。余力の機能は後回し。

---

## 10. 作業分担の候補と時間配分（案）

### 作業分担（ふわっとした案）
| 担当 | 案 |
|---|---|
| 雄大さん（Claude Code） | `factory/`、`skills/` の SKILL.md・規約、`app/` の画面、全体の統合、`judge_params.json` の調整（日本語教師としての耳） |
| Shin さん | `senseicore/`（audio / f0 / align / voicevox）と `judge.py` の実装・実測、VOICEVOX の起動と音声の確認、診断用の録音（Shin さんの声）、`server/main.py` |
| 2 人で | 04 の実測と閾値決め、デモ動画の流れ、README とクレジット |

フロントの土台は Vue でも React でもよい（Shin さんが慣れている方）。`npm create vue@latest` または `npm create vite@latest`（React）で始める。

### 時間配分の目安（JST、今 17:15 頃）
| 時刻 | やること |
|---|---|
| 〜17:40 | リポジトリ clone、`uv` 環境、VOICEVOX 起動確認、`pydomino-prebuilt` / `parselmouth` のインストール確認（Mac arm64 で通るか） |
| 〜18:30 | 一通り動く: `lookup` `display` `render` `judge` が動き、04 が走り、`factory.run` が 01→06 を通る（LLM は固定出力でよい） |
| 〜19:30 | 修正: 閾値調整、LLM（01/02/修正）を接続、app の画面と `/factory`、クレジット、README |
| 19:30〜20:10 | デモ動画（90 秒）の撮影・編集。保険に `--no-llm` で通る状態を確認 |
| 20:10〜20:30 | 提出: GitHub URL の確認、README、動画の提出（提出方法は要確認）。20:30 が締め切り |

優先順位: 04 が動く（検出→修正→再テスト含む）> `/factory` 画面 > 01〜03 と 06 の通し > アプリの録音〜採点 > それ以外。

---

## 11. 確認できた事実 / 要確認

### 確認できた事実
- Kanjium `accents.txt`: 形式（タブ区切り 3 列、124,137 行、品詞付き・読み空の例外あり）、雨1/飴0/箸1/橋2/端0 などの値を実ファイルで確認。ライセンスは CC BY-SA 4.0、表示文言は README に記載。
- VOICEVOX ENGINE: README の API の流れと Docker の起動コマンド、AquesTalk 風記法のルール、`AccentPhrase.accent` が 1 以上かつ拍数以下、句頭の `'` はエラー、各句に `'` が 1 つ必要（engine のソースで確認）。
- pydomino: 本家は MIT・導入に CMake が必要。`pydomino-prebuilt`（PyPI）が Linux/Windows/macOS 向けの wheel とモデルを同梱。調査用の Linux 環境（Python 3.13）で導入と API の動作を確認（ダミー音声）。
- parselmouth: 0.4.7 が導入でき、wav 読み込み → 16kHz モノラル化 → pydomino への入力、F0 抽出が動くことを確認（合成音）。
- ボイスキャラクターの利用規約: 「VOICEVOX:キャラクター名」のクレジットが必須。
- Claude Code: プロジェクトのスキルは `.claude/skills/<name>/SKILL.md`。スキルフォルダへのシンボリックリンクが使える（公式ドキュメント）。`claude-agent-sdk` が PyPI にある。

### 要確認
1. VOICEVOX ENGINE の実機動作（`/accent_phrases` と `/synthesis` の応答、出力のサンプルレート、平板を「句末に `'`」で作った音が実際に平板に聞こえるか）。Docker がない環境で調べたため未検証。
2. Apple Silicon の Mac で VOICEVOX の Docker イメージが動くか。動かなければアプリ版を使う。
3. `pydomino-prebuilt` の macOS arm64 での導入と、実際の発話でのアラインメント精度。
4. `judge` の閾値（`drop_threshold_st` など）。実測で決める。判定が声質・マイクで揺れる可能性。
5. 使う VOICEVOX キャラクターの `speaker` ID（`GET /speakers` で確認）。
6. EDRDG 由来のデータに必要な表示文言、派生ファイルの CC BY-SA の扱い。
7. SKILL.md の `metadata` の独自キーの扱い、`.claude/skills` のシンボリックリンクが読まれるか（ドキュメント上は可）。
8. `claude-agent-sdk` / `claude -p` の認証（API キー or ログイン）、SDK でプロジェクトのスキルを読み込む設定。
9. ffmpeg が Shin さんの環境にあるか（なければフロントで WAV 化）。
10. 辞書の値の揺れ（秋・空きなど）。日本語教師の雄大さんの感覚で出題語を決める。
11. 外部公開の方法（Tunnel 等）と、ハッカソンの提出方法（フォームの場所）。
