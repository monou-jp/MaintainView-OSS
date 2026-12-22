# 設定リファレンス

設定は次の順に読み込まれ、後のものが優先されます。

1. `maintainview/settings.py` の既定値（このファイルは編集しないでください）
2. プロジェクト直下の `local_settings.py`（`local_settings.example.py` をコピーして作成）
3. 環境変数 `MAINTAINVIEW_<設定名>`（例: `MAINTAINVIEW_DEBUG=true`）

`local_settings.py` の場所は環境変数 `MAINTAINVIEW_SETTINGS` で変更できます。

## 基本

| 設定名 | 既定値 | 説明 |
| --- | --- | --- |
| `SECRET_KEY` | `''`（自動生成） | セッションやファイル URL の署名鍵。空の場合は `DATA_DIR/secret_key` を自動生成して使用します。漏えいした場合は削除（再生成）してください。全員がログアウトされます |
| `DATA_DIR` | `<プロジェクト>/data` | データベース・アップロード・署名鍵の保存先 |
| `DB_PATH` | `DATA_DIR/maintenance.db` | SQLite ファイル。v1.5 以前の `maintenance.db` がプロジェクト直下にある場合はそちらを使用します |
| `UPLOAD_DIR` | `DATA_DIR/uploads` | アップロードファイルの保存先 |
| `DEBUG` | `False` | エラー時にトレースバックを表示し、開発サーバーで自動リロードします。**本番では False** |
| `READ_ONLY_MODE` | `False` | デモサイト用。ログイン以外の書き込みをすべて禁止します |
| `DEMO_INFO_URL` | `https://monou.jp` | 読み取り専用モードの案内帯に表示する「システム詳細」のリンク先。空文字で非表示 |
| `DEMO_ACCOUNTS` | サンプル | 読み取り専用モードのログイン画面に表示するアカウント |

## セキュリティ

| 設定名 | 既定値 | 説明 |
| --- | --- | --- |
| `SESSION_LIFETIME` | `604800`（7日） | ログイン状態の有効期間（秒） |
| `SESSION_COOKIE_SECURE` | `None` | Cookie の Secure 属性。`None` は HTTPS アクセス時に自動付与 |
| `PASSWORD_MIN_LENGTH` | `8` | パスワードの最小文字数 |
| `LOGIN_MAX_FAILURES` | `5` | 同一メールアドレスで連続失敗できる回数 |
| `LOGIN_MAX_FAILURES_PER_IP` | `20` | 同一 IP で失敗できる回数 |
| `LOGIN_WINDOW` | `900`（15分） | 上記の回数を数える期間（秒）。超えるとこの期間ログインできません |
| `TRUST_PROXY_HEADERS` | `False` | `X-Forwarded-For` / `X-Forwarded-Proto` を信頼する（リバースプロキシ配下のみ） |
| `FILE_TOKEN_MAX_AGE` | `43200`（12時間） | ファイルダウンロード URL の有効期間（秒） |

## 表示・業務

| 設定名 | 既定値 | 説明 |
| --- | --- | --- |
| `ALERT_THRESHOLD_WARNING` | `30` | 期限の何日前から「注意」表示にするか |
| `ALERT_THRESHOLD_DANGER` | `7` | 期限の何日前から「警告」表示にするか |
| `MAX_UPLOAD_BYTES` | `10485760`（10MB） | アップロードの最大サイズ |
| `ALLOWED_EXTENSIONS` | pdf, png, jpg, jpeg, gif, txt, csv, xlsx, docx, pptx, zip | アップロードを許可する拡張子 |
| `DEFAULT_LABELS` | — | 表示文言の既定値（画面の「システム設定」で上書きできます） |
| `DEFAULT_SETTINGS` | すべて表示 | クライアント画面の表示項目の既定値（画面の「システム設定」で上書きできます） |

`ALLOWED_EXTENSIONS` などのリスト・辞書型の設定は環境変数では変更できません。`local_settings.py` で設定してください。

## 画面から変更できる設定（システム設定）

管理画面の「システム設定」では次を変更できます。データベースに保存されます。

### クライアント画面の表示項目（ON/OFF）

契約情報 / 更新予定日 / ドメイン期限 / SSL期限 / 次回予定・注意事項 / 保守ログ / 月次レポート / 依頼機能 / 資料・ファイル / トップ画面カード

OFF にした機能は、クライアント画面のメニューから消えるだけでなく、URL を直接入力してもアクセスできなくなります（管理者は引き続き利用できます）。

### 表示文言（ラベル）

| 項目 | 既定値 |
| --- | --- |
| 保守ログ | 保守ログ |
| 作業報告 | 作業報告 |
| 次回予定 | 次回予定 |
| 注意事項 | 注意事項 |
| 契約情報 | 契約情報 |
| 更新予定日 | 更新予定日 |
| ドメイン期限 | ドメイン期限 |
| SSL期限 | 安全証明書の期限（SSL） |
| 月次レポート | 月次レポート |
| 依頼 | 依頼 |
| 資料・ファイル | 資料・ファイル |
| ステータス（新規） | 受付済み |
| ステータス（対応中） | 対応中 |
| ステータス（完了） | 完了 |

空欄にして保存すると既定値に戻ります。
