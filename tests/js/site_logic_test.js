// Tests for site/js/khi_logic.js. Run with: node tests/js/site_logic_test.js
// The data below is made up. It is not listing data.
"use strict";

var assert = require("assert");
var path = require("path");
var logic = require(path.join(__dirname, "..", "..", "site", "js", "khi_logic.js"));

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
    id: 0,
    area: "Test Society",
    lat: 24.9,
    lon: 67.1,
    purpose: "sale",
    type: "flat",
    listings: 50,
    price_sq_yd: 100000,
    low_sq_yd: 80000,
    high_sq_yd: 120000,
    price_pkr: 28500000,
    size_sq_yd: 120,
    centre_km: 12.34,
    rent_share_pct: null,
    rent_share_quality: null,
    rent_share_sale_n: null,
    rent_share_rent_n: null,
    growth_times: null,
    growth_low: null,
    growth_high: null,
    growth_confidence: null,
    growth_place: null,
    growth_wider: null
  };
  for (var key in values) {
    group[key] = values[key];
  }
  return group;
}

test("round half up", function () {
  assert.strictEqual(logic.roundHalfUp(2.5, 0), 3);
  assert.strictEqual(logic.roundHalfUp(2.675, 2), 2.68);
  assert.strictEqual(logic.roundHalfUp(2.85, 2), 2.85);
  assert.strictEqual(logic.roundHalfUp(0.125, 2), 0.13);
});

test("money uses Lakh and Crore", function () {
  assert.strictEqual(logic.formatMoney(28500000), "2.85 Crore");
  assert.strictEqual(logic.formatMoney(210000), "2.1 Lakh");
  assert.strictEqual(logic.formatMoney(100000), "1 Lakh");
  assert.strictEqual(logic.formatMoney(10000000), "1 Crore");
  assert.strictEqual(logic.formatMoney(9999600), "1 Crore");
  assert.strictEqual(logic.formatMoney(9950000), "99.5 Lakh");
  assert.strictEqual(logic.formatMoney(85000), "85,000");
  assert.strictEqual(logic.formatMoney(350), "350");
  assert.strictEqual(logic.formatMoney(null), "not available");
  assert.strictEqual(logic.formatPkr(185000), "PKR 1.85 Lakh");
});

test("numbers have commas and fixed decimals", function () {
  assert.strictEqual(logic.formatNumber(1234567), "1,234,567");
  assert.strictEqual(logic.formatNumber(1080), "1,080");
  assert.strictEqual(logic.formatFixed(1.98, 1), "2.0");
  assert.strictEqual(logic.formatFixed(4.35, 1), "4.4");
  assert.strictEqual(logic.formatDecimal(3, 2), "3");
});

test("colour classes are in order and cover every value", function () {
  var values = [];
  for (var i = 1; i <= 10; i++) {
    values.push(i * 1000);
  }
  var edges = logic.makeBreaks(values, 5);
  assert.deepStrictEqual(edges, [3000, 5000, 7000, 9000]);
  assert.strictEqual(logic.classIndex(1000, edges), 0);
  assert.strictEqual(logic.classIndex(3000, edges), 1);
  assert.strictEqual(logic.classIndex(10000, edges), 4);
  var entries = logic.legendEntries(values, edges);
  assert.strictEqual(entries.length, 5);
  var total = 0;
  for (var k = 0; k < entries.length; k++) {
    total += entries[k].count;
  }
  assert.strictEqual(total, 10);
  assert.strictEqual(entries[0].label, "Under PKR 3,000");
  assert.strictEqual(entries[4].label, "PKR 9,000 and above");
  assert.strictEqual(entries[2].label, "PKR 5,000 to 7,000");
  assert.strictEqual(entries[0].color, logic.COLORS[0]);
  assert.strictEqual(entries[4].color, logic.COLORS[4]);
});

test("legend ranges name the unit once", function () {
  var lakh = logic.legendEntries([100000, 150000, 200000], [110000, 185000]);
  assert.strictEqual(lakh[1].label, "PKR 1.1 to 1.85 Lakh");
  var mixed = logic.legendEntries([80000, 100000, 150000], [85000, 120000]);
  assert.strictEqual(mixed[1].label, "PKR 85,000 to 1.2 Lakh");
  var crore = logic.legendEntries([1, 2, 3], [20000000, 35000000]);
  assert.strictEqual(crore[1].label, "PKR 2 to 3.5 Crore");
});

