// src/ui/render/geom.ts
var dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
var rotateAbout = (p, c, ang) => {
	const s = Math.sin(ang), co = Math.cos(ang);
	const dx = p.x - c.x, dy = p.y - c.y;
	return {
		x: c.x + dx * co - dy * s,
		y: c.y + dx * s + dy * co
	};
};
/** Catmull–Rom spline through points (centripetal-ish uniform), `per` samples per segment. */
function catmullRom(pts, per) {
	if (pts.length < 3) return pts.slice();
	const out = [];
	for (let i = 0; i < pts.length - 1; i++) {
		const p0 = pts[Math.max(0, i - 1)], p1 = pts[i], p2 = pts[i + 1], p3 = pts[Math.min(pts.length - 1, i + 2)];
		for (let k = 0; k < per; k++) {
			const t = k / per;
			const t2 = t * t, t3 = t2 * t;
			out.push({
				x: .5 * (2 * p1.x + (-p0.x + p2.x) * t + (2 * p0.x - 5 * p1.x + 4 * p2.x - p3.x) * t2 + (-p0.x + 3 * p1.x - 3 * p2.x + p3.x) * t3),
				y: .5 * (2 * p1.y + (-p0.y + p2.y) * t + (2 * p0.y - 5 * p1.y + 4 * p2.y - p3.y) * t2 + (-p0.y + 3 * p1.y - 3 * p2.y + p3.y) * t3)
			});
		}
	}
	out.push(pts[pts.length - 1]);
	return out;
}
export { catmullRom, dist, rotateAbout };
