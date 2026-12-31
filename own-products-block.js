/* 我司签约产品 · 航司专馆共用区块渲染
   数据源：my-products-data.js（window.MY_PRODUCTS）
   用法：<div id="ownProductsBlock" data-own-carrier="AA"></div> + <script src="own-products-block.js"></script> */
(function () {
  'use strict';
  var DATA = window.MY_PRODUCTS;
  var DATA_HND = window.OWN_ROUTES_HND;

  var LATAM = new Set(['EZE','GIG','GRU','SCL','MVD','ASU','BOG','GUA','LPB','VVI','PTY','MDE','GYE',
    'UIO','MGA','MAO','KIN','SJO','SJU','BZE','SAL','LIM','CLO','POS','STI','SAP','TGU','BAQ','BGI',
    'CUN','MEX','MBJ','POP','PUJ','SDQ','PVR','SJD']);

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function freqText(f) {
    if (f == null) return '—';
    return Array.isArray(f) ? (f[0] + '-' + f[1] + ' 班') : (f + ' 班');
  }
  function acTag(a) {
    if (!a) return '';
    const t = String(a).toUpperCase();
    if (t === 'N' || t === 'NB') return '<span class="opb-tag is-nb">窄体</span>';
    if (t === 'W') return '<span class="opb-tag is-wb">宽体</span>';
    /* 具体机型码只归类宽/窄，不显示机型 */
    const narrow = t.indexOf('A320') === 0 || t.indexOf('A321') === 0 || t.indexOf('B737') === 0;
    return narrow ? '<span class="opb-tag is-nb">窄体</span>' : '<span class="opb-tag is-wb">宽体</span>';
  }
  function daysText(d) {
    if (!d || !d.length) return '';
    var n = ['一','二','三','四','五','六','日'];
    return 'D' + d.map(function (x) { return n[x - 1]; }).join('');
  }
  function rangesText(rs) {
    if (!rs || !rs.length) return '';
    return rs.map(function (r) { return r[0] + '~' + r[1]; }).join(' / ');
  }
  function buildChains(p) {
    var out = [];
    (p.segments || []).forEach(function (sg) {
      out.push({ kind: 'seg', od: sg.from + '→' + sg.to, ranges: sg.ranges,
        freqs: sg.freqs, acs: sg.acs, days: sg.daysets, excluded: sg.excluded, interline: null,
        carrier: sg.carrier, officialDays: sg.days, scheduleSrc: sg.scheduleSrc });
    });
    (p.chains || []).forEach(function (c) {
      out.push({ kind: 'card', od: c.path.join('→'), ranges: c.ranges,
        freqs: [c.freq], acs: [c.ac], days: c.days ? [c.days] : [], excluded: [], interline: null,
        carrier: c.carrier, officialDays: c.days, scheduleSrc: c.scheduleSrc });
    });
    (p.interline || []).forEach(function (i) {
      out.push({ kind: 'inter', od: i.from + '→' + i.to, ranges: [], freqs: [], acs: [],
        days: [], excluded: [], interline: i.points, carrier: 'INTERLINE' });
    });
    return out;
  }

  function render(host, carrier) {
    if (!DATA) {
      host.innerHTML = '<p class="opb-empty">签约产品数据未载入。</p>';
      return;
    }
    var prods = DATA.products.filter(function (p) { return p.carrier === carrier; });
    if (!prods.length) {
      host.innerHTML = '<p class="opb-empty">暂无 ' + carrier + ' 签约产品数据。</p>';
      return;
    }
    var html = '';
    prods.forEach(function (p) {
      var chains = buildChains(p);
      html += '<article class="opb-hub">';
      html += '<h3 class="opb-hub-title"><span class="opb-od">HNL → ' + esc(p.head) + '</span>';
      html += '<span class="opb-period">' + esc(p.month) + ' · ' + esc(p.label) + '</span></h3>';

      (p.headSched || []).forEach(function (h) {
        var t = [];
        var rg = rangesText(h.ranges);
        if (rg) t.push('<span class="opb-meta">' + esc(rg) + '</span>');
        if (h.freq != null) t.push('<span class="opb-meta">周 ' + esc(freqText(h.freq)) + '</span>');
        t.push(acTag(h.ac));
        if (h.days) t.push('<span class="opb-meta">' + esc(daysText(h.days)) + '</span>');
        html += '<div class="opb-leg"><span class="opb-leg-tag">头程</span>' + t.join(' ') + '</div>';
      });

      chains.forEach(function (ch) {
        var t = ['<span class="opb-leg-od">' + esc(ch.od) + '</span>'];
        if (ch.kind === 'card') t.push('<span class="opb-tag is-card">卡班</span>');
        if (ch.kind === 'inter') t.push('<span class="opb-tag is-il">INTERLINE</span>');
        var rg2 = rangesText(ch.ranges);
        if (rg2) t.push('<span class="opb-meta">' + esc(rg2) + '</span>');
        var fq = (ch.freqs || []).filter(function (x) { return x != null; });
        if (fq.length) t.push('<span class="opb-meta">周 ' + esc(fq.map(freqText).join(' / ')) + '</span>');
        (ch.acs || []).forEach(function (a) { if (a) t.push(acTag(a)); });
        (ch.days || []).forEach(function (d) { if (d && d.length) t.push('<span class="opb-meta">' + esc(daysText(d)) + '</span>'); });
        if (ch.carrier === 'AA' && ch.officialDays && ch.officialDays.length) {
          t.push('<span class="opb-meta is-official" title="' + esc(ch.scheduleSrc || '') + '">官方 D' + esc(daysText(ch.officialDays)) + '</span>');
        } else if (ch.carrier === 'INTERLINE') {
          t.push('<span class="opb-meta is-il" title="' + esc(ch.scheduleSrc || '') + '">第三方接续 · 到美定舱</span>');
        }
        if (ch.excluded && ch.excluded.length) t.push('<span class="opb-tag is-alert">' + ch.excluded.join('、') + ' 无班</span>');
        html += '<div class="opb-leg">' + t.join(' ') + '</div>';
        if (ch.interline && ch.interline.length) {
          html += '<div class="opb-il">INTERLINE 接续点：' + ch.interline.map(function (x) {
            return '<code>' + esc(x) + '</code>';
          }).join(' ') + '</div>';
        }
      });

      var xf = p.transfers || [];
      if (xf.length) {
        var byHub = {};
        xf.forEach(function (t) { (byHub[t.hub] = byHub[t.hub] || []).push(t); });
        html += '<div class="opb-xf"><div class="opb-xf-title">接续站（共 ' + xf.length + ' 个）</div>';
        Object.keys(byHub).forEach(function (hub) {
          html += '<div class="opb-xf-sub">经 ' + esc(hub) + ' 接续</div><div class="opb-xf-items">';
          byHub[hub].forEach(function (t) {
            html += '<span class="opb-xf-item' + (LATAM.has(t.to) ? ' is-la' : '') + '">' +
              esc(t.to) + ' ' + esc(t.flight) + '</span>';
          });
          html += '</div>';
        });
        html += '</div>';
      }
      if (p.excluded && p.excluded.length) {
        html += '<div class="opb-excl">不去：' + p.excluded.join('、') + '</div>';
      }
      html += '</article>';
    });
    host.innerHTML = html;
  }

  /* AA 经 HND 中转链路（SHA→HND→HNL→DFW→各点） */
  function renderHndBlock(host) {
    if (!DATA_HND || !DATA_HND.routes || !DATA_HND.routes.length) {
      host.innerHTML = '<p class="opb-empty">暂无 AA 经 HND 中转产品数据。</p>';
      return;
    }
    var byHub = {};
    DATA_HND.routes.forEach(function (r) {
      var hub = r.path[r.path.length - 2];
      (byHub[hub] = byHub[hub] || []).push(r);
    });
    var html = '';
    Object.keys(byHub).forEach(function (hub) {
      var list = byHub[hub];
      html += '<article class="opb-hub">';
      html += '<h3 class="opb-hub-title"><span class="opb-od">SHA → HND → HNL → ' + esc(hub) + '</span>';
      html += '<span class="opb-period">经 HND 中转 · AA 一单到底（001）· ' + list.length + ' 条链路</span></h3>';
      html += '<div class="opb-leg"><span class="opb-leg-tag">头程</span>' +
        '<span class="opb-meta">FM815 SHA→HND（上海航空每日）→ AA HND→HNL 宽体（航班待补）→ HNL→' + esc(hub) + '</span></div>';
      list.forEach(function (r) {
        var t = ['<span class="opb-leg-od">' + esc(r.path.join('→')) + '</span>'];
        if (r.kind === 'card') t.push('<span class="opb-tag is-card">卡班</span>');
        if (r.legFreq != null) t.push('<span class="opb-meta">' + esc((Array.isArray(r.legFreq) ? (r.legFreq[0] + '-' + r.legFreq[1]) : r.legFreq) + '/W') + '</span>');
        if (r.legAc) t.push(acTag(r.legAc));
        var dl = (r.legDays || []).map(function (d) { return ['一','二','三','四','五','六','日'][d - 1]; }).join('');
        if (dl) t.push('<span class="opb-meta">D' + esc(dl) + '</span>');
        if (r.carrierType === 'AA自营' || (!r.carrierType && r.legDaysSrc)) {
          t.push('<span class="opb-meta is-official" title="' + esc(r.legDaysSrc || '') + '">官方班表已核</span>');
        } else if (r.carrierType === '第三方接续') {
          t.push('<span class="opb-meta is-il" title="' + esc(r.legDaysSrc || '') + '">第三方接续 · 到美定舱</span>');
        } else {
          t.push('<span class="opb-meta is-signed" title="该段未见于官方宽体时刻表（多为窄体支线），班期按我司签约产品计划">签约口径</span>');
        }
        html += '<div class="opb-leg">' + t.join(' ') + '</div>';
      });
      html += '</article>';
    });
    host.innerHTML = html;
  }

  function init() {
    document.querySelectorAll('[data-own-carrier]').forEach(function (host) {
      render(host, host.getAttribute('data-own-carrier'));
    });
    document.querySelectorAll('[data-own-hnd]').forEach(renderHndBlock);
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
  window.OwnProductsBlock = { render: render };
})();
