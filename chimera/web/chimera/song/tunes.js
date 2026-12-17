import { DEMO_SONGS } from "../wasm/engine.js";
// src/song/tunes.ts
/**
* Sing's tunes, named for how they sound: melodies anyone's words are fitted to (fit.ts). All are
* written for this instrument except Twinkle (traditional). Each phrase is one line of lyrics; a song longer than the tune goes round again.
* Notes are [midi, beats], at the female voice's pitch; `octave` shifts the other bodies, as the
* demo songs do. Phrases end on a long note: the breath before the next line comes out of it.
* After the moods come the engine's other demo songs (contributed ones among them), by name and
* with their own words.
*/
/** the demo songs the moods take their melodies from */
var borrowed = /* @__PURE__ */ new Set();
/** a demo song's melody (the engine's catalog, shared with `chimera render song`) cut into phrases of `sizes` notes */
function fromDemo(id, name, demo, sizes) {
	const d = DEMO_SONGS.find((s) => s.name === demo);
	borrowed.add(demo);
	let at = 0;
	const phrases = sizes.map((n) => d.notes.slice(at, at += n).map(([m, b]) => [m, b]));
	return {
		id,
		name,
		bpm: d.bpm,
		octave: d.octave,
		phrases
	};
}
var MOODS = [
	fromDemo("dreamy", "Dreamy", "Made of air", [9, 10]),
	{
		id: "joyful",
		name: "Joyful",
		bpm: 104,
		octave: {
			male: -1,
			female: 0,
			child: 0
		},
		phrases: [
			[
				[64, 1],
				[64, 1],
				[67, 1],
				[69, 1],
				[67, 1.5],
				[64, .5],
				[62, 2]
			],
			[
				[60, 1],
				[62, 1],
				[64, 1],
				[67, 1],
				[64, 1.5],
				[62, .5],
				[60, 2]
			],
			[
				[69, 1],
				[69, 1],
				[72, 1],
				[69, 1],
				[67, 1.5],
				[64, .5],
				[67, 2]
			],
			[
				[65, 1],
				[64, 1],
				[62, 1],
				[64, 1],
				[62, 1],
				[59, 1],
				[60, 2]
			]
		]
	},
	{
		id: "somber",
		name: "Somber",
		bpm: 76,
		octave: {
			male: -1,
			female: 0,
			child: 0
		},
		phrases: [
			[
				[57, 1],
				[60, 1],
				[64, 1.5],
				[62, .5],
				[60, 1],
				[59, 1],
				[57, 2]
			],
			[
				[57, 1],
				[60, 1],
				[64, 1],
				[67, 1],
				[65, 1.5],
				[64, .5],
				[64, 2]
			],
			[
				[65, 1],
				[64, 1],
				[62, 1],
				[60, 1],
				[62, 1.5],
				[60, .5],
				[59, 2]
			],
			[
				[57, 1],
				[59, 1],
				[60, 1],
				[62, 1],
				[64, 1],
				[59, 1],
				[57, 2]
			]
		]
	},
	{
		id: "playful",
		name: "Playful",
		bpm: 120,
		octave: {
			male: -1,
			female: 0,
			child: 0
		},
		phrases: [
			[
				[67, .5],
				[67, .5],
				[64, .5],
				[67, .5],
				[69, 1],
				[67, 1],
				[64, .5],
				[62, .5],
				[60, 1],
				[62, 2]
			],
			[
				[60, .5],
				[60, .5],
				[62, .5],
				[64, .5],
				[67, 1],
				[64, 1],
				[62, .5],
				[60, .5],
				[62, 1],
				[64, 2]
			],
			[
				[67, .5],
				[67, .5],
				[69, .5],
				[71, .5],
				[72, 1],
				[71, 1],
				[69, .5],
				[67, .5],
				[64, 1],
				[67, 2]
			],
			[
				[69, .5],
				[67, .5],
				[64, .5],
				[62, .5],
				[60, 1],
				[62, 1],
				[64, .5],
				[62, .5],
				[60, 1],
				[60, 2]
			]
		]
	},
	{
		id: "gentle",
		name: "Gentle",
		bpm: 96,
		octave: {
			male: -1,
			female: 0,
			child: 0
		},
		phrases: [
			[
				[65, 2],
				[69, 1],
				[72, 2],
				[69, 1],
				[67, 2],
				[65, 1],
				[67, 3]
			],
			[
				[65, 2],
				[69, 1],
				[72, 2],
				[74, 1],
				[72, 2],
				[69, 1],
				[67, 3]
			],
			[
				[70, 2],
				[69, 1],
				[67, 2],
				[65, 1],
				[64, 2],
				[65, 1],
				[67, 3]
			],
			[
				[65, 2],
				[69, 1],
				[67, 2],
				[64, 1],
				[62, 2],
				[64, 1],
				[65, 3]
			]
		]
	},
	fromDemo("twinkle", "Twinkle, twinkle", "Twinkle, twinkle", [7, 7])
];
/** every other demo song as written: one phrase, its own words (a song added to the engine's catalog shows up here) */
var SONGS = DEMO_SONGS.filter((d) => !borrowed.has(d.name)).map((d) => ({
	id: `song:${d.name}`,
	name: d.name,
	bpm: d.bpm,
	octave: d.octave,
	phrases: [d.notes.map(([m, b]) => [m, b])],
	lyrics: d.lyrics
}));
var TUNES = [...MOODS, ...SONGS];
export { TUNES };
