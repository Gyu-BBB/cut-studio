"""The real MCP argparse help must format every registered option."""
from pathlib import Path
import subprocess
import sys
import unittest


class MCPCLIHelpTest(unittest.TestCase):
    def test_complete_help_formats_percent_literal(self):
        editor = Path(__file__).resolve().parents[1]
        completed = subprocess.run(
            [sys.executable, '-B', str(editor / 'cutstudio_mcp.py'), '--help'],
            cwd=editor, capture_output=True, text=True, timeout=15, check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stderr, '')
        self.assertIn('usage:', completed.stdout)
        self.assertIn('--approve-rgb-curve-midpoint-copy', completed.stdout)
        self.assertIn('midpoint (5–95%)', ' '.join(completed.stdout.split()))
