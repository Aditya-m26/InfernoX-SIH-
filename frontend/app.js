/* ============================================================
   Industrial Fire Intelligence System — Application Logic
   Geographic Focus: Maharashtra Administrative Boundary (State GIS)
   Real-Time Monitoring & Time-Range Pipeline
   ============================================================ */

const API_BASE = "http://localhost:8000/api";

// ── Region Configuration (Two-Stage Filtering) ────────────────
const REGION = {
  name: "Maharashtra, India",
  description: "Official Maharashtra Administrative Boundary (State GIS Layer)",
  // Stage 1: Performance / data-reduction bounding box query
  bbox: {
    minLat: 15.5,
    maxLat: 22.2,
    minLon: 72.5,
    maxLon: 81.0,
  },
  center: [19.2, 76.5],
  zoom: 7,
};

// ── Classification color map ──────────────────────────────────
const CLASS_COLORS = {
  industrial_fire:           "#f59e0b",
  wildfire:                  "#ef4444",
  persistent_thermal_source: "#06b6d4",
  agricultural_burning:      "#d97706",
};
const DEFAULT_COLOR = "#6b7280";

function classColor(cls) {
  return CLASS_COLORS[cls] || DEFAULT_COLOR;
}

function classLabel(cls) {
  const labels = {
    industrial_fire:           "Probable Industrial Fire",
    wildfire:                  "Potential Wildfire",
    persistent_thermal_source: "Persistent Thermal Source",
    agricultural_burning:      "Agricultural Burning",
  };
  return labels[cls] || "Unclassified";
}

// ── State ─────────────────────────────────────────────────────
let maharashtraGeoJSON = null; // Official state administrative polygon
let allFires = [];             // Filtered fires strictly INSIDE Maharashtra polygon
let rawBboxFires = [];         // Raw fires received from Stage 1 bounding-box query
let fireDetails = new Map();   // fire_id → detail object from /api/fires/{id}/detail
let filteredFires = [];
let markerMap = new Map();     // fire_id → L.circleMarker
let markerLayer = null;        // L.layerGroup
let trailLayer = null;         // L.layerGroup for event trails
let boundaryLayer = null;      // L.layerGroup for GeoJSON state boundary
let selectedFireId = null;
let mapInstance = null;

// Time range state: '24h' (default), '7d', '31d', 'custom'
let selectedTimeRange = "24h";

// ── DOM refs ──────────────────────────────────────────────────
const $regionLabel     = document.getElementById("regionLabel");
const $statDetections  = document.getElementById("statDetections");
const $statEvents      = document.getElementById("statEvents");
const $statFacilities  = document.getElementById("statFacilities");
const $statPredictions = document.getElementById("statPredictions");
const $loadingOverlay  = document.getElementById("loadingOverlay");
const $loadingText     = document.getElementById("loadingText");
const $loadingSub      = document.getElementById("loadingSub");
const $errorBanner     = document.getElementById("errorBanner");
const $errorIcon       = document.getElementById("errorIcon");
const $errorMessage    = document.getElementById("errorMessage");
const $filterBar       = document.getElementById("filterBar");
const $filterClass     = document.getElementById("filterClassification");
const $filterConf      = document.getElementById("filterConfidence");
const $filterDayNight  = document.getElementById("filterDayNight");
const $filterDateStart = document.getElementById("filterDateStart");
const $filterDateEnd   = document.getElementById("filterDateEnd");
const $filterResetBtn  = document.getElementById("filterResetBtn");
const $filterCount     = document.getElementById("filterCount");
const $detailPanel     = document.getElementById("detailPanel");
const $panelBody       = document.getElementById("panelBody");
const $panelTitle      = document.getElementById("panelTitle");
const $panelCloseBtn   = document.getElementById("panelCloseBtn");
const $connectionDot   = document.getElementById("connectionDot");
const $connectionLabel = document.getElementById("connectionLabel");
const $legend          = document.getElementById("legend");
const $btnSyncFeed     = document.getElementById("btnSyncFeed");
const $btnRange24h     = document.getElementById("btnRange24h");
const $btnRange7d      = document.getElementById("btnRange7d");
const $btnRange31d     = document.getElementById("btnRange31d");

// ── Point-in-Polygon (Ray-Casting for GeoJSON) ─────────────────
function pointInPolygon(point, vs) {
  // point = [lon, lat], vs = [[lon, lat], [lon, lat], ...]
  const x = point[0], y = point[1];
  let inside = false;
  for (let i = 0, j = vs.length - 1; i < vs.length; j = i++) {
    const xi = vs[i][0], yi = vs[i][1];
    const xj = vs[j][0], yj = vs[j][1];
    const intersect = ((yi > y) !== (yj > y)) &&
      (x < (xj - xi) * (y - yi) / (yj - yi) + xi);
    if (intersect) inside = !inside;
  }
  return inside;
}

