"""管理者画面 (/admin)。"""
import datetime

from bottle import Bottle, abort, jinja2_view, redirect, request
from peewee import IntegrityError

from . import settings
from .auth import (
    check_csrf_token, find_user_by_email, generate_csrf_token, get_current_user, hash_password,
    login_required, login_user, validate_password, verify_password,
)
from .models import (
    AppSetting, Client, LogTemplate, MaintenanceLog, Notice, Request, RequestMessage, SharedFile, Site, User,
)
from .reports import build_monthly_report
from .utils import (
    FormError, days_until, form_bool, get_month_range, normalize_month, form_date, form_get, form_required, form_url, generate_file_token,
    get_alert_level, get_app_settings, get_display_labels, get_flash, has_upload, save_uploaded_file,
    set_flash,
)

admin_app = Bottle()


def get_common_context(active_page=None):
    return {
        'current_user': get_current_user(),
        'active_page': active_page,
        'csrf_token': generate_csrf_token(),
        'labels': get_display_labels(),
        'app_settings': get_app_settings(),
        'messages': get_flash(),
        'request': request,
        'read_only_mode': settings.READ_ONLY_MODE,
        'new_request_count': Request.select().where(Request.status == 'new').count(),
    }


def _flash_error_and_redirect(error, url):
    set_flash(str(error), "danger")
    redirect(url)

# ---------------------------------------------------------------------------
# ダッシュボード
# ---------------------------------------------------------------------------


@admin_app.route('/')
@login_required(role='admin')
@jinja2_view('admin/dashboard.html')
def admin_dashboard():
    alerts = []
    for site in Site.select().where(Site.is_active == True):  # noqa: E712
        domain_alert = get_alert_level(site.domain_expire_date)
        ssl_alert = get_alert_level(site.ssl_expire_date)
        if domain_alert in ('warning', 'danger') or ssl_alert in ('warning', 'danger'):
            days = [d for d in (days_until(site.domain_expire_date), days_until(site.ssl_expire_date)) if d is not None]
            alerts.append({
                'site': site,
                'domain_alert': domain_alert,
                'ssl_alert': ssl_alert,
                'priority': 1 if 'danger' in (domain_alert, ssl_alert) else 2,
                'days_to_expire': min(days) if days else 9999,
            })
    # 1. 警告(7日以内)を最優先, 2. 期限が近い順
    alerts.sort(key=lambda x: (x['priority'], x['days_to_expire']))

    recent_logs = (MaintenanceLog.select()
                   .order_by(MaintenanceLog.performed_at.desc(), MaintenanceLog.id.desc()).limit(8))
    open_requests = (Request.select().where(Request.status != 'done')
                     .order_by(Request.status == 'in_progress', Request.updated_at.desc()).limit(6))
    start_date, end_date = get_month_range()
    stats = {
        'clients': Client.select().where(Client.is_active == True).count(),  # noqa: E712
        'sites': Site.select().where(Site.is_active == True).count(),  # noqa: E712
        'month_logs': MaintenanceLog.select().where(
            (MaintenanceLog.performed_at >= start_date) & (MaintenanceLog.performed_at <= end_date)).count(),
        'open_requests': Request.select().where(Request.status != 'done').count(),
        'alerts': len(alerts),
    }

    ctx = get_common_context('admin_dashboard')
    ctx.update({'alerts': alerts, 'recent_logs': recent_logs, 'open_requests': open_requests, 'stats': stats})
    return ctx

# ---------------------------------------------------------------------------
# クライアント
# ---------------------------------------------------------------------------


@admin_app.route('/clients')
@login_required(role='admin')
@jinja2_view('admin/clients.html')
def admin_clients():
    q = request.query.getunicode('q', '').strip()
    query = Client.select()
    if q:
        query = query.where((Client.name.contains(q)) | (Client.display_name.contains(q)))
    ctx = get_common_context('admin_clients')
    ctx.update({'clients': query.order_by(Client.id.desc()), 'q': q})
    return ctx


def _apply_client_form(client):
    client.name = form_required('name', '管理名')
    client.display_name = form_get('display_name') or client.name
    client.client_memo = form_get('client_memo')
    client.internal_memo = form_get('internal_memo')
    client.is_active = form_bool('is_active')


