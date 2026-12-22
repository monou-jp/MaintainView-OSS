"""クライアント画面 (/client)。表示されるのはログインユーザーの所属クライアントのデータのみ。"""
import datetime

from bottle import Bottle, abort, jinja2_view, redirect, request

from . import settings
from .auth import (
    check_csrf_token, generate_csrf_token, get_current_user, hash_password, login_required, login_user,
    validate_password, verify_password,
)
from .models import MaintenanceLog, Notice, Request, RequestMessage, SharedFile, Site
from .reports import build_monthly_report
from .utils import (
    form_get, generate_file_token, get_alert_level, get_app_settings, get_display_labels, get_flash,
    get_month_range, get_prev_next_month, has_upload, normalize_month, save_uploaded_file, set_flash,
    validate_upload,
)

client_app = Bottle()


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
    }


def require_feature(key):
    if not get_app_settings().get(key):
        abort(404, "この機能は現在利用できません。")


def get_own_site(site_id):
    """自社のサイトのみ返す。他社のサイトなら 403。"""
    user = get_current_user()
    site = Site.get_or_none(Site.id == site_id)
    if site is None:
        abort(404, "サイトが見つかりません。")
    if site.client_id != user.client_id:
        abort(403, "このサイトにアクセスする権限がありません。")
    return site


def get_own_request(request_id):
    user = get_current_user()
    req = Request.get_or_none(Request.id == request_id)
    if req is None:
        abort(404, "依頼が見つかりません。")
    if req.client_id != user.client_id:
        abort(403, "この依頼にアクセスする権限がありません。")
    return req


def _active_notices(query):
    today = datetime.date.today()
    return query.where(
        (Notice.is_visible_to_client == True)  # noqa: E712
        & ((Notice.start_date.is_null()) | (Notice.start_date <= today))
        & ((Notice.end_date.is_null()) | (Notice.end_date >= today))
    ).order_by(Notice.created_at.desc())


@client_app.route('/')
@login_required(role='client')
@jinja2_view('client/dashboard.html')
def client_dashboard():
    client = get_current_user().client

    start_date, end_date = get_month_range()
    logs = MaintenanceLog.select().join(Site).where(
        (Site.client == client)
        & (MaintenanceLog.is_visible_to_client == True)  # noqa: E712
        & (MaintenanceLog.performed_at >= start_date)
        & (MaintenanceLog.performed_at <= end_date)
    ).order_by(MaintenanceLog.performed_at.desc())

    sites = list(Site.select().where((Site.client == client) & (Site.is_active == True)).order_by(Site.name))  # noqa: E712
    alerts = []
    for site in sites:
        domain_alert = get_alert_level(site.domain_expire_date)
        ssl_alert = get_alert_level(site.ssl_expire_date)
        if domain_alert in ('warning', 'danger') or ssl_alert in ('warning', 'danger'):
            alerts.append({'site': site, 'domain_alert': domain_alert, 'ssl_alert': ssl_alert})

    notices = _active_notices(Notice.select().join(Site).where(Site.client == client))
    open_requests = (Request.select().where((Request.client == client) & (Request.status != 'done'))
                     .order_by(Request.updated_at.desc()).limit(5))

    ctx = get_common_context('client_dashboard')
    ctx.update({'logs': logs, 'alerts': alerts, 'notices': notices, 'client': client, 'sites': sites,
                'open_requests': open_requests, 'month_label': f"{start_date.year}年{start_date.month}月"})
    return ctx


@client_app.route('/sites')
@login_required(role='client')
@jinja2_view('client/sites.html')
def client_sites():
    user = get_current_user()
    sites = Site.select().where((Site.client == user.client) & (Site.is_active == True)).order_by(Site.id.desc())  # noqa: E712
    ctx = get_common_context('client_sites')
    ctx.update({'sites': sites})
    return ctx


