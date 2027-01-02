// Página: Agentes.
import {setupAgentsPage} from "../shell/agent-status.js";
import {setupFloatingResourceMonitor} from "../shell/resource-monitor.js";

export function mountPage(){
  setupFloatingResourceMonitor();
  setupAgentsPage();
}