@admin_app.route('/clients/new', method=['GET', 'POST'])
@login_required(role='admin')
@jinja2_view('admin/client_form.html')
def admin_client_new():
    if request.method == 'POST':
        check_csrf_token()
        client = Client()
        try:
            _apply_client_form(client)
        except FormError as e:
            _flash_error_and_redirect(e, '/admin/clients/new')
        client.save()
        set_flash("クライアントを登録しました。続けてサイトとログイン用ユーザーを登録してください。", "success")
        redirect(f'/admin/clients/{client.id}')

    ctx = get_common_context('admin_clients')
    ctx.update({'client': None})
    return ctx


@admin_app.route('/clients/<id:int>')
@login_required(role='admin')
@jinja2_view('admin/client_detail.html')
def admin_client_detail(id):
    client = Client.get_by_id(id)
    ctx = get_common_context('admin_clients')
    ctx.update({
        'client': client,
        'tab': 'overview',
        'sites': Site.select().where(Site.client == client).order_by(Site.is_active.desc(), Site.name),
        'users': User.select().where(User.client == client),
        'requests': Request.select().where(Request.client == client).order_by(Request.updated_at.desc()).limit(5),
    })
    return ctx


@admin_app.route('/clients/<id:int>/edit', method=['GET', 'POST'])
@login_required(role='admin')
@jinja2_view('admin/client_form.html')
def admin_client_edit(id):
    client = Client.get_by_id(id)
    if request.method == 'POST':
        check_csrf_token()
        try:
            _apply_client_form(client)
        except FormError as e:
            _flash_error_and_redirect(e, f'/admin/clients/{id}/edit')
        client.save()
        set_flash("クライアントを更新しました。", "success")
        redirect(f'/admin/clients/{id}')

    ctx = get_common_context('admin_clients')
    ctx.update({'client': client})
    return ctx


@admin_app.route('/clients/<id:int>/users', method=['GET', 'POST'])
@login_required(role='admin')
@jinja2_view('admin/client_users.html')
def admin_client_users(id):
    client = Client.get_by_id(id)
    if request.method == 'POST':
        check_csrf_token()
        action = form_get('action')
        user = User.get_or_none((User.id == form_get('user_id')) & (User.client == client))
        if user is None:
            abort(404, "ユーザーが見つかりません。")

        if action == 'update_status':
            user.is_active = form_bool('is_active')
            user.save()
            set_flash("ユーザー状態を更新しました。", "success")
        elif action == 'change_password':
            new_password = request.forms.getunicode('new_password', '')
            error = validate_password(new_password)
            if error:
                set_flash(error, "danger")
            else:
                user.password_hash = hash_password(new_password)
                user.save()
                set_flash("パスワードを変更しました。", "success")
        redirect(f'/admin/clients/{id}/users')

    ctx = get_common_context('admin_clients')
    ctx.update({'client': client, 'tab': 'users', 'users': User.select().where(User.client == client),
                'password_min_length': settings.PASSWORD_MIN_LENGTH})
    return ctx


def _create_user(role, client=None):
    """フォームからユーザーを作成する。エラー時は FormError。"""
    email = form_required('email', 'メールアドレス').lower()
    if '@' not in email:
        raise FormError("メールアドレスの形式が正しくありません。")
    password = request.forms.getunicode('password', '')
    error = validate_password(password)
    if error:
        raise FormError(error)
    if find_user_by_email(email):
        raise FormError("このメールアドレスは既に登録されています。")
    try:
        return User.create(email=email, password_hash=hash_password(password), role=role, client=client)
    except IntegrityError:
        raise FormError("このメールアドレスは既に登録されています。")


@admin_app.route('/clients/<id:int>/users/new', method='POST')
@login_required(role='admin')
def admin_client_user_new(id):
    check_csrf_token()
    client = Client.get_by_id(id)
    try:
        _create_user('client', client)
        set_flash("ユーザーを登録しました。", "success")
    except FormError as e:
        set_flash(str(e), "danger")
    redirect(f'/admin/clients/{id}/users')


@admin_app.route('/clients/<id:int>/report')
@login_required(role='admin')
def admin_client_report_redirect(id):
    redirect(f'/admin/reports/monthly/{id}')

