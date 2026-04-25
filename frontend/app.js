// YouTube Converter — frontend logic
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

const state = {
  kind: "video", // 'video' | 'audio'
  format: "mp4",
  quality: "best",
  jobs: new Map(),
};

const VIDEO_FORMATS = ["mp4", "webm", "mkv"];
const AUDIO_FORMATS = ["mp3", "m4a", "opus", "wav", "flac", "aac"];
const VIDEO_QUALITIES = [
  ["best", "Beste"],
  ["1080", "1080p"],
  ["720", "720p"],
  ["480", "480p"],
  ["360", "360p"],
];
const AUDIO_QUALITIES = [
  ["320k", "320 kbps"],
  ["256k", "256 kbps"],
  ["192k", "192 kbps"],
  ["128k", "128 kbps"],
];

function toast(msg, kind = "") {
  const t = $("#toast");
  t.textContent = msg;
  t.className = `toast show ${kind}`;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.remove("show"), 3200);
}

function renderFormatOptions() {
  const fmtSel = $("#format");
  const qSel = $("#quality");
  const formats = state.kind === "video" ? VIDEO_FORMATS : AUDIO_FORMATS;
  const qualities = state.kind === "video" ? VIDEO_QUALITIES : AUDIO_QUALITIES;

  fmtSel.innerHTML = formats
    .map((f) => `<option value="${f}">${f.toUpperCase()}</option>`)
    .join("");
  fmtSel.value = state.format = state.kind === "video" ? "mp4" : "mp3";

  qSel.innerHTML = qualities
    .map(([v, l]) => `<option value="${v}">${l}</option>`)
    .join("");
  qSel.value = state.quality = qualities[0][0];

  $("#qualityLabel").textContent =
    state.kind === "video" ? "Auflösung" : "Bitrate";
}

function bindFormatBar() {
  $$(".seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      $$(".seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
      state.kind = btn.dataset.kind;
      renderFormatOptions();
    });
  });
  $("#format").addEventListener("change", (e) => (state.format = e.target.value));
  $("#quality").addEventListener("change", (e) => (state.quality = e.target.value));
}

async function checkHealth() {
  const chip = $("#healthChip");
  const dot = chip.querySelector(".dot");
  const label = $("#healthLabel");
  try {
    const r = await fetch("/api/health");
    const j = await r.json();
    if (j.ok) {
      dot.className = "dot ok";
      label.textContent = j.ffmpeg ? "online" : "online · ohne ffmpeg";
      if (!j.ffmpeg) toast("ffmpeg fehlt – Audio-Konvertierung deaktiviert.", "error");
    } else {
      dot.className = "dot bad";
      label.textContent = "Fehler";
    }
  } catch {
    dot.className = "dot bad";
    label.textContent = "offline";
  }
}

async function pasteFromClipboard() {
  try {
    const text = await navigator.clipboard.readText();
    if (text) $("#url").value = text.trim();
  } catch {
    toast("Zwischenablage nicht verfügbar.", "error");
  }
}