test("ties and tiny lists give fewer classes", function () {
  assert.deepStrictEqual(logic.makeBreaks([5, 5, 5, 5, 5, 5], 5), []);
  assert.deepStrictEqual(logic.makeBreaks([7], 5), []);
  assert.deepStrictEqual(logic.makeBreaks([], 5), []);
  var edges = logic.makeBreaks([1, 2, 3], 5);
  assert.strictEqual(edges.length, 2);
  var entries = logic.legendEntries([1, 2, 3], edges);
  assert.strictEqual(entries.length, 3);
  assert.strictEqual(entries[0].color, logic.COLORS[0]);
  assert.strictEqual(entries[1].color, logic.COLORS[2]);
  assert.strictEqual(entries[2].color, logic.COLORS[4]);
  var single = logic.legendEntries([5, 5], []);
  assert.strictEqual(single.length, 1);
  assert.strictEqual(single[0].label, "All areas in this view");
});

test("circle size grows with listings and stays in range", function () {
  assert.strictEqual(logic.radiusFor(30, 30, 400), logic.MIN_RADIUS);
  assert.strictEqual(logic.radiusFor(400, 30, 400), logic.MAX_RADIUS);
  var middle = logic.radiusFor(100, 30, 400);
  assert.ok(middle > logic.MIN_RADIUS && middle < logic.MAX_RADIUS);
  assert.ok(logic.radiusFor(200, 30, 400) > middle);
  assert.strictEqual(logic.radiusFor(10, 30, 400), logic.MIN_RADIUS);
});

test("filter sorts from the highest typical price", function () {
  var groups = [
    makeGroup({ id: 0, area: "B", price_sq_yd: 100 }),
    makeGroup({ id: 1, area: "A", price_sq_yd: 300 }),
    makeGroup({ id: 2, area: "C", price_sq_yd: 200, purpose: "rent" }),
    makeGroup({ id: 3, area: "D", price_sq_yd: 300, type: "house" }),
    makeGroup({ id: 4, area: "E", price_sq_yd: 300 })
  ];
  var shown = logic.filterGroups(groups, "sale", "flat");
  assert.deepStrictEqual(shown.map(function (g) { return g.area; }), ["A", "E", "B"]);
  assert.strictEqual(logic.filterGroups(groups, "rent", "house").length, 0);
});

test("type buttons and the default type", function () {
  var groups = [];
  for (var i = 0; i < 5; i++) {
    groups.push(makeGroup({ id: i, type: "plot", area: "P" + i }));
  }
  for (var j = 0; j < 3; j++) {
    groups.push(makeGroup({ id: 10 + j, type: "house", area: "H" + j }));
  }
  groups.push(makeGroup({ id: 20, type: "flat", area: "F" }));
  groups.push(makeGroup({ id: 21, type: "flat", area: "FR", purpose: "rent" }));
  var types = logic.availableTypes(groups, "sale").map(function (t) { return t.type; });
  assert.deepStrictEqual(types, ["flat", "house", "plot"]);
  assert.strictEqual(logic.defaultType(groups, "sale"), "house");
  assert.strictEqual(logic.defaultType(groups, "rent"), "flat");
  assert.strictEqual(logic.pickType(groups, "sale", "plot"), "plot");
  assert.strictEqual(logic.pickType(groups, "rent", "plot"), "flat");
  assert.strictEqual(logic.defaultType([], "sale"), null);
});

test("find an area by name", function () {
  var groups = [makeGroup({ area: "Bahria Town" })];
  assert.strictEqual(logic.findByName(groups, "  bahria town ").area, "Bahria Town");
  assert.strictEqual(logic.findByName(groups, "bahria"), null);
  assert.strictEqual(logic.findByName(groups, ""), null);
});

test("bounds cover every point", function () {
  var groups = [
    makeGroup({ lon: 67.0, lat: 24.8 }),
    makeGroup({ lon: 67.4, lat: 25.1 })
  ];
  assert.deepStrictEqual(logic.boundsOf(groups), [[67.0, 24.8], [67.4, 25.1]]);
});

