import Foundation
import CoreGraphics
import Vision

struct Face: Encodable {
    let boxX, boxY, boxWidth, boxHeight: Double
    let eyeX, eyeY, eyeSpan: Double?
    let yaw, pitch, roll: Double?
    let jaw: [[Double]]?
}

struct Reply: Encodable {
    var face: Face?
    var hands: [[[Double]]] = []
    var handSides: [String] = []
}

let args = CommandLine.arguments
guard args.count == 3, let width = Int(args[1]), let height = Int(args[2]),
      (16...2048).contains(width), (16...2048).contains(height) else { exit(2) }
let bytes = width * height * 4
let aspect = Double(width) / Double(height)
let landmarks = VNDetectFaceLandmarksRequest()
let rectangles = VNDetectFaceRectanglesRequest()
rectangles.revision = VNDetectFaceRectanglesRequestRevision3
let hands = VNDetectHumanHandPoseRequest()
hands.maximumHandCount = 2
var yawSign = 1.0
var signVotes = 0
let joints: [VNHumanHandPoseObservation.JointName] = [
    .wrist, .thumbCMC, .thumbMP, .thumbIP, .thumbTip,
    .indexMCP, .indexPIP, .indexDIP, .indexTip,
    .middleMCP, .middlePIP, .middleDIP, .middleTip,
    .ringMCP, .ringPIP, .ringDIP, .ringTip,
    .littleMCP, .littlePIP, .littleDIP, .littleTip
]

func pose(_ sample: VNFaceObservation, landmarks: VNFaceLandmarks2D?) -> Face {
    let box = sample.boundingBox
    func center(_ contour: VNFaceLandmarkRegion2D) -> CGPoint? {
        guard contour.pointCount > 0 else { return nil }
        let sum = contour.normalizedPoints.reduce(CGPoint.zero) {
            CGPoint(x: $0.x + $1.x, y: $0.y + $1.y)
        }
        let n = CGFloat(contour.pointCount)
        return CGPoint(x: box.minX + sum.x / n * box.width, y: 1 - box.minY - sum.y / n * box.height)
    }
    let eyes = [landmarks?.leftEye, landmarks?.rightEye]
        .compactMap { $0.flatMap(center) }.sorted { $0.x < $1.x }
    let yaw = sample.yaw?.doubleValue
    var roll = sample.roll.map { -$0.doubleValue }
    var eyeX: Double?, eyeY: Double?, eyeSpan: Double?
    if eyes.count == 2 {
        let dx = Double(eyes[1].x - eyes[0].x)
        let dy = Double(eyes[1].y - eyes[0].y) / aspect
        let span = hypot(dx, dy)
        if span > 0.012 {
            eyeX = Double(eyes[0].x + eyes[1].x) / 2
            eyeY = Double(eyes[0].y + eyes[1].y) / 2
            roll = atan2(dy, dx)
            eyeSpan = span
            if abs(signVotes) < 4, let angle = yaw, abs(angle) > 0.34,
               let noseRegion = landmarks?.nose, let nose = center(noseRegion), let x = eyeX, let y = eyeY {
                // Learn the mirrored convention from several consistent observations.
                let offset = ((Double(nose.x) - x) * dx + (Double(nose.y) - y) / aspect * dy) / span
                if abs(offset) > 0.10 * span {
                    signVotes += offset * angle > 0 ? 1 : -1
                    if abs(signVotes) >= 4 { yawSign = signVotes > 0 ? 1 : -1 }
                }
            }
        }
    }
    return Face(boxX: Double(box.midX), boxY: 1 - Double(box.midY),
                boxWidth: Double(box.width), boxHeight: Double(box.height),
                eyeX: eyeX, eyeY: eyeY, eyeSpan: eyeSpan,
                yaw: yaw.map { $0 * yawSign }, pitch: sample.pitch?.doubleValue, roll: roll,
                jaw: landmarks?.faceContour?.normalizedPoints.map {
                    [Double(box.minX + $0.x * box.width), 1 - Double(box.minY + $0.y * box.height)]
                })
}

let input = FileHandle.standardInput
let output = FileHandle.standardOutput
let encoder = JSONEncoder()
let colorSpace = CGColorSpaceCreateDeviceRGB()
while true {
    var data = Data(capacity: bytes)
    while data.count < bytes {
        guard let next = try input.read(upToCount: bytes - data.count), !next.isEmpty else { exit(0) }
        data.append(next)
    }
    let provider = CGDataProvider(data: data as CFData)!
    let image = CGImage(width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 32,
                        bytesPerRow: width * 4, space: colorSpace,
                        bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.noneSkipLast.rawValue),
                        provider: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent)!
    let handler = VNImageRequestHandler(cgImage: image, options: [:])
    var reply = Reply()
    if (try? handler.perform([rectangles])) != nil,
       let face = rectangles.results?.max(by: { $0.boundingBox.width < $1.boundingBox.width }) {
        landmarks.inputFaceObservations = [face]
        let located = (try? handler.perform([landmarks])) != nil ? landmarks.results?.first?.landmarks : nil
        reply.face = pose(face, landmarks: located)
    }
    if (try? handler.perform([hands])) != nil {
        for hand in hands.results ?? [] {
            reply.hands.append(joints.map { joint in
                guard let point = try? hand.recognizedPoint(joint) else { return [0, 0, 0] }
                return [point.location.x, 1 - point.location.y, Double(point.confidence)]
            })
            switch hand.chirality {
            case .left: reply.handSides.append("left")
            case .right: reply.handSides.append("right")
            default: reply.handSides.append("unknown")
            }
        }
    }
    var result = try encoder.encode(reply)
    result.append(10)
    try output.write(contentsOf: result)
}
