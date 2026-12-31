import AppKit

let w = 660, h = 370
let green = NSColor(srgbRed: 0.08, green: 0.32, blue: 0.25, alpha: 1)
func centered(_ text: String, y: CGFloat, size: CGFloat, bold: Bool, color: NSColor) {
    let attrs: [NSAttributedString.Key:Any] = [
        .font: NSFont.systemFont(ofSize:size, weight:bold ? .semibold : .regular),
        .foregroundColor: color
    ]
    let s = text as NSString
    s.draw(at:NSPoint(x:(CGFloat(w)-s.size(withAttributes:attrs).width)/2, y:y), withAttributes:attrs)
}
for scale in [1, 2] {
    let bitmap = NSBitmapImageRep(bitmapDataPlanes:nil, pixelsWide:w*scale, pixelsHigh:h*scale,
        bitsPerSample:8, samplesPerPixel:4, hasAlpha:true, isPlanar:false,
        colorSpaceName:.deviceRGB, bytesPerRow:0, bitsPerPixel:0)!
    bitmap.size = NSSize(width:w, height:h)
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep:bitmap)!
    let paper = NSColor(srgbRed:0.99, green:0.985, blue:0.96, alpha:1)
    let mist = NSColor(srgbRed:0.87, green:0.92, blue:0.89, alpha:1)
    NSGradient(starting:paper, ending:mist)!.draw(in:NSRect(x:0,y:0,width:w,height:h), angle:-90)
    centered("墨架 · Kindle 漫画转换与发送", y:292, size:26, bold:true, color:green)
    centered("将左侧的墨架拖入右侧的「应用程序」文件夹", y:255, size:15, bold:false,
             color:NSColor(srgbRed:0.27,green:0.36,blue:0.32,alpha:1))
    let arrow = NSBezierPath()
    arrow.lineWidth = 4
    arrow.lineCapStyle = .round
    arrow.lineJoinStyle = .round
    arrow.move(to:NSPoint(x:292,y:182))
    arrow.line(to:NSPoint(x:368,y:182))
    arrow.move(to:NSPoint(x:351,y:199))
    arrow.line(to:NSPoint(x:368,y:182))
    arrow.line(to:NSPoint(x:351,y:165))
    green.setStroke()
    arrow.stroke()
    NSGraphicsContext.restoreGraphicsState()
    let suffix = scale == 2 ? "@2x" : ""
    try bitmap.representation(using:.png, properties:[:])!.write(to:URL(fileURLWithPath:"build/installer\(suffix).png"))
}
