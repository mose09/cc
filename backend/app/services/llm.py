import json
import os

import requests

# Import LLM stats tracker
try:
    from .monitoring import llm_stats
except ImportError:
    # Fallback if monitoring module is not available
    class DummyStats:
        def record_call(self, tokens: int, cost: float = 0.0):
            pass
    llm_stats = DummyStats()


class LLMClient:
    def __init__(self):
        self.provider = os.environ.get("LLM_PROVIDER", "mock").lower()
        self.openai_api_key = os.environ.get("OPENAI_API_KEY")
        self.openai_base = os.environ.get(
            "OPENAI_BASE_URL", "https://api.openai.com/v1"
        )
        self.openai_model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
        self.az_api_key = os.environ.get("AZURE_OPENAI_API_KEY")
        self.az_endpoint = os.environ.get("AZURE_OPENAI_ENDPOINT", "")
        self.az_deployment = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-4o-mini")

    def chat(self, prompt: str) -> dict:
        if self.provider == "openai":
            return self._chat_openai(prompt)
        if self.provider == "azure":
            return self._chat_azure(prompt)
        return self._chat_mock(prompt)

    def _chat_openai(self, prompt: str) -> dict:
        url = f"{self.openai_base}/chat/completions"
        headers = {"Authorization": f"Bearer {self.openai_api_key}"}
        body = {
            "model": self.openai_model,
            "messages": [
                {
                    "role": "system",
                    "content": "You are a SQL assistant. Return JSON with {intent, parameters, sql}.",
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
        }
        r = requests.post(url, headers=headers, json=body, timeout=60)
        r.raise_for_status()
        response_data = r.json()
        text = response_data["choices"][0]["message"]["content"]
        print(f"[LLM] Raw response: {text[:200]}...")

        # Record LLM usage statistics
        usage = response_data.get("usage", {})
        total_tokens = usage.get("total_tokens", len(prompt) + len(text))
        # Estimate cost (rough approximation for gpt-4o-mini: $0.15/1M input, $0.60/1M output)
        input_tokens = usage.get("prompt_tokens", len(prompt))
        output_tokens = usage.get("completion_tokens", len(text))
        estimated_cost = (input_tokens * 0.00000015) + (output_tokens * 0.0000006)
        llm_stats.record_call(total_tokens, estimated_cost)

        # Try to extract JSON from markdown code blocks if present
        if "```json" in text:
            json_start = text.find("```json") + 7
            json_end = text.find("```", json_start)
            if json_end > json_start:
                text = text[json_start:json_end].strip()
                print(f"[LLM] Extracted from markdown: {text[:100]}...")
        elif "```" in text:
            json_start = text.find("```") + 3
            json_end = text.find("```", json_start)
            if json_end > json_start:
                text = text[json_start:json_end].strip()
                print(f"[LLM] Extracted from code block: {text[:100]}...")

        try:
            parsed = json.loads(text)
            print(
                f"[LLM] Parsed JSON successfully. SQL starts with: {parsed.get('sql', '')[:50]}..."
            )
            return parsed
        except Exception as e:
            print(f"[LLM] ⚠️  JSON parse failed: {e}")
            return {"intent": "unknown", "parameters": {}, "sql": text}

    def _chat_azure(self, prompt: str) -> dict:
        url = f"{self.az_endpoint}/openai/deployments/{self.az_deployment}/chat/completions?api-version=2024-02-15-preview"
        headers = {"api-key": self.az_api_key, "Content-Type": "application/json"}
        body = {
            "messages": [
                {
                    "role": "system",
                    "content": "You are a SQL assistant. Return JSON with {intent, parameters, sql}.",
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
        }
        r = requests.post(url, headers=headers, json=body, timeout=60)
        r.raise_for_status()
        response_data = r.json()
        text = response_data["choices"][0]["message"]["content"]
        print(f"[LLM Azure] Raw response: {text[:200]}...")

        # Record LLM usage statistics
        usage = response_data.get("usage", {})
        total_tokens = usage.get("total_tokens", len(prompt) + len(text))
        input_tokens = usage.get("prompt_tokens", len(prompt))
        output_tokens = usage.get("completion_tokens", len(text))
        estimated_cost = (input_tokens * 0.00000015) + (output_tokens * 0.0000006)
        llm_stats.record_call(total_tokens, estimated_cost)

        # Try to extract JSON from markdown code blocks if present
        if "```json" in text:
            json_start = text.find("```json") + 7
            json_end = text.find("```", json_start)
            if json_end > json_start:
                text = text[json_start:json_end].strip()
                print(f"[LLM Azure] Extracted from markdown: {text[:100]}...")
        elif "```" in text:
            json_start = text.find("```") + 3
            json_end = text.find("```", json_start)
            if json_end > json_start:
                text = text[json_start:json_end].strip()
                print(f"[LLM Azure] Extracted from code block: {text[:100]}...")

        try:
            parsed = json.loads(text)
            print(
                f"[LLM Azure] Parsed JSON successfully. SQL starts with: {parsed.get('sql', '')[:50]}..."
            )
            return parsed
        except Exception as e:
            print(f"[LLM Azure] ⚠️  JSON parse failed: {e}")
            return {"intent": "unknown", "parameters": {}, "sql": text}

    def _chat_mock(self, prompt: str) -> dict:
        # Record mock call with minimal tokens
        llm_stats.record_call(50, 0.0)
        sql = "SELECT 1 AS sample, 'demo' AS note LIMIT 10;"
        return {"intent": "generic_query", "parameters": {}, "sql": sql}