# ---------------------------------------------------------------------------
# サイト
# ---------------------------------------------------------------------------


@admin_app.route('/sites')
@login_required(role='admin')
@jinja2_view('admin/sites.html')
def admin_sites():
    client_id = request.query.getunicode('client_id', '')
    q = request.query.getunicode('q', '').strip()
    query = Site.select()
    if client_id.isdigit():
        query = query.where(Site.client == int(client_id))
    if q:
        query = query.where(Site.name.contains(q))
    ctx = get_common_context('admin_sites')
    ctx.update({'sites': query.order_by(Site.id.desc()), 'clients': Client.select(),
                'selected_client_id': client_id, 'q': q})
    return ctx


def _apply_site_form(site):
    client_id = form_get('client_id')
    client = Client.get_or_none(Client.id == int(client_id)) if client_id.isdigit() else None
    if client is None:
        raise FormError("クライアントを選択してください。")
    site.client = client
    site.name = form_required('name', 'サイト名')
    site.url = form_url('url', 'URL')
    site.contract_type = form_get('contract_type')
    site.contract_start_date = form_date('contract_start_date', '契約開始日')
    site.contract_end_date = form_date('contract_end_date', '契約終了日')
    site.renewal_date = form_date('renewal_date', '更新予定日')
    site.domain_expire_date = form_date('domain_expire_date', 'ドメイン期限')
    site.ssl_expire_date = form_date('ssl_expire_date', 'SSL期限')
    site.client_note = form_get('client_note')
    site.internal_note = form_get('internal_note')
    site.is_active = form_bool('is_active')


@admin_app.route('/sites/new', method=['GET', 'POST'])
@login_required(role='admin')
@jinja2_view('admin/site_form.html')
def admin_site_new():
    if request.method == 'POST':
        check_csrf_token()
        site = Site()
        try:
            _apply_site_form(site)
        except FormError as e:
            _flash_error_and_redirect(e, '/admin/sites/new')
        site.save()
        set_flash("サイトを登録しました。", "success")
        redirect(f'/admin/sites/{site.id}')

    ctx = get_common_context('admin_sites')
    ctx.update({'site': None, 'clients': Client.select(),
                'preselected_client_id': request.query.getunicode('client_id', '')})
    return ctx


def _site_context(site, tab):
    ctx = get_common_context('admin_sites')
    ctx.update({
        'site': site,
        'tab': tab,
        'tab_counts': {
            'logs': MaintenanceLog.select().where(MaintenanceLog.site == site).count(),
            'notices': Notice.select().where(Notice.site == site).count(),
            'files': SharedFile.select().where(
                (SharedFile.site == site) & (SharedFile.is_deleted == False)).count(),  # noqa: E712
        },
    })
    return ctx


@admin_app.route('/sites/<id:int>')
@login_required(role='admin')
@jinja2_view('admin/site_detail.html')
def admin_site_detail(id):
    site = Site.get_by_id(id)
    ctx = _site_context(site, 'overview')
    today = datetime.date.today()
    ctx.update({
        'recent_logs': MaintenanceLog.select().where(MaintenanceLog.site == site)
        .order_by(MaintenanceLog.performed_at.desc(), MaintenanceLog.id.desc()).limit(5),
        'active_notices': Notice.select().where(
            (Notice.site == site)
            & ((Notice.start_date.is_null()) | (Notice.start_date <= today))
            & ((Notice.end_date.is_null()) | (Notice.end_date >= today))),
        'requests': Request.select().where(Request.site == site).order_by(Request.updated_at.desc()).limit(5),
    })
    return ctx


@admin_app.route('/sites/<id:int>/edit', method=['GET', 'POST'])
@login_required(role='admin')
@jinja2_view('admin/site_form.html')
def admin_site_edit(id):
    site = Site.get_by_id(id)
    if request.method == 'POST':
        check_csrf_token()
        try:
            _apply_site_form(site)
        except FormError as e:
            _flash_error_and_redirect(e, f'/admin/sites/{id}/edit')
        site.save()
        set_flash("サイトを更新しました。", "success")
        redirect(f'/admin/sites/{id}')

    ctx = get_common_context('admin_sites')
    ctx.update({'site': site, 'clients': Client.select()})
    return ctx

