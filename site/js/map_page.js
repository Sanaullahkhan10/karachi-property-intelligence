/*
  KHI Atlas: the price map page.
  Needs khi_logic.js (all numbers and wording) and, for the map picture, MapLibre GL.
  If MapLibre cannot load, the buttons, details and list still work.
*/
(function () {
  "use strict";

  var logic = window.KhiLogic;

  var DATA_URL = "data/map_data.json";
  var STYLE_URL = "https://tiles.openfreemap.org/styles/positron";
  var STYLE_WAIT_MS = 6000;
  var START_CENTER = [67.06, 24.9];
  var MAX_BOUNDS = [[66.6, 24.45], [67.85, 25.45]];
  var BLANK_STYLE = {
    version: 8,
    sources: {},
    layers: [
      { id: "background", type: "background", paint: { "background-color": "#dfe9ee" } }
    ]
  };

  var state = {
    all: [],
    meta: null,
    purpose: "sale",
    type: null,
    shown: [],
    selectedName: null,
    collection: { type: "FeatureCollection", features: [] },
    sizeRange: { lowest: 0, highest: 0 },
    map: null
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
    if (text !== undefined && text !== null) {
      node.textContent = text;
    }
    return node;
  }

  function clear(node) {
    while (node.firstChild) {
      node.removeChild(node.firstChild);
    }
  }

  function prefersReducedMotion() {
    return window.matchMedia &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  function purposeWords(purpose) {
    return purpose === "rent" ? "for rent" : "for sale";
  }

  function priceHeading(purpose) {
    return purpose === "rent" ?
      "Typical rent each month for each sq yd" :
      "Typical price for each sq yd";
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
        setType(item.type);
      });
      els.typeButtons.appendChild(button);
    });
  }

  function setPurpose(purpose) {
    state.purpose = purpose;
    state.type = logic.pickType(state.all, purpose, state.type);
    els.search.value = "";
    els.searchNote.textContent = "";
    renderPurposeButtons();
    renderTypeButtons();
    render();
  }

  function setType(type) {
    state.type = type;
    els.search.value = "";
    els.searchNote.textContent = "";
    renderTypeButtons();
    render();
  }

  /* ---------- text parts ---------- */

  function renderStatus() {
    var count = state.shown.length;
    var typeName = logic.typeLabel(state.type).toLowerCase();
    if (count === 0) {
      els.status.textContent = "No areas to show for " + typeName + " " +
        purposeWords(state.purpose) + ".";
      return;
    }
    els.status.textContent = "Showing " + count + (count === 1 ? " area" : " areas") +
      ": " + typeName + " " + purposeWords(state.purpose) + ". Areas with fewer than " +
      state.meta.min_listings + " listings are not shown.";
  }

  function renderLegend(values, edges) {
    clear(els.legend);
    if (values.length === 0) {
      return;
    }
    var isRent = state.purpose === "rent";
    els.legend.appendChild(make(
      "p",
      "legend-title",
      (isRent ? "Typical rent each month for each sq yd" : "Typical price for each sq yd") +
        ", from low to high"
    ));
    var list = make("ul", "legend-scale");
    logic.legendEntries(values, edges).forEach(function (entry) {
      var item = make("li");
      var swatch = make("span", "swatch");
      swatch.style.background = entry.color;
      item.appendChild(swatch);
      var label = make("span", "", entry.label);
      label.appendChild(make(
        "span",
        "legend-count",
        "(" + entry.count + (entry.count === 1 ? " area)" : " areas)")
      ));
      item.appendChild(label);
      list.appendChild(item);
    });
    els.legend.appendChild(list);

    var sizes = make("p", "legend-size");
    sizes.appendChild(make("span", "", "Bigger circle, more listings:"));
    var range = state.sizeRange;
    var middle = Math.round((range.lowest + range.highest) / 2);
    [range.lowest, middle, range.highest].forEach(function (count) {
      var sample = make("span", "size-sample");
      var size = logic.radiusFor(count, range.lowest, range.highest) * 2;
      var dot = make("span", "size-dot");
      dot.style.width = size + "px";
      dot.style.height = size + "px";
      sample.appendChild(dot);
      sample.appendChild(make("span", "", String(count)));
      sizes.appendChild(sample);
    });
    els.legend.appendChild(sizes);
  }

  function renderDetails(group) {
    clear(els.details);
    if (!group) {
      els.details.appendChild(make("h3", "", "Tap a circle on the map"));
      els.details.appendChild(make(
        "p",
        "prompt",
        "You will see the typical price, the usual price range and how many listings " +
          "the numbers are based on. You can also use the search box or the list."
      ));
      return;
    }
    var info = logic.describeGroup(group, state.meta.growth_years);
    els.details.appendChild(make("h3", "", info.title));
    els.details.appendChild(make("p", "subtitle", info.subtitle));
    els.details.appendChild(make("p", "headline", info.headline));
    els.details.appendChild(make("p", "headline-label", info.headlineLabel));
    var list = make("dl");
    info.rows.forEach(function (row) {
      list.appendChild(make("dt", "", row.label));
      list.appendChild(make("dd", "", row.value));
    });
    els.details.appendChild(list);
    var notes = make("ul", "detail-notes");
    info.notes.forEach(function (note) {
      notes.appendChild(make("li", "", note));
    });
    els.details.appendChild(notes);
  }

  function renderList() {
    els.listHeading.textContent = priceHeading(state.purpose);
    els.listCaption.textContent = "Areas from the highest typical price to the lowest: " +
      logic.typeLabel(state.type).toLowerCase() + " " + purposeWords(state.purpose) + ".";
    clear(els.listBody);
    state.shown.forEach(function (group) {
      var row = make("tr");
      if (group.area === state.selectedName) {
        row.className = "selected-row";
      }
      var head = make("th");
      head.scope = "row";
      var button = make("button", "link-button", group.area);
      button.type = "button";
      button.addEventListener("click", function () {
        selectGroup(group, true);
        els.details.scrollIntoView({
          behavior: prefersReducedMotion() ? "auto" : "smooth",
          block: "nearest"
        });
      });
      head.appendChild(button);
      row.appendChild(head);
      row.appendChild(make("td", "number", logic.formatPkr(group.price_sq_yd)));
      row.appendChild(make("td", "number", logic.formatNumber(group.listings)));
      els.listBody.appendChild(row);
    });
  }

  function renderSearchOptions() {
    clear(els.areaOptions);
    var names = state.shown.map(function (group) {
      return group.area;
    });
    names.sort(function (a, b) {
      return a.toLowerCase() < b.toLowerCase() ? -1 : 1;
    });
    names.forEach(function (name) {
      var option = document.createElement("option");
      option.value = name;
      els.areaOptions.appendChild(option);
    });
  }

  /* ---------- selection ---------- */

  function findShown(name) {
    for (var i = 0; i < state.shown.length; i++) {
      if (state.shown[i].area === name) {
        return state.shown[i];
      }
    }
    return null;
  }

  function markSelectedOnMap(group) {
    var map = state.map;
    if (map && map.getLayer && map.getLayer("areas-selected")) {
      map.setFilter("areas-selected", ["==", ["get", "id"], group ? group.id : -1]);
    }
  }

  function selectGroup(group, moveMap) {
    state.selectedName = group.area;
    renderDetails(group);
    renderList();
    markSelectedOnMap(group);
    if (moveMap && state.map && state.map.easeTo) {
      state.map.easeTo({
        center: [group.lon, group.lat],
        zoom: Math.max(state.map.getZoom(), 12),
        duration: prefersReducedMotion() ? 0 : 600
      });
    }
  }

  /* ---------- render everything for the current choice ---------- */

  function render() {
    state.shown = logic.filterGroups(state.all, state.purpose, state.type);
    var values = state.shown.map(function (group) {
      return group.price_sq_yd;
    });
    var edges = logic.makeBreaks(values, logic.CLASS_COUNT);
    state.collection = logic.buildFeatures(state.shown, edges, state.sizeRange);

    renderStatus();
    renderLegend(values, edges);
    renderSearchOptions();

    var selected = state.selectedName ? findShown(state.selectedName) : null;
    if (!selected) {
      state.selectedName = null;
    }
    renderDetails(selected);
    renderList();
    updateMap(selected);
  }

  /* ---------- the map picture ---------- */

  function updateMap(selected) {
    var map = state.map;
    if (!map || !map.getSource) {
      return;
    }
    var source = map.getSource("areas");
    if (source) {
      source.setData(state.collection);
    }
    markSelectedOnMap(selected);
  }

  function addLayers(map) {
    if (map.getSource("areas")) {
      return;
    }
    map.addSource("areas", { type: "geojson", data: state.collection });
    map.addLayer({
      id: "areas-circles",
      type: "circle",
      source: "areas",
      layout: { "circle-sort-key": ["get", "sortKey"] },
      paint: {
        "circle-radius": ["get", "radius"],
        "circle-color": ["get", "color"],
        "circle-opacity": 0.9,
        "circle-stroke-color": "#0f2a3d",
        "circle-stroke-width": 0.8
      }
    });
    map.addLayer({
      id: "areas-selected",
      type: "circle",
      source: "areas",
      filter: ["==", ["get", "id"], -1],
      paint: {
        "circle-radius": ["+", ["get", "radius"], 4],
        "circle-opacity": 0,
        "circle-stroke-color": "#b3265f",
        "circle-stroke-width": 3
      }
    });
    map.on("click", "areas-circles", function (event) {
      if (!event.features || event.features.length === 0) {
        return;
      }
      var id = Number(event.features[0].properties.id);
      var group = state.all[id];
      if (group && findShown(group.area)) {
        selectGroup(group, false);
      }
    });
    map.on("mouseenter", "areas-circles", function () {
      map.getCanvas().style.cursor = "pointer";
    });
    map.on("mouseleave", "areas-circles", function () {
      map.getCanvas().style.cursor = "";
    });
  }

  function chooseStyle() {
    return new Promise(function (resolve) {
      var settled = false;
      var timer = null;
      function finish(style, isBlank) {
        if (settled) {
          return;
        }
        settled = true;
        clearTimeout(timer);
        resolve({ style: style, isBlank: isBlank });
      }
      timer = setTimeout(function () {
        finish(BLANK_STYLE, true);
      }, STYLE_WAIT_MS);
      fetch(STYLE_URL).then(function (response) {
        finish(response.ok ? STYLE_URL : BLANK_STYLE, !response.ok);
      }).catch(function () {
        finish(BLANK_STYLE, true);
      });
    });
  }

  function showMapMessage(text) {
    els.mapMessage.textContent = text;
    els.mapMessage.hidden = false;
  }

  function startMap() {
    if (!window.maplibregl) {
      els.mapFrame.className += " no-map";
      showMapMessage(
        "The map picture could not load. The details and the list below show the same numbers."
      );
      els.listBox.open = true;
      return;
    }
    chooseStyle().then(function (choice) {
      if (choice.isBlank) {
        showMapMessage(
          "The street map could not load, so only the circles are shown. The numbers are correct."
        );
      }
      var map = new window.maplibregl.Map({
        container: "map",
        style: choice.style,
        center: START_CENTER,
        zoom: 10,
        minZoom: 8.5,
        maxBounds: MAX_BOUNDS,
        attributionControl: false,
        cooperativeGestures: true
      });
      map.addControl(new window.maplibregl.NavigationControl({ showCompass: false }), "top-right");
      map.addControl(new window.maplibregl.AttributionControl({ compact: true }), "bottom-right");
      state.map = map;
      map.on("style.load", function () {
        addLayers(map);
        map.fitBounds(logic.boundsOf(state.all), {
          padding: 24,
          maxZoom: 12,
          animate: false
        });
        updateMap(state.selectedName ? findShown(state.selectedName) : null);
      });
    });
  }

  /* ---------- search box ---------- */

  function setupSearch() {
    els.search.addEventListener("input", function () {
      var match = logic.findByName(state.shown, els.search.value);
      if (match) {
        els.searchNote.textContent = "";
        selectGroup(match, true);
      }
    });
    els.search.addEventListener("change", function () {
      var text = els.search.value.trim();
      if (text !== "" && !logic.findByName(state.shown, text)) {
        els.searchNote.textContent = "No area with that name in this view. " +
          "Try another type of property or pick a name from the list.";
      }
    });
  }

  /* ---------- start ---------- */

  function showDataError() {
    els.status.textContent =
      "The map data could not be loaded. Please check your internet connection and reload the page.";
    els.status.className += " message";
  }

  function start(data) {
    state.meta = data.meta;
    state.all = data.groups;
    state.all.forEach(function (group, index) {
      group.id = index;
    });
    state.sizeRange = logic.listingRange(state.all);
    state.type = logic.defaultType(state.all, state.purpose);

    els.introText.textContent = "Typical asking prices and rents for " + data.meta.area_count +
      " areas of Karachi, from listings collected on " + data.meta.data_date_text +
      ". Choose buy or rent, choose a type of property, then tap a circle to see the numbers.";
    els.dataNote.textContent = "Listings were collected on " + data.meta.data_date_text + ".";

    renderPurposeButtons();
    renderTypeButtons();
    setupSearch();
    render();
    startMap();
  }

  function init() {
    els.purposeButtons = byId("purpose-buttons");
    els.typeButtons = byId("type-buttons");
    els.search = byId("area-search");
    els.searchNote = byId("search-note");
    els.areaOptions = byId("area-options");
    els.status = byId("status");
    els.legend = byId("legend");
    els.details = byId("details");
    els.mapFrame = document.querySelector(".map-frame");
    els.mapMessage = byId("map-message");
    els.listBox = byId("list-box");
    els.listHeading = byId("list-price-heading");
    els.listCaption = byId("list-caption");
    els.listBody = byId("list-body");
    els.introText = byId("intro-text");
    els.dataNote = byId("data-note");

    fetch(DATA_URL).then(function (response) {
      if (!response.ok) {
        throw new Error("Data file not found");
      }
      return response.json();
    }).then(function (data) {
      start(data);
    }, function (error) {
      if (window.console) {
        console.error(error);
      }
      showDataError();
    });
  }

  init();
})();
