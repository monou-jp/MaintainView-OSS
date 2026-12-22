"""デモ用サンプルデータ。`python manage.py seed` から実行します（既存データは削除されます）。"""
import datetime

from .auth import hash_password
from .models import (
    AppSetting, Client, LoginAttempt, LogTemplate, MaintenanceLog, Notice, Request, RequestMessage, SharedFile,
    Site, User, db,
)

DEMO_ADMIN = ('admin@example.com', 'admin123')
DEMO_CLIENT = ('client@example.com', 'client123')
DEMO_CLIENT2 = ('test@example.com', 'client123')


def seed_data():
    with db.atomic():
        _seed()


def _seed():
    # 既存データのクリア（外部キーを考慮した順序）
    LoginAttempt.delete().execute()
    RequestMessage.delete().execute()
    SharedFile.delete().execute()
    AppSetting.delete().execute()
    Request.delete().execute()
    Notice.delete().execute()
    MaintenanceLog.delete().execute()
    Site.delete().execute()
    User.delete().execute()
    Client.delete().execute()
    LogTemplate.delete().execute()

    # 管理者ユーザー
    User.create(email=DEMO_ADMIN[0], password_hash=hash_password(DEMO_ADMIN[1]), role="admin")
    
    # クライアント1 (既存のサンプル)
    c1 = Client.create(name="株式会社サンプル", display_name="サンプル株式会社", client_memo="いつもお世話になっております。")
    u1 = User.create(email=DEMO_CLIENT[0], password_hash=hash_password(DEMO_CLIENT[1]), role="client", client=c1)
    
    # クライアント2 (複数クライアントのデモ用)
    c2 = Client.create(name="合同会社テスト", display_name="テスト合同会社", client_memo="新規のお客様です。")
    User.create(email=DEMO_CLIENT2[0], password_hash=hash_password(DEMO_CLIENT2[1]), role="client", client=c2)

    today = datetime.date.today()
    
    # サイト1 (c1: 株式会社サンプル)
    s1 = Site.create(
        client=c1,
        name="サンプルコーポレートサイト",
        url="https://example.com",
        contract_type="月次保守",
        contract_start_date=today - datetime.timedelta(days=365),
        renewal_date=today + datetime.timedelta(days=30),
        domain_expire_date=today + datetime.timedelta(days=15), # アラート対象
        ssl_expire_date=today + datetime.timedelta(days=5),    # 警告対象
        client_note="メインサイトです。"
    )

    # サイト2 (c1: 株式会社サンプル - 複数サイト所有)
    s2 = Site.create(
        client=c1,
        name="サンプル採用特設サイト",
        url="https://recruit.example.com",
        contract_type="スポット",
        contract_start_date=today - datetime.timedelta(days=100),
        renewal_date=today + datetime.timedelta(days=265),
        domain_expire_date=today + datetime.timedelta(days=200),
        ssl_expire_date=today + datetime.timedelta(days=180),
        client_note="採用向けのLPです。"
    )

    # サイト3 (c2: 合同会社テスト)
    s3 = Site.create(
        client=c2,
        name="テストECサイト",
        url="https://shop.test-example.jp",
        contract_type="月次保守(高負荷)",
        contract_start_date=today - datetime.timedelta(days=30),
        renewal_date=today + datetime.timedelta(days=335),
        domain_expire_date=today + datetime.timedelta(days=300),
        ssl_expire_date=today - datetime.timedelta(days=1),    # 期限切れ
        client_note="ECサイトなのでダウンタイム厳禁。"
    )
    
    # ログ (s1)
    MaintenanceLog.create(
        site=s1,
        performed_at=today - datetime.timedelta(days=30),
        category="アップデート",
        summary="WordPress本体の更新",
        details="WordPress 6.4.1から6.4.2へ更新しました。",
        is_visible_to_client=True
    )
    MaintenanceLog.create(
        site=s1,
        performed_at=today,
        category="アップデート",
        summary="WordPressプラグインの更新",
        details="セキュリティ向上のため、以下のプラグインを更新しました。\n- Contact Form 7\n- Yoast SEO",
        is_visible_to_client=True
    )
    
    # ログ (s3)
    MaintenanceLog.create(
        site=s3,
        performed_at=today - datetime.timedelta(days=1),
        category="不具合対応",
        summary="決済エラーの調査",
        details="特定の決済手段でエラーが出る不具合を修正しました。",
        is_visible_to_client=True,
        is_important=True
    )
    
    # 注意事項 (s1)
    Notice.create(
        site=s1,
        title="年末年始のサポートについて",
        body="12/29〜1/4は休業とさせていただきます。",
        is_visible_to_client=True
    )

    # 注意事項 (s3)
    Notice.create(
        site=s3,
        title="サーバーメンテナンスのお知らせ",
        body="来週月曜日、深夜2:00〜4:00にサーバーメンテナンスを実施します。",
        is_visible_to_client=True
    )

    # ログテンプレート
    LogTemplate.create(
        name="定期プラグイン更新",
        category="アップデート",
        summary="WordPressプラグインの定期更新",
        details="以下のプラグインを最新版に更新しました。\n\n- \n- \n\n更新後、サイトの表示および主要機能の動作に問題がないことを確認しました。"
    )
    LogTemplate.create(
        name="脆弱性対応",
        category="セキュリティ",
        summary="緊急セキュリティパッチの適用",
        details="緊急の脆弱性が報告されたため、パッチを適用しました。"
    )

    # リクエスト (c1)
    r1 = Request.create(
        client=c1,
        site=s1,
        subject="画像が表示されません",
        body="トップページのメインビジュアルが一部表示されていないようです。確認をお願いします。",
        priority="high",
        status="in_progress",
        created_by=u1
    )
    RequestMessage.create(
        request=r1,
        author_user=u1,
        author_role="client",
        body="昨日までは表示されていました。"
    )

    print("サンプルデータを作成しました。")
    print(f"  管理者      : {DEMO_ADMIN[0]} / {DEMO_ADMIN[1]}")
    print(f"  クライアント: {DEMO_CLIENT[0]} / {DEMO_CLIENT[1]}")
