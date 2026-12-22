# 開発に参加する

Issue・Pull Request を歓迎します。セキュリティ上の問題は [SECURITY.md](SECURITY.md) の方法で非公開で報告してください。

## 開発環境

```bash
git clone https://github.com/monou-jp/MaintainView-OSS.git
cd MaintainView-OSS
python -m venv .venv
source .venv/bin/activate        # Windows は .venv\Scripts\activate
pip install -r requirements-dev.txt

# サンプルデータを入れて起動（DEBUG で自動リロード）
python manage.py seed --yes
MAINTAINVIEW_DEBUG=true python index.py
```

## テスト

```bash
python -m pytest
python -m pytest --cov=maintainview   # カバレッジ
```

テストはメモリ上の SQLite を使うため、`data/` のデータには影響しません。

## コードの構成

| ファイル | 役割 |
| --- | --- |
| `maintainview/app.py` | アプリの組み立て、ログイン・初期セットアップ・ファイル配信、エラーページ |
| `maintainview/routes_admin.py` | 管理者画面 `/admin` |
| `maintainview/routes_client.py` | クライアント画面 `/client` |
| `maintainview/auth.py` | パスワード・セッション・CSRF・ログイン試行制限 |
| `maintainview/models.py` | データモデル |
| `maintainview/settings.py` | 設定の既定値と読み込み |

## 実装時のルール

- 状態を変更する処理は必ず POST にし、最初に `check_csrf_token()` を呼んでください。
- クライアント画面でレコードを取得するときは、`get_own_site()` / `get_own_request()` などで所属クライアントを必ず確認してください。
- テンプレートでは `|safe` を使わないでください（改行は `|nl2br`、URL の `href` は `|safe_url`）。
- 画面は `layout.html` を継承し、見出し・バッジ・空の状態などは `_macros.html` の部品（`ui.page_header` など）を使ってください。スタイルは `maintainview/static/app.css` に追加します。
- 新しいテーブルは `models.ALL_MODELS` に追加すると起動時に自動作成されます。既存テーブルへの列追加は、既存の利用者のためにマイグレーション手順を用意してください。
- 変更内容は `CHANGELOG.md` に追記してください。

## Pull Request

1. `main` からブランチを作成
2. テストを追加・更新し、`python -m pytest` が通ることを確認
3. 変更の目的と確認方法を記載して Pull Request を作成

## リリース手順（メンテナ向け）

1. `maintainview/__init__.py` の `__version__` と `CHANGELOG.md` を更新
2. ZIP ダウンロードのリンク（`docs/index.html` と `docs/deploy-cgi.md` の `archive/refs/tags/vX.Y.Z.zip`）を新しいバージョンに変更
3. `main` にプッシュし、GitHub Actions のテストが通ることを確認
4. `git tag -a vX.Y.Z -m "vX.Y.Z" && git push origin vX.Y.Z` でタグを作成し、GitHub でリリースを作成
