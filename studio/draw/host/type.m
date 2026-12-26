// Text and paths. CoreText does the shaping, so kerning, ligatures, emoji, right-to-left and
// complex scripts such as Khmer come out right. Results are cached by content.
#import "host.h"

// Matches `Glyph` in type.blood.
typedef struct {
    uint32_t shape, texture, cluster, line;
    float x, y, advance, scale;
    float bx, by, bw, bh;
    uint32_t letter, font, glyph, spare;
} Glyph;
typedef struct { float width, height, ascent, descent; uint32_t lines, count; float first_baseline, line_height; } Block;

typedef struct { uint32_t shape, texture; float bx, by, bw, bh; } Drawn;

@interface Laid : NSObject { @public Block block; uint64_t used; }
@property NSData *glyphs;
@end
@implementation Laid
@end

static NSMutableDictionary<NSString *, id> *fonts_by_key;
static NSMutableDictionary<NSNumber *, id> *fonts;
static uint32_t font_count; // ids are never handed out twice, so nothing cached can name the wrong font
static NSMutableDictionary<NSData *, Laid *> *laid;
static CFMutableDictionaryRef glyph_shapes; // CTFont -> { glyph -> Drawn }; CF, because fonts can't be copied as keys
static NSMutableDictionary<NSData *, NSNumber *> *path_shapes;
static NSMutableDictionary<NSString *, NSData *> *emoji; // font and glyph -> Drawn
// The sized fonts glyphs were set in, so one letter can be asked for again: as a path, or at another weight.
static CFMutableDictionaryRef cut_ids; // CTFont -> id
static NSMutableDictionary<NSNumber *, id> *cuts;
static NSMutableDictionary<NSString *, NSNumber *> *cuts_by_axes;
static NSMutableDictionary<NSNumber *, NSArray *> *cut_axes; // what each can vary; CoreText takes 2 ms to say
static uint32_t cut_count;
static uint64_t swept;

static NSString *string(const uint8_t *p, size_t n) {
    return [[NSString alloc] initWithBytes:p length:n encoding:NSUTF8StringEncoding] ?: @"";
}

// Family names from font files, to name in an error: a file often calls itself "Fredoka Medium".
static NSMutableOrderedSet<NSString *> *loaded;

uint32_t studio_font_file(const uint8_t *path, size_t n) {
    NSURL *url = [NSURL fileURLWithPath:string(path, n)];
    CFErrorRef error = NULL;
    bool ok = CTFontManagerRegisterFontsForURL((__bridge CFURLRef)url, kCTFontManagerScopeProcess, &error);
    long code = error ? CFErrorGetCode(error) : 0;
    if (error) CFRelease(error);
    if (ok || code == kCTFontManagerErrorAlreadyRegistered) {
        if (!loaded) loaded = [NSMutableOrderedSet new];
        for (id d in CFBridgingRelease(CTFontManagerCreateFontDescriptorsFromURL((__bridge CFURLRef)url))) {
            NSString *name = CFBridgingRelease(CTFontDescriptorCopyAttribute((__bridge CTFontDescriptorRef)d, kCTFontFamilyNameAttribute));
            if (name) [loaded addObject:name];
        }
        return 1;
    }
    [Studio.shared fail:[NSString stringWithFormat:@"can't load the font file %@", url.path]];
    return 0;
}

