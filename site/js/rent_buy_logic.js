/*
  KHI Atlas: logic of the rent or buy page.
  The main number is the years of rent that equal the price:
  price for each sq yd / (12 x monthly rent for each sq yd), same area and type.
  These functions need no browser, so Node can test them (tests/js).
*/
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory(require("./khi_logic.js"), require("./budget_logic.js"));
  } else {
    root.KhiRentBuy = factory(root.KhiLogic, root.KhiBudget);
  }
})(typeof self !== "undefined" ? self : this, function (logic, budget) {
  "use strict";

  var MONTHS = 12;
  var DEFAULT_LIMIT_PCT = 30;
  var DEFAULT_FEW_BELOW = 20;

  function isPositive(value) {
    return typeof value === "number" && isFinite(value) && value > 0;
  }

  // The types that have data, in the page order, with the number of areas.
  function typesWithData(groups) {
    var counts = {};
    groups.forEach(function (group) {
      counts[group.type] = (counts[group.type] || 0) + 1;
    });
    var result = [];
    logic.TYPE_ORDER.forEach(function (type) {
      if (counts[type]) {
        result.push({ type: type, label: logic.typeLabel(type), count: counts[type] });
      }
    });
    return result;
  }

  // The groups of one type, by area name.
  function areasFor(groups, type) {
    var list = groups.filter(function (group) {
      return group.type === type;
    });
    list.sort(function (a, b) {
      if (a.area === b.area) {
        return 0;
      }
      return a.area < b.area ? -1 : 1;
    });
    return list;
  }

  function findGroup(groups, area, type) {
    for (var i = 0; i < groups.length; i++) {
      if (groups[i].area === area && groups[i].type === type) {
        return groups[i];
      }
    }
    return null;
  }

  // The area with the most listings on its thinner side: a good first choice.
  function bestArea(groups, type) {
    var best = null;
    var bestCount = -1;
    areasFor(groups, type).forEach(function (group) {
      var count = Math.min(group.sale_listings, group.rent_listings);
      if (count > bestCount) {
        best = group;
        bestCount = count;
      }
    });
    return best;
  }

  // Typical size of a type over all its areas (median of the area sizes), or null.
  function citySize(groups, type) {
    return budget.typicalSize(areasFor(groups, type));
  }

  function yearsOfRent(group) {
    return group.sale_per_sq_yd / (MONTHS * group.rent_per_sq_yd);
  }

  function isFew(group, fewBelow) {
    var limit = isPositive(fewBelow) ? fewBelow : DEFAULT_FEW_BELOW;
    return group.sale_listings < limit || group.rent_listings < limit;
  }

  // The rent limit in percent of the salary: a number above 0 up to 100, otherwise null.
  function parseLimit(text) {
    var number = Number(text);
    if (String(text).trim() === "" || !isPositive(number) || number > 100) {
      return null;
    }
    return number;
  }

  function rentOrBuyCard(group, fewBelow) {
    var years = yearsOfRent(group);
    var yearlyRent = group.rent_per_sq_yd * MONTHS;
    var yieldPct = (yearlyRent / group.sale_per_sq_yd) * 100;
    var few = isFew(group, fewBelow);
    var lines = [
      "Price for each sq yd: PKR " + logic.formatNumber(group.sale_per_sq_yd) +
        ". Rent for each sq yd: PKR " + logic.formatNumber(group.rent_per_sq_yd) +
        " each month (PKR " + logic.formatNumber(yearlyRent) + " each year).",
      "Rent for one year is about " + logic.formatDecimal(yieldPct, 1) +
        " percent of the price. A bigger number of years means buying costs more " +
        "compared with renting."
    ];
    if (few) {
      lines.push(
        "Few listings: " + logic.formatNumber(group.sale_listings) + " for sale and " +
        logic.formatNumber(group.rent_listings) + " for rent, so treat this number as rough."
      );
    } else {
      lines.push(
        "Based on " + logic.formatNumber(group.sale_listings) + " listings for sale and " +
        logic.formatNumber(group.rent_listings) + " for rent."
      );
    }
    return {
      title: "Rent or buy",
      headline: "The price equals about " + logic.formatDecimal(years, 1) + " years of rent",
      status: few ? { kind: "few", text: "Few listings" } : null,
      lines: lines
    };
  }

  function rentCard(group, salary, limitPct, size) {
    var card = { title: "Rent check", headline: "", status: null, lines: [] };
    if (salary === null) {
      card.headline = "Enter your monthly salary to see this check.";
      return card;
    }
    var maxRent = (salary * limitPct) / 100;
    var space = maxRent / group.rent_per_sq_yd;
    card.lines.push(
      "Your limit is PKR " + logic.formatMoney(maxRent) + " each month (" +
      logic.formatDecimal(limitPct, 1) + " percent of your salary). At the typical rent " +
      "here that pays for about " + budget.sizeText(space) + "."
    );
    if (size === null) {
      card.headline = "Enter a size to compare the typical rent with your limit.";
      return card;
    }
    var rent = group.rent_per_sq_yd * size;
    var share = (rent / salary) * 100;
    card.headline = "Typical rent for " + budget.sizeText(size) + " is PKR " +
      logic.formatMoney(rent) + " each month, " + logic.formatDecimal(share, 1) +
      " percent of your salary";
    card.status = rent <= maxRent
      ? { kind: "ok", text: "Within your limit" }
      : { kind: "high", text: "Above your limit" };
    return card;
  }

  function buyCard(group, salary, size) {
    var card = { title: "Buy check", headline: "", status: null, lines: [] };
    if (salary === null) {
      card.headline = "Enter your monthly salary to see this check.";
      return card;
    }
    if (size === null) {
      card.headline = "Enter a size to see the typical price for it.";
      return card;
    }
    var price = group.sale_per_sq_yd * size;
    var years = price / (MONTHS * salary);
    card.headline = "Typical price for " + budget.sizeText(size) + " is PKR " +
      logic.formatMoney(price) + ", about " + logic.formatDecimal(years, 1) +
      " years of your full salary";
    card.lines.push(
      "This counts all of your salary and none of your other costs. Loans, taxes and " +
      "fees are not included."
    );
    return card;
  }

  // options: salary (PKR a month or null), limitPct, sizeSqYd (or null), fewBelow,
  // fallbackSize (typical size of the type over all areas, or null).
  function describe(group, options) {
    var salary = isPositive(options.salary) ? options.salary : null;
    var limitPct = isPositive(options.limitPct) ? options.limitPct : DEFAULT_LIMIT_PCT;
    // The size comes from the person, then from the area, then from the whole type.
    var size = null;
    var sizeNote;
    if (isPositive(options.sizeSqYd)) {
      size = options.sizeSqYd;
      sizeNote = "Using your size: " + budget.sizeText(size) + ".";
    } else if (isPositive(group.size_sq_yd)) {
      size = group.size_sq_yd;
      sizeNote = "Using the typical size here: " + budget.sizeText(size) + ".";
    } else if (isPositive(options.fallbackSize)) {
      size = options.fallbackSize;
      sizeNote = "No typical size is known for this area, so this uses the typical size " +
        "for " + logic.typeLabel(group.type).toLowerCase() + " across Karachi: " +
        budget.sizeText(size) + ". Enter a size to use your own.";
    } else {
      sizeNote = "No typical size is known for this area. Enter a size to compare " +
        "rent and price with your salary.";
    }
    return {
      sizeNote: sizeNote,
      cards: [
        rentOrBuyCard(group, options.fewBelow),
        rentCard(group, salary, limitPct, size),
        buyCard(group, salary, size)
      ]
    };
  }

  return {
    DEFAULT_LIMIT_PCT: DEFAULT_LIMIT_PCT,
    DEFAULT_FEW_BELOW: DEFAULT_FEW_BELOW,
    typesWithData: typesWithData,
    areasFor: areasFor,
    findGroup: findGroup,
    bestArea: bestArea,
    citySize: citySize,
    yearsOfRent: yearsOfRent,
    isFew: isFew,
    parseLimit: parseLimit,
    describe: describe
  };
});