function isPointInGeometry(point, geometry) {
  if (!geometry) return false;
  if (geometry.type === "Polygon") {
    if (!pointInPolygon(point, geometry.coordinates[0])) return false;
    for (let h = 1; h < geometry.coordinates.length; h++) {
      if (pointInPolygon(point, geometry.coordinates[h])) return false; // within hole
    }
    return true;
  } else if (geometry.type === "MultiPolygon") {
    for (let p = 0; p < geometry.coordinates.length; p++) {
      const polyCoords = geometry.coordinates[p];
      if (pointInPolygon(point, polyCoords[0])) {
        let inHole = false;
        for (let h = 1; h < polyCoords.length; h++) {
          if (pointInPolygon(point, polyCoords[h])) { inHole = true; break; }
        }
        if (!inHole) return true;
      }
    }
    return false;
  }
  return false;
}

function isPointInGeoJSON(lat, lon, geojson) {
  if (!geojson) return true; // fallback if boundary not yet loaded
  const pt = [lon, lat];
  if (geojson.type === "FeatureCollection") {
    for (const feat of geojson.features) {
      if (isPointInGeometry(pt, feat.geometry)) return true;
    }
    return false;
  } else if (geojson.type === "Feature") {
    return isPointInGeometry(pt, geojson.geometry);
  } else if (geojson.type === "Polygon" || geojson.type === "MultiPolygon") {
    return isPointInGeometry(pt, geojson);
  }
  return false;
}

// ── Map setup ─────────────────────────────────────────────────
function initMap() {
  if ($regionLabel) {
    $regionLabel.textContent = REGION.name;
  }

  mapInstance = L.map("map", {
    center: REGION.center,
    zoom: REGION.zoom,
    zoomControl: true,
    attributionControl: true,
  });

  // Standard OpenStreetMap Tile Layer (No API key required)
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a> contributors | NASA FIRMS | NIC State GIS',
    maxZoom: 19,
  }).addTo(mapInstance);

  boundaryLayer = L.layerGroup().addTo(mapInstance);
  markerLayer   = L.layerGroup().addTo(mapInstance);
  trailLayer    = L.layerGroup().addTo(mapInstance);
}

// ── GeoJSON Boundary Loader ───────────────────────────────────
async function loadMaharashtraBoundary() {
  try {
    const res = await fetch("maharashtra.geojson");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    maharashtraGeoJSON = await res.json();

    // Render boundary on the map
    boundaryLayer.clearLayers();
    const geoLayer = L.geoJSON(maharashtraGeoJSON, {
      style: {
        color: "#3b82f6",
        weight: 2,
        opacity: 0.9,
        dashArray: "6, 4",
        fillColor: "#3b82f6",
        fillOpacity: 0.04,
      },
    }).addTo(boundaryLayer);

    // Fit map bounds to Maharashtra shape
    mapInstance.fitBounds(geoLayer.getBounds(), { padding: [30, 30] });
  } catch (err) {
    console.warn("Could not load local maharashtra.geojson, proceeding with bbox", err);
  }
}

// ── API helpers ───────────────────────────────────────────────
async function apiFetch(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, options);
  if (!res.ok) throw new Error(`API ${res.status}: ${path}`);
  return res.json();
}

