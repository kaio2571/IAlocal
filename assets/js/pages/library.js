// Página: Biblioteca.
import {startAutomaticInventoryScan} from "../inventory/scan.js";
import {setupLibrary} from "../library/library-page.js";

export function mountPage(payload){
  setupLibrary();
  startAutomaticInventoryScan(payload);
}
