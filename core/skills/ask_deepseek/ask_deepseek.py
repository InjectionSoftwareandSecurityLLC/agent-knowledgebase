#!/usr/bin/env python3
"""Call the Colab-hosted abliterated DeepSeek-V4-Flash llama-server over its
local SSH tunnel (default: http://127.0.0.1:11434/v1).

Usage:
  ask_deepseek.py --check
  ask_deepseek.py "Your prompt here"
  ask_deepseek.py -f path/to/file.md "Summarize or review this"
  cat changes.diff | ask_deepseek.py "Review this diff"

Options:
  --check                 Verify tunnel /health and list loaded models
  -f, --file PATH         Attach a text file to the prompt (repeatable)
  -s, --system TEXT       System prompt
  -m, --model NAME        Model alias (default: $COLAB_DEEPSEEK_ALIAS, else the model the server has loaded)
  --endpoint URL          Base URL without /v1 (default: $COLAB_DEEPSEEK_URL or http://127.0.0.1:11434)
  --max-tokens N          Max completion tokens (default: 2048; reasoning consumes tokens)
  --temperature FLOAT     Sampling temperature (default: 0.6)
  --timeout SEC           HTTP timeout in seconds (default: 600)
  --show-reasoning        Print reasoning_content before the final answer
  --json                  Print raw JSON response including timings
  --out PATH              Write the final answer content to PATH
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request


DEFAULT_ENDPOINT = os.environ.get("COLAB_DEEPSEEK_URL", "http://127.0.0.1:11434").rstrip("/")
# Empty = ask the server which model it has loaded (works for both the free T4 and A100 profiles).
DEFAULT_MODEL = os.environ.get("COLAB_DEEPSEEK_ALIAS", "")


STATE_DIR = os.environ.get("COLAB_DEEPSEEK_STATE_DIR") or os.path.join(
    os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "colab-deepseek")
CD = "~/tools/colab-deepseek/colab-deepseek"


def tunnel_hint():
    """Explain a refused port from colab-deepseek's tunnel supervisor files (no network calls)."""
    def read(name):
        try:
            with open(os.path.join(STATE_DIR, name), encoding="utf-8") as fh:
                return fh.read().split()
        except OSError:
            return []
    pid = read("tunnel.pid")
    alive = False
    if pid and pid[0].isdigit():
        try:
            os.kill(int(pid[0]), 0)
            alive = True
        except OSError:
            pass
    state = (read("tunnel.state") or ["unknown"])[0]
    if state == "vm-gone":
        return f"The Colab VM is gone (stopped or reclaimed). Start a new one: {CD} up"
    if alive and state in ("connecting", "reconnecting"):
        return (f"The tunnel is {state} by itself (Colab dropped the SSH link); try again in a minute. "
                f"Details: {STATE_DIR}/tunnel.log")
    if alive:
        return f"The tunnel supervisor is running but the server isn't answering; check {CD} status and logs."
    return (f"No background tunnel is running. If the VM is up, run: {CD} tunnel --bg\n"
            f"Otherwise: {CD} up      # free T4: start + background tunnel + auto-stop\n"
            f"Check with: {CD} status")


def http_json(url, payload=None, timeout=30):
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {e.code} from {url}: {body}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"Cannot reach {url} ({e.reason}). {tunnel_hint()}") from e


def cmd_check(endpoint):
    status, health = http_json(f"{endpoint}/health", timeout=10)
    _, models = http_json(f"{endpoint}/v1/models", timeout=10)
    ids = [m.get("id") for m in models.get("data", [])]
    print(json.dumps({"endpoint": endpoint, "health": health, "models": ids}, indent=2))
    return 0 if status == 200 and health.get("status") == "ok" else 1


def build_prompt(args):
    parts = []
    for path in args.file:
        with open(path, encoding="utf-8") as fh:
            content = fh.read()
        parts.append(f"=== FILE: {path} ===\n{content}\n=== END FILE: {path} ===")
    if not sys.stdin.isatty():
        stdin_text = sys.stdin.read()
        if stdin_text.strip():
            parts.append(f"=== STDIN ===\n{stdin_text}\n=== END STDIN ===")
    if args.prompt:
        parts.append(" ".join(args.prompt))
    if not parts:
        raise ValueError("Provide a prompt, --file, or piped stdin (or use --check).")
    return "\n\n".join(parts)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("prompt", nargs="*", help="Prompt text")
    p.add_argument("--check", action="store_true", help="Check server health and loaded models")
    p.add_argument("-f", "--file", action="append", default=[], help="Attach file contents (repeatable)")
    p.add_argument("-s", "--system", default=None, help="Optional system prompt")
    p.add_argument("-m", "--model", default=DEFAULT_MODEL, help="Model alias (default: $COLAB_DEEPSEEK_ALIAS, else the model the server has loaded)")
    p.add_argument("--endpoint", default=DEFAULT_ENDPOINT, help=f"Server base URL (default: {DEFAULT_ENDPOINT})")
    p.add_argument("--max-tokens", type=int, default=2048, help="Max completion tokens (default: 2048)")
    p.add_argument("--temperature", type=float, default=0.6, help="Sampling temperature (default: 0.6)")
    p.add_argument("--timeout", type=int, default=600, help="Request timeout in seconds (default: 600)")
    p.add_argument("--show-reasoning", action="store_true", help="Include reasoning_content before the answer")
    p.add_argument("--json", action="store_true", help="Print raw JSON response")
    p.add_argument("--out", default=None, help="Write final answer content to a file")
    args = p.parse_args(argv)

    endpoint = args.endpoint.rstrip("/")
    if args.check:
        try:
            return cmd_check(endpoint)
        except RuntimeError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1

    try:
        user_content = build_prompt(args)
    except (ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    messages = []
    if args.system:
        messages.append({"role": "system", "content": args.system})
    messages.append({"role": "user", "content": user_content})

    model = args.model
    if not model:
        try:
            _, models = http_json(f"{endpoint}/v1/models", timeout=10)
            model = next((m.get("id") for m in models.get("data", []) if m.get("id")), "")
        except RuntimeError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        if not model:
            print("ERROR: the server reports no loaded model; pass --model.", file=sys.stderr)
            return 1

    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": args.max_tokens,
        "temperature": args.temperature,
    }

    try:
        _, resp = http_json(f"{endpoint}/v1/chat/completions", payload=payload, timeout=args.timeout)
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(resp, indent=2))
        return 0

    choice = (resp.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    content = (msg.get("content") or "").strip()
    reasoning = (msg.get("reasoning_content") or "").strip()
    finish = choice.get("finish_reason")
    timings = resp.get("timings") or {}

    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(content + "\n")

    if args.show_reasoning and reasoning:
        print("<reasoning>\n" + reasoning + "\n</reasoning>\n")
    print(content)

    if finish == "length" and not content:
        print(
            "WARNING: finish_reason=length exhausted inside reasoning_content; "
            "re-run with a larger --max-tokens.",
            file=sys.stderr,
        )
        return 3

    if timings:
        pps = timings.get("prompt_per_second", 0)
        tps = timings.get("predicted_per_second", 0)
        ptok = timings.get("prompt_n", 0)
        ctok = timings.get("predicted_n", 0)
        print(
            f"[deepseek] prompt={ptok}tok ({pps:.1f} t/s) gen={ctok}tok ({tps:.1f} t/s) finish={finish}",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
