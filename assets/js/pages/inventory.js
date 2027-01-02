// Página: Visão geral, executores, hardware e software.
import {page} from "../core/dom.js";
import {
  renderExecutors,
  renderHardware,
  renderOverview,
  renderSoftware
} from "../features/inventory-pages.js";
import {mountInventoryPage} from "../inventory/mount-inventory-page.js";

const RENDERERS={
  overview:renderOverview,
  executors:renderExecutors,
  hardware:renderHardware,
  software:renderSoftware
};

export function mountPage(payload){
  mountInventoryPage(RENDERERS[page],payload);
}
