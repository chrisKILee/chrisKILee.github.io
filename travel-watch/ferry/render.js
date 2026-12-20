// 노선 탭 3개(후쿠오카·시모노세키·오사카)를 그린다.
// data.json(뉴카멜리아 공식 운임, 클라우드 갱신) + agency.json(판매처, 로컬 PC 갱신) + 오사카 운항 요일(고정).
(function () {
  "use strict";
  var OFFICIAL_URL = "https://www.camellia-line.co.jp/rs/";
  var PANSTAR_URL = "https://www.panstarcruise.com/";
  var WD = "일월화수목금토";
  // 팬스타 오사카: 부산 출발 일(15:00)·화·목(16:00), 오사카 출발 월·수·금(17:00)
  var OSAKA = { busan: { 0: "15:00", 2: "16:00", 4: "16:00" }, osaka: { 1: "17:00", 3: "17:00", 5: "17:00" } };
  var OSAKA_MONTHS = 6;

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
  function isoOf(y, m, d) { return y + "-" + String(m).padStart(2, "0") + "-" + String(d).padStart(2, "0"); }

  // 노선별 날짜 정보: {route: {date: {min, url, soldout}}}
  function agencyByRoute(ag) {
    var out = {};
    if (!ag) return out;
    Object.keys(ag.products || {}).forEach(function (idx) {
      var p = ag.products[idx], route = p.route || "fukuoka", byDate = out[route] || (out[route] = {});
      Object.keys(p.dates).forEach(function (d) {
        var v = p.dates[d], cur = byDate[d] || { min: null, url: p.url, soldout: true };
        v.options.forEach(function (o) {
          if (!o.round || o.soldout) return;
          cur.soldout = false;
          if (cur.min === null || o.price < cur.min) { cur.min = o.price; cur.url = p.url; }
        });
        byDate[d] = cur;
      });
    });
    return out;
  }
  function specialsOf(ag, route) {
    if (!ag) return {};
    if (ag.routes && ag.routes[route]) return ag.routes[route].specials || {};
    return route === "fukuoka" ? (ag.specials || {}) : {};  // 옛 형식
  }

  function fareSpan(label, price, cls, shortText) {
    var s = el("span", "fare"), inner = el("span", cls);
    inner.appendChild(document.createTextNode(label + " "));
    inner.appendChild(el("span", "full", price));
    inner.appendChild(el("span", "short", shortText));
    s.appendChild(inner);
    return s;
  }
  function agencySpan(a, special) {
    if (a.soldout) return fareSpan("판", "품절", "agency sold", "품절");
    return fareSpan("판", won(a.min) + "원", "agency" + (special ? " deal" : ""), (a.min / 10000).toFixed(1));
  }

  // cellFn(iso) → {items: [span...], url, title}
  function month(y, m, cellFn) {
    var sec = el("section", "month");
    sec.appendChild(el("h2", null, y + "년 " + m + "월"));
    var table = el("table", "cal"), thead = el("thead"), tr = el("tr");
    "월화수목금토일".split("").forEach(function (w) { tr.appendChild(el("th", null, w)); });
    thead.appendChild(tr); table.appendChild(thead);
    var tbody = el("tbody"), lead = (new Date(y, m - 1, 1).getDay() + 6) % 7;
    var days = new Date(y, m, 0).getDate(), row = el("tr");
    for (var i = 0; i < lead; i++) row.appendChild(el("td", "blank"));
    for (var d = 1; d <= days; d++) {
      row.appendChild(dayCell(isoOf(y, m, d), cellFn));
      if (row.children.length === 7) { tbody.appendChild(row); row = el("tr"); }
    }
    if (row.children.length) {
      while (row.children.length < 7) row.appendChild(el("td", "blank"));
      tbody.appendChild(row);
    }
    table.appendChild(tbody); sec.appendChild(table);
    return sec;
  }
  function dayCell(iso, cellFn) {
    var td = el("td", "d"), dow = new Date(iso + "T00:00:00").getDay(), c = cellFn(iso), box;
    if (dow === 6) td.className += " sat";
    if (dow === 0) td.className += " sun";
    if (c.items.length && c.url) {
      box = el("a"); box.href = c.url; box.target = "_blank"; box.rel = "noopener"; box.title = c.title || iso;
    } else {
      box = el("div", "off");
      if (!c.items.length) td.className += " empty";
    }
    box.appendChild(el("div", "day", String(Number(iso.slice(8)))));
    c.items.forEach(function (s) { box.appendChild(s); });
    td.appendChild(box);
    return td;
  }
  function drawMonths(wrap, monthKeys, cellFn) {
    Object.keys(monthKeys).sort().forEach(function (ym) {
      wrap.appendChild(month(Number(ym.slice(0, 4)), Number(ym.slice(5, 7)), cellFn));
    });
  }
  function fillTop(sec, byDate, specials) {
    var tb = sec.querySelector(".agency-top");
    var rows = Object.keys(byDate).filter(function (d) { return !byDate[d].soldout && byDate[d].min; })
      .sort(function (a, b) { return byDate[a].min - byDate[b].min || (a < b ? -1 : 1); }).slice(0, 10);
    if (!rows.length) tb.appendChild(trOf(["판매처 데이터가 아직 없습니다.", ""]));
    rows.forEach(function (d) {
      var tr = el("tr"), td = el("td"), link = el("a", null, md(d));
      link.href = byDate[d].url; link.target = "_blank"; link.rel = "noopener";
      td.appendChild(link); tr.appendChild(td);
      tr.appendChild(el("td", "num" + (specials[d] ? " special" : ""), won(byDate[d].min) + "원"));
      tb.appendChild(tr);
    });
  }
  function trOf(cells) {
    var tr = el("tr");
    cells.forEach(function (c) { tr.appendChild(el("td", null, c)); });
    return tr;
  }

  function drawFukuoka(off, ag, agRaw) {
    var sec = document.getElementById("r-fukuoka"), byDate = ag.fukuoka || {}, sp = specialsOf(agRaw, "fukuoka");
    var medians = {};
    if (off) Object.keys(off.fares).forEach(function (k) {
      medians[k] = median(Object.keys(off.fares[k]).map(function (d) { return off.fares[k][d]; }));
    });
    fillTop(sec, byDate, sp);
    var tt = document.getElementById("trips");
    ((off && off.trips) || []).forEach(function (t) {
      var nights = Math.round((new Date(t[1]) - new Date(t[0])) / 86400000);
      tt.appendChild(trOf([md(t[0]) + " 밤", md(t[1]) + " 낮", nights + "박", won(t[2]) + "엔"]));
    });
    var keys = {};
    if (off) Object.keys(off.fares).forEach(function (k) { Object.keys(off.fares[k]).forEach(function (d) { keys[d.slice(0, 7)] = 1; }); });
    Object.keys(byDate).forEach(function (d) { keys[d.slice(0, 7)] = 1; });
    drawMonths(sec.querySelector(".cal-wrap"), keys, function (iso) {
      var items = [], a = byDate[iso];
      if (a) items.push(agencySpan(a, sp[iso]));
      [["busan_hakata", "부"], ["hakata_busan", "하"]].forEach(function (pair) {
        var p = off && off.fares[pair[0]][iso];
        if (p == null) return;
        var special = off.specials[pair[0]] && off.specials[pair[0]][iso] != null;
        var cls = special ? "special" : (p <= medians[pair[0]] ? "cheap" : "normal");
        items.push(fareSpan(pair[1], won(p) + "엔", cls, (p / 1000).toFixed(1)));
      });
      return { items: items, url: a ? a.url : OFFICIAL_URL, title: iso + (a ? " 판매처 예약" : " 공식 예약") };
    });
  }

  function drawShimonoseki(ag, agRaw) {
    var sec = document.getElementById("r-shimonoseki"), byDate = ag.shimonoseki || {}, sp = specialsOf(agRaw, "shimonoseki");
    fillTop(sec, byDate, sp);
    var keys = {};
    Object.keys(byDate).forEach(function (d) { keys[d.slice(0, 7)] = 1; });
    var wrap = sec.querySelector(".cal-wrap");
    if (!Object.keys(keys).length) { wrap.appendChild(el("p", "small", "판매처 데이터가 아직 없습니다(다음 갱신 08:30·20:30).")); return; }
    drawMonths(wrap, keys, function (iso) {
      var a = byDate[iso];
      return { items: a ? [agencySpan(a, sp[iso])] : [], url: a && a.url, title: iso + " 판매처 예약" };
    });
  }

  function drawOsaka() {
    var sec = document.getElementById("r-osaka"), now = new Date(), keys = {};
    var today = isoOf(now.getFullYear(), now.getMonth() + 1, now.getDate());
    for (var i = 0; i < OSAKA_MONTHS; i++) {
      var dt = new Date(now.getFullYear(), now.getMonth() + i, 1);
      keys[isoOf(dt.getFullYear(), dt.getMonth() + 1, 1).slice(0, 7)] = 1;
    }
    drawMonths(sec.querySelector(".cal-wrap"), keys, function (iso) {
      if (iso < today) return { items: [] };
      var dow = new Date(iso + "T00:00:00").getDay(), items = [];
      if (OSAKA.busan[dow]) items.push(fareSpan("부", OSAKA.busan[dow], "agency", OSAKA.busan[dow].slice(0, 2) + "시"));
      if (OSAKA.osaka[dow]) items.push(fareSpan("오", OSAKA.osaka[dow], "cheap", OSAKA.osaka[dow].slice(0, 2) + "시"));
      return { items: items, url: PANSTAR_URL, title: iso + " 팬스타 공식 예약" };
    });
  }

  function showTab() {
    var want = (location.hash || "#fukuoka").slice(1);
    if (!document.getElementById("r-" + want)) want = "fukuoka";
    document.querySelectorAll("section.route").forEach(function (s) { s.hidden = s.dataset.route !== want; });
    document.querySelectorAll(".tabs a").forEach(function (a) { a.setAttribute("aria-selected", String(a.dataset.tab === want)); });
  }
  window.addEventListener("hashchange", showTab);
  showTab();

  Promise.all([get("data.json"), get("agency.json")]).then(function (res) {
    var off = res[0], agRaw = res[1], ag = agencyByRoute(agRaw);
    document.getElementById("sub").textContent =
      "판매처 갱신 " + (agRaw ? agRaw.updated : "없음") + " · 뉴카멜리아 공식 운임 갱신 " + (off ? off.updated : "없음") +
      " · 판매처는 1인 왕복(원, 세금 별도)";
    drawFukuoka(off, ag, agRaw);
    drawShimonoseki(ag, agRaw);
    drawOsaka();
  });
})();
