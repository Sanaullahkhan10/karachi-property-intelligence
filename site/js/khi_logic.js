/*
  KHI Atlas: helper functions for the price map.
  These functions need no browser, so Node can test them (tests/js).
*/
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.KhiLogic = factory();
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var TYPE_ORDER = ["flat", "house", "portion", "plot", "other"];
  var HOME_TYPES = ["flat", "house", "portion"];
  var TYPE_LABELS = {
    flat: "Flats",
    house: "Houses",
    portion: "House portions",
    plot: "Plots",
    other: "Other types"
  };
  var PURPOSE_LABELS = { sale: "Buy", rent: "Rent" };

  // Five colours from light to dark (a colour blind safe blue and green scale).
  var COLORS = ["#ffffcc", "#a1dab4", "#41b6c4", "#2c7fb8", "#253494"];
  var CLASS_COUNT = 5;
  var MIN_RADIUS = 5;
  var MAX_RADIUS = 17;
  var SQ_FT_PER_SQ_YD = 9;

  function isNumber(value) {
    return typeof value === "number" && isFinite(value);
  }

  // Round half up for positive numbers (the small extra amount avoids float noise).
  function roundHalfUp(value, digits) {
    var factor = Math.pow(10, digits);
    return Math.floor(value * factor + 0.5 + 1e-9) / factor;
  }

  function addCommas(text) {
    return text.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  }

  function formatNumber(value) {
    if (!isNumber(value)) {
      return "not available";
    }
    return addCommas(String(roundHalfUp(value, 0)));
  }

  // Fixed number of decimals, for example 4.30.
  function formatFixed(value, digits) {
    if (!isNumber(value)) {
      return "not available";
    }
    return roundHalfUp(value, digits).toFixed(digits);
  }

  // Up to some decimals without trailing zeros, for example 2.1 or 3.
  function formatDecimal(value, digits) {
    var text = formatFixed(value, digits);
    if (text.indexOf(".") >= 0) {
      text = text.replace(/0+$/, "").replace(/\.$/, "");
    }
    return text;
  }

  // Money in Lakh and Crore. 1 Lakh = 100,000 and 1 Crore = 10,000,000.
  function formatMoney(value) {
    if (!isNumber(value)) {
      return "not available";
    }
    var lakhRounded = roundHalfUp(value / 100000, 2);
    if (lakhRounded >= 100) {
      return formatDecimal(value / 10000000, 2) + " Crore";
    }
    if (lakhRounded >= 1) {
      return formatDecimal(value / 100000, 2) + " Lakh";
    }
    return formatNumber(value);
  }

  function formatPkr(value) {
    if (!isNumber(value)) {
      return "not available";
    }
    return "PKR " + formatMoney(value);
  }

  function typeLabel(type) {
    return TYPE_LABELS[type] || type;
  }

  function groupTitle(group) {
    return typeLabel(group.type) + (group.purpose === "rent" ? " for rent" : " for sale");
  }

  // Colour classes: edges are the first value of each class after the first one.
  function makeBreaks(values, classCount) {
    var sorted = [];
    for (var i = 0; i < values.length; i++) {
      if (isNumber(values[i])) {
        sorted.push(values[i]);
      }
    }
    sorted.sort(function (a, b) {
      return a - b;
    });
    var total = sorted.length;
    var wanted = Math.min(classCount, total);
    var edges = [];
    for (var k = 1; k < wanted; k++) {
      var edge = sorted[Math.min(total - 1, Math.floor((k * total) / wanted))];
      var previous = edges.length === 0 ? sorted[0] : edges[edges.length - 1];
      // An edge must be higher than the one before, or a class would stay empty.
      if (edge > previous) {
        edges.push(edge);
      }
    }
    return edges;
  }

  function classIndex(value, edges) {
    var index = 0;
    for (var i = 0; i < edges.length; i++) {
      if (value >= edges[i]) {
        index = i + 1;
      }
    }
    return index;
  }

  // With fewer classes than colours, spread the colours over the whole scale.
  function colorFor(index, classTotal) {
    if (classTotal <= 1) {
      return COLORS[2];
    }
    var slot = Math.floor((index * (COLORS.length - 1)) / (classTotal - 1) + 0.5);
    return COLORS[slot];
  }

  // Two money amounts as one range. When both use the same unit, name it once:
  // "1.1 to 1.85 Lakh" instead of "1.1 Lakh to 1.85 Lakh".
  function moneyRange(low, high) {
    var lowText = formatMoney(low);
    var highText = formatMoney(high);
    var lowParts = lowText.split(" ");
    var highParts = highText.split(" ");
    if (lowParts.length === 2 && highParts.length === 2 && lowParts[1] === highParts[1]) {
      return lowParts[0] + " to " + highText;
    }
    return lowText + " to " + highText;
  }

  function rangeLabel(entry) {
    if (entry.low === null && entry.high === null) {
      return "All areas in this view";
    }
    if (entry.low === null) {
      return "Under " + formatPkr(entry.high);
    }
    if (entry.high === null) {
      return formatPkr(entry.low) + " and above";
    }
    return "PKR " + moneyRange(entry.low, entry.high);
  }

  // One entry per colour class, from the lowest to the highest price.
  function legendEntries(values, edges) {
    var total = edges.length + 1;
    var counts = [];
    for (var i = 0; i < total; i++) {
      counts.push(0);
    }
    for (var j = 0; j < values.length; j++) {
      if (isNumber(values[j])) {
        counts[classIndex(values[j], edges)] += 1;
      }
    }
    var entries = [];
    for (var k = 0; k < total; k++) {
      var entry = {
        color: colorFor(k, total),
        low: k === 0 ? null : edges[k - 1],
        high: k === total - 1 ? null : edges[k],
        count: counts[k]
      };
      entry.label = rangeLabel(entry);
      entries.push(entry);
    }
    return entries;
  }

  // Circle size follows the number of listings, the same scale in every view.
  function radiusFor(listings, lowest, highest) {
    if (!isNumber(listings) || highest <= lowest) {
      return roundHalfUp((MIN_RADIUS + MAX_RADIUS) / 2, 1);
    }
    var share = (Math.sqrt(listings) - Math.sqrt(lowest)) /
      (Math.sqrt(highest) - Math.sqrt(lowest));
    share = Math.max(0, Math.min(1, share));
    return roundHalfUp(MIN_RADIUS + share * (MAX_RADIUS - MIN_RADIUS), 1);
  }

  function listingRange(groups) {
    var lowest = Infinity;
    var highest = -Infinity;
    for (var i = 0; i < groups.length; i++) {
      lowest = Math.min(lowest, groups[i].listings);
      highest = Math.max(highest, groups[i].listings);
    }
    if (groups.length === 0) {
      return { lowest: 0, highest: 0 };
    }
    return { lowest: lowest, highest: highest };
  }

  // Groups for one purpose and type, highest typical price first.
  function filterGroups(groups, purpose, type) {
    var shown = [];
    for (var i = 0; i < groups.length; i++) {
      if (groups[i].purpose === purpose && groups[i].type === type) {
        shown.push(groups[i]);
      }
    }
    shown.sort(function (a, b) {
      if (b.price_sq_yd !== a.price_sq_yd) {
        return b.price_sq_yd - a.price_sq_yd;
      }
      return a.area < b.area ? -1 : 1;
    });
    return shown;
  }

  function availableTypes(groups, purpose) {
    var counts = {};
    for (var i = 0; i < groups.length; i++) {
      if (groups[i].purpose === purpose) {
        counts[groups[i].type] = (counts[groups[i].type] || 0) + 1;
      }
    }
    var result = [];
    for (var k = 0; k < TYPE_ORDER.length; k++) {
      var type = TYPE_ORDER[k];
      if (counts[type]) {
        result.push({ type: type, label: typeLabel(type), count: counts[type] });
      }
    }
    return result;
  }

  // Start with the home type that has the most areas (flat, house or portion).
  function defaultType(groups, purpose) {
    var types = availableTypes(groups, purpose);
    var best = null;
    for (var i = 0; i < types.length; i++) {
      var isHome = HOME_TYPES.indexOf(types[i].type) >= 0;
      if (isHome && (best === null || types[i].count > best.count)) {
        best = types[i];
      }
    }
    if (best === null) {
      for (var j = 0; j < types.length; j++) {
        if (best === null || types[j].count > best.count) {
          best = types[j];
        }
      }
    }
    return best === null ? null : best.type;
  }

  // Keep the wanted type when it exists for this purpose, otherwise use the default.
  function pickType(groups, purpose, wanted) {
    var types = availableTypes(groups, purpose);
    for (var i = 0; i < types.length; i++) {
      if (types[i].type === wanted) {
        return wanted;
      }
    }
    return defaultType(groups, purpose);
  }

  function findByName(groups, text) {
    var wanted = String(text || "").trim().toLowerCase();
    if (wanted === "") {
      return null;
    }
    for (var i = 0; i < groups.length; i++) {
      if (groups[i].area.toLowerCase() === wanted) {
        return groups[i];
      }
    }
    return null;
  }

  function boundsOf(groups) {
    var minLon = Infinity;
    var minLat = Infinity;
    var maxLon = -Infinity;
    var maxLat = -Infinity;
    for (var i = 0; i < groups.length; i++) {
      minLon = Math.min(minLon, groups[i].lon);
      maxLon = Math.max(maxLon, groups[i].lon);
      minLat = Math.min(minLat, groups[i].lat);
      maxLat = Math.max(maxLat, groups[i].lat);
    }
    return [[minLon, minLat], [maxLon, maxLat]];
  }

  // Map points: colour from the price class, size from the number of listings.
  function buildFeatures(groups, edges, range) {
    var total = edges.length + 1;
    var features = [];
    for (var i = 0; i < groups.length; i++) {
      var group = groups[i];
      features.push({
        type: "Feature",
        geometry: { type: "Point", coordinates: [group.lon, group.lat] },
        properties: {
          id: group.id,
          name: group.area,
          color: colorFor(classIndex(group.price_sq_yd, edges), total),
          radius: radiusFor(group.listings, range.lowest, range.highest),
          sortKey: 100000 - group.listings
        }
      });
    }
    return { type: "FeatureCollection", features: features };
  }

  function sizeText(size) {
    if (!isNumber(size)) {
      return "not available";
    }
    return formatNumber(size) + " sq yd (" +
      formatNumber(size * SQ_FT_PER_SQ_YD) + " sq ft)";
  }

  function rentShareNote(group) {
    if (!isNumber(group.rent_share_pct)) {
      return null;
    }
    var text = "Yearly rent is about " + formatFixed(group.rent_share_pct, 1) +
      " percent of the buying price for " + typeLabel(group.type).toLowerCase() +
      " in this area. It uses " + formatNumber(group.rent_share_sale_n) +
      " sale and " + formatNumber(group.rent_share_rent_n) + " rent listings.";
    if (group.rent_share_quality === "noisy") {
      text += " That is not many, so treat it as rough.";
    }
    return text;
  }

  function growthNote(group, years) {
    if (!isNumber(group.growth_times)) {
      if (group.type === "plot" || group.type === "other") {
        return "There is no " + years + " comparison for this type.";
      }
      return "There is no " + years + " comparison for this area. " +
        "We do not have enough older listings.";
    }
    var noun = group.purpose === "rent" ? "Asking rents" : "Asking prices";
    var text = noun + " are about " + formatFixed(group.growth_times, 1) +
      " times as high as in " + years;
    if (isNumber(group.growth_low) && isNumber(group.growth_high)) {
      text += " (likely range " + formatFixed(group.growth_low, 1) + " to " +
        formatFixed(group.growth_high, 1) + " times)";
    }
    text += ". This is not adjusted for inflation.";
    if (group.growth_wider && group.growth_place) {
      text += " It uses the wider area called " + group.growth_place +
        ", because this area has too few listings in one of the two periods.";
    }
    if (group.growth_confidence === "low") {
      text += " We have little evidence for this one, so treat it as rough.";
    }
    return text;
  }

  // Everything the details panel needs for one area, as plain text.
  function describeGroup(group, years) {
    var isRent = group.purpose === "rent";
    var rows = [
      {
        label: "Most listings are between",
        value: formatPkr(group.low_sq_yd) + " and " + formatPkr(group.high_sq_yd)
      },
      { label: "Typical size", value: sizeText(group.size_sq_yd) },
      {
        label: isRent ? "Typical rent each month" : "Typical listing price",
        value: formatPkr(group.price_pkr)
      },
      { label: "Based on", value: formatNumber(group.listings) + " listings" }
    ];
    if (isNumber(group.centre_km)) {
      rows.push({
        label: "Distance from the middle of all listings",
        value: formatFixed(group.centre_km, 1) + " km"
      });
    }
    var notes = [];
    var share = rentShareNote(group);
    if (share) {
      notes.push(share);
    }
    notes.push(growthNote(group, years || "2018-19"));
    return {
      title: group.area,
      subtitle: groupTitle(group),
      headline: formatPkr(group.price_sq_yd),
      headlineLabel: isRent ?
        "typical rent each month for each sq yd" :
        "typical price for each sq yd",
      rows: rows,
      notes: notes
    };
  }

  return {
    TYPE_ORDER: TYPE_ORDER,
    TYPE_LABELS: TYPE_LABELS,
    PURPOSE_LABELS: PURPOSE_LABELS,
    COLORS: COLORS,
    CLASS_COUNT: CLASS_COUNT,
    MIN_RADIUS: MIN_RADIUS,
    MAX_RADIUS: MAX_RADIUS,
    roundHalfUp: roundHalfUp,
    formatNumber: formatNumber,
    formatFixed: formatFixed,
    formatDecimal: formatDecimal,
    formatMoney: formatMoney,
    formatPkr: formatPkr,
    typeLabel: typeLabel,
    groupTitle: groupTitle,
    makeBreaks: makeBreaks,
    classIndex: classIndex,
    colorFor: colorFor,
    legendEntries: legendEntries,
    radiusFor: radiusFor,
    listingRange: listingRange,
    filterGroups: filterGroups,
    availableTypes: availableTypes,
    defaultType: defaultType,
    pickType: pickType,
    findByName: findByName,
    boundsOf: boundsOf,
    buildFeatures: buildFeatures,
    describeGroup: describeGroup
  };
});
