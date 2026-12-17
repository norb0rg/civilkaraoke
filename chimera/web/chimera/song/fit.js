// src/song/fit.ts
/** the tune's typical phrase, in notes: the line length the lyrics are cut to */
function phraseSize(tune) {
	return Math.max(1, Math.round(tune.phrases.reduce((n, p) => n + p.length, 0) / tune.phrases.length));
}
/** The lyrics' syllables in lines of about `size` (as indices into `syls`). */
function lines(syls, size) {
	const raw = [];
	let cur = [];
	for (let i = 0; i < syls.length; i++) {
		cur.push(i);
		if (syls[i].phraseEnd) {
			raw.push(cur);
			cur = [];
		}
	}
	if (cur.length) raw.push(cur);
	const short = (p) => p.length < size / 3;
	const fits = (a, b) => a.length + b.length <= 1.5 * size;
	const merged = [];
	for (const p of raw) {
		const prev = merged[merged.length - 1];
		if (prev && short(prev) && fits(prev, p)) prev.push(...p);
		else merged.push([...p]);
	}
	if (merged.length > 1) {
		const last = merged[merged.length - 1], prev = merged[merged.length - 2];
		if (short(last) && fits(prev, last)) prev.push(...merged.pop());
	}
	const out = [];
	for (const p of merged) {
		if (p.length <= 1.5 * size) {
			out.push(p);
			continue;
		}
		const k = Math.ceil(p.length / size);
		let start = 0;
		for (let c = 1; c < k; c++) {
			const target = Math.round(c * p.length / k);
			let cut = -1;
			for (let i = start + 1; i < p.length; i++) if (syls[p[i - 1]].wordEnd && !syls[p[i]].melisma && (cut < 0 || Math.abs(i - target) < Math.abs(cut - target))) cut = i;
			if (cut < 0) break;
			out.push(p.slice(start, cut));
			start = cut;
		}
		out.push(p.slice(start));
	}
	return out;
}
/**
* One line onto one phrase's notes (see the file's comment). The last note ends the phrase, and
* only it. `from[k]` is the line's syllable note k sings (a held vowel: the syllable it holds).
*/
function fitLine(line, phrase) {
	const n = line.length;
	if (!n) return {
		notes: [],
		from: []
	};
	const notes = phrase.map(([midi, beats]) => ({
		midi,
		beats
	}));
	while (notes.length < n) {
		let k = 0;
		for (let i = 1; i < notes.length; i++) if (notes[i].beats > notes[k].beats) k = i;
		const half = notes[k].beats / 2;
		notes.splice(k, 1, {
			midi: notes[k].midi,
			beats: half
		}, {
			midi: notes[k].midi,
			beats: half
		});
	}
	while (notes.length > 2 * n) {
		let k = 0;
		const last = notes.length > 2 ? notes.length - 2 : notes.length - 1;
		for (let i = 1; i < last; i++) if (notes[i].beats + notes[i + 1].beats < notes[k].beats + notes[k + 1].beats) k = i;
		notes.splice(k, 2, {
			midi: notes[k].midi,
			beats: notes[k].beats + notes[k + 1].beats
		});
	}
	const m = notes.length;
	const at = (j) => n - 1 - Math.floor((m - 1 - j) * n / m);
	return {
		notes: notes.map((note, j) => {
			const s = line[at(j)];
			const syl = j > 0 && at(j - 1) === at(j) ? {
				text: "~",
				onset: [],
				nucleus: s.nucleus,
				coda: [],
				melisma: true,
				wordEnd: s.wordEnd,
				phraseEnd: false,
				...s.offglideShare !== void 0 ? { offglideShare: s.offglideShare } : {}
			} : {
				...s,
				phraseEnd: false
			};
			if (j === m - 1) syl.phraseEnd = true;
			return {
				midi: note.midi,
				beats: note.beats,
				syl
			};
		}),
		from: notes.map((_, j) => at(j))
	};
}
/**
* The whole song: every line on its phrase, `shift` semitones from the tune's pitch. `from[k]` is
* the index in `syls` of the syllable note k sings.
*/
function fitSong(tune, syls, shift = 0) {
	const notes = [], from = [];
	lines(syls, phraseSize(tune)).forEach((line, k) => {
		const f = fitLine(line.map((i) => syls[i]), tune.phrases[k % tune.phrases.length]);
		for (const n of f.notes) notes.push({
			...n,
			midi: n.midi + shift
		});
		for (const j of f.from) from.push(line[j]);
	});
	return {
		notes,
		from
	};
}
/** The words a tune is sung on when none are given: "la" on every note. */
function la(tune) {
	return tune.phrases.map((p) => p.map(() => "la").join(" ")).join("\n");
}
export { fitLine, fitSong, la, lines, phraseSize };
