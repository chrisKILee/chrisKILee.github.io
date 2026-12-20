// data.json(공식 운임, 클라우드 갱신) + agency.json(판매처, 로컬 PC 갱신)을 읽어 달력을 그린다.
(function () {
  "use strict";
  var OFFICIAL_URL = "https://www.camellia-line.co.jp/rs/";
  var WD = "일월화수목금토";
  var cal = document.getElementById("cal");

  function get(url) {
    return fetch(url + "?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .catch(function () { return null; });
  }
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function won(n) { return n.toLocaleString("ko-KR"); }
  function median(arr) {
    if (!arr.length) return null;
    var s = arr.slice().sort(function (a, b) { return a - b; }), m = Math.floor(s.length / 2);
    return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
  }
  function wd(iso) { return WD[new Date(iso + "T00:00:00").getDay()]; }
  function md(iso) { return iso.slice(5).replace("-", "/") + "(" + wd(iso) + ")"; }

  // 날짜별 판매처 정보: {min, url, soldout}
  function agencyByDate(ag) {
    var out = {};
    if (!ag) return out;
    Object.keys(ag.products || {}).forEach(function (idx) {
      var p = ag.products[idx];
      Object.keys(p.dates).forEach(function (d) {
        var v = p.dates[d], cur = out[d] || { min: null, url: p.url, soldout: true };
        v.options.forEach(function (o) {
          if (!o.round || o.soldout) return;
          cur.soldout = false;
          if (cur.min === null || o.price < cur.min) { cur.min = o.price; cur.url = p.url; }
        });
        out[d] = cur;
      });
    });
    return out;
  }

  function fareSpan(label, price, cls, shortText) {
    var s = el("span", "fare"), inner = el("span", cls);
    inner.appendChild(document.createTextNode(label + " "));
    inner.appendChild(el("span", "full", price));
    inner.appendChild(el("span", "short", shortText));
    s.appendChild(inner);
    return s;
  }

  function dayCell(iso, off, ag, agSpecials, medians) {
    var td = el("td", "d"), dow = new Date(iso + "T00:00:00").getDay();
    if (dow === 6) td.className += " sat";
    if (dow === 0) td.className += " sun";
    var a = ag[iso], has = false, box;
    var frag = document.createDocumentFragment();
    frag.appendChild(el("div", "day", String(Number(iso.slice(8)))));
    if (a) {
      has = true;
      if (a.soldout) frag.appendChild(fareSpan("판", "품절", "agency sold", "품절"));
      else frag.appendChild(fareSpan("판", won(a.min) + "원", "agency" + (agSpecials[iso] ? " deal" : ""), (a.min / 10000).toFixed(1)));
    }
    [["busan_hakata", "부"], ["hakata_busan", "하"]].forEach(function (pair) {
      var p = off && off.fares[pair[0]][iso];
      if (p == null) return;
      has = true;
      var sp = off.specials[pair[0]] && off.specials[pair[0]][iso] != null;
      var cls = sp ? "special" : (p <= medians[pair[0]] ? "cheap" : "normal");
      frag.appendChild(fareSpan(pair[1], won(p) + "엔", cls, (p / 1000).toFixed(1)));
    });
    if (has) {
      box = el("a");
      box.href = a ? a.url : OFFICIAL_URL;
      box.target = "_blank"; box.rel = "noopener";
      box.title = iso + (a ? " 판매처 예약" : " 공식 예약");
    } else {
      box = el("div", "off");
      td.className += " empty";
    }
    box.appendChild(frag);
    td.appendChild(box);
    return td;
  }

  function month(y, m, off, ag, agSpecials, medians) {
    var sec = el("section", "month");
    sec.appendChild(el("h2", null, y + "년 " + m + "월"));
    var table = el("table", "cal"), thead = el("thead"), tr = el("tr");
    "월화수목금토일".split("").forEach(function (w) { tr.appendChild(el("th", null, w)); });
    thead.appendChild(tr); table.appendChild(thead);
    var tbody = el("tbody"), first = new Date(y, m - 1, 1), lead = (first.getDay() + 6) % 7;
    var days = new Date(y, m, 0).getDate(), row = el("tr");
    for (var i = 0; i < lead; i++) row.appendChild(el("td", "blank"));
    for (var d = 1; d <= days; d++) {
      var iso = y + "-" + String(m).padStart(2, "0") + "-" + String(d).padStart(2, "0");
      row.appendChild(dayCell(iso, off, ag, agSpecials, medians));
      if (row.children.length === 7) { tbody.appendChild(row); row = el("tr"); }
    }
    if (row.children.length) {
      while (row.children.length < 7) row.appendChild(el("td", "blank"));
      tbody.appendChild(row);
    }
    table.appendChild(tbody); sec.appendChild(table);
    return sec;
  }

  function fillTables(off, ag, agRaw) {
    var tb = document.getElementById("agency-top");
    var rows = Object.keys(ag).filter(function (d) { return !ag[d].soldout && ag[d].min; })
      .sort(function (a, b) { return ag[a].min - ag[b].min || (a < b ? -1 : 1); }).slice(0, 10);
    if (!rows.length) tb.appendChild(trOf(["판매처 데이터가 아직 없습니다.", ""]));
    rows.forEach(function (d) {
      var tr = el("tr"), td = el("td"), link = el("a", null, md(d));
      link.href = ag[d].url; link.target = "_blank"; link.rel = "noopener";
      td.appendChild(link); tr.appendChild(td);
      var p = el("td", "num" + (agRaw && agRaw.specials && agRaw.specials[d] ? " special" : ""), won(ag[d].min) + "원");
      tr.appendChild(p); tb.appendChild(tr);
    });
    var tt = document.getElementById("trips");
    ((off && off.trips) || []).forEach(function (t) {
      var nights = Math.round((new Date(t[1]) - new Date(t[0])) / 86400000);
      tt.appendChild(trOf([md(t[0]) + " 밤", md(t[1]) + " 낮", nights + "박", won(t[2]) + "엔"]));
    });
  }
  function trOf(cells) {
    var tr = el("tr");
    cells.forEach(function (c) { tr.appendChild(el("td", null, c)); });
    return tr;
  }

  Promise.all([get(cal.dataset.official), get(cal.dataset.agency)]).then(function (res) {
    var off = res[0], agRaw = res[1], ag = agencyByDate(agRaw), agSpecials = (agRaw && agRaw.specials) || {};
    var medians = {};
    if (off) Object.keys(off.fares).forEach(function (k) {
      medians[k] = median(Object.keys(off.fares[k]).map(function (d) { return off.fares[k][d]; }));
    });
    document.getElementById("sub").textContent =
      "공식 운임 갱신 " + (off ? off.updated : "없음") + " · 판매처 갱신 " + (agRaw ? agRaw.updated : "없음") +
      " · 판매처는 1인 왕복(원), 공식은 어른 1인 편도(엔)";
    fillTables(off, ag, agRaw);
    var keys = {};
    if (off) Object.keys(off.fares).forEach(function (k) { Object.keys(off.fares[k]).forEach(function (d) { keys[d.slice(0, 7)] = 1; }); });
    Object.keys(ag).forEach(function (d) { keys[d.slice(0, 7)] = 1; });
    Object.keys(keys).sort().forEach(function (ym) {
      cal.appendChild(month(Number(ym.slice(0, 4)), Number(ym.slice(5, 7)), off, ag, agSpecials, medians));
    });
  });
})();