// ── Data loading (Two-Stage Pipeline with Backend Time Scoping) ──
async function loadAllFires(timeRange = selectedTimeRange, customStart = null, customEnd = null) {
  selectedTimeRange = timeRange;
  updateTimeRangeButtons();

  if (!maharashtraGeoJSON) {
    showLoading("Loading Maharashtra GIS boundary…", "Initializing official state administrative polygon");
    await loadMaharashtraBoundary();
  }

  const rangeLabel = timeRange === "24h" ? "last 24 hours" : timeRange === "7d" ? "last 7 days" : timeRange === "31d" ? "last 31 days" : "custom window";
  showLoading("Fetching NASA FIRMS live detections…", `Querying ${rangeLabel} from backend`);

  try {
    // Stage 1: Spatial bounding box + backend time-window filtering
    const queryParams = new URLSearchParams({
      limit: "1000",
      min_lat: REGION.bbox.minLat.toString(),
      max_lat: REGION.bbox.maxLat.toString(),
      min_lon: REGION.bbox.minLon.toString(),
      max_lon: REGION.bbox.maxLon.toString(),
    });

    const now = new Date();
    if (timeRange === "24h") {
      queryParams.set("hours", "24");
      const startDate = new Date(now.getTime() - 24 * 60 * 60 * 1000);
      $filterDateStart.value = startDate.toISOString().slice(0, 10);
      $filterDateEnd.value = now.toISOString().slice(0, 10);
    } else if (timeRange === "7d") {
      queryParams.set("days", "7");
      const startDate = new Date(now.getTime() - 7 * 24 * 60 * 60 * 1000);
      $filterDateStart.value = startDate.toISOString().slice(0, 10);
      $filterDateEnd.value = now.toISOString().slice(0, 10);
    } else if (timeRange === "31d") {
      queryParams.set("days", "31");
      const startDate = new Date(now.getTime() - 31 * 24 * 60 * 60 * 1000);
      $filterDateStart.value = startDate.toISOString().slice(0, 10);
      $filterDateEnd.value = now.toISOString().slice(0, 10);
    } else if (timeRange === "custom") {
      if (customStart) queryParams.set("start_date", customStart + "T00:00:00");
      if (customEnd) queryParams.set("end_date", customEnd + "T23:59:59");
    }

    rawBboxFires = await apiFetch(`/fires?${queryParams.toString()}`);
    setConnectionOnline();

    // Stage 2: Authoritative Point-in-Polygon filtering
    showLoading("Applying Administrative Polygon Filter…", "Verifying points strictly within Maharashtra");
    if (maharashtraGeoJSON) {
      allFires = rawBboxFires.filter(f => isPointInGeoJSON(f.latitude, f.longitude, maharashtraGeoJSON));
    } else {
      allFires = rawBboxFires;
    }

    // Reset selected fire if no longer in active dataset
    if (selectedFireId && !allFires.some(f => f.id === selectedFireId)) {
      closeDetailPanel();
    }

    showLoading("Running AI Source Classifications…", `0 / ${allFires.length} Maharashtra thermal anomalies classified`);
    await loadAllDetails();

    applyFilters();
    hideLoading();
  } catch (err) {
    console.error("Failed to load fires:", err);
    setConnectionOffline();
    showError("Failed to load fire detections. Ensure backend is running on http://localhost:8000");
    hideLoading();
  }
}

// ── Time Range Selector Logic ─────────────────────────────────
function setTimeRange(rangeType) {
  selectedTimeRange = rangeType;
  updateTimeRangeButtons();
  loadAllFires(rangeType);
}

function updateTimeRangeButtons() {
  [$btnRange24h, $btnRange7d, $btnRange31d].forEach(btn => {
    if (btn) btn.classList.remove("active");
  });

  if (selectedTimeRange === "24h" && $btnRange24h) $btnRange24h.classList.add("active");
  if (selectedTimeRange === "7d" && $btnRange7d) $btnRange7d.classList.add("active");
  if (selectedTimeRange === "31d" && $btnRange31d) $btnRange31d.classList.add("active");
}

async function loadAllDetails() {
  const CONCURRENCY = 20;
  let completed = 0;

  const queue = [...allFires];
  const workers = [];

  for (let i = 0; i < Math.min(CONCURRENCY, queue.length); i++) {
    workers.push(processQueue());
  }

  async function processQueue() {
    while (queue.length > 0) {
      const fire = queue.shift();
      try {
        const detail = await apiFetch(`/fires/${fire.id}/detail`);
        fireDetails.set(fire.id, detail);
      } catch (e) {
        console.warn(`Detail fetch failed for fire ${fire.id}`, e);
      }
      completed++;
      if (completed % 10 === 0 || completed === allFires.length) {
        $loadingSub.textContent = `${completed} / ${allFires.length} anomalies classified`;
        updateStats();
      }
    }
  }

  await Promise.all(workers);
  updateStats();
}

// ── Stats Calculation (Active Filtered Detections) ─────────────
function updateStats() {
  // Thermal detections in the currently active filter window
  $statDetections.textContent = filteredFires.length.toLocaleString();

  // Unique fire events derived from active detections
  const eventIds = new Set();
  let predictionCount = 0;

  for (const fire of filteredFires) {
    const d = fireDetails.get(fire.id);
    if (d?.event_id != null) eventIds.add(d.event_id);
    if (d?.classification) predictionCount++;
  }

  $statEvents.textContent = eventIds.size.toLocaleString();
  $statPredictions.textContent = predictionCount.toLocaleString();
}

