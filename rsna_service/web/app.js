import {packDicomStudy} from "./dicom-zip.js?v=1";

const element = (id) => document.getElementById(id);
const UUID_PATTERN = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
const SINGLE_UPLOAD = 4_000_000;
const CHUNK_SIZE = 3_500_000;
const MAX_DICOM_FILES = 2200;
const MAX_DICOM_SLICE = 24 * 1024 * 1024;
const MAX_DICOM_TOTAL = 128 * 1024 * 1024;
const labels = {
  queued: "En cola", validating: "Validando", validated: "Validado", preparing: "Preparando",
  scoring: "Calculando puntajes", publishing: "Publicando", completed: "Completado",
  failed: "Falló", rejected: "Rechazado",
};
const terminal = new Set(["completed", "failed", "rejected"]);
const errors = {
  invalid_zip: "El archivo no es un ZIP válido. Elegí otro archivo.",
  empty_archive: "El ZIP está vacío. Elegí un archivo que contenga los cortes.",
  zip_required: "Elegí un archivo con extensión .zip.",
  archive_too_large: "El ZIP supera el tamaño máximo de carga.",
  expanded_archive_too_large: "El ZIP supera el tamaño permitido al descomprimirlo.",
  unsafe_archive: "El ZIP contiene rutas o archivos que Artia no admite.",
  unexpected_zip_member: "El ZIP debe contener cortes DICOM y, si corresponde, el catálogo de series.",
  invalid_slice_count: "La cantidad de cortes está fuera del rango permitido.",
  invalid_dicom: "Artia no pudo leer al menos uno de los archivos DICOM.",
  invalid_dicom_id: "Al menos un corte tiene datos de identificación DICOM inválidos.",
  unsupported_dicom: "El estudio debe contener imágenes de resonancia monocromáticas de un solo cuadro.",
  unsupported_dicom_size: "Un corte DICOM supera el tamaño permitido.",
  invalid_geometry: "Faltan datos de orientación o posición de los cortes.",
  multiple_studies: "Los cortes pertenecen a más de un estudio. Seleccioná una sola resonancia.",
  duplicate_instance: "El estudio tiene un corte DICOM duplicado.",
  mixed_series_geometry: "Una serie combina cortes con orientaciones incompatibles.",
  invalid_series_catalog: "El catálogo no coincide con las series del ZIP.",
  archive_checksum_mismatch: "La huella del archivo difiere de la que se registró al cargarlo.",
  upload_incomplete: "Quedaron partes sin recibir. Volvé a enviar el ZIP.",
  upload_part_conflict: "Una parte del ZIP difiere de la recibida. Volvé a enviar el archivo.",
  upload_again: "Volvé a subir el mismo ZIP para reintentar.",
  retry_limit: "Este estudio ya alcanzó el límite de intentos.",
  inference_unavailable: "Train004 tuvo una falla temporal. Podés reintentar.",
  storage_unavailable: "El almacenamiento está temporalmente inaccesible.",
  study_not_found: "No se encontró ese estudio. Revisá el UUID o volvé a abrirlo desde su historial.",
  result_not_ready: "El informe todavía no está disponible.",
};
const date = new Intl.DateTimeFormat("es-AR", {dateStyle: "short", timeStyle: "short"});
const score = new Intl.NumberFormat("es-AR", {minimumFractionDigits: 3, maximumFractionDigits: 3});
const number = new Intl.NumberFormat("es-AR", {maximumFractionDigits: 1});
const count = new Intl.NumberFormat("es-AR");
const runtime = {cloud: false, limit: 800 * 1024 * 1024};
let selected = null;
let uploading = false;
let currentStudy = null;
let generation = 0;
let polling = null;

function text(id, value, error = false) {
  const node = element(id);
  if (node.textContent !== value) node.textContent = value;
  node.classList.toggle("error", error);
}

function el(tag, value) {
  const node = document.createElement(tag);
  if (value !== undefined) node.textContent = value;
  return node;
}

function sizeLabel(bytes) {
  const binary = !runtime.cloud;
  if (bytes < (binary ? 1024 : 1000) ** 2) {
    return `${number.format(bytes / (binary ? 1024 : 1000))} ${binary ? "KiB" : "KB"}`;
  }
  return `${number.format(bytes / (binary ? 1024 : 1000) ** 2)} ${binary ? "MiB" : "MB"}`;
}