@client_app.route('/sites/<id:int>')
@login_required(role='client')
@jinja2_view('client/site_detail.html')
def client_site_detail(id):
    site = get_own_site(id)
    notices = _active_notices(Notice.select().where(Notice.site == site))
    files = SharedFile.select().where(
        (SharedFile.site == site)
        & (SharedFile.client_visible == True)  # noqa: E712
        & (SharedFile.is_deleted == False)  # noqa: E712
    ).order_by(SharedFile.id.desc()).limit(5)

    ctx = get_common_context('client_sites')
    ctx.update({'site': site, 'notices': notices, 'files': files, 'generate_file_token': generate_file_token})
    return ctx


@client_app.route('/sites/<id:int>/files')
@login_required(role='client')
@jinja2_view('client/site_files.html')
def client_site_files(id):
    require_feature('show_files')
    site = get_own_site(id)
    files = SharedFile.select().where(
        (SharedFile.site == site)
        & (SharedFile.client_visible == True)  # noqa: E712
        & (SharedFile.is_deleted == False)  # noqa: E712
    ).order_by(SharedFile.id.desc())

    ctx = get_common_context('client_sites')
    ctx.update({'site': site, 'files': files, 'generate_file_token': generate_file_token})
    return ctx


def _month_context(month):
    month = normalize_month(month)
    prev_month, next_month = get_prev_next_month(month)
    return month, {'selected_month': month, 'prev_month': prev_month, 'next_month': next_month}


@client_app.route('/sites/<id:int>/logs')
@login_required(role='client')
@jinja2_view('client/site_logs.html')
def client_site_logs(id):
    require_feature('show_maintenance_log')
    site = get_own_site(id)
    month, month_ctx = _month_context(request.query.get('month'))
    start_date, end_date = get_month_range(month)

    logs = MaintenanceLog.select().where(
        (MaintenanceLog.site == site)
        & (MaintenanceLog.is_visible_to_client == True)  # noqa: E712
        & (MaintenanceLog.performed_at >= start_date)
        & (MaintenanceLog.performed_at <= end_date)
    ).order_by(MaintenanceLog.performed_at.desc())

    ctx = get_common_context('client_sites')
    ctx.update({'site': site, 'logs': logs})
    ctx.update(month_ctx)
    return ctx


@client_app.route('/logs')
@login_required(role='client')
@jinja2_view('client/logs.html')
def client_all_logs():
    require_feature('show_maintenance_log')
    user = get_current_user()
    month, month_ctx = _month_context(request.query.get('month'))
    start_date, end_date = get_month_range(month)

    logs = MaintenanceLog.select().join(Site).where(
        (Site.client == user.client)
        & (MaintenanceLog.is_visible_to_client == True)  # noqa: E712
        & (MaintenanceLog.performed_at >= start_date)
        & (MaintenanceLog.performed_at <= end_date)
    ).order_by(MaintenanceLog.performed_at.desc())

    ctx = get_common_context('client_logs')
    ctx.update({'logs': logs})
    ctx.update(month_ctx)
    return ctx


@client_app.route('/reports/monthly')
@client_app.route('/reports/monthly/print')
@login_required(role='client')
@jinja2_view('client/report_monthly.html')
def client_report_monthly():
    require_feature('show_monthly_report')
    ctx = get_common_context('client_reports')
    ctx.update(build_monthly_report(get_current_user().client, request.query.get('month')))
    ctx.update({
        'is_print': request.path.endswith('/print'),
        'is_admin_view': False,
        'base_path': '/client/reports/monthly',
    })
    return ctx


@client_app.route('/requests')
@login_required(role='client')
@jinja2_view('client/requests_list.html')
def client_requests():
    require_feature('show_requests')
    user = get_current_user()
    ctx = get_common_context('client_requests')
    ctx.update({'requests': Request.select().where(Request.client == user.client).order_by(Request.updated_at.desc())})
    return ctx


