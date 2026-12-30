#version 330 core
// GLSL port of Sources/Renderer.swift, with the Linux rig and crop coordinates.
struct Prim {
    vec4 a, b, sh, up, info;
};
struct U {
    vec4 view, headC, headF, headL, headU, fur, fur2, eye;
    vec4 pupil, outline, line, inner, acc, p1, p2, p3;
};
layout(std140) uniform Rig {
    U u;
    Prim pr[128];
};
uniform vec2 offset;
uniform vec4 spots[192];
flat in ivec2 origin, limit;
out vec4 result;

float cross2(vec2 a, vec2 b) {
    return a.x * b.y - a.y * b.x;
}
// Exact distance to a capsule whose ends have different radii.
float cone(vec2 p, vec2 a, vec2 b, float ra, float rb) {
    vec2 ba = b - a;
    float l2 = dot(ba, ba), dr = ra - rb;
    if (l2 <= dr * dr + 1e-4) return min(length(p - a) - ra, length(p - b) - rb);
    float l = sqrt(l2);
    vec2 d = ba / l, q = p - a;
    vec2 w = vec2(abs(cross2(d, q)), dot(d, q));
    float s = dr / l, c = sqrt(max(0.0, 1 - s * s)), k = dot(w, vec2(-s, c));
    if (k < 0) return length(w) - ra;
    if (k > c * l) return length(w - vec2(0, l)) - rb;
    return dot(w, vec2(c, s)) - ra;
}
float smin(float a, float b, float k) {
    if (k < .01) return min(a, b);
    float h = max(k - abs(a - b), 0.0) / k;
    return min(a, b) - h * h * k * .25;
}
float cover(float d, float aa) {
    return clamp(.5 - d / aa, 0.0, 1.0);
}
float hash(vec2 p) {
    // Body cells use part * 3.1 + T * 4, head cells are centred on (7, 7).
    ivec2 cell = clamp(ivec2(p), ivec2(0), ivec2(47, 15));
    return spots[cell.y * 12 + cell.x / 4][cell.x % 4];
}

