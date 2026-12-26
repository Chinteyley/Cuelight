// Finds a dancer's body in every frame of a video with what macOS has built in, for `cue act dance.mov`.
//
//   pose <in.mov> <overlay.mp4> <from> <to>
//
// One line of JSON a frame on stdout: `t` in seconds from the start, `p` the joints in metres from the hips (x to
// the right of the picture, y up, z to the lens), `i` the same joints in the picture (0..1, y up), `a` its width
// over its height. A frame with nobody in it has only `t`. The overlay is the video with the skeleton drawn on it.
import AVFoundation
import CoreGraphics
import Foundation
import VideoToolbox
import Vision
import simd

typealias Joint = VNHumanBodyPose3DObservation.JointName
// The order `cli/act.blood` reads
let joints: [Joint] = [.root, .spine, .centerShoulder, .topHead, .leftShoulder, .rightShoulder, .leftElbow, .rightElbow, .leftWrist, .rightWrist, .leftHip, .rightHip, .leftKnee, .rightKnee, .leftAnkle, .rightAnkle]
let bones = [(0, 1), (1, 2), (2, 3), (2, 4), (4, 6), (6, 8), (2, 5), (5, 7), (7, 9), (0, 10), (10, 12), (12, 14), (0, 11), (11, 13), (13, 15)]
let lefts: Set<Int> = [4, 6, 8, 10, 12, 14]
let rights: Set<Int> = [5, 7, 9, 11, 13, 15]

func stop(_ why: String) -> Never {
    FileHandle.standardError.write((why + "\n").data(using: .utf8)!)
    exit(1)
}

struct Body { var at: [simd_float3]; var seen: [CGPoint] }

/// One for the whole video: making it loads the model.
func request() throws -> VNDetectHumanBodyPose3DRequest {
    let ask = VNDetectHumanBodyPose3DRequest()
    // The neural engine, where there is one: the GPU may be busy with a film
    for (stage, devices) in try ask.supportedComputeStageDevices {
        if let engine = devices.first(where: { if case .neuralEngine = $0 { return true } else { return false } }) { ask.setComputeDevice(engine, for: stage) }
    }
    return ask
}

func body(in picture: CVPixelBuffer, _ ask: VNDetectHumanBodyPose3DRequest) throws -> Body? {
    try VNImageRequestHandler(cvPixelBuffer: picture).perform([ask])
    guard let one = ask.results?.first else { return nil }
    var out = Body(at: [], seen: [])
    // Turns the body's own axes into the camera's
    let m = one.cameraOriginMatrix
    let turn = simd_float3x3(simd_make_float3(m.columns.0), simd_make_float3(m.columns.1), simd_make_float3(m.columns.2))
    let root = simd_make_float3(try one.recognizedPoint(.root).position.columns.3)
    for j in joints {
        out.at.append(turn * (simd_make_float3(try one.recognizedPoint(j).position.columns.3) - root))
        let p = try one.pointInImage(j)
        out.seen.append(CGPoint(x: p.x, y: p.y))
    }
    return out
}

func draw(_ who: Body?, over picture: CVPixelBuffer, into target: CVPixelBuffer) {
    CVPixelBufferLockBaseAddress(target, [])
    defer { CVPixelBufferUnlockBaseAddress(target, []) }
    let (w, h) = (CGFloat(CVPixelBufferGetWidth(target)), CGFloat(CVPixelBufferGetHeight(target)))
    guard let c = CGContext(data: CVPixelBufferGetBaseAddress(target), width: Int(w), height: Int(h), bitsPerComponent: 8, bytesPerRow: CVPixelBufferGetBytesPerRow(target), space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue) else { return }
    var image: CGImage?
    VTCreateCGImageFromCVPixelBuffer(picture, options: nil, imageOut: &image)
    if let image { c.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h)) }
    c.setLineCap(.round)
    guard let who else {
        c.setStrokeColor(CGColor(red: 1, green: 0.1, blue: 0.1, alpha: 1))
        c.setLineWidth(h * 0.02)
        c.stroke(CGRect(x: 0, y: 0, width: w, height: h))
        return
    }
    let at = who.seen.map { CGPoint(x: $0.x * w, y: $0.y * h) }
    for (width, dark) in [(h * 0.016, true), (h * 0.009, false)] {
        c.setLineWidth(width)
        for (a, b) in bones {
            let color = dark ? CGColor(gray: 0, alpha: 0.6) : lefts.contains(b) ? CGColor(red: 0.2, green: 0.55, blue: 1, alpha: 1) : rights.contains(b) ? CGColor(red: 1, green: 0.35, blue: 0.2, alpha: 1) : CGColor(gray: 1, alpha: 1)
            c.setStrokeColor(color)
            c.move(to: at[a]); c.addLine(to: at[b]); c.strokePath()
        }
    }
}

