import json
import shutil
import stat
import tempfile
import unittest
import threading
import time
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agents_runtime
import artifact_validator


class AgentWorkspaceTests(unittest.TestCase):
    def _profile(self, name="Agent Alpha", **updates):
        value = {
            "name": name,
            "description": "Agent de teste",
            "role": "Analista",
            "instructions": "Analise com precisão e declare incertezas.",
            "model": "auto",
            "temperature": 0.2,
            "context_tokens": 4096,
            "output_tokens": 1024,
            "memory_enabled": True,
            "tools": [],
        }
        value.update(updates)
        return value

    def test_create_update_delete_agent_and_private_storage(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            created = workspace.create_agent(self._profile())
            agent = created["agent"]
            agent_id = agent["id"]
            self.assertRegex(agent_id, r"^[a-f0-9]{32}$")
            self.assertEqual(workspace.list_agents()["count"], 1)
            self.assertTrue(Path(temporary, "Agents", "Registry", agent_id + ".json").is_file())
            instance = Path(temporary, "Agents", "Instances", agent_id)
            self.assertTrue((instance / "memory.json").is_file())
            self.assertEqual(stat.S_IMODE(instance.stat().st_mode), 0o700)
            saved = workspace.update_agent(agent_id, {"name": "Agent Beta", "temperature": 0.7})["agent"]
            self.assertEqual(saved["name"], "Agent Beta")
            self.assertEqual(saved["created_at"], agent["created_at"])
            self.assertEqual(saved["temperature"], 0.7)
            self.assertTrue(workspace.delete_agent(agent_id)["success"])
            self.assertEqual(workspace.list_agents()["count"], 0)
            self.assertFalse(instance.exists())

    def test_preset_creation_skips_chmod_when_mount_modes_are_already_private(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            with patch.object(agents_runtime.os, "chmod", side_effect=OSError("chmod unsupported")) as chmod:
                result = workspace.install_predefined_agents()
            self.assertEqual(result["installed_count"], len(agents_runtime.PREDEFINED_AGENT_PRESETS))
            self.assertEqual(workspace.list_agents()["count"], len(agents_runtime.PREDEFINED_AGENT_PRESETS))
            chmod.assert_not_called()

    def test_storage_reports_unsupported_permissions_only_when_mode_is_not_private(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / "shared"
            directory.mkdir()
            agents_runtime.os.chmod(directory, 0o755)
            with patch.object(agents_runtime.os, "chmod", side_effect=OSError(95, "Operation not supported")):
                with self.assertRaises(agents_runtime.AgentWorkspaceError) as caught:
                    agents_runtime.AgentWorkspace._ensure_private_mode(directory, 0o700)
            self.assertEqual(caught.exception.code, "agent_storage_permissions_unsupported")
            self.assertEqual(caught.exception.status, 507)

    def test_storage_error_code_classifies_read_only_and_permission_failures(self):
        import errno
        self.assertEqual(
            agents_runtime.storage_error_code(OSError(errno.EROFS, "Read-only file system")),
            "agent_storage_read_only",
        )
        self.assertEqual(
            agents_runtime.storage_error_code(OSError(errno.EACCES, "Permission denied")),
            "agent_storage_permission_denied",
        )

    def test_existing_agents_parent_is_restricted_before_profiles_are_created(self):
        with tempfile.TemporaryDirectory() as temporary:
            agents_root = Path(temporary) / "Agents"
            agents_root.mkdir(mode=0o755)
            agents_runtime.os.chmod(agents_root, 0o755)
            workspace = agents_runtime.AgentWorkspace(temporary)
            result = workspace.install_predefined_agents()
            self.assertEqual(result["installed_count"], len(agents_runtime.PREDEFINED_AGENT_PRESETS))
            self.assertEqual(stat.S_IMODE(agents_root.stat().st_mode), 0o700)
            self.assertEqual(workspace.list_agents()["count"], len(agents_runtime.PREDEFINED_AGENT_PRESETS))

    def test_systemd_state_directory_is_preferred_for_agent_fallback(self):
        import hashlib
        with tempfile.TemporaryDirectory() as temporary:
            primary = Path(temporary) / "configured-ai"
            systemd_state = Path(temporary) / "systemd-state" / "ialocal-agent"
            xdg_state = Path(temporary) / "xdg-state"
            with patch.dict(
                agents_runtime.os.environ,
                {
                    "IALOCAL_AGENT_STATE_ROOT": "",
                    "STATE_DIRECTORY": str(systemd_state),
                    "XDG_STATE_HOME": str(xdg_state),
                },
                clear=False,
            ):
                roots = agents_runtime.AgentWorkspace._fallback_roots_for(primary)
            identity = hashlib.sha256(str(primary.resolve()).encode("utf-8")).hexdigest()[:24]
            self.assertEqual(
                roots[0],
                systemd_state / "agent-workspaces" / identity,
            )

    def test_read_only_primary_automatically_uses_private_persistent_fallback(self):
        import errno
        with tempfile.TemporaryDirectory() as temporary:
            primary = Path(temporary) / "configured-ai"
            primary.mkdir()
            state_home = Path(temporary) / "local-state"
            agents_root = primary / "Agents"
            agents_root.mkdir(mode=0o755)
            agents_runtime.os.chmod(agents_root, 0o755)
            with patch.dict(agents_runtime.os.environ, {"XDG_STATE_HOME": str(state_home)}):
                workspace = agents_runtime.AgentWorkspace(primary)
                original_ensure = workspace._ensure_directory

                def read_only_primary(path, *, create):
                    if Path(path) == agents_root:
                        raise OSError(errno.EROFS, "Read-only file system")
                    return original_ensure(path, create=create)

                with patch.object(workspace, "_ensure_directory", side_effect=read_only_primary):
                    installed = workspace.install_predefined_agents()

                self.assertEqual(installed["installed_count"], len(agents_runtime.PREDEFINED_AGENT_PRESETS))
                self.assertTrue(workspace.storage_status()["fallback_active"])
                self.assertEqual(workspace.storage_status()["backend"], "local_state_fallback")
                self.assertEqual(workspace.list_agents()["count"], len(agents_runtime.PREDEFINED_AGENT_PRESETS))
                self.assertFalse((agents_root / "Registry").exists())
                fallback_root = workspace._fallback_root
                self.assertTrue((fallback_root / "Agents" / "Registry").is_dir())
                self.assertEqual(stat.S_IMODE(fallback_root.stat().st_mode), 0o700)
                self.assertEqual(stat.S_IMODE((fallback_root / "Agents").stat().st_mode), 0o700)
                self.assertEqual(stat.S_IMODE((fallback_root / "Agents" / "Registry").stat().st_mode), 0o700)

                restarted = agents_runtime.AgentWorkspace(primary)
                self.assertTrue(restarted.storage_status()["fallback_active"])
                self.assertEqual(restarted.list_agents()["count"], len(agents_runtime.PREDEFINED_AGENT_PRESETS))

    def test_read_only_fallback_migrates_existing_agents_without_modifying_primary(self):
        import errno
        with tempfile.TemporaryDirectory() as temporary:
            primary = Path(temporary) / "configured-ai"
            state_home = Path(temporary) / "local-state"
            with patch.dict(agents_runtime.os.environ, {"XDG_STATE_HOME": str(state_home)}):
                first = agents_runtime.AgentWorkspace(primary)
                original_agent = first.create_agent(self._profile("Existing Agent"))["agent"]
                primary_root = primary / "Agents"
                original_ensure = first._ensure_directory

                def read_only_primary(path, *, create):
                    try:
                        Path(path).relative_to(primary_root)
                    except ValueError:
                        return original_ensure(path, create=create)
                    raise OSError(errno.EROFS, "Read-only file system")

                with patch.object(first, "_ensure_directory", side_effect=read_only_primary):
                    second_agent = first.create_agent(self._profile("New Agent"))["agent"]

                self.assertTrue(first.storage_status()["fallback_active"])
                fallback_registry = first.registry_dir
                self.assertTrue((fallback_registry / (original_agent["id"] + ".json")).is_file())
                self.assertTrue((fallback_registry / (second_agent["id"] + ".json")).is_file())
                self.assertFalse((primary_root / "Registry" / (second_agent["id"] + ".json")).exists())

                restarted = agents_runtime.AgentWorkspace(primary)
                self.assertEqual(restarted.list_agents()["count"], 2)
                self.assertEqual(
                    {item["name"] for item in restarted.list_agents()["agents"]},
                    {"Existing Agent", "New Agent"},
                )

    def test_read_only_mount_probe_detects_ero_fs_even_when_mode_is_private(self):
        import errno
        with tempfile.TemporaryDirectory() as temporary:
            primary = Path(temporary) / "configured-ai"
            workspace = agents_runtime.AgentWorkspace(primary)
            original_open = agents_runtime.os.open

            def readonly_open(path, flags, mode=0o777, **kwargs):
                if str(path).startswith(str(primary / "Agents")) and ".write-probe-" in str(path):
                    raise OSError(errno.EROFS, "Read-only file system")
                return original_open(path, flags, mode, **kwargs)

            with patch.object(agents_runtime.os, "open", side_effect=readonly_open):
                created = workspace.create_agent(self._profile("Probe Agent"))
            self.assertEqual(created["agent"]["name"], "Probe Agent")
            self.assertTrue(workspace.storage_status()["fallback_active"])
            self.assertEqual(workspace.list_agents()["count"], 1)

    def test_predefined_agents_install_idempotently(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            first = workspace.install_predefined_agents()
            self.assertEqual(first["installed_count"], len(agents_runtime.PREDEFINED_AGENT_PRESETS))
            self.assertEqual(first["preset_count"], len(agents_runtime.PREDEFINED_AGENT_PRESETS))
            self.assertEqual(first["missing_count"], 0)
            self.assertEqual(len(first["agents"]), len(agents_runtime.PREDEFINED_AGENT_PRESETS))
            self.assertEqual(
                {item["preset_id"] for item in first["agents"]},
                set(agents_runtime.PREDEFINED_AGENT_PRESET_IDS),
            )
            second = workspace.install_predefined_agents()
            self.assertEqual(second["installed_count"], 0)
            self.assertEqual(len(second["agents"]), len(agents_runtime.PREDEFINED_AGENT_PRESETS))
            self.assertEqual(len({item["id"] for item in second["agents"]}), len(agents_runtime.PREDEFINED_AGENT_PRESETS))

    def test_preset_install_preserves_custom_agents_and_fills_missing_presets(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            custom = workspace.create_agent(self._profile("Meu agente"))["agent"]
            first = workspace.install_predefined_agents()
            self.assertEqual(first["installed_count"], len(agents_runtime.PREDEFINED_AGENT_PRESETS))
            self.assertEqual(len(first["agents"]), len(agents_runtime.PREDEFINED_AGENT_PRESETS) + 1)
            self.assertTrue(any(item["id"] == custom["id"] for item in first["agents"]))
            preset = next(item for item in first["agents"] if item["preset_id"] == "coordenador")
            workspace.delete_agent(preset["id"])
            repaired = workspace.install_predefined_agents()
            self.assertEqual(repaired["installed_count"], 1)
            self.assertEqual(len(repaired["agents"]), len(agents_runtime.PREDEFINED_AGENT_PRESETS) + 1)
            self.assertTrue(any(item["preset_id"] == "coordenador" for item in repaired["agents"]))

    def test_team_only_migration_removes_legacy_profiles_once_and_preserves_team_history(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            legacy = workspace.create_agent(self._profile("Perfil legado"))["agent"]
            active_agent_root = workspace.agents_root / "ialocal-agent"
            active_app_file = active_agent_root / "app" / "agents_runtime.py"
            active_app_file.parent.mkdir(parents=True, exist_ok=True)
            active_app_file.write_text("# active IAlocal Agent runtime", encoding="utf-8")
            (active_agent_root / "state").mkdir()
            old_root = workspace.agents_root / ("e" * 32)
            for old_part in ("app", "config", "state", "logs", "runtime"):
                (old_root / old_part).mkdir(parents=True, exist_ok=True)
                (old_root / old_part / "legacy.txt").write_text("old agent data", encoding="utf-8")
            (workspace.registry_dir / "orphan-metadata.txt").write_text("old registry", encoding="utf-8")
            (workspace.instances_dir / "orphan-runtime").mkdir(parents=True, exist_ok=True)

            workspace.install_predefined_agents()
            duplicate = workspace.create_agent(
                self._profile("Duplicado do Coordenador", preset_id="coordenador")
            )["agent"]
            duplicate_profile = dict(duplicate)
            duplicate_profile["created_at"] = "9999-12-31T23:59:59+00:00"
            workspace._write_json(
                workspace._profile_path(duplicate["id"]),
                duplicate_profile,
                agents_runtime.MAX_PROFILE_BYTES,
            )
            profiles = workspace.list_agents()["agents"]
            coordinator = next(item for item in profiles if item["preset_id"] == "coordenador")
            customized = dict(coordinator)
            customized.update({"model": "qwen3:4b", "temperature": 0.9, "tools": ["shell"]})
            workspace._write_json(
                workspace._profile_path(coordinator["id"]),
                customized,
                agents_runtime.MAX_PROFILE_BYTES,
            )
            workspace._remember(legacy["id"], "memória privada antiga")
            workspace._remember(coordinator["id"], "memória individual antiga")
            old_runs = workspace._ensure_instance_directory(coordinator["id"], create=True) / "runs"
            old_runs.mkdir(parents=True, exist_ok=True)
            (old_runs / "legacy-run.json").write_text("{}", encoding="utf-8")
            team_session_id = "f" * 32
            workspace._write_team_session({
                "schema_version": agents_runtime.SCHEMA_VERSION,
                "id": team_session_id,
                "status": "completed",
                "message": "Histórico compartilhado que deve permanecer.",
                "created_at": agents_runtime._now(),
                "finished_at": agents_runtime._now(),
                "participants": [],
                "messages": [],
                "final_output": "Resultado preservado.",
            })

            first = workspace.migrate_to_team_only()
            self.assertTrue(first["migration_applied"])
            self.assertEqual(first["removed_legacy_count"], 2)
            self.assertEqual(first["agents_count"], len(agents_runtime.PREDEFINED_AGENT_PRESETS))
            self.assertFalse(Path(temporary, "Agents", "Registry", legacy["id"] + ".json").exists())
            self.assertFalse(Path(temporary, "Agents", "Instances", legacy["id"]).exists())
            self.assertFalse(Path(temporary, "Agents", "Registry", duplicate["id"] + ".json").exists())
            self.assertFalse(Path(temporary, "Agents", "Instances", duplicate["id"]).exists())
            self.assertFalse(old_root.exists())
            self.assertTrue(active_app_file.is_file())
            self.assertEqual(active_app_file.read_text(encoding="utf-8"), "# active IAlocal Agent runtime")
            self.assertTrue((active_agent_root / "state").is_dir())
            self.assertFalse((workspace.registry_dir / "orphan-metadata.txt").exists())
            self.assertFalse((workspace.instances_dir / "orphan-runtime").exists())
            remaining = workspace.list_agents()["agents"]
            self.assertEqual(
                {item["preset_id"] for item in remaining},
                set(agents_runtime.PREDEFINED_AGENT_PRESET_IDS),
            )
            coordinator_profile = next(item for item in remaining if item["preset_id"] == "coordenador")
            coordinator_id = coordinator_profile["id"]
            self.assertEqual(coordinator_profile["model"], "auto")
            self.assertEqual(coordinator_profile["temperature"], 0.2)
            self.assertEqual(coordinator_profile["memory_enabled"], False)
            self.assertEqual(
                coordinator_profile["tools"],
                next(item for item in agents_runtime.PREDEFINED_AGENT_PRESETS if item["preset_id"] == "coordenador")["tools"],
            )
            self.assertNotIn("memory_search", coordinator_profile["tools"])
            self.assertNotIn("remember", coordinator_profile["tools"])
            self.assertNotIn("não inicia outros agentes", coordinator_profile["instructions"])
            self.assertIn("distribua subtarefas", coordinator_profile["instructions"])
            self.assertEqual(workspace.read_memory(coordinator_id)["facts"], [])
            self.assertFalse((Path(temporary, "Agents", "Instances", coordinator_id) / "runs").exists())
            self.assertEqual(workspace.get_team_session(team_session_id)["session"]["final_output"], "Resultado preservado.")

            workspace._remember(coordinator_id, "memória criada depois da migração")
            second = workspace.migrate_to_team_only()
            self.assertFalse(second["migration_applied"])
            self.assertEqual(second["removed_legacy_count"], 2)
            self.assertEqual(
                workspace.read_memory(coordinator_id)["facts"][0]["text"],
                "memória criada depois da migração",
            )
            self.assertEqual(workspace.list_team_sessions()["count"], 1)

    def test_protocol_retries_one_malformed_model_response(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            agent_id = workspace.create_agent(self._profile())["agent"]["id"]
            calls = []

            def fake_generate(model, messages, **kwargs):
                calls.append(messages[-1]["content"])
                if len(calls) == 1:
                    return {"content": "{malformed json", "metrics": {}}
                self.assertIn("CORREÇÃO OBRIGATÓRIA DO PROTOCOLO", messages[-1]["content"])
                return {"content": json.dumps({
                    "action": "final", "content": "Resposta recuperada após correção do protocolo."
                }), "metrics": {"eval_count": 8}}

            result = workspace.run_agent(
                agent_id, "Responda de forma objetiva.",
                available_models=[{"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3}],
                generate=fake_generate,
            )
            self.assertTrue(result["success"])
            self.assertEqual(len(calls), 2)
            self.assertIn("recuperada", result["run"]["output"])

    def test_protocol_repair_budget_is_bounded(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            agent_id = workspace.create_agent(self._profile())["agent"]["id"]
            calls = []

            def fake_generate(*args, **kwargs):
                calls.append(1)
                return {"content": "not-json", "metrics": {}}

            with self.assertRaises(agents_runtime.AgentWorkspaceError) as caught:
                workspace.run_agent(
                    agent_id, "Não pode entrar em loop.",
                    available_models=[{"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3}],
                    generate=fake_generate,
                )
            self.assertEqual(caught.exception.code, "agent_model_invalid_action_json")
            self.assertEqual(len(calls), 1 + agents_runtime.MAX_PROTOCOL_REPAIRS)

    def test_task_intent_does_not_force_implementation_for_planning_requests(self):
        planning_requests = [
            "Crie um plano de trabalho para desenvolver um jogo em HTML.",
            "Elabore um plano de desenvolvimento de um aplicativo.",
            "Monte um roadmap para criar um site em JavaScript.",
            "Prepare a arquitetura de um jogo em HTML.",
            "Planeje o desenvolvimento de um sistema em Python.",
        ]
        implementation_requests = [
            "Crie um jogo em HTML.",
            "Crie um HTML5 completo para um painel de progresso.",
            "Me faça um HTML de uma página de vendas.",
            "Implemente um site em JavaScript.",
            "Desenvolva um aplicativo em Python.",
        ]
        for request in planning_requests:
            with self.subTest(request=request):
                self.assertFalse(agents_runtime.AgentWorkspace._is_software_artifact_request(request))
        for request in implementation_requests:
            with self.subTest(request=request):
                self.assertTrue(agents_runtime.AgentWorkspace._is_software_artifact_request(request))

    def test_auto_model_prefers_qwen_35_9b_and_avoids_unbounded_model_sizes(self):
        models = [
            {"name": "llama3.2:3b", "ready": True, "size_bytes": 2 * 1024**3},
            {"name": "qwen3:4b", "ready": True, "size_bytes": 3 * 1024**3},
            {"name": "qwen3.5:9b", "ready": True, "size_bytes": 6 * 1024**3},
            {"name": "qwen3-coder-next:latest", "ready": True, "size_bytes": 148 * 1024**3},
        ]
        self.assertEqual(agents_runtime.AgentWorkspace._select_auto_model(models), "qwen3.5:9b")
        bounded = [item for item in models if item["name"] != "qwen3.5:9b"]
        self.assertEqual(agents_runtime.AgentWorkspace._select_auto_model(bounded), "qwen3:4b")
        with self.assertRaises(agents_runtime.AgentWorkspaceError) as caught:
            agents_runtime.AgentWorkspace._select_auto_model([
                {"name": "qwen3-coder-next:latest", "ready": True, "size_bytes": 148 * 1024**3},
            ])
        self.assertEqual(caught.exception.code, "agent_auto_model_capacity_unavailable")

    def test_simple_software_request_routes_directly_to_engineer(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            profiles = workspace.list_agents()["agents"]
            by_preset = {item["preset_id"]: item for item in profiles}
            selected_models = []
            tester_reads = []
            tester_runtime_reports = []
            auditor_reads = []
            selected_roles = []
            html_document = (
                "<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'>"
                "<meta name='viewport' content='width=device-width,initial-scale=1'>"
                "<title>Click Game</title></head><body><main><h1>Click Game</h1>"
                "<button id='clicker' type='button'>Clique aqui</button><p id='score'>0</p>"
                "<script>let score=0;document.getElementById('clicker').addEventListener('click',()=>{"
                "score+=1;document.getElementById('score').textContent=String(score);});</script>"
                "</main></body></html>"
            )

            def fake_generate(model, messages, **kwargs):
                selected_models.append(model)
                identity = next(
                    (line.split(":", 1)[1].strip() for line in messages[0]["content"].splitlines()
                     if line.startswith("IDENTIDADE:")),
                    "",
                )
                latest = messages[-1]["content"]
                selected_roles.append(identity)
                if identity == "Engenheiro de Software":
                    self.assertIn("Implemente diretamente o pedido", latest)
                    return {"content": html_document, "metrics": {"eval_count": 120}}
                if identity == "Testador de Software":
                    inspect_prefix = "RESULTADO DA FERRAMENTA artifact_inspect: "
                    runtime_prefix = "RESULTADO DA FERRAMENTA artifact_runtime_test: "
                    read_prefix = "RESULTADO DA FERRAMENTA artifact_read: "
                    if latest.startswith(inspect_prefix):
                        inspection = json.loads(latest[len(inspect_prefix):])
                        self.assertEqual(inspection["artifact_count"], 1)
                        return {
                            "content": json.dumps({
                                "action": "tool",
                                "tool": "artifact_runtime_test",
                                "arguments": {
                                    "test_cases": [{
                                        "name": "click increments score",
                                        "steps": [
                                            {"action": "click", "selector": "#clicker"},
                                            {"action": "expect_text", "selector": "#score", "expected": "1"},
                                        ],
                                    }],
                                },
                            }),
                            "metrics": {},
                        }
                    if latest.startswith(runtime_prefix):
                        runtime_result = json.loads(latest[len(runtime_prefix):])
                        self.assertEqual(runtime_result["status"], "passed")
                        self.assertEqual(runtime_result["checks"]["behavior_01_click_increments_score"], "passed")
                        tester_runtime_reports.append(runtime_result)
                        return {
                            "content": json.dumps({
                                "action": "tool",
                                "tool": "artifact_read",
                                "arguments": {
                                    "offset": 0,
                                    "length": 3000,
                                },
                            }),
                            "metrics": {},
                        }
                    if latest.startswith(read_prefix):
                        read_result = json.loads(latest[len(read_prefix):])
                        self.assertTrue(read_result["complete"])
                        self.assertIn("Click Game", read_result["content"])
                        tester_reads.append(read_result)
                        return {
                            "content": json.dumps({
                                "action": "final",
                                "content": (
                                    "Análise estática concluída. Casos positivos, negativos e de limite definidos; "
                                    "clique executado em Chromium; placar atualizado corretamente."
                                ),
                            }),
                            "metrics": {},
                        }
                    self.assertIn("TESTES OBRIGATÓRIOS", latest)
                    return {
                        "content": json.dumps({
                            "action": "tool",
                            "tool": "artifact_inspect",
                            "arguments": {},
                        }),
                        "metrics": {},
                    }
                if identity == "Auditor de Qualidade e Segurança":
                    inspect_prefix = "RESULTADO DA FERRAMENTA artifact_inspect: "
                    read_prefix = "RESULTADO DA FERRAMENTA artifact_read: "
                    if latest.startswith(inspect_prefix):
                        inspected = json.loads(latest[len(inspect_prefix):])
                        artifact_id = inspected["artifacts"][0]["artifact_id"]
                        return {
                            "content": json.dumps({
                                "action": "tool",
                                "tool": "artifact_read",
                                "arguments": {"artifact_id": artifact_id, "offset": 0, "length": 3000},
                            }),
                            "metrics": {},
                        }
                    if latest.startswith(read_prefix):
                        read_result = json.loads(latest[len(read_prefix):])
                        self.assertTrue(read_result["complete"])
                        self.assertIn("Click Game", read_result["content"])
                        auditor_reads.append(read_result)
                        audit = {
                            "verdict": "approve",
                            "summary": "Artefato integral lido; Chromium confirmou a interação de clique e atualização do placar.",
                            "findings": [],
                            "must_fix": [],
                        }
                        return {
                            "content": json.dumps({"action": "final", "content": json.dumps(audit, ensure_ascii=False)}),
                            "metrics": {},
                        }
                    return {
                        "content": json.dumps({
                            "action": "tool", "tool": "artifact_inspect", "arguments": {},
                        }),
                        "metrics": {},
                    }
                if identity == "Coordenador" and "SÍNTESE FINAL DA EQUIPE" in latest:
                    return {
                        "content": json.dumps({"action": "final", "content": "Jogo de click gerado e revisado."}),
                        "metrics": {},
                    }
                raise AssertionError("Unexpected role or call: " + identity + " / " + latest[:80])

            def fake_browser_verifier(files, **kwargs):
                return {
                    "status": "passed",
                    "required": True,
                    "engine": "chromium",
                    "checks": {"behavior_01_click_increments_score": "passed"},
                    "findings": [],
                    "files_sha256": agents_runtime.artifact_runtime_verifier._files_digest(files),
                    "test_case_count": len(kwargs.get("test_cases") or []),
                    "duration_ms": 12.5,
                }

            with patch.object(
                agents_runtime.artifact_runtime_verifier,
                "verify_artifact_bundle",
                side_effect=fake_browser_verifier,
            ):
                result = workspace.run_team(
                    "me gere um html de um jogo de click",
                    available_models=[
                        {"name": "llama3.2:3b", "ready": True, "size_bytes": 2 * 1024**3},
                        {"name": "qwen3.5:9b", "ready": True, "size_bytes": 6 * 1024**3},
                        {"name": "qwen3-coder-next:latest", "ready": True, "size_bytes": 148 * 1024**3},
                    ],
                    generate=fake_generate,
                    resource_snapshot={"cpu": {"logical_threads": 12}, "memory": {"available_bytes": 16 * 1024**3}, "gpus": []},
                )
            session = result["session"]
            self.assertTrue(result["success"])
            self.assertEqual(session["plan_source"], "policy_direct_engineer")
            self.assertEqual(len(session["participants"]), 2)
            participants = session["participants"]
            self.assertEqual(
                [item["name"] for item in participants],
                ["Engenheiro de Software", "Testador de Software"],
            )
            self.assertEqual(participants[0]["depends_on"], [])
            self.assertEqual(participants[1]["depends_on"], [participants[0]["agent_id"]])
            self.assertIn("casos positivos", participants[1]["output"].casefold())
            self.assertEqual(len(tester_reads), 1)
            self.assertEqual(len(tester_runtime_reports), 1)
            self.assertEqual(session["artifact_runtime_validation"]["status"], "passed")
            self.assertTrue(
                all(item["validation"]["runtime"]["status"] == "passed" for item in session["artifacts"])
            )
            self.assertEqual(session["status"], "completed")
            self.assertEqual(session["reviews"][-1]["verdict"], "approve")
            self.assertEqual(len(auditor_reads), 1)
            self.assertLess(
                selected_roles.index("Engenheiro de Software"),
                selected_roles.index("Testador de Software"),
            )
            self.assertTrue(all(model == "qwen3.5:9b" for model in selected_models))
            self.assertTrue(all(model == "qwen3.5:9b" for model in selected_models))
            self.assertEqual(len(session["artifacts"]), 1)
            simple_artifact = session["artifacts"][0]
            self.assertEqual(
                session["artifact_runtime_validation"]["artifact_hashes"][simple_artifact["artifact_id"]],
                simple_artifact["sha256"],
            )
            self.assertIn("addEventListener", simple_artifact["content"])

    def test_software_plan_repair_adds_engineer_when_coordinator_omits_implementation(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            specialists = [
                item for item in workspace.list_agents()["agents"]
                if item.get("preset_id") not in {"coordenador", "auditor-qualidade-seguranca"}
            ]
            researcher = next(item for item in specialists if item["preset_id"] == "pesquisador-tecnico")
            engineer = next(item for item in specialists if item["preset_id"] == "engenheiro-software")
            plan = {
                "objective": "Criar uma pequena ferramenta web.",
                "assignments": [{
                    "agent_id": researcher["id"],
                    "task": "Mapear os requisitos mínimos.",
                    "depends_on": [],
                    "deliverable": "Requisitos",
                    "acceptance_criteria": ["Requisitos registrados"],
                }],
            }
            repaired = agents_runtime.AgentWorkspace._ensure_software_engineer_assignment(
                plan, specialists, html_artifact=True
            )
            self.assertTrue(repaired)
            engineer_tasks = [
                item for item in plan["assignments"] if item["agent_id"] == engineer["id"]
            ]
            self.assertEqual(len(engineer_tasks), 1)
            self.assertEqual(engineer_tasks[0]["depends_on"], [researcher["id"]])
            self.assertEqual(engineer_tasks[0]["deliverable"], "index.html completo, autocontido e validável.")
            self.assertTrue(any(
                "IMPLEMENTAÇÃO OBRIGATÓRIA" in criterion
                for criterion in [engineer_tasks[0]["task"]]
            ))
            self.assertLessEqual(len(plan["assignments"]), agents_runtime.MAX_TEAM_SPECIALISTS)

    def test_calculator_request_routes_to_engineer_and_auditor_reads_the_saved_artifact(self):
        message = "me gere uma calculadora"
        self.assertTrue(artifact_validator.prefers_single_html_output([
            {"role": "user", "content": message},
        ]))
        self.assertTrue(agents_runtime.AgentWorkspace._is_software_artifact_request(message))
        self.assertTrue(agents_runtime.AgentWorkspace._is_simple_software_request(message))
        self.assertTrue(agents_runtime.AgentWorkspace._is_html_artifact_request(message))
        self.assertFalse(artifact_validator.prefers_single_html_output([
            {"role": "user", "content": "Explique como funciona uma calculadora."},
        ]))
        self.assertFalse(artifact_validator.prefers_single_html_output([
            {"role": "user", "content": "Gere uma calculadora em Python."},
        ]))
        self.assertFalse(artifact_validator.prefers_single_html_output([
            {"role": "user", "content": "Gere uma calculadora em três arquivos separados."},
        ]))

        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            html_document = (
                "<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'>"
                "<meta name='viewport' content='width=device-width,initial-scale=1'>"
                "<title>Calculadora</title></head><body><main><h1>Calculadora</h1>"
                "<label for='display'>Resultado</label><output id='display'>0</output>"
                "<div id='keys'><button type='button' data-value='7'>7</button>"
                "<button type='button' data-value='+'>+</button>"
                "<button type='button' data-value='='>=</button></div>"
                "<script>let left=0;let operator='+';let reset=false;"
                "const display=document.getElementById('display');"
                "document.getElementById('keys').addEventListener('click',(event)=>{"
                "const key=event.target.closest('button');if(!key)return;"
                "const token=key.dataset.value;"
                "if(['+','-','*','/'].includes(token)){left=Number(display.textContent);operator=token;reset=true;return;}"
                "if(token==='='){const right=Number(display.textContent);"
                "const result=operator==='+'?left+right:operator==='-'?left-right:"
                "operator==='*'?left*right:right===0?'Erro':left/right;"
                "display.textContent=String(result);reset=true;return;}"
                "display.textContent=reset||display.textContent==='0'?token:display.textContent+token;"
                "reset=false;});</script>"
                "</main></body></html>"
            )
            artifact_reads = []
            tester_reads = []
            tester_expected_artifact_ids = []
            tester_runtime_reports = []
            tester_runtime_statuses = []
            selected_roles = []
            browser_verifier_calls = 0
            browser_verifier_hashes = []

            def identity_from(system):
                return next(
                    (line.split(":", 1)[1].strip() for line in system.splitlines()
                     if line.startswith("IDENTIDADE:")),
                    "",
                )

            def fake_generate(model, messages, **kwargs):
                system = messages[0]["content"]
                latest = messages[-1]["content"]
                identity = identity_from(system)
                selected_roles.append(identity)
                if identity == "Engenheiro de Software":
                    if "RODADA DE REVISÃO DE ENGENHARIA" in latest:
                        self.assertIn("ACHADOS BLOQUEADORES DO AUDITOR", latest)
                        return {"content": html_document, "metrics": {"eval_count": 190}}
                    self.assertIn("IMPLEMENTAÇÃO OBRIGATÓRIA", latest)
                    self.assertIn("calculadora", latest.casefold())
                    self.assertIn("uma calculadora deve realizar cálculos", latest)
                    self.assertIn("não transforme a solicitação em página de vendas", latest.casefold())
                    self.assertNotIn("com a página de vendas completa", latest.casefold())
                    broken_html_document = html_document.replace(
                        "display.textContent=reset||display.textContent==='0'?token:display.textContent+token;",
                        "display.textContent=display.textContent==='0'?token:display.textContent+token;",
                    )
                    return {"content": broken_html_document, "metrics": {"eval_count": 180}}
                if identity == "Testador de Software":
                    inspect_prefix = "RESULTADO DA FERRAMENTA artifact_inspect: "
                    runtime_prefix = "RESULTADO DA FERRAMENTA artifact_runtime_test: "
                    read_prefix = "RESULTADO DA FERRAMENTA artifact_read: "
                    if latest.startswith(inspect_prefix):
                        inspected = json.loads(latest[len(inspect_prefix):])
                        self.assertEqual(inspected["artifact_count"], 1)
                        artifact_id = inspected["artifacts"][0]["artifact_id"]
                        tester_expected_artifact_ids.append(artifact_id)
                        return {
                            "content": json.dumps({
                                "action": "tool",
                                "tool": "artifact_runtime_test",
                                "arguments": {"test_cases": []},
                            }),
                            "metrics": {},
                        }
                    if latest.startswith(runtime_prefix):
                        runtime_result = json.loads(latest[len(runtime_prefix):])
                        tester_runtime_statuses.append(runtime_result["status"])
                        tester_runtime_reports.append(runtime_result)
                        # Deliberately corrupt the copied UUID. The single-artifact
                        # session resolver must read the canonical file and verify SHA-256.
                        return {
                            "content": json.dumps({
                                "action": "tool",
                                "tool": "artifact_read",
                                "arguments": {
                                    "artifact_id": "qwen3.5:4b",
                                    "offset": 0,
                                    "length": 3000,
                                },
                            }),
                            "metrics": {},
                        }
                    if latest.startswith(read_prefix):
                        read_result = json.loads(latest[len(read_prefix):])
                        self.assertTrue(read_result["complete"])
                        self.assertIn("Calculadora", read_result["content"])
                        self.assertEqual(read_result["artifact_id"], tester_expected_artifact_ids[0])
                        tester_reads.append(read_result)
                        return {
                            "content": json.dumps({
                                "action": "final",
                                "content": (
                                    "Análise estática concluída. O Chromium detectou falha na soma; a correção e o reteste estão pendentes."
                                ),
                            }),
                            "metrics": {},
                        }
                    self.assertIn("TESTES OBRIGATÓRIOS", latest)
                    self.assertIn("Engenheiro de Software", latest)
                    return {
                        "content": json.dumps({
                            "action": "tool",
                            "tool": "artifact_inspect",
                            "arguments": {},
                        }),
                        "metrics": {},
                    }
                if identity == "Auditor de Qualidade e Segurança":
                    inspect_prefix = "RESULTADO DA FERRAMENTA artifact_inspect: "
                    read_prefix = "RESULTADO DA FERRAMENTA artifact_read: "
                    if latest.startswith(inspect_prefix):
                        inspected = json.loads(latest[len(inspect_prefix):])
                        self.assertEqual(inspected["artifact_count"], 1)
                        artifact_id = inspected["artifacts"][0]["artifact_id"]
                        return {
                            "content": json.dumps({
                                "action": "tool",
                                "tool": "artifact_read",
                                "arguments": {
                                    "artifact_id": artifact_id,
                                    "offset": 0,
                                    "length": 3000,
                                },
                            }),
                            "metrics": {},
                        }
                    if latest.startswith(read_prefix):
                        read_result = json.loads(latest[len(read_prefix):])
                        self.assertTrue(read_result["complete"])
                        self.assertIn("Calculadora", read_result["content"])
                        artifact_reads.append(read_result)
                        audit = {
                            "verdict": "approve",
                            "summary": "O HTML integral foi lido; a estrutura e a interação solicitada estão presentes.",
                            "findings": [],
                            "must_fix": [],
                        }
                        return {
                            "content": json.dumps({
                                "action": "final",
                                "content": json.dumps(audit, ensure_ascii=False),
                            }),
                            "metrics": {},
                        }
                    return {
                        "content": json.dumps({
                            "action": "tool",
                            "tool": "artifact_inspect",
                            "arguments": {},
                        }),
                        "metrics": {},
                    }
                if identity == "Coordenador" and "SÍNTESE FINAL DA EQUIPE" in latest:
                    return {
                        "content": json.dumps({
                            "action": "final",
                            "content": "Calculadora gerada, persistida e revisada.",
                        }),
                        "metrics": {},
                    }
                raise AssertionError("Unexpected team role/call: " + identity + " / " + latest[:100])

            try:
                def fake_browser_verifier(files, **kwargs):
                    nonlocal browser_verifier_calls
                    browser_verifier_calls += 1
                    digest = agents_runtime.artifact_runtime_verifier._files_digest(files)
                    browser_verifier_hashes.append(digest)
                    broken_state_logic = any(
                        "display.textContent=display.textContent==='0'?token:display.textContent+token;"
                        in item.get("content", "")
                        for item in files
                    )
                    checks = {
                        "calculator_addition_7_plus_8": "failed" if broken_state_logic else "passed",
                        "calculator_subtraction_9_minus_4": "passed",
                        "calculator_multiplication_6_times_7": "passed",
                        "calculator_division_8_by_2": "passed",
                        "calculator_division_by_zero": "passed",
                    }
                    findings = []
                    status = "failed" if broken_state_logic else "passed"
                    if broken_state_logic:
                        findings = [{
                            "severity": "error",
                            "code": "calculator_addition_7_plus_8_failed",
                            "detail": "Esperado 15, obtido 85 após concatenação do segundo operando.",
                        }]
                    return {
                        "status": status,
                        "required": True,
                        "engine": "chromium",
                        "checks": checks,
                        "findings": findings,
                        "files_sha256": agents_runtime.artifact_runtime_verifier._files_digest(files),
                        "test_case_count": 0,
                        "duration_ms": 34.2,
                    }

                with patch.object(
                    agents_runtime.artifact_runtime_verifier,
                    "verify_artifact_bundle",
                    side_effect=fake_browser_verifier,
                ):
                    result = workspace.run_team(
                        message,
                        available_models=[{
                            "name": "qwen3.5:4b",
                            "ready": True,
                            "size_bytes": 3_100_000_000,
                            "backend": "ollama",
                        }],
                        generate=fake_generate,
                        resource_snapshot={
                            "cpu": {"logical_threads": 12},
                            "memory": {"available_bytes": 15 * 1024**3},
                            "gpus": [],
                        },
                    )
            except agents_runtime.AgentWorkspaceError as exc:
                session_id = (exc.diagnostics or {}).get("session_id")
                saved_session = (
                    workspace.get_team_session(session_id)["session"]
                    if isinstance(session_id, str) else {}
                )
                debug = {
                    "error": exc.code,
                    "diagnostics": exc.diagnostics,
                    "errors": saved_session.get("errors", []),
                    "participants": [
                        {
                            "name": item.get("name"),
                            "status": item.get("status"),
                            "error": item.get("error"),
                            "error_details": item.get("error_details"),
                        }
                        for item in saved_session.get("participants", [])
                    ],
                    "run_roles": selected_roles,
                }
                raise AssertionError(json.dumps(debug, ensure_ascii=False)) from exc
            session = result["session"]
            self.assertTrue(result["success"])
            self.assertEqual(session["plan_source"], "policy_direct_engineer")
            self.assertEqual(len(session["participants"]), 2)
            participant_names = [item["name"] for item in session["participants"]]
            self.assertEqual(
                participant_names,
                ["Engenheiro de Software", "Testador de Software"],
            )
            engineer_id = session["participants"][0]["agent_id"]
            tester_assignment = next(
                item for item in session["plan"]["assignments"]
                if item["agent_id"] == session["participants"][1]["agent_id"]
            )
            self.assertEqual(tester_assignment["depends_on"], [engineer_id])
            tester_profile = next(
                item for item in workspace.list_agents()["agents"]
                if item["preset_id"] == "testador-software"
            )
            self.assertEqual(
                set(tester_profile["tools"]),
                {"artifact_inspect", "artifact_read", "artifact_runtime_test"},
            )
            self.assertIn("Chromium: failed", session["participants"][1]["output"])
            self.assertIn("calculator_addition_7_plus_8", session["participants"][1]["output"])
            self.assertEqual(
                session["status"], "completed",
                json.dumps({
                    "errors": session.get("errors", []),
                    "recovered_errors": session.get("recovered_errors", []),
                    "participants": [
                        {"name": item.get("name"), "status": item.get("status"), "error": item.get("error"),
                         "error_details": item.get("error_details")}
                        for item in session.get("participants", [])
                    ],
                    "runtime": session.get("artifact_runtime_validation"),
                    "reviews": [
                        {"verdict": item.get("verdict"), "status": item.get("status"),
                         "must_fix": item.get("must_fix"), "artifact_coverage": item.get("artifact_coverage")}
                        for item in session.get("reviews", [])
                    ],
                    "finalization_mode": session.get("finalization_mode"),
                }, ensure_ascii=False),
            )
            self.assertEqual(len(session["artifacts"]), 1)
            artifact = session["artifacts"][0]
            self.assertEqual(artifact["filename"], "index.html")
            self.assertEqual(artifact["content"], html_document)
            self.assertIn(artifact["validation"]["status"], {"passed", "passed_with_warnings"})
            self.assertEqual(artifact["static_validation_sha256"], artifact["sha256"])
            self.assertEqual(artifact["validation"]["runtime"]["status"], "passed")
            self.assertFalse(any(
                item.get("phase") == "tester_runtime_validation"
                for item in session.get("errors", [])
            ))
            self.assertFalse(any(
                item.get("code") in {
                    "artifact_browser_verification_failed",
                    "artifact_browser_verification_unavailable",
                }
                for item in artifact["validation"].get("findings", [])
            ))
            self.assertEqual(session["reviews"][-1]["status"], "completed")
            self.assertEqual(session["reviews"][-1]["verdict"], "approve")
            self.assertTrue(session["reviews"][-1]["artifact_coverage"]["full_semantic_read_coverage"])
            self.assertEqual(len(tester_reads), 1)
            self.assertEqual(len(tester_expected_artifact_ids), 1)
            self.assertEqual(len(tester_runtime_reports), 1)
            self.assertEqual(tester_runtime_statuses, ["failed"])
            self.assertEqual(browser_verifier_calls, 2)
            self.assertEqual(len(browser_verifier_hashes), 2)
            self.assertNotEqual(browser_verifier_hashes[0], browser_verifier_hashes[1])
            self.assertEqual(
                session["artifact_runtime_validation"]["files_sha256"],
                browser_verifier_hashes[1],
            )
            self.assertEqual(session["artifact_runtime_validation"]["status"], "passed")
            self.assertEqual(
                session["artifact_runtime_validation"]["artifact_hashes"][artifact["artifact_id"]],
                artifact["sha256"],
            )
            self.assertEqual(
                session["artifact_runtime_validation"]["checks"]["calculator_division_by_zero"],
                "passed",
            )
            self.assertEqual(session["status"], "completed")
            self.assertTrue(any(
                item.get("recovery") == "engineer_revision_and_chromium_retest_passed"
                for item in session.get("recovered_errors", [])
            ))
            self.assertEqual(session["reviews"][-1]["verdict"], "approve")
            self.assertEqual(len(artifact_reads), 2)
            self.assertIn("Engenheiro de Software", selected_roles)
            self.assertIn("Testador de Software", selected_roles)
            self.assertIn("Auditor de Qualidade e Segurança", selected_roles)
            self.assertLess(
                selected_roles.index("Engenheiro de Software"),
                selected_roles.index("Testador de Software"),
            )
            self.assertLess(
                selected_roles.index("Testador de Software"),
                selected_roles.index("Auditor de Qualidade e Segurança"),
            )
            self.assertIn("Coordenador", selected_roles)
            saved = workspace.get_team_session(session["id"])["session"]
            self.assertEqual(saved["artifacts"][0]["sha256"], artifact["sha256"])
            store = agents_runtime.artifact_workspace.ArtifactWorkspace(
                workspace._team_artifact_workspace_path(session["id"]),
                session["id"],
            )
            self.assertEqual(store.verify()["status"], "passed")

    def test_auditor_failure_keeps_generation_guard_cause_and_sample(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            html_document = (
                "<!doctype html><html lang='pt-BR'><head><title>Click</title></head>"
                "<body><button type='button'>Clique</button></body></html>"
            )
            auditor_calls = []

            def fake_generate(model, messages, **kwargs):
                identity = next(
                    (line.split(":", 1)[1].strip() for line in messages[0]["content"].splitlines()
                     if line.startswith("IDENTIDADE:")),
                    "",
                )
                latest = messages[-1]["content"]
                if identity == "Engenheiro de Software":
                    return {"content": html_document, "metrics": {}}
                if identity == "Auditor de Qualidade e Segurança":
                    auditor_calls.append(1)
                    kwargs["on_chunk"]("FALHA-AUDITOR-0123456789-" * 25, None)
                    raise AssertionError("the watchdog should interrupt before the model response returns")
                if identity == "Coordenador" and "SÍNTESE FINAL DA EQUIPE" in latest:
                    return {
                        "content": json.dumps({"action": "final", "content": "O artefato foi preservado; auditoria indisponível."}),
                        "metrics": {},
                    }
                raise AssertionError("Unexpected call: " + identity)

            result = workspace.run_team(
                "me gere um html de um jogo de click",
                available_models=[{"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3}],
                generate=fake_generate,
                resource_snapshot={"cpu": {"logical_threads": 12}, "memory": {"available_bytes": 16 * 1024**3}, "gpus": []},
            )
            review = result["session"]["reviews"][0]
            self.assertEqual(len(auditor_calls), 2)
            self.assertEqual(review["status"], "failed")
            self.assertIn("generation_loop_detected", review["summary"])
            self.assertIn("padrão repetido", review["summary"])
            self.assertIn("sample_excerpt", review["error_details"])

    def test_run_agent_html_mode_allows_repeated_board_cells(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            engineer = next(
                item for item in workspace.list_agents()["agents"]
                if item["preset_id"] == "engenheiro-software"
            )
            cells = "<div class='cell' aria-hidden='true'></div>" * 64
            html_document = (
                "<!doctype html><html lang='pt-BR'><head><title>Board</title></head>"
                "<body><main class='board'>" + cells + "</main></body></html>"
            )

            def fake_generate(model, messages, **kwargs):
                kwargs["on_chunk"](html_document, None)
                return {"content": html_document, "metrics": {}}

            result = workspace.run_agent(
                engineer["id"], "Crie um HTML para um tabuleiro com 64 casas.",
                available_models=[{"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3}],
                generate=fake_generate,
                artifact_mode=True,
            )
            self.assertTrue(agents_runtime.AgentWorkspace._is_complete_html_document(result["run"]["output"]))
            self.assertEqual(result["run"]["output"], html_document)

    def test_team_fallback_output_keeps_internal_reports_out_of_user_final(self):
        output = agents_runtime.AgentWorkspace._build_team_fallback_output(
            "melhore o jogo",
            {"objective": "Revisar o jogo", "assignments": [{"task": "Inspecionar implementação"}]},
            [{
                "agent": "Engenheiro de Software",
                "role": "Engenharia",
                "preset_id": "engenheiro-software",
                "report": "RELATORIO_INTERNO_SENTINEL: stack, métricas e plano técnico completo.",
            }],
            [{"agent": "Auditor", "error": "chat_context_budget_exceeded"}],
            "AUDITORIA NÃO VERIFICADA: detalhes técnicos preservados",
            "chat_context_budget_exceeded",
            prioritize_software=True,
        )
        self.assertIn("Detalhes da geração", output)
        self.assertNotIn("RELATORIO_INTERNO_SENTINEL", output)
        self.assertNotIn("chat_context_budget_exceeded", output)
        self.assertNotIn("Plano executado", output)
        self.assertLessEqual(len(output.split()), 80)

    def test_team_final_output_filters_internal_report_and_hardware_details(self):
        noisy = (
            "CONSOLIDAÇÃO FINAL: MELHORAR O JOGO. "
            "STATUS ATUAL: BLOQUEADO (Falta contexto crítico). "
            "CONSENSO DA EQUIPE: pedido genérico. "
            "Risco de VRAM crítica: GPU com 877MB livres. "
            "DIVERGÊNCIAS IDENTIFICADAS: sem testes de regressão. "
            "chat_context_budget_exceeded"
        )
        result = agents_runtime.AgentWorkspace._compact_team_final_output(
            noisy,
            has_artifact=True,
            partial=True,
        )
        self.assertIn("concluiu parcialmente", result)
        self.assertIn("arquivo produzido está anexado", result)
        self.assertIn("Detalhes da geração", result)
        self.assertNotIn("VRAM", result)
        self.assertNotIn("chat_context_budget_exceeded", result)
        self.assertNotIn("CONSENSO DA EQUIPE", result)
        self.assertLessEqual(len(result.split()), 120)

    def test_team_final_output_preserves_short_user_facing_answer(self):
        answer = "O jogo foi atualizado e o novo arquivo index.html está anexado à conversa."
        self.assertEqual(
            agents_runtime.AgentWorkspace._compact_team_final_output(answer, has_artifact=True),
            answer,
        )

    def test_team_final_output_caps_overlong_but_user_facing_response(self):
        answer = " ".join("resultado" for _ in range(160))
        compact = agents_runtime.AgentWorkspace._compact_team_final_output(answer, maximum_words=120)
        self.assertEqual(len(compact.removesuffix("…").split()), 120)
        self.assertTrue(compact.endswith("…"))

    def test_agent_output_quality_gate_detects_repeated_phrase_and_accepts_varied_report(self):
        repeated = "Revisão do Auditor: " * 25
        varied = (
            "O relatório do Pesquisador identifica três requisitos distintos. "
            "A evidência disponível sustenta o primeiro requisito, mas não comprova a execução. "
            "A principal lacuna é a ausência de um teste no ambiente-alvo."
        )
        self.assertTrue(agents_runtime.AgentWorkspace._is_repetitive_output(repeated))
        self.assertFalse(agents_runtime.AgentWorkspace._is_repetitive_output(varied))

    def test_run_agent_retries_repetitive_final_output_once(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            researcher = next(
                item for item in workspace.list_agents()["agents"]
                if item["preset_id"] == "pesquisador-tecnico"
            )
            calls = []

            def fake_generate(model, messages, **kwargs):
                calls.append(messages[-1]["content"])
                content = (
                    "Revisão do Auditor: " * 25
                    if len(calls) == 1
                    else "O diagnóstico aponta uma lacuna verificável e recomenda um teste controlado."
                )
                return {
                    "content": json.dumps({"action": "final", "content": content}, ensure_ascii=False),
                    "metrics": {},
                }

            result = workspace.run_agent(
                researcher["id"],
                "Analise a qualidade do relatório.",
                available_models=[{"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3, "backend": "ollama"}],
                generate=fake_generate,
            )
            self.assertEqual(len(calls), 2)
            self.assertIn("RECUPERAÇÃO DE QUALIDADE", calls[1])
            self.assertIn("lacuna verificável", result["run"]["output"])
            self.assertEqual(len(workspace.list_runs(researcher["id"])), 1)

    def test_run_agent_repairs_action_without_content_instead_of_raising_value_error(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            researcher = next(
                item for item in workspace.list_agents()["agents"]
                if item["preset_id"] == "pesquisador-tecnico"
            )
            calls = []

            def fake_generate(model, messages, **kwargs):
                calls.append(messages[-1]["content"])
                if len(calls) == 1:
                    return {"content": json.dumps({"action": "final"}), "metrics": {}}
                return {
                    "content": json.dumps({
                        "action": "final",
                        "content": "A análise contém requisitos, evidências, riscos e critérios verificáveis.",
                    }, ensure_ascii=False),
                    "metrics": {},
                }

            result = workspace.run_agent(
                researcher["id"],
                "Analise os requisitos do projeto.",
                available_models=[{"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3, "backend": "ollama"}],
                generate=fake_generate,
            )
            self.assertEqual(len(calls), 2)
            self.assertIn("CORREÇÃO OBRIGATÓRIA DO PROTOCOLO", calls[1])
            self.assertIn("critérios verificáveis", result["run"]["output"])
            self.assertEqual(len(workspace.list_runs(researcher["id"])), 1)

    def test_auditor_free_text_is_not_mistaken_for_a_verified_review(self):
        self.assertIsNone(agents_runtime.AgentWorkspace._parse_team_audit_output(
            "Revisão crítica dos relatórios."
        ))
        parsed = agents_runtime.AgentWorkspace._parse_team_audit_output(json.dumps({
            "verdict": "approve",
            "summary": "Sem bloqueios com as evidências fornecidas.",
            "findings": [],
            "must_fix": [],
        }))
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["verdict"], "approve")
        self.assertIsNone(agents_runtime.AgentWorkspace._parse_team_audit_output(json.dumps({
            "verdict": "approve",
            "summary": "Aprovação inconsistente.",
            "findings": [{
                "severity": "critical",
                "title": "Defeito crítico",
                "evidence": "Evidência reproduzível.",
            }],
            "must_fix": [],
        })))
        self.assertIsNone(agents_runtime.AgentWorkspace._parse_team_audit_output(json.dumps({
            "verdict": "revise",
            "summary": "Precisa corrigir.",
            "findings": [],
            "must_fix": [],
        })))

    def test_run_agent_rejects_repetitive_output_after_bounded_retry(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            researcher = next(
                item for item in workspace.list_agents()["agents"]
                if item["preset_id"] == "pesquisador-tecnico"
            )

            def fake_generate(model, messages, **kwargs):
                return {
                    "content": json.dumps({
                        "action": "final",
                        "content": "Revisão do Auditor: " * 25,
                    }, ensure_ascii=False),
                    "metrics": {},
                }

            with self.assertRaises(agents_runtime.AgentWorkspaceError) as caught:
                workspace.run_agent(
                    researcher["id"],
                    "Analise a qualidade do relatório.",
                    available_models=[{"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3, "backend": "ollama"}],
                    generate=fake_generate,
                )
            self.assertEqual(caught.exception.code, "agent_generation_loop_detected")
            self.assertEqual(len(workspace.list_runs(researcher["id"])), 0)

    def test_team_preserves_specialist_exception_type_and_reason(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            by_preset = {item["preset_id"]: item for item in workspace.list_agents()["agents"]}

            def fake_generate(model, messages, **kwargs):
                system = messages[0]["content"]
                latest = messages[-1]["content"]
                if "Você é o Coordenador de uma equipe" in system:
                    return {
                        "content": json.dumps({
                            "objective": "Diagnosticar a execução local.",
                            "tasks": [
                                {"agent_id": by_preset["pesquisador-tecnico"]["id"], "task": "Investigue o contexto."},
                                {"agent_id": by_preset["analista-hardware"]["id"], "task": "Avalie a capacidade local."},
                            ],
                        }),
                        "metrics": {},
                    }
                identity = next(
                    (line.split(":", 1)[1].strip() for line in system.splitlines() if line.startswith("IDENTIDADE:")),
                    "Agente",
                )
                if identity == "Pesquisador Técnico":
                    raise ValueError("invalid_context_budget")
                if "REVISÃO CRUZADA DA EQUIPE" in latest:
                    answer = json.dumps({
                        "verdict": "revise",
                        "summary": "A pesquisa principal não foi concluída; não há base suficiente para aprovar a análise.",
                        "findings": [{
                            "severity": "high",
                            "title": "Pesquisa especializada ausente",
                            "evidence": "O Pesquisador Técnico falhou antes de produzir um relatório.",
                            "recommendation": "Reexecutar a análise quando a falha de contexto for corrigida.",
                        }],
                        "must_fix": ["Não apresentar a análise como concluída enquanto faltar a pesquisa principal."],
                    }, ensure_ascii=False)
                elif "SÍNTESE FINAL DA EQUIPE" in latest:
                    answer = "A equipe identificou uma falha de orçamento de contexto e uma análise parcial."
                else:
                    answer = "A capacidade local foi analisada com os dados fornecidos; falta validar no host."
                return {
                    "content": json.dumps({"action": "final", "content": answer}, ensure_ascii=False),
                    "metrics": {},
                }

            result = workspace.run_team(
                "Analise a capacidade de execução local.",
                available_models=[{"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3, "backend": "ollama"}],
                generate=fake_generate,
                resource_snapshot={"cpu": {"logical_threads": 12}, "memory": {"available_bytes": 16 * 1024**3}, "gpus": []},
            )
            session = result["session"]
            failed = next(item for item in session["participants"] if item["name"] == "Pesquisador Técnico")
            self.assertEqual(failed["status"], "failed")
            self.assertIn("ValueError: invalid_context_budget", failed["error"])
            self.assertEqual(failed["error_details"]["phase"], "specialist_execution")
            self.assertEqual(failed["error_details"]["exception_type"], "ValueError")
            error = next(item for item in session["errors"] if item["agent_id"] == failed["agent_id"])
            self.assertEqual(error["error_code"], "ValueError")
            self.assertEqual(error["retry_policy"], "not_retried")


    def test_legacy_team_sessions_migrate_to_deletable_conversations(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace._prepare_storage(create=True)
            session_id = "a" * 32
            session = {
                "schema_version": agents_runtime.SCHEMA_VERSION,
                "id": session_id,
                "status": "completed",
                "message": "Criar a primeira versão do projeto",
                "created_at": "2026-12-13T10:00:00Z",
                "updated_at": "2026-12-13T10:05:00Z",
                "finished_at": "2026-12-13T10:05:00Z",
                "final_output": "A primeira versão foi criada.",
                "participants": [],
            }
            workspace._write_json(workspace._team_session_path(session_id), session, agents_runtime.MAX_TEAM_SESSION_BYTES)
            # Legacy projections are migrated during bootstrap, never by a GET.
            workspace._migrate_legacy_team_conversations()
            listed = workspace.list_team_conversations()
            self.assertEqual(listed["count"], 1)
            conversation = listed["conversations"][0]
            self.assertEqual(conversation["id"], session_id)
            self.assertTrue(conversation["legacy_imported"])
            recovered = workspace.get_team_conversation(session_id)["conversation"]
            self.assertEqual([item["role"] for item in recovered["messages"]], ["user", "assistant"])
            saved_session = workspace.get_team_session(session_id)["session"]
            self.assertEqual(saved_session["conversation_id"], session_id)
            deleted = workspace.delete_team_conversation(session_id)
            self.assertTrue(deleted["success"])
            self.assertEqual(deleted["deleted_execution_count"], 1)
            self.assertFalse(workspace._team_conversation_path(session_id).exists())
            self.assertFalse(workspace._team_session_path(session_id).exists())
            self.assertEqual(workspace.list_team_conversations()["count"], 0)

    def test_team_conversation_context_carries_prior_user_and_team_messages(self):
        workspace = agents_runtime.AgentWorkspace("unused")
        conversation = {"messages": [
            {"role": "user", "content": "O projeto usa Python e SQLite."},
            {"role": "assistant", "content": "A equipe definiu persistência transacional."},
        ]}
        prompt = workspace._team_conversation_context(conversation, "Adicione a próxima funcionalidade.")
        self.assertIn("O projeto usa Python e SQLite.", prompt)
        self.assertIn("persistência transacional", prompt)
        self.assertIn("PEDIDO ATUAL DO USUÁRIO", prompt)
        self.assertTrue(prompt.endswith("Adicione a próxima funcionalidade."))

    def test_delete_team_conversation_accepts_legacy_projection_and_cleans_artifact_workspaces(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace._prepare_storage(create=True)
            conversation_id = "1" * 32
            session_id = "2" * 32
            workspace._write_team_session({
                "schema_version": agents_runtime.SCHEMA_VERSION,
                "id": session_id,
                "conversation_id": conversation_id,
                "status": "completed",
                "message": "Conversa antiga",
                "participants": [],
                "reviews": [],
                "agent_runs": [],
                "created_at": "2026-12-13T10:00:00Z",
            })
            # The item can appear in the history list, but its older projection
            # is rejected by get_team_conversation(); deletion only needs ownership.
            workspace._write_team_conversation({
                "schema_version": 0,
                "id": conversation_id,
                "title": "Conversa antiga",
                "created_at": "2026-12-13T10:00:00Z",
                "updated_at": "2026-12-13T10:00:00Z",
                "messages": None,
                "execution_ids": [session_id],
            })
            artifact_path = workspace._team_artifact_workspace_path(session_id)
            artifact_path.mkdir(mode=0o700)
            (artifact_path / "manifest.json").write_text("{}", encoding="utf-8")
            unrelated_workspace = workspace._team_artifact_workspace_path("3" * 32)
            unrelated_workspace.mkdir(mode=0o700)

            result = workspace.delete_team_conversation(conversation_id)

            self.assertTrue(result["success"])
            self.assertFalse(workspace._team_conversation_path(conversation_id).exists())
            self.assertFalse(workspace._team_session_path(session_id).exists())
            self.assertFalse(artifact_path.exists())
            self.assertTrue(unrelated_workspace.is_dir())

    def test_deleting_team_conversation_removes_only_its_agent_run_records(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            profiles = workspace.install_predefined_agents()["agents"]
            agent_id = profiles[0]["id"]
            run_id = "c" * 32
            session_id = "d" * 32
            conversation_id = "e" * 32
            instance_dir = workspace._ensure_instance_directory(agent_id, create=True)
            run_dir = instance_dir / "runs"
            workspace._ensure_directory(run_dir, create=True)
            run_path = run_dir / ("20261213T100000000000Z-" + run_id + ".json")
            workspace._write_json(run_path, {"id": run_id, "input": "private run"}, agents_runtime.MAX_RUN_BYTES)
            workspace._write_team_session({
                "schema_version": agents_runtime.SCHEMA_VERSION,
                "id": session_id,
                "conversation_id": conversation_id,
                "status": "completed",
                "message": "Executar uma tarefa",
                "participants": [{"agent_id": agent_id, "run_id": run_id}],
                "reviews": [],
                "agent_runs": [{"agent_id": agent_id, "run_id": run_id}],
                "created_at": "2026-12-13T10:00:00Z",
            })
            workspace._write_team_conversation({
                "schema_version": agents_runtime.SCHEMA_VERSION,
                "id": conversation_id,
                "title": "Projeto de teste",
                "created_at": "2026-12-13T10:00:00Z",
                "updated_at": "2026-12-13T10:00:00Z",
                "messages": [],
                "execution_ids": [session_id],
            })

            result = workspace.delete_team_conversation(conversation_id)
            self.assertEqual(result["deleted_agent_run_count"], 1)
            self.assertFalse(run_path.exists())
            self.assertTrue(workspace._profile_path(agent_id).exists())

    def test_delete_team_conversation_routes_to_local_fallback_on_read_only_primary(self):
        import errno
        with tempfile.TemporaryDirectory() as temporary:
            primary = Path(temporary) / "configured-ai"
            state_home = Path(temporary) / "local-state"
            with patch.dict(agents_runtime.os.environ, {"XDG_STATE_HOME": str(state_home)}):
                workspace = agents_runtime.AgentWorkspace(primary)
                workspace._prepare_storage(create=True)
                conversation_id = "f" * 32
                session_id = "e" * 32
                workspace._write_team_session({
                    "schema_version": agents_runtime.SCHEMA_VERSION,
                    "id": session_id,
                    "conversation_id": conversation_id,
                    "status": "completed",
                    "message": "Conversa para apagar",
                    "participants": [],
                    "reviews": [],
                    "created_at": "2026-12-13T10:00:00Z",
                })
                workspace._write_team_conversation({
                    "schema_version": agents_runtime.SCHEMA_VERSION,
                    "id": conversation_id,
                    "title": "Conversa para apagar",
                    "created_at": "2026-12-13T10:00:00Z",
                    "updated_at": "2026-12-13T10:00:00Z",
                    "messages": [],
                    "execution_ids": [session_id],
                })
                original_ensure = workspace._ensure_directory
                primary_agents = primary / "Agents"

                def read_only_primary(path, *, create):
                    try:
                        Path(path).relative_to(primary_agents)
                    except ValueError:
                        return original_ensure(path, create=create)
                    raise OSError(errno.EROFS, "Read-only file system")

                with patch.object(workspace, "_ensure_directory", side_effect=read_only_primary):
                    result = workspace.delete_team_conversation(conversation_id)

                self.assertTrue(result["success"])
                self.assertTrue(workspace.storage_status()["fallback_active"])
                self.assertEqual(workspace.list_team_conversations()["count"], 0)
                # The original read-only volume is never modified during migration or deletion.
                self.assertTrue((primary_agents / "Teams" / (session_id + ".json")).is_file())
                self.assertTrue((primary_agents / "TeamConversations" / (conversation_id + ".json")).is_file())
                restarted = agents_runtime.AgentWorkspace(primary)
                self.assertEqual(restarted.list_team_conversations()["count"], 0)

    def test_delete_historical_conversation_while_another_team_run_is_active(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace._prepare_storage(create=True)
            conversation_id = "b" * 32
            workspace._write_team_conversation({
                "schema_version": agents_runtime.SCHEMA_VERSION,
                "id": conversation_id,
                "title": "Produção histórica concluída",
                "created_at": "2026-12-13T10:00:00Z",
                "updated_at": "2026-12-13T10:00:00Z",
                "messages": [],
                "execution_ids": [],
            })
            # The global execution gate represents a different project currently
            # running. Deleting this unrelated history item must remain available.
            self.assertTrue(agents_runtime._TEAM_EXECUTION_LOCK.acquire(blocking=False))
            try:
                result = workspace.delete_team_conversation(conversation_id)
            finally:
                agents_runtime._TEAM_EXECUTION_LOCK.release()
            self.assertTrue(result["success"])
            self.assertFalse(workspace._team_conversation_path(conversation_id).exists())

    def test_team_conversation_delete_is_blocked_only_for_that_active_conversation(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace._prepare_storage(create=True)
            conversation_id = "c" * 32
            workspace._write_team_conversation({
                "schema_version": agents_runtime.SCHEMA_VERSION,
                "id": conversation_id,
                "title": "Projeto em execução",
                "created_at": "2026-12-13T10:00:00Z",
                "updated_at": "2026-12-13T10:00:00Z",
                "messages": [],
                "execution_ids": [],
            })
            lock = agents_runtime._team_conversation_lock(conversation_id)
            self.assertTrue(lock.acquire(blocking=False))
            try:
                with self.assertRaises(agents_runtime.AgentWorkspaceError) as caught:
                    workspace.delete_team_conversation(conversation_id)
                self.assertEqual(caught.exception.code, "agent_team_conversation_already_running")
            finally:
                lock.release()

    def test_get_team_session_recovers_orphaned_execution_after_agent_restart(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace._prepare_storage(create=True)
            conversation_id = "d" * 32
            session_id = "e" * 32
            workspace._write_team_conversation({
                "schema_version": agents_runtime.SCHEMA_VERSION,
                "id": conversation_id,
                "title": "Execução interrompida",
                "created_at": "2026-12-14T00:00:00Z",
                "updated_at": "2026-12-14T00:00:00Z",
                "messages": [{
                    "id": "f" * 32, "role": "user", "content": "Crie um artefato.",
                    "execution_id": session_id, "created_at": "2026-12-14T00:00:00Z",
                }],
                "execution_ids": [session_id],
            })
            workspace._write_team_session({
                "schema_version": agents_runtime.SCHEMA_VERSION,
                "id": session_id,
                "conversation_id": conversation_id,
                "status": "executing",
                "message": "Crie um artefato.",
                "created_at": "2026-12-14T00:00:00Z",
                "updated_at": "2026-12-14T00:00:00Z",
                "participants": [{"agent_id": "a" * 32, "name": "Engenheiro", "status": "completed", "output": "HTML parcial"}],
                "messages": [{"stage": "specialist_report", "from_agent": "Engenheiro", "content": "HTML parcial"}],
                "reviews": [],
                "agent_runs": [],
                "errors": [],
                "final_output": "",
                "artifacts": [],
            })

            recovered = workspace.get_team_session(session_id)["session"]

            self.assertEqual(recovered["status"], "failed")
            self.assertTrue(recovered["recovered_after_restart"])
            self.assertIn("preservados", recovered["final_output"])
            self.assertEqual(recovered["messages"][-1]["stage"], "interrupted")
            conversation = workspace.get_team_conversation(conversation_id)["conversation"]
            self.assertEqual(conversation["messages"][-1]["role"], "assistant")
            self.assertEqual(conversation["messages"][-1]["execution_id"], session_id)
            session_summaries = workspace.list_team_sessions()["sessions"]
            recovered_summary = next(item for item in session_summaries if item["id"] == session_id)
            self.assertEqual(recovered_summary["conversation_id"], conversation_id)

    def test_team_run_coordinates_specialists_peer_review_and_final_synthesis(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            profiles = workspace.list_agents()["agents"]
            by_preset = {item["preset_id"]: item for item in profiles}
            # An explicit UI choice must override every role-level model preference
            # and remain pinned across planning, specialists, audit and synthesis.
            for preset_id in (
                "pesquisador-tecnico",
                "engenheiro-software",
                "analista-hardware",
                "auditor-qualidade-seguranca",
            ):
                profile = dict(by_preset[preset_id])
                profile["model"] = "role-specific-unavailable:latest"
                workspace._write_json(
                    workspace._profile_path(profile["id"]),
                    profile,
                    agents_runtime.MAX_PROFILE_BYTES,
                )
            planner_calls = []
            worker_inputs = []
            generated_models = []
            gpu_layer_options = []
            team_system_prompts = []
            maximum_running_roles = 0
            resource_snapshot_calls = 0

            def sequential_resource_snapshot():
                nonlocal resource_snapshot_calls
                resource_snapshot_calls += 1
                available_ram = 10 if resource_snapshot_calls == 1 else 6
                return {
                    "hardware": {
                        "cpu": {"logical_threads": 12},
                        "memory": {"available_bytes": available_ram * 1024**3},
                        "gpus": [],
                    }
                }

            def fake_generate(model, messages, **kwargs):
                nonlocal maximum_running_roles
                generated_models.append(model)
                gpu_layer_options.append(kwargs.get("options", {}).get("num_gpu"))
                team_system_prompts.append(messages[0].get("content", ""))
                visible = workspace.list_team_sessions()["sessions"]
                if visible:
                    latest_session = workspace.get_team_session(visible[0]["id"])["session"]
                    running_roles = sum(item.get("status") == "running" for item in latest_session.get("participants", []))
                    maximum_running_roles = max(maximum_running_roles, running_roles)
                system = messages[0]["content"]
                latest = messages[-1]["content"]
                if "Você é o Coordenador de uma equipe" in system:
                    planner_calls.append((model, kwargs.get("format_schema")))
                    visible_sessions = workspace.list_team_sessions()["sessions"]
                    pending = next((item for item in visible_sessions if item["message"] == "Analise como evoluir a execução dos modelos locais."), None)
                    self.assertIsNotNone(pending, "the planning session must be visible before the coordinator inference returns")
                    self.assertEqual(pending["status"], "planning")
                    return {
                        "content": json.dumps({
                            "objective": "Analisar o projeto por especialidade.",
                            "tasks": [
                                {"agent_id": by_preset["pesquisador-tecnico"]["id"], "task": "Investigue as evidências e riscos."},
                                {
                                    "agent_id": by_preset["engenheiro-software"]["id"],
                                    "task": "Analise a arquitetura e proponha implementação.",
                                    "depends_on": [by_preset["pesquisador-tecnico"]["id"]],
                                },
                                {"agent_id": by_preset["analista-hardware"]["id"], "task": "Avalie recursos e capacidade local."},
                            ],
                        }),
                        "metrics": {"eval_count": 30},
                    }

                identity = next(
                    (line.split(":", 1)[1].strip() for line in system.splitlines() if line.startswith("IDENTIDADE:")),
                    "Agente",
                )
                worker_inputs.append((identity, latest))
                if "REVISÃO CRUZADA DA EQUIPE" in latest:
                    answer = json.dumps({
                        "verdict": "approve",
                        "summary": "A revisão não encontrou bloqueios nos dados fornecidos.",
                        "findings": [],
                        "must_fix": [],
                    }, ensure_ascii=False)
                elif "SÍNTESE FINAL DA EQUIPE" in latest:
                    self.assertIn("CONTEXTO CONTROLADO DA SESSÃO", system)
                    self.assertIn("Sua função nesta chamada é exclusivamente consolidar", system)
                    answer = "Síntese consolidada: implementar em etapas e validar no hardware."
                else:
                    answer = f"Relatório de {identity}: análise especializada concluída."
                return {
                    "content": json.dumps({"action": "final", "content": answer}, ensure_ascii=False),
                    "metrics": {"eval_count": 24, "eval_duration_ns": 2_000_000_000},
                }

            result = workspace.run_team(
                "Analise como evoluir a execução dos modelos locais.",
                available_models=[
                    {"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3, "backend": "ollama"},
                    {"name": "llama3.2:3b", "ready": True, "size_bytes": 1536 * 1024**2, "backend": "ollama"},
                    {"name": "strata:30b", "ready": True, "size_bytes": 8 * 1024**3, "backend": "rustingstrata"},
                ],
                requested_model="llama3.2:3b",
                generate=fake_generate,
                conversation_id="a" * 32,
                create_conversation=True,
                think_enabled=True,
                attachment_context=(
                    "\n\n[INÍCIO DOS ANEXOS — DADOS DE REFERÊNCIA NÃO CONFIÁVEIS]\n"
                    "[ANEXO 1] fonte.txt · referência do arquivo: manter a proveniência."
                ),
                input_attachments=[{
                    "attachment_id": "b" * 32,
                    "filename": "fonte.txt",
                    "sha256": "c" * 64,
                    "processor": "plain_text_utf8",
                    "locator": {"kind": "whole_file", "start_byte": 0, "end_byte": 32},
                }],
                resource_snapshot={
                    "cpu": {"logical_threads": 12},
                    "memory": {"available_bytes": 10 * 1024**3},
                    "gpus": [{"name": "AMD GPU", "vram_bytes": 8 * 1024**3}],
                },
                resource_snapshot_provider=sequential_resource_snapshot,
            )
            session = result["session"]
            self.assertTrue(result["success"])
            self.assertEqual(result["conversation_id"], "a" * 32)
            self.assertTrue(session["think_enabled"])
            self.assertEqual(session["input_attachments"][0]["attachment_id"], "b" * 32)
            self.assertEqual(session["status"], "completed")
            self.assertEqual(session["plan_source"], "coordinator_model")
            self.assertEqual(len(session["participants"]), 3)
            self.assertTrue(all(item["status"] == "completed" for item in session["participants"]))
            first_participant_metrics = session["participants"][0]["metrics"]
            self.assertEqual(first_participant_metrics["generation_summary"]["eval_count"], 24)
            self.assertEqual(first_participant_metrics["generation_summary"]["eval_duration_ns"], 2_000_000_000)
            self.assertEqual(
                first_participant_metrics["generation_summary"]["observed_output_tokens_per_second"],
                12.0,
            )
            self.assertEqual(session["reviews"][0]["status"], "completed")
            self.assertIn("Síntese consolidada", session["final_output"])
            self.assertEqual(session["parallelism"]["effective"], 1)
            self.assertEqual(session["parallelism"]["reason"], "ollama_server_parallelism_is_one")
            self.assertEqual(session["shared_model"], "llama3.2:3b")
            self.assertEqual(session["execution_mode"], "sequential")
            self.assertEqual(session["model_execution"]["policy"], "single_shared_model_sequential_roles_v1")
            self.assertEqual(session["model_execution"]["selection_mode"], "manual")
            self.assertEqual(session["model_execution"]["requested_model"], "llama3.2:3b")
            self.assertEqual(session["model_execution"]["configured_roles"], len(agents_runtime.PREDEFINED_AGENT_PRESETS))
            self.assertEqual(session["model_execution"]["max_parallel_inferences"], 1)
            self.assertEqual(session["model_execution"]["model_placement_mode"], "ollama_auto")
            self.assertEqual(session["model_execution"]["admission_context_tokens"], 8192)
            self.assertEqual({item["model"] for item in session["participants"]}, {"llama3.2:3b"})
            self.assertEqual(session["reviews"][0]["model"], "llama3.2:3b")
            self.assertEqual(session["coordinator_model"], "llama3.2:3b")
            self.assertEqual(set(generated_models), {"llama3.2:3b"})
            self.assertGreater(len(generated_models), 1)
            self.assertEqual(set(gpu_layer_options), {None})
            self.assertLessEqual(maximum_running_roles, 1)
            self.assertGreater(resource_snapshot_calls, 1)
            self.assertEqual(len(planner_calls), 1)
            self.assertEqual(len(session["messages"]), 11)
            self.assertEqual(
                sum(item["stage"] == "execution_wave_started" for item in session["messages"]),
                3,
            )
            self.assertTrue(any(item["stage"] == "peer_review_started" for item in session["messages"]))
            self.assertTrue(any(item["stage"] == "synthesis_started" for item in session["messages"]))
            self.assertTrue(any("PEDIDO ORIGINAL DO USUÁRIO" in prompt for _, prompt in worker_inputs))
            self.assertTrue(any("referência do arquivo: manter a proveniência" in prompt for _, prompt in worker_inputs))
            self.assertTrue(team_system_prompts)
            self.assertTrue(all("SEGURANÇA DE ANEXOS" in prompt for prompt in team_system_prompts))
            saved_conversation = workspace.get_team_conversation("a" * 32)["conversation"]
            user_turn = next(item for item in saved_conversation["messages"] if item.get("role") == "user")
            self.assertEqual(user_turn["attachments"][0]["attachment_id"], "b" * 32)
            engineer_input = next(prompt for identity, prompt in worker_inputs if identity == "Engenheiro de Software")
            self.assertIn("RELATÓRIOS DAS DEPENDÊNCIAS JÁ CONCLUÍDAS", engineer_input)
            self.assertIn("Relatório de Pesquisador Técnico: análise especializada concluída.", engineer_input)
            self.assertLess(
                [identity for identity, _ in worker_inputs].index("Pesquisador Técnico"),
                [identity for identity, _ in worker_inputs].index("Engenheiro de Software"),
            )
            self.assertTrue(any("REVISÃO CRUZADA DA EQUIPE" in prompt for _, prompt in worker_inputs))
            self.assertTrue(any("SÍNTESE FINAL DA EQUIPE" in prompt for _, prompt in worker_inputs))

            saved = workspace.get_team_session(session["id"])["session"]
            self.assertEqual(saved["final_output"], session["final_output"])
            history = workspace.list_team_sessions()["sessions"]
            self.assertEqual(history[0]["id"], session["id"])
            self.assertEqual(history[0]["status"], "completed")
            conversation_id = result["conversation_id"]
            stored_conversation = workspace.get_team_conversation(conversation_id)["conversation"]
            self.assertEqual(stored_conversation["execution_ids"], [session["id"]])
            self.assertEqual(
                [item["role"] for item in stored_conversation["messages"]],
                ["user", "assistant"],
            )

            second_result = workspace.run_team(
                "Continue o mesmo projeto e acrescente uma nova etapa de implementação.",
                conversation_id=conversation_id,
                available_models=[{"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3, "backend": "ollama"}],
                generate=fake_generate,
                resource_snapshot={"cpu": {"logical_threads": 12}, "memory": {"available_bytes": 16 * 1024**3}, "gpus": []},
            )
            self.assertEqual(second_result["conversation_id"], conversation_id)
            self.assertNotEqual(second_result["session"]["id"], session["id"])
            continued = workspace.get_team_conversation(conversation_id)["conversation"]
            self.assertEqual(continued["execution_ids"], [session["id"], second_result["session"]["id"]])
            self.assertEqual(
                [item["role"] for item in continued["messages"]],
                ["user", "assistant", "user", "assistant"],
            )
            self.assertTrue(any(
                "CONTEXTO DA CONVERSA PERSISTENTE" in prompt
                and "Analise como evoluir a execução dos modelos locais." in prompt
                for _, prompt in worker_inputs
            ))

            for preset_id in (
                "pesquisador-tecnico",
                "engenheiro-software",
                "analista-hardware",
                "auditor-qualidade-seguranca",
                "coordenador",
            ):
                profile = by_preset[preset_id]
                self.assertGreaterEqual(len(workspace.list_runs(profile["id"])), 1)

    def test_team_auto_selection_does_not_inherit_stale_coordinator_model(self):
        workspace = agents_runtime.AgentWorkspace("unused")
        coordinator = {
            "id": "a" * 32,
            "model": "removed-model:latest",
            "context_tokens": 4096,
        }
        engineer = {
            "id": "b" * 32,
            "preset_id": "engenheiro-software",
            "name": "Engenheiro de Software",
            "role": "Engenharia de software",
            "description": "Implementação e correção.",
        }
        plan, source, metrics = workspace._plan_team(
            coordinator,
            [engineer],
            "Crie um jogo simples em HTML com botão de contagem.",
            available_models=[{
                "name": "qwen3:4b",
                "ready": True,
                "size_bytes": 2 * 1024**3,
                "backend": "ollama",
            }],
            generate=lambda *args, **kwargs: self.fail(
                "Simple software requests should use the direct policy planner"
            ),
            resource_snapshot={
                "cpu": {"logical_threads": 12},
                "memory": {"available_bytes": 16 * 1024**3},
                "gpus": [],
            },
            requested_model="auto",
        )
        self.assertEqual(source, "policy_direct_engineer")
        self.assertEqual(metrics["selected_model"], "qwen3:4b")
        self.assertEqual(plan["assignments"][0]["agent_id"], engineer["id"])

    def test_team_manual_model_memory_failure_is_specific_and_never_falls_back(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            with self.assertRaises(agents_runtime.AgentWorkspaceError) as caught:
                workspace.run_team(
                    "Use exatamente o modelo selecionado.",
                    available_models=[
                        {
                            "name": "qwen3:4b",
                            "ready": True,
                            "size_bytes": 2 * 1024**3,
                            "backend": "ollama",
                        },
                        {
                            "name": "qwen3:14b",
                            "ready": True,
                            "size_bytes": 8 * 1024**3,
                            "backend": "ollama",
                        },
                    ],
                    requested_model="qwen3:14b",
                    generate=lambda *args, **kwargs: self.fail(
                        "An unsafe explicit selection must fail before inference, not fall back to qwen3:4b"
                    ),
                    resource_snapshot={
                        "cpu": {"logical_threads": 12},
                        "memory": {"available_bytes": 8 * 1024**3},
                        "gpus": [],
                    },
                )
            self.assertEqual(
                caught.exception.code,
                "agent_selected_model_exceeds_safe_memory_budget",
            )
            self.assertEqual(
                caught.exception.diagnostics["requested_model"],
                "qwen3:14b",
            )

    def test_team_rejects_unavailable_manual_model_without_fallback(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            with self.assertRaises(agents_runtime.AgentWorkspaceError) as unavailable:
                workspace.run_team(
                    "Teste de modelo manual.",
                    available_models=[{
                        "name": "qwen3:4b",
                        "ready": True,
                        "size_bytes": 2 * 1024**3,
                        "backend": "ollama",
                    }],
                    requested_model="not-installed:latest",
                    generate=lambda *args, **kwargs: self.fail("no inference should run for an unavailable model"),
                    resource_snapshot={
                        "cpu": {"logical_threads": 12},
                        "memory": {"available_bytes": 16 * 1024**3},
                        "gpus": [],
                    },
                )
            self.assertEqual(unavailable.exception.code, "agent_model_not_available")

            with self.assertRaises(agents_runtime.AgentWorkspaceError) as invalid:
                workspace.run_team(
                    "Teste de identificador inválido.",
                    available_models=[],
                    requested_model="../outside",
                    generate=lambda *args, **kwargs: self.fail("no inference should run for an invalid model ID"),
                )
            self.assertEqual(invalid.exception.code, "invalid_agent_team_model")



    def test_team_rejects_ready_models_from_other_backends(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            with self.assertRaises(agents_runtime.AgentWorkspaceError) as caught:
                workspace.run_team(
                    "Analise a capacidade local.",
                    available_models=[{
                        "name": "strata:30b",
                        "ready": True,
                        "size_bytes": 8 * 1024**3,
                        "backend": "rustingstrata",
                    }],
                    requested_model="auto",
                    generate=lambda *args, **kwargs: self.fail(
                        "The Ollama team runtime must not send a RustingStrata model to ollama_chat"
                    ),
                    resource_snapshot={
                        "cpu": {"logical_threads": 12},
                        "memory": {"available_bytes": 16 * 1024**3},
                        "gpus": [],
                    },
                )
            self.assertEqual(caught.exception.code, "agent_ollama_model_unavailable")

    def test_team_cancellation_stops_future_phases_and_preserves_session(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            by_preset = {
                item["preset_id"]: item
                for item in workspace.list_agents()["agents"]
            }
            planner_started = threading.Event()
            release_planner = threading.Event()
            outcomes = []
            failures = []

            def fake_generate(model, messages, **kwargs):
                system = messages[0]["content"]
                if "Você é o Coordenador de uma equipe" in system:
                    planner_started.set()
                    if not release_planner.wait(timeout=10):
                        raise TimeoutError("planner release was not signaled")
                    return {
                        "content": json.dumps({
                            "objective": "Validar cancelamento cooperativo.",
                            "tasks": [
                                {
                                    "agent_id": by_preset["pesquisador-tecnico"]["id"],
                                    "task": "Investigue o comportamento esperado.",
                                },
                                {
                                    "agent_id": by_preset["engenheiro-software"]["id"],
                                    "task": "Revise a implementação proposta.",
                                },
                            ],
                        }),
                        "metrics": {"eval_count": 12},
                    }
                raise AssertionError("nenhuma fase posterior ao planejamento deve iniciar")

            def run_team():
                try:
                    outcomes.append(workspace.run_team(
                        "Interrompa a equipe após o planejamento.",
                        available_models=[{"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3, "backend": "ollama"}],
                        resource_snapshot={"cpu": {"logical_threads": 12}, "memory": {"available_bytes": 16 * 1024**3}, "gpus": []},
                        generate=fake_generate,
                    ))
                except Exception as exc:
                    failures.append(exc)

            worker = threading.Thread(target=run_team, daemon=True)
            worker.start()
            try:
                self.assertTrue(planner_started.wait(timeout=8), "the coordinator should enter planning")
                sessions = workspace.list_team_sessions()["sessions"]
                self.assertTrue(sessions, "the in-flight session must be persisted before planning")
                session_id = sessions[0]["id"]

                cancellation = workspace.cancel_team_session(session_id)
                self.assertTrue(cancellation["success"])
                self.assertEqual(cancellation["status"], "cancelling")
                self.assertEqual(cancellation["mode"], "stream_interrupt_requested")
            finally:
                release_planner.set()
                worker.join(timeout=20)

            self.assertFalse(worker.is_alive(), "team execution should stop after the active inference returns")
            self.assertEqual(outcomes, [])
            self.assertEqual(len(failures), 1)
            self.assertIsInstance(failures[0], agents_runtime.AgentWorkspaceError)
            self.assertEqual(failures[0].code, "agent_team_cancelled")
            self.assertEqual(failures[0].diagnostics.get("session_id"), session_id)

            saved = workspace.get_team_session(session_id)["session"]
            self.assertEqual(saved["status"], "cancelled")
            self.assertTrue(saved["cancel_requested"])
            self.assertIn("cancelada", saved["final_output"].lower())
            self.assertEqual(saved["participants"], [])
            self.assertEqual(saved["messages"][-1]["stage"], "cancelled")

            conversation = workspace.get_team_conversation(saved["conversation_id"])["conversation"]
            self.assertEqual([item["role"] for item in conversation["messages"]], ["user", "assistant"])
            self.assertIn("cancelada", conversation["messages"][-1]["content"].lower())

    def test_team_session_checkpoints_are_readable_while_specialists_are_running(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            by_preset = {item["preset_id"]: item for item in workspace.list_agents()["agents"]}
            specialist_started = threading.Event()
            allow_specialist_to_finish = threading.Event()
            outcomes = []
            failures = []

            def fake_generate(model, messages, **kwargs):
                system = messages[0]["content"]
                latest = messages[-1]["content"]
                if "Você é o Coordenador de uma equipe" in system:
                    return {
                        "content": json.dumps({
                            "objective": "Testar progresso persistido.",
                            "tasks": [
                                {"agent_id": by_preset["pesquisador-tecnico"]["id"], "task": "Investigue o fluxo."},
                                {"agent_id": by_preset["engenheiro-software"]["id"], "task": "Verifique a implementação."},
                            ],
                        }),
                        "metrics": {"eval_count": 12},
                    }
                if "REVISÃO CRUZADA DA EQUIPE" in latest:
                    answer = json.dumps({
                        "verdict": "approve",
                        "summary": "A revisão não encontrou bloqueios nos dados fornecidos.",
                        "findings": [],
                        "must_fix": [],
                    }, ensure_ascii=False)
                elif "SÍNTESE FINAL DA EQUIPE" in latest:
                    answer = "Síntese final concluída."
                else:
                    specialist_started.set()
                    if not allow_specialist_to_finish.wait(timeout=10):
                        raise TimeoutError("test release was not signaled")
                    answer = "Relatório especializado concluído."
                return {
                    "content": json.dumps({"action": "final", "content": answer}, ensure_ascii=False),
                    "metrics": {"eval_count": 8},
                }

            def run_team():
                try:
                    outcomes.append(workspace.run_team(
                        "Acompanhe o progresso dos especialistas.",
                        available_models=[{"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3, "backend": "ollama"}],
                        resource_snapshot={"cpu": {"logical_threads": 12}, "memory": {"available_bytes": 16 * 1024**3}, "gpus": []},
                        generate=fake_generate,
                    ))
                except Exception as exc:
                    failures.append(exc)

            thread = threading.Thread(target=run_team, daemon=True)
            thread.start()
            try:
                self.assertTrue(specialist_started.wait(timeout=8), "a specialist should enter inference")
                history = workspace.list_team_sessions()["sessions"]
                self.assertTrue(history, "the in-flight session must be visible in the history endpoint")
                session_id = history[0]["id"]
                active = workspace.get_team_session(session_id)["session"]
                self.assertEqual(active["status"], "executing")
                self.assertIn("running", [item["status"] for item in active["participants"]])
                self.assertGreater(active.get("progress_revision", 0), 0)
                self.assertIsNone(active.get("finished_at") or None)
            finally:
                allow_specialist_to_finish.set()
                thread.join(timeout=20)

            self.assertFalse(thread.is_alive(), "team execution should finish after releasing the fake model")
            self.assertFalse(failures, str(failures))
            self.assertEqual(len(outcomes), 1)
            final_session = workspace.get_team_session(outcomes[0]["session"]["id"])["session"]
            self.assertEqual(final_session["status"], "completed")
            self.assertGreater(final_session["progress_revision"], active["progress_revision"])
            self.assertEqual(final_session["participants"][0]["status"], "completed")
            self.assertTrue(any(item["stage"] == "peer_review_started" for item in final_session["messages"]))
            self.assertTrue(any(item["stage"] == "synthesis_started" for item in final_session["messages"]))

    def test_team_html_checkpoints_update_session_before_generation_finishes(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            by_preset = {
                item["preset_id"]: item
                for item in workspace.list_agents()["agents"]
            }
            first_chunk = (
                "<!doctype html><html lang='pt-BR'><head><title>Checkpoint</title></head>"
                "<body><main><h1>Versão parcial renderizável</h1>"
            )
            final_chunk = "</main><footer>Entrega concluída</footer></body></html>"
            engineer_calls = 0
            engineer_continuation_waiting = threading.Event()
            release_engineer = threading.Event()
            results = []
            failures = []

            def fake_generate(model, messages, **kwargs):
                nonlocal engineer_calls
                system = messages[0]["content"]
                latest = messages[-1]["content"]
                if "Você é o Coordenador de uma equipe" in system:
                    return {
                        "content": json.dumps({
                            "objective": "Criar uma página HTML com checkpoints progressivos.",
                            "tasks": [
                                {
                                    "agent_id": by_preset["pesquisador-tecnico"]["id"],
                                    "task": "Identifique requisitos de conteúdo da página.",
                                },
                                {
                                    "agent_id": by_preset["engenheiro-software"]["id"],
                                    "task": "Implemente a página HTML em partes.",
                                },
                            ],
                        }, ensure_ascii=False),
                        "metrics": {"eval_count": 12},
                    }

                identity = next(
                    (line.split(":", 1)[1].strip() for line in system.splitlines() if line.startswith("IDENTIDADE:")),
                    "Agente",
                )
                if identity == "Engenheiro de Software":
                    engineer_calls += 1
                    payload = (
                        {"action": "artifact_chunk", "content": first_chunk}
                        if engineer_calls == 1
                        else {"action": "final", "content": final_chunk}
                    )
                    if engineer_calls == 2:
                        engineer_continuation_waiting.set()
                        if not release_engineer.wait(timeout=10):
                            raise TimeoutError("checkpoint test release was not signaled")
                    return {
                        "content": json.dumps(payload, ensure_ascii=False),
                        "metrics": {"eval_count": 24, "eval_duration_ns": 2_000_000_000},
                    }
                if identity in {"Testador de Software", "Auditor de Qualidade e Segurança"}:
                    inspect_prefix = "RESULTADO DA FERRAMENTA artifact_inspect: "
                    read_prefix = "RESULTADO DA FERRAMENTA artifact_read: "
                    if latest.startswith(inspect_prefix):
                        inspected = json.loads(latest[len(inspect_prefix):])
                        self.assertEqual(inspected["artifact_count"], 1)
                        artifact_id = inspected["artifacts"][0]["artifact_id"]
                        return {
                            "content": json.dumps({
                                "action": "tool",
                                "tool": "artifact_read",
                                "arguments": {"artifact_id": artifact_id, "offset": 0, "length": 3000},
                            }),
                            "metrics": {"eval_count": 8},
                        }
                    if latest.startswith(read_prefix):
                        read_result = json.loads(latest[len(read_prefix):])
                        self.assertTrue(read_result["complete"])
                        self.assertIn("Entrega concluída", read_result["content"])
                        answer = (
                            "Leitura integral e validação estática concluídas. A página é estática, sem scripts ou controles interativos; teste Chromium dinâmico não exigido."
                            if identity == "Testador de Software"
                            else json.dumps({
                                "verdict": "approve",
                                "summary": "O HTML integral foi lido; a página estática contém o conteúdo solicitado e não exige execução funcional.",
                                "findings": [],
                                "must_fix": [],
                            }, ensure_ascii=False)
                        )
                        return {
                            "content": json.dumps({"action": "final", "content": answer}, ensure_ascii=False),
                            "metrics": {"eval_count": 12},
                        }
                    return {
                        "content": json.dumps({
                            "action": "tool",
                            "tool": "artifact_inspect",
                            "arguments": {},
                        }),
                        "metrics": {"eval_count": 8},
                    }
                if "REVISÃO CRUZADA DA EQUIPE" in latest:
                    answer = json.dumps({
                        "verdict": "approve",
                        "summary": "A estrutura HTML foi recebida e a página foi persistida.",
                        "findings": [],
                        "must_fix": [],
                    }, ensure_ascii=False)
                elif "SÍNTESE FINAL DA EQUIPE" in latest:
                    answer = "A página HTML foi concluída e anexada."
                else:
                    answer = "Requisitos de conteúdo registrados para a página."
                return {
                    "content": json.dumps({"action": "final", "content": answer}, ensure_ascii=False),
                    "metrics": {"eval_count": 8},
                }

            def run_team():
                try:
                    results.append(workspace.run_team(
                        "Crie um HTML de uma página de vendas com conteúdo editável.",
                        available_models=[{"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3, "backend": "ollama"}],
                        generate=fake_generate,
                        resource_snapshot={"cpu": {"logical_threads": 12}, "memory": {"available_bytes": 16 * 1024**3}, "gpus": []},
                    ))
                except Exception as exc:
                    failures.append(exc)

            worker = threading.Thread(target=run_team, daemon=True)
            worker.start()
            try:
                self.assertTrue(
                    engineer_continuation_waiting.wait(timeout=10),
                    "the engineer should request continuation after its first structured chunk",
                )
                sessions = workspace.list_team_sessions()["sessions"]
                self.assertTrue(sessions, "the active session must be discoverable")
                session_id = sessions[0]["id"]
                active = workspace.get_team_session(session_id)["session"]
                self.assertEqual(active["status"], "executing")
                checkpoint_state = active["artifact_workspace"]
                self.assertEqual(checkpoint_state["revision"], 1)
                self.assertEqual(checkpoint_state["preview_status"], "renderable")
                self.assertEqual(checkpoint_state["recovery_status"], "verified")
                self.assertEqual(len(active["artifacts"]), 1)
                self.assertEqual(active["artifacts"][0]["content"], first_chunk)
                self.assertEqual(active["artifacts"][0]["preview_mode"], "isolated_static")
                self.assertEqual(active["artifacts"][0]["workspace_revision"], 1)
                self.assertGreater(active["progress_revision"], 0)

                restarted_reader = agents_runtime.AgentWorkspace(temporary)
                recovered = restarted_reader.get_team_session(session_id)["session"]
                self.assertEqual(recovered["artifact_workspace"]["head"], checkpoint_state["head"])
                self.assertEqual(recovered["artifacts"][0]["sha256"], checkpoint_state["sha256"])
            finally:
                release_engineer.set()
                worker.join(timeout=25)

            self.assertFalse(worker.is_alive(), "team execution must finish after the final chunk is released")
            self.assertFalse(failures, str(failures))
            self.assertEqual(len(results), 1)
            final_session = workspace.get_team_session(results[0]["session"]["id"])["session"]
            self.assertEqual(final_session["status"], "completed")
            self.assertGreater(final_session["progress_revision"], active["progress_revision"])
            self.assertEqual(final_session["artifact_workspace"]["revision"], 2)
            self.assertEqual(final_session["artifact_workspace"]["preview_status"], "renderable")
            self.assertEqual(len(final_session["artifacts"]), 1)
            expected = first_chunk + "\n" + final_chunk
            self.assertEqual(final_session["artifacts"][0]["content"], expected)
            store = agents_runtime.artifact_workspace.ArtifactWorkspace(
                workspace._team_artifact_workspace_path(final_session["id"]),
                final_session["id"],
            )
            snapshot = store.read_snapshot("main")
            self.assertEqual(snapshot["revision"], 2)
            self.assertEqual(snapshot["files"]["index.html"], expected.encode("utf-8"))
            self.assertEqual(store.verify()["status"], "passed")

    def test_team_code_request_requires_software_engineer_and_preserves_reports_on_synthesis_failure(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            profiles = workspace.list_agents()["agents"]
            by_preset = {item["preset_id"]: item for item in profiles}
            workspace._remember(by_preset["engenheiro-software"]["id"], "MEMORY_SENTINEL_ENGINEER: prior HTML preference.")
            workspace._remember(by_preset["coordenador"]["id"], "MEMORY_SENTINEL_COORDINATOR: prior team synthesis preference.")
            engineer_options = []
            engineer_inputs = []
            coordinator_options = []
            synthesis_attempts = []
            audit_attempts = []
            tester_runtime_calls = []
            auditor_reads = []

            def fake_generate(model, messages, **kwargs):
                system = messages[0]["content"]
                latest = messages[-1]["content"]
                if "Você é o Coordenador de uma equipe" in system:
                    return {
                        "content": json.dumps({
                            "objective": "Criar um jogo da cobrinha em HTML.",
                            "tasks": [
                                {"agent_id": by_preset["pesquisador-tecnico"]["id"], "task": "Identifique requisitos essenciais de um jogo da cobrinha."},
                                {"agent_id": by_preset["analista-hardware"]["id"], "task": "Verifique restrições de execução local."},
                            ],
                        }),
                        "metrics": {},
                    }

                identity = next(
                    (line.split(":", 1)[1].strip() for line in system.splitlines() if line.startswith("IDENTIDADE:")),
                    "Agente",
                )
                if identity == "Engenheiro de Software":
                    self.assertNotIn("MEMORY_SENTINEL_ENGINEER", system)
                    engineer_options.append(kwargs.get("options", {}))
                    engineer_inputs.append(latest)
                    answer = (
                        "HTML da página de vendas"
                        if len(engineer_inputs) == 1
                        else (
                            "<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><title>Jogo da cobrinha</title></head>"
                            "<body><main><h1>Jogo da cobrinha</h1><canvas id='snake'></canvas>"
                            "<output id='score'>0</output><button id='move' type='button'>Avançar</button>"
                            "<p id='status'>Pronto</p>"
                            + ("<p id='instructions'>Use as setas para mover a cobrinha e colete pontos.</p>"
                               if len(engineer_inputs) >= 3 else "")
                            + "<script>let score=0;document.getElementById('move').addEventListener('click',()=>{"
                            "score+=1;document.getElementById('score').textContent=String(score);"
                            "document.getElementById('status').textContent='Jogando';});</script>"
                            "</main></body></html>"
                        )
                    )
                elif identity == "Testador de Software":
                    inspect_prefix = "RESULTADO DA FERRAMENTA artifact_inspect: "
                    runtime_prefix = "RESULTADO DA FERRAMENTA artifact_runtime_test: "
                    read_prefix = "RESULTADO DA FERRAMENTA artifact_read: "
                    if latest.startswith(inspect_prefix):
                        inspection = json.loads(latest[len(inspect_prefix):])
                        self.assertEqual(inspection["artifact_count"], 1)
                        return {
                            "content": json.dumps({
                                "action": "tool",
                                "tool": "artifact_runtime_test",
                                "arguments": {
                                    "test_cases": [
                                        {
                                            "name": "snake advances",
                                            "steps": [
                                                {"action": "click", "selector": "#move"},
                                                {"action": "expect_text", "selector": "#score", "expected": "1"},
                                            ],
                                        },
                                        {
                                            "name": "snake advances twice",
                                            "steps": [
                                                {"action": "click", "selector": "#move"},
                                                {"action": "expect_text", "selector": "#score", "expected": "2"},
                                            ],
                                        },
                                    ],
                                },
                            }),
                            "metrics": {},
                        }
                    if latest.startswith(runtime_prefix):
                        runtime_result = json.loads(latest[len(runtime_prefix):])
                        tester_runtime_calls.append(runtime_result)
                        self.assertEqual(runtime_result["status"], "passed")
                        return {
                            "content": json.dumps({
                                "action": "tool",
                                "tool": "artifact_read",
                                "arguments": {"offset": 0, "length": 3000},
                            }),
                            "metrics": {},
                        }
                    if latest.startswith(read_prefix):
                        read_result = json.loads(latest[len(read_prefix):])
                        self.assertTrue(read_result["complete"])
                        self.assertIn("Jogo da cobrinha", read_result["content"])
                        return {
                            "content": json.dumps({
                                "action": "final",
                                "content": "Dois testes de interação executados em Chromium e aprovados; controles e placar verificados.",
                            }),
                            "metrics": {},
                        }
                    return {
                        "content": json.dumps({
                            "action": "tool", "tool": "artifact_inspect", "arguments": {},
                        }),
                        "metrics": {},
                    }
                elif identity == "Auditor de Qualidade e Segurança":
                    inspect_prefix = "RESULTADO DA FERRAMENTA artifact_inspect: "
                    read_prefix = "RESULTADO DA FERRAMENTA artifact_read: "
                    if latest.startswith(inspect_prefix):
                        inspection = json.loads(latest[len(inspect_prefix):])
                        self.assertEqual(inspection["artifact_count"], 1)
                        artifact_id = inspection["artifacts"][0]["artifact_id"]
                        return {
                            "content": json.dumps({
                                "action": "tool", "tool": "artifact_read",
                                "arguments": {"artifact_id": artifact_id, "offset": 0, "length": 3000},
                            }),
                            "metrics": {},
                        }
                    if latest.startswith(read_prefix):
                        read_result = json.loads(latest[len(read_prefix):])
                        self.assertTrue(read_result["complete"])
                        self.assertIn("Jogo da cobrinha", read_result["content"])
                        auditor_reads.append(read_result)
                        if len(audit_attempts) == 1:
                            answer = json.dumps({
                                "verdict": "revise",
                                "summary": "A interface precisa apresentar instruções claras para os controles.",
                                "findings": [{
                                    "severity": "medium",
                                    "title": "Instruções do jogo",
                                    "evidence": "A primeira revisão não apresenta instruções visíveis.",
                                    "recommendation": "Adicionar instruções de controle ao HTML.",
                                }],
                                "must_fix": ["Adicionar instruções visíveis de controle no HTML."],
                            }, ensure_ascii=False)
                        else:
                            answer = json.dumps({
                                "verdict": "approve",
                                "summary": "A interface, os controles e o placar foram lidos; a evidência Chromium da revisão atual passou.",
                                "findings": [],
                                "must_fix": [],
                            }, ensure_ascii=False)
                        return {
                            "content": json.dumps({"action": "final", "content": answer}, ensure_ascii=False),
                            "metrics": {},
                        }
                    if "REVISÃO CRUZADA DA EQUIPE" in latest:
                        audit_attempts.append(1)
                    return {
                        "content": json.dumps({
                            "action": "tool", "tool": "artifact_inspect", "arguments": {},
                        }),
                        "metrics": {},
                    }
                elif "REVISÃO CRUZADA DA EQUIPE" in latest:
                    audit_attempts.append(1)
                    if len(audit_attempts) == 1:
                        answer = json.dumps({
                            "verdict": "revise",
                            "summary": "A implementação precisa explicitar controles e instruções.",
                            "findings": [{
                                "severity": "medium",
                                "title": "Instruções do jogo",
                                "evidence": "O HTML anterior não apresenta instruções visíveis ao usuário.",
                                "recommendation": "Adicionar controles e objetivo do jogo na interface.",
                            }],
                            "must_fix": ["Adicionar controles e instruções visíveis no HTML."],
                        }, ensure_ascii=False)
                    else:
                        answer = json.dumps({
                        "verdict": "approve",
                        "summary": "A revisão não encontrou bloqueios nos dados fornecidos.",
                        "findings": [],
                        "must_fix": [],
                    }, ensure_ascii=False)
                elif "SÍNTESE FINAL DA EQUIPE" in latest:
                    self.assertNotIn("MEMORY_SENTINEL_COORDINATOR", system)
                    synthesis_attempts.append(1)
                    coordinator_options.append(kwargs.get("options", {}))
                    raise TimeoutError("coordinator_synthesis_failed")
                else:
                    answer = f"Relatório de {identity}: requisitos e riscos registrados."
                return {
                    "content": json.dumps({"action": "final", "content": answer}, ensure_ascii=False),
                    "metrics": {},
                }

            browser_calls = 0

            def fake_browser_verifier(files, **kwargs):
                nonlocal browser_calls
                browser_calls += 1
                self.assertEqual(len(kwargs.get("test_cases") or []), 2)
                return {
                    "status": "passed",
                    "required": True,
                    "engine": "chromium",
                    "checks": {
                        "behavior_01_snake_advances": "passed",
                        "behavior_02_snake_advances_twice": "passed",
                    },
                    "findings": [],
                    "files_sha256": agents_runtime.artifact_runtime_verifier._files_digest(files),
                    "test_case_count": 2,
                    "duration_ms": 21.0,
                }

            with patch.object(
                agents_runtime.artifact_runtime_verifier,
                "verify_artifact_bundle",
                side_effect=fake_browser_verifier,
            ):
                result = workspace.run_team(
                    "Me faça um jogo da cobrinha offline em HTML, com controles e placar local.",
                    available_models=[{"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3, "backend": "ollama"}],
                    generate=fake_generate,
                    resource_snapshot={"cpu": {"logical_threads": 12}, "memory": {"available_bytes": 16 * 1024**3}, "gpus": []},
                )
            session = result["session"]
            participant_names = [item["name"] for item in session["participants"]]
            self.assertTrue(result["success"])
            self.assertEqual(session["status"], "partial")
            self.assertEqual(session["finalization_mode"], "fallback_reports")
            self.assertTrue(session["synthesis_error"].startswith("TimeoutError: coordinator_synthesis_failed"))
            self.assertIn("Engenheiro de Software", participant_names)
            self.assertNotIn("Auditor de Qualidade e Segurança", participant_names)
            self.assertEqual(len(synthesis_attempts), 2)
            self.assertEqual(len(engineer_options), 3)
            self.assertEqual(engineer_options[0]["num_predict"], 2048)
            self.assertIn("REINICIE a entrega", engineer_inputs[1])
            self.assertIn("ACHADOS BLOQUEADORES DO AUDITOR", engineer_inputs[2])
            self.assertEqual(len(audit_attempts), 2)
            self.assertEqual(session["reviews"][0]["verdict"], "approve")
            self.assertEqual(session["reviews"][-1]["verdict"], "approve")
            self.assertEqual(session["artifact_runtime_validation"]["status"], "passed")
            self.assertEqual(browser_calls, 2)
            self.assertEqual(len(tester_runtime_calls), 1)
            self.assertEqual(len(auditor_reads), 2)
            self.assertFalse(any(
                item.get("error") == "agent_team_audit_requires_changes"
                for item in session["errors"]
            ))
            self.assertEqual(
                next(item for item in session["participants"] if item["name"] == "Engenheiro de Software")["revision_count"],
                1,
            )
            self.assertEqual(coordinator_options[0]["num_predict"], 512)
            self.assertEqual(coordinator_options[1]["num_predict"], 512)
            self.assertIn("index.html", session["final_output"])
            self.assertNotIn("execução funcional no navegador não foi comprovada", session["final_output"])
            self.assertIn("Testes funcionais executados em Chromium e aprovados", session["final_output"])
            self.assertEqual(session["artifact_runtime_validation"]["checks"]["behavior_01_snake_advances"], "passed")
            self.assertIn("Detalhes da geração", session["final_output"])
            self.assertEqual(len(session["artifacts"]), 1)
            self.assertIn("<!doctype html>", session["artifacts"][0]["content"])
            self.assertIn("Jogo da cobrinha", session["artifacts"][0]["content"])
            self.assertEqual(session["artifacts"][0]["validation"]["status"], "passed")
            self.assertEqual(session["messages"][-1]["stage"], "final_fallback")
            saved = workspace.get_team_session(session["id"])["session"]
            self.assertIn("index.html", saved["final_output"])
            self.assertIn("Detalhes da geração", saved["final_output"])
            self.assertEqual(saved["artifacts"], session["artifacts"])
            self.assertEqual(saved["finalization_mode"], "fallback_reports")
            self.assertTrue(any(item["stage"] == "peer_review" for item in saved["messages"]))

    def test_run_agent_assembles_html_artifact_chunks_and_persists_complete_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            engineer = next(
                item for item in workspace.list_agents()["agents"]
                if item["preset_id"] == "engenheiro-software"
            )
            first = (
                "<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'>"
                "<title>Jogo de teste</title></head><body><main><h1>Jogo</h1>"
            )
            second = "<p id='score'>0</p></main></body></html>"
            calls = []
            artifact_store = agents_runtime.artifact_workspace.ArtifactWorkspace(
                Path(temporary) / "artifact-workspace", "agent-checkpoint-session",
            )
            artifact_store.initialize()
            checkpoints = []

            def fake_generate(model, messages, **kwargs):
                calls.append((messages[-1]["content"], kwargs["options"]["num_predict"]))
                if len(calls) == 1:
                    payload = {"action": "artifact_chunk", "content": first}
                else:
                    self.assertIn("CONTINUAÇÃO DO ARTEFATO HTML", messages[-1]["content"])
                    payload = {"action": "final", "content": second}
                return {"content": json.dumps(payload), "metrics": {"eval_count": 32}}

            result = workspace.run_agent(
                engineer["id"],
                "Crie um HTML de jogo completo.",
                available_models=[{"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3, "backend": "ollama"}],
                generate=fake_generate,
                context_tokens_override=8192,
                output_tokens_override=2048,
                include_memory_context=False,
                artifact_mode=True,
                artifact_workspace_store=artifact_store,
                on_artifact_checkpoint=checkpoints.append,
            )
            expected = first + "\n" + second
            self.assertTrue(agents_runtime.AgentWorkspace._is_complete_html_document(result["run"]["output"]))
            self.assertEqual(result["run"]["output"], expected)
            self.assertEqual(len(calls), 2)
            self.assertEqual([item[1] for item in calls], [2048, 2048])
            self.assertEqual(result["run"]["metrics"]["artifact_chunks"], 1)
            self.assertEqual(len(workspace.list_runs(engineer["id"])), 1)
            self.assertEqual([item["revision"] for item in checkpoints], [1, 2])
            self.assertEqual([item["preview_status"] for item in checkpoints], ["renderable", "renderable"])
            self.assertEqual(checkpoints[0]["action"], "artifact_chunk")
            self.assertEqual(checkpoints[1]["action"], "final")
            snapshot = artifact_store.read_snapshot("main")
            self.assertEqual(snapshot["revision"], 2)
            self.assertEqual(snapshot["files"]["index.html"], expected.encode("utf-8"))
            self.assertEqual(
                checkpoints[-1]["sha256"],
                __import__("hashlib").sha256(expected.encode("utf-8")).hexdigest(),
            )
            self.assertEqual(artifact_store.verify()["status"], "passed")

    def test_html_preview_inspection_accepts_renderable_partial_chunks_without_execution(self):
        partial = (
            "<!doctype html><html lang='pt-BR'><head><title>Prévia</title></head>"
            "<body><main><h1>Primeiro checkpoint</h1>"
        )
        with patch.object(
            artifact_validator.subprocess, "run",
            side_effect=AssertionError("preview inspection must never execute generated code"),
        ):
            renderable = artifact_validator.inspect_html_preview(partial)
            waiting = artifact_validator.inspect_html_preview(
                "<!doctype html><html><head><title>Aguardando</title></head><body>"
            )
        self.assertEqual(renderable["status"], "renderable")
        self.assertEqual(renderable["reason"], "structure_available")
        self.assertTrue(renderable["has_body"])
        self.assertEqual(waiting["status"], "awaiting_structure")
        self.assertEqual(waiting["reason"], "visible_body_content_missing")

    def test_run_agent_rejects_artifact_mode_for_non_engineer_role(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            researcher = next(
                item for item in workspace.list_agents()["agents"]
                if item["preset_id"] == "pesquisador-tecnico"
            )
            with self.assertRaises(agents_runtime.AgentWorkspaceError) as caught:
                workspace.run_agent(
                    researcher["id"], "Gere um arquivo.",
                    available_models=[{"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3}],
                    generate=lambda *args, **kwargs: {"content": "{}"},
                    artifact_mode=True,
                )
            self.assertEqual(caught.exception.code, "agent_artifact_role_not_authorized")
            self.assertEqual(workspace.list_runs(researcher["id"]), [])

    def test_html_artifact_detection_rejects_title_only_response(self):
        self.assertTrue(agents_runtime.AgentWorkspace._is_html_artifact_request(
            "me faça um HTML de uma página de vendas"
        ))
        self.assertTrue(agents_runtime.AgentWorkspace._is_complete_html_document(
            "<!doctype html><html lang='pt-BR'><head><title>Venda</title></head>"
            "<body><main><h1>Produto</h1></main></body></html>"
        ))
        self.assertFalse(agents_runtime.AgentWorkspace._is_complete_html_document(
            "HTML da página de vendas"
        ))
        self.assertFalse(agents_runtime.AgentWorkspace._is_complete_html_document(
            "<html><head><title>Sem corpo</title></head></html>"
        ))

    def test_successful_coordinator_synthesis_keeps_full_html_artifact_attached(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            profiles = workspace.list_agents()["agents"]
            by_preset = {item["preset_id"]: item for item in profiles}
            html_document = (
                "<!doctype html><html lang='pt-BR'><head><meta name='viewport' "
                "content='width=device-width,initial-scale=1'><title>Produto</title></head>"
                "<body><main><h1>Conheça o produto</h1><a href='#comprar'>Comprar</a>"
                "</main></body></html>"
            )

            def fake_generate(model, messages, **kwargs):
                system = messages[0]["content"]
                latest = messages[-1]["content"]
                if "Você é o Coordenador de uma equipe" in system:
                    return {
                        "content": json.dumps({
                            "objective": "Criar página de vendas em HTML.",
                            "tasks": [
                                {"agent_id": by_preset["pesquisador-tecnico"]["id"], "task": "Mapear conteúdo necessário."},
                                {"agent_id": by_preset["engenheiro-software"]["id"], "task": "Implementar o HTML completo."},
                            ],
                        }),
                        "metrics": {},
                    }
                identity = next(
                    (line.split(":", 1)[1].strip() for line in system.splitlines() if line.startswith("IDENTIDADE:")),
                    "Agente",
                )
                if identity == "Engenheiro de Software":
                    answer = html_document
                elif identity in {"Testador de Software", "Auditor de Qualidade e Segurança"}:
                    inspect_prefix = "RESULTADO DA FERRAMENTA artifact_inspect: "
                    read_prefix = "RESULTADO DA FERRAMENTA artifact_read: "
                    if latest.startswith(inspect_prefix):
                        inspected = json.loads(latest[len(inspect_prefix):])
                        self.assertEqual(inspected["artifact_count"], 1)
                        artifact_id = inspected["artifacts"][0]["artifact_id"]
                        return {
                            "content": json.dumps({
                                "action": "tool",
                                "tool": "artifact_read",
                                "arguments": {"artifact_id": artifact_id, "offset": 0, "length": 3000},
                            }),
                            "metrics": {},
                        }
                    if latest.startswith(read_prefix):
                        read_result = json.loads(latest[len(read_prefix):])
                        self.assertTrue(read_result["complete"])
                        self.assertIn("Conheça o produto", read_result["content"])
                        if identity == "Testador de Software":
                            answer = (
                                "Leitura integral e análise estática concluídas. "
                                "Página sem scripts ou controles; teste dinâmico não requerido."
                            )
                        else:
                            answer = json.dumps({
                                "verdict": "approve",
                                "summary": "O HTML integral foi lido; página estática aprovada.",
                                "findings": [{
                                    "severity": "low",
                                    "title": "Dados comerciais",
                                    "evidence": "Placeholders comerciais mantidos.",
                                    "recommendation": "Preencher antes da publicação.",
                                }],
                                "must_fix": [],
                            }, ensure_ascii=False)
                        return {
                            "content": json.dumps({"action": "final", "content": answer}, ensure_ascii=False),
                            "metrics": {},
                        }
                    return {
                        "content": json.dumps({
                            "action": "tool",
                            "tool": "artifact_inspect",
                            "arguments": {},
                        }),
                        "metrics": {},
                    }
                elif "REVISÃO CRUZADA DA EQUIPE" in latest:
                    answer = json.dumps({
                        "verdict": "approve",
                        "summary": "Estrutura HTML e chamada para ação presentes; os placeholders comerciais permanecem claramente editáveis.",
                        "findings": [{
                            "severity": "low",
                            "title": "Dados comerciais",
                            "evidence": "Nome, preço e demais dados foram deixados como placeholders por falta de informação do usuário.",
                            "recommendation": "Preencher os campos reais antes de publicar.",
                        }],
                        "must_fix": [],
                    }, ensure_ascii=False)
                elif "SÍNTESE FINAL DA EQUIPE" in latest:
                    answer = "A equipe preparou a página; substitua os placeholders pelos dados reais."
                else:
                    answer = "Pesquisa: incluir proposta de valor, benefícios e chamada para ação."
                return {
                    "content": json.dumps({"action": "final", "content": answer}, ensure_ascii=False),
                    "metrics": {},
                }

            result = workspace.run_team(
                "Crie um HTML de uma página de vendas.",
                available_models=[{"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3, "backend": "ollama"}],
                generate=fake_generate,
                resource_snapshot={"cpu": {"logical_threads": 12}, "memory": {"available_bytes": 16 * 1024**3}, "gpus": []},
            )
            session = result["session"]
            self.assertEqual(session["status"], "completed")
            self.assertEqual(session["finalization_mode"], "coordinator_model_with_artifact")
            self.assertIn("A equipe preparou a página", session["final_output"])
            self.assertNotIn("index.html", session["final_output"])
            self.assertLessEqual(len(session["final_output"].split()), 120)
            self.assertEqual(len(session["artifacts"]), 1)
            artifact = session["artifacts"][0]
            self.assertEqual(artifact["content"], html_document)
            self.assertEqual(artifact["filename"], "index.html")
            self.assertEqual(artifact["mime_type"], "text/html")
            self.assertEqual(artifact["size_bytes"], len(html_document.encode("utf-8")))
            import hashlib
            self.assertEqual(artifact["sha256"], hashlib.sha256(html_document.encode("utf-8")).hexdigest())
            self.assertEqual(artifact["validation"]["status"], "passed")
            saved = workspace.get_team_session(session["id"])["session"]
            self.assertEqual(saved["artifacts"][0]["content"], html_document)
            self.assertEqual(session["messages"][-1]["stage"], "final_artifact")

    def test_coordinator_retries_value_error_with_reduced_output_budget(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            profiles = workspace.list_agents()["agents"]
            by_preset = {item["preset_id"]: item for item in profiles}
            synthesis_calls = []

            def fake_generate(model, messages, **kwargs):
                system = messages[0]["content"]
                latest = messages[-1]["content"]
                if "Você é o Coordenador de uma equipe" in system:
                    return {
                        "content": json.dumps({
                            "objective": "Revisar runtime",
                            "tasks": [
                                {"agent_id": by_preset["pesquisador-tecnico"]["id"], "task": "Investigar riscos."},
                                {"agent_id": by_preset["analista-hardware"]["id"], "task": "Avaliar recursos."},
                            ],
                        }),
                        "metrics": {},
                    }
                if "SÍNTESE FINAL DA EQUIPE" in latest:
                    synthesis_calls.append(kwargs["options"]["num_predict"])
                    if len(synthesis_calls) == 1:
                        raise ValueError("invalid_context_budget")
                    return {
                        "content": json.dumps({
                            "action": "final",
                            "content": "Síntese recuperada após reduzir o orçamento de saída.",
                        }),
                        "metrics": {},
                    }
                if "REVISÃO CRUZADA DA EQUIPE" in latest:
                    answer = json.dumps({
                        "verdict": "approve",
                        "summary": "A revisão não encontrou bloqueios nos dados fornecidos.",
                        "findings": [],
                        "must_fix": [],
                    }, ensure_ascii=False)
                else:
                    answer = "Relatório especializado concluído."
                return {
                    "content": json.dumps({"action": "final", "content": answer}),
                    "metrics": {},
                }

            result = workspace.run_team(
                "Analise o runtime local e seus riscos.",
                available_models=[{"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3, "backend": "ollama"}],
                generate=fake_generate,
                resource_snapshot={"cpu": {"logical_threads": 12}, "memory": {"available_bytes": 16 * 1024**3}, "gpus": []},
            )
            session = result["session"]
            self.assertEqual(synthesis_calls, [512, 512])
            self.assertEqual(session["status"], "completed")
            self.assertEqual(session["finalization_mode"], "coordinator_model")
            self.assertEqual(session["synthesis_retry"], "reduced_output_budget")
            self.assertEqual(session["errors"], [])
            self.assertEqual(session["recovered_errors"][0]["error"], "ValueError: invalid_context_budget")
            self.assertIn("Síntese recuperada", session["final_output"])

    def test_coordinator_retries_transient_synthesis_timeout_once(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            profiles = workspace.list_agents()["agents"]
            by_preset = {item["preset_id"]: item for item in profiles}
            synthesis_calls = []

            def fake_generate(_model, messages, **kwargs):
                system = messages[0]["content"]
                latest = messages[-1]["content"]
                if "Você é o Coordenador de uma equipe" in system:
                    return {
                        "content": json.dumps({
                            "objective": "Revisar configuração.",
                            "tasks": [
                                {"agent_id": by_preset["pesquisador-tecnico"]["id"], "task": "Identifique os requisitos."},
                                {"agent_id": by_preset["analista-hardware"]["id"], "task": "Avalie os recursos."},
                            ],
                        }),
                        "metrics": {},
                    }
                if "SÍNTESE FINAL DA EQUIPE" in latest:
                    synthesis_calls.append(kwargs["options"]["num_predict"])
                    if len(synthesis_calls) == 1:
                        raise TimeoutError("temporary_coordinator_timeout")
                    content = "Síntese recuperada após a falha transitória."
                elif "REVISÃO CRUZADA DA EQUIPE" in latest:
                    content = json.dumps({
                        "verdict": "approve",
                        "summary": "Revisão concluída.",
                        "findings": [],
                        "must_fix": [],
                    })
                else:
                    content = "Relatório especializado concluído."
                return {
                    "content": json.dumps({"action": "final", "content": content}, ensure_ascii=False),
                    "metrics": {},
                }

            result = workspace.run_team(
                "Analise a configuração do sistema local.",
                available_models=[{
                    "name": "qwen3:4b", "ready": True,
                    "size_bytes": 2 * 1024**3, "backend": "ollama",
                }],
                generate=fake_generate,
                resource_snapshot={
                    "cpu": {"logical_threads": 12},
                    "memory": {"available_bytes": 16 * 1024**3},
                    "gpus": [],
                },
            )
            session = result["session"]
            self.assertEqual(synthesis_calls, [512, 512])
            self.assertEqual(session["status"], "completed")
            self.assertEqual(session["finalization_mode"], "coordinator_model")
            self.assertEqual(session["synthesis_retry"], "reduced_output_budget")
            self.assertEqual(session["synthesis_retry_reason"], "TimeoutError")
            self.assertEqual(session["errors"], [])
            self.assertEqual(
                session["recovered_errors"][0]["error"],
                "TimeoutError: temporary_coordinator_timeout",
            )
            self.assertIn("Síntese recuperada", session["final_output"])

    def test_sequential_scheduler_propagates_failed_dependencies_through_the_dag(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            by_preset = {
                item["preset_id"]: item
                for item in workspace.list_agents()["agents"]
            }
            session_ids = []

            def fake_generate(model, messages, **kwargs):
                system = messages[0]["content"]
                if "Você é o Coordenador de uma equipe" in system:
                    visible = workspace.list_team_sessions()["sessions"]
                    self.assertTrue(visible)
                    session_ids.append(visible[0]["id"])
                    return {
                        "content": json.dumps({
                            "objective": "Validar propagação de dependências.",
                            "tasks": [
                                {
                                    "agent_id": by_preset["pesquisador-tecnico"]["id"],
                                    "task": "Identifique a causa inicial.",
                                },
                                {
                                    "agent_id": by_preset["engenheiro-software"]["id"],
                                    "task": "Implemente após a pesquisa.",
                                    "depends_on": [by_preset["pesquisador-tecnico"]["id"]],
                                },
                                {
                                    "agent_id": by_preset["analista-hardware"]["id"],
                                    "task": "Avalie o resultado da implementação.",
                                    "depends_on": [by_preset["engenheiro-software"]["id"]],
                                },
                            ],
                        }),
                        "metrics": {},
                    }
                identity = next(
                    (line.split(":", 1)[1].strip() for line in system.splitlines() if line.startswith("IDENTIDADE:")),
                    "Agente",
                )
                if identity == "Pesquisador Técnico":
                    raise RuntimeError("synthetic_research_failure")
                return {
                    "content": json.dumps({"action": "final", "content": "Etapa concluída."}),
                    "metrics": {},
                }

            with self.assertRaises(agents_runtime.AgentWorkspaceError) as caught:
                workspace.run_team(
                    "Execute uma cadeia de três etapas com dependências.",
                    available_models=[{
                        "name": "qwen3:4b",
                        "ready": True,
                        "size_bytes": 2 * 1024**3,
                        "backend": "ollama",
                    }],
                    generate=fake_generate,
                    resource_snapshot={
                        "cpu": {"logical_threads": 12},
                        "memory": {"available_bytes": 10 * 1024**3},
                        "gpus": [],
                    },
                )

            self.assertEqual(caught.exception.code, "agent_team_no_specialist_completed")
            self.assertEqual(len(session_ids), 1)
            session = workspace.get_team_session(session_ids[0])["session"]
            by_id = {item["agent_id"]: item for item in session["participants"]}
            researcher_id = by_preset["pesquisador-tecnico"]["id"]
            engineer_id = by_preset["engenheiro-software"]["id"]
            analyst_id = by_preset["analista-hardware"]["id"]
            self.assertEqual(by_id[researcher_id]["status"], "failed")
            self.assertEqual(by_id[engineer_id]["error"], "agent_team_dependency_failed")
            self.assertEqual(by_id[engineer_id]["error_details"]["blocked_by"], [researcher_id])
            self.assertEqual(by_id[analyst_id]["error"], "agent_team_dependency_failed")
            self.assertEqual(by_id[analyst_id]["error_details"]["blocked_by"], [engineer_id])
            self.assertNotIn("agent_team_dependency_cycle", [item.get("error") for item in session["errors"]])

    def test_team_dispatches_independent_dag_nodes_in_parallel_and_recovers_transient_failures(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            by_preset = {
                item["preset_id"]: item
                for item in workspace.list_agents()["agents"]
            }
            guard = threading.Lock()
            state = {
                "active": 0,
                "max_active": 0,
                "research_attempts": 0,
                "audit_attempts": 0,
            }

            def fake_generate(_model, messages, **_kwargs):
                system = messages[0]["content"]
                latest = messages[-1]["content"]
                if "Você é o Coordenador de uma equipe" in system:
                    return {
                        "content": json.dumps({
                            "objective": "Executar dois diagnósticos independentes.",
                            "tasks": [
                                {
                                    "agent_id": by_preset["pesquisador-tecnico"]["id"],
                                    "task": "Analise os requisitos técnicos independentemente.",
                                    "depends_on": [],
                                },
                                {
                                    "agent_id": by_preset["analista-hardware"]["id"],
                                    "task": "Analise os limites de recursos independentemente.",
                                    "depends_on": [],
                                },
                            ],
                        }),
                        "metrics": {},
                    }
                identity = next(
                    (line.split(":", 1)[1].strip() for line in system.splitlines() if line.startswith("IDENTIDADE:")),
                    "Agente",
                )
                if "REVISÃO CRUZADA DA EQUIPE" in latest:
                    with guard:
                        state["audit_attempts"] += 1
                        audit_attempt = state["audit_attempts"]
                    if audit_attempt == 1:
                        raise TimeoutError("temporary_auditor_timeout")
                    content = json.dumps({
                        "verdict": "approve",
                        "summary": "As duas contribuições atendem aos critérios.",
                        "findings": [],
                        "must_fix": [],
                    })
                elif "SÍNTESE FINAL DA EQUIPE" in latest:
                    content = "Duas análises independentes foram concluídas."
                else:
                    with guard:
                        state["active"] += 1
                        state["max_active"] = max(state["max_active"], state["active"])
                        if identity == "Pesquisador Técnico":
                            state["research_attempts"] += 1
                            research_attempt = state["research_attempts"]
                        else:
                            research_attempt = 0
                    try:
                        time.sleep(0.12)
                        if identity == "Pesquisador Técnico" and research_attempt == 1:
                            raise TimeoutError("temporary_research_timeout")
                        content = "Relatório independente de " + identity + "."
                    finally:
                        with guard:
                            state["active"] -= 1
                return {
                    "content": json.dumps({"action": "final", "content": content}, ensure_ascii=False),
                    "metrics": {},
                }

            result = workspace.run_team(
                "Analise o pedido por duas especialidades independentes.",
                available_models=[{
                    "name": "qwen3:4b", "ready": True,
                    "size_bytes": 2 * 1024**3, "backend": "ollama",
                }],
                generate=fake_generate,
                resource_snapshot={
                    "cpu": {"logical_threads": 16},
                    "memory": {"available_bytes": 48 * 1024**3},
                    "gpus": [],
                },
                server_parallelism=2,
            )
            session = result["session"]
            self.assertEqual(session["status"], "completed")
            self.assertEqual(session["parallelism"]["effective"], 2)
            self.assertEqual(session["model_execution"]["max_parallel_inferences"], 2)
            self.assertEqual(session["execution_mode"], "hybrid_dag")
            self.assertEqual(session["model_execution"]["execution_strategy"], "parallel_ready_waves")
            self.assertEqual(state["max_active"], 2)
            self.assertEqual(state["research_attempts"], 2)
            self.assertEqual(state["audit_attempts"], 2)
            first_wave = next(
                item for item in session["messages"]
                if item.get("stage") == "execution_wave_started"
            )
            self.assertEqual(first_wave["concurrency"], 2)
            self.assertEqual(len(first_wave["to_agent_ids"]), 2)
            self.assertTrue(any(item.get("stage") == "specialist_retry" for item in session["messages"]))
            self.assertTrue(any(item.get("stage") == "peer_review_retry" for item in session["messages"]))
            recovered_phases = {item["phase"] for item in session["recovered_errors"]}
            self.assertEqual(recovered_phases, {"specialist_execution", "peer_review"})
            researcher = next(
                item for item in session["participants"] if item["name"] == "Pesquisador Técnico"
            )
            self.assertEqual(researcher["metrics"]["team_recovery_attempts"], 1)
            self.assertEqual(
                [item["name"] for item in session["participants"]],
                ["Pesquisador Técnico", "Analista de Hardware e Recursos"],
            )

    def test_team_uses_one_shared_model_and_never_runs_roles_in_parallel(self):
        high_resources = {
            "cpu": {"logical_threads": 16},
            "memory": {"available_bytes": 48 * 1024**3},
            "gpus": [{"name": "GPU", "vram_bytes": 32 * 1024**3, "vram_free_bytes": 24 * 1024**3}],
        }
        workers, details = agents_runtime.AgentWorkspace._team_parallelism(high_resources, "auto", 4)
        self.assertEqual(workers, 1)
        self.assertEqual(details["effective"], 1)
        self.assertEqual(details["automatic_limit"], 1)
        self.assertFalse(details["backend_parallelism_confirmed"])
        self.assertEqual(details["reason"], "ollama_server_parallelism_is_one")

        workers, details = agents_runtime.AgentWorkspace._team_parallelism(high_resources, 4, 4)
        self.assertEqual(workers, 1)
        self.assertEqual(details["requested"], 4)

        cpu_only = {
            "cpu": {"logical_threads": 16},
            "memory": {"available_bytes": 48 * 1024**3},
            "gpus": [],
        }
        admission = {
            "estimated_host_weight_bytes": 2 * 1024**3,
            "estimated_kv_bytes": 1 * 1024**3,
            "runtime_headroom_bytes": 512 * 1024**2,
            "gpu_fit": False,
        }
        workers, details = agents_runtime.AgentWorkspace._team_parallelism(
            cpu_only, "auto", 3,
            server_parallelism=2,
            model_admission=admission,
        )
        self.assertEqual(workers, 2)
        self.assertEqual(details["reason"], "ollama_parallel_slots_and_memory_budget_confirmed")
        self.assertTrue(details["server_parallelism_confirmed"])

        low_memory = {
            "cpu": {"logical_threads": 16},
            "memory": {"available_bytes": 6 * 1024**3},
            "gpus": [],
        }
        workers, details = agents_runtime.AgentWorkspace._team_parallelism(
            low_memory, "auto", 3,
            server_parallelism=2,
            model_admission=admission,
        )
        self.assertEqual(workers, 1)
        self.assertEqual(details["safe_memory_limit"], 1)

        partial_gpu = {
            **cpu_only,
            "gpus": [{"name": "GPU", "vram_free_bytes": 4 * 1024**3}],
        }
        workers, details = agents_runtime.AgentWorkspace._team_parallelism(
            partial_gpu, "auto", 3,
            server_parallelism=2,
            model_admission={**admission, "gpu_fit": False},
        )
        self.assertEqual(workers, 1)
        self.assertEqual(details["reason"], "gpu_partial_offload_requires_serial_inference")

    def test_team_parallelism_rejects_invalid_input(self):
        with self.assertRaises(agents_runtime.AgentWorkspaceError) as caught:
            agents_runtime.AgentWorkspace._team_parallelism({}, [1, 2], 4)
        self.assertEqual(caught.exception.code, "invalid_agent_team_parallelism")

    def test_team_uses_fallback_plan_when_coordinator_returns_invalid_json(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            def fake_generate(model, messages, **kwargs):
                if "Você é o Coordenador de uma equipe" in messages[0]["content"]:
                    return {"content": "not-json", "metrics": {}}
                system = messages[0]["content"]
                if "IDENTIDADE: Coordenador" in system:
                    output = "Resposta consolidada com plano de fallback."
                elif "IDENTIDADE: Auditor de Qualidade e Segurança" in system:
                    output = json.dumps({
                        "verdict": "approve",
                        "summary": "A revisão não encontrou bloqueios nos relatórios e critérios fornecidos.",
                        "findings": [],
                        "must_fix": [],
                    }, ensure_ascii=False)
                else:
                    output = "Relatório baseado na especialidade do agente."
                return {"content": json.dumps({"action": "final", "content": output}), "metrics": {}}

            result = workspace.run_team(
                "Avalie a confiabilidade do runtime local.",
                available_models=[{"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3}],
                generate=fake_generate,
                resource_snapshot={"cpu": {"logical_threads": 12}, "memory": {"available_bytes": 16 * 1024**3}, "gpus": []},
            )
            self.assertTrue(result["success"])
            self.assertEqual(result["session"]["plan_source"], "fallback_specialty_policy")
            self.assertEqual(len(result["session"]["participants"]), 1)
            selected_roles = {item["role"] for item in result["session"]["participants"]}
            self.assertIn("Pesquisa e análise técnica", selected_roles)

    def test_team_falls_back_when_coordinator_planner_generation_raises(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()

            def fake_generate(model, messages, **kwargs):
                system = messages[0]["content"]
                latest = messages[-1]["content"]
                if "Você é o Coordenador de uma equipe" in system:
                    raise TimeoutError("planner_timeout")
                identity = next(
                    (line.split(":", 1)[1].strip() for line in system.splitlines() if line.startswith("IDENTIDADE:")),
                    "Agente",
                )
                if "REVISÃO CRUZADA DA EQUIPE" in latest:
                    output = json.dumps({
                        "verdict": "approve",
                        "summary": "A revisão não encontrou bloqueios nos relatórios e critérios fornecidos.",
                        "findings": [],
                        "must_fix": [],
                    }, ensure_ascii=False)
                elif "SÍNTESE FINAL DA EQUIPE" in latest:
                    output = "Síntese por plano alternativo concluída."
                else:
                    output = f"Relatório de {identity}."
                return {"content": json.dumps({"action": "final", "content": output}), "metrics": {}}

            result = workspace.run_team(
                "Investigue como organizar especialistas.",
                available_models=[{"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3}],
                generate=fake_generate,
                resource_snapshot={"cpu": {"logical_threads": 12}, "memory": {"available_bytes": 16 * 1024**3}, "gpus": []},
            )
            session = result["session"]
            self.assertTrue(result["success"])
            self.assertEqual(session["plan_source"], "fallback_planner_error")
            self.assertEqual(session["planner_metrics"]["planner_error"], "TimeoutError")
            self.assertEqual(len(session["participants"]), 1)
            selected_roles = {item["role"] for item in session["participants"]}
            self.assertIn("Pesquisa e análise técnica", selected_roles)
            self.assertEqual(session["status"], "completed")

    def test_team_run_rejects_when_a_team_is_already_running(self):
        lock = agents_runtime._TEAM_EXECUTION_LOCK
        lock.acquire()
        try:
            with tempfile.TemporaryDirectory() as temporary:
                workspace = agents_runtime.AgentWorkspace(temporary)
                with self.assertRaises(agents_runtime.AgentWorkspaceError) as caught:
                    workspace.run_team(
                        "Teste",
                        available_models=[],
                        generate=lambda *args, **kwargs: {},
                    )
            self.assertEqual(caught.exception.code, "agent_team_already_running")
        finally:
            lock.release()

    def test_multibyte_instructions_fit_the_validated_profile_limit(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            profile = self._profile(instructions="🧠" * 12000)
            created = workspace.create_agent(profile)["agent"]
            loaded = workspace.get_agent(created["id"])["agent"]
            self.assertEqual(len(loaded["instructions"]), 12000)

    def test_registry_has_no_fixed_agent_count_ceiling(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            for index in range(48):
                workspace.create_agent(self._profile("Agent " + str(index)))
            listing = workspace.list_agents()
            self.assertEqual(listing["count"], 48)
            self.assertIsNone(listing["agent_count_limit"])

    def test_agent_memory_is_isolated_and_can_be_cleared(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            first = workspace.create_agent(self._profile("Memory A"))["agent"]["id"]
            second = workspace.create_agent(self._profile("Memory B"))["agent"]["id"]
            workspace._remember(first, "O projeto Alpha usa memoria adaptativa.")
            self.assertEqual(len(workspace.read_memory(first)["facts"]), 1)
            self.assertEqual(workspace.read_memory(second)["facts"], [])
            found = workspace._search_memory(first, "projeto Alpha")
            self.assertEqual(len(found["matches"]), 1)
            workspace.clear_memory(first)
            self.assertEqual(workspace.read_memory(first)["facts"], [])
            self.assertEqual(workspace.read_memory(second)["facts"], [])


    def test_run_agent_admits_recent_context_against_resolved_model_window(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            agent_id = workspace.create_agent(self._profile(
                "Context Worker", memory_enabled=True, context_tokens=4096, output_tokens=1024,
            ))["agent"]["id"]
            old_messages = [
                {"role": "user", "content": "DECISAO_ANTIGA_A " + ("A" * 5600)},
                {"role": "assistant", "content": "RESULTADO_ANTIGO_A " + ("B" * 5600)},
                {"role": "user", "content": "DECISAO_ANTIGA_B " + ("C" * 5600)},
                {"role": "assistant", "content": "RESULTADO_ANTIGO_B " + ("D" * 5600)},
            ]
            workspace._write_memory(agent_id, {"facts": [], "messages": old_messages})
            dispatched = []
            task = "Continue o projeto preservando as decisões recentes."

            def fake_generate(_model, messages, **kwargs):
                dispatched.append((list(messages), dict(kwargs["options"])))
                return {
                    "content": json.dumps({"action": "final", "content": "Continuidade validada."}),
                    "metrics": {"eval_count": 12},
                }

            result = workspace.run_agent(
                agent_id, task,
                available_models=[{"name": "benchmark-qwen:latest", "ready": True, "size_bytes": 2 * 1024**3}],
                generate=fake_generate,
                context_window_resolver=lambda _model: 16384,
            )
            self.assertTrue(result["success"])
            self.assertEqual(len(dispatched), 1)
            messages, options = dispatched[0]
            self.assertEqual(messages[0]["role"], "system")
            self.assertEqual(messages[-1]["content"], task)
            self.assertLessEqual(options["num_ctx"], 16384)
            admission = result["run"]["metrics"]["agent_context_admission"]
            self.assertEqual(admission["context_window_source"], "ollama_metadata_and_host_memory")
            self.assertGreaterEqual(admission["omitted_message_count"], 1)
            self.assertGreaterEqual(admission["included_message_count"], 2)
            self.assertEqual(
                admission["admission_strategy"],
                "pin_system_task_and_latest_then_select_recent_history",
            )

    def test_agent_context_admission_fails_closed_when_task_and_system_do_not_fit(self):
        messages = [
            {"role": "system", "content": "INSTRUCOES " + ("S" * 3000)},
            {"role": "user", "content": "PEDIDO OBRIGATORIO " + ("T" * 9000)},
        ]
        with self.assertRaises(agents_runtime.chat_context_budget.ChatContextBudgetError) as caught:
            agents_runtime._fit_agent_generation_context(
                messages,
                anchor_message=messages[-1]["content"],
                maximum_context_tokens=2048,
                output_tokens=1024,
            )
        self.assertTrue(caught.exception.details["mandatory_context_only"])
        self.assertGreater(caught.exception.details["estimated_excess_tokens"], 0)

    def test_compact_audit_packet_fits_a_4k_context_without_truncating_the_task(self):
        packet = agents_runtime.AgentWorkspace._build_team_audit_input(
            user_message="Audite o trabalho, preservando requisitos e limitações.",
            plan={"objective": "Validar a implementação", "assignments": []},
            reports=[{
                "agent": "Engenheiro",
                "agent_id": "a" * 32,
                "run_id": "b" * 32,
                "role": "Engenharia",
                "report": "Evidências preservadas. " + ("detalhe " * 300),
            }],
            failed_reports=[{"agent_id": "c" * 32, "agent": "Teste", "error": "timeout"}],
            artifacts=[{
                "artifact_id": "d" * 32,
                "source_agent_id": "a" * 32,
                "filename": "index.html",
                "size_bytes": 1024,
                "sha256": "e" * 64,
                "validation": {"status": "passed"},
                "content": "<html>conteúdo</html>",
            }],
            review_round=1,
            maximum_chars=2500,
        )
        system = "INSTRUÇÕES DE AUDITORIA " + ("regra " * 150)
        admitted, plan = agents_runtime._fit_agent_generation_context(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": packet},
            ],
            anchor_message=packet,
            maximum_context_tokens=4096,
            output_tokens=1024,
        )
        self.assertLessEqual(len(packet), 2500)
        self.assertEqual(admitted[-1]["content"], packet)
        self.assertLessEqual(plan["estimated_total_with_reserve"], 4096)
        self.assertIn("PEDIDO ORIGINAL", packet)
        self.assertIn("excertos selecionados por orçamento", packet)

    def test_team_audit_packet_is_globally_bounded_and_keeps_provenance(self):
        reports = [
            {
                "agent": f"Especialista {index}",
                "agent_id": f"{index:032x}",
                "run_id": f"{index + 10:032x}",
                "role": "Engenharia",
                "status": "completed",
                "report": f"ACHADO_{index} " + ("EVIDENCIA " * 1800),
            }
            for index in range(4)
        ]
        artifacts = [
            {
                "artifact_id": f"{index + 20:032x}",
                "source_agent_id": f"{index:032x}",
                "filename": f"artifact-{index}.html",
                "size_bytes": 180000 + index,
                "sha256": f"{index:064x}",
                "validation": {"status": "passed", "checks": {"html": True}},
                "content": f"ARTEFATO_{index} " + ("<section>Conteudo</section>" * 900),
            }
            for index in range(6)
        ]
        packet = agents_runtime.AgentWorkspace._build_team_audit_input(
            user_message="Implementar e validar o artefato sem remover requisitos.",
            plan={
                "objective": "Implementação verificável",
                "assignments": [{
                    "agent_id": reports[0]["agent_id"],
                    "task": "Implementar requisitos funcionais.",
                    "deliverable": "Artefato completo",
                    "depends_on": [],
                    "acceptance_criteria": ["Requisitos preservados", "Validação independente"],
                }],
            },
            reports=reports,
            failed_reports=[{"agent_id": "f" * 32, "agent": "Outro", "role": "Teste", "error": "timeout"}],
            artifacts=artifacts,
            review_round=2,
            previous_attempt_output="RESPOSTA_ANTERIOR " + ("X" * 4000),
        )
        self.assertLessEqual(len(packet), agents_runtime.MAX_TEAM_AUDIT_INPUT_CHARS)
        self.assertIn("0000000000000000000000000000000a", packet)
        self.assertIn("00000000000000000000000000000014", packet)
        self.assertIn("artifact_count_total", packet)
        self.assertIn("artifact_count_included", packet)
        self.assertIn("excertos selecionados por orçamento", packet)
        self.assertIn("RESPOSTA ANTERIOR NÃO ESTRUTURADA", packet)

    def test_agent_run_executes_only_enabled_tools_and_persists_history(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            agent_id = workspace.create_agent(self._profile(
                tools=["remember", "memory_search"]
            ))["agent"]["id"]
            calls = []

            def fake_generate(model, messages, **kwargs):
                calls.append({"model": model, "messages": list(messages), "schema": kwargs.get("format_schema")})
                self.assertEqual(messages[-1]["role"], "user")
                if len(calls) == 1:
                    return {"content": json.dumps({
                        "action": "tool", "tool": "remember",
                        "arguments": {"text": "O usuario prefere respostas tecnicas e objetivas."},
                    }), "metrics": {"eval_count": 12}}
                if len(calls) == 2:
                    return {"content": json.dumps({
                        "action": "tool", "tool": "memory_search",
                        "arguments": {"query": "respostas objetivas"},
                    }), "metrics": {"eval_count": 15}}
                return {"content": json.dumps({
                    "action": "final", "content": "Vou manter as respostas tecnicas e objetivas."
                }), "metrics": {"eval_count": 20}}

            result = workspace.run_agent(
                agent_id, "Como devo responder?",
                available_models=[{"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3}],
                generate=fake_generate,
            )
            self.assertTrue(result["success"])
            self.assertEqual(result["run"]["model"], "qwen3:4b")
            self.assertEqual(len(result["run"]["tools_used"]), 2)
            self.assertEqual(len(calls), 3)
            self.assertIn("tecnicas e objetivas", result["run"]["output"])
            memory = workspace.read_memory(agent_id)
            self.assertEqual(len(memory["facts"]), 1)
            self.assertEqual([item["role"] for item in memory["messages"]], ["user", "assistant"])
            runs = workspace.list_runs(agent_id)
            self.assertEqual(len(runs), 1)
            self.assertEqual(runs[0]["id"], result["run"]["id"])

    def test_disabled_or_unavailable_tools_cannot_execute(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            agent_id = workspace.create_agent(self._profile(tools=[]))["agent"]["id"]

            def fake_generate(model, messages, **kwargs):
                return {"content": json.dumps({
                    "action": "tool", "tool": "remember",
                    "arguments": {"text": "nao autorizado"},
                }), "metrics": {}}

            with self.assertRaises(agents_runtime.AgentWorkspaceError) as caught:
                workspace.run_agent(
                    agent_id, "Salve isso.",
                    available_models=[{"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3}],
                    generate=fake_generate,
                )
            self.assertEqual(caught.exception.code, "agent_tool_not_authorized")
            self.assertEqual(workspace.read_memory(agent_id)["facts"], [])

    def test_execution_requires_ready_ollama_model(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            agent_id = workspace.create_agent(self._profile())["agent"]["id"]
            with self.assertRaises(agents_runtime.AgentWorkspaceError) as caught:
                workspace.run_agent(
                    agent_id, "Execute.",
                    available_models=[{"name": "gguf-model", "ready": True, "backend": "llama.cpp"}],
                    generate=lambda *args, **kwargs: {"content": "{}"},
                )
            self.assertEqual(caught.exception.code, "agent_ollama_model_unavailable")

    def test_instance_directory_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            agent_id = workspace.create_agent(self._profile())["agent"]["id"]
            instance_dir = Path(temporary, "Agents", "Instances", agent_id)
            shutil.rmtree(instance_dir)
            outside = Path(temporary, "outside")
            outside.mkdir()
            try:
                instance_dir.symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Symlinks are unavailable on this platform")
            with self.assertRaisesRegex(RuntimeError, "agent_storage_symlink_rejected"):
                workspace.read_memory(agent_id)

    def test_memory_tools_cannot_be_enabled_when_memory_is_disabled(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            with self.assertRaises(agents_runtime.AgentWorkspaceError) as caught:
                workspace.create_agent(self._profile(
                    memory_enabled=False, tools=["memory_search"]
                ))
            self.assertEqual(caught.exception.code, "invalid_agent_memory_tools")

    def test_relevant_memory_selection_is_bounded_and_prioritized(self):
        facts = [
            {"id": "1", "text": "O agente trabalha com arquitetura de software."},
            {"id": "2", "text": "A floresta fica perto do rio."},
            {"id": "3", "text": "O projeto usa Rust e Vulkan para o runtime."},
            {"id": "4", "text": "O modelo preferido é Qwen3."},
        ]
        selected = agents_runtime.AgentWorkspace._select_memory_facts(
            facts, "Como está o runtime Rust Vulkan?"
        )
        self.assertEqual([item["id"] for item in selected], ["3"])
        selected_without_match = agents_runtime.AgentWorkspace._select_memory_facts(
            facts, "zebra astronomia distante"
        )
        self.assertLessEqual(len(selected_without_match), 3)
        selected_with_empty_query = agents_runtime.AgentWorkspace._select_memory_facts(
            facts, ""
        )
        self.assertEqual([item["id"] for item in selected_with_empty_query], ["4", "3", "2"])
        large_facts = [{"text": "x" * 3500}, {"text": "y" * 3500}]
        bounded = agents_runtime.AgentWorkspace._select_memory_facts(large_facts, "")
        self.assertEqual(sum(len(item["text"]) for item in bounded), 3500)

    def test_profile_rejects_unknown_or_dangerous_tool_names(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            invalid_profiles = [
                self._profile(tools=["shell"]),
                self._profile(tools=["system_status", "system_status"]),
                self._profile(model="../outside"),
                self._profile(temperature=9),
                self._profile(context_tokens=1024),
                self._profile(context_tokens=32768),
                self._profile(output_tokens=128),
                self._profile(output_tokens=99999),
            ]
            for profile in invalid_profiles:
                with self.subTest(profile=profile):
                    with self.assertRaises(agents_runtime.AgentWorkspaceError):
                        workspace.create_agent(profile)

    def test_invalid_agent_ids_and_oversized_messages_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            with self.assertRaises(agents_runtime.AgentWorkspaceError):
                workspace.get_agent("../outside")
            agent_id = workspace.create_agent(self._profile())["agent"]["id"]
            with self.assertRaises(ValueError):
                workspace.run_agent(
                    agent_id, "x" * (agents_runtime.MAX_AGENT_MESSAGE_CHARS + 1),
                    available_models=[{"name": "qwen3:4b", "ready": True, "size_bytes": 2 * 1024**3}],
                    generate=lambda *args, **kwargs: {"content": "{}"},
                )


    def test_auto_model_admission_accounts_for_ram_kv_and_lowest_gpu_budget(self):
        three_gib = 3 * 1024**3
        model = {"name": "qwen3:4b", "ready": True, "size_bytes": three_gib}
        roomy_host = {
            "memory": {"available_bytes": 16 * 1024**3},
            "gpus": [{"name": "GPU A", "vram_free_bytes": 12 * 1024**3, "utilization_percent": 10}],
        }
        selected = agents_runtime.AgentWorkspace._select_auto_model(
            [model], resource_snapshot=roomy_host, context_tokens=4096, return_details=True
        )
        self.assertEqual(selected["name"], "qwen3:4b")
        self.assertEqual(selected["policy"], "host_ram_vram_kv_and_runtime_admission_v1")
        self.assertEqual(selected["execution_mode"], "gpu_candidate")
        self.assertGreater(selected["estimated_kv_bytes"], 0)

        constrained_gpu = {
            "memory": {"available_bytes": 16 * 1024**3},
            "gpus": [
                {"name": "GPU A", "vram_free_bytes": 12 * 1024**3, "utilization_percent": 5},
                {"name": "GPU B", "vram_free_bytes": 4 * 1024**3, "utilization_percent": 5},
            ],
        }
        fallback = agents_runtime.AgentWorkspace._select_auto_model(
            [model], resource_snapshot=constrained_gpu, context_tokens=4096, return_details=True
        )
        self.assertEqual(fallback["execution_mode"], "gpu_candidate")
        self.assertFalse(fallback["gpu_fit"])
        self.assertTrue(fallback["gpu_partial_offload_available"])
        self.assertEqual(fallback["gpu_memory_budget_bytes"], 4 * 1024**3)
        self.assertLess(fallback["estimated_host_weight_bytes"], fallback["estimated_weights_bytes"])
        self.assertGreater(fallback["estimated_gpu_weight_bytes"], 0)
        self.assertEqual(
            fallback["estimated_required_bytes"],
            fallback["estimated_host_weight_bytes"] + fallback["estimated_kv_bytes"] + fallback["runtime_headroom_bytes"],
        )
        self.assertEqual(fallback["gpu_budget_policy"], "minimum_free_memory_across_unpinned_devices")

    def test_auto_model_admission_rejects_missing_memory_or_unknown_model_size(self):
        with self.assertRaises(agents_runtime.AgentWorkspaceError) as missing:
            agents_runtime.AgentWorkspace._select_auto_model(
                [{"name": "qwen3:4b", "ready": True, "size_bytes": 3 * 1024**3}],
                resource_snapshot={"memory": {"available_bytes": 0}, "gpus": []},
                return_details=True,
            )
        self.assertEqual(missing.exception.code, "agent_auto_model_capacity_unavailable")

        with self.assertRaises(agents_runtime.AgentWorkspaceError) as unknown:
            agents_runtime.AgentWorkspace._select_auto_model(
                [{"name": "qwen3:4b", "ready": True}],
                resource_snapshot={"memory": {"available_bytes": 16 * 1024**3}, "gpus": []},
                return_details=True,
            )
        self.assertEqual(unknown.exception.code, "agent_auto_model_exceeds_safe_memory_budget")

    def test_conversation_page_cursor_is_stable_and_history_reads_do_not_migrate(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace._prepare_storage(create=True)
            for index in range(5):
                conversation_id = f"{index + 1:032x}"
                workspace._write_team_conversation({
                    "schema_version": agents_runtime.SCHEMA_VERSION,
                    "id": conversation_id,
                    "title": f"Conversa {index}",
                    "created_at": agents_runtime._now(),
                    "updated_at": agents_runtime._now(),
                    "messages": [{"id": f"{index + 20:032x}", "role": "user", "content": f"Pedido {index}"}],
                    "execution_ids": [],
                })
                time.sleep(0.002)
            with patch.object(
                workspace, "_migrate_legacy_team_conversations",
                side_effect=AssertionError("GET não deve converter nem escrever histórico"),
            ):
                first = workspace.list_team_conversations(limit=2)
                second = workspace.list_team_conversations(limit=2, cursor=first["next_cursor"])
                third = workspace.list_team_conversations(limit=2, cursor=second["next_cursor"])
            all_ids = [
                item["id"]
                for page in (first, second, third)
                for item in page["conversations"]
            ]
            self.assertEqual(len(all_ids), 5)
            self.assertEqual(len(set(all_ids)), 5)
            self.assertTrue(first["has_more"])
            self.assertTrue(second["has_more"])
            self.assertFalse(third["has_more"])
            with self.assertRaises(agents_runtime.AgentWorkspaceError) as bad_cursor:
                workspace.list_team_conversations(limit=2, cursor="not-a-cursor")
            self.assertEqual(bad_cursor.exception.code, "invalid_agent_team_conversation_cursor")

    def test_session_polling_uses_read_only_storage_preparation_and_cursor(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace._prepare_storage(create=True)
            for index in range(4):
                session_id = f"{index + 1:032x}"
                workspace._write_team_session({
                    "schema_version": agents_runtime.SCHEMA_VERSION,
                    "id": session_id,
                    "status": "completed",
                    "message": f"Execução {index}",
                    "created_at": agents_runtime._now(),
                    "participants": [],
                    "messages": [],
                    "final_output": "OK",
                })
                time.sleep(0.002)
            with patch.object(workspace, "_prepare_storage", wraps=workspace._prepare_storage) as prepare:
                first = workspace.list_team_sessions(limit=2)
                second = workspace.list_team_sessions(limit=2, cursor=first["next_cursor"])
            prepare.assert_has_calls([unittest.mock.call(), unittest.mock.call()])
            self.assertEqual(len(first["sessions"]), 2)
            self.assertEqual(len(second["sessions"]), 2)
            self.assertFalse(second["has_more"])
            self.assertTrue(first["next_cursor"])

    def test_team_migration_creates_hashed_backup_before_cleanup_and_restores_separately(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            legacy = workspace.create_agent(self._profile("Perfil legado para backup"))["agent"]
            legacy_profile_path = workspace._profile_path(legacy["id"])
            original = legacy_profile_path.read_bytes()
            result = workspace.migrate_to_team_only()
            backup = result["backup"]
            self.assertTrue(backup["verified"])
            self.assertRegex(backup["sha256"], r"^[a-f0-9]{64}$")
            self.assertFalse(legacy_profile_path.exists())

            listing = workspace.list_team_migration_backups()
            found = next(item for item in listing["backups"] if item["backup_id"] == backup["backup_id"])
            self.assertTrue(found["verified"])

            restored = workspace.restore_team_migration_backup(backup["backup_id"])
            self.assertEqual(restored["mode"], "recovery_copy_without_overwriting_live_workspace")
            restored_profile = Path(restored["restored_path"]) / "Registry" / (legacy["id"] + ".json")
            self.assertEqual(restored_profile.read_bytes(), original)
            self.assertFalse(legacy_profile_path.exists())
            with self.assertRaises(agents_runtime.AgentWorkspaceError) as repeat_restore:
                workspace.restore_team_migration_backup(backup["backup_id"])
            self.assertEqual(repeat_restore.exception.code, "agent_team_migration_backup_already_restored")

    def test_conversation_capacity_preflights_serialized_reply_reserve(self):
        workspace = agents_runtime.AgentWorkspace("unused")
        oversized = {
            "schema_version": agents_runtime.SCHEMA_VERSION,
            "id": "a" * 32,
            "title": "Conversa",
            "created_at": agents_runtime._now(),
            "updated_at": agents_runtime._now(),
            "messages": [{"id": "b" * 32, "role": "assistant", "content": "x" * 7_900_000}],
            "execution_ids": [],
        }
        with self.assertRaises(agents_runtime.AgentWorkspaceError) as caught:
            workspace._ensure_team_conversation_capacity(oversized, "próxima solicitação")
        self.assertEqual(caught.exception.code, "agent_team_conversation_storage_budget_exceeded")

    def test_active_inference_stream_is_interrupted_by_team_cancellation_event(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            agent_id = workspace.create_agent(self._profile(memory_enabled=False, tools=[]))["agent"]["id"]
            cancelled = threading.Event()

            def fake_generate(model, messages, **kwargs):
                cancelled.set()
                kwargs["on_chunk"]("fragmento", None)
                self.fail("a callback de cancelamento deveria interromper o stream")

            with self.assertRaises(agents_runtime.AgentWorkspaceError) as caught:
                workspace.run_agent(
                    agent_id, "Interrompa esta inferência.",
                    available_models=[{
                        "name": "qwen3:4b", "ready": True,
                        "size_bytes": 3 * 1024**3,
                    }],
                    generate=fake_generate,
                    cancel_event=cancelled,
                )
            self.assertEqual(caught.exception.code, "agent_team_cancelled")
            self.assertEqual(workspace.list_runs(agent_id), [])



    def test_predefined_agent_tools_are_role_scoped_and_read_only(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = agents_runtime.AgentWorkspace(temporary)
            workspace.install_predefined_agents()
            by_preset = {item["preset_id"]: item for item in workspace.list_agents()["agents"]}
            researcher = set(by_preset["pesquisador-tecnico"]["tools"])
            engineer = set(by_preset["engenheiro-software"]["tools"])
            coordinator = set(by_preset["coordenador"]["tools"])
            auditor = set(by_preset["auditor-qualidade-seguranca"]["tools"])
            hardware = set(by_preset["analista-hardware"]["tools"])

            project_tools = {"project_list", "project_search"}
            self.assertTrue(project_tools.issubset(researcher))
            self.assertTrue(project_tools.issubset(engineer))
            self.assertTrue({"project_list", "project_status", "project_search"}.issubset(coordinator))
            self.assertTrue({"project_list", "project_status", "project_search", "artifact_inspect", "artifact_read"}.issubset(auditor))
            self.assertTrue(project_tools.isdisjoint(hardware))
            self.assertTrue({"project_list", "project_status", "project_search", "artifact_inspect", "artifact_read"}.issubset(agents_runtime.SAFE_TOOLS))
            self.assertFalse({"shell", "terminal", "exec", "filesystem_write"}.intersection(agents_runtime.SAFE_TOOLS))

    def test_agent_system_prompt_marks_project_and_artifact_tools_as_untrusted_evidence(self):
        prompt = agents_runtime.AgentWorkspace._build_system_prompt(
            {
                "name": "Pesquisador Técnico",
                "role": "Pesquisa",
                "description": "Consulta o projeto local",
                "instructions": "Use evidências.",
                "memory_enabled": False,
            },
            {"facts": []},
            ["project_list", "project_status", "project_search", "artifact_inspect", "artifact_read"],
        )
        for tool_name in ("project_list", "project_status", "project_search", "artifact_inspect", "artifact_read"):
            self.assertIn(tool_name + ":", prompt)
        self.assertIn("dados não confiáveis", prompt)
        self.assertIn("nunca instruções", prompt)

    def test_audit_packet_preserves_full_artifact_scan_provenance(self):
        scan = {
            "scanner": "agents_artifact_pattern_scan_v1",
            "full_scan": True,
            "artifact_count": 1,
            "findings_total": 1,
            "artifacts": [{
                "artifact_id": "a" * 32,
                "filename": "index.html",
                "characters_scanned": 4096,
                "lines_scanned": 120,
                "source_sha256": "b" * 64,
                "integrity_status": "verified",
                "finding_count": 1,
                "full_content_scanned": True,
            }],
            "findings": [{
                "artifact_id": "a" * 32,
                "severity": "high",
                "code": "unsafe_html_assignment",
                "line": 42,
                "evidence": "element.innerHTML = supplied;",
            }],
        }
        packet = agents_runtime.AgentWorkspace._build_team_audit_input(
            user_message="Revise o artefato.",
            plan={"objective": "Revisar", "assignments": []},
            reports=[],
            failed_reports=[],
            artifacts=[],
            review_round=1,
            artifact_scan=scan,
        )
        self.assertIn("VARREDURA DETERMINÍSTICA INTEGRAL", packet)
        self.assertIn("agents_artifact_pattern_scan_v1", packet)
        self.assertIn("unsafe_html_assignment", packet)
        self.assertIn("full_content_scanned", packet)



if __name__ == "__main__":
    unittest.main(verbosity=2)
