"use strict";

const element = (id) => document.getElementById(id);
const labels = {
  queued: "En cola",
  validated: "Validado",
  completed: "Completado",
  failed: "Falló",
  rejected: "Rechazado",
};
const problem = {
  invalid_zip: "El contenido no es un ZIP válido.",
  empty_archive: "El archivo está vacío.",
  zip_required: "Seleccioná un archivo ZIP.",
  archive_too_large: "El ZIP supera el máximo de 800 MiB.",
  expanded_archive_too_large: "El ZIP supera el límite de archivos o tamaño al descomprimir.",
  unsafe_archive: "El ZIP contiene rutas o miembros que el servicio no admite.",
  unexpected_zip_member: "El ZIP debe contener archivos DICOM y, opcionalmente, series.csv.",
  invalid_slice_count: "La cantidad de cortes del estudio está fuera del rango admitido.",
  invalid_dicom: "Al menos un archivo no contiene un DICOM legible.",
  invalid_dicom_id: "El estudio tiene identificadores DICOM inválidos.",
  unsupported_dicom: "El estudio debe contener cortes de RM monocromáticos de un solo cuadro.",
  unsupported_dicom_size: "Un corte DICOM supera el tamaño máximo admitido.",
  invalid_geometry: "Faltan datos geométricos o hay orientaciones que el lector no admite.",
  multiple_studies: "El ZIP contiene más de un estudio.",
  duplicate_instance: "El ZIP contiene un corte DICOM duplicado.",
  mixed_series_geometry: "Una serie combina orientaciones incompatibles.",
  invalid_series_catalog: "El catálogo series.csv no coincide con las series del ZIP.",
  storage_unavailable: "El almacenamiento está temporalmente inaccesible.",
  study_not_found: "El estudio solicitado no está disponible.",
};
const phase = {queued: 0, validated: 1, completed: 2};
const date = new Intl.DateTimeFormat("es-AR", {dateStyle: "short", timeStyle: "short"});
const decimal = new Intl.NumberFormat("es-AR", {minimumFractionDigits: 3, maximumFractionDigits: 3});
const items = Array.from(element("timeline").children);
let selected = null;
let uploading = false;
let activeId = null;
let generation = 0;
let polling = null;

function message(id, text, error = false) {
  const target = element(id);
  target.textContent = text;
  target.classList.toggle("error", error);
}

function explanation(code) {
  return problem[code] || "Ocurrió un error durante el procesamiento.";
}

async function api(path, options) {
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) {
    throw Object.assign(new Error(explanation(data.detail)), {status: response.status});
  }
  return data;
}

function choose(file) {
  selected = file?.name.toLowerCase().endsWith(".zip") ? file : null;
  if (selected?.size > 800 * 1024 * 1024) {
    message("upload-status", explanation("archive_too_large"), true);
    selected = null;
  } else {
    message("upload-status", file && !selected ? explanation("zip_required") : "", Boolean(file && !selected));
  }
  element("file-summary").hidden = !selected;
  element("submit").disabled = uploading || !selected;
  if (!selected) return;
  element("file-name").textContent = selected.name;
  element("file-size").textContent = (selected.size / (1024 * 1024)).toFixed(1) + " MiB";
}

function statusClass(stage) {
  if (stage === "completed") return "done";
  return stage === "failed" || stage === "rejected" ? "failed" : "active";
}

function showMetadata(target, values) {
  target.replaceChildren(...values.map(([label, value]) => {
    const container = document.createElement("div");
    const term = document.createElement("dt");
    const description = document.createElement("dd");
    term.textContent = label;
    description.textContent = value;
    container.append(term, description);
    return container;
  }));
}

function showResult(id, report) {
  element("csv").href = "/api/studies/" + id + "/report.csv";
  element("json").href = "/api/studies/" + id + "/report.json";
  showMetadata(element("result-meta"), [
    ["Modelo", report.model_name],
    ["Versión de preparación", report.pipeline_version],
    ["Inferencia", (report.inference_ms / 1000).toLocaleString("es-AR") + " s"],
  ]);
  element("scores").replaceChildren(...report.predictions.map((prediction) => {
    const listItem = document.createElement("li");
    listItem.className = "score";
    const name = document.createElement("span");
    const value = document.createElement("strong");
    const meter = document.createElement("meter");
    name.textContent = prediction.label;
    value.textContent = decimal.format(prediction.score);
    meter.min = 0;
    meter.max = 1;
    meter.value = prediction.score;
    meter.setAttribute("aria-label", prediction.label);
    listItem.append(name, value, meter);
    return listItem;
  }));
  element("result").hidden = false;
}

