// 対象はテストが起動した子プロセスの、ウィンドウ名が一致する画面だけ。
// 他アプリを撮影せず、キーボードのグローバル転送も行わない。
import AppKit
import ApplicationServices
import CoreGraphics
import Foundation

func stop(_ message: String, _ status: Int32 = 1) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8)); exit(status)
}

let args = CommandLine.arguments
guard args.count >= 3, let pid = Int32(args[1]), pid > 1 else { stop("PID and action required") }
let windowRows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? []
let windows = windowRows.filter { row in
    guard row[kCGWindowOwnerPID as String] as? Int == Int(pid),
          row[kCGWindowLayer as String] as? Int == 0,
          let title = row[kCGWindowName as String] as? String else { return false }
    return title.hasPrefix("Kinetic Atelier") || title.hasPrefix("Hajimu sandbox QA")
}
guard windows.count == 1, let win = windows.first,
      let wid = win[kCGWindowNumber as String] as? Int else { stop("no unique matching sandbox window", 2) }
if args[2] == "window" { print(wid); exit(0) }
guard CGPreflightPostEventAccess() else { stop("Accessibility permission required") }

// 対象が前面にない状態ではSDLがイベントを落とす環境がある。
let app = AXUIElementCreateApplication(pid)
guard AXUIElementSetAttributeValue(app, kAXFrontmostAttribute as CFString, kCFBooleanTrue) == .success
    else { stop("could not focus sandbox window") }
Thread.sleep(forTimeInterval: 0.12)

// カーソルをグローバルに移動せず、対象のウィンドウ内部の相対位置だけを指定する。
// NSEvent はウィンドウ左下が原点。テスト側の正規化座標は通常の左上原点。
if args[2] == "move" || args[2] == "click" {
    guard args.count == 5, let x=Double(args[3]), let y=Double(args[4]),
          0.05...0.95 ~= x, 0.05...0.95 ~= y,
          let bounds=win[kCGWindowBounds as String] as? [String:Any],
          let width=bounds["Width"] as? Double, let height=bounds["Height"] as? Double
    else { stop("move|click x y — normalized inside this window") }
    let point=NSPoint(x:x*width,y:(1-y)*(height-32))
    func mouse(_ kind:NSEvent.EventType, _ clicks:Int) {
        guard let ev=NSEvent.mouseEvent(with:kind,location:point,modifierFlags:[],
                    timestamp:ProcessInfo.processInfo.systemUptime,windowNumber:wid,context:nil,
                    eventNumber:1,clickCount:clicks,pressure:kind == .leftMouseDown ? 1 : 0)?.cgEvent
        else { stop("could not create pointer event") }
        ev.postToPid(pid);Thread.sleep(forTimeInterval:0.12)
    }
    mouse(.mouseMoved,0)
    if args[2]=="click" { mouse(.leftMouseDown,1);mouse(.leftMouseUp,1) }
    exit(0)
}
guard args[2] == "key", args.count == 4, let key = UInt16(args[3])
    else { stop("window | key VIRTUAL_KEY | move|click x y") }
let name: [UInt16: String] = [18:"1",19:"2",20:"3",21:"4",49:" ",15:"r",17:"t",5:"g",
                              9:"v",37:"l",4:"h",16:"y",11:"b",45:"n",8:"c",48:"\t",
                              3:"f",34:"i",7:"x",53:"\u{1b}"]
guard let text = name[key] else { stop("key not in QA allowlist") }
for down in [true, false] {
    guard let ev = NSEvent.keyEvent(with: down ? .keyDown : .keyUp,
        location: NSPoint(x:50,y:50), modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
        windowNumber:wid, context:nil, characters:text, charactersIgnoringModifiers:text,
        isARepeat:false, keyCode:key)?.cgEvent else { stop("could not create key event") }
    ev.postToPid(pid)
    if down { Thread.sleep(forTimeInterval: 0.15) }
}
