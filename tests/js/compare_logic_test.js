// Tests for site/js/compare_logic.js. Run with: node tests/js/compare_logic_test.js
// The data below is made up. It is not listing data.
"use strict";

var assert = require("assert");
var path = require("path");
var compare = require(path.join(__dirname, "..", "..", "site", "js", "compare_logic.js"));

var passed = 0;

function test(name, body) {
  try {
    body();
    passed += 1;
  } catch (error) {
    console.error("FAILED: " + name);
    console.error(error.message);
    process.exitCode = 1;
  }
}

function makeGroup(values) {
  var group = {
    area: "Area A", lat: 24.9, lon: 67.1, purpose: "sale", type: "flat", listings: 50,
    price_sq_yd: 100000, low_sq_yd: 90000, high_sq_yd: 110000, price_pkr: 20000000,
    size_sq_yd: 200, centre_km: 10, rent_share_pct: null, rent_share_quality: null,
    rent_share_sale_n: null, rent_share_rent_n: null,
    growth_times: 2, growth_low: 1.8, growth_high: 2.2, growth_confidence: "high",
    growth_place: null, growth_wider: false
  };
  for (var key in values) {
    group[key] = values[key];
  }
  return group;
}

var META = { data_date_text: "8 December 2026", growth_years: "2018-19" };

var GROUPS = [
  makeGroup({ area: "Area A", listings: 50 }),
  makeGroup({ area: "Area B", listings: 80 }),
  makeGroup({ area: "Area C", listings: 60 }),
  makeGroup({ area: "Area H1", type: "house", listings: 40 }),
  makeGroup({ area: "Area H2", type: "house", listings: 35 }),
  makeGroup({ area: "Area A", purpose: "rent", listings: 40 }),
  makeGroup({ area: "Area B", purpose: "rent", listings: 35 })
];

test("the link hash is built and read back", function () {
  var view = { purpose: "sale", type: "flat", a: "DHA City - Sector 13", b: "Askari 5" };
  var hash = compare.buildHash(view);
  assert.strictEqual(
    hash, "#purpose=sale&type=flat&a=DHA%20City%20-%20Sector%2013&b=Askari%205"
  );
  assert.deepStrictEqual(compare.parseHash(hash), view);
  assert.deepStrictEqual(
    compare.parseHash(""), { purpose: null, type: null, a: null, b: null }
  );
  var broken = compare.parseHash("#a=%E0%A4%A&type=flat");
  assert.strictEqual(broken.a, null);
  assert.strictEqual(broken.type, "flat");
});

test("area names are sorted and filtered by purpose and type", function () {
  assert.deepStrictEqual(compare.areaNames(GROUPS, "sale", "flat"), ["Area A", "Area B", "Area C"]);
  assert.deepStrictEqual(compare.areaNames(GROUPS, "rent", "flat"), ["Area A", "Area B"]);
  assert.deepStrictEqual(compare.areaNames(GROUPS, "rent", "house"), []);
  assert.strictEqual(compare.findGroup(GROUPS, "rent", "flat", "Area B").listings, 35);
  assert.strictEqual(compare.findGroup(GROUPS, "rent", "flat", "Area C"), null);
});

test("the first view uses the two areas with the most listings", function () {
  var view = compare.resolveView(GROUPS, null);
  assert.deepStrictEqual(view, { purpose: "sale", type: "flat", a: "Area B", b: "Area C" });
});

test("wrong or missing parts of a view fall back to defaults", function () {
  var same = compare.resolveView(GROUPS, { a: "Area A", b: "Area A" });
  assert.deepStrictEqual([same.a, same.b], ["Area A", "Area B"]);
  var unknown = compare.resolveView(GROUPS, { a: "Nowhere", b: "Area C" });
  assert.deepStrictEqual([unknown.a, unknown.b], ["Area B", "Area C"]);
  var noType = compare.resolveView(GROUPS, { purpose: "rent", type: "house" });
  assert.strictEqual(noType.purpose, "rent");
  assert.strictEqual(noType.type, "flat");
  assert.deepStrictEqual([noType.a, noType.b], ["Area A", "Area B"]);
  var kept = compare.resolveView(GROUPS, { purpose: "sale", type: "house", a: "Area H2", b: "Area H1" });
  assert.deepStrictEqual(kept, { purpose: "sale", type: "house", a: "Area H2", b: "Area H1" });
  var junk = compare.resolveView(GROUPS, { purpose: "lease" });
  assert.strictEqual(junk.purpose, "sale");
});

test("a type with one area or no data gives no second area or no view", function () {
  var one = compare.resolveView([makeGroup({})], null);
  assert.strictEqual(one.a, "Area A");
  assert.strictEqual(one.b, null);
  assert.strictEqual(compare.resolveView([], null), null);
});

