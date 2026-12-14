/*
  KHI Atlas: logic of the budget explorer.
  It follows the same fit rules as src/recommender.py and src/availability.py.
  A test (tests/test_budget_match.py) checks that Python and this file give the same list.
  These functions need no browser, so Node can test them (tests/js).
*/
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory(require("./khi_logic.js"));
  } else {
    root.KhiBudget = factory(root.KhiLogic);
  }
})(typeof self !== "undefined" ? self : this, function (logic) {
  "use strict";

  // Same numbers as src/availability.py ("close to the budget" = 70 to 100 percent of it).
  var LOWER_SHARE = 0.7;
  var IQR_IN_SIGMAS = 1.349;
  var MIN_NEAR_LISTINGS = 0.5;
  var MIN_SIGMA = 0.05;
  var NEUTRAL_SCORE = 0.5;
  var SQ_FT_PER_SQ_YD = 9;
  // A size is far from the typical size when it is below half or above twice of it.
  var FAR_FACTOR = 2;

  var MONEY_UNITS = { thousand: 1000, lakh: 100000, crore: 10000000 };
  var SIZE_UNITS = { sqyd: 1, sqft: 1 / SQ_FT_PER_SQ_YD };
  var FIT_TEXT = { tight: "Tight fit", fits: "Fits well", comfortable: "Comfortable" };

  function isPositive(value) {
    return typeof value === "number" && isFinite(value) && value > 0;
  }

  // Error function. A series for small x and a continued fraction for large x.
  function erf(x) {
    var sign = x < 0 ? -1 : 1;
    var a = Math.abs(x);
    var piRoot = Math.sqrt(Math.PI);
    if (a < 2) {
      var term = a;
      var sum = a;
      for (var n = 1; n < 80; n++) {
        term = (-term * a * a) / n;
        sum += term / (2 * n + 1);
      }
      return (sign * 2 * sum) / piRoot;
    }
    var fraction = a;
    for (var k = 80; k >= 1; k--) {
      fraction = a + k / 2 / fraction;
    }
    return sign * (1 - Math.exp(-a * a) / (piRoot * fraction));
  }

  function normalCdf(z) {
    return 0.5 * (1 + erf(z / Math.sqrt(2)));
  }

  // Share (0 to 1) of an area's listings priced from 70 to 100 percent of the budget.
  function nearBudgetShare(budgetPerSqYd, p25, median, p75) {
    var values = [budgetPerSqYd, p25, median, p75];
    for (var i = 0; i < values.length; i++) {
      if (!isPositive(values[i])) {
        return 0;
      }
    }
    var sigma = Math.max((Math.log(p75) - Math.log(p25)) / IQR_IN_SIGMAS, MIN_SIGMA);
    var upper = (Math.log(budgetPerSqYd) - Math.log(median)) / sigma;
    var lower = (Math.log(budgetPerSqYd * LOWER_SHARE) - Math.log(median)) / sigma;
    return normalCdf(upper) - normalCdf(lower);
  }

  // null when the budget is below the low price, otherwise tight, fits or comfortable.
  function fitLabel(budget, low, mid, high) {
    if (!isPositive(low) || !isPositive(mid) || !isPositive(high)) {
      return null;
    }
    if (budget < low) {
      return null;
    }
    if (budget < mid) {
      return "tight";
    }
    if (budget < high) {
      return "fits";
    }
    return "comfortable";
  }

  // Rank scores from 0 (worst) to 1 (best). Equal values share the average rank.
  function rankScores(values) {
    var count = values.length;
    if (count < 2) {
      return values.map(function () {
        return NEUTRAL_SCORE;
      });
    }
    return values.map(function (value) {
      var below = 0;
      var equal = 0;
      for (var i = 0; i < count; i++) {
        if (values[i] < value) {
          below += 1;
        } else if (values[i] === value) {
          equal += 1;
        }
      }
      var rank = below + (equal + 1) / 2;
      return (rank - 1) / (count - 1);
    });
  }

  // Areas of one purpose and type for a budget (PKR) and an optional size (sq yd).
  function matchAreas(groups, budget, sizeSqYd) {
    var rows = [];
    for (var i = 0; i < groups.length; i++) {
      var group = groups[i];
      var size = isPositive(sizeSqYd) ? sizeSqYd : group.size_sq_yd;
      if (!isPositive(size)) {
        continue;
      }
      var low = group.low_sq_yd * size;
      var mid = group.price_sq_yd * size;
      var high = group.high_sq_yd * size;
      var fit = fitLabel(budget, low, mid, high);
      if (fit === null) {
        continue;
      }
      var share = nearBudgetShare(
        budget / size, group.low_sq_yd, group.price_sq_yd, group.high_sq_yd
      );
      var near = group.listings * share;
      rows.push({
        group: group,
        area: group.area,
        sizeUsed: size,
        priceLow: low,
        priceMid: mid,
        priceHigh: high,
        fit: fit,
        nearEstimate: near >= MIN_NEAR_LISTINGS ? near : 0
      });
    }
    var scores = rankScores(rows.map(function (row) {
      return row.nearEstimate;
    }));
    for (var j = 0; j < rows.length; j++) {
      rows[j].score = scores[j];
    }
    // Best score first, then more listings, then area name.
    rows.sort(function (a, b) {
      if (b.score !== a.score) {
        return b.score - a.score;
      }
      if (b.group.listings !== a.group.listings) {
        return b.group.listings - a.group.listings;
      }
      return a.area < b.area ? -1 : 1;
    });
    return rows;
  }

  // The lowest usual price among all areas, for the message when nothing fits.
  function cheapestOption(groups, sizeSqYd) {
    var best = null;
    for (var i = 0; i < groups.length; i++) {
      var size = isPositive(sizeSqYd) ? sizeSqYd : groups[i].size_sq_yd;
      if (!isPositive(size) || !isPositive(groups[i].low_sq_yd)) {
        continue;
      }
      var low = groups[i].low_sq_yd * size;
      if (best === null || low < best.priceLow) {
        best = { area: groups[i].area, priceLow: low };
      }
    }
    return best;
  }

  // Square yards the budget buys at the middle price, and at the high and low price.
  function sqYdBought(budget, group) {
    return {
      middle: budget / group.price_sq_yd,
      fewest: budget / group.high_sq_yd,
      most: budget / group.low_sq_yd
    };
  }

  // Typical size of a type: the median of the area sizes.
  function typicalSize(groups) {
    var sizes = [];
    for (var i = 0; i < groups.length; i++) {
      if (isPositive(groups[i].size_sq_yd)) {
        sizes.push(groups[i].size_sq_yd);
      }
    }
    if (sizes.length === 0) {
      return null;
    }
    sizes.sort(function (a, b) {
      return a - b;
    });
    var half = Math.floor(sizes.length / 2);
    return sizes.length % 2 ? sizes[half] : (sizes[half - 1] + sizes[half]) / 2;
  }

  function sizeText(sqYd) {
    return logic.formatNumber(sqYd) + " sq yd (" +
      logic.formatNumber(sqYd * SQ_FT_PER_SQ_YD) + " sq ft)";
  }

  // A plain warning when the wanted size is far from the typical size, otherwise "".
  function sizeWarning(sizeSqYd, typical, typeName) {
    if (!isPositive(sizeSqYd) || !isPositive(typical)) {
      return "";
    }
    if (sizeSqYd < typical / FAR_FACTOR || sizeSqYd > typical * FAR_FACTOR) {
      return "Your size is far from the typical size for " + typeName + " (" +
        sizeText(typical) + "). Prices for sizes like this are less certain.";
    }
    return "";
  }

  // Amount and unit to PKR. Returns null for an empty or wrong amount.
  function toPkr(amount, unit) {
    var number = Number(amount);
    if (!isPositive(number) || !MONEY_UNITS[unit]) {
      return null;
    }
    return number * MONEY_UNITS[unit];
  }

  // Size and unit to sq yd. Returns null when empty. Marla and Kanal are not offered.
  function toSqYd(size, unit) {
    var number = Number(size);
    if (String(size).trim() === "" || !isPositive(number) || !SIZE_UNITS[unit]) {
      return null;
    }
    return number * SIZE_UNITS[unit];
  }

  function rangeText(low, high) {
    return "PKR " + logic.formatMoney(low) + " to " + logic.formatMoney(high);
  }

  // All wording for one result card.
  function describeResult(row, budget, purpose, sizeGiven) {
    var bought = sqYdBought(budget, row.group);
    var isRent = purpose === "rent";
    var nearCount = logic.roundHalfUp(row.nearEstimate, 0);
    var nearText = nearCount >= 1
      ? "About " + logic.formatNumber(nearCount) + (nearCount === 1 ? " listing is" : " listings are") +
        " priced from 70 to 100 percent of your budget"
      : "No listings are estimated close to your budget";
    return {
      name: row.area,
      fit: row.fit,
      fitText: FIT_TEXT[row.fit],
      facts: [
        {
          label: (isRent ? "Usual rent each month for " : "Usual price for ") + sizeText(row.sizeUsed),
          value: rangeText(row.priceLow, row.priceHigh) + " (middle " + logic.formatMoney(row.priceMid) + ")"
        },
        {
          label: isRent ? "Your budget pays for about" : "Your budget buys about",
          value: sizeText(bought.middle) + ", from " + logic.formatNumber(bought.fewest) +
            " to " + logic.formatNumber(bought.most) + " sq yd"
        },
        { label: "Size used", value: sizeGiven ? "the size you entered" : "the typical size here" },
        { label: "Close to your budget", value: nearText },
        { label: "Numbers come from", value: logic.formatNumber(row.group.listings) + " listings" }
      ]
    };
  }

  return {
    FIT_TEXT: FIT_TEXT,
    erf: erf,
    normalCdf: normalCdf,
    nearBudgetShare: nearBudgetShare,
    fitLabel: fitLabel,
    rankScores: rankScores,
    matchAreas: matchAreas,
    cheapestOption: cheapestOption,
    sqYdBought: sqYdBought,
    typicalSize: typicalSize,
    sizeText: sizeText,
    sizeWarning: sizeWarning,
    toPkr: toPkr,
    toSqYd: toSqYd,
    describeResult: describeResult
  };
});
