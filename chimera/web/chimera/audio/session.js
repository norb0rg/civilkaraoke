// src/audio/session.ts
function preferPlaybackSession(nav = typeof navigator === "undefined" ? void 0 : navigator) {
	const session = nav?.audioSession;
	if (!session || session.type === "playback") return;
	try {
		session.type = "playback";
	} catch {}
}
export { preferPlaybackSession };
