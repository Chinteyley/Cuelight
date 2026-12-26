// Reads `.cube` files: a table of colours other grading tools write (Adobe's Cube LUT 1.0).
#import "host.h"

// The table as a 3D picture, or nil with what is wrong with the file. `print` is of the very bytes it was made
// from: read twice, the file could have changed in between.
id<MTLTexture> lut_read(NSString *path, id<MTLDevice> device, Print *print, NSString **wrong) {
    NSData *bytes = [NSData dataWithContentsOfFile:path];
    NSString *all = bytes ? [[NSString alloc] initWithData:bytes encoding:NSUTF8StringEncoding] ?: [[NSString alloc] initWithData:bytes encoding:NSISOLatin1StringEncoding] : nil;
    if (!all) { *wrong = [NSString stringWithFormat:@"can't read the LUT %@", path]; return nil; }
    all = [all stringByReplacingOccurrencesOfString:@"\r\n" withString:@"\n"]; // or every line counts twice
    long size = 0, line = 0;
    size_t got = 0, want = 0;
    float lo[3] = {0, 0, 0}, hi[3] = {1, 1, 1};
    NSMutableData *table = nil;
    #define WRONG(...) do { *wrong = [NSString stringWithFormat:@"%@:%ld: %@", path, line, [NSString stringWithFormat:__VA_ARGS__]]; return nil; } while (0)
    for (NSString *raw in [all componentsSeparatedByCharactersInSet:NSCharacterSet.newlineCharacterSet]) {
        line++;
        const char *s = [raw stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceCharacterSet].UTF8String;
        if (!*s || *s == '#') continue;
        float v[3];
        if (!strncmp(s, "LUT_3D_SIZE", 11)) {
            if (table) WRONG(@"a second LUT_3D_SIZE");
            if (sscanf(s + 11, "%ld", &size) != 1) WRONG(@"no size: %s", s);
            if (size < 2 || size > 129) WRONG(@"a LUT is 2 to 129 colours a side, not %ld", size);
            want = (size_t)(size * size * size);
            table = [NSMutableData dataWithLength:want * 8];
        } else if (!strncmp(s, "LUT_1D_SIZE", 11)) WRONG(@"this is a 1D LUT; save it as a 3D one");
        else if (sscanf(s, "DOMAIN_MIN %f %f %f", lo, lo + 1, lo + 2) == 3 || sscanf(s, "DOMAIN_MAX %f %f %f", hi, hi + 1, hi + 2) == 3) continue;
        else if (sscanf(s, "%f %f %f", v, v + 1, v + 2) == 3) {
            if (!table) WRONG(@"colours before LUT_3D_SIZE");
            if (got == want) WRONG(@"more than the %zu colours a size of %ld has", want, size);
            for (int k = 0; k < 3; k++) {
                if (!isfinite(v[k])) WRONG(@"not a colour: %s", s);
                ((__fp16 *)table.mutableBytes)[got * 4 + k] = (__fp16)v[k];
            }
            ((__fp16 *)table.mutableBytes)[got++ * 4 + 3] = 1;
        } else if (!isalpha(*s)) WRONG(@"not a colour: %s", s); // other words are titles and notes
    }
    if (got != want || !want) WRONG(@"%zu colours, where a size of %ld needs %zu", got, size, want);
    for (int k = 0; k < 3; k++) if (lo[k] != 0 || hi[k] != 1) WRONG(@"only LUTs for colours from 0 to 1 work here, not DOMAIN_MIN %g and DOMAIN_MAX %g", lo[k], hi[k]);
    MTLTextureDescriptor *d = [MTLTextureDescriptor new];
    d.textureType = MTLTextureType3D;
    d.pixelFormat = MTLPixelFormatRGBA16Float;
    d.width = d.height = d.depth = (NSUInteger)size;
    d.usage = MTLTextureUsageShaderRead;
    id<MTLTexture> t = [device newTextureWithDescriptor:d];
    [t replaceRegion:MTLRegionMake3D(0, 0, 0, d.width, d.width, d.width) mipmapLevel:0 slice:0 withBytes:table.bytes bytesPerRow:d.width * 8 bytesPerImage:d.width * d.width * 8];
    *print = print_of(bytes.bytes, bytes.length);
    return t;
}
