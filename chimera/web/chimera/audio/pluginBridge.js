// src/audio/pluginBridge.ts
/** Whether this page is the plugin's editor. */
var inPlugin = typeof window !== "undefined" && window.ipc !== void 0;
var same = (id) => ({
	id,
	toParam: (v) => v,
	fromParam: (v) => v
});
/** The host parameter behind each voice setting. Every other setting is saved with the project. */
var SOURCE_PARAMS = {
	pressure: "breath",
	tension: "pressed",
	brightness: "bright",
	breathiness: "breathy",
	roughness: "rough",
	fry: "fry",
	glide: "glide",
	vibratoRate: "vibrato_rate",
	vibratoDepth: "vibrato"
};
var ARTIC_PARAMS = {
	lipWidth: {
		id: "rounding",
		toParam: (v) => 1 - v,
		fromParam: (v) => 1 - v
	},
	lipAp: same("lips_open"),
	lipProt: same("lip_protrude"),
	jaw: same("jaw"),
	tbX: same("tongue_x"),
	tbY: same("tongue_y"),
	ttX: same("tongue_tip_x"),
	ttY: same("tongue_tip_y"),
	root: same("tongue_root"),
	ttCurl: same("tip_curl"),
	labiodental: same("labiodental"),
	lateral: same("lateral"),
	velum: same("soft_palate"),
	larynx: same("larynx"),
	epilarynx: same("ring"),
	ventricular: same("false_folds")
};
/** The output gain parameter's range (dB), which the top bar's 0..1 slider spans. */
var GAIN_MIN = -30;
var volumeToDb = (v) => GAIN_MIN + v * 42;
/** A gesture ends this long after its last value, so controls needn't know about hosts (ms). */
var GESTURE_IDLE = 300;
var gestures = /* @__PURE__ */ new Map();
/** The state revision this page last adopted: a command from before a restore is dropped there. */
var revision = -1;
/** A command to Rust. */
function ipc(message) {
	if (typeof window !== "undefined") window.ipc?.postMessage(JSON.stringify({
		...message,
		rev: revision
	}));
}
/** Move a host parameter (plain value), as one gesture until the moves stop. */
function setParam(id, value) {
	const open = gestures.get(id);
	if (open !== void 0) clearTimeout(open);
	gestures.set(id, setTimeout(() => {
		gestures.delete(id);
		ipc({
			type: "paramEnd",
			id
		});
	}, GESTURE_IDLE));
	ipc({
		type: "param",
		id,
		value: typeof value === "boolean" ? value ? 1 : 0 : value
	});
}
/** Split a message for the worklet into host parameters and what the project saves. */
function sendToPlugin(m) {
	switch (m.type) {
		case "body":
			ipc({
				type: "body",
				body: m.body
			});
			break;
		case "source": {
			const rest = {};
			for (const [k, v] of Object.entries(m.values)) if (SOURCE_PARAMS[k]) setParam(SOURCE_PARAMS[k], v);
			else rest[k] = v;
			if (Object.keys(rest).length) ipc({
				type: "source",
				values: rest
			});
			break;
		}
		case "artic": {
			const rest = {};
			for (const [k, v] of Object.entries(m.values)) {
				const map = ARTIC_PARAMS[k];
				if (map) setParam(map.id, map.toParam(v));
				else rest[k] = v;
			}
			if (Object.keys(rest).length || m.tipFree !== void 0) ipc({
				type: "artic",
				values: rest,
				tipFree: m.tipFree
			});
			break;
		}
		case "stopSpeech":
			ipc({ type: "stopSpeech" });
			break;
		case "beat":
		case "beatHit": ipc({ ...m });
	}
}
export { ARTIC_PARAMS, SOURCE_PARAMS, inPlugin, ipc, sendToPlugin, setParam, volumeToDb };
