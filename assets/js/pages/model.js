// Página: Detalhes do modelo.
import {startAutomaticInventoryScan} from "../inventory/scan.js";
import {setupModelDetail} from "../store/model-detail.js";

export function mountPage(payload){
  setupModelDetail();
  startAutomaticInventoryScan(payload);
}
