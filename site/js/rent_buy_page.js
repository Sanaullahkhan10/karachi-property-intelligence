/*
  KHI Atlas: the rent or buy page.
  Needs khi_logic.js (wording), budget_logic.js (money and size input) and
  rent_buy_logic.js (the numbers). The salary stays in the browser: nothing is sent.
*/
(function () {
  "use strict";

  var logic = window.KhiLogic;
  var budget = window.KhiBudget;
  var rentBuy = window.KhiRentBuy;

  var DATA_URL = "data/rent_buy_data.json";
  var START_SALARY = { amount: "2", unit: "lakh" };

  var state = { all: [], meta: null, type: null, area: null };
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

  function renderTypeButtons() {
    clear(els.typeButtons);
    rentBuy.typesWithData(state.all).forEach(function (item) {
      var button = make("button", "", item.label + " ");
      button.appendChild(make("span", "chip-count", "(" + item.count + ")"));
      button.type = "button";
      button.setAttribute("aria-pressed", String(state.type === item.type));
      button.addEventListener("click", function () {
        setType(item.type);
      });
      els.typeButtons.appendChild(button);
    });
  }

  function renderAreaOptions() {
    clear(els.area);
    rentBuy.areasFor(state.all, state.type).forEach(function (group) {
      var few = rentBuy.isFew(group, state.meta.few_below);
      var option = make("option", "", group.area + (few ? " (few listings)" : ""));
      option.value = group.area;
      els.area.appendChild(option);
    });
    els.area.value = state.area;
  }

  // Keep the chosen area when the new type has it, otherwise use the best area.
  function setType(type) {
    state.type = type;
    if (!rentBuy.findGroup(state.all, state.area, type)) {
      var best = rentBuy.bestArea(state.all, type);
      state.area = best ? best.area : null;
    }
    renderTypeButtons();
    renderAreaOptions();
    render();
  }

  function buildCard(card) {
    var item = make("li", "check-card");
    item.appendChild(make("h3", "", card.title));
    if (card.status) {
      var badgeLine = make("p", "check-badge");
      var kind = card.status.kind === "ok" ? "fit-comfortable" : "fit-tight";
      badgeLine.appendChild(make("span", "fit " + kind, card.status.text));
      item.appendChild(badgeLine);
    }
    item.appendChild(make("p", "check-headline", card.headline));
    if (card.lines.length > 0) {
      var list = make("ul", "check-lines");
      card.lines.forEach(function (line) {
        list.appendChild(make("li", "", line));
      });
      item.appendChild(list);
    }
    return item;
  }

  function render() {
    clear(els.checks);
    var group = rentBuy.findGroup(state.all, state.area, state.type);
    if (!group) {
      setMessage("There is no data for this choice.", true);
      return;
    }
    var salary = budget.toPkr(els.salary.value.replace(/,/g, ""), els.salaryUnit.value);
    var sizeText = els.size.value.replace(/,/g, "");
    var sizeSqYd = budget.toSqYd(sizeText, els.sizeUnit.value);
    var limit = rentBuy.parseLimit(els.limit.value);

    if (salary === null) {
      els.salaryNote.textContent = "Enter a number, for example 2. Your salary stays in your browser.";
    } else {
      els.salaryNote.textContent = "Your salary: PKR " + logic.formatMoney(salary) +
        " each month. It stays in your browser.";
    }
    els.limitNote.textContent = limit === null
      ? "Enter a number from 1 to 100. Using " + rentBuy.DEFAULT_LIMIT_PCT + " for now."
      : "";
    els.sizeNote.textContent = sizeText.trim() !== "" && sizeSqYd === null
      ? "Enter the size as a number, or leave it empty."
      : "";

    var result = rentBuy.describe(group, {
      salary: salary,
      limitPct: limit,
      sizeSqYd: sizeSqYd,
      fewBelow: state.meta.few_below,
      fallbackSize: rentBuy.citySize(state.all, state.type)
    });
    setMessage(
      group.area + " (" + logic.typeLabel(group.type).toLowerCase() + "). " + result.sizeNote,
      false
    );
    result.cards.forEach(function (card) {
      els.checks.appendChild(buildCard(card));
    });
  }

  function start(data) {
    state.all = data.groups;
    state.meta = data.meta;
    var types = rentBuy.typesWithData(state.all);
    if (types.length === 0) {
      setMessage("There is no data to show.", true);
      return;
    }
    var biggest = types[0];
    types.forEach(function (item) {
      if (item.count > biggest.count) {
        biggest = item;
      }
    });
    state.type = biggest.type;
    state.area = rentBuy.bestArea(state.all, state.type).area;
    els.salary.value = START_SALARY.amount;
    els.salaryUnit.value = START_SALARY.unit;
    els.limit.value = String(rentBuy.DEFAULT_LIMIT_PCT);
    els.dataNote.textContent = "Listings were collected in " + data.meta.data_date_text + ".";
    renderTypeButtons();
    renderAreaOptions();
    render();
  }

  function init() {
    els.typeButtons = byId("type-buttons");
    els.area = byId("area");
    els.salary = byId("salary");
    els.salaryUnit = byId("salary-unit");
    els.salaryNote = byId("salary-note");
    els.limit = byId("limit");
    els.limitNote = byId("limit-note");
    els.size = byId("size");
    els.sizeUnit = byId("size-unit");
    els.sizeNote = byId("size-note");
    els.status = byId("status");
    els.checks = byId("checks");
    els.dataNote = byId("data-note");

    els.area.addEventListener("change", function () {
      state.area = els.area.value;
      render();
    });
    [els.salary, els.salaryUnit, els.limit, els.size, els.sizeUnit].forEach(function (node) {
      node.addEventListener("input", render);
      node.addEventListener("change", render);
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
