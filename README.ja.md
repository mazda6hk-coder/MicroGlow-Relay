# MicroGlow Relay

**サードパーティのモデルを、Codex と Claude Code で使う。**

Windows 向けのローカル AI モデルゲートウェイです。Relay は `127.0.0.1:4141` で待ち受け、
Codex（OpenAI Responses）と Claude Code（Anthropic Messages）を、ひとつのローカル
エンドポイント経由でサードパーティのモデルにつなぎます。プロトコルは忠実に扱い、
リトライとチャネルの切り替えは裏側で処理します。

[![プラットフォーム](https://img.shields.io/badge/platform-Windows%20x64-4a5a68?style=flat-square)](#プラットフォームと要件)
[![ライセンス](https://img.shields.io/badge/license-Apache--2.0-4a5a68?style=flat-square)](LICENSE)
[![言語](https://img.shields.io/badge/interface-8%20languages-4a5a68?style=flat-square)](#インターフェース)
[![バージョン](https://img.shields.io/badge/version-1.6-4a5a68?style=flat-square)](CHANGELOG.md)

[![Stars](https://img.shields.io/github/stars/mazda6hk-coder/MicroGlow-Relay?style=flat-square&color=6a7f93)](https://github.com/mazda6hk-coder/MicroGlow-Relay/stargazers)
[![ダウンロード数](https://img.shields.io/github/downloads/mazda6hk-coder/MicroGlow-Relay/total?style=flat-square&color=6a7f93)](https://github.com/mazda6hk-coder/MicroGlow-Relay/releases)
[![最新リリース](https://img.shields.io/github/v/release/mazda6hk-coder/MicroGlow-Relay?style=flat-square&color=6a7f93)](https://github.com/mazda6hk-coder/MicroGlow-Relay/releases/latest)

[English](README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [Deutsch](README.de.md) · **日本語** · [ไทย](README.th.md) · [Español](README.es.md) · [한국어](README.ko.md)

<img src="docs/images/social-preview-1280x640.png" alt="MicroGlow Relay — サードパーティのモデルを Codex と Claude Code で使う" width="100%">

## Relay を選ぶ理由

**設定を意識させない接続。** スイッチひとつで Codex と Claude Code の設定を書き、
その前にバックアップを取り、外部からの変更を検知し、終了時にクライアントを元に戻します。
`~/.codex/config.toml` や `~/.claude/settings.json` を手で編集する必要はありません。

**揺らぎを吸収。** 応答が始まる前に、各チャネルをリトライします（最大 2 回、HTTP 500 は
最大 3 回）。失敗したチャネルは 60 秒クールダウンし、クライアントに何も送っていなければ、
残りのチャネルから重み付きで選び直します。開始済みのストリームは決して再生しません。

**Trip Token。** 車のトリップメーターのような、独立した 2 つの小計。それぞれに範囲
（全体 / Codex / Claude）があり、名前を付けられ、リセットは 10 秒間取り消せます。
リセット時は走行記録に自動で書き込まれます。総走行距離はリセットされません。

## 3 ステップで開始

1. **Relay をインストールして起動。** Windows のセットアップは
   `C:\Program Files\MicroGlow Relay` に導入され、管理者権限が必要です。ポータブル版は
   任意のフォルダから実行できます。
2. **プロバイダーとモデルを追加。** 「モデル」ページでベース URL と API キーを入力し、
   モデル名を追加します。プリセットのモデルはありません。
3. **クライアント接続を有効化。** 「クライアント / セットアップ」で Codex または
   Claude Code をオンにし、クライアントを再起動します。設定が書かれ、
   `http://127.0.0.1:4141` を向きます。

終了するときはトレイメニューから Relay を終了してください（ウィンドウを閉じるだけでは
終了しません）。終了時にクライアント設定が復元されます。

## 仕組み

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/how-it-works-dark.png">
  <img alt="Codex と Claude Code がローカルの Relay ゲートウェイに接続し、プロトコル変換のうえクラウド事業者・公式 API・ローカルモデルへ転送される" src="docs/images/how-it-works-light.png">
</picture>

**受信プロトコル**

| エンドポイント | 用途 |
|---|---|
| `POST /v1/responses` | OpenAI Responses（Codex が使用） |
| `POST /v1/messages` | Anthropic Messages（Claude Code が使用） |
| `POST /v1/messages/count_tokens` | ローカル推定。上流へは問い合わせません |
| `GET /v1/models` | 設定済みのモデル |
| `GET /health` | 稼働確認とバージョン。トークン不要 |

**上流プロトコル：** OpenAI Chat Completions、OpenAI Responses、Anthropic Messages。
DeepSeek、Zhipu、Moonshot、SiliconFlow、Ollama、OpenAI、Anthropic、独自の中継を
設定できます。

**重要なところは忠実に：** ストリーミング、ツール呼び出し（並列を含む）、思考／推論
ブロック、画像入力、プロンプトキャッシュの各フィールドを、上流の能力に応じて
そのまま渡すか変換します。`count_tokens` はローカル推定（JSON 文字数 / 4）で、
事業者のカウントではありません。

## Trip Token

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/trip-token-dark.png">
  <img alt="Trip Token A / B の 2 つの小計、全体・Codex・Claude の範囲、リセットされない総走行距離" src="docs/images/trip-token-light.png">
</picture>

- **A と B** は独立した 2 つの小計です。それぞれが自分の範囲（全体 / Codex / Claude）を
  保持し、範囲の切り替えは表示だけを変え、データは変えません。
- 計測はリセット後の最初のリクエストから始まります。リセットを押した瞬間ではありません。
  リクエストがないときは「まだ開始していません」と表示されます。
- **リセット**はその小計だけを消し、10 秒間取り消せます。リセット前がゼロでなければ、
  名前・範囲・開始／終了時刻・トークン・リクエスト数・モデル別内訳が走行記録に
  書き込まれます。
- **総走行距離はリセットされません。** インストール以来の累計で、A / B のリセットの
  影響を受けません。

スクリーンショットの数値はすべてデモデータです。

## プライバシーとセキュリティ

- **アカウント不要。** Relay はローカルで動作し、設定と使用データはこのマシンに残ります。
- **認証情報。** API キーとローカルアクセストークンは、Relay 自身の設定内で Windows
  DPAPI により暗号化されます。Codex と Claude Code が接続するため、ローカルトークンは
  各クライアントの設定ファイルに平文で書き込まれます（各クライアントの形式が文字列
  トークンを要求するためです）。
- **リクエストと応答の本文は保存しません。** ローカルの使用ログにはメタデータのみを
  記録します：時刻、プロバイダー、モデル、ステータス、所要時間、入出力とキャッシュの
  トークン数、チャネル番号、そして伏字化し 800 文字に切り詰めた上流エラーの抜粋です。
- **推論テキストは短期間キャッシュされます。** 最長 7 日、最大 2000 件。ツール呼び出し
  のマルチターン継続のためです。キャッシュされるのは推論テキストで、会話のその他の
  部分ではありません。
- **ローカルアクセス。** ゲートウェイは `127.0.0.1` のみにバインドし、`/health` を除く
  すべてのエンドポイントで `Authorization: Bearer <token>` を要求し、`Origin` ヘッダーを
  持つリクエストを拒否します。
- **匿名統計はオプトインで、既定はオフ。** 同意した場合、通常終了時に 1 日 1 回、
  集計バッチをアップロードします。含まれるのはプロバイダー／モデルごとの件数とトークン
  合計のみで、プロンプト、応答、エンドポイント URL、ファイル、キーは含みません。
  クライアントは IP フィールドも国コードも送信しません。ネットワーク接続は受信側に
  送信元アドレスを必然的に晒します。テレメトリーサーバーはそれを国の推定に一時的に
  使うだけで、生の IP を統計フィールドとして保存しません。
- **更新確認は既定でオン。** 起動直後に一度、その後は各暦日 1 回まで、GitHub の
  リリース API を確認し、失敗時はプロジェクトのウェブサイトにフォールバックします。
  更新リクエストにインストール ID、モデル設定、認証情報、会話内容、使用統計は含まれ
  ません。新しいバージョンは自動でダウンロードしチェックサムを検証しますが、インストール
  には必ずあなたの操作が必要です。更新確認は統計の同意とは独立しています。
- **インストーラーはコード署名されていません。** Windows が SmartScreen の警告を表示する
  場合があります。リリースに添付された SHA-256 を確認してください。

全文：[プライバシーポリシー](docs/PRIVACY-POLICY.md)、
[利用規約](docs/USER-AGREEMENT.md)。

## プラットフォームと要件

- **Windows x64。** インストーラーは 64 ビットで管理者権限が必要、インストール先は
  `C:\Program Files\MicroGlow Relay` です。Qt 6.11 を使用するため、Windows 10 以降が
  必要です。
- **8 つの UI 言語：** 简体中文、繁體中文、English、Deutsch、日本語、ไทย、Español、
  한국어。インストーラー自体は英語と簡体字中国語のみです。
- **8 種類のスキン：** 春・夏・秋・冬 × 昼夜。既定は春・昼です。
- **Linux（プレビュー）。** 各リリースで `.deb` と単体 ELF ビルドを公開しています。
  プレビュー版であり、Windows と同等の回帰テストは未完了で、API キーの保存には
  システムキーリング（Secret Service）のロック解除が必要です。このリポジトリの
  ソースコードは Windows アプリで、Linux ビルドは未公開の別ツリーから作られています。

## ソースからビルド

要件：Windows、Python 3.11 以降。

```powershell
python -m venv work\venv
work\venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-app.txt
work\venv\Scripts\python.exe runapp.py
```

スモークテスト、単体テスト、パッケージング：

```powershell
work\venv\Scripts\python.exe runapp.py --smoke-test --data-dir work\smoke-data
work\venv\Scripts\python.exe -m unittest discover -s tests -v
.\build-app.ps1
```

`build-app.ps1` は PyInstaller onefile でビルドし、ファイル名は `src/storage.py` の
`VERSION`（唯一のバージョンソース）から取ります。`build-installer.ps1` には Inno Setup 6
が必要です。

注意：`tests/test_ui3.py` には古いアサーションがあり、ビルド全体を止めることがあります。
これは既知の問題で、あなたの変更とは関係ありません。

## FAQ

**Relay はモデルや API キーを提供しますか？**
いいえ。ご自身のプロバイダーアカウントかローカルモデルを使います。

**アカウントやサブスクリプションは必要ですか？**
Relay 自体にアカウントはありません。設定したエンドポイントに接続するだけで、各サービスの
利用は各社の規約に従います。

**初回起動でモデルがないのはなぜ？**
プリセットがないためです。「モデル」ページでプロバイダーとモデルを 1 つ以上追加してください。

**リクエストが失敗するときは？**
ベース URL、API キー、残高、モデル名を確認してください。Claude Code 用の入口では、
ベース URL はホストのルート（`/v1` を付けない）です。

**データはどこにありますか？**
インストール版は `%LOCALAPPDATA%\MicroGlow Relay\data`。ソースから実行する場合は
プロジェクト内の `data` で、`--data-dir` で変更できます。

**Windows がインストーラーに警告を出すのはなぜ？**
まだコード署名していないためです。公開されたチェックサムを確認してください。

**Linux はサポートされますか？**
各リリースでプレビュー版の `.deb` と ELF ビルドを公開していますが、Windows と同じ
回帰水準には達しておらず、Secret Service キーリングのロック解除が必要です。ここで
公開しているのは Windows のソースで、Linux のソースツリーはまだこのリポジトリに
含まれていません。

## ロードマップ

いずれも計画であり、未リリースです。計画を機能と誤解されないよう、ここに記載します。

- モデルをまたぐセッション継続。
- Linux の回帰テストと、Linux ソースツリーの本リポジトリへの公開。
- インストーラーのコード署名。
- LGPL パッケージングの再確認（`THIRD_PARTY_NOTICES.md` 参照）。

## ライセンス、商標、アートワーク

- ソースコード：**Apache License 2.0** — [LICENSE](LICENSE)、[NOTICE](NOTICE)。
- 四季のイラスト、スキンのアートワーク、アイコン、広告画像：**CC BY-NC-ND 4.0**、
  コードとは別ライセンス — [ARTWORK-LICENSE.md](ARTWORK-LICENSE.md)。
- 名称とロゴはライセンス対象外 — [TRADEMARKS.md](TRADEMARKS.md)。
- サードパーティ製コンポーネント：[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

MicroGlow Relay は独立したプロジェクトで、OpenAI や Anthropic との提携、承認、後援関係は
ありません。「Codex」「Claude Code」はクライアント互換性の説明にのみ使用し、公式ロゴは
使用していません。

## 連絡先

- サポート：<support@microglow.com.cn>
- プライバシー：<privacy@microglow.com.cn>
- セキュリティ：<security@microglow.com.cn>（[SECURITY.md](SECURITY.md) 参照）
- ウェブサイト：<https://www.microglow.com.cn/relay>

[English](README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [Deutsch](README.de.md) · **日本語** · [ไทย](README.th.md) · [Español](README.es.md) · [한국어](README.ko.md)
