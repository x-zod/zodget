/* AA 官方宽体时刻表逐段查询
 *
 * 数据来自 aacargo.com 官方月度宽体时刻表 PDF（12 月 / 1 月），
 * 由 tools/parse_aa_widebody.py 逐行解析（含飞机图标代表的 DOW 周频次）。
 *
 * 与站内原有「86 对宽体 O-D 目录」的区别：
 *   - 原目录是硬编码的「五周活跃 / 两月全量」汇总口径；
 *   - 本表是官方 PDF 的逐段 DOW 班期，可按周频次、航段、月份查。
 */
(function () {
  'use strict';

  const DATA = {};

  const DOW_CN = ['一', '二', '三', '四', '五', '六', '日'];
  const DOW_FULL = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c];
    });
  }

  function dowText(days) {
    return (days || []).map(function (d) { return DOW_CN[d - 1]; }).join('');
  }

  function dowFull(days) {
    return (days || []).map(function (d) { return DOW_FULL[d - 1]; }).join('·');
  }

  function freqClass(n) {
    if (n >= 7) return 'is-daily';
    if (n >= 4) return 'is-high';
    if (n >= 2) return 'is-mid';
    return 'is-low';
  }

  function renderMonth(month, host) {
    const rows = DATA[month] && DATA[month].od ? DATA[month].od : [];
    const q = (host.getAttribute('data-aa-q') || '').trim().toUpperCase();
    const minPw = parseInt(host.getAttribute('data-aa-min') || '0', 10);

    let list = rows.filter(function (r) {
      if (r.pw < minPw) return false;
      if (!q) return true;
      return (r.od + ' ' + r.flights.join(' ') + ' ' + r.ac.join(' ')).toUpperCase().indexOf(q) >= 0;
    });
    list.sort(function (a, b) {
      if (b.pw !== a.pw) return b.pw - a.pw;
      return a.od.localeCompare(b.od);
    });

    const hist = {};
    rows.forEach(function (r) { hist[r.pw] = (hist[r.pw] || 0) + 1; });
    const histHtml = Object.keys(hist).sort(function (a, b) { return b - a; })
      .map(function (k) { return '<span class="aaob-hist">' + k + '班/周 <b>' + hist[k] + '</b></span>'; }).join('');

    let html = '<div class="aaob-summary">' +
      '<span>本月宽体 O-D <b>' + rows.length + '</b> 对</span>' +
      histHtml +
      '<span class="aaob-hint">D 列为该航段每周实际有班的日子（周一=一）</span>' +
      '</div>';

    html += '<div class="tscroll aaob-scroll"><table class="aaob-table"><thead><tr>' +
      '<th>O-D</th><th>周频次</th><th>DOW</th><th>机型</th><th>航班号</th>' +
      '</tr></thead><tbody>';
    list.forEach(function (r) {
      html += '<tr>' +
        '<td><code>' + esc(r.od) + '</code></td>' +
        '<td><span class="aaob-pw ' + freqClass(r.pw) + '">' + r.pw + '/W</span></td>' +
        '<td class="aaob-dow" title="' + esc(dowFull(r.days)) + '">D' + esc(dowText(r.days)) + '</td>' +
        '<td>' + esc(r.ac.join('/')) + '</td>' +
        '<td class="aaob-flt">' + esc(r.flights.join(' ')) + '</td>' +
        '</tr>';
    });
    html += '</tbody></table></div>';
    if (!list.length) html += '<p class="aaob-empty">没有符合条件的航段。</p>';
    return html;
  }

  let currentMonth = '2026-12';
  let currentQuery = '';

  function paint() {
    document.querySelectorAll('[data-aa-official]').forEach(function (host) {
      host.setAttribute('data-aa-month', currentMonth);
      host.setAttribute('data-aa-q', currentQuery);
      host.innerHTML = renderMonth(currentMonth, host);
    });
  }

  function init() {
    const hosts = document.querySelectorAll('[data-aa-official]');
    if (!hosts.length) return;

    const months = (hosts[0].getAttribute('data-aa-official') || '').split(',').filter(Boolean);
    let pending = months.length;

    months.forEach(function (m) {
      // 页面在 carriers/ 子目录下，站点根在上一级
      const base = document.querySelector('base[href]') ? '' : '../';
      fetch(base + 'data/aa/widebody-' + m + '.json')
        .then(function (r) {
          if (!r.ok) throw new Error('HTTP ' + r.status);
          return r.json();
        })
        .then(function (d) {
          DATA[m] = d;
        })
        .catch(function () {
          DATA[m] = { od: [] };
        })
        .then(function () {
          pending--;
          if (pending > 0) return;
          paint();

          const tabs = document.getElementById('aaobTabs');
          if (tabs) {
            tabs.addEventListener('click', function (e) {
              const b = e.target.closest('button[data-month]');
              if (!b) return;
              currentMonth = b.getAttribute('data-month');
              tabs.querySelectorAll('button').forEach(function (x) {
                x.setAttribute('aria-pressed', String(x === b));
              });
              paint();
            });
          }

          const q = document.getElementById('aaobQ');
          if (q) {
            q.addEventListener('input', function () {
              currentQuery = q.value;
              paint();
            });
          }
        });
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
