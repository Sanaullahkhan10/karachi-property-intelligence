// Tests for site/js/rent_buy_logic.js. Run with: node tests/js/rent_buy_logic_test.js
// The data below is made up. It is not listing data.
"use strict";

var assert = require("assert");
var path = require("path");
var rentBuy = require(path.join(__dirname, "..", "..", "site", "js", "rent_buy_logic.js"));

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
    area: "Area A", type: "flat", sale_listings: 40, rent_listings: 30,
    sale_per_sq_yd: 150000, rent_per_sq_yd: 500, size_sq_yd: 100
  };
  for (var key in values) {
    group[key] = values[key];
  }
  return group;
}

var OPTIONS = { salary: 200000, limitPct: 30, sizeSqYd: null, fewBelow: 20 };

function withOptions(values) {
  var options = {};
  for (var key in OPTIONS) {
    options[key] = OPTIONS[key];
  }
  for (var name in values) {
    options[name] = values[name];
  }
  return options;
}

test("years of rent is the price divided by one year of rent", function () {
  assert.strictEqual(rentBuy.yearsOfRent(makeGroup({})), 25);
  assert.strictEqual(rentBuy.yearsOfRent(makeGroup({ rent_per_sq_yd: 250 })), 50);
});

test("a group is few when one side has under 20 listings", function () {
  assert.strictEqual(rentBuy.isFew(makeGroup({}), 20), false);
  assert.strictEqual(rentBuy.isFew(makeGroup({ rent_listings: 20 }), 20), false);
  assert.strictEqual(rentBuy.isFew(makeGroup({ rent_listings: 19 }), 20), true);
  assert.strictEqual(rentBuy.isFew(makeGroup({ sale_listings: 12 }), 20), true);
  assert.strictEqual(rentBuy.isFew(makeGroup({ sale_listings: 12 }), null), true);
});

test("types, areas and the best area", function () {
  var groups = [
    makeGroup({ area: "Area B", sale_listings: 15, rent_listings: 90 }),
    makeGroup({ area: "Area A" }),
    makeGroup({ area: "Area C", type: "house" })
  ];
  var types = rentBuy.typesWithData(groups);
  assert.deepStrictEqual(types.map(function (item) { return item.type + item.count; }), ["flat2", "house1"]);
  var areas = rentBuy.areasFor(groups, "flat");
  assert.deepStrictEqual(areas.map(function (group) { return group.area; }), ["Area A", "Area B"]);
  assert.strictEqual(rentBuy.bestArea(groups, "flat").area, "Area A");
  assert.strictEqual(rentBuy.bestArea(groups, "plot"), null);
  assert.strictEqual(rentBuy.findGroup(groups, "Area C", "house").area, "Area C");
  assert.strictEqual(rentBuy.findGroup(groups, "Area C", "flat"), null);
});

test("the rent limit must be above 0 and at most 100", function () {
  assert.strictEqual(rentBuy.parseLimit("30"), 30);
  assert.strictEqual(rentBuy.parseLimit("12.5"), 12.5);
  assert.strictEqual(rentBuy.parseLimit("100"), 100);
  assert.strictEqual(rentBuy.parseLimit(""), null);
  assert.strictEqual(rentBuy.parseLimit("0"), null);
  assert.strictEqual(rentBuy.parseLimit("150"), null);
  assert.strictEqual(rentBuy.parseLimit("abc"), null);
});

test("the three cards with the typical size", function () {
  var result = rentBuy.describe(makeGroup({}), OPTIONS);
  assert.strictEqual(result.sizeNote, "Using the typical size here: 100 sq yd (900 sq ft).");
  assert.strictEqual(result.cards.length, 3);
  var first = result.cards[0];
  assert.strictEqual(first.headline, "The price equals about 25 years of rent");
  assert.strictEqual(first.status, null);
  assert.ok(first.lines[0].indexOf("PKR 150,000") >= 0);
  assert.ok(first.lines[2].indexOf("Based on 40 listings for sale and 30 for rent") === 0);
  var rent = result.cards[1];
  assert.strictEqual(rent.status.kind, "ok");
  assert.strictEqual(rent.status.text, "Within your limit");
  assert.ok(rent.headline.indexOf("PKR 50,000 each month, 25 percent of your salary") >= 0);
  assert.ok(rent.lines[0].indexOf("PKR 60,000 each month (30 percent of your salary)") >= 0);
  assert.ok(rent.lines[0].indexOf("120 sq yd (1,080 sq ft)") >= 0);
  var buy = result.cards[2];
  assert.ok(buy.headline.indexOf("PKR 1.5 Crore") >= 0);
  assert.ok(buy.headline.indexOf("6.3 years of your full salary") >= 0);
});

