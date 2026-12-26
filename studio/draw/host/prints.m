// Prints of drawing lists and of the engine that draws them.
#import "host.h"
#include <sys/sysctl.h>

// The engine's own text, so that one changed line of it draws every film anew. All of `host/` but
// headers of Apple's; `reuse_tests.blood` counts them.
static const char engine[] = {
#embed "abi.h"
#embed "draw.metal" prefix(, )
#embed "footage.m" prefix(, )
#embed "host.h" prefix(, )
#embed "host.m" prefix(, )
#embed "look.metal" prefix(, )
#embed "lut.m" prefix(, )
#embed "master.metal" prefix(, )
#embed "motes.metal" prefix(, )
#embed "outlines.m" prefix(, )
#embed "prelude.metal" prefix(, )
#embed "prints.h" prefix(, )
#embed "prints.m" prefix(, )
#embed "reel.h" prefix(, )
#embed "reel.m" prefix(, )
#embed "type.m" prefix(, )
#embed "../package.blood" prefix(, )
};

static void add_text(Hash *h, NSString *s) { hash_add(h, s.UTF8String, strlen(s.UTF8String) + 1); }

Print engine_print(id<MTLDevice> device) {
    Hash h = hash_new();
    hash_add(&h, engine, sizeof engine);
    add_text(&h, @__clang_version__);
    // The build of macOS: it brings the shader compiler, the encoder, the fonts and the decoders.
    char build[64] = "";
    size_t n = sizeof build - 1;
    if (sysctlbyname("kern.osversion", build, &n, NULL, 0)) h.sure = false;
    add_text(&h, @(build));
    add_text(&h, device.name);
    NSDictionary<NSString *, NSString *> *env = NSProcessInfo.processInfo.environment;
    for (NSString *key in [env.allKeys sortedArrayUsingSelector:@selector(compare:)]) {
        // These only say where things are, or what to report.
        if ([@[ @"LAUNCH_HOME", @"LAUNCH_ROOT", @"LAUNCH_CACHE", @"LAUNCH_TIMES", @"LAUNCH_BLOODSHOT" ] containsObject:key]) continue;
        for (NSString *ours in @[ @"LAUNCH_", @"OIDN_", @"MTL_", @"METAL_" ]) if ([key hasPrefix:ours]) { add_text(&h, key); add_text(&h, env[key]); }
    }
    return hash_end(h);
}

// Ids and stamps differ from run to run: they are blanked, and the prints of what they stand for follow the list.
void hash_list(Hash *h, Studio *studio, const uint32_t *cmds, size_t nc, const struct Inst *insts, size_t ni, const struct Paint *paints, size_t np, const struct Clip *clips, size_t nk) {
    size_t sizes[4] = {nc, ni, np, nk};
    hash_add(h, sizes, sizeof sizes);
    static const uint8_t length[] = {[CMD_DRAW] = 3, [CMD_LAYER_BEGIN] = 2, [CMD_LAYER_END] = 10, [CMD_BACKDROP] = 3, [CMD_SURFACE_BEGIN] = 4, [CMD_SURFACE_END] = 2, [CMD_SHADER] = 4, [CMD_MESH] = 4, [CMD_SWARM] = 3, [CMD_LOOK] = 31};
    for (size_t at = 0; at < nc; at += length[cmds[at]]) {
        if (cmds[at] == 0 || cmds[at] >= sizeof length || at + length[cmds[at]] > nc) { h->sure = false; return; }
        if (cmds[at] == CMD_SHADER) {
            hash_add(h, cmds + at, 4);
            hash_print(h, [studio programPrint:cmds[at + 1]]);
            hash_add(h, cmds + at + 2, 8);
        } else if (cmds[at] == CMD_LOOK) {
            hash_add(h, cmds + at, 8);
            hash_print(h, [studio lutPrint:cmds[at + 2]]);
            hash_add(h, cmds + at + 3, 28 * 4);
        } else hash_add(h, cmds + at, length[cmds[at]] * 4ul);
    }
    for (size_t k = 0; k < ni; k++) {
        struct Inst i = insts[k];
        bool shape = (i.refs.x & 255) == KIND_SHAPE;
        if (shape) i.refs.z = 0;
        hash_add(h, &i, sizeof i);
        if (shape) hash_print(h, [studio.outlines print:insts[k].refs.z]);
    }
    for (size_t k = 0; k < nk; k++) {
        struct Clip c = clips[k];
        bool shape = c.meta.y & FLAG_OUTLINE;
        if (shape) c.meta.z = 0;
        hash_add(h, &c, sizeof c);
        if (shape) hash_print(h, [studio.outlines print:clips[k].meta.z]);
    }
    for (size_t k = 0; k < np; k++) {
        struct Paint p = paints[k];
        size_t more = 0, pictures = 0;
        uint32_t ids[2] = {0, 0};
        int own = 0;
        switch (p.meta.x) {
            case 0: case PAINT_LINEAR: case PAINT_RADIAL: case PAINT_CONIC: break;
            case PAINT_IMAGE: ids[own++] = p.meta.z; p.meta.y = p.meta.z = 0; break;
            case PAINT_PROGRAM: more = p.meta.w; pictures = (size_t)p.geo.w; p.meta.z = 0; break; // its first picture again
            case PAINT_MESH: more = p.meta.w; ids[own++] = p.meta.y; ids[own++] = p.meta.z; p.meta.z = p.meta.y == p.meta.z; p.meta.y = 0; p.pos[0].x = 0; break; // one picture on both sides shows through
            case PAINT_SWARM: more = p.meta.w; pictures = p.meta.z; break;
            default: h->sure = false; return;
        }
        hash_add(h, &p, sizeof p);
        for (int i = 0; i < own; i++) hash_print(h, [studio picturePrint:ids[i]]);
        const float *numbers = (const float *)(paints + k + 1);
        size_t count = more * sizeof p / 4;
        if (k + more >= np || pictures * 4 > count) { h->sure = false; return; }
        for (size_t i = 0; i < pictures; i++) {
            hash_print(h, [studio picturePrint:(uint32_t)numbers[i * 4]]);
            hash_add(h, numbers + i * 4 + 2, 8);
        }
        hash_add(h, numbers + pictures * 4, (count - pictures * 4) * 4);
        k += more;
    }
}