func main() async throws {
    let args = CommandLine.arguments
    guard args.count == 5, let from = Double(args[3]), let to = Double(args[4]) else { stop("pose <in.mov> <overlay.mp4> <from> <to>") }
    let film = AVURLAsset(url: URL(fileURLWithPath: args[1]))
    guard let track = try await film.loadTracks(withMediaType: .video).first else { stop("\(args[1]) has no picture") }
    // No more than the act keeps. Drawn the way it is meant to be held, which a phone only notes beside the picture
    let upright = try await AVMutableVideoComposition.videoComposition(withPropertiesOf: film)
    let rate = min(Double(try await track.load(.nominalFrameRate)), 30)
    upright.frameDuration = CMTime(value: 1000, timescale: CMTimeScale((max(rate, 1) * 1000).rounded()))
    let reader = try AVAssetReader(asset: film)
    let start = CMTime(seconds: from, preferredTimescale: 60000)
    reader.timeRange = CMTimeRange(start: start, end: to > from ? CMTime(seconds: to, preferredTimescale: 60000) : .positiveInfinity)
    let pictures = AVAssetReaderVideoCompositionOutput(videoTracks: [track], videoSettings: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA])
    pictures.videoComposition = upright
    reader.add(pictures)
    guard reader.startReading() else { stop("can't read \(args[1]): \(reader.error?.localizedDescription ?? "unknown")") }

    let size = upright.renderSize
    let small = min(1, 960 / max(size.width, size.height))
    let (w, h) = (Int(size.width * small / 2) * 2, Int(size.height * small / 2) * 2)
    // It never writes over a file: `cue act` gives it a new name, and puts it in place once all went well
    let out = URL(fileURLWithPath: args[2])
    if FileManager.default.fileExists(atPath: out.path) { stop("\(args[2]) is there already") }
    let writer = try AVAssetWriter(outputURL: out, fileType: .mp4)
    let sheet = AVAssetWriterInput(mediaType: .video, outputSettings: [AVVideoCodecKey: AVVideoCodecType.h264, AVVideoWidthKey: w, AVVideoHeightKey: h])
    let frames = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: sheet, sourcePixelBufferAttributes: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA, kCVPixelBufferWidthKey as String: w, kCVPixelBufferHeightKey as String: h])
    writer.add(sheet)
    guard writer.startWriting() else { stop("can't write \(args[2]): \(writer.error?.localizedDescription ?? "unknown")") }
    writer.startSession(atSourceTime: .zero)

    let ask = try request()
    let numbers = { (l: [Double]) in l.map { String(format: "%.4f", $0) }.joined(separator: ",") }
    while let sample = pictures.copyNextSampleBuffer() {
        guard let picture = CMSampleBufferGetImageBuffer(sample) else { continue }
        let t = CMTimeSubtract(CMSampleBufferGetPresentationTimeStamp(sample), start)
        try autoreleasepool {
            let who = try body(in: picture, ask)
            var line = "{\"t\":" + numbers([t.seconds])
            if let who {
                line += ",\"a\":" + numbers([Double(size.width / size.height)])
                line += ",\"p\":[" + numbers(who.at.flatMap { [Double($0.x), Double($0.y), Double($0.z)] })
                line += "],\"i\":[" + numbers(who.seen.flatMap { [Double($0.x), Double($0.y)] }) + "]"
            }
            print(line + "}")
            var target: CVPixelBuffer?
            if let pool = frames.pixelBufferPool { CVPixelBufferPoolCreatePixelBuffer(nil, pool, &target) }
            if let target {
                draw(who, over: picture, into: target)
                while !sheet.isReadyForMoreMediaData { usleep(2000) }
                frames.append(target, withPresentationTime: t)
            }
        }
    }
    if reader.status == .failed { stop("can't read \(args[1]): \(reader.error?.localizedDescription ?? "unknown")") }
    sheet.markAsFinished()
    await writer.finishWriting()
    if writer.status != .completed { stop("can't write \(args[2]): \(writer.error?.localizedDescription ?? "unknown")") }
}

do { try await main() } catch { stop("\(error.localizedDescription)") }
