// Day 17: where every point is this frame.
// input 0 = 3D cloud positions, input 1 = the same points flattened onto the photo plane
uniform float uLift;    // 0 = flat photo, 1 = 3D cloud
uniform float uDrift;   // 0 = street intact, 1 = fully dissolved
uniform float uTime;

out vec4 fragColor;

float hash(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }

void main() {
    vec4 c3 = texture(sTD2DInputs[0], vUV.st);
    vec3 p3 = c3.rgb;
    vec3 pf = texture(sTD2DInputs[1], vUV.st).rgb;
    float h = hash(vUV.st * 640.0);

    // the lift runs front to back: near points leave the photo first
    float depth01 = clamp(-p3.z / 6.3, 0.0, 1.0);
    float lift = smoothstep(0.0, 1.0, uLift * 1.5 - depth01 * 0.5);
    vec3 p = mix(pf, p3, lift);

    // the dissolve runs back to front: far points drift away first
    float amt = smoothstep(0.0, 1.0, uDrift * 1.7 - (1.0 - depth01) * 0.7 - h * 0.15);
    vec3 n = vec3(sin(p3.y * 3.1 + uTime * 0.50 + p3.z * 1.7 + h * 6.28),
                  sin(p3.z * 2.7 + uTime * 0.40 + p3.x * 2.3),
                  sin(p3.x * 2.9 + uTime * 0.45 + p3.y * 1.9 + h * 3.14));
    p += (n * 0.3 + vec3(0.0, 0.35 + h * 0.7, 0.0)) * amt;   // swirl, and rise like ash

    if (c3.a < 0.5) p = vec3(0.0, -1000.0, 0.0);              // texture padding past the last point: park it off-screen
    fragColor = TDOutputSwizzle(vec4(p, 1.0));
}
