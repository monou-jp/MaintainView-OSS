/* MaintainView UI behaviors (依存なし) */
(function () {
    'use strict';

    // 確認ダイアログ: <form data-confirm="..."> / <button data-confirm="...">
    document.addEventListener('submit', function (e) {
        var form = e.target;
        var submitter = e.submitter;
        var message = (submitter && submitter.getAttribute('data-confirm')) || form.getAttribute('data-confirm');
        if (message && !window.confirm(message)) {
            e.preventDefault();
            return;
        }
        // 二重送信防止
        if (!e.defaultPrevented && form.method.toLowerCase() === 'post') {
            window.setTimeout(function () {
                form.querySelectorAll('button[type="submit"], button:not([type])').forEach(function (b) {
                    b.disabled = true;
                });
            }, 0);
        }
    });

    // 行クリックで遷移: <tr data-href="/path">（中のリンク・ボタン操作は除く）
    document.addEventListener('click', function (e) {
        var row = e.target.closest('tr[data-href]');
        if (!row || e.target.closest('a, button, input, select, textarea, label, form')) return;
        if (e.metaKey || e.ctrlKey) {
            window.open(row.getAttribute('data-href'), '_blank');
        } else {
            window.location.href = row.getAttribute('data-href');
        }
    });

    // 自動送信: <select data-autosubmit>
    document.querySelectorAll('[data-autosubmit]').forEach(function (el) {
        el.addEventListener('change', function () { el.form && el.form.submit(); });
    });

    // ログテンプレートの適用: <button data-template-category data-template-summary data-template-details>
    document.querySelectorAll('[data-apply-template]').forEach(function (btn) {
        btn.addEventListener('click', function () {
            var fields = { category: 'log_category', summary: 'log_summary', details: 'log_details' };
            var hasInput = Object.keys(fields).some(function (k) {
                var el = document.getElementById(fields[k]);
                return el && el.value.trim() !== '' && !el.hasAttribute('data-prefilled');
            });
            if (hasInput && !window.confirm('入力中の内容をテンプレートで置き換えますか？')) return;
            Object.keys(fields).forEach(function (k) {
                var el = document.getElementById(fields[k]);
                if (el) { el.value = btn.dataset[k] || ''; el.removeAttribute('data-prefilled'); }
            });
            var summary = document.getElementById('log_summary');
            if (summary) summary.focus();
        });
    });

    // 未保存の変更がある状態でページを離れる前に確認: <form data-unsaved-warning>
    document.querySelectorAll('form[data-unsaved-warning]').forEach(function (form) {
        var dirty = false;
        form.addEventListener('input', function () { dirty = true; });
        form.addEventListener('submit', function () { dirty = false; });
        window.addEventListener('beforeunload', function (e) {
            if (dirty) { e.preventDefault(); e.returnValue = ''; }
        });
    });

    // 成功メッセージは数秒後に自動で閉じる
    document.querySelectorAll('.flash-stack .alert-success').forEach(function (el) {
        window.setTimeout(function () {
            if (window.bootstrap && bootstrap.Alert) bootstrap.Alert.getOrCreateInstance(el).close();
        }, 5000);
    });

    // 印刷ボタン: <button data-print>
    document.querySelectorAll('[data-print]').forEach(function (btn) {
        btn.addEventListener('click', function () { window.print(); });
    });
})();
