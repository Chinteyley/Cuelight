#import "oidn.h"
#include <dlfcn.h>

// The parts of `OpenImageDenoise/oidn.h` (2.x) used here.
typedef struct OIDNDeviceImpl *Device;
typedef struct OIDNBufferImpl *Buffer;
typedef struct OIDNFilterImpl *Filter;
enum { HALF3 = 259, QUALITY_FAST = 4 };

static struct {
    Device (*new_device)(const void *queues, int count);
    bool (*supported)(void *device);
    void (*commit_device)(Device);
    void (*release_device)(Device);
    int (*device_int)(Device, const char *);
    int (*error)(Device, const char **);
    Buffer (*share)(Device, void *buffer);
    void (*release_buffer)(Buffer);
    Filter (*new_filter)(Device, const char *);
    void (*release_filter)(Filter);
    void (*image)(Filter, const char *, Buffer, int, size_t, size_t, size_t, size_t, size_t);
    void (*flag)(Filter, const char *, bool);
    void (*number)(Filter, const char *, int);
    void (*commit)(Filter);
    void (*execute)(Filter, const void *, int, void *);
    void (*sync)(Device);
} f;
static id<MTLDevice> gpu;
static id<MTLCommandQueue> line;
static Device device;
static NSString *name = @"";
static NSArray<id<MTLBuffer>> *pages;
static Buffer shared[3];
// A film can hold shots of several sizes in one frame, and a new filter takes a moment to get ready.
enum { KEPT = 4 };
static struct { Filter filter; uint32_t w, h; } kept[KEPT];
static int next;

static bool load(void) {
    static const char *const places[] = {
        "/Applications/Blender.app/Contents/Resources/lib/libOpenImageDenoise.dylib",
        "/opt/homebrew/lib/libOpenImageDenoise.dylib",
        "/usr/local/lib/libOpenImageDenoise.dylib",
    };
    void *lib = NULL;
    for (size_t k = 0; k < 3 && !lib; k++) lib = dlopen(places[k], RTLD_NOW | RTLD_LOCAL);
    if (!lib) return false;
    const struct { void **to; const char *symbol; } all[] = {
        {(void **)&f.new_device, "oidnNewMetalDevice"}, {(void **)&f.supported, "oidnIsMetalDeviceSupported"},
        {(void **)&f.commit_device, "oidnCommitDevice"}, {(void **)&f.release_device, "oidnReleaseDevice"}, {(void **)&f.device_int, "oidnGetDeviceInt"}, {(void **)&f.error, "oidnGetDeviceError"},
        {(void **)&f.share, "oidnNewSharedBufferFromMetal"}, {(void **)&f.release_buffer, "oidnReleaseBuffer"},
        {(void **)&f.new_filter, "oidnNewFilter"}, {(void **)&f.release_filter, "oidnReleaseFilter"},
        {(void **)&f.image, "oidnSetFilterImage"}, {(void **)&f.flag, "oidnSetFilterBool"}, {(void **)&f.number, "oidnSetFilterInt"},
        {(void **)&f.commit, "oidnCommitFilter"}, {(void **)&f.execute, "oidnExecuteFilterAsync"}, {(void **)&f.sync, "oidnSyncDevice"},
    };
    for (size_t k = 0; k < sizeof all / sizeof *all; k++) if (!(*all[k].to = dlsym(lib, all[k].symbol))) return false;
    return true;
}

static void forget(void) {
    if (device) f.sync(device);
    for (int k = 0; k < KEPT; k++) if (kept[k].filter) f.release_filter(kept[k].filter);
    for (int k = 0; k < 3; k++) if (shared[k]) f.release_buffer(shared[k]);
    memset(kept, 0, sizeof kept);
    memset(shared, 0, sizeof shared);
    pages = nil;
}

bool oidn_ready(id<MTLDevice> d, id<MTLCommandQueue> queue) {
    static bool missing;
    if (missing) return false;
    if (device && line == queue) return true;
    forget();
    if (device) f.release_device(device);
    device = NULL;
    missing = true;
    if (!load() || !f.supported((__bridge void *)d)) return false;
    const void *queues[1] = {(__bridge void *)queue};
    Device made = f.new_device(queues, 1);
    if (!made) return false;
    f.commit_device(made);
    const char *why = NULL;
    if (f.error(made, &why)) { f.release_device(made); return false; }
    int v = f.device_int(made, "version");
    name = [NSString stringWithFormat:@"Open Image Denoise %d.%d.%d", v / 10000, v / 100 % 100, v % 100];
    device = made; line = queue; gpu = d;
    missing = false;
    return true;
}

NSString *oidn_name(void) { return name; }

Print oidn_print(void) {
    static Print print;
    if (print_sure(print)) return print;
    Hash h = hash_new();
    Dl_info at = {0};
    h.sure = dladdr((void *)f.new_device, &at) && at.dli_fname;
    NSString *folder = at.dli_fname ? [@(at.dli_fname).stringByResolvingSymlinksInPath stringByDeletingLastPathComponent] : @"";
    for (NSString *file in [[NSFileManager.defaultManager contentsOfDirectoryAtPath:folder error:nil] sortedArrayUsingSelector:@selector(compare:)]) {
        if (![file hasPrefix:@"libOpenImageDenoise"]) continue;
        NSData *d = [NSData dataWithContentsOfFile:[folder stringByAppendingPathComponent:file] options:NSDataReadingMappedIfSafe error:nil];
        if (d) hash_add(&h, d.bytes, d.length); else h.sure = false;
    }
    return print = hash_end(h);
}

NSArray<id<MTLBuffer>> *oidn_pages(uint32_t w, uint32_t h) {
    NSUInteger bytes = (NSUInteger)w * h * 8;
    if (pages && pages[0].length >= bytes) return pages;
    forget();
    NSMutableArray *made = [NSMutableArray new];
    for (int k = 0; k < 3; k++) {
        [made addObject:[gpu newBufferWithLength:bytes options:MTLResourceStorageModePrivate]];
        shared[k] = f.share(device, (__bridge void *)made[k]);
    }
    return pages = made;
}

void oidn_settle(void) { if (device) f.sync(device); }

NSString *oidn_run(uint32_t w, uint32_t h) {
    Filter filter = NULL;
    for (int k = 0; k < KEPT; k++) if (kept[k].filter && kept[k].w == w && kept[k].h == h) filter = kept[k].filter;
    if (!filter) {
        filter = f.new_filter(device, "RT");
        const char *names[4] = {"color", "albedo", "normal", "output"};
        for (int k = 0; k < 4; k++) f.image(filter, names[k], shared[k % 3], HALF3, w, h, 0, 8, (size_t)w * 8);
        f.flag(filter, "hdr", true);
        f.flag(filter, "cleanAux", true);
        f.number(filter, "quality", QUALITY_FAST);
        // It asks Metal for about four times this. Above it the picture is done in overlapping tiles.
        f.number(filter, "maxMemoryMB", 150);
        f.commit(filter);
        if (kept[next].filter) { f.sync(device); f.release_filter(kept[next].filter); }
        kept[next].filter = filter; kept[next].w = w; kept[next].h = h;
        next = (next + 1) % KEPT;
    }
    f.execute(filter, NULL, 0, NULL);
    const char *why = NULL;
    return f.error(device, &why) ? [NSString stringWithFormat:@"%@: %s", name, why ?: "failed"] : nil;
}
