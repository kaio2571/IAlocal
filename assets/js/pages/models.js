// Página: Modelos.
import {renderModels, setupModelsPage} from "../features/models-page.js";
import {mountInventoryPage} from "../inventory/mount-inventory-page.js";

export function mountPage(payload){
  setupModelsPage();
  mountInventoryPage(renderModels,payload);
}
