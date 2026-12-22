# インストールガイド

MaintainView は Python 3.9 以上と SQLite があれば動作します。設置方法は 3 通りあります。

| 方法 | 用途 |
| --- | --- |
| [開発用サーバー](#1-ローカルで動かす開発用サーバー) | 手元での動作確認・開発 |
| [CGI](deploy-cgi.md) | レンタルサーバー（エックスサーバー、さくら、ロリポップ等） |
| [WSGI サーバー](#2-wsgi-サーバーで動かす) | VPS・クラウド（gunicorn + nginx など） |

---

## 1. ローカルで動かす（開発用サーバー）

```bash
git clone https://github.com/monou-jp/MaintainView-OSS.git
cd MaintainView-OSS
python -m venv .venv
source .venv/bin/activate        # Windows は .venv\Scripts\activate
pip install -r requirements.txt
python index.py
```

http://localhost:8080 を開き、初期セットアップ画面で最初の管理者を作成します。

- 待ち受けアドレス・ポートは `MAINTAINVIEW_HOST` / `MAINTAINVIEW_PORT` 環境変数、または
  `python manage.py runserver --host 0.0.0.0 --port 8000` で変更できます。
- 開発時は `MAINTAINVIEW_DEBUG=true` を設定すると、エラー時にトレースバックを表示し、コード変更時に自動で再起動します。

> 開発用サーバー（Bottle 組み込みサーバー）は本番運用向けではありません。公開する場合は CGI か WSGI サーバーを使用してください。

---

## 2. WSGI サーバーで動かす

`index.py` が WSGI アプリケーション `application` を公開しています。

```bash
pip install -r requirements.txt gunicorn
gunicorn --bind 127.0.0.1:8000 --workers 2 index:application
```

nginx をリバースプロキシにする例:

```nginx
server {
    listen 443 ssl;
    server_name portal.example.com;
    client_max_body_size 12m;   # MAX_UPLOAD_BYTES より少し大きく

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

リバースプロキシの背後で動かす場合は `local_settings.py` に次を設定してください
（ログイン試行制限が正しいクライアント IP で働き、HTTPS 判定が正しく行われます）。

```python
TRUST_PROXY_HEADERS = True
SESSION_COOKIE_SECURE = True
```

> `TRUST_PROXY_HEADERS = True` は、アプリに直接アクセスできない（プロキシ経由のみ）構成でのみ有効にしてください。

systemd で常駐させる例（`/etc/systemd/system/maintainview.service`）:

```ini
[Unit]
Description=MaintainView
After=network.target

[Service]
User=maintainview
WorkingDirectory=/opt/MaintainView-OSS
ExecStart=/opt/MaintainView-OSS/.venv/bin/gunicorn --bind 127.0.0.1:8000 --workers 2 index:application
Restart=always

[Install]
WantedBy=multi-user.target
```

---

## 初期セットアップ

管理者が 1 人も登録されていない状態でアクセスすると、`/setup` の初期セットアップ画面が表示されます。
ここで最初の管理者を作成してください（管理者が登録されると、この画面は使えなくなります）。

> 設置したら、第三者より先に必ずすぐにセットアップを完了してください。

SSH が使える場合は、コマンドラインからも作成できます。

```bash
python manage.py createadmin --email you@example.com
```

## 管理コマンド（manage.py）

| コマンド | 内容 |
| --- | --- |
| `python manage.py init` | データベースを作成（通常はアクセス時に自動作成されます） |
| `python manage.py createadmin` | 管理者を作成 |
| `python manage.py resetpassword EMAIL` | パスワードを再設定（ログイン制限も解除） |
| `python manage.py unlock EMAIL` | ログイン試行制限を解除 |
| `python manage.py seed` | サンプルデータを投入（**既存データはすべて削除**） |
| `python manage.py runserver` | 開発用サーバーを起動 |
| `python manage.py check` | 現在の設定を表示 |

## データの保存場所とバックアップ

既定ではプロジェクト直下の `data/` に保存されます。

| パス | 内容 |
| --- | --- |
| `data/maintenance.db` | データベース |
| `data/uploads/` | アップロードファイル |
| `data/secret_key` | 自動生成された署名鍵 |

バックアップは `data/` ディレクトリごとコピーしてください。保存先は `DATA_DIR` 設定で変更できます（[設定リファレンス](configuration.md)）。

## 運用前のセキュリティチェックリスト

- [ ] HTTPS でアクセスできるようにした（ログイン情報を平文で送らないため）
- [ ] 初期セットアップを完了し、管理者のパスワードを推測されにくいものにした
- [ ] `DEBUG` が `False` になっている（`python manage.py check` で確認）
- [ ] `data/` に Web から直接アクセスできない（例: `https://example.com/data/maintenance.db` が 404/403 になる）
- [ ] `data/secret_key` / `local_settings.py` を Git や公開場所に置いていない
- [ ] `data/` を定期的にバックアップしている
- [ ] サンプルデータ（`manage.py seed`）のアカウントが本番に残っていない
