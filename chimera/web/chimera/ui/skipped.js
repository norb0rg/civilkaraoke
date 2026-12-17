import "../wasm/engine.js";
// src/ui/skipped.ts
/** the pieces of IPA text that become phrases (`.`, `|`, `?` and `!` end one) */
function ipaPhraseTexts(text) {
	return text.split(/[|.?!]+/).map((p) => p.trim()).filter(Boolean);
}
export { ipaPhraseTexts };
