import demo from "./demo.json";

/**
 * The single source of truth for every number on screen. Regenerate it with
 * `python scripts/capture_demo.py` against a running API; no scene may hardcode a
 * captured id, amount, balance, status code, key, rule or answer.
 */
export default demo;
