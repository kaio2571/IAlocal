// Página: Chat.
import {setupChat} from "../chat/chat-page.js";
import {startAutomaticInventoryScan} from "../inventory/scan.js";
import {setupFloatingResourceMonitor} from "../shell/resource-monitor.js";

export function mountPage(payload){
  setupFloatingResourceMonitor();
  setupChat();
  startAutomaticInventoryScan(payload);
}
