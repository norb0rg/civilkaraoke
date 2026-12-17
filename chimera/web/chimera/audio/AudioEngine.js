import processor_default from "../worklet/processor.js";
import { chimeraModule } from "../wasm/chimera.js";
import { inPlugin, ipc, sendToPlugin, setParam, volumeToDb } from "./pluginBridge.js";
import { SampleAnalyser } from "./sampleAnalyser.js";
import { preferPlaybackSession } from "./session.js";
// src/audio/AudioEngine.ts
/**
* Main-thread side of the audio engine: AudioContext + worklet node + analyser, coalesced
* parameter messages (at most one per animation frame per kind) and telemetry fan-out.
*/
var ANALYSER_SIZE = 4096;
var ANALYSER_SMOOTHING = .6;
var FAST_ANALYSER_SIZE = 2048;
var FULL_RATE = 48e3;
var LIGHT_RATE = 32e3;
/** the averaged load (see watchLoad) past which the device can't keep up, and back under which it can */
var OVERLOADED = .9;
var KEEPING_UP = .6;
var AVERAGE_S = 2;
/** a reading counts as no more than this: a stall (a hidden tab, a laptop asleep, a busy moment)
* mustn't alone make a fast device look slow, so it takes ~1 s of overload at least to fall back */
var MOST = 1.5;
/** how long a start or rebuild waits for the context to run */
var RESUME_WAIT_MS = 3e3;
/** the first moments' load is the wasm compiling, not the device's speed */
var WARM_UP_MS = 2e3;
var AudioEngine = class {
	ctx = null;
	node = null;
	analyser = null;
	/** unsmoothed, short-window analyser for the spectrogram */
	analyserFast = null;
	/** long time-domain window for the waveform scope */
	analyserScope = null;
	master = null;
	/** "close mic" chain: proximity bass, presence, compression (beatboxers cup the mic) */
	micIn = null;
	micOn = false;
	latest = null;
	/** performance.now() when `latest` arrived */
	latestAt = 0;
	latestCreature = null;
	/** load of the most recent telemetry of either kind */
	load = 0;
	sampleRate = FULL_RATE;
	/** the device couldn't keep up at the full rate: the voice runs at the lighter one */
	light = false;
	/** the device can't keep up even so: the voice breaks up or goes silent */
	overloaded = false;
	slowLoad = 0;
	loadAt = 0;
	builtAt = 0;
	rebuilding = false;
	triedLighter = false;
	statusListeners = /* @__PURE__ */ new Set();
	rebuiltListeners = /* @__PURE__ */ new Set();
	listeners = /* @__PURE__ */ new Set();
	pendingArtic = null;
	pendingTipFree;
	pendingSource = null;
	pendingCParams = null;
	flushScheduled = false;
	readyListeners = /* @__PURE__ */ new Set();
	plannedListeners = /* @__PURE__ */ new Set();
	/** most recent planned utterance (for timelines) */
	lastPlan = null;
	speakId = 0;
	error = null;
	/** The human voice's clock now (s), extrapolated from the latest telemetry; null if none. */
	voiceClock() {
		if (!this.latest) return null;
		return this.latest.t.clock + Math.min(.25, (performance.now() - this.latestAt) / 1e3);
	}
	tap = null;
	/** What the speakers play, as a media stream (to record a clip); null before start(). */
	recordStream() {
		if (!this.ctx || !this.master) return null;
		if (!this.tap) {
			this.tap = this.ctx.createMediaStreamDestination();
			this.master.connect(this.tap);
		}
		return this.tap.stream;
	}
	get running() {
		return !!this.ctx && this.ctx.state === "running";
	}
	async start() {
		if (this.ctx) {
			await this.ctx.resume();
			return;
		}
		await this.build(FULL_RATE);
	}
	/**
	* The context, the worklet and the graph, at this rate; they replace the current ones only once
	* built (a failure leaves things as they were).
	*/
	async build(rate) {
		preferPlaybackSession();
		const ctx = new AudioContext({
			latencyHint: "interactive",
			sampleRate: rate
		});
		const resumed = ctx.resume().catch(() => {});
		let node;
		try {
			await ctx.audioWorklet.addModule(processor_default);
			node = new AudioWorkletNode(ctx, "chimera", {
				numberOfInputs: 0,
				numberOfOutputs: 1,
				outputChannelCount: [2],
				processorOptions: { module: chimeraModule() }
			});
		} catch (e) {
			ctx.close().catch(() => {});
			throw e;
		}
		const old = this.ctx;
		if (this.node) this.node.port.onmessage = null;
		this.ctx = ctx;
		this.sampleRate = ctx.sampleRate;
		this.node = node;
		this.tap = null;
		this.latest = null;
		this.latestCreature = null;
		this.lastPlan = null;
		this.builtAt = this.loadAt = performance.now();
		this.slowLoad = 0;
		if (old) old.close().catch(() => {});
		const master = ctx.createGain();
		master.gain.value = .8;
		this.master = master;
		const analyser = ctx.createAnalyser();
		analyser.fftSize = ANALYSER_SIZE;
		analyser.smoothingTimeConstant = ANALYSER_SMOOTHING;
		this.analyser = analyser;
		const fast = ctx.createAnalyser();
		fast.fftSize = FAST_ANALYSER_SIZE;
		fast.smoothingTimeConstant = 0;
		this.analyserFast = fast;
		const scope = ctx.createAnalyser();
		scope.fftSize = 16384;
		this.analyserScope = scope;
		const shelf = ctx.createBiquadFilter();
		shelf.type = "lowshelf";
		shelf.frequency.value = 120;
		shelf.gain.value = 9;
		const presence = ctx.createBiquadFilter();
		presence.type = "peaking";
		presence.frequency.value = 3500;
		presence.Q.value = .8;
		presence.gain.value = 3;
		const comp = ctx.createDynamicsCompressor();
		comp.threshold.value = -28;
		comp.knee.value = 8;
		comp.ratio.value = 5;
		comp.attack.value = .002;
		comp.release.value = .12;
		const makeup = ctx.createGain();
		makeup.gain.value = 2.2;
		shelf.connect(presence).connect(comp).connect(makeup).connect(master);
		this.micIn = shelf;
		node.connect(this.micOn ? shelf : master);
		master.connect(ctx.destination);
		master.connect(analyser);
		master.connect(fast);
		master.connect(scope);
		node.port.onmessage = (e) => this.receive(e.data);
		const resume = () => void ctx.resume().catch(() => {});
		for (const ev of ["pointerdown", "keydown"]) window.addEventListener(ev, resume, {
			once: true,
			capture: true
		});
		await Promise.race([resumed.then(() => ctx.resume()), new Promise((r) => setTimeout(r, RESUME_WAIT_MS))]);
	}
	/**
	* Whether the audio thread keeps up, from the worklet's load (render time over the block's
	* time). Averaged over ~2 s, past the start's warm-up: over 90 %, the device can't keep up,
	* and the voice breaks up or goes silent. At 48 kHz it then rebuilds at 32 kHz, once; at 32 kHz
	* it says so. A fast device never comes near (about 30-40 %), so its sound doesn't change.
	*/
	watchLoad(load) {
		this.load = load;
		const t = performance.now();
		const dt = Math.min(.1, (t - this.loadAt) / 1e3);
		this.loadAt = t;
		if (t - this.builtAt < WARM_UP_MS || this.rebuilding) return;
		this.slowLoad += (Math.min(MOST, load) - this.slowLoad) * dt / AVERAGE_S;
		if (this.slowLoad > OVERLOADED && this.sampleRate > LIGHT_RATE && !this.triedLighter) this.rebuildLighter();
		else if (this.slowLoad > OVERLOADED) this.setOverloaded(true);
		else if (this.slowLoad < KEEPING_UP) this.setOverloaded(false);
	}
	setOverloaded(on) {
		if (on === this.overloaded) return;
		this.overloaded = on;
		for (const l of this.statusListeners) l();
	}
	/** The lighter rate for a device that can't keep up: ~40 % less work, output up to 16 kHz. */
	async rebuildLighter() {
		this.rebuilding = this.triedLighter = true;
		const load = this.load;
		try {
			await this.build(LIGHT_RATE);
		} catch (e) {
			console.error("audio: couldn't rebuild at the lighter rate:", e);
			return;
		} finally {
			this.rebuilding = false;
		}
		console.warn(`audio: this device can't keep up at ${FULL_RATE} Hz (engine load ${Math.round(load * 100)} %): running at ${this.sampleRate} Hz`);
		this.light = true;
		for (const l of this.statusListeners) l();
		for (const l of this.rebuiltListeners) l();
	}
	/** Called when `light` or `overloaded` changes. */
	onStatus(l) {
		this.statusListeners.add(l);
		return () => this.statusListeners.delete(l);
	}
	/** Called after the audio was rebuilt lighter, with a fresh engine that knows nothing yet. */
	onRebuilt(l) {
		this.rebuiltListeners.add(l);
		return () => this.rebuiltListeners.delete(l);
	}
	/** In the plugin there's no Web Audio: the same analysers, fed with what the audio thread sends. */
	pluginAnalysers() {
		const slow = new SampleAnalyser(ANALYSER_SIZE, ANALYSER_SMOOTHING);
		const fast = new SampleAnalyser(FAST_ANALYSER_SIZE, 0);
		this.analyser = slow;
		this.analyserFast = fast;
		return { feed: (samples) => {
			slow.push(samples);
			fast.push(samples);
		} };
	}
	/** The plugin's host sets the rate and runs the engine: there's nothing to rebuild lighter. */
	noteLoad(load) {
		if (inPlugin) this.load = load;
		else this.watchLoad(load);
	}
	/** A message from the engine: the worklet's, or the plugin's as the page's poll decodes it. */
	receive(m) {
		if (m.type === "telemetry") {
			this.latest = m;
			this.latestAt = performance.now();
			this.latestCreature = null;
			this.noteLoad(m.load);
			for (const l of this.listeners) l(m);
		} else if (m.type === "ctelemetry") {
			this.latestCreature = m;
			this.latest = null;
			this.noteLoad(m.load);
		} else if (m.type === "planned") {
			this.lastPlan = m;
			for (const l of this.plannedListeners) l(m);
		} else if (m.type === "ready") for (const l of this.readyListeners) l();
		else if (m.type === "error") {
			this.error = m.message;
			console.error("worklet:", m.message);
		}
	}
	onTelemetry(l) {
		this.listeners.add(l);
		return () => this.listeners.delete(l);
	}
	onPlanned(l) {
		this.plannedListeners.add(l);
		return () => this.plannedListeners.delete(l);
	}
	/** Send a gestural plan (times relative to now). Returns the request id. */
	schedule(plan, replace = true) {
		const id = ++this.speakId;
		this.send({
			type: "schedule",
			gestures: plan.gestures,
			segments: plan.segments,
			end: plan.end,
			id,
			replace
		});
		return id;
	}
	/** Switch voice ("human" or a creature id), starting the creature from the given settings. */
	setCreature(id, params) {
		this.pendingCParams = null;
		this.send({
			type: "creature",
			id,
			params
		});
	}
	setCreatureParams(values) {
		this.pendingCParams = {
			...this.pendingCParams ?? {},
			...values
		};
		this.scheduleFlush();
	}
	playCall(id, pitch, amp) {
		this.send({
			type: "call",
			id,
			pitch,
			amp
		});
	}
	stopCall() {
		this.send({ type: "stopCall" });
	}
	stopSpeech() {
		this.send({ type: "stopSpeech" });
	}
	/** The output's RMS over the fast analyser's window (~40 ms); 0 before start(). */
	level() {
		const a = this.analyserFast;
		if (!a) return 0;
		const buf = new Float32Array(a.fftSize);
		a.getFloatTimeDomainData(buf);
		let s = 0;
		for (const x of buf) s += x * x;
		return Math.sqrt(s / buf.length);
	}
	/**
	* Resolves once the output has stayed below `floor` for `hold` s, or after `max` s: a clip
	* mustn't open on the tail of what was sounding (a stopped song keeps ringing for a moment).
	*/
	async quiet(floor = .003, hold = .15, max = 2) {
		const t0 = performance.now();
		let since = t0;
		while (performance.now() - t0 < max * 1e3) {
			const t = performance.now();
			if (this.level() >= floor) since = t;
			else if (t - since >= hold * 1e3) return;
			await new Promise((r) => setTimeout(r, 20));
		}
	}
	onReady(l) {
		this.readyListeners.add(l);
		return () => this.readyListeners.delete(l);
	}
	send(m) {
		if (inPlugin) sendToPlugin(m);
		else this.node?.port.postMessage(m);
	}
	/** A key on the page went down or up. */
	pluginNote(midi, on, velocity) {
		ipc({
			type: "note",
			midi,
			on,
			velocity
		});
	}
	pluginLyrics(text) {
		ipc({
			type: "lyrics",
			text
		});
	}
	pluginCursor(index) {
		ipc({
			type: "cursor",
			index
		});
	}
	pluginMode(mode) {
		ipc({
			type: "mode",
			mode
		});
	}
	pluginHold(on) {
		ipc({
			type: "hold",
			on
		});
	}
	/** The text to say changed: Rust plans its lines. */
	pluginSpeech(edit) {
		ipc({
			type: "speech",
			...edit
		});
	}
	pluginSpeechCursor(index) {
		ipc({
			type: "speechCursor",
			index
		});
	}
	/** Say the next line, as a note at the natural pitch would. */
	pluginSpeak() {
		ipc({ type: "speak" });
	}
	/** Say this once. */
	pluginSayIpa(ipa) {
		ipc({
			type: "sayIpa",
			ipa
		});
	}
	/** Whether the sequencer follows the host's transport. */
	pluginFollowHost(on) {
		ipc({
			type: "followHost",
			on
		});
	}
	/** Route the voice through the close-mic chain (on) or straight to the output (off). */
	setMic(on) {
		if (inPlugin) return ipc({
			type: "mic",
			on
		});
		if (on === this.micOn) return;
		this.micOn = on;
		if (!this.node || !this.master || !this.micIn) return;
		this.node.disconnect();
		this.node.connect(on ? this.micIn : this.master);
	}
	setBeat(m) {
		this.send({
			type: "beat",
			...m
		});
	}
	/** End the sung note (open-ended gestures) with this tag. */
	release(tag) {
		this.send({
			type: "release",
			tag
		});
	}
	setSungVibrato(cents) {
		this.send({
			type: "sungVibrato",
			cents
		});
	}
	/** Gestures planned on the main thread, times relative to arrival + lead (live playing). */
	scheduleGestures(gestures, lead = .006) {
		this.send({
			type: "schedule",
			gestures,
			segments: [],
			end: 0,
			id: ++this.speakId,
			replace: false,
			lead
		});
	}
	beatHit(id, note, accent) {
		this.send({
			type: "beatHit",
			id,
			note,
			accent
		});
	}
	setVolume(v) {
		if (inPlugin) setParam("gain", volumeToDb(v));
		else if (this.master && this.ctx) this.master.gain.setTargetAtTime(v, this.ctx.currentTime, .02);
	}
	setBody(body) {
		this.send({
			type: "body",
			body
		});
	}
	gate(level) {
		this.send({
			type: "gate",
			level
		});
	}
	/** Coalesced: many calls within a frame become one message. (In the plugin Rust merges them.) */
	setArtic(values, tipFree) {
		if (inPlugin) return this.send({
			type: "artic",
			values,
			tipFree
		});
		this.pendingArtic = {
			...this.pendingArtic ?? {},
			...values
		};
		if (tipFree !== void 0) this.pendingTipFree = tipFree;
		this.scheduleFlush();
	}
	setSource(values) {
		if (inPlugin) return this.send({
			type: "source",
			values
		});
		this.pendingSource = {
			...this.pendingSource ?? {},
			...values
		};
		this.scheduleFlush();
	}
	scheduleFlush() {
		if (this.flushScheduled) return;
		this.flushScheduled = true;
		const flush = () => {
			this.flushScheduled = false;
			if (this.pendingArtic || this.pendingTipFree !== void 0) {
				this.send({
					type: "artic",
					values: this.pendingArtic ?? {},
					tipFree: this.pendingTipFree
				});
				this.pendingArtic = null;
				this.pendingTipFree = void 0;
			}
			if (this.pendingSource) {
				this.send({
					type: "source",
					values: this.pendingSource
				});
				this.pendingSource = null;
			}
			if (this.pendingCParams) {
				this.send({
					type: "cparams",
					values: this.pendingCParams
				});
				this.pendingCParams = null;
			}
		};
		if (typeof requestAnimationFrame === "function") requestAnimationFrame(flush);
		else setTimeout(flush, 16);
	}
};
var engine = new AudioEngine();
export { AudioEngine, engine };
