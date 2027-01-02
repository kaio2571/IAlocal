// Página: Loja de modelos.
import {startAutomaticInventoryScan} from "../inventory/scan.js";
import {setupModelStore} from "../store/ollama-catalog.js";
import {setupRwkvCatalog} from "../store/rwkv-catalog.js";
import {setupUniversalCatalog} from "../store/universal-catalog.js";
import {setupMediaModelCatalog} from "../store/media-catalog.js";
import {setupExperimentalModels} from "../store/experimental-models.js";

export function mountPage(payload){
  setupRwkvCatalog(setupModelStore());
  setupUniversalCatalog();
  setupMediaModelCatalog();
  setupExperimentalModels();
  startAutomaticInventoryScan(payload);
}
