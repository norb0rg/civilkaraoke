// src/wasm/chimera.ts
var e = null, t = null, n = null;
function r(r) {
	return n || (n = (async () => {
		let n;
		if (r && typeof r != "string") n = await WebAssembly.compile(r);
		else {
			let e = r ?? (await import("./chimera-BxzZLPky.js")).default, t = await fetch(e);
			if (!t.ok) throw Error(`engine: ${e}: HTTP ${t.status}`);
			n = await WebAssembly.compile(await t.arrayBuffer());
		}
		if (WebAssembly.Module.imports(n).length) throw Error("engine: the wasm module must not have imports");
		t = (await WebAssembly.instantiate(n, {})).exports, e = n;
	})(), n.catch(() => n = null), n);
}
function i() {
	if (!e) throw Error("engine not loaded (await initChimera())");
	return e;
}
function a() {
	if (!t) throw Error("engine not loaded (await initChimera())");
	return t;
}
var o = new TextEncoder(), s = new TextDecoder();
function c(e, t = {}) {
	let n = a(), r = o.encode(JSON.stringify({
		fn: e,
		...t
	})), i = n.chimera_alloc(r.length);
	new Uint8Array(n.memory.buffer, i, r.length).set(r);
	let c = n.chimera_call(i, r.length);
	n.chimera_free(i, r.length);
	let l = s.decode(new Uint8Array(n.memory.buffer, n.chimera_result_ptr(), n.chimera_result_len())), u = JSON.parse(l);
	if (c !== 0) throw Error(`engine ${e}: ${u.error}`);
	return u;
}
export { i as n, r, c as t };
