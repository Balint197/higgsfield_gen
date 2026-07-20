let modelCatalog = null;
let availableCredits = null;

function renderLog(target, payload) {
  if (!target) return;
  if (typeof payload === "string") {
    target.textContent = payload;
    return;
  }
  const lines = [];
  if (payload.status) lines.push(`status: ${payload.status}`);
  if (payload.run_path) lines.push(`run: ${payload.run_path}`);
  if (payload.error) lines.push(`error: ${payload.error}`);
  if (payload.logs) lines.push(...payload.logs);
  target.textContent = lines.join("\n");
}

function formatApiError(payload) {
  const detail = payload && payload.detail;
  if (Array.isArray(detail)) {
    return detail.map((item) => {
      const parts = Array.isArray(item.loc) ? item.loc.filter((part) => part !== "body") : [];
      const field = parts.length ? parts.join(".") : "request";
      return `${field}: ${item.msg || JSON.stringify(item)}`;
    }).join("; ");
  }
  if (typeof detail === "string") return detail;
  return JSON.stringify(payload);
}

async function getJson(url) {
  const response = await fetch(url);
  const payload = await response.json();
  if (!response.ok) throw new Error(formatApiError(payload));
  return payload;
}

async function postJson(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(formatApiError(payload));
  return payload;
}

async function pollJob(jobId, target) {
  const payload = await getJson(`/api/jobs/${jobId}`);
  renderLog(target, payload);
  if (payload.status === "pending" || payload.status === "running") {
    window.setTimeout(() => pollJob(jobId, target), 1000);
  }
}

function formatCredits(value) {
  return new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(value);
}

async function loadAccount() {
  const target = document.querySelector("[data-account]");
  if (!target) return;
  try {
    const account = await getJson("/api/account");
    if (!account.available) {
      target.textContent = `Credits unavailable${account.message ? `: ${account.message}` : ""}`;
      return;
    }
    availableCredits = typeof account.credits === "number" ? account.credits : null;
    const plan = account.plan || "Account";
    const credits = availableCredits === null ? "credits unavailable" : `${formatCredits(availableCredits)} credits`;
    target.textContent = `${plan} · ${credits}`;
  } catch (error) {
    target.textContent = `Credits unavailable: ${String(error)}`;
  }
}

function parameterFor(model, name) {
  return model.parameters.find((parameter) => parameter.name === name) || null;
}

function compatibleModels() {
  return modelCatalog.models.filter((model) => model.compatibility.generate.compatible);
}

function createModelOption(model) {
  const option = document.createElement("option");
  const compatibility = model.compatibility.generate;
  option.value = model.job_type;
  option.disabled = !compatibility.compatible;
  option.textContent = compatibility.compatible
    ? model.display_name
    : `${model.display_name} - ${compatibility.reasons[0]}`;
  return option;
}

function renderModelDetails(model) {
  const target = document.querySelector('[data-model-details="generate"]');
  if (!target) return;
  target.replaceChildren();
  if (!model) {
    target.textContent = "No compatible model accepts one video and one actor image.";
    return;
  }
  const title = document.createElement("div");
  title.className = "model-title";
  const name = document.createElement("strong");
  name.textContent = model.display_name;
  const jobType = document.createElement("code");
  jobType.textContent = model.job_type;
  title.append(name, jobType);
  target.append(title);

  const required = ["prompt", "video_references", "image_references"]
    .filter((parameter) => parameterFor(model, parameter))
    .length;
  const facts = document.createElement("p");
  facts.className = "model-facts";
  facts.textContent = required === 3
    ? "Ready for one prompt, one video, and one actor image per generation."
    : "Reference support is incomplete.";
  target.append(facts);

  if (!modelCatalog.live && modelCatalog.message) {
    const fallback = document.createElement("p");
    fallback.className = "model-facts";
    fallback.textContent = `Live metadata unavailable: ${modelCatalog.message}`;
    target.append(fallback);
  }
}

function fallbackCatalog(message) {
  const names = ["prompt", "video_references", "image_references"];
  return {
    default_model: "seedance_2_0",
    live: false,
    message,
    models: [
      {
        display_name: "Seedance 2.0",
        job_type: "seedance_2_0",
        parameters: names.map((name) => ({ name, default: null, required: false, type: "unknown" })),
        compatibility: { generate: { compatible: true, reasons: [] } },
      },
    ],
  };
}

function clearEstimate() {
  const target = document.querySelector('[data-estimate-output="generate"]');
  if (target) target.replaceChildren();
}

