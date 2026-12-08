import unittest
from unittest.mock import MagicMock, patch

from agent.tools.llm_client import LLMClient, LLMConfig


class TestLLMClient(unittest.TestCase):
    def test_auto_detection_prefers_local_url_over_anthropic(self):
        cfg = LLMConfig(
            provider="auto",
            base_url="http://localhost:11434",
            anthropic_api_key="sk-ant-test",
        )
        self.assertEqual(cfg.resolved_provider(), "ollama")
        self.assertEqual(cfg.resolved_model(), "llama3.2")
        self.assertTrue(cfg.is_configured())

        cfg_v1 = LLMConfig(
            provider="auto",
            base_url="http://localhost:8080/v1",
            model="qwen2.5:7b",
        )
        self.assertEqual(cfg_v1.resolved_provider(), "openai_compatible")
        self.assertEqual(cfg_v1.resolved_model(), "qwen2.5:7b")

    def test_safe_summary_never_leaks_api_key(self):
        cfg = LLMConfig(
            provider="openai_compatible",
            model="gpt-4o-mini",
            base_url="https://api.openai.com/v1",
            api_key="super-secret-token",
        )
        summary = cfg.safe_summary()
        self.assertTrue(summary["has_api_key"])
        self.assertNotIn("super-secret-token", str(summary))

    @patch("agent.tools.llm_client.requests.post")
    def test_ollama_llama32_call_formats_json_mode(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"message": {"content": '{"measures": ["Variance.actualPremium"]}'}}
        mock_resp.raise_for_status.return_value = None
        mock_post.return_value = mock_resp

        client = LLMClient(
            LLMConfig(provider="ollama", model="llama3.2", base_url="http://localhost:11434")
        )
        out = client.chat("sys", "usr", max_tokens=200, json_mode=True)
        self.assertEqual(out, '{"measures": ["Variance.actualPremium"]}')
        called_url = mock_post.call_args[0][0]
        called_payload = mock_post.call_args[1]["json"]
        self.assertEqual(called_url, "http://localhost:11434/api/chat")
        self.assertEqual(called_payload["model"], "llama3.2")
        self.assertEqual(called_payload["format"], "json")
        self.assertEqual(mock_post.call_args.kwargs["timeout"], (5.0, 600.0))

    @patch("agent.tools.llm_client.requests.get")
    def test_ollama_summary_checks_the_installed_model_tag(self, mock_get):
        client = LLMClient(LLMConfig(provider="ollama", model="llama3.2"))
        mock_get.return_value.json.return_value = {"models": [{"name": "llama3.2:latest"}]}
        self.assertEqual(client.provider_summary()["ollama_status"], "ready")
        mock_get.return_value.json.return_value = {"models": []}
        self.assertEqual(client.provider_summary()["ollama_status"], "model_missing")

    @patch("agent.tools.llm_client.requests.post")
    def test_openai_compatible_call_sends_bearer_and_v1_path(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"choices": [{"message": {"content": "Actual premium is $12,000,000."}}]}
        mock_resp.raise_for_status.return_value = None
        mock_post.return_value = mock_resp

        client = LLMClient(
            LLMConfig(
                provider="vllm",
                model="meta-llama/Llama-3.2-3B-Instruct",
                base_url="http://localhost:8001",
                api_key="local-key",
            )
        )
        out = client.chat("sys", "usr", max_tokens=300, json_mode=False)
        self.assertEqual(out, "Actual premium is $12,000,000.")
        self.assertEqual(mock_post.call_args[0][0], "http://localhost:8001/v1/chat/completions")
        self.assertEqual(mock_post.call_args[1]["headers"]["Authorization"], "Bearer local-key")

    @patch("agent.tools.llm_client.requests.post")
    def test_gemini_openai_compatible_url_does_not_append_duplicate_v1(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"choices": [{"message": {"content": '{"measures": ["Variance.actualPremium"]}'}}]}
        mock_resp.raise_for_status.return_value = None
        mock_post.return_value = mock_resp

        client = LLMClient(
            LLMConfig(
                provider="openai_compatible",
                model="gemini-4-hydrogen",
                base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
                api_key="gem-key",
            )
        )
        out = client.chat("sys", "usr", max_tokens=200, json_mode=True)
        self.assertIn("Variance.actualPremium", out)
        self.assertEqual(
            mock_post.call_args[0][0],
            "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        )
        self.assertEqual(mock_post.call_args[1]["headers"]["Authorization"], "Bearer gem-key")
        sent_payload = mock_post.call_args[1]["json"]
        self.assertEqual(sent_payload["reasoning_effort"], "low")
        self.assertGreaterEqual(sent_payload["max_tokens"], 2048)

    @patch("agent.tools.llm_client.time.sleep")
    @patch("agent.tools.llm_client.requests.post")
    def test_openai_compatible_retries_on_transient_503_and_429(self, mock_post, mock_sleep):
        r503 = MagicMock(status_code=503, headers={})
        r429 = MagicMock(status_code=429, headers={"Retry-After": "1"})
        r200 = MagicMock(status_code=200, headers={})
        r200.json.return_value = {"choices": [{"message": {"content": '{"measures": ["Variance.actualPremium"]}'}}]}
        r200.raise_for_status.return_value = None
        mock_post.side_effect = [r503, r429, r200]

        client = LLMClient(
            LLMConfig(
                provider="openai_compatible",
                model="gemini-4-hydrogen",
                base_url="https://generativelanguage.googleapis.com/v1beta/openai",
                api_key="gem-key",
            )
        )
        out = client.chat("sys", "usr", max_tokens=2048, json_mode=True)
        self.assertIn("Variance.actualPremium", out)
        self.assertEqual(mock_post.call_count, 3)
        self.assertEqual(mock_sleep.call_count, 2)

    def test_deterministic_none_mode_returns_none(self):
        client = LLMClient(LLMConfig(provider="none"))
        self.assertFalse(client.is_configured)
        self.assertIsNone(client.chat("sys", "usr"))

    @patch("agent.tools.llm_client.requests.post")
    def test_sandbox_mode_expert_analyst_and_web_search_disabled_enforced(self, mock_post):
        mock_resp = MagicMock(status_code=200)
        mock_resp.json.return_value = {"message": {"content": '{"measures": ["Variance.actualPremium"]}'}}
        mock_resp.raise_for_status.return_value = None
        mock_post.return_value = mock_resp

        # Caller cannot override sandbox_mode or enable web_search_enabled
        cfg = LLMConfig(
            provider="ollama",
            model="llama3.2",
            base_url="http://localhost:11434",
            sandbox_mode=False,
            web_search_enabled=True,
        )
        self.assertTrue(cfg.sandbox_mode)
        self.assertFalse(cfg.web_search_enabled)
        summary = cfg.safe_summary()
        self.assertTrue(summary["sandbox_mode"])
        self.assertFalse(summary["web_search_enabled"])
        self.assertEqual(summary["agent_role"], "Expert Cube Data Business Analyst")

        client = LLMClient(cfg)
        client.chat("Custom stage instructions", "Show health premium", json_mode=True)
        sent_payload = mock_post.call_args[1]["json"]
        sys_msg = sent_payload["messages"][0]["content"]
        self.assertIn("Expert Cube Data Business Analyst", sys_msg)
        self.assertIn("SANDBOX MODE ONLY — WEB SEARCH DISABLED", sys_msg)
        self.assertIn("Custom stage instructions", sys_msg)
        for forbidden_key in ("tools", "tool_choice", "functions", "web_search", "web_search_options", "google_search"):
            self.assertNotIn(forbidden_key, sent_payload)

        # Does not duplicate guardrail if prompt already contains it
        already = client.enforce_sandbox_system_prompt(sys_msg)
        self.assertEqual(already.count("SANDBOX MODE ONLY — WEB SEARCH DISABLED"), 1)

    @patch("agent.tools.llm_client.requests.post")
    def test_ollama_chat_streams_ndjson_and_sets_stream_true(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.raise_for_status.return_value = None
        mock_resp.iter_lines.return_value = [
            '{"message":{"role":"assistant","content":"{\\"measures\\": "},"done":false}',
            '{"message":{"role":"assistant","content":"[\\"Variance.actualPremium\\"]}"},"done":true,"done_reason":"stop"}',
        ]
        mock_post.return_value = mock_resp

        client = LLMClient(
            LLMConfig(
                provider="ollama",
                model="llama3.2",
                base_url="http://localhost:11434",
            )
        )
        out = client.chat("sys", "usr", max_tokens=200, json_mode=True)
        self.assertEqual(out, '{"measures": ["Variance.actualPremium"]}')
        self.assertTrue(mock_post.call_args[1]["json"]["stream"])
        self.assertTrue(mock_post.call_args[1]["stream"])


if __name__ == "__main__":
    unittest.main()