test("rent above the limit is shown as above", function () {
  var result = rentBuy.describe(makeGroup({}), withOptions({ limitPct: 20 }));
  assert.strictEqual(result.cards[1].status.kind, "high");
  assert.strictEqual(result.cards[1].status.text, "Above your limit");
  var bigger = rentBuy.describe(makeGroup({}), withOptions({ sizeSqYd: 200 }));
  assert.strictEqual(bigger.sizeNote, "Using your size: 200 sq yd (1,800 sq ft).");
  assert.strictEqual(bigger.cards[1].status.kind, "high");
});

test("a missing limit falls back to 30 percent", function () {
  var result = rentBuy.describe(makeGroup({}), withOptions({ limitPct: null }));
  assert.ok(result.cards[1].lines[0].indexOf("(30 percent of your salary)") >= 0);
});

test("few listings are marked on the first card", function () {
  var result = rentBuy.describe(makeGroup({ rent_listings: 12 }), OPTIONS);
  assert.strictEqual(result.cards[0].status.kind, "few");
  assert.ok(result.cards[0].lines[2].indexOf("Few listings: 40 for sale and 12 for rent") === 0);
});

test("without a salary the salary checks ask for it", function () {
  var result = rentBuy.describe(makeGroup({}), withOptions({ salary: null }));
  assert.strictEqual(result.cards[1].headline, "Enter your monthly salary to see this check.");
  assert.strictEqual(result.cards[2].headline, "Enter your monthly salary to see this check.");
  assert.strictEqual(result.cards[0].headline, "The price equals about 25 years of rent");
});

test("without any size the checks ask for a size", function () {
  var result = rentBuy.describe(makeGroup({ size_sq_yd: null }), OPTIONS);
  assert.ok(result.sizeNote.indexOf("No typical size is known") === 0);
  assert.strictEqual(
    result.cards[1].headline, "Enter a size to compare the typical rent with your limit."
  );
  assert.strictEqual(result.cards[1].lines.length, 1);
  assert.strictEqual(result.cards[2].headline, "Enter a size to see the typical price for it.");
});

test("the typical size of a type is the median of its area sizes", function () {
  var groups = [
    makeGroup({ area: "Area A", size_sq_yd: 100 }),
    makeGroup({ area: "Area B", size_sq_yd: null }),
    makeGroup({ area: "Area D", size_sq_yd: 300 }),
    makeGroup({ area: "Area H", type: "house", size_sq_yd: 900 })
  ];
  assert.strictEqual(rentBuy.citySize(groups, "flat"), 200);
  assert.strictEqual(rentBuy.citySize(groups, "house"), 900);
  assert.strictEqual(rentBuy.citySize(groups, "portion"), null);
  assert.strictEqual(rentBuy.citySize([], "flat"), null);
});

test("an area without a size uses the typical size of its type and says so", function () {
  var group = makeGroup({ size_sq_yd: null });
  var result = rentBuy.describe(group, withOptions({ fallbackSize: 150 }));
  assert.ok(result.sizeNote.indexOf("No typical size is known for this area, so this uses") === 0);
  assert.ok(result.sizeNote.indexOf("typical size for flats across Karachi: 150 sq yd (1,350 sq ft)") >= 0);
  assert.ok(result.cards[1].headline.indexOf("PKR 75,000 each month, 37.5 percent") >= 0);
  assert.strictEqual(result.cards[1].status.kind, "high");
  assert.ok(result.cards[2].headline.indexOf("150 sq yd (1,350 sq ft)") >= 0);
});

test("the size of the person and of the area come before the typical size of the type", function () {
  var own = rentBuy.describe(makeGroup({}), withOptions({ fallbackSize: 150 }));
  assert.strictEqual(own.sizeNote, "Using the typical size here: 100 sq yd (900 sq ft).");
  var given = rentBuy.describe(makeGroup({ size_sq_yd: null }), withOptions({ sizeSqYd: 80, fallbackSize: 150 }));
  assert.strictEqual(given.sizeNote, "Using your size: 80 sq yd (720 sq ft).");
});

if (process.exitCode) {
  console.error("Some rent or buy JavaScript tests failed.");
} else {
  console.log("All " + passed + " rent or buy JavaScript tests passed.");
}
