import unittest
from pathlib import Path


class AgentSystemdStorageSandboxTests(unittest.TestCase):
    def test_agent_unit_allows_its_state_directory_without_disabling_home_protection(self):
        installer = Path(__file__).resolve().parents[1] / "install.sh"
        source = installer.read_text(encoding="utf-8")
        start = source.index('cat > "$AGENT_SERVICE" <<EOF')
        end = source.index("\nEOF", start)
        unit = source[start:end]

        self.assertIn("ProtectHome=read-only", unit)
        self.assertIn("StateDirectory=ialocal-agent", unit)
        self.assertIn('"$AI_ROOT/Agents/TeamConversations"', unit)
        self.assertIn('StateDirectoryMode=0700', unit)
        read_write = next(
            line for line in unit.splitlines()
            if line.startswith("ReadWritePaths=")
        )
        self.assertIn('"%S/ialocal-agent"', read_write)
        self.assertIn('"$AI_ROOT/Agents/TeamConversations"', read_write)
        self.assertIn('-"$HOME/.local/state/ialocal/agent-workspaces"', read_write)
        self.assertIn('-"$HOME/.cache/ialocal/agent-workspaces"', read_write)

    def test_runtime_uses_systemd_state_directory_before_home_fallbacks(self):
        runtime = (Path(__file__).resolve().parents[1] / "agents_runtime.py").read_text(encoding="utf-8")
        state_root = runtime.index('os.environ.get("STATE_DIRECTORY")')
        xdg_root = runtime.index('os.environ.get("XDG_STATE_HOME"')
        self.assertLess(state_root, xdg_root)
        self.assertIn(
            'Path(state_directory_value) / "agent-workspaces" / identity',
            runtime,
        )


if __name__ == "__main__":
    unittest.main()
