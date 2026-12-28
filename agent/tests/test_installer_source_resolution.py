import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
INSTALLER = ROOT / "agent" / "install.sh"
SHA = "a" * 40


class InstallerSourceResolutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = INSTALLER.read_text(encoding="utf-8")
        cls.installer_source = source
        match = re.search(r"(?ms)^resolve_source_sha\(\) \{\n.*?^\}", source)
        if not match:
            raise AssertionError("resolve_source_sha() was not found in agent/install.sh")
        cls.function = match.group(0)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.function_file = self.root / "source-resolution.sh"
        self.function_file.write_text(self.function + "\n", encoding="utf-8")

    def tearDown(self):
        self.temporary.cleanup()

    def executable(self, name, content):
        path = self.bin / name
        path.write_text("#!/bin/sh\n" + content, encoding="utf-8")
        path.chmod(0o755)
        return path

    def run_resolver(self, source_ref="main", **extra_env):
        command = (
            'source "$1"; REPO_API="https://api.github.com/repos/kaio2571/IAlocal"; '
            'if resolve_source_sha "$2"; then printf "%s\\n" "$SOURCE_SHA"; '
            'else exit 19; fi'
        )
        env = os.environ.copy()
        env["PATH"] = str(self.bin) + os.pathsep + env.get("PATH", "/usr/bin:/bin")
        env.update({key: str(value) for key, value in extra_env.items()})
        return subprocess.run(
            [shutil.which("bash") or "/bin/bash", "-c", command, "test", str(self.function_file), source_ref],
            env=env, capture_output=True, text=True, timeout=15, check=False,
        )

    def test_agent_systemd_service_can_write_agent_registry_and_instances(self):
        source = self.installer_source
        service_block = source.split('cat > "$AGENT_SERVICE" <<EOF', 1)[1].split("\nEOF", 1)[0]
        read_write_line = next(
            (line for line in service_block.splitlines() if line.startswith("ReadWritePaths=")),
            "",
        )
        self.assertTrue(read_write_line, "Agent service must declare explicit writable paths")
        self.assertIn('"$AI_ROOT/Agents/Registry"', read_write_line)
        self.assertIn('"$AI_ROOT/Agents/Instances"', read_write_line)
        self.assertIn('"$AI_ROOT/Agents/Teams"', read_write_line)
        self.assertIn("ProtectSystem=strict", service_block)
        self.assertIn("ProtectHome=read-only", service_block)

    def test_agent_workspace_directories_are_created_before_systemd_sandbox_starts(self):
        source = self.installer_source
        workspace_setup = source.split(
            "# Create the shared workspace without moving or deleting any existing model weights.",
            1,
        )[1].split('log "Instalando o IAlocal Agent', 1)[0]
        self.assertIn('"$AI_ROOT/Agents/Registry"', workspace_setup)
        self.assertIn('"$AI_ROOT/Agents/Instances"', workspace_setup)
        self.assertIn('"$AI_ROOT/Agents/Teams"', workspace_setup)

    def test_agents_parent_is_private_before_agent_service_unit_is_started(self):
        source = self.installer_source
        mkdir_anchor = source.index("# Create the shared workspace without moving or deleting any existing model weights.")
        chmod_position = source.index('chmod 0700 "$AI_ROOT/Agents"', mkdir_anchor)
        verify_position = source.index('[[ "$AGENTS_MODE" == "700" ]]')
        service_position = source.index('cat > "$AGENT_SERVICE" <<EOF')
        self.assertLess(mkdir_anchor, chmod_position)
        self.assertLess(chmod_position, verify_position)
        self.assertLess(verify_position, service_position)
        self.assertIn('[[ ! -L "$AI_ROOT/Agents" ]]', source)
        self.assertIn('stat -c \'%a\' "$AI_ROOT/Agents"', source)

    def test_agents_parent_mode_is_checked_before_noop_chmod_is_skipped(self):
        source = self.installer_source
        start = source.index("# AgentWorkspace also enforces a private mode on the Agents parent itself.")
        end = source.index('log "Instalando o IAlocal Agent', start)
        block = source[start:end]
        self.assertIn('[[ ! -L "$AI_ROOT/Agents" ]]', block)
        self.assertIn('AGENTS_MODE="$(stat -c \'%a\' "$AI_ROOT/Agents"', block)
        self.assertIn('if [[ "$AGENTS_MODE" != "700" ]]; then', block)
        self.assertIn('chmod 0700 "$AI_ROOT/Agents"', block)
        self.assertIn('[[ "$AGENTS_MODE" == "700" ]] || fail', block)

    def test_agents_parent_is_not_added_to_agent_writable_sandbox(self):
        source = self.installer_source
        service_block = source.split('cat > "$AGENT_SERVICE" <<EOF', 1)[1].split("\nEOF", 1)[0]
        read_write_line = next(
            (line for line in service_block.splitlines() if line.startswith("ReadWritePaths=")),
            "",
        )
        self.assertIn('"$AI_ROOT/Agents/Registry"', read_write_line)
        self.assertIn('"$AI_ROOT/Agents/Instances"', read_write_line)
        self.assertIn('"$AI_ROOT/Agents/Teams"', read_write_line)
        self.assertNotIn('"$AI_ROOT/Agents"', read_write_line)
        self.assertIn("ProtectSystem=strict", service_block)

    def test_team_only_migration_runs_outside_sandbox_before_agent_service_start(self):
        source = self.installer_source
        migration_start = source.index("# Apply the one-time team-only workspace migration outside the Agent systemd sandbox.")
        migration_end = source.index("# Catalog installed models", migration_start)
        migration_block = source[migration_start:migration_end]
        service_unit_start = source.index('cat > "$AGENT_SERVICE" <<EOF')
        self.assertIn("systemctl --user stop ialocal-agent.service", migration_block)
        self.assertIn("from agents_runtime import AgentWorkspace", migration_block)
        self.assertIn("migrate_to_team_only()", migration_block)
        self.assertLess(migration_start, service_unit_start)
        service_block = source.split('cat > "$AGENT_SERVICE" <<EOF', 1)[1].split("\nEOF", 1)[0]
        read_write_line = next(line for line in service_block.splitlines() if line.startswith("ReadWritePaths="))
        self.assertNotIn('"$AI_ROOT/Agents"', read_write_line)

    def test_installer_stages_nested_manifest_modules_and_compiles_recursively(self):
        source = self.installer_source
        self.assertIn('destination="$STAGING_DIR/$module"', source)
        self.assertIn('mkdir -p "$(dirname "$destination")"', source)
        self.assertIn('python3 -m compileall -q "$STAGING_DIR"', source)
        self.assertIn('initializer = "/".join([*parts[:depth], "__init__.py"])', source)

    def test_git_transport_resolves_branch_without_calling_rest_api(self):
        self.executable("git", 'printf "%s\\trefs/heads/main\\n" "$TEST_SHA"\n')
        result = self.run_resolver(TEST_SHA=SHA)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), SHA)
        self.assertFalse((self.bin / "curl").exists())

    def test_rest_api_is_fallback_when_git_transport_is_unavailable(self):
        self.executable("git", "exit 2\n")
        self.executable("curl", (
            'while [ "$#" -gt 0 ]; do '
            'if [ "$1" = "--output" ]; then output="$2"; shift 2; else shift; fi; '
            'done\n'
            'printf "%s" "$TEST_CURL_BODY" > "$output"\n'
            'printf "%s" "$TEST_CURL_STATUS"\n'
        ))
        result = self.run_resolver(
            TEST_CURL_BODY='[{"sha":"' + SHA + '"}]',
            TEST_CURL_STATUS="200",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), SHA)

    def test_403_reports_api_message_and_fails_without_unpinned_download(self):
        self.executable("git", "exit 2\n")
        self.executable("curl", (
            'while [ "$#" -gt 0 ]; do '
            'if [ "$1" = "--output" ]; then output="$2"; shift 2; else shift; fi; '
            'done\n'
            'printf "%s" "$TEST_CURL_BODY" > "$output"\n'
            'printf "%s" "$TEST_CURL_STATUS"\n'
        ))
        result = self.run_resolver(
            TEST_CURL_BODY='{"message":"API rate limit exceeded"}',
            TEST_CURL_STATUS="403",
        )
        self.assertEqual(result.returncode, 19)
        self.assertIn("HTTP 403", result.stderr)
        self.assertIn("API rate limit exceeded", result.stderr)
        self.assertEqual(result.stdout.strip(), "")

    def test_full_commit_sha_is_accepted_without_network_lookup(self):
        result = self.run_resolver(SHA)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), SHA)


if __name__ == "__main__":
    unittest.main()