function populateModelSelect(select) {
  const compatible = document.createElement("optgroup");
  compatible.label = "Compatible";
  const incompatible = document.createElement("optgroup");
  incompatible.label = "Incompatible";
  for (const model of modelCatalog.models) {
    const option = createModelOption(model);
    (option.disabled ? incompatible : compatible).append(option);
  }
  select.replaceChildren(compatible, incompatible);

  const choices = compatibleModels();
  const selected = choices.find((model) => model.job_type === modelCatalog.default_model) || choices[0] || null;
  select.disabled = !selected;
  select.value = selected ? selected.job_type : "";
  const form = select.closest("form");
  form.querySelector('[data-estimate="generate"]').disabled = !selected;
  form.querySelector("[data-generation-submit]").disabled = !selected;
  renderModelDetails(selected);
  select.addEventListener("change", () => {
    renderModelDetails(modelCatalog.models.find((model) => model.job_type === select.value) || null);
    clearEstimate();
  });
}

async function loadModels() {
  const select = document.querySelector('[data-model-select="generate"]');
  if (!select) return;
  try {
    modelCatalog = await getJson("/api/video-models");
  } catch (error) {
    modelCatalog = fallbackCatalog(String(error));
  }
  populateModelSelect(select);
}

function generationPayload(form, includeDryRun) {
  const data = new FormData(form);
  const payload = {
    model: data.get("model"),
    prompt: data.get("prompt"),
    video_dir: data.get("video_dir"),
    actor_dir: data.get("actor_dir"),
    variants: Number(data.get("variants")),
  };
  if (includeDryRun) payload.dry_run = data.get("dry_run") === "on";
  return payload;
}

function renderEstimate(estimate) {
  const target = document.querySelector('[data-estimate-output="generate"]');
  if (!target) return;
  target.replaceChildren();
  const formula = `${estimate.video_count} videos × ${estimate.actor_count} actors × ${estimate.variants} variants = ${estimate.job_count} generations`;
  if (!estimate.available) {
    target.textContent = `${formula} · ${estimate.message || "Cost estimate unavailable."}`;
    return;
  }
  target.textContent = `${formula} · ${formatCredits(estimate.per_job_credits)} credits/job · ${formatCredits(estimate.total_credits)} credits total`;
  if (availableCredits !== null && estimate.total_credits > availableCredits) {
    const warning = document.createElement("span");
    warning.className = "estimate-warning";
    warning.textContent = ` · exceeds balance by ${formatCredits(estimate.total_credits - availableCredits)}`;
    target.append(warning);
  }
}

const doctorButton = document.querySelector("[data-doctor]");
if (doctorButton) {
  doctorButton.addEventListener("click", async () => {
    const target = document.querySelector("[data-doctor-log]");
    try {
      const payload = await postJson("/api/doctor", {});
      renderLog(target, { status: payload.ok ? "ready" : "check setup", logs: payload.messages });
    } catch (error) {
      renderLog(target, String(error));
    }
  });
}

for (const button of document.querySelectorAll("[data-pick-folder]")) {
  button.addEventListener("click", async () => {
    const target = document.querySelector("[data-generation-log]");
    const input = document.querySelector(`[name="${button.dataset.pickFolder}"]`);
    if (!input) return;
    button.disabled = true;
    try {
      const payload = await postJson("/api/pick-folder", { title: button.dataset.title || "Select folder" });
      if (payload.path) {
        input.value = payload.path;
        input.dispatchEvent(new Event("input", { bubbles: true }));
        renderLog(target, `selected: ${payload.path}`);
      } else {
        renderLog(target, "folder selection canceled");
      }
    } catch (error) {
      renderLog(target, String(error));
    } finally {
      button.disabled = false;
    }
  });
}

const generateForm = document.querySelector("[data-generate-form]");
if (generateForm) {
  generateForm.addEventListener("input", clearEstimate);

  generateForm.querySelector('[data-estimate="generate"]').addEventListener("click", async (event) => {
    const button = event.currentTarget;
    const originalText = button.textContent;
    button.disabled = true;
    button.textContent = "Estimating...";
    clearEstimate();
    try {
      renderEstimate(await postJson("/api/estimate", generationPayload(generateForm, false)));
    } catch (error) {
      const target = document.querySelector('[data-estimate-output="generate"]');
      target.textContent = String(error);
    } finally {
      button.disabled = false;
      button.textContent = originalText;
    }
  });

  generateForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const target = document.querySelector("[data-generation-log]");
    try {
      const payload = await postJson("/api/generate", generationPayload(generateForm, true));
      await pollJob(payload.job_id, target);
    } catch (error) {
      renderLog(target, String(error));
    }
  });
}

loadAccount();
loadModels();
