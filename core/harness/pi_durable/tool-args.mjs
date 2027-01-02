import { AssistantEntry } from "@earendil-works/pi-durable";

/**
 * Remember what each tool call was made with. Live tool slots carry no arguments: a model-issued call's
 * arguments are only in its assistant entry. File bodies are left out, as the UI shows just the path.
 */
export function collectToolArgs(entries, toolArgs) {
  for (const entry of entries || []) {
    if (entry.kind !== AssistantEntry.kind) continue;
    for (const block of entry.model?.[0]?.content || []) {
      if (block?.type !== "toolCall" || !block.id || toolArgs.has(block.id)) continue;
      const args = block.arguments && typeof block.arguments === "object" ? { ...block.arguments } : {};
      if (["write", "edit"].includes(block.name)) {
        delete args.content;
        delete args.edits;
      }
      toolArgs.set(block.id, args);
    }
  }
}
