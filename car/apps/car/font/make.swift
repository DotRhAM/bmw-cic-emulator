// make.swift DIR -- font.h from Barlow (SIL Open Font License, OFL.txt): smooth letters, 16 grey steps.   swift make.swift DIR_WITH_TTF > ../font.h
import AppKit
let dir = CommandLine.arguments[1]
let all = (32...126).map { UInt32($0) } + [0xB0]
let num = Array("0123456789.- ").map { $0.unicodeScalars.first!.value }
print("/* font.h -- made by font/make.swift from Barlow, Copyright 2017 The Barlow Project Authors (https://github.com/jpt/barlow), SIL OFL 1.1 (font/OFL.txt) */")
print("typedef struct { unsigned char ch, w; unsigned short at; } Glyph;\ntypedef struct { int h, n; const Glyph *g; const unsigned char *px; } Font;    /* px: rows of (w + 1) / 2 bytes, high half first */")
for (name, file, size, set) in [("SMALL", "Barlow-Medium", 23, all), ("MID", "Barlow-SemiBold", 29, all), ("BIG", "Barlow-SemiBold", 68, num), ("HUGE", "Barlow-SemiBold", 112, num)] {
  let p = CGDataProvider(url: URL(fileURLWithPath: dir + "/" + file + ".ttf") as CFURL)!, cg = CGFont(p)!, f = CTFontCreateWithGraphicsFont(cg, CGFloat(size), nil, nil)
  let digits = size > 60, asc = digits ? CGFloat(size) * 0.74 : CTFontGetAscent(f), desc = digits ? CGFloat(size) * 0.04 : CTFontGetDescent(f), h = Int(ceil(asc + desc))
  var px = [UInt8](), gl = [String]()
  for c in set {
    var u = UniChar(c), g = CGGlyph(0), adv = CGSize.zero; CTFontGetGlyphsForCharacters(f, &u, &g, 1); CTFontGetAdvancesForGlyphs(f, .horizontal, &g, &adv, 1)
    let w = max(1, Int(adv.width.rounded())); var buf = [UInt8](repeating: 0, count: w * h)
    let ctx = CGContext(data: &buf, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w, space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue)!
    ctx.setAllowsFontSmoothing(false); ctx.setFillColor(gray: 1, alpha: 1); var pos = CGPoint(x: 0, y: ceil(desc)); CTFontDrawGlyphs(f, &g, &pos, 1, ctx); ctx.flush()
    gl.append("{\(c == 0xB0 ? 127 : c),\(w),\(px.count)}")
    for y in 0..<h { var x = 0; while x < w { px.append((buf[y * w + x] >> 4) << 4 | (x + 1 < w ? buf[y * w + x + 1] >> 4 : 0)); x += 2 } }
  }
  print("static const Glyph \(name)_G[] = {\(gl.joined(separator: ","))};\nstatic const unsigned char \(name)_P[] = {\(px.map(String.init).joined(separator: ","))};\nstatic const Font F_\(name) = { \(h), \(set.count), \(name)_G, \(name)_P };")
}
