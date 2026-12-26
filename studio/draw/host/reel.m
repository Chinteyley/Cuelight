#import "reel.h"
#import <CommonCrypto/CommonDigest.h>
#import <VideoToolbox/VideoToolbox.h>
#include <sys/stat.h>

NSString *reel_sum(NSString *path) {
    FILE *f = fopen(path.fileSystemRepresentation, "rb");
    if (!f) return nil;
    CC_SHA256_CTX c;
    CC_SHA256_Init(&c);
    const size_t room = 4 << 20;
    void *bytes = malloc(room);
    size_t n;
    while ((n = fread(bytes, 1, room, f)) > 0) CC_SHA256_Update(&c, bytes, (CC_LONG)n);
    bool good = !ferror(f);
    free(bytes);
    fclose(f);
    uint8_t sum[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256_Final(sum, &c);
    NSMutableString *hex = [NSMutableString new];
    for (size_t k = 0; k < sizeof sum; k++) [hex appendFormat:@"%02x", sum[k]];
    return good ? hex : nil;
}

// A sample's first picture unit: a frame that forgets everything before it, and shows after everything
// before it. Other key frames in HEVC may lean on what came earlier.
static bool begins(CMSampleBufferRef b) {
    FourCharCode kind = CMFormatDescriptionGetMediaSubType(CMSampleBufferGetFormatDescription(b));
    if (kind != kCMVideoCodecType_H264 && kind != kCMVideoCodecType_HEVC) return true; // ProRes: every frame is whole
    CMBlockBufferRef data = CMSampleBufferGetDataBuffer(b);
    size_t size = CMBlockBufferGetDataLength(data);
    for (size_t at = 0; at + 5 <= size;) {
        uint8_t h[5];
        if (CMBlockBufferCopyDataBytes(data, at, 5, h)) return false;
        int unit = kind == kCMVideoCodecType_H264 ? h[4] & 31 : h[4] >> 1 & 63;
        if (kind == kCMVideoCodecType_H264 ? unit >= 1 && unit <= 5 : unit < 32) return kind == kCMVideoCodecType_H264 ? unit == 5 : unit == 19 || unit == 20;
        at += 4 + ((size_t)h[0] << 24 | (size_t)h[1] << 16 | (size_t)h[2] << 8 | h[3]);
    }
    return false;
}

@implementation Former {
    @public
    NSString *_path;
    struct stat _was;
    CMFormatDescriptionRef _format;
    AVAssetReader *_reader;
    int64_t _at;
}

- (void)dealloc { if (_format) CFRelease(_format); }

- (bool)rewind {
    AVURLAsset *asset = [AVURLAsset URLAssetWithURL:[NSURL fileURLWithPath:_path] options:@{AVURLAssetPreferPreciseDurationAndTimingKey : @YES}];
    #pragma clang diagnostic push
    #pragma clang diagnostic ignored "-Wdeprecated-declarations"
    AVAssetTrack *track = [asset tracksWithMediaType:AVMediaTypeVideo].firstObject; // local file: nothing to wait for
    #pragma clang diagnostic pop
    _reader = track ? [AVAssetReader assetReaderWithAsset:asset error:nil] : nil;
    if (!_reader) return false;
    AVAssetReaderTrackOutput *out = [AVAssetReaderTrackOutput assetReaderTrackOutputWithTrack:track outputSettings:nil];
    out.alwaysCopiesSampleData = NO;
    [_reader addOutput:out];
    _at = 0;
    return [_reader startReading];
}

// The next frame as it lies in the file, or NULL after the last.
- (CMSampleBufferRef)next CF_RETURNS_RETAINED {
    CMSampleBufferRef b;
    // Between stretches the reader may hand over a marker with nothing in it.
    while ((b = [_reader.outputs[0] copyNextSampleBuffer]) && CMSampleBufferGetNumSamples(b) == 0) CFRelease(b);
    if (b) _at++;
    return b;
}

- (bool)untouched {
    struct stat now;
    return !stat(_path.fileSystemRepresentation, &now) && now.st_ino == _was.st_ino && now.st_size == _was.st_size
        && now.st_mtimespec.tv_sec == _was.st_mtimespec.tv_sec && now.st_mtimespec.tv_nsec == _was.st_mtimespec.tv_nsec;
}

+ (Former *)open:(NSString *)path sum:(NSString *)sum step:(CMTime)step {
    Former *f = [Former new];
    f->_path = path;
    if (stat(path.fileSystemRepresentation, &f->_was) || ![reel_sum(path) isEqualToString:sum] || ![f rewind]) return nil;
    NSMutableData *starts = [NSMutableData new];
    CMSampleBufferRef b;
    while ((b = [f next])) {
        CMFormatDescriptionRef format = CMSampleBufferGetFormatDescription(b);
        if (!f->_format) f->_format = (CMFormatDescriptionRef)CFRetain(format);
        bool even = CMSampleBufferGetNumSamples(b) == 1 && CMFormatDescriptionEqual(format, f->_format)
            && CMTimeCompare(CMSampleBufferGetPresentationTimeStamp(b), CMTimeMultiply(step, (int32_t)(f->_at - 1))) == 0;
        uint8_t start = begins(b);
        CFRelease(b);
        if (!even) return nil;
        [starts appendBytes:&start length:1];
    }
    if (f->_reader.status != AVAssetReaderStatusCompleted || !starts.length) return nil;
    f->_starts = starts;
    f->_reader = nil;
    return f;
}
@end

@implementation Reel {
    NSString *_path;
    uint32_t _codec, _curve, _w, _h;
    float _quality;
    CMTime _step;
    int64_t _frames; // handed over so far
    VTCompressionSessionRef _encoder;
    bool _cut;       // the next new frame can't lean on the one before it
    AVAssetWriter *_writer;
    AVAssetWriterInput *_input, *_ear;
    CMFormatDescriptionRef _format;
    AVAssetReader *_reader;
    CMTime _from;
    dispatch_group_t _sound;
}

- (void)fail:(NSString *)message { @synchronized(self) { if (!_wrong) _wrong = message; } }

- (instancetype)initWithPath:(NSString *)path codec:(uint32_t)codec curve:(uint32_t)curve quality:(float)quality width:(uint32_t)w height:(uint32_t)h step:(CMTime)step {
    self = [super init];
    _path = path; _codec = codec; _curve = curve; _quality = quality; _w = w; _h = h; _step = step;
    _cut = true;
    NSURL *url = [NSURL fileURLWithPath:path];
    [NSFileManager.defaultManager removeItemAtURL:url error:nil];
    NSError *e = nil;
    _writer = [AVAssetWriter assetWriterWithURL:url fileType:codec >= PRORES_4444 ? AVFileTypeQuickTimeMovie : AVFileTypeMPEG4 error:&e];
    if (!_writer) [self fail:[NSString stringWithFormat:@"can't write %@: %@", path, e.localizedDescription]];
    _writer.shouldOptimizeForNetworkUse = codec < PRORES_4444;
    return self;
}

- (void)dealloc {
    if (_encoder) { VTCompressionSessionInvalidate(_encoder); CFRelease(_encoder); }
    if (_format) CFRelease(_format);
}

// --- pictures -------------------------------------------------------------------------------

// 24 and 4 bytes, big-endian (HEVC annex D): a 1000-nit P3 screen, and how bright the brightest pixel may be.
// How bright a whole frame gets isn't known before the film is drawn, and 0 says so.
static NSData *mastering(void) {
    uint16_t xy[8] = {13250, 34500, 7500, 3000, 34000, 16000, 15635, 16450}; // green, blue, red, white; in 1/50000
    uint32_t nits[2] = {1000 * 10000, 1};                                    // most and least, in 1/10000
    for (int k = 0; k < 8; k++) xy[k] = CFSwapInt16HostToBig(xy[k]);
    for (int k = 0; k < 2; k++) nits[k] = CFSwapInt32HostToBig(nits[k]);
    NSMutableData *d = [NSMutableData dataWithBytes:xy length:sizeof xy];
    [d appendBytes:nits length:sizeof nits];
    return d;
}
static NSData *brightest(void) {
    uint16_t v[2] = {CFSwapInt16HostToBig(1000), 0};
    return [NSData dataWithBytes:v length:sizeof v];
}

- (bool)wake {
    if (_encoder) return true;
    const CMVideoCodecType kinds[] = {kCMVideoCodecType_H264, kCMVideoCodecType_HEVC, kCMVideoCodecType_AppleProRes4444, kCMVideoCodecType_AppleProRes422HQ};
    const OSType pixels[] = {kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange, kCVPixelFormatType_420YpCbCr10BiPlanarVideoRange, kCVPixelFormatType_4444AYpCbCr16, kCVPixelFormatType_422YpCbCr16BiPlanarVideoRange};
    bool prores = _codec >= PRORES_4444;
    VTCompressionSessionRef made = NULL;
    OSStatus e = VTCompressionSessionCreate(NULL, (int32_t)_w, (int32_t)_h, kinds[_codec], NULL, (__bridge CFDictionaryRef)@{
        (id)kCVPixelBufferPixelFormatTypeKey : @(pixels[_codec]),
        (id)kCVPixelBufferWidthKey : @(_w), (id)kCVPixelBufferHeightKey : @(_h),
        (id)kCVPixelBufferMetalCompatibilityKey : @YES, (id)kCVPixelBufferIOSurfacePropertiesKey : @{},
    }, NULL, NULL, NULL, &made);
    if (e) { [self fail:[NSString stringWithFormat:@"this Mac has no encoder for this film (%d)", (int)e]]; return false; }
    NSMutableDictionary *how = [@{
        (id)kVTCompressionPropertyKey_RealTime : @NO,
        (id)kVTCompressionPropertyKey_ExpectedFrameRate : @(1 / CMTimeGetSeconds(_step)),
        (id)kVTCompressionPropertyKey_ColorPrimaries : (id)(_curve ? kCVImageBufferColorPrimaries_ITU_R_2020 : kCVImageBufferColorPrimaries_ITU_R_709_2),
        (id)kVTCompressionPropertyKey_TransferFunction : (id)(_curve == HLG ? kCVImageBufferTransferFunction_ITU_R_2100_HLG : _curve == PQ ? kCVImageBufferTransferFunction_SMPTE_ST_2084_PQ : kCVImageBufferTransferFunction_ITU_R_709_2),
        (id)kVTCompressionPropertyKey_YCbCrMatrix : (id)(_curve ? kCVImageBufferYCbCrMatrix_ITU_R_2020 : kCVImageBufferYCbCrMatrix_ITU_R_709_2),
    } mutableCopy];
    if (!prores) [how addEntriesFromDictionary:@{
        (id)kVTCompressionPropertyKey_Quality : @(_quality),
        // A later render can only take over from a key frame on, so what follows a change is drawn again up
        // to the next one. Twice a second costs 1 to 6% in size.
        (id)kVTCompressionPropertyKey_MaxKeyFrameIntervalDuration : @0.5,
        // Frames lie in the file in the order they show, so a stretch may stop after any of them. At this
        // quality it takes no more room.
        (id)kVTCompressionPropertyKey_AllowFrameReordering : @NO,
    }];
    if (_codec == H264) {
        how[(id)kVTCompressionPropertyKey_ProfileLevel] = (id)kVTProfileLevel_H264_High_AutoLevel;
        how[(id)kVTCompressionPropertyKey_H264EntropyMode] = (id)kVTH264EntropyMode_CABAC;
    }
    if (_codec == HEVC) {
        how[(id)kVTCompressionPropertyKey_AllowOpenGOP] = @NO;
        how[(id)kVTCompressionPropertyKey_ProfileLevel] = (id)kVTProfileLevel_HEVC_Main10_AutoLevel;
        // Or the encoder adds Dolby Vision data of its own to HLG, and screens that know it change the picture.
        if (_curve == HLG) how[(id)kVTCompressionPropertyKey_HDRMetadataInsertionMode] = (id)kVTHDRMetadataInsertionMode_None;
    }
    if (_curve == PQ) {
        how[(id)kVTCompressionPropertyKey_MasteringDisplayColorVolume] = mastering();
        how[(id)kVTCompressionPropertyKey_ContentLightLevelInfo] = brightest();
    }
    for (NSString *key in how) {
        e = VTSessionSetProperty(made, (__bridge CFStringRef)key, (__bridge CFTypeRef)how[key]);
        // A setting an encoder doesn't know is one it doesn't need, but it has to do as asked about these.
        if (e && !prores) { [self fail:[NSString stringWithFormat:@"the encoder won't take %@ (%d)", key, (int)e]]; CFRelease(made); return false; }
    }
    _encoder = made; // only now: frames may be on their way to the file on another thread
    return true;
}

- (CVPixelBufferRef)blank {
    CVPixelBufferRef px = NULL;
    if ([self wake]) CVPixelBufferPoolCreatePixelBuffer(NULL, VTCompressionSessionGetPixelBufferPool(_encoder), &px);
    if (!px) [self fail:@"the encoder has no frame buffers left"];
    return px;
}

- (void)add:(CVPixelBufferRef)picture {
    int64_t n = _frames++;
    NSDictionary *how = _cut ? @{(id)kVTEncodeFrameOptionKey_ForceKeyFrame : @YES} : nil;
    _cut = false;
    OSStatus e = VTCompressionSessionEncodeFrameWithOutputHandler(_encoder, picture, CMTimeMultiply(_step, (int32_t)n), _step, (__bridge CFDictionaryRef)how, NULL,
        ^(OSStatus status, VTEncodeInfoFlags flags, CMSampleBufferRef b) {
            if (status || !b) [self fail:[NSString stringWithFormat:@"encoder stopped at frame %lld (%d)", n, (int)status]];
            else [self put:b];
        });
    if (e) [self fail:[NSString stringWithFormat:@"encoder stopped at frame %lld (%d)", n, (int)e]];
}

- (void)copyTo:(int64_t)end {
    // Everything new has to be in the file before the old goes behind it.
    if (_encoder) VTCompressionSessionCompleteFrames(_encoder, kCMTimeInvalid);
    if (!_former->_reader && ![_former rewind]) { _stale = true; return; }
    while (_frames < end && !_stale && !_wrong) {
        CMSampleBufferRef b = [_former next];
        if (!b) { _stale = true; return; }
        if (_former->_at > _frames) { [self put:b]; _frames++; }
        CFRelease(b);
    }
    _cut = true;
}

// Both kinds of samples say the same about themselves where it matters to a decoder. How many bits a colour
// has is in the atoms, with the codec's own settings.
static bool alike(CMFormatDescriptionRef a, CMFormatDescriptionRef b) {
    static const CFStringRef *const same[] = {&kCMFormatDescriptionExtension_SampleDescriptionExtensionAtoms, &kCMFormatDescriptionExtension_ColorPrimaries,
        &kCMFormatDescriptionExtension_TransferFunction, &kCMFormatDescriptionExtension_YCbCrMatrix, &kCMFormatDescriptionExtension_FullRangeVideo,
        &kCMFormatDescriptionExtension_MasteringDisplayColorVolume, &kCMFormatDescriptionExtension_ContentLightLevelInfo};
    CMVideoDimensions p = CMVideoFormatDescriptionGetDimensions(a), q = CMVideoFormatDescriptionGetDimensions(b);
    if (p.width != q.width || p.height != q.height || CMFormatDescriptionGetMediaSubType(a) != CMFormatDescriptionGetMediaSubType(b)) return false;
    for (size_t k = 0; k < sizeof same / sizeof *same; k++) {
        id x = (__bridge id)CMFormatDescriptionGetExtension(a, *same[k]), y = (__bridge id)CMFormatDescriptionGetExtension(b, *same[k]);
        if (x != y && ![x isEqual:y]) return false;
    }
    return true;
}

// One sample goes into the file. All of them carry one description, or the track would switch formats at every seam.
- (void)put:(CMSampleBufferRef)b {
    if (_stale || _wrong) return;
    CMFormatDescriptionRef own = CMSampleBufferGetFormatDescription(b);
    if (!_writer.inputs.count && ![self begin:_former ? _former->_format : own]) return;
    if (!alike(own, _format)) {
        // Another version of macOS may write other settings than it did last time.
        if (_former) _stale = true; else [self fail:@"the encoder changed its settings halfway"];
        return;
    }
    CMTime at = CMSampleBufferGetPresentationTimeStamp(b);
    CMSampleTimingInfo t = {_step, at, at};
    size_t size = CMSampleBufferGetTotalSampleSize(b);
    CMSampleBufferRef mine = NULL;
    CMSampleBufferCreateReady(NULL, CMSampleBufferGetDataBuffer(b), _format, 1, 1, &t, 1, &size, &mine);
    if (!mine) { [self fail:@"an encoded frame can't be read back"]; return; }
    CFArrayRef from = CMSampleBufferGetSampleAttachmentsArray(b, false);
    if (from && CFArrayGetCount(from)) {
        NSMutableDictionary *to = (__bridge NSMutableDictionary *)CFArrayGetValueAtIndex(CMSampleBufferGetSampleAttachmentsArray(mine, true), 0);
        [to addEntriesFromDictionary:(__bridge NSDictionary *)CFArrayGetValueAtIndex(from, 0)];
    }
    while (!_input.readyForMoreMediaData && _writer.status == AVAssetWriterStatusWriting) usleep(200);
    if (![_input appendSampleBuffer:mine]) [self fail:[NSString stringWithFormat:@"can't write the video: %@", _writer.error.localizedDescription]];
    CFRelease(mine);
}

// The file can only be begun once it is known how its samples describe themselves.
- (bool)begin:(CMFormatDescriptionRef)format {
    _format = (CMFormatDescriptionRef)CFRetain(format);
    _input = [AVAssetWriterInput assetWriterInputWithMediaType:AVMediaTypeVideo outputSettings:nil sourceFormatHint:format];
    _input.expectsMediaDataInRealTime = NO;
    _input.mediaTimeScale = _step.timescale;
    [_writer addInput:_input];
    if (_reader) {
        _ear = [AVAssetWriterInput assetWriterInputWithMediaType:AVMediaTypeAudio outputSettings:@{
            AVFormatIDKey : @(kAudioFormatMPEG4AAC), AVSampleRateKey : @48000, AVNumberOfChannelsKey : @2, AVEncoderBitRateKey : @256000,
        }];
        _ear.expectsMediaDataInRealTime = NO;
        [_writer addInput:_ear];
    }
    if (![_writer startWriting]) { [self fail:[NSString stringWithFormat:@"encoder: %@", _writer.error.localizedDescription]]; return false; }
    [_writer startSessionAtSourceTime:kCMTimeZero];
    if (_ear) [self feed];
    return true;
}

// --- sound ----------------------------------------------------------------------------------

// Opens the soundtrack for the film's audio track, `from` seconds in.
- (bool)listen:(NSString *)path from:(double)from length:(double)length {
    AVURLAsset *asset = [AVURLAsset URLAssetWithURL:[NSURL fileURLWithPath:path] options:nil];
    __block AVAssetTrack *track = nil;
    dispatch_semaphore_t got = dispatch_semaphore_create(0);
    [asset loadTracksWithMediaType:AVMediaTypeAudio completionHandler:^(NSArray<AVAssetTrack *> *t, NSError *e) { track = t.firstObject; dispatch_semaphore_signal(got); }];
    dispatch_semaphore_wait(got, DISPATCH_TIME_FOREVER);
    _reader = track ? [AVAssetReader assetReaderWithAsset:asset error:nil] : nil;
    if (!_reader) { [self fail:[NSString stringWithFormat:@"can't read the sound file %@", path]]; return false; }
    [_reader addOutput:[AVAssetReaderTrackOutput assetReaderTrackOutputWithTrack:track outputSettings:@{
        AVFormatIDKey : @(kAudioFormatLinearPCM), AVSampleRateKey : @48000, AVNumberOfChannelsKey : @2,
        AVLinearPCMBitDepthKey : @32, AVLinearPCMIsFloatKey : @YES, AVLinearPCMIsNonInterleaved : @NO, AVLinearPCMIsBigEndianKey : @NO,
    }]];
    _from = CMTimeMakeWithSeconds(from, 48000);
    _reader.timeRange = CMTimeRangeMake(_from, CMTimeMakeWithSeconds(length, 48000));
    return true;
}

// Hands sound over whenever the file is ready for more, next to the picture that goes with it.
- (void)feed {
    AVAssetReader *reader = _reader;
    AVAssetReaderOutput *source = reader.outputs[0];
    AVAssetWriterInput *ear = _ear;
    CMTime start = _from;
    dispatch_group_t group = _sound = dispatch_group_create();
    __block bool over = false;
    dispatch_group_enter(group);
    [reader startReading];
    [ear requestMediaDataWhenReadyOnQueue:dispatch_queue_create("studio.sound", DISPATCH_QUEUE_SERIAL) usingBlock:^{
        while (!over && ear.readyForMoreMediaData) {
            CMSampleBufferRef b = [source copyNextSampleBuffer], moved = NULL;
            if (b) {
                CMSampleTimingInfo t;
                CMSampleBufferGetSampleTimingInfo(b, 0, &t);
                t.presentationTimeStamp = CMTimeSubtract(t.presentationTimeStamp, start);
                CMSampleBufferCreateCopyWithNewTiming(NULL, b, 1, &t, &moved);
                CFRelease(b);
            }
            bool kept = moved && [ear appendSampleBuffer:moved];
            if (moved) CFRelease(moved);
            if (!kept) {
                if (reader.status == AVAssetReaderStatusFailed) [self fail:[NSString stringWithFormat:@"sound: %@", reader.error.localizedDescription]];
                over = true;
                [ear markAsFinished];
                dispatch_group_leave(group);
            }
        }
    }];
}

- (void)finish {
    if (_encoder) VTCompressionSessionCompleteFrames(_encoder, kCMTimeInvalid);
    if (_former && ![_former untouched]) _stale = true;
    if (!_input || _writer.status != AVAssetWriterStatusWriting) return;
    if (_stale || _wrong) { [_writer cancelWriting]; return; }
    [_input markAsFinished];
    if (_sound) dispatch_group_wait(_sound, DISPATCH_TIME_FOREVER);
    dispatch_semaphore_t done = dispatch_semaphore_create(0);
    [_writer endSessionAtSourceTime:CMTimeMultiply(_step, (int32_t)_frames)];
    [_writer finishWritingWithCompletionHandler:^{ dispatch_semaphore_signal(done); }];
    dispatch_semaphore_wait(done, DISPATCH_TIME_FOREVER);
    if (_writer.status != AVAssetWriterStatusCompleted) [self fail:[NSString stringWithFormat:@"encoder: %@", _writer.error.localizedDescription]];
}
@end
