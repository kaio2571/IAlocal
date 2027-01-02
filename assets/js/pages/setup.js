// Página: Configuração.
import {startAutomaticInventoryScan} from "../inventory/scan.js";
import {setupSetupPage} from "../settings/settings-page.js";

export function mountPage(payload){
  setupSetupPage();
  startAutomaticInventoryScan(payload);
}