// `spec` is `family|weight|italic|features|axes`: weight 100-900, features `ss01,tnum`, axes `wdth=80,slnt=-6`.
uint32_t studio_font(const uint8_t *p, size_t n) {
    NSString *spec = string(p, n);
    if (!fonts) { fonts = [NSMutableDictionary new]; fonts_by_key = [NSMutableDictionary new]; }
    if (fonts_by_key[spec]) return [fonts_by_key[spec] unsignedIntValue];
    NSArray<NSString *> *part = [spec componentsSeparatedByString:@"|"];
    NSString *family = part[0];
    double weight = part.count > 1 ? part[1].doubleValue : 400;
    bool italic = part.count > 2 && [part[2] isEqual:@"1"];

    CTFontRef base = NULL;
    if ([family isEqual:@"system"] || [family isEqual:@""]) base = CTFontCreateUIFontForLanguage(kCTFontUIFontSystem, 16, NULL);
    else if ([family isEqual:@"mono"]) {
        // SF Mono is a design of the system font, as NSFont's monospacedSystemFont asks for it.
        CTFontRef plain = CTFontCreateUIFontForLanguage(kCTFontUIFontSystem, 16, NULL);
        CTFontDescriptorRef d = CTFontCopyFontDescriptor(plain);
        CTFontDescriptorRef mono = CTFontDescriptorCreateCopyWithAttributes(d, (__bridge CFDictionaryRef)@{
            (id)kCTFontTraitsAttribute : @{@"NSCTFontUIFontDesignTrait" : @"NSCTFontUIFontDesignMonospaced"} });
        base = CTFontCreateWithFontDescriptor(mono, 16, NULL);
        CFRelease(mono); CFRelease(d); CFRelease(plain);
    }
    else {
        NSDictionary *a = @{(id)kCTFontFamilyNameAttribute : family};
        CTFontDescriptorRef d = CTFontDescriptorCreateWithAttributes((__bridge CFDictionaryRef)a);
        base = CTFontCreateWithFontDescriptor(d, 16, NULL);
        CFRelease(d);
        NSString *got = CFBridgingRelease(CTFontCopyFamilyName(base));
        if ([got caseInsensitiveCompare:family] != NSOrderedSame) {
            // CoreText silently answers with another font. A film in the wrong typeface is a failed film.
            NSString *ps = CFBridgingRelease(CTFontCopyPostScriptName(base));
            if ([ps caseInsensitiveCompare:family] != NSOrderedSame) {
                [Studio.shared fail:[NSString stringWithFormat:@"font \"%@\" isn't installed%@", family,
                    loaded.count ? [NSString stringWithFormat:@"; the film's own font files hold: %@", [loaded.array componentsJoinedByString:@", "]] : @"; put its file in assets/fonts or pick an installed family"]];
            }
        }
    }

    NSMutableDictionary *axes = [NSMutableDictionary new];
    NSArray *have = CFBridgingRelease(CTFontCopyVariationAxes(base));
    bool variable = false;
    for (NSDictionary *axis in have) {
        if ([axis[(id)kCTFontVariationAxisIdentifierKey] unsignedIntValue] == 'wght') {
            axes[@((uint32_t)'wght')] = @(MAX([axis[(id)kCTFontVariationAxisMinimumValueKey] doubleValue],
                                    MIN([axis[(id)kCTFontVariationAxisMaximumValueKey] doubleValue], weight)));
            variable = true;
        }
    }
    if (part.count > 4) {
        for (NSString *pair in [part[4] componentsSeparatedByString:@","]) {
            NSArray<NSString *> *kv = [pair componentsSeparatedByString:@"="];
            if (kv.count == 2 && kv[0].length == 4) {
                const char *t = kv[0].UTF8String;
                axes[@((uint32_t)t[0] << 24 | (uint32_t)t[1] << 16 | (uint32_t)t[2] << 8 | (uint32_t)t[3])] = @(kv[1].doubleValue);
            }
        }
    }
    NSMutableDictionary *attrs = [NSMutableDictionary new];
    if (axes.count) attrs[(id)kCTFontVariationAttribute] = axes;
    if (!variable || italic) {
        // CoreText's weight scale for static families, from the CSS numbers.
        static const double css[] = {100, 200, 300, 400, 500, 600, 700, 800, 900};
        static const double ct[] = {-0.8, -0.6, -0.4, 0, 0.23, 0.3, 0.4, 0.56, 0.62};
        double w = ct[0];
        for (int k = 1; k < 9; k++) if (weight >= css[k - 1]) w = ct[k - 1] + (ct[k] - ct[k - 1]) * MIN(1, (weight - css[k - 1]) / 100);
        NSMutableDictionary *traits = [NSMutableDictionary new];
        if (!variable) traits[(id)kCTFontWeightTrait] = @(w);
        if (italic) traits[(id)kCTFontSymbolicTrait] = @(kCTFontTraitItalic);
        attrs[(id)kCTFontTraitsAttribute] = traits;
        if (![family isEqual:@"system"] && ![family isEqual:@""] && ![family isEqual:@"mono"]) attrs[(id)kCTFontFamilyNameAttribute] = family;
    }
    NSMutableArray *features = [NSMutableArray new];
    if (part.count > 3) for (NSString *tag in [part[3] componentsSeparatedByString:@","])
        if (tag.length == 4) [features addObject:@{(id)kCTFontOpenTypeFeatureTag : tag, (id)kCTFontOpenTypeFeatureValue : @1}];
    if (features.count) attrs[(id)kCTFontFeatureSettingsAttribute] = features;

    CTFontDescriptorRef now = CTFontCopyFontDescriptor(base);
    CTFontDescriptorRef d = attrs[(id)kCTFontFamilyNameAttribute]
        ? CTFontDescriptorCreateWithAttributes((__bridge CFDictionaryRef)attrs)
        : CTFontDescriptorCreateCopyWithAttributes(now, (__bridge CFDictionaryRef)attrs);
    fonts[@(font_count)] = (__bridge id)d;
    CFRelease(d);
    CFRelease(now);
    CFRelease(base);
    fonts_by_key[spec] = @(font_count);
    return font_count++;
}

