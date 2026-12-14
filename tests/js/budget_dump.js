// Prints the budget explorer result for one case as JSON. Used by tests/test_budget_match.py.
// Usage: node tests/js/budget_dump.js <map_data.json> <purpose> <type> <budget> [size]
"use strict";

var fs = require("fs");
var path = require("path");
var logic = require(path.join(__dirname, "..", "..", "site", "js", "khi_logic.js"));
var budget = require(path.join(__dirname, "..", "..", "site", "js", "budget_logic.js"));

var args = process.argv.slice(2);
var data = JSON.parse(fs.readFileSync(args[0], "utf8"));
var groups = logic.filterGroups(data.groups, args[1], args[2]);
var size = args.length > 4 ? Number(args[4]) : null;
var rows = budget.matchAreas(groups, Number(args[3]), size);
var out = rows.map(function (row) {
  return {
    area: row.area,
    fit: row.fit,
    size: row.sizeUsed,
    low: logic.roundHalfUp(row.priceLow, 0),
    mid: logic.roundHalfUp(row.priceMid, 0),
    high: logic.roundHalfUp(row.priceHigh, 0),
    near: logic.roundHalfUp(row.nearEstimate, 0)
  };
});
console.log(JSON.stringify(out));