function showStatus(study) {
  const stage = study.stage;
  const failed = stage === "failed" || stage === "rejected";
  const status = element("state");
  status.textContent = labels[stage];
  status.className = "status " + statusClass(stage);
  element("tracking-id").textContent = "Estudio " + study.id + " · Intento " + study.attempt;
  element("copy-id").hidden = false;
  const current = phase[stage] ?? 0;
  items.forEach((item, index) => {
    item.classList.toggle("done", index <= current);
    item.classList.toggle("active", !failed && index === current + 1);
  });
  const quality = study.quality;
  element("quality").hidden = !quality;
  if (quality) {
    showMetadata(element("quality"), [
      ["Cortes y series", quality.dicom_count + " cortes · " + quality.series_count + " series"],
      ["Planos", quality.planes.map(plane => ({Axial: "Axial", Coronal: "Coronal", Sagittal: "Sagital"})[plane] || plane).join(", ")],
    ]);
  }
  element("event-list").replaceChildren(...study.events.map(event => {
    const item = document.createElement("li");
    item.textContent = labels[event.stage] + " · Intento " + event.attempt + " · " + date.format(new Date(event.event_at));
    return item;
  }));
  element("events").hidden = study.events.length === 0;
  element("retry").hidden = stage !== "failed";
  const statusText = {
    queued: "El archivo está en cola para validar.",
    validated: "El operador lleva el ZIP y el UUID a Colab e importa el informe para publicarlo.",
  };
  message("job-status", failed ? explanation(study.error_code) : (statusText[stage] || ""), failed);
}

async function watch(id, token) {
  try {
    const study = await api("/api/studies/" + id);
    if (token !== generation) return;
    showStatus(study);
    if (study.stage === "completed") {
      const report = await api("/api/studies/" + id + "/report.json");
      if (token !== generation) return;
      showResult(id, report);
    }
    if (["completed", "failed", "rejected"].includes(study.stage)) {
      refresh();
    } else {
      polling = setTimeout(() => watch(id, token), 1500);
    }
  } catch (error) {
    if (token !== generation) return;
    message("job-status", error.message, true);
    if (error.status !== 404) polling = setTimeout(() => watch(id, token), 4000);
  }
}

function openStudy(id) {
  activeId = id;
  clearTimeout(polling);
  for (const field of ["result", "quality", "events", "copy-id", "retry"]) element(field).hidden = true;
  element("copy-id").textContent = "Copiar UUID";
  element("events").open = false;
  const status = element("state");
  status.textContent = "Consultando";
  status.className = "status waiting";
  element("tracking-id").textContent = "Estudio " + id;
  items.forEach(item => item.classList.remove("done", "active"));
  message("job-status", "");
  const url = new URL(window.location.href);
  url.searchParams.set("estudio", id);
  history.replaceState(null, "", url);
  watch(id, ++generation);
}

async function refresh() {
  try {
    const studies = await api("/api/studies");
    element("history-empty").hidden = studies.length > 0;
    element("history-empty").textContent = "Todavía no hay estudios registrados.";
    element("history-list").replaceChildren(...studies.slice(0, 8).map((study) => {
      const row = document.createElement("li");
      const button = document.createElement("button");
      const time = document.createElement("small");
      const badge = document.createElement("span");
      button.textContent = "Estudio " + study.id.slice(0, 8);
      button.addEventListener("click", () => openStudy(study.id));
      time.textContent = date.format(new Date(study.created_at));
      badge.textContent = labels[study.stage];
      badge.className = "status " + statusClass(study.stage);
      row.append(button, time, badge);
      return row;
    }));
  } catch (error) {
    element("history-empty").hidden = false;
    element("history-empty").textContent = error.message;
  }
}

element("choose").addEventListener("click", () => element("file").click());
element("file").addEventListener("change", () => choose(element("file").files[0]));
element("drop").addEventListener("dragover", (event) => {
  event.preventDefault();
  element("drop").classList.add("drag");
});
element("drop").addEventListener("dragleave", () => element("drop").classList.remove("drag"));
element("drop").addEventListener("drop", (event) => {
  event.preventDefault();
  element("drop").classList.remove("drag");
  choose(event.dataTransfer.files[0]);
});
element("submit").addEventListener("click", async () => {
  if (!selected || uploading) return;
  uploading = true;
  element("submit").disabled = true;
  message("upload-status", "Cargando el ZIP…");
  try {
    const study = await api("/api/studies", {
      method: "POST", headers: {"Content-Type": "application/zip"}, body: selected,
    });
    message("upload-status", study.duplicate ? "Este ZIP ya fue registrado." : "Archivo recibido.");
    openStudy(study.id);
    refresh();
  } catch (error) {
    message("upload-status", error.message, true);
  } finally {
    uploading = false;
    element("submit").disabled = uploading || !selected;
  }
});
element("refresh").addEventListener("click", refresh);
element("copy-id").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(activeId);
    element("copy-id").textContent = "UUID copiado";
  } catch {
    element("copy-id").textContent = "Seleccioná el UUID para copiarlo";
  }
});
element("retry").addEventListener("click", async () => {
  const studyId = activeId;
  if (!studyId) return;
  element("retry").disabled = true;
  try {
    await api("/api/studies/" + studyId + "/retry", {method: "POST"});
    if (activeId === studyId) {
      openStudy(studyId);
    } else {
      refresh();
    }
  } catch (error) {
    if (activeId === studyId) {
      message("job-status", error.message, true);
    }
  } finally {
    element("retry").disabled = false;
  }
});

refresh();
const query = new URLSearchParams(location.search).get("estudio");
if (query && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(query)) openStudy(query);