// ── Filtering Engine ──────────────────────────────────────────
function applyFilters() {
  const classFilter    = $filterClass.value;
  const confFilter     = parseInt($filterConf.value, 10);
  const dayNightFilter  = $filterDayNight.value;

  filteredFires = allFires.filter(fire => {
    // 1. Confidence Filter
    if (confFilter > 0 && (fire.confidence == null || fire.confidence < confFilter)) {
      return false;
    }

    // 2. Day/Night Filter
    if (dayNightFilter !== "all" && fire.day_night !== dayNightFilter) {
      return false;
    }

    // 3. Classification Filter
    if (classFilter !== "all") {
      const detail = fireDetails.get(fire.id);
      const predicted = detail?.classification?.predicted_class;
      if (predicted !== classFilter) return false;
    }

    return true;
  });

  renderMarkers();
  updateStats();

  let rangeTag = "Live 24h";
  if (selectedTimeRange === "7d") rangeTag = "Last 7 Days";
  if (selectedTimeRange === "31d") rangeTag = "Last 31 Days";
  if (selectedTimeRange === "custom") rangeTag = "Custom Range";

  $filterCount.textContent = `${filteredFires.length} / ${allFires.length} in Maharashtra (${rangeTag})`;
}

// ── Marker rendering ─────────────────────────────────────────
function renderMarkers() {
  markerLayer.clearLayers();
  markerMap.clear();

  filteredFires.forEach(fire => {
    const detail = fireDetails.get(fire.id);
    const predicted = detail?.classification?.predicted_class;
    const color = classColor(predicted);

    // Radius scaling based on Fire Radiative Power (FRP)
    const baseRadius = 7;
    const frpBoost = fire.frp ? Math.min(fire.frp / 20, 6) : 0;
    const radius = baseRadius + frpBoost;

    const isSelected = selectedFireId === fire.id;

    const marker = L.circleMarker([fire.latitude, fire.longitude], {
      radius: isSelected ? radius + 4 : radius,
      color: isSelected ? "#ffffff" : color,
      fillColor: color,
      fillOpacity: isSelected ? 0.95 : 0.85,
      weight: isSelected ? 3 : 1.5,
      opacity: 1,
    });

    const popupHTML = buildPopupHTML(fire, detail);
    marker.bindPopup(popupHTML, { maxWidth: 280, closeButton: true });

    marker.on("click", () => {
      selectFire(fire.id);
    });

    marker.addTo(markerLayer);
    markerMap.set(fire.id, marker);
  });
}

function selectFire(fireId) {
  selectedFireId = fireId;
  openDetailPanel(fireId);
  renderMarkers();
}

function buildPopupHTML(fire, detail) {
  const predicted = detail?.classification?.predicted_class;
  const conf = detail?.classification?.model_confidence;
  const confPct = conf != null ? (conf * 100).toFixed(0) + "%" : null;

  let html = `<div class="popup-fire-id">Thermal Anomaly #${fire.id} (Maharashtra)</div>`;

  if (predicted) {
    html += `<div class="popup-classification"><span class="classification-badge ${predicted}">${classLabel(predicted)}</span></div>`;
  }

  html += `
    <div class="popup-row"><span class="popup-row-label">FIRMS Conf.</span><span class="popup-row-value">${fire.confidence != null ? fire.confidence + "%" : "N/A"}</span></div>
    <div class="popup-row"><span class="popup-row-label">FRP</span><span class="popup-row-value">${fire.frp != null ? fire.frp.toFixed(1) + " MW" : "N/A"}</span></div>
    <div class="popup-row"><span class="popup-row-label">Brightness</span><span class="popup-row-value">${fire.brightness != null ? fire.brightness.toFixed(1) + " K" : "N/A"}</span></div>
    <div class="popup-row"><span class="popup-row-label">Satellite</span><span class="popup-row-value">${fire.satellite ?? "N/A"} (${fire.instrument ?? "VIIRS"})</span></div>
    <div class="popup-row"><span class="popup-row-label">Acquired</span><span class="popup-row-value">${formatDateTime(fire.acquired_at)}</span></div>
  `;

  if (confPct) {
    html += `<div class="popup-row"><span class="popup-row-label">AI Model Conf.</span><span class="popup-row-value">${confPct}</span></div>`;
  }

  html += `<button class="popup-detail-btn" onclick="window.openDetailPanel(${fire.id})">Inspect Intelligence Dossier →</button>`;

  return html;
}

