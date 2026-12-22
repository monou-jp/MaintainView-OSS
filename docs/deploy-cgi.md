# CGI（レンタルサーバー）設置ガイド

エックスサーバー・さくらのレンタルサーバ・ロリポップなど、Python の CGI が使える共有サーバーに設置する手順です。

## 前提

- Python 3.9 以上が CGI で利用できること
- `.htaccess`（mod_rewrite）が使えること
- **ドメインまたはサブドメインの直下**に設置すること
  （例: `https://portal.example.com/`。`https://example.com/portal/` のようなサブディレクトリは非対応）
- HTTPS（無料 SSL など）を有効にしていること

## 1. ファイルをアップロードする

最新リリース（[v1.7.0 の ZIP](https://github.com/monou-jp/MaintainView-OSS/archive/refs/tags/v1.7.0.zip)／[リリース一覧](https://github.com/monou-jp/MaintainView-OSS/releases)）を展開し、
ドメインの公開ディレクトリ（例: `public_html/portal.example.com/`）にアップロードします。

```
public_html/portal.example.com/
├── .htaccess        ← 必須（隠しファイルなので転送漏れに注意）
├── index.py
├── manage.py
├── maintainview/
└── data/
    └── .htaccess    ← 必須
```

`docs/` と `tests/` はアップロードしなくても動作します。

## 2. 依存ライブラリをインストールする

### SSH が使える場合

```bash
cd ~/public_html/portal.example.com
python3 -m pip install -t lib -r requirements.txt
```

`lib/` にインストールしたライブラリは `index.py` が自動で読み込みます。
（`pip install --user -r requirements.txt` でも構いません。）

### SSH が使えない場合

手元の PC で同じ Python のメジャーバージョンを使って次を実行し、できた `lib/` フォルダをアップロードしてください。
依存ライブラリはすべて Pure Python なので OS が異なっても動作します。

```bash
pip install -t lib -r requirements.txt
```

## 3. index.py の 1 行目（Python のパス）を確認する

`index.py` の 1 行目は `#!/usr/bin/env python3` です。サーバーの Python のパスが異なる場合は書き換えてください。

| サーバー | 例 |
| --- | --- |
| エックスサーバー | `#!/usr/bin/python3` |
| ロリポップ | `#!/usr/local/bin/python3` |
| さくらのレンタルサーバ | `#!/usr/local/bin/python3` |

※ パスはプランや時期によって異なります。各サーバーのマニュアルで確認してください。

改行コードは **LF** にしてください（CRLF だと `500 Internal Server Error` になります）。

## 4. パーミッションを設定する

| 対象 | パーミッション |
| --- | --- |
| `index.py` | `755`（サーバーによっては `705` / `700`） |
| `data/` | `755`（Web サーバーから書き込める必要があります。`705` / `700` の場合もあります） |
| その他のファイル | `644`（`604`） |

## 5. 拡張子 .py が CGI として実行されない場合

`.cgi` のみ CGI として実行するサーバーでは、`index.py` を `index.cgi` という名前でコピーし、
`.htaccess` の `index.py` をすべて `index.cgi` に置き換えてください。

```apache
DirectoryIndex index.cgi
...
    RewriteCond %{REQUEST_URI} !^/index\.cgi(/|$)
    RewriteRule ^(.*)$ index.cgi/$1 [QSA,L]
...
<Files "index.cgi">
```

## 6. アクセスして初期設定する

1. `https://portal.example.com/` を開く
2. 初期セットアップ画面で管理者のメールアドレスとパスワードを登録する
3. 「システム設定」で表示項目やラベルを調整する
4. 「クライアント管理」からクライアントとログイン用ユーザーを、「サイト管理」からサイトを登録する

**初回アクセスで `data/` 以下にデータベースと署名鍵（`secret_key`）が自動作成されます。**

## 7. 動作確認（セキュリティ）

次の URL にアクセスし、**ファイルがダウンロードされないこと**（404 か 403 になること）を確認してください。

- `https://portal.example.com/data/maintenance.db`
- `https://portal.example.com/data/secret_key`
- `https://portal.example.com/local_settings.py`

ダウンロードできてしまう場合は `.htaccess` が効いていません。サーバーの設定（`.htaccess` の利用可否）を確認してください。

さらに安全にするには、データの保存先を公開ディレクトリの外に移します。`local_settings.example.py` を
`local_settings.py` にコピーし、次のように設定してください。

```python
DATA_DIR = '/home/アカウント名/maintainview-data'
```

## トラブルシューティング

| 症状 | 確認すること |
| --- | --- |
| 500 Internal Server Error | 1 行目の Python のパス / 改行コードが LF か / `index.py` の実行権限 / サーバーのエラーログ |
| `ModuleNotFoundError: No module named 'bottle'` | `lib/` にライブラリがあるか、CGI と同じ Python でインストールしたか |
| ページは出るがリンク先が 404 | `.htaccess` がアップロードされているか / mod_rewrite が有効か |
| ログインしてもすぐログイン画面に戻る | `https://` と `http://` が混在していないか（HTTPS に統一） |
| 「CSRF token missing or invalid」 | ページを再読み込みしてから再送信 / Cookie が無効になっていないか |
| `unable to open database file` | `data/` に Web サーバーの書き込み権限があるか |
| ファイルのアップロードに失敗する | サイズが 10MB 以下か / 許可された拡張子か（[設定リファレンス](configuration.md)） |

詳細なエラー内容を確認したい場合は、一時的に `local_settings.py` で `DEBUG = True` にすると画面にトレースバックが表示されます。
**確認後は必ず `False` に戻してください。**