# ---------------------------------------------------------------------------
# 保守ログ
# ---------------------------------------------------------------------------


@admin_app.route('/sites/<id:int>/logs')
@login_required(role='admin')
@jinja2_view('admin/site_logs.html')
def admin_site_logs(id):
    site = Site.get_by_id(id)
    q = request.query.getunicode('q', '').strip()
    query = MaintenanceLog.select().where(MaintenanceLog.site == site)
    if q:
        query = query.where(MaintenanceLog.summary.contains(q) | MaintenanceLog.details.contains(q))
    ctx = _site_context(site, 'logs')
    ctx.update({'logs': query.order_by(MaintenanceLog.performed_at.desc(), MaintenanceLog.id.desc()), 'q': q})
    return ctx


def _apply_log_form(log):
    log.performed_at = form_date('performed_at', '実施日', required=True)
    log.category = form_required('category', 'カテゴリ')
    log.summary = form_required('summary', '概要')
    log.details = form_get('details')
    log.internal_note = form_get('internal_note')
    log.is_visible_to_client = form_bool('is_visible_to_client')
    log.is_important = form_bool('is_important')


def _log_form_context(site, log=None, prefill=None):
    ctx = get_common_context('admin_logs' if site is None else 'admin_sites')
    site_choices = []
    if site is None:
        site_choices = (Site.select(Site, Client).join(Client).where(Site.is_active == True)  # noqa: E712
                        .order_by(Client.display_name, Site.name))
    ctx.update({
        'site': site, 'log': log, 'prefill': prefill, 'site_choices': site_choices,
        'preselected_site_id': request.query.getunicode('site_id', ''),
        'templates': LogTemplate.select().where(LogTemplate.is_active == True).order_by(LogTemplate.name),  # noqa: E712
        'today_str': datetime.date.today().strftime('%Y-%m-%d'),
    })
    return ctx


@admin_app.route('/sites/<id:int>/logs/new', method=['GET', 'POST'])
@login_required(role='admin')
@jinja2_view('admin/log_form.html')
def admin_log_new(id):
    site = Site.get_by_id(id)
    if request.method == 'POST':
        check_csrf_token()
        log = MaintenanceLog(site=site, created_by=get_current_user())
        try:
            _apply_log_form(log)
        except FormError as e:
            _flash_error_and_redirect(e, f'/admin/sites/{id}/logs/new')
        related_id = form_get('related_request_id')
        if related_id.isdigit():
            log.related_request = Request.get_or_none(Request.id == int(related_id))
        log.save()
        set_flash("保守ログを登録しました。", "success")
        redirect(f'/admin/sites/{id}/logs')

    return _log_form_context(site)


@admin_app.route('/logs')
@login_required(role='admin')
@jinja2_view('admin/logs.html')
def admin_logs():
    """全サイト横断の保守ログ一覧。"""
    client_id = request.query.getunicode('client_id', '')
    month = request.query.getunicode('month', '')
    q = request.query.getunicode('q', '').strip()
    query = MaintenanceLog.select(MaintenanceLog, Site, Client).join(Site).join(Client)
    if client_id.isdigit():
        query = query.where(Site.client == int(client_id))
    if month:
        month = normalize_month(month)
        start_date, end_date = get_month_range(month)
        query = query.where((MaintenanceLog.performed_at >= start_date) & (MaintenanceLog.performed_at <= end_date))
    if q:
        query = query.where(MaintenanceLog.summary.contains(q) | MaintenanceLog.details.contains(q))
    ctx = get_common_context('admin_logs')
    ctx.update({
        'logs': query.order_by(MaintenanceLog.performed_at.desc(), MaintenanceLog.id.desc()).limit(200),
        'clients': Client.select().order_by(Client.display_name),
        'selected_client_id': client_id, 'month': month, 'q': q,
    })
    return ctx


