import { plannedCounts } from "../wasm/engine.js";
// src/ui/words.ts
/** Where each spoken word falls in a speech plan's timeline (for the words drawn at the mouth). */
/**
* Each word's span in the plan of these phrases: from its first segment's start to its last's end.
* A word ends at a segment marked `wordEnd` or at the end of its phrase. Without written words
* (IPA input), a word is shown as its IPA.
*/
function wordSpans(phrases, plan) {
	const out = [];
	const counts = plannedCounts(phrases.flatMap((p) => p.segments.map((s) => s.ipa)));
	let k = 0, j = 0;
	for (const p of phrases) {
		let wi = 0, t0 = null, ipa = "";
		p.segments.forEach((s, i) => {
			const n = counts[k++];
			const first = plan.segments[j], last = plan.segments[j + n - 1];
			j += n;
			if (!first || !last) return;
			t0 ??= first.t0;
			ipa += s.ipa;
			if (s.wordEnd || i === p.segments.length - 1) {
				out.push({
					text: p.words?.[wi] ?? ipa,
					t0,
					t1: last.t1
				});
				wi++;
				t0 = null;
				ipa = "";
			}
		});
	}
	return out;
}
export { wordSpans };
