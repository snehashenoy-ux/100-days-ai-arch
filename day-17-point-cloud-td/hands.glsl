// Day 17, live: your hand moves every point.
// input 0 = 3D cloud positions, input 1 = the same points flattened onto the photo plane
uniform float uStretch;  // pinch. 0 = flat photo, 1 = the real depth, >1 = the street pulled out like an accordion
uniform float uDrift;    // second hand raised. 0 = street intact, 1 = dissolved into ash
uniform float uTime;
uniform vec3 uRayO;      // camera position
uniform vec3 uRayD;      // direction from the camera through your fingertip
uniform vec3 uPush;      // x = twist (radians at the centre), y = cone radius (radians), z = bulge toward you
uniform vec2 uZ;         // z of the nearest and the farthest surface: depth runs 0..1 between them

out vec4 fragColor;

float hash(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }

void main() {
    vec4 c3 = texture(sTD2DInputs[0], vUV.st);
    vec3 p3 = c3.rgb;
    vec3 pf = texture(sTD2DInputs[1], vUV.st).rgb;
    float h = hash(vUV.st * 640.0);
    float depth01 = clamp((uZ.x - p3.z) / (uZ.x - uZ.y), 0.0, 1.0);

    // 1. pinch: flat → real depth (near points first) → stretched past it.
    //    pf and p3 sit on the same camera ray, so extrapolating the mix slides points along it.
    float s = uStretch;
    float lift = smoothstep(0.0, 1.0, min(s, 1.0) * 1.5 - depth01 * 0.5);
    vec3 p = mix(pf, p3, lift) + (p3 - pf) * max(s - 1.0, 0.0);

    // 2. fingertip: points inside a cone from the camera through your finger twist around it,
    //    like stirring water. A rotation keeps every point at its distance from the axis, so no gap opens.
    vec3 v = p - uRayO;
    float along = dot(v, uRayD);
    vec3 off = v - uRayD * along;
    float r = length(off);
    float R = uPush.y * max(along, 0.05);
    float f = exp(-(r * r) / (R * R)) * step(0.0, along);
    float ang = uPush.x * f * (1.0 + 0.25 * sin(uTime * 2.0 - r / R * 4.0));   // a slow ripple out from the finger
    vec3 off2 = off * cos(ang) + cross(uRayD, off) * sin(ang);
    p = uRayO + uRayD * (along - uPush.z * R * f) + off2;                    // and bulge toward you

    // 3. second hand: the street dissolves back to front and rises
    float amt = smoothstep(0.0, 1.0, uDrift * 1.7 - (1.0 - depth01) * 0.7 - h * 0.15);
    vec3 n = vec3(sin(p3.y * 3.1 + uTime * 0.50 + p3.z * 1.7 + h * 6.28),
                  sin(p3.z * 2.7 + uTime * 0.40 + p3.x * 2.3),
                  sin(p3.x * 2.9 + uTime * 0.45 + p3.y * 1.9 + h * 3.14));
    p += (n * 0.3 + vec3(0.0, 0.35 + h * 0.7, 0.0)) * amt;

    if (c3.a < 0.5) p = vec3(0.0, -1000.0, 0.0);
    fragColor = TDOutputSwizzle(vec4(p, 1.0));
}
