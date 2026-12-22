# セキュリティポリシー

## 脆弱性の報告

MaintainView-OSS でセキュリティ上の問題を発見した場合は、**公開の Issue には書かず**、次のいずれかの方法で非公開で報告してください。

1. GitHub の [Private vulnerability reporting](https://github.com/monou-jp/MaintainView-OSS/security/advisories/new)（推奨）
2. 開発元の問い合わせフォーム: https://monou.jp/contact

報告には次の内容を含めてください。

- 影響を受けるバージョン
- 再現手順（リクエスト例や画面操作）
- 想定される影響

受け付け後、内容を確認して修正に取り組みます。修正版の公開までは詳細を公開しないようお願いします。

## サポート対象のバージョン

| バージョン | サポート |
| --- | --- |
| 1.7.x | :white_check_mark: |
| 1.6.x | :white_check_mark: |
| < 1.6 | :x:（既知の脆弱性があります。1.6 以降へ更新してください） |

## セキュリティ機能（v1.6）

- テンプレートの自動エスケープによる XSS 対策
- 署名付き・有効期限付きの JSON セッション Cookie（HttpOnly / SameSite=Lax / HTTPS 時 Secure）
- すべての POST 操作での CSRF トークン検証
- パスワードの PBKDF2-SHA256（310,000 回）ハッシュ化、8 文字以上の必須化
- ログイン試行回数の制限
- クライアントごとのデータ分離（URL を直接入力しても他社のデータにはアクセス不可）
- 権限チェックと有効期限付き URL によるファイル配信
- データディレクトリへの Web からの直接アクセス遮断（`.htaccess`）

運用時の確認事項は [docs/install.md のチェックリスト](docs/install.md#運用前のセキュリティチェックリスト) を参照してください。
