import Foundation
import CoreGraphics
import CoreVideo
import Vision

// The face, hands and person matte use the same mirrored RGBA frame.
struct Face: Codable {
    var eyeX, eyeY, eyeSpan, boxWidth, yaw, pitch, roll: Double
}
struct PersonMask: Codable {
    var width, height: Int
    var pixels: Data
}
struct Reply: Codable {
    var face: Face?
    var person: PersonMask?
    var hands: [[[Double]]] = []
    var handSides: [String] = []
}

let args = CommandLine.arguments
guard args.count == 3, let width = Int(args[1]), let height = Int(args[2]),
      (16...2048).contains(width), (16...2048).contains(height) else { exit(2) }
let bytes = width * height * 4
let aspect = Double(width) / Double(height)
let handRequest = VNDetectHumanHandPoseRequest()
handRequest.maximumHandCount = 2
let faceRequest = VNDetectFaceLandmarksRequest()
let personRequest = VNGeneratePersonSegmentationRequest()
personRequest.qualityLevel = .fast
personRequest.outputPixelFormat = kCVPixelFormatType_OneComponent8
let joints: [VNHumanHandPoseObservation.JointName] = [
    .wrist, .thumbCMC, .thumbMP, .thumbIP, .thumbTip,
    .indexMCP, .indexPIP, .indexDIP, .indexTip,
    .middleMCP, .middlePIP, .middleDIP, .middleTip,
    .ringMCP, .ringPIP, .ringDIP, .ringTip,
    .littleMCP, .littlePIP, .littleDIP, .littleTip
]

func facePose(_ sample: VNFaceObservation) -> Face? {
    guard let left = sample.landmarks?.leftEye, let right = sample.landmarks?.rightEye,
          left.pointCount > 0, right.pointCount > 0 else { return nil }
    let box = sample.boundingBox
    func center(_ contour: VNFaceLandmarkRegion2D) -> (Double,Double) {
        let average = contour.normalizedPoints.reduce(CGPoint.zero) {
            CGPoint(x: $0.x+$1.x, y: $0.y+$1.y)
        }
        let n = CGFloat(contour.pointCount)
        return (Double(box.minX+average.x/n*box.width),1-Double(box.minY+average.y/n*box.height))
    }
    let eyes = [center(left),center(right)].sorted { $0.0 < $1.0 }
    let (ax,ay) = eyes[0], (bx,by) = eyes[1]
    let eyeSpan = hypot(bx-ax,(by-ay)/aspect)
    guard eyeSpan > 0.017 else { return nil }
    return Face(eyeX:(ax+bx)/2, eyeY:(ay+by)/2, eyeSpan:eyeSpan,
                boxWidth:Double(box.width), yaw:sample.yaw?.doubleValue ?? 0,
                pitch:sample.pitch?.doubleValue ?? 0, roll:atan2((by-ay)/aspect,bx-ax))
}

func personMask(_ buffer: CVPixelBuffer) -> PersonMask? {
    CVPixelBufferLockBaseAddress(buffer, .readOnly)
    defer { CVPixelBufferUnlockBaseAddress(buffer, .readOnly) }
    let width = CVPixelBufferGetWidth(buffer)
    let height = CVPixelBufferGetHeight(buffer)
    let stride = CVPixelBufferGetBytesPerRow(buffer)
    guard let address = CVPixelBufferGetBaseAddress(buffer) else { return nil }
    var pixels = Data(capacity: width * height)
    for row in 0..<height {
        pixels.append(address.advanced(by: row * stride).assumingMemoryBound(to: UInt8.self), count: width)
    }
    return PersonMask(width: width, height: height, pixels: pixels)
}

let input = FileHandle.standardInput
let output = FileHandle.standardOutput
let encoder = JSONEncoder()
while true {
    var data = Data()
    while data.count < bytes {
        guard let part = try input.read(upToCount: bytes-data.count), !part.isEmpty else { exit(0) }
        data.append(part)
    }
    let provider = CGDataProvider(data:data as CFData)!
    let image = CGImage(width:width,height:height,bitsPerComponent:8,bitsPerPixel:32,
                        bytesPerRow:width*4,space:CGColorSpaceCreateDeviceRGB(),
                        bitmapInfo:CGBitmapInfo(rawValue:CGImageAlphaInfo.noneSkipLast.rawValue),
                        provider:provider,decode:nil,shouldInterpolate:false,intent:.defaultIntent)!
    let handler = VNImageRequestHandler(cgImage:image, options:[:])
    var reply = Reply()
    if (try? handler.perform([faceRequest])) != nil {
        let faces = faceRequest.results ?? []
        reply.face = faces.max { $0.boundingBox.width < $1.boundingBox.width }.flatMap(facePose)
    }
    if (try? handler.perform([handRequest])) != nil {
        let hands = handRequest.results ?? []
        reply.hands = hands.map { hand in
            joints.map { joint in
                guard let p = try? hand.recognizedPoint(joint) else { return [0,0,0] }
                return [p.location.x,1-p.location.y,Double(p.confidence)]
            }
        }
        reply.handSides = hands.map {
            switch $0.chirality {
            case .left: return "left"
            case .right: return "right"
            default: return "unknown"
            }
        }
    }
    // Compute the matte only while the hands can define an aperture.
    if reply.hands.count == 2, (try? handler.perform([personRequest])) != nil,
       let buffer = personRequest.results?.first?.pixelBuffer {
        reply.person = personMask(buffer)
    }
    var result = try encoder.encode(reply)
    result.append(10)
    try output.write(contentsOf:result)
}