vec4 shade(vec2 at) {
    float s = u.view.x, aa = 1.3 / s;
    vec2 p = vec2(at.x, u.view.y - at.y) / s + offset;
    int n = int(u.view.z);
    float D = 1e3, best = -1e4, nearest = 1e3, S = 1e3, dh = 1e3, headZ = -1e4, dl = 1e3, legZ = -1e4;
    float dEar = 1e3, dEar2 = 1e3, contact = 1e3;
    bool duck = u.p3.z == 5;
    int win = 0, near = 0;
    float wt = 0, nt = 0;
    vec3 nrm = vec3(0, 0, 1);
    for (int i = 0; i < n; i++) {
        Prim q = pr[i];
        bool face = q.up.w < 0;
        float d = face ? 1e3 : cone(p, q.a.xy, q.b.xy, q.a.w, q.b.w);
        D = smin(D, d, q.up.w);
        vec2 ba = q.b.xy - q.a.xy;
        float t = clamp(dot(p - q.a.xy, ba) / max(dot(ba, ba), 1e-3), 0.0, 1.0);
        float z = mix(q.a.z, q.b.z, t);
        int part = int(q.info.x);
        float dn = part >= 13 ? d + 3 : d; // where parts melt together, the coat fills the gap, not the bill or cap
        if (dn < nearest) {
            nearest = dn;
            near = i;
            nt = t;
        }
        if (d < 0) {
            // The duck is short and round, so its parts are also seen end on. Which ball between a and b is in front
            // there: the exact one, or one of the ends. The others keep the nearest point of the middle line.
            float front = t;
            if (duck) {
                vec2 o = p - q.a.xy;
                float dr = q.b.w - q.a.w, dz = q.b.z - q.a.z, A = dr * dr - dot(ba, ba), B = q.a.w * dr + dot(o, ba);
                float disc = B * B - A * (q.a.w * q.a.w - dot(o, o));
                if (A < -1e-3 && disc > 0) front = clamp((-dz * sqrt(disc / (dz * dz - A)) - B) / A, 0.0, 1.0);
            }
            for (int e = 0; e < (duck ? 3 : 1); e++) {
                float te = e == 0 ? front : float(e - 1), r = mix(q.a.w, q.b.w, te);
                vec2 off = p - mix(q.a.xy, q.b.xy, te);
                float h = sqrt(max(r * r - dot(off, off), 0.0));
                float zz = mix(q.a.z, q.b.z, te) + h;
                if (duck && h <= 0) continue;
                if (part == 14 && dot(vec3(off, h), u.headU.xyz) < -.1 * r) continue; // the cap ends here
                if (zz > best) {
                    best = zz;
                    win = i;
                    wt = te;
                    nrm = vec3(off, h) / (r > 1e-5 ? r : 1.0);
                }
            }
        }
        if (face) { // flat: a to b is its middle, the radius half its width, up goes across
            vec3 along = q.b.xyz - q.a.xyz;
            vec2 off = p - q.a.xy;
            float det = cross2(along.xy, q.up.xy);
            if (abs(det) > 1e-3) {
                float ft = cross2(off, q.up.xy) / det, across = cross2(along.xy, off) / det;
                float zz = q.a.z + ft * along.z + across * q.up.z;
                if (abs(ft - .5) <= .51 && abs(across) <= mix(q.a.w, q.b.w, ft)) { // a little longer: no gap to the next
                    D = -1e3;
                    if (zz > best) {
                        best = zz;
                        win = i;
                        wt = ft;
                        nrm = normalize(cross(along, q.up.xyz));
                        if (nrm.z < 0) nrm = -nrm;
                    }
                }
            }
        }
        if (part == 2) {
            if (d < dh) {
                dh = d;
                headZ = z;
            }
        }
        if ((part == 4 || part == 6) && d > 0 && d < dl) {
            dl = d;
            legZ = z;
        }
        if (part == 8) {
            if (q.info.w > 0)
                dEar = min(dEar, d);
            else
                dEar2 = min(dEar2, d);
        }
        // The shadow lies on the ground, so it is as squashed as the ground is.
        vec2 gy = vec2(1, 2.1);
        float ds = cone(p * gy, q.sh.xy * gy, q.sh.zw * gy, q.a.w * .85, q.b.w * .85);
        S = smin(S, ds, 6);
        if (part == 7) contact = min(contact, ds);
    }
    float inside = cover(D, aa), ow = u.p1.y, rim = cover(D - ow, aa);
    float shadow =
        u.p3.x * (.85 * (1 - smoothstep(-12.0, 9.0, S)) + .75 * (1 - smoothstep(-5.0, 8.0, contact)));
    float halo = .10 * (1 - smoothstep(ow, ow + 3.5, D)); // keeps the white edge readable on white pages
    vec4 base = vec4(0, 0, 0, max(shadow, halo));
    if (inside < 1e-4 && rim < 1e-4) return base;
    if (best < -9e3) {
        win = near;
        wt = nt;
    }
    Prim w = pr[win];
    int part = int(w.info.x), pat = int(u.p1.x);
    float T = mix(w.info.y, w.info.z, wt), dorsal = dot(nrm, w.up.xyz);
    vec3 vF = u.headF.xyz, vL = u.headL.xyz, vU = u.headU.xyz;
    vec2 hq = (p - u.headC.xy) / u.headC.w;
    float hh = 1 - dot(hq, hq);
    vec3 hv = vec3(hq, sqrt(max(hh, 0.0)));
    float f = dot(hv, vF), l = dot(hv, vL), uu = dot(hv, vU);
    bool cap = u.p3.w == 2;
    float eyeU = duck ? .20 : .03;
    bool isHead = part == 2 || part == 12;

    vec3 col = u.fur.rgb;
    float m = 0;
    vec3 P = vec3(p, best < -9e3 ? mix(w.a.z, w.b.z, wt) : best), B = vec3(0);
    if (duck) { // where on the part (T) and on the body (B: forward, left, up from the hip) this spot is in 3D
        vec3 v = w.b.xyz - w.a.xyz, bF = normalize(pr[0].b.xyz - pr[0].a.xyz), bU = pr[0].up.xyz, q = P - pr[0].a.xyz;
        T = mix(w.info.y, w.info.z, clamp(dot(P - w.a.xyz, v) / max(dot(v, v), 1e-3), 0.0, 1.0));
        B = vec3(dot(q, bF), dot(q, cross(bU, bF)), dot(q, bU));
    }
    if (part <= 9 || part == 12) {
        if (duck && (part != 2 || pat == 5)) {
            bool trunk = part <= 2, wing = part == 3 || part == 4;
            if (pat == 1) { // bars fan out across the back and neck and fade towards the breast
                vec2 fan = B.xz - vec2(-6, 24);
                float b = abs(fract(trunk ? atan(fan.y, fan.x) * 2.4 : T * 5 + .1) - .5) * 2;
                float wide = trunk ? mix(1.02, .55, clamp((36 - length(fan)) / 18, 0.0, 1.0)) : T < .2 ? 2.0 : .62;
                m = part == 9 ? smoothstep(.20, .26, T) : smoothstep(.0, .12, b - wide);
            } else if (pat == 2) { // breast and wing tips
                if (trunk)
                    m = smoothstep(-.6, .6, mix(12.0, 4.5, smoothstep(0.0, 22.0, B.z)) - abs(B.y)) *
                        smoothstep(-1.0, 1.0, B.x - 18);
                else if (wing)
                    m = smoothstep(.78, .82, T);
            } else if (pat == 3) {
                vec3 wob = B + 1.5 * sin(B.yzx * .45);
                if (!wing)
                    m = smoothstep(-.5, .5, max(max(12 - length(wob - vec3(26, 11, 4)), 13 - length(wob - vec3(-4, -7, 12))),
                                                9 - length(wob - vec3(17, -7, 32))));
                if (part == 9 || (wing && B.y > 0)) m = max(m, smoothstep(.44, .48, T));
            } else if (pat == 4)
                m = part == 9 ? smoothstep(.05, .5, T) : wing ? smoothstep(.45, 1.0, T) : 0.0;
            else if (pat == 5) {
                vec3 g = part == 2 ? vec3(f, l, uu) * 2.2 + 7 : B / 6.5 + 20;
                if (!trunk) g = vec3(dot(P - w.a.xyz, normalize(w.b.xyz - w.a.xyz)), dot(P - w.a.xyz, w.up.xyz), 0) / 6.5 + 20.3;
                vec3 c = floor(g);
                float r = hash(vec2(mod(c.x + c.z * 11, 48.0), mod(c.y + c.z * 5, 16.0)));
                m = r > .35 ? 1 - smoothstep(.27, .35, length(fract(g) - .5 - (r - .5) * .3)) : 0;
                if (part == 2 && f > .2 && uu < .55) m = 0; // not on the face
            } else if (pat >= 6)
                m = part == 9 ? 1 - smoothstep(.40, .44, T) : part == 1 && pat == 6 ? 1 - smoothstep(27.0, 28.0, B.z) : 1.0;
        } else if (pat == 1) {
            float wv = .04 * sin(dorsal * 5);
            if (part == 0 || part == 1) {
                float b = abs(fract((T + (part == 1 ? .1 : 0.0) + wv) * 3.4) - .5) * 2;
                m = smoothstep(0.0, .12, b - mix(1.02, .60, clamp(dorsal * .75 + .55, 0.0, 1.0)));
            } else if (part == 9) {
                float b = abs(fract(T * 5.5) - .5) * 2;
                m = smoothstep(.0, .15, b - .5);
            } else if (part >= 3 && part <= 6) {
                float b = abs(fract(T * 4 + .2) - .5) * 2;
                m = smoothstep(.0, .15, b - .72) * step(.2, T);
            } else if (part == 2 && hh > 0) {
                for (int k = -1; k <= 1; k++) {
                    float len = k == 0 ? .30 : .42;
                    m = max(m, (1 - smoothstep(.03, .065, abs(l - k * .2))) * smoothstep(len, len + .08, uu));
                }
                if (abs(l) > .72) m = max(m, 1 - smoothstep(.03, .06, min(abs(uu - .02), abs(uu + .24))));
            }
        } else if (pat == 2) {
            if (part == 0) m = smoothstep(.12, .2, -dorsal - .1);
            if (part == 1) m = smoothstep(.0, .1, -dorsal - .15);
            if (part == 7) m = 1;
            if (part == 4 || part == 6) m = smoothstep(.72, .76, T);
            if (part == 9) m = smoothstep(.74, .76, T);
            if (part == 2 && hh > 0 && f > 0)
                m = max(smoothstep(.0, .06, .50 - length(vec2(l * .95, uu + .52))),
                        smoothstep(0.0, .03, .10 - abs(l) - max(0.0, uu) * .12) * step(uu, .7) *
                            step(-.5, uu) * (u.p3.z == 1 ? 0.0 : 1.0));
            if (part == 12) m = step(dorsal, .25);
        } else if (pat == 3) {
            if (part == 0) m = step(.42, sin(T * 6.5 + 1.2) * .7 + dorsal * .75);
            if (part == 2 && hh > 0) m = step(.0, l * 1.1 + uu * .55 - .28 + .06 * sin(uu * 9));
            if (part == 8) m = w.info.w > 0 ? 1 : 0;
            if (part == 9) m = step(.35, T);
            if (part == 5) m = step(T, .3);
            if (u.p3.z == 4 && part == 8) m = 1;
        } else if (pat == 4) {
            if (part >= 7 && part <= 9) m = 1;
            if (part == 4 || part == 6) m = smoothstep(.45, 1.0, T);
            if (part == 2 && hh > 0)
                m = 1 - smoothstep(.45, .95, length(vec2(l, uu + .22)) + (f < 0 ? 1.0 : 0.0));
            if (part == 12) m = 1;
        } else if (pat == 5) {
            vec2 g = part == 2 ? vec2(l, uu) * 2.6 + 7 : vec2(T * 4 + part * 3.1, dorsal * 2.1 + 9);
            vec2 c = floor(g), o = fract(g) - .5;
            float r = hash(c);
            m = r > .3 ? 1 - smoothstep(.2, .28, length(o - (r - .5) * .3)) : 0;
            if (part == 2 && f > .3 && uu < .25) m = 0;
            if (part == 7) m = 0;
        } else if (pat >= 6) { // hero suit
            if (part <= 1 || (part >= 3 && part <= 7)) m = 1;
            if (part == 2 && hh > 0 && f > 0) {
                float se = aa / u.headC.w;
                if (pat == 6)
                    m = cover(
                        max(abs(uu - eyeU) - .27 + .10 * abs(l) - .05 * (1 - smoothstep(.0, .12, abs(l))),
                            abs(l) - .93),
                        se * 1.5); // eye mask
                else
                    m = 1 -
                        cover(length(vec2(l * .92, uu + .62)) - .46, se * 1.5); // hood, open around the mouth
            } else if (part == 2 && pat == 7)
                m = 1;
            if (part == 2 && pat == 6 && hh > 0 && f <= 0)
                m = 1 - smoothstep(.08, .12, abs(uu - eyeU)); // the mask's band goes round
            if (part == 8 && pat == 7) m = 1;
            if (duck && part == 2 && pat == 6) // no ears for its mask to end at: it narrows to a band
                m = cover(abs(uu - eyeU) - mix(.09, .26, smoothstep(-.1, .5, f)), aa / u.headC.w * 1.5);
        }
        col = mix(col, u.fur2.rgb, clamp(m, 0.0, 1.0));
        if (pat >= 6) { // boots and belt in the cape's colour
            float ac = part == 7                  ? 1.0
                       : (part == 4 || part == 6) ? smoothstep(.70, .74, T)
                       : part == 0 && duck        ? 1 - smoothstep(1.3, 1.7, abs(B.z + 8))
                       : part == 0                ? 1 - smoothstep(.055, .075, abs(T - .30))
                                                  : 0.0;
            col = mix(col, u.acc.rgb, ac);
        }
        if ((u.p3.z == 1 || duck) && part == 7 && pat < 6) col = u.inner.rgb; // fox socks, duck feet
        if (u.p3.z == 3 && part == 12) col = u.fur2.rgb;            // bear muzzle
        if (part == 8 && u.p3.z != 4) {                             // inside of the ear
            float d = w.info.w > 0 ? dEar : dEar2, low = u.p3.z == 3 ? 1.0 : smoothstep(.12, .5, T);
            col = mix(col, u.inner.rgb, cover(d + 2.9, aa * 2) * smoothstep(.15, .4, vF.z) * low);
        }
    } else if (part == 10)
        col = u.acc.rgb * mix(.86, 1.0, clamp(nrm.y + .7, 0.0, 1.0));
    else if (part == 11)
        col = vec3(.985, .98, .96) * mix(.9, 1.0, clamp(nrm.y + .8, 0.0, 1.0));
    else if (part == 13) { // bill and legs
        col = u.inner.rgb * mix(.84, 1.0, clamp(nrm.y + .7, 0.0, 1.0));
        if (w.info.w < 0) col *= .88;
        if (w.info.w > 1) col = vec3(.66, .13, .18);
    } else if (part == 14) { // cap: panels, an opening with a strap (it is worn backwards) and the edge
        vec2 off = p - w.a.xy;
        vec3 b = vec3(off, sqrt(max(w.a.w * w.a.w - dot(off, off), 0.0))) / w.a.w;
        float bf = dot(b, vF), bl = dot(b, vL), bu = dot(b, vU), ba = aa / w.a.w;
        float c = bf / max(length(vec2(bf, bl)), 1e-3);
        col = mix(vec3(.985, .98, .96), u.acc.rgb, 1 - smoothstep(-.08, .08, (4 * c * c - 3) * c));
        if (bf > 0) {
            col = mix(col, u.acc.rgb, cover(max(abs(bl) - .36, bu - .2), ba));
            col = mix(col, vec3(.11, .09, .08), cover(max((length(vec2(bl, bu - .2) / .36) - 1) * .36, .2 - bu), ba));
        }
        col = mix(col, vec3(u.headF.w, u.headL.w, u.headU.w), cover(bu - .09, ba));
        col *= mix(.86, 1.0, clamp(b.y + .7, 0.0, 1.0));
    } else if (part == 15)
        col = vec3(u.headF.w, u.headL.w, u.headU.w) * mix(.82, 1.0, clamp(nrm.y + .7, 0.0, 1.0));
    if (part == 11 && u.p2.z < 5 && u.p3.w == 1)
        col = vec3(.95, .75, .25) * mix(.8, 1.05, clamp(nrm.y + .7, 0.0, 1.0));

    // Gently darker towards the ground, which gives light coats some volume
    col *= mix(vec3(.945, .925, .90), vec3(1), smoothstep(-3.0, -.6, (p.y - u.headC.y) / u.headC.w));

    // Soft crease where the head or a leg overlaps the body
    if (!isHead && part != 8 && part < 10 && headZ > best && dh > 0)
        col = mix(col, u.line.rgb,
                  cover(abs(dh - .5) - .3, aa) * .85 * smoothstep(.12, .4, vF.z) *
                      smoothstep(-.35, .75, dot(normalize(p - u.headC.xy), normalize(vec2(-vF.x, -.45)))));
    if (part < 8 && !isHead && legZ + 2 > best && dl < 2)
        col = mix(col, u.line.rgb, cover(abs(dl - .4) - .25, aa) * .55);

    // Face
    if (isHead && hh > 0 && f > 0) {
        float es = .245 * u.p2.w, ex = .43;
        vec2 e = vec2(abs(l) - ex, uu - eyeU) / es;
        float fw = max(aa / u.headC.w / es * 1.1 / max(.3, abs(f)), .02);
        if (abs(l) < 1) {
            int mode = int(u.p1.z);
            float open = u.p1.w;
            if (mode == 0 && open < .25) mode = 2;
            if (mode == 0) {
                vec2 g = vec2(e.x, e.y / mix(.4, 1.0, open));
                float r = length(g);
                col = mix(col, u.eye.rgb, cover(r - 1, fw));
                col = mix(col, u.pupil.rgb, cover(r - u.p3.y, fw));
                float gl = u.p3.y > .8 ? .24 : .15; // a glint, on the same side in both eyes
                col = mix(col, vec3(1), cover(length(g - vec2(-.24, .30)) - gl, fw));
            } else if (mode == 3) {
                float r = length(e), a = atan(e.y, e.x) / 6.28318 * (l > 0 ? 1 : -1);
                float sp = abs(fract(r * 2.1 - a - u.view.w * 1.5) - .5) * 2;
                col = mix(col, u.eye.rgb, cover(r - 1.05, fw) * smoothstep(.35, .6, sp));
            } else {
                float sg = mode == 1 ? 1 : -1;
                vec2 g = vec2(e.x, (e.y * sg + .45));
                float arc = max(abs(length(g) - 1) - .17, -(g.y - .25));
                vec3 ec =
                    dot(abs(u.eye.rgb - u.fur.rgb), vec3(1)) > .5 && u.p3.y < .8 ? u.eye.rgb : u.pupil.rgb;
                if (dot(abs(ec - u.fur.rgb), vec3(1)) < .3) ec = u.eye.rgb;
                col = mix(col, ec, cover(arc, fw));
            }
        }
        float fa = aa / u.headC.w * 1.2;
        if (u.p2.x > .03) { // open mouth
            float k = u.p2.x;
            vec2 g = vec2(l, uu + .42);
            float mth = max(length(g / vec2(.20, .30 * k)) - 1, (g.y - .12 * k) / .2) * .2;
            col = mix(col, vec3(.66, .13, .18), cover(mth, fa));
            col = mix(col, vec3(.95, .50, .52),
                      cover(max(mth, (length((g + vec2(0, .22 * k)) / vec2(.13, .12)) - 1) * .12), fa));
            float tooth =
                max(abs(abs(l) - .09) - .035 * clamp((g.y + .02) / (.12 * k), 0.0, 1.0), -g.y - .02);
            col = mix(col, vec3(1), cover(max(tooth, mth), fa) * step(.4, k));
        }
    }
    if (u.p2.y >= 0 && (part == 14 || (isHead && !cap)) && hh > 0 && f > 0) { // loading spinner on the forehead, or in the cap's opening
        float fa = aa / u.headC.w * 1.2;
        vec2 g = vec2(l, uu - (cap ? .80 : .52));
        float r = length(g), a = atan(g.x, g.y) / 6.28318;
        float cell = floor(a * 8 + .5), ca = cell / 8 * 6.28318;
        vec2 c = vec2(sin(ca), cos(ca)) * .155;
        float on = fract(cell / 8 - u.p2.y);
        vec3 sc = !cap && dot(u.fur.rgb, vec3(.33)) > .5 ? vec3(.1) : vec3(1);
        col = mix(col, sc, cover(length(g - c) - .036, fa) * mix(.15, 1.0, on * on) * step(r, .3));
    }
    if ((u.p2.z > 0 || u.p3.z == 1 || u.p3.z == 4) && isHead && vF.z > -.25) { // nose, sits on the muzzle tip
        float reach = u.p3.z == 1 ? 1.34 : (u.p3.z == 4 ? 1.36 : (u.p3.z == 3 ? 1.12 : .97));
        vec2 c = u.headC.xy + (vF.xy * reach - vU.xy * (reach > 1.05 ? .24 : .26)) * u.headC.w;
        vec2 g = (p - c) / u.headC.w;
        vec3 nc = reach > 1.05 ? vec3(.1, .07, .07) : vec3(.93, .50, .55);
        float w2 = (reach > 1.05 ? .15 : .085) * max(.55, abs(vF.z)), h2 = reach > 1.05 ? .11 : .06;
        col = mix(col, nc, cover((length(g / vec2(w2, h2)) - 1) * h2, aa / u.headC.w));
    }

    base = base * (1 - rim) + vec4(u.outline.rgb, 1) * rim;
    base = base * (1 - inside) + vec4(col, 1) * inside;
    return base;
}

void main() {
    vec2 p = gl_FragCoord.xy;
    // _shader.c supersamples all four pixels if the top-left pixel
    // differs from its right or lower neighbour. Keep the same grid on crops.
    ivec2 local = (ivec2(p) - origin) & 1;
    vec2 corner = p - vec2(local);
    vec4 c00 = shade(corner);
    vec4 c10 = corner.x + 1 < limit.x ? shade(corner + vec2(1, 0)) : c00;
    vec4 c01 = corner.y + 1 < limit.y ? shade(corner + vec2(0, 1)) : c00;
    vec3 e = abs(c10.rgb - c00.rgb) + abs(c01.rgb - c00.rgb);
    if (max(e.x, max(e.y, e.z)) >= .06) {
        const vec2 taps[4] =
            vec2[4](vec2(-.125, -.375), vec2(.375, -.125), vec2(-.375, .125), vec2(.125, .375));
        vec4 sum = vec4(0);
        for (int i = 0; i < 4; ++i)
            sum += shade(p + taps[i]);
        result = sum * .25;
    } else if (local.y == 0) {
        result = local.x == 0 ? c00 : c10;
    } else {
        result = local.x == 0 ? c01 : shade(p);
    }
}