async function api(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("No se pudo conectar con Artia. Revisá la conexión y volvé a intentar.");
  }
  const data = response.headers.get("content-type")?.includes("application/json") ? await response.json() : null;
  if (!response.ok) {
    const message = errors[data?.detail] || (response.status === 413 ? errors.archive_too_large : "Artia no pudo completar la operación. Volvé a intentar.");
    throw Object.assign(new Error(message), {status: response.status});
  }
  return data;
}

const isZip = (file) => file.name.toLowerCase().endsWith(".zip");

function selectionError(files, archive, bytes) {
  if (!files.length) return "";
  if (archive) {
    if (!archive.size) return errors.empty_archive;
    return archive.size > runtime.limit ? errors.archive_too_large : "";
  }
  if (!runtime.cloud) return errors.zip_required;
  if (files.some(isZip)) return "Elegí un solo ZIP o los archivos DICOM de una resonancia.";
  if (files.length < 3 || files.length > MAX_DICOM_FILES) {
    return `Seleccioná entre 3 y ${count.format(MAX_DICOM_FILES)} cortes DICOM de un solo estudio.`;
  }
  if (files.some((file) => !file.size || file.size > MAX_DICOM_SLICE)) return errors.unsupported_dicom_size;
  if (bytes > MAX_DICOM_TOTAL) return "La selección supera el tamaño permitido. Elegí menos series.";
  return "";
}

function choose(incoming = []) {
  const files = Array.from(incoming);
  const archive = files.length === 1 && isZip(files[0]) ? files[0] : null;
  const bytes = files.reduce((total, file) => total + file.size, 0);
  const error = selectionError(files, archive, bytes);
  selected = files.length && !error ? {archive, files} : null;
  if (!selected) element("file").value = "";
  element("drop-start").hidden = Boolean(selected);
  element("file-ready").hidden = !selected;
  text("upload-status", error, Boolean(error));
  if (selected) {
    text("file-name", archive ? archive.name : `${count.format(files.length)} archivos seleccionados`);
    text("file-size", sizeLabel(bytes));
    element("submit").focus();
  }
}

function properties(id, pairs) {
  element(id).replaceChildren(...pairs.map(([label, value]) => {
    const group = el("div");
    group.append(el("dt", label), el("dd", value));
    return group;
  }));
}

function setStage(node, stage) {
  node.className = "status";
  node.dataset.stage = stage;
  node.textContent = labels[stage] || stage;
}

function renderStudy(study) {
  const {id, stage, quality, events, attempt} = study;
  const problem = stage === "failed" || stage === "rejected";
  const messages = {
    queued: "El archivo está en cola para validar.", validated: runtime.cloud ? "Train004 está calculando los puntajes." : "",
    validating: "Artia está leyendo los cortes DICOM.", preparing: "Artia está preparando las imágenes.",
    scoring: "Train004 está calculando los puntajes.", publishing: "Artia está guardando el informe.",
  };
  element("stage").hidden = false;
  setStage(element("stage"), stage);
  text("study-id", `Estudio ${id.slice(0, 8)} · Intento ${attempt}`);
  text("study-status", problem ? (errors[study.error_code] || "No se pudo procesar el estudio.") : (messages[stage] || ""), problem);
  element("operator").hidden = stage !== "validated" || runtime.cloud;
  element("retry").hidden = stage !== "failed";
  element("copy").hidden = false;
  element("quality").hidden = !quality;
  if (quality) {
    const names = {Axial: "Axial", Coronal: "Coronal", Sagittal: "Sagital"};
    properties("quality", [
      ["Cortes", count.format(quality.dicom_count)], ["Series", count.format(quality.series_count)],
      ["Planos", quality.planes.map((plane) => names[plane] || plane).join(", ")],
    ]);
  }
  element("trace").hidden = false;
  text("uuid-copy-target", id);
  element("events").replaceChildren(...events.map((event) => {
    const row = el("li");
    row.append(el("strong", labels[event.stage] || event.stage), el("span", `${date.format(new Date(event.event_at))} · Intento ${event.attempt}`));
    return row;
  }));
}

