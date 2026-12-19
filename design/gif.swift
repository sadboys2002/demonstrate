// Makes one animated GIF from a run of pictures: gif <out.gif> <seconds per frame> <width> <frame.png> ...
// Built and used by design/snap-motion.py.
import AppKit
import ImageIO
import UniformTypeIdentifiers

let args = CommandLine.arguments
guard args.count >= 5, let delay = Double(args[2]), let width = Int(args[3]) else {
    FileHandle.standardError.write("usage: gif <out.gif> <seconds per frame> <width> <frame.png> ...\n".data(using: .utf8)!)
    exit(2)
}
let files = Array(args[4...])
guard let out = CGImageDestinationCreateWithURL(URL(fileURLWithPath: args[1]) as CFURL, UTType.gif.identifier as CFString, files.count, nil) else { exit(1) }
CGImageDestinationSetProperties(out, [kCGImagePropertyGIFDictionary: [kCGImagePropertyGIFLoopCount: 0]] as CFDictionary)
for (i, file) in files.enumerated() {
    guard let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: file) as CFURL, nil),
          let full = CGImageSourceCreateImageAtIndex(src, 0, nil) else { continue }
    let height = full.height * width / max(1, full.width)
    guard let ctx = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                              space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { continue }
    ctx.interpolationQuality = .high
    ctx.draw(full, in: CGRect(x: 0, y: 0, width: width, height: height))
    guard let small = ctx.makeImage() else { continue }
    // the last frame stays a second, so the loop has a visible end
    let hold = i == files.count - 1 ? 1.0 : delay
    CGImageDestinationAddImage(out, small, [kCGImagePropertyGIFDictionary: [kCGImagePropertyGIFUnclampedDelayTime: hold]] as CFDictionary)
}
exit(CGImageDestinationFinalize(out) ? 0 : 1)
