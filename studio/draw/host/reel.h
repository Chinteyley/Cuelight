// The finished video. New pictures are encoded; stretches of an earlier version that would come out
// the same are taken over as they are. The sound is always made anew.
#pragma once
#import <AVFoundation/AVFoundation.h>

// What Blood calls the codecs (`film.blood`), and the curve of an HDR file.
enum { H264 = 0, HEVC, PRORES_4444, PRORES_422HQ };
enum { SDR = 0, HLG, PQ };

// An earlier version of the film, checked to be exactly the file it was when it was written.
@interface Former : NSObject
// Nil unless the file's SHA-256 is `sum` and each of its samples is one frame, in order, at an even pace.
+ (Former *)open:(NSString *)path sum:(NSString *)sum step:(CMTime)step;
// One byte for each frame: 1 where a decoder can begin without anything before it.
@property(readonly) NSData *starts;
@end

@interface Reel : NSObject
// `curve` says what the numbers mean: `SDR`, or the HDR curves `HLG` and `PQ`. `quality` 0 to 1.
- (instancetype)initWithPath:(NSString *)path codec:(uint32_t)codec curve:(uint32_t)curve quality:(float)quality width:(uint32_t)w height:(uint32_t)h step:(CMTime)step;
- (bool)listen:(NSString *)path from:(double)from length:(double)length;
@property Former *former;
// Somewhere to draw the next frame: 4:2:0 in eight bits (H.264) or ten (HEVC), 4:2:2 or 4:4:4 with alpha
// in sixteen (ProRes). The caller releases it.
- (CVPixelBufferRef)blank;
// The next frame is this picture, or everything up to frame `end` is what `former` has there. In order,
// from one thread at a time.
- (void)add:(CVPixelBufferRef)picture;
- (void)copyTo:(int64_t)end;
- (void)finish;
@property(readonly) NSString *wrong; // what went wrong first, or nil
@property(readonly) bool stale;      // `former` can't be used after all: render without it
@end

// The file's SHA-256 in hex; nil when it can't be read.
NSString *reel_sum(NSString *path);