// ── Detail Panel ──────────────────────────────────────────────
async function openDetailPanel(fireId) {
  selectedFireId = fireId;
  $detailPanel.classList.add("open");
  $filterBar.classList.add("panel-open");
  $panelTitle.textContent = `Thermal Anomaly #${fireId} (Maharashtra)`;
  $panelBody.innerHTML = `<div class="panel-loading"><div class="loading-spinner"></div><span>Loading intelligence data…</span></div>`;

  try {
    let detail = fireDetails.get(fireId);
    if (!detail) {
      detail = await apiFetch(`/fires/${fireId}/detail`);
      fireDetails.set(fireId, detail);
    }

    renderDetailPanel(detail);
  } catch (err) {
    console.error("Detail fetch failed:", err);
    $panelBody.innerHTML = `<div class="panel-loading"><span style="color: var(--color-danger);">Failed to load detection intelligence.</span></div>`;
  }
}

function renderDetailPanel(detail) {
  const d = detail;
  const cls = d.classification;
  const ctx = d.context;
  const label = d.ground_truth_label;

  let html = "";

  // ── AI Source Classification ──
  html += `<div class="panel-section">`;
  html += `<div class="panel-section-header"><span class="panel-section-icon">🤖</span><span class="panel-section-title">AI Source Classification</span></div>`;

  if (cls) {
    html += `<div class="panel-row"><span class="panel-row-label">Predicted Source</span><span class="panel-row-value"><span class="classification-badge ${cls.predicted_class}">${classLabel(cls.predicted_class)}</span></span></div>`;

    const confPct = (cls.model_confidence * 100).toFixed(1);
    const confLevel = cls.model_confidence >= 0.7 ? "high" : cls.model_confidence >= 0.4 ? "medium" : "low";
    html += `
      <div class="panel-row">
        <span class="panel-row-label">Model Confidence</span>
        <span class="panel-row-value">
          <div class="confidence-bar-container">
            <div class="confidence-bar"><div class="confidence-bar-fill ${confLevel}" style="width: ${confPct}%"></div></div>
            <span class="confidence-value">${confPct}%</span>
          </div>
        </span>
      </div>`;
    html += `<div class="panel-row"><span class="panel-row-label">Classifier</span><span class="panel-row-value mono">${cls.model_version ?? "rf_v1_baseline"} (Random Forest)</span></div>`;
  } else {
    html += `<div class="panel-row"><span class="panel-row-label">Status</span><span class="panel-row-value" style="color: var(--text-muted);">No baseline prediction available</span></div>`;
  }

  html += `<div class="info-callout"><span class="info-callout-icon">ℹ</span><span><b>Baseline Random Forest Model:</b> Prototype classifier trained on initial labeled samples. Features include spatial coordinates, brightness temperature, FRP, day/night pass, and FIRMS confidence.</span></div>`;
  html += `</div>`;

  // ── Reference / Heuristic Label (if available) ──
  if (label) {
    html += `<div class="panel-section">`;
    html += `<div class="panel-section-header"><span class="panel-section-icon">🏷</span><span class="panel-section-title">Reference / Heuristic Label</span></div>`;
    html += `<div class="panel-row"><span class="panel-row-label">Label Type</span><span class="panel-row-value">${formatLabelText(label.label)}</span></div>`;
    html += `<div class="panel-row"><span class="panel-row-label">Label Source</span><span class="panel-row-value mono">${label.source}</span></div>`;
    html += `<div class="panel-row"><span class="panel-row-label">Verification Level</span><span class="panel-row-value">${capitalize(label.confidence)} Confidence</span></div>`;
    html += `<div class="info-callout" style="border-color: rgba(245,158,11,0.2); background: rgba(245,158,11,0.06);"><span class="info-callout-icon" style="color: var(--color-warning);">⚠️</span><span>Reference label generated via heuristic rules / spatial match (not ground-truth field audit).</span></div>`;
    html += `</div>`;
  }

  // ── FIRMS Detection ──
  html += `<div class="panel-section">`;
  html += `<div class="panel-section-header"><span class="panel-section-icon">🛰</span><span class="panel-section-title">NASA FIRMS Thermal Detection</span></div>`;
  html += `<div class="panel-row"><span class="panel-row-label">Detection ID</span><span class="panel-row-value mono">#${d.fire_id}</span></div>`;
  html += `<div class="panel-row"><span class="panel-row-label">Coordinates</span><span class="panel-row-value mono">${d.latitude.toFixed(5)}°N, ${d.longitude.toFixed(5)}°E</span></div>`;
  html += `<div class="panel-row"><span class="panel-row-label">Acquired At</span><span class="panel-row-value">${formatDateTime(d.acquired_at)}</span></div>`;

  const rawFire = allFires.find(f => f.id === d.fire_id);
  if (rawFire) {
    html += `<div class="panel-row"><span class="panel-row-label">Satellite / Sensor</span><span class="panel-row-value">${rawFire.satellite ?? "Suomi-NPP / NOAA"} (${rawFire.instrument ?? "VIIRS"})</span></div>`;
  }

  html += `<div class="panel-row"><span class="panel-row-label">FIRMS Confidence</span><span class="panel-row-value mono">${d.firms_confidence != null ? d.firms_confidence + "%" : "N/A"}</span></div>`;
  html += `<div class="panel-row"><span class="panel-row-label">Brightness Temp</span><span class="panel-row-value mono">${d.brightness != null ? d.brightness.toFixed(2) + " K" : "N/A"}</span></div>`;
  html += `<div class="panel-row"><span class="panel-row-label">Fire Radiative Power</span><span class="panel-row-value mono">${d.frp != null ? d.frp.toFixed(2) + " MW" : "N/A"}</span></div>`;
  html += `<div class="panel-row"><span class="panel-row-label">Orbit Pass</span><span class="panel-row-value">${d.day_night === "D" ? "☀️ Day Pass" : d.day_night === "N" ? "🌙 Night Pass" : "N/A"}</span></div>`;
  html += `</div>`;

  // ── Contextual Analysis (Maharashtra OSM + ESA WorldCover) ──
  if (ctx) {
    html += `<div class="panel-section">`;
    html += `<div class="panel-section-header"><span class="panel-section-icon">🏭</span><span class="panel-section-title">Contextual Intelligence (Maharashtra)</span></div>`;

    if (ctx.nearest_facility_name || ctx.nearest_facility_type) {
      html += `<div class="panel-row"><span class="panel-row-label">Nearest Facility</span><span class="panel-row-value">${ctx.nearest_facility_name || "Industrial Facility / Zone"}</span></div>`;
      html += `<div class="panel-row"><span class="panel-row-label">Facility Type</span><span class="panel-row-value">${formatFacilityType(ctx.nearest_facility_type)}</span></div>`;
    }
    if (ctx.distance_to_facility_m != null) {
      const isNearby = ctx.distance_to_facility_m <= 2000;
      html += `
        <div class="panel-row">
          <span class="panel-row-label">Facility Proximity</span>
          <span class="panel-row-value mono" style="${isNearby ? 'color: var(--color-industrial); font-weight: 700;' : ''}">
            ${formatDistance(ctx.distance_to_facility_m)} ${isNearby ? '(Immediate Industrial Vicinity)' : ''}
          </span>
        </div>`;
    }
    if (ctx.land_cover) {
      html += `<div class="panel-row"><span class="panel-row-label">ESA Land Cover</span><span class="panel-row-value">${formatLandCover(ctx.land_cover)}</span></div>`;
    }
    html += `<div style="font-size: 10px; color: var(--text-muted); margin-top: 6px;">Correlated against OpenStreetMap Maharashtra dataset (8,328 facilities) + ESA WorldCover 10m.</div>`;
    html += `</div>`;
  }

  // ── Fire Event (Spatiotemporal Cluster) ──
  if (d.event_id != null) {
    html += `<div class="panel-section" id="eventSection">`;
    html += `<div class="panel-section-header"><span class="panel-section-icon">⏱</span><span class="panel-section-title">Spatiotemporal Fire Event</span></div>`;
    html += `<div class="panel-row"><span class="panel-row-label">Cluster Event ID</span><span class="panel-row-value mono">#${d.event_id}</span></div>`;
    html += `<div id="eventTrailContent"></div>`;
    html += `<button class="event-trail-btn" id="loadTrailBtn" onclick="window.loadEventTrail(${d.event_id})">⏱ View Event Temporal Trail</button>`;
    html += `</div>`;
  }

  $panelBody.innerHTML = html;
}

