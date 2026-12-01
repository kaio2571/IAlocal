(function(root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.IAlocalMediaCompatibility = api;
})(typeof window !== "undefined" ? window : globalThis, function() {
  "use strict";

  const GIB = 1024 ** 3;
  const RAM_RESERVE_GIB = 1.5;
  const VRAM_RESERVE_RATIO = 0.12;
  const FIT_LABELS = Object.freeze({
    green: "Roda com folga",
    yellow: "Roda no limite",
    red: "Muito pesado",
    unknown: "Hardware não verificado"
  });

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
    const gpus = Array.isArray(source.gpus) ? source.gpus : [];
    const gpu = gpus
      .map(item => ({
        name: String(item && item.name || "GPU não identificada"),
        vendor: String(item && item.vendor || "Unknown"),
        vramGb: finitePositive(item && item.vram_bytes) / GIB,
        vramUsedGb: finitePositive(item && item.vram_used_bytes) / GIB,
        vramUsedKnown: Boolean(item && item.vram_used_bytes !== undefined && item.vram_used_bytes !== null
          && Number.isFinite(Number(item.vram_used_bytes)) && Number(item.vram_used_bytes) >= 0),
        vramFreeGb: Boolean(item && item.vram_free_bytes !== undefined && item.vram_free_bytes !== null
          && Number.isFinite(Number(item.vram_free_bytes)) && Number(item.vram_free_bytes) >= 0)
          ? Number(item.vram_free_bytes) / GIB : null,
        utilizationPercent: Number.isFinite(Number(item && item.utilization_percent))
          && Number(item.utilization_percent) >= 0 && Number(item.utilization_percent) <= 100
          ? Number(item.utilization_percent) : null,
        driver: String(item && item.driver || "")
      }))
      .sort((a, b) => b.vramGb - a.vramGb)[0] || null;

    return {
      detected: totalRamGb > 0,
      cpuName: String(cpu.name || ""),
      logicalThreads: finitePositive(cpu.logical_threads),
      architecture: String(cpu.architecture || ""),
      totalRamGb,
      availableRamGb,
      gpuName: gpu ? gpu.name : "",
      gpuVendor: gpu ? gpu.vendor : "",
      gpuDriver: gpu ? gpu.driver : "",
      vramGb: gpu ? gpu.vramGb : 0,
      vramUsedGb: gpu ? gpu.vramUsedGb : 0,
      vramUsedKnown: Boolean(gpu && gpu.vramUsedKnown),
      vramFreeGb: gpu ? gpu.vramFreeGb : null,
      vramFreeKnown: Boolean(gpu && gpu.vramFreeGb !== null),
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
        fit: "unknown",
        label: FIT_LABELS.unknown,
        memory: "Requisitos de referência: RAM ~" + (ramNeed || "—") + " GB",
        reason: "Conecte o IAlocal Agent para consultar a RAM e a GPU reais deste computador."
      };
    }

    const ramUsable = Math.max(0, finitePositive(host.availableRamGb) - RAM_RESERVE_GIB);
    const ramTotal = finitePositive(host.totalRamGb);
    const vramUsable = host.vramFreeKnown
      ? Math.max(0, finitePositive(host.vramFreeGb) - finitePositive(host.vramGb) * VRAM_RESERVE_RATIO)
      : Math.max(0, finitePositive(host.vramGb) * (1 - VRAM_RESERVE_RATIO));
    const hasGpu = vramNeed > 0 && finitePositive(host.vramGb) > 0;
    const hasRamComfort = ramUsable >= ramNeed * 1.15;
    const hasRamMargin = ramUsable >= ramNeed * 0.8 || ramTotal >= ramNeed * 1.2;
    const hasVramComfort = hasGpu && vramUsable >= vramNeed * 1.2;
    const hasVramMargin = hasGpu && vramUsable >= vramNeed * 0.8;
    let fit = "red";
    let reason = "A RAM disponível e a VRAM detectada ficam abaixo da margem mínima estimada.";

    if (vramNeed === 0 && need.cpuFallback) {
      if (hasRamComfort) {
        fit = "green";
        reason = "A estimativa cabe na RAM disponível; o executor pode trabalhar em CPU.";
      } else if (ramUsable >= ramNeed * 0.7 || ramTotal >= ramNeed * 1.1) {
        fit = "yellow";
        reason = "A execução em CPU é possível com menos margem; outros programas podem causar lentidão.";
      }
    } else if (hasVramComfort && hasRamComfort) {
      fit = "green";
      reason = "Há margem estimada de RAM e VRAM para o perfil de execução informado.";
    } else if (
      (hasVramMargin && hasRamMargin) ||
      (need.cpuFallback && ramUsable >= ramNeed * 0.8) ||
      (ramUsable >= ramNeed * 1.3 && ramTotal >= ramNeed * 1.5)
    ) {
      fit = "yellow";
      reason = hasGpu && !hasVramComfort
        ? "Pode exigir offload para RAM; contexto, resolução e concorrência reduzem a margem."
        : "A memória parece suficiente com margem reduzida; espere maior lentidão ou offload.";
    }

    if (fit === "green" && need.amdBackendUnverified && String(host.gpuVendor).toLowerCase() === "amd" && vramNeed > 0) {
      fit = "yellow";
      reason = "A memória estimada é suficiente, mas o backend AMD deste executor ainda não foi validado.";
    }

    return {
      fit,
      label: FIT_LABELS[fit],
      memory: (vramNeed ? "VRAM ~" + vramNeed + " GB · " : "") + "RAM ~" + ramNeed + " GB",
      reason
    };
  }

  function describeHardware(hardware) {
    if (!hardware || !hardware.detected) return "Hardware não verificado · conecte o IAlocal Agent";
    const cpu = hardware.cpuName
      ? hardware.cpuName + (hardware.logicalThreads ? " · " + hardware.logicalThreads + " threads" : "")
      : "CPU não identificada";
    const ram = "RAM " + hardware.totalRamGb.toFixed(1) + " GB (" + hardware.availableRamGb.toFixed(1) + " GB disponível)";
    const gpu = hardware.gpuName
      ? hardware.gpuName + (hardware.vramGb ? " · VRAM " + hardware.vramGb.toFixed(1) + " GB" : "")
        + (hardware.vramUsedKnown || hardware.vramFreeKnown
          ? " (" + (hardware.vramUsedKnown ? hardware.vramUsedGb.toFixed(1) + " GB usada" : "uso não informado")
            + (hardware.vramFreeKnown ? " · " + hardware.vramFreeGb.toFixed(1) + " GB livre" : "") + ")" : "")
        + (hardware.gpuUtilizationPercent !== null ? " · GPU " + hardware.gpuUtilizationPercent.toFixed(0) + "%" : "")
        + (hardware.gpuDriver ? " · driver " + hardware.gpuDriver : "")
      : "GPU não identificada";
    return cpu + " · " + ram + " · " + gpu;
  }

  return { FIT_LABELS, normalizeHardware, evaluateModelFit, describeHardware };
});
