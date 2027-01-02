"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { readAppSource } = require("./helpers/frontend-source.cjs");

const root = path.join(__dirname, "..");
const app = readAppSource();
const detail = fs.readFileSync(path.join(root, "pages", "model.html"), "utf8");
const agent = fs.readFileSync(path.join(root, "agent", "ialocal_agent.py"), "utf8");
const ollamaRoutes = fs.readFileSync(path.join(root, "agent/backend/api/routes/ollama_downloads.py"), "utf8");
const ollamaManager = fs.readFileSync(path.join(root, "agent", "ollama_download_manager.py"), "utf8");
const mediaManager = fs.readFileSync(path.join(root, "agent", "media_model_manager.py"), "utf8");

const start = app.indexOf("async function consumeOllamaPullStream");
const end = app.indexOf("\nfunction ollamaPullErrorMessage", start);
assert.ok(start >= 0 && end > start, "Ollama NDJSON reader must be a reusable top-level helper");
const consume = new Function(app.slice(start, end) + "; return consumeOllamaPullStream;")();

function responseFromChunks(chunks, options = {}) {
  let index = 0, cancelled = false;
  return {
    ok: options.ok !== false,
    status: options.status || (options.ok === false ? 409 : 200),
    json: async () => options.payload || {},
    body: {
      getReader() {
        return {
          async read() {
            if (index >= chunks.length) return {done: true};
            return {done: false, value: Buffer.from(chunks[index++])};
          },
          async cancel() { cancelled = true; }
        };
      }
    },
    wasCancelled: () => cancelled
  };
}

(async () => {
  const events = [
    {type:"status",status:"Conectando ao Ollama"},
    {type:"progress",status:"downloading digest-a",digest:"sha256:a",progress_scope:"digest",completed:40,total:100},
    {type:"progress",status:"downloading digest-b",digest:"sha256:b",progress_scope:"digest",completed:10,total:50},
    {type:"complete",result:{model:"qwen3:4b",status:"success"}}
  ];
  const wire = events.map(event => JSON.stringify(event) + "\n").join("");
  const chunks = [wire.slice(0,17), wire.slice(17,93), wire.slice(93,wire.length-5), wire.slice(wire.length-5)];
  const response = responseFromChunks(chunks);
  const received = [];
  assert.equal(await consume(response, event => received.push(event)), true);
  assert.deepEqual(received, events, "reader must preserve NDJSON events split across arbitrary chunks");

  await assert.rejects(
    consume(responseFromChunks([], {ok:false,payload:{error:"ollama_model_download_in_progress"}}), () => {}),
    error => error.code === "ollama_model_download_in_progress"
  );

  const failed = responseFromChunks([JSON.stringify({type:"error",error:"ollama_pull_failed"})]);
  await assert.rejects(
    consume(failed, () => {}),
    error => error.code === "ollama_pull_failed"
  );
  assert.equal(failed.wasCancelled(), true, "failed streams must cancel the reader");

  await assert.rejects(
    consume(responseFromChunks([JSON.stringify({type:"status",status:"downloading"})]), () => {}),
    /ollama_pull_incomplete/
  );

  await assert.rejects(
    consume(responseFromChunks(["{invalid json}\n"]), () => {}),
    /ollama_pull_invalid_stream/
  );

  assert.ok((app.match(/consumeOllamaPullStream\(response/g) || []).length >= 2,
    "both the model store and model details must consume the same NDJSON stream");
  assert.ok(app.includes("Camada atual "), "Ollama UI must label the percentage as the current layer, not whole-model progress");
  assert.ok(app.includes('event.progress_scope==="digest"'), "byte progress must be scoped to a digest");
  assert.ok(detail.includes('id="modelDetailPullProgress"'));
  assert.ok(detail.includes('id="modelDetailPullTrack"'));
  assert.ok(detail.includes('aria-live="polite"'));
  assert.ok(app.includes('cancelPull?.addEventListener("click"'), "the Store must expose an explicit Ollama cancellation action");
  assert.ok(app.includes('fetch(detailPullsUrl+"/cancel"'), "model details must cancel the durable Agent job, not merely close the browser stream");
  assert.ok(app.includes("signal:controller.signal"), "the Store cancellation action must close its stream request");
  assert.ok(app.includes("signal:detailPullController.signal"), "model detail stream requests must remain abortable during page teardown");
  assert.ok(app.includes('const ollamaPullsUrl="http://127.0.0.1:47653/v1/models/pulls"'), "Store must read the persistent Ollama queue");
  assert.ok(app.includes('const ollamaPullsUrl="http://127.0.0.1:47653/v1/models/pulls"') || app.includes('const detailPullsUrl="http://127.0.0.1:47653/v1/models/pulls"'), "detail and Store must use the Agent queue API");
  assert.ok(app.includes('setInterval(()=>{void refreshOllamaQueue();},2500)'), "Store must reconcile queue state after reload and while the page remains open");
  assert.ok(app.includes("function renderOllamaQueue(data)"), "Store must render active tasks and durable history");
  assert.ok(app.includes('fetch("http://127.0.0.1:47653/v1/models/downloads/clear-history"'), "Store must call the unified backend history cleanup endpoint");
  assert.ok(app.includes('clearHistoryButton=$("clearDownloadHistory")'), "Store must expose a single clear-history control");
  assert.ok(agent.includes('"/v1/models/downloads/clear-history"'), "Agent POST allowlist must authorize history cleanup");
  assert.ok(ollamaManager.includes("def clear_history(self)"), "Ollama ledger must own lifecycle-safe history cleanup");
  assert.ok(mediaManager.includes("def clear_history(self)"), "media manager must own lifecycle-safe history cleanup");
  assert.ok(app.includes("function cancelOllamaJob(jobId)"), "Store must expose durable job cancellation");
  assert.ok(app.includes("function clearRecentDownloadHistory()"), "Store must expose a unified history-cleanup action");
  assert.ok(app.includes("/v1/models/downloads/clear-history"), "cleanup must use the Agent's single local endpoint");
  assert.ok(app.includes("ialocal:download-history-cleared"), "media queue must refresh after unified cleanup");
  assert.ok(fs.readFileSync(path.join(root, "pages", "store.html"), "utf8").includes('id="clearDownloadHistory"'),
    "download center must expose an explicit clear-history button");
  assert.ok(agent.includes('"/v1/models/pulls/cancel"'), "Agent POST allowlist must authorize the explicit cancellation route");
  assert.ok(agent.includes("ollama_downloads_routes.handle_get("), "Agent must dispatch the Ollama GET queue controller");
  assert.ok(agent.includes("pull_manager_factory=_ollama_pull_manager"), "Ollama durable manager must be injected");
  assert.ok(ollamaRoutes.includes('if route == "/v1/models/pulls":'), "Controller must expose the durable Ollama queue");
  assert.ok(ollamaRoutes.includes('if route.startswith("/v1/models/pulls/")'), "Controller must expose individual persisted job status");
  assert.ok(agent.includes('"/v1/models/pulls/cancel"'), "Agent must keep the explicit POST cancellation route");
  assert.ok(fs.readFileSync(path.join(root, "pages", "store.html"), "utf8").includes('id="modelPullCancel"'));
  assert.ok(detail.includes('id="modelDetailPullCancel"'));
  assert.match(agent, /"progress_scope": "digest" if current_digest else "stage"/);
  assert.match(agent, /"digest": current_digest/);
  console.log("Model download stream integration tests passed.");
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