// ── Event Trail ───────────────────────────────────────────────
async function loadEventTrail(eventId) {
  const btn = document.getElementById("loadTrailBtn");
  const container = document.getElementById("eventTrailContent");
  if (btn) { btn.disabled = true; btn.textContent = "Loading event trail…"; }

  try {
    const trail = await apiFetch(`/events/${eventId}/trail`);
    renderEventTrail(trail, container);
    drawTrailOnMap(trail);
    if (btn) btn.style.display = "none";
  } catch (err) {
    console.error("Trail fetch failed:", err);
    if (btn) { btn.disabled = false; btn.textContent = "⚠️ Retry Trail"; }
  }
}

function renderEventTrail(trail, container) {
  if (!container) return;

  let html = "";
  html += `<div class="panel-row"><span class="panel-row-label">First Detected</span><span class="panel-row-value">${formatDateTime(trail.first_seen)}</span></div>`;
  html += `<div class="panel-row"><span class="panel-row-label">Last Detected</span><span class="panel-row-value">${formatDateTime(trail.last_seen)}</span></div>`;
  html += `<div class="panel-row"><span class="panel-row-label">Pixel Observations</span><span class="panel-row-value mono">${trail.observation_count} detection(s)</span></div>`;
  html += `<div class="panel-row"><span class="panel-row-label">Satellite Passes</span><span class="panel-row-value mono">${trail.distinct_pass_count} pass(es)</span></div>`;

  if (trail.trail && trail.trail.length > 0) {
    html += `<div style="margin-top: var(--space-md); font-size: 10px; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.05em; font-weight: 600; margin-bottom: 6px;">Member Detections (${trail.trail.length})</div>`;
    trail.trail.forEach((member, idx) => {
      const isCurrent = member.fire_id === selectedFireId;
      html += `
        <div class="trail-member ${isCurrent ? 'selected' : ''}" onclick="window.panToFire(${member.latitude}, ${member.longitude}, ${member.fire_id})">
          <span class="trail-member-index">${idx + 1}</span>
          <span>Detection #${member.fire_id} ${isCurrent ? '(Active)' : ''}</span>
          <span style="color: var(--text-muted); font-size: 10px;">${member.frp != null ? member.frp.toFixed(1) + ' MW' : '—'}</span>
          <span class="trail-member-time">${formatTime(member.acquired_at)}</span>
        </div>`;
    });
  }

  container.innerHTML = html;
}

