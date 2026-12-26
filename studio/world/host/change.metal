// A thing whose shape changes, part of the way between two moments. Both have the same triangles.
kernel void between_shapes(uint i [[thread_position_in_grid]], const device Vertex *a [[buffer(0)]], const device Vertex *b [[buffer(1)]],
                           device Vertex *out [[buffer(2)]], constant float &k [[buffer(3)]]) {
    Vertex p = a[i], q = b[i];
    float3 n = mix(float3(p.nx, p.ny, p.nz), float3(q.nx, q.ny, q.nz), k);
    n /= max(length(n), 1e-9);
    out[i] = {mix(p.px, q.px, k), mix(p.py, q.py, k), mix(p.pz, q.pz, k), n.x, n.y, n.z, mix(p.u, q.u, k), mix(p.v, q.v, k)};
}