function renderReport(id, report) {
  const path = `/api/studies/${id}/report`;
  element("csv").href = `${path}.csv`;
  element("json").href = `${path}.json`;
  text("model-description", `${report.model_name} · Inferencia de ${number.format(report.inference_ms / 1000)} s`);
  element("scores").replaceChildren(...report.predictions.map((prediction) => {
    const row = el("tr");
    const finding = el("th", prediction.label);
    finding.scope = "row";
    const value = el("td");
    const scale = el("span");
    scale.className = "score-value";
    const meter = el("span");
    meter.className = "score-bar";
    meter.setAttribute("aria-hidden", "true");
    const fill = el("span");
    fill.style.width = `${prediction.score * 100}%`;
    meter.append(fill);
    scale.append(meter, el("span", score.format(prediction.score)));
    value.append(scale);
    row.append(finding, value);
    return row;
  }));
  properties("provenance", [
    ["SHA-256 del ZIP", report.raw_sha256], ["SHA-256 del modelo", report.model_sha256],
    ["Versión de preparación", report.pipeline_version], ["SHA-256 de la preparación", report.prepared_sha256],
  ]);
  for (const value of element("provenance").querySelectorAll("dd")) {
    value.replaceChildren(el("code", value.textContent));
  }
  element("provenance").hidden = false;
  element("result").hidden = false;
}

async function watch(id, token) {
  try {
    const study = await api(`/api/studies/${id}`);
    if (token !== generation) return;
    renderStudy(study);
    if (study.stage === "completed") {
      const report = await api(`/api/studies/${id}/report.json`);
      if (token !== generation) return;
      renderReport(id, report);
    }
    if (terminal.has(study.stage)) refresh();
    else polling = setTimeout(() => watch(id, token), study.stage === "validated" ? 2400 : 1500);
  } catch (error) {
    if (token !== generation) return;
    text("study-status", error.message, true);
    element("stage").hidden = true;
    if (error.status !== 404) polling = setTimeout(() => watch(id, token), 5000);
  }
}

function openStudy(id, {moveFocus = false, remember = true} = {}) {
  currentStudy = id;
  clearTimeout(polling);
  element("estudio").hidden = false;
  for (const name of ["result", "trace", "quality", "copy", "retry", "operator", "provenance"]) element(name).hidden = true;
  element("trace").open = false;
  element("stage").hidden = false;
  setStage(element("stage"), "Consultando");
  text("study-id", `Estudio ${id.slice(0, 8)}`);
  text("study-status", "");
  text("copy-status", "");
  if (remember) {
    const address = new URL(window.location.href);
    address.searchParams.set("estudio", id);
    address.hash = "estudio";
    history.replaceState(null, "", address);
  }
  if (moveFocus) element("study-title").focus();
  watch(id, ++generation);
}

async function refresh() {
  try {
    const studies = await api("/api/studies");
    text("history-message", studies.length ? "" : "Todavía no hay estudios en el historial.");
    element("history-message").hidden = studies.length > 0;
    element("history-list").hidden = studies.length === 0;
    element("history-list").replaceChildren(...studies.map((study) => {
      const row = el("li");
      row.className = "history-row";
      const link = el("a", `Estudio ${study.id.slice(0, 8)}`);
      link.href = `/?estudio=${study.id}#estudio`;
      if (study.id === currentStudy) link.setAttribute("aria-current", "true");
      link.addEventListener("click", (event) => {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button) return;
        event.preventDefault();
        openStudy(study.id, {moveFocus: true});
      });
      const created = el("time", date.format(new Date(study.created_at)));
      created.dateTime = study.created_at;
      const status = el("span");
      setStage(status, study.stage);
      row.append(link, created, status);
      return row;
    }));
  } catch (error) {
    element("history-message").hidden = false;
    text("history-message", error.message, true);
  }
}

async function activity() {
  text("activity-status", "Consultando actividad…");
  try {
    const metrics = await api("/api/metrics/daily");
    text("activity-status", `Día ${metrics.day}`);
    const received = ["Estudios", count.format(metrics.studies)];
    const keys = {completed: "Completados", rejected: "Rechazados", failed: "Fallidos"};
    properties("activity-results", [received, ...Object.entries(keys).map(([stage, title]) => [title, count.format(metrics.by_stage[stage] || 0)])]);
  } catch (error) {
    text("activity-status", error.message, true);
  }
}

async function uploadStudy(file) {
  const options = {method: "POST", headers: {"Content-Type": "application/zip"}, body: file};
  if (!runtime.cloud || file.size <= SINGLE_UPLOAD) return api("/api/studies", options);
  const target = `/api/uploads/${crypto.randomUUID()}`;
  const parts = Math.ceil(file.size / CHUNK_SIZE);
  for (let index = 0; index < parts; index++) {
    text("upload-status", `Subiendo parte ${index + 1} de ${parts}…`);
    await api(`${target}/${index}`, {method: "PUT", body: file.slice(index * CHUNK_SIZE, (index + 1) * CHUNK_SIZE)});
  }
  text("upload-status", "Archivos recibidos. Validando el estudio y calculando los puntajes…");
  return api(`${target}/complete`, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({parts})});
}

