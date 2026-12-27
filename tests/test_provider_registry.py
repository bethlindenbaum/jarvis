from dataclasses import FrozenInstanceError
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import config
from wayne.brain import ModelError
from wayne.routing.registry import Status, catalog, snapshot


class RegistryTests(TestCase):
    def setUp(self):
        self.tags = self.enterContext(patch("httpx.get"))
        self.tags.return_value.json.return_value = {"models": [{"model": config.MODEL}]}
        self.client = self.enterContext(patch("ollama.Client"))
        self.cli = self.enterContext(patch("wayne.providers.codex_adapter.codex_executable"))
        self.starter = self.enterContext(patch("wayne.providers.codex_chat.STARTER"))
        self.starter.stat.return_value.st_size = 10
        self.server = self.enterContext(patch("wayne.providers.codex_chat.open_server"))
        self.generate = self.enterContext(patch("wayne.brain.generate"))

    def tearDown(self):
        self.server.assert_not_called()
        self.generate.assert_not_called()
        self.client.return_value.chat.assert_not_called()

    def test_catalog_is_passive_and_immutable(self):
        providers = catalog()
        self.tags.assert_not_called()
        self.cli.assert_not_called()
        for provider in providers.values():
            self.assertIs(provider.status, Status.UNKNOWN)
            self.assertTrue(provider.capabilities.isdisjoint({"shell", "file_read", "edit"}))
        with self.assertRaises(TypeError):
            providers["other"] = providers["codex"]
        with self.assertRaises(FrozenInstanceError):
            providers["codex"].cloud = False
        with self.assertRaises(KeyError):
            _ = providers["other"]

    def test_budgets_follow_configuration_and_keep_units_separate(self):
        with patch.object(config, "INPUT_BUDGET", 123), patch.object(config, "CODEX_DIALOGUE_BYTES", 456):
            providers = catalog()
        self.assertEqual(providers["ollama"].input_tokens, 123)
        self.assertIsNone(providers["ollama"].dialogue_bytes)
        self.assertEqual(providers["codex"].dialogue_bytes, 456)
        self.assertIsNone(providers["codex"].input_tokens)

    def test_local_inventory_never_opens_codex_or_sends_chat(self):
        providers = snapshot()
        self.assertIs(providers["ollama"].status, Status.INSTALLED)
        self.assertIs(providers["codex"].status, Status.CONFIGURED)
        self.assertIsNone(providers["codex"].model)
        self.tags.assert_called_once_with("http://127.0.0.1:11434/api/tags", trust_env=False, timeout=5)
        self.client.return_value.close.assert_called_once()
        self.starter.read_text.assert_not_called()

    def test_cloud_alias_missing_model_and_offline_service(self):
        for models in ([], [{"model": config.MODEL, "remote_host": "other"}]):
            self.tags.return_value.json.return_value = {"models": models}
            self.assertIs(snapshot()["ollama"].status, Status.UNAVAILABLE)
        self.tags.side_effect = OSError("offline")
        self.assertIs(snapshot()["ollama"].status, Status.UNAVAILABLE)
        self.client.assert_not_called()

    def test_missing_prerequisites(self):
        self.starter.stat.return_value.st_size = 0
        self.assertIs(snapshot()["codex"].status, Status.UNAVAILABLE)
        self.starter.stat.return_value.st_size = 10
        self.cli.side_effect = ModelError("CLI missing")
        self.assertIs(snapshot()["codex"].status, Status.UNAVAILABLE)

    def test_live_connection_state_is_not_cached(self):
        connection = SimpleNamespace(server=object(), model="test-model")
        info = snapshot(connection=connection)["codex"]
        self.assertIs(info.status, Status.CONNECTED)
        self.assertEqual(info.model, "test-model")
        connection.server = None
        info = snapshot(connection=connection)["codex"]
        self.assertIs(info.status, Status.PAUSED)
        self.assertIsNone(info.model)
        self.cli.assert_not_called()