@admin_app.route('/logs/new', method=['GET', 'POST'])
@login_required(role='admin')
@jinja2_view('admin/log_form.html')
def admin_log_new_any():
    """サイトを選んで保守ログを記録する（ダッシュボード等からのクイック登録）。"""
    if request.method == 'POST':
        check_csrf_token()
        site_id = form_get('site_id')
        site = Site.get_or_none(Site.id == int(site_id)) if site_id.isdigit() else None
        if site is None:
            _flash_error_and_redirect("対象サイトを選択してください。", '/admin/logs/new')
        log = MaintenanceLog(site=site, created_by=get_current_user())
        try:
            _apply_log_form(log)
        except FormError as e:
            _flash_error_and_redirect(e, '/admin/logs/new')
        log.save()
        set_flash(f"「{site.name}」に保守ログを登録しました。", "success")
        redirect(f'/admin/sites/{site.id}/logs')
    return _log_form_context(None)


@admin_app.route('/logs/<log_id:int>/edit', method=['GET', 'POST'])
@login_required(role='admin')
@jinja2_view('admin/log_form.html')
def admin_log_edit(log_id):
    log = MaintenanceLog.get_by_id(log_id)
    if request.method == 'POST':
        check_csrf_token()
        try:
            _apply_log_form(log)
        except FormError as e:
            _flash_error_and_redirect(e, f'/admin/logs/{log_id}/edit')
        log.save()
        set_flash("保守ログを更新しました。", "success")
        redirect(f'/admin/sites/{log.site_id}/logs')

    return _log_form_context(log.site, log=log)


@admin_app.route('/logs/<log_id:int>/delete', method='POST')
@login_required(role='admin')
def admin_log_delete(log_id):
    check_csrf_token()
    log = MaintenanceLog.get_by_id(log_id)
    site_id = log.site_id
    log.delete_instance()
    set_flash("保守ログを削除しました。", "success")
    redirect(f'/admin/sites/{site_id}/logs')

# ---------------------------------------------------------------------------
# ログテンプレート
# ---------------------------------------------------------------------------


@admin_app.route('/log_templates')
@login_required(role='admin')
@jinja2_view('admin/log_templates.html')
def admin_log_templates():
    ctx = get_common_context('admin_log_templates')
    ctx.update({'templates': LogTemplate.select().order_by(LogTemplate.id.desc())})
    return ctx


def _apply_template_form(template):
    template.name = form_required('name', 'テンプレート名')
    template.category = form_required('category', 'カテゴリ')
    template.summary = form_required('summary', '概要')
    template.details = form_get('details')
    template.is_active = form_bool('is_active')


@admin_app.route('/log_templates/new', method=['GET', 'POST'])
@login_required(role='admin')
@jinja2_view('admin/log_template_form.html')
def admin_log_template_new():
    if request.method == 'POST':
        check_csrf_token()
        template = LogTemplate()
        try:
            _apply_template_form(template)
        except FormError as e:
            _flash_error_and_redirect(e, '/admin/log_templates/new')
        template.save()
        set_flash("テンプレートを作成しました。", "success")
        redirect('/admin/log_templates')

    ctx = get_common_context('admin_log_templates')
    ctx.update({'template': None})
    return ctx


@admin_app.route('/log_templates/<id:int>', method=['GET', 'POST'])
@login_required(role='admin')
@jinja2_view('admin/log_template_form.html')
def admin_log_template_edit(id):
    template = LogTemplate.get_by_id(id)
    if request.method == 'POST':
        check_csrf_token()
        try:
            _apply_template_form(template)
        except FormError as e:
            _flash_error_and_redirect(e, f'/admin/log_templates/{id}')
        template.save()
        set_flash("テンプレートを更新しました。", "success")
        redirect('/admin/log_templates')

    ctx = get_common_context('admin_log_templates')
    ctx.update({'template': template})
    return ctx


@admin_app.route('/log_templates/<id:int>/delete', method='POST')
@login_required(role='admin')
def admin_log_template_delete(id):
    check_csrf_token()
    LogTemplate.get_by_id(id).delete_instance()
    set_flash("テンプレートを削除しました。", "success")
    redirect('/admin/log_templates')

# ---------------------------------------------------------------------------
# 月次レポート
# ---------------------------------------------------------------------------


@admin_app.route('/reports/monthly/<client_id:int>')
@admin_app.route('/reports/monthly/<client_id:int>/print')
@login_required(role='admin')
@jinja2_view('client/report_monthly.html')
def admin_report_monthly(client_id):
    client = Client.get_by_id(client_id)
    ctx = get_common_context('admin_clients')
    ctx.update(build_monthly_report(client, request.query.getunicode('month')))
    ctx.update({
        'is_print': request.path.endswith('/print'),
        'is_admin_view': True,
        'base_path': f'/admin/reports/monthly/{client_id}',
    })
    return ctx

