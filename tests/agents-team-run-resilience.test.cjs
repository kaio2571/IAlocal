const fs = require("fs"), vm = require("vm"), assert = require("assert");
const source = fs.readFileSync(__dirname + "/../assets/agents-runtime.js", "utf8");

function fake() {
  const store = { listeners: {}, dataset: {}, style: {}, files: [], value: "", textContent: "", children: [] };
  const fn = () => proxy;
  const proxy = new Proxy(fn, {
    get(_, key) {
      if (key in store) return store[key];
      if (key === Symbol.toPrimitive) return () => "";
      if (key === Symbol.iterator) return function* () {};
      if (key === "addEventListener") return (type, cb) => { store.listeners[type] = cb; };
      if (key === "querySelectorAll") return () => [];
      if (key === "then") return undefined;
      return (store[key] = fake());
    },
    set(_, key, value) { store[key] = value; return true; },
    apply: () => fake()
  });
  return proxy;
}

async function scenario(routes) {
  const elements = {}, calls = [];
  const $ = id => { if (!elements[id]) { elements[id] = fake(); elements[id].style.setProperty = () => {}; elements[id].style.removeProperty = () => {}; } return elements[id]; };
  const session = { id: "a".repeat(32), status: "executing", message: "oi", participants: [], reviews: [], messages: [] };
  const defaults = {
    "/health": { version: "999.0.0" },
    "/v1/agents/team/bootstrap": {},
    "/v1/chat/models": { online: true, models: [{ ready: true, backend: "ollama", id: "m", name: "m", model: "m" }] },
    "/v1/agents/team/conversations": { conversations: [] },
    "/v1/agents/team/sessions": { sessions: [] }
  };
  const fetch = async url => {
    const path = url.replace(/^https?:\/\/[^/]+/, "").split("?")[0];
    calls.push(path);
    const route = routes(path, session, calls);
    if (route === "network") throw new TypeError("offline");
    return { ok: true, status: 200, json: async () => route || defaults[path] || {} };
  };
  const window = { addEventListener() {}, matchMedia: () => ({ matches: false, addEventListener() {} }), requestAnimationFrame: cb => cb(), getComputedStyle: () => ({}) };
  const document = { body: fake(), getElementById: $, querySelectorAll: () => [], querySelector: () => fake(), createElement: fake, createTextNode: fake,
    createElementNS: fake, createDocumentFragment: fake, addEventListener() {} };
  vm.runInNewContext(source, { window, document, fetch, console, URL, Date, setTimeout, clearTimeout,
    setInterval: () => 1, clearInterval() {}, localStorage: { getItem: () => null, setItem() {} },
    Node: {}, crypto: require("crypto").webcrypto });
  await window.IAlocalAgents.initialize();
  $("agentTeamTask").value = "oi";
  const submit = () => $("agentTeamRunForm").listeners.submit({ preventDefault() {} });
  return { $, calls, submit };
}

(async () => {
  // 1. Parar antes do POST não pode iniciar a execução.
  let t = await scenario(() => null);
  const first = t.submit(); t.submit(); await first;
  assert(!t.calls.includes("/v1/agents/team/run"), "cancelamento precoce ainda enviou a execução");
  assert.strictEqual(t.$("agentTeamTask").value, "oi");

  // 2. Falha ao recarregar o histórico não transforma sucesso em falha.
  t = await scenario(path => path === "/v1/agents/team/run"
    ? { conversation_id: "b".repeat(32), session: { id: "a".repeat(32), status: "completed" } }
    : path === "/v1/agents/team/conversations/" + "b".repeat(32) ? "network" : null);
  await t.submit();
  assert.strictEqual(t.$("agentTeamTask").value, "", "pedido concluído voltou para o campo");

  // 3. Conexão perdida com execução ativa mantém o acompanhamento.
  t = await scenario((path, session, calls) => path === "/v1/agents/team/run" ? "network"
    : path === "/v1/agents/team/sessions" ? { sessions: calls.includes("/v1/agents/team/run") ? [session] : [] }
    : path.endsWith(session.id) ? { session } : null);
  await t.submit();
  assert.strictEqual(t.$("agentTeamTask").disabled, true, "interface liberada com a equipe ainda em execução");
  assert.strictEqual(t.$("agentTeamTask").value, "");
  console.log("Team run resilience tests passed.");
})().catch(error => { console.error(error.stack); process.exit(1); });
