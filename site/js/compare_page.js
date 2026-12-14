/*
  KHI Atlas: the compare page.
  Needs khi_logic.js (wording) and compare_logic.js (the view and the sentences).
  The share card is drawn in the browser. Nothing is sent anywhere.
*/
(function () {
  "use strict";

  var logic = window.KhiLogic;
  var compare = window.KhiCompare;

  var DATA_URL = "data/map_data.json";
  var CARD_NAME = "khi-atlas-compare.png";
  var CARD_WIDTH = 1080;
  var CARD_HEIGHT = 1350;
  var SERIF = "Georgia, 'Times New Roman', serif";
  var SANS = "system-ui, 'Segoe UI', Roboto, Arial, sans-serif";

  var state = { all: [], meta: null, view: null, groups: [] };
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

  /* ---------- controls ---------- */

  function renderPurposeButtons() {
    clear(els.purposeButtons);
    ["sale", "rent"].forEach(function (purpose) {
      var button = make("button", "", logic.PURPOSE_LABELS[purpose]);
      button.type = "button";
      button.setAttribute("aria-pressed", String(state.view.purpose === purpose));
      button.addEventListener("click", function () {
        setView({ purpose: purpose });
      });
      els.purposeButtons.appendChild(button);
    });
  }

  function renderTypeButtons() {
    clear(els.typeButtons);
    logic.availableTypes(state.all, state.view.purpose).forEach(function (item) {
      var button = make("button", "", item.label + " ");
      button.appendChild(make("span", "chip-count", "(" + item.count + ")"));
      button.type = "button";
      button.setAttribute("aria-pressed", String(state.view.type === item.type));
      button.addEventListener("click", function () {
        setView({ type: item.type });
      });
      els.typeButtons.appendChild(button);
    });
  }

  function fillSelect(select, chosen) {
    clear(select);
    compare.areaNames(state.all, state.view.purpose, state.view.type).forEach(function (name) {
      var option = make("option", "", name);
      option.value = name;
      select.appendChild(option);
    });
    select.value = chosen === null ? "" : chosen;
  }

  // Change part of the view. Parts that do not fit are replaced by defaults.
  function setView(changes) {
    var wanted = {
      purpose: state.view.purpose,
      type: state.view.type,
      a: state.view.a,
      b: state.view.b
    };
    for (var key in changes) {
      wanted[key] = changes[key];
    }
    var next = compare.resolveView(state.all, wanted);
    if (next === null) {
      return;
    }
    state.view = next;
    renderAll();
  }

  /* ---------- cards and sentences ---------- */

  function buildCard(info) {
    var card = make("article", "compare-card");
    card.appendChild(make("h3", "", info.title));
    card.appendChild(make("p", "compare-headline", info.headline));
    card.appendChild(make("p", "compare-headline-label", info.headlineLabel));
    var list = make("dl", "result-facts");
    info.rows.forEach(function (row) {
      var item = make("div", "result-fact");
      item.appendChild(make("dt", "", row.label));
      item.appendChild(make("dd", "", row.value));
      list.appendChild(item);
    });
    card.appendChild(list);
    var notes = make("ul", "check-lines");
    info.notes.forEach(function (note) {
      notes.appendChild(make("li", "", note));
    });
    card.appendChild(notes);
    return card;
  }

  function renderSummary(a, b) {
    clear(els.summary);
    [
      compare.differenceText(a, b),
      compare.sizeNote(a, b),
      compare.growthText(a, b, state.meta.growth_years)
    ].forEach(function (text) {
      if (text !== "") {
        els.summary.appendChild(make("p", "", text));
      }
    });
    els.summary.hidden = els.summary.childNodes.length === 0;
  }

  /* ---------- link and share ---------- */

  // The link keeps the view in its hash, so the same view can be reopened.
  function currentLink() {
    var hash = compare.buildHash(state.view);
    try {
      window.history.replaceState(null, "", hash);
    } catch (error) {
      // Some browsers block this for local files. The link below still works.
    }
    return window.location.href.split("#")[0] + hash;
  }

  function updateShare(a, b) {
    var link = currentLink();
    els.shareLink.value = link;
    els.whatsapp.href = "https://wa.me/?text=" +
      encodeURIComponent(compare.shareText(a, b, state.meta, link));
    els.shareNote.textContent = "";
    els.share.hidden = false;
  }

  function copyLink() {
    function fallback() {
      els.shareLink.focus();
      els.shareLink.select();
      els.shareNote.textContent = "Press and hold the link to copy it.";
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(els.shareLink.value).then(function () {
        els.shareNote.textContent = "Link copied.";
      }, fallback);
    } else {
      fallback();
    }
  }

  /* ---------- share card image ---------- */

  // Write text in lines of at most maxWidth. Returns the y of the next line.
  function wrapText(ctx, text, x, y, maxWidth, lineHeight) {
    var words = String(text).split(" ");
    var line = "";
    words.forEach(function (word) {
      var test = line === "" ? word : line + " " + word;
      if (ctx.measureText(test).width > maxWidth && line !== "") {
        ctx.fillText(line, x, y);
        line = word;
        y += lineHeight;
      } else {
        line = test;
      }
    });
    if (line !== "") {
      ctx.fillText(line, x, y);
      y += lineHeight;
    }
    return y;
  }

  function drawColumn(ctx, column, left, top, width, height) {
    var textX = left + 32;
    var textWidth = width - 56;
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(left, top, width, height);
    ctx.strokeStyle = "#c9d7df";
    ctx.lineWidth = 2;
    ctx.strokeRect(left, top, width, height);
    ctx.fillStyle = "#0e7c86";
    ctx.fillRect(left, top, 8, height);

    var y = top + 64;
    ctx.fillStyle = "#0f2a3d";
    ctx.font = "700 38px " + SERIF;
    y = wrapText(ctx, column.name, textX, y, textWidth, 46);
    y += 12;
    ctx.fillStyle = "#0e7c86";
    ctx.font = "700 52px " + SERIF;
    ctx.fillText(column.headline, textX, y);
    ctx.fillStyle = "#475f70";
    ctx.font = "26px " + SANS;
    y = wrapText(ctx, column.headlineLabel, textX, y + 36, textWidth, 32);
    y += 14;
    ctx.fillStyle = "#0f2a3d";
    ctx.font = "28px " + SANS;
    column.lines.forEach(function (line) {
      y = wrapText(ctx, line, textX, y, textWidth, 36) + 12;
    });
  }

  function drawCard(content) {
    var canvas = document.createElement("canvas");
    canvas.width = CARD_WIDTH;
    canvas.height = CARD_HEIGHT;
    var ctx = canvas.getContext("2d");
    ctx.textBaseline = "alphabetic";

    ctx.fillStyle = "#eef3f6";
    ctx.fillRect(0, 0, CARD_WIDTH, CARD_HEIGHT);
    ctx.fillStyle = "#153f5c";
    ctx.fillRect(0, 0, CARD_WIDTH, 150);
    ctx.fillStyle = "#ffffff";
    ctx.font = "700 52px " + SERIF;
    ctx.fillText(content.brand, 40, 80);
    ctx.fillStyle = "#cfe3ee";
    ctx.font = "28px " + SANS;
    ctx.fillText(content.tagline, 40, 124);

    ctx.fillStyle = "#0f2a3d";
    ctx.font = "700 56px " + SERIF;
    var y = wrapText(ctx, content.title, 40, 240, 1000, 66);
    ctx.fillStyle = "#475f70";
    ctx.font = "30px " + SANS;
    ctx.fillText(content.subtitle, 40, y);

    var top = y + 40;
    var columnHeight = 620;
    drawColumn(ctx, content.columns[0], 40, top, 500, columnHeight);
    drawColumn(ctx, content.columns[1], 540, top, 500, columnHeight);

    var bandTop = top + columnHeight + 24;
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(40, bandTop, 1000, 140);
    ctx.fillStyle = "#e3c675";
    ctx.fillRect(40, bandTop, 8, 140);
    ctx.fillStyle = "#0f2a3d";
    ctx.font = "600 30px " + SANS;
    wrapText(ctx, content.summary, 70, bandTop + 48, 940, 40);

    ctx.fillStyle = "#475f70";
    ctx.font = "24px " + SANS;
    var footerY = wrapText(ctx, content.footer, 40, bandTop + 190, 1000, 32);
    ctx.fillText(content.note, 40, footerY + 8);
    return canvas;
  }

  function makeBlob(callback) {
    var content = compare.cardContent(state.groups[0], state.groups[1], state.meta);
    drawCard(content).toBlob(callback, "image/png");
  }

  function downloadCard() {
    makeBlob(function (blob) {
      if (!blob) {
        els.shareNote.textContent = "The card image could not be made in this browser.";
        return;
      }
      var url = URL.createObjectURL(blob);
      var link = document.createElement("a");
      link.href = url;
      link.download = CARD_NAME;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.setTimeout(function () {
        URL.revokeObjectURL(url);
      }, 2000);
      els.shareNote.textContent = "The card image was saved to your downloads.";
    });
  }

  function shareCard() {
    makeBlob(function (blob) {
      if (!blob) {
        els.shareNote.textContent = "The card image could not be made in this browser.";
        return;
      }
      var file = new File([blob], CARD_NAME, { type: "image/png" });
      var text = compare.shareText(state.groups[0], state.groups[1], state.meta, els.shareLink.value);
      navigator.share({ files: [file], title: "KHI Atlas", text: text }).catch(function () {
        // The person closed the share sheet: nothing to do.
      });
    });
  }

  function canShareFiles() {
    try {
      if (!navigator.share || !navigator.canShare) {
        return false;
      }
      return navigator.canShare({ files: [new File([""], "test.png", { type: "image/png" })] });
    } catch (error) {
      return false;
    }
  }

  /* ---------- start ---------- */

  function render() {
    var view = state.view;
    clear(els.cards);
    els.summary.hidden = true;
    els.share.hidden = true;
    var a = compare.findGroup(state.all, view.purpose, view.type, view.a);
    var b = compare.findGroup(state.all, view.purpose, view.type, view.b);
    if (!a || !b) {
      setMessage("This type has fewer than two areas, so there is nothing to compare. Choose another type.", true);
      return;
    }
    state.groups = [a, b];
    setMessage(logic.groupTitle(a) + ": " + a.area + " and " + b.area + ".", false);
    state.groups.forEach(function (group) {
      els.cards.appendChild(buildCard(logic.describeGroup(group, state.meta.growth_years)));
    });
    renderSummary(a, b);
    updateShare(a, b);
  }

  function renderAll() {
    renderPurposeButtons();
    renderTypeButtons();
    fillSelect(els.areaA, state.view.a);
    fillSelect(els.areaB, state.view.b);
    render();
  }

  function start(data) {
    state.all = data.groups;
    state.meta = data.meta;
    state.view = compare.resolveView(state.all, compare.parseHash(window.location.hash));
    els.dataNote.textContent = "Listings were collected in " + data.meta.data_date_text + ".";
    if (state.view === null) {
      setMessage("There is no data to show.", true);
      return;
    }
    renderAll();
    // A link pasted into the address bar of an open page shows its own view.
    window.addEventListener("hashchange", function () {
      var next = compare.resolveView(state.all, compare.parseHash(window.location.hash));
      if (next !== null) {
        state.view = next;
        renderAll();
      }
    });
  }

  function init() {
    els.purposeButtons = byId("purpose-buttons");
    els.typeButtons = byId("type-buttons");
    els.areaA = byId("area-a");
    els.areaB = byId("area-b");
    els.status = byId("status");
    els.summary = byId("summary");
    els.cards = byId("compare-cards");
    els.share = byId("share-box");
    els.shareLink = byId("share-link");
    els.shareNote = byId("share-note");
    els.whatsapp = byId("whatsapp");
    els.dataNote = byId("data-note");

    els.areaA.addEventListener("change", function () {
      setView({ a: els.areaA.value });
    });
    els.areaB.addEventListener("change", function () {
      setView({ b: els.areaB.value });
    });
    byId("copy-link").addEventListener("click", copyLink);
    byId("download-card").addEventListener("click", downloadCard);
    var shareButton = byId("share-card");
    if (canShareFiles()) {
      shareButton.hidden = false;
      shareButton.addEventListener("click", shareCard);
    }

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
