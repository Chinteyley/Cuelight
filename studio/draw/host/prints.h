// What decides a frame's pixels, boiled down to 16 bytes: two frames with the same print look the same.
// Never drawn from an id or a file's name, only from what is behind it.
#pragma once
#include <CommonCrypto/CommonDigest.h>
#include <stdbool.h>
#include <stdint.h>

// All zero: something in it can't be told, so it equals nothing, itself included.
typedef struct { uint64_t a, b; } Print;
typedef struct { CC_SHA256_CTX sum; bool sure; } Hash;

static inline bool print_sure(Print p) { return p.a || p.b; }
static inline Hash hash_new(void) { Hash h = {.sure = true}; CC_SHA256_Init(&h.sum); return h; }
static inline void hash_add(Hash *h, const void *bytes, size_t n) {
    // In parts: one update takes at most 4 GB.
    for (const uint8_t *p = bytes; n;) { size_t k = n < 1u << 30 ? n : 1u << 30; CC_SHA256_Update(&h->sum, p, (CC_LONG)k); p += k; n -= k; }
}
static inline void hash_print(Hash *h, Print p) { h->sure = h->sure && print_sure(p); hash_add(h, &p, sizeof p); }
static inline Print hash_end(Hash h) {
    union { uint8_t bytes[CC_SHA256_DIGEST_LENGTH]; Print print; } u;
    CC_SHA256_Final(u.bytes, &h.sum);
    return h.sure ? u.print : (Print){0, 0};
}
static inline Print print_of(const void *bytes, size_t n) { Hash h = hash_new(); hash_add(&h, bytes, n); return hash_end(h); }

#ifdef __OBJC__
#import <Foundation/Foundation.h>
// A film's own shader is told by its text only if nothing in it can stand for something that isn't there: another
// file, the clock, the name it was given for this run. So it has to be plain. No name of the compiler's or the
// studio's own (`__`, `own_`), no words glued into others, no other way to write a character, and of the
// preprocessor's lines only those that read nothing but Apple's headers. Anything else is drawn anew every time.
static inline Print shader_print(NSString *source, NSString *path) {
    bool (^has)(NSString *, NSString *) = ^bool(NSString *in, NSString *what) { return [in rangeOfString:what options:NSRegularExpressionSearch].location != NSNotFound; };
    // A line may go on in the next, as long as macros do
    NSString *text = [source stringByReplacingOccurrencesOfString:@"\\\\[ \\t]*\\r?\\n" withString:@"" options:NSRegularExpressionSearch range:NSMakeRange(0, source.length)];
    if (has(text, @"\\\\|\\?\\?|\\r(?!\\n)|[\\x00-\\x08\\x0B\\x0C\\x0E-\\x1F\\x7F]")) return (Print){0, 0};
    // Remarks on lines of their own may say anything; one behind code is read like the code
    text = [text stringByReplacingOccurrencesOfString:@"(?md)^[ \\t]*//(?:(?!\\*/)[^\\n])*$" withString:@"" options:NSRegularExpressionSearch range:NSMakeRange(0, text.length)];
    if (has(text, @"__|\\bown_|%:|#(?![ \\t]*(?:define|undef|if|ifdef|ifndef|elif|else|endif|pragma|error|warning)\\b|[ \\t]*include[ \\t]*<(?:metal_\\w+|simd/simd\\.h)>)")) return (Print){0, 0};
    NSData *both = [[NSString stringWithFormat:@"%@\n%@", path, source] dataUsingEncoding:NSUTF8StringEncoding];
    return print_of(both.bytes, both.length);
}
#endif
