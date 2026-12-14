// Tests for site/js/budget_logic.js. Run with: node tests/js/budget_logic_test.js
// The data below is made up. It is not listing data.
"use strict";

var assert = require("assert");
var path = require("path");
var budget = require(path.join(__dirname, "..", "..", "site", "js", "budget_logic.js"));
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

function near(actual, expected, tolerance) {
  assert.ok(Math.abs(actual - expected) < tolerance, actual + " is not close to " + expected);
}

function makeGroup(values) {
  var group = {
    area: "Area A", purpose: "sale", type: "flat", listings: 100, size_sq_yd: 100,
    low_sq_yd: 80000, price_sq_yd: 100000, high_sq_yd: 125000
  };
  for (var key in values) {
    group[key] = values[key];
  }
  return group;
}

var AREA_A = makeGroup({});
var AREA_B = makeGroup({
  area: "Area B", listings: 40, low_sq_yd: 60000, price_sq_yd: 70000, high_sq_yd: 85000
});
var AREA_C = makeGroup({
  area: "Area C", listings: 60, low_sq_yd: 150000, price_sq_yd: 180000, high_sq_yd: 220000
});

test("error function matches known values", function () {
  near(budget.erf(0.5), 0.5204998778130465, 1e-12);
  near(budget.erf(1), 0.8427007929497149, 1e-12);
  near(budget.erf(-1), -0.8427007929497149, 1e-12);
  near(budget.erf(2), 0.9953222650189527, 1e-12);
  near(budget.erf(3), 0.9999779095030014, 1e-12);
  near(budget.normalCdf(0), 0.5, 1e-12);
  near(budget.normalCdf(1.96), 0.9750021048517795, 1e-9);
});

test("near budget share is 0 for missing or wrong values", function () {
  assert.strictEqual(budget.nearBudgetShare(100000, null, 100000, 125000), 0);
  assert.strictEqual(budget.nearBudgetShare(0, 80000, 100000, 125000), 0);
  assert.strictEqual(budget.nearBudgetShare(100000, 80000, NaN, 125000), 0);
  var share = budget.nearBudgetShare(100000, 80000, 100000, 125000);
  assert.ok(share > 0.3 && share < 0.4);
});

test("fit label follows the budget against the low, middle and high price", function () {
  assert.strictEqual(budget.fitLabel(7999, 8000, 10000, 12000), null);
  assert.strictEqual(budget.fitLabel(8000, 8000, 10000, 12000), "tight");
  assert.strictEqual(budget.fitLabel(10000, 8000, 10000, 12000), "fits");
  assert.strictEqual(budget.fitLabel(12000, 8000, 10000, 12000), "comfortable");
  assert.strictEqual(budget.fitLabel(9000, null, 10000, 12000), null);
});

test("rank scores share the average rank for equal values", function () {
  assert.deepStrictEqual(budget.rankScores([0, 5, 5, 10]), [0, 0.5, 0.5, 1]);
  assert.deepStrictEqual(budget.rankScores([7]), [0.5]);
  assert.deepStrictEqual(budget.rankScores([]), []);
});

test("match areas leaves out areas above the budget and orders the rest", function () {
  var rows = budget.matchAreas([AREA_C, AREA_B, AREA_A], 10000000, null);
  assert.deepStrictEqual(rows.map(function (row) { return row.area; }), ["Area A", "Area B"]);
  assert.strictEqual(rows[0].fit, "fits");
  assert.strictEqual(rows[1].fit, "comfortable");
  assert.strictEqual(logic.roundHalfUp(rows[0].nearEstimate, 0), 36);
  assert.strictEqual(logic.roundHalfUp(rows[1].nearEstimate, 0), 17);
  assert.strictEqual(rows[0].sizeUsed, 100);
});

test("a given size replaces the typical size of every area", function () {
  assert.strictEqual(budget.matchAreas([AREA_A, AREA_B], 10000000, 200).length, 0);
  var rows = budget.matchAreas([AREA_A, AREA_B], 30000000, 200);
  assert.strictEqual(rows.length, 2);
  assert.strictEqual(rows[0].sizeUsed, 200);
  assert.strictEqual(rows[0].priceMid, 20000000);
});

