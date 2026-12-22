// QA-only, bounded anonymous frames and first-box object tracking. Uses the
// locally installed Vision framework; no external models or file access.
import Foundation
import CoreGraphics
import Vision

let width=320,height=180,area=320*180
let pixelSpace=CGColorSpaceCreateDeviceGray()

func out(_ row:[String:Any]) {
    if let data=try? JSONSerialization.data(withJSONObject:row,options:[.sortedKeys]),
       let text=String(data:data,encoding:.utf8) { print(text) }
}
func reject(_ sample:Int,_ reason:String) {
    out(["ok":false,"sample":sample,"reason":reason])
}
func inside(_ r:CGRect) -> Bool {
    r.minX>=0 && r.minY>=0 && r.maxX<=CGFloat(width) && r.maxY<=CGFloat(height) && r.width>=10 && r.height>=10
}
func rect(_ normalized:CGRect) -> CGRect {
    CGRect(x:normalized.minX*CGFloat(width),y:(1-normalized.maxY)*CGFloat(height),
           width:normalized.width*CGFloat(width),height:normalized.height*CGFloat(height))
}
func normalized(_ r:CGRect) -> CGRect {
    CGRect(x:r.minX/CGFloat(width),y:1-r.maxY/CGFloat(height),width:r.width/CGFloat(width),height:r.height/CGFloat(height))
}
func image(_ raw:Data) -> CGImage? {
    guard let provider=CGDataProvider(data:raw as CFData) else { return nil }
    return CGImage(width:width,height:height,bitsPerComponent:8,bitsPerPixel:8,bytesPerRow:width,
                   space:pixelSpace,bitmapInfo:CGBitmapInfo(rawValue:CGImageAlphaInfo.none.rawValue),provider:provider,
                   decode:nil,shouldInterpolate:false,intent:.defaultIntent)
}
func signature(_ raw:Data,_ r:CGRect) -> [Double]? {
    // Independent check against the same first sampled patch, not the last
    // tracker output. Never infer missing pixels or reseed following loss.
    let rx=r.width*0.75, ry=r.height*0.75
    var values=[Double]();values.reserveCapacity(16*16)
    for row in 0..<16 { for col in 0..<16 {
        let x=Int(r.midX+rx*((CGFloat(col)+0.5)/16-0.5))
        let y=Int(r.midY+ry*((CGFloat(row)+0.5)/16-0.5))
        values.append(Double(raw[y*width+x]))
    } }
    let mean=values.reduce(0,+)/Double(values.count)
    let centered=values.map{$0-mean}
    let norm=sqrt(centered.reduce(0){$0+$1*$1})
    guard norm>=10*sqrt(Double(values.count)) else { return nil }
    return centered.map{$0/norm}
}
func cross(_ a:[Double],_ b:[Double]) -> Double {
    zip(a,b).reduce(0){$0+$1.0*$1.1}
}
func run() throws {
    let args=CommandLine.arguments
    guard args.count==6,let count=Int(args[1]),(4...48).contains(count),
          let x=Double(args[2]),let y=Double(args[3]),let w=Double(args[4]),let h=Double(args[5]),
          [x,y,w,h].allSatisfy({$0.isFinite}) else { throw CocoaError(.fileReadCorruptFile) }
    guard w>=12,h>=12,w<=160,h<=90 else {reject(0,"seedBounds");return}
    let first=CGRect(x:x-w/2,y:y-h/2,width:w,height:h)
    guard inside(first) else { reject(0,"seedBounds");return }
    let limit=count*area
    var input=Data();input.reserveCapacity(limit)
    while let chunk=try FileHandle.standardInput.read(upToCount:min(limit-input.count+1,65536)),!chunk.isEmpty {
        input.append(chunk)
        guard input.count<=limit else { throw CocoaError(.fileReadTooLarge) }
    }
    guard input.count==limit else { throw CocoaError(.fileReadCorruptFile) }
    func frame(_ i:Int) -> Data {input.subdata(in:(i*area)..<((i+1)*area))}
    guard let seed=signature(frame(0),first) else {reject(0,"weakSeed");return}
    let request=VNTrackObjectRequest(detectedObjectObservation:VNDetectedObjectObservation(boundingBox:normalized(first)))
    request.trackingLevel = .accurate
    request.preferBackgroundProcessing = true
    let handler=VNSequenceRequestHandler()
    var previous=first
    var minConfidence=1.0,minAppearance=1.0
    var poses=[[x,y,0,1]]
    for i in 0..<count {
        let raw=frame(i)
        guard let cg=image(raw) else {throw CocoaError(.fileReadCorruptFile)}
        request.isLastFrame=(i==count-1)
        do {try handler.perform([request],on:cg,orientation:.up)}
        catch {reject(i,"requestFailed");return}
        guard let seen=request.results?.first as? VNDetectedObjectObservation else {reject(i,"confidence");return}
        if i==0 {continue}  // The seed is not an independently tracked frame.
        let confidence=Double(seen.confidence)
        guard confidence.isFinite,confidence>=0.80 else {reject(i,"confidence");return}
        let r=rect(seen.boundingBox)
        let scale=sqrt((r.width*r.height)/(first.width*first.height))
        let step=sqrt((r.width*r.height)/(previous.width*previous.height))
        guard inside(r),(0.65...1.65).contains(scale),(0.85...1.18).contains(step),
              hypot(r.midX-previous.midX,r.midY-previous.midY)<=32 else {reject(i,"pose");return}
        guard let candidate=signature(raw,r) else {reject(i,"weakAppearance");return}
        let appearance=cross(seed,candidate)
        guard appearance>=0.55 else {reject(i,"weakAppearance");return}
        minConfidence=min(minConfidence,confidence);minAppearance=min(minAppearance,appearance)
        poses.append([r.midX,r.midY,0,scale])
        request.inputObservation=seen
        previous=r
    }
    out(["ok":true,"poses":poses,"minConfidence":minConfidence,"minAppearance":minAppearance])
}
do {try run()} catch {
    fputs("Invalid probe parameters or frame bytes.\n",stderr)
    exit(2)
}
