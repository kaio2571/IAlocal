(function(root, factory) {
  const api = factory(root);
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.IAlocalMediaCompatibility = api;
})(typeof window !== "undefined" ? window : (typeof globalThis !== "undefined" ? globalThis : null), function(root) {
  "use strict";

  const GIB = 1024 ** 3;
  const RAM_RESERVE_MIN_GIB = 1.5;
  const RAM_RESERVE_RATIO = 0.15;
  const VRAM_RESERVE_RATIO = 0.12;
  const FIT_LABELS = Object.freeze({
    green: "Compatível · estimativa",
    yellow: "Limitado · estimativa",
    red: "Incompatível · estimativa",
    unknown: "Não verificado"
  });
  let hardwareState = {
    profile: null,
    updatedAt: "",
    available: false,
    message: "Aguardando leitura do hardware local"
  };
  const listeners = new Set();
  let monitorStarted = false;
  let monitorTimer = null;
  let monitorInFlight = false;
  let monitorOptions = null;

  function finitePositive(value) {
    const number = Number(value);
    return Number.isFinite(number) && number > 0 ? number : 0;
  }

  function normalizeHardware(hardware) {
    const source = hardware && typeof hardware === "object" ? hardware : {};
    const memory = source.memory && typeof source.memory === "object" ? source.memory : {};
    const totalRamGb = finitePositive(memory.total_bytes) / GIB;
    const availableRamGb = finitePositive(memory.available_bytes) / GIB;
    const cpu = source.cpu && typeof source.cpu === "object" ? source.cpu : {};
    const rawGpus = Array.isArray(source.gpus) ? source.gpus : [];
    const gpus = rawGpus.map(item => {
      const total = finitePositive(item && item.vram_bytes) / GIB;
      const usedKnown = item && item.vram_used_bytes !== undefined && item.vram_used_bytes !== null
        && Number.isFinite(Number(item.vram_used_bytes)) && Number(item.vram_used_bytes) >= 0;
      const freeKnown = item && item.vram_free_bytes !== undefined && item.vram_free_bytes !== null
        && Number.isFinite(Number(item.vram_free_bytes)) && Number(item.vram_free_bytes) >= 0;
      const used = usedKnown ? Number(item.vram_used_bytes) / GIB : 0;
      const free = freeKnown ? Number(item.vram_free_bytes) / GIB : (usedKnown ? Math.max(0, total - used) : null);
      return {
        name: String(item && item.name || "GPU não identificada"),
        vendor: String(item && item.vendor || "Unknown"),
        vramGb: total,
        vramUsedGb: used,
        vramUsedKnown: Boolean(usedKnown),
        vramFreeGb: free,
        vramFreeKnown: free !== null,
        usableVramGb: free === null ? Math.max(0, total * (1 - VRAM_RESERVE_RATIO))
          : Math.max(0, free - total * VRAM_RESERVE_RATIO),
        utilizationPercent: Number.isFinite(Number(item && item.utilization_percent))
          && Number(item.utilization_percent) >= 0 && Number(item.utilization_percent) <= 100
          ? Number(item.utilization_percent) : null,
        driver: String(item && item.driver || ""),
        backend: String(item && item.backend || "")
      };
    }).filter(item => item.vramGb > 0).sort((a, b) => b.usableVramGb - a.usableVramGb);
    const gpu = gpus[0] || null;

    return {
      // Free RAM is pressure telemetry, not hardware identity. A saturated host still has known capacity.
      detected: totalRamGb > 0,
      cpuName: String(cpu.name || ""),
      logicalThreads: finitePositive(cpu.logical_threads),
      architecture: String(cpu.architecture || ""),
      totalRamGb,
      availableRamGb,
      gpus,
      gpuName: gpu ? gpu.name : "",
      gpuVendor: gpu ? gpu.vendor : "",
      gpuDriver: gpu ? gpu.driver : "",
      vramGb: gpu ? gpu.vramGb : 0,
      vramUsedGb: gpu ? gpu.vramUsedGb : 0,
      vramUsedKnown: Boolean(gpu && gpu.vramUsedKnown),
      vramFreeGb: gpu ? gpu.vramFreeGb : null,
      vramFreeKnown: Boolean(gpu && gpu.vramFreeKnown),
      gpuUtilizationPercent: gpu ? gpu.utilizationPercent : null
    };
  }

  function evaluateModelFit(requirements, hardware) {
    const need = requirements && typeof requirements === "object" ? requirements : {};
    const host = hardware && typeof hardware === "object" ? hardware : {};
    const ramNeed = finitePositive(need.ramGb);
    const vramNeed = finitePositive(need.vramGb);
    if (!host.detected || !ramNeed || !finitePositive(host.totalRamGb)) {
      return {
        fit: "unknown", label: FIT_LABELS.unknown,
        memory: "RAM ~" + (ramNeed || "—") + " GiB" + (vramNeed ? " · VRAM alvo ~" + vramNeed + " GiB" : ""),
        reason: "Dados atuais de RAM/GPU ou requisitos do modelo insuficientes.",
        confidence: "none", executionMode: "unknown",
        evidence: "Sem snapshot de hardware atual; nenhuma execução foi comprovada."
      };
    }

    // Eligibility is based on installed physical capacity, not a transient free-memory
    // snapshot. MemAvailable/VRAM-free can drop because the OS, desktop or the model
    // itself is using memory; treating that as a hard incompatibility caused false reds.
    const ramReserve = Math.max(RAM_RESERVE_MIN_GIB, host.totalRamGb * RAM_RESERVE_RATIO);
    const usableRam = Math.max(0, host.totalRamGb - ramReserve);
    const availableRamNow = Math.max(0, finitePositive(host.availableRamGb) - ramReserve);
    const ramComfort = usableRam >= ramNeed * 1.15;
    const ramMinimum = usableRam >= ramNeed;
    const ramPressure = availableRamNow < ramNeed;

    const gpus = Array.isArray(host.gpus) ? host.gpus : [];
    const gpuCandidates = gpus.map(gpu => {
      const total = finitePositive(gpu && gpu.vramGb);
      const current = Number.isFinite(Number(gpu && gpu.usableVramGb))
        ? Math.max(0, Number(gpu.usableVramGb))
        : Math.max(0, total * (1 - VRAM_RESERVE_RATIO));
      return {
        name: String(gpu && gpu.name || "GPU não identificada"),
        capacityUsableGb: Math.max(0, total * (1 - VRAM_RESERVE_RATIO)),
        availableUsableGb: current,
        availableKnown: Boolean(gpu && gpu.vramFreeKnown)
      };
    });
    const bestCapacityGpu = gpuCandidates.slice().sort((a, b) => b.capacityUsableGb - a.capacityUsableGb)[0] || null;
    const bestAvailableGpu = gpuCandidates.slice().sort((a, b) => b.availableUsableGb - a.availableUsableGb)[0] || null;
    const gpuCapacity = bestCapacityGpu ? bestCapacityGpu.capacityUsableGb : 0;
    const gpuAvailableNow = bestAvailableGpu ? bestAvailableGpu.availableUsableGb : 0;
    const gpuComfort = vramNeed > 0 && gpuCapacity >= vramNeed * 1.15;
    const gpuMinimum = vramNeed > 0 && gpuCapacity >= vramNeed;
    const gpuPressure = Boolean(vramNeed > 0 && bestAvailableGpu && bestAvailableGpu.availableKnown
      && gpuAvailableNow < vramNeed);

    const cpuFallback = need.cpuFallback === true || need.cpu_fallback === true;
    const gpuIdentity = String(host.gpuVendor || "") + " " + String(host.gpuName || "");
    const isAmdHardware = /amd|advanced micro devices|radeon/i.test(gpuIdentity);
    const backendUnverified = need.backendUnverified === true || need.backend_unverified === true
      || (need.amdBackendUnverified === true || need.amd_backend_unverified === true) && isAmdHardware;
    let fit = "red";
    let executionMode = "unavailable";
    let reason = "A capacidade física de RAM, descontada a reserva do sistema, não atende ao requisito estimado.";

    if (!ramMinimum) {
      fit = "red";
    } else if (vramNeed === 0 && cpuFallback) {
      fit = ramComfort ? "green" : "yellow";
      executionMode = "CPU";
      reason = ramComfort
        ? "A capacidade física de RAM comporta a estimativa para execução em CPU; desempenho depende do processador."
        : "A capacidade de RAM atende com margem reduzida; execução em CPU pode ser lenta.";
    } else if (gpuComfort && ramComfort) {
      fit = "green";
      executionMode = "GPU";
      reason = backendUnverified
        ? "A capacidade física de RAM e VRAM comporta a estimativa com margem. O backend AMD/Vulkan ainda não foi validado; esta classificação avalia memória e não comprova a inferência."
        : "A capacidade física de RAM e VRAM comporta a estimativa. A disponibilidade instantânea de memória é acompanhada separadamente.";
    } else if (gpuMinimum) {
      fit = "yellow";
      executionMode = gpuPressure && cpuFallback ? "GPU + CPU/offload possível" : "GPU";
      reason = backendUnverified
        ? "A capacidade física atende ao mínimo estimado, mas a margem é reduzida para contexto, concorrência e runtime. O backend AMD/Vulkan ainda não foi validado."
        : "A capacidade física atende ao mínimo estimado, mas a margem é reduzida para contexto, concorrência e runtime.";
    } else if (cpuFallback) {
      fit = "yellow";
      executionMode = bestCapacityGpu && gpuCapacity > 0 ? "GPU + CPU/offload possível" : "CPU";
      reason = backendUnverified
        ? "A capacidade de memória permite uma tentativa, mas o backend indicado ainda não foi validado; CPU/offload pode ser necessário."
        : "A RAM física comporta a estimativa, mas a capacidade de VRAM é inferior ao alvo; a execução depende de CPU/offload e pode ser mais lenta.";
    } else {
      fit = "red";
      reason = backendUnverified
        ? "O backend necessário não foi validado e não há fallback de CPU declarado."
        : "A capacidade física de VRAM não atende ao requisito e o modelo não declara fallback de CPU.";
    }

    if (Number.isFinite(Number(need.minCpuThreads)) && Number(need.minCpuThreads) > 0
      && finitePositive(host.logicalThreads) > 0 && host.logicalThreads < Number(need.minCpuThreads)
      && fit === "green") {
      fit = "yellow";
      reason += " O número de threads disponíveis está abaixo da recomendação.";
    }

    const pressureNotes = [];
    if (ramPressure) pressureNotes.push("RAM livre no snapshot abaixo do alvo");
    if (gpuPressure) pressureNotes.push("VRAM livre no snapshot abaixo do alvo");
    if (pressureNotes.length) {
      reason += " " + pressureNotes.join(" e ") + "; isso indica concorrência momentânea, não incompatibilidade da capacidade física instalada.";
    }

    return {
      fit, label: FIT_LABELS[fit],
      memory: "RAM ~" + ramNeed + " GiB" + (vramNeed ? " · VRAM alvo ~" + vramNeed + " GiB" : ""),
      reason, confidence: "estimated", executionMode, backendUnverified,
      evidence: "Elegibilidade estimada pela capacidade física instalada, com pressão de memória instantânea reportada separadamente; carregamento e inferência não testados pelo catálogo.",
      usableRamGb: Number(usableRam.toFixed(2)),
      availableRamNowGb: Number(availableRamNow.toFixed(2)),
      usableVramGb: Number(gpuCapacity.toFixed(2)),
      availableVramNowGb: Number(gpuAvailableNow.toFixed(2)),
      selectedGpu: bestAvailableGpu ? bestAvailableGpu.name : (bestCapacityGpu ? bestCapacityGpu.name : ""),
      capacityGpu: bestCapacityGpu ? bestCapacityGpu.name : "",
      resourcePressure: { ram: ramPressure, vram: gpuPressure }
    };
  }

  function formatCompatibilityGuidance(result, requirements, confidence) {
    const fit = result && ["green", "yellow", "red", "unknown"].includes(result.fit)
      ? result.fit : "unknown";
    const need = requirements && typeof requirements === "object" ? requirements : {};
    const sourceConfidence = String(confidence || result && result.confidence || "unknown");
    const ramNeed = finitePositive(need.ramGb ?? need.ram_gb);
    const vramNeed = finitePositive(need.vramGb ?? need.vram_gb ?? need.gpu_min_vram_gb);
    const cpuFallback = need.cpuFallback === true || need.cpu_fallback === true;
    const backendUnverified = Boolean(result && result.backendUnverified === true)
      || need.backendUnverified === true || need.backend_unverified === true;
    const amdBackendUnverified = backendUnverified && result && result.backendUnverified === true
      && (need.amdBackendUnverified === true || need.amd_backend_unverified === true);
    const mode = String(result && result.executionMode || "unknown").toLowerCase();
    let processingLabel = "Processamento não determinado";
    if (backendUnverified && vramNeed > 0) {
      processingLabel = amdBackendUnverified
        ? (cpuFallback ? "GPU / Vulkan não validado · CPU possível" : "GPU / Vulkan não validado · sem fallback de CPU confirmado")
        : (cpuFallback ? "Backend GPU não validado · CPU possível" : "Backend GPU não validado · sem fallback de CPU confirmado");
    } else if (mode === "cpu") {
      processingLabel = "Processamento em CPU · estimativa";
    } else if (mode.includes("gpu") && mode.includes("cpu")) {
      processingLabel = "GPU · CPU/offload possível";
    } else if (mode.includes("gpu")) {
      processingLabel = "GPU · estimativa";
    } else if (cpuFallback && vramNeed <= 0) {
      processingLabel = "Processamento em CPU · estimativa";
    } else if (cpuFallback && mode === "unknown") {
      processingLabel = "CPU possível; GPU ainda não verificada";
    } else if (cpuFallback) {
      processingLabel = "CPU / GPU possível · distribuição não validada";
    }

    const confidenceLabels = {
      source_metadata: "Requisitos publicados pela fonte",
      explicit_source: "Requisitos declarados pelo fornecedor",
      estimated: "Estimativa calculada a partir de metadados",
      catalog_reference: "Estimativa de referência do catálogo · não oficial",
      unknown: "Evidência insuficiente para confirmar os requisitos"
    };
    const confidenceLabel = confidenceLabels[sourceConfidence] || confidenceLabels.unknown;
    const statusLabels = {
      green: "Compatível · estimativa",
      yellow: "Limitado · estimativa",
      red: "Incompatível · estimativa",
      unknown: "Não verificado"
    };
    const reason = String(result && result.reason || "Não há evidência suficiente para avaliar este modelo.");
    const pressure = result && result.resourcePressure && (result.resourcePressure.ram || result.resourcePressure.vram)
      ? "Há pressão de memória no snapshot atual; isso não altera a capacidade física instalada."
      : "";
    return {
      fit,
      statusLabel: statusLabels[fit],
      reason,
      processingLabel,
      confidenceLabel,
      pressure,
      ramGb: ramNeed,
      vramGb: vramNeed
    };
  }

  function describeHardware(hardware) {
    if (!hardware || !hardware.detected) return "Hardware não verificado · conecte o IAlocal Agent";
    const cpu = hardware.cpuName
      ? hardware.cpuName + (hardware.logicalThreads ? " · " + hardware.logicalThreads + " threads" : "")
      : "CPU não identificada";
    const ram = "RAM " + hardware.totalRamGb.toFixed(1) + " GiB (" + hardware.availableRamGb.toFixed(1) + " GiB disponível)";
    const gpu = hardware.gpus && hardware.gpus.length
      ? hardware.gpus.map(item => item.name + (item.vramGb ? " · VRAM " + item.vramGb.toFixed(1) + " GiB" : "")
        + (item.vramFreeKnown ? " (" + item.vramFreeGb.toFixed(1) + " GiB livre)" : "")
        + (item.driver ? " · driver " + item.driver : "")).join(" + ")
      : "GPU não identificada";
    return cpu + " · " + ram + " · " + gpu;
  }

  function emitHardwareState() {
    const snapshot = Object.assign({}, hardwareState);
    for (const listener of listeners) {
      try { listener(snapshot); } catch (_) {}
    }
  }

  async function refreshHardware() {
    if (monitorInFlight || !monitorStarted) return;
    monitorInFlight = true;
    const timeoutMs = monitorOptions.timeoutMs;
    const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
    const timeout = root && root.setTimeout ? root.setTimeout(() => controller && controller.abort(), timeoutMs) : null;
    try {
      const response = await root.fetch(monitorOptions.url, {
        method: "GET", mode: "cors", credentials: "omit", cache: "no-store",
        headers: { "X-IAlocal-Client": "web-v1" },
        targetAddressSpace: "loopback",
        signal: controller ? controller.signal : undefined
      });
      if (!response.ok) throw new Error("HTTP " + response.status);
      const payload = await response.json();
      if (!payload || !payload.hardware || !payload.generated_at) throw new Error("Resposta de hardware incompleta");
      const profile = normalizeHardware(payload.hardware);
      if (!profile.detected) throw new Error("RAM disponível não identificada");
      hardwareState = { profile, updatedAt: payload.generated_at, available: true, message: "Monitoramento local ativo" };
    } catch (error) {
      hardwareState = {
        profile: normalizeHardware(null), updatedAt: "", available: false,
        message: "Hardware local não verificado (" + (error && error.name === "AbortError" ? "tempo esgotado" : (error && error.message || "falha de conexão")) + ")"
      };
    } finally {
      if (timeout !== null && root && root.clearTimeout) root.clearTimeout(timeout);
      monitorInFlight = false;
      emitHardwareState();
    }
  }

  function scheduleHardwareRefresh() {
    if (!monitorStarted || !root || !root.setTimeout) return;
    if (monitorTimer !== null) root.clearTimeout(monitorTimer);
    if (root.document && root.document.hidden) return;
    monitorTimer = root.setTimeout(async () => {
      await refreshHardware();
      scheduleHardwareRefresh();
    }, monitorOptions.intervalMs);
  }

  function startHardwareMonitor(options) {
    if (monitorStarted) return;
    monitorOptions = Object.assign({
      url: "http://127.0.0.1:47653/v1/hardware",
      intervalMs: 5000,
      timeoutMs: 4500
    }, options || {});
    if (!root || typeof root.fetch !== "function") return;
    monitorStarted = true;
    refreshHardware().finally(scheduleHardwareRefresh);
    if (root.document && root.document.addEventListener) {
      root.document.addEventListener("visibilitychange", () => {
        if (root.document.hidden) {
          if (monitorTimer !== null) root.clearTimeout(monitorTimer);
          monitorTimer = null;
        } else {
          refreshHardware().finally(scheduleHardwareRefresh);
        }
      });
    }
    if (root.addEventListener) {
      root.addEventListener("pagehide", () => {
        monitorStarted = false;
        if (monitorTimer !== null) root.clearTimeout(monitorTimer);
        monitorTimer = null;
      }, { once: true });
    }
  }

  function subscribeHardware(listener) {
    if (typeof listener !== "function") return () => {};
    listeners.add(listener);
    try { listener(Object.assign({}, hardwareState)); } catch (_) {}
    return () => listeners.delete(listener);
  }

  return {
    FIT_LABELS, normalizeHardware, evaluateModelFit, formatCompatibilityGuidance, describeHardware,
    startHardwareMonitor, subscribeHardware,
    getHardwareState: () => Object.assign({}, hardwareState)
  };
});
