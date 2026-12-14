#version 100
#ifdef GL_ES
precision mediump float;
#endif
// A layer stream: the picture on the left half, how much it covers on the right half (grey).
// Out: the picture with that as its alpha. The picture is already multiplied by it (drawn on black),
// so the mixer lays it over with  shown = layer + (1 - alpha) * below.
varying vec2 v_texcoord;
uniform sampler2D tex;
void main () {
  vec3 color = texture2D(tex, vec2(v_texcoord.x * 0.5, v_texcoord.y)).rgb;
  float alpha = texture2D(tex, vec2(0.5 + v_texcoord.x * 0.5, v_texcoord.y)).g;
  gl_FragColor = vec4(color, alpha);
}