# ---------------------------------------------------------------------------
# システム設定
# ---------------------------------------------------------------------------


def _save_setting(key, value):
    setting = AppSetting.get_or_none(AppSetting.key == key)
    if setting is None:
        AppSetting.create(key=key, value=value)
    elif setting.value != value:
        setting.value = value
        setting.save()


@admin_app.route('/settings', method=['GET', 'POST'])
@login_required(role='admin')
@jinja2_view('admin/settings.html')
def admin_settings():
    current = get_current_user()
    if request.method == 'POST':
        check_csrf_token()
        action = form_get('action')

        if action == 'change_password':
            current_password = request.forms.getunicode('current_password', '')
            new_password = request.forms.getunicode('new_password', '')
            confirm = request.forms.getunicode('new_password_confirm', '')
            if not verify_password(current_password, current.password_hash):
                set_flash("現在のパスワードが正しくありません。", "danger")
            elif new_password != confirm:
                set_flash("新しいパスワードが一致しません。", "danger")
            elif validate_password(new_password):
                set_flash(validate_password(new_password), "danger")
            else:
                current.password_hash = hash_password(new_password)
                current.save()
                login_user(current)  # 自分のセッションは維持し、他の端末のセッションは無効化
                set_flash("パスワードを変更しました。", "success")
            redirect('/admin/settings')

        if action == 'add_admin':
            try:
                _create_user('admin')
                set_flash("管理者を追加しました。", "success")
            except FormError as e:
                set_flash(str(e), "danger")
            redirect('/admin/settings')

        if action == 'toggle_admin':
            target = User.get_or_none((User.id == form_get('user_id')) & (User.role == 'admin'))
            if target is None:
                abort(404, "ユーザーが見つかりません。")
            if target.id == current.id:
                set_flash("自分自身を無効にすることはできません。", "danger")
            else:
                target.is_active = not target.is_active
                target.save()
                set_flash("管理者の状態を更新しました。", "success")
            redirect('/admin/settings')

        # 表示項目 ON/OFF
        for key in settings.DEFAULT_SETTINGS:
            _save_setting(key, 'true' if form_bool(key) else 'false')

        # ラベル（空欄なら既定値に戻す）
        for key in settings.DEFAULT_LABELS:
            val = form_get(key)
            if val:
                _save_setting(key, val[:100])
            else:
                AppSetting.delete().where(AppSetting.key == key).execute()

        set_flash("設定を保存しました。", "success")
        redirect('/admin/settings')

    ctx = get_common_context('admin_settings')
    ctx.update({
        'display_labels': get_display_labels(),
        'default_settings': settings.DEFAULT_SETTINGS,
        'default_labels': settings.DEFAULT_LABELS,
        'admins': User.select().where(User.role == 'admin').order_by(User.id),
        'password_min_length': settings.PASSWORD_MIN_LENGTH,
    })
    return ctx

# ---------------------------------------------------------------------------
# 次回予定・注意事項
# ---------------------------------------------------------------------------


@admin_app.route('/sites/<id:int>/notices')
@login_required(role='admin')
@jinja2_view('admin/site_notices.html')
def admin_site_notices(id):
    site = Site.get_by_id(id)
    ctx = _site_context(site, 'notices')
    ctx.update({'notices': Notice.select().where(Notice.site == site).order_by(Notice.created_at.desc()),
                'today': datetime.date.today()})
    return ctx


def _apply_notice_form(notice):
    notice.title = form_required('title', 'タイトル')
    notice.body = form_required('body', '本文')
    notice.start_date = form_date('start_date', '表示開始日')
    notice.end_date = form_date('end_date', '表示終了日')
    if notice.start_date and notice.end_date and notice.start_date > notice.end_date:
        raise FormError("表示終了日は表示開始日以降の日付にしてください。")
    notice.is_visible_to_client = form_bool('is_visible_to_client')


