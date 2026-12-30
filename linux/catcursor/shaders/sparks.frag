#version 330 core
// Draws the superhero particles. Must match _shader.c. Blending uses premultiplied alpha.
flat in vec4 ab, color, shape;
uniform vec4 view;
uniform vec2 pixels;
out vec4 result;

float fade(float hi, float lo, float x) {
    return 1 - smoothstep(lo, hi, x);
}

vec4 shade(vec2 p) {
    vec2 a = ab.xy, b = ab.zw;
    float aa = length(view.zw / pixels) * .7, r = shape.x, A = color.a;
    vec3 col = color.rgb;
    int kind = int(shape.z);
    if (kind == 0) { // lightning: white core, coloured edge, soft glow
        vec2 ba = b - a;
        float t = clamp(dot(p - a, ba) / max(dot(ba, ba), 1e-4), 0.0, 1.0), w = mix(shape.x, shape.y, t),
              d = length(p - a - ba * t);
        float edge = clamp(.5 - (d - w * 1.25 - .5) / aa, 0.0, 1.0),
              glow = .34 * exp(-d * d / (w * w * 5 + 2)) * step(.05, w);
        float al = max(edge, glow) * A;
        return vec4(col * al, al);
    }
    if (kind == 7) {
        vec2 ba = b - a;
        float t = clamp(dot(p - a, ba) / max(dot(ba, ba), 1e-4), 0.0, 1.0),
              al = clamp(.5 - (length(p - a - ba * t) - mix(shape.x, shape.y, t) * .55) / aa, 0.0, 1.0) * A;
        return vec4(al);
    }
    vec2 q = (p - a) / max(r, .01);
    float e = aa / max(r, .01), cs = cos(shape.w), sn = sin(shape.w);
    vec2 g = vec2(q.x * cs + q.y * sn, -q.x * sn + q.y * cs);
    if (kind == 1) { // flame: a drop with a hot middle
        float d = length(vec2(q.x * (1 + max(0.0, q.y) * .55), q.y * (q.y > 0 ? .78 : 1.0)));
        float al = fade(1.0, .72, d) * A;
        return vec4(mix(col, vec3(1, .96, .72), fade(.62, .1, length(q + vec2(0, .22)))) * al, al);
    }
    if (kind == 2) { // snowflake: six arms with a dark enough edge for white pages
        float an = atan(g.y, g.x), s6 = 3.14159265 / 3;
        an = abs(fract(an / s6 + .5) - .5) * s6;
        vec2 h = length(g) * vec2(cos(an), sin(an));
        float d = max(h.y - .09, h.x - 1);
        vec2 n = h - vec2(.52, 0);
        d = min(d, max(abs(n.y - n.x * 1.0) - .09, max(n.x - .26, -n.x)));
        float in1 = clamp(.5 - d / e, 0.0, 1.0), rim = clamp(.5 - (d - .13) / e, 0.0, 1.0) * .85;
        float al = max(in1, rim) * A;
        return vec4(mix(col, vec3(1), in1) * al, al);
    }
    if (kind == 3) { // four-pointed star
        vec2 h = abs(g);
        float d = (sqrt(h.x) + sqrt(h.y)) - 1;
        float al = clamp(.5 - d / (e * 1.5 + .02), 0.0, 1.0), glow = .25 * exp(-dot(g, g) * 5);
        float k = max(al, glow) * A;
        return vec4(mix(col, vec3(1), fade(-.35, -.75, d)) * k, k);
    }
    if (kind == 4) { // ring on the ground
        vec2 h = vec2(q.x, q.y / .5);
        float d = abs(length(h) - .86) - .09;
        float al = clamp(.5 - d / (e * 1.6), 0.0, 1.0) * A * .9;
        return vec4(col * al, al);
    }
    if (kind == 5) { // smoke
        float d = min(length(g - vec2(.25, .1)) / .72,
                      min(length(g + vec2(.32, -.08)) / .62, length(g + vec2(0, .28)) / .66));
        float al = fade(1.0, .55, d) * A;
        return vec4(col * al, al);
    }
    float d = max(max(abs(g.x), abs(g.y)), (abs(g.x) + abs(g.y)) * .72) - .8;
    float inn = clamp(.5 - (d + .16) / e, 0.0, 1.0), all = clamp(.5 - d / e, 0.0, 1.0) * A; // stone
    return vec4(mix(vec3(.98, .97, .95), col * (q.y > 0 ? 1.12 : .85), inn) * all, all);
}

void main() {
    vec2 p = gl_FragCoord.xy / pixels;
    result = shade(view.xy + vec2(p.x, 1 - p.y) * view.zw);
    if (result.a <= 1e-4) discard;
}
