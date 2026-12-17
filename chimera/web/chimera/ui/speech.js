import { create } from "../node_modules/zustand/esm/react.js";
import { inPlugin } from "../audio/pluginBridge.js";
import { EnglishG2P, MandarinLexicon, finnishPhrases, planPhrases, tokenizeIpa, turkishPhrases } from "../wasm/engine.js";
import { engine } from "../audio/AudioEngine.js";
import { ipaPhraseTexts } from "./skipped.js";
import { wordSpans } from "./words.js";
// src/ui/speech.ts
/**
* Main-thread speech planning: text/IPA → phrases → gestural plan → worklet. In the plugin Rust plans
* and plays, and this follows what it says (docs/plugin.md, "Speak").
*/
var g2p = new EnglishG2P();
/** the Mandarin front end's lexicon, loaded when lyrics first have Han characters */
var zh = new MandarinLexicon();
var useSpeech = create((set) => ({
	text: "Hello. Can you hear me?",
	ipa: false,
	rate: 1,
	lines: [],
	cursor: 0,
	edit: (e) => {
		set(e);
		if (inPlugin) engine.pluginSpeech(e);
	},
	setCursor: (i) => {
		set({ cursor: i });
		engine.pluginSpeechCursor(i);
	}
}));
var current = null;
/** the plan a stop cut short: its words are no longer being said */
var cutId = -1;
var listeners = /* @__PURE__ */ new Set();
engine.onPlanned((m) => {
	if (current && m.id === current.id) {
		current = {
			...current,
			offset: m.t0
		};
		for (const l of listeners) l(current);
	}
});
function onPlan(l) {
	listeners.add(l);
	return () => listeners.delete(l);
}
function currentPlan() {
	return current;
}
function ipaToPhrases(text) {
	return ipaPhraseTexts(text).map((p) => ({
		segments: tokenizeIpa(p),
		intonation: "statement",
		pause: .3,
		words: []
	}));
}
function transcribe(phrases) {
	return phrases.map((p) => p.segments.map((s) => (s.stress === 1 ? "ˈ" : s.stress === 2 ? "ˌ" : "") + s.ipa + (s.wordEnd ? " " : "")).join("").trim() + (p.intonation === "question" ? "?" : "")).join(" | ");
}
function speakPhrases(phrases, o) {
	const plan = planPhrases(phrases, {
		...o,
		t0: 0
	});
	current = {
		plan,
		offset: null,
		id: engine.schedule({
			gestures: plan.gestures.map((g) => ({
				...g,
				targets: { ...g.targets }
			})),
			segments: plan.segments,
			end: plan.end
		}),
		transcription: transcribe(phrases),
		words: wordSpans(phrases, plan)
	};
	for (const l of listeners) l(current);
	return current;
}
/** Say text: IPA, or words read as `lang` (English unless said). */
async function speakText(text, o) {
	if (!text.trim()) return null;
	let phrases;
	if (o.ipa) phrases = ipaToPhrases(text);
	else if (o.lang === "tr") phrases = turkishPhrases(text);
	else if (o.lang === "fi") phrases = finnishPhrases(text);
	else {
		try {
			await g2p.load();
		} catch {}
		phrases = g2p.toPhrases(text);
	}
	if (!phrases.length) return null;
	return speakPhrases(phrases, {
		...o,
		englishSpeech: o.ipa || (o.lang ?? "en") === "en"
	});
}
function stopSpeaking() {
	engine.stopSpeech();
	if (current) cutId = current.id;
}
/** Whether an utterance is sounding: scheduled (or waiting for the worklet) and not over or stopped. */
function speakingNow() {
	const p = current;
	if (!p || p.id === cutId) return false;
	const t = engine.voiceClock();
	if (p.offset === null || t === null) return true;
	return t - p.offset < p.plan.end;
}
/** The word being spoken now (null between words and once the speech is over or stopped). */
function spokenWordNow() {
	const p = current;
	const t = engine.voiceClock();
	if (!p || p.offset === null || t === null || p.id === cutId) return null;
	const pt = t - p.offset;
	const i = p.words.findIndex((w) => pt >= w.t0 && pt < w.t1 + .05);
	return i < 0 ? null : {
		key: `${p.id}:${i}`,
		text: p.words[i].text
	};
}
/** `spokenLine` values: bridge's NOT_SPEAKING and SAYING_PAD. */
var NOT_SPEAKING = -1;
var SAYING_PAD = -2;
var spokenSerial = -1;
/** Rust's spoken serial changed: fetch that plan, unless it has been replaced since it started. */
async function followSpoken(serial, line, generation, t0) {
	if (serial === spokenSerial) return;
	spokenSerial = serial;
	if (current) cutId = current.id;
	if (line === NOT_SPEAKING) return;
	const r = await fetch(line === SAYING_PAD ? "/speech/pad" : `/speech/${line}`, { cache: "no-store" });
	if (!r.ok) return;
	const got = await r.json();
	if (got.generation !== generation || serial !== spokenSerial) return;
	current = {
		plan: got.plan,
		offset: t0,
		id: serial,
		transcription: transcribe(got.phrases),
		words: wordSpans(got.phrases, got.plan)
	};
	for (const l of listeners) l(current);
}
export { currentPlan, followSpoken, g2p, ipaToPhrases, onPlan, speakPhrases, speakText, speakingNow, spokenWordNow, stopSpeaking, transcribe, useSpeech, zh };
