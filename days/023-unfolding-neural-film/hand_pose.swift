import Foundation
import CoreGraphics
import Vision

// Day 22 RGBA stream and normalized landmarks, with hand-only Vision inference.
struct Reply: Codable {
    var hands: [[[Double]]] = []
    var handSides: [String] = []
}

let args = CommandLine.arguments
guard args.count == 3, let width = Int(args[1]), let height = Int(args[2]),
      (16...2048).contains(width), (16...2048).contains(height) else { exit(2) }
let bytes = width * height * 4
let handRequest = VNDetectHumanHandPoseRequest()
handRequest.maximumHandCount = 2
let joints: [VNHumanHandPoseObservation.JointName] = [
    .wrist, .thumbCMC, .thumbMP, .thumbIP, .thumbTip,
    .indexMCP, .indexPIP, .indexDIP, .indexTip,
    .middleMCP, .middlePIP, .middleDIP, .middleTip,
    .ringMCP, .ringPIP, .ringDIP, .ringTip,
    .littleMCP, .littlePIP, .littleDIP, .littleTip
]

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
    var result = try encoder.encode(reply)
    result.append(10)
    try output.write(contentsOf:result)
}