@admin_app.route('/sites/<id:int>/notices/new', method=['GET', 'POST'])
@login_required(role='admin')
@jinja2_view('admin/notice_form.html')
def admin_notice_new(id):
    site = Site.get_by_id(id)
    if request.method == 'POST':
        check_csrf_token()
        notice = Notice(site=site)
        try:
            _apply_notice_form(notice)
        except FormError as e:
            _flash_error_and_redirect(e, f'/admin/sites/{id}/notices/new')
        notice.save()
        set_flash("お知らせを登録しました。", "success")
        redirect(f'/admin/sites/{id}/notices')

    ctx = get_common_context('admin_sites')
    ctx.update({'site': site, 'notice': None})
    return ctx


@admin_app.route('/notices/<notice_id:int>/edit', method=['GET', 'POST'])
@login_required(role='admin')
@jinja2_view('admin/notice_form.html')
def admin_notice_edit(notice_id):
    notice = Notice.get_by_id(notice_id)
    if request.method == 'POST':
        check_csrf_token()
        try:
            _apply_notice_form(notice)
        except FormError as e:
            _flash_error_and_redirect(e, f'/admin/notices/{notice_id}/edit')
        notice.save()
        set_flash("お知らせを更新しました。", "success")
        redirect(f'/admin/sites/{notice.site_id}/notices')

    ctx = get_common_context('admin_sites')
    ctx.update({'site': notice.site, 'notice': notice})
    return ctx


@admin_app.route('/notices/<notice_id:int>/delete', method='POST')
@login_required(role='admin')
def admin_notice_delete(notice_id):
    check_csrf_token()
    notice = Notice.get_by_id(notice_id)
    site_id = notice.site_id
    notice.delete_instance()
    set_flash("お知らせを削除しました。", "success")
    redirect(f'/admin/sites/{site_id}/notices')

# ---------------------------------------------------------------------------
# 資料・ファイル
# ---------------------------------------------------------------------------


@admin_app.route('/sites/<id:int>/files', method=['GET', 'POST'])
@login_required(role='admin')
@jinja2_view('admin/site_files.html')
def admin_site_files(id):
    site = Site.get_by_id(id)
    if request.method == 'POST':
        check_csrf_token()
        upload = request.files.get('file')
        if not has_upload(upload):
            set_flash("ファイルを選択してください。", "danger")
        else:
            _, error = save_uploaded_file(
                upload, get_current_user(), site=site,
                title=form_get('title') or None,
                description=form_get('description'),
                category=form_get('category'),
                client_visible=form_bool('client_visible'),
            )
            if error:
                set_flash(error, "danger")
            else:
                set_flash("ファイルをアップロードしました。", "success")
        redirect(f'/admin/sites/{id}/files')

    show_deleted = request.query.get('show_deleted') == '1'
    query = SharedFile.select().where(SharedFile.site == site)
    if not show_deleted:
        query = query.where(SharedFile.is_deleted == False)  # noqa: E712

    ctx = _site_context(site, 'files')
    ctx.update({
        'files': query.order_by(SharedFile.id.desc()),
        'max_upload_mb': settings.MAX_UPLOAD_BYTES // 1024 // 1024,
        'allowed_extensions': ' '.join(sorted(settings.ALLOWED_EXTENSIONS)),
        'show_deleted': show_deleted,
        'generate_file_token': generate_file_token,
    })
    return ctx


def _file_back_url(f):
    if f.site_id:
        return f'/admin/sites/{f.site_id}/files'
    if f.request_id:
        return f'/admin/requests/{f.request_id}'
    return '/admin'


@admin_app.route('/files/<file_id:int>/edit', method=['POST'])
@login_required(role='admin')
def admin_file_edit(file_id):
    check_csrf_token()
    f = SharedFile.get_by_id(file_id)
    f.title = form_get('title') or f.original_filename
    f.description = form_get('description')
    f.category = form_get('category')
    f.client_visible = form_bool('client_visible')
    f.save()
    set_flash("ファイル情報を更新しました。", "success")
    redirect(_file_back_url(f))


@admin_app.route('/files/<file_id:int>/delete', method=['POST'])
@login_required(role='admin')
def admin_file_delete(file_id):
    check_csrf_token()
    f = SharedFile.get_by_id(file_id)
    f.is_deleted = True
    f.save()
    set_flash("ファイルを非表示にしました。", "success")
    redirect(_file_back_url(f))