function drawTrailOnMap(trail) {
  clearTrail();

  if (!trail.trail || trail.trail.length === 0) return;

  trail.trail.forEach((member, idx) => {
    const isCurrent = member.fire_id === selectedFireId;
    const marker = L.circleMarker([member.latitude, member.longitude], {
      radius: isCurrent ? 10 : 8,
      color: isCurrent ? "#60a5fa" : "#38bdf8",
      fillColor: isCurrent ? "#3b82f6" : "#0284c7",
      fillOpacity: isCurrent ? 0.95 : 0.7,
      weight: 2,
      opacity: 1,
    });

    marker.bindTooltip(`Pass #${idx + 1} • #${member.fire_id} • ${formatTime(member.acquired_at)}`, {
      direction: "top",
      className: "trail-tooltip",
      permanent: false,
    });

    marker.on("click", () => {
      openDetailPanel(member.fire_id);
    });

    marker.addTo(trailLayer);
  });

  if (trail.trail.length > 1) {
    const latlngs = trail.trail.map(m => [m.latitude, m.longitude]);
    L.polyline(latlngs, {
      color: "#60a5fa",
      weight: 2.5,
      opacity: 0.8,
      dashArray: "6, 6",
    }).addTo(trailLayer);
  }

  const bounds = L.latLngBounds(trail.trail.map(m => [m.latitude, m.longitude]));
  mapInstance.fitBounds(bounds, { padding: [80, 80], maxZoom: 14 });
}

function clearTrail() {
  if (trailLayer) trailLayer.clearLayers();
}

function panToFire(lat, lng, fireId) {
  mapInstance.setView([lat, lng], 13, { animate: true });
  if (fireId && fireId !== selectedFireId) {
    openDetailPanel(fireId);
  }
}

// ── Close Panel ───────────────────────────────────────────────
function closeDetailPanel() {
  $detailPanel.classList.remove("open");
  $filterBar.classList.remove("panel-open");
  selectedFireId = null;
  clearTrail();
  renderMarkers();
}

// ── Live Feed Sync (Compatibility with /api/live/update) ──────
async function syncLiveFeed() {
  if (!$btnSyncFeed) return;
  $btnSyncFeed.classList.add("syncing");
  $btnSyncFeed.disabled = true;

  try {
    // Attempt live pipeline trigger
    try {
      await apiFetch("/live/update", { method: "POST" });
    } catch (e) {
      console.log("Live update endpoint called, reloading data...", e);
    }

    // Refresh fire dataset
    await loadAllFires();
    showSuccess("Live FIRMS feed synced successfully");
  } catch (err) {
    console.error("Sync feed error:", err);
    showError("Could not sync live feed");
  } finally {
    if ($btnSyncFeed) {
      $btnSyncFeed.classList.remove("syncing");
      $btnSyncFeed.disabled = false;
    }
  }
}

