/*
  KHI Atlas: the budget explorer page.
  Needs khi_logic.js (wording) and budget_logic.js (fit rules). No map is used.
*/
(function () {
  "use strict";

  var logic = window.KhiLogic;
  var budgetLogic = window.KhiBudget;

  var DATA_URL = "data/map_data.json";
  var PAGE_SIZE = 10;
  // A starting budget for each purpose, so the page shows results at once.
  var DEFAULTS = {
    sale: { amount: "3", unit: "crore" },
    rent: { amount: "1.5", unit: "lakh" }
  };

  var state = {
    all: [],
    meta: null,
    purpose: "sale",
    type: null,
    visible: PAGE_SIZE,
    budgetEdited: false
  };
  var els = {};

  function byId(id) {
    return document.getElementById(id);
  }

  function make(tag, className, text) {
    var node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text !== undefined) {
      node.textContent = text;
    }
    return node;
  }

  function clear(node) {
    while (node.firstChild) {
      node.removeChild(node.firstChild);
    }
  }

  function setMessage(text, isProblem) {
    els.status.textContent = text;
    els.status.className = isProblem ? "status message" : "status";
  }

  /* ---------- buttons ---------- */

  function renderPurposeButtons() {
    clear(els.purposeButtons);
    ["sale", "rent"].forEach(function (purpose) {
      var button = make("button", "", logic.PURPOSE_LABELS[purpose]);
      button.type = "button";
      button.setAttribute("aria-pressed", String(state.purpose === purpose));
      button.addEventListener("click", function () {
        setPurpose(purpose);
      });
      els.purposeButtons.appendChild(button);
    });
  }

  function renderTypeButtons() {
    clear(els.typeButtons);
    logic.availableTypes(state.all, state.purpose).forEach(function (item) {
      var button = make("button", "", item.label + " ");
      button.appendChild(make("span", "chip-count", "(" + item.count + ")"));
      button.type = "button";
      button.setAttribute("aria-pressed", String(state.type === item.type));
      button.addEventListener("click", function () {
        state.type = item.type;
        state.visible = PAGE_SIZE;
        renderTypeButtons();
        render();
      });
      els.typeButtons.appendChild(button);
    });
  }

  function setPurpose(purpose) {
    state.purpose = purpose;
    state.type = logic.pickType(state.all, purpose, state.type);
    state.visible = PAGE_SIZE;
    // Sale and rent budgets are very different, so a budget the person did not type
    // is replaced by a starting budget for the new purpose.
    if (!state.budgetEdited) {
      els.amount.value = DEFAULTS[purpose].amount;
      els.amountUnit.value = DEFAULTS[purpose].unit;
    }
    renderPurposeButtons();
    renderTypeButtons();
    render();
  }

  /* ---------- results ---------- */

  function buildCard(info) {
    var card = make("li", "result");
    var head = make("div", "result-head");
    head.appendChild(make("h3", "result-name", info.name));
    head.appendChild(make("span", "fit fit-" + info.fit, info.fitText));
    card.appendChild(head);
    var list = make("dl", "result-facts");
    info.facts.forEach(function (fact) {
      var row = make("div", "result-fact");
      row.appendChild(make("dt", "", fact.label));
      row.appendChild(make("dd", "", fact.value));
      list.appendChild(row);
    });
    card.appendChild(list);
    return card;
  }

  function showNothing(groups, sizeSqYd) {
    var cheapest = budgetLogic.cheapestOption(groups, sizeSqYd);
    var text = "No area reaches your budget for this type.";
    if (cheapest) {
      text += " The lowest usual price we see is PKR " + logic.formatMoney(cheapest.priceLow) +
        " in " + cheapest.area + ". Try a higher budget or a smaller size.";
    }
    setMessage(text, true);
  }

  function render() {
    if (!state.type) {
      return;
    }
    var groups = logic.filterGroups(state.all, state.purpose, state.type);
    var budget = budgetLogic.toPkr(els.amount.value.replace(/,/g, ""), els.amountUnit.value);
    var sizeText = els.size.value.replace(/,/g, "");
    var sizeSqYd = budgetLogic.toSqYd(sizeText, els.sizeUnit.value);

    clear(els.results);
    els.more.hidden = true;
    els.sizeNote.textContent = "";

    if (budget === null) {
      els.amountNote.textContent = "Enter a number, for example 3.";
      setMessage("Enter your budget to see the areas that fit.", false);
      return;
    }
    els.amountNote.textContent = "Your budget: PKR " + logic.formatMoney(budget) +
      (state.purpose === "rent" ? " each month." : ".");

    if (sizeText.trim() !== "" && sizeSqYd === null) {
      els.sizeNote.textContent = "Enter the size as a number, or leave it empty.";
    } else if (sizeSqYd !== null) {
      els.sizeNote.textContent = budgetLogic.sizeWarning(
        sizeSqYd, budgetLogic.typicalSize(groups), logic.typeLabel(state.type).toLowerCase()
      );
    }

    var rows = budgetLogic.matchAreas(groups, budget, sizeSqYd);
    if (rows.length === 0) {
      showNothing(groups, sizeSqYd);
      return;
    }
    var left = groups.length - rows.length;
    var costText = left === 1 ? " (1 costs more)" : " (" + left + " cost more)";
    setMessage(
      "Your budget reaches the usual price in " + rows.length + " of " + groups.length +
      (groups.length === 1 ? " area" : " areas") + (left > 0 ? costText : "") +
      ". Areas with the most listings close to your budget come first. " +
      (sizeSqYd === null
        ? "Each area uses its own typical size."
        : "Every area uses your size: " + budgetLogic.sizeText(sizeSqYd) + "."),
      false
    );
    rows.slice(0, state.visible).forEach(function (row) {
      els.results.appendChild(
        buildCard(budgetLogic.describeResult(row, budget, state.purpose))
      );
    });
    if (rows.length > state.visible) {
      els.more.hidden = false;
      els.more.textContent = "Show more areas (" + (rows.length - state.visible) + " left)";
    }
  }

  /* ---------- start ---------- */

  function onInput() {
    state.budgetEdited = true;
    state.visible = PAGE_SIZE;
    render();
  }

  function start(data) {
    state.all = data.groups;
    state.meta = data.meta;
    state.type = logic.defaultType(state.all, state.purpose);
    els.dataNote.textContent = "Listings were collected in " + data.meta.data_date_text + ".";
    els.amount.value = DEFAULTS.sale.amount;
    els.amountUnit.value = DEFAULTS.sale.unit;
    renderPurposeButtons();
    renderTypeButtons();
    render();
  }

  function init() {
    els.purposeButtons = byId("purpose-buttons");
    els.typeButtons = byId("type-buttons");
    els.amount = byId("amount");
    els.amountUnit = byId("amount-unit");
    els.amountNote = byId("amount-note");
    els.size = byId("size");
    els.sizeUnit = byId("size-unit");
    els.sizeNote = byId("size-note");
    els.status = byId("status");
    els.results = byId("results");
    els.more = byId("more");
    els.dataNote = byId("data-note");

    els.amount.addEventListener("input", onInput);
    els.amountUnit.addEventListener("change", onInput);
    // A size change does not mean the budget was typed.
    [els.size, els.sizeUnit].forEach(function (node) {
      node.addEventListener("input", function () {
        state.visible = PAGE_SIZE;
        render();
      });
    });
    els.more.addEventListener("click", function () {
      state.visible += PAGE_SIZE;
      render();
    });

    fetch(DATA_URL)
      .then(function (response) {
        if (!response.ok) {
          throw new Error("The data file could not be loaded.");
        }
        return response.json();
      })
      .then(start)
      .catch(function () {
        setMessage("The data could not be loaded. Please reload the page.", true);
      });
  }

  init();
})();