test("a tiny estimate counts as zero and ties go to more listings", function () {
  var rows = budget.matchAreas([AREA_A, AREA_B], 90000000, null);
  assert.strictEqual(rows[0].nearEstimate, 0);
  assert.strictEqual(rows[0].area, "Area A");
});

test("cheapest option names the lowest usual price", function () {
  var cheapest = budget.cheapestOption([AREA_A, AREA_B, AREA_C], 200);
  assert.strictEqual(cheapest.area, "Area B");
  assert.strictEqual(cheapest.priceLow, 12000000);
  assert.strictEqual(budget.cheapestOption([], null), null);
});

test("square yards bought at the middle, high and low price", function () {
  var bought = budget.sqYdBought(10000000, AREA_A);
  near(bought.middle, 100, 1e-9);
  near(bought.fewest, 80, 1e-9);
  near(bought.most, 125, 1e-9);
});

test("amounts and sizes are turned into PKR and sq yd", function () {
  assert.strictEqual(budget.toPkr("3", "crore"), 30000000);
  assert.strictEqual(budget.toPkr("1.5", "lakh"), 150000);
  assert.strictEqual(budget.toPkr("80", "thousand"), 80000);
  assert.strictEqual(budget.toPkr("", "crore"), null);
  assert.strictEqual(budget.toPkr("-2", "crore"), null);
  assert.strictEqual(budget.toPkr("abc", "lakh"), null);
  assert.strictEqual(budget.toPkr("3", "marla"), null);
  assert.strictEqual(budget.toSqYd("1800", "sqft"), 200);
  assert.strictEqual(budget.toSqYd("120", "sqyd"), 120);
  assert.strictEqual(budget.toSqYd("", "sqyd"), null);
  assert.strictEqual(budget.toSqYd("0", "sqyd"), null);
  assert.strictEqual(budget.toSqYd("5", "marla"), null);
});

test("typical size is the median and the size warning is plain", function () {
  assert.strictEqual(budget.typicalSize([AREA_A, makeGroup({ size_sq_yd: 300 })]), 200);
  assert.strictEqual(budget.typicalSize([AREA_A, AREA_B, makeGroup({ size_sq_yd: 900 })]), 100);
  assert.strictEqual(budget.typicalSize([]), null);
  assert.strictEqual(budget.sizeWarning(150, 100, "flats"), "");
  assert.strictEqual(budget.sizeWarning(null, 100, "flats"), "");
  assert.ok(budget.sizeWarning(40, 100, "flats").indexOf("far from the typical size for flats") >= 0);
  assert.ok(budget.sizeWarning(250, 100, "flats").indexOf("100 sq yd (900 sq ft)") >= 0);
});

test("result wording for a sale and for a rent", function () {
  var rows = budget.matchAreas([AREA_A], 10000000, null);
  var sale = budget.describeResult(rows[0], 10000000, "sale", false);
  assert.strictEqual(sale.fitText, "Fits well");
  assert.strictEqual(sale.facts[0].label, "Usual price for 100 sq yd (900 sq ft)");
  assert.strictEqual(sale.facts[0].value, "PKR 80 Lakh to 1.25 Crore (middle 1 Crore)");
  assert.strictEqual(sale.facts[1].label, "Your budget buys about");
  assert.strictEqual(sale.facts[1].value, "100 sq yd (900 sq ft), from 80 to 125 sq yd");
  assert.strictEqual(sale.facts[2].value, "the typical size here");
  assert.ok(sale.facts[3].value.indexOf("About 36 listings are priced from 70 to 100 percent") === 0);
  assert.strictEqual(sale.facts[4].value, "100 listings");
  var rent = budget.describeResult(rows[0], 10000000, "rent", true);
  assert.ok(rent.facts[0].label.indexOf("Usual rent each month for") === 0);
  assert.strictEqual(rent.facts[1].label, "Your budget pays for about");
  assert.strictEqual(rent.facts[2].value, "the size you entered");
});

test("wording when no listing is close to the budget", function () {
  var rows = budget.matchAreas([AREA_A], 90000000, null);
  var info = budget.describeResult(rows[0], 90000000, "sale", false);
  assert.strictEqual(info.facts[3].value, "No listings are estimated close to your budget");
});

if (process.exitCode) {
  console.error("Some budget JavaScript tests failed.");
} else {
  console.log("All " + passed + " budget JavaScript tests passed.");
}