test("map points carry colour, size and id", function () {
  var groups = [
    makeGroup({ id: 7, area: "Low", price_sq_yd: 10, listings: 30 }),
    makeGroup({ id: 8, area: "High", price_sq_yd: 90, listings: 400 })
  ];
  var edges = logic.makeBreaks([10, 90], 5);
  var collection = logic.buildFeatures(groups, edges, { lowest: 30, highest: 400 });
  assert.strictEqual(collection.features.length, 2);
  assert.strictEqual(collection.features[0].properties.id, 7);
  assert.strictEqual(collection.features[0].properties.color, logic.COLORS[0]);
  assert.strictEqual(collection.features[1].properties.color, logic.COLORS[4]);
  assert.strictEqual(collection.features[1].properties.radius, logic.MAX_RADIUS);
  assert.deepStrictEqual(collection.features[0].geometry.coordinates, [67.1, 24.9]);
  assert.ok(
    collection.features[0].properties.sortKey > collection.features[1].properties.sortKey
  );
});

test("details for a sale group with growth and rent share", function () {
  var group = makeGroup({
    rent_share_pct: 4.35,
    rent_share_quality: "ok",
    rent_share_sale_n: 40,
    rent_share_rent_n: 25,
    growth_times: 1.98,
    growth_low: 1.88,
    growth_high: 2.01,
    growth_confidence: "high",
    growth_place: "Test Society",
    growth_wider: false
  });
  var info = logic.describeGroup(group, "2018-19");
  assert.strictEqual(info.title, "Test Society");
  assert.strictEqual(info.subtitle, "Flats for sale");
  assert.strictEqual(info.headline, "PKR 1 Lakh");
  assert.strictEqual(info.headlineLabel, "typical price for each sq yd");
  assert.strictEqual(info.rows[0].value, "PKR 80,000 and PKR 1.2 Lakh");
  assert.strictEqual(info.rows[1].value, "120 sq yd (1,080 sq ft)");
  assert.strictEqual(info.rows[2].value, "PKR 2.85 Crore");
  assert.strictEqual(info.rows[3].value, "50 listings");
  assert.strictEqual(info.rows[4].value, "12.3 km");
  assert.ok(info.notes[0].indexOf("about 4.4 percent") >= 0);
  assert.ok(info.notes[0].indexOf("40 sale and 25 rent listings") >= 0);
  assert.ok(info.notes[0].indexOf("rough") < 0);
  assert.ok(info.notes[1].indexOf("about 2.0 times as high as in 2018-19") >= 0);
  assert.ok(info.notes[1].indexOf("likely range 1.9 to 2.0 times") >= 0);
  assert.ok(info.notes[1].indexOf("not adjusted for inflation") >= 0);
  assert.ok(info.notes[1].indexOf("wider area") < 0);
});

test("details for rent, wider area, low confidence and few listings", function () {
  var group = makeGroup({
    purpose: "rent",
    price_sq_yd: 450,
    price_pkr: 210000,
    rent_share_pct: 3.1,
    rent_share_quality: "noisy",
    rent_share_sale_n: 12,
    rent_share_rent_n: 15,
    growth_times: 2.3,
    growth_low: 2.0,
    growth_high: 2.7,
    growth_confidence: "low",
    growth_place: "Big Area",
    growth_wider: true
  });
  var info = logic.describeGroup(group, "2018-19");
  assert.strictEqual(info.subtitle, "Flats for rent");
  assert.strictEqual(info.headlineLabel, "typical rent each month for each sq yd");
  assert.strictEqual(info.rows[2].label, "Typical rent each month");
  assert.strictEqual(info.rows[2].value, "PKR 2.1 Lakh");
  assert.ok(info.notes[0].indexOf("treat it as rough") >= 0);
  assert.ok(info.notes[1].indexOf("Asking rents are about 2.3 times") >= 0);
  assert.ok(info.notes[1].indexOf("wider area called Big Area") >= 0);
  assert.ok(info.notes[1].indexOf("little evidence") >= 0);
});

test("details when there is no comparison or rent share", function () {
  var plot = logic.describeGroup(makeGroup({ type: "plot", centre_km: null }), "2018-19");
  assert.strictEqual(plot.notes.length, 1);
  assert.strictEqual(plot.notes[0], "There is no 2018-19 comparison for this type.");
  assert.strictEqual(plot.rows.length, 4);
  var flat = logic.describeGroup(makeGroup({}), "2018-19");
  assert.ok(flat.notes[0].indexOf("enough older listings") >= 0);
});

if (process.exitCode) {
  console.error("Some JavaScript tests failed.");
} else {
  console.log("All " + passed + " JavaScript tests passed.");
}
