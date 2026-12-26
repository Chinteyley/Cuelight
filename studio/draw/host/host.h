// Shared inside the native host only. Blood sees the `studio_*` functions through `host.blood`.
#pragma once
#import <Foundation/Foundation.h>
#import <CoreText/CoreText.h>
#import <Metal/Metal.h>
#include "abi.h"
#include "prints.h"

// The first ids belong to layers and surfaces drawn inside a frame; pictures follow.
enum { SLOTS = 128 };
enum { CMD_DRAW = 1, CMD_LAYER_BEGIN, CMD_LAYER_END, CMD_BACKDROP, CMD_SURFACE_BEGIN, CMD_SURFACE_END, CMD_SHADER, CMD_MESH, CMD_SWARM, CMD_LOOK };

typedef struct { simd_float2 a, b; } Seg;

// GPU storage for outlines. An id stays valid while `add` or `keep` named it in this frame or the one before.
@interface Outlines : NSObject
@property(readonly) id<MTLBuffer> shapes, bands, segs;
- (instancetype)initWithDevice:(id<MTLDevice>)device;
- (uint32_t)add:(CGPathRef)path tolerance:(float)tolerance;
- (struct Shape)shape:(uint32_t)index;
- (void)keep:(uint32_t)index;
- (bool)has:(uint32_t)index;
- (Print)print:(uint32_t)index;
// Once they take a lot of room, drops the outlines last named before `epoch` and closes the gaps.
- (bool)sweepBefore:(uint64_t)epoch;
@end

@interface Studio : NSObject
+ (Studio *)shared;
@property(readonly) id<MTLDevice> device;
@property(readonly) id<MTLCommandQueue> queue;
@property(readonly) Outlines *outlines;
- (uint32_t)addTexture:(id<MTLTexture>)texture;
- (uint32_t)addImage:(CGImageRef)image;
// Points an id at new pixels. The old texture lives until every submitted frame is done with it.
- (void)replace:(uint32_t)texture with:(id<MTLTexture>)next;
// What is on a picture. One that nobody describes makes every frame it is in be drawn anew.
- (void)picture:(uint32_t)texture is:(Print)print;
- (Print)picturePrint:(uint32_t)texture;
- (Print)programPrint:(uint32_t)program;
- (Print)lutPrint:(uint32_t)lut;
- (void)fail:(NSString *)message;
- (void)kernel:(NSString *)name on:(id<MTLComputeCommandEncoder>)enc grid:(MTLSize)grid;
// Goes up with every frame described. A picture handed out in this one may still be waiting to be drawn.
@property(readonly) uint64_t epoch;
@end

// The engine, and the machine it runs on.
Print engine_print(id<MTLDevice> device);
void hash_list(Hash *h, Studio *studio, const uint32_t *cmds, size_t nc, const struct Inst *insts, size_t ni, const struct Paint *paints, size_t np, const struct Clip *clips, size_t nk);

// For native code in other packages (`world`), which can't include this header.
void *studio_device(void);  // id<MTLDevice>
void *studio_queue(void);   // id<MTLCommandQueue>; frames are committed to it in order
uint32_t studio_texture(uint32_t id, void *texture); // id 0 registers a new one; returns the id
void studio_fail(const char *message);
void *studio_picture(uint32_t id);                   // id<MTLTexture> behind an id, or NULL
void studio_picture_print(uint32_t id, uint64_t print[2]);     // both 0: not known
void studio_picture_is(uint32_t id, const uint64_t print[2]);
uint32_t studio_dry(void); // frames are only being compared: nothing has to be on the pictures
