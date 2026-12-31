"""
llm.py - the only file that talks to a language model.

Everything else calls call_claude(). It can talk to two kinds of API:
  - Anthropic's Messages API (Claude)
  - any "OpenAI-compatible" chat API: Grok (xAI), Groq, OpenRouter, and local servers such as
    Ollama or LM Studio, which is how open-source models (Llama, Qwen, Mistral, ...) are served.

Which model answers is chosen on the Configure page and saved in config.json under "models".
There are two roles: "chat" (the interviewer) and "judge" (the grader that scores interviews).
API keys are read from environment variables by NAME; no key is ever stored in a file.
"""
import os
import sys
import requests

# Mock mode returns canned text and never calls an API. Start the app with --mock, or set MOCK=1.
MOCK = "--mock" in sys.argv or os.environ.get("MOCK") == "1"

# model "" means: you must type the model name (names change often, check the provider's list)
PROVIDERS = {
    "anthropic": {"label": "Claude (Anthropic)", "kind": "anthropic", "url": "https://api.anthropic.com/v1/messages",
                  "key_env": "ANTHROPIC_API_KEY", "model": "claude-sonnet-4-6", "base": ""},
    "xai": {"label": "Grok (xAI)", "kind": "openai", "base": "https://api.x.ai/v1",
            "key_env": "XAI_API_KEY", "model": ""},
    "groq": {"label": "Groq (hosts open-source models)", "kind": "openai", "base": "https://api.groq.com/openai/v1",
             "key_env": "GROQ_API_KEY", "model": "llama-3.3-70b-versatile"},
    "openrouter": {"label": "OpenRouter (many models, one key)", "kind": "openai", "base": "https://openrouter.ai/api/v1",
                   "key_env": "OPENROUTER_API_KEY", "model": ""},
    "ollama": {"label": "Local open-source model (Ollama)", "kind": "openai", "base": "http://localhost:11434/v1",
               "key_env": "", "model": ""},
    "custom": {"label": "Other OpenAI-compatible URL", "kind": "openai", "base": "",
               "key_env": "CUSTOM_LLM_API_KEY", "model": ""},
}
# The free Groq model is the default. start.py sets COACH_PROVIDER=anthropic if you choose Claude.
DEFAULT_PROVIDER = os.environ.get("COACH_PROVIDER") if os.environ.get("COACH_PROVIDER") in PROVIDERS else "groq"
DEFAULT_SETTING = {"provider": DEFAULT_PROVIDER, "model": PROVIDERS[DEFAULT_PROVIDER]["model"], "base_url": ""}


def provider_list():
    """What the Configure page needs to draw the model pickers."""
    return [{"id": k, "label": v["label"], "key_env": v["key_env"], "default_model": v["model"],
             "editable_url": k in ("ollama", "custom"), "base": v["base"],
             "key_set": (not v["key_env"]) or bool(os.environ.get(v["key_env"], "").strip())}
            for k, v in PROVIDERS.items()]


def setting_for(role):
    import demo
    if demo.ENABLED:                         # public demo: always the free Groq model, visitors cannot change it
        return dict(demo.SETTING)
    import config_store                      # imported here to avoid a circular import
    models = config_store.load().get("models", {})
    return models.get(role) or dict(DEFAULT_SETTING)


def describe(role):
    s = setting_for(role)
    return f"{PROVIDERS.get(s['provider'], {}).get('label', s['provider'])} / {s['model']}"


def call_claude(system, messages, temperature=0.5, max_tokens=250, role="chat", setting=None):
    """Send one request to whichever model is configured for this role. Returns the reply text."""
    s = setting or setting_for(role)
    prov = PROVIDERS.get(s.get("provider"))
    if not prov:
        raise RuntimeError("Unknown model provider: " + str(s.get("provider")))
    model = (s.get("model") or prov["model"]).strip()
    if not model:
        raise RuntimeError(f"Type a model name for {prov['label']} on the Configure page.")
    key = os.environ.get(prov["key_env"], "").strip() if prov["key_env"] else ""   # read by NAME only
    if prov["key_env"] and not key and s["provider"] != "custom":
        raise RuntimeError(f"{prov['key_env']} is not set in this terminal")

    if prov["kind"] == "anthropic":
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
        body = {"model": model, "max_tokens": max_tokens, "temperature": temperature,
                "system": system, "messages": messages}
        r = requests.post(prov["url"], headers=headers, json=body, timeout=60)
        if r.status_code != 200:                       # always check before .json()
            raise RuntimeError(f"API error {r.status_code}: {r.text[:200]}")
        return "".join(b["text"] for b in r.json()["content"] if b["type"] == "text").strip()

    base = (s.get("base_url") or prov["base"]).strip().rstrip("/")
    if not base.startswith(("http://", "https://")):
        raise RuntimeError("Type a base URL starting with http:// or https:// on the Configure page.")
    headers = {"content-type": "application/json"}
    if key:
        headers["authorization"] = "Bearer " + key
    body = {"model": model, "temperature": temperature, "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}] + messages}
    try:
        r = requests.post(base + "/chat/completions", headers=headers, json=body, timeout=180)
    except requests.exceptions.ConnectionError:
        raise RuntimeError(f"Could not reach {base}. Is the server running?")
    if r.status_code != 200:
        raise RuntimeError(f"API error {r.status_code}: {r.text[:200]}")
    try:
        return (r.json()["choices"][0]["message"]["content"] or "").strip()
    except (KeyError, IndexError, ValueError):
        raise RuntimeError("Unexpected reply format from the model server: " + r.text[:200])
