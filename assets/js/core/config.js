// Endereços do IAlocal Agent, chaves de armazenamento e limites compartilhados.
export const AGENT_URL = "http://127.0.0.1:47653/v1/inventory";
export const UNINSTALL_URL = "http://127.0.0.1:47653/v1/models/uninstall";
export const GGUF_INSPECT_URL = "http://127.0.0.1:47653/v1/models/gguf/inspect";
export const GGUF_INTEGRITY_URL = "http://127.0.0.1:47653/v1/models/gguf/integrity";
export const GGUF_RUNTIME_URL = "http://127.0.0.1:47653/v1/models/gguf/runtime";
export const GGUF_METADATA_CACHE_KEY = "ialocal.gguf-metadata.v1";
export const INSTALL_COMMAND = "curl -fsSL https://raw.githubusercontent.com/kaio2571/IAlocal/main/agent/install.sh | bash";
export const INVENTORY_KEY = "ialocal.inventory.v1";
export const AUTO_INVENTORY_MAX_AGE_MS = 5 * 60 * 1000;
export const INVENTORY_PAGES = new Set(["overview","models","executors","hardware","storage","software"]);
export const CHAT_STATE_KEY = "ialocal.chat.v1";
export const CHAT_BACKEND_PREFERENCE_KEY = "ialocal.chat.backend.v1";
export const CHAT_MODELS_URL = "http://127.0.0.1:47653/v1/chat/models";
export const CHAT_MODEL_SWITCH_URL = "http://127.0.0.1:47653/v1/chat/model/switch";
export const EXPERIMENTAL_MODELS_STATUS_URL = "http://127.0.0.1:47653/v1/experimental/models/status";
export const CHAT_MODEL_REFRESH_INTERVAL_MS = 8000;
export const CHAT_MODEL_READINESS_GRACE_MS = 24000;
export const CHAT_STREAM_URL = "http://127.0.0.1:47653/v1/chat/stream";
export const CHAT_IMAGE_BASE_URL = "http://127.0.0.1:47653/v1/images";
export const CHAT_IMAGE_MODEL_KEY = "ialocal.chat.image-model.v1";
export const CHAT_IMAGE_EDIT_STRENGTH_KEY = "ialocal.chat.image_edit_strength.v1";
export const IMAGE_GENERATION_MIRROR_KEY = "ialocal.image-generation.mirror.v1";
export const CHAT_FILES_STREAM_URL = "http://127.0.0.1:47653/v1/chat/files/stream";
export const CHAT_SPEECH_URL = "http://127.0.0.1:47653/v1/speech";
export const CHAT_ATTACHMENTS_INGEST_URL = "http://127.0.0.1:47653/v1/chat/attachments/ingest";
export const CHAT_ATTACHMENTS_DELETE_URL = "http://127.0.0.1:47653/v1/chat/attachments/delete";
export const CHAT_CONTEXT_FORGET_URL = "http://127.0.0.1:47653/v1/chat/context/forget";
export const CHAT_UPLOAD_INIT_URL = "http://127.0.0.1:47653/v1/chat/uploads/init";
export const CHAT_UPLOADS_URL = "http://127.0.0.1:47653/v1/chat/uploads";
export const VOICE_STATUS_URL = "http://127.0.0.1:47653/v1/voice/status";
export const VOICE_ACTIVATE_URL = "http://127.0.0.1:47653/v1/voice/activate";
export const MODEL_PULL_URL = "http://127.0.0.1:47653/v1/models/pull";
export const GENERATED_LIBRARY_DB = "ialocal.generated-library.v1";
export const GENERATED_LIBRARY_STORE = "files";
export const CHAT_EXECUTE_URL = "http://127.0.0.1:47653/v1/runtime/execute";
export const UPDATE_CHECK_URL = "http://127.0.0.1:47653/v1/update/check";
export const UPDATE_APPLY_URL = "http://127.0.0.1:47653/v1/update/apply";
export const UPDATE_STATUS_URL = "http://127.0.0.1:47653/v1/update/status";
export const SETUP_STATUS_URL = "http://127.0.0.1:47653/v1/setup/status";
export const OLLAMA_OPTIMIZATION_URL = "http://127.0.0.1:47653/v1/ollama/optimization";
export const ENVIRONMENT_STATUS_URL = "http://127.0.0.1:47653/v1/environment/status";
export const GPU_POWER_URL = "http://127.0.0.1:47653/v1/settings/gpu";
export const GPU_FAN_URL = "http://127.0.0.1:47653/v1/settings/gpu-fan";
export const CHAT_THINK_KEY = "ialocal.chat.think";
export const CHAT_AUTO_SPEAK_KEY = "ialocal.chat.auto-speak.v1";
export const CHAT_FONT_SIZE_KEY = "ialocal.chat.font-size";
export const SIDEBAR_PIN_KEY = "ialocal.sidebar.pinned-open.v1";
export const LOCAL_SETTINGS_URL = "http://127.0.0.1:47653/v1/settings/preferences";
export const LOCAL_SETTINGS_PENDING_KEY = "ialocal.settings.pending.v1";
export const LEGACY_IMAGE_STUDIO_PENDING_KEY = "ialocal.image-studio.settings.pending.v1";
export const DEFAULT_CHAT_FONT_SIZE = 13;
export const RUNTIME_ACTION_URL = "http://127.0.0.1:47653/v1/runtime";
export const API_CHECKS = [
  {name:"Ollama",base:"http://127.0.0.1:11434",endpoint:"/api/tags",parse:data=>(data.models||[]).map(m=>({name:m.name||m.model||"Modelo sem nome"}))},
  {name:"LM Studio",base:"http://127.0.0.1:1234",endpoint:"/v1/models",parse:data=>(data.data||[]).map(m=>({name:m.id||"Modelo sem nome"}))},
  {name:"LocalAI",base:"http://127.0.0.1:8080",endpoint:"/v1/models",parse:data=>(data.data||data.models||[]).map(m=>({name:m.id||m.name||String(m)}))},
  {name:"Jan",base:"http://127.0.0.1:1337",endpoint:"/v1/models",parse:data=>(data.data||[]).map(m=>({name:m.id||"Modelo sem nome"}))}
];
