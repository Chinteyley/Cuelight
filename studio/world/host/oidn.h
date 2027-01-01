// Intel's Open Image Denoise, when this Mac has it: nothing here is linked, only looked for.
#pragma once
#import <Metal/Metal.h>
#include <stdbool.h>
#include <stdint.h>
#include "../../draw/host/prints.h"

// Whether the library is here and runs on this GPU.
bool oidn_ready(id<MTLDevice> device, id<MTLCommandQueue> queue);
// "Open Image Denoise 2.5.0", or "" when it isn't used.
NSString *oidn_name(void);
// Of the library's own files: another build of it may clean differently under the same name.
Print oidn_print(void);
// The three buffers a picture of this size goes in by: colour, albedo, normal, four halves a pixel each.
NSArray<id<MTLBuffer>> *oidn_pages(uint32_t w, uint32_t h);
// Smooths the colour page in place. Goes onto the queue after what was committed before it, and what is
// committed next waits for it. Returns what went wrong, or nil.
NSString *oidn_run(uint32_t w, uint32_t h);
// Frees what the library used for the pictures so far; it keeps over 1 GB for each until it is asked. Waits for
// the queue, so call it when that is empty anyway.
void oidn_settle(void);