static uint32_t cut_id(CTFontRef font) {
    if (!cut_ids) {
        cut_ids = CFDictionaryCreateMutable(NULL, 0, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
        cuts = [NSMutableDictionary new];
        cuts_by_axes = [NSMutableDictionary new];
    }
    NSNumber *hit = (__bridge NSNumber *)CFDictionaryGetValue(cut_ids, font);
    if (hit) return hit.unsignedIntValue;
    CFDictionarySetValue(cut_ids, font, (__bridge CFTypeRef)@(++cut_count));
    cuts[@(cut_count)] = (__bridge id)font;
    return cut_count;
}

// Type that changes weight, and paths that grow, leave new outlines behind on every frame. At the
// first question of a frame nothing described earlier is needed any more except the frame before,
// which the next one is compared with; so once there is a lot, everything older goes.
static void sweep(void) {
    uint64_t now = Studio.shared.epoch;
    if (swept == now) return;
    swept = now;
    if (laid.count > 6000) {
        for (NSData *key in laid.allKeys) if (((Laid *)laid[key])->used + 2 < now) [laid removeObjectForKey:key];
    }
    if (fonts.count > 2000) { [fonts removeAllObjects]; [fonts_by_key removeAllObjects]; }
    if (![Studio.shared.outlines sweepBefore:now - MIN(now, 2)]) return;
    // Whatever still names an outline that went has to forget it.
    for (NSData *key in laid.allKeys) if (((Laid *)laid[key])->used + 2 < now) [laid removeObjectForKey:key];
    for (NSData *key in path_shapes.allKeys) if (![Studio.shared.outlines has:path_shapes[key].unsignedIntValue]) [path_shapes removeObjectForKey:key];
    for (id font in [(__bridge NSDictionary *)glyph_shapes allKeys]) {
        NSMutableDictionary *per = (__bridge NSMutableDictionary *)CFDictionaryGetValue(glyph_shapes, (__bridge CFTypeRef)font);
        bool alive = false;
        for (NSNumber *g in per.allKeys) {
            const Drawn *d = ((NSData *)per[g]).bytes;
            if (!d->shape) continue;
            if ([Studio.shared.outlines has:d->shape]) alive = true;
            else [per removeObjectForKey:g];
        }
        if (alive) continue;
        CFDictionaryRemoveValue(glyph_shapes, (__bridge CFTypeRef)font);
        NSNumber *cut = (__bridge NSNumber *)CFDictionaryGetValue(cut_ids, (__bridge CFTypeRef)font);
        if (!cut) continue;
        [cuts removeObjectForKey:cut];
        [cut_axes removeObjectForKey:cut];
        CFDictionaryRemoveValue(cut_ids, (__bridge CFTypeRef)font);
    }
    for (NSString *key in cuts_by_axes.allKeys) if (!cuts[cuts_by_axes[key]]) [cuts_by_axes removeObjectForKey:key];
}

static Drawn drawn_glyph(CTFontRef font, CGGlyph g, float size) {
    if (!glyph_shapes) glyph_shapes = CFDictionaryCreateMutable(NULL, 0, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    NSMutableDictionary *per = (__bridge NSMutableDictionary *)CFDictionaryGetValue(glyph_shapes, font);
    if (!per) {
        per = [NSMutableDictionary new];
        CFDictionarySetValue(glyph_shapes, font, (__bridge CFTypeRef)per);
    }
    NSData *hit = per[@(g)];
    if (hit) {
        [Studio.shared.outlines keep:((const Drawn *)hit.bytes)->shape];
        return *(const Drawn *)hit.bytes;
    }
    Drawn d = {0};
    CGPathRef path = CTFontCreatePathForGlyph(font, g, NULL);
    if (path) {
        CGAffineTransform unit = CGAffineTransformMakeScale(1 / size, -1 / size);
        // Variable fonts draw a letter as overlapping strokes; the shader counts area, so join them.
        CGPathRef whole = CGPathCreateCopyByNormalizing(path, false);
        CGPathRef p = CGPathCreateCopyByTransformingPath(whole, &unit);
        CGPathRelease(whole);
        // In type as big as the frame that would show as corners in its curves.
        d.shape = [Studio.shared.outlines add:p tolerance:size > 400 ? 0.05f / size : 1.0f / 6000];
        v4 b = [Studio.shared.outlines shape:d.shape].bounds;
        d.bx = b.x; d.by = b.y; d.bw = b.z - b.x; d.bh = b.w - b.y;
        CGPathRelease(p);
        CGPathRelease(path);
    } else if (CTFontGetSymbolicTraits(font) & kCTFontTraitColorGlyphs) {
        // Emoji are pictures: draw once, large, and let the sampler shrink them.
        if (!emoji) emoji = [NSMutableDictionary new];
        NSString *name = [NSString stringWithFormat:@"%@ %u", (NSString *)CFBridgingRelease(CTFontCopyPostScriptName(font)), g];
        if (emoji[name]) { per[@(g)] = emoji[name]; return *(const Drawn *)emoji[name].bytes; }
        const float px = 256;
        CTFontRef big = CTFontCreateCopyWithAttributes(font, px, NULL, NULL);
        CGRect box = CTFontGetBoundingRectsForGlyphs(big, kCTFontOrientationDefault, &g, NULL, 1);
        size_t w = (size_t)ceil(box.size.width) + 4, h = (size_t)ceil(box.size.height) + 4;
        CGColorSpaceRef rgb = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
        CGContextRef c = CGBitmapContextCreate(NULL, w, h, 8, w * 4, rgb, (uint32_t)kCGImageAlphaPremultipliedLast);
        CGPoint at = {2 - box.origin.x, 2 - box.origin.y};
        CTFontDrawGlyphs(big, &g, &at, 1, c);
        CGImageRef image = CGBitmapContextCreateImage(c);
        d.texture = [Studio.shared addImage:image];
        d.bx = (float)(box.origin.x - 2) / px;
        d.by = (float)-(box.origin.y - 2 + h) / px;
        d.bw = w / px;
        d.bh = h / px;
        CGImageRelease(image);
        CGContextRelease(c);
        CGColorSpaceRelease(rgb);
        CFRelease(big);
        emoji[name] = [NSData dataWithBytes:&d length:sizeof d];
    }
    per[@(g)] = [NSData dataWithBytes:&d length:sizeof d];
    return d;
}

// `align` holds the side in its low byte and the writing direction above it: 0 the text's own, 1 left to right, 2 right to left.
typedef struct { uint32_t font; float size, tracking, leading, width; uint32_t align; } Ask;

// Letters that never join the one after them.
static bool ends_join(unichar c) {
    static const unichar ends[] = {0x621, 0x622, 0x623, 0x624, 0x625, 0x627, 0x629, 0x62F, 0x630, 0x631, 0x632, 0x648, 0x671, 0x672, 0x673,
                                   0x675, 0x676, 0x677, 0x688, 0x691, 0x698, 0x6C0, 0x6C3, 0x6D2, 0x6D3, 0x6D5};
    for (size_t k = 0; k < sizeof ends / sizeof *ends; k++) if (ends[k] == c) return true;
    return (c >= 0x688 && c <= 0x699) || (c >= 0x6C4 && c <= 0x6CB);
}
static bool joins(unichar c) { return ((c >= 0x620 && c <= 0x64A) || (c >= 0x66E && c <= 0x6D3) || (c >= 0x750 && c <= 0x77F)) && c != 0x66D && c != 0x6D4; }
// Signs that bind the consonant after them into the same block: Khmer coeng, Devanagari virama and their kin.
static bool binds(unichar c) {
    return c == 0x94D || c == 0x9CD || c == 0xA4D || c == 0xACD || c == 0xB4D || c == 0xC4D || c == 0xCCD || c == 0xD4D || c == 0xDCA || c == 0x1039 || c == 0x17D2;
}

// Where the piece that has to move as one starts: a character with its marks, a Khmer syllable's
// stack, or a run of Arabic letters whose strokes touch.
static NSUInteger letter_start(NSString *s, NSUInteger at) {
    at = [s rangeOfComposedCharacterSequenceAtIndex:at].location;
    while (at > 0) {
        unichar before = [s characterAtIndex:at - 1];
        if (!binds(before)) {
            if (!joins([s characterAtIndex:at])) break;
            NSUInteger base = at - 1; // step over vowel marks to the letter that carries them
            while (base > 0 && [NSCharacterSet.nonBaseCharacterSet characterIsMember:[s characterAtIndex:base]]) base--;
            before = [s characterAtIndex:base];
            if (!joins(before) || ends_join(before)) break;
        }
        at = [s rangeOfComposedCharacterSequenceAtIndex:at - 1].location;
    }
    return at;
}

static NSUInteger utf8_offset(NSString *s, CFIndex utf16) {
    return [s lengthOfBytesUsingEncoding:NSUTF8StringEncoding] == s.length
        ? (NSUInteger)utf16 : [[s substringToIndex:(NSUInteger)utf16] lengthOfBytesUsingEncoding:NSUTF8StringEncoding];
}

static Laid *lay(Ask ask, const uint8_t *p, size_t n) {
    if (!laid) laid = [NSMutableDictionary new];
    NSMutableData *key = [NSMutableData dataWithBytes:&ask length:sizeof ask];
    [key appendBytes:p length:n];
    Laid *hit = laid[key];
    if (hit) {
        if (hit->used != Studio.shared.epoch) {
            const Glyph *g = hit.glyphs.bytes;
            for (uint32_t k = 0; k < hit->block.count; k++) [Studio.shared.outlines keep:g[k].shape];
            hit->used = Studio.shared.epoch;
        }
        return hit;
    }

    NSString *text = string(p, n);
    CTFontRef font = CTFontCreateWithFontDescriptor((__bridge CTFontDescriptorRef)fonts[@(ask.font)], ask.size, NULL);
    NSMutableDictionary *attrs = [@{(id)kCTFontAttributeName : (__bridge id)font} mutableCopy];
    // Tracking is in ems, like CSS letter-spacing.
    if (ask.tracking != 0) attrs[(id)kCTKernAttributeName] = @(ask.tracking * ask.size);
    uint32_t side = ask.align & 255, way = ask.align >> 8;
    if (way) {
        CTWritingDirection d = way == 2 ? kCTWritingDirectionRightToLeft : kCTWritingDirectionLeftToRight;
        CTParagraphStyleSetting set = {kCTParagraphStyleSpecifierBaseWritingDirection, sizeof d, &d};
        attrs[(id)kCTParagraphStyleAttributeName] = CFBridgingRelease(CTParagraphStyleCreate(&set, 1));
    }
    NSAttributedString *rich = [[NSAttributedString alloc] initWithString:text attributes:attrs];
    CTTypesetterRef setter = CTTypesetterCreateWithAttributedString((__bridge CFAttributedStringRef)rich);

    Laid *out = [Laid new];
    NSMutableData *glyphs = [NSMutableData new];
    float ascent = (float)CTFontGetAscent(font), descent = (float)CTFontGetDescent(font);
    float step = ask.leading > 0 ? ask.leading * ask.size : ascent + descent + (float)CTFontGetLeading(font);
    float first = (step - ascent - descent) / 2 + ascent, widest = 0;
    NSMutableArray *lines = [NSMutableArray new];
    CFIndex at = 0, length = (CFIndex)text.length;
    while (at < length) {
        CFIndex take = CTTypesetterSuggestLineBreak(setter, at, ask.width > 0 ? ask.width + 0.01 : 1e7);
        if (take <= 0) take = 1;
        CTLineRef line = CTTypesetterCreateLine(setter, CFRangeMake(at, take));
        double blank = CTLineGetTrailingWhitespaceWidth(line);
        float w = (float)(CTLineGetTypographicBounds(line, NULL, NULL, NULL) - blank);
        // A line that reads from right to left has its last space on the left, in front of the ink.
        if (blank > 0 && CTLineGetOffsetForStringIndex(line, at + take, NULL) > 0.01) blank = 0;
        if (ask.tracking != 0) w -= ask.tracking * ask.size; // the gap after the last letter isn't ink
        widest = MAX(widest, w);
        [lines addObject:@[ (__bridge id)line, @(w), @(blank) ]];
        CFRelease(line);
        at += take;
    }
    float frame = ask.width > 0 ? ask.width : widest;
    uint32_t row = 0;
    for (NSArray *entry in lines) {
        CTLineRef line = (__bridge CTLineRef)entry[0];
        float x0 = side == 1 ? (frame - [entry[1] floatValue]) / 2 : side == 2 ? frame - [entry[1] floatValue] : 0;
        x0 -= [entry[2] floatValue];
        float y0 = first + step * row;
        for (id item in (__bridge NSArray *)CTLineGetGlyphRuns(line)) {
            CTRunRef run = (__bridge CTRunRef)item;
            CTFontRef used = CFDictionaryGetValue(CTRunGetAttributes(run), kCTFontAttributeName);
            float size = (float)CTFontGetSize(used);
            uint32_t cut = cut_id(used);
            CFIndex count = CTRunGetGlyphCount(run);
            for (CFIndex k = 0; k < count; k++) {
                CGGlyph g; CGPoint pos; CGSize adv; CFIndex idx;
                CFRange one = CFRangeMake(k, 1);
                CTRunGetGlyphs(run, one, &g);
                CTRunGetPositions(run, one, &pos);
                CTRunGetAdvances(run, one, &adv);
                CTRunGetStringIndices(run, one, &idx);
                Drawn d = drawn_glyph(used, g, size);
                Glyph o = {d.shape, d.texture, (uint32_t)utf8_offset(text, idx), row,
                           x0 + (float)pos.x, y0 - (float)pos.y, (float)adv.width, size, d.bx, d.by, d.bw, d.bh,
                           (uint32_t)utf8_offset(text, (CFIndex)letter_start(text, (NSUInteger)idx)), cut, g, 0};
                [glyphs appendBytes:&o length:sizeof o];
            }
        }
        row++;
    }
    out.glyphs = glyphs;
    out->used = Studio.shared.epoch;
    out->block = (Block){frame, step * MAX(row, 1), ascent, descent, row, (uint32_t)(glyphs.length / sizeof(Glyph)), first, step};
    CFRelease(setter);
    CFRelease(font);
    laid[key] = out;
    return out;
}

// Two calls: ask with no room to learn the glyph count, then again to copy them out of the cache.
uint32_t studio_layout(uint32_t font, float size, float tracking, float leading, float width, uint32_t align,
                       const uint8_t *text, size_t n, Glyph *out, size_t room, Block *block) {
    @autoreleasepool {
        sweep();
        Laid *l = lay((Ask){font, size, tracking, leading, width, align}, text, n);
        *block = l->block;
        if (room >= l->block.count) memcpy(out, l.glyphs.bytes, l.glyphs.length);
        return l->block.count;
    }
}

static CTFontRef cut_of(uint32_t id) { return (__bridge CTFontRef)cuts[@(id)]; }

// The same letter with other axes, `wght=640,wdth=90`: its outline and advance, for a face that has
// them. An axis moves in 2048 steps, finer than anyone can see, so a weight that comes back is found again.
void studio_glyph(uint32_t font, uint32_t glyph, const uint8_t *axes, size_t n, Glyph *out) {
    @autoreleasepool {
        CTFontRef was = cut_of(font);
        if (!was) return;
        if (!cut_axes) cut_axes = [NSMutableDictionary new];
        NSArray *have = cut_axes[@(font)];
        if (!have) cut_axes[@(font)] = have = CFBridgingRelease(CTFontCopyVariationAxes(was)) ?: @[];
        if (!have.count) return;
        NSMutableDictionary *set = [CFBridgingRelease(CTFontCopyVariation(was)) mutableCopy] ?: [NSMutableDictionary new];
        NSMutableString *key = [NSMutableString stringWithFormat:@"%u", font];
        for (NSString *pair in [string(axes, n) componentsSeparatedByString:@","]) {
            NSArray<NSString *> *kv = [pair componentsSeparatedByString:@"="];
            if (kv.count != 2 || kv[0].length != 4) continue;
            const char *t = kv[0].UTF8String;
            uint32_t tag = (uint32_t)t[0] << 24 | (uint32_t)t[1] << 16 | (uint32_t)t[2] << 8 | (uint32_t)t[3];
            for (NSDictionary *axis in have) {
                if ([axis[(id)kCTFontVariationAxisIdentifierKey] unsignedIntValue] != tag) continue;
                double lo = [axis[(id)kCTFontVariationAxisMinimumValueKey] doubleValue], hi = [axis[(id)kCTFontVariationAxisMaximumValueKey] doubleValue];
                double step = round((MAX(lo, MIN(hi, kv[1].doubleValue)) - lo) / (hi - lo) * 2048);
                set[@(tag)] = @(lo + (hi - lo) * step / 2048);
                [key appendFormat:@",%x=%d", tag, (int)step];
            }
        }
        NSNumber *known = cuts_by_axes[key];
        CTFontRef now = known ? cut_of(known.unsignedIntValue) : NULL;
        if (now) CFRetain(now);
        else {
            CTFontDescriptorRef d = CTFontDescriptorCreateWithAttributes((__bridge CFDictionaryRef)@{(id)kCTFontVariationAttribute : set});
            now = CTFontCreateCopyWithAttributes(was, 0, NULL, d);
            CFRelease(d);
            cuts_by_axes[key] = @(cut_id(now));
        }
        CGGlyph g = (CGGlyph)glyph;
        CGSize adv;
        CTFontGetAdvancesForGlyphs(now, kCTFontOrientationHorizontal, &g, &adv, 1);
        Drawn d = drawn_glyph(now, g, (float)CTFontGetSize(now));
        out->shape = d.shape; out->texture = d.texture; out->font = cut_id(now); out->glyph = glyph;
        out->advance = (float)adv.width;
        out->bx = d.bx; out->by = d.by; out->bw = d.bw; out->bh = d.bh;
        CFRelease(now);
    }
}

typedef struct { uint8_t *verbs; float *points; size_t nv, np, room_v, room_p; float k; } Pour;

static void pour(void *ctx, const CGPathElement *e) {
    Pour *o = ctx;
    static const uint8_t verb[] = {'M', 'L', 'Q', 'C', 'Z'}, count[] = {1, 1, 2, 3, 0};
    if (o->nv < o->room_v) o->verbs[o->nv] = verb[e->type];
    o->nv++;
    for (int k = 0; k < count[e->type]; k++) {
        if (o->np + 2 <= o->room_p) {
            o->points[o->np] = (float)e->points[k].x * o->k;
            o->points[o->np + 1] = (float)-e->points[k].y * o->k;
        }
        o->np += 2;
    }
}

// A letter's outline in ems from its baseline point, y down, as `studio_path` takes it. Overlapping
// strokes are joined. Says how many verbs and numbers there are; asked with too little room, only that.
uint32_t studio_glyph_path(uint32_t font, uint32_t glyph, uint8_t *verbs, size_t nv, float *points, size_t np, uint32_t *numbers) {
    @autoreleasepool {
        *numbers = 0;
        CTFontRef f = cut_of(font);
        CGPathRef path = f ? CTFontCreatePathForGlyph(f, (CGGlyph)glyph, NULL) : NULL;
        if (!path) return 0;
        CGPathRef whole = CGPathCreateCopyByNormalizing(path, false);
        Pour o = {verbs, points, 0, 0, nv, np, (float)(1 / CTFontGetSize(f))};
        CGPathApply(whole, &o, pour);
        CGPathRelease(whole);
        CGPathRelease(path);
        *numbers = (uint32_t)o.np;
        return (uint32_t)o.nv;
    }
}

// Path data: verbs `M L Q C Z` with their points, already in local units. A width above 0 strokes it.
uint32_t studio_path(const uint8_t *verbs, size_t nv, const float *xy, size_t np, float width, uint32_t cap, uint32_t join,
                     const float *dash, size_t nd, float phase, float tolerance, uint32_t even_odd, float *bounds, size_t nb) {
    @autoreleasepool {
        sweep();
        if (!path_shapes) path_shapes = [NSMutableDictionary new];
        struct { float width, phase, tolerance; uint32_t cap, join, eo, nv, nd; } head = {width, phase, tolerance, cap, join, even_odd, (uint32_t)nv, (uint32_t)nd};
        NSMutableData *key = [NSMutableData dataWithBytes:&head length:sizeof head];
        [key appendBytes:verbs length:nv];
        [key appendBytes:xy length:np * 4];
        [key appendBytes:dash length:nd * 4];
        NSNumber *hit = path_shapes[key];
        uint32_t id = hit.unsignedIntValue;
        if (hit) [Studio.shared.outlines keep:id];
        if (!hit) {
            CGMutablePathRef m = CGPathCreateMutable();
            size_t at = 0;
            for (size_t k = 0; k < nv; k++) {
                size_t need = verbs[k] == 'C' ? 6 : verbs[k] == 'Q' ? 4 : verbs[k] == 'Z' ? 0 : 2;
                if (at + need > np) break;
                const float *q = xy + at;
                at += need;
                switch (verbs[k]) {
                    case 'M': CGPathMoveToPoint(m, NULL, q[0], q[1]); break;
                    case 'L': CGPathAddLineToPoint(m, NULL, q[0], q[1]); break;
                    case 'Q': CGPathAddQuadCurveToPoint(m, NULL, q[0], q[1], q[2], q[3]); break;
                    case 'C': CGPathAddCurveToPoint(m, NULL, q[0], q[1], q[2], q[3], q[4], q[5]); break;
                    case 'Z': CGPathCloseSubpath(m); break;
                }
            }
            CGPathRef p = CGPathCreateCopy(m);
            CGPathRelease(m);
            if (width > 0) {
                if (nd > 0) {
                    CGFloat gaps[16];
                    size_t count = MIN(nd, 16);
                    for (size_t k = 0; k < count; k++) gaps[k] = dash[k];
                    CGPathRef dashed = CGPathCreateCopyByDashingPath(p, NULL, phase, gaps, count);
                    CGPathRelease(p);
                    p = dashed;
                }
                CGPathRef s = CGPathCreateCopyByStrokingPath(p, NULL, width, (CGLineCap)cap, (CGLineJoin)join, 10);
                CGPathRelease(p);
                p = s;
            }
            CGPathRef whole = CGPathCreateCopyByNormalizing(p, even_odd != 0);
            CGPathRelease(p);
            p = whole;
            id = [Studio.shared.outlines add:p tolerance:tolerance];
            CGPathRelease(p);
            path_shapes[key] = @(id);
        }
        v4 b = [Studio.shared.outlines shape:id].bounds;
        if (nb >= 4) memcpy(bounds, &b, 16);
        return id;
    }
}

void studio_type_reset(void) {
    fonts = nil; fonts_by_key = nil; laid = nil; path_shapes = nil; emoji = nil;
    cuts = nil; cuts_by_axes = nil; cut_axes = nil; swept = 0;
    if (cut_ids) CFRelease(cut_ids);
    cut_ids = NULL;
    if (glyph_shapes) CFRelease(glyph_shapes);
    glyph_shapes = NULL;
}
