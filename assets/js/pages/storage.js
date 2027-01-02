// Página: Armazenamento.
import {renderStorage} from "../features/storage-explorer.js";
import {mountInventoryPage} from "../inventory/mount-inventory-page.js";

export function mountPage(payload){
  mountInventoryPage(renderStorage,payload);
}
