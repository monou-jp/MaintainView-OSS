# アップグレード手順

## v1.6.x から v1.7.0 へ

画面の作り直しのみで、データベースや設定の変更はありません。

1. `data/` をバックアップする
2. `index.py` / `manage.py` / `maintainview/` を新しいものに置き換える（`maintainview/static/` が増えています）
3. ブラウザで表示を確認する

URL の変更: クライアント・サイトの編集画面は `/admin/clients/<ID>/edit`・`/admin/sites/<ID>/edit` に移動しました
（`/admin/clients/<ID>`・`/admin/sites/<ID>` は詳細画面になりました）。

## v1.5.x から v1.6.0 へ

v1.6.0 ではセキュリティ修正のためにファイル配置と設定方法が変わりました。データベースはそのまま引き継げます。

### 1. バックアップを取る

`maintenance.db` と `data/uploads/` をコピーしておいてください。

### 2. ファイルを置き換える

v1.5 のファイルのうち、次のものは **削除** してください（`maintainview/` 配下に移動しました）。

```
auth.py  models.py  routes_admin.py  routes_client.py  seed.py  settings.py  utils.py
templates/  dev.flag
```

新しいファイル一式（`index.py`, `manage.py`, `maintainview/`, `.htaccess`, `data/.htaccess` など）をアップロードします。

### 3. データを移す（推奨）

v1.6 は既定で `data/maintenance.db` を使用しますが、プロジェクト直下に `maintenance.db` が残っている場合はそちらを使い続けます。
Web から直接ダウンロードされる危険を避けるため、`data/` に移動してください。

```bash
mv maintenance.db data/maintenance.db
```

アップロード済みファイル（`data/uploads/`）はそのまま使えます。

### 4. 設定を移す

`settings.py` を直接編集していた場合は、変更した項目を `local_settings.py` に書き写してください
（`local_settings.example.py` を参考にしてください）。

- `SECRET_KEY`: 空にしておけば安全な鍵が自動生成されます。v1.5 の既定値 `change_strong_strings` は**使用できなくなりました**（起動時にエラーになります）。
- `IS_CGI` / `dev.flag`: 不要になりました。CGI から実行されると自動で判定します。
- `DEFAULT_ADMIN_EMAIL` / `DEFAULT_ADMIN_PASSWORD`: 廃止しました。管理者がいない場合は初期セットアップ画面が表示されます。
- `index.py` の 1 行目（Python のパス）をサーバーに合わせて変更してください（[CGI 設置ガイド](deploy-cgi.md#3-indexpy-の-1-行目python-のパスを確認する)）。

### 5. 動作を確認する

- アップグレード後は、全員が一度ログアウトされます（セッション方式の変更のため）。
- 既存のパスワードはそのまま使えます。次回ログイン時に、より強いハッシュ形式へ自動で更新されます。
- `/data/maintenance.db` などに Web からアクセスできないことを確認してください（[確認方法](deploy-cgi.md#7-動作確認セキュリティ)）。

### 注意点

- 管理者の初期パスワードが `admin` のままだった場合は、すぐに変更してください。
- 新しく作成・変更するパスワードは 8 文字以上が必要です（既存のパスワードは変更するまでそのまま使えます）。