// ── UI Helpers ────────────────────────────────────────────────
function showLoading(text, sub) {
  $loadingOverlay.classList.remove("hidden");
  if (text) $loadingText.textContent = text;
  if (sub) $loadingSub.textContent = sub;
}

function hideLoading() {
  $loadingOverlay.classList.add("hidden");
}

function showError(msg) {
  if ($errorIcon) $errorIcon.textContent = "⚠️";
  $errorMessage.textContent = msg;
  $errorBanner.className = "error-banner visible";
  setTimeout(() => $errorBanner.classList.remove("visible"), 6000);
}

function showSuccess(msg) {
  if ($errorIcon) $errorIcon.textContent = "✓";
  $errorMessage.textContent = msg;
  $errorBanner.className = "error-banner success visible";
  setTimeout(() => $errorBanner.classList.remove("visible"), 4000);
}

function setConnectionOnline() {
  $connectionDot.classList.remove("offline");
  $connectionLabel.textContent = "API Live · Live Feed";
}

function setConnectionOffline() {
  $connectionDot.classList.add("offline");
  $connectionLabel.textContent = "API Offline";
}

// ── Formatters ────────────────────────────────────────────────
function formatDateTime(isoStr) {
  if (!isoStr) return "N/A";
  const d = new Date(isoStr);
  return d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) +
    " " + d.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", hour12: false }) + " UTC";
}

function formatTime(isoStr) {
  if (!isoStr) return "";
  const d = new Date(isoStr);
  return d.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", hour12: false }) + " UTC";
}

function formatDistance(meters) {
  if (meters == null) return "N/A";
  if (meters < 1000) return meters.toFixed(0) + " m";
  return (meters / 1000).toFixed(1) + " km";
}

function formatFacilityType(type) {
  if (!type) return "N/A";
  return type.replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase());
}

function formatLandCover(lc) {
  if (!lc) return "N/A";
  return lc.replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase());
}

function formatLabelText(label) {
  if (!label) return "N/A";
  return label.replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase());
}

function capitalize(str) {
  if (!str) return "N/A";
  return str.charAt(0).toUpperCase() + str.slice(1);
}

// ── Event listeners ───────────────────────────────────────────
$panelCloseBtn.addEventListener("click", closeDetailPanel);

// Time range button events
if ($btnRange24h) $btnRange24h.addEventListener("click", () => setTimeRange("24h"));
if ($btnRange7d)  $btnRange7d.addEventListener("click", () => setTimeRange("7d"));
if ($btnRange31d) $btnRange31d.addEventListener("click", () => setTimeRange("31d"));

// Filter inputs change events
$filterClass.addEventListener("change", applyFilters);
$filterConf.addEventListener("change", applyFilters);
$filterDayNight.addEventListener("change", applyFilters);

$filterDateStart.addEventListener("change", () => {
  selectedTimeRange = "custom";
  [$btnRange24h, $btnRange7d, $btnRange31d].forEach(b => b?.classList.remove("active"));
  loadAllFires("custom", $filterDateStart.value, $filterDateEnd.value);
});

$filterDateEnd.addEventListener("change", () => {
  selectedTimeRange = "custom";
  [$btnRange24h, $btnRange7d, $btnRange31d].forEach(b => b?.classList.remove("active"));
  loadAllFires("custom", $filterDateStart.value, $filterDateEnd.value);
});

// Reset Button
$filterResetBtn.addEventListener("click", () => {
  $filterClass.value = "all";
  $filterConf.value = "0";
  $filterDayNight.value = "all";
  setTimeRange("24h");
});

// Sync Feed Button
if ($btnSyncFeed) {
  $btnSyncFeed.addEventListener("click", syncLiveFeed);
}

// Interactive Legend: click class to filter
if ($legend) {
  $legend.querySelectorAll(".legend-item").forEach(item => {
    item.addEventListener("click", () => {
      const cls = item.getAttribute("data-class");
      if ($filterClass.value === cls) {
        $filterClass.value = "all";
      } else {
        $filterClass.value = cls;
      }
      applyFilters();
    });
  });
}

// Allow Escape key to close panel
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeDetailPanel();
});

// ── Global Exports for inline DOM events ──────────────────────
window.openDetailPanel = openDetailPanel;
window.loadEventTrail  = loadEventTrail;
window.panToFire       = panToFire;
window.closeDetailPanel = closeDetailPanel;
window.setTimeRange    = setTimeRange;
window.syncLiveFeed    = syncLiveFeed;

// ── Init ──────────────────────────────────────────────────────
initMap();
loadAllFires();