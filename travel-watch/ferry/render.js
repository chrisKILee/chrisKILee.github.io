// 전체 달력(후·시·오) + 노선 탭 3개(후쿠오카·시모노세키·오사카)를 그린다.
// data.json(뉴카멜리아 공식 운임, 클라우드 갱신) + agency.json(판매처, 로컬 PC 갱신)
// + panstar.json(팬스타 운항일·인사이드 4인실 잔여·운임, 로컬 PC 갱신; 없으면 운항 요일표로 대체).
(function () {
  "use strict";
  var OFFICIAL_URL = "https://www.camellia-line.co.jp/rs/";
  var ROUTE = { fukuoka: ["후", "rf"], shimonoseki: ["시", "rs"] };
  var PANSTAR_URL = "https://www.panstarcruise.com/";
  var WD = "일월화수목금토";
  // 팬스타 오사카: 부산 출발 일(15:00)·화·목(16:00), 오사카 출발 월·수·금(17:00)
  var OSAKA = { busan: { 0: "15:00", 2: "16:00", 4: "16:00" }, osaka: { 1: "17:00", 3: "17:00", 5: "17:00" } };
  var OSAKA_MONTHS = 6;
  var OSAKA_FARE = 200000; // 팬스타 인사이드 4인실 1인 편도 일반 운임(데이터 없을 때 대체값)
  var PS = null;           // panstar.json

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

  // 옵션 이름의 현지 숙박 수: "왕복승선권 3박4일(선내1박/현지2박)" → 2, "현지무박" → 0
  function localNights(name) {
    var m = /현지\s*(무|\d+)\s*박/.exec(name || "");
    return m ? (m[1] === "무" ? 0 : Number(m[1])) : null;
  }
  // 노선별 날짜 정보: {route: {date: {min, url, soldout, name}}}. nights가 null이면 일정 무관 최저가.
  function agencyByRoute(ag, nights) {
    var out = {};
    if (!ag) return out;
    Object.keys(ag.products || {}).forEach(function (idx) {
      var p = ag.products[idx], route = p.route || "fukuoka", byDate = out[route] || (out[route] = {});
      Object.keys(p.dates).forEach(function (d) {
        var v = p.dates[d], cur = byDate[d], seen = v.soldout && !v.options.length;  // 날짜 자체 품절
        v.options.forEach(function (o) {
          if (!o.round || (nights !== null && localNights(o.name) !== nights)) return;
          seen = true;
          if (o.soldout) return;
          cur = cur || { min: null, url: p.url, soldout: true };
          cur.soldout = false;
          if (cur.min === null || o.price < cur.min) { cur.min = o.price; cur.url = p.url; cur.name = o.name; }
        });
        if (!cur && seen) cur = { min: null, url: p.url, soldout: true };
        if (cur) byDate[d] = cur;
      });
    });
    return out;
  }
  // 특가 = 그 노선·그 일정의 예약 가능한 날 중앙값 × 0.75 이하 (agency_watch.py와 같은 기준)
  function specialsFor(byDate) {
    var ps = Object.keys(byDate).filter(function (d) { return !byDate[d].soldout; }).map(function (d) { return byDate[d].min; });
    var lim = ps.length ? median(ps) * 0.75 : 0, out = {};
    Object.keys(byDate).forEach(function (d) { if (!byDate[d].soldout && byDate[d].min <= lim) out[d] = byDate[d].min; });
    return out;
  }

  function fareSpan(label, price, cls, shortText, href, tip) {
    var s = el(href ? "a" : "span", "fare"), inner = el("span", cls);
    if (href) { s.href = href; s.target = "_blank"; s.rel = "noopener"; }
    if (tip) s.title = tip;
    if (Array.isArray(label)) {  // [넓은 화면 라벨, 모바일 라벨]
      inner.appendChild(el("span", "full", label[0] + " "));
      inner.appendChild(el("span", "short", label[1] + " "));
    } else inner.appendChild(document.createTextNode(label + " "));
    inner.appendChild(el("span", "full", price));
    inner.appendChild(el("span", "short", shortText));
    s.appendChild(inner);
    return s;
  }
  function agencySpan(route, a, special, linked) {
    var r = ROUTE[route], href = linked ? a.url : null, s;
    if (a.soldout) return fareSpan(r[0], "품절", "sold", "품절", href);
    s = fareSpan(r[0], won(a.min) + "원", special ? "deal" : r[1], (a.min / 10000).toFixed(1), href);
    if (a.name) s.title = a.name.replace(/^[A-Z]-?\d*\.\s*/, "");
    return s;
  }
  // 그날 팬스타 편 정보. null = 운항 없음. 데이터가 없으면 요일표로 대체(unknown: 잔여 미확인)
  function osakaDay(ps, dir, iso) {
    if (!ps || !ps[dir]) {
      var t = OSAKA[dir][new Date(iso + "T00:00:00").getDay()];
      return t ? { time: t, adult: OSAKA_FARE, fare: "일반", unknown: true, soldout: false } : null;
    }
    var r = ps[dir][iso];
    if (!r) return null;
    var ins = !r.closed && r.inside;
    return { time: r.time, soldout: !ins, adult: ins ? ins.adult : null, child: ins ? ins.child : null,
             fare: ins ? ins.fare : null, left: ins ? ins.left : 0, ocean: r.closed ? null : r.ocean };
  }
  function osakaTip(o, dirName) {
    var t = dirName + " " + o.time + " 출발 · ";
    if (o.unknown) return t + "인사이드 4인실 1인 편도 " + won(o.adult) + "원(요일표 기준, 잔여 미확인)";
    if (o.soldout) return t + "인사이드 4인실 품절" + (o.ocean ? " · 오션뷰 " + won(o.ocean.adult) + "원 남음" : "");
    return t + "인사이드 4인실 1인 편도 " + o.fare + " " + won(o.adult) + "원(소아 " + won(o.child) + "원) · 남은 " + o.left + "실";
  }
  function osakaSpan(o, label, cls, dirName, href, withTime) {
    var tip = osakaTip(o, dirName), lead = withTime ? o.time + " · " : "";
    if (o.soldout) return fareSpan(label, lead + "품절", "sold", "품절", href, tip);
    var deal = o.fare && o.fare !== "일반";  // 모바일(short)은 금액만 — 시각은 탭 맨 위 시각표에 있다
    return fareSpan(label, lead + (withTime ? "" : "편도 ") + won(o.adult) + "원", deal ? "deal" : cls,
                    (withTime ? "" : "편") + (o.adult / 10000) + (withTime ? "만" : ""), href, tip);
  }
  function osakaSpans(iso, withReturn) {
    var out = [], go = osakaDay(PS, "busan", iso);
    if (!withReturn) {  // 전체 달력: 금액(없으면 품절), 시각은 툴팁
      if (go) out.push(osakaSpan(go, "오", "ro", "부산", PANSTAR_URL, false));
      return out;
    }
    var back = osakaDay(PS, "osaka", iso);
    if (go) out.push(osakaSpan(go, ["오사카행", "가는"], "ro", "부산", null, true));
    if (back) out.push(osakaSpan(back, ["부산행", "오는"], "ro2", "오사카", null, true));
    return out;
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
    if (c.multi) {
      box = el("div", "multi");
      if (!c.items.length) td.className += " empty";
    } else if (c.items.length && c.url) {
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
    var sec = document.getElementById("r-fukuoka"), byDate = ag.fukuoka || {}, sp = specialsFor(ag.fukuoka || {});
    fillTop(sec, byDate, sp);
    var keys = {};
    Object.keys(byDate).forEach(function (d) { keys[d.slice(0, 7)] = 1; });
    drawMonths(sec.querySelector(".cal-wrap"), keys, function (iso) {
      var a = byDate[iso];
      return { items: a ? [agencySpan("fukuoka", a, sp[iso])] : [], url: a && a.url, title: iso + " 판매처 예약" };
    });
  }

  function drawShimonoseki(ag, agRaw) {
    var sec = document.getElementById("r-shimonoseki"), byDate = ag.shimonoseki || {}, sp = specialsFor(ag.shimonoseki || {});
    fillTop(sec, byDate, sp);
    var keys = {};
    Object.keys(byDate).forEach(function (d) { keys[d.slice(0, 7)] = 1; });
    var wrap = sec.querySelector(".cal-wrap");
    if (!Object.keys(keys).length) { wrap.appendChild(el("p", "small", "판매처 데이터가 아직 없습니다(다음 갱신 08:30·20:30).")); return; }
    drawMonths(wrap, keys, function (iso) {
      var a = byDate[iso];
      return { items: a ? [agencySpan("shimonoseki", a, sp[iso])] : [], url: a && a.url, title: iso + " 판매처 예약" };
    });
  }

  function todayIso() { var n = new Date(); return isoOf(n.getFullYear(), n.getMonth() + 1, n.getDate()); }

  // 전체: 부산 출발 날짜 기준으로 후·시 왕복 최저가와 오사카 출발 시각을 한 칸에
  function drawAll(ag, agRaw) {
    var sec = document.getElementById("r-all"), keys = {}, today = todayIso(), sp = {};
    ["fukuoka", "shimonoseki"].forEach(function (r) {
      sp[r] = specialsFor(ag[r] || {});
      Object.keys(ag[r] || {}).forEach(function (d) { if (d >= today) keys[d.slice(0, 7)] = 1; });
    });
    var months = Object.keys(keys).sort(), last = months.length ? months[months.length - 1] : today.slice(0, 7);
    for (var ym = today.slice(0, 7); ym <= last; ) {  // 오사카는 판매처 데이터가 없는 달도 채운다
      keys[ym] = 1;
      var y = Number(ym.slice(0, 4)), m = Number(ym.slice(5, 7)) + 1;
      if (m > 12) { y++; m = 1; }
      ym = y + "-" + String(m).padStart(2, "0");
    }
    drawMonths(sec.querySelector(".cal-wrap"), keys, function (iso) {
      if (iso < today) return { items: [], multi: true };
      var items = [];
      ["fukuoka", "shimonoseki"].forEach(function (r) {
        var a = (ag[r] || {})[iso];
        if (a) items.push(agencySpan(r, a, sp[r][iso], true));
      });
      return { items: items.concat(osakaSpans(iso, false)), multi: true };
    });
  }

  // 카멜리아 공식 운임(결제 가능 여부 미확인) — 별도 탭
  function drawOfficial(off) {
    var sec = document.getElementById("r-official"), wrap = sec.querySelector(".cal-wrap");
    if (!off) { wrap.appendChild(el("p", "small", "공식 운임 데이터가 아직 없습니다.")); return; }
    var tt = document.getElementById("trips");
    (off.trips || []).forEach(function (t) {
      var nights = Math.round((new Date(t[1]) - new Date(t[0])) / 86400000);
      tt.appendChild(trOf([md(t[0]) + " 밤", md(t[1]) + " 낮", nights + "박", won(t[2]) + "엔"]));
    });
    var medians = {}, keys = {};
    Object.keys(off.fares).forEach(function (k) {
      medians[k] = median(Object.keys(off.fares[k]).map(function (d) { return off.fares[k][d]; }));
      Object.keys(off.fares[k]).forEach(function (d) { keys[d.slice(0, 7)] = 1; });
    });
    drawMonths(wrap, keys, function (iso) {
      var items = [];
      [["busan_hakata", "부"], ["hakata_busan", "하"]].forEach(function (pair) {
        var p = off.fares[pair[0]][iso];
        if (p == null) return;
        var special = off.specials[pair[0]] && off.specials[pair[0]][iso] != null;
        items.push(fareSpan(pair[1], won(p) + "엔", special ? "special" : (p <= medians[pair[0]] ? "cheap" : "normal"), (p / 1000).toFixed(1)));
      });
      return { items: items, url: OFFICIAL_URL, title: iso + " 공식 예약" };
    });
  }

  function drawOsaka() {
    var sec = document.getElementById("r-osaka"), now = new Date(), keys = {}, today = todayIso();
    if (PS) ["busan", "osaka"].forEach(function (dir) {
      Object.keys(PS[dir] || {}).forEach(function (d) { if (d >= today) keys[d.slice(0, 7)] = 1; });
    });
    for (var i = 0; !PS && i < OSAKA_MONTHS; i++) {
      var dt = new Date(now.getFullYear(), now.getMonth() + i, 1);
      keys[isoOf(dt.getFullYear(), dt.getMonth() + 1, 1).slice(0, 7)] = 1;
    }
    drawMonths(sec.querySelector(".cal-wrap"), keys, function (iso) {
      if (iso < today) return { items: [] };
      return { items: osakaSpans(iso, true), url: PANSTAR_URL, title: iso + " 팬스타 공식 예약" };
    });
  }

  function showTab() {
    var want = (location.hash || "#all").slice(1);
    if (!document.getElementById("r-" + want)) want = "all";
    document.querySelectorAll("section.route").forEach(function (s) { s.hidden = s.dataset.route !== want; });
    document.querySelectorAll(".tabs a").forEach(function (a) { a.setAttribute("aria-selected", String(a.dataset.tab === want)); });
    document.querySelector(".nights").hidden = want === "osaka" || want === "official";
  }
  window.addEventListener("hashchange", showTab);
  showTab();

  // 일정(현지 숙박 수) 선택 — 판매처 달력 3개(전체·후쿠오카·시모노세키)에 적용, 선택은 기억한다
  function savedNights() {
    var v = null;
    try { v = localStorage.getItem("ferryNights"); } catch (e) {}
    return v === null ? "2" : v;
  }
  function drawAgency(agRaw, key) {
    var ag = agencyByRoute(agRaw, key === "any" ? null : Number(key));
    ["r-all", "r-fukuoka", "r-shimonoseki"].forEach(function (id) {
      var sec = document.getElementById(id);
      sec.querySelector(".cal-wrap").textContent = "";
      var tb = sec.querySelector(".agency-top");
      if (tb) tb.textContent = "";
    });
    drawAll(ag, agRaw);
    drawFukuoka(null, ag, agRaw);
    drawShimonoseki(ag, agRaw);
    document.querySelectorAll(".nights button").forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.n === key)); });
  }

  Promise.all([get("data.json"), get("agency.json"), get("panstar.json")]).then(function (res) {
    var off = res[0], agRaw = res[1];
    PS = res[2];
    document.getElementById("sub").textContent =
      "판매처 갱신 " + (agRaw ? agRaw.updated : "없음") + " · 팬스타 갱신 " + (PS ? PS.updated : "없음") +
      " · 뉴카멜리아 공식 운임 갱신 " + (off ? off.updated : "없음") + " · 후·시는 1인 왕복, 오사카는 1인 편도(원)";
    drawAgency(agRaw, savedNights());
    document.querySelector(".nights").addEventListener("click", function (e) {
      var b = e.target.closest("button[data-n]");
      if (!b) return;
      try { localStorage.setItem("ferryNights", b.dataset.n); } catch (e2) {}
      drawAgency(agRaw, b.dataset.n);
    });
    drawOsaka();
    drawOfficial(off);
  });
})();
