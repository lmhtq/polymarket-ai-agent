"""Polymarket Agent — tiered LLM client with auto-fallback."""

import json
import logging
import re
import time

import requests

import config

log = logging.getLogger(__name__)

# ── Tier definitions ────────────────────────────────────────────────
# Each tier: list of (name, base_url, api_key, model, auth_mode)
# First entry is primary, rest are fallbacks.

def _tiers() -> dict[int, list[tuple[str, str, str, str, str]]]:
    tiers: dict[int, list[tuple[str, str, str, str, str]]] = {}

    # Tier 0 — cheapest, high volume (news dedup / initial filter)
    t0 = []
    if config.MIMO_API_KEY:
        t0.append(("mimo", "https://api.xiaomimimo.com/v1",
                    config.MIMO_API_KEY, "mimo-v2-flash", "api_key"))
    if config.GPTSAPI_API_KEY:
        t0.append(("gptsapi-nano", "https://api.gptsapi.net/v1",
                    config.GPTSAPI_API_KEY, "gpt-5-nano", "bearer"))
    tiers[0] = t0

    # Tier 1 — low cost (news scoring / market matching)
    t1 = []
    if config.MINIMAX_API_KEY:
        t1.append(("minimax", "https://api.minimax.io/v1",
                    config.MINIMAX_API_KEY, "MiniMax-M2.5", "bearer"))
    if config.ARK_API_KEY:
        t1.append(("ark", "https://ark.cn-beijing.volces.com/api/v3",
                    config.ARK_API_KEY, "doubao-1.5-pro-256k", "bearer"))
    if config.GPTSAPI_API_KEY:
        t1.append(("gptsapi-mini", "https://api.gptsapi.net/v1",
                    config.GPTSAPI_API_KEY, "gpt-5-mini", "bearer"))
    tiers[1] = t1

    # Tier 2 — medium (probability estimation)
    t2 = []
    if config.GPTSAPI_API_KEY:
        t2.append(("gptsapi-gemini", "https://api.gptsapi.net/v1",
                    config.GPTSAPI_API_KEY, "gemini-2.5-pro", "bearer"))
        t2.append(("gptsapi-gpt", "https://api.gptsapi.net/v1",
                    config.GPTSAPI_API_KEY, "gpt-5.1", "bearer"))
        t2.append(("gptsapi-claude", "https://api.gptsapi.net/v1",
                    config.GPTSAPI_API_KEY, "claude-sonnet-4-6", "bearer"))
    tiers[2] = t2

    # Tier 3 — premium (rare, complex decisions)
    t3 = []
    if config.GPTSAPI_API_KEY:
        t3.append(("gptsapi-gpt52", "https://api.gptsapi.net/v1",
                    config.GPTSAPI_API_KEY, "gpt-5.2", "bearer"))
        t3.append(("gptsapi-gemini3", "https://api.gptsapi.net/v1",
                    config.GPTSAPI_API_KEY, "gemini-3.1-pro", "bearer"))
        t3.append(("gptsapi-claude", "https://api.gptsapi.net/v1",
                    config.GPTSAPI_API_KEY, "claude-sonnet-4-6", "bearer"))
    tiers[3] = t3

    return tiers


TIERS = _tiers()


def _openai_compat_chat(
    *,
    base_url: str,
    api_key: str,
    model: str,
    auth: str,
    messages: list[dict],
    temperature: float = 0.3,
    timeout_s: int = 60,
) -> str:
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if auth == "api_key":
        headers["api-key"] = api_key
    else:
        headers["Authorization"] = f"Bearer {api_key}"

    payload = {
        "model": model,
        "temperature": temperature,
        "messages": messages,
    }

    resp = requests.post(
        f"{base_url}/chat/completions",
        headers=headers,
        json=payload,
        timeout=timeout_s,
    )
    resp.raise_for_status()
    obj = resp.json()
    return obj["choices"][0]["message"]["content"]


def chat(tier: int, messages: list[dict], *, temperature: float = 0.3,
         timeout_s: int = 60) -> str:
    """Call LLM at given tier with automatic fallback."""
    providers = TIERS.get(tier, [])
    if not providers:
        raise RuntimeError(f"No LLM providers configured for tier {tier}")

    last_err = None
    failed: list[tuple[str, str, str]] = []  # (name, model, error)

    for name, base_url, api_key, model, auth in providers:
        try:
            result = _openai_compat_chat(
                base_url=base_url,
                api_key=api_key,
                model=model,
                auth=auth,
                messages=messages,
                temperature=temperature,
                timeout_s=timeout_s,
            )
            log.info("LLM tier=%d provider=%s model=%s ok (len=%d)",
                     tier, name, model, len(result))
            return result
        except Exception as e:
            log.warning("LLM tier=%d provider=%s model=%s failed: %s",
                        tier, name, model, e)
            failed.append((name, model, str(e)))
            last_err = e
            _notify_provider_failed(tier, name, model, str(e))
            continue

    raise RuntimeError(f"All tier-{tier} LLM providers failed") from last_err


def _notify_provider_failed(tier: int, name: str, model: str, err: str) -> None:
    """单个提供商失败时发邮件告警（每个提供商 1 小时内只报一次）。"""
    import time
    from notify import send_alert

    short_err = err[:200] if len(err) > 200 else err
    lines = [
        f"Polymarket Agent — LLM 提供商失败",
        f"时间: {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime())}",
        "",
        f"  Tier:     {tier}",
        f"  Provider: {name}",
        f"  Model:    {model}",
        f"  错误:     {short_err}",
        "",
        "如果是余额耗尽，请登录对应平台充值。",
        "Agent 会自动 fallback 到下一个提供商，无需重启。",
    ]
    subject = f"LLM 提供商失败: {name} ({model})"
    send_alert(subject, "\n".join(lines), dedup_key=f"llm_failed_{name}")


def chat_json(tier: int, messages: list[dict], **kwargs) -> dict:
    """Call LLM and parse response as JSON (strips markdown fences)."""
    raw = chat(tier, messages, **kwargs)
    s = raw.strip()
    # Strip markdown code fences
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", s)
        s = re.sub(r"\s*```\s*$", "", s).strip()
    # Try direct parse first
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        pass
    # Extract JSON object as fallback
    if "{" in s and "}" in s:
        candidate = s[s.find("{"):s.rfind("}") + 1]
        return json.loads(candidate)
    raise json.JSONDecodeError("No valid JSON found in LLM response", s, 0)
