/*
  KHI Atlas: logic of the compare page.
  Two areas of the same purpose and type are shown side by side. The view (purpose,
  type and the two areas) lives in the link, so the same view can be reopened.
  These functions need no browser, so Node can test them (tests/js).
*/
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory(require("./khi_logic.js"));
  } else {
    root.KhiCompare = factory(root.KhiLogic);
  }
})(typeof self !== "undefined" ? self : this, function (logic) {
  "use strict";

  // A difference under this many percent is called about the same.
  var SIMILAR_PERCENT = 2;
  // Sizes are called different when one is more than this many times the other.
  var SIZE_FAR_FACTOR = 1.5;
  var SQ_FT_PER_SQ_YD = 9;

  function isNumber(value) {
    return typeof value === "number" && isFinite(value);
  }

  function sizeText(size) {
    return logic.formatNumber(size) + " sq yd (" +
      logic.formatNumber(size * SQ_FT_PER_SQ_YD) + " sq ft)";
  }

  // Area names of one purpose and type, in alphabetical order.
  function areaNames(groups, purpose, type) {
    var names = logic.filterGroups(groups, purpose, type).map(function (group) {
      return group.area;
    });
    names.sort();
    return names;
  }

  function findGroup(groups, purpose, type, area) {
    for (var i = 0; i < groups.length; i++) {
      var group = groups[i];
      if (group.purpose === purpose && group.type === type && group.area === area) {
        return group;
      }
    }
    return null;
  }

  // The two areas with the most listings: a good first view.
  function defaultPair(groups, purpose, type) {
    var list = logic.filterGroups(groups, purpose, type).slice();
    list.sort(function (a, b) {
      if (b.listings !== a.listings) {
        return b.listings - a.listings;
      }
      return a.area < b.area ? -1 : 1;
    });
    return [list[0] ? list[0].area : null, list[1] ? list[1].area : null];
  }

  // Read a link hash such as #purpose=sale&type=flat&a=Askari%205&b=Askari%206.
  function parseHash(text) {
    var found = {};
    String(text || "").replace(/^#/, "").split("&").forEach(function (part) {
      var index = part.indexOf("=");
      if (index <= 0) {
        return;
      }
      try {
        found[part.slice(0, index)] = decodeURIComponent(part.slice(index + 1));
      } catch (error) {
        // A broken piece of the link is ignored.
      }
    });
    return {
      purpose: found.purpose || null,
      type: found.type || null,
      a: found.a || null,
      b: found.b || null
    };
  }

  function buildHash(view) {
    return "#purpose=" + encodeURIComponent(view.purpose) +
      "&type=" + encodeURIComponent(view.type) +
      "&a=" + encodeURIComponent(view.a) +
      "&b=" + encodeURIComponent(view.b);
  }

  // A valid view from what was asked. Wrong or missing parts fall back to a default.
  // Returns null when there is no data. b is null when the type has only one area.
  function resolveView(groups, wanted) {
    var asked = wanted || {};
    var purpose = asked.purpose === "rent" ? "rent" : "sale";
    var type = logic.pickType(groups, purpose, asked.type);
    if (type === null) {
      return null;
    }
    var names = areaNames(groups, purpose, type);
    var pair = defaultPair(groups, purpose, type);
    var a = names.indexOf(asked.a) >= 0 ? asked.a : null;
    var b = names.indexOf(asked.b) >= 0 ? asked.b : null;
    if (a !== null && a === b) {
      b = null;
    }
    if (a === null) {
      a = pair[0] !== b ? pair[0] : pair[1];
    }
    if (b === null) {
      b = pair[0] !== a ? pair[0] : pair[1];
    }
    return { purpose: purpose, type: type, a: a, b: b };
  }

  // One sentence on how the price for each sq yd differs.
  function differenceText(a, b) {
    if (!isNumber(a.price_sq_yd) || !isNumber(b.price_sq_yd) ||
        a.price_sq_yd <= 0 || b.price_sq_yd <= 0) {
      return "";
    }
    var high = a.price_sq_yd >= b.price_sq_yd ? a : b;
    var low = high === a ? b : a;
    var percent = logic.roundHalfUp((high.price_sq_yd / low.price_sq_yd - 1) * 100, 0);
    if (percent < SIMILAR_PERCENT) {
      return "The price for each sq yd is about the same in " + a.area + " and " + b.area + ".";
    }
    if (a.purpose === "rent") {
      return "Rent in " + high.area + " is about " + logic.formatNumber(percent) +
        " percent higher for each sq yd than in " + low.area + ".";
    }
    return high.area + " costs about " + logic.formatNumber(percent) +
      " percent more for each sq yd than " + low.area + ".";
  }

  // A warning when the typical sizes are far apart, otherwise "".
  function sizeNote(a, b) {
    if (!isNumber(a.size_sq_yd) || !isNumber(b.size_sq_yd) ||
        a.size_sq_yd <= 0 || b.size_sq_yd <= 0) {
      return "";
    }
    var big = Math.max(a.size_sq_yd, b.size_sq_yd);
    var small = Math.min(a.size_sq_yd, b.size_sq_yd);
    if (big / small <= SIZE_FAR_FACTOR) {
      return "";
    }
    return "The typical sizes are different (" + a.area + ": " + sizeText(a.size_sq_yd) +
      ", " + b.area + ": " + sizeText(b.size_sq_yd) + "), so the total prices are not " +
      "directly comparable. Compare the price for each sq yd.";
  }

  // The older comparison for both areas in one sentence, otherwise "".
  function growthText(a, b, years) {
    var noun = a.purpose === "rent" ? "rents" : "prices";
    var hasA = isNumber(a.growth_times);
    var hasB = isNumber(b.growth_times);
    if (!hasA && !hasB) {
      return "";
    }
    var text;
    if (hasA && hasB) {
      text = "Since " + years + ", asking " + noun + " are about " +
        logic.formatFixed(a.growth_times, 1) + " times as high in " + a.area + " and " +
        logic.formatFixed(b.growth_times, 1) + " times as high in " + b.area +
        ". This is not adjusted for inflation.";
    } else {
      var only = hasA ? a : b;
      text = "Only " + only.area + " has enough older listings for a " + years +
        " comparison: asking " + noun + " are about " +
        logic.formatFixed(only.growth_times, 1) + " times as high. " +
        "This is not adjusted for inflation.";
    }
    if (a.growth_confidence === "low" || b.growth_confidence === "low") {
      text += " At least one of these has little evidence, so treat it as rough.";
    }
    return text;
  }

  function basisText(group) {
    return group.purpose === "rent" ? "asking rents" : "asking prices";
  }

  // The message for WhatsApp or any other chat.
  function shareText(a, b, meta, link) {
    var what = a.purpose === "rent" ?
      "typical rent each month for each sq yd" : "typical price for each sq yd";
    return "KHI Atlas: " + a.area + " and " + b.area + ". " + logic.groupTitle(a) + ", " +
      what + ": " + logic.formatPkr(a.price_sq_yd) + " and " + logic.formatPkr(b.price_sq_yd) +
      ". Based on " + basisText(a) + " from listings collected in " + meta.data_date_text +
      ". " + link;
  }

  var CARD_ROWS = {
    "Typical size": true,
    "Typical listing price": true,
    "Typical rent each month": true,
    "Based on": true
  };

  // All text of the share card image. The page draws it on a canvas.
  function cardContent(a, b, meta) {
    function column(group) {
      var info = logic.describeGroup(group, meta.growth_years);
      var lines = [];
      info.rows.forEach(function (row) {
        if (CARD_ROWS[row.label]) {
          var sep = row.label === "Based on" ? " " : ": "; lines.push(row.label + sep + row.value);
        }
      });
      if (isNumber(group.growth_times)) {
        lines.push("About " + logic.formatFixed(group.growth_times, 1) +
          " times as high as in " + meta.growth_years + ".");
      }
      return {
        name: group.area,
        headline: info.headline,
        headlineLabel: info.headlineLabel,
        lines: lines
      };
    }
    return {
      brand: "KHI Atlas",
      tagline: "Real estate intelligence for Karachi",
      title: a.area + " vs " + b.area,
      subtitle: logic.groupTitle(a),
      columns: [column(a), column(b)],
      summary: differenceText(a, b),
      footer: "Based on " + basisText(a) + " from listings collected in " +
        meta.data_date_text + ". These are not final prices.",
      note: "KHI Atlas is a portfolio project."
    };
  }

  return {
    areaNames: areaNames,
    findGroup: findGroup,
    defaultPair: defaultPair,
    parseHash: parseHash,
    buildHash: buildHash,
    resolveView: resolveView,
    differenceText: differenceText,
    sizeNote: sizeNote,
    growthText: growthText,
    shareText: shareText,
    cardContent: cardContent
  };
});
