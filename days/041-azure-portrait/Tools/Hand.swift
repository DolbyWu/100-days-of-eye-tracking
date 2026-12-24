import Vision
import CoreGraphics
import Foundation
@_cdecl("Day39Hand")
public func track(_ pixels: UnsafeRawPointer, _ w:Int32, _ h:Int32, _ out: UnsafeMutablePointer<Float>) -> Int32 {
 return autoreleasepool {
 let width=Int(w),height=Int(h)
 let data=Data(bytes:pixels,count:width*height*4)
 guard let provider=CGDataProvider(data:data as CFData),
 let image=CGImage(width:width,height:height,bitsPerComponent:8,bitsPerPixel:32,bytesPerRow:width*4,space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:CGBitmapInfo(rawValue:CGImageAlphaInfo.noneSkipLast.rawValue),provider:provider,decode:nil,shouldInterpolate:false,intent:.defaultIntent) else{return 0}
 let request=VNDetectHumanHandPoseRequest()
 request.maximumHandCount=2
 let handler=VNImageRequestHandler(cgImage:image,orientation:.up)
 guard (try? handler.perform([request])) != nil else{return 0}
 var count:Int32=0
 for hand in request.results ?? [] {
  func point(_ name:VNHumanHandPoseObservation.JointName)->CGPoint?{
   guard let p=try? hand.recognizedPoint(name),p.confidence>0.24 else{return nil}
   return p.location
  }
  func dist(_ a:CGPoint,_ b:CGPoint)->Double {
   hypot((a.x-b.x)*Double(w),(a.y-b.y)*Double(h))
  }
  guard let wrist=point(.wrist),let mid=point(.middleMCP) else{continue}
  let scale=max(10,dist(wrist,mid))
  let center=CGPoint(x:0.25*wrist.x+0.75*mid.x,y:0.25*wrist.y+0.75*mid.y)
  let j=Int(count)*8
  // Stable palm landmarks only. Finger extension should not change zoom.
  if let a=point(.indexMCP),let b=point(.littleMCP){
   let longitudinal=(dist(wrist,a)+scale+dist(wrist,b))/3
   let transverse=dist(a,b)
   out[17+Int(count)]=Float(hypot(longitudinal,transverse)/Double(w))
  }
  let index=point(.indexTip)
  // Mirrored camera roll in degrees and finger gap in palm lengths.
  let dx=Double(wrist.x-mid.x)*Double(w)
  let dy=Double(mid.y-wrist.y)*Double(h)
  out[j]=Float(atan2(dx,dy)*180/Double.pi)
  out[j+1] = -1
  if let thumb=point(.thumbTip), let finger=index {
   out[j+1]=Float(dist(thumb,finger)/scale)
  }
  out[j+3]=Float(1-center.x);out[j+4]=Float(1-center.y)
  var sum=0.0,others=0,valid=0
  for name in [VNHumanHandPoseObservation.JointName.indexTip,.middleTip,.ringTip,.littleTip] {
   guard let p=point(name) else{continue}
   let reach=dist(p,wrist)/scale
   sum+=min(1,max(0,(reach-1.08)/0.65))
   valid+=1
   if name != .indexTip && reach>1.36 { others+=1 }
  }
  out[j+2]=Float(sum/Double(max(3,valid)))
  out[j+5]=Float(others)
  out[j+6]=(index.map{dist($0,wrist)/scale} ?? 0)>1.27 ? 1:0
  out[j+7]=Float(hand.chirality.rawValue)
  count+=1
 }
 return count
 }
}