async function uploadSelection() {
  if (!selected.archive) {
    text("upload-status", "Preparando los archivos DICOM…");
    selected.archive = await packDicomStudy(selected.files, runtime.limit);
  }
  text("upload-status", "Enviando el estudio…");
  return uploadStudy(selected.archive);
}

async function submit(action) {
  if (uploading) return;
  uploading = true;
  for (const name of ["choose", "submit", "remove", "demo"]) element(name).disabled = true;
  text("upload-status", "Validando el estudio y calculando los puntajes…");
  try {
    const study = await action();
    choose();
    text("upload-status", study.duplicate ? "Este estudio ya estaba registrado." : "Estudio recibido.");
    openStudy(study.id, {moveFocus: true});
    refresh();
  } catch (error) {
    text("upload-status", error.message, true);
  } finally {
    uploading = false;
    for (const name of ["choose", "submit", "remove", "demo"]) element(name).disabled = false;
  }
}

const fileInput = element("file");
const drop = element("drop");
element("choose").addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", () => { if (!uploading) choose(fileInput.files); });
element("remove").addEventListener("click", () => { choose(); element("choose").focus(); });
for (const type of ["dragenter", "dragover"]) drop.addEventListener(type, (event) => {
  event.preventDefault();
  if (!uploading) drop.dataset.dragging = "";
});
drop.addEventListener("dragleave", (event) => {
  if (!drop.contains(event.relatedTarget)) delete drop.dataset.dragging;
});
drop.addEventListener("drop", (event) => {
  event.preventDefault();
  delete drop.dataset.dragging;
  if (!uploading) choose(event.dataTransfer.files);
});
element("submit").addEventListener("click", () => { if (selected) submit(uploadSelection); });
element("demo").addEventListener("click", () => submit(() => api("/api/demo", {method: "POST"})));
element("refresh").addEventListener("click", () => { refresh(); if (element("activity").open) activity(); });
element("activity").addEventListener("toggle", () => { if (element("activity").open) activity(); });

element("lookup-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const input = element("lookup-id");
  const id = input.value.trim().toLowerCase();
  input.setCustomValidity(UUID_PATTERN.test(id) ? "" : "Ingresá un UUID completo.");
  if (input.reportValidity()) openStudy(id, {moveFocus: true});
});
element("lookup-id").addEventListener("input", (event) => event.target.setCustomValidity(""));

element("retry").addEventListener("click", async () => {
  const id = currentStudy;
  element("retry").disabled = true;
  text("study-status", "Reintentando el procesamiento…");
  try {
    await api(`/api/studies/${id}/retry`, {method: "POST"});
    if (id === currentStudy) openStudy(id, {moveFocus: true});
  } catch (error) {
    if (id === currentStudy) text("study-status", error.message, true);
  } finally {
    element("retry").disabled = false;
  }
});

element("copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(currentStudy);
    text("copy-status", "UUID copiado.");
  } catch {
    element("trace").open = true;
    const range = document.createRange();
    range.selectNodeContents(element("uuid-copy-target"));
    const selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    text("copy-status", "UUID seleccionado. Podés copiarlo desde el menú.");
  }
});

async function start() {
  try {
    const health = await api("/api/health");
    if (Number.isFinite(health.archive_limit_bytes)) {
      runtime.cloud = true;
      runtime.limit = health.archive_limit_bytes;
      element("demo").hidden = false;
      element("sample-download").href = "/ejemplo.zip";
      fileInput.multiple = true;
      fileInput.removeAttribute("accept");
      fileInput.setAttribute("aria-label", "Archivos DICOM o ZIP de la resonancia");
      text("choose", "Seleccionar imágenes o ZIP");
      text("drop-hint", "o arrastrá los archivos acá");
      text("upload-help", "Elegí los archivos DICOM de una sola resonancia pública o anonimizada.");
    }
  } catch (error) {
    text("upload-status", error.message, true);
  }
  text("file-limit", runtime.cloud ? `DICOM o ZIP · hasta ${sizeLabel(runtime.limit)} comprimidos` : `ZIP · hasta ${sizeLabel(runtime.limit)}`);
  refresh();
  const id = new URLSearchParams(window.location.search).get("estudio");
  if (id && UUID_PATTERN.test(id)) openStudy(id.toLowerCase(), {moveFocus: location.hash === "#estudio", remember: false});
}

start();