function fmtDuration(sec) {
  if (!sec && sec !== 0) return "";
  sec = Math.round(sec);
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  if (h) return `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  return `${m}:${String(s).padStart(2, "0")}`;
}

async function analyze(e) {
  e?.preventDefault();
  const url = $("#url").value.trim();
  if (!url) return;
  const btn = $("#analyzeBtn");
  btn.disabled = true;
  btn.querySelector("span").textContent = "Lade…";
  $("#previewCard").classList.add("hidden");
  try {
    const r = await fetch("/api/info", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    });
    const j = await r.json();
    if (!r.ok) throw new Error(j.detail || "Fehler beim Laden");
    showPreview(url, j);
  } catch (err) {
    toast(err.message, "error");
  } finally {
    btn.disabled = false;
    btn.querySelector("span").textContent = "Analysieren";
  }
}

function showPreview(url, info) {
  const card = $("#previewCard");
  const badge = $("#previewBadge");
  const title = $("#previewTitle");
  const sub = $("#previewSub");
  const thumb = $("#previewThumb");
  const items = $("#previewItems");

  title.textContent = info.title || "Unbekannter Titel";
  thumb.src = info.thumbnail || "";
  thumb.alt = info.title || "";

  if (info.type === "playlist") {
    badge.textContent = `Playlist · ${info.count} Videos`;
    sub.textContent = info.uploader ? `von ${info.uploader}` : "";
    items.innerHTML = (info.items || [])
      .map(
        (it, i) => `<li><span class="idx">${i + 1}.</span><span>${
          escapeHtml(it.title || "—")
        }</span><span style="margin-left:auto">${fmtDuration(it.duration)}</span></li>`
      )
      .join("");
    if (info.count > 25) {
      items.innerHTML += `<li><span class="idx"></span><span>+ ${
        info.count - 25
      } weitere…</span></li>`;
    }
  } else {
    badge.textContent = info.type === "short" ? "Short" : "Video";
    const parts = [];
    if (info.uploader) parts.push(info.uploader);
    if (info.duration) parts.push(fmtDuration(info.duration));
    if (info.view_count)
      parts.push(`${info.view_count.toLocaleString("de-DE")} Aufrufe`);
    sub.textContent = parts.join(" · ");
    items.innerHTML = "";
  }

  card.dataset.url = url;
  card.classList.remove("hidden");
  card.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
  );
}

async function startDownload() {
  const url = $("#previewCard").dataset.url || $("#url").value.trim();
  if (!url) return;
  const btn = $("#downloadBtn");
  btn.disabled = true;
  try {
    const r = await fetch("/api/download", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url, format: state.format, quality: state.quality }),
    });
    const j = await r.json();
    if (!r.ok) throw new Error(j.detail || "Konnte Job nicht starten");
    addJob(j.job_id);
    toast("Download gestartet.", "ok");
  } catch (err) {
    toast(err.message, "error");
  } finally {
    btn.disabled = false;
  }
}

function addJob(id) {
  $("#jobsCard").classList.remove("hidden");
  state.jobs.set(id, { id, polling: true });
  renderJobs();
  pollJob(id);
}

function renderJobs() {
  const list = $("#jobs");
  list.innerHTML = "";
  for (const job of [...state.jobs.values()].reverse()) {
    const li = document.createElement("li");
    li.className = "job";
    li.dataset.id = job.id;
    li.innerHTML = jobMarkup(job);
    list.appendChild(li);
  }
}

function jobMarkup(job) {
  const status = job.status || "queued";
  const pct = Math.max(0, Math.min(100, job.progress || 0));
  const meta = [];
  if (job.message) meta.push(escapeHtml(job.message));
  if (job.speed) meta.push(escapeHtml(job.speed));
  if (job.eta) meta.push(`ETA ${escapeHtml(job.eta)}`);
  if (job.is_playlist && job.total_items)
    meta.push(`${job.completed_items}/${job.total_items} Videos`);
  if (job.format) meta.push(`${job.format.toUpperCase()} · ${job.quality}`);

  const action =
    status === "done" && job.download_url
      ? `<a class="primary-btn small" href="${job.download_url}" download>Speichern</a>`
      : status === "error"
      ? `<button class="ghost-btn small" data-act="remove">Entfernen</button>`
      : "";

  return `
    <div class="job-head">
      <div class="job-title">${escapeHtml(job.title || job.id)}</div>
      <span class="status-pill ${status}">${status}</span>
    </div>
    <div class="job-bar"><i style="width:${pct}%"></i></div>
    <div class="job-head">
      <div class="job-meta">${meta.join(" · ") || "Warten…"}</div>
      <div class="job-actions">${action}</div>
    </div>
  `;
}

function updateJobNode(job) {
  const node = document.querySelector(`.job[data-id="${job.id}"]`);
  if (!node) {
    renderJobs();
    return;
  }
  node.innerHTML = jobMarkup(job);
}

async function pollJob(id) {
  const tracked = state.jobs.get(id);
  if (!tracked || !tracked.polling) return;
  try {
    const r = await fetch(`/api/jobs/${id}`);
    if (r.status === 404) {
      tracked.polling = false;
      return;
    }
    const j = await r.json();
    Object.assign(tracked, j);
    updateJobNode(tracked);
    if (j.status === "done") {
      tracked.polling = false;
      toast("Download fertig.", "ok");
      return;
    }
    if (j.status === "error") {
      tracked.polling = false;
      toast(j.message || "Download fehlgeschlagen.", "error");
      return;
    }
  } catch {
    /* network blip — retry */
  }
  setTimeout(() => pollJob(id), 1200);
}

function bindJobsCard() {
  $("#jobs").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-act]");
    if (!btn) return;
    const li = btn.closest(".job");
    if (!li) return;
    const id = li.dataset.id;
    if (btn.dataset.act === "remove") {
      state.jobs.delete(id);
      renderJobs();
      if (state.jobs.size === 0) $("#jobsCard").classList.add("hidden");
    }
  });
  $("#clearJobs").addEventListener("click", () => {
    for (const [id, j] of state.jobs)
      if (j.status === "done" || j.status === "error") state.jobs.delete(id);
    renderJobs();
    if (state.jobs.size === 0) $("#jobsCard").classList.add("hidden");
  });
}

function init() {
  renderFormatOptions();
  bindFormatBar();
  bindJobsCard();
  $("#urlForm").addEventListener("submit", analyze);
  $("#pasteBtn").addEventListener("click", pasteFromClipboard);
  $("#downloadBtn").addEventListener("click", startDownload);
  $("#healthChip").addEventListener("click", (e) => {
    e.preventDefault();
    checkHealth();
  });
  checkHealth();

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
}

document.addEventListener("DOMContentLoaded", init);
