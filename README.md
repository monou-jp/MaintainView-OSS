# MaintainView-OSS

制作会社がクライアントに向けて、Webサイトの保守状況（作業ログ・ドメイン/SSL期限・次回予定・資料）を共有するための軽量ポータルです。

- 管理者（制作会社）は複数クライアント・複数サイトの保守情報を一元管理
- クライアントは自社サイトの情報だけを閲覧し、依頼（問い合わせ）を送信
- Python + SQLite のみで動作し、レンタルサーバーの CGI でも動きます

![クライアント画面](docs/asset/img/ss_client.png)

## 主な機能

| 機能 | 内容 |
| --- | --- |
| クライアント・サイト管理 | 契約種別・契約期間・更新予定日・ドメイン/SSL期限を管理。期限が近いサイトはダッシュボードで警告 |
| 保守ログ | 作業履歴の記録。クライアントへの公開/非公開、重要フラグ、テンプレートからの入力 |
| 月次レポート | クライアントごとの月次作業報告。印刷・PDF保存に対応 |
| 次回予定・注意事項 | 表示期間を指定したお知らせをサイトごとに掲載 |
| 依頼（メッセージ） | クライアントからの依頼をスレッド形式でやり取り。依頼から保守ログを作成可能 |
| 資料・ファイル共有 | サイトごとに資料を共有。権限チェック付き・有効期限付きURLで配信 |
| 表示カスタマイズ | ポータル名、クライアント画面の項目ON/OFF、表示文言（ラベル）の変更 |
| スマートフォン対応 | 管理者・クライアントともにスマホから利用可能 |
| アカウント管理 | 複数管理者、クライアントごとの複数ユーザー、各自のパスワード変更 |

## 動作要件

- Python 3.9 以上（3.11 以上推奨）
- 依存ライブラリ: [Bottle](https://bottlepy.org/) / [Peewee](https://docs.peewee-orm.com/) / [Jinja2](https://jinja.palletsprojects.com/) / [itsdangerous](https://itsdangerous.palletsprojects.com/)
- データベース: SQLite（Python 標準）

## クイックスタート（ローカルで試す）

```bash
git clone https://github.com/monou-jp/MaintainView-OSS.git
cd MaintainView-OSS

python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate

pip install -r requirements.txt
python index.py
```

ブラウザで http://localhost:8080 を開くと **初期セットアップ画面** が表示されます。
管理者のメールアドレスとパスワード（8文字以上）を登録すると利用を開始できます。

### サンプルデータで試す

デモ用のクライアント・サイト・ログを投入できます（**既存データはすべて削除されます**）。

```bash
python manage.py seed
python index.py
```

| 種別 | メールアドレス | パスワード |
| --- | --- | --- |
| 管理者 | admin@example.com | admin123 |
| クライアント | client@example.com | client123 |

## 本番環境への設置

| 環境 | ドキュメント |
| --- | --- |
| レンタルサーバー（CGI: エックスサーバー、さくら、ロリポップ等） | [docs/deploy-cgi.md](docs/deploy-cgi.md) |
| VPS / クラウド（gunicorn + nginx 等の WSGI） | [docs/install.md](docs/install.md#wsgi-サーバーで動かす) |

設置後は必ず [セキュリティチェックリスト](docs/install.md#運用前のセキュリティチェックリスト) を確認してください。

## ドキュメント

- [インストールガイド](docs/install.md)
- [CGI（レンタルサーバー）設置ガイド](docs/deploy-cgi.md)
- [設定リファレンス](docs/configuration.md)
- [使い方ガイド](docs/usage.md)
- [アップグレード手順（v1.5 以前から）](docs/upgrade.md)
- [変更履歴](CHANGELOG.md)
- [セキュリティポリシー](SECURITY.md)
- [開発に参加する](CONTRIBUTING.md)

## ディレクトリ構成

```
MaintainView-OSS/
├── index.py                  # エントリーポイント（CGI / 開発サーバー / WSGI）
├── manage.py                 # 管理コマンド（管理者作成・パスワード再設定・サンプルデータ等）
├── local_settings.example.py # 設定サンプル（local_settings.py にコピーして使用）
├── .htaccess                 # Apache / LiteSpeed（CGI 設置）用
├── maintainview/             # アプリケーション本体
│   ├── app.py                #   ルーティングの組み立て・ログイン・ファイル配信
│   ├── routes_admin.py       #   管理者画面 (/admin)
│   ├── routes_client.py      #   クライアント画面 (/client)
│   ├── auth.py               #   認証・セッション・CSRF
│   ├── models.py             #   データモデル（Peewee）
│   ├── reports.py            #   月次レポート集計
│   ├── settings.py           #   設定の既定値と読み込み
│   ├── utils.py              #   共通処理
│   ├── seed.py               #   サンプルデータ
│   ├── static/               #   CSS / JavaScript
│   └── templates/            #   画面テンプレート（Jinja2）
├── data/                     # 実行時データ（DB・アップロード・秘密鍵）※Git 管理外
├── docs/                     # ドキュメント・紹介ページ
└── tests/                    # テスト（pytest）
```

## 開発

```bash
pip install -r requirements-dev.txt
python -m pytest
```

詳しくは [CONTRIBUTING.md](CONTRIBUTING.md) を参照してください。

## 既知の制限

- ドメイン（またはサブドメイン）の直下への設置が前提です。`https://example.com/portal/` のようなサブディレクトリには設置できません。
- メール通知機能はありません。
- ドメイン・SSL期限は手入力です（自動取得・監視機能はありません）。

## ライセンス

[GNU Affero General Public License v3.0](LICENSE)

改変したものをネットワーク経由で利用者に提供する場合は、AGPL-3.0 に従いソースコードを公開する必要があります。

## 開発元

[門王 (MONOU)](https://monou.jp) — 導入支援・カスタマイズのご相談も承っています。
