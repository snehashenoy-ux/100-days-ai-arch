// Day 17, live: the mirrored webcam with your thumb and index tip marked, for the reel's corner.
uniform vec4 uTips;     // index x, y, thumb x, y (0..1, y up, mirrored like the image)
uniform float uOn;      // hand visible
out vec4 fragColor;

float seg(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a, ba = b - a;
    return length(pa - ba * clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0));
}

void main() {
    vec2 uv = vUV.st;
    vec3 c = texture(sTD2DInputs[0], vec2(1.0 - uv.x, uv.y)).rgb;       // mirror
    c = mix(vec3(dot(c, vec3(0.299, 0.587, 0.114))), c, 0.35) * 0.85;   // muted, so the dots pop
    vec2 asp = vec2(uTDOutputInfo.res.z / uTDOutputInfo.res.w, 1.0);
    vec2 p = uv * asp, a = uTips.xy * asp, b = uTips.zw * asp;
    vec3 dot_ = vec3(1.0, 0.42, 0.22);
    float line = 1.0 - smoothstep(0.003, 0.006, seg(p, a, b));
    float da = 1.0 - smoothstep(0.016, 0.022, length(p - a));
    float db = 1.0 - smoothstep(0.012, 0.018, length(p - b));
    c = mix(c, vec3(0.95), line * 0.8 * uOn);
    c = mix(c, dot_, max(da, db) * uOn);
    // thin frame
    vec2 e = min(uv, 1.0 - uv) * uTDOutputInfo.res.zw;
    c = mix(vec3(0.92), c, step(2.0, min(e.x, e.y)));
    fragColor = TDOutputSwizzle(vec4(c, 1.0));
}
