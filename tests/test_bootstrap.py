"""Local dotenv bootstrap, using temporary files and dummy credentials only."""

from contextlib import redirect_stderr, redirect_stdout
import importlib
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from nubbix_assist import bootstrap
from nubbix_assist.cli import main


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "checkout"
        self.package = self.root / "src" / "nubbix_assist"
        self.package.mkdir(parents=True)
        (self.root / "pyproject.toml").write_text('[project]\nname = "nubbix-assist"\n', encoding="utf-8")
        location = patch.object(bootstrap, "__file__", str(self.package / "bootstrap.py"))
        location.start()
        self.addCleanup(location.stop)
        environment = patch.dict(os.environ, {}, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        network = patch("socket.socket.connect", side_effect=AssertionError("network forbidden"))
        network.start()
        self.addCleanup(network.stop)

    def write_env(self, path=None):
        (path or self.root / ".env").write_text("GEMINI_API_KEY=dummy-local-key\n", encoding="utf-8")

    def test_loads_root_file_without_printing_secret(self):
        self.write_env()
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            bootstrap.load_local_env()
        self.assertEqual(os.environ["GEMINI_API_KEY"], "dummy-local-key")
        self.assertEqual(output.getvalue() + errors.getvalue(), "")

    def test_exported_values_take_precedence_including_empty(self):
        self.write_env()
        for value in ("dummy-exported-key", ""):
            with self.subTest(value=value), patch.dict(os.environ, {"GEMINI_API_KEY": value}):
                bootstrap.load_local_env()
                self.assertEqual(os.environ["GEMINI_API_KEY"], value)

    def test_missing_file_is_valid_and_does_not_search_parents(self):
        self.write_env(self.root.parent / ".env")
        bootstrap.load_local_env()
        self.assertNotIn("GEMINI_API_KEY", os.environ)
        with patch.dict(os.environ, {"GEMINI_API_KEY": "dummy-ci-key"}):
            bootstrap.load_local_env()
            self.assertEqual(os.environ["GEMINI_API_KEY"], "dummy-ci-key")

    def test_resolution_is_independent_of_working_directory(self):
        self.write_env()
        working = self.root.parent / "unrelated"
        working.mkdir()
        (working / ".env").write_text("GEMINI_API_KEY=wrong-cwd-key\n", encoding="utf-8")
        previous = Path.cwd()
        try:
            os.chdir(working)
            bootstrap.load_local_env()
        finally:
            os.chdir(previous)
        self.assertEqual(os.environ["GEMINI_API_KEY"], "dummy-local-key")

    def test_wheel_install_and_unmarked_source_do_not_discover_env(self):
        self.write_env()
        with patch.object(bootstrap, "__file__", str(self.root / "site-packages" / "nubbix_assist" / "bootstrap.py")):
            bootstrap.load_local_env()
        self.assertNotIn("GEMINI_API_KEY", os.environ)
        (self.root / "pyproject.toml").unlink()
        bootstrap.load_local_env()
        self.assertNotIn("GEMINI_API_KEY", os.environ)

    def test_dotenv_can_be_disabled_for_production(self):
        self.write_env()
        os.environ["PYTHON_DOTENV_DISABLED"] = "1"
        bootstrap.load_local_env()
        self.assertNotIn("GEMINI_API_KEY", os.environ)

    def test_cli_loads_before_constructing_provider_without_api(self):
        self.write_env()

        def provider_factory(config):
            self.assertEqual(os.environ["GEMINI_API_KEY"], "dummy-local-key")
            return Mock()

        output, errors = io.StringIO(), io.StringIO()
        with patch("nubbix_assist.cli.GoogleEmbeddingProvider", side_effect=provider_factory) as provider, \
                patch("nubbix_assist.cli.ChromaVectorStore"), \
                patch("nubbix_assist.cli.IndexingService") as service, \
                redirect_stdout(output), redirect_stderr(errors):
            service.return_value.index.return_value = {"chunks": 1, "reused": False}
            self.assertEqual(main(["index", "--strategy", "structure_aware"]), 0)
            provider.assert_called_once()
        self.assertNotIn("dummy-local-key", output.getvalue() + errors.getvalue())

    def test_import_does_not_load_environment(self):
        # Patch dotenv's import source, then restore the real bootstrap binding.
        try:
            with patch("dotenv.load_dotenv") as load:
                importlib.reload(bootstrap)
                load.assert_not_called()
        finally:
            importlib.reload(bootstrap)


if __name__ == "__main__":
    unittest.main()
