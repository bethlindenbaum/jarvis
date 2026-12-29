// Live test fixture only. Restrict to one standard window of one running Safari.
import AppKit
import ApplicationServices

let apps = NSRunningApplication.runningApplications(withBundleIdentifier: "com.apple.Safari")
guard AXIsProcessTrusted(), apps.count == 1 else { exit(1) }
let root = AXUIElementCreateApplication(apps[0].processIdentifier)
func get(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
    var value: CFTypeRef?
    guard AXUIElementCopyAttributeValue(node, key as CFString, &value) == .success else { return nil }
    return value
}
let candidates = (get(root, kAXWindowsAttribute) as? [AXUIElement] ?? []).filter {
    get($0, kAXSubroleAttribute) as? String == kAXStandardWindowSubrole
}
guard candidates.count == 1, let window = candidates.first,
      get(window, kAXMinimizedAttribute) as? Bool == false,
      readLine() == "minimize-once" else { exit(1) }
func restore() {
    if get(window, kAXMinimizedAttribute) as? Bool == true {
        _ = AXUIElementSetAttributeValue(window, kAXMinimizedAttribute as CFString, kCFBooleanFalse)
    }
}
guard AXUIElementSetAttributeValue(window, kAXMinimizedAttribute as CFString, kCFBooleanTrue) == .success
    else { exit(1) }
defer { restore() }
Thread.sleep(forTimeInterval: 0.6)
FileHandle.standardOutput.write(Data("ready\n".utf8))
_ = readLine()
