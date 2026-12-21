// render.js의 일정(현지 숙박) 필터 확인 — node tests/test_render_nights.cjs
const fs = require("fs"), path = require("path"), assert = require("assert");
const src = fs.readFileSync(path.join(__dirname, "..", "render.js"), "utf8");
const pick = (name) => { const i = src.indexOf("function " + name); let d = 0, j = src.indexOf("{", i);
  for (let k = j; k < src.length; k++) { if (src[k] === "{") d++; else if (src[k] === "}" && --d === 0) return src.slice(i, k + 1); } };
const median = (arr) => { const s = arr.slice().sort((a, b) => a - b), m = Math.floor(s.length / 2); return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
const localNights = eval("(" + pick("localNights") + ")");
const agencyByRoute = eval("(" + pick("agencyByRoute").replace("function agencyByRoute", "function") + ")");
const specialsFor = eval("(" + pick("specialsFor").replace("function specialsFor", "function") + ")");

assert.strictEqual(localNights("A-2. 왕복승선권 3박4일(선내1박/현지2박)"), 2);
assert.strictEqual(localNights("A-1. 왕복승선권 2박3일(현지무박/선내2박)"), 0);
assert.strictEqual(localNights("B. 부산출발 편도"), null);

const o = (name, price, soldout = false) => ({ name, price, soldout, round: name.includes("왕복") });
const ag = { products: {
  "997": { route: "shimonoseki", url: "u997", dates: {
    "2027-03-02": { soldout: false, options: [o("A-1. 왕복승선권 2박3일(현지무박/선내2박)", 89000), o("A-3. 왕복승선권 4박5일(현지2박/선내2박)", 120000)] },
    "2027-03-03": { soldout: false, options: [o("A-1. 왕복승선권 2박3일(현지무박/선내2박)", 89000)] },
    "2027-03-04": { soldout: false, options: [o("A-3. 왕복승선권 4박5일(현지2박/선내2박)", 150000, true)] },
    "2027-03-05": { soldout: true, options: [] } } } } };
const two = agencyByRoute(ag, 2).shimonoseki;
assert.strictEqual(two["2027-03-02"].min, 120000);           // 2박 상품 가격(무박 89,000이 아님)
assert.strictEqual(two["2027-03-03"], undefined);            // 2박 상품이 없는 날은 비움
assert.strictEqual(two["2027-03-04"].soldout, true);         // 2박 상품이 품절
assert.strictEqual(two["2027-03-05"].soldout, true);         // 날짜 자체 품절
assert.strictEqual(agencyByRoute(ag, null).shimonoseki["2027-03-02"].min, 89000);  // 일정 무관 최저
assert.deepStrictEqual(specialsFor({ a: { min: 100 }, b: { min: 100 }, c: { min: 70 } }), { c: 70 });
console.log("render nights tests ok");

// 팬스타(오사카) — panstar.json이 있으면 실제 운항·잔여, 없으면 요일표
var OSAKA = eval("(" + src.match(/var OSAKA = (\{[^\n]*\});/)[1] + ")");
var OSAKA_FARE = Number(src.match(/var OSAKA_FARE = (\d+);/)[1]);
const osakaDay = eval("(" + pick("osakaDay").replace("function osakaDay", "function") + ")");
const ps = { busan: {
  "2026-12-22": { time: "16:00", closed: false, inside: { fare: "일반", adult: 200000, child: 100000, left: 1 }, ocean: null },
  "2026-12-24": { time: "16:00", closed: false, inside: null, ocean: null },
  "2026-12-27": { time: "15:00", closed: true, inside: { fare: "할인", adult: 149000, child: 74500, left: 2 }, ocean: null } } };
assert.strictEqual(osakaDay(ps, "busan", "2026-12-22").adult, 200000);
assert.strictEqual(osakaDay(ps, "busan", "2026-12-24").soldout, true);       // 인사이드 없음 = 품절
assert.strictEqual(osakaDay(ps, "busan", "2026-12-27").soldout, true);       // 마감된 편도 품절
assert.strictEqual(osakaDay(ps, "busan", "2026-12-31"), null);               // 운항 없음(요일표로는 목요일 운항)
assert.strictEqual(osakaDay(null, "busan", "2026-12-31").time, "16:00");     // 데이터 없으면 요일표 대체
assert.strictEqual(osakaDay(null, "busan", "2026-12-31").unknown, true);
console.log("panstar render tests ok");
