import AppKit
let directory = URL(fileURLWithPath:CommandLine.arguments[1],isDirectory:true)
for size in [16,32,128,256,512] {
    for scale in [1,2] {
        let n = size * scale
        let bitmap = NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:n,pixelsHigh:n,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep:bitmap)
        let transform = NSAffineTransform()
        transform.scale(by:CGFloat(n)/1024)
        transform.concat()
        NSColor(srgbRed:0.085,green:0.32,blue:0.26,alpha:1).setFill()
        NSBezierPath(roundedRect:NSRect(x:72,y:72,width:880,height:880),xRadius:198,yRadius:198).fill()
        NSColor(srgbRed:1,green:0.98,blue:0.91,alpha:1).setStroke()
        for (x,dx) in [(278,0),(414,0),(550,0),(762,-92)] {
            let line=NSBezierPath()
            line.move(to:NSPoint(x:x,y:285))
            line.line(to:NSPoint(x:x+dx,y:739))
            line.lineWidth=59
            line.lineCapStyle = .round
            line.stroke()
        }
        NSGraphicsContext.restoreGraphicsState()
        let suffix = scale == 1 ? "" : "@2x"
        let file = directory.appendingPathComponent("icon_\(size)x\(size)\(suffix).png")
        try bitmap.representation(using:.png,properties:[:])!.write(to:file)
    }
}
