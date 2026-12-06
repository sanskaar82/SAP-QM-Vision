"""LLM provider layer: Gemini (REST) or OpenRouter, returning parsed JSON.

Only the HTTP details live here. Prompts live in evaluation_service / recurrence_service.
No API keys are hardcoded; they are read from the environment.
"""
import json
import re
import time

import requests

import config


class AIUnavailable(Exception):
    """No credentials configured."""


class AIError(Exception):
    """API failure, timeout or unparseable response."""


def active_provider() -> dict:
    """Return {'mode': 'live'|'demo', 'provider', 'model'} based on the environment."""
    if config.gemini_key():
        return {"mode": "live", "provider": "gemini", "model": config.gemini_model()}
    if config.openrouter_key():
        return {"mode": "live", "provider": "openrouter", "model": config.openrouter_model()}
    return {"mode": "demo", "provider": None, "model": None}


def extract_json(text: str):
    """Parse JSON from a model reply, tolerating markdown fences and leading/trailing prose."""
    if text is None:
        raise AIError("Empty response from model.")
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.I)
    try:
        return json.loads(t)
    except ValueError:
        pass
    start, end = t.find("{"), t.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(t[start:end + 1])
        except ValueError:
            pass
    raise AIError("The model response was not valid JSON.")


def _post(url, headers, payload, timeout, retries=1):
    last = None
    for attempt in range(retries + 1):
        try:
            r = requests.post(url, headers=headers, json=payload, timeout=timeout)
        except requests.Timeout as exc:
            last = AIError(f"The AI request timed out after {timeout}s.")
            last.__cause__ = exc
            continue
        except requests.RequestException as exc:
            last = AIError(f"Network error while calling the AI provider: {exc}")
            continue
        if r.status_code in (429, 500, 502, 503, 504) and attempt < retries:
            time.sleep(2 * (attempt + 1))
            last = AIError(f"AI provider returned HTTP {r.status_code}.")
            continue
        if r.status_code != 200:
            raise AIError(f"AI provider returned HTTP {r.status_code}: {r.text[:300]}")
        try:
            return r.json()
        except ValueError as exc:
            raise AIError("AI provider returned a non-JSON HTTP body.") from exc
    raise last or AIError("AI request failed.")


def _call_gemini(system: str, prompt: str, timeout: int, temperature: float) -> str:
    model = config.gemini_model()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature, "responseMimeType": "application/json"},
    }
    data = _post(url, {"x-goog-api-key": config.gemini_key(), "Content-Type": "application/json"}, payload, timeout)
    try:
        parts = data["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts)
    except (KeyError, IndexError, TypeError) as exc:
        reason = data.get("promptFeedback", {}).get("blockReason") if isinstance(data, dict) else None
        raise AIError(f"Gemini returned no usable candidate{f' (blocked: {reason})' if reason else ''}.") from exc


def _call_openrouter(system: str, prompt: str, timeout: int, temperature: float) -> str:
    payload = {
        "model": config.openrouter_model(),
        "temperature": temperature,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
    }
    headers = {"Authorization": f"Bearer {config.openrouter_key()}", "Content-Type": "application/json",
               "X-Title": "SAP QM-Vision"}
    data = _post("https://openrouter.ai/api/v1/chat/completions", headers, payload, timeout)
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise AIError("OpenRouter returned no usable choice.") from exc


def generate_json(system: str, prompt: str, temperature: float = 0.1):
    """Call the configured provider and return parsed JSON. Raises AIUnavailable / AIError."""
    prov = active_provider()
    if prov["mode"] != "live":
        raise AIUnavailable("No API key configured. Set GEMINI_API_KEY or OPENROUTER_API_KEY in .env.")
    timeout = config.ai_timeout()
    fn = _call_gemini if prov["provider"] == "gemini" else _call_openrouter
    return extract_json(fn(system, prompt, timeout, temperature))
