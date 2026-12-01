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
      detected: totalRamGb > 0 && availableRamGb > 0,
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
    if (!host.detected || !ramNeed) {
      return {
        fit: "unknown", label: FIT_LABELS.unknown,
        memory: "RAM ~" + (ramNeed || "—") + " GB" + (vramNeed ? " · VRAM alvo ~" + vramNeed + " GB" : ""),
        reason: "Dados atuais de RAM/GPU ou requisitos do modelo insuficientes.",
        confidence: "none", executionMode: "unknown",
        evidence: "Sem snapshot de hardware atual; nenhuma execução foi comprovada."
      };
    }

    const ramReserve = Math.max(RAM_RESERVE_MIN_GIB, host.totalRamGb * RAM_RESERVE_RATIO);
    const usableRam = Math.max(0, host.availableRamGb - ramReserve);
    const ramComfort = usableRam >= ramNeed * 1.15;
    const ramMinimum = usableRam >= ramNeed;
    const gpus = Array.isArray(host.gpus) ? host.gpus : [];
    const bestGpu = gpus.slice().sort((a, b) => {
      const av = Number.isFinite(Number(a.usableVramGb)) ? Math.max(0, Number(a.usableVramGb)) : Math.max(0, finitePositive(a.vramGb) * (1 - VRAM_RESERVE_RATIO));
      const bv = Number.isFinite(Number(b.usableVramGb)) ? Math.max(0, Number(b.usableVramGb)) : Math.max(0, finitePositive(b.vramGb) * (1 - VRAM_RESERVE_RATIO));
      return bv - av;
    })[0] || null;
    const gpuUsable = bestGpu
      ? (Number.isFinite(Number(bestGpu.usableVramGb)) ? Math.max(0, Number(bestGpu.usableVramGb)) : Math.max(0, finitePositive(bestGpu.vramGb) * (1 - VRAM_RESERVE_RATIO)))
      : 0;
    const gpuComfort = vramNeed > 0 && gpuUsable >= vramNeed * 1.15;
    const gpuMinimum = vramNeed > 0 && gpuUsable >= vramNeed;
    const cpuFallback = need.cpuFallback === true;
    const backendUnverified = need.backendUnverified === true || need.amdBackendUnverified === true;
    let fit = "red";
    let executionMode = "unavailable";
    let reason = "A RAM disponível não atende ao requisito estimado; execução local não recomendada.";

    if (!ramMinimum) {
      fit = "red";
    } else if (vramNeed === 0 && cpuFallback) {
      fit = ramComfort ? "green" : "yellow";
      executionMode = "CPU";
      reason = ramComfort
        ? "Há margem estimada de RAM para execução em CPU; desempenho depende do processador."
        : "A RAM atende com margem reduzida; execução em CPU pode ser lenta.";
    } else if (gpuComfort && ramComfort && !backendUnverified) {
      fit = "green";
      executionMode = "GPU";
      reason = "RAM e VRAM disponíveis atendem à estimativa; backend ainda precisa ser confirmado pelo executor.";
    } else if (gpuMinimum && !backendUnverified) {
      fit = "yellow";
      executionMode = "GPU";
      reason = "A GPU atende ao mínimo estimado, mas há pouca margem para contexto, concorrência e runtime.";
    } else if (cpuFallback) {
      fit = "yellow";
      executionMode = bestGpu && gpuUsable > 0 ? "GPU + CPU/offload possível" : "CPU";
      reason = backendUnverified
        ? "Memória suficiente em estimativa, mas o backend indicado ainda não foi validado; CPU/offload pode ser necessário."
        : "A RAM permite uma tentativa, mas GPU/VRAM não oferece margem suficiente; espere offload ou menor desempenho.";
    } else {
      fit = "red";
      reason = backendUnverified
        ? "O backend necessário não foi validado e não há fallback de CPU declarado."
        : "A VRAM disponível não atende ao requisito e o modelo não declara fallback de CPU.";
    }

    if (Number.isFinite(Number(need.minCpuThreads)) && Number(need.minCpuThreads) > 0
      && finitePositive(host.logicalThreads) > 0 && host.logicalThreads < Number(need.minCpuThreads)
      && fit === "green") {
      fit = "yellow";
      reason += " O número de threads disponíveis está abaixo da recomendação.";
    }

    return {
      fit, label: FIT_LABELS[fit],
      memory: "RAM ~" + ramNeed + " GB" + (vramNeed ? " · VRAM alvo ~" + vramNeed + " GB" : ""),
      reason, confidence: "estimated", executionMode,
      evidence: "Estimativa por requisitos declarados e snapshot de hardware; carregamento e inferência não testados.",
      usableRamGb: Number(usableRam.toFixed(2)),
      selectedGpu: bestGpu ? bestGpu.name : "",
      usableVramGb: Number(gpuUsable.toFixed(2))
    };
  }

  function describeHardware(hardware) {
    if (!hardware || !hardware.detected) return "Hardware não verificado · conecte o IAlocal Agent";
    const cpu = hardware.cpuName
      ? hardware.cpuName + (hardware.logicalThreads ? " · " + hardware.logicalThreads + " threads" : "")
      : "CPU não identificada";
    const ram = "RAM " + hardware.totalRamGb.toFixed(1) + " GB (" + hardware.availableRamGb.toFixed(1) + " GB disponível)";
    const gpu = hardware.gpus && hardware.gpus.length
      ? hardware.gpus.map(item => item.name + (item.vramGb ? " · VRAM " + item.vramGb.toFixed(1) + " GB" : "")
        + (item.vramFreeKnown ? " (" + item.vramFreeGb.toFixed(1) + " GB livre)" : "")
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
    FIT_LABELS, normalizeHardware, evaluateModelFit, describeHardware,
    startHardwareMonitor, subscribeHardware,
    getHardwareState: () => Object.assign({}, hardwareState)
  };
});