test("the price difference sentence names the higher area first", function () {
  var a = makeGroup({ area: "Area A", price_sq_yd: 150000 });
  var b = makeGroup({ area: "Area B", price_sq_yd: 100000 });
  var expected = "Area A costs about 50 percent more for each sq yd than Area B.";
  assert.strictEqual(compare.differenceText(a, b), expected);
  assert.strictEqual(compare.differenceText(b, a), expected);
  var rentA = makeGroup({ area: "Area A", purpose: "rent", price_sq_yd: 150000 });
  var rentB = makeGroup({ area: "Area B", purpose: "rent", price_sq_yd: 100000 });
  assert.strictEqual(
    compare.differenceText(rentA, rentB),
    "Rent in Area A is about 50 percent higher for each sq yd than in Area B."
  );
  var near = makeGroup({ area: "Area B", price_sq_yd: 101000 });
  assert.strictEqual(
    compare.differenceText(makeGroup({}), near),
    "The price for each sq yd is about the same in Area A and Area B."
  );
  assert.strictEqual(compare.differenceText(makeGroup({ price_sq_yd: null }), b), "");
});

test("different typical sizes get a warning", function () {
  var small = makeGroup({ area: "Area A", size_sq_yd: 200 });
  var big = makeGroup({ area: "Area B", size_sq_yd: 400 });
  assert.ok(compare.sizeNote(small, big).indexOf("not directly comparable") >= 0);
  assert.ok(compare.sizeNote(small, big).indexOf("200 sq yd (1,800 sq ft)") >= 0);
  assert.strictEqual(compare.sizeNote(small, makeGroup({ size_sq_yd: 250 })), "");
  assert.strictEqual(compare.sizeNote(small, makeGroup({ size_sq_yd: null })), "");
});

test("the 2018-19 sentence covers both, one or none of the areas", function () {
  var a = makeGroup({ area: "Area A", growth_times: 2 });
  var b = makeGroup({ area: "Area B", growth_times: 1.5 });
  var both = compare.growthText(a, b, "2018-19");
  assert.ok(both.indexOf("about 2.0 times as high in Area A and 1.5 times as high in Area B") >= 0);
  assert.ok(both.indexOf("not adjusted for inflation") >= 0);
  var none = makeGroup({ area: "Area B", growth_times: null });
  var one = compare.growthText(a, none, "2018-19");
  assert.ok(one.indexOf("Only Area A has enough older listings") === 0);
  assert.strictEqual(compare.growthText(none, makeGroup({ growth_times: null }), "2018-19"), "");
  var low = makeGroup({ area: "Area B", growth_times: 1.5, growth_confidence: "low" });
  assert.ok(compare.growthText(a, low, "2018-19").indexOf("little evidence") >= 0);
  var rent = compare.growthText(
    makeGroup({ purpose: "rent" }), makeGroup({ area: "Area B", purpose: "rent" }), "2018-19"
  );
  assert.ok(rent.indexOf("asking rents") >= 0);
});

test("the share text has both areas, the prices, the data date and the link", function () {
  var a = makeGroup({ area: "Area A", price_sq_yd: 150000 });
  var b = makeGroup({ area: "Area B", price_sq_yd: 100000 });
  var text = compare.shareText(a, b, META, "https://example.org/compare.html#x");
  assert.ok(text.indexOf("KHI Atlas: Area A and Area B. Flats for sale") === 0);
  assert.ok(text.indexOf("PKR 1.5 Lakh and PKR 1 Lakh") >= 0);
  assert.ok(text.indexOf("asking prices from listings collected in 8 December 2026") >= 0);
  assert.ok(text.indexOf("https://example.org/compare.html#x", text.length - 40) >= 0);
});

test("the share card content", function () {
  var a = makeGroup({ area: "Area A", price_sq_yd: 150000 });
  var b = makeGroup({ area: "Area B", price_sq_yd: 100000, growth_times: null });
  var card = compare.cardContent(a, b, META);
  assert.strictEqual(card.title, "Area A vs Area B");
  assert.strictEqual(card.subtitle, "Flats for sale");
  assert.strictEqual(card.columns.length, 2);
  assert.strictEqual(card.columns[0].headline, "PKR 1.5 Lakh");
  assert.strictEqual(card.columns[1].headline, "PKR 1 Lakh");
  assert.ok(card.columns[0].lines.indexOf("Typical size: 200 sq yd (1,800 sq ft)") >= 0);
  assert.ok(card.columns[0].lines.indexOf("Typical listing price: PKR 2 Crore") >= 0);
  assert.ok(card.columns[0].lines.indexOf("Based on 50 listings") >= 0);
  assert.ok(card.columns[0].lines.indexOf("About 2.0 times as high as in 2018-19.") >= 0);
  assert.strictEqual(card.columns[1].lines.length, 3);
  assert.strictEqual(card.summary, compare.differenceText(a, b));
  assert.ok(card.footer.indexOf("collected in 8 December 2026") >= 0);
  assert.ok(card.footer.indexOf("not final prices") >= 0);
});

if (process.exitCode) {
  console.error("Some compare JavaScript tests failed.");
} else {
  console.log("All " + passed + " compare JavaScript tests passed.");
}
