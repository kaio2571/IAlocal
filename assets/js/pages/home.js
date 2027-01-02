// Página: Início.
import {setupHome} from "../features/home.js";
import {startAutomaticInventoryScan} from "../inventory/scan.js";

export function mountPage(payload){
  setupHome(payload);
  startAutomaticInventoryScan(payload);
}
