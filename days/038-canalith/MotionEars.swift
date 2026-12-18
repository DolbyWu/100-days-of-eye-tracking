import AppKit
import CoreMotion
import CoreAudio
func read(_ device:UInt32,_ key:UInt32,_ count:Int=1)->[UInt32] {
 var addr=AudioObjectPropertyAddress(mSelector:key,mScope:kAudioObjectPropertyScopeGlobal,mElement:0)
 var buf=[UInt32](repeating:0,count:count),size=UInt32(count*4)
 guard AudioObjectHasProperty(device,&addr),AudioObjectGetPropertyData(device,&addr,0,nil,&size,&buf)==0,size==count*4 else{return []}
 return buf
}
func wear()->[Int] {
 let unknown=[-1,-1]
 guard let dev=read(1,kAudioHardwarePropertyDefaultOutputDevice).first,read(dev,0x69656465)==[1],let first=read(dev,0x70726973).first,[1,2].contains(first) else{return unknown}
 let pair=read(dev,0x69657362,2)
 guard pair.count==2,read(dev,0x70726973)==[first],pair.allSatisfy({(1...3).contains($0)}) else{return unknown}
 return (first==1 ? pair : Array(pair.reversed())).map{$0==1 ? 1:0}
}
if CommandLine.arguments.contains("--check"){print(wear());exit(0)}
let app=NSApplication.shared
let item=NSStatusBar.system.statusItem(withLength:NSStatusItem.variableLength)
let menu=NSMenu()
menu.addItem(withTitle:"Quit Motion Ears",action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
item.menu=menu
let motion=CMHeadphoneMotionManager()
let file=FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Caches/day38-motion.json")
var state=[-1,-1]
var last=0.0
func push(_ m: CMDeviceMotion?) {
 let now=Date().timeIntervalSince1970
 var values:[String:Any]=["time":now,"wear":state]
 if let m=m {
    last=now
    values["angles"]=[m.attitude.pitch,m.attitude.yaw,m.attitude.roll].map{$0*180/Double.pi}
    values["sensor"]=m.sensorLocation.rawValue
    values["acc"]=[m.userAcceleration.x,m.userAcceleration.y,m.userAcceleration.z]
    values["gravity"]=[m.gravity.x,m.gravity.y,m.gravity.z]
    values["rate"]=[m.rotationRate.x,m.rotationRate.y,m.rotationRate.z]
    values["sample"]=m.timestamp
 }
 if let data=try? JSONSerialization.data(withJSONObject:values){try? data.write(to:file,options:.atomic)}
}
func update() {
 state=wear()
 if motion.isDeviceMotionAvailable && !motion.isDeviceMotionActive {
    motion.startDeviceMotionUpdates(to:.main){ sample,_ in
        if let sample=sample {push(sample)}
    }
 }
 let live=Date().timeIntervalSince1970-last<0.25
 if !live {push(nil)}
 item.button?.title="V38 "+state.map{$0<0 ? "?" : String($0)}.joined()+(live ? " IMU":"")
}
update()
Timer.scheduledTimer(withTimeInterval:0.12,repeats:true){_ in update()}
app.run()
