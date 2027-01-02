// Test stand-in for a model: calls the tool named in the user's message, then repeats that tool's result.
// `CALL <tool> <json arguments>` calls it; anything else is answered with `SAID <message>`. No network, no tokens.
import { fauxAssistantMessage, fauxProvider, fauxToolCall } from "@earendil-works/pi-ai/providers/faux";

const textOf = (m) => (typeof m?.content === "string" ? m.content : (m?.content || []).map((b) => b.text || "").join(""));

function reply({ messages }) {
  const last = messages.at(-1);
  if (last?.role === "toolResult") return fauxAssistantMessage(`RESULT ${textOf(last)}`);
  const said = textOf(messages.findLast((m) => m.role === "user"));
  const call = said.match(/CALL (\w+) (\{.*\})\s*$/s);
  if (!call) return fauxAssistantMessage(`SAID ${said.split("\n").at(-1)}`);
  return fauxAssistantMessage([fauxToolCall(call[1], JSON.parse(call[2]))], { stopReason: "toolUse" });
}

export function createGeminiAppProvider() {
  const faux = fauxProvider({ provider: "gemini-app", models: [{ id: "scripted" }] });
  faux.setResponses(Array.from({ length: 100 }, () => reply));
  return faux.provider;
}
