// Pictures of everything far away, for scenes to stand in: read from a file or painted here.
#pragma once
#import <Metal/Metal.h>
#include "world_abi.h"
#include "../../draw/host/prints.h"

@interface Around3 : NSObject {
@public id<MTLTexture> picture; id<MTLBuffer> cells; float mean; // average brightness, all round
Print print;
} @end

// The painted ones, by number.
enum { AROUND_STUDIO = 1, AROUND_WINDOW = 2, AROUND_DUSK = 3, AROUND_PAINTED = 3 };
Around3 *around_painted(uint32_t which, id<MTLCommandQueue> queue);
// Any picture ImageIO reads (.hdr, .exr, .jpg), twice as wide as high. Nil when it can't be read.
Around3 *around_file(NSString *path, id<MTLCommandQueue> queue);

// Turns `share` (any non-negative weights) into an alias table: one even draw then finds a slot by its share.
void slots_fill(struct Slot *s, size_t n);
