# Auto Report Creator

[![CI](https://github.com/k-horikawa-dale/auto-report-creator/actions/workflows/ci.yml/badge.svg)](https://github.com/k-horikawa-dale/auto-report-creator/actions/workflows/ci.yml)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

[English](README.md) · **[日本語](README.ja.md)**

チャット履歴を、人が実際に読むレポートに変換します。

ChatGPT や Claude の会話、Slack のログ、話者ラベル付きのテキストを渡すと、エグゼクティブ
サマリー、技術レポート、議事録、変更履歴、FAQ、短いダイジェストを Markdown / HTML / JSON で
生成します。

```bash
python3 skills/auto-report-creator/scripts/generate_report.py chat.md
```

依存ライブラリなし。API キー不要。ネットワーク通信なし。Python 3.9 以上だけで動きます。

## なぜ作ったか

長い AI との会話には、意思決定に至った理由が詰まっています。しかしタブを閉じた瞬間に、その
文脈は失われます。モデルに「この会話を要約して」と頼むと、流暢な文章は返ってきますが、肝心の
制約条件が静かに欠落することがあり、しかもどこが原文でどこが生成かを判別できません。

このツールは意図的に**抽出型**です。レポート中のすべての文は原文からのコピーで、
`^[message N]` の引用付きです。言い換えも創作もしません。セクションが空なら、その会話に本当に
該当する内容がなかったということで、それ自体が有用な情報です。

## 出力例

入力:

```markdown
**ユーザー:** 現行の決済基盤が Stripe の旧 API に依存していて、月次のバッチ処理が失敗します。

**アシスタント:** 旧 API の Charges は非推奨で、PaymentIntents への移行が必要です。方針として
は、新規決済から PaymentIntents に切り替え、既存データは読み取り専用で維持する二重運用で
進めます。
```

出力:

```markdown
## 決定事項
- 方針としては、新規決済からPaymentIntentsに切り替え、既存データは読み取り専用で維持する
  二重運用で進めます。 ^[メッセージ 2]

## アクションアイテム
| # | アクションアイテム | 担当 | 状態 |
| --- | --- | --- | --- |
| 1 | 冪等キーをリクエストごとに発行してください。 | アシスタント | 未着手 |

## 未解決の論点
- まだ未定なのは、レート制限に達した場合のリトライ間隔です。 ^[メッセージ 6]
```

言語は自動判定され、見出し・表のカラム名・ステータス表記まで日本語に切り替わります。

## インストール

```bash
git clone https://github.com/k-horikawa-dale/auto-report-creator.git
cd auto-report-creator
python3 skills/auto-report-creator/scripts/generate_report.py skills/auto-report-creator/assets/samples/ja-payment-migration.md
```

Codex のスキルとして使う場合は、スキルフォルダをコピーするだけで自動的に認識されます。

```bash
cp -r skills/auto-report-creator ~/.codex/skills/
```

あとは「このチャットをレポートにして」と頼むだけです。

## 使い方

```bash
# ファイルから
generate_report.py chat.md

# クリップボードから
pbpaste | generate_report.py -

# 技術レポートを HTML で出力
generate_report.py export.json --template technical --format html --out report.html

# 複数形式を同時に出力
generate_report.py chat.txt --format markdown,json --out-dir reports/
```

### テンプレート

| テンプレート | 用途 | 主なセクション |
| --- | --- | --- |
| `executive` | 会話に参加していない人向けの要約 | 要点、ハイライト、トピック、決定事項 |
| `technical` | エンジニア向けの引き継ぎ | 問題、解決策、コマンド、エラー、コード |
| `meeting` | 議事録 | 議論の流れ、決定事項、アクション表 |
| `changelog` | リリースノート | 変更点、解決済み事項、関連ファイル |
| `faq` | サポート・オンボーディング資料 | 質疑応答のペア |
| `digest` | Slack やメールへの貼り付け用 | タイトル、要約、3 つの箇条書き |

### 主なオプション

| フラグ | 効果 |
| --- | --- |
| `-t, --template` | レポート形式（既定は `executive`） |
| `-f, --format` | `markdown` / `html` / `json`、カンマ区切りで複数指定可 |
| `-o, --out` / `--out-dir` | ファイルまたはディレクトリに出力 |
| `--front-matter` | 静的サイト向けに YAML front matter を付与 |
| `--lang en\|ja` | 出力言語を固定（既定は自動判定） |
| `--stats-only` | 会話統計を JSON で出力 |
| `--no-redact` | 機密情報のマスキングを無効化 |

## 対応する入力形式

拡張子ではなく内容から形式を判定します。

- ChatGPT の `conversations.json`（編集による分岐ツリーにも対応）
- Claude のエクスポート（`chat_messages`）
- 一般的な JSON（`[{role, content}]` または `{"messages": [...]}`）
- JSONL（1 行 1 メッセージ）
- 話者ラベル付きテキスト（`User:`、`**Assistant:**`、`## ChatGPT`、`[10:31] alice:`、`ユーザー:`）

コードブロック内は解析対象外なので、スニペット中の `python: 3.11` が話者と誤認されることは
ありません。

## 機密情報は出力に残りません

マスキングは解析の**前**に実行されるため、デバッグ中に貼り付けた API キーが共有用レポートに
漏れることはありません。対象は OpenAI / Anthropic / GitHub / Slack / Google / AWS / Stripe の
各種キー、JWT、秘密鍵ブロック、認証情報付きデータベース URL、`api_key = "..."` 形式の代入、
メールアドレス、グローバル IP、電話番号、クレジットカード番号です。

誤検知にも配慮しており、カード番号は Luhn チェックを通過したもののみ、`127.0.0.1` や
`example.com` は除外、長い注文 ID はそのまま残ります。

## LLM と組み合わせる

抽出型は追跡可能性を保証しますが、滑らかな文章は書けません。読み物として仕上げたい場合は、
構造化データを根拠として渡してください。

```bash
generate_report.py chat.md --format json --out facts.json
```

`facts.json` の事実・引用・数値をすべて維持したうえで執筆するようモデルに指示します。
パイプラインが事実を、モデルが文体を担当する形です。

## 開発

```bash
python3 -m unittest discover -s skills/auto-report-creator/tests -v
```

パース、マスキング、解析、レンダリング、CLI を 104 件のテストで検証しています。そのうち 1 件は
「レポート中の全文が原文に逐語的に存在すること」を検証しており、抽出型の保証はドキュメント上の
約束ではなくテストで担保されています。

`tests/test_real_transcripts.py` には、実際の作業セッションから採取した回帰テストが入っています。
実データで動かしたところ、手がかり表現が `としましょう` のような教科書的な形に偏っていて、実際に
使われる `そちらに切り替えます`、`ORM は使わないことにしました` といった言い回しを取りこぼして
いました。その履歴では人間なら 4 件拾う決定事項を 1 件しか検出できておらず、表現を実データに
合わせた結果 4 件に改善しています（中立的な文への誤検出は増えていません）。

手元の履歴で明らかな抽出漏れが出た場合、その文自体が最も価値のある貢献になります。

## ライセンス

MIT