@client_app.route('/requests/new', method=['GET', 'POST'])
@login_required(role='client')
@jinja2_view('client/requests_form.html')
def client_request_new():
    require_feature('show_requests')
    user = get_current_user()
    sites = Site.select().where((Site.client == user.client) & (Site.is_active == True))  # noqa: E712
    error = None
    values = {'site_id': request.query.get('site_id', '')}

    if request.method == 'POST':
        check_csrf_token()
        values = {
            'site_id': form_get('site_id'),
            'subject': form_get('subject'),
            'body': form_get('body'),
            'priority': form_get('priority') or 'normal',
        }
        site = None
        if values['site_id'] and values['site_id'] != 'all':
            site = get_own_site(int(values['site_id']) if values['site_id'].isdigit() else 0)
        upload = request.files.get('file')

        if not values['subject'] or not values['body']:
            error = "件名と内容を入力してください。"
        elif values['priority'] not in Request.PRIORITIES:
            error = "緊急度の指定が正しくありません。"
        elif has_upload(upload):
            error = validate_upload(upload)

        if not error:
            new_request = Request.create(
                client=user.client, site=site, subject=values['subject'][:255], body=values['body'],
                priority=values['priority'], created_by=user, status='new',
            )
            if has_upload(upload):
                save_uploaded_file(upload, user, request_obj=new_request)
            set_flash("送信しました。担当者からの返信をお待ちください。", "success")
            redirect(f'/client/requests/{new_request.id}')

    ctx = get_common_context('client_requests')
    ctx.update({'sites': sites, 'error': error, 'values': values})
    return ctx


@client_app.route('/requests/<id:int>', method=['GET', 'POST'])
@login_required(role='client')
@jinja2_view('client/requests_detail.html')
def client_request_detail(id):
    require_feature('show_requests')
    user = get_current_user()
    req = get_own_request(id)

    if request.method == 'POST':
        check_csrf_token()
        body = form_get('body')
        if not body:
            set_flash("メッセージを入力してください。", "danger")
            redirect(f'/client/requests/{id}')
        shared_file = None
        upload = request.files.get('file')
        if has_upload(upload):
            shared_file, error = save_uploaded_file(upload, user, request_obj=req)
            if error:
                set_flash(error, "danger")
                redirect(f'/client/requests/{id}')
        RequestMessage.create(request=req, author_user=user, author_role='client', body=body, shared_file=shared_file)
        if req.status == 'done':
            req.status = 'in_progress'  # 完了後の追加連絡は再オープン扱い
        req.save()
        set_flash("メッセージを送信しました。", "success")
        redirect(f'/client/requests/{id}')

    message_file_ids = RequestMessage.select(RequestMessage.shared_file).where(RequestMessage.shared_file.is_null(False))
    initial_files = SharedFile.select().where(
        (SharedFile.request == req)
        & (SharedFile.id.not_in(message_file_ids))
        & (SharedFile.is_deleted == False)  # noqa: E712
        & (SharedFile.client_visible == True)  # noqa: E712
    )

    ctx = get_common_context('client_requests')
    ctx.update({
        'request': req,
        'initial_files': initial_files,
        'generate_file_token': generate_file_token,
        'RequestMessage': RequestMessage,
    })
    return ctx


@client_app.route('/account', method=['GET', 'POST'])
@login_required(role='client')
@jinja2_view('client/account.html')
def client_account():
    """クライアントユーザー自身のパスワード変更。"""
    user = get_current_user()
    if request.method == 'POST':
        check_csrf_token()
        current_password = request.forms.getunicode('current_password', '')
        new_password = request.forms.getunicode('new_password', '')
        confirm = request.forms.getunicode('new_password_confirm', '')
        if not verify_password(current_password, user.password_hash):
            set_flash("現在のパスワードが正しくありません。", "danger")
        elif new_password != confirm:
            set_flash("新しいパスワードが一致しません。", "danger")
        elif validate_password(new_password):
            set_flash(validate_password(new_password), "danger")
        else:
            user.password_hash = hash_password(new_password)
            user.save()
            login_user(user)
            set_flash("パスワードを変更しました。", "success")
        redirect('/client/account')

    ctx = get_common_context('client_account')
    ctx.update({'password_min_length': settings.PASSWORD_MIN_LENGTH})
    return ctx