@admin_app.route('/files/<file_id:int>/restore', method=['POST'])
@login_required(role='admin')
def admin_file_restore(file_id):
    check_csrf_token()
    f = SharedFile.get_by_id(file_id)
    f.is_deleted = False
    f.save()
    set_flash("ファイルを再表示しました。", "success")
    redirect(_file_back_url(f))

# ---------------------------------------------------------------------------
# 依頼
# ---------------------------------------------------------------------------


@admin_app.route('/requests')
@login_required(role='admin')
@jinja2_view('admin/requests_list.html')
def admin_requests():
    status = request.query.getunicode('status', '')
    client_id = request.query.getunicode('client_id', '')
    q = request.query.getunicode('q', '').strip()

    query = Request.select()
    if status in Request.STATUSES:
        query = query.where(Request.status == status)
    if client_id.isdigit():
        query = query.where(Request.client == int(client_id))
    if q:
        query = query.where((Request.subject.contains(q)) | (Request.body.contains(q)))

    ctx = get_common_context('admin_requests')
    ctx.update({
        'requests': query.order_by(Request.updated_at.desc()),
        'clients': Client.select(),
        'selected_status': status,
        'selected_client_id': client_id,
        'q': q,
    })
    return ctx


@admin_app.route('/requests/<id:int>', method=['GET', 'POST'])
@login_required(role='admin')
@jinja2_view('admin/requests_detail.html')
def admin_request_detail(id):
    req = Request.get_by_id(id)

    if request.method == 'POST':
        check_csrf_token()
        action = form_get('action')

        if action == 'update_status':
            status = form_get('status')
            if status not in Request.STATUSES:
                abort(400, "不正なステータスです。")
            req.status = status
            req.internal_note = form_get('internal_note')
            req.save()
            set_flash("状態を更新しました。", "success")
        elif action == 'add_message':
            body = form_get('body')
            if not body:
                set_flash("メッセージを入力してください。", "danger")
                redirect(f'/admin/requests/{id}')
            shared_file = None
            upload = request.files.get('file')
            if has_upload(upload):
                shared_file, error = save_uploaded_file(upload, get_current_user(), request_obj=req)
                if error:
                    set_flash(error, "danger")
                    redirect(f'/admin/requests/{id}')
            RequestMessage.create(
                request=req, author_user=get_current_user(), author_role='admin',
                body=body, shared_file=shared_file,
            )
            if req.status == 'new':
                req.status = 'in_progress'
            req.save()
            set_flash("返信を投稿しました。", "success")
        redirect(f'/admin/requests/{id}')

    message_file_ids = RequestMessage.select(RequestMessage.shared_file).where(RequestMessage.shared_file.is_null(False))
    initial_files = SharedFile.select().where(
        (SharedFile.request == req) & (SharedFile.id.not_in(message_file_ids))
    )

    ctx = get_common_context('admin_requests')
    ctx.update({
        'request': req,
        'initial_files': initial_files,
        'generate_file_token': generate_file_token,
        'RequestMessage': RequestMessage,
    })
    return ctx


@admin_app.route('/requests/<id:int>/create_log')
@login_required(role='admin')
@jinja2_view('admin/log_form.html')
def admin_request_to_log(id):
    req = Request.get_by_id(id)
    site = req.site or Site.select().where(Site.client == req.client).first()
    if site is None:
        set_flash("このクライアントにはサイトが登録されていないため、保守ログを作成できません。", "danger")
        redirect(f'/admin/requests/{id}')

    details = f"依頼内容:\n{req.body}\n\n---"
    messages = list(req.messages.order_by(RequestMessage.created_at))
    if messages:
        details += "\n対応経緯:\n"
        for msg in messages:
            role_name = "お客様" if msg.author_role == 'client' else "制作会社"
            body = msg.body if len(msg.body) <= 50 else msg.body[:50] + '...'
            details += f"[{msg.created_at.strftime('%m/%d')}] {role_name}: {body}\n"

    prefill = {
        'summary': f"【依頼対応】{req.subject}",
        'performed_at': datetime.date.today().strftime('%Y-%m-%d'),
        'category': 'その他',
        'details': details,
        'related_request': req,
    }
    return _log_form_context(site, prefill=prefill)
